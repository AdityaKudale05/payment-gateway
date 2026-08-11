"""Recurring subscriptions via Stripe Billing on connected accounts.

The Stripe Price (price_...) is expected to already exist on the merchant's
connected account. We create/reuse a Customer, then create the subscription
with ``default_incomplete`` so the frontend can confirm the first payment using
the returned client secret.
"""
from __future__ import annotations

import datetime as dt

import stripe
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError, PaymentProviderError
from app.logging_config import get_logger
from app.models.customer import Customer
from app.models.merchant import Merchant
from app.models.subscription import Subscription
from app.schemas.subscription import SubscriptionCreateRequest, SubscriptionCreateResponse
from app.services import stripe_client

logger = get_logger(__name__)


def _to_datetime(unix_ts: int | None) -> dt.datetime | None:
    if unix_ts is None:
        return None
    return dt.datetime.fromtimestamp(unix_ts, tz=dt.timezone.utc)


def _get_or_create_customer(db: Session, merchant: Merchant, email: str) -> Customer:
    existing = db.execute(
        select(Customer).where(
            Customer.merchant_id == merchant.id, Customer.email == email
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    stripe_customer = stripe_client.create_customer(
        email=email,
        connected_account_id=merchant.stripe_account_id,
        idempotency_key=f"cust_{merchant.id}_{email}",
    )
    customer = Customer(
        merchant_id=merchant.id,
        email=email,
        stripe_customer_id=stripe_customer.id,
    )
    db.add(customer)
    try:
        db.flush()
    except IntegrityError:
        # Concurrent create won the race — reuse the persisted row.
        db.rollback()
        customer = db.execute(
            select(Customer).where(
                Customer.merchant_id == merchant.id, Customer.email == email
            )
        ).scalar_one()
    return customer


def create_subscription(
    db: Session, req: SubscriptionCreateRequest
) -> SubscriptionCreateResponse:
    settings = get_settings()

    merchant = db.get(Merchant, req.merchant_id)
    if merchant is None:
        raise NotFoundError(f"merchant {req.merchant_id} not found")

    customer = _get_or_create_customer(db, merchant, str(req.customer_email))

    try:
        stripe_sub = stripe_client.create_subscription(
            customer_id=customer.stripe_customer_id,
            price_id=req.stripe_price_id,
            connected_account_id=merchant.stripe_account_id,
            application_fee_percent=settings.platform_fee_percent,
            idempotency_key=f"sub_{customer.id}_{req.stripe_price_id}",
            metadata={"merchant_id": str(merchant.id), "customer_id": str(customer.id)},
        )
    except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
        db.rollback()
        logger.error(
            "stripe subscription creation failed",
            extra={"extra": {"merchant_id": str(merchant.id), "error": str(exc)}},
        )
        raise PaymentProviderError("could not create subscription") from exc

    # Idempotent: a double-submit (or a Stripe idempotent replay returning the
    # ORIGINAL subscription) must not violate the unique stripe_subscription_id
    # constraint. Reuse the existing row if we've already recorded this sub.
    subscription = db.execute(
        select(Subscription).where(
            Subscription.stripe_subscription_id == stripe_sub.id
        )
    ).scalar_one_or_none()
    if subscription is None:
        subscription = Subscription(
            merchant_id=merchant.id,
            customer_id=customer.id,
            stripe_subscription_id=stripe_sub.id,
            stripe_price_id=req.stripe_price_id,
            status=stripe_sub.status,
            current_period_end=_to_datetime(stripe_sub.get("current_period_end")),
            last_event_created=stripe_sub.get("created"),
        )
        db.add(subscription)
        try:
            db.flush()
        except IntegrityError:
            # Concurrent create won the race — reuse the persisted row.
            db.rollback()
            subscription = db.execute(
                select(Subscription).where(
                    Subscription.stripe_subscription_id == stripe_sub.id
                )
            ).scalar_one()
    else:
        # Refresh a few fields in case the replay reflects newer state.
        subscription.status = stripe_sub.status
        subscription.current_period_end = _to_datetime(
            stripe_sub.get("current_period_end")
        )
    db.commit()
    db.refresh(subscription)

    client_secret = _extract_client_secret(stripe_sub)

    logger.info(
        "subscription created",
        extra={
            "extra": {
                "subscription_id": str(subscription.id),
                "stripe_subscription_id": stripe_sub.id,
                "status": stripe_sub.status,
            }
        },
    )
    return SubscriptionCreateResponse(
        subscription_id=subscription.id,
        stripe_subscription_id=stripe_sub.id,
        status=stripe_sub.status,
        client_secret=client_secret,
        publishable_key=settings.stripe_publishable_key,
        stripe_account_id=merchant.stripe_account_id,
    )


def _extract_client_secret(stripe_sub) -> str | None:
    """Pull the first invoice's PaymentIntent client secret, if present."""
    invoice = stripe_sub.get("latest_invoice")
    if not invoice or not isinstance(invoice, dict):
        return None
    intent = invoice.get("payment_intent")
    if not intent or not isinstance(intent, dict):
        return None
    return intent.get("client_secret")
