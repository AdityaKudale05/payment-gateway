"""Import every model so that `Base.metadata` is fully populated.

Alembic and the test bootstrap both import this module to discover the schema.
"""
from app.models.customer import Customer
from app.models.merchant import Merchant
from app.models.order import Order, OrderStatus
from app.models.processed_event import ProcessedEvent
from app.models.product import Product
from app.models.refund import Refund, RefundStatus
from app.models.subscription import Subscription

__all__ = [
    "Customer",
    "Merchant",
    "Order",
    "OrderStatus",
    "ProcessedEvent",
    "Product",
    "Refund",
    "RefundStatus",
    "Subscription",
]
