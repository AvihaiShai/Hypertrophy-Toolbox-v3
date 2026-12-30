"""
Tests for utils/exercise_manager.py

Tests the ExerciseManager class which handles:
- Exercise CRUD operations
- User selection management
- Exercise catalogue maintenance
- Duplicate prevention
"""
import pytest
import os
import sqlite3
from typing import Any, Dict, Optional

# Set testing environment before imports
os.environ['TESTING'] = '1'

from utils.normalization import normalize_exercise_row
from utils.exercise_manager import (
    ExerciseManager,
    get_exercises,
    add_exercise,
    delete_exercise,
    fetch_unique_values,
    save_exercise,
    remove_exercise_by_name,
)


class TestGetExercises:
    """Tests for ExerciseManager.get_exercises()."""
    
    def test_get_exercises_without_filters(self, app, exercise_factory):
        """Should return all exercise names when no filters provided."""
        with app.app_context():
            exercise_factory("Bench Press", primary_muscle_group="Chest")
            exercise_factory("Squat", primary_muscle_group="Quadriceps")
            exercise_factory("Deadlift", primary_muscle_group="Back")
            
            result = ExerciseManager.get_exercises()
            
            # Returns list of exercise names (strings)
            assert len(result) >= 3
            assert "Bench Press" in result
            assert "Squat" in result
            assert "Deadlift" in result
    
    def test_get_exercises_with_filter(self, app, exercise_factory):
        """Should return filtered exercise names when filter provided."""
        with app.app_context():
            exercise_factory("Bench Press", primary_muscle_group="Chest")
            exercise_factory("Incline Press", primary_muscle_group="Chest")
            exercise_factory("Squat", primary_muscle_group="Quadriceps")
            
            result = ExerciseManager.get_exercises({"primary_muscle_group": "Chest"})
            
            # Returns list of exercise names
            assert len(result) == 2
            assert "Bench Press" in result
            assert "Incline Press" in result
            assert "Squat" not in result
    
    def test_get_exercises_empty_database(self, app, clean_db):
        """Should return empty list when no exercises exist."""
        with app.app_context():
            result = ExerciseManager.get_exercises()
            assert result == []
    
    def test_get_exercises_with_none_filters(self, app, exercise_factory):
        """Should handle None filters gracefully."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = ExerciseManager.get_exercises(None)
            
            assert len(result) >= 1


class TestAddExercise:
    """Tests for ExerciseManager.add_exercise()."""

    @pytest.mark.parametrize("ordered", [True, False])
    def test_insert_id_through_database_handler(self, monkeypatch, ordered):
        from unittest.mock import MagicMock

        handler = MagicMock(spec_set=["fetch_all", "fetch_one", "execute_query"])
        columns = [{"name": "exercise_order"}] if ordered else []
        handler.fetch_all.side_effect = [columns, [{"id": 7}, {"id": 31}]]
        handler.fetch_one.side_effect = [{"count": 0}, {"id": 73}]
        # One row added. The insert itself takes the next order number.
        handler.execute_query.return_value = 1
        context = MagicMock()
        context.__enter__.return_value = handler
        monkeypatch.setattr("utils.exercise_manager.DatabaseHandler", lambda: context)

        result = ExerciseManager.add_exercise_with_id("A", "Bench Press", 3, 6, 8, 2, 100)
        assert result == {"id": 73, "peer_ids": [7, 31]}
        context.__enter__.assert_called_once()
        handler.execute_query.assert_called_once()
        assert handler.execute_query.call_args.kwargs["commit"] is False
        assert "last_insert_rowid()" in handler.fetch_one.call_args.args[0].lower()
    
    def test_add_exercise_success(self, app, exercise_factory, clean_db):
        """Should successfully add exercise to user_selection."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0,
                rpe=8.0
            )
            
            assert result == "Exercise added successfully."
    
    def test_add_exercise_prevents_duplicates(self, app, exercise_factory, clean_db):
        """Should prevent duplicate routine/exercise combinations."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            # Add first time
            result1 = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            assert result1 == "Exercise added successfully."
            
            # Try to add duplicate
            result2 = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=4,  # Different sets
                min_rep_range=8,
                max_rep_range=10,
                rir=3,
                weight=110.0
            )
            assert result2 == "Exercise already exists in this routine."
    
    def test_add_exercise_allows_same_exercise_different_routine(self, app, exercise_factory, clean_db):
        """Should allow same exercise in different routines."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result1 = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            
            result2 = ExerciseManager.add_exercise(
                routine="Workout B",
                exercise="Bench Press",
                sets=4,
                min_rep_range=8,
                max_rep_range=10,
                rir=3,
                weight=110.0
            )
            
            assert result1 == "Exercise added successfully."
            assert result2 == "Exercise added successfully."
    
    def test_add_exercise_missing_routine(self, app, exercise_factory):
        """Should return error when routine is missing."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = ExerciseManager.add_exercise(
                routine="",  # Missing
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            
            assert "Error" in result
            assert "Missing required fields" in result
    
    def test_add_exercise_missing_exercise_name(self, app):
        """Should return error when exercise name is missing."""
        with app.app_context():
            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="",  # Missing
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            
            assert "Error" in result
            assert "Missing required fields" in result
    
    def test_add_exercise_missing_sets(self, app, exercise_factory):
        """Should return error when sets is missing/zero."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=0,  # Missing/zero
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            
            assert "Error" in result
    
    def test_add_exercise_accepts_zero_weight(self, app, exercise_factory, clean_db):
        """weight=0 is valid for bodyweight/assisted exercises and must be accepted."""
        with app.app_context():
            exercise_factory("Pull Up")

            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Pull Up",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=0
            )

            assert result == "Exercise added successfully."

    def test_add_exercise_missing_weight(self, app, exercise_factory):
        """Should return error when weight is None (missing/absent)."""
        with app.app_context():
            exercise_factory("Bench Press")

            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=None  # Missing/absent
            )

            assert "Error" in result
    
    def test_add_exercise_optional_rir(self, app, exercise_factory, clean_db):
        """Should allow None for optional RIR field."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=None,  # Optional
                weight=100.0
            )
            
            assert result == "Exercise added successfully."
    
    def test_add_exercise_optional_rpe(self, app, exercise_factory, clean_db):
        """Should allow None for optional RPE field."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0,
                rpe=None  # Optional
            )
            
            assert result == "Exercise added successfully."
    
    def test_add_exercise_increments_order(self, app, exercise_factory, clean_db):
        """Should assign incrementing exercise_order values."""
        with app.app_context():
            exercise_factory("Bench Press")
            exercise_factory("Squat")
            
            ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            
            ExerciseManager.add_exercise(
                routine="Workout A",
                exercise="Squat",
                sets=4,
                min_rep_range=8,
                max_rep_range=10,
                rir=3,
                weight=120.0
            )
            
            # Verify order by querying the database
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                rows = db.fetch_all(
                    "SELECT exercise, exercise_order FROM user_selection ORDER BY exercise_order"
                )
            
            assert len(rows) == 2
            assert rows[0]['exercise_order'] < rows[1]['exercise_order']


class TestDeleteExercise:
    """Tests for ExerciseManager.delete_exercise()."""
    
    def test_delete_exercise_success(self, app, exercise_factory, workout_plan_factory):
        """Should successfully delete exercise from user_selection."""
        with app.app_context():
            exercise_name = exercise_factory("Bench Press")
            plan_id = workout_plan_factory(exercise_name=exercise_name)
            
            # Verify it exists
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                before = db.fetch_one("SELECT COUNT(*) as cnt FROM user_selection WHERE id = ?", (plan_id,))
            assert before is not None
            assert before['cnt'] == 1
            
            # Delete
            ExerciseManager.delete_exercise(plan_id)
            
            # Verify deleted
            with DatabaseHandler() as db:
                after = db.fetch_one("SELECT COUNT(*) as cnt FROM user_selection WHERE id = ?", (plan_id,))
            assert after is not None
            assert after['cnt'] == 0
    
    def test_delete_nonexistent_exercise(self, app, clean_db):
        """Should handle deletion of non-existent ID gracefully."""
        with app.app_context():
            # Should not raise an error
            ExerciseManager.delete_exercise(99999)
            # No assertion needed - just verifying no exception


class TestSaveExercise:
    """Tests for ExerciseManager.save_exercise()."""
    
    def test_save_exercise_insert_new(self, app, clean_db):
        """Should insert a new exercise."""
        with app.app_context():
            # Must provide all columns for the SQL binding
            exercise_data = {
                'exercise_name': 'New Exercise',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': 'Triceps',
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': None,
                'utility': 'Basic',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Barbell',
                'mechanic': 'Compound',
                'difficulty': 'Intermediate',
            }
            
            result = ExerciseManager.save_exercise(exercise_data)
            
            assert result['exercise_name'] == 'New Exercise'
            
            # Verify in database
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                row = db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", ('New Exercise',))
            
            assert row is not None
            assert row['primary_muscle_group'] == 'Chest'
    
    def test_save_exercise_update_existing(self, app, exercise_factory):
        """Should update an existing exercise."""
        with app.app_context():
            exercise_factory("Bench Press", primary_muscle_group="Chest")
            
            # Update with new data - must provide all columns
            updated_data = {
                'exercise_name': 'Bench Press',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': 'Shoulders',  # Changed
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': None,
                'utility': 'Basic',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Dumbbell',  # Changed - will be normalized to 'Dumbbells'
                'mechanic': 'Compound',
                'difficulty': 'Intermediate',
            }
            
            result = ExerciseManager.save_exercise(updated_data)
            
            assert result['exercise_name'] == 'Bench Press'
            
            # Verify update
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                row = db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", ('Bench Press',))
            
            assert row is not None
            # Equipment gets normalized to 'Dumbbells' (plural) by normalize_exercise_row
            assert row['equipment'] == 'Dumbbells'
    
    def test_save_exercise_missing_name_raises_error(self, app):
        """Should raise ValueError when exercise_name is missing."""
        with app.app_context():
            exercise_data = {
                'primary_muscle_group': 'Chest',
            }
            
            with pytest.raises(ValueError) as exc_info:
                ExerciseManager.save_exercise(exercise_data)
            
            assert "exercise_name is required" in str(exc_info.value)
    
    def test_save_exercise_empty_name_raises_error(self, app):
        """Should raise ValueError when exercise_name is empty."""
        with app.app_context():
            exercise_data = {
                'exercise_name': '',
                'primary_muscle_group': 'Chest',
            }
            
            with pytest.raises(ValueError) as exc_info:
                ExerciseManager.save_exercise(exercise_data)
            
            assert "exercise_name is required" in str(exc_info.value)
    
    def test_save_exercise_syncs_isolated_muscles(self, app, clean_db):
        """Should sync isolated muscles to mapping table."""
        with app.app_context():
            exercise_data = {
                'exercise_name': 'Cable Fly',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': None,
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': 'upper-pectoralis, mid-lower-pectoralis',
                'utility': 'Auxiliary',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Cable',
                'mechanic': 'Isolated',
                'difficulty': 'Beginner',
            }
            
            ExerciseManager.save_exercise(exercise_data)
            
            # Verify isolated muscles were synced
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                muscles = db.fetch_all(
                    "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = ?",
                    ('Cable Fly',)
                )
            
            muscle_list = [m['muscle'] for m in muscles]
            assert len(muscle_list) >= 1


class TestRemoveExerciseByName:
    """Tests for ExerciseManager.remove_exercise_by_name()."""
    
    def test_remove_exercise_deletes_from_exercises_table(self, app, exercise_factory):
        """Should delete exercise from exercises table."""
        with app.app_context():
            exercise_factory("To Be Deleted")
            
            # Verify exists
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                before = db.fetch_one("SELECT COUNT(*) as cnt FROM exercises WHERE exercise_name = ?", ('To Be Deleted',))
            assert before is not None
            assert before['cnt'] == 1
            
            # Remove
            ExerciseManager.remove_exercise_by_name("To Be Deleted")
            
            # Verify deleted
            with DatabaseHandler() as db:
                after = db.fetch_one("SELECT COUNT(*) as cnt FROM exercises WHERE exercise_name = ?", ('To Be Deleted',))
            assert after is not None
            assert after['cnt'] == 0
    
    def test_remove_exercise_deletes_isolated_muscle_mappings(self, app, clean_db):
        """Should delete associated isolated muscle mappings."""
        with app.app_context():
            # Create exercise with isolated muscles using all required fields
            exercise_data = {
                'exercise_name': 'Mapped Exercise',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': None,
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': 'upper-pectoralis, mid-lower-pectoralis',
                'utility': 'Basic',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Cable',
                'mechanic': 'Isolated',
                'difficulty': 'Beginner',
            }
            ExerciseManager.save_exercise(exercise_data)
            
            # Verify mapping exists
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                before = db.fetch_one(
                    "SELECT COUNT(*) as cnt FROM exercise_isolated_muscles WHERE exercise_name = ?",
                    ('Mapped Exercise',)
                )
            assert before is not None
            assert before['cnt'] >= 1
            
            # Remove
            ExerciseManager.remove_exercise_by_name("Mapped Exercise")
            
            # Verify mapping deleted
            with DatabaseHandler() as db:
                after = db.fetch_one(
                    "SELECT COUNT(*) as cnt FROM exercise_isolated_muscles WHERE exercise_name = ?",
                    ('Mapped Exercise',)
                )
            assert after is not None
            assert after['cnt'] == 0
    
    def test_remove_nonexistent_exercise(self, app, clean_db):
        """Should handle removal of non-existent exercise gracefully."""
        with app.app_context():
            # Should not raise an error
            ExerciseManager.remove_exercise_by_name("NonExistent Exercise")


class TestFetchUniqueValues:
    """Tests for ExerciseManager.fetch_unique_values()."""
    
    def test_fetch_unique_values_returns_distinct(self, app, exercise_factory):
        """Should return distinct values for column."""
        with app.app_context():
            exercise_factory("Exercise 1", equipment="Barbell")
            exercise_factory("Exercise 2", equipment="Dumbbell")
            exercise_factory("Exercise 3", equipment="Barbell")  # Duplicate
            
            result = ExerciseManager.fetch_unique_values("exercises", "equipment")
            
            assert "Barbell" in result
            assert "Dumbbell" in result
            assert len(result) >= 2
    
    def test_fetch_unique_values_excludes_null(self, app, exercise_factory):
        """Should exclude NULL values."""
        with app.app_context():
            exercise_factory("Exercise 1", tertiary_muscle_group="Shoulders")
            exercise_factory("Exercise 2", tertiary_muscle_group=None)  # NULL
            
            result = ExerciseManager.fetch_unique_values("exercises", "tertiary_muscle_group")
            
            assert None not in result
    
    def test_fetch_unique_values_ordered_alphabetically(self, app, exercise_factory):
        """Should return values in alphabetical order."""
        with app.app_context():
            exercise_factory("Exercise 1", primary_muscle_group="Chest")
            exercise_factory("Exercise 2", primary_muscle_group="Back")
            exercise_factory("Exercise 3", primary_muscle_group="Arms")
            
            result = ExerciseManager.fetch_unique_values("exercises", "primary_muscle_group")
            
            # Check ordering
            sorted_result = sorted(result)
            assert result == sorted_result
    
    def test_fetch_unique_values_empty_table(self, app, clean_db):
        """Should return empty list for empty table."""
        with app.app_context():
            result = ExerciseManager.fetch_unique_values("exercises", "equipment")
            assert result == []


class TestPublicInterfaceShortcuts:
    """Tests for the public interface shortcut functions."""
    
    def test_get_exercises_shortcut(self, app, exercise_factory):
        """get_exercises should be equivalent to ExerciseManager.get_exercises."""
        with app.app_context():
            exercise_factory("Test Exercise")
            
            result1 = get_exercises()
            result2 = ExerciseManager.get_exercises()
            
            assert len(result1) == len(result2)
    
    def test_add_exercise_shortcut(self, app, exercise_factory, clean_db):
        """add_exercise should be equivalent to ExerciseManager.add_exercise."""
        with app.app_context():
            exercise_factory("Bench Press")
            
            result = add_exercise(
                routine="Workout A",
                exercise="Bench Press",
                sets=3,
                min_rep_range=6,
                max_rep_range=8,
                rir=2,
                weight=100.0
            )
            
            assert result == "Exercise added successfully."
    
    def test_delete_exercise_shortcut_exists(self):
        """delete_exercise shortcut should exist and be callable."""
        assert callable(delete_exercise)
    
    def test_fetch_unique_values_shortcut_exists(self):
        """fetch_unique_values shortcut should exist and be callable."""
        assert callable(fetch_unique_values)
    
    def test_save_exercise_shortcut_exists(self):
        """save_exercise shortcut should exist and be callable."""
        assert callable(save_exercise)
    
    def test_remove_exercise_by_name_shortcut_exists(self):
        """remove_exercise_by_name shortcut should exist and be callable."""
        assert callable(remove_exercise_by_name)


class TestSyncIsolatedMuscles:
    """Tests for the internal _sync_isolated_muscles helper."""
    
    def test_sync_clears_existing_mappings(self, app, clean_db):
        """Should clear existing mappings before adding new ones."""
        with app.app_context():
            # First save with muscles - must provide all columns
            exercise_data = {
                'exercise_name': 'Test Exercise',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': None,
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': 'muscle-a, muscle-b',
                'utility': 'Basic',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Barbell',
                'mechanic': 'Compound',
                'difficulty': 'Intermediate',
            }
            ExerciseManager.save_exercise(exercise_data)
            
            # Update with different muscles
            updated_data = {
                'exercise_name': 'Test Exercise',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': None,
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': 'muscle-c',  # Different
                'utility': 'Basic',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Barbell',
                'mechanic': 'Compound',
                'difficulty': 'Intermediate',
            }
            ExerciseManager.save_exercise(updated_data)
            
            # Verify only new muscles exist
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                muscles = db.fetch_all(
                    "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = ?",
                    ('Test Exercise',)
                )
            
            muscle_list = [m['muscle'] for m in muscles]
            assert 'muscle-a' not in muscle_list
            assert 'muscle-b' not in muscle_list
    
    def test_sync_handles_empty_muscles(self, app, clean_db):
        """Should handle empty/None isolated muscles."""
        with app.app_context():
            # Save with no isolated muscles - must provide all columns
            exercise_data = {
                'exercise_name': 'Simple Exercise',
                'primary_muscle_group': 'Chest',
                'secondary_muscle_group': None,
                'tertiary_muscle_group': None,
                'advanced_isolated_muscles': None,
                'utility': 'Basic',
                'grips': None,
                'stabilizers': None,
                'synergists': None,
                'force': 'Push',
                'equipment': 'Barbell',
                'mechanic': 'Compound',
                'difficulty': 'Beginner',
            }
            ExerciseManager.save_exercise(exercise_data)
            
            # Verify no mappings created
            from utils.database import DatabaseHandler
            with DatabaseHandler() as db:
                muscles = db.fetch_all(
                    "SELECT muscle FROM exercise_isolated_muscles WHERE exercise_name = ?",
                    ('Simple Exercise',)
                )
            
            assert len(muscles) == 0


def _catalog_payload(name: str, **overrides: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        'exercise_name': name,
        'primary_muscle_group': 'Chest',
        'secondary_muscle_group': 'Triceps',
        'tertiary_muscle_group': None,
        'advanced_isolated_muscles': 'upper-pectoralis, mid-lower-pectoralis',
        'utility': 'Basic',
        'grips': None,
        'stabilizers': None,
        'synergists': None,
        'force': 'Push',
        'equipment': 'Barbell',
        'mechanic': 'Compound',
        'difficulty': 'Intermediate',
    }
    payload.update(overrides)
    return payload


def _stored_exercise(db_path: str, name: str) -> Dict[str, Any]:
    """Read the exercise row and its mappings on a fresh connection."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        row: Optional[sqlite3.Row] = connection.execute(
            "SELECT * FROM exercises WHERE exercise_name = ?", (name,)
        ).fetchone()
        mappings = [
            tuple(mapping) for mapping in connection.execute(
                "SELECT exercise_name, muscle FROM exercise_isolated_muscles "
                "WHERE exercise_name = ? ORDER BY muscle",
                (name,),
            )
        ]
    finally:
        connection.close()
    return {"exercise": dict(row) if row is not None else None, "mappings": mappings}


class TestExerciseManagerForcedFailure:
    """A failing later write leaves the catalogue row and its mappings as they were (#957 S5)."""

    NAME = 'Forced Failure Fly'

    def test_save_exercise_rolls_back_when_isolated_muscle_write_fails(
        self, app, clean_db, test_db_path,
    ):
        with app.app_context():
            ExerciseManager.save_exercise(_catalog_payload(self.NAME))
            before = _stored_exercise(test_db_path, self.NAME)
            assert before["exercise"] is not None
            assert before["mappings"] == [
                (self.NAME, 'mid-lower-pectoralis'),
                (self.NAME, 'upper-pectoralis'),
            ]

            changed = _catalog_payload(
                self.NAME,
                secondary_muscle_group='Shoulders',
                equipment='Cable',
                difficulty='Advanced',
                advanced_isolated_muscles='long-head-triceps',
            )
            # An overwrite must not be able to pass for a rollback.
            normalised = normalize_exercise_row(changed)
            # A recognised muscle, so the mapping insert really runs and hits the trigger.
            assert normalised['advanced_isolated_muscles'] == 'long-head-triceps'
            for column in ('secondary_muscle_group', 'equipment', 'difficulty', 'advanced_isolated_muscles'):
                assert normalised[column] != before["exercise"][column], column

            clean_db.execute_query(
                "CREATE TRIGGER s5_fail_mapping_insert BEFORE INSERT ON exercise_isolated_muscles "
                "BEGIN SELECT RAISE(ABORT, 's5 injected mapping failure'); END"
            )

            with pytest.raises(sqlite3.IntegrityError, match='s5 injected mapping failure'):
                ExerciseManager.save_exercise(changed)

            assert _stored_exercise(test_db_path, self.NAME) == before

            # The failed save released its connection and write lock: a retry succeeds.
            clean_db.execute_query("DROP TRIGGER s5_fail_mapping_insert")
            ExerciseManager.save_exercise(changed)
            after = _stored_exercise(test_db_path, self.NAME)
            assert after["exercise"] is not None
            assert after["exercise"]["equipment"] == normalised["equipment"]
            assert after["mappings"] == [(self.NAME, 'long-head-triceps')]

    def test_remove_exercise_by_name_rolls_back_when_exercise_delete_fails(
        self, app, clean_db, test_db_path,
    ):
        with app.app_context():
            ExerciseManager.save_exercise(_catalog_payload(self.NAME))
            before = _stored_exercise(test_db_path, self.NAME)
            assert before["exercise"] is not None
            assert len(before["mappings"]) == 2

            clean_db.execute_query(
                "CREATE TRIGGER s5_fail_exercise_delete BEFORE DELETE ON exercises "
                "BEGIN SELECT RAISE(ABORT, 's5 injected exercise delete failure'); END"
            )

            with pytest.raises(sqlite3.IntegrityError, match='s5 injected exercise delete failure'):
                ExerciseManager.remove_exercise_by_name(self.NAME)

            assert _stored_exercise(test_db_path, self.NAME) == before

            clean_db.execute_query("DROP TRIGGER s5_fail_exercise_delete")
            ExerciseManager.remove_exercise_by_name(self.NAME)
            assert _stored_exercise(test_db_path, self.NAME) == {"exercise": None, "mappings": []}


def test_unexpected_add_failure_is_generic_and_logged(app, monkeypatch, caplog):
    import utils.exercise_manager as exercise_manager

    sentinel = "PRIVATE_ADD_EXERCISE_STORAGE_DETAIL"

    class FailingDB:
        def __enter__(self):
            raise RuntimeError(sentinel)

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    monkeypatch.setattr(exercise_manager, "DatabaseHandler", FailingDB)
    exercise_manager.logger.addHandler(caplog.handler)
    try:
        with app.app_context():
            result = ExerciseManager.add_exercise(
                "Push", "Bench Press", 3, 8, 12, 2, 80.0,
            )
    finally:
        exercise_manager.logger.removeHandler(caplog.handler)

    assert result == "Failed to add exercise"
    assert any(record.exc_info and str(record.exc_info[1]) == sentinel for record in caplog.records)
    assert sentinel in caplog.text
