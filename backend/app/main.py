import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api import (
    backtesting,
    health,
    matches,
    models,
    predictions,
    quality,
    reference,
    teams,
)
from app.api.dependencies import get_supervisor
from app.api.errors import register_error_handlers
from app.db.engine import get_engine
from app.services.backtest_states import close_interrupted

logger = logging.getLogger(__name__)


def close_interrupted_run() -> None:
    try:
        with Session(get_engine()) as session, session.begin():
            if close_interrupted(session):
                logger.warning("A backtest was interrupted when the API stopped")
    except Exception as error:
        # The API must start without a database too. The next backtest tries this again.
        logger.warning("Interrupted backtests were not checked: %s", type(error).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(close_interrupted_run)
    yield
    await run_in_threadpool(get_supervisor().stop)


app = FastAPI(title="AI Sports Predictor API", version="0.1.0", lifespan=lifespan)
register_error_handlers(app)
app.include_router(health.router, prefix="/api/v1")
app.include_router(reference.router, prefix="/api/v1")
app.include_router(matches.router, prefix="/api/v1")
app.include_router(teams.router, prefix="/api/v1")
app.include_router(quality.router, prefix="/api/v1")
app.include_router(predictions.router, prefix="/api/v1")
app.include_router(models.router, prefix="/api/v1")
app.include_router(backtesting.router, prefix="/api/v1")
