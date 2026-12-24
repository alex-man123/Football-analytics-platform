"""Import into a real database. Teams and scores are made-up test values."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.catalog import LEAGUES, TeamEntry, sync_catalog
from app.data.importer import ImportResult, import_season
from app.data.providers.base import (
    MatchFeed,
    ProviderError,
    ProviderMatch,
    ProviderSeason,
    ProviderTeam,
)
from app.data.providers.openfootball import BASE_URL, OpenFootballProvider
from app.data.quality import SeasonQuality, build_quality_report
from app.models import Match, MatchSourceRecord, MatchStatus, Season, Team, ValidationStatus

NOW = datetime(2024, 6, 1, tzinfo=UTC)
KICKOFF = datetime(2024, 1, 10, 20, 0, tzinfo=UTC)


class FakeProvider:
    """A provider with prepared answers. The importer needs nothing else from it."""

    def __init__(self, code: str, *matches: ProviderMatch) -> None:
        self.code = code
        self.matches = matches

    def get_seasons(self, competition_id: str) -> list[ProviderSeason]:
        return [
            ProviderSeason(
                start_year=2023, start_date=date(2023, 8, 11), end_date=date(2024, 5, 19)
            )
        ]

    def get_historical_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        return MatchFeed(matches=[m for m in self.matches if m.status is MatchStatus.FINISHED])

    def get_scheduled_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        return MatchFeed(matches=[m for m in self.matches if m.status is not MatchStatus.FINISHED])


@pytest.fixture(autouse=True)
def catalog(session: Session) -> None:
    def ids(*names: str) -> list[dict[str, str]]:
        return [{"id": name, "name": name} for name in names]

    sync_catalog(
        session,
        [
            TeamEntry(
                name=name,
                country="England",
                mappings={
                    "openfootball": ids(name, f"{name} FC"),
                    "football-data": ids(str(number)),
                },
            )
            for number, name in enumerate(("Alpha", "Beta", "Gamma"), start=1)
        ],
    )


def reported(
    home: str, away: str, score: tuple[int, int] | None = None, **changes: Any
) -> ProviderMatch:
    values: dict[str, Any] = {
        "external_id": f"{home}/{away}",
        "home_team": ProviderTeam(external_id=home, name=home),
        "away_team": ProviderTeam(external_id=away, name=away),
        "kickoff_at": KICKOFF,
        "kickoff_confirmed": True,
        "matchday": 20,
        "status": MatchStatus.SCHEDULED if score is None else MatchStatus.FINISHED,
        "home_goals": score[0] if score else None,
        "away_goals": score[1] if score else None,
        "payload": {"home": home, "away": away, "score": score},
    }
    return ProviderMatch(**(values | changes))


def run(session: Session, code: str, *matches: ProviderMatch, now: datetime = NOW) -> ImportResult:
    return import_season(session, FakeProvider(code, *matches), LEAGUES[0], 2023, now)


def all_matches(session: Session) -> list[Match]:
    return list(session.scalars(select(Match).order_by(Match.id)))


def all_records(session: Session) -> list[MatchSourceRecord]:
    return list(session.scalars(select(MatchSourceRecord).order_by(MatchSourceRecord.id)))


def quality(session: Session, now: datetime = NOW) -> SeasonQuality:
    (report,) = build_quality_report(session, now)
    return report


def test_goalless_draws_in_both_openfootball_formats_reach_the_database(
    session: Session, client: httpx.Client, mocked_http: respx.MockRouter
) -> None:
    def raw(day: str, team1: str, team2: str, score: Any) -> dict[str, Any]:
        return {
            "round": "Matchday 1",
            "date": day,
            "time": "15:00",
            "team1": team1,
            "team2": team2,
            "score": score,
        }

    mocked_http.get(f"{BASE_URL}/2023-24/en.1.json").respond(
        json={
            "matches": [
                raw("2023-08-12", "Alpha FC", "Beta FC", [0, 0]),
                raw("2024-01-13", "Beta FC", "Alpha FC", {"ft": [0, 0]}),
                raw("2024-05-19", "Alpha FC", "Gamma FC", {"ft": [2, 0], "ht": [1, 0]}),
            ]
        }
    )

    result = import_season(session, OpenFootballProvider(client, [2023]), LEAGUES[0], 2023, NOW)

    assert (result.received, result.new_matches, result.not_accepted) == (3, 3, 0)
    matches = all_matches(session)
    assert [(match.home_goals, match.away_goals) for match in matches] == [(0, 0), (0, 0), (2, 0)]
    assert {match.status for match in matches} == {MatchStatus.FINISHED}
    assert {match.validation_status for match in matches} == {ValidationStatus.VERIFIED}
    assert quality(session).goalless_draws == 2


def test_provenance_is_kept(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Beta", (2, 1)))

    (match,) = all_matches(session)
    (record,) = all_records(session)
    assert record.match_id == match.id
    assert record.external_id == "Alpha/Beta"
    assert record.payload == {"home": "Alpha", "away": "Beta", "score": [2, 1]}
    assert record.first_seen_at == record.last_seen_at == NOW


def test_repeated_import_only_updates_last_seen(session: Session) -> None:
    item = reported("Alpha", "Beta", (2, 1))
    later = NOW + timedelta(days=1)
    run(session, "openfootball", item)

    result = run(session, "openfootball", item, now=later)

    assert (result.new_matches, result.new_records, result.unchanged_records) == (0, 0, 1)
    (record,) = all_records(session)
    assert (record.first_seen_at, record.last_seen_at) == (NOW, later)


def test_old_and_new_team_name_lead_to_the_same_match(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Beta", (2, 1)))
    run(session, "openfootball", reported("Alpha FC", "Beta FC", (2, 1)))

    (match,) = all_matches(session)
    assert match.validation_status is ValidationStatus.VERIFIED
    assert [record.is_current for record in all_records(session)] == [False, True]


def test_scheduled_match_receives_its_result(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Beta"), now=KICKOFF - timedelta(days=1))
    result = run(session, "openfootball", reported("Alpha", "Beta", (0, 0)))

    assert (result.new_matches, result.changed_records) == (0, 1)
    (match,) = all_matches(session)
    assert match.status is MatchStatus.FINISHED
    assert match.validation_status is ValidationStatus.VERIFIED
    assert [record.is_current for record in all_records(session)] == [False, True]


def test_providers_that_agree_share_one_match(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Beta", (2, 1)))
    run(session, "football-data", reported("1", "2", (2, 1)))

    assert len(all_matches(session)) == 1
    report = quality(session)
    assert report.confirmed_by_several_providers == 1
    assert report.records_by_provider == {"openfootball": 1, "football-data": 1}


def test_providers_that_disagree_are_reported(session: Session) -> None:
    run(session, "football-data", reported("1", "2", (2, 2)))
    run(session, "openfootball", reported("Alpha", "Beta", (2, 1)))

    (match,) = all_matches(session)
    assert match.validation_status is ValidationStatus.CONFLICT
    assert (match.home_goals, match.away_goals) == (2, 1)
    assert [record.home_goals + record.away_goals for record in all_records(session)] == [4, 3]
    (conflict,) = quality(session).conflicts
    assert (conflict.home_team, conflict.away_team) == ("Alpha", "Beta")
    assert conflict.decisions[0]["field"] == "score"


def test_verified_result_is_not_replaced_silently(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Beta", (1, 0)))
    run(session, "openfootball", reported("Alpha", "Beta", (1, 1)))

    (match,) = all_matches(session)
    assert (match.home_goals, match.away_goals) == (1, 0)
    assert match.validation_status is ValidationStatus.CONFLICT


@pytest.mark.parametrize(
    ("item", "code"),
    [
        (reported("Alpha", "Unknown", (1, 0)), "unknown_team"),
        (reported("Alpha", "Alpha FC", (1, 0)), "same_team"),
        (
            reported("Alpha", "Gamma", (1, 0), kickoff_at=KICKOFF - timedelta(days=365)),
            "date_outside_season",
        ),
        (
            reported("Alpha", "Gamma", (1, 0), kickoff_at=NOW + timedelta(days=1)),
            "result_in_future",
        ),
    ],
)
def test_unacceptable_record_is_kept_apart(
    session: Session, item: ProviderMatch, code: str
) -> None:
    result = run(session, "openfootball", reported("Alpha", "Beta", (2, 1)), item)

    assert (result.new_matches, result.not_accepted) == (1, 1)
    assert len(all_matches(session)) == 1
    (rejected,) = [record for record in all_records(session) if record.match_id is None]
    assert rejected.payload == item.model_dump(mode="json")["payload"]
    assert quality(session).issues == {code: 1}


def test_record_is_linked_after_its_team_is_added(session: Session) -> None:
    item = reported("Alpha", "Delta", (1, 0))
    run(session, "openfootball", item)
    assert all_matches(session) == []

    entry = {"openfootball": [{"id": "Delta", "name": "Delta"}]}
    sync_catalog(session, [TeamEntry(name="Delta", country="England", mappings=entry)])
    run(session, "openfootball", item)

    assert len(all_matches(session)) == 1
    (record,) = all_records(session)
    assert (record.match_id is None, record.issues) == (False, [])


def test_identical_duplicate_is_counted_once(session: Session) -> None:
    item = reported("Alpha", "Beta", (2, 1))

    result = run(session, "openfootball", item, item)

    assert (result.received, result.duplicates, result.new_matches) == (2, 1, 1)
    assert len(all_records(session)) == 1


def test_contradictory_duplicate_is_not_accepted(session: Session) -> None:
    result = run(
        session,
        "openfootball",
        reported("Alpha", "Beta", (2, 1)),
        reported("Alpha", "Beta", (2, 2)),
        reported("Alpha", "Gamma", (0, 0)),
    )

    assert (result.duplicates, result.not_accepted, result.new_matches) == (1, 1, 1)
    assert quality(session).issues == {"contradictory_duplicate": 1}


def test_empty_feed_changes_nothing(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Beta", (2, 1)))

    with pytest.raises(ProviderError, match="no usable matches"):
        run(session, "openfootball")

    assert all_records(session)[0].is_current


def test_missing_season_is_reported(session: Session) -> None:
    provider = FakeProvider("openfootball", reported("Alpha", "Beta", (2, 1)))

    with pytest.raises(ProviderError, match="2020/21"):
        import_season(session, provider, LEAGUES[0], 2020, NOW)

    assert session.scalars(select(Season)).all() == []


def test_report_separates_upcoming_and_overdue_matches(session: Session) -> None:
    run(
        session,
        "openfootball",
        reported("Alpha", "Beta", kickoff_at=NOW - timedelta(days=1)),
        reported("Beta", "Alpha", kickoff_at=NOW + timedelta(days=1), kickoff_confirmed=False),
    )

    report = quality(session)

    assert (report.league, report.season) == ("Premier League", "2023/24")
    assert (report.teams, report.expected_matches, report.matches) == (2, 2, 2)
    assert (report.upcoming, report.overdue, report.kickoff_not_confirmed) == (1, 1, 1)
    assert report.verified == 0


def test_teams_are_never_created_by_an_import(session: Session) -> None:
    run(session, "openfootball", reported("Alpha", "Unknown", (1, 0)))

    assert sorted(session.scalars(select(Team.name))) == ["Alpha", "Beta", "Gamma"]
