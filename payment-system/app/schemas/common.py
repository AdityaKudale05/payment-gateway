"""Shared schema building blocks."""
from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, Field

from app.utils.money import CurrencyError, normalize_currency


def _validate_currency(v: str) -> str:
    try:
        return normalize_currency(v)
    except CurrencyError as exc:
        raise ValueError(str(exc)) from exc


# An ISO-4217 currency code, normalized to lowercase (Stripe convention).
CurrencyStr = Annotated[str, AfterValidator(_validate_currency)]

# A positive integer amount in the currency's minor unit (cents/paise/...).
AmountMinor = Annotated[int, Field(gt=0, le=10**12, description="Amount in minor units")]
