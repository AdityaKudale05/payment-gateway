from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.checkout import CheckoutRequest, CheckoutResponse
from app.services import checkout_service

router = APIRouter(prefix="/checkout", tags=["checkout"])


@router.post("", response_model=CheckoutResponse)
def create_checkout(payload: CheckoutRequest, db: Session = Depends(get_db)) -> CheckoutResponse:
    """Create a pending order + Stripe PaymentIntent, returning the client secret."""
    return checkout_service.create_checkout(db, payload)
