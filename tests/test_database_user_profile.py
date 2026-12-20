import sqlite3

import pytest

from utils.database import (
    DatabaseHandler,
    add_user_profile_tables,
    upsert_user_profile_demographics,
    upsert_user_profile_lift,
    upsert_user_profile_lifts,
    upsert_user_profile_preference,
    upsert_user_profile_preferences,
)

# A stamp no write can produce, so an overwrite with the same values still shows.
STORED_STAMP = "2020-01-01 00:00:00"
LIFT_ROWS_SQL = "SELECT id, lift_key, weight_kg, reps, updated_at FROM user_profile_lifts ORDER BY id"
PREFERENCE_ROWS_SQL = "SELECT id, tier, rep_range, updated_at FROM user_profile_preferences ORDER BY id"


def _fresh_rows(db_path, query):
    """Read full rows on a new connection, outside the handler under test."""
    connection = sqlite3.connect(db_path)
    try:
        return [tuple(row) for row in connection.execute(query).fetchall()]
    finally:
        connection.close()


PROFILE_TABLES = {
    "user_profile": {
        "id",
        "gender",
        "age",
        "height_cm",
        "weight_kg",
        "experience_years",
        "updated_at",
    },
    "user_profile_lifts": {"id", "lift_key", "weight_kg", "reps", "updated_at"},
    "user_profile_preferences": {"id", "tier", "rep_range", "updated_at"},
}


def _columns(db, table):
    return {row["name"] for row in db.fetch_all(f"PRAGMA table_info({table})")}


def test_user_profile_tables_are_created_with_expected_columns(clean_db):
    add_user_profile_tables()

    for table, expected_columns in PROFILE_TABLES.items():
        assert expected_columns <= _columns(clean_db, table)

    lifts_indexes = clean_db.fetch_all("PRAGMA index_list(user_profile_lifts)")
    lift_unique_indexes = [row for row in lifts_indexes if row["unique"]]
    lift_index_columns = [
        column["name"]
        for index in lift_unique_indexes
        for column in clean_db.fetch_all(f"PRAGMA index_info({index['name']})")
    ]
    assert "lift_key" in lift_index_columns

    preference_indexes = clean_db.fetch_all("PRAGMA index_list(user_profile_preferences)")
    preference_unique_indexes = [row for row in preference_indexes if row["unique"]]
    preference_index_columns = [
        column["name"]
        for index in preference_unique_indexes
        for column in clean_db.fetch_all(f"PRAGMA index_info({index['name']})")
    ]
    assert "tier" in preference_index_columns


def test_user_profile_constraints_enforce_single_profile_and_valid_preferences(clean_db):
    clean_db.execute_query(
        """
        INSERT INTO user_profile (
            id, gender, age, height_cm, weight_kg, experience_years, updated_at
        )
        VALUES (1, 'Other', 30, 180, 80, 5, CURRENT_TIMESTAMP)
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        clean_db.execute_query(
            """
            INSERT INTO user_profile (
                id, gender, age, height_cm, weight_kg, experience_years, updated_at
            )
            VALUES (2, 'Other', 30, 180, 80, 5, CURRENT_TIMESTAMP)
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        clean_db.execute_query(
            """
            INSERT INTO user_profile_preferences (tier, rep_range, updated_at)
            VALUES ('main', 'moderate', CURRENT_TIMESTAMP)
            """
        )

    with pytest.raises(sqlite3.IntegrityError):
        clean_db.execute_query(
            """
            INSERT INTO user_profile_preferences (tier, rep_range, updated_at)
            VALUES ('complex', 'medium', CURRENT_TIMESTAMP)
            """
        )


def test_user_profile_upserts_update_without_replacing_rows(clean_db):
    upsert_user_profile_demographics(
        gender="Other",
        age=30,
        height_cm=180,
        weight_kg=80,
        experience_years=5,
        db=clean_db,
    )
    upsert_user_profile_demographics(
        gender="M",
        age=31,
        height_cm=181,
        weight_kg=82,
        experience_years=6,
        db=clean_db,
    )
    profile = clean_db.fetch_one("SELECT id, gender, age FROM user_profile")
    assert profile == {"id": 1, "gender": "M", "age": 31}

    upsert_user_profile_lift("barbell_bench_press", 100, 5, db=clean_db)
    first_lift = clean_db.fetch_one(
        "SELECT id FROM user_profile_lifts WHERE lift_key = ?",
        ("barbell_bench_press",),
    )
    upsert_user_profile_lift("barbell_bench_press", 105, 4, db=clean_db)
    updated_lift = clean_db.fetch_one(
        """
        SELECT id, weight_kg, reps
        FROM user_profile_lifts
        WHERE lift_key = ?
        """,
        ("barbell_bench_press",),
    )
    assert updated_lift == {"id": first_lift["id"], "weight_kg": 105.0, "reps": 4}

    upsert_user_profile_preference("complex", "heavy", db=clean_db)
    first_preference = clean_db.fetch_one(
        "SELECT id FROM user_profile_preferences WHERE tier = ?",
        ("complex",),
    )
    upsert_user_profile_preference("complex", "moderate", db=clean_db)
    updated_preference = clean_db.fetch_one(
        """
        SELECT id, rep_range
        FROM user_profile_preferences
        WHERE tier = ?
        """,
        ("complex",),
    )
    assert updated_preference == {"id": first_preference["id"], "rep_range": "moderate"}


@pytest.mark.parametrize("pass_handler", [True, False], ids=["caller-handler", "own-handler"])
def test_batch_lift_upsert_saves_in_order_and_keeps_row_ids(clean_db, test_db_path, pass_handler):
    upsert_user_profile_lift("barbell_bench_press", 100, 5, db=clean_db)
    bench_id = clean_db.fetch_one(
        "SELECT id FROM user_profile_lifts WHERE lift_key = 'barbell_bench_press'"
    )["id"]
    rows = [
        ("barbell_back_squat", 140.0, 5),
        ("barbell_bench_press", 105.0, None),
        ("barbell_back_squat", 150.0, 3),
    ]

    if pass_handler:
        upsert_user_profile_lifts([], db=clean_db)
        upsert_user_profile_lifts(rows, db=clean_db)
    else:
        upsert_user_profile_lifts([])
        upsert_user_profile_lifts(rows)

    stored = {
        lift_key: (row_id, weight_kg, reps)
        for row_id, lift_key, weight_kg, reps, _stamp in _fresh_rows(test_db_path, LIFT_ROWS_SQL)
    }
    assert set(stored) == {"barbell_bench_press", "barbell_back_squat"}
    assert stored["barbell_bench_press"] == (bench_id, 105.0, None)
    # A repeated key is written in payload order, so its last entry wins.
    assert stored["barbell_back_squat"][1:] == (150.0, 3)


@pytest.mark.parametrize("pass_handler", [True, False], ids=["caller-handler", "own-handler"])
def test_batch_lift_upsert_rolls_back_every_row_when_a_later_row_fails(
    clean_db, test_db_path, pass_handler
):
    """#957 N2: one failing row leaves the stored lifts as they were."""
    for lift_key, weight_kg, reps in (("barbell_bench_press", 100, 5), ("barbell_back_squat", 140, 5)):
        clean_db.execute_query(
            "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) VALUES (?, ?, ?, ?)",
            (lift_key, weight_kg, reps, STORED_STAMP),
        )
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
    rows = [
        ("barbell_bench_press", 110.0, 6),
        ("conventional_deadlift", 180.0, 3),
        ("barbell_back_squat", 150.0, 4),
    ]

    with pytest.raises(sqlite3.IntegrityError, match="forced lift write failure"):
        if pass_handler:
            upsert_user_profile_lifts(rows, db=clean_db)
        else:
            upsert_user_profile_lifts(rows)

    assert _fresh_rows(test_db_path, LIFT_ROWS_SQL) == before


@pytest.mark.parametrize("pass_handler", [True, False], ids=["caller-handler", "own-handler"])
def test_batch_preference_upsert_saves_every_tier_and_keeps_row_ids(
    clean_db, test_db_path, pass_handler
):
    upsert_user_profile_preference("complex", "heavy", db=clean_db)
    complex_id = clean_db.fetch_one(
        "SELECT id FROM user_profile_preferences WHERE tier = 'complex'"
    )["id"]
    rows = [("complex", "moderate"), ("accessory", "light"), ("isolated", "heavy")]

    if pass_handler:
        upsert_user_profile_preferences([], db=clean_db)
        upsert_user_profile_preferences(rows, db=clean_db)
    else:
        upsert_user_profile_preferences([])
        upsert_user_profile_preferences(rows)

    stored = {
        tier: (row_id, rep_range)
        for row_id, tier, rep_range, _stamp in _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL)
    }
    assert set(stored) == {"complex", "accessory", "isolated"}
    assert stored["complex"] == (complex_id, "moderate")
    assert stored["accessory"][1] == "light"
    assert stored["isolated"][1] == "heavy"


@pytest.mark.parametrize("pass_handler", [True, False], ids=["caller-handler", "own-handler"])
def test_batch_preference_upsert_rolls_back_every_tier_when_a_later_tier_fails(
    clean_db, test_db_path, pass_handler
):
    """#957 S2: one failing tier leaves the stored preferences as they were."""
    for tier in ("complex", "accessory", "isolated"):
        clean_db.execute_query(
            "INSERT INTO user_profile_preferences (tier, rep_range, updated_at) VALUES (?, 'heavy', ?)",
            (tier, STORED_STAMP),
        )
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
    rows = [("complex", "moderate"), ("accessory", "light"), ("isolated", "light")]

    with pytest.raises(sqlite3.IntegrityError, match="forced preference write failure"):
        if pass_handler:
            upsert_user_profile_preferences(rows, db=clean_db)
        else:
            upsert_user_profile_preferences(rows)

    assert _fresh_rows(test_db_path, PREFERENCE_ROWS_SQL) == before


def test_erase_data_recreates_user_profile_tables(client, clean_db):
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
    clean_db.execute_query(
        """
        INSERT INTO user_profile_preferences (tier, rep_range, updated_at)
        VALUES ('complex', 'heavy', CURRENT_TIMESTAMP)
        """
    )

    response = client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})

    assert response.status_code == 200
    assert response.get_json()["ok"] is True

    with DatabaseHandler() as db:
        for table, expected_columns in PROFILE_TABLES.items():
            assert expected_columns <= _columns(db, table)
            row = db.fetch_one(f"SELECT COUNT(*) AS count FROM {table}")
            assert row is not None
            assert row["count"] == 0
