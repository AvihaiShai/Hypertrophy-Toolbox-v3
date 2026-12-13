"""Metric is the persistence and API contract under both display systems."""
import json
from pathlib import Path
import sqlite3

import pytest

from utils.database import add_user_profile_tables
from utils.fatigue_data import build_fatigue_page_context
from utils.measurement_units import display_number, load_in_units
from utils.profile_estimator import round_weight
from utils.progression_plan import progression_preferences
from utils.program_backup import create_backup, get_backup_details, restore_backup


URL = "/api/user_profile/measurement_system"
KG_PER_LB = 0.45359237
CASES = json.loads((Path(__file__).parents[1] / "e2e/fixtures/measurement-units.json").read_text(encoding="utf-8"))


def assert_preference(response, system):
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True and payload["status"] == "success"
    assert payload["data"] == {"measurement_system": system}


def choose(client, system):
    assert_preference(client.post(URL, json={"measurement_system": system}), system)
    assert_preference(client.get(URL), system)


def test_empty_profile_read_and_erase_default_to_metric(client, clean_db, monkeypatch):
    assert_preference(client.get(URL), "metric")
    assert "Measurement system" in client.get("/configuration").get_data(as_text=True)
    assert clean_db.fetch_one("SELECT * FROM user_profile") is None
    choose(client, "imperial")
    monkeypatch.setattr("app.create_startup_backup", lambda: None)
    assert client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"}).status_code == 200
    assert_preference(client.get(URL), "metric")
    assert clean_db.fetch_one("SELECT * FROM user_profile") is None


@pytest.mark.parametrize("existing", ["neither", "week_start", "measurement_system", "both"])
def test_migration_orders_and_independent_saves(client, clean_db, existing):
    if existing != "both":
        clean_db.execute_query("DROP TABLE user_profile")
        extra = {
            "neither": "",
            "week_start": ", week_start TEXT NOT NULL DEFAULT 'monday'",
            "measurement_system": ", measurement_system TEXT NOT NULL DEFAULT 'metric' "
                                  "CHECK(measurement_system IN ('metric','imperial'))",
        }[existing]
        clean_db.execute_query(f"""
            CREATE TABLE user_profile (
                id INTEGER PRIMARY KEY CHECK(id=1), gender TEXT, age INTEGER, height_cm REAL,
                weight_kg REAL, experience_years REAL, updated_at DATETIME {extra}
            )
        """)
    clean_db.execute_query("""
        INSERT INTO user_profile(id, weight_kg, height_cm, updated_at) VALUES (1, 80.000001, 182.87746, '2026-12-01')
    """)
    if existing == "week_start":
        clean_db.execute_query("UPDATE user_profile SET week_start = 'sunday'")
    if existing == "measurement_system":
        clean_db.execute_query("UPDATE user_profile SET measurement_system = 'imperial'")
    add_user_profile_tables()
    add_user_profile_tables()
    assert_preference(client.get(URL), "imperial" if existing == "measurement_system" else "metric")
    row = clean_db.fetch_one("SELECT * FROM user_profile")
    assert row is not None
    assert row["week_start"] == ("sunday" if existing == "week_start" else "monday")
    for invalid in (None, "lb"):
        with pytest.raises(sqlite3.IntegrityError):
            clean_db.execute_query("UPDATE user_profile SET measurement_system = ?", (invalid,))
    assert client.post("/api/user_profile/week_start", json={"week_start": "saturday"}).status_code == 200
    for system in ("imperial", "metric", "imperial"):
        choose(client, system)
    add_user_profile_tables()
    assert clean_db.fetch_one("SELECT * FROM user_profile") == {
        **row, "measurement_system": "imperial", "week_start": "saturday",
        "weight_kg": 80.000001, "height_cm": 182.87746, "updated_at": "2026-12-01",
    }
    data = client.post("/api/user_profile", json={"weight_kg": 45.359237, "age": 31}).get_json()["data"]
    assert set(data) == {"id", "weight_kg", "age", "gender", "height_cm", "experience_years", "updated_at"}
    assert data["weight_kg"] == 45.359237
    assert_preference(client.get(URL), "imperial")


@pytest.mark.parametrize("body", [
    {}, [], {"measurement_system": None}, {"measurement_system": 1}, {"measurement_system": False},
    {"measurement_system": ["imperial"]}, {"measurement_system": {}}, {"measurement_system": "lb"},
])
def test_rejected_preferences_leave_confirmed_system_unchanged(client, clean_db, body):
    choose(client, "imperial")
    response = client.post(URL, json=body)
    assert response.status_code == 400
    data = response.get_json()
    assert data["ok"] is False and data["error"]["code"] == "VALIDATION_ERROR"
    assert_preference(client.get(URL), "imperial")


@pytest.mark.parametrize("bounds", CASES["profileBounds"])
def test_imperial_profile_still_accepts_physical_metric_bounds(client, clean_db, bounds):
    choose(client, "imperial")
    for value, status in [(bounds["min"], 200), (bounds["max"], 200),
                          (bounds["min"] - 0.001, 400), (bounds["max"] + 0.001, 400)]:
        assert client.post("/api/user_profile", json={bounds["field"]: value}).status_code == status


@pytest.mark.parametrize("case", CASES["suggestions"], ids=lambda case: f'{case["equipment"]}-{case["rawLb"]}')
def test_imperial_equipment_rounds_fresh_suggestions_once(case):
    raw = case["rawLb"] * KG_PER_LB
    result = round_weight(raw, case["equipment"], case["tier"], measurement_system="imperial")
    assert result == pytest.approx(case["lb"] * KG_PER_LB, abs=1e-12)


@pytest.mark.parametrize("equipment", ["Barbell", "smith-machine", "Smith_Machine", "Trap Bar", "Trapbar", "Plate"])
def test_complex_barbell_group_floor_and_non_complex_minimum(equipment):
    def pounds(raw, tier):
        return round_weight(raw * KG_PER_LB, equipment, tier, measurement_system="imperial") / KG_PER_LB

    assert pounds(1.0, "complex") == pytest.approx(45)
    assert pounds(1.0, "accessory") == pytest.approx(2.5)
    assert pounds(101.4, "complex") == pytest.approx(102.5)
    assert pounds(0.0, "complex") == 0


@pytest.mark.parametrize("equipment,expected", [("DB", 2.5), ("medicine ball", 2.5), ("Cable", 5), ("Machine", 5)])
def test_positive_small_loads_have_one_equipment_increment(equipment, expected):
    assert round_weight(0.01, equipment, "isolated", measurement_system="imperial") == pytest.approx(expected * KG_PER_LB)


@pytest.mark.parametrize("case", CASES["weights"])
def test_display_uses_browser_fixture(case):
    value = case["kg"]
    assert ("" if value is None else display_number(load_in_units(value, "imperial"))) == case["display"]


@pytest.mark.parametrize("page", ["weekly_summary", "session_summary"])
def test_summary_volume_converts_before_display_rounding_and_preserves_metric_api(
    client, clean_db, exercise_factory, workout_plan_factory, page,
):
    name = exercise_factory("Bench Press", secondary_muscle_group=None, tertiary_muscle_group=None)
    workout_plan_factory(name, sets=1, min_rep_range=10, max_rep_range=10, weight=45.359237, rir=1, rpe=9)

    def chest():
        response = client.get("/" + page, headers={"Accept": "application/json"})
        return next(row for row in response.get_json()["data"][page] if row["muscle_group"] == "Chest")

    metric = chest()
    assert metric["total_volume"] == metric["raw_total_volume"] == 453.59
    choose(client, "imperial")
    assert chest() == metric
    html = client.get("/" + page).get_data(as_text=True)
    assert "lb·reps" in html and "999.99" not in html
    assert "1000" in html or "1,000" in html


@pytest.mark.parametrize("system", ["metric", "imperial"])
def test_program_restore_and_plan_transfer_preserve_canonical_load(
    client, clean_db, exercise_factory, workout_plan_factory, system,
):
    name = exercise_factory("Barbell Bench Press")
    weight = 45.994266318
    workout_plan_factory(name, weight=weight)
    original = build_fatigue_page_context("this_week")["planned_fatigue_score"]
    assert client.post("/api/user_profile", json={"experience_years": 5}).status_code == 200
    assert progression_preferences(clean_db) == ("metric", True)
    assert progression_preferences(clean_db, imperial_preview=True) == ("metric", False)
    choose(client, "imperial")
    assert progression_preferences(clean_db) == ("imperial", False)
    backup = create_backup(name="Unit preservation")
    saved = get_backup_details(backup["id"])
    assert saved is not None
    assert saved["items"][0]["weight"] == weight
    clean_db.execute_query("UPDATE user_selection SET weight = 10")
    choose(client, system)
    assert restore_backup(backup["id"])["restored_count"] == 1
    assert_preference(client.get(URL), system)
    assert clean_db.fetch_one("SELECT weight FROM user_selection") == {"weight": weight}
    assert build_fatigue_page_context("this_week")["planned_fatigue_score"] == original
    assert client.post("/export_to_workout_log").status_code == 200
    choose(client, "metric")
    assert clean_db.fetch_one("SELECT planned_weight, scored_weight FROM workout_log") == {
        "planned_weight": weight, "scored_weight": None,
    }
