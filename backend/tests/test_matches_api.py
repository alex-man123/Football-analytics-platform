"""Fixtures and match details through the API. All teams and scores are invented."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_now, get_read_session
from app.data.catalog import LEAGUES, TeamEntry, sync_catalog
from app.data.importer import import_season
from app.data.providers.base import MatchFeed, ProviderMatch, ProviderSeason, ProviderTeam
from app.main import app
from app.models import Match, MatchStatus, ValidationStatus
from tests.invented import NOW, InventedMatches

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


@pytest.fixture
def api(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_read_session] = lambda: session
    app.dependency_overrides[get_now] = lambda: NOW
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def matches(session: Session) -> InventedMatches:
    return InventedMatches(session)


def listed(api: TestClient, query: str = "") -> list[str]:
    response = api.get(f"/api/v1/fixtures?{query}")
    assert response.status_code == 200, response.text
    return [item["home_team"]["name"] for item in response.json()["items"]]


# Fixtures


def test_only_matches_that_have_not_started_are_listed(
    api: TestClient, matches: InventedMatches
) -> None:
    matches.add("Old", "X", NOW - 90 * DAY)
    matches.add("Just started", "X", NOW - timedelta(seconds=1))
    matches.add("Starts now", "X", NOW)
    matches.add("Played", "X", NOW - 2 * DAY, (0, 0))
    matches.add("Postponed", "X", NOW + DAY, status=MatchStatus.POSTPONED)
    matches.add("Cancelled", "X", NOW + DAY, status=MatchStatus.CANCELLED)
    matches.add("Later", "X", NOW + 2 * DAY)
    matches.add("Next", "X", NOW + timedelta(seconds=1))

    # From the nearest.
    assert listed(api) == ["Next", "Later"]


def test_unknown_kickoff_time_is_marked(api: TestClient, matches: InventedMatches) -> None:
    today = datetime(2026, 12, 25, tzinfo=UTC)
    # It may already have started, so it cannot be presented as upcoming.
    matches.add("Today", "X", today, confirmed=False)
    matches.add("Tomorrow", "X", today + DAY, confirmed=False)
    matches.add("Known", "X", today + 2 * DAY)

    items = api.get("/api/v1/fixtures").json()["items"]

    assert [(item["home_team"]["name"], item["kickoff_confirmed"]) for item in items] == [
        ("Tomorrow", False),
        ("Known", True),
    ]


def test_fixture_contents(api: TestClient, matches: InventedMatches) -> None:
    match = matches.add("Home", "Away", NOW + DAY)

    assert api.get("/api/v1/fixtures").json() == {
        "items": [
            {
                "id": match.id,
                "league": "alpha",
                "season": "2026/27",
                "matchday": None,
                "kickoff_at": "2026-12-26T12:00:00Z",
                "kickoff_confirmed": True,
                "home_team": {"id": match.home_team_id, "name": "Home"},
                "away_team": {"id": match.away_team_id, "name": "Away"},
            }
        ],
        "total": 1,
        "limit": 20,
        "offset": 0,
    }


@pytest.fixture
def calendar(matches: InventedMatches) -> None:
    matches.add("A", "X", datetime(2026, 12, 30, 23, 59, tzinfo=UTC))
    matches.add("B", "X", datetime(2026, 12, 31, 0, 0, tzinfo=UTC))
    matches.add("C", "X", datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC), league="beta")
    matches.add("D", "X", datetime(2027, 1, 1, 0, 0, tzinfo=UTC))
    matches.add("E", "X", datetime(2027, 9, 1, 15, 0, tzinfo=UTC), year=2027)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["A", "B", "C", "D", "E"]),
        ("league=beta", ["C"]),
        ("season=2027", ["E"]),
        ("league=alpha&season=2026", ["A", "B", "D"]),
        # Both days are included, completely.
        ("from=2026-12-31", ["B", "C", "D", "E"]),
        ("to=2026-12-31", ["A", "B", "C"]),
        ("from=2026-12-31&to=2026-12-31", ["B", "C"]),
        ("from=2026-12-31&to=2026-12-31&league=alpha", ["B"]),
        # Past days are valid, but contain no upcoming match.
        ("from=2020-01-01&to=2020-12-31", []),
        ("to=2100-12-31", ["A", "B", "C", "D", "E"]),
    ],
)
@pytest.mark.usefixtures("calendar")
def test_fixtures_can_be_filtered(api: TestClient, query: str, expected: list[str]) -> None:
    assert listed(api, query) == expected
    # The total counts only what matches the filters, also when the page is smaller.
    assert api.get(f"/api/v1/fixtures?{query}&limit=1").json()["total"] == len(expected)


def test_pages_contain_every_fixture_once(api: TestClient, matches: InventedMatches) -> None:
    # All start together, so only the ID can keep their order.
    names = [f"Team {number}" for number in range(7)]
    for name in names:
        matches.add(name, "X", NOW + DAY)

    pages = [listed(api, f"limit=3&offset={offset}") for offset in (0, 3, 6, 7)]

    assert [len(page) for page in pages] == [3, 3, 1, 0]
    assert sum(pages, []) == names
    assert api.get("/api/v1/fixtures?limit=1&offset=5").json()["total"] == 7


def test_no_upcoming_matches_is_an_empty_page(api: TestClient) -> None:
    page = api.get("/api/v1/fixtures").json()

    assert (page["items"], page["total"]) == ([], 0)


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("from=tomorrow", "from"),
        ("from=26-12-2026", "from"),
        ("from=2026-02-30", "from"),
        ("from=1766620800", "from"),  # Seconds since 1970 are not a readable date.
        ("from=", "from"),
        ("to=9999-12-31", "to"),
        ("from=2026-12-31&to=2026-12-30", "to"),
        ("from_date=2026-12-31", "from_date"),
        ("limit=101", "limit"),
        ("offset=-1", "offset"),
        ("season=26", "season"),
        ("team=1", "team"),
    ],
)
def test_invalid_filters_are_refused(api: TestClient, query: str, field: str) -> None:
    response = api.get(f"/api/v1/fixtures?{query}")

    assert response.status_code == 422
    assert [item["field"] for item in response.json()["error"]["details"]] == [field]


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("fixtures?league=gamma", "league_not_found"),
        ("fixtures?season=2010", "season_not_found"),
        ("fixtures?league=beta&season=2027", "season_not_found"),
        ("matches/2147483647", "match_not_found"),
    ],
)
@pytest.mark.usefixtures("calendar")
def test_unknown_records_are_not_found(api: TestClient, path: str, code: str) -> None:
    response = api.get(f"/api/v1/{path}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == code


# One match


def read(api: TestClient, match: Match) -> dict:
    response = api.get(f"/api/v1/matches/{match.id}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    ("kickoff_at", "score", "status", "state"),
    [
        (NOW + HOUR, None, MatchStatus.SCHEDULED, "upcoming"),
        # A provider that still says "scheduled" after the kick-off is only late.
        (NOW, None, MatchStatus.SCHEDULED, "awaiting_result"),
        (NOW - 90 * DAY, None, MatchStatus.SCHEDULED, "awaiting_result"),
        (NOW - DAY, (2, 1), MatchStatus.FINISHED, "finished"),
        (NOW + DAY, None, MatchStatus.POSTPONED, "postponed"),
        (NOW - DAY, None, MatchStatus.CANCELLED, "cancelled"),
    ],
)
def test_state_of_a_match(
    api: TestClient,
    matches: InventedMatches,
    kickoff_at: datetime,
    score: tuple[int, int] | None,
    status: MatchStatus,
    state: str,
) -> None:
    answer = read(api, matches.add("Home", "Away", kickoff_at, score, status=status))

    assert answer["status"] == state
    assert answer["score"] == ({"home": 2, "away": 1} if score else None)


def test_goalless_draw_is_a_score(api: TestClient, matches: InventedMatches) -> None:
    answer = read(api, matches.add("Home", "Away", NOW - DAY, (0, 0)))

    assert answer["score"] == {"home": 0, "away": 0}
    assert answer["validation_status"] == ValidationStatus.VERIFIED


@pytest.mark.parametrize("match_id", ["0", "-1", "abc", "1.5", "2147483648", "9" * 30])
def test_invalid_match_id_is_refused(api: TestClient, match_id: str) -> None:
    response = api.get(f"/api/v1/matches/{match_id}")

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "match_id"


# From the importer to the API


class PreparedProvider:
    """A provider with one prepared match. Everything after it is the real code."""

    def __init__(self, code: str, score: tuple[int, int] | None, kickoff_at: datetime) -> None:
        self.code = code
        finished = score is not None
        self.match = ProviderMatch(
            external_id="match-1",
            home_team=ProviderTeam(external_id="1", name="Home"),
            away_team=ProviderTeam(external_id="2", name="Away"),
            kickoff_at=kickoff_at,
            kickoff_confirmed=True,
            status=MatchStatus.FINISHED if finished else MatchStatus.SCHEDULED,
            home_goals=score[0] if score else None,
            away_goals=score[1] if score else None,
            matchday=5,
            payload={"internal": "original-record"},
        )

    def get_seasons(self, competition_id: str) -> list[ProviderSeason]:
        return [
            ProviderSeason(
                start_year=2026, start_date=date(2026, 8, 14), end_date=date(2027, 5, 23)
            )
        ]

    def get_historical_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        return MatchFeed(matches=[self.match] if self.match.home_goals is not None else [])

    def get_scheduled_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        return MatchFeed(matches=[self.match] if self.match.home_goals is None else [])


KICKOFF = datetime(2026, 9, 12, 15, 0, tzinfo=UTC)


def import_match(
    session: Session,
    code: str,
    score: tuple[int, int] | None,
    days: int,
    moved: timedelta = timedelta(0),
) -> Match:
    """Import the same match again, some days after the first kick-off."""
    names = {"1": "Home", "2": "Away"}
    sync_catalog(
        session,
        [
            TeamEntry(
                name=name,
                country="England",
                mappings={
                    provider: [{"id": key, "name": name}]
                    for provider in ("openfootball", "football-data")
                },
            )
            for key, name in names.items()
        ],
    )
    provider = PreparedProvider(code, score, KICKOFF + moved)
    import_season(session, provider, LEAGUES[0], 2026, now=KICKOFF + days * DAY)
    return session.query(Match).one()


def test_imported_match_keeps_its_history(api: TestClient, session: Session) -> None:
    import_match(session, "openfootball", None, days=-10)
    answer = read(api, import_match(session, "openfootball", (0, 0), days=2))

    assert (answer["status"], answer["validation_status"]) == ("finished", "verified")
    assert (answer["provider"], answer["matchday"]) == ("openfootball", 5)
    assert answer["differences"] == []
    assert [(item["is_current"], item["status"], item["score"]) for item in answer["sources"]] == [
        (False, "scheduled", None),
        (True, "finished", {"home": 0, "away": 0}),
    ]
    # The original record of the provider is internal.
    assert "original-record" not in str(answer)


def test_providers_that_disagree_are_shown(api: TestClient, session: Session) -> None:
    import_match(session, "openfootball", (2, 1), days=2)
    answer = read(api, import_match(session, "football-data", (2, 2), days=3))

    assert answer["validation_status"] == "conflict"
    # The chosen score is shown together with the conflict, never alone.
    assert answer["score"] == {"home": 2, "away": 1}
    assert answer["differences"] == [
        {
            "field": "score",
            "problem": "The reported results are different",
            "rule": "highest-priority provider, first reported result",
            "chosen": "2-1",
            "reported": [
                {"provider": "openfootball", "value": "2-1"},
                {"provider": "football-data", "value": "2-2"},
            ],
        }
    ]
    assert {item["provider"] for item in answer["sources"]} == {"openfootball", "football-data"}


def test_different_kickoff_is_shown_without_doubting_the_result(
    api: TestClient, session: Session
) -> None:
    import_match(session, "openfootball", (1, 0), days=2)
    answer = read(api, import_match(session, "football-data", (1, 0), days=3, moved=HOUR))

    assert answer["validation_status"] == "verified"
    ((field, problem),) = ((item["field"], item["problem"]) for item in answer["differences"])
    assert (field, problem) == ("kickoff_at", None)
    assert answer["kickoff_at"] == "2026-09-12T16:00:00Z"
