"""Plan mutations and learned strength share the generation-checked transaction."""

from uuid import uuid4

import pytest

from tests.suggestion_support import log_row
from utils import generation_enforcement, strength_calibration as calibration
from utils.database import DatabaseHandler
from utils.profile_estimator import estimate_for_exercise
from utils.program_backup import create_backup

BENCH = "Barbell Bench Press"
ROUTINE = "GYM - Full Body - Workout A"
ACTIONS = ("remove", "clear", "overwrite", "restore")


def _score(db, plan_id, weight, *, routine=ROUTINE):
    return log_row(
        db, BENCH, workout_plan_id=plan_id, routine=routine, scored_weight=weight,
        scored_min_reps=6, scored_max_reps=8, scored_rir=2,
    )


def _state():
    with DatabaseHandler() as db:
        return {
            table: db.fetch_all(f"SELECT * FROM {table} ORDER BY id")
            for table in ("user_selection", "workout_log", "learned_strength_calibrations",
                          "program_backups", "program_backup_items")
        }


@pytest.fixture
def history(clean_db, exercise_factory, workout_plan_factory):
    exercise_factory(BENCH)
    # History can still carry the old name after a replacement in the plan.
    target = workout_plan_factory(exercise_factory("Cable Fly"))
    workout_plan_factory(exercise_factory("Barbell Row"))
    clean_db.execute_query("UPDATE user_selection SET superset_group = 'SS-A'")
    backup = create_backup(name="Before logging")
    calibration.set_calibration_mode("suggest", db=clean_db)
    _score(clean_db, target, 110)
    assert calibration.update_calibration_for_exercise(BENCH, db=clean_db)
    assert estimate_for_exercise(BENCH, db=clean_db)["weight"] == 112.5
    return {
        "remove": ("/remove_exercise", {"id": target}),
        "clear": ("/clear_workout_plan", {}),
        "overwrite": ("/generate_starter_plan", {"training_days": 1, "overwrite": True, "persist": True}),
        "restore": (f"/api/backups/{backup['id']}/restore", {}),
    }


def _post(client, history, action, **headers):
    url, body = history[action]
    return client.post(url, json=body, headers=headers)


@pytest.mark.parametrize("action", ACTIONS)
def test_last_observation_disappears_with_its_log(client, history, action):
    result = _post(client, history, action)
    assert result.status_code == 200
    if action == "overwrite":
        assert result.get_json()["data"]["persisted"] is True
    with DatabaseHandler() as db:
        assert db.fetch_all("SELECT * FROM workout_log") == []
        assert calibration.get_calibration_dashboard(db=db)["learned"] == []
        assert estimate_for_exercise(BENCH, db=db)["source"] == "default"


@pytest.mark.parametrize("action", ["remove", "clear", "overwrite"])
def test_surviving_history_scored_once_after_all_deletions(
    client, clean_db, workout_plan_factory, exercise_factory, monkeypatch, action,
):
    exercise_factory(BENCH)
    replacement = exercise_factory("Cable Fly")
    # Only unlinked logs survive Clear Plan. The other operations leave B alone.
    other = None if action == "clear" else workout_plan_factory(BENCH, routine="B")
    previous = _score(clean_db, other, 80, routine="B")
    first = workout_plan_factory(replacement)
    _score(clean_db, first, 110)
    if action == "overwrite":
        for routine in ("A", "A_gen2", f"{ROUTINE}_gen1"):
            _score(clean_db, workout_plan_factory(replacement, routine=routine), 110, routine=routine)
    assert calibration.update_calibration_for_exercise(BENCH, db=clean_db)
    original = calibration.update_calibration_for_exercise
    calls = []

    def observe(name, *, db, commit):
        calls.append((name, db.connection.in_transaction, commit))
        return original(name, db=db, commit=commit)

    monkeypatch.setattr(calibration, "update_calibration_for_exercise", observe)
    if action == "overwrite":
        result = client.post("/generate_starter_plan", json={"training_days": 1, "overwrite": True})
        assert result.get_json()["data"]["persisted"] is True
    elif action == "remove":
        assert client.post("/remove_exercise", json={"id": first}).status_code == 200
    else:
        assert client.post("/clear_workout_plan").status_code == 200

    with DatabaseHandler() as db:
        assert db.fetch_all("SELECT id FROM workout_log") == [{"id": previous}]
        learned = calibration.get_learned_calibration(BENCH, db=db)
        assert learned is not None
        assert (learned["sample_count"], learned["last_log_id"], learned["suggested_weight"]) == (
            1, previous, 82.5,
        )
        assert calls == [(BENCH, True, False)]
        assert calibration.get_calibration_mode(db=db) == "off"
        calibration.set_calibration_mode("suggest", db=db)
        estimate = estimate_for_exercise(BENCH, db=db)
        assert (estimate["source"], estimate["weight"]) == ("learned", 82.5)


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("failure", ["calibration", "ignored_delete", "commit"])
def test_calibration_and_later_commit_errors_abort_entire_action(
    client, clean_db, history, action, failure,
):
    before = _state()
    if failure != "commit":
        refusal = "RAISE(IGNORE)" if failure == "ignored_delete" else "RAISE(ABORT, 'calibration failed')"
        clean_db.execute_query(f"""
            CREATE TRIGGER stop_cleanup BEFORE DELETE ON learned_strength_calibrations
            BEGIN SELECT {refusal}; END
        """)
    else:
        clean_db.execute_query("""
            CREATE TABLE deferred_failure (
                source_id INTEGER REFERENCES workout_log(id) DEFERRABLE INITIALLY DEFERRED
            )
        """)
        clean_db.execute_query("""
            CREATE TRIGGER fail_commit AFTER DELETE ON learned_strength_calibrations
            BEGIN INSERT INTO deferred_failure VALUES (OLD.last_log_id); END
        """)

    edit = uuid4().hex
    response = _post(client, history, action, **{"X-Plan-Edit-ID": edit})
    if action == "overwrite":
        assert response.status_code == 200
        assert response.get_json()["data"]["persisted"] is False
        assert response.get_json()["data"]["persist_error"] == "Failed to save generated plan"
    else:
        assert response.status_code == 500
        assert response.get_json()["ok"] is False
    assert _state() == before
    if action == "remove":
        assert client.get(f"/api/plan_edits/{edit}").get_json()["data"]["state"] == "unknown"


def test_ignored_recompute_rolls_back_removal_and_superset(client, clean_db, history):
    _score(clean_db, None, 80)
    assert calibration.update_calibration_for_exercise(BENCH, db=clean_db)
    clean_db.execute_query("""
        CREATE TRIGGER ignore_update BEFORE UPDATE ON learned_strength_calibrations
        BEGIN SELECT RAISE(IGNORE); END
    """)
    before = _state()
    assert _post(client, history, "remove").status_code == 500
    assert _state() == before


def test_restore_cannot_leave_a_set_to_relearn_from(client, clean_db, history):
    _score(clean_db, None, 80)
    clean_db.execute_query("""
        CREATE TRIGGER ignore_unlinked BEFORE DELETE ON workout_log
        WHEN OLD.workout_plan_id IS NULL BEGIN SELECT RAISE(IGNORE); END
    """)
    before = _state()
    assert _post(client, history, "restore").status_code == 500
    assert _state() == before


@pytest.mark.parametrize("action", ACTIONS)
def test_stale_after_request_entry_cannot_change_learned_strength(
    client, history, action, monkeypatch,
):
    # The entry read still sees the page's old generation. The reserved writer
    # sees the actual generation, just as it would after another tab erased.
    old = uuid4().hex
    edit = uuid4().hex
    before = _state()
    with monkeypatch.context() as patch:
        patch.setattr(generation_enforcement, "current_generation", lambda: old)
        response = _post(client, history, action, **{"X-HT-Generation": old, "X-Plan-Edit-ID": edit})
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "STALE_GENERATION"
    assert _state() == before
    if action == "remove":
        assert client.get(f"/api/plan_edits/{edit}").get_json()["data"]["state"] == "unknown"


def test_refusal_preserves_history_then_partial_restore_forgets_even_unlinked_sets(
    client, clean_db, history,
):
    _score(clean_db, None, 90)
    assert calibration.update_calibration_for_exercise(BENCH, db=clean_db)
    clean_db.execute_query("UPDATE program_backup_items SET execution_style = 'broken' WHERE exercise = 'Cable Fly'")
    before = _state()
    refusal = _post(client, history, "restore")
    assert refusal.status_code == 400
    assert _state() == before
    omitted = refusal.get_json()["error"]["refused_item_ids"]
    response = client.post(history["restore"][0], json={"leave_out_item_ids": omitted})
    assert response.get_json()["data"]["restored_count"] == 1
    after = _state()
    assert after["program_backup_items"] == before["program_backup_items"]
    assert after["program_backups"] == before["program_backups"]
    assert after["workout_log"] == after["learned_strength_calibrations"] == []
    fresh = _score(clean_db, after["user_selection"][0]["id"], 80)
    learned = calibration.update_calibration_for_exercise(BENCH, db=clean_db)
    assert learned is not None and (learned["sample_count"], learned["last_log_id"]) == (1, fresh)


def test_no_history_removed_on_missing_id_preview_failed_generation_or_merge(
    client, history, exercise_factory,
):
    before = _state()
    assert client.post("/remove_exercise", json={"id": 9999}).status_code == 404
    assert _state() == before
    url, body = history["overwrite"]
    for options in ({"persist": False}, {"exclude_exercises": [BENCH, "Cable Fly", "Barbell Row"]}):
        assert client.post(url, json={**body, **options}).get_json()["data"]["persisted"] is False
        assert _state() == before
    exercise_factory("Barbell Back Squat", primary_muscle_group="Quadriceps")
    assert client.post(url, json={**body, "merge_mode": True}).get_json()["data"]["persisted"] is True
    after = _state()
    for table in ("workout_log", "learned_strength_calibrations"):
        assert after[table] == before[table]
