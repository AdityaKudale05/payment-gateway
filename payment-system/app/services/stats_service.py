"""Aggregates for the admin dashboard.

Amounts in different currencies are never added together: every money figure is
for one currency. Days are UTC days, counted by when the order was created.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.models.subscription import Subscription
from app.schemas.stats import DayPoint, Stats, TopProduct

# A refunded order was still a sale; refunds are reported separately.
_SOLD = (OrderStatus.paid, OrderStatus.refunded)


def _currencies(db: Session) -> list[str]:
    """Every currency in use, busiest first."""
    rows = db.execute(
        select(Order.currency).group_by(Order.currency).order_by(func.count().desc())
    ).scalars().all()
    unsold = db.execute(select(Product.currency).distinct()).scalars().all()
    return list(rows) + sorted(set(unsold) - set(rows))


def get_stats(db: Session, *, days: int, currency: str | None = None) -> Stats:
    currencies = _currencies(db)
    currency = currency or (currencies[0] if currencies else "usd")

    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - dt.timedelta(days=days - 1)
    previous_start = start - dt.timedelta(days=days)
    in_range = (Order.currency == currency, Order.created_at >= start)

    gross, refunded, sales = db.execute(
        select(
            func.coalesce(func.sum(Order.amount_minor), 0),
            func.coalesce(func.sum(Order.refunded_amount_minor), 0),
            func.count(),
        ).where(*in_range, Order.status.in_(_SOLD))
    ).one()
    previous_gross = db.scalar(
        select(func.coalesce(func.sum(Order.amount_minor), 0)).where(
            Order.currency == currency,
            Order.created_at >= previous_start,
            Order.created_at < start,
            Order.status.in_(_SOLD),
        )
    )

    by_status = {s.value: 0 for s in OrderStatus}
    for status, count in db.execute(
        select(Order.status, func.count()).where(*in_range).group_by(Order.status)
    ):
        by_status[status.value] = count

    created_at = Order.created_at
    if db.get_bind().dialect.name == "postgresql":
        # PostgreSQL would otherwise use the server's own time zone.
        created_at = func.timezone(literal_column("'UTC'"), created_at)
    day = func.date(created_at)
    per_day = {
        str(d): (int(amount), count)
        for d, amount, count in db.execute(
            select(day, func.sum(Order.amount_minor), func.count())
            .where(*in_range, Order.status.in_(_SOLD))
            .group_by(day)
        )
    }
    series = []
    for i in range(days):  # include days without sales, so the axis is honest
        date = (start + dt.timedelta(days=i)).date().isoformat()
        amount, count = per_day.get(date, (0, 0))
        series.append(DayPoint(date=date, gross_minor=amount, orders=count))

    revenue = func.sum(Order.amount_minor)
    top = db.execute(
        select(Product.name, revenue, func.count())
        .join(Product, Product.id == Order.product_id)
        .where(*in_range, Order.status.in_(_SOLD))
        .group_by(Product.id, Product.name)
        .order_by(revenue.desc())
        .limit(5)
    ).all()

    return Stats(
        currency=currency,
        currencies=currencies,
        days=days,
        gross_minor=int(gross),
        previous_gross_minor=int(previous_gross or 0),
        refunded_minor=int(refunded),
        net_minor=int(gross) - int(refunded),
        sales=sales,
        orders_by_status=by_status,
        active_subscriptions=db.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.status.in_(("active", "trialing")))
        )
        or 0,
        series=series,
        top_products=[
            TopProduct(name=n, gross_minor=int(g), orders=c) for n, g, c in top
        ],
    )
