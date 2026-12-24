"""Capture an exact revision in a private, serial #736 ordinary matrix run."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from threading import Thread
import zipfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.append(str(ROOT / "scripts"))

from launcher_isolation import isolated_run, join_run, run_paths  # noqa: E402

SEED = "e2e/fixtures/database.visual.seed.db"
SEEDER = "e2e/scripts/prepare_visual_db.py"
INPUTS = ("app.py", "routes", "utils", "templates", "static", "data/catalog.seed.db",
          "e2e/scripts", SEED, "package-lock.json")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def paths(run):
    run = run.resolve()
    require(run.parent == HERE and run.name.startswith("run-"), "Expected a private matrix run")
    source, temp = run / "source", run / "temp"
    database, runtime = run_paths(run)
    backup = database.parent / "auto_backup"
    require(all(entry.resolve().is_relative_to(run) for entry in (source, runtime, temp, database, backup)),
            "A private matrix path escaped its run")
    return source, runtime, temp, database, backup


def exact_commit(value):
    require(re.fullmatch("[0-9a-f]{40}", value), "Expected a full lowercase commit SHA")
    sha = subprocess.check_output(["git", "rev-parse", "--verify", value + "^{commit}"],
                                  cwd=ROOT, encoding="utf-8").strip()
    require(sha == value, "Expected an exact commit")
    return sha


def launch(args):
    require(Path.cwd().resolve() == ROOT, "Launch from the workspace root")
    scratch_name = f"matrix-preparation-{digest(Path(__file__))[:12]}"
    require(HERE == ROOT / "artifacts/design-736/step5-review" / scratch_name, "Unexpected scratch location")
    require(args.head and args.home_squash and args.role, "Supply --head, --home-squash and --role")
    head, home = exact_commit(args.head), exact_commit(args.home_squash)
    subprocess.run(["git", "merge-base", "--is-ancestor", home, head], cwd=ROOT, check=True)
    require(args.role != "incoming" or head == home, "The draft incoming control is the verified Home squash")
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node is required to launch Playwright")
    require((ROOT / "node_modules/@playwright/test/package.json").is_file(),
            "Expected the installed lockfile-pinned Playwright environment")

    with isolated_run(parent=HERE) as isolated:
        code = capture(args, head, home, node, isolated.folder)
        isolated.passed = code == 0
    return code


def capture(args, head, home, node, run):
    source, runtime, temp, database, backup = paths(run)
    print(run, flush=True)
    preflight = subprocess.check_output(
        ["pwsh", "-NoProfile", "-File", str(ROOT / "scripts/preflight-worktree-environment.ps1"),
         "-ApprovedRoot", str(HERE), "-RuntimeRoot", str(runtime.parent), "-DatabasePath", str(database)],
        cwd=ROOT, encoding="utf-8",
    )
    require(json.loads(preflight)["ok"], "Scratch path preflight failed")
    (run / "preflight.json").write_text(preflight, encoding="utf-8")
    require(not database.exists() and not backup.exists(), "The private data paths must start empty")

    archive = run / "source.zip"
    subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), head, "--", *INPUTS],
                   cwd=ROOT, check=True)
    with zipfile.ZipFile(archive) as bundle:
        require(all((source / item.filename).resolve().is_relative_to(source)
                    and not stat.S_ISLNK(item.external_attr >> 16) for item in bundle.infolist()),
                "Unsafe archive member")
        bundle.extractall(source)
    require(digest(source / "package-lock.json") == digest(ROOT / "package-lock.json"),
            "The installed environment's lockfile differs from the archived source")
    save(run / "source.json", {
        "head": head, "homeSquash": home, "role": args.role, "negativesRequested": args.negatives,
        "source": str(source), "runtime": str(runtime), "database": str(database), "backup": str(backup),
        "inputs": {name: digest(source / name) for name in (SEED, SEEDER, "package-lock.json",
                                                             "e2e/scripts/run_frame_check.py")},
        "probes": {file.name: digest(file) for file in (
            HERE / "run-matrix.py", HERE / "matrix.cjs", HERE / "routes.cjs", HERE / "glyphs.cjs",
            HERE / "witnesses.cjs", HERE / "source-audit.cjs",
            HERE.parent.parent / "ordinary-browser.cjs",
        )},
    })
    env = dict(os.environ)
    for name in ("PYTHONPATH", "PYTHONHOME", "FLASK_APP", "FLASK_DEBUG", "TESTING", "HTTP_PROXY",
                 "HTTPS_PROXY", "ALL_PROXY", "PW_BASE_URL", "PW_PORT", "NODE_OPTIONS"):
        env.pop(name, None)
    temp.mkdir()
    env.update(DB_FILE=str(database), PW_DB_PATH=str(database), HT_RUNTIME_DIR=str(runtime),
               FLASK_USE_RELOADER="0", PYTHONDONTWRITEBYTECODE="1", TEMP=str(temp), TMP=str(temp),
               TMPDIR=str(temp), TEST_ARTIFACTS_DIR=str(run))
    with (run / "runner.log").open("w", encoding="utf-8") as log:
        result = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()),
                                 "--serve-private", str(run), "--node", node],
                                cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT)
    return result.returncode


def serve_private(run, node):
    run = run.resolve()
    source, runtime, _, database, backup = paths(run)
    require(Path.cwd().resolve() == source and not database.exists() and not backup.exists(),
            "Expected archived source with fresh private data")
    require(all(Path(os.environ[key]).resolve() == value for key, value in (
        ("DB_FILE", database), ("PW_DB_PATH", database), ("HT_RUNTIME_DIR", runtime),
    )), "Private environment differs from run paths")
    manifest = json.loads((run / "source.json").read_text(encoding="utf-8"))
    require(tuple(manifest[name] for name in ("source", "runtime", "database", "backup")) ==
            tuple(map(str, (source, runtime, database, backup))), "Source manifest mismatch")

    join_run(database, runtime, source)
    subprocess.run([sys.executable, "-B", str(source / SEEDER), "--source", str(source / SEED),
                    "--output", str(database)], cwd=source, check=True)
    require(database.is_file(), "Visual seeder did not produce the private database")
    sys.path[:0] = [str(source), str(source / "e2e/scripts")]
    from run_frame_check import seed_backup_preview, seed_workout_log
    from utils import config, runtime_paths
    from utils.runtime_init import init_runtime
    from werkzeug.serving import make_server
    import app

    require(Path(app.__file__).resolve() == source / "app.py"
            and Path(config.DB_FILE).resolve() == database and runtime_paths.runtime_root() == runtime
            and runtime_paths.runtime_data_dir() == runtime / "data", "Private app/runtime identity mismatch")
    seed_workout_log(run, database, source)
    (run / "fixture.json").rename(run / "workout-log-fixture.json")
    seed_backup_preview(run, database, source)
    require(init_runtime().database_path.resolve() == database, "Startup initialized another database")
    application = app.create_app()
    require(Path(application.root_path).resolve() == source, "Wrong application root")
    identity = {name: manifest[name] for name in ("head", "source", "runtime", "database", "backup")}
    fixture = {"seed": manifest["inputs"][SEED], "seeder": manifest["inputs"][SEEDER],
               "frameSeederSource": manifest["inputs"]["e2e/scripts/run_frame_check.py"],
               "logRows": digest(run / "workout-log-fixture.json"),
               "initialDatabaseLocalHash": digest(database)}
    save(run / "fixture.json", fixture)

    @application.get("/__ordinary_matrix_fixture")
    def identify():
        return {**identity, "fixture": fixture}

    server = make_server("127.0.0.1", 0, application, threaded=True)
    try:
        require(server.server_port >= 1024 and server.server_port not in (5000, 5060, 5061),
                "Refusing a known application port")
        base = f"http://127.0.0.1:{server.server_port}"
        save(run / "identity.json", {**identify(), "base": base})
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            return subprocess.run([node, str(HERE / "matrix.cjs"), str(run)],
                                  cwd=ROOT, timeout=2700).returncode
        finally:
            server.shutdown()
            thread.join()
    finally:
        server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head")
    parser.add_argument("--home-squash")
    parser.add_argument("--role", choices=("incoming", "candidate", "delivered"))
    parser.add_argument("--negatives", action="store_true")
    parser.add_argument("--serve-private", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--node", help=argparse.SUPPRESS)
    args = parser.parse_args()
    return serve_private(args.serve_private, args.node) if args.serve_private else launch(args)


if __name__ == "__main__":
    raise SystemExit(main())
