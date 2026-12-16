"""Record the environment of a contrast check run on CI (#921, criterion 23).

It exits 0 once the record is written, even with missing values, so the comparison
still runs; the verifier turns any missing field into missing evidence.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

SCHEMA = "contrast-ci-environment/1"
NODE_TIMEOUT_SECONDS = 30

# Every criterion-23 field, in record order.
REQUIRED_FIELDS = (
    "incoming",
    "candidate",
    "workflow_sha",
    "ref",
    "chromium_path",
    "chromium_sha256",
    "chromium_version",
    "chromium_revision",
    "playwright_test_version",
    "playwright_version",
    "playwright_core_version",
    "node_version",
    "python_version",
    "os_version",
    "image_os",
    "image_version",
    "run_id",
    "run_attempt",
)

ENVIRONMENT_FIELDS = {
    "candidate": "CONTRAST_CANDIDATE",
    "workflow_sha": "GITHUB_WORKFLOW_SHA",
    "ref": "GITHUB_REF",
    "image_os": "ImageOS",
    "image_version": "ImageVersion",
    "run_id": "GITHUB_RUN_ID",
    "run_attempt": "GITHUB_RUN_ATTEMPT",
}

BROWSER_FIELDS = {
    "chromium_path": "path",
    "chromium_sha256": "sha256",
    "chromium_version": "version",
    "chromium_revision": "revision",
}

PACKAGE_FIELDS = {
    "playwright_test_version": "@playwright/test",
    "playwright_version": "playwright",
    "playwright_core_version": "playwright-core",
}


class Missing(Exception):
    """A field whose value could not be read."""


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str) or value.strip() == "":
        raise Missing(f"{what} is absent or empty")
    return value


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Missing(f"{path.name} does not exist") from None
    except (OSError, ValueError) as exc:
        raise Missing(f"{path.name} is unreadable ({exc})") from None


def read_incoming(expected_file: Path) -> str:
    data = _read_json(expected_file)
    if not isinstance(data, dict):
        raise Missing(f"{expected_file.name} is not an object")
    return _text(data.get("incoming"), f"{expected_file.name} 'incoming'")


def read_browser(browser_file: Path) -> dict[str, Any]:
    data = _read_json(browser_file)
    if not isinstance(data, dict):
        raise Missing(f"{browser_file.name} is not an object")
    if data.get("ok") is False:
        raise Missing(f"{browser_file.name} records a browser that was not established")
    return data


def browser_value(data: Mapping[str, Any], key: str) -> str:
    return _text(data.get(key), f"expected-browser.json '{key}'")


def read_package_version(root: Path, package: str) -> str:
    data = _read_json(root / "node_modules" / Path(*package.split("/")) / "package.json")
    if not isinstance(data, dict):
        raise Missing(f"{package}/package.json is not an object")
    return _text(data.get("version"), f"{package} version")


def read_node_version() -> str:
    node = shutil.which("node")
    if node is None:
        raise Missing("node is not on PATH")
    try:
        completed = subprocess.run([node, "--version"], capture_output=True, text=True,
                                   timeout=NODE_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Missing(f"node --version failed ({exc})") from None
    if completed.returncode != 0:
        raise Missing(f"node --version exited {completed.returncode}")
    return _text(completed.stdout.strip(), "node --version output")


def _readers(root: Path, expected_file: Path, browser_file: Path,
             environ: Mapping[str, str]) -> dict[str, tuple[str, Callable[[], str]]]:
    """For each field: where it comes from, and how to read it."""
    browser: dict[str, Any] = {}

    def from_browser(key: str) -> str:
        if not browser:
            browser.update(read_browser(browser_file))
        return browser_value(browser, key)

    readers: dict[str, tuple[str, Callable[[], str]]] = {
        "incoming": ("expected.json", lambda: read_incoming(expected_file)),
        "node_version": ("node --version", read_node_version),
        "python_version": ("platform.python_version()", lambda: _text(platform.python_version(), "Python version")),
        "os_version": ("platform.version()", lambda: _text(platform.version(), "OS version")),
    }
    for name, variable in ENVIRONMENT_FIELDS.items():
        readers[name] = (f"environment {variable}",
                         lambda variable=variable: _text(environ.get(variable), f"environment variable {variable}"))
    for name, key in BROWSER_FIELDS.items():
        readers[name] = ("expected-browser.json", lambda key=key: from_browser(key))
    for name, package in PACKAGE_FIELDS.items():
        readers[name] = (f"node_modules/{package}/package.json",
                         lambda package=package: read_package_version(root, package))
    return readers


def collect(root: Path, expected_file: Path, browser_file: Path,
            environ: Mapping[str, str]) -> dict[str, Any]:
    """Read every field; return the record with ``missing`` listing what could not be read."""
    readers = _readers(root, expected_file, browser_file, environ)
    fields: dict[str, Any] = {}
    missing: list[dict[str, str]] = []
    for name in REQUIRED_FIELDS:
        source, read = readers[name]
        try:
            fields[name] = read()
        except Missing as exc:
            fields[name] = None
            missing.append({"field": name, "source": source, "reason": str(exc)})
    return {
        "schema": SCHEMA,
        "complete": not missing,
        "fields": fields,
        "missing": missing,
    }


def main() -> int:
    # The workflow runs this from the workspace root, with no arguments.
    root = Path.cwd().resolve()
    expected_file = root / "scripts" / "contrast_ci" / "expected.json"
    browser_file = root / "artifacts" / "contrast-ci" / "run" / "expected-browser.json"
    output = root / "artifacts" / "contrast-ci" / "run" / "environment.json"

    record = collect(root, expected_file, browser_file, os.environ)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"Could not write {output}: {exc}", file=sys.stderr)
        return 1
    for item in record["missing"]:
        print(f"Environment field missing: {item['field']} ({item['source']}: {item['reason']})", file=sys.stderr)
    print(f"Environment record written to {output}; {len(record['missing'])} field(s) missing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
