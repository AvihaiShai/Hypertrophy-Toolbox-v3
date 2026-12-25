"""Erase All Data's drop phase is all-or-nothing (#957, N3).

``erase_data()`` drops every owned table, then rebuilds the schema. These tests
force one ``DROP TABLE`` to fail with a real SQLite error and check, on a fresh
connection, that every owned table and every row is still there and that the
rebuild never ran.

A trigger cannot abort ``DROP TABLE``, so the failure comes from a foreign-key
guard created in this test's own database only: a row that references a
``user_selection`` row with no ``ON DELETE`` action. With ``foreign_keys = ON``
the implicit ``DELETE`` that ``DROP TABLE user_selection`` performs fails with
``sqlite3.IntegrityError``, after ``program_backups`` has already been dropped
in the same request.
"""
from __future__ import annotations

import importlib
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from types import ModuleType
from typing import Any

import pytest

from utils.database import DatabaseHandler
from utils.schema_registry import OWNED_TABLES_DROP_ORDER

ERASE_BODY = {"confirm": "ERASE_ALL_DATA"}
ERASE_MESSAGE = "All data has been erased and tables reinitialized successfully."
FAILING_TABLE = "user_selection"
GUARD_TABLE = "erase_fk_guard"

# One row per owned table, each with values unlike any default, so a rebuilt
# or partly rewritten table cannot pass as unchanged.
SEED_STATEMENTS: tuple[tuple[str, tuple[Any, ...]], ...] = (
    (
        "INSERT INTO exercises (exercise_name, primary_muscle_group) VALUES (?, ?)",
        ("Erase Guard Press", "Chest"),
    ),
    (
        "INSERT INTO user_selection (id, routine, exercise, sets, min_rep_range, max_rep_range, "
        "rir, rpe, weight, exercise_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (7, "GYM - Erase - A", "Erase Guard Press", 4, 6, 9, 2, 8.5, 62.5, 3),
    ),
    (
        "INSERT INTO workout_log (id, workout_plan_id, routine, exercise, planned_sets, "
        "planned_min_reps, planned_max_reps, planned_rir, planned_rpe, planned_weight, "
        "scored_weight, scored_min_reps, scored_max_reps, scored_rir, scored_rpe, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (11, 7, "GYM - Erase - A", "Erase Guard Press", 4, 6, 9, 2, 8.5, 62.5,
         65.0, 7, 8, 1, 9.0, "2026-12-01 10:00:00"),
    ),
    (
        "INSERT INTO program_backups (id, name, note, backup_type, schema_version, item_count, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (5, "Before erase", "kept on failure", "manual", 1, 1, "2026-12-01 09:00:00"),
    ),
    (
        "INSERT INTO program_backup_items (id, backup_id, routine, exercise, sets, min_rep_range, "
        "max_rep_range, rir, rpe, weight, exercise_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (13, 5, "GYM - Erase - A", "Erase Guard Press", 4, 6, 9, 2, 8.5, 62.5, 3),
    ),
    (
        "INSERT INTO ignored_calibration_transfers (source_exercise_name, target_exercise_name, "
        "created_at) VALUES (?, ?, ?)",
        ("Erase Guard Press", "Incline Erase Press", "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO exercise_transfer_ratios (source_exercise_name, target_exercise_name, ratio, "
        "load_basis, relationship_type, confidence, notes, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("Erase Guard Press", "Incline Erase Press", 0.85, "total_to_total", "manual", "high",
         "seeded", "2026-12-02 08:00:00", "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO learned_strength_calibrations (exercise_name, lift_key, estimated_1rm, "
        "suggested_weight, suggested_min_reps, suggested_max_reps, confidence, sample_count, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("Erase Guard Press", "barbell_bench_press", 81.5, 62.5, 6, 9, "medium", 4,
         "2026-12-02 08:00:00", "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO user_calibration_settings (id, mode, allow_related_exercise_learning, "
        "min_sessions_for_related, updated_at) VALUES (?, ?, ?, ?, ?)",
        (1, "suggest", 1, 3, "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO fatigue_context_settings (id, enabled, context_source, context_period, "
        "updated_at) VALUES (?, ?, ?, ?, ?)",
        (1, 1, "logged", "last_4_weeks", "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO user_profile_preferences (tier, rep_range, updated_at) VALUES (?, ?, ?)",
        ("complex", "heavy", "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) VALUES (?, ?, ?, ?)",
        ("barbell_bench_press", 101.5, 5, "2026-12-02 08:00:00"),
    ),
    (
        "INSERT INTO user_profile (id, gender, age, height_cm, weight_kg, experience_years, "
        "updated_at, week_start, measurement_system) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (1, "female", 34, 171.5, 66.5, 6.5, "2026-12-02 08:00:00", "sunday", "imperial"),
    ),
    (
        "INSERT INTO body_composition_snapshots (captured_at, bodyweight_kg, height_cm, waist_cm, "
        "age_years, gender, bfp_bmi, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("2026-12-02T08:00:00", 66.5, 171.5, 71.0, 34, "female", 24.5, "seeded"),
    ),
    (
        "INSERT INTO progression_goals (exercise, goal_type, current_value, target_value, "
        "goal_date, created_at, completed, progression_option) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("Erase Guard Press", "weight", 62.5, 70.0, "2027-01-15", "2026-12-02 08:00:00", 0,
         "weight"),
    ),
    (
        "INSERT INTO volume_plans (id, training_days, created_at, is_active, mode) "
        "VALUES (?, ?, ?, ?, ?)",
        (9, 4, "2026-12-02 08:00:00", 1, "advanced"),
    ),
    (
        "INSERT INTO muscle_volumes (plan_id, muscle_group, weekly_sets, sets_per_session, status) "
        "VALUES (?, ?, ?, ?, ?)",
        (9, "Chest", 14, 3.5, "optimal"),
    ),
)

TableState = dict[str, tuple[str, list[tuple[Any, ...]]]]


@dataclass
class ExecutedStatement:
    query: str
    commit: object
    in_transaction: bool
    connection_id: int
    error: BaseException | None = None


def _connect(database_path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _seed_with_guard(database_path: str) -> None:
    with closing(_connect(database_path)) as connection:
        for statement, params in SEED_STATEMENTS:
            connection.execute(statement, params)
        # Test-only: never added to schema_template or tests/conftest.py.
        connection.execute(
            f"CREATE TABLE {GUARD_TABLE} ("
            "id INTEGER PRIMARY KEY, "
            "selection_id INTEGER NOT NULL REFERENCES user_selection(id))"
        )
        connection.execute(f"INSERT INTO {GUARD_TABLE} (id, selection_id) VALUES (1, 7)")
        connection.commit()


def _owned_table_state(database_path: str) -> TableState:
    """Every owned table's stored SQL and full rows, read on a fresh connection."""
    state: TableState = {}
    with closing(sqlite3.connect(database_path)) as connection:
        for table in OWNED_TABLES_DROP_ORDER:
            row = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
            ).fetchone()
            if row is None:
                continue
            rows = connection.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
            state[table] = (row[0], rows)
    return state


@pytest.fixture
def app_module(app) -> ModuleType:
    """The ``app`` module, already imported by the ``app`` fixture."""
    return importlib.import_module("app")


@pytest.fixture
def statements(monkeypatch: pytest.MonkeyPatch) -> list[ExecutedStatement]:
    """Record every statement ``DatabaseHandler.execute_query`` runs, in order."""
    executed: list[ExecutedStatement] = []
    original = DatabaseHandler.execute_query

    def spy(self: DatabaseHandler, query: str, params: Any = None, **kwargs: Any) -> int:
        record = ExecutedStatement(
            query=query,
            commit=kwargs.get("commit", True),
            in_transaction=self.connection.in_transaction,
            connection_id=id(self.connection),
        )
        executed.append(record)
        try:
            return original(self, query, params, **kwargs)
        except BaseException as exc:
            record.error = exc
            raise

    monkeypatch.setattr(DatabaseHandler, "execute_query", spy)
    return executed


@pytest.fixture
def rebuild_calls(app_module: ModuleType, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[dict[str, Any]]]:
    """Record the schema rebuild while still running the real one."""
    calls: list[dict[str, Any]] = []
    original = app_module.run_all_initializers

    def spy(**kwargs: Any) -> None:
        calls.append(kwargs)
        original(**kwargs)

    monkeypatch.setattr(app_module, "run_all_initializers", spy)
    yield calls


def _drops(executed: list[ExecutedStatement]) -> list[ExecutedStatement]:
    return [record for record in executed if record.query.startswith("DROP TABLE")]


def _without_request_id(payload: Any) -> dict[str, Any]:
    """The response body minus its per-request ids."""
    assert isinstance(payload, dict)
    body: dict[str, Any] = {key: value for key, value in payload.items() if key != "requestId"}
    error = body.get("error")
    if isinstance(error, dict):
        body["error"] = {key: value for key, value in error.items() if key != "requestId"}
    return body


def test_drop_order_puts_backups_before_the_guarded_table():
    """Precondition: the forced failure happens after program_backups is dropped."""
    assert OWNED_TABLES_DROP_ORDER.index("program_backups") < OWNED_TABLES_DROP_ORDER.index(FAILING_TABLE)


def test_failed_drop_leaves_every_owned_table_and_row(
    client, test_db_path, statements, rebuild_calls, caplog
):
    _seed_with_guard(test_db_path)
    before = _owned_table_state(test_db_path)
    assert sorted(before) == sorted(OWNED_TABLES_DROP_ORDER)
    empty = [table for table, (_sql, rows) in before.items() if not rows]
    assert empty == [], f"seed left owned tables empty: {empty}"

    caplog.set_level(logging.ERROR)
    response = client.post("/erase-data", json=ERASE_BODY)

    # The existing 500 envelope, unchanged.
    assert response.status_code == 500
    assert _without_request_id(response.get_json()) == {
        "ok": False,
        "status": "error",
        "message": "Failed to erase data",
        "error": {"code": "INTERNAL_ERROR", "message": "Failed to erase data"},
    }

    # The 500 came from the foreign-key failure, not from some earlier refusal.
    logged = [
        record for record in caplog.records
        if record.getMessage() == "Error erasing data" and record.exc_info
    ]
    assert len(logged) == 1
    exc_info = logged[0].exc_info
    assert exc_info is not None
    assert exc_info[0] is sqlite3.IntegrityError
    assert str(exc_info[1]) == "FOREIGN KEY constraint failed"

    # The earlier drops, program_backups among them, really ran first.
    failing_index = OWNED_TABLES_DROP_ORDER.index(FAILING_TABLE)
    drops = _drops(statements)
    assert [record.query for record in drops] == [
        f"DROP TABLE IF EXISTS {table}" for table in OWNED_TABLES_DROP_ORDER[: failing_index + 1]
    ]
    assert "DROP TABLE IF EXISTS program_backups" in [record.query for record in drops[:-1]]
    assert all(record.error is None for record in drops[:-1])
    assert isinstance(drops[-1].error, sqlite3.IntegrityError)

    # No rebuild after a failed drop phase.
    assert rebuild_calls == []

    # Fresh connection: every owned table and every row is as it was.
    after = _owned_table_state(test_db_path)
    missing = sorted(set(before) - set(after))
    assert missing == [], f"tables dropped despite the failure: {missing}"
    assert after == before

    # The drops ran inside one explicit transaction on one connection.
    assert len({record.connection_id for record in drops}) == 1
    assert all(record.in_transaction for record in drops)


def test_erase_succeeds_after_the_guard_row_is_removed(
    client, test_db_path, statements, rebuild_calls
):
    _seed_with_guard(test_db_path)
    assert client.post("/erase-data", json=ERASE_BODY).status_code == 500
    assert rebuild_calls == []

    with closing(_connect(test_db_path)) as connection:
        connection.execute(f"DELETE FROM {GUARD_TABLE}")
        connection.commit()

    first_request = len(statements)
    response = client.post("/erase-data", json=ERASE_BODY)

    assert response.status_code == 200
    # TESTING=1 is an explicit skip.
    assert _without_request_id(response.get_json()) == {
        "ok": True,
        "status": "success",
        "data": {"auto_backup": None, "auto_backup_skipped": "testing"},
        "message": ERASE_MESSAGE,
    }
    assert rebuild_calls == [{"force_base": True}]
    # The drop phase; the rebuild that follows issues drops of its own.
    second_drops = _drops(statements[first_request:])[: len(OWNED_TABLES_DROP_ORDER)]
    assert [record.query for record in second_drops] == [
        f"DROP TABLE IF EXISTS {table}" for table in OWNED_TABLES_DROP_ORDER
    ]

    after = _owned_table_state(test_db_path)
    assert sorted(after) == sorted(OWNED_TABLES_DROP_ORDER)
    assert {table: rows for table, (_sql, rows) in after.items() if rows} == {}
    with closing(sqlite3.connect(test_db_path)) as connection:
        exercise = connection.execute(
            "SELECT exercise_name FROM exercises WHERE exercise_name = ?", ("Erase Guard Press",)
        ).fetchone()
    assert exercise == ("Erase Guard Press",)
