"""Application configuration.

All secrets and environment-specific values are loaded from environment
variables (or a local `.env` file in development). Nothing is hardcoded.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed view of the process environment.

    Instantiating this class will raise a validation error at startup if a
    required variable is missing — we fail fast instead of at first request.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Application ---
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    cors_origins: str = Field(default="http://localhost:5173")

    # Shared secret for the admin console and every privileged endpoint.
    admin_api_key: str = Field(..., min_length=16)

    # Simulate Stripe locally (no account, no network, no real money).
    demo_mode: bool = Field(default=False)

    # --- Database ---
    database_url: str = Field(...)

    # --- Stripe ---
    stripe_secret_key: str = Field(...)
    stripe_publishable_key: str = Field(...)
    stripe_webhook_secret: str = Field(...)

    # --- Stripe Connect ---
    platform_fee_percent: float = Field(default=10.0)

    @field_validator("platform_fee_percent")
    @classmethod
    def _fee_in_range(cls, v: float) -> float:
        if not 0 <= v < 100:
            raise ValueError("PLATFORM_FEE_PERCENT must be between 0 and 100")
        return v

    @model_validator(mode="after")
    def _demo_mode_is_never_live(self) -> "Settings":
        """Demo mode lets anyone mark an order paid, so it must never be live."""
        if self.demo_mode and (
            self.is_production or self.stripe_secret_key.startswith(("sk_live_", "rk_live_"))
        ):
            raise ValueError(
                "DEMO_MODE cannot be combined with APP_ENV=production or a live Stripe key"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Cached accessor so the environment is parsed exactly once."""
    return Settings()  # type: ignore[call-arg]
