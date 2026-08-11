from __future__ import annotations

import uuid

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Merchant(Base, TimestampMixin):
    """A seller onboarded onto the platform via Stripe Connect.

    `stripe_account_id` is the connected account (acct_...) that funds are
    routed to via destination charges.
    """

    __tablename__ = "merchants"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    stripe_account_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    # ISO-4217 code, lowercase (Stripe convention), e.g. "usd", "eur", "inr".
    default_currency: Mapped[str] = mapped_column(String(3), nullable=False)

    products: Mapped[list["Product"]] = relationship(  # noqa: F821
        back_populates="merchant", cascade="all, delete-orphan"
    )
