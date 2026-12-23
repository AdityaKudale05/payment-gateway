from __future__ import annotations

from pydantic import BaseModel


class DayPoint(BaseModel):
    date: str  # YYYY-MM-DD, UTC
    gross_minor: int
    orders: int


class TopProduct(BaseModel):
    name: str
    gross_minor: int
    orders: int


class Stats(BaseModel):
    """Dashboard figures for one currency over the last `days` days."""

    currency: str
    currencies: list[str]
    days: int
    gross_minor: int
    previous_gross_minor: int
    refunded_minor: int
    net_minor: int
    sales: int
    orders_by_status: dict[str, int]
    active_subscriptions: int  # current total, across all currencies
    series: list[DayPoint]
    top_products: list[TopProduct]
