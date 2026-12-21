"""Order-creation (checkout) tests. Stripe is mocked — no network calls."""
from __future__ import annotations

from types import SimpleNamespace

import app.services.stripe_client as stripe_client
from app.models.order import Order, OrderStatus


def _fake_payment_intent(**kwargs):
    # Assert the service passes a correct destination charge to Stripe.
    assert kwargs["amount_minor"] == 4000  # 2000 * quantity(2)
    assert kwargs["currency"] == "usd"
    assert kwargs["destination_account_id"] == "acct_test_123"
    assert kwargs["application_fee_amount"] == 400  # 10% of 4000
    assert kwargs["idempotency_key"].startswith("pi_create_")
    return SimpleNamespace(id="pi_test_abc", client_secret="pi_test_abc_secret_xyz")


def test_checkout_creates_pending_order(client, product, monkeypatch, session_factory):
    monkeypatch.setattr(stripe_client, "create_payment_intent", _fake_payment_intent)

    resp = client.post("/checkout", json={"product_id": str(product.id), "quantity": 2})
    assert resp.status_code == 200, resp.text

    body = resp.json()
    assert body["client_secret"] == "pi_test_abc_secret_xyz"
    assert body["publishable_key"] == "pk_test_dummy"
    assert body["amount_minor"] == 4000
    assert body["currency"] == "usd"
    assert body["stripe_account_id"] == "acct_test_123"

    import uuid

    # An order row was persisted in 'pending' with the PaymentIntent id.
    with session_factory() as s:
        order = s.get(Order, uuid.UUID(body["order_id"]))
        assert order is not None
        assert order.status == OrderStatus.pending
        assert order.amount_minor == 4000
        assert order.stripe_payment_intent_id == "pi_test_abc"


def test_checkout_unknown_product_is_404(client, monkeypatch):
    monkeypatch.setattr(
        stripe_client, "create_payment_intent", lambda **_: SimpleNamespace(id="x", client_secret="y")
    )
    resp = client.post(
        "/checkout",
        json={"product_id": "00000000-0000-0000-0000-000000000000", "quantity": 1},
    )
    assert resp.status_code == 404


def test_checkout_rejects_invalid_quantity(client, product):
    resp = client.post("/checkout", json={"product_id": str(product.id), "quantity": 0})
    assert resp.status_code == 422  # Pydantic validation (ge=1)


def test_order_status_lookup(client, make_order):
    order = make_order(status=OrderStatus.paid)
    resp = client.get(f"/orders/{order.id}")
    assert resp.status_code == 200
    assert resp.json()["status"] == "paid"


def test_order_lookup_404(client):
    resp = client.get("/orders/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
