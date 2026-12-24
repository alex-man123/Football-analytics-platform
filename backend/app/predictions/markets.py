"""Probabilities of each market, all calculated from the same score matrix."""

from typing import Self

import numpy as np
from pydantic import BaseModel, ConfigDict, model_validator

GOAL_LINES = (0.5, 1.5, 2.5, 3.5)

# The default of spec section 9.1. The database has the same limit.
SUM_TOLERANCE = 1e-6


class Frozen(BaseModel):
    # Predictions cannot be changed after they are calculated.
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)


def check_probabilities(*values: float, tolerance: float = SUM_TOLERANCE) -> None:
    """Fail unless the values are a complete set of probabilities."""
    # NaN fails this comparison too, because every comparison with NaN is false.
    if not all(0 <= value <= 1 for value in values):
        raise ValueError(f"Probabilities must be between 0 and 1: {values}")
    if abs(sum(values) - 1) > tolerance:
        raise ValueError(f"Probabilities must add up to 1, not {sum(values)}")


class OutcomeProbabilities(Frozen):
    """The 1X2 market."""

    home: float
    draw: float
    away: float

    @model_validator(mode="after")
    def is_complete(self) -> Self:
        check_probabilities(self.home, self.draw, self.away)
        return self


class OverUnder(Frozen):
    line: float
    over: float
    under: float

    @model_validator(mode="after")
    def is_complete(self) -> Self:
        check_probabilities(self.over, self.under)
        return self


class BothTeamsToScore(Frozen):
    yes: float
    no: float

    @model_validator(mode="after")
    def is_complete(self) -> Self:
        check_probabilities(self.yes, self.no)
        return self


class ExactScore(Frozen):
    home: int
    away: int
    probability: float


class GoalMarkets(Frozen):
    over_under: tuple[OverUnder, ...]
    both_teams_to_score: BothTeamsToScore
    # From the most likely score to the least likely.
    exact_scores: tuple[ExactScore, ...]


def outcome_probabilities(
    matrix: np.ndarray, tolerance: float = SUM_TOLERANCE
) -> OutcomeProbabilities:
    """Below the diagonal the home team wins, on it is a draw, above it the away team wins."""
    home = float(np.tril(matrix, -1).sum())
    draw = float(np.trace(matrix))
    away = float(np.triu(matrix, 1).sum())
    check_probabilities(home, draw, away, tolerance=tolerance)
    return OutcomeProbabilities(home=home, draw=draw, away=away)


def goal_markets(matrix: np.ndarray) -> GoalMarkets:
    home_goals, away_goals = np.indices(matrix.shape)
    total_goals = home_goals + away_goals
    over_under = tuple(
        OverUnder(
            line=line,
            over=float(matrix[total_goals > line].sum()),
            under=float(matrix[total_goals < line].sum()),
        )
        for line in GOAL_LINES
    )

    # The first row and column hold the scores where a team has no goals, 0-0 included.
    no_goal = float(matrix[0, :].sum() + matrix[1:, 0].sum())
    both_teams_to_score = BothTeamsToScore(yes=float(matrix[1:, 1:].sum()), no=no_goal)

    # A stable sort gives equal probabilities the same order every time.
    order = np.argsort(-matrix, axis=None, kind="stable")
    exact_scores = tuple(
        ExactScore(home=int(home), away=int(away), probability=float(matrix[home, away]))
        for home, away in zip(*np.unravel_index(order, matrix.shape), strict=True)
    )
    return GoalMarkets(
        over_under=over_under, both_teams_to_score=both_teams_to_score, exact_scores=exact_scores
    )
