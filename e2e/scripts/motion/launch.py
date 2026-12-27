"""Materialize and run the pinned Motion browser procedure against a clean checkout."""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import traceback
from urllib.request import build_opener, ProxyHandler


HERE = Path(__file__).absolute().parent
# The mirror's own copy. The checkout may be an older commit without it.
sys.path.append(str(HERE.parents[2] / "scripts"))

from launcher_isolation import isolated_run, protect_checkout, run_paths, stop_if_refused  # noqa: E402
import run_server  # noqa: E402

SCRIPT_PATH = Path("e2e/scripts/motion")
PRIVATE_PATH = Path("artifacts/design-736/step5-motion")
CONTROL = "c5b7bf67293ad179cb2d0454258eefd7b086ec32"
CONTROL_TREE = "3083b1e5b7609b914cbd5762dab19a8be0f32e10"
METHOD = (
    SCRIPT_PATH / "launch.py",
    SCRIPT_PATH / "capture.cjs",
    Path("e2e/scripts/integrated_review/ordinary-browser.cjs"),
    Path("scripts/launcher_isolation.py"),
    Path("scripts/run_server.py"),
    Path("utils/db_isolation.py"),
)
SEED = Path("e2e/fixtures/database.visual.seed.db")
SEEDER = Path("e2e/scripts/prepare_visual_db.py")
LOCKFILE = Path("package-lock.json")
PREFLIGHT = Path("scripts/preflight-worktree-environment.ps1")
INPUTS = (SEED, SEEDER, LOCKFILE, PREFLIGHT)
MUTATIONS = (
    "menu-endpoint-jump", "truncated-modal-exit", "truncated-drawer-exit",
    "one-frame-button-lift", "slow-disclosure-descendant", "reduced-motion-css",
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def validate_browser_verdict(exit_code, verdict, source, nonce):
    semantic_exits = {
        "before": {"observation": 0},
        "red": {"assertions-failed": 1, "unexpected-red-pass": 3},
        "after": {"qualified": 0, "assertions-failed": 1},
        "mutation": {"mutation-detected-restored": 0},
    }
    require(isinstance(verdict, dict), "Browser verdict is missing or malformed")
    require(all(verdict.get(key) == source[key] for key in ("mode", "method", "qa", "head", "tree", "mutation"))
            and verdict.get("nonce") == nonce, "Browser verdict identity mismatch")
    mode_exits = semantic_exits[source["mode"]]
    expected = mode_exits.get(verdict.get("status"))
    require(expected is not None and exit_code == expected and type(verdict.get("exitCode")) is int
            and verdict["exitCode"] == exit_code and verdict.get("browserClosed") is True,
            f"Browser exit {exit_code} did not complete {source['mode']} with a matching post-cleanup verdict")


def oid(value):
    if not re.fullmatch(r"[a-f0-9]{40}", value):
        raise argparse.ArgumentTypeError("Expected a full lowercase Git SHA-1")
    return value


def git(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=root)


def read_git(root, *args):
    return git(root, *args).decode("utf-8").strip()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def checked_path(path, *, expected_absent=False):
    require(path.is_absolute() and ".." not in path.parts, f"Unambiguous absolute path required: {path}")
    for entry in reversed((path, *path.parents)):
        try:
            metadata = entry.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(metadata.st_mode) and
                not (getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                f"Link or reparse point rejected: {entry}")
        require(entry != path or not expected_absent, f"Destination already exists: {path}")
    require(path.resolve() == path, f"Path resolves outside its name: {path}")
    return path


def approved_root(value):
    root = checked_path(value)
    require(root.is_dir(), f"Repository root unavailable: {root}")
    require(Path(read_git(root, "rev-parse", "--show-toplevel")).resolve() == root,
            "The supplied root must be the checkout root")
    return root


def ignored_path(root, relative):
    path = checked_path(root / relative)
    require(root / PRIVATE_PATH == path or root / PRIVATE_PATH in path.parents,
            f"Private path escaped the approved output root: {path}")
    subprocess.run(["git", "--no-optional-locks", "check-ignore", "-q", "--", relative.as_posix()],
                   cwd=root, check=True)
    return path


def directory_identity(path):
    info = checked_path(path).stat()
    require(stat.S_ISDIR(info.st_mode), f"Directory expected: {path}")
    return info.st_dev, info.st_ino


def mkdir_chain(root, target):
    for item in reversed((target, *target.parents)):
        if root not in item.parents:
            continue
        checked_path(item)
        item.mkdir(mode=0o700, exist_ok=True)
        directory_identity(item)


def blob(root, revision, relative):
    lines = read_git(root, "ls-tree", revision, "--", relative.as_posix()).splitlines()
    require(len(lines) == 1, f"Expected one blob at {relative} in {revision}")
    header, name = lines[0].split("\t", 1)
    mode, kind, object_id = header.split()
    require(mode in ("100644", "100755") and kind == "blob" and name == relative.as_posix()
            and re.fullmatch("[a-f0-9]{40}", object_id), f"Unexpected Git entry for {relative}")
    raw = git(root, "cat-file", "blob", object_id)
    return raw, {"blob": object_id, "sha256": sha256(raw),
                 "comparison": "bytes" if relative == SEED else "LF-normalized checkout text"}


def validate_commit(root, commit):
    require(read_git(root, "rev-parse", "--verify", commit + "^{commit}") == commit,
            f"Expected exact commit {commit}")
    return read_git(root, "rev-parse", "--verify", commit + "^{tree}")


def physical_bytes(path, *, binary):
    raw = checked_path(path).read_bytes()
    return raw if binary else raw.replace(b"\r\n", b"\n")


def write_json(path, value):
    with checked_path(path, expected_absent=True).open("x", encoding="utf-8", newline="\n") as output:
        json.dump(value, output, indent=2)
        output.write("\n")


def publish_completion(path, value):
    checked_path(path, expected_absent=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(12)}.tmp")
    pending = checked_path(temporary, expected_absent=True).open("x", encoding="utf-8", newline="\n")
    try:
        with pending:
            json.dump(value, pending, indent=2)
            pending.write("\n")
            pending.flush()
            os.fsync(pending.fileno())
        checked_path(path, expected_absent=True)
        checked_path(temporary)
        # Both operations publish the closed file atomically and refuse to replace an existing marker.
        if os.name == "nt":
            os.rename(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def method_sources(root, qa, mirror):
    result = {}
    for relative in METHOD:
        pinned, identity = blob(root, qa, relative)
        raw = physical_bytes(mirror / relative, binary=False)
        require(raw == pinned, f"Recorder input differs from pinned QA blob: {relative}")
        result[relative.as_posix()] = identity
    return result


def materialize(root, qa):
    validate_commit(root, qa)
    relative = PRIVATE_PATH / ("pinned-motion-" + qa)
    mirror = ignored_path(root, relative)
    checked_path(mirror, expected_absent=True)
    contents = {item: blob(root, qa, item)[0] for item in METHOD}
    mkdir_chain(root, mirror.parent)
    parent_id = directory_identity(mirror.parent)
    mirror.mkdir(mode=0o700)
    require(directory_identity(mirror.parent) == parent_id, "Materialization parent changed")
    mirror_id = directory_identity(mirror)
    for item, raw in contents.items():
        target = ignored_path(root, relative / item)
        mkdir_chain(root, target.parent)
        require(directory_identity(mirror) == mirror_id, "Materialization directory changed")
        with checked_path(target, expected_absent=True).open("xb") as output:
            output.write(raw)
    write_json(mirror / "materialized.json", {"qa": qa, "files": method_sources(root, qa, mirror)})
    print(mirror, flush=True)


def source_receipt(root, args, mirror):
    head = read_git(root, "rev-parse", "HEAD")
    tree = validate_commit(root, head)
    require((head, tree) == (args.expected_head, args.expected_tree), "Checkout commit or tree mismatch")
    require(not read_git(root, "status", "--porcelain=v1", "--untracked-files=all"),
            "Recording requires a clean checkout")
    require(not any(line[:1] != "H" for line in read_git(root, "ls-files", "-v").splitlines()),
            "Recording requires tracked files visible to git status")
    inputs = {}
    for relative in INPUTS:
        pinned, identity = blob(root, args.qa, relative)
        live, current_identity = blob(root, head, relative)
        require(current_identity == identity and live == pinned, f"Pinned app input changed: {relative}")
        require(physical_bytes(root / relative, binary=relative == SEED) == pinned,
                f"Working copy input differs from its Git blob: {relative}")
        inputs[relative.as_posix()] = identity
    files = method_sources(root, args.qa, mirror)
    method = sha256(json.dumps({"qa": args.qa, "files": files, "inputs": inputs},
                               sort_keys=True, separators=(",", ":")).encode())
    return {"head": head, "tree": tree, "control": CONTROL, "control_tree": CONTROL_TREE,
            "qa": args.qa, "qa_tree": validate_commit(root, args.qa), "method": method,
            "files": files, "inputs": inputs, "root": str(root), "app_source": str(root),
            "mode": args.mode, "mutation": args.mutation,
            "seed_sha256": inputs[SEED.as_posix()]["sha256"]}


def preflight(root, private, db):
    if os.name != "nt":
        for key in ("MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL"):
            require(key not in os.environ, f"Suppression variable is set: {key}")
        return {"ok": True, "paths": {"runtime": str(private), "database": str(db)}}
    result = subprocess.check_output(["pwsh", "-NoProfile", "-File", str(root / PREFLIGHT),
        "-ApprovedRoot", str(root), "-RuntimeRoot", str(private), "-DatabasePath", str(db)],
        cwd=root, text=True, encoding="utf-8")
    receipt = json.loads(result)
    require(receipt["ok"] and Path(receipt["paths"]["runtime"]) == private and
            Path(receipt["paths"]["database"]) == db, "Worktree preflight did not approve the run paths")
    return receipt


def allocate(root, mode, cleanup):
    run = ignored_path(root, PRIVATE_PATH / f"motion-{mode}-{secrets.token_hex(6)}")
    db, runtime = run_paths(run)
    backup = db.parent / "auto_backup"
    children = (runtime, db.parent, db, backup, runtime / "logs", run / "tmp", run / "seed.input.db")
    for path in (run, *children):
        checked_path(path, expected_absent=True)
    receipt = preflight(root, runtime.parent, db)
    mkdir_chain(root, run.parent)
    parent_id = directory_identity(run.parent)
    isolated = cleanup.enter_context(isolated_run(run, checkout=root))
    run_id = directory_identity(run)
    require(directory_identity(run.parent) == parent_id, "Run parent changed during allocation")
    for path in children:
        checked_path(path, expected_absent=True)
    write_json(run / "preflight.json", receipt)
    (run / "tmp").mkdir(mode=0o700)
    require(directory_identity(run) == run_id, "Run directory changed during allocation")
    return isolated, run, run_id, runtime, db, backup


def record(root, args, cleanup):
    validate_commit(root, args.qa)
    require(validate_commit(root, CONTROL) == CONTROL_TREE, "Control tree mismatch")
    subprocess.run(["git", "--no-optional-locks", "merge-base", "--is-ancestor", CONTROL, args.qa],
                   cwd=root, check=True)
    subprocess.run(["git", "--no-optional-locks", "merge-base", "--is-ancestor", CONTROL, "HEAD"],
                   cwd=root, check=True)
    require((args.mode in ("before", "red")) == (args.expected_head == CONTROL),
            "Only before and red use the exact #764 commit")
    require((args.mode == "mutation") == bool(args.mutation), "A named mutation is required only in mutation mode")
    require(args.mode == "before" or (args.reference and args.comparison),
            "This mode requires both qualified #764 control receipts")
    require(args.mode != "before" or not args.comparison, "Before mode produces the control comparison")
    mirror = ignored_path(root, PRIVATE_PATH / ("pinned-motion-" + args.qa))
    require(HERE == mirror / SCRIPT_PATH, "Run the pinned launcher from the ignored Git-blob mirror")
    source = source_receipt(root, args, mirror)
    reference = None
    before_motions = None
    reference_identity = None
    comparison = None
    if args.reference:
        settings = checked_path(args.reference)
        require(mirror.parent in settings.parents and settings.name == "settings.json",
                "Reference must be a private Motion settings receipt")
        first = json.loads(checked_path(settings.parent / "complete.json").read_text(encoding="utf-8"))
        reference = json.loads(settings.read_text(encoding="utf-8"))
        require(first["mode"] == "before" and first["verdict"] == "observation"
                and first["method"] == reference["method"] == source["method"]
                and first["head"] == CONTROL and first["tree"] == CONTROL_TREE,
                "Reference must come from a completed exact-control run of this method")
        reference_identity = json.loads(checked_path(settings.parent / "identity.json").read_text(encoding="utf-8"))
        require(reference_identity["method"] == source["method"] and Path(reference_identity["run"]) == settings.parent,
                "Reference identity does not match the pinned before run")
        if args.mode == "before":
            before_motions = json.loads(checked_path(settings.parent / "motions.json").read_text(encoding="utf-8"))
    if args.comparison:
        if args.reference is None or reference_identity is None:
            raise RuntimeError("Comparison requires an identified first control reference")
        compared = checked_path(args.comparison)
        require(mirror.parent in compared.parents and compared.name == "before-comparison.json"
                and compared.parent != args.reference.parent, "Comparison must come from a separate private control")
        second = json.loads(checked_path(compared.parent / "complete.json").read_text(encoding="utf-8"))
        comparison = json.loads(compared.read_text(encoding="utf-8"))
        second_identity = json.loads(checked_path(compared.parent / "identity.json").read_text(encoding="utf-8"))
        require(second["mode"] == "before" and second["verdict"] == "observation"
                and second["head"] == comparison["head"] == CONTROL
                and second["tree"] == comparison["tree"] == CONTROL_TREE
                and second["method"] == second_identity["method"] == comparison["method"] == source["method"]
                and Path(comparison["firstRun"]) == args.reference.parent
                and Path(comparison["secondRun"]) == Path(second_identity["run"]) == compared.parent
                and comparison["firstNonce"] == reference_identity["nonce"]
                and comparison["secondNonce"] == second_identity["nonce"]
                and comparison["firstNonce"] != comparison["secondNonce"]
                and comparison["equivalentEndpoints"], "Before comparison does not bind two equivalent control runs")
    isolated, run, run_id, runtime, db, backup = allocate(root, args.mode, cleanup)
    print(run, flush=True)
    write_json(run / "source.json", source)
    if reference:
        write_json(run / "settings-reference.json", reference)
    if before_motions:
        write_json(run / "motions-reference.json", before_motions)
        write_json(run / "before-reference-identity.json", reference_identity)
    if comparison:
        write_json(run / "control-comparison-reference.json", comparison)

    os.environ.update(DB_FILE=str(db), PW_DB_PATH=str(db), HT_RUNTIME_DIR=str(runtime),
                      TEST_ARTIFACTS_DIR=str(run), FLASK_USE_RELOADER="0",
                      FLASK_DEBUG="0", TESTING="0", PYTHONDONTWRITEBYTECODE="1",
                      TEMP=str(run / "tmp"), TMP=str(run / "tmp"), TMPDIR=str(run / "tmp"),
                      NODE_PATH=str(root / "node_modules"))
    os.environ.pop("NODE_OPTIONS", None)
    sys.dont_write_bytecode = True
    require(directory_identity(run) == run_id, "Run directory changed before seeding")
    for path in (runtime, db.parent, db, backup):
        checked_path(path, expected_absent=True)
    seed_copy = checked_path(run / "seed.input.db", expected_absent=True)
    seed_bytes = physical_bytes(root / SEED, binary=True)
    require(sha256(seed_bytes) == source["seed_sha256"], "Fixture changed before copying")
    with seed_copy.open("xb") as destination:
        destination.write(seed_bytes)
    with (run / "seed.log").open("x", encoding="utf-8") as log:
        subprocess.run([sys.executable, "-I", "-B", str(root / SEEDER), "--source",
                        str(seed_copy), "--output", str(db)], cwd=root, check=True, stdout=log, stderr=log)

    require(directory_identity(run) == run_id and checked_path(db).is_file(),
            "Run or fixture changed before app import")
    checked_path(backup, expected_absent=True)
    fixture = {key: source[key] for key in ("head", "tree", "method", "qa", "mode", "mutation", "seed_sha256")}
    fixture.update(group="step5-motion", root=str(root), app_source=str(root), run=str(run),
                   runtime=str(runtime), database=str(db), backup=str(backup), nonce=secrets.token_hex(16))
    write_json(run / "fixture.json", fixture)
    with run_server.serving([sys.executable, "-B", str(HERE / "launch.py"), "--serve-private", str(run)],
                            cwd=root) as server:
        base = server.port.url
        url = base + "/__ordinary_fixture"
        served = json.loads(checked_path(run / "identity.json").read_text(encoding="utf-8"))
        require({key: value for key, value in served.items() if key != "log_rows"} == {**fixture, "baseURL": base},
                "The server changed the identity of this run")

        def check_loopback():
            with build_opener(ProxyHandler({})).open(url, timeout=10) as response:
                require(response.geturl() == url and json.load(response) == served,
                        "Loopback runtime receipt mismatch")

        check_loopback()
        status = server.run_client(["node", str(HERE / "capture.cjs"), base, str(run),
                                    str(root), args.expected_head, args.expected_tree],
                                   dict(os.environ), cwd=root)
        check_loopback()
        require(source == source_receipt(root, args, mirror), "Source or harness changed during capture")
        require(directory_identity(run) == run_id and checked_path(db).is_file(),
                "Run path or fixture changed during capture")
        checked_path(backup)
        verdict = json.loads(checked_path(run / "verdict.json").read_text(encoding="utf-8"))
        validate_browser_verdict(status, verdict, source, fixture["nonce"])
    stop_if_refused(run)
    publish_completion(run / "complete.json", {"head": source["head"], "tree": source["tree"],
        "mode": args.mode, "method": source["method"], "mutation": args.mutation,
        "verdict": verdict["status"], "node_exit": status,
        "review_by_eye": "pending" if args.mode in ("before", "after") else None})
    isolated.passed = status == 0
    return status


def serve_private(run):
    """The server process that ``record()`` starts."""
    fixture = json.loads(checked_path(run / "fixture.json").read_text(encoding="utf-8"))
    root, backup = Path(fixture["root"]), Path(fixture["backup"])
    db, runtime = run_paths(run)
    require((fixture["run"], fixture["database"], fixture["runtime"]) == (str(run), str(db), str(runtime))
            and Path.cwd() == root, "Private fixture mismatch")
    protect_checkout(root)
    app = run_server.load_app(root, db, runtime).create_app()
    from utils.auto_backup import AUTO_BACKUP_DIRNAME
    from utils.workout_log import check_progression, get_workout_logs

    require(db.parent / AUTO_BACKUP_DIRNAME == backup, "Configured backup mismatch")
    log_rows = [{"id": str(row["id"]), "exercise": row["exercise"],
                 "badge": "Achieved" if check_progression(row) else "Pending"}
                for row in get_workout_logs()]
    require(len({row["id"] for row in log_rows}) == len(log_rows) >= 3
            and any(row["exercise"] == "Barbell Squat" for row in log_rows)
            and {row["badge"] for row in log_rows} == {"Achieved", "Pending"},
            "Pinned visual fixture did not produce populated Log progression witnesses")
    fixture.update(log_rows=log_rows, baseURL=run_server.served_url())

    @app.get("/__ordinary_fixture")
    def identify():
        return fixture, 200, {"Cache-Control": "no-store"}

    @app.after_request
    def identify_response(response):
        response.headers["X-Motion-Run"] = fixture["nonce"]
        return response

    write_json(run / "identity.json", fixture)
    run_server.serve(app, root, db, runtime)


def main():
    if sys.argv[1:2] == ["--serve-private"]:
        serve_private(Path(sys.argv[2]))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for name in ("materialize", "before", "red", "after", "mutation"):
        command = commands.add_parser(name)
        command.add_argument("--repo-root", type=Path, required=True)
        command.add_argument("--qa", type=oid, required=True)
        if name != "materialize":
            command.add_argument("--expected-head", type=oid, required=True)
            command.add_argument("--expected-tree", type=oid, required=True)
            command.add_argument("--reference", type=Path)
            command.add_argument("--comparison", type=Path)
            command.add_argument("--mutation", choices=MUTATIONS)
    args = parser.parse_args()
    root = approved_root(args.repo_root)
    if args.mode == "materialize":
        materialize(root, args.qa)
        return 0
    with ExitStack() as cleanup:
        return record(root, args, cleanup)


if __name__ == "__main__":
    try:
        exit_code = main()
    except Exception:
        traceback.print_exc()
        exit_code = 2
    sys.exit(exit_code)
