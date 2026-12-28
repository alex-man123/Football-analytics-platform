"""Replacements for the process of a run, for tests of its supervision.

A separate process imports them by name, so they cannot be inside a test.
"""

import os
import time

from sqlalchemy import URL
from sqlalchemy.orm import Session

from app.db.engine import build_engine
from app.services.backtest_process import (
    BacktestSupervisor,
    follow_parent,
    hold_lock,
)
from app.services.backtest_states import claim_run, complete_run


def never_finish(run_id: int, url: URL) -> None:
    """Start like the real process, then calculate forever."""
    follow_parent()
    engine = build_engine(url)
    with engine.connect() as connection:
        hold_lock(connection)
        with Session(engine) as session, session.begin():
            claim_run(session, run_id)
        while True:
            sum(range(100_000))


def crash(run_id: int, url: URL) -> None:
    os._exit(7)


def api_that_dies(run_id: int, url: URL) -> None:
    """An API that starts a run and then disappears, without any cleaning up."""
    BacktestSupervisor(never_finish).start(build_engine(url), run_id)
    time.sleep(60)


def finish_too_late(run_id: int, url: URL) -> None:
    """Save results without asking whether the run is still active."""
    engine = build_engine(url)
    with Session(engine) as session, session.begin():
        saved = complete_run(session, run_id, {"late": True})
    os._exit(20 if saved else 10)
