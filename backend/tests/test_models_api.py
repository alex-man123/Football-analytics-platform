"""Models and their performance through the API. All results are invented."""

from collections.abc import Callable, Iterator
from datetime import date
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_read_session
from app.evaluation.backtest import backtest, evaluate
from app.main import app
from app.models import DatasetSplit, EvaluationResult, ModelVersion, Season
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.service import create_models
from app.schemas.models import Market
from app.schemas.predictions import ModelName
from tests.invented import InventedMatches
from tests.league import make_league

type Read = Callable[..., list | dict]

VERDICT = {
    "model": "reference",
    "version": "1.0.0",
    "difference": -0.008,
    "low": -0.018,
    "high": 0.003,
    "verdict": "not_clear",
}


@pytest.fixture
def read(session: Session) -> Iterator[Read]:
    def ask(path: str, status: int = 200) -> list | dict:
        response = TestClient(app).get(f"/api/v1/models{path}")
        assert response.status_code == status, response.text
        return response.json()

    app.dependency_overrides[get_read_session] = lambda: session
    yield ask
    app.dependency_overrides.clear()


@pytest.fixture
def versions(session: Session) -> dict[str, ModelVersion]:
    """Saved in an order that is not the one of the answer."""
    names = ["reference 1.0.0", "elo 1.0.0", "poisson 1.1.0", "elo 1.1.0", "dixon-coles 1.1.0"]
    versions = {}
    for name in names:
        model, number = name.split()
        versions[name] = ModelVersion(name=model, version=number, configuration={"name": name})
    session.add_all(versions.values())
    session.flush()
    return versions


def add_result(
    session: Session,
    version: ModelVersion,
    season: Season | None = None,
    split: DatasetSplit = DatasetSplit.HOLDOUT,
    market: str = "1x2",
    metrics: dict | None = None,
) -> None:
    session.add(
        EvaluationResult(
            model_version_id=version.id,
            league_id=season.league_id if season else None,
            season_id=season.id if season else None,
            dataset_split=split,
            market=market,
            period_start=date(2024, 8, 16),
            period_end=date(2025, 5, 25),
            sample_size=380,
            metrics=metrics or {"log_loss": 0.99},
            configuration={},
            limitations="Only league results are used",
        )
    )
    session.flush()


def test_models_have_a_role(versions: dict[str, ModelVersion], read: Read) -> None:
    items = read("")

    assert [(item["name"], item["version"], item["role"]) for item in items] == [
        ("dixon-coles", "1.1.0", "main"),
        ("elo", "1.1.0", "comparison"),
        ("poisson", "1.1.0", "comparison"),
        ("elo", "1.0.0", "earlier_version"),
        ("reference", "1.0.0", "reference"),
    ]
    assert items[0]["configuration"] == {"name": "dixon-coles 1.1.0"}
    assert items[0]["training_info"] is None


def test_no_saved_models(read: Read) -> None:
    assert read("") == []
    assert read("/performance") == []


def test_performance_over_all_matches_has_the_saved_verdict(
    session: Session, versions: dict[str, ModelVersion], read: Read
) -> None:
    season = InventedMatches(session).season("alpha", 2024)
    version = versions["dixon-coles 1.1.0"]
    add_result(session, version, season)
    add_result(session, version, metrics={"log_loss": 0.97, "comparisons": [VERDICT]})

    (item,) = read("/performance")

    assert item["model"] == {"name": "dixon-coles", "version": "1.1.0", "role": "main"}
    assert (item["league"], item["season"]) == (None, None)
    assert item["metrics"] == {"log_loss": 0.97}
    assert item["comparisons"] == [VERDICT]
    assert (item["sample_size"], item["split"]) == (380, "holdout")
    assert (item["period_start"], item["period_end"]) == ("2024-08-16", "2025-05-25")
    assert item["limitations"] == "Only league results are used"


def test_performance_filters(
    session: Session, versions: dict[str, ModelVersion], read: Read
) -> None:
    invented = InventedMatches(session)
    main, elo = versions["dixon-coles 1.1.0"], versions["elo 1.1.0"]
    for league, year in (("beta", 2024), ("alpha", 2025), ("alpha", 2024)):
        for version in (elo, main):
            add_result(session, version, invented.season(league, year))
    add_result(session, main, invented.season("alpha", 2024), market="exact_score")
    add_result(session, main, invented.season("alpha", 2023), DatasetSplit.VALIDATION)
    add_result(session, main, None, DatasetSplit.VALIDATION)

    def found(query: str) -> list[tuple[str, str, str, str]]:
        return [
            (item["league"], item["season"], item["model"]["name"], item["market"])
            for item in read(f"/performance?{query}")
        ]

    assert found("league=beta") == [
        ("beta", "2024/25", "dixon-coles", "1x2"),
        ("beta", "2024/25", "elo", "1x2"),
    ]
    assert found("season=2024&market=1x2") == [
        ("alpha", "2024/25", "dixon-coles", "1x2"),
        ("alpha", "2024/25", "elo", "1x2"),
        ("beta", "2024/25", "dixon-coles", "1x2"),
        ("beta", "2024/25", "elo", "1x2"),
    ]
    assert found("league=alpha&season=2024&market=exact_score") == [
        ("alpha", "2024/25", "dixon-coles", "exact_score")
    ]
    assert found("league=alpha&split=validation") == [("alpha", "2023/24", "dixon-coles", "1x2")]
    # The season exists, but it is not part of the holdout.
    assert found("league=alpha&season=2023") == []
    assert found("split=validation") == [(None, None, "dixon-coles", "1x2")]


@pytest.mark.parametrize(
    ("query", "status", "problem"),
    [
        ("split=training", 422, "split"),
        ("market=corners", 422, "market"),
        ("season=24", 422, "season"),
        ("league=gamma", 404, "league_not_found"),
        ("season=1999", 404, "season_not_found"),
    ],
)
def test_invalid_filters(read: Read, query: str, status: int, problem: str) -> None:
    error = read(f"/performance?{query}", status=status)["error"]

    assert problem in ([item["field"] for item in error["details"]] or [error["code"]])


def test_documented_names_match_the_calculations() -> None:
    """The schemas repeat these names, so a new market or model must be added there too."""
    markets = evaluate(backtest(make_league(), DixonColesModel(), [2022]))

    assert list(get_args(Market)) == list(markets)
    assert list(get_args(ModelName)) == [model.name for model in create_models()]
