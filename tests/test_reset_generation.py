"""Persistent generation and direct clients. Route enforcement: test_generation_enforcement.py."""
from __future__ import annotations

import sqlite3
from uuid import UUID, uuid4

import pytest

import utils.config
from tests.generation_client import pinned_client
from utils.database import DatabaseHandler
from utils.plan_action_transaction import plan_action_transaction
from utils.schema_snapshot import schema_fingerprint

HEADER = "X-HT-Generation"


def test_direct_client_keeps_its_initial_generation_across_reads_and_erase(client):
    original = client.get("/").headers[HEADER]
    response = client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
    assert response.status_code == 200
    assert response.request.headers.get(HEADER) == original
    assert client.get("/").headers[HEADER] != original
    for method in ("POST", "PATCH", "DELETE"):
        attempt = client.open("/api/backups/777", method=method, json={}, headers={"X-Plan-Edit-ID": "kept"})
        assert attempt.request.headers[HEADER] == original
        assert attempt.request.headers["X-Plan-Edit-ID"] == "kept"


def test_headerless_erase_is_refused_and_new_client_works_after_a_real_one(app, client, raw_client):
    first = client.get("/").headers[HEADER]
    assert client.post("/api/user_profile", json={"age": 30}).status_code == 200
    refused = raw_client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
    assert HEADER not in refused.request.headers
    assert refused.status_code == 409
    assert refused.get_json()["error"]["code"] == "STALE_GENERATION"
    with DatabaseHandler() as db:
        assert generation(db) == first
        assert db.fetch_one("SELECT age FROM user_profile") == {"age": 30}

    assert pinned_client(app).post("/erase-data", json={"confirm": "ERASE_ALL_DATA"}).status_code == 200
    fresh = pinned_client(app)
    current = fresh.get("/").headers[HEADER]
    assert current != first
    saved = fresh.post("/api/user_profile", json={"age": 42})
    assert saved.status_code == 200 and saved.request.headers[HEADER] == current
    with DatabaseHandler() as db:
        assert db.fetch_one("SELECT age FROM user_profile") == {"age": 42}


def generation(db):
    rows = db.connection.execute("SELECT id, generation FROM main.reset_generation").fetchall()
    assert len(rows) == 1
    key, value = rows[0]
    assert key == 1 and UUID(value).version == 4 and UUID(value).hex == value
    return value


def test_atomic_creation_and_idempotent_startup(tmp_path, monkeypatch):
    from utils.reset_generation import initialize_reset_generation

    monkeypatch.setattr(utils.config, "DB_FILE", str(tmp_path / "fresh.db"))
    execute = DatabaseHandler.execute_query

    def interrupt(db, sql, *args, **kwargs):
        if sql.startswith("INSERT INTO main.reset_generation"):
            assert db.connection.in_transaction
            raise RuntimeError("interrupted seed")
        return execute(db, sql, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseHandler, "execute_query", interrupt)
        with pytest.raises(RuntimeError, match="interrupted seed"):
            initialize_reset_generation()
    with DatabaseHandler() as db:
        assert db.fetch_one("SELECT name FROM sqlite_schema WHERE name='reset_generation'") is None
    initialize_reset_generation()
    with DatabaseHandler() as db:
        first = generation(db)
        with pytest.raises(sqlite3.IntegrityError):
            db.execute_query("INSERT INTO reset_generation VALUES (2, ?)", (first,))
    initialize_reset_generation()
    with DatabaseHandler() as db:
        assert generation(db) == first


def test_writer_uses_the_reserved_connection(app):
    from utils.reset_generation import GenerationUnavailable, StaleGeneration, check_generation

    with DatabaseHandler() as db:
        original = generation(db)
        with pytest.raises(RuntimeError, match="transaction"):
            check_generation(db, original)

    with plan_action_transaction() as db:
        check_generation(db, original)
        for invalid in (None, "", "broken", original + "," + original):
            with pytest.raises(StaleGeneration):
                check_generation(db, invalid)
        # An independent reader would still see the committed original.
        new = uuid4().hex
        db.execute_query("UPDATE reset_generation SET generation = ?", (new,), commit=False)
        with pytest.raises(StaleGeneration):
            check_generation(db, original)
        check_generation(db, new)
        db.execute_query("DELETE FROM reset_generation", commit=False)
        with pytest.raises(GenerationUnavailable):
            check_generation(db, new)
        assert db.connection.in_transaction


@pytest.mark.parametrize("url", ["/", "/user_profile", "/configuration", "/workout_plan", "/backup"])
def test_page_captures_before_view_and_publishes_same_value(app, client, url):
    with DatabaseHandler() as db:
        before = generation(db)
    endpoint, _ = app.url_map.bind("localhost").match(url)
    view = app.view_functions[endpoint]

    def erase_before_reading_page():
        # Interleave an independent erase between request entry and the page's data reads.
        from utils.erase import erase_user_data

        with plan_action_transaction() as db:
            erase_user_data(db)
        return view()

    app.view_functions[endpoint] = erase_before_reading_page
    response = client.get(url)
    assert response.status_code == 200
    assert response.headers[HEADER] == before and response.cache_control.no_store
    assert f'<meta name="ht-generation" content="{before}">' in response.text
    with DatabaseHandler() as db:
        assert generation(db) != before


def test_api_get_skips_page_generation(client, monkeypatch):
    def unexpected_read():
        pytest.fail("API requests must not read page generation")

    monkeypatch.setattr("app.page_generation", unexpected_read)
    response = client.get("/api/backups")
    assert response.status_code == 200 and response.is_json
    assert HEADER not in response.headers


def test_unavailable_page_metadata_does_not_repair_or_create(client, monkeypatch, tmp_path, caplog):
    with DatabaseHandler() as db:
        db.execute_query("DELETE FROM reset_generation")
    for url in ("/", "/does-not-exist"):
        response = client.get(url)
        assert response.status_code == (200 if url == "/" else 404)
        assert HEADER not in response.headers and 'name="ht-generation"' not in response.text
    assert any(
        record.levelname == "WARNING" and "Page generation unavailable" in record.getMessage()
        for record in caplog.records
    )
    with DatabaseHandler() as db:
        assert not db.fetch_all("SELECT * FROM reset_generation")
    missing = tmp_path / "missing.db"
    monkeypatch.setattr(utils.config, "DB_FILE", str(missing))
    assert client.get("/").status_code == 200
    assert not missing.exists()


def test_successive_empty_and_populated_erases_rotate_once(app, client, monkeypatch):
    original = DatabaseHandler.execute_query
    rotations = []

    def trace(db, sql, *args, **kwargs):
        result = original(db, sql, *args, **kwargs)
        if sql.startswith("UPDATE main.reset_generation"):
            assert db.connection.in_transaction
            rotations.append(generation(db))
        return result

    monkeypatch.setattr(DatabaseHandler, "execute_query", trace)
    first = client.get("/").headers[HEADER]
    with DatabaseHandler() as db:
        db.execute_query("INSERT INTO user_profile (id, age) VALUES (1, 42)")
    for count in (1, 2, 3):
        if count > 1:
            client = pinned_client(app)
        response = client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
        assert response.status_code == 200
        assert len(rotations) == count and len({first, *rotations}) == count + 1
        assert client.get("/").headers[HEADER] == rotations[-1]


def test_erase_rolls_back_after_rotation_if_result_is_wrong(client, monkeypatch):
    original = DatabaseHandler.execute_query
    with DatabaseHandler() as db:
        db.execute_query("INSERT INTO user_profile (id, age) VALUES (1, 42)")
        before = schema_fingerprint(db.connection)
    rotated = []

    def replace(db, sql, *args, **kwargs):
        result = original(db, sql, *args, **kwargs)
        if sql.startswith("UPDATE main.reset_generation"):
            rotated.append(generation(db))
            original(db, "UPDATE reset_generation SET generation = 'ffffffffffff4fff8fffffffffffffff'", commit=False)
        return result

    monkeypatch.setattr(DatabaseHandler, "execute_query", replace)
    response = client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})
    assert rotated and response.get_json()["error"]["code"] == "ERASE_ROLLED_BACK"
    with DatabaseHandler() as db:
        assert schema_fingerprint(db.connection) == before
