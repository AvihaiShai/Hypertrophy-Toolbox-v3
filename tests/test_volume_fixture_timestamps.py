"""The Volume fixture timestamp script writes only to owned plans in a disposable database.

`e2e/scripts/set_volume_fixture_timestamps.py` gives the Volume History cutoff specs
(#761) tied and ordered `created_at` values for plans they just saved through the public
API. These tests hold its refusals: the Backup fixture's scratch-database checks it
reuses, the layout of an isolation run, and the per-plan ownership checks
that share one transaction with the update. Every database here is a copy of the real
schema under a stand-in `artifacts/` in the pytest temp directory, and plans are saved
and read through the app's own routes, as the spec does.
"""
from __future__ import annotations

from contextlib import closing
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

from flask.testing import FlaskClient
import pytest

from tests.generation_client import pinned_client
import utils.config
from e2e.scripts import set_volume_fixture_timestamps as volume

backup = volume.backup_fixture
SCRIPT = Path(__file__).resolve().parents[1] / "e2e" / "scripts" / "set_volume_fixture_timestamps.py"
LANE_VARIABLES = ("PW_REUSE_SERVER", "PW_DB_PATH", "DB_FILE", "TEST_ARTIFACTS_DIR", "HT_RUNTIME_DIR")
TIE = "2026-01-01 00:00:00"
LATER = "2026-01-01 00:00:01"
# The same two instants as the API reports them.
TIE_API = "Thu, 01 Jan 2026 00:00:00 GMT"
LATER_API = "Thu, 01 Jan 2026 00:00:01 GMT"
CANONICAL = "Volume fixture requires a canonical, disposable Playwright database"
OWNED_CONTENT = "training_days, mode or is_active differ from the expected plan"
OWNED_MUSCLES = "muscle rows differ from the expected plan"


@pytest.fixture
def artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in repository `artifacts/`, with every lane variable unset."""
    # Resolved, because a Windows temp directory can be an 8.3 short path.
    root = tmp_path.resolve() / "artifacts"
    (root / "e2e").mkdir(parents=True)
    monkeypatch.setattr(backup, "ARTIFACTS", root)
    monkeypatch.setattr(backup, "DEFAULT_DB", root / "e2e" / "database.e2e.db")
    for name in LANE_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return root


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The production app; each request opens whatever `utils.config.DB_FILE` names then.

    That starts as an unbuilt scratch file, so a request made before `build()` fails
    there instead of reaching the runtime database.
    """
    monkeypatch.setattr(utils.config, "DB_FILE", str(tmp_path / "unbuilt.db"))
    from app import create_app

    with create_app(config_overrides={"TESTING": True, "WTF_CSRF_ENABLED": False}).test_client() as client:
        yield client


def save(api: FlaskClient, **options: object) -> int:
    response = api.post("/api/save_volume_plan", json=options)
    assert response.status_code == 200
    return response.get_json()["data"]["plan_id"]


def build(path: Path, template: Path, api: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Save four plans through the public save route; the first is active."""
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(template, path)
    monkeypatch.setattr(utils.config, "DB_FILE", str(path))
    api = pinned_client(api.application)
    return {
        "active": save(api, volumes={"Chest": 7, "Biceps": 4}, activate=True),
        "sparse": save(api, volumes={"Chest": 9, "Biceps": 5}),
        "advanced": save(api, volumes={"Chest": 12, "Quadriceps": 10, "Hamstrings": 8}, training_days=4, mode="advanced"),
        "bystander": save(api, volumes={"Chest": 12}),
    }


@pytest.fixture
def database(artifacts, schema_template, api, monkeypatch) -> tuple[Path, dict[str, int]]:
    path = backup.DEFAULT_DB
    return path, build(path, schema_template, api, monkeypatch)


def read_plan(api: FlaskClient, plan_id: int) -> dict:
    response = api.get(f"/api/volume_plan/{plan_id}")
    assert response.status_code == 200
    return response.get_json()["data"]


def entry(api: FlaskClient, plan_id: int, new_created_at: object, **overrides: object) -> dict[str, object]:
    """What the spec sends: the plan as the detail API reports it, plus the timestamp to store."""
    plan = read_plan(api, plan_id)
    payload: dict[str, object] = {
        "id": plan_id,
        "api_created_at": plan["created_at"],
        "new_created_at": new_created_at,
        "training_days": plan["training_days"],
        "mode": plan["mode"],
        "is_active": plan["is_active"],
        "muscles": {muscle: row["weekly_sets"] for muscle, row in plan["volumes"].items()},
    }
    payload.update(overrides)
    return payload


def run(payload: object, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    code = volume.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def state(path: Path) -> tuple[bytes, list[tuple[object, ...]], list[tuple[object, ...]]]:
    content = path.read_bytes()
    with closing(sqlite3.connect(path)) as connection:
        plans = connection.execute(
            "SELECT id, training_days, created_at, mode, is_active FROM volume_plans ORDER BY id"
        ).fetchall()
        muscles = connection.execute("SELECT * FROM muscle_volumes ORDER BY id").fetchall()
    return content, plans, muscles


def assert_refused(
    path: Path, payload: object, message: str,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    before = state(path)
    code, out, err = run(payload, monkeypatch, capsys)
    assert (code, out) == (1, "")
    assert message in err
    assert state(path) == before


def test_stores_tied_and_ordered_timestamps_on_the_named_plans_only(database, api, monkeypatch, capsys):
    path, ids = database
    _, plans_before, muscles_before = state(path)
    payload = [entry(api, ids["active"], TIE), entry(api, ids["sparse"], TIE), entry(api, ids["advanced"], LATER)]

    code, out, err = run(payload, monkeypatch, capsys)

    assert (code, err) == (0, "")
    assert json.loads(out) == {"database": str(path), "updated": [
        {"id": ids["active"], "created_at": TIE, "api_created_at": TIE_API},
        {"id": ids["sparse"], "created_at": TIE, "api_created_at": TIE_API},
        {"id": ids["advanced"], "created_at": LATER, "api_created_at": LATER_API},
    ]}
    pinned = {ids["active"]: TIE, ids["sparse"]: TIE, ids["advanced"]: LATER}
    _, plans_after, muscles_after = state(path)
    assert plans_after == [
        (plan_id, days, pinned.get(plan_id, created_at), mode, active)
        for plan_id, days, created_at, mode, active in plans_before
    ]
    assert muscles_after == muscles_before
    history = api.get("/api/volume_history").get_json()["data"]
    assert [history[str(ids[name])]["created_at"] for name in ("active", "sparse", "advanced")] == [
        TIE_API, TIE_API, LATER_API,
    ]


@pytest.mark.parametrize("lane", ["isolation run", "run root"])
def test_accepts_the_isolation_run_and_run_root_layouts(lane, artifacts, schema_template, api, monkeypatch, capsys):
    if lane == "isolation run":
        # What playwright.config.ts gives every session.
        path = artifacts / "e2e" / "run-1" / "private" / "data" / "database.db"
        monkeypatch.setattr(backup, "isolation_run_folder", lambda: artifacts / "e2e" / "run-1")
    else:
        run_root = artifacts / "run"
        path = run_root / "database.db"
        monkeypatch.setenv("TEST_ARTIFACTS_DIR", str(run_root))
        monkeypatch.setenv("HT_RUNTIME_DIR", str(run_root / "runtime"))
    monkeypatch.setenv("PW_DB_PATH", str(path))
    ids = build(path, schema_template, api, monkeypatch)

    code, out, err = run([entry(api, ids["sparse"], TIE)], monkeypatch, capsys)

    assert (code, err) == (0, "")
    assert json.loads(out) == {"database": str(path), "updated": [
        {"id": ids["sparse"], "created_at": TIE, "api_created_at": TIE_API},
    ]}


def test_refuses_a_reused_server(database, api, monkeypatch, capsys):
    path, ids = database
    monkeypatch.setenv("PW_REUSE_SERVER", "1")
    assert_refused(path, [entry(api, ids["sparse"], TIE)],
                   "Volume fixture requires a newly started Playwright server", monkeypatch, capsys)


def test_refuses_an_isolation_run_outside_artifacts(artifacts, schema_template, api, monkeypatch, capsys):
    run_folder = artifacts.parent / "outside"
    path = run_folder / "private" / "data" / "database.db"
    monkeypatch.setattr(backup, "isolation_run_folder", lambda: run_folder)
    monkeypatch.setenv("PW_DB_PATH", str(path))
    ids = build(path, schema_template, api, monkeypatch)
    assert_refused(path, [entry(api, ids["sparse"], TIE)], CANONICAL, monkeypatch, capsys)


@pytest.mark.parametrize("name", ["run-2/private/data/database.db", "run-1/private/data/other.db"])
def test_refuses_another_database_than_the_runs_own(name, artifacts, schema_template, api, monkeypatch, capsys):
    path = artifacts / "e2e" / name
    ids = build(path, schema_template, api, monkeypatch)
    monkeypatch.setattr(backup, "isolation_run_folder", lambda: artifacts / "e2e" / "run-1")
    monkeypatch.setenv("PW_DB_PATH", str(path))
    assert_refused(path, [entry(api, ids["sparse"], TIE)],
                   "Volume fixture accepts only the default, isolation-run or run-root Playwright database",
                   monkeypatch, capsys)


def test_refuses_a_hard_linked_database(database, api, monkeypatch, capsys):
    path, ids = database
    # Read first: the app itself refuses a hard-linked database in a test process.
    payload = [entry(api, ids["sparse"], TIE)]
    os.link(path, path.with_name("alias.db"))
    assert_refused(path, payload, CANONICAL, monkeypatch, capsys)


def test_refuses_db_file_naming_another_database(database, api, monkeypatch, capsys):
    path, ids = database
    other = path.with_name("other.db")
    shutil.copyfile(path, other)
    monkeypatch.setenv("DB_FILE", str(other))
    assert_refused(path, [entry(api, ids["sparse"], TIE)],
                   "DB_FILE and PW_DB_PATH must identify the same scratch database", monkeypatch, capsys)


def test_refuses_an_unknown_plan(database, api, monkeypatch, capsys):
    path, ids = database
    unknown = entry(api, ids["sparse"], TIE, id=max(ids.values()) + 1000)
    assert_refused(path, [unknown], "is not exactly one volume_plans row", monkeypatch, capsys)


def test_refuses_a_plan_named_twice(database, api, monkeypatch, capsys):
    path, ids = database
    assert_refused(path, [entry(api, ids["active"], TIE), entry(api, ids["active"], LATER)],
                   f"Plan {ids['active']} appears more than once in the input", monkeypatch, capsys)


@pytest.mark.parametrize("reported", ["Sat, 01 Jan 2000 00:00:00 GMT", "stored text"])
def test_refuses_a_stale_api_timestamp_and_writes_none_of_the_batch(reported, database, api, monkeypatch, capsys):
    path, ids = database
    if reported == "stored text":
        # The database's own text is not what the API reported.
        reported = next(row[2] for row in state(path)[1] if row[0] == ids["sparse"])
    payload = [entry(api, ids["active"], TIE), entry(api, ids["sparse"], TIE, api_created_at=reported)]
    assert_refused(path, payload, f"Plan {ids['sparse']}: stored created_at", monkeypatch, capsys)


@pytest.mark.parametrize(("plan", "overrides", "message"), [
    ("active", {"muscles": {"Chest": 7}}, OWNED_MUSCLES),
    ("active", {"muscles": {"Chest": 7, "Biceps": 4, "Triceps": 3}}, OWNED_MUSCLES),
    ("active", {"muscles": {"Chest": 7, "Biceps": 5}}, OWNED_MUSCLES),
    ("active", {"is_active": False}, OWNED_CONTENT),
    ("sparse", {"is_active": True}, OWNED_CONTENT),
    ("advanced", {"mode": "basic"}, OWNED_CONTENT),
    ("advanced", {"training_days": 3}, OWNED_CONTENT),
], ids=["missing row", "extra row", "other sets", "active as inactive", "inactive as active", "mode", "days"])
def test_refuses_a_plan_whose_content_differs(plan, overrides, message, database, api, monkeypatch, capsys):
    path, ids = database
    assert_refused(path, [entry(api, ids[plan], TIE, **overrides)], message, monkeypatch, capsys)


@pytest.mark.parametrize("timestamp", [
    "2026-03-08T02:30:00", "2026-03-08 02:30", "2026-03-08 02:30:00Z", "2026-03-08 02:30:00.000",
    "2026-3-8 02:30:00", "2026-02-30 00:00:00", "2026-03-08 24:00:00", TIE_API, "", 1772937000,
])
def test_refuses_a_new_timestamp_not_in_the_stored_format(timestamp, database, api, monkeypatch, capsys):
    path, ids = database
    assert_refused(path, [entry(api, ids["sparse"], timestamp)], "is not UTC 'YYYY-MM-DD HH:MM:SS'", monkeypatch, capsys)


def test_backup_fixture_accepts_the_same_databases(artifacts, monkeypatch):
    default = backup.DEFAULT_DB
    default.write_bytes(b"")
    assert backup.scratch_database() == volume.volume_database() == default

    path = artifacts / "e2e" / "run-1" / "private" / "data" / "database.db"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")
    monkeypatch.setenv("PW_DB_PATH", str(path))
    with pytest.raises(KeyError, match="TEST_ARTIFACTS_DIR"):
        backup.scratch_database()
    monkeypatch.setattr(backup, "isolation_run_folder", lambda: artifacts / "e2e" / "run-1")
    assert backup.scratch_database() == volume.volume_database() == path


def test_command_line_refusal_exits_one_before_opening_a_database(tmp_path):
    """The spec runs the file as a script; its sibling import and exit status must hold there too."""
    env = {name: value for name, value in os.environ.items() if name.upper() not in LANE_VARIABLES}
    env.update(PW_REUSE_SERVER="1", PW_DB_PATH=str(tmp_path / "absent.db"))
    payload = [{"id": 1, "api_created_at": TIE_API, "new_created_at": LATER, "training_days": 3,
                "mode": "basic", "is_active": False, "muscles": {"Chest": 12}}]
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT)], input=json.dumps(payload),
        capture_output=True, text=True, env=env, timeout=60, check=False,
    )
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.strip() == "Refused: Volume fixture requires a newly started Playwright server"
