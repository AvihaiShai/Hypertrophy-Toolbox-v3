"""
Tests for data export functionality with focus on:
- Memory safety
- Filename sanitization
- Large dataset handling
- Streaming exports
"""

import logging
import os
import sqlite3
import pytest
import json
import re
import sys
import time
from concurrent.futures import Future
from datetime import datetime, timedelta, timezone
from functools import partial
from io import BytesIO
from pathlib import Path
from threading import Event, Thread, current_thread
from unittest.mock import Mock
from openpyxl import load_workbook
from openpyxl.utils.datetime import to_excel
from tests.generation_client import pinned_client
import utils.database as database
from utils.database import DatabaseHandler
from utils.export_utils import (
    sanitize_filename,
    create_content_disposition_header,
    generate_timestamped_filename,
    estimate_export_size,
    should_use_streaming,
    create_excel_workbook,
    _remove_temp_file_with_retry,
)
from utils.export_service import (
    WORKOUT_PLAN_COLUMNS,
    build_export_query,
    reorder_and_rename_columns,
    transform_muscle_value,
)
from utils.fatigue import reporting_day
from utils.logger import get_logger


class TestPlanToLogImport:
    headers = {"X-Request-ID": "req_atomic_import"}
    inserted_body = (
        b'{"message":"Workout plan exported successfully (2 exercises)","ok":true,'
        b'"requestId":"req_atomic_import","status":"success"}\n'
    )
    skipped_body = (
        b'{"message":"All exercises already exist in the workout log (3 skipped)","ok":true,'
        b'"requestId":"req_atomic_import","status":"success"}\n'
    )
    inserted_log = "Successfully exported 2 exercises to workout log (skipped 1 duplicates)"
    skipped_log = "All 3 exercises already in workout log"

    @pytest.fixture
    def import_plan(self, exercise_factory, workout_plan_factory, workout_log_factory):
        press = exercise_factory("Atomic Import Press")
        row = exercise_factory("Atomic Import Row")
        existing = workout_plan_factory(exercise_name=press, routine="Import A")
        first = workout_plan_factory(
            exercise_name=press, routine="Import B", sets=4, rir=1, rpe=9, weight=60,
        )
        second = workout_plan_factory(
            exercise_name=row, routine="Import B", min_rep_range=10, max_rep_range=14,
        )
        workout_log_factory(plan_id=existing, exercise=press, routine="Import A")
        workout_log_factory(
            plan_id=existing, exercise=press, routine="Import A", scored_weight=65,
        )
        workout_log_factory(
            plan_id=first, workout_plan_id=None, exercise=press, routine="Import B",
            scored_weight=72.5,
        )
        before = self._snapshot()
        assert [log["workout_plan_id"] for log in before["workout_log"]] == [existing, existing, None]
        return first, second, before

    @staticmethod
    def _snapshot():
        with DatabaseHandler() as db:
            return {
                "user_selection": db.fetch_all("SELECT * FROM user_selection ORDER BY id"),
                "workout_log": db.fetch_all("SELECT * FROM workout_log ORDER BY id"),
            }

    def _post(self, client):
        return client.post("/export_to_workout_log", headers=self.headers)

    @staticmethod
    def _assert_success(response, expected_body):
        assert response.status_code == 200
        assert response.content_type == "application/json"
        assert response.data == expected_body

    def _assert_imported(self, before, missing_ids):
        after = self._snapshot()
        assert after["user_selection"] == before["user_selection"]
        old_log_count = len(before["workout_log"])
        assert after["workout_log"][:old_log_count] == before["workout_log"]
        inserted = after["workout_log"][old_log_count:]
        expected_columns = {
            "workout_plan_id": "id",
            "exercise": "exercise",
            "routine": "routine",
            "planned_sets": "sets",
            "planned_min_reps": "min_rep_range",
            "planned_max_reps": "max_rep_range",
            "planned_rir": "rir",
            "planned_rpe": "rpe",
            "planned_weight": "weight",
        }
        assert [row["workout_plan_id"] for row in inserted] == list(missing_ids)
        planned = {row["id"]: row for row in before["user_selection"]}
        for log in inserted:
            source = planned[log["workout_plan_id"]]
            assert {column: log[column] for column in expected_columns} == {
                column: source[key] for column, key in expected_columns.items()
            }
            assert log["created_at"]
            assert all(value is None for key, value in log.items() if key.startswith("scored_"))
        return after

    def test_import_keeps_zero_planned_weight_and_leaves_scored_weight_blank(
        self, client, clean_db, exercise_factory, workout_plan_factory,
    ):
        name = exercise_factory("TRX Pushup", equipment="Trx")
        plan_id = workout_plan_factory(exercise_name=name, weight=0.0)

        response = self._post(client)

        assert response.status_code == 200
        assert response.get_json()["ok"] is True
        log = clean_db.fetch_one(
            "SELECT planned_weight, scored_weight FROM workout_log WHERE workout_plan_id = ?",
            (plan_id,),
        )
        assert log == {"planned_weight": 0.0, "scored_weight": None}

    def test_same_name_and_legacy_logs_preserve_success_contracts(self, client, import_plan, caplog):
        first, second, before = import_plan
        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            self._assert_success(self._post(client), self.inserted_body)
            after = self._assert_imported(before, (first, second))
            self._assert_success(self._post(client), self.skipped_body)
        assert self._snapshot() == after
        assert caplog.messages.count(self.inserted_log) == 1
        assert caplog.messages.count(self.skipped_log) == 1

    def test_each_effort_edit_uses_one_write_and_survives_reload(
        self, client, exercise_factory, monkeypatch,
    ):
        writes = []
        execute = DatabaseHandler.execute_query

        def record(db, query, *args, **kwargs):
            sql = " ".join(query.lower().split())
            if sql.startswith(("insert into user_selection ", "update user_selection ", "update workout_log ")):
                writes.append(sql)
            return execute(db, query, *args, **kwargs)

        monkeypatch.setattr(DatabaseHandler, "execute_query", record)
        response = client.post("/add_exercise", json={
            "routine": "Push", "exercise": exercise_factory("Chest Press"), "weight": 60,
            "sets": 3, "min_rep_range": 8, "max_rep_range": 12, "rir": 2,
        })
        assert response.status_code == 200
        plan_id = response.get_json()["data"]["id"]
        assert len(writes) == 1
        plan, = client.get("/get_workout_plan").get_json()["data"]
        assert (plan["rir"], plan["rpe"]) == (2, 8)
        assert client.post("/update_exercise", json={
            "id": plan_id, "updates": {"rpe": 9},
        }).status_code == 200
        assert len(writes) == 2
        assert self._post(client).status_code == 200
        plan, = client.get("/get_workout_plan").get_json()["data"]
        assert (plan["rir"], plan["rpe"]) == (1, 9)
        log, = client.get("/get_workout_logs").get_json()["data"]
        assert (log["scored_rir"], log["scored_rpe"]) == (None, None)
        assert log["workout_plan_id"] == plan_id
        for updates, scores in [
            ({"scored_rir": 0}, (0, 10)),
            ({"scored_rpe": 8}, (2, 8)),
            ({"scored_rir": ""}, (None, None)),
        ]:
            writes.clear()
            response = client.post("/update_workout_log", json={"id": log["id"], "updates": updates})
            assert response.status_code == 200
            assert len(writes) == 1
            row, = client.get("/get_workout_logs").get_json()["data"]
            assert (row["planned_rir"], row["planned_rpe"]) == (1, 9)
            assert (row["scored_rir"], row["scored_rpe"]) == scores
            assert client.get("/get_workout_plan").get_json()["data"] == [plan]

    def test_effort_history_survives_import_scoring_and_repeat_import(
        self, client, exercise_factory, workout_plan_factory,
    ):
        pairs = [(1, 7), (2, 8.5), (None, 9), (0, None), (None, None), (10, 0), (3, 7)]
        plan_ids = [
            workout_plan_factory(exercise_name=exercise_factory(f"Lift {i}"), rir=rir, rpe=rpe)
            for i, (rir, rpe) in enumerate(pairs)
        ]
        first_id, edited_id = plan_ids[0], plan_ids[-1]
        for plan_id in plan_ids:
            assert client.post("/update_exercise", json={
                "id": plan_id, "updates": {"weight": 65},
            }).status_code == 200
        assert client.post("/update_exercise", json={
            "id": edited_id, "updates": {"rpe": 9},
        }).status_code == 200
        plan = client.get("/get_workout_plan").get_json()["data"]
        assert {row["id"]: (row["rir"], row["rpe"]) for row in plan} == {
            **dict(zip(plan_ids, pairs)), edited_id: (1, 9),
        }

        before = self._snapshot()
        assert self._post(client).status_code == 200
        imported = self._assert_imported(before, plan_ids)
        first = imported["workout_log"][0]
        assert first["workout_plan_id"] == first_id
        for updates, expected, status in [
            ({"scored_rir": 1}, (1, 9), "Achieved"),
            ({"scored_rpe": None}, (None, None), "Pending"),
            ({"scored_rir": 0}, (0, 10), "Achieved"),
        ]:
            assert client.post("/update_workout_log", json={
                "id": first["id"], "updates": updates,
            }).status_code == 200
            logs = client.get("/get_workout_logs").get_json()["data"]
            log = next(row for row in logs if row["id"] == first["id"])
            assert (log["scored_rir"], log["scored_rpe"]) == expected
            assert client.get(f"/check_progression/{first['id']}").get_json()["data"]["status"] == status
            assert self._snapshot() == {
                "user_selection": before["user_selection"],
                "workout_log": [
                    {**first, "scored_rir": expected[0], "scored_rpe": expected[1]},
                    *imported["workout_log"][1:],
                ],
            }

        # Editing the source later must not replace any linked log or its scores.
        assert client.post("/update_exercise", json={
            "id": first_id, "updates": {"rir": 1},
        }).status_code == 200
        extra_id = workout_plan_factory(exercise_name=exercise_factory("New lift"))
        before_repeat = self._snapshot()
        assert before_repeat["user_selection"][0]["rpe"] == 9
        assert self._post(client).status_code == 200
        self._assert_imported(before_repeat, [extra_id])

    def test_overlapping_imports_insert_each_missing_plan_id_once(
        self, app, import_plan, monkeypatch,
    ):
        first, second, before = import_plan
        first_client, second_client = pinned_client(app), pinned_client(app)
        wait_seconds = 5
        second_connected = Event()
        first_checked_missing = Event()
        second_contending = Event()
        first_may_insert = Event()
        first_finished = Event()
        connections = {}
        original_init = DatabaseHandler.__init__
        fetch_one = DatabaseHandler.fetch_one
        original_lock = database._DB_LOCK

        class ObservedLock:
            def acquire(self, blocking=True, timeout=-1):
                if current_thread() is second_thread and first_checked_missing.is_set():
                    if original_lock.acquire(blocking=False):
                        return True
                    second_contending.set()
                return original_lock.acquire(blocking, timeout)

            def release(self):
                original_lock.release()

            def __enter__(self):
                self.acquire()
                return self

            def __exit__(self, *_):
                self.release()

        def init(db, *args, **kwargs):
            original_init(db, *args, **kwargs)
            if current_thread() is first_thread:
                connections["first"] = db.connection
                assert second_connected.wait(wait_seconds), "Second import handler did not open"
            elif current_thread() is second_thread:
                connections["second"] = db.connection
                second_connected.set()
                assert first_checked_missing.wait(wait_seconds), "First import did not reach its write window"

        def observe_duplicate_check(db, sql, params=None):
            found = fetch_one(db, sql, params)
            if params != (first,) or "FROM workout_log" not in sql:
                return found
            if current_thread() is first_thread:
                assert found is None
                first_checked_missing.set()
                assert first_may_insert.wait(wait_seconds), "First import was never released"
            elif current_thread() is second_thread and found is None:
                # Without reservation, both requests can get a stale missing result.
                # Retain the stale result until the first request commits its inserts.
                second_contending.set()
                assert first_finished.wait(wait_seconds), "First import did not complete"
            return found

        observed_lock = ObservedLock()
        monkeypatch.setattr(database, "_DB_LOCK", observed_lock)
        transaction = sys.modules.get("utils.plan_action_transaction")
        if transaction is not None and getattr(transaction, "_DB_LOCK", None) is original_lock:
            monkeypatch.setattr(transaction, "_DB_LOCK", observed_lock)
        monkeypatch.setattr(DatabaseHandler, "__init__", init)
        monkeypatch.setattr(DatabaseHandler, "fetch_one", observe_duplicate_check)

        first_result, second_result = Future(), Future()

        def import_request(result, client):
            try:
                result.set_result(self._post(client))
            except BaseException as exc:
                result.set_exception(exc)
            finally:
                if current_thread() is first_thread:
                    first_finished.set()

        first_thread = Thread(target=import_request, args=(first_result, first_client), daemon=True)
        second_thread = Thread(target=import_request, args=(second_result, second_client), daemon=True)
        first_thread.start()
        second_thread.start()
        try:
            assert second_contending.wait(wait_seconds), "Second import did not overlap the first write window"
            assert not first_result.done() and not second_result.done()
            assert connections["first"] is not connections["second"]
        finally:
            first_may_insert.set()
            second_connected.set()
            first_checked_missing.set()
            first_thread.join(wait_seconds)
            second_thread.join(wait_seconds)
            assert not first_thread.is_alive() and not second_thread.is_alive()

        inserted_response, skipped_response = first_result.result(), second_result.result()
        self._assert_success(inserted_response, self.inserted_body)
        assert skipped_response.status_code == 200
        self._assert_imported(before, (first, second))
        self._assert_success(skipped_response, self.skipped_body)

    def test_import_completion_logs_follow_handler_exit(self, client, import_plan, monkeypatch):
        events = []
        close = DatabaseHandler.close

        def observe_close(db):
            # Before the route, the request hook reads the generation on its own handler (#1029).
            # It reads it once more after a request that wrote nothing, here the skipped import.
            event = "generation read closed" if db._migration else "handler closed"
            close(db)
            events.append(event)

        class ObserveCompletion(logging.Handler):
            def emit(self, record):
                message = record.getMessage()
                if message in (self_inserted_log, self_skipped_log):
                    events.append(message)

        self_inserted_log, self_skipped_log = self.inserted_log, self.skipped_log
        logger = get_logger()
        handler = ObserveCompletion(logging.INFO)
        logger.addHandler(handler)
        monkeypatch.setattr(DatabaseHandler, "close", observe_close)
        try:
            self._assert_success(self._post(client), self.inserted_body)
            self._assert_success(self._post(client), self.skipped_body)
        finally:
            logger.removeHandler(handler)
        assert events == [
            "generation read closed", "handler closed", self.inserted_log,
            "generation read closed", "handler closed", self.skipped_log, "generation read closed",
        ]

    def test_import_rolls_back_first_insert_then_retries_and_skips(
        self, client, clean_db, import_plan, caplog,
    ):
        first, second, before = import_plan
        fault = "plan import failed after the first missing row was inserted"
        clean_db.execute_query(f"""
            CREATE TRIGGER fail_plan_import BEFORE INSERT ON workout_log
            WHEN NEW.workout_plan_id = {second}
                AND EXISTS (SELECT 1 FROM workout_log WHERE workout_plan_id = {first})
            BEGIN SELECT RAISE(ABORT, '{fault}'); END
        """)

        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            response = self._post(client)
        assert response.status_code == 500
        assert response.get_json() == {
            "ok": False,
            "status": "error",
            "message": "Failed to export workout plan",
            "error": {
                "code": "EXPORT_FAILED",
                "message": "Failed to export workout plan",
                "requestId": self.headers["X-Request-ID"],
            },
        }
        assert any(
            record.exc_info
            and isinstance(record.exc_info[1], sqlite3.IntegrityError)
            and str(record.exc_info[1]) == fault
            for record in caplog.records
        )
        assert self._snapshot() == before
        assert not any(
            message.startswith(("Successfully exported ", "All 3 exercises already"))
            for message in caplog.messages
        )

        clean_db.execute_query("DROP TRIGGER fail_plan_import")
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            self._assert_success(self._post(client), self.inserted_body)
            after = self._assert_imported(before, (first, second))
            self._assert_success(self._post(client), self.skipped_body)
        assert self._snapshot() == after
        assert caplog.messages.count(self.inserted_log) == 1
        assert caplog.messages.count(self.skipped_log) == 1


@pytest.fixture
def plan_and_log_for_isolated_export(workout_plan_factory, workout_log_factory):
    plan_id = workout_plan_factory(sets=2)
    workout_log_factory(plan_id=plan_id)


class TestIsolatedMuscleSheet:
    @pytest.mark.parametrize("view_mode", ["simple", "advanced"])
    def test_failed_mapping_table_read(self, client, clean_db, plan_and_log_for_isolated_export, view_mode):
        clean_db.execute_query("DROP TABLE exercise_isolated_muscles")

        response = client.get(f"/export_to_excel?view_mode={view_mode}")

        assert response.status_code == 500
        assert response.is_json
        payload = response.get_json()
        assert payload["ok"] is False
        assert payload["status"] == "error"
        assert payload["error"]["code"] == "EXPORT_FAILED"
        assert payload["error"]["message"] == "Failed to export data to Excel. Please try again."
        assert "Content-Disposition" not in response.headers
        assert not response.data.startswith(b"PK")
        assert b"exercise_isolated_muscles" not in response.data
        assert b"Traceback" not in response.data

    @pytest.mark.parametrize("mapped", [False, True], ids=["unmapped", "mapped"])
    def test_healthy_mapping_table_read(self, client, clean_db, plan_and_log_for_isolated_export, mapped):
        if mapped:
            clean_db.execute_query(
                "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
                ("Test Exercise", "upper-pectoralis"),
            )

        response = client.get("/export_to_excel")

        assert response.status_code == 200
        assert response.headers["Content-Disposition"].startswith("attachment;")
        workbook = load_workbook(BytesIO(response.data), read_only=True, data_only=True)
        try:
            assert "Workout Plan" in workbook.sheetnames
            assert "Workout Log" in workbook.sheetnames
            assert "Weekly Summary" in workbook.sheetnames
            assert "Session Summary" in workbook.sheetnames
            assert "Categories" in workbook.sheetnames
            assert ("Isolated Muscles" in workbook.sheetnames) is mapped
            if mapped:
                headers, values = list(workbook["Isolated Muscles"].values)
                row = dict(zip(headers, values))
                assert row["isolated_muscle"] == "Upper Pectoralis"
                assert row["total_sets"] == 2
        finally:
            workbook.close()


@pytest.fixture(params=['simple', 'advanced'])
def execution_export(request, client, exercise_factory, workout_plan_factory,
                     workout_log_factory, clean_db):
    for index, (style, cap, interval, rounds) in enumerate([
        ('standard', None, None, None),
        ('amrap', 90, None, None),
        ('emom', None, 45, 8),
        ('emom', None, None, None),
        ('amrap', 'legacy-value', None, None),
    ], 1):
        name = exercise_factory(f'Export {index}')
        plan_id = workout_plan_factory(exercise_name=name)
        clean_db.execute_query(
            'UPDATE user_selection SET execution_style = ?, time_cap_seconds = ?, '
            'emom_interval_seconds = ?, emom_rounds = ?, exercise_order = ? WHERE id = ?',
            (style, cap, interval, rounds, index, plan_id),
        )
        if index == 1:
            workout_log_factory(plan_id=plan_id, exercise=name)

    response = client.get(f'/export_to_excel?view_mode={request.param}')
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.data), read_only=True, data_only=True)
    try:
        yield request.param, response, workbook
    finally:
        workbook.close()


class TestExecutionFieldExport:
    EXISTING_HEADERS = {
        'simple': [
            'Routine', 'Exercise', 'Primary Muscle', 'Secondary Muscle',
            'Tertiary Muscle', 'Isolated Muscles', 'Utility', 'Movement Pattern',
            'Movement Subpattern', 'Sets', 'Min Rep', 'Max Rep', 'RIR', 'RPE',
            'Weight (kg)', 'Style', 'Grips', 'Stabilizers', 'Synergists',
            'Superset Group', 'Exercise Order',
        ],
        'advanced': [
            'Routine', 'Exercise', 'Primary Muscle Group', 'Secondary Muscle Group',
            'Tertiary Muscle Group', 'Advanced Isolated Muscles', 'Utility',
            'Movement Pattern', 'Movement Subpattern', 'Sets', 'Min Rep Range',
            'Max Rep Range', 'RIR', 'RPE', 'Weight (kg)', 'Execution Style', 'Grips',
            'Stabilizers', 'Synergists', 'Superset Group', 'Exercise Order',
        ],
    }

    def test_existing_columns_and_sheets(self, execution_export):
        mode, response, workbook = execution_export
        headers, *rows = list(workbook['Workout Plan'].values)
        assert list(headers[:21]) == self.EXISTING_HEADERS[mode]
        assert [row[1] for row in rows] == [f'Export {i}' for i in range(1, 6)]
        for index, row in enumerate(rows, 1):
            assert row[9:15] == (3, 6, 8, 3, 7, 50)
            assert row[20] == index
        assert workbook.sheetnames == [
            'Workout Plan', 'Workout Log', 'Weekly Summary', 'Session Summary',
            'Categories',
        ]
        assert response.mimetype == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        assert 'attachment' in response.headers['Content-Disposition']
        assert 'workout_tracker_summary_' in response.headers['Content-Disposition']

    def test_timing_columns_and_values(self, execution_export):
        mode, _, workbook = execution_export
        headers, *rows = list(workbook['Workout Plan'].values)
        assert list(headers) == self.EXISTING_HEADERS[mode] + [
            'Time Cap (sec)', 'EMOM Interval (sec)', 'EMOM Rounds',
        ]
        assert [row[21:] for row in rows] == [
            (None, None, None), (90, None, None), (None, 45, 8),
            (None, None, None), ('legacy-value', None, None),
        ]

    @pytest.mark.parametrize('optional_columns', [
        ('superset_group', 'exercise_order'), ('exercise_order',), (),
    ])
    def test_timing_values_in_each_query_branch(
        self, optional_columns, monkeypatch, clean_db, workout_plan_factory,
    ):
        plan_id = workout_plan_factory()
        clean_db.execute_query(
            'UPDATE user_selection SET execution_style = ?, '
            'emom_interval_seconds = ?, emom_rounds = ? WHERE id = ?',
            ('emom', 45, 8, plan_id),
        )
        monkeypatch.setattr(
            'utils.export_service._column_exists',
            lambda db, table, column: column in optional_columns,
        )
        rows = clean_db.fetch_all(build_export_query(clean_db))
        assert len(rows) == 1
        assert {key: rows[0][key] for key in (
            'time_cap_seconds', 'emom_interval_seconds', 'emom_rounds',
        )} == {'time_cap_seconds': None, 'emom_interval_seconds': 45, 'emom_rounds': 8}


class TestFilenameSanitization:
    """Test filename sanitization for security and safety."""
    
    def test_sanitize_basic_filename(self):
        """Test basic filename sanitization."""
        result = sanitize_filename("workout_summary.xlsx")
        assert result == "workout_summary.xlsx"
    
    def test_sanitize_special_characters(self):
        """Test removal of special characters."""
        result = sanitize_filename("workout<script>.xlsx")
        assert result == "workout_script.xlsx"
        assert "<" not in result
        assert ">" not in result
    
    def test_sanitize_path_traversal(self):
        """Test protection against path traversal attacks."""
        result = sanitize_filename("../../etc/passwd.xlsx")
        assert result == "passwd.xlsx"
        assert ".." not in result
        assert "/" not in result
    
    def test_sanitize_windows_path(self):
        """Test handling of Windows paths."""
        result = sanitize_filename("C:\\Windows\\System32\\file.xlsx")
        assert result == "file.xlsx"
        assert "\\" not in result
    
    def test_sanitize_empty_filename(self):
        """Test fallback for empty filename."""
        result = sanitize_filename("")
        assert result == "export.xlsx"
    
    def test_sanitize_long_filename(self):
        """Test truncation of long filenames."""
        long_name = "a" * 300 + ".xlsx"
        result = sanitize_filename(long_name)
        assert len(result) <= 200
        assert result.endswith(".xlsx")
    
    def test_sanitize_spaces_and_underscores(self):
        """Test handling of spaces and underscores."""
        result = sanitize_filename("my    workout___file.xlsx")
        assert result == "my_workout_file.xlsx"
    
    def test_sanitize_no_extension(self):
        """Test adding xlsx extension when missing."""
        result = sanitize_filename("workout_summary")
        assert result == "workout_summary.xlsx"
    
    def test_sanitize_wrong_extension(self):
        """Test replacing wrong extension."""
        result = sanitize_filename("workout_summary.txt")
        assert result == "workout_summary.xlsx"


class TestContentDisposition:
    """Test Content-Disposition header generation."""
    
    def test_content_disposition_attachment(self):
        """Test attachment disposition."""
        result = create_content_disposition_header("workout.xlsx", attachment=True)
        assert "attachment" in result
        assert "workout.xlsx" in result
    
    def test_content_disposition_inline(self):
        """Test inline disposition."""
        result = create_content_disposition_header("workout.xlsx", attachment=False)
        assert "inline" in result
    
    def test_content_disposition_special_chars(self):
        """Test handling of special characters in filename."""
        result = create_content_disposition_header("workout<test>.xlsx")
        assert "<" not in result
        assert ">" not in result


class TestTimestampedFilename:
    """Test timestamped filename generation."""
    
    def test_generate_timestamped_filename(self):
        """Test basic timestamped filename generation."""
        result = generate_timestamped_filename("workout_summary")
        assert "workout_summary_" in result
        assert result.endswith(".xlsx")
        # Should contain timestamp pattern YYYYMMDD_HHMMSS
        assert len(result.split("_")) >= 3
    
    def test_timestamped_filename_custom_extension(self):
        """Test with custom extension - should still use xlsx."""
        result = generate_timestamped_filename("report", "csv")
        # Should still use xlsx as it's enforced for Excel workbooks
        assert result.endswith(".xlsx")
    
    def test_timestamped_filename_sanitized(self):
        """Test that generated filename is sanitized."""
        result = generate_timestamped_filename("my<test>file")
        assert "<" not in result
        assert ">" not in result


class TestExportSizeEstimation:
    """Test export size estimation for streaming decisions."""
    
    def test_estimate_small_export(self):
        """Test estimation for small export."""
        size = estimate_export_size(100, 10)
        assert size > 0
        assert size < 100000  # Less than 100KB
    
    def test_estimate_large_export(self):
        """Test estimation for large export."""
        size = estimate_export_size(10000, 20)
        assert size > 1000000  # More than 1MB
    
    def test_should_use_streaming_small(self):
        """Test that small exports don't use streaming."""
        result = should_use_streaming(100, 10)
        assert result is False
    
    def test_should_use_streaming_large(self):
        """Test that large exports use streaming."""
        result = should_use_streaming(100000, 50)
        assert result is True


class TestTempFileCleanupRetry:
    """Test the retry-based temp-file cleanup (replaces the old unconditional 0.5s sleep)."""

    def test_removes_file_on_first_try(self, tmp_path):
        """Normal case: no lock, file is removed immediately."""
        target = tmp_path / "sample.xlsx"
        target.write_text("data")

        result = _remove_temp_file_with_retry(str(target))

        assert result is True
        assert not target.exists()

    def test_missing_file_treated_as_success(self, tmp_path):
        """A file that's already gone (e.g. removed elsewhere) is not an error."""
        missing = tmp_path / "already_gone.xlsx"

        result = _remove_temp_file_with_retry(str(missing))

        assert result is True

    def test_recovers_from_transient_lock(self, tmp_path, monkeypatch):
        """Simulates a Windows-style transient PermissionError that clears after a couple tries."""
        import utils.export_utils as export_utils

        target = tmp_path / "locked.xlsx"
        target.write_text("data")

        real_remove = os.remove
        calls = {"count": 0}

        def flaky_remove(path):
            calls["count"] += 1
            if calls["count"] < 3:
                raise PermissionError("simulated transient lock")
            real_remove(path)

        monkeypatch.setattr(export_utils.os, "remove", flaky_remove)
        monkeypatch.setattr(export_utils, "time", _NoSleepTime())

        result = _remove_temp_file_with_retry(str(target), attempts=5, initial_delay=0.01)

        assert result is True
        assert calls["count"] == 3
        assert not target.exists()

    def test_exhausts_retries_and_logs_without_raising(self, tmp_path, monkeypatch, caplog):
        """A permanently locked file logs a warning and returns False instead of raising."""
        import logging
        import utils.export_utils as export_utils

        target = tmp_path / "permanently_locked.xlsx"
        target.write_text("data")

        def always_locked(path):
            raise PermissionError("permanently locked")

        monkeypatch.setattr(export_utils.os, "remove", always_locked)
        monkeypatch.setattr(export_utils, "time", _NoSleepTime())
        caplog.set_level(logging.WARNING, logger="hypertrophy_toolbox")

        result = _remove_temp_file_with_retry(str(target), attempts=3, initial_delay=0.01)

        assert result is False
        assert any(
            "Failed to remove temporary file" in record.getMessage()
            for record in caplog.records
        )


class _NoSleepTime:
    """Stand-in for the `time` module that skips real delays in retry-backoff tests."""

    def sleep(self, seconds):
        pass


class TestWorkbookCleanupPaths:
    """Verify create_excel_workbook cleans up its temp file on both success and error paths."""

    def _spy_on_temp_file(self, monkeypatch):
        """Capture the temp file path xlsxwriter writes to, without changing behavior."""
        import tempfile as tempfile_module
        import utils.export_utils as export_utils

        captured = {}
        original_ntf = tempfile_module.NamedTemporaryFile

        def spy_ntf(*args, **kwargs):
            f = original_ntf(*args, **kwargs)
            captured["path"] = f.name
            return f

        monkeypatch.setattr(export_utils.tempfile, "NamedTemporaryFile", spy_ntf)
        return captured

    def test_success_path_produces_valid_workbook_and_removes_temp_file(self, app, monkeypatch):
        captured = self._spy_on_temp_file(monkeypatch)

        with app.app_context():
            response = create_excel_workbook(
                {"Sheet1": [{"col_a": 1, "col_b": "x"}]}, "test_export.xlsx"
            )

        assert response.status_code == 200
        wb = load_workbook(BytesIO(response.data))
        assert "Sheet1" in wb.sheetnames

        assert "path" in captured
        assert not os.path.exists(captured["path"])

    def test_error_path_still_removes_temp_file(self, app, monkeypatch):
        """If workbook construction fails partway through, the temp file must not leak."""
        import utils.export_utils as export_utils

        captured = self._spy_on_temp_file(monkeypatch)

        def boom(*args, **kwargs):
            raise ValueError("forced failure for test")

        monkeypatch.setattr(export_utils, "_setup_formats", boom)

        with app.app_context():
            with pytest.raises(ValueError):
                create_excel_workbook({"Sheet1": [{"col_a": 1}]}, "test_export.xlsx")

        assert "path" in captured
        assert not os.path.exists(captured["path"])


class TestExportsEndpoints:
    """Test export endpoints with actual requests."""

    def test_excel_export_preserves_unicode_text_and_numbers_in_unicode_path(
        self, client, clean_db, exercise_factory, workout_plan_factory, tmp_path
    ):
        routine = "אימון כוח – Café"
        exercise = exercise_factory("לחיצת חזה – Développé")
        workout_plan_factory(
            exercise_name=exercise, routine=routine, sets=3,
            min_rep_range=6, max_rep_range=8, weight=52.5,
        )

        response = client.get('/export_to_excel')
        assert response.status_code == 200
        destination = tmp_path / 'בדיקה Café' / 'אימון.xlsx'
        destination.parent.mkdir()
        destination.write_bytes(response.data)

        workbook = load_workbook(destination, read_only=True, data_only=True)
        try:
            rows = list(workbook['Workout Plan'].iter_rows(values_only=True))
            assert len(rows) == 2
            exported = dict(zip(rows[0], rows[1]))
            assert {
                key: exported[key]
                for key in ('Routine', 'Exercise', 'Sets', 'Min Rep', 'Max Rep', 'Weight (kg)')
            } == {
                'Routine': routine, 'Exercise': exercise, 'Sets': 3,
                'Min Rep': 6, 'Max Rep': 8, 'Weight (kg)': 52.5,
            }
        finally:
            workbook.close()
    
    def test_export_to_excel_structure(self, client, sample_workout_plan):
        """Test full Excel export structure."""
        response = client.get('/export_to_excel')
        
        assert response.status_code == 200
        assert response.headers['Content-Type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        
        # Verify Content-Disposition header
        assert 'Content-Disposition' in response.headers
        disposition = response.headers['Content-Disposition']
        assert 'attachment' in disposition
        assert 'workout_tracker_summary' in disposition
        assert '.xlsx' in disposition
        
        # Verify the file is valid Excel
        wb = load_workbook(BytesIO(response.data))
        assert wb is not None
        
        # Check for expected sheets
        sheet_names = wb.sheetnames
        assert 'Workout Plan' in sheet_names or len(sheet_names) >= 1
    
    def test_export_to_excel_filename_timestamp(self, client):
        """Test that exported filename includes timestamp."""
        response = client.get('/export_to_excel')
        
        disposition = response.headers['Content-Disposition']
        # Should contain timestamp pattern
        assert '_20' in disposition  # Year prefix
    
    def test_export_summary_with_method(self, client, sample_workout_log):
        """Test summary export with specific method."""
        response = client.post('/export_summary',
                               json={'method': 'Total'},
                               content_type='application/json')
        
        assert response.status_code == 200
        assert response.headers['Content-Type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        
        # Verify filename includes method
        disposition = response.headers['Content-Disposition']
        assert 'workout_summary_Total' in disposition
    
    def test_export_summary_invalid_method(self, client):
        """Test summary export with invalid method gracefully."""
        response = client.post('/export_summary',
                               json={'method': 'InvalidMethod'},
                               content_type='application/json')
        
        # Should still succeed or return graceful error
        assert response.status_code in [200, 400]
    
    def test_export_to_workout_log_success(self, client, sample_workout_plan):
        """Test exporting workout plan to workout log."""
        response = client.post('/export_to_workout_log')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'success'
        assert 'message' in data

    def test_export_to_workout_log_rejects_get(self, client, sample_workout_plan):
        """Importing a plan is a write operation and must remain POST-only."""
        response = client.get('/export_to_workout_log')

        assert response.status_code == 405

    def test_export_to_workout_log_preserves_exercise_order(
        self, client, sample_workout_plan
    ):
        """Importing a plan must not repair or otherwise rewrite plan ordering."""
        from utils.database import DatabaseHandler

        with DatabaseHandler() as db:
            db.execute_query("UPDATE user_selection SET exercise_order = NULL")
            before_rows = db.fetch_all(
                "SELECT id, exercise_order FROM user_selection ORDER BY id"
            )
            before_snapshot = [
                (row["id"], row["exercise_order"]) for row in before_rows
            ]

        response = client.post('/export_to_workout_log')

        assert response.status_code == 200
        with DatabaseHandler() as db:
            after_rows = db.fetch_all(
                "SELECT id, exercise_order FROM user_selection ORDER BY id"
            )
        assert [
            (row["id"], row["exercise_order"]) for row in after_rows
        ] == before_snapshot

    @pytest.mark.parametrize(
        ("weight", "rir", "minimum", "maximum"),
        [(0, 0, 8, 8), (1000, 10, 8, 12)],
    )
    def test_export_to_workout_log_accepts_canonical_boundaries(
        self, client, sample_workout_plan, weight, rir, minimum, maximum
    ):
        from utils.database import DatabaseHandler

        with DatabaseHandler() as db:
            db.execute_query(
                "UPDATE user_selection SET weight = ?, rir = ?, "
                "min_rep_range = ?, max_rep_range = ?",
                (weight, rir, minimum, maximum),
            )

        response = client.post('/export_to_workout_log')
        assert response.status_code == 200

    @pytest.mark.parametrize(
        ("column", "value"),
        [
            ("weight", -0.01), ("weight", 1000.01),
            ("rir", -0.01), ("rir", 10.01),
            ("min_rep_range", 13), ("max_rep_range", 7),
        ],
    )
    def test_export_to_workout_log_rejects_invalid_legacy_plan_atomically(
        self, client, sample_workout_plan, column, value
    ):
        from utils.database import DatabaseHandler

        with DatabaseHandler() as db:
            db.execute_query(f"UPDATE user_selection SET {column} = ?", (value,))

        response = client.post('/export_to_workout_log')
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
        with DatabaseHandler() as db:
            row = db.fetch_one("SELECT COUNT(*) AS count FROM workout_log")
        assert row is not None
        assert row["count"] == 0
    
    def test_export_to_workout_log_names_the_inverted_row(
        self, client, sample_workout_plan
    ):
        """R2.1: an inverted rep range must name the row the user has to repair.

        The plan-to-log toast shows this server message. The status, code and
        atomicity are asserted by the parametrized test above; what is pinned
        here is the message, which was previously returned bare.
        """
        from utils.database import DatabaseHandler

        with DatabaseHandler() as db:
            db.execute_query("UPDATE user_selection SET min_rep_range = 13")

        response = client.post('/export_to_workout_log')

        assert response.status_code == 400
        assert response.get_json()["message"] == (
            "Minimum reps cannot exceed maximum reps. "
            "Invalid plan value on: A / Bench Press. "
            "Fix these in the Workout Plan editor."
        )

    def test_export_to_workout_log_empty_plan(self, client, clean_database):
        """Test exporting empty workout plan."""
        response = client.post('/export_to_workout_log')
        
        assert response.status_code in [400, 404, 500]  # Accept various error codes
        try:
            data = json.loads(response.data)
            assert data['status'] == 'error'
        except:
            # If JSON parsing fails, that's also acceptable for error responses
            pass
    
    def test_export_large_dataset_all(self, client, large_workout_log):
        """Test streaming export with all data."""
        response = client.post('/export_large_dataset',
                               json={'type': 'all'},
                               content_type='application/json')
        
        assert response.status_code == 200
        assert response.headers['Content-Type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        
        # Verify it's a valid Excel file
        wb = load_workbook(BytesIO(response.data))
        assert wb is not None
    
    def test_export_large_dataset_workout_log_only(self, client, large_workout_log):
        """Test streaming export with workout log only."""
        response = client.post('/export_large_dataset',
                               json={'type': 'workout_log'},
                               content_type='application/json')
        
        assert response.status_code == 200
        wb = load_workbook(BytesIO(response.data))
        assert 'Workout Log' in wb.sheetnames
    
    def test_export_large_dataset_session_summary_only(self, client, large_workout_log):
        """Test streaming export with session summary only."""
        response = client.post('/export_large_dataset',
                               json={'type': 'session_summary'},
                               content_type='application/json')
        
        assert response.status_code == 200
        wb = load_workbook(BytesIO(response.data))
        assert 'Session Summary' in wb.sheetnames


def _reporting_workbook(client, export_type):
    if export_type == "standard":
        response = client.get("/export_to_excel")
    elif export_type in ("simple", "advanced"):
        response = client.get(f"/export_to_excel?view_mode={export_type}")
    else:
        response = client.post("/export_large_dataset", json={"type": export_type})
    assert response.status_code == 200
    return load_workbook(BytesIO(response.data))


@pytest.fixture
def log_export_timestamp(clean_db, exercise_factory, workout_plan_factory, workout_log_factory):
    def insert(exercise_name, timestamp, *, scored=True):
        name = exercise_factory(exercise_name, primary_muscle_group="Chest")
        plan_id = workout_plan_factory(name, routine="Export date routine")
        log_id = workout_log_factory(
            plan_id, routine="Export date routine", exercise=name,
            scored_weight=50 if scored else None, scored_max_reps=8 if scored else None,
        )
        clean_db.execute_query("UPDATE workout_log SET created_at = ? WHERE id = ?", (timestamp, log_id))

    return insert


@pytest.mark.parametrize("export_type", ["standard", "all", "session_summary"])
@pytest.mark.parametrize("offset, west_day, east_day", [
    (2, "2026-12-01", "2026-11-30"),
    (-5, "2026-11-30", "2026-11-29"),
])
def test_excel_session_dates_keep_each_path_contract(
    client, log_export_timestamp, monkeypatch, export_type, offset, west_day, east_day,
):
    convert = Mock(wraps=partial(reporting_day, tz=timezone(timedelta(hours=offset))))
    monkeypatch.setattr("utils.export_service.reporting_day", convert)
    log_export_timestamp("West boundary", "2026-12-01 04:45:00")
    log_export_timestamp("East boundary", "2026-11-29T22:42:23,5Z")
    log_export_timestamp("Planned only", "2026-11-29 23:00:00", scored=False)
    log_export_timestamp("Before east midnight", "2026-11-29 21:59:59")
    log_export_timestamp("Missing timestamp", None)

    workbook = _reporting_workbook(client, export_type)
    summary = workbook["Session Summary"]
    base = ("session_date", "routine", "exercise", "primary_muscle_group", "secondary_muscle_group")
    planned = ("planned_sets", "planned_min_reps", "planned_max_reps", "planned_weight (kg)")
    scored = ("scored_weight (kg)", "scored_max_reps")
    dates = [(west_day, "West boundary"), (east_day, "East boundary")]
    if export_type == "standard":
        headers = (
            *base, "tertiary_muscle_group", "advanced_isolated_muscles", *planned,
            "planned_rir", "planned_rpe", *scored, "scored_rir", "scored_rpe",
        )
        dates.append((east_day, "Planned only"))
    else:
        headers = (*base, *planned, *scored)
    dates.extend([("2026-11-29", "Before east midnight"), (None, "Missing timestamp")])

    header, *rows = summary.values
    assert header == headers
    assert [(row[0], row[2]) for row in rows] == dates
    assert summary["A1"].comment.text == (
        "Session dates use the exporting computer’s local calendar at export time."
    )
    assert convert.call_count == len(dates)

    if export_type == "session_summary":
        assert workbook.sheetnames == ["Session Summary"]
    else:
        log = workbook["Workout Log"]
        log_headers = [cell.value for cell in log[1]]
        timestamp_column = log_headers.index("created_at")
        exercise_column = log_headers.index("exercise")
        raw = {row[exercise_column].value: row[timestamp_column] for row in log.iter_rows(min_row=2)}
        assert raw["West boundary"].value == pytest.approx(to_excel(datetime(2026, 12, 1, 4, 45)))
        assert raw["West boundary"].data_type == "n"
        assert raw["East boundary"].value == "2026-11-29T22:42:23,5Z"
        assert raw["Missing timestamp"].value is None
        assert log[1][timestamp_column].comment is None


@pytest.mark.parametrize("export_type", ["standard", "all", "session_summary"])
def test_excel_omits_session_summary_without_log_rows(client, workout_plan_factory, export_type):
    workout_plan_factory()
    workbook = _reporting_workbook(client, export_type)
    assert "Session Summary" not in workbook.sheetnames


tzset = getattr(time, "tzset", None)


@pytest.mark.skipif(tzset is None, reason="needs time.tzset to test the host zone (POSIX only)")
def test_session_summary_and_excel_use_the_same_host_zone(client, log_export_timestamp, monkeypatch):
    assert tzset is not None
    log_export_timestamp("Host zone boundary", "2026-11-29 22:42:23")
    try:
        with monkeypatch.context() as scoped:
            scoped.setenv("TZ", "XST-02")
            tzset()
            response = client.get(
                "/session_summary",
                query_string={"start_date": "2026-11-30", "end_date": "2026-11-30"},
                headers={"Accept": "application/json"},
            )
            assert response.status_code == 200
            chest = next(
                row for row in response.get_json()["data"]["session_summary"]
                if row["muscle_group"] == "Chest"
            )
            assert chest["session_count"] == 1
            for export_type in ("standard", "all", "session_summary"):
                workbook = _reporting_workbook(client, export_type)
                assert workbook["Session Summary"]["A2"].value == "2026-11-30"
    finally:
        tzset()


@pytest.mark.parametrize(("stored", "simple", "scientific"), [
    ("chest", "Chest", "Upper / Lower Pectoralis"),
    ("Chest", "Chest", "Upper / Lower Pectoralis"),
    (" Chest ", "Chest", "Upper / Lower Pectoralis"),
    ("quads", "Quads", "Rectus Femoris / Outer Quadricep"),
    ("glutes", "Glutes", "Gluteus Maximus"),
    ("Glutes", "Glutes", "Gluteus Maximus"),
    ("Erectors", "Lower Back", "Erector Spinae"),
    ("back", "back", "Back"),
    (" Unassigned ", " Unassigned ", "Unassigned"),
    ("Serratus", "Serratus", "Serratus"),
    (" Mystery Role ", " Mystery Role ", " Mystery Role "),
    (" \t ", " \t ", " \t "),
    ("", "", ""),
    (None, None, None),
])
def test_role_text_follows_the_view_and_keeps_unknown_text(stored, simple, scientific):
    assert (transform_muscle_value(stored, "simple"), transform_muscle_value(stored, "advanced")) == (
        simple, scientific,
    )


def test_role_text_matches_every_approved_view():
    rows = json.loads((Path(__file__).parent / "fixtures/exercise_role_views.json").read_text(encoding="utf-8"))
    actual = [
        [role, transform_muscle_value(role, "simple"), transform_muscle_value(role, "advanced")]
        for role, *_ in rows
    ]
    assert actual == [[role, simple, scientific] for role, _, simple, scientific in rows]


def test_role_cells_follow_the_plan_page():
    """The Plan page test in e2e/workout-plan.spec.ts reads the same cases."""
    cases = json.loads(
        (Path(__file__).parents[1] / "e2e/fixtures/exercise-role-cells.json").read_text(encoding="utf-8")
    )
    for view_mode, expected in (("simple", 2), ("advanced", 3)):
        rows = [
            {"primary_muscle_group": case[0], "advanced_isolated_muscles": case[1] or None} for case in cases
        ]
        header = WORKOUT_PLAN_COLUMNS[view_mode]["primary_muscle_group"]
        cells = [row[header] for row in reorder_and_rename_columns(rows, WORKOUT_PLAN_COLUMNS, view_mode)]
        assert cells == [case[expected] for case in cases], view_mode
    # A detail cell that is not text names nothing, like an empty one.
    assert transform_muscle_value("Chest", "advanced", b"upper-pectoralis") == "Upper / Lower Pectoralis"


@pytest.mark.parametrize("view_mode", ["simple", "advanced"])
@pytest.mark.parametrize(("stored", "expected"), [
    ("Upper Pectoralis; lats, middle-traps; Mystery Muscle",
     "Upper Pectoralis; Latissimus Dorsi, Middle Trapezius; Mystery Muscle"),
    ("Traps (mid-back)", "Middle Trapezius"),
    ("Rear Delts", "Posterior Deltoid"),
    ("Tfl", "TFL"),
    ("  tfl ;;mystery-token,  lowerback  ;", "  TFL ;;mystery-token,  Lower Back  ;"),
    (" \t ", " \t "),
    ("", ""),
    (None, None),
])
def test_detail_list_uses_readable_names_and_keeps_its_layout(stored, expected, view_mode):
    header = WORKOUT_PLAN_COLUMNS[view_mode]["advanced_isolated_muscles"]
    row = {"advanced_isolated_muscles": stored}
    assert reorder_and_rename_columns([row], WORKOUT_PLAN_COLUMNS, view_mode) == [{header: expected}]


@pytest.fixture
def mixed_spelling_export(clean_db, exercise_factory, workout_plan_factory, workout_log_factory):
    for name, roles, details in (
        ("Mixed press", ("chest", " Gluteus Maximus ", "Erectors"),
         "Upper Pectoralis; lats, middle-traps; Mystery Muscle"),
        ("Mystery press", ("Mystery Role", None, "back"), None),
        ("Detail curl", ("Biceps", "glutes", "Triceps"), "Short Head Biceps, long-head-bicep; Gluteus Medius; Chest"),
    ):
        exercise_factory(name, primary_muscle_group=roles[0], secondary_muscle_group=roles[1],
                         tertiary_muscle_group=roles[2])
        clean_db.execute_query(
            "UPDATE exercises SET advanced_isolated_muscles = ? WHERE exercise_name = ?", (details, name),
        )
        workout_log_factory(workout_plan_factory(name, sets=2), exercise=name)
    for token in ("upper-pectoralis", "lowerback", "mystery-token"):
        clean_db.execute_query(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)", ("Mixed press", token),
        )


@pytest.mark.parametrize(("view_mode", "mixed_roles", "detail_roles", "ungrouped"), [
    ("simple", ("Chest", "Glutes", "Lower Back"), ("Biceps", "Glutes", "Triceps"), "back"),
    # Scientific names a role by its own details when the exercise lists any.
    ("advanced", ("Upper Pectoralis", "Gluteus Maximus", "Erector Spinae"),
     ("Short Head Bicep, Long Head Bicep", "Gluteus Maximus", "Lateral / Long / Medial Head Triceps"), "Back"),
])
def test_workbook_muscle_cells_follow_the_view(
    client, mixed_spelling_export, view_mode, mixed_roles, detail_roles, ungrouped
):
    workbook = _reporting_workbook(client, view_mode)
    sheets = {name: list(workbook[name].values) for name in ("Workout Plan", "Session Summary", "Isolated Muscles")}
    assert list(sheets["Workout Plan"][0]) == TestExecutionFieldExport.EXISTING_HEADERS[view_mode] + [
        "Time Cap (sec)", "EMOM Interval (sec)", "EMOM Rounds",
    ]
    assert sheets["Session Summary"][0] == (
        "session_date", "routine", "exercise", "primary_muscle_group", "secondary_muscle_group",
        "tertiary_muscle_group", "advanced_isolated_muscles", "planned_sets", "planned_min_reps",
        "planned_max_reps", "planned_weight (kg)", "planned_rir", "planned_rpe", "scored_weight (kg)",
        "scored_max_reps", "scored_rir", "scored_rpe",
    )
    assert sheets["Isolated Muscles"][0] == (
        "isolated_muscle", "exercise_count", "total_sets", "total_reps", "total_volume (kg·reps)",
    )

    cells = {
        "Mixed press": (*mixed_roles, "Upper Pectoralis; Latissimus Dorsi, Middle Trapezius; Mystery Muscle"),
        "Mystery press": ("Mystery Role", None, ungrouped, None),
        "Detail curl": (*detail_roles, "Short Head Bicep, Long Head Bicep; Gluteus Medius; Chest"),
    }
    assert {
        "plan": {row[1]: row[2:6] for row in sheets["Workout Plan"][1:]},
        "session": {row[2]: row[3:7] for row in sheets["Session Summary"][1:]},
        "stats": sheets["Isolated Muscles"][1:],
    } == {
        "plan": cells,
        "session": cells,
        "stats": [(name, 1, 2, 14, 700) for name in ("Lower Back", "mystery-token", "Upper Pectoralis")],
    }


@pytest.mark.parametrize("export_type", ["all", "session_summary"])
def test_streamed_session_roles_use_preferred_names(client, mixed_spelling_export, export_type):
    headers, *rows = _reporting_workbook(client, export_type)["Session Summary"].values
    assert headers == (
        "session_date", "routine", "exercise", "primary_muscle_group", "secondary_muscle_group",
        "planned_sets", "planned_min_reps", "planned_max_reps", "planned_weight (kg)",
        "scored_weight (kg)", "scored_max_reps",
    )
    assert {row[2]: row[3:5] for row in rows} == {
        "Mixed press": ("Chest", "Gluteus Maximus"), "Mystery press": ("Mystery Role", None),
        "Detail curl": ("Biceps", "Gluteus Maximus"),
    }


@pytest.mark.parametrize("export_type", ["simple", "advanced", "all"])
def test_exports_have_no_equipment_column_or_internal_keys(client, mixed_spelling_export, export_type):
    for sheet in _reporting_workbook(client, export_type):
        headers, *rows = sheet.values
        assert rows and not any("equipment" in str(header).casefold() for header in headers)
        assert not [cell for row in rows for cell in row if re.search("muscle/|isolated/", str(cell))]


@pytest.mark.parametrize("column", ["advanced_isolated_muscles", "primary_muscle_group", "utility"])
@pytest.mark.parametrize("view_mode", ["simple", "advanced"])
def test_workbook_export_refuses_a_non_text_catalog_cell(
    client, clean_db, exercise_factory, workout_plan_factory, column, view_mode
):
    """A known limit, not a feature. Naming passes bytes through; the workbook writer cannot write them."""
    exercise_factory("Blob press", primary_muscle_group="Chest")
    clean_db.execute_query(
        f"UPDATE exercises SET {column} = ? WHERE exercise_name = ?", (b"upper-pectoralis", "Blob press"),
    )
    workout_plan_factory("Blob press", sets=2)
    response = client.get(f"/export_to_excel?view_mode={view_mode}")
    assert response.status_code == 500
    assert response.get_json()["error"]["code"] == "EXPORT_FAILED"
    # The Plan page cannot read such a row either, so the app has no supported way to reach this state.
    assert client.get("/get_workout_plan").status_code == 500


def test_utility_cells_use_one_name_and_keep_unknown_values(client):
    """The Plan page test in e2e/workout-plan.spec.ts and the Vitest view-mode test read the same cases."""
    cases = json.loads(
        (Path(__file__).parents[1] / "e2e/fixtures/exercise-utility-cells.json").read_text(encoding="utf-8")
    )
    stored = [*(case[0] for case in cases), " \t ", "", None]
    for view_mode in ("simple", "advanced"):
        rows = reorder_and_rename_columns([{"utility": value} for value in stored], WORKOUT_PLAN_COLUMNS, view_mode)
        assert [row["Utility"] for row in rows] == [*(case[1] for case in cases), " \t ", "", None], view_mode
    page = client.get("/workout_plan").get_data(as_text=True)
    [block] = re.findall(r'<script type="application/json" id="exercise-labels">(.*?)</script>', page, re.S)
    assert json.loads(block)["utilityAliases"] == {"basic": "Basic", "auxiliary": "Auxiliary"}


@pytest.mark.parametrize("view_mode", ["simple", "advanced"])
def test_workbook_utility_cells_use_one_name(client, clean_db, mixed_spelling_export, view_mode):
    for name, utility in (("Mixed press", "basic"), ("Mystery press", "strength"), ("Detail curl", " AUXILIARY ")):
        clean_db.execute_query("UPDATE exercises SET utility = ? WHERE exercise_name = ?", (utility, name))
    headers, *rows = _reporting_workbook(client, view_mode)["Workout Plan"].values
    column = headers.index("Utility")
    assert {row[1]: row[column] for row in rows} == {
        "Mixed press": "Basic", "Mystery press": "strength", "Detail curl": "Auxiliary",
    }


def test_exports_leave_the_catalog_tables_untouched(client, clean_db, mixed_spelling_export):
    def catalog():
        return [
            clean_db.fetch_all(f"SELECT * FROM {table} ORDER BY rowid")
            for table in ("exercises", "exercise_isolated_muscles")
        ]

    before = catalog()
    assert "chest" in {row["primary_muscle_group"] for row in before[0]}
    for export_type in ("simple", "advanced", "all"):
        _reporting_workbook(client, export_type)
    assert catalog() == before


def test_weekly_sheet_does_not_depend_on_the_view(client, mixed_spelling_export):
    simple, advanced = (
        list(_reporting_workbook(client, view)["Weekly Summary"].values) for view in ("simple", "advanced")
    )
    assert simple == advanced
    # Totals keep the calculation's own names, such as Lower Back for Erectors.
    assert {str(row[0]) for row in simple[1:]} == {
        "Chest", "Gluteus Maximus", "Lower Back", "Mystery Role", "Back", "Biceps", "Triceps",
    }


class TestExportMemorySafety:
    """Test that exports handle large datasets without memory issues."""
    
    def test_export_with_many_rows(self, client, database_with_rows):
        """Test export with large number of rows (memory safety)."""
        # This test would populate database with many rows
        # and verify export completes without memory errors
        response = client.get('/export_to_excel')
        
        assert response.status_code == 200
        # If we get here without timeout/memory error, test passes
        assert len(response.data) > 0
    
    def test_streaming_export_memory_usage(self, client, large_workout_log):
        """Bound the chunked export's peak allocation on the 1000-row fixture."""
        import tracemalloc
        
        tracemalloc.start()
        initial_memory = tracemalloc.get_traced_memory()[0]
        
        response = client.post('/export_large_dataset',
                               json={'type': 'all'},
                               content_type='application/json')
        
        peak_memory = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        
        # Memory usage should be reasonable (less than 100MB increase)
        memory_increase = (peak_memory - initial_memory) / (1024 * 1024)  # MB
        assert response.status_code == 200
        assert memory_increase < 100  # Less than 100MB increase
    
    def test_export_respects_max_rows_limit(self, client, database_with_many_rows):
        """Test that exports respect MAX_EXPORT_ROWS limit."""
        # database_with_many_rows fixture returns the test limit used
        test_max_rows = database_with_many_rows
        
        response = client.get('/export_to_excel')
        
        assert response.status_code == 200
        wb = load_workbook(BytesIO(response.data))
        
        # Check that no sheet exceeds the test MAX_EXPORT_ROWS
        for sheet_name in wb.sheetnames:
            sheet = wb[sheet_name]
            row_count = sheet.max_row
            assert row_count <= test_max_rows + 1  # +1 for header


class TestExportErrorHandling:
    """Test error handling in export operations."""
    
    def test_export_handles_database_error(self, client, broken_database):
        """Test that export handles database errors gracefully."""
        response = client.get('/export_to_excel')
        
        # Should return an error status
        assert response.status_code in [500, 404]
        # Try to parse as JSON, but it might be HTML error page
        try:
            data = json.loads(response.data)
            assert data['status'] == 'error'
        except:
            # HTML error page is also acceptable
            pass
    
    def test_export_handles_missing_data(self, client, clean_database):
        """Test export with no data returns valid empty Excel."""
        response = client.get('/export_to_excel')
        
        # Should either succeed with empty sheets or return appropriate error
        assert response.status_code in [200, 400]
    
    def test_export_summary_handles_bad_json(self, client):
        """Test export summary with invalid JSON."""
        response = client.post('/export_summary',
                               data='invalid json',
                               content_type='application/json')
        
        # Should return error status
        assert response.status_code in [400, 500]
        # Response might be JSON error or HTML page
        # Both are acceptable for this test

    def test_export_summary_returns_empty_workbook(self, client):
        """Ensure summary export returns a valid workbook even with no data."""
        response = client.post('/export_summary', json={'method': 'Total'})
        assert response.status_code == 200
        assert response.mimetype == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        assert int(response.headers.get('Content-Length', '0')) > 0


class TestExcelExportReadOnlyContract:
    """Regression coverage for OD3's read-only Excel export contract."""

    def test_export_to_excel_preserves_exercise_order(self, client, clean_database):
        """Excel export must preserve duplicate and NULL ordering values exactly."""
        from utils.database import DatabaseHandler

        with DatabaseHandler() as db:
            db.execute_query("INSERT OR IGNORE INTO exercises (exercise_name, primary_muscle_group) VALUES ('Bench Press', 'Chest')")
            db.execute_query("INSERT OR IGNORE INTO exercises (exercise_name, primary_muscle_group) VALUES ('Squat', 'Legs')")
            db.execute_query("INSERT OR IGNORE INTO exercises (exercise_name, primary_muscle_group) VALUES ('Deadlift', 'Back')")
            db.execute_query("INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, weight, exercise_order) VALUES ('A', 'Bench Press', 3, 8, 12, 100, 1)")
            db.execute_query("INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, weight, exercise_order) VALUES ('A', 'Squat', 3, 8, 12, 100, 1)")
            db.execute_query("INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, weight, exercise_order) VALUES ('B', 'Deadlift', 3, 8, 12, 100, NULL)")
            before_rows = db.fetch_all(
                "SELECT id, exercise_order FROM user_selection ORDER BY id"
            )
            before_snapshot = [(row["id"], row["exercise_order"]) for row in before_rows]

        response = client.get('/export_to_excel')
        assert response.status_code == 200

        with DatabaseHandler() as db:
            after_rows = db.fetch_all(
                "SELECT id, exercise_order FROM user_selection ORDER BY id"
            )
            after_snapshot = [(row["id"], row["exercise_order"]) for row in after_rows]

        assert after_snapshot == before_snapshot


# Fixtures for tests

@pytest.fixture
def sample_workout_plan(client):
    """Create a sample workout plan for testing."""
    from utils.database import DatabaseHandler
    
    with DatabaseHandler() as db:
        db.execute_query(
            """
            INSERT OR IGNORE INTO exercises (
                exercise_name,
                primary_muscle_group,
                secondary_muscle_group,
                tertiary_muscle_group,
                force,
                equipment,
                mechanic,
                utility,
                difficulty
            )
            VALUES ('Bench Press', 'Chest', 'Triceps', 'Shoulders', 'Push', 'Barbell', 'Compound', 'Basic', 'Intermediate')
            """
        )
        db.execute_query("""
            INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, weight)
            VALUES ('A', 'Bench Press', 3, 8, 12, 100)
        """)
    
    yield
    
    # Cleanup
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM user_selection")
        db.execute_query("DELETE FROM exercises WHERE exercise_name = 'Bench Press'")


@pytest.fixture
def sample_workout_log(client):
    """Create sample workout log entries."""
    from utils.database import DatabaseHandler
    
    with DatabaseHandler() as db:
        db.executemany("""
            INSERT INTO workout_log (routine, exercise, planned_sets, scored_weight, scored_max_reps)
            VALUES (?, ?, ?, ?, ?)
        """, [('A', 'Bench Press', 3, 100, 10)] * 10)
    
    yield
    
    # Cleanup
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM workout_log")


@pytest.fixture
def large_workout_log(client):
    """Create a large workout log for streaming tests."""
    from utils.database import DatabaseHandler
    
    with DatabaseHandler() as db:
        # Insert 1000 records for testing, in one transaction rather than 1000.
        db.executemany("""
            INSERT INTO workout_log (routine, exercise, planned_sets, scored_weight, scored_max_reps)
            VALUES ('A', 'Bench Press', 3, ?, 10)
        """, [(100 + i % 50,) for i in range(1000)])
    
    yield
    
    # Cleanup
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM workout_log")


@pytest.fixture
def database_with_rows(client):
    """Create database with many rows for memory testing."""
    from utils.database import DatabaseHandler
    
    with DatabaseHandler() as db:
        # Insert 5000 records, in one transaction rather than 5000. The
        # 'Exercise ' || ? concatenation stays in SQL so the stored names are
        # byte-identical to what the per-row loop produced.
        db.executemany("""
            INSERT INTO workout_log (routine, exercise, planned_sets, scored_weight, scored_max_reps)
            VALUES ('A', 'Exercise ' || ?, 3, ?, 10)
        """, [(i, 100 + i % 100) for i in range(5000)])
    
    yield
    
    # Cleanup
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM workout_log")


@pytest.fixture
def database_with_many_rows(client, monkeypatch):
    """Create database with rows exceeding MAX_EXPORT_ROWS."""
    from utils.database import DatabaseHandler
    import utils.export_utils
    
    # Use a small limit for testing (100 rows)
    TEST_MAX_ROWS = 100
    monkeypatch.setattr(utils.export_utils, 'MAX_EXPORT_ROWS', TEST_MAX_ROWS)
    
    # Create more rows than the test limit using batch insert
    rows_to_create = TEST_MAX_ROWS + 50  # 150 rows total
    
    with DatabaseHandler() as db:
        # Use batch insert for speed
        values = ",".join(["('A', 'Exercise', 3, 100, 10)"] * rows_to_create)
        db.execute_query(f"""
            INSERT INTO workout_log (routine, exercise, planned_sets, scored_weight, scored_max_reps)
            VALUES {values}
        """)
    
    yield TEST_MAX_ROWS
    
    # Cleanup
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM workout_log")


@pytest.fixture
def clean_database(client):
    """Ensure database is clean for testing."""
    from utils.database import DatabaseHandler
    
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM user_selection")
        db.execute_query("DELETE FROM workout_log")
    
    yield


@pytest.fixture
def broken_database(client, monkeypatch):
    """Simulate a broken database connection."""
    from utils.database import DatabaseHandler
    
    original_fetch_all = DatabaseHandler.fetch_all
    
    def broken_fetch_all(self, *args, **kwargs):
        raise Exception("Database connection failed")
    
    monkeypatch.setattr(DatabaseHandler, 'fetch_all', broken_fetch_all)
    
    yield
    
    # Restore
    monkeypatch.setattr(DatabaseHandler, 'fetch_all', original_fetch_all)


class TestExportDiagnosticsNameTheOffendingRow:
    """A pre-#384 poisoned rep range must be locatable from the error alone.

    The direct UPDATE builds a persisted state a restore could have written; it
    is not a modelled user action.
    """

    ROUTINE = "GYM - Full Body - Workout A"
    EXERCISE = "Export Diagnostic Press"

    @pytest.fixture
    def poisoned_plan(self, poisoned_plan_row):
        return poisoned_plan_row(self.EXERCISE, self.ROUTINE, columns={"min_rep_range": "abc"})

    def test_excel_export_500_names_routine_and_exercise(self, client, poisoned_plan):
        response = client.get('/export_to_excel')

        assert response.status_code == 500
        payload = json.loads(response.data)
        assert payload['error']['code'] == 'EXPORT_FAILED'
        assert self.ROUTINE in payload['message']
        assert self.EXERCISE in payload['message']

    def test_plan_to_log_stays_400_and_names_the_row(self, client, poisoned_plan):
        """The bounds rejection is a 400, not a 500 — the status must not move."""
        response = client.post('/export_to_workout_log')

        assert response.status_code == 400
        payload = json.loads(response.data)
        assert payload['error']['code'] == 'VALIDATION_ERROR'
        assert payload['message'].startswith("Minimum reps must be a finite number.")
        assert self.ROUTINE in payload['message']
        assert self.EXERCISE in payload['message']

    def test_empty_plan_no_data_message_is_untouched(self, client, clean_db):
        """An empty plan is conformant, not poisoned.

        NO_DATA must keep its exact message: enriching it would mean running a
        scan on a database that has nothing wrong with it.
        """
        response = client.post('/export_to_workout_log')

        assert response.status_code == 400
        payload = json.loads(response.data)
        assert payload['error']['code'] == 'NO_DATA'
        assert payload['message'] == "No exercises to export"

    def test_clean_plan_export_is_unaffected(self, client, sample_workout_plan):
        response = client.post('/export_to_workout_log')

        assert response.status_code == 200
        assert "Fix these in the Workout Plan editor." not in response.data.decode()

    def test_invalid_duplicate_prevents_import_of_earlier_valid_row(
        self, client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory,
    ):
        valid = exercise_factory("Earlier Valid Import Press")
        duplicate = exercise_factory("Later Duplicate Import Press")
        valid_plan_id = workout_plan_factory(exercise_name=valid, routine="Import A")
        duplicate_plan_id = workout_plan_factory(exercise_name=duplicate, routine="Import B")
        workout_log_factory(plan_id=duplicate_plan_id, exercise=duplicate, routine="Import B")
        clean_db.execute_query("UPDATE user_selection SET sets = ? WHERE id = ?", (-2, duplicate_plan_id))
        before = TestPlanToLogImport._snapshot()

        response = client.post("/export_to_workout_log")

        assert response.status_code == 400, response.get_json()
        error = response.get_json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert error["message"].startswith("Sets must be at least 1.")
        assert "Import B" in error["message"]
        assert duplicate in error["message"]
        assert TestPlanToLogImport._snapshot() == before

        clean_db.execute_query("UPDATE user_selection SET sets = ? WHERE id = ?", (2, duplicate_plan_id))
        response = client.post("/export_to_workout_log")
        assert response.status_code == 200, response.get_json()
        assert clean_db.fetch_all("SELECT workout_plan_id FROM workout_log ORDER BY id") == [
            {"workout_plan_id": duplicate_plan_id}, {"workout_plan_id": valid_plan_id},
        ]


def test_rejected_plan_count_does_not_change_summary_or_excel_totals(
    client, clean_db, exercise_factory, workout_plan_factory,
):
    exercise = exercise_factory(
        "Counts Summary Press", primary_muscle_group="Chest",
        secondary_muscle_group=None, tertiary_muscle_group=None,
    )
    plan_id = workout_plan_factory(
        exercise_name=exercise, sets=2, min_rep_range=8, max_rep_range=8, weight=50,
    )
    response = client.post("/update_exercise", json={"id": plan_id, "updates": {"sets": -2}})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"

    summary = client.get("/weekly_summary", headers={"Accept": "application/json"})
    assert summary.status_code == 200
    chest = next(row for row in summary.get_json()["data"]["weekly_summary"] if row["muscle_group"] == "Chest")
    assert (chest["raw_sets"], chest["raw_total_reps"], chest["raw_total_volume"]) == (2, 16, 800)

    export = client.get("/export_to_excel")
    assert export.status_code == 200
    workbook = load_workbook(BytesIO(export.data), read_only=True, data_only=True)
    try:
        rows = workbook["Weekly Summary"].values
        headings = next(rows)
        chest = next(row for row in rows if row[headings.index("muscle_group")] == "Chest")
        assert tuple(chest[headings.index(metric)] for metric in (
            "raw_weekly_sets", "raw_total_reps", "raw_total_volume (kg·reps)",
        )) == (2, 16, 800)
    finally:
        workbook.close()


@pytest.mark.parametrize("routine", ["=1+1", "{=1+1}"])
@pytest.mark.parametrize("system,unit", [("metric", "kg"), ("imperial", "lb")])
def test_measurement_workbooks_have_numeric_units_and_unrounded_volume(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, system, unit, routine,
):
    name = exercise_factory("Bench Press", secondary_muscle_group=None, tertiary_muscle_group=None)
    plan = workout_plan_factory(name, routine=routine, sets=1, min_rep_range=10, max_rep_range=10,
                                rir=1, rpe=9, weight=45.359237)
    workout_log_factory(plan, exercise=name, routine=routine, planned_weight=45.359237, scored_weight=45.994266318)
    clean_db.execute_query("INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
                           (name, "upper-pectoralis"))
    for kind, current, target in [("weight", -45.359237, 45.994266318), ("reps", 8, 10)]:
        result = client.post("/save_progression_goal", json={
            "exercise": name, "goal_type": kind, "current_value": current, "target_value": target,
            "goal_date": "2027-01-15",
        }, headers={"X-Requested-With": "XMLHttpRequest"})
        assert result.status_code == 200
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": system}).status_code == 200
    expected = 100 if unit == "lb" else 45.359237
    scored = 101.4 if unit == "lb" else 45.994266318
    week = {"Weekly Summary", "Categories"}
    log = {"Workout Log"}
    stream = week | log | {"Session Summary"}
    full = stream | {"Workout Plan", "Isolated Muscles", "Progression Goals"}
    for response, names in [
        (client.get("/export_to_excel"), full),
        (client.post("/export_summary", json={"method": "Total"}), week),
        (client.post("/export_large_dataset", json={"type": "all"}), stream),
        (client.get("/export_workout_log"), log),
    ]:
        assert response.status_code == 200
        assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert "attachment" in response.headers["Content-Disposition"] and ".xlsx" in response.headers["Content-Disposition"]
        workbook = load_workbook(BytesIO(response.data), read_only=True, data_only=False)
        try:
            assert set(workbook.sheetnames) == names
            for sheet in workbook:
                headers, *rows = sheet.values
                assert rows
                record = dict(zip(headers, rows[0]))
                if sheet.title in ("Workout Log", "Session Summary", "Workout Plan"):
                    # The routine must remain literal text, never an Excel formula.
                    column = "Routine" if sheet.title == "Workout Plan" else "routine"
                    assert sheet.cell(2, headers.index(column) + 1).data_type == "s"
                    text = record[column]
                    assert isinstance(text, str) and text.endswith(routine)
                if sheet.title == "Workout Plan":
                    assert record[f"Weight ({unit})"] == pytest.approx(expected, abs=1e-10)
                elif sheet.title in ("Workout Log", "Session Summary"):
                    assert record[f"planned_weight ({unit})"] == pytest.approx(expected, abs=1e-10)
                    assert record[f"scored_weight ({unit})"] == pytest.approx(scored, abs=1e-10)
                elif sheet.title in ("Weekly Summary", "Isolated Muscles"):
                    if sheet.title == "Weekly Summary":
                        record = next(dict(zip(headers, row)) for row in rows if row[headers.index("muscle_group")] == "Chest")
                        assert record["raw_total_reps"] == 10
                        assert record[f"raw_total_volume ({unit}·reps)"] == (1000 if unit == "lb" else 453.59)
                    value = record[f"total_volume ({unit}·reps)"]
                    assert isinstance(value, (int, float))
                    if unit == "lb":
                        assert value == pytest.approx(1000, abs=1e-10)
                    else:
                        assert round(value, 2) == 453.59
                elif sheet.title == "Progression Goals":
                    goals = {row[headers.index("goal_type")]: dict(zip(headers, row)) for row in rows}
                    assert goals["weight"]["current_value"] == pytest.approx(-expected, abs=1e-10)
                    assert goals["weight"]["target_value"] == pytest.approx(scored, abs=1e-10)
                    assert goals["reps"]["target_value"] == 10
                    unit_key = next(key for key in headers if isinstance(key, str) and "unit" in key.lower())
                    assert goals["weight"][unit_key] == unit
                    assert goals["reps"][unit_key] not in {"kg", "lb"}
        finally:
            workbook.close()


@pytest.mark.parametrize("system,unit", [("metric", "kg"), ("imperial", "lb")])
def test_measurement_workbooks_distinguish_blank_loads_from_numeric_zero(
    client, clean_db, workout_plan_factory, workout_log_factory, system, unit,
):
    plan = workout_plan_factory()
    for routine, weight in [("Cleared", ""), ("Unloaded", 0)]:
        log_id = workout_log_factory(plan, routine=routine, planned_weight=weight)
        response = client.post("/update_workout_log", json={"id": log_id, "updates": {"scored_weight": weight}})
        assert response.status_code == 200
    for kind, current, target in [("weight", "", 0), ("reduce_weight", 0, " ")]:
        clean_db.execute_query("""
            INSERT INTO progression_goals (exercise, goal_type, current_value, target_value, goal_date, created_at)
            VALUES ('Machine Assisted Pull Up', ?, ?, ?, '2027-01-15', CURRENT_TIMESTAMP)
        """, (kind, current, target))
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": system}).status_code == 200

    for response in (client.get("/export_to_excel"), client.post("/export_large_dataset", json={"type": "all"}),
                     client.get("/export_workout_log")):
        assert response.status_code == 200, response.request.path
        workbook = load_workbook(BytesIO(response.data), read_only=True, data_only=False)
        try:
            sheets = ["Workout Log"]
            if response.request.path != "/export_workout_log":
                sheets.append("Session Summary")
            for sheet in sheets:
                headers, *rows = workbook[sheet].iter_rows()
                names = [cell.value for cell in headers]
                records = {row[names.index("routine")].value: dict(zip(names, row)) for row in rows}
                for field in ("planned_weight", "scored_weight"):
                    key = f"{field} ({unit})"
                    assert records["Cleared"][key].value is None
                    assert records["Unloaded"][key].data_type == "n"
                    assert records["Unloaded"][key].value == 0
            if response.request.path == "/export_to_excel":
                headers, *rows = workbook["Progression Goals"].iter_rows()
                names = [cell.value for cell in headers]
                goals = {row[names.index("goal_type")].value: dict(zip(names, row)) for row in rows}
                for kind, blank, zero in [("weight", "current_value", "target_value"),
                                          ("reduce_weight", "target_value", "current_value")]:
                    assert goals[kind]["unit"].value == unit
                    assert goals[kind][blank].value is None
                    assert goals[kind][zero].data_type == "n"
                    assert goals[kind][zero].value == 0
        finally:
            workbook.close()


@pytest.mark.parametrize("system", ["metric", "imperial"])
def test_measurement_choice_does_not_change_empty_exports(client, clean_db, system):
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": system}).status_code == 200
    for response in (client.get("/export_to_excel"), client.post("/export_summary", json={}),
                     client.post("/export_large_dataset", json={"type": "all"})):
        assert response.status_code == 200
        workbook = load_workbook(BytesIO(response.data), read_only=True)
        try:
            if response.request.path == "/export_large_dataset":
                assert "Workout Log" not in workbook.sheetnames and "Session Summary" not in workbook.sheetnames
            else:
                assert workbook.sheetnames == ["No Data"]
        finally:
            workbook.close()
    missing = client.get("/export_workout_log")
    assert missing.status_code == 404
    assert missing.get_json()["error"]["code"] == "NOT_FOUND"


class TestExcelWorkbookStepFailures:
    """A failure after the sheets are collected returns EXPORT_FAILED."""

    @pytest.mark.parametrize("failure", ["raises", "empty_body"])
    def test_workbook_step_failure_returns_the_error_envelope(self, client, monkeypatch, failure):
        def failing_workbook(sheets_data, filename):
            if failure == "raises":
                raise RuntimeError("workbook step failed")
            return Mock(data=b"")

        monkeypatch.setattr("routes.exports.create_excel_workbook", failing_workbook)

        response = client.get("/export_to_excel")

        assert response.status_code == 500
        payload = response.get_json()
        assert payload["error"]["code"] == "EXPORT_FAILED"
        assert payload["error"]["message"] == "Failed to export data to Excel. Please try again."
        assert "Content-Disposition" not in response.headers


class TestExportFilenameSpecialCharacters:
    """Special characters in the two JSON fields that reach a download filename.

    No UI path reaches either route. The safety assertions are the contract;
    the exact name records today's output only, including the doubled
    underscore left by dropped non-ASCII letters and the route prefix lost to a
    path separator. A deliberate sanitiser change updates the expected names.
    """

    @pytest.mark.parametrize(
        "path, field, prefix",
        [
            ("/export_summary", "method", "workout_summary_"),
            ("/export_large_dataset", "type", "workout_export_"),
        ],
        ids=["export_summary", "export_large_dataset"],
    )
    @pytest.mark.parametrize(
        "value, name, keeps_prefix",
        [
            ('Total<script>"; x=1', "Total_script_x_1", True),
            ("Caf\u00e9 \u00fc", "Caf_", True),
            ("../../etc/passwd", "passwd", False),
            ("x\r\nSet-Cookie: a=b", "x_Set-Cookie_a_b", True),
        ],
        ids=["special", "non_ascii", "path", "crlf"],
    )
    def test_field_value_cannot_break_out_of_the_filename(
        self, client, path, field, prefix, value, name, keeps_prefix
    ):
        response = client.post(path, json={field: value})

        assert response.status_code == 200
        header = response.headers["Content-Disposition"]
        quoted = re.fullmatch(r'attachment; filename="([^"]*)"', header)
        assert quoted, header
        filename = quoted.group(1)
        assert filename.isascii()
        assert filename.endswith(".xlsx")
        assert not set(filename) & set(';<>/\\\r\n'), filename

        expected = (prefix if keeps_prefix else "") + name
        assert re.fullmatch(re.escape(expected) + r"_\d{8}_\d{6}\.xlsx", filename), filename


def test_assisted_goals_preserve_option_and_export_the_assistance_direction(client, clean_db):
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": "imperial"}).status_code == 200
    for target, option in [(98, "Increase Weight"), (108, "Reduce Weight")]:
        result = client.post("/save_progression_goal", json={
            "exercise": "Machine Assisted Pull Up", "goal_type": "weight", "progression_option": option,
            "current_value": 103 * 0.45359237, "target_value": target * 0.45359237, "goal_date": "2027-01-15",
        }, headers={"X-Requested-With": "XMLHttpRequest"})
        assert result.status_code == 200
    workbook = load_workbook(BytesIO(client.get("/export_to_excel").data), read_only=True)
    try:
        columns, *rows = workbook["Progression Goals"].values
        records = {row[columns.index("Progression Option")]: dict(zip(columns, row)) for row in rows}
        for title, target in (("Reduce Assistance", 98), ("Increase Assistance", 108)):
            assert records[title]["current_value"] == pytest.approx(103)
            assert records[title]["target_value"] == pytest.approx(target)
            assert records[title]["unit"] == "lb"
    finally:
        workbook.close()
    assert {row["progression_option"] for row in clean_db.fetch_all("SELECT progression_option FROM progression_goals")} == {
        "Increase Weight", "Reduce Weight"
    }


def test_progression_options_distinguish_identical_goals_in_workbook(client, clean_db):
    headers = {"X-Requested-With": "XMLHttpRequest"}
    goal = dict(exercise="Example Bench Press", goal_type="weight", current_value=60,
                target_value=62.5, goal_date="2027-01-15")
    for option in ["Increase Weight (Double Progression)", "Increase Weight", None]:
        fields = {"progression_option": option} if option else {}
        result = client.post("/save_progression_goal", json=goal | fields, headers=headers)
        assert result.status_code == 200
        if option == "Increase Weight":
            goal_id = result.get_json()["data"]["goal_id"]
            assert client.post(f"/complete_progression_goal/{goal_id}", headers=headers).status_code == 200
    assert client.post("/save_progression_goal", json=goal | {"goal_type": "technique"}, headers=headers).status_code == 200

    response = client.get("/export_to_excel")
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.data), read_only=True, data_only=True)
    try:
        rows = iter(workbook["Progression Goals"].values)
        columns = next(rows)
        assert columns[:3] == ("exercise", "goal_type", "Progression Option")
        records = [dict(zip(columns, row)) for row in rows]
        assert {(row["goal_type"], row["Progression Option"], row["completed"]) for row in records} == {
            ("weight", "Increase Weight (Double Progression)", 0),
            ("weight", "Increase Weight", 1),
            ("weight", "Weight · strategy not recorded", 0),
            ("technique", "Technique Improvement", 0),
        }
    finally:
        workbook.close()


@pytest.mark.parametrize("mode", ["simple", "advanced"])
def test_seed_spelling_change_preserves_workbook_cells(
    client, catalog_db_path, test_db_path, workout_plan_factory, workout_log_factory, mode,
):
    from tests.catalog_repairs import replay_labels
    from tests.routine_review_support import copy_catalog_rows

    name = "Smith Bent Knee Good-morning"
    copy_catalog_rows(catalog_db_path, test_db_path, [name])
    workout_log_factory(workout_plan_factory(name), exercise=name)

    def cells():
        book = _reporting_workbook(client, mode)
        return {sheet: list(book[sheet].values) for sheet in book.sheetnames}

    current = cells()
    role = "Lower Back" if mode == "simple" else "Erector Spinae"
    assert current["Workout Plan"][1][4:7] == (role, "Erector Spinae", "Basic")
    with DatabaseHandler(catalog_db_path) as db, db.connection:
        replay_labels(db.connection, reverse=True)
        old = db.fetch_one("SELECT * FROM exercises WHERE exercise_name=?", (name,))
    assert old is not None
    assert old["tertiary_muscle_group"] == "Erectors"
    with DatabaseHandler() as db:
        db.execute_query(
            "UPDATE exercises SET tertiary_muscle_group=:tertiary_muscle_group, "
            "advanced_isolated_muscles=:advanced_isolated_muscles, utility=:utility, equipment=:equipment, "
            "force=:force, mechanic=:mechanic, difficulty=:difficulty WHERE exercise_name=:exercise_name", old,
        )
    assert cells() == current
