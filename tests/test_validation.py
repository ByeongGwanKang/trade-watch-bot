from decimal import Decimal

import pytest

from trade_watch_bot.validation import (
    normalize_market,
    normalize_symbol,
    parse_positive_price,
)


def test_normalizes_supported_markets() -> None:
    assert normalize_market("kr") == "KR"
    assert normalize_market("US") == "US"


def test_rejects_unsupported_market() -> None:
    with pytest.raises(ValueError, match="market"):
        normalize_market("JP")


def test_validates_kr_symbol_as_six_digits() -> None:
    assert normalize_symbol("KR", "005930") == "005930"

    with pytest.raises(ValueError, match="6-digit"):
        normalize_symbol("KR", "AAPL")


def test_normalizes_us_symbol_to_uppercase() -> None:
    assert normalize_symbol("US", "aapl") == "AAPL"
    assert normalize_symbol("US", "brk.b") == "BRK.B"


def test_rejects_non_positive_prices() -> None:
    assert parse_positive_price("123.45") == Decimal("123.45")

    with pytest.raises(ValueError, match="greater than 0"):
        parse_positive_price("0")

    with pytest.raises(ValueError, match="number"):
        parse_positive_price("not-a-number")
