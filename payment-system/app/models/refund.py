from __future__ import annotations

import enum
import uuid

from sqlalchemy import BigInteger, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class RefundStatus(str, enum.Enum):
    """pending   -> amount reserved, Stripe's answer not known yet
    succeeded -> Stripe accepted the refund
    failed    -> Stripe rejected it; the reservation was released
    """

    pending = "pending"
    succeeded = "succeeded"
    failed = "failed"


class Refund(Base, TimestampMixin):
    """One logical refund against an order.

    The unique (order_id, client_request_id) pair is what makes a retried
    request reserve its amount exactly once.
    """

    __tablename__ = "refunds"
    __table_args__ = (
        UniqueConstraint("order_id", "client_request_id", name="uq_refund_order_request"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RefundStatus.pending.value
    )
    client_request_id: Mapped[str] = mapped_column(String(200), nullable=False)
    stripe_refund_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    order: Mapped["Order"] = relationship(back_populates="refunds")  # noqa: F821
