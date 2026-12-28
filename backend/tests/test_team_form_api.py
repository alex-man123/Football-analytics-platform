"""Form of a team through the API. All teams and scores are invented."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.api.dependencies import get_now, get_read_session
from app.main import app
from app.models import Match, MatchStatus, ValidationStatus
from tests.invented import NOW, InventedMatches

DAY = timedelta(days=1)
START = datetime(2026, 8, 15, 15, 0, tzinfo=UTC)

# One match a week. The first number is always the goals of the home team.
SCORES = [
    ("Us", "A", (3, 0)),
    ("B", "Us", (0, 0)),
    ("Us", "C", (1, 2)),
    ("D", "Us", (0, 1)),
    ("Us", "E", (2, 2)),
    ("F", "Us", (4, 1)),
    ("Us", "G", (1, 0)),
]


@pytest.fixture
def api(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_read_session] = lambda: session
    app.dependency_overrides[get_now] = lambda: NOW
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def matches(session: Session) -> InventedMatches:
    return InventedMatches(session)


@pytest.fixture
def season(matches: InventedMatches) -> list[Match]:
    played = [
        matches.add(home, away, START + 7 * week * DAY, score)
        for week, (home, away, score) in enumerate(SCORES)
    ]
    # Matches of other teams must not count.
    matches.add("A", "B", START + DAY, (9, 9))
    return played


def form(api: TestClient, matches: InventedMatches, before: datetime | None = None) -> dict:
    query = {"before": before.isoformat()} if before else {}
    response = api.get(f"/api/v1/teams/{matches.team('Us').id}/form", params=query)
    assert response.status_code == 200, response.text
    return response.json()


def test_form_uses_the_last_matches(
    api: TestClient, matches: InventedMatches, season: list[Match]
) -> None:
    answer = form(api, matches)

    assert answer["team"] == {"id": matches.team("Us").id, "name": "Us"}
    assert answer["before"] == "2026-12-25T12:00:00Z"
    # The last five, calculated by hand: 1-2, 1-0, 2-2, 1-4, 1-0.
    assert answer["overall"] == {
        "matches": 5,
        "wins": 2,
        "draws": 1,
        "losses": 2,
        "average_points": 1.4,
        "average_goals_for": 1.2,
        "average_goals_against": 1.6,
        "average_goal_difference": -0.4,
    }
    # At home 3-0, 1-2, 2-2, 1-0.
    assert (answer["home"]["matches"], answer["home"]["average_goals_for"]) == (4, 1.75)
    assert answer["home"]["average_goals_against"] == 1.0
    # Away 0-0, 1-0, 1-4, from the point of view of the team.
    assert (answer["away"]["matches"], answer["away"]["wins"]) == (3, 1)
    assert answer["away"]["average_goals_against"] == pytest.approx(4 / 3)
    assert (answer["relevant_matches"], answer["cold_start"]) == (7, True)
    assert answer["missing_results"] == 0


def test_recent_matches_are_seen_from_the_side_of_the_team(
    api: TestClient, matches: InventedMatches, season: list[Match]
) -> None:
    recent = form(api, matches)["recent_matches"]

    assert [
        (m["opponent"]["name"], m["venue"], m["goals_for"], m["goals_against"], m["outcome"])
        for m in recent
    ] == [
        ("G", "home", 1, 0, "win"),
        ("F", "away", 1, 4, "loss"),
        ("E", "home", 2, 2, "draw"),
        ("D", "away", 1, 0, "win"),
        ("C", "home", 1, 2, "loss"),
    ]
    assert recent[0]["match_id"] == season[-1].id
    assert recent[0]["opponent"]["id"] == matches.team("G").id


def test_later_results_never_change_the_form(
    api: TestClient, matches: InventedMatches, season: list[Match], session: Session
) -> None:
    """The form before each match must not depend on that match or on any later one."""
    before = {match.id: form(api, matches, match.kickoff_at) for match in season}

    for number, match in enumerate(season):
        assert len(before[match.id]["recent_matches"]) == min(number, 5)
        changed = session.execute(
            update(Match)
            .where(Match.kickoff_at >= match.kickoff_at)
            .values(home_goals=9, away_goals=0)
        )
        assert changed.rowcount >= 1
        assert form(api, matches, match.kickoff_at) == before[match.id]
        session.execute(
            update(Match).where(Match.id == match.id).values(home_goals=0, away_goals=9)
        )
        assert form(api, matches, match.kickoff_at) == before[match.id]
        # Put the real score back, so the next form can use it.
        for other, (_, _, score) in zip(season, SCORES, strict=True):
            session.execute(
                update(Match)
                .where(Match.id == other.id)
                .values(home_goals=score[0], away_goals=score[1])
            )


@pytest.mark.parametrize(
    ("confirmed", "delay", "known"),
    [
        (True, timedelta(hours=2, minutes=59), 0),
        (True, timedelta(hours=3), 1),
        # Only the date is known, so the match may have ended late that day.
        (False, timedelta(hours=26), 0),
        (False, timedelta(hours=27), 1),
    ],
)
def test_result_is_used_only_after_it_was_known(
    api: TestClient, matches: InventedMatches, confirmed: bool, delay: timedelta, known: int
) -> None:
    matches.add("Us", "A", START, (1, 0), confirmed=confirmed)

    assert form(api, matches, START + delay)["overall"]["matches"] == known


def test_unverified_results_are_not_used(api: TestClient, matches: InventedMatches) -> None:
    matches.add("Us", "A", START, (1, 0))
    matches.add("Us", "B", START + DAY, (5, 0), validation=ValidationStatus.CONFLICT)

    answer = form(api, matches)

    assert answer["overall"]["matches"] == 1
    # The match in conflict was played, so the form is not complete.
    assert answer["missing_results"] == 1


def test_result_of_a_moved_match_is_missing_from_the_form(
    api: TestClient, matches: InventedMatches
) -> None:
    """The match was played, but one provider now gives it a later date."""
    matches.add("Us", "A", START, (1, 0))
    matches.add("Us", "B", NOW + 30 * DAY, (5, 0), validation=ValidationStatus.CONFLICT)
    matches.add("C", "D", NOW + 30 * DAY, (5, 0), validation=ValidationStatus.CONFLICT)

    answer = form(api, matches)

    assert (answer["overall"]["matches"], answer["missing_results"]) == (1, 1)
    # Nobody can say whether it had been played at an earlier moment.
    assert form(api, matches, NOW - DAY)["missing_results"] == 0


def test_missing_results_are_reported(api: TestClient, matches: InventedMatches) -> None:
    matches.add("Us", "A", START, (1, 0))
    matches.add("B", "Us", NOW - 10 * DAY)
    matches.add("Us", "C", NOW - 3 * DAY)
    matches.add("C", "B", NOW - 3 * DAY)
    matches.add("Us", "D", NOW - DAY / 4)  # Recent: the result is not late yet.
    matches.add("Us", "E", NOW - 4 * DAY, status=MatchStatus.POSTPONED)
    future = matches.add("Us", "F", NOW + 10 * DAY)

    assert form(api, matches)["missing_results"] == 2
    # Before a future match, only results that are already late can be missing.
    assert form(api, matches, future.kickoff_at)["missing_results"] == 2
    # At that moment, only the older match had been played.
    assert form(api, matches, NOW - 5 * DAY)["missing_results"] == 1


@pytest.mark.parametrize(
    ("confirmed", "delay", "missing"),
    [
        (True, timedelta(0), 0),
        (True, timedelta(minutes=1), 1),
        # Only the date is known. During that day, the match may not have started yet.
        (False, timedelta(0), 0),
        (False, timedelta(minutes=1), 0),
        (False, timedelta(hours=23, minutes=59), 0),
        (False, timedelta(days=1), 1),
    ],
)
def test_result_is_missing_only_for_matches_that_had_started(
    api: TestClient, matches: InventedMatches, confirmed: bool, delay: timedelta, missing: int
) -> None:
    day = datetime(2026, 12, 1, tzinfo=UTC)
    matches.add("Us", "A", day, confirmed=confirmed)

    assert form(api, matches, day + delay)["missing_results"] == missing


def test_team_without_known_matches(api: TestClient, matches: InventedMatches) -> None:
    empty = {
        "matches": 0,
        "wins": 0,
        "draws": 0,
        "losses": 0,
        "average_points": None,
        "average_goals_for": None,
        "average_goals_against": None,
        "average_goal_difference": None,
    }

    # Without any match at all, then with one that was not played yet.
    for _ in range(2):
        answer = form(api, matches)
        assert answer["overall"] == answer["home"] == answer["away"] == empty
        assert (answer["recent_matches"], answer["cold_start"]) == ([], True)
        if not matches.leagues:
            matches.add("Us", "A", NOW + DAY)


def test_moment_is_answered_in_utc(
    api: TestClient, matches: InventedMatches, season: list[Match]
) -> None:
    moment = START + 8 * DAY

    local = moment.astimezone(datetime.fromisoformat("2026-01-01T00:00:00+02:00").tzinfo)

    assert form(api, matches, local) == form(api, matches, moment)
    assert form(api, matches, local)["before"] == "2026-08-23T15:00:00Z"


def test_unknown_team(api: TestClient) -> None:
    response = api.get("/api/v1/teams/2147483647/form")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "team_not_found"


@pytest.mark.parametrize(
    ("path", "field"),
    [
        ("0/form", "team_id"),
        ("abc/form", "team_id"),
        ("2147483648/form", "team_id"),
        # Without a time zone, the moment is not clear.
        ("1/form?before=2026-01-31T15:00:00", "before"),
        ("1/form?before=2026-01-31", "before"),
        ("1/form?before=yesterday", "before"),
        ("1/form?before=1766620800", "before"),
        ("1/form?before=0001-01-01T00:00:00Z", "before"),
        ("1/form?before=9999-12-31T23:59:59Z", "before"),
        ("1/form?after=2026-01-31T15:00:00Z", "after"),
    ],
)
def test_invalid_parameters_are_refused(api: TestClient, path: str, field: str) -> None:
    response = api.get(f"/api/v1/teams/{path}")

    assert response.status_code == 422
    assert [item["field"] for item in response.json()["error"]["details"]] == [field]
