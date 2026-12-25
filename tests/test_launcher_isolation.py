"""Every launcher owns an isolation run, hands it to its children and follows the retention rules (#1031).

Each launcher runs here with a stand-in checkout. Its Git, preflight, seeder and
browser processes are stand-ins too, so no browser starts. What stays real is the
guard and the launcher's own code, including the part for its server process.
``test_run_server.py`` tests the real server processes and the reserved port.
"""
from __future__ import annotations

from collections.abc import Iterator
import contextlib
import dataclasses
from datetime import datetime, timezone
import functools
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import inspect
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace
from typing import Any, Callable
import venv
import zipfile

from flask import Flask
import pytest
from werkzeug.serving import make_server

from e2e.scripts import run_frame_check as frame
from scripts import collect_k62 as k62
from scripts import evaluate_routine_review as evaluate
from scripts import launcher_isolation
from scripts import smoke_packaged_app as smoke
from tests.isolation_support import copy_from_checkout, copy_server, free_port, run_server, tree
from utils import db_isolation

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 40
STAMP = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
DATABASE, RUNTIME = Path("private/data/database.db"), Path("private/runtime")


def _load(name: str, path: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


contrast = _load("launcher_contrast", "e2e/scripts/contrast/run-contrast.py")
matrix = _load("launcher_matrix", "e2e/scripts/integrated_review/matrix-preparation/run-matrix.py")
motion = _load("launcher_motion", "e2e/scripts/motion/launch.py")


class Commands:
    """Replaces ``subprocess`` in one launcher. *final* recognizes the child that does the work."""

    def __init__(
        self, outcome: str, final: Callable[[list[str]], bool],
        sources: tuple[str, ...] = (), report: Callable[[Path], object] = lambda folder: None,
    ) -> None:
        self.outcome, self.final, self.sources, self.report = outcome, final, sources, report
        self.environments: list[dict[str, str]] = []
        self.folder: Path | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(subprocess, name)

    def _start(self, command: list[Any], env: dict[str, str] | None) -> int:
        words = [str(word) for word in command]
        if words[0] == "git":
            if "archive" in words:
                with zipfile.ZipFile(words[words.index("-o") + 1], "w") as archive:
                    for name in self.sources:
                        archive.writestr(name, name)
            return 0
        environment = dict(os.environ if env is None else env)
        self.environments.append(environment)
        if "--output" in words:
            database = Path(words[words.index("--output") + 1])
            database.parent.mkdir(parents=True, exist_ok=True)
            database.write_bytes(b"seeded")
        return self._work(environment) if self.final(words) else 0

    def _work(self, environment: dict[str, str]) -> int:
        folder = self.folder = Path(environment["HT_ISOLATION_RUN"])
        run = db_isolation.load_run(folder, environment["HT_ISOLATION_TOKEN"])
        assert db_isolation.is_active(run), "the run has no living owner while its server works"
        runtime = Path(environment["HT_RUNTIME_DIR"])
        for path in (Path(environment.get("DB_FILE", runtime / "data" / "database.db")), runtime / "logs" / "app.log"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"private work")
        if self.outcome == "ctrl-c":
            raise KeyboardInterrupt
        if self.outcome == "refusal":
            # The worst case: the child swallows the refusal and reports success.
            subprocess.run([sys.executable, "-c", (
                "import os, sys\n"
                "from utils import db_isolation as iso\n"
                "try: iso.require_database(sys.argv[1])\n"
                "except iso.DatabaseIsolationError: os._exit(0)\n"
                "os._exit(1)\n"
            ), str(folder.parent / "elsewhere.db")], cwd=ROOT, env=environment, check=True)
        self.report(folder)
        if self.outcome == "timeout":
            raise subprocess.TimeoutExpired("the browser script", 1200)
        return int(self.outcome == "failure")

    def serve_here(self, monkeypatch: pytest.MonkeyPatch, launcher: Any) -> None:
        """Run the server code of *launcher* in this process, exactly as its server process would run it."""
        monkeypatch.setattr(launcher, "subprocess", self)
        monkeypatch.setattr(run_server, "serving", functools.partial(self._serving, launcher))

    @contextlib.contextmanager
    def _serving(
        self, launcher: Any, command: list[str], environment: dict[str, str] | None = None, *, cwd: Path, **_: Any,
    ) -> Iterator[Any]:
        environment = dict(os.environ if environment is None else environment)
        self.environments.append(environment)
        served: list[Any] = []

        def serve(application: Any, source: Path, database: Path, runtime: Path) -> None:
            assert source == cwd
            assert (database, runtime) == launcher_isolation.run_paths(Path(environment["HT_ISOLATION_RUN"]))
            served.append(make_server("127.0.0.1", 0, application, threaded=True, fd=port.socket.fileno()))

        with run_server.ReservedPort() as port:
            with pytest.MonkeyPatch.context() as patch:
                owner = {
                    "HT_PORT": str(port.port), run_server.SOCKET_ENV: str(port.socket.fileno()),
                    run_server.REQUESTER_ENV: str(os.getpid()),
                }
                for name, value in {**environment, **owner}.items():
                    patch.setenv(name, value)
                script = next(index for index, word in enumerate(command) if word.endswith(".py"))
                patch.setattr(sys, "argv", command[script:])
                patch.chdir(cwd)
                patch.setattr(run_server, "serve", serve)
                _application(patch, cwd)
                launcher.main()
            thread = threading.Thread(target=served[0].serve_forever)
            thread.start()
            try:
                yield SimpleNamespace(port=port, run_client=self._run_client)
            finally:
                served[0].shutdown()
                thread.join()

    def _run_client(self, command: list[str], environment: dict[str, str], **_: Any) -> int:
        return self._start(command, environment)

    def run(self, command: list[Any], *, env: dict[str, str] | None = None, check: bool = False, **_: Any) -> Any:
        code = self._start(command, env)
        if check and code:
            raise subprocess.CalledProcessError(code, command)
        return subprocess.CompletedProcess(command, code, "", "")

    def Popen(self, command: list[Any], *, env: dict[str, str], cwd: str) -> Any:
        installation = Path(cwd).relative_to(env["HT_ISOLATION_RUN"])
        assert installation.parts[0] == "private", "the installation copy is outside the private data"
        return SimpleNamespace(returncode=self._start(command, env))

    def check_output(self, command: list[Any], **_: Any) -> str:
        """The preflight."""
        assert command[0] == "pwsh"
        paths = {"runtime": str(command[command.index("-RuntimeRoot") + 1]),
                 "database": str(command[command.index("-DatabasePath") + 1])}
        assert Path(paths["database"]).is_relative_to(paths["runtime"])
        return json.dumps({"ok": True, "paths": paths})


def _write(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)


def _application(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    """A stand-in for the application in *root* that a launcher's server process imports."""
    runtime = Path(os.environ["HT_RUNTIME_DIR"])
    utils, app = ModuleType("utils"), ModuleType("app")
    app.__file__ = str(root / "app.py")
    contents: dict[str, dict[str, Any]] = {
        "config": {"DB_FILE": os.environ["DB_FILE"]},
        "runtime_paths": {"runtime_root": lambda: runtime, "runtime_data_dir": lambda: runtime / "data",
                          "installation_root": lambda: root},
        "fatigue_data": {"compute_period_window": None},
        "auto_backup": {"AUTO_BACKUP_DIRNAME": "auto_backup"},
        "runtime_init": {"init_runtime": lambda: None},
        "workout_log": {
            "get_workout_logs": lambda: [{"id": n, "exercise": "Barbell Squat"} for n in range(3)],
            "check_progression": lambda row: row["id"] > 0,
        },
    }
    for name, members in contents.items():
        module = ModuleType(f"utils.{name}")
        module.__file__ = str(root / "utils" / f"{name}.py")
        vars(module).update(members)
        setattr(utils, name, module)
        monkeypatch.setitem(sys.modules, module.__name__, module)
    vars(app)["create_app"] = lambda: Flask("standin", root_path=str(root))
    monkeypatch.setitem(sys.modules, "utils", utils)
    monkeypatch.setitem(sys.modules, "app", app)
    # The server looks for these files before it imports them.
    for name in ("app.py", "utils/config.py", "utils/runtime_paths.py", "utils/runtime_init.py"):
        if not (root / name).exists():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).touch()


Launch = Callable[[], int | None]


def _browser(words: list[str]) -> bool:
    """Recognizes the browser script. The launcher starts it last, next to its server process."""
    return words[0] == "node"


def start_frame(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    commands = Commands(outcome, _browser)
    commands.serve_here(monkeypatch, frame)
    monkeypatch.setattr(frame, "REPO", root)
    monkeypatch.setitem(
        frame.ROUTES, "workout_plan", dataclasses.replace(frame.ROUTES["workout_plan"], seed=None),
    )
    return commands, lambda: frame.main(["--route", "workout_plan"])


def start_contrast(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    sources = (contrast.SEED.as_posix(), contrast.SEEDER.as_posix(), "static/css/components.css", "package-lock.json")
    commands = Commands(outcome, _browser, sources)
    commands.serve_here(monkeypatch, contrast)
    _write(root, "package-lock.json", "node_modules/@playwright/test/package.json")
    monkeypatch.setattr(contrast, "ROOT", root)
    monkeypatch.setattr(contrast, "OUTPUT", root / contrast.OUTPUT.relative_to(ROOT))
    monkeypatch.setattr(contrast, "pinned", lambda oid: oid)
    monkeypatch.setattr(contrast, "git", lambda *args: "")
    monkeypatch.setattr(sys, "argv", ["run-contrast.py", "--incoming", contrast.HOME_SQUASH])
    return commands, contrast.main


def start_matrix(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    sources = (matrix.SEED, matrix.SEEDER, "package-lock.json", "e2e/scripts/run_frame_check.py")
    commands = Commands(outcome, _browser, sources)
    commands.serve_here(monkeypatch, matrix)
    # The archived launcher whose two seed steps the matrix borrows.
    seeds = ModuleType("run_frame_check")
    vars(seeds).update(
        seed_workout_log=lambda run, database, source: _write(run, "fixture.json"),
        seed_backup_preview=lambda run, database, source: None,
    )
    monkeypatch.setitem(sys.modules, "run_frame_check", seeds)
    review = root / "artifacts/design-736/step5-review"
    here = review / f"matrix-preparation-{matrix.digest(Path(matrix.__file__))[:12]}"
    _write(root, "package-lock.json", "node_modules/@playwright/test/package.json")
    _write(here, *(f"{name}.cjs" for name in ("matrix", "routes", "glyphs", "witnesses", "source-audit")),
           "run-matrix.py")
    _write(review.parent, "ordinary-browser.cjs")
    monkeypatch.setattr(matrix, "ROOT", root)
    monkeypatch.setattr(matrix, "HERE", here)
    monkeypatch.setattr(matrix, "exact_commit", lambda value: value)
    monkeypatch.setattr(sys, "argv", [
        "run-matrix.py", "--head", REVISION, "--home-squash", REVISION, "--role", "incoming",
    ])
    return commands, matrix.main


def start_motion(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    source = {"mode": "before", "method": "method", "qa": REVISION, "head": motion.CONTROL,
              "tree": motion.CONTROL_TREE, "mutation": None,
              "seed_sha256": motion.sha256(motion.SEED.as_posix().encode())}

    def report(folder: Path) -> None:
        (folder / "private/data/auto_backup").mkdir()
        nonce = json.loads((folder / "identity.json").read_text())["nonce"]
        (folder / "verdict.json").write_text(json.dumps({
            **source, "nonce": nonce, "status": "observation", "exitCode": 0, "browserClosed": True,
        }))

    commands = Commands(outcome, _browser, report=report)
    commands.serve_here(monkeypatch, motion)
    _write(root, motion.SEED.as_posix())
    # Motion points its guard at the checkout, and this process goes on using that guard.
    guard = sys.modules["launcher_isolation"].guard()
    monkeypatch.setattr(guard, "__file__", guard.__file__)
    monkeypatch.setattr(motion, "HERE", root / motion.PRIVATE_PATH / f"pinned-motion-{REVISION}" / motion.SCRIPT_PATH)
    monkeypatch.setattr(motion, "approved_root", lambda value: value)
    monkeypatch.setattr(motion, "validate_commit", lambda root, commit: motion.CONTROL_TREE)
    monkeypatch.setattr(motion, "source_receipt", lambda *args: dict(source))
    monkeypatch.setattr(sys, "argv", [
        "launch.py", "before", "--repo-root", str(root), "--qa", REVISION,
        "--expected-head", motion.CONTROL, "--expected-tree", motion.CONTROL_TREE,
    ])
    return commands, motion.main


def start_k62(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    raw = {name: {} for name in ("readiness", "settings", "browser", "node", "counts", "routes")}
    commands = Commands(
        outcome, _browser, report=lambda folder: (folder / "raw.json").write_text(json.dumps(raw)),
    )
    commands.serve_here(monkeypatch, k62)

    def prepare_source(repo: Path, revision: str, run: Path) -> tuple[Path, dict[str, str]]:
        _write(run / "source", k62.SEED, k62.SEEDER)
        return run / "source", {"revision": revision}

    _write(root, "expected/seed", "expected/seeder")
    (root / "expected/seed").write_text(k62.SEED)
    (root / "expected/seeder").write_text(k62.SEEDER)
    monkeypatch.setattr(k62, "SEED_HASHES", {
        "seed_sha256": k62.digest(root / "expected/seed"), "seeder_sha256": k62.digest(root / "expected/seeder"),
    })
    monkeypatch.setattr(k62, "select_revision", lambda repo, args: REVISION)
    monkeypatch.setattr(k62, "prepare_source", prepare_source)
    monkeypatch.setattr(k62, "validate_measurement", lambda report: None)
    return commands, lambda: k62.collect(root, SimpleNamespace(mode="historical"))


def start_evaluate(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    commands = Commands(outcome, lambda words: "--output" in words)

    class Seeded(Exception):
        pass

    def seeded(*args: object) -> None:
        raise Seeded

    def build(target: Path, repo_root: Path, source: Path) -> None:
        """Only the E2E catalog has a child process, so this is where a child gets its environment."""
        assert Path(os.environ["DB_FILE"]) == target
        with pytest.raises(Seeded):
            evaluate.build_e2e_scratch_catalog(target.with_name("e2e.db"), repo_root)

    monkeypatch.setattr(evaluate, "REPO_ROOT", root)
    monkeypatch.setattr(evaluate, "subprocess", commands)
    monkeypatch.setattr(evaluate, "build_scratch_catalog", build)
    monkeypatch.setattr(evaluate, "_assign_db_file", seeded)
    monkeypatch.setattr(evaluate, "_catalog_rows", lambda repo_root: {})
    # Two launches need two timestamps.
    now = iter(STAMP.replace(second=second) for second in range(60))
    monkeypatch.setattr(evaluate, "datetime", SimpleNamespace(now=lambda zone: next(now)))
    return commands, lambda: evaluate.main(["list-family", "squat", "none", "none"])


def start_smoke(monkeypatch: pytest.MonkeyPatch, root: Path, outcome: str) -> tuple[Commands, Launch]:
    commands = Commands(outcome, lambda words: words[-1] == "app.pyc")
    _write(root, "dist/App/_internal/app.pyc")

    def serve(work_dir: Path, mode: str, python: Path | None, port: int, runtime: Path) -> None:
        if smoke._launch(work_dir, mode, python, runtime, port).returncode:
            raise smoke.SmokeError("the child failed")

    monkeypatch.setattr(smoke, "subprocess", commands)
    monkeypatch.setattr(smoke, "inspect_distribution", lambda *args: None)
    monkeypatch.setattr(smoke, "serve_and_check", serve)
    monkeypatch.setattr(smoke, "check_upgrade_migration", serve)
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    monkeypatch.setattr(sys, "argv", ["smoke_packaged_app.py", "--mode", "payload", "--dist", str(root / "dist/App")])
    return commands, smoke.main


LAUNCHERS = {
    "frame": start_frame, "contrast": start_contrast, "matrix": start_matrix, "motion": start_motion,
    "k62": start_k62, "evaluate": start_evaluate, "smoke": start_smoke,
}


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in checkout, started from a shell that still names other databases."""
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    for name in launcher_isolation.CALLER_PATHS:
        monkeypatch.setenv(name, str(tmp_path / "caller" / name))
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", sys.dont_write_bytecode)
    monkeypatch.chdir(checkout)
    return checkout


def _launch(launch: Launch) -> int:
    """The exit code the launcher ends with, however it reports a failure."""
    before = dict(os.environ)
    try:
        code = launch() or 0
    except KeyboardInterrupt:
        code = 130
    except (SystemExit, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        given = error.code if isinstance(error, SystemExit) else None
        code = given if isinstance(given, int) else 1
        assert str(error)
    assert dict(os.environ) == before
    return code


@pytest.mark.parametrize("name", LAUNCHERS)
def test_children_get_the_run_and_a_pass_deletes_only_the_private_data(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str,
) -> None:
    commands, launch = LAUNCHERS[name](monkeypatch, root, "pass")

    assert _launch(launch) == 0

    folder = commands.folder
    assert folder is not None and folder.is_relative_to(root)
    for environment in commands.environments:
        assert environment["HT_DB_ISOLATION"] == "required"
        assert Path(environment["HT_ISOLATION_RUN"]) == folder
        run = db_isolation.load_run(folder, environment["HT_ISOLATION_TOKEN"])
        # The browser scripts send this one in every request.
        assert environment["HT_RUN_ID"] == run.run_id
        assert Path(environment["HT_RUNTIME_DIR"]).is_relative_to(folder / "private")
        for variable in ("DB_FILE", "PW_DB_PATH"):
            assert Path(environment.get(variable, folder / DATABASE)).is_relative_to(folder / "private")
        assert not [key for key, value in environment.items() if str(tmp_path / "caller") in value]
    last = commands.environments[-1]
    if name == "smoke":
        assert not any("DB_FILE" in environment for environment in commands.environments)
        assert (folder / "logs/runtime-upgrade/app.log").read_bytes() == b"private work"
    else:
        assert Path(last["HT_RUNTIME_DIR"]) == folder / RUNTIME
        assert Path(last["DB_FILE"]).parent == (folder / DATABASE).parent
    assert not (folder / "private").exists() and not (folder / "trash").exists()
    assert (folder / "logs/runtime/app.log").read_bytes() == b"private work"
    assert f"Isolation run cleaned up; logs and reports are in {folder}" in capsys.readouterr().err


@pytest.mark.parametrize("outcome", ["failure", "refusal", "ctrl-c"])
@pytest.mark.parametrize("name", LAUNCHERS)
def test_anything_but_a_clean_pass_keeps_the_data_and_the_next_launch_gets_a_new_folder(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str, outcome: str,
) -> None:
    commands, launch = LAUNCHERS[name](monkeypatch, root, outcome)

    # A swallowed refusal looks like a pass to the launcher, but not to the guard's own record.
    assert _launch(launch) == {"failure": 1, "refusal": db_isolation.REFUSED_EXIT_CODE, "ctrl-c": 130}[outcome]
    folder = commands.folder
    assert folder is not None
    assert (folder / RUNTIME / "logs/app.log").read_bytes() == b"private work"
    data = (folder / RUNTIME / "data") if name == "smoke" else (folder / DATABASE).parent
    assert [path.read_bytes() for path in data.glob("*.db")] == [b"private work"]
    assert f"Isolation run kept: {folder}" in capsys.readouterr().err
    # A verdict that another tool could take for a clean one is not written.
    assert not (folder / {"motion": "complete.json", "k62": "diagnostic.json"}.get(name, "none")).exists()
    if name == "contrast" and outcome != "ctrl-c":
        outcomes = json.loads((folder.parent / "comparison.json").read_text())["outcomes"]
        assert outcomes["incoming"] not in (0, None)

    before = tree(folder)
    _launch(launch)
    assert commands.folder not in (None, folder)
    assert tree(folder) == before


def test_the_contrast_run_records_its_time_limit_the_way_the_verdict_reads_it(
    root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``judge_phase`` in ``scripts/contrast_ci/verify.py`` needs a non-zero code and this name in ``server.log``."""
    commands, launch = start_contrast(monkeypatch, root, "timeout")

    assert _launch(launch) == 1

    folder = commands.folder
    assert folder is not None
    assert json.loads((folder.parent / "comparison.json").read_text())["outcomes"]["incoming"] == 1
    log = (folder / "server.log").read_text(encoding="utf-8")
    assert log.endswith("subprocess.TimeoutExpired: Command 'the browser script' timed out after 1200 seconds\n")
    assert '"TimeoutExpired" in server_text' in (ROOT / "scripts/contrast_ci/verify.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["motion", "evaluate"])
def test_a_launcher_that_finishes_with_an_error_code_keeps_the_data(
    root: Path, monkeypatch: pytest.MonkeyPatch, name: str,
) -> None:
    """These two raise for a failed child, but can also reach their last line with a result that is no pass."""
    commands, launch = LAUNCHERS[name](monkeypatch, root, "failure" if name == "motion" else "pass")
    if name == "motion":
        monkeypatch.setattr(motion, "validate_browser_verdict", lambda *args: None)
    else:
        original = evaluate._cmd_list_family
        monkeypatch.setattr(evaluate, "_cmd_list_family", lambda args: original(args) or 1)

    assert _launch(launch) == 1

    assert commands.folder is not None
    assert (commands.folder / RUNTIME / "logs/app.log").read_bytes() == b"private work"


@pytest.mark.parametrize("outcome", ["pass", "refusal"])
def test_the_evaluation_writes_no_output_after_a_swallowed_refusal(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str,
) -> None:
    """Its outputs live outside the run, where a later command would read them as a clean result."""
    commands, _ = start_evaluate(monkeypatch, root, outcome)
    judged = root.joinpath(*evaluate.JUDGED_SET_PARTS)
    judged.parent.mkdir(parents=True)
    judged.write_text("{}")
    monkeypatch.setattr(evaluate, "_catalog_fields", lambda repo_root: {})
    monkeypatch.setattr(evaluate, "labels_template", lambda *args: {})
    monkeypatch.setattr(evaluate, "render_labels_template", lambda template: "labels")
    out = tmp_path / "labels.json"

    code = _launch(lambda: evaluate.main(["labels-template", "--out", str(out)]))

    assert commands.folder is not None
    assert (code, out.exists()) == ((0, True) if outcome == "pass" else (db_isolation.REFUSED_EXIT_CODE, False))


@pytest.mark.parametrize("command, writes", [
    (evaluate._cmd_select, "_write_new_or_unfrozen("),
    (evaluate._cmd_labels_template, "out.open("),
    (evaluate._cmd_evaluate, ".write_bytes("),
])
def test_every_evaluation_command_checks_for_a_refusal_before_it_writes(command: Any, writes: str) -> None:
    before, after = inspect.getsource(command).split("    _stop_if_refused(args)\n")
    assert writes in after
    for write in ("_write_new_or_unfrozen(", ".open(", ".write_bytes(", ".write_text("):
        assert write not in before, write


@pytest.mark.parametrize("name", ["contrast", "motion", "evaluate"])
def test_a_launcher_with_a_fixed_folder_name_refuses_one_that_exists(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str,
) -> None:
    """The others let ``mkdtemp`` choose, so their folder is always new."""
    commands, launch = LAUNCHERS[name](monkeypatch, root, "pass")
    if name == "contrast":
        comparison = contrast.OUTPUT / "comparison-1"
        folder = comparison / "incoming"
        monkeypatch.setattr(tempfile, "mkdtemp", lambda **options: str(comparison))
    elif name == "motion":
        folder = root / motion.PRIVATE_PATH / f"motion-before-{'0' * 12}"
        monkeypatch.setattr(motion, "secrets", SimpleNamespace(token_hex=lambda size: "0" * 2 * size))
    else:
        folder = root / "artifacts/routine-review-eval/20260102T030400Z"
    _write(folder, "evidence.txt", DATABASE.as_posix())
    before = tree(folder)

    if name == "evaluate":
        assert launch() == 2
        assert f"{folder} already exists" in capsys.readouterr().err
    else:
        with pytest.raises(Exception, match="already exists"):
            launch()

    assert tree(folder) == before
    assert commands.folder is None


def test_the_shared_helper_refuses_an_existing_folder(tmp_path: Path) -> None:
    folder = tmp_path / "run"
    _write(folder, "evidence.txt")

    with pytest.raises(launcher_isolation.guard().DatabaseIsolationError, match="already exists"):
        with launcher_isolation.isolated_run(folder):
            pytest.fail("The launcher got a folder with evidence in it")

    assert tree(folder) == {"evidence.txt": b"evidence.txt"}


def test_the_shared_helper_closes_the_apps_own_log_before_the_cleanup(tmp_path: Path) -> None:
    """K62, Motion and the evaluation run the app in their own process. Windows cannot move an open file."""
    logger = logging.getLogger("hypertrophy_toolbox")
    other = list(logger.handlers)
    with launcher_isolation.isolated_run(tmp_path / "run") as isolated:
        log = isolated.folder / RUNTIME / "logs/app.log"
        log.parent.mkdir(parents=True)
        logger.addHandler(logging.FileHandler(log))
        isolated.passed = True

    assert logger.handlers == other
    assert not (tmp_path / "run/private").exists()
    assert (tmp_path / "run/logs/runtime/app.log").is_file()


REGRESSION_SCRIPTS = {
    "e2e/scripts/seed_summary_regression_db.py": (
        "import os, pathlib\n"
        "database = pathlib.Path(os.environ['DB_FILE'])\n"
        "database.parent.mkdir(parents=True, exist_ok=True)\n"
        "database.write_bytes(b'private work')\n"
    ),
    "flask.py": (
        "import http.server, os, pathlib, sys\n"
        "log = pathlib.Path(os.environ['HT_RUNTIME_DIR'], 'logs', 'app.log')\n"
        "log.parent.mkdir(parents=True, exist_ok=True)\n"
        "log.write_bytes(b'private work')\n"
        "class Page(http.server.BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        self.send_response(200)\n"
        "        self.send_header('X-HT-Run', os.environ['HT_RUN_ID'])\n"
        "        self.end_headers()\n"
        "address = ('127.0.0.1', int(sys.argv[sys.argv.index('--port') + 1]))\n"
        "if os.environ['OUTCOME'] == 'port in use': raise SystemExit(1)\n"
        "http.server.HTTPServer(address, Page).serve_forever()\n"
    ),
    "e2e/puppeteer_mcp_summary_regression.py": (
        "import json, os, pathlib\n"
        "from utils import db_isolation as iso\n"
        "assert iso.is_active(iso.current_run())\n"
        "pathlib.Path('environment.json').write_text(json.dumps(dict(os.environ)))\n"
        "if os.environ['OUTCOME'] == 'refusal':\n"
        "    try: iso.require_database('elsewhere.db')\n"
        "    except iso.DatabaseIsolationError: os._exit(0)\n"
        "raise SystemExit(os.environ['OUTCOME'] != 'pass')\n"
    ),
}


def _run_puppeteer_runner(tmp_path: Path, outcome: str, port: int) -> tuple[Path, subprocess.CompletedProcess[str]]:
    root = tmp_path / "checkout"
    copy_from_checkout(
        root, "scripts/run_isolated.py", "utils/__init__.py", "utils/db_isolation.py", "utils/runtime_paths.py",
    )
    copy_server(root)
    for name, code in REGRESSION_SCRIPTS.items():
        _write(root, name)
        (root / name).write_text(code)
    script = root / "e2e/run_puppeteer_summary_regression.ps1"
    original = (ROOT / "e2e/run_puppeteer_summary_regression.ps1").read_text(encoding="utf-8")
    assert "5001" in original
    script.write_text(original.replace("5001", str(port)), encoding="utf-8")
    venv.create(root / ".venv")
    host = shutil.which("pwsh") or shutil.which("powershell")
    assert host is not None

    return root, subprocess.run(
        [host, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
        env={**os.environ, "OUTCOME": outcome, "PYTHONPATH": str(root), "DB_FILE": str(tmp_path / "caller.db"),
             "HT_RUNTIME_DIR": str(tmp_path / "caller")},
        capture_output=True, encoding="utf-8", errors="replace", timeout=180, check=False,
    )


@pytest.mark.skipif(sys.platform != "win32", reason="the regression runner is a Windows script")
def test_puppeteer_runner_measures_no_other_app_on_its_port(tmp_path: Path) -> None:
    class OtherApp(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), OtherApp) as other:
        threading.Thread(target=other.serve_forever, daemon=True).start()
        root, result = _run_puppeteer_runner(tmp_path, "port in use", other.server_port)
        other.shutdown()
    assert result.returncode and "ended before it was ready" in result.stdout + result.stderr
    assert not (root / "environment.json").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="the regression runner is a Windows script")
@pytest.mark.parametrize("outcome", ["pass", "failure", "refusal"])
def test_puppeteer_runner_owns_a_run(tmp_path: Path, outcome: str) -> None:
    """Ctrl+C is the part of ``run_isolated.py exec``, which the runner starts itself through."""
    root, result = _run_puppeteer_runner(tmp_path, outcome, free_port())

    output = result.stdout + result.stderr
    assert (result.returncode == 0) == (outcome == "pass"), output
    folders = list((root / "artifacts/isolation").iterdir())
    assert len(folders) == 1, output
    folder = folders[0]
    environment = json.loads((root / "environment.json").read_text())
    assert environment["HT_ISOLATION_RUN"] == str(folder)
    assert environment["DB_FILE"] == str(folder / DATABASE)
    assert environment["HT_RUNTIME_DIR"] == str(folder / RUNTIME)
    if outcome == "pass":
        assert not (folder / "private").exists(), output
        assert (folder / "logs/runtime/app.log").read_bytes() == b"private work"
    else:
        assert (folder / DATABASE).read_bytes() == b"private work"
        assert (folder / RUNTIME / "logs/app.log").read_bytes() == b"private work"
        assert f"Isolation run kept: {folder}" in output
