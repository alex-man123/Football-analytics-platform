"""Features of each match, calculated only from results known before its kick-off."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, PositiveInt

from app.features.elo import EloSettings, replay
from app.features.matches import known_matches

STATISTICS = ["wins", "draws", "losses", "points", "goals_for", "goals_against", "goal_difference"]


class FeatureSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Number of recent matches in the rolling averages.
    form_matches: PositiveInt = 5
    venue_matches: PositiveInt = 5
    # Matches older than this say little about a team today.
    relevant_days: PositiveInt = 365
    # A team with fewer relevant matches than this is a cold start.
    minimum_matches: PositiveInt = 8


def build_features(
    matches: pd.DataFrame,
    results: pd.DataFrame,
    settings: FeatureSettings | None = None,
    elo_settings: EloSettings | None = None,
) -> pd.DataFrame:
    """Return one row of features for each match.

    The matches may be played or not: their own goals are never used. For each one,
    the function finds how many results were known at kick-off and uses only those.
    Averages are empty (NaN) when there is nothing to average.
    """
    settings = settings or FeatureSettings()
    results = results[results["home_goals"].notna()]
    team_log = make_team_log(results)
    kickoffs = to_numpy_time(matches["kickoff_at"])
    features = matches[["match_id", "season", "kickoff_at"]].reset_index(drop=True)

    for side, other_side in (("home", "away"), ("away", "home")):
        teams = matches[f"{side}_team_id"].to_numpy()
        form = rolling_means(team_log, teams, kickoffs, settings.form_matches)
        for name in STATISTICS:
            features[f"{side}_form_{name}"] = form[name]

        # The home team in its home matches, and the away team in its away matches.
        venue_log = team_log[team_log["venue"] == side]
        venue = rolling_means(venue_log, teams, kickoffs, settings.venue_matches)
        for name in ("points", "goals_for", "goals_against"):
            features[f"{side}_venue_{name}"] = venue[name]

        relevant = count_recent(team_log, teams, kickoffs, settings.relevant_days)
        features[f"{side}_relevant_matches"] = relevant
        features[f"{side}_cold_start"] = relevant < settings.minimum_matches

    features = features.join(league_averages(results, kickoffs, settings.relevant_days))
    return features.merge(
        elo_before_matches(matches, results, elo_settings or EloSettings()), on="match_id"
    )


@dataclass(frozen=True)
class TeamForm:
    """The last known matches of one team, from the oldest, as rows of the team log."""

    overall: pd.DataFrame
    home: pd.DataFrame
    away: pd.DataFrame
    relevant_matches: int
    cold_start: bool


def describe_form(
    results: pd.DataFrame,
    team_id: int,
    cutoff: datetime,
    settings: FeatureSettings | None = None,
) -> TeamForm:
    """Form of one team at a moment. It uses the same matches as build_features."""
    settings = settings or FeatureSettings()
    log = make_team_log(known_matches(results, cutoff))
    log = log[log["team_id"] == team_id]
    moment = to_numpy_time(pd.Series([cutoff]))
    relevant = int(count_recent(log, np.array([team_id]), moment, settings.relevant_days)[0])
    return TeamForm(
        overall=log.tail(settings.form_matches),
        home=log[log["venue"] == "home"].tail(settings.venue_matches),
        away=log[log["venue"] == "away"].tail(settings.venue_matches),
        relevant_matches=relevant,
        cold_start=relevant < settings.minimum_matches,
    )


def make_team_log(results: pd.DataFrame) -> pd.DataFrame:
    """Two rows for each match, one from the point of view of each team."""
    sides = []
    for side, other_side in (("home", "away"), ("away", "home")):
        goals_for = results[f"{side}_goals"].to_numpy(dtype=float)
        goals_against = results[f"{other_side}_goals"].to_numpy(dtype=float)
        wins, draws = goals_for > goals_against, goals_for == goals_against
        sides.append(
            pd.DataFrame(
                {
                    "match_id": results["match_id"].to_numpy(),
                    "team_id": results[f"{side}_team_id"].to_numpy(),
                    "venue": side,
                    "available_at": to_numpy_time(results["available_at"]),
                    "wins": wins.astype(float),
                    "draws": draws.astype(float),
                    "losses": (goals_for < goals_against).astype(float),
                    "points": 3.0 * wins + draws,
                    "goals_for": goals_for,
                    "goals_against": goals_against,
                    "goal_difference": goals_for - goals_against,
                }
            )
        )
    return pd.concat(sides, ignore_index=True).sort_values("available_at", ignore_index=True)


def rolling_means(
    team_log: pd.DataFrame, teams: np.ndarray, kickoffs: np.ndarray, window: int
) -> dict[str, np.ndarray]:
    """Average of each statistic over the last known matches of each team.

    With running totals, the sum of the last matches is one subtraction:
    total after k matches minus total after k - window matches.
    """
    means = np.full((len(teams), len(STATISTICS)), np.nan)
    for team_id in np.unique(teams):
        log = team_log[team_log["team_id"] == team_id]
        totals = np.vstack([np.zeros(len(STATISTICS)), log[STATISTICS].to_numpy().cumsum(axis=0)])
        rows = np.flatnonzero(teams == team_id)
        known = count_known(log, kickoffs[rows])
        first = np.maximum(known - window, 0)
        used = known - first
        has_history = used > 0
        sums = totals[known] - totals[first]
        means[rows[has_history]] = sums[has_history] / used[has_history, None]
    return {name: means[:, column] for column, name in enumerate(STATISTICS)}


def count_recent(
    team_log: pd.DataFrame, teams: np.ndarray, kickoffs: np.ndarray, days: int
) -> np.ndarray:
    """Number of known matches of each team in the last days before kick-off."""
    counts = np.zeros(len(teams), dtype=int)
    for team_id in np.unique(teams):
        log = team_log[team_log["team_id"] == team_id]
        rows = np.flatnonzero(teams == team_id)
        too_old = count_known(log, kickoffs[rows] - np.timedelta64(days, "D"))
        counts[rows] = count_known(log, kickoffs[rows]) - too_old
    return counts


def league_averages(results: pd.DataFrame, kickoffs: np.ndarray, days: int) -> pd.DataFrame:
    """Average goals in the league. The difference between them shows home advantage."""
    results = results.sort_values("available_at")
    goals = results[["home_goals", "away_goals"]].to_numpy(dtype=float)
    totals = np.vstack([np.zeros(2), goals.cumsum(axis=0)])
    known = count_known(results, kickoffs)
    first = count_known(results, kickoffs - np.timedelta64(days, "D"))
    used = known - first
    means = np.full((len(kickoffs), 2), np.nan)
    has_history = used > 0
    means[has_history] = (totals[known] - totals[first])[has_history] / used[has_history, None]
    return pd.DataFrame(means, columns=["league_home_goals", "league_away_goals"])


def elo_before_matches(
    matches: pd.DataFrame, results: pd.DataFrame, settings: EloSettings
) -> pd.DataFrame:
    """Elo ratings before each match, whether the match was played or not."""
    not_in_results = matches[~matches["match_id"].isin(results["match_id"])].copy()
    # These may contain goals that the caller did not give as known results.
    not_in_results[["home_goals", "away_goals"]] = pd.NA
    timeline = (
        pd.concat([results, not_in_results]) if len(not_in_results) else results
    ).sort_values(["kickoff_at", "match_id"], ignore_index=True)
    _, history = replay(timeline, settings)
    history["elo_difference"] = history["home_elo"] - history["away_elo"]
    return history.drop(columns="expected_home_score")


def count_known(log: pd.DataFrame, moments: np.ndarray) -> np.ndarray:
    """How many results of a sorted log were known at each moment."""
    return np.searchsorted(to_numpy_time(log["available_at"]), moments, side="right")


def to_numpy_time(times: pd.Series) -> np.ndarray:
    """UTC times as plain NumPy values, which are fast to compare."""
    if isinstance(times.dtype, pd.DatetimeTZDtype):
        times = times.dt.tz_convert("UTC").dt.tz_localize(None)
    return times.to_numpy(dtype="datetime64[us]")
