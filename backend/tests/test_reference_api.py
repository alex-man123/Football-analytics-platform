"""Leagues, seasons and teams through the API. All names are invented."""

from collections.abc import Iterator
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_now, get_read_session
from app.main import app
from app.models import DataSource, League, Match, MatchStatus, Season, Team, ValidationStatus

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
NAMES = ["Ávila", "Brest", "Córdoba", "Dover 100%", "Essen", "Fulda", "Gent"]


@pytest.fixture
def api(session: Session) -> Iterator[TestClient]:
    """The API on a test database. League "alpha" has five teams, "beta" has two others."""
    source = DataSource(code="test-source", name="Test")
    leagues = {
        code: League(code=code, name=code.title(), country="X") for code in ("alpha", "beta")
    }
    teams = [Team(name=name, country="X") for name in NAMES]
    session.add_all([source, *leagues.values(), *teams])
    session.flush()
    for code, year, first, last in [
        ("alpha", 2025, 0, 4),
        ("alpha", 2026, 1, 5),
        ("beta", 2025, 5, 7),
    ]:
        season = Season(
            league_id=leagues[code].id,
            label=f"{year}/{year - 1999}",
            start_date=date(year, 8, 1),
            end_date=date(year + 1, 5, 31),
        )
        session.add(season)
        session.flush()
        for home, away in zip(teams[first:last], teams[first + 1 : last], strict=False):
            session.add(
                Match(
                    season_id=season.id,
                    home_team_id=home.id,
                    away_team_id=away.id,
                    kickoff_at=datetime(year, 9, 1, 15, tzinfo=UTC),
                    status=MatchStatus.FINISHED,
                    home_goals=0,
                    away_goals=0,
                    validation_status=ValidationStatus.VERIFIED,
                    data_source_id=source.id,
                )
            )
    session.flush()
    app.dependency_overrides[get_read_session] = lambda: session
    app.dependency_overrides[get_now] = lambda: NOW
    yield TestClient(app)
    app.dependency_overrides.clear()


def names(api: TestClient, query: str = "") -> list[str]:
    response = api.get(f"/api/v1/teams?{query}")
    assert response.status_code == 200, response.text
    return [team["name"] for team in response.json()["items"]]


def test_leagues_show_their_freshness(api: TestClient) -> None:
    response = api.get("/api/v1/leagues")

    assert response.status_code == 200
    alpha, beta = response.json()
    assert (alpha["code"], alpha["name"], alpha["country"]) == ("alpha", "Alpha", "X")
    assert alpha["freshness"] == {
        "status": "outdated",
        "reasons": ["no_recent_import"],
        "latest_result_at": "2026-09-01T15:00:00Z",
        "missing_results": 0,
        "imports": [],
    }
    assert beta["freshness"]["latest_result_at"] == "2025-09-01T15:00:00Z"


def test_seasons_are_listed_from_the_newest(api: TestClient) -> None:
    seasons = api.get("/api/v1/seasons").json()

    assert [(item["league"], item["label"], item["is_current"]) for item in seasons] == [
        ("alpha", "2026/27", True),
        ("alpha", "2025/26", False),
        # The newest season of its own league, although alpha has a newer one.
        ("beta", "2025/26", True),
    ]
    assert seasons[0]["start_year"] == 2026
    assert seasons[0]["start_date"] == "2026-08-01"


def test_seasons_of_one_league(api: TestClient) -> None:
    seasons = api.get("/api/v1/seasons?league=beta").json()

    assert [item["label"] for item in seasons] == ["2025/26"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", NAMES),
        ("league=alpha", NAMES[:5]),
        ("league=alpha&season=2025", NAMES[:4]),
        ("league=alpha&season=2026", NAMES[1:5]),
        ("season=2025", [*NAMES[:4], *NAMES[5:]]),
        ("league=beta", NAMES[5:]),
        ("search=dov", ["Dover 100%"]),
        ("search=CORDOBA", ["Córdoba"]),
        ("search=%C3%A1vil", ["Ávila"]),
        ("search=avila&league=beta", []),
        # "%" and "_" have a special meaning in SQL, but not here.
        ("search=0%25", ["Dover 100%"]),
        ("search=1%250", []),
        ("search=e_t", []),
    ],
)
def test_teams_can_be_filtered(api: TestClient, query: str, expected: list[str]) -> None:
    assert names(api, query) == expected


# Pagination


def test_default_page(api: TestClient) -> None:
    page = api.get("/api/v1/teams").json()

    assert {key: page[key] for key in ("total", "limit", "offset")} == {
        "total": 7,
        "limit": 20,
        "offset": 0,
    }
    assert set(page["items"][0]) == {"id", "name", "country"}


def test_pages_contain_every_team_once(api: TestClient) -> None:
    pages = [names(api, f"limit=3&offset={offset}") for offset in (0, 3, 6)]

    assert [len(page) for page in pages] == [3, 3, 1]
    assert sum(pages, []) == NAMES


@pytest.mark.parametrize(
    ("query", "count"),
    [
        ("limit=1", 1),
        ("limit=7", 7),
        ("limit=100", 7),
        ("offset=6", 1),
        ("offset=7", 0),  # Exactly after the last team.
        ("offset=1000000", 0),
    ],
)
def test_page_limits(api: TestClient, query: str, count: int) -> None:
    page = api.get(f"/api/v1/teams?{query}").json()

    assert len(page["items"]) == count
    assert page["total"] == 7


def test_total_counts_only_what_matches_the_filter(api: TestClient) -> None:
    page = api.get("/api/v1/teams?league=alpha&season=2025&limit=1").json()

    assert (len(page["items"]), page["total"]) == (1, 4)


# Problems


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("teams?league=gamma", "league_not_found"),
        ("seasons?league=gamma", "league_not_found"),
        ("teams?season=2010", "season_not_found"),
        # The season exists, but not in this league.
        ("teams?league=beta&season=2026", "season_not_found"),
    ],
)
def test_unknown_records_are_not_found(api: TestClient, path: str, code: str) -> None:
    response = api.get(f"/api/v1/{path}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    ("path", "field"),
    [
        ("teams?limit=0", "limit"),
        ("teams?limit=101", "limit"),
        ("teams?limit=-5", "limit"),
        ("teams?limit=ten", "limit"),
        ("teams?limit=2.5", "limit"),
        ("teams?limit=", "limit"),
        ("teams?offset=-1", "offset"),
        ("teams?offset=1000001", "offset"),
        ("teams?offset=99999999999999999999999", "offset"),
        ("teams?season=26", "season"),
        ("teams?season=2026/27", "season"),
        ("teams?league=Premier League", "league"),
        ("teams?league=", "league"),
        ("teams?league=a%00", "league"),
        ("teams?search=", "search"),
        ("teams?search=%20%20", "search"),
        ("teams?search=a%00", "search"),
        ("teams?search=" + "a" * 101, "search"),
        ("teams?leage=alpha", "leage"),
        ("seasons?limit=5", "limit"),
    ],
)
def test_invalid_parameters_are_refused(api: TestClient, path: str, field: str) -> None:
    response = api.get(f"/api/v1/{path}")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert [detail["field"] for detail in error["details"]] == [field]
    assert error["details"][0]["message"]


def test_all_invalid_parameters_are_reported_together(api: TestClient) -> None:
    error = api.get("/api/v1/teams?limit=0&offset=-1").json()["error"]

    assert [detail["field"] for detail in error["details"]] == ["limit", "offset"]
