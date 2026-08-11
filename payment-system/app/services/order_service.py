"""Order lookups and state transitions.

The transition functions here **do not commit** — they mutate a locked row and
leave the transaction boundary to the caller (the webhook/refund service), so a
business operation and its idempotency bookkeeping commit atomically together.
They lock the order row with ``SELECT ... FOR UPDATE`` to serialize concurrent
webhook deliveries for the same PaymentIntent.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.logging_config import get_logger
from app.models.order import Order, OrderStatus

logger = get_logger(__name__)

# States from which a transition is meaningful. Terminal states are left
# unchanged, which makes every transition idempotent.
_TERMINAL = {OrderStatus.refunded}


def get_order(db: Session, order_id: uuid.UUID) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise NotFoundError(f"order {order_id} not found")
    return order


def _lock_by_payment_intent(db: Session, payment_intent_id: str) -> Order | None:
    stmt = (
        select(Order)
        .where(Order.stripe_payment_intent_id == payment_intent_id)
        .with_for_update()
    )
    return db.execute(stmt).scalar_one_or_none()


def mark_paid(db: Session, payment_intent_id: str) -> Order | None:
    order = _lock_by_payment_intent(db, payment_intent_id)
    if order is None:
        logger.warning(
            "order not found for payment_intent",
            extra={"extra": {"payment_intent_id": payment_intent_id}},
        )
        return None
    if order.status in _TERMINAL:
        return order  # e.g. already refunded — don't resurrect it
    if order.status != OrderStatus.paid:
        order.status = OrderStatus.paid
    return order


def mark_failed(db: Session, payment_intent_id: str) -> Order | None:
    order = _lock_by_payment_intent(db, payment_intent_id)
    if order is None:
        logger.warning(
            "order not found for payment_intent",
            extra={"extra": {"payment_intent_id": payment_intent_id}},
        )
        return None
    # Never overwrite a successful/refunded order with 'failed' (out-of-order
    # or duplicate delivery). Only a still-pending order can become failed.
    if order.status == OrderStatus.pending:
        order.status = OrderStatus.failed
    return order


def mark_refunded(db: Session, payment_intent_id: str, *, amount_refunded: int) -> Order | None:
    """Reconcile an order against Stripe's cumulative `amount_refunded`.

    Stripe's `charge.refunded` carries the total amount refunded so far, which
    is authoritative. We take the max with our local reservation (so an
    out-of-order or partial event never lowers it) and flip to `refunded` only
    when the whole order amount has been refunded.
    """
    order = _lock_by_payment_intent(db, payment_intent_id)
    if order is None:
        logger.warning(
            "order not found for payment_intent",
            extra={"extra": {"payment_intent_id": payment_intent_id}},
        )
        return None
    order.refunded_amount_minor = max(order.refunded_amount_minor, amount_refunded)
    if order.refunded_amount_minor >= order.amount_minor:
        order.status = OrderStatus.refunded
    # Partial refunds keep the order 'paid' but the cumulative amount is tracked.
    return order
