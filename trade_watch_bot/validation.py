from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

SUPPORTED_MARKETS = {"KR", "US"}
KR_SYMBOL_RE = re.compile(r"^\d{6}$")
US_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,14}$")


def normalize_market(market: str) -> str:
    normalized = market.strip().upper()
    if normalized not in SUPPORTED_MARKETS:
        raise ValueError("market must be KR or US")
    return normalized


def normalize_symbol(market: str, symbol: str) -> str:
    normalized_market = normalize_market(market)
    normalized_symbol = symbol.strip().upper()

    if normalized_market == "KR":
        if not KR_SYMBOL_RE.fullmatch(normalized_symbol):
            raise ValueError("KR symbol must be a 6-digit numeric code")
        return normalized_symbol

    if not US_SYMBOL_RE.fullmatch(normalized_symbol):
        raise ValueError("US symbol must be an uppercase stock symbol")
    return normalized_symbol


def normalize_lookup_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def parse_positive_price(value: str | int | float | Decimal) -> Decimal:
    try:
        price = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("price must be a number") from None

    if price <= 0:
        raise ValueError("price must be greater than 0")
    return price
