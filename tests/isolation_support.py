"""Stand-in installations and run owners for the database isolation tests.

Every process started here sees only stand-in personal data, both in its
installation and in the per-user folder of the installed app.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

from tests.app_factory_support import ROOT, stage_probe_installation
from utils import db_isolation

# The scripts import each other by their bare names.
if str(ROOT / "scripts") not in sys.path:
    sys.path.append(str(ROOT / "scripts"))
import run_server  # noqa: E402, F401 (the tests import it from here)

MARKERS = (db_isolation.ISOLATION_ENV, "TESTING", *db_isolation.AGENT_MARKERS)
ISOLATED = {db_isolation.ISOLATION_ENV: "required"}

PRELUDE = """
import json, os, shutil, sqlite3, sys, time
from pathlib import Path
from utils import db_isolation as iso

def attempt(action, *args, **kwargs):
    with iso.expected_refusal() as refusals:
        try:
            action(*args, **kwargs)
        except iso.DatabaseIsolationError as error:
            return f"{refusals[0].operation}: {refusals[0].reason}" if refusals else str(error)
        except Exception as error:
            return repr(error)
    return "allowed"
"""

OWNER = """
import subprocess
folder, offset = sys.argv[1], float(sys.argv[2])
iso._clock = lambda: time.time() + offset
token = sys.argv[4] if len(sys.argv) > 4 else None
run = iso.load_run(folder, token) if token else iso.create_run(folder).run
if sys.argv[3] == "claim":
    iso.claim_run(run)
print(json.dumps({"pid": os.getpid(), "token": run.token}), flush=True)
for command in sys.stdin:
    if command == "end\\n":
        iso.end_run(run)
    elif command == "release\\n":
        iso.release_run()
    elif command == "child\\n":
        subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    print("done", flush=True)
"""


def hear(process: subprocess.Popen[str]) -> str:
    assert process.stdout is not None
    return process.stdout.readline()


def tell(process: subprocess.Popen[str], line: str) -> None:
    assert process.stdin is not None
    process.stdin.write(line + "\n")
    process.stdin.flush()


class Owner:
    def __init__(self, process: subprocess.Popen[str], folder: Path) -> None:
        self.process, self.folder = process, folder
        started = json.loads(hear(process))
        self.pid, self.token = started["pid"], started["token"]
        self.env = {
            **ISOLATED, db_isolation.RUN_ENV: str(folder), db_isolation.TOKEN_ENV: self.token,
        }

    def tell(self, command: str) -> None:
        tell(self.process, command)
        assert hear(self.process) == "done\n"

    def kill(self) -> None:
        # A venv's python.exe on Windows is a launcher, so kill the real process.
        os.kill(self.pid, signal.SIGTERM if sys.platform == "win32" else signal.SIGKILL)
        self.process.wait(timeout=30)

    def close(self) -> None:
        self.process.communicate(timeout=30)


class Installation:
    def __init__(self, base: Path, *, application: bool = False) -> None:
        self.base = base.resolve()
        self.root = self.base / "installation"
        self.home = self.base / "home"
        if application:
            stage_probe_installation(self.base)
        else:
            (self.root / "utils").mkdir(parents=True)
            for name in ("__init__.py", "db_isolation.py"):
                shutil.copyfile(ROOT / "utils" / name, self.root / "utils" / name)
        (self.base / "temp").mkdir()
        self.database = self.root / "data" / "database.db"
        self.installed = self.user_data / "data" / "database.db"
        for root in (self.root, self.user_data):
            for name in ("data/database.db", "data/auto_backup/x.db", "logs/app.log"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(f"personal {name}".encode())
        self.before = self.personal()

    @property
    def user_data(self) -> Path:
        return self.home / ("HypertrophyToolbox" if sys.platform == "win32" else "hypertrophy-toolbox")

    def personal(self) -> dict[str, tuple[bytes, int] | None]:
        return {
            path.relative_to(self.base).as_posix():
                (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None
            for root in (self.root, self.user_data) for folder in ("data", "logs")
            for path in (root / folder).rglob("*")
        }

    def assert_untouched(self) -> None:
        assert self.personal() == self.before

    def environment(self, overrides: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            name: value for name, value in os.environ.items()
            if not name.startswith(("HT_", "PYTEST_", "COV_"))
            and name not in ("DB_FILE", *MARKERS)
        }
        env.update(
            LOCALAPPDATA=str(self.home), APPDATA=str(self.home), XDG_DATA_HOME=str(self.home),
            TEMP=str(self.base / "temp"), TMP=str(self.base / "temp"), TMPDIR=str(self.base / "temp"),
            PYTHONDONTWRITEBYTECODE="1",
        )
        env.update(overrides or {})
        return env

    def start(self, code: str, *args: object, env: dict[str, str] | None = None) -> subprocess.Popen[str]:
        return subprocess.Popen(
            [sys.executable, "-c", PRELUDE + code, *map(str, args)],
            cwd=self.root, env=self.environment(ISOLATED if env is None else env), text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def run(
        self, code: str, *args: object, env: dict[str, str] | None = None, expect: int = 0,
    ) -> subprocess.CompletedProcess[str]:
        process = self.start(code, *args, env=env)
        stdout, stderr = process.communicate(timeout=120)
        assert process.returncode == expect, f"exit code {process.returncode}\n{stdout}\n{stderr}"
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)

    def report(self, code: str, *args: object, env: dict[str, str] | None = None):
        return json.loads(self.run(code, *args, env=env).stdout.splitlines()[-1])

    @contextlib.contextmanager
    def owner(
        self, folder: Path, token: str | None = None, *, offset: float = 0, claim: bool = True,
    ) -> Iterator[Owner]:
        """A living process that owns the run in *folder*, and whose clock is *offset* seconds wrong.

        It creates the run, unless it gets the token of an existing one.
        """
        arguments = [folder, offset, "claim" if claim else "leave", *([token] if token else [])]
        owner = Owner(self.start(OWNER, *arguments), folder)
        try:
            yield owner
        finally:
            owner.close()


def link_folder(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def tree(folder: Path) -> dict[str, bytes | None]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
        for path in folder.rglob("*")
    }


def copy_from_checkout(root: Path, *names: str) -> None:
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# The least that scripts/run_server.py accepts as an application. It stands in for this
# checkout, another one or an archived copy. The variable STAND_IN selects a fault.
STAND_IN_FILES = {
    "app.py": """
import json, os
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = ("DB_FILE", "HT_RUNTIME_DIR", "HT_DB_ISOLATION", "FLASK_DEBUG", "FLASK_USE_RELOADER")


def create_app():
    if os.environ.get("STAND_IN") == "refused":
        from utils import db_isolation
        try:
            db_isolation.require_database(HERE / "data" / "database.db")
        except db_isolation.DatabaseIsolationError:
            db_isolation.take_refusals()

    def application(environ, start_response):
        if environ["PATH_INFO"] == "/stop":
            os._exit(4)
        if environ["REQUEST_METHOD"] not in ("GET", "HEAD"):
            with open(os.environ["DB_FILE"], "ab") as stream:
                stream.write(b"written by a request")
        marker = HERE / "templates" / "page.html"
        body = json.dumps({
            "source": str(HERE), "marker": marker.read_text() if marker.exists() else None,
            **{name: os.environ.get(name) for name in NAMES},
        }).encode()
        start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
        return [body]

    return application
""",
    "utils/__init__.py": "",
    "utils/config.py": "import os\nDB_FILE = os.environ['DB_FILE']\n",
    "utils/runtime_paths.py": (
        "import os\nfrom pathlib import Path\n"
        "def runtime_root():\n    return Path(os.environ['HT_RUNTIME_DIR'])\n"
    ),
    "utils/runtime_init.py": """
import os, sys
from pathlib import Path


def init_runtime():
    if os.environ.get("STAND_IN") == "crash":
        sys.exit(3)
    runtime, database = Path(os.environ["HT_RUNTIME_DIR"]), Path(os.environ["DB_FILE"])
    (runtime / "logs").mkdir(parents=True, exist_ok=True)
    (runtime / "logs" / "app.log").write_text("the app's log")
    database.parent.mkdir(parents=True, exist_ok=True)
    with database.open("ab") as stream:
        stream.write(b"changed by the app")
""",
}
STARTED, WRITTEN = b"changed by the app", b"written by a request"


def stand_in_app(root: Path) -> None:
    """Add a stand-in application to *root*. A module that is already there stays."""
    for name, code in STAND_IN_FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(code, encoding="utf-8")


def copy_server(root: Path) -> None:
    """Copy the program that serves an app. Here it waits a moment, not 35 seconds, for a client's workers."""
    copy_from_checkout(root, "scripts/run_server.py", "scripts/launcher_isolation.py")
    server = root / "scripts" / "run_server.py"
    code = server.read_text(encoding="utf-8")
    assert code.count("\nLINGER_SECONDS = 35\n") == 1
    server.write_text(code.replace("LINGER_SECONDS = 35", "LINGER_SECONDS = 2"), encoding="utf-8")
