"""Backtesting must be chronological, and decisions must never see the holdout."""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from app.evaluation import tuning
from app.evaluation.backtest import backtest, evaluate, market_losses, result_losses
from app.evaluation.splits import (
    EARLIER_SEASONS,
    HOLDOUT_SEASONS,
    SPLIT_SEASONS,
    TRAINING_SEASONS,
    VALIDATION_SEASONS,
    development_results,
    results_for,
)
from app.evaluation.tuning import Losses, choose, combinations, gain_per_league, measure
from app.features.matches import known_matches
from app.models import DatasetSplit
from app.predictions.base import PredictionModel
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel
from app.predictions.poisson import PoissonModel
from app.predictions.reference import ReferenceModel
from tests.league import START, make_league, make_league_with_promotion

MODELS = [ReferenceModel, EloModel, PoissonModel, DixonColesModel]


def in_seasons(results: pd.DataFrame, first: int) -> pd.DataFrame:
    """Move the invented league, which starts in 2020, to other seasons."""
    moved = results.copy()
    moved["season"] += first - START.year
    for column in ("kickoff_at", "available_at"):
        moved[column] += pd.Timedelta(days=365 * (first - START.year))
    return moved


# Splits


def test_splits_follow_the_specification() -> None:
    assert TRAINING_SEASONS == (2019, 2020, 2021, 2022)
    assert SPLIT_SEASONS == {DatasetSplit.VALIDATION: (2023,), DatasetSplit.HOLDOUT: (2024, 2025)}


def test_splits_do_not_overlap_and_are_in_order() -> None:
    assert max(TRAINING_SEASONS) < min(VALIDATION_SEASONS)
    assert max(VALIDATION_SEASONS) < min(HOLDOUT_SEASONS)
    assert set(EARLIER_SEASONS) <= set(TRAINING_SEASONS)


def test_later_seasons_are_removed() -> None:
    results = pd.DataFrame({"season": range(2019, 2027)})

    assert development_results(results)["season"].max() == 2023
    assert results_for(results, DatasetSplit.VALIDATION)["season"].max() == 2023
    # The current season never takes part in the evaluation.
    assert results_for(results, DatasetSplit.HOLDOUT)["season"].max() == 2025


# Backtest


class Spy(EloModel):
    """Remembers what the model could see at each training."""

    def __init__(self) -> None:
        super().__init__()
        self.trainings: list[tuple[datetime, int, pd.Timestamp]] = []

    def fit(self, results: pd.DataFrame, cutoff: datetime) -> None:
        super().fit(results, cutoff)
        known = known_matches(results, cutoff)
        self.trainings.append((cutoff, len(known), known["available_at"].max()))


def test_model_is_trained_again_with_a_growing_history() -> None:
    spy = Spy()
    predictions = backtest(make_league(), spy, [2022])

    cutoffs, sizes, newest = zip(*spy.trainings, strict=True)
    assert len(cutoffs) == predictions["kickoff_at"].dt.date.nunique()
    assert list(cutoffs) == sorted(cutoffs)
    assert list(sizes) == sorted(sizes)
    assert sizes[-1] > sizes[0]
    assert all(known <= cutoff for known, cutoff in zip(newest, cutoffs, strict=True))
    assert (predictions["cutoff"] <= predictions["kickoff_at"]).all()


@pytest.mark.parametrize("create", MODELS)
def test_later_results_do_not_change_earlier_predictions(create) -> None:
    results = make_league()
    changed = results.copy()
    moment = results["kickoff_at"][140].floor("D")
    later = changed["kickoff_at"] >= moment
    changed.loc[later, ["home_goals", "away_goals"]] = [0, 9]

    original = backtest(results, create(), [2022])
    other = backtest(changed, create(), [2022])

    # The predictions of the day itself are included: they must not see their own results.
    until = original["kickoff_at"] < moment + pd.Timedelta(days=1)
    columns = ["home", "draw", "away"]
    pd.testing.assert_frame_equal(original.loc[until, columns], other.loc[until, columns])
    assert not original.loc[~until, columns].equals(other.loc[~until, columns])


def test_every_match_of_the_chosen_seasons_is_predicted_once() -> None:
    results = make_league()
    predictions = backtest(results, ReferenceModel(), [2022])

    expected = results[results["season"] == 2022]
    assert predictions["match_id"].tolist() == expected["match_id"].tolist()
    assert predictions["home_goals"].tolist() == expected["home_goals"].tolist()


def test_empty_season_is_reported() -> None:
    with pytest.raises(ValueError, match="no results"):
        backtest(make_league(), ReferenceModel(), [2030])


@pytest.mark.parametrize("create", MODELS)
def test_probabilities_are_valid_for_every_match(create) -> None:
    predictions = backtest(make_league_with_promotion(), create(), [2022, 2023])
    outcome = predictions[["home", "draw", "away"]]

    assert np.isfinite(outcome).all(axis=None)
    assert ((outcome > 0) & (outcome < 1)).all(axis=None)
    np.testing.assert_allclose(outcome.sum(axis=1), 1, atol=1e-6)


def test_goalless_draws_are_evaluated() -> None:
    predictions = backtest(make_league(), PoissonModel(), [2022])
    goalless = predictions[(predictions["home_goals"] == 0) & (predictions["away_goals"] == 0)]

    assert len(goalless) > 0
    assert (goalless["result"] == 1).all()
    assert (goalless["score_probability"] == goalless["score_0_0"]).all()
    observed = evaluate(predictions)["exact_score"]["low_scores"]["0-0"]["observed"]
    assert observed == pytest.approx(len(goalless) / len(predictions))


def test_models_are_better_than_the_reference_when_teams_differ() -> None:
    results = make_league(seasons=4)
    losses = {
        create.name: result_losses(backtest(results, create(), [2022, 2023])).mean()
        for create in MODELS
    }

    assert max(losses["elo"], losses["poisson"], losses["dixon-coles"]) < losses["reference"]


def test_evaluation_covers_the_markets_of_each_model() -> None:
    results = make_league()
    goals = evaluate(backtest(results, DixonColesModel(), [2022]))
    elo = evaluate(backtest(results, EloModel(), [2022]))

    assert list(goals) == [
        "1x2",
        "over_under_0.5",
        "over_under_1.5",
        "over_under_2.5",
        "over_under_3.5",
        "both_teams_to_score",
        "exact_score",
    ]
    assert list(elo) == ["1x2"]


@pytest.mark.parametrize("model", [DixonColesModel(), EloModel()])
def test_losses_per_match_agree_with_the_metrics(model: PredictionModel) -> None:
    predictions = backtest(make_league(), model, [2022])
    metrics, losses = evaluate(predictions), market_losses(predictions)

    assert list(losses) == list(metrics)
    for market, values in losses.items():
        assert len(values) == len(predictions)
        assert values.mean() == pytest.approx(metrics[market]["log_loss"])


def test_every_goal_line_is_measured_against_its_own_total() -> None:
    """The observed share of matches over each line, counted here directly from the scores."""
    predictions = backtest(make_league(), DixonColesModel(), [2022])
    goals = predictions["home_goals"] + predictions["away_goals"]
    metrics = evaluate(predictions)

    for line in (0.5, 1.5, 2.5, 3.5):
        rows = metrics[f"over_under_{line}"]["calibration"]
        observed = sum(row["observed"] * row["count"] for row in rows) / len(predictions)
        assert observed == pytest.approx((goals > line).mean())


def test_backtest_is_reproducible() -> None:
    results = make_league()

    pd.testing.assert_frame_equal(
        backtest(results, DixonColesModel(), [2022]), backtest(results, DixonColesModel(), [2022])
    )


# Choice of settings


def test_tuning_refuses_holdout_seasons() -> None:
    results = in_seasons(make_league(seasons=5), first=2020)

    assert results["season"].max() == 2024
    with pytest.raises(ValueError, match="holdout"):
        measure("elo", [{"k_factor": 20}], {"test": results})


def test_measure_returns_one_loss_per_candidate_and_match(monkeypatch) -> None:
    monkeypatch.setattr(tuning.os, "cpu_count", lambda: 1)
    results = in_seasons(make_league(seasons=5), first=2019)

    losses = measure("elo", [{"k_factor": 20}, {"k_factor": 40}], {"a": results, "b": results})

    assert losses.values.shape == (2, 2 * 3 * 56)
    assert losses.matches["season"].unique().tolist() == [2021, 2022, 2023]
    expected = result_losses(backtest(results, EloModel(), [2023])).mean()
    assert losses.mean((2023,), "a")[0] == pytest.approx(expected)
    assert losses.values[0].tolist() != losses.values[1].tolist()


def test_starting_values_come_first_and_only_once() -> None:
    candidates = combinations({"a": [1, 2], "b": [3, 4]}, {"a": 2, "b": 3})

    assert candidates[0] == {"a": 2, "b": 3}
    assert len(candidates) == 4


@pytest.mark.parametrize(
    ("earlier", "validation", "chosen"),
    [
        ([1.0, 0.9, 0.8], [1.0, 0.8, 0.9], 1),  # Both are better: validation decides.
        ([1.0, 1.1, 0.9], [1.0, 0.5, 0.9], 2),  # 1 was lucky in a single season.
        ([1.0, 0.9, 0.9], [1.0, 1.1, 1.2], 0),  # Nothing helps: keep the starting values.
    ],
)
def test_new_settings_must_be_better_in_both_periods(
    earlier: list[float], validation: list[float], chosen: int
) -> None:
    assert choose(np.array(earlier), np.array(validation)) == chosen


def test_leagues_get_separate_settings_only_when_it_helps() -> None:
    matches = pd.DataFrame(
        {
            "match_id": range(400),
            "league": ["a"] * 200 + ["b"] * 200,
            "season": ([2021] * 100 + [2023] * 100) * 2,
        }
    )
    in_a = (matches["league"] == "a").to_numpy()
    noise = np.random.default_rng(1).normal(0, 0.05, (2, 400))
    # Candidate 0 suits league a, candidate 1 suits league b.
    different = np.array([np.where(in_a, 0.9, 1.1), np.where(in_a, 1.1, 0.9)]) + noise
    equal = np.array([np.full(400, 1.0), np.full(400, 1.0)]) + noise

    assert gain_per_league(Losses([{}, {}], different, matches))[1] > 0
    assert gain_per_league(Losses([{}, {}], equal, matches))[1] <= 0
