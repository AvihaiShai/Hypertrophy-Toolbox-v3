"""Erase All Data clears rows in one transaction and tells the truth about the file (#1026, #1047).

Erase runs only its own fixed statements. Startup alone builds and repairs the
schema. Every state check reads a fresh connection and compares stored content
and schema, not row counts.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from uuid import UUID
from typing import Any

import pytest

import utils.auto_backup as auto_backup
import utils.config
import utils.erase as erase
from tests.generation_client import pinned_client
from tests.app_factory_support import ROOT, probe_env, run_python
from tests.test_erase_data_atomicity import ERASE_BODY, ERASE_MESSAGE, SEED_STATEMENTS
from utils.database import DatabaseHandler
from utils.db_initializer import CATALOG_MARKER, PLAN_MARKER, marker_sql
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import row_digest, schema_fingerprint

KEPT = (500, "ERASE_ROLLED_BACK", "The erase failed. Your data was kept.")
UNCONFIRMED = (500, "INTERNAL_ERROR", "The app could not confirm whether your data was erased.")
NO_DATABASE = (409, "NO_DATABASE", "There is no database to erase. Restart the app and check the catalog.")
INCOMPLETE = (
    409, "DATABASE_INCOMPLETE",
    "The database is missing tables, so nothing was erased. Restarting may restore missing tables.",
)
ERASE_ORDER = ("workout_log", *(table for table in OWNED_TABLES_DROP_ORDER if table != "workout_log"))
OWNED_LIST = ", ".join(f"'{table}'" for table in ERASE_ORDER)
# Written out here, so that a change to the statements in utils/erase.py has to be made twice.
ERASE_WRITES = (
    *(f"DELETE FROM main.{table}" for table in ERASE_ORDER),
    f"DELETE FROM main.sqlite_sequence WHERE name COLLATE NOCASE IN ({OWNED_LIST})",
)
ROTATE = "UPDATE main.reset_generation SET generation = ? WHERE id = 1 AND generation = ?"
DROP_PLAN_MARKER = "DROP INDEX main.ix_953_plan_order_v1"
KILLED = 9
PAGES = ("/", "/workout_plan", "/workout_log", "/user_profile", "/backup")

# Things an erase must leave exactly as they were: another table with its own ID
# counter, an index, a view and the record of the applied catalog.
UNRELATED = (
    "CREATE TABLE unrelated_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT)",
    "INSERT INTO unrelated_notes (body) VALUES ('kept one'), ('kept two')",
    "CREATE INDEX unrelated_notes_body ON unrelated_notes(body)",
    "CREATE VIEW unrelated_view AS SELECT body FROM unrelated_notes",
    "CREATE TABLE schema (note TEXT)",
    "INSERT INTO schema VALUES ('keep')",
    "CREATE TABLE unrelated_keyed (code TEXT PRIMARY KEY) WITHOUT ROWID",
    "INSERT INTO unrelated_keyed VALUES ('keep')",
    "INSERT INTO catalog_version (id, version, content_hash, applied_at) VALUES (1, 7, 'kept', '2026-12-01')",
)

_KILL_BEFORE_THE_COMMIT = """
import os, sys
from tests.generation_client import pinned_client
from app import create_app
from utils.database import DatabaseHandler
import utils.erase

original = DatabaseHandler.execute_query
connect = DatabaseHandler.__init__

def small_cache(self, *args, **kwargs):
    connect(self, *args, **kwargs)
    if kwargs.get("migration") and sys.argv[2] == "spill":
        # A cache this small makes SQLite write the changed pages before the commit.
        self.connection.execute("PRAGMA cache_size = 1")

def execute_query(self, query, *args, **kwargs):
    if query == utils.erase._RESET_COUNTERS:
        os._exit(int(sys.argv[1]))  # Every table is already cleared.
    return original(self, query, *args, **kwargs)

DatabaseHandler.__init__ = small_cache
DatabaseHandler.execute_query = execute_query
pinned_client(create_app()).post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
"""

_RESTART = """
from app import create_app
from utils.runtime_init import init_runtime

init_runtime()
client = create_app().test_client()
for page in %r:
    print(page, client.get(page).status_code)
""" % (PAGES,)


def _fingerprint(database: str | Path) -> dict[str, str]:
    with closing(sqlite3.connect(database)) as connection:
        return schema_fingerprint(connection)


def _rows(database: str | Path, query: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(database)) as connection:
        return connection.execute(query).fetchall()


def _run(database: str | Path, *statements: str, foreign_keys: bool = True) -> None:
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(f"PRAGMA foreign_keys = {'ON' if foreign_keys else 'OFF'}")
        for statement in statements:
            connection.execute(statement)
        connection.commit()


def _owned_row_counts(database: str | Path) -> dict[str, int]:
    """Raises when a table is missing."""
    return {
        table: _rows(database, f"SELECT COUNT(*) FROM {table}")[0][0]
        for table in OWNED_TABLES_DROP_ORDER
    }


def _seed(database: str | Path) -> dict[str, str]:
    """Put a row in every owned table and return the state an unsuccessful erase must keep."""
    with closing(sqlite3.connect(database)) as connection:
        for statement, params in SEED_STATEMENTS:
            connection.execute(statement, params)
        connection.commit()
    assert set(_owned_row_counts(database).values()) == {1}
    return _fingerprint(database)


def _erase(client) -> tuple[int, dict[str, Any]]:
    response = client.post("/erase-data", json=ERASE_BODY)
    return response.status_code, response.get_json()


def _assert_reply(reply: tuple[int, dict[str, Any]], expected: tuple[int, str, str]) -> None:
    status, body = reply
    assert (status, body["ok"], body["error"]["code"]) == (expected[0], False, expected[1]), body
    assert body["message"] == body["error"]["message"] == expected[2]


def _after_plan_removal(database: str | Path) -> dict[str, str]:
    """After startup, Erase also retires the converted plan's protection index."""
    with closing(sqlite3.connect(database)) as connection:
        expected = schema_fingerprint(connection)
        expected["schema"] = row_digest(
            connection, "SELECT type, name, tbl_name, sql FROM sqlite_schema WHERE name != 'ix_953_plan_order_v1'",
        )
    return expected


def _assert_cleared(database: str | Path, before: dict[str, str]) -> None:
    """Check retained state even if a failure was reported after a real commit."""
    after = _fingerprint(database)
    assert set(_owned_row_counts(database).values()) == {0}
    # The fixtures passed here have no unrelated counters.
    assert _rows(database, "SELECT * FROM sqlite_sequence") == []
    cleared = {f"table {name}" for name in OWNED_TABLES_DROP_ORDER} | {"table sqlite_sequence"}
    assert after.keys() == before.keys()
    assert after["table reset_generation"] != before["table reset_generation"]
    assert {key.lower() for key in after if after[key] != before[key]} <= cleared | {"table reset_generation"}


def _assert_erased(reply: tuple[int, dict[str, Any]], database: str | Path, before: dict[str, str]) -> None:
    status, body = reply
    assert status == 200, body
    assert body["message"] == ERASE_MESSAGE
    _assert_cleared(database, before)


def _restart_and_open_pages(tmp_path: Path, env: dict[str, str]) -> None:
    output = run_python(tmp_path, ["-c", _RESTART], env)
    statuses = [line.split()[-1] for line in output.splitlines() if line.startswith("/")]
    assert statuses == ["200"] * len(PAGES), output


def _at_statement(monkeypatch, statement: str, action: Callable[[], None]) -> list[bool]:
    """Run ``action`` once, just before Erase sends ``statement``."""
    original = DatabaseHandler.execute_query
    reached: list[bool] = []

    def execute_query(self, query, *args, **kwargs):
        if query == statement and not reached:
            reached.append(self.connection.in_transaction)
            action()
        return original(self, query, *args, **kwargs)

    monkeypatch.setattr(DatabaseHandler, "execute_query", execute_query)
    return reached


def _fail() -> None:
    raise sqlite3.OperationalError("forced statement failure")


def _erase_connection(monkeypatch, factory: type[sqlite3.Connection]) -> list[str]:
    """Use ``factory`` for the one connection Erase writes through, and list every connection opened."""
    connect = sqlite3.connect
    opened: list[str] = []

    def selective_connect(database, *args, **kwargs):
        opened.append(str(database))
        if str(database).endswith("?mode=rw"):
            kwargs["factory"] = factory
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", selective_connect)
    return opened


def _set_journal(database: str | Path, journal: str) -> None:
    assert _rows(database, f"PRAGMA journal_mode = {journal}") == [(journal.lower(),)]


# --- What a successful erase does ---------------------------------------------------


def test_every_child_table_is_cleared_before_its_parent(schema_template):
    """Read from the real schema, so that a new table with a foreign key is covered too."""
    position = {table: index for index, table in enumerate(erase.ERASE_ORDER)}
    keys = [
        (child, parent)
        for child in ERASE_ORDER
        for parent in {row[2] for row in _rows(schema_template, f"PRAGMA foreign_key_list({child})")}
        if parent in position and parent != child
    ]
    assert ("workout_log", "user_selection") in keys
    assert [(child, parent) for child, parent in keys if position[child] > position[parent]] == []


def test_erase_runs_only_its_own_fixed_statements(client, test_db_path, monkeypatch):
    """Observe the Python calls before binding or SQLite's repeated cascade traces."""
    import app as app_module

    traced: list[str] = []
    writes: list[str] = []

    class Writer(sqlite3.Cursor):
        def execute(self, sql, *args, **kwargs):
            if sql == ROTATE:
                (params,) = args
                new, old = params
                assert not kwargs and old == original and UUID(new).version == 4 and new != old
                rotations.append((new, old))
            else:
                assert not args and not kwargs, (sql, args, kwargs)
            writes.append(sql)
            return super().execute(sql, *args)

    class Traced(sqlite3.Connection):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.set_trace_callback(traced.append)

        def cursor(self, *args, **kwargs):
            return super().cursor(factory=Writer)

        def execute(self, sql, *args, **kwargs):
            assert not args and not kwargs, (sql, args, kwargs)
            assert sql.startswith(("BEGIN ", "SELECT ", "PRAGMA ")), sql
            return super().execute(sql)

    _seed(test_db_path)
    _run(test_db_path, marker_sql(CATALOG_MARKER), marker_sql(PLAN_MARKER))
    [(original,)] = _rows(test_db_path, "SELECT generation FROM reset_generation")
    rotations = []
    with monkeypatch.context() as watch:
        opened = _erase_connection(watch, Traced)
        status, body = _erase(client)

    assert status == 200, body
    assert writes == [*ERASE_WRITES, DROP_PLAN_MARKER, ROTATE]
    [(new, old)] = rotations
    assert _rows(test_db_path, "SELECT * FROM reset_generation") == [(1, new)]
    assert len(opened) == 1 and opened[0].endswith("?mode=rw")
    assert traced[-1] == "COMMIT"
    # Internal cascades can trace one cursor call repeatedly, but never add different writes.
    expanded = ROTATE.replace("?", f"'{new}'", 1).replace("?", f"'{old}'")
    allowed = {"BEGIN IMMEDIATE", "COMMIT", *writes[:-1], expanded}
    assert all(s in allowed or s.startswith(("SELECT ", "PRAGMA ")) for s in traced)
    assert [s for s in traced if s.startswith(("BEGIN", "COMMIT", "ROLLBACK"))] == ["BEGIN IMMEDIATE", "COMMIT"]
    assert {s.split("=")[0].strip() for s in traced if s.startswith("PRAGMA ")} == {
        "PRAGMA foreign_keys", "PRAGMA busy_timeout",
    }
    assert all(" FROM main." in s for s in traced if s.startswith("SELECT "))
    assert not hasattr(app_module, "run_all_initializers")
    assert not hasattr(app_module, "drop_all_owned_tables")


def test_erase_leaves_the_file_a_clean_build_would_and_restarts_the_ids(
    client, test_db_path, schema_template
):
    before = _seed(test_db_path)
    _assert_erased(_erase(client), test_db_path, before)

    # The seed adds a catalog row and every erase changes the generation.
    after, clean = _fingerprint(test_db_path), _fingerprint(schema_template)
    assert after.keys() == clean.keys()
    assert {name for name in after if after[name] != clean[name]} == {"table exercises", "table reset_generation"}
    assert _rows(test_db_path, "SELECT * FROM sqlite_sequence") == []

    _run(
        test_db_path,
        "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, weight) "
        "VALUES ('GYM - After - A', 'Erase Guard Press', 3, 8, 12, 40.0)",
    )
    assert _rows(test_db_path, "SELECT id FROM user_selection") == [(1,)]


def test_erase_keeps_the_catalog_other_tables_schema_objects_and_other_counters(client, test_db_path):
    _seed(test_db_path)
    _run(test_db_path, *UNRELATED)
    before = _fingerprint(test_db_path)

    status, body = _erase(client)
    assert status == 200, body
    assert set(_owned_row_counts(test_db_path).values()) == {0}

    after = _fingerprint(test_db_path)
    cleared = {f"table {table}" for table in OWNED_TABLES_DROP_ORDER} | {"table sqlite_sequence"}
    assert after.keys() == before.keys()
    assert {name for name in after if after[name] != before[name]} == cleared | {"table reset_generation"}
    assert after["schema"] == before["schema"]
    assert _rows(test_db_path, "SELECT * FROM sqlite_sequence") == [("unrelated_notes", 2)]
    assert _rows(test_db_path, "SELECT body FROM unrelated_view ORDER BY body") == [
        ("kept one",), ("kept two",),
    ]


def test_user_table_named_in_another_case_is_cleared_with_its_counter(client, test_db_path):
    """SQLite matches table names without regard to case, but stores a counter under the name as written."""
    _seed(test_db_path)
    _run(
        test_db_path,
        "DROP TABLE body_composition_snapshots",
        "CREATE TABLE Body_Composition_Snapshots (id INTEGER PRIMARY KEY AUTOINCREMENT, notes TEXT)",
        "INSERT INTO Body_Composition_Snapshots (notes) VALUES ('seeded')",
    )
    before = _fingerprint(test_db_path)
    assert ("Body_Composition_Snapshots", 1) in _rows(test_db_path, "SELECT * FROM sqlite_sequence")

    _assert_erased(_erase(client), test_db_path, before)


def test_erase_is_invisible_to_other_connections_until_it_commits(client, test_db_path, monkeypatch):
    before = _seed(test_db_path)
    seen: list[dict[str, str]] = []
    reached = _at_statement(
        monkeypatch, erase._RESET_COUNTERS, lambda: seen.append(_fingerprint(test_db_path)),
    )

    _assert_erased(_erase(client), test_db_path, before)

    assert reached == [True]
    assert seen == [before]


def test_temporary_table_cannot_stand_in_for_a_user_table(client, test_db_path, monkeypatch):
    """An unqualified name would reach the temporary table and leave the real rows in place."""
    class Shadowed(sqlite3.Connection):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.execute("CREATE TEMP TABLE user_profile (id)")
            self.execute("CREATE TEMP TABLE volume_plans (id)")
            self.execute("INSERT INTO temp.volume_plans VALUES (1)")
            self.commit()

    before = _seed(test_db_path)
    _erase_connection(monkeypatch, Shadowed)

    _assert_erased(_erase(client), test_db_path, before)


# --- A failure before the commit keeps everything -----------------------------------


@pytest.mark.parametrize("statement", ERASE_WRITES, ids=lambda statement: statement.split()[-1][:40])
def test_failed_statement_keeps_every_row_and_says_so(client, test_db_path, monkeypatch, statement):
    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        reached = _at_statement(fault, statement, _fail)
        reply = _erase(client)

    assert reached == [True]
    assert _fingerprint(test_db_path) == before
    _assert_reply(reply, KEPT)
    assert client.get("/workout_plan").status_code == 200

    # Home allows another attempt after this answer, so it has to work.
    _assert_erased(_erase(client), test_db_path, before)


def _stopped_by(caplog) -> BaseException:
    """The error that stopped the erase, so that a test cannot pass for another reason."""
    logged = [
        record.exc_info[1] for record in caplog.records
        if record.getMessage() == "Error erasing data" and record.exc_info
    ]
    assert len(logged) == 1, logged
    assert logged[0] is not None
    return logged[0]


TRIGGER = "CREATE TRIGGER on_profile_delete {when} DELETE ON user_profile BEGIN {body}; END"
REFUSED_TRIGGERS = {
    # SQLite rolls the whole transaction back by itself, as it can after an I/O error.
    "rolls the transaction back": (
        "BEFORE", "SELECT RAISE(ROLLBACK, 'forced by a trigger')", "forced by a trigger",
    ),
    "aborts the statement": ("BEFORE", "SELECT RAISE(ABORT, 'forced by a trigger')", "forced by a trigger"),
    "puts a row back in a cleared table": (
        "AFTER",
        "INSERT INTO fatigue_context_settings (id, enabled, context_source, context_period) "
        "VALUES (1, 1, 'logged', 'this_week')",
        "Rows remain in fatigue_context_settings",
    ),
    "changes the catalog": (
        "AFTER", "UPDATE exercises SET equipment = 'changed by a trigger'", erase.CHANGED_ELSEWHERE,
    ),
    "moves an unrelated row": ("AFTER", "UPDATE schema SET rowid = 88", erase.CHANGED_ELSEWHERE),
    "changes only an unrelated counter": (
        "AFTER", "UPDATE sqlite_sequence SET seq = 7 WHERE name = 'unrelated_notes'", erase.CHANGED_ELSEWHERE,
    ),
    "writes to another table": (
        "AFTER", "INSERT INTO unrelated_notes (body) VALUES ('added')", erase.CHANGED_ELSEWHERE,
    ),
    "removes another table's rows": ("AFTER", "DELETE FROM unrelated_notes", erase.CHANGED_ELSEWHERE),
}


@pytest.mark.parametrize("effect", list(REFUSED_TRIGGERS))
def test_trigger_that_reaches_beyond_the_erase_stops_it(client, test_db_path, caplog, effect):
    """A dropped table fired no trigger. A cleared one does, so the result is checked."""
    when, body, reason = REFUSED_TRIGGERS[effect]
    _seed(test_db_path)
    _run(test_db_path, *UNRELATED, TRIGGER.format(when=when, body=body))
    before = _fingerprint(test_db_path)

    reply = _erase(client)

    assert _rows(test_db_path, "SELECT rowid FROM schema") == [(1,)]
    assert str(_stopped_by(caplog)) == reason
    assert _fingerprint(test_db_path) == before
    _assert_reply(reply, KEPT)


def test_trigger_that_changes_nothing_else_does_not_stop_the_erase(client, test_db_path):
    _seed(test_db_path)
    _run(test_db_path, TRIGGER.format(when="AFTER", body="SELECT 1"))
    before = _fingerprint(test_db_path)

    _assert_erased(_erase(client), test_db_path, before)


@pytest.mark.parametrize("action", ["CASCADE", "SET NULL"])
def test_cascade_into_another_table_stops_the_erase(client, test_db_path, caplog, action):
    """A foreign key may reach a table that an erase does not own."""
    _seed(test_db_path)
    _run(
        test_db_path,
        "CREATE TABLE unrelated_child (id INTEGER PRIMARY KEY, "
        f"selection_id INTEGER REFERENCES user_selection(id) ON DELETE {action})",
        "INSERT INTO unrelated_child (id, selection_id) VALUES (1, 7)",
    )
    before = _fingerprint(test_db_path)

    reply = _erase(client)

    assert str(_stopped_by(caplog)) == erase.CHANGED_ELSEWHERE
    assert _fingerprint(test_db_path) == before
    _assert_reply(reply, KEPT)


UNCHECKED = {
    "a row left behind": (
        "INSERT INTO main.volume_plans (id, training_days, created_at) VALUES (9, 4, 'x')",
        "Rows remain in volume_plans",
    ),
    "a counter left behind": (
        "INSERT INTO main.sqlite_sequence (name, seq) VALUES ('user_selection', 7)",
        "An ID counter of an erased table remains",
    ),
    "the plan record left behind": (
        "CREATE INDEX main.ix_953_plan_order_v1 ON user_selection(exercise_order)",
        "The plan protection record remains",
    ),
    "schema alone changed": (
        "CREATE INDEX main.extra_index ON exercises(equipment)", erase.CHANGED_ELSEWHERE,
    ),
    "another table changed": (
        "UPDATE main.exercises SET equipment = 'changed after the deletes'", erase.CHANGED_ELSEWHERE,
    ),
}


@pytest.mark.parametrize("check", list(UNCHECKED))
def test_erase_commits_only_what_it_has_checked(client, test_db_path, monkeypatch, caplog, check):
    """Each check on the result is needed: undo what it guards and the erase must stop for that reason."""
    _seed(test_db_path)
    _run(test_db_path, *UNRELATED)
    before = _fingerprint(test_db_path)
    undo, reason = UNCHECKED[check]
    original = DatabaseHandler.execute_query

    def execute_query(self, query, *args, **kwargs):
        result = original(self, query, *args, **kwargs)
        if query == ERASE_WRITES[-1]:
            self.connection.execute(undo)
        return result

    with monkeypatch.context() as fault:
        fault.setattr(DatabaseHandler, "execute_query", execute_query)
        reply = _erase(client)

    error = _stopped_by(caplog)
    assert isinstance(error, erase.EraseNotVerified) and str(error) == reason
    assert _fingerprint(test_db_path) == before
    _assert_reply(reply, KEPT)


INVALID_MARKERS = {
    "the name on another table's unique index": (
        "CREATE TABLE other (x TEXT)",
        f"CREATE UNIQUE INDEX {PLAN_MARKER} ON other(x)",
        "INSERT INTO other VALUES ('kept unique')",
    ),
    "the plan record on another column": (
        marker_sql(CATALOG_MARKER), f"CREATE INDEX {PLAN_MARKER} ON user_selection(routine)",
    ),
    "a plan record without the catalog record": (marker_sql(PLAN_MARKER),),
    "the plan record in another letter case": (
        marker_sql(CATALOG_MARKER),
        f"CREATE INDEX {PLAN_MARKER.upper()} ON user_selection(exercise_order)",
    ),
    "an invalid catalog record": (f"CREATE INDEX {CATALOG_MARKER} ON exercises(equipment)",),
}


@pytest.mark.parametrize("marker", list(INVALID_MARKERS))
def test_index_that_only_looks_like_a_conversion_record_is_refused_untouched(
    client, test_db_path, caplog, marker
):
    """Erase removes the plan record. A name is not enough to make an index that record."""
    _seed(test_db_path)
    _run(test_db_path, *INVALID_MARKERS[marker])
    before = _fingerprint(test_db_path)

    reply = _erase(client)

    assert "historical" in str(_stopped_by(caplog)).lower()
    assert _fingerprint(test_db_path) == before
    _assert_reply(reply, KEPT)


def test_rows_that_the_snapshot_check_did_not_see_are_not_erased(client, test_db_path, monkeypatch, caplog):
    """The snapshot is read on another connection. If that one saw no rows and this one does, stop."""
    before = _seed(test_db_path)
    monkeypatch.setattr(auto_backup, "_snapshot", lambda live, *, startup: auto_backup.SnapshotSkip.EMPTY)

    reply = _erase(client)

    error = _stopped_by(caplog)
    assert isinstance(error, erase.EraseNotVerified) and "snapshot check reported none" in str(error)
    assert _fingerprint(test_db_path) == before
    _assert_reply(reply, KEPT)


def test_failed_removal_of_the_plan_record_keeps_every_row(client, test_db_path, monkeypatch):
    _seed(test_db_path)
    _run(test_db_path, marker_sql(CATALOG_MARKER), marker_sql(PLAN_MARKER), "ANALYZE")
    before = _fingerprint(test_db_path)
    with monkeypatch.context() as fault:
        reached = _at_statement(fault, DROP_PLAN_MARKER, _fail)
        reply = _erase(client)
    assert reached == [True]
    _assert_reply(reply, KEPT)
    assert _fingerprint(test_db_path) == before


def test_erase_needs_an_open_transaction_and_enforced_foreign_keys(app, test_db_path):
    before = _seed(test_db_path)

    with DatabaseHandler() as plain:
        assert not plain.connection.in_transaction
        with pytest.raises(RuntimeError, match="open transaction"):
            erase.erase_user_data(plain)

    unenforced = DatabaseHandler(test_db_path, migration=True)
    try:
        unenforced.connection.execute("PRAGMA foreign_keys = OFF")
        unenforced.connection.execute("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="foreign-key enforcement"):
            erase.erase_user_data(unenforced)
        unenforced.connection.rollback()
    finally:
        unenforced.close()

    assert _fingerprint(test_db_path) == before


# --- When the outcome cannot be known -----------------------------------------------


def test_failed_rollback_never_claims_the_data_was_kept(client, test_db_path, monkeypatch):
    class NoRollback(sqlite3.Connection):
        def rollback(self):
            raise sqlite3.OperationalError("forced rollback failure")

    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        _erase_connection(fault, NoRollback)
        reached = _at_statement(fault, ERASE_WRITES[3], _fail)
        reply = _erase(client)

    assert reached == [True]
    _assert_reply(reply, UNCONFIRMED)
    # Closing the connection still discards the open transaction.
    assert _fingerprint(test_db_path) == before


def test_failed_commit_is_reported_as_unconfirmed(client, test_db_path, monkeypatch):
    """A commit can raise with or without having taken effect, so Erase claims neither."""
    class FailedCommit(sqlite3.Connection):
        def commit(self):
            raise sqlite3.OperationalError("forced commit failure")

    class CommitThenError(sqlite3.Connection):
        def commit(self):
            super().commit()
            raise sqlite3.OperationalError("forced failure after the commit")

    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        _erase_connection(fault, FailedCommit)
        _assert_reply(_erase(client), UNCONFIRMED)
    assert _fingerprint(test_db_path) == before

    with monkeypatch.context() as fault:
        _erase_connection(fault, CommitThenError)
        _assert_reply(_erase(client), UNCONFIRMED)
    _assert_cleared(test_db_path, before)


@pytest.mark.parametrize("first", ["restart", "read"])
@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
def test_process_killed_before_the_commit_keeps_the_data(catalog_db_path, tmp_path, journal, first):
    env = probe_env(
        DB_FILE=catalog_db_path, HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT),
        # An inherited development profile would force DELETE even with debug off.
        FLASK_ENV="production", FLASK_DEBUG="0" if journal == "WAL" else "1",
    )
    _restart_and_open_pages(tmp_path, env)
    _seed(catalog_db_path)
    # Let startup finish its own changes to the seeded rows, so that the state
    # compared below is the one a restart leaves alone.
    _restart_and_open_pages(tmp_path, env)
    before = _fingerprint(catalog_db_path)
    assert _rows(catalog_db_path, "PRAGMA journal_mode") == [(journal.lower(),)]
    file_before = Path(catalog_db_path).read_bytes()

    killed = subprocess.run(
        [sys.executable, "-c", _KILL_BEFORE_THE_COMMIT, str(KILLED), "spill"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert killed.returncode == KILLED, killed.stderr

    # Check for writes before SQLite opens the file again. DELETE recovery
    # restores the original pages. WAL readers ignore uncommitted frames.
    if journal == "WAL":
        assert Path(catalog_db_path + "-wal").stat().st_size > 4096
    else:
        assert Path(catalog_db_path + "-journal").stat().st_size > 0
        assert Path(catalog_db_path).read_bytes() != file_before

    if first == "read":
        assert _fingerprint(catalog_db_path) == before
    # Without the read above, startup is the first to open the file and must recover it itself.
    _restart_and_open_pages(tmp_path, env)
    assert _fingerprint(catalog_db_path) == before


# --- No database, or one that startup has not finished ------------------------------


@pytest.mark.parametrize("state", ["no file", "no file, then a page", "empty file"])
def test_missing_database_is_reported_and_left_for_startup(tmp_path, monkeypatch, state, catalog_db_path):
    """Erase used to build a schema with an empty catalog here, which startup then kept (#1047)."""
    from app import create_app

    live = tmp_path / "new" / "database.db"
    monkeypatch.setattr(utils.config, "DB_FILE", str(live))
    monkeypatch.delenv("TESTING")
    if state == "empty file":
        live.parent.mkdir()
        live.touch()
    client = create_app({"TESTING": True}).test_client()

    _assert_reply(_erase(client), NO_DATABASE)

    assert live.exists() == (state == "empty file")
    assert not live.exists() or live.read_bytes() == b""
    assert not (live.parent / "auto_backup").exists()
    # Reloading Home works. A page that needs tables does not, until the restart.
    assert client.get("/").status_code == 200
    assert not live.exists() or live.read_bytes() == b""
    if state == "no file, then a page":
        assert client.get("/workout_plan").status_code == 500

    env = probe_env(DB_FILE=str(live), HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT))
    _restart_and_open_pages(tmp_path, env)
    assert set(_owned_row_counts(live).values()) == {0}
    catalog = _fingerprint(live)
    expected = _fingerprint(catalog_db_path)
    for name in ("table exercises", "table exercise_isolated_muscles"):
        assert catalog[name] == expected[name]


@pytest.mark.parametrize("dropped", [
    ("workout_log",),
    ("program_backup_items", "program_backups", "user_profile", "volume_plans", "muscle_volumes"),
])
def test_incomplete_database_is_refused_whole_and_startup_completes_it(
    catalog_db_path, tmp_path, monkeypatch, dropped
):
    from app import create_app

    env = probe_env(DB_FILE=catalog_db_path, HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT))
    _restart_and_open_pages(tmp_path, env)
    _seed(catalog_db_path)
    _run(catalog_db_path, *(f"DROP TABLE {table}" for table in dropped), foreign_keys=False)
    before = _fingerprint(catalog_db_path)
    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    client = pinned_client(create_app({"TESTING": True}))

    _assert_reply(_erase(client), INCOMPLETE)
    # The tables that are there keep their rows: nothing was deleted on the way to the refusal.
    assert _fingerprint(catalog_db_path) == before

    _restart_and_open_pages(tmp_path, env)
    restarted = _after_plan_removal(catalog_db_path)
    assert restarted["table exercises"] == before["table exercises"]
    assert _rows(catalog_db_path, "PRAGMA foreign_key_check") == []
    _assert_erased(_erase(client), catalog_db_path, restarted)


def test_view_named_like_a_user_table_does_not_count_as_one(client, test_db_path):
    _seed(test_db_path)
    _run(
        test_db_path, "DROP TABLE body_composition_snapshots",
        "CREATE VIEW body_composition_snapshots AS SELECT 1 AS id",
    )
    before = _fingerprint(test_db_path)

    _assert_reply(_erase(client), INCOMPLETE)

    assert _fingerprint(test_db_path) == before


def test_damaged_database_is_refused_and_left_alone(tmp_path, monkeypatch):
    from app import create_app

    live = tmp_path / "database.db"
    damaged = b"not a database " * 100
    live.write_bytes(damaged)
    monkeypatch.setattr(utils.config, "DB_FILE", str(live))

    reply = _erase(create_app({"TESTING": True}).test_client())

    _assert_reply(reply, (500, "BACKUP_FAILED", "The recovery snapshot failed. Your data was kept."))
    assert live.read_bytes() == damaged
    assert sorted(path.name for path in tmp_path.iterdir()) == ["database.db"]


# --- Older layouts ------------------------------------------------------------------

OLDER_LAYOUTS = (
    "DROP TABLE progression_goals",
    # Before the progression_option column.
    "CREATE TABLE progression_goals (id INTEGER PRIMARY KEY AUTOINCREMENT, exercise TEXT NOT NULL, "
    "goal_type TEXT NOT NULL, current_value REAL, target_value REAL, goal_date DATE NOT NULL, "
    "created_at DATETIME NOT NULL, completed BOOLEAN DEFAULT 0, completed_at DATETIME)",
    "INSERT INTO progression_goals (exercise, goal_type, goal_date, created_at) "
    "VALUES ('Erase Guard Press', 'weight', '2027-01-15', '2026-12-02 08:00:00')",
    "DROP TABLE workout_log",
    # Before the cascading key to the plan. Startup replaces this layout only once it is empty.
    "CREATE TABLE workout_log (id INTEGER PRIMARY KEY AUTOINCREMENT, workout_plan_id INTEGER, "
    "routine TEXT NOT NULL, exercise TEXT NOT NULL, planned_sets INTEGER, scored_weight REAL, "
    "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
    "INSERT INTO workout_log (workout_plan_id, routine, exercise, planned_sets) "
    "VALUES (7, 'GYM - Erase - A', 'Erase Guard Press', 4)",
)


def test_older_layouts_are_cleared_as_they_are_and_startup_updates_them(
    catalog_db_path, tmp_path, monkeypatch
):
    """Clearing a table does not rebuild it. That stays with startup."""
    from app import create_app

    env = probe_env(DB_FILE=catalog_db_path, HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT))
    _restart_and_open_pages(tmp_path, env)
    _seed(catalog_db_path)
    _run(catalog_db_path, *OLDER_LAYOUTS, foreign_keys=False)
    before = _after_plan_removal(catalog_db_path)
    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    _assert_erased(_erase(pinned_client(create_app({"TESTING": True}))), catalog_db_path, before)

    _restart_and_open_pages(tmp_path, env)
    columns = {row[1] for row in _rows(catalog_db_path, "PRAGMA table_info(progression_goals)")}
    assert _fingerprint(catalog_db_path)["table exercises"] == before["table exercises"]
    assert "progression_option" in columns
    assert [(row[2], row[6]) for row in _rows(catalog_db_path, "PRAGMA foreign_key_list(workout_log)")] == [
        ("user_selection", "CASCADE"),
    ]
    assert set(_owned_row_counts(catalog_db_path).values()) == {0}
