"""Every write must carry the generation of the page that sends it (#1029).

A refusal is checked twice: the exact reply, and the whole database read back on
a separate connection. ``state()`` covers every table, the ID counters and the
stored generation.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from uuid import uuid4

import pytest

import utils.config
from tests.generation_client import pinned_client
from utils.auto_backup import AUTO_BACKUP_KEEP
from utils.database import DatabaseHandler
from utils.reset_generation import initialize_reset_generation
from utils.schema_snapshot import schema_fingerprint

HEADER = "X-HT-Generation"
ERASE_BODY = {"confirm": "ERASE_ALL_DATA"}
STALE = (409, "STALE_GENERATION", "This page is out of date. Refresh it before making changes.")
UNAVAILABLE = (
    503, "GENERATION_UNAVAILABLE", "Restart the app, then refresh this page before making changes.",
)
READ_ONLY = {
    "/filter_exercises", "/get_exercise_suggestions", "/get_current_value", "/session_summary",
    "/api/routine_review", "/api/calculate_volume", "/api/export_volume_excel", "/export_summary",
    "/export_large_dataset",
}
FIRST_PROFILE = {"gender": "M", "age": 34, "height_cm": 180, "weight_kg": 80}
SECOND_PROFILE = {"gender": "F", "age": 40, "height_cm": 165, "weight_kg": 60}


def state():
    with DatabaseHandler() as db:
        return schema_fingerprint(db.connection)


def rows(query):
    with DatabaseHandler() as db:
        return db.fetch_all(query)


def run(statement, params=None):
    with DatabaseHandler() as db:
        db.execute_query(statement, params)


def assert_refused(response, refusal):
    status, code, message = refusal
    assert response.status_code == status, response.text
    body = response.get_json()
    request_id = body["error"].pop("requestId")
    assert isinstance(request_id, str) and request_id
    assert body.pop("requestId", request_id) == request_id
    assert body == {
        "ok": False, "status": "error", "message": message, "error": {"code": code, "message": message},
    }


def assert_ok(response):
    assert response.status_code == 200, response.text
    return response.get_json()


def error_code(response):
    return response.get_json()["error"]["code"] if response.status_code >= 400 and response.is_json else None


def erase(client):
    return client.post("/erase-data", json=ERASE_BODY)


def save_backup(client, name):
    return assert_ok(client.post("/api/backups", json={"name": name}))["data"]["id"]


# --- A page that was open before the erase -----------------------------------------


@pytest.mark.parametrize("method, url, body", [
    ("DELETE", "/api/backups/1", None),
    ("PATCH", "/api/backups/1", {"name": "Renamed", "note": "From the old page"}),
    ("POST", "/api/backups", {"name": "From the old page"}),
    ("POST", "/api/backups/1/restore", {}),
], ids=["delete", "rename", "create", "restore"])
def test_old_page_cannot_touch_the_backup_that_reused_its_id(app, method, url, body):
    old_page = pinned_client(app)
    assert save_backup(old_page, "Before reset") == 1
    assert_ok(erase(pinned_client(app)))
    fresh = pinned_client(app)
    assert save_backup(fresh, "After reset") == 1
    before = state()

    assert_refused(old_page.open(url, method=method, json=body), STALE)

    assert state() == before
    assert [(b["id"], b["name"], b["note"]) for b in fresh.get("/api/backups").get_json()["data"]] == [
        (1, "After reset", None)]
    assert_ok(pinned_client(app).delete("/api/backups/1"))
    assert rows("SELECT id FROM program_backups") == []


def test_without_an_erase_a_backup_id_is_never_reused(client):
    assert save_backup(client, "First") == 1
    assert_ok(client.delete("/api/backups/1"))
    assert save_backup(client, "Second") == 2
    assert client.get("/api/backups/1").status_code == 404


def test_old_page_cannot_restore_over_the_new_plan_and_log(app, exercise_factory):
    exercise_factory("Bench Press")
    old_page = pinned_client(app)
    assert save_backup(old_page, "Before reset") == 1
    assert_ok(erase(pinned_client(app)))

    fresh = pinned_client(app)
    assert_ok(fresh.post("/add_exercise", json={
        "routine": "Push", "exercise": "Bench Press", "sets": 3, "min_rep_range": 6,
        "max_rep_range": 8, "rir": 2, "weight": 85,
    }))
    assert save_backup(fresh, "After reset") == 1
    (plan,) = rows("SELECT id FROM user_selection")
    assert_ok(fresh.post("/update_exercise", json={"id": plan["id"], "updates": {"weight": 101}}))
    assert_ok(fresh.post("/export_to_workout_log"))
    before = state()

    assert_refused(old_page.post("/api/backups/1/restore", json={}), STALE)

    assert state() == before
    assert rows("SELECT weight FROM user_selection") == [{"weight": 101}]
    assert rows("SELECT planned_weight FROM workout_log") == [{"planned_weight": 101}]
    # The same restore from a current page is what the refusal prevented.
    assert_ok(pinned_client(app).post("/api/backups/1/restore", json={}))
    assert rows("SELECT weight FROM user_selection") == [{"weight": 85}]
    assert rows("SELECT id FROM workout_log") == []


def test_old_page_cannot_overwrite_the_new_profile(app):
    old_page = pinned_client(app)
    assert_ok(old_page.post("/api/user_profile", json=FIRST_PROFILE))
    assert_ok(erase(pinned_client(app)))
    assert_ok(pinned_client(app).post("/api/user_profile", json=SECOND_PROFILE))
    before = state()

    assert_refused(old_page.post("/api/user_profile", json={**FIRST_PROFILE, "age": 35}), STALE)

    assert state() == before
    assert rows("SELECT gender, age, height_cm, weight_kg FROM user_profile") == [SECOND_PROFILE]


def test_receipt_from_before_the_erase_is_unknown_afterwards(app, workout_plan_factory):
    page = pinned_client(app)
    lookup = f"/api/plan_edits/{uuid4().hex}"
    plan_id = workout_plan_factory()
    removed = page.post(
        "/remove_exercise", json={"id": plan_id}, headers={"X-Plan-Edit-ID": lookup.rpartition("/")[2]},
    )
    assert assert_ok(page.get(lookup))["data"] == {"state": "committed", "response": assert_ok(removed)}

    assert_ok(erase(pinned_client(app)))

    for reader in (page, pinned_client(app)):
        assert assert_ok(reader.get(lookup))["data"] == {"state": "unknown", "response": None}


def test_restart_keeps_a_page_valid_until_the_next_erase(app):
    from app import create_app

    page = pinned_client(app)
    restarted = create_app(config_overrides={"TESTING": True})
    same_page = restarted.test_client()
    same_page.environ_base["HTTP_X_HT_GENERATION"] = page.environ_base["HTTP_X_HT_GENERATION"]
    assert_ok(same_page.post("/api/user_profile", json=FIRST_PROFILE))
    assert rows("SELECT age FROM user_profile") == [{"age": 34}]

    assert_ok(erase(pinned_client(restarted)))
    before = state()
    for client in (page, same_page):
        assert_refused(client.post("/api/user_profile", json=FIRST_PROFILE), STALE)
    assert state() == before
    assert rows("SELECT age FROM user_profile") == []


# --- The header ---------------------------------------------------------------------

BAD_HEADERS = {
    "missing": lambda current: [],
    "blank": lambda current: [""],
    "uppercase": lambda current: [current.upper()],
    "short": lambda current: [current[:-1]],
    "long": lambda current: [current + "0"],
    "non-hex": lambda current: ["g" + current[1:]],
    "sent-twice": lambda current: [current, current],
    "stale": lambda current: [uuid4().hex],
}
# With a valid header: a normal save, a missing target and an invalid body.
TARGETS = [
    pytest.param("POST", "/api/user_profile", FIRST_PROFILE, 200, None, id="valid-body"),
    pytest.param("DELETE", "/api/backups/1", None, 404, "NOT_FOUND", id="missing-target"),
    pytest.param(
        "POST", "/update_exercise", {"id": 1, "updates": {}}, 400, "VALIDATION_ERROR", id="invalid-body"),
]


@pytest.mark.parametrize("variant", BAD_HEADERS)
@pytest.mark.parametrize("method, url, body, _status, _code", TARGETS)
def test_unusable_header_is_refused_before_the_route_runs(
    raw_client, method, url, body, _status, _code, variant
):
    current = raw_client.get("/").headers[HEADER]
    headers = [(HEADER, value) for value in BAD_HEADERS[variant](current)]
    before = state()
    assert_refused(raw_client.open(url, method=method, json=body, headers=headers), STALE)
    assert state() == before


@pytest.mark.parametrize("method, url, body, status, code", TARGETS)
def test_current_header_gets_the_routes_own_answer(client, method, url, body, status, code):
    response = client.open(url, method=method, json=body)
    assert (response.status_code, error_code(response)) == (status, code)


def test_every_route_that_can_write_is_protected(app, raw_client):
    """Read from the URL map, so that a new route is protected or named in READ_ONLY."""
    before = state()
    protected, read_only = {}, {}
    for rule in app.url_map.iter_rules():
        for method in sorted((rule.methods or set()) - {"GET", "HEAD", "OPTIONS"}):
            body = ERASE_BODY if rule.rule == "/erase-data" else {}
            reply = raw_client.open(re.sub("<[^>]+>", "1", rule.rule), method=method, json=body)
            group = read_only if rule.rule in READ_ONLY else protected
            group[f"{method} {rule.rule}"] = (reply.status_code, error_code(reply))
    assert set(read_only) == {f"POST {url}" for url in READ_ONLY}
    assert len(protected) > 30
    assert {route: reply for route, reply in protected.items() if reply != STALE[:2]} == {}
    assert STALE[1] not in {code for _, code in read_only.values()}
    assert state() == before


def test_unrouted_requests_keep_their_own_answer(raw_client):
    before = state()
    assert raw_client.post("/api/no-such-route", json={}).status_code == 404
    assert raw_client.post("/api/pattern_coverage", json={}).status_code == 405
    assert state() == before


# --- Requests that only read ----------------------------------------------------------


@pytest.mark.parametrize("headers", [{}, {HEADER: "broken"}], ids=["no-header", "broken-header"])
@pytest.mark.parametrize("url, body", [
    ("/filter_exercises", {"Primary Muscle Group": "Chest"}),
    ("/get_current_value", {"exercise": "Bench Press", "goal_type": "weight"}),
    ("/session_summary", {}),
    ("/api/routine_review", {"routine": "Push"}),
    ("/api/calculate_volume", {"training_days": 3, "volumes": {"Chest": 12}}),
    ("/export_summary", {}),
])
def test_read_only_post_needs_no_header(raw_client, exercise_factory, url, body, headers):
    exercise_factory("Bench Press")
    before = state()
    assert raw_client.post(url, json=body, headers=headers).status_code == 200
    assert state() == before


def test_plan_preview_needs_no_header_and_saves_nothing(raw_client, exercise_factory):
    exercise_factory("Bench Press")
    before = state()
    preview = assert_ok(raw_client.post("/generate_starter_plan", json={"training_days": 1, "persist": False}))
    assert preview["data"]["total_exercises"] > 0
    assert state() == before
    assert rows("SELECT id FROM user_selection") == []


@pytest.mark.parametrize("persist", [
    {}, {"persist": True}, {"persist": None}, {"persist": 0}, {"persist": "false"},
], ids=["omitted", "true", "null", "zero", "text"])
def test_generated_plan_without_an_exact_false_is_a_write(app, raw_client, exercise_factory, persist):
    exercise_factory("Bench Press")
    before = state()
    body = {"training_days": 1, **persist}
    assert_refused(raw_client.post("/generate_starter_plan", json=body), STALE)
    assert state() == before
    assert rows("SELECT id FROM user_selection") == []
    if not persist:
        assert_ok(pinned_client(app).post("/generate_starter_plan", json=body))
        assert rows("SELECT id FROM user_selection") != []


# --- The database cannot supply a generation ------------------------------------------


@pytest.mark.parametrize("damage, stored", [
    ("DELETE FROM reset_generation", None),
    ("UPDATE reset_generation SET generation = 'broken'", "broken"),
    (f"UPDATE reset_generation SET generation = '{'f' * 32}'", "f" * 32),
    ("DROP TABLE reset_generation", None),
], ids=["no-row", "malformed", "not-a-uuid4", "no-table"])
def test_unavailable_generation_refuses_every_write_and_repairs_nothing(client, raw_client, damage, stored):
    assert_ok(client.post("/api/user_profile", json=FIRST_PROFILE))
    run(damage)
    before = state()
    pinned = client.environ_base["HTTP_X_HT_GENERATION"]
    for value in (None, "", pinned, stored):
        headers = {} if value is None else {HEADER: value}
        for method, url, body in (
            ("POST", "/api/user_profile", SECOND_PROFILE),
            ("DELETE", "/api/backups/1", None),
            ("POST", "/erase-data", ERASE_BODY),
        ):
            assert_refused(raw_client.open(url, method=method, json=body, headers=headers), UNAVAILABLE)
    assert state() == before
    home = raw_client.get("/")
    assert home.status_code == 200 and HEADER not in home.headers
    assert state() == before


# --- Erase ------------------------------------------------------------------------------


@pytest.mark.parametrize("metadata", ["available", "unavailable"])
def test_erase_checks_the_confirmation_first(client, raw_client, metadata):
    assert_ok(client.post("/api/user_profile", json=FIRST_PROFILE))
    if metadata == "unavailable":
        run("DELETE FROM reset_generation")
    before = state()
    for body in ({}, {"confirm": "yes"}, []):
        response = raw_client.post("/erase-data", json=body)
        assert (response.status_code, error_code(response)) == (400, "VALIDATION_ERROR")
    assert state() == before


@pytest.mark.parametrize("headers", [{}, {HEADER: uuid4().hex}], ids=["no-header", "stale-header"])
@pytest.mark.parametrize("exists", [False, True], ids=["no-file", "no-tables"])
def test_erase_without_a_database_says_so_and_creates_nothing(
    raw_client, monkeypatch, tmp_path, exists, headers
):
    live = tmp_path / "gone" / "database.db"
    if exists:
        live.parent.mkdir()
        live.touch()
    monkeypatch.setattr(utils.config, "DB_FILE", str(live))
    response = raw_client.post("/erase-data", json=ERASE_BODY, headers=headers)
    assert (response.status_code, error_code(response)) == (409, "NO_DATABASE")
    assert live.exists() == live.parent.exists() == exists
    assert not exists or live.read_bytes() == b""


@pytest.mark.parametrize("metadata", ["available", "unavailable"])
@pytest.mark.parametrize("headers", [{}, {HEADER: uuid4().hex}], ids=["no-header", "stale-header"])
def test_erase_reports_missing_tables_before_the_generation(client, raw_client, headers, metadata):
    assert_ok(client.post("/api/user_profile", json=FIRST_PROFILE))
    run("DROP TABLE body_composition_snapshots")
    if metadata == "unavailable":
        run("DELETE FROM reset_generation")
    before = state()
    response = raw_client.post("/erase-data", json=ERASE_BODY, headers=headers)
    assert (response.status_code, error_code(response)) == (409, "DATABASE_INCOMPLETE")
    assert state() == before


def test_second_erase_from_the_same_page_keeps_the_new_data(app, client):
    original = client.environ_base["HTTP_X_HT_GENERATION"]
    assert_ok(client.post("/api/user_profile", json=FIRST_PROFILE))
    assert_ok(erase(client))
    assert rows("SELECT age FROM user_profile") == []
    fresh = pinned_client(app)
    rotated = fresh.environ_base["HTTP_X_HT_GENERATION"]
    assert rotated != original
    assert_ok(fresh.post("/api/user_profile", json=SECOND_PROFILE))
    before = state()

    assert_refused(erase(client), STALE)

    assert state() == before
    assert rows("SELECT generation FROM reset_generation") == [{"generation": rotated}]
    assert rows("SELECT age FROM user_profile") == [{"age": 40}]


@pytest.mark.parametrize("case", ["stale", "missing", "unavailable"])
def test_refused_erase_leaves_the_recovery_snapshots_alone(
    app, client, raw_client, test_db_path, monkeypatch, case
):
    assert_ok(client.post("/api/user_profile", json=FIRST_PROFILE))
    monkeypatch.delenv("TESTING")  # Real snapshots from here on.
    live = Path(test_db_path)
    folder = live.parent / "auto_backup"
    folder.mkdir()
    # More than rotation keeps, so that any rotation at all removes some.
    for day in range(1, AUTO_BACKUP_KEEP + 3):
        shutil.copyfile(live, folder / f"database_200001{day:02d}_000000.db")

    def snapshots():
        return {path.name: path.read_bytes() for path in folder.iterdir()}

    kept = snapshots()
    if case == "unavailable":
        run("DELETE FROM reset_generation")
    before = state()

    headers = {HEADER: uuid4().hex} if case == "stale" else {}
    response = raw_client.post("/erase-data", json=ERASE_BODY, headers=headers)

    assert_refused(response, UNAVAILABLE if case == "unavailable" else STALE)
    assert state() == before
    assert rows("SELECT age FROM user_profile") == [{"age": 34}]
    assert snapshots() == kept

    # The same erase from a current page does write one and rotate the rest.
    if case == "unavailable":
        initialize_reset_generation()
    receipt = assert_ok(erase(pinned_client(app)))["data"]["auto_backup"]
    assert receipt["filename"] not in kept and receipt["filename"] in snapshots()
    assert len(snapshots()) == AUTO_BACKUP_KEEP
