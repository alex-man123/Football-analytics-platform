"""Start evaluations of the models in use, and read earlier ones."""

import logging
from typing import Any, get_args

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app.data.catalog import LEAGUES
from app.evaluation.comparison import LIMITATIONS
from app.evaluation.splits import SPLIT_SEASONS
from app.models import (
    BacktestRun,
    DatasetSplit,
    League,
    Match,
    MatchStatus,
    ModelVersion,
    Season,
    ValidationStatus,
)
from app.predictions.reference import ReferenceModel
from app.predictions.service import create_models
from app.schemas.backtesting import (
    BacktestRequest,
    BacktestResults,
    BacktestRunDetail,
    BacktestRunItem,
    BacktestScope,
    ModelLabel,
)
from app.schemas.common import Page, PageQuery
from app.schemas.models import PerformanceItem
from app.services.backtest_process import BacktestSupervisor
from app.services.backtest_states import close_interrupted, fail_run
from app.services.errors import ConflictError, NotFoundError, StartError
from app.services.models import describe_model
from app.services.reference import require_league

logger = logging.getLogger(__name__)

NOTE = get_args(BacktestResults.model_fields["note"].annotation)[0]


def start_run(
    engine: Engine, supervisor: BacktestSupervisor, request: BacktestRequest
) -> BacktestRunItem:
    """Save a new run and start its process. The answer does not wait for the results."""
    with Session(engine) as session, session.begin():
        scope = describe_scope(session, request)
        close_interrupted(session)
        run = BacktestRun(request=scope.model_dump(mode="json"))
        session.add(run)
        try:
            session.flush()
        except IntegrityError as error:
            if error.orig.diag.constraint_name != "uq_backtest_runs_active":
                raise
            raise ConflictError(
                "backtest_already_running",
                "Another backtest is running. Only one can run at a time.",
            ) from None
        item = describe_run(run)
    # The process can only see a run that is already committed.
    try:
        supervisor.start(engine, item.id)
    except Exception as error:
        logger.error("Backtest run %s did not start: %s", item.id, type(error).__name__)
        with Session(engine) as session, session.begin():
            fail_run(session, item.id, "not_started")
        raise StartError(
            "backtest_not_started", f"The process of backtest run {item.id} could not start."
        ) from None
    return item


def describe_scope(session: Session, request: BacktestRequest) -> BacktestScope:
    models = [
        model for model in create_models() if request.models is None or model.name in request.models
    ]
    leagues = request.leagues
    if leagues is None:
        leagues = list(session.scalars(select(League.code)))
    for code in leagues:
        require_league(session, code)
    check_results(session, request.split, leagues)
    return BacktestScope(
        split=request.split,
        models=[
            ModelLabel(name=model.name, version=model.version)
            for model in [*models, ReferenceModel()]
        ],
        leagues=sorted(leagues, key=league_order),
    )


def league_order(code: str) -> tuple[int, str]:
    """The order of the command line. The intervals depend a little on it."""
    known = [league.code for league in LEAGUES]
    return known.index(code) if code in known else len(known), code


def check_results(session: Session, split: DatasetSplit, leagues: list[str]) -> None:
    seasons = [str(year) for year in SPLIT_SEASONS[split]]
    found = set(
        session.scalars(
            select(League.code)
            .join(Season, Season.league_id == League.id)
            .join(Match, Match.season_id == Season.id)
            .where(
                func.left(Season.label, 4).in_(seasons),
                Match.status == MatchStatus.FINISHED,
                Match.validation_status == ValidationStatus.VERIFIED,
            )
            .distinct()
        )
    )
    missing = sorted(set(leagues) - found, key=league_order)
    if missing or not leagues:
        raise ConflictError(
            "no_results_to_evaluate",
            f"There are no results in the {split} seasons for: "
            f"{', '.join(missing) or 'any league'}. Import them first.",
        )


def list_runs(session: Session, query: PageQuery) -> Page[BacktestRunItem]:
    """From the newest to the oldest, without results."""
    rows = session.scalars(
        select(BacktestRun)
        .options(defer(BacktestRun.results))
        .order_by(BacktestRun.id.desc())
        .limit(query.limit)
        .offset(query.offset)
    )
    return Page[BacktestRunItem](
        items=[describe_run(run) for run in rows],
        total=session.scalar(select(func.count()).select_from(BacktestRun)),
        limit=query.limit,
        offset=query.offset,
    )


def read_run(session: Session, run_id: int) -> BacktestRunDetail:
    run = session.get(BacktestRun, run_id)
    if run is None:
        raise NotFoundError("run_not_found", f"Backtest run {run_id} does not exist")
    item = describe_run(run)
    results = describe_results(run.results, item.request.split) if run.results else None
    return BacktestRunDetail(**item.model_dump(), results=results)


def describe_run(run: BacktestRun) -> BacktestRunItem:
    return BacktestRunItem(
        id=run.id,
        status=run.status,
        request=BacktestScope.model_validate(run.request),
        error_type=run.error_type,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def describe_results(results: dict[str, Any], split: DatasetSplit) -> BacktestResults:
    """In the same shape as the official results in /models/performance."""
    return BacktestResults(
        method=results["method"],
        data=results["data"],
        performance=[
            PerformanceItem(
                model=describe_model(ModelVersion(name=item["model"], version=item["version"])),
                split=split,
                market=item["market"],
                league=item["league"],
                season=item["season"] and f"{item['season']}/{(item['season'] + 1) % 100:02}",
                period_start=item["period_start"],
                period_end=item["period_end"],
                sample_size=item["sample_size"],
                metrics={
                    key: value for key, value in item["metrics"].items() if key != "comparisons"
                },
                comparisons=item["metrics"].get("comparisons", []),
                limitations=LIMITATIONS,
            )
            for item in results["performance"]
        ],
        note=NOTE,
    )
