import logging

from trade_watch_bot.scheduler import build_scheduler
from trade_watch_bot.settings import Settings


def test_scheduler_registers_four_market_session_jobs(caplog) -> None:
    caplog.set_level(logging.INFO)
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="sqlite:///./test.db",
    )

    scheduler = build_scheduler(
        report_job=lambda market, session_type: None,
        settings=settings,
    )

    assert {job.id for job in scheduler.get_jobs()} == {
        "kr_open_report",
        "kr_close_report",
        "us_open_report",
        "us_close_report",
    }
    assert "Registered scheduler job" in caplog.text
