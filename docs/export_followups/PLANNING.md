# Plan Review — Export follow-ups: the four leads #712 left unselected

Council plan for the four export leads that
[#712](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/712) left unselected when it closed
on 2026-12-03 with PR #780 (`b4c06abb`). #712 stays closed; this plan does not reopen it. Plan v1
written 2026-12-03 against `main` at `90f383c9`. Every code claim cites the line it was read from on
that commit.

## Planning size and gates

- **Size: Medium for Leads 1, 2 and 3** (`docs/ai_workflow/QUALITY_GATE.md:13`). No schema change, no
  API response-shape change and no calculation change. No file under `routes/` or `utils/` changes:
  Lead 1 binds a control to a route that already exists and is tested
  (`routes/workout_log.py:163-176`; `tests/test_workout_log_routes.py:676-751`).
- **Flag: Lead 4 is Large if it is implemented.** The only workable fix found is a rule in
  `static/css/components.css`. That file is a shared CSS surface, and the change-type table says "a
  shared-surface change is **Large** at plan stage" (`QUALITY_GATE.md:52`). Large work needs Gate 0
  (`QUALITY_GATE.md:14`), and Gate 0 comes before the plan (`.claude/commands/council-plan.md:7-11`).
  This plan was briefed as Medium with Gate 0 not applicable. Rather than proceed quietly, Plan v1
  records Lead 4's evidence and proposed design so the council can review it, but **holds its
  implementation behind its own Section 0 and Gate 0**. Gate 1 on this plan decides only whether Lead
  4 goes on to Gate 0 or stays a recorded limitation (owner decision OD-2).
- **Section 0 / Gate 0:** not applicable to Leads 1–3. Required before Lead 4 is implemented, if the
  owner selects it.
- **Gate 1.** The owner's request, as relayed by the manager. These are not the owner's verbatim
  words, which this document does not have:

  > The owner was asked what to do with them and chose "Plan all four": run the planning council on
  > all four and bring a plan to approve at Gate 1.

  Approval of Plan v2 is the owner's own act. A relay, a summary or a reviewer pass is not approval,
  and nothing here authorizes a merge.

---

## Section 0 — Requirements Brief

Not applicable to Leads 1–3 (Medium; see above). Lead 4 needs its own Section 0 if the owner sends
it to Gate 0 (OD-2). That Section 0 is not written here.

### Section 0 sign-off — GATE 0
Not applicable to Leads 1–3. Pending for Lead 4 if selected.

---

## Plan v1

**Goal**: The Workout Log can be exported from the Workout Log page, slow Excel exports show that work
is in progress, blob downloads stop revoking their URL in the same instant as the click, and (if the
owner selects Lead 4) a long error toast fits on a narrow screen.

### Terms used in this plan

- **Blob download.** The browser receives the workbook as a `Blob`, makes a temporary `blob:` URL for
  it with `URL.createObjectURL`, clicks a hidden `<a download>` pointing at that URL, then releases
  the URL with `URL.revokeObjectURL` ("revoking" it).
- **Shared loading indicator.** The centred spinner `#global-loading-indicator` that
  `static/js/modules/fetch-wrapper.js` shows while any `apiFetch` request with `showLoading: true`
  is running (`fetch-wrapper.js:15-41,190-193,273-279`; styles `static/css/a11y.css:341-367`).
- **Raw fetch.** A direct `fetch()` call that bypasses `apiFetch`. Blob downloads use raw fetch on
  purpose (see the decision records below).
- **Capture.** A committed reference screenshot (PNG) that Playwright compares against a fresh
  screenshot. Captures are kept per platform: the **win32 corpus** under `e2e/__screenshots__/win32/`
  and the **Linux corpus** under `e2e/__screenshots__/linux/`.
- **Re-baseline.** Replacing committed captures with new ones after an intentional visual change.
- **Re-entry guard.** A flag that makes a second click do nothing new while the first export is
  still running.

### Decision records consulted

Each subject was searched in `docs/DECISIONS.md`, the OD table in `docs/REFACTOR_PLAN.md`,
`docs/product/APP_FLOW.md`, `docs/UI_SCENARIOS_GAP_ANALYSIS.md` and
`docs/OPEN_WORK_EXECUTION_PLAN.md`, and in the #712 record
(`docs/export_deferred_proposals/PLANNING.md`).

| Record | What it says | Effect on this plan |
|---|---|---|
| ADR-004 (`docs/DECISIONS.md:66-71`) | The automated test matrix is Chromium-only and closed. It "records the *testing* scope only" and "does not license Chromium-only code". Reopening needs "an actual observed defect or a genuine distribution change". | Lead 2 can add no WebKit or Safari test. ADR-004 does not forbid the code change itself; the #712 council said the same (`export_deferred_proposals/PLANNING.md:522,823`). |
| ADR-011 (`docs/DECISIONS.md:156`) and `e2e/CLAUDE.md`, Visual spec contract | 81 byte-gated captures plus five exempt captures per platform. Linux captures come only from the `deep-gate-visual.yml` generate mode and are committed after the owner reviews them. win32 captures come from the owner's local visual workflow. | Lead 1 replaces six byte-gated captures per platform. None of them is exempt, and the count stays 81. |
| WP3.5 (`docs/REFACTOR_PLAN.md:1034-1045`) | "Keep raw fetch … for blob/download exports, because the wrapper has no binary contract." | Lead 3 must not move the export onto `apiFetch`. It wraps the existing raw fetch instead. |
| OD10 (`docs/REFACTOR_PLAN.md:420`) | Keep the streaming-threshold helpers. | Not touched. |
| `APP_FLOW.md:414-419`, `:424`, `:858` | `GET /export_workout_log` has no control; the empty-plan gap and the direct-URL workaround are recorded; it is one of six unbound routes. | Lead 1 updates all three. |
| `APP_FLOW.md:373`, `:454`, `:507`, `:646` | Export All Tables (Plan), Export workout data (both Summary pages, same handler) and Volume Export to Excel. | Leads 2 and 3 update these rows. |
| `docs/testing_phase2/A11Y_EXCEPTIONS.md:115` (X13) | The Workout Log export button "would carry the 12-capture re-baseline". Its premise, an empty `.btn-group` on the page, no longer exists: the header is now `.ui-page-actions` (`templates/workout_log.html:19-26`). Rule 3 keeps resolved rows and appends (`A11Y_EXCEPTIONS.md:137-139`). | Lead 1 appends a resolution note to X13. |
| `UI_SCENARIOS_GAP_ANALYSIS.md:251-252`, `:324-325` | Large export measured; Safari blob handling not selected. | Leads 2 and 3 annotate these. |
| `OPEN_WORK_EXECUTION_PLAN.md:101` | "Only the unselected leads remain … each needs a new owner decision." | Updated when each PR lands. |
| #754 precheck (`static/js/modules/exports.js:37-40`; `export_deferred_proposals/PLANNING.md:98-101,369`) | Export All Tables refuses when the saved plan is empty. Relaxing it was out of #712's scope. | **Out of scope here too.** Lead 1 closes the real gap (exporting the log with an empty plan) without touching the precheck. |
| Toast rulings (`static/js/modules/toast.js:27-55,105-124,340-353`) | The action slot stays inside `#toast-body`; callers must not query toast internals (council finding A4). | Lead 4 keeps the slot where it is. No caller touches toast DOM. |
| Motion D20 A (`https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/motion_redesign/PLANNING.md:10`) | Loading indicators survive in reduced motion. | Lead 3 reuses the spinner unchanged. |

### Scope

- **In**
  - Lead 1: an "Export Log to Excel" button on `/workout_log`, its handler, tests, docs and the
    12-capture re-baseline.
  - Lead 2: one shared blob-download helper that revokes the URL 40 seconds after the click, used by
    all three blob downloads.
  - Lead 3: the shared loading indicator around the raw workbook request, and a re-entry guard.
  - Lead 4: design and evidence only, pending OD-2 and its own Gate 0.
  - Documentation truth fixes for each shipped lead.
- **Out**
  - Relaxing the #754 empty-plan precheck.
  - Reopening #712, or any further #712 entry (AUD-0911 removal, parked cosmetics).
  - Any route, `utils/` or response-shape change.
  - Adding WebKit or Firefox to the test matrix (ADR-004).
  - The Volume export busy state: that export is small and was not measured as slow.
  - The broken `exportSummary()` URL (`APP_FLOW.md:856`). Lead 2 moves its download lines onto the
    helper and does nothing else to it.
  - Server-side message shortening (`utils/rep_range_integrity.py:67`).
  - The integrated-review control list (`e2e/scripts/integrated_review/matrix-preparation/routes.cjs:164-181`).
    It is a one-off review tool that no CI job or test runs.

### Per-lead summary

| Lead | Recommendation | Main evidence | PR |
|---|---|---|---|
| 1. Workout Log export control | **Do** | The route works and is tested, but no control calls it (`APP_FLOW.md:414,858`). With an empty saved plan, no control can export the log (`APP_FLOW.md:416-418`). | B |
| 2. Safari blob handling | **Do, in reduced form**: a shared helper that defers the revoke. It is labelled unverified on Safari | No observed defect and no Safari host. Safari can still reach the app: README documents a macOS manual setup (`README.md:51-57`). The change is small and Chromium-neutral. | A (second, droppable commit) |
| 3. Busy indicator for Export All Tables | **Do** | Measured 12.7 s at 100,000 log rows and about 2.6 s at an estimated ten years of logging, with nothing on screen during that time (`export_deferred_proposals/PLANNING.md:444-453,931`; `exports.js:26-30,48-53`) | A (first commit) |
| 4. Error toast clipping at 360 px | **Do only as a separate Large item after Gate 0**; otherwise keep the recorded limitation | A fix needs shared CSS (Large). The trigger needs legacy invalid rows; the first row's name is lost for up to 30 s. | C |

---

### Lead 1 — Workout Log export control

**Evidence.**
- `GET /export_workout_log` returns an XLSX named `workout_log_<YYYYMMDD_HHMMSS>.xlsx` when rows
  exist. It returns HTTP 404 `NOT_FOUND` "No workout logs found to export" when the log is empty, and
  HTTP 500 `INTERNAL_ERROR` "Failed to export workout log" on failure (`routes/workout_log.py:163-176`;
  `utils/export_utils.py:483-497`). Every error reply is the JSON envelope (`utils/errors.py:91-141`).
- pytest covers all three outcomes (`tests/test_workout_log_routes.py:132-144,676-751`).
- Nothing in `templates/` or `static/js/` calls the route (`APP_FLOW.md:858`).
- The log is also a sheet in Export All Tables. That export refuses when the saved plan is empty
  (`exports.js:37-40`), so a user who cleared the plan but kept the log has no export control. Today
  the workaround is to type the URL (`APP_FLOW.md:416-419`).
- Cost: `/export_workout_log` measured 6.7 s at 100,000 log rows and is linear
  (`export_deferred_proposals/PLANNING.md:444-449`). That is why Lead 1 reuses Lead 3's indicator.

**Recommendation: do.** It closes a real gap at a known cost: 12 captures change, and the owner
reviews them by eye.

**Design.**
- `templates/workout_log.html:21-26`. Add, between Import (`:22-23`) and Clear Log (`:24-25`) so the
  destructive action stays last:
  `<button id="export-log-btn" data-testid="export-log-btn" class="ui-btn" type="button" onclick="exportWorkoutLog()">Export Log to Excel</button>`.
  - It uses the neutral `ui-btn` variant, as the other export buttons do (`workout_plan.html:16`;
    `partials/_summary_panels.html:20`). The frame check allows no other primary or filled-primary
    button on this page (`e2e/workout-log-frame.check.ts:917-921`).
  - There is no `aria-label`, so the accessible name equals the visible text (WCAG 2.5.3; see X17,
    `A11Y_EXCEPTIONS.md:119`).
  - The button is **always rendered**, as Clear Log is. Deleting the last row switches the page to
    its empty state in the browser without a reload (`static/js/modules/workout-log.js:726-731`), so a
    server-rendered `hidden` would go stale. An empty log is handled by the reply instead (class (b)
    below).
  - No CSS change. `.ui-page-actions` already wraps (`static/css/layout.css:1690-1700`), and
    `pages-workout-log.css` has no header rule.
- `static/js/modules/exports.js`. New exported `exportWorkoutLog()`. It follows `exportToExcel()`
  without its precheck:
  - a raw `fetch('/export_workout_log', {method: 'GET', headers: {Accept: <xlsx MIME>}})` inside
    Lead 3's `withLoadingIndicator`;
  - its own re-entry guard, with the info toast "A workout log export is already in progress.";
  - the filename from `Content-Disposition`, falling back to `workout_log.xlsx`;
  - the download through Lead 2's `saveBlob`.
  The failure-envelope parsing at `exports.js:55-69` moves into a private helper that both functions
  call. The Excel calls stay exactly as pinned (`exports.test.js:118-182`).
- `static/js/app.js:7,37-39`. Import it and assign `window.exportWorkoutLog`, matching the existing
  inline-handler pattern.
- `e2e/fixtures.ts:182-190`. Add `EXPORT_LOG_BTN: '#export-log-btn'`.

**Copy and behaviour on failure.**

| Class | Trigger | Result |
|---|---|---|
| (a) Success | 200 with a workbook | Download `workout_log_<timestamp>.xlsx`; success toast "Successfully exported the workout log to Excel". This avoids confusion with the existing "Successfully exported to workout log" (`exports.js:111`). |
| (b) Empty log | 404 with code `NOT_FOUND` | **Warning** toast with the server message "No workout logs found to export"; no download. This matches the empty-plan warning (`exports.js:38`) and the wrapper's handled-code set (`fetch-wrapper.js:8`). |
| (c) Server failure | 500 with a JSON message | Error toast with the server message plus "(Request ID: …)", 30 s, the same as Excel (`exports.js:64-67`); no download |
| (d) Non-JSON body, or JSON with no message | `response.json()` rejects or there is no message | Error toast "Failed to export workout log"; no download |
| (e) Network rejection | `fetch` rejects | Same as (d) |
| (f) Second click while running | guard set | Info toast "A workout log export is already in progress."; no request |

**Visual impact and re-baseline.**
- `visual.spec.ts` takes full-page captures of `/workout_log` at three viewports and two themes
  (`e2e/visual.spec.ts:13-33,65-69`). The visual seed has log rows (the same seed gives at least four
  rows in `e2e/visual-baseline-thumbnails.spec.ts:131-134`), so the button appears in all six.
- **The twelve captures that move:**
  - `e2e/__screenshots__/win32/visual.spec.ts-snapshots/workout-log-{mobile,tablet,desktop}-{light,dark}.png`
  - `e2e/__screenshots__/linux/visual.spec.ts-snapshots/workout-log-{mobile,tablet,desktop}-{light,dark}.png`
- **Expected not to move:** the twelve `log-*` thumbnail captures
  (`visual-baseline-thumbnails.spec.ts:118-169`). They are element screenshots of
  `workout-log-table` only (`:162-163`). Under rule 4 (`A11Y_EXCEPTIONS.md:140-145`) that
  expectation must be proven by running them, not assumed.
- Procedure (no capture is committed before the owner's sign-off):
  1. **win32.** On the development host, with `PW_VISUAL_SEED=1`, run
     `npx playwright test e2e/visual.spec.ts --project=chromium -g "visual baseline: workout-log"`
     without `--update-snapshots`. Copy each actual, expected and diff image to
     `artifacts/export_followups/visual/win32/`.
  2. **Linux.** Push the branch and dispatch
     `gh workflow run deep-gate-visual.yml --ref <branch> -f visual_mode=generate`. Download
     `visual-baselines-linux`. Copy the six new `workout-log-*` PNGs, with the committed ones beside
     them, to `artifacts/export_followups/visual/linux/`. Confirm that every other PNG in the artifact
     is byte-identical to its committed file. If any other capture differs, stop and report it.
  3. **Owner by-eye review** of the twelve before/after pairs. The owner gives sign-off in the PR
     conversation, naming the twelve files.
  4. After sign-off: write the six win32 PNGs with the same `-g` filter plus `--update-snapshots`,
     and commit them with the six Linux PNGs from step 2.
  5. Evidence after the commit: the `visual-windows` job green on the PR, and a
     `deep-gate-visual.yml` compare dispatch green on the branch. Also run the win32 `log-*`
     thumbnail compare locally, because no CI job compares those
     (`e2e/CLAUDE.md`, Visual spec contract). A red after commit is investigated; no tolerance is
     widened.

### Lead 2 — Safari blob handling

**Evidence.**
- Three blob downloads revoke the URL in the same task as the click:
  - `exportToExcel()`: click at `exports.js:88`, revoke at `:91`;
  - the dormant `exportSummary()`: revoke at `exports.js:144`;
  - Volume `exportToExcel()`: click at `static/js/modules/volume-splitter.js:940`, revoke at `:941`.
- Safari has been reported to cancel a download whose URL is revoked this early. The usual mitigation
  is to delay the revoke. **Nothing in this repository has reproduced that, and this plan cannot.**
- Safari reaches the app only on a Mac. The server binds to localhost by default (`app.py:313`
  passes no host), so a phone cannot reach it. The README documents a Linux/Mac manual setup
  (`README.md:51-57`), and the repository is public, so a Safari user is possible.
- The owner runs Windows (`DECISIONS.md:69`).

**Recommendation: do, in reduced form, as a separate commit that can be dropped.** The change is a
few lines, Chromium behaviour is unchanged, and a 40-second hold costs only the workbook's memory
(about 2.5 MB at 20,000 rows; `export_deferred_proposals/PLANNING.md:745`). It must not be described
as a Safari fix. OD-3 asks the owner to accept a change that cannot be verified.

**What a change can and cannot be verified against.**

| Claim | Verifiable? | How |
|---|---|---|
| The URL is no longer revoked synchronously; it is revoked exactly once, 40 s later, with the same URL | Yes | Vitest with fake timers (`exports.test.js`) |
| The anchor is still removed at once, and the filename is unchanged | Yes | Vitest (existing filename pins `exports.test.js:63,194`) |
| Chromium still downloads a valid workbook from all three controls | Yes | Existing E2E: `e2e/workout-plan.spec.ts:1821-1838`, `e2e/volume-splitter.spec.ts:97-108,152-154`, `e2e/empty-states.spec.ts:308-317` |
| Safari on macOS now completes a download it previously cancelled | **No** | There is no Safari host, and no observed defect to reproduce. ADR-004 keeps WebKit out of the suite. |
| Playwright's WebKit build on Windows as a stand-in | **No, and not proposed** | It is not Safari, and Playwright intercepts downloads itself, so it would not exercise Safari's download manager, which is the part in question. |
| 40 s is long enough on Safari | **No** | The figure is a conventional choice, not a measurement |

**Design.**
- `static/js/modules/exports.js`. New exported `saveBlob(blob, filename)`. It creates the URL, adds a
  hidden anchor, clicks it and removes the anchor at once. It schedules
  `URL.revokeObjectURL(url)` after `BLOB_URL_REVOKE_DELAY_MS = 40_000`. A comment states that the
  delay is a defensive measure for a reported Safari behaviour that is not verified here.
- Callers: `exportToExcel()` (`exports.js:78-92`), `exportSummary()` (`:134-145`, download lines
  only), Volume `exportToExcel()` (`volume-splitter.js:934-943`, importing `saveBlob` from
  `./exports.js`), and Lead 1's `exportWorkoutLog()`.
- Volume keeps its error copy and its console text exactly, because an E2E allowlist pins that text
  (`volume-splitter.spec.ts:116-118,145`).
- Behaviour on failure: none new. If the page unloads before the timer fires, the browser releases
  the URL with the document.

### Lead 3 — Busy indicator for Export All Tables

**Evidence.**
- `exportToExcel()` reads the saved plan with `showLoading: false` (`exports.js:26-30`), then makes
  a raw fetch (`:48-53`). Nothing on screen changes until the success or error toast.
- On the Plan page the control is inside the More menu, which closes on click
  (`templates/workout_plan.html:17-22`; `e2e/error-handling.spec.ts:212-214`), so the control itself
  cannot show a busy state there. The Summary pages use the same handler from a header button
  (`partials/_summary_panels.html:20-22`; `APP_FLOW.md:454,507`).
- Measured: linear, about 0.13 ms per log row; 12.7 s at 100,000 rows; about 2.6 s at an estimated
  20,000 rows (`export_deferred_proposals/PLANNING.md:444-453,931`).

**Recommendation: do.** Reuse the app's existing busy treatment rather than invent a new one.

**Design.**
- `static/js/modules/fetch-wrapper.js`. New exported `withLoadingIndicator(task)`. It increments
  `activeRequests`, calls `updateLoadingIndicator()`, awaits `task()`, and decrements and updates in
  `finally`, mirroring `:190-193,273-279`. Nothing else in the module changes. The indicator markup
  pinned by `tests/css_motion_contract.cjs:556` is untouched.
- `static/js/modules/exports.js`, `exportToExcel()`:
  - a module-level re-entry guard, set before the precheck and cleared in `finally`. A second call
    while it is set shows the info toast "An Excel export is already in progress." and sends nothing;
  - after the precheck and the empty-plan warning (`:37-40`, unchanged), the raw fetch and the body
    read (`response.blob()`, or `response.json()` on failure) run inside `withLoadingIndicator`.
  - The transport stays raw fetch (WP3.5). The precheck keeps `showLoading: false`, so the pin at
    `exports.test.js:58-62` holds, and the empty-plan path never shows the spinner.
- No new visible copy beyond the guard toast. The spinner already carries the visually hidden text
  "Loading..." with `role="status"` (`fetch-wrapper.js:28-32`).
- Behaviour on failure: the indicator hides and the guard clears on every path: success, non-2xx,
  JSON parse failure and network rejection. The toasts are unchanged
  (`exports.js:55-69,94-98`).
- Considered and rejected:
  - A button-local "Exporting…" label, like Import's (`workout-log.js:169-173`). The Plan control is
    hidden inside a closed menu, so one treatment for all export controls is clearer.
  - Moving the export onto `apiFetch`. WP3.5 rules that out.

### Lead 4 — Error toast clipping at 360 px (held for Gate 0)

**Evidence.**
- Since PR #780 a failed Excel export shows the server message, which can name five rows plus
  "(+N more)" (`utils/rep_range_integrity.py:67,216-241`), for 30 s (`exports.js:64-67`).
- The toast is anchored to the bottom of the screen (`templates/base.html:150-151`). At 480 px and
  below it is the viewport width minus 30 px (`static/css/components.css:4762-4766`). The toast has
  `overflow: hidden` (`components.css:2481`), and the body has no height limit
  (`components.css:2512-2520`).
- #712's runtime check at 360×800 (`export_deferred_proposals/PLANNING.md:1371-1378`):
  - typical names: 724 px tall, not clipped;
  - 80-character routine names: 995 px tall, with the top 230 px (the opening sentence and the first
    row) above the screen. The close button stayed visible.
- How a 360 px wide viewport arises: the app binds to localhost (`app.py:313`), so not from a phone.
  It arises from a narrow window or browser zoom; 400% zoom of a 1440 px window gives 360 CSS px.
  `DESIGN_BRIEF.md:533-535` already designs the toast for zoom ("caps the zoomed toast width").
- How likely the trigger is:
  - Invalid rep ranges cannot be written by any current path, because add, update, import and
    restore enforce the bounds (`.claude/rules/routes.md`, Input validation). The message therefore
    names only rows written before those bounds existed.
  - Routine names chosen in the UI are at most 31 characters, for example
    `Home - 6 Days Split - Workout A` (`static/js/modules/routine-cascade.js:13-34,263-264`). The
    80-character names in #712's worst case are not reachable through the routine picker.
  - Catalog exercise names can exceed 60 characters (for example
    `e2e/scripts/integrated_review/matrix-preparation/routes.cjs:175`), so a long row label is
    reachable through the UI.
- The same shape appears in two other toasts: plan-to-log (`routes/exports.py:108-109`, 3 s) and
  Backup restore (30 s, `APP_FLOW.md:753`).
- The full message is also written to `app.log` under the request ID that stays visible at the
  bottom of the toast (`utils/errors.py:128-139`). That is a recovery route for a developer, not for a
  user.

**Recommendation.** If the owner wants it fixed (OD-2), do it as its own Large PR C, after Gate 0
and after PR A. Otherwise keep the limitation as recorded. The fix is small, but it changes a shared
surface, so it needs the heavy gate. Expected result of that gate: no capture moves, because no
capture shows a toast.

**Proposed design (for Gate 0; not approved by Gate 1 on this plan).**
- `static/css/components.css`. A rule outside the `@media (max-width: 480px)` block, so that a short
  landscape window is covered too:
  `#liveToast .toast-body { max-height: calc(100vh - 80px); max-height: calc(100dvh - 80px); overflow-y: auto; }`.
  - 80 px is the sum of the container offset (20 px, `base.html:151`), the toast's margin
    (2 × 15 px, `components.css:2471`), its padding (2 × 12 px, `:2470`) and its border
    (2 × 1 px, `:2479`), rounded up. Implementation measures the final value.
  - The cap goes on the body, not on `.toast`, because `.toast` clips its overflow (`:2481`).
- `static/js/modules/toast.js`. One line after `messageSpan.textContent = …` (`:294`):
  `toastBody.scrollTop = 0`. Without it, a new long message inherits the previous message's scroll
  position and can open mid-text.
- `docs/product/DESIGN_BRIEF.md:533-535`. Record the height cap.
- Rejected:
  - Inline styles set from `toast.js`: the same shared reach, without the gate.
  - Lowering `MAX_NAMED_ROWS`: an API message change, and it still cannot guarantee a fit at 320 px.
  - A top-anchored toast: it only moves the clipping to the bottom edge.

---

### Artifacts

**PR A — Leads 3 and 2 (no visual change)**

| Path | Change | Notes |
|---|---|---|
| `static/js/modules/fetch-wrapper.js` | modify | Add `withLoadingIndicator(task)`; existing code unchanged |
| `static/js/modules/exports.js` | modify | Commit 1: indicator and re-entry guard in `exportToExcel()`. Commit 2: `saveBlob` plus a deferred revoke, used by `exportToExcel()` and `exportSummary()` |
| `static/js/modules/volume-splitter.js` | modify | Commit 2: use `saveBlob` at `:934-943`; copy and console text unchanged |
| `static/js/modules/__tests__/exports.test.js` | modify | Extend the `fetch-wrapper.js` mock (`:6-10`) with `withLoadingIndicator`. New cases: the indicator wraps the workbook request and is released on failure; a second call during a pending export sends no request and shows the guard toast; the revoke is deferred and fires once. Existing cases unchanged; add `withLoadingIndicator` not-called to the empty-plan case (`:67-82`) |
| `static/js/modules/__tests__/fetch-wrapper.test.js` | modify | One case: the indicator is active while the task runs, inactive after it resolves and after it rejects |
| `tests/test_vitest_inventory_contracts.py` | modify | `EXPECTED_TOTAL_CASES` and `EXPECTED_PER_FILE` (`:62-80`) to the measured counts, plus the history line in the docstring (`:4-9`) |
| `docs/test_inventory/TEST_INVENTORY.{json,md}` | regenerate | Generator output only |
| `e2e/error-handling.spec.ts` | modify | In the held-request timeout test (`:193-227`), assert `#global-loading-indicator` visible while the request is held and hidden after release. No new test |
| `e2e/workout-plan.spec.ts` | modify | In the phone export test (`:1821-1838`), assert the indicator is hidden after the success toast. No new test |
| `docs/product/APP_FLOW.md` | modify | `:373` (indicator, guard, revoke delay), `:646` (Volume revoke delay) |
| `docs/UI_SCENARIOS_GAP_ANALYSIS.md` | modify | `:251` (indicator added), `:252` and `:325` (revoke deferred; unverified on Safari) |
| `docs/OPEN_WORK_EXECUTION_PLAN.md` | modify | `:101` — Leads 2 and 3 shipped; point to this plan |
| `docs/CHANGELOG.md` | modify | One Export entry |

**PR B — Lead 1 (visual re-baseline)**

| Path | Change | Notes |
|---|---|---|
| `templates/workout_log.html` | modify | The button between Import and Clear Log |
| `static/js/modules/exports.js` | modify | `exportWorkoutLog()`; shared private failure-envelope helper |
| `static/js/app.js` | modify | Import and `window.exportWorkoutLog` |
| `static/js/modules/__tests__/exports.test.js` | modify | Cases for classes (a) to (f), merging where one case covers two classes; the existing Excel cases are the regression oracle for the extracted helper |
| `tests/test_vitest_inventory_contracts.py` | modify | Literals to the measured counts |
| `e2e/fixtures.ts` | modify | `EXPORT_LOG_BTN` |
| `e2e/workout-log.spec.ts` | modify | Two new cases in existing describes: (1) with log rows and **after clearing the saved plan**, the button downloads `^workout_log_\d{8}_\d{6}\.xlsx$` whose bytes start `504b0304`, and shows the success toast; (2) with an empty log, the warning toast "No workout logs found to export" appears with `bg-warning` and no download event fires. Extend "page loads with correct structure" (`:475-495`) to assert the button is visible with its text |
| `e2e/__screenshots__/{win32,linux}/visual.spec.ts-snapshots/workout-log-*.png` | replace (12) | Only after the owner's sign-off |
| `docs/test_inventory/TEST_INVENTORY.{json,md}` | regenerate | |
| `docs/product/APP_FLOW.md` | modify | Controls table `:399-407` (new row), `:414-419` (the gap is closed), `:858` (six unbound routes become five) |
| `docs/testing_phase2/A11Y_EXCEPTIONS.md` | modify | X13 (`:115`): append that the control shipped in `.ui-page-actions` and that the `.btn-group` premise no longer exists |
| `docs/OPEN_WORK_EXECUTION_PLAN.md`, `docs/CHANGELOG.md` | modify | Status and entry |

**PR C — Lead 4 (only after OD-2 = proceed and Gate 0)**

| Path | Change | Notes |
|---|---|---|
| `static/css/components.css` | modify | The height cap |
| `static/js/modules/toast.js` | modify | `scrollTop` reset |
| `e2e/error-handling.spec.ts` | modify | One new case at 360×800, mocking a five-row message with long names: the toast lies within the viewport, the body scrolls, `scrollTop` is 0, and close is visible. A second long message after scrolling opens at `scrollTop` 0. A short message is not scrollable |
| `docs/product/DESIGN_BRIEF.md` | modify | `:533-535` |
| `docs/export_deferred_proposals/PLANNING.md` | none | Closed record; the limitation's resolution is recorded here and in `OPEN_WORK_EXECUTION_PLAN.md` |
| `docs/test_inventory/TEST_INVENTORY.{json,md}`, `docs/CHANGELOG.md` | regenerate / modify | |

**Effort**:
- Lead 3: S.
- Lead 2: S.
- Lead 1: M, mostly the re-baseline and the owner review.
- Lead 4: S in code; its gate is Large.
- Overall: M.

**Owner**: implementation agent under the owner's Gate 1; owner for visual sign-off and merges.

**Depends on**: Gate 1 on Plan v2; OD-1 to OD-4. PR B depends on PR A (it reuses `withLoadingIndicator` and
`saveBlob`). PR C depends on Gate 0 for Lead 4.

### Sequence and PR split

1. Owner: Gate 1 on Plan v2, and decisions OD-1 to OD-4. If OD-1 is yes, the issue is filed before
   PR A so that each PR can reference it.
2. **PR A** (Leads 3 then 2, two commits). If the owner declines Lead 2, drop commit 2. PR B then
   extracts the same helper with an immediate revoke.
3. **PR B** (Lead 1), branched from `main` after PR A merges. Its merge waits for the owner's by-eye
   sign-off on the twelve captures. It holds nothing else.
4. **PR C** (Lead 4), only after Gate 0. It does not depend on PR B, so it is not held by the
   re-baseline. Work happens serially in the one checkout. Whichever of B and C merges second rebases
   and regenerates `docs/test_inventory/` and the Vitest literals.

### Expected gates (proposed; the test-strategist confirms)

From the change-type table (`QUALITY_GATE.md:44-57`) and the blocking checks (`:63-98`).

- **PR A** (Frontend JS; E2E spec; `tests/**`):
  - Vitest in full (`npx vitest run`).
  - pytest `tests/test_vitest_inventory_contracts.py`.
  - Chromium: `error-handling`, `workout-plan`, `summary-pages`, `volume-splitter`, `empty-states`,
    and `api-integration` (because the API wrapper changes).
  - Manual smoke (see the runtime check).
  - Regenerated inventory (`Test Inventory Drift`). `tsc --noEmit` for the `.ts` edits.
    `scripts/pyright_baseline_diff.py`, because a `.py` file changes (`QUALITY_GATE.md:97-98`).
  - Diff-time gate: `/unslop`.
- **PR B** (template; JS; E2E; captures):
  - Everything in PR A's list that applies.
  - Chromium: `workout-log`, `accessibility` (the axe register for `workout_log` must stay `[]`,
    `e2e/accessibility.spec.ts:919-922`), `nav-dropdown` (it uses `#clear-log-btn` as the phone-menu
    underlay, `e2e/nav-dropdown.spec.ts:1203-1219`) and `ui-hardening` (Clear Log modal tests).
  - The visual procedure above.
  - The advisory workout-log frame check run once locally (`e2e/workout-log-frame.check.ts`).
    Otherwise the weekly run reds on Monday.
  - Diff-time gate: `/unslop`.
- **PR C** (shared CSS; Large):
  - The full shared-surface row (`QUALITY_GATE.md:52`): full pytest; Chromium `smoke-navigation`,
    `nav-dropdown`, `accessibility`, `dark-mode`, `summary-pages`, `volume-progress`, `fatigue`,
    `fatigue-stage4-smokes` and `ui-hardening`; the full `visual.spec.ts` matrix (66 per platform,
    `PW_VISUAL_SEED=1`); seven-surface Stylelint; the Linux deep gate.
  - Because `toast.js` changes, also `volume-splitter.spec.ts` (toast action cases t1 to t12) and
    `error-handling.spec.ts`.
  - Diff-time gate: `/verify-and-polish`.

### Runtime check

Run the app with both `DB_FILE` and `HT_RUNTIME_DIR` pointing at a scratch runtime, as #712 did
(`export_deferred_proposals/PLANNING.md:1358-1360`). The real database is never opened.

- **PR A**
  - Seed a scratch database with about 20,000 and about 100,000 log rows.
  - Use Export All Tables from the Plan page's More menu, and Export workout data from Weekly
    Summary. The spinner shows for the whole request and hides when the download completes.
  - A second click during the request shows "An Excel export is already in progress." and the server
    log shows one request.
  - With one poisoned row, the spinner hides and the row-naming toast appears.
  - All three blob downloads (Plan, Summary, Volume) complete in Chromium.
  - **Not verified:** Safari.
- **PR B**
  - At 1440 px and 375 px, light and dark, with log rows: one click downloads
    `workout_log_<timestamp>.xlsx` with a "Workout Log" sheet.
  - Clear the saved plan and export again: it succeeds (the gap is closed).
  - Clear the log: the warning toast appears and nothing downloads.
  - Delete the last row on the page, then export: the same warning.
- **PR C**
  - Repeat #712's 360×800 steps with six poisoned rows and 80-character names. The toast fits the
    screen, the first sentence is visible, and the body scrolls.
  - Repeat at 320 px, and at 1440 px with 400% zoom.
  - Typical names at 1280 px look unchanged.
  - Show a Volume "Plan #N saved" toast with its action at 390 px. Check the focus ring of the
    action button by eye.

### Migration notes (for each PR description; root `CLAUDE.md` refactor invariant)

- No schema, API response-shape or calculation change. No route changes.
- PR A:
  - Export All Tables and Export workout data now show the shared loading indicator during the
    workbook request, and ignore a second activation with an info toast.
  - Blob URLs are revoked 40 s after the click instead of immediately. This is unverified on Safari.
- PR B:
  - `/workout_log` gains "Export Log to Excel", which calls the existing `GET /export_workout_log`.
  - Six win32 and six Linux captures are replaced after the owner's by-eye sign-off.
- PR C:
  - The shared toast body is capped at the viewport height and scrolls inside.
  - Each new message opens at the top.

### Risks

1. **Win32 captures generated locally may not match the `windows-2022` runner.** The `visual-windows`
   job is the check. A red is investigated, never absorbed by a tolerance or an exemption
   (`e2e/CLAUDE.md`, ADR-011).
2. **The header wrap moves Clear Log on phones.** The new button makes Clear Log wrap to a second
   line below 768 px (`layout.css:1698-1700`). The `nav-dropdown` underlay test and the
   `ui-hardening` Clear Log tests must stay green.
3. **The spinner can cover a click target.** It sits at the viewport centre with no
   `pointer-events: none` (`a11y.css:341-358`), for up to about 13 s. That is existing behaviour for
   every `apiFetch` call; accepted.
4. **A hung request blocks further exports.** If the workbook request never settles, the re-entry
   guard blocks further exports in that tab until reload. The spinner stays visible, so the state is
   not silent. Accepted for v1; the council may decide otherwise.
5. **Lead 2 could be read as a Safari fix.** The PR title, comment and docs must say "unverified on
   Safari".
6. **Lead 4's scroll container can clip a focus ring.** The Volume toast action button lives inside
   `#toast-body` (`toast.js:115-124`; `components.css:4750-4781`), and a scroll container clips
   outlines. Checked by eye and by `volume-splitter.spec.ts` t8.
7. **The inventory generator may not run on the development host.** pytest could not start there
   during #712 (`export_deferred_proposals/PLANNING.md:1340-1343,1380-1381`). Use the
   `Test Inventory Drift` job's regenerated artifact, as #780 did, and never hand-edit it.
8. **Concurrent PRs collide on the pinned counts.** `docs/test_inventory/` and the Vitest literals are
   touched by every PR, so the sequence is serial.

### Open owner decisions

| ID | Decision | Recommendation |
|---|---|---|
| OD-1 | File one public GitHub issue to track these four leads? Migrated public work lives in issues, and none exists for these. Filing is outward-facing. | **Yes, one issue** with four tasks, filed before PR A. PRs reference it, and it closes when the last selected lead ships or is declined. #712 stays closed. |
| OD-2 | Lead 4: take it to Gate 0 as a Large shared-CSS item (PR C), or keep the recorded limitation? | **Take it to Gate 0**, sequenced after PR A. The fix is small, no capture should move, and it repairs the same clipping for the Backup restore and plan-to-log toasts. Choose the limitation if the legacy-data trigger seems too rare to justify the shared-surface gate. |
| OD-3 | Lead 2: accept a defensive change that cannot be verified on Safari? | **Accept**, as PR A's second commit and labelled unverified. Decline only if an unverifiable change is unwelcome on principle. Nothing else depends on it. |
| OD-4 | Lead 1: the label "Export Log to Excel", placement between Import and Clear Log, always visible, and acceptance of the twelve-capture re-baseline (the sign-off itself comes at implementation) | **Accept as proposed.** |

Not an owner decision, stated for the record: the #754 empty-plan precheck stays as it is.

---

## Agent provenance

*Required for every council run. The manager records each agent ID returned by its `Agent(...)` call and supplies the `product-manager` its own ID back, because an agent cannot know its own ID. The `product-manager` stamps the IDs the manager supplies — **never invent an ID**, never rerun completed council work to manufacture continuity, and record an unrecoverable ID as an evidence gap.*

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `aab26bdfc2b82449b` | Author of Plan v1. |
| `product-manager` — response matrix + Plan v2 | `aab26bdfc2b82449b` | Author of the response matrix and Plan v2. |
| `architecture-reviewer` | `ad757b4824259bae2` | Step 2 reviewer. Verdict: blocking (finding 1, Lead 1 only). |
| `test-strategist` | `a3f747754d9c7692f` | Step 2 reviewer. Verdict: blocking (finding 1, PR B snapshot manifest). |
| `product-risk-reviewer` | `a2f53a842e6ec56da` | Step 2 reviewer. Verdict: blocking (finding 1, Lead 1 only). |

**Same product-manager resumed for the matrix + Plan v2?** `yes` (resumed via `SendMessage` to the Plan v1 agent ID).

**Evidence gap**:
> none

---

## Reviewer findings

*Run [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) step 2 — three agents in parallel. Paste each agent's output verbatim below. Do not summarize. Head each section with the reviewer's agent ID, matching the Agent provenance table.*

*Copied from `artifacts/export_followups/reviews/{architecture-reviewer,test-strategist,product-risk-reviewer}.md`. The text is verbatim; only the heading levels are lowered so that the reports sit under this section. Line numbers in the reports refer to Plan v1.*

### architecture-reviewer (agent `ad757b4824259bae2`)

I found one blocking problem and it's limited to Lead 1. The rest of the plan holds up, with two should-fix changes and three notes. I ran no tests (the review was read-only), so finding 3 rests on reading the code.

#### Findings

**1. Blocking.** Lead 1 Evidence (plan lines 133-135), PR B E2E case (1) (line 377), PR B runtime check (line 467), APP_FLOW edit "the gap is closed" (line 380).
- **Summary:** the plan says Lead 1 fixes the case where the plan was cleared but the log kept. The app cannot produce that state: clearing the plan deletes the log rows linked to it.
- **Evidence:**
  - `d:\development\Hypertrophy-Toolbox-v3-main\routes\workout_plan.py:300` runs `DELETE FROM workout_log WHERE workout_plan_id IN (SELECT id FROM user_selection)`, then line 303 deletes the plan.
  - Every other way of emptying the plan also deletes linked rows:
    - removing one exercise: `d:\development\Hypertrophy-Toolbox-v3-main\utils\workout_plan_service.py:38-40`
    - the starter generator's overwrite: `d:\development\Hypertrophy-Toolbox-v3-main\utils\plan_generator.py:807-815`
    - backup restore: `d:\development\Hypertrophy-Toolbox-v3-main\utils\program_backup.py:640-641`
    - the FK itself is `ON DELETE CASCADE`: `d:\development\Hypertrophy-Toolbox-v3-main\utils\db_initializer.py:273`
  - The only place log rows are written links each one to its plan row (`d:\development\Hypertrophy-Toolbox-v3-main\utils\export_service.py:498-535`).
  - Only rows with `workout_plan_id` NULL ("detached" rows) outlive the plan (`d:\development\Hypertrophy-Toolbox-v3-main\docs\product\BACKEND_SCHEMA.md:352-353`). These are old rows the startup backfill could not match (`utils\db_initializer.py:279-339`). Nothing in the app creates them today.
  - The plan copied the claim from `APP_FLOW.md:416-418` and `export_deferred_proposals\PLANNING.md:98-101` without checking it.
- **Risk:**
  - As written, E2E case (1) will get a 404 `NOT_FOUND` and the warning toast instead of a download, so it fails.
  - The runtime step "Clear the saved plan and export again: it succeeds" fails the same way.
  - The APP_FLOW edit would record something false, and OD-4 asks the owner to decide on a wrong premise.
- **Fix:**
  - Restate Lead 1's value:
    - an export control on the page that shows the log;
    - a one-sheet workbook (6.7 s vs 12.7 s at 100,000 rows);
    - the only control that exports detached rows when the plan is empty. When the plan is not empty, Export All Tables already includes them (`utils\export_service.py:329`).
  - Re-ask OD-4 on that basis.
  - Drop "after clearing the saved plan" from E2E case (1).
  - If the detached case needs coverage, use a pytest case in `tests\test_workout_log_routes.py` (a NULL-linked row with an empty `user_selection`). No route can write such a row, so E2E can't set it up.
  - In the runtime check, either expect the warning toast after Clear Plan, or insert a detached row through `DatabaseHandler` into the scratch database.
  - Correct `APP_FLOW.md:416-418` to name the detached-row condition instead of writing "the gap is closed".

**2. Should-fix.** Decision records table (plan lines 78, 85), Leads 2 and 3, OD table.
- **Summary:** the plan misses two conditions #712 set for reopening these leads.
- **Evidence:**
  - Safari (AUD-0874): #712 recorded "Reopen only on an observed defect" (`d:\development\Hypertrophy-Toolbox-v3-main\docs\export_deferred_proposals\PLANNING.md:59,929,1294-1296`; `d:\development\Hypertrophy-Toolbox-v3-main\docs\UI_SCENARIOS_GAP_ANALYSIS.md:325`). It also listed "deferring `revokeObjectURL`" as out of scope (`:370,1252`). The plan cites only `:522,823` and summarises `:324-325` as "not selected".
  - Busy indicator (AUD-1229): #712 recorded "reopen on real-use evidence" (`:1302-1303`). Lead 3 rests on the same #712 measurement, not on real use, and has no owner decision of its own.
- **Risk:** the owner can override both, since `OPEN_WORK_EXECUTION_PLAN.md:101` says each lead needs a new owner decision. As written, though, the owner would approve without seeing that a recorded condition is being set aside.
- **Fix:** add a table row for each condition. Reword OD-3 as "set aside #712's 'reopen only on an observed defect'". Add an OD-5 for Lead 3, or state that Gate 1 approval of Lead 3 sets aside "reopen on real-use evidence".

**3. Should-fix.** Lead 2 Design (plan lines 247-249), PR A Artifacts (line 355).
- **Evidence:**
  - Volume importing `saveBlob` from `./exports.js` would be the first import of `exports.js` by any module except `app.js`.
  - It also loads `exports.js` under the narrower mock in `d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\__tests__\volume-splitter.test.js:8`: `vi.mock('../fetch-wrapper.js', () => ({ api: apiMocks }))`.
  - That mock lacks `isHandledApiError` and `logApiError`, which `exports.js:2` imports, and, after PR A, `withLoadingIndicator`.
- **Risk:** I couldn't confirm whether Vitest 5.1.1 fails that file when it loads or only when a missing name is used. The plan doesn't list that test file either way.
- **Fix:** put `saveBlob` and `BLOB_URL_REVOKE_DELAY_MS` in a leaf module with no imports (for example `static/js/modules/blob-download.js`), imported by both `exports.js` and `volume-splitter.js`. The alternative is to list `volume-splitter.test.js` in PR A and extend its mock. The leaf module is better because it avoids one feature module depending on another.

**4. Note.** PR A, `exports.test.js` row (plan line 356).
- "Existing cases unchanged" holds only if the mock actually runs the wrapped task: `withLoadingIndicator: vi.fn(task => task())`. A bare `vi.fn()` never sends the request, so the transport pin (`exports.test.js:52-57`) and the failure cases (`:118-182`) would fail.
- The planned "not called" check in the empty-plan case also needs the mock's call history cleared in `beforeEach`, which today resets only `api.get` and `showToast` (`:20-22`).
- **Fix:** state both in Plan v2.

**5. Note.** Lead 1 Design (plan line 168).
- `e2e/fixtures.ts:182-190` is the Plan and Volume block. The Workout Log selectors are at `d:\development\Hypertrophy-Toolbox-v3-main\e2e\fixtures.ts:195-197`, and the existing export selectors use the `'[data-testid="…"], #id'` form (`:182-183`).
- **Fix:** cite `:195-197` and use the same form.

**6. Note.** Lead 4 Evidence and Design (plan lines 311-313, 332-334), for its own Section 0.
- "Routine names chosen in the UI are at most 31 characters" misses the starter generator's `_gen<N>` copies (`utils\plan_generator.py:1415`). These run a few characters longer; still far from 80, so the conclusion stands.
- The 80 px total counts a 2 × 1 px border, but `#liveToast` has the `border-0` class (`d:\development\Hypertrophy-Toolbox-v3-main\templates\base.html:154`). The plan already says implementation measures the final value; only the arithmetic needs correcting.

#### Where I checked and the plan is correct

- **Charter items:**
  - No `routes/` or `utils/` change; no blueprint, schema, DB-access, normalization, logger or `utils/__init__.py` change.
  - No shared-state file is edited (`app.py`, any `CLAUDE.md`, `settings.json`, `MASTER_HANDOVER.md`, `.gitignore`).
- **Response contract:**
  - `error_response()` returns JSON whatever the `Accept` header says (`utils\errors.py:91-141`), so failure classes (b) to (d) hold for a raw fetch that asks for xlsx.
  - `/export_to_excel` only ever returns `EXPORT_FAILED` 500 (`routes\exports.py:84-93`). A shared helper that shows `NOT_FOUND` as a warning therefore changes nothing for Excel.
  - The export query doesn't join the plan (`utils\workout_log.py:90-117`), so detached rows do export.
  - `Content-Disposition` carries only `filename="…"` (`utils\export_utils.py:98-101`), so reusing Excel's parse gives exactly the name the E2E regex expects.
- **Decision records:**
  - Raw fetch is consistent with WP3.5 (`REFACTOR_PLAN.md:1040-1042`), and OD10 is untouched.
  - ADR-004 and ADR-011 are read correctly.
  - The planning-size citations (`QUALITY_GATE.md:13,14,52`; `council-plan.md:7-11`) are accurate.
  - Lead 4's Large classification is right.
- **Test pins:**
  - All four Vitest pins live in `tests\test_vitest_inventory_contracts.py` (`:62-80`, docstring `:4-9`), and the plan updates both.
  - No test pins the unbound-route list or `/export_workout_log`.
  - `test_axe_contracts.py:194-212` only checks rule names, so appending to X13 is safe. X13's `.btn-group` premise is gone (`workout_log.html:21-26`).
  - The frame check's primary-button assertion is at `:917-921` as cited, and the frame check has no committed baseline.
  - The Volume E2E allowlist pins the error to `volume-splitter.js` (`volume-splitter.spec.ts:117`). The plan keeps the error there; Plan v2 should say so explicitly.
- **Lead 3:** the spinner counter lines, the missing `pointer-events: none` (`a11y.css:341-358`) and the spinner markup pin (`css_motion_contract.cjs:556`) are all as cited, and the `info` toast type exists with styling.
- **Localhost binding:** `app.py:313` and the packaged launcher (`app_launcher.py:96`, `host='127.0.0.1'`) both bind to localhost; Plan v2 can cite both.
- **Other citations:** all the other line citations I checked (`exports.js`, `volume-splitter.js`, `app.js`, the templates, the E2E specs, the `components.css` toast rules) are accurate. All six `workout-log-*` and all six `log-*` captures exist on both platforms.

**Verdict: blocking**, limited to Lead 1 (finding 1). PR A (Leads 2 and 3) and the decision to hold Lead 4 for Gate 0 are sound with the changes in findings 2 to 6.

### test-strategist (agent `a3f747754d9c7692f`)

#### Test-strategist review: Plan v1, `d:\development\Hypertrophy-Toolbox-v3-main\docs\export_followups\PLANNING.md`

**Verdict: blocking, on finding 1 alone.** As written, PR B replaces twelve PNGs and turns the required `Run Tests` check red, and the plan has no step that repairs it. Everything else is should-fix or a note. With finding 1 added, Plan v2 is sound with changes.

I read the plan in full and checked each test and CI claim below against the files.

##### Findings

**1. Blocking: PR B artifacts table, gates and visual steps 4-5.**
- **Evidence:**
  - `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_css_wp4_4_a_baseline_contracts.py:618-639` hashes the name and byte size of every committed PNG in each snapshot folder. It compares that hash with the `snapshotManifest` block in `d:\development\Hypertrophy-Toolbox-v3-main\docs\CSS_PHASE4_WP4_4_A_BASELINE.json` (starting at line 624).
  - Replacing six `workout-log-*` PNGs per platform changes the `win32/visual.spec.ts-snapshots` and `linux/visual.spec.ts-snapshots` digests.
  - That test runs inside `pytest tests/` (`d:\development\Hypertrophy-Toolbox-v3-main\.github\workflows\ci.yml:1100`), which feeds the required `Run Tests` check (`d:\development\Hypertrophy-Toolbox-v3-main\scripts\release_gate.py:51`).
  - The PR B table (plan lines 367-382) doesn't list the JSON, and the PR B gates (lines 432-440) list no pytest.
  - The obvious repair, `scripts\css_audit\emit_baseline.py`, rewrites the whole file (`emit_baseline.py:111`) and is itself routed to `/verify-suite` (`QUALITY_GATE.md:54`).
  - Two earlier plans hand-edited the affected digests instead: [`workout_log_pilot/PLANNING.md:417-418,1047-1049,1271-1275`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_log_pilot/PLANNING.md?plain=1#L417-L418) and [`workout_plan_redesign/PLANNING.md:1370-1372`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_plan_redesign/PLANNING.md?plain=1#L1370-L1372).
- **Change for v2:** Add `docs/CSS_PHASE4_WP4_4_A_BASELINE.json` to PR B. After the PNGs are committed, hand-edit `nameAndSizeSha256` for the two `visual.spec.ts-snapshots` folders, computed with the test's own algorithm. Edit the two thumbnail-folder digests too, but only if a `log-*` capture moved. Never run `emit_baseline.py`. `EXPECTED_SNAPSHOT_COUNTS` (`:46-51`) stays 66/15. Add the pytest targets listed in finding 3.

**2. Should-fix: PR A expected gates.**
- **Evidence:**
  - The feature map sends `volume-splitter` to both `volume-splitter.spec.ts` and `volume-progress.spec.ts` (`QUALITY_GATE.md:146`). The plan (line 426) lists only the first.
  - `d:\development\Hypertrophy-Toolbox-v3-main\tests\css_motion_contract.cjs:556` pins the text of `fetch-wrapper.js`. It is run by `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_css_motion_redesign_contracts.py:12`. The plan cites the pin (lines 272-273) but never runs that test.
  - `exports.js` matches no row of the feature map.
- **Change for v2:** Add `volume-progress` and `pytest tests/test_css_motion_redesign_contracts.py`. State that the specs for `exports.js` were chosen from its callers, not from the map.

**3. Should-fix: PR B expected gates.**
- **Evidence:**
  - `static/js/app.js` matches no map row, and every page loads it (`d:\development\Hypertrophy-Toolbox-v3-main\templates\base.html:192`). A bad import there breaks JavaScript on all pages.
  - `d:\development\Hypertrophy-Toolbox-v3-main\e2e\learned-calibration.spec.ts:545` clicks `#import-from-plan-btn` on the Log page.
  - `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_visual_capture_contracts.py:128` checks every committed PNG against Chromium's 16,384 px height limit.
  - `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_css_cascade_contracts.py:211-234` reads `workout_log.html` and `e2e/fixtures.ts`.
- **Change for v2:** Add Chromium `smoke-navigation` and `learned-calibration`. Add pytest `test_css_wp4_4_a_baseline_contracts.py`, `test_visual_capture_contracts.py`, `test_css_cascade_contracts.py` and `test_vitest_inventory_contracts.py`.

**4. Should-fix: PR A Vitest design for Lead 3 (tests that would pass without the change).**
- **Evidence:**
  - `d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\__tests__\exports.test.js:6-10` mocks `fetch-wrapper.js` entirely. With `withLoadingIndicator` mocked, "released on failure" (plan line 356) can't be observed, because the release lives in the real function's `finally`.
  - A case asserting only that `withLoadingIndicator` was called would still pass if the code called it around an empty task and fetched outside it.
  - The repo runs Vitest 5.1.1. There `vi.restoreAllMocks()` only restores `vi.spyOn` spies, which is why the file already resets `api.get` and `showToast` by hand (`:21-22`). A factory `vi.fn` therefore keeps its call history between cases:
    - the planned "not called" check in the empty-plan case (`:67-82`) fails spuriously after the success case;
    - a bare `toHaveBeenCalled()` can pass on an earlier case's call.
  - A `vi.fn()` with no implementation never runs the task, which reds the existing pins at `:52-64` and `:118-182`.
- **Change for v2:** Use a partial mock (`importOriginal`, overriding only `api`, `isHandledApiError` and `logApiError`) so the real `withLoadingIndicator` runs. In each `exportToExcel` case, assert `#global-loading-indicator` has `.active` while a deferred fetch is pending, and lacks it after every exit path. If the full mock stays, use a pass-through that tracks whether it is inside the task, check that flag from the fetch/blob/json mocks, and add `mockClear()` to `beforeEach`.

**5. Should-fix: Lead 3 "Behaviour on failure" and Lead 1 class (f) (re-entry guard).**
- **Evidence:**
  - The guard is set *before* the precheck (plan lines 275-276). The plan's list of paths that clear it (lines 283-285) omits two other exits: the empty-plan return (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\exports.js:37-40`) and a failed precheck.
  - If either leaves the guard set, every later export in the tab says "already in progress" until reload. That is a wrong result.
  - Existing case order would catch a stuck guard on the empty-plan path only by accident. The network-rejection case (`exports.test.js:176-182`) is the last `exportToExcel` case, so a guard stuck on that path reds nothing.
  - The guard lives at module level, so an unsettled first call in the re-entry case leaks into later cases.
- **Change for v2:** For each exit path of `exportToExcel` (six) and `exportWorkoutLog` (classes a-e), add a case asserting that the next call runs again. Settle the deferred first call inside the re-entry case.

**6. Should-fix: PR A E2E edits.**
- **Evidence:**
  - "Indicator hidden after the success toast" in `d:\development\Hypertrophy-Toolbox-v3-main\e2e\workout-plan.spec.ts:1821-1838` passes on revert, because the indicator is never shown today (`a11y.css:351`).
  - "Visible while held" in `error-handling.spec.ts:193-227` does fail on revert, but it covers only the network-rejection path.
- **Change for v2:** In the phone export test, hold `/export_to_excel` and release it with `route.continue()`. Assert visible while held, then the download, then hidden. In the held-request test, also assert hidden before the click. Use web-first assertions and no `waitForTimeout`: hard waits are a pinned inventory surface (`QUALITY_GATE.md:81`).

**7. Should-fix: Lead 2 coverage gap (Volume and `exportSummary`).**
- **Evidence:**
  - No test fails if the Volume caller is reverted. The Volume E2E downloads (`volume-splitter.spec.ts:97-108`, `empty-states.spec.ts:308-317`) pass whether the revoke is immediate or deferred.
  - `d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\__tests__\volume-splitter.test.js` has no export button in its fixture (`:15-34`) and mocks only `api` (`:8`).
  - The `exportSummary` case (`exports.test.js:185-195`) checks only the filename.
- **Change for v2:** Add a Volume Vitest case: add the button to the fixture, spy on `fetch`, and with fake timers assert the revoke is not called synchronously and is called once after 40,000 ms. Extend the `exportSummary` case the same way. Also record two side effects:
  - `volume-splitter.spec.ts:117` pins a single stack frame in `volume-splitter.js`, so the Volume failure `throw` must stay inside the `.then` chain (an `async` rewrite adds frames).
  - `volume-splitter.test.js` will now load `exports.js` too, so run the full Vitest suite.

**8. Should-fix: visual procedure, proof that the thumbnails don't move.**
- **Evidence:** Rule 4 says "proven by running them" (plan lines 188-191), but step 5 runs the win32 `log-*` compare only after commit. The win32 thumbnails have no CI path and can already be stale (`e2e\CLAUDE.md`, Visual spec contract).
- **Change for v2:** Move that run into step 1 and run it on the branch and on the base commit. A red on both is pre-existing: report it, and don't attribute it to this change. This avoids a second sign-off round and a second manifest edit.

**9. Should-fix: step 2's stop rule and the meaning of "green" in step 5.**
- **Evidence:**
  - `d:\development\Hypertrophy-Toolbox-v3-main\e2e\visual-helpers.ts:44-52` records Linux `plan-desktop-light-simple` failing a scheduled compare by 11,392 px and then passing on retry. #675 tracks it (`docs\MASTER_HANDOVER.md:39`).
  - The generate step (`deep-gate-visual.yml:158`) writes any mismatching capture into the artifact. Step 2's "any other differs → stop" can therefore fire on #675 rather than on PR B.
  - `visual-helpers.ts:47-49` defines "clean" as no failed attempt, retry or flaky tally. Step 5 says only "green".
- **Change for v2:** In step 2, copy only the six named files, as the redesign precedent does. A differing `plan-desktop-light-simple` is recorded as #675 evidence and does not stop PR B; any other difference stops. In step 5, require a clean first attempt on every `workout-log-*` capture in both `visual-windows` and the Linux compare.

**10. Should-fix: PR C (held behind Gate 0; fix it before then).**
- **Evidence:**
  - `toast.js` has a 61-case Vitest file (`test_vitest_inventory_contracts.py:73`), but the PR C gates (plan lines 441-448) include no Vitest run.
  - The "second message opens at `scrollTop` 0" case may pass on revert. `showToast` disposes the existing toast before writing (`toast.js:267`), and Bootstrap's `show()` forces a reflow. If the toast passes through `display: none`, Chromium drops the scroll position even without the new line. I could not settle this either way by reading.
  - Risk 6 cites t8, but t8 (`volume-splitter.spec.ts:1592-1601`) only checks that focus survives; it measures no focus-ring clipping.
  - "Short message not scrollable" passes on revert; it is only a control.
  - `.stylelintrc.json:20-21` enforces `no-descending-specificity` and `no-duplicate-selectors`, and a `#liveToast .toast-body` rule already exists inside the 480 px block (`components.css:4768`).
  - `tests\test_css_theme_dark_p3_audit_contracts.py:633` reds full pytest while any `static/css` edit is uncommitted.
- **Change for v2:**
  - Add `npx vitest run`.
  - Require a mutation run for the scroll-reset case: delete the line and confirm the case goes red. If it stays green, drop the `toast.js` change, which also removes the t1-t12 gate.
  - Replace the t8 citation with a by-eye check or a geometry assertion on the focus ring.
  - Place the new rule so no Stylelint category count rises.
  - Run full pytest after committing.

**11. Note: wrong citation.** `e2e/fixtures.ts:182-190` holds the Plan and Volume export selectors. The Workout Log block is at `:195-197`.

**12. Note: Lead 2 verification table.** "All three controls" cites only Plan and Volume. The Summary download is covered by `summary-pages.spec.ts:640-660`, with the empty-plan path at `:662-672`. `exportSummary()` has no control at all.

**13. Note: class (b) Vitest case.** `isHandledApiError` is mocked to return `false` (`exports.test.js:8`), so the Vitest case can't exercise the NOT_FOUND classification. The E2E empty-log case is the real check. Also add "`api.get` not called" to case (a), so "no precheck" is checked at unit level.

**14. Note: case identities.** Adding an assertion to the existing empty-plan case is fine. Renaming it changes a pinned identity (`QUALITY_GATE.md:80`).

**15. Note: local environment.** On this host, local pytest currently needs `-p no:hypothesispytest` (Smart App Control). The inventory generator can't run locally; Risk 7's use of the CI artifact is the right route.

##### Where I checked and found the plan correct

- **Vitest count pins:** The literals are at `tests\test_vitest_inventory_contracts.py:62-80`, with the history docstring at `:4-9`. They drive four tests in that one file. `EXPECTED_TOTAL_FILES` stays 15, because both edited test files already exist.
- **Test Inventory Drift:**
  - Regenerating is needed for both PR A (Vitest identities) and PR B (per-spec counts).
  - CI uploads the regenerated `test-inventory` artifact (`ci.yml:1729-1735`), so Risk 7 holds.
  - The untracked `docs/export_followups/` is outside the folders the inventory globs, so it causes no local drift.
- **Pinned E2E spec count:** `== 25` (`tests\test_playwright_shard_launcher_contracts.py:67`) is not tripped. No spec file is added and `ci.yml` is untouched.
- **Which captures move:**
  - Only `visual.spec.ts` and the thumbnails spec take screenshots.
  - `workout-log-*` is six per platform (`visual.spec.ts:13-33,65-69`) and is not one of the five exempt captures.
  - The thumbnails are element captures of the table only (`:162-163`).
  - The 81-capture count is unchanged.
- **How baselines are produced:**
  - Linux comes only from generate mode (`deep-gate-visual.yml:150-158`), uploaded as `visual-baselines-linux` (`:215-221`); compare mode asserts nothing was written (`:167-175`).
  - win32 is produced locally. `visual-windows` compares on every PR but is not a required check (`ci.yml:852-925`; `release_gate.py:42-60`).
  - The local win32 corpus was measured byte-identical to the `windows-2022` runner (`ci.yml:831-844`), so Risk 1 is framed correctly.
- **Frame check:** A neutral `.ui-btn` paints with `--surface-2` (`components.css:4180-4192`), so the primary-button checks (`workout-log-frame.check.ts:917-921`) hold. The weekly schedule is real (`frame-check.yml:21-25`).
- **Accessibility and CSS:** The axe register for `workout_log` is `[]` (`accessibility.spec.ts:919-922`). `.ui-btn--secondary` has no rule of its own, so the new button paints like Import does when the log has rows; "no CSS change" holds.
- **Clear Log tests:** The `nav-dropdown` underlay (`:1203-1219`) and the `ui-hardening` Clear Log tests exist as cited.
- **Tests that would fail on revert (good):**
  - the held-request "visible" assertion (the indicator hides with `display: none`, `a11y.css:351-358`);
  - both Lead 1 E2E cases (the 404 is suppressed by the legacy console collector, `fixtures.ts:35-36`);
  - the Vitest "second call sends no request" case;
  - the fake-timer revoke case on `exportToExcel`.
- **Route coverage:** pytest covers all three outcomes (`tests\test_workout_log_routes.py:132-146,676-751`).
- **Docs edits:** None trips a pytest. `A11Y_EXCEPTIONS.md` is only checked for rule names in code spans (`test_axe_contracts.py:194-212`).
- **PR C gate list:** It matches `QUALITY_GATE.md:52` exactly. Its `components.css` edit can't red the ledger's line counts, which are pinned at the baseline's source commit (`test_css_wp4_4_a_baseline_contracts.py:68-115`).
- **Type checks:** `tsc` covers `e2e/**/*.ts` (`tsconfig.json:13`), and the pyright diff applies because a `.py` file changes.

##### Required gates (union, with the findings applied)

| | PR A | PR B | PR C |
|---|---|---|---|
| pytest | `test_vitest_inventory_contracts.py`, `test_css_motion_redesign_contracts.py` | `test_css_wp4_4_a_baseline_contracts.py`, `test_visual_capture_contracts.py`, `test_css_cascade_contracts.py`, `test_vitest_inventory_contracts.py` | full pytest, after commit |
| Chromium E2E | `error-handling`, `workout-plan`, `summary-pages`, `empty-states`, `volume-splitter`, `volume-progress`, `api-integration` | PR A's set plus `workout-log`, `accessibility`, `nav-dropdown`, `ui-hardening`, `smoke-navigation`, `learned-calibration` | the nine shared-surface specs plus `volume-splitter` and `error-handling` |
| Other | full Vitest; regenerated inventory; `tsc`; pyright diff; manual smoke | visual steps (corrected by findings 8-9); win32 `log-*` compare on base and branch; frame check run once | full Vitest; full visual matrix with `PW_VISUAL_SEED=1`; seven-surface Stylelint; Linux deep gate with a clean first attempt; `/verify-and-polish` |

**Known reds:** `program-backup.spec.ts:79` is untouched by all three PRs. The Linux `plan-desktop-light-simple` variant (#675) does affect PR B's procedure; see finding 9.

**Conftest / fixture work:** none. There is no new blueprint, no new table and no `clean_db` change.

### product-risk-reviewer (agent `a2f53a842e6ec56da`)

**Verdict: blocking, limited to Lead 1.** The whole case for Lead 1 rests on a state the current code cannot produce, so its headline test cannot pass. Leads 2, 3 and 4 are sound with the changes below.

I read the plan in full, re-read the #712 record, and checked every citation I relied on against the working tree. `main` has moved from `90f383c9` to `06ca4dcb` (#782) since the plan was written. I had no shell, so I could not diff the two. Every cited line I read still matched.

#### Findings

**1. BLOCKING — Lead 1 Evidence, Recommendation, PR B tests, Runtime check and OD-4: the "plan cleared, log kept" gap cannot happen with log rows the current app creates.**
- **Evidence:**
  - Import (`POST /export_to_workout_log`) is the only code that writes log rows. It always stores the plan row's id: `d:\development\Hypertrophy-Toolbox-v3-main\utils\export_service.py:498-501,530-535`.
  - Clear Plan deletes those log rows before it deletes the plan: `d:\development\Hypertrophy-Toolbox-v3-main\routes\workout_plan.py:299-303`.
  - Deleting any single plan row deletes its log rows too: the foreign key cascades (`d:\development\Hypertrophy-Toolbox-v3-main\utils\db_initializer.py:273`) and foreign keys are on for every connection (`d:\development\Hypertrophy-Toolbox-v3-main\utils\database.py:82`).
  - Restore clears the whole log: `d:\development\Hypertrophy-Toolbox-v3-main\utils\program_backup.py:639-640`.
  - A test docstring says the same: `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_fatigue_heatmap_mapping.py:301`.
  - So an empty plan next to a non-empty log only happens for old rows with no plan id, which the startup backfill could not match (`db_initializer.py:279-285`).
- **Wrong results:**
  - PR B's e2e case (1), "after clearing the saved plan, the button downloads", would get HTTP 404 and the warning "No workout logs found to export".
  - The runtime step "Clear the saved plan and export again: it succeeds" fails the same way.
  - OD-4 asks the owner to accept a 12-capture re-baseline on a value claim that is false.
  - `d:\development\Hypertrophy-Toolbox-v3-main\docs\product\APP_FLOW.md:416-419` already carries the same misreading. #780 shipped it on finding 2 of #712's product-risk review.
- **Change for Plan v2:**
  - Restate Lead 1's value as convenience: export only the log, from the Log page. The empty-plan gap is real only for old unlinked rows.
  - Rewrite e2e case (1) and the runtime step to run with the plan populated. If the old-row case is kept, seed an explicit row with no plan id and label it as old data.
  - Correct `APP_FLOW.md:416-419` in PR A, whatever OD-4 decides.
  - Re-ask OD-4 neutrally, as an owner preference.

**2. Should-fix — OD-2, OD-4 and Lead 3 Evidence: none of the three decisions is checked against this user's actual data.**
- Three counts on a byte-copy of the real database would settle them (never open the live file):
  - `user_selection` rows with a non-numeric rep range. This is Lead 4's trigger. No current path can write one (`.claude/rules/routes.md`, Input validation).
  - `workout_log` rows with no plan id. This is Lead 1's real gap.
  - Total `workout_log` rows. At about 0.13 ms per row, this gives Lead 3's wait today.
- **Change:** record the three counts in Plan v2, and condition the OD-2 and OD-4 recommendations on them.

**3. Should-fix — Lead 4 Evidence and OD-2: the evidence uses a screen shape the plan says cannot occur, and the recommendation outweighs the trigger.**
- The plan argues that 360 px only arises from zoom (Lead 4 Evidence, plan line 305). The worked case, though, is #712's 360×800 phone shape (`d:\development\Hypertrophy-Toolbox-v3-main\docs\export_deferred_proposals\PLANNING.md:1371-1372`).
- 400% zoom of a 1440×900 window gives about 360×200 CSS px. At that height even the typical-name toast (724 px tall) would be cut off, so "typical names: not clipped" does not carry over.
- The trigger still needs old invalid rows. If finding 2 counts none, the Excel and plan-to-log triggers can never fire for this user.
- **Change:**
  - Make OD-2's default "keep the limitation" unless finding 2 finds invalid rows.
  - If Gate 0 goes ahead, its Section 0 should use a desktop-zoom shape such as 1280×720 at 400%, not 360×800.
  - Gate 0 should also decide how a keyboard user scrolls a toast body that contains nothing focusable.

**4. Should-fix — Lead 1 Design and failure class (f): the busy and double-click handling ignores the Log page's own convention.**
- Both existing header buttons disable themselves and show "Importing..." / "Clearing..." while they work (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\workout-log.js:169-173,205-209`).
- Lead 3 rejected a button-level busy state because the Plan control sits inside a menu that closes (plan lines 287-288). That reason does not apply to a header button.
- No other control in the app answers a second click with an "already in progress" toast. Elsewhere the button is disabled, or the repeat is silently ignored (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\exercises.js:18`).
- What the user would see today on a double-click: an info toast, replaced moments later by the success toast.
- **Change:** on `/workout_log`, disable `#export-log-btn` and show "Exporting...", then restore exactly "Export Log to Excel". Drop the guard toast for this control. Otherwise, state why the page's convention is overridden.

**5. Should-fix — Lead 2 Evidence and OD-3: the evidence is overstated, though the "unverified" labelling is honest.**
- `d:\development\Hypertrophy-Toolbox-v3-main\README.md:56-57` is a one-line `# Linux/Mac` venv activation comment in the developers' setup. START.bat and the packaged exe are Windows-only (`README.md:7-38`). That is not "a macOS manual setup", and it is not ADR-004's "genuine distribution change" (`d:\development\Hypertrophy-Toolbox-v3-main\docs\DECISIONS.md:69-71`).
- No source is given for the Safari report or for the 40 s figure.
- #712's reason for declining is unchanged: no observed defect, no Safari host, no way to verify (`export_deferred_proposals\PLANNING.md:929`).
- **Change:**
  - Describe the README line accurately.
  - Cite where the Safari report and the 40 s figure come from. If the 40 s is FileSaver.js's revoke delay, say so; I did not verify this.
  - Make OD-3 neutral: no benefit to the owner's Windows/Chromium use; cheap insurance for a hypothetical Mac user who runs from source.
  - Keep the Safari rows in `UI_SCENARIOS_GAP_ANALYSIS.md:252,325` open ("mitigation shipped, unverified"), not resolved.

**6. Note — Lead 1 Design: the exported workbook is not the same as the "Workout Log" sheet in Export All Tables.**
- `/export_workout_log` uses `get_workout_logs()` (`d:\development\Hypertrophy-Toolbox-v3-main\utils\workout_log.py:90-117`). Compared with Export All Tables (`SELECT *`, newest first, row cap; `utils\export_service.py:329`), it:
  - drops `workout_plan_id`;
  - adds the catalog columns `youtube_video_id` and `media_path`;
  - sorts by routine, then exercise;
  - has no row cap.
- Nothing the user logged is lost.
- **Change:** describe the columns and sort order in the new `APP_FLOW` row.

**7. Note — Lead 1 failure class (b), empty-log copy.**
- The plan says the warning "matches the empty-plan warning" (`exports.js:38`). It matches only in toast type, not in wording.
- The server text "No workout logs found to export" (`routes\workout_log.py:168`) differs from the app's own wording: "No exercises logged yet" and "Workout log is already empty".
- It is acceptable as is. If the owner wants the wording to match, a client-side warning for `NOT_FOUND`, for example "No exercises to export. Import your workout plan first.", would follow `exports.js:38` without touching the API. Owner's call under OD-4.

**8. Note — Lead 1 "always rendered": the stated reason is wrong, the choice is fine.**
- The JS that switches the page to its empty state already toggles four elements (`workout-log.js:726-731`). Hiding one more would not go stale.
- Consistency with Clear Log, which also shows on an empty log, is the real reason. Say that.

**9. Note — Lead 1 class (c): 30 s is long for this message.**
- The 500 message is the short fixed text "Failed to export workout log" (`routes\workout_log.py:176`). #712 chose 30 s because the Excel message can name up to five rows (`export_deferred_proposals\PLANNING.md:65-70`); the app default is 3 s (`toast.js:253`).
- Keep 30 s only because the shared helper makes it free, and say so.

**10. Note — Lead 1 Design, citation fix.**
- `workout_plan.html:16` is "Export to Workout Log", which copies the plan into the log. It is not a file export; the Plan page's file export is the menu item at `:22`.
- The neutral-button point still stands through `_summary_panels.html:20`.

**11. Note — Lead 2 Callers: changing `exportSummary()` does nothing for the user.**
- Its URL is broken, so it can never reach its download lines (`APP_FLOW.md:856`). Leave it untouched.

**12. Note — wording.**
- Plan lines 119 and 264 present "about 2.6 s" as measured. The 20,000-row point was never measured (the points are 1k, 10k, 50k and 100k: `export_deferred_proposals\PLANNING.md:444-449`). Write "about 2.6 s, by interpolation".
- Plan line 458 says the spinner "hides when the download completes". It hides once the response body has been read, just before the browser saves the file.
- Leads 1–3 have no new evidence since #712. The trigger is the owner's request, which `OPEN_WORK_EXECUTION_PLAN.md:101` requires. The per-lead table should say so.

**13. Note, outside this plan — Clear Plan deletes log history without saying so.**
- The modal says only "This will remove all exercises and cannot be undone" (`d:\development\Hypertrophy-Toolbox-v3-main\templates\workout_plan.html:519-520`). The route also deletes every log row imported from the plan (`routes\workout_plan.py:300`).
- The startup auto-backup keeps a copy.
- Record it for an owner decision, for example in the OD-1 issue. Do not fix it here.

#### Checked and found correct
- **Product invariants:** nothing in `utils/` or `routes/` changes; no protected calculation module, schema, API response shape or terminology term is touched; nothing adds network calls, telemetry, accounts or sync. OD-1 only files a public tracking issue.
- **Lead 4 stays parked:** it is held behind its own Gate 0, which matches #712's "needs its own decision" (`export_deferred_proposals\PLANNING.md:1377-1378`).
- **Approval wording:** the plan states correctly that a relayed request is not Gate 1 approval.
- **Label "Export Log to Excel":** it matches the page's Title Case buttons, the "Log" short form used by "Clear Log", and Volume's "Export to Excel".
- **Placement:** between Import and Clear Log keeps the destructive action last. The neutral style respects the frame check's rule on primary buttons (`e2e\workout-log-frame.check.ts:917-918`). The success toast is worded so it cannot be confused with `exports.js:111`.
- **Failure classes (a)–(e):** they match the route (`routes\workout_log.py:163-176`) and the always-JSON error envelope (`utils\errors.py:91-141`). Treating `NOT_FOUND` as a warning follows `fetch-wrapper.js:8` and `exports.js:119`.
- **Lead 2 labelling:** the verification table (plan lines 233-240), Risk 5 and the migration note all call the change unverified on Safari.
- **Lead 3 spinner reuse:** the shared spinner is real and in live use (`fetch-wrapper.js:15-41,190-193,273-279`; `a11y.css:341-367`; `e2e\workout-plan.spec.ts:2046`). `exports.js` currently shows nothing on screen during the export.
- **Other cited lines that matched:** `exports.js` 26-30, 37-40, 48-53, 55-69, 88, 91, 144; `volume-splitter.js:935-942`; `toast.js` 253, 279-281, 294; `components.css` 2466-2520 and 4762-4766; `base.html:150-151`; `app.py:313`; `rep_range_integrity.py:67`; `routine-cascade.js:13-34,263-264` (31 characters at most); `routes\exports.py:108-109`; the `APP_FLOW`, `A11Y_EXCEPTIONS` X13/X17, `UI_SCENARIOS_GAP_ANALYSIS`, `OPEN_WORK_EXECUTION_PLAN:101` and `QUALITY_GATE` 13, 14, 52 citations; `e2e\error-handling.spec.ts:193-227`.

**Not verified:** the diff from `90f383c9` to `06ca4dcb`; Safari's actual behaviour; the real database's contents; the test counts and the 12-capture count (test-strategist's area).

**Overall verdict: blocking** — limited to Lead 1, finding 1. Leads 2–4 are sound with changes (findings 2–5).

---

## Response matrix

The manager proposed these dispositions; the owner confirms them at Gate 1. The product-manager
checked each one against the code and writes it here. One row differs from the manager's proposal,
and that row says so (R4). No finding is deferred.

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| A1 (blocking). Lead 1's "plan cleared, log kept" gap cannot arise: every path that empties the plan also deletes linked log rows; only detached rows (no plan link) survive | architecture-reviewer | accept | Verified: `routes/workout_plan.py:299-303`, the cascade at `utils/db_initializer.py:273`, and `utils/export_service.py:498` is the only `INSERT INTO workout_log` under `utils/` and `routes/`. Lead 1 is restated (convenience, one-sheet workbook, detached rows only), and its recommendation becomes "owner preference; default not selected" (OD-4). E2E case (1) runs with a populated plan. After Clear Plan, the runtime step expects the warning. A labelled pytest characterization covers a detached row with an empty plan. The `APP_FLOW.md:416-419` correction ships whatever is selected. |
| A2. Two #712 reopening conditions are not shown ("reopen only on an observed defect" for Safari; "reopen on real-use evidence" for the busy indicator) | architecture-reviewer | accept | Decision-records rows added. OD-3 is reworded as setting the Safari condition aside. New OD-5: approving Lead 3 sets aside "reopen on real-use evidence". |
| A3. Volume importing from `exports.js` loads it under a narrower mock and couples two feature modules | architecture-reviewer | accept | New leaf module `static/js/modules/blob-download.js` with no imports, used by `exports.js` and `volume-splitter.js`. A search for anything that enumerates module files found no pinned list (see Lead 2, "What a new module file touches"). The Vitest file count stays 15. |
| A4. A mocked `withLoadingIndicator` must run its task; factory-mock history leaks between cases | architecture-reviewer | accept (one design, with T4) | Partial mock with `importOriginal`, so the real `withLoadingIndicator` runs. The factory `vi.fn`s get `mockClear()` in `beforeEach`. |
| A5. Wrong `fixtures.ts` citation; selector form | architecture-reviewer | accept | Cite `e2e/fixtures.ts:195-197`; use `'[data-testid="export-log-btn"], #export-log-btn'`. |
| A6. Starter-generator `_gen<N>` copies; the 80 px sum counts a border the toast does not have | architecture-reviewer | accept | Lead 4 evidence notes the copies (`utils/plan_generator.py:1415`), still far from 80 characters. The sum is corrected to 74 px (no border: `border-0`, `templates/base.html:154`), still rounded to 80 and measured at implementation. |
| T1 (blocking). Replacing twelve PNGs reds `test_css_wp4_4_a_baseline_contracts.py` through the snapshot manifest | test-strategist | accept | Verified at `tests/test_css_wp4_4_a_baseline_contracts.py:618-639` and `docs/CSS_PHASE4_WP4_4_A_BASELINE.json:624`. PR B hand-edits `nameAndSizeSha256` for the two `visual.spec.ts-snapshots` folders with the test's own algorithm. It never runs `emit_baseline.py`, and the counts stay 66/15. The pytest targets are added. |
| T2. PR A gates miss `volume-progress` and the motion contract test | test-strategist | accept | Both added. The specs for `exports.js` are stated as chosen from its callers. |
| T3. PR B gates miss `smoke-navigation`, `learned-calibration` and four pytest files | test-strategist | accept | All added. |
| T4. Lead 3 Vitest cases could pass without the change | test-strategist | accept | Partial mock. Each case asserts `#global-loading-indicator.active` while a deferred fetch is pending, and its absence after every exit path. |
| T5. The re-entry guard must clear on every exit path; the unsettled first call leaks | test-strategist | accept, adjusted by R4 | Export All Tables: one case per exit path (six) proving the next call sends its request. Log button: one case per exit path (a–e) proving it is re-enabled with its label restored. The re-entry case settles its first call. |
| T6. Two PR A E2E edits pass on revert | test-strategist | accept | The phone export holds `/export_to_excel` and releases it with `route.continue()`: visible while held, then the download, then hidden. The held-request test also asserts hidden before the click. Web-first assertions only; no `waitForTimeout`. |
| T7. Volume and `exportSummary` revoke coverage | test-strategist | accept the Volume case; the `exportSummary` half is moot | One Volume Vitest case with fake timers. `exportSummary()` stays untouched (R11), so its half is dropped. With the leaf module, `volume-splitter.test.js` loads `blob-download.js`, not `exports.js`; full Vitest still runs. The Volume `throw` stays inside the `.then` chain (`e2e/volume-splitter.spec.ts:117`). |
| T8. The thumbnail compare comes too late | test-strategist | accept | The win32 `log-*` compare moves to step 1 and runs on the branch and on the base commit. A red on both is pre-existing and is reported. |
| T9. The step 2 stop rule can fire on #675; "green" is undefined | test-strategist | accept | Step 2 copies only the six named files. A differing `plan-desktop-light-simple` is recorded as #675 evidence; any other difference stops. Step 5 requires a clean first attempt (`e2e/visual-helpers.ts:47-49`). |
| T10. PR C gaps (Vitest, scroll-reset mutation, focus-ring citation, Stylelint placement, pytest after commit) | test-strategist | accept into Lead 4 | Recorded as conditions on Lead 4's Gate 0 and PR C. |
| T11. Wrong `fixtures.ts` citation | test-strategist | accept | As A5. |
| T12. The Summary download is covered by `summary-pages.spec.ts`; `exportSummary()` has no control | test-strategist | accept | Lead 2's table cites `e2e/summary-pages.spec.ts:644-658` (download) and `:661-673` (empty plan). |
| T13. The class (b) Vitest case cannot exercise `NOT_FOUND`; case (a) should assert no precheck | test-strategist | accept | The shared helper reads `payload.error.code === 'NOT_FOUND'` directly, not through the mocked `isHandledApiError`, so the Vitest case does cover the classification. The E2E empty-log case stays the real check. Case (a) asserts `api.get` was not called. |
| T14. Do not rename the existing empty-plan case | test-strategist | accept | Stated: assertions are added; no case is renamed. |
| T15. Local pytest needs `-p no:hypothesispytest`; the generator cannot run locally | test-strategist | accept with an update | The manager measured on 2026-12-03 at 22:19 that `import hypothesis` works again and that plain `pytest tests/test_exports.py` ran (90 passed, 1 skipped). Re-measure at implementation; the CI artifact stays the fallback for the inventory. |
| R1 (blocking). Same premise as A1; `APP_FLOW.md:416-419` already carries it | product-risk-reviewer | accept | As A1. The sentence was introduced by PR #780, on #712's product-risk finding F2 (`docs/export_deferred_proposals/PLANNING.md:842`). That closed record carries the same misreading at `:98-101`; it is noted here, not rewritten. |
| R2. No decision is checked against the owner's real data | product-risk-reviewer | owner permission needed (new OD-6) | OD-6 asks whether three aggregate counts may be taken from a byte-copy of the real database. The OD-2, OD-4 and OD-5 recommendations state what each count would change. Counting has not been done. |
| R3. Lead 4's worked case uses a phone shape; OD-2's recommendation outweighs the trigger | product-risk-reviewer | accept | OD-2 default: keep the recorded limitation. Gate 0 only if the owner asks for it. Its Section 0 would use a desktop-zoom shape (1280×720 at 400%) and decide keyboard scrolling. The evidence now records that at 400% zoom of a 1440×900 window even a typical-name toast is clipped. |
| R4. The Log page's own busy convention is ignored; no control answers a repeat click with a toast | product-risk-reviewer | accept, extended (**differs from the manager's proposal**) | On `/workout_log` the button disables itself, shows "Exporting...", and restores "Export Log to Excel" on every exit path. It shows no toast for a repeat click and uses no shared spinner, following Import (`workout-log.js:169-175`). **Extension:** the reviewer's evidence (no control answers a repeat with a toast; `exercises.js:16-20` ignores it silently) applies equally to Export All Tables. Its module-level guard therefore stays, but it is **silent**; the shared spinner already shows that work is in progress. The manager kept the guard without stating whether its toast stays. |
| R5. Lead 2 evidence overstated; no sources | product-risk-reviewer | accept | `README.md:56-57` is described as a one-line `# Linux/Mac` activation comment in the developers' setup. There is no source in this repository for the Safari report or the 40 s figure. OD-3 is neutral. The Safari rows in `UI_SCENARIOS_GAP_ANALYSIS.md:252,325` stay open as "mitigation shipped, unverified". |
| R6. The Log workbook differs from the Export All Tables sheet | product-risk-reviewer | accept | The new `APP_FLOW` row describes the columns and sort order (`utils/workout_log.py:90-117` vs `utils/export_service.py:329`). |
| R7. The empty-log copy matches only in toast type | product-risk-reviewer | accept | The server text is kept. The client-side alternative is offered under OD-4. |
| R8. The "always rendered" reason is wrong | product-risk-reviewer | accept | The reason is restated: consistency with Clear Log, which also shows on an empty log. |
| R9. 30 s is long for a short message | product-risk-reviewer | accept | 30 s is kept only because the shared failure helper makes it free, and the plan says so. |
| R10. `workout_plan.html:16` is not a file export | product-risk-reviewer | accept | Citation removed; the neutral-button point rests on `partials/_summary_panels.html:20`. |
| R11. Changing `exportSummary()` does nothing for the user | product-risk-reviewer | accept | `exportSummary()` is untouched. |
| R12. Wording: 2.6 s is interpolated; the spinner hides when the body is read; no new evidence since #712 | product-risk-reviewer | accept | All three corrected in Plan v2. |
| R13. Clear Plan deletes log history without saying so | product-risk-reviewer | accept as a recorded lead, not fixed here | Verified: the dialog says "This will remove all exercises and cannot be undone." (`templates/workout_plan.html:519-520`), and the route deletes linked log rows (`routes/workout_plan.py:300`). Recorded in Out of scope and in the OD-1 issue text as a separate owner decision. |

---

## Re-check of Plan v2 — 2026-12-03

The manager resumed the **same three reviewer agents** (same IDs as in Agent provenance:
`ad757b4824259bae2`, `a3f747754d9c7692f`, `a2f53a842e6ec56da`) to re-check Plan v2. All blockers are
resolved, and all three verdicts are now **sound with changes**. Their new findings were applied to
Plan v2 in one round. No further reviewer round follows; the manager checks these edits directly.

| Reviewer | Verdict |
|---|---|
| `architecture-reviewer` | sound with changes (N1, N2) |
| `test-strategist` | sound with changes (two should-fix items) |
| `product-risk-reviewer` | sound with changes (one new finding; two partly written-in rows; opening-block items) |

**New findings and where they landed.** All are accepted.

| Finding | Reviewer | Disposition | Where it landed in Plan v2 |
|---|---|---|---|
| N1. PR B's APP_FLOW edits omit `:414-419`, leaving two sentences false once the button ships | architecture-reviewer | accept | Lead 1 → Docs (`:414-419` rewritten for the shipped button) and Artifacts (v2), PR B `APP_FLOW.md` row |
| N2. The focus return can pull focus out of a logged-value editor, and leaving that editor saves a half-typed value | architecture-reviewer | accept | Lead 1 → Design: focus returns only when `document.activeElement` is `document.body` |
| Item 1. Visual step 1 has no rule for a win32-only `log-*` red; step 4's reasoning relied on step 2, which checks Linux only | test-strategist | accept | Visual re-baseline steps 1 and 4 |
| Item 2. The focus return has no test | test-strategist | accept | Lead 1 → Tests, E2E case (1): keyboard activation and `toBeFocused()` after the success toast |
| New finding. Same focus problem as N2 | product-risk-reviewer | accept | As N2 |
| R7, partly written in. The OD-4 block does not show the empty-log wordings | product-risk-reviewer | accept | OD-4, "What you would approve" |
| R13, partly written in. OD-1's "If no" fallback was untrue when no lead ships | product-risk-reviewer | accept | APP_FLOW correction (now also edits `OPEN_WORK_EXECUTION_PLAN.md:101`); Artifacts (v2), PR A row |
| Preamble. "Wrongly says" overstates; the APP_FLOW sentence is incomplete | product-risk-reviewer | accept | Opening paragraph of "What the owner is asked to decide" |
| OD-4 is not answerable from the block alone | product-risk-reviewer | accept | OD-4: placement, busy state and both empty-log wordings |
| OD-5 omits the repeat-click change and presents 12.7 s without context | product-risk-reviewer | accept | OD-5: the ten-year estimate, 12.7 s as a stress point, and repeat clicks silently ignored |
| OD-6 "never opened" needs precision | product-risk-reviewer | accept | OD-6: never opened by SQLite; copied with the app stopped, and why |

*The reports below are verbatim, copied from
`artifacts/export_followups/reviews/{architecture-reviewer,test-strategist,product-risk-reviewer}-recheck.md`.
Only heading levels are lowered. Line numbers in them refer to Plan v2 before this round of fixes.*

### architecture-reviewer re-check (agent `ad757b4824259bae2`)

Re-check of Plan v2 (`d:\development\Hypertrophy-Toolbox-v3-main\docs\export_followups\PLANNING.md`), read-only. Finding 1 is resolved, findings 2–6 all carried into Plan v2, and the revision added two small new problems: one in my charter, one outside it.

**1. Finding 1: resolved.**
- **Lead 1's value:** restated as convenience, a one-sheet workbook, and detached rows only, with "makes no logged data newly reachable" stated outright (Plan v2 lines 1166-1173).
- **OD-4:** re-posed as owner preference, defaulting to not built (978-989).
- **E2E case (1):** now uses a populated plan (1223-1224). A pytest case covers a detached row with an empty plan, labelled as characterizing current behaviour (1219-1221).
- **PR B runtime check:** after Clear Plan it now expects the warning (1373-1374).
- **APP_FLOW correction:** the new wording matches the code. Clearing the plan or deleting a plan row deletes linked log rows (`routes/workout_plan.py:300`, `utils/workout_plan_service.py:38-40`), and only detached rows can sit beside an empty plan (1050-1058).

**2. Findings 2–6 (A2–A6): all resolved.** Each was accepted in the matrix and is actually written into Plan v2:
- **A2:** two decision-record rows (1046-1047), OD-3 reworded (974), new OD-5 (990-995).
- **A3:** the leaf module (1124-1129), and the Volume `throw` stays where the allowlist pins it (1132-1134).
- **A4:** the partial mock using `importOriginal` and `mockClear()` (1085-1088). The real `fetch-wrapper.js` then picks up the test's mocked `toast.js`, which is correct.
- **A5:** citation and selector form fixed (1198-1199).
- **A6:** both Lead 4 corrections (1272-1275).

**3. Items introduced by the revision.**
- **`blob-download.js` leaf module: no issue.**
  - It has no imports, so `volume-splitter.test.js` no longer loads `exports.js`.
  - The repo-wide `static/js` scans only look for patterns `saveBlob` won't contain (`test_css_cascade_contracts.py:916-924,1009-1021`; `css_motion_contract.cjs:515,570`).
  - The `fa-spin` owner check pins hooks in named files; it is not a list of every user (`css_motion_contract.cjs:549-563`).
  - Packaging takes `git ls-files` (`scripts/stage_package_assets.py:35-48`), so the file only needs committing.
- **Silent re-entry guard: no issue.** It matches the `exercises.js:16-20` precedent, and the six exit paths clear it in `finally`.
- **Shared failure helper reading `payload.error.code`: no issue.**
  - `/export_to_excel` only ever returns `EXPORT_FAILED` (`routes/exports.py:89-93`), so Excel's toasts are unchanged.
  - `/export_workout_log` returns `NOT_FOUND` or `INTERNAL_ERROR`, always as the JSON envelope (`utils/errors.py:115-141`).
  - Bodies that aren't JSON or carry no code still fall through to the fixed text.

**New findings**

- **N1 (should-fix, in charter; PR B docs, Plan v2 lines 1258-1260 and Artifacts row 1311).**
  - **Problem:** PR B's APP_FLOW edits cover only `:399-407` and `:858`. Plan v1 also updated `:414-419`, and v2 dropped that.
  - **Wrong result:** if PR B ships, two sentences become false:
    - `APP_FLOW.md:414-416` says no control is bound to `GET /export_workout_log`.
    - The new correction says "No control exports those while the plan is empty", but the new button does.
  - **Fix:** add `APP_FLOW.md:414-419` to PR B's docs and Artifacts row, rewritten for the shipped button.
- **N2 (should-fix, product behaviour rather than architecture; Lead 1 design, line 1190).**
  - **Problem:** "If focus left the button while it was disabled, focus returns to it" also fires when the user has deliberately moved into a logged-value editor during the export.
  - **Wrong result:** pulling focus away blurs the editor, and blur saves whatever has been typed so far (`APP_FLOW.md:402`).
  - **Fix:** return focus only when `document.activeElement` is `document.body`, i.e. focus was dropped because the button was disabled.

**Verdict: sound with changes** (N1, N2).

### test-strategist re-check (agent `a3f747754d9c7692f`)

#### Re-check of Plan v2 (`d:\development\Hypertrophy-Toolbox-v3-main\docs\export_followups\PLANNING.md`)

**Verdict: sound with changes.** Finding 1 is resolved, findings 2-15 all made it into Plan v2, and the revision adds no blocking gap. Two small should-fix items are listed under question 3.

##### 1. Finding 1 (snapshot manifest): resolved

- **Artifact list:** PR B now lists `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`, "Two `nameAndSizeSha256` hand edits" (line 1309).
- **Hand-edit step:** Visual step 4 (lines 1246-1253) gives the test's own algorithm with the right citation (`tests\test_css_wp4_4_a_baseline_contracts.py:628-639`). It names both precedents, forbids `emit_baseline.py`, and keeps the counts at 66/15.
- **Pytest targets:** PR B's gates (line 1343) include `test_css_wp4_4_a_baseline_contracts.py` and `test_visual_capture_contracts.py`.

##### 2. Findings 2-15 (matrix rows T2-T15): all carried into Plan v2

Every row is dispositioned, and each accepted action appears in the Plan v2 text:

| Row | Where it is in Plan v2 (line numbers) |
|---|---|
| T2 | 1338-1339, 1343-1344 |
| T3 | 1343-1344 |
| T4 | 1085-1092 |
| T5 | 1079-1081, 1091-1094, 1214-1217 |
| T6 | 1099-1104 |
| T7 | 1132-1135, 1159-1161 |
| T8 | 1232-1233 |
| T9 | 1236-1240, 1254-1256 |
| T10 | 1281-1291 |
| T11 | 1198-1199 |
| T12 | 1153; the ranges `summary-pages.spec.ts:644-658` and `:661-673` are correct |
| T13 | 1194-1196, 1216-1218 |
| T14 | 1095-1096 |
| T15 | 1351-1353 |

I found no row that was accepted but left out of Plan v2.

Both stated adjustments are sound:
- **Finding 7, `exportSummary` half:** moot, because `exportSummary()` is untouched (line 1135).
- **Finding 5, Log button:** now covered by the disabled-button design. Case (a) asserts the button is disabled and reads "Exporting..." while the fetch is pending, so it would fail if the disabling were missing. The per-class (a)-(e) cases check it is re-enabled with its label.

##### 3. Did the revision open a new gap?

**No gap found in these four areas:**
- **Partial mock:** Sound. The real module's `toast.js` import resolves to the existing mock, `mockClear()` keeps the factory mocks' implementations, and the "active while pending" case would fail on revert.
  - The six exit-path cases and "never active" on the empty-plan path pass on revert. They only guard against a stuck guard or indicator, which is acceptable because the pending and re-entry cases are the ones that tell the change apart.
- **`blob-download.js`, tested through its callers:** Sound.
  - The two scans at `tests\test_css_cascade_contracts.py:916-924,1009-1021` look only for a `dark-mode` class and `#filter-btn`.
  - `REQUIRED_ASSETS` in `tests\test_packaging_contract.py:14-34` is a must-include list, not an exact set.
  - The Vitest file count stays 15.
  - The Volume and Excel fake-timer cases pin the module's behaviour.
- **Silent re-entry guard:** The Vitest "second call sends no request and no toast" case would fail on revert, and no existing E2E expects a toast on a repeat click.
- **Per-PR gates table:** Matches the union, plus `test_workout_log_routes.py`.

**Two new should-fix items (neither blocks):**

1. **Visual step 1 has no rule for a red `log-*` thumbnail on win32 only.**
   - The plan says a red on both branch and base is pre-existing. Step 4 says the thumbnail digests stay untouched because "step 2 would have stopped" a moved `log-*`, but step 2 only checks Linux.
   - Without a rule, a win32 thumbnail that moves on the branch either gets re-baselined outside the twelve signed-off files or stays stale. Win32 thumbnails have no CI path, so nothing would catch it.
   - **Fix:** add "a red on the branch only stops the work, as in step 2."

2. **Focus return on the Log button has no test.**
   - Line 1190 specifies that focus returns to the button if it left while the button was disabled, but nothing checks it. Import, the precedent, reloads instead and never restores focus (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\workout-log.js:167-194`).
   - If the restore is missing or wrong, keyboard focus lands on `<body>` after every export and no test fails. jsdom can't observe this.
   - **Fix:** in E2E case (1), activate the button with the keyboard and assert `toBeFocused()` after the success toast.

### product-risk-reviewer re-check (agent `a2f53a842e6ec56da`)

**Verdict: sound with changes.** Finding 1 is resolved. Findings 2–13 are all dispositioned and carried into Plan v2, but two are only partly written in, and three opening-block items need a line each. I re-read lines 906–1460 of `d:\development\Hypertrophy-Toolbox-v3-main\docs\export_followups\PLANNING.md`, read-only.

**1. Finding 1: resolved.**
- **Value:** Lead 1 is restated as convenience; the empty-plan case now covers detached rows only (lines 1166-1173).
- **OD-4:** reads "your preference; default not built". That is honest.
- **PR B tests:** e2e case (1) now runs with a populated plan (line 1223). The runtime check expects the warning after Clear Plan (1373-1374). The detached-row pytest is labelled a characterization (1219-1221).
- **APP_FLOW correction:** the replacement text at 1054-1058 matches the code. It ships in PR A, or as a docs-only PR if both leads are declined (1060-1061, 1328-1329).
- Every leftover old wording (guard toast, "after clearing the saved plan", "macOS manual setup") sits in Plan v1 or the reviewer sections, not in Plan v2.

**2. Findings 2–13 (R1–R13): all dispositioned; two only partly written in.**
- R2 is OD-6, with what each count would change (1418-1430). R3, R4 including the silent Export All Tables guard, R5, R6, R8, R9, R10, R11 and R12 are all written in.
- **R7, partly written in:** the client-side empty-log wording appears only in class (b) (1206). The OD-4 block asks the owner to approve "the empty-log wording" without showing either option. See item 3.
- **R13, partly written in:** OD-1's "If no" (963-964) says the Clear Plan question is recorded in `OPEN_WORK_EXECUTION_PLAN.md`. But that file is edited only when Lead 2 or Lead 3 ships (Artifacts row 1305). If OD-1, OD-3 and OD-5 are all no, nothing is written there. Fix: put the `OPEN_WORK_EXECUTION_PLAN.md:101` line in the always-shipping correction.

**New finding (should-fix, wrong result).** Lead 1 Design, line 1189-1190: "If focus left the button while it was disabled, focus returns to it."
- Read literally, this pulls focus away from a logged-value field the user started editing during the export.
- Leaving that field saves the half-typed value (`d:\development\Hypertrophy-Toolbox-v3-main\docs\product\APP_FLOW.md:402`).
- Fix: return focus only if it fell to `document.body` or nowhere because the button was disabled.

**3. Opening block, as the owner sees it.**
- **Preamble — not quite honest.** It says APP_FLOW "wrongly says an empty plan can sit beside a non-empty log". That state can occur, for detached rows, and the plan's own line 1048 calls the text "Incomplete". Reword to "incomplete: it omits that clearing the plan also deletes the imported log rows".
- **OD-1 — answerable and honest**, apart from the fallback destination named under R13.
- **OD-2 — answerable and honest.**
- **OD-3 — answerable and honest.** It is neutral, and it names the #712 condition it sets aside.
- **OD-4 — not fully answerable.** The owner is asked to approve "label, placement and empty-log wording". Neither the placement (between Import and Clear Log, always shown), the busy state ("Exporting...") nor the two empty-log wordings are in the block. Add one line with them.
- **OD-5 — not fully answerable.** Approving it also makes a repeat click silently ignored; today a second click downloads a second file. The block does not say this. It also gives "20,000 rows" without saying that is #712's ten-year estimate, so 12.7 s at 100,000 rows can read as a realistic wait.
- **OD-6 — answerable and honest.** One precision: "the live file is never opened" should read "never opened by SQLite; copied with the app stopped". Copying while the app writes can give wrong counts, though it cannot harm the live file.

---

## Plan v2

### What the owner is asked to decide

Each answer is independent. OD-6 can be answered first, because its counts inform OD-2, OD-4 and
OD-5. One correction ships whatever is decided. `docs/product/APP_FLOW.md:416-419` is incomplete: it
omits that clearing the plan also deletes the log rows imported from it. That sentence will be
corrected.

- **OD-1. File one public GitHub issue for this work?**
  - **Recommendation:** yes, if at least one lead is selected, filed before the first PR.
  - **What it holds:** the selected leads, plus a separate question for you about Clear Plan. Clear
    Plan deletes the workout log rows imported from the plan, and its dialog does not say so.
  - **If no:** the work references closed #712 and this plan. The Clear Plan question is recorded
    only here and in `docs/OPEN_WORK_EXECUTION_PLAN.md:101`. That edit is part of the correction
    that always ships.
- **OD-2. Fix the error toast that runs off the top of a narrow or heavily zoomed window (Lead 4)?**
  - **What it costs:** the fix touches shared CSS, which counts as Large work. It would need its own
    requirements gate (Gate 0) before a separate PR.
  - **Recommendation:** no; keep the recorded limitation. The long toast appears only when the plan
    holds old invalid rows (rows the current app refuses to write), and only in a window narrower or
    more zoomed than normal desktop use. If OD-6 finds such rows and you do use such a window,
    reconsider.
  - **If yes:** a Section 0 is written for your Gate 0, then PR C.
- **OD-3. Delay releasing each download's temporary URL by 40 seconds (Lead 2)?**
  - **What it sets aside:** #712's condition "reopen only on an observed defect".
  - **Recommendation:** neutral. It brings no benefit to your Windows/Chromium use and cannot be
    verified on Safari. It is cheap insurance for a Mac user running from source.
  - **If no:** that commit is dropped from PR A and nothing else changes.
- **OD-4. Add an "Export Log to Excel" button to the Workout Log page (Lead 1)?**
  - **What it gives:** the log alone, from the page that shows it, as a one-sheet workbook (6.7 s
    against 12.7 s at 100,000 rows).
  - **What it costs:** it changes twelve screenshots, which you review by eye, plus a manifest edit
    and a Linux CI run. It is the most expensive of the four.
  - **What it does not do:** it makes no logged data newly reachable. Export All Tables already
    includes every log row while the plan has exercises. An empty plan leaves only old rows that
    have no plan link.
  - **Recommendation:** your preference. With no preference, the default is not to build it. If
    OD-6 finds log rows without a plan link, that is a small reason for yes.
  - **What you would approve:**
    - The button sits between Import and Clear Log and is always shown.
    - While it works, it is disabled and reads "Exporting...".
    - On an empty log it shows a warning. Choose either the server's words, "No workout logs found to
      export", or the app's own style, "No exercises to export. Import your workout plan first."
  - **If yes:** PR B as specified below.
  - **If no:** no PR B. The route stays without a control, and the `APP_FLOW` correction still ships.
- **OD-5. Show the loading spinner while Export All Tables runs (Lead 3)?**
  - **What it sets aside:** #712's condition "reopen on real-use evidence".
  - **Recommendation:** yes. The export takes time in proportion to the log.
    - #712 estimated about 20,000 log rows after ten years of logging. That gives about 2.6 s, by
      interpolation from the measured points.
    - The 12.7 s measured at 100,000 rows is a stress point, not a realistic wait.
    - OD-6's third count gives today's wait.
    - The change is small and moves no screenshot.
  - **It also changes repeat clicks:** a second click during an export is silently ignored. Today a
    second click starts a second download.
  - **If no:** that commit is dropped from PR A.
- **OD-6. May three counts be taken from a copy of your real database?**
  - **What is done:** byte-copy the database file you use (`data/database.db` in the source checkout,
    unless you name the packaged build's file) into a scratch folder. Count on the copy only:
    - plan rows with an invalid rep range;
    - log rows with no plan link;
    - all log rows.
    Only the three numbers are reported.
  - **How the live file is protected:** it is never opened by SQLite, and it is copied while the app
    is stopped. A copy taken in the middle of a write could give wrong counts, though it cannot harm
    the live file.
  - **Recommendation:** yes.
  - **If no:** OD-2, OD-4 and OD-5 are decided on the defaults above.

### Base and status

- Plan v1 was written against `90f383c9`. The reviews ran against `06ca4dcb` (#782). The manager
  reports that `main` has moved by one more commit since.
- The lines Plan v2 relies on were re-read on the working tree at `06ca4dcb`. Every cited line is
  re-checked at implementation.
- Leads 1–3 have no new evidence since #712. They are planned because the owner asked, and
  `OPEN_WORK_EXECUTION_PLAN.md:101` requires a new owner decision for each.

**Goal**: Correct the `APP_FLOW` description of the empty-plan case. Then, as the owner selects:
- slow Excel exports show that work is in progress;
- blob downloads release their URL 40 s after the click;
- the Workout Log page gets its own export button;
- the tall error toast is fixed, after its own Gate 0.

**Scope**
- **In**
  - The `APP_FLOW.md:416-419` correction (always).
  - Lead 3 (OD-5) and Lead 2 (OD-3) in PR A.
  - Lead 1 (OD-4) in PR B.
  - Lead 4 (OD-2) in PR C, after its own Gate 0.
  - Documentation truth fixes for whatever ships.
- **Out**
  - Relaxing the #754 empty-plan precheck. With current data an empty plan means an empty log,
    apart from detached rows, so the precheck withholds nothing else.
  - Clear Plan's silent deletion of linked log rows (R13). It is not fixed here. It is recorded for a
    separate owner decision in `OPEN_WORK_EXECUTION_PLAN.md:101` (always) and in the OD-1 issue (if
    filed).
  - `exportSummary()` (unchanged; its URL is broken, `APP_FLOW.md:856`).
  - A button-local busy state on the Summary pages' "Export workout data". It shares
    `exportToExcel()` with the Plan menu item, so it gets the shared spinner.
  - Rewriting the closed #712 record. It carries the same misreading at
    `docs/export_deferred_proposals/PLANNING.md:98-101`; this plan notes it.
  - Unchanged from v1: no route, `utils/` or response-shape change; no WebKit or Firefox testing
    (ADR-004); no Volume busy state; no server-side message shortening; the integrated-review
    control list.

### Decision records (additions to Plan v1's table)

| Record | What it says | Effect |
|---|---|---|
| #712 on AUD-0874 (`docs/export_deferred_proposals/PLANNING.md:59,929,1294-1296`; `UI_SCENARIOS_GAP_ANALYSIS.md:325`), and its out-of-scope list (`:1252`, "deferring `revokeObjectURL`") | Safari blob handling: "Reopen on an observed defect." | No defect has been observed. Lead 2 needs the owner to set this aside (OD-3). |
| #712 on AUD-1229 (`:1302-1303`) | Busy indicator: "reopen on real-use evidence." | No real-use evidence exists. Lead 3 needs the owner to set this aside (OD-5). |
| `APP_FLOW.md:416-419`, added by PR #780 on #712's product-risk finding F2 (`export_deferred_proposals/PLANNING.md:842`) | "with an empty saved plan no control exports the log" | Incomplete. Clearing or deleting plan rows deletes linked log rows (`routes/workout_plan.py:299-303`; cascade `utils/db_initializer.py:273`), and import always links (`utils/export_service.py:498-535`). Only detached rows (no plan link; old rows the startup backfill could not match, `utils/db_initializer.py:279-286`) can sit beside an empty plan. Corrected. |

### APP_FLOW correction (ships whatever is selected)

Replace the last two sentences of `APP_FLOW.md:416-419` with words to this effect:

> The log is also a sheet in Export All Tables, which refuses when the saved plan is empty. Clearing
> the plan, or deleting a plan row, also deletes the log rows imported from it, so an empty saved
> plan leaves only detached log rows: older rows with no plan link that the startup backfill could
> not match. No control exports those while the plan is empty. Opening `/export_workout_log`
> directly in the browser still downloads them.

The same correction also edits `docs/OPEN_WORK_EXECUTION_PLAN.md:101`. That edit points to this plan
and records the Clear Plan question as a separate owner decision: Clear Plan also deletes the log
rows imported from the plan (`routes/workout_plan.py:300`), and its dialog does not say so
(`templates/workout_plan.html:519-520`). This keeps OD-1's "If no" fallback true whatever else is
selected.

It ships in PR A. If OD-3 and OD-5 are both no, it ships as a docs-only PR (product docs: no tests,
`QUALITY_GATE.md:57`).

### Lead 3 — busy indicator for Export All Tables (PR A, commit 1, if OD-5 = yes)

**Design.**
- `static/js/modules/fetch-wrapper.js`. Add the exported `withLoadingIndicator(task)`. It increments
  `activeRequests`, calls `updateLoadingIndicator()`, awaits `task()`, and decrements and updates in
  `finally` (mirroring `:190-193,273-279`). The rest of the module is unchanged, including the markup
  pinned by `tests/css_motion_contract.cjs:556`.
- `static/js/modules/exports.js`, `exportToExcel()`:
  - A module-level guard is set on entry and cleared in `finally`. A call made while it is set
    returns at once, **silently**: no request and no toast, as `exercises.js:16-20` does. The
    spinner already shows that work is in progress.
  - After the unchanged precheck and empty-plan warning (`:37-40`), the raw fetch and the body read
    (`response.blob()`, or `response.json()` on failure) run inside `withLoadingIndicator`.
  - The transport stays raw fetch (WP3.5), and the precheck keeps `showLoading: false`.
- No new copy.
- The spinner hides once the response body has been read, just before the browser saves the file.
- On every exit path the spinner hides and the guard clears. There are six exit paths: success,
  empty-plan warning, failed precheck, JSON error envelope, a non-JSON body or one with no message,
  and network rejection. The toasts are unchanged (`exports.js:55-69,94-98`).

**Tests.**
- `static/js/modules/__tests__/exports.test.js`
  - **Mock.** Replace the full mock (`:6-10`) with a partial one:
    `vi.mock('../fetch-wrapper.js', async (importOriginal) => ({ ...(await importOriginal()), api: { get: vi.fn(), post: vi.fn() }, isHandledApiError: vi.fn(() => false), logApiError: vi.fn() }))`.
    The real `withLoadingIndicator` then runs (the real module imports the mocked `toast.js`). Add
    `mockClear()` for the factory mocks in `beforeEach`.
  - **New case:** `#global-loading-indicator` has `.active` while a deferred workbook fetch is
    pending, and loses it when the fetch settles.
  - **New case, parametrised over the six exit paths:** the indicator is not active afterwards, and
    a following call sends its request.
  - **New case:** a second call while the first is pending sends no request and shows no toast. The
    first call is then settled inside the case.
  - **Existing cases:** the empty-plan case (`:67-82`) gains "the indicator was never active", and
    nothing is renamed (`QUALITY_GATE.md:80`).
- `static/js/modules/__tests__/fetch-wrapper.test.js`: one case. The indicator is active while the
  task runs and inactive after it resolves and after it rejects.
- `e2e/error-handling.spec.ts:193-227`: assert the indicator is hidden before the click, visible
  while the request is held, and hidden after release. This edits an existing test; no test is
  added.
- `e2e/workout-plan.spec.ts:1821-1838`: hold `/export_to_excel` and release it with
  `route.continue()`. Assert visible while held, then the download, then hidden. Web-first
  assertions only; no `waitForTimeout`.

### Lead 2 — release the download URL after 40 s (PR A, commit 2, if OD-3 = yes)

**Evidence, restated (R5).**
- The three live blob downloads revoke in the same task as the click (`exports.js:88,91`;
  `volume-splitter.js:940-941`).
- The only way Safari reaches the app is a developer running it from source on a Mac. That rests on
  one line, the `# Linux/Mac` activation comment in the manual setup (`README.md:56-57`). The
  one-click and packaged routes are Windows-only (`README.md:7-38`), and both entry points bind to
  localhost (`app.py:313`; `app_launcher.py:96`).
- **Sources:**
  - This repository holds no source for the report that Safari cancels a download whose URL is
    revoked this early.
  - The 40 s figure is understood to be FileSaver.js's revoke delay; that was not verified for this
    plan.
  - #712's reasons for declining still hold: no observed defect, no Safari host, no way to verify
    (`export_deferred_proposals/PLANNING.md:929`).

**Design.**
- **New module.** `static/js/modules/blob-download.js` has no imports. It exports
  `BLOB_URL_REVOKE_DELAY_MS = 40_000` and `saveBlob(blob, filename)`, which:
  - creates the URL;
  - adds a hidden anchor, clicks it and removes it at once;
  - schedules `URL.revokeObjectURL(url)` after the delay.
  A comment states that the delay defends against an unverified, unsourced Safari report.
- **Callers.**
  - `exportToExcel()` (`exports.js:78-92`).
  - Volume `exportToExcel()` (`volume-splitter.js:934-943`). Its copy, its console text and its
    `throw` inside the `.then` chain stay exactly as they are, because
    `e2e/volume-splitter.spec.ts:116-118` pins a single stack frame.
  - Not changed: `exportSummary()`.
- **What a new module file touches** (searched across `tests/`, `scripts/`, `vitest.config.js` and
  CI). Nothing in this list is pinned to a module list, so nothing reds.
  - Every `static/js/**/*.js` is scanned for forbidden patterns by
    `tests/test_css_cascade_contracts.py:916-924,1009-1021`.
  - Vitest coverage counts it (`vitest.config.js:41-48`, report-only, no thresholds).
  - Packaging takes tracked files from `git ls-files`, so the file must be committed
    (`scripts/stage_package_assets.py:1-56`).
  - A bare ES import revalidates under the static cache policy (`tests/test_static_cache_policy.py:9-18`).
  - The test inventory counts only `*.test.js` files and fails only if a module throws on import
    (`QUALITY_GATE.md:80`).
  - Optional: a line in the `static/js/CLAUDE.md` key-files table.

**What can and cannot be verified.**

| Claim | Verifiable? | How |
|---|---|---|
| No synchronous revoke; one revoke 40 s later with the same URL; the anchor removed at once | Yes | Vitest with fake timers, through `exportToExcel()` (`exports.test.js`) and through the Volume button (`volume-splitter.test.js`) |
| Chromium still downloads from the Plan menu, both Summary pages and Volume | Yes | `e2e/workout-plan.spec.ts:1821-1838`; `e2e/summary-pages.spec.ts:644-658` (empty plan `:661-673`); `e2e/volume-splitter.spec.ts:97-108,152-154`; `e2e/empty-states.spec.ts:308-317` |
| Safari now completes a download it used to cancel | **No** | No Safari host and no observed defect; ADR-004 keeps WebKit out of the suite |
| 40 s is long enough on Safari | **No** | A conventional figure, not a measurement |

**Tests.**
- `exports.test.js`: one case using fake timers. Restore real timers afterwards.
- `volume-splitter.test.js`: one case. Add `#export-to-excel-btn` to the fixture (it is bound at
  `volume-splitter.js:103-105`), spy on `fetch`, click, and use fake timers to assert no synchronous
  revoke and one revoke after 40,000 ms.
- Full Vitest run.

### Lead 1 — "Export Log to Excel" on the Workout Log page (PR B, only if OD-4 = yes)

**Value and cost, side by side.**

| Value | Cost |
|---|---|
| Exports the log alone, from the page that shows it. Today the log goes out only inside Export All Tables (Plan's More menu, or "Export workout data" on a Summary page). | Twelve screenshots replaced, and the owner reviews twelve before/after pairs by eye |
| A one-sheet workbook: 6.7 s against 12.7 s at 100,000 rows (`export_deferred_proposals/PLANNING.md:444-449`). Different columns: no `workout_plan_id`; adds `youtube_video_id` and `media_path`; sorted by routine, then exercise; no row cap (`utils/workout_log.py:90-117` vs `utils/export_service.py:329`). | Hand edit of the snapshot manifest; a Linux CI dispatch for generate and another for compare |
| The only control for detached rows while the plan is empty. Relevant only if such rows exist (OD-6, second count). | Thirteen Chromium specs, five pytest files, Vitest and inventory churn |
| — | It makes no logged data newly reachable: Export All Tables includes every log row while the plan has exercises (`utils/export_service.py:329`) |
**Design.**
- `templates/workout_log.html:21-26`. Add the button between Import (`:22-23`) and Clear Log
  (`:24-25`), so that the destructive action stays last:
  `<button id="export-log-btn" data-testid="export-log-btn" class="ui-btn" type="button" onclick="exportWorkoutLog(this)">Export Log to Excel</button>`.
  - It uses the neutral variant, like the Summary export button (`partials/_summary_panels.html:20`).
    The frame check allows no other primary button (`e2e/workout-log-frame.check.ts:917-921`).
  - It has no `aria-label`.
  - It is always shown, for consistency with Clear Log, which also shows on an empty log (R8).
  - No CSS change.
- `static/js/modules/exports.js`. Add the exported `exportWorkoutLog(button)`; the template passes
  `this`, or the function finds `#export-log-btn`. It:
  - follows the Log page's convention (`workout-log.js:169-175`): it disables the button and sets its
    text to "Exporting...". A click on a disabled button does nothing, so it needs no guard and no
    toast;
  - uses a raw fetch with no shared spinner (Import also passes `showLoading: false`);
  - restores "Export Log to Excel" and re-enables the button in `finally`, on every exit path;
  - returns focus to the button **only if `document.activeElement` is `document.body`**, which is
    where focus lands when disabling the button drops it. Focus is never pulled out of a field the
    user moved into during the export: leaving a logged-value editor saves what was typed
    (`APP_FLOW.md:402`);
  - takes the filename from `Content-Disposition`, falling back to `workout_log.xlsx`;
  - downloads through `saveBlob` if Lead 2 shipped; otherwise through the same inline pattern as
    `exportToExcel()`.
  The failure branch of `exportToExcel()` (`exports.js:55-69`) moves into a private helper that both
  functions share. It decides the severity from `payload.error.code` directly (`NOT_FOUND` →
  warning), and the Excel calls stay exactly as pinned (`exports.test.js:118-182`).
- `static/js/app.js:7,37-39`. Import the function and assign `window.exportWorkoutLog`.
- `e2e/fixtures.ts:195-197`. Add
  `EXPORT_LOG_BTN: '[data-testid="export-log-btn"], #export-log-btn'`.

**Copy and behaviour on failure.**

| Class | Trigger | Result |
|---|---|---|
| (a) Success | 200 with a workbook | Downloads `workout_log_<YYYYMMDD_HHMMSS>.xlsx`; success toast "Successfully exported the workout log to Excel" |
| (b) Empty log | 404 `NOT_FOUND` | **Warning** toast with the server text "No workout logs found to export"; no download. Under OD-4 the owner may prefer client-side wording such as "No exercises to export. Import your workout plan first." (R7) |
| (c) Server failure | 500 with a JSON message | Error toast with "Failed to export workout log" plus "(Request ID: …)", 30 s. The duration is kept only because the shared helper makes it free (R9). |
| (d) Non-JSON body, or JSON with no message | | Error toast "Failed to export workout log" |
| (e) Network rejection | `fetch` rejects | Same as (d) |
| Repeat click while running | Button disabled | Nothing happens |

**Tests.**
- `exports.test.js`:
  - one case per class (a)–(e). Each asserts the toast and that the button is re-enabled with the
    exact label "Export Log to Excel";
  - case (a) also asserts that `api.get` was not called (no precheck) and that the button was
    disabled and read "Exporting..." while the fetch was pending;
  - case (b) covers the `NOT_FOUND` severity through `payload.error.code`.
- `tests/test_workout_log_routes.py`: one case, labelled a **characterization of existing route
  behaviour** that passes without this change. A detached log row (`workout_plan_id` NULL) with an
  empty `user_selection` exports with 200.
- `e2e/workout-log.spec.ts`:
  - **(1)** with a **populated plan** and imported log rows, the button is **activated with the
    keyboard** (focus it, press Enter). It downloads a file matching
    `^workout_log_\d{8}_\d{6}\.xlsx$` whose bytes start `504b0304` and shows the success toast. After
    the toast, the button reads "Export Log to Excel" and `toBeFocused()` holds. jsdom cannot observe
    focus loss from a disabled button, so this E2E case is the only check on the focus rule;
  - **(2)** with an empty log, the warning toast with `bg-warning` and no download event;
  - extend "page loads with correct structure" (`:475-495`) with the button and its text.

**Visual re-baseline (corrected by T1, T8 and T9).**
1. **Before writing any capture**, on the development host with `PW_VISUAL_SEED=1`:
   - Run the win32 compare for `visual baseline: workout-log`. The six captures are expected to fail.
     Copy their actual, expected and diff images to `artifacts/export_followups/visual/win32/`.
   - Run the win32 `log-*` thumbnail compare on the branch **and on the base commit**.
     - A red on both is pre-existing: report it, and do not attribute it to this change.
     - A red on the branch only stops the work and is reported, as in step 2. No CI job compares the
       win32 thumbnails, so this is the only point where a moved one is caught.
2. **Linux.**
   - Dispatch `gh workflow run deep-gate-visual.yml --ref <branch> -f visual_mode=generate`.
   - From `visual-baselines-linux`, copy **only** the six `workout-log-*` PNGs (with the committed
     versions beside them) to `artifacts/export_followups/visual/linux/`.
   - Check the rest of the artifact. A differing `plan-desktop-light-simple` is recorded as #675
     evidence and does not stop PR B. Any other difference, including a `log-*` capture, stops the
     work and is reported.
3. **Owner by-eye review** of the twelve pairs. The owner gives sign-off in the PR conversation,
   naming the twelve files.
4. **After sign-off:**
   - Write the six win32 PNGs with the same `-g` filter and `--update-snapshots`, and commit them with
     the six Linux PNGs.
   - Hand-edit `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`, `snapshotManifest` → `nameAndSizeSha256`,
     for `win32/visual.spec.ts-snapshots` and `linux/visual.spec.ts-snapshots`. Compute each with the
     test's own algorithm: sort the file names, then feed SHA-256 each name in UTF-8 followed by its
     decimal byte size (`tests/test_css_wp4_4_a_baseline_contracts.py:628-639`). This follows the
     `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_log_pilot/PLANNING.md` and `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_plan_redesign/PLANNING.md` precedent.
   - Leave the two thumbnail-folder digests alone. No `log-*` capture can have moved by this point:
     step 1 stops on a win32 thumbnail that reds on the branch only, and step 2 stops on any Linux
     `log-*` difference.
   - Never run `emit_baseline.py`. `EXPECTED_SNAPSHOT_COUNTS` stays 66/15.
5. **Evidence:** `visual-windows` and a Linux compare dispatch must each show a **clean first
   attempt** on every `workout-log-*` capture: no failed attempt, no retry and no flaky tally
   (`e2e/visual-helpers.ts:47-49`). A red is investigated; no tolerance is widened.

**Docs:**
- `APP_FLOW.md`:
  - controls table (`:399-407`): a new row with the columns and sort order (R6);
  - `:414-419`: rewritten for the shipped button, so that neither "no control is bound to
    `GET /export_workout_log`" nor the correction's "No control exports those while the plan is
    empty" stays false. To this effect: "Export Log to Excel calls `GET /export_workout_log` and
    exports the whole log, including detached rows, whether or not the plan is empty.
    `GET /get_workout_logs` still has no control.";
  - `:858`: the unbound routes go from six to five.
- `A11Y_EXCEPTIONS.md` X13 (`:115`): append a resolution note.
- `OPEN_WORK_EXECUTION_PLAN.md:101` and `docs/CHANGELOG.md`.

### Lead 4 — toast height (PR C, only after OD-2 = Gate 0 and its sign-off)

Plan v1's evidence and proposed design stand, with these corrections and conditions.

**Corrections.**
- At 400% zoom of a 1440×900 window (about 360×200 CSS px once browser chrome is subtracted), even
  the 724 px typical-name toast would be clipped. The phone-shaped 360×800 case is not the shape a
  localhost-only app meets (R3).
- Starter-generator copies named `<routine>_gen<N>` are a few characters longer than 31, still far
  from 80 (`utils/plan_generator.py:1415`).
- The offset sum is 74 px, not 76, because the toast has no border (`border-0`,
  `templates/base.html:154`). It is still rounded to 80 and measured at implementation.

**Conditions on Gate 0.**
- Section 0 uses a desktop-zoom shape (1280×720 at 400%, about 320×180 CSS px) as well as 360×800.
- Section 0 decides how a keyboard user scrolls a toast body that contains nothing focusable.

**Conditions on PR C (T10).**
- Run full Vitest (`toast.js` has a 61-case file).
- Mutation run for the scroll-reset case: delete the `scrollTop` line and confirm the E2E case goes
  red. If it stays green, drop the `toast.js` change, and with it the `volume-splitter.spec.ts`
  t1–t12 gate.
- Check focus-ring clipping on the Volume action button by eye, or with a geometry assertion; t8 does
  not measure it.
- Place the rule so that no Stylelint category count rises. A `#liveToast .toast-body` rule already
  exists in the 480 px block (`components.css:4768`; `.stylelintrc.json:20-21`).
- Run full pytest after committing: `tests/test_css_theme_dark_p3_audit_contracts.py:633` reds while
  a `static/css` edit is uncommitted.

### Artifacts (v2)

| PR | Path | Change |
|---|---|---|
| A | `docs/product/APP_FLOW.md` | `:416-419` correction (always). With Lead 3: `:373`. With Lead 2: `:373` and `:646` (revoke delay) |
| A | `docs/OPEN_WORK_EXECUTION_PLAN.md:101` | Always: point to this plan and record the Clear Plan question as a separate owner decision. When a lead ships, the same row also records its status |
| A (Lead 3) | `static/js/modules/fetch-wrapper.js`, `static/js/modules/exports.js` | `withLoadingIndicator`; silent guard; wrapped transport |
| A (Lead 3) | `static/js/modules/__tests__/exports.test.js`, `.../fetch-wrapper.test.js` | Partial mock and the cases above |
| A (Lead 3) | `e2e/error-handling.spec.ts`, `e2e/workout-plan.spec.ts` | Assertions added to existing tests |
| A (Lead 2) | `static/js/modules/blob-download.js` (new), `exports.js`, `volume-splitter.js` | `saveBlob` and its two callers |
| A (Lead 2) | `exports.test.js`, `static/js/modules/__tests__/volume-splitter.test.js` | One revoke case each |
| A (either lead) | `tests/test_vitest_inventory_contracts.py` (`:4-9`, `:62-80`), `docs/test_inventory/TEST_INVENTORY.{json,md}` | Measured counts; regenerated inventory |
| A (either lead) | `docs/UI_SCENARIOS_GAP_ANALYSIS.md` | `:251` (Lead 3). `:252` and `:325` stay open as "mitigation shipped, unverified" (Lead 2) |
| A (either lead) | `docs/CHANGELOG.md` | Entry |
| B | `templates/workout_log.html`, `static/js/modules/exports.js`, `static/js/app.js`, `e2e/fixtures.ts` | Button, handler, binding, selector |
| B | `exports.test.js`, `tests/test_workout_log_routes.py`, `e2e/workout-log.spec.ts` | Cases above |
| B | `e2e/__screenshots__/{win32,linux}/visual.spec.ts-snapshots/workout-log-*.png` (12) | Replaced after sign-off |
| B | `docs/CSS_PHASE4_WP4_4_A_BASELINE.json` | Two `nameAndSizeSha256` hand edits |
| B | `tests/test_vitest_inventory_contracts.py`, `docs/test_inventory/*` | Counts; regenerated |
| B | `docs/product/APP_FLOW.md` | `:399-407` new row; `:414-419` rewritten for the shipped button; `:858` unbound routes six to five |
| B | `A11Y_EXCEPTIONS.md`, `OPEN_WORK_EXECUTION_PLAN.md`, `CHANGELOG.md` | As above |
| C | `static/css/components.css`, `static/js/modules/toast.js`, `e2e/error-handling.spec.ts`, `docs/product/DESIGN_BRIEF.md:533-535`, inventory, changelog | As in Plan v1, under the Gate 0 conditions |

**Effort:**
- APP_FLOW correction: XS.
- Lead 3: S.
- Lead 2: S.
- Lead 1: M, mostly the re-baseline and the owner review.
- Lead 4: S in code, under a Large gate.

**Depends on:** Gate 1; OD-1 to OD-6. PR B does not depend on Lead 3. It uses `blob-download.js` only
if Lead 2 shipped. PR C depends on its own Gate 0.

### Sequence (v2)

1. **Owner decisions.** OD-6 first if wanted; if allowed, the three counts are taken and reported.
   Then Gate 1 on this plan and OD-1 to OD-5. If OD-1 is yes, the issue is filed before the first PR.
2. **PR A.** Commit 1 is Lead 3 (if OD-5 = yes); commit 2 is Lead 2 (if OD-3 = yes); the APP_FLOW
   correction is always included. If both are no, PR A is the docs-only correction.
3. **PR B** (if OD-4 = yes), branched from `main` after PR A merges. Its merge waits on the owner's
   screenshot sign-off and holds nothing else.
4. **PR C** (if OD-2 leads to Gate 0 and that gate is signed). It is not held by PR B.
5. **Order.** All work is serial in the one checkout. Whichever PR merges second rebases and
   regenerates `docs/test_inventory/` and the Vitest literals.

### Expected gates (v2)

This is the test-strategist's union with the dispositions applied. The specs for `exports.js` were
chosen from its callers, because no row of the feature map matches it.

| | PR A | PR B | PR C |
|---|---|---|---|
| pytest | `test_vitest_inventory_contracts.py`, `test_css_motion_redesign_contracts.py` (none if docs-only) | `test_css_wp4_4_a_baseline_contracts.py`, `test_visual_capture_contracts.py`, `test_css_cascade_contracts.py`, `test_vitest_inventory_contracts.py`, `test_workout_log_routes.py` | full pytest, after commit |
| Chromium E2E | `error-handling`, `workout-plan`, `summary-pages`, `empty-states`, `volume-splitter`, `volume-progress`, `api-integration` | PR A's set plus `workout-log`, `accessibility`, `nav-dropdown`, `ui-hardening`, `smoke-navigation`, `learned-calibration` | `smoke-navigation`, `nav-dropdown`, `accessibility`, `dark-mode`, `summary-pages`, `volume-progress`, `fatigue`, `fatigue-stage4-smokes`, `ui-hardening`, plus `volume-splitter` and `error-handling` |
| Other | full Vitest; regenerated inventory; `tsc --noEmit`; pyright baseline diff; manual smoke; `/unslop` | visual steps 1–5; frame check run once locally; full Vitest; inventory; `tsc`; pyright diff; `/unslop` | full Vitest; full `visual.spec.ts` matrix with `PW_VISUAL_SEED=1`; seven-surface Stylelint; Linux deep gate with a clean first attempt; scroll-reset mutation run; `/verify-and-polish` |

**Known reds:**
- `program-backup.spec.ts:79` is untouched by all three PRs.
- The Linux `plan-desktop-light-simple` capture (#675) is handled in PR B step 2.

**Local environment (T15):** re-measure whether plain pytest starts. If the inventory generator
cannot run locally, use the `Test Inventory Drift` job's regenerated artifact, as #780 did. Never
hand-edit it.

### Runtime check (v2)

Run the app with both `DB_FILE` and `HT_RUNTIME_DIR` pointing at a scratch runtime.

- **PR A**
  - Seed the scratch database with about 20,000 and about 100,000 log rows.
  - Run Export All Tables from the Plan page's More menu, and Export workout data from Weekly
    Summary. The spinner shows during the request and hides once the body is read.
  - A second click during the request sends no second request (one line in the server log) and
    shows no toast.
  - With one poisoned plan row, the spinner hides and the row-naming toast appears.
  - All three blob downloads complete in Chromium.
  - **Not verified:** Safari.
- **PR B**
  - At 1440 and 375 px, light and dark, with a populated plan and imported rows: the button reads
    "Exporting..." and is disabled while it works, then restores its label, and one workbook
    downloads.
  - Empty log, or after deleting the last row on the page: the warning toast appears.
  - After **Clear Plan**, the imported log rows are gone too, so export shows the same warning. That
    is expected.
  - Optionally, insert one detached row through `DatabaseHandler` into the scratch database with an
    empty plan: the export downloads it.
- **PR C:** as in Plan v1, plus the desktop-zoom shape.

### Migration notes (v2, for each PR description)

- No schema, API response-shape, calculation or route change.
- **PR A:**
  - `APP_FLOW` now describes the empty-plan case correctly, and `OPEN_WORK_EXECUTION_PLAN.md:101`
    records the Clear Plan question for a separate owner decision.
  - If shipped: Export All Tables and Export workout data show the shared spinner and silently ignore
    a repeat activation.
  - If shipped: blob URLs are released 40 s after the click. This is unverified on Safari.
- **PR B:**
  - `/workout_log` gains "Export Log to Excel" for the existing `GET /export_workout_log`.
  - Six win32 and six Linux captures are replaced after the owner's sign-off, with the snapshot
    manifest's two digests edited to match.
- **PR C:** as in Plan v1.

### Risks (v2)

1. The win32 captures, generated locally, must match the `windows-2022` runner. A red is
   investigated, never absorbed by a tolerance.
2. The new button makes Clear Log wrap to a second line on phones (`layout.css:1698-1700`). The
   `nav-dropdown` underlay test and the `ui-hardening` Clear Log tests must stay green.
3. The shared spinner can cover a click target at the viewport centre for up to about 13 s
   (`a11y.css:341-358`). That is existing behaviour for every `apiFetch` call; accepted.
4. A request that never settles leaves Export All Tables silently guarded, or the Log button
   disabled, until reload. The spinner, or the "Exporting..." label, stays visible, so the state is
   not hidden. Accepted.
5. Lead 2 must never be described as a Safari fix.
6. Concurrent PRs collide on `docs/test_inventory/` and the Vitest literals, so the work is serial.
7. The PR C risks are in Lead 4's conditions above.

### Open owner decisions (v2)

They are set out in full under "What the owner is asked to decide" at the top of Plan v2:
- OD-1: the tracking issue (yes);
- OD-2: Lead 4 (no; keep the limitation);
- OD-3: Lead 2 (neutral);
- OD-4: Lead 1 (owner preference; default not selected);
- OD-5: Lead 3 (yes);
- OD-6: the database counts (yes).

**What each OD-6 count would change.**
- **Invalid-rep-range plan rows.**
  - Zero: the long toast cannot appear for this user's data today, and OD-2 stays "no".
  - More than zero: Export All Tables can fail for the owner today with a row-naming toast. The rows
    are worth fixing in the Plan editor, where the toast is readable at desktop width. OD-2 becomes
    reasonable only if the owner also uses a narrow or heavily zoomed window.
- **Log rows with no plan link.**
  - Zero: Lead 1 is convenience only, and the "not selected" default is firmer.
  - More than zero: Lead 1 gives those rows a control while the plan is empty. It is a small reason
    for yes.
- **All log rows.** Multiplied by about 0.13 ms, this gives today's Export All Tables wait. Below
  roughly 4,000 rows (about 0.5 s) the spinner would barely show. OD-5 stays "yes", because the cost
  is small and the log grows.

### OD-1 issue text (outline, if approved)

The issue would say:
- Follow-ups to closed #712, planned in `docs/export_followups/PLANNING.md`.
- The selected leads, with their PRs.
- The `APP_FLOW` correction.
- **A separate owner decision.** Clear Plan also deletes the workout log rows imported from the plan
  (`routes/workout_plan.py:300`), while its dialog says only "This will remove all exercises and
  cannot be undone." (`templates/workout_plan.html:519-520`). The startup backup keeps a copy.
  Should the dialog say so, or should the behaviour change?

---

## Sign-off

- [x] Gate 0 complete when required by planning size; otherwise marked not applicable. *(Marked not applicable for Leads 1–3 and the APP_FLOW correction. No Gate 0 has been given. Lead 4 cannot be implemented without its own Gate 0, which it gets only if OD-2 asks for one.)*
- [x] Every finding has a disposition. *(34 rows in the response matrix, plus 11 re-check rows. The dispositions are proposed; the owner confirms them at Gate 1.)*
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed yes/no, the three reviewer IDs, and an evidence-gap line (or `none`).
- [x] Owner approved Plan v2 (Gate 1). *(2026-12-04, in the primary session, verbatim: "I approve Plan v2 in docs/export_followups/PLANNING.md: OD-6 yes, OD-5 yes, OD-3 no, OD-4 no, OD-2 no, OD-1 yes.")*
- [x] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate. *(Selected: Lead 3 and the `APP_FLOW` correction, in one PR. Not selected: Leads 1, 2 and 4.)*

---

## Execution record — 2026-12-04

**Owner decisions.** OD-1 yes, OD-2 no, OD-3 no, OD-4 no, OD-5 yes, OD-6 yes (sentence quoted in
Sign-off). So one PR carries Lead 3 and the `APP_FLOW` correction. Leads 1, 2 and 4 are not built.

**OD-1.** [#784](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/784) was filed before
the PR. It holds the selected lead, the three leads not selected, and the Clear Plan question as a
separate owner decision.

**OD-6: the counts were not taken.** The owner allowed them, but the session's permission system
denied the command that copies `data/database.db`, and no other route was tried. The real database
was not read. Nothing depended on the counts: the owner's answers equal the plan's no-count
defaults.

**What shipped.**
- `withLoadingIndicator(task)` in `static/js/modules/fetch-wrapper.js`.
- `exportToExcel()` in `static/js/modules/exports.js` runs the workbook request and the body read
  inside it, and returns at once, silently, when an export is already running.
- The docs edits in Plan v2's Artifacts table for "always" and "Lead 3".

**Deviations from Plan v2.**
- No `mockClear()` was added to `exports.test.js`. Plan v2 asked for it for a mocked
  `withLoadingIndicator`; with the partial mock the real function runs and keeps no call history.
- The "shows the loading indicator" case also holds the body read, not only the request. The
  code-reviewer found that nothing else pinned "until the response body has been read".
- The test inventory was regenerated locally. `import hypothesis` worked again on 2026-12-03 22:19,
  so the CI-artifact fallback was not needed.

**Verification.**

| Check | Result |
|---|---|
| Vitest, full suite | 287 passed in 15 files (was 278; `exports.test.js` 9 → 17, `fetch-wrapper.test.js` 3 → 4) |
| pytest `test_vitest_inventory_contracts.py`, `test_css_motion_redesign_contracts.py` | 88 passed |
| Chromium: `error-handling`, `workout-plan`, `summary-pages`, `empty-states`, `volume-splitter`, `volume-progress`, `api-integration` | 351 passed |
| `tsc --noEmit` | clean |
| `scripts/generate_test_inventory.py --check` | up to date |
| Mutation: `exports.js` as on `main` | the indicator case and the second-export case fail |
| Mutation: guard never cleared | the six exit-path cases fail |
| Mutation: body read moved outside the indicator | the indicator case fails |
| pyright baseline diff | not run locally; the only Python change is four literals and a docstring, and CI runs the diff |

**Runtime check.** Chromium, scripted, against the app on a scratch runtime (`DB_FILE` and
`HT_RUNTIME_DIR` under `artifacts/`), with six plan rows.

| State | Result |
|---|---|
| 20,000 log rows, Export All Tables from the Plan page's More menu | Spinner visible about 60 ms after the click and for 3.4 s; one request, one download, success toast |
| 20,000 log rows, second activation while the first runs | No second request, no toast; one download when the first finishes |
| 20,000 log rows, Export workout data on Weekly Summary | Spinner for 3.4 s; one request, one download |
| 100,000 log rows, the same three steps | Spinner for 13.0 to 13.1 s each; one request and one download each; no toast on the second activation |
| 100,000 log rows, one plan row with a non-numeric minimum reps | Spinner for 1.4 s, then hidden; HTTP 500; the row-naming toast with its request ID; no download |

The server log shows ten `GET /export_to_excel` requests for the ten exports, so the ignored
second activations sent nothing. Not checked: Safari, and Session Summary by hand (it uses the same
handler and is covered by `summary-pages.spec.ts`).

**Diff-time reviewers.** `code-reviewer`: nothing blocking; one should-fix (hold the body read in
the indicator test) and one comment correction, both applied. `unslop-reviewer`: three should-fix
and four nits, all applied except its request to delete the guard comment, which was corrected
instead as the code-reviewer asked.

PR #785 left #784 open for the Clear Plan decision. On 2026-12-05 the owner delegated that choice to the consulting team. The team chose to warn about linked workout log entries before confirmation.

Docs retention at closeout: keep active — `docs/export_followups/PLANNING.md` records the decisions on all four leads. [APP_FLOW.md](../product/APP_FLOW.md) describes the shipped controls.

---

## See also
- [`docs/export_deferred_proposals/PLANNING.md`](../export_deferred_proposals/PLANNING.md) — the #712 record these leads come from, including the measurements.
- [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) — how to run the council.
- [QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md) — change-type → required tests/reviewers.
- [`.claude/agents/architecture-reviewer.md`](../../.claude/agents/architecture-reviewer.md), [`.claude/agents/test-strategist.md`](../../.claude/agents/test-strategist.md), [`.claude/agents/product-risk-reviewer.md`](../../.claude/agents/product-risk-reviewer.md) — reviewer charters.
