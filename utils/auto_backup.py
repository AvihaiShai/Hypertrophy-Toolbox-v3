"""Automatic snapshot of the live SQLite database for disaster recovery."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

import utils.config
from utils.database import QUARANTINE_MARKER, QUARANTINE_STAMP_FORMAT
from utils.db_isolation import require_database
from utils.logger import get_logger
from utils.schema_registry import OWNED_TABLES_DROP_ORDER

logger = get_logger()

AUTO_BACKUP_DIRNAME = "auto_backup"
AUTO_BACKUP_KEEP = 7
MIN_EXERCISES_TO_BACKUP = 100
SNAPSHOT_PREFIX = "database_"
SNAPSHOT_STAMP_FORMAT = "%Y%m%d_%H%M%S"


def _backup_dir(live_db_path: Path) -> Path:
    return live_db_path.parent / AUTO_BACKUP_DIRNAME


def _snapshot_stamp(snapshot: Path) -> datetime | None:
    try:
        return datetime.strptime(snapshot.stem[len(SNAPSHOT_PREFIX):], SNAPSHOT_STAMP_FORMAT)
    except ValueError:
        return None


def has_user_data(connection: sqlite3.Connection) -> bool:
    """Return True when any table that Erase All Data drops holds a row."""
    existing = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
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


def _rotate(backup_dir: Path, keep: int, *, pinned_until: datetime | None = None) -> None:
    """Keep the newest ``keep`` snapshots by mtime, plus up to ``keep`` pinned ones.

    A snapshot is pinned when its filename stamp is at or before ``pinned_until``,
    so the copies taken before a quarantine survive any number of later starts.
    """
    snapshots = list(backup_dir.glob(f"{SNAPSHOT_PREFIX}*.db"))
    pinned: set[Path] = set()
    if pinned_until is not None:
        stamped = [
            (stamp, snapshot)
            for snapshot in snapshots
            if (stamp := _snapshot_stamp(snapshot)) is not None and stamp <= pinned_until
        ]
        pinned = {snapshot for _, snapshot in sorted(stamped, reverse=True)[:keep]}
    rotating = sorted(
        (snapshot for snapshot in snapshots if snapshot not in pinned),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in rotating[keep:]:
        try:
            old.unlink()
            logger.debug("Rotated out old backup %s", old.name)
        except OSError:
            logger.exception("Failed to remove old backup %s", old)


def create_startup_backup(*, require_user_data: bool = False) -> Path | None:
    """Copy the live DB to data/auto_backup/database_<timestamp>.db.

    Skips when TESTING=1, when the live DB is missing, or when it looks empty
    (<100 exercises); with ``require_user_data`` (startup passes it), also when
    no table that Erase All Data drops holds a row or that cannot be read, since
    such a snapshot would only rotate out one with real data. Uses the SQLite
    online-backup API so it is safe even while other connections are open.
    Rotates through ``_rotate``. Returns the created path, or None if skipped.
    """
    if os.getenv("TESTING") == "1":
        return None

    live_db_path = Path(utils.config.DB_FILE).resolve()
    require_database(live_db_path, "back up the database")
    if not live_db_path.exists():
        return None

    try:
        src = sqlite3.connect(str(live_db_path))
        try:
            row = src.execute("SELECT COUNT(*) FROM exercises").fetchone()
            exercise_count = int(row[0]) if row else 0
        except sqlite3.Error:
            exercise_count = 0
        if exercise_count < MIN_EXERCISES_TO_BACKUP:
            src.close()
            logger.debug(
                "Skipping auto-backup: live DB has %s exercises (< %s)",
                exercise_count,
                MIN_EXERCISES_TO_BACKUP,
            )
            return None

        if require_user_data:
            try:
                user_data = has_user_data(src)
            except sqlite3.Error:
                src.close()
                logger.warning(
                    "Skipping auto-backup: could not check the live DB for user data",
                    exc_info=True,
                )
                return None
            if not user_data:
                src.close()
                logger.info("Skipping auto-backup: live DB holds no user data")
                return None

        quarantined = quarantine_stamps(live_db_path)
        backup_dir = _backup_dir(live_db_path)
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime(SNAPSHOT_STAMP_FORMAT)
        dest_path = backup_dir / f"{SNAPSHOT_PREFIX}{timestamp}.db"

        dst = sqlite3.connect(str(dest_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        _rotate(
            backup_dir,
            AUTO_BACKUP_KEEP,
            pinned_until=quarantined[0][0] if quarantined else None,
        )
        logger.info(
            "Auto-backup written to %s (%s exercises)", dest_path, exercise_count
        )
        return dest_path
    except (sqlite3.Error, OSError):
        logger.exception("Auto-backup failed")
        return None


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
