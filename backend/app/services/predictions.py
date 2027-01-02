"""Saved predictions, and whether they can still be trusted.

Nothing is predicted here. The state of a prediction is calculated for each request: it
becomes old when new results arrive or are late, without anyone changing it.
"""

from collections.abc import Callable
from datetime import datetime
from functools import cache
from typing import Any

from sqlalchemy import ColumnElement, Select, func, select, tuple_
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from app.features.matches import load_results
from app.models import League, Match, MatchStatus, ModelVersion, Prediction, Season
from app.predictions.markets import GoalMarkets, OutcomeProbabilities
from app.predictions.service import PredictionInputs, create_models, describe_inputs
from app.schemas.common import Page
from app.schemas.matches import FixtureItem, MatchState
from app.schemas.predictions import (
    ExpectedGoals,
    MatchPredictions,
    PredictionDetail,
    PredictionQuery,
    PredictionState,
    PredictionSummary,
    StateReason,
    UpcomingPrediction,
)
from app.services.errors import NotFoundError
from app.services.freshness import read_freshness
from app.services.matches import describe_fixture, find_state, select_matches
from app.services.reference import chosen_seasons

CLOSED_REASONS: dict[MatchState, StateReason] = {
    "awaiting_result": "match_started",
    "finished": "match_started",
    "postponed": "match_postponed",
    "cancelled": "match_cancelled",
}


def list_predictions(
    session: Session, query: PredictionQuery, now: datetime
) -> Page[UpcomingPrediction]:
    """The newest prediction of one model for each match that has not started."""
    newest = aliased(Prediction, newest_predictions(is_in_use(query.model)).subquery())
    matches = (
        select_matches()
        .add_columns(newest, ModelVersion)
        .join(newest, newest.match_id == Match.id)
        .join(ModelVersion, newest.model_version_id == ModelVersion.id)
        .where(Match.status == MatchStatus.SCHEDULED, Match.kickoff_at > now)
    )
    if query.league is not None:
        matches = matches.where(Match.season_id.in_(chosen_seasons(session, query.league, None)))
    total = session.scalar(
        select(func.count()).select_from(matches.with_only_columns(Match.id).subquery())
    )
    # The ID makes the order complete, so no match is repeated between pages.
    rows = session.execute(
        matches.order_by(Match.kickoff_at, Match.id).limit(query.limit).offset(query.offset)
    )
    present = make_present_reader(session, now)
    return Page[UpcomingPrediction](
        items=[
            UpcomingPrediction(
                match=FixtureItem(**describe_fixture(match)),
                prediction=PredictionSummary(
                    **summarize(prediction, version, "upcoming", *present(match[1]))
                ),
            )
            for *match, prediction, version in rows
        ],
        total=total,
        limit=query.limit,
        offset=query.offset,
    )


def read_match_predictions(session: Session, match_id: int, now: datetime) -> MatchPredictions:
    row = session.execute(select_matches().where(Match.id == match_id)).one_or_none()
    if row is None:
        raise NotFoundError("match_not_found", f"There is no match with the ID {match_id}")
    status = find_state(row[0], now)
    wanted = [Prediction.match_id == match_id]
    if status == "upcoming":
        wanted.append(is_in_use())
    # Otherwise any version: what was predicted before the match does not change when the
    # models do.
    newest = aliased(Prediction, newest_predictions(*wanted).subquery())
    found = session.execute(
        select(newest, ModelVersion).join(ModelVersion, newest.model_version_id == ModelVersion.id)
    ).all()
    # Models that are no longer in use come last.
    order = {model.name: place for place, model in enumerate(create_models())}
    found = sorted(found, key=lambda item: (order.get(item[1].name, len(order)), item[1].name))
    present = make_present_reader(session, now)
    missing_reason = None
    if not found:
        missing_reason = "not_generated" if status == "upcoming" else "not_generated_before_kickoff"
    return MatchPredictions(
        match=FixtureItem(**describe_fixture(row)),
        status=status,
        predictions=[
            describe(prediction, version, status, *present(row[1])) for prediction, version in found
        ],
        missing_reason=missing_reason,
    )


def is_in_use(model_name: str | None = None) -> ColumnElement[bool]:
    """Condition for the model versions in use, or only for the one with this name."""
    versions = [
        (model.name, model.version)
        for model in create_models()
        if model_name in (None, model.name)
    ]
    return tuple_(ModelVersion.name, ModelVersion.version).in_(versions)


def newest_predictions(*conditions: ColumnElement[bool]) -> Select[tuple[Prediction]]:
    """The last prediction made before the kick-off, for each match and model."""
    return (
        select(Prediction)
        .join(ModelVersion, Prediction.model_version_id == ModelVersion.id)
        .join(Match, Prediction.match_id == Match.id)
        .where(
            # A match can be moved to an earlier time after it was predicted. The data cutoff
            # is never later than the generation, so it does not need its own condition.
            Prediction.generated_at < Match.kickoff_at,
            *conditions,
        )
        .ext(distinct_on(Prediction.match_id, ModelVersion.name))
        .order_by(
            Prediction.match_id,
            ModelVersion.name,
            Prediction.data_cutoff_at.desc(),
            # Two versions can have the same cutoff. Then the one saved last counts.
            Prediction.id.desc(),
        )
    )


def make_present_reader(
    session: Session, now: datetime
) -> Callable[[str], tuple[PredictionInputs, bool]]:
    """What a prediction made now would be based on, and whether the last import is old.

    Each league is read once per request, and only when it is needed.
    """

    @cache
    def read(league_code: str) -> tuple[PredictionInputs, bool]:
        league_id = session.scalars(select(League.id).where(League.code == league_code)).one()
        freshness = read_freshness(session, now)[league_id]
        inputs = describe_inputs(session, league_code, load_results(session, league_code), now)
        return inputs, "no_recent_import" in freshness.reasons

    return read


def find_prediction_state(
    used: PredictionInputs, status: MatchState, present: PredictionInputs, import_is_old: bool
) -> tuple[PredictionState, list[StateReason]]:
    # The match has the last word: its prediction can no longer be replaced.
    if status in CLOSED_REASONS:
        return "closed", [CLOSED_REASONS[status]]
    reasons: list[StateReason] = []
    if used.fingerprint != present.fingerprint:
        reasons.append("results_changed")
    if present.missing_results:
        reasons.append("missing_results")
    if present.conflicting_results:
        reasons.append("conflicting_results")
    if import_is_old:
        reasons.append("no_recent_import")
    if not reasons:
        return "current", reasons
    return "superseded" if "results_changed" in reasons else "outdated", reasons


def summarize(
    prediction: Prediction,
    version: ModelVersion,
    status: MatchState,
    present: PredictionInputs,
    import_is_old: bool,
) -> dict[str, Any]:
    used = PredictionInputs(**prediction.diagnostics["inputs"])
    state, reasons = find_prediction_state(used, status, present, import_is_old)
    is_normal = state == "current" and prediction.diagnostics["confidence"] == "normal"
    goals = None
    if prediction.expected_home_goals is not None:
        goals = ExpectedGoals(
            home=prediction.expected_home_goals, away=prediction.expected_away_goals
        )
    return {
        "model": version.name,
        "version": version.version,
        "generated_at": prediction.generated_at,
        "data_cutoff_at": prediction.data_cutoff_at,
        "state": state,
        "state_reasons": reasons,
        "confidence": "normal" if is_normal else "reduced",
        "outcome": OutcomeProbabilities(
            home=prediction.prob_home, draw=prediction.prob_draw, away=prediction.prob_away
        ),
        "expected_goals": goals,
        "most_likely_score": prediction.markets["exact_scores"][0] if prediction.markets else None,
        "warnings": prediction.warnings,
    }


def describe(
    prediction: Prediction,
    version: ModelVersion,
    status: MatchState,
    present: PredictionInputs,
    import_is_old: bool,
) -> PredictionDetail:
    markets = GoalMarkets(**prediction.markets) if prediction.markets else None
    hidden = {"inputs", "confidence"}  # They have their own fields.
    return PredictionDetail(
        **summarize(prediction, version, status, present, import_is_old),
        over_under=markets.over_under if markets else None,
        both_teams_to_score=markets.both_teams_to_score if markets else None,
        exact_scores=markets.exact_scores if markets else None,
        confidence_when_generated=prediction.diagnostics["confidence"],
        inputs=prediction.diagnostics["inputs"],
        diagnostics={
            key: value for key, value in prediction.diagnostics.items() if key not in hidden
        },
    )
