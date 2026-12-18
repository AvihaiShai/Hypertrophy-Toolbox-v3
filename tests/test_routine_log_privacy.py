"""Routine-name privacy in application log records."""
import logging

import pytest

from utils.exercise_manager import ExerciseManager
from tests.log_privacy_support import carrying, rendered_log

SENTINEL_ROUTINE = "SENTINEL Zyqtrel Ærie Routine"
EXERCISE = "Privacy Test Press"
ADD_PAYLOAD = {
    "routine": SENTINEL_ROUTINE,
    "exercise": EXERCISE,
    "sets": 3,
    "min_rep_range": 6,
    "max_rep_range": 8,
    "weight": 50,
}


@pytest.fixture
def app_records(caplog):
    """Inspect every app record, including SQL and structured context."""
    caplog.set_level(logging.DEBUG, logger="hypertrophy_toolbox")
    caplog.clear()

    def records():
        return [
            record for record in caplog.records
            if record.name == "hypertrophy_toolbox"
        ]

    return records


@pytest.mark.parametrize("duplicate", [False, True], ids=["insert", "duplicate"])
def test_add_exercise_records_keep_diagnostics_without_routine(
    client, exercise_factory, workout_plan_factory, app_records,
    duplicate,
):
    exercise_factory(EXERCISE)
    if duplicate:
        workout_plan_factory(EXERCISE, SENTINEL_ROUTINE)

    response = client.post("/add_exercise", json=ADD_PAYLOAD)

    records = app_records()
    messages = [record.getMessage() for record in records]
    assert "Adding exercise to workout plan" in messages
    if duplicate:
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
        assert "Failed to add exercise" in messages
        assert any("Duplicate exercise rejected" in message and EXERCISE in message for message in messages)
    else:
        assert response.status_code == 200
        assert isinstance(response.get_json()["data"]["id"], int)
        assert "Exercise added successfully" in messages
        assert any("Inserted exercise" in message and EXERCISE in message for message in messages)
    assert carrying(records, SENTINEL_ROUTINE) == []


def test_add_exercise_exception_record_keeps_traceback_without_routine(
    client, monkeypatch, app_records,
):
    def fail_add(**kwargs):
        raise RuntimeError("Injected add failure")

    monkeypatch.setattr(ExerciseManager, "add_exercise_with_id", fail_add)

    response = client.post("/add_exercise", json=ADD_PAYLOAD)

    assert response.status_code == 500
    assert response.get_json()["error"]["code"] == "INTERNAL_ERROR"
    records = app_records()
    assert any("Injected add failure" in line for line in rendered_log(records))
    assert carrying(records, SENTINEL_ROUTINE) == []


def test_progression_records_do_not_dump_exercise_routine_rows(
    client, workout_plan_factory, app_records,
):
    workout_plan_factory(routine=SENTINEL_ROUTINE)

    response = client.get("/progression")

    assert response.status_code == 200
    assert SENTINEL_ROUTINE in response.get_data(as_text=True)
    records = app_records()
    assert any("progression exercises" in record.getMessage().lower() for record in records)
    assert carrying(records, SENTINEL_ROUTINE) == []


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_corrupt_session_summary_names_row_only_in_response(
    client, poisoned_plan_row, app_records, method,
):
    poisoned_plan_row(EXERCISE, SENTINEL_ROUTINE, columns={"min_rep_range": "abc"})
    request_data = {"routine": SENTINEL_ROUTINE}
    request_options = {"query_string": request_data} if method == "GET" else {"json": request_data}

    response = client.open(
        "/session_summary", method=method, headers={"Accept": "application/json"}, **request_options,
    )

    assert response.status_code == 500
    error = response.get_json()["error"]
    assert error["code"] == "INTERNAL_ERROR"
    assert f"{SENTINEL_ROUTINE} / {EXERCISE}" in error["message"]
    records = app_records()
    assert any("Error in session_summary" in line for line in rendered_log(records))
    assert any("API error: INTERNAL_ERROR" in record.getMessage() for record in records)
    assert carrying(records, SENTINEL_ROUTINE) == []


def test_replace_exercise_keeps_routine_in_response_only(
    client, exercise_factory, workout_plan_factory, app_records,
):
    exercise_factory(EXERCISE, primary_muscle_group="Chest", equipment="Barbell")
    exercise_factory("Replacement Press", primary_muscle_group="Chest", equipment="Barbell")
    row_id = workout_plan_factory(EXERCISE, SENTINEL_ROUTINE)
    response = client.post("/replace_exercise", json={"id": row_id})
    assert response.get_json()["data"]["updated_row"]["routine"] == SENTINEL_ROUTINE
    records = app_records()
    assert any(r.getMessage() == "Exercise replaced successfully" for r in records)
    assert carrying(records, SENTINEL_ROUTINE) == []


@pytest.mark.parametrize("remove", [True, False], ids=["remove-partner", "unlink"])
def test_superset_group_stays_out_of_logs(
    client, exercise_factory, workout_plan_factory, app_records, remove,
):
    ids = [workout_plan_factory(exercise_factory(name), SENTINEL_ROUTINE)
           for name in (EXERCISE, "Privacy Test Row")]
    suggestion = client.get("/api/superset/suggest", query_string={"routine": SENTINEL_ROUTINE})
    assert suggestion.status_code == 200
    linked = client.post("/api/superset/link", json={"exercise_ids": ids})
    group = linked.get_json()["data"]["superset_group"]
    assert SENTINEL_ROUTINE in group
    expected = ["Superset suggestions generated", "Superset created"]
    if remove:
        response = client.post("/remove_exercise", json={"id": ids[0], "routine": SENTINEL_ROUTINE})
        expected.extend(["Unlinked partner exercise from superset due to removal",
                         "Exercise removed from workout plan"])
    else:
        response = client.post("/api/superset/unlink", json={"superset_group": group})
        expected.append("Superset unlinked")
    assert response.status_code == 200
    records = app_records()
    assert set(expected) <= {r.getMessage() for r in records}
    assert carrying(records, SENTINEL_ROUTINE) == []


@pytest.mark.parametrize("action", ["link", "unlink"])
def test_superset_errors_name_routines_only_in_response(
    client, exercise_factory, workout_plan_factory, app_records, action,
):
    if action == "link":
        ids = [workout_plan_factory(exercise_factory(EXERCISE), SENTINEL_ROUTINE),
               workout_plan_factory()]
        payload = {"exercise_ids": ids}
    else:
        payload = {"superset_group": f"SS-{SENTINEL_ROUTINE}-1"}
    response = client.post(f"/api/superset/{action}", json=payload)
    assert response.status_code == (400 if action == "link" else 404)
    assert SENTINEL_ROUTINE in response.get_json()["error"]["message"]
    records = app_records()
    assert any(r.getMessage().startswith("API error:") for r in records)
    assert carrying(records, SENTINEL_ROUTINE) == []


def test_starter_plan_logs_count_without_generated_names(client, exercise_factory, app_records):
    exercise_factory(EXERCISE)
    response = client.post("/generate_starter_plan", json={"training_days": 2})
    names = response.get_json()["data"]["routines"]
    assert len(names) == 2
    records = app_records()
    (success,) = [r for r in records if r.getMessage() == "Starter plan generated successfully"]
    for name in names:
        assert carrying(records, name) == []
    assert success.routine_count == len(names)


@pytest.mark.parametrize(("url", "method", "status"), [
    ("/weekly_summary", "GET", 500),
    ("/export_to_excel", "GET", 500),
    ("/export_to_workout_log", "POST", 400),
    ("/get_exercise_suggestions", "POST", 500),
])
def test_row_diagnostics_are_private(client, poisoned_plan_row, app_records, url, method, status):
    poisoned_plan_row(EXERCISE, SENTINEL_ROUTINE, columns={"max_rep_range": "abc"})
    response = client.open(url, method=method, json={"exercise": EXERCISE},
                           headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == status
    assert SENTINEL_ROUTINE in response.get_json()["error"]["message"]
    records = app_records()
    assert any(r.getMessage().startswith("API error:") for r in records)
    assert carrying(records, SENTINEL_ROUTINE) == []


def test_refused_restore_keeps_row_names_in_response_only(
    client, clean_db, workout_plan_factory, app_records,
):
    workout_plan_factory(routine=SENTINEL_ROUTINE)
    backup = client.post("/api/backups", json={"name": "Privacy backup"}).get_json()["data"]
    backup_id = backup["id"]
    clean_db.execute_query(
        "UPDATE program_backup_items SET execution_style = 'unknown' WHERE backup_id = ?",
        (backup_id,),
    )
    response = client.post(f"/api/backups/{backup_id}/restore")
    assert response.status_code == 400
    assert SENTINEL_ROUTINE in response.get_json()["error"]["message"]
    records = app_records()
    assert any(r.getMessage().startswith("API error: VALIDATION_ERROR") for r in records)
    assert carrying(records, SENTINEL_ROUTINE) == []
