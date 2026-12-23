"""Refund a paid order (full or partial).

Design (addresses three failure modes):

  * **No lock held across network I/O.** We take a short `SELECT ... FOR UPDATE`
    only to validate and *reserve* the refund amount (incrementing
    `refunded_amount_minor`), then COMMIT to release the lock BEFORE calling
    Stripe. This keeps the row lock off the multi-second Stripe round-trip, so a
    concurrent webhook for the same order isn't blocked.

  * **A retry reserves its amount once.** Every logical refund is a `refunds`
    row, unique per (order, client_request_id). Retrying a finished refund
    returns the stored result; retrying an unfinished one repeats the Stripe
    call with the same idempotency key and does not reserve again. Two distinct
    refunds have different ids, so equal amounts never collide.

  * **Unknown is not the same as failed.** If Stripe *rejects* the refund, the
    reservation is released. If the answer never arrived (timeout, 5xx), the
    money may already be on its way back, so the reservation is kept and the row
    stays `pending` until it is retried.

The reservation (`refunded_amount_minor`) also enforces that cumulative refunds
never exceed the order total.
"""
from __future__ import annotations

import uuid

import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError, PaymentProviderError, ValidationError
from app.logging_config import get_logger
from app.models.order import Order, OrderStatus
from app.models.refund import Refund, RefundStatus
from app.schemas.order import OrderOut
from app.schemas.refund import RefundRequest, RefundResponse
from app.services import stripe_client
from app.utils.money import format_amount

logger = get_logger(__name__)


def _lock_order(db: Session, order_id: uuid.UUID) -> Order | None:
    # populate_existing: after waiting for the lock, read the current row
    # instead of the copy this session already has.
    return db.execute(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()


def _is_outcome_unknown(exc: Exception) -> bool:
    """True when Stripe may have performed the refund despite the error."""
    if isinstance(exc, stripe.error.APIConnectionError):  # type: ignore[attr-defined]
        return True
    # Plain APIError covers 5xx and "a request with this key is in progress".
    return type(exc) is stripe.error.APIError  # type: ignore[attr-defined]


def _reserve(db: Session, req: RefundRequest, token: str) -> Refund:
    """Validate the request and reserve its amount. Commits, releasing the lock."""
    order = _lock_order(db, req.order_id)
    if order is None:
        raise NotFoundError(f"order {req.order_id} not found")

    # Looked up under the order lock, so concurrent retries can't both reserve.
    refund = db.execute(
        select(Refund)
        .where(Refund.order_id == order.id, Refund.client_request_id == token)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if refund is not None:
        if req.amount_minor is not None and req.amount_minor != refund.amount_minor:
            raise ConflictError("client_request_id was already used for a different amount")
        if refund.status != RefundStatus.failed.value:
            db.commit()
            return refund  # done, or already reserved and awaiting an answer
        # Stripe keeps a failed answer under its idempotency key, so repeating
        # this one can only fail again.
        raise ConflictError("this refund was rejected; start a new one to try again")

    if order.stripe_payment_intent_id is None:
        raise ConflictError("order has no associated payment to refund")
    if order.status == OrderStatus.pending:
        raise ConflictError("order is not paid yet")
    if order.status == OrderStatus.failed:
        raise ConflictError("cannot refund a failed order")
    remaining = order.amount_minor - order.refunded_amount_minor
    if order.status == OrderStatus.refunded or remaining <= 0:
        raise ConflictError("order is already fully refunded")

    amount_minor = req.amount_minor if req.amount_minor is not None else remaining
    if amount_minor > remaining:
        raise ValidationError("refund amount exceeds the remaining refundable amount")

    order.refunded_amount_minor += amount_minor
    if order.refunded_amount_minor >= order.amount_minor:
        order.status = OrderStatus.refunded
    refund = Refund(
        order_id=order.id,
        amount_minor=amount_minor,
        reason=req.reason,
        status=RefundStatus.pending.value,
        client_request_id=token,
    )
    db.add(refund)
    db.commit()
    return refund


def _release(db: Session, refund: Refund) -> None:
    """Undo the reservation of a refund that Stripe rejected."""
    order = _lock_order(db, refund.order_id)
    db.refresh(refund)
    if refund.status == RefundStatus.pending.value:
        refund.status = RefundStatus.failed.value
        order.refunded_amount_minor = max(0, order.refunded_amount_minor - refund.amount_minor)
        if (
            order.status == OrderStatus.refunded
            and order.refunded_amount_minor < order.amount_minor
        ):
            order.status = OrderStatus.paid
    db.commit()


def create_refund(db: Session, req: RefundRequest) -> RefundResponse:
    token = req.client_request_id or uuid.uuid4().hex
    refund = _reserve(db, req, token)
    order = refund.order

    if refund.status == RefundStatus.pending.value:
        try:
            stripe_refund = stripe_client.create_refund(
                payment_intent_id=order.stripe_payment_intent_id,
                amount_minor=refund.amount_minor,
                idempotency_key=f"refund_{order.id}_{token}",
                metadata={"order_id": str(order.id), "reason": refund.reason or ""},
                reason=refund.reason,
            )
        except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
            details = {"order_id": str(order.id), "refund": str(refund.id), "error": str(exc)}
            if _is_outcome_unknown(exc):
                logger.error("stripe refund outcome unknown", extra={"extra": details})
                raise PaymentProviderError(
                    "Stripe did not confirm the refund; it is saved as pending, "
                    "retry it from the order"
                ) from exc
            _release(db, refund)
            logger.error(
                "stripe refund rejected; reservation released", extra={"extra": details}
            )
            raise PaymentProviderError("could not create refund") from exc

        refund.status = RefundStatus.succeeded.value
        refund.stripe_refund_id = stripe_refund.id
        db.commit()
        logger.info(
            "refund created",
            extra={
                "extra": {
                    "order_id": str(order.id),
                    "refund_id": stripe_refund.id,
                    "amount": format_amount(refund.amount_minor, order.currency),
                }
            },
        )

    db.refresh(order)
    return RefundResponse(
        stripe_refund_id=refund.stripe_refund_id, order=OrderOut.model_validate(order)
    )
