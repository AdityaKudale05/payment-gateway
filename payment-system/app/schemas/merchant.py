from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import CurrencyStr


class MerchantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    stripe_account_id: str = Field(min_length=1, max_length=255)
    default_currency: CurrencyStr


class MerchantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    stripe_account_id: str
    default_currency: str
