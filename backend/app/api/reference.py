from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import Now, ReadSession, refuse_parameters
from app.api.errors import INVALID, NOT_FOUND, UNAVAILABLE
from app.schemas.common import Page
from app.schemas.reference import LeagueItem, SeasonItem, SeasonQuery, TeamItem, TeamQuery
from app.services import reference

router = APIRouter(tags=["reference"], responses=UNAVAILABLE)


@router.get("/leagues", responses=INVALID, dependencies=[Depends(refuse_parameters)])
def read_leagues(session: ReadSession, now: Now) -> list[LeagueItem]:
    """All leagues, and whether their data is up to date."""
    return reference.list_leagues(session, now)


@router.get("/seasons", responses=INVALID | NOT_FOUND)
def read_seasons(session: ReadSession, query: Annotated[SeasonQuery, Query()]) -> list[SeasonItem]:
    """Seasons, from the newest to the oldest."""
    return reference.list_seasons(session, query.league)


@router.get("/teams", responses=INVALID | NOT_FOUND)
def read_teams(session: ReadSession, query: Annotated[TeamQuery, Query()]) -> Page[TeamItem]:
    """Teams in alphabetical order. The search ignores accents and capital letters."""
    return reference.list_teams(session, query)
