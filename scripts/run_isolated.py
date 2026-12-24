"""Give a command, a browser test session or its server an isolation run of its own.

    python scripts/run_isolated.py exec --seed functional -- .venv/Scripts/python.exe app.py
    python scripts/run_isolated.py playwright -- e2e/smoke-navigation.spec.ts
    python scripts/run_isolated.py serve --seed functional        (started by Playwright)
    python scripts/run_isolated.py app --root . --seed probe      (started by a Node script)

``exec`` creates a run, points ``DB_FILE`` and ``HT_RUNTIME_DIR`` into it, fills
the database if ``--seed`` is given, and runs one command. ``playwright`` creates
a run and starts Playwright, whose server then owns it. Both delete the run's
private data after a pass and keep everything after a failure, or with ``--keep``.

``serve`` is that server. It seeds the run's database, starts the app and owns
the run for as long as it lives. A direct ``npx playwright test`` has nobody to
clean up after it, so ``serve`` then creates the run as well and it is always kept.

``app`` serves one checkout to a program that ``scripts/isolated-app.cjs`` helps.
It prints one JSON line when its own app answers. It stops when its standard
input closes, and cleans up only if that input was the line ``passed``.

A run never reuses a folder and nothing here deletes a folder it did not create.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import IO

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from utils import db_isolation  # noqa: E402
from utils.runtime_paths import user_data_root  # noqa: E402

RUNS = REPO_ROOT / "artifacts" / "isolation"
BROWSER_RUNS = REPO_ROOT / "artifacts" / "e2e"
SEEDERS = {
    "functional": REPO_ROOT / "e2e" / "scripts" / "prepare_e2e_db.py",
    "visual": REPO_ROOT / "e2e" / "scripts" / "prepare_visual_db.py",
}
PROBE_SEEDER = REPO_ROOT / "scripts" / "css_audit" / "i_seed_probe_db.py"
APP_START_SECONDS = 120
PERSONAL_NAMES = ("data/database.db", "data/auto_backup/", "logs/")
# Runs app.py until the owner closes the app's input, or was killed, which closes it too.
APP_OF_OWNER = """
import os, runpy, sys, threading
owner = os.dup(0)
os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
threading.Thread(target=lambda: (os.read(owner, 1), os._exit(1)), daemon=True).start()
del sys.argv[0]
sys.path[0] = os.path.dirname(sys.argv[0])
runpy.run_path(sys.argv[0], run_name="__main__")
"""
# Paths left over from the caller's shell would point outside the new run.
CALLER_PATHS = ("DB_FILE", "HT_RUNTIME_DIR", "PW_DB_PATH")


def run_paths(run: db_isolation.Run) -> dict[str, str]:
    return {
        "DB_FILE": str(run.private / "data" / "database.db"),
        "HT_RUNTIME_DIR": str(run.private / "runtime"),
    }


def call(command: Sequence[str], environment: dict[str, str]) -> int:
    """Run *command* to its end. Ctrl+C reaches it directly, so only wait for it."""
    process = subprocess.Popen(command, cwd=REPO_ROOT, env=environment)
    interrupted = False
    while True:
        try:
            code = process.wait()
            return code or (130 if interrupted else 0)
        except KeyboardInterrupt:
            interrupted = True


def requested(folder: Path | None, parent: Path, prefix: str) -> db_isolation.Ticket:
    if folder is not None:
        return db_isolation.create_run(folder)
    return db_isolation.create_run(parent=parent, prefix=prefix)


def seed_database(seed: str, environment: dict[str, str]) -> int:
    return call([sys.executable, str(SEEDERS[seed]), "--output", environment["DB_FILE"]], environment)


def result(run: db_isolation.Run, code: int) -> int:
    """A refusal in any process of the run is a failure, even if nobody passed its exit code on."""
    return code or (db_isolation.REFUSED_EXIT_CODE if db_isolation.recorded_refusals(run.folder) else 0)


def execute(command: list[str], *, folder: Path | None, keep: bool, seed: str | None = None) -> int:
    ticket = requested(folder, RUNS, "run-")
    run = ticket.run
    db_isolation.claim_run(run)
    print(f"Isolation run: {run.folder}", file=sys.stderr, flush=True)
    resolved = shutil.which(command[0]) or command[0]
    environment = {**os.environ, **run.environment(), **run_paths(run)}
    code = 1
    try:
        code = seed_database(seed, environment) if seed else 0
        code = code or call([resolved, *command[1:]], environment)
    finally:
        print(db_isolation.finish_run(ticket, passed=code == 0, keep=keep), file=sys.stderr, flush=True)
        db_isolation.release_run()
    return result(run, code)


def only_lists_tests(node: str, arguments: list[str]) -> bool:
    """Ask Playwright's own parser, because "--list" can also be a search text or a file name."""
    if "--list" not in arguments:
        return False
    answer = subprocess.run(
        [node, str(REPO_ROOT / "scripts" / "playwright-run.cjs"), *arguments],
        cwd=REPO_ROOT, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
    )
    if answer.returncode or answer.stdout.strip() not in ("true", "false"):
        raise SystemExit(f"Playwright's arguments could not be read, so nothing was started.\n{answer.stderr}")
    return answer.stdout.strip() == "true"


def request_playwright(arguments: list[str], *, folder: Path | None, keep: bool) -> int:
    node, cli = shutil.which("node"), REPO_ROOT / "node_modules" / "@playwright" / "test" / "cli.js"
    if node is None or not cli.is_file():
        raise SystemExit("Playwright is not installed. Run 'npm ci' first.")
    # Not through npx: on Windows that is a batch file, which rereads characters such as | in --grep.
    command = [node, str(cli), "test", *arguments]
    if only_lists_tests(node, arguments):
        return call(command, dict(os.environ))
    if os.environ.get("PW_DB_PATH"):
        raise SystemExit(
            "Unset PW_DB_PATH: this runner already gives every group of specs a new database of its own. "
            "Use it only with a direct 'npx playwright test'."
        )
    ticket = requested(folder, BROWSER_RUNS, "run-")
    environment = {key: value for key, value in os.environ.items() if key not in CALLER_PATHS}
    code = 1
    try:
        code = call(command, {**environment, **ticket.run.environment()})
    finally:
        print(db_isolation.finish_run(ticket, passed=code == 0, keep=keep), flush=True)
    return result(ticket.run, code)


def serve(seed: str) -> int:
    folder, token = os.environ.get(db_isolation.RUN_ENV), os.environ.get(db_isolation.TOKEN_ENV)
    if not folder or not token:
        raise SystemExit("serve takes its run from playwright.config.ts and cannot be started by hand")
    os.environ[db_isolation.ISOLATION_ENV] = "required"
    if Path(folder).exists():
        run = db_isolation.load_run(folder, token)
    else:
        # A direct npx run. The cleanup key is dropped here, so nobody can delete this run.
        run = db_isolation.create_run(folder, token=token).run
        print(f"Isolation run, always kept: {run.folder}", file=sys.stderr, flush=True)
    db_isolation.claim_run(run)

    environment = dict(os.environ)
    db_isolation.require_runtime(
        Path(environment["HT_RUNTIME_DIR"]), database=environment["DB_FILE"], installation=REPO_ROOT,
    )
    return seed_database(seed, environment) or call([sys.executable, str(REPO_ROOT / "app.py")], environment)


def servable(root: Path) -> Path:
    """The checkout at *root*, or a refusal before anything is created."""
    names = {Path(os.path.abspath(root)), Path(os.path.realpath(root))}
    for owner in (REPO_ROOT, user_data_root()):
        for personal in (owner / "data", owner / "logs"):
            if any(personal == name or personal in name.parents for name in names):
                raise db_isolation.DatabaseIsolationError(f"--root is inside application data: {root}")
    where = Path(os.path.realpath(root))
    if where == REPO_ROOT:
        return where
    top = subprocess.run(
        ["git", "-C", str(where), "rev-parse", "--show-toplevel"],
        stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
    )
    config = where / "utils" / "config.py"
    if top.returncode or Path(top.stdout.strip()).resolve() != where or not config.is_file():
        raise db_isolation.DatabaseIsolationError(f"--root is not a checkout of this application: {root}")
    if "HT_PORT" not in config.read_text(encoding="utf-8"):
        raise db_isolation.DatabaseIsolationError(
            f"--root is too old to serve: it ignores HT_PORT and would always use port 5000: {root}"
        )
    return where


def copy_source(root: Path, target: Path) -> None:
    """Copy the tracked files as they are in the working tree, without anything personal."""
    # On Windows a child that inherits the requester's pipe hangs while a thread reads it.
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], stdin=subprocess.DEVNULL, capture_output=True, check=True,
    )
    for name in listed.stdout.decode("utf-8").split("\0"):
        source = root / name
        if name.lower().startswith(PERSONAL_NAMES) or source.is_symlink() or not source.is_file():
            continue
        copy = target / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, copy)


def free_port() -> int:
    while True:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        if port != 5000:
            return port


def relay(stream: IO[bytes], token: bytes, seen: threading.Event) -> None:
    """Pass the app's stderr on, even when nobody reads it, and look for *token* in it."""
    for line in stream:
        if token in line:
            seen.set()
        with contextlib.suppress(OSError):
            os.write(2, line)


def wait_until_own(
    app: subprocess.Popen[bytes], port: int, token: str, seen: threading.Event, requester: threading.Thread,
) -> None:
    """Return once this very app answered, which its own access log proves."""
    deadline = time.monotonic() + APP_START_SECONDS
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise SystemExit(f"app.py stopped with code {app.returncode} before it answered")
        if not requester.is_alive():
            raise SystemExit("The program that asked for the app stopped waiting for it")
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("GET", f"/?isolated_app={token}")
            connection.getresponse()
        except (OSError, http.client.HTTPException):
            time.sleep(0.2)
            continue
        finally:
            connection.close()
        if seen.wait(5):
            return
        raise SystemExit(f"Another program answers on port {port}, so the app is not used")
    raise SystemExit(f"app.py did not answer within {APP_START_SECONDS} seconds")


def serve_app(root: Path, seed: str) -> int:
    # The rules apply to these tools even when the owner starts them.
    os.environ[db_isolation.ISOLATION_ENV] = "required"
    db_isolation.activate()
    root = servable(root)
    ticket = requested(None, RUNS, "run-")
    db_isolation.claim_run(ticket.run)

    received: list[bytes] = []

    def read_requester() -> None:
        while chunk := os.read(0, 1024):
            received.append(chunk)

    requester = threading.Thread(target=read_requester, daemon=True)
    requester.start()
    passed = False
    try:
        run_app(ticket.run, root, seed, requester)
        passed = b"".join(received).split(b"\n")[0].strip() == b"passed"
    except KeyboardInterrupt:
        pass
    finally:
        message = db_isolation.finish_run(ticket, passed=passed)
        db_isolation.release_run()
        with contextlib.suppress(OSError):
            os.write(2, f"{message}\n".encode())
    return result(ticket.run, 0)


def run_app(run: db_isolation.Run, root: Path, seed: str, requester: threading.Thread) -> None:
    """Serve *root* until the requester's input closes."""
    port, token, seen = free_port(), secrets.token_hex(16), threading.Event()
    environment = {
        **os.environ, **run.environment(), **run_paths(run),
        "HT_PORT": str(port), "FLASK_DEBUG": "0", "FLASK_USE_RELOADER": "0",
    }
    source = root
    if root != REPO_ROOT:
        source = run.private / "source"
        copy_source(root, source)
    database = Path(environment["DB_FILE"])
    database.parent.mkdir()
    digest = None
    if seed == "probe":
        subprocess.run(
            [sys.executable, str(PROBE_SEEDER), "--out", str(database)],
            cwd=REPO_ROOT, env=environment, stdin=subprocess.DEVNULL, stdout=2, check=True,
        )
        digest = hashlib.sha256(database.read_bytes()).hexdigest()

    app = subprocess.Popen(
        [sys.executable, "-c", APP_OF_OWNER, str(source / "app.py")], cwd=source, env=environment,
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    assert app.stderr is not None
    output = threading.Thread(target=relay, args=(app.stderr, token.encode(), seen), daemon=True)
    output.start()
    try:
        wait_until_own(app, port, token, seen, requester)
        print(json.dumps({
            "url": f"http://127.0.0.1:{port}", "port": port, "pid": app.pid, "run": str(run.folder),
            "database": str(database), "databaseSha256": digest,
        }), flush=True)
        while requester.is_alive():
            if app.poll() is not None:
                raise SystemExit(f"app.py stopped by itself with code {app.returncode}")
            requester.join(0.2)
    finally:
        app.terminate()
        try:
            app.wait(10)
        except subprocess.TimeoutExpired:
            app.kill()
            app.wait()
        output.join(10)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name, purpose in (("exec", "run one command"), ("playwright", "run Playwright")):
        mode = modes.add_parser(name, help=purpose)
        mode.add_argument("--keep", action="store_true", help="keep the private data after a pass too")
        mode.add_argument("--folder", type=Path, help="the run's folder; it must not exist yet")
        if name == "exec":
            mode.add_argument("--seed", choices=sorted(SEEDERS), help="fill the run's database first")
        mode.add_argument("arguments", nargs=argparse.REMAINDER)
    modes.add_parser("serve", help="the server of a browser test session").add_argument(
        "--seed", choices=sorted(SEEDERS), required=True,
    )
    app = modes.add_parser("app", help="one checkout for a Node script")
    app.add_argument("--root", type=Path, default=REPO_ROOT)
    app.add_argument("--seed", choices=("empty", "probe"), required=True)
    args = parser.parse_args(argv)
    if args.mode == "serve":
        return serve(args.seed)
    if args.mode == "app":
        return serve_app(args.root, args.seed)
    arguments = args.arguments[1:] if args.arguments[:1] == ["--"] else args.arguments
    if args.mode == "playwright":
        return request_playwright(arguments, folder=args.folder, keep=args.keep)
    if not arguments:
        parser.error("exec needs a command after --")
    return execute(arguments, folder=args.folder, keep=args.keep, seed=args.seed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except db_isolation.DatabaseIsolationError as error:
        print(error, file=sys.stderr)
        sys.exit(db_isolation.REFUSED_EXIT_CODE)
