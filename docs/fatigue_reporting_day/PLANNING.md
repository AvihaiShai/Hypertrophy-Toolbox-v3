# Plan Review — #765 Fatigue: a logged workout's reporting day follows the host's local calendar

Issue [#765](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/765) · branch `fix/765-fatigue-local-reporting-day` · baseline `origin/main` `b9780747` · planning size **Large** under [QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md#plan-stage-routing) (it changes which logged rows a Fatigue calculation counts) → Gate 0 + council-reviewed Gate 1.

## Section 0 — Requirements Brief

**Raw request** (verbatim)
> Fable, take #765 next. Check the post-merge CI runs for b9780747 and report their status. Use current origin/main as the baseline for #765 and preserve the merged #761 branch.
>
> Reproduce the issue in a scratch database by exporting and scoring a workout just after local midnight on Monday while its stored UTC timestamp is still Sunday. Confirm that /fatigue defaults to “This week” and omits the logged workout.
>
> My proposed rule is that Fatigue uses the app host’s local calendar for reporting days, and existing SQLite CURRENT_TIMESTAMP values are interpreted as UTC. Check how workout timestamps are written and restored before recommending that rule. Trace it through the period bounds, SQL query, Python filtering, and “This session” selection so they agree on each workout’s reporting day. Keep the scope to Fatigue.
>
> Bring me the reproduction and a Gate 1 plan before editing. Include explicit offset-aware tests for a Sunday workout that stays outside the new week and a Monday workout that appears in the logged heatmap with the Planned/Logged switch available. Explain how the plan handles existing saved timestamps and daylight-saving boundaries.
>
> After I approve the plan, implement it, run the repository’s applicable tests and reviewer gates, and bring me the results for Gate 2. Ask for separate approval to merge the PR.

**Problem**
Fatigue builds its period from the host's local date but assigns each logged row to the UTC date of its stored `created_at`. East of UTC, a workout exported to the log in the first hours of a local Monday carries Sunday's UTC date, so the default "This week" view leaves it out: the Logged side shows no data and the Planned/Logged switch stays hidden. West of UTC the mirror error counts a late-Sunday workout in the following week. "Most recent session" (corrected after council: UI label) and "Last 4 weeks" have the same mismatch.

**Reproduction** (2026-11-30, host zone Asia/Jerusalem, UTC+02:00 that day). The evidence is local and gitignored, not committed: `artifacts/issue-765/repro.py`, `repro-output.txt`, `repro-fatigue-this-week-boundary.png`.
- Setup: the real app from `b9780747` on port 5765, with `DB_FILE` set to a scratch database built by `e2e/scripts/prepare_e2e_db.py`. Two plan rows (Bench Press, Dumbbell Lateral Raise) were added through `POST /add_exercise`, exported through `POST /export_to_workout_log` and scored through `POST /update_workout_log`.
- Control: with the timestamp the export wrote (`2026-11-30 16:01:34` UTC), `/fatigue` selects "This week (Mon–Sun)". Both channels have data and the switch is available.
- Boundary: the same two scored rows were given `created_at = '2026-11-29 22:42:23'`. That is exactly what SQLite `CURRENT_TIMESTAMP` stores at local Monday 2026-11-30 00:42:23: `SELECT datetime('2026-11-30 00:42:23','utc')` returns it on this host. The server's local date was Monday 2026-11-30, so the week was 2026-11-30..2026-12-06. Result:
  - `/fatigue` still defaults to "This week (Mon–Sun)".
  - The Logged SFR card reads "No logged sessions in this period." and the `fatigue-no-logged` note renders.
  - The embedded `fatigue-heatmap-data` JSON has only the planned channel.
  - In a real browser `[data-heatmap-control]` is `hidden` (computed `display: none`) and the caption reads "Showing: Planned".
- Simulated: only the stored timestamp value. Moving the export instant itself would have needed a system-clock change, and none was made. The server, the routes and the scoring path were all real.

**Verified facts** (code at `b9780747`)
- **Write.** The only `INSERT INTO workout_log` in `utils/`, `routes/` and `app.py` is `utils/export_service.py::export_plan_to_workout_log` (insert at line 489). It writes `created_at` as SQLite `CURRENT_TIMESTAMP`: UTC, as text `YYYY-MM-DD HH:MM:SS`. The schema default (`utils/db_initializer.py:272`, `created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`) uses the same clock. Scoring (`utils/workout_log_service.py`, `VALID_UPDATE_FIELDS` at line 31) cannot change `created_at`. The only other `UPDATE workout_log` statements (`utils/db_initializer.py:301` and `:508`, and `utils/workout_log_service.py:156`) set `workout_plan_id`, `exercise` and `last_progression_date` (corrected after council: the `:156` statement was missing; the conclusion is unchanged).
- **Restore.** `utils/program_backup.py::restore_backup_with_counts` (line 506) deletes every `workout_log` row (line 640) and restores plan rows only; backup items hold no log rows. Startup and pre-erase snapshots (`utils/auto_backup.py`, SQLite online backup at line 75) are whole-database copies, so putting one back keeps the stored text unchanged. No path rewrites `workout_log.created_at` or writes local time into it. **Every `workout_log.created_at` the app has written is UTC** (corrected after council: the claim is limited to this column; `program_backups.created_at` stores the host-local naive `datetime.now()`, `utils/program_backup.py:273`). A byte copy of the owner's `data/database.db` holds 0 `workout_log` rows today.
- **Read.** `utils/database.py` registers `_parse_timestamp` (line 42) for `TIMESTAMP`/`DATETIME` columns (lines 69–70, `PARSE_DECLTYPES` at 268). Python receives a **naive `datetime`** for the four standard formats and the raw `str` for anything else, such as a bare date or text with an offset. The same "naive stored value = UTC" reading is already used in `utils/strength_calibration.py::_utcnow` (line 392).
- **The four places that must agree:**

  | # | Place | Calendar today |
  |---|---|---|
  | 1 | Period bounds: `utils/_fatigue/period.py::compute_period_window`, `anchor = today or date.today()` (line 103) | host-local date |
  | 2 | SQL: `utils/fatigue_data.py::load_logged_exercises_with_muscles`, `DATE(wl.created_at) >= / <= DATE(?)` (lines 197, 200) | UTC date compared with local bounds |
  | 3 | Python filter: `period.py::filter_rows_by_date_window` via `_coerce_date` (`datetime.date()` / `text[:10]`) | UTC date |
  | 4 | "Most recent session": `compute_period_window('this_session', logged_dates=…)` takes `max()` of the `_coerce_date` values | UTC date |

  `build_fatigue_page_context` (`fatigue_data.py:317`; the wiring is at lines 344–368) connects all four.
- **Callers of the builder.**
  - `routes/fatigue.py:23` (the page).
  - `utils/fatigue_context.py:293` and `:361`: the default-off Fatigue Context advisory block attached to estimates by `routes/user_profile.py` and `routes/progression_plan.py`.
  - Scripts: `scripts/fatigue_stage4_observer.py:129` (parked Stage-4 observer) and `e2e/scripts/run_frame_check.py:276`, both passing `today=`.
  - `scripts/collect_k62.py:231–237` replaces `fatigue_data.compute_period_window` with a three-parameter shim.

  Nothing else calls the loader or the window helpers.
- **Presentation.** `templates/fatigue.html:52` embeds `muscle_rows` as `fatigue-heatmap-data`. `[data-heatmap-control]` (`templates/_fatigue_heatmap.html:38–41`) is always rendered `hidden`. `static/js/modules/fatigue-heatmap.js:251` un-hides it only when both channels have data (`control.hidden = available.length < 2`). No template, JS or CSS change is needed.
- **Host zone (measured on this Windows host).** Python `aware_utc.astimezone()` and SQLite `datetime(x,'localtime')` agree across both 2026 Jerusalem transitions (27 Mar and 25 Oct). Both follow the OS rules, and the OS applies current rules to old years: for 2012-10-01 both returned +03:00 where the historical offset was +02:00. `tzdata` is not installed in `.venv`.
- **Existing tests.**
  - The test `e2e/fatigue.spec.ts:172` ("both channels populated…") already uses `this_session`, with the comment "A fresh export can still fall in the previous week by its stored date" (line 174). The symptom was seen and worked around. Because `this_session` is consistent with itself, that test passes on any host before and after the fix.
  - `tests/test_fatigue.py:703` and `tests/test_fatigue_golden.py:381–389, 407` pass naive time strings without a zone. Under a host-local default they would become host-dependent: for example, `2026-05-22 18:30:00` becomes 23 May on hosts at UTC+05:30 or further east.

**Acceptance criteria**
1. Given a host at UTC+02:00 on Monday 2026-11-30, a plan row, and a scored log row stored `2026-11-29 22:42:23` (local Mon 00:42:23), when `/fatigue` opens with the default period, then:
   - "This week (Mon–Sun)" is selected.
   - The Logged SFR card has data and `fatigue-no-logged` is absent.
   - The embedded JSON carries both `planned` and `logged` for the muscle.
   - In a browser the Planned/Logged switch is visible, and choosing Logged repaints the figures.
2. Given the same host and a scored row stored `2026-11-29 21:30:00` (local Sun 23:30), when `/fatigue` opens with the default period, then:
   - The Logged card reads "No logged sessions in this period." and `fatigue-no-logged` renders.
   - The embedded JSON has no logged channel.
   - In a browser the switch is hidden and the caption reads "Showing: Planned".
3. Given a host at UTC−05:00 on Monday 2026-11-30, a row stored `2026-11-30 04:59:59` (local Sun 23:59:59) is outside This week and `2026-11-30 05:00:00` is inside.
4. "Most recent session" selects the latest host-local reporting day and counts exactly the rows on that day. "Last 4 weeks" includes or excludes rows at both edges by their host-local day.
5. Across a daylight-saving change, each row's day uses the offset in force at that row's instant.
6. The Fatigue Context advisory block, when enabled, counts the same rows as `/fatigue` for the same period.
7. No stored timestamp is rewritten. Schema, API, template, JS and fatigue math are unchanged. On a UTC host every result equals today's: the fatigue golden JSON is not regenerated.

**Calculation surface**
- Functions changed:
  - `utils._fatigue.period.reporting_day` (new).
  - `utils._fatigue.period._coerce_date` (now delegates to `reporting_day`).
  - `utils._fatigue.period.compute_period_window`.
  - `utils._fatigue.period.filter_rows_by_date_window`.
  - `utils.fatigue_data.load_logged_exercises_with_muscles`.
  - `utils.fatigue_data.build_fatigue_page_context`.

  The fatigue formulas, bands and thresholds are unchanged; only row membership changes.
- Worked example:

  | Host | Today | Stored `created_at` | Before: day → This week | After: day → This week |
  |---|---|---|---|---|
  | UTC+02:00 | Mon 2026-11-30 | `2026-11-29 22:42:23` | Sun 29 Nov → excluded, logged fatigue 0 | Mon 30 Nov → included |
  | UTC−05:00 | Mon 2026-11-30 | `2026-11-30 03:30:00` (local Sun 22:30) | Mon 30 Nov → counted in the week of 30 Nov | Sun 29 Nov → stays in the previous week |
- Migration notes: the PR description states the rule. It also states that stored data is not rewritten, that only rows within the host's UTC offset of local midnight change day, that rollback is a code revert with no data step, and that Session Summary and exports still use the UTC date. Test coverage is listed under Plan v1.

**In scope**
- One reporting-day definition used by the period bounds, the SQL fetch, the Python filter and the "Most recent session" selection.
- Offset-aware and DST tests at unit, route and browser level, including the two cases the owner requires.
- Callers that share the builder inherit the rule: the Fatigue Context block and the Stage-4 observer script.

**Out of scope / non-goals**
- Other surfaces keep the UTC date: `utils/session_summary.py` (date filter at lines 64 and 67, `session_date` at line 170) and `utils/export_service.py` (`date(wl.created_at) as session_date` at lines 339 and 430). They are listed as a follow-up for the owner to decide (Q3), not as work here. The Workout Log page does not render `created_at`; it only orders by it.
- Schema, migration, stored data, the write path, API or response shape, template, JS, CSS.
- Fatigue thresholds, bands and calibration, which stay parked.
- Outside this document: the orchestrating session reports the post-merge CI status for `b9780747` and preserves the merged #761 branch.

**Assumptions made**
- ⚠️ **Recommended rule (confirms the owner's proposal):** a row's reporting day is the host-local calendar date of the instant in `workout_log.created_at`, and a stored value without an offset is UTC. This is supported by the write and restore facts above.
- ⚠️ (a) The day is computed at read time from the host's *current* zone rules. Changing the PC's time zone re-buckets past late-night workouts, and the OS applies today's DST rules to old years. Storing a local date at write time would avoid both, but that is a schema change and out of scope.
- ⚠️ (b) The reporting instant is when the plan was exported to the log, not when it was scored. This is unchanged. Concrete case (corrected after council): a plan exported Sunday 23:50 local and scored Monday 00:30 local stays on Sunday and is not in Monday's "This week (Mon–Sun)", before and after this change, because the schema has no scoring timestamp (Q4).
- ⚠️ (c) A bare `YYYY-MM-DD` value names a day and is kept as that day. Text with an explicit offset (`Z` or `±HH:MM`) is honoured. The app writes neither form.
- ⚠️ "Most recent session" remains "all rows on the latest reporting day", now measured by the local day.

**Open questions for the user** (recommended answer first)
1. Accept limit (a): read-time conversion with the host's current zone rules and no stored local date? **Recommended: yes.** **Answered: yes (owner, 2026-11-30).**
2. Add this text to the Fatigue section of `docs/product/APP_FLOW.md` in this PR (corrected after council: exact copy for approval): "Logged rows count on the calendar day, in this computer's time zone, on which they were added to the Workout Log (Export to Workout Log or Import from Plan), not the day their results were scored. Most recent session, This week (Mon–Sun) and Last 4 weeks all use that day. Session Summary and the Excel export still date rows by UTC, so a row added within a few hours of midnight can show a different date there." **Recommended: yes.** **Answered: yes (owner, 2026-11-30).**
3. Session Summary and exports keep the UTC date. Record that as a follow-up issue instead of widening this PR? **Recommended: a follow-up issue, opened only on the owner's word.** **Answered: yes (owner, 2026-11-30).** A search of open and closed issues found none that covered it, so the follow-up was opened as [#772](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/772) ("Dates: decide whether Session Summary and Excel export follow Fatigue's local reporting day"), which references #765.
4. (corrected after council: new question) Accept that a workout's day is the day it was added to the Workout Log (Export to Workout Log / Import from Plan), not the day it was scored? **Recommended: yes — changing it needs a new stored timestamp, which is a schema change and out of scope.** **Answered: yes (owner, 2026-11-30).**

### Section 0 sign-off — GATE 0
The initial council ran before Gate 0 was signed off. The owner recorded that as a **one-time sequencing exception** and kept its findings. Gate 0 was then approved separately on 2026-11-30, and Gate 1 is requested separately.

Owner approval, given directly on 2026-11-30 (verbatim):
> I approve Gate 0 for #765. The acceptance criteria and Fatigue scope match what I want.
> 1. Q1 yes. Use the host’s local calendar at read time and interpret existing timezone-less workout_log.created_at timestamps as UTC. I accept that changing the computer’s time zone can move past workouts to a different reporting day.
> 2. Q2 yes. Add the proposed wording to docs/product/APP_FLOW.md.
> 3. Q3 yes. Open a separate, linked issue to evaluate date consistency across Fatigue, Session Summary, and Excel export. If an issue already covers it, link that one. Keep #765 scoped to Fatigue.
> 4. Q4 yes. Use the day the workout was added to the Workout Log. Scoring it later leaves that day unchanged.
> Record that the initial council ran before Gate 0 as a one-time sequencing exception and retain its findings. Ask the architecture reviewer and test strategist to confirm the revised K62 approach and associated coverage in Plan v2. Keep the existing product-risk review. Keep the non-UTC route regression on Ubuntu CI and the local browser red-before and green-after evidence.
>
> Bring me Plan v2 and those two confirmations for Gate 1 before editing application or test code. Gate 2 and merge approval remain separate.

- [x] User confirms the acceptance criteria match intent.
- [x] User reviewed the assumptions and corrected or accepted each one.
- [x] Blocking questions are answered.

---

## Plan v1

**Goal**: `/fatigue`, and the Fatigue Context block that shares its builder, count each logged workout on the host-local day it was logged. A workout just after local midnight on Monday then appears in "This week", and a late-Sunday workout stays out, on any host offset.

**Rule.** Reporting day = the host-local calendar date of the instant stored in `workout_log.created_at`. A stored value without an offset is UTC.

**Design — one definition, used at all four places**
1. `utils/_fatigue/period.py` gets a new `reporting_day(value, tz=None) -> Optional[date]` as the single definition:
   - Input handling:
     - A naive `datetime` is a UTC instant.
     - An aware `datetime` is used as given.
     - A `str` with a time goes through `datetime.fromisoformat` (space or `T`, fractional seconds, `Z`/`±HH:MM` honoured) and then the same rule.
     - A bare `YYYY-MM-DD` string or a `date` is returned unchanged.
     - `None`, an empty value or an unparseable value gives `None`; the row is dropped, as today.
   - Conversion is `instant.astimezone(tz)`, with `tz=None` meaning the host's local zone. A conversion error (Windows `localtime` rejects pre-1970 instants) counts as unparseable.
   - `_coerce_date` stays, still exported from the `utils.fatigue` facade, as a thin alias to `reporting_day(value)`. `utils/fatigue.py` also re-exports `reporting_day`.
2. `compute_period_window(period, today=None, logged_dates=None, tz=None)`:
   - The default anchor is `_utc_now().astimezone(tz).date()`. The module-level `_utc_now()` is the clock seam for tests.
   - `this_session` = `max(reporting_day(v, tz))`.
3. `filter_rows_by_date_window(rows, start, end, date_field="created_at", tz=None)` decides membership by `reporting_day`.
4. `utils/fatigue_data.py::load_logged_exercises_with_muscles(start=None, end=None, tz=None)`:
   - With no bounds, unchanged: it returns every row, which "Most recent session" uses to find the latest day.
   - With bounds, the SQL fetches the UTC-date superset `[start − 1 day, end + 1 day]` (bounds computed in Python). Host-local and UTC dates never differ by more than one day, because offsets run from −12:00 to +14:00.
   - `filter_rows_by_date_window(..., tz=tz)` then decides membership, so the loader still returns exactly the rows in `[start, end]`. There is no timezone logic in SQL.
5. `build_fatigue_page_context(period, today=None, tz=None)`:
   - Passes `tz` to steps 2 and 4.
   - Drops its duplicate "defensive belt" filter (lines 362–368), because the loader now owns the one filter.
   - `routes/fatigue.py` and `utils/fatigue_context.py` keep calling it with neither argument. `today` and `tz` are test injection points, used the same way as `today` in `tests/test_fatigue_routes.py:70–71`.
6. `scripts/collect_k62.py:234` (the #736 K62 diagnostic):
   - Its shim takes `(period, today=None, logged_dates=None)`.
   - Delivered-mode runs archive the current `origin/main` (line 84). After the merge, the builder's `tz=` keyword would raise `TypeError` inside the shim.
   - Fix: add `tz=None` to the shim and forward it. The `AS_OF` injection is unchanged.
   - Alternative, rejected: keep `compute_period_window` keyword-free and convert in the builder. A test that injected `tz` without `today` would then anchor on the host date.

**Existing saved timestamps.** Stored values are reinterpreted when read and never rewritten. Each row keeps its bytes; only the day it is assigned to can change, and only when its UTC date and host-local date differ:
- East of UTC, rows exported between local midnight and the offset hour move one day later. At Jerusalem that is 00:00–02:00 in winter and 00:00–03:00 in summer.
- West of UTC, rows exported in the last |offset| hours of the local day move one day earlier.

Rollback is a code revert with no data step. The owner's database has no log rows today, so nothing on this machine moves now.

**Daylight saving.**
- Conversion runs per row, from instant to local date, using the offset the host OS applies at that instant.
- Local time is never converted back to UTC, so a skipped or repeated local hour cannot produce an ambiguous or missing bound.
- Window bounds are calendar dates, so a week is seven dates whether its days have 23, 24 or 25 hours.
- The OS-rules limit in assumption (a) applies only to rows older than a rule change that also fall within the offset of local midnight.

**Scope**
- **In**: items 1–6 above, the tests below and, if Q2 is answered yes, one sentence in `docs/product/APP_FLOW.md`.
- **Out**: everything under Section 0 "Out of scope". `tests/conftest.py` is unchanged: tests set `created_at` with an `UPDATE` after `workout_log_factory`, as `tests/test_fatigue_routes.py:85–86` already does.

**Artifacts**
| Path | Change | Notes |
|---|---|---|
| `utils/_fatigue/period.py` | modify | `reporting_day`, `_utc_now` seam, `tz` on the window and the filter; `_coerce_date` delegates; docstrings state the rule |
| `utils/fatigue.py` | modify | Re-export `reporting_day` |
| `utils/fatigue_data.py` | modify | Loader superset plus filter; builder passes `tz` and drops the duplicate filter; the module docstring's `DATE(wl.created_at)` claim is corrected |
| `scripts/collect_k62.py` | modify | Shim accepts and forwards `tz` (item 6) |
| `tests/test_fatigue_reporting_day.py` | new | Unit, loader and builder cases below. It is a new file because the rule is one contract with its own test-local `tzinfo` helpers and DB-backed loader cases; `tests/test_fatigue.py` stays pure math |
| `tests/test_fatigue_routes.py` | modify | The owner's Sunday/Monday pair through `GET /fatigue` |
| `tests/test_fatigue_context.py` | modify | The same pair through `build_fatigue_context` using the **real** builder (this file stubs it elsewhere) |
| `tests/test_fatigue.py`, `tests/test_fatigue_golden.py` | modify | Pin `tz=timezone.utc` on inputs that carry a time; `tests/goldens/fatigue_golden.json` is **not** regenerated, because equal output is the UTC-host invariance proof |
| `e2e/scripts/set_fatigue_log_timestamps.py` | new | Sets `created_at` on the log rows a test names. It reuses the scratch-database refusals of `e2e/scripts/seed_backup_acceptance_rows.py`, as `set_volume_fixture_timestamps.py` does, and accepts the same databases. It computes each target from the **server host's** zone in Python and prints the stored values |
| `e2e/fatigue.spec.ts` | modify | Two browser tests in the `/fatigue body heatmap` block |
| `docs/product/APP_FLOW.md` | modify (if Q2 yes) | One sentence in the Fatigue section |
| `docs/test_inventory/` | regenerate | New pytest file and new e2e cases |

**Effort**: M · **Owner**: the orchestrating session; owner approval at Gates 1 and 2, with separate approval to merge · **Depends on**: none (baseline `b9780747`)

**Tests** (they must pass on any host: they inject `tz`/`today`, never rely on the machine's zone, and use a test-local `tzinfo` rather than `tzdata`, which is not installed and is not added)

| Level | Case | Expected |
|---|---|---|
| unit | `reporting_day` table at UTC+02:00, UTC−05:00, UTC and UTC+14:00, over a naive `datetime`, a naive string, `T` separator, fractional seconds, `Z`, an explicit offset, a bare date, a `date`, `None` and garbage | One row per input and zone |
| unit | This week, UTC+02:00, today Mon 2026-11-30: `2026-11-29 21:30:00` / `2026-11-29 22:42:23` / `2026-12-06 21:59:59` / `2026-12-06 22:00:00` | out / in / in / out |
| unit | This week, UTC−05:00, same today: `2026-11-30 04:59:59` / `2026-11-30 05:00:00` | out / in |
| unit | Default anchor with `_utc_now` fixed at `2026-11-29 22:30:00` UTC and `tz` = UTC+02:00 | today = Mon 2026-11-30 |
| unit | This session, UTC+02:00: rows at local Sun 23:30 and Mon 00:30 (same UTC date) | Monday's row only |
| unit | This session, UTC+02:00: rows at local Mon 00:30 and Mon 03:00 (different UTC dates) | Both rows |
| unit | Last 4 weeks, UTC+02:00, today Mon 2026-11-30 (window 3–30 Nov): `2026-11-02 21:59:59` / `2026-11-02 22:00:00` / `2026-11-30 21:59:59` / `2026-11-30 22:00:00` | out / in / in / out |
| unit | DST spring, Jerusalem-style `tzinfo` (+02:00 → +03:00 at 2026-03-27 00:00 UTC; `fromutc` keyed on the UTC instant), today 2026-03-29: `2026-03-29 20:30:00` / `21:30:00` | in / out (a fixed +02:00 would wrongly keep the second) |
| unit | DST autumn, same `tzinfo` (+03:00 → +02:00 at 2026-10-24 23:00 UTC), today 2026-10-25: `2026-10-25 21:30:00` / `22:30:00` | in / out (a stale +03:00 would wrongly drop the first) |
| loader | DB rows at UTC+02:00, window 30 Nov–6 Dec: `2026-11-29 22:42:23` (UTC date outside, local inside) and `2026-11-29 21:30:00` | The first is fetched and returned; the second is fetched by the superset and filtered out |
| route | **Sunday stays out** (owner): plan row plus a scored row `2026-11-29 21:30:00`; `/fatigue` with `partial(build_fatigue_page_context, today=date(2026,11,30), tz=UTC+02:00)` | "No logged sessions in this period.", `fatigue-no-logged` present, embedded JSON has no `logged` |
| route | **Monday appears** (owner): the same with `2026-11-29 22:42:23` | Logged card has data, `fatigue-no-logged` absent, embedded JSON has `planned` and `logged` for the muscle (the exact input `channelsWithData` uses to un-hide the switch; the control markup itself always renders `hidden`, so its presence proves nothing) |
| context | The same pair through `build_fatigue_context` (enabled, source `logged`, period `this_week`) | Monday has a `logged` band; Sunday falls back to "No fatigue tracked for …" |
| browser | Seed through the real routes, then `spawnSync` the fixture script to set the rows to **this host-local Monday 00:30** in UTC; default period | Logged button visible; clicking it gives caption "Showing: Logged" and repaints |
| browser | The same, set to **the previous host-local Sunday 23:30** in UTC | `[data-heatmap-control]` hidden; caption "Showing: Planned" |

Notes for evidence:
- **What the browser tests show depends on the host.** On a UTC host such as CI, the browser cases are ordinary week-boundary cases that pass before and after the fix. East of UTC (this machine) the Monday case fails before the fix; west of UTC the Sunday case would. The west side is proven by the pytest mirror cases, not by a browser run. Like the Volume History cutoff tests, both browser cases refuse under `PW_REUSE_SERVER=1`. A run that crosses local Sunday→Monday midnight can disagree with the server's week; that is accepted and handled by rerunning.
- **Red-before.**
  - Against `b9780747` the new pytest cases fail structurally, because `reporting_day` and `tz` do not exist there. That proves nothing about behaviour.
  - Behavioural red-before: the browser Monday case run on this host against `b9780747`, plus the `repro.py` boundary state recorded above.
- **Mutation checks after the fix**, each reverted and re-run green:
  - (m1) `reporting_day` returns the UTC date. Every offset case and both route cases should go red.
  - (m2) The loader's exact UTC bounds are restored. The loader case should go red.
- **Gate 2** re-runs `artifacts/issue-765/repro.py` in a real browser and expects both channels and a visible switch in the boundary state.

**Sequence**
1. The owner signs Gate 0 and Gate 1 together.
2. Write the tests and the fixture script. Record the browser Monday red-before on this host against `b9780747`.
3. Implement items 1–5, then pin `tz=timezone.utc` in the existing unit and golden inputs. Confirm the golden JSON is unchanged.
4. Item 6 (K62 shim). Add the `APP_FLOW.md` sentence if Q2 is answered yes.
5. Run the targeted pytest, the mutation checks (m1, m2) and the Chromium specs. Run the pyright baseline diff. Regenerate `docs/test_inventory/` and run `--check`.
6. Run the reviewers. Re-run `repro.py`. Bring the results to Gate 2; the PR merges only on a separate owner approval naming it.

**Expected gates** (first proposal, to be confirmed by `test-strategist`)
- pytest: `tests/test_fatigue_reporting_day.py`, `tests/test_fatigue.py`, `tests/test_fatigue_golden.py`, `tests/test_fatigue_routes.py`, `tests/test_fatigue_context.py`, `tests/test_fatigue_heatmap_mapping.py`, `tests/test_k62_diagnostic.py`, plus `tests/test_fatigue_stage4_observer.py` and `tests/test_workout_log_frame_runner.py` (their scripts call the builder). Whether the new fixture script needs a refusal test like `tests/test_volume_fixture_timestamps.py` is to be decided.
- e2e (Chromium, fresh server): `fatigue.spec.ts`, `fatigue-context.spec.ts`, `fatigue-stage4-smokes.spec.ts`, `summary-pages.spec.ts`.
- other:
  - `scripts/pyright_baseline_diff.py`.
  - `scripts/generate_test_inventory.py` and `--check`.
  - Reviewers `code-reviewer` + `product-risk-reviewer` (QUALITY_GATE "Business logic" row, fatigue touched; the scripts row adds `code-reviewer`), then `unslop-reviewer` through `/unslop`.

---

## Agent provenance

*Required for every council run. The manager records each agent ID returned by its `Agent(...)` call and supplies the `product-manager` its own ID back, because an agent cannot know its own ID. The `product-manager` stamps the IDs the manager supplies — **never invent an ID**, never rerun completed council work to manufacture continuity, and record an unrecoverable ID as an evidence gap.*

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `a476046f1d610a8bd` | Author of Section 0 and Plan v1. |
| `product-manager` — response matrix + Plan v2 | `a476046f1d610a8bd` | Author of the Section 0 corrections, the matrix and Plan v2. |
| `architecture-reviewer` | `a89009896e840df1c` | Step 2 reviewer. |
| `test-strategist` | `ae76d5cb52daf10a8` | Step 2 reviewer. |
| `product-risk-reviewer` | `a1c8d54216f8dcdf1` | Step 2 reviewer. Not re-run in the confirmation round, at the owner's direction. |
| `architecture-reviewer` — Plan v2 confirmation | `a89009896e840df1c` | Same agent, resumed via `SendMessage`. |
| `test-strategist` — Plan v2 confirmation | `ae76d5cb52daf10a8` | Same agent, resumed via `SendMessage`. |

**Same product-manager resumed for the matrix + Plan v2?** `yes` (resumed via `SendMessage` to the Plan v1 agent ID). The same product-manager (`a476046f1d610a8bd`) also recorded the Gate 0 approval and the confirmation round.

The council was run by the orchestrating main session, not by a `manager` subagent; it supplied every ID above. All agents ran on Opus. The orchestrating session also proposed the dispositions in the response matrix; the owner confirmed them at Gate 1 on 2026-11-30.

The initial council ran before Gate 0 sign-off. The owner recorded that as a one-time sequencing exception and kept its findings (see Section 0 sign-off).

**Confirmation round.** After approving Gate 0, the owner asked the architecture reviewer and the test strategist to confirm the revised K62 approach and its coverage in Plan v2. The orchestrating session resumed the same two agents via `SendMessage`. At the owner's direction the product-risk review was kept as it was and not re-run. Both reviewers returned CONFIRMED with non-blocking notes (see "Plan v2 confirmations").

**Evidence gap** — fill in only when continuity cannot be established; otherwise write `none`:
> none

---

## Reviewer findings

*Run [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) step 2 — three agents in parallel. Paste each agent's output verbatim below. Do not summarize. Head each section with the reviewer's agent ID, matching the Agent provenance table.*

Each reviewer's final message is pasted unmodified below. The reviewers' `PLANNING.md:N` references point to the file as they reviewed it. Later edits to Section 0 (the council corrections and the Gate 0 record) have shifted every line after them, so match those references by the text they quote, not by the current line number.

### architecture-reviewer (agent `a89009896e840df1c`)

**Verdict: blocking.** One finding blocks: as written, the K62 shim change in Plan v1 item 6 breaks the K62 diagnostic's `historical` mode. The fix is one line. The other findings are should-fix or notes. Everything else in Plan v1 checks out against the code at `b9780747`.

### Findings

1. **Blocking.** Plan v1 item 6 (PLANNING.md:151–155): "add `tz=None` to the shim and forward it" breaks `historical` mode.
   - Evidence: `historical` mode always archives `CONTROL = "9852058a…"` (`scripts/collect_k62.py:19`, `:75-76`). It imports `fatigue_data` from that archive (`:214-216`), and the shim calls `original_window(period, today…, logged_dates)` (`:234-235`).
   - The CONTROL `compute_period_window` has no `tz` parameter; it doesn't exist even at `b9780747` (`utils/_fatigue/period.py:84-88`). Forwarding `tz` by keyword or by position raises `TypeError`, so `/fatigue` returns its 500 page (`routes/fatigue.py:24-33`). The collector needs HTTP 200 and a visible heading (K62_RUN.md:38).
   - Each comparison runs `historical` twice (K62_RUN.md:10-11), and `reconcile` requires a historical receipt (`:343-345`).
   - `tests/test_k62_diagnostic.py` has four tests (archive, manifest, reconcile, digest). None runs `collect_raw`, so the listed gate would not catch this.
   - Change for Plan v2: write the shim as `def period_window(period, today=None, logged_dates=None, **kwargs): return original_window(period, today if today is not None else as_of, logged_dates, **kwargs)`. It then works against both CONTROL and the post-fix archives. Add one check that calls the shim against both signatures.

2. **Should-fix.** Same item 6: any edit to `collect_k62.py` makes existing K62 receipts impossible to compare with new ones.
   - Evidence: the receipt's `method.launcher_sha256 = digest(SCRIPT)` (`:311`), and `reconcile` requires every receipt to have an identical `method` (`:351-352`).
   - The script is the #736 workstream's diagnostic (`docs/ui_redesign_final_review/K62_RUN.md`).
   - Change: declare this as a cross-workstream edit. State that the two historical receipts and any candidate/delivered receipts must be collected again with the edited script, and tell #736's owner before merge.

3. **Should-fix.** Artifacts row `e2e/scripts/set_fatigue_log_timestamps.py` (PLANNING.md:184): "accepts the same databases" doesn't say which set, and the two existing scripts accept different databases.
   - Evidence: the Volume script also accepts the shard-launcher database (`e2e/scripts/set_volume_fixture_timestamps.py:106-118`). The Backup script does not (`e2e/scripts/seed_backup_acceptance_rows.py:65-69`).
   - `scripts/run-playwright-shards.ps1:127` puts `e2e/fatigue.spec.ts` in the required set. It points `PW_DB_PATH` at `shard-N/database.e2e.db` (`:205`, `:291-292`).
   - With only the Backup checks, `require_run_database` reads `os.environ["HT_RUNTIME_DIR"]` (`seed_backup_acceptance_rows.py:45`). The test runner's environment doesn't carry it; `playwright.config.ts:190` sets it only for the web server. Both new browser tests would then fail in the supported local lane.
   - Change: say the script accepts exactly the Volume set (default directory, run-root, shard-launcher), and reuse `volume_database()` rather than copying it.

4. **Should-fix.** A folder `CLAUDE.md` edit isn't declared (charter item 8).
   - Evidence: `e2e/CLAUDE.md` ("Database isolation") says "**Two fixture scripts write to the throwaway DB directly and refuse anything else**". It names both scripts and the tests that refuse under `PW_REUSE_SERVER=1`. A third script makes that false and leaves the new tests' refusal undocumented. The comment at `seed_backup_acceptance_rows.py:22` ("shared with set_volume_fixture_timestamps.py") goes stale the same way.
   - Change: add `e2e/CLAUDE.md` and that comment to the Artifacts table as declared edits.

5. **Note.** Prose in files the plan modifies would become false.
   - Evidence: `utils/_fatigue/period.py:6-7` ("owns the SQL date filter"), `:23-28`, `:100` ("matches `DATE(wl.created_at)` SQL") and `:199-203` ("push the date filter into SQL where it belongs"). Also the loader docstring at `utils/fatigue_data.py:166-169`.
   - After item 4, SQL only fetches a wider set of candidate rows and Python decides membership.
   - Change: list these lines in the Artifacts notes. The plan already covers the `fatigue_data.py` module docstring.

6. **Note.** The `_utc_now` seam (PLANNING.md:140, :198) needs a named patch target.
   - Evidence: `compute_period_window` looks `_utc_now` up in `utils._fatigue.period`. The facade re-exports by value (`utils/fatigue.py:77-87`), so patching any other module's copy has no effect.
   - The unit case fixes the clock at 2026-11-29 22:30Z with tz UTC+02:00 and expects Monday 2026-11-30. That is also the real result this week, so a mis-targeted patch passes on this host and on a UTC CI runner today.
   - Change: name `utils._fatigue.period._utc_now` as the patch target, don't re-export `_utc_now`, and use a fixed instant far from the implementation week.

7. **Note.** The context-level test (PLANNING.md:207) doesn't say how `today` and `tz` reach the builder.
   - Evidence: `build_fatigue_context` calls `build_fatigue_page_context(period)` only (`utils/fatigue_context.py:293`, `:361`), and the name is bound at import (`:35`).
   - Change: state that the test patches `utils.fatigue_context.build_fatigue_page_context` with `partial(build_fatigue_page_context, today=date(2026,11,30), tz=<UTC+02:00>)`. That is the same pattern as `tests/test_fatigue_routes.py:70-71`.

8. **Note.** One fact in Section 0 (PLANNING.md:32) is incomplete. The "only other `UPDATE workout_log`" list leaves out `utils/workout_log_service.py:156` (`SET last_progression_date`). The conclusion still holds, since nothing writes `created_at` after the insert. Change: amend the sentence.

### Plan claims I checked that hold
- **Write path:** the only insert is `export_service.py:489-492`, using `CURRENT_TIMESTAMP`. The schema default is at `db_initializer.py:272`. `VALID_UPDATE_FIELDS` (`workout_log_service.py:31-34`) excludes `created_at`.
- **Restore:** restore deletes the log rows (`program_backup.py:640`), and auto-backup uses SQLite's online backup (`auto_backup.py:75`).
- **Read path:** `_parse_timestamp` is at `database.py:42-56`, registered at `:69-70`, with `PARSE_DECLTYPES` at `:268`.
- **The four places and the builder:** `period.py:103`, `:117-120`, `:139`; `fatigue_data.py:197`, `:200`; builder wiring at `:344-368`, with the duplicate filter at `:362-368`.
- **Callers:**
  - Grep finds no other callers of the loader or the window helpers.
  - `run_frame_check.py:276-278` and `fatigue_stage4_observer.py:129` pass only `today=`, so they need no edit.
  - The stub at `test_fatigue_context.py:41` stays compatible.
  - The delivered-mode `TypeError` claim is correct (`collect_k62.py:83-84`, `:234-235`).
- **Wider date range in SQL:** one day each side is enough for any zone, including injected test zones, because Python caps a UTC offset below ±24h. SQLite `DATE()` converts text with an explicit offset to UTC.
- **Existing seeds:** K62 and visual `/fatigue` output doesn't change. The visual seed logs are at `2026-04-18 09:00:00` (`e2e/scripts/build_visual_seed.py:50`).
- **Template, JS and existing tests:** `templates/fatigue.html:52`, `templates/_fatigue_heatmap.html:38`, `static/js/modules/fatigue-heatmap.js:251`; `e2e/fatigue.spec.ts:172-175`; `tests/test_fatigue.py:703`; `tests/test_fatigue_golden.py:381-389`, `:407`.
- **Charter:**
  - No new blueprint and no schema change.
  - The loader stays inside `with DatabaseHandler() as db:` (`fatigue_data.py:204`). The fixture script's direct `sqlite3` use follows the documented e2e precedent for scratch databases.
  - No new JSON route, no new logging, and no user-supplied strings stored.
  - `utils/__init__.py` is untouched. The `reporting_day` re-export goes through the `utils/fatigue.py` facade, which that package names as its only public import path (`utils/fatigue.py:31-40`).
  - Changes stay in `utils/`, `scripts/` and tests; no route file changes.

Relevant files:
- d:\development\Hypertrophy-Toolbox-v3-main\docs\fatigue_reporting_day\PLANNING.md
- d:\development\Hypertrophy-Toolbox-v3-main\scripts\collect_k62.py
- d:\development\Hypertrophy-Toolbox-v3-main\docs\ui_redesign_final_review\K62_RUN.md
- d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\set_volume_fixture_timestamps.py
- d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\seed_backup_acceptance_rows.py
- d:\development\Hypertrophy-Toolbox-v3-main\scripts\run-playwright-shards.ps1
- d:\development\Hypertrophy-Toolbox-v3-main\e2e\CLAUDE.md
- d:\development\Hypertrophy-Toolbox-v3-main\utils\_fatigue\period.py
- d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_data.py
- d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_context.py

### test-strategist (agent `ae76d5cb52daf10a8`)

## Plan v1 review: test strategy for #765 (fatigue reporting day)

Plan v1 is blocking as written because of finding 1. Once Plan v2 takes finding 1 and the should-fix items, it is sound with changes. Every claim below was checked against the code on `b9780747`.

### Findings

**1. Blocking: K62 shim, item 6 (PLANNING.md:151–155), and listing `tests/test_k62_diagnostic.py` as its gate (PLANNING.md:230)**
- **What breaks:** the shim replaces the *archived* revision's `compute_period_window` (d:\development\Hypertrophy-Toolbox-v3-main\scripts\collect_k62.py:231–237). Historical mode archives CONTROL `9852058a` (collect_k62.py:19, :76), which has the three-parameter signature the shim copies.
  - "Add `tz=None` to the shim and forward it", done literally, passes `tz` into that three-parameter function on every historical or candidate run, which raises `TypeError`.
  - The route catches the exception and serves its 500 page (d:\development\Hypertrophy-Toolbox-v3-main\routes\fatigue.py:24–33). So the run records an error page as `/fatigue` evidence instead of crashing.
- **Why no test catches it:** d:\development\Hypertrophy-Toolbox-v3-main\tests\test_k62_diagnostic.py:1–67 covers only archive extraction, the manifest, reconcile and the route digest. Nothing reaches the shim, so neither break is caught: not the delivered-mode `TypeError` the plan is fixing, and not the historical-mode one the fix would create.
- **Gate consequence:** under QUALITY_GATE.md:130, a stem hit that does not test the changed behaviour sends the scripts row to `/verify-suite`, and that would not reach the shim either.
- **Change for Plan v2:**
  - Forward `tz` only when it is not `None` (`kw = {} if tz is None else {"tz": tz}`).
  - Move the shim to a module-level helper.
  - Add a test to `tests/test_k62_diagnostic.py` with two fake originals, one three-parameter and one four-parameter. Assert: neither raises; `AS_OF` fills a missing `today`; an explicit `today` wins; `tz` reaches the four-parameter one.
  - With that test in place, the scripts row is satisfied without `/verify-suite`.

**2. Should-fix: "other" gates (PLANNING.md:232–234) leave out `tsc`**
- The required check "Type Check (tsc blocking + pyright measure-only)" also requires `tsc --noEmit` to report zero errors (QUALITY_GATE.md:72).
- d:\development\Hypertrophy-Toolbox-v3-main\tsconfig.json:13 includes `e2e/**/*.ts`, so the `fatigue.spec.ts` edit (new `spawnSync`/`path` imports) is in scope. Add `npx tsc --noEmit`.
- Pyright also covers `tests/` and `e2e/scripts/` (d:\development\Hypertrophy-Toolbox-v3-main\pyrightconfig.json:6–15 excludes neither). Use `datetime.timezone` for fixed offsets. Give the daylight-saving `tzinfo` subclass base-compatible signatures (`dt: datetime | None`) so it adds no new pyright diagnostics.

**3. Should-fix: nothing tests the production default path (every pytest row, PLANNING.md:195–207)**
- Every planned pytest passes `tz` in. The app itself calls `build_fatigue_page_context(period)` with no arguments (routes/fatigue.py:23; d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_context.py:293, :361).
- A wrong fix where `tz=None` means UTC (`astimezone(tz or timezone.utc)`, or an anchor taken from `_utc_now().date()`) passes every planned pytest on every host and the CI browser run, which is on UTC. Only the local browser Monday case would catch it, and nothing guards it after merge.
- **Add a POSIX-only test in the new file:**
  - Mark it `skipif not hasattr(time, "tzset")`. Set `TZ`, call `time.tzset()`, pin `utils._fatigue.period._utc_now`, and `GET /fatigue` without passing `today` or `tz`.
  - Cases (POSIX signs are inverted):
    - `XST-02`, now `2026-11-29 22:30Z`: `2026-11-29 21:30:00` gives no logged data; `22:42:23` gives logged data.
    - `XST+05`, now `2026-11-30 12:00Z`: `2026-11-30 04:30:00` gives no logged data; `05:30:00` gives logged data.
  - Put each stored value in its own DB, so the original bug, the "UTC anchor" variant and the "UTC default" variant each fail at least one case.
  - Restore `TZ` and call `tzset()` again by hand. Don't rely on monkeypatch: its environment undo runs after a dependent fixture's teardown.
  - It runs on ubuntu `pytest-core` and needs no `tzdata`.

**4. Should-fix: the injected zone equals this host's zone, and the superset's upper edge is untested (PLANNING.md:204–207, :145)**
- **(a)** The injected UTC+02:00 is this host's offset today (PLANNING.md:21). A builder that forgets to pass `tz` to the loader, or to the "Most recent session" lookup (d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_data.py:344–360), passes everything locally. Add builder-level DB cases at UTC−05:00:
  - This week, today Mon 30 Nov: `2026-11-30 04:30:00` is out, `05:30:00` is in.
  - Most recent session: rows `2026-11-30 04:30:00` and `2026-11-29 12:00:00` are both counted (local Sunday). Leaking the host zone or UTC would pick Monday and count one.
- **(b)** The loader case only tests the start edge east of UTC. East of UTC a row's UTC date is never later than its local date, so no planned case uses the `end + 1 day` half of the fetch range. A `[start−1, end]` range would go unnoticed. Add loader cases at UTC−05:00, window 30 Nov–6 Dec:
  - `2026-12-07 04:59:59` is returned; `2026-12-07 05:00:00` is not.
  - `2026-11-30 04:59:59` is not returned; `05:00:00` is.

**5. Should-fix: the m1 mutation predicts the wrong result (PLANNING.md:216–218)**
- Under m1 ("`reporting_day` returns the UTC date"), the Sunday route case (`2026-11-29 21:30:00`, local Sun 23:30) stays green: its UTC and local dates are both Sunday. So does every table row whose two dates coincide.
- State per-case expectations instead. m1 should fail the Monday route and context cases, the rows where the dates differ, and the daylight-saving rows.
- The Sunday owner cases guard against counting too much. Prove that with two more mutations:
  - **m3** — remove the loader's Python filter. The builder's duplicate filter is being removed, so the Sunday route case, the Sunday context case and the loader's second row should fail.
  - **m4** — the builder does not pass `tz` to the loader. The UTC−05:00 cases from finding 4 should fail on both hosts.

**6. Should-fix: the context-test rows (PLANNING.md:182, :207) say nothing about injecting `today`/`tz`**
- `build_fatigue_context` calls the builder with `period` only (fatigue_context.py:293), and this file normally swaps in a stub builder (d:\development\Hypertrophy-Toolbox-v3-main\tests\test_fatigue_context.py:39–47).
- With the real builder and no injection, the anchor is the real clock. After the week of 30 Nov 2026 the Monday case fails permanently.
- Patch `fatigue_context_module.build_fatigue_page_context` with `partial(real_builder, today=date(2026,11,30), tz=+02:00)`, as d:\development\Hypertrophy-Toolbox-v3-main\tests\test_fatigue_routes.py:70–71 does for the route. Use a ranked muscle such as Chest.
- Optionally parametrize over `build_fatigue_context_batch` too (:361), which is the path `routes/progression_plan.py` uses.

**7. Should-fix: should the new fixture script get its own pytest? (PLANNING.md:184, :230)**
- QUALITY_GATE does not require one: the E2E spec row (QUALITY_GATE.md:53) only says to run the spec. I recommend a small `tests/test_fatigue_log_timestamps.py` anyway.
- On CI (UTC) the browser cases are not boundary cases. If the script got the local-to-UTC conversion wrong, the Monday case would pass before the fix on every host, and only the one-time red-before run would notice.
- Contents:
  - The conversion as a pure function of `now` and `tz`. At +02:00 it should give `2026-11-29 22:30:00` / `21:30:00`; at −05:00, `2026-11-30 05:30:00` / `04:30:00`.
  - The command-line refusal under `PW_REUSE_SERVER=1`: exit code 1, no DB opened (mirror d:\development\Hypertrophy-Toolbox-v3-main\tests\test_volume_fixture_timestamps.py:294–305).
  - An unknown log id is refused and the DB bytes are unchanged.
- Don't re-test the shared database refusals if the script calls them unchanged.

**8. Note: e2e gate list (PLANNING.md:231)**
- Only `fatigue.spec.ts` is required by QUALITY_GATE: it is the edited spec, and its new `e2e/scripts` helper falls under the same E2E row.
- `fatigue-context.spec.ts` mocks the estimate API (d:\development\Hypertrophy-Toolbox-v3-main\e2e\fatigue-context.spec.ts:9, :128).
- `fatigue-stage4-smokes.spec.ts` (lines 1–16) and `summary-pages.spec.ts` read the planned-only badge (d:\development\Hypertrophy-Toolbox-v3-main\routes\session_summary.py:22–24, d:\development\Hypertrophy-Toolbox-v3-main\routes\weekly_summary.py:24).
- These three are optional; CI runs them anyway. `visual.spec.ts` is unaffected: its seeded log rows are at `2026-04-18 09:00:00` (d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\build_visual_seed.py:50).

**9. Note: pytest caller list (PLANNING.md:230)**
- Add `tests/test_progression_plan_routes.py -k fatigue_context` (lines 454–493). It is the only route test that drives the real builder through the batch path.
- `tests/test_workout_log_frame_runner.py` mentions the frame check but does not cover the builder; it only checks a row (lines 382–387).
- `tests/test_fatigue_stage4_observer.py:217–245` is real coverage of the default path.

**10. Note: browser cases (PLANNING.md:208–209)**
- In the Monday case, assert the period select shows `this_week` (acceptance criterion 1).
- Prove "repaints" against the embedded data, as `fatigue.spec.ts:200–229` does.
- The comment at `fatigue.spec.ts:174` becomes false after the fix; reword it.
- Add no `waitForTimeout`; the test inventory pins hard waits per file.
- Run with a freshly started server.
- With a third fixture script, d:\development\Hypertrophy-Toolbox-v3-main\e2e\CLAUDE.md ("Two fixture scripts write to the throwaway DB directly") and the `fatigue.spec.ts` row "Fixtures needed: None" in `.claude/rules/testing.md` become false. Add both to Artifacts. These are in-place edits with self-review and do not affect the inventory.

**11. Note: `reporting_day` table (PLANNING.md:195, :137)**
- Keep the bare-date row at UTC−05:00. It is the only guard against sending `YYYY-MM-DD` through `fromisoformat`, which would read it as UTC midnight. The existing bare-date tests (test_fatigue.py:717–740; golden :397–405) can't see that on a +02:00 or UTC host.
- Add one row for the conversion-error branch: a `tzinfo` whose `fromutc` raises `OSError` should give `None`. No planned case reaches that branch.

### Confirmed gate list
- **pytest:**
  - `tests/test_fatigue_reporting_day.py` (new)
  - `tests/test_fatigue.py`
  - `tests/test_fatigue_golden.py`
  - `tests/test_fatigue_routes.py`
  - `tests/test_fatigue_context.py`
  - `tests/test_fatigue_heatmap_mapping.py`
  - `tests/test_k62_diagnostic.py` (it counts only with finding 1's test; otherwise `/verify-suite`)
  - `tests/test_fatigue_stage4_observer.py`
  - `tests/test_progression_plan_routes.py -k fatigue_context`
  - the new fixture-script test, if adopted
- **e2e (Chromium, fresh server, this host):** `e2e/fatigue.spec.ts`, including the red-before against `b9780747`.
- **Blocking checks:**
  - `Test Inventory Drift`: regenerate and run `--check` (pytest per-file counts and the `fatigue.spec.ts` count change).
  - Type Check: `npx tsc --noEmit` plus `scripts/pyright_baseline_diff.py`.
- **Not affected:** the E2E spec-list pin `== 25` (no spec file added, `ci.yml` untouched), the Vitest identity pins (no `*.test.js` change), and the configuration-surface count (no file added under `.claude/**` or `docs/ai_workflow/`).
- **Reviewers:** `code-reviewer` + `product-risk-reviewer` (business-logic row, fatigue). The scripts row also needs `code-reviewer`; `unslop-reviewer` runs through `/unslop`.
- **Fixtures:** no `tests/conftest.py` change; the plan's claim is confirmed (no table, no blueprint).
- **Known reds:** `e2e/program-backup.spec.ts:79` is not touched.

### Verdict
Blocking as written, on finding 1 only. Once Plan v2 takes finding 1, plus findings 2–7, the targeted gate above is enough: no full suite is needed under QUALITY_GATE.md.

### product-risk-reviewer (agent `a1c8d54216f8dcdf1`)

## Product-risk review of Plan v1 for #765 (Fatigue reporting day)

I checked Plan v1 against the code at `b9780747`. The rule changes which logged rows count and nothing else. It touches no non-goal, and it doesn't reopen the parked fatigue calibration work. The problems are in the copy, the docs and the migration notes. One script-compatibility issue sits outside my lane and is listed for the other reviewers.

### Should-fix

**1. Goal (line 125), AC 1 and assumption (b) (line 106): "the day it was logged" is really the day the plan was exported to the Workout Log.**
- Invariant at risk: terminology drift in owner-facing copy. Assumption (b) is right, but the Goal says otherwise.
- Evidence:
  - The only writer stamps `CURRENT_TIMESTAMP` when it adds the rows (`d:\development\Hypertrophy-Toolbox-v3-main\utils\export_service.py:488-527`).
  - It copies every `user_selection` row, once per plan row (duplicate skip at `:513-519`).
  - The schema has no scoring timestamp (`d:\development\Hypertrophy-Toolbox-v3-main\utils\db_initializer.py:255-274`).
  - The owner's request describes the case as "exporting **and scoring**… just after local midnight".
- Risk: suppose the owner exports at Sun 23:50 and scores at Mon 00:30. After the fix that workout still sits on Sunday and is missing from Monday's "This week (Mon–Sun)". The owner would read that as the bug not being fixed.
- Fix in v2:
  - Reword the Goal to "the host-local day the row was added to the Workout Log (Export to Workout Log or Import from Plan)".
  - Add the export-Sunday/score-Monday case and its outcome to assumption (b), so the owner accepts it knowingly at Gate 0.

**2. Q2 and the `APP_FLOW.md` artifact row (lines 112, 170, 186): the sentence is not written, so its copy can't be reviewed.**
- Evidence:
  - The Fatigue section (`d:\development\Hypertrophy-Toolbox-v3-main\docs\product\APP_FLOW.md:514-566`) has no date rule today.
  - The established UI terms are "Export to Workout Log" (`:366`), "Import from Plan" (`:395`) and the period labels (`:656`).
- Fix: put the exact text in v2. Avoid "host", the undefined term "reporting day", and internal keys such as `this_session`. Suggested wording:
  > "Logged rows count on the calendar day, in this computer's time zone, on which they were added to the Workout Log (Export to Workout Log or Import from Plan), not the day their results were scored. Most recent session, This week (Mon–Sun) and Last 4 weeks all use that day. Session Summary and the Excel export still date rows by UTC, so a row added within a few hours of midnight can show a different date there."

**3. Out of scope (line 98): Fatigue and Session Summary will now disagree, and that is recorded only in the PR.**
- Evidence:
  - Session Summary's date window uses the UTC date (`d:\development\Hypertrophy-Toolbox-v3-main\utils\session_summary.py:64,67`), as does its `session_date` (`:170`).
  - The Excel export's `session_date` is also UTC (`d:\development\Hypertrophy-Toolbox-v3-main\utils\export_service.py:339,430`).
  - APP_FLOW's description of Session Summary filtering (`APP_FLOW.md:504-508`) doesn't say which calendar it uses.
- Risk: today the two pages agree, both on the UTC date. After the merge, a row stored `2026-11-29 22:42:23` counts in Fatigue's 30 Nov–6 Dec week. The same row is outside `/session_summary?start_date=2026-11-30&end_date=2026-12-06` and is dated 29 Nov in the Session Summary sheet.
- Context: Volume History already shows UTC-stored timestamps as browser-local dates (`d:\development\Hypertrophy-Toolbox-v3-main\static\js\modules\volume-splitter.js:846`). Fatigue moves to that convention; Session Summary does not.
- Fix: keep the scope and Q3 as they are. Record the split in APP_FLOW, either through the second sentence in item 2 or one clause in Session Summary's description.

**4. Migration notes (line 90) leave out the Fatigue Context advisory.**
- Invariant at risk: CLAUDE.md §1 refactor invariant. The Progress workflow is touched.
- Evidence: the advisory calls the same builder (`d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_context.py:293,361`) and appears with Progression estimates (`APP_FLOW.md:573,656`).
- Fix: add a clause to the notes. The advisory follows the same day rule. A muscle's band changes only when a row falls within the UTC offset of local midnight. It stays advisory: "This does not change your suggestion."

**5. Outside my lane, for code-reviewer and architecture-reviewer: the K62 shim (item 6, lines 151-155) can break historical mode.**
- Evidence:
  - `collect_raw` installs the shim in every mode (`d:\development\Hypertrophy-Toolbox-v3-main\scripts\collect_k62.py:231-237`, reached from `:304`).
  - `historical` mode archives `CONTROL` `9852058a` (`:19`, `:75-76`), whose `compute_period_window` has no `tz` parameter.
- Risk: forwarding `tz` unconditionally (as a positional argument or as `tz=tz`) raises `TypeError` in historical runs after the merge. That is the reverse of the delivered-mode failure the plan fixes.
- Fix: forward `tz` only when it is not `None`.
- Coordination: this also edits a #736 diagnostic script while #736 steps 3–5 are with another session. The owner should know that.

### Notes

**6. Calculation surface: the change is membership-only.**
- The default anchor is the host-local date before and after: `date.today()` at `d:\development\Hypertrophy-Toolbox-v3-main\utils\_fatigue\period.py:103` versus `_utc_now().astimezone(None).date()`.
- The code that turns rows into numbers is untouched: `adapt_logged_row` / `aggregate_logged_muscles` (`period.py:150-206`), `_stimulus_from_rows` (`d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_data.py:208-251`) and the returned context (`:375-395`). No band or landmark constant changes.
- One output that isn't membership does change: `window_start` / `window_end` for Most recent session become the local date. `d:\development\Hypertrophy-Toolbox-v3-main\templates\fatigue.html` doesn't render them; the Stage-4 observer prints them (`d:\development\Hypertrophy-Toolbox-v3-main\scripts\fatigue_stage4_observer.py:130-131`). v2 should say so in one line.
- The charter's requirements are met: functions named (lines 75-81), a worked example (86-89) and tests named (193-209).
- Stage 4 stays closed. No thresholds change and the observer isn't run, so this doesn't reopen parked work.

**7. "Most recent session": the assumption on line 108 is accurate, but the wording needs care.**
- Because one export copies the whole plan at once (`export_service.py:511-527`), this period means "every row on the latest export day", which can span several routines. That predates this PR.
- Section 0 line 19 and test rows 199-200 say "This session". The PR text and APP_FLOW should use the UI label "Most recent session" (`period.py:35`) and describe it as "the latest day with logged rows", never "your last workout".

**8. Assumptions (a) and (c), local-first stance and backups: I'd accept Q1 as recommended.**
- A bare date is kept as that day, which matches today's `text[:10]` (`period.py:76-79`).
- Values with an explicit offset now count by their instant instead of their wall-clock date. The app writes neither form: the sole writer is `export_service.py:492`, and `d:\development\Hypertrophy-Toolbox-v3-main\utils\database.py:42-56` returns those values as `str`.
- No `tzdata` is added, nothing goes over the network and no stored values are rewritten.
- Backups stay restorable. A restore deletes all log rows (`d:\development\Hypertrophy-Toolbox-v3-main\utils\program_backup.py:640`). Auto-backups are byte copies, so they keep the UTC text and are read under the current zone, as (a) already says.

**9. Verified facts, line 33: "Every `created_at` the app has written is UTC" is too broad.**
- `program_backups.created_at` stores the host-local, naive `datetime.now()` (`program_backup.py:273`).
- `reporting_day` will be re-exported from the `utils.fatigue` facade with a general "naive value = UTC" contract.
- This PR produces no wrong result from it. v2 should limit the claim to `workout_log.created_at`, and so should the `reporting_day` docstring.

**10. Existing comments the change makes false.**
- `d:\development\Hypertrophy-Toolbox-v3-main\e2e\fatigue.spec.ts:174` ("A fresh export can still fall in the previous week…") becomes false, and the plan already edits that file.
- So do `period.py:26-28` and `:100`, which say the window matches `DATE(wl.created_at)` / session_summary. v2 should list these comments as rewritten.

**Overall verdict: sound with changes.** In my charter's terms that is "Needs revision": nothing is blocking, and no calculation or non-goal rule is violated.

---

## Response matrix

Every finding gets a row. "Defer" requires a one-line reason and a note in `MASTER_HANDOVER.local.md`.

The orchestrating session proposed these dispositions; the owner confirmed all of them at Gate 1 on 2026-11-30. No finding is rejected or deferred, so no `MASTER_HANDOVER.local.md` note is needed. Ids: A = architecture-reviewer, T = test-strategist, P = product-risk-reviewer, numbered as in each reviewer's message.

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| A1 (blocking). The K62 shim edit in v1 item 6 breaks `historical` mode, whose CONTROL `compute_period_window` has no `tz` | architecture-reviewer | accept, with a different action | v1 item 6 is withdrawn and `scripts/collect_k62.py` is not edited. The builder calls `compute_period_window` with only `period`, `today` and `logged_dates`: it converts stored values with `reporting_day(v, tz)` and passes `date` objects. It sets `today` itself only when `today is None and tz is not None`, through `local_today(tz)`; that helper is a PM addition, giving one anchor definition in `period.py` that the `_utc_now` patch reaches. When neither is passed, `today=None` goes through, so the K62 `AS_OF` still applies. `compute_period_window` keeps an optional `tz` for direct callers and unit tests only. A shim-compatibility test goes in `tests/test_fatigue_reporting_day.py`. `tests/test_k62_diagnostic.py` leaves the gate list, and the QUALITY_GATE scripts row no longer applies |
| A2. Any edit to `collect_k62.py` makes existing K62 receipts impossible to compare | architecture-reviewer | accept (avoided) | Resolved by A1: the script is not edited, so receipts stay comparable |
| A3. "Accepts the same databases" is ambiguous, and Backup-only checks fail in the shard lane | architecture-reviewer | accept | The fixture script imports and reuses `volume_database()` from `e2e/scripts/set_volume_fixture_timestamps.py`, which accepts the default-directory, run-root and shard-launcher databases |
| A4. `e2e/CLAUDE.md` ("Two fixture scripts…") and the comment at `seed_backup_acceptance_rows.py:22` go stale | architecture-reviewer | accept | Both added to Artifacts: there are now three fixture scripts, and the new tests refuse under `PW_REUSE_SERVER=1` |
| A5. Docstrings in `period.py` and the loader become false | architecture-reviewer | accept | `utils/_fatigue/period.py:6-7`, `:23-28`, `:100`, `:199-203` and `utils/fatigue_data.py:166-169` are listed in Artifacts as rewritten |
| A6. The `_utc_now` seam needs a named patch target and a clock far from this week | architecture-reviewer | accept | Patch target is `utils._fatigue.period._utc_now`, and it is not re-exported. The default-anchor case pins `2027-03-07 22:30:00` UTC, a Sunday, at UTC+02:00, giving Mon 2027-03-08 |
| A7. The context test doesn't say how `today`/`tz` reach the builder | architecture-reviewer | accept | Patch `utils.fatigue_context.build_fatigue_page_context` with `partial(build_fatigue_page_context, today=date(2026,11,30), tz=<UTC+02:00>)` |
| A8. The Section 0 `UPDATE workout_log` list omits `workout_log_service.py:156` | architecture-reviewer | accept | Section 0 corrected in place |
| T1 (blocking). The K62 shim and its gate: no test reaches the shim | test-strategist | accept | Resolved by the A1 action: no script edit, and the compatibility test lives in the new pytest file |
| T2. `tsc` is missing from the gates; test helpers must be pyright-clean | test-strategist | accept | `npx tsc --noEmit` added. Fixed offsets use `datetime.timezone`, and the DST `tzinfo` subclass uses base-compatible signatures |
| T3. The production default path (no `tz`, no `today`) is untested | test-strategist | accept | A POSIX-only route test (`skipif not hasattr(time, "tzset")`) with the reviewer's cases; it restores `TZ` and calls `tzset()` by hand in a `finally`. It runs on the ubuntu CI job and is skipped on Windows, where the browser Monday case and the `repro.py` re-run are the default-path evidence |
| T4. The injected zone equals the host's, and the superset's upper edge is untested | test-strategist | accept | (a) Builder DB cases at UTC−05:00 for This week and Most recent session. (b) Loader cases at UTC−05:00 on both edges |
| T5. The m1 prediction is wrong; add m3 and m4 | test-strategist | accept | Per-case expectations for m1. Added m3 (the loader's filter removed) and m4 (the builder omits `tz` when converting logged dates or calling the loader) |
| T6. The context test must inject; optionally parametrize the batch path | test-strategist | accept | As A7, parametrized over `build_fatigue_context` and `build_fatigue_context_batch`, with Chest as the muscle |
| T7. The new fixture script should get a small pytest | test-strategist | accept | `tests/test_fatigue_log_timestamps.py` with three cases: the pure conversion at +02:00 and −05:00, the command-line refusal under `PW_REUSE_SERVER=1`, and an unknown id refused with the database bytes unchanged. The shared database refusals are not tested again |
| T8. The e2e gate list | test-strategist | accept | Only `e2e/fatigue.spec.ts` is required; the other three specs are optional, and CI runs them anyway |
| T9. The pytest caller list | test-strategist | accept | Add `tests/test_progression_plan_routes.py -k fatigue_context`; drop `tests/test_workout_log_frame_runner.py` |
| T10. Browser-case details and stale docs | test-strategist | accept | The Monday case asserts that the period select shows `this_week` and checks the repaint against the embedded data. Also: the `e2e/fatigue.spec.ts:174` comment is reworded, there is no `waitForTimeout`, and runs use a fresh server. The `fatigue.spec.ts` row ("Fixtures needed") in `.claude/rules/testing.md` is added to Artifacts as an in-place agent-config edit with self-review |
| T11. `reporting_day` table rows | test-strategist | accept | The bare-date row at UTC−05:00 is kept, and a conversion-error row is added (`fromutc` raising `OSError` → `None`) |
| P1. The Goal says "the day it was logged", but it is the day the row was added to the Workout Log | product-risk-reviewer | accept | Goal reworded. Assumption (b) gains the export-Sunday/score-Monday case, and Q4 is added |
| P2. The APP_FLOW sentence is not written | product-risk-reviewer | accept | The exact three-sentence text is in Q2 and in the v2 Artifacts |
| P3. The split between Fatigue and Session Summary is recorded only in the PR | product-risk-reviewer | accept | The third sentence of the P2 text covers it; scope and Q3 are unchanged |
| P4. The migration notes leave out the Fatigue Context advisory | product-risk-reviewer | accept | Clause added to the v2 migration notes |
| P5. The K62 shim, outside this reviewer's lane, and #736 coordination | product-risk-reviewer | accept | Resolved by A1; #736 tooling is untouched |
| P6. `window_start`/`window_end` change for Most recent session | product-risk-reviewer | accept | One line in v2 design item 3 |
| P7. "Most recent session" wording | product-risk-reviewer | accept | The UI label is used in Section 0 and v2, described as "the latest day with logged rows" |
| P8. Assumptions (a) and (c), the local-first stance and backups | product-risk-reviewer | accept (note) | No change |
| P9. The UTC claim is too broad | product-risk-reviewer | accept | Section 0 corrected. The `reporting_day` docstring limits "naive = UTC" to `workout_log.created_at` |
| P10. Comments the change makes false | product-risk-reviewer | accept | `e2e/fatigue.spec.ts:174`, `period.py:26-28` and `:100` are listed as rewritten |

### Confirmation round

The orchestrating session proposed these dispositions; the owner confirmed all of them at Gate 1 on 2026-11-30. All are accepted and applied to Plan v2. Ids:
- AC-Rn is the architecture reviewer's note Rn.
- TC-n is the test strategist's point n.

Points that confirm the plan without asking for a change get no row: the architecture reviewer's points 1–5 (except the gap carried by R3) and the test strategist's point 2.

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| AC-R1. The K62-compatibility row must require a strict three-parameter stand-in and an as-of week different from the pinned clock's week | architecture-reviewer | accept | Applied with TC-1 (next row) |
| TC-1. The K62-compatibility row needs a strict stand-in and a direct call, three different weeks, and a zone other than this host's | test-strategist | accept | The row is restated as follows. The stand-in is strict `(period, today=None, logged_dates=None)`, with no `*args`/`**kwargs`. The test calls the builder directly, not through `GET /fatigue`. The as-of date, the pinned clock and the explicit `today` each fall in a different ISO week, and `window_start`/`window_end` are asserted on every run. The "with `tz`, no `today`" case uses UTC−05:00 with `_utc_now` pinned at `2027-03-08 03:00:00` UTC (local Sun 2027-03-07, against Mon 2027-03-08 at UTC and at +02:00). Any rows in the no-`tz` Most recent session run sit at midday UTC. The default-anchor unit row gains the same −05:00 case alongside its +02:00 case |
| AC-R2. Add a mutation m5 to prove the K62 guard can fail | architecture-reviewer | accept | m5 runs as two mutations: m5a, the builder passes `tz` to `compute_period_window`; m5b, the builder bypasses the patched name, either by calling the `period.py` function directly or by computing the anchor itself. The K62-compatibility case must go red for each |
| AC-R3. The `e2e/CLAUDE.md` sentence on shard-launcher databases leaves out the Fatigue script | architecture-reviewer | accept | The `e2e/CLAUDE.md` Artifacts row also updates that sentence: the Fatigue script accepts `shard-N/database.e2e.db` through `volume_database()` |
| TC-3. Clean up `TZ` correctly in the POSIX `finally`; say how the browser red-before is recorded | test-strategist | accept | The `finally` deletes `TZ` if it was unset before the test, rather than setting it to `""`, then calls `tzset()`. The browser red-before is recorded as a failure on the Logged-control visibility assertion, together with the fixture script's printed stored value. Owner decision recorded: keep (i) the non-UTC route regression on the ubuntu CI job and (ii) the local browser red-before and green-after evidence |
| TC-4. The mutation fail lists are imprecise; split m4 | test-strategist | accept | m1 fails the second row of each DST pair, not "the DST rows". The m2 and m3 fail lists are labelled "at least" and extended with the reviewer's cases. m4 runs as two mutations: m4a, the loader is not given `tz`, fails the −05:00 This-week builder case; m4b, the logged dates are not converted with `tz`, fails the −05:00 Most recent session builder case |
| TC-5. The comment edit to `e2e/scripts/seed_backup_acceptance_rows.py` would pull `program-backup.spec.ts` into the gate | test-strategist | accept | The comment edit and its Artifacts row are dropped. The sentence at `:22` stays true, because the new script reaches those checks through `volume_database()`. This narrows the earlier A4 action to `e2e/CLAUDE.md` only. No `e2e/**` path changes apart from `fatigue.spec.ts` and the new script, so `program-backup.spec.ts` stays out of the gate. `tests/test_volume_fixture_timestamps.py` joins the pytest gate, because it covers the `volume_database()` refusals the new script relies on |

---

## Plan v2

*Re-state the plan reflecting accepted findings. If v2 equals v1, keep this section and write "No changes from v1 — all findings rejected or non-blocking." so the audit trail is explicit.*

Plan v2 stands on its own. Plan v1 above is kept unchanged as the reviewed record. Plan v2 reflects the Gate 0 answers (2026-11-30) and the confirmation-round dispositions.

**Goal**: `/fatigue`, and the Fatigue Context advisory that shares its builder, count each logged row on the host-local calendar day the row was added to the Workout Log (Export to Workout Log or Import from Plan). A row added just after local midnight on Monday then appears in "This week (Mon–Sun)", and a row added late on Sunday stays out, at any host offset. When a row's results were scored does not change its day (Q4).

**Rule.** Reporting day = the host-local calendar date of the instant stored in `workout_log.created_at`. A stored value without an offset is UTC. That contract covers `workout_log.created_at` only; `program_backups.created_at`, for example, is host-local.

**Design — one definition, used at all four places**
1. `utils/_fatigue/period.py`:
   - New `reporting_day(value, tz=None) -> Optional[date]`:
     - A naive `datetime` is a UTC instant; an aware `datetime` is used as given.
     - A `str` with a time goes through `datetime.fromisoformat` (space or `T`, fractional seconds, `Z`/`±HH:MM` honoured) and then the same rule.
     - A bare `YYYY-MM-DD` string or a `date` is returned unchanged. `None`, an empty value or an unparseable value gives `None`, and the row is dropped, as today.
     - Conversion is `instant.astimezone(tz)`, with `tz=None` meaning the host's local zone. A conversion error counts as unparseable; Windows `localtime` rejects pre-1970 instants, and a `tzinfo` may raise.
     - The docstring limits "naive = UTC" to `workout_log.created_at`.
   - New module-level `_utc_now()`, the only clock. The patch target is `utils._fatigue.period._utc_now`, and it is not re-exported.
   - New `local_today(tz=None) -> date` = `_utc_now().astimezone(tz).date()`: the one anchor definition. It looks `_utc_now` up in its own module, so the patch reaches every caller.
   - `compute_period_window(period, today=None, logged_dates=None, tz=None)`:
     - `tz` is added last, so positional three-argument calls keep working.
     - The anchor is `today or local_today(tz)`.
     - `this_session` = `max(reporting_day(v, tz))`.
     - `tz` is for direct callers and unit tests; production code does not pass it.
   - `filter_rows_by_date_window(rows, start, end, date_field="created_at", tz=None)` decides membership by `reporting_day`.
   - `_coerce_date` stays as a thin alias to `reporting_day(value)`. `utils/fatigue.py` re-exports `reporting_day` and `local_today`.
2. `utils/fatigue_data.py::load_logged_exercises_with_muscles(start=None, end=None, tz=None)`:
   - With no bounds it is unchanged and returns every row.
   - With bounds, the SQL fetches the UTC-date superset `[start − 1 day, end + 1 day]`, with the bounds computed in Python. Host-local and UTC dates never differ by more than one day.
   - `filter_rows_by_date_window(..., tz=tz)` then decides, so the loader returns exactly the rows in `[start, end]`. There is no timezone logic in SQL.
3. `utils/fatigue_data.py::build_fatigue_page_context(period, today=None, tz=None)`:
   - It calls `compute_period_window` with only `period`, `today` and `logged_dates`, never `tz`. So `scripts/collect_k62.py`'s three-parameter stand-in (`:234-235`) keeps working, both against the current code and against any archived revision it runs.
   - Most recent session: it converts every stored value with `reporting_day(v, tz)` and passes the resulting `date` objects as `logged_dates`; a `date` passes through unchanged.
   - Anchor:
     - When `today is None and tz is not None`, it sets `today = local_today(tz)`.
     - When both are `None`, it passes `today=None`. K62's `AS_OF` injection then still applies; otherwise the real function's default (`local_today(None)`, the host-local date read through `_utc_now`) is used.
   - It passes `tz` to the loader.
   - It drops its duplicate "defensive belt" filter (`fatigue_data.py:362-368`).
   - `routes/fatigue.py` and `utils/fatigue_context.py` keep calling it with neither argument.
   - One output besides membership changes: for Most recent session, `window_start`/`window_end` become the local date. `templates/fatigue.html` does not render them; `scripts/fatigue_stage4_observer.py:130-131` prints them.

**Existing saved timestamps.** Stored values are reinterpreted when read and never rewritten. A row keeps its bytes. Its day can change only when its UTC date and its host-local date differ:
- East of UTC, rows added between local midnight and the offset hour move one day later. At Jerusalem that is 00:00–02:00 in winter and 00:00–03:00 in summer.
- West of UTC, rows added in the last |offset| hours of the local day move one day earlier.

Rollback is a code revert with no data step. The owner's database has no log rows today.

**Daylight saving.**
- Each row is converted once, from its instant to a local date, at the offset the host OS applies at that instant.
- Local time is never converted back to UTC, so a skipped or repeated hour cannot produce an ambiguous or missing bound.
- Bounds are calendar dates, so a week is seven dates whether its days have 23, 24 or 25 hours.
- The OS-rules limit in assumption (a) affects only rows that are both older than a rule change and within the offset of local midnight.

**Migration notes** (PR description):
- The rule.
- No stored data is rewritten. Only rows within the host's UTC offset of local midnight change day, and rollback is a code revert.
- Session Summary and the Excel export still use the UTC date. Whether they should follow Fatigue is the follow-up [#772](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/772).
- The Fatigue Context advisory follows the same day rule. A muscle's band changes only when a row falls within the UTC offset of local midnight, and the block stays advisory ("This does not change your suggestion.").
- Most recent session means the latest day with logged rows. Its `window_start`/`window_end` are now local dates.

**Scope**
- **In**: design items 1–3, the tests and fixture script below, the doc and comment corrections in Artifacts, and the approved Q2 text in `docs/product/APP_FLOW.md`.
- **Out**: everything under Section 0 "Out of scope". Date consistency for Session Summary and the Excel export is the follow-up [#772](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/772).
- **Not touched**:
  - `scripts/collect_k62.py`, schema, write path, templates, JS, CSS.
  - `tests/conftest.py`, `tests/goldens/fatigue_golden.json`.
  - `e2e/scripts/seed_backup_acceptance_rows.py` and `e2e/scripts/set_volume_fixture_timestamps.py` (imported, not edited).

**Artifacts**
| Path | Change | Notes |
|---|---|---|
| `utils/_fatigue/period.py` | modify | `reporting_day`, `_utc_now`, `local_today`, `tz` on the window and the filter, `_coerce_date` alias; rewrite the prose at `:6-7`, `:23-28`, `:100` and `:199-203` |
| `utils/fatigue.py` | modify | Re-export `reporting_day` and `local_today` (not `_utc_now`) |
| `utils/fatigue_data.py` | modify | Loader superset plus filter; builder per item 3; rewrite the module docstring (`:13-16`) and the loader docstring (`:166-169`) |
| `tests/test_fatigue_reporting_day.py` | new | Unit, loader, builder, K62-compatibility and POSIX default-path cases |
| `tests/test_fatigue_routes.py` | modify | The owner's Sunday/Monday pair through `GET /fatigue` |
| `tests/test_fatigue_context.py` | modify | The same pair with the real builder injected through `partial`, parametrized over `build_fatigue_context` and `build_fatigue_context_batch` |
| `tests/test_fatigue.py`, `tests/test_fatigue_golden.py` | modify | Pin `tz=timezone.utc` on inputs that carry a time. The golden JSON is not regenerated |
| `e2e/scripts/set_fatigue_log_timestamps.py` | new | Sets `created_at` on the log rows a test names and refuses unknown ids. It accepts databases through the imported `volume_database()` (default, run-root, shard-launcher), whose refusal messages carry the Volume label; the owner decided at Gate 1 to keep that shared "Volume fixture" refusal wording. It works out targets in Python from the server host's zone, as a pure function of `now` and `tz`, and prints the stored values |
| `tests/test_fatigue_log_timestamps.py` | new | The three T7 cases |
| `e2e/fatigue.spec.ts` | modify | Two browser tests in the `/fatigue body heatmap` block; reword the comment at `:174` |
| `e2e/CLAUDE.md` | modify | "Database isolation": three fixture scripts, and the new tests refuse under `PW_REUSE_SERVER=1`. The sentence on which scripts accept the shard launcher's `shard-N/database.e2e.db` adds the Fatigue script, which accepts it through `volume_database()` |
| `.claude/rules/testing.md` | modify (in place) | The `fatigue.spec.ts` row's "Fixtures needed" names the fixture script |
| `docs/product/APP_FLOW.md` | modify | The exact Q2 text (approved at Gate 0), in the Fatigue section |
| `docs/test_inventory/` | regenerate | Two new pytest files, edited pytest files and two new e2e cases |

**Effort**: M · **Owner**: the orchestrating session; owner approval at Gates 1 and 2, with separate approval to merge · **Depends on**: none (baseline `b9780747`)

**Tests.** They pass on any host: they inject `tz`/`today` or pin the clock and the zone. Fixed offsets use `datetime.timezone`. The DST case uses a test-local `tzinfo` subclass with base-compatible signatures, so no `tzdata` is needed.

| Level | Case | Expected |
|---|---|---|
| unit | `reporting_day` table at UTC+02:00, UTC−05:00, UTC and UTC+14:00, over a naive `datetime`, a naive string, the `T` separator, fractional seconds, `Z`, an explicit offset, a bare date (kept at UTC−05:00), a `date`, `None` and garbage; plus a `tzinfo` whose `fromutc` raises `OSError` | One row per input and zone; the bare date comes back unchanged; the raising `tzinfo` gives `None` |
| unit | This week, UTC+02:00, today Mon 2026-11-30: `2026-11-29 21:30:00` / `2026-11-29 22:42:23` / `2026-12-06 21:59:59` / `2026-12-06 22:00:00` | out / in / in / out |
| unit | This week, UTC−05:00, same today: `2026-11-30 04:59:59` / `2026-11-30 05:00:00` | out / in |
| unit | Default anchor: `utils._fatigue.period._utc_now` pinned at `2027-03-07 22:30:00` UTC (a Sunday) with `tz` UTC+02:00, and pinned at `2027-03-08 03:00:00` UTC with `tz` UTC−05:00 | At +02:00, `local_today` and the `this_week` anchor give Mon 2027-03-08 (a UTC-date anchor would give Sun 2027-03-07, the previous week). At −05:00 they give Sun 2027-03-07, whereas UTC and +02:00 give Mon 2027-03-08 |
| unit | Most recent session, UTC+02:00: rows at local Sun 23:30 and Mon 00:30 (same UTC date) / rows at local Mon 00:30 and Mon 03:00 (different UTC dates) | Monday's row only / both rows |
| unit | Last 4 weeks, UTC+02:00, today Mon 2026-11-30 (window 3–30 Nov): `2026-11-02 21:59:59` / `2026-11-02 22:00:00` / `2026-11-30 21:59:59` / `2026-11-30 22:00:00` | out / in / in / out |
| unit | DST spring, Jerusalem-style `tzinfo` (+02:00 → +03:00 at 2026-03-27 00:00 UTC; `fromutc` keyed on the UTC instant), today 2026-03-29: `2026-03-29 20:30:00` / `21:30:00` | in / out |
| unit | DST autumn, same `tzinfo` (+03:00 → +02:00 at 2026-10-24 23:00 UTC), today 2026-10-25: `2026-10-25 21:30:00` / `22:30:00` | in / out |
| loader | UTC+02:00, window 30 Nov–6 Dec: `2026-11-29 22:42:23` / `2026-11-29 21:30:00` | returned / fetched by the superset, then filtered out |
| loader | UTC−05:00, window 30 Nov–6 Dec: `2026-12-07 04:59:59` / `2026-12-07 05:00:00` / `2026-11-30 04:59:59` / `2026-11-30 05:00:00` | returned / not / not / returned |
| builder | DB, UTC−05:00, This week, today Mon 30 Nov: `2026-11-30 04:30:00` / `05:30:00` | out / in |
| builder | DB, UTC−05:00, Most recent session: rows `2026-11-30 04:30:00` and `2026-11-29 12:00:00` | Both counted (local Sunday) |
| builder | K62 compatibility. `utils.fatigue_data.compute_period_window` is patched with a strict stand-in `(period, today=None, logged_dates=None)`, with no `*args`/`**kwargs`, that fills a missing `today` from a fixed as-of date. The test calls the builder directly (not through `GET /fatigue`) for every period, with and without `tz`. The as-of date, the pinned clock and the explicit `today` each fall in a different ISO week. The "with `tz`, no `today`" case uses UTC−05:00 with `_utc_now` pinned at `2027-03-08 03:00:00` UTC. Any rows in the no-`tz` Most recent session run sit at midday UTC | No `TypeError`. `window_start`/`window_end` are asserted on every run. With neither `today` nor `tz`, the as-of week. With an explicit `today`, that week. With `tz` and no `today`, the week of local Sun 2027-03-07 (not Mon 2027-03-08, which UTC and +02:00 would give), and the stand-in's as-of does not apply |
| route (POSIX only) | `skipif not hasattr(time, "tzset")`: set `TZ`, call `tzset()`, pin `_utc_now`, `GET /fatigue` with no injection, one DB per stored value. `XST-02`, now `2026-11-29 22:30Z`: `2026-11-29 21:30:00` / `22:42:23`. `XST+05`, now `2026-11-30 12:00Z`: `2026-11-30 04:30:00` / `05:30:00` | No logged data / logged data, for each zone. The `finally` deletes `TZ` if it was unset before the test (never setting it to `""`), or restores the old value, then calls `tzset()`. Runs on the ubuntu CI job; skipped on Windows |
| route | **Sunday stays out** (owner): plan row plus a scored row `2026-11-29 21:30:00`, with `partial(build_fatigue_page_context, today=date(2026,11,30), tz=UTC+02:00)` | "No logged sessions in this period.", `fatigue-no-logged` present, embedded JSON has no `logged` |
| route | **Monday appears** (owner): the same with `2026-11-29 22:42:23` | Logged card has data, `fatigue-no-logged` absent, embedded JSON has `planned` and `logged` for the muscle |
| context | Both pairs through `build_fatigue_context` and `build_fatigue_context_batch` (enabled, source `logged`, period `this_week`, Chest), with `utils.fatigue_context.build_fatigue_page_context` patched with the same `partial` | Monday has a `logged` band; Sunday falls back to "No fatigue tracked for Chest yet." |
| fixture script | `tests/test_fatigue_log_timestamps.py`: conversion as a pure function of `now` and `tz`; command line under `PW_REUSE_SERVER=1`; an unknown log id | +02:00 gives `2026-11-29 22:30:00` / `21:30:00`, and −05:00 gives `2026-11-30 05:30:00` / `04:30:00` (this week's Monday 00:30 / the previous Sunday 23:30). The command line exits 1 with empty stdout and opens no DB. The unknown id is refused and the DB bytes are unchanged |
| browser | Seed through the real routes, then `spawnSync` the fixture script to set the rows to **this host-local Monday 00:30** in UTC; default period | The period select shows `this_week`, the control is visible, and clicking Logged gives "Showing: Logged" with `aria-pressed="true"`. Painted classes agree with the embedded logged channel |
| browser | The same, set to **the previous host-local Sunday 23:30** in UTC | `[data-heatmap-control]` hidden; caption "Showing: Planned" |

Notes for evidence:
- **What each host shows.** The browser cases use no `waitForTimeout`, run on a freshly started server and refuse under `PW_REUSE_SERVER=1`. On a UTC host such as CI they are ordinary boundary cases that pass before and after the fix. East of UTC (this machine) the Monday case fails before the fix; west of UTC the Sunday case would. The pytest UTC−05:00 cases cover the west side. Windows has no `tzset`, so on this host the browser Monday case and the `repro.py` re-run are the evidence for the default path. A run that crosses local Sunday→Monday midnight is rerun.
- **Red-before.** Against `b9780747` the new pytest cases fail structurally, because the new names and parameters do not exist there. The behavioural red-before comes from the browser Monday case on this host and the recorded `repro.py` boundary state. The browser red-before is recorded as a failure on the Logged-control visibility assertion, together with the fixture script's printed stored value, which shows it is neither a refusal nor a seeding failure.
- **Kept by owner decision (Gate 0, 2026-11-30):** (i) the non-UTC route regression (the POSIX row) on the ubuntu CI job; (ii) the local browser red-before and green-after evidence.
- **Gate 2** re-runs `artifacts/issue-765/repro.py` in a real browser and expects both channels and a visible switch in the boundary state.

**Mutation checks** (after the fix; each one reverted, then re-run green)
- **m1** — `reporting_day` returns the UTC date.
  - These fail: the Monday route and context cases, the unit and loader rows whose UTC and local dates differ, the second row of each DST pair, the UTC−05:00 builder cases and the POSIX cases.
  - These stay green: the Sunday route and context cases, and every row whose two dates coincide, including the first row of each DST pair.
- **m2** — the loader's exact UTC bounds are restored. At least these fail:
  - The +02:00 start-edge loader case (`2026-11-29 22:42:23`) and the −05:00 end-edge case (`2026-12-07 04:59:59`).
  - The Monday route case and the Monday context cases.
  - The POSIX `XST-02` `22:42:23` case.
  - The −05:00 Most recent session builder case, because `2026-11-30 04:30:00` is not fetched.
- **m3** — the loader's Python filter is removed. At least these fail:
  - The Sunday route case and the Sunday context case.
  - The loader rows the filter drops: `2026-11-29 21:30:00` at +02:00; `2026-12-07 05:00:00` and `2026-11-30 04:59:59` at −05:00.
  - The −05:00 This-week builder row `2026-11-30 04:30:00`.
  - Both POSIX Sunday cases (`XST-02` `21:30:00`, `XST+05` `04:30:00`).
- **m4** runs as two mutations, and both fail on this host and on CI:
  - **m4a** — the loader is not given `tz`. The −05:00 This-week builder case fails.
  - **m4b** — the logged dates are not converted with `tz`. The −05:00 Most recent session builder case fails.
- **m5** runs as two mutations:
  - **m5a** — the builder passes `tz` to `compute_period_window`. The K62-compatibility case fails with a `TypeError`.
  - **m5b** — the builder bypasses the patched name, either by calling the `period.py` function directly or by computing the anchor itself. The K62-compatibility case fails on its asserted window.

**Sequence**
1. Done: Gate 0 and Gate 1 approved 2026-11-30.
2. Write the tests, the fixture script and its pytest. Record the browser Monday red-before on this host against `b9780747`: a failure on the Logged-control visibility assertion, with the script's printed stored value.
3. Implement design items 1–3, then pin `tz=timezone.utc` in the existing unit and golden inputs. Confirm the golden JSON is unchanged.
4. Make the doc and comment edits from Artifacts, including the approved Q2 text in `APP_FLOW.md`.
5. Run:
   - The confirmed pytest list.
   - Mutations m1, m2, m3, m4a, m4b, m5a and m5b.
   - `e2e/fatigue.spec.ts` on a fresh server.
   - `npx tsc --noEmit` and the pyright baseline diff.
   - Regenerate `docs/test_inventory/` and run `--check`.
6. Run the reviewers and re-run `repro.py`. Bring the uncommitted work to Gate 2; commit only after Gate 2; the PR merges only on a separate owner approval naming it.

**Confirmed gates**
- pytest:
  - `tests/test_fatigue_reporting_day.py` (new) and `tests/test_fatigue_log_timestamps.py` (new).
  - `tests/test_fatigue.py`, `tests/test_fatigue_golden.py`, `tests/test_fatigue_routes.py`, `tests/test_fatigue_context.py`, `tests/test_fatigue_heatmap_mapping.py`, `tests/test_fatigue_stage4_observer.py`.
  - `tests/test_progression_plan_routes.py -k fatigue_context`.
  - `tests/test_volume_fixture_timestamps.py`, which covers the `volume_database()` refusals the new script relies on.
- e2e: `e2e/fatigue.spec.ts` (Chromium, fresh server, this host), including the red-before against `b9780747`. Optional, since CI runs them: `fatigue-context.spec.ts`, `fatigue-stage4-smokes.spec.ts`, `summary-pages.spec.ts`. No `e2e/**` path changes apart from `fatigue.spec.ts` and the new script, so `program-backup.spec.ts` is not in the gate.
- Blocking checks:
  - `Test Inventory Drift`: regenerate, then `--check`.
  - Type Check: `npx tsc --noEmit` plus `scripts/pyright_baseline_diff.py`.
- Reviewers: `code-reviewer` + `product-risk-reviewer` (Business-logic row, fatigue touched), then `unslop-reviewer` through `/unslop`. The in-place edits to `.claude/rules/testing.md` and `e2e/CLAUDE.md` take self-review.
- No `/verify-suite` is needed. The E2E spec-list pin, the Vitest identity pins and the configuration-surface count are unaffected, because no spec file, `*.test.js` case or `.claude/**` file is added.

---

## Plan v2 confirmations

The owner asked the architecture reviewer and the test strategist to confirm the revised K62 approach and its coverage. The same two agents were resumed via `SendMessage`: architecture-reviewer `a89009896e840df1c` and test-strategist `ae76d5cb52daf10a8`. At the owner's direction the product-risk review was kept as it was and not re-run. Both returned **CONFIRMED** with non-blocking notes. Their dispositions are under "Confirmation round" in the response matrix, and Plan v2 above applies them.

Each confirmation is pasted unmodified below. Their `PLANNING.md` line numbers refer to the file before the Gate 0 record and these dispositions were added.

### architecture-reviewer confirmation (agent `a89009896e840df1c`)

**CONFIRMED.** The revised K62 approach works for all three modes, and leaving `scripts/collect_k62.py` untouched fully resolves my finding 2. Three small notes remain at the end; none blocks.

1. **All three K62 modes keep working.**
   - **`historical`:** this mode measures the archived CONTROL code, which Plan v2 doesn't change, and the shim at `scripts/collect_k62.py:234-235` is untouched. It behaves exactly as it does today.
   - **`candidate` and `delivered` with the fix:** the builder still finds `compute_period_window` through its own module name (`utils/fatigue_data.py:42`, called at `:349` and `:353`). The shim replaces that name. Plan v2 has the builder pass only `period`, `today` and `logged_dates` (PLANNING.md:610). The shim forwards those three by position, and `tz` is the last parameter (PLANNING.md:598-599), so it binds. Revisions without the fix behave as today.
   - **The `AS_OF` date still applies:** when `tz` is None the builder passes `today=None` (PLANNING.md:614), and neither the builder nor the loader reads the clock.
   - **"Most recent session":** the builder converts dates before the call, and `reporting_day` returns a `date` unchanged.
   - **K62's Fatigue check is unaffected:** the visual seed's log rows are at `2026-04-18 09:00:00` (`e2e/scripts/build_visual_seed.py:50`), outside the 23–29 Nov week on any host. So the "empty logged readings for the default week" check (K62_RUN.md:40) still holds.

2. **Finding 2 is fully resolved.**
   - The script's hash (`launcher_sha256 = digest(SCRIPT)`, `collect_k62.py:311`) and the collector's hash don't change, so `reconcile`'s method check (`:351-352`) passes for receipts taken before and after the merge.
   - Its readiness check (`:355-356`) also holds, for the reason in point 1.

3. **No other caller or stand-in breaks.**
   - `scripts/fatigue_stage4_observer.py:129` passes `today=` only. It prints the window at `:130-131`, and Plan v2 already notes that "Most recent session" now shows a local date (PLANNING.md:618).
   - `e2e/scripts/run_frame_check.py:276-278` uses `partial(today=)`, which still fits.
   - These test stand-ins all still fit, because `utils/fatigue_context.py:293,361` and `routes/fatigue.py:23` still pass `period` only:
     - `tests/test_fatigue_context.py:41` (`_fake(period, today=None)`), `:305` (`_counting_page`) and `:50` (`_raise_page(*args, **kwargs)`)
     - `tests/test_fatigue_routes.py:14`
     - `tests/test_error_page_contract.py:14`
   - The three-argument calls in `tests/test_fatigue.py:684-712` and `tests/test_fatigue_golden.py:377-390` still work.
   - Nothing outside the builder calls or replaces `load_logged_exercises_with_muscles`.
   - `tests/test_fatigue_stage4_observer.py` and `tests/test_progression_plan_routes.py` replace nothing.

4. **Yes, the planned test is sufficient, with two conditions.**
   - The stand-in replaces the exact name the builder uses (`fatigue_data.py:42`). Any `tz=` or fourth argument raises `TypeError`, and running every period with and without `tz` covers every path.
   - **Condition (a):** the stand-in must not take `*args` or `**kwargs`.
   - **Condition (b):** its as-of date must fall in a different week from the pinned `_utc_now`. Otherwise a builder that skips the patched name (calling `period.py` directly, or working out the anchor itself) still passes the "as-of anchors the week" check. Row `:681` doesn't say this.
   - **`local_today` / `_utc_now` design is sound.**
     - `local_today` looks `_utc_now` up in its own module, so patching `utils._fatigue.period._utc_now` reaches both the builder and the default anchor in `compute_period_window`. The builder gets `local_today` through the facade.
     - `_utc_now` is not re-exported.
     - 2027-03-07 is a Sunday, far enough from this week that a wrongly targeted patch can't pass by coincidence.

5. **Findings 3–8 are applied, with one gap.**
   - A3 is at `:654`, A4 at `:657-658`, A5 at `:647` and `:649`, A6 at `:596` and `:672`, A7 at `:652` and `:685`. A8 is fixed: Section 0 line 32 now cites `workout_log_service.py:156`.
   - **Gap:** the `e2e/CLAUDE.md` row (`:658`) updates the script count and the `PW_REUSE_SERVER=1` refusal. It leaves the sentence "The Volume script also accepts the local shard launcher's `shard-N/database.e2e.db`; the Backup script does not." That sentence also needs the Fatigue script added.

**Remaining notes (none blocking)**
- **R1:** in the K62-compatibility row at `:681`, state both conditions from point 4: a strict three-parameter stand-in, and an as-of week different from the pinned clock's week.
- **R2:** add a mutation m5: make the builder pass `tz` to `compute_period_window`, and separately make it skip the patched name. The K62-compatibility case must go red both times. Without m5, nothing proves this guard can fail.
- **R3:** add the Fatigue script to the `e2e/CLAUDE.md` sentence on shard-launcher databases (point 5).

Earlier review: **Blocking.** Plan v1 item 6 forwarded `tz` from the K62 shim, which breaks `historical` mode. Plan v2's approach answers that; my full findings 1–8 are recorded in `PLANNING.md` (lines 267–341).

Relevant files:
- d:\development\Hypertrophy-Toolbox-v3-main\docs\fatigue_reporting_day\PLANNING.md
- d:\development\Hypertrophy-Toolbox-v3-main\scripts\collect_k62.py
- d:\development\Hypertrophy-Toolbox-v3-main\utils\fatigue_data.py
- d:\development\Hypertrophy-Toolbox-v3-main\e2e\CLAUDE.md

### test-strategist confirmation (agent `ae76d5cb52daf10a8`)

**CONFIRMED.** The revised K62 approach works: not editing `scripts/collect_k62.py` and keeping `tz` out of every `compute_period_window` call holds for both current code and archived revisions. Three precisions to the test rows are should-fix, and none is blocking.

1. **K62-compatibility row (PLANNING.md:681).** It catches the break the plan is avoiding. A strict `(period, today=None, logged_dates=None)` stand-in raises `TypeError` if the builder passes `tz` by keyword or by position (the real shim is `scripts/collect_k62.py:234–235`). Running "every period, with and without `tz`" covers a builder that always forwards `tz=None` and one that forwards it only when set. State three conditions in the row so it can't go falsely green:
   - **Strict stand-in, direct call.** The stand-in has no `*args`/`**kwargs`, and the test calls the builder directly. Going through `GET /fatigue` would turn the `TypeError` into a 500 page (`routes/fatigue.py:24–33`).
   - **Three different weeks.** The as-of date, the pinned clock and the explicit `today` must each fall in a different ISO week, and the test asserts `window_start`/`window_end` each time. Then a builder that passes `today=None` alongside `tz` is caught, because the stand-in fills the as-of week.
   - **A zone other than this host's in the "with `tz`, no `today`" case.** At +02:00, a builder calling `local_today()` without `tz` matches this host's date and passes locally. Use −05:00 with the clock at `2027-03-08 03:00Z`: local Sun 07 Mar, against Mon 08 Mar at UTC and at +02:00. The default-anchor row (PLANNING.md:672, +02:00) has the same blind spot, so give it the same −05:00 case.

2. **Dropping `tests/test_k62_diagnostic.py` and skipping `/verify-suite` is correct.**
   - No root `scripts/**` path changes, so the scripts row (QUALITY_GATE.md:54) does not apply. Nothing in `tests/test_k62_diagnostic.py` references the `utils.fatigue*` modules this change edits, so the utils derivation (QUALITY_GATE.md:127) doesn't select it either.
   - `/verify-suite` is only the fallback for an empty union or for `app.py`, `conftest.py` and root configs (QUALITY_GATE.md:131, :134). Here the union is non-empty and none of those files change.

3. **The POSIX row is collected and runs in CI.**
   - The `Python Tests (core)` job runs on `ubuntu-latest` (`.github/workflows/ci.yml:1042`) as `pytest tests/`, ignoring only `test_guard_destructive_command.py` (ci.yml:1100–1101). `pytest.ini:1–3` has no `addopts`, markers or path filters. `time.tzset` exists on Linux, so the `skipif` does not fire.
   - **Parallel runs:** CI runs it serially. Locally the test skips on Windows. Under `-n 8 --dist loadfile` each worker is its own process and the whole file stays on one worker, so changing `TZ` cannot leak into another worker.
   - **One detail for the `finally`:** if `TZ` was unset before the test, delete it rather than setting it to `""`, then call `tzset()`.
   - **Browser rows on this host:** the Monday case stores `this local Monday 00:30` as `<Sunday> 22:30:00` UTC. At `b9780747`, `DATE(created_at)` is the previous Sunday, which `date.today()`'s week always excludes, so the case is red before the fix and green after (apart from a run that crosses midnight).
   - Record the red-before as a failure on the Logged-control visibility assertion, with the script's printed stored value. That shows it isn't a refusal or seeding failure.
   - The Sunday case is green before and after on this host, as line 691 says.

4. **Findings 2–11 were applied correctly** (lines 555–564, 665–701). Remaining imprecisions, none blocking:
   - **m2 and m3 fail lists are incomplete.**
     - m2 (exact UTC bounds) also fails the Monday context cases, POSIX `XST-02 22:42:23`, and the −05:00 Most recent session builder case (`04:30Z` is not fetched).
     - m3 (no loader filter) also fails the −05:00 This-week `04:30` row and both POSIX Sunday cases.
     - Either complete the lists or label them "at least".
   - **m1's "the DST rows" is too broad.** The first row of each DST pair stays green; the "dates coincide" clause on line 698 already says so.
   - **Run m4 as two mutations.** The −05:00 This-week case catches only "loader not given `tz`". The −05:00 Most recent session case catches "dates not converted with `tz`".
   - **No other planned case depends on the host zone or clock** beyond item 1's third condition. One small exception: keep any rows in the K62 test's no-`tz` "Most recent session" run at midday UTC (or have none), so the host zone can't move them.

5. **The Confirmed gates list (lines 711–721) is exact except for one item (should-fix).** `e2e/scripts/seed_backup_acceptance_rows.py` (Artifacts line 657) is an `e2e/**` path. Under the E2E row (QUALITY_GATE.md:53) its gate is "run the spec", and its only user is `e2e/program-backup.spec.ts` (via `e2e/program-backup-acceptance.ts:158`). That spec is missing from the list.
   - The simplest fix is to drop the comment edit. The sentence at `:22` stays true, because the new script reaches those checks through `volume_database()`.
   - The alternative is to add `program-backup.spec.ts` on a fresh server and treat a failure at `:79` as the known flake.
   - Optional, not derived: `tests/test_volume_fixture_timestamps.py`, which covers the `volume_database()` refusals the new script now relies on.

**Remaining findings:** item 1's three conditions and item 5's missing spec, all should-fix. Nothing blocks.

---

## Sign-off

Owner approval of Gate 1, given directly on 2026-11-30 (verbatim):
> I approve Gate 1 for issue #765. I approve Plan v2 and all response-matrix dispositions, including the confirmation round. Keep the shared fixture refusal wording as planned.
>
> Proceed with implementation. Run the agreed tests, mutation checks, and reviewer passes. For Gate 2, bring me the finished diff, the non-UTC route regression results, and the local browser evidence showing the Monday case failing on b9780747 and passing with the fix.
>
> Bring the work back for Gate 2 before committing. Ask for separate approval to merge the PR.

- [x] Gate 0 complete when required by planning size; otherwise marked not applicable.
- [x] Every finding has a disposition.
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed yes/no, the three reviewer IDs, and an evidence-gap line (or `none`).
- [x] Owner approved Plan v2 (Gate 1).
- [x] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate.

---

## See also
- [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) — how to run the council.
- [QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md) — change-type → required tests/reviewers.
- [`.claude/agents/architecture-reviewer.md`](../../.claude/agents/architecture-reviewer.md), [`.claude/agents/test-strategist.md`](../../.claude/agents/test-strategist.md), [`.claude/agents/product-risk-reviewer.md`](../../.claude/agents/product-risk-reviewer.md) — reviewer charters.
