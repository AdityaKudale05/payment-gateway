"""Engine + session factory + FastAPI dependency.

We use a synchronous engine deliberately: the Stripe SDK is synchronous, and a
sync-over-thread model keeps the payment/transaction code simple and easy to
reason about. FastAPI runs sync path operations in a threadpool.
"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

# pool_pre_ping avoids handing out dead connections after a DB restart.
engine = create_engine(
    _settings.database_url,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped session.

    The session is always closed. Commits/rollbacks are owned by the service
    layer so that a single business operation maps to a single transaction.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
