"""Shared log-privacy oracles for the request and log-record tests (#871 C7, #888).

Moved out of ``tests/test_routine_review_routes.py`` unchanged, so the Routine
Review tests and the #888 tests (Session Summary, the removed dropdown route's
404 records) check records with one oracle:

* :func:`carried` lists everything a record holds, attributes and exception
  chain included, and :func:`carrying` finds the records that hold a text;
* :func:`rendered_log` renders records as a handler writes them and insists a
  traceback was rendered;
* :func:`werkzeug_request_log`, :func:`development_server`, :func:`send` and
  :func:`url_forms` capture what the development server's request line prints;
* :class:`SlowClock` makes every query slow.

This is not a test module: it adds no test to the inventory.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import quote, quote_plus

from werkzeug.serving import make_server
from werkzeug.urls import uri_to_iri

_RECORD_FORMAT = "%(name)s %(levelname)s %(message)s"


def rendered_log(records: list[logging.LogRecord]) -> list[str]:
    """Each record as a handler writes it: message, then any traceback and stack."""
    formatter = logging.Formatter(_RECORD_FORMAT)
    rendered = [formatter.format(record) for record in records]
    assert rendered, "no record captured; the check would be vacuous"
    assert any("Traceback (most recent call last)" in text for text in rendered), (
        "no traceback was rendered; a value inside one would go unseen"
    )
    return rendered


def carried(record: logging.LogRecord) -> list[str]:
    """Everything a record carries: its rendering, traceback included, and the text of every attribute.

    Handlers here print no ``extra`` field, but a record still holds one, such as
    the shared slow-query warning's ``param_count``. Strings are searched as stored, so
    a ``str`` subclass that formats as a placeholder still counts. Every exception
    reached, through ``exc_info`` or any attribute, is followed along
    ``__context__`` and ``__cause__`` to the end of its chain: ``from None`` hides
    an earlier exception when rendered but leaves it on ``__context__``.
    """
    texts = [logging.Formatter(_RECORD_FORMAT).format(record)]
    pending: list[object] = list(vars(record).values())
    seen_exceptions: set[int] = set()
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            texts.append(value)
        elif isinstance(value, BaseException):
            if id(value) in seen_exceptions:
                continue
            seen_exceptions.add(id(value))
            texts.append(str(value))
            pending.extend([*value.args, value.__context__, value.__cause__])
        elif isinstance(value, dict):
            pending.extend([*value.keys(), *value.values()])
        elif isinstance(value, (list, tuple, set, frozenset)):
            pending.extend(value)
        else:
            texts.append(repr(value))
    return texts


def carrying(records: list[logging.LogRecord], text: str) -> list[str]:
    """The messages of the records that carry ``text`` anywhere :func:`carried` looks."""
    return [record.getMessage() for record in records if any(text in item for item in carried(record))]


class SlowClock:
    """``utils.database``'s ``time``: each reading is 200 ms after the last, so every query is slow."""

    def __init__(self) -> None:
        self.now = 0.0

    def time(self) -> float:
        self.now += 0.2
        return self.now

    def __getattr__(self, name: str) -> Any:
        return getattr(time, name)


class Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextmanager
def werkzeug_request_log() -> Iterator[list[logging.LogRecord]]:
    """Collect the ``werkzeug`` logger's records at INFO, where the request lines are; restore it afterwards."""
    logger = logging.getLogger("werkzeug")
    saved_level, saved_disabled = logger.level, logger.disabled
    collector = Collector()
    logger.addHandler(collector)
    logger.setLevel(logging.INFO)
    logger.disabled = False
    try:
        yield collector.records
    finally:
        logger.removeHandler(collector)
        logger.setLevel(saved_level)
        logger.disabled = saved_disabled


@contextmanager
def development_server(app: Any) -> Iterator[str]:
    """Serve ``app`` with ``make_server``, which builds the ``WSGIRequestHandler`` server ``app.run`` uses."""
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, name="routine-review-dev-server", daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=10)
        server.server_close()


def send(url: str, *, method: str, body: object = None) -> tuple[int, str]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    # No proxy: the request must reach the server on 127.0.0.1 and nothing else.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", errors="replace")


def url_forms(name: str, token: str) -> list[str]:
    """The name as a URL or a request line could carry it, and a token every such form keeps.

    The request line is not the URL as sent: ``log_request`` passes the path
    through ``uri_to_iri``, which decodes the non-ASCII letter and keeps ``%20``.
    """
    encoded = quote(name)
    return [
        name,
        encoded,
        re.sub(r"%[0-9A-F]{2}", lambda match: match.group(0).lower(), encoded),
        quote_plus(name),
        quote(name, safe=" "),
        uri_to_iri(encoded),
        token,
    ]
