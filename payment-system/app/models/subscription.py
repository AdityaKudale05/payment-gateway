from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import BigInteger, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Subscription(Base, TimestampMixin):
    """A recurring subscription backed by a Stripe Subscription object.

    `status` mirrors Stripe's subscription status string
    (incomplete / active / past_due / canceled / ...), kept in sync via
    the `customer.subscription.*` and `invoice.*` webhooks.
    """

    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    stripe_subscription_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    stripe_price_id: Mapped[str] = mapped_column(String(255), nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    current_period_end: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Unix timestamp (`created`) of the most recent Stripe event applied to this
    # row. Stripe does not guarantee event ordering, so we drop events older
    # than this to avoid a stale `updated` resurrecting a canceled subscription.
    last_event_created: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
