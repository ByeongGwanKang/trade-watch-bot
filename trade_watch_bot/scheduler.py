from __future__ import annotations

import logging
from collections.abc import Callable
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from trade_watch_bot.settings import Settings

ReportJob = Callable[[str, str], None]
logger = logging.getLogger(__name__)


def build_scheduler(report_job: ReportJob, settings: Settings) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone=ZoneInfo(settings.kr_market_timezone))

    job = scheduler.add_job(
        lambda: report_job("KR", "KR_OPEN"),
        CronTrigger(
            hour=settings.kr_open_hour,
            minute=settings.kr_open_minute,
            timezone=ZoneInfo(settings.kr_market_timezone),
        ),
        id="kr_open_report",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("Registered scheduler job id=%s market=KR session_type=KR_OPEN", job.id)

    job = scheduler.add_job(
        lambda: report_job("KR", "KR_CLOSE"),
        CronTrigger(
            hour=settings.kr_close_hour,
            minute=settings.kr_close_minute,
            timezone=ZoneInfo(settings.kr_market_timezone),
        ),
        id="kr_close_report",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("Registered scheduler job id=%s market=KR session_type=KR_CLOSE", job.id)

    job = scheduler.add_job(
        lambda: report_job("US", "US_OPEN"),
        CronTrigger(
            hour=settings.us_open_hour,
            minute=settings.us_open_minute,
            timezone=ZoneInfo(settings.us_market_timezone),
        ),
        id="us_open_report",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("Registered scheduler job id=%s market=US session_type=US_OPEN", job.id)

    job = scheduler.add_job(
        lambda: report_job("US", "US_CLOSE"),
        CronTrigger(
            hour=settings.us_close_hour,
            minute=settings.us_close_minute,
            timezone=ZoneInfo(settings.us_market_timezone),
        ),
        id="us_close_report",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("Registered scheduler job id=%s market=US session_type=US_CLOSE", job.id)
    return scheduler
