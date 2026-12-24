"""Canonical leagues, seasons and teams, plus the providers that describe them."""

from datetime import date
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin


class DataSource(CreatedAtMixin, Base):
    """An external data provider, such as OpenFootball."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    base_url: Mapped[str | None] = mapped_column(String(255))


class League(CreatedAtMixin, Base):
    __tablename__ = "leagues"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100))


class Season(CreatedAtMixin, Base):
    """One season of one league, for example Premier League 2023/24.

    A season belongs to a league, so a match only needs season_id. The league and
    season of a match can never contradict each other.
    """

    __tablename__ = "seasons"
    __table_args__ = (
        UniqueConstraint("league_id", "label"),
        CheckConstraint("end_date > start_date", name="dates_in_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    league_id: Mapped[int] = mapped_column(ForeignKey("leagues.id"))
    label: Mapped[str] = mapped_column(String(20))
    start_date: Mapped[date]
    end_date: Mapped[date]


class Team(CreatedAtMixin, Base):
    """The canonical team. Provider-specific names live in TeamExternalMapping."""

    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("name", "country"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100))


class TeamExternalMapping(CreatedAtMixin, Base):
    """Links a provider's team identifier to a canonical team."""

    __tablename__ = "team_external_mappings"
    __table_args__ = (UniqueConstraint("data_source_id", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    external_id: Mapped[str] = mapped_column(String(100))
    external_name: Mapped[str] = mapped_column(String(100))
    mapping_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
