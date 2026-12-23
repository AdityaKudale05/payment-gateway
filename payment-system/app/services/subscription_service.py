"""Recurring subscriptions via Stripe Billing on connected accounts.

The Stripe Price (price_...) is expected to already exist on the merchant's
connected account. We create/reuse a Customer, then create the subscription
with ``default_incomplete`` so the frontend can confirm the first payment using
the returned client secret.
"""
from __future__ import annotations

import datetime as dt
import uuid

import stripe
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import ConflictError, NotFoundError, PaymentProviderError
from app.logging_config import get_logger
from app.models.customer import Customer
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.subscription import Subscription
from app.schemas.subscription import SubscriptionCreateRequest, SubscriptionCreateResponse
from app.services import stripe_client

logger = get_logger(__name__)

# Stripe statuses for a subscription that is over and can't be revived.
_ENDED = ("canceled", "incomplete_expired")
# Statuses where the customer already has the plan.
_LIVE = ("active", "trialing", "past_due", "unpaid", "paused")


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

    try:
        stripe_customer = stripe_client.create_customer(
            email=email,
            connected_account_id=merchant.stripe_account_id,
            idempotency_key=f"cust_{merchant.id}_{email}",
        )
    except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
        logger.error(
            "stripe customer creation failed",
            extra={"extra": {"merchant_id": str(merchant.id), "error": str(exc)}},
        )
        raise PaymentProviderError("could not create customer") from exc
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

    product = db.execute(
        select(Product).where(Product.stripe_price_id == req.stripe_price_id)
    ).scalar_one_or_none()
    if product is not None and not product.active:
        raise NotFoundError("this plan is no longer available")

    # Lowercased so Buyer@x.com and buyer@x.com are one customer.
    customer = _get_or_create_customer(db, merchant, req.customer_email.lower())

    counts = dict(
        db.execute(
            select(Subscription.status, func.count())
            .where(
                Subscription.customer_id == customer.id,
                Subscription.stripe_price_id == req.stripe_price_id,
            )
            .group_by(Subscription.status)
        ).all()
    )
    if any(counts.get(s) for s in _LIVE):
        raise ConflictError("this customer is already subscribed to this plan")
    # A new key after each ended subscription. With a fixed key, Stripe would
    # replay the canceled subscription to anyone re-subscribing within a day.
    ended = sum(counts.get(s, 0) for s in _ENDED)

    try:
        stripe_sub = stripe_client.create_subscription(
            customer_id=customer.stripe_customer_id,
            price_id=req.stripe_price_id,
            connected_account_id=merchant.stripe_account_id,
            application_fee_percent=settings.platform_fee_percent,
            idempotency_key=f"sub_{customer.id}_{req.stripe_price_id}_{ended}",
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


def cancel_subscription(db: Session, subscription_id: uuid.UUID) -> Subscription:
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        raise NotFoundError(f"subscription {subscription_id} not found")
    if subscription.status in _ENDED:
        raise ConflictError("subscription has already ended")
    merchant = db.get(Merchant, subscription.merchant_id)

    try:
        stripe_sub = stripe_client.cancel_subscription(
            subscription_id=subscription.stripe_subscription_id,
            connected_account_id=merchant.stripe_account_id,
        )
    except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
        logger.error(
            "stripe subscription cancel failed",
            extra={"extra": {"subscription_id": str(subscription_id), "error": str(exc)}},
        )
        raise PaymentProviderError("could not cancel subscription") from exc

    # Show the result now; customer.subscription.deleted confirms it later.
    # Recording the time means a late `updated` event can't revive it.
    db.refresh(subscription, with_for_update=True)
    subscription.status = stripe_sub.status
    canceled_at = stripe_sub.get("canceled_at")
    if canceled_at is not None:
        subscription.last_event_created = max(
            subscription.last_event_created or 0, canceled_at
        )
    db.commit()
    db.refresh(subscription)
    logger.info(
        "subscription canceled",
        extra={"extra": {"subscription_id": str(subscription_id)}},
    )
    return subscription


def _extract_client_secret(stripe_sub) -> str | None:
    """Pull the first invoice's PaymentIntent client secret, if present."""
    invoice = stripe_sub.get("latest_invoice")
    if not invoice or not isinstance(invoice, dict):
        return None
    intent = invoice.get("payment_intent")
    if not intent or not isinstance(intent, dict):
        return None
    return intent.get("client_secret")
