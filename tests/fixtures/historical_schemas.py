"""Databases in the layouts the app created in October and November 2025.

The table definitions are copied from history instead of being built by today's
initializer, so a change to the current schema cannot quietly modernize them.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

_LOG_COLUMNS = """
    planned_sets INTEGER,
    planned_min_reps INTEGER,
    planned_max_reps INTEGER,
    planned_rir INTEGER,
    planned_rpe REAL,
    planned_weight REAL,
    scored_weight REAL,
    scored_min_reps INTEGER,
    scored_max_reps INTEGER,
    scored_rir INTEGER,
    scored_rpe REAL,
    last_progression_date TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
"""

_EXERCISE_COLUMNS = """
    primary_muscle_group TEXT,
    secondary_muscle_group TEXT,
    tertiary_muscle_group TEXT,
    advanced_isolated_muscles TEXT,
    utility TEXT,
    grips TEXT,
    stabilizers TEXT,
    synergists TEXT,
    force TEXT,
    equipment TEXT,
    mechanic TEXT,
    difficulty TEXT
"""

_PLAN_COLUMNS = """
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    routine TEXT NOT NULL,
    exercise TEXT NOT NULL,
    sets INTEGER NOT NULL,
    min_rep_range INTEGER NOT NULL,
    max_rep_range INTEGER NOT NULL,
    rir INTEGER,
    rpe REAL,
    weight REAL NOT NULL,
"""

# utils/db_initializer.py at a578b8cc, 30 October 2025.
OCTOBER_2025 = (
    f"CREATE TABLE exercises (exercise_name TEXT PRIMARY KEY, {_EXERCISE_COLUMNS})",
    f"""CREATE TABLE user_selection ({_PLAN_COLUMNS}
        UNIQUE (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight))""",
    f"""CREATE TABLE workout_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workout_plan_id INTEGER,
        routine TEXT NOT NULL,
        exercise TEXT NOT NULL, {_LOG_COLUMNS}
        FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id))""",
)

# utils/database.py at the parent of e47bd515, 11 November 2025. Exercises are
# keyed by id there, and both foreign keys already cascade.
NOVEMBER_2025_ID_KEYED = (
    f"""CREATE TABLE exercises (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exercise_name TEXT UNIQUE NOT NULL, {_EXERCISE_COLUMNS})""",
    f"""CREATE TABLE user_selection ({_PLAN_COLUMNS}
        FOREIGN KEY (exercise) REFERENCES exercises(exercise_name) ON DELETE CASCADE)""",
    f"""CREATE TABLE workout_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workout_plan_id INTEGER,
        routine TEXT,
        exercise TEXT, {_LOG_COLUMNS}
        FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id) ON DELETE CASCADE)""",
)


def build(path: Path, schema: tuple[str, ...], *, exercises: int = 5, logs: int = 1) -> Path:
    """Write *schema* to *path* with three plan rows and *logs* linked log rows."""
    with closing(sqlite3.connect(path)) as connection, connection:
        for statement in schema:
            connection.execute(statement)
        connection.executemany(
            "INSERT INTO exercises (exercise_name, primary_muscle_group) VALUES (?, 'Chest')",
            [(f"Exercise {number}",) for number in range(exercises)],
        )
        connection.executemany(
            "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, "
            "rir, rpe, weight) VALUES ('Routine A', ?, 3, 6, 8, 2, 8.0, 50.0)",
            [("Exercise 2",), ("Exercise 0",), ("Exercise 1",)],
        )
        connection.execute(
            "INSERT INTO workout_log (workout_plan_id, routine, exercise, scored_weight) "
            "SELECT id, routine, exercise, 52.5 FROM user_selection ORDER BY id LIMIT ?",
            (logs,),
        )
    return path
