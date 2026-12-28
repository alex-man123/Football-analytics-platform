"""Model versions, their predictions and their evaluation results."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Double, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.types import UtcDateTime
from app.models.base import Base, CreatedAtMixin
from app.models.match import text_enum


class DatasetSplit(StrEnum):
    VALIDATION = "validation"
    HOLDOUT = "holdout"


class ModelVersion(CreatedAtMixin, Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("name", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    version: Mapped[str] = mapped_column(String(50))
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB)
    training_info: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("match_id", "model_version_id", "data_cutoff_at"),
        # PostgreSQL sorts NaN above every number, so these checks also reject NaN.
        CheckConstraint(
            "prob_home BETWEEN 0 AND 1 AND prob_draw BETWEEN 0 AND 1 AND prob_away BETWEEN 0 AND 1",
            name="probabilities_in_range",
        ),
        CheckConstraint(
            "abs(prob_home + prob_draw + prob_away - 1) <= 1e-6", name="probabilities_sum_to_one"
        ),
        CheckConstraint("data_cutoff_at <= generated_at", name="cutoff_not_after_generation"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), index=True)
    generated_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())
    # The model used only information available before this moment.
    data_cutoff_at: Mapped[datetime] = mapped_column(UtcDateTime)
    prob_home: Mapped[float] = mapped_column(Double)
    prob_draw: Mapped[float] = mapped_column(Double)
    prob_away: Mapped[float] = mapped_column(Double)
    # Empty for models that do not estimate goals, such as Elo.
    expected_home_goals: Mapped[float | None] = mapped_column(Double)
    expected_away_goals: Mapped[float | None] = mapped_column(Double)
    # Over/Under, both teams to score and exact scores.
    markets: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Numerical diagnostics, such as the omitted tail mass.
    diagnostics: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    warnings: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))


class EvaluationResult(CreatedAtMixin, Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (
        # Results over all matches have no league and season. PostgreSQL normally treats
        # empty values as different, so without this option they could be duplicated.
        UniqueConstraint(
            "model_version_id",
            "league_id",
            "season_id",
            "dataset_split",
            "market",
            name="uq_evaluation_results_scope",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("period_end >= period_start", name="period_in_order"),
        CheckConstraint("sample_size > 0", name="sample_not_empty"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), index=True)
    # Empty league or season means the result covers all of them.
    league_id: Mapped[int | None] = mapped_column(ForeignKey("leagues.id"))
    season_id: Mapped[int | None] = mapped_column(ForeignKey("seasons.id"))
    dataset_split: Mapped[DatasetSplit] = mapped_column(text_enum(DatasetSplit, "dataset_split"))
    market: Mapped[str] = mapped_column(String(50))
    period_start: Mapped[date]
    period_end: Mapped[date]
    sample_size: Mapped[int]
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB)
    limitations: Mapped[str | None] = mapped_column(Text)
