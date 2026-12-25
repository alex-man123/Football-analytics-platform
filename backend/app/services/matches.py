"""Upcoming matches, and everything known about one match."""

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session, aliased

from app.models import DataSource, League, Match, MatchSourceRecord, MatchStatus, Season, Team
from app.schemas.common import Page
from app.schemas.matches import (
    FixtureItem,
    FixtureQuery,
    MatchDetail,
    MatchScore,
    MatchState,
    SourceRecord,
    TeamName,
    ValueDifference,
)
from app.services.errors import NotFoundError
from app.services.reference import chosen_seasons

HomeTeam, AwayTeam = aliased(Team), aliased(Team)


def list_fixtures(session: Session, query: FixtureQuery, now: datetime) -> Page[FixtureItem]:
    """Matches that have not started, from the nearest.

    A match of today without a confirmed time is left out, because it may have started.
    """
    conditions = [Match.status == MatchStatus.SCHEDULED, Match.kickoff_at > now]
    if query.league is not None or query.season is not None:
        seasons = chosen_seasons(session, query.league, query.season)
        conditions.append(Match.season_id.in_(seasons))
    if query.from_date is not None:
        conditions.append(Match.kickoff_at >= start_of_day(query.from_date))
    if query.to_date is not None:
        conditions.append(Match.kickoff_at < start_of_day(query.to_date) + timedelta(days=1))
    total = session.scalar(select(func.count(Match.id)).where(*conditions))
    rows = session.execute(
        select_matches()
        .where(*conditions)
        # The ID makes the order complete, so no match is repeated between pages.
        .order_by(Match.kickoff_at, Match.id)
        .limit(query.limit)
        .offset(query.offset)
    )
    return Page[FixtureItem](
        items=[FixtureItem(**describe_fixture(row)) for row in rows],
        total=total,
        limit=query.limit,
        offset=query.offset,
    )


def read_match(session: Session, match_id: int, now: datetime) -> MatchDetail:
    row = session.execute(select_matches().where(Match.id == match_id)).one_or_none()
    if row is None:
        raise NotFoundError("match_not_found", f"There is no match with the ID {match_id}")
    match: Match = row[0]
    records = session.execute(
        select(MatchSourceRecord, DataSource.code)
        .join(DataSource, MatchSourceRecord.data_source_id == DataSource.id)
        .where(MatchSourceRecord.match_id == match_id)
        .order_by(MatchSourceRecord.id)
    )
    return MatchDetail(
        **describe_fixture(row),
        status=find_state(match, now),
        score=make_score(match),
        validation_status=match.validation_status,
        provider=session.scalars(
            select(DataSource.code).where(DataSource.id == match.data_source_id)
        ).one(),
        differences=[ValueDifference(**item) for item in match.resolution or []],
        sources=[
            SourceRecord(
                provider=provider,
                is_current=record.is_current,
                status=record.status,
                kickoff_at=record.kickoff_at,
                kickoff_confirmed=record.kickoff_confirmed,
                score=make_score(record),
                first_seen_at=record.first_seen_at,
                last_seen_at=record.last_seen_at,
            )
            for record, provider in records
        ],
    )


def select_matches() -> Select[tuple[Match, str, str, str, str]]:
    return (
        select(Match, League.code, Season.label, HomeTeam.name, AwayTeam.name)
        .join(Season, Match.season_id == Season.id)
        .join(League, Season.league_id == League.id)
        .join(HomeTeam, Match.home_team_id == HomeTeam.id)
        .join(AwayTeam, Match.away_team_id == AwayTeam.id)
    )


def describe_fixture(row: Row[tuple[Match, str, str, str, str]]) -> dict[str, object]:
    match, league, season, home, away = row
    return {
        "id": match.id,
        "league": league,
        "season": season,
        "matchday": match.matchday,
        "kickoff_at": match.kickoff_at,
        "kickoff_confirmed": match.kickoff_confirmed,
        "home_team": TeamName(id=match.home_team_id, name=home),
        "away_team": TeamName(id=match.away_team_id, name=away),
    }


def find_state(match: Match, now: datetime) -> MatchState:
    if match.status is MatchStatus.SCHEDULED:
        return "upcoming" if match.kickoff_at > now else "awaiting_result"
    return match.status.value


def make_score(source: Match | MatchSourceRecord) -> MatchScore | None:
    # Compare with None: 0 is a valid number of goals.
    if source.home_goals is None or source.away_goals is None:
        return None
    return MatchScore(home=source.home_goals, away=source.away_goals)


def start_of_day(day: date) -> datetime:
    return datetime.combine(day, time(), tzinfo=UTC)
