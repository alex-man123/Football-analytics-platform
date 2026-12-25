"""Save predictions in a real database. All teams and scores are invented."""

import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DataSource,
    League,
    Match,
    MatchStatus,
    ModelVersion,
    Prediction,
    Season,
    Team,
    ValidationStatus,
)
from app.predictions.base import PredictionModel
from app.predictions.elo import EloModel, EloModelSettings
from app.predictions.poisson import PoissonModel
from app.predictions.service import create_models, predict_upcoming, save_predictions
from tests.league import make_league


@pytest.fixture
def now(session: Session) -> datetime:
    """Save an invented league. The last ten matches have not been played."""
    matches = make_league()
    source = DataSource(code="test-source", name="Test")
    league = League(code="test", name="Test", country="Testland")
    teams = {number: Team(name=f"Team {number}", country="Testland") for number in range(1, 9)}
    session.add_all([source, league, *teams.values()])
    session.flush()
    seasons = {
        year: Season(
            league_id=league.id,
            label=f"{year}/{year - 1999}",
            start_date=date(year, 8, 1),
            end_date=date(year + 1, 5, 31),
        )
        for year in (2020, 2021, 2022)
    }
    session.add_all(seasons.values())
    session.flush()
    for position, row in enumerate(matches.itertuples()):
        played = position < len(matches) - 10
        session.add(
            Match(
                season_id=seasons[row.season].id,
                home_team_id=teams[row.home_team_id].id,
                away_team_id=teams[row.away_team_id].id,
                kickoff_at=row.kickoff_at.to_pydatetime(),
                status=MatchStatus.FINISHED if played else MatchStatus.SCHEDULED,
                home_goals=int(row.home_goals) if played else None,
                away_goals=int(row.away_goals) if played else None,
                validation_status=ValidationStatus.VERIFIED if played else ValidationStatus.PENDING,
                data_source_id=source.id,
            )
        )
    session.flush()
    return matches["kickoff_at"].iloc[-10].to_pydatetime() - timedelta(minutes=1)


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
        "app.evaluation.comparison, app.evaluation.tuning, app.main; "
        "print([name for name in sys.modules if name.split('.')[0] in "
        "('httpx', 'requests', 'openai', 'google', 'groq', 'anthropic', 'ollama') "
        "or name.startswith(('app.agents', 'app.data'))])"
    )
    backend = Path(__file__).resolve().parents[1]

    answer = subprocess.run(
        [sys.executable, "-c", code], cwd=backend, capture_output=True, text=True, check=True
    )

    assert answer.stdout.strip() == "[]"
