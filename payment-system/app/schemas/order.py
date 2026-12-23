from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from app.models.order import OrderStatus
from app.schemas.common import UtcDatetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_name: str
    product_id: uuid.UUID | None
    product_name: str | None
    quantity: int
    amount_minor: int
    refunded_amount_minor: int
    currency: str
    status: OrderStatus
    stripe_payment_intent_id: str | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class RefundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount_minor: int
    reason: str | None
    status: str
    client_request_id: str
    stripe_refund_id: str | None
    created_at: UtcDatetime


class AdminOrderOut(OrderOut):
    """Adds customer details that the public order lookup must not expose."""

    customer_email: str | None


class AdminOrderDetail(AdminOrderOut):
    refunds: list[RefundOut]


class AdminOrderPage(BaseModel):
    items: list[AdminOrderOut]
    total: int
