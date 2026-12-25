"""Answers about the form of a team."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.common import IsoMoment, StrictQuery
from app.schemas.matches import TeamName


class FormSummary(BaseModel):
    """The last known matches of a team. The averages are empty without matches."""

    matches: int
    wins: int
    draws: int
    losses: int
    average_points: float | None
    average_goals_for: float | None
    average_goals_against: float | None
    average_goal_difference: float | None


class FormMatch(BaseModel):
    """A match from the point of view of the team."""

    match_id: int
    kickoff_at: datetime
    kickoff_confirmed: bool
    venue: Literal["home", "away"]
    opponent: TeamName
    goals_for: int
    goals_against: int
    outcome: Literal["win", "draw", "loss"]


class TeamFormAnswer(BaseModel):
    team: TeamName
    # Only results already known at this moment are used.
    before: datetime
    overall: FormSummary
    # Only matches at home, and only matches away.
    home: FormSummary
    away: FormSummary
    # The matches of "overall", from the newest.
    recent_matches: list[FormMatch]
    # Known matches in the last year. With too few, the form says little about the team.
    relevant_matches: int
    cold_start: bool
    # Matches of the team before this moment whose result should be known by now, but is
    # not. When there are any, the form is not up to date.
    missing_results: int


class FormQuery(StrictQuery):
    before: Annotated[
        IsoMoment | None,
        Field(
            description="A moment with its time zone. Default: now",
            examples=["2026-01-31T15:00:00Z"],
        ),
    ] = None
