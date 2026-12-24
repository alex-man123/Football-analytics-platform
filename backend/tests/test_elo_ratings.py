from datetime import UTC, datetime, timedelta

import pytest

from app.features.elo import EloSettings, expected_score, replay
from app.features.matches import make_matches
from tests.league import change_unknown_results, make_league

KICKOFF = datetime(2023, 8, 12, 15, 0, tzinfo=UTC)
# Easy numbers: no home advantage and no regression.
SIMPLE = EloSettings(k_factor=20, home_advantage=0, season_regression=0)


def game(day: float, home: int, away: int, score: tuple[int, int] | None, season: int = 2023):
    return {
        "match_id": int(day * 100) + home,
        "season": season,
        "kickoff_at": KICKOFF + timedelta(days=day),
        "home_team_id": home,
        "away_team_id": away,
        "home_goals": score[0] if score else None,
        "away_goals": score[1] if score else None,
    }


def test_expected_score() -> None:
    assert expected_score(0) == 0.5
    assert expected_score(400) == pytest.approx(10 / 11)
    assert expected_score(120) + expected_score(-120) == pytest.approx(1)


@pytest.mark.parametrize(
    ("score", "home_rating"), [((2, 1), 1510), ((0, 0), 1500), ((3, 3), 1500), ((0, 1), 1490)]
)
def test_rating_change_between_equal_teams(score: tuple[int, int], home_rating: float) -> None:
    ratings, _ = replay(make_matches([game(0, 1, 2, score)]), SIMPLE)

    assert ratings.rating(1, 2023) == home_rating
    assert ratings.rating(2, 2023) == 3000 - home_rating


def test_goalless_draw_moves_points_to_the_weaker_side() -> None:
    settings = EloSettings(k_factor=20, home_advantage=60, season_regression=0)

    ratings, _ = replay(make_matches([game(0, 1, 2, (0, 0))]), settings)

    # The home team was expected to do better than a draw.
    lost = 20 * (expected_score(60) - 0.5)
    assert ratings.rating(1, 2023) == pytest.approx(1500 - lost)
    assert ratings.rating(2, 2023) == pytest.approx(1500 + lost)


def test_ratings_shown_for_a_match_do_not_include_it() -> None:
    matches = make_matches([game(0, 1, 2, (1, 0)), game(7, 2, 1, (1, 0))])

    _, before = replay(matches, SIMPLE)

    assert before[["home_elo", "away_elo"]].to_numpy().tolist() == [[1500, 1500], [1490, 1510]]


def test_match_that_is_still_played_changes_nothing() -> None:
    # The second match starts one hour after the first, so its result is not known.
    matches = make_matches([game(0, 1, 2, (1, 0)), game(1 / 24, 1, 3, (0, 0))])

    _, before = replay(matches, SIMPLE)

    assert before["home_elo"].tolist() == [1500, 1500]


def test_ratings_move_towards_the_average_between_seasons() -> None:
    settings = EloSettings(k_factor=20, home_advantage=0, season_regression=0.25)

    ratings, _ = replay(make_matches([game(0, 1, 2, (1, 0))]), settings)

    assert ratings.rating(1, 2023) == 1510
    assert ratings.rating(1, 2024) == pytest.approx(1507.5)
    # A team that was away for a season regresses twice.
    assert ratings.rating(1, 2025) == pytest.approx(1500 + 10 * 0.75**2)
    assert ratings.rating(99, 2024) == 1500


def test_average_rating_never_changes() -> None:
    ratings, _ = replay(make_league(), EloSettings())

    assert sum(ratings.rating(team, 2022) for team in range(1, 9)) == pytest.approx(8 * 1500)


def test_stronger_team_gets_a_higher_rating() -> None:
    ratings, _ = replay(make_league(), EloSettings())

    assert ratings.rating(1, 2022) > 1550 > 1450 > ratings.rating(8, 2022)


def test_future_results_do_not_change_earlier_ratings() -> None:
    matches = make_league()
    middle = matches["kickoff_at"][len(matches) // 2]

    _, original = replay(matches, EloSettings())
    _, changed = replay(change_unknown_results(matches, middle), EloSettings())

    earlier = matches["kickoff_at"] <= middle
    assert original[earlier].equals(changed[earlier])
    assert not original.equals(changed)


def test_wrong_order_is_refused() -> None:
    matches = make_matches([game(0, 1, 2, (1, 0)), game(7, 2, 1, (1, 0))]).iloc[::-1]

    with pytest.raises(ValueError, match="chronological"):
        replay(matches, SIMPLE)
