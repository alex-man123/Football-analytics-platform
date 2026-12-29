from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import Now, ReadSession, refuse_parameters
from app.api.errors import INVALID, NOT_FOUND, UNAVAILABLE
from app.schemas.common import Page, RecordId
from app.schemas.predictions import MatchPredictions, PredictionQuery, UpcomingPrediction
from app.services import predictions

router = APIRouter(tags=["predictions"], responses=UNAVAILABLE | INVALID | NOT_FOUND)


@router.get("/predictions")
def read_predictions(
    session: ReadSession, now: Now, query: Annotated[PredictionQuery, Query()]
) -> Page[UpcomingPrediction]:
    """Upcoming matches that have a prediction, from the nearest. Check the state of each one."""
    return predictions.list_predictions(session, query, now)


@router.get("/predictions/{match_id}", dependencies=[Depends(refuse_parameters)])
def read_match_predictions(
    session: ReadSession, now: Now, match_id: Annotated[RecordId, Path()]
) -> MatchPredictions:
    """All markets of one match, from every model in use.

    When the match is no longer upcoming: the last predictions made before the kick-off,
    also from earlier model versions.
    """
    return predictions.read_match_predictions(session, match_id, now)
