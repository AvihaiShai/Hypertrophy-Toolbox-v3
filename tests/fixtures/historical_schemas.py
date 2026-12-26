"""Databases shipped or created by the app in October and November 2025.

The table definitions are copied from history instead of being built by today's
initializer, so a change to the current schema cannot quietly modernize them.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from utils import db_isolation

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

# utils/db_initializer.py at a578b8cc613b279b7079f5a3a330dc647c4e9144
# (Oct 30) and bf8484c73de93c81e46fc50cf989b5967e10bfee (Nov 11).
# Both revisions use the same initializer blob.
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

# utils/database.py at bf8484c73de93c81e46fc50cf989b5967e10bfee (Nov 11).
NOVEMBER_2025_ID_KEYED = (
    f"""CREATE TABLE exercises (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exercise_name TEXT UNIQUE NOT NULL, {_EXERCISE_COLUMNS})""",
    f"""CREATE TABLE user_selection ({_PLAN_COLUMNS.replace("rir INTEGER,", "rir INTEGER DEFAULT 0,")}
        FOREIGN KEY (exercise) REFERENCES exercises(exercise_name) ON DELETE CASCADE)""",
    """CREATE TABLE workout_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        routine TEXT,
        exercise TEXT,
        planned_sets INTEGER,
        planned_min_reps INTEGER,
        planned_max_reps INTEGER,
        planned_rir INTEGER,
        planned_rpe REAL,
        planned_weight REAL,
        scored_min_reps INTEGER,
        scored_max_reps INTEGER,
        scored_rir INTEGER,
        scored_rpe REAL,
        scored_weight REAL,
        last_progression_date DATE,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        workout_plan_id INTEGER,
        FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id) ON DELETE CASCADE)""",
)

# utils/db_initializer.py at e47bd515c375b05aa41f0a44e213e986de0d4bb1 (Nov 15).
NOVEMBER_2025_NAME_KEYED = (
    OCTOBER_2025[0],
    "CREATE UNIQUE INDEX idx_exercise_name_nocase ON exercises(exercise_name COLLATE NOCASE)",
    f"""CREATE TABLE exercise_isolated_muscles (
        exercise_name TEXT NOT NULL,
        muscle TEXT NOT NULL,
        PRIMARY KEY (exercise_name, muscle),
        FOREIGN KEY (exercise_name) REFERENCES exercises(exercise_name) ON DELETE CASCADE)""",
    "CREATE INDEX idx_eim_muscle ON exercise_isolated_muscles(muscle)",
    f"""CREATE TABLE user_selection ({_PLAN_COLUMNS}
        FOREIGN KEY (exercise) REFERENCES exercises(exercise_name) ON DELETE CASCADE,
        UNIQUE (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight))""",
    "CREATE INDEX idx_user_selection_exercise ON user_selection(exercise)",
    f"""CREATE TABLE workout_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workout_plan_id INTEGER,
        routine TEXT NOT NULL,
        exercise TEXT NOT NULL, {_LOG_COLUMNS}
        FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id) ON DELETE CASCADE)""",
)

# utils/maintenance.py::normalize_and_rebuild_eim at
# 79c4161348351dbcd5bdd940e7e5fd0a02bd320b. The November script populated an
# existing table. This maintenance function contains the extra-ID CREATE.
EXTRA_ID_MAPPING = (
    """CREATE TABLE exercise_isolated_muscles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exercise_name TEXT NOT NULL,
        muscle TEXT NOT NULL)""",
    """CREATE UNIQUE INDEX idx_eim_exercise_muscle
        ON exercise_isolated_muscles(exercise_name, muscle)""",
    "CREATE INDEX idx_eim_muscle ON exercise_isolated_muscles(muscle)",
    "CREATE INDEX idx_eim_ex ON exercise_isolated_muscles(exercise_name)",
)

# utils/program_backup.py at 720cb0e4f3735d8c74148041ad524c721c7451ed
# and 6b995352c378c6fd422a8af36ccfb09eaddbe0a8.
def saved_program_schema(*, superset: bool) -> tuple[str, ...]:
    optional = "superset_group TEXT DEFAULT NULL," if superset else ""
    return (
        """CREATE TABLE program_backups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            note TEXT,
            backup_type TEXT NOT NULL DEFAULT 'manual',
            schema_version INTEGER NOT NULL DEFAULT 1,
            item_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (name, created_at))""",
        f"""CREATE TABLE program_backup_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            backup_id INTEGER NOT NULL,
            routine TEXT NOT NULL,
            exercise TEXT NOT NULL,
            sets INTEGER NOT NULL,
            min_rep_range INTEGER NOT NULL,
            max_rep_range INTEGER NOT NULL,
            rir INTEGER,
            rpe REAL,
            weight REAL NOT NULL,
            exercise_order INTEGER,
            {optional}
            FOREIGN KEY (backup_id) REFERENCES program_backups(id) ON DELETE CASCADE)""",
        "CREATE INDEX idx_backup_items_backup_id ON program_backup_items(backup_id)",
        "CREATE INDEX idx_backups_type ON program_backups(backup_type)",
        "CREATE INDEX idx_backups_created_at ON program_backups(created_at DESC)",
    )


# Snapshots of sqlite_schema.sql in the tracked data/database.db blobs. These
# contain schema only. AUTOINCREMENT recreates sqlite_sequence. Keep even the
# stored line endings so the complete schema can be checked against each blob.
# a578b8cc   da6e4b718073824abeae26e479aa6a2ce3d11524
# e47bd515^  d02c074f3c5f3af04ce228fcdf92561e731625d2
# e47bd515   4b7bbdd216db980be9b24ef0b8adb98386b96d6a
_SHIPPED_COMMON = (
    """CREATE TABLE progression_goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exercise TEXT NOT NULL,
                    goal_type TEXT NOT NULL,
                    current_value REAL,
                    target_value REAL,
                    goal_date DATE NOT NULL,
                    created_at DATETIME NOT NULL,
                    completed BOOLEAN DEFAULT 0,
                    completed_at DATETIME
                )""",
    """CREATE TABLE volume_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            training_days INTEGER NOT NULL,
            created_at DATETIME NOT NULL
        )""",
)
_SHIPPED_EARLY = (
    """CREATE TABLE "exercises" (
\t"exercise_name"\tTEXT NOT NULL,
\t"primary_muscle_group"\tTEXT,
\t"secondary_muscle_group"\tTEXT,
\t"tertiary_muscle_group"\tTEXT,
\t"advanced_isolated_muscles"\tTEXT,
\t"force"\tTEXT,
\t"equipment"\tTEXT,
\t"utility"\tTEXT,
\t"mechanic"\tTEXT,
\t"grips"\tTEXT,
\t"difficulty"\tTEXT,
\t"stabilizers"\tTEXT,
\t"synergists"\tTEXT
)""",
    """CREATE TABLE user_selection (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        routine TEXT NOT NULL,
        exercise TEXT NOT NULL,
        sets INTEGER NOT NULL,
        min_rep_range INTEGER NOT NULL,
        max_rep_range INTEGER NOT NULL,
        rir INTEGER,
        rpe REAL,
        weight REAL NOT NULL, exercise_order INTEGER,
        UNIQUE (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)
    )""",
    """CREATE TABLE workout_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workout_plan_id INTEGER,
        routine TEXT NOT NULL,
        exercise TEXT NOT NULL,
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
        FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id)
    )""",
)
OCTOBER_VOLUME = (
    """CREATE TABLE muscle_volumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL,
            muscle_group TEXT NOT NULL,
            weekly_sets INTEGER NOT NULL,
            sets_per_session REAL NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (plan_id) REFERENCES volume_plans (id)
        )""",
)
_NOVEMBER_VOLUME = (
    """CREATE TABLE muscle_volumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL,
            muscle_group TEXT NOT NULL,
            weekly_sets INTEGER NOT NULL,
            sets_per_session REAL NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (plan_id) REFERENCES volume_plans (id) ON DELETE CASCADE
        )""",
)
_SHIPPED_NOVEMBER_15 = (
    """CREATE TABLE exercise_isolated_muscles (
            exercise_name TEXT NOT NULL,
            muscle TEXT NOT NULL,
            PRIMARY KEY (exercise_name, muscle),
            FOREIGN KEY (exercise_name) REFERENCES exercises(exercise_name) ON DELETE CASCADE
        )""",
    """CREATE TABLE exercises (
            exercise_name TEXT PRIMARY KEY,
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
        )""",
    """CREATE TABLE muscle_alias (
  alias TEXT PRIMARY KEY,
  canonical TEXT NOT NULL
)""".replace("\n", "\r\n"),
    """CREATE TABLE muscle_aliases (
  alias     TEXT PRIMARY KEY COLLATE NOCASE,
  canonical TEXT NOT NULL
)""".replace("\n", "\r\n"),
    """CREATE TABLE user_selection (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            routine TEXT NOT NULL,
            exercise TEXT NOT NULL,
            sets INTEGER NOT NULL,
            min_rep_range INTEGER NOT NULL,
            max_rep_range INTEGER NOT NULL,
            rir INTEGER,
            rpe REAL,
            weight REAL NOT NULL, exercise_order INTEGER,
            FOREIGN KEY (exercise) REFERENCES exercises(exercise_name) ON DELETE CASCADE,
            UNIQUE (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)
        )""",
    """CREATE TABLE workout_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workout_plan_id INTEGER,
            routine TEXT NOT NULL,
            exercise TEXT NOT NULL,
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
            FOREIGN KEY (workout_plan_id) REFERENCES user_selection(id) ON DELETE CASCADE
        )""",
    """CREATE TRIGGER exercises_norm_ins
AFTER INSERT ON exercises
BEGIN
  UPDATE exercises
  SET primary_muscle_group = COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.primary_muscle_group))), TRIM(NEW.primary_muscle_group)),
      secondary_muscle_group = COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.secondary_muscle_group))), TRIM(NEW.secondary_muscle_group)),
      tertiary_muscle_group  = COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.tertiary_muscle_group))),  TRIM(NEW.tertiary_muscle_group))
  WHERE rowid = NEW.rowid;
END""".replace("\n", "\r\n"),
    """CREATE TRIGGER exercises_norm_upd
AFTER UPDATE OF primary_muscle_group, secondary_muscle_group, tertiary_muscle_group ON exercises
WHEN
  NEW.primary_muscle_group  != COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.primary_muscle_group))),  TRIM(NEW.primary_muscle_group)) OR
  NEW.secondary_muscle_group!= COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.secondary_muscle_group))),TRIM(NEW.secondary_muscle_group)) OR
  NEW.tertiary_muscle_group != COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.tertiary_muscle_group))), TRIM(NEW.tertiary_muscle_group))
BEGIN
  UPDATE exercises
  SET primary_muscle_group = COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.primary_muscle_group))), TRIM(NEW.primary_muscle_group)),
      secondary_muscle_group = COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.secondary_muscle_group))), TRIM(NEW.secondary_muscle_group)),
      tertiary_muscle_group  = COALESCE((SELECT canonical FROM muscle_aliases WHERE alias = LOWER(TRIM(NEW.tertiary_muscle_group))),  TRIM(NEW.tertiary_muscle_group))
  WHERE rowid = NEW.rowid;
END""".replace("\n", "\r\n"),
    """CREATE INDEX idx_eim_muscle
        ON exercise_isolated_muscles(muscle)
        """,
    """CREATE UNIQUE INDEX idx_exercise_name_nocase
        ON exercises(exercise_name COLLATE NOCASE)
        """,
    """CREATE INDEX idx_user_selection_exercise
        ON user_selection(exercise)
        """,
)

SHIPPED_LAYOUTS = {
    "shipped-oct30": _SHIPPED_COMMON + _SHIPPED_EARLY + OCTOBER_VOLUME,
    "shipped-nov11": _SHIPPED_COMMON + _SHIPPED_EARLY + _NOVEMBER_VOLUME,
    "shipped-nov15": _SHIPPED_COMMON + _NOVEMBER_VOLUME + _SHIPPED_NOVEMBER_15,
}

# The volume initializer used CREATE TABLE IF NOT EXISTS. An October volume
# table could outlive the catalog that was present when it was created.
OCTOBER_VOLUME_LAYOUTS = {
    "october-initialized": _SHIPPED_COMMON + OCTOBER_VOLUME + OCTOBER_2025,
    "november-after-october": _SHIPPED_COMMON + OCTOBER_VOLUME + _SHIPPED_NOVEMBER_15,
}


def create_layout(
    path: Path,
    layout: str,
    *,
    logs: str = "mixed",
    current_schema: Path | None = None,
    journal: str = "DELETE",
    mixed_order: bool = False,
) -> Path:
    """Create a scratch source with sparse IDs and literal values that startup can change.

    "mixed" logs include a uniquely matchable NULL, an unmatched NULL, and a
    linked log. "unlinked" leaves just the NULL links. "no-logs" keeps the
    plan. "empty" leaves all tables empty.
    """
    db_isolation.refuse_personal(path, "build a database")
    db_isolation.require_database(path, "build a historical database")
    schemas = {
        **SHIPPED_LAYOUTS,
        **OCTOBER_VOLUME_LAYOUTS,
        "october": OCTOBER_2025,
        "november-id": NOVEMBER_2025_ID_KEYED,
        "november-name": NOVEMBER_2025_NAME_KEYED,
        "october-extra-mapping": OCTOBER_2025 + EXTRA_ID_MAPPING,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    if layout in ("current-extra-mapping", "current-order", "current"):
        if current_schema is None:
            raise ValueError("A current schema template is required")
        path.write_bytes(current_schema.read_bytes())
        schema = ()
    else:
        schema = schemas[layout]
    with closing(sqlite3.connect(path)) as connection, connection:
        assert connection.execute(f"PRAGMA journal_mode = {journal}").fetchone() == (journal.lower(),)
        if layout == "current-extra-mapping":
            # This historical layout predates the singleton. The current
            # template would otherwise give even the empty fixture a row.
            connection.execute("DROP TABLE reset_generation")
            connection.execute("DROP TABLE exercise_isolated_muscles")
            schema = EXTRA_ID_MAPPING
        if layout == "current-order":
            connection.execute("ALTER TABLE user_selection DROP COLUMN exercise_order")
        for statement in schema:
            connection.execute(statement)
        if logs != "empty":
            _populate_layout(connection, layout, logs=logs, mixed_order=mixed_order)
    return path


def _populate_layout(
    connection: sqlite3.Connection, layout: str, *, logs: str, mixed_order: bool
) -> None:
    catalog_values = [
        ("  Stored Press  ", "CHEST", None, "barbell", "", ""),
        ("Held Row", "BACK", "Traps", "dumbbell", None, "lats,traps"),
        ("Gapped Squat", "QUADS", "", "", "manual", "quads"),
    ]
    fields = (
        "exercise_name, primary_muscle_group, secondary_muscle_group, equipment, "
        "utility, advanced_isolated_muscles"
    )
    if layout == "november-id":
        connection.executemany(
            f"INSERT INTO exercises (id, {fields}) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(row_id, *row) for row_id, row in zip((3, 15, 24), catalog_values)],
        )
        connection.execute("UPDATE sqlite_sequence SET seq = 90 WHERE name = 'exercises'")
    else:
        connection.executemany(f"INSERT INTO exercises ({fields}) VALUES (?, ?, ?, ?, ?, ?)", catalog_values)

    name_by_id = {20: "  Stored Press  ", 6: "Held Row", 35: "Gapped Squat", 12: "Held Row"}
    connection.executemany(
        "INSERT INTO user_selection (id, routine, exercise, sets, min_rep_range, max_rep_range, "
        "rir, rpe, weight) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (20, "Upper B", name_by_id[20], 3, 6, 8, 2, 8.0, 50.25),
            (6, "Upper A", name_by_id[6], 3, 6, 8, 2, 8.0, 50.25),
            (35, "Lower", name_by_id[35], 5, 3, 5, None, None, 105.5),
            (12, "Mixed", name_by_id[12], 4, 8, 12, 1, 9.5, 42.5),
        ],
    )
    connection.execute("UPDATE sqlite_sequence SET seq = 120 WHERE name = 'user_selection'")
    if mixed_order:
        if not layout.startswith("current") and layout not in SHIPPED_LAYOUTS and layout != "november-after-october":
            connection.execute("ALTER TABLE user_selection ADD COLUMN exercise_order INTEGER")
        connection.execute("UPDATE user_selection SET exercise_order = 1 WHERE id IN (6, 20)")
        connection.execute("UPDATE user_selection SET exercise_order = 9 WHERE id = 12")
    if logs in ("mixed", "unlinked"):
        entries: list[tuple[int, int | None, str, str, str | None, str | None]] = [
            (17, None, "Upper A", name_by_id[6], "", "2025-11-11 13:11:47.000700"),
            (31, None, "Unmatched", "Free log entry", None, None),
        ]
        if logs == "mixed":
            entries.insert(
                0, (9, 20, "Upper B", name_by_id[20], "2025-10-30", "2025-10-30T12:07:05.123456+02:00")
            )
        connection.executemany(
            "INSERT INTO workout_log (id, workout_plan_id, routine, exercise, planned_sets, "
            "planned_min_reps, planned_max_reps, planned_rir, planned_rpe, planned_weight, "
            "scored_weight, scored_min_reps, scored_max_reps, scored_rir, scored_rpe, "
            "last_progression_date, created_at) VALUES (?, ?, ?, ?, 3, 6, 8, 2, 8.0, 50.25, "
            "52.5, 6, 7, 1, 9.0, ?, ?)",
            entries,
        )
        connection.execute("UPDATE sqlite_sequence SET seq = 75 WHERE name = 'workout_log'")

    if layout.endswith("extra-mapping"):
        connection.executemany(
            "INSERT INTO exercise_isolated_muscles (id, exercise_name, muscle) VALUES (?, ?, ?)",
            [(7, "Held Row", "rear delts"), (18, "Held Row", "biceps"), (33, "  Stored Press  ", "pecs")],
        )
        connection.execute("UPDATE sqlite_sequence SET seq = 80 WHERE name = 'exercise_isolated_muscles'")
    elif layout in ("november-name", "shipped-nov15", "november-after-october", "current", "current-order"):
        connection.execute("INSERT INTO exercise_isolated_muscles VALUES ('Held Row', 'rear delts')")
    if layout in SHIPPED_LAYOUTS or layout in OCTOBER_VOLUME_LAYOUTS:
        connection.execute(
            "INSERT INTO progression_goals (exercise, goal_type, goal_date, created_at) "
            "VALUES ('Held Row', 'weight', '2025-12-01', '2025-11-01 12:34:56')"
        )
        connection.execute("INSERT INTO volume_plans VALUES (7, 3, '2025-11-01 12:34:56')")
        connection.execute("INSERT INTO muscle_volumes VALUES (14, 7, 'Back', 9, 3.0, 'optimal')")
    if layout in ("shipped-nov15", "november-after-october"):
        connection.execute("INSERT INTO muscle_alias VALUES ('back', 'Older alias')")
        connection.execute("INSERT INTO muscle_aliases VALUES ('back', 'Upper Back')")
    if layout.startswith("current"):
        connection.execute(
            "UPDATE exercises SET movement_pattern = 'historical pattern', "
            "movement_subpattern = NULL, youtube_video_id = 'local video', media_path = '' "
            "WHERE exercise_name = 'Held Row'"
        )


def build(path: Path, schema: tuple[str, ...], *, exercises: int = 5, logs: int = 1) -> Path:
    """Write *schema* to *path* with three plan rows and *logs* linked log rows."""
    db_isolation.refuse_personal(path, "build a database")
    db_isolation.require_database(path, "build a historical database")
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
