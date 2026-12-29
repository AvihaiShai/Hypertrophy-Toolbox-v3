"""Workout-log mutation and calibration-trigger orchestration.

Extracted from ``routes/workout_log.py`` (WP1.5). Routes parse/validate HTTP
input and shape responses; the persistence writes, bounds checks, and the
learned-calibration recompute/invalidate orchestration live here.

Behaviour is identical to the previous in-route implementation: the same
``DatabaseHandler`` usage, the same calibration functions called in the same
order under the same conditions, and the same guard so a calibration failure
never rolls back the user's log write. :func:`clear_all_logs` differs: it deletes
the logs and the values learned from them together, or neither.
"""
from __future__ import annotations

from typing import Any, NamedTuple, Optional

from utils.database import DatabaseHandler
from utils.logger import get_logger
from utils.plan_action_transaction import plan_action_transaction
from utils.strength_calibration import (
    delete_all_calibrations,
    recompute_calibration_after_log,
    update_calibration_for_exercise,
)
from utils.workout_validation import (
    UNSET,
    parse_effort_pair,
    parse_workout_count,
    rep_bound_for_update,
    validate_workout_bounds,
)

logger = get_logger()

VALID_UPDATE_FIELDS = {
    "scored_weight", "scored_min_reps", "scored_max_reps",
    "scored_rir", "scored_rpe", "last_progression_date",
}


class WorkoutLogServiceError(Exception):
    """A user-facing failure the route maps straight to ``error_response()``.

    Carries the exact ``code``/``message``/``status_code`` the route emitted
    inline before the extraction, so response envelopes are unchanged.
    """

    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def update_log_entry(log_id: Any, updates: dict) -> Optional[dict]:
    """Apply a workout-log update and recompute learned calibration.

    Returns the calibration summary to surface (only after a *scored* change)
    or ``None``. Raises :class:`WorkoutLogServiceError` for the no-valid-fields,
    not-found, and bounds-validation outcomes.
    """
    valid_updates = {k: v for k, v in updates.items() if k in VALID_UPDATE_FIELDS}

    if not valid_updates:
        raise WorkoutLogServiceError("VALIDATION_ERROR", "No valid fields to update", 400)

    scored_changed = any(k.startswith("scored_") for k in valid_updates)

    calibration = None
    with DatabaseHandler() as db:
        # Check if log entry exists
        check_query = (
            "SELECT id, exercise, scored_min_reps, scored_max_reps "
            "FROM workout_log WHERE id = ?"
        )
        existing = db.fetch_one(check_query, (log_id,))
        if not existing:
            raise WorkoutLogServiceError(
                "NOT_FOUND", f"Workout log entry with ID {log_id} not found", 404
            )

        effort, error = parse_effort_pair(valid_updates, operation="log")
        if error:
            raise WorkoutLogServiceError("VALIDATION_ERROR", error, 400)
        valid_updates.update(effort)

        min_reps = max_reps = UNSET
        if "scored_min_reps" in valid_updates or "scored_max_reps" in valid_updates:
            min_reps = rep_bound_for_update(valid_updates, existing, "scored_min_reps", minimum=0)
            max_reps = rep_bound_for_update(valid_updates, existing, "scored_max_reps", minimum=0)
        bounds_error = validate_workout_bounds(
            weight=valid_updates.get("scored_weight", UNSET),
            min_reps=min_reps,
            max_reps=max_reps,
            rep_minimum=0,
            allow_null=True,
        )
        if bounds_error:
            raise WorkoutLogServiceError("VALIDATION_ERROR", bounds_error, 400)

        for field in ("scored_min_reps", "scored_max_reps"):
            if field in valid_updates:
                value = valid_updates[field]
                valid_updates[field] = None if value is None or value == "" else parse_workout_count(value, 0)[0]

        assignments = ", ".join(f"{field} = ?" for field in valid_updates)
        params = (*valid_updates.values(), log_id)
        changed = db.execute_query(
            f"UPDATE workout_log SET {assignments} WHERE id = ?", params
        )
        # #1100: a Backup Restore or Clear Plan in another tab can delete the
        # entry between the read above and this write. Nothing was saved then,
        # and nothing was learned from it.
        if not changed:
            raise WorkoutLogServiceError(
                "NOT_FOUND", f"Workout log entry with ID {log_id} not found", 404
            )

        # Recompute learned calibration from the updated logs, reusing the
        # open handler (plan §"DatabaseHandler Requirement"). Guarded so a
        # calibration failure never rolls back the user's log write. Only a
        # scored change is a "meaningful log update" worth notifying about
        # (plan §"Notifications").
        try:
            summary = recompute_calibration_after_log(existing["exercise"], db=db)
            if scored_changed:
                calibration = summary
        except Exception:
            logger.exception(
                "Calibration recompute failed for log %s; log update preserved", log_id
            )

    logger.info(f"Updated workout log {log_id}")
    return calibration


def delete_log_entry(log_id: Any) -> None:
    """Delete a workout-log entry and invalidate/recompute its calibration.

    Raises :class:`WorkoutLogServiceError` (``NOT_FOUND``) when the entry is
    missing.
    """
    with DatabaseHandler() as db:
        # Check if log entry exists
        check_query = "SELECT id, exercise FROM workout_log WHERE id = ?"
        existing = db.fetch_one(check_query, (log_id,))
        if not existing:
            raise WorkoutLogServiceError(
                "NOT_FOUND", f"Workout log entry with ID {log_id} not found", 404
            )

        query = "DELETE FROM workout_log WHERE id = ?"
        # A plan replacement can remove the entry after the lookup. Recomputing
        # from surviving scores would undo a manual calibration reset (#1100).
        if not db.execute_query(query, (log_id,)):
            raise WorkoutLogServiceError(
                "NOT_FOUND", f"Workout log entry with ID {log_id} not found", 404
            )

        # Recompute against the remaining logs; clears the calibration row
        # when the deleted set was the last usable one (invalidate-on-delete).
        try:
            update_calibration_for_exercise(existing["exercise"], db=db)
        except Exception:
            logger.exception(
                "Calibration recompute failed after deleting log %s", log_id
            )

    logger.info(f"Deleted workout log {log_id}")


def update_progression_date_entry(log_id: Any, new_date: Any) -> None:
    """Update the last progression date for a workout-log entry.

    Raises :class:`WorkoutLogServiceError` (``NOT_FOUND``) when the entry is
    missing.
    """
    query = "UPDATE workout_log SET last_progression_date = ? WHERE id = ?"
    with DatabaseHandler() as db:
        # Check if log entry exists
        check_query = "SELECT id FROM workout_log WHERE id = ?"
        existing = db.fetch_one(check_query, (log_id,))
        if not existing:
            raise WorkoutLogServiceError(
                "NOT_FOUND", f"Workout log entry with ID {log_id} not found", 404
            )

        # #1100: the entry can be deleted between the read above and this write.
        if not db.execute_query(query, (new_date, log_id)):
            raise WorkoutLogServiceError(
                "NOT_FOUND", f"Workout log entry with ID {log_id} not found", 404
            )

    logger.info(f"Updated progression date for log {log_id}")


class ClearedLog(NamedTuple):
    """How many workout-log entries and learned calibrations Clear Log removed."""

    entries: int
    learned: int


def clear_all_logs() -> ClearedLog:
    """Delete every workout-log entry and every value learned from them.

    Both deletes are saved together, and any failure leaves both tables as they
    were. Learned values go even when the log is already empty, because Clear Log
    used to leave them behind (#1027).
    """
    with plan_action_transaction() as db:
        entries = db.execute_query("DELETE FROM workout_log", commit=False)
        learned = delete_all_calibrations(db=db)
        left = db.fetch_one(
            "SELECT EXISTS (SELECT 1 FROM workout_log) "
            "OR EXISTS (SELECT 1 FROM learned_strength_calibrations) AS found"
        )
        if left is None or left["found"]:
            raise RuntimeError("Clear Log left rows behind; nothing was cleared")

    logger.info(f"Cleared {entries} entries and {learned} learned calibrations with the workout log")
    return ClearedLog(entries, learned)
