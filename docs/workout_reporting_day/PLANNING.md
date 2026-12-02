# Plan Review — Shared workout reporting day (#772)

[Issue #772](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/772) · [Gate 0 decision](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/772#issuecomment-7286391172) · [Merged #765](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/773) (`e5b079de`)

## Section 0 — Requirements Brief

**Raw request** (verbatim)

> Gate 0 for #772: direction approved. Session Summary (date filter and session
> count) and both Excel export paths use the same host-local reporting day as
> Fatigue. Answers to the issue's four questions: 1 yes; 2 yes, one shared
> definition; 3 yes, the host's calendar; 4 yes, the export states which calendar
> it uses, the header text stays `session_date`, and `created_at` stays raw UTC.
>
> Conditions:
> - Post these answers as a comment on #772. No worktree and no edits until #765
>   is merged; then take the main checkout.
> - Write Section 0 from these answers after the merge. Come back to me only if
>   it differs from this message.
> - Use `reporting_day` from #765 as merged. No SQLite 'localtime' and no second
>   conversion, including in the export's SQL.
> - State in Section 0 that session counts change in both directions (two UTC
>   dates on one local day merge; one UTC date across local midnight splits),
>   with the effect on per-session averages and the volume warning. Test both
>   and put migration notes in the PR.
> - Remove the "still dated by UTC" sentences #765 adds (APP_FLOW.md, comments in
>   utils/_fatigue/period.py and utils/fatigue_data.py).
> - In the plan, say how the export's calendar note is attached, identical in
>   both export paths.
> - Gate 1 is the council-reviewed plan. No Fable review needed.

**Problem**

Near midnight, Fatigue can show a logged workout on a different calendar day from the Session Summary filter, its count of distinct session days, and the dates in Excel. The inconsistent count can change the average per session and the volume warning.

**Acceptance criteria**

1. Given a logged timestamp around midnight, its day in a Session Summary date window, its day for session counting, and its date in either Excel export all match Fatigue on the app host. Lower and upper date bounds are inclusive and either can be supplied on its own.
2. Given two eligible rows for the same routine and muscle, two UTC dates on one local day count as one session and one UTC date spanning local midnight counts as two. Per-session averages and warnings follow the resulting count and the existing formulas. Automated coverage and the PR migration notes show both directions.
3. Given either Excel export contains its Session Summary sheet, the `session_date` header states the host-local calendar through the same note. The cell value remains `session_date`. Workout Log keeps its raw UTC `created_at` values.
4. Date filtering, counting, and export use the merged `reporting_day` once per processed workout timestamp. The export SQL supplies the stored timestamp. SQLite `localtime` and additional workout timestamp conversions are outside the approved design.
5. The app flow guide and Fatigue comments describe the delivered behavior. Remove any statements introduced by #765 that the other views still use UTC dates.

**Calculation surface**

- `utils.session_summary.calculate_session_summary`, `_build_log_query`, and `_aggregate_session_dates` change which log dates are counted. `_build_summary_output` applies its existing count, averages, and warning thresholds to the resulting distinct days. `utils.export_service.fetch_all_sheets` and `stream_export_rows` change the date derived for each exported Session Summary row.
- With 12 effective sets for one routine and muscle, host UTC+02:00, and an unbounded window, these pairs illustrate both effects. Inputs are UTC timestamps in 2026. The averages shown are effective sets per session.

| Rows | Local days | Before | After |
|---|---|---|---|
| Nov 29 22:30 + Nov 30 07:00 | Both Nov 30 | 2 sessions, 6 per session, `ok` | 1 session, 12 per session, `excessive` |
| Nov 29 21:30 + Nov 29 22:30 | Nov 29 and Nov 30 | 1 session, 12 per session, `excessive` | 2 sessions, 6 per session, `ok` |

- The PR description will include both count examples, the effect on per-session averages and warnings, filtering at local midnight, the Excel date basis, and the read-time use of existing UTC timestamps. Tests will assert the two directions and the resulting averages and warnings.

**In scope**

- Session Summary log date filtering and the per-routine, per-muscle distinct session-day count.
- `session_date` in the Session Summary worksheet from the standard and streaming Excel paths, with an identical calendar note.
- Product guidance and comments about the rollout, regression coverage, and PR migration notes.

**Out of scope / non-goals**

- Schema or data migrations, changes to timestamp storage, or changes to raw Workout Log timestamp exports.
- Changes to effective-set weights, warning thresholds, route or response contracts, and export row eligibility or layout.
- Changes to the host-local conversion merged in #765.

**Assumptions made**

- No additional product assumptions. The XLSX note attachment and compatibility details are implementation choices for Gate 1.

**Open questions for the user**

- None.

### Section 0 sign-off — GATE 0

- [x] The owner approved the behavior and confirmed the acceptance criteria in the quoted decision. The decision is recorded on #772.
- [x] The brief adds no product assumptions.
- [x] The four issue questions are answered.

## Plan v1

**Goal**

Use Fatigue's host-local reporting day consistently when Session Summary filters and counts sessions and either Excel export dates a session row.

**Scope**

Apply the approved rule to existing callers and workbook formats. Both endpoints continue to return their respective existing shapes. The raw Workout Log sheet and the merged `reporting_day` body keep their existing behavior.

**Artifacts**

| Path | Change | Notes |
|---|---|---|
| `utils/session_summary.py` | Modify | Select original log timestamps and use one reporting day for the inclusive window and distinct counts. |
| `utils/export_service.py` | Modify | Select the original timestamp into the existing `session_date` key and share one row conversion across the two readers. |
| `utils/export_utils.py` | Modify | Attach the same note to the `session_date` header in both workbook writers. |
| `docs/product/APP_FLOW.md` | Modify | Explain the Session Summary and Excel date basis and remove the stale UTC wording in Fatigue. |
| `utils/fatigue_data.py` | Comment | Remove the outdated Session Summary UTC statement in the module docstring. |
| `utils/_fatigue/period.py` | Verify comments | The merged file already describes the shared reporting-day rule and has no stale UTC-only statement about Session Summary or Excel. Remove such a statement if present at implementation time. |
| `tests/test_session_summary.py`, `tests/test_session_summary_routes.py` | Modify | Prove the filter and both count directions through behavioral fixtures. |
| `tests/test_exports.py` | Modify | Inspect dates, notes, headers, and raw UTC values in the workbooks from both endpoints. |
| `docs/test_inventory/TEST_INVENTORY.md`, `docs/test_inventory/TEST_INVENTORY.json` | Regenerate | Refresh both from the test suite when case counts change. |

**Effort** L · **Owner** Codex in the main checkout · **Depends on** #765 merged at `e5b079de`

**Sequence**

1. Use `utils.fatigue.reporting_day(value, tz=None)` as exported by merged #765. Production callers leave `tz` at its host-local default. This handles persisted naive UTC values, timestamp text with an offset, and date-only fixtures according to the current helper.
2. In Session Summary, keep the existing plan join, routine restriction and optional date-bound contract. For supplied bounds, normalize the request values once with the current SQLite `DATE(?)` semantics through `DatabaseHandler`. A missing or empty value remains unbounded. A supplied value that normalizes to `NULL` yields no matching log days, as today. Compare those calendar dates in Python. Fetch `wl.created_at` raw for eligible routine logs and derive one `reporting_day` per relevant row in `_aggregate_session_dates`. Reuse it for the window and the routine/muscle date set. A timestamp for which `reporting_day` returns `None` contributes no day. A reversed range yields no matching days. Retain `_build_summary_output`'s existing formulas, fallback fields, and warning thresholds. The SQL no longer decides which workout day qualifies. Check the effect on bounded-query cost with a representative synthetic history because the routine query returns candidates before Python applies the date window.
3. In `fetch_all_sheets` and `stream_export_rows`, select `wl.created_at AS session_date` in each existing Session Summary query. Keep each query's own predicates, projection order, sorting and row cap. Use one shared export-service conversion to call `reporting_day` once per row and replace the value in the existing key with `day.isoformat()` or `None`; both workbook writers render `None` as a blank. Keep the Workout Log sheet's existing `created_at` projection and writer behavior. No date conversion in either export SQL query.
4. Add a shared header-note helper in `utils/export_utils.py`. After writing the header row, both `_write_worksheet` and `stream_excel_response` call the helper with the sheet name, worksheet, and headers. On the `Session Summary` sheet, use XlsxWriter `worksheet.write_comment(0, column_index, text)` on the `session_date` header cell. Both paths attach this exact text: “Session dates use the app host’s local calendar at export time.” The Excel note lives on the existing header cell and adds no row or column.
5. Use deterministic fixtures around midnight. In Session Summary assert that both bounded filtering and unbounded counting use local reporting days and verify the two 12-effective-set examples in Section 0, including averages and warning fields. Exercise inclusive equal endpoints, start-only, end-only, no bounds, reversed and invalid bounds, and routine/muscle isolation. Distinguish missing, unreadable, and date-only timestamp behavior. Use fixed injected zones through the genuine shared helper for deterministic cases, with coverage east and west of UTC and at least one full request using the default host-zone path where a process-scoped timezone can be set.
6. Exercise `GET /export_to_excel` and `POST /export_large_dataset` (including the Session Summary-only streaming selection and the all-sheet path where raw UTC is visible). Open workbook bytes normally with openpyxl and compare the `session_date` header string, cell note, exact local ISO dates and unchanged raw UTC timestamps. Seed timestamps from both sides of a shared local boundary, including a parseable timestamp SQLite's date function cannot read. Assert empty results and unrelated sheets follow their existing shapes.
7. Update product notes and comments and regenerate test inventory. Submit the implementation and regression evidence for the applicable diff-time reviews and owner Gate 2. Include migration notes in the PR and get separate approval to merge.

**Expected gates** (to be confirmed by the test strategist)

- Targeted pytest for Session Summary, the standard and streaming export routes and callers, and Fatigue reporting-day/loader regressions. Derive the full union from the changed utils and their callers using the quality gate.
- Chromium Summary Pages smoke for the visible page flow and export interaction. No visual baselines are proposed.
- Regenerate and check Test Inventory Drift. Run the required PR checks and the business-logic `code-reviewer` and `product-risk-reviewer` gates, followed by `unslop-reviewer`.

## Agent provenance

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `/root/product_manager` | Section 0 and Plan v1. |
| `product-manager` — response matrix + Plan v2 | `/root/product_manager` | Same PM resumed for the matrix and Plan v2. |
| `architecture-reviewer` | `/root/architecture_reviewer` | Read-only council review. |
| `test-strategist` | `/root/test_strategist` | Read-only council review. |
| `product-risk-reviewer` | `/root/product_risk_reviewer` | Read-only council review. |

**Same product-manager resumed for the matrix + Plan v2?** Yes.

**Evidence gap** None.

## Reviewer findings

### Architecture reviewer (`/root/architecture_reviewer`)

1. **A1 — Needs revision. Preserve SQLite’s date-bound range.** Plan v1 step 2 preserves `DATE(?)` semantics, but comparing Python `date` objects can reject a SQL-valid bound such as `0000-01-01`. The route passes the supplied strings through, and the existing query compares the results of SQLite’s `DATE()` function. Normalize both supplied bounds in one parameterized `DatabaseHandler.fetch_one()` call. Keep the results as ISO text and compare them with `reporting_day(...).isoformat()`. Add a test for a valid SQLite lower bound outside Python’s date range. [Existing route](routes/session_summary.py#L46) · [Existing predicates](utils/session_summary.py#L63)
2. **A2 — Needs revision. Specify the bounded-query performance check.** A narrow window currently limits the rows returned to Python. Plan v1 removes that limit before `DatabaseHandler.fetch_all()` materializes and converts every candidate row, including when the window contains none. Compare elapsed time and rows returned for a one-day window on a representative multi-year history before and after the change. If the regression is material, revise the fetch strategy before delivery while keeping `reporting_day` as the reporting-day authority and `DatabaseHandler` as the database boundary. [Existing query](utils/session_summary.py#L46) · [Row materialization](utils/database.py#L470)

The shared helper import, route and schema boundaries, and identical Excel header note are sound.

**Verdict — Needs revision.**

### Test strategist (`/root/test_strategist`)

## Verdict

**Targeted gate sufficient.** Plan v2 should address T1–T3 before Gate 1. Existing fixtures and the two proposed endpoint-level regressions cover the change without a new test module, a browser spec change, or visual baseline updates.

## Findings

- **T1 — Should fix. Pin existing date-window fixtures to a deterministic zone.** `tests/test_session_summary.py:545` and `tests/test_session_summary_routes.py:583` seed `09:00:00` UTC and assert date bounds against the stored calendar date. In UTC−10, the March 5 fixture becomes March 4, so the existing start-only count drops from two to one even though the implementation is correct. Pin the existing `TestTimeWindowFiltering` class and the two-routine inclusive-bounds route test to UTC through a wrapper around the genuine `reporting_day`. Preserve their expected counts and planned totals. Exercise east and west offsets separately in the new cases.
- **T2 — Should fix. Verify the production zone default through all three entry points.** Plan v1 step 5 calls for a default-slot request, but step 6 leaves the export equivalents implicit. Reuse the process-scoped TZ and restoration pattern from `tests/test_fatigue_reporting_day.py:311`. On POSIX, verify an unpatched bounded `/session_summary` request and both unpatched XLSX endpoints against the same local-boundary timestamp. Keep the injected east/west cases runnable on Windows. Include a nonempty bound that SQLite already accepts in timestamp form, an invalid bound that yields zero sessions with `no_data` and intact planned totals, and an omitted or empty bound that stays open. In a representative bounded Summary case and each export path, a spy that wraps the genuine helper can assert one call per selected timestamp.
- **T3 — Should fix. Make the workbook regression protect the documented differences between paths.** The standard query includes certain planned-only rows and exports additional columns (`utils/export_service.py:339`), while the streaming query requires a score (`utils/export_service.py:430`). Existing streaming cases verify the workbook loads and the sheet exists (`tests/test_exports.py:638`). Use distinguishable scored and planned-only log rows. Check each path’s existing header sequence, row eligibility and timestamp order, the exact note attached to the literal `session_date` cell, and the locally derived ISO dates. Include the comma fraction that SQLite cannot date and one `NULL` or unreadable timestamp that remains a blank date cell when its row is eligible. Assert the raw UTC `created_at` cell value and its existing representation in both all-sheet workbooks. Use normal `openpyxl` loading, which exposes cell comments. Check a workbook with no Session Summary rows for its existing sheet behavior.

## Required gates

- **Session Summary pytest** — `tests/test_session_summary.py`, `tests/test_session_summary_routes.py`, `tests/test_downstream_normalization.py::test_session_summary_uses_canonical_muscles`, `tests/test_summary_projection_states.py`, `tests/test_error_page_contract.py`, `tests/test_rep_range_integrity.py`, and `tests/test_utils_package.py`. These cover aggregation, bounds, response and error behavior, and the existing utility import surface.
- **Excel pytest** — `tests/test_exports.py`, `tests/test_export_weekly_summary_sheet.py`, `tests/test_export_blank_rep_bounds_contract.py`, `tests/test_export_blank_rep_bounds_gate0.py`, `tests/test_workout_log_routes.py::TestExportWorkoutLog`, and `tests/test_ui_flows.py::TestExportFlow::test_export_to_excel_flow`. The Workout Log endpoint also calls `create_excel_workbook` and already tests workbook headers and ordering (`routes/workout_log.py:163`, `tests/test_workout_log_routes.py:714`). The shared error paths are in the Session Summary list.
- **Fatigue regression pytest** — `tests/test_fatigue_reporting_day.py`, `tests/test_fatigue_routes.py`, `tests/test_fatigue_context.py`, and `tests/test_fatigue_heatmap_mapping.py` cover the unchanged helper, loader, and direct consumers. The planned `utils/fatigue_data.py` edit changes its module text. The merged `utils/_fatigue/period.py` already has the desired wording.
- **Chromium** — run `e2e/summary-pages.spec.ts` in the fresh, disposable E2E runtime. It checks URL-bound persistence and visible warning labels during refresh (`e2e/summary-pages.spec.ts:530`) and the real workbook download (`e2e/summary-pages.spec.ts:623`). The API and workbook pytest regressions provide the midnight and file-content coverage.
- **Inventory and type gates** — regenerate via `python scripts/generate_test_inventory.py` and verify with `--check`. Run `npx tsc --noEmit` and the repo-wide `scripts/pyright_baseline_diff.py` using the workflow inputs before Gate 2. Python edits trigger the baseline check even when the change leaves TypeScript untouched. [Quality Gate](../ai_workflow/QUALITY_GATE.md)
- **Diff-time review and PR gates** — use `/unslop` with `code-reviewer`, `product-risk-reviewer`, and `unslop-reviewer`. Run required PR checks, including the POSIX default-zone cases under the Ubuntu Python job. The scoped changes already yield a meaningful targeted union.

## Fixture and baseline impact

Use the existing `clean_db`, `exercise_factory`, `workout_plan_factory`, and `workout_log_factory` fixtures. The `app` fixture, blueprint registration, schema, and visual baselines need no edits. The historical Program Backup browser flake is outside these scoped paths.

### Product-risk reviewer (`/root/product_risk_reviewer`)

### Product-risk review — #772 Plan v1

**P1 · Should fix · Name both per-session metrics in the regression plan.** Section 0 shows the change in effective sets per session, and Plan v1 item 5 calls for assertions on averages and warnings. `utils/session_summary.py:204–219` reports `sets_per_session` in the selected RAW or EFFECTIVE mode, calculates `effective_per_session` separately, and bases the warning on the effective value. A fixture whose raw and effective totals coincide can miss a regression that calculates the warning from the displayed raw value. Keep the two count-direction examples and require a fixture with different raw and effective totals. Assert both per-session fields and the effective-set warning across both counting modes.

**P2 · Should fix · Describe what a reporting day means in the product and migration notes.** Plan v1 items 1 and 7 cover the shared rule and documentation, but the migration-note list only mentions interpreting existing timestamps at read time. The merged #765 approval explicitly accepts that a host time-zone change can move past workouts to another reporting day (`docs/fatigue_reporting_day/PLANNING.md:119–124`). The original timestamp is when the workout was added to the Workout Log (`utils/export_service.py:489–492`). State both facts in the Session Summary documentation and PR migration notes so users can account for changed counts, warnings, and newly exported dates after a time-zone change.

**P3 · Minor · Use plain language in the workbook note.** Plan v1 item 4 calls the computer the “app host.” The existing product guide uses “this computer’s time zone” (`docs/product/APP_FLOW.md:562`). Use identical text on both workbook paths, such as “Session dates use the exporting computer’s local calendar at export time.” This identifies the calendar for a reader who opens the workbook on another machine.

The merge and split examples match the existing warning thresholds. The plan preserves the informational warning behavior and the approved limits on changes to Fatigue, storage, and export layout.

**Plan respects product invariants.**

## Response matrix

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| A1 · Preserve SQLite's date-bound range | Architecture | Accept | Normalize supplied bounds together and compare ISO strings. Cover year 0000 and invalid or reversed ranges. |
| A2 · Specify bounded-query performance check | Architecture | Accept | Measure elapsed time and rows materialized for a one-day and empty window before and after. Address a material regression while preserving all candidate timestamps and a single local-day conversion. |
| T1 · Stabilize existing time-window tests | Test strategy | Accept | Pin existing date expectations to UTC with the genuine helper and exercise east and west offsets in new tests. |
| T2 · Cover the host zone default end to end | Test strategy | Accept | Run unpatched POSIX cases for Summary and both Excel paths. Cover supported bound forms and use a genuine-helper spy to check single conversion. |
| T3 · Preserve workbook path contracts | Test strategy | Accept | Inspect real workbook bytes for date basis, note, ordering, eligibility, raw UTC, and empty-sheet behavior. |
| P1 · Assert displayed and effective averages | Product risk | Accept | Seed different raw and effective totals. Prove both averages, warnings, and flags in both counting modes for both count directions. |
| P2 · Explain timestamp source and time-zone changes | Product risk | Accept | Explain when a workout is timestamped and how read-time host time-zone changes can move historical days. Include both in the PR migration notes. |
| P3 · Name the exporting computer in the workbook note | Product risk | Accept | Use identical plain-language header notes in both workbook paths. |

## Plan v2

**Goal**

Use Fatigue's host-local reporting day for the Session Summary date filter and session count and both Excel exports.

**Scope**

- Use the merged `utils.fatigue.reporting_day(value, tz=None)` for existing logged timestamps and retain the current route and workbook contracts.
- Update the product guide and stale rollout commentary and provide regression evidence and migration notes. The calculation change is limited to which day the same workout belongs to.

**Artifacts**

| Path | Change | Notes |
|---|---|---|
| `utils/session_summary.py` | Modify | Use one local reporting day for both inclusive filtering and routine/muscle date sets. Preserve existing supported request bounds and downstream fields. |
| `utils/export_service.py` | Modify | Share local ISO date projection between the standard and streaming Session Summary sheets. |
| `utils/export_utils.py` | Modify | Use one shared header-cell calendar note helper across the two workbook writers. |
| `docs/product/APP_FLOW.md`, `utils/fatigue_data.py` | Modify | Document the current behavior and remove the obsolete UTC-only passages. |
| `utils/_fatigue/period.py` | Verify | The merged module already describes the shared date rule. Check for stale wording without changing the helper. |
| `tests/test_session_summary.py`, `tests/test_session_summary_routes.py`, `tests/test_exports.py` | Modify | Cover both count directions, bounds, the production host-zone default, and actual workbook output. |
| `docs/test_inventory/TEST_INVENTORY.md`, `docs/test_inventory/TEST_INVENTORY.json` | Regenerate | Refresh both from the suite when case counts change. |

**Sequence**

1. In Session Summary, retain existing plan joins, routine scoping and query benefits where supported. Normalize supplied request bounds in one parameterized `DatabaseHandler.fetch_one()` call with `DATE(?)` on the request parameters. Keep normalized bounds as ISO strings, including valid year 0000. Missing or empty bounds are open, while supplied values that normalize to `NULL` and reversed bounds yield the current HTTP 200 result with zero sessions, `no_data` where applicable, and intact planned totals. The date filter applies to logged session counts only.
2. Fetch the original `wl.created_at` values for relevant log rows via `DatabaseHandler`. Use the merged `reporting_day` once for each examined row and compare its ISO date to the normalized bounds. Use that same result for the distinct date set per routine and muscle. A timestamp the helper cannot date contributes no session day. Keep the existing formulas and warning thresholds. Measure elapsed time and rows materialized before and after for a one-day window with matches and an empty window against the same representative, synthetic multi-year routine. Use the current branch and disposable fixtures. If the change materially regresses a bounded case, address it before completion with a lossless candidate or paging strategy through `DatabaseHandler` that still sends every potentially matching timestamp through the same helper once. Report the benchmark measurements and chosen strategy with Gate 2.
3. In both Session Summary export queries, select `wl.created_at AS session_date`. Keep each path's own header order, row predicates, timestamp ordering, row cap, and sheet selection. A shared export conversion replaces the raw value in that key with the helper's ISO date or `None` for an empty cell. The shared helper owns the only UTC-to-local workout date conversion. Keep the original Workout Log `created_at` projection and cell representation. Export SQL selects timestamps directly.
4. After writing the header row, `_write_worksheet` and `stream_excel_response` both call the same helper. For Session Summary, call XlsxWriter `worksheet.write_comment(0, column_index, text)` on the existing `session_date` header cell with the text “Session dates use the exporting computer’s local calendar at export time.” The note is attached to the existing cell and the header string remains `session_date`.
5. Pin the current `TestTimeWindowFiltering` class and the two-routine inclusive-bounds route fixture to UTC through a wrapper around the genuine helper. Preserve their expected counts and planned totals. Use the 12-effective-set cases from Section 0 and a distinguishable raw total for the count-direction regressions. Assert both `sets_per_session` and `effective_per_session`, the effective-set warning, and the warning flags in RAW and EFFECTIVE modes. Cover both east and west zones through the genuine helper, inclusive equal endpoints, one-sided and missing or empty bounds, a previously accepted timestamp-form bound, `0000-01-01`, reversed bounds, and invalid bounds with the current `no_data` and planned totals. Check routine/muscle isolation and the handling of unreadable and date-only timestamps. A genuine-helper spy in a representative bounded case and in each export path verifies that no selected timestamp is converted twice.
6. Exercise `GET /export_to_excel` and `POST /export_large_dataset` in both streaming modes that include Session Summary. Open workbook bytes with normal openpyxl loading. Assert each path's header sequence, eligibility of distinguishable scored and planned-only rows, original timestamp order, local ISO dates and exact note on the literal `session_date` header cell. Include a comma-fraction timestamp that SQLite cannot date and one eligible row with a `NULL` or unreadable timestamp whose date cell remains blank. Check the actual raw UTC value and cell representation in both all-sheet workbooks, and verify the existing workbook shape when Session Summary has no rows. On POSIX, use a restored, process-scoped time zone following `tests/test_fatigue_reporting_day.py` to verify the same boundary timestamp through an unpatched bounded Summary request and both unpatched XLSX endpoints. Keep the injected east/west cases runnable on Windows.
7. In the product guide and PR migration notes, identify the stored timestamp as the instant the workout was added to the Workout Log. Explain that the app uses the computer's local calendar at read time, so changing its time zone can move past workouts to another day, affect averages and warnings, and change dates in newly exported files. Include both before/after count examples using the same rows and describe the date-filter effect near midnight. Remove the obsolete UTC-only text from `APP_FLOW.md` and `utils/fatigue_data.py`. Verify `utils/_fatigue/period.py` keeps its merged description.
8. Complete the targeted checks and diff-time review gates below. Bring the final diff, boundary/workbook regression evidence, benchmark measurements and any review findings to the owner for Gate 2. Obtain separate approval to merge the named PR.

**Expected gates**

- Session Summary pytest focuses on `tests/test_session_summary.py`, `tests/test_session_summary_routes.py`, `tests/test_downstream_normalization.py::test_session_summary_uses_canonical_muscles`, `tests/test_summary_projection_states.py`, `tests/test_error_page_contract.py`, `tests/test_rep_range_integrity.py`, and `tests/test_utils_package.py`.
- Excel pytest focuses on `tests/test_exports.py`, `tests/test_export_weekly_summary_sheet.py`, `tests/test_export_blank_rep_bounds_contract.py`, `tests/test_export_blank_rep_bounds_gate0.py`, `tests/test_workout_log_routes.py::TestExportWorkoutLog`, and `tests/test_ui_flows.py::TestExportFlow::test_export_to_excel_flow`.
- Fatigue regression pytest focuses on `tests/test_fatigue_reporting_day.py`, `tests/test_fatigue_routes.py`, `tests/test_fatigue_context.py`, and `tests/test_fatigue_heatmap_mapping.py`.
- Run `e2e/summary-pages.spec.ts` in a fresh disposable Chromium runtime. API and XLSX pytest tests exercise the date boundary and file contents.
- Regenerate the inventory with `python scripts/generate_test_inventory.py` and verify with `--check`. Run `npx tsc --noEmit` and `scripts/pyright_baseline_diff.py` with the workflow inputs before Gate 2.
- Apply `/unslop` with `code-reviewer`, `product-risk-reviewer`, and `unslop-reviewer`. Run the required PR checks, including the POSIX default-zone cases under Ubuntu Python.

## Sign-off

- [x] Gate 0 complete.
- [x] Every finding has a disposition.
- [x] Agent provenance complete.
- [x] Owner approved Plan v2 (Gate 1).
- [x] Ready to implement.

**Owner approval** (verbatim)

> I approve Gate 1 for #772: Plan v2 in `docs/workout_reporting_day/PLANNING.md` (blob `12f6bbcc`) with all response-matrix dispositions. Proceed with implementation. Bring Gate 2 before committing, including the bounded-query benchmark, and ask separately to merge.

## See also

- [Plan council workflow](../../.claude/commands/council-plan.md)
- [Quality Gate](../ai_workflow/QUALITY_GATE.md)
- [Merged #765 planning record](../fatigue_reporting_day/PLANNING.md)
