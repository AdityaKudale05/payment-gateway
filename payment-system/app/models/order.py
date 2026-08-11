from __future__ import annotations

import enum
import uuid

from sqlalchemy import BigInteger, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class OrderStatus(str, enum.Enum):
    """Lifecycle of a one-time payment order.

    pending  -> PaymentIntent created, awaiting confirmation
    paid     -> payment_intent.succeeded received
    failed   -> payment_intent.payment_failed received
    refunded -> charge.refunded received (full refund)
    """

    pending = "pending"
    paid = "paid"
    failed = "failed"
    refunded = "refunded"


class Order(Base, TimestampMixin):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )

    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Cumulative amount refunded so far, in minor units. Lets us support
    # multiple partial refunds without over-refunding, and reconcile against
    # Stripe's authoritative `amount_refunded` from charge.refunded webhooks.
    refunded_amount_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )

    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status", native_enum=True),
        nullable=False,
        default=OrderStatus.pending,
        index=True,
    )

    # Unique so a duplicate webhook can never create a second order and so we
    # can look an order up by its Stripe PaymentIntent id from webhooks.
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )
