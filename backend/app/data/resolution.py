"""Decide the values of a match from what all providers reported.

This is a pure function: it does not touch the database, and the same reports always
give the same answer.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.models import MatchStatus, ValidationStatus

# The explicit priority policy. A provider that is not listed comes last.
RESULT_PRIORITY = ("openfootball", "football-data")
SCHEDULE_PRIORITY = ("football-data", "openfootball")


@dataclass(frozen=True)
class Report:
    """The values that one provider reported about a match."""

    provider: str
    is_current: bool
    kickoff_at: datetime
    kickoff_confirmed: bool
    status: MatchStatus
    home_goals: int | None = None
    away_goals: int | None = None


@dataclass(frozen=True)
class Resolution:
    provider: str
    kickoff_at: datetime
    kickoff_confirmed: bool
    status: MatchStatus
    home_goals: int | None
    away_goals: int | None
    validation_status: ValidationStatus
    # One entry for each difference: what was reported and what was chosen.
    decisions: list[dict[str, Any]] = field(default_factory=list)


def rank(provider: str, priority: tuple[str, ...]) -> int:
    return priority.index(provider) if provider in priority else len(priority)


def resolve(reports: list[Report]) -> Resolution:
    """Combine the reports of one match, given from the oldest to the newest.

    - Score: the result from the highest-priority provider wins, and the first result
      it reported wins over later changes. Any disagreement marks the match as a
      conflict, so a verified result is never replaced silently.
    - Kick-off: a confirmed time wins over a date, then the priority decides.
    """
    # If the match disappeared from every feed, the last known reports still count.
    current = [report for report in reports if report.is_current] or reports[-1:]
    schedule = min(
        current,
        key=lambda report: (not report.kickoff_confirmed, rank(report.provider, SCHEDULE_PRIORITY)),
    )

    # sorted keeps the original order for equal ranks, so older reports come first.
    finished = sorted(
        (report for report in reports if report.status is MatchStatus.FINISHED),
        key=lambda report: rank(report.provider, RESULT_PRIORITY),
    )
    if not finished:
        status_report = min(current, key=lambda report: rank(report.provider, SCHEDULE_PRIORITY))
        return Resolution(
            provider=status_report.provider,
            kickoff_at=schedule.kickoff_at,
            kickoff_confirmed=schedule.kickoff_confirmed,
            status=status_report.status,
            home_goals=None,
            away_goals=None,
            validation_status=ValidationStatus.PENDING,
        )

    chosen = finished[0]
    conflicts = []
    scores = {(report.home_goals, report.away_goals) for report in finished}
    if len(scores) > 1:
        conflicts.append(
            {
                "field": "score",
                "rule": "highest-priority provider, first reported result",
                "chosen": describe_score(chosen),
                "reported": unique(
                    {"provider": report.provider, "value": describe_score(report)}
                    for report in finished
                ),
            }
        )

    # A provider that still says "scheduled" is only late. But a cancellation, or a
    # provider that withdraws its own result, contradicts the result.
    providers_with_result = {report.provider for report in finished}
    contradictions = [
        report
        for report in current
        if report.status is not MatchStatus.FINISHED
        and (
            report.status is not MatchStatus.SCHEDULED or report.provider in providers_with_result
        )
    ]
    if contradictions:
        conflicts.append(
            {
                "field": "status",
                "rule": "a reported result is kept",
                "chosen": MatchStatus.FINISHED.value,
                "reported": unique(
                    {"provider": report.provider, "value": report.status.value}
                    for report in [*finished, *contradictions]
                ),
            }
        )

    # A different kick-off is recorded, but it does not put the result in doubt.
    notes = []
    kickoffs = [
        report
        for report in current
        if report.status is MatchStatus.FINISHED and report.kickoff_confirmed
    ]
    if len({report.kickoff_at for report in kickoffs}) > 1:
        notes.append(
            {
                "field": "kickoff_at",
                "rule": "highest-priority provider for the schedule",
                "chosen": schedule.kickoff_at.isoformat(),
                "reported": unique(
                    {"provider": report.provider, "value": report.kickoff_at.isoformat()}
                    for report in kickoffs
                ),
            }
        )

    return Resolution(
        provider=chosen.provider,
        kickoff_at=schedule.kickoff_at,
        kickoff_confirmed=schedule.kickoff_confirmed,
        status=MatchStatus.FINISHED,
        home_goals=chosen.home_goals,
        away_goals=chosen.away_goals,
        validation_status=ValidationStatus.CONFLICT if conflicts else ValidationStatus.VERIFIED,
        decisions=conflicts + notes,
    )


def describe_score(report: Report) -> str:
    return f"{report.home_goals}-{report.away_goals}"


def unique(items: Any) -> list[dict[str, str]]:
    """Remove repeated entries and keep the order."""
    result: list[dict[str, str]] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result
