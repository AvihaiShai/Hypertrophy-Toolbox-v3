"""Every route that can write, against the current generation and an outdated one (#1029).

``WRITES`` and ``READ_ONLY`` must together name every method and rule in the URL
map that is not GET, HEAD or OPTIONS. A new route fails the inventory test until
it is listed here with a request that really writes.

``seed()`` fills each table, so every request below has a real target and every
fixed-key row (profile, settings) already holds data that a late write would lose.
"""
from __future__ import annotations

import re
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from typing import Any, NamedTuple
from uuid import uuid4

import pytest
from flask import Flask

import utils.config
from tests.generation_client import pinned_client
from tests.test_generation_enforcement import ERASE_BODY, HEADER, STALE, assert_refused, state
from utils.database import DatabaseHandler
from utils.erase import erase_user_data
from utils.generation_enforcement import READ_ONLY_POSTS
from utils.plan_action_transaction import plan_action_transaction
from utils.program_backup import create_backup
from utils.strength_calibration import update_calibration_for_exercise

BENCH, FLOOR_PRESS, INCLINE = "Barbell Bench Press", "Barbell Floor Press", "Incline Dumbbell Bench Press"
ROW, PUSHDOWN, CURL = "Barbell Row", "Triceps Pushdown", "Barbell Curl"
# The name that a one-day starter plan generates, so that the generator overwrites it.
ROUTINE = "GYM - Full Body - Workout A"
XHR = {"X-Requested-With": "XMLHttpRequest"}


class Write(NamedTuple):
    method: str
    rule: str
    table: str  # One that the request must change.
    body: Any = None
    id: int = 1  # Fills the rule's path parameter.

    @property
    def key(self) -> str:
        return f"{self.method} {self.rule}"

    def send(self, client, headers=None):
        url = re.sub("<[^>]+>", str(self.id), self.rule)
        return client.open(url, method=self.method, json=self.body, headers={**XHR, **(headers or {})})


PAIR = {"source_exercise": BENCH, "target_exercise": INCLINE}

# Seeded plan rows: 1 bench, 2 row, 3 and 4 a superset. Logs 1 to 3 belong to row 1.
WRITES = [
    # app.py
    Write("POST", "/erase-data", "user_selection", ERASE_BODY),
    # routes/workout_plan.py
    Write("POST", "/add_exercise", "user_selection", {
        "routine": ROUTINE, "exercise": INCLINE, "sets": 3, "min_rep_range": 8, "max_rep_range": 12,
        "rir": 2, "weight": 20,
    }),
    Write("POST", "/remove_exercise", "user_selection", {"id": 3}),  # Also unlinks its superset partner.
    Write("POST", "/clear_workout_plan", "user_selection"),
    Write("POST", "/update_exercise", "user_selection", {"id": 1, "updates": {"weight": 101}}),
    Write("POST", "/update_exercise_order", "user_selection", [{"id": 1, "order": 2}, {"id": 2, "order": 1}]),
    Write("POST", "/generate_starter_plan", "user_selection", {"training_days": 1}),
    Write("POST", "/replace_exercise", "user_selection", {"id": 1}),
    Write("POST", "/api/superset/link", "user_selection", {"exercise_ids": [1, 2]}),
    Write("POST", "/api/superset/unlink", "user_selection", {"exercise_id": 3}),
    Write("POST", "/api/execution_style", "user_selection", {"exercise_id": 1, "execution_style": "amrap"}),
    # routes/exports.py
    Write("POST", "/export_to_workout_log", "workout_log"),
    # routes/workout_log.py
    Write("POST", "/update_workout_log", "workout_log", {"id": 1, "updates": {"scored_weight": 105}}),
    Write("POST", "/delete_workout_log", "workout_log", {"id": 1}),
    Write("POST", "/update_progression_date", "workout_log", {"id": 1, "date": "2026-12-20"}),
    Write("POST", "/clear_workout_log", "workout_log"),
    # routes/progression_plan.py
    Write("POST", "/save_progression_goal", "progression_goals", {
        "exercise": BENCH, "goal_type": "weight", "current_value": 100, "target_value": 110,
        "goal_date": "2027-03-01",
    }),
    Write("DELETE", "/delete_progression_goal/<int:goal_id>", "progression_goals"),
    Write("POST", "/complete_progression_goal/<int:goal_id>", "progression_goals"),
    # routes/user_profile.py
    Write("POST", "/api/user_profile", "user_profile", {
        "gender": "F", "age": 40, "height_cm": 165, "weight_kg": 60, "experience_years": 1,
    }),
    Write("POST", "/api/user_profile/measurement_system", "user_profile", {"measurement_system": "imperial"}),
    Write("POST", "/api/user_profile/week_start", "user_profile", {"week_start": "sunday"}),
    Write("POST", "/api/user_profile/lifts", "user_profile_lifts", {
        "lifts": [{"lift_key": "barbell_bench_press", "weight_kg": 60, "reps": 8}],
    }),
    Write("POST", "/api/user_profile/preferences", "user_profile_preferences", {"complex": "light"}),
    Write("POST", "/api/user_profile/calibration_settings", "user_calibration_settings", {"mode": "off"}),
    Write("POST", "/api/user_profile/fatigue_context_settings", "fatigue_context_settings", {"enabled": False}),
    Write("POST", "/api/user_profile/calibration/reset", "learned_strength_calibrations", {"exercise": BENCH}),
    Write("POST", "/api/user_profile/calibration/ignore_transfer", "ignored_calibration_transfers", {
        "source_exercise": INCLINE, "target_exercise": BENCH,
    }),
    Write("POST", "/api/user_profile/calibration/promote", "user_profile_lifts", {
        "exercise": BENCH, "overwrite": True,
    }),
    Write("POST", "/api/user_profile/calibration/unignore_transfer", "ignored_calibration_transfers", PAIR),
    Write("POST", "/api/user_profile/calibration/clear_ignored_transfers", "ignored_calibration_transfers"),
    Write("POST", "/api/user_profile/calibration/reset_all", "learned_strength_calibrations"),
    # routes/body_composition.py
    Write("POST", "/api/body_composition/snapshot", "body_composition_snapshots", {"neck_cm": 38, "waist_cm": 85}),
    Write("DELETE", "/api/body_composition/snapshots/<int:snapshot_id>", "body_composition_snapshots"),
    # routes/volume_splitter.py. Plan 1 is active, plan 2 is not.
    Write("POST", "/api/save_volume_plan", "muscle_volumes", {
        "training_days": 3, "volumes": {"Chest": 12}, "activate": True,
    }),
    Write("POST", "/api/volume_plan/<int:plan_id>/activate", "volume_plans", id=2),
    Write("POST", "/api/volume_plan/<int:plan_id>/deactivate", "volume_plans"),
    Write("DELETE", "/api/volume_plan/<int:plan_id>", "muscle_volumes"),
    # routes/program_backup.py. The plan changed after backup 1 was saved.
    Write("POST", "/api/backups", "program_backup_items", {"name": "Second", "note": "From a page"}),
    Write("POST", "/api/backups/<int:backup_id>/restore", "user_selection", {}),
    Write("DELETE", "/api/backups/<int:backup_id>", "program_backup_items"),
    Write("PATCH", "/api/backups/<int:backup_id>", "program_backups", {"name": "Renamed"}),
]

READ_ONLY = {
    "/filter_exercises": {"Primary Muscle Group": "Chest"},
    "/get_exercise_suggestions": {"exercise": BENCH},
    "/get_current_value": {"exercise": BENCH, "goal_type": "weight"},
    "/session_summary": {"routine": ROUTINE},
    "/api/routine_review": {"routine": ROUTINE},
    "/api/calculate_volume": {"training_days": 3, "volumes": {"Chest": 12}},
    "/api/export_volume_excel": {"training_days": 3, "volumes": {"Chest": 12}},
    "/export_summary": {"method": "Total"},
    "/export_large_dataset": {"type": "all"},
}
PREVIEW = ("/generate_starter_plan", {"training_days": 1, "persist": False})

# A GET rule with another parameter fails with a KeyError until it gets a value here.
PATH_VALUES = {
    "backup_id": 1, "plan_id": 1, "log_id": 1, "exercise_name": BENCH, "edit_id": "0" * 32,
    "filename": "js/app.js",
}
QUERIES = {
    "/api/user_profile/estimate": {"exercise": BENCH},
    "/api/superset/suggest": {"routine": ROUTINE},
    "/session_summary": {"routine": ROUTINE},
    "/export_to_excel": {"view_mode": "advanced"},
}

each_write = pytest.mark.parametrize("write", WRITES, ids=[write.key for write in WRITES])


def seed():
    with DatabaseHandler() as db:
        def insert(table, columns, *rows):
            for row in rows:
                db.execute_query(
                    f"INSERT INTO {table} ({columns}) VALUES ({', '.join('?' * len(row))})", row, commit=False)

        insert(
            "exercises",
            "exercise_name, primary_muscle_group, equipment, mechanic, force, utility, difficulty, movement_pattern",
            (BENCH, "Chest", "Barbell", "Compound", "Push", "Basic", "Beginner", "horizontal_push"),
            (FLOOR_PRESS, "Chest", "Barbell", "Compound", "Push", "Basic", "Beginner", "horizontal_push"),
            (INCLINE, "Chest", "Dumbbells", "Compound", "Push", "Basic", "Beginner", "horizontal_push"),
            (ROW, "Upper Back", "Barbell", "Compound", "Pull", "Basic", "Beginner", "horizontal_pull"),
            (PUSHDOWN, "Triceps", "Cables", "Isolated", "Push", "Auxiliary", "Beginner", None),
            (CURL, "Biceps", "Barbell", "Isolated", "Pull", "Auxiliary", "Beginner", None),
        )
        insert(
            "user_selection",
            "routine, exercise, sets, min_rep_range, max_rep_range, rir, weight, exercise_order, superset_group",
            (ROUTINE, BENCH, 3, 6, 8, 2, 85, 1, None),
            (ROUTINE, ROW, 3, 6, 8, 2, 60, 2, None),
            (ROUTINE, PUSHDOWN, 3, 10, 12, 2, 25, 3, "SS-1"),
            (ROUTINE, CURL, 3, 10, 12, 2, 30, 4, "SS-1"),
        )
        create_backup("Before", note="Kept", db=db)
        db.execute_query("UPDATE user_selection SET weight = weight + 5", commit=False)
        insert(
            "workout_log",
            "workout_plan_id, routine, exercise, planned_sets, planned_min_reps, planned_max_reps, "
            "planned_rir, planned_weight, scored_min_reps, scored_max_reps, scored_rir, scored_weight",
            *[(1, ROUTINE, BENCH, 3, 6, 8, 2, 90, 8, 8, 2, 100)] * 3,
        )
        update_calibration_for_exercise(BENCH, db=db)
        insert("user_calibration_settings", "id, mode, allow_related_exercise_learning", (1, "suggest", 1))
        insert("fatigue_context_settings", "id, enabled", (1, 1))
        insert("ignored_calibration_transfers", "source_exercise_name, target_exercise_name", (BENCH, INCLINE))
        insert(
            "user_profile", "id, gender, age, height_cm, weight_kg, experience_years, week_start, measurement_system",
            (1, "M", 34, 180, 80, 5, "monday", "metric"))
        insert("user_profile_lifts", "lift_key, weight_kg, reps", ("barbell_bench_press", 90, 5))
        insert("user_profile_preferences", "tier, rep_range", ("complex", "heavy"))
        insert(
            "body_composition_snapshots", "captured_at, bodyweight_kg, height_cm, age_years, gender, bfp_bmi",
            ("2026-12-01T08:00:00", 80, 180, 34, "M", 20))
        insert(
            "progression_goals", "exercise, goal_type, current_value, target_value, goal_date, created_at",
            (BENCH, "weight", 100, 105, "2027-02-01", "2026-12-01 08:00:00"))
        insert(
            "volume_plans", "training_days, mode, is_active, created_at",
            (3, "basic", 1, "2026-12-01 08:00:00"), (4, "basic", 0, "2026-12-02 08:00:00"))
        insert(
            "muscle_volumes", "plan_id, muscle_group, weekly_sets, sets_per_session, status",
            (1, "Chest", 12, 4, "optimal"), (2, "Biceps", 16, 4, "optimal"))


@pytest.fixture(autouse=True)
def seeded(app):
    seed()


def rotate_generation():
    """What an erase does to the generation, committed from another connection."""
    with closing(sqlite3.connect(utils.config.DB_FILE)) as connection, connection:
        updated = connection.execute("UPDATE reset_generation SET generation = ?", (uuid4().hex,))
        assert updated.rowcount == 1


def assert_success(response):
    assert response.status_code == 200, response.text
    if response.is_json:
        body = response.get_json()
        assert body["ok"] is True, body  # Some refusals answer 200.
        return body.get("data")
    assert response.data
    return None


def delete_the_plan(**_path):
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM user_selection")
    return "deleted"


# --- The table is complete --------------------------------------------------------------


def misclassified(app: Flask) -> set[str]:
    """Routes that can write but are not listed above, and listed ones that do not exist."""
    registered = {
        f"{method} {rule.rule}"
        for rule in app.url_map.iter_rules()
        for method in (rule.methods or set()) - {"GET", "HEAD", "OPTIONS"}
    }
    return registered ^ ({write.key for write in WRITES} | {f"POST {rule}" for rule in READ_ONLY})


def test_every_route_that_can_write_is_listed(app):
    assert misclassified(app) == set()
    assert READ_ONLY_POSTS == set(READ_ONLY)
    assert Counter(write.method for write in WRITES) == {"POST": 37, "DELETE": 4, "PATCH": 1}
    assert len({write.key for write in WRITES}) == 42


# --- Requests that write ------------------------------------------------------------------


@each_write
def test_current_generation_writes(app, write):
    page = pinned_client(app)
    before = state()
    assert_success(write.send(page))
    after = state()
    changed = {name for name in before | after if before.get(name) != after.get(name)}
    assert f"table {write.table}" in changed


@each_write
def test_outdated_generation_is_refused_at_entry(raw_client, write):
    before = state()
    assert_refused(write.send(raw_client, {HEADER: uuid4().hex}), STALE)
    assert state() == before


@each_write
def test_erase_between_entry_and_write_is_refused(app, monkeypatch, write):
    """The view runs, so the entry check passed. Only the check at the write is left."""
    page = pinned_client(app)
    (endpoint,) = {
        rule.endpoint for rule in app.url_map.iter_rules()
        if rule.rule == write.rule and write.method in (rule.methods or ())
    }
    view = app.view_functions[endpoint]
    rotated = []

    def erased_meanwhile(**path):
        rotate_generation()
        rotated.append(state())
        return view(**path)

    monkeypatch.setitem(app.view_functions, endpoint, erased_meanwhile)
    response = write.send(page)

    assert len(rotated) == 1, response.text
    assert_refused(response, STALE)
    assert state() == rotated[0]


def erase_everything():
    with plan_action_transaction() as db:
        erase_user_data(db)


@each_write
def test_erase_between_entry_and_lookup_is_refused(app, monkeypatch, write):
    """A real erase, so the view's own lookup may find nothing and never reach a write."""
    page = pinned_client(app)
    (endpoint,) = {
        rule.endpoint for rule in app.url_map.iter_rules()
        if rule.rule == write.rule and write.method in (rule.methods or ())
    }
    view = app.view_functions[endpoint]
    erased = []

    def erased_meanwhile(**path):
        # In its own thread, like another request. Here it would count as this request's writes.
        with ThreadPoolExecutor(1) as other:
            other.submit(erase_everything).result(timeout=30)
        erased.append(state())
        return view(**path)

    monkeypatch.setitem(app.view_functions, endpoint, erased_meanwhile)
    response = write.send(page)

    assert len(erased) == 1, response.text
    assert_refused(response, STALE)
    assert state() == erased[0]


# --- Requests that only read --------------------------------------------------------------


@pytest.mark.parametrize("url, body", [*READ_ONLY.items(), PREVIEW])
def test_read_only_post_answers_without_a_header(raw_client, url, body):
    before = state()
    response = raw_client.post(url, json=body)
    data = assert_success(response)
    assert data or not response.is_json
    assert state() == before


@pytest.mark.parametrize("url, body", [("/filter_exercises", READ_ONLY["/filter_exercises"]), PREVIEW])
def test_read_only_request_cannot_write(app, raw_client, monkeypatch, url, body):
    for rule in (url, "/clear_workout_plan"):
        (endpoint,) = {found.endpoint for found in app.url_map.iter_rules() if found.rule == rule}
        monkeypatch.setitem(app.view_functions, endpoint, delete_the_plan)
    before = state()

    assert raw_client.post(url, json=body).status_code == 500

    assert state() == before
    # The same view does write where writes are allowed.
    assert pinned_client(app).post("/clear_workout_plan").text == "deleted"
    assert state() != before


# --- GET never writes ---------------------------------------------------------------------


def get_problems(app: Flask) -> dict[str, str]:
    """Request every GET rule as a page and as a script. Report a failure or a changed database."""
    client = app.test_client()
    problems = {}
    before = state()
    for rule in app.url_map.iter_rules():
        if "GET" not in (rule.methods or ()):
            continue
        url = re.sub(r"<(?:\w+:)?(\w+)>", lambda name: str(PATH_VALUES[name[1]]), rule.rule)
        for headers in ({}, XHR):
            response = client.get(url, query_string=QUERIES.get(rule.rule), headers=headers)
            if response.status_code != 200 or not response.data:
                problems[rule.rule] = f"answered {response.status_code}"
            after = state()
            if after != before:
                problems[rule.rule] = "changed the database"
                before = after
    return problems


def test_no_get_route_changes_the_database(app):
    assert get_problems(app) == {}


def test_the_checks_catch_a_writing_get_and_an_unlisted_route(app):
    from app import create_app

    doctored = create_app(config_overrides={"TESTING": True})
    doctored.add_url_rule("/scratch/<int:plan_id>", "scratch_get", delete_the_plan)
    doctored.add_url_rule("/scratch", "scratch_put", delete_the_plan, methods=["PUT"])

    assert get_problems(doctored) == {"/scratch/<int:plan_id>": "changed the database"}
    assert misclassified(doctored) == {"PUT /scratch"}
