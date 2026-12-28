from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.engine import build_engine
from tests.conftest import alembic_config, temporary_database

EXPECTED_TABLES = {
    "backtest_runs",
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


@pytest.fixture
def before_0003() -> Iterator[tuple[Config, Engine]]:
    """A database at migration 0002, with one season result and one over all matches."""
    with temporary_database("test_0003") as url:
        config, engine = alembic_config(url), build_engine(url)
        command.upgrade(config, "0002")
        with engine.begin() as connection:
            for statement in (
                "INSERT INTO leagues (id, code, name, country) VALUES (1, 'a', 'a', 'Testland')",
                "INSERT INTO seasons (id, league_id, label, start_date, end_date) "
                "VALUES (1, 1, '2024/25', '2024-08-01', '2025-05-31')",
                "INSERT INTO model_versions (id, name, version, configuration) "
                "VALUES (1, 'test-model', '1', '{}')",
            ):
                connection.execute(text(statement))
        add_result(engine, 1, 1)
        add_result(engine, None, None)
        yield config, engine
        engine.dispose()


def add_result(engine: Engine, league: int | None, season: int | None) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO evaluation_results (model_version_id, league_id, season_id, "
                "dataset_split, market, period_start, period_end, sample_size, metrics, "
                "configuration) VALUES (1, :league, :season, 'holdout', '1x2', '2024-08-01', "
                "'2025-05-31', 380, '{\"log_loss\": 0.99}', '{}')"
            ),
            {"league": league, "season": season},
        )


def saved_results(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        return list(
            connection.scalars(text("SELECT r::text FROM evaluation_results r ORDER BY id"))
        )


def test_0003_keeps_the_results_and_refuses_duplicates(
    before_0003: tuple[Config, Engine],
) -> None:
    config, engine = before_0003
    earlier = saved_results(engine)

    command.upgrade(config, "0003")

    assert saved_results(engine) == earlier
    for league, season in ((1, 1), (None, None)):
        with pytest.raises(IntegrityError, match="uq_evaluation_results_scope"):
            add_result(engine, league, season)
    assert saved_results(engine) == earlier

    command.downgrade(config, "0002")

    assert saved_results(engine) == earlier
    assert table_names(engine) == EXPECTED_TABLES - {"backtest_runs"}
    # The rule is gone too, so the earlier version of the database is really back.
    add_result(engine, None, None)


def test_0003_stops_at_duplicates_and_changes_nothing(
    before_0003: tuple[Config, Engine],
) -> None:
    config, engine = before_0003
    add_result(engine, None, None)
    earlier = saved_results(engine)

    with pytest.raises(IntegrityError, match="uq_evaluation_results_scope"):
        command.upgrade(config, "0003")

    assert len(earlier) == 3
    assert saved_results(engine) == earlier
    assert "backtest_runs" not in table_names(engine)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0002"
