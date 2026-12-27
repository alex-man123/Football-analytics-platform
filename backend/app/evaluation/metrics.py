"""Measures of how good probabilities are.

Log Loss and Brier Score reward honest probabilities: the best strategy is to report what
you really believe. Accuracy only looks at the favourite, so it is a secondary measure.
"""

import numpy as np

# A probability of 0 for something that happened would make the Log Loss infinite.
SMALLEST_PROBABILITY = 1e-15
CALIBRATION_BINS = 10


def log_losses(probability_of_result: np.ndarray) -> np.ndarray:
    """Log Loss of each match, from the probability that was given to the real result."""
    return -np.log(np.clip(probability_of_result, SMALLEST_PROBABILITY, 1))


def outcome_metrics(probabilities: np.ndarray, results: np.ndarray) -> dict[str, object]:
    """Metrics for several classes, such as 1X2.

    probabilities has one row per match and one column per class. results holds the
    number of the class that happened.
    """
    check_input(probabilities, results)
    classes = probabilities.shape[1]
    happened = np.eye(classes)[results]
    predicted = probabilities.argmax(axis=1)
    precision, recall, f1 = [], [], []
    for number in range(classes):
        correct = int(((predicted == number) & (results == number)).sum())
        precision.append(ratio(correct, int((predicted == number).sum())))
        recall.append(ratio(correct, int((results == number).sum())))
        f1.append(ratio(2 * precision[-1] * recall[-1], precision[-1] + recall[-1]))
    return {
        "log_loss": float(log_losses(probabilities[np.arange(len(results)), results]).mean()),
        # Sum over the classes, so it lies between 0 and 2.
        "brier_score": float(((probabilities - happened) ** 2).sum(axis=1).mean()),
        "calibration_error": calibration_error(probabilities.ravel(), happened.ravel()),
        "accuracy": float((predicted == results).mean()),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "calibration": calibration_table(probabilities.ravel(), happened.ravel()),
    }


def event_metrics(probabilities: np.ndarray, happened: np.ndarray) -> dict[str, object]:
    """Metrics for a market with two sides, such as Over/Under 2.5.

    The Brier Score here is (probability - result)^2, so it lies between 0 and 1. It is
    half of what the 1X2 formula would give and must not be compared with 1X2.
    """
    both = np.column_stack([1 - probabilities, probabilities])
    metrics = outcome_metrics(both, happened.astype(int))
    return {
        "log_loss": metrics["log_loss"],
        "brier_score": float(((probabilities - happened) ** 2).mean()),
        "calibration_error": calibration_error(probabilities, happened),
        "accuracy": metrics["accuracy"],
        "precision": metrics["precision"][1],
        "recall": metrics["recall"][1],
        "f1": metrics["f1"][1],
        "calibration": calibration_table(probabilities, happened),
    }


def calibration_table(probabilities: np.ndarray, happened: np.ndarray) -> list[dict[str, float]]:
    """Compare predicted and real frequencies in groups of similar probabilities."""
    groups = np.minimum((probabilities * CALIBRATION_BINS).astype(int), CALIBRATION_BINS - 1)
    return [
        {
            "from": number / CALIBRATION_BINS,
            "to": (number + 1) / CALIBRATION_BINS,
            "count": int((groups == number).sum()),
            "predicted": float(probabilities[groups == number].mean()),
            "observed": float(happened[groups == number].mean()),
        }
        for number in np.unique(groups).tolist()
    ]


def calibration_error(probabilities: np.ndarray, happened: np.ndarray) -> float:
    """Average distance between predicted and real frequency (ECE). 0 is perfect.

    It is never exactly 0 on real data: with few matches, chance alone gives 0.01-0.03.
    """
    table = calibration_table(probabilities, happened)
    distances = [row["count"] * abs(row["predicted"] - row["observed"]) for row in table]
    return float(sum(distances) / len(probabilities))


def mean_interval(
    values: np.ndarray, resamples: int = 5000, seed: int = 2024
) -> tuple[float, float, float]:
    """Mean of the values with a 95% bootstrap interval.

    Used for the difference between two models on the same matches. If the interval
    contains 0, the data cannot tell which model is better.
    """
    random = np.random.default_rng(seed)
    means = np.array(
        [values[random.integers(0, len(values), len(values))].mean() for _ in range(resamples)]
    )
    low, high = np.quantile(means, [0.025, 0.975])
    return float(values.mean()), float(low), float(high)


def compare_losses(losses: np.ndarray, other: np.ndarray) -> dict[str, object]:
    """Is a model better than another one on the same matches? Often the data cannot tell."""
    difference, low, high = mean_interval(losses - other)
    # A lower loss is better.
    verdict = "better" if high < 0 else "worse" if low > 0 else "not_clear"
    return {"difference": difference, "low": low, "high": high, "verdict": verdict}


def check_input(probabilities: np.ndarray, results: np.ndarray) -> None:
    if len(probabilities) == 0 or len(probabilities) != len(results):
        raise ValueError("Metrics need the same number of predictions and results, at least one")
    if not np.isfinite(probabilities).all() or (probabilities < 0).any():
        raise ValueError("Probabilities must be finite and not negative")
    if np.abs(probabilities.sum(axis=1) - 1).max() > 1e-6:
        raise ValueError("Probabilities must add up to 1")


def ratio(part: float, whole: float) -> float:
    return part / whole if whole else 0.0
