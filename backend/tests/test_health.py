from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, Engine

from app.db.engine import build_engine, get_engine
from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_is_ok_when_database_answers(client: TestClient, engine: Engine) -> None:
    app.dependency_overrides[get_engine] = lambda: engine

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_is_degraded_when_database_is_down(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    # Port 1 has no database behind it, so the connection fails.
    dead_url = URL.create("postgresql+psycopg", "user", "secret-password", "127.0.0.1", 1, "none")
    app.dependency_overrides[get_engine] = lambda: build_engine(dead_url)

    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable"}
    assert "Database health check failed" in caplog.text
    assert "secret-password" not in caplog.text


def test_health_is_documented_in_openapi(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert set(paths["/api/v1/health"]["get"]["responses"]) == {"200", "503"}
