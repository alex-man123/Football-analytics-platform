"""Answers about the models and how well they did on past seasons."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import DatasetSplit
from app.schemas.common import LeagueCode, SeasonStartYear, StrictQuery

# - main: shown first. It covers every market, but is not clearly better than the others.
# - comparison: also in use, to compare with.
# - earlier_version: before the settings were tuned.
# - reference: only counts how often each result happens. A useful model must beat it.
ModelRole = Literal["main", "comparison", "earlier_version", "reference"]
Market = Literal[
    "1x2",
    "over_under_0.5",
    "over_under_1.5",
    "over_under_2.5",
    "over_under_3.5",
    "both_teams_to_score",
    "exact_score",
]


class ModelName(BaseModel):
    name: str
    version: str
    role: ModelRole


class ModelItem(ModelName):
    configuration: dict[str, Any]
    # How it learns, and which seasons influenced its settings.
    training_info: dict[str, Any] | None
    created_at: datetime


class Comparison(BaseModel):
    """Difference in Log Loss from another model on the same matches. Negative is better."""

    # The other model.
    model: str
    version: str
    difference: float
    # 95% interval.
    low: float
    high: float
    # "not_clear" when the interval contains zero: the data cannot tell them apart.
    verdict: Literal["better", "not_clear", "worse"]


class PerformanceItem(BaseModel):
    model: ModelName
    split: DatasetSplit
    market: Market
    # Both are missing when the result covers all leagues and seasons of the split.
    league: str | None
    season: str | None
    period_start: date
    period_end: date
    sample_size: int
    metrics: dict[str, Any]
    # Only for the results that cover everything. One season is too short for a verdict.
    comparisons: list[Comparison]
    limitations: str | None


class PerformanceQuery(StrictQuery):
    """Without league and season, only the results over all matches are given."""

    split: DatasetSplit = Field(
        DatasetSplit.HOLDOUT,
        description="holdout: seasons that never influenced the models. "
        "validation: the season used to choose the settings, so it can look too good",
    )
    league: LeagueCode | None = None
    season: SeasonStartYear | None = None
    market: Market | None = None
