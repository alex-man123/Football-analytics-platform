"""Compare models and save their evaluation. All teams and scores are invented."""

from datetime import date

import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.evaluation import comparison
from app.evaluation.comparison import (
    has_promoted_team,
    is_same,
    label,
    models_to_compare,
    run_backtests,
    save_comparisons,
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

    assert save_evaluation(session, model, predictions, DatasetSplit.VALIDATION) == 14
    # Saving again adds nothing.
    assert save_evaluation(session, model, predictions, DatasetSplit.VALIDATION) == 0

    rows = session.scalars(select(EvaluationResult)).all()
    version = session.scalars(select(ModelVersion)).one()
    assert len(rows) == 14
    assert {row.market for row in rows} == {
        "1x2",
        "over_under_0.5",
        "over_under_1.5",
        "over_under_2.5",
        "over_under_3.5",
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


def read_all(session: Session) -> list[tuple[object, ...]]:
    """The evaluation exactly as it is in the database."""
    table = EvaluationResult.__table__
    return [tuple(row) for row in session.execute(select(table).order_by(table.c.id))]


def test_overall_results_have_verdicts_and_change_nothing_else(
    session: Session, leagues: None, results: pd.DataFrame
) -> None:
    models = {label(model): model for model in models_to_compare()}
    predictions = run_backtests(models, {"a": results, "b": results}, [2023])
    for name, model in models.items():
        save_evaluation(session, model, predictions[name], DatasetSplit.VALIDATION)
    before = read_all(session)

    # 7 models for 1x2, and the 5 that estimate goals for 6 other markets.
    assert save_comparisons(session, models, predictions, DatasetSplit.VALIDATION) == 7 + 5 * 6
    assert save_comparisons(session, models, predictions, DatasetSplit.VALIDATION) == 0
    # Saving the results per season again does not touch the overall ones either.
    everything = read_all(session)
    for name, model in models.items():
        save_evaluation(session, model, predictions[name], DatasetSplit.VALIDATION)

    assert read_all(session) == everything
    assert everything[: len(before)] == before
    overall = session.execute(
        select(EvaluationResult, ModelVersion)
        .join(ModelVersion)
        .where(EvaluationResult.season_id.is_(None))
    ).all()
    compared = {}
    for row, version in overall:
        assert row.league_id is None
        assert row.sample_size == 112
        others = [f"{item['model']} {item['version']}" for item in row.metrics["comparisons"]]
        compared[f"{version.name} {version.version}", row.market] = others
    assert compared["dixon-coles 1.1.0", "1x2"] == [
        "poisson 1.1.0",
        "elo 1.1.0",
        "reference 1.0.0",
    ]
    # Elo has no goal markets to compare with.
    assert compared["dixon-coles 1.1.0", "exact_score"] == ["poisson 1.1.0", "reference 1.0.0"]
    assert compared["dixon-coles 1.0.0", "1x2"] == ["reference 1.0.0"]
    assert compared["reference 1.0.0", "1x2"] == []


def test_different_result_is_an_error_and_not_an_overwrite(
    session: Session, leagues: None, results: pd.DataFrame
) -> None:
    model = EloModel()
    ((_, predictions),) = run_backtests({"m": model}, {"a": results}, [2023]).items()
    save_evaluation(session, model, predictions, DatasetSplit.VALIDATION)
    before = read_all(session)
    changed = predictions.assign(home=predictions["away"], away=predictions["home"])

    with pytest.raises(ValueError, match="1x2: the saved result differs from the new one"):
        save_evaluation(session, model, changed, DatasetSplit.VALIDATION)

    assert read_all(session) == before


@pytest.mark.parametrize(
    ("old", "new", "same"),
    [
        ({"a": [0.5, None]}, {"a": [0.5 + 1e-12, None]}, True),
        ({"a": 0.5}, {"a": 0.5001}, False),
        ({"a": 0.5}, {"a": None}, False),
        ({"a": 0.5}, {"a": 0.5, "b": 1}, False),
        ({"a": [1]}, {"a": [1, 2]}, False),
        ({"a": "better"}, {"a": "worse"}, False),
    ],
)
def test_same_results_allow_only_rounding(old: object, new: object, same: bool) -> None:
    assert is_same(old, new) is same


def test_training_info_is_written_once(
    session: Session, leagues: None, results: pd.DataFrame
) -> None:
    for model in (EloModel(TUNED_ELO, "1.1.0"), EloModel()):
        ((_, predictions),) = run_backtests({"m": model}, {"a": results}, [2023]).items()
        save_evaluation(session, model, predictions, DatasetSplit.VALIDATION)
    tuned, starting = session.scalars(select(ModelVersion).order_by(ModelVersion.id))

    assert tuned.training_info["settings_chosen_on_seasons"] == [2021, 2022, 2023]
    assert starting.training_info["settings_chosen_on_seasons"] == []
    for version in (tuned, starting):
        assert version.training_info["holdout_seasons"] == [2024, 2025]
        assert version.training_info["holdout_used_for_settings"] is False

    # What is already saved is not changed.
    starting.training_info = {"note": "written earlier"}
    session.flush()
    save_evaluation(session, EloModel(), predictions, DatasetSplit.VALIDATION)
    session.refresh(starting)
    assert starting.training_info == {"note": "written earlier"}
