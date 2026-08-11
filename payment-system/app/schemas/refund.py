from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.schemas.order import OrderOut


class RefundRequest(BaseModel):
    """Refund an order.

    `amount_minor` is optional: omit it for a full refund, or pass a value for
    a partial refund (must be <= the order amount, validated server-side).
    """

    order_id: uuid.UUID
    amount_minor: int | None = Field(default=None, gt=0, le=10**12)
    reason: str | None = Field(default=None, max_length=500)
    # Optional client-supplied idempotency token. Pass a stable value to make a
    # network retry of the SAME logical refund safe (it won't create a second
    # refund). Omit it and the server generates a unique token per request, so
    # two DISTINCT refunds of the same amount never collide.
    client_request_id: str | None = Field(default=None, min_length=1, max_length=200)


class RefundResponse(BaseModel):
    stripe_refund_id: str
    order: OrderOut
