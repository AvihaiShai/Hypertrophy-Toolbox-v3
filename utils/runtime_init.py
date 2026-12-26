"""The one guarded runtime initialization: migrate, seed, check, schema, upgrade, snapshot.

``import app`` does no database work; every entry point that serves the real
runtime calls ``init_runtime()`` instead. The guard is per process: the same
request is a no-op, a different database or runtime root raises, and a failed
attempt leaves it unset so a retry runs.

This module touches no Flask object and imports no ``app`` or ``routes`` module.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from dataclasses import dataclass, replace
from pathlib import Path

from werkzeug.serving import is_running_from_reloader

import utils.config
from utils import reset_generation
from utils.auto_backup import create_startup_backup
from utils.catalog_seed import bootstrap_runtime_database
from utils.catalog_upgrade import (
    CATALOG_OWNED_COLUMNS, published_copy_hash, record_seed_publication, upgrade_catalog_from_seed,
    upgrade_protected_catalog,
)
from utils.database import migration_transaction
from utils.db_isolation import require_runtime
from utils.db_initializer import PLAN_MARKER, UnsupportedSchemaError, preservation_markers
from utils.legacy_upgrade import convert_legacy_schema, repair_october_volumes
from utils.logger import get_logger, start_file_log
from utils.runtime_migration import prepare_runtime_database
from utils.runtime_paths import installation_root, runtime_root
from utils.schema_registry import initialize_exercise_order, run_all_initializers
from utils.schema_snapshot import schema_fingerprint
from utils.upgrade_guard import (
    UpgradeAuthorization,
    UpgradeBackupError,
    inspect_schema,
    is_empty_database,
    prepare_schema_upgrade,
    refused_upgrade,
)

logger = get_logger()

GuardKey = tuple[str | None, str]


@dataclass(frozen=True)
class RuntimeInitOutcome:
    """What ``init_runtime()`` decided and did."""

    database_path: Path
    migration_action: str
    seeded: bool
    snapshot_path: Path | None
    already_initialized: bool


_lock = threading.Lock()
_completed: tuple[GuardKey, RuntimeInitOutcome] | None = None
# Retain the winning copy's identity across a failed initializer and retry.
_seeded_databases: dict[str, str] = {}


def _guard_key(explicit: str | None) -> GuardKey:
    requested = explicit if explicit is not None else (os.environ.get("DB_FILE") or None)
    requested_key = str(Path(requested).expanduser().resolve()) if requested else None
    return (requested_key, str(runtime_root()))


def init_runtime(db_file: str | os.PathLike[str] | None = None) -> RuntimeInitOutcome:
    """Run the six startup steps once per process, in their load-bearing order.

    The migration runs before the seed so an upgrading install never boots onto
    a fresh catalog while its real data sits at the old path. An existing
    database is inspected, and backed up when its schema is about to change,
    before the first initializer runs. A fresh seed skips that check, the upgrade
    and the snapshot. ``utils.config.DB_FILE`` is assigned once, from the
    migration's decision, and is never read as input.

    Any exception propagates with the guard unset.
    """
    global _completed
    if db_file is not None and not os.fspath(db_file):
        raise ValueError("db_file must be a non-empty path or None")
    explicit = os.fspath(db_file) if db_file is not None else None
    with _lock:
        key = _guard_key(explicit)
        if os.environ.get("TESTING") == "1" and key[0] is None:
            raise RuntimeError(
                "init_runtime() refuses to run under TESTING=1 without an explicit "
                "db_file or a DB_FILE environment variable. If this is not a test run, "
                "unset TESTING; in a test, pass db_file=<scratch path>."
            )
        # Before the migration step, which could copy a personal database or fall back to it.
        require_runtime(runtime_root(), database=key[0], installation=installation_root())
        start_file_log()
        if _completed is not None:
            done_key, done = _completed
            if key == done_key:
                logger.debug("Runtime already initialized for %s; skipping", done.database_path)
                return replace(done, already_initialized=True)
            raise RuntimeError(
                f"init_runtime() already initialized {done_key}; "
                f"refusing a different database or runtime root {key}"
            )

        migration = prepare_runtime_database(explicit_override=explicit)
        utils.config.DB_FILE = str(migration.database_path)
        copy_hash = ""

        def inspect_copy(path: Path) -> None:
            nonlocal copy_hash
            copy_hash = published_copy_hash(path)

        seeded_now = bootstrap_runtime_database(inspect_copy=inspect_copy)
        database_key = str(Path(utils.config.DB_FILE).expanduser().resolve())
        if seeded_now:
            _seeded_databases[database_key] = copy_hash
        seeded = database_key in _seeded_databases
        authorization = None if seeded else prepare_schema_upgrade(Path(utils.config.DB_FILE))
        catalog_protected = False
        initial_catalog = False
        if isinstance(authorization, UpgradeAuthorization):
            # The verified base-only layout predates catalog tracking. An absent
            # receipt alone never authorizes an import into a complete schema.
            initial_catalog = authorization.inspection.base_only
            catalog_protected = _apply_schema_upgrade(database_key, authorization)
        else:
            initial_catalog = not seeded and is_empty_database(Path(database_key))
            run_all_initializers(force_base=False)
        snapshot = None
        if seeded:
            record_seed_publication(_seeded_databases[database_key])
        else:
            if not catalog_protected:
                upgrade_catalog_from_seed(automatic=True, force=initial_catalog)
            snapshot = create_startup_backup(require_user_data=True)

        outcome = RuntimeInitOutcome(
            Path(migration.database_path), migration.action, seeded, snapshot, False
        )
        _completed = (key, outcome)
        logger.info(
            "Runtime initialized: database=%s migration=%s seeded=%s snapshot=%s",
            outcome.database_path, outcome.migration_action, seeded, snapshot,
        )
        return outcome


def _apply_schema_upgrade(database: str, authorization: UpgradeAuthorization) -> bool:
    """Recheck under a writer reservation before applying the verified change."""
    rebuild = authorization.replacements
    inspection = authorization.inspection
    cleared = 0
    with migration_transaction(database, rebuild=rebuild is not None) as db:
        markers = preservation_markers(db.connection)
        if markers != authorization.markers or (
            authorization.fingerprint is not None
            and schema_fingerprint(db.connection) != authorization.fingerprint
        ):
            raise UpgradeBackupError(
                f"The inspected database changed before its upgrade. Restart to check it again: {database}"
            )
        try:
            # Seed or repair under the guard's original fingerprint and writer
            # reservation, before a legacy conversion snapshots retained rows.
            if reset_generation.TABLE in inspection.pending:
                reset_generation.initialize_reset_generation(db)
            if rebuild is not None:
                cleared = convert_legacy_schema(db, rebuild)
                _verify_initialized_schema(db.connection)
            elif inspection.repair_volumes:
                repair_october_volumes(db)
        except UnsupportedSchemaError as exc:
            raise refused_upgrade(Path(database), exc) from exc
        except sqlite3.IntegrityError as exc:
            reason = f"Stored rows cannot be represented in the upgraded schema: {exc}"
            raise refused_upgrade(Path(database), reason) from exc
        if rebuild is None and markers:
            new_metadata = ()
            if inspection.needs_initializers:
                existing = {row["name"] for row in db.fetch_all("PRAGMA table_info(exercises)")}
                new_metadata = tuple(column for column in CATALOG_OWNED_COLUMNS if column not in existing)
                run_all_initializers(db=db, preserve_catalog=True, preserve_plan=True)
                _verify_initialized_schema(db.connection)
            upgrade_protected_catalog(db, new_metadata=new_metadata)
        elif rebuild is None and inspection.missing_order:
            initialize_exercise_order(db)
    if rebuild is not None:
        if cleared:
            logger.info("Broken workout log links cleared: %d", cleared)
        return True
    if PLAN_MARKER not in markers:
        run_all_initializers(force_base=False)
    elif not inspection.needs_initializers:
        # A later program restore can introduce new NULL positions.
        initialize_exercise_order()
    return bool(markers)


def _verify_initialized_schema(connection: sqlite3.Connection) -> None:
    inspection = inspect_schema(connection)
    if inspection.pending or inspection.blocked:
        details = ", ".join((*inspection.pending, *inspection.blocked))
        raise UnsupportedSchemaError(f"Historical upgrade did not finish initializing {details}")


def should_initialize_runtime(use_reloader: bool) -> bool:
    """Reloader rule: initialize (and register DB cleanup) only in the serving process."""
    return (not use_reloader) or is_running_from_reloader()


def _reset_for_tests() -> None:
    """Test-only. Never called by production code; tests enforce this."""
    global _completed
    with _lock:
        _completed = None
        _seeded_databases.clear()
