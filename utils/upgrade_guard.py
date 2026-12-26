"""Protect an existing database before startup changes its schema (#952).

``init_runtime()`` calls ``prepare_schema_upgrade()`` before the first
initializer. The whole database is inspected first, so a problem in a later
table is found before an earlier one is altered. Startup then stops if the
upgrade would have to drop stored rows, and otherwise writes a verified backup
when the schema is about to change.

The backup is separate from the rotating snapshots in ``utils/auto_backup.py``:
it has no minimum catalog size, its own name that rotation does not match, and
a failure stops startup.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from utils import reset_generation
from utils.auto_backup import AUTO_BACKUP_DIRNAME, SNAPSHOT_STAMP_FORMAT
from utils.catalog_upgrade import CATALOG_VERSION_TABLE
from utils.database import DatabaseHandler
from utils.db_initializer import (
    CATALOG_MARKER, UnsupportedSchemaError, has_supported_layout, preservation_markers,
)
from utils.legacy_upgrade import (
    CORE_TABLES, VOLUME_CASCADE, check_empty_replacements, has_october_volumes, historical_replacements,
)
from utils.db_isolation import require_database
from utils.logger import get_logger
from utils.runtime_migration import MigrationError, assert_sound, table_names
from utils.runtime_paths import ensure_directory, publish_without_overwrite
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import quote_identifier, schema_fingerprint

logger = get_logger()

PRE_UPGRADE_PREFIX = "pre_upgrade_"

REQUIRED_TABLES = frozenset(
    {*OWNED_TABLES_DROP_ORDER, *CORE_TABLES, CATALOG_VERSION_TABLE, reset_generation.TABLE}
)

# Every column an initializer adds to an existing table. A column missing here
# would be added without a backup; tests compare this with the initializers.
ADDED_COLUMNS = {
    "exercises": (
        "movement_pattern", "movement_subpattern", "youtube_video_id", "media_path",
    ),
    "user_selection": (
        "superset_group", "execution_style", "time_cap_seconds",
        "emom_interval_seconds", "emom_rounds", "exercise_order",
    ),
    "progression_goals": ("progression_option",),
    "user_profile": ("week_start", "measurement_system"),
    "volume_plans": ("is_active", "mode"),
    "program_backup_items": (
        "superset_group", "execution_style", "time_cap_seconds",
        "emom_interval_seconds", "emom_rounds",
    ),
}


class UpgradeBackupError(RuntimeError):
    """The backup a schema upgrade depends on could not be made or verified."""


@dataclass(frozen=True)
class SchemaInspection:
    """What startup would do to a database, found without changing it."""

    # Tables startup would have to drop while they hold rows, with the row count.
    blocked: dict[str, int]
    # Tables and columns startup would create, add or replace.
    pending: tuple[str, ...]
    # The October volume rebuild always requires a verified backup, even when empty.
    needs_backup: bool

    @property
    def missing_order(self) -> bool:
        # Replace an incompatible empty plan before looking for IDs to order.
        return "user_selection.exercise_order" in self.pending and "user_selection" not in self.pending

    @property
    def base_only(self) -> bool:
        """Only the pre-registry core exists, with no catalog tracking table."""
        return self.missing_order and REQUIRED_TABLES.difference(self.pending) == set(CORE_TABLES)

    @property
    def repair_volumes(self) -> bool:
        return VOLUME_CASCADE in self.pending

    @property
    def needs_initializers(self) -> bool:
        # Both repairs run separately under the writer reservation. Neither
        # requires a protected plan to pass the strict order migration.
        return any(item not in (VOLUME_CASCADE, reset_generation.TABLE) for item in self.pending)


@dataclass(frozen=True)
class UpgradeAuthorization:
    """The inspected state an atomic startup operation is allowed to change."""

    replacements: tuple[str, ...] | None
    markers: frozenset[str]
    inspection: SchemaInspection
    fingerprint: dict[str, str] | None


def is_empty_database(database: Path) -> bool:
    """A quarantined database can leave a new file without a catalog."""
    if not database.is_file():
        return True
    with closing(_open_without_writing(database)) as connection:
        return not table_names(connection)


def _open_without_writing(database: Path) -> sqlite3.Connection:
    """Open the live database so that no statement can change it.

    Not ``mode=ro``: that cannot roll back the journal an interrupted run leaves
    behind, and it strands empty sidecar files beside a WAL database.
    """
    require_database(database, "inspect a database")
    connection = sqlite3.connect(database, timeout=30)
    connection.execute("PRAGMA query_only = ON")
    return connection


def _pragma(connection: sqlite3.Connection, name: str, table: str) -> list[dict]:
    cursor = connection.execute(f"PRAGMA {name}({quote_identifier(table)})")
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


def inspect_schema(connection: sqlite3.Connection) -> SchemaInspection:
    """Compare every table startup manages with what the initializers expect."""
    tables = table_names(connection)
    # Even a file without tables can contain a view using the reserved name.
    generation_pending = reset_generation.needs_initialization(connection)
    if not tables:
        return SchemaInspection({}, (), False)

    markers = preservation_markers(connection)
    blocked: dict[str, int] = {}
    pending = sorted(REQUIRED_TABLES - tables)
    if generation_pending and reset_generation.TABLE in tables:
        pending.append(reset_generation.TABLE)
    for table in CORE_TABLES:
        if table not in tables or has_supported_layout(
            table,
            _pragma(connection, "table_info", table),
            _pragma(connection, "foreign_key_list", table),
            preserve_ids=CATALOG_MARKER in markers,
        ):
            continue
        rows = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        if rows:
            blocked[table] = rows
        else:
            pending.append(table)
    for table, added in ADDED_COLUMNS.items():
        if table in tables:
            present = {row["name"] for row in _pragma(connection, "table_info", table)}
            pending += [f"{table}.{column}" for column in added if column not in present]

    if has_october_volumes(connection):
        pending.append(VOLUME_CASCADE)
    needs_backup = VOLUME_CASCADE in pending or bool(blocked) or (
        bool(pending) and any(
            connection.execute(f"SELECT 1 FROM {quote_identifier(table)} LIMIT 1").fetchone()
            for table in sorted(tables)
        )
    )
    return SchemaInspection(blocked, tuple(pending), needs_backup)


def _verify_backup(copy: Path, expected: dict[str, str]) -> None:
    """Fail unless *copy* is sound and holds exactly the expected content.

    Unlike the relocation check in ``utils/runtime_migration.py``, this accepts
    broken foreign keys: an exact copy of a database that already had them is
    still the backup its owner needs.
    """
    require_database(copy, "check a backup")
    with closing(sqlite3.connect(copy)) as connection:
        assert_sound(connection)
        actual = schema_fingerprint(connection)
    if actual != expected:
        differing = sorted(
            table for table in expected.keys() | actual.keys()
            if expected.get(table) != actual.get(table)
        )
        raise MigrationError(f"the copy differs from the database in: {', '.join(differing)}")


def _matches(copy: Path, expected: dict[str, str]) -> bool:
    try:
        _verify_backup(copy, expected)
    except (MigrationError, sqlite3.Error):
        return False
    return True


def _write_backup(source: sqlite3.Connection, database: Path) -> Path:
    """Back *source* up beside *database* and verify it before it gets its name."""
    require_database(database, "back up the database")
    expected = schema_fingerprint(source)
    folder = ensure_directory(database.parent / AUTO_BACKUP_DIRNAME)
    # A start that failed after its backup leaves the database unchanged, and
    # these files are never rotated, so a retry must not add another copy.
    newest = max(folder.glob(f"{PRE_UPGRADE_PREFIX}*.db"), default=None)
    if newest is not None and _matches(newest, expected):
        return newest

    timestamp = datetime.now()
    target = folder / f"{PRE_UPGRADE_PREFIX}{timestamp:{SNAPSHOT_STAMP_FORMAT}}.db"
    while target.exists():
        timestamp += timedelta(seconds=1)
        target = folder / f"{PRE_UPGRADE_PREFIX}{timestamp:{SNAPSHOT_STAMP_FORMAT}}.db"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=folder
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with closing(sqlite3.connect(temporary)) as destination:
            source.backup(destination)
            # Keep the backup one self-contained file if the source uses WAL.
            destination.execute("PRAGMA journal_mode = DELETE")
        _verify_backup(temporary, expected)
        publish_without_overwrite(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _backup_failed(database: Path, reason: Exception) -> UpgradeBackupError:
    return UpgradeBackupError(
        f"The database needs an upgrade, but it could not be backed up first ({reason}). "
        f"The app has stopped and has not changed the database: {database}"
    )


def refused_upgrade(database: Path, reason: Exception | str) -> UnsupportedSchemaError:
    return UnsupportedSchemaError(
        f"{reason}. The upgrade stopped without changing the database. Keep this file: {database}"
    )


def prepare_schema_upgrade(database: Path) -> Path | UpgradeAuthorization | None:
    """Make an existing database safe to upgrade, or stop startup.

    Return atomic upgrade authorization, the backup for a regular additive
    upgrade, or None when ordinary initialization can proceed without one.
    """
    database = database.resolve()
    if not database.is_file():
        return None
    try:
        return _prepare(database)
    except sqlite3.OperationalError:
        raise
    except sqlite3.DatabaseError:
        # Opening a handler runs the existing recovery, which sets an unreadable
        # file aside. Damage it does not recognise still stops startup below.
        logger.exception("Could not inspect %s before startup", database)
        with DatabaseHandler(str(database)):
            pass
    try:
        return _prepare(database)
    except sqlite3.DatabaseError as exc:
        raise _backup_failed(database, exc) from exc


def _prepare(database: Path) -> Path | UpgradeAuthorization | None:
    with closing(_open_without_writing(database)) as connection:
        # One read transaction, so the inspection, the digests and the backup
        # all describe the same state.
        connection.execute("BEGIN")
        try:
            inspection = inspect_schema(connection)
            markers = preservation_markers(connection)
            replacements = (
                historical_replacements(connection, inspection.pending)
                if not markers and (inspection.pending or inspection.blocked) else None
            )
            if replacements is None:
                check_empty_replacements(connection, inspection.pending)
        except UnsupportedSchemaError as exc:
            raise refused_upgrade(database, exc) from exc
        blocked = {
            name: rows for name, rows in inspection.blocked.items()
            if name not in (replacements or ())
        }
        if blocked:
            tables = ", ".join(
                f"{table} ({rows} rows)" for table, rows in blocked.items()
            )
            logger.error("Unsupported schema in %s: %s", database, tables)
            raise UnsupportedSchemaError(
                "This database was created by an older version of Hypertrophy Toolbox, and "
                f"this version cannot upgrade it without deleting data from: {tables}. The "
                f"app has stopped and has not changed the database. Keep this file: {database}"
            )
        atomic = (
            replacements is not None or bool(markers) or inspection.missing_order
            or inspection.repair_volumes or reset_generation.TABLE in inspection.pending
        )
        backup = None
        try:
            fingerprint = schema_fingerprint(connection) if atomic and (
                replacements is not None or inspection.pending
            ) else None
            if inspection.needs_backup:
                backup = _write_backup(connection, database)
        except (MigrationError, sqlite3.Error, OSError) as exc:
            raise _backup_failed(database, exc) from exc
    if backup is not None:
        logger.info("Backed up %s to %s before upgrading its schema", database, backup)
    if atomic:
        return UpgradeAuthorization(replacements, markers, inspection, fingerprint)
    return backup
