"""Transactional deletion of plan exercises and their linked workout logs."""
from typing import Any, LiteralString, NamedTuple, Optional

from utils import supersets as superset_service
from utils.database import DatabaseHandler
from utils.plan_action_transaction import plan_action_transaction
from utils.strength_calibration import reconcile_removed_logs


class RemovedPlanExercise(NamedTuple):
    """The removed row's ``routine`` and ``exercise``, verbatim from the database.

    ``remaining_ids`` are the sorted plan row ids still in exactly that routine.
    """

    routine: Any
    exercise: Any
    remaining_ids: list[int]


def delete_linked_logs(
    db: DatabaseHandler, predicate: LiteralString, params: tuple = (),
) -> set[str]:
    """Capture and delete the same logs inside the caller's plan transaction.

    Plan rows can have been renamed or replaced since logging. Only the log
    knows which learned exercise used that observation.
    """
    if not db.connection.in_transaction:
        raise RuntimeError("Deleting linked logs requires an open transaction")
    rows = db.fetch_all(f"SELECT DISTINCT exercise FROM workout_log WHERE {predicate}", params)
    db.execute_query(f"DELETE FROM workout_log WHERE {predicate}", params, commit=False)
    return {row["exercise"] for row in rows}


def clear_workout_plan() -> None:
    """Delete all plan rows and only the log rows linked to them."""
    with plan_action_transaction() as db:
        affected = delete_linked_logs(db, "workout_plan_id IN (SELECT id FROM user_selection)")
        db.execute_query("DELETE FROM user_selection", commit=False)
        reconcile_removed_logs(affected, db=db)


def remove_plan_exercise(exercise_id: Any) -> Optional[RemovedPlanExercise]:
    """Delete one ``user_selection`` row and its ``workout_log`` rows.

    ``exercise_id`` is the caller-validated id exactly as sent. It is passed on
    unchanged to the superset service for unlinking and logging. Returns ``None``,
    having written nothing, when no row has that id. Exceptions propagate unchanged.
    """
    with plan_action_transaction() as db_handler:
        exercise_info = db_handler.fetch_one(
            "SELECT routine, exercise, superset_group FROM user_selection WHERE id = ?",
            (int(exercise_id),)
        )
        if not exercise_info:
            return None
        superset_group = exercise_info.get('superset_group')
        if superset_group:
            superset_service.unlink_partner_for_removal(db_handler, exercise_id, superset_group)
        affected = delete_linked_logs(db_handler, "workout_plan_id = ?", (int(exercise_id),))
        db_handler.execute_query(
            "DELETE FROM user_selection WHERE id = ?", (int(exercise_id),), commit=False
        )
        reconcile_removed_logs(affected, db=db_handler)
        # Another tab's edit must not separate this read from the delete.
        remaining = db_handler.fetch_all(
            "SELECT id FROM user_selection WHERE routine = ? ORDER BY id",
            (exercise_info.get('routine'),),
        )
    if superset_group:
        superset_service.log_partner_unlink_for_removal(exercise_id)
    return RemovedPlanExercise(
        exercise_info.get('routine'),
        exercise_info.get('exercise'),
        [row['id'] for row in remaining],
    )
