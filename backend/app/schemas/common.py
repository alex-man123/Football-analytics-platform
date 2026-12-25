"""Shapes shared by all endpoints: errors and pages."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    # The parameter with the problem, for example "limit".
    field: str
    message: str


class ErrorInfo(BaseModel):
    # Stable, for programs. The message is for people and may change.
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    """Every error of the API has this shape."""

    error: ErrorInfo


class StrictQuery(BaseModel):
    """Query parameters. A misspelled name is an error, instead of being ignored."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class PageQuery(StrictQuery):
    limit: Annotated[int, Field(ge=1, le=100, description="Items on a page")] = 20
    # The upper limit keeps the number inside what the database accepts.
    offset: Annotated[int, Field(ge=0, le=1_000_000, description="Items to skip")] = 0


class Page[Item](BaseModel):
    items: list[Item]
    # All items that match the filters, not only the ones on this page.
    total: int
    limit: int
    offset: int


# Lower-case words joined by hyphens, such as "premier-league".
LeagueCode = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=50)]
SeasonStartYear = Annotated[
    int, Field(ge=1900, le=2100, description="Year when the season starts: 2026 for 2026/27")
]
