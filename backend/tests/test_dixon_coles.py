"""The correction for low scores: its formula, its safety and its training."""

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import check_grad
from scipy.stats import poisson

from app.predictions.dixon_coles import DixonColesModel
from app.predictions.low_scores import (
    LowScoreLikelihood,
    correct_low_scores,
    rho_range,
)
from app.predictions.markets import goal_markets, outcome_probabilities
from app.predictions.poisson import PoissonModel, estimate_strengths
from app.predictions.score_matrix import ScoreMatrixSettings, build_score_matrix, truncated_matrix
from app.predictions.service import make_fixtures
from tests.league import make_league


def test_factors_match_a_calculation_by_hand() -> None:
    corrected = correct_low_scores(np.ones((4, 4)), 1.5, 1.2, rho=-0.1)

    assert corrected[0, 0] == pytest.approx(1.18)  # 1 + 1.5 * 1.2 * 0.1
    assert corrected[0, 1] == pytest.approx(0.85)  # 1 - 1.5 * 0.1
    assert corrected[1, 0] == pytest.approx(0.88)  # 1 - 1.2 * 0.1
    assert corrected[1, 1] == pytest.approx(1.10)  # 1 + 0.1
    corrected[:2, :2] = 1
    assert (corrected == 1).all()


@pytest.mark.parametrize("rho", [-0.2, -0.05, 0.1])
@pytest.mark.parametrize(("home", "away"), [(1.5, 1.2), (0.3, 0.2), (3.0, 0.4)])
def test_total_and_goals_of_each_team_do_not_change(home: float, away: float, rho: float) -> None:
    plain = truncated_matrix(home, away, 20)
    corrected = truncated_matrix(home, away, 20, rho)

    assert corrected.sum() == pytest.approx(plain.sum(), abs=1e-14)
    np.testing.assert_allclose(corrected.sum(axis=1), plain.sum(axis=1), atol=1e-14)
    np.testing.assert_allclose(corrected.sum(axis=0), plain.sum(axis=0), atol=1e-14)


def test_zero_rho_is_the_poisson_model() -> None:
    np.testing.assert_array_equal(
        build_score_matrix(1.4, 1.1, rho=0).probabilities, build_score_matrix(1.4, 1.1).probabilities
    )


def test_negative_rho_makes_low_draws_more_likely() -> None:
    plain = build_score_matrix(1.4, 1.1).probabilities
    corrected = build_score_matrix(1.4, 1.1, rho=-0.1).probabilities

    assert corrected[0, 0] > plain[0, 0]
    assert corrected[1, 1] > plain[1, 1]
    assert corrected[1, 0] < plain[1, 0]
    assert corrected[0, 1] < plain[0, 1]
    assert outcome_probabilities(corrected).draw > outcome_probabilities(plain).draw


def test_correction_keeps_the_tail_mass_and_the_expansion() -> None:
    settings = ScoreMatrixSettings()
    plain = build_score_matrix(5.0, 0.2, settings)
    corrected = build_score_matrix(5.0, 0.2, settings, rho=-0.1)

    assert plain.max_goals > settings.initial_max_goals
    assert corrected.max_goals == plain.max_goals
    assert corrected.tail_mass == pytest.approx(plain.tail_mass, abs=1e-12)
    assert corrected.initial_tail_mass == pytest.approx(plain.initial_tail_mass, abs=1e-12)


@pytest.mark.parametrize(("home", "away"), [(1.5, 1.2), (6.0, 0.05), (4.0, 3.5), (0.01, 0.01)])
def test_all_markets_stay_valid_at_the_limits_of_rho(home: float, away: float) -> None:
    for rho in rho_range(home, away):
        matrix = build_score_matrix(home, away, rho=rho).probabilities
        outcome = outcome_probabilities(matrix)
        markets = goal_markets(matrix)

        assert np.isfinite(matrix).all()
        assert matrix.min() >= -1e-17
        assert matrix.sum() == pytest.approx(1, abs=1e-12)
        assert outcome.home + outcome.draw + outcome.away == pytest.approx(1, abs=1e-9)
        for line in markets.over_under:
            assert line.over + line.under == pytest.approx(1, abs=1e-9)
        both = markets.both_teams_to_score
        assert both.yes + both.no == pytest.approx(1, abs=1e-9)


@pytest.mark.parametrize("rho", [-0.9, 0.6])
def test_rho_that_gives_negative_probabilities_is_refused(rho: float) -> None:
    with pytest.raises(ValueError, match="rho"):
        build_score_matrix(1.5, 1.4, rho=rho)


def test_likelihood_uses_the_same_factors_as_the_matrix() -> None:
    home_goals, away_goals = (grid.ravel() for grid in np.indices((3, 3)))
    likelihood = LowScoreLikelihood(home_goals, away_goals)

    factors = likelihood.factors(np.full(9, 1.5), np.full(9, 1.2), -0.1)

    np.testing.assert_allclose(
        factors.reshape(3, 3), correct_low_scores(np.ones((3, 3)), 1.5, 1.2, -0.1)
    )


def test_likelihood_derivatives_match_a_numerical_check() -> None:
    home_goals, away_goals = np.array([0, 0, 1, 1, 2]), np.array([0, 1, 0, 1, 1])
    likelihood = LowScoreLikelihood(home_goals, away_goals)

    def loss(parameters: np.ndarray) -> float:
        return likelihood.loss_and_gradients(
            np.exp(parameters[:5]), np.exp(parameters[5:10]), parameters[10]
        )[0].sum()

    def gradient(parameters: np.ndarray) -> np.ndarray:
        _, by_home, by_away, by_rho = likelihood.loss_and_gradients(
            np.exp(parameters[:5]), np.exp(parameters[5:10]), parameters[10]
        )
        return np.concatenate([by_home, by_away, [by_rho.sum()]])

    point = np.array([0.3, 0.1, 0.4, -0.2, 0.5, 0.1, -0.3, 0.2, 0.0, 0.1, -0.12])
    assert check_grad(loss, gradient, point) < 1e-5


def simulate(rho: float, matches: int = 40_000) -> pd.DataFrame:
    """Scores drawn from a known Dixon-Coles distribution, for teams of equal strength."""
    random = np.random.default_rng(7)
    matrix = build_score_matrix(1.5, 1.2, rho=rho).probabilities
    scores = random.choice(matrix.size, size=matches, p=matrix.ravel())
    home_goals, away_goals = np.unravel_index(scores, matrix.shape)
    teams = np.array([random.permutation(6)[:2] + 1 for _ in range(matches)])
    return pd.DataFrame(
        {
            "home_team_id": teams[:, 0],
            "away_team_id": teams[:, 1],
            "home_goals": home_goals,
            "away_goals": away_goals,
        }
    )


@pytest.mark.parametrize("rho", [-0.12, 0.0, 0.08])
def test_training_finds_the_rho_that_created_the_scores(rho: float) -> None:
    strengths = estimate_strengths(simulate(rho), average_team_weight=10, with_low_scores=True)

    assert strengths.rho == pytest.approx(rho, abs=0.02)
    assert strengths.expected_goals(1, 2)[0] == pytest.approx(1.5, abs=0.08)


def test_more_goalless_draws_lower_rho() -> None:
    matches = simulate(0.0, matches=3000)
    goalless = matches[(matches["home_goals"] == 0) & (matches["away_goals"] == 0)]

    normal = estimate_strengths(matches, 10, with_low_scores=True).rho
    more = estimate_strengths(pd.concat([matches, goalless]), 10, with_low_scores=True).rho

    assert more < normal - 0.03


def test_joint_training_explains_the_scores_better_than_poisson() -> None:
    """The strengths and rho are one optimum, so each score gets at least as much."""
    matches = simulate(-0.12, matches=5000)

    def loss(strengths) -> float:
        total = 0.0
        for match in matches.itertuples():
            home, away = strengths.expected_goals(match.home_team_id, match.away_team_id)
            matrix = truncated_matrix(home, away, 10, strengths.rho)
            total -= np.log(matrix[match.home_goals, match.away_goals])
        return total

    plain = estimate_strengths(matches, 1e-6)
    corrected = estimate_strengths(matches, 1e-6, with_low_scores=True)

    assert loss(corrected) < loss(plain) - 5


def test_model_reports_rho_and_keeps_expected_goals() -> None:
    results = make_league()
    (fixture,) = make_fixtures(results.iloc[[150]])
    model = DixonColesModel()
    model.fit(results, fixture.kickoff_at)

    prediction = model.predict(fixture)

    assert prediction.model_name == "dixon-coles"
    assert -0.25 <= prediction.diagnostics["rho"] <= 0.25
    scores = {(item.home, item.away): item.probability for item in prediction.markets.exact_scores}
    expected = poisson.pmf(0, prediction.home_expected_goals) * poisson.pmf(
        0, prediction.away_expected_goals
    )
    factor = 1 - prediction.home_expected_goals * prediction.away_expected_goals * (
        prediction.diagnostics["rho"]
    )
    assert scores[0, 0] == pytest.approx(expected * factor, rel=1e-4)


def test_extreme_match_limits_rho_instead_of_failing() -> None:
    results = make_league()
    (fixture,) = make_fixtures(results.iloc[[150]])
    model = DixonColesModel()
    model.fit(results, fixture.kickoff_at)
    model._strengths = type(model._strengths)(
        base=1.5, home_advantage=0.2, attack={}, defence={}, rho=0.2
    )

    prediction = model.predict(fixture)

    assert any("low_score_correction_limited" in warning for warning in prediction.warnings)
    assert prediction.diagnostics["rho"] < 0.2
    assert min(item.probability for item in prediction.markets.exact_scores) >= 0


def test_poisson_has_no_correction() -> None:
    results = make_league()
    (fixture,) = make_fixtures(results.iloc[[150]])
    model = PoissonModel()
    model.fit(results, fixture.kickoff_at)

    assert "rho" not in model.predict(fixture).diagnostics
    assert model._strengths.rho == 0
