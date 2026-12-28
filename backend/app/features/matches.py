"""Load matches for modelling, and decide which results were known at a given moment."""

import hashlib
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.orm import Session

from app.models import League, Match, MatchStatus, Season, ValidationStatus

# A match lasts under two and a half hours. Three hours leaves a safe margin.
RESULT_DELAY = timedelta(hours=3)
# With an unknown kick-off time, the match may have been played at any hour of that day.
RESULT_DELAY_WITHOUT_TIME = timedelta(days=1) + RESULT_DELAY

COLUMNS = [
    "match_id",
    "season",
    "kickoff_at",
    "available_at",
    "home_team_id",
    "away_team_id",
    "home_goals",
    "away_goals",
]


def load_results(session: Session, league_code: str) -> pd.DataFrame:
    """Verified results of a league, in chronological order.

    Conflicts and unverified results are left out, so they can never reach a model.
    """
    return load(
        session,
        league_code,
        Match.status == MatchStatus.FINISHED,
        Match.validation_status == ValidationStatus.VERIFIED,
    )


def result_is_disputed() -> ColumnElement[bool]:
    """Condition for matches with a reported result that load_results leaves out.

    The import decides this, from the reports alone. Neither the date of the match nor the
    current time matters: the result may belong to a match that was moved to a later day.
    """
    return and_(
        Match.status == MatchStatus.FINISHED,
        Match.validation_status != ValidationStatus.VERIFIED,
    )


def load_fixtures(session: Session, league_code: str, after: datetime) -> pd.DataFrame:
    """Scheduled matches that start after a moment. Their goals are empty."""
    return load(
        session, league_code, Match.status == MatchStatus.SCHEDULED, Match.kickoff_at > after
    )


def load(session: Session, league_code: str, *conditions: object) -> pd.DataFrame:
    rows = session.execute(
        select(
            Match.id,
            Season.label,
            Match.kickoff_at,
            Match.kickoff_confirmed,
            Match.home_team_id,
            Match.away_team_id,
            Match.home_goals,
            Match.away_goals,
        )
        .join(Season, Match.season_id == Season.id)
        .join(League, Season.league_id == League.id)
        .where(League.code == league_code, *conditions)
    )
    return make_matches(
        [
            {
                "match_id": match_id,
                "season": int(label[:4]),  # "2023/24" -> 2023
                "kickoff_at": kickoff_at,
                "kickoff_confirmed": confirmed,
                "home_team_id": home_id,
                "away_team_id": away_id,
                "home_goals": home_goals,
                "away_goals": away_goals,
            }
            for match_id, label, kickoff_at, confirmed, home_id, away_id, home_goals, away_goals in rows
        ]
    )


def make_matches(rows: list[dict[str, object]]) -> pd.DataFrame:
    """Build the match table that every feature and model uses."""
    matches = pd.DataFrame(rows, columns=[*COLUMNS, "kickoff_confirmed"])
    matches["kickoff_at"] = pd.to_datetime(matches["kickoff_at"], utc=True)
    # Without this, a missing score would silently turn all goals into decimals.
    matches[["home_goals", "away_goals"]] = matches[["home_goals", "away_goals"]].astype("Int64")
    confirmed = matches["kickoff_confirmed"].ne(False)  # A missing value means confirmed.
    delay = confirmed.map({True: RESULT_DELAY, False: RESULT_DELAY_WITHOUT_TIME})
    matches["available_at"] = matches["kickoff_at"] + pd.to_timedelta(delay)
    return matches.sort_values(["kickoff_at", "match_id"], ignore_index=True)[COLUMNS]


def known_matches(matches: pd.DataFrame, cutoff: datetime) -> pd.DataFrame:
    """The results that were already known at the cutoff.

    This is the only way for a model to reach the past. It protects against leakage.
    """
    if cutoff.utcoffset() is None:
        raise ValueError("The cutoff must have a time zone")
    # notna, not a truth test: a goalless draw is a result.
    known = matches["home_goals"].notna() & (matches["available_at"] <= cutoff)
    return matches[known].reset_index(drop=True)


def results_fingerprint(known: pd.DataFrame) -> str:
    """A short text that changes whenever any of the known results changes.

    A new, corrected, withdrawn or moved match gives another fingerprint. The same results
    always give the same one, so a prediction can say exactly which results it is based on.
    """
    return hash_table(known[COLUMNS])


def portable_fingerprint(results: pd.DataFrame, team_names: dict[int, str]) -> str:
    """Like results_fingerprint, but the same in every database.

    IDs depend on the order in which a database was filled. So the names of the teams are
    used, and matches with the same kick-off are ordered by them.
    """
    plain = results[COLUMNS].drop(columns="match_id")
    for column in ("home_team_id", "away_team_id"):
        plain[column] = plain[column].map(team_names)
    return hash_table(plain.sort_values(["kickoff_at", "home_team_id", "away_team_id"]))


def hash_table(matches: pd.DataFrame) -> str:
    plain = matches.copy()
    for column in ("kickoff_at", "available_at"):
        # Whole microseconds do not depend on how pandas writes dates.
        plain[column] = plain[column].dt.tz_convert(None).astype("datetime64[us]").astype("int64")
    return hashlib.sha256(plain.to_csv(index=False, lineterminator="\n").encode()).hexdigest()
