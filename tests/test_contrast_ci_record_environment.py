"""Pins each ``fields`` value ``scripts/contrast_ci/record_environment.py`` records, and its source (#921, criterion 23).

Also pins that an unreadable value is ``null`` and listed in ``missing``, never defaulted.
The script runs as step 9 runs it, with no arguments, from a workspace under ``tmp_path``.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "contrast_ci" / "record_environment.py"
EXPECTED = ROOT / "scripts" / "contrast_ci" / "expected.json"

INCOMING = "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb"
CANDIDATE = "c0ffee00c0ffee00c0ffee00c0ffee00c0ffee01"
WORKFLOW_SHA = "abcdefabcdefabcdefabcdefabcdefabcdef0921"
EVENT_SHA = "1234512345123451234512345123451234500921"  # GITHUB_SHA; must not stand in for the workflow commit
REF = "refs/heads/contrast-env-sentinel"
RUN_ID = "918921001"
ATTEMPT = "7"
IMAGE_OS = "win22sentinel"
IMAGE_VERSION = "20261215.9.9"
BROWSER = {
    "path": r"C:\Users\runneradmin\AppData\Local\ms-playwright\chromium_headless_shell-4242"
            r"\chrome-headless-shell-win64\chrome-headless-shell.exe",
    "sha256": "ab" * 32,
    "size": 230886400,
    "version": "160.0.4242.42",
    "revision": "4242",
}
PACKAGES = {"@playwright/test": "1.66.11", "playwright": "1.66.12", "playwright-core": "1.66.13"}
CONTROLLED = {"GITHUB_", "RUNNER_", "CONTRAST_", "IMAGEOS", "IMAGEVERSION", "DEBUG"}


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    run = workspace / "artifacts" / "contrast-ci" / "run"
    run.mkdir(parents=True)
    (run / "expected-browser.json").write_text(json.dumps(BROWSER), encoding="utf-8")
    lock = {"name": "fixture", "lockfileVersion": 3, "packages": {}}
    for name, version in PACKAGES.items():
        folder = workspace / "node_modules" / Path(*name.split("/"))
        folder.mkdir(parents=True)
        (folder / "package.json").write_text(json.dumps({"name": name, "version": version}), encoding="utf-8")
        lock["packages"][f"node_modules/{name}"] = {"version": version}
    (workspace / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
    contrast_ci = workspace / "scripts" / "contrast_ci"
    contrast_ci.mkdir(parents=True)
    shutil.copyfile(EXPECTED, contrast_ci / "expected.json")
    for module in SCRIPT.parent.glob("*.py"):
        shutil.copyfile(module, contrast_ci / module.name)
    return workspace


def _env(**overrides: str | None) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if not any(key.upper().startswith(prefix) for prefix in CONTROLLED)}
    env.update({
        "CONTRAST_CANDIDATE": CANDIDATE,
        "GITHUB_SHA": EVENT_SHA,
        "GITHUB_WORKFLOW_SHA": WORKFLOW_SHA,
        "GITHUB_REF": REF,
        "GITHUB_RUN_ID": RUN_ID,
        "GITHUB_RUN_ATTEMPT": ATTEMPT,
        "ImageOS": IMAGE_OS,
        "ImageVersion": IMAGE_VERSION,
    })
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def _run(workspace: Path, env: dict[str, str]):
    assert (workspace / "scripts" / "contrast_ci" / SCRIPT.name).is_file(), f"{SCRIPT} is missing"
    result = subprocess.run(
        [sys.executable, "-B", str(workspace / "scripts" / "contrast_ci" / SCRIPT.name)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=workspace,
        env=env,
        check=False,
        timeout=120,
    )
    record_path = workspace / "artifacts" / "contrast-ci" / "run" / "environment.json"
    assert record_path.is_file(), (result.returncode, result.stdout, result.stderr)
    text = record_path.read_text(encoding="utf-8")
    return result, text, json.loads(text)


@pytest.fixture(scope="module")
def node_version() -> str:
    found = subprocess.run(["node", "--version"], capture_output=True, text=True, check=True, timeout=30)
    return found.stdout.strip().lstrip("v")


@pytest.fixture
def recorded(tmp_path):
    result, _, record = _run(_workspace(tmp_path), _env())
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert (record["complete"], record["missing"]) == (True, []), record["missing"]
    return record["fields"]


# (field in `fields`, expected value)
EXACT_FIELDS = [
    ("incoming", INCOMING),
    ("candidate", CANDIDATE),
    ("workflow_sha", WORKFLOW_SHA),
    ("ref", REF),
    ("chromium_path", BROWSER["path"]),
    ("chromium_sha256", BROWSER["sha256"]),
    ("chromium_version", BROWSER["version"]),
    ("chromium_revision", BROWSER["revision"]),
    ("playwright_test_version", PACKAGES["@playwright/test"]),
    ("playwright_version", PACKAGES["playwright"]),
    ("playwright_core_version", PACKAGES["playwright-core"]),
    ("image_os", IMAGE_OS),
    ("image_version", IMAGE_VERSION),
    ("run_id", RUN_ID),
    ("run_attempt", ATTEMPT),
]


@pytest.mark.parametrize("field, value", EXACT_FIELDS, ids=[field for field, _ in EXACT_FIELDS])
def test_every_criterion_23_field_is_recorded_from_its_source(recorded, field, value):
    assert recorded[field] == value, (field, recorded[field])


def test_node_version_is_recorded(recorded, node_version):
    assert recorded["node_version"] == f"v{node_version}"


def test_python_version_is_recorded(recorded):
    assert recorded["python_version"] == platform.python_version()


def test_os_version_is_recorded(recorded):
    assert recorded["os_version"] == platform.version()


def test_missing_image_version_is_reported_not_defaulted(tmp_path):
    result, text, record = _run(_workspace(tmp_path), _env(ImageVersion=None))
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert record["complete"] is False
    assert record["fields"]["image_version"] is None
    assert [(item["field"], item["source"]) for item in record["missing"]] == [
        ("image_version", "environment ImageVersion")]
    assert IMAGE_VERSION not in text
    # The rest of the record is still written from its sources.
    assert record["fields"]["image_os"] == IMAGE_OS
    assert record["fields"]["candidate"] == CANDIDATE
