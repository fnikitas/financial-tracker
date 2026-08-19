"""Общие изолированные фикстуры базы данных и REST API."""

from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.main import create_app
from app.database.database import (
    create_engine_from_url,
    create_session_factory,
    init_db,
)
from app.database.models import Base


@pytest.fixture
def database_engine() -> Generator[Engine, None, None]:
    engine = create_engine_from_url("sqlite://")
    init_db(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def session_factory(database_engine: Engine) -> sessionmaker:
    return create_session_factory(database_engine)


@pytest.fixture
def session(session_factory: sessionmaker) -> Generator[Session, None, None]:
    database_session = session_factory()
    try:
        yield database_session
    finally:
        database_session.close()


@pytest.fixture
def client(
    session_factory: sessionmaker,
    database_engine: Engine,
) -> Generator[TestClient, None, None]:
    application = create_app(
        session_factory=session_factory,
        database_engine=database_engine,
    )
    with TestClient(application) as test_client:
        yield test_client
