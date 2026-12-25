from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from app.features.matches import known_matches, make_matches
from app.features.team_form import STATISTICS, FeatureSettings, build_features, describe_form
from tests.league import START, change_unknown_results, make_league


def game(day: float, home: int, away: int, score: tuple[int, int] | None) -> dict[str, object]:
    return {
        "match_id": int(day * 100) + home,
        "season": 2020,
        "kickoff_at": START + timedelta(days=day),
        "home_team_id": home,
        "away_team_id": away,
        "home_goals": score[0] if score else None,
        "away_goals": score[1] if score else None,
    }


def test_form_is_calculated_from_earlier_matches() -> None:
    matches = make_matches(
        [
            game(0, 1, 2, (3, 1)),
            game(7, 2, 1, (0, 0)),
            game(14, 1, 3, (0, 2)),
            game(21, 1, 2, None),
        ]
    )

    last = build_features(matches, matches).iloc[-1]

    # Team 1: a win 3-1, a draw 0-0 and a defeat 0-2.
    assert last["home_form_wins"] == pytest.approx(1 / 3)
    assert last["home_form_draws"] == pytest.approx(1 / 3)
    assert last["home_form_losses"] == pytest.approx(1 / 3)
    assert last["home_form_points"] == pytest.approx(4 / 3)
    assert last["home_form_goals_for"] == pytest.approx(1)
    assert last["home_form_goals_against"] == pytest.approx(1)
    assert last["home_form_goal_difference"] == 0
    # At home: 3-1 and 0-2. The 0-0 was away.
    assert last["home_venue_goals_for"] == pytest.approx(1.5)
    assert last["home_venue_goals_against"] == pytest.approx(1.5)
    # Team 2 away: only the 1-3.
    assert last["away_venue_goals_for"] == 1
    assert last["home_relevant_matches"] == 3
    assert last["league_home_goals"] == pytest.approx(1)


def test_window_keeps_only_the_latest_matches() -> None:
    matches = make_matches(
        [game(0, 1, 2, (9, 0)), game(7, 1, 2, (1, 0)), game(14, 1, 2, (0, 0)), game(21, 1, 2, None)]
    )

    features = build_features(matches, matches, FeatureSettings(form_matches=2, venue_matches=1))

    assert features["home_form_goals_for"].iloc[-1] == pytest.approx(0.5)
    assert features["home_venue_goals_for"].iloc[-1] == 0


def test_first_match_has_no_history() -> None:
    first = build_features(make_league(), make_league()).iloc[0]

    assert np.isnan(first["home_form_points"])
    assert np.isnan(first["league_home_goals"])
    assert first["home_relevant_matches"] == 0
    assert first["home_cold_start"]
    assert first["elo_difference"] == 0


def test_cold_start_ends_at_the_minimum_and_returns_after_a_long_absence() -> None:
    played = [game(7 * week, 1, 2, (1, 0)) for week in range(8)]
    matches = make_matches([*played, game(60, 1, 2, None), game(500, 1, 2, None)])

    features = build_features(matches, matches)

    assert features["home_relevant_matches"].tolist() == [0, 1, 2, 3, 4, 5, 6, 7, 8, 0]
    assert features["home_cold_start"].tolist() == [True] * 8 + [False, True]


def test_fast_calculation_equals_a_simple_one() -> None:
    """Compare with a slow version that filters the past again for every match."""
    matches = make_league(teams=6, seasons=2)
    features = build_features(matches, matches)

    for position, match in enumerate(matches.itertuples()):
        past = known_matches(matches, match.kickoff_at)
        for side, team in (("home", match.home_team_id), ("away", match.away_team_id)):
            own = past[(past["home_team_id"] == team) | (past["away_team_id"] == team)].tail(5)
            scored = np.where(own["home_team_id"] == team, own["home_goals"], own["away_goals"])
            conceded = np.where(own["home_team_id"] == team, own["away_goals"], own["home_goals"])
            venue = past[past[f"{side}_team_id"] == team].tail(5)[f"{side}_goals"]
            row = features.iloc[position]
            if len(own):
                assert row[f"{side}_form_goals_for"] == pytest.approx(scored.mean())
                assert row[f"{side}_form_goals_against"] == pytest.approx(conceded.mean())
                assert row[f"{side}_form_draws"] == pytest.approx((scored == conceded).mean())
            if len(venue):
                assert row[f"{side}_venue_goals_for"] == pytest.approx(venue.mean())


@pytest.mark.parametrize("position", [10, 60, 100, 167])
def test_unknown_results_never_change_the_features(position: int) -> None:
    matches = make_league()
    target = matches.iloc[[position]]
    changed = change_unknown_results(matches, target["kickoff_at"].iloc[0])

    original = build_features(target, matches)

    assert not changed.equals(matches)
    pd.testing.assert_frame_equal(original, build_features(target, changed))
    # The target's own row may carry a score. It must not matter either.
    pd.testing.assert_frame_equal(original, build_features(changed.iloc[[position]], matches))


def test_known_results_do_change_the_features() -> None:
    """Shows that the previous test would notice a leak."""
    matches = make_league()
    target = matches.iloc[[100]]
    changed = change_unknown_results(matches, START)

    assert not build_features(target, matches).equals(build_features(target, changed))


def test_form_of_a_team_equals_the_features_of_the_match() -> None:
    """The form shown to people must be the one that the features contain."""
    matches = make_league(seasons=2)
    features = build_features(matches, matches)

    for match, row in zip(matches.itertuples(), features.itertuples(), strict=True):
        for side in ("home", "away"):
            team_id = getattr(match, f"{side}_team_id")
            form = describe_form(matches, team_id, match.kickoff_at.to_pydatetime())
            for name in STATISTICS:
                expected = getattr(row, f"{side}_form_{name}")
                assert form.overall[name].mean() == pytest.approx(expected, nan_ok=True)
            for name in ("points", "goals_for", "goals_against"):
                expected = getattr(row, f"{side}_venue_{name}")
                assert getattr(form, side)[name].mean() == pytest.approx(expected, nan_ok=True)
            assert form.relevant_matches == getattr(row, f"{side}_relevant_matches")
            assert form.cold_start == getattr(row, f"{side}_cold_start")
