"""Database engine: the connection pool shared by the whole application."""

from functools import lru_cache

from sqlalchemy import URL, Engine, create_engine

from app.core.config import get_settings


def build_engine(url: URL) -> Engine:
    return create_engine(
        url,
        # Test pooled connections before use, so a database restart is harmless.
        pool_pre_ping=True,
        # Fail fast when the database is down, and always read timestamps in UTC.
        connect_args={"connect_timeout": 3, "options": "-c timezone=utc"},
    )


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)
