---
description: Run pytest. With no arguments runs the full suite in the parallel fast lane; pass a file path, `file::test` or pytest options to narrow scope. The full suite waits until every planned review is complete; a run of only the affected tests may start at any time.
argument-hint: "[path, test-id or pytest options]"
---

**Before a full run** (no arguments, `tests/` alone, or any arguments that still cover the whole suite): this is a long suite. Start it only when both hold: every planned review is complete, including the other agent's, and every finding is resolved ([when the pass may start](../../../docs/ai_workflow/QUALITY_GATE.md#when-the-pass-may-start)). Otherwise do not run it, even if I typed this command: tell me which review or finding is outstanding. Only my explicit instruction to run it before the reviews are complete overrides this. If full pytest already ran on this PR, give the reason for the repeat before you start. A run of only the affected tests may start at any time.

Requested arguments: $ARGUMENTS

Run one command with the Bash tool, from the repository root:

- **No arguments** — the full suite, in the fast lane `tests/CLAUDE.md` documents. Send the whole block as one call:

  ```bash
  .venv/Scripts/python.exe -c "import shutil, subprocess as s, sys; sys.exit(None if s.check_output([shutil.which('bash'), '-c', 'uname -s']).startswith((b'MINGW', b'MSYS')) else 'bash is not Git for Windows')" &&
  .venv/Scripts/python.exe -m pytest tests/ -q -n 8 --dist loadfile
  ```

  Start it in the background: it outlasts a foreground call.
- **Arguments given** — exactly those, serially, with any argument that contains a space quoted:
  `.venv/Scripts/python.exe -m pytest <arguments> -q`
  `tests/` alone is the serial full suite, the diagnostic form. Put the same check before it.

The check before pytest stops a setup failure that costs a full rerun: `bash` resolving to the Windows WSL launcher, which fails the workflow-contract tests. Do not set `HT_RUNTIME_DIR` or `DB_FILE`: every session creates its own [isolation run](../../rules/database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy) in the temp folder and ignores both.

If the Bash check fails, pytest has not started: report it. Without the Bash tool, send this block directly as one PowerShell tool call. Do not wrap it in `pwsh -Command`: the command guard refuses that. In an interactive terminal, open a new `pwsh` first so the settings end with it. The WSL launcher comes first on `PATH` there, so the block puts Git's Bash ahead:

```powershell
$ErrorActionPreference = 'Stop'
$env:PATH = (Join-Path (Split-Path (Split-Path (Get-Command git).Source)) 'bin') + ";$env:PATH"
if ("$(bash -c 'uname -s')" -notmatch '^(MINGW|MSYS)') { throw 'bash is not Git for Windows' }
.venv\Scripts\python.exe -m pytest tests/ -q -n 8 --dist loadfile
exit $LASTEXITCODE
```

Call Python directly, not `npm run test:py`: that wrapper splits an argument at its spaces, so `-k "a or b"` fails.

Wait for the command to exit. Run it bare: a pipe or a trailing `; echo` hides its exit code. Only exit code 0 is a pass; 5 means no test ran. A test that fails in the fast lane and passes serially is a finding, not a pass. A `DatabaseIsolationError` is a real failure; never remove a marker to get past it.

Report the command, the exit code, pass/fail/skip counts and any tracebacks verbatim. After a failure, also report the "Isolation run kept" folder, which holds the databases of the failed tests. On exit code 0 say "local verification passed" and name what ran; CI is the authority for the required checks. If a test fails, do not attempt a fix unless I ask.
