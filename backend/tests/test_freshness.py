"""When is the data of a league up to date? All matches are invented."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import (
    DataSource,
    League,
    Match,
    MatchSourceRecord,
    MatchStatus,
    Season,
    Team,
    ValidationStatus,
)
from app.schemas.reference import Freshness
from app.services.freshness import FreshnessSettings, read_freshness

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


class InventedLeague:
    def __init__(self, session: Session, code: str = "test") -> None:
        self.session = session
        self.count = 0
        self.source = DataSource(code=f"source-{code}", name="Test")
        self.league = League(code=code, name=code, country="Testland")
        session.add_all([self.source, self.league])
        session.flush()
        self.season = Season(
            league_id=self.league.id,
            label="2026/27",
            start_date=date(2026, 8, 1),
            end_date=date(2027, 5, 31),
        )
        session.add(self.season)
        session.flush()

    def add_match(
        self,
        kickoff_at: datetime,
        status: MatchStatus = MatchStatus.SCHEDULED,
        validation: ValidationStatus = ValidationStatus.PENDING,
        confirmed: bool = True,
    ) -> None:
        self.count += 2
        names = [f"{self.league.code} {self.count + side}" for side in (0, 1)]
        teams = [Team(name=name, country="X") for name in names]
        self.session.add_all(teams)
        self.session.flush()
        goals = 0 if status is MatchStatus.FINISHED else None
        self.session.add(
            Match(
                season_id=self.season.id,
                home_team_id=teams[0].id,
                away_team_id=teams[1].id,
                kickoff_at=kickoff_at,
                kickoff_confirmed=confirmed,
                status=status,
                home_goals=goals,
                away_goals=goals,
                validation_status=validation,
                data_source_id=self.source.id,
            )
        )
        self.session.flush()

    def add_result(self, kickoff_at: datetime) -> None:
        self.add_match(kickoff_at, MatchStatus.FINISHED, ValidationStatus.VERIFIED)

    def add_import(self, seen_at: datetime) -> None:
        self.session.add(
            MatchSourceRecord(
                data_source_id=self.source.id,
                season_id=self.season.id,
                external_id=str(seen_at),
                payload={},
                first_seen_at=seen_at,
                last_seen_at=seen_at,
            )
        )
        self.session.flush()

    def freshness(self, settings: FreshnessSettings | None = None) -> Freshness:
        return read_freshness(self.session, NOW, settings)[self.league.id]


@pytest.fixture
def league(session: Session) -> InventedLeague:
    return InventedLeague(session)


def test_data_is_current_when_all_played_matches_have_results(league: InventedLeague) -> None:
    league.add_result(NOW - 3 * DAY)
    league.add_result(NOW - 2 * DAY)
    league.add_match(NOW + DAY)

    freshness = league.freshness()

    assert (freshness.status, freshness.reasons) == ("current", [])
    # The newest result, although all matches ended 0-0.
    assert freshness.latest_result_at == NOW - 2 * DAY
    assert freshness.missing_results == 0


def test_missing_results_make_the_data_outdated(league: InventedLeague) -> None:
    league.add_result(NOW - 9 * DAY)
    league.add_match(NOW - 5 * DAY)
    league.add_match(NOW - 2 * DAY)
    league.add_match(NOW + DAY)

    freshness = league.freshness()

    assert (freshness.status, freshness.reasons) == ("outdated", ["missing_results"])
    assert freshness.missing_results == 2
    assert freshness.latest_result_at == NOW - 9 * DAY


@pytest.mark.parametrize(
    ("age", "confirmed", "missing"),
    [
        (24 * HOUR - timedelta(seconds=1), True, 0),
        (24 * HOUR, True, 1),
        # Only the date is known: the match may have been played late that day.
        (47 * HOUR, False, 0),
        (48 * HOUR, False, 1),
    ],
)
def test_a_result_is_missing_only_after_the_limit(
    league: InventedLeague, age: timedelta, confirmed: bool, missing: int
) -> None:
    league.add_match(NOW - age, confirmed=confirmed)

    assert league.freshness().missing_results == missing


@pytest.mark.parametrize(
    ("status", "validation", "missing"),
    [
        (MatchStatus.POSTPONED, ValidationStatus.PENDING, 0),
        (MatchStatus.CANCELLED, ValidationStatus.PENDING, 0),
        (MatchStatus.FINISHED, ValidationStatus.CONFLICT, 1),
        (MatchStatus.FINISHED, ValidationStatus.VERIFIED, 0),
    ],
)
def test_only_usable_results_count(
    league: InventedLeague, status: MatchStatus, validation: ValidationStatus, missing: int
) -> None:
    league.add_match(NOW - 5 * DAY, status, validation)

    freshness = league.freshness()

    assert freshness.missing_results == missing
    assert (freshness.latest_result_at is None) == (validation is not ValidationStatus.VERIFIED)


@pytest.mark.parametrize("age", [HOUR, -30 * DAY])
def test_conflict_counts_whatever_the_date_of_the_match(
    league: InventedLeague, age: timedelta
) -> None:
    """Waiting does not settle a conflict, and the match may have been moved to a later day."""
    league.add_result(NOW - 50 * DAY)
    league.add_match(NOW - age, MatchStatus.FINISHED, ValidationStatus.CONFLICT)
    league.add_match(NOW + DAY)

    freshness = league.freshness()

    assert (freshness.status, freshness.reasons) == ("outdated", ["missing_results"])
    assert freshness.missing_results == 1
    assert freshness.latest_result_at == NOW - 50 * DAY


def test_latest_result_is_never_in_the_future(league: InventedLeague) -> None:
    """The providers may give slightly different hours, without a conflict."""
    league.add_result(NOW - 5 * DAY)
    league.add_result(NOW + HOUR)

    assert league.freshness().latest_result_at == NOW - 5 * DAY


def test_the_limit_can_be_changed(league: InventedLeague) -> None:
    league.add_match(NOW - 5 * HOUR)

    assert league.freshness().missing_results == 0
    assert league.freshness(FreshnessSettings(result_expected_after_hours=3)).missing_results == 1


@pytest.mark.parametrize(
    ("last_import", "reasons"), [(7 * DAY, []), (7 * DAY + HOUR, ["no_recent_import"])]
)
def test_without_upcoming_matches_a_recent_import_is_needed(
    league: InventedLeague, last_import: timedelta, reasons: list[str]
) -> None:
    """Otherwise a season that was never imported would look complete."""
    league.add_result(NOW - 30 * DAY)
    league.add_import(NOW - 60 * DAY)
    league.add_import(NOW - last_import)

    freshness = league.freshness()

    assert freshness.reasons == reasons
    assert [item.last_import_at for item in freshness.imports] == [NOW - last_import]


def test_league_without_matches_is_outdated(session: Session) -> None:
    empty = League(code="empty", name="Empty", country="Testland")
    session.add(empty)
    session.flush()

    freshness = read_freshness(session, NOW)[empty.id]

    assert freshness.status == "outdated"
    assert freshness.reasons == ["no_known_results", "no_recent_import"]
    assert freshness.latest_result_at is None
    assert freshness.imports == []


def test_leagues_do_not_influence_each_other(session: Session) -> None:
    fresh, old = InventedLeague(session, "fresh"), InventedLeague(session, "old")
    fresh.add_result(NOW - 2 * DAY)
    fresh.add_match(NOW + DAY)
    old.add_match(NOW - 40 * DAY)

    assert fresh.freshness().status == "current"
    assert old.freshness().missing_results == 1
