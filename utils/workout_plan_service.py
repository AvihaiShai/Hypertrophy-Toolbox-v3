"""Transactional deletion of plan exercises and their linked workout logs."""
from typing import Any, NamedTuple, Optional

from utils import supersets as superset_service
from utils.plan_action_transaction import plan_action_transaction


class RemovedPlanExercise(NamedTuple):
    """The removed row's ``routine`` and ``exercise``, verbatim from the database.

    ``remaining_ids`` are the sorted plan row ids still in exactly that routine.
    """

    routine: Any
    exercise: Any
    remaining_ids: list[int]


def clear_workout_plan() -> None:
    """Delete all plan rows and only the log rows linked to them."""
    with plan_action_transaction() as db:
        db.execute_query(
            "DELETE FROM workout_log WHERE workout_plan_id IN (SELECT id FROM user_selection)",
            commit=False,
        )
        db.execute_query("DELETE FROM user_selection", commit=False)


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
        db_handler.execute_query(
            "DELETE FROM workout_log WHERE workout_plan_id = ?", (int(exercise_id),), commit=False
        )
        db_handler.execute_query(
            "DELETE FROM user_selection WHERE id = ?", (int(exercise_id),), commit=False
        )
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
