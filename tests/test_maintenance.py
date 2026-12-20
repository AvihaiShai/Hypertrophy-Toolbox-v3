"""
Tests for utils/maintenance.py - Database maintenance and normalization.
"""

import contextlib
import importlib
import json
import os
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch, MagicMock

import pytest

import utils.config
import utils.maintenance
from utils.maintenance import (
    _exec_many,
    _normalize_existing_rows,
    normalize_and_rebuild_eim,
    NORMALIZE_SQL,
    REBUILD_EIM_SQL,
)


class _RecordingClock:
    """Stand-in for the ``time`` module inside ``utils.maintenance``.

    That module uses ``time`` for exactly one thing — the retry backoff in
    ``_exec_many`` — so replacing the module-level name records the schedule
    instead of sleeping through it. The two locked-retry tests below drive a
    ``MagicMock`` database, so every second they spent was real wall clock for
    no coverage.

    Swapping the name is deliberate in preference to patching ``time.sleep``,
    which would reach every other module for the duration of the test.
    """

    def __init__(self) -> None:
        self.slept: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)


class TestNormalizeSqlConstants:
    """Tests for SQL statement constants."""

    def test_normalize_sql_defined(self):
        """NORMALIZE_SQL should contain normalization statements."""
        assert len(NORMALIZE_SQL) > 0
        for sql in NORMALIZE_SQL:
            assert "UPDATE exercises" in sql
            assert "advanced_isolated_muscles" in sql

    def test_rebuild_eim_sql_defined(self):
        """REBUILD_EIM_SQL should contain rebuild statements."""
        assert len(REBUILD_EIM_SQL) > 0
        # Should include delete, insert, and index creation
        combined = " ".join(REBUILD_EIM_SQL)
        assert "DELETE FROM exercise_isolated_muscles" in combined
        assert "INSERT INTO exercise_isolated_muscles" in combined
        assert "CREATE" in combined and "INDEX" in combined


class TestExecMany:
    """Tests for _exec_many function."""

    def test_executes_all_statements(self):
        """Should execute all statements."""
        mock_db = MagicMock()
        statements = ["SELECT 1", "SELECT 2", "SELECT 3"]
        
        _exec_many(mock_db, statements)
        
        assert mock_db.execute_query.call_count == 3
        mock_db.connection.commit.assert_called_once()

    def test_uses_transaction(self):
        """Should commit after all statements."""
        mock_db = MagicMock()
        statements = ["SELECT 1", "SELECT 2"]
        
        _exec_many(mock_db, statements)
        
        # execute_query called with commit=False
        for call_args in mock_db.execute_query.call_args_list:
            assert call_args[1].get('commit') is False
        # Single commit at the end
        mock_db.connection.commit.assert_called_once()

    def test_rollback_on_error(self):
        """Should rollback on non-locked error."""
        mock_db = MagicMock()
        mock_db.execute_query.side_effect = Exception("Some error")
        
        with pytest.raises(Exception):
            _exec_many(mock_db, ["SELECT 1"])
        
        mock_db.connection.rollback.assert_called()

    def test_retries_on_database_locked(self, monkeypatch):
        """Should retry up to 5 times on database locked error."""
        clock = _RecordingClock()
        monkeypatch.setattr(utils.maintenance, "time", clock)
        mock_db = MagicMock()
        locked_error = sqlite3.OperationalError("database is locked")
        # Fail 3 times, then succeed
        mock_db.execute_query.side_effect = [
            locked_error,
            locked_error,
            locked_error,
            None,  # Success
        ]

        _exec_many(mock_db, ["SELECT 1"])

        # Should have tried 4 times (3 failures + 1 success)
        assert mock_db.execute_query.call_count == 4
        # The backoff schedule used to be spent, not asserted. Pin it.
        assert clock.slept == [0.5, 1.0, 1.5]

    def test_raises_after_max_retries_on_locked(self, monkeypatch):
        """Should raise after 5 retry attempts on locked database."""
        clock = _RecordingClock()
        monkeypatch.setattr(utils.maintenance, "time", clock)
        mock_db = MagicMock()
        locked_error = sqlite3.OperationalError("database is locked")
        mock_db.execute_query.side_effect = locked_error

        with pytest.raises(sqlite3.OperationalError):
            _exec_many(mock_db, ["SELECT 1"])

        # Should have tried 5 times
        assert mock_db.execute_query.call_count == 5
        mock_db.connection.rollback.assert_called()
        # Four backoffs precede the fifth and final attempt, which re-raises.
        assert clock.slept == [0.5, 1.0, 1.5, 2.0]

    def test_handles_empty_statements(self):
        """Should handle empty statement list."""
        mock_db = MagicMock()
        
        _exec_many(mock_db, [])
        
        mock_db.execute_query.assert_not_called()
        mock_db.connection.commit.assert_called_once()


class TestNormalizeExistingRows:
    """Tests for _normalize_existing_rows function."""

    @patch('utils.maintenance.normalize_advanced_muscles')
    def test_normalizes_rows(self, mock_normalize):
        """Should normalize advanced_isolated_muscles values."""
        mock_db = MagicMock()
        mock_db.fetch_all.return_value = [
            {"rid": 1, "advanced_isolated_muscles": "bicep; tricep"},
            {"rid": 2, "advanced_isolated_muscles": "chest"},
        ]
        mock_normalize.side_effect = [
            ["bicep", "tricep"],  # Normalized version
            ["chest"],
        ]
        
        _normalize_existing_rows(mock_db)
        
        mock_db.fetch_all.assert_called_once()
        assert mock_normalize.call_count == 2

    @patch('utils.maintenance.normalize_advanced_muscles')
    def test_updates_only_changed_rows(self, mock_normalize):
        """Should only update rows that changed."""
        mock_db = MagicMock()
        mock_db.fetch_all.return_value = [
            {"rid": 1, "advanced_isolated_muscles": "bicep, tricep"},  # Already normalized
            {"rid": 2, "advanced_isolated_muscles": "chest; back"},  # Needs normalizing
        ]
        mock_normalize.side_effect = [
            ["bicep", "tricep"],  # Same as input (comma-separated)
            ["chest", "back"],  # Different from input (had semicolons)
        ]
        
        _normalize_existing_rows(mock_db)
        
        # executemany should be called with updates
        mock_db.executemany.assert_called()

    @patch('utils.maintenance.normalize_advanced_muscles')
    def test_handles_null_values(self, mock_normalize):
        """Should handle null advanced_isolated_muscles."""
        mock_db = MagicMock()
        mock_db.fetch_all.return_value = [
            {"rid": 1, "advanced_isolated_muscles": None},
        ]
        mock_normalize.return_value = []
        
        _normalize_existing_rows(mock_db)
        
        # Should not raise


REPO_ROOT = Path(__file__).resolve().parents[1]
REFUSAL = (
    "Manual isolated-muscle rebuild is disabled because it can discard saved "
    "muscle labels and associations. No database changes were made."
)
USAGE = "Usage: python -m utils.maintenance normalize_and_rebuild_eim"
COMMAND = "normalize_and_rebuild_eim"
_REAL_CONNECT = sqlite3.connect
_SIDECARS = ("-journal", "-wal", "-shm")

# Runs in a fresh interpreter. The connection guard is installed before any
# application module loads; `attempts` is recorded whatever the outcome.
_CHILD = r'''
import importlib, json, os, sqlite3, sys

cfg = json.loads(sys.argv[1])
attempts = []
real_connect = sqlite3.connect


class ConnectionBlocked(RuntimeError):
    pass


def guard(*args, **kwargs):
    attempts.append(repr(args[:1]))
    if cfg["passthrough"]:
        return real_connect(*args, **kwargs)
    raise ConnectionBlocked("sqlite3 connection blocked by test guard")


for owner in (sqlite3, sys.modules.get("sqlite3.dbapi2"), importlib.import_module("_sqlite3")):
    if owner is not None:
        owner.connect = guard


def existing():
    found = []
    for root in cfg["watch_dirs"]:
        if os.path.exists(root):
            found.append(root)
            for parent, dirs, files in os.walk(root):
                found.extend(os.path.join(parent, name) for name in dirs + files)
    found.extend(p for p in cfg["watch_files"] if os.path.exists(p) and p not in found)
    return sorted(found)


def describe(exc):
    return {
        "kind": "raised",
        "type": type(exc).__module__ + "." + type(exc).__qualname__,
        "is_exception": isinstance(exc, Exception),
        "is_sqlite_error": isinstance(exc, sqlite3.Error),
        "message": str(exc),
    }


report = {"attempts": attempts}
try:
    if cfg["mode"] == "call":
        import utils.maintenance as maintenance

        report["after_import"] = existing()
        try:
            maintenance.normalize_and_rebuild_eim()
            report["outcome"] = {"kind": "returned"}
        except BaseException as exc:
            report["outcome"] = describe(exc)
        report["after_call"] = existing()
    else:
        import runpy

        sys.argv = ["-m", *cfg["argv"]]
        try:
            runpy.run_module("utils.maintenance", run_name="__main__", alter_sys=True)
            report["outcome"] = {"kind": "returned"}
        except SystemExit as exc:
            code = exc.code
            report["outcome"] = {
                "kind": "exit",
                "code": code if code is None or isinstance(code, int) else str(code),
            }
            raise
        except BaseException as exc:
            report["outcome"] = describe(exc)
            raise
finally:
    with open(cfg["report"], "w", encoding="utf-8") as handle:
        json.dump(report, handle)
'''


@dataclass
class _Targets:
    """Initially absent DB_FILE and HT_RUNTIME_DIR for one subprocess."""

    db_file: Path
    runtime_dir: Path
    watch_dirs: list[Path]

    def watch_files(self) -> list[Path]:
        return [self.db_file] + [Path(f"{self.db_file}{s}") for s in _SIDECARS]

    def existing(self) -> list[str]:
        found: list[str] = []
        for root in self.watch_dirs:
            if root.exists():
                found.append(str(root))
                found.extend(str(p) for p in root.rglob("*"))
        found.extend(str(p) for p in self.watch_files() if p.exists() and str(p) not in found)
        return sorted(found)


def _fresh_targets(tmp_path: Path) -> _Targets:
    db_file = tmp_path / "db" / "database.db"
    runtime_dir = tmp_path / "runtime"
    targets = _Targets(db_file, runtime_dir, [db_file.parent, runtime_dir])
    assert targets.existing() == []
    return targets


def _populated_targets(tmp_path: Path, db_file: Path) -> _Targets:
    runtime_dir = tmp_path / "runtime"
    targets = _Targets(db_file, runtime_dir, [runtime_dir])
    assert targets.existing() == [str(db_file)]
    return targets


def _child_env(targets: _Targets) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONSAFEPATH",)}
    env["DB_FILE"] = str(targets.db_file)
    env["HT_RUNTIME_DIR"] = str(targets.runtime_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(args: list[str], targets: _Targets) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=REPO_ROOT,
        env=_child_env(targets),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )


def _run_instrumented(
    tmp_path: Path,
    targets: _Targets,
    *,
    mode: str,
    argv: list[str] | None = None,
    passthrough: bool = False,
    tag: str = "report",
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    report_path = tmp_path / f"{tag}.json"
    cfg = {
        "mode": mode,
        "argv": argv or [],
        "passthrough": passthrough,
        "report": str(report_path),
        "watch_dirs": [str(p) for p in targets.watch_dirs],
        "watch_files": [str(p) for p in targets.watch_files()],
    }
    proc = _run(["-c", _CHILD, json.dumps(cfg)], targets)
    assert report_path.exists(), f"child wrote no report\nstderr:\n{proc.stderr}"
    return proc, json.loads(report_path.read_text(encoding="utf-8"))


class TestColdProcessDirectCall:
    """Regression case: cold import, then the callable, in a fresh process."""

    def test_import_creates_no_runtime_files(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _, report = _run_instrumented(tmp_path, targets, mode="call")
        assert report["after_import"] == []

    def test_call_raises_exact_refusal(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _, report = _run_instrumented(tmp_path, targets, mode="call")
        outcome = report["outcome"]
        assert outcome["kind"] == "raised", outcome
        assert outcome["is_exception"] is True, outcome
        assert outcome["is_sqlite_error"] is False, outcome
        assert outcome["message"] == REFUSAL

    def test_call_attempts_no_sqlite_connection(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _, report = _run_instrumented(tmp_path, targets, mode="call")
        assert report["attempts"] == []

    def test_call_creates_no_runtime_files(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _, report = _run_instrumented(tmp_path, targets, mode="call")
        assert report["after_call"] == []
        assert targets.existing() == []


class TestInstrumentedCliDispatch:
    """Regression case: the __main__ dispatch under a connection guard."""

    def test_dispatch_attempts_no_sqlite_connection(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _, report = _run_instrumented(tmp_path, targets, mode="dispatch", argv=[COMMAND])
        assert report["attempts"] == []

    def test_dispatch_exits_with_refusal(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        proc, report = _run_instrumented(tmp_path, targets, mode="dispatch", argv=[COMMAND])
        assert report["outcome"]["kind"] == "exit", report["outcome"]
        assert proc.returncode != 0
        assert REFUSAL in proc.stderr
        assert "Traceback" not in proc.stderr

    def test_dispatch_creates_no_runtime_files(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _run_instrumented(tmp_path, targets, mode="dispatch", argv=[COMMAND])
        assert targets.existing() == []


class TestLiteralCli:
    """Regression case: `python -m utils.maintenance normalize_and_rebuild_eim`."""

    def test_prints_exact_refusal_and_exits_nonzero(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        proc = _run(["-m", "utils.maintenance", COMMAND], targets)
        assert proc.returncode != 0
        assert proc.stderr.strip() == REFUSAL
        assert proc.stdout == ""

    def test_creates_no_runtime_files(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _run(["-m", "utils.maintenance", COMMAND], targets)
        assert targets.existing() == []


class TestNoArgumentCli:
    """Regression case: the no-argument CLI still shows usage."""

    def test_shows_usage(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        proc = _run(["-m", "utils.maintenance"], targets)
        assert USAGE in proc.stdout + proc.stderr

    def test_creates_no_runtime_files(self, tmp_path):
        targets = _fresh_targets(tmp_path)
        _run(["-m", "utils.maintenance"], targets)
        assert targets.existing() == []


# Sorted by key. Mixed separators, spacing and case, plus an unknown token.
_SEED_EXERCISES: list[tuple[str, str | None]] = [
    ("Barbell Bench Press", "Sternal Pectoralis; triceps-long-head,  Zorvex Fibers"),
    ("Cable Lateral Raise", "lateral-deltoid"),
    ("Front Plank", None),
]
# Sorted. anterior-deltoid and rectus-abdominis appear in no text.
_SEED_PAIRS: list[tuple[str, str]] = [
    ("Barbell Bench Press", "anterior-deltoid"),
    ("Barbell Bench Press", "triceps-long-head"),
    ("Cable Lateral Raise", "lateral-deltoid"),
    ("Front Plank", "rectus-abdominis"),
]


def _populate(db_file: Path) -> Path:
    from utils.db_initializer import EXERCISE_ISOLATED_MUSCLES_DDL

    connection = _REAL_CONNECT(db_file)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "CREATE TABLE exercises ("
            "exercise_name TEXT PRIMARY KEY, advanced_isolated_muscles TEXT)"
        )
        connection.execute(EXERCISE_ISOLATED_MUSCLES_DDL)
        connection.executemany("INSERT INTO exercises VALUES (?, ?)", _SEED_EXERCISES)
        connection.executemany(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
            _SEED_PAIRS,
        )
        connection.commit()
    finally:
        connection.close()
    return db_file


def _snapshot(db_file: Path) -> dict[str, list[Any]]:
    connection = _REAL_CONNECT(db_file)
    try:
        return {
            "exercises": connection.execute(
                "SELECT exercise_name, advanced_isolated_muscles "
                "FROM exercises ORDER BY exercise_name"
            ).fetchall(),
            "pairs": connection.execute(
                "SELECT exercise_name, muscle FROM exercise_isolated_muscles "
                "ORDER BY exercise_name, muscle"
            ).fetchall(),
            "schema": connection.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
            ).fetchall(),
        }
    finally:
        connection.close()


@contextlib.contextmanager
def _recorded_connections() -> Iterator[list[object]]:
    """Record, then allow, every sqlite3 connection opened inside the block."""
    attempts: list[object] = []

    def recorder(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        attempts.append(args[:1])
        return _REAL_CONNECT(*args, **kwargs)

    owners = [sqlite3, sys.modules.get("sqlite3.dbapi2"), importlib.import_module("_sqlite3")]
    with pytest.MonkeyPatch.context() as mp:
        for owner in owners:
            if owner is not None:
                mp.setattr(owner, "connect", recorder)
        yield attempts


def _assert_preserved(db_file: Path, before: dict[str, list[Any]], attempt: str) -> None:
    after = _snapshot(db_file)
    assert after["exercises"] == before["exercises"], f"{attempt} changed muscle text"
    assert after["pairs"] == before["pairs"], f"{attempt} changed saved pairs"
    assert after["schema"] == before["schema"], f"{attempt} changed the schema"


def _assert_refusal(raised: BaseException | None) -> None:
    assert raised is not None, "normalize_and_rebuild_eim() returned without refusing"
    assert isinstance(raised, Exception)
    assert not isinstance(raised, sqlite3.Error), repr(raised)
    assert str(raised) == REFUSAL


class TestPopulatedDatabasePreserved:
    """Regression case: refusal and retry leave saved text and pairs intact."""

    def test_direct_call_refusal_and_retry_preserve_values(self, tmp_path, monkeypatch):
        db_file = _populate(tmp_path / "populated.db")
        before = _snapshot(db_file)
        assert before["exercises"] == _SEED_EXERCISES
        assert before["pairs"] == _SEED_PAIRS
        monkeypatch.setattr(utils.config, "DB_FILE", str(db_file))

        for attempt in ("refusal", "retry"):
            raised: Exception | None = None
            with _recorded_connections() as attempts:
                try:
                    normalize_and_rebuild_eim()
                except Exception as exc:
                    raised = exc
            _assert_preserved(db_file, before, attempt)
            assert attempts == [], f"{attempt} attempted a connection"
            _assert_refusal(raised)

    def test_cli_refusal_and_retry_preserve_values(self, tmp_path):
        db_file = _populate(tmp_path / "populated.db")
        before = _snapshot(db_file)
        assert before["exercises"] == _SEED_EXERCISES
        assert before["pairs"] == _SEED_PAIRS
        targets = _populated_targets(tmp_path, db_file)

        for attempt in ("refusal", "retry"):
            proc, report = _run_instrumented(
                tmp_path, targets, mode="dispatch", argv=[COMMAND],
                passthrough=True, tag=attempt,
            )
            _assert_preserved(db_file, before, attempt)
            assert report["attempts"] == [], f"{attempt} attempted a connection"
            assert proc.returncode != 0
            assert REFUSAL in proc.stderr
            assert targets.existing() == [str(db_file)]


class TestRebuildEimSqlLogic:
    """Tests for the REBUILD_EIM_SQL logic."""

    def test_delete_statement_present(self):
        """First statement should delete existing mappings."""
        assert REBUILD_EIM_SQL[0] == "DELETE FROM exercise_isolated_muscles;"

    def test_cte_splits_muscles_correctly(self):
        """CTE should handle comma and semicolon separation."""
        insert_sql = REBUILD_EIM_SQL[1]
        assert "WITH RECURSIVE" in insert_sql
        assert "REPLACE" in insert_sql  # Handles semicolons
        assert "TRIM" in insert_sql  # Trims whitespace
        assert "LOWER" in insert_sql  # Lowercases values

    def test_index_creation_statements(self):
        """Should have index creation statements."""
        index_statements = [s for s in REBUILD_EIM_SQL if "CREATE" in s and "INDEX" in s]
        assert len(index_statements) >= 2  # At least unique and regular index


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_exec_many_with_generator(self):
        """Should work with generator input."""
        mock_db = MagicMock()
        
        def gen_statements():
            yield "SELECT 1"
            yield "SELECT 2"
        
        _exec_many(mock_db, gen_statements())
        
        assert mock_db.execute_query.call_count == 2

    @patch('utils.maintenance.normalize_advanced_muscles')
    def test_normalize_handles_empty_db(self, mock_normalize):
        """Should handle empty exercises table."""
        mock_db = MagicMock()
        mock_db.fetch_all.return_value = []
        
        _normalize_existing_rows(mock_db)
        
        mock_normalize.assert_not_called()
        mock_db.executemany.assert_not_called()
