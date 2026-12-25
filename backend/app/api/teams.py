from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.dependencies import Now, ReadSession
from app.api.errors import INVALID, NOT_FOUND, UNAVAILABLE
from app.schemas.common import RecordId
from app.schemas.team_form import FormQuery, TeamFormAnswer
from app.services import team_form

router = APIRouter(tags=["teams"], responses=UNAVAILABLE | INVALID | NOT_FOUND)


@router.get("/teams/{team_id}/form")
def read_team_form(
    session: ReadSession,
    now: Now,
    team_id: Annotated[RecordId, Path()],
    query: Annotated[FormQuery, Query()],
) -> TeamFormAnswer:
    """Last matches of a team, using only the results known at the chosen moment."""
    return team_form.read_team_form(session, team_id, query.before, now)
