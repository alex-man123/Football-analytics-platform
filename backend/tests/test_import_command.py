"""The import command, from the HTTP answer to the saved data. Values are made up."""

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from alembic import command
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data import __main__ as command_line
from app.data.catalog import LEAGUES, TeamEntry, sync_catalog
from app.data.importer import import_season
from app.data.providers import football_data, openfootball
from app.db.engine import build_engine
from app.models import Match, MatchSourceRecord, MatchStatus, Season
from tests.conftest import alembic_config, temporary_database

TEAMS = [
    TeamEntry(
        name=name,
        country="England",
        mappings={
            "openfootball": [{"id": name, "name": name}],
            "football-data": [{"id": number, "name": name}],
        },
    )
    for number, name in (("1", "Alpha"), ("2", "Beta"))
]


def test_upcoming_match_from_football_data_is_saved(
    session: Session, client: httpx.Client, mocked_http: respx.MockRouter
) -> None:
    def raw(number: int, home: int, away: int, kickoff: str, status: str) -> dict[str, Any]:
        return {
            "id": number,
            "utcDate": kickoff,
            "status": status,
            "matchday": 17,
            "stage": "REGULAR_SEASON",
            "homeTeam": {"id": home, "name": "Any"},
            "awayTeam": {"id": away, "name": "Any"},
            "score": {"duration": "REGULAR", "fullTime": {"home": None, "away": None}},
        }

    url = f"{football_data.BASE_URL}/competitions/PL"
    mocked_http.get(url).respond(
        json={"seasons": [{"startDate": "2026-08-21", "endDate": "2027-05-30"}]}
    )
    mocked_http.get(f"{url}/matches?season=2026").respond(
        json={
            "matches": [
                raw(1, 1, 2, "2026-12-26T15:00:00Z", "TIMED"),
                raw(2, 2, 1, "2027-05-01T00:00:00Z", "SCHEDULED"),
            ]
        }
    )
    sync_catalog(session, TEAMS)
    provider = football_data.FootballDataOrgProvider(client, SecretStr("key"))

    import_season(session, provider, LEAGUES[0], 2026, now=datetime(2026, 12, 24, tzinfo=UTC))

    matches = session.scalars(select(Match).order_by(Match.kickoff_at)).all()
    assert [match.kickoff_at for match in matches] == [
        datetime(2026, 12, 26, 15, 0, tzinfo=UTC),
        datetime(2027, 5, 1, tzinfo=UTC),
    ]
    assert [match.kickoff_confirmed for match in matches] == [True, False]
    assert {match.status for match in matches} == {MatchStatus.SCHEDULED}


def test_failed_season_does_not_affect_the_others(
    client: httpx.Client, mocked_http: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    def season_file(*days: str) -> dict[str, Any]:
        pairs = [("Alpha", "Beta"), ("Beta", "Alpha")]
        return {
            "matches": [
                {"round": "Matchday 1", "date": day, "time": "15:00", "team1": home, "team2": away}
                for day, (home, away) in zip(days, pairs, strict=True)
            ]
        }

    monkeypatch.setattr(command_line, "LEAGUES", LEAGUES[:1])
    monkeypatch.setattr(command_line, "load_teams", lambda: TEAMS)
    url = openfootball.BASE_URL
    mocked_http.get(f"{url}/2022-23/en.1.json").respond(
        json=season_file("2022-08-06", "2023-05-20")
    )
    mocked_http.get(f"{url}/2023-24/en.1.json").respond(404)

    with temporary_database("test_command") as database_url:
        command.upgrade(alembic_config(database_url), "head")
        engine = build_engine(database_url)
        provider = openfootball.OpenFootballProvider(client, [2022, 2023])

        success = command_line.run_import(engine, provider, [2023, 2022])

        with Session(engine) as check:
            assert check.scalars(select(Season.label)).all() == ["2022/23"]
            assert len(check.scalars(select(MatchSourceRecord)).all()) == 2
        engine.dispose()

    assert success is False
