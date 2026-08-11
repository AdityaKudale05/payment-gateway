"""Money & currency helpers.

Core rule of this codebase: **money is always an integer in the currency's
minor unit** (cents, paise, ...). Floats are never used for amounts.

Stripe expects amounts in the smallest currency unit, but a handful of
currencies are "zero-decimal" (the minor unit equals the major unit, e.g. JPY)
and a few are "three-decimal" (e.g. BHD). We keep those lists so validation and
any display formatting stay correct across currencies.
"""
from __future__ import annotations

# Currencies where the amount has no decimal component (Stripe treats the
# integer as whole units). Source: Stripe "zero-decimal currencies".
ZERO_DECIMAL_CURRENCIES: frozenset[str] = frozenset(
    {
        "bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg",
        "rwf", "ugx", "vnd", "vuv", "xaf", "xof", "xpf",
    }
)

# Currencies with three decimal places. Stripe requires the last digit of the
# minor-unit amount to be 0 for these.
THREE_DECIMAL_CURRENCIES: frozenset[str] = frozenset(
    {"bhd", "jod", "kwd", "omr", "tnd"}
)


class CurrencyError(ValueError):
    """Raised for an unsupported or malformed currency code."""


def normalize_currency(code: str) -> str:
    """Validate an ISO-4217-style code and return it lowercased.

    Stripe uses lowercase codes throughout, so we normalize here once.
    """
    if not isinstance(code, str):
        raise CurrencyError("currency must be a string")
    normalized = code.strip().lower()
    if len(normalized) != 3 or not normalized.isalpha():
        raise CurrencyError(f"invalid currency code: {code!r}")
    return normalized


def decimals_for(currency: str) -> int:
    """Number of decimal places for a normalized currency code."""
    c = normalize_currency(currency)
    if c in ZERO_DECIMAL_CURRENCIES:
        return 0
    if c in THREE_DECIMAL_CURRENCIES:
        return 3
    return 2


def validate_amount(amount_minor: int, currency: str) -> None:
    """Ensure an integer minor-unit amount is valid for the currency.

    Raises CurrencyError on a non-positive amount or a three-decimal currency
    amount that is not a multiple of 10 (Stripe rejects those).
    """
    if not isinstance(amount_minor, int) or isinstance(amount_minor, bool):
        raise CurrencyError("amount_minor must be an integer")
    if amount_minor <= 0:
        raise CurrencyError("amount_minor must be positive")
    if normalize_currency(currency) in THREE_DECIMAL_CURRENCIES and amount_minor % 10 != 0:
        raise CurrencyError(
            "three-decimal currency amounts must be a multiple of 10 minor units"
        )


def format_amount(amount_minor: int, currency: str) -> str:
    """Human-readable representation, e.g. (1500, 'usd') -> '15.00 usd'.

    Used only for logging/display — never for arithmetic on money.
    """
    c = normalize_currency(currency)
    decimals = decimals_for(c)
    if decimals == 0:
        return f"{amount_minor} {c}"
    major, minor = divmod(abs(amount_minor), 10**decimals)
    sign = "-" if amount_minor < 0 else ""
    return f"{sign}{major}.{minor:0{decimals}d} {c}"
