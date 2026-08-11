"""Webhook handling + idempotency tests. Signature verification is mocked."""
from __future__ import annotations

import app.services.stripe_client as stripe_client
from app.models.order import Order, OrderStatus
from app.models.processed_event import ProcessedEvent


def _event(event_id: str, event_type: str, obj: dict) -> dict:
    """Build a fake, already-verified Stripe event payload."""
    return {"id": event_id, "type": event_type, "data": {"object": obj}}


def _mock_construct(monkeypatch, event: dict):
    monkeypatch.setattr(
        stripe_client, "construct_event", lambda **_: event
    )


def _post(client):
    # Body/signature are irrelevant because construct_event is mocked, but the
    # signature header must be present or the route rejects with 400.
    return client.post(
        "/webhooks/stripe", content=b"{}", headers={"stripe-signature": "t=1,v1=x"}
    )


def test_payment_succeeded_marks_order_paid(client, make_order, monkeypatch, session_factory):
    order = make_order(status=OrderStatus.pending, payment_intent_id="pi_ok")
    _mock_construct(
        monkeypatch,
        _event("evt_1", "payment_intent.succeeded", {"id": "pi_ok"}),
    )

    resp = _post(client)
    assert resp.status_code == 200
    assert resp.json()["status"] == "processed"

    with session_factory() as s:
        assert s.get(Order, order.id).status == OrderStatus.paid


def test_duplicate_event_is_ignored(client, make_order, monkeypatch, session_factory):
    """The same event id delivered twice must not double-process."""
    make_order(status=OrderStatus.pending, payment_intent_id="pi_dup")
    _mock_construct(
        monkeypatch,
        _event("evt_dup", "payment_intent.succeeded", {"id": "pi_dup"}),
    )

    first = _post(client)
    second = _post(client)

    assert first.json()["status"] == "processed"
    assert second.json()["status"] == "duplicate"

    with session_factory() as s:
        # Exactly one ledger row for the event id.
        assert s.query(ProcessedEvent).filter_by(id="evt_dup").count() == 1


def test_payment_failed_marks_order_failed(client, make_order, monkeypatch, session_factory):
    order = make_order(status=OrderStatus.pending, payment_intent_id="pi_fail")
    _mock_construct(
        monkeypatch,
        _event("evt_2", "payment_intent.payment_failed", {"id": "pi_fail"}),
    )

    _post(client)

    with session_factory() as s:
        assert s.get(Order, order.id).status == OrderStatus.failed


def test_failed_event_does_not_override_paid(client, make_order, monkeypatch, session_factory):
    """Out-of-order/duplicate 'failed' must never downgrade a paid order."""
    order = make_order(status=OrderStatus.paid, payment_intent_id="pi_paid")
    _mock_construct(
        monkeypatch,
        _event("evt_3", "payment_intent.payment_failed", {"id": "pi_paid"}),
    )

    _post(client)

    with session_factory() as s:
        assert s.get(Order, order.id).status == OrderStatus.paid


def test_full_refund_marks_order_refunded(client, make_order, monkeypatch, session_factory):
    order = make_order(status=OrderStatus.paid, payment_intent_id="pi_ref")
    _mock_construct(
        monkeypatch,
        _event(
            "evt_4",
            "charge.refunded",
            {"payment_intent": "pi_ref", "amount": 2000, "amount_refunded": 2000},
        ),
    )

    _post(client)

    with session_factory() as s:
        assert s.get(Order, order.id).status == OrderStatus.refunded


def test_partial_refund_keeps_order_paid(client, make_order, monkeypatch, session_factory):
    order = make_order(status=OrderStatus.paid, payment_intent_id="pi_partial")
    _mock_construct(
        monkeypatch,
        _event(
            "evt_5",
            "charge.refunded",
            {"payment_intent": "pi_partial", "amount": 2000, "amount_refunded": 500},
        ),
    )

    _post(client)

    with session_factory() as s:
        assert s.get(Order, order.id).status == OrderStatus.paid


def test_missing_signature_header_is_400(client):
    resp = client.post("/webhooks/stripe", content=b"{}")
    assert resp.status_code == 400


def test_bad_signature_is_400(client, monkeypatch):
    def _raise(**_):
        raise ValueError("bad signature")

    monkeypatch.setattr(stripe_client, "construct_event", _raise)
    resp = _post(client)
    assert resp.status_code == 400
    assert resp.json()["status"] == "invalid_signature"


def test_unhandled_event_type_is_recorded(client, monkeypatch, session_factory):
    _mock_construct(
        monkeypatch,
        _event("evt_unh", "customer.created", {"id": "cus_123"}),
    )
    resp = _post(client)
    assert resp.status_code == 200
    assert resp.json()["status"] == "processed"
    with session_factory() as s:
        assert s.query(ProcessedEvent).filter_by(id="evt_unh").count() == 1
