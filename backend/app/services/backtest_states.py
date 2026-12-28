"""How a run moves from one state to the next: pending, running, completed or failed.

Each change is one UPDATE that names the state it expects. So a process that comes too late
finds no row, and cannot change a run that is already finished.
"""

from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.models import BacktestRun, BacktestStatus
from app.models.backtest import ACTIVE_STATUSES

ErrorType = Literal[
    "interrupted",
    "timeout",
    "not_started",
    "insufficient_data",
    "database_error",
    "calculation_failed",
]

# A process holds this advisory lock of PostgreSQL while it works. The number only has to be
# different from other advisory locks in the same database. There are none today.
RUN_LOCK = 5_400_003

# A new process needs a few seconds until it holds the lock.
START_TIME = timedelta(minutes=1)

RUNNING = BacktestRun.status == BacktestStatus.RUNNING
ACTIVE = BacktestRun.status.in_(ACTIVE_STATUSES)


def claim_run(session: Session, run_id: int) -> dict[str, Any] | None:
    """Start a run that waits. Return its request, or nothing if it does not wait any more."""
    return session.scalar(
        update(BacktestRun)
        .where(BacktestRun.id == run_id, BacktestRun.status == BacktestStatus.PENDING)
        .values(status=BacktestStatus.RUNNING, started_at=func.clock_timestamp())
        .returning(BacktestRun.request)
    )


def complete_run(session: Session, run_id: int, results: dict[str, Any]) -> bool:
    """Save the results. False if the run was marked as failed in the meantime."""
    return finish(
        session,
        and_(BacktestRun.id == run_id, RUNNING),
        status=BacktestStatus.COMPLETED,
        results=results,
    )


def fail_run(session: Session, run_id: int, error_type: ErrorType) -> bool:
    """False if the run was already finished. A finished run never changes."""
    return finish(
        session,
        and_(BacktestRun.id == run_id, ACTIVE),
        status=BacktestStatus.FAILED,
        error_type=error_type,
    )


def close_interrupted(session: Session) -> bool:
    """Mark a run as failed when its process has disappeared.

    PostgreSQL releases the lock when a process ends in any way, so a free lock means that
    nothing is being calculated. A run that was created just now may still get its process.
    """
    if not session.scalar(select(func.pg_try_advisory_xact_lock(RUN_LOCK))):
        return False
    waited_too_long = and_(
        BacktestRun.status == BacktestStatus.PENDING,
        BacktestRun.created_at < func.clock_timestamp() - START_TIME,
    )
    return finish(
        session,
        or_(RUNNING, waited_too_long),
        status=BacktestStatus.FAILED,
        error_type="interrupted",
    )


def finish(session: Session, condition: ColumnElement[bool], **values: Any) -> bool:
    changed = session.scalars(
        update(BacktestRun)
        .where(condition)
        .values(finished_at=func.clock_timestamp(), **values)
        .returning(BacktestRun.id)
    )
    return bool(changed.all())
