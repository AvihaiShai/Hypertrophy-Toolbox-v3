"""Give a launcher an isolation run of its own. See ``utils/db_isolation.py``.

``isolated_run()`` creates and owns a run and puts it in the environment, so that
every child takes part. The private data is deleted only if the launcher sets
``passed`` and leaves the block normally. After a failure, a refusal or Ctrl+C
everything stays, and a refusal also ends the launcher with exit code 86. Either way
the last line on stderr names the folder.

The guard is loaded by file path under a name of its own. Several launchers
import an archived copy of the app afterwards, and ``utils`` from this checkout
would otherwise take the place of the archived one.
"""
from __future__ import annotations

import contextlib
import functools
import importlib.util
import logging
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

GUARD = Path(__file__).resolve().parents[1] / "utils" / "db_isolation.py"
# Paths left over from the caller's shell would point outside the new run.
CALLER_PATHS = ("DB_FILE", "HT_RUNTIME_DIR", "PW_DB_PATH")


@functools.cache
def guard() -> Any:
    spec = importlib.util.spec_from_file_location("launcher_db_isolation", GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def protect_checkout(checkout: Path) -> None:
    """For a launcher that runs from a copy: guard the personal data of *checkout* instead of the copy's."""
    guard().__file__ = str(checkout / "utils" / "db_isolation.py")


def run_paths(folder: Path) -> tuple[Path, Path]:
    """The database and the runtime of the run in *folder*."""
    return folder / "private" / "data" / "database.db", folder / "private" / "runtime"


@dataclass
class IsolatedRun:
    folder: Path
    passed: bool = False


@contextlib.contextmanager
def isolated_run(
    folder: Path | None = None,
    *,
    parent: Path | None = None,
    prefix: str = "run-",
    checkout: Path | None = None,
) -> Iterator[IsolatedRun]:
    """Own a new run in *folder*, which must not exist yet, or in a new one inside *parent*.

    *checkout* is for a launcher that runs from a copy. See ``protect_checkout()``.
    """
    if checkout is not None:
        protect_checkout(checkout)
    isolation = guard()
    isolation.activate()
    ticket = isolation.create_run(folder, parent=parent, prefix=prefix)
    isolation.claim_run(ticket.run)
    before = dict(os.environ)
    passed = False
    try:
        for name in CALLER_PATHS:
            os.environ.pop(name, None)
        os.environ.update(ticket.run.environment())
        isolation.activate()
        launch = IsolatedRun(ticket.run.folder)
        yield launch
        passed = launch.passed
    finally:
        _close_log(ticket.run.private)
        print(isolation.finish_run(ticket, passed=passed), file=sys.stderr, flush=True)
        isolation.release_run()
        for name in os.environ.keys() - before.keys():
            del os.environ[name]
        os.environ.update(before)
    if passed:
        stop_if_refused(ticket.run.folder)


def stop_if_refused(folder: Path) -> None:
    """Fail if any process of the run was refused, even if the launcher believes that all passed.

    A launcher that writes a verdict into the run calls this first.
    """
    if guard().recorded_refusals(folder):
        raise SystemExit(guard().REFUSED_EXIT_CODE)


def join_run(database: Path, runtime: Path, installation: Path) -> None:
    """For a server that a launcher starts: check its run and its paths before it imports the app."""
    # The guard lets a process without a marker pass, because that is how the owner starts the app.
    if not guard().activate():
        raise SystemExit("The app is not served outside an isolation run, so nothing was imported or changed")
    guard().require_runtime(runtime, database=database, installation=installation)


def _close_log(private: Path) -> None:
    """Some launchers run the app in this process, and an open log blocks the cleanup on Windows."""
    logger = logging.getLogger("hypertrophy_toolbox")
    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename).is_relative_to(private):
            logger.removeHandler(handler)
            handler.close()
