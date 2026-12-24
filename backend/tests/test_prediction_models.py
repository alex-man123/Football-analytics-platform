"""Rules for all models, then the details of each one."""

from collections.abc import Callable
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from app.features.matches import make_matches
from app.predictions.base import (
    Fixture,
    InsufficientDataError,
    LeakageError,
    MatchPrediction,
    PredictionModel,
)
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel, EloModelSettings, elo_outcome, estimate_draw_rate
from app.predictions.poisson import PoissonModel, PoissonSettings, estimate_strengths
from app.predictions.service import make_fixtures
from tests.league import START, change_unknown_results, make_league

ALL_MODELS = pytest.mark.parametrize("create", [PoissonModel, DixonColesModel, EloModel])
Create = Callable[[], PredictionModel]


def predict(model: PredictionModel, results: pd.DataFrame, position: int) -> MatchPrediction:
    (fixture,) = make_fixtures(results.iloc[[position]])
    model.fit(results, cutoff=fixture.kickoff_at)
    return model.predict(fixture)


@ALL_MODELS
@pytest.mark.parametrize("position", [110, 130, 167])
def test_unknown_results_never_change_a_prediction(create: Create, position: int) -> None:
    results = make_league()
    changed = change_unknown_results(results, results["kickoff_at"][position])

    original = predict(create(), results, position)

    assert not changed.equals(results)
    assert original == predict(create(), changed, position)


@ALL_MODELS
def test_known_results_do_change_a_prediction(create: Create) -> None:
    """Shows that the previous test would notice a leak."""
    results = make_league()
    changed = change_unknown_results(results, results["kickoff_at"][60])

    assert predict(create(), results, 167) != predict(create(), changed, 167)


@ALL_MODELS
def test_match_before_the_cutoff_is_refused(create: Create) -> None:
    results = make_league()
    model = create()
    model.fit(results, cutoff=START + timedelta(days=900))

    with pytest.raises(LeakageError):
        model.predict(make_fixtures(results.iloc[[100]])[0])


@ALL_MODELS
def test_fixture_does_not_contain_the_score(create: Create) -> None:
    (fixture,) = make_fixtures(make_league().iloc[[0]])

    assert not any("goals" in name for name in Fixture.model_fields)
    assert not hasattr(fixture, "home_goals")


@ALL_MODELS
def test_too_little_data_is_reported(create: Create) -> None:
    with pytest.raises(InsufficientDataError):
        create().fit(make_league(teams=4, seasons=1), cutoff=START + timedelta(days=900))


@ALL_MODELS
def test_prediction_before_training_is_refused(create: Create) -> None:
    with pytest.raises(RuntimeError, match="fit"):
        create().predict(make_fixtures(make_league().iloc[[0]])[0])


@ALL_MODELS
def test_training_twice_gives_the_same_prediction(create: Create) -> None:
    results = make_league()

    assert predict(create(), results, 150) == predict(create(), results, 150)


@ALL_MODELS
def test_stronger_team_is_the_favourite(create: Create) -> None:
    results = make_league()
    model = create()
    cutoff = results["available_at"].iloc[-1]
    model.fit(results, cutoff)

    def outcome(home: int, away: int):
        return model.predict(
            Fixture(
                match_id=1, season=2022, kickoff_at=cutoff, home_team_id=home, away_team_id=away
            )
        ).outcome

    assert outcome(1, 8).home > 0.6
    assert outcome(8, 1).away > outcome(8, 1).home
    # The same teams do better at home than away.
    assert outcome(4, 5).home > outcome(5, 4).away


@ALL_MODELS
def test_new_team_gets_a_warning_and_lower_confidence(create: Create) -> None:
    results = make_league()
    model = create()
    cutoff = results["available_at"].iloc[-1]
    model.fit(results, cutoff)

    def confidence(home: int) -> tuple[str, int]:
        prediction = model.predict(
            Fixture(match_id=1, season=2022, kickoff_at=cutoff, home_team_id=home, away_team_id=2)
        )
        return prediction.confidence, len(prediction.warnings)

    assert confidence(1) == ("normal", 0)
    assert confidence(99) == ("reduced", 1)


# Poisson


def fit_poisson(results: pd.DataFrame, weight: float = 10):
    return estimate_strengths(results, average_team_weight=weight)


def test_poisson_expects_as_many_goals_as_were_scored() -> None:
    """At the best fit, total expected goals equal total observed goals, home and away."""
    results = make_league()
    strengths = fit_poisson(results)

    expected = np.array(
        [
            strengths.expected_goals(match.home_team_id, match.away_team_id)
            for match in results.itertuples()
        ]
    )

    assert expected[:, 0].sum() == pytest.approx(results["home_goals"].sum(), rel=1e-4)
    assert expected[:, 1].sum() == pytest.approx(results["away_goals"].sum(), rel=1e-4)


def test_poisson_finds_the_strengths_that_created_the_scores() -> None:
    # The invented league uses these values. See make_league.
    strengths = fit_poisson(make_league(teams=8, seasons=60), weight=1e-3)
    expected = np.linspace(0.4, -0.4, 8)

    assert strengths.base == pytest.approx(0.10, abs=0.05)
    assert strengths.home_advantage == pytest.approx(0.25, abs=0.05)
    for team, value in enumerate(expected, start=1):
        assert strengths.attack[team] == pytest.approx(value, abs=0.08)
        assert strengths.defence[team] == pytest.approx(-value, abs=0.08)


def test_poisson_weight_pulls_teams_towards_the_average() -> None:
    results = make_league()

    spread = [max(fit_poisson(results, weight).attack.values()) for weight in (1, 10, 1000)]

    assert spread[0] > spread[1] > spread[2]
    assert spread[2] < 0.05


def test_poisson_counts_goalless_draws() -> None:
    """If 0-0 matches were lost, expected goals would be too high."""
    results = make_league()
    goalless = (results["home_goals"] == 0) & (results["away_goals"] == 0)
    assert goalless.sum() > 5

    with_all = fit_poisson(results)
    without_goalless = fit_poisson(results[~goalless])

    assert sum(with_all.expected_goals(4, 5)) < sum(without_goalless.expected_goals(4, 5))


def test_poisson_uses_only_the_training_window() -> None:
    results = make_league()
    cutoff = results["kickoff_at"][167]
    known = results[results["available_at"] <= cutoff]
    recent = known[known["available_at"] > cutoff - timedelta(days=365)]
    settings = PoissonSettings(training_days=365, minimum_training_matches=10)

    prediction = predict(PoissonModel(settings), results, 167)

    assert prediction.diagnostics["training_matches"] == len(recent) < len(known)


def test_poisson_prediction_contains_every_market() -> None:
    prediction = predict(PoissonModel(), make_league(), 150)

    assert prediction.home_expected_goals > 0
    assert [item.line for item in prediction.markets.over_under] == [0.5, 1.5, 2.5, 3.5]
    assert prediction.markets.exact_scores
    assert prediction.diagnostics["tail_mass"] < 1e-3


def test_poisson_needs_goals_to_learn_from() -> None:
    results = make_league()
    results["home_goals"] = 0

    with pytest.raises(InsufficientDataError, match="goals"):
        fit_poisson(results)


# Elo


@pytest.mark.parametrize("expected", [0.0, 0.01, 0.3, 0.5, 0.75, 1.0])
@pytest.mark.parametrize("draw_rate", [0.0, 0.25, 0.5])
def test_elo_outcome_is_valid_and_keeps_the_expected_score(
    expected: float, draw_rate: float
) -> None:
    outcome = elo_outcome(expected, draw_rate)

    assert outcome.home + outcome.draw / 2 == pytest.approx(expected)
    assert outcome.home + outcome.draw + outcome.away == pytest.approx(1)
    assert min(outcome.home, outcome.draw, outcome.away) >= 0


def test_elo_equal_teams_draw_at_the_draw_rate() -> None:
    assert elo_outcome(0.5, 0.28).draw == pytest.approx(0.28)
    assert elo_outcome(0.9, 0.28).draw < 0.28


def test_elo_draw_rate_moves_from_the_starting_value_to_the_observed_one() -> None:
    settings = EloModelSettings(initial_draw_rate=0.25, initial_draw_weight=100)

    assert estimate_draw_rate(draws=0, balance=0, settings=settings) == 0.25
    assert estimate_draw_rate(draws=30, balance=100, settings=settings) == pytest.approx(0.275)
    assert estimate_draw_rate(draws=3000, balance=10000, settings=settings) == pytest.approx(
        0.3, abs=1e-3
    )
    assert estimate_draw_rate(draws=900, balance=100, settings=settings) == 0.5


def test_elo_has_no_goal_markets() -> None:
    prediction = predict(EloModel(), make_league(), 150)

    assert prediction.markets is None
    assert prediction.home_expected_goals is None


def test_elo_goalless_draws_increase_the_draw_rate() -> None:
    results = make_league()
    more_draws = results.copy()
    more_draws.loc[:40, ["home_goals", "away_goals"]] = 0

    first = predict(EloModel(), results, 160).diagnostics["draw_rate"]
    second = predict(EloModel(), make_matches(more_draws.to_dict("records")), 160)

    assert second.diagnostics["draw_rate"] > first
