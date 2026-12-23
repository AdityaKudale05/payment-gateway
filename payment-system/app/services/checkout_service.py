"""One-time payment checkout.

Flow:
  1. Load the product (trusted price) and its merchant (connected account).
  2. Compute the total and the platform's application fee using integer math.
  3. Persist a `pending` Order.
  4. Create a Stripe PaymentIntent (destination charge) with an idempotency key
     derived from the order id.
  5. Store the PaymentIntent id on the order and commit.

The client never sends a price — we always charge the amount stored on the
product row, so a tampered request cannot change what is charged.
"""
from __future__ import annotations

import uuid

import stripe

from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError, PaymentProviderError, ValidationError
from app.logging_config import get_logger
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.schemas.checkout import CheckoutRequest, CheckoutResponse
from app.services import stripe_client
from app.utils.money import format_amount, validate_amount

logger = get_logger(__name__)


def _application_fee(amount_minor: int, fee_percent: float) -> int:
    """Platform fee in minor units using integer-only arithmetic.

    We convert the percentage to basis points (1% = 100 bps) so the whole
    computation stays in integers and never touches floating point money.
    """
    fee_bps = round(fee_percent * 100)  # e.g. 10.0% -> 1000 bps
    return amount_minor * fee_bps // 10_000


def create_checkout(db: Session, req: CheckoutRequest) -> CheckoutResponse:
    settings = get_settings()

    product: Product | None = db.get(Product, req.product_id)
    if product is None or not product.active:
        raise NotFoundError(f"active product {req.product_id} not found")

    if product.billing_interval is not None:
        raise ValidationError("this product is a subscription; use POST /subscriptions")

    merchant = product.merchant
    amount_minor = product.amount_minor * req.quantity
    currency = product.currency

    # Defense in depth: schema already guarantees a positive unit price, but we
    # re-validate the computed total against currency rules.
    try:
        validate_amount(amount_minor, currency)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    fee = _application_fee(amount_minor, settings.platform_fee_percent)

    order = Order(
        id=uuid.uuid4(),
        merchant_id=merchant.id,
        product_id=product.id,
        quantity=req.quantity,
        customer_email=req.customer_email,
        amount_minor=amount_minor,
        currency=currency,
        status=OrderStatus.pending,
    )
    db.add(order)
    db.flush()  # assigns/validates the row without ending the transaction

    try:
        intent = stripe_client.create_payment_intent(
            amount_minor=amount_minor,
            currency=currency,
            destination_account_id=merchant.stripe_account_id,
            application_fee_amount=fee,
            idempotency_key=f"pi_create_{order.id}",
            metadata={
                "order_id": str(order.id),
                "merchant_id": str(merchant.id),
                "product_id": str(product.id),
            },
            receipt_email=req.customer_email,
        )
    except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
        db.rollback()
        logger.error(
            "stripe payment intent creation failed",
            extra={"extra": {"order_id": str(order.id), "error": str(exc)}},
        )
        raise PaymentProviderError("could not create payment intent") from exc

    order.stripe_payment_intent_id = intent.id
    db.commit()

    logger.info(
        "checkout created",
        extra={
            "extra": {
                "order_id": str(order.id),
                "merchant_id": str(merchant.id),
                "amount": format_amount(amount_minor, currency),
                "application_fee": format_amount(fee, currency),
                "payment_intent_id": intent.id,
            }
        },
    )

    return CheckoutResponse(
        order_id=order.id,
        client_secret=intent.client_secret,
        publishable_key=settings.stripe_publishable_key,
        amount_minor=amount_minor,
        currency=currency,
        stripe_account_id=merchant.stripe_account_id,
    )
