"""Public entrypoint drivers; never import application modules or use live data."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOSTS = ("powershell", "pwsh")
WINDOWS_ONLY = pytest.mark.skipif(
    sys.platform != "win32", reason="Requires Windows path identities and filesystem semantics"
)
VARIABLES = ("MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL")


def quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def environment(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    for key in list(env):
        if key in VARIABLES or key.startswith("GIT_"):
            del env[key]
    env.update(HT_RUNTIME_DIR=str(root), DB_FILE=str(root / "data" / "database.db"),
               TEMP=str(root), TMP=str(root), TMPDIR=str(root),
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
               GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="gc.auto", GIT_CONFIG_VALUE_0="0",
               GIT_CONFIG_KEY_1="maintenance.auto", GIT_CONFIG_VALUE_1="false")
    return env


def ps(host: str, code: str, *, env=None, timeout=30):
    if not shutil.which(host):
        pytest.skip(f"{host} unavailable")
    return subprocess.run([host, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-Command", code], capture_output=True, text=True,
                          env=env, timeout=timeout)


def entry(host: str, script: Path, args: list[str], *, env=None, timeout=40):
    if not shutil.which(host):
        pytest.skip(f"{host} unavailable")
    return subprocess.run([host, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-File", str(script), *args], capture_output=True, text=True,
                          env=env, timeout=timeout)


def json_result(result):
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.lstrip("\ufeff"))
