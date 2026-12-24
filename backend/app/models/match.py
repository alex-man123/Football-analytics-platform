"""Football matches, scheduled or played."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Enum, ForeignKey, SmallInteger, String, UniqueConstraint, func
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
    matchday: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[MatchStatus] = mapped_column(text_enum(MatchStatus, "status"))
    # Goals after 90 minutes. Extra time and penalties are never stored here.
    home_goals: Mapped[int | None] = mapped_column(SmallInteger)
    away_goals: Mapped[int | None] = mapped_column(SmallInteger)

    # Provenance: where this record came from.
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    external_id: Mapped[str | None] = mapped_column(String(150))
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    imported_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())
    validation_status: Mapped[ValidationStatus] = mapped_column(
        text_enum(ValidationStatus, "validation_status"),
        server_default=ValidationStatus.PENDING.value,
    )
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, server_default=func.now(), onupdate=func.now()
    )
