"""Refuse a write from a page that was open before the last erase (#1029).

A write is every routed request that is not GET, HEAD or OPTIONS, except the
read-only POSTs below and a starter-plan preview. It must carry the current
generation. The hook here answers before the route runs. ``utils.write_guard``
compares again at each write, because an erase can commit in between.
"""
from __future__ import annotations

import re
import sqlite3

from flask import Flask, Response, make_response, request

from utils import write_guard
from utils.database import DatabaseHandler
from utils.errors import error_response
from utils.logger import get_logger
from utils.reset_generation import GenerationUnavailable, read_generation

logger = get_logger()

HEADER = "X-HT-Generation"
READ_ONLY_POSTS = frozenset({
    "/filter_exercises", "/get_exercise_suggestions", "/get_current_value", "/session_summary",
    "/api/routine_review", "/api/calculate_volume", "/api/export_volume_excel", "/export_summary",
    "/export_large_dataset",
})
# Erase reports a missing or incomplete database first, so it orders its own checks.
SELF_CHECKED = frozenset({"/erase-data"})

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_GENERATION = re.compile(r"[0-9a-f]{32}")


def requested_generation() -> str | None:
    """Return the header's value if it was sent exactly once and is well formed."""
    values = request.headers.getlist(HEADER)
    if len(values) != 1 or _GENERATION.fullmatch(values[0]) is None:
        return None
    return values[0]


def current_generation() -> str | None:
    """Read the stored generation. Never creates or repairs the file or the row."""
    try:
        with DatabaseHandler(migration=True) as db:
            return read_generation(db)
    except (sqlite3.Error, GenerationUnavailable):
        logger.warning("Reset generation unavailable", exc_info=True)
        return None


def validated_generation() -> str | None:
    """Return the generation this request was accepted with, or None if it was not checked."""
    guard = write_guard.current()
    return guard.expected if guard else None


def stale_response() -> tuple:
    return error_response(
        "STALE_GENERATION", "This page is out of date. Refresh it before making changes.", 409,
    )


def unavailable_response() -> tuple:
    return error_response(
        "GENERATION_UNAVAILABLE", "Restart the app, then refresh this page before making changes.", 503,
    )


def _only_reads(rule: str) -> bool:
    if request.method != "POST":
        return False
    if rule == "/generate_starter_plan":
        body = request.get_json(silent=True)
        return isinstance(body, dict) and body.get("persist") is False
    return rule in READ_ONLY_POSTS


def _check_request() -> tuple | None:
    if request.method in _SAFE_METHODS or request.url_rule is None:
        return None
    rule = request.url_rule.rule
    if rule in SELF_CHECKED:
        return None
    if _only_reads(rule):
        write_guard.activate(write_guard.WriteGuard(None, read_only=True))
        return None
    current = current_generation()
    if current is None:
        return unavailable_response()
    if requested_generation() != current:
        return stale_response()
    write_guard.activate(write_guard.WriteGuard(current))
    return None


def _report_refusal(response: Response) -> Response:
    """Answer with a refusal raised inside the route, whatever the route made of it.

    A request that wrote nothing or answered an error may only have missed rows that an
    erase removed, so its generation is compared once more. A success after a checked
    write stands, even if an erase followed it.
    """
    guard = write_guard.current()
    write_guard.clear()
    if guard is None or guard.read_only:
        return response
    if guard.refusal is not None:
        unavailable = isinstance(guard.refusal, GenerationUnavailable)
    elif guard.writes and response.status_code < 400:
        return response
    else:
        current = current_generation()
        if current == guard.expected:
            return response
        unavailable = current is None
    return make_response(unavailable_response() if unavailable else stale_response())


def _clear_guard(_error: BaseException | None) -> None:
    write_guard.clear()


def register_generation_enforcement(app: Flask) -> None:
    """Call right after the request-ID middleware, so its ID is on every refusal."""
    app.before_request(_check_request)
    app.after_request(_report_refusal)
    app.teardown_request(_clear_guard)
