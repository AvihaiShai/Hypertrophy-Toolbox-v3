# e2e/ — Orientation

## Purpose
Playwright Chromium specs covering UI flows end-to-end. `playwright.config.ts` auto-starts Flask via `.venv/Scripts/python.exe app.py` on port 5000; serial execution (`fullyParallel: false`).

## Key files
| File | Coverage |
|---|---|
| `fixtures.ts` | Shared `test` fixture (console-error collector), `ROUTES`, `API_ENDPOINTS`, `SELECTORS`, `waitForPageReady()`, the page-specific `waitForWorkoutPlanReady()` / `waitForVolumeSplitterReady()` / `waitForBodyCompositionReady()`, `expectToast()` |
| `console-guard.ts` | Strict console/page-error guard with a per-block allowlist; `strict-fixtures.ts` re-exports it with the allowlist removed from its type |
| `fixtures/database.visual.seed.db` | Seed DB used by visual specs (committed; whitelisted in `.gitignore`) |
| `static-replay.ts` | Per-worker `/static/` replay base under every fixture module (ADR-014) |
| `smoke-navigation.spec.ts` | Page loads + nav cycle, plus the static-replay and native static-delivery checks (ADR-014) |

Per-spec coverage map: `.claude/rules/testing.md`. Generated test counts: `docs/test_inventory/TEST_INVENTORY.md`.

## Conventions
- **Console-error handling is mid-migration. Three `test` fixtures exist; pick deliberately.**
  | Module | Behaviour | Who uses it |
  |---|---|---|
  | `console-guard.ts` | Fails on **every** console error and page error. Per-block allowlist via `test.use({ consoleAllowlist: { expected: [...] } })`, each entry an exact string or an anchored, wildcard-free regex plus a reason. Preferred for new and migrated specs. | grep the importers |
  | `strict-fixtures.ts` | The same guard with the allowlist option removed from its type, so these specs cannot weaken themselves. The four importers are pinned by `tests/test_console_guard_contracts.py`. | the zero-allowance visual/redesign specs |
  | `fixtures.ts` | **Legacy.** Substring-suppresses both channels — including `Cannot read properties of null`/`undefined`, `classList` and `is not defined` — so real null-dereference crashes pass silently. Collection is also opt-in per describe, so a describe that never opts in has no console oracle at all. Do not adopt it for new specs. | everything not listed above |
- Migrating a spec is not an import swap: `console-guard.ts` has no `consoleErrors` fixture, so every `startCollecting()`/`assertNoErrors()` call is deleted, and helpers keep coming from `./fixtures`.
- **axe findings are registered, never suppressed.** `accessibility.spec.ts` owns `AXE_REGISTER`, which pins the *exact* node count of every WCAG violation the app produces per route per theme. It fails three ways — a new rule, a grown count, or a registered violation that stopped firing — so a fix must be recorded just as deliberately as a defect. Every rule it tolerates has a row in [`docs/testing_phase2/A11Y_EXCEPTIONS.md`](../docs/testing_phase2/A11Y_EXCEPTIONS.md), bound by `tests/test_axe_contracts.py` in the required pytest gate. Editing a count to clear a red is the one move that turns it back into a baseline.
- Reference routes via `ROUTES.X`, selectors via `SELECTORS.X` — keeps locators centralized.
- `npx playwright test --project=chromium --reporter=line` — Chromium only; Firefox/WebKit are not configured.
- `PW_REUSE_SERVER=1` reuses an already-running Flask process.

## Database isolation (web-server command)
- The suite runs against an **isolated throwaway DB**, never the developer's live `data/database.db`. `playwright.config.ts` points `webServer.env.DB_FILE` at `artifacts/e2e/database.e2e.db` and the `webServer.command` seeds it *before* launching the app: `prepare_e2e_db.py --output <db> && python app.py`.
- Seeding lives in the web-server command (not `globalSetup`) on purpose: Playwright starts `webServer` **before** `globalSetup`, so seeding in `globalSetup` races `app.py`'s first DB open (fails in CI on a fresh checkout).
- `e2e/scripts/prepare_e2e_db.py` snapshots the committed seed (`fixtures/database.visual.seed.db`), applies migrations, ensures the learned-calibration tables exist, then **wipes all user-state** (profile, reference lifts, plan, logs, calibration, backups) — full exercise catalog preserved. Every run starts from an identical clean slate; tests must not depend on ambient saved data.
- With `PW_REUSE_SERVER=1` and a server already running, the command (and reseed) is skipped — the reused server owns its own DB.
- **Three fixture scripts write to the throwaway DB directly and refuse anything else.** `e2e/scripts/seed_backup_acceptance_rows.py` (Backup acceptance), `e2e/scripts/set_volume_fixture_timestamps.py` (the three History cutoff tests in `volume-splitter.spec.ts`) and `e2e/scripts/set_fatigue_log_timestamps.py` (the two week-boundary tests in `fatigue.spec.ts`) share one set of checks: a newly started server, a canonical single-link file under `artifacts/`, and `DB_FILE` (if exported) naming the same file as `PW_DB_PATH`. Those tests therefore fail on purpose, with a `Refused: …` message, under `PW_REUSE_SERVER=1`, in a `new-worktree.ps1` launch session, or in any shell that exports a different `DB_FILE`. The Volume script also accepts the local shard launcher's `shard-N/database.e2e.db`, and the Fatigue script accepts the same databases by calling the Volume script's check (so its refusals carry the Volume fixture's name); the Backup script does not.
- `nav-dropdown.spec.ts` uses a real Playwright click for `#darkModeToggle`; keep it that way so desktop navbar actionability stays guarded. `workout-plan.spec.ts` still dispatches `#muscleModeToggle` because that broader workflow has its own historical layout note.

## CI inclusion contract (`e2e-functional-shard` matrix + `e2e-functional` gate / `e2e-backup` jobs)
The GitHub Actions gate runs a curated, deterministic subset on **ubuntu/Chromium** (not every spec). Auditable contract for all specs:

| Spec | CI placement | Reason |
|---|---|---|
| `accessibility`, `api-integration`, `body-composition`, `browser-navigation-state`, `dark-mode`, `empty-states`, `error-handling`, `exercise-interactions`, `fatigue`, `fatigue-stage4-smokes`, `learned-calibration`, `nav-dropdown`, `progression`, `replace-exercise-errors`, `smoke-navigation`, `summary-pages`, `superset-edge-cases`, `ui-hardening`, `user-profile`, `validation-boundary`, `visual-field-separator`, `volume-progress`, `volume-splitter`, `workout-log`, `workout-plan` | `e2e-functional-shard` matrix job (`--shard=i/2`) | Deterministic functional/product coverage |
| `user-profile` reference lift persistence | `e2e-functional-shard` matrix job (**required**) | Covers a real promotion with a lost response, independent autosaves, and reference lifts promoted from logged sets outside manual-entry bounds. |
| `profile-review-state`, `profile-native-geometry` | Globbed full functional suite in the weekly and manual deep gate | Profile review action state and native capture geometry. Both also run in the Profile release suite. |
| `smoke-navigation` | also `e2e-smoke` job | Fast standalone "is the app up" signal |
| `program-backup` | `e2e-backup` job (isolated) | Live backup/restore mutations — own server + fresh seed avoids intra-run sequential-DB pollution without any between-spec reset |
| `fatigue-context` | `e2e-fatigue-context` job (**required**) | WPB.9: promoted after ten consecutive green PRs (#100–#109); its historical `E2E Fatigue Context (Chromium, non-required)` context name is now load-bearing and must not be renamed |
| `erase-flow` | `e2e-erase-flow` job (**non-required**) | Live erase/reset mutation and WPB.8 banner proof run on an isolated server/DB |
| `listener-cleanup` | local/targeted and manual deep gate only | Track A regression instrumentation; intentionally not in the required functional list |
| `exercise-catalog-fetch` | local/targeted and manual deep gate only | Pins the one-fetch-per-load contract for `/get_all_exercises` (duplicate `#routine` `change` listener → duplicate catalog fetch per navigation). Same tier as `listener-cleanup` for the same reason: it is duplicate-registration regression instrumentation, and its second test monkeypatches `addEventListener`. It is *technically* eligible for the required set — plain request count, no pixel/geometry/font dependency, no visual seed, ~5s — but promoting it is a four-file contract change (`ci.yml`, the `RequiredSpecs` array in `scripts/run-playwright-shards.ps1`, the pinned `== 25` in `tests/test_playwright_shard_launcher_contracts.py`, and the ADR-006 reference counts), and that pinned count exists precisely to make promotion a deliberate owner decision. The deep gate needs no edit: its "full suite (minus visual)" step globs `e2e/*.spec.ts`. It uses `networkidle` deliberately — the guarantee that nothing is still in flight is what makes the count final, the inverse of the ADR-005 reason it was removed from the five converted specs. |
| `accessibility`, `fatigue-stage4-smokes`, `volume-progress` | **promoted to `e2e-functional` (A10, 2026-06-11)** | Were measure-first (a11y run-cost; geometry/sub-pixel asserts). Promoted after a 5×-repeat ubuntu stability probe (225/225 green, zero flakes) + the 2026-06-05 deep-gate full-e2e green. Their asserts are coarse thresholds (tap-target ≥32/≥44, viewport-bound ±1px, overflow boolean), not pixel-exact snapshots. Watch the first ~10 PR runs for any geometry flake; revert that one spec line if one appears. **2026-08-13:** `accessibility`'s tap-target assert was tightened from "1 of 5 sampled clears 32px" to "every visible target clears 32px" (Testing Strategy Phase 2, Packet A). On `/` at 375px the binding element is `#eraseDataBtn`, whose height is derived from padding + line-height rather than declared — measured 37.2px, so ~5px of margin that moves with font metrics. If a geometry flake appears here, that is the element to look at. |
| `nav-dropdown` | **promoted to `e2e-functional` (2026-06-11)** | Fixed the 1440px dark-mode-toggle actionability red with compact desktop navbar utility chrome; spec now uses a real Playwright click. |
| `visual` | **`visual-windows` (`ci.yml`) on every PR and every push to `main`/`develop`**, plus the `visual-linux` job in `deep-gate-visual.yml` (`Deep Gate Visual (Linux)`) | Cross-OS rendering. `visual-windows` byte-compares the win32 corpus on `windows-2022`; `visual-linux` byte-compares the linux corpus on `ubuntu-24.04`. Neither is a **required** branch-protection context. See "Visual spec contract" below. |
| `visual-baseline-thumbnails` | `visual-linux` job only (weekly schedule + opt-in dispatch) | Deliberately excluded from `visual-windows`: #322 proved `plan-desktop-light-simple` races on `windows-2022`. Its **15** win32 captures therefore have no CI path at all and can stale silently. See "Visual spec contract" below. |
| `workout-plan-desktop-contract` | `visual-linux` job only (weekly schedule + opt-in dispatch) | Carries the coverage of the five byte-gate-exempt captures as computed style / geometry / DOM structure. It needs the plan-bearing visual seed, so it runs in `visual-linux` (which sets `PW_VISUAL_SEED=1`) rather than on the required functional path, and is excluded from the deep gate's "full suite (minus visual)" step for the same reason. |
| `visual-field-separator` | `e2e-functional-shard` matrix job (**required**) | The `visual-` prefix is about *what it measures*, not *how*. It reads composited computed styles and asserts a numeric contrast ratio (WCAG 2.2 SC 1.4.11, ≥3:1) — no screenshot, no baseline, no font/renderer dependency, so it is cross-OS safe and belongs on the required path. It injects its own rows, so it needs no visual seed and runs against `prepare_e2e_db.py` like the rest of the functional set. The deep gate's "full suite (minus visual)" exclusion is anchored to the two snapshot specs by filename for the same reason. |
| Frame check (`*-frame.check.ts`, `overlay-style.check.ts`) | `frame-check.yml` (`Frame Check (Windows, advisory)`), **weekly schedule (Mondays 03:17 UTC) + manual dispatch** | Advisory by the owner's decision on #775. The workflow has no push or pull_request trigger and is never a required check. `e2e/scripts/run_frame_routes.py` runs every registered route, continues after a failed one and fails the job at the end. The weekly run was added after five hosted runs on one commit were green with byte-identical measurement files. **Nothing watches it:** `deep-gate-watch.yml` covers the two Deep Gate workflows only, so a red weekly run shows in the Actions tab and in GitHub's failure email, and a run that never starts is reported by nothing. A red is a finding to report; do not add a retry or widen a tolerance to clear it. |

- The functional/backup specs assert **current shipped behavior**. A future intentional behavior change (e.g. a fatigue Stage-4 threshold tweak) must update the spec deliberately — it should not be treated as "CI caught a regression."
- **Sharded n=2 (leftovers A11).** The functional set runs as a 2-way matrix (`e2e-functional-shard`, `--shard=${{ matrix.shard }}/2`, `fail-fast: false`). Each matrix leg is its own runner with its own setup/server/freshly-seeded throwaway DB (seeded by the `webServer` command per server start), so cross-shard is clean by construction and within-shard serial order-safety (`fullyParallel: false` / `workers: 1`) is unchanged — `playwright.config.ts` is **not** modified for sharding. The **single branch-protection required check** stays the `e2e-functional` **fan-in gate** job, whose name `E2E Functional (Chromium)` must stay byte-for-byte (renaming it orphans the required check and blocks every PR). The per-shard contexts `E2E Functional Shard 1/2` / `E2E Functional Shard 2/2` are **not** required checks — do not add them to branch protection. The gate is `if: always()` + `needs: e2e-functional-shard` and is green iff `needs.e2e-functional-shard.result == 'success'` (i.e. both shards passed). Pre-A11 the single `E2E Functional (Chromium)` job ran ~13 min; the n=2 split runs the shards in parallel for roughly half the wall-clock at 2× runner cost.
- **Artifact-upload privacy**: trace/screenshot/video/HTML-report uploads are safe *because* the suite runs only against the committed, user-state-wiped seed (`prepare_e2e_db.py`) — no real user data. CI must **never** upload the developer's live `data/database.db` or `data/auto_backup/`.

## Local parallelism — N=1 only

**The supported local lane is serial.** ADR-006 measured it at 25 required specs /
477 tests / 719.0s; current counts are in `docs/test_inventory/`.
`scripts/run-playwright-shards.ps1` defaults to `-Shards 1` and is the way to
reproduce that reference.

**Same-machine `-Shards` above 1 is rejected, not merely unproven** — see
[`docs/DECISIONS.md`](../docs/DECISIONS.md) ADR-006. Werkzeug closes the
connection per request, so every one of the suite's ~34k requests (89.9% static
assets) holds an ephemeral port for the 120s recycle window; N=2 peaks at 16,318
of this host's 16,384 ports and fails from a *measured clean start*. N>1 stays
runnable for reproducing that diagnosis and warns at runtime; a green N>1 run is
not evidence. Do not raise a timeout, add a retry, or tune the OS to make it
pass.

**None of that applies to CI.** The `e2e-functional-shard` matrix gives each leg
its own runner, port pool, server and freshly seeded database, so it shares none
of the machine state involved. Its N=2 design is valid and unchanged.

Local wall-clock therefore improves only by making the work smaller. Where that
time actually goes is profiled in
[`docs/E2E_PERFORMANCE_PROFILE.md`](../docs/E2E_PERFORMANCE_PROFILE.md) —
`networkidle` in `waitForPageReady()` is ~30% of the suite, most of it dead
time, but deleting it breaks a real assertion. Read that before optimizing
anything here, and read ADR-005 before proposing a change without timings.

**Static-asset replay (ADR-014, #565).** The same per-request connections cause
trouble at N=1 too. On Windows they drove client `TIME_WAIT` to 45–81% of the
dynamic range and produced allocation failures in serial runs.
`e2e/static-replay.ts` therefore records each same-origin `200` `GET /static/…`
the network serves, and every test fixture module replays repeats of it from
memory within a worker. Every other request still reaches the server: HTML
pages, APIs, non-GET, conditional and `Range` requests, other statuses and spec
mocks. ADR-014's 43,302-request figure covers the 591-test functional partition;
the ~34k above is ADR-006's 477-test required set.
To work with it:
- Disable it for a run with `PW_STATIC_REPLAY=0`.
- Disable it for a block with `test.use({ staticReplay: false })`. The native
  block in `smoke-navigation.spec.ts` uses this option and owns the coverage of
  real delivery, headers, `304` revalidation and `404`s.
- A new spec takes `test` from a fixture module, or becomes a named exception
  in `tests/test_static_replay_contracts.py`.

## Visual spec contract (`visual.spec.ts`, `visual-baseline-thumbnails.spec.ts`)
- **Where they run.** *(Corrected 2026-08-29. This bullet read "Manual deep gate only … opt-in behind the `run_visual` input (`workflow_dispatch`-only)", which was false on two counts. The "never a **required** status check" half was and remains true.)*
  - `visual.spec.ts` runs in **`visual-windows` (`ci.yml`) on every pull request and every push to `main`/`develop`**, pinned to `windows-2022`, compare-only against `e2e/__screenshots__/win32/`. It is the 13th *expected* context, **not** one of the 12 required ones, so `main` can merge with it red.
  - **`visual-linux` also runs on the weekly `schedule`** (`cron: '17 3 * * 1'`), not only on dispatch. Since CI/CD expansion E1 it is the only job of its own workflow, `.github/workflows/deep-gate-visual.yml`, with no job-level `if:`: dispatching that workflow is the opt-in (`gh workflow run deep-gate-visual.yml --ref <ref>`; the old `run_visual` input is gone), and a `schedule` event pins `MODE=compare` regardless of the `visual_mode` input. The D3 watchdog (`deep-gate-watch.yml`) tracks its failures and missed weekly runs separately from `deep-gate.yml`. It runs `visual.spec.ts`, `visual-baseline-thumbnails.spec.ts` **and** `workout-plan-desktop-contract.spec.ts` together.
  - `visual-baseline-thumbnails.spec.ts` appears in **no** `ci.yml` job. Its **15** linux captures are compared weekly; its **15** win32 captures are compared only by a local run and can stale silently. Fixing the `windows-2022` race is the stated precondition for widening `visual-windows` to it (#322).
  - A schedule/dispatch-only, non-required job cannot block merge — so a green PR is evidence about the **win32 `visual.spec.ts`** corpus only.
- **Platform-split baselines** (`snapshotPathTemplate` carries a `{platform}` directory segment):
  - **Linux** baselines live under `e2e/__screenshots__/linux/` — used by CI (`visual-linux` job in `deep-gate-visual.yml` runs on pinned `ubuntu-24.04`). Generated by the job's `generate` mode (`gh workflow run deep-gate-visual.yml --ref <ref> -f visual_mode=generate`; its separate generate step is the only one with `--update-snapshots`), uploaded as the `visual-baselines-linux` artifact, and committed by the owner after review — CI never pushes.
  - **Windows** baselines live under `e2e/__screenshots__/win32/` — the owner's local visual workflow (`process.platform === 'win32'`).
  - The two sets never collide and are maintained independently. An intentional UI change re-baselines both.
- **`PW_VISUAL_SEED=1`** selects the plan-bearing visual seed (`prepare_visual_db.py`) over the user-state-wiped functional seed (`prepare_e2e_db.py`) in the `playwright.config.ts` webServer command, so the throwaway DB is seeded with the canonical visual data (plan rows + `media_path` thumbnails) **before Flask opens it** — no per-spec runtime DB rewrite. The `visual-linux` job sets it; local visual runs set it too. Default (unset) keeps the functional suite on `prepare_e2e_db.py`.
- **Runner image is pinned** (`ubuntu-24.04`, not `ubuntu-latest`): the generate and compare runs must share one image so the Chromium/freetype/font renderer matches by construction. A deliberate runner bump requires a re-baseline (`generate`); a silent `ubuntu-latest` promotion must not move pixels.
- **The prepared visual DB is already catalog-upgraded.** `prepare_visual_db.py` runs `upgrade_catalog_from_seed()` itself (`apply_migrations(..., upgrade_catalog=True)`). Without it `app.py` applied that upgrade ~1.6 s *after* the port opened — past Playwright's TCP-only readiness check — flipping `youtube_video_id` from all-NULL to 56 curated ids under a running capture, which gave every plan-bearing baseline two legal renderings. `prepare_e2e_db.py` shares the helper but keeps the upgrade **off**: `workout-plan.spec.ts` asserts the uncurated search-icon branch. See `docs/visual_determinism/PLANNING.md`.
- **Capture bands follow the measured document height.** Chromium truncates a taller `fullPage` capture at 16,384 px. `expectFullPageScreenshot()` keeps a single capture for documents within that limit and uses contiguous 10,000 px bands for taller documents. Profile mobile light and dark retain exactly two segment names per theme. Between 16,385 and 20,000 px the first band is 10,000 px and the second covers the remainder. At other supported heights it uses two contiguous positive bands of at most 16,384 px each. The helper checks the location of the terminal Fatigue Context text and compares the last band first. Profile tablet and desktop keep one capture per theme. If the natural height exceeds the available geometry, record the measurement and obtain disposition before changing the approved file set. [Profile capture plan](../docs/profile_redesign/PLANNING.md#4-ordinary-evidence-and-native-capture)
- **`prepareForScreenshot` blocks on decoded images.** `networkidle` fires *before* a below-fold `loading="lazy"` image is requested, so the capture used to race the raster it had just triggered. `waitForImagesSettled()` forces `loading="eager"` on the live DOM (a capture-time override — production markup keeps lazy loading), then waits for `complete && naturalWidth > 0` on every image and awaits `decode()`. It throws with the pending `src` list rather than proceeding; never shorten the wait to make it pass.
- **The terminal visual contract is 81 byte-gated captures plus five explicitly exempt captures protected by pinned semantic contracts, per platform.** `BYTE_GATE_EXEMPT` in `visual-helpers.ts` names the five: `workout-plan-desktop-{light,dark}`, `plan-desktop-{light,dark}-advanced`, `plan-desktop-dark-simple`. Chromium rasters exactly these five nondeterministically on `ubuntu-24.04` — measured over 8 experiment sets / 21 generations at 6 capture configurations, each flips between two states at **byte-identical layout**, and six documented capture controls failed to close it. They still run, still render at 1440×900, and still fail on a console error; only the pixel diff is dropped, and they have no committed PNG on either platform. Their coverage lives in `workout-plan-desktop-contract.spec.ts` (computed style + geometry + DOM structure), which runs beside them in `visual-linux`. Full evidence and the per-capture replacement table: `docs/visual_determinism/PLANNING.md` §§8–9 and ADR-011. **Do not add to this set** to quiet a failure — `tests/test_visual_capture_contracts.py` pins it as a strict equality, and two other captures that were seen to flip (`log-desktop-light` 178px, `workout-plan-mobile-light` 13px) deliberately stay on the gate because they land under the existing 800px tolerance. Any future rendering investigation requires a newly named, testable hypothesis and separate authorization.

## Gotchas
- **Known historical flake**: `program-backup.spec.ts` (`Backup Center Page` describe block) — sequential DB-pollution flake observed in earlier full runs; passes in isolation. This is why CI runs it in the isolated `e2e-backup` job (see CI inclusion contract above), not alongside other DB-mutating specs.
- Visual snapshot regressions need an intentional re-baseline. Don't blanket-`--update-snapshots`.

## See also
- `.claude/rules/testing.md` — spec inventory + baselines
- `/run-e2e` skill (full or single spec) and `/verify-suite` skill (full gate)
- [docs/E2E_TESTING.md](../docs/E2E_TESTING.md)
