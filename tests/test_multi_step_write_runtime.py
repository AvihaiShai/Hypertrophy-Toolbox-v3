"""What ``commit=False`` does at run time, beside what the static check accepts.

``tests/test_multi_step_write_guard.py`` reads source text. It accepts every
seed below, because each call passes ``commit=False`` or is not a write under
its rules. Acceptance is not atomicity: some of these seeds still save their
first step when the second fails. Each case here runs one seed against the real
``DatabaseHandler`` and SQLite, forces the second step to fail, and records
both facts side by side:

- ``scanner accepts``: the static check does not flag the seed;
- ``atomic``: after the failure, a fresh connection sees nothing changed.

Why a seed can be accepted and still not atomic:

- ``commit=False`` opens no transaction. Python's ``sqlite3`` opens one
  implicitly only before a statement that starts with ``INSERT``, ``UPDATE``,
  ``DELETE`` or ``REPLACE``. A ``WITH``-prefixed write and DDL such as
  ``DROP TABLE`` run in autocommit mode unless a transaction is already open,
  so each is saved as soon as it runs.
- ``execute_query()`` commits after every call that does not pass
  ``commit=False``, whatever the statement (a ``migration=True`` handler never
  commits). A read sent through it between two deferred writes commits the
  first one, even inside ``plan_action_transaction()``, and ends that
  transaction. So a default-commit read before the first write also leaves a
  later ``WITH``-prefixed write or DDL without a transaction.

The cases marked not atomic pin today's behaviour as a known gap of the check.
If one starts failing because the handler, Python or SQLite changed, or because
the check learned to flag the seed, update the check's advice and its
limitation list in the same change.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager

import pytest

import utils.config
from tests.test_multi_step_write_guard import scan_sources
from utils.database import DatabaseHandler
from utils.plan_action_transaction import plan_action_transaction

PLAIN_DELETES = '''
def run(db):
    for row_id in (1, 2):
        db.execute_query("DELETE FROM multi_step_probe WHERE id = ?", (row_id,), commit=False)
'''
WITH_PREFIXED_DELETES = '''
def run(db):
    for row_id in (1, 2):
        db.execute_query(
            "WITH doomed AS (SELECT id FROM multi_step_probe WHERE id = ?) "
            "DELETE FROM multi_step_probe WHERE id IN (SELECT id FROM doomed)",
            (row_id,), commit=False,
        )
'''
DEFAULT_COMMIT_READ_BETWEEN_DELETES = '''
def run(db):
    for row_id in (1, 2):
        db.execute_query("SELECT 1")
        db.execute_query("DELETE FROM multi_step_probe WHERE id = ?", (row_id,), commit=False)
'''
DEFERRED_READ_BETWEEN_DELETES = '''
def run(db):
    for row_id in (1, 2):
        db.execute_query("SELECT 1", commit=False)
        db.execute_query("DELETE FROM multi_step_probe WHERE id = ?", (row_id,), commit=False)
'''
FETCH_BETWEEN_DELETES = '''
def run(db):
    for row_id in (1, 2):
        db.fetch_one("SELECT 1 AS present")
        db.execute_query("DELETE FROM multi_step_probe WHERE id = ?", (row_id,), commit=False)
'''
DEFERRED_DROPS = '''
def run(db):
    db.execute_query("DROP TABLE multi_step_probe_extra", commit=False)
    db.execute_query("DROP TABLE multi_step_probe_missing", commit=False)
'''
# The read comes before the first write, so nothing is pending when it commits.
# It still ends the explicit transaction, and the WITH-prefixed writes after it
# open none of their own.
DEFAULT_COMMIT_READ_BEFORE_WITH_PREFIXED_DELETES = '''
def run(db):
    db.execute_query("SELECT 1")
    for row_id in (1, 2):
        db.execute_query(
            "WITH doomed AS (SELECT id FROM multi_step_probe WHERE id = ?) "
            "DELETE FROM multi_step_probe WHERE id IN (SELECT id FROM doomed)",
            (row_id,), commit=False,
        )
'''
FETCH_BEFORE_WITH_PREFIXED_DELETES = '''
def run(db):
    db.fetch_one("SELECT 1 AS present")
    for row_id in (1, 2):
        db.execute_query(
            "WITH doomed AS (SELECT id FROM multi_step_probe WHERE id = ?) "
            "DELETE FROM multi_step_probe WHERE id IN (SELECT id FROM doomed)",
            (row_id,), commit=False,
        )
'''

Manager = Callable[[], AbstractContextManager[DatabaseHandler]]
State = tuple[list[int], bool]
UNCHANGED: State = ([1, 2], True)       # atomic: the failed save left nothing behind
FIRST_DELETE_SAVED: State = ([2], True)
FIRST_DROP_SAVED: State = ([1, 2], False)
# id -> (seed, manager that owns the commit, state a fresh connection sees afterwards)
CASES: dict[str, tuple[str, Manager, State]] = {
    "plain deletes, handler exit commits": (PLAIN_DELETES, DatabaseHandler, UNCHANGED),
    "plain deletes, explicit transaction": (PLAIN_DELETES, plan_action_transaction, UNCHANGED),
    "WITH-prefixed deletes, handler exit commits": (WITH_PREFIXED_DELETES, DatabaseHandler, FIRST_DELETE_SAVED),
    "WITH-prefixed deletes, explicit transaction": (WITH_PREFIXED_DELETES, plan_action_transaction, UNCHANGED),
    "default-commit read between deletes, handler exit commits": (
        DEFAULT_COMMIT_READ_BETWEEN_DELETES, DatabaseHandler, FIRST_DELETE_SAVED,
    ),
    "default-commit read between deletes, explicit transaction": (
        DEFAULT_COMMIT_READ_BETWEEN_DELETES, plan_action_transaction, FIRST_DELETE_SAVED,
    ),
    "commit=False read between deletes, handler exit commits": (
        DEFERRED_READ_BETWEEN_DELETES, DatabaseHandler, UNCHANGED,
    ),
    "commit=False read between deletes, explicit transaction": (
        DEFERRED_READ_BETWEEN_DELETES, plan_action_transaction, UNCHANGED,
    ),
    "fetch_one between deletes, handler exit commits": (FETCH_BETWEEN_DELETES, DatabaseHandler, UNCHANGED),
    "deferred DROP TABLE statements, handler exit commits": (DEFERRED_DROPS, DatabaseHandler, FIRST_DROP_SAVED),
    "deferred DROP TABLE statements, explicit transaction": (DEFERRED_DROPS, plan_action_transaction, UNCHANGED),
    "default-commit read before WITH-prefixed deletes, explicit transaction": (
        DEFAULT_COMMIT_READ_BEFORE_WITH_PREFIXED_DELETES, plan_action_transaction, FIRST_DELETE_SAVED,
    ),
    "fetch_one before WITH-prefixed deletes, explicit transaction": (
        FETCH_BEFORE_WITH_PREFIXED_DELETES, plan_action_transaction, UNCHANGED,
    ),
}


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(utils.config.DB_FILE)


def _state() -> State:
    """Return the probe rows and whether the extra table exists, on a fresh connection."""
    connection = _connect()
    try:
        rows = [row[0] for row in connection.execute("SELECT id FROM multi_step_probe ORDER BY id")]
        extra = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'multi_step_probe_extra'"
        ).fetchone()
        return rows, extra is not None
    finally:
        connection.close()


@pytest.fixture
def probe_tables(app) -> Iterator[None]:
    """Two rows, a second table, and a trigger that fails the delete of row 2."""
    connection = _connect()
    try:
        connection.executescript(
            """
            CREATE TABLE multi_step_probe (id INTEGER PRIMARY KEY);
            CREATE TABLE multi_step_probe_extra (id INTEGER PRIMARY KEY);
            INSERT INTO multi_step_probe (id) VALUES (1), (2);
            CREATE TRIGGER multi_step_probe_fail_second BEFORE DELETE ON multi_step_probe
            WHEN OLD.id = 2
            BEGIN SELECT RAISE(ABORT, 'forced second step failure'); END;
            """
        )
        connection.commit()
    finally:
        connection.close()
    yield


pytestmark = pytest.mark.usefixtures("probe_tables")


@pytest.mark.parametrize("case", list(CASES))
def test_scanner_acceptance_beside_runtime_atomicity(case: str):
    seed, manager, expected = CASES[case]
    assert _state() == UNCHANGED

    # The static check accepts every seed here, atomic or not.
    assert scan_sources({"utils/seed.py": seed}).flagged == {}

    namespace: dict[str, Callable[[DatabaseHandler], None]] = {}
    exec(seed, namespace)
    with pytest.raises(sqlite3.Error, match="forced second step failure|no such table"):
        with manager() as db:
            namespace["run"](db)

    after = _state()
    if expected == UNCHANGED:
        assert after == UNCHANGED, "the first step was saved although the second failed"
    else:
        # Known gap: the first step is saved on its own. See the module docstring.
        assert after != UNCHANGED, "this seed is atomic now; update the check's advice and limitations"
        assert after == expected


def test_commit_false_alone_opens_no_transaction_for_with_or_ddl():
    with DatabaseHandler() as db:
        db.execute_query("SELECT 1", commit=False)
        assert db.connection.in_transaction is False
        db.execute_query(
            "WITH doomed AS (SELECT id FROM multi_step_probe WHERE id = 1) "
            "DELETE FROM multi_step_probe WHERE id IN (SELECT id FROM doomed)",
            commit=False,
        )
        assert db.connection.in_transaction is False, "sqlite3 now opens a transaction for a WITH-prefixed write"
        db.execute_query("DROP TABLE multi_step_probe_extra", commit=False)
        assert db.connection.in_transaction is False, "sqlite3 now opens a transaction for DDL"
        # Both are already saved: no commit has run on this handler.
        assert _state() == ([2], False)


@pytest.mark.parametrize("statement", [
    "INSERT INTO multi_step_probe (id) VALUES (3)",
    "UPDATE multi_step_probe SET id = 3 WHERE id = 1",
    "DELETE FROM multi_step_probe WHERE id = 1",
    "REPLACE INTO multi_step_probe (id) VALUES (3)",
])
def test_commit_false_on_a_plain_write_opens_a_transaction(statement: str):
    with DatabaseHandler() as db:
        db.execute_query(statement, commit=False)
        assert db.connection.in_transaction is True
        assert _state() == ([1, 2], True), "the deferred write is visible before any commit"
        db.connection.rollback()
    assert _state() == ([1, 2], True)


@pytest.mark.parametrize("manager", [DatabaseHandler, plan_action_transaction])
def test_an_error_caught_inside_the_block_lets_the_exit_commit_the_first_write(manager: Manager):
    with manager() as db:
        db.execute_query("DELETE FROM multi_step_probe WHERE id = 1", commit=False)
        with pytest.raises(sqlite3.IntegrityError, match="forced second step failure"):
            db.execute_query("DELETE FROM multi_step_probe WHERE id = 2", commit=False)
    # The block ended cleanly, so its exit committed the delete that succeeded.
    assert _state() == FIRST_DELETE_SAVED


def test_a_default_commit_read_ends_an_explicit_transaction():
    with plan_action_transaction() as db:
        db.execute_query("DELETE FROM multi_step_probe WHERE id = 1", commit=False)
        assert _state() == ([1, 2], True)
        db.execute_query("SELECT 1")
        # The read committed the delete and closed the reserved transaction.
        assert db.connection.in_transaction is False
        assert _state() == ([2], True)
