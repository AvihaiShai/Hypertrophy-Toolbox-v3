"""``scripts/routine_review_owner_check.py`` (#871, Plan v2 D5).

Where Plan v2 leaves the interface open, these tests read it as follows:

* ``main()`` parses ``sys.argv``; its exit status is its return value, or the
  code of the ``SystemExit`` it raises.
* ``fetch_review(base_url)`` returns the parsed JSON body of
  ``GET /api/routine_review``, envelope included. The tests replace it, so
  nothing reaches the network.
* An unresolved row is an ``exercises[]`` entry whose ``status`` is
  ``not_counted`` or ``partly_credited`` (D3 step 6).
* The run ends with two summary lines after the per-row lines. Only the first
  may leave the owner's terminal (C3)::

      unresolved_appearances=N affected_sets=M
      local only: unaccepted=K mapping_version=V
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts import routine_review_owner_check as owner_check
from tests.routine_review_support import add_exercise, add_plan_row

VERSION = "abc123def456"
OTHER_VERSION = "000000000000"
ROUTINE = "Synthetic Routine A"
COUNTS_LINE = re.compile(r"^unresolved_appearances=(\d+) affected_sets=(\d+)$")
LOCAL_LINE = re.compile(r"^local only: unaccepted=(\d+) mapping_version=(\S+)$")


def _exercise(
    plan_row_id: int,
    exercise: str,
    sets: int,
    *,
    status: str = "credited",
    resolution: str = "exact",
    mismatch_fields: tuple[str, ...] = (),
    unknown: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "plan_row_id": plan_row_id,
        "exercise": exercise,
        "routine": ROUTINE,
        "sets": sets,
        "status": status,
        "resolution": resolution,
        "mismatch_fields": list(mismatch_fields),
        "source": None if resolution == "none" else "synthetic test entry",
        "utility_basis": "catalog",
        "roles": {
            "direct": [],
            "indirect": [],
            "reviewed_zero": [],
            "unknown": list(unknown),
            "remaining": None if resolution == "none" else "zero",
        },
    }


CREDITED = _exercise(1, "Synthetic Cable Row", 3)
NO_ENTRY = _exercise(2, "Synthetic Unmapped Lunge", 2, status="not_counted", resolution="none")
FIELDS_DIFFER = _exercise(
    3, "Synthetic Edited Press", 4, status="not_counted", resolution="none",
    mismatch_fields=("equipment", "movement_pattern"),
)
PARTLY = _exercise(4, "Synthetic Lever Row", 3, status="partly_credited", unknown=("Biceps",))
UNRESOLVED_NAMES = ("Synthetic Unmapped Lunge", "Synthetic Edited Press", "Synthetic Lever Row")
ALL_NAMES = ("Synthetic Cable Row", *UNRESOLVED_NAMES, ROUTINE)


def _body(*rows: dict[str, Any], version: str = VERSION) -> dict[str, Any]:
    unresolved = [row for row in rows if row["status"] != "credited"]
    not_counted = [row for row in rows if row["resolution"] == "none"]
    return {
        "ok": True,
        "status": "success",
        "data": {
            "mapping_version": version,
            "scope": {"kind": "all", "routine": None, "routines": [ROUTINE] if rows else []},
            "prescribed_sets": sum(row["sets"] for row in rows),
            "incomplete": bool(not_counted),
            "not_counted": {"rows": len(not_counted), "sets": sum(row["sets"] for row in not_counted)},
            "unresolved": {
                "appearances": len(unresolved),
                "affected_sets": sum(row["sets"] for row in unresolved),
            },
            "muscles": [],
            "exercises": list(rows),
            "excluded": [],
            "unsupported_format": [],
        },
    }


def _run(monkeypatch, capsys, body: dict[str, Any], *args: str) -> tuple[int, list[str], list[str]]:
    """Run ``main()``; return its exit status, its non-blank output lines and the fetched URLs."""
    fetched: list[str] = []

    def fetch_review(base_url: str) -> dict[str, Any]:
        fetched.append(base_url)
        return body

    monkeypatch.setattr(owner_check, "fetch_review", fetch_review)
    monkeypatch.setattr(sys, "argv", ["routine_review_owner_check.py", *args])
    # Drop what the test printed before the run, such as the app's logging errors
    # when another process holds logs/app.log during a rollover.
    capsys.readouterr()
    code: object
    try:
        code = owner_check.main()
    except SystemExit as exit_:
        code = exit_.code
    captured = capsys.readouterr()
    lines = [line for line in (captured.out + captured.err).splitlines() if line.strip()]
    status = 0 if code is None else code if isinstance(code, int) else 1
    return status, lines, fetched


def _accepted(tmp_path: Path, *names: str) -> Path:
    path = tmp_path / "outside-repo" / "accepted.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{name}\n" for name in names), encoding="utf-8")
    return path


def _summary(lines: list[str]) -> tuple[str, str, str, str]:
    """(appearances, affected sets, unaccepted, mapping_version) from the two closing lines."""
    assert len(lines) >= 2, lines
    counts, local = COUNTS_LINE.match(lines[-2]), LOCAL_LINE.match(lines[-1])
    assert counts and local, lines[-2:]
    appearances, affected_sets = counts.groups()
    unaccepted, version = local.groups()
    return appearances, affected_sets, unaccepted, version


def _has_summary(lines: list[str]) -> bool:
    return any(COUNTS_LINE.match(line) or LOCAL_LINE.match(line) for line in lines)


def test_the_script_imports_only_the_standard_library():
    source = Path(str(owner_check.__file__)).read_text(encoding="utf-8")
    imported: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import"
            imported.append(node.module or "")

    assert imported, "no import statement found; the check would be vacuous"
    roots = {name.split(".")[0] for name in imported}
    assert roots & {"app", "routes", "utils"} == set()
    assert sorted(roots - set(sys.stdlib_module_names) - {"__future__"}) == []


def test_expected_version_is_required(monkeypatch, capsys):
    status, lines, fetched = _run(monkeypatch, capsys, _body(NO_ENTRY))

    assert status == 2
    assert fetched == []
    assert not _has_summary(lines)


def test_a_version_mismatch_exits_2_with_one_line_and_no_counts(monkeypatch, capsys):
    status, lines, _ = _run(
        monkeypatch, capsys, _body(CREDITED, NO_ENTRY, FIELDS_DIFFER, PARTLY),
        "--expected-version", OTHER_VERSION,
    )

    assert status == 2
    assert len(lines) == 1, lines
    assert VERSION in lines[0] and OTHER_VERSION in lines[0]
    assert "unresolved_appearances" not in lines[0] and "affected_sets" not in lines[0]
    assert "unaccepted" not in lines[0]
    assert not any(name in lines[0] for name in ALL_NAMES)


@pytest.mark.parametrize(
    ("accepted", "expected_status", "unaccepted"),
    [
        ((), "fail", 3),
        (UNRESOLVED_NAMES[:2], "fail", 1),
        (UNRESOLVED_NAMES, 0, 0),
    ],
    ids=["none-accepted", "one-left", "all-accepted"],
)
def test_exit_status_is_0_only_when_every_unresolved_exercise_is_accepted(
    monkeypatch, capsys, tmp_path, accepted, expected_status, unaccepted
):
    args = ["--expected-version", VERSION]
    if accepted:
        args += ["--accepted", str(_accepted(tmp_path, *accepted))]

    status, lines, _ = _run(monkeypatch, capsys, _body(CREDITED, NO_ENTRY, FIELDS_DIFFER, PARTLY), *args)

    if expected_status == "fail":
        assert status != 0
    else:
        assert status == expected_status
    assert int(_summary(lines)[2]) == unaccepted


def test_a_matching_plan_with_nothing_unresolved_exits_0(monkeypatch, capsys):
    status, lines, _ = _run(monkeypatch, capsys, _body(CREDITED), "--expected-version", VERSION)

    assert status == 0
    assert _summary(lines) == ("0", "0", "0", VERSION)


@pytest.mark.parametrize("missing", ["mapping_version", "unresolved"])
def test_a_body_without_the_fields_the_check_reads_is_rejected(monkeypatch, capsys, missing):
    body = _body(NO_ENTRY)
    del body["data"][missing]

    status, lines, _ = _run(monkeypatch, capsys, body, "--expected-version", VERSION)

    assert status != 0
    assert not _has_summary(lines)


def test_the_aggregate_line_carries_the_counts_and_no_names(monkeypatch, capsys):
    _, lines, _ = _run(
        monkeypatch, capsys, _body(CREDITED, NO_ENTRY, FIELDS_DIFFER, PARTLY),
        "--expected-version", VERSION,
    )

    assert _summary(lines) == ("3", "9", "3", VERSION)
    assert not any(name in line for line in lines[-2:] for name in ALL_NAMES)


def test_only_the_two_counts_are_on_the_publishable_summary_line(monkeypatch, capsys, tmp_path):
    accepted = _accepted(tmp_path, "Synthetic Unmapped Lunge")
    _, lines, _ = _run(
        monkeypatch, capsys, _body(CREDITED, NO_ENTRY, FIELDS_DIFFER, PARTLY),
        "--expected-version", VERSION, "--accepted", str(accepted),
    )

    counts_line, local_line = lines[-2:]
    assert COUNTS_LINE.fullmatch(counts_line), counts_line
    assert "unaccepted" not in counts_line
    assert "mapping_version" not in counts_line and VERSION not in counts_line
    assert not any(name in counts_line for name in ALL_NAMES)
    assert [line for line in lines if "unaccepted" in line] == [local_line]
    assert local_line.startswith("local only:")


def test_each_unresolved_row_names_its_reason_without_catalog_values(monkeypatch, capsys):
    _, lines, _ = _run(
        monkeypatch, capsys, _body(CREDITED, NO_ENTRY, FIELDS_DIFFER, PARTLY),
        "--expected-version", VERSION,
    )

    def line_for(name: str) -> str:
        found = [line for line in lines if name in line]
        assert len(found) == 1, (name, lines)
        return found[0]

    assert "no reviewed entry" in line_for("Synthetic Unmapped Lunge")
    assert re.search(r"catalog fields differ: equipment\W+movement_pattern\s*$", line_for("Synthetic Edited Press"))
    assert "Biceps" in line_for("Synthetic Lever Row")
    assert not any("Synthetic Cable Row" in line for line in lines)


def test_the_check_writes_no_file(monkeypatch, capsys, tmp_path):
    accepted = _accepted(tmp_path, "Synthetic Unmapped Lunge")
    working = tmp_path / "cwd"
    working.mkdir()
    monkeypatch.chdir(working)
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    _run(
        monkeypatch, capsys, _body(NO_ENTRY, PARTLY),
        "--expected-version", VERSION, "--accepted", str(accepted),
    )

    assert {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()} == before
    assert sorted(tmp_path.rglob("*")) == sorted([accepted.parent, accepted, working])


@pytest.mark.parametrize(
    ("args", "url"),
    [((), "http://127.0.0.1:5000"), (("--base-url", "http://127.0.0.1:5123"), "http://127.0.0.1:5123")],
    ids=["default", "explicit"],
)
def test_the_check_reads_the_running_app(monkeypatch, capsys, args, url):
    _, _, fetched = _run(monkeypatch, capsys, _body(CREDITED), "--expected-version", VERSION, *args)

    assert fetched == [url]


def test_a_real_review_body_passes_through_the_check(client, clean_db, monkeypatch, capsys, tmp_path):
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_exercise(clean_db, "Synthetic Unmapped Step Up")
    add_plan_row(clean_db, ROUTINE, "Synthetic Unmapped Lunge", 2)
    add_plan_row(clean_db, "Synthetic Routine B", "Synthetic Unmapped Step Up", 3)
    response = client.get("/api/routine_review")
    assert response.status_code == 200
    body = response.get_json()
    version = body["data"]["mapping_version"]

    status, lines, _ = _run(monkeypatch, capsys, body, "--expected-version", version)
    accepted = _accepted(tmp_path, "Synthetic Unmapped Lunge", "Synthetic Unmapped Step Up")
    accepted_status, accepted_lines, _ = _run(
        monkeypatch, capsys, body, "--expected-version", version, "--accepted", str(accepted)
    )

    assert status != 0
    assert _summary(lines) == ("2", "5", "2", version)
    assert accepted_status == 0
    assert _summary(accepted_lines) == ("2", "5", "0", version)
