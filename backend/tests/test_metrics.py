"""Metrics compared with values calculated by hand."""

import math

import numpy as np
import pytest

from app.evaluation.metrics import (
    calibration_error,
    calibration_table,
    compare_losses,
    event_metrics,
    log_losses,
    mean_interval,
    outcome_metrics,
)

PROBABILITIES = np.array([[0.5, 0.3, 0.2], [0.2, 0.3, 0.5], [0.6, 0.3, 0.1], [0.1, 0.2, 0.7]])
RESULTS = np.array([0, 1, 0, 2])


def test_log_loss_and_brier_score() -> None:
    metrics = outcome_metrics(PROBABILITIES, RESULTS)

    expected = -(math.log(0.5) + math.log(0.3) + math.log(0.6) + math.log(0.7)) / 4
    assert metrics["log_loss"] == pytest.approx(expected)
    # (0.25 + 0.09 + 0.04), (0.04 + 0.49 + 0.25), (0.16 + 0.09 + 0.01), (0.01 + 0.04 + 0.09)
    assert metrics["brier_score"] == pytest.approx((0.38 + 0.78 + 0.26 + 0.14) / 4)


def test_accuracy_precision_recall_and_f1() -> None:
    metrics = outcome_metrics(PROBABILITIES, RESULTS)

    assert metrics["accuracy"] == 0.75
    assert metrics["precision"] == [1.0, 0.0, 0.5]
    assert metrics["recall"] == [1.0, 0.0, 1.0]
    assert metrics["f1"] == pytest.approx([1.0, 0.0, 2 / 3])


def test_perfect_and_uniform_predictions() -> None:
    perfect = outcome_metrics(np.eye(3), np.array([0, 1, 2]))
    uniform = outcome_metrics(np.full((3, 3), 1 / 3), np.array([0, 1, 2]))

    assert perfect["log_loss"] == perfect["brier_score"] == perfect["calibration_error"] == 0
    assert uniform["log_loss"] == pytest.approx(math.log(3))
    assert uniform["brier_score"] == pytest.approx(2 / 3)


def test_impossible_result_gives_a_large_but_finite_loss() -> None:
    (loss,) = log_losses(np.array([0.0]))

    assert 30 < loss < 40


def test_event_metrics() -> None:
    metrics = event_metrics(np.array([0.8, 0.4]), np.array([True, True]))

    assert metrics["log_loss"] == pytest.approx(-(math.log(0.8) + math.log(0.4)) / 2)
    assert metrics["brier_score"] == pytest.approx((0.04 + 0.36) / 2)
    assert metrics["accuracy"] == 0.5
    assert metrics["recall"] == 0.5


def test_calibration_table_groups_similar_probabilities() -> None:
    table = calibration_table(np.array([0.12, 0.18, 0.95, 1.0]), np.array([0, 1, 1, 1]))

    assert [row["count"] for row in table] == [2, 2]
    assert table[0]["predicted"] == pytest.approx(0.15)
    assert table[0]["observed"] == 0.5
    assert (table[1]["from"], table[1]["to"]) == (0.9, 1.0)


def test_calibration_error_weighs_groups_by_size() -> None:
    probabilities = np.array([0.15, 0.15, 0.15, 0.95])
    happened = np.array([0, 0, 0, 1])

    assert calibration_error(probabilities, happened) == pytest.approx((3 * 0.15 + 0.05) / 4)


def test_honest_probabilities_are_calibrated_and_exaggerated_ones_are_not() -> None:
    random = np.random.default_rng(3)
    honest = random.uniform(0.05, 0.95, 50_000)
    happened = random.uniform(size=50_000) < honest
    exaggerated = np.where(honest > 0.5, honest**0.5, honest**2)

    assert calibration_error(honest, happened) < 0.01
    assert calibration_error(exaggerated, happened) > 0.08
    assert (
        event_metrics(honest, happened)["log_loss"]
        < event_metrics(exaggerated, happened)["log_loss"]
    )


@pytest.mark.parametrize(
    ("probabilities", "results"),
    [
        (np.empty((0, 3)), np.empty(0, dtype=int)),
        (np.array([[0.5, 0.3, 0.2]]), np.array([0, 1])),
        (np.array([[0.5, 0.3, 0.3]]), np.array([0])),
        (np.array([[math.nan, 0.5, 0.5]]), np.array([0])),
        (np.array([[1.2, -0.1, -0.1]]), np.array([0])),
    ],
)
def test_invalid_input_is_refused(probabilities: np.ndarray, results: np.ndarray) -> None:
    with pytest.raises(ValueError):
        outcome_metrics(probabilities, results)


def test_interval_shows_whether_a_difference_is_clear() -> None:
    random = np.random.default_rng(5)
    clear, unclear = random.normal(0.5, 1, 400), random.normal(0.0, 1, 400)

    mean, low, high = mean_interval(clear)
    assert 0 < low < mean < high
    assert high - low == pytest.approx(2 * 1.96 / math.sqrt(400), rel=0.15)
    assert mean_interval(clear) == mean_interval(clear)
    _, low, high = mean_interval(unclear)
    assert low < 0 < high


def test_verdict_needs_an_interval_without_zero() -> None:
    random = np.random.default_rng(3)
    other = random.uniform(0.5, 1.5, 400)
    noise = random.normal(0, 0.5, 400)

    better = compare_losses(other - 0.3 + noise, other)
    worse = compare_losses(other + 0.3 + noise, other)
    # A small gain that the noise could explain is not called a gain.
    unclear = compare_losses(other - 0.01 + noise - noise.mean(), other)

    assert (better["verdict"], worse["verdict"]) == ("better", "worse")
    assert better["high"] < 0 < worse["low"]
    assert unclear["difference"] == pytest.approx(-0.01)
    assert unclear["low"] < 0 < unclear["high"]
    assert unclear["verdict"] == "not_clear"
    # The same losses are never better or worse.
    assert compare_losses(other, other)["verdict"] == "not_clear"
