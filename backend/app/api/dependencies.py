"""What endpoints receive from FastAPI. Tests replace these functions."""

from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.engine import get_engine
from app.schemas.common import StrictQuery
from app.services.backtest_process import BacktestSupervisor


def get_read_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    """Session for GET requests. PostgreSQL itself refuses any change made through it."""
    with Session(engine.execution_options(postgresql_readonly=True)) as session:
        yield session


def get_now() -> datetime:
    return datetime.now(UTC)


@lru_cache
def get_supervisor() -> BacktestSupervisor:
    """The same one for the whole API, because only one backtest can run at a time."""
    return BacktestSupervisor()


def refuse_parameters(query: Annotated[StrictQuery, Query()]) -> None:
    """For endpoints without query parameters: any parameter is an error, not ignored."""


ReadSession = Annotated[Session, Depends(get_read_session)]
# Only for requests that change something. GET requests use ReadSession.
WriteEngine = Annotated[Engine, Depends(get_engine)]
Supervisor = Annotated[BacktestSupervisor, Depends(get_supervisor)]
Now = Annotated[datetime, Depends(get_now)]
