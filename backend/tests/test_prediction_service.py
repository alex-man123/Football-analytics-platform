"""Save predictions in a real database. All teams and scores are invented."""

import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.features.matches import (
    known_matches,
    load_fixtures,
    load_results,
    results_fingerprint,
)
from app.models import (
    League,
    Match,
    MatchStatus,
    ModelVersion,
    Prediction,
    Season,
    ValidationStatus,
)
from app.predictions.__main__ import generate
from app.predictions.base import InsufficientDataError, PredictionModel
from app.predictions.elo import EloModel, EloModelSettings
from app.predictions.poisson import PoissonModel
from app.predictions.service import (
    create_models,
    make_fixtures,
    predict_upcoming,
    save_predictions,
)
from tests.league import save_league


@pytest.fixture
def now(session: Session) -> datetime:
    return save_league(session, "test")


@pytest.mark.parametrize("model", [*create_models(), PoissonModel(), EloModel()])
def test_predictions_are_saved_with_their_origin(
    session: Session, now: datetime, model: PredictionModel
) -> None:
    predictions = predict_upcoming(session, model, "test", now, limit=3)
    save_predictions(session, model, predictions, now)

    saved = session.scalars(select(Prediction).order_by(Prediction.id)).all()
    version = session.scalars(select(ModelVersion)).one()
    assert len(saved) == 3
    assert (version.name, version.version) == (model.name, model.version)
    assert version.configuration == model.configuration
    for prediction, row in zip(predictions, saved, strict=True):
        assert row.data_cutoff_at == now
        assert row.prob_home + row.prob_draw + row.prob_away == pytest.approx(1)
        assert row.prob_draw == prediction.outcome.draw
        assert row.diagnostics["confidence"] == "normal"
        assert (row.markets is None) == (model.name == "elo")


def test_missing_results_cause_a_warning(session: Session, now: datetime) -> None:
    clean = predict_upcoming(session, EloModel(), "test", now, limit=1)
    late = predict_upcoming(session, EloModel(), "test", now + timedelta(days=9), limit=1)

    assert not any("missing_results" in warning for warning in clean[0].warnings)
    assert any("missing_results: not up to date" in warning for warning in late[0].warnings)
    assert clean[0].confidence == "normal"
    assert late[0].confidence == "reduced"


def newest_results(session: Session, count: int) -> list[Match]:
    return list(
        session.scalars(
            select(Match)
            .where(Match.status == MatchStatus.FINISHED)
            .order_by(Match.kickoff_at.desc(), Match.id.desc())
            .limit(count)
        )
    )


def test_conflicts_cause_their_own_warning(session: Session, now: datetime) -> None:
    """No result is missing, but the newest ones cannot be used."""
    for match in newest_results(session, 20):
        match.validation_status = ValidationStatus.CONFLICT
    session.flush()

    (prediction,) = predict_upcoming(session, EloModel(), "test", now, limit=1)

    assert prediction.confidence == "reduced"
    assert [text for text in prediction.warnings if "results" in text] == [
        "conflicting_results: 20 results are not used, because the reports about them "
        "contradict each other"
    ]
    inputs = prediction.diagnostics["inputs"]
    assert (inputs["missing_results"], inputs["conflicting_results"]) == (0, 20)


@pytest.mark.parametrize(
    ("validation", "moved"),
    [
        # One provider reports a result, another one a later day for the same match.
        (ValidationStatus.CONFLICT, timedelta(days=60)),
        (ValidationStatus.REJECTED, timedelta(0)),
    ],
)
def test_disputed_result_warns_only_its_own_league(
    session: Session, now: datetime, validation: ValidationStatus, moved: timedelta
) -> None:
    match = newest_results(session, 1)[0]
    save_league(session, "other")
    match.validation_status = validation
    match.kickoff_at += moved
    session.flush()

    for model in create_models():
        (warned,) = predict_upcoming(session, model, "test", now, limit=1)
        (other,) = predict_upcoming(session, model, "other", now, limit=1)

        assert warned.confidence == "reduced"
        assert [text.partition(":")[0] for text in warned.warnings] == ["conflicting_results"]
        assert warned.diagnostics["inputs"]["conflicting_results"] == 1
        assert (other.confidence, other.warnings) == ("normal", ())
        # The warning changes nothing else: the numbers are those of the model alone.
        results = load_results(session, "test")
        model.fit(results, now)
        fixtures = make_fixtures(load_fixtures(session, "test", now).head(1))
        plain = model.predict(fixtures[0])
        assert (warned.outcome, warned.markets) == (plain.outcome, plain.markets)


@pytest.mark.parametrize("status", [MatchStatus.POSTPONED, MatchStatus.CANCELLED])
def test_match_without_a_result_is_not_a_conflict(
    session: Session, now: datetime, status: MatchStatus
) -> None:
    last = session.scalars(
        select(Match).where(Match.status == MatchStatus.SCHEDULED).order_by(Match.kickoff_at.desc())
    ).first()
    last.status = status
    session.flush()

    (prediction,) = predict_upcoming(session, EloModel(), "test", now, limit=1)

    assert (prediction.confidence, prediction.warnings) == ("normal", ())


def test_inputs_say_what_the_prediction_is_based_on(session: Session, now: datetime) -> None:
    (prediction,) = predict_upcoming(session, EloModel(), "test", now, limit=1)

    known = known_matches(load_results(session, "test"), now)
    inputs = prediction.diagnostics["inputs"]
    assert inputs["fingerprint"] == results_fingerprint(known)
    assert inputs["results"] == len(known) == prediction.diagnostics["training_matches"]
    assert datetime.fromisoformat(inputs["latest_result_at"]) == known["kickoff_at"].max()


def test_fingerprint_follows_the_known_results(session: Session, now: datetime) -> None:
    def fingerprint(moment: datetime = now) -> str:
        session.flush()
        return results_fingerprint(known_matches(load_results(session, "test"), moment))

    original = fingerprint()
    # Time alone changes nothing.
    assert fingerprint(now + timedelta(days=30)) == original

    match = newest_results(session, 1)[0]
    match.home_goals += 1
    corrected = fingerprint()
    match.home_goals -= 1
    match.validation_status = ValidationStatus.CONFLICT
    withdrawn = fingerprint()
    match.validation_status = ValidationStatus.VERIFIED
    # So little that the order of the matches stays the same.
    match.kickoff_at += timedelta(seconds=1)
    moved = fingerprint()
    match.kickoff_at -= timedelta(seconds=1)

    assert len({original, corrected, withdrawn, moved}) == 4
    assert fingerprint() == original


def count_saved(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Prediction))


def test_generate_covers_every_league_match_and_model(session: Session, now: datetime) -> None:
    save_league(session, "other")
    generate(session, ["test", "other"], now)

    assert count_saved(session) == 2 * 10 * 3
    assert session.scalar(select(func.count(Prediction.match_id.distinct()))) == 20
    rows = session.scalars(select(Prediction)).all()
    assert all(row.generated_at == row.data_cutoff_at == now for row in rows)
    # The two leagues have different results behind them.
    assert len({row.diagnostics["inputs"]["fingerprint"] for row in rows}) == 2


def test_generate_again_saves_nothing_without_new_data(session: Session, now: datetime) -> None:
    generate(session, ["test"], now)
    before = session.execute(select(Prediction.__table__).order_by(Prediction.id)).all()

    generate(session, ["test"], now)
    generate(session, ["test"], now + timedelta(seconds=30))

    assert session.execute(select(Prediction.__table__).order_by(Prediction.id)).all() == before


def test_corrected_result_gives_new_predictions(session: Session, now: datetime) -> None:
    generate(session, ["test"], now)
    first = session.execute(select(Prediction.__table__).order_by(Prediction.id)).all()
    match = newest_results(session, 1)[0]

    match.home_goals += 1
    session.flush()
    generate(session, ["test"], now + timedelta(seconds=10))
    assert count_saved(session) == 60

    # Undoing the correction brings back old data, but not an up-to-date prediction.
    match.home_goals -= 1
    session.flush()
    generate(session, ["test"], now + timedelta(seconds=20))
    assert count_saved(session) == 90

    rows = session.execute(select(Prediction.__table__).order_by(Prediction.id)).all()
    assert rows[:30] == first


def test_new_kind_of_warning_gives_new_predictions(session: Session, now: datetime) -> None:
    """The results used are the same, but the saved confidence would be wrong."""
    generate(session, ["test"], now)
    # The first upcoming match has started, so 9 matches remain for each model.
    started = now + timedelta(minutes=2)
    remaining = len(predict_upcoming(session, EloModel(), "test", started))
    assert 0 < remaining < 10

    generate(session, ["test"], started)
    assert count_saved(session) == 30 + 3 * remaining

    # Later more matches have started. Only the number in the warning is different.
    kickoffs = session.scalars(
        select(Match.kickoff_at)
        .where(Match.status == MatchStatus.SCHEDULED)
        .order_by(Match.kickoff_at)
    ).all()
    later = next(kickoff for kickoff in kickoffs if kickoff > started)
    old, new = (
        predict_upcoming(session, EloModel(), "test", moment, limit=1)[0].warnings
        for moment in (started, later)
    )
    assert old != new
    generate(session, ["test"], later)
    assert count_saved(session) == 30 + 3 * remaining


def test_generate_saves_nothing_when_one_league_fails(session: Session, now: datetime) -> None:
    save_league(session, "other")
    for match in session.scalars(
        select(Match).where(
            Match.season_id.in_(seasons_of("other")), Match.status == MatchStatus.FINISHED
        )
    ):
        match.validation_status = ValidationStatus.CONFLICT
    session.flush()

    with pytest.raises(InsufficientDataError):
        generate(session, ["test", "other"], now)

    assert count_saved(session) == 0


def seasons_of(code: str) -> Select[tuple[int]]:
    return select(Season.id).join(League, Season.league_id == League.id).where(League.code == code)


def test_no_fixtures_give_no_predictions(session: Session, now: datetime) -> None:
    after_the_end = now + timedelta(days=900)

    assert predict_upcoming(session, EloModel(), "test", after_the_end, limit=5) == []


def test_new_settings_need_a_new_version(session: Session, now: datetime) -> None:
    save_predictions(session, EloModel(), [], now)
    changed = EloModel(EloModelSettings(initial_draw_rate=0.3))

    with pytest.raises(ValueError, match="other settings"):
        save_predictions(session, changed, [], now)


def test_calculations_do_not_load_network_or_llm_code() -> None:
    """The numbers must never depend on an LLM or on any other external service."""
    code = (
        "import sys, app.features.team_form, app.features.season_table, app.predictions.service, "
        "app.evaluation.comparison, app.evaluation.tuning; "
        "print([name for name in sys.modules if name.split('.')[0] in "
        "('httpx', 'requests', 'openai', 'google', 'groq', 'anthropic', 'ollama') "
        "or name.startswith(('app.agents', 'app.data'))])"
    )
    backend = Path(__file__).resolve().parents[1]

    answer = subprocess.run(
        [sys.executable, "-c", code], cwd=backend, capture_output=True, text=True, check=True
    )

    assert answer.stdout.strip() == "[]"
