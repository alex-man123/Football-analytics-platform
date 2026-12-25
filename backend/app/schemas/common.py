"""Shapes shared by all endpoints: errors and pages."""

import re
from datetime import UTC, date, datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_core import PydanticCustomError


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

# The largest number that fits in an ID column.
RecordId = Annotated[int, Field(ge=1, le=2_147_483_647)]


def check_iso_format(value: object) -> object:
    # Pydantic would also accept a number of seconds, so "2026" would mean a day in 1970.
    if isinstance(value, str) and not re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise PydanticCustomError("iso_format", "Use the ISO 8601 format, such as 2026-12-25")
    return value


# The limits keep the values inside what the database and pandas accept.
IsoDate = Annotated[
    date, Field(ge=date(1900, 1, 1), le=date(2100, 12, 31)), BeforeValidator(check_iso_format)
]
IsoMoment = Annotated[
    AwareDatetime,
    Field(ge=datetime(1900, 1, 1, tzinfo=UTC), le=datetime(2100, 12, 31, tzinfo=UTC)),
    BeforeValidator(check_iso_format),
]
