from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from app.api.dependencies import (
    ReadSession,
    Supervisor,
    WriteEngine,
    refuse_parameters,
)
from app.api.errors import CONFLICT, INVALID, NOT_FOUND, NOT_STARTED, UNAVAILABLE
from app.schemas.backtesting import BacktestRequest, BacktestRunDetail, BacktestRunItem
from app.schemas.common import Page, PageQuery, RecordId
from app.services import backtesting

router = APIRouter(tags=["backtesting"], responses=UNAVAILABLE | INVALID)


@router.post(
    "/backtesting/runs",
    status_code=202,
    responses=NOT_FOUND | CONFLICT | NOT_STARTED,
    dependencies=[Depends(refuse_parameters)],
)
def start_run(
    request: Request,
    response: Response,
    engine: WriteEngine,
    supervisor: Supervisor,
    body: BacktestRequest,
) -> BacktestRunItem:
    """Evaluate the models in use again. Ask for the run in the Location header until it ends.

    The settings are frozen. The official results in /models/performance never change.
    """
    run = backtesting.start_run(engine, supervisor, body)
    response.headers["Location"] = request.app.url_path_for("read_run", run_id=run.id)
    return run


@router.get("/backtesting/runs")
def read_runs(
    session: ReadSession, query: Annotated[PageQuery, Query()]
) -> Page[BacktestRunItem]:
    """Every run from the newest, without its results."""
    return backtesting.list_runs(session, query)


@router.get(
    "/backtesting/runs/{run_id}", responses=NOT_FOUND, dependencies=[Depends(refuse_parameters)]
)
def read_run(session: ReadSession, run_id: Annotated[RecordId, Path()]) -> BacktestRunDetail:
    """The state of a run, and its results when it is completed."""
    return backtesting.read_run(session, run_id)
