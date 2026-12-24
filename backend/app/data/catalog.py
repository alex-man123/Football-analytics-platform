"""The reviewed list of leagues, providers and teams, and its copy in the database.

teams.json says which provider names and IDs belong to which team. A person decides
that, never the program: similar names can belong to different clubs.
"""

from pathlib import Path

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataSource, League, Team, TeamExternalMapping

FIRST_SEASON = 2019
CURRENT_SEASON = 2026

TEAMS_FILE = Path(__file__).with_name("teams.json")


class CatalogError(Exception):
    """The catalog contradicts itself or the database."""


class LeagueEntry(BaseModel):
    code: str
    name: str
    country: str
    # Provider code -> the provider's own competition ID.
    competition_ids: dict[str, str]


class MappingEntry(BaseModel):
    id: str
    name: str


class TeamEntry(BaseModel):
    name: str
    country: str
    # Provider code -> every ID that the provider has used for this team.
    mappings: dict[str, list[MappingEntry]]


DATA_SOURCES = {
    "openfootball": ("OpenFootball", "https://github.com/openfootball/football.json"),
    "football-data": ("football-data.org", "https://www.football-data.org"),
}

LEAGUES = [
    LeagueEntry(
        code="premier-league",
        name="Premier League",
        country="England",
        competition_ids={"openfootball": "en.1", "football-data": "PL"},
    ),
    LeagueEntry(
        code="la-liga",
        name="La Liga",
        country="Spain",
        competition_ids={"openfootball": "es.1", "football-data": "PD"},
    ),
]


def load_teams(path: Path = TEAMS_FILE) -> list[TeamEntry]:
    teams = TypeAdapter(list[TeamEntry]).validate_json(path.read_bytes())
    check_teams(teams)
    return teams


def check_teams(teams: list[TeamEntry]) -> None:
    """Reject a catalog where one team appears twice or one ID means two teams."""
    seen: set[tuple[str, str]] = set()
    owners: dict[tuple[str, str], str] = {}
    for team in teams:
        if (team.name, team.country) in seen:
            raise CatalogError(f"Team listed twice: {team.name} ({team.country})")
        seen.add((team.name, team.country))
        for provider, entries in team.mappings.items():
            if provider not in DATA_SOURCES:
                raise CatalogError(f"Unknown provider for {team.name}: {provider}")
            for entry in entries:
                owner = owners.setdefault((provider, entry.id), team.name)
                if owner != team.name:
                    raise CatalogError(f"{provider} ID {entry.id} belongs to {owner} and {team.name}")


def sync_catalog(session: Session, teams: list[TeamEntry]) -> None:
    """Add missing leagues, providers, teams and mappings. Never deletes or reassigns."""
    sources = {source.code: source for source in session.scalars(select(DataSource))}
    for code, (name, url) in DATA_SOURCES.items():
        if code not in sources:
            sources[code] = DataSource(code=code, name=name, base_url=url)
            session.add(sources[code])

    league_codes = set(session.scalars(select(League.code)))
    for league in LEAGUES:
        if league.code not in league_codes:
            session.add(League(code=league.code, name=league.name, country=league.country))

    saved_teams = {(team.name, team.country): team for team in session.scalars(select(Team))}
    for entry in teams:
        key = (entry.name, entry.country)
        if key not in saved_teams:
            saved_teams[key] = Team(name=entry.name, country=entry.country)
            session.add(saved_teams[key])
    session.flush()  # Gives the new rows their IDs.

    mappings = {
        (mapping.data_source_id, mapping.external_id): mapping.team_id
        for mapping in session.scalars(select(TeamExternalMapping))
    }
    for entry in teams:
        team_id = saved_teams[(entry.name, entry.country)].id
        for provider, external_teams in entry.mappings.items():
            source_id = sources[provider].id
            for external in external_teams:
                saved_team_id = mappings.get((source_id, external.id))
                if saved_team_id is None:
                    mappings[(source_id, external.id)] = team_id
                    session.add(
                        TeamExternalMapping(
                            team_id=team_id,
                            data_source_id=source_id,
                            external_id=external.id,
                            external_name=external.name,
                            mapping_metadata={"origin": TEAMS_FILE.name},
                        )
                    )
                elif saved_team_id != team_id:
                    raise CatalogError(
                        f"{provider} ID {external.id} is already linked to another team "
                        f"in the database, not to {entry.name}"
                    )
    session.flush()
