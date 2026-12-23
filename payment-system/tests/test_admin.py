"""Admin authentication, catalogue management, order search and statistics."""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

import app.services.stripe_client as stripe_client
from app.config import Settings
from app.models.order import Order, OrderStatus

_ID = "00000000-0000-0000-0000-000000000000"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/admin/session"),
        ("GET", "/admin/stats"),
        ("GET", "/admin/merchants"),
        ("GET", "/admin/products"),
        ("GET", "/admin/orders"),
        ("GET", f"/admin/orders/{_ID}"),
        ("GET", "/admin/subscriptions"),
        ("POST", "/merchants"),
        ("POST", "/products"),
        ("PATCH", f"/products/{_ID}"),
        ("POST", "/refunds"),
        ("POST", f"/subscriptions/{_ID}/cancel"),
    ],
)
def test_privileged_endpoints_reject_anonymous_and_wrong_keys(public_client, method, path):
    assert public_client.request(method, path, json={}).status_code == 401
    wrong = {"Authorization": "Bearer not-the-key"}
    assert public_client.request(method, path, json={}, headers=wrong).status_code == 401


def test_customers_need_no_key(public_client, product, make_order):
    order = make_order(status=OrderStatus.paid)
    assert public_client.get("/products").status_code == 200
    assert public_client.get(f"/products/{product.id}").status_code == 200
    body = public_client.get(f"/orders/{order.id}").json()
    assert body["merchant_name"] == "Acme Co"
    assert "customer_email" not in body  # personal data is for admins only


def test_duplicate_merchant_account_is_409(client, merchant):
    resp = client.post(
        "/merchants",
        json={"name": "Copy", "stripe_account_id": "acct_test_123", "default_currency": "usd"},
    )
    assert resp.status_code == 409


def test_product_edit_and_archive(client, public_client, product):
    url = f"/products/{product.id}"
    assert client.patch(url, json={"name": "New", "amount_minor": 2500}).json()["name"] == "New"
    assert client.patch(url, json={"name": None}).status_code == 422

    assert client.patch(url, json={"active": False}).status_code == 200
    assert public_client.get(url).status_code == 404
    assert public_client.get("/products").json() == []
    assert [p["amount_minor"] for p in client.get("/admin/products").json()] == [2500]


def test_product_price_is_validated_for_its_currency(client, merchant):
    resp = client.post(
        "/products",
        json={
            "merchant_id": str(merchant.id),
            "name": "Dinar",
            "amount_minor": 1005,  # three-decimal currencies need a multiple of 10
            "currency": "bhd",
        },
    )
    assert resp.status_code == 422


def test_recurring_product_gets_a_stripe_price(client, merchant, monkeypatch):
    seen = {}
    monkeypatch.setattr(
        stripe_client, "create_price", lambda **k: seen.update(k) or SimpleNamespace(id="price_9")
    )
    created = client.post(
        "/products",
        json={
            "merchant_id": str(merchant.id),
            "name": "Pro",
            "amount_minor": 900,
            "currency": "usd",
            "billing_interval": "month",
        },
    ).json()
    assert created["stripe_price_id"] == "price_9"
    assert (seen["amount_minor"], seen["interval"]) == (900, "month")

    url = f"/products/{created['id']}"
    assert client.patch(url, json={"amount_minor": 1000}).status_code == 422
    assert client.patch(url, json={"name": "Pro+", "amount_minor": 900}).status_code == 200
    # Plans can't be bought through the one-time checkout.
    assert client.post("/checkout", json={"product_id": created["id"]}).status_code == 422


def test_order_search_filter_and_paging(client, make_order, session_factory):
    orders = [make_order(payment_intent_id=f"pi_{i}", status=OrderStatus.paid) for i in range(3)]
    make_order(payment_intent_id="pi_failed", status=OrderStatus.failed)
    with session_factory() as s:
        s.get(Order, orders[0].id).customer_email = "Asha_K@example.com"
        s.commit()

    def search(**params):
        return client.get("/admin/orders", params=params).json()

    assert search()["total"] == 4
    assert search(status="failed")["total"] == 1
    page = search(limit=2, offset=2)
    assert (len(page["items"]), page["total"]) == (2, 4)
    target = str(orders[0].id)
    for q in ("asha_k@", target, target[:8], "pi_0"):
        assert [o["id"] for o in search(q=q)["items"]] == [target], q
    assert search(q="%")["total"] == 0  # wildcards are matched literally


def test_stats_keep_currencies_apart_and_count_refunds(client, make_order, session_factory):
    make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="a")
    refunded = make_order(status=OrderStatus.refunded, amount_minor=1000, payment_intent_id="b")
    make_order(status=OrderStatus.failed, amount_minor=700, payment_intent_id="c")
    old = make_order(status=OrderStatus.paid, amount_minor=600, payment_intent_id="d")
    make_order(status=OrderStatus.paid, amount_minor=9900, currency="inr", payment_intent_id="e")
    with session_factory() as s:
        s.get(Order, refunded.id).refunded_amount_minor = 1000
        s.get(Order, old.id).created_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=9)
        s.commit()

    usd = client.get("/admin/stats", params={"days": 7}).json()
    assert usd["currencies"] == ["usd", "inr"]
    assert (usd["gross_minor"], usd["refunded_minor"], usd["net_minor"]) == (3000, 1000, 2000)
    assert usd["previous_gross_minor"] == 600
    assert usd["orders_by_status"] == {"pending": 0, "paid": 1, "failed": 1, "refunded": 1}
    assert len(usd["series"]) == 7
    assert usd["series"][-1]["gross_minor"] == 3000  # today, in UTC

    inr = client.get("/admin/stats", params={"days": 7, "currency": "INR"}).json()
    assert inr["gross_minor"] == 9900


def test_timestamps_carry_an_offset(client, make_order):
    order = make_order()
    created_at = client.get(f"/orders/{order.id}").json()["created_at"]
    assert dt.datetime.fromisoformat(created_at).utcoffset() == dt.timedelta(0)


@pytest.mark.parametrize(
    "extra",
    [{"app_env": "production"}, {"stripe_secret_key": "sk_live_x"}],
)
def test_demo_mode_refuses_to_run_live(extra):
    base = {
        "database_url": "sqlite://",
        "stripe_secret_key": "sk_test_x",
        "stripe_publishable_key": "pk_test_x",
        "stripe_webhook_secret": "whsec_x",
        "admin_api_key": "x" * 16,
    }
    assert Settings(**base, demo_mode=True, app_env="development").demo_mode
    with pytest.raises(ValueError, match="DEMO_MODE"):
        Settings(**{**base, "demo_mode": True, "app_env": "development", **extra})
