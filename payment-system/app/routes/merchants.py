"""Merchant onboarding endpoints (multi-merchant / Stripe Connect).

In a full product this would drive Stripe Connect account onboarding
(`Account.create` + onboarding links). Here we accept an already-created
connected account id so the rest of the flow can be exercised locally.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.logging_config import get_logger
from app.models.merchant import Merchant
from app.schemas.merchant import MerchantCreate, MerchantOut

router = APIRouter(prefix="/merchants", tags=["merchants"])
logger = get_logger(__name__)


@router.post("", response_model=MerchantOut, status_code=status.HTTP_201_CREATED)
def create_merchant(payload: MerchantCreate, db: Session = Depends(get_db)) -> Merchant:
    merchant = Merchant(
        name=payload.name,
        stripe_account_id=payload.stripe_account_id,
        default_currency=payload.default_currency,
    )
    db.add(merchant)
    db.commit()
    db.refresh(merchant)
    logger.info("merchant created", extra={"extra": {"merchant_id": str(merchant.id)}})
    return merchant
