from decimal import Decimal

from trade_watch_bot.models import WatchItem
from trade_watch_bot.services.watchlist import (
    add_watch_item,
    list_watch_items,
    register_user,
    remove_watch_item_by_symbol,
    update_watch_item_prices,
)


def test_users_can_store_same_symbol_with_different_prices(session_factory) -> None:
    with session_factory() as session:
        first_user = register_user(session, telegram_chat_id=1001, username="alpha")
        second_user = register_user(session, telegram_chat_id=1002, username="beta")

        add_watch_item(session, first_user, "US", "AAPL", "100", "90", "120")
        add_watch_item(session, second_user, "US", "AAPL", "200", "180", "250")

        first_item = list_watch_items(session, first_user)[0]
        second_item = list_watch_items(session, second_user)[0]

    assert first_item.symbol == second_item.symbol == "AAPL"
    assert first_item.entry_price == Decimal("100")
    assert second_item.entry_price == Decimal("200")


def test_remove_marks_item_inactive_and_list_hides_it(session_factory) -> None:
    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "KR", "005930", "70000", "65000", "80000")

        removed = remove_watch_item_by_symbol(session, user, "005930")

        visible_items = list_watch_items(session, user)
        stored_item = session.query(WatchItem).one()

    assert removed is True
    assert visible_items == []
    assert stored_item.is_active is False


def test_update_changes_existing_price_thresholds(session_factory) -> None:
    with session_factory() as session:
        user = register_user(session, telegram_chat_id=1001, username="alpha")
        add_watch_item(session, user, "US", "AAPL", "100", "90", "120")

        updated = update_watch_item_prices(session, user, "aapl", "110", "95", "130")
        item = list_watch_items(session, user)[0]

    assert updated is True
    assert item.entry_price == Decimal("110")
    assert item.stop_price == Decimal("95")
    assert item.target_price == Decimal("130")
