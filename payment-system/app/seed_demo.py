"""Fill an empty database with sample merchants, products and past orders.

Usage (needs DEMO_MODE=true):  python -m app.seed_demo

The history is invented so the dashboard has something to show. It is only ever
written to an empty database, never next to real merchants.
"""
from __future__ import annotations

import datetime as dt
import random
import uuid

from sqlalchemy import func, select

from app.config import get_settings
from app.db.session import SessionLocal
from app.models.customer import Customer
from app.models.merchant import Merchant
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.models.refund import Refund, RefundStatus
from app.models.subscription import Subscription
from app.services import demo_gateway

HISTORY_DAYS = 60

# (merchant, currency, [(product, description, minor units, billing interval)])
CATALOGUE = [
    (
        "Northwind Studio",
        "inr",
        [
            ("Brand Starter Kit", "Logo, palette and type system, ready to use.", 499900, None),
            ("Icon Library", "1,200 line icons as SVG and Figma components.", 149900, None),
            ("Landing Page Template", "Responsive page with eight editable sections.", 249900, None),
            ("Studio Membership", "Every new template and icon set, each month.", 79900, "month"),
        ],
    ),
    (
        "Harbor Analytics",
        "usd",
        [
            ("Data Audit", "A one-off review of your tracking setup.", 24900, None),
            ("Dashboard Pack", "Twelve ready-made reports for product teams.", 5900, None),
            ("Harbor Pro", "Unlimited reports with 24-month retention.", 2900, "month"),
            ("Harbor Pro Annual", "The Pro plan, billed once a year.", 29000, "year"),
        ],
    ),
]
PEOPLE = ["asha", "ben", "chloe", "dev", "elena", "farhan", "grace", "hiro", "isha", "jonas"]


def main() -> None:
    if not get_settings().demo_mode:
        raise SystemExit("Refusing to seed: set DEMO_MODE=true in .env first.")

    rng = random.Random(7)  # same sample data every time
    now = dt.datetime.now(dt.timezone.utc)

    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Merchant)):
            raise SystemExit("Nothing to do: the database already has merchants.")

        one_time: list[Product] = []
        plans: list[Product] = []
        for name, currency, products in CATALOGUE:
            merchant = Merchant(
                id=uuid.uuid4(),
                name=name,
                stripe_account_id=f"acct_demo_{uuid.uuid4().hex[:12]}",
                default_currency=currency,
            )
            db.add(merchant)
            for title, description, amount, interval in products:
                product = Product(
                    id=uuid.uuid4(),
                    merchant_id=merchant.id,
                    name=title,
                    description=description,
                    amount_minor=amount,
                    currency=currency,
                    billing_interval=interval,
                    stripe_price_id=demo_gateway.create_price().id if interval else None,
                )
                db.add(product)
                (plans if interval else one_time).append(product)
        db.flush()

        orders = 0
        for age in range(HISTORY_DAYS, -1, -1):
            for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 4])):
                created = now - dt.timedelta(days=age, minutes=rng.randint(1, 600))
                product = rng.choice(one_time)
                quantity = rng.choice([1, 1, 1, 2])
                total = product.amount_minor * quantity
                status = rng.choices(
                    [OrderStatus.paid, OrderStatus.failed, OrderStatus.refunded],
                    weights=[86, 8, 6],
                )[0]
                refunded = total if status == OrderStatus.refunded else 0
                order = Order(
                    id=uuid.uuid4(),
                    merchant_id=product.merchant_id,
                    product_id=product.id,
                    quantity=quantity,
                    customer_email=f"{rng.choice(PEOPLE)}@example.com",
                    amount_minor=total,
                    refunded_amount_minor=refunded,
                    currency=product.currency,
                    status=status,
                    stripe_payment_intent_id=demo_gateway.create_payment_intent().id,
                    created_at=created,
                    updated_at=created,
                )
                db.add(order)
                db.flush()
                if refunded:
                    db.add(
                        Refund(
                            order_id=order.id,
                            amount_minor=refunded,
                            reason="requested_by_customer",
                            status=RefundStatus.succeeded.value,
                            client_request_id=uuid.uuid4().hex,
                            stripe_refund_id=demo_gateway.create_refund().id,
                            created_at=created,
                            updated_at=created,
                        )
                    )
                orders += 1

        subscriptions = 0
        for plan in plans:
            for person in rng.sample(PEOPLE, 3):
                email = f"{person}@example.com"
                customer = db.scalar(
                    select(Customer).where(
                        Customer.merchant_id == plan.merchant_id, Customer.email == email
                    )
                )
                if customer is None:
                    customer = Customer(
                        id=uuid.uuid4(),
                        merchant_id=plan.merchant_id,
                        email=email,
                        stripe_customer_id=demo_gateway.create_customer().id,
                    )
                    db.add(customer)
                    db.flush()
                created = now - dt.timedelta(days=rng.randint(1, 25))
                period = 365 if plan.billing_interval == "year" else 30
                db.add(
                    Subscription(
                        merchant_id=plan.merchant_id,
                        customer_id=customer.id,
                        stripe_subscription_id=demo_gateway.create_subscription().id,
                        stripe_price_id=plan.stripe_price_id,
                        status=rng.choices(["active", "past_due", "canceled"], [8, 1, 1])[0],
                        current_period_end=created + dt.timedelta(days=period),
                        last_event_created=int(created.timestamp()),
                        created_at=created,
                        updated_at=created,
                    )
                )
                subscriptions += 1
        db.commit()
        print(
            f"Seeded {len(CATALOGUE)} merchants, {len(one_time) + len(plans)} products, "
            f"{orders} orders and {subscriptions} subscriptions."
        )


if __name__ == "__main__":
    main()
