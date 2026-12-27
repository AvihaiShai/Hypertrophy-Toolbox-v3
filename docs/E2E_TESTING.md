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

## Isolation runs

Every browser session gets a new folder, `artifacts/e2e/run-*`, with its own seeded
database, runtime, logs and reports. The session cannot use your personal database, and a
later session cannot overwrite its results. The folder's path is printed.

| Started with | Database and runtime | Logs and reports |
|---|---|---|
| `npm run test:e2e` | Deleted after a pass. Kept after a failure | Kept |
| Direct `npx playwright test`, and the `:ui`, `:headed` and `:debug` commands | Always kept | Kept |
| `--list` | Creates nothing | None |

- Do not start Playwright inside `run_isolated.py exec`. That run already has an owner, so the
  server refuses to start.
- Start Playwright in the repository root. The configs here stop in any other folder, because
  Playwright would resolve some output paths from there and others from the config. A start
  without one of these configs is not checked at all.
- `PW_DB_PATH` chooses another place for the database of a direct `npx` run. Its folder must
  not exist yet. The npm runner refuses it.
- `--output`, `TEST_ARTIFACTS_DIR` and the `PLAYWRIGHT_*` output variables still work, but only
  with a new or empty folder. Playwright clears such a folder without asking, so a folder
  with results stops the run before anything changes.
- Give every report its own place. The HTML and blob reporters clear their folders after the
  tests, and Playwright writes `.last-run.json` and `rebaselines.patch` into its output folder.
  A run stops if two of these would share a file or folder. A JSON, JUnit or Perfetto report
  may lie inside Playwright's output folder, but not at a name that Playwright writes there
  itself. The same goes for a blob report whose file is set with `PLAYWRIGHT_BLOB_OUTPUT_FILE`.
- In the run folder, which is the parent folder of `PW_DB_PATH` if you set it, outputs may go
  only into `reports/` or `playwright/`. The rest holds the run's database, runtime and records.
- The tests use port 5070. `PW_PORT` chooses another one. Port 5000 belongs to your own app and is
  refused, and so are 5060 and 5061, which Chromium blocks. If the port is taken, the session
  stops. Never stop the other program for it.
- Every request names its run in the header `X-HT-Run`, and a test accepts only the server of its
  own run. It checks before each test, on every reply to a Playwright request client, and at the end
  of the session. A wrong reply counts even if the spec catches the error, and so does a redirect
  to another server. After one wrong answer every later test stops before it sends anything, and
  the session fails. If the app dies, its port stays taken until the session ends, and the app is
  not started again.
- Each worker starts with network access closed. Global setup must succeed before the worker can
  check the server or reuse gateway itself. Only a successful check opens that address for the
  worker. A worker started before setup, after a failed setup or after teardown sends nothing.
  Keep requests inside tests or hooks. A request made while loading a spec can be blocked even
  when the server is healthy. Listing tests never opens the address.
- **If you drive `playwright test-server`, wait for `runTests` to finish before calling
  `runGlobalTeardown`.** Playwright 1.66.0 can finish teardown while a test is still running.
  Teardown sets `PW_MAIN_PROCESS` to `closed` in the main process. A worker that already verified
  its server keeps access to that address until its worker fixture ends. Teardown also frees that
  address: it stops the session's own server, or in reuse mode the gateway. If another program
  then takes the port, it can receive a request before the worker detects the wrong reply. From
  a session with its own server that request can be a write.
- A test process and its browser are restricted to the verified address. An attempt to reach
  another address on this computer fails the test or session. Listing only blocks the attempt.
  Nothing in the browser reaches the internet either, but only an unencrypted write there is
  recorded. To answer for another site, use `page.route()`. Never set `launchOptions` in a spec,
  because the rule for the browser is in there.
- **Turn off "Show browser" in the VS Code Playwright extension.** Browsers lent by the editor or
  through `PW_TEST_CONNECT_WS_ENDPOINT` are unsupported because they start without the network
  restrictions above. Leave that variable unset. To see the browser, run
  `npm run test:e2e -- e2e/smoke-navigation.spec.ts --headed`.
- The page sends the run header by itself, and so do `request`, `page.request` and contexts that a
  spec creates. Node's own `fetch` in a spec does not. The server refuses such a write, and the test
  fails.
- The run header is not the generation header. A client that the spec creates itself
  (`browser.newContext()`, `playwright.request.newContext()` or Node `fetch`) is not pinned to a
  generation. Before a write it must read `X-HT-Generation` from `GET /` and send it.
- `--last-failed` finds no earlier result in the new folder and runs every test. Add
  `--last-failed-file=<old run>/reports/playwright/test-results/.last-run.json`.
- UI mode and the VS Code extension keep one run until you restart them. Restart them after
  24 hours, or when the server must start again, such as after you reload the UI mode page.
- Nothing deletes old run folders. Remove them yourself when you no longer need them.

### Agent browser checks

For a manual session follow the [agent launch guide](../.claude/skills/run-hypertrophy-toolbox/SKILL.md).
For a scripted check, save this example in a fresh `artifacts/check.cjs`
and run the command below from the checkout root. The launcher holds the
port while the script runs, even if the server dies. Use the verified origin
and send the public run ID. The server refuses an unnamed write.

```js
const { chromium } = require('@playwright/test');
const { chromiumOptions } = require('../scripts/playwright-browser.cjs');
const { requireOwnServer, keepBrowserTo, RUN_HEADER } = require('../scripts/run-identity.cjs');

async function check() {
  const origin = `http://127.0.0.1:${process.env.HT_PORT}`;
  await requireOwnServer(origin);
  const { browserArgs, stop } = await keepBrowserTo(origin);
  try {
    const browser = await chromium.launch(chromiumOptions({ args: browserArgs }));
    try {
      const page = await browser.newPage({
        extraHTTPHeaders: { [RUN_HEADER]: process.env.HT_RUN_ID }
      });
      const response = await page.goto(origin + '/workout_plan');
      if (response?.status() !== 200 ||
          await response.headerValue(RUN_HEADER) !== process.env.HT_RUN_ID) {
        throw new Error('Unexpected response from the agent server');
      }
      console.log(await page.title());
      // Exercise the flow here. Throw on failure.
    } finally {
      await browser.close();
    }
    await requireOwnServer(origin);
  } finally {
    stop();
  }
}
check().catch(error => { console.error(error); process.exitCode = 1; });
```

```powershell
.\.venv\Scripts\python.exe scripts/run_isolated.py agent -- node artifacts/check.cjs
```

Use the exit status of the launcher. A refusal can fail the run even when the
script exits successfully. For regular specs keep using the npm runner, which
also checks worker access and individual request clients.

### Reuse a running server

`PW_REUSE_SERVER=1` tests an app that is already running, without starting or seeding one. It
works only for specs that were proved to read, listed as `READ_ONLY_SPECS` in
`scripts/run-identity.cjs`, and only with an app that belongs to an isolation run. Every other
spec stops the session before it sends anything.

Save this as a new `artifacts/reuse.ps1`. Only the supervised child needs
the token. Never print it or put it on the command line.

```powershell
$env:PW_REUSE_SERVER = '1'
$env:PW_PORT = $env:HT_PORT
$env:PW_ISOLATION_TOKEN = $env:HT_ISOLATION_TOKEN
node node_modules/@playwright/test/cli.js test e2e/dark-mode.spec.ts
exit $LASTEXITCODE
```

Start the isolated app and run the check against it. For multiple sessions
in one launch, repeat the Node command inside the script and exit immediately
on the first failure.

```powershell
.\.venv\Scripts\python.exe scripts/run_isolated.py agent -- pwsh -NoProfile -File artifacts/reuse.ps1
```

The tests reach the app through a gateway that passes only GET and HEAD on. A blocked write
fails the test that sent it. If the app itself is refused something, every test that ran at that
moment fails, and so does the session. The app then needs a new run. The session reads those
refusals from `HT_ISOLATION_RUN`, inherited from the launcher. Reports
go to `artifacts/e2e/reuse-*`. For any other spec, start a normal session instead. It takes a few
seconds longer and has a database of its own.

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

## Contrast check on CI

`Contrast Check (Windows, manual)` (`.github/workflows/contrast-check.yml`) runs
the pinned-Chromium contrast comparison in `e2e/scripts/contrast/` on a hosted
`windows-2022` runner (#921). It exists because Smart App Control blocks that
browser on the owner's PC. It runs only when started by hand. It is never a
required check.

### Starting a run

```powershell
gh workflow run contrast-check.yml --ref main -f candidate=<full 40-character commit ID>
```

The incoming commit is fixed at `fe6e35de701e6750a07bb2cb8a6be2f4760ffffb`. No
input can change it, the case list, the 4.5:1 threshold or any criterion. The
run never passes `--assert-incoming`. Only a run started on `main` can be
acceptance evidence.

The first job refuses the candidate before it installs anything when:

- it is not exactly 40 lowercase hex characters;
- it does not resolve to that commit;
- it equals the incoming commit, or does not descend from it;
- no branch on `origin` and no tag contains it (`not-reachable`). A commit that
  merely exists is not enough;
- on `main`, it is neither on `main`'s first-parent chain nor the second parent
  of a merge on that chain (`not-on-main`);
- on `main`, it is such a second parent, but its file tree differs from the
  merge's tree (`merged-head-tree-differs`).

If the run's ref cannot be read, the check refuses too.

### What a run does

The workflow has two jobs.

1. `Contrast run (Windows, manual)` checks the candidate and installs the
   pinned dependencies and the lockfile's Chromium. Before any candidate code
   runs, it records the expected browser and the environment. Then it runs
   `run-contrast.py` for both commits. It uploads its evidence on every outcome.
2. `Contrast verdict (Windows, manual)` runs on a fresh machine, from a clean
   checkout of the same workflow commit. It downloads the evidence and decides
   the verdict with `scripts/contrast_ci/verify.py` and the fixed case list in
   `scripts/contrast_ci/expected.json`. It installs no dependency.

`scripts/contrast_ci/browser_identity.cjs` launches Playwright's headless
Chromium once, before the comparison. It records the executable's path,
SHA-256, version and revision, and checks them against Playwright's own
`chromium-headless-shell` entry. Each phase's `browser.log` must name the same
executable, and its hash must be unchanged at the end of the run. A version
match alone never passes.

### Reading the result

The verdict is the second job's conclusion and its job summary. The
`contrast-verdict` artifact is only a copy. Do not trust a verdict file found by
name alone.

A run is green only when every check passes and all 20 incoming and 29
candidate cases have status `pass`. Otherwise it is red, and it names every
class that applies.

| Class | Meaning |
|---|---|
| Historical-control failure | A contrast miss on a historical control. Historical controls are all 20 incoming cases, the 3 candidate `legacy` cases and the legacy control embedded in 6 dark candidate cases. |
| Candidate contrast regression | A contrast miss on a candidate reading that must reach 4.5:1: the case's own reading, its unselected text or its restored paint. |
| Infrastructure or execution failure | A refused candidate, a setup or install fault, a browser launch failure, a browser mismatch, a timeout or a crash. Also an `incomplete` case whose error is not a contrast assertion. When the cause is unknown, the record says "cause not established". |
| Missing, malformed or incomplete evidence | A missing or unreadable file, a wrong head or phase, missing, duplicate or unknown cases, `assert_incoming` not false, a hash mismatch, excluded content or a missing environment field. Every missing file is listed by name. |

A contrast miss is a case with status `contrast-failure`, or an `incomplete`
case whose error is one of the probe's contrast assertions. The summary shows
the case key, side, reading, criterion, measured value and status. After a miss
inside a case, that case's later readings are listed as not taken. Such a case
never counts toward a candidate pass. A green candidate side does not make the
run green when a historical control failed.

The verdict also records:

- `provenance`: `main-dispatch`, `branch-dispatch`, `rehearsal-push` or
  `other`. Only `main-dispatch` can be acceptance evidence.
- `q1_outcome`: the first rule that matches.

  | Rule | When | Outcome |
  |---|---|---|
  | 1 | Any historical-control failure | Red. Investigate as described below. A rerun does not clear it. |
  | 2 | Only a candidate contrast regression, and every case finished | Red. A complete, valid run for that candidate. Track the regression separately. |
  | 3 | A candidate contrast regression in a run that is not complete | Red. Track the regression separately. A rerun does not clear it. |
  | 4 | Only infrastructure or evidence classes, and no contrast miss | Not a valid run. |
  | 5 | Green | Acceptance evidence for that candidate when `main-dispatch`, otherwise not acceptance evidence. |

  Rules 1–4 also say "not acceptance evidence" for any run that is not
  `main-dispatch`. The texts name the candidate commit, never an issue.
- `rerun`, for rule 4 only. It says "allowed: the tool step never started" only
  when the evidence shows the comparison step was skipped. Otherwise a rerun
  needs the owner's word. An absent file never counts as "nothing started".

Nothing retries a failed step or case. A red run is never rerun to reach green.
Any rerun is a new manual start, and the earlier attempt keeps its own
artifacts and verdict. Closing an issue on a run's result needs the owner's
explicit approval.

### Where the evidence is

- `contrast-evidence`, from the first job: the workflow's own records under
  `artifacts/contrast-ci/run/`, and the tool's `comparison-*` folder. That folder
  holds `comparison.json`, and for each phase `report.json`, `source.json`,
  `identity.json`, `preflight.json`, the seed, server and browser logs, and every
  `case.json` and PNG. It never holds a `.db` file, an exported `source/` tree, a
  `source.zip` or a `runtime/` tree.
- `contrast-verdict`, from the second job: a copy of `verdict.json`.

Both artifacts are kept for 90 days. The lasting record is a summary comment on
the issue, posted only with the owner's authorization.

### Trust boundary

> The candidate commit's code runs on the first job's machine, with the same rights as the workflow's own steps. It can reach this run's runtime token (directly, and through the actions that run after it), and with it the Actions cache of the branch the run was started from and this run's artifacts. On `main`, the check accepts only a commit on `main`'s first-parent chain, or the second parent of a merge commit on that chain whose file tree is identical to the merge's, so that its code is exactly what ran on `main`. That second parent is normally the final head of a pull request merged into `main` (a local merge pushed straight to `main` also qualifies; an octopus merge's third and later parents do not). On any other branch or tag, it accepts any commit on one of this repository's branches or tags, and such a run can write only that branch's or tag's cache. The workflow does not turn cache access off with `cache-mode: none`, because the pinned workflow linter does not yet accept that key. The verdict is the second job's result and its job summary, decided on a fresh machine with the checker and case list from the reviewed workflow commit; candidate code never runs there. Do not trust a verdict file found by name alone. The verdict cannot prove that the evidence is genuine: a candidate written to forge its evidence could do so. The check protects against broken or mistaken candidates, not against a hostile one. Acceptance evidence comes only from a dispatch of the reviewed workflow on `main`.

### If a historical control does not reproduce

On 2026-12-15, in installed Chrome 159, the incoming control
`profileToast-320-dark-scale8-stock-close-focused` measured 4.492916. It must
stay below 4.5:1. The first hosted run is also the first in Chromium 160, and
no pinned-Chromium margin was ever kept. So a historical-control failure with
no candidate regression is a realistic result.

When a historical control fails:

1. Record the run and keep it red. Do not rerun it. Do not change the 4.5:1
   threshold, a criterion or a control.
2. Compare that case's evidence with the owner's retained installed-Chrome run:
   `case.json`, the ink, backdrop and witness PNGs, the scroll position, the
   text and the sampled colours.
   - The same page state with slightly different pixels is a rendering shift.
   - A different scroll, text or focus is a wrong page state. That is an
     execution problem, not a contrast result.
   - Limit: that run used installed Chrome 159, not pinned Chromium. This step
     alone cannot blame a small difference on the runner or on Chromium 160.
   - Keep that run until #921 closes.
3. Separate the variables only through runs the owner authorizes. A
   diagnostic run in Chromium 149, with the Playwright 1.61.0 lockfile, needs
   its own authorization. It is diagnosis, never acceptance. A hosted runner
   with the same label is not necessarily the same environment, and changing
   Playwright changes more than the browser. Do not claim that Chromium 160 is
   the cause unless the evidence isolates that variable.
4. The owner chooses:
   - **D1.** Keep the comparison unresolved.
   - **D2.** Accept the candidate side as separate evidence, with the control
     failure recorded. This needs a separate owner decision. It covers at most
     23 finished candidate cases, plus partial readings. A record must never
     claim 29 of 29: the six cases with an embedded legacy control can stop at
     that control, and their later readings are then not taken.
   - **D3.** Change the control in a separately reviewed change, outside #921,
     with its own Gate 0. This is preferred if a control must change.

### Other pinned-browser scripts

None of these has a CI job. All but the CSS audit probes were evidence tools for
#736, which is closed.

| Script | Reason |
|---|---|
| `scripts/k62-diagnostic.cjs` (run by `scripts/collect_k62.py`) | It asserts Playwright 1.61.0 and Chromium 149.0.7827.55, so it cannot run on today's lockfile on any machine. Smart App Control is not why it has no run. |
| `e2e/scripts/integrated_review/matrix-preparation/matrix.cjs` (run by `run-matrix.py`) and `e2e/scripts/integrated_review/ordinary-browser.cjs` | They need a checkout of their delivery commit, whose lockfile matches the audited revision. |
| `e2e/scripts/motion/capture.cjs` (run by `launch.py`) | It compares fixed commits with a frozen QA commit, followed by a human review of the recordings. |
| `scripts/css_audit/` browser probes | Each compares two supplied checkouts, or one packet's before and after. Reconsider a CI path when a CSS packet next needs a pinned-browser run. |

The server refuses a write without the current `X-HT-Generation`. `motion/capture.cjs` reads it
once from Home and sends it on its write. It still cannot capture a revision whose pages check
their own generation: `watchRequests()` classifies the page's `GET /` check as unplanned and
blocks it, so the page pauses changes. Extend that classifier, with its own assertions, before
the next capture. `matrix.cjs` and `ordinary-browser.cjs` send no
generation header. `e2e/scripts/integrated_review/Copy-QualifiedMatrix.ps1` pins their SHA-256,
so they need requalification before they run against a revision that enforces the header.

## Current Runner Configuration

Validated from `package.json`, `playwright.config.ts`, and `scripts/run-playwright.ps1` on 2026-12-26:

- Test directory: `e2e/`
- Active browser project: `chromium`
- Base URL: `http://127.0.0.1:5070`, or the port in `PW_PORT`
- Auto-start server: `scripts/run_isolated.py serve`, which seeds the database and serves the app through `scripts/run_server.py`
- Default worker count: `1` unless `PW_WORKERS` is set
- Reuse existing server: only for [listed read-only specs](#reuse-a-running-server), and never on CI
- HTML report output: `reports/playwright/report/` in the [isolation run](#isolation-runs). On CI, `artifacts/playwright/report/`
- Test-results output: `reports/playwright/test-results/` in the isolation run. On CI, `artifacts/playwright/test-results/`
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
