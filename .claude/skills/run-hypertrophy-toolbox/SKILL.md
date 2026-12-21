---
name: run-hypertrophy-toolbox
description: Launch and stop Hypertrophy Toolbox for agent verification with a fresh scratch database, private runtime and exclusive port.
argument-hint: [optional flow to verify]
---

Run from the current checkout root. Record `git status --short` before launch.
Use the private virtual environment. Never use personal data without explicit
owner approval. Setting only `HT_RUNTIME_DIR` can migrate the checkout database
or fall back to it on failure. An explicit `DB_FILE` skips that migration.

1. Run this whole block in one dedicated background PowerShell 7 task. Keep its
   task handle and record the printed shell PID and port. Pick a different free
   port if needed. Leave existing listeners alone.

   ```powershell
   $ErrorActionPreference = 'Stop'
   $root = (Get-Location).Path
   $env:HT_RUNTIME_DIR = Join-Path $root ("artifacts\agent-" + [guid]::NewGuid())
   $env:DB_FILE = Join-Path $env:HT_RUNTIME_DIR 'data\database.db'
   [int]$port = 5071
   if ($port -lt 1 -or $port -gt 65535 -or $port -eq 5000) { throw 'Invalid port' }
   $env:HT_PORT = [string]$port
   $env:FLASK_DEBUG = '0'
   $env:FLASK_USE_RELOADER = '0'

   $check = & .\scripts\preflight-worktree-environment.ps1 -ApprovedRoot $root `
       -RuntimeRoot $env:HT_RUNTIME_DIR -DatabasePath $env:DB_FILE | ConvertFrom-Json
   if (!$check.ok) { throw $check.errors }
   $check.paths | Format-List
   if (Test-Path -LiteralPath $env:HT_RUNTIME_DIR) { throw 'Runtime already exists' }
   if (Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq $port) {
       throw 'Port in use'
   }
   "Shell PID $PID, port $env:HT_PORT"
   $python = Join-Path $root '.venv\Scripts\python.exe'
   & $python e2e\scripts\prepare_e2e_db.py --output $env:DB_FILE
   if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $env:DB_FILE -PathType Leaf)) {
       throw 'Scratch seed failed'
   }
   & $python app.py
   ```

2. Check the reported runtime, database and logs are under the fresh scratch
   directory. Wait for Flask to report `Running on http://127.0.0.1:<port>`.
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
   report unexpected writes. Keep the scratch runtime out of commits.
