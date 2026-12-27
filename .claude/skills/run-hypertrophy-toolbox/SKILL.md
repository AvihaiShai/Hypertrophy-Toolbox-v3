---
name: run-hypertrophy-toolbox
description: Launch and stop Hypertrophy Toolbox for agent verification with a fresh scratch database, private runtime and exclusive port.
argument-hint: [optional flow to verify]
---

From the checkout root, record `git status --short`. Use the private virtual
environment. On Unix substitute `.venv/bin/python` for the Windows interpreter.

## Start and stop a manual session

Run this in a dedicated task and keep the task handle.

```powershell
.\.venv\Scripts\python.exe scripts/run_isolated.py agent
```

1. Wait for the JSON line on stdout. The run path on stderr alone does **not**
   mean ready. The launcher checks the actual Windows paths with the repository
   preflight (requires PowerShell 7), reserves a loopback port, prepares the
   functional seed and checks the answering run and process. It prints
   `url`, `port`, `run`, `runtime`, `database`, `ownerPid`, `pid` (server) and
   the public `runId`. Never print the isolation token.
2. Use only that URL. Set `X-HT-Run` to the public `runId` on requests to that
   origin. Check HTTP 200 on `/` and matching `X-HT-Run` and `X-HT-Process`
   (server PID) before testing. Stop on a mismatch, refusal or lost process.
   A plain browser can read pages. A write without the header fails the run.
   For browser automation use the [supervised example](../../../docs/E2E_TESTING.md#agent-browser-checks).
3. Even after failure, close the client first. From a second PowerShell task
   substitute the reported absolute `run` path below. Wait for the original
   task to exit and check its exit code and that the port is free.

   ```powershell
   $run = '<absolute run path from the JSON line>'
   New-Item -ItemType File -Path (Join-Path $run 'stop')
   ```

Ctrl+C interrupts the foreground launcher. Do not kill a listener by port or
PID. Report unexpected listeners and changes from `git status --short`.
Manual sessions keep their evidence, including the database. If the server
dies, close the client and signal `stop` even if the port no longer answers.
A session expires after 24 hours.

## Run a verification script

```powershell
.\.venv\Scripts\python.exe scripts/run_isolated.py agent -- node artifacts/check.cjs
```

The launcher starts the supplied script after verification, with `HT_PORT`
and `HT_RUN_ID` in its environment. The script must wait for its clients to
close and exit nonzero on failure. The launcher stops the server and cleans up
private data only after success without refusals. Logs and records stay under
`artifacts/isolation/`. Keep evidence out of commits.

## Refusals

Start from a fresh agent shell outside any existing run. The launcher refuses
inherited `DB_FILE`, `HT_*` and `PW_*` variables because they can point to a
different session. It accepts `HT_DB_ISOLATION=required` and `HT_PW_CHANNEL`.
Set up read-only reuse only inside the [supervised client](../../../docs/E2E_TESTING.md#reuse-a-running-server).
Never remove an isolation marker to get past a refusal. If
preflight fails, report its errors and stop. A Windows sandbox can see the
Microsoft Store `pwsh` alias but be unable to start it (WinError 1920).
The launcher then refuses before creating a run. Do not change execution
policy or sandbox permissions. If startup fails, inspect stderr
and the reported run folder for logs and `refusals-*.jsonl`. Do not retry with
`app.py`, a fixed port or a personal database.

[How the guard works](../../rules/database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy)
· [Agent settings and tests](../../../tests/CLAUDE.md#agent-settings)
