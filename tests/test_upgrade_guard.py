"""Contracts for ``utils/upgrade_guard.py``: protect a database before its schema changes (#952).

``start()`` drives the real ``init_runtime()`` outside TESTING mode, because
TESTING replaces the plan and log tables unconditionally and would hide the
behavior under test. Only the catalog upgrade is stubbed, to keep the small
synthetic catalogs small.
"""
from __future__ import annotations

import re
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import UUID

import pytest

import utils.auto_backup as auto_backup
import utils.catalog_upgrade as catalog_upgrade
import utils.config
import utils.db_initializer as db_initializer
import utils.runtime_init as runtime_init
import utils.upgrade_guard as upgrade_guard
from tests.fixtures.historical_schemas import NOVEMBER_2025_ID_KEYED, OCTOBER_2025, build
from utils.database import DatabaseHandler
from utils.db_initializer import UnsupportedSchemaError
from utils.schema_registry import run_all_initializers
from utils.schema_snapshot import schema_fingerprint
from utils.upgrade_guard import ADDED_COLUMNS, REQUIRED_TABLES, UpgradeBackupError

UTILS = Path(__file__).resolve().parents[1] / "utils"


@pytest.fixture(autouse=True)
def outside_testing_mode(monkeypatch, tmp_path):
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.delenv("DB_FILE", raising=False)
    monkeypatch.setenv("HT_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setattr(utils.config, "DB_FILE", str(tmp_path / "unused.db"))
    monkeypatch.setattr(catalog_upgrade, "resolve_catalog_seed_path", lambda: tmp_path / "no-seed.db")
    runtime_init._reset_for_tests()
    yield
    runtime_init._reset_for_tests()


@pytest.fixture
def start(monkeypatch):
    """Start the app on a database, as a new process would."""
    def run(database: Path) -> runtime_init.RuntimeInitOutcome:
        runtime_init._reset_for_tests()
        monkeypatch.setattr(db_initializer, "_INITIALIZATION_COMPLETE", False)
        return runtime_init.init_runtime(db_file=str(database))
    return run


@pytest.fixture
def database(tmp_path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder / "database.db"


@pytest.fixture
def outdated(database, start) -> Path:
    """A small database that needs an additive upgrade: no saved exercise order."""
    current = database.with_name("current.db")
    start(current)
    with closing(sqlite3.connect(current)) as connection, connection:
        connection.executescript("DELETE FROM exercise_isolated_muscles; DELETE FROM exercises;")
        connection.executemany(
            "INSERT INTO exercises (exercise_name) VALUES (?)", [("Squat",), ("Row",), ("Press",)]
        )
        connection.executemany(
            "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, "
            "weight) VALUES ('Routine A', ?, 3, 6, 8, 50.0)", [("Squat",), ("Row",), ("Press",)]
        )
        connection.execute("ALTER TABLE user_selection DROP COLUMN exercise_order")
    current.rename(database)
    return database


def rows(database: Path, table: str) -> list[tuple]:
    with closing(sqlite3.connect(database)) as connection:
        return connection.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()


def columns(database: Path, table: str) -> set[str]:
    with closing(sqlite3.connect(database)) as connection:
        return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def pre_upgrade_backups(database: Path) -> list[Path]:
    return sorted((database.parent / "auto_backup").glob("pre_upgrade_*.db"))


def folder_state(database: Path) -> dict[str, bytes]:
    return {
        path.relative_to(database.parent).as_posix(): path.read_bytes()
        for path in database.parent.rglob("*") if path.is_file()
    }


def inspect(database: Path) -> upgrade_guard.SchemaInspection:
    with closing(sqlite3.connect(database)) as connection:
        return upgrade_guard.inspect_schema(connection)


# --- Layouts that cannot be upgraded without dropping rows ---------------------


@pytest.mark.parametrize("exercises", [5, 150])
@pytest.mark.parametrize("logs", [0, 1])
@pytest.mark.parametrize(
    ("schema", "blocked"),
    [(OCTOBER_2025, "user_selection"), (NOVEMBER_2025_ID_KEYED, "exercises")],
    ids=["unknown-plan", "unknown-catalog"],
)
def test_startup_refuses_an_unknown_nonempty_layout_it_would_have_to_empty(
    database, start, schema, blocked, logs, exercises
):
    build(database, schema, exercises=exercises, logs=logs)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(f"ALTER TABLE {blocked} ADD COLUMN unknown_payload TEXT DEFAULT 'retain me'")
    before = folder_state(database)

    with pytest.raises(UnsupportedSchemaError) as refusal:
        start(database)

    assert folder_state(database) == before, "a refused start changed or added a file"
    message = str(refusal.value)
    assert blocked in message
    assert str(database) in message
    assert "has not changed the database" in message


def test_the_whole_database_is_inspected_before_the_first_table_changes(database, start):
    """``exercises`` is initialized first and only needs new columns here, while
    two unknown table shapes initialized after it cannot be upgraded."""
    build(database, OCTOBER_2025, logs=2)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("ALTER TABLE user_selection ADD COLUMN unknown_payload TEXT DEFAULT 'retain me'")
        connection.execute("ALTER TABLE workout_log ADD COLUMN unknown_payload TEXT DEFAULT 'retain me'")
    inspection = inspect(database)

    assert "exercises.movement_pattern" in inspection.pending
    assert inspection.blocked == {"user_selection": 3, "workout_log": 2}
    with pytest.raises(UnsupportedSchemaError, match=r"user_selection \(3 rows\), workout_log \(2 rows\)"):
        start(database)
    assert "movement_pattern" not in columns(database, "exercises")


@pytest.mark.parametrize("schema", [OCTOBER_2025, NOVEMBER_2025_ID_KEYED])
def test_the_initializer_itself_never_drops_a_table_that_holds_rows(database, monkeypatch, schema):
    """``run_all_initializers()`` has callers that do not go through startup."""
    build(database, schema, logs=0)
    plan = rows(database, "user_selection")
    monkeypatch.setattr(utils.config, "DB_FILE", str(database))

    with pytest.raises(UnsupportedSchemaError, match="still holds data"):
        run_all_initializers(force_base=True)

    assert rows(database, "user_selection") == plan


def test_an_old_layout_without_plan_or_log_rows_is_still_upgraded(database, start):
    build(database, OCTOBER_2025, logs=0)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("DELETE FROM user_selection")
    original = rows(database, "exercises")
    assert len(original) == 5

    start(database)

    assert [row[:len(original[0])] for row in rows(database, "exercises")] == original
    assert inspect(database) == upgrade_guard.SchemaInspection({}, (), False)
    assert len(pre_upgrade_backups(database)) == 1


def test_empty_unsupported_plan_is_replaced_before_order_backfill(database, start):
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("CREATE TABLE user_selection (note TEXT)")
    start(database)
    assert {"id", "exercise_order"} <= columns(database, "user_selection")
    assert inspect(database) == upgrade_guard.SchemaInspection({}, (), False)


# --- The verified backup -------------------------------------------------------


def test_a_small_database_is_backed_up_before_its_schema_changes(outdated, start):
    original = rows(outdated, "user_selection")
    assert len(rows(outdated, "exercises")) < auto_backup.MIN_EXERCISES_TO_BACKUP

    start(outdated)

    backups = pre_upgrade_backups(outdated)
    assert len(backups) == 1
    assert "exercise_order" not in columns(backups[0], "user_selection")
    assert rows(backups[0], "user_selection") == original
    assert "exercise_order" in columns(outdated, "user_selection")
    assert [path.name for path in backups[0].parent.iterdir()] == [backups[0].name]


def _backup_raises(monkeypatch, _database):
    def full_disk(*_args):
        raise OSError("No space left on device")
    monkeypatch.setattr(upgrade_guard, "publish_without_overwrite", full_disk)


def _backup_folder_is_a_file(_monkeypatch, database):
    (database.parent / "auto_backup").write_text("in the way")


def _copy_loses_a_row(monkeypatch, _database):
    verify = upgrade_guard._verify_backup

    def damage_then_verify(copy, expected):
        with closing(sqlite3.connect(copy)) as connection, connection:
            connection.execute("DELETE FROM user_selection WHERE exercise = 'Row'")
        verify(copy, expected)
    monkeypatch.setattr(upgrade_guard, "_verify_backup", damage_then_verify)


def _copy_changes_a_value(monkeypatch, _database):
    verify = upgrade_guard._verify_backup

    def damage_then_verify(copy, expected):
        with closing(sqlite3.connect(copy)) as connection, connection:
            connection.execute("UPDATE user_selection SET weight = 51.0 WHERE exercise = 'Row'")
        verify(copy, expected)
    monkeypatch.setattr(upgrade_guard, "_verify_backup", damage_then_verify)


@pytest.mark.parametrize(
    "fail",
    [_backup_raises, _backup_folder_is_a_file, _copy_loses_a_row, _copy_changes_a_value],
)
def test_startup_stops_when_the_backup_cannot_be_made_or_verified(
    outdated, start, monkeypatch, fail
):
    fail(monkeypatch, outdated)
    before = folder_state(outdated)

    with pytest.raises(UpgradeBackupError, match="could not be backed up first"):
        start(outdated)

    assert folder_state(outdated) == before, "a stopped start changed or left a file"


def test_rotation_never_removes_the_pre_upgrade_backup(outdated, start):
    start(outdated)
    backup = pre_upgrade_backups(outdated)[0]
    for day in range(1, auto_backup.AUTO_BACKUP_KEEP + 4):
        shutil.copyfile(backup, backup.parent / f"database_202601{day:02d}_000000.db")

    auto_backup._rotate(backup.parent, auto_backup.AUTO_BACKUP_KEEP)

    assert backup.is_file()
    assert len(list(backup.parent.glob("database_*.db"))) == auto_backup.AUTO_BACKUP_KEEP


def test_a_failed_upgrade_does_not_add_a_backup_on_every_retry(outdated, start, monkeypatch):
    def broken(**_kwargs):
        raise RuntimeError("schema")

    with monkeypatch.context() as patch:
        patch.setattr(runtime_init, "run_all_initializers", broken)
        for _ in range(3):
            with pytest.raises(RuntimeError, match="schema"):
                start(outdated)
    assert len(pre_upgrade_backups(outdated)) == 1

    start(outdated)
    assert len(pre_upgrade_backups(outdated)) == 1


def test_a_database_with_broken_links_can_still_be_backed_up(outdated, start):
    """The relocation check refuses these; an exact copy is still a good backup."""
    with closing(sqlite3.connect(outdated)) as connection, connection:
        connection.execute(
            "INSERT INTO workout_log (workout_plan_id, routine, exercise) VALUES (999, 'R', 'Row')"
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall()

    start(outdated)

    assert len(rows(pre_upgrade_backups(outdated)[0], "workout_log")) == 1


def test_text_that_is_not_valid_utf8_can_still_be_backed_up(outdated, start):
    with closing(sqlite3.connect(outdated)) as connection, connection:
        connection.execute("UPDATE exercises SET utility = CAST(x'ff' AS TEXT)")

    start(outdated)

    with closing(sqlite3.connect(pre_upgrade_backups(outdated)[0])) as connection:
        connection.text_factory = bytes
        assert connection.execute("SELECT DISTINCT utility FROM exercises").fetchall() == [(b"\xff",)]


_INTERRUPTED_WRITE = """
import os, sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
connection.execute("PRAGMA journal_mode = " + sys.argv[2])
connection.execute("PRAGMA cache_size = 1")
connection.execute("UPDATE user_selection SET weight = 77.0")
if sys.argv[2] == "WAL":
    connection.commit()
else:
    connection.executemany("INSERT INTO exercises (exercise_name, utility) VALUES (?, ?)",
                           [(f"Unsaved {n}", "x" * 900) for n in range(400)])
os._exit(0)
"""


@pytest.mark.parametrize(
    ("journal", "sidecar", "weight"), [("WAL", "-wal", 77.0), ("DELETE", "-journal", 50.0)]
)
def test_the_backup_holds_the_saved_state_after_an_interrupted_run(
    outdated, start, journal, sidecar, weight
):
    """Saved work can live only in the WAL, and unsaved work must be rolled back."""
    subprocess.run([sys.executable, "-c", _INTERRUPTED_WRITE, str(outdated), journal], check=True)
    assert outdated.with_name(outdated.name + sidecar).stat().st_size > 0

    start(outdated)

    backup = pre_upgrade_backups(outdated)[0]
    with closing(sqlite3.connect(backup)) as connection:
        saved = connection.execute("SELECT DISTINCT weight FROM user_selection").fetchall()
        assert connection.execute("SELECT COUNT(*) FROM exercises").fetchone() == (3,)
    assert saved == [(weight,)]


# --- Databases that need nothing -----------------------------------------------


def test_a_current_database_and_a_fresh_install_gain_no_backup(outdated, start):
    start(outdated)
    count = len(pre_upgrade_backups(outdated))
    start(outdated)
    assert len(pre_upgrade_backups(outdated)) == count == 1

    fresh = outdated.parent / "fresh" / "database.db"
    assert start(fresh).seeded is True
    assert not (fresh.parent / "auto_backup").exists()


def damage(database: Path, table: str) -> bytes:
    """Destroy one table's page. The file still opens, so recovery leaves it alone."""
    with closing(sqlite3.connect(database)) as connection:
        size = connection.execute("PRAGMA page_size").fetchone()[0]
        page = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone()[0]
    content = bytearray(database.read_bytes())
    content[(page - 1) * size:page * size] = b"\xff" * size
    database.write_bytes(content)
    return bytes(content)


def test_damage_does_not_stop_a_start_that_needs_no_upgrade(outdated, start):
    start(outdated)
    damage(outdated, "workout_log")

    assert start(outdated).seeded is False


# catalog_version fails while the guard looks for rows, user_selection only
# while it reads every value for the backup.
@pytest.mark.parametrize("table", ["catalog_version", "user_selection"])
def test_damage_stops_an_upgrade(outdated, start, table):
    content = damage(outdated, table)

    with pytest.raises(UpgradeBackupError, match="malformed"):
        start(outdated)

    assert outdated.read_bytes() == content
    assert not pre_upgrade_backups(outdated)


@pytest.mark.parametrize("state", ["pre-upgrade", "missing-row", "invalid-row"])
def test_generation_upgrade_is_backed_up_once_and_stable(database, start, state):
    start(database)
    [(key, old)] = rows(database, "reset_generation")
    assert key == 1 and UUID(old).version == 4
    with closing(sqlite3.connect(database)) as db:
        db.execute("INSERT INTO user_profile (id, age) VALUES (1, 42)")
        if state == "pre-upgrade":
            db.execute("DROP TABLE reset_generation")
        elif state == "missing-row":
            db.execute("DELETE FROM reset_generation")
        else:
            db.execute("UPDATE reset_generation SET generation = ?", ("0" * 32,))
        db.commit()
        before = schema_fingerprint(db)
    assert "reset_generation" in inspect(database).pending
    start(database)
    [backup] = pre_upgrade_backups(database)
    with closing(sqlite3.connect(backup)) as db:
        assert schema_fingerprint(db) == before
    [(key, current)] = rows(database, "reset_generation")
    assert key == 1 and current != old and UUID(current).version == 4 and UUID(current).hex == current
    with closing(sqlite3.connect(database)) as db:
        after = schema_fingerprint(db)
        for name, digest in before.items():
            if name != "table reset_generation" and not (state == "pre-upgrade" and name == "schema"):
                assert after[name] == digest, name
    start(database)
    assert rows(database, "reset_generation") == [(1, current)]
    assert pre_upgrade_backups(database) == [backup]


def test_generation_only_upgrade_preserves_protected_plan_with_unusable_order(database, start, caplog):
    start(database)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("DROP TABLE reset_generation")
        db.execute(db_initializer.marker_sql(db_initializer.CATALOG_MARKER))
        db.execute(db_initializer.marker_sql(db_initializer.PLAN_MARKER))
        db.executemany(
            "INSERT INTO exercises (exercise_name) VALUES (?)", [("Custom A",), ("Custom B",)]
        )
        db.executemany(
            "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, "
            "weight, exercise_order) VALUES ('Routine A', ?, 3, 6, 8, 50.0, ?)",
            [("Custom A", None), ("Custom B", "unknown")],
        )
    assert inspect(database).pending == ("reset_generation",)
    plan = rows(database, "user_selection")

    start(database)

    assert "Cannot append to the saved exercise order" in caplog.text
    assert rows(database, "user_selection") == plan
    assert not inspect(database).pending
    [(key, current)] = rows(database, "reset_generation")
    assert key == 1 and UUID(current).version == 4
    [backup] = pre_upgrade_backups(database)
    assert rows(backup, "user_selection") == plan
    start(database)
    assert rows(database, "reset_generation") == [(1, current)]
    assert rows(database, "user_selection") == plan


def test_generation_failure_rolls_back_the_guarded_upgrade(database, start, monkeypatch):
    start(database)
    with closing(sqlite3.connect(database)) as db:
        db.execute("DROP TABLE reset_generation")
        db.execute("INSERT INTO user_profile (id, age) VALUES (1, 37)")
        db.commit()
        before = schema_fingerprint(db)
    execute = DatabaseHandler.execute_query

    def interrupt(db, query, *args, **kwargs):
        result = execute(db, query, *args, **kwargs)
        if query.startswith("INSERT INTO main.reset_generation"):
            assert db.connection.in_transaction
            raise RuntimeError("after seed")
        return result

    monkeypatch.setattr(DatabaseHandler, "execute_query", interrupt)
    with pytest.raises(RuntimeError, match="after seed"):
        start(database)
    [backup] = pre_upgrade_backups(database)
    for path in (database, backup):
        with closing(sqlite3.connect(path)) as db:
            assert schema_fingerprint(db) == before


def test_generation_upgrade_rechecks_the_verified_file_under_the_writer_lock(database, start, monkeypatch):
    start(database)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("DROP TABLE reset_generation")
        db.execute("INSERT INTO user_profile (id, age) VALUES (1, 30)")
    prepare = runtime_init.prepare_schema_upgrade

    def change_after_backup(path):
        authorization = prepare(path)
        with closing(sqlite3.connect(path)) as other, other:
            other.execute("UPDATE user_profile SET age = 31")
        return authorization

    monkeypatch.setattr(runtime_init, "prepare_schema_upgrade", change_after_backup)
    with pytest.raises(UpgradeBackupError, match="changed before its upgrade"):
        start(database)
    [backup] = pre_upgrade_backups(database)
    with closing(sqlite3.connect(backup)) as old, closing(sqlite3.connect(database)) as live:
        assert old.execute("SELECT age FROM user_profile").fetchone() == (30,)
        assert live.execute("SELECT age FROM user_profile").fetchone() == (31,)
        assert "reset_generation" not in upgrade_guard.table_names(live)


@pytest.mark.parametrize("collision", [
    "CREATE TABLE reset_generation (id INTEGER, generation TEXT)",
    "CREATE VIEW RESET_GENERATION AS SELECT 1 AS id",
])
def test_incompatible_generation_layout_is_refused_before_any_change(database, start, collision):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(collision)
        if collision.startswith("CREATE TABLE"):
            db.execute("INSERT INTO reset_generation VALUES (1, 'keep')")
    before = folder_state(database)
    with pytest.raises(UnsupportedSchemaError, match="reset_generation"):
        start(database)
    assert folder_state(database) == before


# --- The guard knows every change the initializers make ------------------------


def test_required_tables_are_exactly_the_tables_startup_creates(database, start):
    start(database)
    with closing(sqlite3.connect(database)) as connection:
        assert upgrade_guard.table_names(connection) == REQUIRED_TABLES


def test_every_added_column_is_known_to_the_guard():
    """A new ``ADD COLUMN`` must be listed, or it would run without a backup."""
    found = set()
    for source in UTILS.glob("*.py"):
        found |= {
            (table, column)
            for table, column in re.findall(
                r"ALTER\s+TABLE\s+(\w+)\s+ADD\s+(?:COLUMN\s+)?(\S+)",
                source.read_text(encoding="utf-8"),
                re.IGNORECASE,
            )
        }
    from utils.program_backup import _EXECUTION_COLUMN_NAMES
    found.remove(("program_backup_items", "{column}"))
    found |= {("program_backup_items", column) for column in _EXECUTION_COLUMN_NAMES}

    assert found == {(table, column) for table, added in ADDED_COLUMNS.items() for column in added}


@pytest.mark.parametrize(
    ("table", "column"),
    [(table, column) for table, added in ADDED_COLUMNS.items() for column in added],
)
def test_a_missing_column_is_pending_until_startup_adds_it(
    database, monkeypatch, schema_template, table, column
):
    """Otherwise a column startup never adds would cause a new backup on every start."""
    database.write_bytes(Path(schema_template).read_bytes())
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("DROP INDEX IF EXISTS idx_volume_plans_single_active")
        connection.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    assert inspect(database).pending == (f"{table}.{column}",)

    monkeypatch.setattr(utils.config, "DB_FILE", str(database))
    run_all_initializers(force_base=True)

    assert inspect(database).pending == ()


def test_the_inspection_connection_cannot_write(outdated):
    with closing(upgrade_guard._open_without_writing(outdated)) as connection:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("DELETE FROM user_selection")
    with DatabaseHandler(str(outdated)) as db:
        assert db.fetch_one("SELECT COUNT(*) AS n FROM user_selection") == {"n": 3}
