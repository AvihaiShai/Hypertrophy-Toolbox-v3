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

def execute_query(self, query, *args, **kwargs):
    if "CREATE TABLE IF NOT EXISTS workout_log (" in " ".join(query.split()):
        os._exit(int(sys.argv[1]))
    return original(self, query, *args, **kwargs)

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
    assert body["message"] == body["error"]["message"] == "Failed to erase data"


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


def test_database_error_hidden_by_the_log_backfill_is_not_reported_as_an_erase(
    client, test_db_path, monkeypatch
):
    """SQLite can roll back a whole transaction by itself, for example when out of memory.

    The backfill is best effort and hides its errors. Without a check, the rebuild
    would find the old tables back in place, change nothing and report a completed erase.
    """
    before = _seed(test_db_path)
    original = DatabaseHandler.fetch_one
    in_transaction = []

    def fetch_one(self, query, *args, **kwargs):
        if not in_transaction and "workout_plan_id IS NULL" in query:
            in_transaction.append(self.connection.in_transaction)
            self.connection.rollback()
            raise MemoryError
        return original(self, query, *args, **kwargs)

    monkeypatch.setattr(DatabaseHandler, "fetch_one", fetch_one)
    status, body = _erase(client)

    assert in_transaction == [True]
    assert _fingerprint(test_db_path) == before
    _assert_reported_unconfirmed(status, body)


def _end_transaction_early(monkeypatch, ending: str, *, then_fail: bool) -> list[str]:
    """Make one rebuild step call ``ending`` on the connection Erase writes through."""
    original = DatabaseHandler.execute_query
    events: list[str] = []

    def execute_query(self, query, *args, **kwargs):
        text = " ".join(query.split())
        if not events and text.startswith(REBUILD_STATEMENTS[2]):
            events.append(ending)
            getattr(self.connection, ending)()
        elif then_fail and events == [ending] and text.startswith(REBUILD_STATEMENTS[-1]):
            events.append("failed")
            _fail()
        return original(self, query, *args, **kwargs)

    monkeypatch.setattr(DatabaseHandler, "execute_query", execute_query)
    return events


@pytest.mark.parametrize("then_fail", [False, True])
@pytest.mark.parametrize("ending", ["commit", "rollback"])
def test_step_that_ends_the_transaction_early_leaves_the_result_unconfirmed(
    client, test_db_path, monkeypatch, ending, then_fail
):
    """No initializer does this today. Erase claims no result that it cannot prove."""
    before = _seed(test_db_path)
    with monkeypatch.context() as fault:
        events = _end_transaction_early(fault, ending, then_fail=then_fail)
        status, body = _erase(client)

    assert events == [ending] + ["failed"] * then_fail
    _assert_reported_unconfirmed(status, body)
    if ending == "rollback":
        assert _fingerprint(test_db_path) == before
    else:
        # The early commit kept the drops, which is why "kept" would be false.
        assert set(_owned_row_counts(test_db_path).values()) == {0}

    status, body = _erase(client)
    assert status == 200, body
    assert set(_owned_row_counts(test_db_path).values()) == {0}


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


@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
def test_process_killed_during_the_rebuild_keeps_the_data(catalog_db_path, tmp_path, journal):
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

    assert _fingerprint(catalog_db_path) == before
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
    _assert_reported_unconfirmed(status, body)
    with closing(sqlite3.connect(live)) as connection:
        assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []

    env = probe_env(
        DB_FILE=str(live), HT_RUNTIME_DIR=str(tmp_path / "runtime"), PYTHONPATH=str(ROOT),
        FLASK_DEBUG=debug,
    )
    _restart_and_open_pages(tmp_path, env)
    assert set(_owned_row_counts(live).values()) == {0}
    with closing(sqlite3.connect(live)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] > 100


@pytest.mark.parametrize("ending", ["commit", "rollback"])
def test_missing_database_build_that_ends_its_transaction_early_is_unconfirmed(
    tmp_path, monkeypatch, ending
):
    from app import create_app

    live = tmp_path / "new" / "database.db"
    monkeypatch.setattr(utils.config, "DB_FILE", str(live))
    client = create_app({"TESTING": True}).test_client()
    with monkeypatch.context() as fault:
        events = _end_transaction_early(fault, ending, then_fail=False)
        status, body = _erase(client)

    assert events == [ending]
    _assert_reported_unconfirmed(status, body)

    status, body = _erase(client)
    assert status == 200, body
    assert set(_owned_row_counts(live).values()) == {0}
