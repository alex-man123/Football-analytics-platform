"""The saved model versions and their results on past seasons."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EvaluationResult, League, ModelVersion, Season
from app.predictions.reference import ReferenceModel
from app.predictions.service import MAIN_MODEL, create_models
from app.schemas.models import (
    ModelItem,
    ModelName,
    ModelRole,
    PerformanceItem,
    PerformanceQuery,
)
from app.services.reference import chosen_seasons

ROLE_ORDER: list[ModelRole] = ["main", "comparison", "earlier_version", "reference"]


def list_models(session: Session) -> list[ModelItem]:
    versions = session.scalars(select(ModelVersion))
    return [
        ModelItem(
            **describe_model(version).model_dump(),
            configuration=version.configuration,
            training_info=version.training_info,
            created_at=version.created_at,
        )
        for version in sorted(versions, key=model_order)
    ]


def list_performance(session: Session, query: PerformanceQuery) -> list[PerformanceItem]:
    results = (
        select(EvaluationResult, ModelVersion, League.code, Season.label)
        .join(ModelVersion, EvaluationResult.model_version_id == ModelVersion.id)
        # Outer joins, because results over all matches have no league and season.
        .outerjoin(League, EvaluationResult.league_id == League.id)
        .outerjoin(Season, EvaluationResult.season_id == Season.id)
        .where(EvaluationResult.dataset_split == query.split)
    )
    if query.league is None and query.season is None:
        results = results.where(EvaluationResult.season_id.is_(None))
    else:
        seasons = chosen_seasons(session, query.league, query.season)
        results = results.where(EvaluationResult.season_id.in_(seasons))
    if query.market is not None:
        results = results.where(EvaluationResult.market == query.market)
    rows = session.execute(results.order_by(EvaluationResult.id)).all()
    return [
        PerformanceItem(
            model=describe_model(version),
            split=result.dataset_split,
            market=result.market,
            league=league,
            season=season,
            period_start=result.period_start,
            period_end=result.period_end,
            sample_size=result.sample_size,
            metrics={key: value for key, value in result.metrics.items() if key != "comparisons"},
            comparisons=result.metrics.get("comparisons", []),
            limitations=result.limitations,
        )
        for result, version, league, season in sorted(
            rows, key=lambda row: (row[2] or "", row[3] or "", *model_order(row[1]))
        )
    ]


def describe_model(version: ModelVersion) -> ModelName:
    return ModelName(name=version.name, version=version.version, role=find_role(version))


def find_role(version: ModelVersion) -> ModelRole:
    if version.name == ReferenceModel.name:
        return "reference"
    if (version.name, version.version) not in {
        (model.name, model.version) for model in create_models()
    }:
        return "earlier_version"
    return "main" if version.name == MAIN_MODEL else "comparison"


def model_order(version: ModelVersion) -> tuple[int, str, str]:
    return ROLE_ORDER.index(find_role(version)), version.name, version.version
