"""Compare models on the same matches, and save the results."""

import math
import os
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.evaluation.backtest import backtest, evaluate, market_losses
from app.evaluation.metrics import compare_losses
from app.evaluation.splits import (
    EARLIER_SEASONS,
    HOLDOUT_SEASONS,
    SPLIT_SEASONS,
    TRAINING_SEASONS,
    VALIDATION_SEASONS,
)
from app.models import DatasetSplit, EvaluationResult, League, Season
from app.predictions.base import PredictionModel
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel
from app.predictions.poisson import PoissonModel
from app.predictions.reference import ReferenceModel
from app.predictions.service import create_models, get_model_version

METHOD = "expanding window, trained again before every match day"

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
    models: dict[str, PredictionModel],
    results: dict[str, pd.DataFrame],
    seasons: Iterable[int],
    workers: int | None = None,
) -> dict[str, pd.DataFrame]:
    """Predictions of every model for all leagues, with the columns league and promoted."""
    seasons = tuple(seasons)
    tasks = [
        (model, league, matches, seasons)
        for model in models.values()
        for league, matches in results.items()
    ]
    if workers is None:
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
    """Save the metrics per league, season and market. Return the number of new rows."""
    check_split(predictions, split)
    parts = []
    for (league_code, season), matches in predictions.groupby(["league", "season"]):
        season_row = session.scalars(
            select(Season)
            .join(League, Season.league_id == League.id)
            .where(League.code == league_code, Season.label.startswith(f"{season}/"))
        ).one()
        parts.append((season_row, matches, evaluate(matches)))
    return add_results(session, model, split, parts)


def save_comparisons(
    session: Session,
    models: dict[str, PredictionModel],
    predictions: dict[str, pd.DataFrame],
    split: DatasetSplit,
) -> int:
    """Save the metrics of all matches of a split together. Return the number of new rows."""
    for rows in predictions.values():
        check_split(rows, split)
    return sum(
        add_results(session, models[name], split, [(None, predictions[name], metrics)])
        for name, metrics in compare_models(models, predictions).items()
    )


def compare_models(
    models: dict[str, PredictionModel], predictions: dict[str, pd.DataFrame]
) -> dict[str, dict[str, dict[str, object]]]:
    """Metrics over all matches of each model and market, with a verdict on each market.

    Every model is compared with the reference. The models in use are also compared with
    each other.
    """
    losses = {name: market_losses(rows) for name, rows in predictions.items()}
    in_use = [label(model) for model in create_models()]
    compared = {}
    for name, model in models.items():
        others = [
            other
            for other in models
            if other != name
            and (models[other].name == ReferenceModel.name or {name, other} <= set(in_use))
            and model.name != ReferenceModel.name
        ]
        metrics = evaluate(predictions[name])
        for market in metrics:
            metrics[market]["comparisons"] = [
                {"model": models[other].name, "version": models[other].version}
                | compare_losses(losses[name][market], losses[other][market])
                for other in others
                if market in losses[other]
            ]
        compared[name] = metrics
    return compared


def check_split(predictions: pd.DataFrame, split: DatasetSplit) -> None:
    if not set(predictions["season"]) <= set(SPLIT_SEASONS[split]):
        raise ValueError(f"The predictions contain seasons outside the {split} split")


def add_results(
    session: Session,
    model: PredictionModel,
    split: DatasetSplit,
    parts: list[tuple[Season | None, pd.DataFrame, dict[str, dict[str, object]]]],
) -> int:
    """Add the results that are not saved yet. Saved ones are never changed or deleted.

    When a saved result differs from the new one, something else has changed: the data or
    the calculation. That is an error for a person to look at, and nothing is saved.
    """
    version = get_model_version(session, model)
    if version.training_info is None:
        version.training_info = describe_training(model)
    saved = {
        (row.season_id, row.market): row
        for row in session.scalars(
            select(EvaluationResult).where(
                EvaluationResult.model_version_id == version.id,
                EvaluationResult.dataset_split == split,
            )
        )
    }
    count = 0
    for season, matches, markets in parts:
        season_id = season.id if season else None
        for market, metrics in markets.items():
            old = saved.get((season_id, market))
            if old is not None:
                if old.sample_size != len(matches) or not is_same(old.metrics, metrics):
                    raise ValueError(
                        f"{label(model)}, {split}, {season.label if season else 'all matches'}, "
                        f"{market}: the saved result differs from the new one"
                    )
                continue
            session.add(
                EvaluationResult(
                    model_version_id=version.id,
                    league_id=season.league_id if season else None,
                    season_id=season_id,
                    dataset_split=split,
                    market=market,
                    period_start=matches["kickoff_at"].min().date(),
                    period_end=matches["kickoff_at"].max().date(),
                    sample_size=len(matches),
                    metrics=metrics,
                    configuration={
                        "method": METHOD,
                        "first_training_season": min(TRAINING_SEASONS),
                        "model": model.configuration,
                    },
                    limitations=LIMITATIONS,
                )
            )
            count += 1
    session.flush()
    return count


def is_same(old: object, new: object) -> bool:
    """Equal, apart from the last digits, which can depend on the computer."""
    if isinstance(old, dict) and isinstance(new, dict):
        return old.keys() == new.keys() and all(is_same(old[key], new[key]) for key in old)
    if isinstance(old, list) and isinstance(new, list):
        return len(old) == len(new) and all(map(is_same, old, new))
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        return math.isclose(old, new, rel_tol=1e-6, abs_tol=1e-9)
    return old == new


def describe_training(model: PredictionModel) -> dict[str, object]:
    """How a model learns, and which seasons influenced its settings."""
    tuned = label(model) in [label(current) for current in create_models()]
    return {
        "method": METHOD,
        "data": "verified league results",
        "first_season": min(TRAINING_SEASONS),
        "settings": "tuned, then frozen" if tuned else "starting values, not tuned",
        "settings_chosen_on_seasons": [*EARLIER_SEASONS, *VALIDATION_SEASONS] if tuned else [],
        "holdout_seasons": list(HOLDOUT_SEASONS),
        "holdout_used_for_settings": False,
    }
