"""Evaluations started through the API. They never replace the official results."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.types import UtcDateTime
from app.models.base import Base, CreatedAtMixin
from app.models.match import text_enum


class BacktestStatus(StrEnum):
    """A run only moves forward. A finished one never changes again."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


ACTIVE_STATUSES = (BacktestStatus.PENDING, BacktestStatus.RUNNING)


class BacktestRun(CreatedAtMixin, Base):
    __tablename__ = "backtest_runs"
    __table_args__ = (
        # At most one active run. All active rows have the same value in this index, so a
        # second one is a duplicate, even when two requests arrive at the same moment.
        Index(
            "uq_backtest_runs_active",
            text("(true)"),
            unique=True,
            postgresql_where=text("status IN ('pending', 'running')"),
        ),
        CheckConstraint(
            "(status IN ('completed', 'failed')) = (finished_at IS NOT NULL)",
            name="finished_has_time",
        ),
        # A run can fail before its process starts, so "failed" may have no start time.
        CheckConstraint(
            "CASE status WHEN 'pending' THEN started_at IS NULL "
            "WHEN 'failed' THEN true ELSE started_at IS NOT NULL END",
            name="started_has_time",
        ),
        CheckConstraint(
            "(status = 'completed') = (results IS NOT NULL)", name="completed_has_results"
        ),
        CheckConstraint("(status = 'failed') = (error_type IS NOT NULL)", name="failed_has_error"),
        CheckConstraint(
            "started_at >= created_at AND finished_at >= coalesce(started_at, created_at)",
            name="times_in_order",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[BacktestStatus] = mapped_column(
        text_enum(BacktestStatus, "status"), server_default=BacktestStatus.PENDING.value
    )
    # The models with their versions, the leagues and the split.
    request: Mapped[dict[str, Any]] = mapped_column(JSONB)
    results: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # A short code, such as "interrupted". The details are only in the log.
    error_type: Mapped[str | None] = mapped_column(String(50))
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
