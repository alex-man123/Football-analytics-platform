"""Answers about leagues, seasons, teams and the freshness of their data."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError

from app.schemas.common import LeagueCode, PageQuery, SeasonStartYear, StrictQuery

OutdatedReason = Literal["missing_results", "no_known_results", "no_recent_import"]


class ProviderImport(BaseModel):
    provider: str
    last_import_at: datetime


class Freshness(BaseModel):
    """Whether the data is up to date. Nothing based on outdated data is current."""

    status: Literal["current", "outdated"]
    # Empty when the data is current.
    reasons: list[OutdatedReason]
    # Kick-off of the newest match with a verified result.
    latest_result_at: datetime | None
    # Matches that should have a verified result by now, but do not.
    missing_results: int
    # Only providers that have delivered data for this league.
    imports: list[ProviderImport]


class LeagueItem(BaseModel):
    code: str
    name: str
    country: str
    freshness: Freshness


class SeasonItem(BaseModel):
    # Code of the league.
    league: str
    label: str
    start_year: int
    start_date: date
    end_date: date
    is_current: bool


class TeamItem(BaseModel):
    id: int
    name: str
    country: str


def check_search(text: str) -> str:
    # PostgreSQL refuses some control characters, and a search for nothing finds everything.
    if not text.isprintable() or not any(letter.isalnum() for letter in text):
        raise PydanticCustomError(
            "invalid_search", "Use at least one letter or digit, and no control characters"
        )
    return text


class SeasonQuery(StrictQuery):
    league: LeagueCode | None = None


class TeamQuery(PageQuery):
    league: LeagueCode | None = None
    season: SeasonStartYear | None = None
    search: Annotated[
        str | None,
        Field(max_length=100, description="Part of the name"),
        AfterValidator(check_search),
    ] = None
