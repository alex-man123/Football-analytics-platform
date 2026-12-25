from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import Now, ReadSession, refuse_parameters
from app.api.errors import INVALID, UNAVAILABLE
from app.core.config import Settings, get_settings
from app.schemas.quality import DataQuality
from app.services import quality

router = APIRouter(tags=["data quality"], responses=UNAVAILABLE | INVALID)


@router.get("/data-quality", dependencies=[Depends(refuse_parameters)])
def read_data_quality(
    session: ReadSession, now: Now, settings: Annotated[Settings, Depends(get_settings)]
) -> DataQuality:
    """Freshness of each league, state of each provider and quality of each season."""
    return quality.read_data_quality(session, now, settings)
