"""Predictions through the API. All teams and scores are invented."""

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_now, get_read_session
from app.main import app
from app.models import Match, MatchStatus, ModelVersion, Prediction, ValidationStatus
from app.predictions.__main__ import generate
from app.predictions.elo import EloModel
from app.predictions.service import (
    PredictionInputs,
    create_models,
    predict_upcoming,
    save_predictions,
)
from app.services.predictions import find_prediction_state
from tests.league import save_league

type Read = Callable[..., dict]

HOUR = timedelta(hours=1)


@pytest.fixture
def now(session: Session) -> datetime:
    """One league with 10 upcoming matches, all of them predicted."""
    moment = save_league(session, "alpha")
    generate(session, ["alpha"], moment)
    return moment


@pytest.fixture
def read(session: Session, now: datetime) -> Iterator[Read]:
    """Ask the API at a chosen moment."""

    def ask(path: str = "", at: datetime = now, status: int = 200) -> dict:
        app.dependency_overrides[get_now] = lambda: at
        session.expire_all()
        response = TestClient(app).get(f"/api/v1/predictions{path}")
        assert response.status_code == status, response.text
        return response.json()

    app.dependency_overrides[get_read_session] = lambda: session
    yield ask
    app.dependency_overrides.clear()


def upcoming(session: Session) -> list[Match]:
    return list(
        session.scalars(
            select(Match)
            .where(Match.status == MatchStatus.SCHEDULED)
            .order_by(Match.kickoff_at, Match.id)
        )
    )


def newest_result(session: Session) -> Match:
    return session.scalars(
        select(Match)
        .where(Match.status == MatchStatus.FINISHED)
        .order_by(Match.kickoff_at.desc(), Match.id.desc())
    ).first()


def judge(prediction: dict) -> tuple[str, list[str], str]:
    return prediction["state"], prediction["state_reasons"], prediction["confidence"]


# The list


def test_list_shows_the_saved_numbers(session: Session, read: Read, now: datetime) -> None:
    page = read()

    assert (page["total"], len(page["items"])) == (10, 10)
    assert [item["match"]["id"] for item in page["items"]] == [m.id for m in upcoming(session)]
    for item in page["items"]:
        saved, version = session.execute(
            select(Prediction, ModelVersion)
            .join(ModelVersion)
            .where(Prediction.match_id == item["match"]["id"], ModelVersion.name == "dixon-coles")
        ).one()
        shown = item["prediction"]
        assert (shown["model"], shown["version"]) == (version.name, version.version)
        assert shown["outcome"] == {
            "home": saved.prob_home,
            "draw": saved.prob_draw,
            "away": saved.prob_away,
        }
        assert shown["expected_goals"] == {
            "home": saved.expected_home_goals,
            "away": saved.expected_away_goals,
        }
        assert shown["most_likely_score"] == saved.markets["exact_scores"][0]
        assert datetime.fromisoformat(shown["generated_at"]) == saved.generated_at
        assert datetime.fromisoformat(shown["data_cutoff_at"]) == saved.data_cutoff_at == now
        assert judge(shown) == ("current", [], "normal")


def test_list_can_show_another_model(read: Read) -> None:
    items = read("?model=elo")["items"]

    assert {item["prediction"]["model"] for item in items} == {"elo"}
    # Elo does not estimate goals, and nothing is invented for it.
    assert {item["prediction"]["expected_goals"] for item in items} == {None}
    assert {item["prediction"]["most_likely_score"] for item in items} == {None}


def test_pages_cover_all_matches_once(session: Session, read: Read) -> None:
    pages = [read(f"?limit=4&offset={offset}") for offset in (0, 4, 8, 12)]

    assert [len(page["items"]) for page in pages] == [4, 4, 2, 0]
    assert {page["total"] for page in pages} == {10}
    ids = [item["match"]["id"] for page in pages for item in page["items"]]
    assert ids == [match.id for match in upcoming(session)]


def test_list_is_filtered_by_league(session: Session, read: Read, now: datetime) -> None:
    save_league(session, "beta")
    # Not predicted yet, so there is nothing to show.
    assert read("?league=beta")["total"] == 0
    generate(session, ["beta"], now)

    assert read()["total"] == 20
    beta = read("?league=beta")
    assert beta["total"] == 10
    assert {item["match"]["league"] for item in beta["items"]} == {"beta"}
    assert read("?league=gamma", status=404)["error"]["code"] == "league_not_found"


def test_only_matches_that_have_not_started_are_listed(
    session: Session, read: Read, now: datetime
) -> None:
    matches = upcoming(session)
    matches[-1].status = MatchStatus.POSTPONED
    matches[-2].status = MatchStatus.CANCELLED
    session.flush()
    first = matches[0].kickoff_at
    started = sum(match.kickoff_at <= first for match in matches)

    assert read()["total"] == 8
    assert read(at=first)["total"] == 8 - started


def test_only_the_newest_prediction_of_the_version_in_use_counts(
    session: Session, read: Read, now: datetime
) -> None:
    old_version = EloModel()
    later = now + timedelta(seconds=20)
    save_predictions(
        session, old_version, predict_upcoming(session, old_version, "alpha", later), later
    )
    newest_result(session).home_goals += 1
    session.flush()
    latest = now + timedelta(seconds=10)
    generate(session, ["alpha"], latest)

    page = read("?model=elo", at=now + timedelta(seconds=30))

    assert page["total"] == 10
    for item in page["items"]:
        assert item["prediction"]["version"] == "1.1.0"
        assert datetime.fromisoformat(item["prediction"]["generated_at"]) == latest
        assert item["prediction"]["state"] == "current"


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("?model=reference", "model"),
        ("?model=ELO", "model"),
        ("?limit=0", "limit"),
        ("?limit=101", "limit"),
        ("?offset=-1", "offset"),
        ("?league=Premier League", "league"),
        ("/0", "match_id"),
        ("/abc", "match_id"),
        ("/99999999999", "match_id"),
    ],
)
def test_invalid_requests(read: Read, query: str, field: str) -> None:
    details = read(query, status=422)["error"]["details"]

    assert [item["field"] for item in details] == [field]


# One match


def test_match_shows_all_markets_of_every_model(session: Session, read: Read) -> None:
    match = upcoming(session)[0]
    answer = read(f"/{match.id}")

    assert (answer["match"]["id"], answer["status"]) == (match.id, "upcoming")
    assert answer["missing_reason"] is None
    assert [item["model"] for item in answer["predictions"]] == [
        model.name for model in create_models()
    ]
    for shown in answer["predictions"]:
        saved = session.scalars(
            select(Prediction)
            .join(ModelVersion)
            .where(Prediction.match_id == match.id, ModelVersion.name == shown["model"])
        ).one()
        markets = saved.markets or {}
        for name in ("over_under", "both_teams_to_score", "exact_scores"):
            assert shown[name] == markets.get(name)
        assert shown["warnings"] == saved.warnings
        assert shown["inputs"] == saved.diagnostics["inputs"]
        assert shown["diagnostics"] | {
            "inputs": shown["inputs"],
            "confidence": shown["confidence"],
        } == saved.diagnostics
    main = answer["predictions"][0]
    assert [item["line"] for item in main["over_under"]] == [0.5, 1.5, 2.5, 3.5]
    assert sum(item["probability"] for item in main["exact_scores"]) == pytest.approx(1)


def test_match_without_predictions_says_why(session: Session, read: Read, now: datetime) -> None:
    save_league(session, "beta")
    match = upcoming(session)[-1]
    session.execute(Prediction.__table__.delete().where(Prediction.match_id == match.id))
    played = newest_result(session)

    before = read(f"/{match.id}")
    assert (before["predictions"], before["missing_reason"]) == ([], "not_generated")
    # A result from before the first prediction can never get one.
    after = read(f"/{played.id}")
    assert after["status"] == "finished"
    assert (after["predictions"], after["missing_reason"]) == ([], "not_generated_before_kickoff")


def test_unknown_match(read: Read) -> None:
    assert read("/2147483647", status=404)["error"]["code"] == "match_not_found"


# The state


def test_conflicts_make_predictions_outdated(session: Session, read: Read, now: datetime) -> None:
    """Also when the predictions are made again after the conflicts appear."""
    results = session.scalars(
        select(Match)
        .where(Match.status == MatchStatus.FINISHED)
        .order_by(Match.kickoff_at.desc())
        .limit(20)
    ).all()
    for match in results:
        match.validation_status = ValidationStatus.CONFLICT
    session.flush()

    shown = [item["prediction"] for item in read()["items"]]
    assert {judge(item)[0] for item in shown} == {"superseded"}
    assert {tuple(item["state_reasons"]) for item in shown} == {
        ("results_changed", "conflicting_results")
    }

    generate(session, ["alpha"], now + timedelta(seconds=10))
    for item in read(at=now + timedelta(seconds=20))["items"]:
        assert judge(item["prediction"]) == ("outdated", ["conflicting_results"], "reduced")


def test_conflict_with_a_later_date_appears_after_the_prediction(
    session: Session, read: Read, now: datetime
) -> None:
    """One provider reported the result. Later, another one moves the match to a future day."""
    match = newest_result(session)
    save_league(session, "beta")
    generate(session, ["beta"], now)
    original = match.kickoff_at

    def shown(league: str, seconds: int) -> set[tuple[str, tuple[str, ...], str]]:
        items = read(f"?league={league}", at=now + timedelta(seconds=seconds))["items"]
        assert len(items) == 10
        answers = [judge(item["prediction"]) for item in items]
        return {(state, tuple(reasons), confidence) for state, reasons, confidence in answers}

    assert shown("alpha", 0) == {("current", (), "normal")}

    match.validation_status = ValidationStatus.CONFLICT
    match.kickoff_at = now + timedelta(days=60)
    session.flush()
    reasons = ("results_changed", "conflicting_results")
    assert shown("alpha", 1) == {("superseded", reasons, "reduced")}
    generate(session, ["alpha", "beta"], now + timedelta(seconds=2))
    assert shown("alpha", 3) == {("outdated", ("conflicting_results",), "reduced")}
    assert shown("beta", 3) == {("current", (), "normal")}

    match.validation_status, match.kickoff_at = ValidationStatus.VERIFIED, original
    session.flush()
    generate(session, ["alpha", "beta"], now + timedelta(seconds=4))
    assert shown("alpha", 5) == {("current", (), "normal")}


def test_missing_results_make_predictions_outdated(
    session: Session, read: Read, now: datetime
) -> None:
    """Nothing in the database changes. Only time passes."""
    first = upcoming(session)[0].kickoff_at

    assert judge(read(at=first - timedelta(seconds=1))["items"][0]["prediction"])[0] == "current"
    for item in read(at=first)["items"]:
        assert judge(item["prediction"]) == ("outdated", ["missing_results"], "reduced")

    # A prediction made now is not current either.
    generate(session, ["alpha"], first)
    for item in read(at=first)["items"]:
        assert judge(item["prediction"]) == ("outdated", ["missing_results"], "reduced")


def test_new_result_supersedes_until_predictions_are_made_again(
    session: Session, read: Read, now: datetime
) -> None:
    matches = upcoming(session)
    first = matches[0].kickoff_at
    for match in matches:
        if match.kickoff_at == first:
            match.status, match.home_goals, match.away_goals = MatchStatus.FINISHED, 0, 0
            match.validation_status = ValidationStatus.VERIFIED
    session.flush()
    # The rest of the round starts within three hours. Look only at what the results change.
    for match in upcoming(session):
        match.kickoff_at += timedelta(days=1)
    session.flush()

    # A result counts three hours after the kick-off.
    just_before, known = first + 3 * HOUR - timedelta(seconds=1), first + 3 * HOUR
    assert judge(read(at=just_before)["items"][0]["prediction"]) == ("current", [], "normal")
    assert judge(read(at=known)["items"][0]["prediction"]) == (
        "superseded",
        ["results_changed"],
        "reduced",
    )
    generate(session, ["alpha"], known)
    assert judge(read(at=known)["items"][0]["prediction"]) == ("current", [], "normal")


def test_leagues_do_not_influence_each_other(session: Session, read: Read, now: datetime) -> None:
    save_league(session, "beta")
    generate(session, ["beta"], now)

    def states() -> dict[str, set[str]]:
        return {
            league: {item["prediction"]["state"] for item in read(f"?league={league}")["items"]}
            for league in ("alpha", "beta")
        }

    assert states() == {"alpha": {"current"}, "beta": {"current"}}
    # The newest result by ID is from the second league.
    newest_result(session).validation_status = ValidationStatus.CONFLICT
    session.flush()
    assert states() == {"alpha": {"current"}, "beta": {"superseded"}}


def test_saved_cold_start_stays_visible(session: Session, read: Read) -> None:
    for row in session.scalars(select(Prediction)):
        row.diagnostics = {**row.diagnostics, "confidence": "reduced"}
    session.flush()

    assert judge(read()["items"][0]["prediction"]) == ("current", [], "reduced")


@pytest.mark.parametrize(
    ("status", "shown_status", "reason"),
    [
        (MatchStatus.SCHEDULED, "awaiting_result", "match_started"),
        (MatchStatus.FINISHED, "finished", "match_started"),
        (MatchStatus.POSTPONED, "postponed", "match_postponed"),
        (MatchStatus.CANCELLED, "cancelled", "match_cancelled"),
    ],
)
def test_closed_match_keeps_its_last_prediction(
    session: Session, read: Read, status: MatchStatus, shown_status: str, reason: str
) -> None:
    match = upcoming(session)[0]
    match.status = status
    if status is MatchStatus.FINISHED:
        match.home_goals, match.away_goals = 1, 1
        match.validation_status = ValidationStatus.VERIFIED
    session.flush()

    answer = read(f"/{match.id}", at=match.kickoff_at + HOUR)

    assert answer["status"] == shown_status
    assert len(answer["predictions"]) == 3
    for prediction in answer["predictions"]:
        assert judge(prediction) == ("closed", [reason], "reduced")


def test_prediction_from_after_the_kickoff_is_never_shown(
    session: Session, read: Read, now: datetime
) -> None:
    """A match can be moved to an earlier time after it was predicted."""
    match = upcoming(session)[-1]
    match.kickoff_at = now - HOUR
    session.flush()

    answer = read(f"/{match.id}")

    assert answer["predictions"] == []
    assert answer["missing_reason"] == "not_generated_before_kickoff"


def test_all_reasons_are_given_together() -> None:
    used = PredictionInputs(
        fingerprint="a", results=1, latest_result_at=None, missing_results=0, conflicting_results=0
    )
    present = used.model_copy(
        update={"fingerprint": "b", "missing_results": 2, "conflicting_results": 1}
    )

    assert find_prediction_state(used, "upcoming", present, import_is_old=True) == (
        "superseded",
        ["results_changed", "missing_results", "conflicting_results", "no_recent_import"],
    )
    assert find_prediction_state(used, "upcoming", used, import_is_old=True) == (
        "outdated",
        ["no_recent_import"],
    )
    assert find_prediction_state(used, "upcoming", used, import_is_old=False) == ("current", [])
    # Late results do not matter for a match that has started.
    assert find_prediction_state(used, "finished", present, import_is_old=True) == (
        "closed",
        ["match_started"],
    )
