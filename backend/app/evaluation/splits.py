"""Which seasons may be used for what (spec section 10.1). A season is its start year."""

import pandas as pd

from app.models import DatasetSplit

TRAINING_SEASONS = (2019, 2020, 2021, 2022)
VALIDATION_SEASONS = (2023,)
HOLDOUT_SEASONS = (2024, 2025)
# Training seasons with enough history before them to be predicted as well. They show
# whether a result on the validation season is stable. They are never the holdout.
EARLIER_SEASONS = (2021, 2022)

SPLIT_SEASONS = {
    DatasetSplit.VALIDATION: VALIDATION_SEASONS,
    DatasetSplit.HOLDOUT: HOLDOUT_SEASONS,
}


def development_results(results: pd.DataFrame) -> pd.DataFrame:
    """Results for modelling decisions: everything before the holdout."""
    return results[results["season"] < min(HOLDOUT_SEASONS)].reset_index(drop=True)


def results_for(results: pd.DataFrame, split: DatasetSplit) -> pd.DataFrame:
    """Results up to the end of a split. Later seasons are not even passed to the models."""
    return results[results["season"] <= max(SPLIT_SEASONS[split])].reset_index(drop=True)
