from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.refund import RefundRequest, RefundResponse
from app.security import require_admin
from app.services import refund_service

router = APIRouter(
    prefix="/refunds", tags=["refunds"], dependencies=[Depends(require_admin)]
)


@router.post("", response_model=RefundResponse)
def create_refund(payload: RefundRequest, db: Session = Depends(get_db)) -> RefundResponse:
    """Refund a paid order (full when no amount given, else partial)."""
    return refund_service.create_refund(db, payload)
