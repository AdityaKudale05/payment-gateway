"""Admin authentication.

Privileged endpoints require `Authorization: Bearer <ADMIN_API_KEY>`. Customer
endpoints (catalogue, checkout, looking up one order by its unguessable id) and
the signature-verified Stripe webhook stay public.
"""
from __future__ import annotations

import secrets

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.errors import AuthError

# auto_error=False so a missing header goes through our own 401 error body.
_bearer = HTTPBearer(auto_error=False, description="The ADMIN_API_KEY from .env")


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> None:
    supplied = credentials.credentials if credentials else ""
    expected = get_settings().admin_api_key
    # Constant-time comparison: don't leak how much of the key matched.
    if not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise AuthError("a valid admin key is required")
