"""Privacy, integrity, and catalog contracts for the shipped seed."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from utils.schema_registry import OWNED_TABLES_DROP_ORDER


CATALOG_TABLES = {"exercises", "exercise_isolated_muscles"}
EXPECTED_CATALOGS = {
    "exercises": (1897, "b380aa992ac38335"),
    "exercise_isolated_muscles": (1597, "d25e6543f2886467"),
}


def _connect_seed() -> sqlite3.Connection:
    seed = Path(__file__).resolve().parents[1] / "data" / "catalog.seed.db"
    return sqlite3.connect(seed.resolve().as_uri() + "?mode=ro", uri=True)


def _logical_row_hash(connection: sqlite3.Connection, table: str) -> str:
    columns = [
        row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
    ]
    quoted_columns = ", ".join(f'"{column}"' for column in columns)
    rows = connection.execute(
        f'SELECT {quoted_columns} FROM "{table}" ORDER BY {quoted_columns}'
    )
    payload = "\n".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        for row in rows
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_seed_contains_current_schema_and_no_user_state():
    with _connect_seed() as connection:
        application_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }

        for table in OWNED_TABLES_DROP_ORDER:
            assert table in application_tables, (
                f"Seed is missing owned table {table}"
            )
            count = connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]
            assert count == 0, f"Seed contains {count} rows in {table}"

        assert application_tables - CATALOG_TABLES == set(
            OWNED_TABLES_DROP_ORDER
        )


def test_seed_catalog_counts_and_logical_hashes_are_stable():
    with _connect_seed() as connection:
        for table, contract in EXPECTED_CATALOGS.items():
            expected_count, expected_hash_prefix = contract
            count = connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]
            assert count == expected_count
            assert _logical_row_hash(connection, table).startswith(
                expected_hash_prefix
            )


def test_barbell_coan_deadlift_classification():
    """#715: classified like Barbell Sumo Deadlift, keeping the hinge pattern."""
    name = "Barbell Coan Deadlift"
    with _connect_seed() as connection:
        row = connection.execute(
            "SELECT primary_muscle_group, secondary_muscle_group, "
            "tertiary_muscle_group, advanced_isolated_muscles, "
            "movement_pattern, movement_subpattern "
            "FROM exercises WHERE exercise_name = ?",
            (name,),
        ).fetchone()
        isolated = connection.execute(
            "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = ?",
            (name,),
        ).fetchall()

    assert row == (
        "Gluteus Maximus",
        "Quadriceps",
        "Lower Back",
        "Gluteus Maximus",
        "hinge",
        "deadlift",
    )
    assert isolated == [("gluteus-maximus",)]


def test_seed_has_no_recoverable_user_pages_or_sequence_state():
    with _connect_seed() as connection:
        assert connection.execute("PRAGMA freelist_count").fetchone()[0] == 0
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        assert integrity == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

        sequence_rows = connection.execute(
            "SELECT name FROM sqlite_sequence"
        ).fetchall()
        owned_sequences = {
            row[0]
            for row in sequence_rows
            if row[0] in OWNED_TABLES_DROP_ORDER
        }
        assert owned_sequences == set()


def test_approved_catalog_repairs():
    from tests.catalog_repairs import REPAIRS

    changes = [item for repair in REPAIRS.values() for item in repair["columns"].items()]
    assert len(REPAIRS) == 18
    assert len(changes) == 70
    assert all(change["old"] != change["new"] for _, change in changes)
    assert sum(column == "movement_subpattern" for column, _ in changes) == 11
    pairs = [repair["pairs"] for repair in REPAIRS.values() if "pairs" in repair]
    assert sum(len(set(pair["old"]) - set(pair["new"])) for pair in pairs) == 3
    assert sum(len(set(pair["new"]) - set(pair["old"])) for pair in pairs) == 2

    with _connect_seed() as connection:
        connection.row_factory = sqlite3.Row
        for name, repair in REPAIRS.items():
            row = connection.execute("SELECT * FROM exercises WHERE exercise_name = ?", (name,)).fetchone()
            for column, change in repair["columns"].items():
                assert row[column] == change["new"], (name, column)
            if "pairs" in repair:
                muscles = connection.execute(
                    "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = ? ORDER BY muscle", (name,)
                )
                assert [item[0] for item in muscles] == repair["pairs"]["new"]


def test_seed_uses_reviewed_muscles_difficulties_and_subpatterns():
    from tests.catalog_repairs import REPAIRS
    from utils.movement_patterns import MovementPattern, MovementSubpattern

    allowed = {pattern.value for pattern in MovementSubpattern}
    with _connect_seed() as connection:
        rows = connection.execute(
            "SELECT exercise_name, movement_subpattern, difficulty, utility, "
            "primary_muscle_group, secondary_muscle_group, tertiary_muscle_group FROM exercises"
        ).fetchall()

    assert {row[0] for row in rows if not (row[3] or "").strip()} == set(REPAIRS) - {
        "Rear Delt Fly", "Dumbbell Press", "Barbell Curl",
    }
    assert [row[0] for row in rows if not (row[2] or "").strip()] == []
    assert [row[0] for row in rows if {"Shoulders", "Back"}.intersection(row[4:])] == []
    assert [name for name, sub, *_ in rows if sub not in allowed | {None, "unassigned"}] == []
    with _connect_seed() as connection:
        patterns = {p for p, in connection.execute("SELECT DISTINCT movement_pattern FROM exercises")}
    assert patterns <= {pattern.value for pattern in MovementPattern} | {"unassigned"}


def test_approved_movement_pattern_corrections():
    from scripts.catalog_patterns_1081 import PATTERNS

    assert len(PATTERNS) == 114
    assert sum(old != new for old, _, new, _ in PATTERNS.values()) == 97
    assert sum(old != new for _, old, _, new in PATTERNS.values()) == 109
    with _connect_seed() as connection:
        actual = {name: (pattern, sub) for name, pattern, sub in connection.execute(
            "SELECT exercise_name, movement_pattern, movement_subpattern FROM exercises"
        )}
    for name, (old, sub, new, target) in PATTERNS.items():
        assert (old, sub) != (new, target)
        assert actual[name] == (new, target), name
