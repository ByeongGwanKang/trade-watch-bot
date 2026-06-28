from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class MarketQuote:
    market: str
    symbol: str
    name: str
    current_price: Decimal
    provider: str


class MarketDataProvider(ABC):
    @abstractmethod
    def get_price(self, market: str, symbol: str) -> MarketQuote:
        """Return the latest available price for a market and symbol."""
