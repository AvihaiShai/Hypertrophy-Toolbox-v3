"""Automatic snapshot of the live SQLite database for disaster recovery."""
from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime
from enum import Enum
from pathlib import Path

import utils.config
from utils.database import DatabaseHandler, QUARANTINE_MARKER, QUARANTINE_STAMP_FORMAT, sqlite_file_uri
from utils.db_isolation import DatabaseIsolationError, require_database
from utils.logger import get_logger
from utils.plan_action_transaction import plan_action_transaction
from utils.runtime_migration import MigrationError, assert_sound
from utils.runtime_paths import ensure_directory, publish_without_overwrite
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import schema_fingerprint

logger = get_logger()

AUTO_BACKUP_DIRNAME = "auto_backup"
AUTO_BACKUP_KEEP = 7
MIN_EXERCISES_TO_BACKUP = 100
SNAPSHOT_PREFIX = "database_"
SNAPSHOT_STAMP_FORMAT = "%Y%m%d_%H%M%S"


class SnapshotSkip(Enum):
    TESTING = "testing"
    MISSING = "missing"
    EMPTY = "empty"
    SMALL_CATALOG = "small_catalog"


class SnapshotError(Exception):
    """The pre-erase check or backup failed before any table was dropped."""


def _backup_dir(live_db_path: Path) -> Path:
    return live_db_path.parent / AUTO_BACKUP_DIRNAME


def _snapshot_stamp(snapshot: Path) -> tuple[datetime, int] | None:
    stamp = snapshot.stem[len(SNAPSHOT_PREFIX):]
    match = re.fullmatch(r"(\d{8}_\d{6})(?:_([1-9]\d*))?", stamp)
    if not match:
        return None
    try:
        return datetime.strptime(match[1], SNAPSHOT_STAMP_FORMAT), int(match[2] or 0)
    except ValueError:
        return None


def has_user_data(connection: sqlite3.Connection) -> bool:
    """Return True when any table that Erase All Data drops holds a row."""
    existing = {
        row[0]
        for row in connection.execute("SELECT lower(name) FROM sqlite_master WHERE type = 'table'")
    }
    return any(
        connection.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone() is not None
        for table in OWNED_TABLES_DROP_ORDER
        if table in existing
    )


def quarantine_stamps(live_db_path: Path) -> list[tuple[datetime, Path]]:
    """Return the quarantined copies of ``live_db_path`` beside it, oldest first."""
    prefix = live_db_path.name + QUARANTINE_MARKER
    if not live_db_path.parent.is_dir():
        return []
    found = []
    for candidate in live_db_path.parent.iterdir():
        if not candidate.name.startswith(prefix):
            continue
        try:
            stamp = datetime.strptime(candidate.name[len(prefix):], QUARANTINE_STAMP_FORMAT)
        except ValueError:
            continue
        found.append((stamp, candidate))
    return sorted(found)


def _usable_snapshot(path: Path) -> bool:
    """Exclude older interrupted copies without modifying or deleting them."""
    require_database(path, "inspect a snapshot")
    try:
        with closing(sqlite3.connect(sqlite_file_uri(path) + "?mode=ro&immutable=1", uri=True)) as db:
            return (
                db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' LIMIT 1").fetchone() is not None
                and db.execute("PRAGMA quick_check").fetchone() == ("ok",)
            )
    except sqlite3.Error:
        return False


def _rotate(
    backup_dir: Path, keep: int, *, pinned_until: datetime | None = None, newest: Path | None = None
) -> None:
    """Keep the newest ``keep`` snapshots by mtime, plus up to ``keep`` pinned ones.

    A snapshot is pinned when its filename stamp is at or before ``pinned_until``,
    so the copies taken before a quarantine survive any number of later starts.
    """
    snapshots = list(backup_dir.glob(f"{SNAPSHOT_PREFIX}*.db"))
    if len(snapshots) <= keep:
        return
    snapshots = [p for p in snapshots if p == newest or _usable_snapshot(p)]
    pinned: set[Path] = set()
    if pinned_until is not None:
        stamped = [
            (stamp[0], snapshot.stat().st_mtime_ns, stamp[1], snapshot)
            for snapshot in snapshots
            if (stamp := _snapshot_stamp(snapshot)) is not None and stamp[0] <= pinned_until
        ]
        pinned = {snapshot for *_, snapshot in sorted(stamped, reverse=True)[:keep]}
    rotating = sorted(
        (snapshot for snapshot in snapshots if snapshot not in pinned),
        # A clock adjustment or tied mtimes must not invalidate the receipt.
        key=lambda p: (p == newest, p.stat().st_mtime_ns),
        reverse=True,
    )
    for old in rotating[keep:]:
        try:
            require_database(old, "rotate an old snapshot")
            old.unlink()
            logger.debug("Rotated out old backup %s", old.name)
        except OSError:
            logger.exception("Failed to remove old backup %s", old)


def _publish_snapshot(source: sqlite3.Connection, folder: Path) -> Path:
    """Publish only a verified, standalone copy. Never open a prior snapshot for writing."""
    require_database(folder, "create a backup directory")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime(SNAPSHOT_STAMP_FORMAT)
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        require_database(temporary, "write a temporary snapshot")
        with closing(sqlite3.connect(temporary)) as destination:
            source.backup(destination)
            # A WAL source must also be recoverable from just the published file.
            destination.execute("PRAGMA journal_mode = DELETE")
        with closing(sqlite3.connect(sqlite_file_uri(temporary) + "?mode=ro&immutable=1", uri=True)) as copy:
            assert_sound(copy)
            if schema_fingerprint(copy) != schema_fingerprint(source):
                raise MigrationError("Snapshot contents differ from the source")

        index = 0
        while True:
            suffix = f"_{index}" if index else ""
            target = folder / f"{SNAPSHOT_PREFIX}{stamp}{suffix}.db"
            require_database(target, "publish a snapshot")
            try:
                publish_without_overwrite(temporary, target)
            except FileExistsError:
                index += 1
                continue
            return target
    finally:
        temporary.unlink(missing_ok=True)


def _snapshot(live: Path, *, startup: bool, require_user_data: bool = True) -> Path | SnapshotSkip:
    """Check and copy the same read transaction. Propagate failures to the caller."""
    if os.getenv("TESTING") == "1":
        logger.info("Skipping auto-backup in test mode")
        return SnapshotSkip.TESTING

    # Use a separate reader. SQLite cannot back up its own write transaction.
    require_database(live, "back up the database")
    with closing(sqlite3.connect(sqlite_file_uri(live) + "?mode=ro", uri=True)) as source:
        source.execute("BEGIN")
        if startup:
            exercises = source.execute("SELECT COUNT(*) FROM exercises").fetchone()[0]
            if exercises < MIN_EXERCISES_TO_BACKUP:
                logger.info("Skipping startup snapshot of small catalog (%s exercises)", exercises)
                return SnapshotSkip.SMALL_CATALOG
        if require_user_data and not has_user_data(source):
            logger.info("Skipping auto-backup: live DB holds no user data")
            return SnapshotSkip.EMPTY

        folder = _backup_dir(live)
        saved = _publish_snapshot(source, folder)

    logger.info("Auto-backup written to %s", saved)
    # A rotation error cannot undo a successful publication.
    try:
        quarantined = quarantine_stamps(live)
        _rotate(
            folder, AUTO_BACKUP_KEEP, newest=saved,
            pinned_until=quarantined[0][0] if quarantined else None,
        )
    except OSError:
        logger.exception("Could not rotate older snapshots")
    return saved


def _existing_database() -> Path | None:
    live = Path(utils.config.DB_FILE).resolve()
    require_database(live, "back up the database")
    try:
        live.stat()
    except FileNotFoundError:
        logger.info("Skipping auto-backup: database file is missing")
        return None
    return live


def create_startup_backup(*, require_user_data: bool = False) -> Path | None:
    """Startup is best effort. Preserve its Path-or-None interface for init_runtime."""
    try:
        live = _existing_database()
        if live is None:
            return None
        result = _snapshot(live, startup=True, require_user_data=require_user_data)
        return result if isinstance(result, Path) else None
    except DatabaseIsolationError:
        raise
    except Exception:
        logger.warning("Startup snapshot failed", exc_info=True)
        return None


def _create_missing_database(live: Path) -> bool:
    """Create an empty database file unless a file is already there."""
    ensure_directory(live.parent)
    try:
        os.close(os.open(live, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    return True


@contextmanager
def prepare_erase() -> Iterator[tuple[DatabaseHandler, Path | SnapshotSkip]]:
    """Hold the writer reservation from the user-data check through the rebuild."""
    with ExitStack() as stack:
        try:
            live = Path(utils.config.DB_FILE).resolve()
            require_database(live, "back up the database")
            created = _create_missing_database(live)
            db = stack.enter_context(plan_action_transaction(existing_path=str(live)))
            # Skip the snapshot only for the file created above, and only while this
            # transaction shows it still empty. A file that appeared in its place is
            # checked and copied like any other.
            if created and not db.fetch_one("SELECT 1 FROM sqlite_schema LIMIT 1"):
                logger.info("Skipping auto-backup: database file is missing")
                result = SnapshotSkip.MISSING
            else:
                result = _snapshot(live, startup=False)
        except DatabaseIsolationError:
            raise
        except Exception as error:
            logger.exception("Pre-erase snapshot failed")
            raise SnapshotError from error
        # Drop, commit and rebuild errors must never be reported as a safe refusal.
        yield db, result


def describe_snapshot(snapshot_path: Path | str | None) -> dict | None:
    """Build JSON-safe metadata for a snapshot path, for API responses.

    Returns None when no snapshot was taken (e.g. `create_startup_backup`
    skipped it), so callers can pass the result straight through untouched.
    """
    if snapshot_path is None:
        return None
    return {"filename": Path(snapshot_path).name}


def describe_quarantine(db_path: Path | str | None = None) -> dict | None:
    """Describe the newest quarantined copy of the live DB, for the in-app notice.

    Reads directory listings only and never opens a database. Returns None
    when no quarantined copy sits beside the live DB.
    """
    live_db_path = Path(db_path if db_path is not None else utils.config.DB_FILE).resolve()
    quarantined = quarantine_stamps(live_db_path)
    if not quarantined:
        return None
    stamp, newest = quarantined[-1]
    backup_dir = _backup_dir(live_db_path)
    return {
        "filename": newest.name,
        "quarantined_at": stamp.strftime("%Y-%m-%d %H:%M"),
        "count": len(quarantined),
        "database_folder": str(live_db_path.parent),
        "snapshot_folder": str(backup_dir),
        "snapshot_count": sum(1 for _ in backup_dir.glob(f"{SNAPSHOT_PREFIX}*.db")),
        "dismiss_key": f"{live_db_path}|{newest.name}",
    }
