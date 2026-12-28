"""Check the rules that the database itself enforces.

Team names and scores below are made-up test values, not real football data.
"""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.models import (
    BacktestRun,
    BacktestStatus,
    DataSource,
    DatasetSplit,
    EvaluationResult,
    League,
    Match,
    MatchStatus,
    ModelVersion,
    Prediction,
    Season,
    Team,
    TeamExternalMapping,
    ValidationStatus,
)

KICKOFF = datetime(2024, 1, 10, 20, 0, tzinfo=UTC)


@pytest.fixture
def match(session: Session) -> Match:
    """A saved scheduled match, together with everything it refers to."""
    source = DataSource(code="test-source", name="Test source")
    league = League(code="test-league", name="Test League", country="Testland")
    home = Team(name="Home Team", country="Testland")
    away = Team(name="Away Team", country="Testland")
    session.add_all([source, league, home, away])
    session.flush()
    season = Season(
        league_id=league.id, label="2023/24", start_date=date(2023, 8, 1), end_date=date(2024, 5, 31)
    )
    session.add(season)
    session.flush()
    new_match = Match(
        season_id=season.id,
        home_team_id=home.id,
        away_team_id=away.id,
        kickoff_at=KICKOFF,
        status=MatchStatus.SCHEDULED,
        data_source_id=source.id,
        external_id="match-1",
    )
    session.add(new_match)
    session.flush()
    return new_match


@pytest.fixture
def model_version(session: Session) -> ModelVersion:
    version = ModelVersion(name="test-model", version="1", configuration={})
    session.add(version)
    session.flush()
    return version


def make_prediction(match: Match, version: ModelVersion, **changes: Any) -> Prediction:
    values: dict[str, Any] = {
        "match_id": match.id,
        "model_version_id": version.id,
        "data_cutoff_at": KICKOFF - timedelta(hours=1),
        "prob_home": 0.5,
        "prob_draw": 0.3,
        "prob_away": 0.2,
    }
    return Prediction(**(values | changes))


def assert_rejected(session: Session, constraint: str) -> None:
    """Saving must fail because of this exact constraint, not for another reason."""
    with pytest.raises(IntegrityError) as error:
        session.flush()
    assert error.value.orig.diag.constraint_name == constraint


def test_new_match_gets_default_values(session: Session, match: Match) -> None:
    session.refresh(match)

    assert match.validation_status is ValidationStatus.PENDING
    assert match.imported_at.utcoffset() == timedelta(0)
    assert match.home_goals is None


def test_goalless_draw_is_a_valid_finished_match(session: Session, match: Match) -> None:
    match.status = MatchStatus.FINISHED
    match.home_goals = 0
    match.away_goals = 0
    session.flush()
    session.refresh(match)

    assert (match.home_goals, match.away_goals) == (0, 0)


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"status": MatchStatus.FINISHED}, "ck_matches_finished_has_score"),
        ({"home_goals": 1}, "ck_matches_goals_both_or_none"),
        ({"home_goals": -1, "away_goals": 0}, "ck_matches_goals_not_negative"),
    ],
)
def test_invalid_match_is_rejected(
    session: Session, match: Match, changes: dict[str, Any], constraint: str
) -> None:
    for name, value in changes.items():
        setattr(match, name, value)

    assert_rejected(session, constraint)


def test_team_cannot_play_itself(session: Session, match: Match) -> None:
    match.away_team_id = match.home_team_id

    assert_rejected(session, "ck_matches_different_teams")


def test_duplicate_match_is_rejected(session: Session, match: Match) -> None:
    session.add(
        Match(
            season_id=match.season_id,
            home_team_id=match.home_team_id,
            away_team_id=match.away_team_id,
            kickoff_at=KICKOFF + timedelta(days=1),
            status=MatchStatus.SCHEDULED,
            data_source_id=match.data_source_id,
            external_id="match-2",
        )
    )

    assert_rejected(session, "uq_matches_season_id_home_team_id_away_team_id")


def test_match_needs_an_existing_season(session: Session, match: Match) -> None:
    match.season_id = -1

    assert_rejected(session, "fk_matches_season_id_seasons")


def test_external_team_id_is_unique_per_provider(session: Session, match: Match) -> None:
    for team_id in (match.home_team_id, match.away_team_id):
        session.add(
            TeamExternalMapping(
                team_id=team_id,
                data_source_id=match.data_source_id,
                external_id="same-id",
                external_name="Same name",
            )
        )

    assert_rejected(session, "uq_team_external_mappings_data_source_id_external_id")


def test_kickoff_is_converted_to_utc(session: Session, match: Match) -> None:
    match.kickoff_at = datetime(2024, 7, 1, 21, 0, tzinfo=timezone(timedelta(hours=2)))
    session.flush()
    session.refresh(match)

    assert match.kickoff_at == datetime(2024, 7, 1, 19, 0, tzinfo=UTC)
    assert match.kickoff_at.utcoffset() == timedelta(0)


def test_kickoff_without_time_zone_is_rejected(session: Session, match: Match) -> None:
    match.kickoff_at = datetime(2024, 7, 1, 21, 0)

    with pytest.raises(StatementError, match="must have a time zone"):
        session.flush()


def test_valid_prediction_is_saved(
    session: Session, match: Match, model_version: ModelVersion
) -> None:
    prediction = make_prediction(match, model_version)
    session.add(prediction)
    session.flush()
    session.refresh(prediction)

    assert prediction.warnings == []
    assert prediction.expected_home_goals is None


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"prob_home": 0.6}, "ck_predictions_probabilities_sum_to_one"),
        ({"prob_home": 1.2, "prob_draw": -0.4}, "ck_predictions_probabilities_in_range"),
        ({"prob_home": float("nan")}, "ck_predictions_probabilities_in_range"),
        (
            {"generated_at": KICKOFF, "data_cutoff_at": KICKOFF + timedelta(hours=1)},
            "ck_predictions_cutoff_not_after_generation",
        ),
    ],
)
def test_invalid_prediction_is_rejected(
    session: Session,
    match: Match,
    model_version: ModelVersion,
    changes: dict[str, Any],
    constraint: str,
) -> None:
    session.add(make_prediction(match, model_version, **changes))

    assert_rejected(session, constraint)


def test_evaluation_period_must_be_in_order(session: Session, model_version: ModelVersion) -> None:
    session.add(
        EvaluationResult(
            model_version_id=model_version.id,
            dataset_split=DatasetSplit.VALIDATION,
            market="1x2",
            period_start=date(2024, 5, 1),
            period_end=date(2023, 8, 1),
            sample_size=1,
            metrics={},
            configuration={},
        )
    )

    assert_rejected(session, "ck_evaluation_results_period_in_order")


BEFORE, AFTER = datetime(2020, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("status", "changes", "constraint"),
    [
        ("pending", {"started_at": AFTER}, "started_has_time"),
        ("running", {}, "started_has_time"),
        ("running", {"started_at": AFTER, "finished_at": AFTER}, "finished_has_time"),
        ("running", {"started_at": BEFORE}, "times_in_order"),
        ("completed", {"started_at": AFTER, "finished_at": AFTER}, "completed_has_results"),
        ("completed", {"started_at": AFTER, "results": {}}, "finished_has_time"),
        ("completed", {"finished_at": AFTER, "results": {}}, "started_has_time"),
        ("failed", {"finished_at": AFTER}, "failed_has_error"),
        ("failed", {"finished_at": BEFORE, "error_type": "x"}, "times_in_order"),
        # A failed run never has results, not even from a late process.
        (
            "failed",
            {"finished_at": AFTER, "error_type": "x", "results": {}},
            "completed_has_results",
        ),
        ("pending", {"error_type": "x"}, "failed_has_error"),
    ],
)
def test_impossible_states_of_a_run_are_refused(
    session: Session, status: str, changes: dict[str, Any], constraint: str
) -> None:
    session.add(BacktestRun(status=BacktestStatus(status), request={}, **changes))

    assert_rejected(session, f"ck_backtest_runs_{constraint}")


@pytest.mark.parametrize("second", ["pending", "running"])
def test_only_one_run_can_be_active(session: Session, second: str) -> None:
    finished = {"finished_at": AFTER, "error_type": "interrupted"}
    session.add_all(BacktestRun(status="failed", request={}, **finished) for _ in range(2))
    session.add(BacktestRun(request={}))
    session.flush()

    started_at = AFTER if second == "running" else None
    session.add(BacktestRun(status=second, request={}, started_at=started_at))

    assert_rejected(session, "uq_backtest_runs_active")
