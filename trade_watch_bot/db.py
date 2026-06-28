from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from trade_watch_bot.settings import get_settings, normalize_database_url


class Base(DeclarativeBase):
    pass


def _engine_kwargs(database_url: str) -> dict:
    if database_url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {}


def create_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    url = normalize_database_url(database_url or get_settings().database_url)
    engine = create_engine(url, future=True, **_engine_kwargs(url))
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


SessionLocal = create_session_factory()


def init_db() -> None:
    from trade_watch_bot import models  # noqa: F401

    Base.metadata.create_all(bind=SessionLocal.kw["bind"])
