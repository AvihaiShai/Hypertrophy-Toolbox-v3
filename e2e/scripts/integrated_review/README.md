# Integrated review evidence for #736

Use a clean checkout with the required source revisions in its local Git history. Run from the repository root on the Windows comparison host with PowerShell 7, the repository’s Python environment, locked Node dependencies and installed Playwright Chromium. The qualified ordinary comparison used Playwright 1.61.0 and Chromium 149.0.7827.55. Use the same browser, host configuration and probe bytes for both sides of a comparison. [Integrated acceptance criteria](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/ui_redesign_final_review/PLANNING.md)

## Ordinary matrix and source audit

Copy the seven probes into their expected ignored locations. The copy command verifies each tracked SHA-256, keeps matching files in place and stops on a conflicting file. The working directory uses the first twelve digits of the launcher’s SHA-256. The shared ordinary-browser helper keeps its original location. The tracked probes use pinned LF line endings.

The launchers at `443d833a` and `720539ad` reproduce the original receipts under `matrix-preparation`. The current launcher uses a separate directory and checks for Node explicitly before starting a run. `matrix.cjs` now expects the database in the run’s `private/` folder and names the run in every write and in every browser request, and the launcher serves the archive through `scripts/run_server.py` (#1031). The other five probe hashes and all measurement code match the original paired run. Capture both arms with the current launcher for a new matched receipt.

```powershell
$python = '.\.venv\Scripts\python.exe'
$matrix = & .\e2e\scripts\integrated_review\Copy-QualifiedMatrix.ps1
$incomingHomeSha = 'fe6e35de701e6750a07bb2cb8a6be2f4760ffffb'
$candidate = 'c5b7bf67293ad179cb2d0454258eefd7b086ec32'
$launcher = Join-Path $matrix 'run-matrix.py'

& $python -B $launcher --head $incomingHomeSha --home-squash $incomingHomeSha --role incoming --negatives
& $python -B $launcher --head $candidate --home-squash $incomingHomeSha --role candidate --negatives
```

Run the commands serially. Each prints a fresh run directory and its terminal exit status is available in `$LASTEXITCODE`. The candidate is the integrated squash from #764, whose tree is the approved candidate’s. For delivered main, run the delivered arm at the #736 delivery commit under the same settings.

```powershell
$delivered = '7619a8027b699bb680e5edb744c36da12283e9c7'
& $python -B $launcher --head $delivered --home-squash $incomingHomeSha --role delivered --negatives
```

Run the source audit against each emitted directory. Use the literal path printed by the launcher.

```powershell
$run = Read-Host 'Paste one matrix run directory'
& node (Join-Path $matrix 'source-audit.cjs') $run
```

The commands above name both revisions as literal commits because the audit’s navigation check reads the six navigation GIFs at the audited head. #775 deleted them, so the audit stops at that check for any head from that merge onward. The probe keeps its qualified bytes.

The launcher stops unless the checkout’s `package-lock.json` matches the audited revision’s. The Home squash, the integrated squash and the delivery commit share one lockfile, which later dependency updates on main replaced. Run from a checkout of the delivery commit with its dependencies installed. That checkout has no `scripts/launcher_isolation.py`, so the current launcher stops there with an import error. Use the launcher at `720539ad` for these commits.

Each arm creates its own exact-source archive, loopback server, disposable fixture and outputs under `artifacts/design-736/step5-review/matrix-preparation-<launcher-sha-prefix>/run-*`. A passing arm deletes its database and runtime and keeps its logs and evidence. Keep the archives, database and runtime paths private. The tracked seed, seeder and registry fixture builders reconstruct the inputs. Compare seed and logical fixture receipts, platform and browser, `source.json` probe hashes, loaded local font and control identities. Compare changes in fixture builder files at the called functions. A distinct raw database hash can reflect startup metadata.

Start with `summary.json`. Each complete ordinary arm has 66 configurations at scale 6 and 66 at scale 8, 12 supplemental reveals and seven reversible negative triplets. Inspect `ordinary.json`, `supplemental.json`, `negatives.json` and the ordinary PNGs for the actual title, enabled control, keyboard or pointer path as appropriate, local glyph paint, frame geometry and containment. A nonzero exit or incomplete probe needs the raw `runner.log` and named check disposition. Use [the tracked Log and contrast commands](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/ui_redesign_final_review/PLANNING.md#reproduce-the-ordinary-log-and-shared-contrast-checks) for editor timing, selection and toast journeys.

The source audit reports parsed occurrences from each frozen route control, Home and the selected head. Its ownership field remains pending until a reviewer resolves grouped or nested contexts, custom-property assignments, legacy classes, signed local geometry and actual shared paint. Reconcile route Stylelint deltas, C8, both Log C9 limits, the actual Fatigue SCSS and emitted CSS, navigation glyph mapping and retained asset and package pins. Add the required shared-surface Stylelint receipt from `node scripts/css_audit/stylelint_surfaces.mjs` when those owners changed. Cite rendered route evidence for disputed declarations and re-adjudicate changed declarations and affected owner behavior on delivered main. [Signed source criterion](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/ui_redesign_final_review/PLANNING.md#2-freeze-ordinary-frame-and-source-checks)

## Two serial Frame passes

Run these in a fresh PowerShell session. Use the clean checked-out revision being measured. The stock runner creates a different private fixture and server for each call. Home can serve as the incoming positive comparison by checking out its exact revision. Each route’s optional historical `--control-ref` serves a separate red-control contract.

```powershell
$root = (Get-Location).Path
. .\scripts\preflight-worktree-environment.ps1
$frameHead = (git rev-parse --verify HEAD).Trim()
$python = '.\.venv\Scripts\python.exe'
$frameRoutes = @(
    'workout_log', 'workout_plan', 'overlays', 'weekly_summary', 'session_summary',
    'fatigue', 'progression', 'body_composition', 'backup', 'volume_splitter',
    'user_profile', 'home'
)
$pair = Join-Path $root ('artifacts/integrated-frame-' + [guid]::NewGuid().ToString('N'))
foreach ($pass in 1, 2) {
    foreach ($route in $frameRoutes) {
        $headNow = (git rev-parse --verify HEAD).Trim()
        $workingChanges = git --no-optional-locks status --porcelain=v1 --untracked-files=all
        if ($headNow -ne $frameHead -or $workingChanges) { throw 'Expected the same clean Frame revision.' }

        $caller = Join-Path $pair "pass-$pass/$route"
        $env:TEST_ARTIFACTS_DIR = $caller
        $env:HT_RUNTIME_DIR = Join-Path $caller 'runtime'
        $env:DB_FILE = Join-Path $env:HT_RUNTIME_DIR 'data/database.db'
        $env:PW_DB_PATH = $env:DB_FILE
        $env:PW_TEST_REPORTER = 'json'
        $env:PLAYWRIGHT_JSON_OUTPUT_FILE = Join-Path $caller 'playwright.json'
        $preflight = Test-WorktreeEnvironment -ApprovedRoot $root -RuntimeRoot $env:HT_RUNTIME_DIR -DatabasePath $env:DB_FILE
        if (-not $preflight.ok) { throw "Frame caller preflight failed for $caller. $($preflight.errors -join ' ')" }
        [void] [IO.Directory]::CreateDirectory($caller)
        & $python -B .\e2e\scripts\run_frame_check.py --route $route 2>&1 |
            Tee-Object -FilePath (Join-Path $caller 'runner.log')
        if ($LASTEXITCODE -ne 0) { throw "Frame pass $pass failed for $route. See $caller." }
    }
}
```

The registered routes cover 11 distinct URLs. Count `overlays` separately as one supplemental entry. Compare the emitted metrics and JSON attachments from both passes by route and state. Compare Playwright case names, attempts and outcomes, and account for any measurement differences. Keep the named output directories printed by the runner with the report. Frame qualification and ordinary PNG evidence cover separate measurements. [Frame registry](../run_frame_check.py#L213) · [K62 diagnostic runbook](../../../docs/ui_redesign_final_review/K62_RUN.md)
