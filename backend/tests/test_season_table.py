from datetime import timedelta

import pytest

from app.features.matches import make_matches
from app.features.season_table import find_table_problems, season_table
from tests.league import START, make_league
from tests.test_team_form import game

LATER = START + timedelta(days=2000)


def test_table_is_calculated_correctly() -> None:
    results = make_matches(
        [game(0, 1, 2, (3, 1)), game(7, 2, 3, (0, 0)), game(14, 3, 1, (2, 2)), game(21, 2, 1, None)]
    )

    table = season_table(results, 2020, LATER)

    assert table.index.tolist() == [1, 3, 2]
    assert table.loc[1].to_dict() == {
        "played": 2,
        "wins": 1,
        "draws": 1,
        "losses": 0,
        "goals_for": 5,
        "goals_against": 3,
        "goal_difference": 2,
        "points": 4,
    }
    assert table["points"].tolist() == [4, 2, 1]


def test_table_shows_only_results_known_at_the_cutoff() -> None:
    results = make_matches([game(0, 1, 2, (3, 1)), game(7, 1, 2, (0, 5))])

    table = season_table(results, 2020, START + timedelta(days=7))

    assert table.loc[1, "points"] == 3
    assert table.loc[1, "played"] == 1


def test_seasons_are_not_mixed() -> None:
    table = season_table(make_league(teams=6, seasons=3), 2021, LATER)

    assert (table["played"] == 10).all()
    assert find_table_problems(table, complete=True) == []


@pytest.mark.parametrize(
    ("column", "message"),
    [
        ("wins", "wins and losses"),
        ("draws", "odd number of draws"),
        ("goals_for", "goals scored"),
        ("goal_difference", "goal differences"),
        ("played", "matches played"),
    ],
)
def test_wrong_numbers_are_found(column: str, message: str) -> None:
    table = season_table(make_league(teams=4, seasons=1), 2020, LATER)
    table.loc[1, column] += 1

    assert any(message in problem for problem in find_table_problems(table, complete=True))


def test_missing_match_is_found() -> None:
    table = season_table(make_league(teams=4, seasons=1).iloc[:-1], 2020, LATER)

    assert find_table_problems(table, complete=False) == []
    assert find_table_problems(table, complete=True) != []
