"""Route contract tests for the Tier 4A progression endpoint wrappers."""
import re
from datetime import datetime

import pytest

from utils.database import DatabaseHandler

XHR_HEADERS = {
    "Accept": "application/json",
    "X-Requested-With": "XMLHttpRequest",
}


def assert_success_envelope(payload):
    assert payload["ok"] is True
    assert payload["status"] == "success"


def assert_error_envelope(payload, code, message):
    assert payload["ok"] is False
    assert payload["status"] == "error"
    assert payload["error"]["code"] == code
    assert payload["message"] == message


def insert_progression_goal(exercise, goal_type, current_value, target_value, goal_date):
    with DatabaseHandler() as db:
        db.execute_query(
            """
            INSERT INTO progression_goals (
                exercise, goal_type, current_value, target_value, goal_date, created_at, completed
            ) VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (
                exercise,
                goal_type,
                current_value,
                target_value,
                goal_date,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        row = db.fetch_one("SELECT last_insert_rowid() AS id")

    assert row is not None
    return row["id"]


def test_get_exercise_suggestions_returns_wrapped_technique_prompt_when_no_history(client, clean_db):
    response = client.post(
        "/get_exercise_suggestions",
        json={"exercise": "Bench Press", "is_novice": True},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert isinstance(payload["data"], list)
    assert payload["data"][0]["type"] == "technique"
    assert "Technique Improvement" in payload["data"][0]["title"]


def test_get_exercise_suggestions_uses_plan_values_when_no_log_history(
    client, clean_db, exercise_factory, workout_plan_factory
):
    exercise_factory("Bench Press")
    workout_plan_factory(
        exercise_name="Bench Press",
        routine="Push",
        sets=4,
        min_rep_range=8,
        max_rep_range=12,
        weight=80.0,
    )

    response = client.post(
        "/get_exercise_suggestions",
        json={"exercise": "Bench Press", "is_novice": True},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    suggestions = {item["type"]: item for item in payload["data"]}

    assert "technique" in suggestions
    assert suggestions["weight"]["current_value"] == 80.0
    assert suggestions["weight"]["suggested_value"] == 82.5
    assert suggestions["reps"]["current_value"] == 12
    assert suggestions["reps"]["suggested_value"] == 14
    assert suggestions["sets"]["current_value"] == 4
    assert suggestions["sets"]["suggested_value"] == 5


def test_get_exercise_suggestions_returns_validation_error_for_missing_exercise(client, clean_db):
    response = client.post(
        "/get_exercise_suggestions",
        json={},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error_envelope(payload, "VALIDATION_ERROR", "exercise is required")


def test_get_exercise_suggestions_lone_surrogate_returns_generic_validation_error(
    client, clean_db
):
    # Raw JSON text: the "\ud800" escape decodes to a lone surrogate, which
    # sqlite cannot encode. The codec's text must not reach the client.
    response = client.post(
        "/get_exercise_suggestions",
        data='{"exercise": "\\ud800"}',
        content_type="application/json",
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error_envelope(payload, "VALIDATION_ERROR", "Invalid request data.")
    body = response.get_data(as_text=True)
    for leaked in ("surrogates", "codec", "NaN to integer"):
        assert leaked not in body


def test_get_current_value_returns_wrapped_latest_weight_value(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    exercise_factory("Bench Press")
    plan_id = workout_plan_factory(
        exercise_name="Bench Press",
        routine="Push",
        weight=80.0,
        min_rep_range=8,
        max_rep_range=12,
    )
    workout_log_factory(
        plan_id=plan_id,
        routine="Push",
        exercise="Bench Press",
        planned_weight=80.0,
        scored_weight=82.5,
        planned_min_reps=8,
        planned_max_reps=12,
        scored_min_reps=8,
        scored_max_reps=10,
    )

    response = client.post(
        "/get_current_value",
        json={"exercise": "Bench Press", "goal_type": "weight"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert payload["data"]["current_value"] == 82.5


def test_get_current_value_falls_back_to_plan_when_log_history_is_empty(
    client, clean_db, exercise_factory, workout_plan_factory
):
    exercise_factory("Bench Press")
    workout_plan_factory(
        exercise_name="Bench Press",
        routine="Push",
        sets=4,
        min_rep_range=8,
        max_rep_range=12,
        weight=80.0,
    )

    expected_values = {
        "weight": 80.0,
        "reps": 12,
        "sets": 4,
    }

    for goal_type, expected_value in expected_values.items():
        response = client.post(
            "/get_current_value",
            json={"exercise": "Bench Press", "goal_type": goal_type},
            headers=XHR_HEADERS,
        )

        assert response.status_code == 200
        payload = response.get_json()
        assert_success_envelope(payload)
        assert payload["data"]["current_value"] == expected_value


def test_get_current_value_reads_reps_and_sets_from_log_history(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    """Pin the per-goal_type SQL: each branch must read its own workout_log column.

    The plan values are deliberately different from the logged ones, so a branch
    that ran the wrong query -- or fell through to the plan-defaults fallback --
    would return the plan number instead of the logged one.
    """
    exercise_factory("Bench Press")
    plan_id = workout_plan_factory(
        exercise_name="Bench Press",
        routine="Push",
        sets=4,
        min_rep_range=8,
        max_rep_range=12,
        weight=80.0,
    )
    workout_log_factory(
        plan_id=plan_id,
        routine="Push",
        exercise="Bench Press",
        planned_sets=7,
        planned_weight=80.0,
        scored_weight=82.5,
        planned_min_reps=8,
        planned_max_reps=12,
        scored_min_reps=8,
        scored_max_reps=10,
    )

    expected_values = {
        "weight": 82.5,
        "reps": 10,
        "sets": 7,
    }

    for goal_type, expected_value in expected_values.items():
        response = client.post(
            "/get_current_value",
            json={"exercise": "Bench Press", "goal_type": goal_type},
            headers=XHR_HEADERS,
        )

        assert response.status_code == 200
        payload = response.get_json()
        assert_success_envelope(payload)
        assert payload["data"]["current_value"] == expected_value


def test_get_current_value_returns_wrapped_na_for_unsupported_goal_type(client, clean_db):
    response = client.post(
        "/get_current_value",
        json={"exercise": "Bench Press", "goal_type": "tempo"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert payload["data"]["current_value"] == "N/A"


def test_get_current_value_returns_wrapped_na_for_technique_goal_type(client, clean_db):
    """`technique` is a valid *goal* type but carries no current value.

    It is the one input that separates the two module constants: it is in
    VALID_GOAL_TYPES but not in CURRENT_VALUE_GOAL_TYPES. Guarding the query
    chain with the wrong constant would let it fall through to a real query.
    """
    response = client.post(
        "/get_current_value",
        json={"exercise": "Bench Press", "goal_type": "technique"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert payload["data"]["current_value"] == "N/A"


def test_get_current_value_returns_validation_error_for_missing_exercise(client, clean_db):
    response = client.post(
        "/get_current_value",
        json={"goal_type": "weight"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error_envelope(payload, "VALIDATION_ERROR", "exercise is required")


def test_save_progression_goal_returns_wrapped_json_for_xhr_and_creates_goal(client, clean_db):
    response = client.post(
        "/save_progression_goal",
        json={
            "exercise": "Bench Press",
            "goal_type": "weight",
            "current_value": 80.0,
            "target_value": 82.5,
            "goal_date": "2026-12-31",
        },
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert payload["message"] == "Goal saved successfully"
    assert isinstance(payload["data"]["goal_id"], int)

    with DatabaseHandler() as db:
        saved_goal = db.fetch_one(
            """
            SELECT exercise, goal_type, progression_option, current_value, target_value, goal_date, completed
            FROM progression_goals
            ORDER BY id DESC
            LIMIT 1
            """
        )

    assert saved_goal is not None
    assert saved_goal["exercise"] == "Bench Press"
    assert saved_goal["goal_type"] == "weight"
    assert saved_goal["current_value"] == 80.0
    assert saved_goal["target_value"] == 82.5
    assert saved_goal["goal_date"].isoformat() == "2026-12-31"
    assert saved_goal["completed"] == 0
    assert saved_goal["progression_option"] is None


def test_save_progression_goal_redirects_for_form_post_success(client, clean_db):
    response = client.post(
        "/save_progression_goal",
        data={
            "exercise": "Bench Press",
            "goal_type": "weight",
            "progression_option": "Increase Weight",
            "current_value": "80.0",
            "target_value": "82.5",
            "goal_date": "2026-12-31",
        },
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/progression")
    assert clean_db.fetch_all("SELECT progression_option FROM progression_goals") == [
        {"progression_option": "Increase Weight"}
    ]


def test_save_progression_goal_returns_validation_error_for_missing_required_data(client, clean_db):
    response = client.post(
        "/save_progression_goal",
        json={
            "exercise": "Bench Press",
            "goal_type": "weight",
            "current_value": 80.0,
        },
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error_envelope(payload, "VALIDATION_ERROR", "Missing required data")


def test_save_progression_goal_returns_validation_error_for_invalid_json(client, clean_db):
    response = client.post(
        "/save_progression_goal",
        data="not json",
        headers=XHR_HEADERS,
        content_type="application/json",
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error_envelope(payload, "VALIDATION_ERROR", "Invalid JSON data")


def test_delete_progression_goal_deletes_row_and_returns_wrapped_message(client, clean_db):
    goal_id = insert_progression_goal("Bench Press", "weight", 80.0, 82.5, "2026-12-31")

    response = client.delete(
        f"/delete_progression_goal/{goal_id}",
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert payload["message"] == "Goal deleted successfully"

    with DatabaseHandler() as db:
        deleted_goal = db.fetch_one(
            "SELECT id FROM progression_goals WHERE id = ?",
            (goal_id,),
        )

    assert deleted_goal is None


def test_delete_progression_goal_returns_wrapped_404_for_missing_goal(client, clean_db):
    response = client.delete(
        "/delete_progression_goal/99999",
        headers=XHR_HEADERS,
    )

    assert response.status_code == 404
    payload = response.get_json()
    assert_error_envelope(payload, "NOT_FOUND", "Goal not found")


def test_complete_progression_goal_marks_goal_completed_and_returns_wrapped_message(client, clean_db):
    goal_id = insert_progression_goal("Bench Press", "reps", 10.0, 12.0, "2026-12-31")

    response = client.post(
        f"/complete_progression_goal/{goal_id}",
        json={},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success_envelope(payload)
    assert payload["message"] == "Goal marked as completed"

    with DatabaseHandler() as db:
        completed_goal = db.fetch_one(
            "SELECT completed FROM progression_goals WHERE id = ?",
            (goal_id,),
        )

    assert completed_goal is not None
    assert completed_goal["completed"] == 1


def test_complete_progression_goal_returns_wrapped_404_for_missing_goal(client, clean_db):
    response = client.post(
        "/complete_progression_goal/99999",
        json={},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 404
    payload = response.get_json()
    assert_error_envelope(payload, "NOT_FOUND", "Goal not found")


# --------------------------------------------------------------------------- #
# Phase 2D-B — advisory fatigue context on /get_exercise_suggestions
# --------------------------------------------------------------------------- #

def _suggestions(client, exercise):
    return client.post(
        "/get_exercise_suggestions",
        json={"exercise": exercise},
        headers=XHR_HEADERS,
    ).get_json()


def test_suggestions_omit_fatigue_context_when_disabled(client, clean_db, exercise_factory):
    exercise_factory("Barbell Bench Press", primary_muscle_group="Chest")
    payload = _suggestions(client, "Barbell Bench Press")
    assert_success_envelope(payload)
    assert isinstance(payload["data"], list)
    assert "fatigue_context" not in payload


def test_suggestions_add_only_fatigue_context_when_enabled(
    client, clean_db, exercise_factory
):
    exercise_factory("Barbell Bench Press", primary_muscle_group="Chest")

    off = _suggestions(client, "Barbell Bench Press")
    assert "fatigue_context" not in off

    client.post(
        "/api/user_profile/fatigue_context_settings",
        json={"enabled": True},
        headers=XHR_HEADERS,
    )
    on = _suggestions(client, "Barbell Bench Press")

    # The additive block is present and carries the mandatory advisory...
    assert on["fatigue_context"]["enabled"] is True
    assert on["fatigue_context"]["advisory"] == "This does not change your suggestion."
    # ...and the suggestions list itself (numbers + decisions) is unchanged.
    assert on["data"] == off["data"]


def test_suggestions_fatigue_context_unranked_fallback(client, clean_db, exercise_factory):
    exercise_factory("Neck Curl", primary_muscle_group="Neck")
    client.post(
        "/api/user_profile/fatigue_context_settings",
        json={"enabled": True},
        headers=XHR_HEADERS,
    )
    payload = _suggestions(client, "Neck Curl")
    assert payload["fatigue_context"]["is_advisory_fallback"] is True
    assert "isn't ranked" in payload["fatigue_context"]["headline"]


ROUTINE_A = "GYM - Full Body - Workout A"
ROUTINE_B = "GYM - Full Body - Workout B"


def test_suggestions_500_names_the_offending_routine_and_exercise(
    client, poisoned_plan_row
):
    """max_rep_range feeds `current_reps + 2`, so poisoning it raises."""
    poisoned_plan_row("Suggestion Press", ROUTINE_A, columns={"max_rep_range": "abc"})

    response = client.post("/get_exercise_suggestions", json={"exercise": "Suggestion Press"})

    assert response.status_code == 500
    payload = response.get_json()
    assert payload["error"]["code"] == "INTERNAL_ERROR"
    assert ROUTINE_A in payload["message"]
    assert "Suggestion Press" in payload["message"]
    assert "Maximum reps must be a finite number." in payload["message"]


def test_suggestions_do_not_blame_a_different_exercises_poisoned_row(
    client, poisoned_plan_row
):
    """The diagnostic is scoped to the row this request actually read.

    Naming an unrelated row would be worse than naming none — it sends the user
    to repair something that did not cause the failure.
    """
    poisoned_plan_row("Suggestion Press", ROUTINE_A, columns={"max_rep_range": "abc"})
    poisoned_plan_row("Unrelated Row", ROUTINE_B, columns={"max_rep_range": "abc"})

    response = client.post("/get_exercise_suggestions", json={"exercise": "Suggestion Press"})

    assert response.status_code == 500
    assert "Unrelated Row" not in response.get_json()["message"]
    assert ROUTINE_B not in response.get_json()["message"]


def test_poisoned_min_rep_range_still_succeeds(
    client, poisoned_plan_row
):
    """Only max_rep_range is read here, so a poisoned min must not fail it."""
    poisoned_plan_row("Min Poisoned Press", ROUTINE_A, columns={"min_rep_range": "abc"})

    response = client.post("/get_exercise_suggestions", json={"exercise": "Min Poisoned Press"})

    assert response.status_code == 200


@pytest.mark.parametrize(("option", "expected"), [
    (" Increase Weight ", "Increase Weight"), (None, None), ("  ", None),
])
def test_save_optional_progression_option(client, clean_db, option, expected):
    payload = dict(exercise="Example Bench Press", goal_type="WEIGHT", goal_date="2027-01-15",
                   current_value=60, target_value=62.5, progression_option=option)
    result = client.post("/save_progression_goal", json=payload, headers=XHR_HEADERS)
    assert result.status_code == 200
    assert clean_db.fetch_all("SELECT goal_type, progression_option FROM progression_goals") == [
        {"goal_type": "weight", "progression_option": expected}
    ]


@pytest.mark.parametrize(("fields", "message"), [
    ({"progression_option": "Technique Improvement"}, "progression_option does not match goal_type"),
    ({"goal_type": "technique", "progression_option": "Increase Weight"}, "progression_option does not match goal_type"),
    ({"progression_option": "increase weight"}, "Invalid progression option"),
    ({"progression_option": 0}, "Invalid progression option"),
    ({"goal_date": "", "progression_option": "invalid"}, "Missing required data"),
])
def test_invalid_progression_option_does_not_write(client, clean_db, fields, message):
    payload = dict(exercise="Example Bench Press", goal_type="weight", goal_date="2027-01-15",
                   current_value=60, target_value=62.5)
    response = client.post("/save_progression_goal", json=payload | fields, headers=XHR_HEADERS)
    assert response.status_code == 400
    assert_error_envelope(response.get_json(), "VALIDATION_ERROR", message)
    assert clean_db.fetch_all("SELECT id FROM progression_goals") == []


@pytest.mark.parametrize(("stored_type", "option", "label"), [
    ("sets", "Add Volume", "Add Volume"),
    ("sets", None, "Sets · strategy not recorded"),
    (" Technique ", None, "Technique Improvement"),
    (" Reduce_Weight ", None, "Reduce Weight"),
])
def test_progression_goal_row_displays_label_and_stored_metric(client, clean_db, stored_type, option, label):
    goal = insert_progression_goal("Example Bench Press", stored_type, 60, 62.5, "2027-01-15")
    clean_db.execute_query("UPDATE progression_goals SET progression_option = ? WHERE id = ?", (option, goal))
    response = client.get("/progression")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert f'data-goal-metric="{stored_type.strip().lower()}"' in html
    if stored_type.strip().lower() == "reduce_weight":
        assert 'data-goal-kg="60.0"' in html
        assert 'data-goal-kg="62.5"' in html
    assert f'data-label="Goal Type"><span>{label}</span>' in html


@pytest.mark.parametrize("routine,text", [
    ("", "Unassigned (no routine name)"),
    ("   ", "Unassigned (no routine name)"),
    ("\ufeff", "Unassigned (no routine name)"),
    ("Unassigned", "Unassigned"),
    ("Push", "Push"),
], ids=repr)
def test_exercise_option_labels_a_blank_routine_and_keeps_its_value(
    client, clean_db, exercise_factory, workout_plan_factory, routine, text
):
    """#941 criterion 12: only the option text changes; value and data-routine are stored values."""
    exercise_factory("Bench Press")
    workout_plan_factory(exercise_name="Bench Press", routine=routine)

    html = client.get("/progression").get_data(as_text=True)
    option = re.search(
        r'<option value="Bench Press" data-routine="([^"]*)" data-imperial-step="[^"]*">\s*(.*?)\s*</option>',
        html,
        re.S,
    )
    assert option is not None
    assert option.group(1) == routine
    assert option.group(2) == f"{text} - Bench Press"


@pytest.mark.parametrize("name, sets, expected", [
    ("Machine Assisted Pull Up", [40, 20], 20),
    ("Machine Assisted Pull Up", [40, 0], 0),
    ("Machine Assisted Pull Up", [None], 55),
    ("Machine Assisted Pull Up", [20, None], 20),
    ("Barbell Bench Press", [20, 40, 20], 40),
])
def test_get_current_value_is_the_newest_help_or_the_highest_load(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, name, sets, expected,
):
    exercise_factory(name)
    plan_id = workout_plan_factory(name, weight=55)
    for weight in sets:
        workout_log_factory(plan_id, exercise=name, planned_weight=55, scored_weight=weight)
    payload = client.post("/get_current_value", json={"exercise": name, "goal_type": "weight"}).get_json()
    assert_success_envelope(payload)
    assert payload["data"] == {"current_value": expected}
    if "Assisted" in name:
        cards = client.post("/get_exercise_suggestions", json={"exercise": name}).get_json()["data"]
        assert next(card["current_value"] for card in cards if card["type"] == "weight") == expected
