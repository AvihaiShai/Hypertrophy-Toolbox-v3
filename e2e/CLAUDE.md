# e2e/ — Orientation

## Purpose
Playwright Chromium specs covering UI flows end-to-end. `playwright.config.ts` auto-starts Flask through `scripts/run_isolated.py serve` on port 5070 (`PW_PORT` changes it; 5000 is refused); serial execution (`fullyParallel: false`).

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
- **Every `test` is built on `run-guard.ts`** (#1031). Before each test it checks that the server belongs to this session's run, and it fails a test whose request or database operation was refused. It also keeps the test process and the browser away from every other server, so never set `launchOptions` in a spec. A spec that takes `test` straight from `@playwright/test` fails `tests/test_static_replay_contracts.py`.
- Send requests through the page or Playwright's own clients. They carry the run's header. Node's `fetch` does not, so the server refuses its writes.

## Database isolation (web-server command)
- Every session runs in its own new [isolation run](../docs/E2E_TESTING.md#isolation-runs), never against the developer's live `data/database.db`. `scripts/playwright-run.cjs` chooses the folder while the config loads. The `webServer.command`, `scripts/run_isolated.py serve`, owns the run, seeds its database and then starts the app.
- `scripts/playwright-run.cjs` also refuses an output or report folder that holds earlier results, because Playwright clears those without asking. A new output setting or reporter belongs in `effectiveOutputs()`.
- Seeding lives in the web-server command (not `globalSetup`) on purpose: Playwright starts `webServer` **before** `globalSetup`, so seeding in `globalSetup` races `app.py`'s first DB open (fails in CI on a fresh checkout).
- `e2e/scripts/prepare_e2e_db.py` snapshots the committed seed (`fixtures/database.visual.seed.db`), applies migrations, ensures the learned-calibration tables exist, then **wipes all user-state** (profile, reference lifts, plan, logs, calibration, backups) — full exercise catalog preserved. Every run starts from an identical clean slate; tests must not depend on ambient saved data.
- `PW_REUSE_SERVER=1` starts no server. Only the specs in `READ_ONLY_SPECS` (`scripts/run-identity.cjs`) may use a running one, through a gateway that passes nothing but GET and HEAD. A spec joins that list only after a recorded run showed that it sends no other method and leaves the database content unchanged. How to use it: [Reuse a running server](../docs/E2E_TESTING.md#reuse-a-running-server).
- **Three fixture scripts write to the throwaway DB directly and refuse anything else.** `e2e/scripts/seed_backup_acceptance_rows.py` (Backup acceptance), `e2e/scripts/set_volume_fixture_timestamps.py` (the three History cutoff tests in `volume-splitter.spec.ts`) and `e2e/scripts/set_fatigue_log_timestamps.py` (the two week-boundary tests in `fatigue.spec.ts`) share one set of checks: a newly started server, a canonical single-link file under `artifacts/` that belongs to the session's isolation run, and `DB_FILE` naming the same file as `PW_DB_PATH`, which the config sets. Their specs are not read-only, so they cannot run under `PW_REUSE_SERVER=1`. The Fatigue script calls the Volume script's check, so its refusals carry the Volume fixture's name.
- `nav-dropdown.spec.ts` uses a real Playwright click for `#darkModeToggle`; keep it that way so desktop navbar actionability stays guarded. `workout-plan.spec.ts` still dispatches `#muscleModeToggle` because that broader workflow has its own historical layout note.

## CI inclusion contract (`e2e-functional-shard` matrix + `e2e-functional` gate / `e2e-backup` jobs)
The GitHub Actions gate runs a curated, deterministic subset on **ubuntu/Chromium**. See the [CI inclusion history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/28bd5dcfc194f59bdfdfd71a9f94f285f73620e7/e2e/CLAUDE.md#L28-L52) for promotion evidence and earlier shard timings.

The weekly and manual [deep gate](../.github/workflows/deep-gate.yml) runs `e2e/*.spec.ts` except `visual.spec.ts`, `visual-baseline-thumbnails.spec.ts` and `workout-plan-desktop-contract.spec.ts`.

A new spec must join exactly one of three lists, or `tests/test_playwright_shard_launcher_contracts.py` fails: the `e2e-functional-shard` spec list in `ci.yml` (with `$RequiredSpecs`), `$ExcludedSpecs` in `scripts/run-playwright-shards.ps1`, or `$VisualSeedSpecs` in `scripts/run-playwright.ps1`.

| Spec | CI placement | Reason |
|---|---|---|
| `accessibility`, `api-integration`, `body-composition`, `browser-navigation-state`, `dark-mode`, `empty-states`, `error-handling`, `exercise-interactions`, `fatigue`, `fatigue-stage4-smokes`, `learned-calibration`, `nav-dropdown`, `progression`, `replace-exercise-errors`, `smoke-navigation`, `summary-pages`, `superset-edge-cases`, `ui-hardening`, `user-profile`, `validation-boundary`, `visual-field-separator`, `volume-progress`, `volume-splitter`, `workout-log`, `workout-plan` | `e2e-functional-shard` matrix job (`--shard=i/4`) | Deterministic functional/product coverage |
| `user-profile` reference lift persistence | `e2e-functional-shard` matrix job (**required**) | Covers a real promotion with a lost response, independent autosaves, and reference lifts promoted from logged sets outside manual-entry bounds. |
| `profile-review-state`, `profile-native-geometry` | Globbed full functional suite in the weekly and manual deep gate | Profile review action state and native capture geometry. Both also run in the Profile release suite. |
| `smoke-navigation` | also `e2e-smoke` job | Fast standalone "is the app up" signal |
| `program-backup` | `e2e-backup` job (isolated) | Live backup/restore mutations — own server + fresh seed avoids intra-run sequential-DB pollution without any between-spec reset |
| `fatigue-context` | `e2e-fatigue-context` job (**required**) | Keep the exact check name `E2E Fatigue Context (Chromium, non-required)`. |
| `erase-flow` | `e2e-erase-flow` job (**required**) | Live erase/reset mutation and banner proof on an isolated server/DB. Keep the exact check name `E2E Erase Flow (Chromium, isolated, non-required)`. |
| `listener-cleanup`, `measurement-units` | Local and weekly/manual deep gate | Outside the required functional list; declared in `$ExcludedSpecs`. |
| `exercise-catalog-fetch` | Local and weekly/manual deep gate | Uses `networkidle` deliberately to check one `/get_all_exercises` fetch per load once all requests finish. A duplicate `#routine` change listener can double the count. The second test instruments `addEventListener`. Promotion requires an owner decision and coordinated updates to `ci.yml`, `RequiredSpecs` and `ExcludedSpecs` in `scripts/run-playwright-shards.ps1`, and ADR-006. |
| `accessibility`, `fatigue-stage4-smokes`, `volume-progress` | Required functional matrix | These use geometry thresholds, including viewport bounds (±1px) and overflow checks. Every visible target in the accessibility tap-target check must clear 32px. For flakes on `/` at 375px, inspect `#eraseDataBtn` first. Padding and line height determine its height. |
| `visual` | **`visual-windows` (`ci.yml`) on every PR and every push to `main`/`develop`**, plus the `visual-linux` job in `deep-gate-visual.yml` (`Deep Gate Visual (Linux)`) | Cross-OS rendering. `visual-windows` byte-compares the win32 corpus on `windows-2022`; `visual-linux` byte-compares the linux corpus on `ubuntu-24.04`. Neither is a **required** branch-protection context. See "Visual spec contract" below. |
| `visual-baseline-thumbnails` | `visual-linux` job only (weekly schedule + opt-in dispatch) | See the Visual spec contract below for the Windows exclusion and its prerequisite. |
| `workout-plan-desktop-contract` | `visual-linux` job only (weekly schedule + opt-in dispatch) | Carries the coverage of the five byte-gate-exempt captures as computed style / geometry / DOM structure. It needs the plan-bearing visual seed, so it runs in `visual-linux` (which sets `PW_VISUAL_SEED=1`) rather than on the required functional path, and is excluded from the deep gate's "full suite (minus visual)" step for the same reason. |
| `visual-field-separator` | `e2e-functional-shard` matrix job (**required**) | The `visual-` prefix is about *what it measures*, not *how*. It reads composited computed styles and asserts a numeric contrast ratio (WCAG 2.2 SC 1.4.11, ≥3:1) — no screenshot, no baseline, no font/renderer dependency, so it is cross-OS safe and belongs on the required path. It injects its own rows, so it needs no visual seed and runs against `prepare_e2e_db.py` like the rest of the functional set. |
| Frame check (`*-frame.check.ts`, `overlay-style.check.ts`) | `frame-check.yml` (`Frame Check (Windows, advisory)`), **weekly schedule (Mondays 03:17 UTC) + manual dispatch** | Advisory by the owner's decision on #775. The workflow has no push or pull_request trigger and is never a required check. `e2e/scripts/run_frame_routes.py` runs every registered route, continues after a failed one and fails the job at the end. **Nothing watches it:** `deep-gate-watch.yml` covers the two Deep Gate workflows only, so a red weekly run shows in the Actions tab and in GitHub's failure email, and a run that never starts is reported by nothing. A red is a finding to report; do not add a retry or widen a tolerance to clear it. |
| Contrast comparison (`e2e/scripts/contrast/run-contrast.py`, pinned Chromium) | `contrast-check.yml` (`Contrast Check (Windows, manual)`), **manual dispatch only** | Smart App Control blocks pinned Chromium on the owner's PC (#921). Never a required check, and nothing retries a red. How to run and read it: [`docs/E2E_TESTING.md`](../docs/E2E_TESTING.md#contrast-check-on-ci). |

- The functional/backup specs assert **current shipped behavior**. A future intentional behavior change (e.g. a fatigue Stage-4 threshold tweak) must update the spec deliberately — it should not be treated as "CI caught a regression."
- **Four CI shards.** [ci.yml](../.github/workflows/ci.yml) runs `e2e-functional-shard` with `--shard=${{ matrix.shard }}/4` and `fail-fast: false`. Each leg has its own runner, server and freshly seeded throwaway DB. Keep each leg serial (`fullyParallel: false`, `workers: 1`).
- **One required check for this matrix.** Keep the `e2e-functional` gate name `E2E Functional (Chromium)` byte-for-byte. Do not add individual shard checks to branch protection. The gate uses `if: always()` with `needs: e2e-functional-shard` and passes only when `needs.e2e-functional-shard.result == 'success'` (all four passed).
- **Artifact-upload privacy**: trace/screenshot/video/HTML-report uploads are safe *because* the suite runs only against the committed, user-state-wiped seed (`prepare_e2e_db.py`) — no real user data. CI must **never** upload the developer's live `data/database.db` or `data/auto_backup/`.

## Local parallelism — N=1 only

**The supported local lane is serial.** `scripts/run-playwright-shards.ps1` defaults to `-Shards 1`. See `docs/test_inventory/` for current counts and ADR-006 for the serial measurements.

**Same-machine `-Shards` above 1 is rejected, not merely unproven** — see
[`docs/DECISIONS.md`](../docs/DECISIONS.md) ADR-006. Werkzeug closes the
connection per request, so every one of the suite's ~34k requests (89.9% static
assets) holds an ephemeral port for the 120s recycle window; N=2 peaks at 16,318
of this host's 16,384 ports and fails from a *measured clean start*. N>1 stays
runnable for reproducing that diagnosis and warns at runtime; a green N>1 run is
not evidence. Do not raise a timeout, add a retry, or tune the OS to make it
pass.

CI shards have separate port pools on different runners. The local limit still applies on a single machine.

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
mocks. ADR-014 measured the full functional partition, while ADR-006 measured the required set.
To work with it:
- Disable it for a run with `PW_STATIC_REPLAY=0`.
- Disable it for a block with `test.use({ staticReplay: false })`. The native
  block in `smoke-navigation.spec.ts` uses this option and owns the coverage of
  real delivery, headers, `304` revalidation and `404`s.
- A new spec takes `test` from a fixture module, or becomes a named exception
  in `tests/test_static_replay_contracts.py`.

## Visual spec contract (`visual.spec.ts`, `visual-baseline-thumbnails.spec.ts`)
- **Where they run.** [Visual workflow history and capture evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/28bd5dcfc194f59bdfdfd71a9f94f285f73620e7/e2e/CLAUDE.md#L99-L114) cover earlier schedules, the catalog investigation and rendering experiments.
  - `visual.spec.ts` runs in **`visual-windows` (`ci.yml`) on every pull request and every push to `main`/`develop`**, pinned to `windows-2022`, compare-only against `e2e/__screenshots__/win32/`. It is one of the 14 release-expected contexts, **not** one of the 13 required ones, so `main` can merge with it red.
  - `visual-linux` runs weekly (`cron: '17 3 * * 1'`, always `MODE=compare`) and on manual dispatch (`gh workflow run deep-gate-visual.yml --ref <ref>`). It runs `visual.spec.ts`, `visual-baseline-thumbnails.spec.ts` and `workout-plan-desktop-contract.spec.ts` together. `deep-gate-watch.yml` tracks failures and missed runs separately from `deep-gate.yml`.
  - `visual-baseline-thumbnails.spec.ts` has no `ci.yml` job. Linux compares thumbnails weekly. Windows compares them only locally, so they can go stale. Fix the `plan-desktop-light-simple` race on `windows-2022` (#322) before widening `visual-windows`.
  - A passing PR visual check covers only the win32 `visual.spec.ts` corpus. The Linux job is non-required and cannot block merge.
- **Platform-split baselines** (`snapshotPathTemplate` carries a `{platform}` directory segment):
  - **Linux** baselines live under `e2e/__screenshots__/linux/` — used by CI (`visual-linux` job in `deep-gate-visual.yml` runs on pinned `ubuntu-24.04`). Generated by the job's `generate` mode (`gh workflow run deep-gate-visual.yml --ref <ref> -f visual_mode=generate`; its separate generate step is the only one with `--update-snapshots`), uploaded as the `visual-baselines-linux` artifact, and committed by the owner after review — CI never pushes.
  - **Windows** baselines live under `e2e/__screenshots__/win32/` — the owner's local visual workflow (`process.platform === 'win32'`).
  - The two sets never collide and are maintained independently. An intentional UI change re-baselines both.
- **`PW_VISUAL_SEED=1`** selects the plan-bearing visual seed (`prepare_visual_db.py`) over the user-state-wiped functional seed (`prepare_e2e_db.py`) in the `playwright.config.ts` webServer command, so the throwaway DB is seeded with the canonical visual data (plan rows + `media_path` thumbnails) **before Flask opens it** — no per-spec runtime DB rewrite. The `visual-linux` job sets it; local visual runs set it too. Default (unset) keeps the functional suite on `prepare_e2e_db.py`.
- **Runner image is pinned** (`ubuntu-24.04`, not `ubuntu-latest`): the generate and compare runs must share one image so the Chromium/freetype/font renderer matches by construction. A deliberate runner bump requires a re-baseline (`generate`); a silent `ubuntu-latest` promotion must not move pixels.
- **Both fixtures apply the catalog upgrade before Flask starts.** `prepare_visual_db.py` and `prepare_e2e_db.py` call `apply_migrations(..., upgrade_catalog=True)`. This fills the visual fixture’s 56 missing curated `youtube_video_id` values and gives both scratch databases a catalog version. Startup cannot infer the upgrade history of an unversioned fixture.
- **Capture bands follow the measured document height.** Chromium truncates a taller `fullPage` capture at 16,384 px. `expectFullPageScreenshot()` keeps a single capture for documents within that limit and uses contiguous 10,000 px bands for taller documents. Profile mobile light and dark retain exactly two segment names per theme. Between 16,385 and 20,000 px the first band is 10,000 px and the second covers the remainder. At other supported heights it uses two contiguous positive bands of at most 16,384 px each. The helper checks the location of the visible `PROFILE_REVIEW_END` marker in `visual-helpers.ts` and compares the last band first. Profile tablet and desktop keep one capture per theme. If the natural height exceeds the available geometry, record the measurement and obtain disposition before changing the approved file set. [Profile capture plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/profile_redesign/PLANNING.md#4-ordinary-evidence-and-native-capture)
- **`prepareForScreenshot` blocks on decoded images.** `networkidle` fires *before* a below-fold `loading="lazy"` image is requested, so the capture used to race the raster it had just triggered. `waitForImagesSettled()` forces `loading="eager"` on the live DOM (a capture-time override — production markup keeps lazy loading), then waits for `complete && naturalWidth > 0` on every image and awaits `decode()`. It throws with the pending `src` list rather than proceeding; never shorten the wait to make it pass.
- **Compare every capture on both platforms except the five in `BYTE_GATE_EXEMPT`.** The set and replacement table in `visual-helpers.ts` cover `workout-plan-desktop-{light,dark}`, `plan-desktop-{light,dark}-advanced` and `plan-desktop-dark-simple` (ADR-011). All five still render at 1440×900 and fail on console errors. Only the pixel diff is exempt. Neither platform has PNGs for them. `workout-plan-desktop-contract.spec.ts` checks computed style, geometry and DOM structure alongside them in `visual-linux`.
- **Do not add exemptions to quiet a failure.** `tests/test_visual_capture_contracts.py` pins the exact set. `log-desktop-light` and `workout-plan-mobile-light` stay on the gate with the existing 800px tolerance. Any future rendering investigation requires a newly named, testable hypothesis and separate authorization.

## Gotchas
- **Known historical flake**: `program-backup.spec.ts` (`Backup Center Page` describe block) — sequential DB-pollution flake observed in earlier full runs; passes in isolation. This is why CI runs it in the isolated `e2e-backup` job (see CI inclusion contract above), not alongside other DB-mutating specs.
- Visual snapshot regressions need an intentional re-baseline. Don't blanket-`--update-snapshots`.

## See also
- `.claude/rules/testing.md` — spec inventory + baselines
- `/run-e2e` skill (full or single spec) and `/verify-suite` skill (full gate)
- [docs/E2E_TESTING.md](../docs/E2E_TESTING.md)
