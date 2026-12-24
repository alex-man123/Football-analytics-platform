"""Poisson goal model with an attack and a defence strength for each team.

    expected home goals = exp(base + home advantage + attack[home] + defence[away])
    expected away goals = exp(base + attack[away] + defence[home])

Strengths are relative to the league: 0 is an average team. A positive defence value
means that the team concedes more than average.

The strengths are the ones that make the observed scores most likely. A penalty pulls
them towards 0, so a team with few matches stays close to the league average instead of
getting an extreme value. Teams that were recently promoted or relegated can be pulled
towards their own average instead, because they are usually weaker than the league average.

dixon_coles.py extends this model with a correction for low scores.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from scipy.optimize import minimize

from app.features.matches import known_matches
from app.predictions.base import (
    ColdStartSettings,
    Fixture,
    InsufficientDataError,
    MatchPrediction,
    TeamHistory,
    check_no_leakage,
)
from app.predictions.low_scores import RHO_LIMIT, LowScoreLikelihood, rho_range
from app.predictions.markets import goal_markets, outcome_probabilities
from app.predictions.score_matrix import ScoreMatrixSettings, build_score_matrix

# Parameters that do not belong to one team: base, home advantage, rho, and the average
# attack and defence of newcomers.
SHARED = 5
# A very weak pull of the newcomer average towards 0. It matters only without newcomers.
NEWCOMER_WEIGHT = 1.0


class PoissonSettings(BaseModel):
    """The defaults are the starting values of version 1.0.0. See tuned.py for the tuned ones."""

    model_config = ConfigDict(frozen=True)

    # Older matches are ignored, because teams change.
    training_days: PositiveInt = 730
    # Strength of the pull towards the average. It has about the same effect as this
    # many goals scored exactly at the average rate.
    average_team_weight: float = Field(default=10, gt=0)
    # After this many days, a match counts half as much. None gives all matches equal weight.
    half_life_days: PositiveInt | None = None
    # What to expect from a team that was not in the league all the time:
    # "average" = like the league average, "learned" = like earlier teams of this kind.
    newcomer_strength: Literal["average", "learned"] = "average"
    minimum_training_matches: PositiveInt = 100
    cold_start: ColdStartSettings = ColdStartSettings()
    score_matrix: ScoreMatrixSettings = ScoreMatrixSettings()


@dataclass(frozen=True)
class Strengths:
    base: float
    home_advantage: float
    # Team ID -> strength. A missing team gets the newcomer strength.
    attack: dict[int, float]
    defence: dict[int, float]
    # 0 means like the league average.
    newcomer_attack: float = 0.0
    newcomer_defence: float = 0.0
    # Dixon-Coles correction. 0 means none.
    rho: float = 0.0

    def expected_goals(self, home_id: int, away_id: int) -> tuple[float, float]:
        home = self.base + self.home_advantage + self.attack_of(home_id) + self.defence_of(away_id)
        away = self.base + self.attack_of(away_id) + self.defence_of(home_id)
        return float(np.exp(home)), float(np.exp(away))

    def attack_of(self, team_id: int) -> float:
        return self.attack.get(team_id, self.newcomer_attack)

    def defence_of(self, team_id: int) -> float:
        return self.defence.get(team_id, self.newcomer_defence)


class PoissonModel:
    name = "poisson"
    corrects_low_scores = False

    def __init__(self, settings: PoissonSettings | None = None, version: str = "1.0.0") -> None:
        self.settings = settings or PoissonSettings()
        self.version = version
        self._cutoff: datetime | None = None
        self._strengths: Strengths
        self._history: TeamHistory
        self._training_matches = 0

    @property
    def configuration(self) -> dict[str, Any]:
        return self.settings.model_dump(mode="json")

    def fit(self, results: pd.DataFrame, cutoff: datetime) -> None:
        known = known_matches(results, cutoff)
        oldest = cutoff - timedelta(days=self.settings.training_days)
        training = known[known["available_at"] > oldest]
        if len(training) < self.settings.minimum_training_matches:
            raise InsufficientDataError(
                f"Poisson needs {self.settings.minimum_training_matches} results, "
                f"found {len(training)}"
            )
        learns_newcomers = self.settings.newcomer_strength == "learned"
        self._strengths = estimate_strengths(
            training,
            self.settings.average_team_weight,
            weights=match_weights(training, cutoff, self.settings.half_life_days),
            newcomer_teams=newcomers(known, training) if learns_newcomers else frozenset(),
            with_low_scores=self.corrects_low_scores,
        )
        self._history = TeamHistory(known, cutoff, self.settings.cold_start)
        self._training_matches = len(training)
        self._cutoff = cutoff

    def predict(self, fixture: Fixture) -> MatchPrediction:
        cutoff = check_no_leakage(fixture, self._cutoff)
        home_goals, away_goals = self._strengths.expected_goals(
            fixture.home_team_id, fixture.away_team_id
        )
        relevant_matches, warnings = self._history.describe(fixture)
        low_confidence = bool(warnings)
        rho = self._strengths.rho
        lowest, highest = rho_range(home_goals, away_goals)
        if not lowest <= rho <= highest:
            warnings.append(f"low_score_correction_limited: rho {rho:.3f} is not valid here")
            rho = min(max(rho, lowest), highest)
        matrix = build_score_matrix(home_goals, away_goals, self.settings.score_matrix, rho)
        return MatchPrediction(
            match_id=fixture.match_id,
            model_name=self.name,
            model_version=self.version,
            data_cutoff_at=cutoff,
            outcome=outcome_probabilities(
                matrix.probabilities, self.settings.score_matrix.probability_sum_tolerance
            ),
            home_expected_goals=home_goals,
            away_expected_goals=away_goals,
            markets=goal_markets(matrix.probabilities),
            confidence="reduced" if low_confidence else "normal",
            diagnostics={
                **({"rho": rho} if self.corrects_low_scores else {}),
                "initial_tail_mass": matrix.initial_tail_mass,
                "tail_mass": matrix.tail_mass,
                "max_goals": matrix.max_goals,
                "relevant_matches": relevant_matches,
                "training_matches": self._training_matches,
            },
            warnings=(*warnings, *matrix.warnings),
        )


def newcomers(known: pd.DataFrame, training: pd.DataFrame) -> frozenset[int]:
    """Teams that missed at least one finished season of the training window.

    These are the teams that were promoted or relegated. A season counts only when it is
    finished. Otherwise, after the first match of a season, all teams that have not
    played yet would look absent.
    """
    pairs = known[known["season"] >= training["season"].min()]
    teams_by_season = {
        season: set(matches["home_team_id"]) | set(matches["away_team_id"])
        for season, matches in pairs.groupby("season")
    }
    latest = max(teams_by_season)
    match_counts = pairs["season"].value_counts()
    finished = [
        teams
        for season, teams in teams_by_season.items()
        if season < latest or match_counts[season] == len(teams) * (len(teams) - 1)
    ]
    everyone = set(training["home_team_id"]) | set(training["away_team_id"])
    established = everyone.intersection(*finished)
    return frozenset(int(team) for team in everyone - established)


def match_weights(training: pd.DataFrame, cutoff: datetime, half_life_days: int | None) -> np.ndarray:
    """Weight of each match: 1 today, one half after one half-life, one quarter after two."""
    if half_life_days is None:
        return np.ones(len(training))
    age = (cutoff - training["kickoff_at"]) / timedelta(days=1)
    return np.power(0.5, age.to_numpy(dtype=float) / half_life_days)


def estimate_strengths(
    training: pd.DataFrame,
    average_team_weight: float,
    weights: np.ndarray | None = None,
    newcomer_teams: frozenset[int] = frozenset(),
    with_low_scores: bool = False,
) -> Strengths:
    """Find the most likely strengths, given the scores and the pull towards the average.

    With newcomer_teams, these teams are pulled towards their own average instead of the
    league average. That average is estimated from the same matches.
    """
    teams = np.unique(training[["home_team_id", "away_team_id"]].to_numpy())
    count = len(teams)
    # Replace team IDs with positions 0, 1, 2... in the list of parameters.
    home = np.searchsorted(teams, training["home_team_id"].to_numpy())
    away = np.searchsorted(teams, training["away_team_id"].to_numpy())
    home_goals = training["home_goals"].to_numpy(dtype=float)
    away_goals = training["away_goals"].to_numpy(dtype=float)
    if home_goals.sum() == 0 or away_goals.sum() == 0:
        raise InsufficientDataError("The training matches need home goals and away goals")
    weights = np.ones(len(training)) if weights is None else weights
    is_newcomer = np.isin(teams, list(newcomer_teams)).astype(float)
    low_scores = LowScoreLikelihood(home_goals, away_goals) if with_low_scores else None

    def loss_and_gradient(parameters: np.ndarray) -> tuple[float, np.ndarray]:
        """How badly the parameters explain the scores, and which way to change them."""
        base, advantage, rho, newcomer_attack, newcomer_defence = parameters[:SHARED]
        # A strength is the average of the group plus the difference of this team.
        attack_difference = parameters[SHARED : SHARED + count]
        defence_difference = parameters[SHARED + count :]
        attack = newcomer_attack * is_newcomer + attack_difference
        defence = newcomer_defence * is_newcomer + defence_difference
        log_home = base + advantage + attack[home] + defence[away]
        log_away = base + attack[away] + defence[home]
        expected_home, expected_away = np.exp(log_home), np.exp(log_away)

        # Negative Poisson log-likelihood, without the part that never changes.
        loss = weights @ (expected_home - home_goals * log_home)
        loss += weights @ (expected_away - away_goals * log_away)
        # Its derivative is simply expected goals minus observed goals.
        home_error, away_error = expected_home - home_goals, expected_away - away_goals
        rho_gradient = 0.0
        if low_scores is not None:
            extra, by_home, by_away, by_rho = low_scores.loss_and_gradients(
                expected_home, expected_away, rho
            )
            loss += weights @ extra
            home_error, away_error = home_error + by_home, away_error + by_away
            rho_gradient = weights @ by_rho
        home_error, away_error = weights * home_error, weights * away_error

        loss += average_team_weight / 2 * (attack_difference @ attack_difference)
        loss += average_team_weight / 2 * (defence_difference @ defence_difference)
        loss += NEWCOMER_WEIGHT / 2 * (newcomer_attack**2 + newcomer_defence**2)

        by_attack = np.bincount(home, home_error, count) + np.bincount(away, away_error, count)
        by_defence = np.bincount(away, home_error, count) + np.bincount(home, away_error, count)
        gradient = np.concatenate(
            [
                [
                    home_error.sum() + away_error.sum(),
                    home_error.sum(),
                    rho_gradient,
                    by_attack @ is_newcomer + NEWCOMER_WEIGHT * newcomer_attack,
                    by_defence @ is_newcomer + NEWCOMER_WEIGHT * newcomer_defence,
                ],
                by_attack + average_team_weight * attack_difference,
                by_defence + average_team_weight * defence_difference,
            ]
        )
        return float(loss), gradient

    start = np.zeros(SHARED + 2 * count)
    start[0] = np.log(away_goals.mean())
    start[1] = np.log(home_goals.mean() / away_goals.mean())
    # Equal limits switch off a parameter that this model does not use.
    limits: list[tuple[float | None, float | None]] = [(None, None)] * len(start)
    limits[2] = (-RHO_LIMIT, RHO_LIMIT) if with_low_scores else (0, 0)
    if not is_newcomer.any():
        limits[3] = limits[4] = (0, 0)
    result = minimize(
        loss_and_gradient,
        start,
        jac=True,
        method="L-BFGS-B",
        bounds=limits,
        options={"ftol": 1e-13, "gtol": 1e-7, "maxiter": 1000},
    )
    # At the lowest point the gradient is zero, except for a parameter at its limit.
    # Check that instead of the message from the optimiser.
    at_limit = np.array([value in limit for value, limit in zip(result.x, limits, strict=True)])
    if not np.isfinite(result.x).all() or np.abs(result.jac[~at_limit]).max() > 1e-2:
        raise RuntimeError(f"The goal model did not converge: {result.message}")

    base, advantage, rho, newcomer_attack, newcomer_defence = result.x[:SHARED].tolist()
    attack = newcomer_attack * is_newcomer + result.x[SHARED : SHARED + count]
    defence = newcomer_defence * is_newcomer + result.x[SHARED + count :]
    names = [int(team) for team in teams]
    return Strengths(
        base=base,
        home_advantage=advantage,
        attack=dict(zip(names, attack.tolist(), strict=True)),
        defence=dict(zip(names, defence.tolist(), strict=True)),
        newcomer_attack=newcomer_attack,
        newcomer_defence=newcomer_defence,
        rho=rho,
    )
