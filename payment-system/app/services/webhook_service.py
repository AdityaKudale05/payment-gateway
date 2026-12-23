"""Stripe webhook processing: verification, idempotency, dispatch.

Guarantees:
  * **Signature verified** before anything else (`construct_event`).
  * **Exactly-once effect**: the event id is written to `processed_events` in
    the SAME transaction that mutates business state. A duplicate delivery hits
    the primary-key constraint and is skipped — the order is never
    double-processed even though Stripe retries.
  * **Atomicity**: state change + idempotency record commit together, or not
    at all. Any handler failure rolls back and returns non-2xx so Stripe retries.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.logging_config import get_logger
from app.models.processed_event import ProcessedEvent
from app.models.subscription import Subscription
from app.services import order_service, stripe_client

logger = get_logger(__name__)


class WebhookVerificationError(Exception):
    """Signature verification or payload parsing failed (-> HTTP 400)."""


def process_webhook(db: Session, *, payload: bytes, signature_header: str | None) -> dict[str, Any]:
    if not signature_header:
        raise WebhookVerificationError("missing Stripe-Signature header")

    # 1) Verify signature + parse. Any failure here is a 400 (never retry).
    try:
        event = stripe_client.construct_event(
            payload=payload, signature_header=signature_header
        )
    except Exception as exc:  # SignatureVerificationError, ValueError, ...
        logger.warning("webhook signature verification failed", extra={"extra": {"error": str(exc)}})
        raise WebhookVerificationError(str(exc)) from exc

    return process_event(db, event)


def process_event(db: Session, event: dict[str, Any]) -> dict[str, Any]:
    """Apply one already-trusted event exactly once."""
    event_id = event["id"]
    event_type = event["type"]

    # 2) Idempotency guard: claim the event id. If it's already claimed, this is
    # a duplicate delivery and we stop here.
    db.add(ProcessedEvent(id=event_id, event_type=event_type))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        logger.info(
            "duplicate webhook ignored",
            extra={"extra": {"event_id": event_id, "event_type": event_type}},
        )
        return {"status": "duplicate", "event_id": event_id}

    # 3) Dispatch. On any failure, roll back everything (including the claim)
    # so Stripe retries and we reprocess cleanly.
    try:
        handler = _HANDLERS.get(event_type)
        if handler is None:
            logger.info(
                "unhandled webhook event recorded",
                extra={"extra": {"event_id": event_id, "event_type": event_type}},
            )
        else:
            handler(db, event)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception(
            "webhook handler failed; will be retried",
            extra={"extra": {"event_id": event_id, "event_type": event_type}},
        )
        raise

    logger.info(
        "webhook processed",
        extra={"extra": {"event_id": event_id, "event_type": event_type}},
    )
    return {"status": "processed", "event_id": event_id}


# ---------------------------------------------------------------------------
# Individual event handlers. Each receives the full (verified) event, mutates
# the locked row(s), and does NOT commit — `process_webhook` owns the
# transaction boundary.
# ---------------------------------------------------------------------------
def _on_payment_succeeded(db: Session, event: dict[str, Any]) -> None:
    order_service.mark_paid(db, event["data"]["object"]["id"])


def _on_payment_failed(db: Session, event: dict[str, Any]) -> None:
    order_service.mark_failed(db, event["data"]["object"]["id"])


def _on_charge_refunded(db: Session, event: dict[str, Any]) -> None:
    obj = event["data"]["object"]
    payment_intent_id = obj.get("payment_intent")
    if not payment_intent_id:
        logger.warning("charge.refunded without payment_intent; skipping")
        return
    # `amount_refunded` is Stripe's cumulative total for the charge.
    order_service.mark_refunded(
        db, payment_intent_id, amount_refunded=obj.get("amount_refunded") or 0
    )


def _on_subscription_event(db: Session, event: dict[str, Any]) -> None:
    obj = event["data"]["object"]
    stripe_sub_id = obj.get("id")
    if not stripe_sub_id:
        return
    subscription = db.execute(
        select(Subscription)
        .where(Subscription.stripe_subscription_id == stripe_sub_id)
        .with_for_update()
    ).scalar_one_or_none()
    if subscription is None:
        logger.info(
            "subscription event for unknown subscription; skipping",
            extra={"extra": {"stripe_subscription_id": stripe_sub_id}},
        )
        return

    # Stripe does not guarantee ordering. Drop events older than the last one
    # we applied so a stale `updated` can't overwrite a newer `deleted`.
    event_created = event.get("created")
    if (
        event_created is not None
        and subscription.last_event_created is not None
        and event_created < subscription.last_event_created
    ):
        logger.info(
            "stale subscription event ignored",
            extra={
                "extra": {
                    "stripe_subscription_id": stripe_sub_id,
                    "event_created": event_created,
                    "last_applied": subscription.last_event_created,
                }
            },
        )
        return

    subscription.status = obj.get("status", subscription.status)
    cpe = obj.get("current_period_end")
    if cpe is not None:
        subscription.current_period_end = dt.datetime.fromtimestamp(
            cpe, tz=dt.timezone.utc
        )
    if event_created is not None:
        subscription.last_event_created = event_created


def _on_invoice_payment_failed(db: Session, event: dict[str, Any]) -> None:
    # Status is authoritatively updated via customer.subscription.updated; we
    # log here for observability of dunning.
    obj = event["data"]["object"]
    logger.warning(
        "invoice payment failed",
        extra={"extra": {"invoice_id": obj.get("id"), "subscription": obj.get("subscription")}},
    )


_HANDLERS: dict[str, Callable[[Session, dict[str, Any]], None]] = {
    "payment_intent.succeeded": _on_payment_succeeded,
    "payment_intent.payment_failed": _on_payment_failed,
    "payment_intent.canceled": _on_payment_failed,
    "charge.refunded": _on_charge_refunded,
    "customer.subscription.created": _on_subscription_event,
    "customer.subscription.updated": _on_subscription_event,
    "customer.subscription.deleted": _on_subscription_event,
    "invoice.payment_failed": _on_invoice_payment_failed,
}
