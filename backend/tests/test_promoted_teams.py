"""Teams that were not in the league before: expected strength, time decay and leakage."""

from datetime import timedelta

import numpy as np
import pytest

from app.features.elo import EloRatings, EloSettings, replay
from app.features.matches import known_matches
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel, EloModelSettings
from app.predictions.poisson import (
    PoissonModel,
    PoissonSettings,
    estimate_strengths,
    match_weights,
    newcomers,
)
from app.predictions.reference import ReferenceModel
from app.predictions.service import make_fixtures
from tests.league import change_unknown_results, make_league_with_promotion

LEARNED = PoissonSettings(newcomer_strength="learned", half_life_days=365, training_days=1095)


def elo_with(strategy: str, offset: float = 0) -> EloModel:
    ratings = EloSettings(promoted_strategy=strategy, promoted_offset=offset)
    return EloModel(EloModelSettings(ratings=ratings))


@pytest.mark.parametrize(
    "create",
    [
        ReferenceModel,
        lambda: PoissonModel(LEARNED),
        lambda: DixonColesModel(LEARNED),
        lambda: elo_with("average"),
        lambda: elo_with("bottom_three"),
        lambda: elo_with("bottom_quarter"),
        lambda: elo_with("offset", -100),
    ],
)
@pytest.mark.parametrize("position", [112, 113, 140, 168, 200])
def test_unknown_results_never_change_a_prediction(create, position: int) -> None:
    """Positions 112 and 168 are the first matches of a season."""
    results = make_league_with_promotion()
    cutoff = results["kickoff_at"][position]
    changed = change_unknown_results(results, cutoff)
    predictions = []
    for matches in (results, changed):
        model = create()
        model.fit(matches, cutoff)
        predictions.append(model.predict(make_fixtures(matches.iloc[[position]])[0]))

    assert not changed.equals(results)
    assert predictions[0] == predictions[1]


# Elo


def rated(strategy: str, offset: float = 0) -> EloRatings:
    """Eight teams played in 2020, with ratings from 1400 to 1540. No regression."""
    settings = EloSettings(
        promoted_strategy=strategy, promoted_offset=offset, season_regression=0
    )
    return EloRatings(settings, {team: (1400 + 20 * (team - 1), 2020) for team in range(1, 9)})


@pytest.mark.parametrize(
    ("strategy", "offset", "expected"),
    [
        ("history", 0, 1500),
        ("average", 0, 1500),
        ("bottom_three", 0, 1420),  # Average of 1400, 1420 and 1440.
        ("bottom_quarter", 0, 1410),  # Two of eight teams: 1400 and 1420.
        ("offset", -80, 1420),
    ],
)
def test_rating_of_a_promoted_team(strategy: str, offset: float, expected: float) -> None:
    ratings = rated(strategy, offset)

    assert ratings.rating(99, 2021) == pytest.approx(expected)
    # A team that stayed in the league keeps its rating.
    assert ratings.rating(8, 2021) == 1540


def test_returning_team_keeps_its_old_rating_only_with_history() -> None:
    for strategy, expected in (("history", 1300), ("bottom_three", 1420)):
        ratings = rated(strategy)
        ratings.saved[50] = (1300, 2018)
        assert ratings.rating(50, 2021) == pytest.approx(expected)


def test_promoted_rating_does_not_change_during_the_season() -> None:
    ratings = rated("bottom_three")
    ratings.change(1, 2021, -100)
    ratings.change(2, 2021, -100)

    assert ratings.rating(99, 2021) == pytest.approx(1420)
    # After its first match, the team has its own rating.
    ratings.change(99, 2021, 10)
    assert ratings.rating(99, 2021) == pytest.approx(1430)


@pytest.mark.parametrize("strategy", ["average", "bottom_three", "bottom_quarter", "offset"])
def test_nobody_is_promoted_in_the_first_season(strategy: str) -> None:
    settings = EloSettings(promoted_strategy=strategy, promoted_offset=-100)
    _, history = replay(make_league_with_promotion(seasons=1), settings)

    assert history["home_elo"][0] == history["away_elo"][0] == 1500


# Goal models


def test_newcomers_are_the_teams_that_missed_a_finished_season() -> None:
    results = make_league_with_promotion()

    assert newcomers(results, results) == {8, 9, 10, 11}
    # After one match of the last season, the other established teams are not newcomers.
    first_days = results.iloc[: 56 * 3 + 1]
    assert newcomers(first_days, first_days) == {8, 9, 10}


def test_only_seasons_in_the_training_window_count() -> None:
    results = make_league_with_promotion()
    last_two = results[results["season"] >= 2022]

    assert newcomers(results, last_two) == {10, 11}


def test_unseen_team_is_expected_to_be_like_earlier_newcomers() -> None:
    results = make_league_with_promotion()

    average = estimate_strengths(results, 10)
    learned = estimate_strengths(results, 10, newcomer_teams=newcomers(results, results))

    assert average.attack_of(99) == average.defence_of(99) == 0
    # The replaced team is always the weakest one, with -0.4 in the invented league.
    assert learned.attack_of(99) < -0.15
    assert learned.defence_of(99) > 0.15
    assert learned.expected_goals(1, 99)[0] > average.expected_goals(1, 99)[0]


def test_learned_strength_reaches_the_prediction() -> None:
    results = make_league_with_promotion()
    cutoff = results["available_at"].iloc[-1] + timedelta(days=1)
    fixture = make_fixtures(results.iloc[[0]])[0].model_copy(
        update={"kickoff_at": cutoff, "season": 2024, "home_team_id": 99, "away_team_id": 4}
    )
    chances = {}
    for strategy in ("average", "learned"):
        model = PoissonModel(PoissonSettings(newcomer_strength=strategy, training_days=1460))
        model.fit(results, cutoff)
        prediction = model.predict(fixture)
        chances[strategy] = prediction.outcome.home
        # A better guess is still a guess, so the warning stays.
        assert prediction.confidence == "reduced"

    assert chances["learned"] < chances["average"] - 0.05


def test_match_weight_halves_after_each_half_life() -> None:
    results = make_league_with_promotion(seasons=1).iloc[:3].copy()
    cutoff = results["kickoff_at"].iloc[-1] + timedelta(days=1)
    results["kickoff_at"] = [cutoff - timedelta(days=days) for days in (200, 100, 0)]

    np.testing.assert_allclose(match_weights(results, cutoff, 100), [0.25, 0.5, 1])
    np.testing.assert_array_equal(match_weights(results, cutoff, None), [1, 1, 1])


def test_weight_two_equals_seeing_the_match_twice() -> None:
    results = make_league_with_promotion(seasons=2)
    twice = np.where(np.arange(len(results)) < 30, 2.0, 1.0)
    repeated = results.loc[np.repeat(results.index, twice.astype(int))]

    weighted = estimate_strengths(results, 10, weights=twice, with_low_scores=True)
    copied = estimate_strengths(repeated, 10, with_low_scores=True)

    assert weighted.expected_goals(1, 5) == pytest.approx(copied.expected_goals(1, 5), rel=1e-4)
    assert weighted.rho == pytest.approx(copied.rho, abs=1e-4)


def test_time_decay_follows_a_team_that_improved() -> None:
    results = make_league_with_promotion()
    late = results["season"] >= 2023
    results.loc[late & (results["home_team_id"] == 7), "home_goals"] = 5
    cutoff = results["available_at"].iloc[-1]
    known = known_matches(results, cutoff)

    equal = estimate_strengths(known, 10)
    decayed = estimate_strengths(known, 10, weights=match_weights(known, cutoff, 180))

    assert decayed.attack_of(7) > equal.attack_of(7) + 0.1


# Reference


def test_reference_is_the_same_for_all_teams_and_follows_the_past() -> None:
    results = make_league_with_promotion()
    model = ReferenceModel()
    cutoff = results["kickoff_at"].iloc[-3].to_pydatetime()
    model.fit(results, cutoff)
    known = known_matches(results, cutoff)
    predictions = [model.predict(fixture) for fixture in make_fixtures(results.iloc[-3:])]

    assert predictions[0].outcome == predictions[1].outcome == predictions[2].outcome
    draws = (known["home_goals"] == known["away_goals"]).mean()
    assert predictions[0].outcome.draw == pytest.approx(draws, abs=0.03)
    scores = [item.probability for item in predictions[0].markets.exact_scores]
    assert sum(scores) == pytest.approx(1)
    assert min(scores) > 0
