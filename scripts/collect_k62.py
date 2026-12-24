"""Collect or reconcile the #736 K62 eleven-route desktop diagnostic."""

import argparse
from datetime import date
from hashlib import file_digest, sha1, sha256
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from threading import Thread
from zipfile import ZipFile

CONTROL = "9852058a5d5dd9a3fc70d75ba359cd441604adf5"
GATE1 = "702549086fcaa537842e26e1159a2bc2ce281a9b"
HOME = "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb"
AS_OF = "2026-11-27T22:00:00Z"
SEED = "e2e/fixtures/database.visual.seed.db"
SEEDER = "e2e/scripts/prepare_visual_db.py"
SEED_HASHES = {
    "seed_sha256": "6477b2ac0f91248f7022d1b7aae60b98586cb13ec4d94cc37294d4115f0ae6e3",
    "seeder_sha256": "af0bb5d70062df6919848ba2129e01e10d41d8639371a77dce0fd5bad25ea85d",
}
FROZEN_COUNTS = {"shadows": 41, "cornerRadii": 19, "buttonSignatures": 29}
FROZEN_ROUTES_SHA256 = "9bd437c495945666eff0f4b4453740f458dacc5fb4d225f637681754f39e91c9"
SOURCE_DIRS = ("routes", "utils", "templates", "static")
SOURCE_FILES = ("app.py", "data/catalog.seed.db", "data/free_exercise_db_mapping.csv",
                "data/youtube_curated_top_n.csv", SEED, SEEDER)
ROUTES = ("/", "/workout_plan", "/workout_log", "/weekly_summary", "/session_summary",
          "/progression", "/body_composition", "/volume_splitter", "/backup", "/user_profile", "/fatigue")
SCRIPT = Path(__file__).absolute()
COLLECTOR = SCRIPT.with_name("k62-diagnostic.cjs")
sys.path.append(str(SCRIPT.parent))

from launcher_isolation import isolated_run, run_paths, stop_if_refused  # noqa: E402


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def git(repo, *args):
    # Read the intended checkout even if the launching shell has a Git override.
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_ATTR_NOSYSTEM="1")
    return subprocess.check_output(["git", *args], cwd=repo, env=env)


def exact_revision(repo, value):
    require(re.fullmatch(r"[0-9a-f]{40}", value), "Use a full lowercase commit SHA")
    resolved = git(repo, "rev-parse", "--verify", "--end-of-options", f"{value}^{{commit}}")
    require(resolved.decode().strip() == value, "Revision must identify the commit itself")
    return value


def select_revision(repo, args):
    if args.mode == "historical":
        return exact_revision(repo, CONTROL)
    revision = exact_revision(repo, args.revision)
    if args.mode == "candidate":
        git(repo, "merge-base", "--is-ancestor", GATE1, revision)
    else:
        motion = exact_revision(repo, args.motion_squash)
        require(motion != HOME, "Use the verified Motion squash")
        main = git(repo, "rev-parse", "--verify", "refs/remotes/origin/main").decode().strip()
        require(revision == main, "Delivered revision must equal the locally fetched origin/main")
        git(repo, "merge-base", "--is-ancestor", HOME, motion)
        git(repo, "merge-base", "--is-ancestor", motion, revision)
    return revision


def preflight(repo, runtime, database):
    output = subprocess.check_output(
        ["pwsh", "-NoProfile", "-File", str(repo / "scripts/preflight-worktree-environment.ps1"),
         "-ApprovedRoot", str(repo), "-RuntimeRoot", str(runtime), "-DatabasePath", str(database)],
        cwd=repo,
    )
    result = json.loads(output)
    require(result["ok"], "Worktree path preflight failed")
    return result


def runs_directory(repo):
    runs = repo / "artifacts" / "k62"
    preflight(repo, runs, runs / "path-check")
    runs.mkdir(parents=True, exist_ok=True)
    return runs


def safe_source_name(name):
    path = PurePosixPath(name)
    reserved = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", re.I)
    return (path.as_posix() == name and not path.is_absolute()
            and all(part not in {".", ".."} and not part.endswith((".", " "))
                    and not reserved.fullmatch(part) and not re.search(r'[\\:<>"|?*~\x00-\x1f]', part)
                    for part in path.parts))


def source_manifest(repo, revision):
    listing = git(repo, "ls-tree", "-r", "-z", revision, "--", *SOURCE_DIRS, *SOURCE_FILES)
    files = {}
    seen = set()
    for entry in listing.decode("utf-8").split("\0"):
        if not entry:
            continue
        entry_info, name = entry.split("\t", 1)
        mode, kind, blob = entry_info.split()
        parts = PurePosixPath(name).parts
        allowed = name in SOURCE_FILES or (len(parts) > 1 and parts[0] in SOURCE_DIRS)
        # Runtime DBs, backups and sidecars are excluded even within a source subtree.
        forbidden_names = {part.casefold() for part in parts}
        database_file = re.search(r"\.(?:db|sqlite3?)(?:-(?:wal|shm|journal))?$", name, re.I)
        forbidden = (bool(forbidden_names & {"auto_backup", "backups", "database.db", ".git"})
                     or (database_file and name not in SOURCE_FILES))
        require(allowed and safe_source_name(name) and not forbidden
                and kind == "blob" and mode in ("100644", "100755")
                and name.casefold() not in seen, f"Unsafe archive source entry at {name!r}")
        seen.add(name.casefold())
        files[name] = blob
    require(set(SOURCE_FILES) <= files.keys(), "Required archived inputs are missing")
    require({PurePosixPath(name).parts[0] for name in files} >= set(SOURCE_DIRS),
            "An application source directory is missing")
    return files


def git_blob_id(data):
    return sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()


def extract_archive(archive, source, revision, files):
    directories = {str(parent) + "/" for name in files for parent in PurePosixPath(name).parents
                   if parent != PurePosixPath(".")}
    with ZipFile(archive) as bundle:
        members = bundle.infolist()
        names = {item.filename for item in members}
        require(bundle.comment == revision.encode(), "Archive commit identity mismatch")
        require(len(names) == len(members) and names == files.keys() | directories,
                "Archive entries differ from the Git source manifest")
        for item in members:
            require(not stat.S_ISLNK(item.external_attr >> 16), "Archive contains a symlink")
            if item.is_dir():
                continue
            data = bundle.read(item)
            expected = files[item.filename]
            # Git for Windows can apply core.autocrlf when producing an archive.
            # Verify the source blob while preserving the historical archive's bytes.
            verified = git_blob_id(data) == expected
            if not verified and b"\0" not in data and b"\r\n" in data:
                verified = git_blob_id(data.replace(b"\r\n", b"\n")) == expected
            require(verified, f"Archive blob differs at {item.filename!r}")
            target = source / item.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)


def prepare_source(repo, revision, run):
    files = source_manifest(repo, revision)
    source = run / "source"
    source.mkdir()
    archive = run / "source.zip"
    git(repo, "archive", "--format=zip", "-o", str(archive), revision,
        "--", *SOURCE_DIRS, *SOURCE_FILES)
    extract_archive(archive, source, revision, files)
    return source, {
        "revision": revision,
        "tree": git(repo, "rev-parse", f"{revision}^{{tree}}").decode().strip(),
        "archive_sha256": digest(archive),
        "source_manifest_sha256": sha256(canonical(files)).hexdigest(),
    }


def collect_raw(repo, run, source, identity):
    database, runtime = run_paths(run)
    temp = run / "temp"
    write_json(run / "preflight.json", preflight(repo, runtime.parent, database))
    database.parent.mkdir(parents=True)
    temp.mkdir()
    env = {"DB_FILE": str(database), "HT_RUNTIME_DIR": str(runtime), "PW_DB_PATH": str(database)}
    os.environ.pop("TESTING", None)
    os.environ.pop("FLASK_ENV", None)
    os.environ.pop("NODE_OPTIONS", None)
    os.environ.pop("NODE_PATH", None)
    os.environ.pop("NODE_USE_ENV_PROXY", None)
    os.environ.update(env, FLASK_DEBUG="1", FLASK_USE_RELOADER="0", PYTHONDONTWRITEBYTECODE="1",
                      TEST_ARTIFACTS_DIR=str(run), TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))

    subprocess.run([sys.executable, "-I", "-B", str(source / SEEDER),
                    "--source", str(source / SEED), "--output", str(database)],
                   cwd=source, check=True)
    require(database.is_file(), "Visual seeder did not create the private fixture")
    require(digest(source / SEED) == SEED_HASHES["seed_sha256"], "Visual source seed changed during seeding")

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(source))
    os.chdir(source)
    from utils import config, fatigue_data, runtime_paths
    from utils.runtime_init import init_runtime
    from app import create_app
    from werkzeug.serving import make_server

    require(runtime_paths.installation_root() == source, "Application modules did not load from the archive")
    require(Path(config.DB_FILE).resolve() == database and runtime_paths.runtime_root() == runtime,
            "Imported runtime paths do not match the scratch paths")
    startup = init_runtime()
    require(startup.database_path.resolve() == database, "Application initialized a different database")
    require(startup.snapshot_path is None or startup.snapshot_path.resolve().is_relative_to(database.parent),
            "Application startup snapshot left the scratch runtime")

    # Covers /fatigue and upstream fatigue context callers. Explicitly supplied dates
    # still win. Both summaries' default projections use the seeded plan without a date filter.
    original_window = fatigue_data.compute_period_window
    as_of = date.fromisoformat(AS_OF[:10])

    def period_window(period, today=None, logged_dates=None, **overrides):
        return original_window(period, today if today is not None else as_of, logged_dates, **overrides)

    fatigue_data.compute_period_window = period_window
    application = create_app()
    require(Path(application.root_path).resolve() == source, "Application root is outside the archive")

    def fixture_identity():
        return {**identity, "database": str(Path(config.DB_FILE).resolve()),
                "playwright_database": str(Path(os.environ["PW_DB_PATH"]).resolve()),
                "runtime": str(runtime_paths.runtime_root()), "source": str(Path(application.root_path).resolve())}

    private = {**identity, "database": str(database), "playwright_database": str(database),
               "runtime": str(runtime), "source": str(source)}
    require(fixture_identity() == private, "Private runtime identity mismatch")
    write_json(run / "identity.json", private)
    application.add_url_rule("/__diagnostic_fixture", "k62_fixture_identity", fixture_identity)

    @application.after_request
    def identify_response(response):
        response.headers["X-HT-K62-Run"] = identity["fixture_id"]
        return response

    with make_server("127.0.0.1", 0, application, threaded=True) as server:
        require(server.server_port not in (5000, 5060, 5061), "Unexpected shared server port")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(["node", str(COLLECTOR), f"http://127.0.0.1:{server.server_port}",
                            str(run)], cwd=run, check=True, timeout=600)
        finally:
            server.shutdown()
            thread.join()
    return json.loads((run / "raw.json").read_text(encoding="utf-8"))


def route_digest(routes):
    return sha256(canonical(routes)).hexdigest()


def recount(routes):
    rows = [row for route in routes.values() for row in route["rows"]]
    return {
        "shadows": len({row["shadow"] for row in rows} - {"none"}),
        "cornerRadii": len({corner for row in rows for corner in row["corners"]} - {"0px"}),
        "buttonSignatures": len({canonical(row["button"]) for row in rows if row["button"] is not None}),
    }


def frozen_match(report):
    return report["counts"] == FROZEN_COUNTS and report["routes_sha256"] == FROZEN_ROUTES_SHA256


def validate_measurement(report):
    require(tuple(report["routes"]) == ROUTES and tuple(report["route_order"]) == ROUTES,
            "Route inventory or order differs")
    require(report["routes_sha256"] == route_digest(report["routes"]), "Route digest differs")
    require(report["counts"] == recount(report["routes"]), "Aggregate counts differ from raw rows")


def collect(repo, args):
    revision = select_revision(repo, args)
    with isolated_run(parent=runs_directory(repo), prefix=f"{args.mode}-") as isolated:
        measure(repo, args, revision, isolated.folder)
        isolated.passed = True


def measure(repo, args, revision, run):
    print(run, flush=True)
    source, source_identity = prepare_source(repo, revision, run)
    if args.mode == "delivered":
        source_identity["motion_squash"] = args.motion_squash
    hashes = {"seed_sha256": digest(source / SEED), "seeder_sha256": digest(source / SEEDER)}
    require(hashes == SEED_HASHES, "Visual seed or seeder differs from the frozen inputs")
    identity = {"fixture_id": secrets.token_hex(16), "as_of_utc": AS_OF, **source_identity, **hashes}
    raw = collect_raw(repo, run, source, identity)
    report = {
        "schema": 1,
        "mode": args.mode,
        "source": source_identity,
        "fixture": {"id": identity["fixture_id"], **hashes, "readiness": raw["readiness"]},
        "method": {
            "collector_sha256": digest(COLLECTOR), "launcher_sha256": digest(SCRIPT),
            "settings": raw["settings"], "as_of_utc": AS_OF, "browser": raw["browser"],
            "python": platform.python_version(), "node": raw["node"], "os": platform.system(),
        },
        "route_order": list(ROUTES),
        "routes_sha256": route_digest(raw["routes"]),
        "counts": raw["counts"],
        "routes": raw["routes"],
    }
    validate_measurement(report)
    if args.mode == "historical":
        report["matches_frozen_history"] = frozen_match(report)
    serialized = canonical(report).decode().casefold()
    for path in (str(repo), repo.as_posix()):
        require(json.dumps(path.casefold())[1:-1] not in serialized, "Report contains a private path")
    stop_if_refused(run)
    write_json(run / "diagnostic.json", report)
    print(json.dumps({"counts": report["counts"], "routes_sha256": report["routes_sha256"],
                      "matches_frozen_history": report.get("matches_frozen_history")}))


def read_report(repo, path):
    path = path.absolute()
    runs = repo / "artifacts" / "k62"
    require(path.name == "diagnostic.json" and path.parent.parent == runs,
            "Provide a diagnostic.json from a K62 scratch run")
    preflight(repo, path.parent, path)
    report = json.loads(path.read_text(encoding="utf-8"))
    require(report["schema"] == 1, "Unsupported diagnostic format")
    validate_measurement(report)
    return report


def reconcile(before, after, repeat=None):
    require(before["mode"] == "historical" and before["source"]["revision"] == CONTROL,
            "First receipt must measure the archived historical control")
    require(after["mode"] in {"candidate", "delivered"} and after["source"]["revision"] != CONTROL,
            "Second receipt must measure a different candidate or delivered commit")
    reports = (before, after) if repeat is None else (before, after, repeat)
    require(len({report["fixture"]["id"] for report in reports}) == len(reports),
            "Receipts must use independently prepared fixtures")
    for report in reports[1:]:
        require(report["method"] == before["method"], "Measurement methods differ")
        require({key: report["fixture"][key] for key in SEED_HASHES} == SEED_HASHES,
                "Seed or seeder provenance differs")
        require(report["fixture"]["readiness"] == before["fixture"]["readiness"],
                "Semantic fixture readiness differs")
    require({key: before["fixture"][key] for key in SEED_HASHES} == SEED_HASHES,
            "Historical seed or seeder provenance differs")
    if repeat is not None:
        require(repeat["mode"] == "historical" and repeat["source"] == before["source"]
                and repeat["routes_sha256"] == before["routes_sha256"],
                "Fresh historical measurements differ")
    if not frozen_match(before):
        require(repeat is not None, "A revised historical result needs two independent control receipts")
    return {
        "schema": 1, "method": before["method"], "seed": SEED_HASHES, "route_order": list(ROUTES),
        "matches_frozen_history": frozen_match(before),
        "runs": [{key: record[key] for key in ("mode", "source", "fixture", "routes_sha256", "counts")}
                 for record in reports],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("historical", help="Measure the frozen historical commit")
    commands.add_parser("candidate", help="Measure an exact descendant of the integrated Gate 1 commit").add_argument(
        "--revision", required=True)
    delivered = commands.add_parser("delivered", help="Measure the locally fetched post-Motion main commit")
    delivered.add_argument("--revision", required=True)
    delivered.add_argument("--motion-squash", required=True)
    comparison = commands.add_parser("compare", help="Reconcile explicit fresh receipts")
    comparison.add_argument("--historical", required=True, type=Path)
    comparison.add_argument("--after", required=True, type=Path)
    comparison.add_argument("--repeat", type=Path, help="Second fresh historical receipt")
    args = parser.parse_args()
    repo = next(parent for parent in SCRIPT.parents if (parent / ".git").exists())
    if args.mode == "compare":
        before = read_report(repo, args.historical)
        after = read_report(repo, args.after)
        repeat = read_report(repo, args.repeat) if args.repeat else None
        result = reconcile(before, after, repeat)
        run = Path(tempfile.mkdtemp(dir=runs_directory(repo), prefix="comparison-"))
        write_json(run / "comparison.json", result)
        print(run / "comparison.json")
    else:
        collect(repo, args)


if __name__ == "__main__":
    main()
