from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import AmountMinor, CurrencyStr


class ProductCreate(BaseModel):
    merchant_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    amount_minor: AmountMinor
    currency: CurrencyStr


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    name: str
    description: str | None
    amount_minor: int
    currency: str
    active: bool
