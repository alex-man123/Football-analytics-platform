"""The contract saved for the frontend must describe the API as it is now."""

from datetime import datetime
from pathlib import Path
from typing import Literal

import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.api.contract import CONTRACT_FILE, contract_changes, save_contract
from app.main import app


def test_the_saved_contract_matches_the_api() -> None:
    changes = contract_changes(app, CONTRACT_FILE)

    assert not changes, (
        "The API changed, but the contract of the frontend did not. Run\n"
        "  in backend:  python -m app.api.contract\n"
        "  in frontend: npm run types:generate\n\n" + "\n".join(changes[:60])
    )


# An invented API: the tests below change its answer, one incompatible change at a time.
class Answer(BaseModel):
    status: Literal["current", "outdated"]
    missing: int
    latest_at: datetime


class RenamedField(BaseModel):
    status: Literal["current", "outdated"]
    missing_results: int
    latest_at: datetime


class RemovedField(BaseModel):
    status: Literal["current", "outdated"]
    latest_at: datetime


class OtherType(BaseModel):
    status: Literal["current", "outdated"]
    missing: str
    latest_at: datetime


class OtherValues(BaseModel):
    status: Literal["current", "stale"]
    missing: int
    latest_at: datetime


class NowNullable(BaseModel):
    status: Literal["current", "outdated"]
    missing: int
    latest_at: datetime | None


class NowOptional(BaseModel):
    status: Literal["current", "outdated"]
    missing: int
    latest_at: datetime = None


def invented_api(answer: type[BaseModel], path: str = "/leagues") -> FastAPI:
    api = FastAPI()
    # The same name every time, so only the fields differ.
    named = type("Answer", (answer,), {"__module__": __name__})

    @api.get(path)
    def read() -> named:
        raise NotImplementedError

    return api


@pytest.fixture
def saved(tmp_path: Path) -> Path:
    file = tmp_path / "openapi.json"
    save_contract(invented_api(Answer), file)
    return file


def test_an_unchanged_api_has_no_changes(saved: Path) -> None:
    assert contract_changes(invented_api(Answer), saved) == []


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (RenamedField, '"missing_results"'),
        (RemovedField, '-          "missing"'),
        (OtherType, '+            "type": "string"'),
        (OtherValues, '"stale"'),
        (NowNullable, '"type": "null"'),
        (NowOptional, '-          "latest_at"'),
    ],
)
def test_an_incompatible_answer_is_found(
    saved: Path, answer: type[BaseModel], expected: str
) -> None:
    assert expected in "\n".join(contract_changes(invented_api(answer), saved))


def test_a_moved_endpoint_is_found(saved: Path) -> None:
    changes = contract_changes(invented_api(Answer, "/competitions"), saved)

    assert '-    "/leagues": {' in changes
    assert '+    "/competitions": {' in changes


def test_the_file_does_not_depend_on_the_operating_system(saved: Path) -> None:
    content = saved.read_bytes()

    assert b"\r" not in content
    assert content.endswith(b"}\n")
