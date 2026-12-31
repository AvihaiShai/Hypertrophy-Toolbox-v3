import re
import sqlite3
from pathlib import Path

import pytest


XHR_HEADERS = {
    "Accept": "application/json",
    "X-Requested-With": "XMLHttpRequest",
}

# A stamp no request can write, so an overwrite with the same values still shows.
STORED_STAMP = "2020-01-01 00:00:00"
LIFT_ROWS_SQL = "SELECT id, lift_key, weight_kg, reps, updated_at FROM user_profile_lifts ORDER BY id"
PREFERENCE_ROWS_SQL = "SELECT id, tier, rep_range, updated_at FROM user_profile_preferences ORDER BY id"


def _fresh_rows(db_path, query):
    """Read full rows on a new connection, outside every handler the app opened."""
    connection = sqlite3.connect(db_path)
    try:
        return [tuple(row) for row in connection.execute(query).fetchall()]
    finally:
        connection.close()


def _seed_stored_lifts(db):
    for lift_key, weight_kg, reps in (
        ("barbell_bench_press", 100, 5),
        ("barbell_back_squat", 140, 5),
    ):
        db.execute_query(
            "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) VALUES (?, ?, ?, ?)",
            (lift_key, weight_kg, reps, STORED_STAMP),
        )


def _seed_stored_preferences(db):
    for tier in ("complex", "accessory", "isolated"):
        db.execute_query(
            "INSERT INTO user_profile_preferences (tier, rep_range, updated_at) VALUES (?, 'heavy', ?)",
            (tier, STORED_STAMP),
        )


def assert_success(payload):
    assert payload["ok"] is True
    assert payload["status"] == "success"


def assert_error(payload, code):
    assert payload["ok"] is False
    assert payload["status"] == "error"
    assert payload["error"]["code"] == code


def test_user_profile_page_renders_with_saved_values(client, clean_db):
    clean_db.execute_query(
        """
        INSERT INTO user_profile (
            id, gender, age, height_cm, weight_kg, experience_years, updated_at
        )
        VALUES (1, 'Other', 30, 180, 80, 5, CURRENT_TIMESTAMP)
        """
    )
    clean_db.execute_query(
        """
        INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at)
        VALUES ('barbell_bench_press', 100, 5, CURRENT_TIMESTAMP)
        """
    )

    response = client.get("/user_profile")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "User Profile" in html
    assert "Barbell Bench Press" in html
    assert "Dumbbell Bench Press" in html
    assert 'id="nav-user-profile"' in html
    assert 'value="100.0"' in html


def test_save_user_profile_upserts_demographics(client, clean_db):
    response = client.post(
        "/api/user_profile",
        json={
            "gender": "F",
            "age": 30,
            "height_cm": 180,
            "weight_kg": 80,
            "experience_years": 5,
        },
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert payload["data"]["id"] == 1
    assert payload["data"]["age"] == 30

    response = client.post(
        "/api/user_profile",
        json={"gender": "M", "age": 31},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    row = clean_db.fetch_one("SELECT id, gender, age FROM user_profile")
    assert row == {"id": 1, "gender": "M", "age": 31}


def test_save_user_profile_rejects_other_gender(client, clean_db):
    response = client.post(
        "/api/user_profile",
        json={"gender": "Other"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    assert_error(response.get_json(), "VALIDATION_ERROR")


def test_save_user_profile_rejects_invalid_ranges(client, clean_db):
    response = client.post(
        "/api/user_profile",
        json={"age": 101},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    assert_error(response.get_json(), "VALIDATION_ERROR")


def test_save_user_profile_lifts_accepts_many_and_clears_nulls(client, clean_db):
    response = client.post(
        "/api/user_profile/lifts",
        json=[
            {"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5},
            {"lift_key": "bodyweight_pullups", "weight_kg": 0, "reps": 12},
        ],
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert len(payload["data"]) == 2

    response = client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "barbell_bench_press", "weight_kg": None, "reps": None}],
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    row = clean_db.fetch_one(
        "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?",
        ("barbell_bench_press",),
    )
    assert row == {"weight_kg": None, "reps": None}


def test_save_user_profile_lifts_accepts_new_split_and_added_slugs(
    client, clean_db
):
    """Issue #6 + #9: every newly added slug must be accepted by the API."""
    new_slugs = [
        "conventional_deadlift",
        "dumbbell_bench_press",
        "incline_bench_press",
        "smith_machine_bench_press",
        "machine_chest_press",
        "dumbbell_fly",
        "machine_row",
        "bodyweight_chinups",
        "dumbbell_shoulder_press",
        "machine_shoulder_press",
        "arnold_press",
        "face_pulls",
        "barbell_shrugs",
        "dumbbell_curl",
        "preacher_curl",
        "incline_dumbbell_curl",
        "skull_crusher",
        "jm_press",
        "leg_press",
        "dumbbell_squat",
        "dumbbell_lunge",
        "dumbbell_step_up",
        "hip_thrust",
        "stiff_leg_deadlift",
        "good_morning",
        "single_leg_rdl",
        "standing_calf_raise",
        "machine_hip_abduction",
        "cable_crunch",
        "machine_crunch",
        "weighted_crunch",
        "cable_woodchop",
        "side_bend",
        "back_extension",
    ]
    response = client.post(
        "/api/user_profile/lifts",
        json=[
            {"lift_key": slug, "weight_kg": 50, "reps": 5} for slug in new_slugs
        ],
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert len(payload["data"]) == len(new_slugs)


def test_opening_profile_and_configuration_never_creates_settings(client, clean_db):
    def assert_empty():
        assert clean_db.fetch_one("SELECT 1 FROM user_profile") is None
        assert clean_db.fetch_one("SELECT 1 FROM user_profile_preferences") is None
        assert clean_db.fetch_one("SELECT 1 FROM user_profile_lifts") is None
        assert clean_db.fetch_one("SELECT 1 FROM user_calibration_settings") is None
        assert clean_db.fetch_one("SELECT 1 FROM fatigue_context_settings") is None

    assert_empty()
    for path in ("/user_profile", "/configuration", "/configuration"):
        response = client.get(path)
        assert response.status_code == 200
        assert_empty()
        html = response.get_data(as_text=True)
        settings = path == "/configuration"
        for field in ("week_start", "measurement_system", "allow_related_exercise_learning",
                      "fatigue_context_enabled", "fatigue_context_source", "fatigue_context_period"):
            assert html.count(f'name="{field}"') == int(settings), field
        assert html.count('name="calibration_mode"') == (2 if settings else 0)
        assert ("data-calibration-review" in html) is not settings
        if settings:
            for value in ("monday", "both", "this_week"):
                assert re.search(fr'<option[^>]*value="{value}"[^>]*\bselected\b', html)
            assert "This week (Mon–Sun)" in html
            assert not re.search(r'name="fatigue_context_enabled"[^>]*\bchecked\b', html)
            assert 'value="imperial" selected' not in html
            assert "Review learned lifts" in html
        else:
            assert "Calibration settings" in html
    assert client.post("/configuration").status_code == 405


@pytest.mark.parametrize("getter", ["get_calibration_settings", "get_fatigue_context_settings"])
def test_failed_advice_read_is_isolated_and_retry_shows_saved_values(client, clean_db, monkeypatch, getter):
    def unavailable(*args, **kwargs):
        raise RuntimeError("unavailable")

    assert client.post("/api/user_profile/week_start", json={"week_start": "saturday"}).status_code == 200
    with monkeypatch.context() as patch:
        patch.setattr(f"routes.user_profile.{getter}", unavailable)
        assert client.get("/user_profile").status_code == 200
        response = client.get("/configuration")
        assert response.status_code == 500
        assert b'name="week_start"' not in response.data
    assert "This week (Sat–Fri)" in client.get("/configuration").get_data(as_text=True)


def test_configuration_skips_profile_coverage_and_preserves_choices_after_age_edit(client, clean_db, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Configuration should not compute lift coverage")

    monkeypatch.setattr("routes.user_profile.muscle_coverage_state", unexpected)
    for path, data in (
        ("measurement_system", {"measurement_system": "imperial"}),
        ("week_start", {"week_start": "saturday"}),
        ("calibration_settings", {"mode": "suggest", "allow_related_exercise_learning": True}),
        ("fatigue_context_settings", {"enabled": True, "context_source": "logged", "context_period": "last_4_weeks"}),
    ):
        assert client.post(f"/api/user_profile/{path}", json=data).status_code == 200
    for age in (None, 34):
        if age:
            assert client.post("/api/user_profile", json={"age": age}).status_code == 200
        html = client.get("/configuration").get_data(as_text=True)
        for value in ("imperial", "saturday", "logged", "last_4_weeks"):
            assert re.search(fr'<option[^>]*value="{value}"[^>]*\bselected\b', html)
        for attr in ('value="suggest"', 'name="allow_related_exercise_learning"', 'name="fatigue_context_enabled"'):
            assert re.search(fr'{attr}[^>]*\bchecked\b', html)
        assert "This week (Sat–Fri)" in html


def test_configuration_renders_calibration_off_by_default(client, clean_db):
    """The Learned Calibration section renders with `off` selected when no
    settings row exists (default-off regression guard)."""
    response = client.get("/configuration")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Learned Calibration" in html
    assert 'name="calibration_mode"' in html
    assert 'name="allow_related_exercise_learning"' in html
    # `off` radio is checked, `suggest` is not.
    assert 'value="off" checked' in html
    assert 'value="suggest" checked' not in html
    assert re.search(r'name="allow_related_exercise_learning"[^>]*\bdisabled\b', html)


def test_profile_page_renders_calibration_review_surface(client, clean_db):
    """The Phase 2B review surface (lists + bulk controls) renders on the page;
    JS hydrates it from the dashboard endpoint."""
    html = client.get("/user_profile").get_data(as_text=True)
    assert "data-calibration-review" in html
    assert "Learned calibrations" in html
    assert "Ignored related transfers" in html
    assert "data-reset-all-calibration" in html
    assert "data-clear-ignored-transfers" in html


def test_configuration_reflects_suggest_mode(client, clean_db):
    """Enabling `suggest` is reflected in the rendered control state."""
    client.post(
        "/api/user_profile/calibration_settings",
        json={"mode": "suggest", "allow_related_exercise_learning": True},
    )

    html = client.get("/configuration").get_data(as_text=True)
    assert 'value="suggest" checked' in html
    assert 'value="off" checked' not in html
    assert 'name="allow_related_exercise_learning" checked' in html


def test_user_profile_page_renders_grouped_questionnaire(client, clean_db):
    """Issue #11 + Issue #24: the questionnaire renders muscle-group headings
    and every new label from Issue #6, partitioned across the anterior +
    posterior cards introduced in Issue #24."""
    response = client.get("/user_profile")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    # Issue #24 — original "Back" → "Upper Back"; "Shoulders" splits into
    # "Front Shoulders" + "Rear Shoulders / Traps"; "Legs — Quads & Glutes"
    # splits into "Quads" (anterior) + `hip_thrust` moved to "Glutes / Hip"
    # (posterior); "Legs — Hamstrings" → "Hamstrings".
    expected_groups = [
        "Chest",
        "Front Shoulders",
        "Biceps",
        "Core / Abs",
        "Quads",
        "Upper Back",
        "Rear Shoulders / Traps",
        "Triceps",
        "Lower Back",
        "Glutes / Hip",
        "Hamstrings",
        "Calves",
    ]
    for group in expected_groups:
        assert (
            f'class="reference-lift-group-title">{group}<' in html
        ), f"missing group heading for {group!r}"
    # Both anterior + posterior cards must render with the standard data-section
    # hooks the bodymap / E2E tests rely on.
    assert 'data-section="reference lifts anterior"' in html
    assert 'data-section="reference lifts posterior"' in html

    expected_labels = [
        "Dumbbell Bench Press",
        "Incline Barbell Bench Press",
        "Incline Dumbbell Bench Press",
        "Dumbbell Bulgarian Split Squat",
        "Dumbbell Reverse Lunge",
        "Smith Machine Bench Press",
        "Machine Chest Press",
        "Dumbbell Fly",
        "Machine Row",
        "Bodyweight Chin-ups",
        "Dumbbell Shoulder Press",
        "Machine Shoulder Press",
        "Arnold Press",
        "Face Pulls",
        "Barbell Shrugs",
        "Dumbbell Curl",
        "Preacher Curl (EZ Bar)",
        "Incline Dumbbell Curl",
        "Skull Crusher (EZ Bar / Barbell)",
        "JM Press",
        "Leg Press",
        "Dumbbell Squat",
        "Dumbbell Lunge",
        "Dumbbell Step-Up",
        "Hip Thrust",
        "Romanian Deadlift",
        "Conventional Deadlift",
        "Stiff-Leg Deadlift",
        "Good Morning",
        "Single-Leg RDL",
        "Standing Calf Raise",
        "Machine Hip Abduction",
        "Cable Crunch",
        "Machine Crunch",
        "Weighted Crunch",
        "Cable Woodchop",
        "Side Bend",
        "Back Extension",
    ]
    for label in expected_labels:
        assert label in html, f"missing label {label!r}"
    assert "Incline Barbell/Dumbbell Bench Press" not in html
    assert "Incline Bench Press<" not in html


def test_save_user_profile_lifts_rejects_unknown_lift_key(client, clean_db):
    response = client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "benchish", "weight_kg": 100, "reps": 5}],
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    assert_error(response.get_json(), "VALIDATION_ERROR")


def test_save_user_profile_preferences_upserts_tiers(client, clean_db):
    response = client.post(
        "/api/user_profile/preferences",
        json={"complex": "heavy", "accessory": "moderate", "isolated": "light"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert payload["data"]["complex"] == "heavy"

    response = client.post(
        "/api/user_profile/preferences",
        json={"complex": "moderate"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    row = clean_db.fetch_one(
        "SELECT rep_range FROM user_profile_preferences WHERE tier = ?",
        ("complex",),
    )
    assert row["rep_range"] == "moderate"


def test_save_user_profile_preferences_rejects_invalid_values(client, clean_db):
    response = client.post(
        "/api/user_profile/preferences",
        json={"complex": "medium"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    assert_error(response.get_json(), "VALIDATION_ERROR")


@pytest.mark.parametrize(
    ("later_entry", "message"),
    [
        (
            {"lift_key": "barbell_back_squat", "weight_kg": 5000, "reps": 4},
            "weight_kg must be between 0 and 1000",
        ),
        (
            {"lift_key": "barbell_back_squat", "weight_kg": 150, "reps": 101},
            "reps must be between 0 and 100",
        ),
        ({"lift_key": "benchish", "weight_kg": 150, "reps": 4}, "Unknown lift_key"),
        ("barbell_back_squat", "Each lift entry must be an object"),
    ],
    ids=["weight-out-of-range", "reps-out-of-range", "unknown-lift-key", "not-an-object"],
)
def test_save_user_profile_lifts_rejects_a_later_entry_before_any_write(
    client, clean_db, test_db_path, later_entry, message
):
    """#957 N2: a payload is validated whole, so a bad later entry saves nothing."""
    _seed_stored_lifts(clean_db)
    before = _fresh_rows(test_db_path, LIFT_ROWS_SQL)

    response = client.post(
        "/api/user_profile/lifts",
        json=[
            {"lift_key": "barbell_bench_press", "weight_kg": 110, "reps": 6},
            {"lift_key": "conventional_deadlift", "weight_kg": 180, "reps": 3},
            later_entry,
        ],
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error(payload, "VALIDATION_ERROR")
    assert payload["message"] == message
    assert payload["error"]["message"] == message
    assert _fresh_rows(test_db_path, LIFT_ROWS_SQL) == before


def test_save_user_profile_lifts_rolls_back_the_whole_payload_on_a_database_failure(
    client, clean_db, test_db_path
):
    """#957 N2: a database failure on a later lift leaves every stored lift as it was."""
    _seed_stored_lifts(clean_db)
    clean_db.execute_query(
        """
        CREATE TRIGGER force_squat_write_failure
        BEFORE UPDATE ON user_profile_lifts
        WHEN NEW.lift_key = 'barbell_back_squat'
        BEGIN
            SELECT RAISE(ABORT, 'forced lift write failure');
        END
        """
    )
    before = _fresh_rows(test_db_path, LIFT_ROWS_SQL)

    response = client.post(
        "/api/user_profile/lifts",
        json=[
            {"lift_key": "barbell_bench_press", "weight_kg": 110, "reps": 6},
            {"lift_key": "conventional_deadlift", "weight_kg": 180, "reps": 3},
            {"lift_key": "barbell_back_squat", "weight_kg": 150, "reps": 4},
        ],
        headers=XHR_HEADERS,
    )

    assert response.status_code == 500
    payload = response.get_json()
    assert_error(payload, "INTERNAL_ERROR")
    assert payload["message"] == "Failed to save reference lifts"
    assert _fresh_rows(test_db_path, LIFT_ROWS_SQL) == before


def test_save_user_profile_lifts_reply_lists_every_entry_in_request_order(
    client, clean_db, test_db_path
):
    """#957 R2: the reply follows the payload row by row, repeats included."""
    response = client.post(
        "/api/user_profile/lifts",
        json={
            "lifts": [
                {"lift_key": "barbell_back_squat", "weight_kg": "150", "reps": 4},
                {"lift_key": "barbell_bench_press", "weight_kg": 110, "reps": ""},
                {"lift_key": "barbell_back_squat", "weight_kg": 155.5, "reps": "3"},
            ]
        },
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert payload["message"] == "Reference lifts saved"
    assert payload["data"] == [
        {"lift_key": "barbell_back_squat", "weight_kg": 150.0, "reps": 4},
        {"lift_key": "barbell_bench_press", "weight_kg": 110.0, "reps": None},
        {"lift_key": "barbell_back_squat", "weight_kg": 155.5, "reps": 3},
    ]
    stored = {
        lift_key: (weight_kg, reps)
        for _id, lift_key, weight_kg, reps, _stamp in _fresh_rows(test_db_path, LIFT_ROWS_SQL)
    }
    assert stored == {
        "barbell_back_squat": (155.5, 3),
        "barbell_bench_press": (110.0, None),
    }


def test_save_user_profile_preferences_replies_with_every_saved_tier(
    client, clean_db, test_db_path
):
    _seed_stored_preferences(clean_db)

    response = client.post(
        "/api/user_profile/preferences",
        json={"complex": " moderate ", "accessory": "light", "isolated": "heavy"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert payload["message"] == "Preferences saved"
    assert payload["data"] == {"complex": "moderate", "accessory": "light", "isolated": "heavy"}
    stored = {
        tier: rep_range
        for _id, tier, rep_range, _stamp in _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL)
    }
    assert stored == {"complex": "moderate", "accessory": "light", "isolated": "heavy"}


@pytest.mark.parametrize("later_rep_range", ["medium", None], ids=["unknown-value", "null"])
def test_save_user_profile_preferences_rejects_a_later_tier_before_any_write(
    client, clean_db, test_db_path, later_rep_range
):
    """#957 S2: a payload is validated whole, so a bad later tier saves nothing."""
    _seed_stored_preferences(clean_db)
    before = _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL)

    # The test client sorts keys, so "isolated" is the last tier the route reads.
    response = client.post(
        "/api/user_profile/preferences",
        json={"accessory": "light", "complex": "moderate", "isolated": later_rep_range},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert_error(payload, "VALIDATION_ERROR")
    assert payload["message"] == "rep_range must be heavy, moderate, or light"
    assert _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL) == before


def test_save_user_profile_preferences_rolls_back_every_tier_on_a_database_failure(
    client, clean_db, test_db_path
):
    """#957 S2: a database failure on a later tier leaves every stored tier as it was."""
    _seed_stored_preferences(clean_db)
    clean_db.execute_query(
        """
        CREATE TRIGGER force_isolated_write_failure
        BEFORE UPDATE ON user_profile_preferences
        WHEN NEW.tier = 'isolated'
        BEGIN
            SELECT RAISE(ABORT, 'forced preference write failure');
        END
        """
    )
    before = _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL)

    response = client.post(
        "/api/user_profile/preferences",
        json={"accessory": "light", "complex": "moderate", "isolated": "light"},
        headers=XHR_HEADERS,
    )

    assert response.status_code == 500
    payload = response.get_json()
    assert_error(payload, "INTERNAL_ERROR")
    assert payload["message"] == "Failed to save preferences"
    assert _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL) == before


def test_estimate_endpoint_returns_profile_estimate(
    client, clean_db, exercise_factory
):
    exercise_factory(
        "EZ Bar Preacher Curl",
        primary_muscle_group="Biceps",
        equipment="Barbell",
        mechanic="Isolation",
    )
    client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "preacher_curl", "weight_kg": 35, "reps": 8}],
        headers=XHR_HEADERS,
    )

    response = client.get(
        "/api/user_profile/estimate?exercise=EZ%20Bar%20Preacher%20Curl",
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert payload["data"]["source"] == "profile"
    assert payload["data"]["reason"] == "profile"
    # Issue #14: iso→iso direct match no longer applies the isolated tier
    # ratio twice. Epley(35,8) ≈ 44.33 × 1.00 (iso/iso) × 0.65 (light) ≈
    # 28.82 → barbell isolated rounding → 28.75 (was 11.25 pre-fix).
    assert payload["data"]["weight"] == 28.75


def test_estimate_endpoint_prefers_last_logged_set(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    exercise_factory("Barbell Bench Press", primary_muscle_group="Chest", equipment="Barbell")
    client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5}],
        headers=XHR_HEADERS,
    )
    plan_id = workout_plan_factory(exercise_name="Barbell Bench Press", weight=80)
    workout_log_factory(
        plan_id=plan_id,
        exercise="Barbell Bench Press",
        planned_sets=4,
        planned_weight=80,
        scored_weight=82.5,
    )

    response = client.get(
        "/api/user_profile/estimate?exercise=Barbell%20Bench%20Press",
        headers=XHR_HEADERS,
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["source"] == "log"
    assert payload["data"]["reason"] == "log"
    assert payload["data"]["weight"] == 82.5
    assert payload["data"]["sets"] == 4


def test_estimate_endpoint_returns_default_for_missing_exercise(client, clean_db):
    response = client.get("/api/user_profile/estimate", headers=XHR_HEADERS)

    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    assert payload["data"]["source"] == "default"
    assert payload["data"]["reason"] == "default_missing"


ESTIMATE_KEYS = {
    "weight", "sets", "min_rep", "max_rep", "rir", "rpe", "source", "reason", "is_dumbbell", "trace",
}


def _estimate_data(client, exercise):
    response = client.get(
        "/api/user_profile/estimate", query_string={"exercise": exercise}, headers=XHR_HEADERS
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert_success(payload)
    return payload["data"]


def test_estimate_endpoint_defaults_bodyweight_to_no_added_weight(client, clean_db, exercise_factory):
    """#1076: only the weight differs from another exercise's default. The reply keeps its keys."""
    bodyweight = _estimate_data(client, exercise_factory("Incline Push Up", equipment="Bodyweight"))
    barbell = _estimate_data(client, exercise_factory("Barbell Squat", equipment="Barbell"))

    assert bodyweight["weight"] == 0
    assert barbell["weight"] == 25.0
    for data in (bodyweight, barbell):
        assert (data["source"], data["reason"]) == ("default", "default_no_reference")
        assert (data["sets"], data["min_rep"], data["max_rep"], data["rir"], data["rpe"]) == (3, 6, 8, 3, 7)
        # The advisory block is added only when its own setting is on.
        assert set(data) - {"fatigue_context"} == ESTIMATE_KEYS
    assert set(bodyweight) == set(barbell)


@pytest.mark.parametrize("equipment,expected_weight", [("Trx", 0.0), ("Vitruvian", 25.0)])
def test_estimate_endpoint_defaults_excluded_equipment(
    client, clean_db, exercise_factory, equipment, expected_weight,
):
    data = _estimate_data(client, exercise_factory("Training Row", equipment=equipment))

    assert data["weight"] == expected_weight
    assert (data["source"], data["reason"]) == ("default", "default_excluded")
    assert (data["sets"], data["min_rep"], data["max_rep"], data["rir"], data["rpe"]) == (3, 6, 8, 3, 7)
    assert set(data) == ESTIMATE_KEYS
    assert set(data["trace"]) == {"source", "steps"}


# Issue #17 — Deliverable C — accuracy band rendered in the page context.


def test_profile_page_context_includes_accuracy_band(client, clean_db):
    """The Profile page injects an `accuracy_band` + `next_high_impact_lifts`
    block whose state reflects how many reference lifts are filled."""
    # Empty profile → population_only band.
    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-band-key="population_only"' in html
    assert "No reference lifts" in html
    # The card itself renders.
    assert 'data-section="profile insights"' in html
    assert "How the system sees you" in html

    # After saving a single lift the band advances to "partial".
    response = client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5}],
        headers=XHR_HEADERS,
    )
    assert response.status_code == 200

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)
    assert 'data-band-key="partial"' in html
    # A direct match no longer appears in the next-high-impact list.
    assert ">Barbell Bench Press</li>" not in html
    # But the next-priority slug (Barbell Back Squat) still does.
    assert ">Barbell Back Squat</li>" in html


def test_profile_page_next_high_impact_lifts_excludes_filled(client, clean_db):
    """Already-saved high-impact lifts must not appear in the next-3 list."""
    # Save five high-impact lifts to push the band to "mostly".
    response = client.post(
        "/api/user_profile/lifts",
        json=[
            {"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5},
            {"lift_key": "barbell_back_squat", "weight_kg": 130, "reps": 5},
            {"lift_key": "romanian_deadlift", "weight_kg": 120, "reps": 5},
            {"lift_key": "weighted_pullups", "weight_kg": 20, "reps": 5},
            {"lift_key": "military_press", "weight_kg": 60, "reps": 5},
        ],
        headers=XHR_HEADERS,
    )
    assert response.status_code == 200

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)
    # None of the saved slugs should render as a next-high-impact target.
    for filled_label in (
        "Barbell Bench Press",
        "Barbell Back Squat",
        "Romanian Deadlift",
    ):
        assert f">{filled_label}</li>" not in html
    # The next-priority slug (Barbell Bicep Curl) should be surfaced.
    assert ">Barbell Bicep Curl</li>" in html or ">Triceps Extension</li>" in html


# Issue #18 — stats tiles + cohort bars + coverage donut on the page context.


def test_profile_page_renders_stats_tiles_and_cohort_summary(client, clean_db):
    """Every page render emits the four stats tiles AND the cohort summary
    line, even with an empty profile (so the user can see what's missing)."""
    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    for key in ("bodyweight", "height", "age", "experience"):
        assert f'data-insights-tile="{key}"' in html

    assert "data-cohort-summary" in html
    assert "Estimator cohort: " in html
    # Empty case: prompts user to fill missing fields.
    assert "fill these to calibrate" in html

    # Height + age tiles are flagged unused so the UI can de-emphasise them.
    assert "Currently unused (collected, not in formula)" in html


def test_profile_page_renders_cohort_bar_after_demographics_and_lift(
    client, clean_db
):
    """With demographics + a saved canonical compound, the cohort-bar
    section emits a row referencing the saved lift slug."""
    client.post(
        "/api/user_profile",
        json={
            "gender": "M",
            "age": 34,
            "height_cm": 178,
            "weight_kg": 75,
            "experience_years": 3,
        },
        headers=XHR_HEADERS,
    )
    client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5}],
        headers=XHR_HEADERS,
    )

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)

    # Bars section is unhidden, with a row for the saved bench press.
    assert 'data-insights-bars' in html
    assert 'data-bar-slug="barbell_bench_press"' in html
    cohort = re.search(r"\bdata-cohort-summary>([^<]+)</p>", html)
    assert cohort is not None
    assert re.fullmatch(
        r"Estimator cohort: male, age 25[–-]45, bodyweight 70[–-]90 kg, intermediate \(3 yrs trained\)\.",
        cohort[1].strip(),
        re.IGNORECASE,
    )
    # Tiles are populated (no longer empty).
    assert "75 kg" in html  # bodyweight tile value
    assert "Intermediate" in html  # experience tile value


def test_profile_page_donut_count_matches_accuracy_band(client, clean_db):
    """The donut payload mirrors the accuracy-band filled / total counts.
    Both surfaces must agree — they're the same metric expressed twice."""
    client.post(
        "/api/user_profile/lifts",
        json=[
            {"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5},
            {"lift_key": "barbell_back_squat", "weight_kg": 130, "reps": 5},
        ],
        headers=XHR_HEADERS,
    )

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)
    # The ring shows the count; the label beside it carries the same count for
    # screen readers only, so the visible text does not repeat it.
    assert "data-insights-donut" in html
    assert re.search(r"data-donut-count>2/\d+</span>", html)
    assert re.search(r"data-band-count>2 of \d+</span> Usable reference lifts", html)
    band_text = html[html.index("profile-insights-band-text"):html.index("data-insights-tiles")]
    assert not re.search(r"\d+ ?/ ?\d+", band_text)


# Issue #19 — bodymap coverage view in the page context.


def test_profile_page_renders_bodymap_coverage_section(client, clean_db):
    """The Profile page mounts the muscle-coverage section + the linear
    SR summary. Initial state (no lifts saved) shows every muscle as
    cold_start_only."""
    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert 'data-section="muscle coverage"' in html
    assert "Coverage map" in html
    assert "data-bodymap-svg" in html
    assert "data-bodymap-popover" in html
    assert "data-bodymap-state" in html

    # SR summary lists at least Chest at cold_start_only initially.
    assert 'data-sr-muscle="Chest"' in html
    assert 'data-sr-state="cold_start_only"' in html


def test_profile_page_bodymap_marks_chest_measured_after_saving_bench(
    client, clean_db
):
    """Saving Barbell Bench Press flips the Chest muscle from
    cold_start_only to measured in the page context. Triceps (which has
    bench at the end of its chain) flips to cross_muscle."""
    client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5}],
        headers=XHR_HEADERS,
    )

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)

    # Chest entry now reads measured.
    assert (
        'data-sr-muscle="Chest" data-sr-state="measured"' in html
    ), "Chest should be 'measured' after saving Barbell Bench Press"
    # Triceps borrows from bench (chain has triceps_extension first, then
    # cross-fallback to barbell_bench_press) → cross_muscle.
    assert (
        'data-sr-muscle="Triceps" data-sr-state="cross_muscle"' in html
    ), "Triceps should fall back to cross_muscle when only bench is saved"


def test_profile_page_partition_covers_every_lift_exactly_once(client, clean_db):
    """Issue #24: every slug in `KEY_LIFT_LABELS` lands on exactly one of
    the anterior / posterior questionnaire cards — no orphans, no
    duplicates. Drift guard against future Issue #6-style additions
    silently being hidden from the questionnaire."""
    from routes.user_profile import REFERENCE_LIFT_GROUPS, REFERENCE_LIFT_LABELS
    from utils.profile_estimator import KEY_LIFT_LABELS, KEY_LIFT_SIDE

    anterior_slugs: list[str] = []
    posterior_slugs: list[str] = []
    for _group_label, side, entries in REFERENCE_LIFT_GROUPS:
        assert side in {"anterior", "posterior"}, (
            f"group {_group_label!r} has invalid side {side!r}"
        )
        for slug, _label in entries:
            (anterior_slugs if side == "anterior" else posterior_slugs).append(slug)

    # Exhaustiveness — every label-keyed slug appears on exactly one side.
    union = set(anterior_slugs) | set(posterior_slugs)
    assert union == set(KEY_LIFT_LABELS), (
        "questionnaire partition drifted from KEY_LIFT_LABELS: "
        f"missing={set(KEY_LIFT_LABELS) - union}, "
        f"extra={union - set(KEY_LIFT_LABELS)}"
    )
    # No duplicates within either side or across sides.
    assert len(anterior_slugs) == len(set(anterior_slugs))
    assert len(posterior_slugs) == len(set(posterior_slugs))
    assert not (set(anterior_slugs) & set(posterior_slugs)), (
        "slug appears on both anterior and posterior cards: "
        f"{set(anterior_slugs) & set(posterior_slugs)}"
    )
    # Side assignment matches `KEY_LIFT_SIDE` (single source of truth in
    # the estimator).
    for slug in anterior_slugs:
        assert KEY_LIFT_SIDE[slug] == "anterior", (
            f"{slug!r} is rendered on anterior card but KEY_LIFT_SIDE says "
            f"{KEY_LIFT_SIDE[slug]!r}"
        )
    for slug in posterior_slugs:
        assert KEY_LIFT_SIDE[slug] == "posterior", (
            f"{slug!r} is rendered on posterior card but KEY_LIFT_SIDE says "
            f"{KEY_LIFT_SIDE[slug]!r}"
        )
    # `REFERENCE_LIFT_LABELS` continues to round-trip every slug to a label.
    assert set(REFERENCE_LIFT_LABELS) == set(KEY_LIFT_LABELS)


def test_profile_reference_lift_icons_cover_every_lift_and_assets_exist(
    client, clean_db
):
    from routes.user_profile import REFERENCE_LIFT_IMAGE_PATHS, REFERENCE_LIFT_LABELS

    assert set(REFERENCE_LIFT_IMAGE_PATHS) == set(REFERENCE_LIFT_LABELS)

    asset_root = Path("static/vendor/free-exercise-db/exercises")
    missing_assets = [
        f"{lift_key}: {image_path}"
        for lift_key, image_path in REFERENCE_LIFT_IMAGE_PATHS.items()
        if not (asset_root / image_path).is_file()
    ]
    assert missing_assets == []

    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'class="reference-lift-icon"' in html
    assert (
        "vendor/free-exercise-db/exercises/Barbell_Bench_Press_-_Medium_Grip/0.jpg"
        in html
    )


def test_profile_page_context_exposes_anterior_posterior_partition(
    client, clean_db
):
    """Issue #24: the route context exposes
    `reference_lift_groups_anterior` / `reference_lift_groups_posterior`
    so the template can render two side-by-side cards. The page must
    surface chest under the anterior card and hamstrings under the
    posterior card."""
    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    anterior_marker = 'data-section="reference lifts anterior"'
    posterior_marker = 'data-section="reference lifts posterior"'
    assert anterior_marker in html and posterior_marker in html

    anterior_idx = html.index(anterior_marker)
    posterior_idx = html.index(posterior_marker)

    # Chest sits inside the anterior card; Hamstrings sits inside the
    # posterior card. Compare positional offsets to assert membership
    # without relying on exact DOM walking.
    chest_idx = html.index('class="reference-lift-group-title">Chest<')
    hamstrings_idx = html.index('class="reference-lift-group-title">Hamstrings<')

    assert anterior_idx < chest_idx < posterior_idx, (
        "Chest heading must sit between the anterior card marker and the "
        "posterior card marker"
    )
    assert posterior_idx < hamstrings_idx, (
        "Hamstrings heading must sit after the posterior card marker"
    )


def _seed_body_composition_snapshot(
    db,
    *,
    bfp_navy: float | None = 18.2,
    bfp_bmi=20.5,
    lean_mass_kg=63.4,
    fat_mass_kg=14.0,
    gender="M",
    captured_at="2026-05-01T12:00:00Z",
):
    db.execute_query(
        """
        INSERT INTO body_composition_snapshots (
            captured_at, bodyweight_kg, height_cm,
            neck_cm, waist_cm, hip_cm, age_years, gender,
            bfp_navy, bfp_bmi, fat_mass_kg, lean_mass_kg, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            captured_at,
            77.4,
            180.0,
            38.0,
            85.0,
            None,
            34,
            gender,
            bfp_navy,
            bfp_bmi,
            fat_mass_kg,
            lean_mass_kg,
            None,
        ),
    )


def test_profile_page_omits_body_fat_line_without_snapshot(client, clean_db):
    """Issues #17 / #18: when no Body Composition snapshot exists, the
    Profile page renders without the BFP/ACE line and without the lean
    mass sub-line."""
    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "data-body-fat-line" not in html
    assert "data-tile-lean-mass" not in html


def test_profile_page_renders_body_fat_line_and_lean_mass(client, clean_db):
    """Issues #17 / #18: when a snapshot exists, the BFP + ACE band line
    and the Lean Mass sub-line on the bodyweight tile both render. 15% male
    BFP lands in the ACE "Fitness" band (14–18% inclusive of the lower
    edge)."""
    _seed_body_composition_snapshot(
        clean_db, bfp_navy=15.0, lean_mass_kg=63.4, gender="M"
    )

    response = client.get("/user_profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "data-body-fat-line" in html
    assert "15.0%" in html
    assert "Fitness (ACE)" in html
    assert "data-tile-lean-mass" in html
    assert "Lean mass: 63.4 kg" in html


def test_profile_page_uses_latest_snapshot_when_multiple_exist(client, clean_db):
    """The latest snapshot (by captured_at desc, id desc) drives the
    display — earlier snapshots are ignored."""
    _seed_body_composition_snapshot(
        clean_db,
        bfp_navy=25.0,
        lean_mass_kg=55.0,
        captured_at="2026-04-01T12:00:00Z",
        gender="M",
    )
    _seed_body_composition_snapshot(
        clean_db,
        bfp_navy=15.0,
        lean_mass_kg=70.0,
        captured_at="2026-05-15T12:00:00Z",
        gender="M",
    )

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)
    assert "15.0%" in html
    assert "Fitness (ACE)" in html
    assert "Lean mass: 70.0 kg" in html
    assert "25.0%" not in html
    assert "Lean mass: 55.0 kg" not in html


def test_profile_page_falls_back_to_bmi_bfp_when_navy_null(client, clean_db):
    """BMI-only snapshots (no tape measurements) still drive the display
    via bfp_bmi."""
    _seed_body_composition_snapshot(
        clean_db,
        bfp_navy=None,
        bfp_bmi=22.0,
        lean_mass_kg=60.0,
        gender="F",
    )

    response = client.get("/user_profile")
    html = response.get_data(as_text=True)
    assert "22.0%" in html
    assert "Fitness (ACE)" in html
    assert "Lean mass: 60.0 kg" in html


PAIRS = [
    ("incline_bench_press", "incline_dumbbell_bench_press"),
    ("bulgarian_split_squat", "dumbbell_bulgarian_split_squat"),
    ("reverse_lunge", "dumbbell_reverse_lunge"),
]


def _post_lifts(client, rows):
    response = client.post("/api/user_profile/lifts", json=rows, headers=XHR_HEADERS)
    assert response.status_code == 200
    assert_success(response.get_json())


def _stored(db, key):
    row = db.fetch_one(
        "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?", (key,)
    )
    return None if row is None else (row["weight_kg"], row["reps"])


def _context_values(keys):
    from routes.user_profile import _load_profile_context
    from utils.database import DatabaseHandler

    with DatabaseHandler() as db:
        context = _load_profile_context(db)
    lifts = {lift["lift_key"]: lift for lift in context["reference_lifts"]}
    return {key: (lifts[key]["weight_kg"], lifts[key]["reps"]) for key in keys}


PAIR_OPERATIONS = {
    "save": ({"weight_kg": 70.0, "reps": 6}, (70.0, 6)),
    "change_weight": ({"weight_kg": 85.0, "reps": 8}, (85.0, 8)),
    "change_reps": ({"weight_kg": 60.0, "reps": 12}, (60.0, 12)),
    "clear": ({"weight_kg": None, "reps": None}, (None, None)),
}


@pytest.mark.parametrize("op", list(PAIR_OPERATIONS))
@pytest.mark.parametrize("side", ["total", "per_hand"])
@pytest.mark.parametrize("pair", PAIRS, ids=[pair[1] for pair in PAIRS])
def test_pair_isolation(client, clean_db, pair, side, op):
    total_key, per_hand_key = pair
    edited, other = (total_key, per_hand_key) if side == "total" else (per_hand_key, total_key)
    _post_lifts(
        client,
        [
            {"lift_key": total_key, "weight_kg": 60.0, "reps": 8},
            {"lift_key": per_hand_key, "weight_kg": 24.0, "reps": 10},
        ],
    )
    before_other = _stored(clean_db, other)
    new_values, expected = PAIR_OPERATIONS[op]
    _post_lifts(client, [{"lift_key": edited, **new_values}])

    assert _stored(clean_db, other) == before_other
    assert _stored(clean_db, edited) == expected
    context = _context_values([edited, other])
    assert context[other] == before_other
    assert context[edited] == expected


def test_older_snapshot_values_stay_in_original_fields(client, clean_db):
    """A combined value saved before #978 stays in the total field, untouched."""
    clean_db.execute_query(
        "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) "
        "VALUES ('incline_bench_press', 24.0, 8, CURRENT_TIMESTAMP)"
    )
    context = _context_values(["incline_bench_press", "incline_dumbbell_bench_press"])
    assert context["incline_bench_press"] == (24.0, 8)
    assert context["incline_dumbbell_bench_press"] == (None, None)
    html = client.get("/user_profile").get_data(as_text=True)
    assert 'id="lift-incline_bench_press-weight"' in html


def test_profile_context_carries_lift_basis_and_total_hint(client, clean_db):
    from routes.user_profile import _load_profile_context
    from utils.database import DatabaseHandler

    with DatabaseHandler() as db:
        context = _load_profile_context(db)
    lifts = {lift["lift_key"]: lift for lift in context["reference_lifts"]}
    assert lifts["incline_dumbbell_bench_press"]["lift_basis"] == "per_hand"
    assert lifts["incline_bench_press"]["lift_basis"] == "total"
    assert lifts["barbell_bench_press"]["lift_basis"] == "total"
    assert lifts["incline_bench_press"]["total_hint"] is True
    assert lifts["barbell_bench_press"]["total_hint"] is False

    html = client.get("/user_profile").get_data(as_text=True)
    assert 'id="lift-incline_bench_press-total-hint"' in html
    assert 'aria-describedby="lift-incline_bench_press-total-hint"' in html
    assert 'id="lift-barbell_bench_press-total-hint"' not in html
    assert html.count("data-total-load-note") == 2


def _promote_with(client, monkeypatch, result):
    monkeypatch.setattr(
        "routes.user_profile.promote_calibration_to_profile",
        lambda exercise, db, overwrite: result,
    )
    response = client.post(
        "/api/user_profile/calibration/promote",
        json={"exercise": "Barbell Bench Press"},
        headers=XHR_HEADERS,
    )
    assert response.status_code == 200
    return response.get_json()["data"]


BASE_PROMOTION = {
    "status": "promoted",
    "lift_key": "incline_bench_press",
    "lift_label": "Incline Barbell Bench Press",
    "weight_kg": 48.0,
    "reps": 8,
    "overwrote": False,
    "previous": None,
}


def test_promote_response_passes_basis_fields_through_only_when_present(client, clean_db, monkeypatch):
    data = _promote_with(
        client,
        monkeypatch,
        {**BASE_PROMOTION, "lift_basis": "total", "measured_weight_kg": 24.0, "measured_lift_basis": "per_hand"},
    )
    assert data["lift_basis"] == "total"
    assert data["measured_weight_kg"] == 24.0
    assert data["measured_lift_basis"] == "per_hand"

    data = _promote_with(client, monkeypatch, {**BASE_PROMOTION, "lift_basis": "per_hand"})
    assert data["lift_basis"] == "per_hand"
    assert "measured_weight_kg" not in data and "measured_lift_basis" not in data

    data = _promote_with(client, monkeypatch, BASE_PROMOTION)
    assert "lift_basis" not in data
