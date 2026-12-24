"""The Dixon-Coles correction for low scores.

Two independent Poisson distributions get 0-0, 1-0, 0-1 and 1-1 slightly wrong. Dixon and
Coles (1997) multiply these four probabilities by a factor that depends on one number, rho:

    0-0: 1 - home * away * rho        0-1: 1 + home * rho
    1-0: 1 + away * rho               1-1: 1 - rho

"home" and "away" are the expected goals. A negative rho makes 0-0 and 1-1 more likely, and
1-0 and 0-1 less likely. With rho = 0 the result is the plain Poisson model.

The four changes cancel out. So the total stays 1, and so do the chances of each team to
score any number of goals.
"""

import numpy as np

# Rho is searched inside these limits. Published values are between about -0.15 and 0.05.
RHO_LIMIT = 0.25
# The smallest factor that the training accepts. It keeps the logarithm finite.
MINIMUM_FACTOR = 1e-6


def rho_range(home_expected: float, away_expected: float) -> tuple[float, float]:
    """The values of rho for which no probability becomes negative."""
    return (
        max(-1 / home_expected, -1 / away_expected),
        min(1 / (home_expected * away_expected), 1.0),
    )


def correct_low_scores(
    matrix: np.ndarray, home_expected: float, away_expected: float, rho: float
) -> np.ndarray:
    """Apply the correction to a matrix with row = home goals and column = away goals."""
    lowest, highest = rho_range(home_expected, away_expected)
    if not lowest <= rho <= highest:
        raise ValueError(f"rho {rho} must be between {lowest} and {highest} for this match")
    corrected = matrix.copy()
    corrected[0, 0] *= 1 - home_expected * away_expected * rho
    corrected[0, 1] *= 1 + home_expected * rho
    corrected[1, 0] *= 1 + away_expected * rho
    corrected[1, 1] *= 1 - rho
    return corrected


class LowScoreLikelihood:
    """How well rho explains the observed low scores. Used to train the model."""

    def __init__(self, home_goals: np.ndarray, away_goals: np.ndarray) -> None:
        self.is_0_0 = (home_goals == 0) & (away_goals == 0)
        self.is_0_1 = (home_goals == 0) & (away_goals == 1)
        self.is_1_0 = (home_goals == 1) & (away_goals == 0)
        self.is_1_1 = (home_goals == 1) & (away_goals == 1)

    def factors(self, home: np.ndarray, away: np.ndarray, rho: float) -> np.ndarray:
        factors = np.ones(len(home))
        factors[self.is_0_0] = 1 - (home * away * rho)[self.is_0_0]
        factors[self.is_0_1] = 1 + (home * rho)[self.is_0_1]
        factors[self.is_1_0] = 1 + (away * rho)[self.is_1_0]
        factors[self.is_1_1] = 1 - rho
        return factors

    def loss_and_gradients(
        self, home: np.ndarray, away: np.ndarray, rho: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """For each match: -log(factor) and its derivatives.

        The derivatives are for log(home), log(away) and rho.
        """
        factors = np.maximum(self.factors(home, away, rho), MINIMUM_FACTOR)
        product = home * away
        by_home = np.where(self.is_0_0, -product * rho, 0) + np.where(self.is_0_1, home * rho, 0)
        by_away = np.where(self.is_0_0, -product * rho, 0) + np.where(self.is_1_0, away * rho, 0)
        by_rho = (
            np.where(self.is_0_0, -product, 0)
            + np.where(self.is_0_1, home, 0)
            + np.where(self.is_1_0, away, 0)
            - self.is_1_1
        )
        return -np.log(factors), -by_home / factors, -by_away / factors, -by_rho / factors
