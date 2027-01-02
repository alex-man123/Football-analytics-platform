"""Answers about predictions. The numbers are exactly the saved ones."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.predictions.markets import BothTeamsToScore, ExactScore, OutcomeProbabilities, OverUnder
from app.predictions.service import PredictionInputs
from app.schemas.common import LeagueCode, PageQuery
from app.schemas.matches import FixtureItem, MatchState

ModelName = Literal["dixon-coles", "poisson", "elo"]

# Calculated for each request, because a prediction becomes old without being changed.
# - current: made with everything that is known now.
# - outdated: results are missing or in conflict, so nothing newer can be made yet.
# - superseded: results were added or corrected since. Run "generate" again.
# - closed: the match has started, or will not be played as planned.
PredictionState = Literal["current", "outdated", "superseded", "closed"]
StateReason = Literal[
    "missing_results",
    "conflicting_results",
    "no_recent_import",
    "results_changed",
    "match_started",
    "match_postponed",
    "match_cancelled",
]


class PredictionQuery(PageQuery):
    league: LeagueCode | None = None
    model: ModelName = "dixon-coles"


class ExpectedGoals(BaseModel):
    home: float
    away: float


class PredictionSummary(BaseModel):
    model: str
    version: str
    generated_at: datetime
    # Only results known at this moment were used.
    data_cutoff_at: datetime
    state: PredictionState
    # Every reason that applies, not only the one that decided the state. Empty when current.
    state_reasons: list[StateReason]
    # Normal only for a current prediction about teams with enough recent matches.
    confidence: Literal["normal", "reduced"]
    outcome: OutcomeProbabilities
    # Missing for models that do not estimate goals, such as Elo.
    expected_goals: ExpectedGoals | None
    most_likely_score: ExactScore | None
    # Saved with the prediction, so they describe the moment when it was made. They explain a low
    # confidence, but some of them, such as a limited low-score correction, do not lower it.
    warnings: list[str]


class UpcomingPrediction(BaseModel):
    match: FixtureItem
    prediction: PredictionSummary


class PredictionDetail(PredictionSummary):
    over_under: list[OverUnder] | None
    both_teams_to_score: BothTeamsToScore | None
    # From the most likely score to the least likely.
    exact_scores: list[ExactScore] | None
    # These describe the moment of the prediction. The state and the confidence above
    # describe the present, so after the kick-off only this one can still be normal.
    confidence_when_generated: Literal["normal", "reduced"]
    inputs: PredictionInputs
    diagnostics: dict[str, Any]


class MatchPredictions(BaseModel):
    match: FixtureItem
    status: MatchState
    # The newest prediction of each model, made before the kick-off. For an upcoming match,
    # only from the versions in use. Afterwards from any version, also of a retired model.
    predictions: list[PredictionDetail]
    # Why there are no predictions. The second one can no longer change.
    missing_reason: Literal["not_generated", "not_generated_before_kickoff"] | None
