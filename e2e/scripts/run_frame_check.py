"""Measure a registered route against the signed frame requirements on a scratch database."""
from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import zipfile

REPO = Path(__file__).resolve().parents[2]
sys.path.append(str(REPO / "scripts"))

from launcher_isolation import isolated_run, join_run, run_paths  # noqa: E402

ROUTINE = "GYM - Full Body - Workout A"
CABLE = "Cable Standing Single Arm Internally Rotated Incline Chest Fly"


def runs_dir(route: str) -> Path:
    """Where a route's runs go. Each run is a new directory inside it."""
    return REPO / "artifacts" / "frame-check" / route


def validate_run_directory(path: Path) -> None:
    """Check each literal directory entry from the canonical checkout to the run."""
    if not path.is_relative_to(REPO) or ".." in path.parts:
        raise ValueError(f"Unexpected frame run directory: {path}")
    for directory in reversed((path, *path.parents)):
        if not directory.is_relative_to(REPO):
            continue
        try:
            entry = directory.lstat()
        except FileNotFoundError:
            continue
        if (not stat.S_ISDIR(entry.st_mode)
                or getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"Expected an ordinary frame directory, got {directory}")
    if path.resolve() != path:
        raise ValueError(f"Frame directory resolves away from its canonical path: {path}")


def validate_paths(run: Path, database: Path, runtime: Path) -> None:
    root = run.resolve()
    for path in (database.resolve(), runtime.resolve()):
        if root not in path.parents or path == (REPO / "data/database.db").resolve():
            raise ValueError(f"Expected a scratch path inside {root}, got {path}")


def seed_workout_log(run: Path, database: Path, source: Path) -> None:
    """The Workout Log's seven records: four edited seed records and one added."""
    sys.path.insert(0, str(source))
    from utils.database import DatabaseHandler
    from build_visual_seed import PLAN, SCORED_COUNT

    columns = ("exercise", "planned_sets", "planned_min_reps", "planned_max_reps",
               "planned_rir", "planned_weight", "scored_min_reps", "scored_max_reps",
               "scored_weight", "scored_rir", "scored_rpe", "planned_rpe")
    expected = []
    for i, row in enumerate(PLAN):
        scores = (10, 10, row[5], 1) if i < SCORED_COUNT else (None,) * 4
        expected.append((*row, *scores, None, None))
    with DatabaseHandler(str(database)) as db:
        records = db.fetch_all("SELECT * FROM workout_log")
        assert all(row["routine"] == ROUTINE for row in records)
        assert sorted(tuple(row[key] for key in columns) for row in records) == sorted(expected)
        for exercise, assignment in (
            ("Barbell Deadlift", "scored_min_reps=5, scored_max_reps=5, scored_weight=120, scored_rir=0"),
            ("Barbell Squat", "scored_rpe=9"),
            ("Barbell Curl", "scored_weight=30"),
            ("Barbell Seated Military Press", "planned_rpe=8, planned_rir=NULL"),
        ):
            updated = db.execute_query(
                f"UPDATE workout_log SET {assignment} WHERE routine=? AND exercise=?",
                (ROUTINE, exercise), commit=False,
            )
            if updated != 1:
                raise ValueError(f"Expected exactly one seed record for {exercise}")
        assert db.fetch_one("SELECT 1 FROM exercises WHERE exercise_name=?", (CABLE,))
        db.execute_query(
            """INSERT INTO workout_log
               (routine, exercise, planned_sets, planned_min_reps, planned_max_reps,
                planned_weight, planned_rir, created_at)
               VALUES (?, ?, 3, 12, 15, 12.5, 2, '2026-04-18 09:00:00')""",
            (ROUTINE, CABLE), commit=False,
        )
        fields = ("id", "routine", "workout_plan_id", *columns)
        fixture = [{key: row[key] for key in fields} for row in
                   db.fetch_all("SELECT * FROM workout_log ORDER BY exercise")]
        assert len(fixture) == 7
    (run / "fixture.json").write_text(json.dumps(fixture, indent=2), encoding="utf-8")


@dataclass(frozen=True)
class Route:
    """One row of the registry. A new route adds a row and its check file, nothing else."""

    label: str
    # The file in e2e/ that playwright.frame.config.ts selects.
    check: str
    # The only commit --control-ref accepts: the one on which the check must fail.
    control: str
    # Edits to the scratch database after the visual seed is copied. A route whose
    # check builds its fixture through the page's own endpoints leaves this empty.
    seed: Callable[[Path, Path, Path], None] | None = None


def seed_workout_log_ordinary(run: Path, database: Path, source: Path) -> None:
    """Reuse the seven signed cards and shape the ordinary narrow-phone witnesses."""
    seed_workout_log(run, database, source)
    from utils.database import DatabaseHandler

    with DatabaseHandler(str(database)) as db:
        db.execute_query(
            "UPDATE workout_log SET routine=? WHERE exercise!=?",
            ("Secondary - " + ROUTINE, "Barbell Squat"), commit=False,
        )
        for (record, planned_rpe, scored_rpe, weight, reps, rir) in (
            (5, 8, 10, 100, 10, 1),
            (3, 8, 10, 1000, 100, 10),
            (4, None, None, 100, 10, 1),
            (6, None, None, 1000, 100, 10),
        ):
            changed = db.execute_query(
                """UPDATE workout_log SET planned_weight=100, planned_rpe=?, scored_rpe=?,
                   scored_weight=?, scored_min_reps=?, scored_max_reps=?, scored_rir=? WHERE id=?""",
                (planned_rpe, scored_rpe, weight, reps, reps, rir, record), commit=False,
            )
            if changed != 1:
                raise ValueError(f"Missing ordinary Workout Log fixture record {record}")
        db.execute_query("UPDATE workout_log SET planned_weight=100 WHERE id=8", commit=False)
        columns = ("id", "exercise", "routine", "scored_min_reps", "scored_max_reps",
                   "scored_weight", "scored_rir", "scored_rpe")
        fixture = [{key: row[key] for key in columns} for row in
                   db.fetch_all("SELECT * FROM workout_log ORDER BY routine, exercise")]
    (run / "fixture.json").write_text(json.dumps(fixture, indent=2), encoding="utf-8")


LOG_ORDINARY = Route(
    "Workout Log ordinary", "workout-log-ordinary.check.ts",
    "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb", seed_workout_log_ordinary,
)


def selected_route(key: str, ordinary: bool) -> Route | None:
    if ordinary:
        return LOG_ORDINARY if key == "workout_log" else None
    return ROUTES.get(key)


def seed_fatigue_periods(run: Path, database: Path, source: Path) -> None:
    """Three scored dates on either side of a Monday, matching the Step 4 control."""
    sys.path.insert(0, str(source))
    from utils.database import DatabaseHandler

    with DatabaseHandler(str(database)) as db:
        count = db.execute_query("UPDATE workout_log SET created_at='2026-11-17 09:00:00'")
        if count != 6:
            raise ValueError("Expected the six visual-seed log rows")
        for exercise, day, sets in (
            ("Barbell Bench Press", "2026-11-24", 3),
            ("Barbell Bent Over Row", "2026-11-23", 9),
            ("Barbell Squat", "2026-11-18", 16),
        ):
            count = db.execute_query(
                "UPDATE workout_log SET created_at=?, planned_sets=? WHERE exercise=? AND scored_weight IS NOT NULL",
                (day + " 09:00:00", sets, exercise),
            )
            if count != 1:
                raise ValueError(f"Expected one scored log for {exercise}")


def seed_backup_preview(run: Path, database: Path, source: Path) -> None:
    """Add a deterministic preview and an empty legacy snapshot to the scratch copy."""
    sys.path.insert(0, str(source))
    from utils.database import DatabaseHandler

    with DatabaseHandler(str(database)) as db:
        for values in (
            (7361, "Long name for a program snapshot with strength and hypertrophy blocks",
             "Current block with a long note including recovery guidance for the next training week.",
             "manual", 2, "2026-11-25T08:00:00Z"),
            (7362, "Frame check empty Auto snapshot", None, "auto", 0, "2026-11-24T08:00:00Z"),
        ):
            db.execute_query(
                """INSERT INTO program_backups (id, name, note, backup_type, item_count, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""", values, commit=False,
            )
        for row in (
            (ROUTINE, CABLE, 3, 12, 15, 0, 0, None, None, 1),
            (ROUTINE, "Barbell Bench Press", 4, 6, 8, 62.5, None, 8.5, "A", 2),
        ):
            db.execute_query(
                """INSERT INTO program_backup_items (
                       backup_id, routine, exercise, sets, min_rep_range, max_rep_range, weight,
                       rir, rpe, superset_group, exercise_order)
                   VALUES (7361, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", row, commit=False,
            )


SUMMARY_CONTROL = "5668cfa3c2d7b6ba1a7c180dd2245e56613b1600"
PROGRESSION_CONTROL = "be40b2af08b3efa96b40c7f195d7066ebc433d80"
BODY_BACKUP_CONTROL = "39531bb32b9a085417be5967cde2740a00c930fd"
VOLUME_CONTROL = "a5099f579abd9beaf48a7781f2e7a53c50b93cba"
PROFILE_CONTROL = "d8d0c8df89849fc4e7f1977688feabe524a4b024"
CONFIGURATION_CONTROL = "a9b14876fa78875e695afdd75964b450b2c6280f"
HOME_CONTROL = "1871fe2a28a71e8ab78840b6deddccb0d19bbee6"
ROUTES: dict[str, Route] = {
    "workout_log": Route("Workout Log", "workout-log-frame.check.ts", "5dc83cef", seed_workout_log),
    "workout_plan": Route("Workout Plan", "workout-plan-frame.check.ts", "8b023d1a"),
    "overlays": Route("Overlay style", "overlay-style.check.ts", "8b023d1a"),
    "weekly_summary": Route("Weekly Summary", "summary-fatigue-frame.check.ts", SUMMARY_CONTROL),
    "session_summary": Route("Session Summary", "summary-fatigue-frame.check.ts", SUMMARY_CONTROL),
    "fatigue": Route("Fatigue", "summary-fatigue-frame.check.ts", SUMMARY_CONTROL, seed_fatigue_periods),
    "progression": Route("Progression", "progression-frame.check.ts", PROGRESSION_CONTROL),
    "body_composition": Route("Body Composition", "body-backup-frame.check.ts", BODY_BACKUP_CONTROL),
    "backup": Route("Backup Center", "body-backup-frame.check.ts", BODY_BACKUP_CONTROL, seed_backup_preview),
    "volume_splitter": Route("Volume Splitter", "volume-splitter-frame.check.ts", VOLUME_CONTROL),
    "user_profile": Route("User Profile", "profile-frame.check.ts", PROFILE_CONTROL),
    "configuration": Route("Configuration", "configuration-frame.check.ts", CONFIGURATION_CONTROL),
    "home": Route("Home", "home-frame.check.ts", HOME_CONTROL),
}


def prepare(route: Route, run: Path, database: Path, runtime: Path, source: Path) -> None:
    validate_paths(run, database, runtime)
    # Set both overrides before the seeder or an application import can resolve them.
    os.environ.update(DB_FILE=str(database), HT_RUNTIME_DIR=str(runtime), PW_DB_PATH=str(database))
    fixture_source = source if route is LOG_ORDINARY else REPO
    subprocess.run([
        sys.executable, str(fixture_source / "e2e/scripts/prepare_visual_db.py"),
        "--source", str(fixture_source / "e2e/fixtures/database.visual.seed.db"),
        "--output", str(database),
    ], cwd=fixture_source, check=True)
    if route.seed is not None:
        route.seed(run, database, source)


def serve() -> None:
    key = os.environ["FRAME_ROUTE"]
    mode = os.environ.get("FRAME_CHECK") == LOG_ORDINARY.check
    route = selected_route(key, mode)
    if route is None:
        raise ValueError(f"Unknown frame route: {key}")
    run = Path(os.environ["FRAME_RUN"])
    if run.parent != runs_dir(key):
        raise ValueError(f"Unexpected frame run directory: {run}")
    validate_run_directory(run)
    control = os.environ.get("FRAME_CONTROL", "")
    if not route.control or (control and control != route.control):
        raise ValueError(f"Unexpected frame control ref for {key}: {control}")
    source = Path(os.environ["FRAME_SOURCE"]).resolve()
    if source != (run / "source" if control or mode else REPO):
        raise ValueError(f"Unexpected frame source: {source}")
    database, runtime = run_paths(run)
    configured_database = Path(os.environ["DB_FILE"]).resolve()
    configured_runtime = Path(os.environ["HT_RUNTIME_DIR"]).resolve()
    validate_paths(run, configured_database, configured_runtime)
    if configured_database != database or configured_runtime != runtime:
        raise ValueError("Frame server paths differ from the prepared fixture")
    join_run(database, runtime, source)
    sys.path.insert(0, str(source))
    from utils import config, runtime_paths
    if Path(config.DB_FILE).resolve() != database or runtime_paths.runtime_root().resolve() != runtime:
        raise ValueError("Frame server paths differ from the prepared fixture")
    import app
    if Path(app.__file__).resolve() != source / "app.py":
        raise ValueError("Frame server imported the wrong application")
    from utils.runtime_init import init_runtime
    init_runtime()
    if key == "fatigue":
        import routes.fatigue as fatigue_route
        fatigue_route.build_fatigue_page_context = partial(
            fatigue_route.build_fatigue_page_context, today=date(2026, 11, 25),
        )
    application = app.create_app()

    @application.get("/__frame_identity")
    def identity() -> dict[str, str]:
        return {"database": str(Path(config.DB_FILE).resolve()), "runtime": str(runtime_paths.runtime_root()),
                "source": str(Path(app.__file__).resolve().parent)}

    application.run(host="127.0.0.1", port=int(os.environ["FRAME_PORT"]), use_reloader=False)


def main(argv: Sequence[str] | None = None, *, fixed_route: str | None = None) -> None:
    """Run one route's check. A command that is bound to a route passes `fixed_route`."""
    parser = argparse.ArgumentParser(description=__doc__)
    if fixed_route is None:
        parser.add_argument("--route", choices=sorted(ROUTES), help="the registered route to measure")
    parser.add_argument("--control-ref", help="measure the route's pinned control commit instead of this checkout")
    parser.add_argument("--ordinary", action="store_true",
                        help="measure the archived Workout Log with browser motion enabled")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.serve:
        serve()
        return
    # Every refusal comes before the run directory, the seed and the server exist.
    key = fixed_route if fixed_route is not None else args.route
    if key is None:
        parser.error("--route is required")
    route = selected_route(key, args.ordinary)
    if route is None:
        parser.error(f"unknown route {key}")
    if not route.control:
        parser.error(f"route {key} has no control ref, so its check cannot be shown to fail")
    if args.control_ref is not None and args.control_ref != route.control:
        parser.error(f"--control-ref for {key} accepts only {route.control}")
    runs = runs_dir(key)
    validate_run_directory(runs)
    revision = args.control_ref
    if args.ordinary:
        revision = subprocess.check_output(
            ["git", "rev-parse", "--verify", f"{args.control_ref or 'HEAD'}^{{commit}}"],
            cwd=REPO, text=True,
        ).strip()
    runs.mkdir(parents=True, exist_ok=True)
    validate_run_directory(runs)
    with isolated_run(parent=runs, prefix="control-" if args.control_ref else "candidate-") as isolated:
        measure(key, route, args, revision, isolated.folder)
        isolated.passed = True


def measure(key: str, route: Route, args: argparse.Namespace, revision: str | None, run: Path) -> None:
    validate_run_directory(run)
    database, runtime = run_paths(run)
    validate_paths(run, database, runtime)
    source = REPO
    if revision:
        source = run / "source"
        archive = run / "source.zip"
        subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), revision], cwd=REPO, check=True)
        with zipfile.ZipFile(archive) as files:
            files.extractall(source)
        archive.unlink()
    if args.ordinary:
        archived_lock = (source / "package-lock.json").read_bytes().replace(b"\r\n", b"\n")
        checkout_lock = (REPO / "package-lock.json").read_bytes().replace(b"\r\n", b"\n")
        if archived_lock != checkout_lock:
            raise ValueError("Ordinary browser harness and archived source have different dependency lockfiles")
    prepare(route, run, database, runtime, source)
    if args.ordinary:
        paths = (
            "e2e/fixtures/database.visual.seed.db", "e2e/scripts/prepare_visual_db.py", "package-lock.json",
            "templates/base.html", "templates/workout_log.html", "static/js/app.js",
            "static/js/modules/workout-log.js", "static/js/modules/ui-handlers.js", "static/js/accessibility.js",
            "static/css/pages-workout-log.css", "static/css/components.css", "static/css/tokens.css",
            "static/css/motion.css", "static/vendor/inter/inter.css", "static/vendor/inter/fonts/inter-latin.woff2",
            "static/vendor/fontawesome/css/all.min.css", "static/vendor/fontawesome/webfonts/fa-solid-900.woff2",
        )
        harness_paths = (
            route.check, "frame-check.ts", "strict-fixtures.ts", "console-guard.ts", "static-replay.ts",
            "playwright.frame.config.ts", "scripts/run_frame_check.py", "scripts/build_visual_seed.py",
        )
        (run / "ordinary-source.json").write_text(json.dumps({
            "revision": revision, "archived": True, "historicalControl": bool(args.control_ref),
            "source": str(source),
            "sourceSha256": {
                item: hashlib.sha256((source / item).read_bytes()).hexdigest() for item in paths
            },
            "harnessSha256": {
                item: hashlib.sha256((REPO / "e2e" / item).read_bytes()).hexdigest() for item in harness_paths
            },
            "fixtureSha256": hashlib.sha256((run / "fixture.json").read_bytes()).hexdigest(),
        }, indent=2), encoding="utf-8")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, FRAME_RUN=str(run), FRAME_SOURCE=str(source), FRAME_PORT=str(port),
               FRAME_ROUTE=key, FRAME_CHECK=route.check,
               FRAME_CONTROL=args.control_ref or "", FRAME_URL=f"http://127.0.0.1:{port}",
               FRAME_PYTHON=sys.executable, FRAME_SERVER=str(Path(__file__).resolve()),
               TEST_ARTIFACTS_DIR=str(run))
    print(f"{route.label} evidence: {run}", flush=True)
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node is required to launch Playwright")
    subprocess.run([node, str(REPO / "node_modules/@playwright/test/cli.js"), "test",
                    "--config", str(REPO / "e2e/playwright.frame.config.ts")],
                   cwd=REPO, env=env, check=True)


if __name__ == "__main__":
    main()
