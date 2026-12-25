"""Keep tests, agents and verification tools away from the personal database.

A process is *isolated* when it carries any marker below. It may then use a
database, a runtime folder or a log only inside the folder of its own, still
active run. Everything else is refused, and nothing falls back. A process
without a marker, such as an ordinary owner launch, is not affected.

* **Explicit validation** is the main check: ``require_database()``,
  ``require_runtime()`` and ``require_source()`` run before anything is created,
  opened or deleted.
* **The run check** (``RunCheck``) stands in front of every server. A request that
  names a run is handled only by that run's own server. Every other server
  refuses it, including the owner's ordinary app.
* **An audit hook** backs up the first check. It refuses file and connection operations on
  the personal database, its snapshots and its logs, for code that forgets the
  explicit check. It cannot see SQL ``ATTACH``, connections opened before it was
  installed, or programs other than this Python process.

This prevents accidents. It is not a security boundary.

The module imports nothing from the project, so a launcher can load it by file
path beside an archived copy of the application. Importing it has no side effects.
"""
from __future__ import annotations

import atexit
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import shutil
import stat
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

ISOLATION_ENV = "HT_DB_ISOLATION"
RUN_ENV = "HT_ISOLATION_RUN"
TOKEN_ENV = "HT_ISOLATION_TOKEN"
# Names the run in requests, replies and reports. Unlike the token it is not a secret.
RUN_ID_ENV = "HT_RUN_ID"
RUN_HEADER = "X-HT-Run"
PROCESS_HEADER = "X-HT-Process"
AGENT_MARKERS = ("CLAUDECODE", "CODEX_THREAD_ID")

MAX_AGE_SECONDS = 24 * 60 * 60
CLOCK_TOLERANCE_SECONDS = 5
HARD_LINK_WAIT_SECONDS = 0.25
CLAIM_WAIT_SECONDS = 1.0
CLEANUP_WAIT_SECONDS = 10.0
REFUSED_EXIT_CODE = 86

PRIVATE_DIRNAME = "private"
TRASH_DIRNAME = "trash"
RECORD_NAME = "record.json"
CLAIM_NAME = "claimed"
LOCK_NAME = "owner.lock"
ENDED_NAME = "ended"
REFUSALS_PATTERN = "refusals-*.jsonl"
SERVER_NAME = "server.json"
# A record with this operation makes scripts/run-identity.cjs fail every remaining browser test.
SERVER_LOST = "keep the run's own server"

_SELF_TEST_EVENT = "hypertrophy_toolbox.isolation.self_test"
# Bound here because tests replace time.time() to freeze the application's clock.
_clock = time.time


class DatabaseIsolationError(Exception):
    """An isolated process tried to leave its run.

    Deliberately neither ``OSError`` nor ``sqlite3.Error``: the runtime migration
    catches both and continues with the original, personal database.
    """


# --------------------------------------------------------------------- paths


def _installation_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _user_data_root() -> Path:
    """Mirror of ``runtime_paths.user_data_root()``; a contract test compares them."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "HypertrophyToolbox"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "HypertrophyToolbox"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "hypertrophy-toolbox"


def _comparable(path: str) -> str:
    if path.startswith("\\\\?\\") and not path.startswith("\\\\?\\UNC\\"):
        path = path[4:]
    return os.path.normcase(os.path.abspath(path))


def _within(path: str, folder: str) -> bool:
    return path.startswith(folder.rstrip("\\/") + os.sep)


@dataclass(frozen=True)
class _Protected:
    """One personal data location: the files whose name starts with a prefix, or a folder."""

    path: str
    is_folder: bool

    def covers(self, candidate: str) -> bool:
        if self.is_folder:
            # The empty placeholder that Git tracks in logs/ is not personal.
            if candidate == os.path.join(self.path, ".gitkeep"):
                return False
            return candidate == self.path or _within(candidate, self.path)
        return candidate.startswith(self.path)


def _personal_paths() -> tuple[_Protected, ...]:
    """The personal data of this installation and of the installed app."""
    found = []
    for root in dict.fromkeys((_installation_root(), _user_data_root())):
        data = _comparable(str(root / "data"))
        found += [
            _Protected(os.path.join(data, "database.db"), False),
            _Protected(os.path.join(data, "auto_backup"), True),
            _Protected(_comparable(str(root / "logs")), True),
        ]
    return tuple(found)


def _protected_paths() -> tuple[_Protected, ...]:
    """This installation's own paths plus those recorded by the run's creator.

    An installation inside the run is disposable, so its data is not personal.
    """
    run = _state.run
    if run is None:
        return _state.protected
    paths = dict.fromkeys((*_state.protected, *run.protected))
    return tuple(p for p in paths if not _within(p.path, run.root))


def _candidates(value: Any) -> str | None:
    """The file named by an audit-event or connection argument, if it names one."""
    if isinstance(value, int) or value is None:
        return None
    try:
        text = os.fsdecode(value)
    except TypeError:
        return None
    if text.startswith("file:"):
        text = unquote(urlsplit(text).path)
        if os.name == "nt" and len(text) > 2 and text[0] == "/" and text[2] == ":":
            text = text[1:]
    if not text or text.startswith(":memory:") or "\0" in text:
        return None
    return text


def _find_protected(text: str, *, thorough: bool, parents: bool) -> bool:
    """Whether *text* reaches personal data by name, or when thorough by any alias."""
    protected = _protected_paths()
    names = [_comparable(text)]
    if thorough:
        with contextlib.suppress(OSError, ValueError):
            real = _comparable(os.path.realpath(text))
            if real not in names:
                names.append(real)
    for name in names:
        for item in protected:
            if item.covers(name) or (parents and _within(item.path, name)):
                return True
    if thorough:
        with contextlib.suppress(OSError, ValueError):
            found = os.stat(text)
            if stat.S_ISREG(found.st_mode) and found.st_nlink > 1:
                identity = (found.st_dev, found.st_ino)
                for item in protected:
                    for suffix in ("", "-wal", "-shm", "-journal"):
                        with contextlib.suppress(OSError):
                            other = os.stat(item.path + suffix)
                            if not item.is_folder and (other.st_dev, other.st_ino) == identity:
                                return True
    return False


# --------------------------------------------------------------------- state


@dataclass(frozen=True)
class Run:
    """A validated run. ``folder`` is where it lives and ``root`` its comparable form."""

    folder: Path
    run_id: str
    token: str = field(repr=False)
    root: str
    identity: tuple[int, int]
    created: float
    expires: float
    protected: tuple[_Protected, ...]

    @property
    def private(self) -> Path:
        return self.folder / PRIVATE_DIRNAME

    def environment(self) -> dict[str, str]:
        """What a child process needs to take part. Never includes the cleanup key."""
        return {
            ISOLATION_ENV: "required", RUN_ENV: str(self.folder), TOKEN_ENV: self.token, RUN_ID_ENV: self.run_id,
        }


@dataclass(frozen=True)
class Ticket:
    """What the requester of a run holds. The cleanup key stays in its memory."""

    run: Run
    cleanup_key: str

    def __repr__(self) -> str:
        return f"Ticket(run={self.run.folder})"


@dataclass(frozen=True)
class Refusal:
    operation: str
    path: str
    reason: str
    test: str
    pid: int


class _Expectation:
    def __init__(self, path: str | None, operation: str | None) -> None:
        self.path = _comparable(path) if path is not None else None
        self.operation = operation
        self.refusals: list[Refusal] = []

    def accepts(self, refusal: Refusal) -> bool:
        return (self.path is None or _comparable(refusal.path) == self.path) and (
            self.operation is None or refusal.operation == self.operation
        )


class _State:
    """Per-process state. Nothing here is read by a process without a marker."""

    def __init__(self) -> None:
        self.isolated = False
        self.failure: str | None = None
        self.protected: tuple[_Protected, ...] = ()
        self.run: Run | None = None
        self.joined_from: tuple[str, str] | None = None
        self.owner_fd: int | None = None
        self.refusals: list[Refusal] = []
        self.expectations: list[_Expectation] = []
        self.heard: object = None


_state = _State()
_lock = threading.RLock()


# --------------------------------------------------------------- activation


def _marked() -> bool:
    value = os.environ.get(ISOLATION_ENV)
    if value:
        if value != "required":
            raise DatabaseIsolationError(
                f"{ISOLATION_ENV} must be 'required' or unset, got {value!r}. There is no 'off' value."
            )
        return True
    return os.environ.get("TESTING") == "1" or any(os.environ.get(name) for name in AGENT_MARKERS)


def activate() -> bool:
    """Turn isolation on if this process is marked, and report whether it is on.

    It stays on for the life of the process, whatever happens to the variables.
    """
    if _state.isolated:
        if _state.failure:
            raise DatabaseIsolationError(_state.failure)
        return True
    if not _marked():
        return False
    with _lock:
        if not _state.isolated:
            _state.protected = _personal_paths()
            _state.isolated = True
            _install_hook()
            atexit.register(_exit_after_refusal)
            if sys.platform != "win32":
                os.register_at_fork(after_in_child=_forget_ownership)
            # Joining a run from the environment also tells the hook which
            # installation is disposable. A bad run is refused at first use.
            with contextlib.suppress(DatabaseIsolationError):
                current_run()
    return True


def _install_hook() -> None:
    """Install the audit hook and prove that it runs.

    ``sys.addaudithook`` returns normally even when an earlier hook vetoed it.
    """
    sys.addaudithook(_audit)
    proof = object()
    sys.audit(_SELF_TEST_EVENT, proof)
    if _state.heard is not proof:
        _state.failure = (
            "The database isolation hook could not be installed, so this process cannot run isolated."
        )
        raise DatabaseIsolationError(_state.failure)


# (positions of the path arguments, whether a parent folder of personal data counts)
_EVENTS: dict[str, tuple[tuple[int, ...], bool]] = {
    "open": ((0,), False),
    "sqlite3.connect": ((0,), False),
    "os.remove": ((0,), False),
    "os.rmdir": ((0,), True),
    "os.mkdir": ((0,), False),
    "os.truncate": ((0,), False),
    "os.utime": ((0,), False),
    "os.chmod": ((0,), False),
    "os.rename": ((0, 1), True),
    "os.link": ((0, 1), False),
    "os.symlink": ((0, 1), False),
    "shutil.copyfile": ((0, 1), False),
    "_winapi.CopyFile2": ((0, 1), False),
    "shutil.copymode": ((0, 1), False),
    "shutil.copystat": ((0, 1), False),
    "shutil.move": ((0, 1), True),
    "shutil.rmtree": ((0,), True),
}
# Where an event names the open folder that a relative path starts from, for each path.
_FOLDER_DESCRIPTORS: dict[str, tuple[int, ...]] = {
    "os.remove": (1,), "os.rmdir": (1,), "os.mkdir": (2,), "os.chmod": (2,), "os.utime": (3,),
    "os.rename": (2, 3), "os.link": (2, 3), "os.symlink": (2, 2),
}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _below_descriptor(text: str, descriptor: Any) -> str | None:
    """The full path of a name inside an open folder, which shutil.rmtree() reports on Linux."""
    if os.path.isabs(text) or not isinstance(descriptor, int) or descriptor < 0:
        return text
    try:
        return os.path.join(os.readlink(f"/proc/self/fd/{descriptor}"), text)
    except OSError:
        return None


def _audit(event: str, args: tuple[Any, ...]) -> None:
    rule = _EVENTS.get(event)
    if rule is None:
        if event == _SELF_TEST_EVENT:
            _state.heard = args[0]
        return
    positions, parents = rule
    descriptors = _FOLDER_DESCRIPTORS.get(event)
    for index, position in enumerate(positions):
        text = _candidates(args[position])
        if text is not None and descriptors is not None:
            text = _below_descriptor(text, args[descriptors[index]])
        if text is None:
            continue
        # Every import opens files, so a plain read is compared by name only
        # unless it could be a database or a log.
        writes = event != "open" or bool(isinstance(args[2], int) and args[2] & _WRITE_FLAGS)
        name = os.path.basename(text).lower()
        thorough = writes or ".db" in name or ".log" in name
        if _find_protected(text, thorough=thorough, parents=parents):
            # os.open() does not report its folder. Only a file has personal data to read.
            if not writes and args[1] is None and not os.path.isfile(text):
                continue
            _refuse(event, text, "it is personal data, or a folder that holds it")


# ----------------------------------------------------------------- refusals


def _refuse(operation: str, path: str, reason: str) -> None:
    """Record a refusal, then raise it, so that swallowing it cannot hide it."""
    refusal = Refusal(operation, path, reason, os.environ.get("PYTEST_CURRENT_TEST", ""), os.getpid())
    message = (
        f"Database isolation refused '{operation}' for {path}: {reason}. "
        "This process is marked as a test or an agent run, so it may use only the folder of its own "
        "active run. Start it through scripts/run_isolated.py."
    )
    for expectation in _state.expectations:
        if expectation.accepts(refusal):
            expectation.refusals.append(refusal)
            raise DatabaseIsolationError(message)
    _state.refusals.append(refusal)
    if _state.run is not None:
        _write_refusal(_state.run, refusal)
    raise DatabaseIsolationError(message)


def _write_refusal(run: Run, refusal: Refusal) -> None:
    with contextlib.suppress(OSError):
        line = json.dumps(refusal.__dict__) + "\n"
        # A file for each writer, because two of them would overwrite each other on Windows.
        name = REFUSALS_PATTERN.replace("*", f"{os.getpid()}-{threading.get_ident()}")
        with open(run.folder / name, "a", encoding="utf-8") as record:
            record.write(line)


def fail_run(run: Run, operation: str, path: str, reason: str) -> None:
    """Make the run fail, but let this process go on, for a problem that touched no database."""
    _write_refusal(run, Refusal(operation, path, reason, "", os.getpid()))


def refusals() -> tuple[Refusal, ...]:
    """Refusals of this process that nobody has reported yet."""
    return tuple(_state.refusals)


def take_refusals() -> tuple[Refusal, ...]:
    """Hand the unreported refusals to a caller that turns them into a failure.

    Only a test runner may use this: the process works again afterwards.
    """
    with _lock:
        taken = tuple(_state.refusals)
        _state.refusals.clear()
    return taken


def recorded_refusals(folder: Path) -> tuple[Refusal, ...]:
    """Every refusal that any participant recorded in a run's folder.

    What a killed process left still counts, even an empty file or half a line.
    """
    found = []
    for record in sorted(folder.glob(REFUSALS_PATTERN)):
        for line in record.read_text(encoding="utf-8", errors="replace").splitlines() or [""]:
            try:
                found.append(Refusal(**json.loads(line)))
            except (ValueError, TypeError):
                found.append(Refusal("unknown", str(record), "its record is damaged", "", 0))
    return tuple(found)


@contextlib.contextmanager
def expected_refusal(
    path: str | os.PathLike[str] | None = None, operation: str | None = None,
) -> Iterator[list[Refusal]]:
    """For tests of the guard: a matching refusal still raises, but is not a failure."""
    expectation = _Expectation(os.fspath(path) if path is not None else None, operation)
    _state.expectations.append(expectation)
    try:
        yield expectation.refusals
    finally:
        _state.expectations.remove(expectation)


def _exit_after_refusal() -> None:
    """A process that swallowed a refusal must not report success."""
    if not _state.refusals:
        return
    first = _state.refusals[0]
    with contextlib.suppress(Exception):
        print(
            f"Database isolation refused {len(_state.refusals)} operation(s) in this process; "
            f"the first was '{first.operation}' for {first.path}.",
            file=sys.stderr, flush=True,
        )
        sys.stdout.flush()
    os._exit(REFUSED_EXIT_CODE)


# ------------------------------------------------------------- owner's lock


def _open_lock(folder: Path) -> int:
    return os.open(folder / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)


if sys.platform == "win32":
    def _try_lock(descriptor: int, *, exclusive: bool) -> bool:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        class Overlapped(ctypes.Structure):
            _fields_ = [
                ("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                ("hEvent", wintypes.HANDLE),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.LockFileEx.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(Overlapped),
        ]
        kernel32.LockFileEx.restype = wintypes.BOOL
        fail_immediately, exclusively = 1, 2
        flags = fail_immediately | (exclusively if exclusive else 0)
        return bool(kernel32.LockFileEx(
            msvcrt.get_osfhandle(descriptor), flags, 0, 1, 0, ctypes.byref(Overlapped()),
        ))
else:
    def _try_lock(descriptor: int, *, exclusive: bool) -> bool:
        import fcntl

        try:
            fcntl.flock(descriptor, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except OSError:
            return False
        return True


def _lock_is_held(folder: Path) -> bool:
    """A shared lock is refused only while someone holds the exclusive one.

    Checkers share the lock, so they never mistake each other for an owner.
    """
    try:
        descriptor = os.open(folder / LOCK_NAME, os.O_RDWR)
    except OSError:
        return False
    try:
        return not _try_lock(descriptor, exclusive=False)
    finally:
        os.close(descriptor)


def _forget_ownership() -> None:
    """A forked child must not keep its parent's run alive."""
    if _state.owner_fd is not None:
        os.close(_state.owner_fd)
        _state.owner_fd = None


# --------------------------------------------------------------------- runs


def _seal(token: str, body: Mapping[str, Any]) -> str:
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hmac.new(token.encode(), text.encode(), hashlib.sha256).hexdigest()


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def public_id(token: str) -> str:
    """The run ID that belongs to *token*. ``scripts/playwright-run.cjs`` derives the same one.

    So a browser test session knows the ID before its server has created the run.
    """
    return hashlib.sha256(f"run id:{token}".encode()).hexdigest()[:16]


def _identity(folder: Path) -> tuple[int, int]:
    found = os.lstat(folder)
    if not stat.S_ISDIR(found.st_mode) or os.path.isjunction(folder):
        raise NotADirectoryError(str(folder))
    return found.st_dev, found.st_ino


def create_run(
    folder: str | os.PathLike[str] | None = None,
    *,
    parent: str | os.PathLike[str] | None = None,
    prefix: str = "ht-run-",
    token: str | None = None,
) -> Ticket:
    """Create a new run folder. It must not exist yet, not even as an empty folder.

    *token* is for an owner whose participants already received theirs.
    """
    personal = _personal_paths()
    if folder is None:
        if parent is not None:
            os.makedirs(parent, exist_ok=True)
        where = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    else:
        where = Path(os.path.abspath(folder))
        if any(item.covers(_comparable(str(where))) for item in personal):
            raise DatabaseIsolationError(f"A run cannot be created inside personal data: {where}")
        where.parent.mkdir(parents=True, exist_ok=True)
        try:
            where.mkdir(mode=0o700)
        except FileExistsError:
            raise DatabaseIsolationError(
                f"The run folder already exists and may hold evidence, so it is not used: {where}"
            ) from None
    where = Path(os.path.realpath(where))
    token, cleanup_key = token or secrets.token_hex(16), secrets.token_hex(16)
    created = _clock()
    body = {
        "version": 1,
        "id": public_id(token),
        "created": created,
        "expires": created + MAX_AGE_SECONDS,
        "identity": [str(part) for part in _identity(where)],
        "protected": [[item.path, item.is_folder] for item in _inherited_protection(personal)],
        "cleanup": _digest(cleanup_key),
    }
    record = json.dumps({**body, "seal": _seal(token, body)}, indent=2)
    with open(where / RECORD_NAME, "x", encoding="utf-8") as stream:
        stream.write(record)
    (where / PRIVATE_DIRNAME).mkdir()
    return Ticket(load_run(where, token), cleanup_key)


def _inherited_protection(personal: tuple[_Protected, ...]) -> tuple[_Protected, ...]:
    """A nested run keeps protecting what the run around it protects."""
    outer = _state.run
    if outer is None:
        return personal
    return tuple(dict.fromkeys((
        *(item for item in personal if not _within(item.path, outer.root)), *outer.protected,
    )))


def load_run(folder: str | os.PathLike[str], token: str) -> Run:
    """Read a run's record and prove that the token and the folder belong to it."""
    where = Path(folder)
    try:
        body = json.loads((where / RECORD_NAME).read_text(encoding="utf-8"))
        seal = body.pop("seal")
        identity = _identity(where)
        recorded = tuple(int(part) for part in body["identity"])
        created, expires = float(body["created"]), float(body["expires"])
        protected = tuple(_Protected(path, bool(kind)) for path, kind in body["protected"])
        run_id = str(body["id"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise DatabaseIsolationError(f"No usable run record in {where} ({type(error).__name__})") from None
    if not hmac.compare_digest(str(seal).encode(), _seal(token, body).encode()):
        raise DatabaseIsolationError(f"The token does not belong to the run in {where}, or its record changed")
    if recorded != identity:
        raise DatabaseIsolationError(f"The run folder was copied or replaced: {where}")
    return Run(where, run_id, token, _comparable(os.path.realpath(where)), identity, created, expires, protected)


def is_active(run: Run) -> bool:
    """Whether the run has a living owner, has not ended and is not too old."""
    return _why_inactive(run) is None


def _why_inactive(run: Run) -> str | None:
    now = _clock()
    if not run.created - CLOCK_TOLERANCE_SECONDS <= now < run.expires:
        return "the run is older than 24 hours, or the clock changed"
    try:
        if _identity(run.folder) != run.identity:
            return "the run folder was replaced"
    except OSError:
        return "the run folder is gone"
    # The order matters. A requester marks the run as ended *before* it takes the
    # lock to clean up. Whoever sees that lock here therefore also sees the marker.
    if not (_owns(run) or _lock_is_held(run.folder)):
        return "the run has no living owner"
    if (run.folder / ENDED_NAME).exists():
        return "the run has ended"
    return None


def _owns(run: Run) -> bool:
    return _state.owner_fd is not None and _state.run is not None and _state.run.root == run.root


def claim_run(run: Run) -> None:
    """Become the owner. A run can be claimed once, and never again after it ends."""
    if _state.owner_fd is not None:
        raise DatabaseIsolationError("This process already owns a run")
    if (run.folder / ENDED_NAME).exists():
        raise DatabaseIsolationError(f"The run has already ended: {run.folder}")
    now = _clock()
    if not run.created - CLOCK_TOLERANCE_SECONDS <= now < run.expires:
        raise DatabaseIsolationError(f"The run has expired: {run.folder}")
    try:
        with open(run.folder / CLAIM_NAME, "x", encoding="utf-8") as claim:
            claim.write(str(os.getpid()))
    except FileExistsError:
        raise DatabaseIsolationError(f"The run was already claimed: {run.folder}") from None
    descriptor = _open_lock(run.folder)
    deadline = time.monotonic() + CLAIM_WAIT_SECONDS
    while not _try_lock(descriptor, exclusive=True):
        # A participant shares the lock for a moment while it checks the run.
        if time.monotonic() < deadline:
            time.sleep(0.01)
            continue
        os.close(descriptor)
        raise DatabaseIsolationError(f"The run's lock is already held: {run.folder}")
    _state.owner_fd = descriptor
    _state.run, _state.joined_from = run, None


def adopt_run(run: Run) -> None:
    """Take part in *run* without reading the environment."""
    _state.run, _state.joined_from = run, None


def end_run(run: Run) -> None:
    """Mark the run as ended. The owner's lock is released when its process exits."""
    with contextlib.suppress(FileExistsError):
        with open(run.folder / ENDED_NAME, "x", encoding="utf-8"):
            pass


def release_run() -> None:
    """End this process's own run and give up its lock."""
    if _state.owner_fd is None or _state.run is None:
        return
    end_run(_state.run)
    os.close(_state.owner_fd)
    _state.owner_fd = None
    _state.run = None


def _delete_read_only(function: Any, path: str, error: BaseException) -> None:
    """Windows refuses to delete a read-only file, such as a Git object."""
    if sys.platform != "win32" or not isinstance(error, PermissionError) or function not in (os.unlink, os.rmdir):
        raise error
    os.chmod(path, stat.S_IWRITE)
    function(path)


def finish_run(ticket: Ticket, *, passed: bool, keep: bool = False) -> str:
    """End a run, delete its private data after a pass, and say what happened.

    Only the requester can call this, because only it has the cleanup key. The
    data stays after a failure, a refusal, or anything unexpected. Logs, reports
    and the record always stay.
    """
    run = ticket.run
    end_run(run)
    kept = f"Isolation run kept: {run.folder}"
    if keep or not passed:
        return kept
    body = json.loads((run.folder / RECORD_NAME).read_text(encoding="utf-8"))
    if not hmac.compare_digest(str(body.get("cleanup")).encode(), _digest(ticket.cleanup_key).encode()):
        raise DatabaseIsolationError(f"Only the requester of a run can clean it up: {run.folder}")
    if _identity(run.folder) != run.identity:
        raise DatabaseIsolationError(f"The run folder was replaced, so it is not cleaned up: {run.folder}")
    deadline = time.monotonic() + CLEANUP_WAIT_SECONDS
    descriptor = None
    try:
        if not _owns(run):
            descriptor = _open_lock(run.folder)
            while not _try_lock(descriptor, exclusive=True):
                if time.monotonic() > deadline:
                    return f"{kept} (its owner is still running)"
                time.sleep(0.05)
        private, trash = run.private, run.folder / TRASH_DIRNAME
        while True:
            # Not before the lock, because the owner can record a refusal until it exits.
            # Again after each wait, because a process with an open file is still running.
            if recorded_refusals(run.folder):
                return f"{kept} (it holds a refusal)"
            try:
                # One step, so a file that is still open leaves everything in place.
                os.rename(private, trash)
                break
            except OSError as error:
                if time.monotonic() > deadline:
                    return f"{kept} (a file is still in use: {type(error).__name__})"
                time.sleep(0.05)
        # A process that is not the owner may have recorded one just before the move.
        if recorded_refusals(run.folder):
            os.rename(trash, private)
            return f"{kept} (it holds a refusal)"
        logs = trash / "runtime" / "logs"
        if logs.is_dir() and _outside(run, str(logs)) is None:
            target = run.folder / "logs"
            target.mkdir(exist_ok=True)
            os.rename(logs, target / "runtime")
        shutil.rmtree(trash, onexc=_delete_read_only)
    except OSError as error:
        return f"{kept} (cleanup stopped: {type(error).__name__})"
    finally:
        if descriptor is not None:
            os.close(descriptor)
    return f"Isolation run cleaned up; logs and reports are in {run.folder}"


# --------------------------------------------------------------- validation


def current_run() -> Run | None:
    """The run this process belongs to, joined from the environment if necessary."""
    if _state.run is not None and _state.joined_from is None:
        return _state.run
    folder, token = os.environ.get(RUN_ENV), os.environ.get(TOKEN_ENV)
    if not folder or not token:
        _state.run, _state.joined_from = None, None
        return None
    if _state.joined_from != (folder, token):
        run = load_run(folder, token)
        _state.run, _state.joined_from = run, (folder, token)
    return _state.run


def _active_run(operation: str, path: str) -> Run:
    if _state.refusals:
        first = _state.refusals[0]
        raise DatabaseIsolationError(
            f"This process was already refused '{first.operation}' for {first.path}; "
            "it may not use any database now."
        )
    try:
        run = current_run()
    except DatabaseIsolationError as error:
        _refuse(operation, path, str(error))
        raise
    if run is None:
        _refuse(operation, path, "there is no isolation run")
        raise AssertionError
    reason = _why_inactive(run)
    if reason:
        _refuse(operation, path, reason)
    return run


def _outside(run: Run, path: str) -> str | None:
    """Why *path* is not an ordinary path strictly inside the run, or None."""
    lexical, real = _comparable(path), _comparable(os.path.realpath(path))
    if not _within(real, run.root):
        return f"it is outside the run folder {run.folder}"
    if lexical != real:
        # The way to the run folder may be spelled differently. Below it, no link is allowed.
        below = None
        for ancestor in Path(lexical).parents:
            with contextlib.suppress(OSError):
                found = os.stat(ancestor)
                if (found.st_dev, found.st_ino) == run.identity:
                    below = os.path.relpath(lexical, ancestor)
                    break
        if below is None or os.path.normcase(below) != os.path.relpath(real, run.root):
            return "it passes through a link"
    with contextlib.suppress(OSError):
        # publish_without_overwrite() gives a new database a second name for a moment on Linux.
        deadline = time.monotonic() + HARD_LINK_WAIT_SECONDS
        while stat.S_ISREG((found := os.stat(real)).st_mode) and found.st_nlink != 1:
            if time.monotonic() > deadline:
                return "it is a hard link"
            time.sleep(0.01)
    return None


def _require_inside(operation: str, path: str) -> Run:
    run = _active_run(operation, path)
    reason = _outside(run, path)
    if reason:
        _refuse(operation, path, reason)
    return run


def require_database(path: str | os.PathLike[str], operation: str = "use the database") -> None:
    """Allow *path* as a database to open, create, replace or delete, or refuse it."""
    if not activate():
        return
    text = _candidates(path)
    if text is not None:
        _require_inside(operation, text)


def require_runtime(
    runtime_root: Path, *, database: str | os.PathLike[str] | None, installation: Path,
) -> None:
    """Allow a startup, or refuse it before the migration step can copy anything.

    Without an explicit database, startup may copy the installation's own one or
    fall back to it. That is safe only if the installation itself is disposable.
    """
    if not activate():
        return
    if database is not None:
        _require_inside("start with this database", os.fspath(database))
    else:
        _require_inside("start without an explicit database from this installation", str(installation))
    _require_inside("start with this runtime folder", str(runtime_root))


def _tracked_sources() -> tuple[str, ...]:
    root = _installation_root()
    return tuple(
        _comparable(str(root / name))
        for name in ("data/catalog.seed.db", "e2e/fixtures/database.visual.seed.db")
    )


def require_source(
    path: str | os.PathLike[str], destination: str | os.PathLike[str] | None = None,
) -> None:
    """Allow *path* to be read as a starting database, or refuse it."""
    if not activate():
        return
    text = os.fspath(path)
    run = _active_run("read a source database", text)
    if _comparable(text) not in _tracked_sources():
        reason = _outside(run, text)
        if reason:
            _refuse("read a source database", text, reason)
    if destination is not None:
        with contextlib.suppress(OSError):
            if os.path.samefile(path, destination):
                _refuse("read a source database", text, "it is the same file as the destination")


def refuse_personal(path: str | os.PathLike[str], operation: str = "replace a file") -> None:
    """Refuse personal data even in an unmarked process.

    For tools that have no reason to touch it, such as fixture builders.
    """
    activate()
    protected = _protected_paths() if _state.isolated else _personal_paths()
    text = os.fspath(path)
    names = {_comparable(text), _comparable(os.path.realpath(text))}
    hit = any(item.covers(name) or _within(item.path, name) for item in protected for name in names)
    if not hit:
        with contextlib.suppress(OSError):
            found = os.stat(text)
            hit = found.st_nlink > 1 and any(
                os.path.exists(item.path) and os.path.samefile(text, item.path)
                for item in protected if not item.is_folder
            )
    if hit:
        if _state.isolated:
            _refuse(operation, text, "it is personal data, or a folder that holds it")
        raise DatabaseIsolationError(
            f"Refusing to {operation}: {text} is personal data, or a folder that holds it"
        )


def allows_log_folder(folder: Path) -> bool:
    """Whether a file log may be opened there. Never records a refusal."""
    if not activate():
        return True
    try:
        run = current_run()
        return run is not None and _why_inactive(run) is None and _outside(run, str(folder)) is None
    except (DatabaseIsolationError, OSError):
        return False


def child_environment(overrides: Mapping[str, str] | None = None) -> dict[str, str]:
    """This process's environment with its isolation and run, for a child process."""
    environment = {**os.environ, **(overrides or {})}
    if activate():
        environment[ISOLATION_ENV] = "required"
        run = current_run()
        if run is not None:
            environment.update(run.environment())
    return environment


# --------------------------------------------------------------- run check

_StartResponse = Callable[..., Any]
_Application = Callable[[dict[str, Any], _StartResponse], Iterable[bytes]]
_NAMED = "HTTP_" + RUN_HEADER.upper().replace("-", "_")
_READS = ("GET", "HEAD")


class RunCheck:
    """WSGI middleware that refuses a request meant for the server of another run.

    An ordinary launch refuses each request that names a run, and answers every
    other one as if this class did not exist. The server of a run names itself in
    each reply. It refuses a request that names another run, and every request
    once its own run is over.

    With *harness* it also refuses a request that changes data and names no run,
    because a test client that forgets the header would write to any server. A
    person who opens an isolated app in a browser sends no header either, so only
    the server of a test harness turns this on.

    The status is 409, never 421: after a 421 Chromium and Node send the request again.
    """

    def __init__(self, application: _Application, *, harness: bool = False) -> None:
        self.application = application
        self.harness = harness

    def __call__(self, environ: dict[str, Any], start_response: _StartResponse) -> Iterable[bytes]:
        # Removed, so that the app and an archived copy of this class see an ordinary request.
        named = environ.pop(_NAMED, None)
        try:
            run = current_run() if _state.isolated else None
        except DatabaseIsolationError:
            return _refuse_request(start_response, "this server has no usable run")
        if run is None:
            if named is None:
                return self.application(environ, start_response)
            return _refuse_request(start_response, "this server does not belong to a test run")

        reason = _why_inactive(run)
        if reason is None and named is None and self.harness and environ["REQUEST_METHOD"] not in _READS:
            reason = f"a request that changes data must name its run in {RUN_HEADER}"
            fail_run(run, "handle a request", f"{environ['REQUEST_METHOD']} {environ.get('PATH_INFO', '')}", reason)
        elif reason is None and named not in (None, run.run_id):
            reason = "the request names another run"
        if reason is not None:
            return _refuse_request(start_response, reason)

        own = [(RUN_HEADER, run.run_id), (PROCESS_HEADER, str(os.getpid()))]
        names = {name.lower() for name, _ in own}

        def identify(status: str, headers: list[tuple[str, str]], *rest: Any) -> Any:
            return start_response(status, [*(item for item in headers if item[0].lower() not in names), *own], *rest)

        return self.application(environ, identify)


def _refuse_request(start_response: _StartResponse, reason: str) -> list[bytes]:
    body = json.dumps({"ok": False, "error": {
        "code": "ANOTHER_RUN", "message": f"Refused before anything was read or changed: {reason}.",
    }}).encode()
    start_response("409 Conflict", [
        ("Content-Type", "application/json"), ("Content-Length", str(len(body))), ("Connection", "close"),
    ])
    return [body]
