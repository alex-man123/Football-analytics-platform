"""An invented league with random scores, for tests of features and models."""

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.matches import make_matches
from app.models import DataSource, League, Match, MatchStatus, Season, Team, ValidationStatus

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


def make_league_with_promotion(seasons: int = 4, seed: int = 1) -> pd.DataFrame:
    """Like make_league, but the weakest team is replaced by a new one every season.

    The weakest team is number 8 in the first season, then 9, 10 and so on.
    """
    matches = make_league(seasons=seasons, seed=seed)
    replacement = 8 + matches["season"] - START.year
    for column in ("home_team_id", "away_team_id"):
        matches[column] = matches[column].mask(matches[column] == 8, replacement)
    return matches


def save_league(session: Session, code: str) -> datetime:
    """Save an invented league whose last ten matches have not been played.

    Return the moment just before the first of them.
    """
    matches = make_league()
    source = session.scalars(select(DataSource).where(DataSource.code == "test-source")).first()
    source = source or DataSource(code="test-source", name="Test")
    league = League(code=code, name=f"League {code}", country="Testland")
    teams = {
        number: Team(name=f"Team {number} of {code}", country="Testland") for number in range(1, 9)
    }
    session.add_all([source, league, *teams.values()])
    session.flush()
    seasons = {
        year: Season(
            league_id=league.id,
            label=f"{year}/{year - 1999}",
            start_date=date(year, 8, 1),
            end_date=date(year + 1, 5, 31),
        )
        for year in (2020, 2021, 2022)
    }
    session.add_all(seasons.values())
    session.flush()
    for position, row in enumerate(matches.itertuples()):
        played = position < len(matches) - 10
        session.add(
            Match(
                season_id=seasons[row.season].id,
                home_team_id=teams[row.home_team_id].id,
                away_team_id=teams[row.away_team_id].id,
                kickoff_at=row.kickoff_at.to_pydatetime(),
                status=MatchStatus.FINISHED if played else MatchStatus.SCHEDULED,
                home_goals=int(row.home_goals) if played else None,
                away_goals=int(row.away_goals) if played else None,
                validation_status=ValidationStatus.VERIFIED if played else ValidationStatus.PENDING,
                data_source_id=source.id,
            )
        )
    session.flush()
    return matches["kickoff_at"].iloc[-10].to_pydatetime() - timedelta(minutes=1)


def save_results(session: Session, code: str, matches: pd.DataFrame) -> None:
    """Save an invented league in which every match was played."""
    source = session.scalars(select(DataSource).where(DataSource.code == "test-source")).first()
    source = source or DataSource(code="test-source", name="Test")
    league = League(code=code, name=f"League {code}", country="Testland")
    teams = {
        number: Team(name=f"Team {number} of {code}", country="Testland")
        for number in sorted(set(matches["home_team_id"]))
    }
    session.add_all([source, league, *teams.values()])
    session.flush()
    seasons = {
        year: Season(
            league_id=league.id,
            label=f"{year}/{year - 1999}",
            start_date=date(year, 8, 1),
            end_date=date(year + 1, 7, 31),
        )
        for year in matches["season"].unique().tolist()
    }
    session.add_all(seasons.values())
    session.flush()
    session.add_all(
        Match(
            season_id=seasons[row.season].id,
            home_team_id=teams[row.home_team_id].id,
            away_team_id=teams[row.away_team_id].id,
            kickoff_at=row.kickoff_at.to_pydatetime(),
            status=MatchStatus.FINISHED,
            home_goals=int(row.home_goals),
            away_goals=int(row.away_goals),
            validation_status=ValidationStatus.VERIFIED,
            data_source_id=source.id,
        )
        for row in matches.itertuples()
    )
    session.flush()
