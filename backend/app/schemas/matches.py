"""Answers about matches."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from app.models import MatchStatus, ValidationStatus
from app.schemas.common import IsoDate, LeagueCode, PageQuery, SeasonStartYear

# Like the status in the database, but a scheduled match whose kick-off has passed is
# waiting for its result. It must not look like a future match.
MatchState = Literal["upcoming", "awaiting_result", "finished", "postponed", "cancelled"]


class TeamName(BaseModel):
    id: int
    name: str


class FixtureItem(BaseModel):
    id: int
    # Code of the league and label of the season.
    league: str
    season: str
    matchday: int | None
    # When kickoff_confirmed is false, only the date is known. The time 00:00 is not real.
    kickoff_at: datetime
    kickoff_confirmed: bool
    home_team: TeamName
    away_team: TeamName


class MatchScore(BaseModel):
    """Goals after 90 minutes."""

    home: int
    away: int


class SourceRecord(BaseModel):
    """What one provider reported about the match."""

    provider: str
    # False for an earlier version, which the provider has changed or removed since.
    is_current: bool
    status: MatchStatus | None
    kickoff_at: datetime | None
    kickoff_confirmed: bool
    score: MatchScore | None
    first_seen_at: datetime
    last_seen_at: datetime


class ReportedValue(BaseModel):
    provider: str
    value: str


class ValueDifference(BaseModel):
    """A difference between reports: what was reported, what was chosen and by which rule."""

    field: str
    # Why the result is disputed. Empty when the difference does not put it in doubt.
    problem: str | None = None
    rule: str
    chosen: str
    reported: list[ReportedValue]


class MatchDetail(FixtureItem):
    status: MatchState
    # Missing until a provider reports it.
    score: MatchScore | None
    # Only a verified score is used by the models. "conflict" means that the reports
    # contradict each other; see differences.
    validation_status: ValidationStatus
    # The provider whose values were chosen.
    provider: str
    differences: list[ValueDifference]
    # From the oldest to the newest.
    sources: list[SourceRecord]


class FixtureQuery(PageQuery):
    league: LeagueCode | None = None
    season: SeasonStartYear | None = None
    from_date: IsoDate | None = Field(
        None, alias="from", description="First day, in UTC", examples=["2026-12-26"]
    )
    to_date: IsoDate | None = Field(
        None, alias="to", description="Last day, included, in UTC", examples=["2026-12-31"]
    )

    @field_validator("to_date")
    @classmethod
    def check_order(cls, value: IsoDate | None, info: ValidationInfo) -> IsoDate | None:
        first = info.data.get("from_date")
        if value is not None and first is not None and value < first:
            raise PydanticCustomError("date_order", "The last day is before the first day")
        return value
