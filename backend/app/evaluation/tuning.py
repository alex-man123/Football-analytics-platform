"""Choose model settings without looking at the holdout seasons.

The rules were fixed before the first run:

1. The measure is the 1X2 Log Loss.
2. New settings replace the starting values only if they are better in the earlier seasons
   (2021/22 and 2022/23) AND in the validation season (2023/24). Among these, the best on
   the validation season wins. The first condition protects against luck in one season.
3. Each league gets its own settings only if that is shown to help: settings chosen per
   league on the earlier seasons must beat settings chosen for both leagues together, on
   the validation season, with a 95% interval that does not contain 0.

One decision departs from rule 2: the Elo rating of promoted teams. The rule would keep the
starting strategy because of a difference of 0.0002 in the earlier seasons. Spec section 8.5
asks for the validation season to decide, so "bottom_quarter" was chosen instead. This
happened before the holdout evaluation. See docs/EVALUATION.md.
"""

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import product
from typing import Any

import numpy as np
import pandas as pd

from app.evaluation.backtest import backtest, result_losses
from app.evaluation.metrics import mean_interval
from app.evaluation.splits import EARLIER_SEASONS, HOLDOUT_SEASONS, VALIDATION_SEASONS
from app.features.elo import EloSettings
from app.predictions.base import PredictionModel
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel, EloModelSettings
from app.predictions.poisson import PoissonModel, PoissonSettings

GOAL_MODELS = {"poisson": PoissonModel, "dixon-coles": DixonColesModel}

GOAL_GRID = {
    "training_days": [730, 1095, 1460],
    "half_life_days": [None, 180, 365, 730],
    "average_team_weight": [5, 10, 20, 40],
    "newcomer_strength": ["average", "learned"],
}
ELO_GRID = {
    "k_factor": [10, 15, 20, 30, 40],
    "home_advantage": [40, 60, 80],
    "season_regression": [0, 0.1, 0.25, 0.4],
}
# Compared after ELO_GRID, with the settings chosen there.
PROMOTED_STRATEGIES = [
    {"promoted_strategy": "history"},
    {"promoted_strategy": "average"},
    {"promoted_strategy": "bottom_three"},
    {"promoted_strategy": "bottom_quarter"},
    *({"promoted_strategy": "offset", "promoted_offset": -points} for points in (50, 100, 150)),
]


@dataclass(frozen=True)
class Losses:
    """Log Loss of every candidate (row) for every match (column)."""

    candidates: list[dict[str, Any]]
    values: np.ndarray
    # Columns match_id, league and season, in the same order as the columns of values.
    matches: pd.DataFrame

    def mean(self, seasons: tuple[int, ...], league: str | None = None) -> np.ndarray:
        """Average of each candidate over some seasons, in one league or in all of them."""
        chosen = self.matches["season"].isin(seasons)
        if league is not None:
            chosen &= self.matches["league"] == league
        return self.values[:, chosen.to_numpy()].mean(axis=1)


def combinations(grid: dict[str, list[Any]], start: dict[str, Any]) -> list[dict[str, Any]]:
    """All combinations of a grid. The starting values come first."""
    everything = [dict(zip(grid, values, strict=True)) for values in product(*grid.values())]
    return [start, *(candidate for candidate in everything if candidate != start)]


def starting_values(name: str) -> dict[str, Any]:
    settings, grid = (EloSettings(), ELO_GRID) if name == "elo" else (PoissonSettings(), GOAL_GRID)
    return {key: getattr(settings, key) for key in grid}


def create_candidate(name: str, values: dict[str, Any]) -> PredictionModel:
    if name == "elo":
        return EloModel(EloModelSettings(ratings=EloSettings(**values)))
    return GOAL_MODELS[name](PoissonSettings(**values))


def measure(
    name: str, candidates: list[dict[str, Any]], results: dict[str, pd.DataFrame]
) -> Losses:
    """Backtest all candidates on the earlier and validation seasons, in parallel."""
    for league, matches in results.items():
        if matches["season"].max() >= min(HOLDOUT_SEASONS):
            raise ValueError(f"The results of {league} contain the holdout seasons")
    leagues = list(results)
    tasks = [(name, values, league) for values in candidates for league in leagues]
    # Half of the processor, so that the computer stays usable.
    workers = min(max((os.cpu_count() or 2) // 2, 1), len(tasks))
    if workers == 1:
        keep_results(results)
        rows = [measure_one(task) for task in tasks]
    else:
        with ProcessPoolExecutor(workers, initializer=keep_results, initargs=(results,)) as pool:
            rows = list(pool.map(measure_one, tasks, chunksize=2))
    count = len(leagues)
    first = rows[:count]
    return Losses(
        candidates=candidates,
        values=np.array(
            [
                np.concatenate([losses for _, losses in rows[start : start + count]])
                for start in range(0, len(rows), count)
            ]
        ),
        matches=pd.concat([matches for matches, _ in first], ignore_index=True),
    )


# Each process keeps the results, so that they are sent only once.
_results: dict[str, pd.DataFrame] = {}


def keep_results(results: dict[str, pd.DataFrame]) -> None:
    _results.clear()
    _results.update(results)


def measure_one(task: tuple[str, dict[str, Any], str]) -> tuple[pd.DataFrame, np.ndarray]:
    name, values, league = task
    predictions = backtest(
        _results[league], create_candidate(name, values), (*EARLIER_SEASONS, *VALIDATION_SEASONS)
    )
    return predictions[["match_id", "season"]].assign(league=league), result_losses(predictions)


def choose(earlier: np.ndarray, validation: np.ndarray) -> int:
    """Rule 2. Position 0 holds the starting values."""
    better = np.flatnonzero((earlier < earlier[0]) & (validation < validation[0]))
    return int(better[np.argmin(validation[better])]) if len(better) else 0


def gain_per_league(losses: Losses) -> tuple[float, float, float]:
    """Rule 3: how much separate settings help on the validation season, with an interval.

    Positive means that separate settings are better.
    """
    shared = int(np.argmin(losses.mean(EARLIER_SEASONS)))
    gains = []
    for league in losses.matches["league"].unique():
        own = int(np.argmin(losses.mean(EARLIER_SEASONS, league)))
        columns = (
            (losses.matches["league"] == league)
            & losses.matches["season"].isin(VALIDATION_SEASONS)
        ).to_numpy()
        gains.append(losses.values[shared, columns] - losses.values[own, columns])
    return mean_interval(np.concatenate(gains))
