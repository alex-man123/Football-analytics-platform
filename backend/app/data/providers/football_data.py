"""football-data.org: current fixtures and results. Needs a free API key.

Written from the v4 documentation at https://docs.football-data.org.
"""

from typing import Any, Literal

import httpx
from pydantic import AwareDatetime, BaseModel, NonNegativeInt, SecretStr

from app.data.providers.base import (
    MatchFeed,
    ProviderCompetition,
    ProviderError,
    ProviderMatch,
    ProviderSeason,
    ProviderTeam,
    RejectedRecord,
    describe_error,
)
from app.data.providers.http import get_json
from app.models import MatchStatus

BASE_URL = "https://api.football-data.org/v4"

COMPETITIONS = {"PL": "Premier League", "PD": "La Liga"}

STATUSES = {
    "SCHEDULED": MatchStatus.SCHEDULED,
    "TIMED": MatchStatus.SCHEDULED,
    # A running match has no final result yet. The next import will bring it.
    "IN_PLAY": MatchStatus.SCHEDULED,
    "PAUSED": MatchStatus.SCHEDULED,
    "FINISHED": MatchStatus.FINISHED,
    "SUSPENDED": MatchStatus.POSTPONED,
    "POSTPONED": MatchStatus.POSTPONED,
    "CANCELLED": MatchStatus.CANCELLED,
    # The score was decided by a committee, not played, so it must not reach the models.
    "AWARDED": MatchStatus.CANCELLED,
}


class RawTeam(BaseModel):
    id: int
    name: str


class RawFullTime(BaseModel):
    home: NonNegativeInt | None = None
    away: NonNegativeInt | None = None


class RawScore(BaseModel):
    # Only REGULAR: with extra time or penalties, fullTime is not the 90-minute score.
    duration: Literal["REGULAR"] = "REGULAR"
    fullTime: RawFullTime


class RawMatch(BaseModel):
    id: int
    utcDate: AwareDatetime
    status: str
    matchday: int | None = None
    stage: Literal["REGULAR_SEASON"]
    homeTeam: RawTeam
    awayTeam: RawTeam
    score: RawScore


class FootballDataOrgProvider:
    code = "football-data"

    def __init__(self, client: httpx.Client, api_key: SecretStr | None) -> None:
        if api_key is None:
            raise ProviderError("FOOTBALL_DATA_API_KEY is not set. Add it to the .env file.")
        self._client = client
        self._api_key = api_key
        # The free plan allows 10 requests a minute, so no address is requested twice.
        self._answers: dict[str, dict[str, Any]] = {}

    def get_competitions(self) -> list[ProviderCompetition]:
        return [
            ProviderCompetition(external_id=code, name=name) for code, name in COMPETITIONS.items()
        ]

    def get_seasons(self, competition_id: str) -> list[ProviderSeason]:
        return [
            ProviderSeason(
                start_year=int(season["startDate"][:4]),
                start_date=season["startDate"],
                end_date=season["endDate"],
            )
            for season in self._get_list(f"competitions/{competition_id}", "seasons")
        ]

    def get_teams(self, competition_id: str, start_year: int) -> list[ProviderTeam]:
        path = f"competitions/{competition_id}/teams?season={start_year}"
        return [
            ProviderTeam(external_id=str(team["id"]), name=team["name"])
            for team in self._get_list(path, "teams")
        ]

    def get_historical_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        feed = self._read(competition_id, start_year)
        finished = [match for match in feed.matches if match.status is MatchStatus.FINISHED]
        return MatchFeed(matches=finished, rejected=feed.rejected)

    def get_scheduled_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        feed = self._read(competition_id, start_year)
        return MatchFeed(
            matches=[match for match in feed.matches if match.status is not MatchStatus.FINISHED]
        )

    def _get_list(self, path: str, key: str) -> list[Any]:
        if path not in self._answers:
            headers = {"X-Auth-Token": self._api_key.get_secret_value()}
            answer = get_json(self._client, f"{BASE_URL}/{path}", headers=headers)
            if answer is None:
                raise ProviderError(f"football-data.org has no data at {path}")
            self._answers[path] = answer
        items = self._answers[path].get(key)
        if not isinstance(items, list):
            raise ProviderError(f"football-data.org returned no list of {key} at {path}")
        return items

    def _read(self, competition_id: str, start_year: int) -> MatchFeed:
        path = f"competitions/{competition_id}/matches?season={start_year}"
        matches, rejected = [], []
        for position, payload in enumerate(self._get_list(path, "matches")):
            try:
                matches.append(parse_match(payload))
            except ValueError as error:  # Includes Pydantic's ValidationError.
                rejected.append(reject(payload, f"{path}#{position}", error))
        return MatchFeed(matches=matches, rejected=rejected)


def parse_match(payload: Any) -> ProviderMatch:
    raw = RawMatch.model_validate(payload)
    if raw.status not in STATUSES:
        raise ValueError(f"Unknown match status: {raw.status}")
    status = STATUSES[raw.status]
    finished = status is MatchStatus.FINISHED
    return ProviderMatch(
        external_id=str(raw.id),
        home_team=ProviderTeam(external_id=str(raw.homeTeam.id), name=raw.homeTeam.name),
        away_team=ProviderTeam(external_id=str(raw.awayTeam.id), name=raw.awayTeam.name),
        kickoff_at=raw.utcDate,
        # SCHEDULED means that only a rough date is set.
        kickoff_confirmed=raw.status != "SCHEDULED",
        matchday=raw.matchday,
        status=status,
        # A running match has a partial score, which is not a result.
        home_goals=raw.score.fullTime.home if finished else None,
        away_goals=raw.score.fullTime.away if finished else None,
        payload=payload,
    )


def reject(payload: Any, position: str, error: ValueError) -> RejectedRecord:
    record = payload if isinstance(payload, dict) else {"value": payload}
    return RejectedRecord(
        external_id=str(record.get("id", position)), reason=describe_error(error), payload=record
    )
