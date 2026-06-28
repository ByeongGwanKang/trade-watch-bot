from __future__ import annotations

from datetime import datetime, timezone
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from trade_watch_bot.db import SessionLocal
from trade_watch_bot.models import User
from trade_watch_bot.providers.factory import create_market_data_provider
from trade_watch_bot.services.notifications import TelegramNotifier
from trade_watch_bot.services.reporting import MarketCalendar, ReportService
from trade_watch_bot.services.watchlist import (
    add_watch_item,
    list_watch_items,
    register_user,
    remove_watch_item_by_symbol,
    update_watch_item_prices,
)
from trade_watch_bot.settings import Settings, get_settings

COMMANDS = {
    "start",
    "help",
    "add",
    "list",
    "remove",
    "update",
    "report_now",
}

HELP_TEXT = """Trade Watch Bot

/start - Register this Telegram chat
/help - Show commands
/add <KR|US> <symbol> <entry_price> <stop_price> <target_price>
/list - Show my watch list
/remove <symbol> - Remove a watch item
/update <symbol> <entry_price> <stop_price> <target_price>
/report_now - Send an immediate report

Examples:
/add KR 005930 70000 65000 80000
/add US AAPL 180 160 220
"""


def build_application(settings: Settings | None = None) -> Application:
    app_settings = settings or get_settings()
    application = Application.builder().token(app_settings.telegram_bot_token).build()

    notifier = TelegramNotifier(app_settings.telegram_bot_token)
    report_service = ReportService(
        session_factory=SessionLocal,
        market_data_provider=create_market_data_provider(app_settings),
        notifier=notifier,
        retry_attempts=app_settings.price_retry_attempts,
        retry_delay_seconds=app_settings.price_retry_delay_seconds,
        calendar=MarketCalendar(skip_weekends=app_settings.skip_weekends),
    )
    application.bot_data["settings"] = app_settings
    application.bot_data["session_factory"] = SessionLocal
    application.bot_data["report_service"] = report_service

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("add", add_command))
    application.add_handler(CommandHandler("list", list_command))
    application.add_handler(CommandHandler("remove", remove_command))
    application.add_handler(CommandHandler("update", update_command))
    application.add_handler(CommandHandler("report_now", report_now_command))
    return application


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _ensure_user(update, context)
    await update.effective_message.reply_text(
        f"Registered chat {user.telegram_chat_id}. Use /help to see commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(HELP_TEXT)


async def add_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _ensure_user(update, context)
    args = context.args
    if len(args) != 5:
        await update.effective_message.reply_text(
            "Usage: /add <KR|US> <symbol> <entry_price> <stop_price> <target_price>"
        )
        return

    market, symbol, entry_price, stop_price, target_price = args
    try:
        with _session_factory(context)() as session:
            db_user = register_user(
                session,
                telegram_chat_id=user.telegram_chat_id,
                username=user.username,
                first_name=user.first_name,
            )
            item = add_watch_item(
                session,
                db_user,
                market,
                symbol,
                entry_price,
                stop_price,
                target_price,
            )
    except ValueError as exc:
        await update.effective_message.reply_text(f"Invalid input: {exc}")
        return

    await update.effective_message.reply_text(
        f"Added {item.market} {item.symbol}: entry {item.entry_price}, "
        f"stop {item.stop_price}, target {item.target_price}."
    )


async def list_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _ensure_user(update, context)
    with _session_factory(context)() as session:
        db_user = register_user(
            session,
            telegram_chat_id=user.telegram_chat_id,
            username=user.username,
            first_name=user.first_name,
        )
        items = list_watch_items(session, db_user)

    if not items:
        await update.effective_message.reply_text("No active watch items.")
        return

    lines = ["My watch items:"]
    for item in items:
        lines.append(
            f"- {item.market} {item.symbol}: entry {item.entry_price}, "
            f"stop {item.stop_price}, target {item.target_price}"
        )
    await update.effective_message.reply_text("\n".join(lines))


async def remove_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _ensure_user(update, context)
    if len(context.args) != 1:
        await update.effective_message.reply_text("Usage: /remove <symbol>")
        return

    with _session_factory(context)() as session:
        db_user = register_user(
            session,
            telegram_chat_id=user.telegram_chat_id,
            username=user.username,
            first_name=user.first_name,
        )
        removed = remove_watch_item_by_symbol(session, db_user, context.args[0])

    if removed:
        await update.effective_message.reply_text(f"Removed {context.args[0].upper()}.")
    else:
        await update.effective_message.reply_text("No active item found for that symbol.")


async def update_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _ensure_user(update, context)
    if len(context.args) != 4:
        await update.effective_message.reply_text(
            "Usage: /update <symbol> <entry_price> <stop_price> <target_price>"
        )
        return

    symbol, entry_price, stop_price, target_price = context.args
    try:
        with _session_factory(context)() as session:
            db_user = register_user(
                session,
                telegram_chat_id=user.telegram_chat_id,
                username=user.username,
                first_name=user.first_name,
            )
            updated = update_watch_item_prices(
                session,
                db_user,
                symbol,
                entry_price,
                stop_price,
                target_price,
            )
    except ValueError as exc:
        await update.effective_message.reply_text(f"Invalid input: {exc}")
        return

    if updated:
        await update.effective_message.reply_text(f"Updated {symbol.upper()}.")
    else:
        await update.effective_message.reply_text("No active item found for that symbol.")


async def report_now_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _ensure_user(update, context)
    report_service: ReportService = context.application.bot_data["report_service"]
    result = report_service.run_user_report_now(
        user.telegram_chat_id,
        now=datetime.now(timezone.utc),
    )
    await update.effective_message.reply_text(
        f"Report requested. sent={result.sent}, skipped={result.skipped}, failed={result.failed}"
    )


async def _ensure_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> User:
    telegram_user = update.effective_user
    chat = update.effective_chat
    if telegram_user is None or chat is None:
        raise RuntimeError("Telegram update does not include user/chat information")

    with _session_factory(context)() as session:
        return register_user(
            session,
            telegram_chat_id=chat.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name,
        )


def _session_factory(context: ContextTypes.DEFAULT_TYPE):
    return context.application.bot_data["session_factory"]
