"""What endpoints receive from FastAPI. Tests replace these functions."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.engine import get_engine
from app.schemas.common import StrictQuery


def get_read_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    """Session for GET requests. PostgreSQL itself refuses any change made through it."""
    with Session(engine.execution_options(postgresql_readonly=True)) as session:
        yield session


def get_now() -> datetime:
    return datetime.now(UTC)


def refuse_parameters(query: Annotated[StrictQuery, Query()]) -> None:
    """For endpoints without query parameters: any parameter is an error, not ignored."""


ReadSession = Annotated[Session, Depends(get_read_session)]
Now = Annotated[datetime, Depends(get_now)]
