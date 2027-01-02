"""Learned calibration on assisted machines, where the logged weight is help (#1121).

Help never becomes a reference lift, an estimated maximum or another exercise's
suggestion, and a logged 0 is the newest help. Both hold for records that an
older version stored, without a write on read.
"""
from datetime import timedelta

import pytest

from tests.suggestion_support import insert_transfer_ratio, learned_related_source, log_row, seed_exercise, set_lifts
from utils.profile_estimator import epley_1rm, estimate_for_exercise
from utils.strength_calibration import (
    _utcnow,
    get_calibration_dashboard,
    get_related_calibration_candidate,
    list_learned_calibrations,
    promote_calibration_to_profile,
    reconcile_removed_logs,
    reset_calibration_for_exercise,
    set_calibration_mode,
    update_calibration_for_exercise,
)

PULL_UP = "Machine Assisted Pull Up"
DIPS = "Machine Assisted Parallel Bar Dips"
BENCH = "Barbell Bench Press"
# The reference lift that the name matches, which is what an older version stored.
MACHINES = {
    "Machine Assisted Chin Up": "bodyweight_chinups",
    "Machine Assisted Narrow Pull Up": "bodyweight_pullups",
    "Machine Assisted Neutral Chin Up": "bodyweight_chinups",
    DIPS: None,
    PULL_UP: "bodyweight_pullups",
    "Smith Machine Assisted Pullup": "bodyweight_pullups",
}
NEWEST_ZERO = {
    "top of the range": [(30.0, 8), (0.0, 8)],
    "one miss": [(30.0, 8), (0.0, 4)],
    "two misses": [(30.0, 8), (0.0, 4), (0.0, 4)],
}


def use_system(db, system):
    db.execute_query("INSERT INTO user_profile (id, measurement_system) VALUES (1, ?)", (system,))


def days_ago(days):
    return (_utcnow() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def log_sets(db, name, sets, first_day=10):
    """Log (help, reps) oldest first, one per day; return the ids."""
    return [
        log_row(db, name, scored_weight=weight, scored_min_reps=reps, scored_max_reps=reps, scored_rir=2,
                created_at=days_ago(first_day - index))
        for index, (weight, reps) in enumerate(sets)
    ]


def store_old_record(db, name, log_id, *, suggested=32.5, updated_at=None):
    """The row an older version kept: it skipped zeros and computed a maximum from help."""
    log = db.fetch_one("SELECT * FROM workout_log WHERE id = ?", (log_id,))
    db.execute_query(
        """
        INSERT INTO learned_strength_calibrations (
            exercise_name, lift_key, primary_muscle, estimated_1rm, suggested_weight,
            suggested_min_reps, suggested_max_reps, suggested_rir, suggested_rpe, confidence,
            sample_count, last_log_id, last_observed_at, source, created_at, updated_at
        ) VALUES (?, ?, 'Latissimus Dorsi', ?, ?, 6, 8, 2, 8.0, 'medium', 1, ?, ?, 'exact_logs', ?, ?)
        """,
        (name, MACHINES.get(name), round(epley_1rm(log["scored_weight"], log["scored_max_reps"]), 2), suggested,
         log_id, log["created_at"], log["created_at"], updated_at or days_ago(0)),
    )


def stored(db):
    return db.fetch_all("SELECT * FROM learned_strength_calibrations ORDER BY id")


def learn(db, name):
    calibration = update_calibration_for_exercise(name, db=db)
    assert calibration is not None
    return calibration


def shown(db, name):
    return next(row for row in get_calibration_dashboard(db=db)["learned"] if row["exercise_name"] == name)


def step_labels(estimate):
    return [step["label"] for step in estimate["trace"]["steps"]]


# -- Promotion ----------------------------------------------------------------

@pytest.mark.parametrize("overwrite", [False, True])
@pytest.mark.parametrize("name", MACHINES)
def test_help_is_never_promoted(client, clean_db, name, overwrite):
    seed_exercise(clean_db, name)
    set_lifts(clean_db, {"bodyweight_pullups": (0.0, 5), "bodyweight_chinups": (5.0, 4)})
    before = clean_db.fetch_all("SELECT * FROM user_profile_lifts ORDER BY lift_key")
    store_old_record(clean_db, name, log_sets(clean_db, name, [(60.0, 8)])[0])

    assert shown(clean_db, name)["promotable"] is False
    response = client.post("/api/user_profile/calibration/promote", json={"exercise": name, "overwrite": overwrite})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "NOT_PROMOTABLE"
    assert clean_db.fetch_all("SELECT * FROM user_profile_lifts ORDER BY lift_key") == before


@pytest.mark.parametrize("name, lift_key", [("Weighted Pull Ups", "weighted_pullups"), ("Pull Up", "bodyweight_pullups")])
def test_added_load_is_still_promoted(clean_db, name, lift_key):
    seed_exercise(clean_db, name)
    log_sets(clean_db, name, [(20.0, 5)])
    calibration = learn(clean_db, name)
    assert calibration["lift_key"] == lift_key
    assert calibration["estimated_1rm"] == round(epley_1rm(20.0, 5), 2)
    assert promote_calibration_to_profile(name, db=clean_db)["status"] == "promoted"


@pytest.mark.parametrize("other", ["Weighted Pull Ups", "Pull Up", "Barbell Bent Over Row", "Machine Pulldown"])
def test_logged_help_changes_no_other_suggestion(clean_db, other):
    seed_exercise(clean_db, PULL_UP)
    seed_exercise(clean_db, other)
    set_lifts(clean_db, {"bodyweight_pullups": (0.0, 5)})
    set_calibration_mode("suggest", db=clean_db)
    before = estimate_for_exercise(other, db=clean_db)

    log_sets(clean_db, PULL_UP, [(60.0, 8), (60.0, 8), (60.0, 8)])
    update_calibration_for_exercise(PULL_UP, db=clean_db)
    promote_calibration_to_profile(PULL_UP, db=clean_db, overwrite=True)
    assert estimate_for_exercise(other, db=clean_db) == before


# -- New records --------------------------------------------------------------

@pytest.mark.parametrize("name", MACHINES)
def test_new_record_has_a_suggestion_but_no_maximum(clean_db, name):
    seed_exercise(clean_db, name)
    log_sets(clean_db, name, [(30.0, 7)])
    update_calibration_for_exercise(name, db=clean_db)
    (row,) = stored(clean_db)
    assert (row["lift_key"], row["estimated_1rm"]) == (None, None)
    assert (row["suggested_weight"], row["confidence"]) == (30.0, "medium")


@pytest.mark.parametrize("system", ["metric", "imperial"])
@pytest.mark.parametrize("sets", NEWEST_ZERO.values(), ids=NEWEST_ZERO)
def test_newest_logged_zero_is_the_suggestion(clean_db, sets, system):
    use_system(clean_db, system)
    seed_exercise(clean_db, PULL_UP)
    ids = log_sets(clean_db, PULL_UP, sets)
    calibration = learn(clean_db, PULL_UP)
    assert calibration["suggested_weight"] == 0
    assert (calibration["last_log_id"], calibration["sample_count"]) == (ids[-1], len(sets))


@pytest.mark.parametrize("system, sets, suggested", [
    ("metric", [(30.0, 8)], 32.5),  # The direction in metric belongs to #1120.
    ("imperial", [(30.0, 8)], 27.732),
    ("metric", [(30.0, 4), (30.0, 4)], 30.0),
    ("metric", [(0.0, 8), (30.0, 4)], 30.0),
])
def test_newest_positive_help_is_learned_as_before(clean_db, system, sets, suggested):
    use_system(clean_db, system)
    seed_exercise(clean_db, PULL_UP)
    log_sets(clean_db, PULL_UP, sets)
    calibration = learn(clean_db, PULL_UP)
    assert calibration["suggested_weight"] == pytest.approx(suggested, abs=0.001)


@pytest.mark.parametrize("sets, confidence", [
    ([(30.0, 8), (0.0, 8), (0.0, 8)], "medium"),
    ([(0.0, 8), (0.0, 8), (0.0, 8)], "high"),
    ([(30.0, 8), (30.0, 8), (30.0, 8)], "high"),
])
def test_zeros_count_when_logs_are_compared(clean_db, sets, confidence):
    seed_exercise(clean_db, PULL_UP)
    log_sets(clean_db, PULL_UP, sets)
    assert learn(clean_db, PULL_UP)["confidence"] == confidence


@pytest.mark.parametrize("name, sets", [
    (BENCH, [(0.0, 8)]),
    (PULL_UP, [(0.0, None)]),
    (PULL_UP, [(0.0, 0)]),
    (PULL_UP, [(-5.0, 8)]),
])
def test_unusable_log_is_still_ignored(clean_db, name, sets):
    seed_exercise(clean_db, name)
    log_sets(clean_db, name, sets)
    assert update_calibration_for_exercise(name, db=clean_db) is None


def test_saving_a_zero_score_updates_the_suggestion(client, clean_db):
    seed_exercise(clean_db, PULL_UP)
    set_calibration_mode("suggest", db=clean_db)
    log_sets(clean_db, PULL_UP, [(30.0, 8)])
    update_calibration_for_exercise(PULL_UP, db=clean_db)
    log_id = log_row(clean_db, PULL_UP, scored_min_reps=8, scored_max_reps=8, scored_rir=2)

    response = client.post("/update_workout_log", json={"id": log_id, "updates": {"scored_weight": 0}})
    assert response.get_json()["data"]["calibration"]["status"] == "updated"
    assert stored(clean_db)[0]["suggested_weight"] == 0

    assert client.post("/delete_workout_log", json={"id": log_id}).status_code == 200
    assert stored(clean_db)[0]["suggested_weight"] == 32.5


# -- Records stored by an older version ---------------------------------------

@pytest.mark.parametrize("name", MACHINES)
def test_old_record_shows_no_maximum(client, clean_db, name):
    seed_exercise(clean_db, name)
    set_calibration_mode("suggest", db=clean_db)
    # 27.73 kg is right and was saved in imperial. Metric would change it until #1120.
    store_old_record(clean_db, name, log_sets(clean_db, name, [(30.0, 8)])[0], suggested=27.73)
    before = stored(clean_db)

    dashboard = client.get("/api/user_profile/calibration/dashboard").get_json()["data"]["learned"]
    estimate = client.get("/api/user_profile/estimate", query_string={"exercise": name}).get_json()["data"]
    assert [(row["estimated_1rm"], row["lift_key"], row["suggested_weight"]) for row in dashboard] == [(None, None, 27.73)]
    assert (estimate["source"], estimate["weight"]) == ("learned", 27.73)
    assert step_labels(estimate) == ["Learned from your logged sets", "Effort"]
    assert stored(clean_db) == before


@pytest.mark.parametrize("system", ["metric", "imperial"])
@pytest.mark.parametrize("sets", NEWEST_ZERO.values(), ids=NEWEST_ZERO)
def test_old_record_follows_a_later_logged_zero(client, clean_db, sets, system):
    use_system(clean_db, system)
    seed_exercise(clean_db, PULL_UP)
    set_calibration_mode("suggest", db=clean_db)
    ids = log_sets(clean_db, PULL_UP, sets)
    store_old_record(clean_db, PULL_UP, ids[0])
    before = stored(clean_db)

    (row,) = client.get("/api/user_profile/calibration/dashboard").get_json()["data"]["learned"]
    estimate = client.get("/api/user_profile/estimate", query_string={"exercise": PULL_UP}).get_json()["data"]
    newest = clean_db.fetch_one("SELECT created_at FROM workout_log WHERE id = ?", (ids[-1],))["created_at"]
    assert (row["suggested_weight"], row["sample_count"], row["last_observed_at"]) == (0, len(sets), str(newest))
    assert (estimate["source"], estimate["weight"]) == ("learned", 0)
    assert "Estimated strength" not in step_labels(estimate)
    assert stored(clean_db) == before


def test_reading_an_old_record_does_not_let_it_expire(clean_db):
    seed_exercise(clean_db, PULL_UP)
    set_calibration_mode("suggest", db=clean_db)
    ids = log_sets(clean_db, PULL_UP, [(30.0, 8), (0.0, 8)], first_day=300)
    store_old_record(clean_db, PULL_UP, ids[0], updated_at=days_ago(299))
    assert shown(clean_db, PULL_UP)["confidence"] == "medium"
    assert estimate_for_exercise(PULL_UP, db=clean_db)["source"] == "learned"


@pytest.mark.parametrize("column", ["updated_at", "last_observed_at"])
def test_old_record_with_an_unreadable_date_is_still_shown(clean_db, column):
    for name in (PULL_UP, BENCH):
        seed_exercise(clean_db, name)
        log_sets(clean_db, name, [(30.0, 8)])
        update_calibration_for_exercise(name, db=clean_db)
    log_sets(clean_db, PULL_UP, [(0.0, 8)], first_day=1)
    value = "soon" if column == "updated_at" else None
    clean_db.execute_query(f"UPDATE learned_strength_calibrations SET {column} = ?, estimated_1rm = 76", (value,))
    assert shown(clean_db, PULL_UP)["suggested_weight"] == 0
    assert shown(clean_db, BENCH)["estimated_1rm"] == 76


def test_old_record_without_a_catalog_exercise_shows_no_maximum(clean_db):
    seed_exercise(clean_db, PULL_UP)
    store_old_record(clean_db, PULL_UP, log_sets(clean_db, PULL_UP, [(30.0, 8), (0.0, 8)])[0])
    clean_db.execute_query("PRAGMA foreign_keys = OFF")
    clean_db.execute_query("DELETE FROM exercises WHERE exercise_name = ?", (PULL_UP,))
    row = shown(clean_db, PULL_UP)
    assert (row["estimated_1rm"], row["promotable"]) == (None, False)


def test_dashboard_keeps_its_fields_and_sorts_by_the_shown_date(clean_db):
    for name in (PULL_UP, BENCH):
        seed_exercise(clean_db, name)
    store_old_record(clean_db, PULL_UP, log_sets(clean_db, PULL_UP, [(30.0, 8)], first_day=10)[0])
    log_sets(clean_db, BENCH, [(100.0, 5)], first_day=5)
    update_calibration_for_exercise(BENCH, db=clean_db)
    assert [row["exercise_name"] for row in get_calibration_dashboard(db=clean_db)["learned"]] == [BENCH, PULL_UP]

    log_sets(clean_db, PULL_UP, [(0.0, 8)], first_day=1)
    first, second = get_calibration_dashboard(db=clean_db)["learned"]
    assert (first["exercise_name"], second["exercise_name"]) == (PULL_UP, BENCH)
    assert set(first) == set(second)
    assert [row["exercise_name"] for row in list_learned_calibrations(db=clean_db)] == [BENCH, PULL_UP]


def test_a_reset_record_does_not_come_back_on_read(clean_db):
    seed_exercise(clean_db, PULL_UP)
    set_calibration_mode("suggest", db=clean_db)
    ids = log_sets(clean_db, PULL_UP, [(30.0, 8), (0.0, 8)])
    store_old_record(clean_db, PULL_UP, ids[0])
    reset_calibration_for_exercise(PULL_UP, db=clean_db)
    assert get_calibration_dashboard(db=clean_db)["learned"] == []
    assert estimate_for_exercise(PULL_UP, db=clean_db)["source"] == "log"
    assert stored(clean_db) == []


def test_removed_logs_still_refresh_an_old_record(clean_db):
    seed_exercise(clean_db, PULL_UP)
    ids = log_sets(clean_db, PULL_UP, [(30.0, 8), (0.0, 8)])
    store_old_record(clean_db, PULL_UP, ids[0])
    for log_id, expected in ((ids[0], [(0, None)]), (ids[1], [])):
        clean_db.execute_query("DELETE FROM workout_log WHERE id = ?", (log_id,), commit=False)
        reconcile_removed_logs([PULL_UP], db=clean_db)
        clean_db.connection.commit()
        assert [(row["suggested_weight"], row["estimated_1rm"]) for row in stored(clean_db)] == expected


def test_reads_change_no_goal_and_no_reference_lift(client, clean_db):
    seed_exercise(clean_db, PULL_UP)
    set_calibration_mode("suggest", db=clean_db)
    set_lifts(clean_db, {"bodyweight_pullups": (60.0, 8)})
    clean_db.execute_query(
        "INSERT INTO progression_goals (exercise, goal_type, current_value, target_value, goal_date, created_at)"
        " VALUES (?, 'weight', 30, 32.5, '2027-02-01', '2027-01-01 10:00:00')", (PULL_UP,))
    ids = log_sets(clean_db, PULL_UP, [(30.0, 8), (0.0, 8)])
    store_old_record(clean_db, PULL_UP, ids[0])
    tables = ("progression_goals", "user_profile_lifts", "learned_strength_calibrations", "workout_log")
    before = [clean_db.fetch_all(f"SELECT * FROM {table}") for table in tables]

    for path in ("/user_profile", "/workout_plan", "/api/user_profile/calibration/dashboard",
                 f"/api/user_profile/estimate?exercise={PULL_UP}"):
        assert client.get(path).status_code == 200
    assert [clean_db.fetch_all(f"SELECT * FROM {table}") for table in tables] == before


# -- Related exercises --------------------------------------------------------

@pytest.mark.parametrize("source, target, kept", [
    (PULL_UP, "Weighted Pull Ups", False),
    ("Weighted Pull Ups", PULL_UP, False),
    ("Weighted Pull Ups", "Machine Pulldown", True),
])
def test_help_takes_no_part_in_related_suggestions(clean_db, source, target, kept):
    for name in (source, target):
        seed_exercise(clean_db, name)
    learned_related_source(clean_db, source)
    # A record from an older version still has its maximum.
    clean_db.execute_query("UPDATE learned_strength_calibrations SET estimated_1rm = 76")
    insert_transfer_ratio(clean_db, source, target)
    row = clean_db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", (target,))
    assert (get_related_calibration_candidate(row, db=clean_db) is not None) is kept
    assert (estimate_for_exercise(target, db=clean_db)["source"] == "related_learned") is kept
