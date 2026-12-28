"""Recent form of a team."""

from datetime import UTC, datetime, timedelta

import pandas as pd
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.features.matches import load_results, make_matches, result_is_disputed
from app.features.team_form import describe_form
from app.models import League, Match, Season, Team
from app.schemas.matches import TeamName
from app.schemas.team_form import FormMatch, FormSummary, TeamFormAnswer
from app.services.errors import NotFoundError
from app.services.freshness import result_is_missing


def read_team_form(
    session: Session, team_id: int, before: datetime | None, now: datetime
) -> TeamFormAnswer:
    team = session.get(Team, team_id)
    if team is None:
        raise NotFoundError("team_not_found", f"There is no team with the ID {team_id}")
    before = (before or now).astimezone(UTC)
    plays = or_(Match.home_team_id == team_id, Match.away_team_id == team_id)
    # The initial competitions are in different countries, so a team has only one league.
    league_code = session.scalar(
        select(League.code)
        .join(Season, Season.league_id == League.id)
        .join(Match, Match.season_id == Season.id)
        .where(plays)
        .order_by(Match.kickoff_at.desc())
        .limit(1)
    )
    results = load_results(session, league_code) if league_code else make_matches([])
    form = describe_form(results, team_id, before)
    started = or_(
        and_(Match.kickoff_confirmed, Match.kickoff_at < before),
        # With only a date, the match has surely started only when that day is over.
        and_(~Match.kickoff_confirmed, Match.kickoff_at <= before - timedelta(days=1)),
    )
    if before >= now:
        # A reported result means that the match was played, even if it now has a later date.
        started = or_(started, result_is_disputed())
    return TeamFormAnswer(
        team=TeamName(id=team.id, name=team.name),
        before=before,
        overall=summarise(form.overall),
        home=summarise(form.home),
        away=summarise(form.away),
        recent_matches=list_form_matches(session, team_id, form.overall),
        relevant_matches=form.relevant_matches,
        cold_start=form.cold_start,
        missing_results=session.scalar(
            select(func.count(Match.id)).where(plays, started, result_is_missing(now))
        ),
    )


def summarise(log: pd.DataFrame) -> FormSummary:
    def average(name: str) -> float | None:
        return float(log[name].mean()) if len(log) else None

    return FormSummary(
        matches=len(log),
        wins=int(log["wins"].sum()),
        draws=int(log["draws"].sum()),
        losses=int(log["losses"].sum()),
        average_points=average("points"),
        average_goals_for=average("goals_for"),
        average_goals_against=average("goals_against"),
        average_goal_difference=average("goal_difference"),
    )


def list_form_matches(session: Session, team_id: int, log: pd.DataFrame) -> list[FormMatch]:
    """The matches of the log, from the newest, with their dates and opponents."""
    ids = [int(match_id) for match_id in log["match_id"]]
    rows = session.execute(
        select(Match, Team.name)
        # The team of the match that is not our team.
        .join(Team, or_(Match.home_team_id == Team.id, Match.away_team_id == Team.id))
        .where(Match.id.in_(ids), Team.id != team_id)
    )
    found = {match.id: (match, opponent) for match, opponent in rows}
    matches = []
    for item in reversed(list(log.itertuples())):
        match, opponent = found[item.match_id]
        at_home = item.venue == "home"
        matches.append(
            FormMatch(
                match_id=match.id,
                kickoff_at=match.kickoff_at,
                kickoff_confirmed=match.kickoff_confirmed,
                venue=item.venue,
                opponent=TeamName(
                    id=match.away_team_id if at_home else match.home_team_id, name=opponent
                ),
                goals_for=int(item.goals_for),
                goals_against=int(item.goals_against),
                outcome="win" if item.wins else "draw" if item.draws else "loss",
            )
        )
    return matches
