"""Test fixtures.

Environment variables are set BEFORE importing the app so that
`pydantic-settings` validation passes without a real `.env`. The database is an
in-memory SQLite bound with a StaticPool (a single shared connection), which is
the canonical way to run FastAPI + SQLite tests across the threadpool. Stripe is
never contacted — tests monkeypatch `app.services.stripe_client`.
"""
from __future__ import annotations

import os

# --- must run before any `app.*` import ---
os.environ.update(
    {
        "APP_ENV": "test",
        "LOG_LEVEL": "WARNING",
        "DATABASE_URL": "sqlite+pysqlite:///:memory:",
        "STRIPE_SECRET_KEY": "sk_test_dummy",
        "STRIPE_PUBLISHABLE_KEY": "pk_test_dummy",
        "STRIPE_WEBHOOK_SECRET": "whsec_dummy",
        "PLATFORM_FEE_PERCENT": "10",
        "CORS_ORIGINS": "http://localhost:5173",
        "ADMIN_API_KEY": "test-admin-key-0123456789",
        "DEMO_MODE": "false",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401  (register all tables on Base.metadata)
from app.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.merchant import Merchant  # noqa: E402
from app.models.order import Order, OrderStatus  # noqa: E402
from app.models.product import Product  # noqa: E402

test_engine = create_engine(
    "sqlite+pysqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(
    bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
)


@pytest.fixture(autouse=True)
def _schema():
    """Fresh schema for every test."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


def _override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture
def client() -> TestClient:
    """A client signed in as admin."""
    return TestClient(
        app, headers={"Authorization": f"Bearer {os.environ['ADMIN_API_KEY']}"}
    )


@pytest.fixture
def public_client() -> TestClient:
    """A client with no credentials, like a customer's browser."""
    return TestClient(app)


@pytest.fixture
def demo_mode(monkeypatch):
    """Turn on DEMO_MODE for one test."""
    monkeypatch.setattr(get_settings(), "demo_mode", True)


@pytest.fixture
def session_factory():
    """Expose the testing session factory for direct DB assertions."""
    return TestingSessionLocal


# --------------------------------------------------------------------------
# Seed helpers
# --------------------------------------------------------------------------
@pytest.fixture
def merchant():
    with TestingSessionLocal() as s:
        m = Merchant(
            name="Acme Co",
            stripe_account_id="acct_test_123",
            default_currency="usd",
        )
        s.add(m)
        s.commit()
        s.refresh(m)
        return m


@pytest.fixture
def product(merchant):
    with TestingSessionLocal() as s:
        p = Product(
            merchant_id=merchant.id,
            name="Premium Widget",
            description="A very good widget",
            amount_minor=2000,  # $20.00
            currency="usd",
        )
        s.add(p)
        s.commit()
        s.refresh(p)
        return p


@pytest.fixture
def make_order(merchant):
    """Factory to insert an Order in a given status with a PaymentIntent id."""

    def _make(
        *,
        status: OrderStatus = OrderStatus.pending,
        amount_minor: int = 2000,
        currency: str = "usd",
        payment_intent_id: str = "pi_test_seed",
    ) -> Order:
        with TestingSessionLocal() as s:
            o = Order(
                merchant_id=merchant.id,
                amount_minor=amount_minor,
                currency=currency,
                status=status,
                stripe_payment_intent_id=payment_intent_id,
            )
            s.add(o)
            s.commit()
            s.refresh(o)
            return o

    return _make
