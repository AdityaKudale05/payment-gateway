"""Simulated payment confirmation. Exists only while DEMO_MODE=true.

It plays the part of the customer's card and of Stripe's webhook: the resulting
event goes through the same handler, idempotency ledger included, that real
events use.
"""
from __future__ import annotations

import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db
from app.errors import ConflictError, NotFoundError
from app.models.subscription import Subscription
from app.schemas.order import OrderOut
from app.schemas.subscription import SubscriptionOut
from app.services import demo_gateway, order_service, webhook_service

_MONTH_SECONDS = 30 * 24 * 60 * 60


def require_demo_mode() -> None:
    if not get_settings().demo_mode:
        raise NotFoundError("not found")


router = APIRouter(prefix="/demo", tags=["demo"], dependencies=[Depends(require_demo_mode)])


class DemoPayment(BaseModel):
    outcome: Literal["succeeded", "declined"]


@router.post("/orders/{order_id}/pay", response_model=OrderOut)
def pay_order(order_id: uuid.UUID, payload: DemoPayment, db: Session = Depends(get_db)):
    order = order_service.get_order(db, order_id)
    intent_id = order.stripe_payment_intent_id or ""
    if not intent_id.startswith("pi_demo_"):
        raise ConflictError("this order was not created in demo mode")
    event_type = (
        "payment_intent.succeeded"
        if payload.outcome == "succeeded"
        else "payment_intent.payment_failed"
    )
    webhook_service.process_event(db, demo_gateway.event(event_type, {"id": intent_id}))
    db.refresh(order)
    return order


@router.post("/subscriptions/{subscription_id}/pay", response_model=SubscriptionOut)
def pay_subscription(
    subscription_id: uuid.UUID, payload: DemoPayment, db: Session = Depends(get_db)
):
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        raise NotFoundError(f"subscription {subscription_id} not found")
    if not subscription.stripe_subscription_id.startswith("sub_demo_"):
        raise ConflictError("this subscription was not created in demo mode")
    # Like Stripe, a declined first payment leaves the subscription incomplete.
    if payload.outcome == "succeeded" and subscription.status == "incomplete":
        webhook_service.process_event(
            db,
            demo_gateway.event(
                "customer.subscription.updated",
                {
                    "id": subscription.stripe_subscription_id,
                    "status": "active",
                    "current_period_end": int(time.time()) + _MONTH_SECONDS,
                },
            ),
        )
        db.refresh(subscription)
    return subscription
