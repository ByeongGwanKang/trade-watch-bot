from __future__ import annotations

from trade_watch_bot.providers.base import MarketDataProvider
from trade_watch_bot.providers.mock import MockMarketDataProvider
from trade_watch_bot.providers.toss import TossMarketDataProvider
from trade_watch_bot.settings import Settings


def create_market_data_provider(settings: Settings) -> MarketDataProvider:
    if settings.market_data_provider == "toss":
        return TossMarketDataProvider(settings)
    return MockMarketDataProvider()
