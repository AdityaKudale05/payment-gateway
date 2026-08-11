from __future__ import annotations

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SubscriptionCreateRequest(BaseModel):
    """Start a subscription for a customer on a merchant's Stripe Price."""

    merchant_id: uuid.UUID
    customer_email: EmailStr
    # A Stripe Price id (price_...) that lives on the merchant's connected
    # account. Recurring prices are created in Stripe, not in this app.
    stripe_price_id: str = Field(min_length=1, max_length=255)


class SubscriptionCreateResponse(BaseModel):
    subscription_id: uuid.UUID
    stripe_subscription_id: str
    status: str
    # client_secret of the first invoice's PaymentIntent (present when the
    # subscription is created "incomplete" and needs a first payment).
    client_secret: str | None
    publishable_key: str
    stripe_account_id: str


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    customer_id: uuid.UUID
    stripe_subscription_id: str
    stripe_price_id: str
    status: str
    current_period_end: dt.datetime | None
