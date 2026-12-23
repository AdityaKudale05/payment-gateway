"""DEMO_MODE: complete flows with no Stripe mocking at all."""
from __future__ import annotations

from app.models.order import OrderStatus


def test_demo_payment_is_unavailable_by_default(client, make_order):
    order = make_order(payment_intent_id="pi_demo_1")
    resp = client.post(f"/demo/orders/{order.id}/pay", json={"outcome": "succeeded"})
    assert resp.status_code == 404
    assert client.get(f"/orders/{order.id}").json()["status"] == "pending"


def test_demo_cannot_mark_a_real_payment_paid(client, make_order, demo_mode):
    order = make_order(payment_intent_id="pi_3RealStripeId")
    resp = client.post(f"/demo/orders/{order.id}/pay", json={"outcome": "succeeded"})
    assert resp.status_code == 409
    assert client.get(f"/orders/{order.id}").json()["status"] == "pending"


def test_decline_retry_pay_then_refund(client, public_client, product, demo_mode):
    checkout = public_client.post(
        "/checkout",
        json={"product_id": str(product.id), "quantity": 2, "customer_email": "a@example.com"},
    ).json()
    pay = f"/demo/orders/{checkout['order_id']}/pay"

    assert public_client.post(pay, json={"outcome": "declined"}).json()["status"] == "failed"
    paid = public_client.post(pay, json={"outcome": "succeeded"}).json()
    assert (paid["status"], paid["quantity"], paid["amount_minor"]) == ("paid", 2, 4000)

    refund = client.post("/refunds", json={"order_id": checkout["order_id"]}).json()
    assert refund["order"]["status"] == OrderStatus.refunded.value
    detail = client.get(f"/admin/orders/{checkout['order_id']}").json()
    assert detail["customer_email"] == "a@example.com"
    assert detail["refunds"][0]["status"] == "succeeded"


def test_demo_subscription_lifecycle(client, public_client, merchant, demo_mode):
    plan = client.post(
        "/products",
        json={
            "merchant_id": str(merchant.id),
            "name": "Pro",
            "amount_minor": 900,
            "currency": "usd",
            "billing_interval": "month",
        },
    ).json()
    request = {
        "merchant_id": str(merchant.id),
        "customer_email": "a@example.com",
        "stripe_price_id": plan["stripe_price_id"],
    }
    sub = public_client.post("/subscriptions", json=request).json()
    pay = f"/demo/subscriptions/{sub['subscription_id']}/pay"
    assert public_client.post(pay, json={"outcome": "declined"}).json()["status"] == "incomplete"
    active = public_client.post(pay, json={"outcome": "succeeded"}).json()
    assert active["status"] == "active"
    assert active["current_period_end"] is not None

    row = client.get("/admin/subscriptions").json()[0]
    assert (row["product_name"], row["customer_email"]) == ("Pro", "a@example.com")
    canceled = client.post(f"/subscriptions/{sub['subscription_id']}/cancel").json()
    assert canceled["status"] == "canceled"

    client.patch(f"/products/{plan['id']}", json={"active": False})
    assert public_client.post("/subscriptions", json=request).status_code == 404
