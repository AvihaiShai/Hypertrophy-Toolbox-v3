from typing import Any, Dict, Optional, Union

from utils.database import DatabaseHandler
from utils.filter_predicates import FilterPredicates
from utils.logger import get_logger
from utils.normalization import normalize_exercise_row, split_csv
from utils.workout_validation import parse_workout_count, validate_workout_bounds


logger = get_logger()


class ExerciseManager:
    """High-level operations for querying and mutating exercise data."""

    @staticmethod
    def get_exercises(filters: Optional[Dict[str, Any]] = None):
        """Fetch exercises from the database, optionally filtered via predicates."""
        return FilterPredicates.get_exercises(filters)

    @staticmethod
    def add_exercise(
        routine: str,
        exercise: str,
        sets: int,
        min_rep_range: int,
        max_rep_range: int,
        rir: Optional[int],
        weight: Optional[float],
        rpe: Optional[float] = None,
    ) -> str:
        result = ExerciseManager.add_exercise_with_id(
            routine, exercise, sets, min_rep_range, max_rep_range, rir, weight, rpe,
        )
        return result if isinstance(result, str) else "Exercise added successfully."

    @staticmethod
    def add_exercise_with_id(
        routine: str,
        exercise: str,
        sets: int,
        min_rep_range: int,
        max_rep_range: int,
        rir: Optional[int],
        weight: Optional[float],
        rpe: Optional[float] = None,
    ) -> Union[Dict[str, Any], str]:
        """Add a selection entry, preventing duplicate routine/exercise pairs."""
        # Zero weight is valid for bodyweight and assisted exercises.
        if not routine or not exercise or any(
            value is None or value == "" for value in (sets, min_rep_range, max_rep_range, weight)
        ):
            logger.warning("Rejecting add_exercise due to missing fields")
            return "Error: Missing required fields."

        # SQLite would store a number or a boolean as text, such as "7" (#1051).
        if not isinstance(routine, str) or not isinstance(exercise, str):
            logger.warning("Rejecting add_exercise: routine or exercise is not text")
            return "Error: Routine and exercise must be text."

        bounds_error = validate_workout_bounds(
            weight=weight,
            rir=rir,
            min_reps=min_rep_range,
            max_reps=max_rep_range,
            sets=sets,
            rep_minimum=1,
            allow_null=True,
        )
        if bounds_error:
            logger.warning("Rejecting add_exercise: %s", bounds_error)
            return f"Error: {bounds_error}"

        parsed_sets, _ = parse_workout_count(sets, 1)
        parsed_min_reps, _ = parse_workout_count(min_rep_range, 1)
        parsed_max_reps, _ = parse_workout_count(max_rep_range, 1)
        duplicate_check_query = (
            "SELECT COUNT(*) AS count FROM user_selection WHERE routine = ? AND exercise = ?"
        )
        # Two requests can both pass the check above before either one writes (#1093).
        # So each insert repeats the check inside its own statement, which SQLite runs
        # as one step. The ordered insert reads the next order number there too.
        # The catalog check is there for the same reason (#1051).
        only_if_available_and_new = (
            "WHERE EXISTS (SELECT 1 FROM exercises WHERE exercise_name = ?) "
            "AND NOT EXISTS (SELECT 1 FROM user_selection WHERE routine = ? AND exercise = ?)"
        )
        # Places the new row at the bottom.
        insert_query_with_order = (
            "INSERT INTO user_selection "
            "(routine, exercise, sets, min_rep_range, max_rep_range, rir, weight, rpe, exercise_order) "
            "SELECT ?, ?, ?, ?, ?, ?, ?, ?, "
            "(SELECT COALESCE(MAX(exercise_order), 0) + 1 FROM user_selection) "
            + only_if_available_and_new
        )
        # Backward-compatible insert for legacy schemas.
        insert_query_without_order = (
            "INSERT INTO user_selection "
            "(routine, exercise, sets, min_rep_range, max_rep_range, rir, weight, rpe) "
            "SELECT ?, ?, ?, ?, ?, ?, ?, ? "
            + only_if_available_and_new
        )
        duplicate_message = "Exercise already exists in this routine."

        try:
            with DatabaseHandler() as db:
                # Refuses an ordinary duplicate without waiting for the write lock.
                duplicate = db.fetch_one(duplicate_check_query, (routine, exercise))
                if duplicate and duplicate.get("count", 0) > 0:
                    logger.info("Duplicate exercise rejected for exercise=%s", exercise)
                    return duplicate_message

                columns = db.fetch_all("PRAGMA table_info(user_selection)")
                has_exercise_order = any(row.get("name") == "exercise_order" for row in columns)

                added = db.execute_query(
                    insert_query_with_order if has_exercise_order else insert_query_without_order,
                    (
                        routine, exercise, parsed_sets, parsed_min_reps, parsed_max_reps, rir, weight, rpe,
                        exercise, routine, exercise,
                    ),
                    commit=False,
                )
                if added != 1:
                    # The refused insert still holds the write lock, so this reads what it read.
                    if not db.fetch_one("SELECT 1 FROM exercises WHERE exercise_name = ?", (exercise,)):
                        logger.warning("Rejecting add_exercise: exercise is not in the catalog")
                        return (
                            "Error: This exercise is no longer available. "
                            "Refresh the page and choose another exercise."
                        )
                    # An overlapping request stored this exercise after the check above.
                    logger.info("Duplicate exercise rejected for exercise=%s", exercise)
                    return duplicate_message
                if has_exercise_order:
                    logger.debug("Inserted exercise '%s'", exercise)
                else:
                    logger.warning(
                        "Inserted exercise '%s' without exercise_order (legacy schema detected)",
                        exercise,
                    )
                inserted = db.fetch_one("SELECT last_insert_rowid() AS id")
                if not inserted or not isinstance(inserted.get("id"), int):
                    raise RuntimeError("Missing plan row id after insert")
                # A deletion in another tab must not separate this lookup from the insert.
                peers = db.fetch_all(
                    "SELECT id FROM user_selection WHERE routine = ? AND id != ? ORDER BY id",
                    (routine, inserted["id"]),
                )
                return {"id": inserted["id"], "peer_ids": [row["id"] for row in peers]}
        except Exception:
            logger.exception("Database error while adding exercise")
            return "Failed to add exercise"

    @staticmethod
    def delete_exercise(exercise_id: int) -> None:
        """Delete a user_selection entry by primary key."""
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM user_selection WHERE id = ?", (exercise_id,))
            logger.debug("Removed user_selection row id=%s", exercise_id)

    # -- Exercise catalogue maintenance -------------------------------------
    @staticmethod
    def save_exercise(exercise_data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert or update an exercise row after normalising its payload; the row and its mappings commit as one transaction."""
        normalised = normalize_exercise_row(exercise_data)
        exercise_name = normalised.get("exercise_name")
        if not exercise_name:
            raise ValueError("exercise_name is required")

        columns = [
            "exercise_name",
            "primary_muscle_group",
            "secondary_muscle_group",
            "tertiary_muscle_group",
            "advanced_isolated_muscles",
            "utility",
            "grips",
            "stabilizers",
            "synergists",
            "force",
            "equipment",
            "mechanic",
            "difficulty",
        ]

        placeholders = ", ".join([":" + col for col in columns])
        update_clause = ", ".join(
            [f"{col} = excluded.{col}" for col in columns if col != "exercise_name"]
        )

        with DatabaseHandler() as db:
            conflict = db.fetch_one(
                "SELECT exercise_name FROM exercises WHERE exercise_name = ? COLLATE NOCASE",
                (exercise_name,),
            )
            if conflict and conflict["exercise_name"] != exercise_name:
                raise ValueError(
                    f"Exercise '{exercise_name}' conflicts with existing entry '{conflict['exercise_name']}'"
                )

            db.execute_query(
                (
                    "INSERT INTO exercises ({cols}) VALUES ({vals}) "
                    "ON CONFLICT(exercise_name) DO UPDATE SET {updates}"
                ).format(cols=", ".join(columns), vals=placeholders, updates=update_clause),
                normalised,
                commit=False,
            )
            ExerciseManager._sync_isolated_muscles(db, exercise_name, normalised.get("advanced_isolated_muscles"))

        return normalised

    @staticmethod
    def remove_exercise_by_name(exercise_name: str) -> None:
        """Delete an exercise and any associated isolated muscle mappings in one transaction."""
        with DatabaseHandler() as db:
            db.execute_query(
                "DELETE FROM exercise_isolated_muscles WHERE exercise_name = ?",
                (exercise_name,),
                commit=False,
            )
            db.execute_query(
                "DELETE FROM exercises WHERE exercise_name = ?",
                (exercise_name,),
                commit=False,
            )
            logger.debug("Removed exercise '%s'", exercise_name)

    @staticmethod
    def fetch_unique_values(table: str, column: str):
        """Fetch distinct values for a given table/column pair."""
        query = f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY {column} ASC"
        with DatabaseHandler() as db:
            results = db.fetch_all(query)
            return [row[column] for row in results]

    # -- Internal helpers ---------------------------------------------------
    @staticmethod
    def _sync_isolated_muscles(db: DatabaseHandler, exercise_name: str, csv_muscles: Optional[str]) -> None:
        """Replace the mappings without committing; the caller's handler commits."""
        db.execute_query(
            "DELETE FROM exercise_isolated_muscles WHERE exercise_name = ?",
            (exercise_name,),
            commit=False,
        )
        muscles = [muscle for muscle in split_csv(csv_muscles) if muscle]
        if muscles:
            db.executemany(
                "INSERT OR IGNORE INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
                [(exercise_name, muscle) for muscle in muscles],
                commit=False,
            )


# Public interface shortcuts -------------------------------------------------
get_exercises = ExerciseManager.get_exercises
add_exercise = ExerciseManager.add_exercise
delete_exercise = ExerciseManager.delete_exercise
fetch_unique_values = ExerciseManager.fetch_unique_values
save_exercise = ExerciseManager.save_exercise
remove_exercise_by_name = ExerciseManager.remove_exercise_by_name
