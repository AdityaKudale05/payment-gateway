from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import AmountMinor, CurrencyStr


class ProductCreate(BaseModel):
    merchant_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    amount_minor: AmountMinor
    currency: CurrencyStr
    # Omit for a one-time product; set it to sell the product as a subscription.
    billing_interval: Literal["month", "year"] | None = None


class ProductUpdate(BaseModel):
    """Partial update; omitted fields keep their value."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    amount_minor: AmountMinor | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def _only_description_can_be_cleared(self) -> "ProductUpdate":
        for field in self.model_fields_set - {"description"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_name: str
    name: str
    description: str | None
    amount_minor: int
    currency: str
    billing_interval: str | None
    stripe_price_id: str | None
    active: bool
