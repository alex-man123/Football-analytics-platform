"""Replay past seasons as if every match still had to be predicted.

Before each match day the model is trained again, with every result known at the first
kick-off of that day. So the training data grows as the season goes on (an expanding
window), and no prediction can see its own result or a later one.
"""

from collections.abc import Iterable

import numpy as np
import pandas as pd

from app.evaluation.metrics import event_metrics, log_losses, outcome_metrics
from app.predictions.base import MatchPrediction, PredictionModel
from app.predictions.markets import GOAL_LINES
from app.predictions.service import make_fixtures

OUTCOMES = ["home", "draw", "away"]
LOW_SCORES = [(0, 0), (1, 0), (0, 1), (1, 1)]


def backtest(
    results: pd.DataFrame, model: PredictionModel, seasons: Iterable[int]
) -> pd.DataFrame:
    """One row per match of the seasons, with its probabilities and its real score."""
    targets = results[results["season"].isin(list(seasons)) & results["home_goals"].notna()]
    if targets.empty:
        raise ValueError("There are no results in the seasons to evaluate")
    rows = []
    # Grouping by date and not by matchweek number: postponed matches keep their number.
    for _, day in targets.groupby(targets["kickoff_at"].dt.floor("D")):
        cutoff = day["kickoff_at"].min().to_pydatetime()
        model.fit(results, cutoff)
        # A fixture has no score. The score is added only after the prediction.
        predictions = [model.predict(fixture) for fixture in make_fixtures(day)]
        rows += [
            describe(prediction, int(match.home_goals), int(match.away_goals))
            for prediction, match in zip(predictions, day.itertuples(), strict=True)
        ]
    matches = targets[["match_id", "season", "kickoff_at", "home_team_id", "away_team_id"]]
    return matches.reset_index(drop=True).merge(
        pd.DataFrame(rows), on="match_id", validate="one_to_one"
    )


def describe(prediction: MatchPrediction, home_goals: int, away_goals: int) -> dict[str, object]:
    result = 0 if home_goals > away_goals else 1 if home_goals == away_goals else 2
    row = {
        "match_id": prediction.match_id,
        "cutoff": prediction.data_cutoff_at,
        "home_goals": home_goals,
        "away_goals": away_goals,
        "result": result,
        **{name: getattr(prediction.outcome, name) for name in OUTCOMES},
        "reduced_confidence": prediction.confidence == "reduced",
    }
    if prediction.markets is not None:
        markets = prediction.markets
        scores = {(item.home, item.away): item.probability for item in markets.exact_scores}
        row |= {
            "home_expected": prediction.home_expected_goals,
            "away_expected": prediction.away_expected_goals,
            **{over_column(item.line): item.over for item in markets.over_under},
            "both_score": markets.both_teams_to_score.yes,
            "score_probability": scores.get((home_goals, away_goals), 0.0),
            "top_score": (markets.exact_scores[0].home, markets.exact_scores[0].away)
            == (home_goals, away_goals),
            **{f"score_{home}_{away}": scores[home, away] for home, away in LOW_SCORES},
        }
    return row


def over_column(line: float) -> str:
    """2.5 -> "over_2_5"."""
    return f"over_{line}".replace(".", "_")


def result_losses(predictions: pd.DataFrame) -> np.ndarray:
    """1X2 Log Loss of each match."""
    probabilities = predictions[OUTCOMES].to_numpy()
    return log_losses(probabilities[np.arange(len(predictions)), predictions["result"]])


def evaluate(predictions: pd.DataFrame) -> dict[str, dict[str, object]]:
    """Metrics of every market that the model predicts."""
    markets = {
        "1x2": outcome_metrics(
            predictions[OUTCOMES].to_numpy(), predictions["result"].to_numpy(dtype=int)
        )
    }
    if "score_probability" in predictions:
        home, away = predictions["home_goals"].to_numpy(), predictions["away_goals"].to_numpy()
        for line in GOAL_LINES:
            markets[f"over_under_{line}"] = event_metrics(
                predictions[over_column(line)].to_numpy(), home + away > line
            )
        markets["both_teams_to_score"] = event_metrics(
            predictions["both_score"].to_numpy(), (home > 0) & (away > 0)
        )
        markets["exact_score"] = {
            "log_loss": float(log_losses(predictions["score_probability"].to_numpy()).mean()),
            "accuracy": float(predictions["top_score"].mean()),
            "expected_goals_per_match": float(
                (predictions["home_expected"] + predictions["away_expected"]).mean()
            ),
            "goals_per_match": float((home + away).mean()),
            "low_scores": {
                f"{low_home}-{low_away}": {
                    "predicted": float(predictions[f"score_{low_home}_{low_away}"].mean()),
                    "observed": float(((home == low_home) & (away == low_away)).mean()),
                }
                for low_home, low_away in LOW_SCORES
            },
        }
    return markets


def market_losses(predictions: pd.DataFrame) -> dict[str, np.ndarray]:
    """Log Loss of each match in every market, to compare models match by match."""
    losses = {"1x2": result_losses(predictions)}
    if "score_probability" in predictions:
        home, away = predictions["home_goals"].to_numpy(), predictions["away_goals"].to_numpy()
        events = {
            **{
                f"over_under_{line}": (over_column(line), home + away > line)
                for line in GOAL_LINES
            },
            "both_teams_to_score": ("both_score", (home > 0) & (away > 0)),
        }
        for market, (column, happened) in events.items():
            probability = predictions[column].to_numpy()
            losses[market] = log_losses(np.where(happened, probability, 1 - probability))
        losses["exact_score"] = log_losses(predictions["score_probability"].to_numpy())
    return losses
