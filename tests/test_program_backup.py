"""
Tests for Program Backup / Program Library functionality.

Tests cover:
1. Creating backups saves active program data
2. Restoring backups (replace mode)
3. Restoring skips missing exercises
4. Deleting backups removes them
5. Erase/reset integration with auto-backup
"""
import json

import pytest
import sqlite3
from typing import cast
from utils.program_backup import (
    create_backup,
    list_backups,
    get_backup_details,
    restore_backup,
    delete_backup,
    get_latest_auto_backup,
    get_active_program_count,
    BACKUP_SCHEMA_VERSION,
)
from utils.database import DatabaseHandler
from routes.workout_plan import initialize_exercise_order, column_exists


class TestProgramBackup:
    """Test suite for program backup functionality."""
    
    # -------------------------------------------------------------------------
    # Test 1: Create backup saves active program data
    # -------------------------------------------------------------------------
    
    def test_create_backup_saves_active_program_data(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that creating a backup correctly captures active program data."""
        # Seed exercises
        ex1 = exercise_factory("Bench Press", primary_muscle_group="Chest")
        ex2 = exercise_factory("Squat", primary_muscle_group="Quadriceps")
        ex3 = exercise_factory("Deadlift", primary_muscle_group="Back")
        
        # Seed active program selections
        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, min_rep_range=6, max_rep_range=8, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4, min_rep_range=8, max_rep_range=10, weight=120.0)
        workout_plan_factory(exercise_name=ex3, routine="Workout B", sets=3, min_rep_range=5, max_rep_range=5, weight=150.0)
        
        # Create backup
        backup = create_backup(name="Test Backup", note="Test note")
        
        # Assert backup exists
        assert backup is not None
        assert backup['id'] is not None
        assert backup['name'] == "Test Backup"
        assert backup['note'] == "Test note"
        assert backup['backup_type'] == "manual"
        assert backup['item_count'] == 3  # Three exercises

        # Read the persisted row, not the dict create_backup built from the constant.
        # Still satisfiable by the column's NOT NULL DEFAULT 1 -- the non-vacuous
        # check is test_schema_version_persists_the_constant.
        with DatabaseHandler() as db:
            persisted = db.fetch_one(
                "SELECT schema_version FROM program_backups WHERE id = ?",
                (backup['id'],),
            )
        assert persisted is not None
        assert persisted['schema_version'] == BACKUP_SCHEMA_VERSION
        
        # Verify backup items match expected fields
        details = get_backup_details(backup['id'])
        assert details is not None
        assert len(details['items']) == 3
        
        # Check specific item fields
        item_exercises = {item['exercise'] for item in details['items']}
        assert item_exercises == {"Bench Press", "Squat", "Deadlift"}
        
        # Verify all fields are captured
        bench_item = next(item for item in details['items'] if item['exercise'] == "Bench Press")
        assert bench_item['routine'] == "Workout A"
        assert bench_item['sets'] == 3
        assert bench_item['min_rep_range'] == 6
        assert bench_item['max_rep_range'] == 8
        assert bench_item['weight'] == 100.0
    
    def test_create_backup_with_empty_program(self, clean_db):
        """Test that creating a backup with empty program creates empty backup."""
        backup = create_backup(name="Empty Backup")
        
        assert backup is not None
        assert backup['item_count'] == 0
        
        details = get_backup_details(backup['id'])
        assert details is not None
        assert len(details['items']) == 0
    
    def test_create_backup_requires_name(self, clean_db):
        """Test that backup name is required."""
        with pytest.raises(ValueError, match="Backup name is required"):
            create_backup(name="")
        
        with pytest.raises(ValueError, match="Backup name is required"):
            create_backup(name="   ")
    
    def test_create_backup_rollback_leaves_no_partial_backup_on_failure(
        self,
        clean_db,
        exercise_factory,
        workout_plan_factory,
        monkeypatch,
    ):
        """Test that a crash mid-item-insert leaves no partial header or items.

        Forces the second `program_backup_items` insert to raise, mirroring the
        restore-path rollback test above. Before the atomic-transaction fix, the
        header insert and each item insert committed individually, so a crash
        here would leave a header row overstating item_count with only the
        already-committed items present.
        """
        ex1 = exercise_factory("Exercise A", primary_muscle_group="Chest")
        ex2 = exercise_factory("Exercise B", primary_muscle_group="Back")
        ex3 = exercise_factory("Exercise C", primary_muscle_group="Legs")

        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4, weight=110.0)
        workout_plan_factory(exercise_name=ex3, routine="Workout A", sets=5, weight=120.0)

        original_execute_query = DatabaseHandler.execute_query
        insert_calls = {"count": 0}

        def flaky_execute_query(self, query, params=None, *, commit=True):
            if "INSERT INTO program_backup_items" in query:
                insert_calls["count"] += 1
                if insert_calls["count"] == 2:
                    raise sqlite3.Error("forced")
            return original_execute_query(self, query, params, commit=commit)

        monkeypatch.setattr(DatabaseHandler, "execute_query", flaky_execute_query)

        with pytest.raises(sqlite3.Error, match="forced"):
            create_backup(name="Doomed Backup")

        with DatabaseHandler() as db:
            headers = db.fetch_all(
                "SELECT id FROM program_backups WHERE name = ?", ("Doomed Backup",)
            )
            assert headers == []

            items = db.fetch_all("SELECT id FROM program_backup_items")
            assert items == []

    def test_create_backup_item_count_matches_inserted_rows(
        self, clean_db, exercise_factory, workout_plan_factory
    ):
        """The header's item_count must always equal the actual number of
        program_backup_items rows written for that backup — the invariant the
        non-atomic N+1-commit bug could silently violate on a mid-loop crash."""
        ex1 = exercise_factory("Exercise A", primary_muscle_group="Chest")
        ex2 = exercise_factory("Exercise B", primary_muscle_group="Back")

        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4, weight=110.0)

        backup = create_backup(name="Invariant Backup")

        with DatabaseHandler() as db:
            row = db.fetch_one(
                "SELECT COUNT(*) as cnt FROM program_backup_items WHERE backup_id = ?",
                (backup["id"],),
            )
            assert row is not None
            assert row["cnt"] == backup["item_count"]
            assert row["cnt"] == 2

    def test_list_backups_returns_all_backups(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that list_backups returns all created backups."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        # Create multiple backups
        create_backup(name="Backup 1")
        create_backup(name="Backup 2")
        create_backup(name="Backup 3")
        
        backups = list_backups()
        
        assert len(backups) == 3
        names = {b['name'] for b in backups}
        assert names == {"Backup 1", "Backup 2", "Backup 3"}
    
    # -------------------------------------------------------------------------
    # Test 2: Restore backup (replace mode)
    # -------------------------------------------------------------------------
    
    def test_restore_backup_replaces_active_program(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that restoring a backup replaces the current active program."""
        # Create initial exercises and program
        ex1 = exercise_factory("Bench Press", primary_muscle_group="Chest")
        ex2 = exercise_factory("Squat", primary_muscle_group="Quadriceps")
        
        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4, weight=120.0)
        
        # Create backup
        backup = create_backup(name="Original Program")
        
        # Mutate active program
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM user_selection")
            # Add different exercises
            ex3 = exercise_factory("Deadlift", primary_muscle_group="Back")
            workout_plan_factory(exercise_name=ex3, routine="Workout B", sets=5, weight=180.0)
        
        # Verify mutation
        assert get_active_program_count() == 1
        
        # Restore backup
        result = restore_backup(backup['id'])
        
        assert result['restored_count'] == 2
        assert result['backup_name'] == "Original Program"
        assert len(result['skipped']) == 0
        
        # Verify active program equals backup snapshot
        with DatabaseHandler() as db:
            rows = db.fetch_all("SELECT exercise, sets, weight FROM user_selection ORDER BY exercise")
            assert len(rows) == 2
            
            exercises = {row['exercise']: row for row in rows}
            assert "Bench Press" in exercises
            assert "Squat" in exercises
            assert exercises["Bench Press"]['sets'] == 3
            assert exercises["Bench Press"]['weight'] == 100.0
            assert exercises["Squat"]['sets'] == 4
            assert exercises["Squat"]['weight'] == 120.0

    def test_restore_preserves_historical_effort_and_clears_sessions(
        self, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
    ):
        pairs = [(1, 7), (None, 8.5), (0, None), (None, None), (10, 0)]
        for index, (rir, rpe) in enumerate(pairs):
            exercise = exercise_factory(f"Legacy {index}")
            plan_id = workout_plan_factory(exercise, rir=rir, rpe=rpe)
            workout_log_factory(plan_id, exercise=exercise, planned_rir=rir, planned_rpe=rpe)

        backup = create_backup(name="Historical effort")
        clean_db.execute_query("UPDATE user_selection SET rir = 3, rpe = 7")
        assert len(clean_db.fetch_all("SELECT id FROM workout_log")) == len(pairs)
        assert restore_backup(backup["id"])["restored_count"] == len(pairs)
        rows = clean_db.fetch_all("SELECT exercise, rir, rpe FROM user_selection ORDER BY exercise")
        assert rows == [
            {"exercise": f"Legacy {index}", "rir": rir, "rpe": rpe}
            for index, (rir, rpe) in enumerate(pairs)
        ]
        assert clean_db.fetch_all("SELECT id FROM workout_log") == []

    def test_restore_rollback_preserves_active_program_on_failure(
        self,
        clean_db,
        exercise_factory,
        workout_plan_factory,
        monkeypatch,
    ):
        """Test that restore rolls back cleanly when an insert fails."""
        ex1 = exercise_factory("Exercise A", primary_muscle_group="Chest")
        ex2 = exercise_factory("Exercise B", primary_muscle_group="Back")
        ex3 = exercise_factory("Exercise C", primary_muscle_group="Legs")
        ex4 = exercise_factory("Exercise D", primary_muscle_group="Shoulders")

        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4, weight=110.0)
        workout_plan_factory(exercise_name=ex3, routine="Workout A", sets=5, weight=120.0)

        backup = create_backup(name="Rollback Program")

        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM user_selection")
            workout_plan_factory(exercise_name=ex3, routine="Workout B", sets=2, weight=130.0)
            workout_plan_factory(exercise_name=ex4, routine="Workout B", sets=2, weight=140.0)

        original_execute_query = DatabaseHandler.execute_query
        insert_calls = {"count": 0}

        def flaky_execute_query(self, query, params=None, *, commit=True):
            if "INSERT INTO user_selection" in query:
                insert_calls["count"] += 1
                if insert_calls["count"] == 3:
                    raise sqlite3.Error("forced")
            return original_execute_query(self, query, params, commit=commit)

        monkeypatch.setattr(DatabaseHandler, "execute_query", flaky_execute_query)

        with pytest.raises(sqlite3.Error, match="forced"):
            restore_backup(backup["id"])

        with DatabaseHandler() as db:
            rows = db.fetch_all("SELECT exercise, sets, weight FROM user_selection ORDER BY exercise")
            assert len(rows) == 2
            exercises = {row["exercise"] for row in rows}
            assert exercises == {"Exercise C", "Exercise D"}
            assert "Exercise A" not in exercises
            assert "Exercise B" not in exercises
    
    # -------------------------------------------------------------------------
    # Test 3: Restore skips missing exercises
    # -------------------------------------------------------------------------
    
    def test_restore_skips_missing_exercises(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that restore skips exercises that are missing from catalog."""
        # Create exercises and backup
        ex1 = exercise_factory("Bench Press", primary_muscle_group="Chest")
        ex2 = exercise_factory("Squat", primary_muscle_group="Quadriceps")
        ex3 = exercise_factory("Overhead Press", primary_muscle_group="Shoulders")
        
        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4)
        workout_plan_factory(exercise_name=ex3, routine="Workout A", sets=3)
        
        backup = create_backup(name="Full Program")
        
        # Remove one exercise from catalog (simulates missing exercise)
        with DatabaseHandler() as db:
            # First clear user_selection to avoid FK constraint
            db.execute_query("DELETE FROM user_selection")
            # Delete exercise from catalog
            db.execute_query("DELETE FROM exercises WHERE exercise_name = ?", ("Overhead Press",))
        
        # Restore backup
        result = restore_backup(backup['id'])
        
        # Should not fail
        assert result['restored_count'] == 2  # Only 2 of 3 restored
        assert "Overhead Press" in result['skipped']
        
        # Verify only valid exercises were restored
        with DatabaseHandler() as db:
            rows = db.fetch_all("SELECT exercise FROM user_selection")
            exercises = {row['exercise'] for row in rows}
            assert exercises == {"Bench Press", "Squat"}
            assert "Overhead Press" not in exercises
    
    def test_restore_nonexistent_backup_raises_error(self, clean_db):
        """Test that restoring a non-existent backup raises ValueError."""
        with pytest.raises(ValueError, match="not found"):
            restore_backup(99999)

    def test_restore_commits_once_on_success(self, clean_db, exercise_factory, workout_plan_factory, monkeypatch):
        """Test that restore closes an active transaction exactly once on success.

        The counter only increments when ``in_transaction`` is True at commit time,
        so DatabaseHandler.__exit__'s idempotent post-commit does not inflate the
        count. A regression to per-statement commits would bump this well past 1.
        """
        ex1 = exercise_factory("Bench Press", primary_muscle_group="Chest")
        ex2 = exercise_factory("Squat", primary_muscle_group="Quadriceps")
        ex3 = exercise_factory("Deadlift", primary_muscle_group="Back")

        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout A", sets=4, weight=120.0)
        workout_plan_factory(exercise_name=ex3, routine="Workout B", sets=5, weight=150.0)

        backup = create_backup(name="Commit Count Program")

        commit_calls = {"count": 0}

        class CommitCountingConnection:
            def __init__(self, connection):
                self._connection = connection

            def commit(self):
                if self._connection.in_transaction:
                    commit_calls["count"] += 1
                return self._connection.commit()

            def rollback(self):
                return self._connection.rollback()

            def execute(self, *args, **kwargs):
                return self._connection.execute(*args, **kwargs)

            def close(self):
                return self._connection.close()

            def __getattr__(self, name):
                return getattr(self._connection, name)

        class CommitCountingDatabaseHandler(DatabaseHandler):
            def __init__(self, database_path=None):
                super().__init__(database_path)
                # The double forwards every attribute to the real connection.
                # Cast at the substitution so DatabaseHandler.connection keeps
                # the concrete sqlite3.Connection type it has in production.
                self.connection = cast(
                    sqlite3.Connection, CommitCountingConnection(self.connection)
                )

        monkeypatch.setattr("utils.program_backup.DatabaseHandler", CommitCountingDatabaseHandler)

        result = restore_backup(backup["id"])

        assert result["restored_count"] == 3
        assert commit_calls["count"] == 1

    # -------------------------------------------------------------------------
    # Test 4: Delete backup removes it
    # -------------------------------------------------------------------------
    
    def test_delete_backup_removes_backup_and_items(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that deleting a backup removes both header and items."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        backup = create_backup(name="To Delete")
        backup_id = backup['id']
        
        # Verify backup exists
        assert get_backup_details(backup_id) is not None
        
        # Delete backup
        result = delete_backup(backup_id)
        assert result is True
        
        # Verify backup and items are gone
        assert get_backup_details(backup_id) is None
        
        # Verify items are also deleted
        with DatabaseHandler() as db:
            items = db.fetch_all(
                "SELECT * FROM program_backup_items WHERE backup_id = ?",
                (backup_id,)
            )
            assert len(items) == 0
    
    def test_delete_backup_failure_on_header_keeps_items_and_retry_removes_all(
        self, clean_db, exercise_factory, workout_plan_factory
    ):
        """A failing header delete must not leave a listed backup with no items (N1)."""
        import utils.config

        ex1 = exercise_factory("Bench Press", primary_muscle_group="Chest")
        ex2 = exercise_factory("Squat", primary_muscle_group="Quadriceps")
        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout B", sets=4, weight=120.0)
        backup_id = create_backup(name="To Delete")['id']

        def snapshot():
            # Fresh connection each time, full row values (not counts).
            conn = sqlite3.connect(utils.config.DB_FILE)
            conn.row_factory = sqlite3.Row
            try:
                header = conn.execute(
                    "SELECT * FROM program_backups WHERE id = ?", (backup_id,)
                ).fetchall()
                items = conn.execute(
                    "SELECT * FROM program_backup_items WHERE backup_id = ? ORDER BY id",
                    (backup_id,),
                ).fetchall()
                return [tuple(r) for r in header], [tuple(r) for r in items]
            finally:
                conn.close()

        before = snapshot()
        assert len(before[0]) == 1
        assert len(before[1]) == 2

        admin = sqlite3.connect(utils.config.DB_FILE)
        try:
            admin.execute(
                "CREATE TRIGGER fail_header_delete BEFORE DELETE ON program_backups "
                "BEGIN SELECT RAISE(ABORT, 'forced header delete failure'); END"
            )
            admin.commit()
        finally:
            admin.close()

        with pytest.raises(sqlite3.Error, match="forced header delete failure"):
            delete_backup(backup_id)

        assert snapshot() == before

        admin = sqlite3.connect(utils.config.DB_FILE)
        try:
            admin.execute("DROP TRIGGER fail_header_delete")
            admin.commit()
        finally:
            admin.close()

        assert delete_backup(backup_id) is True
        assert snapshot() == ([], [])

    def test_delete_nonexistent_backup_returns_false(self, clean_db):
        """Test that deleting a non-existent backup returns False."""
        result = delete_backup(99999)
        assert result is False
    
    # -------------------------------------------------------------------------
    # Test 5: Erase/reset integration
    # -------------------------------------------------------------------------
    
    def test_backups_survive_table_drop(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that backups survive when user_selection is dropped."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        # Create backup
        backup = create_backup(name="Survivor Backup")
        
        # Simulate erase by dropping user_selection
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM workout_log")
            db.execute_query("DELETE FROM user_selection")
        
        # Verify backup still exists
        backups = list_backups()
        assert len(backups) == 1
        assert backups[0]['name'] == "Survivor Backup"
        
        # Verify backup details are intact
        details = get_backup_details(backup['id'])
        assert details is not None
        assert len(details['items']) == 1
    
    def test_get_latest_auto_backup(self, clean_db, exercise_factory, workout_plan_factory):
        """Test that get_latest_auto_backup returns most recent auto-backup."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        # Create multiple auto-backups
        create_backup(name="Auto 1", backup_type="auto")
        auto2 = create_backup(name="Auto 2", backup_type="auto")
        create_backup(name="Manual", backup_type="manual")
        
        latest = get_latest_auto_backup()
        
        assert latest is not None
        assert latest['backup_type'] == "auto"
        # Should be the most recent auto-backup (Auto 2)
        assert latest['name'] == "Auto 2"
        assert latest['created_at'] == auto2['created_at']

    # -------------------------------------------------------------------------
    # Test 6: schema_version is a reserved informational label
    # (Testing Strategy D6 / ADR-008)
    # -------------------------------------------------------------------------

    def test_schema_version_persists_the_constant(self, clean_db, monkeypatch):
        """create_backup writes the constant itself, not the column default.

        The constant is patched to a value the ``NOT NULL DEFAULT 1`` column cannot
        supply on its own, so dropping ``schema_version`` from the INSERT fails this
        test instead of passing on the default.
        """
        monkeypatch.setattr("utils.program_backup.BACKUP_SCHEMA_VERSION", 7)

        backup = create_backup(name="Version Probe")

        with DatabaseHandler() as db:
            row = db.fetch_one(
                "SELECT schema_version FROM program_backups WHERE id = ?",
                (backup['id'],),
            )

        assert row is not None
        assert row['schema_version'] == 7

    @pytest.mark.parametrize("foreign_version", [0, 1, 3])
    def test_restore_ignores_foreign_schema_version(
        self, clean_db, exercise_factory, workout_plan_factory, foreign_version
    ):
        """Restore is version-blind by decision, not by omission.

        The current version is 2 (#567 added the four execution columns). 0, 1 and 3
        are the representative foreign values: one that no build ever wrote, the
        previous version, and one above the current. A backup relabelled with any of
        them restores exactly as it would under its own label. NULL is not covered
        because the column is ``NOT NULL``, so no supported path can produce it.
        """
        exercise_factory("Bench Press", primary_muscle_group="Chest")
        workout_plan_factory(
            exercise_name="Bench Press", routine="Workout A",
            sets=3, min_rep_range=6, max_rep_range=8, weight=100.0,
        )
        backup = create_backup(name=f"Foreign v{foreign_version}")

        with DatabaseHandler() as db:
            db.execute_query(
                "UPDATE program_backups SET schema_version = ? WHERE id = ?",
                (foreign_version, backup['id']),
            )

        result = restore_backup(backup['id'])

        assert result['restored_count'] == 1
        assert result['skipped'] == []

        with DatabaseHandler() as db:
            rows = db.fetch_all("SELECT exercise FROM user_selection")
        assert [row['exercise'] for row in rows] == ["Bench Press"]


class TestProgramBackupAPI:
    """Test suite for program backup API endpoints."""

    def test_unicode_json_backup_preserves_metadata_and_restored_plan(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        routine = "אימון כוח – Café"
        exercise = exercise_factory("לחיצת חזה – Développé")
        note = "הערות – entraînement 🏋️"
        workout_plan_factory(
            exercise_name=exercise, routine=routine, sets=3,
            min_rep_range=6, max_rep_range=8, weight=52.5,
        )

        response = client.post(
            '/api/backups',
            data=json.dumps(
                {'name': routine, 'note': note}, ensure_ascii=False
            ).encode('utf-8'),
            content_type='application/json; charset=utf-8',
        )
        assert response.status_code == 200
        created = json.loads(response.data.decode('utf-8', errors='strict'))
        assert created['ok'] is True
        assert created['data']['name'] == routine
        assert created['data']['note'] == note
        backup_id = created['data']['id']

        response = client.get(f'/api/backups/{backup_id}')
        assert response.status_code == 200
        detail = json.loads(response.data.decode('utf-8', errors='strict'))['data']
        assert detail['name'] == routine
        assert detail['note'] == note
        assert len(detail['items']) == 1
        item = detail['items'][0]
        expected = {
            'routine': routine, 'exercise': exercise, 'sets': 3,
            'min_rep_range': 6, 'max_rep_range': 8, 'weight': 52.5,
        }
        assert {key: item[key] for key in expected} == expected

        clean_db.execute_query('DELETE FROM user_selection')
        response = client.post(f'/api/backups/{backup_id}/restore')
        assert response.status_code == 200
        restored = json.loads(response.data.decode('utf-8', errors='strict'))
        assert restored['ok'] is True
        assert restored['data']['restored_count'] == 1
        rows = clean_db.fetch_all(
            'SELECT routine, exercise, sets, min_rep_range, max_rep_range, '
            'weight FROM user_selection'
        )
        assert [dict(row) for row in rows] == [expected]

    def test_backup_center_page_renders(self, client, clean_db):
        """The dedicated backup page should render successfully."""
        response = client.get('/backup')

        assert response.status_code == 200
        body = response.get_data(as_text=True)
        assert "Backup Center" in body
        assert "Save Current Program" in body
        assert "programLibraryModal" not in body
    
    def test_api_list_backups(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test GET /api/backups returns list of backups."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        create_backup(name="API Test Backup")
        
        response = client.get('/api/backups')
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert len(data['data']) == 1
        assert data['data'][0]['name'] == "API Test Backup"

    def test_api_responses_carry_schema_version(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """schema_version stays part of all four response shapes that carry it.

        It is informational (Testing Strategy D6 / ADR-008), but it is shipped, so
        removing it from any of these payloads is a response-contract change and must
        fail here first.
        """
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        created = client.post('/api/backups', json={'name': 'Contract Backup'}).get_json()
        assert 'schema_version' in created['data']
        backup_id = created['data']['id']

        listed = client.get('/api/backups').get_json()
        assert 'schema_version' in listed['data'][0]

        detail = client.get(f'/api/backups/{backup_id}').get_json()
        assert 'schema_version' in detail['data']

        patched = client.patch(
            f'/api/backups/{backup_id}', json={'name': 'Renamed Backup'}
        ).get_json()
        assert 'schema_version' in patched['data']

    def test_api_create_backup(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test POST /api/backups creates a backup."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        response = client.post('/api/backups', 
            json={'name': 'New Backup', 'note': 'Test note'},
            content_type='application/json'
        )
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert data['data']['name'] == "New Backup"
        assert data['data']['item_count'] == 1
    
    def test_api_create_backup_requires_name(self, client, clean_db):
        """Test POST /api/backups requires name."""
        response = client.post('/api/backups',
            json={'note': 'No name'},
            content_type='application/json'
        )
        
        assert response.status_code == 400
        data = response.get_json()
        assert data['ok'] is False
        assert 'name' in data['error']['message'].lower()
    
    def test_api_get_backup_details(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test GET /api/backups/<id> returns backup details."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        backup = create_backup(name="Detail Test")
        
        response = client.get(f'/api/backups/{backup["id"]}')
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert data['data']['name'] == "Detail Test"
        assert 'items' in data['data']
        assert len(data['data']['items']) == 1
    
    def test_api_get_backup_not_found(self, client, clean_db):
        """Test GET /api/backups/<id> returns 404 for missing backup."""
        response = client.get('/api/backups/99999')
        
        assert response.status_code == 404
        data = response.get_json()
        assert data['ok'] is False
    
    def test_api_restore_backup(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test POST /api/backups/<id>/restore restores backup."""
        ex1 = exercise_factory("Original Exercise")
        workout_plan_factory(exercise_name=ex1)
        
        backup = create_backup(name="Restore Test")
        
        # Clear and add new data
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM user_selection")
        
        response = client.post(f'/api/backups/{backup["id"]}/restore',
            content_type='application/json'
        )
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert data['data']['restored_count'] == 1
    
    def test_api_delete_backup(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test DELETE /api/backups/<id> deletes backup."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        backup = create_backup(name="To Delete")
        
        response = client.delete(f'/api/backups/{backup["id"]}')
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        
        # Verify backup is gone
        assert get_backup_details(backup['id']) is None

    def test_delete_route_returns_500_and_keeps_backup_when_header_delete_fails(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """A failing header delete answers a generic 500 and leaves the backup whole."""
        import utils.config

        ex1 = exercise_factory("Bench Press", primary_muscle_group="Chest")
        ex2 = exercise_factory("Squat", primary_muscle_group="Quadriceps")
        workout_plan_factory(exercise_name=ex1, routine="Workout A", sets=3, weight=100.0)
        workout_plan_factory(exercise_name=ex2, routine="Workout B", sets=4, weight=120.0)
        backup_id = create_backup(name="To Delete")['id']

        def snapshot():
            # Fresh connection each time, full row values (not counts).
            conn = sqlite3.connect(utils.config.DB_FILE)
            try:
                header = conn.execute(
                    "SELECT * FROM program_backups WHERE id = ?", (backup_id,)
                ).fetchall()
                items = conn.execute(
                    "SELECT * FROM program_backup_items WHERE backup_id = ? ORDER BY id",
                    (backup_id,),
                ).fetchall()
                return header, items
            finally:
                conn.close()

        def run_ddl(statement):
            conn = sqlite3.connect(utils.config.DB_FILE)
            try:
                conn.execute(statement)
                conn.commit()
            finally:
                conn.close()

        before = snapshot()
        assert len(before[0]) == 1
        assert len(before[1]) == 2

        run_ddl(
            "CREATE TRIGGER fail_header_delete BEFORE DELETE ON program_backups "
            "BEGIN SELECT RAISE(ABORT, 'forced header delete failure'); END"
        )

        response = client.delete(f'/api/backups/{backup_id}')

        assert response.status_code == 500
        data = response.get_json()
        assert data == {
            'ok': False,
            'status': 'error',
            'message': 'Failed to delete backup',
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': 'Failed to delete backup',
                'requestId': data['error']['requestId'],
            },
        }
        assert 'forced header delete failure' not in response.get_data(as_text=True)

        assert snapshot() == before
        detail = client.get(f'/api/backups/{backup_id}')
        assert detail.status_code == 200
        assert len(detail.get_json()['data']['items']) == 2

        run_ddl("DROP TRIGGER fail_header_delete")
        retry = client.delete(f'/api/backups/{backup_id}')

        assert retry.status_code == 200
        assert retry.get_json()['ok'] is True
        assert snapshot() == ([], [])

    def test_api_patch_backup_updates_name(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test PATCH /api/backups/<id> updates the backup name."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        backup = create_backup(name="Before", note="Original note")

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            json={'name': 'After'},
            content_type='application/json'
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert data['data']['name'] == 'After'
        assert data['data']['note'] == 'Original note'

        refreshed = get_backup_details(backup['id'])
        assert refreshed is not None
        assert refreshed['name'] == 'After'

    def test_api_patch_backup_updates_note(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test PATCH /api/backups/<id> updates the backup note."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        backup = create_backup(name="Before", note="Original note")

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            json={'note': 'Updated note'},
            content_type='application/json'
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert data['data']['name'] == 'Before'
        assert data['data']['note'] == 'Updated note'

        refreshed = get_backup_details(backup['id'])
        assert refreshed is not None
        assert refreshed['note'] == 'Updated note'

    def test_api_patch_backup_rejects_empty_name(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test PATCH /api/backups/<id> rejects an empty name."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        backup = create_backup(name="Before")

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            json={'name': ''},
            content_type='application/json'
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'VALIDATION_ERROR'

    def test_api_patch_backup_rejects_oversized_name(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test PATCH /api/backups/<id> rejects a name longer than 100 characters."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        backup = create_backup(name="Before")

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            json={'name': 'x' * 101},
            content_type='application/json'
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'VALIDATION_ERROR'

    def test_api_patch_backup_rejects_oversized_note(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test PATCH /api/backups/<id> rejects a note longer than 500 characters."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        backup = create_backup(name="Before")

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            json={'note': 'x' * 501},
            content_type='application/json'
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'VALIDATION_ERROR'

    def test_api_create_backup_lone_surrogate_name_returns_generic_error(self, client, clean_db):
        """A lone-surrogate name fails in sqlite; the codec text must not be echoed."""
        response = client.post(
            '/api/backups',
            data='{"name": "\\ud800"}',
            content_type='application/json',
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'VALIDATION_ERROR'
        assert data['message'] == 'Invalid request data.'
        body = response.get_data(as_text=True)
        for leaked in ('surrogates', 'codec', 'NaN to integer'):
            assert leaked not in body
        assert list_backups() == []

    def test_api_patch_backup_lone_surrogate_name_returns_generic_error(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """PATCH with a lone-surrogate name answers generically and keeps the old name."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        backup = create_backup(name="Before")

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            data='{"name": "\\ud800"}',
            content_type='application/json',
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'VALIDATION_ERROR'
        assert data['message'] == 'Invalid request data.'
        body = response.get_data(as_text=True)
        for leaked in ('surrogates', 'codec', 'NaN to integer'):
            assert leaked not in body
        refreshed = get_backup_details(backup['id'])
        assert refreshed is not None
        assert refreshed['name'] == 'Before'

    def test_api_patch_backup_not_found(self, client, clean_db):
        """Test PATCH /api/backups/<id> returns 404 when the backup does not exist."""
        response = client.patch(
            '/api/backups/99999',
            json={'name': 'Missing'},
            content_type='application/json'
        )

        assert response.status_code == 404
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'NOT_FOUND'

    def test_api_patch_preserves_created_at_and_id(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test PATCH /api/backups/<id> keeps immutable fields unchanged."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        backup = create_backup(name="Before", note="Original note")
        original = get_backup_details(backup['id'])
        assert original is not None

        response = client.patch(
            f'/api/backups/{backup["id"]}',
            json={'name': 'After'},
            content_type='application/json'
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data['data']['id'] == original['id']
        assert data['data']['backup_type'] == original['backup_type']

        refreshed = get_backup_details(backup['id'])
        assert refreshed is not None
        assert refreshed['id'] == original['id']
        assert refreshed['created_at'] == original['created_at']
        assert refreshed['backup_type'] == original['backup_type']

    def test_api_created_at_is_the_stored_local_time(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test every backup endpoint returns the stored created_at as ISO 8601 (#843)."""
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")

        created = client.post('/api/backups', json={'name': 'Stamped'}).get_json()['data']
        stored = clean_db.fetch_one("SELECT created_at FROM program_backups WHERE id = ?", (created['id'],))
        assert stored is not None
        expected = stored['created_at'].isoformat()

        listed = client.get('/api/backups').get_json()['data']
        assert len(listed) == 1
        detail = client.get(f"/api/backups/{created['id']}").get_json()['data']
        patched = client.patch(f"/api/backups/{created['id']}", json={'note': 'Edited'}).get_json()['data']
        assert [created['created_at'], listed[0]['created_at'], detail['created_at'], patched['created_at']] == [
            expected
        ] * 4

        # A value the converter cannot parse comes back as stored.
        clean_db.execute_query(
            "UPDATE program_backups SET created_at = ? WHERE id = ?", ('2026-11-25T08:00:00Z', created['id'])
        )
        response = client.get('/api/backups')
        assert response.status_code == 200
        assert response.get_json()['data'][0]['created_at'] == '2026-11-25T08:00:00Z'


class TestEraseDataDeletesBackups:
    """Test the erase-data endpoint deletes all data including backups."""
    
    def test_erase_data_deletes_backups(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test that /erase-data deletes all backups (full reset)."""
        # Setup: Create exercise and add to workout plan
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        # Create some backups
        create_backup(name="Manual Backup 1")
        create_backup(name="Manual Backup 2")
        
        # Verify backups exist
        backups_before = list_backups()
        assert len(backups_before) == 2
        
        # Call erase-data
        response = client.post('/erase-data', json={"confirm": "ERASE_ALL_DATA"})
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        
        # Verify all backups are deleted
        backups_after = list_backups()
        assert len(backups_after) == 0
    
    def test_erase_data_on_empty_database(self, client, clean_db):
        """Test that /erase-data works on empty database."""
        # Ensure program is empty
        assert get_active_program_count() == 0
        
        # Call erase-data
        response = client.post('/erase-data', json={"confirm": "ERASE_ALL_DATA"})
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['ok'] is True
        assert data['data'] == {"auto_backup": None, "auto_backup_skipped": "testing"}
    
    def test_erase_data_leaves_usable_tables(self, client, clean_db, exercise_factory, workout_plan_factory):
        """Test that the tables /erase-data cleared can be used again at once."""
        # Setup: Create exercise and workout plan
        exercise_factory("Test Exercise")
        workout_plan_factory(exercise_name="Test Exercise")
        
        # Create a backup
        create_backup(name="Test Backup")
        
        # Call erase-data
        response = client.post('/erase-data', json={"confirm": "ERASE_ALL_DATA"})
        assert response.status_code == 200
        
        # Verify workout plan is cleared
        assert get_active_program_count() == 0
        
        # Verify backups are cleared
        backups = list_backups()
        assert len(backups) == 0
        
        # Verify we can create new backups (the tables are still in place)
        exercise_factory("New Exercise")
        workout_plan_factory(exercise_name="New Exercise")
        new_backup = create_backup(name="New Backup After Erase")
        assert new_backup is not None
        assert new_backup['item_count'] == 1


# Columns that the program backup snapshot owns and is responsible for restoring
# row-for-row (see utils/program_backup.py create_backup / restore_backup). The
# active program's surrogate ``id`` is intentionally excluded: restore re-inserts
# rows, so ids are not preserved and are not part of the backup contract.
#
# Since #567 the snapshot also owns the four execution columns, so this tuple is
# every ``user_selection`` column except ``id`` --
# ``test_backup_owns_every_user_selection_column_except_id`` holds it to that.
_PRE_EXECUTION_OWNED_COLUMNS = (
    "routine", "exercise", "sets", "min_rep_range", "max_rep_range",
    "rir", "rpe", "weight", "exercise_order", "superset_group",
)
_EXECUTION_OWNED_COLUMNS = (
    "execution_style", "time_cap_seconds", "emom_interval_seconds", "emom_rounds",
)
_BACKUP_OWNED_COLUMNS: tuple[str, ...] = (
    _PRE_EXECUTION_OWNED_COLUMNS + _EXECUTION_OWNED_COLUMNS
)
# Number of rows _seed_known_program() inserts.
_KNOWN_PROGRAM_SIZE = 7


def _owned_columns_without(absent):
    """The backup-owned columns of a ``user_selection`` that lacks ``absent``.

    With ``absent=("exercise_order",)`` this is what a backup taken before the
    ``exercise_order`` startup ALTER captured.
    """
    return tuple(c for c in _BACKUP_OWNED_COLUMNS if c not in absent)


def _none_safe_key(row):
    """Sort key that tolerates NULL (None) values mixed with real values."""
    return tuple((value is None, value) for value in row)


def _snapshot_user_selection(db, columns=_BACKUP_OWNED_COLUMNS):
    """Return a deterministically ordered list of user_selection rows.

    Ordering is by value (not by id) so two snapshots can be compared row-for-row
    regardless of the surrogate ids assigned on insert/restore.
    """
    select_cols = ", ".join(columns)
    rows = db.fetch_all(f"SELECT {select_cols} FROM user_selection")
    return sorted(
        (tuple(row[col] for col in columns) for row in rows),
        key=_none_safe_key,
    )


def _user_selection_columns_except_id(db):
    """Every ``user_selection`` column the database actually has, minus ``id``."""
    return {
        row["name"] for row in db.fetch_all("PRAGMA table_info(user_selection)")
    } - {"id"}


def _seed_known_program(exercise_factory):
    """Seed a known multi-routine program with ordering, RIR/RPE, rep ranges,
    weights, a superset pair, and one ``amrap`` and one ``emom`` row. Returns the
    inserted row tuples (backup-owned columns) for reference.

    A column the current ``user_selection`` does not have is left out of the
    insert, so the same program can be seeded into a schema that lacks
    ``exercise_order``, ``superset_group`` or both.
    """
    rows = [
        # routine, exercise, sets, min, max, rir, rpe, weight, order, superset,
        #     style, time cap, EMOM interval, EMOM rounds
        ("Upper A", "Bench Press", 3, 6, 8, 2, 8.0, 100.0, 1, "ss-1",
         "standard", None, None, None),
        ("Upper A", "Incline Press", 3, 8, 10, 1, 9.0, 60.0, 2, "ss-1",
         "standard", None, None, None),
        ("Upper A", "Barbell Row", 4, 8, 12, 2, 7.5, 80.0, 3, None,
         "standard", None, None, None),
        ("Lower B", "Squat", 4, 5, 5, 3, 7.0, 140.0, 4, None,
         "standard", None, None, None),
        ("Lower B", "Deadlift", 2, 3, 5, 1, 9.5, 180.0, 5, None,
         "standard", None, None, None),
        ("Lower B", "Kettlebell Swing", 3, 10, 15, 2, 8.0, 24.0, 6, None,
         "amrap", 120, None, None),
        ("Lower B", "Push Up", 5, 8, 10, 3, 7.0, 0.0, 7, None,
         "emom", None, 60, 10),
    ]
    assert len(rows) == _KNOWN_PROGRAM_SIZE
    for name in {row[1] for row in rows}:
        exercise_factory(name)
    with DatabaseHandler() as db:
        # Honor schemas where an optional column is absent (pre-ALTER states).
        present = _user_selection_columns_except_id(db)
        columns = [c for c in _BACKUP_OWNED_COLUMNS if c in present]
        placeholders = ", ".join("?" for _ in columns)
        for row in rows:
            values = dict(zip(_BACKUP_OWNED_COLUMNS, row))
            db.execute_query(
                f"INSERT INTO user_selection ({', '.join(columns)}) "
                f"VALUES ({placeholders})",
                tuple(values[c] for c in columns),
            )
    return rows


class TestUserSelectionBackupIntegrity:
    """Row-for-row integrity of the user_selection backup/restore round-trip.

    Backup scope is intentionally ``user_selection`` program state only (routines
    and planned selections), per CLAUDE.md §1. These tests assert that every
    backup-owned column survives a snapshot → mutate → restore round-trip exactly.
    They deliberately do not assert that workout_log / profile / calibration rows
    survive: restore intentionally deletes workout_log when replacing the program.

    Each comparison is made twice: first over the columns a backup carried before
    #567, then over every owned column. A failure of the first is a regression in
    long-standing behavior; a failure of the second alone is in the four
    execution fields.
    """

    def test_backup_owns_every_user_selection_column_except_id(self, clean_db):
        """The integrity tests below compare every ``user_selection`` column but ``id``.

        A column added to ``user_selection`` without a decision about backing it up
        fails here, rather than being silently reset to its default by a restore --
        which is what happened to the four execution fields (#567).
        """
        with DatabaseHandler() as db:
            actual = _user_selection_columns_except_id(db)

        assert actual == set(_BACKUP_OWNED_COLUMNS)

    def test_restore_preserves_user_selection_row_for_row(self, clean_db, exercise_factory):
        """Full program restore reproduces every backup-owned column exactly."""
        _seed_known_program(exercise_factory)

        with DatabaseHandler() as db:
            before = _snapshot_user_selection(db)
            pre_execution_before = _snapshot_user_selection(db, _PRE_EXECUTION_OWNED_COLUMNS)
        assert len(before) == _KNOWN_PROGRAM_SIZE

        backup = create_backup(name="Integrity Program")

        # Erase the active program (workout_log first to respect FK intent).
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM workout_log")
            db.execute_query("DELETE FROM user_selection")
        assert get_active_program_count() == 0

        result = restore_backup(backup["id"])
        assert result["restored_count"] == _KNOWN_PROGRAM_SIZE
        assert result["skipped"] == []

        with DatabaseHandler() as db:
            after = _snapshot_user_selection(db)
            pre_execution_after = _snapshot_user_selection(db, _PRE_EXECUTION_OWNED_COLUMNS)

        assert pre_execution_after == pre_execution_before
        assert after == before

    def test_restore_over_non_empty_program_matches_snapshot(self, clean_db, exercise_factory):
        """Restore over a different non-empty program yields exactly the snapshot."""
        _seed_known_program(exercise_factory)

        with DatabaseHandler() as db:
            before = _snapshot_user_selection(db)
            pre_execution_before = _snapshot_user_selection(db, _PRE_EXECUTION_OWNED_COLUMNS)

        backup = create_backup(name="Integrity Program")

        # Replace the active program with a different, non-empty program whose
        # execution style must not leak into the restored rows.
        exercise_factory("Leg Press")
        intervening = (
            "Intervening", "Leg Press", 5, 12, 15, 0, 10.0, 200.0, 9, "zz-9",
            "amrap", 45, None, None,
        )
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM workout_log")
            db.execute_query("DELETE FROM user_selection")
            db.execute_query(
                f"INSERT INTO user_selection ({', '.join(_BACKUP_OWNED_COLUMNS)}) "
                f"VALUES ({', '.join('?' for _ in _BACKUP_OWNED_COLUMNS)})",
                intervening,
            )
            assert _snapshot_user_selection(db) == [intervening]
        assert get_active_program_count() == 1

        result = restore_backup(backup["id"])
        assert result["restored_count"] == _KNOWN_PROGRAM_SIZE

        with DatabaseHandler() as db:
            after = _snapshot_user_selection(db)
            pre_execution_after = _snapshot_user_selection(db, _PRE_EXECUTION_OWNED_COLUMNS)

        assert pre_execution_after == pre_execution_before
        assert after == before
        assert intervening not in after  # intervening program fully replaced

    @pytest.mark.parametrize(
        "absent",
        [
            ("exercise_order",),
            ("superset_group",),
            ("exercise_order", "superset_group"),
        ],
        ids=["exercise_order_absent", "superset_group_absent", "both_absent"],
    )
    def test_restore_when_user_selection_lacks_optional_columns(
        self, clean_db, exercise_factory, absent
    ):
        """Backup and restore work whichever optional columns ``user_selection`` has.

        ``exercise_order`` is added to an existing database by a startup ALTER, and
        ``superset_group`` by a migration, so a database can meet a backup or a
        restore without either. Three things are held here, for each column absent
        and for both:

        1. a backup taken while a column is absent stores NULL for it;
        2. restoring into a ``user_selection`` that still lacks the column leaves
           it out of the insert and reproduces every other owned column;
        3. once the column has been added, the same backup restores row-for-row
           with that column NULL.
        """
        present = _owned_columns_without(absent)
        pre_execution_present = tuple(
            c for c in present if c in _PRE_EXECUTION_OWNED_COLUMNS
        )

        # Pre-ALTER state: user_selection without the absent column(s).
        with DatabaseHandler() as db:
            for column in absent:
                db.execute_query(f"ALTER TABLE user_selection DROP COLUMN {column}")
                assert not column_exists(db, "user_selection", column)

        _seed_known_program(exercise_factory)

        with DatabaseHandler() as db:
            before = _snapshot_user_selection(db, columns=present)
            pre_execution_before = _snapshot_user_selection(db, columns=pre_execution_present)
        assert len(before) == _KNOWN_PROGRAM_SIZE

        # 1. The backup is taken while the column(s) are absent.
        backup = create_backup(name="Pre-ALTER Program")
        details = get_backup_details(backup["id"])
        assert details is not None
        assert len(details["items"]) == _KNOWN_PROGRAM_SIZE
        for column in absent:
            assert all(item[column] is None for item in details["items"])

        # 2. Erase and restore while the column(s) are still absent.
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM workout_log")
            db.execute_query("DELETE FROM user_selection")

        result = restore_backup(backup["id"])
        assert result["restored_count"] == _KNOWN_PROGRAM_SIZE
        assert result["skipped"] == []

        with DatabaseHandler() as db:
            for column in absent:
                assert not column_exists(db, "user_selection", column)
            after = _snapshot_user_selection(db, columns=present)
            pre_execution_after = _snapshot_user_selection(db, columns=pre_execution_present)

        assert pre_execution_after == pre_execution_before
        assert after == before

        # 3. The migrations run on the upgraded DB, adding the column(s).
        if "exercise_order" in absent:
            assert initialize_exercise_order() is True
        if "superset_group" in absent:
            with DatabaseHandler() as db:
                db.execute_query(
                    "ALTER TABLE user_selection ADD COLUMN superset_group TEXT DEFAULT NULL"
                )
        with DatabaseHandler() as db:
            for column in absent:
                assert column_exists(db, "user_selection", column)

        # Erase and restore the pre-ALTER backup into the post-ALTER schema.
        with DatabaseHandler() as db:
            db.execute_query("DELETE FROM workout_log")
            db.execute_query("DELETE FROM user_selection")

        result = restore_backup(backup["id"])
        assert result["restored_count"] == _KNOWN_PROGRAM_SIZE
        assert result["skipped"] == []

        with DatabaseHandler() as db:
            after = _snapshot_user_selection(db, columns=present)
            pre_execution_after = _snapshot_user_selection(db, columns=pre_execution_present)
            added_values = db.fetch_all(
                f"SELECT {', '.join(absent)} FROM user_selection"
            )

        assert pre_execution_after == pre_execution_before
        assert after == before
        assert len(added_values) == _KNOWN_PROGRAM_SIZE
        for row in added_values:
            assert all(row[column] is None for column in absent)
