"""Answers about the quality of the data."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.matches import ValueDifference
from app.schemas.reference import LeagueItem


class ProviderStatus(BaseModel):
    code: str
    name: str
    # Only what the database and the settings show. The API never contacts the provider, so
    # no state means that it answers now or that its key is accepted.
    # - not_configured: it needs an API key, and there is none. Earlier data stays in use.
    # - never_imported: no import has succeeded yet. Whether one can succeed is not known.
    # - imported: at least one import has succeeded. Later ones may have failed.
    status: Literal["not_configured", "never_imported", "imported"]
    # The last import that succeeded. Failed imports are not recorded.
    last_import_at: datetime | None
    # Matches that the provider lists now, in all seasons.
    records: int


class ConflictItem(BaseModel):
    match_id: int
    home_team: str
    away_team: str
    decisions: list[ValueDifference]


class SeasonQualityItem(BaseModel):
    # Code of the league and label of the season.
    league: str
    season: str
    teams: int
    # In a league each team hosts every other team once.
    expected_matches: int
    matches: int
    verified: int
    goalless_draws: int
    upcoming: int
    # The kick-off has passed, but there is no result. This also counts matches of the last
    # hours, unlike missing_results in the freshness of the league.
    overdue: int
    kickoff_not_confirmed: int
    confirmed_by_several_providers: int
    records_by_provider: dict[str, int]
    # Records that were not accepted, counted by reason.
    issues: dict[str, int]
    issue_details: list[str]
    conflicts: list[ConflictItem]


class DataQuality(BaseModel):
    leagues: list[LeagueItem]
    providers: list[ProviderStatus]
    seasons: list[SeasonQualityItem]
