# K62 desktop diagnostic

Run from the repository root on the Windows comparison host. Use the repository’s installed Python requirements, Node dependencies and Playwright Chromium. The collector checks Playwright 1.61.0 and Chromium 149.0.7827.55 and records the executable hash. Keep the same host and installed toolchain for the paired measurements.

## Capture commands

```powershell
$python = '.\.venv\Scripts\python.exe'
$collector = '.\scripts\collect_k62.py'
& $python -I -B $collector historical
& $python -I -B $collector historical

$candidate = (git rev-parse --verify HEAD).Trim()
& $python -I -B $collector candidate --revision $candidate
```

Use the full integrated release candidate SHA. The candidate must descend from the signed integrated Gate 1 commit. Run the delivered capture once the integrated and Motion merges are verified and the local `origin/main` has been refreshed through the approved Git workflow.

```powershell
$delivered = (git rev-parse --verify refs/remotes/origin/main).Trim()
$motionSquash = Read-Host 'Paste the verified full Motion squash SHA'
& $python -I -B $collector delivered --revision $delivered --motion-squash $motionSquash
```

Each run prints its fresh directory and writes `diagnostic.json` there after validating the result. Reconcile either after run using the explicit artifact paths printed by the launcher. Supply both fresh controls when verifying reproduction.

```powershell
$historical = Join-Path (Read-Host 'First historical run directory') 'diagnostic.json'
$repeat = Join-Path (Read-Host 'Second historical run directory') 'diagnostic.json'
$after = Join-Path (Read-Host 'Candidate or delivered run directory') 'diagnostic.json'
& $python -I -B $collector compare --historical $historical --repeat $repeat --after $after
```

## Source and runtime

All three modes build from an allowlisted Git archive of the exact commit. The launcher checks the ZIP commit, entry list and each blob against Git. It uses the tracked visual seed and seeder in that archive. The worktree preflight checks the private directory before the launcher creates it and checks the run’s database and runtime paths before initialization. Each command uses a new process, scratch database, runtime, temporary directory and ephemeral loopback server. The startup snapshot, if created, stays inside that run’s database directory. The checkout’s application, database and backups are outside the run. A completed run deletes its database and runtime and keeps its receipts and logs. The pinned seeder hashes are those of the historical commits, so a commit with a later seeder is refused.

The server identity probe binds the archive and fixture hashes, the as-of instant and the run’s nonce to its private paths. Every measured browser response confirms the same nonce. The eleven routes run in fixed order in fresh contexts at 1440×900, light, app scale 6, DPR 1, en-US, UTC and normal motion. The browser must return HTTP 200 at the requested URL and present a visible heading. The collector keeps the original font and animation settlement. It qualifies each sample with a same-origin fetch of the bundled Latin Inter face, a loaded Inter face and the computed body family.

The measured routes must also reproduce the seeded content. Home presents its science section. Plan and Log show the six named seed exercises and record their distinct visible IDs. Both Summary routes show populated categories, total contribution and positive planned fatigue projections with the respective period labels and default date and routine filters. Progression and Body Composition each show the exact three fixture IDs. Volume presents the muscle sliders and empty saved history. Backup shows four distinct manual records and a selected detail whose exercise count agrees with the selected record. Profile presents the 17.2% body-fat snapshot and rendered front coverage map. Fatigue shows nine positive planned bars, scored planned SVG regions and empty logged readings for the default week. The collector records these witnesses separately from the sampled route rows. Comparison requires equivalent fixture witnesses across the archived, candidate and delivered captures.

The original November 27 captures used the wall clock and their published canonical payload omitted it. Independent local receipts were written at about 22:23 UTC. The committed method deliberately pins 2026-11-27 22:00 UTC, within the historical Monday–Sunday period. It supplies the date to the archive’s default Fatigue window and the instant to browser `Date` and `Date.now`. The browser’s timers, frame callbacks and CSS animations still advance normally. The scored default Summary projections come from the seeded plan. The stricter record and state checks qualify the same intended population on both sources.

## Measurement and publication

Each row retains the route, tag, ID, class, computed shadow and four serialized radii. Button signatures preserve the original selector set, height rounding, four radii, font family, size, weight and line height and four paddings. Visible descendants with positive dimensions include elements below the viewport. The aggregates count unique non-none shadows, nonzero individual radii and button signatures across all routes.

`diagnostic.json` carries the mode, exact source revision/tree/archive/manifest hashes, runtime fixture nonce, seed, seeder and launcher/collector hashes, browser settings, route order, raw rows and counts. The route digest is SHA-256 of the routes object encoded as Python’s sorted-key compact JSON with ASCII escaping and no trailing newline. Row array order stays intact. The frozen November 27 procedure recorded 41 shadows, 19 radii, 29 signatures and route digest `9bd437c495945666eff0f4b4453740f458dacc5fb4d225f637681754f39e91c9`. The earlier 39/21/21 belongs to a separate collector.

Compare the two fresh historical controls and the candidate under the committed method. Compare delivered main separately. If the new historical digest differs, retain the original published history, include both new control digests and quantify the row/state differences even if the aggregate counts match. A differing historical receipt requires a matching second new historical receipt and reviewed explanation before citing the paired result as comparable. For material differences, identify the affected route and raw row and trace its computed declaration to the owning CSS. The counts are diagnostic and have no improvement threshold.

Publish aggregate fields and selected synthetic raw rows from `diagnostic.json` and `comparison.json`. The ZIP, preflight, identity, logs, database, snapshot and other run files are private scratch evidence.
