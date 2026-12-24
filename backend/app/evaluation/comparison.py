"""Compare models on the same matches, and save the results."""

import os
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.evaluation.backtest import backtest, evaluate
from app.evaluation.splits import SPLIT_SEASONS, TRAINING_SEASONS
from app.models import DatasetSplit, EvaluationResult, League, Season
from app.predictions.base import PredictionModel
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel
from app.predictions.poisson import PoissonModel
from app.predictions.reference import ReferenceModel
from app.predictions.service import create_models, get_model_version

LIMITATIONS = (
    "Only league results are used: no injuries, line-ups, cups or odds. Matches of the same "
    "day do not see each other's results."
)


def models_to_compare() -> list[PredictionModel]:
    """The frozen models, their starting versions, and the reference.

    There is no way to pass other settings, so the holdout cannot be used for tuning.
    """
    return [*create_models(), PoissonModel(), DixonColesModel(), EloModel(), ReferenceModel()]


def label(model: PredictionModel) -> str:
    return f"{model.name} {model.version}"


def run_backtests(
    models: dict[str, PredictionModel], results: dict[str, pd.DataFrame], seasons: Iterable[int]
) -> dict[str, pd.DataFrame]:
    """Predictions of every model for all leagues, with the columns league and promoted."""
    seasons = tuple(seasons)
    tasks = [
        (model, league, matches, seasons)
        for model in models.values()
        for league, matches in results.items()
    ]
    # Half of the processor, so that the computer stays usable.
    workers = min(max((os.cpu_count() or 2) // 2, 1), len(tasks))
    if workers == 1:
        parts = [run_backtest(task) for task in tasks]
    else:
        with ProcessPoolExecutor(workers) as pool:
            parts = list(pool.map(run_backtest, tasks))
    count = len(results)
    return {
        name: pd.concat(parts[number * count : (number + 1) * count], ignore_index=True)
        for number, name in enumerate(models)
    }


def run_backtest(
    task: tuple[PredictionModel, str, pd.DataFrame, tuple[int, ...]],
) -> pd.DataFrame:
    model, league, results, seasons = task
    predictions = backtest(results, model, seasons)
    return predictions.assign(league=league, promoted=has_promoted_team(results, predictions))


def has_promoted_team(results: pd.DataFrame, matches: pd.DataFrame) -> pd.Series:
    """True for matches with a team that was not in the league in the previous season."""
    teams = {
        season: set(group["home_team_id"]) | set(group["away_team_id"])
        for season, group in results.groupby("season")
    }
    promoted = {
        season: teams[season] - teams.get(season - 1, teams[season])
        for season in matches["season"].unique()
    }
    flags = [
        match.home_team_id in promoted[match.season] or match.away_team_id in promoted[match.season]
        for match in matches.itertuples()
    ]
    return pd.Series(flags, index=matches.index, dtype=bool)


def save_evaluation(
    session: Session, model: PredictionModel, predictions: pd.DataFrame, split: DatasetSplit
) -> int:
    """Save the metrics per league, season and market. Return the number of rows.

    Running the same evaluation again replaces its rows instead of adding copies.
    """
    if not set(predictions["season"]) <= set(SPLIT_SEASONS[split]):
        raise ValueError(f"The predictions contain seasons outside the {split} split")
    version = get_model_version(session, model)
    session.execute(
        delete(EvaluationResult).where(
            EvaluationResult.model_version_id == version.id,
            EvaluationResult.dataset_split == split,
        )
    )
    count = 0
    for (league_code, season), matches in predictions.groupby(["league", "season"]):
        season_row = session.scalars(
            select(Season)
            .join(League, Season.league_id == League.id)
            .where(League.code == league_code, Season.label.startswith(f"{season}/"))
        ).one()
        for market, metrics in evaluate(matches).items():
            session.add(
                EvaluationResult(
                    model_version_id=version.id,
                    league_id=season_row.league_id,
                    season_id=season_row.id,
                    dataset_split=split,
                    market=market,
                    period_start=matches["kickoff_at"].min().date(),
                    period_end=matches["kickoff_at"].max().date(),
                    sample_size=len(matches),
                    metrics=metrics,
                    configuration={
                        "method": "expanding window, trained again before every match day",
                        "first_training_season": min(TRAINING_SEASONS),
                        "model": model.configuration,
                    },
                    limitations=LIMITATIONS,
                )
            )
            count += 1
    session.flush()
    return count
