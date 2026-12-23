"""A stand-in for Stripe, used only when DEMO_MODE=true.

Each function returns an object shaped like the Stripe one the services read.
Ids start with `*_demo_`, so demo rows are recognisable in the database and the
demo payment endpoint can refuse to touch a real payment.
"""
from __future__ import annotations

import time
import uuid
from typing import Any


class DemoObject(dict):
    """Supports both obj["id"] and obj.id, like a StripeObject."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _id(prefix: str) -> str:
    return f"{prefix}_demo_{uuid.uuid4().hex[:20]}"


def create_payment_intent() -> DemoObject:
    intent_id = _id("pi")
    return DemoObject(id=intent_id, client_secret=f"{intent_id}_secret_demo")


def create_refund() -> DemoObject:
    return DemoObject(id=_id("re"))


def create_customer() -> DemoObject:
    return DemoObject(id=_id("cus"))


def create_price() -> DemoObject:
    return DemoObject(id=_id("price"))


def create_subscription() -> DemoObject:
    return DemoObject(
        id=_id("sub"),
        status="incomplete",
        created=int(time.time()),
        current_period_end=None,
        latest_invoice=DemoObject(payment_intent=create_payment_intent()),
    )


def cancel_subscription(subscription_id: str) -> DemoObject:
    return DemoObject(id=subscription_id, status="canceled", canceled_at=int(time.time()))


def event(event_type: str, obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": _id("evt"),
        "type": event_type,
        "created": int(time.time()),
        "data": {"object": obj},
    }
