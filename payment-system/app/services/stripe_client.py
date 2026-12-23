"""Thin wrapper around the Stripe SDK.

This module is the *single seam* between our code and Stripe. Every network
call to Stripe goes through one of these functions, which means:

  * The API key and API version are configured in exactly one place.
  * Tests mock Stripe by monkeypatching these functions — no real HTTP.
  * Connect specifics (destination charges, the Stripe-Account header) are
    encapsulated so the service layer reads cleanly.

With ``DEMO_MODE=true`` every call is answered by ``demo_gateway`` instead, so
the whole app can be exercised without a Stripe account.

We pass an explicit ``idempotency_key`` to every mutating call so that a retried
request (network blip, our own retry) never creates a duplicate charge/refund.
"""
from __future__ import annotations

from typing import Any

import stripe

from app.config import get_settings
from app.services import demo_gateway

_settings = get_settings()

stripe.api_key = _settings.stripe_secret_key
# Pin the API version so upgrades of the SDK don't silently change payloads.
stripe.api_version = "2024-06-20"


def create_payment_intent(
    *,
    amount_minor: int,
    currency: str,
    destination_account_id: str,
    application_fee_amount: int,
    idempotency_key: str,
    metadata: dict[str, str],
    receipt_email: str | None = None,
) -> stripe.PaymentIntent:
    """Create a Connect **destination charge** on the platform account.

    Funds settle to ``destination_account_id`` and the platform keeps
    ``application_fee_amount`` (in minor units).
    """
    if get_settings().demo_mode:
        return demo_gateway.create_payment_intent()
    params: dict[str, Any] = {
        "amount": amount_minor,
        "currency": currency,
        "automatic_payment_methods": {"enabled": True},
        "transfer_data": {"destination": destination_account_id},
        "metadata": metadata,
    }
    if application_fee_amount > 0:
        params["application_fee_amount"] = application_fee_amount
    if receipt_email:
        params["receipt_email"] = receipt_email
    return stripe.PaymentIntent.create(idempotency_key=idempotency_key, **params)


def create_refund(
    *,
    payment_intent_id: str,
    amount_minor: int | None,
    idempotency_key: str,
    metadata: dict[str, str],
    reason: str | None = None,
) -> stripe.Refund:
    """Refund a PaymentIntent.

    For Connect destination charges we reverse the transfer to the connected
    account and refund the application fee proportionally, so the platform and
    merchant are both made whole.
    """
    if get_settings().demo_mode:
        return demo_gateway.create_refund()
    params: dict[str, Any] = {
        "payment_intent": payment_intent_id,
        "reverse_transfer": True,
        "refund_application_fee": True,
        "metadata": metadata,
    }
    if amount_minor is not None:
        params["amount"] = amount_minor
    if reason in {"duplicate", "fraudulent", "requested_by_customer"}:
        params["reason"] = reason
    return stripe.Refund.create(idempotency_key=idempotency_key, **params)


def create_customer(
    *, email: str, connected_account_id: str, idempotency_key: str
) -> stripe.Customer:
    """Create a Customer on the merchant's connected account."""
    if get_settings().demo_mode:
        return demo_gateway.create_customer()
    return stripe.Customer.create(
        email=email,
        idempotency_key=idempotency_key,
        stripe_account=connected_account_id,
    )


def create_price(
    *,
    product_name: str,
    amount_minor: int,
    currency: str,
    interval: str,
    connected_account_id: str,
    idempotency_key: str,
) -> stripe.Price:
    """Create a recurring Price on the merchant's connected account."""
    if get_settings().demo_mode:
        return demo_gateway.create_price()
    return stripe.Price.create(
        unit_amount=amount_minor,
        currency=currency,
        recurring={"interval": interval},
        product_data={"name": product_name},
        idempotency_key=idempotency_key,
        stripe_account=connected_account_id,
    )


def create_subscription(
    *,
    customer_id: str,
    price_id: str,
    connected_account_id: str,
    application_fee_percent: float,
    idempotency_key: str,
    metadata: dict[str, str],
) -> stripe.Subscription:
    """Create a subscription on the connected account.

    ``payment_behavior="default_incomplete"`` means the subscription starts in
    an ``incomplete`` state and returns a PaymentIntent whose client secret the
    frontend uses to collect the first payment.
    """
    if get_settings().demo_mode:
        return demo_gateway.create_subscription()
    return stripe.Subscription.create(
        customer=customer_id,
        items=[{"price": price_id}],
        application_fee_percent=application_fee_percent,
        payment_behavior="default_incomplete",
        payment_settings={"save_default_payment_method": "on_subscription"},
        expand=["latest_invoice.payment_intent"],
        metadata=metadata,
        idempotency_key=idempotency_key,
        stripe_account=connected_account_id,
    )


def cancel_subscription(
    *, subscription_id: str, connected_account_id: str
) -> stripe.Subscription:
    """Cancel immediately: no further invoices are raised."""
    if get_settings().demo_mode:
        return demo_gateway.cancel_subscription(subscription_id)
    return stripe.Subscription.cancel(
        subscription_id, stripe_account=connected_account_id
    )


def construct_event(*, payload: bytes, signature_header: str) -> stripe.Event:
    """Verify a webhook signature and return the parsed event.

    Raises ``stripe.error.SignatureVerificationError`` if the signature is
    invalid, or ``ValueError`` if the payload is malformed. Callers must treat
    either as a 400.
    """
    return stripe.Webhook.construct_event(
        payload=payload,
        sig_header=signature_header,
        secret=_settings.stripe_webhook_secret,
    )
