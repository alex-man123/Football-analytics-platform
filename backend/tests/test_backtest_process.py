"""The separate process: how it calculates, and how it ends. Real processes, invented data."""

import multiprocessing
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from sqlalchemy import URL, Engine, delete, func, select, text
from sqlalchemy.orm import Session

from app.db.engine import build_engine
from app.evaluation.splits import SPLIT_SEASONS
from app.models import BacktestRun
from app.services import backtest_process
from app.services.backtest_process import BacktestSupervisor, calculate_run
from app.services.backtest_states import RUN_LOCK, claim_run, close_interrupted, fail_run
from tests import slow_work

type NewRun = Callable[..., int]


@pytest.fixture
def new_run(filled_engine: Engine) -> Iterator[NewRun]:
    def add(league: str = "alpha", split: str = "validation") -> int:
        request = {
            "split": split,
            "models": [
                {"name": "elo", "version": "1.1.0"},
                {"name": "reference", "version": "1.0.0"},
            ],
            "leagues": [league],
        }
        with Session(filled_engine) as session, session.begin():
            run = BacktestRun(request=request)
            session.add(run)
            session.flush()
            return run.id

    yield add
    with filled_engine.begin() as connection:
        connection.execute(delete(BacktestRun))


@pytest.fixture
def supervise() -> Iterator[Callable[..., BacktestSupervisor]]:
    created = []

    def create(*arguments: Any, **options: Any) -> BacktestSupervisor:
        created.append(BacktestSupervisor(*arguments, **options))
        return created[-1]

    yield create
    for supervisor in created:
        supervisor.stop()


def read(engine: Engine, run_id: int) -> BacktestRun:
    with Session(engine, expire_on_commit=False) as session:
        return session.get_one(BacktestRun, run_id)


def wait_until(condition: Callable[[], bool], seconds: float = 30) -> None:
    limit = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < limit, "It took too long"
        time.sleep(0.02)


def wait_for(engine: Engine, run_id: int, *statuses: str) -> BacktestRun:
    wait_until(lambda: read(engine, run_id).status in statuses)
    return read(engine, run_id)


def lock_is_free(engine: Engine) -> bool:
    with engine.connect() as connection:
        return connection.scalar(select(func.pg_try_advisory_xact_lock(RUN_LOCK)))


def official_results(engine: Engine) -> str | None:
    """Changes with any insert, update or delete, because xmin is the last transaction."""
    with engine.connect() as connection:
        return connection.scalar(
            text(
                "SELECT string_agg(xmin::text || r::text, '|' ORDER BY id) "
                "FROM evaluation_results r"
            )
        )


def processes_of_runs() -> int:
    return len(multiprocessing.active_children())


def test_real_process_from_start_to_results(
    filled_engine: Engine, new_run: NewRun, supervise: Callable[..., BacktestSupervisor]
) -> None:
    supervisor = supervise()
    run_id = new_run()
    supervisor.start(filled_engine, run_id)

    run = wait_for(filled_engine, run_id, "completed", "failed")

    assert (run.status, run.error_type) == ("completed", None)
    assert run.created_at < run.started_at < run.finished_at
    # Elo has one market and the reference seven, over all matches and for the season.
    assert len(run.results["performance"]) == 16
    wait_until(lambda: lock_is_free(filled_engine) and processes_of_runs() == 0)
    # The end of the process changes nothing.
    assert read(filled_engine, run_id).finished_at == run.finished_at


def test_one_run_after_another(
    filled_engine: Engine, new_run: NewRun, supervise: Callable[..., BacktestSupervisor]
) -> None:
    """The second one starts when the first process may still be closing."""
    supervisor = supervise()
    for _ in range(2):
        run_id = new_run()
        supervisor.start(filled_engine, run_id)
        assert wait_for(filled_engine, run_id, "completed", "failed").status == "completed"


def test_stopping_the_api_stops_the_process(
    filled_engine: Engine, new_run: NewRun, supervise: Callable[..., BacktestSupervisor]
) -> None:
    supervisor = supervise(slow_work.never_finish)
    run_id = new_run()
    supervisor.start(filled_engine, run_id)
    wait_for(filled_engine, run_id, "running")
    assert not lock_is_free(filled_engine)

    supervisor.stop()

    run = read(filled_engine, run_id)
    assert (run.status, run.error_type, run.results) == ("failed", "interrupted", None)
    assert processes_of_runs() == 0
    wait_until(lambda: lock_is_free(filled_engine))


def test_too_long_calculation(
    filled_engine: Engine, new_run: NewRun, supervise: Callable[..., BacktestSupervisor]
) -> None:
    run_id = new_run()
    supervise(slow_work.never_finish, time_limit=3).start(filled_engine, run_id)

    run = wait_for(filled_engine, run_id, "failed")

    assert run.error_type == "timeout"
    assert processes_of_runs() == 0


def test_process_that_dies_alone(
    filled_engine: Engine, new_run: NewRun, supervise: Callable[..., BacktestSupervisor]
) -> None:
    run_id = new_run()
    supervise(slow_work.crash).start(filled_engine, run_id)

    run = wait_for(filled_engine, run_id, "failed")

    assert (run.error_type, run.started_at) == ("interrupted", None)


def test_killed_api_leaves_no_process(filled_engine: Engine, new_run: NewRun) -> None:
    run_id = new_run()
    api = multiprocessing.get_context("spawn").Process(
        target=slow_work.api_that_dies, args=(run_id, filled_engine.url)
    )
    api.start()
    wait_for(filled_engine, run_id, "running")
    with Session(filled_engine) as session, session.begin():
        # Another API that starts now must leave the living run alone.
        assert not close_interrupted(session)

    api.kill()
    api.join()

    # The lock is free only when the process of the run has ended too.
    wait_until(lambda: lock_is_free(filled_engine))
    assert read(filled_engine, run_id).status == "running"
    with Session(filled_engine) as session, session.begin():
        assert close_interrupted(session)
    assert read(filled_engine, run_id).error_type == "interrupted"


def test_late_process_cannot_change_a_failed_run(filled_engine: Engine, new_run: NewRun) -> None:
    run_id = new_run()
    with Session(filled_engine) as session, session.begin():
        claim_run(session, run_id)
        fail_run(session, run_id, "timeout")
    failed = read(filled_engine, run_id)

    late = multiprocessing.get_context("spawn").Process(
        target=slow_work.finish_too_late, args=(run_id, filled_engine.url)
    )
    late.start()
    late.join()

    assert late.exitcode == 10
    after = read(filled_engine, run_id)
    assert (after.status, after.error_type, after.results) == ("failed", "timeout", None)
    assert after.finished_at == failed.finished_at


def test_run_that_fails_during_the_calculation(
    filled_engine: Engine,
    new_run: NewRun,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Marked as failed while the numbers are calculated: they are thrown away."""
    run_id = new_run()
    real = backtest_process.calculate

    def interrupted(*arguments: Any) -> dict[str, Any]:
        results = real(*arguments)
        with Session(filled_engine) as session, session.begin():
            fail_run(session, run_id, "interrupted")
        return results

    monkeypatch.setattr(backtest_process, "calculate", interrupted)
    calculate_run(filled_engine, run_id)

    run = read(filled_engine, run_id)
    assert (run.status, run.results) == ("failed", None)
    assert "Its results are not saved" in caplog.text


def test_run_that_does_not_wait_any_more_is_not_calculated(
    filled_engine: Engine, new_run: NewRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = new_run()
    with Session(filled_engine) as session, session.begin():
        fail_run(session, run_id, "interrupted")
    monkeypatch.setattr(backtest_process, "calculate", lambda *_: pytest.fail("calculated"))

    calculate_run(filled_engine, run_id)

    assert read(filled_engine, run_id).error_type == "interrupted"


def test_errors_get_a_code_and_a_safe_log(
    filled_engine: Engine,
    new_run: NewRun,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken(*_: Any) -> None:
        raise ValueError(secret)

    def broken_query(engine: Engine, *_: Any) -> None:
        with engine.connect() as connection:
            connection.execute(text("SELECT CAST(:value AS integer)"), {"value": secret})

    secret = "secret-value"
    for calculate, error_type, problem in (
        (broken, "calculation_failed", "ValueError"),
        (broken_query, "database_error", "DataError, SQLSTATE 22P02"),
    ):
        monkeypatch.setattr(backtest_process, "calculate", calculate)
        run_id = new_run()

        calculate_run(filled_engine, run_id)

        assert read(filled_engine, run_id).error_type == error_type
        assert problem in caplog.text
    assert f"in {broken.__name__}" in caplog.text
    assert secret not in caplog.text


def test_too_little_data(filled_engine: Engine, new_run: NewRun) -> None:
    """The first season has too few earlier results to learn from."""
    run_id = new_run("old")
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(SPLIT_SEASONS, "validation", (2020,))
        calculate_run(filled_engine, run_id)

    assert read(filled_engine, run_id).error_type == "insufficient_data"


def test_stopped_database_does_not_show_its_address(caplog: pytest.LogCaptureFixture) -> None:
    url = URL.create("postgresql+psycopg", "user", "secret-password", "127.0.0.1", 1, "none")
    supervisor = BacktestSupervisor(slow_work.crash)
    supervisor.start(build_engine(url), 1)
    supervisor.stop()

    assert "Backtest run 1: OperationalError" in caplog.text
    assert "secret-password" not in caplog.text
    assert "127.0.0.1" not in caplog.text


@pytest.mark.parametrize("split", ["validation", "holdout"])
def test_official_results_are_never_changed(
    filled_engine: Engine, new_run: NewRun, split: str
) -> None:
    """Also when an official result with the same scope is already saved."""
    with filled_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO model_versions (id, name, version, configuration) "
                "VALUES (1, 'elo', '1.1.0', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO evaluation_results (model_version_id, dataset_split, market, "
                "period_start, period_end, sample_size, metrics, configuration) VALUES "
                "(1, :split, '1x2', '2023-08-01', '2024-05-31', 1, '{\"log_loss\": 1}', '{}')"
            ),
            {"split": split},
        )
    before = official_results(filled_engine)
    try:
        run_id = new_run(split=split)
        calculate_run(filled_engine, run_id)

        assert read(filled_engine, run_id).status == "completed"
        assert before is not None
        assert official_results(filled_engine) == before
        with filled_engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM model_versions")) == 1
    finally:
        with filled_engine.begin() as connection:
            connection.execute(text("DELETE FROM evaluation_results"))
            connection.execute(text("DELETE FROM model_versions"))
