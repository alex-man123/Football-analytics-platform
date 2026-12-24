"""Football matches, scheduled or played."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.types import UtcDateTime
from app.models.base import Base, CreatedAtMixin


class MatchStatus(StrEnum):
    SCHEDULED = "scheduled"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"


class ValidationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    CONFLICT = "conflict"
    REJECTED = "rejected"


def text_enum(enum_class: type[StrEnum], name: str) -> Enum:
    """Store an enum as text with a CHECK constraint, which is easy to migrate."""
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )


class Match(CreatedAtMixin, Base):
    __tablename__ = "matches"
    __table_args__ = (
        # In a league, each pair meets once per season at each ground.
        UniqueConstraint("season_id", "home_team_id", "away_team_id"),
        UniqueConstraint("data_source_id", "external_id"),
        CheckConstraint("home_team_id <> away_team_id", name="different_teams"),
        CheckConstraint("home_goals >= 0 AND away_goals >= 0", name="goals_not_negative"),
        CheckConstraint("(home_goals IS NULL) = (away_goals IS NULL)", name="goals_both_or_none"),
        CheckConstraint("status <> 'finished' OR home_goals IS NOT NULL", name="finished_has_score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"))
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    kickoff_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)
    # False when only the date is known. The time is then 00:00 UTC, as a placeholder.
    kickoff_confirmed: Mapped[bool] = mapped_column(server_default=text("true"))
    matchday: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[MatchStatus] = mapped_column(text_enum(MatchStatus, "status"))
    # Goals after 90 minutes. Extra time and penalties are never stored here.
    home_goals: Mapped[int | None] = mapped_column(SmallInteger)
    away_goals: Mapped[int | None] = mapped_column(SmallInteger)

    # The provider whose values were chosen. What every provider reported is in
    # MatchSourceRecord, so the three columns below it are no longer filled in.
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    external_id: Mapped[str | None] = mapped_column(String(150))
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    imported_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())
    validation_status: Mapped[ValidationStatus] = mapped_column(
        text_enum(ValidationStatus, "validation_status"),
        server_default=ValidationStatus.PENDING.value,
    )
    # How differences between providers were settled. Empty when they agree.
    resolution: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now()
    )


class MatchSourceRecord(Base):
    """What one provider reported about one match.

    A new row is added only when the reported kick-off, status or score changes.
    Older rows stay as history, with is_current set to false.
    """

    __tablename__ = "match_source_records"
    __table_args__ = (
        Index(
            "uq_match_source_records_current",
            "data_source_id",
            "external_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        CheckConstraint("home_goals >= 0 AND away_goals >= 0", name="goals_not_negative"),
        CheckConstraint("(home_goals IS NULL) = (away_goals IS NULL)", name="goals_both_or_none"),
        CheckConstraint("status <> 'finished' OR home_goals IS NOT NULL", name="finished_has_score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(250))
    # Empty when the record could not be linked to a canonical match. See issues.
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    is_current: Mapped[bool] = mapped_column(server_default=text("true"))

    # The untouched provider record, and the values read from it.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    kickoff_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    kickoff_confirmed: Mapped[bool] = mapped_column(server_default=text("false"))
    status: Mapped[MatchStatus | None] = mapped_column(text_enum(MatchStatus, "status"))
    home_goals: Mapped[int | None] = mapped_column(SmallInteger)
    away_goals: Mapped[int | None] = mapped_column(SmallInteger)

    # Reasons why the record was not accepted, as {"code": ..., "detail": ...}.
    issues: Mapped[list[dict[str, str]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    first_seen_at: Mapped[datetime] = mapped_column(UtcDateTime)
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime)
