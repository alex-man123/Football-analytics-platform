"""OpenFootball provider. Teams and scores are made-up test values."""

from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
import respx

from app.data.providers.base import ProviderError
from app.data.providers.openfootball import BASE_URL, OpenFootballProvider
from app.models import MatchStatus

URL = f"{BASE_URL}/2023-24/en.1.json"


def raw_match(**changes: Any) -> dict[str, Any]:
    match = {
        "round": "Matchday 1",
        "date": "2023-08-12",
        "time": "15:00",
        "team1": "Alpha FC",
        "team2": "Beta FC",
        "score": {"ft": [2, 1], "ht": [1, 0]},
    }
    return {key: value for key, value in (match | changes).items() if value != "REMOVE"}


@pytest.fixture
def provider(client: httpx.Client) -> OpenFootballProvider:
    return OpenFootballProvider(client, [2023])


def serve(router: respx.MockRouter, *matches: Any) -> respx.Route:
    return router.get(URL).respond(json={"name": "Test", "matches": list(matches)})


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ({"ft": [2, 1], "ht": [1, 0]}, (2, 1)),
        ({"ft": [0, 0]}, (0, 0)),
        ({"ft": [0, 0], "ht": [0, 0]}, (0, 0)),
        ([0, 0], (0, 0)),
        ([3, 0], (3, 0)),
    ],
)
def test_both_score_formats_are_read(
    provider: OpenFootballProvider,
    mocked_http: respx.MockRouter,
    score: Any,
    expected: tuple[int, int],
) -> None:
    serve(mocked_http, raw_match(score=score))

    feed = provider.get_historical_matches("en.1", 2023)

    assert feed.rejected == []
    assert [(match.home_goals, match.away_goals) for match in feed.matches] == [expected]
    assert feed.matches[0].status is MatchStatus.FINISHED


@pytest.mark.parametrize("score", [None, "REMOVE"])
def test_match_without_score_is_scheduled(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter, score: Any
) -> None:
    serve(mocked_http, raw_match(score=score))

    assert provider.get_historical_matches("en.1", 2023).matches == []
    (match,) = provider.get_scheduled_matches("en.1", 2023).matches
    assert match.status is MatchStatus.SCHEDULED
    assert match.home_goals is None


@pytest.mark.parametrize(
    "changes",
    [
        {"score": []},
        {"score": [1]},
        {"score": [1, 2, 3]},
        {"score": [-1, 0]},
        {"score": ["1", "0"]},
        {"score": [None, None]},
        {"score": {}},
        {"score": {"ft": [1, 1], "et": [2, 1]}},
        {"date": "2023-02-30"},
        {"team1": ""},
        {"team2": "REMOVE"},
        {"round": "Final"},
    ],
)
def test_invalid_record_is_rejected_without_losing_the_others(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter, changes: dict[str, Any]
) -> None:
    bad = raw_match(**changes)
    serve(mocked_http, bad, raw_match(team1="Gamma FC"))

    feed = provider.get_historical_matches("en.1", 2023)

    assert [match.home_team.name for match in feed.matches] == ["Gamma FC"]
    assert [record.payload for record in feed.rejected] == [bad]
    assert feed.rejected[0].reason


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("2023-08-12", datetime(2023, 8, 12, 14, 0, tzinfo=UTC)),  # British Summer Time
        ("2024-01-13", datetime(2024, 1, 13, 15, 0, tzinfo=UTC)),
    ],
)
def test_local_kickoff_becomes_utc(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter, day: str, expected: datetime
) -> None:
    serve(mocked_http, raw_match(date=day))

    (match,) = provider.get_historical_matches("en.1", 2023).matches

    assert match.kickoff_at == expected
    assert match.kickoff_confirmed


def test_missing_time_is_marked_as_not_confirmed(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter
) -> None:
    serve(mocked_http, raw_match(time="REMOVE", score=None))

    (match,) = provider.get_scheduled_matches("en.1", 2023).matches

    assert match.kickoff_at == datetime(2023, 8, 12, tzinfo=UTC)
    assert not match.kickoff_confirmed


def test_seasons_and_teams_come_from_one_download(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter
) -> None:
    route = serve(
        mocked_http,
        raw_match(),
        raw_match(team1="Beta FC", team2="Alpha FC", date="2024-05-19"),
        raw_match(team1="Gamma FC", date="2015-01-01"),  # A wrong date does not count.
    )

    (season,) = provider.get_seasons("en.1")
    teams = provider.get_teams("en.1", 2023)
    provider.get_historical_matches("en.1", 2023)

    assert (season.start_date, season.end_date) == (date(2023, 8, 12), date(2024, 5, 19))
    assert [team.name for team in teams] == ["Alpha FC", "Beta FC", "Gamma FC"]
    assert route.call_count == 1


def test_missing_season_is_skipped(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter
) -> None:
    mocked_http.get(URL).respond(404)

    assert provider.get_seasons("en.1") == []


@pytest.mark.parametrize(
    "answer",
    [
        {"status_code": 500},
        {"status_code": 429},
        {"text": "not json"},
        {"json": ["unexpected"]},
        {"json": {"name": "no matches"}},
    ],
)
def test_bad_answer_is_reported(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter, answer: dict[str, Any]
) -> None:
    mocked_http.get(URL).respond(**answer)

    with pytest.raises(ProviderError):
        provider.get_historical_matches("en.1", 2023)


def test_network_failure_is_reported(
    provider: OpenFootballProvider, mocked_http: respx.MockRouter
) -> None:
    mocked_http.get(URL).mock(side_effect=httpx.ConnectTimeout)

    with pytest.raises(ProviderError, match="ConnectTimeout"):
        provider.get_historical_matches("en.1", 2023)
