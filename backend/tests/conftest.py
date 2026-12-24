"""Shared fixtures. Tests use a real PostgreSQL, in databases separate from the main one."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import respx
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.engine import build_engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@contextmanager
def temporary_database(suffix: str) -> Iterator[URL]:
    """Create an empty database next to the main one, and drop it afterwards."""
    main_url = get_settings().database_url
    name = f"{main_url.database}_{suffix}"
    # CREATE and DROP DATABASE cannot run inside a transaction.
    server = build_engine(main_url).execution_options(isolation_level="AUTOCOMMIT")
    drop = text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    try:
        with server.connect() as connection:
            connection.execute(drop)
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield main_url.set(database=name)
        with server.connect() as connection:
            connection.execute(drop)
    finally:
        server.dispose()


def alembic_config(url: URL) -> Config:
    config = Config(ALEMBIC_INI)
    config.attributes["url"] = url
    return config


@pytest.fixture(autouse=True)
def mocked_http() -> Iterator[respx.MockRouter]:
    """Block the network: a request without a prepared answer fails the test."""
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with httpx.Client() as http_client:
        yield http_client


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Engine for a test database whose tables were created by the migrations."""
    with temporary_database("test") as url:
        command.upgrade(alembic_config(url), "head")
        test_engine = build_engine(url)
        yield test_engine
        test_engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Session whose changes are rolled back after each test."""
    with Session(engine) as test_session:
        yield test_session
        test_session.rollback()
