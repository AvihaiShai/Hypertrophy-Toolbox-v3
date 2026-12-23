"""Regression table for the PreToolUse destructive-command guard.

The hook checks subagent Git operations, MSYS overrides and Windows drive
paths. Command examples are JSON data sent to the hook on stdin.

The guard once passed under pwsh 7 but failed to parse under Windows
PowerShell 5.1, which exits 1 on a parser error. That left the hook open.
The cause was one non-ASCII character in a BOM-less .ps1:
5.1 decodes such files as CP1252, and the resulting U+201D is a string
delimiter to PowerShell.

Another incident came from disabling MSYS argument conversion while reading a
Git blob. The guard now denies observable attempts to set or export either
conversion override, without blocking environment inspection or quoted text.

So every case runs against EVERY PowerShell host on the machine, and the source
encoding is asserted directly. `.claude/settings.json` invokes
`powershell`, so that host must be covered when present.

Outcome vocabulary matches the PreToolUse contract:
  deny  - exit code 2 (the only blocking exit code)
  allow - exit 0, no payload

The guard's contract is "confidently classified, or denied". Syntax it cannot
parse -- unbalanced quoting, base64 `-EncodedCommand`, nesting past depth 4 --
denies rather than being guessed at. So does syntax it does not model (#997):
a Bash backtick outside single quotes, a PowerShell here-string that holds a
quote of its opener's kind or, in the expandable form, any `$` or backtick, and
a `cmd /c` body that holds an apostrophe or a backtick.

Two limitations are deliberate, and are limitations rather than oversights:

* **Script files are not gated.** `bash run.sh` and `powershell -File x.ps1`
  execute contents this guard cannot read. Gating them would break this repo's
  own `scripts/*.ps1` tooling while `python foo.py`, `node x.js` and
  `npm run x` remain equally opaque and equally ungated, so it would buy
  consistency of appearance rather than of protection.
* **Only two shells are modelled.** An ad-hoc parser cannot cover all of Bash
  and PowerShell grammar. It is a speed bump backed by the `deny` list in
  `.claude/settings.json`, not a sandbox, and it should never be described as
  one.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

GUARD = (
    Path(__file__).resolve().parents[1]
    / ".claude"
    / "hooks"
    / "guard-destructive-command.ps1"
)

HOSTS = [name for name in ("powershell", "pwsh") if shutil.which(name)]

pytestmark = pytest.mark.skipif(
    not HOSTS, reason="no PowerShell host available on this platform"
)


def invoke(host: str, payload: str, profile: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            host,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(GUARD),
            "-GuardProfile",
            profile,
        ],
        input=payload,
        capture_output=True,
        text=True,
    )


def outcome(
    host: str,
    command: str,
    profile: str,
    permission_mode: str = "default",
    tool_name: str = "Bash",
) -> str:
    # Every real PreToolUse payload carries `tool_name` (measured on the CLI,
    # the VS Code bundled binary and a subagent call), and the drive-token rule
    # reads it: anything other than exactly "Bash" is scanned as an unconverted
    # region. Payload builders that model a real tool call therefore send it;
    # the deliberately malformed payloads below keep their shape.
    payload = json.dumps(
        {
            "tool_name": tool_name,
            "permission_mode": permission_mode,
            "tool_input": {"command": command},
        }
    )
    proc = invoke(host, payload, profile)
    if proc.returncode == 2:
        return "deny"
    if proc.returncode != 0:
        raise AssertionError(
            f"{host} exited {proc.returncode}; every code except 2 is "
            f"non-blocking, so the guard failed OPEN.\n{proc.stderr}"
        )
    if "permissionDecision" in proc.stdout:
        return json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"]
    return "allow"


# Leaves a key out of the payload entirely, which is not the same as sending
# null or an empty string.
OMIT = object()


def drive_token_payload(
    command: str,
    permission_mode: str = "default",
    tool_name: object = "Bash",
    cwd: object = OMIT,
) -> str:
    body: dict[str, object] = {"permission_mode": permission_mode, "tool_input": {"command": command}}
    if tool_name is not OMIT:
        body["tool_name"] = tool_name
    if cwd is not OMIT:
        body["cwd"] = cwd
    # ensure_ascii keeps stdin pure ASCII on every host; non-ASCII text in a
    # command arrives as \uXXXX escapes and is decoded by ConvertFrom-Json.
    return json.dumps(body)


def outcome_with_raw_stderr(
    host: str,
    command: str,
    profile: str = "main",
    permission_mode: str = "default",
    *,
    tool_name: object = "Bash",
    cwd: object = OMIT,
) -> tuple[str, bytes]:
    """The decision plus the guard's stderr exactly as written, as bytes."""
    payload = drive_token_payload(command, permission_mode, tool_name, cwd)
    proc = subprocess.run(
        [host, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(GUARD), "-GuardProfile", profile],
        input=payload.encode("ascii"),
        capture_output=True,
    )
    stderr_text = proc.stderr.decode("utf-8", errors="replace")
    if proc.returncode == 2:
        return "deny", proc.stderr
    if proc.returncode != 0:
        raise AssertionError(
            f"{host} exited {proc.returncode}; every code except 2 is "
            f"non-blocking, so the guard failed OPEN.\n{stderr_text}"
        )
    stdout_text = proc.stdout.decode("utf-8", errors="replace")
    if "permissionDecision" in stdout_text:
        return json.loads(stdout_text)["hookSpecificOutput"]["permissionDecision"], proc.stderr
    return "allow", proc.stderr


def outcome_with_stderr(
    host: str,
    command: str,
    profile: str = "main",
    permission_mode: str = "default",
    *,
    tool_name: object = "Bash",
    cwd: object = OMIT,
) -> tuple[str, str]:
    """The decision and stderr, so a deny can be tied to the rule that issued it.

    A guard crash also exits 2, so a bare "deny" cannot tell the drive-token
    refusal from the fail-closed catch. Callers pin the reason text instead.
    """
    decision, raw = outcome_with_raw_stderr(
        host, command, profile, permission_mode, tool_name=tool_name, cwd=cwd
    )
    return decision, raw.decode("utf-8", errors="replace")


# (command, profile, expected outcome)
CASES = [
    # --- exact subcommand matching -------------------------------------------
    ("git merge-base main HEAD", "agent", "allow"),
    ("git merge-base main HEAD", "main", "allow"),
    ("git merge origin/main", "agent", "deny"),
    ("git merge --ff-only origin/main", "main", "allow"),
    ("git push origin HEAD", "main", "allow"),
    ("git push origin HEAD", "agent", "deny"),
    # Wrappers, global options and command position must not hide agent Git operations.
    ("  git push", "agent", "deny"),
    ("sudo -u root git push", "agent", "deny"),
    ("env -i git push", "agent", "deny"),
    ("FOO=bar git push", "agent", "deny"),
    ("cd artifacts && git push", "agent", "deny"),
    ("ls\ngit push", "agent", "deny"),
    ("/bin/git push", "agent", "deny"),
    ('"C:\\Program Files\\Git\\bin\\git.exe" push', "agent", "deny"),
    ("git --no-pager -C ../wt merge feature", "agent", "deny"),
    ("git status && git push origin HEAD", "agent", "deny"),
    ("git push && git status", "agent", "deny"),
    ("git log --oneline | head -5 && git push", "agent", "deny"),
    ("git status && git log --oneline -5", "main", "allow"),
    # --- delegated execution: the nested command must be scanned too ---------
    ('sh -c "git push"', "agent", "deny"),
    ("sh -c 'git push'", "agent", "deny"),
    ('bash -lc "git push"', "agent", "deny"),
    ('zsh -c "git push"', "agent", "deny"),
    ('cmd /c "git push"', "agent", "deny"),
    ('powershell -Command "git push"', "agent", "deny"),
    ('pwsh -c "git push"', "agent", "deny"),
    ('eval "git push"', "agent", "deny"),
    ("find . -name x | xargs git push", "agent", "deny"),
    ('bash -c "sh -c \'git push\'"', "agent", "deny"),
    ('sudo bash -c "git push"', "agent", "deny"),
    # base64 cannot be classified, so it cannot be waved through
    ("pwsh -EncodedCommand cgBtACAALQByAGYA", "main", "deny"),
    ("bash -c", "main", "deny"),
    # Escaped and quoted executable names.
    ("g\\it push", "agent", "deny"),
    ("\\git push", "agent", "deny"),
    ('"git" push', "agent", "deny"),
    # --- command position: the verb is not always token 0 --------------------
    # Each of these is executable syntax that puts a destructive verb behind
    # control structure the guard does not model. Enumerating shell keywords
    # would be an endless list across two grammars, so every position in a
    # segment is evaluated instead.
    ('bash -cl "git push"', "agent", "deny"),
    ('powershell -Command "& { git push }"', "agent", "deny"),
    ('bash -c "if true; then git push; fi"', "agent", "deny"),
    ('cmd /c "if exist tmp git push"', "agent", "deny"),
    ('pwsh -Command "try { git push } catch {}"', "agent", "deny"),
    ("$'git' push", "agent", "deny"),
    ("g\\\nit push", "agent", "deny"),
    # --- unclassifiable syntax is denied, never guessed at -------------------
    # Owner ruling: unbalanced or otherwise unclassifiable quoting denies. An
    # earlier revision rescanned and allowed when the rescan found nothing;
    # that traded a real guarantee for convenience.
    ('echo "; rm -rf tmp', "main", "deny"),
    ("echo '; git reset --hard HEAD", "main", "deny"),
    ("echo don't", "main", "deny"),
    # Balanced quoting is still read normally, so ordinary text is unaffected.
    ("git commit -m \"the owner's flow\"", "main", "allow"),
    # --- delegation false positives: these must stay usable ------------------
    ('sh -c "git status"', "main", "allow"),
    ("bash scripts/run.sh", "main", "allow"),
    ("powershell -File scripts/run-pytest.ps1", "main", "allow"),
    ("powershell -NoProfile -ExecutionPolicy Bypass -File scripts/x.ps1", "main", "allow"),
    ("cmd /c dir", "main", "allow"),
    ("xargs -n1 echo", "main", "allow"),
    ("npx playwright test", "main", "allow"),
    # xargs states its own command boundary: `echo` is the executable here and
    # `git push` is data being printed. Applying the every-position rule to this
    # segment would block harmless output.
    ("xargs -n1 echo git push", "agent", "allow"),
    ("xargs -I {} echo git push {}", "agent", "allow"),
    # ...while the same shapes with git in command position still deny
    ("xargs -I {} git push {}", "agent", "deny"),
    ("xargs -n1 git push", "agent", "deny"),
    ("xargs -L 2 git push", "agent", "deny"),
    # Optional-argument options take a value only when attached. Written alone
    # the NEXT token is the executable, so consuming it hides the command.
    # Case matters: -I requires a replace-string, its synonym -i does not.
    ("xargs -i git push", "agent", "deny"),
    ("xargs -l git push", "agent", "deny"),
    ("xargs -e git push", "agent", "deny"),
    ("xargs --replace git push", "agent", "deny"),
    ("xargs --max-lines git push", "agent", "deny"),
    ("xargs --eof git push", "agent", "deny"),
    # The matching executable-boundary controls: same options, echo in command
    # position, git as data. If these deny, the parser ate the wrong token.
    ("xargs -i echo git push", "agent", "allow"),
    ("xargs -l echo git push", "agent", "allow"),
    ("xargs -e echo git push", "agent", "allow"),
    ("xargs --replace echo git push", "agent", "allow"),
    ("xargs --max-lines echo git push", "agent", "allow"),
    ("xargs --eof echo git push", "agent", "allow"),
    # Attached values still bind, and must not leave the executable behind.
    ("xargs -i{} git push {}", "agent", "deny"),
    ("xargs --max-lines=2 git push", "agent", "deny"),
    ("xargs -i{} echo git push", "agent", "allow"),
    # Quoted literals are data, not commands. Pinned so later hardening cannot
    # quietly start denying documentation, search and commit messages.
    ('rg "git push" .', "agent", "allow"),
    ('grep -rn "git push" .', "agent", "allow"),
    ('Write-Output "git push"', "agent", "allow"),
    ('git commit -m "document why git push is denied"', "agent", "allow"),
    ('git commit -m "guard: deny git push and git merge"', "agent", "allow"),
    # Script-file execution stays ungated by design -- see the module docstring.
    ("bash scripts/new-worktree.sh", "main", "allow"),
    ("pwsh -File scripts/run-playwright.ps1", "main", "allow"),
    # Every-position scanning must not fire on ordinary arguments.
    ("git log --oneline --all -20", "main", "allow"),
    ("gh pr view 188 --json headRefOid", "main", "allow"),
    ("npm run build:css -- --watch", "main", "allow"),
    # --- read-only and build commands are untouched --------------------------
    ("git status --short", "main", "allow"),
    ("git log --oneline -20", "main", "allow"),
    (".venv/Scripts/python.exe -m pytest -q", "main", "allow"),
    ("npm run build:css", "main", "allow"),
    ("gh pr list --state all --limit 20", "main", "allow"),
    ("git push origin HEAD:refs/heads/feat", "main", "allow"),
    ("git push origin HEAD:refs/heads/feat", "agent", "deny"),
    # Push dry-run grammar matters for subagents. The last flag wins, and
    # option values and operands after -- are never flags.
    ("git push --dry-run --no-dry-run origin :refs/heads/wt-example", "agent", "deny"),
    ("git push -n --no-dry-run origin :refs/heads/wt-example", "agent", "deny"),
    ("git push --dry-run --no-dry-run origin +:refs/heads/wt-example", "agent", "deny"),
    ("git push --dry-run --no-dry-run --force origin main", "agent", "deny"),
    # -o, --repo and --push-option consume the FOLLOWING token, so the
    # --dry-run in each of these is a value and the push is real.
    ("git push -o --dry-run origin :refs/heads/wt-example", "agent", "deny"),
    ("git push --repo --dry-run origin :refs/heads/wt-example", "agent", "deny"),
    ("git push -vo --dry-run origin :refs/heads/wt-example", "agent", "deny"),
    ("git push --push-option --dry-run origin +:refs/heads/wt-example", "agent", "deny"),
    ("git push origin -- --dry-run", "agent", "deny"),
    ("git push --dry-run --bogus", "agent", "deny"),
    ("git push origin +:refs/heads/wt-example", "agent", "deny"),
    ("git push --dry-run origin :refs/heads/wt-example", "agent", "allow"),
    ("git push -n origin :refs/heads/wt-example", "agent", "allow"),
    ("git push --no-dry-run --dry-run origin :refs/heads/wt-example", "agent", "allow"),
    ("git push -o ci.skip --dry-run origin :refs/heads/wt-example", "agent", "allow"),
    ("git push --repo upstream --dry-run origin :refs/heads/wt-example", "agent", "allow"),
    ("git push -vn origin :refs/heads/wt-example", "agent", "allow"),
    ("git push --recurse-submodules=no --dry-run origin :refs/x", "agent", "allow"),
    ("git push -nd origin wt-example", "agent", "allow"),
    ("git push --del --dry-run origin wt-example", "agent", "allow"),
    ("git push --dry origin :refs/x", "agent", "allow"),
    ("git push --force --dry-run origin main", "agent", "allow"),
    ("git push -n -f origin main", "agent", "allow"),
    ("git push -nf origin main", "agent", "allow"),
    ("git push --del origin wt-example", "agent", "deny"),
    ("git push -4d origin wt-example", "agent", "deny"),
    ("git push --force --no-force-with-lease origin wt-example", "agent", "deny"),
    ("git push --force-with-lease --no-force origin wt-example", "agent", "deny"),
    # Empty arguments occupy positions, including inside a delegated command.
    ('sh -c \'git push -o "" --dry-run origin HEAD\'', "agent", "allow"),
    ('xargs "" git push', "agent", "deny"),
    ('git "" push', "agent", "deny"),
    # An absent command argument and an explicitly empty one are the same
    # malformed call.
    ('sh -c ""', "main", "deny"),
    ('git status ""', "main", "allow"),
    ('echo ""', "main", "allow"),
    ('git commit -m ""', "main", "allow"),
    # Unknown options and missing option values fail closed in either profile.
    ("git push --bogus --dry-run origin :refs/heads/wt-example", "main", "deny"),
    ("git push --for origin main", "main", "deny"),
    ("git push --d origin wt-example", "main", "deny"),
    ("git push --f origin main", "main", "deny"),
    ("git push --bogus origin HEAD", "main", "deny"),
    ("git push -x origin HEAD", "main", "deny"),
    # An option missing its required value is equally unclassifiable.
    ("git push -o", "main", "deny"),
    ("git push --repo", "main", "deny"),
    # Ordinary pushes remain available on main.
    ("git push -o ci.skip origin HEAD", "main", "allow"),
    ("git push --repo upstream origin HEAD", "main", "allow"),
    ("git push --set-upstream origin feat", "main", "allow"),
    ("git push --tags origin", "main", "allow"),
    ("git push -4 origin HEAD", "main", "allow"),
    ("git push --signed=if-asked origin HEAD", "main", "allow"),
    ("git push -6 origin HEAD", "main", "allow"),
    ("git push -u origin feat", "main", "allow"),
    ("git push -qv origin HEAD", "main", "allow"),
    ("git push --thin origin HEAD", "main", "allow"),
    ("git push --atomic origin HEAD", "main", "allow"),
    ("git push --follow-tags origin HEAD", "main", "allow"),
    ("git push --no-verify origin HEAD", "main", "allow"),
    ("git push --porcelain origin HEAD", "main", "allow"),
    ("git push --force-if-includes origin HEAD", "main", "allow"),
    ("git push --exec /usr/bin/git-receive-pack origin HEAD", "main", "allow"),
    ("git push --receive-pack=/usr/bin/grp origin HEAD", "main", "allow"),
    # The option parser must still recognize negations and unique prefixes.
    ("git push --no-del origin wt-example", "main", "allow"),
    ("git push --no-mirror origin HEAD", "main", "allow"),
    ("git push --no-prune origin HEAD", "main", "allow"),
    ("git push --no-force origin HEAD", "main", "allow"),
    ("git push --no-force-with-lease origin HEAD", "main", "allow"),
    ("git push --no-force --no-force-with-lease origin HEAD", "main", "allow"),
    ("git push --force-if-includes --no-force origin HEAD", "main", "allow"),
    ("gh pr checks 188", "main", "allow"),

    ('MSYS_NO_PATHCONV=1 git status', 'main', 'deny'),
    ('msys_no_pathconv=1 git status', 'main', 'deny'),
    ('MSYS2_ARG_CONV_EXCL=* git status', 'main', 'deny'),
    ('FOO=bar MSYS_NO_PATHCONV=1 git status', 'main', 'deny'),
    ('env MSYS_NO_PATHCONV=1 git status', 'main', 'deny'),
    ('sudo env -i MSYS2_ARG_CONV_EXCL=* git status', 'main', 'deny'),
    ('export MSYS_NO_PATHCONV=1', 'main', 'deny'),
    ('export msys2_arg_conv_excl', 'main', 'deny'),
    ('set MSYS_NO_PATHCONV=1', 'main', 'deny'),
    ('cmd /c "set MSYS2_ARG_CONV_EXCL=*"', 'main', 'deny'),
    ("$env:MSYS_NO_PATHCONV = '1'", 'main', 'deny'),
    ("${env:msys2_arg_conv_excl}='*'", 'main', 'deny'),
    ('Set-Item Env:MSYS_NO_PATHCONV 1', 'main', 'deny'),
    ("New-Item -Path Env:MSYS2_ARG_CONV_EXCL -Value '*'", 'main', 'deny'),
    ("[Environment]::SetEnvironmentVariable('MSYS_NO_PATHCONV','1','Process')", 'main', 'deny'),
    ("[System.Environment]::SetEnvironmentVariable('msys2_arg_conv_excl','*','User')", 'main', 'deny'),
    ('setx MSYS_NO_PATHCONV 1', 'main', 'deny'),
    ('setx /M msys2_arg_conv_excl *', 'main', 'deny'),
    ('git status && MSYS_NO_PATHCONV=1 git show HEAD:file', 'main', 'deny'),
    ('bash -c "export MSYS2_ARG_CONV_EXCL=*; git status"', 'main', 'deny'),
    ('pwsh -Command "$env:MSYS_NO_PATHCONV=1; git status"', 'main', 'deny'),
    ('echo $MSYS_NO_PATHCONV', 'main', 'allow'),
    ('printenv MSYS2_ARG_CONV_EXCL', 'main', 'allow'),
    ('Get-Item Env:MSYS_NO_PATHCONV', 'main', 'allow'),
    ("[Environment]::GetEnvironmentVariable('MSYS2_ARG_CONV_EXCL','Machine')", 'main', 'allow'),
    ('cmd /c "set MSYS_NO_PATHCONV"', 'main', 'allow'),
    ('rg "MSYS_NO_PATHCONV=1" .', 'main', 'allow'),
    ('Write-Output "export MSYS2_ARG_CONV_EXCL=*"', 'main', 'allow'),
    ('git commit -m "never set MSYS_NO_PATHCONV=1"', 'main', 'allow'),
    ('export -p MSYS_NO_PATHCONV', 'main', 'allow'),
    ('env -u MSYS2_ARG_CONV_EXCL git status', 'main', 'allow'),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "command,profile,expected",
    CASES,
    ids=[f"{p}:{c}" for c, p, _ in CASES],
)
def test_guard_outcome(host: str, command: str, profile: str, expected: str) -> None:
    assert outcome(host, command, profile) == expected


# #992. These strings only travel as JSON on stdin. None is a host command.
# A missing reason means a silent allow. Pin the rule on every denial so
# neither a parser failure nor a fail-closed exception can satisfy the case.
PUSH = "subagents do not push"
UNBALANCED = "unbalanced quoting;"
BACKTICK = "backtick command substitution cannot be classified"
HERE_STRING = "here-string cannot be classified"
CMD_QUOTE = "cmd command with an apostrophe or backtick cannot be classified"
QUOTE_CASES = [
    ("plain", "Bash", 'echo "ok"', None),
    ("embedded", "Bash", r'echo "a\"b"', None),
    ("open", "Bash", 'echo "open', UNBALANCED),
    ("following", "Bash", r'echo "a\"b" ; git push', PUSH),
    ("outside", "Bash", r'echo \" ; git push ; echo \"', PUSH),
    ("single", "Bash", r"""echo 'a\' ; git push ; echo 'b'""", PUSH),
    ("even", "Bash", r'echo "a\\" ; git push', PUSH),
    ("bash-bash", "Bash", r'bash -c "echo \\\" ; git push ; echo \\\""', PUSH),
    ("ps-path", "PowerShell", r'Write-Output "a\" ; git push', PUSH),
    ("substitution", "Bash", r'echo "a\"$(git push)"', PUSH),
    ("ps-bash", "PowerShell", r"""bash -c 'echo \" ; git push ; echo \"'""", PUSH),
    ("bash-ps", "Bash", r'powershell -Command "Write-Output \"a\\\" ; git push"', PUSH),
    ("unknown", "Other", r'echo "a\"b"', UNBALANCED),
    # Additional controls derived from argument boundaries and rule targets.
    ("missing", OMIT, r'echo "a\"b"', UNBALANCED),
    ("wrong-case", "bash", r'echo "a\"b"', UNBALANCED),
    ("ambiguous", OMIT, r'echo \" ; git push ; echo \"', "ambiguous quoting"),
    ("missing-opener", OMIT, r'echo "\$(" ; git push ; echo ")"', "ambiguous quoting"),
    ("unknown-opener", "Other", 'echo "`$(" ; git push ; echo ")"', "ambiguous quoting"),
    ("odd-open", "Bash", r'printf "end\"', UNBALANCED),
    ("odd-three", "Bash", r'printf "a\\\"b"', None),
    ("even-four", "Bash", r'printf "end\\\\" && git push', PUSH),
    ("literal", "Bash", r"""printf 'a\"$(git push)'""", None),
    ("apostrophe", "Bash", r"echo \' | git push | echo \'", PUSH),
    ("empty-option", "Bash", r'echo \" && git push -n -o "" --no-dry-run origin HEAD && echo \"', PUSH),
    ("eval-bash", "Bash", r"""eval 'printf "a\"b"'""", None),
    ("eval-ps", "PowerShell", r"""eval 'Write-Output "a\" ; git push'""", PUSH),
    ("cmd-c", "Bash", r"""cmd /c 'echo "a\" & git push'""", PUSH),
    ("cmd-k", "Bash", r"""cmd /k 'echo "a\" & git push'""", PUSH),
    ("xargs-bash", "PowerShell", r"""xargs bash -c 'echo \" ; git push ; echo \"'""", PUSH),
    ("ps-literal", "PowerShell", r'Write-Output "C:\temp\"', None),
    ("ps-escape", "PowerShell", 'Write-Output "a`"b"', None),
    ("ps-doubled", "PowerShell", """bash -c 'echo ''git push'''""", None),
    ("ps-doubled-double", "PowerShell", 'bash -c "echo ""git push"""', None),
    ("ps-boundary", "PowerShell", 'echo `" ; git push ; echo `"', PUSH),
    ("inner-close", "Bash", r'echo "$(printf "a\")b")"', None),
    ("inner-verb", "Bash", r'echo "$(echo \" ; git push ; echo \")"', PUSH),
    ("literal-dollar", "Bash", r'echo "\$(git push)"', None),
    ("literal-opener", "Bash", r'echo "\$(" ; git push ; echo ")"', PUSH),
    ("ps-literal-opener", "PowerShell", 'echo "`$(" ; git push ; echo ")"', PUSH),
    ("live-opener", "Bash", r'echo "\\$(git push)"', PUSH),
    ("delegated-dollar", "Bash", r'bash -c "echo \$(git push)"', PUSH),
    ("escaped-parens", "Bash", r'echo "$(echo \) ; git push ; echo \()"', PUSH),
    ("even-lf", "Bash", r'echo "a\\' + '\n' + r'" ; git push ; echo "b\\' + '\n"', PUSH),
    ("even-crlf", "Bash", r'echo "a\\' + '\r\n' + r'" ; git push ; echo "b\\' + '\r\n"', PUSH),
    ("even-drive", "Bash", r'echo "a\\' + '\n' + r'" /d/out', None),
    ("nested-line", "Bash", "pwsh -Command 'echo x\\\ngit push'", PUSH),
    ("ps-line", "PowerShell", 'Write-Output "a`' + '\n' + '" ; git push', PUSH),
    ("continued-sub", "Bash", 'echo "$\\\n(git push)"', PUSH),
    ("drive-converted", "Bash", r'printf "a\"b" /d/out', None),
    ("drive-word", "Bash", r'tool "a\" /d/out"', "Refused: '/d/out'"),
    ("drive-sub", "Bash", r'echo "$(tool "a\" /d/out")"', "Refused: '/d/out'"),
    ("drive-stdin", "Bash", r'printf "a\"b" <<< /d/out', "Refused: '/d/out'"),
    ("continued-stdin", "Bash", 'cat <<< \\\n/d/out', "Refused: '/d/out'"),
    # Bash ANSI-C quotes treat an escaped apostrophe as data. An ordinary
    # single-quoted backslash at the end still closes at the next apostrophe.
    ("ansi-push", "Bash", r"echo $'\'' ; git push ; '\'", PUSH),
    ("ansi-merge", "Bash", r"echo $'\'' ; git merge topic ; '\'", "subagents do not merge"),
    ("ansi-echo", "Bash", r"echo $'\'' ; git push ; echo \'", PUSH),
    ("ansi-echo-merge", "Bash", r"echo $'\'' ; git merge topic ; echo \'", "subagents do not merge"),
    ("ansi-literal", "Bash", r"printf $'it\'s $(git push)'", None),
    ("ansi-even", "Bash", r"echo $'\\' ; git push", PUSH),
    ("ansi-open", "Bash", r"echo $'\'", UNBALANCED),
    ("ansi-sub", "Bash", r"echo $(echo $'\'' ; git push ; '\')", PUSH),
    ("ansi-eval", "Bash", r"eval $'echo \'ok\' ; git push'", PUSH),
    ("ansi-stdin", "Bash", r"echo $'\'' <<< /d/out", "Refused: '/d/out'"),
    ("ansi-stdin-word", "Bash", r"cat <<< $'it\'s /d/out'", "Refused: '/d/out'"),
    ("ansi-stdin-tab", "Bash", r"cat <<< $'\t/d/out'", "Refused: '/d/out'"),
    ("ansi-stdin-end", "Bash", r"cat <<< $'it\'s fine' /d/out", None),
    ("ansi-heredoc", "Bash", r"cat <<$'E\'O\'F'" + "\ntext\nE'O'F\nls /d/out", None),
    ("ansi-empty", "Bash", "git push -n -o $'' --no-dry-run origin HEAD", PUSH),
    ("ansi-double", "Bash", r"""echo "$'it\'s fine'" ok""", None),
    ("ansi-unknown", OMIT, r"echo $'\'' ; git push ; '\'", "ambiguous ANSI-C quoting"),
    ("ansi-encoded", "Bash", r"$'\x72m' -rf x", "unsupported ANSI-C escape"),
    ("ansi-continued", "Bash", "echo $\\\n" + r"'\'' ; git push ; '\'", PUSH),
    ("ansi-ps", "PowerShell", r"echo $'a\' ; git push", PUSH),
    # #997. Refusals only: Bash backticks, here-strings the scan would misread, cmd bodies with apostrophes.
    ("bt-bare", "Bash", "echo `git push`", BACKTICK),
    ("bt-dq", "Bash", 'echo "`git push`"', BACKTICK),
    ("bt-ps-bash", "PowerShell", "bash -c 'echo `git push`'", BACKTICK),
    ("bt-msys", "Bash", "x=`MSYS_NO_PATHCONV=1 git status`", BACKTICK),
    ("bt-export", "Bash", "echo `export MSYS2_ARG_CONV_EXCL=*`", BACKTICK),
    ("bt-in-sub", "Bash", "echo $(echo `git push`)", BACKTICK),
    ("bt-eval", "Bash", "eval 'echo `git push`'", BACKTICK),
    ("bt-escaped", "Bash", r'echo "\`git push\`"', BACKTICK),
    ("bt-unknown", "Other", "echo `git push`", "ambiguous quoting"),
    ("bt-sq-literal", "Bash", "printf '%s' 'use `git push` here'", None),
    ("bt-ansi-literal", "Bash", r"printf $'a `git push` b'", None),
    ("bt-ps-escape", "PowerShell", 'Write-Output "a`tb"', None),
    ("bt-ps-continuation", "PowerShell", "Write-Output a `\n b", None),
    ("bt-cmd-literal", "Bash", "cmd /c 'echo a`b'", CMD_QUOTE),
    ("bt-cmd-dq-live", "Bash", 'cmd /c "echo a`b"', BACKTICK),
    ("hs-sq-hide", "PowerShell", "Write-Output @'\n'\n'@ ; git push ; Write-Output `'", HERE_STRING),
    ("hs-dq-hide", "PowerShell", 'Write-Output @"\n"\n"@ ; git push ; Write-Output `"', HERE_STRING),
    ("hs-sq-msys", "PowerShell", "Write-Output @'\n'\n'@ ; $env:MSYS_NO_PATHCONV = 1 ; Write-Output `'", HERE_STRING),
    ("hs-sq-apostrophe", "PowerShell", "Write-Output @'\ndon't\n'@", HERE_STRING),
    ("hs-sq-unterminated", "PowerShell", "Write-Output @'\ntext", HERE_STRING),
    ("hs-sq-indented-close", "PowerShell", "Write-Output @'\ntext\n '@", HERE_STRING),
    ("hs-sq-then-push", "PowerShell", "Write-Output @'\ntext\n'@ ; git push", PUSH),
    ("hs-dq-sub-push", "PowerShell", 'Write-Output @"\n$(git push)\n"@', HERE_STRING),
    ("hs-smart-close", "PowerShell", "Write-Output @'\nx\n\u2019@ ; git push ; Write-Output \n'@ ; Write-Output `'", HERE_STRING),
    ("hs-smart-open", "PowerShell", "Write-Output @\u2018\n'\n\u2019@ ; git push ; Write-Output `'", HERE_STRING),
    ("hs-dq-footer-in-sub", "PowerShell", 'Write-Output @"\n$(\n"@ ; git push ; Write-Output "\n)"', HERE_STRING),
    ("hs-sq-clean", "PowerShell", "git commit -m @'\nSubject line\n\nBody with \"double\" quotes; and git push text\n'@", None),
    ("hs-dq-clean", "PowerShell", 'Write-Output @"\nit\'s fine\n"@', None),
    ("hs-sq-crlf", "PowerShell", "Write-Output @'\r\ntext\r\n'@", None),
    ("hs-sq-trailing-space", "PowerShell", "Write-Output @' \ntext\n'@", None),
    ("hs-in-dq-string", "PowerShell", 'Write-Output "a @\'\nb"', None),
    ("hs-not-header", "PowerShell", "Write-Output user@'host'", None),
    ("hs-bash-literal", "Bash", "echo @'\nx'", None),
    ("cmd-bash-hide", "Bash", "cmd /c \"echo ' & git push & echo '\"", CMD_QUOTE),
    ("cmd-ps-hide", "PowerShell", "cmd /c \"echo ' & git push & echo '\"", CMD_QUOTE),
    ("cmd-k-hide", "Bash", "cmd /k \"echo ' & git push & echo '\"", CMD_QUOTE),
    ("cmd-pipe-hide", "Bash", "cmd /c \"echo '|git push|echo '\"", CMD_QUOTE),
    ("cmd-msys-hide", "Bash", "cmd /c \"echo ' & set MSYS_NO_PATHCONV=1 & echo '\"", CMD_QUOTE),
    ("cmd-fake-dry", "Bash", "cmd /c \"echo ' & git push origin x'-n'y & echo '\"", CMD_QUOTE),
    ("cmd-nested-bash", "Bash", "cmd /c \"bash -c 'git push'\"", CMD_QUOTE),
    ("cmd-apostrophe-data", "Bash", "cmd /c \"echo 'git push'\"", CMD_QUOTE),
    ("cmd-apostrophe-pair", "Bash", "cmd /c \"echo 'a' & echo 'b'\"", CMD_QUOTE),
    ("cmd-no-apostrophe", "Bash", 'cmd /c "echo a & echo b"', None),
    ("cmd-child-quotes", "Bash", "cmd /c \"echo ' & bash -c 'git push' & echo '\"", CMD_QUOTE),
    ("cmd-child-ps", "Bash", "cmd /c \"echo ' & powershell -c git 'push' & echo '\"", CMD_QUOTE),
    ("cmd-for-f", "Bash", "cmd /c \"for /f %i in ('git push') do echo %i\"", CMD_QUOTE),
    ("cmd-for-usebackq", "PowerShell", "cmd /c 'for /f \"usebackq\" %i in (`git push`) do echo %i'", CMD_QUOTE),
    # A refusal must not weaken the drive-token rule: the raw fallback misses a quote-split path.
    ("bt-drive-split", "Bash", "cat <<A\n'\nA\necho `date` x,\"/d\"/out\ncat <<B\n'\nB\n", BACKTICK),
    # A backtick before the line break hides the footer from PowerShell and joins $ to ( for the scan.
    ("hs-dq-joined-sub", "PowerShell", 'Write-Output @"\n$`\n(\n"@ ; git push ; Write-Output "\n)"', HERE_STRING),
    ("hs-dq-hidden-footer", "PowerShell", "Write-Output @\"\nfoo `\n\"@ '\n\"@ ; git push ; Write-Output `'", HERE_STRING),
    ("hs-dq-backtick", "PowerShell", 'Write-Output @"\nuse `x` here\n"@', HERE_STRING),
    # PowerShell reads ${ through to } as one name, across the closing delimiter.
    ("hs-dq-brace-var", "PowerShell", "echo @\"\n${\n\"@ ' }\n\"@ ; git push ; echo `'", HERE_STRING),
    ("hs-dq-variable", "PowerShell", 'Write-Output @"\nhello $name\n"@', HERE_STRING),
    # An arithmetic shift the heredoc reading mistakes must stay allowed.
    ("shift-line", "Bash", "y=$(echo $((1<<2))\necho hi)", None),
    ("hs-sq-backtick", "PowerShell", "Write-Output @'\nuse `x` here `\n'@ ; Write-Output ok", None),
    ("hs-unknown", "Other", "Write-Output @'\ntext\n'@", HERE_STRING),
    # Moved from GIT_RM_DRY_RUN_GRAMMAR: PowerShell hands git the escaped --no-dry-run.
    ("rm-ps-escape", "PowerShell", "git rm -n x `--no-dry-run", "subagents do not run git rm"),
    ("rm-bash-backtick", "Bash", "git rm -n x `--no-dry-run", BACKTICK),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id,tool,command,reason", QUOTE_CASES, ids=[row[0] for row in QUOTE_CASES])
def test_shell_quotes(host: str, case_id: str, tool: object, command: str, reason: str | None) -> None:
    proc = invoke(host, drive_token_payload(command, tool_name=tool), "agent")
    assert proc.stdout == ""
    if reason is None:
        assert (proc.returncode, proc.stderr) == (0, "")
    else:
        assert proc.returncode == 2, proc.stderr
        assert proc.stderr.startswith(f"Blocked by agent guard: {reason}"), proc.stderr
        assert " | " not in proc.stderr, proc.stderr


# #997 review. A refusal must not point the agent around the guard. A command
# moved into a script file is outside what the hook can read, and CLAUDE.md
# says to stop and report a refusal. A file is offered for literal text only.
# The whole of stderr is pinned. Checking for a few banned words, or only the
# text before the echoed command, let advice such as "run it through
# python -c" be added unnoticed.
STOP_AND_REPORT = (
    "Do not move the command into a script file or another wrapper to avoid "
    "this check; stop and report it"
)
BACKTICK_GUIDANCE = (
    f"{BACKTICK}. Write a substitution as $(...) so it is checked. For literal text, "
    f"use single quotes or pass it from a file with -F or --body-file. {STOP_AND_REPORT}"
)
HERE_STRING_GUIDANCE = (
    f"{HERE_STRING}. For literal text, pass it from a file with -F or --body-file. "
    "A here-string is accepted only in a PowerShell command, with ASCII quote "
    "delimiters, with no quote of its delimiter's kind (ASCII or typographic) in "
    f"the body, and with no $ or backtick in the expandable form. {STOP_AND_REPORT}"
)
CMD_QUOTE_GUIDANCE = f"{CMD_QUOTE}. {STOP_AND_REPORT}"
# With no known shell a backtick reuses an older refusal, which gives no advice.
AMBIGUOUS_GUIDANCE = "ambiguous quoting without a known shell"
# (case id, tool, command, the text the refusal echoes, the guidance before it)
REFUSAL_GUIDANCE = [
    ("backtick", "Bash", "echo `date`", "echo `date`", BACKTICK_GUIDANCE),
    ("backtick-escaped", "Bash", r'echo "\`date\`"', r'echo "\`date\`"', BACKTICK_GUIDANCE),
    ("backtick-nested", "PowerShell", "bash -c 'echo `date`'", "echo `date`", BACKTICK_GUIDANCE),
    ("backtick-unknown", "Other", "echo `date`", "echo `date`", AMBIGUOUS_GUIDANCE),
    ("here-string", "PowerShell", "Write-Output @'\ndon't\n'@", "Write-Output @'\ndon't\n'@", HERE_STRING_GUIDANCE),
    ("here-string-expandable", "PowerShell", 'Write-Output @"\n$name\n"@', 'Write-Output @"\n$name\n"@', HERE_STRING_GUIDANCE),
    (
        "here-string-typographic",
        "PowerShell",
        "Write-Output @\u2018\ntext\n\u2018@",
        "Write-Output @\u2018\ntext\n\u2018@",
        HERE_STRING_GUIDANCE,
    ),
    ("here-string-curly-body", "PowerShell", "Write-Output @'\nit\u2019s\n'@", "Write-Output @'\nit\u2019s\n'@", HERE_STRING_GUIDANCE),
    ("here-string-unknown", "Other", "Write-Output @'\ntext\n'@", "Write-Output @'\ntext\n'@", HERE_STRING_GUIDANCE),
    ("cmd", "Bash", "cmd /c \"echo 'a'\"", "echo 'a'", CMD_QUOTE_GUIDANCE),
    (
        "cmd-backtick",
        "PowerShell",
        "cmd /c 'for /f \"usebackq\" %i in (`ver`) do echo %i'",
        'for /f "usebackq" %i in (`ver`) do echo %i',
        CMD_QUOTE_GUIDANCE,
    ),
]


def whole_stderr_pattern(guidance: str, echo: str) -> str:
    # ASCII text must match exactly. How a typographic quote arrives depends on
    # the host's output encoding: the character itself, a best-fit ASCII one
    # or several bytes. Allow one to four characters in its place.
    echoed = ".{1,4}".join(re.escape(part) for part in re.split(r"[^\x00-\x7f]", echo))
    return re.escape(f"Blocked by agent guard: {guidance}: ") + echoed + r"\n"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "case_id,tool,command,echo,guidance", REFUSAL_GUIDANCE, ids=[row[0] for row in REFUSAL_GUIDANCE]
)
def test_refusal_guidance_is_pinned_and_never_relocates_the_command(
    host: str, case_id: str, tool: str, command: str, echo: str, guidance: str
) -> None:
    proc = invoke(host, drive_token_payload(command, tool_name=tool), "agent")
    assert proc.returncode == 2, proc.stderr
    assert proc.stdout == ""
    if echo.isascii():
        assert proc.stderr == f"Blocked by agent guard: {guidance}: {echo}\n"
    else:
        assert re.fullmatch(whole_stderr_pattern(guidance, echo), proc.stderr, re.DOTALL), proc.stderr


@pytest.mark.parametrize("host", HOSTS)
def test_backtick_refusal_with_a_node_drive_path_offers_no_script_file(host: str) -> None:
    """Two refusals can share one stderr. The Node hint once ended "or a script
    file", right after the backtick refusal said not to move the command into one."""
    command = 'node -e "x=`y`.match(/d/out)"'
    proc = invoke(host, drive_token_payload(command), "agent")
    assert proc.returncode == 2, proc.stderr
    drive_refusal = (
        "Refused: '/d/out' is a POSIX drive path where nothing converts it. "
        "cwd unavailable; no resolved path is claimed. "
        "This is a textual check; it does not know what the command would do. "
        "Write it drive-qualified (D:/... or D:\\...); for prose, write the text to a file "
        "(for example with the Write tool) and pass it with -F / --body-file. "
        "If this is a JavaScript regex literal, use new RegExp(...)."
    )
    assert proc.stderr == f"Blocked by agent guard: {BACKTICK_GUIDANCE}: {command} | {drive_refusal}\n"
    # The only script file named is the one the agent is told not to use.
    assert "script" not in proc.stderr.replace(STOP_AND_REPORT, "")
    assert drive_refusal.endswith(NODE_REGEX_HINT)


# Malformed or unrecognised payloads must fail CLOSED: any exit code other than
# 2 is non-blocking, so "I could not parse this" has to mean "block".
MALFORMED = [
    ("not json", "{not json"),
    ("empty stdin", ""),
    ("empty object", "{}"),
    ("no tool_input", '{"tool_name":"Bash"}'),
    ("empty tool_input", '{"tool_input":{}}'),
    ("no command field", '{"tool_input":{"description":"rm -rf tmp"}}'),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("label,payload", MALFORMED, ids=[m[0] for m in MALFORMED])
def test_guard_fails_closed(host: str, label: str, payload: str) -> None:
    assert invoke(host, payload, "main").returncode == 2


@pytest.mark.parametrize("host", HOSTS)
def test_unknown_command_field_is_still_inspected(host: str) -> None:
    """A renamed command field must not slip past unexamined."""
    payload = json.dumps(
        {
            "tool_name": "Bash",
            "permission_mode": "default",
            "tool_input": {"shellCommand": "export MSYS_NO_PATHCONV=1"},
        }
    )
    assert invoke(host, payload, "main").returncode == 2


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "command,expected",
    [
        ("MSYS_NO_PATHCONV=1 git status", "deny"),
        ("setx MSYS2_ARG_CONV_EXCL *", "deny"),
        ("git status --short", "allow"),
    ],
)
def test_bypass_mode_keeps_windows_safeguards(
    host: str,
    command: str,
    expected: str,
) -> None:
    assert outcome(host, command, "main", "bypassPermissions") == expected


# xargs can append an unseen --no-dry-run at the head or behind control syntax.
XARGS_PUSH_PROFILE_SPLIT = [
    "echo --no-dry-run | xargs git push --dry-run origin HEAD:main",
    "echo --no-dry-run | { xargs git push --dry-run origin HEAD:main; }",
    "echo --no-dry-run | xargs git push --dry-run origin :wt/foo",
    "echo --no-dry-run | { xargs git push --dry-run origin :wt/foo; }",
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "mode",
    ["", "default", "auto", "acceptEdits", "plan", "dontAsk", "bypassPermissions"],
)
@pytest.mark.parametrize("command", XARGS_PUSH_PROFILE_SPLIT)
def test_xargs_open_arguments_keep_profile_push_policy(host, mode, command):
    assert outcome(host, command, "main", mode) == "allow", context(command, "main", mode)
    proc = invoke_mode(host, command, "agent", mode)
    where = context(command, "agent", mode)
    assert proc.returncode == 2, f"{where}: {proc.stdout}{proc.stderr}"
    assert proc.stderr.startswith("Blocked by agent guard:"), f"{where}: {proc.stderr}"
    assert "subagents do not push" in proc.stderr, f"{where}: {proc.stderr}"


# The flag is a property of ONE segment. A future change that made it
# command-wide would silently deny these, and no other row would notice.
XARGS_SEGMENT_SCOPE = [
    "find . | xargs echo hi; git push --dry-run origin :wt/foo",
    "find . | xargs echo hi; git rm -n retained",
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("command", XARGS_SEGMENT_SCOPE)
def test_xargs_open_arguments_are_scoped_to_one_segment(host, command):
    for profile in ("main", "agent"):
        assert outcome(host, command, profile, "default") == "allow", context(command, profile, "default")


HOOK_SCRIPTS = sorted((GUARD.parent).glob("*.ps1"))

# Historical incident-shaped commands are DATA passed to the hook; none is executed.
SUPPRESSION_FORMS = [
    "{name}=1 npx example --output /c/incident",
    "export {name}=0",
    "export {name}",
    "env {name}=* gh example",
    'cmd /c "set {name}=0 && echo inert"',
    "$env:{name} = '0'",
    "Set-Item Env:{name} '0'",
    "Set-Content Env:{name} '0'",
    "[Environment]::SetEnvironmentVariable('{name}','0','Process')",
    "[System.Environment]::SetEnvironmentVariable('{name}','0','User')",
    "setx {name} 0",
    "git status; {name}=0 echo inert",
    "git status\nexport {name}=0",
    "bash -c 'export {name}=0; echo inert'",
    'powershell -Command "$env:{name}=0"',
    'cmd /c "set /a {name}=1"',
    r"Set-Item -Path Env:\{name} -Value 1",
    "export -n {name}=1",
    'echo "$(export {name}=1)"',
    "$env:{name}++",
    "++$env:{name}",
    "$env:{name}--",
    "--$env:{name}",
    'cmd /c "set /a {name} += 1"',
    'cmd /c "set /a harmless=0,{name}=1"',
]
SUPPRESSION_FORMS += [f"$env:{{name}} {operator} '1'" for operator in ("+=", "-=", "*=", "/=", "%=", "??=")]
SUPPRESSION_FORMS += [f'cmd /c "set /a {{name}}{operator}1"' for operator in
                      ("+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=")]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
@pytest.mark.parametrize("permission", ("default", "auto", "bypassPermissions"))
@pytest.mark.parametrize("name", ("MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL"))
def test_suppression_forms_are_profile_and_permission_invariant(host, profile, permission, name):
    for template in SUPPRESSION_FORMS:
        command = template.format(name=name)
        assert outcome(host, command, profile, permission) == "deny", command


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
@pytest.mark.parametrize("permission", ("default", "auto", "bypassPermissions"))
def test_safe_native_and_full_blob_controls_allow(host, profile, permission):
    for command in (r"npx playwright test --output D:\scratch\results", "git status --short",
                    "git ls-tree -z HEAD -- scripts/preflight-worktree-environment.ps1",
                    "git cat-file blob " + "a" * 40,
                    "Write-Output 'MSYS_NO_PATHCONV=1'", "rg 'export MSYS_NO_PATHCONV' .",
                    "git commit -m 'Document MSYS_NO_PATHCONV=1 as historical input'"):
        assert outcome(host, command, profile, permission) == "allow", command


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
def test_unknown_permission_mode_fails_closed(host, profile):
    assert outcome(host, "git status", profile, "futureUnknownMode") == "deny"


@pytest.mark.parametrize("host", HOSTS)
def test_denied_payload_never_executes_its_child(host, tmp_path):
    sentinel = tmp_path / "child-was-executed"
    command = "$env:MSYS_NO_PATHCONV='0'; Set-Content -LiteralPath '" + str(sentinel) + "' -Value BAD"
    assert outcome(host, command, "main", "bypassPermissions") == "deny"
    assert not sentinel.exists()


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
def test_internal_error_inputs_exit_exactly_two_under_every_profile(host, profile):
    for payload in ("", "{invalid", "{}", '{"permission_mode":"default","tool_input":{}}',
                    '{"permission_mode":"bypassPermissions","tool_input":{"command":"echo unterminated\'"}}'):
        assert invoke(host, payload, profile).returncode == 2


@pytest.mark.parametrize("script", HOOK_SCRIPTS, ids=lambda p: p.name)
def test_hook_source_is_ascii_with_bom(script: Path) -> None:
    """Windows PowerShell 5.1 reads a BOM-less .ps1 as CP1252.

    A single UTF-8 em dash then decodes to U+201D, which PowerShell treats as a
    string delimiter: the guard becomes a parser error and exits 1. Exit 1 is
    non-blocking, so the hook fails OPEN while appearing installed. Every hook
    in this directory is pinned, not just the one that was bitten.
    """
    raw = script.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), f"{script.name} lost its UTF-8 BOM"
    offenders = [(i, hex(b)) for i, b in enumerate(raw[3:]) if b > 127]
    assert not offenders, f"non-ASCII bytes in {script.name}: {offenders[:5]}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("script", HOOK_SCRIPTS, ids=lambda p: p.name)
def test_hook_source_parses(host: str, script: Path) -> None:
    """A hook that cannot be parsed exits non-2 and silently permits the call."""
    proc = subprocess.run(
        [
            host,
            "-NoProfile",
            "-Command",
            f"$errors = $null; "
            f"$null = [System.Management.Automation.Language.Parser]::ParseFile("
            f"'{script}', [ref]$null, [ref]$errors); "
            f"if ($errors.Count) {{ $errors[0].Message; exit 1 }}",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"{script.name} fails to parse under {host}: {proc.stdout}{proc.stderr}"


# Subagents cannot remove tracked paths, even with approval.
GIT_RM_FORMS = [
    "git rm retained",
    "git rm -r retained",
    "git rm -f retained",
    "git rm --cached retained",
    "git -C ../wt rm retained",
    "git status && git rm retained",
    'sh -c "git rm retained"',
]
STANDARD_MODES = ("default", "acceptEdits", "plan", "dontAsk")
# None drops the permission_mode key from the payload entirely.
EVERY_MODE = (None, "", *STANDARD_MODES, "auto", "bypassPermissions")
EVERY_MODE_IDS = ["missing", "empty", *STANDARD_MODES, "auto", "bypassPermissions"]


def invoke_mode(host: str, command: str, profile: str, mode: str | None) -> subprocess.CompletedProcess:
    body: dict = {"tool_name": "Bash", "tool_input": {"command": command}}
    if mode is not None:
        body["permission_mode"] = mode
    return invoke(host, json.dumps(body), profile)


def context(command: str | None, profile: str | None = None, mode: str | None = None) -> str:
    """Name the row in an assertion message: which command, profile and mode failed."""
    return f"command={command!r} profile={profile!r} mode={mode!r}"


def assert_agent_hard_deny(
    proc: subprocess.CompletedProcess,
    command: str | None = None,
    mode: str | None = None,
) -> None:
    # A guard crash also exits 2 with empty stdout; the prefix and the absence
    # of the fail-closed wording prove this deny is a verdict, not an error.
    where = context(command, "agent", mode)
    assert proc.returncode == 2, f"{where}: {proc.stdout}{proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"
    assert proc.stderr.startswith("Blocked by agent guard:"), f"{where}: {proc.stderr}"
    # Pin the reason too: a deny from an unrelated rule is not this contract.
    assert "subagents do not run git rm" in proc.stderr, f"{where}: {proc.stderr}"
    assert "failing closed" not in proc.stderr, f"{where}: {proc.stderr}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
@pytest.mark.parametrize("command", GIT_RM_FORMS)
def test_agent_git_rm_is_hard_deny_in_every_mode(host, mode, command):
    assert_agent_hard_deny(invoke_mode(host, command, "agent", mode), command, mode)


# (command, proven dry run). git rm parses options after a pathspec, lets the
# last of --dry-run / --no-dry-run win, and stops at -- or --end-of-options.
# Anything the guard cannot read with certainty is not a proven dry run.
GIT_RM_DRY_RUN_EVERY_MODE = [
    ("git rm --cached --dry-run x", True),
    ("git rm x --no-dry-run -n", True),
    ("git rm -n --no-dry-run x", False),
    ("git rm --dry x", False),
]
GIT_RM_DRY_RUN_GRAMMAR = [
    ("git rm -n x", True),
    ("git rm --dry-run x", True),
    ("git rm x -n", True),
    ("git rm -qn x", True),
    ("git rm -fn x", True),
    # -nq: the third bundle the owner named in decision D-BUNDLE.
    ("git rm -nq x", True),
    ("git rm -q --dry-run -- x", True),
    ("git rm --dry-run --no-dry-run x", False),
    ("git rm -- -n", False),
    ("git rm --end-of-options -n x", False),
    ("git rm -N x", False),
    ("git rm --whatif x", False),
    ("git rm --pathspec-from-file=list -n", False),
    ('sh -c "git rm -n --no-dry-run x"', False),
    # The shell or xargs can hand git a --no-dry-run the guard never reads.
    ("git rm -n x \\--no-dry-run", False),
    ("git rm -n x $'--no-dry-run'", False),
    ("git rm -n {--no-dry-run,x}", False),
    # The PowerShell backtick form is the QUOTE_CASES row "rm-ps-escape": this
    # table sends Bash, where a backtick is now refused before the rm grammar.
    ("git rm -n x,--no-dry-run", False),
    ("git rm -n *", False),
    ("echo --no-dry-run | xargs git rm -n x", False),
    # xargs behind control syntax is not the segment head, so the head-position
    # branch never fires and the every-position scan carries the flag itself.
    ("echo --no-dry-run | { xargs git rm -n x; }", False),
    ("if true; then xargs git rm -n x; fi", False),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
def test_git_rm_dry_run_is_proven_in_every_mode(host, mode):
    for command, proven in GIT_RM_DRY_RUN_EVERY_MODE:
        assert_git_rm_verdict(host, command, mode, proven)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("command,proven", GIT_RM_DRY_RUN_GRAMMAR, ids=[c for c, _ in GIT_RM_DRY_RUN_GRAMMAR])
def test_git_rm_dry_run_grammar(host, command, proven):
    assert_git_rm_verdict(host, command, "default", proven)


def assert_git_rm_verdict(host, command, mode, proven):
    proc = invoke_mode(host, command, "agent", mode)
    if proven:
        assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", ""), context(command, "agent", mode)
    else:
        assert_agent_hard_deny(proc, command, mode)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
def test_auto_keeps_profile_policy(host, profile):
    for command in ("git push", "git merge feature", "git merge --abort"):
        assert outcome(host, command, profile, "auto") == ("deny" if profile == "agent" else "allow")
    assert outcome(host, "echo safe", profile, "futureUnknownMode") == "deny"
    for payload in ('{"permission_mode":"auto","tool_input":{}}',
                    json.dumps({"tool_name": "Bash", "permission_mode": "auto",
                                "tool_input": {"command": "echo unterminated'"}})):
        assert invoke(host, payload, profile).returncode == 2


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
def test_push_preview_is_allowed_in_every_mode(host, profile, mode):
    command = "git push --dry-run origin :wt/foo"
    proc = invoke_mode(host, command, profile, mode)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", ""), context(command, profile, mode)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", ("default", "auto", "bypassPermissions"))
def test_agent_push_preview_cannot_mask_removal(host, mode):
    preview = "git push --dry-run origin :retained"
    for command in (preview + "; git rm retained", "git rm retained; " + preview):
        assert_agent_hard_deny(invoke_mode(host, command, "agent", mode), command, mode)


# Omitting -GuardProfile must still select the restrictive agent profile.
# Most helpers supply the profile explicitly, so exercise the default separately.
def invoke_default_profile(host: str, command: str, mode: str | None) -> subprocess.CompletedProcess:
    body: dict = {"tool_name": "Bash", "tool_input": {"command": command}}
    if mode is not None:
        body["permission_mode"] = mode
    return subprocess.run(
        [host, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(GUARD)],
        input=json.dumps(body),
        capture_output=True,
        text=True,
    )


DEFAULT_PROFILE_DENIALS = {
    "git push origin HEAD": "subagents do not push",
    "git merge origin/main": "subagents do not merge",
    "git rm retained": "subagents do not run git rm",
}


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
@pytest.mark.parametrize("command", DEFAULT_PROFILE_DENIALS)
def test_omitted_profile_argument_is_the_agent_profile(host, mode, command):
    proc = invoke_default_profile(host, command, mode)
    where = context(command, "<omitted>", mode)
    assert proc.returncode == 2, f"{where}: {proc.stdout}{proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"
    assert proc.stderr.startswith("Blocked by agent guard:"), f"{where}: {proc.stderr}"
    assert DEFAULT_PROFILE_DENIALS[command] in proc.stderr, f"{where}: {proc.stderr}"
    # A crash also exits 2 with empty stdout, so the absence of the fail-closed
    # wording is what proves this is a verdict rather than an error.
    assert "failing closed" not in proc.stderr, f"{where}: {proc.stderr}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
def test_omitted_profile_argument_still_allows_read_only_work(host, mode):
    # Without this control the test above would also pass against a guard that
    # denied every command it was given.
    proc = invoke_default_profile(host, "git status --short", mode)
    where = context("git status --short", "<omitted>", mode)
    assert proc.returncode == 0, f"{where}: {proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"


# A profile name the guard does not know must not pick a policy by accident.
# The empty string and a trailing space are the two spellings a hand-edited
# registration actually produces; this is the fail-closed half of the pair whose
# other half is test_profile_matching_is_case_insensitive_in_both_directions.
@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("supervisor", "", "agent "), ids=["unknown", "empty", "trailing-space"])
def test_an_unrecognised_profile_fails_closed(host, profile):
    payload = json.dumps({"tool_name": "Bash", "permission_mode": "default",
                          "tool_input": {"command": "git status --short"}})
    proc = invoke(host, payload, profile)
    where = f"profile={profile!r}"
    assert proc.returncode == 2, f"{where}: {proc.stdout}{proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"
    assert "Unknown guard profile" in proc.stderr, f"{where}: {proc.stderr}"


# PowerShell's `-in` / `-eq` are case-insensitive, so `MAIN` resolves to the
# PERMISSIVE profile. This is load-bearing, not trivia: it is why
# tests/test_agent_workflow_contracts.py has to resolve a registration's profile
# instead of comparing it to the literal string "-GuardProfile main", which would
# miss `-GuardProfile MAIN` or `-G main`.
@pytest.mark.parametrize("host", HOSTS)
def test_profile_matching_is_case_insensitive_in_both_directions(host):
    push = json.dumps({"tool_name": "Bash", "permission_mode": "default",
                       "tool_input": {"command": "git push origin HEAD"}})
    denied = invoke(host, push, "AGENT")
    assert denied.returncode == 2, denied.stdout + denied.stderr
    # The guard echoes the profile string it was given, so the message names the
    # registration that produced the verdict.
    assert denied.stderr.startswith("Blocked by AGENT guard:"), denied.stderr
    assert invoke(host, push, "MAIN").returncode == 0, "MAIN must resolve to the main profile"


# A benign command must not hide a second executable field. The same text
# in the description is free-form metadata.
@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
def test_a_benign_command_field_cannot_shield_a_second_one(host, profile):
    payload = json.dumps(
        {
            "tool_name": "Bash",
            "permission_mode": "default",
            "tool_input": {"command": "git status --short", "code": "export MSYS_NO_PATHCONV=1"},
        }
    )
    proc = invoke(host, payload, profile)
    where = f"profile={profile}"
    assert proc.returncode == 2, f"{where}: {proc.stdout}{proc.stderr}"
    assert "export exposes an MSYS path-conversion override" in proc.stderr, f"{where}: {proc.stderr}"
    assert "failing closed" not in proc.stderr, f"{where}: {proc.stderr}"
    # `description` is free text alongside a real command field. On its own it
    # leaves no command field at all, which MALFORMED pins as a fail-closed
    # deny -- a different contract, not the same one.
    benign = json.dumps(
        {
            "tool_name": "Bash",
            "permission_mode": "default",
            "tool_input": {"command": "git status --short", "description": "export MSYS_NO_PATHCONV=1"},
        }
    )
    assert invoke(host, benign, profile).returncode == 0, where


# --- the guard's own arguments are classified, not bound -----------------------
#
# The entry point parses $args instead of declaring a typed parameter, because a
# [string] parameter made PowerShell raise a binding error BEFORE the script body
# ran: `-GuardProfile` with no value, and the parameter given twice, both exited
# 1. Exit 1 is non-blocking under the PreToolUse contract, so a malformed
# registration failed OPEN with nothing able to catch it. A bare positional
# argument was worse than that -- it bound to the parameter positionally, so a
# registration ending in a stray `main` silently selected the PERMISSIVE profile.
def invoke_arguments(host: str, command: str, arguments: list[str], mode: str = "default") -> subprocess.CompletedProcess:
    body: dict = {"tool_name": "Bash", "tool_input": {"command": command}}
    if mode is not None:
        body["permission_mode"] = mode
    return subprocess.run(
        [host, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(GUARD), *arguments],
        input=json.dumps(body),
        capture_output=True,
        text=True,
    )


# (arguments, the reason the guard must give)
MALFORMED_ARGUMENTS = [
    (["-GuardProfile"], "Guard profile argument has no value"),
    (["-G"], "Guard profile argument has no value"),
    (["-GuardProfile", "main", "-GuardProfile", "agent"], "Guard profile given more than once"),
    # PowerShell does not bind the = form at all, so it is a stray token.
    (["-GuardProfile=main"], "Unrecognized guard argument"),
    # The one that used to pick the permissive profile by position.
    (["main"], "Unrecognized guard argument"),
    (["-GuardProfile", "main", "extra"], "Unrecognized guard argument"),
    (["-Bogus", "1"], "Unrecognized guard argument"),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("arguments,reason", MALFORMED_ARGUMENTS, ids=[" ".join(a) or "empty" for a, _ in MALFORMED_ARGUMENTS])
def test_a_malformed_profile_argument_fails_closed(host, arguments, reason):
    # A destructive-free payload, so the only thing that can deny is the
    # argument itself.
    proc = invoke_arguments(host, "git status --short", arguments)
    where = f"arguments={arguments}"
    assert proc.returncode == 2, f"{where}: exit {proc.returncode} is non-blocking: {proc.stdout}{proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"
    assert reason in proc.stderr, f"{where}: {proc.stderr}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("arguments", [a for a, _ in MALFORMED_ARGUMENTS], ids=[" ".join(a) or "empty" for a, _ in MALFORMED_ARGUMENTS])
def test_a_malformed_profile_argument_cannot_select_the_owner_profile(host, arguments):
    # The sharper form of the test above: a malformed registration must not let
    # an agent-denied verb through. `main` as a bare positional did exactly that.
    proc = invoke_arguments(host, "git push origin HEAD", arguments)
    assert proc.returncode == 2, f"arguments={arguments}: {proc.stdout}{proc.stderr}"


# The spellings PowerShell itself accepts, which the parser must keep accepting:
# the parameter normalises `-X:value` into two tokens and binds any unambiguous
# prefix, so all four of these are the same registration.
@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "arguments,expected",
    [
        ([], 2),
        (["-GuardProfile", "agent"], 2),
        (["-GuardProfile", "main"], 0),
        (["-GuardProfile:main"], 0),
        (["-G", "main"], 0),
        (["-G:main"], 0),
        (["-GuardProfile", "MAIN"], 0),
    ],
    ids=["absent", "agent", "main", "colon", "abbrev", "abbrev-colon", "cased"],
)
def test_the_supported_profile_spellings_still_resolve(host, arguments, expected):
    proc = invoke_arguments(host, "git push origin HEAD", arguments)
    where = f"arguments={arguments}"
    assert proc.returncode == expected, f"{where}: {proc.stdout}{proc.stderr}"
    # The read-only control must be allowed under every one of them, or this
    # test would pass against a guard that denied everything.
    assert invoke_arguments(host, "git status --short", arguments).returncode == 0, where


# --- every string field of tool_input is classified ---------------------------
#
# `Get-CandidateCommands` used to scan non-declared fields only when NO declared
# field was found, so a payload pairing a benign declared field with a renamed or
# additional command-bearing one had that second field examined by nothing.
MIXED_FIELD_PAYLOADS = [
    ({"command": "git status --short", "shellLine": "export MSYS_NO_PATHCONV=1"}, 2),
    ({"script": "git status --short", "shellLine": "export MSYS_NO_PATHCONV=1"}, 2),
    ({"command": "git status --short", "code": "export MSYS_NO_PATHCONV=1"}, 2),
    ({"zzz": "git status --short", "shellLine": "export MSYS_NO_PATHCONV=1"}, 2),
    # description stays free-text metadata, with a real command field present.
    ({"command": "git status --short", "description": "export MSYS_NO_PATHCONV=1"}, 0),
    # A non-string field alongside a benign command is not a command.
    ({"command": "git status --short", "timeout": 120}, 0),
    ({"command": "git status --short", "script": "git status", "note": "git log -1"}, 0),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("profile", ("main", "agent"))
@pytest.mark.parametrize(
    "fields,expected", MIXED_FIELD_PAYLOADS, ids=[",".join(sorted(f)) for f, _ in MIXED_FIELD_PAYLOADS]
)
def test_every_string_field_of_tool_input_is_classified(host, profile, fields, expected):
    payload = json.dumps({"tool_name": "Bash", "permission_mode": "default", "tool_input": fields})
    proc = invoke(host, payload, profile)
    where = f"fields={sorted(fields)} profile={profile}"
    assert proc.returncode == expected, f"{where}: {proc.stdout}{proc.stderr}"
    if expected == 2:
        assert "export exposes an MSYS path-conversion override" in proc.stderr, f"{where}: {proc.stderr}"
        # A verdict, not a crash or a fail-closed bail-out.
        assert "failing closed" not in proc.stderr, f"{where}: {proc.stderr}"


# --- a subagent is identified by agent_id, and tightens to the agent profile --
#
# The project hook runs with -GuardProfile main. Subagent calls depend on the
# harness supplying agent_id to activate the three extra restrictions.
#
# `agent_id` is the harness's own answer. The installed CLI's hook schema (2.1.296)
# documents it as "Present only when the hook fires from within a subagent" and
# "Absent for the main thread, even in --agent sessions", with the explicit
# instruction to "Use this field (not agent_type) to distinguish subagent calls
# from main-thread calls".
#
# These cases drive the guard with synthetic payloads, which proves the guard's
# own branch. They do NOT establish that the harness populates the field at run
# time -- that needs a live capture, which is an owner action.
def invoke_identified(
    host: str,
    command: str,
    profile: str,
    *,
    agent_id: str | None = None,
    agent_type: str | None = None,
    mode: str = "default",
) -> subprocess.CompletedProcess:
    body: dict = {"tool_name": "Bash", "permission_mode": mode, "tool_input": {"command": command}}
    if agent_id is not None:
        body["agent_id"] = agent_id
    if agent_type is not None:
        body["agent_type"] = agent_type
    return invoke(host, json.dumps(body), profile)


AGENT_ONLY_DENIALS = {
    "git push origin HEAD": "subagents do not push",
    "git push --mirror origin": "subagents do not push",
    "git push origin :wt/foo": "subagents do not push",
    "git merge origin/main": "subagents do not merge",
    "git rm retained": "subagents do not run git rm",
}


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
@pytest.mark.parametrize("command", AGENT_ONLY_DENIALS)
def test_a_subagent_payload_tightens_the_main_profile(host, mode, command):
    proc = invoke_identified(
        host, command, "main", agent_id="agent_01HZX", agent_type="general-purpose", mode=mode
    )
    where = context(command, "main+agent_id", mode)
    assert proc.returncode == 2, f"{where}: {proc.stdout}{proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"
    assert proc.stderr.startswith("Blocked by agent guard:"), f"{where}: {proc.stderr}"
    assert AGENT_ONLY_DENIALS[command] in proc.stderr, f"{where}: {proc.stderr}"
    assert "failing closed" not in proc.stderr, f"{where}: {proc.stderr}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("command", AGENT_ONLY_DENIALS)
def test_a_main_thread_payload_keeps_the_registered_profile(host, command):
    # The other half of the pair. Without this, the test above would also pass
    # against a guard that had simply been switched to the agent profile.
    absent = invoke_identified(host, command, "main")
    assert (absent.returncode, absent.stdout) == (0, ""), f"agent_id absent must stay on main: {absent.stderr}"
    # An empty or whitespace value is not an identifier.
    for blank in ("", "   "):
        proc = invoke_identified(host, command, "main", agent_id=blank)
        assert (proc.returncode, proc.stdout) == (0, ""), f"agent_id={blank!r} must stay on main: {proc.stderr}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("command", AGENT_ONLY_DENIALS)
def test_agent_type_alone_does_not_tighten_the_profile(host, command):
    # `agent_type` is also present on the main thread of an `--agent` session,
    # so keying on it would deny the owner's own push. The schema says to use
    # `agent_id`, and this pins that reading.
    proc = invoke_identified(host, command, "main", agent_type="general-purpose")
    assert (proc.returncode, proc.stdout) == (0, ""), f"agent_type alone must not tighten: {proc.stderr}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("mode", EVERY_MODE, ids=EVERY_MODE_IDS)
def test_a_subagent_payload_still_allows_read_only_work(host, mode):
    proc = invoke_identified(
        host, "git status --short", "main", agent_id="agent_01HZX", mode=mode
    )
    where = context("git status --short", "main+agent_id", mode)
    assert proc.returncode == 0, f"{where}: {proc.stderr}"
    assert not proc.stdout, f"{where}: {proc.stdout}"


# --- drive-token rule: unconverted POSIX drive paths --------------------------
#
# docs/msys_destination_validation/PLANNING.md. A POSIX drive path such as
# `/d/x` that reaches a native Windows program unconverted resolves against the
# root of the CURRENT drive: from cwd D: it becomes D:\d\x. Two such trees were
# created that way. These cases pin the planning document's case table (allow,
# refuse and limit rows) and its message, profile, position, false-positive,
# nesting and stderr rows. Every node id is the planning document's own label.
#
# Everything here is classification only: each command is DATA on the hook's
# stdin and none of them is ever executed.
#
# The refusal names the token "as written". The token is defined as
# /<letter>/<one segment>, so for `/d/development/x` the regex match is
# `/d/development`. The R-row assertions check the reason prefix immediately
# followed by that match, which holds whether the guard echoes the match or the
# whole path. The P1 rows use single-segment tokens, where both readings agree,
# so they can pin the exact text.

DRIVE_REFUSED = "Refused: '"
DRIVE_REFUSED_CONSERVATIVE = "Refused conservatively: '"
DRIVE_PREFIXES = (DRIVE_REFUSED, DRIVE_REFUSED_CONSERVATIVE)
# "Resolves to" in the case table assumes cwd on D:.
DRIVE_CWD = "D:\\work"

PS = ("PowerShell",)
BASH = ("Bash",)
EITHER = ("Bash", "PowerShell")

# (id, tool_name values, command, expected, refused token)
#   allow          - exit 0, neither drive-token prefix nor "failing closed"
#   refuse         - deny carrying either drive-token prefix followed by the token
# A row that applies to either tool is evaluated under both tool names.
DRIVE_TOKEN_CASES: list[tuple[str, tuple[object, ...], str, str, str | None]] = [
    # --- allow rows -----------------------------------------------------------
    ("A1", PS, "Get-Content -LiteralPath D:\\development\\x", "allow", None),
    ("A2", PS, "New-Item -ItemType Directory -Path 'D:/development/x'", "allow", None),
    ("A3", PS, "C:\\Users\\aviha\\x", "allow", None),
    ("A4", BASH, "gh run download 1 -D /d/development/x", "allow", None),
    ("A5", BASH, "npx vitest list --json=/c/Users/x/out.json", "allow", None),
    ("A6", BASH, "git -C /d/development/wt worktree prune --dry-run", "allow", None),
    ("A7", BASH, "OUT=/d/x python tool.py", "allow", None),
    ("A8", BASH, "python -c \"open(r'D:/development/x','w')\"", "allow", None),
    ("A9", EITHER, 'cmd /c "rmdir /s /q tmp"', "allow", None),
    ("A10a", EITHER, "curl https://host/d/x", "allow", None),
    ("A10b", EITHER, "cat ./d/x", "allow", None),
    ("A10c", EITHER, "cat docs/d/x", "allow", None),
    ("A10d", EITHER, "gh api repos/o/r/contents/d/x", "allow", None),
    ("A11", BASH, "ls //d/x", "allow", None),
    ("A12", BASH, "git rev-parse origin/main:.claude/x", "allow", None),
    ("A13", BASH, "cat /tmp/x", "allow", None),
    # --- allow rows added in planning review ----------------------------------
    ("A14", BASH, 'bash -c "gh run download 1 -D /d/x"', "allow", None),
    ("A15", BASH, ".venv/Scripts/python.exe -c \"open(r'D:/x')\"", "allow", None),
    ("A16", BASH, 'find . -path "*/d/*"', "allow", None),
    ("A17", BASH, "rg -g '!**/c/**' pattern", "allow", None),
    ("A18", PS, "Get-Item %USERPROFILE%/a/b", "allow", None),
    ("A19", BASH, "cat ${HOME}/c/x", "allow", None),
    ("A20", PS, "Get-Item (Get-Location)/d/x", "allow", None),
    ("A21", EITHER, "cat ~/d/x", "allow", None),
    ("A22", BASH, "python -m pytest -c /d/x/pytest.ini", "allow", None),
    ("A23", BASH, "python tool.py -c /d/x", "allow", None),
    # --- converted colon-bound and doubled-slash forms (measured 2026-10-28 in
    # Bash: `-Path:/d/x` -> `-Path:D:/x`, `/d//x` -> `D:/x`, `-X:/c/y` ->
    # `-X:C:/y`) and their drive-qualified PowerShell equivalent ---------------
    ("A24", PS, "Set-Content -Path:D:/x -Value hi", "allow", None),
    ("A25", BASH, "tool -Path:/d/x", "allow", None),
    ("A26", BASH, "tool /d//x", "allow", None),
    # --- refuse rows ----------------------------------------------------------
    ("R1", PS, "New-Item -ItemType Directory /d/development/x", "refuse", "/d/development"),
    ("R2", PS, "gh run download 1 -D /d/development/x", "refuse", "/d/development"),
    ("R3", PS, "[IO.Path]::GetFullPath('/c/Users/x')", "refuse", "/c/Users"),
    ("R4", BASH, "python -c \"import os; os.makedirs('/d/development/x')\"", "refuse", "/d/development"),
    ("R5", BASH, "node -e \"require('fs').mkdirSync('/c/Users/x',{recursive:true})\"", "refuse", "/c/Users"),
    ("R6", BASH, "powershell -NoProfile -Command 'New-Item /d/x -ItemType Directory'", "refuse", "/d/x"),
    ("R7", PS, 'pwsh -c "Set-Content /c/x/y.txt hi"', "refuse", "/c/x"),
    # Only the second token is unconverted: the first leads its word.
    ("R8", BASH, 'tool --paths "/d/x,/c/y"', "refuse", "/c/y"),
    ("R9", BASH, 'tool "-D /d/x"', "refuse", "/d/x"),
    ("R10", BASH, "bash -c \"python -c \\\"open('/d/x','w')\\\"\"", "refuse", "/d/x"),
    ("R11", PS, "Get-Date > /d/out.txt", "refuse", "/d/out.txt"),
    # R12: strict tool_name. A leading-word token that the Bash tool WOULD
    # convert is refused when tool_name is anything other than exactly "Bash".
    ("R12-absent", (OMIT,), "ls /d/x", "refuse", "/d/x"),
    ("R12-null", (None,), "ls /d/x", "refuse", "/d/x"),
    ("R12-number", (5,), "ls /d/x", "refuse", "/d/x"),
    ("R12-lowercase", ("bash",), "ls /d/x", "refuse", "/d/x"),
    ("R12-trailing-space", ("Bash ",), "ls /d/x", "refuse", "/d/x"),
    ("R12-unknown", ("Foo",), "ls /d/x", "refuse", "/d/x"),
    ("R13", PS, "git -C /d/development/wt status", "refuse", "/d/development"),
    ("R14", PS, "gh run download 1 -D/d/x", "refuse", "/d/x"),
    # --- refuse rows added in planning review ---------------------------------
    ("R15", BASH, 'cmd /c "python x.py /d/x"', "refuse", "/d/x"),
    ("R16", BASH, "eval 'tool \"-D /d/x\"'", "refuse", "/d/x"),
    ("R17", BASH, ".venv/Scripts/python.exe -I -c \"import os; os.makedirs('/d/x')\"", "refuse", "/d/x"),
    ("R18", BASH, "cat <<'EOF' > f.txt\n/d/x\nEOF", "refuse", "/d/x"),
    ("R19", BASH, "python - <<<\"import os; os.makedirs('/d/x')\"", "refuse", "/d/x"),
    # The Bash converted-position rule alone would allow R20-R22 (`x=` is a
    # converted prefix); only the interpreter-code-body rule, with option-value
    # tracking, refuses them.
    ("R20", BASH, 'python -c "x=/d/y"', "refuse", "/d/y"),
    ("R21", BASH, 'python -W ignore -c "x=/d/y"', "refuse", "/d/y"),
    ("R22", BASH, 'node --require x -e "x=/d/y"', "refuse", "/d/y"),
    # --- PowerShell colon-bound and doubled-slash forms, which nothing converts
    # A colon-bound PowerShell parameter value is unconverted: nothing in the
    # PowerShell tool converts it.
    ("R23", PS, "Set-Content -Path:/d/x -Value hi", "refuse", "/d/x"),
    # A doubled slash after the letter: Windows PowerShell measured
    # [IO.Path]::GetFullPath("/d//x") -> D:\d\x, the same fault. The asserted
    # token is the `/d/` it starts with, whatever the guard echoes after it.
    ("R24", PS, "Set-Content /d//x hi", "refuse", "/d/"),
    # --- coverage limits, pinned as allow so a change to them is visible -----
    ("L1", PS, "New-Item \\d\\x", "allow", None),
    ("L2", PS, "New-Item /tmp/x", "allow", None),
    ("L3", EITHER, "python script.py", "allow", None),
    ("L4", PS, "$p = '/' + 'd/x'; New-Item $p", "allow", None),
    # The Write tool's file_path is converted by the harness before hooks run
    # (measured), so no hook test can exercise it.
]


def tool_label(tool: object) -> str:
    return "<absent>" if tool is OMIT else repr(tool)


def assert_drive_token_refusal(decision: str, stderr: str, token: str, where: str) -> None:
    assert decision == "deny", f"{where}: expected the drive-token deny, got {decision!r}; stderr={stderr!r}"
    # The fail-closed catch also exits 2; a verdict never carries that wording.
    assert "failing closed" not in stderr, f"{where}: {stderr!r}"
    assert any(prefix + token in stderr for prefix in DRIVE_PREFIXES), (
        f"{where}: stderr does not refuse {token!r} with either drive-token prefix: {stderr!r}"
    )


def assert_no_drive_token_reason(stderr: str, where: str) -> None:
    assert "failing closed" not in stderr, f"{where}: {stderr!r}"
    for prefix in DRIVE_PREFIXES:
        assert prefix not in stderr, f"{where}: unexpected drive-token reason: {stderr!r}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "case_id,tools,command,expected,token",
    DRIVE_TOKEN_CASES,
    ids=[case[0] for case in DRIVE_TOKEN_CASES],
)
def test_drive_token_case_table(
    host: str,
    case_id: str,
    tools: tuple[object, ...],
    command: str,
    expected: str,
    token: str | None,
) -> None:
    for tool in tools:
        decision, stderr = outcome_with_stderr(host, command, "main", tool_name=tool, cwd=DRIVE_CWD)
        where = f"{case_id} host={host} tool_name={tool_label(tool)} command={command!r}"
        if expected == "allow":
            assert decision == "allow", f"{where}: expected allow, got {decision!r}; stderr={stderr!r}"
            assert_no_drive_token_reason(stderr, where)
        else:
            assert token is not None
            assert_drive_token_refusal(decision, stderr, token, where)


# --- P1: the exact refusal text ------------------------------------------------

DIRECTORY_CHANGE_HEDGE = "A directory change in this command may alter this."
TEXTUAL_CHECK = "This is a textual check; it does not know what the command would do."
CWD_UNAVAILABLE = "cwd unavailable; no resolved path is claimed."


def refusal_sentences(
    token: str,
    *,
    cwd_letter: str | None,
    conservative: bool = False,
    hedge: bool = False,
) -> list[str]:
    """The refusal sentences, in order, for one refused token."""
    if conservative:
        lead = (
            f"{DRIVE_REFUSED_CONSERVATIVE}{token}' is a POSIX drive path inside a nested "
            "command body; MSYS may or may not convert it."
        )
    else:
        lead = f"{DRIVE_REFUSED}{token}' is a POSIX drive path where nothing converts it."
    sentences = [lead]
    if cwd_letter is None:
        sentences.append(CWD_UNAVAILABLE)
    else:
        resolved = f"{cwd_letter}:" + token.replace("/", "\\")
        if conservative:
            sentences.append(
                f"If MSYS does not convert it, from cwd {cwd_letter}: a native Windows "
                f"program resolves it to {resolved}."
            )
        else:
            sentences.append(f"From cwd {cwd_letter}: a native Windows program resolves it to {resolved}.")
        if hedge:
            sentences.append(DIRECTORY_CHANGE_HEDGE)
    sentences.append(TEXTUAL_CHECK)
    sentences.append(remedy_sentence(token))
    return sentences


def remedy_sentence(token: str) -> str:
    # The remedy's <L> is the token's OWN letter, upper-cased, not the cwd's.
    letter = token[1].upper()
    return (
        f"Write it drive-qualified ({letter}:/... or {letter}:\\...); for prose, write the "
        "text to a file (for example with the Write tool) and pass it with -F / --body-file."
    )


def assert_sentences_in_order(stderr: str, sentences: list[str], where: str) -> None:
    """Each sentence appears verbatim, in order, separated only by whitespace."""
    start = stderr.find(sentences[0])
    assert start >= 0, f"{where}: missing {sentences[0]!r} in {stderr!r}"
    position = start + len(sentences[0])
    for sentence in sentences[1:]:
        rest = stderr[position:]
        gap = len(rest) - len(rest.lstrip())
        assert rest[gap:].startswith(sentence), (
            f"{where}: expected {sentence!r} next, found {rest[:160]!r}; full stderr={stderr!r}"
        )
        position += gap + len(sentence)


P1_PS_COMMAND = "New-Item -ItemType Directory /d/x"
P1_TOKEN = "/d/x"

# (id, tool_name, command, cwd, token, cwd letter or None, conservative, hedge)
P1_CASES: list[tuple[str, str, str, object, str, str | None, bool, bool]] = [
    # P1a: the plain resolved clause, no hedge.
    ("P1a-cwdD", "PowerShell", P1_PS_COMMAND, "D:\\work", P1_TOKEN, "D", False, False),
    ("P1a-cwdC", "PowerShell", P1_PS_COMMAND, "C:\\work", P1_TOKEN, "C", False, False),
    # U+00E9 in the token is echoed as `?`. The ASCII check below runs on the
    # raw stderr bytes, so a console encoder that substitutes on its own cannot
    # stand in for the missing sanitizer.
    ("P1a-nonascii", "PowerShell", "New-Item -ItemType Directory /d/caf\u00e9", "D:\\work", "/d/caf?", "D", False, False),
    # Word-bounded directory-change match: `abcd` and `isl` contain cd / sl but
    # are not commands, so no hedge sentence.
    ("P1a-cdword", "PowerShell", "Write-Output abcd isl; " + P1_PS_COMMAND, "D:\\work", P1_TOKEN, "D", False, False),
    # P1b: clause absent ...
    ("P1b-nocwd", "PowerShell", P1_PS_COMMAND, OMIT, P1_TOKEN, None, False, False),
    ("P1b-emptycwd", "PowerShell", P1_PS_COMMAND, "", P1_TOKEN, None, False, False),
    ("P1b-unc", "PowerShell", P1_PS_COMMAND, "\\\\server\\share\\work", P1_TOKEN, None, False, False),
    ("P1b-garbage", "PowerShell", P1_PS_COMMAND, "not a path", P1_TOKEN, None, False, False),
    # ... hedged by a directory change ...
    ("P1b-cd", "PowerShell", "cd C:\\ && " + P1_PS_COMMAND, "D:\\work", P1_TOKEN, "D", False, True),
    ("P1b-setlocation", "PowerShell", "Set-Location C:\\; " + P1_PS_COMMAND, "D:\\work", P1_TOKEN, "D", False, True),
    # ... or conditional, inside a body MSYS may still convert.
    ("P1b-conservative-ps", "Bash", "powershell -NoProfile -Command 'New-Item /d/x -ItemType Directory'",
     "D:\\work", P1_TOKEN, "D", True, False),
    # A directory change also hedges a refusal inside a heredoc body or an
    # interpreter code body. `cd /c/x` itself leads its word
    # and is converted, so the refused token is the body's `/d/y`.
    ("P1b-cd-heredoc", "Bash", "cd /c/x && cat <<'EOF' > f.txt\n/d/y\nEOF",
     "D:\\work", "/d/y", "D", False, True),
    ("P1b-cd-interp", "Bash", "cd /c/x && python -c \"open('/d/y','w')\"",
     "D:\\work", "/d/y", "D", True, True),
    ("P1b-conservative-interp", "Bash", "python -c \"import os; os.makedirs('/d/x')\"",
     "D:\\work", P1_TOKEN, "D", True, False),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize(
    "case_id,tool,command,cwd,token,cwd_letter,conservative,hedge",
    P1_CASES,
    ids=[case[0] for case in P1_CASES],
)
def test_drive_token_resolution_message(
    host: str,
    case_id: str,
    tool: str,
    command: str,
    cwd: object,
    token: str,
    cwd_letter: str | None,
    conservative: bool,
    hedge: bool,
) -> None:
    decision, raw = outcome_with_raw_stderr(host, command, "main", tool_name=tool, cwd=cwd)
    stderr = raw.decode("utf-8", errors="replace")
    where = f"{case_id} host={host} cwd={tool_label(cwd)} command={command!r}"
    assert_drive_token_refusal(decision, stderr, token, where)
    assert_sentences_in_order(
        stderr, refusal_sentences(token, cwd_letter=cwd_letter, conservative=conservative, hedge=hedge), where
    )
    if cwd_letter is None:
        assert "resolves it to" not in stderr, f"{where}: a guessed resolved path was claimed: {stderr!r}"
    if not hedge:
        assert DIRECTORY_CHANGE_HEDGE not in stderr, f"{where}: unexpected hedge: {stderr!r}"
    if not conservative:
        assert DRIVE_REFUSED_CONSERVATIVE not in stderr, f"{where}: {stderr!r}"
    assert "create" not in stderr.lower(), f"{where}: the refusal must not claim creation: {stderr!r}"
    offenders = [hex(byte) for byte in raw if byte > 127]
    assert not offenders, f"{where}: non-ASCII bytes in stderr: {offenders[:5]}"


# A later drive token must still be seen after a permitted command.

P2_COMMAND = "New-Item -ItemType Directory /d/x"
P2_CASES: list[tuple[str, str, str, str]] = [
    (f"P2-{profile}-{mode}", profile, mode, P2_COMMAND)
    for profile in ("agent", "main")
    for mode in ("default", "auto", "bypassPermissions", "plan")
]
P2_CASES.append(("P2-mask", "main", "default", "rm -r tmp; " + P2_COMMAND))


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id,profile,mode,command", P2_CASES, ids=[case[0] for case in P2_CASES])
def test_drive_token_profiles_and_modes(host: str, case_id: str, profile: str, mode: str, command: str) -> None:
    decision, stderr = outcome_with_stderr(host, command, profile, mode, tool_name="PowerShell", cwd=DRIVE_CWD)
    where = f"{case_id} host={host} command={command!r}"
    assert_drive_token_refusal(decision, stderr, "/d/x", where)
    assert stderr.startswith(f"Blocked by {profile} guard:"), f"{where}: {stderr!r}"


# --- P3: the measured MSYS-converted positions in the Bash tool ----------------

# (id, command, expected, token)
P3_CASES: list[tuple[str, str, str, str | None]] = [
    ("P3-allow-x", "tool x=/d/y", "allow", None),
    ("P3-allow-ab", "tool a=b=/d/y", "allow", None),
    ("P3-allow-out2", "OUT2=--o=/c/y tool", "allow", None),
    ("P3-allow-redirect", "tool > /d/x", "allow", None),
    # Attached to the operator, the token is not at a measured converted
    # position, so it fails closed.
    ("P3-refuse", "tool >/d/x", "refuse", "/d/x"),
    # A line feed inside a quoted word, immediately before the token: the token
    # does not lead its word, so it is not at a measured converted position.
    ("P3-refuse-newline", 'tool "\n/d/x"', "refuse", "/d/x"),
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id,command,expected,token", P3_CASES, ids=[case[0] for case in P3_CASES])
def test_drive_token_converted_positions(
    host: str, case_id: str, command: str, expected: str, token: str | None
) -> None:
    decision, stderr = outcome_with_stderr(host, command, "main", tool_name="Bash", cwd=DRIVE_CWD)
    where = f"{case_id} host={host} command={command!r}"
    if expected == "allow":
        assert decision == "allow", f"{where}: expected allow, got {decision!r}; stderr={stderr!r}"
        assert_no_drive_token_reason(stderr, where)
    else:
        assert token is not None
        assert_drive_token_refusal(decision, stderr, token, where)


# --- P4: accepted, pinned false positives ---------------------------------------

NODE_REGEX_HINT = "If this is a JavaScript regex literal, use new RegExp(...)."
CMD_SWITCH_HINT = "If these are cmd switches, separate them with spaces."

# (id, tool_name, commands, token, required context hint or None)
P4_CASES: list[tuple[str, str, tuple[str, ...], str, str | None]] = [
    ("P4a", "Bash", ('git commit -m "see /d/x"',), "/d/x", None),
    ("P4b", "PowerShell", (
        'git commit -m "see /d/x"',
        'gh pr edit 1 --body "see /d/x"',
        '$t = @"\nsee /d/x\n"@; Write-Output $t',
    ), "/d/x", None),
    ("P4c", "PowerShell", ("rmdir /s/q tmp",), "/s/q", None),
    ("P4d", "Bash", ('cmd /c "dir /b/s"',), "/b/s", CMD_SWITCH_HINT),
    ("P4e", "Bash", ('cmd /c "xcopy /e/i/y a b"',), "/e/i", CMD_SWITCH_HINT),
    ("P4f", "Bash", ("node -e \"s.replace(/a/g,'')\"",), "/a/g", NODE_REGEX_HINT),
    ("P4g", "Bash", ("powershell -Command New-Item /d/x",), "/d/x", None),
    ("P4h", "Bash", ("git commit -F - <<EOF\nsee /d/x\nEOF",), "/d/x", None),
    # A sed script argument whose delimiter is not `/`: the `#` before `/d/` is
    # a path boundary, so the regex text reads as a drive path.
    ("P4i", "Bash", ("sed 's#/d/development##' f.txt",), "/d/development", None),
]

# Allow companions: the documented remedy for an accepted false positive must
# itself pass. (id, tool_name, commands)
P4_ALLOW_COMPANIONS: list[tuple[str, str, tuple[str, ...]]] = [
    # An escaped slash: `\/d/` is not at a path boundary.
    ("P4i-escaped", "Bash", ("sed 's#\\/d/development##' f.txt",)),
]

P4_PARAMS: list[tuple[str, str, tuple[str, ...], str | None, str | None]] = [
    *P4_CASES,
    *[(case_id, tool, commands, None, None) for case_id, tool, commands in P4_ALLOW_COMPANIONS],
]


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id,tool,commands,token,hint", P4_PARAMS, ids=[case[0] for case in P4_PARAMS])
def test_drive_token_accepted_false_positives(
    host: str, case_id: str, tool: str, commands: tuple[str, ...], token: str | None, hint: str | None
) -> None:
    for command in commands:
        decision, stderr = outcome_with_stderr(host, command, "main", "default", tool_name=tool, cwd=DRIVE_CWD)
        where = f"{case_id} host={host} tool_name={tool} command={command!r}"
        if token is None:
            assert decision == "allow", f"{where}: expected allow, got {decision!r}; stderr={stderr!r}"
            assert_no_drive_token_reason(stderr, where)
            continue
        assert_drive_token_refusal(decision, stderr, token, where)
        # Every accepted false positive is refused WITH its remedy, which names
        # the Write tool for prose (P4h) and uses the token's own letter.
        assert remedy_sentence(token) in stderr, f"{where}: remedy missing: {stderr!r}"
        if hint is not None:
            assert hint in stderr, f"{where}: context hint missing: {stderr!r}"


# --- P5: a refused payload never executes ---------------------------------------

@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id", ["P5-sentinel"])
def test_drive_token_refused_payload_never_executes(host: str, case_id: str, tmp_path: Path) -> None:
    # The pattern of test_denied_payload_never_executes_its_child. The guard is
    # classification-only, so the sentinel cannot appear whatever it decides:
    # the deny assertion is the real check, the sentinel is documentation.
    sentinel = tmp_path / "child-was-executed"
    command = "New-Item -ItemType Directory /d/x; Set-Content -LiteralPath '" + str(sentinel) + "' -Value BAD"
    decision, stderr = outcome_with_stderr(
        host, command, "main", "bypassPermissions", tool_name="PowerShell", cwd=DRIVE_CWD
    )
    assert_drive_token_refusal(decision, stderr, "/d/x", f"{case_id} host={host}")
    assert not sentinel.exists()


# --- P6: nesting depth -----------------------------------------------------------

# Four levels through eval and $(): eval (1) -> $() (2) -> $() (3) -> $() (4).
# Quote nesting is avoided on purpose: Split-Segments strips one quote layer
# per re-scan, so the inner `"-D /d/x"` survives only through eval's single
# quotes and the raw-text $() spans. The innermost word embeds the token in
# a quoted word, which only the Bash word-offset rule refuses.
P6A_COMMAND = "eval 'echo $(echo $(echo $(tool \"-D /d/x\")))'"
# Confirm that the command scan reaches depth four independently of the drive scan.
P6A_REACH_COMMAND = "eval 'echo $(echo $(echo $(git push)))'"
# One more level: depth 5 exceeds $maxDelegationDepth.
P6B_COMMAND = "eval 'echo $(echo $(echo $(echo $(tool \"-D /d/x\"))))'"
NESTING_REASON = "command nesting exceeds 4 levels"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id", ["P6a", "P6b"])
def test_drive_token_nesting_depth_denies(host: str, case_id: str) -> None:
    if case_id == "P6a":
        reach_decision, reach_stderr = outcome_with_stderr(host, P6A_REACH_COMMAND, "agent", tool_name="Bash")
        assert reach_decision == "deny" and PUSH in reach_stderr and NESTING_REASON not in reach_stderr, (
            f"P6a host={host}: the four-level chain is not classified at depth 4: {reach_stderr!r}"
        )
        decision, stderr = outcome_with_stderr(host, P6A_COMMAND, "main", tool_name="Bash", cwd=DRIVE_CWD)
        where = f"P6a host={host} command={P6A_COMMAND!r}"
        assert NESTING_REASON not in stderr, f"{where}: caught by the nesting limit instead: {stderr!r}"
        assert_drive_token_refusal(decision, stderr, "/d/x", where)
    else:
        # A pin of the existing nesting deny. P7's prefix discipline is not
        # applied here: the drive-token rule may add its own depth reason.
        decision, stderr = outcome_with_stderr(host, P6B_COMMAND, "main", tool_name="Bash", cwd=DRIVE_CWD)
        where = f"P6b host={host} command={P6B_COMMAND!r}"
        assert decision == "deny", f"{where}: {decision!r}"
        assert NESTING_REASON in stderr, f"{where}: {stderr!r}"
        assert "failing closed" not in stderr, f"{where}: {stderr!r}"


# --- P7: stderr discipline across every drive-token row --------------------------

def p7_refused_calls() -> list[tuple[str, object, str]]:
    calls: list[tuple[str, object, str]] = []
    for case_id, tools, command, expected, _token in DRIVE_TOKEN_CASES:
        if expected == "refuse":
            calls += [(case_id, tool, command) for tool in tools]
    calls += [(case_id, "Bash", command) for case_id, command, expected, _ in P3_CASES if expected == "refuse"]
    for case_id, tool, commands, _token, _hint in P4_CASES:
        calls += [(case_id, tool, command) for command in commands]
    return calls


def p7_allowed_calls() -> list[tuple[str, object, str]]:
    calls: list[tuple[str, object, str]] = []
    for case_id, tools, command, expected, _token in DRIVE_TOKEN_CASES:
        if expected != "refuse":
            calls += [(case_id, tool, command) for tool in tools]
    calls += [(case_id, "Bash", command) for case_id, command, expected, _ in P3_CASES if expected == "allow"]
    for case_id, tool, commands in P4_ALLOW_COMPANIONS:
        calls += [(case_id, tool, command) for command in commands]
    return calls


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id", ["P7-deny-prefix", "P7-allow-clean"])
def test_drive_token_stderr_discipline(host: str, case_id: str) -> None:
    problems: list[str] = []
    if case_id == "P7-deny-prefix":
        for row, tool, command in p7_refused_calls():
            decision, stderr = outcome_with_stderr(host, command, "main", tool_name=tool, cwd=DRIVE_CWD)
            if decision != "deny" or "failing closed" in stderr or not any(p in stderr for p in DRIVE_PREFIXES):
                problems.append(f"{row} tool_name={tool_label(tool)}: {decision} {stderr!r}")
    else:
        # A/L rows and P3-allow: neither prefix,
        # and never the fail-closed wording.
        for row, tool, command in p7_allowed_calls():
            _decision, stderr = outcome_with_stderr(host, command, "main", tool_name=tool, cwd=DRIVE_CWD)
            if "failing closed" in stderr or any(p in stderr for p in DRIVE_PREFIXES):
                problems.append(f"{row} tool_name={tool_label(tool)}: {stderr!r}")
    assert not problems, f"{case_id} host={host}:\n" + "\n".join(problems)


# --- P8: an exception inside the drive-token scan fails closed -------------------

DRIVE_TOKEN_SCAN_DEFINITION = re.compile(rb"function\s+Invoke-DriveTokenScan\b[^{]*\{", re.IGNORECASE)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("case_id", ["P8"])
def test_drive_token_forced_exception_fails_closed(host: str, case_id: str, tmp_path: Path) -> None:
    source = GUARD.read_bytes()
    matches = list(DRIVE_TOKEN_SCAN_DEFINITION.finditer(source))
    assert len(matches) == 1, (
        f"{case_id} host={host}: expected exactly one Invoke-DriveTokenScan definition in "
        f"{GUARD.name}, found {len(matches)}"
    )
    # A disposable copy with `throw` as the first statement of the scan. The
    # copy keeps the BOM and stays pure ASCII.
    patched = source[: matches[0].end()] + b" throw 'P8 injected failure'; " + source[matches[0].end():]
    copy = tmp_path / GUARD.name
    copy.write_bytes(patched)
    payload = drive_token_payload("git status --short", "default", "Bash", DRIVE_CWD)
    control = invoke(host, payload, "main")
    assert control.returncode == 0, f"{case_id} host={host}: the unpatched guard must allow: {control.stderr}"
    proc = subprocess.run(
        [host, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(copy), "-GuardProfile", "main"],
        input=payload,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2, f"{case_id} host={host}: exit {proc.returncode} is non-blocking: {proc.stderr}"
    assert "failing closed" in proc.stderr, f"{case_id} host={host}: {proc.stderr!r}"
