"""Subscription creation + out-of-order webhook tests. Stripe is mocked."""
from __future__ import annotations

from types import SimpleNamespace

import app.services.stripe_client as stripe_client
from app.models.subscription import Subscription


class _SObj(dict):
    """dict that also supports attribute access (mimics a Stripe object)."""

    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError as e:
            raise AttributeError(k) from e


def _mock_stripe(monkeypatch, *, sub_id="sub_1", status="incomplete", created=100):
    monkeypatch.setattr(
        stripe_client, "create_customer", lambda **k: SimpleNamespace(id="cus_1")
    )
    monkeypatch.setattr(
        stripe_client,
        "create_subscription",
        lambda **k: _SObj(
            id=sub_id,
            status=status,
            created=created,
            current_period_end=1_800_000_000,
            latest_invoice=_SObj(payment_intent=_SObj(client_secret="cs_test_1")),
        ),
    )


def test_create_subscription_returns_client_secret(client, merchant, monkeypatch):
    _mock_stripe(monkeypatch)
    resp = client.post(
        "/subscriptions",
        json={
            "merchant_id": str(merchant.id),
            "customer_email": "buyer@example.com",
            "stripe_price_id": "price_123",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["client_secret"] == "cs_test_1"
    assert body["stripe_subscription_id"] == "sub_1"


def test_duplicate_subscription_create_is_idempotent(
    client, merchant, monkeypatch, session_factory
):
    """A double-submit must reuse the existing row, not 500 on the unique index."""
    _mock_stripe(monkeypatch, sub_id="sub_dup")
    payload = {
        "merchant_id": str(merchant.id),
        "customer_email": "buyer@example.com",
        "stripe_price_id": "price_123",
    }

    first = client.post("/subscriptions", json=payload)
    second = client.post("/subscriptions", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200  # NOT a 500 from a duplicate-key insert
    assert first.json()["subscription_id"] == second.json()["subscription_id"]

    with session_factory() as s:
        assert s.query(Subscription).filter_by(stripe_subscription_id="sub_dup").count() == 1


def _sub_event(etype, sub_id, status, created):
    return {
        "id": f"evt_{etype}_{created}",
        "type": etype,
        "created": created,
        "data": {"object": {"id": sub_id, "status": status, "current_period_end": 1_800_000_000}},
    }


def test_out_of_order_event_does_not_resurrect_canceled_subscription(
    client, merchant, monkeypatch, session_factory
):
    _mock_stripe(monkeypatch, sub_id="sub_ooo", created=100)
    client.post(
        "/subscriptions",
        json={
            "merchant_id": str(merchant.id),
            "customer_email": "buyer@example.com",
            "stripe_price_id": "price_123",
        },
    )

    def deliver(event):
        monkeypatch.setattr(stripe_client, "construct_event", lambda **k: event)
        return client.post(
            "/webhooks/stripe", content=b"{}", headers={"stripe-signature": "x"}
        )

    # active@150 -> canceled@200 -> (stale) active@180
    deliver(_sub_event("customer.subscription.updated", "sub_ooo", "active", 150))
    deliver(_sub_event("customer.subscription.deleted", "sub_ooo", "canceled", 200))
    deliver(_sub_event("customer.subscription.updated", "sub_ooo", "active", 180))

    with session_factory() as s:
        sub = s.query(Subscription).filter_by(stripe_subscription_id="sub_ooo").one()
        assert sub.status == "canceled"  # stale 'active' was ignored
