"""Money / currency helper tests."""
from __future__ import annotations

import pytest

from app.utils.money import (
    CurrencyError,
    decimals_for,
    format_amount,
    normalize_currency,
    validate_amount,
)


def test_normalize_currency_lowercases():
    assert normalize_currency("USD") == "usd"
    assert normalize_currency(" Eur ") == "eur"


@pytest.mark.parametrize("bad", ["us", "usdd", "12a", ""])
def test_normalize_currency_rejects_bad(bad):
    with pytest.raises(CurrencyError):
        normalize_currency(bad)


def test_decimals_for():
    assert decimals_for("usd") == 2
    assert decimals_for("jpy") == 0  # zero-decimal
    assert decimals_for("bhd") == 3  # three-decimal


def test_validate_amount_positive():
    validate_amount(2000, "usd")  # no raise


@pytest.mark.parametrize("amt", [0, -5])
def test_validate_amount_rejects_non_positive(amt):
    with pytest.raises(CurrencyError):
        validate_amount(amt, "usd")


def test_validate_amount_three_decimal_multiple_of_ten():
    validate_amount(1000, "bhd")  # ok
    with pytest.raises(CurrencyError):
        validate_amount(1005, "bhd")  # not a multiple of 10


def test_validate_amount_rejects_bool():
    # bool is a subclass of int in Python — make sure we don't accept True/False.
    with pytest.raises(CurrencyError):
        validate_amount(True, "usd")


def test_format_amount():
    assert format_amount(2000, "usd") == "20.00 usd"
    assert format_amount(500, "jpy") == "500 jpy"
    assert format_amount(1000, "bhd") == "1.000 bhd"
