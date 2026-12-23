from __future__ import annotations

import uuid

from sqlalchemy import BigInteger, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Product(Base, TimestampMixin):
    """A sellable item belonging to a merchant.

    Price is stored as an integer amount in the currency's *minor units*
    (cents, paise, ...). We never store money as a float.
    """

    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Integer minor units. BigInteger keeps headroom for zero-decimal
    # currencies (e.g. a large JPY amount).
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # None = one-time purchase; "month" / "year" = sold as a subscription.
    billing_interval: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # The recurring Stripe Price on the merchant's connected account.
    stripe_price_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )

    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    merchant: Mapped["Merchant"] = relationship(  # noqa: F821
        back_populates="products"
    )

    @property
    def merchant_name(self) -> str:
        return self.merchant.name
