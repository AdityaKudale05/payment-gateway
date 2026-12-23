"""Read endpoints behind the admin console. Every route needs the admin key."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.customer import Customer
from app.models.merchant import Merchant
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.models.subscription import Subscription
from app.schemas.common import CurrencyStr
from app.schemas.merchant import MerchantOut
from app.schemas.order import AdminOrderDetail, AdminOrderOut, AdminOrderPage
from app.schemas.product import ProductOut
from app.schemas.stats import Stats
from app.schemas.subscription import AdminSubscriptionOut, SubscriptionOut
from app.security import require_admin
from app.services import order_service, product_service, stats_service

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/session")
def check_session() -> dict[str, str]:
    """Succeeds only with a valid key; the console uses it to sign in."""
    return {"status": "ok"}


@router.get("/stats", response_model=Stats)
def get_stats(
    days: int = Query(default=30, ge=1, le=365),
    currency: CurrencyStr | None = None,
    db: Session = Depends(get_db),
) -> Stats:
    return stats_service.get_stats(db, days=days, currency=currency)


@router.get("/merchants", response_model=list[MerchantOut])
def list_merchants(db: Session = Depends(get_db)) -> list[Merchant]:
    return list(db.scalars(select(Merchant).order_by(Merchant.name)).all())


@router.get("/products", response_model=list[ProductOut])
def list_all_products(db: Session = Depends(get_db)) -> list[Product]:
    """Every product, archived ones included."""
    return product_service.list_products(db, active_only=False)


@router.get("/orders", response_model=AdminOrderPage)
def list_orders(
    status: OrderStatus | None = None,
    merchant_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=320),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AdminOrderPage:
    """Search by customer email, product name, order id or PaymentIntent id."""
    orders, total = order_service.list_orders(
        db, status=status, merchant_id=merchant_id, query=q, limit=limit, offset=offset
    )
    return AdminOrderPage(
        items=[AdminOrderOut.model_validate(o) for o in orders], total=total
    )


@router.get("/orders/{order_id}", response_model=AdminOrderDetail)
def get_order(order_id: uuid.UUID, db: Session = Depends(get_db)) -> Order:
    """One order with its refund history."""
    return order_service.get_order(db, order_id)


@router.get("/subscriptions", response_model=list[AdminSubscriptionOut])
def list_subscriptions(
    limit: int = Query(default=100, ge=1, le=200), db: Session = Depends(get_db)
) -> list[AdminSubscriptionOut]:
    """Newest subscriptions with who bought what."""
    rows = db.execute(
        select(Subscription, Customer.email, Merchant.name, Product)
        .join(Customer, Customer.id == Subscription.customer_id)
        .join(Merchant, Merchant.id == Subscription.merchant_id)
        .outerjoin(Product, Product.stripe_price_id == Subscription.stripe_price_id)
        .order_by(Subscription.created_at.desc(), Subscription.id)
        .limit(limit)
    ).all()
    return [
        AdminSubscriptionOut(
            **SubscriptionOut.model_validate(sub).model_dump(),
            customer_email=email,
            merchant_name=merchant_name,
            product_name=product.name if product else None,
            amount_minor=product.amount_minor if product else None,
            currency=product.currency if product else None,
            billing_interval=product.billing_interval if product else None,
            created_at=sub.created_at,
        )
        for sub, email, merchant_name, product in rows
    ]
