"""
Program Backup / Program Library functionality.

Provides snapshot and restore capabilities for the active workout program.
Backups are stored in the program_backups and program_backup_items tables of the
application database. Erase All Data clears both tables with the rest of
OWNED_TABLES_DROP_ORDER (utils/schema_registry.py). It deletes their rows and
the tables stay. Outside test mode, any user data requires a verified
whole-database snapshot before the first delete, regardless of catalog size.
These files live in the auto_backup directory beside the database
(utils/auto_backup.py) and require manual restore.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any, Collection, Dict, List, NamedTuple, Optional, Set

from utils.backup_execution_contract import MISSING_STYLE, check_execution_fields, render_value
from utils.database import DatabaseHandler
from utils.errors import ValidationError
from utils.logger import get_logger
from utils.strength_calibration import delete_all_calibrations
from utils.workout_validation import parse_workout_count, validate_workout_bounds

logger = get_logger()

# Reserved informational label for a backup's payload shape (Testing Strategy D6,
# ADR-008). It is persisted to program_backups.schema_version and returned by the
# API, but nothing reads it to make a decision: restore_backup() is deliberately
# version-blind, and structural compatibility is handled instead by
# _get_column_names() probing the destination columns at restore time.
#
# Changing the program_backup_items payload shape requires all three of:
#   1. bump this constant;
#   2. add an ALTER-based migration in initialize_backup_tables() -- the
#      _EXECUTION_ITEM_COLUMNS loop is the reference shape;
#   3. add the matching branch in restore_backup().
# Version 2 added the four execution columns. Version 1 does not identify one
# payload shape: commit 6b99535 added superset_group without the bump.
BACKUP_SCHEMA_VERSION = 2

# The four execution fields of a plan row, as (column, declared type). In
# program_backup_items all four default to NULL, never to 'standard': NULL means
# "missing", which is how a row saved before version 2 reads (ADR-015).
_EXECUTION_ITEM_COLUMNS = (
    ("execution_style", "TEXT"),
    ("time_cap_seconds", "INTEGER"),
    ("emom_interval_seconds", "INTEGER"),
    ("emom_rounds", "INTEGER"),
)
_EXECUTION_COLUMN_NAMES = tuple(name for name, _ in _EXECUTION_ITEM_COLUMNS)

# The plan-row columns a backup item carries. The first eight exist in every
# user_selection; the rest are added to it by migration, so a backup or a
# restore can meet a user_selection without them.
_REQUIRED_PLAN_COLUMNS = (
    "routine", "exercise", "sets", "min_rep_range", "max_rep_range",
    "rir", "rpe", "weight",
)
_OPTIONAL_PLAN_COLUMNS = ("exercise_order", "superset_group") + _EXECUTION_COLUMN_NAMES
_PLAN_COUNT_COLUMNS = ("sets", "min_rep_range", "max_rep_range")


class BackupRestoreRefused(Exception):
    """A backup holds an execution value restore cannot interpret (ADR-015).

    Raised before any write. Must not derive from ValueError, which the restore
    route answers as NOT_FOUND. ``rows`` has one entry per problem; ``row_count``
    counts backup rows, so a row with two problems counts once. ``item_ids`` has
    one backup item id per offending row, in backup order, and ``restorable_count``
    is how many rows a restore leaving those rows out would write.
    """

    def __init__(
        self,
        backup_name: str,
        rows: List[Dict[str, str]],
        row_count: int,
        *,
        item_ids: List[int],
        restorable_count: int,
    ) -> None:
        super().__init__(
            f"Backup '{backup_name}' was not restored: {row_count} row(s) hold "
            "execution settings that cannot be restored"
        )
        self.backup_name = backup_name
        self.rows = rows
        self.row_count = row_count
        self.item_ids = item_ids
        self.restorable_count = restorable_count


RESTORE_CONFIRMATION_STALE = "RESTORE_CONFIRMATION_STALE"
NOTHING_TO_RESTORE = "NOTHING_TO_RESTORE"


class BackupLeaveOutRefused(Exception):
    """A restore leaving out the refused rows cannot go ahead (#819).

    Raised before any write. ``reason`` is ``RESTORE_CONFIRMATION_STALE`` when
    ids were sent but the backup no longer has refused rows, or
    ``NOTHING_TO_RESTORE`` when leaving them out would write no row. Like
    ``BackupRestoreRefused``, it must not derive from ValueError.
    """

    def __init__(self, backup_name: str, reason: str) -> None:
        super().__init__(f"Backup '{backup_name}' was not restored: {reason}")
        self.backup_name = backup_name
        self.reason = reason


BACKUP_CONTENTS_MISSING = "BACKUP_CONTENTS_MISSING"


class BackupContentsMissing(Exception):
    """A backup's header counts items but none are stored (#1025).

    Raised before any write. Like ``BackupRestoreRefused``, it must not derive
    from ValueError. A backup saved from an empty plan has an ``item_count`` of 0
    and does not raise this.
    """

    def __init__(self, backup_name: str, item_count: int) -> None:
        super().__init__(
            f"Backup '{backup_name}' was not restored: none of its {item_count} item(s) are stored"
        )
        self.backup_name = backup_name
        self.item_count = item_count


class _RefusedItem(NamedTuple):
    item_id: int
    routine: str
    exercise: str
    problems: List[Dict[str, str]]


class BackupRestoreResult(NamedTuple):
    data: Dict[str, Any]
    missing_row_count: int
    invalid_row_count: int


def initialize_backup_tables(db: Optional[DatabaseHandler] = None) -> None:
    """Create the backup tables if they don't exist.
    
    Creates two tables:
    - program_backups: Header/metadata for each backup
    - program_backup_items: Individual items (user_selection rows) for each backup
    """
    should_close = False
    if db is None:
        db = DatabaseHandler()
        should_close = True
    
    try:
        # Create backup header table
        db.execute_query("""
            CREATE TABLE IF NOT EXISTS program_backups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                note TEXT,
                backup_type TEXT NOT NULL DEFAULT 'manual',
                schema_version INTEGER NOT NULL DEFAULT 1,
                item_count INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(name, created_at)
            )
        """)
        
        # Create backup items table with FK to header
        db.execute_query("""
            CREATE TABLE IF NOT EXISTS program_backup_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id INTEGER NOT NULL,
                routine TEXT NOT NULL,
                exercise TEXT NOT NULL,
                sets INTEGER NOT NULL,
                min_rep_range INTEGER NOT NULL,
                max_rep_range INTEGER NOT NULL,
                rir INTEGER,
                rpe REAL,
                weight REAL NOT NULL,
                exercise_order INTEGER,
                superset_group TEXT DEFAULT NULL,
                execution_style TEXT DEFAULT NULL,
                time_cap_seconds INTEGER DEFAULT NULL,
                emom_interval_seconds INTEGER DEFAULT NULL,
                emom_rounds INTEGER DEFAULT NULL,
                FOREIGN KEY (backup_id) REFERENCES program_backups(id) ON DELETE CASCADE
            )
        """)
        
        # Add superset_group column if it doesn't exist (migration for existing backup tables)
        cols = db.fetch_all("PRAGMA table_info(program_backup_items)")
        col_names = {row['name'] for row in cols}
        if 'superset_group' not in col_names:
            db.execute_query("ALTER TABLE program_backup_items ADD COLUMN superset_group TEXT DEFAULT NULL")
            logger.debug("Added superset_group column to program_backup_items table")

        # Add the execution columns to an existing backup table. They default to
        # NULL, so rows saved before them read as missing and none is rewritten.
        for column, declared_type in _EXECUTION_ITEM_COLUMNS:
            if column not in col_names:
                db.execute_query(
                    f"ALTER TABLE program_backup_items ADD COLUMN {column} {declared_type} DEFAULT NULL"
                )
                logger.debug(f"Added {column} column to program_backup_items table")
        
        # Create indexes for efficient lookups
        db.execute_query("""
            CREATE INDEX IF NOT EXISTS idx_backup_items_backup_id 
            ON program_backup_items(backup_id)
        """)
        
        db.execute_query("""
            CREATE INDEX IF NOT EXISTS idx_backups_type 
            ON program_backups(backup_type)
        """)
        
        db.execute_query("""
            CREATE INDEX IF NOT EXISTS idx_backups_created_at 
            ON program_backups(created_at DESC)
        """)
        
        logger.debug("Backup tables initialized successfully")
    except sqlite3.Error:
        logger.exception("Failed to initialize backup tables")
        raise
    finally:
        if should_close:
            db.close()


def _get_column_names(db: DatabaseHandler, table: str) -> Set[str]:
    """Return the names of a table's columns; empty if they cannot be read."""
    try:
        columns = db.fetch_all(f"PRAGMA table_info({table})")
        return {col['name'] for col in columns}
    except sqlite3.Error:
        return set()


def _backup_metadata(row: Dict[str, Any]) -> Dict[str, Any]:
    """Return ``created_at`` as offset-less ISO 8601; Flask would label naive local time GMT (#843)."""
    created_at = row['created_at']
    if isinstance(created_at, datetime):
        row['created_at'] = created_at.isoformat()
    return row


def create_backup(
    name: str,
    note: Optional[str] = None,
    backup_type: str = "manual",
    db: Optional[DatabaseHandler] = None
) -> Dict[str, Any]:
    """
    Create a backup (snapshot) of the current active program.
    
    Args:
        name: Required name for the backup
        note: Optional note/description
        backup_type: 'manual' (user-initiated) or 'auto' (system-initiated)
        db: Optional shared database handler for callers managing a transaction
    
    Returns:
        Dict with backup metadata including id, name, item_count, etc.
    
    Raises:
        ValueError: If name is empty
        sqlite3.Error: On database errors
    """
    if not name or not name.strip():
        raise ValidationError("Backup name is required")

    name = name.strip()
    if len(name) > 100:
        raise ValidationError("Backup name must be 100 characters or fewer")

    if note is not None:
        note = note.strip()
        if len(note) > 500:
            raise ValidationError("Backup note must be 500 characters or fewer")
        note = note or None
    
    should_close = False
    if db is None:
        db = DatabaseHandler()
        db.__enter__()
        should_close = True

    # When we own the connection, wrap the header insert and all item inserts
    # in a single transaction (mirrors restore_backup's BEGIN IMMEDIATE /
    # commit / rollback shape) so a crash mid-insert leaves no partial
    # backup. When a caller supplies its own `db`, that caller owns the
    # transaction (e.g. a caller that already holds a BEGIN IMMEDIATE), so we
    # just write uncommitted and let it commit.
    own_transaction = should_close

    try:
        if own_transaction:
            db.execute_query("BEGIN IMMEDIATE", commit=False)

        # Check if user_selection table exists
        table_check = db.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='user_selection'"
        )
        if not table_check:
            logger.warning("user_selection table does not exist, creating empty backup")
            items = []
        else:
            # Select each optional column user_selection has; one it lacks is
            # stored as NULL. Values are copied as stored, with no validation.
            plan_columns = _get_column_names(db, 'user_selection')
            has_order = 'exercise_order' in plan_columns
            select_cols = ", ".join(
                _REQUIRED_PLAN_COLUMNS
                + tuple(col for col in _OPTIONAL_PLAN_COLUMNS if col in plan_columns)
            )
            order_clause = "ORDER BY exercise_order, routine, exercise" if has_order else "ORDER BY routine, exercise"
            
            # Fetch all items from active program
            items = db.fetch_all(f"""
                SELECT {select_cols}
                FROM user_selection
                {order_clause}
            """)
        
        item_count = len(items)
        created_at = datetime.now()

        # Create backup header
        db.execute_query("""
            INSERT INTO program_backups (name, note, backup_type, schema_version, item_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (name, note, backup_type, BACKUP_SCHEMA_VERSION, item_count, created_at), commit=False)
        
        # Get the newly created backup ID
        result = db.fetch_one("SELECT last_insert_rowid() as id")
        if not result:
            raise RuntimeError("Failed to retrieve backup ID after insert")
        backup_id = result['id']
        
        # Insert all items
        if items:
            for item in items:
                db.execute_query("""
                    INSERT INTO program_backup_items 
                    (backup_id, routine, exercise, sets, min_rep_range, max_rep_range, 
                     rir, rpe, weight, exercise_order, superset_group,
                     execution_style, time_cap_seconds, emom_interval_seconds, emom_rounds)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    backup_id,
                    item.get('routine'),
                    item.get('exercise'),
                    item.get('sets'),
                    item.get('min_rep_range'),
                    item.get('max_rep_range'),
                    item.get('rir'),
                    item.get('rpe'),
                    item.get('weight'),
                    item.get('exercise_order'),  # Will be None if column doesn't exist
                    item.get('superset_group'),  # Will be None if column doesn't exist
                    # The four execution fields, likewise None if the column doesn't exist
                    item.get('execution_style'),
                    item.get('time_cap_seconds'),
                    item.get('emom_interval_seconds'),
                    item.get('emom_rounds'),
                ), commit=False)

        if own_transaction:
            db.connection.commit()

        logger.info(
            "Backup created successfully",
            extra={
                'backup_id': backup_id,
                'backup_name': name,
                'backup_type': backup_type,
                'item_count': item_count
            }
        )
        
        return {
            'id': backup_id,
            'name': name,
            'note': note,
            'backup_type': backup_type,
            'schema_version': BACKUP_SCHEMA_VERSION,
            'item_count': item_count,
            'created_at': created_at.isoformat()
        }
    except BaseException as exc:
        if own_transaction:
            db.connection.rollback()
        if should_close:
            db.__exit__(type(exc), exc, exc.__traceback__)
            should_close = False
        raise
    finally:
        if should_close:
            db.__exit__(None, None, None)


def update_backup_metadata(
    backup_id: int,
    name: Optional[str] = None,
    note: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Update the editable metadata for a backup.

    Args:
        backup_id: The ID of the backup to update
        name: Optional new backup name
        note: Optional new backup note

    Returns:
        Updated backup metadata, or None if the backup does not exist

    Raises:
        ValueError: If neither field is provided or validation fails
        sqlite3.Error: On database errors
    """
    if name is None and note is None:
        raise ValidationError("At least one of 'name' or 'note' must be provided")

    with DatabaseHandler() as db:
        existing = db.fetch_one(
            """
            SELECT id, name, note, backup_type, schema_version, item_count, created_at
            FROM program_backups
            WHERE id = ?
            """,
            (backup_id,),
        )

        if not existing:
            return None

        updates = []
        params = []

        if name is not None:
            normalized_name = name.strip()
            if not normalized_name:
                raise ValidationError("Backup name is required")
            if len(normalized_name) > 100:
                raise ValidationError("Backup name must be 100 characters or fewer")
            updates.append("name = ?")
            params.append(normalized_name)

        if note is not None:
            normalized_note = note.strip()
            if len(normalized_note) > 500:
                raise ValidationError("Backup note must be 500 characters or fewer")
            updates.append("note = ?")
            params.append(normalized_note or None)

        db.execute_query(
            f"UPDATE program_backups SET {', '.join(updates)} WHERE id = ?",
            tuple(params + [backup_id]),
        )

        row = db.fetch_one(
            """
            SELECT id, name, note, backup_type, schema_version, item_count, created_at
            FROM program_backups
            WHERE id = ?
            """,
            (backup_id,),
        )

        return _backup_metadata(dict(row)) if row else None


def list_backups() -> List[Dict[str, Any]]:
    """
    List all saved program backups.
    
    Returns:
        List of backup metadata dicts, ordered by created_at DESC
    """
    with DatabaseHandler() as db:
        backups = db.fetch_all("""
            SELECT id, name, note, backup_type, schema_version, item_count, created_at
            FROM program_backups
            ORDER BY created_at DESC
        """)
        
        return [_backup_metadata(dict(b)) for b in backups]


def get_backup_details(backup_id: int) -> Optional[Dict[str, Any]]:
    """
    Get detailed information about a specific backup, including its items.
    
    Args:
        backup_id: The ID of the backup to retrieve
    
    Returns:
        Dict with backup metadata and items, or None if not found
    """
    with DatabaseHandler() as db:
        # Get backup header
        backup = db.fetch_one("""
            SELECT id, name, note, backup_type, schema_version, item_count, created_at
            FROM program_backups
            WHERE id = ?
        """, (backup_id,))
        
        if not backup:
            return None
        
        # Get backup items
        items = db.fetch_all("""
            SELECT routine, exercise, sets, min_rep_range, max_rep_range, 
                   rir, rpe, weight, exercise_order, superset_group
            FROM program_backup_items
            WHERE backup_id = ?
            ORDER BY exercise_order, routine, exercise
        """, (backup_id,))
        
        result = _backup_metadata(dict(backup))
        result['items'] = [dict(item) for item in items]
        
        return result


def _validate_restore_item(item: Dict[str, Any]) -> Optional[str]:
    """Return a user-facing reason a backup item cannot be restored, or ``None``.

    Applies the canonical bounds to the plan counts, weight and RIR. ``rir`` is
    the only nullable one of these columns in program_backup_items, so it is
    omitted -- left UNSET -- when and only when it is exactly ``None``; an empty
    string stays present and is rejected. ``allow_null`` is deliberately not used:
    it maps ``""`` onto null, which would let a blank pass the bounds check and
    then land in a NOT NULL column under SQLite's type affinity.
    """
    fields: Dict[str, Any] = {
        'weight': item.get('weight'),
        'min_reps': item.get('min_rep_range'),
        'max_reps': item.get('max_rep_range'),
        'sets': item.get('sets'),
    }
    rir = item.get('rir')
    if rir is not None:
        fields['rir'] = rir

    return validate_workout_bounds(**fields, rep_minimum=1, allow_null=False)


def _restore_value(item: Dict[str, Any], column: str) -> Any:
    """Return the value to insert for one column of a validated backup item."""
    value = item.get(column)
    if column == 'execution_style' and value is None:
        return MISSING_STYLE
    if column in _PLAN_COUNT_COLUMNS:
        return parse_workout_count(value, 1)[0]
    return value


def restore_backup(backup_id: int) -> Dict[str, Any]:
    """Restore a backup and return its existing result fields."""
    return restore_backup_with_counts(backup_id).data


def restore_backup_with_counts(
    backup_id: int,
    leave_out_item_ids: Optional[Collection[int]] = None,
) -> BackupRestoreResult:
    """
    Restore a backup to the active program (replace mode).

    Every item is classified before anything is written. If an item that would
    be restored holds an execution value the contract refuses, the whole restore
    is refused (ADR-015), unless ``leave_out_item_ids`` names exactly the refused
    items: those are then left out and reported in ``invalid`` (#819). Otherwise
    this will:
    1. Clear the current workout_log, learned strength and user_selection entries
    2. Insert restorable backup items, skipping missing exercises and invalid bounds

    Args:
        backup_id: The ID of the backup to restore
        leave_out_item_ids: The refused backup item ids to leave out, as reported
            by ``BackupRestoreRefused.item_ids``; ``None`` for a normal restore

    Returns:
        Restore data and actual skipped row counts. The data contains:
        - restored_count: Number of items successfully restored
        - skipped: List of exercises that were skipped (missing from catalog)
        - invalid: List of rows skipped for invalid workout bounds, then the
          rows left out
        - backup_name: Name of the restored backup
        - backup_id: ID of the restored backup

    Raises:
        ValueError: If backup_id is invalid
        BackupContentsMissing: Before any write and ahead of the refusals below,
            if the backup was saved with items but none are stored
        BackupRestoreRefused: Before any write, if a restorable item is refused
            and ``leave_out_item_ids`` does not name exactly the refused items
        BackupLeaveOutRefused: Before any write, if ``leave_out_item_ids`` is
            given but nothing is refused, or leaving the rows out restores nothing
    """
    with DatabaseHandler() as db:
        # Verify backup exists
        backup = db.fetch_one("""
            SELECT id, name, item_count
            FROM program_backups
            WHERE id = ?
        """, (backup_id,))
        
        if not backup:
            raise ValidationError(f"Backup with id {backup_id} not found")
        
        backup_name = backup['name']
        
        # Get backup items
        items = db.fetch_all("""
            SELECT id, routine, exercise, sets, min_rep_range, max_rep_range,
                   rir, rpe, weight, exercise_order, superset_group,
                   execution_style, time_cap_seconds, emom_interval_seconds, emom_rounds
            FROM program_backup_items
            WHERE backup_id = ?
        """, (backup_id,))

        # Restoring this would clear the plan and log and insert nothing.
        if not items and backup['item_count'] > 0:
            logger.warning(
                "Backup restore refused: the backup has lost its contents",
                extra={'backup_id': backup_id, 'item_count': backup['item_count']},
            )
            raise BackupContentsMissing(backup_name, backup['item_count'])

        # Get list of valid exercises from catalog
        valid_exercises = db.fetch_all("""
            SELECT exercise_name FROM exercises
        """)
        valid_exercise_names = {row['exercise_name'] for row in valid_exercises}
        
        # An optional column the destination lacks is left out of the INSERT.
        # The column names, the placeholders and each row's parameters all come
        # from this one tuple, so their order cannot drift apart.
        destination_columns = _get_column_names(db, 'user_selection')
        insert_columns = _REQUIRED_PLAN_COLUMNS + tuple(
            column for column in _OPTIONAL_PLAN_COLUMNS if column in destination_columns
        )
        insert_sql = (
            f"INSERT INTO user_selection ({', '.join(insert_columns)}) "
            f"VALUES ({', '.join('?' for _ in insert_columns)})"
        )

        # Classify every item before anything is written.
        restorable = []
        skipped = []
        invalid = []
        refused_items: List[_RefusedItem] = []

        for item in items:
            exercise_name = item.get('exercise')

            # Check if exercise exists in catalog (FK constraint)
            if exercise_name not in valid_exercise_names:
                skipped.append(exercise_name)
                logger.warning(
                    f"Skipping exercise during restore: '{exercise_name}' not in catalog"
                )
                continue

            # A backup predating validate_workout_bounds can carry values the plan
            # routes reject. Skip that row rather than writing it: a non-numeric rep
            # range reaches six downstream sites, where it can cause failures and
            # silent miscalculation (FINDING-1).
            bounds_error = _validate_restore_item(item)
            if bounds_error:
                invalid.append({
                    'routine': item.get('routine'),
                    'exercise': exercise_name,
                    'reason': bounds_error,
                })
                logger.warning(
                    "Skipping exercise during restore: invalid bounds",
                    extra={'exercise': exercise_name, 'reason': bounds_error},
                )
                continue

            # Only a row that would be written can refuse the restore.
            problems = check_execution_fields(item)
            if problems:
                routine = item.get('routine')
                refused_items.append(_RefusedItem(
                    item_id=item['id'],
                    routine=render_value(routine) if isinstance(routine, bytes) else str(routine),
                    exercise=str(exercise_name),
                    problems=problems,
                ))
                continue

            restorable.append(item)

        # Every refusal below is raised before BEGIN IMMEDIATE, so no write
        # statement has been issued. Leaving rows out is bound to the refused
        # item ids, never to a count, so it cannot leave out a different row.
        refused_ids = [refused.item_id for refused in refused_items]
        leaves_out_refused = (
            leave_out_item_ids is not None and set(leave_out_item_ids) == set(refused_ids)
        )
        if not leaves_out_refused and refused_items:
            refused_rows = [
                {'routine': refused.routine, 'exercise': refused.exercise, **problem}
                for refused in refused_items
                for problem in refused.problems
            ]
            logger.warning(
                "Backup restore refused: execution values cannot be restored",
                extra={
                    'backup_id': backup_id,
                    'backup_name': backup_name,
                    'refused_row_count': len(refused_items),
                    'problem_count': len(refused_rows),
                },
            )
            raise BackupRestoreRefused(
                backup_name,
                refused_rows,
                len(refused_items),
                item_ids=refused_ids,
                restorable_count=len(restorable),
            )
        if not leaves_out_refused and leave_out_item_ids is not None:
            logger.warning(
                "Backup restore refused: the backup has no refused rows to leave out",
                extra={'backup_id': backup_id, 'backup_name': backup_name},
            )
            raise BackupLeaveOutRefused(backup_name, RESTORE_CONFIRMATION_STALE)
        if leaves_out_refused and not restorable:
            logger.warning(
                "Backup restore refused: leaving rows out would restore nothing",
                extra={
                    'backup_id': backup_id,
                    'backup_name': backup_name,
                    'left_out_count': len(refused_ids),
                },
            )
            raise BackupLeaveOutRefused(backup_name, NOTHING_TO_RESTORE)

        # Refused items reach this point only when the caller left exactly them
        # out. The rendered routine is reported: a blob would not serialize.
        for refused in refused_items:
            invalid.append({
                'routine': refused.routine,
                'exercise': refused.exercise,
                'reason': "; ".join(problem['problem'] for problem in refused.problems),
            })

        try:
            db.execute_query("BEGIN IMMEDIATE", commit=False)

            # Clear current active program (user_selection)
            # FK CASCADE from user_selection also clears workout_log; explicit DELETE documents intent.
            db.execute_query("DELETE FROM workout_log", commit=False)
            # Restoring even a subset discards all history, including unlinked sets.
            delete_all_calibrations(db=db)
            db.execute_query("DELETE FROM user_selection", commit=False)

            # One INSERT per row, never executemany. A missing style is written
            # as MISSING_STYLE; a missing timing value stays NULL. Counts are
            # written as the integers validation parsed, as plan writes do.
            for item in restorable:
                params = tuple(
                    _restore_value(item, column) for column in insert_columns
                )
                db.execute_query(insert_sql, params, commit=False)
            # An ignored deletion must not let the next score learn from old sets.
            remaining = db.fetch_one(
                "SELECT EXISTS (SELECT 1 FROM workout_log) "
                "OR EXISTS (SELECT 1 FROM learned_strength_calibrations) AS found"
            )
            if remaining is None or remaining["found"]:
                raise RuntimeError("Restore left history or learned strength behind")
            db.connection.commit()
        except sqlite3.Error:
            db.connection.rollback()
            raise

        restored_count = len(restorable)
        missing_row_count = len(skipped)
        invalid_row_count = len(invalid)

        # Normalize skipped entries while preserving order
        skipped_unique = list(dict.fromkeys(skipped))
        
        logger.info(
            "Backup restored successfully",
            extra={
                'backup_id': backup_id,
                'backup_name': backup_name,
                'restored_count': restored_count,
                'skipped_count': missing_row_count,
                'invalid_count': invalid_row_count,
                'left_out_count': len(refused_items),
            }
        )

        result = {
            'backup_id': backup_id,
            'backup_name': backup_name,
            'restored_count': restored_count,
            'skipped': skipped_unique,
            'invalid': invalid
        }
        return BackupRestoreResult(result, missing_row_count, invalid_row_count)


def delete_backup(backup_id: int) -> bool:
    """
    Delete a backup and all its items.
    
    Args:
        backup_id: The ID of the backup to delete
    
    Returns:
        True if deletion was successful, False if backup not found
    """
    with DatabaseHandler() as db:
        # Check if backup exists
        backup = db.fetch_one("""
            SELECT id, name FROM program_backups WHERE id = ?
        """, (backup_id,))
        
        if not backup:
            logger.warning(f"Attempted to delete non-existent backup: {backup_id}")
            return False
        
        backup_name = backup['name']
        
        # Delete backup items first (cascading delete should handle this, but be explicit)
        # commit=False: the header delete below commits both as one transaction, so a
        # failing header delete rolls the items delete back too.
        db.execute_query("""
            DELETE FROM program_backup_items WHERE backup_id = ?
        """, (backup_id,), commit=False)

        # Delete backup header (commits the items delete as well)
        db.execute_query("""
            DELETE FROM program_backups WHERE id = ?
        """, (backup_id,))
        
        logger.info(
            "Backup deleted successfully",
            extra={
                'backup_id': backup_id,
                'backup_name': backup_name
            }
        )
        
        return True


def prune_auto_backups(keep_count: int = 10, db: Optional[DatabaseHandler] = None) -> int:
    """Delete auto-backups beyond the latest keep_count. Manual backups are never touched.

    Returns the number of rows deleted.
    """
    should_close = False
    if db is None:
        db = DatabaseHandler()
        db.__enter__()
        should_close = True

    try:
        rowcount = db.execute_query(
            """
            DELETE FROM program_backups
             WHERE backup_type = 'auto'
               AND id NOT IN (
                     SELECT id FROM program_backups
                      WHERE backup_type = 'auto'
                      ORDER BY created_at DESC
                      LIMIT ?
                   )
            """,
            (keep_count,),
            commit=should_close,
        )
        logger.info("Pruned auto-backups", extra={'kept': keep_count, 'deleted': rowcount})
        return rowcount
    except BaseException as exc:
        if should_close:
            db.__exit__(type(exc), exc, exc.__traceback__)
            should_close = False
        raise
    finally:
        if should_close:
            db.__exit__(None, None, None)


def get_latest_auto_backup() -> Optional[Dict[str, Any]]:
    """
    Get the most recent auto-backup.
    
    Returns:
        Backup metadata dict or None if no auto-backups exist
    """
    with DatabaseHandler() as db:
        backup = db.fetch_one("""
            SELECT id, name, note, backup_type, schema_version, item_count, created_at
            FROM program_backups
            WHERE backup_type = 'auto'
            ORDER BY created_at DESC
            LIMIT 1
        """)
        
        return _backup_metadata(dict(backup)) if backup else None


def get_active_program_count() -> int:
    """
    Get the number of items in the current active program.
    
    Returns:
        Number of items in user_selection, or 0 if table doesn't exist
    """
    with DatabaseHandler() as db:
        table_check = db.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='user_selection'"
        )
        
        if not table_check:
            return 0
        
        result = db.fetch_one("SELECT COUNT(*) as count FROM user_selection")
        return result['count'] if result else 0
