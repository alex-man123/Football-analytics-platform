"""What all prediction models have in common."""

from datetime import datetime, timedelta
from typing import Any, Literal, Protocol

import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, PositiveInt

from app.predictions.markets import Frozen, GoalMarkets, OutcomeProbabilities


class InsufficientDataError(Exception):
    """There are too few known results to train a model."""


class LeakageError(Exception):
    """The model knows results from after the kick-off that it should predict."""


class Fixture(Frozen):
    """A match to predict. It has no score, so a model cannot see one."""

    match_id: int
    season: int
    kickoff_at: AwareDatetime
    home_team_id: int
    away_team_id: int


class MatchPrediction(Frozen):
    match_id: int
    model_name: str
    model_version: str
    # Only results known at this moment were used.
    data_cutoff_at: AwareDatetime
    outcome: OutcomeProbabilities
    # Empty for models that do not estimate goals, such as Elo.
    home_expected_goals: float | None = None
    away_expected_goals: float | None = None
    markets: GoalMarkets | None = None
    # "reduced" when a team has little recent history.
    confidence: Literal["normal", "reduced"]
    diagnostics: dict[str, Any]
    warnings: tuple[str, ...]


class PredictionModel(Protocol):
    """Every model learns from the known results, then predicts later matches."""

    name: str
    version: str

    @property
    def configuration(self) -> dict[str, Any]: ...

    def fit(self, results: pd.DataFrame, cutoff: datetime) -> None: ...

    def predict(self, fixture: Fixture) -> MatchPrediction: ...


class ColdStartSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    minimum_matches: PositiveInt = 8
    relevant_days: PositiveInt = 365


class TeamHistory:
    """Counts the recent matches of each team, to show how much a prediction rests on."""

    def __init__(self, known: pd.DataFrame, cutoff: datetime, settings: ColdStartSettings) -> None:
        recent = known[known["available_at"] > cutoff - timedelta(days=settings.relevant_days)]
        teams = pd.concat([recent["home_team_id"], recent["away_team_id"]])
        self.counts: dict[int, int] = teams.value_counts().to_dict()
        self.settings = settings

    def describe(self, fixture: Fixture) -> tuple[dict[str, int], list[str]]:
        """Relevant matches of both teams, and a warning for each cold start."""
        counts = {
            "home": int(self.counts.get(fixture.home_team_id, 0)),
            "away": int(self.counts.get(fixture.away_team_id, 0)),
        }
        warnings = [
            f"cold_start: the {side} team has {count} league matches in the last "
            f"{self.settings.relevant_days} days, fewer than {self.settings.minimum_matches}"
            for side, count in counts.items()
            if count < self.settings.minimum_matches
        ]
        return counts, warnings


def check_no_leakage(fixture: Fixture, cutoff: datetime | None) -> datetime:
    """Return the cutoff of a trained model, if it may predict this match."""
    if cutoff is None:
        raise RuntimeError("Call fit before predict")
    if fixture.kickoff_at < cutoff:
        raise LeakageError(
            f"The model was trained with results known at {cutoff.isoformat()}, after the "
            f"kick-off of match {fixture.match_id}"
        )
    return cutoff
