"""Requests and answers about evaluations started through the API."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError

from app.models import BacktestStatus, DatasetSplit
from app.schemas.common import LeagueCode
from app.schemas.models import PerformanceItem
from app.schemas.predictions import ModelName
from app.services.backtest_states import ErrorType


def check_unique(values: list[str]) -> list[str]:
    if len(set(values)) != len(values):
        raise PydanticCustomError("unique", "Each value can appear only once")
    return values


class BacktestRequest(BaseModel):
    """What to evaluate. There are no settings and no seasons, so nothing can be tuned."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    split: DatasetSplit = Field(
        description="Must be chosen each time. holdout: seasons that never influenced the "
        "models. validation: the season used to choose the settings"
    )
    models: Annotated[list[ModelName], Field(min_length=1), AfterValidator(check_unique)] | None = (
        Field(None, description="All models in use if missing. The reference is always added")
    )
    leagues: (
        Annotated[
            list[LeagueCode], Field(min_length=1, max_length=20), AfterValidator(check_unique)
        ]
        | None
    ) = Field(None, description="All leagues if missing")


class ModelLabel(BaseModel):
    name: str
    version: str


class BacktestScope(BaseModel):
    """What a run evaluates, with everything filled in."""

    split: DatasetSplit
    models: list[ModelLabel]
    leagues: list[str]


class BacktestRunItem(BaseModel):
    id: int
    status: BacktestStatus
    request: BacktestScope
    # Only for failed runs.
    error_type: ErrorType | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class BacktestData(BaseModel):
    """The results of one league that the models could use."""

    league: str
    results: int
    latest_result_at: datetime
    # The same results give the same text in every database.
    fingerprint: str


class BacktestResults(BaseModel):
    method: str
    data: list[BacktestData]
    # Over all matches first, then for each league and season.
    performance: list[PerformanceItem]
    note: Literal[
        "A repeated run on the same matches only shows that the calculation is reproducible. "
        "It is not an independent validation."
    ]


class BacktestRunDetail(BacktestRunItem):
    # Only for completed runs.
    results: BacktestResults | None
