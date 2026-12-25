"""Restoring a backup that has lost all its items must change nothing (#1025).

The header says ``item_count > 0`` but ``program_backup_items`` holds no row for
it, so a restore would clear the plan and log and put nothing back.
"""
import logging

import pytest

import utils.program_backup as program_backup
from tests.log_privacy_support import carrying
from utils.database import DatabaseHandler

BACKUP_NAME = "Sentinel Private Backup 7Q"
REFUSAL = (
    f"Backup '{BACKUP_NAME}' was not restored. Your current plan and workout log were "
    "preserved; nothing was changed. The backup has lost its contents and cannot be restored."
)


@pytest.fixture
def plan_and_log(clean_db, exercise_factory, workout_plan_factory, workout_log_factory):
    """Two distinct plan rows, each with a log entry."""
    bench = workout_plan_factory(
        exercise_name=exercise_factory("Bench Press"), routine="Workout A",
        sets=3, min_rep_range=6, max_rep_range=8, rir=2, rpe=8.0, weight=100.0,
    )
    squat = workout_plan_factory(
        exercise_name=exercise_factory("Squat"), routine="Workout B",
        sets=5, min_rep_range=8, max_rep_range=12, rir=1, rpe=9.0, weight=140.5,
    )
    for plan_id, order, style, cap, interval, rounds in (
        (bench, 2, "amrap", 90, None, None),
        (squat, 1, "emom", None, 60, 10),
    ):
        clean_db.execute_query(
            "UPDATE user_selection SET exercise_order = ?, superset_group = 'SS-1', "
            "execution_style = ?, time_cap_seconds = ?, emom_interval_seconds = ?, "
            "emom_rounds = ? WHERE id = ?",
            (order, style, cap, interval, rounds, plan_id),
        )
    workout_log_factory(plan_id=bench, exercise="Bench Press", routine="Workout A", scored_weight=102.5)
    workout_log_factory(plan_id=squat, exercise="Squat", routine="Workout B", scored_weight=145.0)


def _rows(db_path, table):
    with DatabaseHandler(db_path) as db:
        return [dict(row) for row in db.fetch_all(f"SELECT * FROM {table} ORDER BY id")]


def _state(db_path):
    return {table: _rows(db_path, table) for table in ("user_selection", "workout_log", "program_backups")}


def _empty_the_backup(db):
    """Back up the current plan, then lose every item."""
    backup = program_backup.create_backup(name=BACKUP_NAME)
    db.execute_query("DELETE FROM program_backup_items WHERE backup_id = ?", (backup["id"],))
    header = db.fetch_one("SELECT item_count FROM program_backups WHERE id = ?", (backup["id"],))
    items = db.fetch_all("SELECT id FROM program_backup_items WHERE backup_id = ?", (backup["id"],))
    assert header["item_count"] > 0 and not items, "not the damaged state"
    return backup["id"]


def _assert_refused(response):
    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["reason"] == "BACKUP_CONTENTS_MISSING"
    assert error["message"] == REFUSAL


def test_service_restore_of_emptied_backup_preserves_plan_and_log(
    plan_and_log, clean_db, test_db_path, monkeypatch
):
    backup_id = _empty_the_backup(clean_db)
    before = _state(test_db_path)
    assert len(before["user_selection"]) == 2 and len(before["workout_log"]) == 2

    written = []
    execute_query = DatabaseHandler.execute_query

    def record(self, query, *args, **kwargs):
        written.append(query)
        return execute_query(self, query, *args, **kwargs)

    # Caught broadly so that the data is checked before the kind of refusal.
    raised = None
    with monkeypatch.context() as patch:
        patch.setattr(DatabaseHandler, "execute_query", record)
        try:
            program_backup.restore_backup_with_counts(backup_id)
        except Exception as error:
            raised = error

    assert _state(test_db_path) == before
    # A rollback would also preserve the data; the refusal must come before any write.
    assert written == []
    assert isinstance(raised, program_backup.BackupContentsMissing)
    assert not isinstance(raised, ValueError)
    assert raised.backup_name == BACKUP_NAME
    assert raised.item_count == 2


@pytest.mark.parametrize("leave_out", [False, True], ids=["plain", "leave_out_item_ids"])
def test_api_restore_of_emptied_backup_is_refused(client, plan_and_log, clean_db, test_db_path, leave_out):
    backup_id = _empty_the_backup(clean_db)
    before = _state(test_db_path)

    # With ids, this outranks the stale-confirmation refusal.
    response = client.post(
        f"/api/backups/{backup_id}/restore",
        json={"leave_out_item_ids": [1]} if leave_out else None,
    )

    assert _state(test_db_path) == before
    _assert_refused(response)


def test_refused_restore_keeps_backup_name_out_of_logs(client, plan_and_log, clean_db, caplog):
    backup_id = _empty_the_backup(clean_db)
    caplog.set_level(logging.DEBUG, logger="hypertrophy_toolbox")
    caplog.clear()

    response = client.post(f"/api/backups/{backup_id}/restore")

    _assert_refused(response)
    assert any(record.getMessage() == "API error: VALIDATION_ERROR" for record in caplog.records)
    assert carrying(caplog.records, BACKUP_NAME) == []


def test_emptied_backup_is_refused_on_an_empty_plan(client, plan_and_log, clean_db):
    backup_id = _empty_the_backup(clean_db)
    clean_db.execute_query("DELETE FROM workout_log")
    clean_db.execute_query("DELETE FROM user_selection")

    response = client.post(f"/api/backups/{backup_id}/restore")

    _assert_refused(response)


def test_healthy_restore_still_replaces_plan_and_clears_log(client, plan_and_log, clean_db, test_db_path):
    def plan():
        rows = [{k: v for k, v in row.items() if k != "id"} for row in _rows(test_db_path, "user_selection")]
        return sorted(rows, key=lambda row: row["exercise"])

    backed_up = plan()
    backup_id = program_backup.create_backup(name=BACKUP_NAME)["id"]
    clean_db.execute_query("UPDATE user_selection SET sets = 1, weight = 1.0")

    response = client.post(f"/api/backups/{backup_id}/restore")

    assert response.status_code == 200
    assert response.get_json()["data"]["restored_count"] == 2
    assert plan() == backed_up
    assert _rows(test_db_path, "workout_log") == []


def test_backup_missing_only_some_rows_still_restores_the_rest(client, plan_and_log, clean_db, test_db_path):
    """Only a backup with no stored rows is refused; #1025 left partial loss unchanged."""
    backup_id = program_backup.create_backup(name=BACKUP_NAME)["id"]
    clean_db.execute_query(
        "DELETE FROM program_backup_items WHERE backup_id = ? AND exercise = 'Squat'", (backup_id,)
    )

    response = client.post(f"/api/backups/{backup_id}/restore")

    assert response.status_code == 200
    assert response.get_json()["data"]["restored_count"] == 1
    plan = _rows(test_db_path, "user_selection")
    assert [(row["exercise"], row["weight"]) for row in plan] == [("Bench Press", 100.0)]


def test_backup_of_an_empty_plan_still_clears_plan_and_log(
    client, clean_db, test_db_path, exercise_factory, workout_plan_factory, workout_log_factory
):
    backup = program_backup.create_backup(name=BACKUP_NAME)
    assert backup["item_count"] == 0
    workout_log_factory(plan_id=workout_plan_factory(exercise_name=exercise_factory("Bench Press")))

    response = client.post(f"/api/backups/{backup['id']}/restore")

    assert response.status_code == 200
    assert response.get_json()["data"]["restored_count"] == 0
    assert _rows(test_db_path, "user_selection") == []
    assert _rows(test_db_path, "workout_log") == []
