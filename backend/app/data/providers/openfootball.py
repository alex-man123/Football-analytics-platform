"""OpenFootball: free historical results, published as JSON files on GitHub."""

import datetime as dt
import hashlib
import json
import re
from collections.abc import Iterable
from typing import Annotated, Any
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.data.providers.base import (
    MatchFeed,
    ProviderCompetition,
    ProviderError,
    ProviderMatch,
    ProviderSeason,
    ProviderTeam,
    RejectedRecord,
    describe_error,
    is_in_season,
)
from app.data.providers.http import get_json
from app.models import MatchStatus

BASE_URL = "https://raw.githubusercontent.com/openfootball/football.json/master"

# Kick-off times are local. The files do not say so, but Saturday matches in England
# start most often at 15:00 both in summer and in winter, which is true only of local time.
COMPETITIONS = {
    "en.1": ("Premier League", ZoneInfo("Europe/London")),
    "es.1": ("La Liga", ZoneInfo("Europe/Madrid")),
}

Goals = Annotated[int, Field(strict=True, ge=0)]
Score = tuple[Goals, Goals]


class RawScore(BaseModel):
    """Score with details. "ft" is full time, that is 90 minutes. "ht" is ignored."""

    # Extra time ("et") and penalties ("p") do not exist in a league, so they are errors.
    model_config = ConfigDict(extra="forbid")

    ft: Score
    ht: Score | None = None


class RawMatch(BaseModel):
    round: str
    # "dt." keeps the types apart from the fields with the same names.
    date: dt.date
    time: dt.time | None = None
    team1: Annotated[str, Field(min_length=1)]
    team2: Annotated[str, Field(min_length=1)]
    # Two formats exist: {"ft": [2, 1], "ht": [1, 0]} and [0, 0]. Since 2025/26 all
    # goalless draws use the second one.
    score: RawScore | Score | None = None

    @property
    def full_time_score(self) -> Score | None:
        return self.score.ft if isinstance(self.score, RawScore) else self.score


class OpenFootballProvider:
    code = "openfootball"

    def __init__(self, client: httpx.Client, seasons: Iterable[int]) -> None:
        self._client = client
        self._seasons = tuple(seasons)
        # One file holds a whole season, so each file is downloaded only once.
        self._files: dict[str, dict[str, Any] | None] = {}
        self._feeds: dict[str, MatchFeed] = {}

    def get_competitions(self) -> list[ProviderCompetition]:
        return [
            ProviderCompetition(external_id=key, name=name)
            for key, (name, _) in COMPETITIONS.items()
        ]

    def get_seasons(self, competition_id: str) -> list[ProviderSeason]:
        """Seasons that exist. OpenFootball has no season dates, so use the match dates."""
        seasons = []
        for start_year in self._seasons:
            if self._download(competition_id, start_year) is None:
                continue
            feed = self._read(competition_id, start_year)
            # A match with a wrong date must not stretch the season.
            dates = [
                match.kickoff_at.date()
                for match in feed.matches
                if is_in_season(match.kickoff_at.date(), start_year)
            ]
            if not dates:
                raise ProviderError(f"OpenFootball has no usable matches for {start_year}")
            seasons.append(
                ProviderSeason(start_year=start_year, start_date=min(dates), end_date=max(dates))
            )
        return seasons

    def get_teams(self, competition_id: str, start_year: int) -> list[ProviderTeam]:
        teams = {
            team.external_id: team
            for match in self._read(competition_id, start_year).matches
            for team in (match.home_team, match.away_team)
        }
        return [teams[key] for key in sorted(teams)]

    def get_historical_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        feed = self._read(competition_id, start_year)
        finished = [match for match in feed.matches if match.status is MatchStatus.FINISHED]
        return MatchFeed(matches=finished, rejected=feed.rejected)

    def get_scheduled_matches(self, competition_id: str, start_year: int) -> MatchFeed:
        feed = self._read(competition_id, start_year)
        return MatchFeed(
            matches=[match for match in feed.matches if match.status is not MatchStatus.FINISHED]
        )

    def _download(self, competition_id: str, start_year: int) -> dict[str, Any] | None:
        url = f"{BASE_URL}/{season_folder(start_year)}/{competition_id}.json"
        if url not in self._files:
            self._files[url] = get_json(self._client, url)
        return self._files[url]

    def _read(self, competition_id: str, start_year: int) -> MatchFeed:
        feed_key = f"{competition_id}/{season_folder(start_year)}"
        if feed_key in self._feeds:
            return self._feeds[feed_key]

        data = self._download(competition_id, start_year)
        if data is None or not isinstance(data.get("matches"), list):
            raise ProviderError(f"OpenFootball has no match list for {feed_key}")

        _, time_zone = COMPETITIONS[competition_id]
        matches, rejected = [], []
        for payload in data["matches"]:
            try:
                matches.append(parse_match(payload, feed_key, time_zone))
            except ValueError as error:  # Includes Pydantic's ValidationError.
                rejected.append(reject(payload, feed_key, error))
        self._feeds[feed_key] = MatchFeed(matches=matches, rejected=rejected)
        return self._feeds[feed_key]


def season_folder(start_year: int) -> str:
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def parse_match(payload: Any, feed_key: str, time_zone: ZoneInfo) -> ProviderMatch:
    raw = RawMatch.model_validate(payload)
    matchday = re.fullmatch(r"Matchday (\d+)", raw.round)
    if matchday is None:
        raise ValueError(f"Not a league round: {raw.round}")

    if raw.time is None:
        # Only the date is known. Midnight UTC is a placeholder, marked as not confirmed.
        kickoff_at = dt.datetime.combine(raw.date, dt.time(0), tzinfo=dt.UTC)
    else:
        kickoff_at = dt.datetime.combine(raw.date, raw.time, tzinfo=time_zone).astimezone(dt.UTC)

    score = raw.full_time_score
    return ProviderMatch(
        # OpenFootball has no match IDs. In a league, season and teams identify a match.
        external_id=f"{feed_key}/{raw.team1}/{raw.team2}",
        # It has no team IDs either, so the name plays that role.
        home_team=ProviderTeam(external_id=raw.team1, name=raw.team1),
        away_team=ProviderTeam(external_id=raw.team2, name=raw.team2),
        kickoff_at=kickoff_at,
        kickoff_confirmed=raw.time is not None,
        matchday=int(matchday[1]),
        # Compare with None: [0, 0] is a real result.
        status=MatchStatus.SCHEDULED if score is None else MatchStatus.FINISHED,
        home_goals=None if score is None else score[0],
        away_goals=None if score is None else score[1],
        payload=payload,
    )


def reject(payload: Any, feed_key: str, error: ValueError) -> RejectedRecord:
    # The same broken record gets the same ID in every import.
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    return RejectedRecord(
        external_id=f"{feed_key}/invalid/{digest}",
        reason=describe_error(error),
        payload=payload if isinstance(payload, dict) else {"value": payload},
    )
