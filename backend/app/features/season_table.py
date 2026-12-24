"""League table of one season, at any moment, and checks that its numbers add up."""

from datetime import datetime

import pandas as pd

from app.features.matches import known_matches
from app.features.team_form import make_team_log

COLUMNS = ["played", "wins", "draws", "losses", "goals_for", "goals_against"]


def season_table(results: pd.DataFrame, season: int, cutoff: datetime) -> pd.DataFrame:
    """Table with the results known at the cutoff, never the final table by accident.

    Order: points, goal difference, goals scored. Leagues also use other rules for equal
    teams, and may deduct points as a penalty. Neither is known here.
    """
    known = known_matches(results, cutoff)
    log = make_team_log(known[known["season"] == season])
    table = log.groupby("team_id")[COLUMNS[1:]].sum().astype(int)
    table.insert(0, "played", log.groupby("team_id").size())
    table["goal_difference"] = table["goals_for"] - table["goals_against"]
    table["points"] = 3 * table["wins"] + table["draws"]
    return table.sort_values(["points", "goal_difference", "goals_for"], ascending=False)


def find_table_problems(table: pd.DataFrame, complete: bool) -> list[str]:
    """Check rules that every league table must respect, whatever the results were."""
    problems = []
    if (table[["wins", "draws", "losses"]].sum(axis=1) != table["played"]).any():
        problems.append("wins, draws and losses do not add up to matches played")
    if table["wins"].sum() != table["losses"].sum():
        problems.append("the league has a different number of wins and losses")
    if table["draws"].sum() % 2:
        problems.append("the league has an odd number of draws")
    if table["goals_for"].sum() != table["goals_against"].sum():
        problems.append("goals scored and goals conceded are different")
    if table["goal_difference"].sum() != 0:
        problems.append("goal differences do not add up to zero")
    if complete and (table["played"] != 2 * (len(table) - 1)).any():
        problems.append("some teams did not play every opponent twice")
    return problems
