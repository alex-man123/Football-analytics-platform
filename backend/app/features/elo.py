"""Elo ratings: one number for the strength of a team, updated after every match."""

import heapq
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field


class EloSettings(BaseModel):
    """The defaults are starting values from common practice. See predictions/tuned.py."""

    model_config = ConfigDict(frozen=True)

    # All teams start here in the first season. It is also the average of the league.
    initial_rating: float = 1500
    # The largest possible change after one match.
    k_factor: float = Field(default=20, gt=0)
    # Rating points added to the home team when the expected result is calculated.
    home_advantage: float = 60
    # Between seasons, ratings move this far back towards the average.
    season_regression: float = Field(default=0.25, ge=0, le=1)
    # Rating of a team that was not in the league in the previous season:
    # "history" = its own old rating, or the average if it never played here
    # "average" = the average of the league
    # "bottom_three" = the average of the three weakest teams of the previous season
    # "bottom_quarter" = the same for the weakest 25% of the teams
    # "offset" = the average of the league plus promoted_offset
    promoted_strategy: Literal[
        "history", "average", "bottom_three", "bottom_quarter", "offset"
    ] = "history"
    promoted_offset: float = Field(default=0, le=0)


def expected_score(rating_difference: float) -> float:
    """Expected points of a team: 1 for a win, 0.5 for a draw, 0 for a defeat."""
    return 1 / (1 + 10 ** (-rating_difference / 400))


@dataclass
class EloRatings:
    settings: EloSettings
    # Team ID -> (rating, the season in which it was last updated).
    saved: dict[int, tuple[float, int]] = field(default_factory=dict)
    # Season -> rating of its promoted teams. It is kept from the first match, because
    # the ratings of the previous season are replaced one by one after that.
    promoted: dict[int, float] = field(default_factory=dict)

    def rating(self, team_id: int, season: int) -> float:
        """Rating of a team in a season, after the regression for each new season."""
        average = self.settings.initial_rating
        if self.settings.promoted_strategy != "history" and self.is_promoted(team_id, season):
            return self.promoted_rating(season)
        if team_id not in self.saved:
            return average
        rating, last_season = self.saved[team_id]
        kept = (1 - self.settings.season_regression) ** max(season - last_season, 0)
        return average + (rating - average) * kept

    def is_promoted(self, team_id: int, season: int) -> bool:
        """True for a team that did not play in this season yet, nor in the previous one."""
        return team_id not in self.saved or self.saved[team_id][1] < season - 1

    def promoted_rating(self, season: int) -> float:
        if season in self.promoted:
            return self.promoted[season]
        average = self.settings.initial_rating
        previous = sorted(
            self.rating(team_id, season)
            for team_id, (_, last_season) in self.saved.items()
            if last_season == season - 1
        )
        # Nobody is promoted in the first season of the data.
        if not previous or self.settings.promoted_strategy == "average":
            return average
        if self.settings.promoted_strategy == "offset":
            return average + self.settings.promoted_offset
        weakest = 3 if self.settings.promoted_strategy == "bottom_three" else len(previous) // 4
        return float(np.mean(previous[: max(weakest, 1)]))

    def expected_home_score(self, home_id: int, away_id: int, season: int) -> float:
        difference = self.rating(home_id, season) - self.rating(away_id, season)
        return expected_score(difference + self.settings.home_advantage)

    def change(self, team_id: int, season: int, points: float) -> None:
        if season not in self.promoted:
            self.promoted[season] = self.promoted_rating(season)
        self.saved[team_id] = (self.rating(team_id, season) + points, season)


def replay(matches: pd.DataFrame, settings: EloSettings) -> tuple[EloRatings, pd.DataFrame]:
    """Go through the matches in order and update the ratings after each result.

    Returns the final ratings, and for each match the ratings before its kick-off.
    Matches without a result get ratings but change nothing.

    This is a loop because each rating depends on the previous one.
    """
    ratings = EloRatings(settings)
    before = np.zeros((len(matches), 3))
    # Results wait here until the moment they become known.
    waiting: list[tuple[pd.Timestamp, int, int, int, int, float]] = []

    def apply_results(until: pd.Timestamp | None) -> None:
        while waiting and (until is None or waiting[0][0] <= until):
            _, _, home_id, away_id, season, points = heapq.heappop(waiting)
            # What one team wins, the other loses, so the average stays the same.
            ratings.change(home_id, season, points)
            ratings.change(away_id, season, -points)

    if not matches["kickoff_at"].is_monotonic_increasing:
        raise ValueError("Matches must be in chronological order")
    for position, match in enumerate(matches.itertuples(index=False)):
        apply_results(until=match.kickoff_at)
        home_id, away_id, season = match.home_team_id, match.away_team_id, match.season
        expected = ratings.expected_home_score(home_id, away_id, season)
        before[position] = (
            ratings.rating(home_id, season),
            ratings.rating(away_id, season),
            expected,
        )
        if not pd.isna(match.home_goals):
            result = actual_score(match.home_goals, match.away_goals)
            points = settings.k_factor * (result - expected)
            heapq.heappush(
                waiting, (match.available_at, position, home_id, away_id, season, points)
            )
    apply_results(until=None)

    columns = ["home_elo", "away_elo", "expected_home_score"]
    history = pd.DataFrame(before, columns=columns)
    history.insert(0, "match_id", matches["match_id"].to_numpy())
    return ratings, history


def actual_score(home_goals: int, away_goals: int) -> float:
    if home_goals == away_goals:
        return 0.5
    return 1.0 if home_goals > away_goals else 0.0
