---
name: run-hypertrophy-toolbox
description: Launch and stop Hypertrophy Toolbox for agent verification with a fresh scratch database, private runtime and exclusive port.
argument-hint: [optional flow to verify]
---

Run from the current checkout root. Record `git status --short` before launch.
Use the private virtual environment. Never use personal data. The app runs in an
[isolation run](../../rules/database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy)
of its own. Started any other way from an agent shell, it refuses with exit code 86.

1. Run this whole block in one dedicated background PowerShell 7 task. Keep its
   task handle and record the printed shell PID and port. Pick a different free
   port if needed. Leave existing listeners alone.

   ```powershell
   $ErrorActionPreference = 'Stop'
   $root = (Get-Location).Path
   $run = Join-Path $root ("artifacts\agent-" + [guid]::NewGuid())
   [int]$port = 5071
   if ($port -lt 1 -or $port -gt 65535 -or $port -eq 5000) { throw 'Invalid port' }
   $env:HT_PORT = [string]$port
   $env:FLASK_DEBUG = '0'
   $env:FLASK_USE_RELOADER = '0'

   $check = & .\scripts\preflight-worktree-environment.ps1 -ApprovedRoot $root `
       -RuntimeRoot "$run\private" -DatabasePath "$run\private\data\database.db" | ConvertFrom-Json
   if (!$check.ok) { throw $check.errors }
   $check.paths | Format-List
   if (Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq $port) {
       throw 'Port in use'
   }
   "Shell PID $PID, port $env:HT_PORT"
   $python = Join-Path $root '.venv\Scripts\python.exe'
   & $python scripts\run_isolated.py exec --seed functional --folder $run -- $python app.py
   ```

2. Check the reported runtime, database and logs are under the printed run
   folder. Wait for Flask to report `Running on http://127.0.0.1:<port>`.
   In a separate PowerShell call, use the printed port to find the listener.

   ```powershell
   $port = 5071 # use the recorded value
   Get-NetTCPConnection -LocalPort $port -State Listen | Select-Object LocalAddress, OwningProcess
   ```

   Verify the listener belongs to this launch. Use `Get-CimInstance Win32_Process`
   to trace its `ParentProcessId` back to the recorded shell PID through any
   virtual environment launcher. Record the listener PID and creation time.
   Stop and report any mismatch.

3. Drive the requested flow at that URL through isolated headless Playwright
   MCP with `--output-mode stdout`. Capture accessibility snapshots,
   console/network output or screenshots without filenames in the transcript.
   Report unavailable browser tooling as a gap.

4. Even on failure, stop the background task and check the port again. A missing
   task handle does not prove Flask stopped. If a listener remains, verify its
   PID and creation time match the recorded process before using
   `Stop-Process -Id <recorded-pid>`. Never terminate an unknown process.
   Confirm the port is free, compare `git status --short` with the baseline and
   report unexpected writes. A stopped app keeps its run folder. Keep it out of
   commits.
