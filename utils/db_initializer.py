"""Database bootstrap helpers used at application start and in tests."""
from __future__ import annotations

import os
import sqlite3
import threading
from utils.database import DatabaseHandler
from utils.logger import get_logger
from utils.normalization import normalize_equipment, normalize_muscle

logger = get_logger()

EXERCISE_ISOLATED_MUSCLES_DDL = """
        CREATE TABLE IF NOT EXISTS exercise_isolated_muscles (
            exercise_name TEXT NOT NULL,
            muscle TEXT NOT NULL,
            PRIMARY KEY (exercise_name, muscle),
            FOREIGN KEY (exercise_name) REFERENCES exercises(exercise_name) ON DELETE CASCADE
        )
        """

# Guard against double initialization during Flask auto-reload
_INITIALIZATION_LOCK = threading.Lock()
_INITIALIZATION_COMPLETE = False

KNOWN_EXERCISE_METADATA_FIXES = {
    "Barbell Row": {
        "equipment": "Barbell",
    },
    "Barbell Curl": {
        "equipment": "Barbell",
    },
    "Bench Press": {
        "equipment": "Barbell",
    },
    "Cable Fly": {
        "equipment": "Cables",
    },
    "Calf Raise": {
        "equipment": "Bodyweight",
    },
    "Face Pull": {
        "equipment": "Cables",
    },
    "Hammer Curl": {
        "equipment": "Dumbbells",
    },
    "Incline Dumbbell Press": {
        "equipment": "Dumbbells",
    },
    "Lateral Raise": {
        "equipment": "Dumbbells",
    },
    "Leg Curl": {
        "equipment": "Machine",
    },
    "Leg Press": {
        "equipment": "Machine",
    },
    "Overhead Press": {
        "equipment": "Barbell",
    },
    "Pull Up": {
        "equipment": "Bodyweight",
    },
    "Romanian Deadlift": {
        "equipment": "Barbell",
    },
    "Squat": {
        "equipment": "Barbell",
    },
    "Tricep Pushdown": {
        "equipment": "Cables",
    },
}


class UnsupportedSchemaError(RuntimeError):
    """Startup would have to delete stored rows to bring a table up to date."""


CATALOG_MARKER = "ix_953_catalog_name_v1"
PLAN_MARKER = "ix_953_plan_order_v1"
_MARKER_DEFINITIONS = {
    CATALOG_MARKER: ("exercises", "exercise_name COLLATE NOCASE"),
    PLAN_MARKER: ("user_selection", "exercise_order"),
}


def marker_sql(name: str) -> str:
    table, key = _MARKER_DEFINITIONS[name]
    return f"CREATE INDEX {name} ON {table}({key})"


def preservation_markers(connection: sqlite3.Connection) -> frozenset[str]:
    """Require the exact versioned definition, including its table and key."""
    markers = set()
    for kind, name, table, sql in connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_schema "
        "WHERE lower(name) GLOB 'ix_953_*'"
    ):
        definition = _MARKER_DEFINITIONS.get(name)
        if (
            kind != "index" or definition is None or definition[0] != table
            or sql != marker_sql(name)
        ):
            raise UnsupportedSchemaError(f"Invalid historical preservation index: {name}")
        markers.add(name)
    if PLAN_MARKER in markers and CATALOG_MARKER not in markers:
        raise UnsupportedSchemaError("Historical plan index has no catalog preservation index")
    return frozenset(markers)


def _has_cascading_key(
    foreign_keys: list[dict], column: str, parent: str, parent_column: str
) -> bool:
    key = next(
        (
            row
            for row in foreign_keys
            if row["from"] == column and row["table"] == parent and row["to"] == parent_column
        ),
        None,
    )
    return key is not None and (key["on_delete"] or "").upper() == "CASCADE"


def has_supported_layout(
    table: str, columns: list[dict], foreign_keys: list[dict], *, preserve_ids: bool = False,
) -> bool:
    """Return False when startup can only replace *table* by dropping it.

    Takes ``PRAGMA table_info`` and ``PRAGMA foreign_key_list`` rows.
    """
    if table == "exercises":
        primary_key = next((row["name"] for row in columns if row["pk"] == 1), None)
        return primary_key == "exercise_name" or (
            preserve_ids and primary_key == "id"
            and any(row["name"] == "exercise_name" and row["notnull"] for row in columns)
        )
    if table == "exercise_isolated_muscles":
        first = foreign_keys[0] if foreign_keys else {}
        return (
            (
                {row["name"] for row in columns} == {"exercise_name", "muscle"}
                or (
                    preserve_ids
                    and {row["name"] for row in columns} == {"id", "exercise_name", "muscle"}
                    and any(row["name"] == "id" and row["pk"] == 1 for row in columns)
                    and first.get("on_delete") == "CASCADE"
                )
            )
            and first.get("table") == "exercises"
            and first.get("from") == "exercise_name"
            and first.get("to") == "exercise_name"
        )
    if table == "user_selection":
        return _has_cascading_key(foreign_keys, "exercise", "exercises", "exercise_name")
    if table == "workout_log":
        return _has_cascading_key(foreign_keys, "workout_plan_id", "user_selection", "id")
    raise ValueError(f"no layout rule for table {table}")


def _drop_unsupported_layout(
    db: DatabaseHandler, table: str, *, preserve_ids: bool = False,
) -> None:
    """Drop *table* when its layout is unsupported, but never while it holds rows."""
    columns = db.fetch_all(f"PRAGMA table_info({table})")
    if not columns or has_supported_layout(
        table, columns, db.fetch_all(f"PRAGMA foreign_key_list({table})"),
        preserve_ids=preserve_ids,
    ):
        return
    if db.fetch_one(f"SELECT 1 FROM {table} LIMIT 1"):
        raise UnsupportedSchemaError(
            f"{table} uses an older layout and still holds data, so it was not replaced"
        )
    db.execute_query(f"DROP TABLE {table}")


def _initialize_exercises_table(
    db: DatabaseHandler, *, preserve_ids: bool = False, create_with_ids: bool = False,
) -> None:
    _drop_unsupported_layout(db, "exercises", preserve_ids=preserve_ids)

    name_key = (
        "id INTEGER PRIMARY KEY AUTOINCREMENT, exercise_name TEXT UNIQUE NOT NULL"
        if create_with_ids else "exercise_name TEXT PRIMARY KEY"
    )
    db.execute_query(
        f"""
        CREATE TABLE IF NOT EXISTS exercises (
            {name_key},
            primary_muscle_group TEXT,
            secondary_muscle_group TEXT,
            tertiary_muscle_group TEXT,
            advanced_isolated_muscles TEXT,
            utility TEXT,
            grips TEXT,
            stabilizers TEXT,
            synergists TEXT,
            force TEXT,
            equipment TEXT,
            mechanic TEXT,
            difficulty TEXT,
            movement_pattern TEXT,
            movement_subpattern TEXT,
            youtube_video_id TEXT,
            media_path TEXT
        )
        """
    )

    # Add movement pattern columns if they don't exist (for existing databases)
    cols = db.fetch_all("PRAGMA table_info(exercises)")
    col_names = {row['name'] for row in cols}
    if 'movement_pattern' not in col_names:
        db.execute_query("ALTER TABLE exercises ADD COLUMN movement_pattern TEXT")
    if 'movement_subpattern' not in col_names:
        db.execute_query("ALTER TABLE exercises ADD COLUMN movement_subpattern TEXT")
    if 'youtube_video_id' not in col_names:
        db.execute_query("ALTER TABLE exercises ADD COLUMN youtube_video_id TEXT")
    if 'media_path' not in col_names:
        db.execute_query("ALTER TABLE exercises ADD COLUMN media_path TEXT")
    db.execute_query(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_exercise_name_nocase
        ON exercises(exercise_name COLLATE NOCASE)
        """
    )


def _initialize_isolated_muscles_table(
    db: DatabaseHandler, *, preserve_ids: bool = False, create_with_ids: bool = False,
) -> None:
    _drop_unsupported_layout(db, "exercise_isolated_muscles", preserve_ids=preserve_ids)

    ddl = EXERCISE_ISOLATED_MUSCLES_DDL
    if create_with_ids:
        ddl = ddl.replace("exercise_name TEXT", "id INTEGER PRIMARY KEY AUTOINCREMENT, exercise_name TEXT")
        ddl = ddl.replace("PRIMARY KEY (exercise_name, muscle)", "UNIQUE (exercise_name, muscle)")
    db.execute_query(ddl)
    db.execute_query(
        """
        CREATE INDEX IF NOT EXISTS idx_eim_muscle
        ON exercise_isolated_muscles(muscle)
        """
    )


def _initialize_user_selection_table(db: DatabaseHandler, *, retain_plan: bool = False) -> None:
    if not retain_plan and os.getenv("TESTING") == "1":
        db.execute_query("DROP TABLE IF EXISTS user_selection")
    else:
        _drop_unsupported_layout(db, "user_selection")

    db.execute_query(
        """
        CREATE TABLE IF NOT EXISTS user_selection (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            routine TEXT NOT NULL,
            exercise TEXT NOT NULL,
            sets INTEGER NOT NULL,
            min_rep_range INTEGER NOT NULL,
            max_rep_range INTEGER NOT NULL,
            rir INTEGER,
            rpe REAL,
            weight REAL NOT NULL,
            superset_group TEXT DEFAULT NULL,
            FOREIGN KEY (exercise) REFERENCES exercises(exercise_name) ON DELETE CASCADE,
            UNIQUE (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)
        )
        """
    )
    
    # Add superset_group column if it doesn't exist (migration for existing databases)
    cols = db.fetch_all("PRAGMA table_info(user_selection)")
    col_names = {row['name'] for row in cols}
    if 'superset_group' not in col_names:
        db.execute_query("ALTER TABLE user_selection ADD COLUMN superset_group TEXT DEFAULT NULL")
        logger.info("Added superset_group column to user_selection table")
    
    # Phase 3: Add execution style columns for AMRAP/EMOM support
    if 'execution_style' not in col_names:
        db.execute_query("ALTER TABLE user_selection ADD COLUMN execution_style TEXT DEFAULT 'standard'")
        logger.info("Added execution_style column to user_selection table")
    if 'time_cap_seconds' not in col_names:
        db.execute_query("ALTER TABLE user_selection ADD COLUMN time_cap_seconds INTEGER DEFAULT NULL")
        logger.info("Added time_cap_seconds column to user_selection table")
    if 'emom_interval_seconds' not in col_names:
        db.execute_query("ALTER TABLE user_selection ADD COLUMN emom_interval_seconds INTEGER DEFAULT NULL")
        logger.info("Added emom_interval_seconds column to user_selection table")
    if 'emom_rounds' not in col_names:
        db.execute_query("ALTER TABLE user_selection ADD COLUMN emom_rounds INTEGER DEFAULT NULL")
        logger.info("Added emom_rounds column to user_selection table")
    
    db.execute_query(
        """
        CREATE INDEX IF NOT EXISTS idx_user_selection_exercise
        ON user_selection(exercise)
        """
    )


def _initialize_workout_log_table(db: DatabaseHandler, *, retain_plan: bool = False) -> None:
    if not retain_plan and os.getenv("TESTING") == "1":
        db.execute_query("DROP TABLE IF EXISTS workout_log")
    else:
        _drop_unsupported_layout(db, "workout_log")

    db.execute_query(
        """
        CREATE TABLE IF NOT EXISTS workout_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workout_plan_id INTEGER,
            routine TEXT NOT NULL,
            exercise TEXT NOT NULL,
            planned_sets INTEGER,
            planned_min_reps INTEGER,
            planned_max_reps INTEGER,
            planned_rir INTEGER,
            planned_rpe REAL,
            planned_weight REAL,
            scored_weight REAL,
            scored_min_reps INTEGER,
            scored_max_reps INTEGER,
            scored_rir INTEGER,
            scored_rpe REAL,
            last_progression_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id) ON DELETE CASCADE
        )
        """
    )


def _backfill_workout_log_plan_ids(db: DatabaseHandler) -> None:
    """Backfill NULL workout_plan_id in workout_log by matching plan fields.

    Legacy rows were inserted without the FK.  We match on the full set of
    planned fields (routine, exercise, sets, rep range, weight, rir, rpe)
    to avoid linking a stale log to a modified plan row.  Ambiguous or
    unmatched rows are left as NULL and a warning is logged with the count.
    """
    try:
        null_count_row = db.fetch_one(
            "SELECT COUNT(*) AS cnt FROM workout_log WHERE workout_plan_id IS NULL"
        )
        null_count = int(null_count_row["cnt"]) if null_count_row else 0
        if null_count == 0:
            return

        logger.info(f"Backfilling workout_plan_id for {null_count} workout_log rows")

        # Update where exactly one user_selection row matches on ALL planned fields.
        # Using COALESCE so that NULL = NULL comparisons don't silently fail.
        db.execute_query(
            """
            UPDATE workout_log
            SET workout_plan_id = (
                SELECT us.id
                FROM user_selection us
                WHERE us.routine       = workout_log.routine
                  AND us.exercise      = workout_log.exercise
                  AND us.sets          = workout_log.planned_sets
                  AND us.min_rep_range = workout_log.planned_min_reps
                  AND us.max_rep_range = workout_log.planned_max_reps
                  AND COALESCE(us.weight, -1) = COALESCE(workout_log.planned_weight, -1)
                  AND COALESCE(us.rir, -1)    = COALESCE(workout_log.planned_rir, -1)
                  AND COALESCE(us.rpe, -1)    = COALESCE(workout_log.planned_rpe, -1)
            )
            WHERE workout_plan_id IS NULL
              AND (
                SELECT COUNT(*)
                FROM user_selection us
                WHERE us.routine       = workout_log.routine
                  AND us.exercise      = workout_log.exercise
                  AND us.sets          = workout_log.planned_sets
                  AND us.min_rep_range = workout_log.planned_min_reps
                  AND us.max_rep_range = workout_log.planned_max_reps
                  AND COALESCE(us.weight, -1) = COALESCE(workout_log.planned_weight, -1)
                  AND COALESCE(us.rir, -1)    = COALESCE(workout_log.planned_rir, -1)
                  AND COALESCE(us.rpe, -1)    = COALESCE(workout_log.planned_rpe, -1)
              ) = 1
            """
        )

        still_null_row = db.fetch_one(
            "SELECT COUNT(*) AS cnt FROM workout_log WHERE workout_plan_id IS NULL"
        )
        still_null = int(still_null_row["cnt"]) if still_null_row else 0
        matched = null_count - still_null
        logger.info(
            f"Backfill complete: {matched} rows matched, {still_null} rows unmatched"
        )
        if still_null > 0:
            logger.warning(
                f"{still_null} workout_log rows could not be matched to a plan row "
                "(ambiguous or deleted plan entries)"
            )
    except Exception:
        logger.exception("Error during workout_log FK backfill")


def _normalize_equipment_values(db: DatabaseHandler) -> None:
    """Ensure equipment values align with canonical normalization rules."""
    try:
        rows = db.fetch_all(
            "SELECT DISTINCT TRIM(equipment) AS equipment FROM exercises "
            "WHERE equipment IS NOT NULL AND TRIM(equipment) <> ''"
        )
    except sqlite3.Error:
        logger.exception("Failed to read distinct equipment values for normalization")
        return

    if not rows:
        return

    changes = 0
    for row in rows:
        original = row.get("equipment")
        if not original:
            continue
        normalised = normalize_equipment(original)
        if normalised is None or normalised == original:
            continue
        try:
            db.execute_query(
                "UPDATE exercises SET equipment = ? WHERE equipment = ?",
                (normalised, original),
            )
            changes += 1
        except sqlite3.Error:
            logger.exception("Failed to normalise equipment value '%s'", original)

    if changes:
        logger.info("Normalised %s equipment label%s", changes, "s" if changes != 1 else "")


def _normalize_muscle_group_values(db: DatabaseHandler) -> None:
    """Standardise muscle group columns to canonical casing and aliases."""
    muscle_columns = (
        "primary_muscle_group",
        "secondary_muscle_group",
        "tertiary_muscle_group",
    )

    for column in muscle_columns:
        try:
            rows = db.fetch_all(
                f"SELECT exercise_name, {column} FROM exercises "
                f"WHERE {column} IS NOT NULL AND TRIM({column}) <> ''"
            )
        except sqlite3.Error:
            logger.exception("Failed to read values for column '%s'", column)
            continue

        if not rows:
            continue

        updates = 0
        for row in rows:
            original = row.get(column)
            if not original:
                continue

            normalised = normalize_muscle(original)
            if normalised is None or normalised == original:
                continue

            try:
                db.execute_query(
                    f"UPDATE exercises SET {column} = ? WHERE exercise_name = ?",
                    (normalised, row.get("exercise_name")),
                )
                updates += 1
            except sqlite3.Error:
                logger.exception(
                    "Failed to normalise %s value '%s' -> '%s' for exercise '%s'",
                    column,
                    original,
                    normalised,
                    row.get("exercise_name"),
                )

        if updates:
            logger.info(
                "Normalised %s %s value%s",
                updates,
                column,
                "s" if updates != 1 else "",
            )


def _trim_exercise_name_whitespace(db: DatabaseHandler) -> None:
    """Trim leading/trailing whitespace from `exercises.exercise_name`.

    The PK lacks `ON UPDATE CASCADE`, so child tables that reference it
    (`exercise_isolated_muscles.exercise_name`, `user_selection.exercise`)
    plus the un-FKed `workout_log.exercise` text column must be updated in
    lockstep. `PRAGMA defer_foreign_keys = ON` defers FK enforcement to
    end-of-transaction; the parent and child updates are issued with
    `commit=False` so they coexist in one open transaction, then this
    function commits the batch via `db.connection.commit()` (the explicit
    commit checks deferred FKs and finalises the trim).
    """
    try:
        rows = db.fetch_all(
            "SELECT exercise_name FROM exercises "
            "WHERE exercise_name != TRIM(exercise_name)"
        )
    except sqlite3.Error:
        logger.exception("Failed to identify whitespace drift in exercise_name")
        return

    if not rows:
        return

    targets: list[tuple[str, str]] = []
    for row in rows:
        original = row.get("exercise_name")
        if not original:
            continue
        trimmed = original.strip()
        if not trimmed or trimmed == original:
            continue
        try:
            collision = db.fetch_one(
                "SELECT 1 FROM exercises "
                "WHERE exercise_name = ? COLLATE NOCASE AND exercise_name != ?",
                (trimmed, original),
            )
        except sqlite3.Error:
            logger.exception(
                "Failed collision check for trimmed exercise_name '%s'", original
            )
            continue
        if collision:
            logger.warning(
                "Skipping whitespace trim of exercise_name '%s': a row named "
                "'%s' already exists",
                original,
                trimmed,
            )
            continue
        targets.append((original, trimmed))

    if not targets:
        return

    try:
        db.execute_query("PRAGMA defer_foreign_keys = ON", commit=False)
        for original, trimmed in targets:
            db.execute_query(
                "UPDATE exercise_isolated_muscles SET exercise_name = ? "
                "WHERE exercise_name = ?",
                (trimmed, original),
                commit=False,
            )
            db.execute_query(
                "UPDATE user_selection SET exercise = ? WHERE exercise = ?",
                (trimmed, original),
                commit=False,
            )
            db.execute_query(
                "UPDATE workout_log SET exercise = ? WHERE exercise = ?",
                (trimmed, original),
                commit=False,
            )
            db.execute_query(
                "UPDATE exercises SET exercise_name = ? WHERE exercise_name = ?",
                (trimmed, original),
                commit=False,
            )
        db.connection.commit()
    except sqlite3.Error:
        logger.exception("Failed to trim whitespace from exercise_name PKs")
        db.connection.rollback()
        return

    logger.info(
        "Trimmed whitespace from %s exercise_name row%s",
        len(targets),
        "s" if len(targets) != 1 else "",
    )


def _repair_known_exercise_metadata(db: DatabaseHandler) -> None:
    """Backfill narrowly vetted catalogue metadata gaps without overwriting data."""
    updates = 0
    for exercise_name, fields in KNOWN_EXERCISE_METADATA_FIXES.items():
        for column, value in fields.items():
            try:
                changed = db.execute_query(
                    f"""
                    UPDATE exercises
                    SET {column} = ?
                    WHERE LOWER(exercise_name) = LOWER(?)
                      AND ({column} IS NULL OR TRIM({column}) = '')
                    """,
                    (value, exercise_name),
                )
                updates += changed
            except sqlite3.Error:
                logger.exception(
                    "Failed to repair %s metadata for exercise '%s'",
                    column,
                    exercise_name,
                )

    if updates:
        logger.info("Repaired %s known exercise metadata value%s", updates, "s" if updates != 1 else "")


def initialize_database(
    force: bool = False, *, db: DatabaseHandler | None = None,
    preserve_catalog: bool = False, preserve_plan: bool = False,
) -> None:
    """Initialise all required tables and supporting indexes.
    
    Thread-safe: Uses locking to prevent concurrent initialization
    which can cause database corruption during Flask auto-reload.
    
    Args:
        force: If True, skip the initialization guard (useful for tests)
    """
    global _INITIALIZATION_COMPLETE

    if db is not None:
        _initialize_base(db, preserve_catalog=preserve_catalog, preserve_plan=preserve_plan)
        return
    
    # Quick check without lock (optimization)
    if _INITIALIZATION_COMPLETE and not force and os.getenv("TESTING") != "1":
        logger.debug("Database already initialized, skipping")
        return
    
    with _INITIALIZATION_LOCK:
        # Double-check after acquiring lock
        if _INITIALIZATION_COMPLETE and not force and os.getenv("TESTING") != "1":
            logger.debug("Database already initialized (verified under lock), skipping")
            return
        
        logger.info("Starting database initialization...")
        
        with DatabaseHandler() as db:
            _initialize_base(db)
        
        _INITIALIZATION_COMPLETE = True
        logger.info("Database initialization complete")


def _initialize_base(
    db: DatabaseHandler, *, preserve_catalog: bool = False, preserve_plan: bool = False,
) -> None:
    markers = preservation_markers(db.connection)
    preserve_catalog = preserve_catalog or CATALOG_MARKER in markers
    preserve_plan = preserve_plan or PLAN_MARKER in markers
    _initialize_exercises_table(db, preserve_ids=preserve_catalog)
    _initialize_isolated_muscles_table(db, preserve_ids=preserve_catalog)
    _initialize_user_selection_table(db, retain_plan=preserve_plan)
    _initialize_workout_log_table(db, retain_plan=preserve_plan)
    if not preserve_plan:
        _backfill_workout_log_plan_ids(db)
    if not preserve_catalog:
        _normalize_equipment_values(db)
        _normalize_muscle_group_values(db)
        _trim_exercise_name_whitespace(db)
        _repair_known_exercise_metadata(db)
        _populate_movement_patterns(db)


def _populate_movement_patterns(db: DatabaseHandler) -> None:
    """Populate movement_pattern and movement_subpattern for exercises that don't have them."""
    try:
        from utils.movement_patterns import classify_exercise
    except ImportError:
        logger.warning("movement_patterns module not available, skipping pattern population")
        return
    
    try:
        rows = db.fetch_all(
            """
            SELECT exercise_name, primary_muscle_group, mechanic 
            FROM exercises 
            WHERE movement_pattern IS NULL OR movement_pattern = ''
            """
        )
    except sqlite3.Error:
        logger.exception("Failed to query exercises for pattern population")
        return
    
    if not rows:
        logger.debug("All exercises already have movement patterns assigned")
        return
    
    updates = 0
    for row in rows:
        exercise_name = row.get("exercise_name")
        if not exercise_name:
            continue
        
        pattern, subpattern = classify_exercise(
            exercise_name,
            row.get("primary_muscle_group"),
            row.get("mechanic"),
        )
        
        if pattern:
            try:
                db.execute_query(
                    """
                    UPDATE exercises 
                    SET movement_pattern = ?, movement_subpattern = ?
                    WHERE exercise_name = ?
                    """,
                    (pattern.value, subpattern.value if subpattern else None, exercise_name),
                )
                updates += 1
            except sqlite3.Error:
                logger.exception(
                    "Failed to update movement pattern for exercise '%s'",
                    exercise_name,
                )
    
    if updates:
        logger.info(
            "Populated movement patterns for %s exercise%s",
            updates,
            "s" if updates != 1 else "",
        )
