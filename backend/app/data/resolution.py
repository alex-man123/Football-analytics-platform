"""Decide the values of a match from what all providers reported.

This is a pure function: it does not touch the database, and the same reports always
give the same answer.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.models import MatchStatus, ValidationStatus

# The explicit priority policy. A provider that is not listed comes last.
RESULT_PRIORITY = ("openfootball", "football-data")
SCHEDULE_PRIORITY = ("football-data", "openfootball")

# Providers may give slightly different hours for one match, or read a time zone differently.
# A match that is moved to another day changes by more than this.
SAME_KICKOFF_WITHIN = timedelta(hours=12)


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
    - A result is also a conflict when another provider now gives the match another day.
      The current time plays no part in this, so the conflict lasts until the reports agree.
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
                "problem": "The reported results are different",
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
                "problem": "There is a result, but a provider withdrew it "
                "or says that the match was not played",
                "rule": "a reported result is kept",
                "chosen": MatchStatus.FINISHED.value,
                "reported": unique(
                    {"provider": report.provider, "value": report.status.value}
                    for report in [*finished, *contradictions]
                ),
            }
        )

    # Another day puts the result in doubt: it may belong to a match that was not played.
    # Only the newest result of each provider counts, so a provider can correct its own date.
    results = {report.provider: report for report in finished}
    other_days = [
        report
        for report in current
        if any(
            provider != report.provider and is_another_day(result, report)
            for provider, result in results.items()
        )
    ]
    if other_days:
        conflicts.append(
            {
                "field": "kickoff_at",
                "problem": "There is a result, but the providers give the match different days",
                "rule": "a confirmed time, then the highest-priority provider for the schedule",
                "chosen": describe_kickoff(schedule),
                "reported": unique(
                    {"provider": report.provider, "value": describe_kickoff(report)}
                    for report in [*results.values(), *other_days]
                ),
            }
        )

    # A slightly different kick-off is recorded, but it does not put the result in doubt.
    notes = []
    kickoffs = [
        report
        for report in current
        if report.status is MatchStatus.FINISHED and report.kickoff_confirmed
    ]
    if not other_days and len({report.kickoff_at for report in kickoffs}) > 1:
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


def is_another_day(first: Report, second: Report) -> bool:
    if first.kickoff_confirmed and second.kickoff_confirmed:
        return abs(first.kickoff_at - second.kickoff_at) > SAME_KICKOFF_WITHIN
    # Without a confirmed time, only the days can be compared.
    return first.kickoff_at.astimezone(UTC).date() != second.kickoff_at.astimezone(UTC).date()


def describe_kickoff(report: Report) -> str:
    if report.kickoff_confirmed:
        return report.kickoff_at.isoformat()
    return report.kickoff_at.astimezone(UTC).date().isoformat()


def describe_score(report: Report) -> str:
    return f"{report.home_goals}-{report.away_goals}"


def unique(items: Any) -> list[dict[str, str]]:
    """Remove repeated entries and keep the order."""
    result: list[dict[str, str]] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result
