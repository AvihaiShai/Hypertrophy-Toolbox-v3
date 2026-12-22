"""The local fast lane splits the guard-hook file by PowerShell host, and nothing else."""
from types import SimpleNamespace
from typing import Any, cast

from tests.conftest import pytest_xdist_make_scheduler
from tests.guard_scheduling import GUARD_FILE


class Worker:
    shutting_down = False

    def __init__(self):
        self.gateway = SimpleNamespace(id=str(id(self)))
        self.sent = []

    def send_runtest_some(self, indexes):
        self.sent.extend(indexes)

    def shutdown(self):
        self.shutting_down = True


def config(dist):
    values = {"dist": dist, "tx": ["3*popen"]}
    return SimpleNamespace(getvalue=values.__getitem__, option=SimpleNamespace(loadscopereorder=True))


def test_guard_cases_get_one_worker_per_host_and_other_files_stay_whole():
    powershell = [
        f"{GUARD_FILE}::test_guard_outcome[pwsh -c 'git push'-agent-deny-powershell]",
        f"{GUARD_FILE}::test_guard_outcome[git status-main-allow-powershell]",
        f"{GUARD_FILE}::test_unknown_command_field_is_still_inspected[powershell]",
        f"{GUARD_FILE}::test_hook_source_is_ascii_with_bom[guard.ps1]",
    ]
    pwsh = [
        f"{GUARD_FILE}::test_guard_outcome[powershell -c 'git push'-agent-deny-pwsh]",
        f"{GUARD_FILE}::test_guard_outcome[git status-main-allow-pwsh]",
        f"{GUARD_FILE}::test_unknown_command_field_is_still_inspected[pwsh]",
    ]
    # Three cases per host: a worker holding fewer would be handed the other half too, hiding a split.
    other = [f"tests/test_other.py::test_{n}[{host}]" for n in range(3) for host in ("powershell", "pwsh")]
    collection = [nodeid for pair in zip(powershell, pwsh) for nodeid in pair] + powershell[3:] + other

    scheduler = cast(Any, pytest_xdist_make_scheduler(config("loadfile"), None))
    workers = [Worker() for _ in range(3)]
    for worker in workers:
        scheduler.add_node(worker)
    for worker in workers:
        scheduler.add_node_collection(worker, collection)
    scheduler.schedule()

    shares = {frozenset(collection[i] for i in worker.sent) for worker in workers}
    assert shares == {frozenset(powershell), frozenset(pwsh), frozenset(other)}
    assert pytest_xdist_make_scheduler(config("load"), None) is None
