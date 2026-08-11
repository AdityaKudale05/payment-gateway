"""Refund logic tests. Stripe Refund.create is mocked."""
from __future__ import annotations

from types import SimpleNamespace

import app.services.stripe_client as stripe_client
from app.models.order import Order, OrderStatus


def _fake_refund(**kwargs):
    assert kwargs["payment_intent_id"] == "pi_paid_1"
    assert kwargs["idempotency_key"].startswith("refund_")
    return SimpleNamespace(id="re_test_1")


def test_full_refund_sets_status_refunded(client, make_order, monkeypatch, session_factory):
    order = make_order(status=OrderStatus.paid, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)

    resp = client.post("/refunds", json={"order_id": str(order.id)})
    assert resp.status_code == 200, resp.text

    body = resp.json()
    assert body["stripe_refund_id"] == "re_test_1"
    assert body["order"]["status"] == "refunded"

    with session_factory() as s:
        assert s.get(Order, order.id).status == OrderStatus.refunded


def test_partial_refund_keeps_paid_and_tracks_cumulative(
    client, make_order, monkeypatch, session_factory
):
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)

    resp = client.post("/refunds", json={"order_id": str(order.id), "amount_minor": 500})
    assert resp.status_code == 200
    assert resp.json()["order"]["status"] == "paid"
    assert resp.json()["order"]["refunded_amount_minor"] == 500

    with session_factory() as s:
        o = s.get(Order, order.id)
        assert o.status == OrderStatus.paid
        assert o.refunded_amount_minor == 500


def test_two_equal_partial_refunds_do_not_collide(
    client, make_order, monkeypatch, session_factory
):
    """Regression: two distinct 500 refunds must both apply (unique keys)."""
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")

    keys: list[str] = []

    def _capture(**kwargs):
        keys.append(kwargs["idempotency_key"])
        return SimpleNamespace(id="re_" + str(len(keys)))

    monkeypatch.setattr(stripe_client, "create_refund", _capture)

    client.post("/refunds", json={"order_id": str(order.id), "amount_minor": 500})
    client.post("/refunds", json={"order_id": str(order.id), "amount_minor": 500})

    assert keys[0] != keys[1]  # distinct idempotency keys -> no Stripe dedup
    with session_factory() as s:
        assert s.get(Order, order.id).refunded_amount_minor == 1000


def test_cannot_exceed_remaining_across_refunds(client, make_order, monkeypatch):
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)

    assert client.post("/refunds", json={"order_id": str(order.id), "amount_minor": 1500}).status_code == 200
    # Only 500 remains; a 600 refund must be rejected.
    resp = client.post("/refunds", json={"order_id": str(order.id), "amount_minor": 600})
    assert resp.status_code == 422


def test_cannot_refund_more_than_order(client, make_order, monkeypatch):
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)

    resp = client.post("/refunds", json={"order_id": str(order.id), "amount_minor": 9999})
    assert resp.status_code == 422


def test_cannot_refund_pending_order(client, make_order, monkeypatch):
    order = make_order(status=OrderStatus.pending, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)

    resp = client.post("/refunds", json={"order_id": str(order.id)})
    assert resp.status_code == 409


def test_cannot_double_refund(client, make_order, monkeypatch):
    order = make_order(status=OrderStatus.refunded, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)

    resp = client.post("/refunds", json={"order_id": str(order.id)})
    assert resp.status_code == 409
