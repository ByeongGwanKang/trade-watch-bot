from __future__ import annotations

import hashlib
from decimal import Decimal

from trade_watch_bot.providers.base import MarketDataProvider, MarketQuote
from trade_watch_bot.validation import normalize_market, normalize_symbol


KNOWN_NAMES = {
    ("KR", "005930"): "Samsung Electronics",
    ("KR", "000660"): "SK hynix",
    ("US", "AAPL"): "Apple Inc.",
    ("US", "MSFT"): "Microsoft Corp.",
    ("US", "TSLA"): "Tesla Inc.",
}


class MockMarketDataProvider(MarketDataProvider):
    """Deterministic provider that makes the whole app usable without API keys."""

    def __init__(self, seed: str = "trade-watch-bot") -> None:
        self.seed = seed

    def get_price(self, market: str, symbol: str) -> MarketQuote:
        normalized_market = normalize_market(market)
        normalized_symbol = normalize_symbol(normalized_market, symbol)
        digest = hashlib.sha256(
            f"{self.seed}:{normalized_market}:{normalized_symbol}".encode("utf-8")
        ).hexdigest()
        value = int(digest[:10], 16)

        if normalized_market == "KR":
            price = Decimal(1000 + (value % 250000)).quantize(Decimal("0.01"))
        else:
            price = (Decimal(500 + (value % 50000)) / Decimal("100")).quantize(
                Decimal("0.01")
            )

        return MarketQuote(
            market=normalized_market,
            symbol=normalized_symbol,
            name=KNOWN_NAMES.get(
                (normalized_market, normalized_symbol), f"{normalized_symbol} Mock"
            ),
            current_price=price,
            provider="mock",
        )
