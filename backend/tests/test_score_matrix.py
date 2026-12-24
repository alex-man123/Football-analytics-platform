import math

import numpy as np
import pytest
from pydantic import ValidationError

from app.predictions.markets import outcome_probabilities
from app.predictions.score_matrix import ScoreMatrixSettings, build_score_matrix


def test_normal_match_needs_no_expansion() -> None:
    matrix = build_score_matrix(1.5, 1.1)

    assert matrix.max_goals == 10
    assert matrix.probabilities.shape == (11, 11)
    assert matrix.tail_mass == matrix.initial_tail_mass < 1e-3
    assert matrix.warnings == []


def test_cells_follow_the_poisson_formula() -> None:
    matrix = build_score_matrix(1.5, 1.1)
    before_normalisation = matrix.probabilities * (1 - matrix.tail_mass)

    # P(k) = goals^k * exp(-goals) / k!
    assert before_normalisation[0, 0] == pytest.approx(math.exp(-2.6))
    two_one = (1.5**2 / 2 * math.exp(-1.5)) * (1.1 * math.exp(-1.1))
    assert before_normalisation[2, 1] == pytest.approx(two_one)


def test_many_goals_make_the_matrix_grow() -> None:
    matrix = build_score_matrix(5.5, 1.0)

    assert 10 < matrix.max_goals < 20
    assert matrix.initial_tail_mass > 1e-3 >= matrix.tail_mass
    assert matrix.warnings == []


def test_matrix_stops_growing_as_soon_as_possible() -> None:
    matrix = build_score_matrix(5.5, 1.0)
    smaller = ScoreMatrixSettings(max_goals_limit=matrix.max_goals - 1)

    assert build_score_matrix(5.5, 1.0, smaller).tail_mass > 1e-3


def test_limit_gives_a_warning_and_keeps_the_real_tail_mass() -> None:
    matrix = build_score_matrix(15.0, 1.0)

    assert matrix.max_goals == 20
    assert matrix.tail_mass > 1e-3
    assert len(matrix.warnings) == 1
    assert "score_matrix_truncated" in matrix.warnings[0]
    # Normalisation repaired the total but did not hide the omitted part.
    assert matrix.probabilities.sum() == pytest.approx(1, abs=1e-12)


@pytest.mark.parametrize("home", [1e-6, 0.05, 1.4, 6.0, 25.0])
@pytest.mark.parametrize("away", [1e-6, 0.05, 1.4, 6.0, 25.0])
def test_probabilities_are_always_valid(home: float, away: float) -> None:
    matrix = build_score_matrix(home, away).probabilities
    outcome = outcome_probabilities(matrix)

    assert np.isfinite(matrix).all()
    assert (matrix >= 0).all() and (matrix <= 1).all()
    assert matrix.sum() == pytest.approx(1, abs=1e-12)
    assert abs(outcome.home + outcome.draw + outcome.away - 1) <= 1e-6


@pytest.mark.parametrize("goals", [0, -1, math.nan, math.inf, 5000])
def test_impossible_expected_goals_are_refused(goals: float) -> None:
    with pytest.raises(ValueError):
        build_score_matrix(goals, 1.0)
    with pytest.raises(ValueError):
        build_score_matrix(1.0, goals)


def test_settings_can_be_changed() -> None:
    settings = ScoreMatrixSettings(initial_max_goals=2, max_goals_limit=4, tail_mass_warning=0.5)

    assert build_score_matrix(1.5, 1.1, settings).max_goals == 2
    with pytest.raises(ValidationError):
        ScoreMatrixSettings(initial_max_goals=10, max_goals_limit=5)


def test_same_input_gives_the_same_matrix() -> None:
    first, second = build_score_matrix(1.7, 0.9), build_score_matrix(1.7, 0.9)

    assert np.array_equal(first.probabilities, second.probabilities)
