"""Read-only product queries."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models.product import Product


def list_products(
    db: Session,
    *,
    merchant_id: uuid.UUID | None = None,
    active_only: bool = True,
) -> list[Product]:
    stmt = select(Product)
    if active_only:
        stmt = stmt.where(Product.active.is_(True))
    if merchant_id is not None:
        stmt = stmt.where(Product.merchant_id == merchant_id)
    stmt = stmt.order_by(Product.created_at.desc())
    return list(db.execute(stmt).scalars().all())


def get_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise NotFoundError(f"product {product_id} not found")
    return product
