"""Seeders, builders, maintenance scripts and the run owner stay away from personal data (#1031).

Every tool runs as a real process in a stand-in installation that holds stand-in
personal data. The guard itself is tested in ``test_db_isolation.py``.
"""
from __future__ import annotations

import ast
import contextlib
import csv
import http.client
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.isolation_support import (
    ISOLATED, STARTED, Installation, copy_from_checkout, copy_server, free_port, run_server, stand_in_app, tree,
)
from utils import db_isolation as iso

ROOT = Path(__file__).resolve().parents[1]
SEED = "e2e/fixtures/database.visual.seed.db"
MAPPING = "data/free_exercise_db_mapping.csv"
REFUSED = iso.REFUSED_EXIT_CODE

# Each tool that creates, replaces or edits a database, and how it is told which one.
BUILDERS = {
    "functional seeder": ["e2e/scripts/prepare_e2e_db.py", "--output"],
    "visual seeder": ["e2e/scripts/prepare_visual_db.py", "--output"],
    "visual seed builder": ["e2e/scripts/build_visual_seed.py", "--output"],
    "old schema builder": ["tests/fixtures/make_old_schema_db.py", "--output"],
    "probe seeder": ["scripts/css_audit/i_seed_probe_db.py", "--out"],
    "summary seeder": ["e2e/scripts/seed_summary_regression_db.py"],
}
EDITORS = {
    "stage 1 cleanup": ["scripts/fatigue_stage1_cleanup.py"],
    "movement pattern cleanup": ["scripts/fatigue_movement_pattern_cleanup.py"],
}
TOOLS = BUILDERS | EDITORS


@pytest.fixture(scope="module")
def installation(tmp_path_factory) -> Installation:
    installation = Installation(tmp_path_factory.mktemp("tools"), application=True)
    copy_server(installation.root)
    sources = [ROOT / SEED, ROOT / "scripts" / "run_isolated.py", *(ROOT / "e2e" / "scripts").glob("*.py")]
    sources += [ROOT / tool[0] for tool in TOOLS.values()]
    sources += [ROOT / "scripts" / "apply_free_exercise_db_mapping.py", ROOT / MAPPING]
    for source in sources:
        target = installation.root / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    # The visual seed builder only asks whether each picture exists.
    with open(ROOT / MAPPING, encoding="utf-8", newline="") as stream:
        for name in {row["suggested_image_path"] for row in csv.DictReader(stream)} - {""}:
            picture = installation.root / "static" / "vendor" / "free-exercise-db" / "exercises" / name
            picture.parent.mkdir(parents=True, exist_ok=True)
            picture.touch()
    installation.before = installation.personal()
    return installation


@pytest.fixture
def run_env(installation, tmp_path):
    """The environment of a process that belongs to a living run."""
    with installation.owner(tmp_path / "run") as owner:
        yield owner.env


def launch(installation: Installation, command: list[str], env: dict[str, str] | None = None):
    return subprocess.run(
        [sys.executable, *command], cwd=installation.root, env=installation.environment(env),
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120,
    )


def use(installation: Installation, tool: str, database: Path, env: dict[str, str], *more: str):
    command = TOOLS[tool]
    if command[-1].startswith("--"):
        return launch(installation, [*command, str(database), *more], env)
    return launch(installation, [*command, *more], {**env, "DB_FILE": str(database)})


def assert_a_database(path: Path) -> None:
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT count(*) FROM exercises").fetchone()[0] > 0


@pytest.mark.parametrize("tool", TOOLS)
def test_an_isolated_tool_uses_no_database_outside_its_run(installation, run_env, tmp_path, tool):
    outside = tmp_path / "outside.db"
    for database, env in (
        (installation.database, run_env), (installation.installed, run_env), (outside, run_env), (outside, ISOLATED),
    ):
        result = use(installation, tool, database, env)
        assert result.returncode != 0, result.stdout
        assert "DatabaseIsolationError" in result.stderr or "Refusing" in result.stderr, result.stderr
        assert not outside.exists()
    installation.assert_untouched()


@pytest.mark.parametrize("tool", BUILDERS)
def test_an_isolated_tool_works_inside_its_run(installation, run_env, tmp_path, tool):
    database = tmp_path / "run" / "private" / "data" / "database.db"
    database.parent.mkdir()
    if tool == "summary seeder":
        # It fills a database that has the catalog's tables.
        assert use(installation, "functional seeder", database, run_env).returncode == 0
    result = use(installation, tool, database, run_env)
    assert result.returncode == 0, result.stderr
    assert_a_database(database)
    assert [path.name for path in tmp_path.iterdir()] == ["run"]
    installation.assert_untouched()


@pytest.mark.parametrize("tool", EDITORS)
def test_a_cleanup_script_works_on_the_database_of_its_run(installation, run_env, tmp_path, tool):
    database = tmp_path / "run" / "private" / "data" / "database.db"
    assert use(installation, "functional seeder", database, run_env).returncode == 0
    result = use(installation, tool, database, run_env)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("tool", ["functional seeder", "visual seeder"])
def test_personal_data_is_not_a_source_and_force_is_not_a_way_around(installation, run_env, tmp_path, tool):
    database = tmp_path / "run" / "private" / "data" / "database.db"
    result = use(installation, tool, database, run_env, "--source", str(installation.database))
    assert result.returncode != 0 and "DatabaseIsolationError" in result.stderr
    for target in (database, installation.database):
        result = use(installation, tool, target, run_env, "--force")
        assert result.returncode != 0 and "--force is for the owner" in result.stderr
    assert not database.exists()
    installation.assert_untouched()


@pytest.mark.parametrize("tool", ["visual seed builder", "old schema builder", "probe seeder", "summary seeder"])
def test_a_builder_never_replaces_personal_data_even_without_a_marker(installation, tool):
    result = use(installation, tool, installation.database, {})
    assert result.returncode != 0 and "Refusing to" in result.stderr, result.stderr
    installation.assert_untouched()


def test_the_historical_builder_never_replaces_personal_data_even_without_a_marker(installation):
    code = (
        "import sys; from pathlib import Path; from tests.fixtures import historical_schemas as h; "
        "h.build(Path(sys.argv[1]), ())"
    )
    shutil.copyfile(
        ROOT / "tests/fixtures/historical_schemas.py", installation.root / "tests/fixtures/historical_schemas.py",
    )
    result = launch(installation, ["-c", code, str(installation.database)], {"PYTHONPATH": str(installation.root)})
    assert result.returncode != 0 and "Refusing to build a database" in result.stderr, result.stderr
    installation.assert_untouched()


@pytest.mark.parametrize("tool", ["functional seeder", "old schema builder"])
def test_a_tool_that_the_owner_starts_still_needs_no_run(installation, tmp_path, tool):
    # Its log would otherwise go to the installation, as it always did.
    result = use(installation, tool, tmp_path / "scratch.db", {"HT_RUNTIME_DIR": str(tmp_path / "runtime")})
    assert result.returncode == 0, result.stderr
    assert_a_database(tmp_path / "scratch.db")


def test_an_isolated_seed_build_leaves_the_committed_fixture_alone(installation, run_env, tmp_path):
    before = (installation.root / SEED).read_bytes()
    result = launch(installation, ["e2e/scripts/build_visual_seed.py"], run_env)
    assert result.returncode == 0, result.stderr
    assert (installation.root / SEED).read_bytes() == before
    assert_a_database(tmp_path / "run" / "reports" / Path(SEED).name)


# The run owner, scripts/run_isolated.py

REPORT = """
import json, os, sys
from pathlib import Path
data = Path(os.environ["DB_FILE"])
data.parent.mkdir(parents=True, exist_ok=True)
data.write_text("rows")
logs = Path(os.environ["HT_RUNTIME_DIR"], "logs")
logs.mkdir(parents=True, exist_ok=True)
(logs / "app.log").write_text("log")
print(json.dumps(dict(os.environ)))
sys.exit(int(sys.argv[1]))
"""


def runs(installation: Installation, parent: str) -> set[Path]:
    return set((installation.root / "artifacts" / parent).glob("run-*"))


def assert_kept(folder: Path) -> None:
    assert (folder / "private" / "data" / "database.db").read_text() == "rows"
    assert (folder / "private" / "runtime" / "logs" / "app.log").read_text() == "log"


def assert_cleaned_up(folder: Path) -> None:
    assert not (folder / "private").exists()
    assert (folder / "logs" / "runtime" / "app.log").read_text() == "log"


def owner_command(installation: Installation, *arguments: str, env: dict[str, str] | None = None):
    return launch(installation, ["scripts/run_isolated.py", *arguments], env)


@pytest.mark.parametrize("code, options", [(0, []), (0, ["--keep"]), (3, [])], ids=["pass", "keep", "failure"])
def test_exec_gives_one_command_a_run_and_deletes_only_after_a_pass(installation, tmp_path, code, options):
    folder = tmp_path / "chosen"
    # Paths of the caller's shell name personal data here.
    caller = {**ISOLATED, "DB_FILE": str(installation.database), "HT_RUNTIME_DIR": str(installation.root)}
    result = owner_command(
        installation, "exec", *options, "--folder", str(folder), "--", sys.executable, "-c", REPORT, str(code), env=caller,
    )
    assert result.returncode == code, result.stderr
    environment = json.loads(result.stdout)
    assert environment[iso.RUN_ENV] == str(folder)
    assert environment["DB_FILE"] == str(folder / "private" / "data" / "database.db")
    assert environment["HT_RUNTIME_DIR"] == str(folder / "private" / "runtime")
    assert str(folder) in result.stderr and environment[iso.TOKEN_ENV] not in result.stderr
    assert_kept(folder) if code or options else assert_cleaned_up(folder)

    kept = tree(folder)
    again = owner_command(installation, "exec", "--folder", str(folder), "--", sys.executable, "-c", "print(1)")
    assert again.returncode == REFUSED and "already exists" in again.stderr and not again.stdout
    assert tree(folder) == kept
    installation.assert_untouched()


SWALLOW = (
    "import sqlite3, sys\nfrom utils import db_isolation; db_isolation.activate()\n"
    "try: sqlite3.connect(sys.argv[1])\nexcept Exception: pass\n"
)
# Its own exit code is 0, although its child was refused.
IGNORE_THE_CHILD = f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {SWALLOW!r}, sys.argv[1]])"


@pytest.mark.parametrize("code", [SWALLOW, IGNORE_THE_CHILD], ids=["command", "ignored child"])
def test_exec_fails_and_keeps_the_data_after_a_swallowed_refusal(installation, tmp_path, code):
    result = owner_command(
        installation, "exec", "--folder", str(tmp_path / "run"), "--",
        sys.executable, "-c", code, str(installation.database),
        env={"PYTHONPATH": str(installation.root)},
    )
    assert result.returncode == REFUSED
    assert (tmp_path / "run" / "private").is_dir()
    installation.assert_untouched()


# The stand-in below replaces only Playwright's command. Its argument parser is the real one.
PLAYWRIGHT_PARSER = {"NODE_PATH": str(ROOT / "node_modules")}


@pytest.fixture
def playwright(installation):
    """A stand-in for Playwright that reports its arguments and environment."""
    shutil.copyfile(ROOT / "scripts" / "playwright-run.cjs", installation.root / "scripts" / "playwright-run.cjs")
    cli = installation.root / "node_modules" / "@playwright" / "test" / "cli.js"
    cli.parent.mkdir(parents=True, exist_ok=True)
    cli.write_text(
        "const fs = require('fs'), path = require('path');\n"
        "const run = process.env.HT_ISOLATION_RUN;\n"
        "if (run) {\n"
        "  for (const [name, text] of [['data/database.db', 'rows'], ['runtime/logs/app.log', 'log']]) {\n"
        "    const file = path.join(run, 'private', name);\n"
        "    fs.mkdirSync(path.dirname(file), { recursive: true });\n"
        "    fs.writeFileSync(file, text);\n"
        "  }\n"
        "}\n"
        "if (process.argv.includes('refused.spec.ts')) fs.writeFileSync(path.join(run, 'refusals-1-1.jsonl'), '{}\\n');\n"
        "console.log(JSON.stringify({ argv: process.argv.slice(2), env: process.env }));\n"
        "process.exit(process.argv.includes('fails.spec.ts') ? 1 : 0);\n",
        encoding="utf-8",
    )
    return installation


@pytest.mark.parametrize(
    "spec, code", [("passes.spec.ts", 0), ("fails.spec.ts", 1), ("refused.spec.ts", REFUSED)],
)
def test_the_npm_runner_cleans_up_only_its_own_passing_run(playwright, spec, code):
    before = runs(playwright, "e2e")
    caller = {**ISOLATED, "DB_FILE": str(playwright.database), "HT_RUNTIME_DIR": str(playwright.root)}
    result = owner_command(playwright, "playwright", "--", spec, "--grep", "a|b & c", env=caller)
    assert result.returncode == code, result.stderr
    reported = json.loads(result.stdout.splitlines()[0])
    assert reported["argv"] == ["test", spec, "--grep", "a|b & c"]
    assert not {"DB_FILE", "HT_RUNTIME_DIR", "PW_DB_PATH"} & reported["env"].keys()
    (folder,) = runs(playwright, "e2e") - before
    assert reported["env"][iso.RUN_ENV] == str(folder) and str(folder) in result.stdout.splitlines()[-1]
    assert_kept(folder) if result.returncode else assert_cleaned_up(folder)
    playwright.assert_untouched()


def test_the_npm_runner_creates_nothing_for_a_listing_or_a_chosen_database(playwright, tmp_path):
    before = runs(playwright, "e2e")
    assert owner_command(playwright, "playwright", "--", "--list", env=PLAYWRIGHT_PARSER).returncode == 0
    refused = owner_command(playwright, "playwright", "--", "x.spec.ts", env={"PW_DB_PATH": str(tmp_path / "a" / "b.db")})
    assert refused.returncode == 1 and "Unset PW_DB_PATH" in refused.stderr and not refused.stdout
    assert runs(playwright, "e2e") == before


@pytest.mark.parametrize("arguments", [
    ("refused.spec.ts", "--", "--list"), ("refused.spec.ts", "-g", "--list"),
], ids=["a file name", "a search"])
def test_the_npm_runner_is_not_misled_by_a_list_that_is_no_option(playwright, arguments):
    before = runs(playwright, "e2e")
    result = owner_command(playwright, "playwright", "--", *arguments, env=PLAYWRIGHT_PARSER)
    assert result.returncode == REFUSED, result.stderr
    (folder,) = runs(playwright, "e2e") - before
    assert_kept(folder)


def test_the_npm_runner_starts_nothing_if_it_cannot_read_the_arguments(playwright):
    before = runs(playwright, "e2e")
    result = owner_command(playwright, "playwright", "--", "--list", "--output", env=PLAYWRIGHT_PARSER)
    assert result.returncode == 1 and "argument missing" in result.stderr and not result.stdout
    assert runs(playwright, "e2e") == before


@pytest.fixture(scope="module")
def server(tmp_path_factory) -> Installation:
    """An installation whose seeder only reports what it got, with a stand-in app."""
    installation = Installation(tmp_path_factory.mktemp("server"))
    copy_from_checkout(installation.root, "scripts/run_isolated.py", "utils/runtime_paths.py", "utils/config.py")
    copy_server(installation.root)
    stand_in_app(installation.root)
    seeder = installation.root / "e2e" / "scripts" / "prepare_e2e_db.py"
    seeder.parent.mkdir(parents=True)
    seeder.write_text("import sys; print('seeded', sys.argv[2])", encoding="utf-8")
    return installation


def session(folder: Path, token: str = "0" * 32, client: int | None = None) -> dict[str, str]:
    """What playwright.config.ts passes on through the environment. *client* is the test process."""
    return {
        **ISOLATED, iso.RUN_ENV: str(folder), iso.TOKEN_ENV: token,
        "DB_FILE": str(folder / "private" / "data" / "database.db"),
        "HT_RUNTIME_DIR": str(folder / "private" / "runtime"),
        "HT_SERVER_REQUESTER": str(client or os.getpid()), "HT_PORT": str(free_port()),
    }


@dataclass
class Session:
    env: dict[str, str]
    client: subprocess.Popen[bytes]
    process: subprocess.Popen[str]

    def request(self, path: str = "/", data: bytes | None = None) -> dict[str, str]:
        """Like a test: names its run, and fails at once if nobody answers."""
        headers = {iso.RUN_HEADER: iso.public_id(self.env[iso.TOKEN_ENV])}
        request = urllib.request.Request(f"http://127.0.0.1:{self.env['HT_PORT']}{path}", data, headers)
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10) as response:
            return json.load(response)

    def end(self) -> tuple[int, str, str]:
        """End the test process, wait for its server and return the exit code and output of that."""
        self.client.communicate(b"\n")
        stdout, stderr = self.process.communicate(timeout=60)
        return self.process.returncode, stdout, stderr


def recorded(folder: Path) -> bool:
    """Whether the server's record is complete. The server creates the file before it writes it."""
    try:
        json.loads((folder / iso.SERVER_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return True


@contextlib.contextmanager
def serving(installation: Installation, folder: Path, token: str = "0" * 32) -> Iterator[Session]:
    client = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    env = session(folder, token, client.pid)
    process = subprocess.Popen(
        [sys.executable, "scripts/run_isolated.py", "serve", "--seed", "functional"],
        cwd=installation.root, env=installation.environment(env), text=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    served = Session(env, client, process)
    try:
        while not recorded(folder) and process.poll() is None:
            time.sleep(0.05)
        yield served
    finally:
        if client.poll() is None:
            served.end()


def assert_served(folder: Path) -> None:
    assert (folder / "private" / "data" / "database.db").read_bytes().startswith(STARTED)
    assert (folder / "private" / "runtime" / "logs" / "app.log").read_text() == "the app's log"


def test_exec_can_seed_the_database_and_stops_if_that_fails(server, tmp_path):
    def execute(seed: str, folder: str):
        return owner_command(
            server, "exec", "--seed", seed, "--folder", str(tmp_path / folder), "--", sys.executable, "-c", REPORT, "0",
        )

    result = execute("functional", "run")
    assert result.returncode == 0, result.stderr
    seeded, command = result.stdout.splitlines()
    assert seeded == f"seeded {json.loads(command)['DB_FILE']}"

    # This installation has no visual seeder.
    result = execute("visual", "unseeded")
    assert result.returncode != 0 and not result.stdout
    assert (tmp_path / "unseeded" / "private").is_dir()


def test_the_server_of_a_direct_run_creates_it_and_leaves_nobody_able_to_delete_it(server, tmp_path):
    folder, token = tmp_path / "run", "1" * 32
    with serving(server, folder, token) as served:
        env = served.env
        answer = served.request()
        assert (answer["DB_FILE"], answer["HT_RUNTIME_DIR"]) == (env["DB_FILE"], env["HT_RUNTIME_DIR"])
        _, stdout, stderr = served.end()
    assert f"always kept: {folder}" in stderr and stdout == f"seeded {env['DB_FILE']}\n"
    assert_served(folder)
    texts = [stderr, *(path.read_text() for path in folder.glob("*.json*"))]
    assert not any(token in text or "cleanup key" in text.lower() for text in texts)

    # The same terminal cannot serve that run a second time.
    again = owner_command(server, "serve", "--seed", "functional", env=env)
    assert again.returncode == REFUSED and not again.stdout, again.stderr
    assert_served(folder)


def test_the_server_of_a_requested_run_owns_it_but_never_deletes_it(server, tmp_path):
    ticket = iso.create_run(tmp_path / "run")
    folder = ticket.run.folder
    with serving(server, folder, ticket.run.token) as served:
        served.request()
        assert "always kept" not in served.end()[2]
    assert_served(folder)
    iso.finish_run(ticket, passed=True)
    assert not (folder / "private").exists()
    assert (folder / "logs" / "runtime" / "app.log").read_text() == "the app's log"


def test_an_app_that_dies_fails_the_session_and_is_not_replaced(server, tmp_path):
    folder = tmp_path / "run"
    with serving(server, folder) as served:
        record = (folder / iso.SERVER_NAME).read_text()
        for path in ("/stop", "/", "/"):
            with pytest.raises((OSError, http.client.HTTPException)):
                served.request(path, b"{}")
        assert (folder / iso.ENDED_NAME).exists()
        assert (folder / iso.SERVER_NAME).read_text() == record
        # The test process is still there, so nobody else gets the port.
        with pytest.raises(SystemExit, match="is in use"):
            run_server.ReservedPort(int(served.env["HT_PORT"]))
        code, _, stderr = served.end()
    assert code == REFUSED and "the app stopped by itself with code 4" in stderr
    (lost,) = iso.recorded_refusals(folder)
    assert lost.operation == iso.SERVER_LOST
    assert (folder / "private" / "data" / "database.db").read_bytes() == STARTED


def test_the_server_ends_soon_after_the_test_session(server, tmp_path):
    """Workers of a killed session can live on for a while. They reach a server that refuses them."""
    with serving(server, tmp_path / "run") as served:
        served.request()
        served.client.communicate(b"\n")
        while not (tmp_path / "run" / iso.ENDED_NAME).exists():
            time.sleep(0.05)
        with pytest.raises(urllib.error.HTTPError, match="409"):
            served.request("/", b"{}")
        served.process.wait(60)
        run_server.ReservedPort(int(served.env["HT_PORT"])).close()
    assert (tmp_path / "run" / "private" / "data" / "database.db").read_bytes() == STARTED


def test_a_killed_owner_does_not_keep_the_session_waiting(server, tmp_path):
    """Playwright waits until nobody holds the output of its web server, and the app waits for Playwright."""
    with serving(server, tmp_path / "run") as served:
        served.request()
        served.process.kill()
        served.process.communicate(timeout=20)
        with pytest.raises(urllib.error.HTTPError, match="409"):
            served.request("/", b"{}")
    assert (tmp_path / "run" / "private" / "data" / "database.db").read_bytes() == STARTED


@pytest.mark.parametrize("problem", [
    "no run", "no client", "wrong token", "folder with evidence", "database outside", "runtime outside",
    "the owner's port", "used port",
])
def test_the_server_refuses_before_it_seeds_anything(server, tmp_path, problem):
    env = session(tmp_path / "run")
    if problem == "used port":
        with run_server.ReservedPort() as port:
            result = owner_command(server, "serve", "--seed", "functional", env={**env, "HT_PORT": str(port.port)})
        assert result.returncode == 1 and "is in use" in result.stderr and "seeded" not in result.stdout
        return
    if problem == "no run":
        env = dict(ISOLATED)
    elif problem == "no client":
        del env["HT_SERVER_REQUESTER"]
    elif problem == "the owner's port":
        env["HT_PORT"] = "5000"
    elif problem == "wrong token":
        iso.create_run(tmp_path / "run")
    elif problem == "folder with evidence":
        (tmp_path / "run").mkdir()
        (tmp_path / "run" / "evidence.txt").write_text("keep me")
    elif problem == "database outside":
        env["DB_FILE"] = str(server.database)
    else:
        env["HT_RUNTIME_DIR"] = str(server.root)
    result = owner_command(server, "serve", "--seed", "functional", env=env)
    assert result.returncode in (1, REFUSED) and "seeded" not in result.stdout, result.stderr
    if problem == "folder with evidence":
        assert tree(tmp_path / "run") == {"evidence.txt": b"keep me"}
    server.assert_untouched()


# Every other place that opens SQLite

# These receive a database that a checking caller has already accepted.
CHECKED_BY_THE_CALLER = {
    "e2e/scripts/seed_effort_history.py": "volume_database()",
    "e2e/scripts/set_fatigue_log_timestamps.py": "volume_database()",
    "e2e/scripts/set_volume_fixture_timestamps.py": "backup_fixture.require_disposable(",
    # Reads or edits the packaged app's own scratch installation, inside a run.
    "scripts/smoke_packaged_app.py": "launcher_isolation",
}


# pytest itself loads these, after tests/conftest.py isolated the whole process.
LOADED_BY_PYTEST = re.compile(r"tests/(?:.+/)?(?:test_[^/]+|conftest)\.py")
# Helpers that only such modules import. Every other module in tests/ may run outside pytest, as CI does with some.
ONLY_IN_PYTEST = {"tests/routine_review_support.py", "tests/suggestion_support.py"}

CHECKS_THE_PATH = re.compile(r"\b(?:db_isolation\.)?(?:require_database|require_source|require_runtime)\(")
OPENS_SQLITE = re.compile(r"\bsqlite3\.(?:connect\b|dbapi2\b|Connection\()|\bapsw\b|\baiosqlite\b|\bcreate_engine\(")
# The module under another name, also in the text of a command. The tree below finds it in code.
RENAMES_SQLITE = re.compile(r"\bimport\s+(?:[\w., ]+,\s*)?_?sqlite3(?:\.\w+)?\s+as\b|\bfrom\s+_?sqlite3(?:\.\w+)?\s+import\b")
NAMES_SQLITE = re.compile(r"['\"]_?sqlite3(?:\.dbapi2)?['\"]")
LOADS_BY_NAME = re.compile(r"\bimport_module\b|\b__import__\b|\bsys\.modules\b")
SECOND_DATABASE = re.compile(r"\bATTACH\s+(?:DATABASE\b|['\"?])|\bVACUUM\s+INTO\b", re.IGNORECASE)


def python_files() -> dict[str, str]:
    """Every Python file of the repository that can run outside pytest."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode()
    return {
        name: (ROOT / name).read_text(encoding="utf-8") for name in listed.split("\0")
        if name.lower().endswith((".py", ".pyw")) and not LOADED_BY_PYTEST.fullmatch(name) and (ROOT / name).is_file()
    }


def hides_sqlite(text: str) -> bool:
    """Whether the module gets a name under which OPENS_SQLITE would miss a connection."""
    if RENAMES_SQLITE.search(text) or NAMES_SQLITE.search(text) and LOADS_BY_NAME.search(text):
        return True
    nodes = list(ast.walk(ast.parse(text)))
    plain = {id(node.value) for node in nodes if isinstance(node, ast.Attribute)}
    return any(isinstance(node, ast.Name) and node.id == "sqlite3" and id(node) not in plain for node in nodes)


def sqlite_problem(name: str, text: str) -> str | None:
    if hides_sqlite(text):
        return "write 'import sqlite3' and 'sqlite3.connect(', so this test can see it"
    if SECOND_DATABASE.search(text):
        return "it opens a second database in SQL, which the SQLite hook cannot see"
    if (
        OPENS_SQLITE.search(text) and not CHECKS_THE_PATH.search(text)
        and name not in ONLY_IN_PYTEST and CHECKED_BY_THE_CALLER.get(name, "\0") not in text
    ):
        return "call utils.db_isolation.require_database() before opening a database"
    return None


def test_every_file_that_opens_sqlite_checks_the_path_first():
    files = python_files()
    assert OPENS_SQLITE.search(files["utils/database.py"])
    assert not {name: problem for name, text in files.items() if (problem := sqlite_problem(name, text))}


def test_the_python_tools_that_run_outside_pytest_are_read():
    files = python_files()
    workflows = "".join(path.read_text(encoding="utf-8") for path in (ROOT / ".github" / "workflows").glob("*.yml"))
    started = {
        module.replace(".", "/") + ".py" for module in re.findall(r"python -m (tests\.[\w.]+)", workflows)
    } | set(re.findall(r"python (tests/[\w/]+\.py)", workflows))
    assert "tests/worktree_cleanup/verify_ci_report.py" in started
    assert started <= files.keys(), "CI starts a module of tests/ that this contract does not read"

    for helper in ONLY_IN_PYTEST:
        name = Path(helper).stem
        assert OPENS_SQLITE.search(files[helper]) and "__main__" not in files[helper], helper
        assert name not in workflows and not [other for other, text in files.items() if name in text], (
            f"{helper} is used outside pytest, so it must check its database itself"
        )


@pytest.mark.parametrize(("text", "problem"), [
    # Ordinary text that names SQLite.
    ('engine = "sqlite3"\n', None),
    ('"""Reads from sqlite3 files, and uses sqlite3 as its engine."""\nDRIVERS = {"sqlite3": 1}\n', None),
    ('TEMPLATE = """\nengine = sqlite3\n"""\n', None),
    ("import sqlite3\ndef use(c: sqlite3.Connection):\n    raise sqlite3.OperationalError\n", None),
    ("import sqlite3\nfrom utils.db_isolation import require_database\nsqlite3.connect(require_database(p))\n", None),
    # A connection without a check.
    ("import sqlite3\nsqlite3.connect('x')\n", "before opening"),
    ("import sqlite3\nopener = sqlite3.connect\n", "before opening"),
    ("import apsw\n", "before opening"),
    ("COMMAND = 'import sqlite3; sqlite3.connect(1)'\n", "before opening"),
    # Another name for the module.
    ("import sqlite3 as s\n", "can see it"),
    ("import os, sqlite3 as s\n", "can see it"),
    ("import sqlite3.dbapi2 as db\n", "can see it"),
    ("from sqlite3 import connect\n", "can see it"),
    ("from sqlite3.dbapi2 import connect\n", "can see it"),
    ("from _sqlite3 import connect\n", "can see it"),
    ("COMMAND = 'import sqlite3 as s; s.connect(1)'\n", "can see it"),
    ("import sqlite3\nlite = sqlite3\n", "can see it"),
    ("import sqlite3\nlite = sqlite3  # a comment\n", "can see it"),
    ("import sqlite3\ngetattr(sqlite3, 'connect')(1)\n", "can see it"),
    ("import importlib\nimportlib.import_module('sqlite3').connect(1)\n", "can see it"),
    ("from importlib import import_module\nname = 'sqlite3'\nimport_module(name)\n", "can see it"),
    ("__import__('sqlite3.dbapi2')\n", "can see it"),
    ("import sys\nsys.modules['sqlite3'].connect(1)\n", "can see it"),
    ("SQL = \"attach database 'x' as p\"\n", "second database"),
    ("SQL = \"vacuum into 'x'\"\n", "second database"),
])
def test_the_contract_tells_a_connection_from_a_word(text, problem):
    found = sqlite_problem("tests/worktree_cleanup/new_tool.py", text)
    assert (found is None) if problem is None else found is not None and problem in found


def test_a_python_tool_in_tests_is_read_but_a_test_module_is_not(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    names = {
        "tool.py", "Tool.PYW", "tests/tool.py", "tests/deep/tool.py", "tests/fixtures/tool.py", "tests/deep/test_support/tool.py",
        "tests/test_a.py", "tests/deep/test_a.py", "tests/conftest.py", "test_outside.py",
    }
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("import sqlite3\nsqlite3.connect('x')\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    assert names - python_files().keys() == {"tests/test_a.py", "tests/deep/test_a.py", "tests/conftest.py"}
