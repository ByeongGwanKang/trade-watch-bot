from __future__ import annotations

import time
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trade_watch_bot.models import NotificationLog, PriceSnapshot, User, WatchItem
from trade_watch_bot.providers.base import MarketDataProvider, MarketQuote
from trade_watch_bot.services.notifications import Notifier
from trade_watch_bot.validation import normalize_market


SESSION_ON_DEMAND = "ON_DEMAND"
STATUS_SENT = "SENT"
STATUS_FAILED = "FAILED"
STATUS_SUCCESS = "SUCCESS"
logger = logging.getLogger(__name__)


@dataclass
class ReportRunResult:
    sent: int = 0
    skipped: int = 0
    failed: int = 0
    snapshots_saved: int = 0


class MarketCalendar:
    def __init__(self, skip_weekends: bool = True) -> None:
        self.skip_weekends = skip_weekends

    def is_market_day(self, market: str, day: date) -> bool:
        normalize_market(market)
        if not self.skip_weekends:
            return True
        return day.weekday() < 5


class ReportService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        market_data_provider: MarketDataProvider,
        notifier: Notifier,
        retry_attempts: int = 2,
        retry_delay_seconds: float = 0.0,
        calendar: MarketCalendar | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.market_data_provider = market_data_provider
        self.notifier = notifier
        self.retry_attempts = retry_attempts
        self.retry_delay_seconds = retry_delay_seconds
        self.calendar = calendar or MarketCalendar()

    def run_scheduled_report(
        self,
        market: str,
        session_type: str,
        now: datetime | None = None,
    ) -> ReportRunResult:
        normalized_market = normalize_market(market)
        run_at = now or datetime.now(timezone.utc)
        result = ReportRunResult()
        logger.info(
            "Scheduled report started market=%s session_type=%s",
            normalized_market,
            session_type,
        )

        if not self.calendar.is_market_day(normalized_market, run_at.date()):
            logger.info(
                "Scheduled report skipped market=%s session_type=%s reason=non_market_day",
                normalized_market,
                session_type,
            )
            return ReportRunResult(skipped=1)

        with self.session_factory() as session:
            items = list(
                session.scalars(
                    select(WatchItem)
                    .join(User)
                    .where(
                        WatchItem.market == normalized_market,
                        WatchItem.is_active.is_(True),
                        User.is_active.is_(True),
                    )
                    .order_by(WatchItem.symbol)
                )
            )
            if not items:
                logger.info(
                    "Scheduled report finished market=%s session_type=%s sent=0 skipped=0 failed=0 snapshots=0",
                    normalized_market,
                    session_type,
                )
                return result

            quotes = self._fetch_unique_quotes(
                session=session,
                market_symbols={(item.market, item.symbol) for item in items},
                session_type=session_type,
                captured_at=run_at,
            )
            result.snapshots_saved += len({(item.market, item.symbol) for item in items})

            items_by_user: dict[int, list[WatchItem]] = defaultdict(list)
            for item in items:
                items_by_user[item.user_id].append(item)

            for user_id, user_items in items_by_user.items():
                user = session.get(User, user_id)
                if user is None:
                    continue

                dedupe_key = self._scheduled_dedupe_key(
                    user_id=user.id,
                    session_type=session_type,
                    report_date=run_at.date(),
                )
                existing_log = self._get_log_by_deduplication_key(session, dedupe_key)
                if existing_log and existing_log.status == STATUS_SENT:
                    result.skipped += 1
                    continue

                message = self._build_report_message(session_type, user_items, quotes)
                if not self._has_sendable_quote(user_items, quotes):
                    self._upsert_notification_log(
                        session=session,
                        existing_log=existing_log,
                        user=user,
                        market=normalized_market,
                        session_type=session_type,
                        status=STATUS_FAILED,
                        message=message,
                        error_message="No price quote was available",
                        deduplication_key=dedupe_key,
                        report_date=run_at.date(),
                        sent_at=None,
                    )
                    result.failed += 1
                    continue

                self._send_and_log(
                    session=session,
                    user=user,
                    market=normalized_market,
                    session_type=session_type,
                    message=message,
                    deduplication_key=dedupe_key,
                    report_date=run_at.date(),
                    existing_log=existing_log,
                    result=result,
                )

        logger.info(
            "Scheduled report finished market=%s session_type=%s sent=%s skipped=%s failed=%s snapshots=%s",
            normalized_market,
            session_type,
            result.sent,
            result.skipped,
            result.failed,
            result.snapshots_saved,
        )
        return result

    def run_user_report_now(
        self,
        telegram_chat_id: int,
        now: datetime | None = None,
    ) -> ReportRunResult:
        run_at = now or datetime.now(timezone.utc)
        result = ReportRunResult()
        logger.info("On-demand report started telegram_chat_id=%s", telegram_chat_id)

        with self.session_factory() as session:
            user = session.scalar(
                select(User).where(
                    User.telegram_chat_id == telegram_chat_id,
                    User.is_active.is_(True),
                )
            )
            if user is None:
                logger.info(
                    "On-demand report skipped telegram_chat_id=%s reason=user_not_found",
                    telegram_chat_id,
                )
                return ReportRunResult(skipped=1)

            items = list(
                session.scalars(
                    select(WatchItem)
                    .where(
                        WatchItem.user_id == user.id,
                        WatchItem.is_active.is_(True),
                    )
                    .order_by(WatchItem.market, WatchItem.symbol)
                )
            )
            if not items:
                logger.info(
                    "On-demand report skipped telegram_chat_id=%s reason=no_active_items",
                    telegram_chat_id,
                )
                return ReportRunResult(skipped=1)

            quotes = self._fetch_unique_quotes(
                session=session,
                market_symbols={(item.market, item.symbol) for item in items},
                session_type=SESSION_ON_DEMAND,
                captured_at=run_at,
            )
            result.snapshots_saved += len({(item.market, item.symbol) for item in items})
            message = self._build_report_message(SESSION_ON_DEMAND, items, quotes)
            dedupe_key = (
                f"{run_at.isoformat()}:{SESSION_ON_DEMAND}:{user.id}:{uuid4().hex}"
            )

            self._send_and_log(
                session=session,
                user=user,
                market=None,
                session_type=SESSION_ON_DEMAND,
                message=message,
                deduplication_key=dedupe_key,
                report_date=run_at.date(),
                existing_log=None,
                result=result,
            )

        logger.info(
            "On-demand report finished telegram_chat_id=%s sent=%s skipped=%s failed=%s snapshots=%s",
            telegram_chat_id,
            result.sent,
            result.skipped,
            result.failed,
            result.snapshots_saved,
        )
        return result

    def _fetch_unique_quotes(
        self,
        session: Session,
        market_symbols: set[tuple[str, str]],
        session_type: str,
        captured_at: datetime,
    ) -> dict[tuple[str, str], MarketQuote]:
        quotes: dict[tuple[str, str], MarketQuote] = {}
        for market, symbol in sorted(market_symbols):
            quote, error_message = self._get_price_with_retry(market, symbol)
            if quote is None:
                session.add(
                    PriceSnapshot(
                        market=market,
                        symbol=symbol,
                        current_price=None,
                        provider=self.market_data_provider.__class__.__name__,
                        session_type=session_type,
                        status=STATUS_FAILED,
                        error_message=error_message,
                        captured_at=captured_at,
                    )
                )
                continue

            quotes[(market, symbol)] = quote
            session.add(
                PriceSnapshot(
                    market=quote.market,
                    symbol=quote.symbol,
                    current_price=quote.current_price,
                    provider=quote.provider,
                    session_type=session_type,
                    status=STATUS_SUCCESS,
                    captured_at=captured_at,
                )
            )
        session.commit()
        return quotes

    def _get_price_with_retry(
        self, market: str, symbol: str
    ) -> tuple[MarketQuote | None, str | None]:
        last_error: str | None = None
        total_attempts = self.retry_attempts + 1
        for attempt in range(total_attempts):
            try:
                return self.market_data_provider.get_price(market, symbol), None
            except Exception as exc:  # pragma: no cover - exact provider errors vary.
                last_error = str(exc)
                if attempt < total_attempts - 1 and self.retry_delay_seconds > 0:
                    time.sleep(self.retry_delay_seconds)
        return None, last_error

    def _build_report_message(
        self,
        session_type: str,
        items: list[WatchItem],
        quotes: dict[tuple[str, str], MarketQuote],
    ) -> str:
        lines = [f"[{session_type}] Trade Watch Report"]
        for item in items:
            quote = quotes.get((item.market, item.symbol))
            if quote is None:
                lines.append("")
                lines.append(f"{item.market} {item.symbol}")
                lines.append("Price lookup failed.")
                continue

            lines.append("")
            lines.append(f"{quote.name} ({quote.symbol})")
            lines.append(f"Market: {quote.market}")
            lines.append(f"Current: {self._format_decimal(quote.current_price)}")
            lines.append(
                "Entry: "
                f"{self._format_decimal(item.entry_price)} "
                f"({self._format_percent(quote.current_price, item.entry_price)})"
            )
            lines.append(
                "Stop: "
                f"{self._format_decimal(item.stop_price)} "
                f"({self._format_percent(quote.current_price, item.stop_price)})"
            )
            lines.append(
                "Target: "
                f"{self._format_decimal(item.target_price)} "
                f"({self._format_percent(quote.current_price, item.target_price)})"
            )
            lines.append(f"Status: {self._status_summary(quote.current_price, item)}")
        return "\n".join(lines)

    def _send_and_log(
        self,
        session: Session,
        user: User,
        market: str | None,
        session_type: str,
        message: str,
        deduplication_key: str,
        report_date: date,
        existing_log: NotificationLog | None,
        result: ReportRunResult,
    ) -> None:
        try:
            self.notifier.send_message(user.telegram_chat_id, message)
        except Exception as exc:  # pragma: no cover - depends on network/provider.
            logger.exception(
                "Telegram notification failed telegram_chat_id=%s session_type=%s",
                user.telegram_chat_id,
                session_type,
            )
            self._upsert_notification_log(
                session=session,
                existing_log=existing_log,
                user=user,
                market=market,
                session_type=session_type,
                status=STATUS_FAILED,
                message=message,
                error_message=str(exc),
                deduplication_key=deduplication_key,
                report_date=report_date,
                sent_at=None,
            )
            result.failed += 1
            return

        self._upsert_notification_log(
            session=session,
            existing_log=existing_log,
            user=user,
            market=market,
            session_type=session_type,
            status=STATUS_SENT,
            message=message,
            error_message=None,
            deduplication_key=deduplication_key,
            report_date=report_date,
            sent_at=datetime.now(timezone.utc),
        )
        logger.info(
            "Telegram notification sent telegram_chat_id=%s session_type=%s",
            user.telegram_chat_id,
            session_type,
        )
        result.sent += 1

    def _upsert_notification_log(
        self,
        session: Session,
        existing_log: NotificationLog | None,
        user: User,
        market: str | None,
        session_type: str,
        status: str,
        message: str,
        error_message: str | None,
        deduplication_key: str,
        report_date: date,
        sent_at: datetime | None,
    ) -> None:
        log = existing_log or NotificationLog(
            user_id=user.id,
            telegram_chat_id=user.telegram_chat_id,
            deduplication_key=deduplication_key,
        )
        log.market = market
        log.session_type = session_type
        log.status = status
        log.message = message
        log.error_message = error_message
        log.report_date = report_date
        log.sent_at = sent_at
        session.add(log)
        session.commit()

    def _get_log_by_deduplication_key(
        self, session: Session, deduplication_key: str
    ) -> NotificationLog | None:
        return session.scalar(
            select(NotificationLog).where(
                NotificationLog.deduplication_key == deduplication_key
            )
        )

    @staticmethod
    def _scheduled_dedupe_key(user_id: int, session_type: str, report_date: date) -> str:
        return f"{report_date.isoformat()}:{session_type}:{user_id}"

    @staticmethod
    def _has_sendable_quote(
        items: list[WatchItem],
        quotes: dict[tuple[str, str], MarketQuote],
    ) -> bool:
        return any((item.market, item.symbol) in quotes for item in items)

    @staticmethod
    def _format_percent(current_price: Decimal, basis: Decimal) -> str:
        diff = ((current_price - basis) / basis * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        sign = "+" if diff >= 0 else ""
        return f"{sign}{diff}%"

    @staticmethod
    def _format_decimal(value: Decimal) -> str:
        return f"{value.normalize():f}"

    @staticmethod
    def _status_summary(current_price: Decimal, item: WatchItem) -> str:
        if current_price <= item.stop_price:
            return "At or below stop price"
        if current_price >= item.target_price:
            return "At or above target price"
        if current_price >= item.entry_price:
            return "Above entry price"
        return "Below entry price"
