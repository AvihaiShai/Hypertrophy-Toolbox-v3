"""Tests for utils/auto_backup.py: startup snapshots, rotation and the quarantine notice.

`describe_snapshot()` turns the `Path | None` returned by
`create_startup_backup()` into the JSON-safe shape the `/erase-data` route
hands to the frontend's `showAutoBackupBanner()` (Track B WPB.8). It is
intentionally decoupled from the SQLite copy itself so the erase route's
response contract can be exercised without touching a real database file.
"""
from __future__ import annotations

import logging
import os
import shutil
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3

import pytest

import utils.auto_backup as auto_backup
import utils.config
from utils.auto_backup import describe_snapshot
from utils.database import DatabaseHandler
from utils.schema_registry import OWNED_TABLES_DROP_ORDER


def test_describe_snapshot_returns_none_when_no_snapshot_taken():
    assert describe_snapshot(None) is None


def test_describe_snapshot_returns_filename_only():
    snapshot_path = Path("data") / "auto_backup" / "database_20260704_153012.db"

    result = describe_snapshot(snapshot_path)

    assert result == {"filename": "database_20260704_153012.db"}


def test_describe_snapshot_strips_directory_regardless_of_path_shape():
    # Accepts a bare string path too, not just a Path instance.
    result = describe_snapshot("/some/absolute/dir/database_20260101_000000.db")

    assert result == {"filename": "database_20260101_000000.db"}


def _seed_exercises(db_path: Path, count: int) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE exercises (exercise_name TEXT PRIMARY KEY)")
        conn.executemany(
            "INSERT INTO exercises (exercise_name) VALUES (?)",
            [(f"Exercise {index}",) for index in range(count)],
        )


def test_create_startup_backup_skips_in_test_mode(tmp_path, monkeypatch):
    live_db = tmp_path / "database.db"
    _seed_exercises(live_db, auto_backup.MIN_EXERCISES_TO_BACKUP)
    monkeypatch.setattr(utils.config, "DB_FILE", str(live_db))
    monkeypatch.setenv("TESTING", "1")

    assert auto_backup.create_startup_backup() is None
    assert not (tmp_path / auto_backup.AUTO_BACKUP_DIRNAME).exists()


def test_create_startup_backup_skips_missing_sparse_and_invalid_databases(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("TESTING", raising=False)

    missing = tmp_path / "missing.db"
    monkeypatch.setattr(utils.config, "DB_FILE", str(missing))
    assert auto_backup.create_startup_backup() is None

    sparse = tmp_path / "sparse.db"
    _seed_exercises(sparse, auto_backup.MIN_EXERCISES_TO_BACKUP - 1)
    monkeypatch.setattr(utils.config, "DB_FILE", str(sparse))
    assert auto_backup.create_startup_backup() is None

    invalid = tmp_path / "invalid.db"
    with sqlite3.connect(invalid) as conn:
        conn.execute("CREATE TABLE something_else (id INTEGER)")
    monkeypatch.setattr(utils.config, "DB_FILE", str(invalid))
    assert auto_backup.create_startup_backup() is None
    assert not (tmp_path / auto_backup.AUTO_BACKUP_DIRNAME).exists()


def test_create_startup_backup_copies_database_and_rotates_old_snapshots(
    tmp_path, monkeypatch
):
    live_db = tmp_path / "database.db"
    _seed_exercises(live_db, auto_backup.MIN_EXERCISES_TO_BACKUP)
    backup_dir = tmp_path / auto_backup.AUTO_BACKUP_DIRNAME
    backup_dir.mkdir()
    old_paths = []
    for index in range(auto_backup.AUTO_BACKUP_KEEP):
        path = backup_dir / f"database_20000101_00000{index}.db"
        path.write_bytes(b"old")
        os.utime(path, (index + 1, index + 1))
        old_paths.append(path)

    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(utils.config, "DB_FILE", str(live_db))

    snapshot = auto_backup.create_startup_backup()

    assert snapshot is not None
    assert snapshot.parent == backup_dir
    assert snapshot.name.startswith("database_")
    assert snapshot.suffix == ".db"
    with sqlite3.connect(snapshot) as conn:
        count = conn.execute("SELECT COUNT(*) FROM exercises").fetchone()[0]
    assert count == auto_backup.MIN_EXERCISES_TO_BACKUP
    snapshots = list(backup_dir.glob("database_*.db"))
    assert len(snapshots) == auto_backup.AUTO_BACKUP_KEEP
    assert not old_paths[0].exists()


def test_create_startup_backup_returns_none_when_sqlite_open_fails(
    tmp_path, monkeypatch
):
    live_db = tmp_path / "database.db"
    live_db.touch()
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(utils.config, "DB_FILE", str(live_db))

    def fail_connect(_path):
        raise sqlite3.OperationalError("forced open failure")

    monkeypatch.setattr(auto_backup.sqlite3, "connect", fail_connect)

    assert auto_backup.create_startup_backup() is None


# The on-disk names are the user-visible contract, so they are spelled out here
# rather than rebuilt from the production constants.
STAMP = "%Y%m%d_%H%M%S"
QUARANTINE = "database.db.corrupted_{}"

# One minimal row per owned table, using only the columns its schema requires.
# A table added to OWNED_TABLES_DROP_ORDER without a row here fails with KeyError.
ONE_ROW = {
    "program_backup_items": (
        "INSERT INTO program_backup_items (backup_id, routine, exercise, sets, "
        "min_rep_range, max_rep_range, weight) VALUES (1, 'R', 'X', 3, 6, 8, 50)"
    ),
    "program_backups": "INSERT INTO program_backups (name) VALUES ('Mine')",
    "ignored_calibration_transfers": (
        "INSERT INTO ignored_calibration_transfers "
        "(source_exercise_name, target_exercise_name) VALUES ('A', 'B')"
    ),
    "exercise_transfer_ratios": (
        "INSERT INTO exercise_transfer_ratios (source_exercise_name, target_exercise_name, "
        "ratio, load_basis, relationship_type) VALUES ('A', 'B', 1.0, 'total_to_total', 'manual')"
    ),
    "learned_strength_calibrations": (
        "INSERT INTO learned_strength_calibrations (exercise_name) VALUES ('A')"
    ),
    "user_calibration_settings": "INSERT INTO user_calibration_settings (id) VALUES (1)",
    "fatigue_context_settings": "INSERT INTO fatigue_context_settings (id) VALUES (1)",
    "user_profile_preferences": (
        "INSERT INTO user_profile_preferences (tier, rep_range) VALUES ('complex', 'heavy')"
    ),
    "user_profile_lifts": "INSERT INTO user_profile_lifts (lift_key) VALUES ('bench')",
    "user_profile": "INSERT INTO user_profile (id, age) VALUES (1, 30)",
    "body_composition_snapshots": (
        "INSERT INTO body_composition_snapshots (captured_at, bodyweight_kg, height_cm, "
        "age_years, gender, bfp_bmi) VALUES ('2020-01-01', 80, 180, 30, 'M', 20)"
    ),
    "user_selection": (
        "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, "
        "weight) SELECT 'R', exercise_name, 3, 6, 8, 50 FROM exercises LIMIT 1"
    ),
    "progression_goals": (
        "INSERT INTO progression_goals (exercise, goal_type, goal_date, created_at) "
        "VALUES ('X', 'weight', '2020-01-01', '2020-01-01')"
    ),
    "muscle_volumes": (
        "INSERT INTO muscle_volumes (plan_id, muscle_group, weekly_sets, sets_per_session, "
        "status) VALUES (1, 'Chest', 10, 5, 'ok')"
    ),
    "volume_plans": "INSERT INTO volume_plans (training_days, created_at) VALUES (3, '2020-01-01')",
    "workout_log": "INSERT INTO workout_log (routine, exercise) VALUES ('R', 'X')",
}


def _epoch(stamp: str) -> float:
    return datetime.strptime(stamp, STAMP).timestamp()


def _make_snapshots(
    backup_dir: Path, stamps: list[str], mtimes: list[float] | None = None
) -> list[str]:
    """Write fake snapshots; each mtime defaults to the time in its own stamp."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    names = []
    for index, stamp in enumerate(stamps):
        path = backup_dir / f"database_{stamp}.db"
        path.write_bytes(b"older snapshot")
        mtime = _epoch(stamp) if mtimes is None else mtimes[index]
        os.utime(path, (mtime, mtime))
        names.append(path.name)
    return names


def _listing(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


def _quarantine(live_db: Path, stamp: str, mtime: float | None = None) -> Path:
    path = live_db.with_name(f"{live_db.name}.corrupted_{stamp}")
    path.write_bytes(b"damaged database")
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def _insert_one_row(db_path: Path, table: str) -> None:
    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute(ONE_ROW[table])
        connection.commit()


def _auto_backup_records(caplog) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.module == "auto_backup"]


@pytest.fixture
def catalog_live_db(catalog_db_path, tmp_path, monkeypatch) -> Path:
    """The shipped catalog as the live database, outside TESTING.

    That is exactly what a quarantine leaves behind: every owned table present
    and empty, and the catalog refilled well past MIN_EXERCISES_TO_BACKUP, so
    the old exercise-count guard alone would take the snapshot.
    """
    live_db = tmp_path / "database.db"
    shutil.copyfile(catalog_db_path, live_db)
    with closing(sqlite3.connect(live_db)) as connection:
        exercises = connection.execute("SELECT COUNT(*) FROM exercises").fetchone()[0]
        owned_rows = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in OWNED_TABLES_DROP_ORDER
        }
    assert exercises >= auto_backup.MIN_EXERCISES_TO_BACKUP
    assert set(owned_rows.values()) == {0}, owned_rows
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(utils.config, "DB_FILE", str(live_db))
    return live_db


def test_full_snapshot_recovers_historical_effort(catalog_live_db, tmp_path):
    pairs = [(1, 7), (None, 8.5), (0, None), (None, None), (10, 0)]
    plan_query = "SELECT * FROM user_selection ORDER BY id"
    log_query = "SELECT * FROM workout_log ORDER BY id"
    with DatabaseHandler(str(catalog_live_db)) as db:
        exercises = db.fetch_all("SELECT exercise_name FROM exercises ORDER BY exercise_name LIMIT ?", (len(pairs),))
        for index, (rir, rpe) in enumerate(pairs):
            exercise = exercises[index]["exercise_name"]
            db.execute_query(
                """INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, weight, rir, rpe)
                   VALUES ('Legacy', ?, 3, 6, 8, 50, ?, ?)""",
                (exercise, rir, rpe),
            )
            # Deliberately differ from Plan so a re-import cannot masquerade as recovery.
            target = pairs[index - 1]
            score = pairs[index - 2]
            db.execute_query(
                """INSERT INTO workout_log (workout_plan_id, routine, exercise, planned_rir, planned_rpe,
                                            scored_rir, scored_rpe)
                   SELECT id, routine, exercise, ?, ?, ?, ? FROM user_selection WHERE exercise = ?""",
                (*target, *score, exercise),
            )
        plan = db.fetch_all(plan_query)
        logs = db.fetch_all(log_query)
    assert len(plan) == len(logs) == len(pairs)
    snapshot = auto_backup.create_startup_backup(require_user_data=True)
    assert snapshot is not None

    recovered = tmp_path / "recovered" / "data" / "database.db"
    recovered.parent.mkdir(parents=True)
    shutil.copyfile(snapshot, recovered)
    with DatabaseHandler(str(recovered)) as db:
        assert db.fetch_all(plan_query) == plan
        assert db.fetch_all(log_query) == logs


def test_has_user_data_treats_missing_owned_tables_as_empty(tmp_path):
    live_db = tmp_path / "database.db"
    _seed_exercises(live_db, auto_backup.MIN_EXERCISES_TO_BACKUP)

    with closing(sqlite3.connect(live_db)) as connection:
        assert auto_backup.has_user_data(connection) is False


def test_require_user_data_skips_before_any_write_or_rotation(catalog_live_db, caplog):
    """A database with no user rows is never snapshotted, so it rotates nothing out.

    The catalog's own tables hold rows, and none of them is user data. With
    more than AUTO_BACKUP_KEEP files on disk any `_rotate` call would delete
    one, so a rotation reached by the skip path is visible even without a write.
    """
    backup_dir = catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    _make_snapshots(
        backup_dir,
        [f"202001{day:02d}_000000" for day in range(1, auto_backup.AUTO_BACKUP_KEEP + 3)],
    )
    before = _listing(backup_dir)
    caplog.set_level(logging.DEBUG, logger="hypertrophy_toolbox")

    assert auto_backup.create_startup_backup(require_user_data=True) is None

    assert _listing(backup_dir) == before
    records = _auto_backup_records(caplog)
    assert any(record.levelno == logging.INFO for record in records)
    assert not any(record.levelno >= logging.WARNING for record in records)


@pytest.mark.parametrize("table", OWNED_TABLES_DROP_ORDER)
def test_require_user_data_snapshots_when_any_owned_table_has_a_row(
    catalog_live_db, table
):
    _insert_one_row(catalog_live_db, table)

    snapshot = auto_backup.create_startup_backup(require_user_data=True)

    assert snapshot is not None
    assert snapshot.parent == catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    with closing(sqlite3.connect(snapshot)) as connection:
        assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1


@pytest.mark.parametrize(
    "kwargs", [{}, {"require_user_data": False}], ids=["default", "explicit-false"]
)
def test_without_the_flag_a_database_without_user_data_is_still_snapshotted(
    catalog_live_db, kwargs
):
    """`erase_data()` calls without the flag; its pre-erase snapshot is unchanged."""
    backup_dir = catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    old = _make_snapshots(
        backup_dir,
        [f"202001{day:02d}_000000" for day in range(1, auto_backup.AUTO_BACKUP_KEEP + 1)],
    )

    snapshot = auto_backup.create_startup_backup(**kwargs)

    assert snapshot is not None and snapshot.exists()
    assert _listing(backup_dir) == sorted([snapshot.name, *old[1:]])


def test_require_user_data_check_error_skips_without_snapshot_or_rotation(
    catalog_live_db, monkeypatch, caplog
):
    """A failed user-data check takes no snapshot and rotates nothing."""
    _insert_one_row(catalog_live_db, "user_selection")
    backup_dir = catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    _make_snapshots(
        backup_dir,
        [f"202001{day:02d}_000000" for day in range(1, auto_backup.AUTO_BACKUP_KEEP + 3)],
    )
    before = _listing(backup_dir)
    checked = []

    def failing_check(connection):
        checked.append(connection)
        raise sqlite3.OperationalError("forced user-data check failure")

    monkeypatch.setattr(auto_backup, "has_user_data", failing_check)
    caplog.set_level(logging.DEBUG, logger="hypertrophy_toolbox")

    assert auto_backup.create_startup_backup(require_user_data=True) is None

    assert len(checked) == 1
    assert _listing(backup_dir) == before
    assert any(
        record.levelno == logging.WARNING for record in _auto_backup_records(caplog)
    )


@pytest.mark.parametrize(
    "kwargs", [{}, {"pinned_until": None}], ids=["omitted", "none"]
)
def test_rotate_without_a_pin_keeps_the_newest_by_mtime(tmp_path, kwargs):
    """Today's rule: mtime decides, filename stamps are ignored.

    The stamps run opposite to the mtimes, so a stamp-ordered rotation
    would delete the other end of the list.
    """
    backup_dir = tmp_path / auto_backup.AUTO_BACKUP_DIRNAME
    stamps = [f"202001{day:02d}_000000" for day in range(1, 10)]
    base = _epoch("20200601_000000")
    names = _make_snapshots(
        backup_dir, stamps, [base + (len(stamps) - index) * 60 for index in range(len(stamps))]
    )
    (backup_dir / "notes.txt").write_text("not a snapshot", encoding="utf-8")

    auto_backup._rotate(backup_dir, 7, **kwargs)

    assert _listing(backup_dir) == sorted([*names[:7], "notes.txt"])


def test_rotate_with_a_pin_keeps_the_newest_pinned_stamps_then_the_newest_others(tmp_path):
    """The pinning rule, with keep=2 so every branch shows.

    `pre` (stamp <= pin, same second included) newest stamp first, first
    `keep` kept; everything else newest mtime first, first `keep` kept.
    """
    backup_dir = tmp_path / auto_backup.AUTO_BACKUP_DIRNAME
    base = _epoch("20200601_000000")
    stamps_and_mtimes = {
        "20200101_000000": base + 1000,  # P1: pre, newest mtime of all
        "20200102_000000": base + 500,   # P2: pre
        "20200103_000000": base + 400,   # P3: pre
        "20200105_000000": base + 100,   # P4: pre, same second as the pin
        "20200106_000000": base + 600,   # A1
        "20200107_000000": base + 700,   # A2
        "20200108_000000": base + 800,   # A3
        "20200109_000000": base + 900,   # A4
    }
    _make_snapshots(backup_dir, list(stamps_and_mtimes), list(stamps_and_mtimes.values()))

    auto_backup._rotate(backup_dir, 2, pinned_until=datetime(2020, 1, 5, 0, 0, 0))

    assert _listing(backup_dir) == sorted(
        f"database_{stamp}.db"
        for stamp in ("20200105_000000", "20200103_000000", "20200101_000000", "20200109_000000")
    )


def test_rotate_with_a_pin_tolerates_a_snapshot_name_without_a_stamp(tmp_path):
    """A hand-copied `database_*.db` must not make startup raise."""
    backup_dir = tmp_path / auto_backup.AUTO_BACKUP_DIRNAME
    pinned, later = _make_snapshots(backup_dir, ["20200101_000000", "20200301_000000"])
    unstamped = backup_dir / "database_manual-copy.db"
    unstamped.write_bytes(b"copied by hand")
    stamp_time = _epoch("20191201_000000")
    os.utime(unstamped, (stamp_time, stamp_time))

    auto_backup._rotate(backup_dir, 1, pinned_until=datetime(2020, 2, 1))

    assert {pinned, later} <= set(_listing(backup_dir))


QUARANTINE_STAMP = "20200301_120000"
PRE_QUARANTINE = [f"202002{day:02d}_000000" for day in range(1, 7)] + [QUARANTINE_STAMP]
POST_QUARANTINE = [f"202003{day:02d}_000000" for day in range(2, 9)]


@pytest.mark.parametrize(
    "kwargs", [{}, {"require_user_data": True}], ids=["erase-call", "startup-call"]
)
def test_snapshots_stamped_at_or_before_a_quarantine_survive_rotation(
    catalog_live_db, kwargs
):
    """Seven pre-quarantine snapshots stay; the later ones rotate as before.

    The same-second snapshot counts as pre-quarantine. The quarantined file's
    own mtime predates every snapshot (a rename keeps it), so only its
    filename stamp gives the right anchor.
    """
    _insert_one_row(catalog_live_db, "user_selection")
    backup_dir = catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    pre = _make_snapshots(backup_dir, PRE_QUARANTINE)
    post = _make_snapshots(backup_dir, POST_QUARANTINE)
    _quarantine(catalog_live_db, QUARANTINE_STAMP, mtime=_epoch("20200101_000000"))

    snapshot = auto_backup.create_startup_backup(**kwargs)

    assert snapshot is not None and snapshot.exists()
    assert _listing(backup_dir) == sorted([*pre, *post[1:], snapshot.name])


def test_pin_anchors_to_the_oldest_quarantine_file(catalog_live_db):
    _insert_one_row(catalog_live_db, "user_selection")
    backup_dir = catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    before_first = _make_snapshots(backup_dir, [f"202002{day:02d}_000000" for day in range(1, 8)])
    between = _make_snapshots(backup_dir, ["20200302_000000", "20200303_000000", "20200304_000000"])
    after_second = _make_snapshots(
        backup_dir, [f"202003{day:02d}_000000" for day in range(6, 10)]
    )
    _quarantine(catalog_live_db, "20200305_000000")
    _quarantine(catalog_live_db, "20200301_120000")

    snapshot = auto_backup.create_startup_backup(require_user_data=True)

    assert snapshot is not None
    assert _listing(backup_dir) == sorted(
        [*before_first, *between[1:], *after_second, snapshot.name]
    )


def test_moving_the_quarantine_file_away_releases_the_pin(catalog_live_db):
    _insert_one_row(catalog_live_db, "user_selection")
    backup_dir = catalog_live_db.parent / auto_backup.AUTO_BACKUP_DIRNAME
    pre = _make_snapshots(backup_dir, PRE_QUARANTINE)
    post = _make_snapshots(backup_dir, POST_QUARANTINE)
    quarantined = _quarantine(catalog_live_db, QUARANTINE_STAMP)

    first = auto_backup.create_startup_backup(require_user_data=True)
    assert first is not None
    assert _listing(backup_dir) == sorted([*pre, *post[1:], first.name])

    quarantined.unlink()
    second = auto_backup.create_startup_backup(require_user_data=True)

    # Two calls may share a second (and a filename), so only the invariants
    # that hold either way are asserted: today's newest-seven rule, which
    # the long-gone pre-quarantine snapshots lose.
    assert second is not None and second.exists()
    remaining = _listing(backup_dir)
    assert len(remaining) == auto_backup.AUTO_BACKUP_KEEP
    assert not set(pre) & set(remaining)


def test_quarantine_stamps_parses_only_this_databases_files_in_ascending_order(tmp_path):
    live_db = tmp_path / "database.db"
    live_db.write_bytes(b"")
    for name in (
        QUARANTINE.format("20200305_000000"),
        QUARANTINE.format("20200301_120509"),
        "other.db.corrupted_20200101_000000",
        "database.db.corrupted_garbage",
        "database.db.corrupted_20201399_000000",
        "database.db.corrupted_",
        "database.db.corrupted_20200301_120509.bak",
        "database.db-wal",
    ):
        (tmp_path / name).write_bytes(b"x")

    result = auto_backup.quarantine_stamps(live_db)

    assert [(stamp, path.name) for stamp, path in result] == [
        (datetime(2020, 3, 1, 12, 5, 9), QUARANTINE.format("20200301_120509")),
        (datetime(2020, 3, 5, 0, 0, 0), QUARANTINE.format("20200305_000000")),
    ]


DESCRIBE_KEYS = {
    "filename",
    "quarantined_at",
    "count",
    "database_folder",
    "snapshot_folder",
    "snapshot_count",
    "dismiss_key",
}


def test_describe_quarantine_is_none_without_a_quarantine_file(tmp_path):
    live_db = tmp_path / "database.db"
    live_db.write_bytes(b"")
    _make_snapshots(tmp_path / auto_backup.AUTO_BACKUP_DIRNAME, ["20200101_000000"])
    (tmp_path / "other.db.corrupted_20200101_000000").write_bytes(b"x")
    (tmp_path / "database.db.corrupted_garbage").write_bytes(b"x")

    assert auto_backup.describe_quarantine(live_db) is None


def test_describe_quarantine_reports_one_file_with_absolute_folders(tmp_path, monkeypatch):
    live_db = tmp_path / "database.db"
    live_db.write_bytes(b"")
    quarantined = _quarantine(live_db, "20200301_120509")
    _make_snapshots(
        tmp_path / auto_backup.AUTO_BACKUP_DIRNAME,
        ["20200101_000000", "20200102_000000", "20200103_000000"],
    )
    monkeypatch.chdir(tmp_path)

    result = auto_backup.describe_quarantine(Path("database.db"))

    assert result is not None and set(result) == DESCRIBE_KEYS
    assert result["filename"] == quarantined.name
    assert result["quarantined_at"] == "2020-03-01 12:05"
    assert result["count"] == 1
    for key, expected in (
        ("database_folder", tmp_path.resolve()),
        ("snapshot_folder", tmp_path.resolve() / auto_backup.AUTO_BACKUP_DIRNAME),
    ):
        assert Path(result[key]).is_absolute(), result[key]
        assert Path(result[key]).resolve() == expected
    assert result["snapshot_count"] == 3
    assert result["dismiss_key"] == f"{live_db.resolve()}|{quarantined.name}"


def test_describe_quarantine_names_the_newest_of_several_by_stamp(tmp_path):
    live_db = tmp_path / "database.db"
    live_db.write_bytes(b"")
    # mtimes run against the stamps: the newest stamp has the oldest mtime.
    _quarantine(live_db, "20200101_000000", mtime=_epoch("20200901_000000"))
    newest = _quarantine(live_db, "20200301_120509", mtime=_epoch("20190101_000000"))
    _quarantine(live_db, "20200215_000000", mtime=_epoch("20200801_000000"))
    (tmp_path / "other.db.corrupted_20211231_235959").write_bytes(b"x")
    (tmp_path / "database.db.corrupted_garbage").write_bytes(b"x")

    result = auto_backup.describe_quarantine(live_db)

    assert result is not None
    assert result["filename"] == newest.name
    assert result["quarantined_at"] == "2020-03-01 12:05"
    assert result["count"] == 3
    assert result["dismiss_key"] == f"{live_db.resolve()}|{newest.name}"


def test_describe_quarantine_counts_zero_snapshots_when_the_folder_is_missing(tmp_path):
    live_db = tmp_path / "database.db"
    live_db.write_bytes(b"")
    _quarantine(live_db, "20200301_120509")

    result = auto_backup.describe_quarantine(live_db)

    assert result is not None
    assert not (tmp_path / auto_backup.AUTO_BACKUP_DIRNAME).exists()
    assert result["snapshot_count"] == 0


def test_describe_quarantine_defaults_to_the_configured_database(tmp_path, monkeypatch):
    live_db = tmp_path / "chosen" / "database.db"
    live_db.parent.mkdir()
    live_db.write_bytes(b"")
    quarantined = _quarantine(live_db, "20200301_120509")
    monkeypatch.setattr(utils.config, "DB_FILE", str(live_db))

    result = auto_backup.describe_quarantine()

    assert result is not None
    assert result["filename"] == quarantined.name
    assert Path(result["database_folder"]).resolve() == live_db.parent.resolve()


def test_describe_quarantine_never_opens_the_database(tmp_path, monkeypatch):
    """Between the rename and the next connection there is no live file at all."""
    live_db = tmp_path / "database.db"
    quarantined = _quarantine(live_db, "20200301_120509")

    def fail_connect(*_args, **_kwargs):
        raise AssertionError("describe_quarantine opened a database")

    monkeypatch.setattr(auto_backup.sqlite3, "connect", fail_connect)

    result = auto_backup.describe_quarantine(live_db)

    assert result is not None and result["filename"] == quarantined.name
