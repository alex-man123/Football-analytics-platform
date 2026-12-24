from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data.__main__ import suggest_team
from app.data.catalog import CatalogError, TeamEntry, check_teams, load_teams, sync_catalog
from app.models import DataSource, League, Team, TeamExternalMapping


def team(name: str, *ids: str, country: str = "England") -> TeamEntry:
    return TeamEntry(
        name=name,
        country=country,
        mappings={"openfootball": [{"id": item, "name": item} for item in ids]},
    )


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_real_catalog_is_valid() -> None:
    teams = load_teams()

    assert {entry.country for entry in teams} == {"England", "Spain"}
    assert all(entry.mappings["openfootball"] for entry in teams)


def test_names_that_changed_between_seasons_lead_to_one_team() -> None:
    owners = {
        item.id: entry.name for entry in load_teams() for item in entry.mappings["openfootball"]
    }

    assert owners["Aston Villa"] == owners["Aston Villa FC"]
    assert owners["CD Alavés"] == owners["Deportivo Alavés"]
    assert owners["Atlético Madrid"] == owners["Club Atlético de Madrid"]
    assert owners["Manchester United"] != owners["Manchester City"]


@pytest.mark.parametrize(
    "teams",
    [
        [team("Alpha", "A"), team("Alpha", "B")],
        [team("Alpha", "Same"), team("Beta", "Same")],
        [TeamEntry(name="Alpha", country="England", mappings={"unknown": []})],
    ],
)
def test_contradictory_catalog_is_rejected(teams: list[TeamEntry]) -> None:
    with pytest.raises(CatalogError):
        check_teams(teams)


def test_invalid_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "teams.json"
    path.write_text('[{"name": "Alpha"}]', encoding="utf-8")

    with pytest.raises(ValueError):
        load_teams(path)


def test_sync_can_be_repeated(session: Session) -> None:
    teams = [team("Alpha", "Alpha", "Alpha FC"), team("Beta", "Beta FC")]

    sync_catalog(session, teams)
    sync_catalog(session, teams)

    assert count(session, Team) == 2
    assert count(session, TeamExternalMapping) == 3
    assert (count(session, League), count(session, DataSource)) == (2, 2)


def test_sync_never_moves_a_mapping_to_another_team(session: Session) -> None:
    sync_catalog(session, [team("Alpha", "Alpha FC")])

    with pytest.raises(CatalogError, match="already linked"):
        sync_catalog(session, [team("Beta", "Alpha FC")])


def test_suggestion_needs_an_exact_and_unique_name() -> None:
    teams = [team("Alpha", "Alpha FC"), team("Beta", "Shared"), team("Gamma", "Shared")]

    assert suggest_team("Alpha FC", teams) == "Alpha"
    assert suggest_team("Alpha", teams) == "Alpha"
    assert suggest_team("Alpha F.C.", teams) is None
    assert suggest_team("Shared", teams) is None
