"""Contracts for ``utils/runtime_init.py``: the one guarded runtime initialization.

The startup steps preserve their order and fresh-seed skip
(``https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/app_factory/PLANNING.md`` Plan v2 §V6). The guard makes the
same key a no-op; a different key raises, a failure leaves the guard unset,
``TESTING=1`` without a path refuses, and only tests may reset it.

In-process tests mock the steps by patching the names ``utils.runtime_init``
imports. Anything that needs real files runs in a fresh interpreter on a
scratch tree, because the guard is process-global.
"""
from __future__ import annotations

import ast
import dataclasses
import os
import re
import shutil
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

import utils.auto_backup as auto_backup
import utils.config
import utils.runtime_init as runtime_init
import utils.runtime_migration as runtime_migration
from utils.catalog_seed import bootstrap_runtime_database
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from tests.app_factory_support import (
    OUTCOME_PROBE,
    Call,
    install_runtime_steps as _install_steps,
    probe_env as _probe_env,
    run_probe,
    run_python as _run_python,
    stage_probe_installation,
)

ROOT = Path(__file__).resolve().parents[1]

MIGRATION_ACTIONS = (
    "explicit-override",
    "same-path",
    "already-present",
    "no-legacy",
    "migrated",
    "failed",
)
OUTCOME_FIELDS = {
    "database_path",
    "migration_action",
    "seeded",
    "snapshot_path",
    "already_initialized",
}
_ISOLATED_ENV = ("DB_FILE", "HT_RUNTIME_DIR", "TESTING")


@pytest.fixture(autouse=True)
def isolated_runtime_init(monkeypatch, tmp_path):
    """Every test starts with an unset guard and a scratch runtime root.

    The guard and ``utils.config.DB_FILE`` are process-global, so a leak from
    here would change what every later module in this worker initializes.
    Teardown therefore proves the restore instead of trusting it.
    """
    saved_attribute = utils.config.DB_FILE
    saved_env = {name: os.environ.get(name) for name in _ISOLATED_ENV}

    monkeypatch.setattr(utils.config, "DB_FILE", str(tmp_path / "sentinel.db"))
    monkeypatch.delenv("DB_FILE", raising=False)
    monkeypatch.setenv("HT_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setenv("TESTING", "1")
    runtime_init._reset_for_tests()
    yield
    runtime_init._reset_for_tests()
    monkeypatch.undo()

    assert utils.config.DB_FILE == saved_attribute
    assert {name: os.environ.get(name) for name in _ISOLATED_ENV} == saved_env


def _names(calls: list[Call]) -> list[str]:
    return [call[0] for call in calls]


def _sequence(*values: object) -> Callable[[], object]:
    """A step result that yields ``values`` in turn; exceptions are raised."""
    remaining = list(values)

    def result() -> object:
        value = remaining.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value
    return result


def _snapshots(directory: Path) -> list[Path]:
    return sorted((directory / "auto_backup").glob("database_*.db"))


# --- AC2: outcome and boundary -------------------------------------------------


@pytest.mark.parametrize("action", MIGRATION_ACTIONS)
def test_outcome_fields(monkeypatch, tmp_path, action):
    """Every migration action reaches the outcome unchanged.

    The database already exists for each case, so the real seed bootstrap
    declines -- the ``failed`` case's legacy file in particular, which is why a
    failed migration never seeds over real data.
    """
    database = tmp_path / ("legacy.db" if action == "failed" else "database.db")
    database.write_bytes(b"")
    snapshot = tmp_path / "auto_backup" / "database_20260101_000000.db"
    _install_steps(
        monkeypatch, database, action=action,
        overrides={"create_startup_backup": lambda: snapshot},
    )
    monkeypatch.setattr(
        runtime_init, "bootstrap_runtime_database", bootstrap_runtime_database
    )
    monkeypatch.delenv("TESTING")

    if action == "explicit-override":
        outcome = runtime_init.init_runtime(db_file=str(database))
    else:
        outcome = runtime_init.init_runtime()

    assert {field.name for field in dataclasses.fields(outcome)} == OUTCOME_FIELDS
    assert outcome.database_path == database
    assert outcome.migration_action == action
    assert outcome.seeded is False
    assert outcome.snapshot_path == snapshot
    assert outcome.already_initialized is False
    assert utils.config.DB_FILE == str(database)


def test_module_imports_no_routes_or_app():
    tree = ast.parse((ROOT / "utils" / "runtime_init.py").read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)

    forbidden = {name for name in imported if name.split(".")[0] in ("app", "app_launcher", "routes")}
    assert not forbidden, f"utils/runtime_init.py imports {sorted(forbidden)}"


def test_importing_runtime_init_loads_no_app_or_routes(tmp_path):
    """The AST test misses transitive imports; a fresh interpreter does not.

    ``flask`` may load transitively (``utils/logger.py`` imports it), so only
    the application layers are checked.
    """
    probe = """
import json, sys
import utils.runtime_init
print(json.dumps({"application_imports": sorted(
    name for name in sys.modules
    if name in ("app", "app_launcher", "routes") or name.startswith("routes.")
)}))
"""
    report = run_probe(
        tmp_path, probe, env=_probe_env(
            HT_RUNTIME_DIR=str(tmp_path / "rt"), DB_FILE=str(tmp_path / "database.db"),
        ),
    )

    assert report["application_imports"] == []


# --- AC3: the guard ------------------------------------------------------------


@pytest.mark.parametrize("second_call", ["same-argument", "path-object", "env-db-file"])
def test_same_key_is_a_noop(monkeypatch, tmp_path, second_call):
    database = tmp_path / "database.db"
    snapshot = tmp_path / "auto_backup" / "database_20260101_000000.db"
    calls = _install_steps(
        monkeypatch, database, overrides={"create_startup_backup": lambda: snapshot}
    )
    first = runtime_init.init_runtime(db_file=str(database))
    steps_after_first = len(calls)

    if second_call == "same-argument":
        again = runtime_init.init_runtime(db_file=str(database))
    elif second_call == "path-object":
        again = runtime_init.init_runtime(db_file=database)
    else:
        monkeypatch.setenv("DB_FILE", str(database))
        again = runtime_init.init_runtime()

    assert again.already_initialized is True
    assert dataclasses.replace(again, already_initialized=False) == first
    assert len(calls) == steps_after_first, "a no-op re-ran a step"


def test_different_database_raises_and_changes_nothing(monkeypatch, tmp_path):
    first, other = tmp_path / "first.db", tmp_path / "other.db"
    calls = _install_steps(monkeypatch, first)
    runtime_init.init_runtime(db_file=str(first))
    steps_after_first = len(calls)

    with pytest.raises(RuntimeError):
        runtime_init.init_runtime(db_file=str(other))

    assert len(calls) == steps_after_first
    assert utils.config.DB_FILE == str(first)
    assert not other.exists()


def test_different_runtime_root_raises(monkeypatch, tmp_path):
    database = tmp_path / "database.db"
    calls = _install_steps(monkeypatch, database)
    runtime_init.init_runtime(db_file=str(database))
    steps_after_first = len(calls)

    monkeypatch.setenv("HT_RUNTIME_DIR", str(tmp_path / "rt2"))
    with pytest.raises(RuntimeError):
        runtime_init.init_runtime(db_file=str(database))

    assert len(calls) == steps_after_first
    assert utils.config.DB_FILE == str(database)


def test_failed_call_leaves_guard_unset(monkeypatch, tmp_path):
    database = tmp_path / "database.db"
    calls = _install_steps(
        monkeypatch, database,
        overrides={"run_all_initializers": _sequence(RuntimeError("schema"), None)},
    )

    with pytest.raises(RuntimeError, match="schema"):
        runtime_init.init_runtime(db_file=str(database))
    retried = runtime_init.init_runtime(db_file=str(database))

    assert retried.already_initialized is False
    assert _names(calls).count("prepare_runtime_database") == 2
    assert _names(calls).count("run_all_initializers") == 2


def test_migration_exception_propagates_and_leaves_guard_unset(monkeypatch, tmp_path):
    """A failure inside the real migration reaches the caller [AR-4].

    ``copy_legacy_backups()`` runs after the verified copy is published, so
    its exception escapes ``prepare_runtime_database()`` even though that
    function's docstring says it never raises (GA-8). The retry then finds the
    published database and proceeds.
    """
    target = tmp_path / "rt" / "data" / "database.db"
    legacy = tmp_path / "legacy.db"
    with sqlite3.connect(legacy) as connection:
        connection.execute("CREATE TABLE marker (id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO marker DEFAULT VALUES")
    connection.close()

    monkeypatch.delenv("TESTING")
    monkeypatch.setattr(runtime_migration, "runtime_database_path", lambda: target)
    monkeypatch.setattr(runtime_migration, "legacy_database_path", lambda: legacy)

    def copy_fails() -> int:
        raise OSError("backup copy failed")

    monkeypatch.setattr(runtime_migration, "copy_legacy_backups", copy_fails)
    calls = _install_steps(monkeypatch, target)
    monkeypatch.setattr(
        runtime_init, "prepare_runtime_database", runtime_migration.prepare_runtime_database
    )
    sentinel = utils.config.DB_FILE

    with pytest.raises(OSError, match="backup copy failed"):
        runtime_init.init_runtime()
    assert calls == []
    assert utils.config.DB_FILE == sentinel
    assert target.is_file(), "the migration did not publish before the exception"

    monkeypatch.setattr(runtime_migration, "copy_legacy_backups", lambda: 0)
    retried = runtime_init.init_runtime()

    assert retried.already_initialized is False
    assert retried.migration_action == "already-present"
    assert retried.database_path == target
    assert _names(calls)[0] == "bootstrap_runtime_database"


def test_retry_after_seed_skips_upgrade_and_backup(monkeypatch, tmp_path):
    """The first attempt seeded and then failed; the retry sees an existing file
    but must still treat it as a fresh seed (4c)."""
    database = tmp_path / "database.db"
    calls = _install_steps(
        monkeypatch, database,
        overrides={
            "bootstrap_runtime_database": _sequence(True, False),
            "run_all_initializers": _sequence(RuntimeError("schema"), None),
        },
    )

    with pytest.raises(RuntimeError, match="schema"):
        runtime_init.init_runtime(db_file=str(database))
    retried = runtime_init.init_runtime(db_file=str(database))

    assert retried.seeded is True
    assert retried.snapshot_path is None
    assert "prepare_schema_upgrade" not in _names(calls)
    assert "upgrade_catalog_from_seed" not in _names(calls)
    assert "create_startup_backup" not in _names(calls)


def test_testing_without_path_refuses_before_any_step(monkeypatch, tmp_path):
    database = tmp_path / "database.db"
    calls = _install_steps(monkeypatch, database)
    sentinel = utils.config.DB_FILE

    with pytest.raises(RuntimeError, match="unset TESTING"):
        runtime_init.init_runtime()

    assert calls == []
    assert utils.config.DB_FILE == sentinel
    assert not (tmp_path / "rt").exists()

    # An environment DB_FILE is an explicit path, so the same call now runs.
    monkeypatch.setenv("DB_FILE", str(database))
    assert runtime_init.init_runtime().already_initialized is False
    assert _names(calls)[0] == "prepare_runtime_database"


def test_reset_allows_a_different_key(monkeypatch, tmp_path):
    first, other = tmp_path / "first.db", tmp_path / "other.db"
    _install_steps(monkeypatch, first)
    runtime_init.init_runtime(db_file=str(first))

    runtime_init._reset_for_tests()
    _install_steps(monkeypatch, other)
    outcome = runtime_init.init_runtime(db_file=str(other))

    assert outcome.already_initialized is False
    assert utils.config.DB_FILE == str(other)


def test_reset_is_never_referenced_by_production_code():
    candidates = [ROOT / "app.py", ROOT / "app_launcher.py"]
    for package in ("utils", "routes", "scripts"):
        candidates.extend(sorted((ROOT / package).rglob("*.py")))
    scanned = [path for path in candidates if path != ROOT / "utils" / "runtime_init.py"]
    assert ROOT / "app.py" in scanned and len(scanned) > 50, "the scan found nothing to check"

    offenders = [
        path.relative_to(ROOT).as_posix() for path in scanned
        if "_reset_for_tests" in path.read_text(encoding="utf-8", errors="replace")
    ]
    assert offenders == []


SNAPSHOT_PROBE = """
import json, sys
from utils.runtime_init import init_runtime
first = init_runtime(db_file=sys.argv[2])
second = init_runtime(db_file=sys.argv[2])
print(json.dumps({
    "first": None if first.snapshot_path is None else str(first.snapshot_path),
    "second": None if second.snapshot_path is None else str(second.snapshot_path),
    "second_already_initialized": second.already_initialized,
}))
"""


def test_second_call_takes_no_second_snapshot_subprocess(tmp_path):
    """Outside TESTING a real snapshot is taken, so a repeat would be visible.

    The copy carries one plan row, because startup takes no snapshot of a
    database without user data.
    """
    database = tmp_path / "database.db"
    installation = stage_probe_installation(tmp_path)
    shutil.copyfile(installation / "data" / "catalog.seed.db", database)
    connection = sqlite3.connect(database)
    with connection:
        connection.execute(
            "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, "
            "max_rep_range, weight) SELECT 'Workout A', exercise_name, 3, 6, 8, 50.0 "
            "FROM exercises ORDER BY exercise_name LIMIT 1"
        )
    connection.close()

    report = run_probe(
        tmp_path, SNAPSHOT_PROBE, str(database),
        env=_probe_env(HT_RUNTIME_DIR=str(tmp_path / "rt")),
        installation=installation,
    )

    snapshots = _snapshots(tmp_path)
    assert len(snapshots) == 1, snapshots
    assert report["first"] is not None and Path(report["first"]).resolve() == snapshots[0].resolve()
    assert report["second_already_initialized"] is True
    assert report["second"] == report["first"]


def test_corrupt_database_is_quarantined_and_every_snapshot_survives(tmp_path):
    """End to end, through the real recovery in a fresh interpreter.

    The damaged file is renamed beside the database, the catalog upgrade refills
    the fresh one past the exercise-count guard, and the startup snapshot is
    then skipped for want of user data, so none of the seven pre-corruption
    snapshots is rotated out. The notice helper names the file recovery made.
    """
    database = tmp_path / "database.db"
    damaged = b"not a sqlite database" * 100
    database.write_bytes(damaged)
    backup_dir = tmp_path / "auto_backup"
    backup_dir.mkdir()
    for day in range(1, auto_backup.AUTO_BACKUP_KEEP + 1):
        snapshot = backup_dir / f"database_202001{day:02d}_000000.db"
        snapshot.write_bytes(b"pre-corruption snapshot")
        aged = datetime(2020, 1, day).timestamp()
        os.utime(snapshot, (aged, aged))
    before = sorted(path.name for path in backup_dir.iterdir())

    report = run_probe(
        tmp_path, OUTCOME_PROBE, "", str(database),
        env=_probe_env(HT_RUNTIME_DIR=str(tmp_path / "rt")),
    )

    quarantined = sorted(tmp_path.glob("database.db.corrupted_*"))
    assert len(quarantined) == 1, quarantined
    assert re.fullmatch(r"database\.db\.corrupted_\d{8}_\d{6}", quarantined[0].name)
    assert quarantined[0].read_bytes() == damaged
    assert report["seeded"] is False
    assert report["snapshot_path"] is None
    assert sorted(path.name for path in backup_dir.iterdir()) == before

    with sqlite3.connect(database) as connection:
        exercises = connection.execute("SELECT COUNT(*) FROM exercises").fetchone()[0]
    connection.close()
    # Without this the old exercise-count guard would explain the skip on its own.
    assert exercises >= auto_backup.MIN_EXERCISES_TO_BACKUP

    notice = auto_backup.describe_quarantine(database)
    assert notice is not None
    assert notice["filename"] == quarantined[0].name
    assert notice["snapshot_count"] == auto_backup.AUTO_BACKUP_KEEP


# --- AC5b / AC5d ---------------------------------------------------------------


def test_explicit_argument_wins(monkeypatch, tmp_path):
    """The argument beats an environment ``DB_FILE`` through the real migration
    decision; the later steps all see the argument."""
    explicit, from_env = tmp_path / "explicit.db", tmp_path / "from_env.db"
    monkeypatch.setenv("DB_FILE", str(from_env))
    calls = _install_steps(monkeypatch, explicit)
    monkeypatch.setattr(
        runtime_init, "prepare_runtime_database", runtime_migration.prepare_runtime_database
    )

    outcome = runtime_init.init_runtime(db_file=str(explicit))

    assert outcome.migration_action == "explicit-override"
    assert outcome.database_path == explicit
    assert utils.config.DB_FILE == str(explicit)
    assert calls and all(call[3] == str(explicit) for call in calls)
    assert not from_env.exists()


def test_empty_db_file_refuses_before_any_step(monkeypatch, tmp_path):
    """An empty argument cannot silently fall back to the environment (D-6)."""
    database = tmp_path / "database.db"
    monkeypatch.setenv("DB_FILE", str(database))
    calls = _install_steps(monkeypatch, database)
    sentinel = utils.config.DB_FILE

    with pytest.raises(ValueError, match="db_file must be a non-empty path or None"):
        runtime_init.init_runtime(db_file="")

    assert calls == []
    assert utils.config.DB_FILE == sentinel
    assert not database.exists()
    assert not (tmp_path / "rt").exists()
    assert runtime_init.init_runtime(db_file=database).already_initialized is False


def test_init_runtime_upgrades_old_schema_database(tmp_path):
    """An existing pre-migration database is upgraded in place, not reseeded.

    The snapshot expectation depends on the catalog upgrade lifting the
    exercise count to at least 100 (``utils/auto_backup.py``); if only that
    assertion is red, read the auto-backup log lines before changing anything.
    """
    database = tmp_path / "old.db"
    env = _probe_env(HT_RUNTIME_DIR=str(tmp_path / "rt"))
    _run_python(
        tmp_path,
        [str(ROOT / "tests" / "fixtures" / "make_old_schema_db.py"), "--output", str(database)],
        env,
    )

    report = run_probe(tmp_path, OUTCOME_PROBE, "", str(database), env=env)

    assert report["migration_action"] == "explicit-override"
    assert Path(report["database_path"]).resolve() == database.resolve()
    assert report["seeded"] is False
    assert report["already_initialized"] is False

    with sqlite3.connect(database) as connection:
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        columns = {row[1] for row in connection.execute("PRAGMA table_info(user_selection)")}
        catalog_versions = connection.execute("SELECT COUNT(*) FROM catalog_version").fetchone()[0]
        exercises = connection.execute("SELECT COUNT(*) FROM exercises").fetchone()[0]
        legacy_rows = connection.execute(
            "SELECT routine, exercise FROM user_selection WHERE routine = 'Legacy Routine'"
        ).fetchall()
    connection.close()

    assert set(OWNED_TABLES_DROP_ORDER) | {"exercises", "catalog_version"} <= tables
    assert "exercise_order" in columns
    assert catalog_versions >= 1
    assert legacy_rows == [("Legacy Routine", "Legacy Bench Press")]
    assert exercises >= 100

    snapshots = _snapshots(tmp_path)
    assert len(snapshots) == 1, snapshots
    assert report["snapshot_path"] is not None
    assert Path(report["snapshot_path"]).resolve() == snapshots[0].resolve()


def test_older_snapshot_startup_leaves_profile_lifts_unchanged(tmp_path):
    """Issue #978: startup never rewrites, moves or relabels saved reference lifts.

    A database from before the per-hand keys holds one combined incline value.
    A real startup in a fresh interpreter, on scratch ``DB_FILE`` and
    ``HT_RUNTIME_DIR`` paths, must leave every ``user_profile_lifts`` row as it was.
    """
    database = tmp_path / "old.db"
    env = _probe_env(HT_RUNTIME_DIR=str(tmp_path / "rt"), DB_FILE=str(database))
    _run_python(
        tmp_path,
        [str(ROOT / "tests" / "fixtures" / "make_old_schema_db.py"), "--output", str(database)],
        env,
    )
    installation = stage_probe_installation(tmp_path)
    run_probe(tmp_path, OUTCOME_PROBE, "", str(database), env=env, installation=installation)

    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) "
            "VALUES ('incline_bench_press', 24.0, 8, '2026-01-02 03:04:05')"
        )
        connection.execute(
            "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) "
            "VALUES ('barbell_bench_press', 100.0, 5, '2026-01-02 03:04:05')"
        )
        before = connection.execute("SELECT * FROM user_profile_lifts ORDER BY lift_key").fetchall()
    connection.close()
    assert len(before) == 2

    run_probe(tmp_path, OUTCOME_PROBE, "", str(database), env=env, installation=installation)

    with sqlite3.connect(database) as connection:
        after = connection.execute("SELECT * FROM user_profile_lifts ORDER BY lift_key").fetchall()
    connection.close()
    assert after == before


# --- AC7: reloader rule --------------------------------------------------------


@pytest.mark.parametrize(
    ("use_reloader", "serving_child", "expected"),
    [
        (False, False, True),
        (False, True, True),
        (True, False, False),
        (True, True, True),
    ],
)
def test_should_initialize_runtime_matrix(monkeypatch, use_reloader, serving_child, expected):
    """Only the reloader's monitoring parent skips; Werkzeug marks the serving
    child with ``WERKZEUG_RUN_MAIN=true``."""
    if serving_child:
        monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
    else:
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)

    assert runtime_init.should_initialize_runtime(use_reloader) is expected
