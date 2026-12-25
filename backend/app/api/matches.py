from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import Now, ReadSession, refuse_parameters
from app.api.errors import INVALID, NOT_FOUND, UNAVAILABLE
from app.schemas.common import Page, RecordId
from app.schemas.matches import FixtureItem, FixtureQuery, MatchDetail
from app.services import matches

router = APIRouter(tags=["matches"], responses=UNAVAILABLE | INVALID | NOT_FOUND)


@router.get("/fixtures")
def read_fixtures(
    session: ReadSession, now: Now, query: Annotated[FixtureQuery, Query()]
) -> Page[FixtureItem]:
    """Matches that have not started, from the nearest. Days are in UTC."""
    return matches.list_fixtures(session, query, now)


@router.get("/matches/{match_id}", dependencies=[Depends(refuse_parameters)])
def read_match(
    session: ReadSession, now: Now, match_id: Annotated[RecordId, Path()]
) -> MatchDetail:
    """One match, with what every provider reported about it."""
    return matches.read_match(session, match_id, now)
