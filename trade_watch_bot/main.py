from __future__ import annotations

import logging

from trade_watch_bot.bot import build_application
from trade_watch_bot.db import init_db
from trade_watch_bot.scheduler import build_scheduler
from trade_watch_bot.services.reporting import ReportService
from trade_watch_bot.settings import database_kind, get_settings, validate_runtime_settings

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    settings = get_settings()
    validate_runtime_settings(settings)
    logger.info(
        "Starting TradeWatchBot app_env=%s database=%s market_data_provider=%s timezone=%s",
        settings.app_env,
        database_kind(settings.database_url),
        settings.market_data_provider,
        settings.tz,
    )

    init_db()
    logger.info("Database initialized using %s", database_kind(settings.database_url))

    application = build_application(settings)
    logger.info("Telegram bot initialized and command handlers registered")

    report_service: ReportService = application.bot_data["report_service"]
    scheduler = build_scheduler(report_service.run_scheduled_report, settings)
    scheduler.start()
    logger.info("APScheduler started with %s jobs", len(scheduler.get_jobs()))

    try:
        logger.info("Starting Telegram polling")
        application.run_polling()
    finally:
        logger.info("Shutting down APScheduler")
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    main()
