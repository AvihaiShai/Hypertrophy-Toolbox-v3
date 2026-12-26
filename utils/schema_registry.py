"""Canonical database schema initialization and owned-table registry."""
from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable

from utils.database import (
    DatabaseHandler,
    _DB_LOCK,
    add_body_composition_snapshots_table,
    add_fatigue_context_settings_table,
    add_progression_goals_table,
    add_strength_calibration_tables,
    add_user_profile_tables,
    add_volume_tracking_tables,
)
from utils.catalog_upgrade import add_catalog_version_table
from utils.db_initializer import UnsupportedSchemaError, initialize_database
from utils.logger import get_logger
from utils.program_backup import initialize_backup_tables
from utils.reset_generation import initialize_reset_generation


logger = get_logger()


OWNED_TABLES_DROP_ORDER = (
    'program_backup_items',  # Drop child table first (FK constraint)
    'program_backups',        # Then parent backup table
    'ignored_calibration_transfers',
    'exercise_transfer_ratios',
    'learned_strength_calibrations',
    'user_calibration_settings',
    'fatigue_context_settings',
    'user_profile_preferences',
    'user_profile_lifts',
    'user_profile',
    'body_composition_snapshots',
    'user_selection',
    'progression_goals',
    'muscle_volumes',
    'volume_plans',
    'workout_log',
)


def column_exists(db, table_name, column_name):
    """Check if a column exists in a table using PRAGMA."""
    query = f"PRAGMA table_info({table_name})"
    columns = db.fetch_all(query)
    return any(col['name'] == column_name for col in columns)


def table_exists(db, table_name):
    """Check if a table exists in the database."""
    result = db.fetch_one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    )
    return result is not None


def initialize_exercise_order(db: DatabaseHandler | None = None) -> bool:
    """Add and backfill missing positions in a single transaction."""
    if db is not None:
        return _initialize_exercise_order(db, migrating=True)

    # Inspect the column in the same snapshot before requesting a write lock.
    # A busy writer may delay backfill, but must never hide a failed migration.
    can_defer = False
    try:
        with _DB_LOCK, DatabaseHandler() as handler:
            handler.execute_query("BEGIN DEFERRED", commit=False)
            can_defer = column_exists(handler, "user_selection", "exercise_order")
            return _initialize_exercise_order(handler, migrating=False)
    except sqlite3.Error:
        if not can_defer:
            raise
        logger.warning("Deferred exercise order backfill after a database error", exc_info=True)
        return False


def _initialize_exercise_order(db: DatabaseHandler, *, migrating: bool) -> bool:
    if not table_exists(db, "user_selection"):
        return True
    ensure_exercise_order_column(db)

    missing = db.fetch_all(
        "SELECT id FROM user_selection WHERE exercise_order IS NULL ORDER BY id"
    )
    if missing:
        # Distinguish blank and unreadable legacy values without decoding them.
        maximum = db.fetch_one(
            "SELECT CASE WHEN typeof(pos) = 'text' THEN CAST(pos AS BLOB) ELSE pos END AS position "
            "FROM (SELECT COALESCE(MAX(exercise_order), 0) AS pos FROM user_selection)"
        )
        assert maximum is not None
        position = maximum["position"]
        # Reorder accepts fractional positions. Keep the normal +1 behavior
        # on current plans, and append integers during schema conversion.
        limit = (1 << 63) - 1
        if migrating:
            if isinstance(position, float) and math.isfinite(position):
                position = math.floor(position)
            if not isinstance(position, int) or not -(1 << 63) <= position <= limit - len(missing):
                raise UnsupportedSchemaError("Missing exercise positions cannot fit in SQLite integers")
        elif not position:
            position = 0
        elif not isinstance(position, (int, float)):
            logger.warning("Cannot append to the saved exercise order, leaving missing positions unchanged")
            return False
        updates = []
        for row in missing:
            if isinstance(position, int) and position == limit:
                # Ordinary startup historically fills every representable position.
                logger.warning("No more integer exercise positions are available")
                break
            position += 1
            updates.append((position, row["id"]))
        if updates:
            db.executemany(
                "UPDATE user_selection SET exercise_order = ? WHERE id = ?",
                updates,
                commit=False,
            )
        return len(updates) == len(missing)
    return True


def ensure_exercise_order_column(db: DatabaseHandler) -> None:
    if not column_exists(db, "user_selection", "exercise_order"):
        db.execute_query(
            "ALTER TABLE user_selection ADD COLUMN exercise_order INTEGER", commit=False,
        )


def run_all_initializers(
    *, force_base: bool = False, db: DatabaseHandler | None = None,
    preserve_catalog: bool = False, preserve_plan: bool = False,
) -> None:
    """Run every schema initializer in the canonical startup order."""
    logger.info("Initializing database...")
    if db is None:
        initialize_database(force=force_base)
    else:
        initialize_database(
            db=db, preserve_catalog=preserve_catalog, preserve_plan=preserve_plan,
        )
    steps: tuple[tuple[str, Callable], ...] = (
        ("Adding progression goals table", add_progression_goals_table),
        ("Adding volume tracking tables", add_volume_tracking_tables),
        ("Adding user profile tables", add_user_profile_tables),
        ("Adding body composition snapshots table", add_body_composition_snapshots_table),
        ("Adding strength calibration tables", add_strength_calibration_tables),
        ("Adding fatigue context settings table", add_fatigue_context_settings_table),
        ("Initializing exercise order", initialize_exercise_order),
        ("Initializing backup tables", initialize_backup_tables),
        ("Adding catalog version table", add_catalog_version_table),
        ("Initializing reset generation", initialize_reset_generation),
    )
    for message, initialize in steps:
        logger.info("%s...", message)
        if db is None:
            initialize()
        else:
            initialize(db)
    logger.info("Database initialization complete")


def drop_all_owned_tables(db: DatabaseHandler) -> None:
    """Drop application-owned user-state tables in FK-safe order.

    The caller owns the transaction and commits once. Outside an open
    transaction each ``DROP TABLE`` would commit on its own, so a failure
    part-way would leave some tables dropped; refuse before the first drop.
    """
    if not db.connection.in_transaction:
        raise RuntimeError(
            "drop_all_owned_tables requires an open transaction; "
            "call it inside plan_action_transaction()"
        )
    for table in OWNED_TABLES_DROP_ORDER:
        db.execute_query(f"DROP TABLE IF EXISTS {table}", commit=False)
