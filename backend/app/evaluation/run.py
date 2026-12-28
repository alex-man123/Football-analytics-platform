"""Calculate one evaluation that was started through the API.

It uses the same functions as "python -m app.evaluation compare", so the numbers are the
same. It returns them instead of saving official results, and it reads through a connection
on which PostgreSQL refuses every change.
"""

from typing import Any

import pandas as pd
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.evaluation.backtest import evaluate
from app.evaluation.comparison import METHOD, compare_models, label, run_backtests
from app.evaluation.splits import SPLIT_SEASONS, results_for
from app.features.matches import load_results, portable_fingerprint
from app.models import DatasetSplit, Team
from app.predictions.base import PredictionModel
from app.predictions.reference import ReferenceModel
from app.predictions.service import create_models


def runnable_models() -> list[PredictionModel]:
    """The models in use, with their frozen settings, and the reference."""
    return [*create_models(), ReferenceModel()]


def calculate(
    engine: Engine, split: DatasetSplit, labels: list[str], leagues: list[str]
) -> dict[str, Any]:
    """Evaluate the models on one split. Everything returned can be written as JSON."""
    available = {label(model): model for model in runnable_models()}
    models = {name: available[name] for name in labels}
    results, names = read_results(engine, split, leagues)
    # One process: it is fast enough, and nothing is left behind if it has to be stopped.
    predictions = run_backtests(models, results, SPLIT_SEASONS[split], workers=1)
    return {
        "method": METHOD,
        "data": [
            {
                "league": league,
                "results": len(matches),
                "latest_result_at": matches["kickoff_at"].iloc[-1].isoformat(),
                "fingerprint": portable_fingerprint(matches, names),
            }
            for league, matches in results.items()
        ],
        "performance": describe_performance(models, predictions),
    }


def read_results(
    engine: Engine, split: DatasetSplit, leagues: list[str]
) -> tuple[dict[str, pd.DataFrame], dict[int, str]]:
    """Results up to the end of the split, and the names of the teams.

    One snapshot for everything: an import at the same time cannot mix old and new results.
    """
    snapshot = engine.execution_options(
        isolation_level="REPEATABLE READ", postgresql_readonly=True
    )
    with Session(snapshot) as session:
        results = {code: results_for(load_results(session, code), split) for code in leagues}
        names = {team_id: name for team_id, name in session.execute(select(Team.id, Team.name))}
    return results, names


def describe_performance(
    models: dict[str, PredictionModel], predictions: dict[str, pd.DataFrame]
) -> list[dict[str, Any]]:
    """Metrics over all matches, with verdicts, then for each league and season."""
    overall = compare_models(models, predictions)
    parts = [
        (name, None, None, rows, overall[name]) for name, rows in predictions.items()
    ]
    for name, rows in predictions.items():
        for (league, season), matches in rows.groupby(["league", "season"], sort=False):
            parts.append((name, league, int(season), matches, evaluate(matches)))
    return [
        {
            "model": models[name].name,
            "version": models[name].version,
            "league": league,
            "season": season,
            "market": market,
            "period_start": matches["kickoff_at"].min().date().isoformat(),
            "period_end": matches["kickoff_at"].max().date().isoformat(),
            "sample_size": len(matches),
            "metrics": metrics,
        }
        for name, league, season, matches, markets in parts
        for market, metrics in markets.items()
    ]
