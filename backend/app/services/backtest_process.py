"""The separate process that calculates a run, and its supervision by the API.

The process shares nothing with the API except the database. It gets the ID of the run and
the address of the database through a private pipe, never on the command line.
"""

import logging
import multiprocessing
import os
import signal
import threading
import traceback
from collections.abc import Callable
from multiprocessing.connection import wait

from sqlalchemy import URL, Connection, Engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.engine import build_engine
from app.db.errors import describe_database_error
from app.evaluation.run import calculate
from app.models import DatasetSplit
from app.predictions.base import InsufficientDataError
from app.services.backtest_states import (
    RUN_LOCK,
    ErrorType,
    claim_run,
    complete_run,
    fail_run,
)

logger = logging.getLogger(__name__)

# A run over the holdout takes about 40 seconds.
TIME_LIMIT_SECONDS = 600

type Work = Callable[[int, URL], None]


# In the separate process


def work(run_id: int, url: URL) -> None:
    follow_parent()
    engine = build_engine(url)
    try:
        with engine.connect() as connection:
            hold_lock(connection)
            calculate_run(engine, run_id)
    except Exception as error:
        # Without this, Python would print the message, which can hold connection details.
        logger.error("Backtest run %s: %s", run_id, describe(error))
    finally:
        engine.dispose()


def follow_parent() -> None:
    """Never outlive the API, even if it is killed. Ctrl+C is left to the API."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    parent = multiprocessing.parent_process()

    def stop_with_parent() -> None:
        wait([parent.sentinel])
        os._exit(1)

    threading.Thread(target=stop_with_parent, daemon=True).start()


def hold_lock(connection: Connection) -> None:
    """Show that the process is alive, until its connection closes."""
    connection.execution_options(isolation_level="AUTOCOMMIT")
    # The process of the previous run may still be closing its connection.
    connection.execute(text("SET lock_timeout = '30s'"))
    connection.execute(select(func.pg_advisory_lock(RUN_LOCK)))


def calculate_run(engine: Engine, run_id: int) -> None:
    with Session(engine) as session, session.begin():
        request = claim_run(session, run_id)
    if request is None:
        logger.warning("Backtest run %s does not wait any more", run_id)
        return
    try:
        # No transaction is open during the calculation.
        results = calculate(
            engine,
            DatasetSplit(request["split"]),
            [f"{model['name']} {model['version']}" for model in request["models"]],
            request["leagues"],
        )
        with Session(engine) as session, session.begin():
            saved = complete_run(session, run_id, results)
    except Exception as error:
        logger.error("Backtest run %s failed: %s", run_id, describe(error))
        with Session(engine) as session, session.begin():
            fail_run(session, run_id, find_error_type(error))
        return
    if not saved:
        logger.warning("Backtest run %s was already finished. Its results are not saved", run_id)


def find_error_type(error: Exception) -> ErrorType:
    if isinstance(error, InsufficientDataError):
        return "insufficient_data"
    return "database_error" if isinstance(error, SQLAlchemyError) else "calculation_failed"


def describe(error: Exception) -> str:
    """The type of the error and its place in the code, without the message and values."""
    known = isinstance(error, SQLAlchemyError)
    problem = describe_database_error(error) if known else type(error).__name__
    return f"{problem}\n{''.join(traceback.format_tb(error.__traceback__))}"


# In the API


class BacktestSupervisor:
    """Starts the process of a run, waits for its end, and stops it with the API."""

    def __init__(self, work: Work = work, time_limit: float = TIME_LIMIT_SECONDS) -> None:
        self._work = work
        self._time_limit = time_limit
        self._change = threading.Lock()
        self._current: tuple[multiprocessing.Process, threading.Thread] | None = None

    def start(self, engine: Engine, run_id: int) -> None:
        # "spawn" gives a new Python. A copy of the API ("fork") would share its connections.
        # A daemon is also stopped by Python itself, when the API ends without calling stop.
        process = multiprocessing.get_context("spawn").Process(
            target=self._work, args=(run_id, engine.url), daemon=True
        )
        watcher = threading.Thread(target=self._watch, args=(engine, run_id, process), daemon=True)
        with self._change:
            self._stop_current()
            process.start()
            watcher.start()
            self._current = process, watcher

    def stop(self) -> None:
        with self._change:
            self._stop_current()

    def _stop_current(self) -> None:
        if self._current is not None:
            process, watcher = self._current
            process.kill()
            # The watcher marks the run as interrupted, if it was not finished.
            watcher.join()
            self._current = None

    def _watch(
        self, engine: Engine, run_id: int, process: multiprocessing.Process
    ) -> None:
        process.join(self._time_limit)
        error_type: ErrorType = "interrupted"
        if process.is_alive():
            error_type = "timeout"
            process.kill()
            process.join()
        try:
            with Session(engine) as session, session.begin():
                # Changes nothing when the process saved its results, or its own error.
                if fail_run(session, run_id, error_type):
                    logger.warning("Backtest run %s failed: %s", run_id, error_type)
        except SQLAlchemyError as error:
            # The next start of the API, or the next run, closes it.
            logger.error("Backtest run %s: %s", run_id, describe_database_error(error))
