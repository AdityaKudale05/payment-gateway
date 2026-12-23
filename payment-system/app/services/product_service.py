"""Product catalogue: queries, creation and edits."""
from __future__ import annotations

import uuid

import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.errors import NotFoundError, PaymentProviderError, ValidationError
from app.logging_config import get_logger
from app.models.merchant import Merchant
from app.models.product import Product
from app.schemas.product import ProductCreate, ProductUpdate
from app.services import stripe_client
from app.utils.money import validate_amount

logger = get_logger(__name__)


def list_products(
    db: Session,
    *,
    merchant_id: uuid.UUID | None = None,
    active_only: bool = True,
) -> list[Product]:
    stmt = select(Product).options(joinedload(Product.merchant))
    if active_only:
        stmt = stmt.where(Product.active.is_(True))
    if merchant_id is not None:
        stmt = stmt.where(Product.merchant_id == merchant_id)
    stmt = stmt.order_by(Product.created_at.desc(), Product.name)
    return list(db.execute(stmt).scalars().all())


def get_product(db: Session, product_id: uuid.UUID, *, active_only: bool = False) -> Product:
    product = db.get(Product, product_id)
    if product is None or (active_only and not product.active):
        raise NotFoundError(f"product {product_id} not found")
    return product


def _check_price(amount_minor: int, currency: str) -> None:
    # Reject here rather than when a customer tries to pay.
    try:
        validate_amount(amount_minor, currency)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def create_product(db: Session, req: ProductCreate) -> Product:
    merchant = db.get(Merchant, req.merchant_id)
    if merchant is None:
        raise NotFoundError(f"merchant {req.merchant_id} not found")
    _check_price(req.amount_minor, req.currency)

    product = Product(id=uuid.uuid4(), **req.model_dump())
    if req.billing_interval is not None:
        # Creating the Stripe Price from this row keeps the advertised price
        # and the price Stripe charges identical.
        try:
            price = stripe_client.create_price(
                product_name=req.name,
                amount_minor=req.amount_minor,
                currency=req.currency,
                interval=req.billing_interval,
                connected_account_id=merchant.stripe_account_id,
                idempotency_key=f"price_{product.id}",
            )
        except stripe.error.StripeError as exc:  # type: ignore[attr-defined]
            logger.error(
                "stripe price creation failed",
                extra={"extra": {"merchant_id": str(merchant.id), "error": str(exc)}},
            )
            raise PaymentProviderError("could not create the recurring price") from exc
        product.stripe_price_id = price.id

    db.add(product)
    db.commit()
    db.refresh(product)
    logger.info("product created", extra={"extra": {"product_id": str(product.id)}})
    return product


def update_product(db: Session, product_id: uuid.UUID, req: ProductUpdate) -> Product:
    product = get_product(db, product_id)
    changes = req.model_dump(exclude_unset=True)

    new_amount = changes.get("amount_minor", product.amount_minor)
    if new_amount != product.amount_minor:
        if product.billing_interval is not None:
            raise ValidationError(
                "a subscription price is fixed in Stripe; archive this plan and create a new one"
            )
        _check_price(new_amount, product.currency)

    for field, value in changes.items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    logger.info(
        "product updated",
        extra={"extra": {"product_id": str(product.id), "fields": sorted(changes)}},
    )
    return product
