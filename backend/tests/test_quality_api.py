"""Data quality through the API. All teams, scores and keys are invented."""

from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
import respx
from alembic import command
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.api.dependencies import get_now, get_read_session
from app.core.config import Settings, get_settings
from app.data import __main__ as command_line
from app.data.catalog import LEAGUES
from app.data.providers import football_data, openfootball
from app.data.quality import build_quality_report
from app.db.engine import build_engine, get_engine
from app.main import app
from app.models import ValidationStatus
from tests.conftest import alembic_config, temporary_database
from tests.invented import NOW, InventedMatches
from tests.test_import_command import TEAMS
from tests.test_matches_api import KICKOFF, import_match

DAY = timedelta(days=1)


def settings_with(key: str | None) -> Settings:
    return Settings(
        _env_file=None,
        postgres_db="none",
        postgres_user="none",
        postgres_password=SecretStr("invented-password"),
        football_data_api_key=key,
    )


@pytest.fixture
def api(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_read_session] = lambda: session
    app.dependency_overrides[get_now] = lambda: NOW
    # An empty key, as in .env.example.
    app.dependency_overrides[get_settings] = lambda: settings_with("")
    yield TestClient(app)
    app.dependency_overrides.clear()


def quality(api: TestClient) -> dict:
    response = api.get("/api/v1/data-quality")
    assert response.status_code == 200, response.text
    return response.json()


def test_missing_key_is_reported_and_blocks_nothing(
    api: TestClient, session: Session, mocked_http: respx.MockRouter
) -> None:
    match = import_match(session, "openfootball", (1, 0), days=2)

    openfootball, football_data = quality(api)["providers"]

    assert openfootball == {
        "code": "openfootball",
        "name": "OpenFootball",
        "status": "imported",
        "last_import_at": (KICKOFF + 2 * DAY).isoformat().replace("+00:00", "Z"),
        "records": 1,
    }
    assert football_data == {
        "code": "football-data",
        "name": "football-data.org",
        "status": "not_configured",
        "last_import_at": None,
        "records": 0,
    }
    for path in ("leagues", "fixtures", f"matches/{match.id}", f"teams/{match.home_team_id}/form"):
        assert api.get(f"/api/v1/{path}").status_code == 200
    # No request ever reaches a provider.
    assert len(mocked_http.calls) == 0


def test_key_is_never_shown(
    api: TestClient, mocked_http: respx.MockRouter, caplog: pytest.LogCaptureFixture
) -> None:
    app.dependency_overrides[get_settings] = lambda: settings_with("invented-key")

    response = api.get("/api/v1/data-quality")

    # It has a key, but it has delivered nothing yet, so nothing is known about the key.
    assert response.json()["providers"][1]["status"] == "never_imported"
    assert response.json()["providers"][1]["last_import_at"] is None
    assert "invented" not in response.text
    assert "invented" not in caplog.text
    assert len(mocked_http.calls) == 0


@pytest.mark.parametrize("key", [None, "", " ", "   ", "\t\n"])
def test_absent_or_blank_key_is_not_configured(api: TestClient, key: str | None) -> None:
    app.dependency_overrides[get_settings] = lambda: settings_with(key)

    openfootball_state, football_data_state = quality(api)["providers"]

    assert football_data_state["status"] == "not_configured"
    # OpenFootball needs no key, but that does not mean that it was ever used.
    assert openfootball_state["status"] == "never_imported"


def refuse(request: httpx.Request) -> httpx.Response:
    return httpx.Response(403, json={"message": "Your API token is invalid."})


def break_down(request: httpx.Request) -> httpx.Response:
    return httpx.Response(500)


def time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("too slow", request=request)


def answer_football_data(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/matches"):
        matches = [
            {
                "id": number,
                "utcDate": f"2027-0{number + 3}-01T15:00:00Z",
                "status": "TIMED",
                "matchday": number,
                "stage": "REGULAR_SEASON",
                "homeTeam": {"id": number, "name": "Any"},
                "awayTeam": {"id": 3 - number, "name": "Any"},
                "score": {"duration": "REGULAR", "fullTime": {"home": None, "away": None}},
            }
            for number in (1, 2)
        ]
        return httpx.Response(200, json={"matches": matches})
    season = {"startDate": "2026-08-21", "endDate": "2027-05-30"}
    return httpx.Response(200, json={"seasons": [season]})


def answer_openfootball(request: httpx.Request) -> httpx.Response:
    matches = [
        {"round": "Matchday 1", "date": "2027-04-01", "team1": "Alpha", "team2": "Beta"},
        {"round": "Matchday 2", "date": "2027-05-01", "team1": "Beta", "team2": "Alpha"},
    ]
    return httpx.Response(200, json={"matches": matches})


@pytest.mark.parametrize("fail", [refuse, break_down, time_out])
@pytest.mark.parametrize(
    ("position", "answer"), [(0, answer_openfootball), (1, answer_football_data)]
)
def test_failed_import_never_looks_like_a_successful_one(
    mocked_http: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    client: httpx.Client,
    position: int,
    answer: Callable[[httpx.Request], httpx.Response],
    fail: Callable[[httpx.Request], httpx.Response],
) -> None:
    """The real import command, then the API. Only the answers of the providers are prepared."""
    key = "invented-key"
    monkeypatch.setattr(command_line, "LEAGUES", LEAGUES[:1])
    monkeypatch.setattr(command_line, "load_teams", lambda: TEAMS)
    route = mocked_http.route()

    def run_import(respond: Callable[[httpx.Request], httpx.Response]) -> bool:
        route.side_effect = respond
        # A new provider each time, like a new start of the command.
        provider = (
            football_data.FootballDataOrgProvider(client, SecretStr(key))
            if position
            else openfootball.OpenFootballProvider(client, [2026])
        )
        return command_line.run_import(engine, provider, [2026])

    def read_state() -> dict[str, Any]:
        response = TestClient(app).get("/api/v1/data-quality")
        assert response.status_code == 200
        assert key not in response.text
        return response.json()["providers"][position]

    with temporary_database("test_providers") as database_url:
        command.upgrade(alembic_config(database_url), "head")
        engine = build_engine(database_url)
        app.dependency_overrides[get_engine] = lambda: engine
        app.dependency_overrides[get_settings] = lambda: settings_with(key)
        try:
            assert run_import(fail) is False
            state = read_state()
            assert (state["status"], state["last_import_at"]) == ("never_imported", None)
            assert state["records"] == 0

            assert run_import(answer) is True
            imported = read_state()
            assert (imported["status"], imported["records"]) == ("imported", 2)
            assert imported["last_import_at"] is not None

            # The date stays that of the last success, so the data is seen to grow old.
            assert run_import(fail) is False
            assert read_state() == imported
        finally:
            app.dependency_overrides.clear()
            engine.dispose()
    output = capsys.readouterr()
    assert output.err.count("FAILED, nothing saved") == 2
    assert key not in output.out + output.err


def test_provider_without_key_keeps_its_earlier_data(api: TestClient, session: Session) -> None:
    import_match(session, "football-data", None, days=-10)
    import_match(session, "football-data", (1, 0), days=2)

    provider = quality(api)["providers"][1]

    assert provider["status"] == "not_configured"
    # The older version of the record is history, so it is not counted.
    assert (provider["records"], provider["last_import_at"][:10]) == (1, "2026-09-14")


def test_seasons_have_the_numbers_of_the_report(api: TestClient, session: Session) -> None:
    matches = InventedMatches(session)
    matches.add("A", "B", NOW - 90 * DAY, (0, 0))
    matches.add("B", "A", NOW - 80 * DAY, (2, 1), validation=ValidationStatus.CONFLICT)
    matches.add("A", "C", NOW - DAY / 4)
    matches.add("C", "A", NOW + DAY, confirmed=False)
    matches.add("A", "B", NOW - 400 * DAY, (1, 0), year=2025)

    answer = quality(api)

    assert [(item["league"], item["season"]) for item in answer["seasons"]] == [
        ("alpha", "2025/26"),
        ("alpha", "2026/27"),
    ]
    season = answer["seasons"][1]
    expected = {
        "teams": 3,
        "expected_matches": 6,
        "matches": 4,
        "verified": 1,
        "goalless_draws": 1,
        "upcoming": 1,
        "overdue": 1,
        "kickoff_not_confirmed": 1,
        "confirmed_by_several_providers": 0,
    }
    assert {key: season[key] for key in expected} == expected
    report = build_quality_report(session, NOW)[1]
    assert {key: getattr(report, key) for key in expected} == expected
    # The match of today is overdue, but its result is not late yet. The conflict is.
    assert answer["leagues"][0]["freshness"]["missing_results"] == 1


def test_conflict_leads_to_its_match(api: TestClient, session: Session) -> None:
    import_match(session, "openfootball", (2, 1), days=2)
    match = import_match(session, "football-data", (2, 2), days=3)

    (season,) = quality(api)["seasons"]
    (conflict,) = season["conflicts"]

    assert (conflict["match_id"], conflict["home_team"]) == (match.id, "Home")
    assert conflict["decisions"][0]["chosen"] == "2-1"
    assert season["records_by_provider"] == {"openfootball": 1, "football-data": 1}
    # The same explanation as on the page of the match.
    detail = api.get(f"/api/v1/matches/{conflict['match_id']}").json()
    assert detail["differences"] == conflict["decisions"]


def test_empty_database_is_not_an_error(api: TestClient) -> None:
    answer = quality(api)

    assert (answer["leagues"], answer["seasons"]) == ([], [])
    assert [item["records"] for item in answer["providers"]] == [0, 0]
