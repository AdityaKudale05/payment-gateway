from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProcessedEvent(Base):
    """Idempotency ledger for Stripe webhook events.

    Stripe delivers events at-least-once and retries on any non-2xx response,
    so the same `evt_...` id can arrive multiple times. We insert the event id
    here inside the same transaction that mutates business state; the PRIMARY
    KEY makes a duplicate insert fail, which is our signal to skip re-processing.
    """

    __tablename__ = "processed_events"

    # Stripe event id, e.g. "evt_1P...". This is the primary key by design.
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    processed_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
