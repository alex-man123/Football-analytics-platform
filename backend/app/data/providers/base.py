"""The common language for all data providers.

The import code works only with the classes in this file. To add a provider, write
a class with the methods of FootballDataProvider and add its identifiers to the catalog.
"""

from datetime import date
from typing import Any, Protocol, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, NonNegativeInt, ValidationError, model_validator

from app.models import MatchStatus


class ProviderError(Exception):
    """The provider could not be used. The message is safe to show and log."""


def is_in_season(day: date, start_year: int) -> bool:
    """Seasons run from August to May. The limits leave room for unusual ones, such as
    2019/20, which ended in July.
    """
    return date(start_year, 7, 1) <= day <= date(start_year + 1, 8, 31)


class ProviderCompetition(BaseModel):
    external_id: str
    name: str


class ProviderSeason(BaseModel):
    start_year: int
    start_date: date
    end_date: date


class ProviderTeam(BaseModel):
    external_id: str
    name: str


class ProviderMatch(BaseModel):
    """One valid match record, translated from the provider's own format."""

    model_config = ConfigDict(frozen=True)

    external_id: str
    home_team: ProviderTeam
    away_team: ProviderTeam
    kickoff_at: AwareDatetime
    # False when the provider knows only the date.
    kickoff_confirmed: bool
    matchday: int | None
    status: MatchStatus
    # Goals after 90 minutes.
    home_goals: NonNegativeInt | None = None
    away_goals: NonNegativeInt | None = None
    payload: dict[str, Any]

    @model_validator(mode="after")
    def score_only_when_finished(self) -> Self:
        goals = (self.home_goals, self.away_goals)
        if self.status is MatchStatus.FINISHED:
            # Compare with None: a goalless draw has two zeros, which are valid.
            if None in goals:
                raise ValueError("A finished match needs a score")
        elif goals != (None, None):
            raise ValueError("Only a finished match can have a score")
        return self


class RejectedRecord(BaseModel):
    """A provider record that could not be understood. Kept for the quality report."""

    external_id: str
    reason: str
    payload: dict[str, Any]


def describe_error(error: ValueError) -> str:
    """Explain in one line why a record was rejected."""
    if not isinstance(error, ValidationError):
        return str(error)
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors()
    )


class MatchFeed(BaseModel):
    matches: list[ProviderMatch]
    rejected: list[RejectedRecord] = []


class FootballDataProvider(Protocol):
    code: str

    def get_competitions(self) -> list[ProviderCompetition]: ...

    def get_seasons(self, competition_id: str) -> list[ProviderSeason]: ...

    def get_teams(self, competition_id: str, start_year: int) -> list[ProviderTeam]: ...

    def get_historical_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        """Finished matches, plus every record that could not be understood."""
        ...

    def get_scheduled_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        """Matches without a final result: scheduled, postponed or cancelled."""
        ...
