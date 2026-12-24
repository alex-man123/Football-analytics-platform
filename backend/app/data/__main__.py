"""Command line for football data. Run from backend: python -m app.data --help"""

import argparse
import json
import sys
from datetime import UTC, datetime

import httpx
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.data.catalog import (
    CURRENT_SEASON,
    DATA_SOURCES,
    FIRST_SEASON,
    LEAGUES,
    CatalogError,
    TeamEntry,
    load_teams,
    sync_catalog,
)
from app.data.importer import import_season, season_label
from app.data.providers.base import FootballDataProvider, ProviderError
from app.data.providers.football_data import FootballDataOrgProvider
from app.data.providers.http import create_http_client
from app.data.providers.openfootball import OpenFootballProvider
from app.data.quality import build_quality_report
from app.db.engine import get_engine

ALL_SEASONS = range(FIRST_SEASON, CURRENT_SEASON + 1)


def create_provider(code: str, client: httpx.Client) -> FootballDataProvider:
    if code == OpenFootballProvider.code:
        return OpenFootballProvider(client, ALL_SEASONS)
    return FootballDataOrgProvider(client, get_settings().football_data_api_key)


def run_import(engine: Engine, provider: FootballDataProvider, seasons: list[int]) -> bool:
    """Import each season in its own transaction. Return False if any of them failed."""
    with Session(engine) as session, session.begin():
        sync_catalog(session, load_teams())

    success = True
    for league in LEAGUES:
        for start_year in seasons:
            title = f"{league.name} {season_label(start_year)}"
            try:
                with Session(engine) as session, session.begin():
                    result = import_season(
                        session, provider, league, start_year, now=datetime.now(UTC)
                    )
            except ProviderError as error:
                print(f"{title}: FAILED, nothing saved. {error}", file=sys.stderr)
                success = False
                continue
            print(
                f"{title}: {result.received} received, {result.new_matches} new matches, "
                f"{result.new_records} new records, {result.changed_records} changed, "
                f"{result.unchanged_records} unchanged, {result.duplicates} duplicates, "
                f"{result.not_accepted} not accepted"
            )
    return success


def print_quality_report(engine: Engine) -> None:
    with Session(engine) as session:
        report = build_quality_report(session, now=datetime.now(UTC))
    if not report:
        print("The database has no seasons yet. Run an import first.")
        return
    print(
        f"{'Season':<24}{'Teams':>6}{'Matches':>9}{'Expected':>9}{'Verified':>9}{'0-0':>5}"
        f"{'Upcoming':>9}{'Overdue':>8}{'No time':>8}{'Conflicts':>10}{'Issues':>7}"
    )
    for item in report:
        print(
            f"{item.league + ' ' + item.season:<24}{item.teams:>6}{item.matches:>9}"
            f"{item.expected_matches:>9}{item.verified:>9}{item.goalless_draws:>5}"
            f"{item.upcoming:>9}{item.overdue:>8}{item.kickoff_not_confirmed:>8}"
            f"{len(item.conflicts):>10}{sum(item.issues.values()):>7}"
        )
    for item in report:
        for detail in item.issue_details:
            print(f"\n{item.league} {item.season}: {detail}")
        for conflict in item.conflicts:
            print(f"\n{item.league} {item.season}: {conflict.home_team} - {conflict.away_team}")
            print(json.dumps(conflict.decisions, indent=2, ensure_ascii=False))


def print_unknown_teams(provider: FootballDataProvider, start_year: int) -> None:
    """List teams missing from teams.json. Suggestions are for a person to check."""
    catalog = load_teams()
    for league in LEAGUES:
        candidates = [team for team in catalog if team.country == league.country]
        known = {entry.id for team in catalog for entry in team.mappings.get(provider.code, [])}
        for team in provider.get_teams(league.competition_ids[provider.code], start_year):
            if team.external_id in known:
                continue
            suggestion = suggest_team(team.name, candidates)
            entry = json.dumps({"id": team.external_id, "name": team.name}, ensure_ascii=False)
            print(f"{league.name}: {entry}  same name as: {suggestion or 'no team, check by hand'}")


def suggest_team(name: str, candidates: list[TeamEntry]) -> str | None:
    """Find the only team that already has this exact name with some provider."""
    found = {
        team.name
        for team in candidates
        for entries in team.mappings.values()
        for entry in entries
        if name in (entry.name, team.name)
    }
    return found.pop() if len(found) == 1 else None


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.data", description="Manage football data")
    commands = parser.add_subparsers(dest="command", required=True)

    import_command = commands.add_parser("import", help="import matches from a provider")
    import_command.add_argument("provider", choices=DATA_SOURCES)
    import_command.add_argument(
        "--season",
        type=int,
        action="append",
        choices=ALL_SEASONS,
        help="start year, for example 2023 for 2023/24; may be repeated. Default: all seasons "
        "from OpenFootball, the current season from football-data",
    )
    commands.add_parser("report", help="show the data quality report")
    teams_command = commands.add_parser("unknown-teams", help="list teams missing from teams.json")
    teams_command.add_argument("provider", choices=DATA_SOURCES)
    teams_command.add_argument("--season", type=int, choices=ALL_SEASONS, default=CURRENT_SEASON)
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    try:
        if arguments.command == "report":
            print_quality_report(get_engine())
            return 0
        with create_http_client() as client:
            provider = create_provider(arguments.provider, client)
            if arguments.command == "unknown-teams":
                print_unknown_teams(provider, arguments.season)
                return 0
            default = (
                list(ALL_SEASONS)
                if provider.code == OpenFootballProvider.code
                else [CURRENT_SEASON]
            )
            return 0 if run_import(get_engine(), provider, arguments.season or default) else 1
    except (ProviderError, CatalogError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Windows consoles may use an encoding that cannot print names such as "Alavés".
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
