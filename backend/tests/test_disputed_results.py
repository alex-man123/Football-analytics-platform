"""Results that the providers contradict, from the import to every answer of the API.

Each test imports the reports as the real command does, then looks at everything that shows
or uses the result. All teams and scores are invented.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from typing import NamedTuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_now, get_read_session
from app.data.catalog import LEAGUES, TeamEntry, sync_catalog
from app.data.importer import ImportResult, import_season
from app.data.providers.base import MatchFeed, ProviderMatch, ProviderSeason, ProviderTeam
from app.features.matches import load_results
from app.main import app
from app.models import Match, MatchSourceRecord, MatchStatus, Team
from app.predictions.__main__ import generate
from tests.league import save_league

LEAGUE = LEAGUES[0]
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
# The league has matches in its third season until late October.
KICKOFF = datetime(2022, 10, 5, 19, 0, tzinfo=UTC)
NOW = datetime(2022, 11, 20, 12, 0, tzinfo=UTC)
SCHEDULED = MatchStatus.SCHEDULED

OTHER_DAY = "There is a result, but the providers give the match different days"
NOT_PLAYED = "There is a result, but a provider withdrew it or says that the match was not played"


class Feed:
    """A provider that lists one match. Everything after it is the real code."""

    def __init__(self, code: str, match: ProviderMatch) -> None:
        self.code = code
        self.match = match

    def get_seasons(self, competition_id: str) -> list[ProviderSeason]:
        return [
            ProviderSeason(start_year=2022, start_date=date(2022, 8, 1), end_date=date(2023, 5, 31))
        ]

    def get_historical_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        return MatchFeed(matches=[self.match] if self.match.home_goals is not None else [])

    def get_scheduled_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        return MatchFeed(matches=[self.match] if self.match.home_goals is None else [])


class View(NamedTuple):
    """What the program shows about the match, and whether it uses the result."""

    used_by_models: bool
    validation: str
    # The explanations on the page of the match.
    problems: list[str]
    in_quality_report: bool
    league: str
    missing_in_league: int
    matches_in_form: int
    missing_in_form: int
    predictions: set[tuple[str, tuple[str, ...], str]]


USED = View(True, "verified", [], False, "current", 0, 1, 0, {("current", (), "normal")})


def disputed(*problems: str) -> View:
    predictions = {("outdated", ("conflicting_results",), "reduced")}
    return View(False, "conflict", list(problems), True, "outdated", 1, 0, 1, predictions)


class Program:
    """The match "Home" - "Away", in a league with 10 upcoming matches."""

    def __init__(self, session: Session) -> None:
        self.session = session
        save_league(session, LEAGUE.code)
        # They stay upcoming while the tests move through time.
        for match in session.scalars(select(Match).where(Match.status == SCHEDULED)):
            match.kickoff_at += 200 * DAY
        session.flush()
        providers = ("openfootball", "football-data")
        teams = [
            TeamEntry(
                name=name,
                country="England",
                mappings={code: [{"id": name, "name": name}] for code in providers},
            )
            for name in ("Home", "Away")
        ]
        sync_catalog(session, teams)

    def report(
        self,
        provider: str,
        score: tuple[int, int] | None = None,
        kickoff_at: datetime = KICKOFF,
        status: MatchStatus = SCHEDULED,
        confirmed: bool = True,
        at: datetime = NOW,
    ) -> ImportResult:
        match = ProviderMatch(
            external_id="match-1",
            home_team=ProviderTeam(external_id="Home", name="Home"),
            away_team=ProviderTeam(external_id="Away", name="Away"),
            kickoff_at=kickoff_at,
            kickoff_confirmed=confirmed,
            status=MatchStatus.FINISHED if score else status,
            home_goals=score[0] if score else None,
            away_goals=score[1] if score else None,
            matchday=5,
            payload={},
        )
        return import_season(self.session, Feed(provider, match), LEAGUE, 2022, at)

    def match(self) -> Match:
        """Fails if the match was saved more than once."""
        home = select(Team.id).where(Team.name == "Home").scalar_subquery()
        return self.session.scalars(select(Match).where(Match.home_team_id == home)).one()

    def look(self, at: datetime = NOW) -> View:
        """Make new predictions, then ask every endpoint that depends on the result."""
        generate(self.session, [LEAGUE.code], at)
        self.session.expire_all()
        app.dependency_overrides[get_now] = lambda: at
        match = self.match()
        page = self.ask(f"matches/{match.id}")
        quality = self.ask("data-quality")
        (freshness,) = (
            item["freshness"] for item in quality["leagues"] if item["code"] == LEAGUE.code
        )
        # The list of leagues gives the same answer.
        assert freshness in [item["freshness"] for item in self.ask("leagues")]
        conflicts = [item for season in quality["seasons"] for item in season["conflicts"]]
        assert [item["decisions"] for item in conflicts] == [page["differences"]] * len(conflicts)
        form = self.ask(f"teams/{match.home_team_id}/form")
        predictions = self.ask(f"predictions?league={LEAGUE.code}")["items"]
        assert len(predictions) == 10
        return View(
            used_by_models=match.id in set(load_results(self.session, LEAGUE.code)["match_id"]),
            validation=page["validation_status"],
            problems=[item["problem"] for item in page["differences"] if item["problem"]],
            in_quality_report=match.id in [item["match_id"] for item in conflicts],
            league=freshness["status"],
            missing_in_league=freshness["missing_results"],
            matches_in_form=form["overall"]["matches"],
            missing_in_form=form["missing_results"],
            predictions={
                (item["state"], tuple(item["state_reasons"]), item["confidence"])
                for item in (row["prediction"] for row in predictions)
            },
        )

    def ask(self, path: str) -> dict:
        response = TestClient(app).get(f"/api/v1/{path}")
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def program(session: Session) -> Iterator[Program]:
    app.dependency_overrides[get_read_session] = lambda: session
    yield Program(session)
    app.dependency_overrides.clear()


def test_result_without_contradictions_is_used(program: Program) -> None:
    program.report("openfootball", (1, 0))

    assert program.look() == USED


@pytest.mark.parametrize("result_first", [True, False])
@pytest.mark.parametrize("confirmed", [True, False])
def test_result_stays_disputed_after_the_new_date_has_passed(
    program: Program, result_first: bool, confirmed: bool
) -> None:
    """Nothing is imported in the meantime. Only the time passes."""
    new_date = datetime(2022, 12, 10, 15, 0, tzinfo=UTC)
    steps: list[Callable[[], ImportResult]] = [
        lambda: program.report("openfootball", (1, 0)),
        lambda: program.report("football-data", kickoff_at=new_date, confirmed=confirmed),
    ]
    for step in steps if result_first else reversed(steps):
        step()

    for moment in (NOW, new_date - HOUR, new_date, new_date + 4 * HOUR, new_date + 60 * DAY):
        assert program.look(moment) == disputed(OTHER_DAY), moment


@pytest.mark.parametrize("days", [-3, 1, 4])
@pytest.mark.parametrize("score", [None, (1, 0)])
def test_another_day_in_the_past_is_a_conflict(
    program: Program, days: int, score: tuple[int, int] | None
) -> None:
    """Also when both providers report the same result."""
    program.report("openfootball", (1, 0))
    program.report("football-data", score, kickoff_at=KICKOFF + days * DAY)

    assert program.look() == disputed(OTHER_DAY)


@pytest.mark.parametrize("score", [None, (1, 0)])
@pytest.mark.parametrize(
    ("kickoff_at", "confirmed"),
    [
        (KICKOFF + 2 * HOUR, True),
        (KICKOFF - 5 * HOUR, True),
        # The same moment in another time zone, where it is already the next day.
        (KICKOFF.astimezone(timezone(9 * HOUR)), True),
        # Only the day is known.
        (KICKOFF.replace(hour=0), False),
    ],
)
def test_another_hour_is_not_a_conflict(
    program: Program, kickoff_at: datetime, confirmed: bool, score: tuple[int, int] | None
) -> None:
    program.report("openfootball", (1, 0))
    program.report("football-data", score, kickoff_at=kickoff_at, confirmed=confirmed)

    assert program.look() == USED


@pytest.mark.parametrize("status", [MatchStatus.POSTPONED, MatchStatus.CANCELLED])
def test_match_that_was_not_played_is_a_conflict(program: Program, status: MatchStatus) -> None:
    program.report("openfootball", (1, 0))
    program.report("football-data", status=status)
    assert program.look() == disputed(NOT_PLAYED)

    program.report("football-data", status=status, kickoff_at=NOW + 30 * DAY)
    for moment in (NOW + HOUR, NOW + 60 * DAY):
        assert program.look(moment) == disputed(NOT_PLAYED, OTHER_DAY)


@pytest.mark.parametrize("kickoff_at", [KICKOFF, NOW + 30 * DAY])
def test_withdrawn_result_is_disputed(program: Program, kickoff_at: datetime) -> None:
    program.report("openfootball", (1, 0))
    program.report("openfootball", kickoff_at=kickoff_at)

    for moment in (NOW, NOW + 60 * DAY):
        assert program.look(moment) == disputed(NOT_PLAYED)

    # The provider gives the result again.
    program.report("openfootball", (1, 0))
    assert program.look(NOW + 61 * DAY) == USED


def test_conflict_ends_when_the_other_provider_agrees(program: Program) -> None:
    program.report("openfootball", (1, 0))
    program.report("football-data", kickoff_at=NOW + 30 * DAY)
    assert program.look() == disputed(OTHER_DAY)

    program.report("football-data", (1, 0))
    assert program.look(NOW + HOUR) == USED


def test_conflict_ends_when_the_date_of_the_result_is_corrected(program: Program) -> None:
    new_date = KICKOFF + 4 * DAY
    program.report("openfootball", (1, 0))
    program.report("football-data", kickoff_at=new_date)
    # The same score does not explain the different day.
    program.report("football-data", (1, 0), kickoff_at=new_date)
    assert program.look() == disputed(OTHER_DAY)

    program.report("openfootball", (1, 0), kickoff_at=new_date)
    assert program.look(NOW + HOUR) == USED
    assert program.match().kickoff_at == new_date


def test_repeated_import_changes_nothing(program: Program, session: Session) -> None:
    def import_both(at: datetime) -> list[ImportResult]:
        return [
            program.report("openfootball", (1, 0), at=at),
            program.report("football-data", kickoff_at=NOW + 30 * DAY, at=at),
        ]

    import_both(NOW)
    first = program.look()
    matches = session.scalar(select(func.count(Match.id)))

    # Again on another day, after the new date has passed.
    later = NOW + 40 * DAY
    results = import_both(later)

    assert [(item.new_matches, item.new_records, item.changed_records) for item in results] == [
        (0, 0, 0)
    ] * 2
    assert [item.unchanged_records for item in results] == [1, 1]
    assert session.scalar(select(func.count(Match.id))) == matches
    assert session.scalar(select(func.count(MatchSourceRecord.id))) == 2
    assert first == program.look(later) == disputed(OTHER_DAY)
