"""The calculation of a run. All teams and scores are invented."""

import json
from typing import Any

import pandas as pd
import pytest
from sqlalchemy import Engine, event, select, text
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.evaluation import run
from app.evaluation.comparison import (
    is_same,
    label,
    run_backtests,
    save_comparisons,
    save_evaluation,
)
from app.evaluation.run import calculate, runnable_models
from app.evaluation.splits import SPLIT_SEASONS, results_for
from app.features.matches import load_results, portable_fingerprint
from app.models import DatasetSplit, EvaluationResult, League, ModelVersion, Season
from tests.league import make_league

ALL = [label(model) for model in runnable_models()]
FAST = ["elo 1.1.0", "reference 1.0.0"]


def performance(
    engine: Engine, split: DatasetSplit, league: str, labels: list[str] = FAST
) -> list[dict[str, Any]]:
    """Without the league, to compare leagues with each other."""
    items = calculate(engine, split, labels, [league])["performance"]
    return [{**item, "league": None} for item in items]


def test_only_the_models_in_use_and_the_reference_can_run() -> None:
    assert ALL == ["dixon-coles 1.1.0", "poisson 1.1.0", "elo 1.1.0", "reference 1.0.0"]


def test_numbers_are_the_ones_of_the_command_line(filled_engine: Engine) -> None:
    split = DatasetSplit.VALIDATION
    leagues = ["alpha", "beta"]
    found = calculate(filled_engine, split, ALL, leagues)

    with Session(filled_engine) as session:
        # The same steps as in "python -m app.evaluation compare validation --save".
        results = {code: results_for(load_results(session, code), split) for code in leagues}
        models = {label(model): model for model in runnable_models()}
        predictions = run_backtests(models, results, SPLIT_SEASONS[split], workers=1)
        for name, model in models.items():
            save_evaluation(session, model, predictions[name], split)
        save_comparisons(session, models, predictions, split)
        official = {
            (version.name, version.version, league, season and int(season[:4]), row.market): row
            for row, version, league, season in session.execute(
                select(EvaluationResult, ModelVersion, League.code, Season.label)
                .join(ModelVersion, EvaluationResult.model_version_id == ModelVersion.id)
                .outerjoin(League, EvaluationResult.league_id == League.id)
                .outerjoin(Season, EvaluationResult.season_id == Season.id)
            )
        }
        # The rows must stay readable after the rollback.
        session.expunge_all()
        session.rollback()

    calculated = {
        (item["model"], item["version"], item["league"], item["season"], item["market"]): item
        for item in found["performance"]
    }
    # 7 markets for three models and 1 for Elo, over all matches and for two seasons.
    assert len(found["performance"]) == len(calculated) == 22 * 3
    assert calculated.keys() == official.keys()
    for key, item in calculated.items():
        assert is_same(official[key].metrics, item["metrics"]), key
        assert item["sample_size"] == official[key].sample_size
        assert item["period_start"] == official[key].period_start.isoformat()
        assert item["period_end"] == official[key].period_end.isoformat()
    # What will be saved is exactly what was calculated.
    assert json.loads(json.dumps(found, allow_nan=False)) == found


def test_validation_does_not_depend_on_later_seasons(filled_engine: Engine) -> None:
    """In beta, every match after 2023/24 has an absurd score."""
    split = DatasetSplit.VALIDATION

    assert is_same(
        performance(filled_engine, split, "alpha", ALL),
        performance(filled_engine, split, "beta", ALL),
    )


def test_holdout_does_not_depend_on_the_current_season(filled_engine: Engine) -> None:
    """In gamma, every match of 2026/27 has an absurd score."""
    split = DatasetSplit.HOLDOUT
    alpha = performance(filled_engine, split, "alpha")

    assert {item["season"] for item in alpha} == {None, 2024, 2025}
    assert is_same(alpha, performance(filled_engine, split, "gamma"))
    # The test can see a difference: beta has other scores inside the holdout.
    assert not is_same(alpha, performance(filled_engine, split, "beta"))


@pytest.mark.parametrize(
    ("split", "last_season"), [(DatasetSplit.VALIDATION, 2023), (DatasetSplit.HOLDOUT, 2025)]
)
def test_later_results_are_not_even_loaded(
    filled_engine: Engine, split: DatasetSplit, last_season: int
) -> None:
    results, _ = run.read_results(filled_engine, split, ["alpha"])

    assert results["alpha"]["season"].max() == last_season


def test_calculation_only_reads(filled_engine: Engine) -> None:
    statements = []

    def note(connection, cursor, statement, *others) -> None:
        statements.append(statement.split()[0].upper())

    event.listen(filled_engine, "before_cursor_execute", note)
    try:
        calculate(filled_engine, DatasetSplit.VALIDATION, FAST, ["alpha"])
    finally:
        event.remove(filled_engine, "before_cursor_execute", note)

    assert set(statements) == {"SELECT"}


def test_postgresql_refuses_changes_during_the_reading(
    filled_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def write(session: Session, code: str) -> pd.DataFrame:
        session.execute(text("DELETE FROM evaluation_results"))

    monkeypatch.setattr(run, "load_results", write)

    with pytest.raises(InternalError, match="read-only"):
        calculate(filled_engine, DatasetSplit.VALIDATION, FAST, ["alpha"])


def test_all_results_come_from_one_snapshot(
    filled_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A score corrected after the first league was read is not seen in the second one."""

    def correct(goals: int) -> None:
        with filled_engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE matches SET home_goals = home_goals + :goals WHERE id = "
                    "(SELECT min(m.id) FROM matches m JOIN seasons s ON s.id = m.season_id "
                    "JOIN leagues l ON l.id = s.league_id WHERE l.code = 'beta')"
                ),
                {"goals": goals},
            )

    def load_then_import(session: Session, code: str) -> pd.DataFrame:
        results = load_results(session, code)
        if code == "alpha":
            correct(+1)
        return results

    before, _ = run.read_results(filled_engine, DatasetSplit.VALIDATION, ["beta"])
    monkeypatch.setattr(run, "load_results", load_then_import)
    try:
        during, _ = run.read_results(filled_engine, DatasetSplit.VALIDATION, ["alpha", "beta"])
        after, _ = run.read_results(filled_engine, DatasetSplit.VALIDATION, ["beta"])
    finally:
        correct(-1)

    assert during["beta"].equals(before["beta"])
    assert not after["beta"].equals(before["beta"])


def test_fingerprint_does_not_depend_on_the_database() -> None:
    results = make_league()
    names = {number: f"Team {number}" for number in range(1, 9)}
    # The same league in a database that was filled in another order.
    other = results.assign(
        match_id=1000 - results["match_id"],
        home_team_id=90 - results["home_team_id"],
        away_team_id=90 - results["away_team_id"],
    ).sort_values(["kickoff_at", "match_id"], ignore_index=True)
    other_names = {90 - number: name for number, name in names.items()}
    fingerprint = portable_fingerprint(results, names)

    assert other["home_team_id"].tolist() != results["home_team_id"].tolist()
    assert portable_fingerprint(other, other_names) == fingerprint
    assert len(fingerprint) == 64


@pytest.mark.parametrize("change", ["goal", "removed", "moved", "season", "team"])
def test_fingerprint_changes_with_the_results(change: str) -> None:
    results = make_league()
    names = {number: f"Team {number}" for number in range(1, 9)}
    changed = results.copy()
    if change == "goal":
        changed.loc[5, "home_goals"] += 1
    elif change == "removed":
        changed = changed.drop(index=5)
    elif change == "moved":
        changed.loc[5, "kickoff_at"] += pd.Timedelta(minutes=1)
    elif change == "season":
        changed.loc[5, "season"] += 1
    else:
        names[3] = "Another team"

    before = portable_fingerprint(results, {n: f"Team {n}" for n in range(1, 9)})
    assert portable_fingerprint(changed, names) != before


def test_data_of_a_run_is_described(filled_engine: Engine) -> None:
    runs = [
        calculate(filled_engine, DatasetSplit.VALIDATION, FAST, leagues)["data"]
        for leagues in (["alpha"], ["alpha"], ["beta", "alpha"])
    ]

    assert runs[0] == runs[1]
    # Each league has its own fingerprint, so runs with other leagues can be compared too.
    assert [item["league"] for item in runs[2]] == ["beta", "alpha"]
    assert runs[2][1] == runs[0][0]
    assert runs[0][0]["results"] == 56 * 4
    assert runs[0][0]["latest_result_at"].startswith("2023-")
