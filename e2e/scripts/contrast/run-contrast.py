"""Capture a pinned incoming revision and optional candidate in private loopback app instances."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from threading import Thread
import zipfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.append(str(ROOT / "scripts"))

from launcher_isolation import isolated_run, join_run, run_paths  # noqa: E402

OUTPUT = ROOT / "artifacts/design-736/step5-review/contrast-preparation"
BROWSER = HERE / "contrast-probe.cjs"
HOME_SQUASH = "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb"
SEED = Path("e2e/fixtures/database.visual.seed.db")
SEEDER = Path("e2e/scripts/prepare_e2e_db.py")
INPUTS = ("app.py", "routes", "utils", "templates", "static", "data/catalog.seed.db",
          "e2e/scripts", str(SEED.as_posix()), "package-lock.json")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def pinned(oid):
    require(re.fullmatch(r"[0-9a-f]{40}", oid), "Expected a full lowercase Git commit ID")
    require(git("rev-parse", "--verify", oid + "^{commit}") == oid, "Expected a pinned commit")
    return oid


def private_paths(run):
    run = run.resolve()
    require(run.parent.parent == OUTPUT and run.name in ("incoming", "candidate"),
            "Run must be inside a newly allocated comparison folder")
    source = run / "source"
    database, runtime = run_paths(run)
    for target in (source, runtime, database):
        require(target.resolve().is_relative_to(run), f"Fixture path escapes its run: {target}")
    return source, runtime, database


def runner_env(run, runtime, database):
    env = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "PW_BASE_URL", "PW_PORT", "FLASK_APP",
                 "FLASK_DEBUG", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env.pop(name, None)
    env.update(DB_FILE=str(database), PW_DB_PATH=str(database), HT_RUNTIME_DIR=str(runtime),
               TEST_ARTIFACTS_DIR=str(run), FLASK_USE_RELOADER="0",
               PYTHONDONTWRITEBYTECODE="1", PW_REUSE_SERVER="0")
    return env


def materialize(run, oid, phase, node, assert_incoming):
    source, runtime, database = private_paths(run)
    require(not database.exists(), "A private database must start absent")
    archive = run / "source.zip"
    subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), oid, "--", *INPUTS],
                   cwd=ROOT, check=True)
    with zipfile.ZipFile(archive) as files:
        for member in files.infolist():
            require((source / member.filename).resolve().is_relative_to(source)
                    and not stat.S_ISLNK(member.external_attr >> 16),
                    f"Unsafe archive member: {member.filename}")
        files.extractall(source)

    if os.name == "nt":
        preflight = subprocess.check_output([
            "pwsh", "-NoProfile", "-File", str(ROOT / "scripts/preflight-worktree-environment.ps1"),
            "-ApprovedRoot", str(OUTPUT), "-RuntimeRoot", str(runtime.parent), "-DatabasePath", str(database),
        ], cwd=ROOT, encoding="utf-8")
        require(json.loads(preflight)["ok"], "Workspace preflight failed")
        (run / "preflight.json").write_text(preflight, encoding="utf-8")

    lock = ROOT / "package-lock.json"
    manifest = {
        "head": oid, "phase": phase, "assert_incoming": assert_incoming, "root": str(ROOT), "source": str(source),
        "runtime": str(runtime), "database": str(database),
        "seed_sha256": hash_file(source / SEED),
        "shared_css_sha256": hash_file(source / "static/css/components.css"),
        "archived_lock_sha256": hash_file(source / "package-lock.json"),
        "runner_lock_sha256": hash_file(lock),
        "tools": {name: hash_file(HERE / name) for name in
                  ("run-contrast.py", "contrast-probe.cjs", "contrast-paint.cjs")},
        "blobs": git("ls-tree", "-r", oid, "--", *INPUTS).splitlines(),
    }
    write_json(run / "source.json", manifest)
    env = runner_env(run, runtime, database)
    with (run / "seed.log").open("w", encoding="utf-8") as log:
        subprocess.run([sys.executable, "-B", str(source / SEEDER), "--source", str(source / SEED),
                        "--output", str(database)], cwd=source, env=env, check=True,
                       stdout=log, stderr=subprocess.STDOUT)
    require(database.is_file(), "Stock seeder did not create the private database")
    with (run / "server.log").open("w", encoding="utf-8") as log:
        return subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()),
                               "--serve-private", str(run), "--node", node],
                              cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT).returncode


def serve_private(run, node):
    source, runtime, database = private_paths(run)
    require(Path.cwd().resolve() == source, "Expected the archived source as working directory")
    require(database.is_file() and Path(os.environ["DB_FILE"]).resolve() == database
            and Path(os.environ["PW_DB_PATH"]).resolve() == database
            and Path(os.environ["HT_RUNTIME_DIR"]).resolve() == runtime,
            "Private fixture environment does not match the allocated runtime")
    manifest = json.loads((run / "source.json").read_text(encoding="utf-8"))
    require((manifest["source"], manifest["runtime"], manifest["database"]) ==
            (str(source), str(runtime), str(database)), "Private fixture manifest mismatch")

    join_run(database, runtime, source)
    sys.path.insert(0, str(source))
    from utils import config, runtime_paths
    from utils.runtime_init import init_runtime

    require(Path(config.DB_FILE).resolve() == database and runtime_paths.runtime_root() == runtime,
            "Archived runtime or database resolved outside the private fixture")
    require(init_runtime().database_path.resolve() == database, "Runtime initialized an unexpected DB")
    import app
    from werkzeug.serving import make_server

    require(Path(app.__file__).resolve() == source / "app.py", "Unexpected app source")
    application = app.create_app()

    @application.get("/__contrast_fixture")
    def identity():
        return {key: manifest[key] for key in ("head", "phase", "root", "source", "runtime", "database")}

    server = make_server("127.0.0.1", 0, application, threaded=True)
    try:
        require(server.server_port >= 1024 and server.server_port not in (5000, 5060, 5061),
                "Refusing a known application port")
        base = f"http://127.0.0.1:{server.server_port}"
        write_json(run / "identity.json", {**identity(), "base_url": base})
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (run / "browser.log").open("w", encoding="utf-8") as log:
                return subprocess.run([node, str(BROWSER), base, str(run)], cwd=ROOT,
                                      stdout=log, stderr=subprocess.STDOUT, timeout=1200).returncode
        finally:
            server.shutdown()
            thread.join()
    finally:
        server.server_close()


def matched_cases(comparison, outcomes):
    phases = {}
    for phase in outcomes:
        directory = comparison / phase
        records = (json.loads(file.read_text(encoding="utf-8")) for file in directory.glob("*/case.json"))
        phases[phase] = {record["key"]: record for record in records if record["variant"] == "stock"}

    def summary(record):
        result = {"status": record["status"], "capture": str(
            Path(record["output"]).relative_to(comparison) / "case.json"
        )}
        if "contrast" in record:
            result["contrast"] = record["contrast"]
        for stage in ("normal", "selected", "legacy", "restored", "toast"):
            reading = record.get(stage)
            if reading:
                result[stage] = {"minimum": reading.get("minimum"), "clip": reading["reading"]["clip"]}
        if "toast" in record:
            result["toast"].update(scroll=record["toast"]["state"]["scroll"],
                                   text=record["toast"]["state"]["text"])
        return result

    keys = {key for records in phases.values() for key in records}
    return {
        key: {phase: summary(records[key]) if key in records else None
              for phase, records in phases.items()}
        for key in sorted(keys)
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incoming", help="Verified full Home squash commit ID")
    parser.add_argument("--candidate", help="Optional full integrated application commit ID")
    parser.add_argument("--assert-incoming", action="store_true",
                        help="Apply the shipping thresholds to incoming and report measured contrast failures")
    parser.add_argument("--serve-private", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--node", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve_private:
        return serve_private(args.serve_private, args.node)

    require(Path.cwd().resolve() == ROOT, "Launch from the repository root")
    require(args.incoming == HOME_SQUASH, f"--incoming must be the verified Home squash {HOME_SQUASH}")
    require(not any(name in os.environ for name in ("MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL")),
            "Start from a clean worktree PowerShell environment")
    incoming = pinned(args.incoming)
    revisions = {"incoming": incoming}
    candidate = None
    if args.candidate is not None:
        candidate = pinned(args.candidate)
        require(incoming != candidate, "Comparison revisions must be distinct")
        subprocess.run(["git", "merge-base", "--is-ancestor", incoming, candidate], cwd=ROOT, check=True)
        revisions["candidate"] = candidate
    node = shutil.which("node")
    require(node and (ROOT / "node_modules/@playwright/test/package.json").is_file(),
            "The existing lockfile-pinned Playwright installation is required")

    require(OUTPUT.resolve() == OUTPUT, "Contrast output must be an ordinary path inside artifacts/")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    comparison = Path(tempfile.mkdtemp(prefix="comparison-", dir=OUTPUT))
    print(comparison, flush=True)
    outcomes = {}
    refused = None
    for phase, oid in revisions.items():
        try:
            with isolated_run(comparison / phase) as isolated:
                outcomes[phase] = materialize(isolated.folder, oid, phase, node, args.assert_incoming)
                isolated.passed = outcomes[phase] == 0
        except SystemExit as error:
            refused = outcomes[phase] = error.code
        except (RuntimeError, subprocess.SubprocessError, OSError) as error:
            outcomes[phase] = str(error)
        print(f"{phase}: {outcomes[phase]}", flush=True)
    write_json(comparison / "comparison.json", {"incoming": incoming, "candidate": candidate,
                                                "outcomes": outcomes, "cases": matched_cases(comparison, outcomes)})
    return refused or int(any(result != 0 for result in outcomes.values()))


if __name__ == "__main__":
    sys.exit(main())
