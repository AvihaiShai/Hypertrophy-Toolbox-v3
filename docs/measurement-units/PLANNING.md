# Plan Review — Metric and imperial measurements

Work item [#893](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/893) is independent of the system-wide week-start preference in #892 and the week preview in #885.

**Gate 1 approved with three revisions.** The active acceptance criteria and Plan v2 reflect the [owner’s decisions in #893](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/893). Excel is the only export in this issue. CSV is separate in [#894](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/894). Imperial progression depends on experience, and fresh load suggestions follow the approved equipment increments. These decisions supersede the corresponding Gate 0 assumptions, Plan v1 proposals and original review examples.

## Section 0 — Requirements Brief

**Raw request** (verbatim)

> &#x20;please note: regarding the 1st day of the week it should be system wide not just for fatigue.
>
> in addition,
> we should expand this feature futher also for metric system and impirical system.\
> meaning KG or LBS to be used and aligned across the app.

**Problem**

People using imperial equipment and measurements need to enter, review and export familiar units while preserving the accuracy of their existing records. Converting a metric progression step directly to pounds can also produce an impractical load.

**Acceptance criteria**

1. Given a new or existing profile without a saved unit choice, when the user opens Profile, then one measurement setting defaults to Metric. Selecting Imperial persists across restarts and leaves the week-start preference unchanged.
2. Given a saved choice, when the user enters, edits or reads a weight anywhere in the app, then the value and its unit appear in kilograms or pounds as selected. This covers Profile, reference lifts, body composition, plans, logs, history, estimates, goals, progression, charts, backup previews, validation messages and explanatory text. Weight-derived volume uses the corresponding load unit.
3. Given the same choice, when the user enters or reads height, then Metric uses centimeters and Imperial uses feet and inches. Neck, waist and hip measurements use centimeters or inches respectively.
4. Given saved measurements, untouched fields or a draft, when the user switches units, reopens the app, restores a draft or edits an unrelated field, then the original quantities remain intact. Preserve the full precision of canonical kg/cm values. Never write rounded display values back over untouched data or convert the same input twice.
5. Given Imperial, when the app progresses an existing load, then it applies one 5 lb step for novices or 10 lb for experienced lifters, reversing direction for assistance. Fresh positive estimates have a minimum of one applicable increment. Barbells, Smith machines, trap bars and plates use 2.5 lb increments with a 45 lb floor for complex lifts only. Dumbbells round per hand to 2.5 lb below 25 lb and 5 lb above it. Exactly 25 lb stays unchanged. Machines and cables use 5 lb increments. Kettlebells and medicine balls use 2.5 lb increments. Preserve bodyweight zero, metric behavior, entered values, explicit goals and historical loads.
6. Given either preference, when the user exports to Excel, then the workbook uses numeric measurements and derived volume with unambiguous units matching the selection.
7. Given either preference, when the user backs up, restores or transfers a plan to the log, then internal quantities remain metric. Displaying those measurements in the selected system preserves their physical values.

**Calculation surface**

- Review `utils/_profile_estimator/core_math.py::round_weight`, `utils/plan_generator.py::get_estimated_weight`, `utils/progression_plan.py::_calculate_weight_increment`, the estimate path in `utils/profile_estimator.py` and goal entry and display in `static/js/modules/progression-plan.js`. Keep calculations metric except for the approved imperial load rounding and progression rules. Apply conversions consistently to inputs, displays, weight-derived totals and exports.
- Worked example with the same record before and after switching units. Metric reads 45.359237 kg, 177.8 cm height and 81.28 cm waist. Imperial reads 100 lb, 5 ft 10 in and 32 in. Entering those imperial values restores the original metric quantities. Ten repetitions at that load represent 453.59237 kg·reps or 1,000 lb·reps.
- A 100 lb load progresses to 105 lb for novices and 110 lb for experienced lifters. A raw barbell suggestion of 101.4 lb rounds to 102.5 lb. A manually entered 101.4 lb remains 101.4 lb.
- Include migration notes in the PR description and update coverage for existing profiles, full-precision round trips, repeated switching, mixed entry over time, untouched fields, drafts, input boundaries, suggestions, goals, Excel under both preferences and metric backup/restore.

**In scope**

One system-wide measurement preference, actual conversion of weights and lengths, practical imperial recommendations, and consistent Excel output. Preserve existing metric records without rewriting history.

**Out of scope**

CSV export (#894), changes to the approved week-start behavior, routine preview, historical measurements, backup units or unrelated training formulas.

**Open questions for the user**

None blocking the approved scope.

### Section 0 sign-off — Gate 0

**Original owner response** (verbatim, superseded in part by Gate 1)

> I approve option 2, full metric/imperial: one Profile setting, metric by default, covering all weights (kg/lb) and lengths (cm/ft-in for height, in for neck/waist/hip) for inputs, displays and Excel/CSV exports across the app. Store data in kg/cm at full precision so values round-trip exactly and switching units never changes saved data; backups and restore stay in metric. In lb mode, round weight suggestions and progression steps to practical lb increments (5 lb progression step, 2.5 lb barbell rounding) instead of converted kg steps. Track units as its own issue, separate from the week-start setting, which stays system-wide as approved.

- [x] Owner approved full metric and imperial coverage, metric defaults, full-precision storage and metric backup and restore.
- [x] Original export and rounding scope revised at Gate 1 as recorded above.
- [x] Units tracked separately in #893.

---

## Plan v1

**Historical proposal.** This section and the original reviewer reports below preserve the review history. Use the approved Plan v2 for implementation, including its revised export, progression and equipment requirements.

**Goal** — A Profile choice controls measurement entry, presentation, recommendations and exports while preserving the exact metric values behind existing records.

**Scope** — Criteria 1–7 above. Keep existing data access, export boundaries, stored history, backup formats and non-weight calculations unchanged. The choices below are proposals for review.

**Effort** — L. After Gate 1, automation-qa writes acceptance tests and senior-developer implements the approved plan. Use a separate future branch `feat/893-measurement-units` from then-current `main`. No dependency on #885 or #892. Leave their plans and branches untouched.

### Artifacts and decisions

| Path | Change | Contract |
|---|---|---|
| `utils/database.py`, `utils/measurement_units.py` | In `add_user_profile_tables`, add `user_profile.measurement_system TEXT NOT NULL DEFAULT 'metric'` checked against `metric` and `imperial`. Check the column before altering an existing table. | Missing row reads as metric. Upsert just this preference on conflict. Repeated initialization preserves demographics and settings. No measurement backfill. |
| `routes/user_profile.py`, `templates/user_profile.html`, `static/js/modules/user-profile-settings.js`, `static/js/modules/user-profile.js` | Independent autosave selector. `POST /api/user_profile/measurement_system` accepts `{"measurement_system":"imperial"}` and echoes the confirmed field in success `data`. Use existing validation and error helpers. | Reject missing or unknown values and non-strings with 400. Replace the demographics POST’s `SELECT *` with the original explicit projection. Preserve all other API keys and metric payloads. |
| `utils/measurement_units.py`, `templates/base.html`, `static/js/modules/measurement-units.js` | Provide the saved preference to templates on pages that use measurements. Share conversion and formatting rules across Python and browser code with parity fixtures. | Convert only at input and presentation boundaries. Use 0.45359237 kg/lb and 2.54 cm/in. Preserve original canonical values separately from formatted text. |
| `templates/`, `static/js/modules/`, corresponding `routes/` and `utils/` | Inventory each measurement field and consumer before edits. Cover Profile and reference lifts, body composition, plan and log editors, suggestions, history, charts, progression, goals, summary volume, backup previews and validation copy. | Keep sort keys, comparisons, body composition math, chart source data, submitted API values and backup records in metric. Convert chart axes, tooltips, signed changes, totals and labels once. Retain per-hand and assisted-load conventions, zero and missing states. |
| `utils/_profile_estimator/core_math.py`, `utils/profile_estimator.py`, `utils/plan_generator.py`, `utils/progression_plan.py`, `static/js/modules/progression-plan.js` | Pass the saved system explicitly through fresh estimate, generated load and progression paths. Keep pure helper defaults metric. | Apply imperial rules once to fresh suggestions. Return full metric quantities. Keep current, entered, logged, learned and restored source measurements intact. |
| `static/js/modules/exports.js`, Plan More menu, `routes/exports.py`, `routes/workout_log.py`, `utils/export_service.py`, `utils/export_utils.py` | Expose Excel and CSV choices for the corresponding existing exports. Project canonical rows through the same unit-aware formatting for each format. | Match each existing export’s datasets, filters, caps, error handling and empty behavior. Exclude all additional profile or personal data. |
| `utils/CLAUDE.md`, `docs/product/APP_FLOW.md`, `docs/product/BACKEND_SCHEMA.md`, `tests/`, `e2e/`, `static/js/modules/__tests__/`, `docs/test_inventory/` | Document measurement ownership, migration and contributor rules. Test actual form, calculation, file and restore boundaries. | Require every new measurement consumer to use the shared rules. Regenerate inventory after tests. Include migration and behavior notes in the PR. |

### Conversion and editing

- Display weights and weight-derived volume to at most two decimals, lengths to at most two decimals, trimming trailing zeros. Preserve current metric formatting where already defined. Show imperial height as separate integer feet and decimal inches, carrying rounded 12 inches into the next foot. Accept inches from 0 up to but excluding 12. Validate combined height and all weights against the existing physical bounds in metric. Keep precision beyond display digits on input and in canonical storage.
- Track the canonical value and original rendered field value. Submit the original for untouched fields. Treat feet and inches as one height measurement. Convert an edited quantity once using its entry unit and retain the canonical result at storage precision. Audit numeric parsers, field steps, API validation, SQL writes and response rounding for loss. Preserve blank versus zero. Keep unit-independent reps, percentages, counts, time and BMI unchanged.
- Retain unsaved edits across preference changes. Keep canonical draft values with a version marker, read legacy drafts as metric and preserve incomplete text with its source unit until valid. Refresh visible values and labels after confirmed save and on return to a stale page, without resubmitting or reinterpreting drafts. Keep a pending or failed preference from affecting edit interpretation.

### Recommendation rules proposed for review

- Preserve metric behavior in `round_weight`, `get_estimated_weight` and `_calculate_weight_increment`. In imperial mode convert the unrounded estimate to pounds before rounding. Use the approved 2.5 lb barbell increment. Keep the existing complex-lift floor physically intact by choosing the first valid increment at or above 20 kg, which is 45 lb.
- Propose 1 lb and 2.5 lb per hand for the existing 0.5 kg and 1 kg dumbbell categories respectively, and 2.5 lb for other loaded equipment. Use nearest increment with halfway cases rounded upward for positive loads. Preserve bodyweight zero, assistance direction and existing eligibility rules. Never round a retrieved historical measurement merely for being displayed.
- Use the approved 5 lb progression step at both experience levels in imperial mode. Preserve metric 2.5 kg and 5 kg behavior. Derive goal defaults consistently in the backend and browser, applying the step once in the direction of improvement. Keep explicit goal values as entered. Convert only weight-type goals, including mixed history and exports.

### Export behavior

- Resolve the preference once per download. Cover `collect_excel_sheets` (up to seven existing sheets), `build_summary_sheets`, `stream_export_rows` and the separate Workout Log route. Preserve numeric Excel cells. Use explicit unit headers for homogeneous fields and a per-row unit for mixed goal values. Label load × repetitions as kg·reps or lb·reps. Split imperial height into numeric feet and inches wherever height already occurs.
- Propose a UTF-8 CSV for each single-table download and a ZIP of one CSV per included sheet for multi-table downloads. Preserve the selected export’s row scope and streaming limits. Use standard CSV quoting, neutralize spreadsheet formulas in untrusted text fields and retain numeric negatives as numbers. Keep backup and restore payloads metric.

### State transitions

| Start state → event | Expected result | Test |
|---|---|---|
| Empty or populated legacy database → initialize twice | Metric default, no profile on read, existing values survive | Schema and migration pytest |
| Confirmed Metric → Imperial save pending | One request, selector disabled, existing labels stay confirmed | Delayed-response Chromium |
| Save fails → retry | Prior selection restored, error announced, retry persists and updates controls | Route pytest and Chromium |
| Hidden editor or stale tab → reopen after switching | Correct units, preserved unsaved values, no duplicate conversion | Chromium with two pages |
| Saved measurements → toggle repeatedly and save an unrelated field | Exact stored quantities survive, including split height and legacy drafts | API and database comparisons, browser draft tests |
| Empty, zero or assisted load → edit, reload or restore | Missing stays distinct from zero, assistance direction survives, invalid input rejected | Python and JS parity plus Chromium |
| New estimate → set or edit a goal | Approved increments used once, history unchanged, mixed goal types remain distinct | Estimator, generator and progression pytest and Chromium |
| Populated or empty dataset → export in each system | Matching row scope, numeric values, units and empty behavior in Excel and CSV | Parse workbook, CSV and ZIP, including stream and log paths |
| Imperial selected → erase and recreate, then restore metric data | Empty profile defaults to Metric. Restored measurements preserve exact stored quantities | Isolated erase and backup/restore smoke |

### Sequence

1. Map measurement consumers and persisted drafts, including hidden controls, frontend defaults and server-rendered data. Pin metric behavior, current API contracts and baseline export datasets with tests.
2. Add the schema migration, preference endpoint and shared conversion rules. Verify full-precision storage and Python/JS parity with the worked examples.
3. Wire Profile, editors, goals, recommendations, charts, history and previews. Test stale and restored state before connecting export projections.
4. Add Excel/CSV coverage, update documentation and inventory, then present migration notes, verification and review evidence before commit.

### Expected gates

Pending test-strategist review. Run `/verify-and-polish` with full pytest and Chromium `/verify-suite`, seeded visual checks separately, Vitest, TypeScript, pyright baseline diff, inventory regeneration and check, scripted `/verify`, interactive smoke and isolated backup/restore. Include accessibility, mobile, error recovery and metric regression checks. Require independent code, architecture, product-risk and unslop reviews, plus manual contributor-guide review. Gate 1 precedes implementation and Gate 2 precedes commit.

## Agent provenance

| Role | Agent ID |
|---|---|
| `product-manager` — Plan v1 | `/root/product_manager` |
| `architecture-reviewer` | `/root/architecture_reviewer` |
| `test-strategist` | `/root/test_strategist` |
| `product-risk-reviewer` | `/root/product_risk_reviewer` |
| `product-manager` — matrix and Plan v2 | `/root/product_manager` |
| Same PM resumed? | Yes |
| Evidence gap | None |

## Reviewer reports (verbatim)

### architecture-reviewer — `/root/architecture_reviewer`

````markdown
Plan v1, State transitions — The stale-tab requirement lacks a read contract.
Risk: A restored page can interpret an imperial draft as metric because its server-rendered setting predates the change.
Fix: Add GET on the preference endpoint using `DatabaseHandler` and `success_response()`. Recheck on page restoration or return to visibility. Preserve each draft’s entry unit during pending or failed reads.

`utils/strength_calibration.py:600,646` — Calibration promotion rounds the converted weight to two kg decimals before persisting a reference lift.
Risk: A promoted 100 lb load becomes 45.36 kg, losing its original precision.
Fix: Include the promotion and overwrite paths explicitly, retain the unrounded canonical product, and test per-hand conversions through the persisted lift.

`routes/exports.py:29,127,164`, `routes/workout_log.py:168` — The CSV and ZIP download contract is unspecified.
Risk: The existing client assumes XLSX filenames, and single-sheet results can change the response type.
Fix: Define an optional format parameter with XLSX as default, supported values, validation errors, empty outcomes, MIME types and `Content-Disposition` filenames. Have clients use the returned filename.
````

### test-strategist — `/root/test_strategist`

````markdown
## Required gates
- Retain Plan v1’s `/verify-and-polish` and `/verify-suite`, independent reviewers, scripted `/verify`, interactive and backup/restore smoke, Vitest, TypeScript, pyright baseline diff, inventory regeneration/check and contributor-guide review. Run visuals separately with `PW_VISUAL_SEED=1`. Record any `e2e/program-backup.spec.ts:79` recurrence and rerun in isolation.

## Existing coverage
- `tests/test_database_user_profile.py`, `test_user_profile_routes.py`, `test_body_composition_routes.py` and `test_app_factory.py` cover persistence, validation and registration.
- `tests/test_profile_estimator.py`, `test_plan_generator.py`, `test_progression_plan_utils.py`, `test_exports.py` and `test_program_backup.py` cover metric behavior and contracts.
- Chromium `user-profile`, `body-composition`, `workout-plan`, `workout-log`, `progression`, `summary-pages` and `program-backup` cover existing flows.

## Coverage gaps
- `utils/weekly_summary.py:210–212` and `utils/session_summary.py:292–294` round volume before presentation. Converting 453.59 kg·reps produces 999.99 lb·reps. Pin 1,000 in both summary tests and parsed exports using the original 453.59237. Preserve existing metric API precision.
- Add `tests/test_measurement_units.py` and `measurement-units.test.js` with shared physical bounds, fractional height carry, blank/zero, halfway rounding and exact untouched values. Check calibration, estimate traces, mixed goals and assisted progression.
- Extend `tests/test_exports.py:134–153` to assert exact unit headers, numeric cells, CSV/ZIP scope, formula protection and streaming parity.
- Add `e2e/measurement-units.spec.ts` covering pending edits across tabs, failed save, legacy drafts, raw stored values, downloads and restored metric records under Imperial.

## Conftest / fixture work
No new table or blueprint. Restore the prior setting in teardown and test both migration orders with #892.

## Verdict
Full `/verify-suite` required.
````

### product-risk-reviewer — `/root/product_risk_reviewer`

````markdown
Plan v1, conversion and editing — Reference-lift promotion still rounds measured loads.
Invariant at risk: Criterion 4, full-precision measurements.
Risk: `utils/strength_calibration.py:600,647` rounds a 100 lb log from 45.359237 kg to 45.36 kg before saving it as a reference lift.
Fix: Preserve the measured load through promotion, applying only the existing per-hand conversion. Verify the saved value after switching back to metric.

Plan v1, recommendation rules — The plan leaves progression direction ambiguous.
Invariant at risk: Criteria 4–5, unchanged metric behavior and a single 5 lb step.
Risk: `utils/progression_plan.py:243,270` distinguishes increases and reductions, but `static/js/modules/progression-plan.js:224` adds the increment on fallback. For assisted exercises, less assistance represents improvement (`utils/workout_log.py:36`).
Fix: Specify increase, reduction and assistance behavior for both server results and browser fallback, including the zero boundary. Preserve existing metric behavior and flag any proposed change to its direction for owner review.

**Needs revision**
````

## Response matrix

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| Stale preference on return | Architecture | Accept | Add GET and preserve entry units during pending, failed and stale reads. |
| Calibration promotion and overwrite lose precision | Architecture | Accept | Remove intermediate kilogram rounding and test persisted per-hand values. |
| Download formats and filenames undefined | Architecture | Accept with owner revision | Preserve Excel contracts on all four routes. CSV and ZIP proposals belong to #894. |
| Full verification and independent reviews | Test strategy | Accept | Retain every gate, run seeded visuals separately and isolate any backup flake. |
| Existing coverage and full suite | Test strategy | Accept | Extend named suites and run full pytest and Chromium. |
| Premature volume rounding | Test strategy | Accept | Convert raw aggregates before display and export. Preserve metric API precision. |
| Missing parity and calculation tests | Test strategy | Accept | Add shared Python and JS fixtures covering bounds, carry, rounding, traces, goal types, assistance and untouched precision. |
| Export checks too shallow | Test strategy | Accept with owner revision | Parse Excel workbooks and compare exact headers, numeric values, stream parity, row scope and safe text. CSV checks belong to #894. |
| Browser coverage gaps | Test strategy | Accept | Exercise cross-tab edits, failed saves, drafts, actual storage, downloads and restored records. |
| Fixture isolation and migration order | Test strategy | Accept | Restore prior settings after failures and verify both orders with #892. |
| Measured weight changes after promotion | Product risk | Accept | Switch back to metric and verify the exact persisted reference lift. |
| Direction and zero boundary | Product risk | Accept with owner revision | Pin novice and experienced imperial progression and browser fallback for ordinary and assisted loads. Keep metric behavior unchanged. |

## Plan v2

**Goal and scope** — Deliver criteria 1–7 across the app. Keep all measurements at full stored precision in kg/cm. Keep backups, restore and internal Plan → Log transfers metric. Only new recommendations use the approved imperial calculation rules. Excel is the sole export format in #893.

**Effort and ownership** — L. Work began on `feat/893-measurement-units` from updated `main` at `fef9f790` after PR #896 merged and #892 closed. Automation-qa writes acceptance tests before senior-developer implements the change.

### Sequence and artifacts

1. **Pin current behavior.** Map measurements in templates, forms, API responses, persisted drafts, calculations, exports and backups. Extend the suites in the test-strategist report. Add `tests/test_measurement_units.py` and `static/js/modules/__tests__/measurement-units.test.js` with shared fixtures for the Section 0 examples, physical bounds, fractional height carry, blank versus zero, halfway rounding and untouched values. Add `e2e/measurement-units.spec.ts` for the transitions below. Restore the previous setting in teardown even on failure.
2. **Persist and retrieve the choice.** In `utils/database.py`, extend `add_user_profile_tables` for fresh and legacy profiles with `measurement_system TEXT NOT NULL DEFAULT 'metric'` constrained to `metric` and `imperial`. Check before ALTER, without rewriting measurements. Test both migration orders with #892. In `utils/measurement_units.py`, read via DatabaseHandler, returning Metric without creating a missing row. Upsert just the setting on conflict. In `routes/user_profile.py`, add GET and POST on `/api/user_profile/measurement_system`. Both use `success_response(data={"measurement_system":"imperial"})` for an imperial profile. POST accepts the same field and rejects missing, non-string or unknown values with 400. Use the existing error helpers and explicitly project the original demographics POST fields. Reuse the existing table and blueprint.
3. **Control edits and restored state.** Render the choice via `templates/base.html` on relevant pages. Wire the independent Profile selector in `templates/user_profile.html`, `user-profile-settings.js` and `user-profile.js`. Use `static/js/modules/measurement-units.js` for browser conversions and state. Recheck GET on restored pages and return to visibility. Ignore stale responses. While saving or rechecking, and after failure, retain confirmed units and each draft’s entry unit. On success, refresh labels and values from canonical quantities. Version drafts, read legacy drafts as metric, and keep incomplete text tagged with its entry unit until valid. Never submit a rounded rendering for an untouched field.
4. **Convert measurements at their boundaries.** Apply the rules below to Profile, reference lifts, body composition, plan and log editors, history, estimates and traces, progression, goals, charts, validation text, summary pages, backup previews and downloads. Audit SQL writes, validators and API serialization for precision loss. Keep existing response shapes and metric contracts. In `utils/strength_calibration.py`, preserve the unrounded measured product in both promotion and overwrite, applying only the existing per-hand factor. Test the persisted lift after switching back to Metric.
5. **Connect recommendations and exports.** Implement the rules below, testing both the browser and server. Update `utils/CLAUDE.md` to require shared measurement handling for future consumers, `docs/product/APP_FLOW.md` for user behavior and download outcomes, and `docs/product/BACKEND_SCHEMA.md` for migration. Regenerate `docs/test_inventory/`. Include compatibility, migration and imperial calculation notes in the PR.

### Measurement and calculation rules

- Use 0.45359237 kg per lb and 2.54 cm per inch. Convert valid edits once from their entry unit. Keep physical validation bounds, sorting, comparisons, body composition formulas, counts, percentages, BMI and non-weight goals unchanged. Retain per-hand and assisted-load meaning. Display imperial values to at most two decimals with trailing zeros trimmed. Preserve existing metric formatting. Treat integer feet and decimal inches as one field, require inches in [0, 12), and carry 12 displayed inches into the next foot. Show neck, waist and hip in inches under Imperial.
- In `utils/weekly_summary.py` and `utils/session_summary.py`, retain raw volume internally for presentation and export before metric API rounding. Use the same unrounded source for chart values and tooltips. Assert 453.59237 kg·reps yields 1,000 lb·reps in each summary and parsed export. Preserve current metric API precision.
- **Fresh estimates only.** In `utils/_profile_estimator/core_math.py::round_weight`, `utils/profile_estimator.py` and `utils/plan_generator.py::get_estimated_weight`, pass the system explicitly with metric defaults. Use the selected exercise's equipment and tier. Convert the unrounded estimate to lb, round once to the nearest increment with positive ties upward, and return its full-precision canonical kg value. Preserve eligibility, bodyweight zero, zero estimates, history, added load, assistance and per-hand entries.
- **Owner clarification, 2026-12-12.** Every fresh positive imperial estimate has a minimum of one applicable increment. Barbells, Smith machines, trap bars and plates use 2.5 lb increments with a 45 lb minimum for complex lifts only. For dumbbells, use the raw per-hand estimate to choose 2.5 lb increments below 25 lb and 5 lb above 25 lb. Exactly 25 lb stays 25 lb. Machines and cables use 5 lb increments. Kettlebells, medicine balls and other eligible loaded equipment use 2.5 lb increments. Keep metric behavior unchanged.
- **Acceptance coverage.** Exercise small positive inputs, zero, equipment aliases and both complex and non-complex lifts. Generate the same novice horizontal push from a 40 kg starting estimate with a barbell and a machine. Expect 87.5 lb and 90 lb respectively, stored in kg. Both metric cases remain 40 kg.
- **Progression takes priority over equipment rounding.** In `utils/progression_plan.py::_calculate_weight_increment`, its callers and `static/js/modules/progression-plan.js`, use one exact step from the actual load, 5 lb for novices and 10 lb for experienced lifters. Ordinary improvement adds the step and regression subtracts it. Assisted improvement subtracts the step from assistance and regression adds it. Clamp reductions at zero. From 103 lb, novice and experienced improvement yields 108 and 113 lb respectively, or 98 and 93 lb for assistance. From 3 lb assistance both reach zero. Never apply equipment rounding to progression. Use the server result when present, including zero. Apply identical rules only when the browser needs a fallback. Preserve explicit goals and existing metric direction and steps of 2.5 or 5 kg.

### Excel download contract

- Keep the existing contracts for `GET /export_to_excel`, `POST /export_summary`, `POST /export_large_dataset` in `routes/exports.py` and `GET /export_workout_log` in `routes/workout_log.py`. Preserve methods, filters, caps, streaming limits, dataset boundaries, attachment filenames and `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
- Resolve the system once per workbook. In `utils/export_service.py` and `utils/export_utils.py`, use the same projection for `collect_excel_sheets` (up to seven existing sheets), `build_summary_sheets`, `stream_export_rows` and log exports. Preserve numeric Excel cells. Specify units in homogeneous headers and per row for mixed goal types. Use kg·reps or lb·reps for load × repetitions, and separate numeric feet and inches only where height is already exported. Protect untrusted text against spreadsheet formulas and retain numeric negatives.
- Preserve empty XLSX outcomes. All-data and summary exports return 200 with a No Data sheet. Large exports return 200 and skip empty sheets. Empty workout logs retain 404 `NOT_FOUND` with “No workout logs found to export”.

### State transitions

| Start state → event | Expected result | Test |
|---|---|---|
| Empty or populated legacy database → initialize twice in either migration order | Metric default, no row created on read, unrelated fields and saved settings survive | Database and route pytest |
| Confirmed Metric → Imperial save pending | One request, disabled selector, confirmed labels and entry units retained | Delayed-response Chromium |
| Save or refresh fails → retry | Preserve data, restore selector, announce error and allow retry. Older responses cannot overwrite success | API and Chromium |
| Hidden editor, restored draft or stale tab → reopen and refresh | Original unit retained for partial text, valid edits converted once, legacy drafts read as metric | Two-tab Chromium and JS parity |
| Saved record → toggle repeatedly and save unrelated changes | Exact stored measurements survive, including split height, blank and zero | Database comparison and Chromium |
| Logged lift → promote or overwrite, then return to Metric | Original canonical load survives with the required per-hand conversion only | Calibration pytest and Chromium |
| Fresh estimate → progress an arbitrary load or edit a mixed goal | One rounding or one step, correct direction and zero behavior, raw trace and explicit targets preserved | Generator, estimator, server and browser fallback tests |
| Populated or empty data → download Excel in both systems | Headers, units, volume, cell types, row scope, safe text, streaming parity and empty outcomes match | Extend `tests/test_exports.py`, parse workbooks and verify browser downloads |
| Either system selected → transfer Plan to Log, restore metric records, erase and recreate | Canonical quantities survive transfer and restore. A newly empty profile defaults to Metric | Chromium, isolated erase and backup/restore smoke |

### Verification and sign-off

Run `/verify-and-polish` with full pytest and Chromium `/verify-suite`, scripted `/verify`, interactive smoke and isolated backup/restore smoke. Include accessibility, mobile, recovery and metric regressions. Run visuals separately with `PW_VISUAL_SEED=1`. Record any recurrence of `e2e/program-backup.spec.ts:79` and rerun in isolation. Run Vitest, TypeScript, pyright baseline diff and inventory regeneration/check. Manually review the contributor guide. Obtain independent code, architecture, product-risk and unslop reviews. Present the diff and evidence for Gate 2 before commit.

### Sign-off checklist — Gate 1

- [x] Gate 0 scope approved for #893.
- [x] Every finding has a disposition.
- [x] Agent provenance complete, including continuity and evidence gap.
- [x] Owner approved Plan v2 with the three revisions recorded in [#893](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/893) covering Excel-only scope, experience-based progression and equipment rounding.
- [x] Ready to implement after #892 merged.
- [x] Owner clarified positive minimums, equipment groups and acceptance examples on 2026-12-12. Include this Plan v2 in the #893 PR. Opus will review independently at Gate 2.

## Implementation and targeted verification

The startup migration adds `measurement_system` independently of `week_start`. Reads of an
empty singleton return Metric. Preference writes preserve demographics and the other setting.
Database measurements, numeric API fields, program snapshots and Plan → Log transfers remain
metric. Full database snapshots include both preferences. The browser keeps the original
quantity alongside its displayed value. An incomplete number stays in the original control
until complete. When the native number control conceals invalid text, the tab keeps the last
restorable value for reload.

Imperial equipment rounding applies to fresh estimates only. Progression uses the signed
5 or 10 lb step, with Profile's existing experience classifier and explicit request overrides.
Metric keeps its previous default. Summary views request full-precision volume before display
rounding. The ordinary summary API keeps metric precision. Excel uses numeric cells with
units in headers or by goal row, and treats user-supplied text as literal text.

### Local evidence

All paths below are relative to the ignored `artifacts/measurement-units/` directory. Runs
used disposable runtime directories. Playwright ran serially. No visual snapshots changed.

| Area | Evidence |
|---|---|
| Backend | `backend-final.log` records 785 passes and the POSIX-only time-zone skip on Windows. Earlier checks found obsolete workbook headers, a generator assertion leaving an open SQLite reader and an extra span splitting Profile's lean-mass text. The final run includes the corrected header checks, all generated rows and contiguous lean-mass text. |
| Chromium | `browser-regression.log` records 236 passes and 14 failures. `focus.log` passes all 35 functional cases including those 14. The same invocation mistakenly included the desktop visual contract without its seed, yielding 12 fixture failures. Its separate seeded run in `seeded-desktop.log` passes all 16 with snapshot updates disabled. The Backup Center setup at line 79 ran without its historical failure. |
| Label checks | Plan, Log and Backup now use **Weight (kg)** in place of **Weight**. Summaries use **Total Volume (kg·reps)** in place of **Total Volume**. Weight goals show the unit beside both numbers. Tests require these exact Metric labels and select only the visible example in the Profile explainer. Imperial uses the corresponding lb labels. |
| Frame checks | Weekly Summary, Session Summary and Backup pass in `frame.log`. `frame2.log` shows two remaining advisory findings, reproduced with original checks on a local archive of `fef9f790` in `frame-base.log`. The desktop Log sort icon has zero width. At 390 px, the first Plan card starts at 605 px against a below-600 px check in both themes. The additional Log label and Plan Details findings from the first run are resolved. No geometry assertions, tolerances or masks changed. |
| Full backup and restore | `backup.log` confirms erase and recreation returned Metric with no profile row. Initializing a separate copy of the full snapshot recovered Imperial, Saturday, 80.000001 kg and 182.87746 cm. |
| Scripted and interactive checks | Used the running Flask app on isolated port 5893 with debug and reloader off. Playwright for Node substituted for the unavailable MCP browser. At 390 px the keyboard selector, Profile autosave, reload, imperial explainer, tape fields and live body composition worked without horizontal page overflow or console errors. A second tab changed 32 in to 81.28 cm with the same 15.4% result. A partial height stayed in feet and inches through a switch. An incomplete `1e` entry retained lb, then committed as 45.359237 kg after typing `2` and survived reload. Verified the listener stopped. See `smoke1.log`, `smoke2.log` and `imperial-phone.png`. |
| Contributor guidance | Reviewed the shared measurement rule in `utils/CLAUDE.md` and updated the app flow, schema and generated test inventory. |
| Final targeted recheck | `units-final.log` passes all 16 measurement scenarios, including exact trace text, physical limits and assisted fallback. After adding legacy goal handling, `progression-final.log` recorded 286 passes, one POSIX skip and a stored-metric attribute failure. Preserving the original attribute and identifying load cells separately fixed it. All 36 route tests pass in `progression-legacy.log`, including new assertions on both legacy load values. |
| Static and unit checks | `vitest-clean.log` passes 341 cases. TypeScript and the pyright baseline diff pass with zero new diagnostics. Inventory regeneration and `--check` pass. See `tsc-clean.log`, `pyright-clean.log`, `inventory.log` and `inventory-clean.log`. |

### Review follow-up

The review exposed four browser regressions and three workbook failures. The failing checks
are in `review-red-pw.log` and `review-red.log`. The fixes preserve each partial field's own
unit until completion, guard estimates by request order, exercise and system, and refresh
collapsed trace content. Invalid tape drafts keep focus and block a snapshot. A truly blank
tape form still saves a BMI-only snapshot. Saved assisted goals retain their option identifier
and display the direction of the change in both the app and Excel. Both Excel writers use
`write_string` for nonempty strings, including literal `{=1+1}`.

- `review-backend.log` and `review-py.log` record 204 and 51 passes with one POSIX-only
  skip across the two runs. Parsed workbooks verify both assistance directions and both
  ordinary and array-formula text in Metric and Imperial.
- `review-units.log` passes all 20 measurement scenarios. `review-pw.log` passes 58
  Chromium cases including the stricter check on the original delayed response, and
  `review-recheck.log` passes the four new cases after the final range-message adjustment.
- All 341 Vitest cases, TypeScript, pyright baseline comparison and regenerated inventory
  check pass in `review-js.log`, `review-tsc.log`, `review-pyright.log` and
  `review-inventory-check.log`. Inventory now lists 1,237 Chromium cases including 100
  seeded visual and desktop contract cases.
- The partial-tape follow-up reproduced two unwanted HTTP 400 responses in `tape-red.log`.
  Save now focuses the first missing measurement and sends no request. A 15 in neck with
  no waist focuses Waist. A metric neck and waist with a required hip missing focuses
  Hip. Clearing all tape fields saves one BMI-only snapshot. All 22 focused Chromium
  cases pass in `tape-browser.log`.

### Full suite and second review

Before the two new workbook cases, pytest passed 7,874 tests with eight skips. Under
parallel load an extra slow-query warning affected a volume assertion. All 37 volume
tests passed serially in `volume-serial.log`, and the remaining 7,837 passed with
eight skips in `final-pytest-verified.log`.

Chromium passed 1,134 cases in `full-chromium.log`. Three Erase checks failed on
mixed slashes in the scratch path. All 32 Erase cases passed with a canonical Windows
path in `erase-native.log`. The full Chromium rerun below also passed. This review changed
no reference screenshots. The PR draft names **Linux measurement-unit visual references**
as a separate follow-up.

`load-blank-red.log` reproduces the Imperial conversion failure after a cleared log
score and the Metric comparison failure on an incomplete historical assisted goal.
Parsed all-data, streaming and log-only workbooks now distinguish empty weight cells from
numeric zero in both systems. The all-data check also covers both goal values. In
`spinner-red.log` a Log button still announced lb after the input changed to kg.
The two-tab regression now checks both buttons and the input during a partial lb draft,
after completion in Metric and across subsequent switches.

- `load-backend.log` records 350 passes and one POSIX-only skip. After making the
  numeric conversion explicit for Pyright, `load-exports-final.log` records 104
  passes and the same skip. `load-pyright-final.log` shows zero new diagnostics.
- `load-browser.log` passes all 61 Measurement and Workout Log Chromium cases.
  TypeScript and all 341 Vitest cases pass in `load-tsc.log` and `load-js.log`.
  Regeneration added two pytest cases, and `load-inventory-check.log` confirms
  the inventory is current.

### Final suite before polish

On tree `40dff185`, pytest passed 7,876 tests with eight skips. The 37 serial volume
tests passed in `release-volume.log`, and the parallel run passed 7,839 in
`final-release-verified.log`. All 1,137 functional Chromium cases passed without
retries in `full-chromium-final.log`. All 341 Vitest cases passed.

The seeded Windows run passed 73 cases and reported 27 screenshot differences.
`win-final.log` covers 24 of those differences, with three thumbnail comparisons
run separately. The 27 cases produced 29 sets of expected, actual and diff images.
All 87 SHA-256 hashes matched the owner gallery at `review/index.html`.
All 162 reference PNGs remained unchanged.

### Polish recheck

Both the estimate and trace callers already normalize equipment. The load grid now
uses that result directly. The Python inch constant had no callers. The two height
lookups now sit at their only use, and the test file opens with its imports.

All 165 focused pytest cases, 341 Vitest cases and 20 Chromium measurement cases
passed. TypeScript, Pyright with zero new diagnostics and inventory verification
passed. See `polish-backend.log`, `polish-js.log`, `polish-browser.log`,
`polish-tsc.log`, `polish-pyright.log` and `polish-inventory.log`.
