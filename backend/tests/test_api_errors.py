"""Every error has the same shape and shows nothing internal."""

import logging
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, Engine, text
from sqlalchemy.exc import InternalError, ProgrammingError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import Session

from app.api.dependencies import get_read_session
from app.db.engine import build_engine, get_engine
from app.main import app
from app.schemas.common import ErrorResponse

ENDPOINTS = [
    "leagues",
    "seasons",
    "teams",
    "teams/1/form",
    "fixtures",
    "matches/1",
    "data-quality",
    "predictions",
    "predictions/1",
    "models",
    "models/performance",
    "backtesting/runs",
    "backtesting/runs/1",
]


@pytest.fixture
def client() -> Iterator[TestClient]:
    # Without raise_server_exceptions=False, the test would see the exception itself
    # instead of the answer that a real client gets.
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def fail_with(error: Exception) -> None:
    def broken_session() -> Session:
        raise error

    app.dependency_overrides[get_read_session] = broken_session


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_stopped_database(
    client: TestClient, caplog: pytest.LogCaptureFixture, endpoint: str
) -> None:
    # Port 1 has no database behind it, so the connection fails.
    dead_url = URL.create("postgresql+psycopg", "user", "secret-password", "127.0.0.1", 1, "none")
    app.dependency_overrides[get_engine] = lambda: build_engine(dead_url)

    response = client.get(f"/api/v1/{endpoint}")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_unavailable",
            "message": "The database is not available.",
            "details": [],
        }
    }
    assert f"Database error at /api/v1/{endpoint}: OperationalError" in caplog.text
    assert "secret-password" not in caplog.text
    assert "127.0.0.1" not in caplog.text


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (PoolTimeoutError("no free connection"), 503, "database_unavailable"),
        # For example, a table is missing because the migrations were not applied.
        (ProgrammingError("SELECT secret-value", {}, Exception()), 500, "internal_error"),
        (InternalError("SELECT secret-value", {}, Exception()), 500, "internal_error"),
        (RuntimeError("secret-value"), 500, "internal_error"),
    ],
)
def test_infrastructure_errors_hide_the_details(
    client: TestClient, caplog: pytest.LogCaptureFixture, error: Exception, status: int, code: str
) -> None:
    fail_with(error)

    with caplog.at_level(logging.DEBUG, logger="app"):
        response = client.get("/api/v1/teams")

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "secret-value" not in response.text
    assert "secret-value" not in caplog.text


@pytest.mark.parametrize(
    ("query", "status", "problem"),
    [
        ("SELECT :value FROM missing_table", 500, "ProgrammingError, SQLSTATE 42P01"),
        ("SELECT CAST(:value AS integer)", 500, "DataError, SQLSTATE 22P02"),
        # Stopped by the time limit set below.
        ("SELECT pg_sleep(5), :value", 503, "OperationalError, SQLSTATE 57014"),
    ],
)
def test_log_shows_the_cause_of_a_database_error_without_values(
    client: TestClient,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    query: str,
    status: int,
    problem: str,
) -> None:
    # In a variable, because the log shows lines of code, but not values.
    value = "secret-value"

    def broken_session() -> None:
        with Session(engine) as session:
            session.execute(text("SET LOCAL statement_timeout = 50"))
            session.execute(text(query), {"value": value})

    app.dependency_overrides[get_read_session] = broken_session

    response = client.get("/api/v1/teams?search=abc")

    assert response.status_code == status
    assert set(response.json()["error"]) == {"code", "message", "details"}
    assert f"Database error at /api/v1/teams: {problem}" in caplog.text
    # The place is needed only for mistakes in the code.
    assert ("in broken_session" in caplog.text) == (status == 500)
    assert "secret-value" not in caplog.text
    assert "secret-value" not in response.text


def test_database_can_recover(client: TestClient, engine: Engine) -> None:
    fail_with(PoolTimeoutError("no free connection"))
    assert client.get("/api/v1/leagues").status_code == 503

    app.dependency_overrides.clear()
    app.dependency_overrides[get_engine] = lambda: engine
    assert client.get("/api/v1/leagues").status_code == 200


def test_unknown_address_and_wrong_method(client: TestClient) -> None:
    unknown = client.get("/api/v1/nothing")
    wrong = client.post("/api/v1/leagues")

    assert (unknown.status_code, unknown.json()["error"]["code"]) == (404, "not_found")
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (405, "method_not_allowed")
    assert wrong.headers["allow"] == "GET"
    for response in (unknown, wrong):
        ErrorResponse.model_validate(response.json())


@pytest.mark.parametrize("path", ENDPOINTS)
def test_unknown_parameters_are_refused(client: TestClient, engine: Engine, path: str) -> None:
    app.dependency_overrides[get_engine] = lambda: engine

    response = client.get(f"/api/v1/{path}?leage=la-liga")

    assert response.status_code == 422
    details = response.json()["error"]["details"]
    assert details == [{"field": "leage", "message": "Extra inputs are not permitted"}]


def test_get_requests_cannot_change_the_database(engine: Engine) -> None:
    generator = get_read_session(engine)
    session = next(generator)
    with pytest.raises(InternalError, match="read-only"):
        session.execute(text("DELETE FROM teams"))
    generator.close()

    # The same connection can write again after the request.
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM teams WHERE id = -1"))


def test_errors_are_documented(client: TestClient) -> None:
    document = client.get("/openapi.json").json()

    for endpoint, expected in {
        "leagues": {"200", "422", "503"},
        "seasons": {"200", "404", "422", "503"},
        "teams": {"200", "404", "422", "503"},
        "teams/{team_id}/form": {"200", "404", "422", "503"},
        "fixtures": {"200", "404", "422", "503"},
        "matches/{match_id}": {"200", "404", "422", "503"},
        "data-quality": {"200", "422", "503"},
        "predictions": {"200", "404", "422", "503"},
        "predictions/{match_id}": {"200", "404", "422", "503"},
        "models": {"200", "422", "503"},
        "models/performance": {"200", "404", "422", "503"},
        "backtesting/runs": {"200", "422", "503"},
        "backtesting/runs/{run_id}": {"200", "404", "422", "503"},
        "POST backtesting/runs": {"202", "404", "409", "422", "500", "503"},
    }.items():
        method, _, path = endpoint.rpartition(" ")
        operation = document["paths"][f"/api/v1/{path}"][method.lower() or "get"]
        responses = operation["responses"]
        assert set(responses) == expected
        for status in expected - {"200", "202"}:
            schema = responses[status]["content"]["application/json"]["schema"]
            assert schema == {"$ref": "#/components/schemas/ErrorResponse"}
    # The default error format of FastAPI is not used anywhere.
    assert "HTTPValidationError" not in document["components"]["schemas"]


def test_api_does_not_load_network_or_llm_code() -> None:
    """The API only reads the database. Imports from providers stay on the command line."""
    code = (
        "import sys, app.main; "
        "print([name for name in sys.modules if name.split('.')[0] in "
        "('httpx', 'requests', 'openai', 'google', 'groq', 'anthropic', 'ollama') "
        "or name.startswith(('app.agents', 'app.data.providers', 'app.data.importer'))])"
    )
    backend = Path(__file__).resolve().parents[1]

    answer = subprocess.run(
        [sys.executable, "-c", code], cwd=backend, capture_output=True, text=True, check=True
    )

    assert answer.stdout.strip() == "[]"
