"""An isolated process logs to a file only inside its own active run (#1031)."""
import re
import shutil

import pytest

from tests.isolation_support import ISOLATED, Installation

FULL = 10 * 1024 * 1024

LOG = "from utils.logger import get_logger, start_file_log\n"
IMPORT_EVERYTHING = """
import importlib, pkgutil, routes
if sys.argv[1] == "frozen":
    sys.frozen = True
import app
for module in pkgutil.iter_modules(routes.__path__):
    importlib.import_module(f"routes.{module.name}")
""" + LOG + """
get_logger().error("a refused process")
print(json.dumps([type(handler).__name__ for handler in get_logger().handlers]))
"""


@pytest.fixture
def installation(tmp_path):
    return Installation(tmp_path, application=True)


def _fill_logs(installation):
    """A full log and its whole history, so that opening it for one more line would rotate it."""
    for root in (installation.root, installation.user_data):
        for number in range(1, 6):
            (root / "logs" / f"app.log.{number}").write_text(f"history {number}")
        with open(root / "logs" / "app.log", "wb") as log:
            log.truncate(FULL)
    installation.before = installation.personal()


@pytest.mark.parametrize("layout", ["checkout", "frozen"])
@pytest.mark.parametrize("state", ["no run", "ended run"])
def test_an_isolated_process_without_an_active_run_leaves_a_full_log_alone(installation, layout, state):
    _fill_logs(installation)
    with installation.owner(installation.base / "run") as owner:
        if state == "ended run":
            owner.tell("end")
        env = owner.env if state == "ended run" else ISOLATED
        result = installation.run(IMPORT_EVERYTHING, layout, env=env)

    assert result.stdout.splitlines()[-1] == '["StreamHandler"]'
    assert "[ERROR] [N/A] a refused process" in result.stderr
    installation.assert_untouched()


@pytest.mark.parametrize("layout", ["checkout", "frozen"])
def test_importing_the_application_without_a_run_creates_no_log_folder(installation, layout):
    for root in (installation.root, installation.user_data):
        shutil.rmtree(root / "logs")

    installation.run(IMPORT_EVERYTHING, layout)
    assert not (installation.root / "logs").exists()
    assert not (installation.user_data / "logs").exists()


def test_a_refused_startup_creates_and_changes_nothing(installation):
    _fill_logs(installation)
    before = {path for path in installation.base.rglob("*")}
    report = installation.report(LOG + """
from utils.runtime_init import init_runtime
print(json.dumps([attempt(init_runtime), attempt(init_runtime, "data/database.db"), start_file_log()]))
""")

    assert all("there is no isolation run" in outcome for outcome in report[:2]), report
    assert report[2] is False
    installation.assert_untouched()
    assert {path for path in installation.base.rglob("*")} == before


def test_the_file_log_starts_once_when_the_run_becomes_usable(installation):
    report = installation.report(LOG + """
folder = Path(sys.argv[1])
runtime = folder / "private" / "runtime"
os.environ["HT_RUNTIME_DIR"] = str(runtime)
logger = get_logger()
logger.info("before the run")
outcomes = [start_file_log()]
iso.claim_run(iso.create_run(folder).run)

from utils.runtime_init import init_runtime
outcome = init_runtime(runtime / "data" / "database.db")
outcomes += [start_file_log(), start_file_log()]
logger.info("inside the run")
files = [handler.baseFilename for handler in logger.handlers if hasattr(handler, "baseFilename")]
log = (runtime / "logs" / "app.log").read_text()
print(json.dumps([
    outcomes, len(files) == 1 and Path(files[0]) == (runtime / "logs" / "app.log").resolve(), len(logger.handlers),
    log.count("inside the run"), log.count("before the run"), log.count("Initialized runtime database"),
    outcome.seeded,
]))
""", installation.base / "run")

    assert report == [[False, True, True], True, 2, 1, 0, 1, True]
    installation.assert_untouched()


@pytest.mark.parametrize("layout", ["checkout", "frozen"])
def test_the_log_of_an_unmarked_process_is_unchanged(installation, layout):
    owner_root, other_root = installation.root, installation.user_data
    if layout == "frozen":
        owner_root, other_root = other_root, owner_root
    _fill_logs(installation)
    report = installation.report(f"sys.frozen = {layout == 'frozen'}\n" + LOG + """
logger = get_logger()
logger.info("an ordinary launch")
file, console = logger.handlers
print(json.dumps([
    file.baseFilename, file.maxBytes, file.backupCount, file.level, file.formatter._fmt,
    console.level, console.formatter._fmt, start_file_log(), len(logger.handlers),
]))
""", env={})

    logs = owner_root / "logs"
    assert report == [
        str(logs / "app.log"), FULL, 5, 10,
        "%(asctime)s [%(levelname)s] [%(request_id)s] %(name)s: %(message)s [%(filename)s:%(lineno)d]",
        20, "[%(levelname)s] [%(request_id)s] %(message)s", True, 2,
    ]
    assert re.fullmatch(
        r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} \[INFO\] \[N/A\] hypertrophy_toolbox: an ordinary launch \[.+:\d+\]\n",
        (logs / "app.log").read_text(),
    )
    assert (logs / "app.log.1").stat().st_size == FULL
    assert [(logs / f"app.log.{number}").read_text() for number in range(2, 6)] == [
        f"history {number}" for number in range(1, 5)
    ]
    assert (other_root / "logs" / "app.log").stat().st_size == FULL
    assert (other_root / "logs" / "app.log.5").read_text() == "history 5"
