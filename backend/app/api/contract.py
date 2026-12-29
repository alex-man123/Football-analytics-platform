"""The API contract used by the frontend. Run from backend: python -m app.api.contract

The TypeScript types are generated from the saved file, never written by hand.
"""

import json
from difflib import unified_diff
from pathlib import Path

from fastapi import FastAPI

from app.main import app

CONTRACT_FILE = Path(__file__).resolve().parents[3] / "frontend" / "openapi.json"


def contract_text(api: FastAPI) -> str:
    return json.dumps(api.openapi(), indent=2, ensure_ascii=False) + "\n"


def save_contract(api: FastAPI, file: Path) -> None:
    # Always the same line endings, so the file is identical on Windows and Linux.
    file.write_text(contract_text(api), encoding="utf-8", newline="\n")


def contract_changes(api: FastAPI, file: Path) -> list[str]:
    """Lines that differ between the saved contract and the API. Empty when they match."""
    saved = file.read_text(encoding="utf-8").splitlines()
    current = contract_text(api).splitlines()
    return list(unified_diff(saved, current, "saved contract", "current API", lineterm=""))


if __name__ == "__main__":
    save_contract(app, CONTRACT_FILE)
    print(f"Saved {CONTRACT_FILE}")
    print("Now run in frontend: npm run types:generate")
