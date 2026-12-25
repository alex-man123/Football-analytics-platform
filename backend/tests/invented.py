"""Invented teams and matches in the test database, for tests of the API."""

from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.models import DataSource, League, Match, MatchStatus, Season, Team, ValidationStatus
from app.models.base import Base

# The moment when the requests of the tests are made.
NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


class InventedMatches:
    """Creates leagues, seasons and teams when a match first needs them."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.source = self.save(DataSource(code="test-source", name="Test"))
        self.leagues: dict[str, League] = {}
        self.seasons: dict[tuple[str, int], Season] = {}
        self.teams: dict[str, Team] = {}

    def save[Record: Base](self, record: Record) -> Record:
        self.session.add(record)
        self.session.flush()
        return record

    def team(self, name: str) -> Team:
        if name not in self.teams:
            self.teams[name] = self.save(Team(name=name, country="Testland"))
        return self.teams[name]

    def season(self, league: str, year: int) -> Season:
        if league not in self.leagues:
            self.leagues[league] = self.save(
                League(code=league, name=f"League {league}", country="Testland")
            )
        if (league, year) not in self.seasons:
            self.seasons[league, year] = self.save(
                Season(
                    league_id=self.leagues[league].id,
                    label=f"{year}/{year - 1999}",
                    start_date=date(year, 8, 1),
                    end_date=date(year + 1, 5, 31),
                )
            )
        return self.seasons[league, year]

    def add(
        self,
        home: str,
        away: str,
        kickoff_at: datetime,
        score: tuple[int, int] | None = None,
        *,
        league: str = "alpha",
        year: int = 2026,
        status: MatchStatus | None = None,
        confirmed: bool = True,
        validation: ValidationStatus | None = None,
    ) -> Match:
        played = score is not None
        return self.save(
            Match(
                season_id=self.season(league, year).id,
                home_team_id=self.team(home).id,
                away_team_id=self.team(away).id,
                kickoff_at=kickoff_at,
                kickoff_confirmed=confirmed,
                status=status or (MatchStatus.FINISHED if played else MatchStatus.SCHEDULED),
                home_goals=score[0] if score else None,
                away_goals=score[1] if score else None,
                validation_status=validation
                or (ValidationStatus.VERIFIED if played else ValidationStatus.PENDING),
                data_source_id=self.source.id,
            )
        )
