import math

import numpy as np
import pytest
from pydantic import ValidationError

from app.predictions.markets import (
    OutcomeProbabilities,
    check_probabilities,
    goal_markets,
    outcome_probabilities,
)
from app.predictions.score_matrix import build_score_matrix

# Rows are home goals, columns are away goals.
SMALL = np.array(
    [
        [0.10, 0.05, 0.05],
        [0.20, 0.15, 0.05],
        [0.10, 0.20, 0.10],
    ]
)


def test_outcome_from_a_small_matrix() -> None:
    outcome = outcome_probabilities(SMALL)

    assert outcome.home == pytest.approx(0.50)  # 1-0, 2-0, 2-1
    assert outcome.draw == pytest.approx(0.35)  # 0-0, 1-1, 2-2
    assert outcome.away == pytest.approx(0.15)  # 0-1, 0-2, 1-2


def test_goal_markets_from_a_small_matrix() -> None:
    markets = goal_markets(SMALL)

    over = {item.line: item.over for item in markets.over_under}
    assert over == pytest.approx({0.5: 0.90, 1.5: 0.65, 2.5: 0.35, 3.5: 0.10})
    assert all(item.over + item.under == pytest.approx(1) for item in markets.over_under)
    assert markets.both_teams_to_score.yes == pytest.approx(0.50)
    assert markets.both_teams_to_score.no == pytest.approx(0.50)


def test_goalless_draw_is_in_the_right_place() -> None:
    markets = goal_markets(SMALL)
    goalless = next(item for item in markets.exact_scores if (item.home, item.away) == (0, 0))

    assert goalless.probability == pytest.approx(0.10)
    assert markets.over_under[0].under == pytest.approx(goalless.probability)
    assert goalless.probability <= outcome_probabilities(SMALL).draw
    assert goalless.probability <= markets.both_teams_to_score.no


def test_exact_scores_are_ordered_and_complete() -> None:
    scores = goal_markets(build_score_matrix(1.6, 1.2).probabilities).exact_scores
    probabilities = [item.probability for item in scores]

    assert probabilities == sorted(probabilities, reverse=True)
    assert len({(item.home, item.away) for item in scores}) == 121
    assert sum(probabilities) == pytest.approx(1)
    assert (scores[0].home, scores[0].away) == (1, 1)


def test_markets_agree_with_known_formulas() -> None:
    """Total goals of two Poisson teams are also Poisson, so these have exact answers."""
    home, away = 1.6, 1.2
    markets = goal_markets(build_score_matrix(home, away).probabilities)

    total = home + away
    under = math.exp(-total) * (1 + total + total**2 / 2)
    both = (1 - math.exp(-home)) * (1 - math.exp(-away))
    line = next(item for item in markets.over_under if item.line == 2.5)
    assert line.under == pytest.approx(under, abs=1e-5)
    assert markets.both_teams_to_score.yes == pytest.approx(both, abs=1e-5)


def test_equal_teams_have_equal_chances() -> None:
    outcome = outcome_probabilities(build_score_matrix(1.3, 1.3).probabilities)

    assert outcome.home == pytest.approx(outcome.away)


@pytest.mark.parametrize(
    "values", [(0.5, 0.3, 0.3), (1.2, -0.1, -0.1), (math.nan, 0.5, 0.5), (math.inf, 0, 0)]
)
def test_invalid_probabilities_are_refused(values: tuple[float, float, float]) -> None:
    with pytest.raises(ValueError):
        check_probabilities(*values)
    with pytest.raises(ValidationError):
        OutcomeProbabilities(home=values[0], draw=values[1], away=values[2])


def test_probabilities_cannot_be_changed_afterwards() -> None:
    outcome = OutcomeProbabilities(home=0.5, draw=0.3, away=0.2)

    with pytest.raises(ValidationError):
        outcome.home = 0.9
