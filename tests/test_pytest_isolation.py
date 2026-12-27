"""What the real tests/conftest.py does with refusals, failures and --basetemp (#1031).

Each case is a small pytest session inside a stand-in installation that holds a
copy of the application and of the real conftest.
"""
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pytest

from tests.app_factory_support import ROOT
from tests.isolation_support import Installation, link_folder, tree

HEADER = """
import os, sqlite3, subprocess, sys, time
from pathlib import Path
import pytest

PERSONAL = str(Path(__file__).resolve().parents[2] / "data" / "database.db")

def swallow(name):
    try:
        sqlite3.connect(f"{PERSONAL}-{name}")
    except Exception:
        pass

def start_child(name, wait_for=""):
    code = f'''
import os, sqlite3, time
from utils import db_isolation
db_isolation.activate()
while {wait_for!r} and not os.path.exists({wait_for!r}):
    time.sleep(0.01)
try:
    sqlite3.connect({PERSONAL + "-" + name!r})
except Exception:
    pass
'''
    return subprocess.Popen([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2])
"""


class Inner:
    def __init__(self, base: Path) -> None:
        self.installation = Installation(base, application=True)
        self.root = self.installation.root
        self.temp = self.installation.base / "temp"
        # An explicit config also roots node IDs here when TEMP is inside a checkout.
        (self.root / "pytest.ini").write_text("[pytest]\n")
        (self.root / "tests").mkdir()
        for name in ("__init__.py", "conftest.py", "generation_client.py", "guard_scheduling.py"):
            shutil.copyfile(ROOT / "tests" / name, self.root / "tests" / name)
        # The client fixture renders Home to pin the generation before its first write.
        for source in (ROOT / "templates").rglob("*.html"):
            assert source.resolve() == source and not source.is_symlink()
            destination = self.root / source.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)

    def write(self, name: str, files: dict[str, str]) -> None:
        folder = self.root / "tests" / name
        folder.mkdir()
        for file, content in files.items():
            (folder / file).write_text(HEADER + content)

    def start(self, name: str, *arguments: str, env: dict[str, str] | None = None) -> subprocess.Popen[str]:
        return subprocess.Popen(
            [
                sys.executable, "-m", "pytest", "-c", "pytest.ini", f"tests/{name}", "-p", "no:cacheprovider",
                f"--junitxml={self.installation.base / name}.xml", *arguments,
            ],
            cwd=self.root, env=self.installation.environment(env), text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )

    def run(self, name: str, *arguments: str) -> tuple[int, str]:
        process = self.start(name, *arguments)
        output, _ = process.communicate(timeout=180)
        self.installation.assert_untouched()
        return process.returncode, output

    def blame(self, name: str) -> dict[str, set[str]]:
        """The refusals in each test's report, by test name."""
        found: dict[str, set[str]] = {}
        for case in ElementTree.parse(f"{self.installation.base / name}.xml").iter("testcase"):
            problems = [*case.iter("failure"), *case.iter("error")]
            if problems:
                text = "".join(f"{p.get('message')}{p.text}" for p in problems)
                found.setdefault(str(case.get("name")), set()).update(re.findall(r"database\.db-(\w+)", text))
        return found


def _kept_run(output: str) -> Path:
    match = re.search(r"Isolation run kept: (.+?)(?: \(|$)", output, re.MULTILINE)
    assert match, output
    return Path(match[1])


@pytest.fixture(scope="module")
def inner(tmp_path_factory):
    return Inner(tmp_path_factory.mktemp("inner"))


REFUSED = {
    "test_function.py": """
def test_body(test_db_path):
    Path(test_db_path).touch()
    swallow("body")

def test_innocent_after_body(test_db_path):
    Path(test_db_path).touch()

@pytest.fixture
def refused_setup():
    swallow("setup")

def test_setup(refused_setup):
    pass

@pytest.fixture
def refused_teardown():
    yield
    swallow("teardown")

def test_teardown(refused_teardown):
    pass

def test_child():
    assert start_child("child").wait() == 86

def test_raised():
    sqlite3.connect(PERSONAL + "-raised")

def test_innocent_at_the_end():
    pass
""",
    "test_module.py": """
@pytest.fixture(scope="module")
def refused():
    yield
    swallow("module")

def test_first_of_module(refused):
    pass

def test_last_of_module(refused):
    pass
""",
    "test_session.py": """
@pytest.fixture(scope="session")
def refused():
    yield
    swallow("session")

def test_first_of_session(refused):
    pass

def test_last_of_session(refused):
    pass
""",
}


@pytest.mark.parametrize("workers", [0, 2])
def test_a_swallowed_refusal_fails_the_test_that_caused_it(inner, workers):
    name = f"refused{workers}"
    inner.write(name, REFUSED)
    arguments = ["-n", str(workers), "--dist", "loadfile"] if workers else []

    code, output = inner.run(name, *arguments)
    blame = inner.blame(name)

    # A session fixture ends with the last test of its worker, whichever that is.
    session = [test for test, refused in blame.items() if "session" in refused]
    assert len(session) == 1
    if not workers:
        assert session == ["test_last_of_session"]
    blame[session[0]].discard("session")
    assert {test: refused for test, refused in blame.items() if refused} == {
        "test_body": {"body"}, "test_setup": {"setup"}, "test_teardown": {"teardown"},
        "test_child": {"child"}, "test_raised": {"raised"}, "test_last_of_module": {"module"},
    }
    assert code == 1
    kept = {path.parent.name for path in _kept_run(output).rglob("test_hypertrophy_toolbox.db")}
    # A refusal in another worker at the same moment keeps the innocent test's database as well.
    assert kept == {"test_body0"} or workers and kept == {"test_body0", "test_innocent_after_body0"}


def test_the_remaining_fixtures_are_checked_after_a_stop_at_the_first_failure(inner):
    inner.write("stop", {"test_stop.py": """
@pytest.fixture(scope="module")
def module():
    yield
    swallow("module")

@pytest.fixture
def function():
    yield
    swallow("function")

def test_first(module, function):
    pass

def test_never_runs(module):
    pass
"""})
    code, output = inner.run("stop", "-x")

    assert code == 1
    assert inner.blame("stop") == {"test_first": {"function"}}
    # The module fixture ends after the last test, so only the summary can name it.
    summary = output.partition("database isolation")[2]
    assert "database.db-function" in summary and "database.db-module" in summary


@pytest.mark.parametrize("location", ["inside", "outside"])
def test_the_session_fails_for_a_refusal_that_no_test_result_shows(tmp_path_factory, location):
    # Model both TEMP layouts regardless of where the outer session runs.
    layout = tmp_path_factory.mktemp("layout")
    repo = layout / "repo"
    repo.mkdir()
    (repo / "pytest.ini").write_text("[pytest]\n")
    temp = (repo if location == "inside" else layout) / "temp"
    temp.mkdir()
    inner = Inner(temp)
    inner.write("hidden", {"test_hidden.py": """
@pytest.mark.xfail
def test_expected():
    swallow("expected")
    assert False

@pytest.mark.xfail(strict=True)
def test_strictly_expected():
    swallow("strict")

def test_starts_a_slow_child(request, tmp_path):
    go = tmp_path / "go"
    request.config.slow = start_child("late", str(go)), go

def test_innocent(request):
    child, go = request.config.slow
    go.touch()
    assert child.wait() == 86
    root = Path(__file__).resolve().parents[2]
    assert request.config.rootpath == root
    assert request.config.inipath == root / "pytest.ini"
"""})
    code, output = inner.run("hidden")

    assert "2 passed, 2 xfailed" in output, output
    assert code == 1
    assert re.search(r"database\.db-late\n.*\(in tests/hidden/test_hidden\.py::test_starts_a_slow_child", output)
    assert "database.db-expected" in output and "database.db-strict" in output
    assert (_kept_run(output) / "private" / "tmp").is_dir()


def test_a_test_with_a_hidden_refusal_keeps_its_database(inner):
    inner.write("evidence", {"test_evidence.py": """
@pytest.fixture
def database(test_db_path):
    Path(test_db_path).touch()

@pytest.mark.xfail
def test_xfail(database):
    swallow("xfail")

@pytest.mark.xfail
def test_xfail_raised(database):
    sqlite3.connect(PERSONAL + "-raised")

def test_skip(database):
    swallow("skip")
    pytest.skip()

@pytest.fixture
def refused_late(database):
    yield
    swallow("late")

@pytest.mark.xfail
def test_xfail_late(refused_late):
    pass

@pytest.mark.xfail
def test_plain_xfail(database):
    assert False

def test_plain_skip(database):
    pytest.skip()

def test_pass(database):
    pass

def test_interrupted_record(database):
    Path(os.environ["HT_ISOLATION_RUN"], "refusals-1-1.jsonl").touch()

def test_pass_after_a_refusal(database):
    pass

def test_child_without_a_test_name(database, monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    assert start_child("nameless").wait() == 86
"""})
    code, output = inner.run("evidence")

    assert code == 1
    kept = {path.parent.name for path in _kept_run(output).rglob("test_hypertrophy_toolbox.db")}
    assert kept == {
        "test_xfail0", "test_xfail_raised0", "test_skip0", "test_xfail_late0", "test_interrupted_record0",
        "test_child_without_a_test_name0",
    }, output


def test_a_refusal_after_the_last_check_still_fails_the_session(inner):
    inner.write("afterwards", {"test_afterwards.py": """
def test_pass(request):
    # Runs after pytest_sessionfinish and before the run is cleaned up.
    request.config.add_cleanup(lambda: start_child("afterwards").wait())
"""})
    code, output = inner.run("afterwards")

    assert "1 passed" in output
    assert code == 1
    # Nothing else explains the exit code. The child's own message is worded differently.
    assert re.search(r"Database isolation refused:\n.*database\.db-afterwards", output)
    assert _kept_run(output).is_dir()


def test_a_refusal_during_collection_fails_the_session(inner):
    inner.write("collection", {"test_collection.py": """
swallow("import")

def test_nothing():
    pass
"""})
    code, output = inner.run("collection", "--collect-only")

    assert code == 1
    assert "database.db-import" in output


def test_only_a_test_that_passed_completely_loses_its_database(inner):
    inner.write("data", {"test_data.py": """
def create(path):
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE t (a)")
    connection.close()

@pytest.fixture
def broken_setup(test_db_path):
    create(test_db_path)
    raise ValueError

@pytest.fixture
def broken_late():
    yield
    raise ValueError

def test_pass(test_db_path):
    create(test_db_path)

def test_pass_with_app(app, db_handler):
    pass

def test_body(test_db_path):
    create(test_db_path)
    assert False

def test_app(app):
    assert False

def test_setup(broken_setup):
    pass

def test_late(broken_late, test_db_path):
    create(test_db_path)
"""})
    code, output = inner.run("data")
    run = _kept_run(output)

    assert code == 1
    assert run.parent == inner.temp
    databases = {path.parent.name for path in run.rglob("test_hypertrophy_toolbox.db")}
    assert databases == {"test_body0", "test_app0", "test_setup0", "test_late0"}


@pytest.mark.parametrize("workers", [0, 2])
def test_a_session_that_passed_leaves_only_its_logs(inner, workers):
    name = f"clean{workers}"
    inner.write(name, {f"test_{number}.py": """
def test_app(app, client):
    assert client.get("/api/backups").status_code == 200

def test_default_database_is_private_too():
    import utils.config
    from utils.database import DatabaseHandler
    run = Path(os.environ["HT_ISOLATION_RUN"])
    assert Path(utils.config.DB_FILE).is_relative_to(run / "private")
    with DatabaseHandler() as database:
        assert Path(database.database_path).is_relative_to(run / "private")
    from utils.logger import get_logger
    get_logger().info("logged by a test")
""" for number in (1, 2)})
    arguments = ["-n", str(workers), "--dist", "loadfile"] if workers else []

    code, output = inner.run(name, f"--basetemp=new/{name}", *arguments)

    assert code == 0, output
    assert "Isolation run kept" not in output
    (run,) = (inner.root / "new" / name).iterdir()
    assert not (run / "private").exists() and not (run / "trash").exists()
    logs = {path.parent.name: path.read_text() for path in (run / "logs").glob("*/app.log")}
    assert logs.keys() == {"main", *(f"gw{number}" for number in range(workers))}
    assert sum(text.count("logged by a test") for text in logs.values()) == 2


BASETEMP = {
    "not empty": "must be a new or empty folder",
    "hidden file": "must be a new or empty folder",
    "file": "must be a new or empty folder",
    "relative": "must be a new or empty folder",
    "from the environment": "must be a new or empty folder",
    "link": "must not be a link",
    "personal logs": "is personal data",
    "personal snapshots": "is personal data",
}


@pytest.fixture(scope="module")
def basetemp_report(inner):
    inner.write("basetemp", {"test_basetemp.py": "def test_pass():\n    pass\n"})
    folders = inner.root / "given"
    for name, file in {"used": "evidence", "hidden": ".evidence"}.items():
        (folders / name).mkdir(parents=True)
        (folders / name / file).write_bytes(b"1")
    (folders / "empty").mkdir()
    link_folder(folders / "link", folders / "empty")
    given = {
        "not empty": folders / "used", "hidden file": folders / "hidden", "file": folders / "used" / "evidence",
        "relative": "given/used", "link": folders / "link",
        "personal logs": inner.root / "logs" / "new",
        "personal snapshots": inner.root / "data" / "auto_backup" / "new",
    }
    before = tree(folders), set(inner.temp.iterdir())
    sessions = {name: inner.start("basetemp", f"--basetemp={path}") for name, path in given.items()}
    sessions["from the environment"] = inner.start(
        "basetemp", env={"PYTEST_ADDOPTS": f"--basetemp={(folders / 'used').as_posix()}"},
    )
    report = {name: (process.communicate(timeout=120)[0], process.returncode) for name, process in sessions.items()}
    inner.installation.assert_untouched()
    assert (tree(folders), set(inner.temp.iterdir())) == before
    return report


@pytest.mark.parametrize("name", BASETEMP)
def test_a_base_folder_that_holds_anything_is_refused(basetemp_report, name):
    output, code = basetemp_report[name]
    assert code == pytest.ExitCode.USAGE_ERROR, output
    assert BASETEMP[name] in output


def test_the_run_of_this_session_is_in_every_environment():
    """Under xdist a worker must join the run of the main process, not own one."""
    run = Path(os.environ["HT_ISOLATION_RUN"])
    assert Path(os.environ["DB_FILE"]).is_relative_to(run / "private")
    assert Path(os.environ["HT_RUNTIME_DIR"]).is_relative_to(run / "private")
