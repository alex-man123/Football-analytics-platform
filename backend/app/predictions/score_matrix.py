"""Probability of every exact score, with numerical safety checks (spec section 9)."""

import math
from dataclasses import dataclass
from typing import Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.stats import poisson

from app.predictions.low_scores import correct_low_scores


class ScoreMatrixSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    initial_max_goals: int = Field(default=10, ge=1)
    max_goals_limit: int = Field(default=20, ge=1)
    tail_mass_warning: float = Field(default=1e-3, gt=0, lt=1)
    probability_sum_tolerance: float = Field(default=1e-6, gt=0, lt=1)

    @model_validator(mode="after")
    def limit_is_not_below_start(self) -> Self:
        if self.max_goals_limit < self.initial_max_goals:
            raise ValueError("max_goals_limit must not be below initial_max_goals")
        return self


@dataclass(frozen=True)
class ScoreMatrix:
    # Row = home goals, column = away goals. The total is 1.
    probabilities: np.ndarray
    max_goals: int
    # Probability of scores outside the matrix, measured before normalisation:
    # first with the initial size, then with the final size.
    initial_tail_mass: float
    tail_mass: float
    warnings: list[str]


def build_score_matrix(
    home_expected_goals: float,
    away_expected_goals: float,
    settings: ScoreMatrixSettings | None = None,
    rho: float = 0.0,
) -> ScoreMatrix:
    """Combine two Poisson distributions into a matrix of exact scores.

    rho is the Dixon-Coles correction for low scores. 0 means no correction.
    """
    settings = settings or ScoreMatrixSettings()
    for goals in (home_expected_goals, away_expected_goals):
        if not math.isfinite(goals) or goals <= 0:
            raise ValueError(f"Expected goals must be a positive number, not {goals}")

    # Steps 1-2: build the truncated matrix and measure what it leaves out.
    max_goals = settings.initial_max_goals
    matrix = truncated_matrix(home_expected_goals, away_expected_goals, max_goals, rho)
    tail_mass = initial_tail_mass = omitted_mass(matrix)

    # Steps 3-4: grow the matrix until little is left out, or until the limit.
    while tail_mass > settings.tail_mass_warning and max_goals < settings.max_goals_limit:
        max_goals += 1
        matrix = truncated_matrix(home_expected_goals, away_expected_goals, max_goals, rho)
        tail_mass = omitted_mass(matrix)

    # Steps 5-6: keep the final tail mass, because normalisation would hide it.
    warnings = []
    if tail_mass > settings.tail_mass_warning:
        warnings.append(
            f"score_matrix_truncated: {tail_mass:.2%} of the probability is on scores "
            f"above {max_goals} goals"
        )

    # Step 7: normalise.
    total = matrix.sum()
    if total <= 0:
        raise ValueError("Expected goals are too high for the score matrix")
    return ScoreMatrix(
        probabilities=matrix / total,
        max_goals=max_goals,
        initial_tail_mass=initial_tail_mass,
        tail_mass=tail_mass,
        warnings=warnings,
    )


def truncated_matrix(
    home_goals: float, away_goals: float, max_goals: int, rho: float = 0.0
) -> np.ndarray:
    goals = np.arange(max_goals + 1)
    # For independent events, the probability of both is the product.
    matrix = np.outer(poisson.pmf(goals, home_goals), poisson.pmf(goals, away_goals))
    return correct_low_scores(matrix, home_goals, away_goals, rho) if rho else matrix


def omitted_mass(matrix: np.ndarray) -> float:
    # Rounding can make the total slightly larger than 1.
    return max(0.0, 1.0 - float(matrix.sum()))
