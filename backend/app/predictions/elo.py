"""1X2 probabilities from Elo ratings.

Elo gives an expected score E, where a draw counts as half a win. It says nothing about
how often draws happen, so the model adds one assumption:

    P(draw) = 4 * d * E * (1 - E)

Here d is the draw rate between equal teams, and draws become rarer as one team gets
stronger. The rest is shared so that P(home) + P(draw) / 2 is still exactly E.

Elo does not estimate goals, so there are no Over/Under, BTTS or exact score markets.
"""

from datetime import datetime
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app.features.elo import EloRatings, EloSettings, replay
from app.features.matches import known_matches
from app.predictions.base import (
    ColdStartSettings,
    Fixture,
    InsufficientDataError,
    MatchPrediction,
    TeamHistory,
    check_no_leakage,
)
from app.predictions.markets import OutcomeProbabilities


class EloModelSettings(BaseModel):
    """The defaults are the starting values of version 1.0.0. See tuned.py for the tuned ones."""

    model_config = ConfigDict(frozen=True)

    ratings: EloSettings = EloSettings()
    cold_start: ColdStartSettings = ColdStartSettings()
    # The draw rate starts here and moves towards the observed one. The second number
    # says how many matches the starting value is worth.
    initial_draw_rate: float = Field(default=0.25, gt=0, le=0.5)
    initial_draw_weight: float = Field(default=100, gt=0)
    minimum_training_matches: PositiveInt = 100


class EloModel:
    name = "elo"

    def __init__(self, settings: EloModelSettings | None = None, version: str = "1.0.0") -> None:
        self.settings = settings or EloModelSettings()
        self.version = version
        self._cutoff: datetime | None = None
        self._ratings: EloRatings
        self._draw_rate: float
        self._history: TeamHistory
        self._training_matches = 0

    @property
    def configuration(self) -> dict[str, Any]:
        return self.settings.model_dump(mode="json")

    def fit(self, results: pd.DataFrame, cutoff: datetime) -> None:
        known = known_matches(results, cutoff)
        if len(known) < self.settings.minimum_training_matches:
            raise InsufficientDataError(
                f"Elo needs {self.settings.minimum_training_matches} results, found {len(known)}"
            )
        self._ratings, before = replay(known, self.settings.ratings)
        self._draw_rate = estimate_draw_rate(
            draws=int((known["home_goals"] == known["away_goals"]).sum()),
            balance=float(
                (4 * before["expected_home_score"] * (1 - before["expected_home_score"])).sum()
            ),
            settings=self.settings,
        )
        self._history = TeamHistory(known, cutoff, self.settings.cold_start)
        self._training_matches = len(known)
        self._cutoff = cutoff

    def predict(self, fixture: Fixture) -> MatchPrediction:
        cutoff = check_no_leakage(fixture, self._cutoff)
        home_id, away_id, season = fixture.home_team_id, fixture.away_team_id, fixture.season
        expected = self._ratings.expected_home_score(home_id, away_id, season)
        relevant_matches, warnings = self._history.describe(fixture)
        return MatchPrediction(
            match_id=fixture.match_id,
            model_name=self.name,
            model_version=self.version,
            data_cutoff_at=cutoff,
            outcome=elo_outcome(expected, self._draw_rate),
            confidence="reduced" if warnings else "normal",
            diagnostics={
                "home_elo": self._ratings.rating(home_id, season),
                "away_elo": self._ratings.rating(away_id, season),
                "expected_home_score": expected,
                "draw_rate": self._draw_rate,
                "relevant_matches": relevant_matches,
                "training_matches": self._training_matches,
            },
            warnings=tuple(warnings),
        )


def estimate_draw_rate(draws: int, balance: float, settings: EloModelSettings) -> float:
    """Choose d so that the expected number of draws equals the observed number.

    balance is the sum of 4 * E * (1 - E) over the same matches.
    """
    weight = settings.initial_draw_weight
    rate = (draws + weight * settings.initial_draw_rate) / (balance + weight)
    # Above 0.5, the formula could give a negative chance to the weaker team.
    return min(rate, 0.5)


def elo_outcome(expected_home_score: float, draw_rate: float) -> OutcomeProbabilities:
    draw = 4 * draw_rate * expected_home_score * (1 - expected_home_score)
    return OutcomeProbabilities(
        home=expected_home_score - draw / 2,
        draw=draw,
        away=1 - expected_home_score - draw / 2,
    )
