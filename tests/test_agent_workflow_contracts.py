"""Project shell hook registration and repository guidance contracts."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

# Parametrized over both hosts unconditionally and skipped at *run* time, not
# collection time. Deciding this at collection would make the file's node count
# depend on the machine, which is what ENVIRONMENT_DEPENDENT_PYTEST_FILES in
# scripts/generate_test_inventory.py exists to absorb -- better not to need it.
HOSTS = ("powershell", "pwsh")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_gitignore_still_blocks_a_tracked_shared_plan() -> None:
    """The backstop, not a leftover.

    The ignore rule is what keeps a local scratch copy from being committed and
    re-establishing the ghost authority as tracked truth.
    """
    lines = [line.strip() for line in read(REPO / ".gitignore").splitlines()]
    assert ".claude/SHARED_PLAN.md" in lines


# PowerShell binds parameter names case-insensitively, by unambiguous prefix,
# and with a colon as well as whitespace before the value: -G main, -Gu MAIN and
# -GuardProfile:main all reach $GuardProfile.
# The value group is optional so that a parameter given with NO value is still
# seen: it does not bind, and PowerShell's exit 1 on the binding error is
# non-blocking, so such a registration fails open rather than defaulting.
PROFILE_ARGUMENT = re.compile(r"""-([A-Za-z]+)(?:[ \t]*[:\s][ \t]*['"]?([A-Za-z]*))?""")


def resolved_profile(command: str) -> str:
    """Resolve the project hook's profile using PowerShell parameter spelling."""
    for name, value in PROFILE_ARGUMENT.findall(command):
        if "guardprofile".startswith(name.lower()):
            return value.lower() or "<missing value>"
    return "agent"  # the guard's param() default


def destructive_registrations(settings=None):
    """Resolve actual registrations and reject missing/misrouted hook wiring."""
    settings = settings if settings is not None else json.loads(read(REPO / ".claude/settings.json"))
    registrations = []
    for registration in settings.get("hooks", {}).get("PreToolUse", []):
        if "Bash" in registration.get("matcher", "") and "PowerShell" in registration.get("matcher", ""):
            for hook in registration.get("hooks", []):
                if "guard-destructive-command.ps1" in hook.get("command", ""):
                    registrations.append(("project", hook["command"], "main"))
    assert len(registrations) == 1, "Project shell destructive hook missing or ambiguous"
    for name, command, profile in registrations:
        assert "${CLAUDE_PROJECT_DIR}/.claude/hooks/guard-destructive-command.ps1" in command, name
        actual = resolved_profile(command)
        assert actual == profile, (
            f"{name} resolves to the {actual} profile where {profile} is required"
        )
    return registrations


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    ("probe", "expected"),
    [
        pytest.param("git push origin HEAD", 2, id="push"),
        pytest.param("git merge origin/main", 2, id="merge"),
        pytest.param("git rm retained", 2, id="rm"),
        pytest.param("git status --short", 0, id="status"),
    ],
)
def test_project_hook_with_agent_id(host, probe, expected):
    executable = shutil.which(host)
    if executable is None:
        pytest.skip(f"{host} unavailable")
    name, command, profile = destructive_registrations()[0]
    assert (name, profile) == ("project", "main")
    resolved = command.replace("${CLAUDE_PROJECT_DIR}", str(REPO))
    host_prefix = "& '" + executable.replace("'", "''") + "'"
    resolved = re.sub(r"^powershell\b", lambda _: host_prefix, resolved)
    payload = {"agent_id": "agent_test", "permission_mode": "default", "tool_input": {"command": probe}}
    result = subprocess.run(
        [executable, "-NoProfile", "-Command", resolved + "; exit $LASTEXITCODE"],
        input=json.dumps(payload), capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == expected, (probe, result.stdout, result.stderr)
    if expected == 2:
        assert "Blocked by agent guard: subagents do not" in result.stderr


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("permission", ("default", "bypassPermissions"))
def test_all_effective_destructive_registrations_execute_deny_allow(host, permission):
    if shutil.which(host) is None:
        pytest.skip(f"{host} unavailable")
    for name, command, profile in destructive_registrations():
        # Execute each resolved installed command, retaining its declared arguments.
        resolved = command.replace("${CLAUDE_PROJECT_DIR}", str(REPO))
        host_prefix = "& '" + str(shutil.which(host)).replace("'", "''") + "'"
        resolved = re.sub(r"^powershell\b", lambda _: host_prefix, resolved)
        probes = (
            ("MSYS2_ARG_CONV_EXCL=0 echo inert", 2),
            ("git status --short", 0),
            # Without agent_id, the project's main profile permits a normal push.
            ("git push origin HEAD", 0),
        )
        for inert, expected in probes:
            # The outer harness shell must preserve the registered child's exact
            # exit code; PowerShell -Command otherwise maps any nonzero to 1.
            result = subprocess.run([host, "-NoProfile", "-Command", resolved + "; exit $LASTEXITCODE"], input=json.dumps({
                "permission_mode": permission, "tool_input": {"command": inert}}),
                capture_output=True, text=True, timeout=20)
            assert result.returncode == expected, (name, profile, result.stdout, result.stderr)


@pytest.mark.parametrize("mutation", ("remove_project", "misroute_project", "duplicate_project", "wrong_profile"))
def test_missing_or_misrouted_registration_is_detected(mutation):
    settings = json.loads(read(REPO / ".claude/settings.json"))
    reason = "Project shell destructive hook missing or ambiguous"
    if mutation == "remove_project":
        settings["hooks"]["PreToolUse"] = []
    elif mutation == "misroute_project":
        settings = json.loads(json.dumps(settings).replace("guard-destructive-command.ps1", "missing.ps1"))
    elif mutation == "duplicate_project":
        settings["hooks"]["PreToolUse"] *= 2
    else:
        settings = json.loads(json.dumps(settings).replace("-GuardProfile main", "-G:agent"))
        reason = "project resolves to the agent profile where main is required"
    with pytest.raises(AssertionError, match=re.escape(reason)):
        destructive_registrations(settings)


def test_application_rules_and_guide_length():
    root = read(REPO / "CLAUDE.md")
    db_rule = read(REPO / ".claude/rules/database.md")
    for text in (root, db_rule):
        assert "DatabaseHandler" in text
    assert len(root.splitlines()) < 200
    assert "get_logger()" in root
