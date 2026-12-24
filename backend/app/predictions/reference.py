"""The reference model: what anyone could predict without knowing the teams.

Every match gets the same probabilities, namely how often each score happened in the past.
A model that is not clearly better than this has learned nothing about the teams.

All markets come from one score matrix, as in the other goal models.
"""

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, PositiveInt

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


class ReferenceSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Rare scores that never happened still need a probability above 0. So the observed
    # frequencies are mixed with a Poisson distribution, worth this many matches.
    smoothing_matches: float = Field(default=100, gt=0)
    minimum_training_matches: PositiveInt = 100
    cold_start: ColdStartSettings = ColdStartSettings()
    score_matrix: ScoreMatrixSettings = ScoreMatrixSettings()


class ReferenceModel:
    name = "reference"

    def __init__(self, settings: ReferenceSettings | None = None, version: str = "1.0.0") -> None:
        self.settings = settings or ReferenceSettings()
        self.version = version
        self._cutoff: datetime | None = None
        self._matrix: np.ndarray
        self._expected_goals: tuple[float, float]
        self._history: TeamHistory
        self._training_matches = 0

    @property
    def configuration(self) -> dict[str, Any]:
        return self.settings.model_dump(mode="json")

    def fit(self, results: pd.DataFrame, cutoff: datetime) -> None:
        known = known_matches(results, cutoff)
        if len(known) < self.settings.minimum_training_matches:
            raise InsufficientDataError(
                f"The reference needs {self.settings.minimum_training_matches} results, "
                f"found {len(known)}"
            )
        home_goals = known["home_goals"].to_numpy(dtype=int)
        away_goals = known["away_goals"].to_numpy(dtype=int)
        self._expected_goals = float(home_goals.mean()), float(away_goals.mean())
        smooth = build_score_matrix(*self._expected_goals, self.settings.score_matrix)
        counts = np.zeros_like(smooth.probabilities)
        # A score outside the matrix counts as the highest score in it.
        highest = smooth.max_goals
        np.add.at(counts, (home_goals.clip(max=highest), away_goals.clip(max=highest)), 1)
        weight = self.settings.smoothing_matches
        self._matrix = (counts + weight * smooth.probabilities) / (len(known) + weight)
        self._history = TeamHistory(known, cutoff, self.settings.cold_start)
        self._training_matches = len(known)
        self._cutoff = cutoff

    def predict(self, fixture: Fixture) -> MatchPrediction:
        cutoff = check_no_leakage(fixture, self._cutoff)
        relevant_matches, warnings = self._history.describe(fixture)
        return MatchPrediction(
            match_id=fixture.match_id,
            model_name=self.name,
            model_version=self.version,
            data_cutoff_at=cutoff,
            outcome=outcome_probabilities(
                self._matrix, self.settings.score_matrix.probability_sum_tolerance
            ),
            home_expected_goals=self._expected_goals[0],
            away_expected_goals=self._expected_goals[1],
            markets=goal_markets(self._matrix),
            confidence="reduced" if warnings else "normal",
            diagnostics={
                "relevant_matches": relevant_matches,
                "training_matches": self._training_matches,
            },
            warnings=tuple(warnings),
        )
