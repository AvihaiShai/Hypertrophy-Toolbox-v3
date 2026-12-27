"""Complement the Playwright header observer with coverage of unexercised page transports.

The browser checks every same-origin mutation, regardless of how the URL was
built. Keep the much smaller set of direct transports outside apiFetch closed.
"""
from html.parser import HTMLParser
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
# Each expression consumes only the reviewed fetch. A second call must fail
# even when it is added to the same file or copies the same expression.
RAW = {
    "modules/fetch-wrapper.js": (r"fetch\(url, fetchConfig\)",),
    "modules/page-generation.js": (r"fetch\('/', \{ cache: 'no-store', redirect: 'error', signal \}\)",),
    "modules/bodymap-svg.js": (r"fetch\(path\)",),
    "modules/muscle-selector.js": (r"fetch\(svgPath\)",),
    "modules/exports.js": (
        r"fetch\(exportUrl, \{\s*method: 'GET',\s*headers: \{\s*'Accept': '[^']+'\s*\}\s*\}\)",
        r"fetch\(`/export_\$\{type\}_summary`, \{\s*method: 'GET'\s*\}\)",
    ),
    "modules/volume-splitter.js": (r"fetch\('/api/export_volume_excel', \{\s*method: 'POST',",),
}
TRANSPORT = re.compile(
    r"\bfetch\s*(?:\?\.)?\s*\(|\b(?:window|globalThis)\s*(?:\.fetch\b|\[\s*['\"]fetch['\"])"
    r"|\bnew\s+(?:window\.)?XMLHttpRequest\b|\bsendBeacon\b"
)


def check_transports(name: str, source: str) -> None:
    source = re.sub(r"^\s*//.*$", "", source, flags=re.MULTILINE)
    for pattern in RAW.get(name, ()):
        source, count = re.subn(pattern, "", source, count=1)
        assert count == 1, f"review changed raw transport in {name}"
    assert not TRANSPORT.search(source), f"unreviewed raw transport in {name}"


class Forms(HTMLParser):
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "formmethod" or (tag == "form" and key == "method"):
                assert (value or "").lower() == "get", "native write bypasses apiFetch"


def test_pages_have_no_unreviewed_raw_transports_or_native_writes():
    scripts = ROOT / "static" / "js"
    for path in scripts.rglob("*.js"):
        if not path.name.endswith(".test.js"):
            check_transports(path.relative_to(scripts).as_posix(), path.read_text(encoding="utf-8"))
    for path in (ROOT / "templates").rglob("*.html"):
        source = path.read_text(encoding="utf-8")
        check_transports(path.name, source)
        Forms().feed(source)


@pytest.mark.parametrize("bypass", [
    "fetch(endpoint, {method: 'PATCH'})",
    "window.fetch('/erase-data', options)",
    "new XMLHttpRequest()",
    "navigator.sendBeacon('/erase-data', body)",
])
def test_an_extra_write_fails_even_in_a_reviewed_file(bypass):
    with pytest.raises(AssertionError, match="unreviewed raw transport"):
        check_transports("modules/bodymap-svg.js", "fetch(path);\n" + bypass)


@pytest.mark.parametrize("markup", ['<form method=POST>', '<button formmethod="post">'])
def test_native_form_bypass_is_detected(markup):
    with pytest.raises(AssertionError, match="native write"):
        Forms().feed(markup)
