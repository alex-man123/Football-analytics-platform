from datetime import UTC, datetime, timedelta
from typing import Any

from app.data.resolution import Report, resolve
from app.models import MatchStatus, ValidationStatus

KICKOFF = datetime(2024, 1, 10, 20, 0, tzinfo=UTC)


def report(provider: str, score: tuple[int, int] | None = None, **changes: Any) -> Report:
    values: dict[str, Any] = {
        "provider": provider,
        "is_current": True,
        "kickoff_at": KICKOFF,
        "kickoff_confirmed": True,
        "status": MatchStatus.SCHEDULED if score is None else MatchStatus.FINISHED,
        "home_goals": score[0] if score else None,
        "away_goals": score[1] if score else None,
    }
    return Report(**(values | changes))


def test_equal_goalless_draws_are_verified() -> None:
    result = resolve([report("openfootball", (0, 0)), report("football-data", (0, 0))])

    assert (result.home_goals, result.away_goals) == (0, 0)
    assert result.validation_status is ValidationStatus.VERIFIED
    assert result.decisions == []


def test_different_scores_are_a_conflict_whatever_the_order() -> None:
    first = report("openfootball", (2, 1))
    second = report("football-data", (2, 2))

    result = resolve([first, second])

    assert result == resolve([second, first])
    assert result.validation_status is ValidationStatus.CONFLICT
    assert (result.home_goals, result.away_goals) == (2, 1)
    assert result.provider == "openfootball"
    assert result.decisions == [
        {
            "field": "score",
            "rule": "highest-priority provider, first reported result",
            "chosen": "2-1",
            "reported": [
                {"provider": "openfootball", "value": "2-1"},
                {"provider": "football-data", "value": "2-2"},
            ],
        }
    ]


def test_provider_that_changes_its_result_causes_a_conflict() -> None:
    result = resolve(
        [report("openfootball", (1, 0), is_current=False), report("openfootball", (1, 1))]
    )

    assert result.validation_status is ValidationStatus.CONFLICT
    assert (result.home_goals, result.away_goals) == (1, 0)


def test_result_wins_over_a_provider_that_is_late() -> None:
    result = resolve([report("openfootball"), report("football-data", (3, 1))])

    assert result.status is MatchStatus.FINISHED
    assert result.validation_status is ValidationStatus.VERIFIED
    assert result.provider == "football-data"


def test_cancelled_match_with_a_result_is_a_conflict() -> None:
    result = resolve(
        [report("openfootball", (3, 0)), report("football-data", status=MatchStatus.CANCELLED)]
    )

    assert result.validation_status is ValidationStatus.CONFLICT
    assert [decision["field"] for decision in result.decisions] == ["status"]


def test_withdrawn_result_is_a_conflict() -> None:
    result = resolve([report("openfootball", (3, 0), is_current=False), report("openfootball")])

    assert result.validation_status is ValidationStatus.CONFLICT


def test_schedule_prefers_football_data_but_needs_a_confirmed_time() -> None:
    other_time = KICKOFF + timedelta(hours=2)

    preferred = resolve([report("openfootball"), report("football-data", kickoff_at=other_time)])
    unconfirmed = resolve(
        [
            report("openfootball"),
            report("football-data", kickoff_at=other_time, kickoff_confirmed=False),
        ]
    )

    assert preferred.kickoff_at == other_time
    assert preferred.validation_status is ValidationStatus.PENDING
    assert unconfirmed.kickoff_at == KICKOFF


def test_postponed_status_comes_from_football_data() -> None:
    result = resolve([report("openfootball"), report("football-data", status=MatchStatus.POSTPONED)])

    assert result.status is MatchStatus.POSTPONED


def test_different_kickoff_is_recorded_but_result_stays_verified() -> None:
    result = resolve(
        [
            report("openfootball", (1, 0)),
            report("football-data", (1, 0), kickoff_at=KICKOFF + timedelta(days=1)),
        ]
    )

    assert result.validation_status is ValidationStatus.VERIFIED
    assert [decision["field"] for decision in result.decisions] == ["kickoff_at"]


def test_unknown_provider_has_the_lowest_priority() -> None:
    result = resolve([report("new-provider", (5, 5)), report("football-data", (1, 0))])

    assert result.provider == "football-data"


def test_last_report_counts_when_the_match_left_every_feed() -> None:
    result = resolve([report("openfootball", (1, 0), is_current=False)])

    assert (result.home_goals, result.away_goals) == (1, 0)
    assert result.validation_status is ValidationStatus.VERIFIED
