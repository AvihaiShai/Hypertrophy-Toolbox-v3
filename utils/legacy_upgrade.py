"""Lossless startup conversion of historical plan, log and catalog tables."""
from __future__ import annotations

import hashlib
import re
import sqlite3

from utils.catalog_upgrade import CATALOG_OWNED_COLUMNS, upgrade_protected_catalog
from utils.database import DatabaseHandler, add_volume_tracking_tables
from utils.db_initializer import (
    CATALOG_MARKER,
    PLAN_MARKER,
    UnsupportedSchemaError,
    _initialize_exercises_table,
    _initialize_isolated_muscles_table,
    _initialize_user_selection_table,
    _initialize_workout_log_table,
    marker_sql,
)
from utils.normalization import split_csv
from utils.schema_registry import ensure_exercise_order_column, run_all_initializers
from utils.schema_snapshot import quote_identifier, raw_text, row_digest

CORE_TABLES = ("exercises", "exercise_isolated_muscles", "user_selection", "workout_log")
VOLUME_CASCADE = "muscle_volumes.plan_id cascade"

# SHA-256 of sqlite_schema.sql from the shipped databases, including whitespace.
# The quoted keyless catalog was already present when the early initializer ran.
# Never trust a trigger by name or normalize its executable SQL for comparison.
_SHIPPED_KEYLESS = "9a1452661ae31bec40fcb6eedebb793f65d14e9d503478251f46273bb208e859"
_OCTOBER_MUSCLE_VOLUMES = "607f77021f85eb5b23e7d365fe8f7bf4ed309bd8fb3afbc0377741fe7f7646a0"
_NOVEMBER_NORMALIZATION = {
    "muscle_aliases": ("table", "muscle_aliases", "49516a655f069ba1ae59698ca8a9cf0540085557e84806636cf387653dc237f2"),
    "exercises_norm_ins": ("trigger", "exercises", "5fa8334baa9237674517f6f3db89e9b6bbf4f4c3807eedf61ba1e136680bad41"),
    "exercises_norm_upd": ("trigger", "exercises", "b2e29bf34018d84b2bfe54b0683385431ea10a6665e3825ecbbfa85657bb571f"),
}


# Oct 30 / Nov 11 startup (a578b8cc, bf8484c7), Nov 11 standalone
# (bf8484c7), Nov 15 startup (e47bd515), and maintenance (79c41613).
_CATALOG_BASE = (
    "primary_muscle_group", "secondary_muscle_group", "tertiary_muscle_group",
    "advanced_isolated_muscles", "utility", "grips", "stabilizers", "synergists",
    "force", "equipment", "mechanic", "difficulty",
)
_ID = "id integer primary key autoincrement"
_CATALOG_NAME = "exercise_name text primary key"
_CATALOG_ID = (_ID, "exercise_name text unique not null")
_PLAN_BASE = (
    _ID, "routine text not null", "exercise text not null", "sets integer not null",
    "min_rep_range integer not null", "max_rep_range integer not null",
)
_PLAN_UNIQUE = "unique(routine,exercise,sets,min_rep_range,max_rep_range,rir,rpe,weight)"
_PLAN_KEY = "foreign key(exercise)references exercises(exercise_name)on delete cascade"
_LOG_SCORES = (
    "planned_sets integer", "planned_min_reps integer", "planned_max_reps integer",
    "planned_rir integer", "planned_rpe real", "planned_weight real",
)
_SCORED_REPS = (
    "scored_min_reps integer", "scored_max_reps integer", "scored_rir integer",
    "scored_rpe real",
)
_LOG_KEY = "foreign key(workout_plan_id)references user_selection(id)"
_LOG_FIELDS = (
    _ID, "workout_plan_id integer", "routine text not null", "exercise text not null",
    *_LOG_SCORES, "scored_weight real", *_SCORED_REPS,
    "last_progression_date text", "created_at timestamp default current_timestamp",
)
_OCTOBER_LOG = (*_LOG_FIELDS, _LOG_KEY)
_MAPPING_NAMES = ("exercise_name text not null", "muscle text not null")
_MAPPING_KEY = "foreign key(exercise_name)references exercises(exercise_name)on delete cascade"
_MAPPING_PAIR = "primary key(exercise_name,muscle)"
_PLAN_ADDITIONS = (
    "exercise_order integer", "superset_group text default null",
    "execution_style text default 'standard'", "time_cap_seconds integer default null",
    "emom_interval_seconds integer default null", "emom_rounds integer default null",
)
_CATALOG_ADDITIONS = tuple(f"{column} text" for column in CATALOG_OWNED_COLUMNS)
_EXPECTED_INDEXES = {
    "idx_exercise_name_nocase": (
        "exercises", "create unique index idx_exercise_name_nocase on exercises(exercise_name collate nocase)",
    ),
    "idx_eim_exercise_muscle": (
        "exercise_isolated_muscles",
        "create unique index idx_eim_exercise_muscle on exercise_isolated_muscles(exercise_name,muscle)",
    ),
    "idx_eim_muscle": (
        "exercise_isolated_muscles", "create index idx_eim_muscle on exercise_isolated_muscles(muscle)",
    ),
    "idx_eim_ex": (
        "exercise_isolated_muscles", "create index idx_eim_ex on exercise_isolated_muscles(exercise_name)",
    ),
    "idx_user_selection_exercise": (
        "user_selection", "create index idx_user_selection_exercise on user_selection(exercise)",
    ),
}


def _matches_shipped_object(schema: dict, name: str, kind: str, owner: str, digest: str) -> bool:
    entry = schema.get(name)
    if not entry or entry[:2] != (kind, owner) or not entry[2]:
        return False
    return hashlib.sha256(entry[2].encode("utf-8")).hexdigest() == digest


def _normalize(sql: str) -> str:
    # The initializer definitions use bare identifiers. Never remove quote
    # delimiters: SQLite can interpret even double-quoted defaults as text.
    parts = re.split(r"('(?:''|[^'])*')", sql)
    for index in range(0, len(parts), 2):
        part = parts[index].lower()
        parts[index] = re.sub(r"\s*([(),])\s*", r"\1", re.sub(r"\s+", " ", part))
    return "".join(parts).strip().rstrip(";")


def _table_matches(
    schema: dict[str, tuple[str, str, str | None]],
    table: str,
    required: tuple[str, ...],
    optional: tuple[str, ...] = (),
) -> bool:
    entry = schema.get(table)
    if entry is None or entry[0] != "table" or entry[2] is None:
        return False
    sql = _normalize(entry[2])
    prefix = f"create table {table}("
    if not sql.startswith(prefix) or not sql.endswith(")"):
        return False
    declarations = re.split(r",(?![^()]*\))", sql[len(prefix):-1])
    return tuple(field for field in declarations if field not in optional) == required


def schema_objects(connection: sqlite3.Connection) -> dict[str, tuple[str, str, str | None]]:
    return {
        name: (kind, table, sql)
        for kind, name, table, sql in connection.execute(
            # Triggers have a separate namespace. Prefer the table or index in
            # this lookup and inspect all trigger bodies in _check_dependencies.
            "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY type = 'trigger' DESC"
        )
    }


def _matches_index(schema: dict, name: str) -> bool:
    entry = schema.get(name)
    table, expected = _EXPECTED_INDEXES[name]
    return bool(entry and entry[:2] == ("index", table) and entry[2]
                and _normalize(entry[2]) == expected)


def has_october_volumes(connection: sqlite3.Connection) -> bool:
    """The original child can survive every later CREATE TABLE IF NOT EXISTS."""
    row = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = 'muscle_volumes'"
    ).fetchone()
    return bool(row and row[0] and hashlib.sha256(row[0].encode("utf-8")).hexdigest() == _OCTOBER_MUSCLE_VOLUMES)


def historical_replacements(
    connection: sqlite3.Connection, pending: tuple[str, ...],
) -> tuple[str, ...] | None:
    """Return the historical tables to rebuild, or None for ordinary startup."""
    schema = schema_objects(connection)
    catalog_fields = tuple(f"{column} text" for column in _CATALOG_BASE)
    named_catalog = _table_matches(
        schema, "exercises", (_CATALOG_NAME, *catalog_fields), _CATALOG_ADDITIONS,
    )
    keyless_catalog = _matches_shipped_object(schema, "exercises", "table", "exercises", _SHIPPED_KEYLESS)
    id_catalog = _table_matches(
        schema, "exercises", (*_CATALOG_ID, *catalog_fields), _CATALOG_ADDITIONS,
    )
    plan_fields = (*_PLAN_BASE, "rir integer", "rpe real", "weight real not null")
    old_plan = _table_matches(schema, "user_selection", (*plan_fields, _PLAN_UNIQUE), _PLAN_ADDITIONS)
    old_log = _table_matches(schema, "workout_log", _OCTOBER_LOG)
    current_plan = _table_matches(
        schema, "user_selection", (*plan_fields, _PLAN_KEY, _PLAN_UNIQUE), _PLAN_ADDITIONS,
    )
    current_log = _table_matches(schema, "workout_log", (*_LOG_FIELDS, _LOG_KEY + "on delete cascade"))
    alternate_plan = _table_matches(
        schema, "user_selection",
        (*_PLAN_BASE, "rir integer default 0", "rpe real", "weight real not null", _PLAN_KEY),
        _PLAN_ADDITIONS,
    )
    alternate_log = _table_matches(
        schema, "workout_log",
        (_ID, "routine text", "exercise text", *_LOG_SCORES, *_SCORED_REPS,
         "scored_weight real", "last_progression_date date",
         "created_at datetime default current_timestamp", "workout_plan_id integer",
         _LOG_KEY + "on delete cascade"),
    )
    current_mapping = _table_matches(
        schema, "exercise_isolated_muscles", (*_MAPPING_NAMES, _MAPPING_PAIR, _MAPPING_KEY),
    )
    extra_id_mapping = _table_matches(
        schema, "exercise_isolated_muscles", (_ID, *_MAPPING_NAMES),
    ) and all(
        _matches_index(schema, name)
        for name in ("idx_eim_exercise_muscle", "idx_eim_muscle", "idx_eim_ex")
    )
    known_mapping = current_mapping or extra_id_mapping or "exercise_isolated_muscles" not in schema
    replacements: list[str] = []
    if keyless_catalog and old_plan and old_log and (extra_id_mapping or "exercise_isolated_muscles" not in schema):
        replacements.extend(("exercises", "user_selection", "workout_log"))
    elif known_mapping and named_catalog and old_plan and old_log:
        replacements.extend(("user_selection", "workout_log"))
    elif known_mapping and id_catalog and alternate_plan and alternate_log:
        replacements.extend(("exercises", "user_selection", "workout_log"))
    else:
        november_additions = (
            named_catalog and current_mapping and _matches_index(schema, "idx_exercise_name_nocase")
            and _historical_additions(schema, pending)
        )
        if not (november_additions or extra_id_mapping):
            return None
        if not named_catalog:
            raise UnsupportedSchemaError("Unrecognized exercises layout beside the historical mapping")
        if not current_plan:
            raise UnsupportedSchemaError("Unrecognized user_selection layout in the historical core")
        if not current_log:
            raise UnsupportedSchemaError("Unrecognized workout_log layout in the historical core")
    if extra_id_mapping:
        replacements.append("exercise_isolated_muscles")
    # October's non-cascading volume table can survive later catalog upgrades.
    if VOLUME_CASCADE in pending:
        replacements.append("muscle_volumes")
    _check_dependencies(connection, schema, tuple(replacements))
    _preflight_values(connection, schema, id_catalog=id_catalog, october_log=old_log)
    return tuple(replacements)


def _historical_additions(schema: dict, pending: tuple[str, ...]) -> bool:
    """A current-looking core needs identifiable historical additive work."""
    if any(item.startswith(("exercises.", "user_selection.")) and
           item != "user_selection.exercise_order" for item in pending):
        return True
    if not any(item.startswith("program_backup_items.") for item in pending):
        return False
    return _table_matches(
        schema, "program_backup_items",
        (_ID, "backup_id integer not null", *_PLAN_BASE[1:], "rir integer", "rpe real",
         "weight real not null", "exercise_order integer",
         "foreign key(backup_id)references program_backups(id)on delete cascade"),
        ("superset_group text default null", "superset_group text"),
    )


def _check_dependencies(
    connection: sqlite3.Connection,
    schema: dict[str, tuple[str, str, str | None]],
    replacements: tuple[str, ...],
    *,
    protect_core: bool = True,
) -> None:
    # Rebuilding the independent volume table leaves the November core intact.
    normalization = protect_core and set(CORE_TABLES).isdisjoint(replacements) and all(
        _matches_shipped_object(schema, name, *signature)
        for name, signature in _NOVEMBER_NORMALIZATION.items()
    )
    if any(name.startswith("_legacy_953_") for name in schema):
        raise UnsupportedSchemaError("Unexpected historical conversion table name")
    protected_tables = set(replacements)
    if protect_core:
        protected_tables.update(CORE_TABLES)
    for name, kind, owner, sql in connection.execute("SELECT name, type, tbl_name, sql FROM sqlite_schema"):
        if name in _EXPECTED_INDEXES and (protect_core or owner in replacements) and not _matches_index(schema, name):
            raise UnsupportedSchemaError(f"Unexpected definition of index {name}")
        if kind == "index" and owner in replacements and sql and name not in _EXPECTED_INDEXES:
            raise UnsupportedSchemaError(f"Cannot rebuild {owner} with unexpected index {name}")
        if kind in ("view", "trigger") and sql:
            if normalization and name in _NOVEMBER_NORMALIZATION and schema[name][0] == "trigger":
                continue
            names = set(re.findall(r"\w+", sql.lower()))
            if names.intersection(protected_tables) or (protect_core and "catalog_version" in names):
                raise UnsupportedSchemaError(f"Unexpected {kind} {name} depends on a protected table")
        if kind == "table" and (not protect_core or name not in CORE_TABLES):
            for key in connection.execute(
                f"PRAGMA foreign_key_list({quote_identifier(name)})"
            ):
                if key[2].lower() in protected_tables:
                    raise UnsupportedSchemaError(f"Unexpected foreign key from {name} to {key[2]}")


def check_empty_replacements(connection: sqlite3.Connection, pending: tuple[str, ...]) -> None:
    """Do not discard unknown dependencies when a replacement table is empty."""
    possible = set(CORE_TABLES).intersection(pending)
    if not possible:
        return
    schema = schema_objects(connection)
    replacements = tuple(name for name in possible if name in schema)
    if replacements:
        _check_dependencies(connection, schema, replacements)


def _preflight_values(
    connection: sqlite3.Connection, schema: dict, *, id_catalog: bool, october_log: bool,
) -> None:
    """Check conditions the new constraints cannot represent, before backing up."""
    links = (
        ("user_selection", "exercise", "exercises", "exercise_name"),
        ("workout_log", "workout_plan_id", "user_selection", "id"),
        ("exercise_isolated_muscles", "exercise_name", "exercises", "exercise_name"),
    )
    for table, column, parent, key in links:
        if october_log and table == "workout_log":
            continue  # A deleted plan left a recoverable link in this layout.
        if table in schema and connection.execute(
            f"SELECT 1 FROM {table} AS child WHERE child.{column} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM {parent} WHERE {parent}.{key} = child.{column}) LIMIT 1"
        ).fetchone():
            raise UnsupportedSchemaError(f"Cannot convert {table}.{column} with a missing {parent} parent")
    if connection.execute(
        "SELECT 1 FROM exercises WHERE exercise_name IS NOT NULL "
        "GROUP BY exercise_name COLLATE NOCASE HAVING COUNT(*) > 1 LIMIT 1"
    ).fetchone():
        raise UnsupportedSchemaError("Exercise names collide under case-insensitive uniqueness")
    if id_catalog:
        if connection.execute(
            "SELECT 1 FROM workout_log WHERE routine IS NULL OR exercise IS NULL LIMIT 1"
        ).fetchone():
            raise UnsupportedSchemaError("The workout_log routine and exercise must be present")
        if connection.execute(
            "SELECT 1 FROM workout_log WHERE typeof(last_progression_date) IN ('integer', 'real') LIMIT 1"
        ).fetchone():
            raise UnsupportedSchemaError("Converting workout_log would change last_progression_date")
        if connection.execute(
            "SELECT 1 FROM user_selection WHERE rir IS NOT NULL AND rpe IS NOT NULL "
            "GROUP BY routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight "
            "HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone():
            raise UnsupportedSchemaError("Historical user_selection rows collide under the plan uniqueness constraint")


def _columns(db: DatabaseHandler, table: str) -> tuple[str, ...]:
    return tuple(row["name"] for row in db.fetch_all(f"PRAGMA table_info({quote_identifier(table)})"))


def _stored_rows(db: DatabaseHandler, table: str, columns: tuple[str, ...]) -> str:
    projection = ", ".join(map(quote_identifier, columns))
    return row_digest(db.connection, f"SELECT {projection} FROM {quote_identifier(table)}")


def _saved_positions(db: DatabaseHandler) -> dict[int, tuple[object, object]]:
    with raw_text(db.connection):
        return {
            row[0]: (row[1], row[2]) for row in db.connection.execute(
                "SELECT id, exercise_order, typeof(exercise_order) "
                "FROM user_selection WHERE exercise_order IS NOT NULL"
            )
        }


def _rebuild(db: DatabaseHandler, table: str) -> None:
    """Replace the historical definition, then check every copied column."""
    original = f"_legacy_953_{table}"
    columns = _columns(db, table)
    indexes = db.fetch_all(
        "SELECT sql FROM sqlite_schema WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL",
        (table,),
    )
    db.execute_query(f"ALTER TABLE {table} RENAME TO {original}")
    if table == "exercises":
        _initialize_exercises_table(db, create_with_ids="id" in columns)
    elif table == "muscle_volumes":
        add_volume_tracking_tables(db)
    elif table == "exercise_isolated_muscles":
        _initialize_isolated_muscles_table(db, create_with_ids=True)
    elif table == "user_selection":
        _initialize_user_selection_table(db, retain_plan=True)
        if "exercise_order" in columns:
            ensure_exercise_order_column(db)
    else:
        _initialize_workout_log_table(db, retain_plan=True)
    projection = ", ".join(map(quote_identifier, columns))
    db.execute_query(f"INSERT INTO {table} ({projection}) SELECT {projection} FROM {original}")
    if _stored_rows(db, table, columns) != _stored_rows(db, original, columns):
        raise UnsupportedSchemaError(f"Converting {table} would change its stored values")
    if "id" in columns:
        db.execute_query("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
        db.execute_query(
            "INSERT INTO sqlite_sequence (name, seq) SELECT ?, seq FROM sqlite_sequence WHERE name = ?",
            (table, original),
        )
    db.execute_query(f"DROP TABLE {original}")
    for index in indexes:
        statement = re.sub(r"^CREATE (UNIQUE )?INDEX ", r"CREATE \1INDEX IF NOT EXISTS ", index["sql"], flags=re.I)
        db.execute_query(statement)


def repair_october_volumes(db: DatabaseHandler) -> None:
    """Repair just the verified child on an otherwise ordinary startup, with FKs on."""
    _check_dependencies(db.connection, schema_objects(db.connection), ("muscle_volumes",), protect_core=False)
    if db.fetch_one("PRAGMA foreign_key_check(muscle_volumes)"):
        raise UnsupportedSchemaError("Cannot convert muscle_volumes with a missing volume plan")
    _rebuild(db, "muscle_volumes")


def _populate_missing_mappings(db: DatabaseHandler) -> None:
    """Early summaries joined the plan to the exercise's comma-separated muscle list."""
    with raw_text(db.connection):
        rows = db.fetch_all(
            # Match the historical LIKE join's treatment of BLOBs on this SQLite build.
            "SELECT rowid AS source_id, CAST(advanced_isolated_muscles AS TEXT) AS muscles "
            "FROM exercises WHERE exercise_name IS NOT NULL AND advanced_isolated_muscles LIKE '%'"
        )
    pairs = []
    for row in rows:
        try:
            # SQLite's historical substr split saw only the text before the first NUL.
            muscles = row["muscles"][1].partition(b"\x00")[0].decode("utf-8")
        except UnicodeDecodeError:
            # Preserve unreadable muscle lists without inventing mappings.
            continue
        for muscle in dict.fromkeys(split_csv(muscles.replace(";", ","))):
            pairs.append((muscle, row["source_id"]))
    if pairs:
        # Copy each join key inside SQLite to preserve its original storage class.
        db.executemany(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) "
            "SELECT exercise_name, ? FROM exercises WHERE rowid = ?", pairs,
        )


def convert_legacy_schema(
    db: DatabaseHandler,
    replacements: tuple[str, ...],
) -> int:
    """Convert the verified source and return the number of broken links cleared."""
    schema = schema_objects(db.connection)
    october_log = _table_matches(schema, "workout_log", _OCTOBER_LOG)
    original_tables = {
        name: _columns(db, name)
        for name, (kind, _, _) in schema.items()
        if kind == "table" and not name.startswith("sqlite_")
    }
    new_metadata = tuple(
        name for name in CATALOG_OWNED_COLUMNS if name not in original_tables["exercises"]
    )
    projections = {
        table: tuple(column for column in columns
                     if table != "user_selection" or column != "exercise_order")
        for table, columns in original_tables.items()
    }
    originals = {table: _stored_rows(db, table, columns) for table, columns in projections.items()}
    sequences = _stored_rows(db, "sqlite_sequence", ("name", "seq"))
    saved_positions = (
        _saved_positions(db) if "exercise_order" in original_tables["user_selection"] else {}
    )

    for table in (*CORE_TABLES, "muscle_volumes"):
        if table in replacements:
            _rebuild(db, table)
    run_all_initializers(db=db, preserve_catalog=True, preserve_plan=True)
    if "exercise_isolated_muscles" not in original_tables:
        _populate_missing_mappings(db)
    for table, columns in projections.items():
        if _stored_rows(db, table, columns) != originals[table]:
            raise UnsupportedSchemaError(f"Initializing {table} would change its stored values")
    if saved_positions:
        positions = _saved_positions(db)
        if any(positions.get(row_id) != value for row_id, value in saved_positions.items()):
            raise UnsupportedSchemaError("Conversion would change existing exercise positions")
    if _stored_rows(db, "sqlite_sequence", ("name", "seq")) != sequences:
        raise UnsupportedSchemaError("Conversion would change existing ID sequences")

    # First prove that every original value survived the copy. Only the early
    # non-cascading log could retain a reference after its plan was deleted.
    cleared = 0
    if october_log:
        cleared = db.execute_query(
            "UPDATE workout_log SET workout_plan_id = NULL WHERE workout_plan_id IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM user_selection WHERE id = workout_log.workout_plan_id)"
        )
    violation = db.fetch_one("PRAGMA foreign_key_check")
    if violation:
        raise UnsupportedSchemaError(
            f"Cannot convert {violation['table']} with a missing parent in {violation['parent']}"
        )
    db.execute_query(marker_sql(CATALOG_MARKER))
    db.execute_query(marker_sql(PLAN_MARKER))
    upgrade_protected_catalog(db, new_metadata=new_metadata, scan=True)
    if db.fetch_one("PRAGMA foreign_key_check"):
        raise UnsupportedSchemaError("The upgraded catalog has an invalid foreign key")
    return cleared
