from alembic import command
from sqlalchemy import Engine, inspect

from app.db.engine import build_engine
from tests.conftest import alembic_config, temporary_database

EXPECTED_TABLES = {
    "leagues",
    "seasons",
    "teams",
    "team_external_mappings",
    "matches",
    "match_source_records",
    "data_sources",
    "model_versions",
    "predictions",
    "evaluation_results",
}


def table_names(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_migrations_can_be_applied_reverted_and_reapplied() -> None:
    with temporary_database("test_migrations") as url:
        config = alembic_config(url)
        engine = build_engine(url)

        command.upgrade(config, "head")
        assert table_names(engine) == EXPECTED_TABLES

        command.downgrade(config, "base")
        assert table_names(engine) == set()

        command.upgrade(config, "head")
        assert table_names(engine) == EXPECTED_TABLES
        engine.dispose()


def test_migrations_match_the_models(engine: Engine) -> None:
    # Fails if a model was changed without creating a migration.
    command.check(alembic_config(engine.url))
