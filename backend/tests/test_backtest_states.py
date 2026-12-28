"""The states of a run in the database."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.models import BacktestRun, BacktestStatus
from app.services.backtest_states import (
    RUN_LOCK,
    claim_run,
    close_interrupted,
    complete_run,
    fail_run,
)

REQUEST = {"split": "holdout"}


def add_run(session: Session, age: timedelta = timedelta(0)) -> BacktestRun:
    run = BacktestRun(request=REQUEST, created_at=datetime.now(UTC) - age - timedelta(seconds=1))
    session.add(run)
    session.flush()
    return run


def state(session: Session, run: BacktestRun) -> tuple[str, str | None, dict | None]:
    session.refresh(run)
    return run.status.value, run.error_type, run.results


def test_a_run_that_succeeds(session: Session) -> None:
    run = add_run(session)
    assert state(session, run) == ("pending", None, None)
    # Results cannot be saved before the run has started.
    assert not complete_run(session, run.id, {"a": 1})

    assert claim_run(session, run.id) == REQUEST
    assert state(session, run) == ("running", None, None)
    # Only one process can have it.
    assert claim_run(session, run.id) is None

    assert complete_run(session, run.id, {"a": 1})
    assert state(session, run) == ("completed", None, {"a": 1})
    assert run.created_at < run.started_at < run.finished_at


@pytest.mark.parametrize("started", [True, False])
def test_a_failed_run_never_changes_again(session: Session, started: bool) -> None:
    run = add_run(session)
    if started:
        claim_run(session, run.id)
    assert fail_run(session, run.id, "interrupted")
    failed = state(session, run), run.finished_at

    assert claim_run(session, run.id) is None
    assert not complete_run(session, run.id, {"a": 1})
    assert not fail_run(session, run.id, "timeout")
    assert not close_interrupted(session)

    assert (state(session, run), run.finished_at) == failed
    assert failed[0] == ("failed", "interrupted", None)


def test_a_completed_run_never_changes_again(session: Session) -> None:
    run = add_run(session)
    claim_run(session, run.id)
    complete_run(session, run.id, {"a": 1})

    assert not fail_run(session, run.id, "interrupted")
    assert not complete_run(session, run.id, {"a": 2})
    assert not close_interrupted(session)

    assert state(session, run) == ("completed", None, {"a": 1})


def test_only_the_named_run_changes(session: Session) -> None:
    first = add_run(session)
    fail_run(session, first.id, "timeout")
    second = add_run(session)

    claim_run(session, second.id)

    assert not complete_run(session, first.id, {"a": 1})
    assert state(session, first) == ("failed", "timeout", None)
    assert state(session, second)[0] == "running"


def test_a_run_without_a_process_is_closed(session: Session) -> None:
    run = add_run(session)
    claim_run(session, run.id)

    assert close_interrupted(session)

    assert state(session, run) == ("failed", "interrupted", None)


@pytest.mark.parametrize(
    ("age", "status"), [(timedelta(seconds=50), "pending"), (timedelta(seconds=61), "failed")]
)
def test_a_new_run_gets_time_for_its_process(
    session: Session, age: timedelta, status: str
) -> None:
    run = add_run(session, age)

    close_interrupted(session)

    assert state(session, run)[0] == status


def test_a_run_with_a_living_process_is_not_closed(session: Session, engine: Engine) -> None:
    run = add_run(session)
    claim_run(session, run.id)
    with engine.connect() as process:
        process.execute(select(func.pg_advisory_lock(RUN_LOCK)))

        assert not close_interrupted(session)
        assert state(session, run)[0] == "running"
        # The lock belongs to the connection, not to a transaction.
        process.rollback()
        assert not close_interrupted(session)
        process.invalidate()

    assert close_interrupted(session)
    assert session.scalar(select(BacktestRun.status)) is BacktestStatus.FAILED
