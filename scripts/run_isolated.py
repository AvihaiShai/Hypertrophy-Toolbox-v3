"""Give a command, a browser test session or its server an isolation run of its own.

    python scripts/run_isolated.py agent
    python scripts/run_isolated.py exec --seed functional -- <command>
    python scripts/run_isolated.py playwright -- e2e/smoke-navigation.spec.ts
    python scripts/run_isolated.py serve --seed functional        (started by Playwright)
    python scripts/run_isolated.py app --root . --seed probe      (started by a Node script)

``agent`` serves a fresh functional database on a reserved port. It prints a JSON
line once the app is verified. Close the browser and create the file ``stop`` in
the reported run folder to end the session and keep its evidence. With
``agent -- COMMAND ...``, the command owns the browser, inherits HT_PORT and
HT_RUN_ID and ends the session when it exits. Only a pass cleans up private data.

``exec`` creates a run, points ``DB_FILE`` and ``HT_RUNTIME_DIR`` into it, fills
the database if ``--seed`` is given, and runs one command. ``playwright`` creates
a run and starts Playwright, whose server then owns it. Both delete the run's
private data after a pass and keep everything after a failure, or with ``--keep``.

``serve`` is that server. It opens the port, seeds the run's database, starts the
app and owns the run for as long as it lives. It keeps the port until the test
session has ended, so that no other server can receive a request meant for this one.
A direct ``npx playwright test`` has nobody to clean up after it, so ``serve`` then
creates the run as well and it is always kept.

``app`` serves one checkout to a program that ``scripts/isolated-app.cjs`` helps.
It prints one JSON line when its own app answers. It stops when its standard
input closes, and cleans up only if that input was the line ``passed``.

A run never reuses a folder and nothing here deletes a folder it did not create.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_ROOT), str(REPO_ROOT / "scripts")]

from run_server import REQUESTER_ENV, START_SECONDS, ReservedPort, RunServer, Watched, stop  # noqa: E402
from utils import db_isolation  # noqa: E402
from utils.runtime_paths import user_data_root  # noqa: E402

RUNS = REPO_ROOT / "artifacts" / "isolation"
BROWSER_RUNS = REPO_ROOT / "artifacts" / "e2e"
SEEDERS = {
    "functional": REPO_ROOT / "e2e" / "scripts" / "prepare_e2e_db.py",
    "visual": REPO_ROOT / "e2e" / "scripts" / "prepare_visual_db.py",
}
PROBE_SEEDER = REPO_ROOT / "scripts" / "css_audit" / "i_seed_probe_db.py"
PERSONAL_NAMES = ("data/database.db", "data/auto_backup/", "logs/")
# Paths left over from the caller's shell would point outside the new run.
CALLER_PATHS = ("DB_FILE", "HT_RUNTIME_DIR", "PW_DB_PATH")


def server_command(source: Path) -> list[str]:
    return [sys.executable, str(REPO_ROOT / "scripts" / "run_server.py"), "--source", str(source)]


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


def seed_command(seed: str, environment: dict[str, str]) -> list[str]:
    return [sys.executable, str(SEEDERS[seed]), "--output", environment["DB_FILE"]]


def seed_database(seed: str, environment: dict[str, str]) -> int:
    return call(seed_command(seed, environment), environment)


def result(run: db_isolation.Run, code: int) -> int:
    """A refusal in any process of the run is a failure, even if nobody passed its exit code on."""
    return code or (db_isolation.REFUSED_EXIT_CODE if db_isolation.recorded_refusals(run.folder) else 0)


def resolve_command(command: list[str]) -> list[str]:
    """Bind the caller's executable before changing to the repository root."""
    executable = shutil.which(command[0])
    if not executable:
        raise SystemExit(f"Command not found: {command[0]}")
    # Resolving symlinks here could leave the caller's Python virtual environment.
    return [str(Path(executable).absolute()), *command[1:]]


def execute(command: list[str], *, folder: Path | None, keep: bool, seed: str | None = None) -> int:
    command = resolve_command(command)
    ticket = requested(folder, RUNS, "run-")
    run = ticket.run
    db_isolation.claim_run(run)
    print(f"Isolation run: {run.folder}", file=sys.stderr, flush=True)
    environment = {**os.environ, **run.environment(), **run_paths(run)}
    code = 1
    try:
        code = seed_database(seed, environment) if seed else 0
        code = code or call(command, environment)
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
    if os.environ.get("PW_REUSE_SERVER") == "1":
        # The reused server has a run already. playwright.config.ts gives this session a folder for its reports.
        return call(command, dict(os.environ))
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
    requester_pid, port_number = os.environ.get(REQUESTER_ENV), os.environ.get("HT_PORT")
    if not folder or not token or not requester_pid or not port_number:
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
    requester = Watched(int(requester_pid))
    with ReservedPort(int(port_number)) as port:
        code = seed_database(seed, environment)
        if code:
            return code
        with port.serving_for(requester.pid, server_command(REPO_ROOT), environment, REPO_ROOT) as app:
            server = RunServer(run, port, app)
            while True:
                # Ctrl+C reaches the test session too, which needs the port until it has ended.
                with contextlib.suppress(KeyboardInterrupt):
                    return watch_session(server, requester)


def watch_session(server: RunServer, requester: Watched) -> int:
    """Return once the test session has ended. Its server is never started a second time."""
    while requester.is_alive():
        if server.record is None and server.process.poll() is not None:
            return server.process.returncode or 1
        reason = server.lost()
        if reason:
            print(f"The run has failed: {reason}. Its port stays closed.", file=sys.stderr, flush=True)
            server.port.turn_away(requester.may_send_requests)
            return db_isolation.REFUSED_EXIT_CODE
        time.sleep(0.1)
    # Workers of a killed session can still finish a test, so the app refuses them for a while.
    db_isolation.end_run(server.run)
    while requester.may_send_requests():
        time.sleep(0.1)
    return 1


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
    app = where / "app.py"
    if top.returncode or Path(top.stdout.strip()).resolve() != where or not app.is_file():
        raise db_isolation.DatabaseIsolationError(f"--root is not a checkout of this application: {root}")
    if "def create_app(" not in app.read_text(encoding="utf-8"):
        raise db_isolation.DatabaseIsolationError(f"--root is too old to serve: its app.py has no create_app(): {root}")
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


def serve_app(root: Path, seed: str, requester_pid: int) -> int:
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
        with ReservedPort() as port:
            run_app(ticket.run, port, root, seed, requester, requester_pid)
        passed = b"".join(received).split(b"\n")[0].strip() == b"passed"
    except KeyboardInterrupt:
        pass
    finally:
        message = db_isolation.finish_run(ticket, passed=passed)
        db_isolation.release_run()
        with contextlib.suppress(OSError):
            os.write(2, f"{message}\n".encode())
    return result(ticket.run, 0)


def server_environment(run: db_isolation.Run, port: ReservedPort) -> dict[str, str]:
    return {
        **os.environ, **run.environment(), **run_paths(run),
        "HT_PORT": str(port.port), "FLASK_DEBUG": "0", "FLASK_USE_RELOADER": "0",
    }


def run_app(
    run: db_isolation.Run, port: ReservedPort, root: Path, seed: str, requester: threading.Thread, requester_pid: int,
) -> None:
    """Serve *root* until the requester's input closes."""
    environment = server_environment(run, port)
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

    with port.serving_for(requester_pid, server_command(source), environment, source) as app:
        server = RunServer(run, port, app)
        record = server.wait_until_ready(requester.is_alive)
        print(json.dumps({
            "url": port.url, "port": port.port, "pid": record["pid"], "run": str(run.folder), "runId": run.run_id,
            "database": str(database), "databaseSha256": digest,
        }), flush=True)
        while requester.is_alive():
            reason = server.lost()
            if reason:
                port.turn_away(requester.is_alive)
                raise SystemExit(f"The result is not used: {reason}")
            requester.join(0.2)


def agent_ticket() -> db_isolation.Ticket:
    """An agent starts a run here. It never joins a server or adopts paths from the shell."""
    # Browser channel selection is independent of the session. In particular,
    # never inherit PW_REUSE_SESSION, which redirects refusal records.
    for name in os.environ:
        if name in (db_isolation.ISOLATION_ENV, "HT_PW_CHANNEL"):
            continue
        if name == "DB_FILE" or name.startswith(("HT_", "PW_")):
            raise db_isolation.DatabaseIsolationError(f"Unset {name} before launching a fresh agent run.")
    if os.environ.setdefault(db_isolation.ISOLATION_ENV, "required") != "required":
        raise db_isolation.DatabaseIsolationError("HT_DB_ISOLATION must be 'required' or unset.")
    db_isolation.activate()
    folder = RUNS / f"agent-{uuid.uuid4().hex}"
    if folder.resolve() != folder:
        raise db_isolation.DatabaseIsolationError(f"Refusing a redirected agent run folder: {folder}")
    if sys.platform == "win32":
        preflight_agent(folder / db_isolation.PRIVATE_DIRNAME / "runtime")
    return db_isolation.create_run(folder)


def preflight_agent(runtime: Path) -> None:
    try:
        check = subprocess.run([
            "pwsh", "-NoProfile", "-NonInteractive", "-File",
            str(REPO_ROOT / "scripts" / "preflight-worktree-environment.ps1"),
            "-ApprovedRoot", str(REPO_ROOT), "-RuntimeRoot", str(runtime),
            "-DatabasePath", str(runtime / "data" / "database.db"),
        ], stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        report = json.loads(check.stdout) if not check.returncode else None
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise db_isolation.DatabaseIsolationError(f"Windows preflight with pwsh failed: {error}") from None
    if not isinstance(report, dict) or report.get("ok") is not True:
        raise db_isolation.DatabaseIsolationError(f"Windows preflight failed: {check.stdout}{check.stderr}")


def agent(command: list[str]) -> int:
    if command:
        command = resolve_command(command)
    ticket = agent_ticket()
    run = ticket.run
    db_isolation.claim_run(run)
    code = 1
    try:
        print(f"Isolation run: {run.folder}", file=sys.stderr, flush=True)
        with ReservedPort() as port:
            code = run_agent(run, port, command)
    except KeyboardInterrupt:
        code = 130
    finally:
        message = db_isolation.finish_run(ticket, passed=bool(command) and code == 0)
        db_isolation.release_run()
        print(message, file=sys.stderr, flush=True)
    return result(run, code)


def run_agent(run: db_isolation.Run, port: ReservedPort, command: list[str]) -> int:
    environment = server_environment(run, port)
    runtime = Path(environment["HT_RUNTIME_DIR"])
    database = runtime / "data" / "database.db"
    db_isolation.require_runtime(runtime, database=database, installation=REPO_ROOT)
    temp = runtime / "tmp"
    temp.mkdir(parents=True)
    environment.update(DB_FILE=str(database), TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    shutdown = run.folder / "stop"

    def starting() -> bool:
        if shutdown.exists():
            raise SystemExit("Agent launch stopped before the app was ready.")
        if not db_isolation.is_active(run) or db_isolation.recorded_refusals(run.folder):
            raise db_isolation.DatabaseIsolationError(f"Agent startup refused. Check the records in {run.folder}")
        return True

    # A stop request also works before readiness, including during a stalled seed.
    deadline = time.monotonic() + START_SECONDS
    seeder = subprocess.Popen(
        seed_command("functional", environment), cwd=REPO_ROOT, env=environment, stdin=subprocess.DEVNULL, stdout=2,
    )
    try:
        while seeder.poll() is None:
            starting()
            if time.monotonic() >= deadline:
                raise SystemExit("Seeding the agent database timed out.")
            time.sleep(0.1)
    finally:
        if seeder.poll() is None:
            stop(seeder)
    starting()
    if seeder.returncode or not database.is_file():
        raise SystemExit("The functional seed failed to prepare the agent database.")

    with port.serving_for(os.getpid(), server_command(REPO_ROOT), environment, REPO_ROOT) as app:
        server = RunServer(run, port, app)
        record = server.wait_until_ready(starting)
        if reason := server.lost():
            raise SystemExit(reason)
        starting()
        print(json.dumps({
            "url": port.url, "port": port.port, "pid": record["pid"], "ownerPid": os.getpid(),
            "run": str(run.folder), "runId": run.run_id, "database": str(database), "runtime": str(runtime),
        }), flush=True)
        if command:
            try:
                code = server.run_client(command, environment, cwd=REPO_ROOT, timeout=run.expires - time.time())
            except subprocess.TimeoutExpired:
                raise SystemExit("Agent command timed out at the end of its isolation run.") from None
            if not db_isolation.is_active(run):
                raise db_isolation.DatabaseIsolationError("The agent run ended before its command completed.")
            return code

        while True:
            reason = server.lost()
            if reason or not db_isolation.is_active(run) or db_isolation.recorded_refusals(run.folder):
                db_isolation.end_run(run)
                print(
                    f"The run has failed: {reason or 'isolation refused'}. Its port stays closed until stop.",
                    file=sys.stderr, flush=True,
                )
                break
            if shutdown.exists():
                return 0
            time.sleep(0.2)

    # The browser may still be sending requests. Keep rivals off this port until it is closed.
    port.turn_away(lambda: not shutdown.exists() and time.time() < run.expires)
    return db_isolation.REFUSED_EXIT_CODE


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("agent", help="serve a verified private app until stopped or a command exits").add_argument(
        "arguments", nargs=argparse.REMAINDER,
    )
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
    app.add_argument("--requester", type=int, default=os.getpid(), help="the process that uses the app")
    args = parser.parse_args(argv)
    if args.mode == "serve":
        return serve(args.seed)
    if args.mode == "app":
        return serve_app(args.root, args.seed, args.requester)
    arguments = args.arguments[1:] if args.arguments[:1] == ["--"] else args.arguments
    if args.mode == "agent":
        if args.arguments and (args.arguments[0] != "--" or not arguments):
            parser.error("use agent alone or agent -- COMMAND ...")
        return agent(arguments)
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
