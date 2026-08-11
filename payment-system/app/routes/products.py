from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.errors import NotFoundError
from app.logging_config import get_logger
from app.models.merchant import Merchant
from app.models.product import Product
from app.schemas.product import ProductCreate, ProductOut
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"])
logger = get_logger(__name__)


@router.get("", response_model=list[ProductOut])
def list_products(
    merchant_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[Product]:
    """List active products, optionally filtered by merchant."""
    return product_service.list_products(db, merchant_id=merchant_id, active_only=True)


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)) -> Product:
    """Create a product for a merchant (price stored in minor units)."""
    if db.get(Merchant, payload.merchant_id) is None:
        raise NotFoundError(f"merchant {payload.merchant_id} not found")
    product = Product(
        merchant_id=payload.merchant_id,
        name=payload.name,
        description=payload.description,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    logger.info("product created", extra={"extra": {"product_id": str(product.id)}})
    return product
