from datetime import UTC, datetime, timedelta
from itertools import product
from typing import Any

import pytest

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


def test_every_conflict_keeps_the_reported_result() -> None:
    """The warnings look for conflicts only among finished matches."""
    states = [
        {"score": (1, 0)},
        {"score": (2, 0)},
        *({"status": status} for status in MatchStatus if status is not MatchStatus.FINISHED),
    ]
    dates = [KICKOFF, KICKOFF + timedelta(days=60)]
    conflicts = 0
    for first, second in product(product(states, dates, [True, False]), repeat=2):
        for provider in ("openfootball", "football-data"):
            result = resolve(
                [
                    report("openfootball", kickoff_at=first[1], is_current=first[2], **first[0]),
                    report(provider, kickoff_at=second[1], is_current=second[2], **second[0]),
                ]
            )
            if result.validation_status is ValidationStatus.CONFLICT:
                conflicts += 1
                assert result.status is MatchStatus.FINISHED
                assert any(decision.get("problem") for decision in result.decisions)
    assert conflicts > 100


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
            "problem": "The reported results are different",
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


@pytest.mark.parametrize(
    ("change", "confirmed", "disputed"),
    [
        (timedelta(hours=1), True, False),
        (timedelta(hours=-12), True, False),
        # Midnight between the two times does not matter.
        (timedelta(hours=5), True, False),
        (timedelta(hours=12, seconds=1), True, True),
        (timedelta(days=-1), True, True),
        (timedelta(hours=1), False, False),
        (timedelta(hours=-20), False, False),
        (timedelta(hours=4), False, True),
    ],
)
def test_only_another_day_puts_a_result_in_doubt(
    change: timedelta, confirmed: bool, disputed: bool
) -> None:
    first = report("openfootball", (1, 0))
    second = report(
        "football-data", (1, 0), kickoff_at=KICKOFF + change, kickoff_confirmed=confirmed
    )

    for result in (resolve([first, second]), resolve([second, first])):
        assert (result.validation_status is ValidationStatus.CONFLICT) == disputed
        # The difference is listed once. Without a confirmed time there is nothing to compare.
        assert [(decision["field"], "problem" in decision) for decision in result.decisions] == (
            [("kickoff_at", disputed)] if disputed or confirmed else []
        )


def test_other_day_is_explained() -> None:
    result = resolve(
        [
            report("openfootball", (1, 0)),
            report(
                "football-data", kickoff_at=KICKOFF + timedelta(days=31), kickoff_confirmed=False
            ),
        ]
    )

    assert result.kickoff_at == KICKOFF
    assert result.decisions == [
        {
            "field": "kickoff_at",
            "problem": "There is a result, but the providers give the match different days",
            "rule": "a confirmed time, then the highest-priority provider for the schedule",
            "chosen": "2024-01-10T20:00:00+00:00",
            "reported": [
                {"provider": "openfootball", "value": "2024-01-10T20:00:00+00:00"},
                {"provider": "football-data", "value": "2024-02-10"},
            ],
        }
    ]


def test_provider_can_correct_its_own_date() -> None:
    old = report("openfootball", (1, 0), is_current=False)
    corrected = report("openfootball", (1, 0), kickoff_at=KICKOFF + timedelta(days=4))
    other = report("football-data", kickoff_at=KICKOFF + timedelta(days=4))

    assert resolve([old, corrected]).validation_status is ValidationStatus.VERIFIED
    assert resolve([old, other, corrected]).validation_status is ValidationStatus.VERIFIED


def test_result_that_left_the_feed_is_still_compared() -> None:
    old = report("openfootball", (1, 0), is_current=False)
    other = report("football-data", kickoff_at=KICKOFF + timedelta(days=4))

    assert resolve([old, other]).validation_status is ValidationStatus.CONFLICT


def test_unknown_provider_has_the_lowest_priority() -> None:
    result = resolve([report("new-provider", (5, 5)), report("football-data", (1, 0))])

    assert result.provider == "football-data"


def test_last_report_counts_when_the_match_left_every_feed() -> None:
    result = resolve([report("openfootball", (1, 0), is_current=False)])

    assert (result.home_goals, result.away_goals) == (1, 0)
    assert result.validation_status is ValidationStatus.VERIFIED
