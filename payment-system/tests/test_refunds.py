"""Refund logic tests. Stripe Refund.create is mocked."""
from __future__ import annotations

from types import SimpleNamespace

import stripe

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


def _refund(client, order, **body):
    return client.post("/refunds", json={"order_id": str(order.id), **body})


def test_retry_with_same_request_id_refunds_once(client, make_order, monkeypatch):
    """Regression: a retry used to reserve its amount a second time."""
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")
    calls = []
    monkeypatch.setattr(
        stripe_client,
        "create_refund",
        lambda **k: calls.append(k) or SimpleNamespace(id="re_once"),
    )

    first = _refund(client, order, amount_minor=500, client_request_id="req-1")
    retry = _refund(client, order, amount_minor=500, client_request_id="req-1")

    assert first.status_code == retry.status_code == 200
    assert retry.json()["stripe_refund_id"] == "re_once"
    assert retry.json()["order"]["refunded_amount_minor"] == 500
    assert len(calls) == 1


def test_request_id_cannot_be_reused_for_another_amount(client, make_order, monkeypatch):
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")
    monkeypatch.setattr(stripe_client, "create_refund", _fake_refund)
    _refund(client, order, amount_minor=500, client_request_id="req-1")
    resp = _refund(client, order, amount_minor=700, client_request_id="req-1")
    assert resp.status_code == 409


def test_rejected_refund_releases_reservation(client, make_order, monkeypatch):
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")

    def _reject(**_):
        raise stripe.error.InvalidRequestError("insufficient funds", param=None)

    monkeypatch.setattr(stripe_client, "create_refund", _reject)
    assert _refund(client, order).status_code == 502

    detail = client.get(f"/admin/orders/{order.id}").json()
    assert detail["status"] == "paid"
    assert detail["refunded_amount_minor"] == 0
    assert [r["status"] for r in detail["refunds"]] == ["failed"]


def test_unconfirmed_refund_stays_reserved_until_retried(client, make_order, monkeypatch):
    """After a timeout the money may have moved, so the amount must stay held."""
    order = make_order(status=OrderStatus.paid, amount_minor=2000, payment_intent_id="pi_paid_1")
    keys = []

    def _timeout(**k):
        keys.append(k["idempotency_key"])
        raise stripe.error.APIConnectionError("timed out")

    monkeypatch.setattr(stripe_client, "create_refund", _timeout)
    assert _refund(client, order, amount_minor=1500, client_request_id="req-1").status_code == 502
    held = client.get(f"/admin/orders/{order.id}").json()
    assert held["refunded_amount_minor"] == 1500
    assert held["refunds"][0]["status"] == "pending"
    # Only 500 is left for anyone else to refund.
    assert _refund(client, order, amount_minor=600).status_code == 422

    def _ok(**k):
        keys.append(k["idempotency_key"])
        return SimpleNamespace(id="re_late")

    monkeypatch.setattr(stripe_client, "create_refund", _ok)
    retry = _refund(client, order, amount_minor=1500, client_request_id="req-1")
    assert retry.status_code == 200
    assert retry.json()["order"]["refunded_amount_minor"] == 1500
    assert keys[0] == keys[1]  # same key, so Stripe can't refund twice
