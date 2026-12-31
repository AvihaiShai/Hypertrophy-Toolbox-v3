"""Bring an existing runtime catalog up to the shipped one, additively.

The seed only initializes a *new* install. Without this, a user who installed
once would never receive a corrected movement pattern or a newly mapped
exercise image, and fresh installs would silently diverge from upgraded ones.

Startup requires a verified conversion or a recognized predecessor before
applying changes. Without those, it can only recover missing bookkeeping on
an intact catalog. Explicit imports and authorized upgrades are additive:

- Exercises in the shipped catalog but not in the runtime database are inserted.
- Exercises already present have only their **catalog-owned** columns refreshed.
- Nothing is deleted or renamed. Changes and their catalog_version record
  commit together.

Deletion is not a symmetric risk to insertion. A wrong extra exercise is
cosmetic and ignorable; removing one silently invalidates every plan and log row
that references it, because `exercises.exercise_name` is the key those rows
carry. Renaming is deletion plus insertion against that same key, so it is not
automatic either. An exercise that disappears from a future catalog is left
alone.

**The column split is derived, not invented.** `ExerciseManager.save_exercise`
lets a user edit an exercise's muscle groups, equipment, mechanic, difficulty,
and the rest of its descriptive columns — including catalog exercises. Those
columns are therefore user-owned once a row exists, and refreshing them would
silently discard the user's edit. Only the columns no application path lets a
user write are refreshed. For the same reason `exercise_isolated_muscles` is
populated only for exercises this upgrade inserts: for existing rows it is
derived from the user-editable `advanced_isolated_muscles` column, so
reconciling it would overwrite user intent. The #1072 spellings therefore
apply only to newly seeded or newly inserted rows.
"""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing, nullcontext
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import utils.config
from utils.catalog_seed import resolve_catalog_seed_path
from utils.database import DatabaseHandler, migration_transaction
from utils.db_isolation import require_source
from utils.logger import get_logger

logger = get_logger()

# In publication order, using _catalog_content_hash (not a database file digest).
# Append each new shipped content identity before releasing its catalog.
SHIPPED_CATALOG_HASHES = (
    "2a10d572a42ea92e958fca1b8b0431256ac413950ec682cfc6eb4bb86f08ac50",  # a3121bfd
    "101f498f9f3ca06c503d67d6845c96a263e370390b31e43492435d5e96053be3",  # 71eaaeaf
    "1e1774c45c4a1d630797798297f028ec9068d4da850db53757fe93193dac7977",  # catalog repairs, issue 1083
    "0d04b4eb06b3cead9c54f868d915be1b13b7f1a7fda732d5031ba2a27028a57d",  # label spelling, issue 1072
    "46bf5b716ba0c777cdc5dca4075075a6c6d0009804e857078ceaf3e9d1ac394c",  # movement patterns, issue 1081
)

CATALOG_VERSION = 1
CATALOG_VERSION_TABLE = "catalog_version"

EXERCISES_TABLE = "exercises"
ISOLATED_MUSCLES_TABLE = "exercise_isolated_muscles"

# Columns no application path lets a user write, so refreshing them cannot
# discard an edit. Keep this in step with ExerciseManager.save_exercise: a
# column that becomes user-editable must move out of here.
CATALOG_OWNED_COLUMNS = (
    "movement_pattern",
    "movement_subpattern",
    "youtube_video_id",
    "media_path",
)

CATALOG_USER_COLUMNS = (
    "primary_muscle_group", "secondary_muscle_group", "tertiary_muscle_group",
    "advanced_isolated_muscles", "utility", "grips", "stabilizers", "synergists",
    "force", "equipment", "mechanic", "difficulty",
)


@dataclass(frozen=True)
class CatalogUpgradeResult:
    """What the upgrade did, for logging and for tests."""

    applied: bool
    inserted: int = 0
    refreshed: int = 0
    reason: str | None = None


def add_catalog_version_table(db: DatabaseHandler | None = None) -> None:
    """Create the applied-catalog-version record.

    Catalog metadata, not user data: it is deliberately absent from
    ``OWNED_TABLES_DROP_ORDER`` so erasing user data does not force a needless
    full catalog re-scan on the next start.
    """
    with (DatabaseHandler() if db is None else nullcontext(db)) as db:
        db.execute_query(
            f"""CREATE TABLE IF NOT EXISTS {CATALOG_VERSION_TABLE} (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                version INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )"""
        )


def _catalog_content_hash(connection: sqlite3.Connection) -> str:
    """Hash the catalog rows. SHIPPED_CATALOG_HASHES records publication order separately."""
    digest = hashlib.sha256()
    for statement in (
        f"SELECT * FROM {EXERCISES_TABLE} ORDER BY exercise_name",
        f"SELECT * FROM {ISOLATED_MUSCLES_TABLE} ORDER BY exercise_name, muscle",
    ):
        for row in connection.execute(statement):
            digest.update(repr(tuple(row)).encode("utf-8"))
            digest.update(b"\x1e")
        digest.update(b"\x1d")
    return digest.hexdigest()


def _read_seed_catalog(seed: Path, *, private_copy: bool = False) -> tuple[dict, dict, str]:
    """Return the shipped exercises, their isolated muscles, and the hash."""
    require_source(seed)
    options = "?mode=ro&immutable=1" if private_copy else "?mode=ro"
    with closing(
        sqlite3.connect(seed.resolve().as_uri() + options, uri=True)
    ) as connection:
        connection.execute("BEGIN")
        expected = {"exercise_name", *CATALOG_USER_COLUMNS, *CATALOG_OWNED_COLUMNS}
        columns = {item[0] for item in connection.execute("SELECT * FROM exercises LIMIT 0").description}
        if columns != expected:
            difference = ", ".join(sorted(expected ^ columns))
            raise sqlite3.DatabaseError(f"unexpected seed exercise columns: {difference}")
        if connection.execute(
            "SELECT 1 FROM exercises GROUP BY exercise_name COLLATE NOCASE HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone():
            raise sqlite3.DatabaseError("duplicate name in seed catalog")
        if connection.execute(
            "SELECT 1 FROM exercise_isolated_muscles GROUP BY exercise_name, muscle HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone():
            raise sqlite3.DatabaseError("duplicate association in seed catalog")
        content_hash = _catalog_content_hash(connection)
        connection.row_factory = sqlite3.Row
        exercises = {}
        for row in connection.execute(f"SELECT * FROM {EXERCISES_TABLE}"):
            name = row["exercise_name"]
            if not isinstance(name, str) or not name.strip():
                raise sqlite3.DatabaseError("missing seed exercise name")
            exercises[name] = dict(row)
        if not exercises:
            raise sqlite3.DatabaseError("empty seed catalog")
        muscles: dict[str, list[str]] = {}
        for row in connection.execute(
            f"SELECT exercise_name, muscle FROM {ISOLATED_MUSCLES_TABLE}"
        ):
            if row["exercise_name"] not in exercises or not isinstance(row["muscle"], str):
                raise sqlite3.DatabaseError("invalid seed muscle association")
            muscles.setdefault(row["exercise_name"], []).append(row["muscle"])
    return exercises, muscles, content_hash


def _catalog_history(db: DatabaseHandler, target: str) -> tuple[str | None, str | None]:
    """Return the usable receipt and any reason to defer apparent changes."""
    row = db.fetch_one(
        f"SELECT version, content_hash, applied_at FROM {CATALOG_VERSION_TABLE} WHERE id = 1"
    )
    if not row:
        return None, "missing catalog_version"
    recorded = row["content_hash"]
    try:
        datetime.fromisoformat(row["applied_at"])
    except (TypeError, ValueError):
        return None, "invalid catalog_version"
    if (row["version"] != CATALOG_VERSION or not isinstance(recorded, str)
            or len(recorded) != 64 or any(c not in "0123456789abcdef" for c in recorded)):
        return None, "invalid catalog_version"
    if recorded == target:
        return recorded, None
    if recorded not in SHIPPED_CATALOG_HASHES:
        return recorded, "unrecognized catalog_version"
    if target not in SHIPPED_CATALOG_HASHES[SHIPPED_CATALOG_HASHES.index(recorded) + 1:]:
        return recorded, "packaged seed is not a recognized successor"
    return recorded, None


def published_copy_hash(path: Path) -> str:
    """Validate the closed private copy before the runtime file becomes editable."""
    return _read_seed_catalog(path, private_copy=True)[2]


def record_seed_publication(content_hash: str) -> None:
    """A concurrent initializer may already have recorded a newer release."""
    with DatabaseHandler() as db:
        db.execute_query(
            f"""INSERT INTO {CATALOG_VERSION_TABLE} (id, version, content_hash, applied_at)
                VALUES (1, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            (CATALOG_VERSION, content_hash, datetime.now().isoformat(" ")),
        )


def _record_applied(db: DatabaseHandler, content_hash: str) -> None:
    db.execute_query(
        f"""INSERT INTO {CATALOG_VERSION_TABLE}
                (id, version, content_hash, applied_at)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                version = excluded.version,
                content_hash = excluded.content_hash,
                applied_at = excluded.applied_at""",
        (CATALOG_VERSION, content_hash, datetime.now().isoformat(" ")), commit=False,
    )


def _insert_exercise(
    db: DatabaseHandler, row: dict, muscles: list[str],
) -> None:
    columns = list(row)
    db.execute_query(
        f"INSERT INTO {EXERCISES_TABLE} ({', '.join(columns)}) "
        f"VALUES ({', '.join(':' + column for column in columns)})",
        row, commit=False,
    )
    for muscle in muscles:
        db.execute_query(
            f"INSERT INTO {ISOLATED_MUSCLES_TABLE} "
            "(exercise_name, muscle) VALUES (?, ?)",
            (row["exercise_name"], muscle), commit=False,
        )


def upgrade_catalog_from_seed(
    *,
    seed_path: Path | str | None = None,
    force: bool = False,
    automatic: bool = False,
) -> CatalogUpgradeResult:
    """Apply the shipped catalog to the runtime database, additively.

    Startup sets automatic to require verified history. Explicit catalog
    imports (including fixture preparation) authorize the requested seed.
    SQLite errors defer the refresh without advancing the applied version.
    """
    seed = Path(
        seed_path if seed_path is not None else resolve_catalog_seed_path()
    )
    if not seed.is_file():
        logger.warning("Catalog refresh deferred: missing seed at %s", seed)
        return CatalogUpgradeResult(False, reason="no-seed")

    try:
        shipped, shipped_muscles, content_hash = _read_seed_catalog(seed)
    except sqlite3.Error as exc:
        logger.warning("Catalog refresh deferred: unreadable seed at %s: %s", seed, exc)
        return CatalogUpgradeResult(False, reason="unreadable-seed")

    try:
        with migration_transaction(utils.config.DB_FILE) as db:
            return _apply_catalog(
                db, shipped, shipped_muscles, content_hash, force=force, automatic=automatic,
            )
    except sqlite3.Error as exc:
        logger.warning("Catalog refresh deferred: upgrade failed: %s", exc)
        return CatalogUpgradeResult(False, reason="failed")


def upgrade_protected_catalog(
    db: DatabaseHandler, *, new_metadata: tuple[str, ...] = (), scan: bool = False,
) -> CatalogUpgradeResult:
    """Keep the scope of a deferred backfill across processes without changing the receipt."""
    definitions = {
        column: f"CREATE INDEX ix_966_pending_{column} ON exercises(exercise_name) WHERE {column} IS NULL"
        for column in CATALOG_OWNED_COLUMNS
    }
    indexes = db.fetch_all(
        "SELECT sql FROM sqlite_schema WHERE type = 'index' AND tbl_name = 'exercises' AND name GLOB 'ix_966_pending_*'"
    )
    stored = {row["sql"] for row in indexes}
    pending = tuple(column for column, sql in definitions.items() if sql in stored)
    columns = (*pending, *new_metadata)

    db.execute_query("SAVEPOINT catalog_refresh")
    try:
        result = _refresh_protected(db, columns, scan=scan)
        if result.applied:
            for column in pending:
                db.execute_query(f"DROP INDEX ix_966_pending_{column}")
    except sqlite3.Error as exc:
        if scan:
            raise  # Required conversion must roll back as a unit.
        db.execute_query("ROLLBACK TO catalog_refresh")
        logger.warning("Catalog refresh deferred: protected upgrade failed: %s", exc)
        result = CatalogUpgradeResult(False, reason="failed")
    db.execute_query("RELEASE catalog_refresh")

    if not result.applied:
        if columns and result.reason == "already-current":
            logger.warning("Catalog refresh deferred: metadata backfill requires a newer seed")
        for column in new_metadata:
            db.execute_query(definitions[column])
    return result


def _refresh_protected(
    db: DatabaseHandler, columns: tuple[str, ...], *, scan: bool,
) -> CatalogUpgradeResult:
    seed = Path(resolve_catalog_seed_path())
    if not seed.is_file():
        logger.warning("Catalog refresh deferred: missing seed at %s", seed)
        return CatalogUpgradeResult(False, reason="no-seed")
    try:
        shipped, muscles, content_hash = _read_seed_catalog(seed)
    except sqlite3.Error as exc:
        if scan:
            raise  # Required conversion must roll back as a unit.
        logger.warning("Catalog refresh deferred: unreadable seed at %s: %s", seed, exc)
        return CatalogUpgradeResult(False, reason="unreadable-seed")
    return _apply_catalog(
        db, shipped, muscles, content_hash, force=scan,
        refresh_columns=columns, protect_existing=True, automatic=True,
    )


def _apply_catalog(
    db: DatabaseHandler,
    shipped: dict,
    shipped_muscles: dict,
    content_hash: str,
    *,
    force: bool,
    automatic: bool,
    refresh_columns: tuple[str, ...] = CATALOG_OWNED_COLUMNS,
    protect_existing: bool = False,
) -> CatalogUpgradeResult:
    recorded, reason = _catalog_history(db, content_hash)
    # A schema repair does not authorize rolling back a known release.
    if automatic and reason and recorded in SHIPPED_CATALOG_HASHES:
        logger.warning("Catalog refresh deferred: %s", reason)
        return CatalogUpgradeResult(False, reason=reason)
    if recorded == content_hash and (not force or (automatic and not protect_existing)):
        return CatalogUpgradeResult(False, reason="already-current")

    selected = ", ".join(("exercise_name", *refresh_columns))
    additions = []
    corrections = []
    for name, row in shipped.items():
        # Use the same collation as the natural uniqueness constraint. Preserve
        # the stored name and all existing associations, including custom ones.
        current = db.fetch_one(
            f"SELECT {selected} FROM {EXERCISES_TABLE} WHERE exercise_name = ? COLLATE NOCASE",
            (name,),
        )
        if current is None:
            additions.append(row)
            continue
        changes = {
            column: row[column]
            for column in refresh_columns
            if row[column] is not None and current[column] != row[column]
            and (not protect_existing or current[column] is None)
        }
        if changes:
            corrections.append((current["exercise_name"], changes))

    if automatic and not force and reason and (additions or corrections):
        logger.warning("Catalog refresh deferred: %s", reason)
        return CatalogUpgradeResult(False, reason=reason)

    for row in additions:
        _insert_exercise(db, row, shipped_muscles.get(row["exercise_name"], []))
    for name, changes in corrections:
        assignments = ", ".join(f"{column} = :{column}" for column in changes)
        db.execute_query(
            f"UPDATE {EXERCISES_TABLE} SET {assignments} WHERE exercise_name = :exercise_name",
            {**changes, "exercise_name": name}, commit=False,
        )

    inserted, refreshed = len(additions), len(corrections)
    if not protect_existing or recorded != content_hash or inserted or refreshed:
        _record_applied(db, content_hash)
    if inserted or refreshed:
        logger.info(
            "Catalog upgrade: %s exercise(s) added, %s refreshed (version %s)",
            inserted, refreshed, CATALOG_VERSION,
        )
    return CatalogUpgradeResult(True, inserted=inserted, refreshed=refreshed)
