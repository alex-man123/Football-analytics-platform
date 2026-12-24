"""Settings chosen in Phase 4. They were frozen before the holdout seasons were evaluated.

The choice used only the seasons 2021/22 to 2023/24. See docs/EVALUATION.md for the
reasons, and app/evaluation/tuning.py for the rules. The same settings serve both leagues,
because separate settings gave no better predictions.

Do not change a value here without a new version: saved predictions refer to it.
"""

from app.features.elo import EloSettings
from app.predictions.elo import EloModelSettings
from app.predictions.poisson import PoissonSettings

TUNED_VERSION = "1.1.0"

# Used by both the Poisson and the Dixon-Coles model. Each was tuned on its own, and the
# same values won.
TUNED_GOALS = PoissonSettings(
    training_days=1095,
    half_life_days=730,
    average_team_weight=5,
    newcomer_strength="learned",
)

TUNED_ELO = EloModelSettings(
    ratings=EloSettings(
        k_factor=20,
        home_advantage=60,
        season_regression=0,
        promoted_strategy="bottom_quarter",
    )
)
