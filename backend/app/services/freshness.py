"""Is the data of a league up to date?

The answer is calculated each time from the matches in the database, never stored. Data
becomes outdated just because time passes, without anyone changing it.
"""

from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, PositiveInt
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from app.features.matches import result_is_disputed
from app.models import (
    DataSource,
    League,
    Match,
    MatchSourceRecord,
    MatchStatus,
    Season,
)
from app.schemas.reference import Freshness, OutdatedReason, ProviderImport


class FreshnessSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    # A result should be known this long after kick-off.
    result_expected_after_hours: PositiveInt = 24
    # Without upcoming matches, missing results cannot show that the data is old. Then
    # the last import must be more recent than this.
    import_expected_every_days: PositiveInt = 7


def read_freshness(
    session: Session, now: datetime, settings: FreshnessSettings | None = None
) -> dict[int, Freshness]:
    """Freshness of every league, by league ID."""
    settings = settings or FreshnessSettings()
    imports = read_imports(session)
    missing = result_is_missing(now, settings)
    rows = session.execute(
        select(
            League.id,
            func.max(Match.kickoff_at).filter(
                Match.status == MatchStatus.FINISHED,
                ~result_is_disputed(),
                Match.kickoff_at <= now,
            ),
            func.count(Match.id).filter(missing),
            func.count(Match.id).filter(
                Match.status == MatchStatus.SCHEDULED, Match.kickoff_at > now
            ),
        )
        # Outer joins, so a league without matches is reported and not forgotten.
        .outerjoin(Season, Season.league_id == League.id)
        .outerjoin(Match, Match.season_id == Season.id)
        .group_by(League.id)
    )
    freshness = {}
    for league_id, latest_result_at, missing_results, upcoming in rows:
        league_imports = imports.get(league_id, [])
        oldest_accepted = now - timedelta(days=settings.import_expected_every_days)
        imported_recently = any(item.last_import_at >= oldest_accepted for item in league_imports)
        reasons: list[OutdatedReason] = []
        if latest_result_at is None:
            reasons.append("no_known_results")
        if missing_results:
            reasons.append("missing_results")
        if not upcoming and not imported_recently:
            reasons.append("no_recent_import")
        freshness[league_id] = Freshness(
            status="outdated" if reasons else "current",
            reasons=reasons,
            latest_result_at=latest_result_at,
            missing_results=missing_results,
            imports=league_imports,
        )
    return freshness


def result_is_missing(
    now: datetime, settings: FreshnessSettings | None = None
) -> ColumnElement[bool]:
    """Condition for matches that should have a verified result by now, but do not."""
    settings = settings or FreshnessSettings()
    deadline = now - timedelta(hours=settings.result_expected_after_hours)
    return or_(
        # A disputed result is no usable result, and waiting does not settle it.
        result_is_disputed(),
        and_(
            # Postponed and cancelled matches are not expected to have a result.
            Match.status == MatchStatus.SCHEDULED,
            or_(
                and_(Match.kickoff_confirmed, Match.kickoff_at <= deadline),
                # With only a date, the match may have been played at any hour of that day.
                and_(~Match.kickoff_confirmed, Match.kickoff_at <= deadline - timedelta(days=1)),
            ),
        ),
    )


def read_imports(session: Session) -> dict[int, list[ProviderImport]]:
    """When each provider last delivered matches, by league ID."""
    rows = session.execute(
        select(Season.league_id, DataSource.code, func.max(MatchSourceRecord.last_seen_at))
        .join(Season, MatchSourceRecord.season_id == Season.id)
        .join(DataSource, MatchSourceRecord.data_source_id == DataSource.id)
        .group_by(Season.league_id, DataSource.code)
        .order_by(DataSource.code)
    )
    imports: dict[int, list[ProviderImport]] = {}
    for league_id, provider, last_import_at in rows:
        imports.setdefault(league_id, []).append(
            ProviderImport(provider=provider, last_import_at=last_import_at)
        )
    return imports
