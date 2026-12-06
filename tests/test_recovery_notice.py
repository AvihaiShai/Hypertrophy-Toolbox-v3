"""The recovery notice in ``templates/base.html``: shown as the first child of
``<main>`` while a quarantined database sits beside the configured one, absent
otherwise, and never able to break a page, including a route's ``error.html``.
"""
from __future__ import annotations

import html
import logging
import re
from pathlib import Path

import pytest

STAMP = "20200301_120509"
ONLY_COPY = "your only copy"
NOTICE_TAG = re.compile(r'<section\b[^>]*\bid="recovery-notice"[^>]*>')

# (path, expected status, error-page marker). The workout log's data loader is
# failed so the route renders its own error.html; the marker tells that page
# apart from the plain catch-all 500 that would replace it if rendering raised.
ERROR_PAGE_MARKER = "Unable to load workout log."
PAGES = [
    pytest.param("/", 200, None, id="welcome"),
    pytest.param("/workout_log", 500, ERROR_PAGE_MARKER, id="route-error-page"),
]


def _quarantine(test_db_path: str) -> Path:
    path = Path(f"{test_db_path}.corrupted_{STAMP}")
    path.write_bytes(b"damaged database")
    return path


def _snapshot_folder(test_db_path: str) -> Path:
    return Path(test_db_path).resolve().parent / "auto_backup"


def _write_snapshots(test_db_path: str, count: int) -> None:
    folder = _snapshot_folder(test_db_path)
    folder.mkdir(parents=True, exist_ok=True)
    for day in range(1, count + 1):
        (folder / f"database_202001{day:02d}_000000.db").write_bytes(b"snapshot")


def _fail_page_data(*_args, **_kwargs):
    raise RuntimeError("forced page data failure")


def _open(client, monkeypatch, path: str, status: int, marker: str | None) -> str:
    if marker is not None:
        import routes.workout_log as workout_log_routes

        monkeypatch.setattr(workout_log_routes, "get_workout_logs", _fail_page_data)
    response = client.get(path, headers={"Accept": "text/html"})
    assert response.status_code == status, response.status_code
    body = response.get_data(as_text=True)
    if marker is not None:
        assert marker in body, "the route's error.html page did not render"
    return body


@pytest.mark.parametrize(("path", "status", "marker"), PAGES)
def test_no_notice_without_a_quarantine_file(
    client, monkeypatch, test_db_path, path, status, marker
):
    _write_snapshots(test_db_path, 2)

    body = _open(client, monkeypatch, path, status, marker)

    assert 'id="recovery-notice"' not in body


@pytest.mark.parametrize(("path", "status", "marker"), PAGES)
def test_notice_names_the_damaged_file_and_the_snapshot_folder(
    client, monkeypatch, test_db_path, path, status, marker
):
    quarantined = _quarantine(test_db_path)
    _write_snapshots(test_db_path, 2)

    body = _open(client, monkeypatch, path, status, marker)

    assert len(NOTICE_TAG.findall(body)) == 1
    notice = NOTICE_TAG.search(body)
    assert notice is not None
    assert 'role="status"' in notice.group(0)
    dismiss_key = re.search(r'\bdata-dismiss-key="([^"]*)"', notice.group(0))
    assert dismiss_key is not None
    assert html.unescape(dismiss_key.group(1)) == (
        f"{Path(test_db_path).resolve()}|{quarantined.name}"
    )
    # Named in the notice's text, not only inside its dismiss key.
    assert quarantined.name in body[notice.end():]
    assert str(_snapshot_folder(test_db_path)) in body
    assert ONLY_COPY not in body

    # The first child of <main>, ahead of the page's own content.
    assert body.count("<main") == 1
    main_open = re.search(r'<main\b[^>]*\bid="main-content"[^>]*>', body)
    assert main_open is not None
    assert main_open.end() <= notice.start(), "the notice renders before <main>"
    between = re.sub(r"<!--.*?-->", "", body[main_open.end():notice.start()], flags=re.S)
    assert between.strip() == "", between
    assert notice.start() < body.index("</main>")


def test_notice_says_the_damaged_file_is_the_only_copy_without_snapshots(
    client, monkeypatch, test_db_path
):
    quarantined = _quarantine(test_db_path)

    body = _open(client, monkeypatch, "/", 200, None)

    notice = NOTICE_TAG.search(body)
    assert notice is not None
    assert quarantined.name in body[notice.end():]
    assert ONLY_COPY in body


@pytest.mark.parametrize(("path", "status", "marker"), PAGES)
def test_a_failing_quarantine_check_never_breaks_the_page(
    client, monkeypatch, caplog, test_db_path, path, status, marker
):
    """A quarantine file is present, so the notice would render if the patch
    were bypassed; the page renders without it and the failure is logged."""
    import app as app_module

    _quarantine(test_db_path)
    raised = RuntimeError("forced describe_quarantine failure")
    calls = []

    def failing_describe(*args, **kwargs):
        calls.append((args, kwargs))
        raise raised

    monkeypatch.setattr(app_module, "describe_quarantine", failing_describe)
    caplog.set_level(logging.DEBUG, logger="hypertrophy_toolbox")

    body = _open(client, monkeypatch, path, status, marker)

    assert calls, "the context processor did not call app.describe_quarantine"
    assert 'id="recovery-notice"' not in body
    assert any(
        record.exc_info is not None and record.exc_info[1] is raised
        for record in caplog.records
    )
