# Plan Review — First day of the week

Work item [#892](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/892) has its own linked branch `feat/892-profile-week-start` from `main` at `891fae97`, independent of #885.

## Section 0 — Requirements Brief

**Raw request** (verbatim)

> I found another issue, under analyzie - fatigue - it cunts the week by monday to sunday.
>
> under the profile settings  all other areas affected by week order should be questioned there.
> in case the user works by Monday as the 1st day of the week.
> or Sunday 1st day of the week or Satureday as the 1st day of the week.&#x20;
>
> so the user determine this setting once under the "profile" tab then all affected areas should be aligned according to the user choice there.

**Problem**

Analyze → Fatigue always groups logged workouts from Monday through Sunday. Users whose weeks begin on Sunday or Saturday can see workouts counted in the wrong week. Profile offers no shared choice for week boundaries or calendar order.

**Acceptance criteria**

1. Given a new or existing profile with no saved choice, when the user opens Profile, then “First day of the week” defaults to Monday. Monday, Sunday and Saturday are the only choices.
2. Given any of those choices, when the user saves it and reopens the app, then Profile retains the choice even with fatigue advice disabled. Saving other profile details preserves it.
3. Given a saved choice, when the user opens Analyze → Fatigue for “This week”, then the range starts on the chosen day on or before today and includes seven consecutive local dates. Logged totals include both boundary dates and exclude adjacent dates. The displayed range and period label agree with the totals.
4. Given the same choice, when Profile displays the fatigue period or Workout Controls and Progression return weekly fatigue advice, then their week labels match Fatigue and any logged advice uses the same workouts. This also applies to batch estimates and fallback labels.
5. Given a saved choice, when the user opens the Progression goal date calendar or Workout Log’s Last Progression calendar, then the chosen weekday appears first and dates align with their weekday headers. Changing the preference preserves selected and stored dates.
6. Given the same saved data, when the user changes the first day, then the most recent session, trailing 28 days, undated plan totals, routine counts and fatigue scoring rules stay unchanged.
7. Given a future calendar-week total, when the app groups records or labels that week, then it reads the same Profile preference through the shared calendar logic. Document this rule for contributors and test each new consumer with a non-Monday start.

**Calculation surface**

- `utils._fatigue.period.compute_period_window` determines the inclusive week. `utils.fatigue_data.build_fatigue_page_context` applies that window to logged workouts. `utils.fatigue_context.build_fatigue_context` and `build_fatigue_context_batch` consume the same weekly result.
- Worked example with the same local date, Sunday, December 13, 2026, and workouts on December 11, 12 and 13. Today’s fixed Monday rule includes all three in December 7–13. With the preference, Monday keeps all three, Sunday includes only December 13 in December 13–19, and Saturday includes December 12 and 13 in December 12–18.
- Include migration notes in the PR description and update coverage for existing profiles, persistence, local date boundaries, cross-screen consistency and unaffected periods.

**In scope**

One local Profile preference for calendar-week grouping, labels and weekday order across the app.

**Out of scope**

Changing stored timestamps, time zones, rolling windows, training plans, fatigue formulas or exercise suggestions.

**Assumptions made**

- ⚠️ Monday remains the default for new and existing users until they choose another day.
- ⚠️ The app continues to use the host’s local calendar for reporting. Changes apply when viewing existing workouts as well as future workouts.
- ⚠️ Week order includes both date pickers, including Workout Log’s current browser-native picker.

**Open questions for the user**

None for the approved requirements. Review the proposed calendar picker behavior with Plan v2.

### Section 0 sign-off — GATE 0

Owner approval and addition, verbatim

> I approve the Gate 0 requirements: one saved Profile setting for the first day of the week (Monday by default, which keeps today's behaviour; Sunday or Saturday as options), applied to every calendar-week total and label, including Fatigue's "This week" and the Workout Controls fatigue note, with dates, the rolling 28 days, the latest session and undated plan totals unchanged. Add one requirement: any future calendar-week total must read this setting. Track it as its own issue and branch, separate from #885.

- [x] Owner approved Gate 0 and added criterion 7.
- [x] Monday remains the default. Dates and existing reporting-day semantics stay unchanged.
- [x] The issue and branch are separate from #885.

### Section 0 clarification — System-wide week start

> &#x20;please note: regarding the 1st day of the week it should be system wide not just for fatigue.

The first day of the week is system-wide. Criteria 1–7 apply to every current and future calendar-week boundary, total, label and date picker throughout the app.

---

## Plan v1

**Goal** — Save one Profile choice that determines local calendar-week totals, labels and weekday order across the app.

**Scope** — Cover the seven criteria above. Keep the preference independent of demographics and the optional fatigue advice switch. Keep program backups scoped to plans and preserve full-database backup and restore behavior.

**Artifacts**

| Path | Change | Notes |
|---|---|---|
| `utils/database.py` | Extend `add_user_profile_tables` for fresh and existing databases | Add `user_profile.week_start TEXT NOT NULL DEFAULT 'monday'` constrained to `monday`, `sunday`, `saturday`. Check for the column before ALTER. Repeated initialization must preserve a saved choice. |
| `utils/week_start.py` | Centralize validation, a single-row read and upsert, weekday mapping, week bounds and display labels | Use DatabaseHandler. Missing profile reads as Monday without creating a row. Write only the preference on conflict. Derive Python weekday numbers, picker indices and labels from one mapping. Keep date arithmetic pure. |
| `routes/user_profile.py`, `templates/user_profile.html`, `static/js/modules/user-profile-settings.js`, `static/js/modules/user-profile.js` | Render an independent labeled selector and handle autosave | Add `POST /api/user_profile/week_start` with `{"week_start":"sunday"}` and the same field in success `data`. Reject missing, non-string or unsupported values with 400. Preserve existing response shapes by selecting the prior demographics fields explicitly. Return the saved weekly label separately in the new response for immediate Profile refresh. |
| `utils/_fatigue/period.py`, `utils/fatigue.py`, `utils/fatigue_data.py`, `utils/fatigue_context.py` | Delegate calendar-week bounds to the shared helper and build labels per request | Preserve positional calls and Monday defaults. Use one choice for dates and labels, including neutral advice. Preserve disabled short circuits and at most one page build per batch. Check `scripts/collect_k62.py` and its three-argument stand-in before changing calls. |
| `routes/progression.py`, `routes/workout_log.py`, `templates/progression_plan.html`, `templates/workout_log.html`, `static/js/modules/progression-plan.js`, `static/js/modules/ui-handlers.js`, `static/js/modules/workout-log.js` | Pass the saved picker index through page data to the existing bundled Flatpickr library | Use per-instance `locale.firstDayOfWeek` and `disableMobile`. Keep Progression’s minimum, date format and modal keyboard flow. The browser-native log picker cannot reliably set its first column. Reuse bundled Flatpickr on demand for Last Progression, preserving ISO saves, clear, cancel, focus, sorting and outside-click handling. Keep a usable date field if the library cannot load. |
| `utils/CLAUDE.md`, `docs/product/APP_FLOW.md`, `docs/product/BACKEND_SCHEMA.md` | Record the shared calendar rule, consumer examples, preference behavior and additive migration | Require all future calendar-week totals to read the saved setting via the shared helper and cover a non-Monday boundary. Distinguish calendar weeks from rolling windows and undated totals. |
| `tests/test_week_start.py`, existing profile and fatigue tests, `e2e/user-profile.spec.ts`, `e2e/fatigue.spec.ts`, `e2e/workout-log.spec.ts`, `e2e/progression.spec.ts`, `docs/test_inventory/` | Add regression tests and regenerate the inventory | Exercise actual saved settings across pages. Isolate test data and restore the default after each override. |

**Effort** — M. Implementation owner is senior-developer after independent review and Gate 1 approval. No dependency on #885.

**State transitions**

| Start state → event | Expected result | Test |
|---|---|---|
| Empty profile or legacy database → initialize twice and load Profile | Monday selected, no profile created by reads, existing demographics intact | Schema and profile pytest |
| Advice hidden or disabled → save Sunday, then enable advice | Preference remains available and the weekly label shows Sun–Sat with or without advice | Profile Chromium and advisory pytest |
| Monday saved → select Saturday while response is pending | Only one save in flight, control disabled, labels reflect the last confirmed choice | Delayed-response Chromium |
| Save fails → retry the selection | Restore confirmed value, announce the failure and re-enable the control. Retry persists the choice and updates the label | Failed-response and retry Chromium |
| Saturday saved → reopen app or save demographics | Saturday survives, first column is Saturday in both calendars, stored dates do not move | Profile and picker Chromium, initialization pytest |
| Empty log → add workouts on either side of local midnight | Empty state uses the selected range. Only in-range workouts count in page and advisory totals | Fixed-clock pytest and Fatigue Chromium |
| Picker hidden → open, cancel, reopen and select or clear | Correct weekday order, keyboard focus and one save per edit. Goal date remains required | Progression and Workout Log Chromium |
| Saved preference → erase and recreate schema | Empty profile defaults to Monday. A full database restore recovers the saved preference | Isolated erase pytest and backup/restore smoke |

**Sequence**

1. Pin the transitions, all three week starts, year rollover, UTC offsets, DST, invalid writes, unchanged windows and unaffected API contracts with tests.
2. Add migration, preference access and calendar helpers. Verify old, empty and populated profiles before integrating callers.
3. Wire Profile, Fatigue, single and batch advice, then both calendars. Verify labels and counts from the same saved choice.
4. Update contributor and product docs, migration notes and inventory. Run the gates below on isolated data and present evidence before commit.

**Expected gates** — Pending test-strategist review.

- Full pytest and Chromium E2E via `/verify-suite`, including app factory, schema, user profile, fatigue, advisory, progression, workout log, accessibility, error recovery and API coverage. Exercise mobile and keyboard paths.
- `npm run test:js`, TypeScript, pyright baseline diff, inventory regeneration and check. Run scripted UI `/verify` and an isolated backup/restore smoke.
- `/verify-and-polish` with independent code, architecture, product-risk and unslop review. Include migration notes and test evidence. Gate 1 precedes implementation and Gate 2 precedes commit.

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

Plan v1, Artifacts — `routes/progression.py` does not exist.
Risk: The goal calendar would miss the saved weekday.
Fix: Pass the picker index through the existing render path at `routes/progression_plan.py:143`.

Plan v1, Profile API — The new endpoint leaves the returned label’s field name and location unspecified.
Risk: Profile can show a stale week label after a successful save.
Fix: Define `success_response(data={"week_start": "sunday", "period_label": "This week (Sun–Sat)"})` and use the existing validation and error responses. Assert both fields in route and browser tests.

Plan v1, Fatigue — `scripts/collect_k62.py:234` and `tests/test_fatigue_reporting_day.py:295` replace `compute_period_window` with a three-argument function.
Risk: Unconditionally passing a new keyword breaks the fixed-date diagnostic.
Fix: Preserve the existing call for Monday and pass a keyword-only override for other starts. Keep the helper pure and derive both bounds and labels from one saved choice.

**Needs revision**

### test-strategist — `/root/test_strategist`

````markdown
## Required gates
- Run `/verify-and-polish` with `/verify-suite`, isolated backup/restore smoke, scripted `/verify`, interactive smoke, Vitest, TypeScript, pyright baseline diff and inventory regeneration/check. Retain code, architecture, product-risk and unslop reviewers. Review `utils/CLAUDE.md` manually.
- Run Chromium visual specs separately with `PW_VISUAL_SEED=1`. Inspect Profile and Fatigue changes before any intentional baseline update. If `e2e/program-backup.spec.ts:79` fails, rerun it in isolation and record both results.

## Existing coverage
- `tests/test_database_user_profile.py`, `test_schema_registry.py`, `test_user_profile_routes.py`, `test_app_factory.py` cover schema, profile saves and registration.
- `tests/test_fatigue_reporting_day.py`, `test_fatigue_routes.py`, `test_fatigue_context.py`, `test_fatigue_golden.py` cover local dates, rendering, advisory results and default behavior.
- `tests/test_progression_plan_routes.py`, `test_workout_log_routes.py` and Chromium `progression`, `workout-log`, `user-profile`, `fatigue` and `fatigue-context` cover existing flows.

## Coverage gaps
- `tests/test_week_start.py` should pin the worked example, all seven anchor weekdays, both boundaries and adjacent dates. Test migration from a populated legacy table, repeat initialization, independent saves, invalid writes and unchanged existing response keys.
- `e2e/scripts/set_fatigue_log_timestamps.py:37–43` only targets Monday’s boundary. Extend it and `tests/test_fatigue_log_timestamps.py` for Sunday and Saturday. Verify real logged counts and single, batch and neutral advice with the saved choice.
- `e2e/workout-log.spec.ts:934,1709` assumes native date input behavior. Adapt those interactions while retaining one POST, clearing, rejected-save recovery and sorting. Check actual date-to-column alignment in both calendars, keyboard/mobile selection and missing-library fallback.

## Conftest / fixture work
No new table or blueprint. Restore the prior choice in test teardown, including failure paths.

## Verdict
Full `/verify-suite` required.
````

### product-risk-reviewer — `/root/product_risk_reviewer`

Plan v1, advisory labels — The visible notes omit the selected week.
Invariant at risk: Gate 0 criterion 4 and the approved Workout Controls requirement.
Risk: `static/js/modules/workout-plan-estimates.js:336–356` and `static/js/modules/progression-plan.js:334–357` render the headline and advisory without `period_label`. Updating the response alone leaves users unable to verify which week the note covers.
Fix: Render the server-provided period label beside logged weekly advice in both views, including fallback cases. Keep planned-only totals undated and verify the visible label after saving a non-Monday start.

**Needs revision**

## Response matrix

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| Incorrect Progression route | Architecture | Accept | Use `routes/progression_plan.py` for the saved picker index. |
| Profile save response ambiguous | Architecture | Accept | Pin both success fields and the existing validation and error envelopes in API and browser tests. |
| Three-argument diagnostic | Architecture | Accept | Preserve Monday calls and forward optional non-default overrides in the diagnostic. |
| Full verification and independent reviews | Test strategy | Accept | Include all specified suites, smoke checks, manual guide review and independent reviewers. |
| Visual and backup verification | Test strategy | Accept | Run seeded visuals separately, inspect changes and isolate any backup flake. |
| Existing coverage and missing boundary tests | Test strategy | Accept | Extend the named suites with legacy, calendar, API and persistence cases. |
| Monday-only timestamp fixture | Test strategy | Accept | Extend helper and tests to all starts. Verify actual counts and all advisory paths. |
| Date picker regressions | Test strategy | Accept | Preserve log save, clear, failure and sort behavior. Test calendar alignment, keyboard, mobile and fallback. |
| Fixture isolation | Test strategy | Accept | Restore prior preference in teardown even after failure. Reuse existing schema registry and blueprint. |
| Weekly advice missing its visible period | Product risk | Accept | Show the server label for logged weekly advice in both views, including mixed and fallback cases. Verify actual rendered notes. |

## Plan v2

**Goal** — A single preference in Profile controls every calendar week, including future totals. All seven acceptance criteria apply. Preserve dates, rolling periods, latest session, undated projections and training calculations.

**Effort and ownership** — M. Work on `feat/892-profile-week-start` for [#892](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/892), separate from #885. After Gate 1, automation-qa writes acceptance tests before senior-developer implements the change.

### Sequence and artifacts

1. **Pin behavior first.** Extend the existing pytest and Chromium suites named in the test-strategist report and add `tests/test_week_start.py`. Pin the December example, all seven anchor weekdays for each start, both endpoints and adjacent days, year rollover, UTC offsets and DST. Extend `e2e/scripts/set_fatigue_log_timestamps.py` and `tests/test_fatigue_log_timestamps.py` for Saturday and Sunday as well as Monday. Isolate data and restore the previous choice in teardown, including failure paths.
2. **Persist one preference.** In `utils/database.py`, extend `add_user_profile_tables` for fresh and populated legacy databases. Add `user_profile.week_start TEXT NOT NULL DEFAULT 'monday'` with a check allowing only `monday`, `sunday` or `saturday`. Check for the column before ALTER. In `utils/week_start.py` use DatabaseHandler to read Monday without creating a missing row and upsert only the preference on conflict. Share one weekday mapping for bounds, labels and picker indices. Keep calendar arithmetic pure. Reuse the existing registry and Profile blueprint.
3. **Save from Profile.** In `routes/user_profile.py`, `templates/user_profile.html`, `static/js/modules/user-profile-settings.js` and `static/js/modules/user-profile.js`, render a labeled, independent autosaving selector. `POST /api/user_profile/week_start` accepts e.g. `{"week_start":"sunday"}` and returns `success_response(data={"week_start":"sunday","period_label":"This week (Sun–Sat)"})`. Use existing error helpers, with 400 for missing, non-string or unsupported values. Explicitly return prior demographics fields from the existing endpoint. Assert both new fields in API and browser tests and preserve all existing response keys.
4. **Calculate and display the same week.** Wire `utils/_fatigue/period.py`, `utils/fatigue.py`, `utils/fatigue_data.py`, `utils/fatigue_context.py` and `templates/fatigue.html` to the shared preference. Resolve it once per operation for both labels and inclusive local boundaries. Preserve existing Monday calls to `compute_period_window`. Pass a keyword-only override for other week starts and let the fixed-date stand-in in `scripts/collect_k62.py` forward it. Test the legacy three-argument call and non-default diagnostic paths. Always display the selected weekly span and dates on Fatigue, including the empty state. Preserve disabled short circuits, neutral fallback and at most one page build per batch.
5. **Show the selected week in advice.** In `static/js/modules/workout-plan-estimates.js` and `static/js/modules/progression-plan.js`, display the server’s `period_label` for logged weekly advice, including fallback notes. In mixed mode explicitly associate the label with the logged portion. Keep planned-only notes undated. Use actual estimate responses to verify rendered notes in both Workout Controls and Progression after saving a non-Monday start.
6. **Align both calendars.** Pass the saved weekday index through `routes/progression_plan.py`, `routes/workout_log.py`, `templates/progression_plan.html` and `templates/workout_log.html`. Configure bundled Flatpickr per instance with `locale.firstDayOfWeek` and `disableMobile` in `static/js/modules/progression-plan.js`, `static/js/modules/ui-handlers.js` and `static/js/modules/workout-log.js`. Keep Progression’s minimum, date format and modal focus behavior. Use Flatpickr on demand for Last Progression since the browser controls native grid order. Preserve manual entry, ISO saves, clearing, cancel, outside clicks and usable date entry if the library is missing.
7. **Record the rule.** In `utils/CLAUDE.md`, require every future calendar-week total to read this Profile setting through the shared helper and test a non-Monday boundary. Document behavior and migration in `docs/product/APP_FLOW.md`, `docs/product/BACKEND_SCHEMA.md` and the PR description. Program backups remain plan-only. Check full database backup and restore separately.

### State transitions

| Start state → event | Expected result | Test |
|---|---|---|
| Empty or populated legacy database → initialize twice | Monday default, no row created by reads, prior data and any saved override survive | Week start and schema pytest |
| Hidden advice → save Sunday and enable advice | Selector works independently. Profile and logged notes show Sun–Sat | Profile and fatigue-context Chromium |
| Confirmed Monday → Saturday save pending | Single request, disabled selector and last confirmed label until success | Delayed-response Chromium |
| Invalid or failed save → retry | No persisted change on rejection, prior choice restored, error announced, control enabled. Successful retry updates the label and persists | Route pytest and browser retry |
| Saved Saturday → edit demographics and reopen app | Saturday retained and existing demographics response unchanged | Profile pytest and Chromium |
| Empty week → add workouts across local boundaries | Span stays visible. Fatigue counts only in-range rows. Single, batch and neutral advice agree on the period | Fixed-clock pytest, real timestamp Chromium |
| Logged, mixed or fallback note → change week and reopen | Both views display the chosen label for logged weekly context. Planned-only notes remain undated | Real Workout Controls and Progression Chromium |
| Closed picker → open, cancel, reopen, edit or clear | Dates align with headers. Keyboard and mobile selection work. One POST per log edit, rejected edits recover, sorting survives and goal date remains required | Progression and Workout Log Chromium, including missing-library fallback |
| Saved choice → erase and recreate, then restore full database | Monday after recreation, saved choice after full restore | Isolated erase pytest and backup/restore smoke |

### Verification and review

- Run `/verify-and-polish` with `/verify-suite` covering full pytest and Chromium E2E. Run seeded Chromium visuals separately with `PW_VISUAL_SEED=1`. Inspect Profile and Fatigue before any intentional baseline change. If `e2e/program-backup.spec.ts:79` fails, rerun in isolation and record both results.
- Run isolated backup/restore smoke, scripted `/verify`, interactive smoke, `npm run test:js`, TypeScript, pyright baseline diff and test inventory regeneration and check. Inspect `utils/CLAUDE.md` manually.
- Obtain independent code, architecture, product-risk and unslop reviews. Present the diff, migration notes and evidence for Gate 2 before commit.

### Sign-off checklist — Gate 1

- [x] Gate 0 requirements approved, including future calendar-week totals.
- [x] Every finding has a disposition.
- [x] Agent provenance complete, including continuity and evidence gap.
- [x] Owner approved Plan v2 and the proposed dispositions as written.
- [x] Ready to implement.

> I approve Gate 1 for #892 (week-start Plan v2) as written.

## Evidence — 2026-12-12

The implementation and approved Windows baseline changes are in the working tree on `feat/892-profile-week-start` at `891fae97`. Owner visual sign-off and Gate 2 are required before commit.

### Changed paths and migration notes for the PR

- `utils/database.py` adds the checked `user_profile.week_start` column only when missing. `utils/week_start.py` owns the Profile choice, inclusive local week, label and picker order. Existing and new profiles default to Monday. Reads leave empty profiles empty. Preference writes preserve demographics and their timestamp. The existing demographics API keeps its prior keys.
- The Profile, Progression and Workout Log routes and templates, `templates/fatigue.html` and the Plan v2 JavaScript modules implement the independent Profile selector, logged advice labels and both calendars. Calendar changes leave saved dates and log timestamps intact.
- `utils/_fatigue/period.py`, `utils/fatigue*.py` (facade, data and context) and `scripts/{collect_k62,fatigue_stage4_observer}.py` use the same week in the page, advice and diagnostics. The Section 0 example counted three workouts from December 11–13 under Monday, one under Sunday and two under Saturday. Latest session, trailing 28 dates, planned routines and scoring stayed unchanged.
- `docs/product/{APP_FLOW,BACKEND_SCHEMA}.md` document behavior and migration. Manual review of `utils/CLAUDE.md` confirmed the rule for future totals and a non-Monday boundary test. The tests in Plan v2 also cover the observer, the log frame selector and invalid manual dates. The [test inventory](../test_inventory/TEST_INVENTORY.md) was regenerated.

### Verification

Commands used the checkout virtual environment and disposable data. Local logs are under `artifacts/week-start/`.

| Check | Result |
|---|---|
| Focused profile, schema, fatigue and app factory pytest | 285 passed, 4 skipped in `focuspy.log` |
| `python -m pytest tests/ -q -n 8 --dist loadfile -rs` | 7,783 passed, 8 skipped, 17 failed in `pytest.log`. Windows resolved Bash to WSL without a distribution and PowerShell to the WindowsApps alias. A serial rerun of those 17 with `$PSHOME` and Git for Windows’ `bin` first on the process Path passed all 17 in `pytest-environment.log`. No persistent environment changes. |
| `npx playwright test --project=chromium --reporter=line --workers=1` with the functional spec set from `deep-gate.yml` | 1,116 passed in `chromium.log`, including the backup spec. The initial focused run passed 17 and the log editor rerun passed 6. |
| `npm run test:js`, `npx tsc --noEmit`, `npx pyright@1.1.410 --outputjson` with `scripts/pyright_baseline_diff.py` | 323 JS tests passed, TypeScript clean, zero baseline and current Python diagnostics. See `vitest.log` and `types.log`. |
| `python scripts/generate_test_inventory.py` followed by `--check`, `git diff --check` | Passed. See `inventory-final.log`. |
| Isolated full database backup, erase, restore and reinitialize | Erase restored Monday. A copy of the full snapshot recovered age 32, Saturday and December 12–18. Program backups remain plan-only. See `backup.log`. |
| Scripted browser and interactive checks | Port 5000 was occupied. Used isolated Flask on 5893 with debug and reloader off and Playwright for Node because the MCP browser was unavailable. Checked Profile save/reload, Fatigue, the adjacent rolling period, both native fallbacks and log saves west of UTC. Initial testing caught Flatpickr normalizing invalid text on blur. After the fix, Escape and invalid edits sent no POSTs. A rejected edit restored the previous date and one retry saved it. Verified the listener stopped. See `ui-before.log`, `ui-final.log` and `ui-fallback-wide.log`. |

### Initial visual review

`PW_VISUAL_SEED=1` with the three visual-seed specs on Windows passed 88 and failed 12 comparisons in `visual.log`. Profile and Fatigue differed at all three widths in both themes. The Profile selector fits on a separate row on mobile and beside the title at larger widths. The initial Fatigue caption repeated the selected period and wrapped an ISO date on mobile. The follow-up caption keeps the dates together and leaves the weekday label in the selector. At 375 px the entire revised line fits without breaking dates. The tablet and desktop views also fit.

After that caption change, focused pytest passed 132 with 4 POSIX-only skips, and all 26 Fatigue Chromium tests passed. The six seeded Fatigue comparisons still differed from the previous images (`fatigue-final-*.log`, `fatigue-visual/playwright/test-results/`). The header week changes with the server calendar. That required a repeatable date fixture for screenshots.

### Review follow-up

Focused tests reproduced four issues before the fixes (`review-red-py.log`, `review-red-pw.log`).

- The standalone observer now uses Monday when a legacy profile lacks the preference column. It leaves the schema untouched.
- When only a planned band exists in mixed weekly advice, Workout Controls and Progression identify the band as planned and say there is no logged reading for the selected week.
- Removing a workout row destroys its calendar. Clearing the full log already reloads the document.
- ArrowDown now restores the saved value before focus enters the calendar. Typing another valid date, moving into the calendar and pressing Escape sends no write.

After the fixes, 173 pytest cases passed with 4 POSIX-only skips, 20 Chromium cases passed on the first attempt, and TypeScript and inventory checks passed (`review-*.log`). The fallback test now explicitly requires a native date input when Flatpickr is absent. The code, architecture, product risk and polish reviews passed after follow-up.

### Full verification after review

- **Final pytest passed 7,800 with 8 skips in 470.93 seconds**, including the updated snapshot manifest (`final-pytest-ready.log`). The full `tests/ --dist load -q -rs` run used 12 xdist popen workers with the corrected process Path and separate `HT_RUNTIME_DIR` roots, each initialized with empty `data` and `logs` directories.
- Earlier runs exposed two environment issues. Windows log rotation wrote to stderr in three volume fixture tests (7,797 passed, 8 skipped in `final-pytest.log`, then 31 of 31 passed serially in `final-pytest-volume.log`). A fresh run passed 7,799 with 8 skips and one config failure because the runtime data directory did not yet exist (`final-pytest-fresh.log`). Neither issue required changes to tests or app code.
- All 1,117 functional Chromium cases passed with one worker and retries disabled in 21.1 minutes (`final-chromium.log`).
- The owner approved aligning only the two Fatigue header dates in `e2e/visual.spec.ts` to April 13–19, 2026, the week of the existing visual clock. This runs only with `PW_VISUAL_SEED=1` and first checks both visible ISO dates against their datetime attributes, calendar validity, Monday and Sunday endpoints and a seven-day inclusive span. Functional dates and clocks are unchanged.
- All 76 visual selector, baseline, console and runner contract tests passed. Vitest passed 323 cases. TypeScript, Pyright (zero diagnostics), inventory and whitespace checks passed. See `final-contracts.log`, `final-vitest.log`, `final-tsc.log`, `final-pyright.log` and `final-inventory.log`.

### Windows visual baselines

The final comparison against the old images reproduced the 12 expected Profile and Fatigue differences (`win-before.log`). The owner authorized those 12 cases only. Each mobile Profile theme uses two segments, bringing the total to 14 PNGs.

```powershell
$env:PW_VISUAL_SEED = '1'
npx playwright test e2e/visual.spec.ts --project=chromium --workers=1 --retries=0 --reporter=line -g 'visual baseline: (user-profile|fatigue) ' --update-snapshots=changed
```

The targeted run passed 12 cases (`win-approved.log`). The only manifest edit was the independently verified `win32/visual.spec.ts-snapshots` digest in `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`. Git and hash comparisons confirmed that all other 148 PNGs stayed unchanged, including every Linux image. [#895](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/895) tracks Linux. No masks or tolerances changed.

The full seeded comparison with `--update-snapshots=none` passed 100 of 100 (`win-compare.log`), including all 66 cases in `visual.spec.ts` and therefore the other 54 cases outside the update.

The local gallery at `artifacts/week-start/review/index.html` groups all 14 expected, actual and Playwright diff sets by test. All 42 image hashes were verified. In the first mobile Profile segment, the new label and Monday selector move content down 52 px. The segment boundary moves 26 px. Slight variations remain along thumbnail and graphic edges after alignment. Owner review of the images and Gate 2 remain pending.
