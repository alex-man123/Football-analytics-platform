from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import ReadSession, refuse_parameters
from app.api.errors import INVALID, NOT_FOUND, UNAVAILABLE
from app.schemas.models import ModelItem, PerformanceItem, PerformanceQuery
from app.services import models

router = APIRouter(tags=["models"], responses=UNAVAILABLE | INVALID)


@router.get("/models", dependencies=[Depends(refuse_parameters)])
def read_models(session: ReadSession) -> list[ModelItem]:
    """Every saved version of the models, with its settings."""
    return models.list_models(session)


@router.get("/models/performance", responses=NOT_FOUND)
def read_performance(
    session: ReadSession, query: Annotated[PerformanceQuery, Query()]
) -> list[PerformanceItem]:
    """Results on past seasons. Without league and season: over all matches, with verdicts."""
    return models.list_performance(session, query)
