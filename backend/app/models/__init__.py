"""Importing this package registers every table on Base.metadata, as Alembic needs."""

from app.models.base import Base
from app.models.match import Match, MatchSourceRecord, MatchStatus, ValidationStatus
from app.models.prediction import DatasetSplit, EvaluationResult, ModelVersion, Prediction
from app.models.reference import DataSource, League, Season, Team, TeamExternalMapping

__all__ = [
    "Base",
    "DataSource",
    "DatasetSplit",
    "EvaluationResult",
    "League",
    "Match",
    "MatchSourceRecord",
    "MatchStatus",
    "ModelVersion",
    "Prediction",
    "Season",
    "Team",
    "TeamExternalMapping",
    "ValidationStatus",
]
