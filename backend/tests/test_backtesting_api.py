"""Start and read backtests through the API. All teams and scores are invented."""

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, Engine, delete, func, select
from sqlalchemy.orm import Session

from app import main
from app.api.dependencies import get_supervisor
from app.db.engine import build_engine, get_engine
from app.main import app
from app.models import BacktestRun
from app.services.backtest_process import BacktestSupervisor
from app.services.backtest_states import RUN_LOCK, claim_run, fail_run
from app.services.backtesting import league_order
from tests import slow_work

RUNS = "/api/v1/backtesting/runs"
REQUEST = {"split": "validation", "models": ["elo"], "leagues": ["alpha"]}


class Recorder:
    """Notes the runs, without starting a process."""

    def __init__(self) -> None:
        self.started: list[int] = []
        self.stopped = 0

    def start(self, engine: Engine, run_id: int) -> None:
        self.started.append(run_id)

    def stop(self) -> None:
        self.stopped += 1


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def client(filled_engine: Engine, recorder: Recorder) -> Iterator[TestClient]:
    app.dependency_overrides[get_engine] = lambda: filled_engine
    app.dependency_overrides[get_supervisor] = lambda: recorder
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()
    clear_runs(filled_engine)


def clear_runs(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(delete(BacktestRun))


def count_runs(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(BacktestRun))


def add_failed_run(engine: Engine) -> int:
    with Session(engine) as session, session.begin():
        scope = {**REQUEST, "models": [{"name": "elo", "version": "1.1.0"}]}
        run = BacktestRun(request=scope)
        session.add(run)
        session.flush()
        fail_run(session, run.id, "interrupted")
        return run.id


def test_run_from_request_to_results(client: TestClient, filled_engine: Engine) -> None:
    """With the real process."""
    supervisor = BacktestSupervisor()
    app.dependency_overrides[get_supervisor] = lambda: supervisor
    try:
        answer = client.post(RUNS, json=REQUEST)
        started = answer.json()
        limit = time.monotonic() + 30
        while (run := client.get(answer.headers["location"]).json())["status"] != "completed":
            assert run["status"] in ("pending", "running"), run
            assert run["results"] is None
            assert time.monotonic() < limit
            time.sleep(0.05)
    finally:
        supervisor.stop()

    assert answer.status_code == 202
    assert answer.headers["location"] == f"{RUNS}/{started['id']}"
    assert started["status"] == "pending"
    assert started["started_at"] is started["finished_at"] is started["error_type"] is None
    assert run["request"] == {
        "split": "validation",
        "models": [
            {"name": "elo", "version": "1.1.0"},
            {"name": "reference", "version": "1.0.0"},
        ],
        "leagues": ["alpha"],
    }
    assert run["created_at"] == started["created_at"] < run["started_at"] < run["finished_at"]
    results = run["results"]
    assert "not an independent validation" in results["note"]
    assert [(item["league"], item["results"]) for item in results["data"]] == [("alpha", 224)]
    first, *_ = results["performance"]
    assert first["model"] == {"name": "elo", "version": "1.1.0", "role": "comparison"}
    assert (first["league"], first["season"], first["market"]) == (None, None, "1x2")
    assert first["split"] == "validation"
    assert "comparisons" not in first["metrics"]
    assert [item["model"] for item in first["comparisons"]] == ["reference"]
    assert first["limitations"]
    assert {item["season"] for item in results["performance"]} == {None, "2023/24"}
    # The official results are somewhere else, and still empty.
    assert client.get("/api/v1/models/performance?split=validation").json() == []


def test_everything_is_filled_in(client: TestClient, recorder: Recorder) -> None:
    body = {"split": "holdout", "leagues": ["gamma", "alpha", "beta"]}

    run = client.post(RUNS, json=body).json()

    assert [model["name"] for model in run["request"]["models"]] == [
        "dixon-coles",
        "poisson",
        "elo",
        "reference",
    ]
    # Always the same order, because the intervals depend a little on it.
    assert run["request"]["leagues"] == ["alpha", "beta", "gamma"]
    assert recorder.started == [run["id"]]


def test_leagues_have_the_order_of_the_command_line() -> None:
    assert sorted(["alpha", "la-liga", "premier-league"], key=league_order) == [
        "premier-league",
        "la-liga",
        "alpha",
    ]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "split"),
        ({"split": "training"}, "split"),
        # No way to choose settings, versions or seasons, not even the current one.
        ({"split": "holdout", "settings": {"k_factor": 30}}, "settings"),
        ({"split": "holdout", "season": 2026}, "season"),
        ({"split": "holdout", "seasons": [2026]}, "seasons"),
        ({"split": "2026"}, "split"),
        ({"split": "holdout", "models": [{"name": "elo", "k_factor": 30}]}, "models.0"),
        ({"split": "holdout", "models": ["elo 1.0.0"]}, "models.0"),
        ({"split": "holdout", "models": ["reference"]}, "models.0"),
        ({"split": "holdout", "models": []}, "models"),
        ({"split": "holdout", "models": ["elo", "elo"]}, "models"),
        ({"split": "holdout", "leagues": []}, "leagues"),
        ({"split": "holdout", "leagues": ["alpha", "alpha"]}, "leagues"),
        ({"split": "holdout", "leagues": ["Alpha; DROP TABLE"]}, "leagues.0"),
        ({"split": "holdout", "leagues": "alpha"}, "leagues"),
    ],
)
def test_invalid_requests(
    client: TestClient, recorder: Recorder, filled_engine: Engine, body: dict, field: str
) -> None:
    answer = client.post(RUNS, json=body)

    assert answer.status_code == 422
    error = answer.json()["error"]
    assert error["code"] == "invalid_request"
    assert field in [item["field"] for item in error["details"]]
    assert recorder.started == []
    assert count_runs(filled_engine) == 0


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"content": "not json", "headers": {"content-type": "application/json"}},
        # A page of another site can send this without asking the browser for permission.
        {"content": '{"split": "holdout"}', "headers": {"content-type": "text/plain"}},
        {"content": '{"split": "holdout"}'},
        {"json": REQUEST, "params": {"split": "holdout"}},
    ],
)
def test_requests_in_another_form(
    client: TestClient, recorder: Recorder, options: dict[str, Any]
) -> None:
    answer = client.post(RUNS, **options)

    assert answer.status_code == 422
    assert answer.json()["error"]["code"] == "invalid_request"
    assert recorder.started == []


def test_unknown_league(client: TestClient, recorder: Recorder) -> None:
    answer = client.post(RUNS, json={"split": "holdout", "leagues": ["alpha", "omega"]})

    assert (answer.status_code, answer.json()["error"]["code"]) == (404, "league_not_found")
    assert recorder.started == []


def test_league_without_results(client: TestClient, recorder: Recorder) -> None:
    """Also when no league is named: a missing one is never left out silently."""
    for body in ({"split": "holdout", "leagues": ["alpha", "old"]}, {"split": "validation"}):
        answer = client.post(RUNS, json=body)

        assert answer.status_code == 409
        error = answer.json()["error"]
        assert error["code"] == "no_results_to_evaluate"
        assert error["message"].endswith("for: old. Import them first.")
    assert recorder.started == []


@pytest.mark.parametrize("status", ["pending", "running"])
def test_second_run_is_refused(
    client: TestClient, recorder: Recorder, filled_engine: Engine, status: str
) -> None:
    first = client.post(RUNS, json=REQUEST).json()
    with filled_engine.connect() as process:
        if status == "running":
            with Session(filled_engine) as session, session.begin():
                claim_run(session, first["id"])
            process.execute(select(func.pg_advisory_lock(RUN_LOCK)))

        answer = client.post(RUNS, json={"split": "holdout", "leagues": ["beta"]})
        process.invalidate()

    assert answer.status_code == 409
    assert answer.json()["error"]["code"] == "backtest_already_running"
    assert recorder.started == [first["id"]]
    assert client.get(f"{RUNS}/{first['id']}").json()["status"] == status


def test_simultaneous_requests_start_one_run(
    client: TestClient, recorder: Recorder, filled_engine: Engine
) -> None:
    requests = 6

    def ask(barrier: threading.Barrier) -> int:
        barrier.wait()
        return client.post(RUNS, json=REQUEST).status_code

    for attempt in range(1, 11):
        barrier = threading.Barrier(requests)

        with ThreadPoolExecutor(requests) as pool:
            statuses = sorted(pool.map(ask, [barrier] * requests))

        assert statuses == [202] + [409] * (requests - 1)
        assert count_runs(filled_engine) == 1
        assert len(recorder.started) == attempt
        clear_runs(filled_engine)


def test_interrupted_run_does_not_block_the_next_one(
    client: TestClient, filled_engine: Engine
) -> None:
    first = client.post(RUNS, json=REQUEST).json()["id"]
    with Session(filled_engine) as session, session.begin():
        claim_run(session, first)

    second = client.post(RUNS, json=REQUEST)

    assert second.status_code == 202
    run = client.get(f"{RUNS}/{first}").json()
    assert (run["status"], run["error_type"], run["results"]) == ("failed", "interrupted", None)


def test_process_that_cannot_start(
    client: TestClient,
    recorder: Recorder,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail(engine: Engine, run_id: int) -> None:
        raise OSError("secret-value")

    monkeypatch.setattr(recorder, "start", fail)

    answer = client.post(RUNS, json=REQUEST)

    assert answer.status_code == 500
    assert answer.json()["error"]["code"] == "backtest_not_started"
    assert "did not start: OSError" in caplog.text
    assert "secret-value" not in answer.text + caplog.text
    (run,) = client.get(RUNS).json()["items"]
    assert (run["status"], run["error_type"], run["started_at"]) == ("failed", "not_started", None)
    # The next request is not blocked.
    monkeypatch.undo()
    assert client.post(RUNS, json=REQUEST).status_code == 202


def test_list_of_runs(client: TestClient, filled_engine: Engine) -> None:
    assert client.get(RUNS).json() == {"items": [], "total": 0, "limit": 20, "offset": 0}
    ids = [add_failed_run(filled_engine) for _ in range(3)]

    page = client.get(f"{RUNS}?limit=2&offset=1").json()

    assert [item["id"] for item in page["items"]] == [ids[1], ids[0]]
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 1)
    assert "results" not in page["items"][0]
    assert client.get(f"{RUNS}?limit=101").status_code == 422


@pytest.mark.parametrize(
    ("run_id", "status", "code"),
    [
        ("999999", 404, "run_not_found"),
        ("0", 422, "invalid_request"),
        ("x", 422, "invalid_request"),
    ],
)
def test_unknown_run(client: TestClient, run_id: str, status: int, code: str) -> None:
    answer = client.get(f"{RUNS}/{run_id}")

    assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)


def test_runs_cannot_be_changed_or_deleted(client: TestClient, filled_engine: Engine) -> None:
    run_id = add_failed_run(filled_engine)

    for method in ("put", "patch", "delete"):
        assert getattr(client, method)(f"{RUNS}/{run_id}").status_code == 405


def test_stopped_database(client: TestClient, recorder: Recorder) -> None:
    url = URL.create("postgresql+psycopg", "user", "secret-password", "127.0.0.1", 1, "none")
    app.dependency_overrides[get_engine] = lambda: build_engine(url)

    answer = client.post(RUNS, json=REQUEST)

    assert (answer.status_code, answer.json()["error"]["code"]) == (503, "database_unavailable")
    assert recorder.started == []


def test_api_closes_interrupted_runs_at_the_start_and_stops_the_process_at_the_end(
    client: TestClient,
    recorder: Recorder,
    filled_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(main, "get_engine", lambda: filled_engine)
    monkeypatch.setattr(main, "get_supervisor", lambda: recorder)
    run_id = client.post(RUNS, json=REQUEST).json()["id"]
    with Session(filled_engine) as session, session.begin():
        claim_run(session, run_id)

    with TestClient(app) as started:
        run = started.get(f"{RUNS}/{run_id}").json()
        assert recorder.stopped == 0

    assert (run["status"], run["error_type"]) == ("failed", "interrupted")
    assert recorder.stopped == 1


def test_api_stops_a_real_process_at_the_end(
    client: TestClient, filled_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    supervisor = BacktestSupervisor(slow_work.never_finish)
    app.dependency_overrides[get_supervisor] = lambda: supervisor
    monkeypatch.setattr(main, "get_engine", lambda: filled_engine)
    monkeypatch.setattr(main, "get_supervisor", lambda: supervisor)

    with TestClient(app) as started:
        run_id = started.post(RUNS, json=REQUEST).json()["id"]
        limit = time.monotonic() + 30
        while started.get(f"{RUNS}/{run_id}").json()["status"] != "running":
            assert time.monotonic() < limit
            time.sleep(0.05)

    run = client.get(f"{RUNS}/{run_id}").json()
    assert (run["status"], run["error_type"]) == ("failed", "interrupted")


def test_api_starts_without_a_database(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    url = URL.create("postgresql+psycopg", "user", "secret-password", "127.0.0.1", 1, "none")
    monkeypatch.setattr(main, "get_engine", lambda: build_engine(url))

    with TestClient(app) as started:
        assert started.get("/openapi.json").status_code == 200

    assert "were not checked: OperationalError" in caplog.text
    assert "secret-password" not in caplog.text


def test_waiting_run_is_left_alone_when_another_api_starts(
    client: TestClient, filled_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "get_engine", lambda: filled_engine)
    run_id = client.post(RUNS, json=REQUEST).json()["id"]

    main.close_interrupted_run()
    assert client.get(f"{RUNS}/{run_id}").json()["status"] == "pending"

    with Session(filled_engine) as session, session.begin():
        run = session.get_one(BacktestRun, run_id)
        run.created_at = datetime.now(UTC) - timedelta(minutes=5)
    main.close_interrupted_run()
    assert client.get(f"{RUNS}/{run_id}").json()["error_type"] == "interrupted"
