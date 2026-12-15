# E2E Testing

This document covers how to **run** Playwright here, and what each spec is *for*.
Every test and spec **count** lives in
[`test_inventory/TEST_INVENTORY.md`](test_inventory/TEST_INVENTORY.md), the generated
single producer — do not add one here.

## How To Run

### Prerequisites

```bash
npm install
npx playwright install
pip install -r requirements.txt
```

### Commands

| Command | Description |
|---------|-------------|
| `npm run test:e2e` | Run the full Chromium suite through `scripts/run-playwright.ps1` |
| `npm run test:e2e:headed` | Run Playwright headed |
| `npm run test:e2e:ui` | Open the Playwright UI runner |
| `npm run test:e2e:debug` | Run with Playwright Inspector |
| `npx playwright test e2e/summary-pages.spec.ts --project=chromium` | Run one spec file directly |

## Browser selection

The project name stays `chromium`. For ordinary local Windows tests and review
contact sheets, Playwright launches installed Google Chrome in an isolated
profile. If Playwright cannot find Chrome, install Chrome Stable or explicitly
choose a bundled mode. There is no automatic fallback.

| Local Windows `HT_PW_CHANNEL` | Ordinary launch |
|---|---|
| Unset, empty or `chrome` | Installed Google Chrome |
| `bundled` | Omit the channel. Headless tests use the original Playwright shell. |
| `chromium` | Full Playwright Chromium with [new headless mode](https://playwright.dev/docs/browsers#chromium-new-headless-mode). This changes rendering. |

Other values fail local selection. The setting has no effect on non-Windows
hosts, CI, GitHub Actions, visual-seeded runs (`PW_VISUAL_SEED=1`) or frame checks.
Use `$env:HT_PW_CHANNEL = 'bundled'` for an explicit comparison and
`Remove-Item Env:HT_PW_CHANNEL` to restore the default if previously unset.
Existing explicit executable paths take priority. Never combine one with a channel.

Run `npm run test:e2e -- e2e/visual.spec.ts --update-snapshots=none` for a comparison.
Pass full spec filenames to the wrapper to split mixed requests across the two
database seeds. A raw CLI run, including UI/debug runs, uses a single seed.
The three visual-seed specs also call `test.use(pinnedChromium)` so direct runs
and intentional snapshot updates keep the original browser even without the seed
flag. Give new baseline specs the same fixture and register them with the runner.
The functional `visual-field-separator` checks contrast, including a live sample
of the Volume divider. It has no stored image comparison.

For temporary scripts under `artifacts/`, import the helper by relative path.
An older exported tree or custom config can still select the shell even if its
CLI comes from this checkout's `node_modules`. Check the working directory and
the config the runner actually loads. For ordinary Windows work in such a tree,
use the Chrome channel in the temporary launcher. Keep historical comparisons
on their specified browser.
Inline Node from the repo root can use the following pattern.

```js
const { chromium } = require('@playwright/test');
const { chromiumOptions } = require('./scripts/playwright-browser.cjs');
async function inspect() {
  const browser = await chromium.launch(chromiumOptions({ headless: true }));
  try {
    const page = await browser.newPage();
    await page.setContent('<h1>Ready</h1>');
    console.log(browser.version(), await page.locator('h1').innerText());
  } finally {
    await browser.close();
  }
}
inspect().catch(error => { console.error(error); process.exitCode = 1; });
```

### Windows Smart App Control

On 2026-12-14, Code Integrity event 3077 recorded
[VerifiedAndReputableDesktop](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/inbox-appcontrol-policies)
blocking `vk_swiftshader.dll` loaded by `chrome-headless-shell.exe`. Revision 1259
matches this repo's Playwright 1.66.0. A shared cache path cannot identify
the initiating script or extension. Set `$env:DEBUG = 'pw:browser'` temporarily
and inspect the actual `<launching>` line. Restore the prior value afterwards.
Compare the run window with the Code Integrity Operational log. A failed query
leaves the result unknown.

Pinned runs can still produce notifications. Keep Windows protections enabled.
Use a matching approved runner for deterministic evidence if necessary. Keep
the existing CSS audit comparisons, contrast raster probe, hash-verified
integrated review, motion executable verification and K62 default-launch
diagnostic on their original browser paths. Bare `chromium.launch()`, external
CLI tools and [Playwright MCP](https://playwright.dev/mcp/configuration/options)
have independent selection. Check their own launch logs if a warning recurs.

#### After a confirmed block

A Smart App Control block is confirmed when Code Integrity event 3077 names the
affected file at the time of the failure and its policy is
VerifiedAndReputableDesktop, ID `{0283ac0f-fff1-49ae-ada1-8a933130cad6}`. If the
event names another policy, report that policy. If there is no event, report the
cause as unconfirmed. After a confirmed block, agents must:

1. Stop. Do not relaunch the browser or reimport the module to see if it clears.
   Blocks can be intermittent, so one later success does not show it is fixed.
2. Record the check as **not run** if it never started, or **incomplete** if the
   block interrupted it. Keep the completed results and report the blocked part
   separately, with the command, the event time and the blocked file. Never count
   an incomplete check as passed.
3. Report it. Never weaken Windows security settings to get past a block. Get the
   owner's approval before changing the required browser or a dependency version
   as a workaround.

A run in installed Chrome can be recorded as separate evidence. It does not
replace a pinned-browser check or waive it.

The same steps apply to Python modules such as `hypothesis/_native.pyd`.
`tests/conftest.py` imports Hypothesis, so every local pytest run tries to load it.

**Approved local exception, 2026-12-15.** The main checkout's `.venv` on the
owner's Windows PC deliberately has `hypothesis==6.155.7`, the last release without
that native module. Windows blocked 6.170.1 and 6.170.32. Keep 6.155.7 when syncing
that environment to `requirements.txt`. The repository pin, CI and Dependabot are
unchanged. Review the exception by 2027-01-14.

## Current Runner Configuration

Validated from `package.json`, `playwright.config.ts`, and `scripts/run-playwright.ps1` on 2026-05-23:

- Test directory: `e2e/`
- Active browser project: `chromium`
- Base URL: `http://127.0.0.1:5000`
- Auto-start server: `app.py` via `.venv\Scripts\python.exe` when present, otherwise `python`
- Default worker count: `1` unless `PW_WORKERS` is set
- Reuse existing server: only when `PW_REUSE_SERVER=1` and not on CI
- HTML report output: `artifacts/playwright/report/`
- Test-results output: `artifacts/playwright/test-results/`
- Default retry policy: retries on CI only
- Default timeout: `30s`
- Default full-suite script: runs every functional-seed spec first; if that run passes, it runs the three visual-seed specs with `PW_VISUAL_SEED=1` — `visual.spec.ts`, `visual-baseline-thumbnails.spec.ts` and `workout-plan-desktop-contract.spec.ts`

## What each spec covers

| Spec file | Primary coverage |
|-----------|------------------|
| `accessibility.spec.ts` | Keyboard nav, ARIA, focus behavior, touch targets, and a standards-based axe WCAG scan held to a registered set of known violations (`docs/testing_phase2/A11Y_EXCEPTIONS.md`) |
| `api-integration.spec.ts` | Direct endpoint and response-shape checks |
| `body-composition.spec.ts` | `/body_composition` page, snapshot save/delete flow, BMI fallback, JS↔Python parity |
| `browser-navigation-state.spec.ts` | Stateless routine-cascade behavior |
| `dark-mode.spec.ts` | Theme toggle and persistence |
| `empty-states.spec.ts` | Empty plan/log/export flows |
| `erase-flow.spec.ts` | Erase-data confirmation and the auto-backup banner |
| `error-handling.spec.ts` | Server/network failure handling |
| `exercise-interactions.spec.ts` | Delete, replace, superset, inline interactions |
| `fatigue-context.spec.ts` | Fatigue context payload and per-muscle UI integration |
| `fatigue-stage4-smokes.spec.ts` | Fatigue badge presence, band states, calm-glass styling |
| `fatigue.spec.ts` | Fatigue meter rendering, drivers, and fatigue-related interactions |
| `learned-calibration.spec.ts` | Learned calibration UI states and safety gates |
| `listener-cleanup.spec.ts` | Detached picker/dropdown listener cleanup |
| `nav-dropdown.spec.ts` | Navbar hover-dropdown, Backup Center, icon accent colors and motion |
| `program-backup.spec.ts` | Backup Center and program snapshot flows |
| `progression.spec.ts` | Progression page flows and goal interactions |
| `replace-exercise-errors.spec.ts` | Replace-exercise failure toasts |
| `smoke-navigation.spec.ts` | Core page loads and navigation smoke checks |
| `summary-pages.spec.ts` | Weekly/session summary rendering and controls |
| `superset-edge-cases.spec.ts` | Superset link/unlink/delete/replace edge cases |
| `ui-hardening.spec.ts` | Toast stacking, form-state persistence, modal keyboard/focus contracts |
| `user-profile.spec.ts` | Profile questionnaire, insights card, coverage bodymap (MuscleMap figure), Body Composition snapshot display hooks |
| `validation-boundary.spec.ts` | Invalid form and boundary-value behavior |
| `visual-baseline-thumbnails.spec.ts` | §4.6 thumbnail inspection matrix (plan + log × viewport × theme × mode) |
| `visual-field-separator.spec.ts` | Table field-separator contrast guard (both themes) |
| `visual.spec.ts` | Deterministic visual snapshots across routes, themes, and viewports |
| `volume-progress.spec.ts` | Plan-page volume progress drawer/panel and target progress |
| `volume-splitter.spec.ts` | Volume splitter inputs, modes, and results |
| `workout-log.spec.ts` | Workout log table, editing, filters, import/clear flows |
| `workout-plan.spec.ts` | Workout plan CRUD and routine-building flows |

## Supporting E2E Files

- `e2e/fixtures.ts` - shared selectors and helpers
- `e2e/console-guard.ts` - strict console/page-error guard with a per-block allowlist
- `e2e/strict-fixtures.ts` - re-exports that guard with the allowlist removed from its type, for visual/redesign checks
- `e2e/visual-helpers.ts` - visual-test helpers
- `e2e/scripts/prepare_visual_db.py` - prepares the deterministic visual DB
- `e2e/fixtures/database.visual.seed.db` - committed visual-test seed database
- `e2e/puppeteer_mcp_summary_regression.py` - summary regression helper
- `e2e/run_puppeteer_summary_regression.ps1` - PowerShell runner for the Puppeteer/MCP summary regression path; serves `flask run --no-reload` against the `app:create_initialized_app` factory, which initializes the runtime database

## Coverage Notes

- The suite covers page-level browser flows, targeted regression paths, API smoke checks, Backup Center flows, navbar routing, and visual baselines.
- `api-integration.spec.ts` remains intentionally tolerant in some assertions while a few legacy response shapes are preserved.
- Visual snapshots are split by platform: `e2e/__screenshots__/win32/visual.spec.ts-snapshots/` (local Windows) and `e2e/__screenshots__/linux/visual.spec.ts-snapshots/` (CI; via the `{platform}` segment in `snapshotPathTemplate`). See the "Visual spec contract" in [`e2e/CLAUDE.md`](../e2e/CLAUDE.md).

## Maintenance Rules

1. Update this document from the current `e2e/*.spec.ts` listing when adding or removing spec files.
2. Do not claim a full-suite pass here unless the full suite was rerun in the same environment.
3. Keep `scripts/run-playwright.ps1` and this document in sync when visual-suite orchestration changes.
