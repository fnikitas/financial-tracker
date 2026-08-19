"""Синхронная настройка SQLAlchemy для Telegram-бота и REST API."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Iterator, Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database.models import Base


DATABASE_URL = get_settings().database_url


def create_engine_from_url(database_url: str, echo: bool = False) -> Engine:
    """Создать engine с безопасными настройками SQLite и других SQL-СУБД."""

    url = make_url(database_url)
    engine_options = {
        "echo": echo,
        "pool_pre_ping": True,
    }

    if url.get_backend_name() == "sqlite":
        engine_options["connect_args"] = {"check_same_thread": False}
        if url.database in (None, "", ":memory:"):
            engine_options["poolclass"] = StaticPool

    database_engine = create_engine(database_url, **engine_options)

    if url.get_backend_name() == "sqlite":

        @event.listens_for(database_engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return database_engine


def create_session_factory(database_engine: Engine) -> sessionmaker:
    """Создать фабрику синхронных сессий для указанного engine."""

    return sessionmaker(
        bind=database_engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


def _ensure_sqlite_directory(database_engine: Engine) -> None:
    if database_engine.url.get_backend_name() != "sqlite":
        return

    database_path = database_engine.url.database
    if not database_path or database_path == ":memory:" or database_path.startswith("file:"):
        return

    path = Path(database_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)


def init_db(database_engine: Optional[Engine] = None) -> None:
    """Создать каталог SQLite и все объявленные ORM-таблицы."""

    target_engine = database_engine or engine
    _ensure_sqlite_directory(target_engine)
    Base.metadata.create_all(bind=target_engine)


engine = create_engine_from_url(DATABASE_URL)
SessionLocal = create_session_factory(engine)


def get_db() -> Generator[Session, None, None]:
    """Предоставить сессию как FastAPI-зависимость и гарантированно закрыть её."""

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Предоставить транзакционную сессию для скриптов и запуска бота."""

    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
