"""The multi-route frame runner reports every route and refuses bad input before any runs.

`e2e/scripts/run_frame_routes.py` is the one command of the advisory Frame Check
workflow (#775). These tests hold its loop without a browser: the route runner and
the Git lookup are passed in.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest

from e2e.scripts import run_frame_check as frame
from e2e.scripts import run_frame_routes as routes

E2E = Path(__file__).resolve().parents[1] / "e2e"


def _refuse_route(route: str) -> int:
    pytest.fail(f"Unexpected route run: {route}")


def _refuse_lookup(ref: str) -> bool:
    pytest.fail(f"Unexpected Git lookup: {ref}")


def test_an_empty_selection_runs_every_registered_route_in_order(tmp_path: Path) -> None:
    ran: list[str] = []
    summary = tmp_path / "summary.md"

    code = routes.main(["--routes", "", "--summary-file", str(summary)],
                       runner=lambda route: ran.append(route) or 0, resolves=lambda ref: True)

    assert code == 0
    assert ran == list(frame.ROUTES)
    text = summary.read_text(encoding="utf-8")
    assert f"{len(frame.ROUTES)} of {len(frame.ROUTES)} routes passed" in text
    assert text.count("| pass | 0 |") == len(frame.ROUTES)


def test_a_failed_route_between_two_passing_routes_still_runs_the_last_one(tmp_path: Path) -> None:
    ran: list[str] = []
    rows_already_written: list[int] = []
    summary = tmp_path / "summary.md"

    def runner(route: str) -> int:
        ran.append(route)
        rows_already_written.append(summary.read_text(encoding="utf-8").count("| `"))
        return 3 if route == "workout_plan" else 0

    code = routes.main(["--routes", "home,workout_plan,backup", "--summary-file", str(summary)],
                       runner=runner, resolves=lambda ref: True)

    assert code == 1
    assert ran == ["home", "workout_plan", "backup"]
    # Each finished route is in the summary before the next one starts.
    assert rows_already_written == [0, 1, 2]
    rows = [line for line in summary.read_text(encoding="utf-8").splitlines() if line.startswith("| `")]
    assert [row.split(" | ")[:3] for row in rows] == [
        ["| `home`", "pass", "0"],
        ["| `workout_plan`", "FAIL", "3"],
        ["| `backup`", "pass", "0"],
    ]
    assert "2 of 3 routes passed" in summary.read_text(encoding="utf-8")


@pytest.mark.parametrize(("selection", "reason"), [
    ("home,not_a_route", "not a registered route: 'not_a_route'"),
    ("home,,backup", "not a registered route: ''"),
    ("home,backup,home", "a route is listed more than once"),
])
def test_a_bad_selection_is_refused_before_any_route_runs(tmp_path: Path, selection: str, reason: str) -> None:
    summary = tmp_path / "summary.md"

    code = routes.main(["--routes", selection, "--summary-file", str(summary)],
                       runner=_refuse_route, resolves=_refuse_lookup)

    assert code == 2
    assert summary.read_text(encoding="utf-8") == f"Frame check did not start: {reason}.\n"


def test_a_missing_control_commit_is_refused_before_any_route_runs(tmp_path: Path) -> None:
    looked_up: list[str] = []
    summary = tmp_path / "summary.md"

    code = routes.main(["--routes", "home", "--summary-file", str(summary)],
                       runner=_refuse_route, resolves=lambda ref: looked_up.append(ref) or False)

    assert code == 2
    assert looked_up == ["8b023d1a"]
    assert "commit 8b023d1a does not resolve" in summary.read_text(encoding="utf-8")


def test_the_checked_commit_is_the_one_the_workout_plan_check_reads() -> None:
    check = (E2E / "workout-plan-frame.check.ts").read_text(encoding="utf-8")
    assert re.findall(r"^const CONTROL = '([0-9a-f]+)';$", check, flags=re.M) == [routes.ORDINARY_RUN_REF]


def test_a_route_runs_the_single_route_launcher_and_returns_its_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def run(command: list[str], **options: object) -> SimpleNamespace:
        calls.append((command, options))
        return SimpleNamespace(returncode=3)

    monkeypatch.setattr(routes.subprocess, "run", run)

    assert routes.run_route("home") == 3
    assert calls == [(
        [sys.executable, "-B", str(E2E / "scripts" / "run_frame_check.py"), "--route", "home"],
        {"cwd": frame.REPO, "check": False},
    )]


def test_the_git_lookup_tells_a_present_commit_from_an_absent_one() -> None:
    assert routes.commit_resolves("HEAD") is True
    assert routes.commit_resolves("0" * 40) is False


def test_the_selection_defaults_to_the_workflow_input(monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[str] = []
    monkeypatch.setenv("FRAME_ROUTES", "fatigue")

    assert routes.main([], runner=lambda route: ran.append(route) or 0, resolves=lambda ref: True) == 0
    assert ran == ["fatigue"]
