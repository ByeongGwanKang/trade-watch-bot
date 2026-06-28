from datetime import datetime, timezone
from decimal import Decimal

from trade_watch_bot.models import NotificationLog, PriceSnapshot
from trade_watch_bot.providers.base import MarketDataProvider, MarketQuote
from trade_watch_bot.services.reporting import ReportService
from trade_watch_bot.services.watchlist import add_watch_item, register_user


class CountingProvider(MarketDataProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def get_price(self, market: str, symbol: str) -> MarketQuote:
        self.calls.append((market, symbol))
        return MarketQuote(
            market=market,
            symbol=symbol,
            name=f"{symbol} Corp",
            current_price=Decimal("110"),
            provider="counting",
        )


class CollectingNotifier:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []

    def send_message(self, chat_id: int, text: str) -> None:
        self.messages.append((chat_id, text))


class FlakyProvider(MarketDataProvider):
    def __init__(self) -> None:
        self.calls = 0

    def get_price(self, market: str, symbol: str) -> MarketQuote:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("temporary API error")
        return MarketQuote(
            market=market,
            symbol=symbol,
            name=f"{symbol} Corp",
            current_price=Decimal("110"),
            provider="flaky",
        )


class FailingProvider(MarketDataProvider):
    def __init__(self) -> None:
        self.calls = 0

    def get_price(self, market: str, symbol: str) -> MarketQuote:
        self.calls += 1
        raise RuntimeError("provider unavailable")


def test_scheduled_report_deduplicates_price_calls_and_logs_notifications(
    session_factory,
) -> None:
    provider = CountingProvider()
    notifier = CollectingNotifier()

    with session_factory() as session:
        first_user = register_user(session, telegram_chat_id=1001, username="alpha")
        second_user = register_user(session, telegram_chat_id=1002, username="beta")
        add_watch_item(session, first_user, "US", "AAPL", "100", "90", "120")
        add_watch_item(session, second_user, "US", "AAPL", "200", "180", "250")

    service = ReportService(session_factory, provider, notifier)
    result = service.run_scheduled_report(
        market="US",
        session_type="US_OPEN",
        now=datetime(2026, 6, 29, 13, 35, tzinfo=timezone.utc),
    )

    with session_factory() as session:
        snapshots = session.query(PriceSnapshot).all()
        logs = session.query(NotificationLog).all()

    assert provider.calls == [("US", "AAPL")]
    assert result.sent == 2
    assert len(notifier.messages) == 2
    assert len(snapshots) == 1
    assert len(logs) == 2
    assert "AAPL Corp" in notifier.messages[0][1]
    assert "Entry" in notifier.messages[0][1]
    assert "%" in notifier.messages[0][1]
    assert "+10.00%" in "\n".join(message for _, message in notifier.messages)


def test_scheduled_report_skips_duplicate_user_session_notifications(
    session_factory,
) -> None:
    provider = CountingProvider()
    notifier = CollectingNotifier()

    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "US", "AAPL", "100", "90", "120")

    service = ReportService(session_factory, provider, notifier)
    now = datetime(2026, 6, 29, 13, 35, tzinfo=timezone.utc)

    first_result = service.run_scheduled_report("US", "US_OPEN", now=now)
    second_result = service.run_scheduled_report("US", "US_OPEN", now=now)

    assert first_result.sent == 1
    assert second_result.skipped == 1
    assert len(notifier.messages) == 1


def test_report_now_can_be_sent_more_than_once(session_factory) -> None:
    provider = CountingProvider()
    notifier = CollectingNotifier()

    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "US", "AAPL", "100", "90", "120")

    service = ReportService(session_factory, provider, notifier)
    now = datetime(2026, 6, 29, 13, 35, tzinfo=timezone.utc)

    first_result = service.run_user_report_now(1001, now=now)
    second_result = service.run_user_report_now(1001, now=now)

    assert first_result.sent == 1
    assert second_result.sent == 1
    assert len(notifier.messages) == 2


def test_scheduled_report_retries_temporary_price_failures(session_factory) -> None:
    provider = FlakyProvider()
    notifier = CollectingNotifier()

    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "US", "AAPL", "100", "90", "120")

    service = ReportService(
        session_factory,
        provider,
        notifier,
        retry_attempts=1,
    )
    result = service.run_scheduled_report(
        "US",
        "US_OPEN",
        now=datetime(2026, 6, 29, 13, 35, tzinfo=timezone.utc),
    )

    assert provider.calls == 2
    assert result.sent == 1
    assert len(notifier.messages) == 1


def test_scheduled_report_logs_price_failures_without_sending(session_factory) -> None:
    provider = FailingProvider()
    notifier = CollectingNotifier()

    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "US", "AAPL", "100", "90", "120")

    service = ReportService(
        session_factory,
        provider,
        notifier,
        retry_attempts=1,
    )
    result = service.run_scheduled_report(
        "US",
        "US_OPEN",
        now=datetime(2026, 6, 29, 13, 35, tzinfo=timezone.utc),
    )

    with session_factory() as session:
        snapshot = session.query(PriceSnapshot).one()
        log = session.query(NotificationLog).one()

    assert provider.calls == 2
    assert result.failed == 1
    assert notifier.messages == []
    assert snapshot.status == "FAILED"
    assert "provider unavailable" in snapshot.error_message
    assert log.status == "FAILED"


def test_scheduled_report_skips_weekends(session_factory) -> None:
    provider = CountingProvider()
    notifier = CollectingNotifier()

    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "US", "AAPL", "100", "90", "120")

    service = ReportService(session_factory, provider, notifier)
    result = service.run_scheduled_report(
        "US",
        "US_OPEN",
        now=datetime(2026, 6, 27, 13, 35, tzinfo=timezone.utc),
    )

    assert result.skipped == 1
    assert provider.calls == []
    assert notifier.messages == []
