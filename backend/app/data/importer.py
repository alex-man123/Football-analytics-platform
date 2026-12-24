"""Import one season from any provider into the canonical tables."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.catalog import LeagueEntry
from app.data.providers.base import (
    FootballDataProvider,
    ProviderError,
    ProviderMatch,
    ProviderSeason,
    RejectedRecord,
    is_in_season,
)
from app.data.resolution import Report, resolve
from app.models import (
    DataSource,
    League,
    Match,
    MatchSourceRecord,
    MatchStatus,
    Season,
    TeamExternalMapping,
)

Issue = dict[str, str]


@dataclass
class ImportResult:
    received: int = 0
    new_matches: int = 0
    new_records: int = 0
    changed_records: int = 0
    unchanged_records: int = 0
    duplicates: int = 0
    not_accepted: int = 0


def season_label(start_year: int) -> str:
    return f"{start_year}/{(start_year + 1) % 100:02d}"


def import_season(
    session: Session,
    provider: FootballDataProvider,
    league: LeagueEntry,
    start_year: int,
    now: datetime,
) -> ImportResult:
    """Read a whole season and save it. Running it again changes nothing by itself.

    The caller owns the transaction, so a failure leaves the database as it was.
    """
    competition_id = league.competition_ids[provider.code]
    seasons = {item.start_year: item for item in provider.get_seasons(competition_id)}
    if start_year not in seasons:
        raise ProviderError(f"{provider.code} has no season {season_label(start_year)}")

    historical = provider.get_historical_matches(competition_id, start_year)
    scheduled = provider.get_scheduled_matches(competition_id, start_year)
    items = [*historical.matches, *scheduled.matches, *historical.rejected, *scheduled.rejected]
    if not historical.matches and not scheduled.matches:
        # Stop here, or every saved record would look as if it had disappeared.
        raise ProviderError(f"{provider.code} returned no usable matches")

    season = save_season(session, league, seasons[start_year])
    importer = SeasonImporter(session, provider.code, season, start_year, now)
    return importer.run(items)


def save_season(session: Session, league: LeagueEntry, item: ProviderSeason) -> Season:
    league_id = session.scalars(select(League.id).where(League.code == league.code)).one()
    label = season_label(item.start_year)
    season = session.scalars(
        select(Season).where(Season.league_id == league_id, Season.label == label)
    ).one_or_none()
    if season is None:
        season = Season(
            league_id=league_id, label=label, start_date=item.start_date, end_date=item.end_date
        )
        session.add(season)
    else:
        season.start_date = min(season.start_date, item.start_date)
        season.end_date = max(season.end_date, item.end_date)
    session.flush()
    return season


class SeasonImporter:
    """Holds what is needed while the records of one season are saved."""

    def __init__(
        self, session: Session, provider_code: str, season: Season, start_year: int, now: datetime
    ) -> None:
        self.session = session
        self.season = season
        self.start_year = start_year
        self.now = now
        self.result = ImportResult()

        self.sources = {source.id: source.code for source in session.scalars(select(DataSource))}
        self.source_id = next(key for key, code in self.sources.items() if code == provider_code)
        self.team_ids = {
            mapping.external_id: mapping.team_id
            for mapping in session.scalars(
                select(TeamExternalMapping).where(
                    TeamExternalMapping.data_source_id == self.source_id
                )
            )
        }
        self.matches = {
            (match.home_team_id, match.away_team_id): match
            for match in session.scalars(select(Match).where(Match.season_id == season.id))
        }
        self.records = {
            record.external_id: record
            for record in session.scalars(
                select(MatchSourceRecord).where(
                    MatchSourceRecord.season_id == season.id,
                    MatchSourceRecord.data_source_id == self.source_id,
                    MatchSourceRecord.is_current,
                )
            )
        }

    def run(self, items: list[ProviderMatch | RejectedRecord]) -> ImportResult:
        self.result.received = len(items)
        groups: dict[str, list[ProviderMatch | RejectedRecord]] = defaultdict(list)
        for item in items:
            groups[item.external_id].append(item)

        for external_id, group in groups.items():
            self.result.duplicates += len(group) - 1
            if any(item != group[0] for item in group):
                self.save_rejected(
                    RejectedRecord(
                        external_id=external_id,
                        reason="The provider lists this match several times, with different data",
                        payload={"records": [item.payload for item in group]},
                    ),
                    code="contradictory_duplicate",
                )
            elif isinstance(group[0], RejectedRecord):
                self.save_rejected(group[0], code="invalid_record")
            else:
                self.save_match(group[0])

        # The provider no longer lists these records, so they become history.
        for external_id, record in self.records.items():
            if external_id not in groups:
                record.is_current = False
        self.session.flush()
        self.resolve_matches()
        return self.result

    def save_match(self, item: ProviderMatch) -> None:
        issues = self.find_issues(item)
        match = None
        if not issues:
            match = self.get_or_create_match(item)
        self.save_record(
            MatchSourceRecord(
                external_id=item.external_id,
                match_id=match.id if match else None,
                payload=item.payload,
                kickoff_at=item.kickoff_at,
                kickoff_confirmed=item.kickoff_confirmed,
                status=item.status,
                home_goals=item.home_goals,
                away_goals=item.away_goals,
                issues=issues,
            )
        )

    def save_rejected(self, item: RejectedRecord, code: str) -> None:
        self.save_record(
            MatchSourceRecord(
                external_id=item.external_id,
                payload=item.payload,
                kickoff_confirmed=False,
                issues=[{"code": code, "detail": item.reason}],
            )
        )

    def find_issues(self, item: ProviderMatch) -> list[Issue]:
        issues = [
            {"code": "unknown_team", "detail": f"{team.name} (ID {team.external_id})"}
            for team in (item.home_team, item.away_team)
            if team.external_id not in self.team_ids
        ]
        if not issues and (
            self.team_ids[item.home_team.external_id] == self.team_ids[item.away_team.external_id]
        ):
            issues.append({"code": "same_team", "detail": item.home_team.name})

        if not is_in_season(item.kickoff_at.date(), self.start_year):
            issues.append({"code": "date_outside_season", "detail": item.kickoff_at.isoformat()})
        if item.status is MatchStatus.FINISHED and item.kickoff_at > self.now:
            issues.append({"code": "result_in_future", "detail": item.kickoff_at.isoformat()})
        return issues

    def get_or_create_match(self, item: ProviderMatch) -> Match:
        home_id = self.team_ids[item.home_team.external_id]
        away_id = self.team_ids[item.away_team.external_id]
        match = self.matches.get((home_id, away_id))
        if match is None:
            match = Match(
                season_id=self.season.id,
                home_team_id=home_id,
                away_team_id=away_id,
                kickoff_at=item.kickoff_at,
                kickoff_confirmed=item.kickoff_confirmed,
                status=item.status,
                home_goals=item.home_goals,
                away_goals=item.away_goals,
                data_source_id=self.source_id,
            )
            self.session.add(match)
            self.session.flush()  # Gives the match its ID.
            self.matches[(home_id, away_id)] = match
            self.result.new_matches += 1
        if match.matchday is None:
            match.matchday = item.matchday
        return match

    def save_record(self, new: MatchSourceRecord) -> None:
        """Add the record, or only update last_seen_at when nothing changed."""
        if new.issues:
            self.result.not_accepted += 1
        old = self.records.get(new.external_id)
        if old is not None and reported_values(old) == reported_values(new):
            old.last_seen_at = self.now
            # The provider said the same thing, but we may understand it better now,
            # for example after a missing team was added to the catalog.
            old.match_id = new.match_id
            old.issues = new.issues
            self.result.unchanged_records += 1
            return

        if old is None:
            self.result.new_records += 1
        else:
            self.result.changed_records += 1
            old.is_current = False
            self.session.flush()  # Only one record may be current at any moment.
        new.data_source_id = self.source_id
        new.season_id = self.season.id
        new.is_current = True
        new.first_seen_at = new.last_seen_at = self.now
        self.session.add(new)
        self.records[new.external_id] = new

    def resolve_matches(self) -> None:
        """Set the canonical values of every match from all its provider records."""
        reports: dict[int, list[Report]] = defaultdict(list)
        records = self.session.scalars(
            select(MatchSourceRecord)
            .where(
                MatchSourceRecord.season_id == self.season.id,
                MatchSourceRecord.match_id.is_not(None),
            )
            .order_by(MatchSourceRecord.id)
        )
        for record in records:
            reports[record.match_id].append(
                Report(
                    provider=self.sources[record.data_source_id],
                    is_current=record.is_current,
                    kickoff_at=record.kickoff_at,
                    kickoff_confirmed=record.kickoff_confirmed,
                    status=record.status,
                    home_goals=record.home_goals,
                    away_goals=record.away_goals,
                )
            )

        source_ids = {code: key for key, code in self.sources.items()}
        for match in self.matches.values():
            if match.id not in reports:
                continue
            resolution = resolve(reports[match.id])
            match.data_source_id = source_ids[resolution.provider]
            match.kickoff_at = resolution.kickoff_at
            match.kickoff_confirmed = resolution.kickoff_confirmed
            match.status = resolution.status
            match.home_goals = resolution.home_goals
            match.away_goals = resolution.away_goals
            match.validation_status = resolution.validation_status
            match.resolution = resolution.decisions or None
        self.session.flush()


def reported_values(record: MatchSourceRecord) -> tuple[object, ...]:
    return (
        record.kickoff_at,
        record.kickoff_confirmed,
        record.status,
        record.home_goals,
        record.away_goals,
    )
