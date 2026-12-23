"""Exercise the effort contract through all three public write paths."""
import json
from unittest.mock import patch

import pytest


@pytest.fixture(params=["/add_exercise", "/update_exercise", "/update_workout_log"])
def effort_write(request, client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory):
    """Start updates on inconsistent history so a missing companion is observable."""
    route = request.param
    exercise = exercise_factory("Bench Press")
    plan_id = workout_plan_factory(exercise_name=exercise, rir=1, rpe=7)
    log_id = workout_log_factory(plan_id=plan_id, exercise=exercise, scored_rir=1, scored_rpe=7)
    is_log = route == "/update_workout_log"

    def post(effort, raw_number=None):
        fields = {"weight": 60, **effort}
        if route == "/add_exercise":
            body = {
                "routine": "Push", "exercise": exercise, "sets": 3,
                "min_rep_range": 6, "max_rep_range": 8, **fields,
            }
        elif is_log:
            body = {"id": log_id, "updates": {f"scored_{k}": v for k, v in fields.items()}}
        else:
            body = {"id": plan_id, "updates": fields}
        if raw_number is not None:
            payload = json.dumps(body).replace('"TOKEN"', raw_number)
            return client.post(route, data=payload, content_type="application/json")
        return client.post(route, json=body)

    def read():
        if is_log:
            return clean_db.fetch_one(
                "SELECT scored_rir AS rir, scored_rpe AS rpe, scored_weight AS weight "
                "FROM workout_log WHERE id = ?", (log_id,),
            )
        return clean_db.fetch_one("SELECT rir, rpe, weight FROM user_selection ORDER BY id DESC")

    return route, post, read


@pytest.mark.parametrize("field", ["rir", "rpe"])
@pytest.mark.parametrize("value", range(11))
def test_one_effort_field_saves_both(effort_write, field, value):
    _, post, read = effort_write
    response = post({field: value})
    assert response.status_code == 200
    assert response.get_json()["ok"] is True
    rir = value if field == "rir" else 10 - value
    assert read() == {"rir": rir, "rpe": 10 - rir, "weight": 60}


def _assert_rejected(clean_db, post, effort):
    def snapshot():
        return (
            clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id"),
            clean_db.fetch_all("SELECT * FROM workout_log ORDER BY id"),
        )

    before = snapshot()
    with patch("utils.workout_log_service.recompute_calibration_after_log") as recompute:
        response = post(effort)
    assert response.status_code == 400, effort
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
    assert snapshot() == before
    recompute.assert_not_called()


@pytest.mark.parametrize("field", ["rir", "rpe"])
def test_bad_effort_prevents_every_write(effort_write, clean_db, field):
    _, post, _ = effort_write
    for value in (
        8.5, "8.0000000000000000001", -1, 11, 10**400, True, False, " ", "8x", "1_0",
        [], {}, float("inf"), float("-inf"), float("nan"), "Infinity", "NaN",
    ):
        _assert_rejected(clean_db, post, {field: value})
    _assert_rejected(clean_db, post, {"rir": 1, "rpe": 7})


@pytest.mark.parametrize("field", ["rir", "rpe"])
def test_json_number_precision(effort_write, clean_db, field):
    _, post, read = effort_write
    for raw in ("8.0000000000000000001", "1e-400"):
        _assert_rejected(clean_db, lambda fields: post(fields, raw), {field: "TOKEN"})
    assert post({field: "TOKEN"}, "8e0").status_code == 200
    assert read()[field] == 8


EMPTY = (None, None)
REJECT = None


@pytest.mark.parametrize(("effort", "add", "plan", "log"), [
    ({}, EMPTY, (1, 7), (1, 7)),
    ({"rir": "2.0", "rpe": 8.0}, (2, 8), (2, 8), (2, 8)),
    ({"rir": 0, "rpe": None}, (0, 10), REJECT, REJECT),
    ({"rir": None, "rpe": 0}, (10, 0), REJECT, REJECT),
    ({"rir": 0, "rpe": ""}, REJECT, REJECT, REJECT),
    ({"rir": "", "rpe": 0}, REJECT, REJECT, REJECT),
    ({"rir": None}, EMPTY, REJECT, EMPTY),
    ({"rpe": None}, EMPTY, REJECT, EMPTY),
    ({"rir": None, "rpe": None}, EMPTY, REJECT, EMPTY),
    ({"rir": ""}, REJECT, REJECT, EMPTY),
    ({"rpe": ""}, REJECT, REJECT, EMPTY),
    ({"rir": "", "rpe": ""}, REJECT, REJECT, EMPTY),
    ({"rir": None, "rpe": ""}, REJECT, REJECT, EMPTY),
])
def test_optional_effort_and_clears(effort_write, clean_db, effort, add, plan, log):
    route, post, read = effort_write
    expected = {"/add_exercise": add, "/update_exercise": plan, "/update_workout_log": log}[route]
    if expected is REJECT:
        _assert_rejected(clean_db, post, effort)
        return

    response = post(effort)
    assert response.status_code == 200
    assert read() == {"rir": expected[0], "rpe": expected[1], "weight": 60}
