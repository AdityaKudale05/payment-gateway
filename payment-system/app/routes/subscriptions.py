from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.errors import NotFoundError
from app.models.subscription import Subscription
from app.schemas.subscription import (
    SubscriptionCreateRequest,
    SubscriptionCreateResponse,
    SubscriptionOut,
)
from app.security import require_admin
from app.services import subscription_service

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


@router.post("", response_model=SubscriptionCreateResponse)
def create_subscription(
    payload: SubscriptionCreateRequest, db: Session = Depends(get_db)
) -> SubscriptionCreateResponse:
    """Create a subscription and return the first-payment client secret."""
    return subscription_service.create_subscription(db, payload)


@router.get("/{subscription_id}", response_model=SubscriptionOut)
def get_subscription(subscription_id: uuid.UUID, db: Session = Depends(get_db)) -> Subscription:
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        raise NotFoundError(f"subscription {subscription_id} not found")
    return subscription


@router.post(
    "/{subscription_id}/cancel",
    response_model=SubscriptionOut,
    dependencies=[Depends(require_admin)],
)
def cancel_subscription(
    subscription_id: uuid.UUID, db: Session = Depends(get_db)
) -> Subscription:
    """Cancel a subscription immediately (admin)."""
    return subscription_service.cancel_subscription(db, subscription_id)
