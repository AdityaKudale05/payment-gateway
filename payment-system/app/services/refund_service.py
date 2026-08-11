"""Refund a paid order (full or partial).

Design (addresses two failure modes):

  * **No lock held across network I/O.** We take a short `SELECT ... FOR UPDATE`
    only to validate and *reserve* the refund amount (incrementing
    `refunded_amount_minor`), then COMMIT to release the lock BEFORE calling
    Stripe. If the Stripe call fails, a compensating transaction rolls the
    reservation back. This keeps the row lock off the multi-second Stripe
    round-trip, so a concurrent webhook for the same order isn't blocked.

  * **Idempotency keys don't collide across distinct refunds.** The key is
    unique per attempt (a client-supplied token or a generated UUID), so two
    legitimate partial refunds of the same amount are never deduplicated into
    one by Stripe. Retry-safety for a single logical refund is available by
    passing a stable `client_request_id`.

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
from app.schemas.order import OrderOut
from app.schemas.refund import RefundRequest, RefundResponse
from app.services import stripe_client
from app.utils.money import format_amount

logger = get_logger(__name__)


def create_refund(db: Session, req: RefundRequest) -> RefundResponse:
    # ---- Phase 1: validate + reserve under a short row lock ----
    order = db.execute(
        select(Order).where(Order.id == req.order_id).with_for_update()
    ).scalar_one_or_none()

    if order is None:
        raise NotFoundError(f"order {req.order_id} not found")
    if order.stripe_payment_intent_id is None:
        raise ConflictError("order has no associated payment to refund")
    if order.status == OrderStatus.pending:
        raise ConflictError("order is not paid yet")
    if order.status == OrderStatus.failed:
        raise ConflictError("cannot refund a failed order")
    if order.status == OrderStatus.refunded:
        raise ConflictError("order is already fully refunded")

    remaining = order.amount_minor - order.refunded_amount_minor
    if remaining <= 0:
        raise ConflictError("order is already fully refunded")

    amount_minor = req.amount_minor if req.amount_minor is not None else remaining
    if amount_minor > remaining:
        raise ValidationError("refund amount exceeds the remaining refundable amount")

    # Reserve the amount and release the lock before touching Stripe.
    order.refunded_amount_minor += amount_minor
    if order.refunded_amount_minor >= order.amount_minor:
        order.status = OrderStatus.refunded
    payment_intent_id = order.stripe_payment_intent_id
    order_id = order.id
    db.commit()  # releases FOR UPDATE; reservation is now durable

    # ---- Phase 2: call Stripe with the lock NOT held ----
    attempt_token = req.client_request_id or uuid.uuid4().hex
    try:
        refund = stripe_client.create_refund(
            payment_intent_id=payment_intent_id,
            amount_minor=amount_minor,
            idempotency_key=f"refund_{order_id}_{attempt_token}",
            metadata={"order_id": str(order_id), "reason": req.reason or ""},
            reason=req.reason,
        )
    except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
        # ---- Phase 3: compensate — undo the reservation ----
        comp = db.execute(
            select(Order).where(Order.id == order_id).with_for_update()
        ).scalar_one()
        comp.refunded_amount_minor = max(0, comp.refunded_amount_minor - amount_minor)
        if comp.status == OrderStatus.refunded and comp.refunded_amount_minor < comp.amount_minor:
            comp.status = OrderStatus.paid
        db.commit()
        logger.error(
            "stripe refund failed; reservation rolled back",
            extra={"extra": {"order_id": str(order_id), "error": str(exc)}},
        )
        raise PaymentProviderError("could not create refund") from exc

    db.refresh(order)
    logger.info(
        "refund created",
        extra={
            "extra": {
                "order_id": str(order_id),
                "refund_id": refund.id,
                "amount": format_amount(amount_minor, order.currency),
                "fully_refunded": order.status == OrderStatus.refunded,
            }
        },
    )
    return RefundResponse(stripe_refund_id=refund.id, order=OrderOut.model_validate(order))
