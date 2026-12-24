"""An invented league with random scores, for tests of features and models."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from app.features.matches import make_matches

START = datetime(2020, 8, 1, 15, 0, tzinfo=UTC)


def make_league(teams: int = 8, seasons: int = 3, seed: int = 1) -> pd.DataFrame:
    """Every season, each team hosts every other team once. Team 1 is the strongest.

    Several matches of a round start at the same time or overlap, as in reality.
    """
    random = np.random.default_rng(seed)
    strength = np.linspace(0.4, -0.4, teams)
    rows = []
    for season in range(seasons):
        pairs = [(home, away) for home in range(teams) for away in range(teams) if home != away]
        random.shuffle(pairs)
        day = START + timedelta(days=365 * season)
        busy: set[int] = set()
        for home, away in pairs:
            if home in busy or away in busy:
                day, busy = day + timedelta(days=4), set()
            difference = strength[home] - strength[away]
            rows.append(
                {
                    "match_id": len(rows) + 1,
                    "season": START.year + season,
                    "kickoff_at": day + timedelta(hours=float(len(busy) // 4)),
                    "home_team_id": home + 1,
                    "away_team_id": away + 1,
                    "home_goals": int(random.poisson(np.exp(0.35 + difference))),
                    "away_goals": int(random.poisson(np.exp(0.10 - difference))),
                }
            )
            busy |= {home, away}
    return make_matches(rows)


def change_unknown_results(matches: pd.DataFrame, cutoff: datetime) -> pd.DataFrame:
    """Give absurd scores to every match whose result was not known at the cutoff."""
    changed = matches.copy()
    unknown = changed["available_at"] > cutoff
    changed.loc[unknown, "home_goals"] = 0
    changed.loc[unknown, "away_goals"] = 9
    return changed
