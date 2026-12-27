"""Predict upcoming matches and save the predictions."""

from datetime import datetime
from typing import Any

import pandas as pd
from pydantic import AwareDatetime
from sqlalchemy import ColumnElement, Row, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.features.matches import (
    known_matches,
    load_fixtures,
    load_results,
    results_fingerprint,
)
from app.models import (
    League,
    Match,
    MatchStatus,
    ModelVersion,
    Prediction,
    Season,
    ValidationStatus,
)
from app.predictions.base import Fixture, MatchPrediction, PredictionModel
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel
from app.predictions.markets import Frozen
from app.predictions.poisson import PoissonModel
from app.predictions.tuned import TUNED_ELO, TUNED_GOALS, TUNED_VERSION

# Shown first. It covers all markets, but it is not clearly better than the other two.
MAIN_MODEL = DixonColesModel.name


def create_models() -> list[PredictionModel]:
    """The models in use, with their tuned settings."""
    return [
        DixonColesModel(TUNED_GOALS, TUNED_VERSION),
        PoissonModel(TUNED_GOALS, TUNED_VERSION),
        EloModel(TUNED_ELO, TUNED_VERSION),
    ]


def make_fixtures(matches: pd.DataFrame) -> list[Fixture]:
    """Keep only what a model may see about a match."""
    columns = list(Fixture.model_fields)
    return [Fixture(**row) for row in matches[columns].to_dict(orient="records")]


def predict_upcoming(
    session: Session,
    model: PredictionModel,
    league_code: str,
    now: datetime,
    limit: int | None = None,
) -> list[MatchPrediction]:
    """Predict the next matches of a league, or all of them without a limit."""
    fixtures = make_fixtures(load_fixtures(session, league_code, after=now).head(limit))
    if not fixtures:
        return []
    results = load_results(session, league_code)
    model.fit(results, cutoff=now)
    inputs = describe_inputs(session, league_code, results, now)
    warnings = input_warnings(inputs)
    return [
        prediction.model_copy(
            update={
                "warnings": (*prediction.warnings, *warnings),
                # Such predictions must not look up to date.
                "confidence": "reduced" if warnings else prediction.confidence,
                "diagnostics": {**prediction.diagnostics, "inputs": inputs.model_dump(mode="json")},
            }
        )
        for prediction in map(model.predict, fixtures)
    ]


class PredictionInputs(Frozen):
    """The data behind a prediction. It is saved with it, to know later if it is still valid."""

    # Changes when any of the results used is new, corrected or withdrawn.
    fingerprint: str
    results: int
    latest_result_at: AwareDatetime | None
    # Matches that have started without a usable result, so the model does not know them.
    missing_results: int
    conflicting_results: int


def describe_inputs(
    session: Session, league_code: str, results: pd.DataFrame, now: datetime
) -> PredictionInputs:
    known = known_matches(results, now)
    return PredictionInputs(
        fingerprint=results_fingerprint(known),
        results=len(known),
        latest_result_at=known["kickoff_at"].iloc[-1] if len(known) else None,
        missing_results=count_started_matches(
            session, league_code, now, Match.status == MatchStatus.SCHEDULED
        ),
        conflicting_results=count_started_matches(
            session,
            league_code,
            now,
            Match.status == MatchStatus.FINISHED,
            Match.validation_status != ValidationStatus.VERIFIED,
        ),
    )


def count_started_matches(
    session: Session, league_code: str, now: datetime, *conditions: ColumnElement[bool]
) -> int:
    return session.scalar(
        select(func.count())
        .select_from(Match)
        .join(Season, Match.season_id == Season.id)
        .join(League, Season.league_id == League.id)
        .where(League.code == league_code, Match.kickoff_at <= now, *conditions)
    )


def input_warnings(inputs: PredictionInputs) -> list[str]:
    warnings = []
    if inputs.missing_results:
        warnings.append(
            f"missing_results: not up to date, {inputs.missing_results} matches already played "
            "have no result yet. The latest known result is from "
            f"{inputs.latest_result_at:%Y-%m-%d}"
        )
    if inputs.conflicting_results:
        warnings.append(
            f"conflicting_results: {inputs.conflicting_results} results are not used, because "
            "the reports about them contradict each other"
        )
    return warnings


def save_predictions(
    session: Session, model: PredictionModel, predictions: list[MatchPrediction], now: datetime
) -> int:
    """Save the predictions that say something new. Return how many there were.

    The probabilities change a little every day even without new results, because old
    matches slowly lose weight. So "new" means other results, or other kinds of warnings.
    Earlier predictions are never changed or deleted.
    """
    version = get_model_version(session, model)
    newest = newest_predictions(session, version, [item.match_id for item in predictions])
    count = 0
    for prediction in predictions:
        saved = newest.get(prediction.match_id)
        if saved is not None and basis(saved) == basis(prediction):
            continue
        count += 1
        markets = prediction.markets
        session.add(
            Prediction(
                match_id=prediction.match_id,
                model_version_id=version.id,
                generated_at=now,
                data_cutoff_at=prediction.data_cutoff_at,
                prob_home=prediction.outcome.home,
                prob_draw=prediction.outcome.draw,
                prob_away=prediction.outcome.away,
                expected_home_goals=prediction.home_expected_goals,
                expected_away_goals=prediction.away_expected_goals,
                markets=markets.model_dump(mode="json") if markets else None,
                diagnostics={**prediction.diagnostics, "confidence": prediction.confidence},
                warnings=list(prediction.warnings),
            )
        )
    session.flush()
    return count


def newest_predictions(
    session: Session, version: ModelVersion, match_ids: list[int]
) -> dict[int, Row[tuple[int, dict[str, Any], list[str]]]]:
    """The newest saved prediction of each match, without its markets.

    Older ones do not count: when a correction is undone, the first data returns, but the
    newest prediction is still based on the correction.
    """
    rows = session.execute(
        select(Prediction.match_id, Prediction.diagnostics, Prediction.warnings)
        .where(Prediction.model_version_id == version.id, Prediction.match_id.in_(match_ids))
        .ext(distinct_on(Prediction.match_id))
        .order_by(Prediction.match_id, Prediction.data_cutoff_at.desc())
    )
    return {row.match_id: row for row in rows}


def basis(prediction: MatchPrediction | Row) -> tuple[str, set[str]]:
    """The results used, and the kinds of warnings, without the numbers inside them."""
    kinds = {warning.partition(":")[0] for warning in prediction.warnings}
    return prediction.diagnostics["inputs"]["fingerprint"], kinds


def get_model_version(session: Session, model: PredictionModel) -> ModelVersion:
    """Find or create the saved version of a model, in order to save something for it.

    The row stays locked until the end of the transaction. So two commands that run at the
    same time save one after the other, and cannot both add the same predictions.

    The same version with other settings would make old predictions impossible to
    explain, so that is an error.
    """
    version = session.scalars(
        select(ModelVersion)
        .where(ModelVersion.name == model.name, ModelVersion.version == model.version)
        .with_for_update()
    ).one_or_none()
    if version is None:
        version = ModelVersion(
            name=model.name, version=model.version, configuration=model.configuration
        )
        session.add(version)
        session.flush()
    elif version.configuration != model.configuration:
        raise ValueError(
            f"{model.name} {model.version} is already saved with other settings. "
            "Change the version of the model."
        )
    return version
