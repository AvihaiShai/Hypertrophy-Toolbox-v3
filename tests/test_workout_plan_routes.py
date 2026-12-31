"""
Tests for routes/workout_plan.py

Covers exercise management, workout plan CRUD operations, 
superset handling, and plan generation with focus on:
- Data integrity (FK constraints, superset unlinking)
- Validation (invalid IDs, missing fields)
- Error responses (404, 400, 500)
"""
import json
import logging
import re
import sqlite3
from collections.abc import Callable
from concurrent.futures import Future
from threading import Event, Thread, current_thread
from time import sleep
from typing import TypeVar, overload

import pytest
from werkzeug.test import TestResponse

from tests.generation_client import pinned_client
import utils.plan_action_transaction as plan_action_transaction
from utils.database import DatabaseHandler, _DB_LOCK
from utils.program_backup import create_backup


_CursorT = TypeVar("_CursorT", bound=sqlite3.Cursor)

# A complete Add Exercise body. Sent as JSON it adds a row, so a rejected request
# that carries it proves the rejection and not the content kept the plan unchanged.
_VALID_ADD_BODY = (
    '{"routine": "Push", "exercise": "Bench Press", "sets": 3, '
    '"min_rep_range": 8, "max_rep_range": 12, "rir": 2, "weight": 80}'
)


class TestWorkoutPlanPage:
    """Tests for GET /workout_plan page rendering."""

    def test_workout_plan_page_loads(self, client, clean_db):
        """Page must render."""
        resp = client.get("/workout_plan")
        assert resp.status_code == 200

    @staticmethod
    def _default_weights(client):
        """The page's HTML and the parsed lookup of exceptional default weights (#1076)."""
        response = client.get("/workout_plan")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        # Ends at the first closing tag, as a browser would read it.
        blocks = re.findall(
            r'<script type="application/json" id="exercise-default-weights">(.*?)</script>', html, re.DOTALL,
        )
        assert len(blocks) == 1
        assert html.count('id="exercise-default-weights"') == 1
        return html, json.loads(blocks[0])

    def test_page_embeds_equipment_specific_default_weights(self, client, clean_db, exercise_factory):
        exercise_factory("Incline Push Up", equipment="Bodyweight")
        exercise_factory("Band Row", equipment="Band")
        exercise_factory("TRX Row", equipment="Trx")
        exercise_factory("Band Hip Thrust", equipment="Recovery")
        exercise_factory("Vitruvian Bench Press", equipment="Vitruvian")
        exercise_factory("Barbell Squat", equipment="Barbell")

        _, lookup = self._default_weights(client)

        assert lookup == {
            "Incline Push Up": {"weight": 0.0, "hint": "added_load"},
            "Band Row": {"weight": 0.0, "hint": "band_resistance"},
            "TRX Row": {"weight": 0.0},
            "Band Hip Thrust": {"weight": 0.0},
        }

    def test_default_weights_block_is_an_empty_object_without_equipment_specific_defaults(
        self, client, clean_db, exercise_factory,
    ):
        exercise_factory("Barbell Squat", equipment="Barbell")

        _, lookup = self._default_weights(client)

        assert lookup == {}

    def test_default_weights_block_keeps_unusual_names_and_cannot_be_closed_by_one(
        self, client, clean_db, exercise_factory,
    ):
        exercise_factory("constructor", equipment="Bodyweight")
        plain_html, plain = self._default_weights(client)
        assert set(plain) == {"constructor"}

        hostile = """</script><script>alert("x")</script> & 'q'"""
        exercise_factory(hostile, equipment="Bodyweight")
        html, lookup = self._default_weights(client)

        assert set(lookup) == {"constructor", hostile}
        assert lookup[hostile] == {"weight": 0.0, "hint": "added_load"}
        for tag in ("<script", "</script>"):
            assert html.count(tag) == plain_html.count(tag), "the name adds no script element to the page"

    def test_page_renders_without_default_weights_when_the_lookup_cannot_be_read(
        self, client, clean_db, exercise_factory, monkeypatch,
    ):
        exercise_factory("Incline Push Up", equipment="Bodyweight")

        def unavailable(*_args, **_kwargs):
            raise sqlite3.OperationalError("injected lookup failure")

        monkeypatch.setattr("utils.profile_estimator.DatabaseHandler", unavailable)

        html, lookup = self._default_weights(client)

        assert lookup == {}
        assert '<option value="Incline Push Up">' in html

    def test_added_load_hint_starts_hidden_and_undescribed(self, client, clean_db):
        """A hidden aria-describedby target is still announced, so the page adds the reference itself."""
        html, _ = self._default_weights(client)

        label = re.search(r'<label for="weight".*?</label>', html, re.DOTALL)
        assert label
        hint = re.search(r'<small id="weight-load-hint"[^>]*>(.*?)</small>', label.group(), re.DOTALL)
        assert hint and hint.group(1).strip() == "(added load)"
        assert re.search(r"\shidden[\s>]", hint.group())
        weight = re.search(r'<input [^>]*id="weight"[^>]*>', html)
        assert weight and "aria-describedby" not in weight.group()


class TestAddExercise:
    """Tests for POST /add_exercise endpoint."""

    @pytest.mark.parametrize("legacy", [False, True], ids=["ordered", "legacy"])
    @pytest.mark.parametrize("with_peers", [False, True], ids=["first", "existing"])
    def test_add_exercise_returns_inserted_row_id(
        self, client, clean_db, exercise_factory, workout_plan_factory, legacy, with_peers,
    ):
        exercise = exercise_factory("Bench Press")
        peers = []
        if with_peers:
            peers.append(workout_plan_factory(exercise_name=exercise_factory("Dips"), routine="Push"))
        workout_plan_factory(exercise_name=exercise, routine="Other")
        if with_peers:
            peers.append(workout_plan_factory(exercise_name=exercise_factory("Shoulder Press"), routine="Push"))
        if legacy:
            clean_db.execute_query("ALTER TABLE user_selection DROP COLUMN exercise_order")
        payload = {
            "routine": "Push", "exercise": exercise, "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "weight": 80,
        }

        response = client.post("/add_exercise", json=payload)
        assert response.status_code == 200
        body = response.get_json()
        assert body["ok"] is True
        assert body["message"] == "Exercise added successfully"
        saved = clean_db.fetch_one(
            "SELECT id FROM user_selection WHERE routine = ? AND exercise = ?", ("Push", exercise),
        )
        assert saved is not None
        assert type(body["data"]["id"]) is int
        assert body["data"]["id"] == saved["id"]
        assert body["data"]["peer_ids"] == peers
        assert all(type(row_id) is int for row_id in body["data"]["peer_ids"])

        duplicate = client.post("/add_exercise", json=payload)
        assert duplicate.status_code == 400
        error = duplicate.get_json()
        assert error["error"]["code"] == "VALIDATION_ERROR"
        assert "id" not in (error.get("data") or {})
        assert "peer_ids" not in (error.get("data") or {})

    @pytest.mark.parametrize("legacy", [False, True], ids=["ordered", "legacy"])
    def test_add_exercise_rolls_back_if_peer_lookup_fails(
        self, client, clean_db, exercise_factory, monkeypatch, legacy,
    ):
        from utils.database import DatabaseHandler

        exercise = exercise_factory("Bench Press")
        if legacy:
            clean_db.execute_query("ALTER TABLE user_selection DROP COLUMN exercise_order")
        fetch_all = DatabaseHandler.fetch_all
        inserted = []

        def fail_peer_lookup(db, query, params=None):
            if "from user_selection" in " ".join(query.lower().split()):
                inserted.append(db.fetch_one("SELECT id FROM user_selection WHERE exercise = ?", (exercise,)))
                raise RuntimeError("peer lookup failed")
            return fetch_all(db, query, params)

        monkeypatch.setattr(DatabaseHandler, "fetch_all", fail_peer_lookup)
        response = client.post("/add_exercise", json={
            "routine": "Push", "exercise": exercise, "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "weight": 80,
        })
        assert len(inserted) == 1 and inserted[0] is not None
        assert response.status_code == 500
        error = response.get_json()
        assert error["error"]["code"] == "INTERNAL_ERROR"
        assert not {"id", "peer_ids"}.intersection(error.get("data") or {})
        assert clean_db.fetch_one("SELECT id FROM user_selection WHERE exercise = ?", (exercise,)) is None

    def test_add_exercise_success(self, client, clean_db, exercise_factory):
        """Should add exercise to workout plan."""
        exercise_factory("Bench Press")
        
        resp = client.post("/add_exercise", json={
            "routine": "Push",
            "exercise": "Bench Press",
            "sets": 3,
            "min_rep_range": 8,
            "max_rep_range": 12,
            "rir": 2,
            "weight": 80.0
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True

    def test_add_exercise_no_data(self, client, clean_db):
        """Should return error when no data provided."""
        resp = client.post("/add_exercise", json={})
        assert resp.status_code == 400

    def test_add_exercise_invalid_json(self, client, clean_db):
        """Should return 400 for invalid JSON."""
        resp = client.post("/add_exercise", 
                          data="not json",
                          content_type="application/json")
        assert resp.status_code == 400

    @pytest.mark.parametrize("body,content_type,status,code,message", [
        # Issue #1043, row 1: a body that is not sent as JSON.
        pytest.param("plain text", "text/plain", 415, "UNSUPPORTED_MEDIA_TYPE",
                     "Content-Type must be application/json", id="text-plain"),
        pytest.param(_VALID_ADD_BODY, "text/plain", 415, "UNSUPPORTED_MEDIA_TYPE",
                     "Content-Type must be application/json", id="text-plain-valid-json"),
        pytest.param("", None, 415, "UNSUPPORTED_MEDIA_TYPE",
                     "Content-Type must be application/json", id="no-content-type"),
        # Row 2: JSON that is not an object.
        pytest.param("[1]", "application/json", 400, "VALIDATION_ERROR",
                     "Request data must be a JSON object", id="json-array"),
        pytest.param('"x"', "application/json", 400, "VALIDATION_ERROR",
                     "Request data must be a JSON object", id="json-string"),
        pytest.param("5", "application/json", 400, "VALIDATION_ERROR",
                     "Request data must be a JSON object", id="json-number"),
        pytest.param("true", "application/json", 400, "VALIDATION_ERROR",
                     "Request data must be a JSON object", id="json-true"),
        pytest.param(f"[{_VALID_ADD_BODY}]", "application/json", 400, "VALIDATION_ERROR",
                     "Request data must be a JSON object", id="json-array-of-valid-object"),
        # Rows 3 and 4, and the empty values beside them: unchanged.
        pytest.param("{bad", "application/json", 400, "VALIDATION_ERROR",
                     "Invalid JSON data", id="malformed-json"),
        pytest.param("{}", "application/json", 400, "VALIDATION_ERROR",
                     "No data provided", id="empty-object"),
        pytest.param("[]", "application/json", 400, "VALIDATION_ERROR",
                     "No data provided", id="empty-array"),
        pytest.param("null", "application/json", 400, "VALIDATION_ERROR",
                     "No data provided", id="json-null"),
    ])
    def test_add_exercise_rejects_invalid_body_without_writing(
        self, client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
        body, content_type, status, code, message,
    ):
        """An invalid body gets a client error in the standard envelope and writes nothing."""
        exercise_factory("Bench Press")
        workout_plan_factory(exercise_name=exercise_factory("Dips"), routine="Push")
        before = clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id")
        assert len(before) == 1

        writes = []
        execute_query = DatabaseHandler.execute_query

        def record_write(db, query, *args, **kwargs):
            writes.append(query)
            return execute_query(db, query, *args, **kwargs)

        monkeypatch.setattr(DatabaseHandler, "execute_query", record_write)
        response = client.post("/add_exercise", data=body, content_type=content_type)
        monkeypatch.undo()

        assert response.status_code == status
        payload = response.get_json()
        assert set(payload) == {"ok", "status", "message", "error"}
        assert payload["ok"] is False and payload["status"] == "error"
        assert payload["message"] == message
        assert payload["error"]["code"] == code
        assert payload["error"]["message"] == message
        assert isinstance(payload["error"]["requestId"], str)
        assert writes == []
        assert clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id") == before

        # Control: the same plan accepts the valid body once it is sent as JSON.
        accepted = client.post("/add_exercise", data=_VALID_ADD_BODY, content_type="application/json")
        assert accepted.status_code == 200
        assert len(clean_db.fetch_all("SELECT id FROM user_selection")) == 2

    def test_add_exercise_with_rpe(self, client, clean_db, exercise_factory):
        """Should add exercise with RPE field."""
        exercise_factory("Squat")
        
        resp = client.post("/add_exercise", json={
            "routine": "Legs",
            "exercise": "Squat",
            "sets": 4,
            "min_rep_range": 6,
            "max_rep_range": 8,
            "rir": None,
            "rpe": 8.0,
            "weight": 100.0
        })
        assert resp.status_code == 200
        assert clean_db.fetch_one("SELECT rir, rpe FROM user_selection") == {"rir": 2, "rpe": 8}

    def test_add_exercise_weight_zero_accepted(self, client, clean_db, exercise_factory):
        """weight=0 is valid for bodyweight/assisted exercises."""
        exercise_factory("Pull Up")

        resp = client.post("/add_exercise", json={
            "routine": "Pull",
            "exercise": "Pull Up",
            "sets": 3,
            "min_rep_range": 8,
            "max_rep_range": 12,
            "rir": 2,
            "weight": 0
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True

    def test_add_exercise_weight_absent_rejected(self, client, clean_db, exercise_factory):
        """A missing weight key (None) is still rejected as a required field."""
        exercise_factory("Bench Press")

        resp = client.post("/add_exercise", json={
            "routine": "Push",
            "exercise": "Bench Press",
            "sets": 3,
            "min_rep_range": 8,
            "max_rep_range": 12,
            "rir": 2
            # weight intentionally omitted
        })
        assert resp.status_code == 400
        data = resp.get_json()
        assert data["ok"] is False
        assert data["error"]["code"] == "VALIDATION_ERROR"
        assert data["message"] == 'Error: Missing required fields.'
        assert data["error"]["message"] == data["message"]

    def test_add_exercise_duplicate_returns_400(self, client, clean_db, exercise_factory):
        """Duplicate exercise in same routine should return validation error."""
        exercise_factory("Bench Press")

        first = client.post("/add_exercise", json={
            "routine": "Push",
            "exercise": "Bench Press",
            "sets": 3,
            "min_rep_range": 8,
            "max_rep_range": 12,
            "rir": 2,
            "weight": 80.0
        })
        assert first.status_code == 200

        duplicate = client.post("/add_exercise", json={
            "routine": "Push",
            "exercise": "Bench Press",
            "sets": 4,
            "min_rep_range": 6,
            "max_rep_range": 10,
            "rir": 3,
            "weight": 82.5
        })
        assert duplicate.status_code == 400
        payload = duplicate.get_json()
        assert payload["ok"] is False
        assert payload["error"]["code"] == "VALIDATION_ERROR"
        assert payload["message"] == 'Exercise already exists in this routine.'
        assert payload["error"]["message"] == payload["message"]

    @pytest.mark.parametrize("weight", [0, 1000])
    def test_add_exercise_accepts_weight_boundaries(
        self, client, clean_db, exercise_factory, weight
    ):
        exercise_factory("Boundary Press")
        resp = client.post("/add_exercise", json={
            "routine": "Push", "exercise": "Boundary Press", "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "weight": weight,
        })
        assert resp.status_code == 200
        assert resp.get_json()["ok"] is True

    @pytest.mark.parametrize("weight", [-0.01, 1000.01])
    def test_add_exercise_rejects_weight_outside_boundaries(
        self, client, clean_db, exercise_factory, weight
    ):
        exercise_factory("Boundary Press")
        resp = client.post("/add_exercise", json={
            "routine": "Push", "exercise": "Boundary Press", "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "weight": weight,
        })
        assert resp.status_code == 400
        assert resp.get_json()["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.parametrize("rir", [0, 10])
    def test_add_exercise_accepts_rir_boundaries(
        self, client, clean_db, exercise_factory, rir
    ):
        exercise_factory("Boundary Press")
        resp = client.post("/add_exercise", json={
            "routine": "Push", "exercise": "Boundary Press", "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": rir, "weight": 100,
        })
        assert resp.status_code == 200

    @pytest.mark.parametrize("rir", [-0.01, 10.01])
    def test_add_exercise_rejects_rir_outside_boundaries(
        self, client, clean_db, exercise_factory, rir
    ):
        exercise_factory("Boundary Press")
        resp = client.post("/add_exercise", json={
            "routine": "Push", "exercise": "Boundary Press", "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": rir, "weight": 100,
        })
        assert resp.status_code == 400

    @pytest.mark.parametrize(
        ("minimum", "maximum", "expected_status"),
        [(8, 8, 200), (9, 8, 400)],
    )
    def test_add_exercise_enforces_rep_range_order(
        self, client, clean_db, exercise_factory, minimum, maximum, expected_status
    ):
        exercise_factory("Boundary Press")
        resp = client.post("/add_exercise", json={
            "routine": "Push", "exercise": "Boundary Press", "sets": 3,
            "min_rep_range": minimum, "max_rep_range": maximum,
            "rir": 2, "weight": 100,
        })
        assert resp.status_code == expected_status


class TestGetWorkoutPlan:
    """Tests for GET /get_workout_plan endpoint."""

    def test_get_workout_plan_empty(self, client, clean_db):
        """Should return empty array when no exercises."""
        resp = client.get("/get_workout_plan")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert data["data"] == []

    def test_get_workout_plan_with_exercises(self, client, clean_db, workout_plan_fixture):
        """Should return exercises in workout plan."""
        resp = client.get("/get_workout_plan")
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data["data"]) >= 1

    def test_get_workout_plan_uses_media_path_fallback_from_mapping(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """Plan rows should get a thumbnail path even before DB mapping is applied."""
        exercise_factory("Seated Leg Curl")
        workout_plan_factory(exercise_name="Seated Leg Curl")

        resp = client.get("/get_workout_plan")
        assert resp.status_code == 200
        data = resp.get_json()
        target = next(row for row in data["data"] if row["exercise"] == "Seated Leg Curl")
        assert target["media_path"] == "Seated_Leg_Curl/0.jpg"

    def test_get_workout_plan_media_path_manual_override_for_plan_rows(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """Fallback covers common Plan rows whose CSV entry is blank/rejected."""
        exercise_factory("Machine Assisted Neutral Chin Up")
        workout_plan_factory(exercise_name="Machine Assisted Neutral Chin Up")

        resp = client.get("/get_workout_plan")
        assert resp.status_code == 200
        data = resp.get_json()
        target = next(
            row for row in data["data"] if row["exercise"] == "Machine Assisted Neutral Chin Up"
        )
        assert target["media_path"] == "Chin-Up/0.jpg"

    @pytest.mark.parametrize(
        ("exercise_name", "expected_media_path"),
        [
            ("Dumbbell Weighted Dip - Chest focused.", "Dips_-_Chest_Version/0.jpg"),
            ("Dumbbell Decline Skullcrusher", "EZ-Bar_Skullcrusher/0.jpg"),
            ("Machine Assisted Chin Up", "Chin-Up/0.jpg"),
            ("Cable Belt Calf Raise", "Standing_Calf_Raises/0.jpg"),
            ("Dumbbell Neutral Overhead Press", "Dumbbell_Shoulder_Press/0.jpg"),
            ("Cable Straight Back Seated Row", "Seated_Cable_Rows/0.jpg"),
            ("Dumbbell Heels Elevated Hip Thrust", "Barbell_Hip_Thrust/0.jpg"),
            ("Barbell 45 degrees Hyperextension", "Hyperextensions_Back_Extensions/0.jpg"),
            ("Cable Seated Leg Extension", "Leg_Extensions/0.jpg"),
            ("Dumbbell Upright Shoulder External Rotation with support", "External_Rotation/0.jpg"),
            ("Barbell Side Step Up - Quadriceps focused", "Barbell_Step_Ups/0.jpg"),
        ],
    )
    def test_get_workout_plan_media_path_covers_close_name_fallbacks(
        self,
        client,
        clean_db,
        exercise_factory,
        workout_plan_factory,
        exercise_name,
        expected_media_path,
    ):
        """Close exercise names still get a representative local reference image."""
        exercise_factory(exercise_name)
        workout_plan_factory(exercise_name=exercise_name)

        resp = client.get("/get_workout_plan")
        assert resp.status_code == 200
        data = resp.get_json()
        target = next(row for row in data["data"] if row["exercise"] == exercise_name)
        assert target["media_path"] == expected_media_path


class TestRemoveExercise:
    """Tests for POST /remove_exercise endpoint."""

    def test_remove_exercise_success(self, client, clean_db, workout_plan_fixture):
        """Should remove exercise from workout plan."""
        resp = client.post("/remove_exercise", json={
            "id": workout_plan_fixture["id"]
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True

    def test_remove_exercise_no_data(self, client, clean_db):
        """Should return error when no data provided."""
        resp = client.post("/remove_exercise", json={})
        assert resp.status_code == 400

    def test_remove_exercise_not_found(self, client, clean_db):
        """Should return 404 for non-existent exercise."""
        resp = client.post("/remove_exercise", json={"id": 99999})
        assert resp.status_code == 404

    def test_remove_exercise_invalid_id(self, client, clean_db):
        """Should return 400 for invalid ID format."""
        resp = client.post("/remove_exercise", json={"id": "abc"})
        assert resp.status_code == 400

    def test_remove_exercise_cascades_workout_log(self, client, clean_db, workout_plan_fixture):
        """Removing exercise should cascade delete related workout logs."""
        from utils.database import DatabaseHandler
        
        # Create a workout log entry for this exercise
        with DatabaseHandler() as db:
            db.execute_query("""
                INSERT INTO workout_log (
                    routine, exercise, planned_sets, workout_plan_id, created_at
                ) VALUES (?, ?, ?, ?, datetime('now'))
            """, ("Push", workout_plan_fixture["exercise"], 3, workout_plan_fixture["id"]))
        
        # Remove the exercise
        resp = client.post("/remove_exercise", json={
            "id": workout_plan_fixture["id"]
        })
        assert resp.status_code == 200
        
        # Verify workout log was also deleted
        with DatabaseHandler() as db:
            log = db.fetch_one(
                "SELECT * FROM workout_log WHERE workout_plan_id = ?",
                (workout_plan_fixture["id"],)
            )
            assert log is None


class TestRemoveExerciseWithSuperset:
    """Tests for superset unlinking when removing exercise."""

    def test_remove_supersetted_exercise_unlinks_partner(
        self, client, clean_db, superset_pair_fixture
    ):
        """Removing one exercise from superset should unlink the other."""
        from utils.database import DatabaseHandler
        
        exercise_a, exercise_b = superset_pair_fixture
        
        # Remove exercise A
        resp = client.post("/remove_exercise", json={"id": exercise_a["id"]})
        assert resp.status_code == 200
        
        # Verify exercise B's superset_group is now NULL
        with DatabaseHandler() as db:
            remaining = db.fetch_one(
                "SELECT superset_group FROM user_selection WHERE id = ?",
                (exercise_b["id"],)
            )
            assert remaining is not None
            assert remaining["superset_group"] is None


class TestClearWorkoutPlan:
    """Tests for POST /clear_workout_plan endpoint."""

    headers = {"X-Request-ID": "req_atomic_clear"}
    success_body = (
        b'{"message":"Workout plan cleared successfully","ok":true,'
        b'"requestId":"req_atomic_clear","status":"success"}\n'
    )
    success_log = "Workout plan cleared - all exercises removed"

    @pytest.fixture
    def populated_plan(self, exercise_factory, workout_plan_factory, workout_log_factory):
        first = workout_plan_factory(exercise_name=exercise_factory("Atomic Clear Press"))
        second = workout_plan_factory(exercise_name=exercise_factory("Atomic Clear Row"))
        workout_log_factory(plan_id=first)
        workout_log_factory(plan_id=second)
        workout_log_factory(plan_id=first, workout_plan_id=None)
        before = self._snapshot()
        assert [row["workout_plan_id"] for row in before["workout_log"]] == [first, second, None]
        return before

    @staticmethod
    def _snapshot():
        with DatabaseHandler() as db:
            return {
                "user_selection": db.fetch_all("SELECT * FROM user_selection ORDER BY id"),
                "workout_log": db.fetch_all("SELECT * FROM workout_log ORDER BY id"),
            }

    @staticmethod
    def _after_clear(before):
        return {
            "user_selection": [],
            "workout_log": [row for row in before["workout_log"] if row["workout_plan_id"] is None],
        }

    def _assert_success(self, response):
        assert response.status_code == 200
        assert response.content_type == "application/json"
        assert response.data == self.success_body

    def _assert_failure(self, response):
        assert response.status_code == 500
        assert response.get_json() == {
            "ok": False,
            "status": "error",
            "message": "Unable to clear workout plan",
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Unable to clear workout plan",
                "requestId": self.headers["X-Request-ID"],
            },
        }

    def test_clear_workout_plan_empty(self, client, clean_db):
        """Should handle clearing empty workout plan."""
        self._assert_success(client.post("/clear_workout_plan", headers=self.headers))

    def test_clear_workout_plan_with_exercises(self, client, populated_plan):
        self._assert_success(client.post("/clear_workout_plan", headers=self.headers))
        assert self._snapshot() == self._after_clear(populated_plan)
        assert client.get("/get_workout_plan").get_json()["data"] == []

    def test_clear_workout_plan_rolls_back_linked_logs_on_late_failure(
        self, client, clean_db, populated_plan, caplog,
    ):
        fault = "clear failed after linked log delete"
        clean_db.execute_query(f"""
            CREATE TRIGGER fail_clear_plan BEFORE DELETE ON user_selection
            WHEN NOT EXISTS (
                SELECT 1 FROM workout_log
                WHERE workout_plan_id IN (SELECT id FROM user_selection)
            )
            BEGIN SELECT RAISE(ABORT, '{fault}'); END
        """)

        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            self._assert_failure(client.post("/clear_workout_plan", headers=self.headers))
        assert any(
            record.exc_info
            and isinstance(record.exc_info[1], sqlite3.IntegrityError)
            and str(record.exc_info[1]) == fault
            for record in caplog.records
        )
        assert self._snapshot() == populated_plan
        assert self.success_log not in caplog.messages

        clean_db.execute_query("DROP TRIGGER fail_clear_plan")
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            self._assert_success(client.post("/clear_workout_plan", headers=self.headers))
        assert self._snapshot() == self._after_clear(populated_plan)
        assert caplog.messages.count(self.success_log) == 1

    def test_clear_workout_plan_rolls_back_on_commit_failure(
        self, client, clean_db, populated_plan, caplog,
    ):
        # The trigger's insert succeeds during DELETE. Its deferred FK is checked at COMMIT.
        clean_db.execute_query("""
            CREATE TABLE fail_clear_commit (
                missing_plan_id INTEGER REFERENCES user_selection(id) DEFERRABLE INITIALLY DEFERRED
            )
        """)
        clean_db.execute_query("""
            CREATE TRIGGER defer_clear_failure AFTER DELETE ON user_selection
            BEGIN INSERT INTO fail_clear_commit (missing_plan_id) VALUES (OLD.id); END
        """)
        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            self._assert_failure(client.post("/clear_workout_plan", headers=self.headers))
        assert any(
            record.exc_info
            and isinstance(record.exc_info[1], sqlite3.IntegrityError)
            and record.exc_info[1].sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY
            for record in caplog.records
        )
        assert self._snapshot() == populated_plan
        assert self.success_log not in caplog.messages
        with DatabaseHandler() as db:
            assert db.fetch_all("SELECT * FROM fail_clear_commit") == []

        clean_db.execute_query("DROP TRIGGER defer_clear_failure")
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            self._assert_success(client.post("/clear_workout_plan", headers=self.headers))
        assert self._snapshot() == self._after_clear(populated_plan)
        assert caplog.messages.count(self.success_log) == 1

    @staticmethod
    def _observe_reservations(monkeypatch, observe, *, timeout_ms):
        """Wrap the real SQLite reservation, including calls through the handler cursor."""
        connect = sqlite3.connect

        class ObservedCursor(sqlite3.Cursor):
            def execute(self, sql, parameters=()):
                statement = super().execute
                if sql.strip().rstrip(";").upper() == "BEGIN IMMEDIATE":
                    return observe(self.connection, lambda: statement(sql, parameters))
                return statement(sql, parameters)

        class ObservedConnection(sqlite3.Connection):
            @overload
            def cursor(self, factory: None = None) -> sqlite3.Cursor: ...

            @overload
            def cursor(self, factory: Callable[[sqlite3.Connection], _CursorT]) -> _CursorT: ...

            def cursor(
                self, factory: Callable[[sqlite3.Connection], _CursorT] | None = None
            ) -> sqlite3.Cursor:
                if factory is None:
                    return super().cursor(ObservedCursor)
                return super().cursor(factory)

            def execute(self, sql, parameters=()):
                statement = super().execute
                if sql.strip().rstrip(";").upper() == "BEGIN IMMEDIATE":
                    return observe(self, lambda: statement(sql, parameters))
                return statement(sql, parameters)

        def connect_observed(*args, **kwargs):
            return connect(*args, **kwargs, factory=ObservedConnection)

        original_init = DatabaseHandler.__init__

        def init(db, *args, **kwargs):
            original_init(db, *args, **kwargs)
            db.connection.execute(f"PRAGMA busy_timeout = {timeout_ms}")

        monkeypatch.setattr(sqlite3, "connect", connect_observed)
        monkeypatch.setattr(DatabaseHandler, "__init__", init)

    @staticmethod
    def _observe_delete_timeouts(monkeypatch: pytest.MonkeyPatch) -> list[int]:
        timeouts: list[int] = []
        execute = DatabaseHandler.execute_query

        def observe_delete(db, sql, params=None, *, commit=True):
            if sql.lstrip().upper().startswith("DELETE FROM"):
                timeouts.append(db.connection.execute("PRAGMA busy_timeout").fetchone()[0])
            return execute(db, sql, params, commit=commit)

        monkeypatch.setattr(DatabaseHandler, "execute_query", observe_delete)
        return timeouts

    def test_clear_reservation_deadline_expires_before_first_mutation(
        self, app, clean_db, populated_plan, monkeypatch, caplog,
    ):
        busy_attempts: list[int] = []
        timeout_ms = 150
        now = 0.0

        def advance_clock(seconds: float) -> None:
            nonlocal now
            now += seconds
            sleep(0)

        monkeypatch.setattr(plan_action_transaction, "monotonic", lambda: now)
        monkeypatch.setattr(plan_action_transaction, "sleep", advance_clock)

        def observe(
            connection: sqlite3.Connection, reserve: Callable[[], sqlite3.Cursor],
        ) -> sqlite3.Cursor:
            assert connection is not clean_db.connection
            try:
                return reserve()
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                    busy_attempts.append(connection.execute("PRAGMA busy_timeout").fetchone()[0])
                raise

        self._observe_reservations(monkeypatch, observe, timeout_ms=timeout_ms)
        mutations = self._observe_delete_timeouts(monkeypatch)
        result: Future[TestResponse] = Future()

        clearing = pinned_client(app)

        def clear_while_busy() -> None:
            try:
                result.set_result(clearing.post("/clear_workout_plan", headers=self.headers))
            except BaseException as exc:
                result.set_exception(exc)

        thread = Thread(target=clear_while_busy, daemon=True)
        clean_db.connection.execute("BEGIN IMMEDIATE")
        try:
            with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
                thread.start()
                response = result.result(timeout=5)
            self._assert_failure(response)
            assert self._snapshot() == populated_plan
            assert mutations == [], "Plan mutations must wait until the writer slot is reserved"
            assert len(busy_attempts) >= 2
            assert set(busy_attempts) == {0}
            assert now >= timeout_ms / 1000
            assert any(
                record.exc_info
                and isinstance(record.exc_info[1], sqlite3.OperationalError)
                and record.exc_info[1].sqlite_errorcode == sqlite3.SQLITE_BUSY
                for record in caplog.records
            )
            assert self.success_log not in caplog.messages
        finally:
            clean_db.connection.rollback()
            if thread.ident is not None:
                thread.join(5)
            assert not thread.is_alive(), "Clear Plan did not finish after releasing the writer slot"

        self._assert_success(clearing.post("/clear_workout_plan", headers=self.headers))
        assert self._snapshot() == self._after_clear(populated_plan)
        assert mutations == [timeout_ms, timeout_ms]

    def test_clear_deadline_expires_during_first_process_lock_acquisition(
        self, client, populated_plan, monkeypatch, caplog,
    ):
        timeout_ms = 150
        wait_seconds = 5
        now = 0.0
        lock_held = Event()
        release_lock = Event()

        def hold_lock_through_expiry() -> None:
            nonlocal now
            if _DB_LOCK.acquire(timeout=wait_seconds):
                try:
                    lock_held.set()
                    if release_lock.wait(wait_seconds):
                        now = 2 * timeout_ms / 1000
                finally:
                    _DB_LOCK.release()

        holder = Thread(target=hold_lock_through_expiry, daemon=True)

        class ExpiringLock:
            def acquire(self, *, timeout: float) -> bool:
                if holder.ident is not None:
                    return _DB_LOCK.acquire(timeout=timeout)

                # Start the holder after the request opens its SQLite connection.
                holder.start()
                try:
                    assert lock_held.wait(wait_seconds), "Holder did not take the process lock"
                    if _DB_LOCK.acquire(blocking=False):
                        _DB_LOCK.release()
                        pytest.fail("Clear Plan did not contend for the process lock")
                finally:
                    release_lock.set()
                    holder.join(wait_seconds)
                assert not holder.is_alive(), "Holder did not release the process lock"
                assert 0 < timeout < now
                assert _DB_LOCK.acquire(timeout=timeout), "First process lock acquisition failed"
                return True

            def release(self) -> None:
                _DB_LOCK.release()

        reservations: list[sqlite3.Connection] = []

        def observe(
            connection: sqlite3.Connection, reserve: Callable[[], sqlite3.Cursor],
        ) -> sqlite3.Cursor:
            reservations.append(connection)
            return reserve()

        self._observe_reservations(monkeypatch, observe, timeout_ms=timeout_ms)
        mutations = self._observe_delete_timeouts(monkeypatch)
        monkeypatch.setattr(plan_action_transaction, "monotonic", lambda: now)
        monkeypatch.setattr(plan_action_transaction, "_DB_LOCK", ExpiringLock())

        with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
            response = client.post("/clear_workout_plan", headers=self.headers)
        self._assert_failure(response)
        assert any(
            record.exc_info and isinstance(record.exc_info[1], TimeoutError)
            for record in caplog.records
        )
        assert self.success_log not in caplog.messages
        assert reservations == []
        assert mutations == []
        assert self._snapshot() == populated_plan

        self._assert_success(client.post("/clear_workout_plan", headers=self.headers))
        assert self._snapshot() == self._after_clear(populated_plan)

    def test_clear_allows_backup_holding_writer_slot_to_finish(
        self, app, populated_plan, monkeypatch,
    ):
        wait_seconds = 5
        backup_reserved = Event()
        clear_attempted = Event()
        clear_busy = Event()
        backup_wrote_after_busy = Event()
        connections = {}

        def observe(connection, reserve):
            if current_thread() is backup_thread:
                result = reserve()
                connections["backup"] = connection
                backup_reserved.set()
                assert clear_attempted.wait(wait_seconds), "Clear Plan never attempted reservation"
                return result
            connections["clear"] = connection
            clear_attempted.set()
            try:
                return reserve()
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                    clear_busy.set()
                raise

        self._observe_reservations(monkeypatch, observe, timeout_ms=750)
        execute = DatabaseHandler.execute_query

        def observe_write(db, sql, params=None, *, commit=True):
            statement = sql.strip().upper()
            if statement.startswith("INSERT INTO PROGRAM_BACKUPS"):
                # Backup has the SQLite reservation and needs this same lock to write.
                with _DB_LOCK:
                    if clear_busy.is_set():
                        backup_wrote_after_busy.set()
                    return execute(db, sql, params, commit=commit)
            if statement.startswith("DELETE FROM WORKOUT_LOG"):
                # The original code reaches a write without a reservation. Let backup
                # finish in that path so the missing reservation fails the assertion.
                clear_attempted.set()
            return execute(db, sql, params, commit=commit)

        monkeypatch.setattr(DatabaseHandler, "execute_query", observe_write)
        backup, clear = Future(), Future()

        def run(result, action):
            try:
                result.set_result(action())
            except BaseException as exc:
                result.set_exception(exc)

        backup_thread = Thread(
            target=run, args=(backup, lambda: create_backup("Before Clear Plan")), daemon=True,
        )
        clearing = pinned_client(app)
        clear_thread = Thread(
            target=run,
            args=(clear, lambda: clearing.post("/clear_workout_plan", headers=self.headers)),
            daemon=True,
        )
        backup_thread.start()
        try:
            assert backup_reserved.wait(wait_seconds), "Backup did not reserve the writer slot"
            clear_thread.start()
            response = clear.result(timeout=wait_seconds)
            backup_result = backup.result(timeout=wait_seconds)
        finally:
            clear_attempted.set()
            if clear_thread.ident is not None:
                clear_thread.join(wait_seconds)
            backup_thread.join(wait_seconds)
            assert not clear_thread.is_alive() and not backup_thread.is_alive()

        assert clear_busy.is_set(), "Clear Plan did not encounter backup's SQLite writer reservation"
        assert connections["backup"] is not connections["clear"]
        self._assert_success(response)
        assert backup_wrote_after_busy.is_set(), "Backup could not write after Clear Plan hit SQLITE_BUSY"
        assert backup_result["item_count"] == len(populated_plan["user_selection"])
        with DatabaseHandler() as db:
            columns = (
                "routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight, "
                "exercise_order, superset_group, execution_style, time_cap_seconds, "
                "emom_interval_seconds, emom_rounds"
            )
            items = db.fetch_all(
                f"SELECT {columns} FROM program_backup_items WHERE backup_id = ? ORDER BY id",
                (backup_result["id"],),
            )
        assert items == [
            {key: row[key] for key in columns.split(", ")} for row in populated_plan["user_selection"]
        ]
        assert self._snapshot() == self._after_clear(populated_plan)

    def test_clear_releases_process_lock_before_handler_cleanup(
        self, client, populated_plan, monkeypatch,
    ):
        close = DatabaseHandler.close
        observations = []
        opened_by = None

        def probe_lock():
            acquired = _DB_LOCK.acquire(blocking=False)
            if acquired:
                _DB_LOCK.release()
            observations.append((opened_by, acquired))

        def observe_close(db):
            nonlocal opened_by
            # Before the route, the request hook reads the generation on its own handler (#1029).
            opened_by = "generation read" if db._migration else "route"
            thread = Thread(target=probe_lock, daemon=True)
            thread.start()
            thread.join(5)
            assert not thread.is_alive(), "Lock probe did not complete before checkpoint and close"
            return close(db)

        with monkeypatch.context() as patch:
            patch.setattr(DatabaseHandler, "close", observe_close)
            self._assert_success(client.post("/clear_workout_plan", headers=self.headers))
        assert observations == [("generation read", True), ("route", True)]
        assert self._snapshot() == self._after_clear(populated_plan)


class TestGetExerciseInfo:
    """Tests for GET /get_exercise_info/<name> endpoint."""

    def test_get_exercise_info_success(self, client, clean_db, exercise_factory):
        """Should return exercise information."""
        exercise_factory("Deadlift")
        
        resp = client.get("/get_exercise_info/Deadlift")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True

    def test_get_exercise_info_not_found(self, client, clean_db):
        """Should return 404 for non-existent exercise."""
        resp = client.get("/get_exercise_info/NonExistentExercise")
        assert resp.status_code == 404


class TestAddExerciseDropdownCatalog:
    """The Add-exercise dropdown's unfiltered catalog: ``GET /get_all_exercises`` (#888 D2).

    The request carries no routine name. The control is an *add* control, so
    every catalog exercise stays offered no matter which routine already uses it.
    """

    ROUTINE_A = "GYM - Full Body - Workout A"
    ROUTINE_B = "GYM - Full Body - Workout B"

    @staticmethod
    def _catalog(client):
        """GET the dropdown's catalog, asserting the response envelope."""
        resp = client.get("/get_all_exercises")
        assert resp.status_code == 200
        payload = resp.get_json()
        assert payload["ok"] is True
        assert isinstance(payload["data"], list)
        assert all(isinstance(name, str) for name in payload["data"])
        return payload["data"]

    def test_returns_exercise_already_used_by_another_routine(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """An exercise assigned to routine A stays offered when the user adds to routine B.

        `Deadlift` is seeded unassigned on purpose: with it present the payload
        is non-empty either way, so the assertion cannot be satisfied by a
        whole-catalog fallback that only fires when nothing at all matched.
        """
        exercise_factory("Bicep Curl")
        exercise_factory("Deadlift")
        workout_plan_factory(exercise_name="Bicep Curl", routine=self.ROUTINE_A)

        assert "Bicep Curl" in self._catalog(client)

    def test_exercise_used_elsewhere_can_then_be_added_to_this_routine(
        self, client, clean_db, exercise_factory, workout_plan_factory, db_handler
    ):
        """The offered exercise is actually addable to the second routine."""
        exercise_factory("Bicep Curl")
        exercise_factory("Deadlift")
        workout_plan_factory(exercise_name="Bicep Curl", routine=self.ROUTINE_A)
        assert "Bicep Curl" in self._catalog(client)

        resp = client.post("/add_exercise", json={
            "routine": self.ROUTINE_B,
            "exercise": "Bicep Curl",
            "sets": 3,
            "min_rep_range": 8,
            "max_rep_range": 12,
            "rir": 2,
            "weight": 20.0,
        })
        assert resp.status_code == 200
        assert resp.get_json()["ok"] is True

        rows = db_handler.fetch_all(
            "SELECT routine FROM user_selection WHERE exercise = ? ORDER BY routine",
            ("Bicep Curl",),
        )
        assert [row["routine"] for row in rows] == [self.ROUTINE_A, self.ROUTINE_B]

    def test_returns_exactly_the_catalog_names(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """Payload is the catalog — no extra names, none silently dropped."""
        for name in ("Bicep Curl", "Deadlift", "Squat"):
            exercise_factory(name)
        workout_plan_factory(exercise_name="Squat", routine=self.ROUTINE_A)

        assert self._catalog(client) == ["Bicep Curl", "Deadlift", "Squat"]

    def test_results_are_distinct_and_sorted_ascending(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """Two plan rows for one exercise must not duplicate it in the payload."""
        for name in ("Squat", "Bicep Curl", "Deadlift"):
            exercise_factory(name)
        workout_plan_factory(exercise_name="Squat", routine=self.ROUTINE_A)
        workout_plan_factory(exercise_name="Squat", routine=self.ROUTINE_B)

        exercises = self._catalog(client)
        assert len(exercises) == len(set(exercises))
        assert exercises == sorted(exercises)

    def test_result_does_not_depend_on_which_routines_use_an_exercise(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """Assigned and unassigned exercises alike are offered, whatever the plan holds.

        The catalog with no plan rows equals the catalog after rows are assigned
        to two routines, and both equal the exact catalog.
        """
        for name in ("Bicep Curl", "Deadlift", "Squat"):
            exercise_factory(name)
        before = self._catalog(client)
        workout_plan_factory(exercise_name="Squat", routine=self.ROUTINE_A)
        workout_plan_factory(exercise_name="Deadlift", routine=self.ROUTINE_B)

        assert before == self._catalog(client) == ["Bicep Curl", "Deadlift", "Squat"]

    def test_catalog_without_plan_rows_is_the_catalog(
        self, client, clean_db, exercise_factory
    ):
        """No routine has plan rows: not an error and not empty."""
        exercise_factory("Bicep Curl")

        assert self._catalog(client) == ["Bicep Curl"]

    def test_empty_catalog_returns_empty_list(self, client, clean_db):
        """No exercises seeded is a valid state, not a 500."""
        assert self._catalog(client) == []

    @pytest.mark.parametrize("headers", [
        {"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}, {},
    ], ids=["xhr", "html"])
    def test_the_removed_routine_route_is_a_404_for_a_cascade_name(
        self, client, clean_db, exercise_factory, headers
    ):
        """``/get_routine_exercises/<routine>`` with an encoded cascade name is a 404 and serves no catalog.

        XHR gets the JSON error envelope.
        """
        exercise_factory("Bicep Curl")

        resp = client.get(
            "/get_routine_exercises/GYM%20-%20Full%20Body%20-%20Workout%20A", headers=headers
        )
        assert resp.status_code == 404
        if headers:
            payload = resp.get_json()
            assert payload["ok"] is False
            assert payload["error"]["code"] == "NOT_FOUND"
        else:
            assert resp.mimetype == "text/html"
        assert "Bicep Curl" not in resp.get_data(as_text=True)

    def test_missing_routine_segment_is_not_routed(self, client, clean_db):
        """No bare-path variant of the removed route exists either."""
        assert client.get("/get_routine_exercises/").status_code == 404


class TestUpdateExercise:
    """Tests for POST /update_exercise endpoint."""

    def test_update_exercise_sets(self, client, clean_db, workout_plan_fixture):
        """Should update exercise sets."""
        resp = client.post("/update_exercise", json={
            "id": workout_plan_fixture["id"],
            "updates": {"sets": 5}
        })
        assert resp.status_code == 200

    def test_update_exercise_no_data(self, client, clean_db):
        """Should return error when no data provided."""
        resp = client.post("/update_exercise", json={})
        assert resp.status_code == 400

    def test_update_exercise_missing_id(self, client, clean_db):
        """Should return 400 when ID missing."""
        resp = client.post("/update_exercise", json={
            "updates": {"sets": 5}
        })
        assert resp.status_code == 400

    @pytest.mark.parametrize(
        ("field", "value"),
        [("weight", 0), ("weight", 1000), ("rir", 0), ("rir", 10)],
    )
    def test_update_exercise_accepts_canonical_boundaries(
        self, client, clean_db, workout_plan_fixture, field, value
    ):
        resp = client.post("/update_exercise", json={
            "id": workout_plan_fixture["id"], "updates": {field: value},
        })
        assert resp.status_code == 200

    @pytest.mark.parametrize(
        ("field", "value"),
        [("weight", -0.01), ("weight", 1000.01), ("rir", -0.01), ("rir", 10.01)],
    )
    def test_update_exercise_rejects_values_outside_canonical_boundaries(
        self, client, clean_db, workout_plan_fixture, field, value
    ):
        resp = client.post("/update_exercise", json={
            "id": workout_plan_fixture["id"], "updates": {field: value},
        })
        assert resp.status_code == 400
        assert resp.get_json()["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.parametrize(
        "updates",
        [
            {"min_rep_range": 13},
            {"max_rep_range": 7},
            {"min_rep_range": 12, "max_rep_range": 8},
        ],
    )
    def test_update_exercise_rejects_inverted_rep_ranges(
        self, client, clean_db, workout_plan_fixture, updates
    ):
        resp = client.post("/update_exercise", json={
            "id": workout_plan_fixture["id"], "updates": updates,
        })
        assert resp.status_code == 400

    def test_update_exercise_accepts_equal_rep_range(
        self, client, clean_db, workout_plan_fixture
    ):
        resp = client.post("/update_exercise", json={
            "id": workout_plan_fixture["id"],
            "updates": {"min_rep_range": 10, "max_rep_range": 10},
        })
        assert resp.status_code == 200

    PAIR_COLUMNS = "id, sets, min_rep_range, max_rep_range, rir, rpe, weight"

    def plan_rows(self, db, *plan_ids):
        return [
            db.fetch_one(f"SELECT {self.PAIR_COLUMNS} FROM user_selection WHERE id = ?", (plan_id,))
            for plan_id in plan_ids
        ]

    @pytest.mark.parametrize(
        ("last_difference", "updates"),
        [
            ({"sets": 4}, {"sets": 3}),
            ({"min_rep_range": 5}, {"min_rep_range": 6}),
            ({"max_rep_range": 10}, {"max_rep_range": 8}),
            ({"weight": 60.0}, {"weight": 50}),
            ({"rir": 2, "rpe": 8.0}, {"rir": 3}),
            ({"sets": 4, "weight": 60.0}, {"sets": 3, "weight": 50}),
        ],
        ids=["sets", "min_reps", "max_reps", "weight", "effort_pair", "sets_and_weight"],
    )
    def test_update_exercise_refuses_an_edit_that_equals_another_row(
        self, client, clean_db, exercise_factory, workout_plan_factory, last_difference, updates,
    ):
        """Removing the last difference between two rows of one exercise is a 400, not a 500 (#1090)."""
        exercise = exercise_factory("Twice Listed Press")
        kept_id = workout_plan_factory(exercise_name=exercise)
        edited_id = workout_plan_factory(exercise_name=exercise, **last_difference)
        before = self.plan_rows(clean_db, kept_id, edited_id)

        resp = client.post("/update_exercise", json={"id": edited_id, "updates": updates})

        assert resp.status_code == 400, resp.get_json()
        body = resp.get_json()
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert body["message"] == (
            "Another row in this routine already has this exercise with the same sets, reps, "
            "RIR, RPE and weight. Keep at least one value different, or change another field first."
        )
        assert self.plan_rows(clean_db, kept_id, edited_id) == before

        # The refusal leaves the row editable: an edit that keeps the rows different is saved.
        resp = client.post("/update_exercise", json={"id": edited_id, "updates": {"weight": 72.5}})
        assert resp.status_code == 200, resp.get_json()
        assert self.plan_rows(clean_db, edited_id)[0]["weight"] == 72.5

    def test_update_exercise_keeps_other_constraint_failures_a_server_error(
        self, client, clean_db, workout_plan_fixture,
    ):
        """Only the uniqueness rule becomes a 400; catching every IntegrityError would hide real faults."""
        clean_db.execute_query(
            "CREATE TRIGGER refuse_plan_update BEFORE UPDATE ON user_selection "
            "BEGIN SELECT RAISE(ABORT, 'forced constraint failure'); END"
        )
        try:
            resp = client.post("/update_exercise", json={
                "id": workout_plan_fixture["id"], "updates": {"sets": 5},
            })
        finally:
            clean_db.execute_query("DROP TRIGGER refuse_plan_update")

        assert resp.status_code == 500
        assert resp.get_json()["error"]["code"] == "INTERNAL_ERROR"

    @pytest.mark.parametrize(
        "effort",
        [{"rir": None, "rpe": None}, {"rir": 3, "rpe": None}, {"rir": None, "rpe": 7.0}],
        ids=["both_empty", "rpe_empty", "rir_empty"],
    )
    def test_update_exercise_still_saves_an_equal_pair_with_an_empty_rir_or_rpe(
        self, client, clean_db, exercise_factory, workout_plan_factory, effort,
    ):
        """The table treats an empty RIR or RPE as different, so this edit is saved today and stays allowed.

        A row with only one of the two values is a historical state; the page writes them as a pair.
        """
        exercise = exercise_factory("Twice Listed Press")
        kept_id = workout_plan_factory(exercise_name=exercise, **effort)
        edited_id = workout_plan_factory(exercise_name=exercise, **effort, sets=4)

        resp = client.post("/update_exercise", json={"id": edited_id, "updates": {"sets": 3}})

        assert resp.status_code == 200, resp.get_json()
        kept, edited = self.plan_rows(clean_db, kept_id, edited_id)
        assert {**edited, "id": kept_id} == kept


class TestPlanCountInputs:
    @pytest.fixture(params=["add", "inline"])
    def write_counts(self, request, client, exercise_factory, workout_plan_factory):
        name = exercise_factory("Count Boundary Press")
        if request.param == "add":
            def add(updates):
                return client.post("/add_exercise", json={
                    "routine": "Push", "exercise": name, "sets": 3, "min_rep_range": 8,
                    "max_rep_range": 12, "weight": 50, "rir": 2, **updates,
                })

            return add

        plan_id = workout_plan_factory(exercise_name=name, min_rep_range=8, max_rep_range=12)

        def update(updates):
            return client.post("/update_exercise", json={"id": plan_id, "updates": updates})

        return update

    @pytest.mark.parametrize("value,expected", [
        (1.0, 1), ("1", 1),
        (9007199254740993, 9007199254740993),
        ("9007199254740993", 9007199254740993),
        (9223372036854775807, 9223372036854775807),
        ("9223372036854775807", 9223372036854775807),
    ])
    def test_whole_counts_use_exact_sqlite_integer_storage(self, clean_db, write_counts, value, expected):
        response = write_counts({"sets": value, "min_rep_range": value, "max_rep_range": value})
        assert response.status_code == 200, response.get_json()
        assert response.get_json()["ok"] is True
        assert clean_db.fetch_all(
            "SELECT sets, min_rep_range, max_rep_range, typeof(sets) AS sets_type, "
            "typeof(min_rep_range) AS min_type, typeof(max_rep_range) AS max_type "
            "FROM user_selection"
        ) == [{
            "sets": expected, "min_rep_range": expected, "max_rep_range": expected,
            "sets_type": "integer", "min_type": "integer", "max_type": "integer",
        }]

    @pytest.mark.parametrize("updates", [
        {"sets": 0}, {"sets": -1}, {"sets": 1.5}, {"sets": True}, {"sets": False},
        {"sets": ""}, {"sets": None}, {"sets": 9223372036854775808},
        {"min_rep_range": 0}, {"min_rep_range": ""}, {"min_rep_range": None},
        {"min_rep_range": float("nan")}, {"max_rep_range": -1},
        {"max_rep_range": "8.5"}, {"max_rep_range": "malformed"},
        {"max_rep_range": float("inf")}, {"max_rep_range": "9223372036854775808"},
    ])
    def test_rejected_count_leaves_all_plan_rows_unchanged(self, clean_db, write_counts, updates):
        before = clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id")

        response = write_counts({"weight": 65, **updates})

        assert response.status_code == 400, response.get_json()
        assert response.get_json()["ok"] is False
        assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
        assert clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id") == before

    def test_legacy_count_can_be_repaired_without_rewriting_its_sibling(
        self, client, clean_db, workout_plan_factory,
    ):
        plan_id = workout_plan_factory(min_rep_range=8, max_rep_range=-1)

        response = client.post("/update_exercise", json={
            "id": plan_id, "updates": {"min_rep_range": 6, "weight": 55},
        })
        assert response.status_code == 200, response.get_json()
        before = clean_db.fetch_one("SELECT * FROM user_selection WHERE id = ?", (plan_id,))
        assert before["min_rep_range"] == 6
        assert before["max_rep_range"] == -1
        assert before["weight"] == 55

        rejected = client.post("/update_exercise", json={
            "id": plan_id, "updates": {"min_rep_range": 7, "max_rep_range": 7.5, "weight": 65},
        })
        assert rejected.status_code == 400
        assert rejected.get_json()["error"]["code"] == "VALIDATION_ERROR"
        assert clean_db.fetch_one("SELECT * FROM user_selection WHERE id = ?", (plan_id,)) == before

        repaired = client.post("/update_exercise", json={
            "id": plan_id, "updates": {"min_rep_range": 9, "max_rep_range": 10},
        })
        assert repaired.status_code == 200, repaired.get_json()
        assert clean_db.fetch_one(
            "SELECT min_rep_range, max_rep_range FROM user_selection WHERE id = ?", (plan_id,),
        ) == {"min_rep_range": 9, "max_rep_range": 10}


class TestUpdateExerciseOrder:
    """Tests for POST /update_exercise_order endpoint."""

    def test_update_exercise_order_zero_accepted(self, client, clean_db, workout_plan_fixture):
        """order=0 is a valid position and must be accepted, not treated as missing."""
        from utils.database import DatabaseHandler

        resp = client.post("/update_exercise_order", json=[
            {"id": workout_plan_fixture["id"], "order": 0}
        ])
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True

        with DatabaseHandler() as db:
            row = db.fetch_one(
                "SELECT exercise_order FROM user_selection WHERE id = ?",
                (workout_plan_fixture["id"],)
            )
        assert row is not None
        assert row["exercise_order"] == 0

    def test_update_exercise_order_missing_order_rejected(self, client, clean_db, workout_plan_fixture):
        """A missing/None order value is still rejected."""
        resp = client.post("/update_exercise_order", json=[
            {"id": workout_plan_fixture["id"]}
        ])
        assert resp.status_code == 400
        data = resp.get_json()
        assert data["ok"] is False

    @staticmethod
    def _stored_orders(*ids):
        from utils.database import DatabaseHandler

        orders = []
        with DatabaseHandler() as db:
            for row_id in ids:
                row = db.fetch_one(
                    "SELECT exercise_order FROM user_selection WHERE id = ?", (row_id,)
                )
                assert row is not None
                orders.append(row["exercise_order"])
        return orders

    def test_update_exercise_order_applies_whole_valid_batch(
        self, client, clean_db, two_exercises_fixture
    ):
        ex_a, ex_b = two_exercises_fixture

        resp = client.post("/update_exercise_order", json=[
            {"id": ex_a["id"], "order": 7},
            {"id": ex_b["id"], "order": 8},
        ])

        assert resp.status_code == 200
        assert resp.get_json()["ok"] is True
        assert self._stored_orders(ex_a["id"], ex_b["id"]) == [7, 8]

    def test_update_exercise_order_late_invalid_entry_leaves_batch_unchanged(
        self, client, clean_db, two_exercises_fixture
    ):
        """A validation failure on a later entry must not persist earlier entries (#570)."""
        ex_a, ex_b = two_exercises_fixture
        before = self._stored_orders(ex_a["id"], ex_b["id"])

        resp = client.post("/update_exercise_order", json=[
            {"id": ex_a["id"], "order": 7},
            {"id": ex_b["id"]},
        ])

        assert resp.status_code == 400
        assert resp.get_json()["error"]["code"] == "VALIDATION_ERROR"
        assert self._stored_orders(ex_a["id"], ex_b["id"]) == before

    def test_update_exercise_order_write_failure_leaves_batch_unchanged(
        self, client, clean_db, two_exercises_fixture
    ):
        """A write failure on a later entry must roll back earlier entries (#570)."""
        ex_a, ex_b = two_exercises_fixture
        before = self._stored_orders(ex_a["id"], ex_b["id"])

        # A list passes the presence check but cannot be bound as a SQLite value.
        resp = client.post("/update_exercise_order", json=[
            {"id": ex_a["id"], "order": 7},
            {"id": ex_b["id"], "order": [8]},
        ])

        assert resp.status_code == 500
        assert resp.get_json()["error"]["code"] == "INTERNAL_ERROR"
        assert self._stored_orders(ex_a["id"], ex_b["id"]) == before


class TestSupersetLink:
    """Tests for POST /api/superset/link endpoint."""

    def test_superset_link_success(self, client, clean_db, two_exercises_fixture):
        """Should link two exercises as superset."""
        ex_a, ex_b = two_exercises_fixture
        
        # The API expects exercise_ids array with exactly 2 IDs
        resp = client.post("/api/superset/link", json={
            "exercise_ids": [ex_a["id"], ex_b["id"]]
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True

    def test_superset_link_same_exercise(self, client, clean_db, workout_plan_fixture):
        """Should reject linking an exercise to itself and persist no superset group."""
        exercise_id = workout_plan_fixture["id"]

        resp = client.post("/api/superset/link", json={
            "exercise_ids": [exercise_id, exercise_id]
        })

        assert resp.status_code == 404
        body = resp.get_json()
        assert body["ok"] is False
        assert body["error"]["code"] == "NOT_FOUND"

        row = clean_db.fetch_one(
            "SELECT superset_group FROM user_selection WHERE id = ?",
            (exercise_id,),
        )
        assert row["superset_group"] is None

    def test_superset_link_nonexistent(self, client, clean_db, workout_plan_fixture):
        """Should reject a link naming a missing exercise and leave the valid row unlinked."""
        exercise_id = workout_plan_fixture["id"]

        resp = client.post("/api/superset/link", json={
            "exercise_ids": [exercise_id, 99999]
        })

        assert resp.status_code == 404
        body = resp.get_json()
        assert body["ok"] is False
        assert body["error"]["code"] == "NOT_FOUND"

        row = clean_db.fetch_one(
            "SELECT superset_group FROM user_selection WHERE id = ?",
            (exercise_id,),
        )
        assert row["superset_group"] is None


class TestSupersetUnlink:
    """Tests for POST /api/superset/unlink endpoint."""

    def test_superset_unlink_success(self, client, clean_db, superset_pair_fixture):
        """Should unlink superset."""
        ex_a, ex_b = superset_pair_fixture
        
        resp = client.post("/api/superset/unlink", json={
            "exercise_id": ex_a["id"]
        })
        assert resp.status_code == 200


class TestGenerateStarterPlan:
    """Tests for the Starter Plan dialog and POST /generate_starter_plan."""

    def test_overhead_restriction_label_and_description(self, client):
        html = " ".join(client.get("/workout_plan").get_data(as_text=True).split())
        assert "No Overhead Press" not in html
        assert re.search(r'<label [^>]*for="gen-no-overhead"[^>]*>No Overhead Movements</label>', html)
        checkbox = re.search(r'<input [^>]*id="gen-no-overhead"[^>]*>', html)
        assert checkbox and 'aria-describedby="gen-no-overhead-help"' in checkbox.group()
        assert html.count('id="gen-no-overhead-help"') == 1
        help_text = re.search(r'<p [^>]*id="gen-no-overhead-help"[^>]*>(.*?)</p>', html)
        assert help_text and help_text.group(1).strip() == (
            "Excludes overhead presses, overhead raises and exercises that hold a weight overhead. "
            "Pulling and hanging exercises remain available."
        )

    def test_persist_skips_restricted_slots(self, client, clean_db, exercise_factory):
        exercise_factory("Dumbbell Arnold Press", equipment="Dumbbells")
        exercise_factory("Barbell Deadlift")
        exercise_factory("Barbell Bench Press")

        response = client.post("/generate_starter_plan", json={
            "training_days": 1, "persist": True,
            "movement_restrictions": {"no_overhead_press": True, "no_deadlift": True},
        })

        assert response.status_code == 200
        data = response.get_json()["data"]
        assert data["persisted"] is True
        assert [row["exercise"] for rows in data["routines"].values() for row in rows] == ["Barbell Bench Press"]
        saved = clean_db.fetch_all("SELECT exercise FROM user_selection")
        assert [row["exercise"] for row in saved] == ["Barbell Bench Press"]

    def test_generate_starter_plan_basic(self, client, clean_db, exercise_factory):
        """Should generate and persist a starter plan, and reject an unknown experience level."""
        from utils.plan_generator import get_generator_routine_names

        exercise_factory("Bench Press")
        exercise_factory("Squat")
        exercise_factory("Deadlift")

        resp = client.post("/generate_starter_plan", json={
            "training_days": 3,
            "environment": "gym",
            "experience_level": "novice"
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert list(data["data"]["routines"].keys()) == get_generator_routine_names(3, "gym")
        assert sum(data["data"]["inserted_counts"].values()) > 0

        rejected = client.post("/generate_starter_plan", json={
            "training_days": 3,
            "environment": "gym",
            "experience_level": "beginner"
        })
        assert rejected.status_code == 400
        assert rejected.get_json()["error"]["code"] == "VALIDATION_ERROR"

    def test_generate_starter_plan_overwrite_replaces_legacy_routine_names(
        self, client, clean_db, exercise_factory
    ):
        """Overwrite should not leave A/A_gen1 style starter-plan routines behind."""
        from utils.plan_generator import get_generator_routine_names

        for name in (
            "Deadlift",
            "Bench Press",
            "Barbell Row",
            "Squat",
            "Plank",
            "Leg Curl",
            "Bicep Curl",
            "Lat Pulldown",
            "Shoulder Press",
            "Hip Thrust",
            "Crunch",
            "Tricep Extension",
            "Calf Raise",
        ):
            exercise_factory(name)
        exercise_factory("Legacy Exercise")

        for routine in ("A", "A_gen1", "B", "B_gen1"):
            clean_db.execute_query(
                """
                INSERT INTO user_selection
                    (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)
                VALUES (?, 'Legacy Exercise', 3, 8, 12, 2, 8.0, 50.0)
                """,
                (routine,),
            )

        resp = client.post("/generate_starter_plan", json={
            "training_days": 2,
            "environment": "gym",
            "persist": True,
            "overwrite": True,
        })

        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert list(data["data"]["routines"].keys()) == get_generator_routine_names(2, "gym")

        legacy = clean_db.fetch_one(
            "SELECT COUNT(*) AS count FROM user_selection WHERE routine IN ('A', 'A_gen1', 'B', 'B_gen1')"
        )
        assert legacy["count"] == 0


# Fixtures for workout_plan tests
@pytest.fixture
def workout_plan_fixture(clean_db, exercise_factory):
    """Create a workout plan entry (user_selection) for testing."""
    from utils.database import DatabaseHandler
    
    exercise_factory("Bench Press")
    
    with DatabaseHandler() as db:
        db.execute_query("""
            INSERT INTO user_selection (
                routine, exercise, sets, min_rep_range, max_rep_range, rir, weight
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, ("Push", "Bench Press", 3, 8, 12, 2, 80.0))
        
        result = db.fetch_one(
            "SELECT id FROM user_selection ORDER BY id DESC LIMIT 1"
        )
        assert result is not None
        
        return {"id": result["id"], "exercise": "Bench Press", "routine": "Push"}


@pytest.fixture
def two_exercises_fixture(clean_db, exercise_factory):
    """Create two workout plan entries for superset testing."""
    from utils.database import DatabaseHandler
    
    exercise_factory("Bench Press")
    exercise_factory("Cable Fly")
    
    with DatabaseHandler() as db:
        db.execute_query("""
            INSERT INTO user_selection (
                routine, exercise, sets, min_rep_range, max_rep_range, rir, weight
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, ("Push", "Bench Press", 3, 8, 12, 2, 80.0))
        result_a = db.fetch_one("SELECT id FROM user_selection ORDER BY id DESC LIMIT 1")
        assert result_a is not None
        
        db.execute_query("""
            INSERT INTO user_selection (
                routine, exercise, sets, min_rep_range, max_rep_range, rir, weight
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, ("Push", "Cable Fly", 3, 12, 15, 2, 15.0))
        result_b = db.fetch_one("SELECT id FROM user_selection ORDER BY id DESC LIMIT 1")
        assert result_b is not None
        
        return (
            {"id": result_a["id"], "exercise": "Bench Press"},
            {"id": result_b["id"], "exercise": "Cable Fly"}
        )


@pytest.fixture
def superset_pair_fixture(clean_db, two_exercises_fixture):
    """Create two exercises already linked as a superset."""
    from utils.database import DatabaseHandler
    import uuid
    
    ex_a, ex_b = two_exercises_fixture
    superset_group = str(uuid.uuid4())[:8]
    
    with DatabaseHandler() as db:
        db.execute_query(
            "UPDATE user_selection SET superset_group = ? WHERE id IN (?, ?)",
            (superset_group, ex_a["id"], ex_b["id"])
        )
    
    ex_a["superset_group"] = superset_group
    ex_b["superset_group"] = superset_group
    
    return (ex_a, ex_b)


class TestUpdateExerciseWithAnUnusableStoredSibling:
    """Repairing a poisoned rep range must work whichever column is edited first.

    ``update_exercise`` re-reads the untouched sibling rep column so the
    validator can compare min against max. When that stored sibling is itself
    not a number -- the state a pre-#384 restore could leave -- feeding it back
    rejected the edit and named a field the user never touched, so the row was
    repairable only by editing the poisoned column first.

    The direct UPDATE below is a harness device for building that persisted
    state, not a modelled user action.
    """

    ROUTINE = "GYM - Full Body - Workout A"

    @pytest.fixture
    def poisoned(self, poisoned_plan_row):
        def _poisoned(column, value="abc"):
            return poisoned_plan_row("Edit Order Press", self.ROUTINE, columns={column: value})

        return _poisoned

    @pytest.mark.parametrize(
        ("poisoned_column", "edited_column"),
        [
            ("min_rep_range", "min_rep_range"),
            ("min_rep_range", "max_rep_range"),
            ("max_rep_range", "max_rep_range"),
            ("max_rep_range", "min_rep_range"),
        ],
    )
    def test_either_column_can_be_repaired_first(
        self, client, poisoned, poisoned_column, edited_column
    ):
        """All four cells of the matrix must succeed.

        Two of them -- editing the poisoned column itself -- already passed
        before this fix; the two cross cells returned 400 naming the untouched
        field, which is why the cells are asserted individually.
        """
        plan_id = poisoned(poisoned_column)

        resp = client.post("/update_exercise", json={
            "id": plan_id, "updates": {edited_column: 7},
        })

        assert resp.status_code == 200, resp.get_json()

    def test_the_edit_is_actually_persisted(self, client, poisoned, clean_db):
        """A 200 that wrote nothing would satisfy the matrix above vacuously."""
        plan_id = poisoned("min_rep_range")

        client.post("/update_exercise", json={
            "id": plan_id, "updates": {"max_rep_range": 9},
        })

        row = clean_db.fetch_one(
            "SELECT min_rep_range, max_rep_range FROM user_selection WHERE id = ?",
            (plan_id,),
        )
        assert row["max_rep_range"] == 9
        # The poisoned column is left exactly as it was: this packet repairs
        # nothing on the user's behalf and coerces nothing onto a number.
        assert row["min_rep_range"] == "abc"

    @pytest.mark.parametrize("stored", ["nan", "inf", ""])
    def test_other_unusable_stored_values_also_stop_blocking(
        self, client, poisoned, stored
    ):
        """'nan' and 'inf' parse as floats but the validator still rejects them.

        A bare float() predicate would pass them through and leave the trap open
        for exactly these values.
        """
        plan_id = poisoned("min_rep_range", stored)

        resp = client.post("/update_exercise", json={
            "id": plan_id, "updates": {"max_rep_range": 7},
        })

        assert resp.status_code == 200, resp.get_json()

    def test_a_numeric_sibling_still_enforces_min_not_above_max(
        self, client, clean_db, exercise_factory, workout_plan_factory
    ):
        """The cross-field guard is relaxed only for an unusable sibling."""
        exercise_factory("Guarded Press", primary_muscle_group="Chest")
        plan_id = workout_plan_factory(
            exercise_name="Guarded Press", routine=self.ROUTINE,
            min_rep_range=8, max_rep_range=12,
        )

        resp = client.post("/update_exercise", json={
            "id": plan_id, "updates": {"max_rep_range": 5},
        })

        assert resp.status_code == 400
        assert resp.get_json()["message"] == "Minimum reps cannot exceed maximum reps."

    def test_user_supplied_garbage_is_still_rejected(self, client, poisoned):
        """Nothing about the user's own input is loosened."""
        plan_id = poisoned("min_rep_range")

        resp = client.post("/update_exercise", json={
            "id": plan_id, "updates": {"max_rep_range": "also not a number"},
        })

        assert resp.status_code == 400
        assert resp.get_json()["message"] == "Maximum reps must be a finite number."


def test_add_exercise_internal_failure_keeps_http_envelope(client, clean_db, exercise_factory, monkeypatch, caplog):
    import utils.exercise_manager as exercise_manager

    exercise_factory("Bench Press")
    sentinel = "PRIVATE_ADD_EXERCISE_HTTP_DETAIL"

    class FailingDB:
        def __enter__(self):
            raise RuntimeError(sentinel)

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    monkeypatch.setattr(exercise_manager, "DatabaseHandler", FailingDB)
    exercise_manager.logger.addHandler(caplog.handler)
    try:
        response = client.post("/add_exercise", json={
            "routine": "Push", "exercise": "Bench Press", "sets": 3,
            "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "weight": 80.0,
        })
    finally:
        exercise_manager.logger.removeHandler(caplog.handler)

    assert response.status_code == 500
    payload = response.get_json()
    assert set(payload) == {"ok", "status", "message", "error"}
    assert payload["ok"] is False and payload["status"] == "error"
    assert payload["message"] == "Failed to add exercise"
    assert payload["error"]["code"] == "INTERNAL_ERROR"
    assert payload["error"]["message"] == payload["message"]
    assert isinstance(payload["error"]["requestId"], str)
    assert sentinel not in response.get_data(as_text=True)
    assert any(record.exc_info and str(record.exc_info[1]) == sentinel for record in caplog.records)
    assert sentinel in caplog.text


def test_generator_persistence_failure_preserves_generated_result(client, clean_db, exercise_factory, monkeypatch, caplog):
    import utils.plan_generator as plan_generator

    for name in ("Bench Press", "Squat", "Deadlift"):
        exercise_factory(name)
    sentinel = "PRIVATE_GENERATOR_PERSISTENCE_DETAIL"

    def fail_persistence(self, plan):
        raise RuntimeError(sentinel)

    monkeypatch.setattr(plan_generator.PlanGenerator, "persist", fail_persistence)
    plan_generator.logger.addHandler(caplog.handler)
    try:
        response = client.post("/generate_starter_plan", json={
            "training_days": 3, "environment": "gym", "experience_level": "novice", "persist": True,
        })
    finally:
        plan_generator.logger.removeHandler(caplog.handler)

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True and payload["status"] == "success"
    result = payload["data"]
    assert list(result["routines"]) == plan_generator.get_generator_routine_names(3, "gym")
    assert result["total_exercises"] > 0
    assert result["persisted"] is False
    assert result["persist_error"] == "Failed to save generated plan"
    assert "inserted_counts" not in result
    assert sentinel not in response.get_data(as_text=True)
    assert any(record.exc_info and str(record.exc_info[1]) == sentinel for record in caplog.records)
    assert sentinel in caplog.text


def test_generator_preserves_expected_value_error_text(client, clean_db):
    response = client.post("/generate_starter_plan", json={
        "training_days": 3, "environment": "gym", "experience_level": "novice",
        "priority_muscles": "chest",
    })

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert payload["message"] == "priority_muscles must be a list"
    assert payload["error"]["message"] == payload["message"]


def test_generator_nan_volume_scale_returns_generic_validation_error(client, clean_db, exercise_factory):
    # Raw JSON text: Python's json accepts the NaN literal, and NaN passes both
    # range comparisons, so the failure is int(NaN) deep in the generator.
    for name in ("Bench Press", "Squat", "Deadlift"):
        exercise_factory(name)

    response = client.post(
        "/generate_starter_plan",
        data='{"training_days": 3, "environment": "gym", "experience_level": "novice", '
        '"volume_scale": NaN, "persist": false}',
        content_type="application/json",
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert payload["message"] == "Invalid request data."
    assert payload["error"]["message"] == payload["message"]
    body = response.get_data(as_text=True)
    for leaked in ("surrogates", "codec", "NaN to integer"):
        assert leaked not in body


class TestStarterPlanPersistence:
    REQUEST = {"training_days": 2, "environment": "gym", "overwrite": True}
    PRIVATE_FAILURE = "PRIVATE_STARTER_PLAN_TRIGGER_DETAIL"

    @staticmethod
    def _stored_rows():
        from utils.database import DatabaseHandler

        with DatabaseHandler() as db:
            return (
                db.fetch_all("SELECT * FROM user_selection ORDER BY id"),
                db.fetch_all("SELECT * FROM workout_log ORDER BY id"),
            )

    @classmethod
    def _post(cls, client, **request):
        response = client.post("/generate_starter_plan", json=request)
        assert response.status_code == 200
        assert cls.PRIVATE_FAILURE not in response.get_data(as_text=True)
        body = response.get_json()
        assert body["ok"] is True and body["status"] == "success"
        return body["data"]

    def _assert_failed_save(self, result, preview):
        assert result == {**preview, "persist_error": "Failed to save generated plan"}

    @pytest.mark.parametrize(
        ("mode", "after_one_insert", "ignore"),
        [
            pytest.param("overwrite", False, False, id="first-insert-after-delete"),
            pytest.param("overwrite", True, False, id="failure-after-delete-and-insert"),
            pytest.param("overwrite", True, True, id="silent-skip-after-delete-and-insert"),
            pytest.param("append", True, False, id="append-partial"),
            pytest.param("merge", True, False, id="merge-partial"),
        ],
    )
    def test_failed_write_rolls_back_and_retry_saves_every_row(
        self, client, clean_db, exercise_factory, workout_plan_factory,
        workout_log_factory, monkeypatch, mode, after_one_insert, ignore,
    ):
        from utils.plan_generator import get_generator_routine_names

        routine_a, routine_b = get_generator_routine_names(2, "gym")
        monkeypatch.setattr("utils.plan_generator.random.uniform", lambda _low, _high: 0)
        for exercise in (
            "Deadlift", "Bench Press", "Barbell Row", "Squat", "Plank",
            "Leg Curl", "Bicep Curl", "Lat Pulldown", "Shoulder Press",
            "Hip Thrust", "Crunch", "Tricep Extension", "Calf Raise",
        ):
            exercise_factory(exercise)
        for routine in (routine_a, routine_b, f"{routine_a}_gen1", "A", "B_gen1", "Personal"):
            plan_id = workout_plan_factory("Bench Press", routine=routine)
            workout_log_factory(plan_id, routine=routine, exercise="Bench Press")

        request = {**self.REQUEST, "overwrite": mode == "overwrite", "merge_mode": mode == "merge"}
        before_plan, before_logs = self._stored_rows()
        preview = self._post(client, **request, persist=False)
        assert preview["persisted"] is False and "persist_error" not in preview
        assert all(preview["routines"].values())
        assert preview["total_exercises"] >= 2
        assert self._stored_rows() == (before_plan, before_logs)

        conditions = []
        if mode == "overwrite":
            # Fire only after both the old target and its linked log have been deleted.
            target_id = before_plan[0]["id"]
            conditions.extend((
                f"NOT EXISTS (SELECT 1 FROM user_selection WHERE id = {target_id})",
                f"NOT EXISTS (SELECT 1 FROM workout_log WHERE workout_plan_id = {target_id})",
            ))
        if after_one_insert:
            last_original_id = before_plan[-1]["id"]
            conditions.append(f"EXISTS (SELECT 1 FROM user_selection WHERE id > {last_original_id})")
        failure = "IGNORE" if ignore else f"FAIL, '{self.PRIVATE_FAILURE}'"
        condition = " AND ".join(conditions)
        clean_db.execute_query(f"""
            CREATE TRIGGER reject_generated_insert BEFORE INSERT ON user_selection
            WHEN {condition}
            BEGIN
                SELECT RAISE({failure});
            END
        """)

        result = self._post(client, **request, persist=True)
        assert self._stored_rows() == (before_plan, before_logs)
        self._assert_failed_save(result, preview)

        clean_db.execute_query("DROP TRIGGER reject_generated_insert")
        saved = self._post(client, **request, persist=True)
        saved_names = {routine_a: routine_a, routine_b: routine_b}
        if mode != "overwrite":
            saved_names = {routine_a: f"{routine_a}_gen2", routine_b: f"{routine_b}_gen1"}
        expected_counts = {
            saved_names[routine]: len(rows) for routine, rows in preview["routines"].items()
        }
        assert saved == {**preview, "persisted": True, "inserted_counts": expected_counts}
        stored_plan, stored_logs = self._stored_rows()
        retained_plan = before_plan
        retained_logs = before_logs
        if mode == "overwrite":
            retained_plan = [row for row in before_plan if row["routine"] == "Personal"]
            retained_logs = [row for row in before_logs if row["routine"] == "Personal"]
        assert stored_logs == retained_logs
        assert [row for row in stored_plan if row["routine"] not in expected_counts] == retained_plan
        for routine, expected_rows in preview["routines"].items():
            actual_rows = [row for row in stored_plan if row["routine"] == saved_names[routine]]
            assert [row["exercise"] for row in actual_rows] == [
                row["exercise"] for row in expected_rows
            ]

    @pytest.mark.parametrize("stored_b", [None, "current", "current_copy", "legacy", "legacy_copy"])
    def test_sparse_overwrite_protects_populated_empty_routine_families(
        self, client, exercise_factory, workout_plan_factory, workout_log_factory, stored_b,
    ):
        from utils.plan_generator import get_generator_routine_names

        routine_a, routine_b = get_generator_routine_names(2, "gym")
        exercise_factory("Bench Press")
        existing_b_names = {
            "current": routine_b, "current_copy": f"{routine_b}_gen1",
            "legacy": "B", "legacy_copy": "B_gen1",
        }
        plan_id = workout_plan_factory("Bench Press", routine=routine_a)
        workout_log_factory(plan_id, routine=routine_a, exercise="Bench Press")
        if stored_b:
            routine = existing_b_names[stored_b]
            plan_id = workout_plan_factory("Bench Press", routine=routine)
            workout_log_factory(plan_id, routine=routine, exercise="Bench Press")

        before = self._stored_rows()
        preview = self._post(client, **self.REQUEST, persist=False)
        assert len(preview["routines"][routine_a]) == 1
        assert preview["routines"][routine_b] == []

        result = self._post(client, **self.REQUEST, persist=True)
        if stored_b:
            assert self._stored_rows() == before
            self._assert_failed_save(result, preview)
        else:
            assert result == {
                **preview, "persisted": True, "inserted_counts": {routine_a: 1, routine_b: 0},
            }
            rows, logs = self._stored_rows()
            assert [(row["routine"], row["exercise"]) for row in rows] == [(routine_a, "Bench Press")]
            assert rows[0]["id"] != plan_id
            assert logs == []

    @pytest.mark.parametrize(
        ("trigger_event", "trigger_body"),
        [
            pytest.param(
                "BEFORE DELETE ON user_selection WHEN OLD.routine = 'A'",
                "SELECT RAISE(IGNORE)",
                id="ignored-delete",
            ),
            pytest.param(
                "AFTER INSERT ON user_selection",
                "DELETE FROM user_selection WHERE id = NEW.id",
                id="inserted-row-removed",
            ),
        ],
    )
    def test_incomplete_overwrite_rolls_back(
        self, client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory,
        trigger_event, trigger_body,
    ):
        exercise_factory("Bench Press")
        plan_id = workout_plan_factory("Bench Press", routine="A")
        workout_log_factory(plan_id, routine="A", exercise="Bench Press")
        before = self._stored_rows()
        request = {**self.REQUEST, "training_days": 1}
        preview = self._post(client, **request, persist=False)
        assert preview["total_exercises"] == 1

        clean_db.execute_query(f"""
            CREATE TRIGGER interrupt_generated_plan {trigger_event}
            BEGIN
                {trigger_body};
            END
        """)

        result = self._post(client, **request, persist=True)
        assert self._stored_rows() == before
        self._assert_failed_save(result, preview)


    @pytest.mark.parametrize(
        ("metadata", "filters"),
        [
            pytest.param({}, {"exclude_exercises": ["Bench Press"]}, id="overwrite"),
            pytest.param({}, {"merge_mode": True, "exclude_exercises": ["Bench Press"]}, id="merge"),
            pytest.param(
                {"primary_muscle_group": None, "secondary_muscle_group": " "},
                {"target_muscle_groups": ["Chest"]},
                id="missing-muscles",
            ),
            pytest.param({"equipment": None}, {}, id="missing-equipment-gym"),
            pytest.param(
                {"equipment": " "}, {"equipment_whitelist": ["Dumbbells"]}, id="blank-equipment-whitelist",
            ),
        ],
    )
    def test_empty_save_preserves_existing_plan_and_logs(
        self, client, exercise_factory, workout_plan_factory, workout_log_factory, metadata, filters,
    ):
        from utils.plan_generator import get_generator_routine_names

        routine_a, _ = get_generator_routine_names(2, "gym")
        exercise_factory("Bench Press", **metadata)
        plan_id = workout_plan_factory("Bench Press", routine=routine_a)
        workout_log_factory(plan_id, routine=routine_a, exercise="Bench Press")
        before = self._stored_rows()
        request = {**self.REQUEST, **filters}
        preview = self._post(client, **request, persist=False)
        assert preview["total_exercises"] == 0
        assert not any(preview["routines"].values())

        result = self._post(client, **request, persist=True)
        assert self._stored_rows() == before
        self._assert_failed_save(result, preview)

    # Issue #1084: the 4-day blueprint puts two upper-isolation slots in each upper
    # routine. In Upper 2 they get the same sets, reps, RIR, RPE and weight, so one
    # exercise in both slots breaks the table's uniqueness rule and the save.
    FOUR_DAYS = {"training_days": 4, "environment": "gym", "experience_level": "novice"}

    @staticmethod
    def _four_day_catalog(exercise_factory, *upper_isolation, without=()):
        """Fill every other slot without a tie or a repeat, plus the given isolation exercises."""
        for name in (
            "Bench Press", "Barbell Row", "Shoulder Press", "Lat Pulldown",
            "Squat", "Lunge", "Deadlift", "Hip Thrust", "Good Morning",
            "Leg Extension", "Leg Curl", "Calf Raise", "Plank", "Crunch",
        ):
            if name not in without:
                exercise_factory(name)
        for name in upper_isolation:
            exercise_factory(name, equipment="Bodyweight")

    @staticmethod
    def _use_units(client, system):
        response = client.post("/api/user_profile/measurement_system", json={"measurement_system": system})
        assert response.status_code == 200

    def _assert_saved(self, result, saved_names):
        """The save succeeded and the stored rows are the returned rows, in the same order.

        The response keeps the base routine names and slot numbers. Saving can add a
        _genN suffix and renumbers exercise_order across the plan.
        """
        assert result["persisted"] is True, result.get("persist_error")
        assert "persist_error" not in result
        assert result["inserted_counts"] == {
            saved_names[routine]: len(rows) for routine, rows in result["routines"].items()
        }
        columns = ("exercise", "sets", "min_rep_range", "max_rep_range", "rir", "rpe", "weight")
        stored_plan, _ = self._stored_rows()
        for routine, returned in result["routines"].items():
            stored = sorted(
                (row for row in stored_plan if row["routine"] == saved_names[routine]),
                key=lambda row: row["exercise_order"],
            )
            assert [[row[column] for column in columns] for row in stored] == [
                [row[column] for column in columns] for row in returned
            ]

    @staticmethod
    def _isolation_slots(result, routine):
        return [
            (row["exercise_order"], row["exercise"])
            for row in result["routines"][routine] if row["pattern"] == "upper_isolation"
        ]

    @pytest.mark.parametrize("system", ["metric", "imperial"])
    def test_slot_stays_empty_when_its_only_exercise_is_already_in_the_routine(
        self, client, exercise_factory, monkeypatch, system,
    ):
        from utils.plan_generator import get_generator_routine_names

        monkeypatch.setattr("utils.plan_generator.random.uniform", lambda _low, _high: 0)
        self._four_day_catalog(exercise_factory, "Bicep Curl")
        self._use_units(client, system)

        result = self._post(client, **self.FOUR_DAYS, overwrite=True)

        routines = get_generator_routine_names(4, "gym")
        self._assert_saved(result, {routine: routine for routine in routines})
        upper_1, lower_1, upper_2, lower_2 = routines
        for routine in (upper_1, upper_2):
            assert self._isolation_slots(result, routine) == [(5, "Bicep Curl")]
            assert len(result["routines"][routine]) == 5
        for routine in (lower_1, lower_2):
            assert len(result["routines"][routine]) == 6

    @pytest.mark.parametrize("system", ["metric", "imperial"])
    def test_preferred_exercise_leaves_the_second_slot_to_the_next_best(
        self, client, exercise_factory, monkeypatch, system,
    ):
        from utils.plan_generator import get_generator_routine_names

        monkeypatch.setattr("utils.plan_generator.random.uniform", lambda _low, _high: 0)
        self._four_day_catalog(exercise_factory, "Bicep Curl", "Hammer Curl")
        self._use_units(client, system)

        result = self._post(
            client, **self.FOUR_DAYS, overwrite=True,
            preferred_exercises={"upper_isolation": ["Bicep Curl"]},
        )

        routines = get_generator_routine_names(4, "gym")
        self._assert_saved(result, {routine: routine for routine in routines})
        for routine in (routines[0], routines[2]):
            assert self._isolation_slots(result, routine) == [(5, "Bicep Curl"), (6, "Hammer Curl")]
        assert all(len(rows) == 6 for rows in result["routines"].values())

    @pytest.mark.parametrize(
        ("without", "routine_index", "pattern", "only_exercise"),
        [
            pytest.param(("Lunge",), 1, "squat", "Squat", id="squat-lower-1"),
            pytest.param(("Hip Thrust", "Good Morning"), 3, "hinge", "Deadlift", id="hinge-lower-2"),
        ],
    )
    def test_main_and_accessory_slots_of_one_pattern_never_share_an_exercise(
        self, client, exercise_factory, monkeypatch, without, routine_index, pattern, only_exercise,
    ):
        """The two roles have different rep ranges, so this repeat was saved instead of refused."""
        from utils.plan_generator import get_generator_routine_names

        monkeypatch.setattr("utils.plan_generator.random.uniform", lambda _low, _high: 0)
        self._four_day_catalog(
            exercise_factory, "Bicep Curl", "Skull Crusher", "Lateral Raise", "Rear Delt Raise", without=without,
        )
        self._use_units(client, "metric")

        result = self._post(client, **self.FOUR_DAYS, overwrite=True)

        routines = get_generator_routine_names(4, "gym")
        self._assert_saved(result, {routine: routine for routine in routines})
        affected = routines[routine_index]
        assert [
            (row["role"], row["exercise"]) for row in result["routines"][affected] if row["pattern"] == pattern
        ] == [("main", only_exercise)]
        assert {routine: len(rows) for routine, rows in result["routines"].items()} == {
            routine: 5 if routine == affected else 6 for routine in routines
        }

    @pytest.mark.parametrize("system", ["metric", "imperial"])
    @pytest.mark.parametrize("merge_mode", [False, True], ids=["append", "merge"])
    def test_saving_beside_an_existing_routine_never_repeats_an_exercise(
        self, client, exercise_factory, workout_plan_factory, workout_log_factory, monkeypatch,
        merge_mode, system,
    ):
        from utils.plan_generator import get_generator_routine_names

        monkeypatch.setattr("utils.plan_generator.random.uniform", lambda _low, _high: 0)
        self._four_day_catalog(exercise_factory, "Bicep Curl")
        self._use_units(client, system)
        routines = get_generator_routine_names(4, "gym")
        upper_2 = routines[2]
        plan_id = workout_plan_factory("Lat Pulldown", routine=upper_2)
        workout_log_factory(plan_id, routine=upper_2, exercise="Lat Pulldown")
        before_plan, before_logs = self._stored_rows()

        result = self._post(client, **self.FOUR_DAYS, overwrite=False, merge_mode=merge_mode)

        saved_names = {routine: routine for routine in routines}
        saved_names[upper_2] = f"{upper_2}_gen1"
        self._assert_saved(result, saved_names)
        for routine in (routines[0], upper_2):
            assert [name for _, name in self._isolation_slots(result, routine)] == ["Bicep Curl"]
        # Merge skips the pattern that the existing row already covers. Append does not.
        added = [row["exercise"] for row in result["routines"][upper_2]]
        assert ("Lat Pulldown" in added) is not merge_mode
        stored_plan, stored_logs = self._stored_rows()
        assert [row for row in stored_plan if row["routine"] == upper_2] == before_plan
        assert stored_logs == before_logs

    @pytest.mark.parametrize("system", ["metric", "imperial"])
    def test_preferred_bodyweight_exercise_is_saved_once_per_routine_without_load(
        self, client, exercise_factory, monkeypatch, system,
    ):
        """Issue #1075 on top of #1084: each lower routine has two lower-isolation slots.

        A preferred Bodyweight exercise used to fill both. With no added load in
        either system the two rows were identical, and the plan was not saved.
        """
        from utils.plan_generator import get_generator_routine_names

        preferred = "Bodyweight Donkey Calf Raise"
        monkeypatch.setattr("utils.plan_generator.random.uniform", lambda _low, _high: 0)
        # Without a leg extension or leg curl, the preferred exercise wins the first slot too.
        self._four_day_catalog(
            exercise_factory, "Bicep Curl", "Skull Crusher", "Lateral Raise", "Rear Delt Raise",
            without=("Leg Extension", "Leg Curl"),
        )
        exercise_factory(preferred, equipment="Bodyweight")
        self._use_units(client, system)

        result = self._post(
            client, **self.FOUR_DAYS, overwrite=True,
            preferred_exercises={"lower_isolation": [preferred]},
        )

        routines = get_generator_routine_names(4, "gym")
        self._assert_saved(result, {routine: routine for routine in routines})
        for routine in (routines[1], routines[3]):
            first, second = [
                (row["exercise"], row["weight"])
                for row in result["routines"][routine] if row["pattern"] == "lower_isolation"
            ]
            assert first == (preferred, 0)
            assert second[0] == "Calf Raise"
            assert second[1] > 0


# --- #1100: the plan is replaced under a page that still shows the old rows -----------

# Enough catalog rows for a two-day gym Starter Plan to be generated and saved.
_STARTER_CATALOG = (
    "Deadlift", "Bench Press", "Barbell Row", "Squat", "Plank", "Leg Curl", "Bicep Curl",
    "Lat Pulldown", "Shoulder Press", "Hip Thrust", "Crunch", "Tricep Extension", "Calf Raise",
)


def _before_statement(monkeypatch, statement, action):
    """Run ``action`` once, in the request's own thread, just before its write starts.

    The request has finished its reads and holds no transaction then, so ``action``
    commits between the read and the write on any machine: no thread and no timing.
    The returned list is empty once ``action`` has run.
    """
    execute = DatabaseHandler.execute_query
    pending = [action]

    def run(db, query, *args, **kwargs):
        if pending and statement in " ".join(query.split()):
            pending.pop()()
        return execute(db, query, *args, **kwargs)

    monkeypatch.setattr(DatabaseHandler, "execute_query", run)
    return pending


class TestOverlappingAddExercise:
    """Two Add Exercise requests that both finish reading before either one writes (#1093)."""

    DUPLICATE_MESSAGE = "Exercise already exists in this routine."
    ADD = {
        "routine": "Push", "exercise": "Bench Press", "sets": 3,
        "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "rpe": 8, "weight": 80,
    }
    ADD_WITHOUT_EFFORT = {key: value for key, value in ADD.items() if key not in ("rir", "rpe")}

    @pytest.fixture
    def overlap(self, app, client, monkeypatch):
        """Post ``first``. When it reaches its insert, post ``second`` and wait for that reply.

        The second request runs in its own thread, because a request inside a request
        would replace the first one's write guard. The first continues only after the
        second has answered, so the order is the same on any machine.
        """
        def run(first, second):
            other = pinned_client(app)
            reply: Future[TestResponse] = Future()

            def send() -> None:
                try:
                    reply.set_result(other.post("/add_exercise", json=second))
                except BaseException as exc:
                    reply.set_exception(exc)

            def send_and_wait() -> None:
                thread = Thread(target=send, daemon=True)
                thread.start()
                thread.join(30)
                assert not thread.is_alive(), "The overlapping request did not finish"

            waiting = _before_statement(monkeypatch, "INSERT INTO user_selection", send_and_wait)
            response = client.post("/add_exercise", json=first)
            assert not waiting, "The first request never reached its insert"
            return response, reply.result(timeout=0)

        return run

    @pytest.mark.parametrize("legacy", [False, True], ids=["ordered", "legacy"])
    @pytest.mark.parametrize(
        ("first", "second"),
        [
            (ADD, {**ADD, "sets": 4}),
            (ADD, ADD),
            (ADD_WITHOUT_EFFORT, ADD_WITHOUT_EFFORT),
        ],
        ids=["other sets", "identical numbers", "no rir or rpe"],
    )
    def test_the_same_exercise_is_stored_once(
        self, overlap, clean_db, exercise_factory, first, second, legacy,
    ):
        exercise_factory("Bench Press")
        if legacy:
            clean_db.execute_query("ALTER TABLE user_selection DROP COLUMN exercise_order")

        first_reply, second_reply = overlap(first, second)

        # The second request was saved first, so the first one is the duplicate.
        assert second_reply.status_code == 200, second_reply.text
        assert first_reply.status_code == 400, first_reply.text
        error = first_reply.get_json()
        assert error["ok"] is False
        assert error["error"]["code"] == "VALIDATION_ERROR"
        assert error["error"]["message"] == error["message"] == self.DUPLICATE_MESSAGE
        assert not {"id", "peer_ids"}.intersection(error.get("data") or {})
        assert clean_db.fetch_all("SELECT id, sets FROM user_selection") == [
            {"id": second_reply.get_json()["data"]["id"], "sets": second["sets"]},
        ]

    def test_different_exercises_are_both_stored_with_their_own_order(
        self, overlap, clean_db, exercise_factory,
    ):
        exercise_factory("Bench Press")
        exercise_factory("Dips")

        first_reply, second_reply = overlap(self.ADD, {**self.ADD, "exercise": "Dips"})

        assert second_reply.status_code == 200, second_reply.text
        assert first_reply.status_code == 200, first_reply.text
        first_data, second_data = first_reply.get_json()["data"], second_reply.get_json()["data"]
        assert second_data["peer_ids"] == []
        assert first_data["peer_ids"] == [second_data["id"]]
        assert clean_db.fetch_all(
            "SELECT id, exercise, exercise_order FROM user_selection ORDER BY id",
        ) == [
            {"id": second_data["id"], "exercise": "Dips", "exercise_order": 1},
            {"id": first_data["id"], "exercise": "Bench Press", "exercise_order": 2},
        ]

    @pytest.mark.parametrize("legacy", [False, True], ids=["ordered", "legacy"])
    def test_an_insert_the_database_refuses_is_still_a_server_error(
        self, client, clean_db, exercise_factory, legacy,
    ):
        """Only a row that is already there is a duplicate. Any other failure stays a 500."""
        exercise_factory("Bench Press")
        if legacy:
            clean_db.execute_query("ALTER TABLE user_selection DROP COLUMN exercise_order")
        clean_db.execute_query(
            "CREATE TRIGGER refuse_plan_rows BEFORE INSERT ON user_selection "
            "BEGIN SELECT RAISE(ABORT, 'refused by the test'); END"
        )

        response = client.post("/add_exercise", json=self.ADD)

        assert response.status_code == 500, response.text
        error = response.get_json()
        assert error["ok"] is False
        assert error["error"]["code"] == "INTERNAL_ERROR"
        assert error["error"]["message"] == error["message"] == "Failed to add exercise"
        assert clean_db.fetch_all("SELECT id FROM user_selection") == []


class TestAddExerciseTextFields:
    """The routine must be text and the exercise must be an exact catalog name (#1051)."""

    ADD = {
        "routine": "Push", "exercise": "Bench Press", "sets": 3,
        "min_rep_range": 8, "max_rep_range": 12, "rir": 2, "rpe": 8, "weight": 80,
    }
    MISSING = "Error: Missing required fields."
    NOT_TEXT = "Error: Routine and exercise must be text."
    UNAVAILABLE = (
        "Error: This exercise is no longer available. Refresh the page and choose another exercise."
    )

    @pytest.fixture
    def saved_rows(self, clean_db, exercise_factory, workout_plan_factory):
        """Return a reader of the plan, which already holds one row in the routine."""
        exercise_factory("Bench Press")
        workout_plan_factory(exercise_name=exercise_factory("Dips"), routine="Push")
        return lambda: clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id")

    @staticmethod
    def _assert_refused(response, message):
        assert response.status_code == 400, response.text
        body = response.get_json()
        assert set(body) == {"ok", "status", "message", "error"}
        assert body["ok"] is False and body["status"] == "error"
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert body["error"]["message"] == body["message"] == message
        assert isinstance(body["error"]["requestId"], str)

    @pytest.mark.parametrize("field", ["routine", "exercise"])
    @pytest.mark.parametrize(("value", "message"), [
        (True, NOT_TEXT), (1, NOT_TEXT), (7, NOT_TEXT), (-2, NOT_TEXT), (2.5, NOT_TEXT),
        (["Bench Press"], NOT_TEXT), ({"name": "Push"}, NOT_TEXT),
        ([], MISSING), ({}, MISSING), (None, MISSING), (False, MISSING), (0, MISSING), ("", MISSING),
    ])
    def test_a_value_that_is_not_text_saves_nothing(self, client, saved_rows, field, value, message):
        before = saved_rows()

        response = client.post("/add_exercise", json={**self.ADD, field: value})

        self._assert_refused(response, message)
        assert saved_rows() == before

    @pytest.mark.parametrize("legacy", [False, True], ids=["ordered", "legacy"])
    @pytest.mark.parametrize(("exercise", "message"), [
        pytest.param("bench press", UNAVAILABLE, id="other capitals"),
        pytest.param("Bench Press ", UNAVAILABLE, id="trailing space"),
        pytest.param("Removed Press", UNAVAILABLE, id="not in the catalog"),
        pytest.param("7", UNAVAILABLE, id="text seven"),
        pytest.param("Dips", "Exercise already exists in this routine.", id="already in the routine"),
    ])
    def test_a_name_that_cannot_be_added_saves_nothing(
        self, client, clean_db, saved_rows, exercise, message, legacy,
    ):
        if legacy:
            clean_db.execute_query("ALTER TABLE user_selection DROP COLUMN exercise_order")
        before = saved_rows()

        response = client.post("/add_exercise", json={**self.ADD, "exercise": exercise})

        self._assert_refused(response, message)
        assert saved_rows() == before

    @pytest.mark.parametrize(
        ("value", "name"), [(7, "7"), (True, "1"), (-2, "-2"), (2.5, "2.5")],
    )
    def test_a_number_never_selects_the_exercise_named_like_it(
        self, client, saved_rows, exercise_factory, value, name,
    ):
        """SQLite would turn the number into that name. The name itself is still accepted."""
        exercise_factory(name)
        before = saved_rows()

        self._assert_refused(client.post("/add_exercise", json={**self.ADD, "exercise": value}), self.NOT_TEXT)
        assert saved_rows() == before

        accepted = client.post("/add_exercise", json={**self.ADD, "exercise": name})
        assert accepted.status_code == 200, accepted.text
        added = saved_rows()[len(before):]
        assert [(row["id"], row["routine"], row["exercise"]) for row in added] == [
            (accepted.get_json()["data"]["id"], "Push", name),
        ]

    @pytest.mark.parametrize("field", ["routine", "exercise"])
    @pytest.mark.parametrize("value", [7, ["Push"]], ids=["number", "array"])
    def test_a_value_that_is_not_text_is_refused_before_the_database_opens(
        self, monkeypatch, field, value,
    ):
        import utils.exercise_manager as exercise_manager

        def unexpected():
            raise AssertionError("The database was opened")

        monkeypatch.setattr(exercise_manager, "DatabaseHandler", unexpected)

        assert exercise_manager.ExerciseManager.add_exercise_with_id(
            **{**self.ADD, field: value},
        ) == self.NOT_TEXT

    @pytest.mark.parametrize("legacy", [False, True], ids=["ordered", "legacy"])
    def test_an_exercise_removed_just_before_the_insert_is_refused(
        self, client, clean_db, saved_rows, monkeypatch, legacy,
    ):
        """The catalog check is part of the insert, so nothing can commit between them."""
        from utils.exercise_manager import remove_exercise_by_name

        if legacy:
            clean_db.execute_query("ALTER TABLE user_selection DROP COLUMN exercise_order")
        before = saved_rows()
        waiting = _before_statement(
            monkeypatch, "INSERT INTO user_selection", lambda: remove_exercise_by_name("Bench Press"),
        )

        response = client.post("/add_exercise", json=self.ADD)

        assert not waiting, "The request never reached its insert"
        self._assert_refused(response, self.UNAVAILABLE)
        assert saved_rows() == before


class TestPlanReplacedUnderAnOpenPage:
    """Another tab replaced the plan. This page still sends the ids of the old rows."""

    # What each edit sends for the two rows the replacement removes, and the write
    # that a replacement can commit in front of.
    RACED_EDITS = {
        "replace": (
            "UPDATE user_selection SET exercise = ?",
            lambda removed: ("/replace_exercise", {"id": removed[0]}),
        ),
        "link": (
            "UPDATE user_selection SET superset_group = ? WHERE id IN",
            lambda removed: ("/api/superset/link", {"exercise_ids": removed}),
        ),
        "execution style": (
            "SET execution_style = ?",
            lambda removed: (
                "/api/execution_style", {"exercise_id": removed[0], "execution_style": "amrap"},
            ),
        ),
    }
    EDITS_OF_A_REMOVED_ROW = {
        **{name: request for name, (_, request) in RACED_EDITS.items()},
        "remove": lambda removed: ("/remove_exercise", {"id": removed[0]}),
        "unlink": lambda removed: ("/api/superset/unlink", {"exercise_id": removed[0]}),
    }

    @pytest.fixture(params=["restore", "clear", "starter"])
    def plan(self, request, clean_db, exercise_factory, workout_plan_factory):
        """Two rows that every replacement removes, and two that only a Starter Plan keeps."""
        from types import SimpleNamespace

        from utils import workout_plan_service
        from utils.plan_generator import generate_starter_plan, get_generator_routine_names
        from utils.program_backup import restore_backup_with_counts

        for name in _STARTER_CATALOG:
            exercise_factory(name)
        generated = get_generator_routine_names(2, "gym")[0]
        removed = [
            workout_plan_factory(exercise_name=exercise_factory(name), routine=generated)
            for name in ("Old Press", "Old Row")
        ]
        kept = [
            workout_plan_factory(exercise_name=exercise_factory(name), routine="Kept Routine")
            for name in ("Kept Press", "Kept Row")
        ]
        backup_id = create_backup("Before the replacement")["id"]
        replace = {
            "restore": lambda: restore_backup_with_counts(backup_id),
            "clear": workout_plan_service.clear_workout_plan,
            "starter": lambda: generate_starter_plan(
                training_days=2, environment="gym", persist=True, overwrite=True,
            ),
        }[request.param]
        return SimpleNamespace(removed=removed, kept=kept, replace=replace, generated=generated)

    @staticmethod
    def _rows():
        with DatabaseHandler() as db:
            return db.fetch_all("SELECT * FROM user_selection ORDER BY id")

    def _replace(self, plan):
        """Replace the plan and return its rows, none of which may be an old one."""
        plan.replace()
        rows = self._rows()
        assert not {row["id"] for row in rows} & set(plan.removed)
        return rows

    @staticmethod
    def _assert_not_found(response, message=None):
        assert response.status_code == 404, response.text
        body = response.get_json()
        assert body["ok"] is False
        assert body["error"]["code"] == "NOT_FOUND"
        if message is not None:
            assert body["error"]["message"] == message

    @pytest.mark.parametrize(
        "updates",
        [{"weight": 99.5}, {"sets": 5}, {"max_rep_range": 10}, {"rir": 1, "rpe": 9}],
        ids=["weight", "sets", "reps", "effort"],
    )
    def test_inline_edit_of_a_removed_row_is_refused_and_saves_nothing(self, client, plan, updates):
        from routes.workout_plan import PLAN_ROW_GONE_MESSAGE

        after_replacement = self._replace(plan)

        response = client.post("/update_exercise", json={"id": plan.removed[0], "updates": updates})

        self._assert_not_found(response, PLAN_ROW_GONE_MESSAGE)
        assert self._rows() == after_replacement

    def test_reorder_of_removed_rows_is_refused_and_saves_nothing(self, client, plan):
        from routes.workout_plan import PLAN_ORDER_ROW_GONE_MESSAGE

        after_replacement = self._replace(plan)

        response = client.post("/update_exercise_order", json=[
            {"id": plan.removed[0], "order": 41},
            {"id": plan.removed[1], "order": 42},
        ])

        self._assert_not_found(response, PLAN_ORDER_ROW_GONE_MESSAGE)
        assert self._rows() == after_replacement

    @pytest.mark.parametrize("plan", ["starter"], indirect=True)
    @pytest.mark.parametrize("missing_first", [True, False], ids=["missing first", "missing last"])
    def test_reorder_naming_a_removed_row_changes_no_position(self, client, plan, missing_first):
        """The kept rows are in the batch too. Their positions must not be saved alone."""
        after_replacement = self._replace(plan)
        entries = [
            {"id": plan.kept[0], "order": 41},
            {"id": plan.kept[1], "order": 42},
        ]
        entries.insert(0 if missing_first else 2, {"id": plan.removed[0], "order": 43})

        response = client.post("/update_exercise_order", json=entries)

        self._assert_not_found(response)
        assert self._rows() == after_replacement

    @pytest.mark.parametrize("plan", ["starter"], indirect=True)
    def test_reorder_naming_a_row_removed_by_hand_changes_no_position(self, client, plan):
        """The second cause in #1100 needs no replacement: one ordinary removal is enough."""
        from utils import workout_plan_service

        workout_plan_service.remove_plan_exercise(plan.removed[0])
        before = self._rows()

        response = client.post("/update_exercise_order", json=[
            {"id": plan.removed[1], "order": 41},
            {"id": plan.removed[0], "order": 42},
        ])

        self._assert_not_found(response)
        assert self._rows() == before

    @pytest.mark.parametrize("edit", RACED_EDITS)
    def test_replacement_committed_between_an_edits_read_and_its_write(
        self, client, plan, monkeypatch, edit,
    ):
        statement, request_for = self.RACED_EDITS[edit]
        after_replacement = []
        waiting = _before_statement(
            monkeypatch, statement, lambda: after_replacement.append(self._replace(plan)),
        )
        url, body = request_for(plan.removed)

        response = client.post(url, json=body)

        assert not waiting, "The request never reached its write"
        self._assert_not_found(response)
        assert self._rows() == after_replacement[0]

    # The Workout Log page holds ids too. Every replacement deletes the log rows
    # of the plan rows it removes.
    RACED_LOG_EDITS = {
        "scored value": (
            "UPDATE workout_log SET scored_weight = ?",
            lambda log_id: ("/update_workout_log", {"id": log_id, "updates": {"scored_weight": 61.5}}),
        ),
        "progression date": (
            "UPDATE workout_log SET last_progression_date = ?",
            lambda log_id: ("/update_progression_date", {"id": log_id, "date": "2026-12-29"}),
        ),
    }

    @staticmethod
    def _logs():
        with DatabaseHandler() as db:
            return db.fetch_all("SELECT * FROM workout_log ORDER BY id")

    @pytest.fixture
    def log_id(self, plan, clean_db, workout_log_factory):
        """A scored log of a plan row that every replacement removes."""
        workout_log_factory(plan_id=plan.removed[0], routine=plan.generated, exercise="Old Press")
        return clean_db.fetch_one("SELECT MAX(id) AS id FROM workout_log")["id"]

    @pytest.mark.parametrize("edit", RACED_LOG_EDITS)
    def test_replacement_committed_between_a_log_edits_read_and_its_write(
        self, client, plan, log_id, monkeypatch, edit,
    ):
        statement, request_for = self.RACED_LOG_EDITS[edit]
        learned = []

        def replace():
            self._replace(plan)
            assert self._logs() == []
            with DatabaseHandler() as db:
                learned.append(db.fetch_all("SELECT * FROM learned_strength_calibrations"))

        waiting = _before_statement(monkeypatch, statement, replace)
        url, body = request_for(log_id)

        response = client.post(url, json=body)

        assert not waiting, "The request never reached its write"
        self._assert_not_found(response)
        assert self._logs() == []
        # A score that was not saved teaches nothing.
        with DatabaseHandler() as db:
            assert db.fetch_all("SELECT * FROM learned_strength_calibrations") == learned[0]

    @pytest.mark.parametrize(
        "plan, keeps_other_log",
        [("restore", False), ("clear", False), ("starter", True)],
        indirect=["plan"],
    )
    def test_replacement_between_log_delete_lookup_and_write_preserves_reset(
        self, client, plan, keeps_other_log, log_id, monkeypatch, clean_db,
        workout_plan_factory, workout_log_factory,
    ):
        """A missed delete must not learn again from a score the Starter Plan kept."""
        from utils.strength_calibration import (
            reset_calibration_for_exercise,
            update_calibration_for_exercise,
        )

        exercise = "Old Press"
        other = workout_plan_factory(exercise_name=exercise, routine="Kept Routine")
        other_log = workout_log_factory(plan_id=other, routine="Kept Routine", exercise=exercise)
        assert update_calibration_for_exercise(exercise, db=clean_db)
        reset_calibration_for_exercise(exercise, db=clean_db)

        learned = "SELECT * FROM learned_strength_calibrations"
        assert clean_db.fetch_all(learned) == []
        other_score = clean_db.fetch_one("SELECT * FROM workout_log WHERE id = ?", (other_log,))
        assert other_score is not None
        remaining = [other_score] if keeps_other_log else []

        def replace():
            self._replace(plan)
            assert self._logs() == remaining
            assert clean_db.fetch_all(learned) == []

        waiting = _before_statement(monkeypatch, "DELETE FROM workout_log WHERE id = ?", replace)

        response = client.post("/delete_workout_log", json={"id": log_id})

        assert not waiting, "The request never reached its delete"
        self._assert_not_found(response)
        assert self._logs() == remaining
        assert clean_db.fetch_all(learned) == []

    @pytest.mark.parametrize("edit", [*RACED_LOG_EDITS, "delete"])
    def test_every_log_edit_of_a_removed_entry_is_refused(self, client, plan, log_id, edit):
        """These already answered 404 before #1100. They must keep doing so."""
        self._replace(plan)
        assert self._logs() == []
        url, body = (
            ("/delete_workout_log", {"id": log_id}) if edit == "delete"
            else self.RACED_LOG_EDITS[edit][1](log_id)
        )

        response = client.post(url, json=body)

        self._assert_not_found(response)
        assert self._logs() == []

    @pytest.mark.parametrize("plan", ["starter"], indirect=True)
    def test_link_that_reaches_one_row_of_two_links_neither(self, client, plan, monkeypatch):
        from utils import workout_plan_service

        waiting = _before_statement(
            monkeypatch,
            self.RACED_EDITS["link"][0],
            lambda: workout_plan_service.remove_plan_exercise(plan.removed[1]),
        )

        response = client.post("/api/superset/link", json={"exercise_ids": plan.removed})

        assert not waiting, "The request never reached its write"
        self._assert_not_found(response)
        [survivor] = [row for row in self._rows() if row["id"] == plan.removed[0]]
        assert survivor["superset_group"] is None

    @pytest.mark.parametrize("edit", EDITS_OF_A_REMOVED_ROW)
    def test_every_other_edit_of_a_removed_row_is_refused(self, client, plan, edit):
        """These already answered 404 before #1100. They must keep doing so."""
        after_replacement = self._replace(plan)
        url, body = self.EDITS_OF_A_REMOVED_ROW[edit](plan.removed)

        response = client.post(url, json=body)

        self._assert_not_found(response)
        assert self._rows() == after_replacement

    @pytest.mark.parametrize("plan", ["starter"], indirect=True)
    def test_edits_in_a_routine_the_starter_plan_did_not_touch_are_still_saved(self, client, plan):
        self._replace(plan)
        first, second = plan.kept

        def stored(row_id):
            [row] = [row for row in self._rows() if row["id"] == row_id]
            return row

        def ok(response):
            assert response.status_code == 200, response.text
            assert response.get_json()["ok"] is True

        ok(client.post("/update_exercise", json={"id": first, "updates": {"weight": 99.5}}))
        assert stored(first)["weight"] == 99.5

        ok(client.post("/update_exercise_order", json=[
            {"id": first, "order": 42}, {"id": second, "order": 41},
        ]))
        assert (stored(first)["exercise_order"], stored(second)["exercise_order"]) == (42, 41)

        ok(client.post("/api/superset/link", json={"exercise_ids": [first, second]}))
        assert stored(first)["superset_group"] == stored(second)["superset_group"] is not None

        ok(client.post("/api/superset/unlink", json={"exercise_id": first}))
        assert stored(first)["superset_group"] is stored(second)["superset_group"] is None

        ok(client.post("/api/execution_style", json={"exercise_id": first, "execution_style": "amrap"}))
        assert stored(first)["execution_style"] == "amrap"

        ok(client.post("/replace_exercise", json={"id": second}))
        assert stored(second)["exercise"] != "Kept Row"
