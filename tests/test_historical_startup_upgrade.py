from __future__ import annotations

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from uuid import UUID

import pytest

from tests.generation_client import pinned_client
from tests.fixtures.historical_schemas import (
    NOVEMBER_2025_NAME_KEYED,
    OCTOBER_VOLUME,
    OCTOBER_VOLUME_LAYOUTS,
    SHIPPED_LAYOUTS,
    create_layout,
    saved_program_schema,
)
ROOT = Path(__file__).resolve().parents[1]
LAYOUTS = (
    *SHIPPED_LAYOUTS,
    "october",
    "november-id",
    "november-name",
    "october-extra-mapping",
    "current-extra-mapping",
)
PLAN_IDS = (6, 12, 20, 35)
NEW_EXERCISE = "New shipped movement"
NEW_MUSCLES = ("seed muscle A", "seed muscle B")


@pytest.fixture
def seed(tmp_path):
    """A small shipped seed with an existing name and a missing one with two mappings."""
    path = tmp_path / "shipped.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        for statement in NOVEMBER_2025_NAME_KEYED[:4]:
            connection.execute(statement)
        for column in ("movement_pattern", "movement_subpattern", "youtube_video_id", "media_path"):
            connection.execute(f"ALTER TABLE exercises ADD COLUMN {column} TEXT")
        connection.executemany(
            "INSERT INTO exercises (exercise_name, movement_pattern, movement_subpattern, "
            "youtube_video_id, media_path) VALUES (?, ?, ?, ?, ?)",
            [
                ("Held Row", "shipped pattern", "shipped subpattern", "new video", "/media/row.png"),
                (NEW_EXERCISE, "shipped pattern", None, "another video", None),
            ],
        )
        connection.executemany(
            "INSERT INTO exercise_isolated_muscles VALUES (?, ?)",
            [(NEW_EXERCISE, muscle) for muscle in NEW_MUSCLES],
        )
    return path


def _rows(database, sql, parameters=()):
    with closing(sqlite3.connect(database)) as connection:
        return connection.execute(sql, parameters).fetchall()


def _snapshot(database, *, backup=False):
    """Read full schema and storage classes in an independent connection."""
    if backup:
        connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        connection = sqlite3.connect(database)
    with closing(connection):
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        schema = connection.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY type, name"
        ).fetchall()
        connection.text_factory = bytes
        tables = {}
        for kind, name, _, _ in schema:
            if kind != "table":
                continue
            columns = tuple(row[1].decode() for row in connection.execute(f'PRAGMA table_info("{name}")'))
            rows = _typed_rows(connection, name, columns)
            tables[name] = (columns, Counter(rows))
    return schema, tables


def _typed_rows(connection, table, columns):
    quoted = [f'"{column}"' for column in columns]
    selection = ", ".join(quoted + [f"typeof({column})" for column in quoted])
    return connection.execute(f'SELECT {selection} FROM "{table}"').fetchall()


def _backups(database):
    return sorted((database.parent / "auto_backup").glob("pre_upgrade_*.db"))


def _assert_backup(database, before):
    backups = _backups(database)
    assert len(backups) == 1
    assert _snapshot(backups[0], backup=True) == before
    return backups[0]


def _assert_preserved(database, before):
    _, tables = before
    with closing(sqlite3.connect(database)) as connection:
        connection.text_factory = bytes
        for table, (columns, original) in tables.items():
            if table == "catalog_version":
                # Required seed version is validated separately from user rows.
                continue
            if table == "sqlite_sequence":
                old = {row[0]: row[1] for row in original}
                new = dict(connection.execute("SELECT name, seq FROM sqlite_sequence"))
                for name, sequence in old.items():
                    # Catalog insertions may allocate IDs after the historical
                    # high-water mark. All other sequences must stay exact.
                    if name in (b"exercises", b"exercise_isolated_muscles"):
                        assert new[name] >= sequence
                    else:
                        assert new[name] == sequence
                continue
            if table == "user_selection" and "exercise_order" in columns:
                # Missing positions are checked separately. All other values,
                # including duplicate rows, must still compare exactly.
                index = columns.index("exercise_order")
                original = Counter(
                    row[:index] + row[index + 1:len(columns) + index]
                    + row[len(columns) + index + 1:]
                    for row in original.elements()
                )
                columns = tuple(col for col in columns if col != "exercise_order")
            final = Counter(_typed_rows(connection, table, columns))
            if table in ("exercises", "exercise_isolated_muscles"):
                assert final >= original, table
            else:
                assert final == original, table


def _assert_complete(database):
    from utils.upgrade_guard import REQUIRED_TABLES

    schema, tables = _snapshot(database)
    assert REQUIRED_TABLES <= tables.keys()
    [(key, value)] = _rows(database, "SELECT * FROM reset_generation")
    assert key == 1 and UUID(value).version == 4 and UUID(value).hex == value
    assert not _rows(database, "PRAGMA foreign_key_check")
    for table, parent, source, target in (
        ("user_selection", "exercises", "exercise", "exercise_name"),
        ("workout_log", "user_selection", "workout_plan_id", "id"),
        ("exercise_isolated_muscles", "exercises", "exercise_name", "exercise_name"),
    ):
        assert (parent, source, target, "CASCADE") in {
            (row[2], row[3], row[4], row[6])
            for row in _rows(database, f"PRAGMA foreign_key_list({table})")
        }
    assert "exercise_order" in tables["user_selection"][0]
    assert _rows(
        database,
        "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = ? ORDER BY muscle",
        (NEW_EXERCISE,),
    ) == [(muscle,) for muscle in NEW_MUSCLES]
    assert _rows(database, "SELECT version, content_hash FROM catalog_version WHERE id = 1")
    return schema, tables


def _positions(database):
    return _rows(database, "SELECT id, exercise_order FROM user_selection ORDER BY id")


def _runtime_command(database, seed, action):
    env = dict(os.environ)
    env.pop("TESTING", None)
    env.pop("FLASK_ENV", None)
    wal = database.exists() and _rows(database, "PRAGMA journal_mode") == [("wal",)]
    env.update(
        DB_FILE=str(database),
        HT_RUNTIME_DIR=str(database.parent / "runtime"),
        HT_PORT="51953",
        HT_NO_BROWSER="1",
        FLASK_DEBUG="0" if wal else "1",
    )
    command = [
        sys.executable, "-u", "-c",
        "from tests.test_historical_startup_upgrade import _child; _child()",
        str(seed), action,
    ]
    return command, env


def _startup(database, seed, action="start", *, succeeds=True):
    command, env = _runtime_command(database, seed, action)
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    message = result.stdout + result.stderr
    if succeeds:
        assert result.returncode == 0, message
    else:
        assert result.returncode != 0, f"Startup unexpectedly succeeded\n{message}"
    return result


def _child():
    """Run real runtime initialization in a new interpreter with scratch seed paths."""
    seed, action = Path(sys.argv[1]), sys.argv[2]
    database = Path(os.environ["DB_FILE"])
    writes = []
    if action in ("observe-reads", "observe-restart"):
        writes = _observe_catalog_writes()
        if action == "observe-reads":
            _read_catalog_through_app()
            assert not writes, writes
            return
    if action.startswith(("kill-", "fail-", "drift-")):
        _observe_sql(database, action)
    import utils.catalog_seed as catalog_seed

    catalog_seed.resolve_catalog_seed_path = lambda: seed
    import utils.catalog_upgrade as catalog_upgrade

    catalog_upgrade.resolve_catalog_seed_path = lambda: seed
    if "TEST_SHIPPED_HASHES" in os.environ:
        catalog_upgrade.SHIPPED_CATALOG_HASHES = tuple(os.environ["TEST_SHIPPED_HASHES"].split(","))
    from utils.runtime_init import init_runtime

    if action.startswith("publish-"):
        publish = catalog_seed.publish_without_overwrite

        def pause_after_publication(source, target):
            publish(source, target)
            successor = seed.with_name("successor.db")
            if action != "publish-edited":
                _startup(database, seed)
                if action == "publish-newer":
                    _startup(database, successor)
                print(json.dumps(_rows(database, "SELECT * FROM catalog_version")), flush=True)
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute("UPDATE exercises SET equipment = 'local' WHERE exercise_name = 'Held Row'")
            seed.write_bytes(successor.read_bytes())

        catalog_seed.publish_without_overwrite = pause_after_publication

    outcome = init_runtime()
    if action == "observe-restart":
        assert not writes, writes
    if action == "start":
        print(json.dumps({"seeded": outcome.seeded}))
    elif action == "reinitialize":
        from utils.db_initializer import initialize_database

        initialize_database(force=True)
    elif action == "save-exercise":
        from utils.exercise_manager import ExerciseManager

        for name in ("Held Row", "Local addition"):
            result = ExerciseManager.save_exercise(
                {
                    "exercise_name": name,
                    "primary_muscle_group": "Chest",
                    "equipment": "Dumbbell",
                    "stabilizers": None,
                    "synergists": None,
                }
            )
            assert result["exercise_name"] == name, result
    elif action in ("restore", "erase", "delete-volume"):
        from app import create_app

        client = pinned_client(create_app(config_overrides={"TESTING": True}))
        if action == "restore":
            response = client.post("/api/backups/73/restore", json={})
        elif action == "delete-volume":
            response = client.delete("/api/volume_plan/7")
        else:
            response = client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
        assert response.status_code == 200, response.get_json()
        print(json.dumps(response.get_json()))


def _observe_catalog_writes():
    """Observe statements compiled on every subsequent SQLite connection."""
    connect = sqlite3.connect
    writes = []
    tables = {"exercises", "exercise_isolated_muscles"}
    write_operations = {
        sqlite3.SQLITE_INSERT,
        sqlite3.SQLITE_UPDATE,
        sqlite3.SQLITE_DELETE,
        sqlite3.SQLITE_CREATE_TABLE,
        sqlite3.SQLITE_DROP_TABLE,
        sqlite3.SQLITE_CREATE_TEMP_TABLE,
        sqlite3.SQLITE_DROP_TEMP_TABLE,
    }

    def authorize(operation, first, second, schema, source):
        table = second if operation == sqlite3.SQLITE_ALTER_TABLE else first
        if table and table.casefold() in tables and (
            operation in write_operations or operation == sqlite3.SQLITE_ALTER_TABLE
        ):
            writes.append((operation, table, schema, source))
        return sqlite3.SQLITE_OK

    def observed_connect(*args, **kwargs):
        connection = connect(*args, **kwargs)
        connection.set_authorizer(authorize)
        return connection

    sqlite3.connect = observed_connect
    return writes


def _read_catalog_through_app():
    from app import create_app
    from utils.plan_generator import generate_starter_plan

    client = create_app(config_overrides={"TESTING": True}).test_client()
    summary_headers = {"X-Requested-With": "XMLHttpRequest"}
    for path in (
        "/workout_plan", "/get_all_exercises", "/api/volume_progress",
        "/weekly_summary", "/session_summary", "/fatigue",
    ):
        headers = summary_headers if path in ("/weekly_summary", "/session_summary") else {}
        response = client.get(path, headers=headers)
        assert response.status_code == 200, (path, response.status_code)
        if response.is_json:
            assert response.get_json()["status"] == "success", path
    response = client.post("/filter_exercises", json={"advanced_isolated_muscles": "seed muscle A"})
    assert response.status_code == 200
    assert response.get_json()["data"] == [NEW_EXERCISE]
    assert generate_starter_plan(experience_level="advanced", persist=False)


def test_catalog_write_observer_detects_attempts_across_connections(monkeypatch):
    monkeypatch.setattr(sqlite3, "connect", sqlite3.connect)
    writes = _observe_catalog_writes()
    for table in ("exercises", "exercise_isolated_muscles"):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute(f"CREATE TABLE {table} (value TEXT)")
            connection.execute(f"INSERT INTO {table} VALUES ('original')")
            connection.execute("CREATE TABLE unrelated (value TEXT)")
            connection.execute(
                f"CREATE TRIGGER indirect AFTER INSERT ON unrelated "
                f"BEGIN UPDATE {table} SET value = value; END"
            )
            writes.clear()
            connection.execute(f"SELECT * FROM {table}").fetchall()
            assert not writes
            connection.cursor().execute(f"UPDATE {table} SET value = value")
            assert writes.pop() == (sqlite3.SQLITE_UPDATE, table, "main", None)
            connection.executemany(f"DELETE FROM {table} WHERE value = ?", [("absent",)])
            assert writes.pop() == (sqlite3.SQLITE_DELETE, table, "main", None)
            connection.execute("INSERT INTO unrelated VALUES ('invoke trigger')")
            assert writes.pop() == (sqlite3.SQLITE_UPDATE, table, "main", "indirect")
            assert not writes
            connection.executescript(
                f"ALTER TABLE {table} RENAME TO old_catalog; "
                f"CREATE TABLE {table} AS SELECT * FROM old_catalog; DROP TABLE old_catalog;"
            )
            assert {sqlite3.SQLITE_ALTER_TABLE, sqlite3.SQLITE_CREATE_TABLE} <= {
                operation for operation, observed_table, _, _ in writes if observed_table == table
            }


def _observe_sql(database, action):
    """Kill the writer at a live SQL boundary or inject a storage failure."""
    connect = sqlite3.connect
    changed = False
    backup_completed = False
    tripped = False
    checkpoint = database.parent / "sql-checkpoint"

    def kill_writer(statement):
        checkpoint.write_text(statement, encoding="utf-8")
        # On Windows Popen may own a venv launcher. Kill the SQLite writer
        # itself so waiting for the launcher also waits for the writer.
        os.kill(os.getpid(), signal.SIGTERM if os.name == "nt" else signal.SIGKILL)

    def before(statement):
        if action == "fail-order" and statement.startswith("update") and "exercise_order" in statement:
            raise sqlite3.OperationalError("injected order failure")
        if action == "fail-registry" and statement.startswith("create table") and "program_backups" in statement:
            raise sqlite3.OperationalError("injected late registry failure")
        if action == "fail-catalog" and statement.startswith("insert") and "catalog_version" in statement:
            checkpoint.write_text(statement, encoding="utf-8")
            raise sqlite3.OperationalError("injected catalog version failure")

    def after(connection, statement):
        nonlocal changed
        if statement.startswith(("alter ", "drop ", "create ", "insert ", "update ", "delete ", "replace ")):
            changed = True
            if action == "kill-before":
                kill_writer(statement)
            if action == "kill-after" and not connection.in_transaction:
                kill_writer(statement)
        elif statement.startswith(("commit", "end")) and changed and action == "kill-after":
            kill_writer(statement)

    def mutate_source():
        nonlocal tripped
        if tripped or not backup_completed:
            return
        tripped = True
        # WAL lets another connection commit after the source read snapshot
        # has taken its view. A writer reservation can also exclude it entirely.
        try:
            with closing(connect(database, timeout=0.1)) as writer, writer:
                writer.execute(
                    "INSERT INTO user_selection (id, routine, exercise, sets, min_rep_range, "
                    "max_rep_range, weight) VALUES (203, 'Temporary', 'Held Row', 2, 5, 8, 50)"
                )
                writer.execute("DELETE FROM user_selection WHERE id = 203")
        except sqlite3.OperationalError as error:
            assert "locked" in str(error), str(error)
            checkpoint.write_text("writer excluded", encoding="utf-8")
        else:
            checkpoint.write_text("writer committed", encoding="utf-8")

    class ObservedCursor(sqlite3.Cursor):
        def execute(self, sql, parameters=()):
            statement = " ".join(sql.lower().split())
            before(statement)
            result = super().execute(sql, parameters)
            after(self.connection, statement)
            return result

        def executemany(self, sql, parameters):
            statement = " ".join(sql.lower().split())
            before(statement)
            result = super().executemany(sql, parameters)
            after(self.connection, statement)
            return result

    class ObservedConnection(sqlite3.Connection):
        def cursor(self, factory=None):
            return super().cursor(ObservedCursor if factory is None else factory)

        def execute(self, sql, parameters=()):
            return self.cursor().execute(sql, parameters)

        def executemany(self, sql, parameters):
            return self.cursor().executemany(sql, parameters)

        def commit(self):
            super().commit()
            if changed and action == "kill-after":
                kill_writer("connection.commit")

        def backup(self, target, **kwargs):
            nonlocal backup_completed
            super().backup(target, **kwargs)
            backup_completed = True
            if action == "fail-verification":
                target.execute("CREATE TABLE injected_backup_damage (id INTEGER)")
                target.commit()
            elif action == "drift-sequence":
                mutate_source()

    def observed_connect(path, *args, **kwargs):
        uri = database.resolve().as_uri()
        if str(path) in (str(database), uri + "?mode=ro", uri + "?mode=rw"):
            kwargs["factory"] = ObservedConnection
        return connect(path, *args, **kwargs)

    sqlite3.connect = observed_connect


@pytest.mark.parametrize(("layout", "expected"), [
    ("shipped-oct30", "4262150f0949db5d4ddfb180d30d8abaabe2f08cb8d006b295fa208f5122ff39"),
    ("shipped-nov11", "5ad68e3ea3ac6b17055b86fb444f824f954229e781177631a630f7944b17a88d"),
    ("shipped-nov15", "b152c59186921d403bcbb8ad088936e6c2e89bffe7193e688435092ad92c2e69"),
])
def test_shipped_fixture_matches_database_blob_schema(tmp_path, layout, expected):
    # Computed directly on the three Git blobs, including indexes, triggers and
    # SQLite-created objects. CI can run these tests without any Git history.
    database = create_layout(tmp_path / "database.db", layout)
    schema, _ = _snapshot(database)
    assert hashlib.sha256(json.dumps(schema).encode()).hexdigest() == expected


@pytest.mark.parametrize("change", [
    "DROP TRIGGER exercises_norm_upd",
    "DROP TABLE muscle_aliases",
    "ALTER TABLE muscle_aliases ADD COLUMN custom TEXT",
    "DROP TRIGGER exercises_norm_ins; CREATE TRIGGER exercises_norm_ins AFTER INSERT ON exercises "
    "BEGIN DELETE FROM workout_log; END",
    "CREATE TRIGGER unexpected AFTER UPDATE ON exercises BEGIN DELETE FROM workout_log; END",
    "CREATE VIEW dependent AS SELECT * FROM exercises",
    "CREATE TABLE exercises_norm_ins (id INTEGER)",
])
def test_shipped_trigger_exception_rejects_other_dependencies(tmp_path, seed, change):
    database = create_layout(tmp_path / "live" / "database.db", "shipped-nov15")
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript(change)
    before = _snapshot(database)
    result = _startup(database, seed, succeeds=False)
    assert "UnsupportedSchemaError" in result.stderr
    assert _snapshot(database) == before
    assert not _backups(database)


def test_november_triggers_remain_active_without_rewriting_the_catalog(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "shipped-nov15")
    before = _snapshot(database)
    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("UPDATE exercises SET primary_muscle_group = ' back '")
    _startup(database, seed)
    _assert_backup(database, before)
    _assert_preserved(database, before)
    after = _assert_complete(database)
    assert [row for row in after[0] if row[0] == "trigger"] == [row for row in before[0] if row[0] == "trigger"]
    assert _rows(database, "SELECT primary_muscle_group FROM exercises WHERE exercise_name = 'Held Row'") == [
        ("BACK",)
    ]
    assert _rows(database, "SELECT primary_muscle_group FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,)) == [
        ("Upper Back",)
    ]
    _startup(database, seed)
    assert _snapshot(database) == after
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE exercises SET secondary_muscle_group = ' back ' WHERE exercise_name = ?",
                           (NEW_EXERCISE,))
    assert _rows(database, "SELECT secondary_muscle_group FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,)) == [
        ("Upper Back",)
    ]


@pytest.mark.parametrize("layout", ["shipped-oct30", *OCTOBER_VOLUME_LAYOUTS])
def test_october_volume_plan_survives_upgrade_and_can_be_deleted(tmp_path, seed, layout):
    database = create_layout(tmp_path / "live" / "database.db", layout)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE sqlite_sequence SET seq = 42 WHERE name = 'muscle_volumes'")
        connection.execute("INSERT INTO volume_plans VALUES (8, 4, '2025-11-02 12:34:56')")
        connection.execute("INSERT INTO muscle_volumes VALUES (15, 8, 'Chest', 8, 2.0, 'optimal')")
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    _assert_backup(database, before)
    assert [row for row in _snapshot(database)[0] if row[0] == "trigger"] == [
        row for row in before[0] if row[0] == "trigger"
    ]
    _startup(database, seed, "delete-volume")
    assert _rows(database, "SELECT id FROM volume_plans") == [(8,)]
    assert _rows(database, "SELECT id, plan_id FROM muscle_volumes") == [(15, 8)]
    assert not _rows(database, "PRAGMA foreign_key_check")


def _complete_with_october_volumes(tmp_path, seed, schema_template, *, protected=False):
    from utils.db_initializer import CATALOG_MARKER, PLAN_MARKER, marker_sql

    database = create_layout(
        tmp_path / "live" / "database.db", "current", current_schema=Path(schema_template),
    )
    _startup(database, seed)
    assert not _backups(database)
    with closing(sqlite3.connect(database)) as connection, connection:
        if protected:
            connection.execute(marker_sql(CATALOG_MARKER))
            connection.execute(marker_sql(PLAN_MARKER))
        connection.execute("DROP TABLE muscle_volumes")
        connection.execute(OCTOBER_VOLUME[0])
        connection.executemany(
            "INSERT INTO volume_plans (id, training_days, created_at) VALUES (?, ?, '2025-11-01')",
            [(7, 3), (8, 4)],
        )
        connection.executemany(
            "INSERT INTO muscle_volumes VALUES (?, ?, ?, 9, 3.0, 'optimal')",
            [(14, 7, "Back"), (15, 8, "Chest")],
        )
        connection.execute("UPDATE sqlite_sequence SET seq = 42 WHERE name = 'muscle_volumes'")
    assert _rows(database, "PRAGMA foreign_key_list(muscle_volumes)")[0][6] == "NO ACTION"
    return database


@pytest.mark.parametrize("protected", [False, True])
def test_complete_database_repairs_only_october_volumes(tmp_path, seed, schema_template, protected):
    database = _complete_with_october_volumes(tmp_path, seed, schema_template, protected=protected)
    before = _snapshot(database)
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute("DELETE FROM volume_plans WHERE id = 7")
    _startup(database, seed)
    assert _rows(database, "PRAGMA foreign_key_list(muscle_volumes)")[0][6] == "CASCADE"
    _assert_backup(database, before)
    after = _snapshot(database)
    assert before[1] == after[1]
    assert [row for row in before[0] if row[1] != "muscle_volumes"] == [
        row for row in after[0] if row[1] != "muscle_volumes"
    ]
    _startup(database, seed, "delete-volume")
    assert _rows(database, "SELECT id FROM volume_plans") == [(8,)]
    assert _rows(database, "SELECT id, plan_id FROM muscle_volumes") == [(15, 8)]
    assert not _rows(database, "PRAGMA foreign_key_check")
    _assert_backup(database, before)


def test_complete_volume_repair_requires_verified_backup(tmp_path, seed, schema_template):
    database = _complete_with_october_volumes(tmp_path, seed, schema_template)
    before = _snapshot(database)
    result = _startup(database, seed, "fail-verification", succeeds=False)
    assert "UpgradeBackupError" in result.stderr
    assert _snapshot(database) == before
    assert not _backups(database)
    _kill_at_sql(database, seed, "before")
    assert _snapshot(database) == before
    _assert_backup(database, before)
    _startup(database, seed)
    _assert_backup(database, before)
    assert _rows(database, "PRAGMA foreign_key_list(muscle_volumes)")[0][6] == "CASCADE"


@pytest.mark.parametrize("change", [
    "CREATE VIEW volume_view AS SELECT * FROM muscle_volumes",
    "CREATE INDEX custom_volume ON muscle_volumes(status)",
    "CREATE TABLE refs (ref INTEGER REFERENCES muscle_volumes(id))",
    "UPDATE muscle_volumes SET plan_id = 999 WHERE id = 14",
])
def test_unsafe_volume_repair_leaves_complete_database_intact(tmp_path, seed, schema_template, change):
    database = _complete_with_october_volumes(tmp_path, seed, schema_template)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(change)
    before = _snapshot(database)
    result = _startup(database, seed, succeeds=False)
    assert "UnsupportedSchemaError" in result.stderr
    assert _snapshot(database) == before


@pytest.mark.parametrize("layout", ["shipped-oct30", "shipped-nov11", "october"])
def test_deleted_october_plan_keeps_log_without_relinking(tmp_path, seed, layout):
    database = create_layout(tmp_path / "live" / "database.db", layout)
    # Log 17 would uniquely match plan 6 if ordinary link inference ran.
    expected = _snapshot(database)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE workout_log SET workout_plan_id = 999 WHERE id = 17")
    before = _snapshot(database)
    result = _startup(database, seed)
    backup = _assert_backup(database, before)
    assert _rows(backup, "SELECT workout_plan_id FROM workout_log WHERE id = 17") == [(999,)]
    _assert_preserved(database, expected)
    after = _assert_complete(database)
    assert _rows(database, "SELECT id, workout_plan_id FROM workout_log ORDER BY id") == [
        (9, 20), (17, None), (31, None),
    ]
    output = result.stdout + result.stderr
    assert "Broken workout log links cleared: 1" in output
    assert "Upper A" not in output and "Held Row" not in output
    assert next(line for line in output.splitlines() if "Broken workout log links" in line).endswith("cleared: 1")
    restart = _startup(database, seed, "reinitialize")
    assert "Broken workout log links cleared" not in restart.stdout + restart.stderr
    assert _snapshot(database) == after
    _assert_backup(database, before)


def test_october_link_repair_rolls_back_without_reporting_success(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "shipped-oct30")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE workout_log SET workout_plan_id = 999 WHERE id IN (9, 17)")
    before = _snapshot(database)
    failure = _startup(database, seed, "fail-catalog", succeeds=False)
    assert "injected catalog version failure" in failure.stderr
    assert "Broken workout log links cleared" not in failure.stdout + failure.stderr
    assert _snapshot(database) == before
    _assert_backup(database, before)
    retry = _startup(database, seed)
    assert "Broken workout log links cleared: 2" in retry.stdout + retry.stderr
    _assert_backup(database, before)


def test_unrelated_trigger_can_share_its_table_name(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript(
            "CREATE TABLE local_audit (id INTEGER);"
            "CREATE TRIGGER local_audit AFTER INSERT ON local_audit BEGIN SELECT 1; END;"
            "INSERT INTO local_audit VALUES (42);"
        )
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    assert _rows(database, "SELECT type FROM sqlite_schema WHERE name = 'local_audit' ORDER BY type") == [
        ("table",), ("trigger",)
    ]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("logs", ["mixed", "unlinked", "no-logs", "empty"])
def test_each_historical_layout_upgrades_and_restarts(tmp_path, seed, schema_template, layout, logs):
    database = create_layout(
        tmp_path / "live" / "database.db", layout, logs=logs, current_schema=Path(schema_template),
    )
    before = _snapshot(database)

    _startup(database, seed)

    after = _assert_complete(database)
    _assert_preserved(database, before)
    if layout in SHIPPED_LAYOUTS:
        retained = {"muscle_alias", "muscle_aliases", "exercises_norm_ins", "exercises_norm_upd"}
        if layout != "shipped-oct30":
            retained.add("muscle_volumes")
        assert _rows(database, "PRAGMA foreign_key_list(muscle_volumes)")[0][6] == "CASCADE"
        assert [row for row in after[0] if row[1] in retained] == [row for row in before[0] if row[1] in retained]
    assert _positions(database) == (
        [] if logs == "empty" else list(zip(PLAN_IDS, range(1, 5)))
    )
    if logs == "empty" and layout != "shipped-oct30":
        assert not _backups(database)
    else:
        _assert_backup(database, before)
    backups = _backups(database)

    _startup(database, seed, "observe-reads")
    assert _snapshot(database) == after
    _startup(database, seed, "observe-restart")

    assert _snapshot(database) == after
    assert _backups(database) == backups


@pytest.mark.parametrize("layout", [*SHIPPED_LAYOUTS, "october", "november-id", "november-name"])
def test_mixed_positions_preserve_saved_values_and_append_by_id(tmp_path, seed, layout):
    database = create_layout(tmp_path / "live" / "database.db", layout, mixed_order=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = NULL WHERE id = 12")
        connection.execute("UPDATE user_selection SET exercise_order = 9 WHERE id = 20")
        connection.execute(
            "INSERT INTO user_selection (id, routine, exercise, sets, min_rep_range, max_rep_range, "
            "weight, exercise_order) VALUES (52, 'Saved', 'Held Row', 1, 4, 6, 27, 1)"
        )
    before = _snapshot(database)

    _startup(database, seed)

    _assert_preserved(database, before)
    _assert_backup(database, before)
    assert _positions(database) == [(6, 1), (12, 10), (20, 9), (35, 11), (52, 1)]


@pytest.mark.parametrize(("layout", "next_order"), [("current", 3.5), ("october", 3)])
def test_fractional_saved_order_survives_missing_positions(tmp_path, schema_template, seed, layout, next_order):
    database = create_layout(
        tmp_path / "live" / "database.db", layout, current_schema=Path(schema_template), mixed_order=True,
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = 2.5 WHERE id = 12")
    _startup(database, seed)
    assert _positions(database) == [(6, 1), (12, 2.5), (20, 1), (35, next_order)]


def test_current_plan_increments_fractional_order_successively(tmp_path, schema_template, seed):
    database = create_layout(
        tmp_path / "live" / "database.db", "current", current_schema=Path(schema_template),
    )
    # At the binary64 precision boundary independent offsets would round to a tie.
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = 4503599627370495.5 WHERE id = 6")
    _startup(database, seed)
    assert _positions(database) == [
        (6, 4503599627370495.5), (12, 4503599627370496), (20, 4503599627370497), (35, 4503599627370498),
    ]


@pytest.mark.parametrize("value", [b"", b"\xff"])
def test_current_plan_tolerates_non_numeric_saved_order(tmp_path, schema_template, seed, value):
    database = create_layout(
        tmp_path / "live" / "database.db", "current", current_schema=Path(schema_template),
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = CAST(? AS TEXT) WHERE id = 6", (value,))
    _startup(database, seed)
    assert _rows(database, "SELECT CAST(exercise_order AS BLOB) FROM user_selection WHERE id = 6") == [(value,)]
    assert _rows(database, "SELECT exercise_order FROM user_selection WHERE id <> 6 ORDER BY id") == (
        [(None,), (None,), (None,)] if value else [(1,), (2,), (3,)]
    )


@pytest.mark.parametrize("failure", ["trigger", "fail-order"])
def test_current_plan_backfill_failure_rolls_back_without_blocking_startup(
    tmp_path, schema_template, seed, failure,
):
    database = create_layout(
        tmp_path / "live" / "database.db", "current", current_schema=Path(schema_template),
    )
    _startup(database, seed)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = NULL WHERE id IN (6, 20)")
        if failure == "trigger":
            connection.execute(
                "CREATE TRIGGER reject_second_position BEFORE UPDATE OF exercise_order ON user_selection "
                "WHEN OLD.id = 20 BEGIN SELECT RAISE(ABORT, 'position locked'); END"
            )
    before = _snapshot(database)
    result = _startup(database, seed, "start" if failure == "trigger" else failure)
    assert "Deferred exercise order backfill" in result.stdout + result.stderr
    assert _snapshot(database) == before

    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("DROP TRIGGER IF EXISTS reject_second_position")
    _startup(database, seed)
    assert _positions(database) == [(6, 5), (12, 2), (20, 6), (35, 4)]


@pytest.mark.parametrize("layout", ["current", "current-order"])
def test_competing_writer_defers_only_optional_order_updates(tmp_path, schema_template, seed, monkeypatch, layout):
    import utils.config
    import utils.database
    from utils.schema_registry import initialize_exercise_order

    database = create_layout(
        tmp_path / "live" / "database.db", layout, current_schema=Path(schema_template),
    )
    monkeypatch.setattr(utils.config, "DB_FILE", str(database))
    monkeypatch.setenv("FLASK_DEBUG", "1")
    connect = utils.database.get_db_connection

    def no_wait(path):
        connection = connect(path)
        connection.execute("PRAGMA busy_timeout = 0")
        return connection

    monkeypatch.setattr(utils.database, "get_db_connection", no_wait)
    before = _snapshot(database)
    with closing(sqlite3.connect(database)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        if layout == "current-order":
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                initialize_exercise_order()
        else:
            assert initialize_exercise_order() is False
    assert _snapshot(database) == before
    _startup(database, seed)
    assert _positions(database) == list(zip(PLAN_IDS, range(1, 5)))


def test_current_plan_fills_the_last_available_integer_position(tmp_path, schema_template, seed):
    database = create_layout(
        tmp_path / "live" / "database.db", "current", current_schema=Path(schema_template),
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = 9223372036854775806 WHERE id = 6")
    _startup(database, seed)
    assert _positions(database) == [
        (6, 9223372036854775806), (12, 9223372036854775807), (20, None), (35, None),
    ]


@pytest.mark.parametrize("values", [(None, "lats"), ("Unused", b"\xff")])
def test_unmappable_catalog_values_survive_csv_backfill(tmp_path, seed, values):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "INSERT INTO exercises (exercise_name, advanced_isolated_muscles) VALUES (?, CAST(? AS TEXT))",
            values,
        )
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    _assert_backup(database, before)
    assert _rows(database, "SELECT exercise_name FROM exercise_isolated_muscles WHERE muscle = 'lats'") == [
        ("Held Row",),
    ]
    assert not _rows(database, "SELECT 1 FROM exercise_isolated_muscles WHERE exercise_name = 'Unused'")
    after = _assert_complete(database)
    _startup(database, seed)
    assert _snapshot(database) == after


@pytest.mark.parametrize("value", [b"\x00", "\x00", b"lats", b"lats\x00,traps", "lats\x00,traps", b"\xff"])
def test_binary_muscle_data_is_preserved_without_inventing_mappings(tmp_path, seed, monkeypatch, value):
    import utils.config
    from utils.weekly_summary import calculate_isolated_muscles_stats

    database = create_layout(tmp_path / "live" / "database.db", "october")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "UPDATE exercises SET advanced_isolated_muscles = ? WHERE exercise_name = 'Held Row'", (value,)
        )
        # The historical summary joined with LIKE, which excludes BLOBs on some SQLite builds.
        counted_lats = connection.execute(
            "SELECT advanced_isolated_muscles LIKE '%lats%' FROM exercises WHERE exercise_name = 'Held Row'"
        ).fetchone()[0]
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    _assert_backup(database, before)
    labels = _rows(database, "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = 'Held Row'")
    assert labels == ([("lats",)] if counted_lats else [])
    monkeypatch.setattr(utils.config, "DB_FILE", str(database))
    totals = {row["isolated_muscle"]: row["total_sets"] for row in calculate_isolated_muscles_stats()}
    assert totals == ({"quadriceps": 5, "lats": 7} if counted_lats else {"quadriceps": 5})
    after = _assert_complete(database)
    _startup(database, seed)
    assert _snapshot(database) == after


def test_mapping_backfill_keeps_binary_exercise_keys(tmp_path, seed, monkeypatch):
    import utils.config
    from utils.weekly_summary import calculate_isolated_muscles_stats

    database = create_layout(tmp_path / "live" / "database.db", "october")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE exercises SET exercise_name = CAST(exercise_name AS BLOB)")
        connection.execute("UPDATE user_selection SET exercise = CAST(exercise AS BLOB)")
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    _assert_backup(database, before)
    monkeypatch.setattr(utils.config, "DB_FILE", str(database))
    assert {row["isolated_muscle"]: row["total_sets"] for row in calculate_isolated_muscles_stats()} == {
        "lats": 7, "traps": 7, "quadriceps": 5,
    }
    after = _assert_complete(database)
    _startup(database, seed)
    assert _snapshot(database) == after


@pytest.mark.parametrize("layout", ["october", "november-id", "november-name", "october-extra-mapping"])
def test_isolated_muscle_totals_use_csv_only_without_a_mapping_table(tmp_path, seed, monkeypatch, layout):
    import utils.config
    from utils.weekly_summary import calculate_isolated_muscles_stats

    database = create_layout(tmp_path / "live" / "database.db", layout)
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    _assert_backup(database, before)
    monkeypatch.setattr(utils.config, "DB_FILE", str(database))
    totals = {row["isolated_muscle"]: row["total_sets"] for row in calculate_isolated_muscles_stats()}
    if layout == "october-extra-mapping":
        assert totals == {"posterior-deltoid": 7, "biceps": 7, "pecs": 3}
    elif layout == "november-name":
        assert totals == {"posterior-deltoid": 7}
    else:
        assert totals == {"lats": 7, "traps": 7, "quadriceps": 5}


def test_missing_order_on_current_core_is_atomic_without_historical_provenance(
    tmp_path, seed, schema_template,
):
    database = create_layout(
        tmp_path / "live" / "database.db", "current-order", current_schema=Path(schema_template),
    )
    before = _snapshot(database)
    _startup(database, seed, "fail-order", succeeds=False)
    assert _snapshot(database) == before
    backup = _assert_backup(database, before)

    _startup(database, seed)

    assert _positions(database) == list(zip(PLAN_IDS, range(1, 5)))
    assert _backups(database) == [backup]
    # Plan repair backfills its log link but proves no catalog history.
    assert _rows(database, "SELECT workout_plan_id FROM workout_log WHERE id = 17") == [(6,)]
    after = _snapshot(database)
    for table in ("exercises", "exercise_isolated_muscles", "catalog_version"):
        assert after[1][table] == before[1][table]


@pytest.mark.parametrize(
    ("layout", "change", "reason"),
    [
        ("october", "UPDATE user_selection SET exercise = 'Missing' WHERE id = 6", "exercise"),
        ("november-id", "UPDATE workout_log SET workout_plan_id = 999 WHERE id = 9", "workout_log"),
        ("shipped-nov15", "UPDATE workout_log SET workout_plan_id = 999 WHERE id = 9", "workout_log"),
        ("shipped-nov11", "INSERT INTO exercises (exercise_name) VALUES ('held row')", "exercise"),
        ("shipped-oct30", "ALTER TABLE exercises ADD COLUMN unexpected TEXT", "exercises"),
        ("shipped-oct30", "CREATE VIEW volume_view AS SELECT * FROM muscle_volumes", "volume_view"),
        ("shipped-oct30", "CREATE TABLE refs (ref INTEGER REFERENCES muscle_volumes(id))", "refs"),
        ("november-id", "UPDATE workout_log SET routine = NULL WHERE id = 9", "routine"),
        ("november-id", "UPDATE workout_log SET last_progression_date = 20251111 WHERE id = 9",
         "last_progression_date"),
        ("november-id", "INSERT INTO exercises (exercise_name) VALUES ('held row')", "exercise"),
        ("october-extra-mapping", "UPDATE exercise_isolated_muscles SET exercise_name = 'Missing'",
         "exercise_isolated_muscles"),
        ("november-name", "ALTER TABLE user_selection ADD COLUMN unfamiliar TEXT DEFAULT 'stored'",
         "user_selection"),
        ("october", "ALTER TABLE user_selection ADD COLUMN execution_style TEXT DEFAULT '[standard]'",
         "user_selection"),
        ("october", 'ALTER TABLE user_selection ADD COLUMN superset_group TEXT DEFAULT "NULL"',
         "user_selection"),
        ("october", "ALTER TABLE user_selection ADD COLUMN execution_style TEXT DEFAULT \"'standard'\"",
         "user_selection"),
        ("october", "UPDATE user_selection SET exercise_order = 9223372036854775807 WHERE id = 6",
         "order"),
    ],
)
def test_unrepresentable_historical_sources_are_refused_unchanged(tmp_path, seed, layout, change, reason):
    database = create_layout(tmp_path / "live" / "database.db", layout, mixed_order=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(change)
    before = _snapshot(database)
    for _ in range(2):
        result = _startup(database, seed, succeeds=False)
        assert reason in result.stderr.lower()
        assert _snapshot(database) == before


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("logs", ["empty", "mixed"])
def test_unexpected_incoming_fk_is_refused_even_if_the_parent_has_no_rows(
    tmp_path, seed, schema_template, layout, logs,
):
    database = create_layout(
        tmp_path / "live" / "database.db", layout, logs=logs, current_schema=Path(schema_template),
    )
    parent = "exercise_isolated_muscles" if layout.endswith("extra-mapping") else "user_selection"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            f"CREATE TABLE unknown_dependent (ref INTEGER REFERENCES {parent}(id) ON DELETE CASCADE)"
        )
    before = _snapshot(database)
    result = _startup(database, seed, succeeds=False)
    assert "unknown_dependent" in result.stderr or parent in result.stderr
    assert _snapshot(database) == before


def test_populated_unaffected_table_requires_a_backup(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october", logs="empty")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE owner_notes (note TEXT)")
        connection.execute("INSERT INTO owner_notes VALUES ('keep this')")
    before = _snapshot(database)

    _startup(database, seed)

    _assert_backup(database, before)
    assert _rows(database, "SELECT * FROM owner_notes") == [("keep this",)]


def test_failed_backup_verification_prevents_historical_writes(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    before = _snapshot(database)

    result = _startup(database, seed, "fail-verification", succeeds=False)

    assert "could not be backed up" in result.stderr
    assert _snapshot(database) == before
    assert not _backups(database)


def test_index_only_staleness_prevents_reusing_a_verified_copy(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE owner_notes (note TEXT)")
        connection.execute("INSERT INTO owner_notes VALUES ('remember this')")
    _startup(database, seed, "fail-registry", succeeds=False)
    old = _assert_backup(database, _snapshot(database))
    old = old.rename(old.with_name("pre_upgrade_20250101_000000.db"))
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE INDEX owner_note_lookup ON owner_notes(note)")
    required = _snapshot(database)
    _startup(database, seed)
    assert any(_snapshot(path, backup=True) == required for path in _backups(database))
    assert "owner_note_lookup" not in {record[1] for record in _snapshot(old, backup=True)[0]}
    assert "owner_note_lookup" in {record[1] for record in _snapshot(database)[0]}


def test_sequence_only_drift_cannot_use_a_stale_verified_copy(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october", journal="WAL")
    before = _snapshot(database)
    command, env = _runtime_command(database, seed, "drift-sequence")
    result = subprocess.run(command, cwd=ROOT, env=env, timeout=30, capture_output=True, text=True)
    checkpoint = (database.parent / "sql-checkpoint").read_text(encoding="utf-8")
    live_sequence = _rows(database, "SELECT seq FROM sqlite_sequence WHERE name = 'user_selection'")
    if checkpoint == "writer excluded":
        assert result.returncode == 0, result.stderr
        _assert_complete(database)
        assert live_sequence == [(120,)]
        _assert_backup(database, before)
    else:
        assert checkpoint == "writer committed"
        assert live_sequence == [(203,)]
        if result.returncode:
            schema, tables = _snapshot(database)
            assert schema == before[0]
            assert {name: table for name, table in tables.items() if name != "sqlite_sequence"} == {
                name: table for name, table in before[1].items() if name != "sqlite_sequence"
            }
        else:
            _assert_complete(database)
            assert any(
                _rows(path, "SELECT seq FROM sqlite_sequence WHERE name = 'user_selection'") == [(203,)]
                for path in _backups(database)
            )


def _kill_at_sql(database, seed, boundary):
    command, env = _runtime_command(database, seed, f"kill-{boundary}")
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    checkpoint = database.parent / "sql-checkpoint"
    expected = signal.SIGTERM if os.name == "nt" else -signal.SIGKILL
    assert result.returncode == expected, result.stderr
    assert checkpoint.read_text(encoding="utf-8")


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
@pytest.mark.parametrize(("logs", "boundary"), [("mixed", "before"), ("empty", "after"),
                                               ("empty", "before"), ("mixed", "after")])
def test_process_kill_leaves_only_the_original_or_complete_upgrade(
    tmp_path, seed, schema_template, layout, journal, logs, boundary,
):
    database = create_layout(
        tmp_path / "live" / "database.db", layout, logs=logs, journal=journal,
        current_schema=Path(schema_template),
    )
    before = _snapshot(database)
    _kill_at_sql(database, seed, boundary)

    if logs == "mixed" or layout == "shipped-oct30":
        _assert_backup(database, before)
    else:
        assert not _backups(database)
    backups = _backups(database)
    assert _rows(database, "PRAGMA journal_mode") == [(journal.lower(),)]
    killed = _snapshot(database)
    if boundary == "before":
        assert killed == before
    else:
        _assert_complete(database)
        _assert_preserved(database, before)
        assert _positions(database) == (
            [] if logs == "empty" else list(zip(PLAN_IDS, range(1, 5)))
        )

    _startup(database, seed)

    restarted = _assert_complete(database)
    assert _backups(database) == backups
    if boundary == "after":
        assert restarted == killed
    else:
        _assert_preserved(database, before)
        assert _positions(database) == (
            [] if logs == "empty" else list(zip(PLAN_IDS, range(1, 5)))
        )


@pytest.mark.parametrize("layout", [*SHIPPED_LAYOUTS, "november-id"])
def test_late_registry_failure_rolls_back_the_upgrade(tmp_path, seed, layout):
    database = create_layout(tmp_path / "live" / "database.db", layout)
    before = _snapshot(database)
    result = _startup(database, seed, "fail-registry", succeeds=False)
    assert "injected late registry failure" in result.stderr
    assert _snapshot(database) == before
    backup = _assert_backup(database, before)
    _startup(database, seed)
    _assert_complete(database)
    _assert_preserved(database, before)
    assert _backups(database) == [backup]


@pytest.mark.parametrize("layout", [*SHIPPED_LAYOUTS, "october-extra-mapping"])
def test_catalog_inserts_mappings_and_version_commit_together(tmp_path, seed, layout, monkeypatch):
    from utils.catalog_upgrade import _read_seed_catalog

    prior = _read_seed_catalog(seed)[2]
    database = create_layout(tmp_path / "live" / "database.db", layout)
    before = _snapshot(database)
    _startup(database, seed, "fail-catalog", succeeds=False)
    assert (database.parent / "sql-checkpoint").is_file()
    assert _snapshot(database) == before
    backup = _assert_backup(database, before)
    _startup(database, seed)
    _assert_complete(database)
    _assert_preserved(database, before)
    assert _backups(database) == [backup]

    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("INSERT INTO exercises (exercise_name) VALUES ('Future exercise')")
        connection.execute("INSERT INTO exercise_isolated_muscles VALUES ('Future exercise', 'new mapping')")
        connection.execute("UPDATE exercises SET youtube_video_id = 'later video' WHERE exercise_name = 'Held Row'")
    monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{prior},{_read_seed_catalog(seed)[2]}")
    after = _snapshot(database)
    old_metadata = _rows(database, "SELECT * FROM exercises WHERE exercise_name = 'Held Row'")
    # Catalog refresh may defer a failed seed, but partial inserts must
    # never leak into the database.
    (database.parent / "sql-checkpoint").unlink()
    result = _startup(database, seed, "fail-catalog")
    assert (database.parent / "sql-checkpoint").is_file(), result.stderr
    assert _snapshot(database) == after
    _startup(database, seed)
    assert _rows(database, "SELECT * FROM exercises WHERE exercise_name = 'Held Row'") == old_metadata
    assert _rows(database, "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = 'Future exercise'") == [
        ("new mapping",)
    ]
    assert _snapshot(database)[1]["catalog_version"] != after[1]["catalog_version"]
    assert _backups(database) == [backup]


def test_upgrade_reads_the_seed_in_a_zip_folder_with_uri_characters(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    before = _snapshot(database)
    folder = tmp_path / "Toolbox #953 %20"
    folder.mkdir()
    shipped = seed.rename(folder / seed.name)
    _startup(database, shipped)
    _assert_complete(database)
    _assert_preserved(database, before)
    _assert_backup(database, before)
    assert set(tmp_path.iterdir()) == {folder, database.parent}


def test_unreadable_later_seed_does_not_block_a_converted_database(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    _startup(database, seed)
    after = _snapshot(database)
    seed.write_bytes(b"unreadable catalog")
    _startup(database, seed)
    assert _snapshot(database) == after


def test_catalog_ids_keep_their_identity_after_application_upsert(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "november-id")
    before = _snapshot(database)
    _startup(database, seed)
    _assert_preserved(database, before)
    assert _rows(database, "SELECT id FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,)) == [(91,)]

    _startup(database, seed, "save-exercise")

    assert _rows(database, "SELECT id FROM exercises WHERE exercise_name = 'Held Row'") == [(15,)]
    assert _rows(database, "SELECT id FROM exercises WHERE exercise_name = 'Local addition'")[0][0] > 91
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("DELETE FROM exercises WHERE exercise_name = '  Stored Press  '")
        assert connection.execute("SELECT id FROM user_selection ORDER BY id").fetchall() == [(6,), (12,), (35,)]
        assert connection.execute("SELECT id FROM workout_log ORDER BY id").fetchall() == [(17,), (31,)]


def test_mapping_ids_pairs_uniqueness_and_cascade(tmp_path, seed):
    database = create_layout(tmp_path / "live" / "database.db", "october-extra-mapping")
    _startup(database, seed)
    mappings = _rows(
        database, "SELECT id, exercise_name, muscle FROM exercise_isolated_muscles ORDER BY id"
    )
    assert mappings[:3] == [
        (7, "Held Row", "rear delts"),
        (18, "Held Row", "biceps"),
        (33, "  Stored Press  ", "pecs"),
    ]
    assert [row[0] for row in mappings[3:]] == [81, 82]
    assert {row[1:] for row in mappings[3:]} == {(NEW_EXERCISE, muscle) for muscle in NEW_MUSCLES}
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(
                "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES ('Held Row', 'biceps')"
            )
        connection.execute("DELETE FROM exercises WHERE exercise_name = 'Held Row'")
        assert connection.execute(
            "SELECT id FROM exercise_isolated_muscles ORDER BY id"
        ).fetchall() == [(33,), (81,), (82,)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize(
    "layout, analyze",
    [("current-extra-mapping", False), ("october", True)],
    ids=["converted", "converted-analyzed"],
)
def test_erase_preserves_catalog_and_returns_plan_initialization_to_ordinary_mode(
    tmp_path, seed, schema_template, layout, analyze,
):
    database = create_layout(
        tmp_path / "live" / "database.db", layout, current_schema=Path(schema_template),
    )
    _startup(database, seed)
    # Conversion protects the historical log even though plan 6 matches it.
    assert _rows(database, "SELECT workout_plan_id FROM workout_log WHERE id = 17") == [(None,)]
    if analyze:
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("ANALYZE")
        stats = set(_rows(database, "SELECT tbl, idx FROM sqlite_stat1"))
        assert ("user_selection", "ix_953_plan_order_v1") in stats
        assert ("exercises", "ix_953_catalog_name_v1") in stats
    converted = _snapshot(database)
    _startup(database, seed, "erase")
    erased = _snapshot(database)
    _assert_erase_changes(converted, erased)
    assert _rows(database, "SELECT name FROM sqlite_schema WHERE name GLOB 'ix_953_*'") == [
        ("ix_953_catalog_name_v1",)
    ]

    # After Erase the historical rows are gone. Only a new matching pair can link.
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "INSERT INTO user_selection "
            "(id, routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight, exercise_order) "
            "VALUES (30, 'After erase', 'Held Row', 3, 6, 8, 2, 8, 50, 1)"
        )
        connection.execute(
            "INSERT INTO workout_log (routine, exercise, planned_sets, planned_min_reps, planned_max_reps, "
            "planned_rir, planned_rpe, planned_weight) VALUES ('After erase', 'Held Row', 3, 6, 8, 2, 8, 50)"
        )
    _startup(database, seed)
    assert _rows(database, "SELECT workout_plan_id FROM workout_log") == [(30,)]
    restarted = _snapshot(database)
    for table in ("exercises", "exercise_isolated_muscles", "catalog_version"):
        assert restarted[1][table] == erased[1][table]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_erase_after_startup_clears_each_historical_layout_and_nothing_else(
    tmp_path, seed, schema_template, layout,
):
    """Exercise the full startup, erase and restart sequence on each historical layout."""
    database = create_layout(
        tmp_path / "live" / "database.db", layout, current_schema=Path(schema_template),
    )
    _startup(database, seed)
    before = _snapshot(database)

    _startup(database, seed, "erase")

    _assert_erase_changes(before, _snapshot(database))
    assert not _rows(database, "PRAGMA foreign_key_check")

    _startup(database, seed)
    _assert_complete(database)


def _assert_erase_changes(before, after):
    from utils.schema_registry import OWNED_TABLES_DROP_ORDER

    converted_schema, converted = before
    schema, tables = after
    # Every object stays, the triggers of the shipped layouts among them. Only the
    # record that the plan rows came from the conversion goes with those rows.
    assert schema == [row for row in converted_schema if row[1] != "ix_953_plan_order_v1"]
    assert tables.keys() == converted.keys()
    owned = {table.encode() for table in OWNED_TABLES_DROP_ORDER}
    for table, (columns, rows) in tables.items():
        if table in OWNED_TABLES_DROP_ORDER:
            assert not rows, table
        elif table == "sqlite_sequence":
            assert not [row for row in rows if row[0] in owned]
            assert rows == Counter(row for row in converted[table][1].elements() if row[0] not in owned)
        elif table == "reset_generation":
            assert columns == converted[table][0]
            assert sum(rows.values()) == 1 and rows != converted[table][1]
        elif table in ("sqlite_stat1", "sqlite_stat4"):
            # DROP INDEX removes only the discarded index's planner statistics.
            assert rows == Counter(
                row for row in converted[table][1].elements()
                if row[:2] != (b"user_selection", b"ix_953_plan_order_v1")
            ), table
        else:
            assert (columns, rows) == converted[table], table


@pytest.mark.parametrize("invalid_form", ["wrong-table", "wrong-collation", "wrong-predicate"])
def test_ambiguous_historical_catalog_marker_refuses_without_mutation(tmp_path, seed, invalid_form):
    database = create_layout(tmp_path / "live" / "database.db", "october")
    original = _snapshot(database)
    _startup(database, seed)
    after = _snapshot(database)
    marker, = [
        name for kind, name, table, sql in after[0]
        if kind == "index" and table == "exercises" and "953" in name
        and (kind, name, table, sql) not in original[0]
    ]
    definitions = {
        "wrong-table": "ON workout_log(exercise)",
        "wrong-collation": "ON exercises(exercise_name COLLATE RTRIM)",
        "wrong-predicate": "ON exercises(exercise_name COLLATE NOCASE) WHERE 0",
    }
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(f'DROP INDEX "{marker}"')
        connection.execute(f'CREATE INDEX "{marker}" {definitions[invalid_form]}')
    before = _snapshot(database)
    _startup(database, seed, succeeds=False)
    assert _snapshot(database) == before


@pytest.mark.parametrize("layout", [*SHIPPED_LAYOUTS, "october"])
@pytest.mark.parametrize("superset", [False, True], ids=["first-v1", "superset-v1"])
def test_legacy_program_backup_retains_items_and_restores_through_the_api(tmp_path, seed, superset, layout):
    database = create_layout(tmp_path / "live" / "database.db", layout)
    with closing(sqlite3.connect(database)) as connection, connection:
        for statement in saved_program_schema(superset=superset):
            connection.execute(statement)
        connection.execute(
            "INSERT INTO program_backups (id, name, note, backup_type, schema_version, item_count, created_at) "
            "VALUES (73, 'Training archive', '', 'manual', 1, 3, '2026-02-05 15:21:07.010000')"
        )
        connection.executemany(
            "INSERT INTO program_backup_items (id, backup_id, routine, exercise, sets, min_rep_range, "
            "max_rep_range, rir, rpe, weight, exercise_order) VALUES (?, 73, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (42, "Archive A", "Held Row", 4, 6, 8, 2, None, 34.5, 12),
                (43, "Archive B", "Gapped Squat", 3, 4, 7, None, 8.0, 55.0, 2),
                (67, "Archive A", "Gapped Squat", 2, 8, 10, 1, 8.5, 45.25, None),
            ],
        )
        if superset:
            connection.execute("UPDATE program_backup_items SET superset_group = 'archive-pair' WHERE id IN (42, 67)")
    before = _snapshot(database)

    _startup(database, seed)

    _assert_preserved(database, before)
    _assert_backup(database, before)
    after = _snapshot(database)
    assert _rows(
        database, "SELECT DISTINCT execution_style, time_cap_seconds, emom_interval_seconds, emom_rounds "
        "FROM program_backup_items",
    ) == [(None, None, None, None)]
    _startup(database, seed)
    assert _snapshot(database) == after

    response = json.loads(_startup(database, seed, "restore").stdout.splitlines()[-1])

    assert response["status"] == "success"
    assert response["data"]["backup_id"] == 73
    assert response["data"]["restored_count"] == 3
    assert not response["data"]["skipped"]
    assert not response["data"]["invalid"]
    assert _rows(database, "SELECT id FROM workout_log") == []
    assert all(row[0] > 120 for row in _rows(database, "SELECT id FROM user_selection"))
    assert _rows(
        database,
        "SELECT routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight, "
        "exercise_order, superset_group, execution_style, time_cap_seconds, emom_interval_seconds, "
        "emom_rounds FROM user_selection ORDER BY routine, weight",
    ) == [
        ("Archive A", "Held Row", 4, 6, 8, 2, None, 34.5, 12,
         "archive-pair" if superset else None, "standard", None, None, None),
        ("Archive A", "Gapped Squat", 2, 8, 10, 1, 8.5, 45.25, None,
         "archive-pair" if superset else None, "standard", None, None, None),
        ("Archive B", "Gapped Squat", 3, 4, 7, None, 8.0, 55.0, 2, None, "standard", None, None, None),
    ]
    _startup(database, seed)
    assert _rows(database, "SELECT weight, exercise_order FROM user_selection ORDER BY weight") == [
        (34.5, 12), (45.25, 13), (55.0, 2),
    ]
    restored = _snapshot(database)
    _startup(database, seed)
    assert _snapshot(database) == restored
    for table in ("program_backups", "program_backup_items"):
        assert restored[1][table] == after[1][table]


def test_fully_initialized_unmarked_database_keeps_ordinary_maintenance_and_saved_ones(
    tmp_path, seed, schema_template,
):
    database = create_layout(
        tmp_path / "live" / "database.db", "current", current_schema=Path(schema_template),
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE user_selection SET exercise_order = 1")
    _, before = _snapshot(database)
    _startup(database, seed, "observe-restart")
    assert _positions(database) == [(row_id, 1) for row_id in PLAN_IDS]
    assert _rows(database, "SELECT workout_plan_id FROM workout_log WHERE id = 17") == [(6,)]
    _, after = _snapshot(database)
    for table in ("exercises", "exercise_isolated_muscles", "catalog_version"):
        assert after[table] == before[table]
    assert _rows(database, "SELECT exercise_name FROM exercises WHERE exercise_name = '  Stored Press  '")
    assert not _backups(database)


@pytest.mark.parametrize("action", ["publish-edited", "publish-current", "publish-newer"])
def test_publisher_records_exact_copy_without_overwriting_concurrent_startup(tmp_path, seed, action, monkeypatch):
    from utils.catalog_upgrade import _read_seed_catalog

    database = tmp_path / "fresh" / "database.db"
    successor = seed.with_name("successor.db")
    successor.write_bytes(seed.read_bytes())
    with closing(sqlite3.connect(successor)) as connection, connection:
        connection.execute("INSERT INTO exercises (exercise_name) VALUES ('Later exercise')")
    prior, newer = (_read_seed_catalog(path)[2] for path in (seed, successor))
    monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{prior},{newer}")
    result = _startup(database, seed, action)
    receipt = _rows(database, "SELECT * FROM catalog_version")
    if action != "publish-edited":
        assert [list(row) for row in receipt] == json.loads(result.stdout.splitlines()[-1])
    assert receipt[0][2] == (newer if action == "publish-newer" else prior)
    _startup(database, successor)
    assert _rows(database, "SELECT content_hash FROM catalog_version") == [(newer,)]
    assert _rows(database, "SELECT equipment FROM exercises WHERE exercise_name = 'Held Row'") == [("local",)]
    assert _rows(database, "SELECT 1 FROM exercises WHERE exercise_name = 'Later exercise'") == [(1,)]


def test_fresh_install_still_bootstraps_the_shipped_catalog(tmp_path, seed):
    database = tmp_path / "fresh" / "database.db"
    result = _startup(database, seed)
    assert json.loads(result.stdout.splitlines()[-1]) == {"seeded": True}
    assert _rows(database, "SELECT exercise_name FROM exercises ORDER BY exercise_name") == [
        ("Held Row",), (NEW_EXERCISE,),
    ]
    assert _rows(database, "SELECT muscle FROM exercise_isolated_muscles ORDER BY muscle") == [
        (muscle,) for muscle in NEW_MUSCLES
    ]
    assert _rows(database, "SELECT id FROM user_selection") == []
    assert not _backups(database)
    after = _snapshot(database)
    assert _rows(database, "SELECT version, content_hash FROM catalog_version WHERE id = 1")
    _startup(database, seed, "observe-reads")
    assert _snapshot(database) == after
    _startup(database, seed, "observe-restart")
    assert _snapshot(database) == after


def _change_catalog_tracking(connection, tracking):
    if tracking == "missing":
        connection.execute("DELETE FROM catalog_version")
    elif tracking in ("invalid", "unrecognized"):
        content_hash = "invalid" if tracking == "invalid" else "f" * 64
        connection.execute("UPDATE catalog_version SET content_hash = ?", (content_hash,))


@pytest.mark.parametrize("layout", ["fresh", "october"])
@pytest.mark.parametrize("tracking", ["missing", "unrecognized"])
def test_matching_catalog_recovers_bookkeeping_without_catalog_writes(tmp_path, seed, layout, tracking):
    database = tmp_path / "live" / "database.db"
    if layout == "october":
        create_layout(database, layout)
    _startup(database, seed)
    applied = _rows(database, "SELECT version, content_hash FROM catalog_version WHERE id = 1")
    assert len(applied) == 1
    with closing(sqlite3.connect(database)) as connection, connection:
        if layout == "october":
            # Conversion can preserve catalog-owned fields already present on a
            # historical row. Align those fields to test bookkeeping alone.
            connection.execute(
                "UPDATE exercises SET movement_pattern = 'shipped pattern', "
                "movement_subpattern = 'shipped subpattern', youtube_video_id = 'new video', "
                "media_path = '/media/row.png' WHERE exercise_name = 'Held Row'"
            )
        _change_catalog_tracking(connection, tracking)
    before_schema, before = _snapshot(database)
    _startup(database, seed, "observe-restart")
    after_schema, after = _snapshot(database)
    assert after_schema == before_schema
    assert {table: rows for table, rows in after.items() if table != "catalog_version"} == {
        table: rows for table, rows in before.items() if table != "catalog_version"
    }
    assert _rows(database, "SELECT version, content_hash FROM catalog_version WHERE id = 1") == applied


@pytest.mark.parametrize("layout", ["fresh", "october"])
@pytest.mark.parametrize("tracking", ["missing", "invalid", "unrecognized", "valid"])
def test_same_seed_preserves_edited_catalog_and_tracking(tmp_path, seed, layout, tracking):
    database = tmp_path / "live" / "database.db"
    if layout == "october":
        create_layout(database, layout)
    _startup(database, seed)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute("DELETE FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,)).rowcount == 1
        assert not connection.execute(
            "SELECT * FROM exercise_isolated_muscles WHERE exercise_name = ?", (NEW_EXERCISE,)
        ).fetchall()
        connection.execute(
            "UPDATE exercises SET primary_muscle_group = '  cHeSt  ', equipment = ' dumbbell ', "
            "youtube_video_id = 'local video' WHERE exercise_name = 'Held Row'"
        )
        connection.execute("DELETE FROM exercise_isolated_muscles WHERE exercise_name = 'Held Row'")
        connection.execute(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES ('Held Row', '  Lats  ')"
        )
        _change_catalog_tracking(connection, tracking)
    before = _snapshot(database)
    log = database.parent / "runtime" / "logs" / "app.log"
    old_size = log.stat().st_size

    _startup(database, seed, "observe-restart")

    assert _snapshot(database) == before
    warnings = [
        line for line in log.read_bytes()[old_size:].decode("utf-8").splitlines()
        if "[WARNING]" in line and "Catalog refresh deferred:" in line
    ]
    if tracking == "valid":
        assert warnings == []
    else:
        assert len(warnings) == 1, warnings
        assert f"Catalog refresh deferred: {tracking} catalog_version" in warnings[0]


def test_normal_successor_retry_and_replaced_receipt_are_indistinguishable(tmp_path, seed, monkeypatch):
    from utils.catalog_upgrade import _read_seed_catalog

    genuine = tmp_path / "older" / "database.db"
    replaced = tmp_path / "edited" / "database.db"
    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("DELETE FROM exercise_isolated_muscles")
        connection.execute("DELETE FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,))
        connection.execute("UPDATE exercises SET youtube_video_id='old video'")
    prior = _read_seed_catalog(seed)[2]
    _startup(genuine, seed)
    receipt = _rows(genuine, "SELECT * FROM catalog_version")[0]
    assert receipt[2] == prior

    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("UPDATE exercises SET youtube_video_id='corrected'")
        connection.execute("INSERT INTO exercises (exercise_name) VALUES (?)", (NEW_EXERCISE,))
        connection.executemany("INSERT INTO exercise_isolated_muscles VALUES (?, ?)",
                               [(NEW_EXERCISE, muscle) for muscle in NEW_MUSCLES])
    successor = _read_seed_catalog(seed)[2]
    monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{prior},{successor}")
    _startup(replaced, seed)
    [(generation,)] = _rows(genuine, "SELECT generation FROM reset_generation")
    assert _rows(replaced, "SELECT generation FROM reset_generation") != [(generation,)]
    with closing(sqlite3.connect(replaced)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        # Match both independent installation identities for the exact snapshot comparison below.
        connection.execute("UPDATE reset_generation SET generation = ?", (generation,))
        connection.execute("DELETE FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,))
        connection.execute("UPDATE exercises SET youtube_video_id='old video'")
        connection.execute("INSERT OR REPLACE INTO catalog_version VALUES (?, ?, ?, ?)", receipt)

    for database in (genuine, replaced):
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("UPDATE exercises SET equipment='  Local  '")
            connection.execute("INSERT INTO exercise_isolated_muscles VALUES ('Held Row', 'local')")
    before = _snapshot(genuine)
    assert _snapshot(replaced) == before
    _startup(genuine, seed, "fail-catalog")
    assert (genuine.parent / "sql-checkpoint").exists()
    assert _snapshot(genuine) == before

    for database in (genuine, replaced):
        _startup(database, seed)
        assert _rows(database, "SELECT content_hash FROM catalog_version") == [(successor,)]
        assert _rows(database, "SELECT equipment, youtube_video_id FROM exercises WHERE exercise_name='Held Row'") == [
            ("  Local  ", "corrected")
        ]
        assert _rows(database, "SELECT * FROM exercise_isolated_muscles ORDER BY exercise_name, muscle") == [
            ("Held Row", "local"), *((NEW_EXERCISE, muscle) for muscle in NEW_MUSCLES)
        ]
        after = _snapshot(database)
        _startup(database, seed, "observe-restart")
        assert _snapshot(database) == after
    for table in ("exercises", "exercise_isolated_muscles"):
        assert _snapshot(genuine)[1][table] == _snapshot(replaced)[1][table]


@pytest.mark.parametrize("layout", ["fresh", "october", "missing-order"])
def test_older_package_cannot_reauthorize_a_deleted_exercise(tmp_path, seed, layout, monkeypatch):
    from utils.catalog_upgrade import _read_seed_catalog

    database = tmp_path / "live" / "database.db"
    if layout == "october":
        create_layout(database, layout)
    _startup(database, seed)
    newer = tmp_path / "newer.db"
    newer.write_bytes(seed.read_bytes())
    with closing(sqlite3.connect(newer)) as connection, connection:
        connection.execute("INSERT INTO exercises (exercise_name) VALUES ('Added later')")
        connection.execute("INSERT INTO exercise_isolated_muscles VALUES ('Added later', 'lats')")
    prior, successor = (_read_seed_catalog(path)[2] for path in (seed, newer))
    monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{prior},{successor}")
    _startup(database, newer)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute("DELETE FROM exercises WHERE exercise_name='Added later'").rowcount == 1
    before = _snapshot(database)
    if layout == "missing-order":
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("ALTER TABLE user_selection DROP COLUMN exercise_order")
    for package in (seed, newer):
        _startup(database, package, "observe-restart")
        after = _snapshot(database)
        for table in ("exercises", "exercise_isolated_muscles", "catalog_version"):
            assert after[1][table] == before[1][table]
        assert _rows(database, "SELECT content_hash FROM catalog_version") == [(successor,)]


@pytest.mark.parametrize("layout", ["fresh", "october"])
def test_malformed_successor_defers_once_without_touching_installed_catalog(tmp_path, seed, layout):
    database = tmp_path / "live" / "database.db"
    if layout == "october":
        create_layout(database, layout)
    _startup(database, seed)
    before = _snapshot(database)
    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("ALTER TABLE exercises DROP COLUMN movement_pattern")
    log = database.parent / "runtime" / "logs" / "app.log"
    start = log.stat().st_size
    _startup(database, seed, "observe-restart")
    assert _snapshot(database) == before
    warnings = [line for line in log.read_bytes()[start:].decode("utf-8").splitlines()
                if "[WARNING]" in line and "Catalog refresh deferred:" in line]
    assert len(warnings) == 1
    assert "movement_pattern" in warnings[0]


@pytest.mark.parametrize("layout", ["fresh", "october"])
@pytest.mark.parametrize("tracking", ["missing", "invalid", "valid"])
def test_schema_repair_preserves_catalog_deletions(tmp_path, seed, layout, tracking):
    database = tmp_path / "live" / "database.db"
    if layout == "october":
        create_layout(database, layout)
    _startup(database, seed)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute("DELETE FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,)).rowcount == 1
        _change_catalog_tracking(connection, tracking)
        if layout == "fresh":
            connection.execute("ALTER TABLE user_selection DROP COLUMN exercise_order")
        else:
            connection.execute("ALTER TABLE exercises DROP COLUMN movement_pattern")
    before = _snapshot(database)[1]
    _startup(database, seed)
    after = _snapshot(database)[1]
    for table in ("exercise_isolated_muscles", "catalog_version"):
        assert after[table] == before[table]
    assert not _rows(database, "SELECT 1 FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,))
    assert _rows(database, "SELECT COUNT(exercise_order) FROM user_selection")
    assert _rows(database, "SELECT COUNT(movement_pattern) FROM exercises")


@pytest.mark.parametrize("layout", ["empty", "ordinary", "protected", "conversion"])
def test_missing_seed_reports_one_deferred_refresh(tmp_path, seed, layout):
    database = tmp_path / "live" / "database.db"
    if layout in ("protected", "conversion"):
        create_layout(database, "october")
    log = database.parent / "runtime" / "logs" / "app.log"
    before = None
    if layout in ("ordinary", "protected"):
        _startup(database, seed)
        before = _snapshot(database)
    offset = log.stat().st_size if log.exists() else 0
    _startup(database, tmp_path / "absent.db", "observe-restart" if before else "start")
    warnings = [line for line in log.read_bytes()[offset:].decode("utf-8").splitlines()
                if "[WARNING]" in line and "catalog" in line.lower()]
    assert len(warnings) == 1, warnings
    assert "Catalog refresh deferred: missing seed" in warnings[0]
    if before:
        assert _snapshot(database) == before
    elif layout == "conversion":
        assert _rows(database, "SELECT name FROM sqlite_schema WHERE name GLOB 'ix_966_pending_*'")


@pytest.mark.parametrize("package", ["current", "absent", "unreadable", "older"])
def test_protected_metadata_repair_survives_until_verified_successor(tmp_path, seed, monkeypatch, package):
    from utils.catalog_upgrade import CATALOG_OWNED_COLUMNS, _read_seed_catalog

    database = create_layout(tmp_path / "live" / "database.db", "october")
    _startup(database, seed)
    prior = _read_seed_catalog(seed)[2]
    with closing(sqlite3.connect(database)) as connection, connection:
        for column in CATALOG_OWNED_COLUMNS:
            connection.execute(f"ALTER TABLE exercises DROP COLUMN {column}")
    candidate = tmp_path / "package.db"
    if package == "current":
        candidate = seed
    elif package == "unreadable":
        candidate.write_bytes(b"broken")
    elif package == "older":
        candidate.write_bytes(seed.read_bytes())
        with closing(sqlite3.connect(candidate)) as connection, connection:
            connection.execute("UPDATE exercises SET media_path = NULL")
        monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{_read_seed_catalog(candidate)[2]},{prior}")

    _startup(database, candidate)
    assert _rows(database, "SELECT content_hash FROM catalog_version") == [(prior,)]
    fields = ", ".join(CATALOG_OWNED_COLUMNS)
    query = f"SELECT {fields} FROM exercises WHERE exercise_name = 'Held Row'"
    assert _rows(database, query) == [(None,) * len(CATALOG_OWNED_COLUMNS)]
    repaired = _snapshot(database)
    _startup(database, seed, "observe-restart")
    assert _snapshot(database) == repaired

    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("UPDATE exercises SET media_path = '/new.jpg' WHERE exercise_name = 'Held Row'")
    successor = _read_seed_catalog(seed)[2]
    monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{prior},{successor}")
    _startup(database, seed)
    assert _rows(database, query) == _rows(seed, query)
    assert _rows(database, "SELECT content_hash FROM catalog_version") == [(successor,)]
    assert not _rows(database, "SELECT name FROM sqlite_schema WHERE name GLOB 'ix_966_pending_*'")
    after = _snapshot(database)
    _startup(database, seed, "observe-restart")
    assert _snapshot(database) == after


@pytest.mark.parametrize("failure", ["duplicate association", "duplicate name", "fail-catalog"])
def test_optional_refresh_failure_does_not_block_protected_schema_repair(tmp_path, seed, monkeypatch, failure):
    from utils.catalog_upgrade import _read_seed_catalog

    database = create_layout(tmp_path / "live" / "database.db", "october")
    _startup(database, seed)
    prior = _read_seed_catalog(seed)[2]
    previous = tmp_path / "previous.db"
    previous.write_bytes(seed.read_bytes())
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("ALTER TABLE exercises DROP COLUMN movement_pattern")
        connection.execute("UPDATE exercises SET youtube_video_id = 'kept' WHERE exercise_name = 'Held Row'")
    with closing(sqlite3.connect(seed)) as connection, connection:
        connection.execute("INSERT INTO exercises (exercise_name) VALUES ('Future exercise')")
        connection.execute("INSERT INTO exercise_isolated_muscles VALUES ('Future exercise', 'lats')")
        if failure == "duplicate association":
            connection.executescript("""
                ALTER TABLE exercise_isolated_muscles RENAME TO old_pairs;
                CREATE TABLE exercise_isolated_muscles AS SELECT * FROM old_pairs;
                INSERT INTO exercise_isolated_muscles VALUES ('Future exercise', 'lats');
            """)
        elif failure == "duplicate name":
            connection.executescript("""
                ALTER TABLE exercises RENAME TO old_exercises;
                CREATE TABLE exercises AS SELECT * FROM old_exercises;
                INSERT INTO exercises (exercise_name) VALUES ('FUTURE EXERCISE');
            """)
    successor = _read_seed_catalog(seed)[2] if failure == "fail-catalog" else None
    if successor:
        monkeypatch.setenv("TEST_SHIPPED_HASHES", f"{prior},{successor}")
    log = database.parent / "runtime" / "logs" / "app.log"
    start = log.stat().st_size
    _startup(database, seed, "fail-catalog" if failure == "fail-catalog" else "start")
    warnings = [line for line in log.read_bytes()[start:].decode("utf-8").splitlines()
                if "[WARNING]" in line and "Catalog refresh deferred:" in line]
    assert len(warnings) == 1
    assert ("protected upgrade failed" if failure == "fail-catalog" else failure) in warnings[0]
    assert _rows(database, "SELECT COUNT(movement_pattern) FROM exercises") == [(0,)]
    assert _rows(database, "SELECT content_hash FROM catalog_version") == [(prior,)]
    assert not _rows(database, "SELECT 1 FROM exercises WHERE exercise_name = 'Future exercise'")
    if successor:
        pending = _snapshot(database)
        _startup(database, previous, "observe-restart")
        assert _snapshot(database) == pending
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("UPDATE exercises SET movement_pattern = 'local' WHERE exercise_name = 'Held Row'")
        _startup(database, seed)
        assert _rows(database, "SELECT movement_pattern FROM exercises WHERE exercise_name = ?", (NEW_EXERCISE,)) == [
            ("shipped pattern",)
        ]
        assert _rows(database, "SELECT movement_pattern, youtube_video_id FROM exercises WHERE exercise_name = 'Held Row'") == [
            ("local", "kept")
        ]
        assert _rows(database, "SELECT content_hash FROM catalog_version") == [(successor,)]
        assert _rows(database, "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = 'Future exercise'") == [
            ("lats",)
        ]
        assert not _rows(database, "SELECT name FROM sqlite_schema WHERE name GLOB 'ix_966_pending_*'")
        after = _snapshot(database)
        _startup(database, seed, "observe-restart")
        assert _snapshot(database) == after
