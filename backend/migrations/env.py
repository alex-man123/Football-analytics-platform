"""Alembic entry point: runs migrations against the configured database."""

from logging.config import fileConfig
from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext

from app.core.config import get_settings
from app.db.engine import build_engine
from app.db.types import UtcDateTime
from app.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    """Write UtcDateTime as plain SQL type, so migrations never import application code."""
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return "sa.DateTime(timezone=True)"
    return False  # Use Alembic's default for everything else.


# Tests pass their own database URL. Otherwise use the application settings.
url = config.attributes.get("url") or get_settings().database_url
engine = build_engine(url)

with engine.connect() as connection:
    context.configure(
        connection=connection, target_metadata=Base.metadata, render_item=render_item
    )
    with context.begin_transaction():
        context.run_migrations()

engine.dispose()
