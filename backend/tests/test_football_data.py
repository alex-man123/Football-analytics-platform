"""football-data.org provider. Teams, IDs and scores are made-up test values."""

from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from app.data.providers.base import ProviderError
from app.data.providers.football_data import BASE_URL, FootballDataOrgProvider
from app.models import MatchStatus

KEY = "test-api-key"
MATCHES_URL = f"{BASE_URL}/competitions/PL/matches?season=2026"


def raw_match(**changes: Any) -> dict[str, Any]:
    return {
        "id": 1001,
        "utcDate": "2026-12-26T15:00:00Z",
        "status": "FINISHED",
        "matchday": 17,
        "stage": "REGULAR_SEASON",
        "homeTeam": {"id": 1, "name": "Alpha FC"},
        "awayTeam": {"id": 2, "name": "Beta FC"},
        "score": {"winner": None, "duration": "REGULAR", "fullTime": {"home": 0, "away": 0}},
    } | changes


NO_SCORE = {"winner": None, "duration": "REGULAR", "fullTime": {"home": None, "away": None}}


@pytest.fixture
def provider(client: httpx.Client) -> FootballDataOrgProvider:
    return FootballDataOrgProvider(client, SecretStr(KEY))


def test_finished_match_is_read(
    provider: FootballDataOrgProvider, mocked_http: respx.MockRouter
) -> None:
    route = mocked_http.get(MATCHES_URL).respond(json={"matches": [raw_match()]})

    (match,) = provider.get_historical_matches("PL", 2026).matches

    assert (match.home_goals, match.away_goals) == (0, 0)
    assert (match.external_id, match.home_team.external_id) == ("1001", "1")
    assert match.kickoff_at == datetime(2026, 12, 26, 15, 0, tzinfo=UTC)
    assert route.calls.last.request.headers["X-Auth-Token"] == KEY


@pytest.mark.parametrize(
    ("status", "expected", "confirmed"),
    [
        ("SCHEDULED", MatchStatus.SCHEDULED, False),
        ("TIMED", MatchStatus.SCHEDULED, True),
        ("POSTPONED", MatchStatus.POSTPONED, True),
        ("SUSPENDED", MatchStatus.POSTPONED, True),
        ("CANCELLED", MatchStatus.CANCELLED, True),
    ],
)
def test_statuses_of_unplayed_matches(
    provider: FootballDataOrgProvider,
    mocked_http: respx.MockRouter,
    status: str,
    expected: MatchStatus,
    confirmed: bool,
) -> None:
    match_data = raw_match(status=status, score=NO_SCORE)
    mocked_http.get(MATCHES_URL).respond(json={"matches": [match_data]})

    (match,) = provider.get_scheduled_matches("PL", 2026).matches

    assert match.status is expected
    assert match.kickoff_confirmed is confirmed


@pytest.mark.parametrize("status", ["IN_PLAY", "PAUSED", "AWARDED"])
def test_partial_or_awarded_score_is_not_a_result(
    provider: FootballDataOrgProvider, mocked_http: respx.MockRouter, status: str
) -> None:
    score = {"duration": "REGULAR", "fullTime": {"home": 3, "away": 0}}
    mocked_http.get(MATCHES_URL).respond(json={"matches": [raw_match(status=status, score=score)]})

    (match,) = provider.get_scheduled_matches("PL", 2026).matches

    assert (match.home_goals, match.away_goals) == (None, None)


@pytest.mark.parametrize(
    "changes",
    [
        {"score": NO_SCORE},
        {"score": {"duration": "EXTRA_TIME", "fullTime": {"home": 2, "away": 1}}},
        {"stage": "PLAYOFFS"},
        {"status": "SOMETHING_NEW"},
        {"utcDate": "2026-12-26T15:00:00"},
        {"homeTeam": {"id": None, "name": None}},
    ],
)
def test_invalid_record_is_rejected(
    provider: FootballDataOrgProvider, mocked_http: respx.MockRouter, changes: dict[str, Any]
) -> None:
    mocked_http.get(MATCHES_URL).respond(json={"matches": [raw_match(**changes), "nonsense"]})

    feed = provider.get_historical_matches("PL", 2026)

    assert feed.matches == []
    assert [record.external_id for record in feed.rejected][0] == "1001"
    assert len(feed.rejected) == 2


def test_seasons_and_teams_are_read(
    provider: FootballDataOrgProvider, mocked_http: respx.MockRouter
) -> None:
    mocked_http.get(f"{BASE_URL}/competitions/PL").respond(
        json={"seasons": [{"id": 9, "startDate": "2026-08-21", "endDate": "2027-05-30"}]}
    )
    mocked_http.get(f"{BASE_URL}/competitions/PL/teams?season=2026").respond(
        json={"teams": [{"id": 1, "name": "Alpha FC"}]}
    )

    (season,) = provider.get_seasons("PL")
    (team,) = provider.get_teams("PL", 2026)

    assert (season.start_year, season.end_date) == (2026, date(2027, 5, 30))
    assert (team.external_id, team.name) == ("1", "Alpha FC")


@pytest.mark.parametrize(
    ("status_code", "message"),
    [(403, "API key"), (429, "too many requests"), (404, "no data"), (500, "HTTP 500")],
)
def test_http_error_is_explained_without_the_key(
    provider: FootballDataOrgProvider,
    mocked_http: respx.MockRouter,
    status_code: int,
    message: str,
) -> None:
    mocked_http.get(MATCHES_URL).respond(status_code)

    with pytest.raises(ProviderError, match=message) as error:
        provider.get_historical_matches("PL", 2026)

    assert KEY not in str(error.value)


def test_missing_key_is_explained(client: httpx.Client) -> None:
    with pytest.raises(ProviderError, match="FOOTBALL_DATA_API_KEY"):
        FootballDataOrgProvider(client, None)
