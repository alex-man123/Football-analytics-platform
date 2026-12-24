"""Predict upcoming matches and save the predictions."""

from datetime import datetime

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.matches import known_matches, load_fixtures, load_results
from app.models import League, Match, MatchStatus, ModelVersion, Prediction, Season
from app.predictions.base import Fixture, MatchPrediction, PredictionModel
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel
from app.predictions.poisson import PoissonModel
from app.predictions.tuned import TUNED_ELO, TUNED_GOALS, TUNED_VERSION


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
    session: Session, model: PredictionModel, league_code: str, now: datetime, limit: int
) -> list[MatchPrediction]:
    fixtures = make_fixtures(load_fixtures(session, league_code, after=now).head(limit))
    if not fixtures:
        return []
    results = load_results(session, league_code)
    model.fit(results, cutoff=now)
    missing = count_missing_results(session, league_code, now)
    predictions = [model.predict(fixture) for fixture in fixtures]
    if missing:
        # Such predictions must not look up to date, so they lose their normal confidence.
        latest = known_matches(results, now)["kickoff_at"].max()
        warning = (
            f"missing_results: not up to date, {missing} matches already played have no "
            f"result yet. The latest known result is from {latest:%Y-%m-%d}"
        )
        predictions = [
            prediction.model_copy(
                update={"warnings": (*prediction.warnings, warning), "confidence": "reduced"}
            )
            for prediction in predictions
        ]
    return predictions


def count_missing_results(session: Session, league_code: str, now: datetime) -> int:
    """Matches whose kick-off has passed without a result. Predictions ignore them."""
    return session.scalar(
        select(func.count())
        .select_from(Match)
        .join(Season, Match.season_id == Season.id)
        .join(League, Season.league_id == League.id)
        .where(
            League.code == league_code,
            Match.status == MatchStatus.SCHEDULED,
            Match.kickoff_at <= now,
        )
    )


def save_predictions(
    session: Session, model: PredictionModel, predictions: list[MatchPrediction], now: datetime
) -> None:
    version = get_model_version(session, model)
    for prediction in predictions:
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


def get_model_version(session: Session, model: PredictionModel) -> ModelVersion:
    """Find or create the saved version of a model.

    The same version with other settings would make old predictions impossible to
    explain, so that is an error.
    """
    version = session.scalars(
        select(ModelVersion).where(
            ModelVersion.name == model.name, ModelVersion.version == model.version
        )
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
