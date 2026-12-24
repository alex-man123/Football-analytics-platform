"""Predict upcoming matches and save the predictions."""

from datetime import datetime

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.matches import load_fixtures, load_results
from app.models import League, Match, MatchStatus, ModelVersion, Prediction, Season
from app.predictions.base import Fixture, MatchPrediction, PredictionModel
from app.predictions.elo import EloModel
from app.predictions.poisson import PoissonModel


def create_models() -> list[PredictionModel]:
    return [PoissonModel(), EloModel()]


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
    model.fit(load_results(session, league_code), cutoff=now)
    missing = count_missing_results(session, league_code, now)
    predictions = [model.predict(fixture) for fixture in fixtures]
    if missing:
        warning = f"missing_results: {missing} matches already played have no result yet"
        predictions = [
            prediction.model_copy(update={"warnings": (*prediction.warnings, warning)})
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
