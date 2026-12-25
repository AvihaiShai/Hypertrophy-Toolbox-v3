"""Serve an app on a port that stays reserved for its run. The only place that serves one for a test.

The owner of a run opens the port with ``ReservedPort`` and hands the open socket to
a separate server process. So the port has two holders, and no other server gets
a request on it while a test client could still send one:

* If the app dies, the owner keeps the port, marks the run as failed and turns
  waiting clients away at once. It never starts the app again.
* If the owner dies, the app sees that its run is over and refuses every request.
  It keeps the port until the test client has gone.
* A browser script that a launcher starts gets the socket too, so the port stays
  taken for as long as that script lives, whatever happens to the others.

The server process loads the current checkout or an archived copy with
``load_app()`` and serves it with ``serve()``, which puts the current run check in
front of all of it. There is no other way to serve and no fallback: an app that
is not the expected one, or that uses other paths, never answers a request.

Run as a script, this file serves the app in one folder unchanged. A launcher with
a fixture of its own calls the two functions from its own server process. Like
``launcher_isolation.py``, this file never imports ``utils`` from this checkout.
"""
from __future__ import annotations

import argparse
import contextlib
import http.client
import importlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import IO, Any

import launcher_isolation

SOCKET_ENV = "HT_SERVER_SOCKET"
REQUESTER_ENV = "HT_SERVER_REQUESTER"
# The owner's app uses 5000. Chromium refuses to open 5060 and 5061. An address leaves 80 out, so it could not be compared.
REFUSED_PORTS = (80, 5000, 5060, 5061)
START_SECONDS = 120
# A Playwright worker whose main process was killed needs up to 30 seconds to stop.
LINGER_SECONDS = 35


# ------------------------------------------------------------------ processes


class Watched:
    """A process that somebody else started. A new process with the same ID is not mistaken for it."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self._gone_since: float | None = None
        self._handle: int | None = None
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._kernel32.OpenProcess.restype = wintypes.HANDLE
            self._kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            synchronize = 0x00100000
            self._handle = self._kernel32.OpenProcess(synchronize, False, pid)
        elif sys.platform == "linux":
            with contextlib.suppress(OSError):
                self._handle = os.pidfd_open(pid)

    def is_alive(self) -> bool:
        if sys.platform == "win32":
            still_running = 0x102
            return bool(self._handle) and self._kernel32.WaitForSingleObject(self._handle, 0) == still_running
        if sys.platform == "linux":
            import select

            return self._handle is not None and not select.select([self._handle], [], [], 0)[0]
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
        return True

    def may_send_requests(self) -> bool:
        """Whether this test client, or a worker it left behind, could still use the port."""
        if self.is_alive():
            return True
        self._gone_since = self._gone_since or time.monotonic()
        return time.monotonic() - self._gone_since < LINGER_SECONDS


def stop(process: subprocess.Popen[Any]) -> None:
    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


# ------------------------------------------------------------- the run's owner


class ReservedPort:
    """An open port on the loopback address, held by this process until ``close()``."""

    def __init__(self, port: int = 0) -> None:
        if port in REFUSED_PORTS:
            raise SystemExit(f"Port {port} is not used for tests: 5000 belongs to the owner's app.")
        while True:
            self.socket = socket.socket()
            if sys.platform == "win32":
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                # Only skips the wait for old connections. A listening port stays exclusive.
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                self.socket.bind(("127.0.0.1", port))
                self.socket.listen(128)
            except OSError as error:
                self.socket.close()
                raise SystemExit(f"Port {port} is in use, so nothing was started: {error}") from None
            self.port: int = self.socket.getsockname()[1]
            if self.port not in REFUSED_PORTS:
                break
            self.socket.close()
        self.url = f"http://127.0.0.1:{self.port}"

    def __enter__(self) -> ReservedPort:
        return self

    def __exit__(self, *_error: object) -> None:
        self.close()

    def close(self) -> None:
        self.socket.close()

    def start(self, command: Sequence[str], environment: dict[str, str], **options: Any) -> subprocess.Popen[Any]:
        """Start *command*, which then holds the port as well."""
        self.socket.set_inheritable(True)
        try:
            if sys.platform == "win32":
                # Only the port, and not the output of whoever waits for this process to end. Python
                # adds the three standard streams, but only if at least one of them is named.
                options.setdefault("stdin", subprocess.DEVNULL)
                options["startupinfo"] = subprocess.STARTUPINFO(
                    lpAttributeList={"handle_list": [self.socket.fileno()]},
                )
            else:
                options["pass_fds"] = (self.socket.fileno(),)
            return subprocess.Popen(command, env=environment, **options)
        finally:
            self.socket.set_inheritable(False)

    def start_server(
        self, command: Sequence[str], environment: dict[str, str], *, requester: int | None = None, **options: Any,
    ) -> subprocess.Popen[Any]:
        """Start the server process. *requester* is the test client, or this process if it starts the client."""
        return self.start(command, {
            **environment, "HT_PORT": str(self.port),
            SOCKET_ENV: str(self.socket.fileno()), REQUESTER_ENV: str(requester or os.getpid()),
        }, **options)

    @contextlib.contextmanager
    def serving_for(
        self, requester: int, command: Sequence[str], environment: dict[str, str], cwd: Path,
    ) -> Iterator[subprocess.Popen[Any]]:
        """The server process for a test client that started this process and reads its output.

        If this process is killed, the app stays until the client has gone, and the client
        waits until nobody holds that output. So the app must not hold it.
        """
        app = self.start_server(
            command, environment, requester=requester, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        assert app.stderr is not None
        output = threading.Thread(target=_relay, args=(app.stderr,), daemon=True)
        output.start()
        try:
            yield app
        finally:
            stop(app)
            output.join(10)

    def turn_away(self, needed: Callable[[], bool]) -> None:
        """Keep the port of a dead app while it is *needed*, so that a waiting client fails at once."""
        self.socket.settimeout(0.2)
        while needed():
            with contextlib.suppress(OSError):
                self.socket.accept()[0].close()


def _relay(stream: IO[bytes]) -> None:
    """Pass the app's stderr on, even when nobody reads it."""
    for line in stream:
        with contextlib.suppress(OSError):
            os.write(2, line)


class RunServer:
    """The app of an owned run, from the owner's side."""

    def __init__(self, run: Any, port: ReservedPort, process: subprocess.Popen[Any]) -> None:
        self.run, self.port, self.process = run, port, process
        self._lost: str | None = None

    @property
    def record(self) -> dict[str, Any] | None:
        """What the server wrote about itself just before it began to answer."""
        try:
            return json.loads((self.run.folder / launcher_isolation.guard().SERVER_NAME).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def wait_until_ready(self, needed: Callable[[], bool] = lambda: True) -> dict[str, Any]:
        """Return the server's record once this very server answers its base address."""
        guard = launcher_isolation.guard()
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise SystemExit(f"The app stopped with code {self.process.returncode} before it answered")
            if not needed():
                raise SystemExit("The program that asked for the app stopped waiting for it")
            record = self.record
            if record is None:
                time.sleep(0.05)
                continue
            connection = http.client.HTTPConnection("127.0.0.1", self.port.port, timeout=30)
            try:
                connection.request("GET", "/", headers={guard.RUN_HEADER: self.run.run_id})
                answer = connection.getresponse()
                own = (answer.getheader(guard.RUN_HEADER), answer.getheader(guard.PROCESS_HEADER))
                if answer.status == 200 and own == (self.run.run_id, str(record["pid"])):
                    return record
                raise SystemExit(f"The app on port {self.port.port} answered with {answer.status} as {own}")
            except (OSError, http.client.HTTPException):
                time.sleep(0.2)
            finally:
                connection.close()
        raise SystemExit(f"The app did not answer within {START_SECONDS} seconds")

    def lost(self) -> str | None:
        """Why the app is gone, or None while it runs. Then the run has failed and is over."""
        if self._lost is None and self.process.poll() is not None:
            guard = launcher_isolation.guard()
            self._lost = f"the app stopped by itself with code {self.process.returncode}"
            guard.fail_run(self.run, guard.SERVER_LOST, self.port.url, self._lost)
            guard.end_run(self.run)
        return self._lost

    def run_client(
        self, command: Sequence[str], environment: dict[str, str], *, timeout: float | None = None, **options: Any,
    ) -> int:
        """Run the browser script and return its exit code. The run fails if the app dies before it ends."""
        client = self.port.start(command, environment, **options)
        deadline = None if timeout is None else time.monotonic() + timeout

        def running() -> bool:
            if deadline is not None and time.monotonic() > deadline:
                raise subprocess.TimeoutExpired(command, timeout or 0)
            return client.poll() is None

        try:
            while True:
                finished, reason = not running(), self.lost()
                if reason:
                    self.port.turn_away(running)
                    raise SystemExit(f"The result of the browser script is not used: {reason}")
                if finished:
                    return client.returncode
                with contextlib.suppress(subprocess.TimeoutExpired):
                    client.wait(0.1)
        finally:
            if client.poll() is None:
                stop(client)


@contextlib.contextmanager
def serving(command: Sequence[str], environment: dict[str, str] | None = None, **options: Any) -> Iterator[RunServer]:
    """For a launcher inside ``isolated_run()``: run the server process *command*, and stop it afterwards."""
    with ReservedPort() as port:
        process = port.start_server(command, dict(os.environ if environment is None else environment), **options)
        try:
            server = RunServer(launcher_isolation.guard().current_run(), port, process)
            server.wait_until_ready()
            yield server
        finally:
            stop(process)


# ---------------------------------------------------------- the server process


def _from_owner() -> tuple[int, int]:
    """The open port and the process ID of the test client, which only the owner of a run hands on."""
    try:
        return int(os.environ[SOCKET_ENV]), int(os.environ[REQUESTER_ENV])
    except (KeyError, ValueError):
        raise SystemExit("This server is started by the owner of a run and cannot be started by hand") from None


def load_app(source: Path, database: Path, runtime: Path) -> Any:
    """Import the app in *source*, prepare its database and return its module.

    Without an active run and its owner nothing is imported, because startup writes to
    the database. It must be that copy with its own ``utils``, and it must use the paths
    of the run. An older one without ``create_app()`` is refused.
    """
    source = source.resolve()
    launcher_isolation.join_run(database, runtime, source)
    _from_owner()
    if not sys.path or sys.path[0] != str(source):
        sys.path.insert(0, str(source))

    def own(name: str) -> Any:
        # Checked first, or Python would run a file of the same name from elsewhere on its search path.
        expected = source.joinpath(*name.split(".")).with_suffix(".py")
        if not expected.is_file():
            raise SystemExit(f"There is no {expected}")
        module = importlib.import_module(name)
        if Path(module.__file__ or "").resolve() != expected:
            raise SystemExit(f"Expected {expected}, not {module.__file__}")
        return module

    app = own("app")
    if not callable(getattr(app, "create_app", None)):
        raise SystemExit(f"The app in {source} is too old to serve: it has no create_app()")
    config, runtime_paths = own("utils.config"), own("utils.runtime_paths")

    def check_paths() -> None:
        used = (Path(config.DB_FILE).resolve(), Path(runtime_paths.runtime_root()).resolve())
        if used != (database.resolve(), runtime.resolve()):
            raise SystemExit(f"The app in {source} uses {used[0]} and {used[1]}, not the paths of this run")

    check_paths()
    startup = own("utils.runtime_init").init_runtime()
    # Startup may decide on another database, for example after a failed migration.
    check_paths()
    snapshot = getattr(startup, "snapshot_path", None)
    if snapshot is not None and not Path(snapshot).resolve().is_relative_to(database.parent.resolve()):
        raise SystemExit(f"The app in {source} wrote a backup outside this run: {snapshot}")
    return app


def served_url() -> str:
    """For the server process: the address it will answer on."""
    return f"http://127.0.0.1:{os.environ['HT_PORT']}"


def serve(application: Any, source: Path, database: Path, runtime: Path) -> None:
    """Answer requests for *application* on the owner's port until this process is stopped."""
    guard = launcher_isolation.guard()
    descriptor, requester_pid = _from_owner()
    requester = Watched(requester_pid)
    from werkzeug.serving import make_server

    run = guard.current_run()
    server = make_server("127.0.0.1", 0, guard.RunCheck(application, harness=True), threaded=True, fd=descriptor)
    with open(run.folder / guard.SERVER_NAME, "x", encoding="utf-8") as stream:
        json.dump({
            "pid": os.getpid(), "port": server.port, "source": str(source.resolve()),
            "database": str(database.resolve()), "runtime": str(runtime.resolve()),
        }, stream)
    threading.Thread(target=_leave_after, args=(requester,), daemon=True).start()
    server.serve_forever()


def _leave_after(requester: Watched) -> None:
    """Free the port once the test client is gone, in case the owner did not live to do it."""
    while requester.may_send_requests():
        time.sleep(0.2)
    os._exit(1)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True)
    source = parser.parse_args(argv).source
    # This file's folder must not provide a module that the served copy lacks.
    sys.path[0] = str(source.resolve())
    database, runtime = Path(os.environ["DB_FILE"]), Path(os.environ["HT_RUNTIME_DIR"])
    app = load_app(source, database, runtime)
    # What app.main() does after startup: close the database properly when asked to stop.
    getattr(app, "_register_shutdown_cleanup", lambda: None)()
    serve(app.create_app(), source, database, runtime)


if __name__ == "__main__":
    main()
