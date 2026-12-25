"""Erase drops and rebuilds in one transaction, and reports the outcome accurately (#1026).

Every state check reads a fresh connection. The failures here happen after all
sixteen drops have succeeded, which used to leave the data gone and tables missing.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

import utils.config
from tests.app_factory_support import ROOT, probe_env, run_python
from tests.test_erase_data_atomicity import ERASE_BODY, SEED_STATEMENTS
from utils.database import DatabaseHandler
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import schema_fingerprint

KEPT_MESSAGE = "The erase failed. Your data was kept."
UNCONFIRMED_MESSAGE = "The app could not confirm whether your data was erased."
LAST_DROP = f"DROP TABLE IF EXISTS {OWNED_TABLES_DROP_ORDER[-1]}"
KILLED = 9

# At least one statement from every initializer that Erase runs.
REBUILD_STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS user_selection (",
    # Stopping between these two used to leave a file that startup refused to open.
    "ALTER TABLE user_selection ADD COLUMN emom_rounds",
    "CREATE TABLE IF NOT EXISTS workout_log (",
    "CREATE TABLE IF NOT EXISTS progression_goals (",
    "CREATE TABLE IF NOT EXISTS muscle_volumes (",
    "CREATE TABLE IF NOT EXISTS user_profile (",
    "CREATE TABLE IF NOT EXISTS body_composition_snapshots (",
    "CREATE TABLE IF NOT EXISTS learned_strength_calibrations (",
    "CREATE TABLE IF NOT EXISTS fatigue_context_settings (",
    "ALTER TABLE user_selection ADD COLUMN exercise_order",
    "CREATE TABLE IF NOT EXISTS program_backup_items (",
    "CREATE TABLE IF NOT EXISTS catalog_version (",
)

_KILL_DURING_REBUILD = """
import os, sys
from app import create_app
from utils.database import DatabaseHandler

original = DatabaseHandler.execute_query
connect = DatabaseHandler.__init__

def small_cache(self, *args, **kwargs):
    connect(self, *args, **kwargs)
    if kwargs.get("migration"):
        # A cache this small makes SQLite write the changed pages before the commit.
        self.connection.execute("PRAGMA cache_size = 1")

def execute_query(self, query, *args, **kwargs):
    if "CREATE TABLE IF NOT EXISTS workout_log (" in " ".join(query.split()):
        os._exit(int(sys.argv[1]))
    return original(self, query, *args, **kwargs)

DatabaseHandler.__init__ = small_cache
DatabaseHandler.execute_query = execute_query
create_app().test_client().post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
"""

_RESTART = """
from app import create_app
from utils.runtime_init import init_runtime

init_runtime()
client = create_app().test_client()
for page in ("/", "/workout_plan", "/workout_log", "/user_profile", "/backup"):
    print(page, client.get(page).status_code)
"""


def _fingerprint(database: str | Path) -> dict[str, str]:
    with closing(sqlite3.connect(database)) as connection:
        return schema_fingerprint(connection)


def _owned_row_counts(database: str | Path) -> dict[str, int]:
    """Raises when a table is missing."""
    with closing(sqlite3.connect(database)) as connection:
        return {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in OWNED_TABLES_DROP_ORDER
        }


def _schema_names(database: str | Path) -> list[str]:
    with closing(sqlite3.connect(database)) as connection:
        return [row[0] for row in connection.execute("SELECT name FROM sqlite_schema")]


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


def _assert_reported_kept(status: int, body: dict[str, Any]) -> None:
    assert status == 500
    assert body["ok"] is False
    assert body["error"]["code"] == "ERASE_ROLLED_BACK"
    assert body["message"] == body["error"]["message"] == KEPT_MESSAGE


def _assert_reported_unconfirmed(status: int, body: dict[str, Any]) -> None:
    assert status == 500
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["message"] == body["error"]["message"] == UNCONFIRMED_MESSAGE


def _restart_and_open_pages(tmp_path: Path, env: dict[str, str]) -> None:
    output = run_python(tmp_path, ["-c", _RESTART], env)
    statuses = [line.split()[-1] for line in output.splitlines() if line.startswith("/")]
    assert statuses == ["200"] * 5, output


def _before_statement(monkeypatch, statement: str, action: Callable[[], None]) -> list[str]:
    """Run ``action`` once, before the first ``statement`` that follows a completed drop phase."""
    original = DatabaseHandler.execute_query
    events: list[str] = []

    def execute_query(self, query, *args, **kwargs):
        text = " ".join(query.split())
        if events == ["dropped"] and text.startswith(statement):
            events.append("reached")
            action()
        result = original(self, query, *args, **kwargs)
        if text == LAST_DROP and not events:
            events.append("dropped")
        return result

    monkeypatch.setattr(DatabaseHandler, "execute_query", execute_query)
    return events


def _fail() -> None:
    raise sqlite3.OperationalError("forced rebuild failure")


def _break_erase_connection(monkeypatch, factory: type[sqlite3.Connection]) -> None:
    """Use ``factory`` for the one connection Erase writes through."""
    connect = sqlite3.connect

    def selective_connect(database, *args, **kwargs):
        if str(database).endswith("?mode=rw"):
            kwargs["factory"] = factory
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", selective_connect)


@pytest.mark.parametrize("statement", REBUILD_STATEMENTS)
def test_failed_rebuild_keeps_every_row_and_says_so(client, test_db_path, monkeypatch, statement):
    # Outside TESTING, as in real use, no initializer drops the plan and log tables.
    monkeypatch.delenv("TESTING")
    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        events = _before_statement(fault, statement, _fail)
        status, body = _erase(client)

    assert events == ["dropped", "reached"]
    assert _fingerprint(test_db_path) == before
    _assert_reported_kept(status, body)
    assert client.get("/workout_plan").status_code == 200

    # Home allows another attempt after this answer, so it has to work.
    status, body = _erase(client)
    assert status == 200, body
    assert set(_owned_row_counts(test_db_path).values()) == {0}


def _sqlite_rolls_back(connection: sqlite3.Connection) -> None:
    """Make SQLite roll the whole transaction back by itself and raise, as an I/O error can."""
    connection.execute("CREATE TEMP TABLE forced_rollback (id INTEGER PRIMARY KEY)")
    connection.execute("INSERT INTO forced_rollback VALUES (1)")
    connection.execute("INSERT OR ROLLBACK INTO forced_rollback VALUES (1)")


def _hide_a_rollback_by_sqlite(monkeypatch, reopen: str | None) -> list[object]:
    """Lose the transaction inside the log backfill, which hides its errors.

    ``reopen`` is a statement the step then tries, to continue in a transaction of its own.
    """
    original = DatabaseHandler.fetch_one
    events: list[object] = []

    def fetch_one(self, query, *args, **kwargs):
        if not events and "workout_plan_id IS NULL" in query:
            events.append(self.connection.in_transaction)
            try:
                _sqlite_rolls_back(self.connection)
            except sqlite3.IntegrityError:
                events.append(self.connection.in_transaction)
            if reopen:
                try:
                    self.connection.execute(reopen)
                except sqlite3.DatabaseError as error:
                    events.append(str(error))
            raise sqlite3.OperationalError("hidden by the backfill")
        return original(self, query, *args, **kwargs)

    monkeypatch.setattr(DatabaseHandler, "fetch_one", fetch_one)
    return events


REOPENINGS = [None, "BEGIN", "BEGIN IMMEDIATE", "SAVEPOINT replacement"]


@pytest.mark.parametrize("reopen", REOPENINGS)
def test_rollback_by_sqlite_that_a_step_hides_stops_the_rebuild(
    client, test_db_path, monkeypatch, reopen
):
    """Later statements would otherwise each commit by themselves, or run in a
    transaction that the step opened in place of the lost one."""
    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        events = _hide_a_rollback_by_sqlite(fault, reopen)
        status, body = _erase(client)

    assert events == [True, False] + ["not authorized"] * bool(reopen)
    assert _fingerprint(test_db_path) == before
    _assert_reported_kept(status, body)
    assert client.get("/workout_log").status_code == 200

    status, body = _erase(client)
    assert status == 200, body
    assert set(_owned_row_counts(test_db_path).values()) == {0}


def test_rollback_by_sqlite_hidden_in_the_last_step_is_not_reported_as_an_erase(
    client, test_db_path, monkeypatch
):
    """No later statement meets the refusal, so Erase has to look before it commits."""
    import app as app_module

    before = _seed(test_db_path)
    original = app_module.run_all_initializers
    lost = []

    def rebuild(*, db):
        original(db=db)
        try:
            _sqlite_rolls_back(db.connection)
        except sqlite3.IntegrityError:
            lost.append(db.connection.in_transaction)

    monkeypatch.setattr(app_module, "run_all_initializers", rebuild)
    status, body = _erase(client)

    assert lost == [False]
    assert _fingerprint(test_db_path) == before
    _assert_reported_kept(status, body)


# Every way a step could end the transaction, or start one of its own.
FORBIDDEN: dict[str, Callable[[sqlite3.Connection], object]] = {
    "commit()": lambda connection: connection.commit(),
    "rollback()": lambda connection: connection.rollback(),
    "executescript()": lambda connection: connection.executescript("SELECT 1;"),
    **{
        statement: lambda connection, statement=statement: connection.execute(statement)
        for statement in (
            "COMMIT", "END", "ROLLBACK", "BEGIN", "SAVEPOINT step", "RELEASE step",
            # A rollback needs the journal, so nothing may turn it off or weaken it.
            "PRAGMA journal_mode = OFF", "PRAGMA journal_mode = MEMORY", "PRAGMA synchronous = OFF",
            "PRAGMA locking_mode = EXCLUSIVE", "PRAGMA writable_schema = ON", "PRAGMA cache_size = 1",
        )
    },
}


@pytest.mark.parametrize("hidden", [True, False])
@pytest.mark.parametrize("attempt", sorted(FORBIDDEN))
def test_step_cannot_end_or_replace_the_transaction(
    client, test_db_path, monkeypatch, attempt, hidden
):
    """No initializer tries this today. Erase does not depend on that."""
    before = _seed(test_db_path)
    original = DatabaseHandler.execute_query
    seen: list[object] = []

    def execute_query(self, query, *args, **kwargs):
        if not seen and " ".join(query.split()).startswith(REBUILD_STATEMENTS[2]):
            try:
                FORBIDDEN[attempt](self.connection)
            except sqlite3.DatabaseError as error:
                # What another connection can read right after the attempt.
                seen.extend([str(error), self.connection.in_transaction, _fingerprint(test_db_path)])
                if not hidden:
                    raise
            else:
                seen.append("allowed")
        return original(self, query, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(DatabaseHandler, "execute_query", execute_query)
        status, body = _erase(client)

    assert seen == ["not authorized", True, before]
    if hidden:
        # The transaction is intact, so the erase can still complete as a whole.
        assert status == 200, body
        assert set(_owned_row_counts(test_db_path).values()) == {0}
    else:
        assert _fingerprint(test_db_path) == before
        _assert_reported_kept(status, body)


def _set_journal(database: str | Path, journal: str) -> None:
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute(f"PRAGMA journal_mode = {journal}").fetchone()[0] == journal.lower()


def _before_the_drops(monkeypatch, step: Callable[[DatabaseHandler], None]) -> None:
    """Run ``step`` on the Erase connection as the first thing inside the transaction."""
    import app as app_module

    drop = app_module.drop_all_owned_tables

    def step_then_drop(db: DatabaseHandler) -> None:
        step(db)
        drop(db)

    monkeypatch.setattr(app_module, "drop_all_owned_tables", step_then_drop)


@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
def test_write_repeated_after_a_rollback_by_sqlite_is_refused(
    client, test_db_path, monkeypatch, journal
):
    """SQLite checks a statement when it prepares it, and a kept statement is not prepared again.

    Python opens no transaction for a write that starts with WITH, so the repeat
    used to delete the row for good while Erase reported that the data was kept.
    """
    before = _seed(test_db_path)
    _set_journal(test_db_path, journal)
    write = "WITH flag AS (SELECT 1) DELETE FROM user_profile"
    events: list[object] = []

    def step(db: DatabaseHandler) -> None:
        db.execute_query(write, commit=False)
        try:
            # No schema change so far, which would make SQLite prepare everything again.
            db.connection.execute(
                "INSERT OR ROLLBACK INTO exercises (exercise_name) SELECT exercise_name FROM exercises LIMIT 1"
            )
        except sqlite3.IntegrityError:
            events.append(db.connection.in_transaction)
        try:
            db.execute_query(write, commit=False)
        except sqlite3.DatabaseError as error:
            events.append(str(error))
            raise

    _before_the_drops(monkeypatch, step)
    status, body = _erase(client)

    assert events == [False, "not authorized"]
    assert _fingerprint(test_db_path) == before
    _assert_reported_kept(status, body)


def test_journal_cannot_be_turned_off_before_the_drops(client, test_db_path, monkeypatch):
    """Without a journal the drops cannot be undone. A failed erase then left a
    schema that no connection could read, and reported that the data was kept."""
    before = _seed(test_db_path)
    events: list[object] = []

    def step(db: DatabaseHandler) -> None:
        for pragma in ("PRAGMA cache_size = 1", "PRAGMA journal_mode = OFF"):
            try:
                events.append(db.connection.execute(pragma).fetchone())
            except sqlite3.DatabaseError as error:
                events.append(str(error))

    def fail_after_the_drops(*, db: DatabaseHandler) -> None:
        raise RuntimeError("forced failure after the drops")

    import app as app_module

    _before_the_drops(monkeypatch, step)
    monkeypatch.setattr(app_module, "run_all_initializers", fail_after_the_drops)
    status, body = _erase(client)

    assert events == ["not authorized", "not authorized"]
    assert _fingerprint(test_db_path) == before
    _assert_reported_kept(status, body)


def test_ordinary_error_hidden_by_the_log_backfill_does_not_stop_the_erase(
    client, test_db_path, schema_template, monkeypatch
):
    """The backfill only links old log rows to plan rows, and Erase has just emptied both.

    Its error leaves the transaction open, so skipping it cannot leave the schema incomplete.
    """
    _seed(test_db_path)
    original = DatabaseHandler.fetch_one
    hidden = []

    def fetch_one(self, query, *args, **kwargs):
        if "workout_plan_id IS NULL" in query:
            hidden.append(self.connection.in_transaction)
            raise sqlite3.OperationalError("read failed while the transaction is still open")
        return original(self, query, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(DatabaseHandler, "fetch_one", fetch_one)
        status, body = _erase(client)

    assert hidden == [True]
    assert status == 200, body
    assert set(_owned_row_counts(test_db_path).values()) == {0}
    after, clean = _fingerprint(test_db_path), _fingerprint(schema_template)
    assert after.keys() == clean.keys()
    assert {name for name in after if after[name] != clean[name]} == {"table exercises"}


@pytest.mark.parametrize("missing", [False, True])
def test_drops_and_rebuild_use_only_the_reserved_connection(
    client, test_db_path, tmp_path, monkeypatch, missing
):
    """The guarantee covers one connection. Today's setup steps open no other."""
    import app as app_module

    if missing:
        monkeypatch.setattr(utils.config, "DB_FILE", str(tmp_path / "new" / "database.db"))
    else:
        _seed(test_db_path)
    connect, opened = sqlite3.connect, []
    drop, rebuild = app_module.drop_all_owned_tables, app_module.run_all_initializers

    def watched_drop(db: DatabaseHandler) -> None:
        def recording_connect(database, *args, **kwargs):
            opened.append(str(database))
            return connect(database, *args, **kwargs)

        monkeypatch.setattr(sqlite3, "connect", recording_connect)
        drop(db)

    def watched_rebuild(*, db: DatabaseHandler) -> None:
        rebuild(db=db)
        opened.append("rebuilt")
        monkeypatch.setattr(sqlite3, "connect", connect)

    monkeypatch.setattr(app_module, "drop_all_owned_tables", watched_drop)
    monkeypatch.setattr(app_module, "run_all_initializers", watched_rebuild)
    status, body = _erase(client)

    assert status == 200, body
    assert opened == ["rebuilt"]


def test_failed_rollback_never_claims_the_data_was_kept(client, test_db_path, monkeypatch):
    class NoRollback(sqlite3.Connection):
        def rollback(self):
            raise sqlite3.OperationalError("forced rollback failure")

    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        _break_erase_connection(fault, NoRollback)
        events = _before_statement(fault, REBUILD_STATEMENTS[2], _fail)
        status, body = _erase(client)

    assert events == ["dropped", "reached"]
    _assert_reported_unconfirmed(status, body)
    # Closing the connection still discards the open transaction.
    assert _fingerprint(test_db_path) == before


def test_failed_commit_is_unconfirmed_and_never_leaves_tables_missing(
    client, test_db_path, monkeypatch
):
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
        _break_erase_connection(fault, FailedCommit)
        _assert_reported_unconfirmed(*_erase(client))
    assert _fingerprint(test_db_path) == before

    with monkeypatch.context() as fault:
        _break_erase_connection(fault, CommitThenError)
        _assert_reported_unconfirmed(*_erase(client))
    assert set(_owned_row_counts(test_db_path).values()) == {0}


def test_erase_is_invisible_until_the_whole_schema_is_ready(
    client, test_db_path, schema_template, monkeypatch
):
    before = _seed(test_db_path)
    seen = []
    events = _before_statement(
        monkeypatch, REBUILD_STATEMENTS[-1], lambda: seen.append(_fingerprint(test_db_path)),
    )
    status, body = _erase(client)

    assert status == 200, body
    assert events == ["dropped", "reached"]
    assert seen == [before]
    # Only the catalog row added by the seed separates the result from a clean build.
    after, clean = _fingerprint(test_db_path), _fingerprint(schema_template)
    assert after.keys() == clean.keys()
    assert {name for name in after if after[name] != clean[name]} == {"table exercises"}


@pytest.mark.parametrize("first", ["restart", "read"])
@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
def test_process_killed_during_the_rebuild_keeps_the_data(catalog_db_path, tmp_path, journal, first):
    env = probe_env(
        DB_FILE=catalog_db_path, HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT),
        FLASK_DEBUG="0" if journal == "WAL" else "1",
    )
    _restart_and_open_pages(tmp_path, env)
    before = _seed(catalog_db_path)
    with closing(sqlite3.connect(catalog_db_path)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == journal.lower()

    killed = subprocess.run(
        [sys.executable, "-c", _KILL_DURING_REBUILD, str(KILLED)],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert killed.returncode == KILLED, killed.stderr
    # The drops reached the disk before the exit, so the next opener has to undo them.
    leftover = Path(catalog_db_path + ("-wal" if journal == "WAL" else "-journal"))
    assert leftover.stat().st_size > 0

    if first == "read":
        assert _fingerprint(catalog_db_path) == before
    # Without the read above, startup is the first to open the file and must recover it itself.
    _restart_and_open_pages(tmp_path, env)
    assert set(_owned_row_counts(catalog_db_path).values()) == {1}


@pytest.mark.parametrize("debug", ["1", "0"])
def test_failed_rebuild_of_a_missing_database_can_be_restarted(tmp_path, monkeypatch, debug):
    from app import create_app

    live = tmp_path / "new" / "database.db"
    monkeypatch.setattr(utils.config, "DB_FILE", str(live))
    monkeypatch.delenv("TESTING")
    monkeypatch.setenv("FLASK_DEBUG", debug)
    original = DatabaseHandler.execute_query
    faults = []

    def execute_query(self, query, *args, **kwargs):
        if REBUILD_STATEMENTS[1] in query:
            faults.append(query)
            _fail()
        return original(self, query, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(DatabaseHandler, "execute_query", execute_query)
        status, body = _erase(create_app({"TESTING": True}).test_client())

    assert len(faults) == 1
    _assert_reported_kept(status, body)
    assert _schema_names(live) == []

    env = probe_env(
        DB_FILE=str(live), HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT),
        FLASK_DEBUG=debug,
    )
    _restart_and_open_pages(tmp_path, env)
    assert set(_owned_row_counts(live).values()) == {0}
    with closing(sqlite3.connect(live)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] > 100


@pytest.mark.parametrize("reopen", REOPENINGS)
def test_hidden_rollback_while_building_a_missing_database_leaves_no_partial_schema(
    tmp_path, monkeypatch, reopen
):
    """Statements after the lost transaction used to commit one by one: 15 of 19 tables."""
    from app import create_app

    live = tmp_path / "new" / "database.db"
    monkeypatch.setattr(utils.config, "DB_FILE", str(live))
    client = create_app({"TESTING": True}).test_client()
    with monkeypatch.context() as fault:
        events = _hide_a_rollback_by_sqlite(fault, reopen)
        status, body = _erase(client)

    assert events == [True, False] + ["not authorized"] * bool(reopen)
    assert _schema_names(live) == []
    _assert_reported_kept(status, body)

    status, body = _erase(client)
    assert status == 200, body
    assert set(_owned_row_counts(live).values()) == {0}
