from __future__ import annotations

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict

from app.models.order import OrderStatus


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    product_id: uuid.UUID | None
    amount_minor: int
    refunded_amount_minor: int
    currency: str
    status: OrderStatus
    stripe_payment_intent_id: str | None
    created_at: dt.datetime
    updated_at: dt.datetime
