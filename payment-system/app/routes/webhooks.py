from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db.session import get_db
from app.services import webhook_service
from app.services.webhook_service import WebhookVerificationError

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/stripe")
async def stripe_webhook(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Receive Stripe events.

    We read the RAW body (signature verification requires the exact bytes) and
    the Stripe-Signature header. A verification failure is a 400 (do not retry);
    a handler failure propagates as 500 so Stripe retries.
    """
    payload = await request.body()
    signature = request.headers.get("stripe-signature")

    try:
        # process_webhook is synchronous and issues blocking, row-locking DB
        # queries. Run it in the threadpool so it never stalls the event loop.
        result = await run_in_threadpool(
            webhook_service.process_webhook,
            db,
            payload=payload,
            signature_header=signature,
        )
    except WebhookVerificationError as exc:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"status": "invalid_signature", "detail": str(exc)}

    return result
