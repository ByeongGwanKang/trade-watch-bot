from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_watch_bot.models import User, WatchItem
from trade_watch_bot.validation import (
    normalize_lookup_symbol,
    normalize_market,
    normalize_symbol,
    parse_positive_price,
)


def register_user(
    session: Session,
    telegram_chat_id: int,
    username: str | None = None,
    first_name: str | None = None,
) -> User:
    user = session.scalar(select(User).where(User.telegram_chat_id == telegram_chat_id))
    if user is None:
        user = User(
            telegram_chat_id=telegram_chat_id,
            username=username,
            first_name=first_name,
        )
        session.add(user)
    else:
        user.username = username or user.username
        user.first_name = first_name or user.first_name
        user.is_active = True

    session.commit()
    session.refresh(user)
    return user


def add_watch_item(
    session: Session,
    user: User,
    market: str,
    symbol: str,
    entry_price: str,
    stop_price: str,
    target_price: str,
) -> WatchItem:
    normalized_market = normalize_market(market)
    normalized_symbol = normalize_symbol(normalized_market, symbol)
    entry = parse_positive_price(entry_price)
    stop = parse_positive_price(stop_price)
    target = parse_positive_price(target_price)

    item = session.scalar(
        select(WatchItem).where(
            WatchItem.user_id == user.id,
            WatchItem.market == normalized_market,
            WatchItem.symbol == normalized_symbol,
        )
    )

    if item is None:
        item = WatchItem(
            user_id=user.id,
            market=normalized_market,
            symbol=normalized_symbol,
            entry_price=entry,
            stop_price=stop,
            target_price=target,
            is_active=True,
        )
        session.add(item)
    else:
        item.entry_price = entry
        item.stop_price = stop
        item.target_price = target
        item.is_active = True

    session.commit()
    session.refresh(item)
    return item


def list_watch_items(session: Session, user: User) -> list[WatchItem]:
    return list(
        session.scalars(
            select(WatchItem)
            .where(WatchItem.user_id == user.id, WatchItem.is_active.is_(True))
            .order_by(WatchItem.market, WatchItem.symbol)
        )
    )


def find_active_watch_item_by_symbol(
    session: Session,
    user: User,
    symbol: str,
) -> WatchItem | None:
    normalized_symbol = normalize_lookup_symbol(symbol)
    return session.scalar(
        select(WatchItem).where(
            WatchItem.user_id == user.id,
            WatchItem.symbol == normalized_symbol,
            WatchItem.is_active.is_(True),
        )
    )


def remove_watch_item_by_symbol(session: Session, user: User, symbol: str) -> bool:
    item = find_active_watch_item_by_symbol(session, user, symbol)
    if item is None:
        return False

    item.is_active = False
    session.commit()
    return True


def update_watch_item_prices(
    session: Session,
    user: User,
    symbol: str,
    entry_price: str,
    stop_price: str,
    target_price: str,
) -> bool:
    item = find_active_watch_item_by_symbol(session, user, symbol)
    if item is None:
        return False

    item.entry_price = parse_positive_price(entry_price)
    item.stop_price = parse_positive_price(stop_price)
    item.target_price = parse_positive_price(target_price)
    session.commit()
    session.refresh(item)
    return True
