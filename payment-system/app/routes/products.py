from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.product import Product
from app.schemas.product import ProductCreate, ProductOut, ProductUpdate
from app.security import require_admin
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=list[ProductOut])
def list_products(
    merchant_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[Product]:
    """List active products, optionally filtered by merchant."""
    return product_service.list_products(db, merchant_id=merchant_id, active_only=True)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: uuid.UUID, db: Session = Depends(get_db)) -> Product:
    """Look up one active product."""
    return product_service.get_product(db, product_id, active_only=True)


@router.post(
    "",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)) -> Product:
    """Create a product for a merchant (price stored in minor units)."""
    return product_service.create_product(db, payload)


@router.patch(
    "/{product_id}", response_model=ProductOut, dependencies=[Depends(require_admin)]
)
def update_product(
    product_id: uuid.UUID, payload: ProductUpdate, db: Session = Depends(get_db)
) -> Product:
    """Edit a product, or archive/restore it with `active`."""
    return product_service.update_product(db, product_id, payload)
