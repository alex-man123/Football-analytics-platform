"""Leagues, seasons and teams."""

import unicodedata
from datetime import datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.models import League, Match, Season, Team
from app.schemas.common import Page
from app.schemas.reference import LeagueItem, SeasonItem, TeamItem, TeamQuery
from app.services.errors import NotFoundError
from app.services.freshness import read_freshness

# Lets a search for "atletico" find "Atlético". Covers the languages of the leagues.
ACCENTED, PLAIN = "áàâäãéèêëíìîïóòôöõúùûüñç", "aaaaaeeeeiiiiooooouuuunc"


def list_leagues(session: Session, now: datetime) -> list[LeagueItem]:
    freshness = read_freshness(session, now)
    return [
        LeagueItem(
            code=league.code,
            name=league.name,
            country=league.country,
            freshness=freshness[league.id],
        )
        for league in session.scalars(select(League).order_by(League.name))
    ]


def list_seasons(session: Session, league_code: str | None) -> list[SeasonItem]:
    """Seasons from the newest to the oldest. The newest one of a league is the current one."""
    query = select(Season, League.code).join(League, Season.league_id == League.id)
    if league_code is not None:
        require_league(session, league_code)
        query = query.where(League.code == league_code)
    rows = session.execute(query.order_by(Season.label.desc(), League.name)).all()
    newest: dict[str, str] = {}
    for season, code in rows:
        newest.setdefault(code, season.label)
    return [
        SeasonItem(
            league=code,
            label=season.label,
            start_year=int(season.label[:4]),
            start_date=season.start_date,
            end_date=season.end_date,
            is_current=season.label == newest[code],
        )
        for season, code in rows
    ]


def list_teams(session: Session, query: TeamQuery) -> Page[TeamItem]:
    teams = select(Team)
    if query.league is not None or query.season is not None:
        seasons = chosen_seasons(session, query.league, query.season)
        # Teams with a match, played or scheduled, in these seasons.
        teams = teams.where(
            Team.id.in_(
                select(Team.id)
                .join(Match, or_(Match.home_team_id == Team.id, Match.away_team_id == Team.id))
                .where(Match.season_id.in_(seasons))
            )
        )
    if query.search is not None:
        name = func.translate(func.lower(Team.name), ACCENTED, PLAIN)
        # autoescape: "%" and "_" are searched as ordinary characters.
        teams = teams.where(name.contains(without_accents(query.search), autoescape=True))
    total = session.scalar(select(func.count()).select_from(teams.subquery()))
    # The ID makes the order complete, so no team is repeated or skipped between pages.
    rows = session.scalars(
        teams.order_by(Team.name, Team.id).limit(query.limit).offset(query.offset)
    )
    return Page[TeamItem](
        items=[TeamItem(id=team.id, name=team.name, country=team.country) for team in rows],
        total=total,
        limit=query.limit,
        offset=query.offset,
    )


def chosen_seasons(
    session: Session, league_code: str | None, start_year: int | None
) -> Select[tuple[int]]:
    """IDs of the seasons that match the filters. Unknown leagues and seasons are errors."""
    seasons = select(Season.id).join(League, Season.league_id == League.id)
    if league_code is not None:
        require_league(session, league_code)
        seasons = seasons.where(League.code == league_code)
    if start_year is not None:
        seasons = seasons.where(Season.label.startswith(f"{start_year}/"))
        if session.scalar(seasons.limit(1)) is None:
            raise NotFoundError("season_not_found", f"There is no season starting in {start_year}")
    return seasons


def require_league(session: Session, code: str) -> None:
    if session.scalar(select(League.id).where(League.code == code)) is None:
        raise NotFoundError("league_not_found", f"There is no league with the code {code}")


def without_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(letter for letter in decomposed if not unicodedata.combining(letter))
