from trade_watch_bot.bot import COMMANDS


def test_required_telegram_commands_are_registered() -> None:
    assert {
        "start",
        "help",
        "add",
        "list",
        "remove",
        "update",
        "report_now",
    }.issubset(COMMANDS)
