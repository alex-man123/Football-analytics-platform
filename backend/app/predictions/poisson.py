"""Poisson goal model with an attack and a defence strength for each team.

    expected home goals = exp(base + home advantage + attack[home] + defence[away])
    expected away goals = exp(base + attack[away] + defence[home])

Strengths are relative to the league: 0 is an average team. A positive defence value
means that the team concedes more than average.

The strengths are the ones that make the observed scores most likely. A penalty pulls
them towards 0, so a team with few matches stays close to the league average instead of
getting an extreme value. Phase 4 extends this model with the Dixon-Coles correction.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from scipy.optimize import minimize

from app.features.matches import known_matches
from app.predictions.base import (
    ColdStartSettings,
    Fixture,
    InsufficientDataError,
    MatchPrediction,
    TeamHistory,
    check_no_leakage,
)
from app.predictions.markets import goal_markets, outcome_probabilities
from app.predictions.score_matrix import ScoreMatrixSettings, build_score_matrix


class PoissonSettings(BaseModel):
    """Starting values. They are tuned on validation data in Phase 4."""

    model_config = ConfigDict(frozen=True)

    # Older matches are ignored, because teams change.
    training_days: PositiveInt = 730
    # Strength of the pull towards the average. It has about the same effect as this
    # many goals scored exactly at the average rate.
    average_team_weight: float = Field(default=10, gt=0)
    minimum_training_matches: PositiveInt = 100
    cold_start: ColdStartSettings = ColdStartSettings()
    score_matrix: ScoreMatrixSettings = ScoreMatrixSettings()


@dataclass(frozen=True)
class Strengths:
    base: float
    home_advantage: float
    # Team ID -> strength. A missing team is treated as average.
    attack: dict[int, float]
    defence: dict[int, float]

    def expected_goals(self, home_id: int, away_id: int) -> tuple[float, float]:
        attack, defence = self.attack.get, self.defence.get
        home = self.base + self.home_advantage + attack(home_id, 0.0) + defence(away_id, 0.0)
        away = self.base + attack(away_id, 0.0) + defence(home_id, 0.0)
        return float(np.exp(home)), float(np.exp(away))


class PoissonModel:
    name = "poisson"
    version = "1.0.0"

    def __init__(self, settings: PoissonSettings | None = None) -> None:
        self.settings = settings or PoissonSettings()
        self._cutoff: datetime | None = None
        self._strengths: Strengths
        self._history: TeamHistory
        self._training_matches = 0

    @property
    def configuration(self) -> dict[str, Any]:
        return self.settings.model_dump(mode="json")

    def fit(self, results: pd.DataFrame, cutoff: datetime) -> None:
        known = known_matches(results, cutoff)
        oldest = cutoff - timedelta(days=self.settings.training_days)
        training = known[known["available_at"] > oldest]
        if len(training) < self.settings.minimum_training_matches:
            raise InsufficientDataError(
                f"Poisson needs {self.settings.minimum_training_matches} results, "
                f"found {len(training)}"
            )
        self._strengths = estimate_strengths(training, self.settings.average_team_weight)
        self._history = TeamHistory(known, cutoff, self.settings.cold_start)
        self._training_matches = len(training)
        self._cutoff = cutoff

    def predict(self, fixture: Fixture) -> MatchPrediction:
        cutoff = check_no_leakage(fixture, self._cutoff)
        home_goals, away_goals = self._strengths.expected_goals(
            fixture.home_team_id, fixture.away_team_id
        )
        matrix = build_score_matrix(home_goals, away_goals, self.settings.score_matrix)
        relevant_matches, warnings = self._history.describe(fixture)
        return MatchPrediction(
            match_id=fixture.match_id,
            model_name=self.name,
            model_version=self.version,
            data_cutoff_at=cutoff,
            outcome=outcome_probabilities(
                matrix.probabilities, self.settings.score_matrix.probability_sum_tolerance
            ),
            home_expected_goals=home_goals,
            away_expected_goals=away_goals,
            markets=goal_markets(matrix.probabilities),
            confidence="reduced" if warnings else "normal",
            diagnostics={
                "initial_tail_mass": matrix.initial_tail_mass,
                "tail_mass": matrix.tail_mass,
                "max_goals": matrix.max_goals,
                "relevant_matches": relevant_matches,
                "training_matches": self._training_matches,
            },
            warnings=(*warnings, *matrix.warnings),
        )


def estimate_strengths(training: pd.DataFrame, average_team_weight: float) -> Strengths:
    """Find the most likely strengths, given the scores and the pull towards the average."""
    teams = np.unique(training[["home_team_id", "away_team_id"]].to_numpy())
    count = len(teams)
    # Replace team IDs with positions 0, 1, 2... in the list of parameters.
    home = np.searchsorted(teams, training["home_team_id"].to_numpy())
    away = np.searchsorted(teams, training["away_team_id"].to_numpy())
    home_goals = training["home_goals"].to_numpy(dtype=float)
    away_goals = training["away_goals"].to_numpy(dtype=float)
    if home_goals.sum() == 0 or away_goals.sum() == 0:
        raise InsufficientDataError("The training matches need home goals and away goals")

    def loss_and_gradient(parameters: np.ndarray) -> tuple[float, np.ndarray]:
        """How badly the parameters explain the scores, and which way to change them."""
        base, advantage = parameters[:2]
        attack, defence = parameters[2 : 2 + count], parameters[2 + count :]
        log_home = base + advantage + attack[home] + defence[away]
        log_away = base + attack[away] + defence[home]
        expected_home, expected_away = np.exp(log_home), np.exp(log_away)

        # Negative Poisson log-likelihood, without the part that never changes.
        loss = np.sum(expected_home - home_goals * log_home)
        loss += np.sum(expected_away - away_goals * log_away)
        loss += average_team_weight / 2 * (attack @ attack + defence @ defence)

        # Its derivative is simply expected goals minus observed goals.
        home_error, away_error = expected_home - home_goals, expected_away - away_goals
        gradient = np.concatenate(
            [
                [home_error.sum() + away_error.sum(), home_error.sum()],
                np.bincount(home, home_error, count)
                + np.bincount(away, away_error, count)
                + average_team_weight * attack,
                np.bincount(away, home_error, count)
                + np.bincount(home, away_error, count)
                + average_team_weight * defence,
            ]
        )
        return float(loss), gradient

    start = np.zeros(2 + 2 * count)
    start[0] = np.log(away_goals.mean())
    start[1] = np.log(home_goals.mean() / away_goals.mean())
    result = minimize(
        loss_and_gradient,
        start,
        jac=True,
        method="L-BFGS-B",
        options={"ftol": 1e-13, "gtol": 1e-7, "maxiter": 1000},
    )
    # The curve has a single lowest point. There the gradient is zero, so check that
    # instead of the message from the optimiser.
    if not np.isfinite(result.x).all() or np.abs(result.jac).max() > 1e-2:
        raise RuntimeError(f"The Poisson model did not converge: {result.message}")

    names = [int(team) for team in teams]
    return Strengths(
        base=float(result.x[0]),
        home_advantage=float(result.x[1]),
        attack=dict(zip(names, result.x[2 : 2 + count].tolist(), strict=True)),
        defence=dict(zip(names, result.x[2 + count :].tolist(), strict=True)),
    )
