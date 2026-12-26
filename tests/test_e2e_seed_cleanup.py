"""The functional browser database starts without user rows and with its whole catalog (#1030).

``e2e/scripts/prepare_e2e_db.py`` clears every table that the application registers as
user state. The committed seed holds no rows in some of them, so an empty table after
preparation proves nothing by itself. These tests put a row in every one first.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

import utils.config
from e2e.scripts import prepare_e2e_db
from tests.test_erase_data_atomicity import SEED_STATEMENTS
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import row_digest

CATALOG_TABLES = ("exercises", "exercise_isolated_muscles")


def _tables_with_rows(database: Path) -> set[str]:
    """Raises when a table is missing."""
    with closing(sqlite3.connect(database)) as connection:
        return {
            table for table in OWNED_TABLES_DROP_ORDER
            if connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
        }


def _catalog(database: Path) -> dict[str, str]:
    with closing(sqlite3.connect(database)) as connection:
        for table in CATALOG_TABLES:
            assert connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone(), f"{table} is empty"
        return {table: row_digest(connection, f"SELECT * FROM {table}") for table in CATALOG_TABLES}


@pytest.fixture
def populated_database(tmp_path, monkeypatch) -> Path:
    """A migrated copy of the committed seed with a row in every user-state table."""
    database = tmp_path / "populated.db"
    # apply_migrations() assigns this attribute, so let monkeypatch put it back.
    monkeypatch.setattr(utils.config, "DB_FILE", str(database))
    prepare_e2e_db.snapshot_database(prepare_e2e_db.DEFAULT_SEED, database)
    prepare_e2e_db.apply_migrations(database, upgrade_catalog=True)
    with closing(sqlite3.connect(database)) as connection:
        # The seed's own rows use the same fixed ids.
        for table in OWNED_TABLES_DROP_ORDER:
            connection.execute(f"DELETE FROM {table}")
        for statement, params in SEED_STATEMENTS:
            connection.execute(statement, params)
        connection.commit()
    assert _tables_with_rows(database) == set(OWNED_TABLES_DROP_ORDER)
    return database


def test_wipe_clears_every_user_state_table_and_keeps_the_catalog(populated_database):
    catalog = _catalog(populated_database)
    for _ in range(2):
        prepare_e2e_db.wipe_user_state(populated_database)
        assert _tables_with_rows(populated_database) == set()
        assert _catalog(populated_database) == catalog


def test_prepare_leaves_no_user_rows_from_a_source_that_has_them(populated_database, tmp_path):
    output = prepare_e2e_db.prepare(populated_database, tmp_path / "prepared.db")
    assert _tables_with_rows(output) == set()
    assert _catalog(output) == _catalog(populated_database)
    assert _tables_with_rows(populated_database) == set(OWNED_TABLES_DROP_ORDER)
