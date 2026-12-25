"""Data quality report: what is complete, missing, unclear or contradictory."""

from collections import Counter
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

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


class MatchConflict(BaseModel):
    match_id: int
    home_team: str
    away_team: str
    decisions: list[dict[str, Any]]


class SeasonQuality(BaseModel):
    league: str
    league_code: str
    season: str
    teams: int
    # In a league each team hosts every other team once.
    expected_matches: int
    matches: int
    verified: int
    goalless_draws: int
    upcoming: int
    # The kick-off has passed, but no provider has reported a result.
    overdue: int
    kickoff_not_confirmed: int
    confirmed_by_several_providers: int
    records_by_provider: dict[str, int]
    # Records that were not accepted, counted by reason.
    issues: dict[str, int]
    issue_details: list[str]
    conflicts: list[MatchConflict]


def build_quality_report(session: Session, now: datetime) -> list[SeasonQuality]:
    rows = session.execute(
        select(Season, League).join(League).order_by(League.name, Season.label)
    )
    return [describe_season(session, season, league, now) for season, league in rows]


def describe_season(
    session: Session, season: Season, league: League, now: datetime
) -> SeasonQuality:
    home, away = aliased(Team), aliased(Team)
    rows = session.execute(
        select(Match, home.name, away.name)
        .join(home, Match.home_team_id == home.id)
        .join(away, Match.away_team_id == away.id)
        .where(Match.season_id == season.id)
        .order_by(Match.kickoff_at, Match.id)
    ).all()
    matches = [match for match, _, _ in rows]
    scheduled = [match for match in matches if match.status is MatchStatus.SCHEDULED]
    teams = {team for match in matches for team in (match.home_team_id, match.away_team_id)}

    records = session.execute(
        select(MatchSourceRecord, DataSource.code)
        .join(DataSource)
        .where(MatchSourceRecord.season_id == season.id, MatchSourceRecord.is_current)
    ).all()
    providers_with_result: dict[int, set[str]] = {}
    for record, provider in records:
        if record.match_id is not None and record.status is MatchStatus.FINISHED:
            providers_with_result.setdefault(record.match_id, set()).add(provider)
    issues = [issue for record, _ in records for issue in record.issues]

    return SeasonQuality(
        league=league.name,
        league_code=league.code,
        season=season.label,
        teams=len(teams),
        expected_matches=len(teams) * (len(teams) - 1),
        matches=len(matches),
        verified=sum(match.validation_status is ValidationStatus.VERIFIED for match in matches),
        goalless_draws=sum((match.home_goals, match.away_goals) == (0, 0) for match in matches),
        upcoming=sum(match.kickoff_at > now for match in scheduled),
        overdue=sum(match.kickoff_at <= now for match in scheduled),
        kickoff_not_confirmed=sum(not match.kickoff_confirmed for match in matches),
        confirmed_by_several_providers=sum(
            match.validation_status is ValidationStatus.VERIFIED
            and len(providers_with_result.get(match.id, ())) > 1
            for match in matches
        ),
        records_by_provider=dict(Counter(provider for _, provider in records)),
        issues=dict(Counter(issue["code"] for issue in issues)),
        issue_details=sorted({f"{issue['code']}: {issue['detail']}" for issue in issues}),
        conflicts=[
            MatchConflict(
                match_id=match.id,
                home_team=home_name,
                away_team=away_name,
                decisions=match.resolution or [],
            )
            for match, home_name, away_name in rows
            if match.validation_status is ValidationStatus.CONFLICT
        ],
    )
