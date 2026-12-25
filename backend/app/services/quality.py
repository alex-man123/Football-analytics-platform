"""Quality of the data: freshness, providers and completeness of each season."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data.catalog import DATA_SOURCES
from app.data.quality import build_quality_report
from app.models import DataSource, MatchSourceRecord
from app.schemas.quality import DataQuality, ProviderStatus, SeasonQualityItem
from app.services.reference import list_leagues


def read_data_quality(session: Session, now: datetime, settings: Settings) -> DataQuality:
    return DataQuality(
        leagues=list_leagues(session, now),
        providers=list_providers(session, settings),
        seasons=[
            SeasonQualityItem.model_validate(season.model_dump() | {"league": season.league_code})
            for season in build_quality_report(session, now)
        ],
    )


def list_providers(session: Session, settings: Settings) -> list[ProviderStatus]:
    """What is known about every provider, without contacting it or showing its key."""
    keys = {"football-data": settings.football_data_api_key}
    rows = session.execute(
        select(
            DataSource.code,
            func.max(MatchSourceRecord.last_seen_at),
            func.count().filter(MatchSourceRecord.is_current),
        )
        .join(MatchSourceRecord, MatchSourceRecord.data_source_id == DataSource.id)
        .group_by(DataSource.code)
    )
    delivered = {code: (last_import_at, records) for code, last_import_at, records in rows}
    providers = []
    for code, (name, _) in DATA_SOURCES.items():
        last_import_at, records = delivered.get(code, (None, 0))
        if code in keys and keys[code] is None:
            status = "not_configured"
        else:
            status = "never_imported" if last_import_at is None else "imported"
        providers.append(
            ProviderStatus(
                code=code,
                name=name,
                status=status,
                last_import_at=last_import_at,
                records=records,
            )
        )
    return providers
