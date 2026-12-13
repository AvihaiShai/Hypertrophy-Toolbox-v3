"""A Configuration choice changes calendar weeks without moving any workout."""
from datetime import date, timedelta
import sqlite3

import pytest

from scripts.fatigue_stage4_observer import observe
from utils.database import add_user_profile_tables
from utils.fatigue import compute_period_window
from utils.fatigue_data import build_fatigue_page_context


URL = "/api/user_profile/week_start"
LABELS = {
    "monday": "This week (Mon–Sun)",
    "sunday": "This week (Sun–Sat)",
    "saturday": "This week (Sat–Fri)",
}


def save(client, day):
    response = client.post(URL, json={"week_start": day})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True and payload["status"] == "success"
    assert payload["data"] == {"week_start": day, "period_label": LABELS[day]}


def test_reading_an_empty_profile_does_not_create_one(client, clean_db):
    add_user_profile_tables()
    assert "First day of the week" in client.get("/configuration").get_data(as_text=True)
    assert build_fatigue_page_context("this_week")["period_label"] == LABELS["monday"]
    assert clean_db.fetch_one("SELECT * FROM user_profile") is None


@pytest.mark.parametrize("legacy", [False, True], ids=["fresh", "populated legacy"])
def test_profile_schema_constraints_and_repeat_initialization(client, clean_db, legacy, tmp_path, capsys):
    if legacy:
        clean_db.execute_query("DROP TABLE user_profile")
        clean_db.execute_query("""
            CREATE TABLE user_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1), gender TEXT, age INTEGER, height_cm REAL,
                weight_kg REAL, experience_years REAL, updated_at DATETIME
            )
        """)
    clean_db.execute_query("INSERT INTO user_profile (id, age, updated_at) VALUES (1, 32, '2026-12-01')")
    if legacy:
        # The standalone observer runs before Flask startup and cannot migrate the database.
        assert observe(tmp_path / "observer.csv", today=date(2026, 12, 13)) == 0
        line = next(line for line in capsys.readouterr().out.splitlines() if "[this_week]" in line)
        assert LABELS["monday"] in line and "2026-12-07 -> 2026-12-13" in line
        assert "week_start" not in clean_db.fetch_one("SELECT * FROM user_profile")
    add_user_profile_tables()
    add_user_profile_tables()
    query = "SELECT week_start, age, updated_at FROM user_profile WHERE id = 1"
    expected = {"week_start": "monday", "age": 32, "updated_at": "2026-12-01"}
    assert clean_db.fetch_one(query) == expected
    for invalid in (None, "friday"):
        with pytest.raises(sqlite3.IntegrityError):
            clean_db.execute_query("UPDATE user_profile SET week_start = ?", (invalid,))
    save(client, "saturday")
    add_user_profile_tables()
    assert clean_db.fetch_one(query) == {**expected, "week_start": "saturday"}


def test_preference_survives_demographics_save_and_resets_on_erase(client, clean_db, monkeypatch):
    save(client, "saturday")
    response = client.post("/api/user_profile", json={"age": 40, "gender": "F"})
    assert set(response.get_json()["data"]) == {
        "id", "gender", "age", "height_cm", "weight_kg", "experience_years", "updated_at",
    }
    assert clean_db.fetch_one("SELECT age, week_start FROM user_profile") == {"age": 40, "week_start": "saturday"}
    monkeypatch.setattr("app.create_startup_backup", lambda: None)
    assert client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"}).status_code == 200
    assert build_fatigue_page_context("this_week")["period_label"] == LABELS["monday"]
    assert clean_db.fetch_one("SELECT * FROM user_profile") is None


@pytest.mark.parametrize("body", [
    {}, [], {"week_start": None}, {"week_start": True}, {"week_start": 0},
    {"week_start": ["sunday"]}, {"week_start": {}}, {"week_start": "friday"},
])
def test_invalid_week_start_cannot_replace_saved_choice(client, clean_db, body):
    save(client, "sunday")
    response = client.post(URL, json=body)
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False and payload["status"] == "error"
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert clean_db.fetch_one("SELECT week_start FROM user_profile") == {"week_start": "sunday"}


@pytest.mark.parametrize("day, first", [
    ("monday", date(2026, 12, 28)), ("sunday", date(2026, 12, 27)), ("saturday", date(2026, 12, 26)),
])
def test_all_anchor_weekdays_in_a_week_crossing_new_year(day, first):
    expected = first, first + timedelta(days=6)
    for offset in range(7):
        anchor = first + timedelta(days=offset)
        assert compute_period_window("this_week", anchor, None, week_start=day) == expected
    if day == "monday":
        assert compute_period_window("this_week", first, None) == expected


def test_changing_start_recounts_existing_workouts_only_for_calendar_weeks(
    client, clean_db, exercise_factory, workout_plan_factory,
):
    exercise = exercise_factory("Press", secondary_muscle_group=None, tertiary_muscle_group=None)
    workout_plan_factory(exercise, routine="A")
    workout_plan_factory(exercise, routine="B")
    for day in (11, 12, 13):
        clean_db.execute_query("""
            INSERT INTO workout_log (routine, exercise, planned_sets, scored_min_reps, scored_weight, created_at)
            VALUES ('A', 'Press', 3, 10, 50, ?)
        """, (f"2026-12-{day}",))
    today = date(2026, 12, 13)

    def snapshot(period):
        result = build_fatigue_page_context(period, today=today)
        result.pop("period_labels")  # The weekly option changes on every screen.
        return result

    session, rolling = snapshot("this_session"), snapshot("last_4_weeks")
    assert (rolling["window_start"], rolling["window_end"]) == ("2026-11-16", "2026-12-13")
    assert session["window_start"] == session["window_end"] == "2026-12-13"
    score = session["logged_fatigue_score"]
    assert score > 0 and session["planned_fatigue_score"] > 0
    for day, start, end, count in [
        ("sunday", "2026-12-13", "2026-12-19", 1),
        ("saturday", "2026-12-12", "2026-12-18", 2),
        ("monday", "2026-12-07", "2026-12-13", 3),
    ]:
        save(client, day)
        week = snapshot("this_week")
        assert (week["window_start"], week["window_end"], week["period_label"]) == (start, end, LABELS[day])
        assert week["logged_fatigue_score"] == pytest.approx(count * score)
        assert week["muscles_planned"] == session["muscles_planned"]
        assert snapshot("this_session") == session
        assert snapshot("last_4_weeks") == rolling
        assert clean_db.fetch_one("SELECT COUNT(DISTINCT routine) AS n FROM user_selection") == {"n": 2}
