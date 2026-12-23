from __future__ import annotations

import uuid

from pydantic import BaseModel, EmailStr, Field


class CheckoutRequest(BaseModel):
    """Start a one-time payment for a product.

    Quantity multiplies the product's unit price. The server computes the final
    amount from the trusted product record — the client never sends a price.
    """

    product_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=1000)
    # Optional: Stripe emails the receipt here.
    customer_email: EmailStr | None = None


class CheckoutResponse(BaseModel):
    order_id: uuid.UUID
    # Stripe PaymentIntent client secret used by Stripe.js/Elements on the
    # frontend to confirm the payment.
    client_secret: str
    publishable_key: str
    amount_minor: int
    currency: str
    # The connected account the payment is routed to (frontend needs it to
    # initialise Stripe.js with the correct account for Connect).
    stripe_account_id: str
