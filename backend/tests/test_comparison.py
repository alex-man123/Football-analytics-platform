"""Compare models and save their evaluation. All teams and scores are invented."""

from datetime import date

import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.evaluation import comparison
from app.evaluation.comparison import (
    has_promoted_team,
    label,
    models_to_compare,
    run_backtests,
    save_evaluation,
)
from app.models import DatasetSplit, EvaluationResult, League, ModelVersion, Season
from app.predictions.dixon_coles import DixonColesModel
from app.predictions.elo import EloModel, EloModelSettings
from app.predictions.service import create_models
from app.predictions.tuned import TUNED_ELO, TUNED_GOALS
from tests.league import make_league_with_promotion


@pytest.fixture(scope="module")
def results() -> pd.DataFrame:
    """Invented seasons 2020 to 2023, so the last one is the validation season."""
    return make_league_with_promotion()


@pytest.fixture(autouse=True)
def one_process(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(comparison.os, "cpu_count", lambda: 1)


@pytest.fixture
def leagues(session: Session) -> None:
    for code in ("a", "b"):
        league = League(code=code, name=code, country="Testland")
        session.add(league)
        session.flush()
        session.add(
            Season(
                league_id=league.id,
                label="2023/24",
                start_date=date(2023, 7, 1),
                end_date=date(2024, 6, 30),
            )
        )
    session.flush()


def test_frozen_settings_have_not_changed() -> None:
    """Version 1.1.0 was evaluated on the holdout with these values. New values need a new version."""
    goals = {
        "training_days": 1095,
        "half_life_days": 730,
        "average_team_weight": 5,
        "newcomer_strength": "learned",
        "minimum_training_matches": 100,
    }
    ratings = {
        "initial_rating": 1500,
        "k_factor": 20,
        "home_advantage": 60,
        "season_regression": 0,
        "promoted_strategy": "bottom_quarter",
        "promoted_offset": 0,
    }

    assert TUNED_GOALS.model_dump(include=set(goals)) == goals
    assert TUNED_ELO.ratings.model_dump() == ratings


def test_comparison_contains_frozen_models_starting_versions_and_reference() -> None:
    labels = [label(model) for model in models_to_compare()]

    assert labels[:3] == ["dixon-coles 1.1.0", "poisson 1.1.0", "elo 1.1.0"]
    assert sorted(labels[3:]) == [
        "dixon-coles 1.0.0",
        "elo 1.0.0",
        "poisson 1.0.0",
        "reference 1.0.0",
    ]
    assert [label(model) for model in create_models()] == labels[:3]


def test_all_models_predict_the_same_matches(results: pd.DataFrame) -> None:
    models = {label(model): model for model in models_to_compare()}
    predictions = run_backtests(models, {"a": results, "b": results}, [2023])

    assert list(predictions) == list(models)
    for rows in predictions.values():
        assert rows["league"].tolist() == ["a"] * 56 + ["b"] * 56
        assert rows["match_id"].tolist() == predictions["reference 1.0.0"]["match_id"].tolist()


def test_promoted_matches_are_found(results: pd.DataFrame) -> None:
    flags = has_promoted_team(results, results)
    first = results["season"] == 2020

    # Nothing is known about promotion in the first season.
    assert not flags[first].any()
    # The new team plays 14 matches in each later season.
    assert flags.groupby(results["season"]).sum().tolist() == [0, 14, 14, 14]


def test_evaluation_is_saved_per_league_season_and_market(
    session: Session, leagues: None, results: pd.DataFrame
) -> None:
    model = DixonColesModel()
    ((_, predictions),) = run_backtests(
        {"m": model}, {"a": results, "b": results}, [2023]
    ).items()

    assert save_evaluation(session, model, predictions, DatasetSplit.VALIDATION) == 8
    # Saving again replaces the rows.
    assert save_evaluation(session, model, predictions, DatasetSplit.VALIDATION) == 8

    rows = session.scalars(select(EvaluationResult)).all()
    version = session.scalars(select(ModelVersion)).one()
    assert len(rows) == 8
    assert {row.market for row in rows} == {
        "1x2",
        "over_under_2.5",
        "both_teams_to_score",
        "exact_score",
    }
    assert all(row.sample_size == 56 and row.model_version_id == version.id for row in rows)
    assert all(row.configuration["model"] == model.configuration for row in rows)
    assert all(row.limitations for row in rows)
    outcome = next(row for row in rows if row.market == "1x2")
    assert {"log_loss", "brier_score", "calibration", "calibration_error"} <= set(outcome.metrics)


def test_versions_are_kept_apart(session: Session, leagues: None, results: pd.DataFrame) -> None:
    for model in (EloModel(), EloModel(TUNED_ELO, "1.1.0")):
        ((_, predictions),) = run_backtests({"m": model}, {"a": results}, [2023]).items()
        save_evaluation(session, model, predictions, DatasetSplit.VALIDATION)

    assert len(session.scalars(select(EvaluationResult)).all()) == 2
    with pytest.raises(ValueError, match="other settings"):
        save_evaluation(
            session,
            EloModel(EloModelSettings(initial_draw_rate=0.3)),
            predictions,
            DatasetSplit.VALIDATION,
        )


def test_wrong_split_is_refused(session: Session, results: pd.DataFrame) -> None:
    model = EloModel()
    ((_, predictions),) = run_backtests({"m": model}, {"a": results}, [2023]).items()

    with pytest.raises(ValueError, match="outside"):
        save_evaluation(session, model, predictions, DatasetSplit.HOLDOUT)
