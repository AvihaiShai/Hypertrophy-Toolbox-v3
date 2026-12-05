# Plan Review — #712 Deferred export diagnostics and optional usability work

Council plan for [#712](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/712) (split from
#625, closed 2026-11-16 by PR #711). Plan v1 written 2026-12-03 against `main` at `0d5ad663`.
Every code claim below cites the source line it was read from on that commit. The orchestrator's
fact pack and measurement are gitignored scratch, so this document repeats the evidence it relies on.

## Planning size and gates

- **Size: Medium.** Bounded behaviour change with known contracts (QUALITY_GATE.md:13). One error
  toast changes, and unused symbols and their tests are removed. No schema change, no API
  response-shape change and no calculation-surface change.
- **Section 0 / Gate 0: not applicable.** The scope is fixed by the eight entries #712 lists, and
  none of them is ambiguous enough to need a requirements gate.
- **Gate 1.** The owner's instruction of 2026-12-03, given in the primary session, verbatim:

  > handle this one end to end until it get done: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/712
  >
  > in case needed decisions span the ai consulting team to decide and then act accordingly.
  > span multiple agents in order to work quicker and smarter

  The primary session reads "span" as "spawn". In that instruction the owner delegated the
  per-entry decisions #712 needs to the AI consulting team (this council): the team decides,
  then acts. The owner has not separately signed off Plan v2. Merging the resulting PR is still
  the owner's action, and nothing in this document authorizes a merge.

---

## Section 0 — Requirements Brief

Not applicable (Medium; see above).

### Section 0 sign-off — GATE 0
Not applicable.

---

## Plan v1

**Goal**: When Export All Tables fails on the server, the user sees the server's diagnostic (which
names the plan rows to fix) and its request ID. Each of #712's other seven entries is either removed
from the code, characterised by tests, or closed with the evidence recorded where a later reader
will find it.

**Scope**
- **In**: AUD-0778 and AUD-0785 in `exports.js`; the AUD-0911 removal; a narrow AUD-0784 edit;
  AUD-0786 characterisation tests and text corrections; truth fixes in the docs; closure of #712.
- **Out**: see *Out of scope* below.

### Per-entry dispositions

| Entry | Disposition | Evidence | Done means |
|---|---|---|---|
| **AUD-0778** Surface Excel server diagnostics | **Implement** | The route returns the `EXPORT_FAILED` envelope with a row-naming message (`routes/exports.py:93-98`, `utils/rep_range_integrity.py:216-241`) and `error.requestId` (`utils/errors.py:115-125`), and sets the `X-Request-ID` header (`utils/request_id.py:40-44`). The client parses the body (`static/js/modules/exports.js:64-67`), but its only catch shows fixed text (`:96-98`). | The toast shows the server message and request ID for a JSON error body. The other failure classes keep `'Failed to export to Excel'`. Vitest and e2e pins and the runtime check are done. The now-false statements are corrected (Artifacts). |
| **AUD-0785** Frontend debug logs, filename consistency | **Implement** (logs) and **record** (filenames) | There are 10 `console.log` calls on the Excel path (`exports.js:36,46,50,59,60,61,62,72,77,80`). No test reads them (`exports.test.js:29` only silences them). The two filename sources are the server header (`exports.js:71-75`; `routes/exports.py:58`) and a local UTC date for Volume (`volume-splitter.js:938`). | The 10 lines are gone and `console.error` stays. The filename choice is recorded in a code comment and in `APP_FLOW.md`. No filename changes. |
| **AUD-0911** Decorative streaming-threshold helpers | **Remove** | `should_use_streaming` (`utils/export_utils.py:469-481`) and `estimate_export_size` (`:453-466`) have no production caller. `STREAMING_THRESHOLD` (`utils/config.py:57`) is read only by `should_use_streaming` (`export_utils.py:20,481`). Nothing reads `EXPORT_BATCH_SIZE` (`config.py:51`). Adoption would buy nothing: the "streaming" path builds the whole workbook in a `BytesIO` first (`export_utils.py:138-139`), and the measurement below shows it peaking at 514 MB against 531 MB for the non-streaming route. | The four symbols and their 8 tests are deleted. The docstrings that advertise them, and the false memory claims about streaming, are corrected. `MAX_EXPORT_ROWS`, `MAX_FILENAME_LENGTH`, `stream_excel_response` and `/export_large_dataset` stay. |
| **AUD-0784** Export cosmetic cleanup | **Narrow** | The inner handler only logs and re-raises (`routes/exports.py:84-86`). The outer handler logs the same exception (`:89`), as do `create_excel_workbook` (`export_utils.py:399`) and `error_response` (`errors.py:128-139`). AUD-0778 already edits this handler, which meets the issue's condition: "only remove a still-present redundant message when an authorized export change already owns that surface". | The inner `try`/`except` is removed, so one failure writes three log records instead of four. The bare `success_response` at `routes/exports.py:121` and the other historical suggestions (`https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/archive/2026/grounding-scan/phases/PHASE_09.md:160-188`) stay parked. Binary responses are unchanged. |
| **AUD-0786** Filename special characters | **Close as characterised** | No UI path puts user text into a filename. Two routes with no UI caller interpolate a JSON field: `/export_summary` (`routes/exports.py:141,151`) and `/export_large_dataset` (`:179,183`). Both run through `sanitize_filename` (`export_utils.py:28-79`) twice, and then `create_content_disposition_header` drops non-ASCII (`:99`). Three comments are false (`:95,98,101`), and one docstring example is false (`:42-43`, against `tests/test_exports.py:200-201`). | Six route-level characterisation tests pin today's headers. The four inaccurate texts are corrected. No behaviour changes. |
| **AUD-0874** Safari Blob export | **Decline under ADR-004** | ADR-004 (`docs/DECISIONS.md:66-71`) closes the browser matrix: reopening it needs "an actual observed defect or a genuine distribution change". No Safari defect has been observed. The owner runs the app on Windows. | The lead is recorded: both blob downloads revoke the object URL right after `a.click()` (`exports.js:89-92`, `volume-splitter.js:940-941`). Reopen only on an observed defect. |
| **AUD-0940** Workout Log export button | **Not selected; keep the dormant route** | `GET /export_workout_log` works (`routes/workout_log.py:163-176`) but nothing calls it (`APP_FLOW.md:414,855`). The log data already ships in Export All Tables (`utils/export_service.py:327-332`). A header button would change `/workout_log` screenshots on both platforms, and that needs the owner's by-eye re-baseline. | The route stays. `APP_FLOW.md:414,855` and the #712 comment record the lead and the gap below. |
| **AUD-1229** Large-export performance | **Close as measured** | The 2026-12-03 measurement (record below) is linear up to 100,000 log rows, with every run returning 200. At an estimated ten years of logging (~20,000 rows), `/export_to_excel` is about 2.6 s and 105 MB. | The measurement is recorded here and on #712. No timing test is added, because wall-clock budgets flake on shared runners. The existing memory and row-cap tests (`tests/test_exports.py:793-839`) stay. |

### Where this plan departs from the primary session's proposal

1. **AUD-0778: the toast stays longer.** In the server-message branch the toast stays up for
   `duration: 30000` instead of the default 3000 ms (`toast.js:253`). The message can name up to five
   rows plus a `(+N more)` tail (`rep_range_integrity.py:67,231-241`), followed by a request ID the
   user may need to copy. Three seconds is not enough to read that. There is a precedent: Backup
   restore shows its row-naming validation toast for 30 s (`backup-center.js:536-537`). The
   product-risk reviewer should confirm or reject this.
2. **AUD-0778: two cases the proposal left open.** A JSON body with no non-empty message string
   falls back to the fixed text. Branches (b)–(d) must call `showToast` with exactly two arguments,
   because `exports.test.js:92` uses `toHaveBeenCalledWith('error', 'Failed to export to Excel')`.
   Passing a third argument, even `{}` or `{requestId: undefined}`, would fail that pin.
3. **AUD-0778: one e2e case is added.** The existing e2e pin covers only the network branch. One
   Chromium case proves the real toast text with the request ID. It goes in a describe block that
   does not assert console output, because Chromium itself logs a console error for the HTTP 500.
4. **AUD-0911: three more false docstrings are corrected.** The proposal fixes the two docstrings
   that advertise the helpers. The same false premise ("streaming reduces memory") also appears at
   `export_utils.py:123-124`, `routes/exports.py:172-175` and `tests/test_exports.py:807`, all in
   files this change already edits. Leaving them would invite the same adoption proposal again.
5. **AUD-0911: the authority question is surfaced.** `docs/REFACTOR_PLAN.md:378-380` (global rule 4)
   says: "Removing a tested function or HTTP endpoint requires an owner-approved contract-removal WP.
   Test deletion is allowed only when that WP names the deleted contract and migration impact
   explicitly." The fact pack does not mention this rule. This plan names the contract and its
   migration impact (Migration notes). The authority for the removal is the owner's 2026-12-03
   delegation, and the removal is visible to the owner at merge. The council should say whether it
   considers that sufficient. If it does not, AUD-0911 is a separate commit (Sequence) and can be
   dropped without touching the rest.
6. **AUD-0786: three false comments, not one.** Besides `:95`, the comments at `:98` ("ASCII-safe
   filename with UTF-8 fallback") and `:101` ("both ASCII and UTF-8 versions") are false. The tests
   also pin two quirks the fact pack did not report:
   - Python's `\w` is Unicode, so non-ASCII letters survive sanitising and are dropped only at
     `:99`. That leaves a doubled underscore.
   - A path separator inside the field drops the route's own filename prefix (`:49`).

   Neither quirk is a defect, because no UI path reaches either route.
7. **AUD-0940: the real gap is recorded.** The only UI path to the log data is gated on a non-empty
   saved plan (`exports.js:39-42`). A user who clears the plan but keeps log rows cannot export the
   log from the UI. That gap is the real trade-off behind this entry. Removing the gate would reverse
   the precheck #754 added deliberately, so it needs its own decision and is not taken here.

### Implementation spec

#### AUD-0778 — `exportToExcel()` failure classes (`static/js/modules/exports.js`)

Keep the raw `fetch` blob transport (it is pinned at `exports.test.js:38-66`). Replace `:64-68`
with a branch that handles each failure class as follows.

| Class | Trigger | Toast call |
|---|---|---|
| (a) JSON error envelope | `!response.ok`, the body parses as JSON, and `payload.message \|\| payload.error?.message` is a non-empty string (the same precedence as today's `:67`) | `showToast('error', message, { requestId, duration: 30000 })`, where `requestId = payload.error?.requestId \|\| response.headers.get('X-Request-ID')`. Return without downloading. |
| (b) Non-JSON body, or JSON with no message | `response.json()` rejects, or there is no non-empty message | Throw, so the existing catch runs `showToast('error', 'Failed to export to Excel')`. Exactly two arguments. |
| (c) Network rejection | `fetch` rejects (abort, timeout, offline) | Unchanged: catch at `:96-98`, two arguments |
| (d) Failed precheck | `savedPlanHasExercises()` rejects | Unchanged: same catch, two arguments |

The non-2xx branch keeps one `console.error` that logs the status and the parsed payload, or `null`
(replacing `:66`). `console.error` at `:97` and `:150` also stay. The server text is rendered
through `textContent` and never `innerHTML` (`toast.js:294`). The request ID is appended only for
`'error'` toasts and only when it is truthy (`toast.js:279-281`). An empty, warning and success
flows are unchanged.

**Pins that survive.**
- `e2e/error-handling.spec.ts:193`: that test aborts the request with `'timedout'` (`:171`). That is
  class (c), so the text stays exactly `Failed to export to Excel`, with no request ID because there
  is no response.
- `exports.test.js:92`: the precheck rejects (`:86`). That is class (d), and the two-argument call is
  unchanged.
- `exports.test.js:65`: the success toast is unchanged.

**Acceptance criteria**
1. Given a saved plan with rows, and `/export_to_excel` answering HTTP 500 with an envelope whose
   `message` is M and `error.requestId` is R, when the user runs Export All Tables (Plan More menu)
   or Export workout data (Weekly or Session Summary), then the error toast reads exactly
   `M (Request ID: R)`, no download starts, and the toast stays up for 30 s unless dismissed.
2. Given the same response but with no `error.requestId` and an `X-Request-ID: H` header, when the
   user exports, then the toast reads `M (Request ID: H)`.
3. Given a non-2xx response whose body is not JSON, or is JSON with no non-empty message, when the
   user exports, then the toast reads exactly `Failed to export to Excel`.
4. Given the export request fails on the network, when the user exports, then the toast reads
   exactly `Failed to export to Excel` (`e2e/error-handling.spec.ts:193`).
5. Given the saved-plan read fails, when the user exports, then the toast reads
   `Failed to export to Excel` and no export request is sent (`exports.test.js:85-93`).
6. Given M contains markup taken from a routine or exercise name, when the toast renders, then the
   markup shows as literal text.

**Tests**
- Five new Vitest cases in `exports.test.js`. Each asserts `showToast` was called once with these
  exact arguments, and that `URL.createObjectURL` was not called:
  - an envelope with `error.requestId`;
  - an envelope without it, falling back to the header (the mock supplies `headers: new Headers(...)`);
  - a non-JSON body (`json` rejects with `SyntaxError`);
  - JSON `{}`;
  - `fetch` rejecting with `TypeError`.
- One Chromium case in `e2e/error-handling.spec.ts`, in the `Server Error Handling` describe. That
  describe's `afterEach` asserts no console errors (`:64-66`), and Chromium logs one for the mocked
  500. Reuse the setup from the timeout test (`addPlanRow`, `loadPlan`, `moreButton`; `:163-185`).
  Fulfil `/export_to_excel` with status 500, `contentType: 'application/json'`, and an envelope
  whose message names a row and whose `error.requestId` is `req_e2e_export_0778`. Assert
  `#toast-body` `toHaveText` of the exact composed string. Do not add `waitForTimeout`; the
  inventory counts hard waits.
- Runtime `/verify`, described under Expected gates.

#### AUD-0785 — debug logs and filenames

- Delete the 10 `console.log` statements at `exports.js:36,46,50,59,60,61,62,72,77,80`. Keep every
  `console.error`. Delete the now-pointless `console.log` spy at `exports.test.js:29`, and keep the
  `console.error` spy at `:30`.
- Add a one-line comment above the filename parse (`exports.js:70-75`): the server names this
  workbook (`workout_tracker_summary_<YYYYMMDD_HHMMSS>.xlsx`, host local time,
  `routes/exports.py:58`), while `volume-splitter.js` builds its own name.
- `APP_FLOW.md:373` gets the Excel filename and its `workout_plan.xlsx` fallback. `APP_FLOW.md:643`
  gets the Volume file name, `volume_plan_<YYYY-MM-DD>.xlsx`, which is built from the browser's UTC
  date and ignores the response header.
- No filename behaviour changes. The Volume pattern is pinned by `e2e/volume-splitter.spec.ts:102`
  and `e2e/empty-states.spec.ts:315`.

#### AUD-0911 — removal

| File | Remove | Keep |
|---|---|---|
| `utils/config.py` | `:50-51` (comment and `EXPORT_BATCH_SIZE`), `:56-57` (comment and `STREAMING_THRESHOLD`) | `MAX_EXPORT_ROWS` (`:48`), `MAX_FILENAME_LENGTH` (`:54`) |
| `utils/export_utils.py` | `STREAMING_THRESHOLD` from the `:20` import; `estimate_export_size` (`:453-466`); `should_use_streaming` (`:469-481`) | `stream_excel_response`, `create_excel_workbook`, the filename helpers |
| `tests/test_exports.py` | `estimate_export_size,` and `should_use_streaming,` from the module import (`:23-24`; otherwise the whole file fails to collect); class `TestExportSizeEstimation` (`:284-306`, 4 tests) | `TestExportMemorySafety` (`:793-839`) |
| `tests/test_config.py` | `test_export_batch_size_default` (`:127-130`), `test_export_batch_size_is_int` (`:132-135`), `test_streaming_threshold_defined` (`:142-145`), `test_export_batch_size_env_override` (`:153-157`) | the `MAX_EXPORT_ROWS` / `MAX_FILENAME_LENGTH` tests |

Docstring corrections:
- `utils/export_service.py:6-7`: drop "and the streaming-threshold helpers".
- `utils/export_utils.py:6`: becomes "Chunked Excel responses (the workbook is built in memory
  first)".
- `export_utils.py:123-124`: say the function builds the whole workbook in memory and then sends it
  in `chunk_size` pieces, so it does not reduce peak memory.
- `routes/exports.py:172-175`: the same truth for `/export_large_dataset`.
- `tests/test_exports.py:807`: the test bounds peak allocation on the fixture; it does not prove
  incremental loading.

Repository search at `0d5ad663` found no other reference outside `docs/archive/`.

#### AUD-0784 — narrow edit (`routes/exports.py`)

- Remove the inner `try:` (`:62`) and its `except Exception as create_error:` handler (`:84-86`), and
  de-indent `:63-83` one level. Control flow is unchanged: the same exception object reaches the
  outer handler, and `suppressed_for(e)` (`:93`) still sees it.
- Replace the comment at `:90-92` (AUD-0778 makes it false) with one line saying
  `exportToExcel()` shows this message in its error toast.
- Parked: the bare `success_response` at `:121` and every other `PHASE_09.md:160-188` suggestion.

#### AUD-0786 — characterisation and text corrections

**What happens today.**
- `/export_summary`: `method` is ignored by the calculation (`utils/weekly_summary.py:248`), so any
  value returns 200 and a workbook. The value reaches the filename only.
- `/export_large_dataset`: an unrecognised `type` matches neither branch of `stream_export_rows`
  (`utils/export_service.py:421,433`), so no sheet is yielded, and the route still sets status 200
  and the header. The test asserts the status and the header only. The implementer should state in
  the PR whether XlsxWriter adds its default sheet, but the test does not pin the body.

**Filename path.** `generate_timestamped_filename` (`export_utils.py:484-500`) produces the name,
then `sanitize_filename` runs:
1. Keep the last path segment (`:49`).
2. Replace `[^\w\s\-\.]` with `_` (`:53`; `\w` is Unicode).
3. Collapse runs of `[\s_]` (`:56`).

`create_content_disposition_header` then sanitises again (`:93`), drops non-ASCII (`:99`), and emits
`attachment; filename="…"` (`:102`).

**New tests.** One parametrised test in a new class in `tests/test_exports.py`: 3 inputs × 2 routes
= 6 nodes. Each posts `json={field: value}` and asserts status 200 and `re.fullmatch` on
`Content-Disposition`. The expected values below were derived by reading the code; the implementer
confirms them by running the tests before committing.

| Input (`method` / `type`) | `/export_summary` header | `/export_large_dataset` header |
|---|---|---|
| `'Total<script>"; x=1'` | `attachment; filename="workout_summary_Total_script_x_1_\d{8}_\d{6}\.xlsx"` | `attachment; filename="workout_export_Total_script_x_1_\d{8}_\d{6}\.xlsx"` |
| `'Caf\u00e9 \u05d0\u05d9\u05de\u05d5\u05df'` (precomposed é, Hebrew) | `…workout_summary_Caf__\d{8}_\d{6}\.xlsx"` (doubled underscore) | `…workout_export_Caf__\d{8}_\d{6}\.xlsx"` |
| `'../../etc/passwd'` | `attachment; filename="passwd_\d{8}_\d{6}\.xlsx"` (route prefix dropped) | same |

The class docstring states that these pin current behaviour on two caller-less routes, not a
contract, and that a deliberate change updates them.

**Text corrections in `utils/export_utils.py`.**
- Change the docstring example at `:42-43` to `'passwd.xlsx'`.
- Replace the comments at `:95`, `:98` and `:101` with one accurate comment: only an ASCII
  `filename=` parameter is emitted, non-ASCII characters are dropped, and no RFC 5987 `filename*` is
  written.

### Artifacts

| Path | Change | Notes |
|---|---|---|
| `static/js/modules/exports.js` | modify | AUD-0778 branches; AUD-0785 deletes 10 `console.log` lines and adds the filename comment |
| `static/js/modules/__tests__/exports.test.js` | modify | +5 cases (4 → 9); drop the `console.log` spy |
| `tests/test_vitest_inventory_contracts.py` | modify | `EXPECTED_TOTAL_CASES` 273 → 278, exports 4 → 9 (`:61,66`); add a history clause to the `:4-8` docstring. Re-derive both against the branch base: another PR may move them first |
| `e2e/error-handling.spec.ts` | modify | +1 test (AUD-0778 class a) |
| `routes/exports.py` | modify | `:90-92` comment (0778); inner handler `:62-86` (0784); `:172-175` docstring (0911) |
| `utils/export_utils.py` | modify | 0911 removals and import; docstrings `:6`, `:123-124`; 0786 `:42-43`, `:95-101` |
| `utils/config.py` | modify | delete `EXPORT_BATCH_SIZE`, `STREAMING_THRESHOLD` |
| `utils/export_service.py` | modify | docstring `:6-7` |
| `tests/test_exports.py` | modify | import `:23-24`; delete `TestExportSizeEstimation` (−4); add the characterisation class (+6); docstrings `:612-617` (the "residual A3" sentence becomes false) and `:807` |
| `tests/test_config.py` | modify | −4 tests |
| `docs/test_inventory/TEST_INVENTORY.md`, `.json` | regenerate | pytest net −2 (`test_exports.py` +2, `test_config.py` −4), Vitest +5, `error-handling.spec.ts` +1. Use the generator and never hand-edit |
| `docs/product/APP_FLOW.md` | modify | `:373`: the failure toast now shows the server message and request ID, the network/non-JSON text, and the filename. `:643`: the Volume filename |
| `docs/OPEN_WORK_EXECUTION_PLAN.md` | modify | `:101` still names #625 (closed 2026-11-16) as owner. Point it at #712 and state that the Excel toast now shows the server message. Site 7 stays unfixed by design |
| `docs/CHANGELOG.md` | modify | A new `## Unreleased - <implementation date>` entry, following the convention at `:3,5` ("All notable changes"): the user-visible toast change, plus one line on removing the unread `EXPORT_BATCH_SIZE`. #773 and #774 added no entry, so the convention is loose, but this change is user-visible |
| `docs/README.md` | modify | One Active index line for `export_deferred_proposals/` (`:50-74`) |
| `docs/export_deferred_proposals/PLANNING.md` | new | This record, including the AUD-1229 measurement |
| *not edited* | — | `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md:87,278,475`, `docs/LEFTOVERS_BY_PRIORITY.md:787-790` (a dated record "retained unchanged", `:3-6`) and `docs/DECISIONS.md:142` (ADR-010 context) are dated records. They keep their wording, and the current truth moves to `APP_FLOW.md:373`, `OPEN_WORK_EXECUTION_PLAN.md:101` and #712 |

**Effort**: M · **Owner**: implementing agent named by the orchestrator · **Depends on**: a free
checkout. While this plan was being written, `e2e/CLAUDE.md` changed on disk, so another session may
be active in the main checkout.

**Sequence** (one PR, one commit per entry so the owner can drop any one at review)
1. Confirm the checkout is free, fetch, and branch from `origin/main`.
2. Commit A: AUD-0911, including the memory-claim docstrings.
3. Commit B: AUD-0786.
4. Commit C: AUD-0778 and AUD-0785 (exports.js, Vitest, e2e, the route comment, the test docstring
   at `:612-617`, and the `APP_FLOW.md` lines).
5. Commit D: AUD-0784 inner handler.
6. Commit E: the docs (`OPEN_WORK`, `CHANGELOG`, `README`), the Vitest contract literals, and the
   regenerated inventory. Regenerate last, after every test change, and only with no untracked
   `.md` in a globbed directory (QUALITY_GATE.md:71).
7. Run the gates below and the runtime check, then the reviewers.
8. Push and open the PR with the migration notes and `Closes #712`. Post the #712 comment. Mark the
   PR ready and stop. Merging, and therefore closing the issue, is the owner's action.

**Expected gates** (the union for `routes/**`, `utils/**.py`, `static/js/**`, `e2e/**` and
`tests/**`)
- pytest: run the full suite (`.venv/Scripts/python.exe -m pytest tests/ -q -n 8 --dist loadfile`).
  `utils/config.py` changes, and the derivation search for the touched modules
  (`rg "utils\.config|utils\.export_utils|utils\.export_service|routes\.exports" tests`) reaches the
  harness (`tests/conftest.py`) and 26 test files, so the targeted union is effectively the suite.
  It must include
  `tests/test_exports.py`, `tests/test_config.py`, `tests/test_app_factory.py` and
  `tests/test_vitest_inventory_contracts.py`.
- Vitest: `npx vitest run static/js/modules/__tests__/exports.test.js`, then `npm run test:js`. Run
  both from a `d:/…` working directory.
- Chromium: `npx playwright test e2e/error-handling.spec.ts e2e/workout-plan.spec.ts
  e2e/summary-pages.spec.ts e2e/empty-states.spec.ts e2e/api-integration.spec.ts --project=chromium
  --reporter=line`. These are the specs that exercise both export entry points, the error paths and
  the route. No visual spec is needed: error toasts appear in no capture.
- `npx tsc --noEmit`: blocking, and an e2e `.ts` file changes.
- pyright: `npx pyright@1.1.410 --outputjson > artifacts/issue712/pyright.json`, then
  `python scripts/pyright_baseline_diff.py --current artifacts/issue712/pyright.json --baseline
  docs/ci_cd_phase3/pyright-baseline.json`. There is zero headroom, so no net-new diagnostic is
  allowed.
- flake8: the blocking selection from `.github/workflows/ci.yml:119`
  (`--select=E9,F63,F7,F82,F811,E711,E712,F401`).
- Inventory: `python scripts/generate_test_inventory.py`, then `--check`, which must be clean.
- Runtime `/verify` (manual smoke, required for interactive JS):
  1. Launch through `/run-hypertrophy-toolbox` with `DB_FILE` pointing at a scratch copy. Never the
     real database, and `HT_RUNTIME_DIR` alone is not enough.
  2. Add one plan row, then set its `min_rep_range` to `'abc'` in the scratch copy only, the same
     state as `tests/test_exports.py:1079-1088`.
  3. Run Export All Tables on `/workout_plan`. The toast must name the routine and exercise and end
     with `(Request ID: req_…)`, and that ID must appear in `<runtime root>/logs/app.log`.
  4. Restore the row and confirm a clean export still downloads and shows the success toast.
  5. Weekly and Session Summary would 500 on the poisoned row, so check their buttons on the clean
     state only.
- Reviewers: `code-reviewer` (the `routes/**` and `utils/**.py` rows) and `unslop-reviewer`, through
  `/unslop`. `product-risk-reviewer` is not required at code time: no response shape changes, and no
  protected calculation module is touched (QUALITY_GATE.md:46,48).

### Migration notes (for the PR description)

**User-visible changes**
- When Export All Tables (Workout Plan) or Export workout data (Weekly and Session Summary) fails on
  the server, the error toast now shows the server's message, which names the plan rows to fix, plus
  `(Request ID: …)`. The toast stays up for 30 s unless dismissed.
- A network failure, a non-JSON reply or a failed plan check still shows `Failed to export to Excel`.
- The browser console no longer prints the ten Excel-export debug lines.

**Developer-visible changes**
- Removed `should_use_streaming`, `estimate_export_size`, `STREAMING_THRESHOLD`,
  `EXPORT_BATCH_SIZE` and their 8 tests. None had a production reader.
- The `EXPORT_BATCH_SIZE` environment variable had no effect before and has none now. It is no
  longer parsed at import, so a non-integer value no longer raises at startup.
- One export failure writes three log records instead of four.
- Six characterisation tests pin today's filename headers.

**What does not change**
- JSON envelope and binary response shapes; status codes and error codes.
- Export modes: `view_mode` simple/advanced, `/export_summary` and the `/export_large_dataset` types.
- Every filename and the `Content-Disposition` format.
- `MAX_EXPORT_ROWS` and `MAX_FILENAME_LENGTH`.
- `/export_large_dataset`, `exportSummary()` and `/export_workout_log` all remain.
- Calculation logic and the database schema.
- Site 7 (`utils/weekly_summary.py`, unfixed by design; `OPEN_WORK_EXECUTION_PLAN.md:101`).
- Every visual baseline.

### Risks

1. **Server text in a toast.** Routine and exercise names are user-entered and now reach the toast.
   This is safe because the toast renders through `textContent` (`toast.js:294`, contract I4).
   Acceptance criterion 6 records it.
2. **Duration.** If 30 s is rejected, use the default; the acceptance criteria and the Vitest
   arguments change with it.
3. **The e2e case mocks the envelope.** It does not provoke a real server failure. The real envelope
   is pinned by `tests/test_exports.py:1090-1097`, and the runtime check closes the gap.
4. **Contract-removal authority** for AUD-0911 (departure 5).
5. **Count literals drift.** Another PR that moves the Vitest or pytest counts first forces a
   re-derivation at rebase. Regenerate the inventory; never hand-edit it.
6. **The characterisation tests pin two quirks** on purpose (departure 6). A later fix updates them
   deliberately.

### Out of scope

- Adopting automatic streaming selection, or any change to how the workbook is built.
- A Workout Log export button, and relaxing the Export All Tables empty-plan precheck (#754).
- WebKit, Safari or Firefox projects, and deferring `revokeObjectURL`.
- Removing `/export_large_dataset`, `exportSummary()` or `/export_workout_log`, and fixing
  `exportSummary()`'s URL (`APP_FLOW.md:853`).
- Any visual re-baseline.
- Site 7.
- Adding a request ID to class (b): no non-JSON 500 path from `/export_to_excel` is known, because
  the route catches every exception (`routes/exports.py:88-98`).
- AUD-0784 (c), the bare `success_response`, and the other parked cosmetic suggestions.
- Rewriting dated records (`finding1_residual`, `LEFTOVERS`, ADR-010).

### How #712 closes

Closing rule (from the issue): "Close only when each entry has an evidence-backed disposition or
maintained destination." Post this comment when the PR opens. The issue closes when the owner merges
the PR.

```
Dispositions, decided by the planning council under the owner's 2026-12-03 instruction
(quoted in docs/export_deferred_proposals/PLANNING.md). PR #<n> carries the changes; merging it is
the owner's decision.

- AUD-0778 — implemented (#<n>). An Excel export failure toast shows the server message and request ID;
  network/non-JSON/precheck failures keep "Failed to export to Excel".
- AUD-0785 — implemented (#<n>). Ten debug console.log lines removed; the two filename sources
  (server header vs. local UTC date for Volume) are recorded in exports.js and APP_FLOW.md; no rename.
- AUD-0911 — removed (#<n>). should_use_streaming, estimate_export_size, STREAMING_THRESHOLD,
  EXPORT_BATCH_SIZE and their 8 tests. Adoption declined: the streaming route builds the workbook in
  memory first (514 MB vs 531 MB peak at 100,000 log rows).
- AUD-0784 — narrowed (#<n>). Duplicate inner log-and-reraise removed. Bare success_response
  (routes/exports.py:121) and the other cosmetic suggestions stay parked; source:
  https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/archive/2026/grounding-scan/phases/PHASE_09.md:160-188.
- AUD-0786 — closed as characterised (#<n>). Six route tests pin the ASCII-only, sanitised headers for
  special, non-ASCII and path-separator input; four inaccurate comments corrected. No UI path reaches
  either route.
- AUD-0874 — declined under ADR-004. No observed defect; no Safari host. Lead kept here and in the
  plan: both blob downloads revoke the object URL immediately after click (exports.js, volume-splitter.js).
  Reopen only on an observed defect.
- AUD-0940 — not selected; GET /export_workout_log stays dormant (APP_FLOW.md Known discrepancies).
  The log is exported in Export All Tables, which requires a non-empty saved plan (#754 precheck) —
  that gap is recorded, not changed.
- AUD-1229 — closed as measured (table in the plan): linear to 100,000 rows, all 200; ~2.6 s / 105 MB
  at an estimated ten years of logging. No timing test added.
```

Each non-implemented lead therefore has a maintained destination:
- AUD-0874: this document, the #712 comment, and ADR-004's reopening criterion.
- AUD-0940: `APP_FLOW.md:414,855`, `docs/testing_phase2/A11Y_EXCEPTIONS.md:115`, and the comment.
- AUD-1229: the record below and the comment.
- AUD-0784 remainder: the archived phase file and the comment.

### Fact-pack corrections

- The fact pack places `toast.js` `textContent` at `:288`. The assignment is at `:294`; `:288` is a
  comment.
- It lists only `:95` among the false comments in `export_utils.py`. `:98` and `:101` are also false.
- It cites `export_utils.py:6` as advertising the threshold helpers. That line describes
  `stream_excel_response`, which stays. The false part is the memory claim, which also appears at
  `:123-124` and `routes/exports.py:172-175`.
- Its residual list omits `tests/test_exports.py:612-617` (a test docstring that becomes false),
  `docs/DECISIONS.md:142` and `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md:278,475`.
- It omits `docs/REFACTOR_PLAN.md:378-380` (global rule 4).
- It does not report that `OPEN_WORK_EXECUTION_PLAN.md:101` still names the closed #625.
- It does not report the two filename quirks in departure 6.
- Not re-verified here: the count of 59 wrapped `success_response` call sites, and the 81-node
  collection count of `tests/test_exports.py`.

### AUD-1229 measurement record (2026-12-03)

**Method.** Flask test client at `0d5ad663`, Windows 11 host, against a scratch SQLite file. The
real database was never opened.
- Seed: 60 exercises, 60 plan rows, and N `workout_log` rows.
- Latency: the median of 3 wall-clock runs.
- Peak: `tracemalloc` from a fourth run, covering Python allocations only.

| Log rows | `/export_to_excel` s / MB | `/export_workout_log` s / MB | `/export_large_dataset` s / MB |
|---:|---|---|---|
| 1,000 | 0.150 / 6.1 | 0.079 / 3.2 | 0.076 / 5.0 |
| 10,000 | 1.317 / 53.0 | 0.667 / 27.0 | 0.781 / 50.1 |
| 50,000 | 6.218 / 266.0 | 3.353 / 135.8 | 4.181 / 254.1 |
| 100,000 | 12.725 / 531.4 | 6.689 / 271.4 | 8.227 / 513.9 |

**Findings.**
- All runs returned 200 with a non-empty workbook.
- Cost is linear: about 0.13 ms and 5.3 kB of peak allocation per log row for `/export_to_excel`.
- The streaming route does not bound memory.

**Limits.**
- One host and one run set.
- No browser-side time is included.
- Rows were synthetic.
- The plan size was held at 60 rows.

---

## Agent provenance

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `a82a2ca78336db9bb` | Author of Plan v1 (no Section 0). |
| `product-manager` — response matrix + Plan v2 | `a82a2ca78336db9bb` | Author of the matrix and Plan v2. |
| `architecture-reviewer` | `af0dac0d8bdeeca90` | Step 2 reviewer. |
| `test-strategist` | `a63467b074e55b36a` | Step 2 reviewer. |
| `product-risk-reviewer` | `a5a0ce270583aec7b` | Step 2 reviewer. |

**Same product-manager resumed for the matrix + Plan v2?** `yes` (resumed via `SendMessage` to the Plan v1 agent ID `a82a2ca78336db9bb`).

**Evidence gap** — fill in only when continuity cannot be established; otherwise write `none`:
> none

---

## Reviewer findings

*Run [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) step 2 — three agents in parallel. Paste each agent's output verbatim below. Do not summarize. Head each section with the reviewer's agent ID, matching the Agent provenance table.*

### architecture-reviewer (agent `af0dac0d8bdeeca90`)

#### Architecture review: Plan v1, #712 (`docs\export_deferred_proposals\PLANNING.md`)

Seven of the eight entries are fine with small fixes. AUD-0911 is blocking as written. An earlier owner decision (OD10) said to keep these exact helpers, and the plan never mentions it.

The charter checks found nothing:
- No new blueprint, table, JSON route, module or persisted user string.
- No `utils/` → `routes/` import, and nothing new re-exported from `utils/__init__.py`.
- No edit to `app.py`, any `CLAUDE.md`, `.claude/`, `MASTER_HANDOVER.md` or `.gitignore`.
- The plan's files don't overlap the three files currently staged in the checkout for #775.

##### Findings

**1. [BLOCKING] AUD-0911 row, departure 5, PLANNING.md:197 — the plan says there is no other reference outside `docs/archive/`. That is wrong, and it omits an owner decision covering these exact helpers.**
- `d:\development\Hypertrophy-Toolbox-v3-main\docs\REFACTOR_PLAN.md:420`: "OD10 | Retire the exported/tested streaming-threshold helpers no route uses? | **Keep them.**" This sits in the "Owner-decision queue — RESOLVED 2026-07-04" (`:405-407`).
- `:426`: "OD10 requires no WP (keep as-is…)".
- `:347`: "Keep the tested-but-unused export streaming helpers pending OD10; do not call them dead solely because current routes do not select them."
- Risk: the PR would reverse the owner's own recorded decision while its record says nothing else references these helpers, so merging it would not be an informed approval. `docs\ai_workflow\QUALITY_GATE.md:28-30` says an agent's inference of the owner's intent is not an owner approval.
- Fix:
  - Split commit A into A1 (the memory-claim docstring fixes, which ship regardless) and A2 (the removal).
  - In Plan v2, the PR migration notes and the #712 comment, label A2 "supersedes OD10 (REFACTOR_PLAN.md:420) on the 2026-12-03 measurement; drop A2 to keep OD10".
  - Correct line 197, and add `REFACTOR_PLAN.md:347,420,426` to the "not edited" dated-records row.

**2. [non-blocking] Sequence (:273) and departure 5 (:88-89) — "drop any one commit" is not true as built.** Commit E (regenerated inventory, Vitest count literals, CHANGELOG line) is computed over commits A–D, and commit C holds two entries.
- Risk: dropping commit A or B at review turns the required `Test Inventory Drift` check red, and leaves the CHANGELOG line about `EXPORT_BATCH_SIZE` false.
- Fix: say that dropping any commit means regenerating the inventory and editing commit E's lines.

**3. [non-blocking] Migration notes (:338) and AUD-0784 "Done means" (:57) — "three log records instead of four" is true only for failures inside the inner block (`routes\exports.py:63-83`).**
- The AUD-0778 motivating failure (a poisoned rep range) raises in `collect_excel_sheets` at `routes\exports.py:55`: `'abc' + …` at `utils\weekly_summary.py:86`. That is outside the inner `try`, so it writes two records (`:89` and `utils\errors.py:128`) both before and after the change.
- `error_response` also logs `API error: {code} - {message}` without a traceback. It does not log "the same exception", as the Evidence column says.
- Fix: write "a failure during workbook creation writes three records instead of four; failures while collecting data are unchanged."

**4. [non-blocking] Tests, :156 — "That describe's `afterEach` asserts no console errors (`:64-66`)".** `e2e\error-handling.spec.ts:64-66` is an empty `afterEach` ("Don't assert errors"). Departure 3 has the intent right, but this wording reads as the opposite. Fix: "makes no console assertion".

**5. [non-blocking] :55 and :394 say "local UTC date".** `static\js\modules\volume-splitter.js:938` uses `new Date().toISOString().slice(0,10)`, which is the browser's UTC date; the spec at :173-174 already says so. Fix the table row and the #712 comment.

**6. [non-blocking] AUD-0874 is declined "under ADR-004", but ADR-004 doesn't cover this.** `docs\DECISIONS.md:70` "records the *testing* scope only … does not license Chromium-only code in the application itself." Fix: base the decline on "no observed defect and no way to verify it (WebKit stays out of the suite; the owner runs Windows, `:69`)".

**7. [non-blocking] Runtime check step 2 (:313-314) doesn't say how the poisoned row gets written.** Fix: write it through `DatabaseHandler` with `DB_FILE` pointing at the scratch copy, the same write as `tests\test_exports.py:1085-1087`. Don't use an ad-hoc `sqlite3.connect()` whose path could resolve to the real database.

##### Per-entry verdicts

- **AUD-0778: agree.**
  - The server side doesn't change. The route still returns `error_response("EXPORT_FAILED", …, 500)` (`routes\exports.py:94-98`) on failure and the `create_excel_workbook` Response on success, with the same status codes.
  - The fields the plan reads are what `utils\errors.py` emits: `message` (`:118`), `error.message` (`:121`) and `error.requestId` (`:122`). The error envelope has no top-level `requestId`; only the success envelope has one (`:64-66`). So reading `payload.error?.requestId` is correct.
  - `exports.js:52-57` sends no `X-Request-ID`, so the server generates one (`utils\request_id.py:10`). The header (`:44`) and the body carry the same value, which makes the header fallback redundant but harmless.

- **AUD-0785: agree**, with the wording fix in finding 5. Nothing in tests or specs reads the 10 `console.log` lines; a search for their text hits only `exports.js`.

- **AUD-0911: change**, as set out in finding 1.
  - The census checks out. Production references exist only in `utils\config.py:51,57` and `utils\export_utils.py:20,453-481`. Test references are in `tests\test_config.py:127-157` and `tests\test_exports.py:23-24,284-306`.
  - Nothing references them in `routes\`, `app.py`, `scripts\`, `templates\`, `static\`, `e2e\` (including the `e2e\scripts` that import `utils.config`), `.github\workflows\` or `Hypertrophy-Toolbox.spec`.
  - `utils\__init__.py` is a docstring only, and `tests\test_utils_package.py:54` checks that it has no `__all__`. No test reads the config module dynamically.
  - `utils\export_service.py:13` imports `MAX_EXPORT_ROWS` through `export_utils`. The plan keeps that name in the `:20` import, so this still works.
  - On authority: the plan's reading of rule 4 (`REFACTOR_PLAN.md:378-380`) holds in form, because it names the contract and the migration impact and the owner merges. But OD10 is the decision that actually governs here. The new measurement is real new evidence; OD10's position was only that no route selecting them is not enough. The council can recommend the reversal, but it has to be shown to the owner as a supersession.

- **AUD-0784: agree**, with the log-count fix in finding 3. A bare `raise` passes the same exception object on, and `suppressed_for` is just an `isinstance` check (`utils\rep_range_integrity.py:84-92`). No test matches the inner log message.

- **AUD-0786: agree, with a change to the assertions.**
  - I traced all three inputs through `export_utils.py:49,53,56,93,99,102`, and the plan's expected headers are right for both routes.
  - The real contract is that no `"`, `;`, `<`, `>`, path separator or non-ASCII character reaches `filename="…"` (`.claude\rules\routes.md`, "Filename sanitization").
  - The doubled underscore and the dropped route prefix are accidents. The prefix drops because `:49` splits the whole composed name, not just the user's field.
  - Have each test assert the safety rule as the contract, and keep the exact quirk strings only as clearly labelled characterisation. That way a later fix, or later removal of these routes under rule 4, doesn't treat the quirks as contract.

- **AUD-0874: agree to decline**, but change the stated reason (finding 6).

- **AUD-0940: agree.** It is consistent with:
  - `APP_FLOW.md:414,855`, which records the route as registered with no UI caller;
  - `REFACTOR_PLAN.md:331-332`: "No frontend caller" is not proof that a route is dead;
  - `docs\testing_phase2\A11Y_EXCEPTIONS.md:115`, which already calls the missing button "a product gap" that would carry a 12-capture re-baseline.

- **AUD-1229: agree.** The 514 MB vs 531 MB result follows from the code: the "streaming" path builds the whole workbook in a `BytesIO` first (`export_utils.py:138-139`).

##### Plan claims checked
- **Wrong:** :197 (finding 1), :156 (finding 4), :57/:338 (finding 3), :55/:394 (finding 5), :88-89/:273 (finding 2), and the reason given at :59 (finding 6).
- **Correct:** every other file:line I checked against the source:
  - `routes\exports.py` 55-98, 121, 141-183;
  - `export_utils.py` 6, 20, 28-102, 123-124, 138-139, 399, 453-500;
  - `config.py` 48-57;
  - `errors.py` 115-139;
  - `request_id.py:40-44`;
  - `rep_range_integrity.py:67,216-241`;
  - `toast.js:253,279-281,294`;
  - `backup-center.js:536-537`;
  - `exports.js` (all cited lines, including the 10 `console.log` lines);
  - `exports.test.js` 29-30, 38-66, 85-93;
  - `test_exports.py` 23-24, 200-201, 284-306, 612-617, 793-839, 1079-1097;
  - `test_config.py` 127-157;
  - `test_vitest_inventory_contracts.py:61,66`;
  - `weekly_summary.py:248`;
  - `export_service.py` 6-7, 327-332, 421, 433;
  - `workout_log.py:163-176`;
  - `APP_FLOW.md` 373, 414, 643, 853, 855;
  - `DECISIONS.md:66-71`;
  - `REFACTOR_PLAN.md:378-380`;
  - `ci.yml:119`.
- **The new `:807` docstring wording is accurate.** Werkzeug's test client pulls the first chunk inside `client.post` (`.venv\Lib\site-packages\werkzeug\test.py:1286-1290`), so the whole workbook is built during the measured call.
- **Not verified:** the #712 issue text (including the AUD-0784 condition quote), #754, whether #773/#774 added CHANGELOG entries, the measurement numbers, and the count of 59 `success_response` call sites.

BLOCKING — limited to AUD-0911 (OD10 is not mentioned); the other seven entries are SOUND WITH CHANGES.

### test-strategist (agent `a63467b074e55b36a`)

#### Test-strategist review: Plan v1 for #712 (`d:\development\Hypertrophy-Toolbox-v3-main\docs\export_deferred_proposals\PLANNING.md`)

**Bottom line:** one blocking finding. AUD-0911 deletes four symbols and their 8 tests, but a standing owner decision says to keep exactly those helpers. The plan never cites that decision. Every other entry is sound once the non-blocking changes below are applied.

##### Required gates
- **pytest:** the plan's full suite is an allowed superset, not a requirement. The minimum set is:
  - `tests\test_exports.py` (route row) and `tests\test_app_factory.py` (blueprint registration).
  - `tests\test_config.py`.
  - `tests\test_vitest_inventory_contracts.py`: four of its tests break on a Vitest case change (`test_vitest_totals_are_pinned`, `test_vitest_per_file_counts_are_pinned`, `test_markdown_totals_row_is_pinned`, `test_markdown_lists_every_vitest_file_with_its_count`).
  - Every test file the targeted search finds. I confirmed the plan's "harness + 26 test files".
- **Vitest:** `exports.test.js`, then `npm run test:js` (it runs `vitest run`, `d:\development\Hypertrophy-Toolbox-v3-main\package.json:9`).
- **e2e (Chromium):** the plan's five specs (`error-handling`, `workout-plan`, `summary-pages`, `empty-states`, `api-integration`), plus `validation-boundary.spec.ts` and `accessibility.spec.ts`. The toast change is an error-state change, and the error-state row of the feature map (`d:\development\Hypertrophy-Toolbox-v3-main\docs\ai_workflow\QUALITY_GATE.md:149`) names those two as well.
- **Other required gates:**
  - `npx tsc --noEmit`: it checks only `e2e/**/*.ts` (`d:\development\Hypertrophy-Toolbox-v3-main\tsconfig.json:13`), and an e2e spec changes.
  - The pyright baseline diff. Diagnostics are matched by file, rule, severity and message, not by line (`d:\development\Hypertrophy-Toolbox-v3-main\scripts\pyright_baseline_diff.py:70-86`), and no touched file has a baseline entry. Shifting lines is harmless; only new code can add a diagnostic.
  - flake8 with the blocking selection (`d:\development\Hypertrophy-Toolbox-v3-main\.github\workflows\ci.yml:119`).
  - Regenerate the test inventory, then run `--check`.
  - A runtime `/verify`, covered below.
- **Not needed:**
  - `/build-css` and the visual specs: no template, SCSS or CSS changes.
  - `/verify-suite`: the derived test set is not empty.
  - The `== 25` pin (`d:\development\Hypertrophy-Toolbox-v3-main\tests\test_playwright_shard_launcher_contracts.py:67`): it counts spec *files*, and none is added.
  - Any other per-spec or total pin: a search for 876, 1132 and 5178 finds them only in `docs\test_inventory\`.

**Count changes as written:**
- pytest: 5178 → 5176 (`test_exports.py` 81 → 77 → 83, `test_config.py` 20 → 16).
- Vitest: 273 → 278 (`exports.test.js` 4 → 9).
- Playwright: 1132 → 1133 (`error-handling.spec.ts` 12 → 13; required gate 876 → 877).
- Hard waits: stay at 72.

**Count changes if AUD-0911 is kept (B1):** pytest 5178 → 5184 (`test_exports.py` 87, `test_config.py` stays at 20).

##### Existing coverage
- **`static\js\modules\exports.js`**
  - `exports.test.js:38-66`: success path and server filename.
  - `exports.test.js:68-83`: empty-plan warning.
  - `exports.test.js:85-93`: failed precheck (class d).
  - `error-handling.spec.ts:162-196`: network abort (class c).
  - `workout-plan.spec.ts:1821-1838` and `summary-pages.spec.ts:644-673`: both real entry points.
  - `empty-states.spec.ts:54-77`: empty plan.
- **`routes\exports.py`**
  - `test_exports.py:40-55` and `:1090-1097`: the outer handler's 500 path.
  - `test_exports.py:645-676` and `:877-882`: `/export_large_dataset` and `/export_summary`.
  - `api-integration.spec.ts:532`.
- **`utils\export_utils.py`**: `test_exports.py:183-281` (filename helpers) and `:793-839` (memory safety and row cap).
- **`utils\config.py`**: `test_config.py:114-157`.

##### Coverage gaps
- **AUD-0784:** no test covers an exception raised inside the block being de-indented (`d:\development\Hypertrophy-Toolbox-v3-main\routes\exports.py:63-83`). Both existing 500 tests fail earlier, inside `collect_excel_sheets` at `:55`. Add one parametrised test in `tests\test_exports.py` with two cases:
  - Monkeypatch `routes.exports.create_excel_workbook` to raise, then assert 500 and `EXPORT_FAILED`.
  - Make it return an empty-data response (the `:66-68` branch).
  - Recommended, not blocking.
- **AUD-0778:** the planned five Vitest cases and one e2e case cover classes a–d. Nothing else is required.
- **AUD-1229:** no new test needed.

##### Conftest / fixture work
- None. No blueprint or table is added.

##### Per-entry verdicts

| Entry | Verdict | Reason and evidence |
|---|---|---|
| **AUD-0778** | **Agree** | **Both pins survive.**<br>• `d:\development\Hypertrophy-Toolbox-v3-main\e2e\error-handling.spec.ts:171` aborts the request with `'timedout'`, so `fetch` rejects (class c). The call keeps two arguments, and with no request ID `toast.js:279-281` appends nothing. `:193` stays exact.<br>• `exports.test.js:86` rejects the precheck (class d). `toHaveBeenCalledWith` compares the argument arrays including their length, so any third argument fails `:92`. Departure 2 is right.<br>**Fixture per spec:**<br>• `error-handling` uses the legacy `./fixtures` (`:10`). Its `Server Error Handling` `afterEach` is a no-op (`:64-66`), so the new case has no console check.<br>• `workout-plan` (`console-guard`, `:16`), `summary-pages` (mixed, `:14-15`), `empty-states` (legacy, with `assertNoErrors` at `:50-52`) and `accessibility` (`console-guard`, `:13`) only run the success, empty-plan or menu-order paths. None reaches a branch that calls `console.error`.<br>• So neither the server-message toast nor the kept `console.error` lines can fail a guarded spec.<br>**30-second duration:** only class (a) gets it. No existing spec reaches class (a): the only `/export_to_excel` route mock is the class-c abort at `:169`, and no spec waits for `#liveToast` to hide after an export. No problem. |
| **AUD-0785** | **Agree** | Nothing pins the removed text. A search for every removed `console.log` string across `e2e`, `tests` and `static` finds only `exports.js` itself. The allowlist at `volume-splitter.spec.ts:117` matches `volume-splitter.js:945`, a different module that does not change. Both console guards ignore anything that is not an error (`console-guard.ts:112`, `fixtures.ts:28`). |
| **AUD-0911** | **Change** — keep the four symbols and their 8 tests; do only the docstring truth fixes. Remove only if the owner explicitly supersedes OD10. | Owner decision OD10 (`d:\development\Hypertrophy-Toolbox-v3-main\docs\REFACTOR_PLAN.md:420`, `:426`; also `:347-348`) reads: "Retire the exported/tested streaming-threshold helpers no route uses? — **Keep them.**" No later document revisits it.<br>The plan cites rule 4 (`:378-380`) but not OD10. A general delegation does not show the owner meant to reverse a specific recorded ruling (`QUALITY_GATE.md:28-30`, `:36-38`). See B1.<br>On the test side the plan is correct:<br>• Removed: `TestExportSizeEstimation`'s 4 tests (`test_exports.py:284-306`) and `test_config.py` `:127-130`, `:132-135`, `:142-145`, `:153-157`.<br>• No other file imports the symbols (repo-wide search: only those two test files, `export_utils.py:20,453-481` and `config.py:51,57`).<br>• Resulting counts: 16 and 83. |
| **AUD-0784** | **Agree** | Control flow stays the same. Add the route-level test from Coverage gaps, and narrow the log-count migration note (N4). |
| **AUD-0786** | **Agree** | All six expected headers check out.<br>• `'Total<script>"; x=1'` becomes `Total_script___ x_1`, which collapses to `Total_script_x_1` (`export_utils.py:53,56`).<br>• `Café אימון`: `\w` keeps both words, giving `Café_אימון`. The ASCII step (`:99`) then drops them, leaving `Caf__`.<br>• `../../etc/passwd`: `:49` keeps only the last path segment, giving `passwd_<ts>.xlsx` for both routes.<br>Unrecognised values:<br>• `method` is ignored by the calculation (`weekly_summary.py:248`). On an empty database the route returns a `No Data` sheet (`export_utils.py:341-348`) with status 200.<br>• An unknown `type` matches no branch (`export_service.py:421,433,461`). XlsxWriter then adds `Sheet1` itself (`d:\development\Hypertrophy-Toolbox-v3-main\.venv\Lib\site-packages\xlsxwriter\workbook.py:758-760`), so the response is 200 with a valid workbook. That answers the plan's open question, and the test can pin it.<br>I found no wrong expectation. |
| **AUD-0874** | **Agree** | ADR-004 closes the browser matrix (`d:\development\Hypertrophy-Toolbox-v3-main\docs\DECISIONS.md:70-71`), so no test is possible. The lead (`exports.js:89-92`, `volume-splitter.js:940-941`) is confirmed. |
| **AUD-0940** | **Agree** | The route is tested (`d:\development\Hypertrophy-Toolbox-v3-main\tests\test_workout_log_routes.py:676-751`). `visual.spec.ts:16` captures `/workout_log`, and `d:\development\Hypertrophy-Toolbox-v3-main\docs\testing_phase2\A11Y_EXCEPTIONS.md:115` independently records that the button would force a 12-capture re-baseline. |
| **AUD-1229** | **Agree** — close as measured, no timing test | The existing tests already guard without wall-clock timing:<br>• tracemalloc peak under 100 MB (`test_exports.py:806-823`). The plan's own measurement puts it near 5 MB, so there is wide headroom.<br>• The `MAX_EXPORT_ROWS` cap (`:825-839`).<br>A query-count test would catch a per-row query regression, but nothing suggests that risk, so I would not add one. |

##### Plan claims I found wrong
1. **`PLANNING.md:155-157`:** says the `Server Error Handling` `afterEach` "asserts no console errors (`:64-66`)". It is a deliberate no-op ("Don't assert errors"), under the legacy fixture. Departure 3 states the intent correctly.
   - The claim that Chromium logs an error for the mocked 500 is unverified and doesn't matter: the legacy filter drops `Failed to load resource` (`fixtures.ts:36`).
   - The kept `console.error` is the real hazard. It would fail `Double-Click Prevention` (`:206-208`) or any `console-guard` block.
2. **`PLANNING.md:197`:** "no other reference outside `docs/archive/`" is false. `REFACTOR_PLAN.md:347-348`, `:420` and `:426` describe these helpers. The search matched symbol names only.
3. **Departure 5 and Fact-pack corrections:** the authority analysis leaves out OD10.
4. **`PLANNING.md:338`:** "three log records instead of four" is true only for exceptions raised inside the inner `try` (`routes\exports.py:63-83`). A failure in `collect_excel_sheets` (`:55`) logs twice, both before and after the change.
5. **`PLANNING.md:55`:** "a local UTC date" is wrong. `toISOString()` gives the browser's UTC date, as `:173` correctly says later.
6. **`PLANNING.md:253`:** the docstring range is `:4-9`, not `:4-8`.

Every other file:line claim I checked was accurate, including all the AUD-0786 line numbers.

##### Findings
- **B1 (blocking, AUD-0911 only).** As written, the plan deletes a contract and 8 tests that the owner ruled to keep (OD10). Either resolution works:
  - Keep the helpers and land only the docstring fixes (`export_utils.py:6`, `:123-124`, `routes\exports.py:172-175`, `test_exports.py:807`). The `export_service.py:6-7` text then stays true.
  - Or name the OD10 reversal in the PR, so the owner's merge confirmation covers it knowingly, and add a dated note at `REFACTOR_PLAN.md:420`.
- **N1:** fix the wording from claim 1. Optionally, have the e2e case assert that no download starts.
- **N2:** add `validation-boundary.spec.ts` and `accessibility.spec.ts` to the local run. Both are already in the required CI set, so nothing is lost at merge.
- **N3:** add the AUD-0784 route test (see Coverage gaps).
- **N4:** narrow the log-count migration note (claim 4).
- **N5:** "drop any commit" needs two fixes:
  - Move the docstring fixes out of commit A.
  - State that dropping A, B or C means regenerating the inventory, and for C also reverting the Vitest count literals.
- **N6:** give every non-ok Vitest mock `headers: new Headers()`. Otherwise the tests depend on the order in which the implementation reads the request ID.
- **N7 (AUD-0786 tests):**
  - Use explicit ASCII `ids=`.
  - Expect noise on Windows. The `app.log` handler has no `encoding=` (`d:\development\Hypertrophy-Toolbox-v3-main\utils\logger.py:48-52`), so logging the Hebrew input will likely print a "Logging error" message. The test still passes. `'Café ü'` produces the same `Caf__` quirk without the noise.
  - Optionally pin `Sheet1` for the unknown `type`.
- **N8 (optional):** put markup into the e2e toast message to cover acceptance criterion 6 end to end. It is already covered at unit level (`toast.test.js:311-312`).

##### Runtime `/verify`
**Required.** The rule is "User-visible runtime changes require `/verify`" (`d:\development\Hypertrophy-Toolbox-v3-main\docs\ai_workflow\AUTONOMY.md:105`), and the frontend JS row adds "manual smoke if interactive" (`QUALITY_GATE.md:50`). The plan's five steps satisfy it; step 4 serves as the extra nearby check.

##### Known exceptions
- The only canonical known exception, `e2e/program-backup.spec.ts:79`, is not in this plan's spec set.
- From local memory, not canonical: three Volume fixture cases go red under `-n 8` from an `app.log` rotation race but pass alone, and `test_open_terminal_child_payload_sets_target_runtime_before_use[pwsh]` fails locally only.

##### Verdict
The targeted gates are sufficient. Full pytest is an allowed superset, and `/verify` is required.

BLOCKING — on B1 (AUD-0911 vs OD10) only; with either B1 resolution the plan is SOUND WITH CHANGES.

### product-risk-reviewer (agent `a5a0ce270583aec7b`)

I checked the plan's file:line citations against the current checkout. None of the cited source files has uncommitted changes. Apart from the four claims flagged in findings 1, 2, 3 and 7, every citation I checked matched the source. I did not check `docs/README.md:50-74` or the Vitest/inventory counts, which belong to `test-strategist`. I could not read issue #712 itself, so its wording comes from `d:\development\Hypertrophy-Toolbox-v3-main\artifacts\issue712\FACTS.md`. None of the findings is blocking: none names a concrete loss, wrong result or blocked operation.

#### Findings

**1. AUD-0911 / departure 5: the authority check misses OD10, the owner's explicit decision to keep these helpers.** Non-blocking.
- Invariant at risk: CLAUDE.md §1 Refactor invariant (migration notes); REFACTOR_PLAN global rule 4; the "find who imposed X" lesson.
- Evidence: `d:\development\Hypertrophy-Toolbox-v3-main\docs\REFACTOR_PLAN.md:420` says: "OD10 | Retire the exported/tested streaming-threshold helpers no route uses? | **Keep them.**" (owner, 2026-07-04). `:347` and `:426` repeat it. The plan cites only rule 4 (`:378-380`), so its line 197 claim ("no other reference outside docs/archive/") is wrong.
- Risk: the owner could merge a reversal of their own recorded decision without the PR naming it. REFACTOR_PLAN.md would still say "Keep them" about deleted code.
- Fix: in departure 5, the developer-visible migration notes and the #712 comment, say OD10 is being reversed because of new evidence (the workbook is built in memory first; 514 vs 531 MB). Add REFACTOR_PLAN.md:347,420 to the "not edited — dated records" row, or annotate them with a date.
- Is the delegation enough? #712 itself says "Owner chooses removal versus adoption" (`FACTS.md:141-142`). Taking the quoted instruction at face value (I cannot verify it myself), it covers this choice once OD10 is named. Keeping AUD-0911 as a separate, droppable Commit A is the right safety valve.

**2. AUD-0940 "Done means" / departure 7: the gap is not recorded where the plan says it is.** Non-blocking.
- Evidence: `d:\development\Hypertrophy-Toolbox-v3-main\docs\product\APP_FLOW.md:414` and `:855` only say the route has no caller. Neither mentions the empty-plan precheck. The Artifacts row for APP_FLOW.md edits only `:373` and `:643`. So plan lines 60 and 416 are wrong.
- Risk: once #712 closes, a user who clears the plan but keeps the log has no UI way to export it. The only record would be a comment on a closed issue.
- Fix: add `:414` to the Artifacts row with one sentence. With an empty saved plan, Export All Tables refuses (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\exports.js:39-42`). Opening `GET /export_workout_log` directly in the browser still downloads the log (`d:\development\Hypertrophy-Toolbox-v3-main\routes\workout_log.py:163-172`). Recording that free workaround is the main user value of this entry.

**3. Goal and user-visible migration notes: "names the plan rows to fix" overclaims.** Non-blocking.
- Evidence: rows are named only when `scan_rep_ranges` finds a non-numeric rep value (`d:\development\Hypertrophy-Toolbox-v3-main\routes\exports.py:93-96`, `d:\development\Hypertrophy-Toolbox-v3-main\utils\rep_range_integrity.py:228-229`). A database error skips the scan (`:84-92`), and every other failure returns only the base sentence. On the Summary pages, a bad row already crashes the page itself, so the toast there never names rows.
- Risk: the CHANGELOG and APP_FLOW text built from these notes would promise row names that most failures won't show.
- Fix: "…shows the server's message (which names the plan rows to fix when an invalid rep range caused the failure) and its request ID."

**4. Developer-visible migration notes: "one export failure writes three log records instead of four" is true for one failure type only.** Non-blocking.
- A failure inside `create_excel_workbook` goes from 4 records to 3. The empty-workbook `ValueError` (`exports.py:68`) goes from 3 to 2. The invalid-rep-range failure in `collect_excel_sheets` (`:55`) never enters the inner `try`, so it stays at 2.
- Fix: "A failure while building the workbook logs one record fewer."

**5. Artifacts row for `d:\development\Hypertrophy-Toolbox-v3-main\docs\OPEN_WORK_EXECUTION_PLAN.md:101`: pointing it at #712 recreates the stale pointer it fixes.** Non-blocking.
- #712 closes on merge, so the row would again name a closed issue as owner.
- Fix: rewrite the row as a closure record ("#625 → #712, dispositioned by PR #n; open leads in `docs/export_deferred_proposals/PLANNING.md`; site 7 stays unfixed by design and the UI cannot reach it"). That also gives the AUD-0874, AUD-0940 and AUD-0784 leads a maintained home.

**6. `d:\development\Hypertrophy-Toolbox-v3-main\docs\UI_SCENARIOS_GAP_ANALYSIS.md` still lists three of these entries as open.** Non-blocking.
- `:250-252` lists filename special characters, large-dataset export and Safari Blob handling as risks. `:324-325` keeps them in the backlog. This is a live tracking document (`:3-5`), and the plan does not mention it.
- Risk: the same re-proposal loop departure 4 is trying to stop.
- Fix: annotate those rows with the #712 outcome, or add the file to the "not edited" row with a reason.

**7. Tests, e2e bullet: the `:64-66` description reads backwards.** Non-blocking. The `afterEach` in `d:\development\Hypertrophy-Toolbox-v3-main\e2e\error-handling.spec.ts:64-66` makes no assertion ("Don't assert errors"). The plan says it "asserts no console errors". Departure 3 describes it correctly.

**8. The runtime check names one row, but the worst case is five long rows shown for 30 s.** Non-blocking.
- The worst-case message is about 650 characters. The toast font is 1.1rem (`d:\development\Hypertrophy-Toolbox-v3-main\static\css\components.css:2466-2467`), it is anchored to the bottom (`:2787-2790`), and on narrow screens it is the viewport width minus 30 px (`:4762-4765`).
- At 360 px that is roughly 24 lines, which can push the opening words "Failed to export data to Excel…" above the top of the screen.
- Fix: add one runtime step with six bad rows and long routine names at 360 px. If the top is clipped, record it as a limitation. The plan-to-log toast already shows text this long.

**9. AUD-1229 closing comment: "~2.6 s / 105 MB" reads as a 105 MB file.** Non-blocking. 105 MB is peak Python memory measured by `tracemalloc`. The workbook itself would be about 2.5 MB (`d:\development\Hypertrophy-Toolbox-v3-main\artifacts\issue712\MEASUREMENT.md:18`). Write "105 MB peak memory".

#### Per-entry verdicts

**AUD-0778: agree (implement), and agree with 30 s.**
- **Value:** this finishes the work `d:\development\Hypertrophy-Toolbox-v3-main\docs\finding1_residual\PLANNING.md:87,124` deliberately deferred to a `static/**` packet. The five-row cap was chosen for exactly this toast (`rep_range_integrity.py:64-67`; finding1 `:138`).
- **Exposure:** the message is a fixed sentence, plus routine and exercise names from the database, plus fixed validation strings (`d:\development\Hypertrophy-Toolbox-v3-main\utils\workout_validation.py:23-133`). No exception text, traceback, file path or SQL can reach it. The toast shows only what the JSON body already carries, and it renders through `textContent` (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\toast.js:294`).
- **Copy:** the composed toast reads acceptably: "Failed to export data to Excel. Please try again. Invalid rep range on: … (Minimum reps must be a finite number.). Fix these in the Workout Plan editor. (Request ID: req_…)". "Please try again" sits a little oddly next to "Fix these", and ".)." is awkward. Both are existing, signed-off server text (finding1 `:556-563`) pinned by `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_exports.py:51` and `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_rep_range_integrity.py:399,516`. Leave them alone here. The "(Request ID: …)" suffix matches every other error toast (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\fetch-wrapper.js:231`).
- **Duration:** other error toasts use 3 s by default (`toast.js:253`), 6 s in Volume Splitter (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\volume-splitter.js:721`) and 8 s in Backup (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\backup-center.js:711`). The only other toast that names rows, Backup restore, uses 30 s (`backup-center.js:536`).
  - The toast has a close button (`d:\development\Hypertrophy-Toolbox-v3-main\templates\base.html:166-170`), and any later toast replaces it.
  - Use 30 s whenever the server sends a message; the client should not parse server text to decide.
  - Record but don't fix one inconsistency: the plan-to-log toast with the same row text stays at 3 s (`exports.js:110-120`).
- **Site 7:** untouched. Nothing edits `utils/weekly_summary.py`. On the Excel path the weekly calculation fails (`d:\development\Hypertrophy-Toolbox-v3-main\utils\export_service.py:336`) before `calculate_isolated_muscles_stats` runs (`:382`), so the toast reports that failure and can never show site 7's wrong number.
- **Server-detail boundary:** finding1 recorded the Excel toast as deferred, not rejected. `OPEN_WORK_EXECUTION_PLAN.md:101` requires the `static/**` packet to keep its own gates, and the plan runs the Frontend JS row's gates.

**AUD-0785: agree.** The debug logs are developer-only, and `console.error` plus the toast's request ID keep the useful diagnostics. The filename notes are accurate (`routes/exports.py:58` uses host local time; `volume-splitter.js:938` uses the UTC date). The e2e pins check only the pattern, so recording without renaming costs nothing.

**AUD-0911: agree with removal; change: name OD10 as reversed (finding 1).** There is no product risk. Nothing reads `EXPORT_BATCH_SIZE` outside its definition (`d:\development\Hypertrophy-Toolbox-v3-main\utils\config.py:51`), and no user document lists it. Removing it also removes a startup crash on a non-numeric value. The measurement supports the call: the "streaming" route builds the whole workbook in memory first (`d:\development\Hypertrophy-Toolbox-v3-main\utils\export_utils.py:138-139,165-173`) and peaks at 514 MB against 531 MB.

**AUD-0784: agree.** AUD-0778 already edits this handler, which meets the issue's condition. Control flow is unchanged and nothing changes for the user. Only the log-count wording needs fixing (finding 4).

**AUD-0786: agree.** No UI path puts user text in a filename. I worked out all six expected headers from `export_utils.py:49,53,56,93,99,102`, and they match the plan's table, including the doubled underscore and the dropped prefix. Pinning these quirks on two routes with no caller is fine, since the class docstring says so.

**AUD-0874: agree.** No defect has been observed, and there is no Safari host (`d:\development\Hypertrophy-Toolbox-v3-main\docs\DECISIONS.md:69-71`). Strictly, ADR-004 closes the test matrix, not code changes. The decline really rests on "no observed defect and no Safari user", and the plan states both.

**AUD-0940: agree with "not selected; keep the route". Change: record the gap and the workaround (finding 2).**
- **Low value:** the log already ships in Export All Tables whenever a plan exists (`export_service.py:327-332`), and the startup auto-backup protects the data.
- **Real cost:** a button changes the 12 workout-log screenshots (6 per platform; `d:\development\Hypertrophy-Toolbox-v3-main\docs\testing_phase2\A11Y_EXCEPTIONS.md:115`). It needs the owner's by-eye sign-off, and no CI path produces the Windows baselines.
- Relaxing the #754 empty-plan check is a separate decision.

**AUD-1229: agree (close as measured).**
- **Measurement:** cost is linear (about 0.13 ms and 5.3 kB per log row), and every run returned 200 up to 100,000 rows. Even five times the ten-year estimate stays near 13 s and still succeeds.
- **No follow-up issue needed.** The one user-facing risk is that Export All Tables shows no busy indicator: it uses a raw `fetch`, and the plan check passes `showLoading:false` (`exports.js:26-30`).
- After years of data that wait is 2–3 s, and a second click downloads two files. If wanted, add it as one line in the #712 comment and reopen on real-use evidence.

#### Invariants
- **Calculations:** none of `effective_sets`, `weekly_summary`, `session_summary`, `progression_plan`, `volume_*` or `_fatigue/**` is edited. `export_service.py` gets a docstring edit only.
- **Schema and contracts:** no schema change. No change to response shape, status or error code (`d:\development\Hypertrophy-Toolbox-v3-main\utils\errors.py:115-125`; the client just reads more of the body). No change to export modes or filenames, no visual baseline change, and no navigation or layout change.
- **Local-first:** the request ID is generated locally (`d:\development\Hypertrophy-Toolbox-v3-main\utils\request_id.py:8-10,33-34`). Nothing adds telemetry, accounts or sync.
- **Terminology:** "Export All Tables" and "Export workout data" match the buttons (`d:\development\Hypertrophy-Toolbox-v3-main\templates\workout_plan.html:22`, `d:\development\Hypertrophy-Toolbox-v3-main\templates\partials\_summary_panels.html:21`).
- **Migration notes:** accurate apart from findings 3 and 4 and the missing OD10 line (finding 1).

SOUND WITH CHANGES

---

## Response matrix

Every finding gets a row. "Defer" requires a one-line reason and a note in `MASTER_HANDOVER.local.md`.

Verdicts:
- `architecture-reviewer`: BLOCKING, on AUD-0911 only.
- `test-strategist`: BLOCKING, on AUD-0911 only.
- `product-risk-reviewer`: SOUND WITH CHANGES.

The orchestrator set the dispositions below. Every row is **accept** unless marked otherwise. No
finding is deferred.

**How the AUD-0911 split was resolved.**
- The owner recorded OD10 on 2026-07-04: "Retire the exported/tested streaming-threshold helpers no
  route uses? | **Keep them.**" (`docs/REFACTOR_PLAN.md:420`; also `:347-348`, `:426`).
- The council split on it:
  - `architecture-reviewer` and `product-risk-reviewer` would remove the helpers, provided the PR
    names OD10 as superseded.
  - `test-strategist` and the advisory consult would keep them unless the owner explicitly supersedes
    OD10.
- The council rule is "Reviewers disagree → user decides" (`.claude/commands/council-plan.md:79`).
- The owner's general delegation does not show they meant to reverse a specific ruling they recorded
  themselves.
- Plan v2 therefore keeps the helpers and offers removal to the owner as a one-sentence follow-up.

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| F1 [BLOCKING]: AUD-0911 omits owner decision OD10 (`REFACTOR_PLAN.md:420`), and the v1 claim "no other reference outside `docs/archive/`" is false | architecture-reviewer | accept, resolved as **keep** | The four symbols and 8 tests are untouched, and only the docstring truth fixes ship. OD10 (`REFACTOR_PLAN.md:347,420,426`) is cited as the governing record. The false claim is corrected, and departure 5's rule-4 argument for removal is dropped. Removal is offered to the owner as a separate follow-up. |
| F2: "drop any one commit" is untrue, because commit E is computed over A–D and commit C holds two entries | architecture-reviewer | accept | One commit per entry stays (AUD-0778 and AUD-0785 share one). The Sequence states that dropping a commit means regenerating the inventory and, for the AUD-0778 commit, reverting the Vitest literals. The AUD-0911 docstring fixes fold into the docs/truth commit. |
| F3: "three log records instead of four" holds only for failures inside the inner block, and `error_response` logs without a traceback | architecture-reviewer | accept | New wording: "A failure while building the workbook logs one record fewer; failures while collecting data are unchanged." The AUD-0784 Evidence cell is corrected. |
| F4: the `afterEach` at `:64-66` was described as asserting no console errors | architecture-reviewer | accept | It now reads "makes no console assertion", and the legacy fixture's `Failed to load resource` filter (`e2e/fixtures.ts:36`) is noted. |
| F5: "local UTC date" | architecture-reviewer | accept | Changed to "the browser's UTC date" everywhere, including the #712 comment. |
| F6: ADR-004 records testing scope only, so it cannot be the basis for declining a code change | architecture-reviewer | accept | The AUD-0874 decline now rests on "no observed defect, no Safari host, and no way to verify a change". ADR-004 is cited only to explain why no automated WebKit check exists. |
| F7: the runtime check did not say how the poisoned row is written | architecture-reviewer | accept | It is written through `DatabaseHandler` with `DB_FILE` pointing at the scratch copy, the same write as `tests/test_exports.py:1085-1087`. Never an ad-hoc `sqlite3.connect()`. |
| AUD-0786 note: assert the safety rule as the contract and keep the quirks as labelled characterisation | architecture-reviewer | accept | Each test asserts the safety rule as the contract. Separately, and labelled as characterisation only, it asserts the exact quirk string. |
| AUD-0778 note: the header fallback is redundant but harmless | architecture-reviewer | accept (observation) | No change. The fallback stays because it costs nothing and covers an envelope without `requestId`. |
| B1 [BLOCKING]: AUD-0911 deletes a contract that OD10 says to keep | test-strategist | accept, resolved as **keep** (B1's first option) | Same as F1. The counts are recomputed (Plan v2 counts). |
| Claim 1 / N1: wording of the `afterEach`; assert that no download starts | test-strategist | accept | Wording fixed. The e2e case asserts that the toast is visible, its exact text, and that no download starts. |
| Claim 2: the false "no other reference" claim | test-strategist | accept | Corrected (see F1). |
| Claim 3: the departure 5 authority analysis leaves out OD10 | test-strategist | accept | Rule-4 argument dropped, and OD10 is cited as governing. |
| Claim 4 / N4: log-count note | test-strategist | accept | Narrowed (see F3). |
| Claim 5: UTC wording | test-strategist | accept | See F5. |
| Claim 6: the contract docstring range is `:4-9` | test-strategist | accept | The Artifacts row cites `:4-9`. |
| N2: add `validation-boundary.spec.ts` and `accessibility.spec.ts` | test-strategist | accept | The local Chromium run is now seven specs. |
| N3: no test covers an exception raised inside the de-indented block | test-strategist | accept | One parametrised pytest with two cases is added (AUD-0784 spec). |
| N5: commit droppability | test-strategist | accept | See F2. |
| N6: every non-ok Vitest mock supplies `headers` | test-strategist | accept | Spec requires `headers: new Headers(...)` on every non-ok mock. |
| N7: ASCII `ids=`; use `'Café ü'` instead of Hebrew; pin the unknown `type` | test-strategist | accept | ASCII ids; `'Café ü'` input; 200 pinned for the unknown `type`. A fourth input, the CRLF header-injection string, was confirmed by the orchestrator, giving 8 nodes. |
| N8: put markup in the e2e toast message | test-strategist | accept | The e2e envelope message contains markup and is asserted as literal text. |
| Gates note: full pytest is an allowed superset, not the minimum | test-strategist | accept | The minimum set is named. The full suite runs in CI, which is the pytest gate while local pytest is blocked. |
| F1: the AUD-0911 authority check misses OD10 | product-risk-reviewer | accept, resolved as **keep** | See F1 (architecture). Product-risk preferred removal with OD10 named; the council split goes to the owner as a one-sentence follow-up. |
| F2: the AUD-0940 gap is not recorded where v1 said it was | product-risk-reviewer | accept | `APP_FLOW.md:414` gets one sentence on the empty-plan refusal and the direct-URL workaround. The v1 lines claiming `:414`/`:855` already recorded it are corrected in v2. |
| F3: "names the plan rows to fix" overclaims | product-risk-reviewer | accept | Qualified wording in the Goal, migration notes, CHANGELOG and `APP_FLOW.md`. |
| F4: log count | product-risk-reviewer | accept | See F3 (architecture). |
| F5: pointing `OPEN_WORK_EXECUTION_PLAN.md:101` at #712 recreates a stale pointer | product-risk-reviewer | accept | The row is rewritten as a closure record. |
| F6: `UI_SCENARIOS_GAP_ANALYSIS.md` still lists three entries as open | product-risk-reviewer | accept | `:250-252` and `:324-325` are annotated with the #712 outcome (added to Artifacts). |
| F7: `afterEach` wording | product-risk-reviewer | accept | See F4 (architecture). |
| F8: the worst case is five long rows shown at narrow width | product-risk-reviewer | accept | Runtime step added: six bad rows with long routine names at 360 px. If the top of the toast is clipped, that is recorded as a limitation and not fixed here. |
| F9: "105 MB" reads as a file size | product-risk-reviewer | accept | Changed to "105 MB peak Python memory", with the workbook at about 2.5 MB. |
| AUD-0778 note: 30 s whenever the server sends a message; record the plan-to-log toast's 3 s | product-risk-reviewer | accept | The 30 s applies to class (a) without parsing server text. The 3 s plan-to-log toast (`exports.js:110-120`) is recorded, not fixed. |
| AUD-0874 note: the decline reason | product-risk-reviewer | accept | See F6 (architecture). |
| AUD-1229 note: Export All Tables shows no busy indicator | product-risk-reviewer | accept | One line in the #712 comment records the lead, to reopen on real-use evidence. |

**Advisory consult.** One cross-vendor consult (Codex) was run. It is advisory only: it is not a
council role and fills no reviewer cell. It agreed with seven dispositions and said that removing
AUD-0911 needs the owner's direct approval of that named contract removal, which matches the keep
resolution. It also raised four corrections:
- **C1, Gate 1 authority: rejected as blocking.** The owner's instruction is quoted verbatim, and the
  plan claims no more than it says. The only owner-reserved item the consult surfaced, OD10, is
  resolved by keeping the helpers. Merging stays the owner's action.
- **C2, the row-naming overclaim and the log count: accepted.** Merged into product-risk F3 and
  architecture F3.
- **C3, the `afterEach` wording: accepted.** See architecture F4.
- **C4, duration wording: accepted.** Acceptance criterion 1 now says the toast is "configured with a
  30-second auto-hide delay (`duration: 30000`)", and that a later toast can replace it sooner. The
  Vitest case pins `duration: 30000`.

The consult's memory caveat is also adopted. The 513.9 MB and 531.4 MB figures come from different
endpoints with different sheet sets. They show that chunked delivery does not bound workbook memory;
they are not a like-for-like saving.

---

## Plan v2

*Re-state the plan reflecting accepted findings. If v2 equals v1, keep this section and write "No changes from v1 — all findings rejected or non-blocking." so the audit trail is explicit.*

Plan v2 restates the whole plan with every accepted finding applied. An implementer can work from
this section alone. Plan v1 above is kept unchanged as the audit trail. Line numbers refer to `main`
at `0d5ad663`; use symbols as the anchors if lines drift.

**Goal**: When Export All Tables (Workout Plan) or Export workout data (Weekly or Session Summary)
fails on the server, the user sees the server's message and its request ID. The message names the
plan rows to fix when an invalid rep range caused the failure. Each of #712's other seven entries is
kept, characterised, narrowed or closed, with its evidence recorded where a later reader will find it.

**Scope**
- **In**:
  - AUD-0778 and AUD-0785 in `exports.js`.
  - AUD-0784: the narrow edit and two route tests.
  - AUD-0786: characterisation tests and text corrections.
  - AUD-0911: docstring truth fixes only; the helpers are kept under OD10.
  - Documentation truth fixes.
  - Closure of #712.
- **Out**: see *Out of scope (v2)*.

**Governing records**:
- OD10, recorded 2026-07-04 (`docs/REFACTOR_PLAN.md:347-348`, `:420`, `:426`): keep the
  streaming-threshold helpers.
- ADR-004 (`docs/DECISIONS.md:66-71`): Chromium-only test scope. It records testing scope only
  (`:70`).
- #754: the Export All Tables empty-plan precheck (`exports.js:39-42`).

### Recorded execution constraints

Both facts were measured by the orchestrator on 2026-12-03.
1. **The shared checkout is held.** Another session holds the main checkout for #775 work until it
   reports the checkout free. Until then:
   - Build the candidate with git plumbing: a private index, `commit-tree`, and its own branch ref.
   - Push it as a **draft** PR so CI runs.
   - Run local Vitest, Chromium and the runtime check after the checkout is handed over.
2. **Local pytest is blocked.** Since about 17:10 that day, Windows Smart App Control blocks
   `.venv/Lib/site-packages/hypothesis/_native.pyd` ("An Application Control policy has blocked this
   file", raised by a bare `import hypothesis`). Until the owner resolves it:
   - Local pytest and `scripts/generate_test_inventory.py` cannot run on this host.
   - The policy is not to be worked around.
   - CI is the pytest gate.
   - The inventory regeneration is owed, and it blocks marking the PR ready.

### Dispositions (v2)

| Entry | Disposition | Evidence | Done means |
|---|---|---|---|
| **AUD-0778** Surface Excel server diagnostics | **Implement** | The route returns the `EXPORT_FAILED` envelope (`routes/exports.py:93-98`). Its message names rows only when `scan_rep_ranges` finds an invalid rep value (`utils/rep_range_integrity.py:216-241`). The envelope carries `error.requestId` (`utils/errors.py:115-125`), and the response carries `X-Request-ID` (`utils/request_id.py:40-44`). The client parses the body (`exports.js:64-67`), but its only catch shows fixed text (`:96-98`). | Class (a) shows the server message and request ID with a 30-second auto-hide delay. Classes (b)–(d) keep `'Failed to export to Excel'`. The 5 Vitest cases, 1 e2e case and the runtime check are done. The now-false statements are corrected. |
| **AUD-0785** Debug logs and filename consistency | **Implement** (logs) and **record** (filenames) | There are 10 `console.log` calls (`exports.js:36,46,50,59,60,61,62,72,77,80`), and no test reads them. Two filename sources: the server header (`exports.js:71-75`; `routes/exports.py:58`, host local time), and the browser's UTC date for Volume (`volume-splitter.js:938`). | The 10 lines are gone and `console.error` stays. The filename choice is recorded in a code comment and at `APP_FLOW.md:373,643`. No filename changes. |
| **AUD-0911** Decorative streaming-threshold helpers | **Keep (OD10 stands); adoption declined on the measurement; false memory claims corrected** | OD10 (`REFACTOR_PLAN.md:420`, "**Keep them.**"; `:347-348`, `:426`). Census: there is no production caller of `should_use_streaming` / `estimate_export_size` (`export_utils.py:453-481`), and `STREAMING_THRESHOLD` and `EXPORT_BATCH_SIZE` (`config.py:51,57`) have no reader beyond that. Adoption would buy nothing: the chunked route builds the whole workbook in a `BytesIO` first (`export_utils.py:138-139`). The measured peaks (513.9 MB `/export_large_dataset`, 531.4 MB `/export_to_excel` at 100,000 rows) come from different endpoints with different sheet sets. They show that chunked delivery does not bound workbook memory; they are not a like-for-like saving. | The four symbols and 8 tests are untouched. Four false docstrings are corrected. Removal is offered to the owner as a separate follow-up they can order in one sentence. |
| **AUD-0784** Export cosmetic cleanup | **Narrow** | The inner handler only logs and re-raises (`routes/exports.py:84-86`). The outer handler logs the exception with a traceback (`:89`), and `create_excel_workbook` logs its own (`export_utils.py:399`). `error_response` logs `API error: {code} - {message}` without a traceback (`errors.py:128-139`). AUD-0778 already edits this handler. | The inner `try`/`except` is removed. A failure while building the workbook logs one record fewer, and failures while collecting data are unchanged. Two route tests cover the de-indented block. The bare `success_response` (`:121`) and the `PHASE_09.md:160-188` suggestions stay parked. |
| **AUD-0786** Filename special characters | **Close as characterised** | No UI path puts user text in a filename. Two caller-less routes interpolate a JSON field: `/export_summary` (`routes/exports.py:141,151`) and `/export_large_dataset` (`:179,183`). Both run `sanitize_filename` (`export_utils.py:28-79`) twice, and `create_content_disposition_header` drops non-ASCII (`:99`). Comments `:95,98,101` and the docstring example `:42-43` are false. | Eight route tests (4 inputs × 2 routes) each assert the safety rule as the contract and, separately, the exact quirk string. Four texts are corrected. No behaviour changes. |
| **AUD-0874** Safari Blob export | **Decline** | No observed defect, no Safari host, and no way to verify a change. ADR-004 is cited only for why no automated WebKit check exists (`DECISIONS.md:70`). | The lead is recorded: both blob downloads revoke the object URL immediately after `a.click()` (`exports.js:89-92`, `volume-splitter.js:940-941`). Reopen only on an observed defect. |
| **AUD-0940** Workout Log export button | **Not selected; keep the dormant route; record the gap and the workaround** | The route works (`routes/workout_log.py:163-176`) and has no caller (`APP_FLOW.md:414,855`). Export All Tables already includes the log (`export_service.py:327-332`) but refuses with an empty saved plan (`exports.js:39-42`). A header button changes the `/workout_log` captures on both platforms (`A11Y_EXCEPTIONS.md:115`). | `APP_FLOW.md:414` gains one sentence on the gap and the workaround. The route stays. |
| **AUD-1229** Large-export performance | **Close as measured** | Cost is linear to 100,000 log rows, and every run returned 200 (record in Plan v1). At an estimated ten years (~20,000 rows), `/export_to_excel` takes about 2.6 s and 105 MB peak Python memory (`tracemalloc`), for a workbook of about 2.5 MB. | The measurement is recorded here and on #712. No timing test is added. The existing guards stay (`tests/test_exports.py:793-839`). The busy-indicator lead goes in the #712 comment. |

### Implementation spec (v2)

#### AUD-0778: `exportToExcel()` failure classes (`static/js/modules/exports.js`)

Keep the raw `fetch` blob transport (`exports.test.js:38-66`). Replace `:64-68`:

| Class | Trigger | Toast call |
|---|---|---|
| (a) JSON error envelope | `!response.ok`, the body parses as JSON, and `payload.message \|\| payload.error?.message` is a non-empty string | `showToast('error', message, { requestId, duration: 30000 })`, with `requestId = payload.error?.requestId \|\| response.headers.get('X-Request-ID')`. Return without downloading. The 30 s applies whenever the server sends a message; the client never parses server text to decide. |
| (b) Non-JSON body, or JSON with no message | `response.json()` rejects, or there is no non-empty message | Throw, so the existing catch runs `showToast('error', 'Failed to export to Excel')` with exactly two arguments |
| (c) Network rejection | `fetch` rejects | Unchanged (`:96-98`), two arguments |
| (d) Failed precheck | `savedPlanHasExercises()` rejects | Unchanged, two arguments |

- **Logging.** One `console.error` in the non-2xx branch logs the status and the parsed payload, or
  `null` (it replaces `:66`). The `console.error` calls at `:97` and `:150` stay.
- **Rendering.** Text is rendered via `textContent` (`toast.js:294`). The request ID is appended only
  to error toasts with a truthy ID (`toast.js:279-281`).
- **Unchanged flows:** empty plan, warning and success.

**Pins that survive.**
- `e2e/error-handling.spec.ts:193`: class (c), an abort with `'timedout'` at `:171`. There is no
  response, so no request ID is appended.
- `exports.test.js:92`: class (d), still two arguments.
- `exports.test.js:65`: the success toast.

**Acceptance criteria**
1. Given a saved plan with rows, and `/export_to_excel` answering HTTP 500 with an envelope whose
   `message` is M and `error.requestId` is R, when the user runs Export All Tables (Plan More menu)
   or Export workout data (Weekly or Session Summary), then the error toast reads exactly
   `M (Request ID: R)`, no download starts, and the toast is configured with a 30-second auto-hide
   delay (`duration: 30000`). The user can dismiss it, and a later toast can replace it sooner.
2. Given the same response with no `error.requestId` and an `X-Request-ID: H` header, when the user
   exports, then the toast reads `M (Request ID: H)`.
3. Given a non-2xx response whose body is not JSON, or is JSON with no non-empty message, when the
   user exports, then the toast reads exactly `Failed to export to Excel`.
4. Given the export request fails on the network, when the user exports, then the toast reads
   exactly `Failed to export to Excel`.
5. Given the saved-plan read fails, when the user exports, then the toast reads
   `Failed to export to Excel` and no export request is sent.
6. Given M contains markup taken from a routine or exercise name, when the toast renders, then the
   markup shows as literal text.

**Tests**
- **Vitest.** Five new cases in `exports.test.js` (4 → 9):
  1. an envelope with `error.requestId`;
  2. an envelope without it, falling back to the header;
  3. a non-JSON body (`json` rejects with `SyntaxError`);
  4. JSON `{}`;
  5. `fetch` rejecting with `TypeError`.

  Every non-ok mock supplies `headers: new Headers(...)`, empty when no header is wanted. Each case
  asserts that `showToast` was called once with these exact arguments; class (a) includes
  `duration: 30000`. Each case also asserts that `URL.createObjectURL` was not called.
- **Chromium.** One case in `e2e/error-handling.spec.ts` (12 → 13), placed in the
  `Server Error Handling` describe.
  - **Placement.** That describe's `afterEach` (`:64-66`) makes no console assertion, and the legacy
    fixture also drops `Failed to load resource` (`e2e/fixtures.ts:36`). The kept `console.error`
    would fail `Double-Click Prevention` (`:206-208`) or any `console-guard` block, so the case must
    stay in this describe.
  - **Setup.** Reuse the timeout test's helpers (`addPlanRow`, `loadPlan`, `moreButton`; `:163-185`).
  - **Mock.** Fulfil `/export_to_excel` with status 500, `contentType: 'application/json'`, and an
    envelope whose message contains markup, for example
    `… Invalid rep range on: A / <b>Bench</b> Press (…). Fix these in the Workout Plan editor.`, with
    `error.requestId` `req_e2e_export_0778`.
  - **Assertions:**
    - the toast is visible;
    - `#toast-body` `toHaveText` the exact composed string, with the markup literal;
    - no download starts, counted with `page.on('download')` the way
      `e2e/summary-pages.spec.ts:665-672` does.
  - Do not add `waitForTimeout`.
- **Runtime `/verify`**, as listed under the gates.
- **Recorded, not fixed:** the plan-to-log toast with the same row text stays at 3 s
  (`exports.js:110-120`).

#### AUD-0785: debug logs and filenames

- Delete the 10 `console.log` statements at `exports.js:36,46,50,59,60,61,62,72,77,80`, and keep
  every `console.error`. Delete the `console.log` spy at `exports.test.js:29`, and keep the
  `console.error` spy at `:30`.
- Add a one-line comment above the filename parse (`exports.js:70-75`). It says the server names this
  workbook (`workout_tracker_summary_<YYYYMMDD_HHMMSS>.xlsx`, host local time, `routes/exports.py:58`),
  while `volume-splitter.js` builds its own name from the browser's UTC date.
- Record the filenames in `APP_FLOW.md`:
  - `:373`: the Excel filename and its `workout_plan.xlsx` fallback.
  - `:643`: `volume_plan_<YYYY-MM-DD>.xlsx`, built from the browser's UTC date, with the response
    header ignored.
- No filename behaviour changes. The patterns are pinned by `e2e/volume-splitter.spec.ts:102` and
  `e2e/empty-states.spec.ts:315`.

#### AUD-0911: keep the helpers, correct the docstrings

**Corrections.**
- `utils/export_utils.py:6`: "Chunked Excel responses (the workbook is built in memory first)".
- `utils/export_utils.py:123-124`: `stream_excel_response` builds the whole workbook in memory, then
  sends it in `chunk_size` pieces, so it does not reduce peak memory.
- `routes/exports.py:172-175`: the same truth for `/export_large_dataset`.
- `tests/test_exports.py:807`: the test bounds peak allocation on its fixture and does not prove
  incremental loading.

**Not touched:**
- `utils/config.py` and `tests/test_config.py`;
- `export_utils.py:20` and `:453-481`;
- `tests/test_exports.py:23-24` and `:284-306`;
- `utils/export_service.py:6-7`, which stays true because the helpers remain in `export_utils.py`.

**Follow-up offered to the owner.** One sentence orders it, for example "Remove the
streaming-threshold helpers and supersede OD10." That would be its own commit:
- remove `should_use_streaming`, `estimate_export_size`, `STREAMING_THRESHOLD`, `EXPORT_BATCH_SIZE`
  and their 8 tests;
- add a dated note at `REFACTOR_PLAN.md:420`;
- write migration notes saying `EXPORT_BATCH_SIZE` is no longer parsed.

#### AUD-0784: narrow edit (`routes/exports.py`)

- Remove the inner `try:` (`:62`) and its `except Exception as create_error:` handler (`:84-86`), and
  de-indent `:63-83` one level. The same exception object reaches the outer handler, and
  `suppressed_for(e)` (`:93`) still sees it.
- Replace the comment at `:90-92` (AUD-0778 makes it false) with one line saying `exportToExcel()`
  shows this message in its error toast.
- **New test.** One parametrised pytest in `tests/test_exports.py`, with ASCII ids, on a clean
  database:
  - (i) Monkeypatch `routes.exports.create_excel_workbook` to raise. Expect HTTP 500 and
    `error.code == "EXPORT_FAILED"`.
  - (ii) Monkeypatch it to return a response with empty data, for example `flask.Response(b"")`. This
    exercises the `:66-68` branch. Expect HTTP 500 and `EXPORT_FAILED`.
- Parked: the bare `success_response` at `:121`, and every other `PHASE_09.md:160-188` suggestion.

#### AUD-0786: characterisation and text corrections

**What happens today.**
- `/export_summary`: `method` is ignored by the calculation (`utils/weekly_summary.py:248`), so any
  value returns 200 and a workbook (a `No Data` sheet on an empty database). The value reaches the
  filename only.
- `/export_large_dataset`: an unknown `type` matches no branch of `stream_export_rows`
  (`utils/export_service.py:421,433`). XlsxWriter then adds `Sheet1` itself, so the response is 200.

**Filename path.**
1. `generate_timestamped_filename` (`export_utils.py:484-500`) produces the name.
2. `sanitize_filename` keeps the last path segment (`:49`), replaces `[^\w\s\-\.]` with `_` (`:53`;
   `\w` is Unicode), and collapses runs of `[\s_]` (`:56`).
3. `create_content_disposition_header` sanitises again (`:93`), drops non-ASCII (`:99`), and emits
   `attachment; filename="…"` (`:102`).

**New tests.** A new class in `tests/test_exports.py` with one parametrised test: 4 inputs × 2
routes = 8 nodes, with ASCII `ids=` (`special`, `non_ascii`, `path`, `crlf`). Each node posts
`json={field: value}` and asserts:
1. **Status** 200.
2. **Contract.** The header fullmatches `attachment; filename="([^"]*)"`. The captured name contains
   none of `"`, `;`, `<`, `>`, `/`, `\`, CR or LF, is ASCII, and ends `.xlsx`.
3. **Characterisation only.** Separately labelled, the header fullmatches the exact quirk pattern
   below.

The expected values were confirmed by running the three functions at `0d5ad663`.

| id | Input (`method` / `type`) | `/export_summary` header | `/export_large_dataset` header |
|---|---|---|---|
| `special` | `'Total<script>"; x=1'` | `attachment; filename="workout_summary_Total_script_x_1_\d{8}_\d{6}\.xlsx"` | `attachment; filename="workout_export_Total_script_x_1_\d{8}_\d{6}\.xlsx"` |
| `non_ascii` | `'Caf\u00e9 \u00fc'` (`'Café ü'`) | `…"workout_summary_Caf__\d{8}_\d{6}\.xlsx"` (doubled underscore) | `…"workout_export_Caf__\d{8}_\d{6}\.xlsx"` |
| `path` | `'../../etc/passwd'` | `attachment; filename="passwd_\d{8}_\d{6}\.xlsx"` (route prefix dropped) | same |
| `crlf` | `'x\r\nSet-Cookie: a=b'` | `…"workout_summary_x_Set-Cookie_a_b_\d{8}_\d{6}\.xlsx"` (header injection neutralised) | `…"workout_export_x_Set-Cookie_a_b_\d{8}_\d{6}\.xlsx"` |

The class docstring states:
- The contract is the safety rule (`.claude/rules/routes.md`, "Filename sanitization").
- The exact strings characterise accidents on two caller-less routes. A deliberate fix, or a later
  removal of these routes, updates them.

**Text corrections in `utils/export_utils.py`.**
- Change the docstring example at `:42-43` to `'passwd.xlsx'`.
- Replace the comments at `:95`, `:98` and `:101` with one accurate comment: only an ASCII
  `filename=` parameter is emitted, non-ASCII characters are dropped, and no RFC 5987 `filename*` is
  written.

### Artifacts (v2)

| Path | Change | Notes |
|---|---|---|
| `static/js/modules/exports.js` | modify | AUD-0778 branches; AUD-0785 deletes 10 `console.log` lines and adds the filename comment |
| `static/js/modules/__tests__/exports.test.js` | modify | +5 cases (4 → 9); drop the `console.log` spy |
| `tests/test_vitest_inventory_contracts.py` | modify | `EXPECTED_TOTAL_CASES` 273 → 278, exports 4 → 9 (`:61,66`); add a history clause to the module docstring `:4-9`. Re-derive against the branch base |
| `e2e/error-handling.spec.ts` | modify | +1 test (12 → 13) |
| `routes/exports.py` | modify | `:90-92` comment (0778); inner handler `:62-86` (0784); `:172-175` docstring (0911) |
| `utils/export_utils.py` | modify | Docstrings `:6`, `:123-124` (0911); docstring `:42-43` and comments `:95,98,101` (0786). No symbol is removed |
| `tests/test_exports.py` | modify | +8 characterisation, +2 AUD-0784 route tests (81 → 91); docstrings `:612-617` ("residual A3" becomes false) and `:807` |
| `docs/test_inventory/TEST_INVENTORY.md`, `.json` | regenerate | pytest 5178 → 5188 (`test_exports.py` 81 → 91; `test_config.py` unchanged at 20). Vitest 273 → 278. Playwright 1132 → 1133 (`error-handling.spec.ts` 12 → 13; required functional gate 876 → 877). Hard waits unchanged. **Re-derive at regeneration.** Owed until a host can run the generator, and it blocks marking the PR ready |
| `docs/product/APP_FLOW.md` | modify | `:373`, Export All Tables: the failure toast shows the server's message (which names the plan rows to fix when an invalid rep range caused the failure) and its request ID; a network failure or non-JSON reply shows "Failed to export to Excel"; the Excel filename and fallback. `:414`: with an empty saved plan Export All Tables refuses (`exports.js:39-42`), but opening `GET /export_workout_log` directly in the browser still downloads the log (`routes/workout_log.py:163-172`). `:643`: the Volume filename from the browser's UTC date |
| `docs/OPEN_WORK_EXECUTION_PLAN.md` | modify | `:101` rewritten as a closure record: #625 (closed 2026-11-16, PR #711) passed its entries to #712, which PR #<n> dispositions; the Excel export error toast now shows the server message and request ID; open leads live in `export_deferred_proposals/PLANNING.md`; site 7 stays unfixed by design and the shipped UI cannot reach it |
| `docs/UI_SCENARIOS_GAP_ANALYSIS.md` | modify | Annotate `:250` (characterised, AUD-0786), `:251` (measured linear to 100,000 log rows, AUD-1229), `:252` (declined without an observed defect, AUD-0874), and the backlog items at `:324-325`, each with the #712 outcome |
| `docs/CHANGELOG.md` | modify | A new `## Unreleased - <implementation date>` entry (`:3,5` convention) for the user-visible toast change, using the qualified wording. No `EXPORT_BATCH_SIZE` line |
| `docs/README.md` | modify | One Active index line for `export_deferred_proposals/` (`:50-74`) |
| `docs/export_deferred_proposals/PLANNING.md` | new | This record |
| *not edited* | — | `utils/config.py`, `tests/test_config.py`, `utils/export_service.py` (AUD-0911 kept). `docs/REFACTOR_PLAN.md:347-348,420,426` (OD10 stands; the governing record). Dated records whose current truth moves to `APP_FLOW.md`, `OPEN_WORK_EXECUTION_PLAN.md:101` and #712: `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md:87,278,475`, `docs/LEFTOVERS_BY_PRIORITY.md:787-790` and `docs/DECISIONS.md:142` |

**Effort**: M · **Owner**: implementing agent named by the orchestrator · **Depends on**: the two
recorded execution constraints.

### Sequence (v2)

One PR, built with plumbing while the checkout is held. Each entry gets its own commit, except that
AUD-0778 and AUD-0785 share one.
1. Fetch `origin/main`. Build on a private index from it, under the PR's own branch ref.
2. **Commit A, AUD-0786:** the characterisation tests and text corrections.
3. **Commit B, AUD-0778 and AUD-0785:**
   - `exports.js`, the Vitest cases and the e2e case;
   - the route comment at `:90-92` and the test docstring at `:612-617`;
   - `APP_FLOW.md:373,643`.
4. **Commit C, AUD-0784:** the inner handler and the two route tests.
5. **Commit D, docs and truth:**
   - the AUD-0911 docstrings;
   - `APP_FLOW.md:414`, `OPEN_WORK_EXECUTION_PLAN.md:101` and `UI_SCENARIOS_GAP_ANALYSIS.md`;
   - `CHANGELOG` and the `README` line.
6. **Commit E:** the Vitest contract literals and the regenerated inventory. This is owed until a
   host can run the generator. Regenerate only with no untracked `.md` in a globbed directory
   (QUALITY_GATE.md:71).
7. Push and open a **draft** PR with the migration notes and `Closes #712`. CI is the pytest gate.
   `Test Inventory Drift` stays red until commit E lands.
8. After the checkout is handed over, run locally: Vitest, the seven Chromium specs, `tsc`, pyright,
   flake8, and the runtime check.
9. Run the reviewers through `/unslop`. Local pytest stays blocked, so rely on CI for it.
10. When commit E is in and every gate is green: mark the PR ready, post the #712 comment, and stop.
    Merging, and with it closing #712, is the owner's action.

**Dropping a commit.**
- Dropping any commit means regenerating the inventory.
- Dropping commit B also means reverting the Vitest literals, and removing the toast wording from
  commit D (`CHANGELOG`, `OPEN_WORK_EXECUTION_PLAN.md:101`, `APP_FLOW.md:373`).

### Expected gates (v2)

- **pytest.**
  - Minimum set: `tests/test_exports.py`, `tests/test_app_factory.py`,
    `tests/test_vitest_inventory_contracts.py` (four of its tests move with a Vitest case change), and
    every test file the derivation search finds.
  - The full suite runs in CI (`pytest-core`). Local pytest is blocked by Smart App Control and is
    not to be worked around.
- **Vitest:** `npx vitest run static/js/modules/__tests__/exports.test.js`, then `npm run test:js`.
  Run both from a `d:/…` working directory.
- **Chromium:** run seven specs: `npx playwright test e2e/error-handling.spec.ts
  e2e/workout-plan.spec.ts e2e/summary-pages.spec.ts e2e/empty-states.spec.ts
  e2e/api-integration.spec.ts e2e/validation-boundary.spec.ts e2e/accessibility.spec.ts
  --project=chromium --reporter=line`. No visual spec is needed: no template, SCSS or CSS changes.
- **`npx tsc --noEmit`:** blocking, because an e2e `.ts` file changes.
- **pyright:** run `npx pyright@1.1.410 --outputjson > artifacts/issue712/pyright.json`, then
  `python scripts/pyright_baseline_diff.py --current artifacts/issue712/pyright.json --baseline
  docs/ci_cd_phase3/pyright-baseline.json`. No net-new diagnostic is allowed.
- **flake8:** the blocking selection from `.github/workflows/ci.yml:119`.
- **Inventory:** run `python scripts/generate_test_inventory.py`, then `--check`. This is owed and
  blocks marking the PR ready.
- **Runtime `/verify`.** Required for this user-visible change (AUTONOMY.md:105), and it serves as
  the manual smoke for interactive JS.
  1. Launch through `/run-hypertrophy-toolbox` with `DB_FILE` pointing at a scratch copy. Never the
     real database, and `HT_RUNTIME_DIR` alone is not enough.
  2. Add one plan row. Poison it through `DatabaseHandler` with `DB_FILE` pointing at the scratch
     copy, using the same write as `tests/test_exports.py:1085-1087` (`min_rep_range = 'abc'`).
     Never use an ad-hoc `sqlite3.connect()`.
  3. Run Export All Tables on `/workout_plan`. The toast must name the routine and exercise and end
     with `(Request ID: req_…)`, and that ID must appear in `<runtime root>/logs/app.log`.
  4. Poison six rows with long routine names and repeat at a 360 px viewport. Expect five named rows
     and `(+1 more)`. If the top of the toast is clipped, record it as a limitation in the PR and
     here, and do not fix it in this change.
  5. Restore the rows and confirm a clean export downloads and shows the success toast.
  6. Weekly and Session Summary 500 on a poisoned row, so check their buttons on the clean state
     only.
- **Reviewers:** `code-reviewer` (the `routes/**` and `utils/**.py` rows) and `unslop-reviewer`,
  through `/unslop`. `product-risk-reviewer` is not required at code time: no response shape changes
  and no protected calculation module is touched.

### Migration notes (v2, for the PR description)

**User-visible changes**
- When Export All Tables (Workout Plan) or Export workout data (Weekly and Session Summary) fails on
  the server, the error toast now shows the server's message and `(Request ID: …)`. The message
  names the plan rows to fix when an invalid rep range caused the failure. The toast is configured
  with a 30-second auto-hide delay, and the user can dismiss it sooner.
- A network failure, a non-JSON reply or a failed plan check still shows `Failed to export to Excel`.
- The browser console no longer prints the ten Excel-export debug lines.

**Developer-visible changes**
- A failure while building the workbook logs one record fewer. Failures while collecting data are
  unchanged.
- Eight characterisation tests pin today's filename headers, and two route tests cover the
  de-indented handler block.
- Docstrings no longer claim that chunked "streaming" reduces memory.

**What does not change**
- JSON envelope and binary response shapes; status and error codes.
- Export modes: `view_mode` simple/advanced, `/export_summary` and the `/export_large_dataset` types.
- Every filename and the `Content-Disposition` format.
- `MAX_EXPORT_ROWS` and `MAX_FILENAME_LENGTH`.
- The streaming-threshold helpers, `STREAMING_THRESHOLD` and `EXPORT_BATCH_SIZE` (kept under OD10).
- `/export_large_dataset`, `exportSummary()` and `/export_workout_log`.
- Calculation logic and the database schema.
- Site 7 (`utils/weekly_summary.py`).
- Every visual baseline.

### Risks (v2)

1. **Server text in a toast.** Routine and exercise names now reach the toast. This is safe because
   the toast renders through `textContent` (`toast.js:294`); the e2e case asserts markup stays
   literal.
2. **Long message at narrow width.** Runtime step 4 measures it. If the toast is clipped, that is
   recorded as a limitation, not fixed here.
3. **The e2e case mocks the envelope.** The real envelope is pinned by
   `tests/test_exports.py:1090-1097`, and the runtime check provokes a real failure.
4. **Count drift.** If another PR moves a count first, re-derive at rebase and regenerate. Never
   hand-edit the inventory.
5. **The characterisation tests pin quirks on purpose.** They are labelled separately from the
   safety-rule contract.
6. **Execution constraints.** Until the owner resolves Smart App Control, pytest runs only in CI, the
   inventory regeneration is owed, and the PR stays draft.
7. **Duration mismatch.** The plan-to-log toast with the same row text stays at 3 s
   (`exports.js:110-120`). This is recorded, not fixed.

### Out of scope (v2)

- Removing the streaming-threshold helpers (OD10 stands; offered to the owner as a follow-up).
- Adopting automatic streaming selection, or any change to how the workbook is built.
- A Workout Log export button, and relaxing the #754 empty-plan precheck.
- A busy indicator for Export All Tables. This is a lead in the #712 comment.
- Changing the plan-to-log toast duration.
- WebKit, Safari or Firefox projects, and deferring `revokeObjectURL`.
- Removing `/export_large_dataset`, `exportSummary()` or `/export_workout_log`, and fixing
  `exportSummary()`'s URL (`APP_FLOW.md:853`).
- Any visual re-baseline.
- Site 7.
- Adding a request ID to class (b).
- The AUD-0784 (c) bare `success_response`, and the other parked suggestions.
- Rewriting dated records (`finding1_residual`, LEFTOVERS, ADR-010, the OD10 table).

### How #712 closes (v2)

Closing rule: "Close only when each entry has an evidence-backed disposition or maintained
destination." Post this comment when the PR is marked ready. The issue closes when the owner merges
the PR.

```
Dispositions, decided by the planning council under the owner's 2026-12-03 instruction
(quoted in docs/export_deferred_proposals/PLANNING.md). PR #<n> carries the changes; merging it is
the owner's decision.

- AUD-0778 — implemented (#<n>). When Export All Tables / Export workout data fails on the server, the
  error toast shows the server's message (which names the plan rows to fix when an invalid rep range
  caused the failure) and its request ID, with a 30-second auto-hide delay. Network, non-JSON and
  precheck failures keep "Failed to export to Excel". The plan-to-log toast with the same row text
  stays at 3 s (recorded, not changed).
- AUD-0785 — implemented (#<n>). Ten debug console.log lines removed. The two filename sources (server
  header, host local time; Volume built from the browser's UTC date) are recorded in exports.js and
  APP_FLOW.md; no rename.
- AUD-0911 — kept: owner decision OD10 (docs/REFACTOR_PLAN.md:420, "Keep them.") stands. Adoption
  declined on the measurement: the chunked route builds the whole workbook in memory first
  (513.9 MB vs 531.4 MB peak at 100,000 log rows, from different endpoints with different sheet sets —
  chunked delivery does not bound workbook memory). False memory claims in four docstrings corrected
  (#<n>). Removal is available as a separate follow-up on one owner sentence, e.g. "Remove the
  streaming-threshold helpers and supersede OD10."
- AUD-0784 — narrowed (#<n>). Duplicate inner log-and-reraise removed (a failure while building the
  workbook logs one record fewer); two route tests added. Bare success_response
  (routes/exports.py:121) and the other cosmetic suggestions stay parked; source:
  https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/archive/2026/grounding-scan/phases/PHASE_09.md:160-188.
- AUD-0786 — closed as characterised (#<n>). Eight route tests assert the safety rule (no quote,
  semicolon, angle bracket, path separator, CR/LF or non-ASCII inside filename="…") for special,
  non-ASCII, path-separator and CRLF input, and separately pin today's exact strings. Four inaccurate
  texts corrected. No UI path reaches either route.
- AUD-0874 — declined: no observed defect, no Safari host, and no way to verify a change. ADR-004
  explains only why no automated WebKit check exists. Lead kept: both blob downloads revoke the object
  URL immediately after click (exports.js, volume-splitter.js). Reopen on an observed defect.
- AUD-0940 — not selected; GET /export_workout_log stays dormant. APP_FLOW.md now records the gap and
  its workaround: with an empty saved plan Export All Tables refuses (the #754 precheck), but opening
  /export_workout_log directly in the browser still downloads the log.
- AUD-1229 — closed as measured (table in the plan): linear to 100,000 log rows, all 200; about 2.6 s
  and 105 MB peak Python memory (the workbook itself ~2.5 MB) at an estimated ten years of logging.
  No timing test added. Lead: Export All Tables shows no busy indicator (raw fetch); reopen on
  real-use evidence.
```

Where each non-implemented lead lives:
- **AUD-0874:** this record, the #712 comment and `OPEN_WORK_EXECUTION_PLAN.md:101`.
- **AUD-0940:** `APP_FLOW.md:414,855`, `A11Y_EXCEPTIONS.md:115` and the comment.
- **AUD-1229 and the busy indicator:** the record in Plan v1, `UI_SCENARIOS_GAP_ANALYSIS.md:251`
  and the comment.
- **AUD-0784 remainder:** the archived phase file and the comment.
- **AUD-0911 removal offer:** OD10 (`REFACTOR_PLAN.md:420`), this record and the comment.

### Correction to the v1 fact-pack section

Plan v1's AUD-0911 spec said repository search found "no other reference outside `docs/archive/`".
That is false. `docs/REFACTOR_PLAN.md:347-348`, `:420` and `:426` record OD10 about these exact
helpers, and the search matched symbol names only.

---

## Sign-off

- [x] Gate 0 complete when required by planning size; otherwise marked not applicable. *(Not applicable — Medium.)*
- [x] Every finding has a disposition.
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed yes/no, the three reviewer IDs, and an evidence-gap line (or `none`).
- [ ] Owner approved Plan v2 (Gate 1). *(The owner delegated the per-entry decisions in the 2026-12-03 instruction quoted above; no separate owner sign-off on Plan v2 has been given.)*
- [x] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate. *(Under the owner's quoted delegation. The PR stays draft, under the two recorded execution constraints, until the inventory is regenerated.)*

---

## Execution record — 2026-12-03

Written by the primary session after implementation. PR
[#780](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/780) carries the change.

**What was built.** Plan v2 as written, with these deviations:
- Two commits (the change, then review fixes with the inventory) instead of one per entry. The
  per-entry split existed to make the AUD-0911 removal droppable, and that removal is not in the PR.
- `docs/test_inventory/` is the generator's output taken from the regenerated artifact that the
  `Test Inventory Drift` job uploaded for the first commit (run `47140802979`). It was not produced
  on the development host, where pytest could not start. CI confirmed it matches a fresh
  regeneration at the head.
- The #712 dispositions comment was posted when the draft PR opened.
- The local Chromium run of the seven specs was not done. All seven are in the required functional
  gate, which passed in CI. Locally, after the checkout was handed over: Vitest 278 of 278 and
  `tsc --noEmit` clean.

**CI.** Run `47143111518` on the second commit: 34 of 34 checks passed. pytest 4969 passed and 219
skipped, with the ten new cases passing by name. The Chromium functional gate passed 877 tests with
no retries, the new `error-handling.spec.ts` case among them.

**Reviewers.** `code-reviewer`: no blocking finding; four non-blocking findings, all applied.
`unslop-reviewer`: one must-fix (the `OPEN_WORK_EXECUTION_PLAN.md` row contradicted its section
intro), applied; of ten optional findings, six applied and four declined in whole or part because
Plan v2 asked for the text or test in question.

**Runtime check.** Run in headless Chromium by a script, because the Playwright MCP server did not
respond. The app ran on a spare port with `DB_FILE` and `HT_RUNTIME_DIR` both pointing at a scratch
runtime. It was done in two passes:
- **First pass, while another session held the checkout.** The app ran `main`'s code, and a local
  proxy answered `/static/js/modules/exports.js` with this PR's file (served on every page load,
  counted). The table below is this pass.
- **Second pass, on this branch after the handover, with no proxy.** The failure step (six poisoned
  rows, 1280 px) and the three clean exports were repeated with the same outcome: HTTP 500, the
  row-naming toast, no download; then three downloads and three success toasts.

| Step | Result |
|---|---|
| One plan row with `min_rep_range = 'abc'`, written through `DatabaseHandler`; Export All Tables at 1280 px | HTTP 500. Toast: `Failed to export data to Excel. Please try again. Invalid rep range on: GYM - Full Body - Workout A / Barbell Bench Press (Minimum reps must be a finite number.). Fix these in the Workout Plan editor. (Request ID: req_32e94769e7a04635)`. No download. Still visible after 5 s. That request ID appears in the scratch runtime's `app.log` |
| Six poisoned rows, typical routine names, 360 px | Five rows named and `(+1 more)`. The toast is 724 px tall in an 800 px viewport and is not clipped |
| Six poisoned rows, 80-character routine names, 360 px | The toast is 995 px tall: its top 230 px, holding the opening sentence and the first row, is above the viewport. The close button stays visible at the bottom |
| Rows restored; Export All Tables on Workout Plan, Export workout data on Weekly and Session Summary | Three downloads named `workout_tracker_summary_<timestamp>.xlsx`, three success toasts, no console error |

**Limitation recorded, not fixed.** On a 360 px viewport a worst-case message (five long row names)
makes the toast taller than the screen, so its first lines are cut off for up to 30 seconds unless
dismissed. The plan-to-log toast carries the same text shape with a 3-second delay. A height cap
with scrolling in the toast would be a shared-CSS change and needs its own decision.

**Not verified.** pytest on the development host (blocked by Smart App Control; CI is the
evidence). The toast on a real phone.

Docs retention at closeout: keep active — `docs/export_deferred_proposals/PLANNING.md`; it holds
the unselected leads (Workout Log export control, Safari blob handling, parked cosmetics, the
busy indicator, the toast height limitation), the AUD-0911 removal offer and the large-export
measurement. Issue #712 and PR #780 hold delivery status.

---

## See also
- [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) — how to run the council.
- [QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md) — change-type → required tests/reviewers.
- [`.claude/agents/architecture-reviewer.md`](../../.claude/agents/architecture-reviewer.md), [`.claude/agents/test-strategist.md`](../../.claude/agents/test-strategist.md), [`.claude/agents/product-risk-reviewer.md`](../../.claude/agents/product-risk-reviewer.md) — reviewer charters.
