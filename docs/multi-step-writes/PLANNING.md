# Plan Review — Multi-step database writes (#957)

## Section 0 — Requirements Brief

**Raw request** (verbatim)
> handle this item end to end until it get done , use multiple agetns of smaller model while fable is orchistrating all of them: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/957

Issue #957 body (verbatim):
> Part of #950. Follows the fixes for the starter-plan generator and for Clear Plan, Remove Exercise and Import.
>
> **Problem**
>
> `DatabaseHandler.execute_query()` commits after each statement unless told otherwise. A function that makes several related writes can therefore stop halfway. The confirmed cases have their own issues.
>
> A static scan at 952e0786 listed 17 functions with this shape outside schema setup, including the confirmed cases. It shows where to look, not what is wrong. Examples to review:
>
> - deleting a program backup (items, then header)
> - saving an exercise and its isolated muscles
> - saving profile lifts and preferences in a loop
> - strength calibration settings
>
> **Acceptance**
>
> - [ ] Every place is reviewed and recorded as one of: fixed, safe as it is, or partial saving intended, with the reason.
> - [ ] Places that need fixing are fixed with a forced-failure test.
> - [ ] After the review, a check fails when new code adds an unreviewed multi-step save. Approved exceptions are listed by name.
>
> The check comes last, so that it is not switched on before the legitimate exceptions are known.

**Owner's Gate 0 decisions** (verbatim, relayed by the lead on 2026-12-20)

Dialog answers:
- Gate 0: "Approve with changes".
- Profile lifts: "All-or-nothing (Recommended)".
- Snapshot file: "New issue (Recommended)". The lead opened it: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/984
- Checkout: "Scratch copy (Recommended)".

Written changes:
> Approve with the following additional changes:
> 1. Make save_user_profile_preferences atomic alongside reference lifts. Validate the entire payload before writing and add forced-failure rollback tests for both endpoints.
> 2. Update existing E2E coverage that expects partial saving in e2e/profile-review-state.spec.ts, preserving draft recovery, Retry and promotion reconciliation.
> 3. Ensure the regression check detects known committing helpers inside loops and dynamic DROP TABLE statements. Document remaining limitations.
> 4. Reconcile the original 17-function scan with the current audit findings in the tracked review record.
> 5. Use an explicit transaction for the Erase drop phase and verify rollback on a fresh connection.
> All other recommendations and assumptions are accepted. Keep ExerciseManager atomicity fixes, calibration failure tests and function-level named exceptions.
>
> Proceed to the plan council and return with Plan v2 for Gate 1.

Additional instructions:
> Approve the proposed acceptance criteria and assumptions, subject to these amendments:
> 1. Include save_user_profile_preferences in the atomicity fixes alongside reference lifts. Both endpoints must validate the complete payload before writing and roll back the entire batch on database failure. Add forced-failure tests for both.
> 2. Update existing E2E coverage that explicitly expects partially saved reference lifts, including e2e/profile-review-state.spec.ts, while preserving draft recovery, Retry and promotion reconciliation.
> 3. Ensure the regression check demonstrably detects the original unsafe patterns, including writes through known committing helpers inside loops and dynamic DROP TABLE statements. Document its remaining limitations.
> 4. Reconcile the original 17-function scan with the current audit findings in the tracked review record.
> 5. Make the Erase drop phase atomic using an explicit transaction and verify rollback on a fresh connection.
> Accept the remaining recommendations, including making ExerciseManager writes atomic, preserving intended partial-saving behavior, adding calibration failure tests, using named exceptions, and delivering the pytest guard last.
>
> Open a separate issue under #950 for snapshot integrity and the pre-erase failure policy.
>
> Explicitly authorize the one-off isolated scratch copy at artifacts/issue-957-impl from origin/main for #957 only. Leave #967 and the main checkout untouched. Retirement remains an owner action.
>
> Proceed to the plan council and return with Plan v2 for Gate 1.

**Risk tier:** High risk (lead's classification, not changed by the owner). Reason: database integrity and destructive operations. Erase drops every owned table, and a half-finished backup delete makes a later Restore clear the plan and log while inserting nothing. This matches QUALITY_GATE example 9 (#963).

**Problem**
Several functions make related writes that each commit on their own, so a failure part-way leaves the database half-changed. A read-only audit of `origin/main` at `dc03f78c` (`artifacts/issue-957/audit.md`, untracked) reviewed 22 scan candidates plus a manual sweep. Facts from the audit, spot-checked in source by this writer:
- **N1** `delete_backup` (`utils/program_backup.py:782`): the items delete commits before the header delete. If the header delete fails, the backup is still listed but empty, and restoring it wipes plan and log. `program_backup_items` already has `ON DELETE CASCADE` (`:173`).
- **N2** `save_user_profile_lifts` (`routes/user_profile.py:595`): it validates and writes each lift inside the loop. A bad later entry returns 400 while earlier rows are already saved. This is reachable from the normal Profile form.
- **N3** `drop_all_owned_tables` (`utils/schema_registry.py:169`), called by `erase_data`: each `DROP TABLE` commits. A mid-way failure leaves program backups dropped while plan, log and profile remain.
- **N4** `create_startup_backup` (`utils/auto_backup.py:146-164`): a partial snapshot file is left behind when the copy fails. This is a file write, not a multi-step database save. **Moved to #984** with the pre-erase failure policy.
- **S2** `save_user_profile_preferences` (`routes/user_profile.py:632`): the audit called it safe, because a mid-loop rejection needs a hand-written request. **The owner moved it to the fix list** (amendment 1). It has the same shape as N2: unknown tiers are rejected before the loop, but each rep range is validated and written inside it.
- **P1–P3** (`update_log_entry`, `delete_log_entry`, the `save_volume_plan` route): partial saving is intended and documented. They stay as they are. P1 and P2 get tests that make the calibration recompute fail.
- **S1, S3–S7**: safe as they are. S5 (the three `ExerciseManager` saves) has no production caller; the owner chose to make them atomic anyway.
- **Schema setup** runs inside `migration_transaction` or behind a verified pre-upgrade backup. `normalize_and_rebuild_eim` belongs to #967.

**Acceptance criteria**
1. Given the merged PR, when a reader opens the tracked review record, then every audited function has exactly one verdict: fixed, safe as it is, or partial saving intended. Each verdict has a one-line reason and a file reference. Schema setup and the #967 item are recorded with the reason they fall outside the fix list. The record also reconciles the issue's scan: every candidate in a re-run of the audit scanner at `952e0786` has one line saying what became of it — fixed by #954, #956 or #972, removed, or audited here with its verdict. The record says plainly that the issue's original 17 names were not preserved, so the re-run stands in for them.
2. Given a backup with items, when deleting it fails after the first write, then on a fresh connection the backup header and all its items are unchanged. The route returns the same 500 envelope as today. A successful delete still leaves no header and no items.
3. Given a lifts payload, the route validates every entry before the first write. Given a later entry that is out of range, the response is the existing 400 `VALIDATION_ERROR` and no row from that payload is written. Given a database failure on a later lift write, then on a fresh connection no row from that payload persists, and the response is the existing 500 envelope with the message "Failed to save reference lifts". A valid payload saves every row with the same response as today.
4. Given a preferences payload, the same holds for `save_user_profile_preferences`: full validation before the first write, 400 `VALIDATION_ERROR` with nothing written for an invalid later rep range, the whole batch rolled back on a database failure (500 "Failed to save preferences"), and today's response for a valid payload.
5. Given a populated database, when one `DROP TABLE` during Erase is forced to fail with a real SQLite error, then on a fresh connection every owned table and its rows, including `program_backups`, still exist. The schema rebuild does not run and the route returns the existing 500 envelope. The drop phase runs inside one explicit transaction. A successful Erase behaves as today.
6. Given `ExerciseManager.save_exercise` with isolated muscles, when the isolated-muscle write is forced to fail, then the exercise row and its existing mappings are unchanged. `remove_exercise_by_name` gets an equivalent test.
7. Given a scored log edit or delete, when the calibration recompute is forced to raise, then the log change persists and the route reports success. These are test-only changes.
8. Given the updated `e2e/profile-review-state.spec.ts`, no test expects a partially saved reference lift. The spec still covers draft recovery, Retry and promotion reconciliation after a rejected save. Any other spec that expects partial lift saving is updated the same way.
9. Given the fixes in criteria 2–6, the check fails and names the function when a function in the scanned source adds any of these outside `commit=False`: two default-commit writes, one default-commit write in a loop, a call to a known committing helper inside a loop, or a dynamic `DROP TABLE` inside a loop. The check's own tests seed each shape, and they run the check against the pre-fix text of the fixed functions to show that each one is flagged. A function on the named exception list passes. The merged tree passes.
10. Each exception-list entry names one function and gives its reason. An entry that names a missing function, or one that no longer trips the check, fails the check. The check's remaining limitations are documented beside it.
11. No API response shape, schema or computed training number changes. The Profile outcome change (criteria 3 and 4) and the new failure outcomes for Erase (criterion 5) and Backup delete (criterion 2) are reflected in `docs/product/APP_FLOW.md` and in the PR's migration notes. *Amended after council round 1, 2026-12-20 (response matrix row R1): the Erase and Backup delete failure outcomes were added. This widens the documentation only. It adds no code, test or behaviour change. The owner confirms this amendment at Gate 1.*

**Calculation surface**
- `none`. P1 and P2 stay as they are, and criterion 7 adds tests only. No function in `utils/effective_sets.py`, `utils/strength_calibration.py` or the summary modules changes a computed result.

**In scope**
- Fixes and forced-failure tests for N1, N2, S2 (preferences) and N3, and for S5 (`ExerciseManager`).
- The P1/P2 calibration-failure tests.
- The `e2e/profile-review-state.spec.ts` update, and any other spec that expects partial lift saving.
- A tracked review record built from the audit, including the reconciliation with the issue's scan.
- The check and its named exception list, with its documented limitations, delivered last.

**Out of scope / non-goals**
- N4 (the partial startup snapshot file) and whether Erase may proceed without a snapshot: #984.
- The schema rebuild that Erase runs after a successful drop phase. The owner's amendment covers the drop phase only.
- The audit's three "leads outside this issue" (`clear_all_logs` leaving calibration rows, the misleading comments at `strength_calibration.py:706-707`/`:803-804`, and `_trim_exercise_name_whitespace`). These go to the PR's Follow-up disposition.
- `utils/maintenance.py` / `normalize_and_rebuild_eim` (#967, another session).
- Cross-function shapes a static check cannot see: a route that calls several writing services, and a helper that takes `db=` and commits by default. These become documented limitations of the check.

**Assumptions made** (the owner accepted each on 2026-12-20; amended lines are marked)
- ⚠️ The audit's candidate list is complete for `routes/`, `utils/` and `app.py`. `scripts/` was not read. `routes/main.py`, `fatigue.py`, `weekly_summary.py` and `session_summary.py` were checked by search only.
- ⚠️ No failure scenario has been reproduced. Every N1–N3 consequence comes from reading the code.
- ⚠️ Whether a restart repairs a half-finished Erase was not verified. Criterion 5 avoids depending on it.
- ⚠️ The schema rebuild after a successful drop phase in Erase is not part of N3. Only the drops are made atomic.
- ⚠️ *Amended.* The audit read `origin/main` at `dc03f78c`. Main has since moved to `afd7d60a` by one commit, #983: two e2e check files, two page CSS files and one line of `static/js/modules/progression-plan.js`. According to the lead, none of the audited files changed, so the audit holds at `afd7d60a`.
- ⚠️ *Amended.* The issue's "17 functions at 952e0786" were never recorded by name. The lead re-ran the audit scanner at `952e0786` (31 candidates, 19 with direct writes). That re-run is the basis for the reconciliation in criterion 1. Its counting rules may differ from whatever produced 17, so the two lists cannot be matched one to one.
- ⚠️ A source-scanning pytest test counts as an ordinary test, not a change to a required check, under QUALITY_GATE's CI-enforcement rule. The existing required pytest job collects it on Ubuntu. Adding the test updates the test inventory.
- ⚠️ "Scanned source" in criterion 9 means `routes/`, `utils/` and `app.py`, excluding `scripts/` and `tests/`. *Amended:* schema-setup functions are exempted by name, one function per entry (owner: "function-level named exceptions").
- ⚠️ *Confirmed by the owner.* Making N2 all-or-nothing is the intended user outcome, even though today the valid earlier rows are kept. The same applies to preferences.
- ⚠️ *New.* Work happens in the owner-approved scratch copy `artifacts/issue-957-impl`, which was checked out from `origin/main` for #957 only. #967 and the main checkout stay untouched. The owner retires the copy.

**Open questions for the user**
- `none`. Answers recorded on 2026-12-20:
  1. Fix N1, N2 and N3 here, and move N4 to a new issue: **accepted**, and the owner added S2 (preferences). The new issue is #984, opened under #950.
  2. `ExerciseManager` (S5): **(a), make it atomic now.**
  3. The check is a pytest source scan inside the existing required pytest job, with the exception list beside it and the audit as a tracked record: **accepted**.
  4. Calibration-failure tests for P1 and P2: **yes**.
  5. All-or-nothing on Profile lifts: **yes** ("All-or-nothing (Recommended)").
  6. Schema-setup exemption: **by function name**.
  7. The three outside leads go to the PR's Follow-up disposition: **accepted**.

### Section 0 sign-off — GATE 0
- [x] User confirms the acceptance criteria match intent. (2026-12-20, "Approve with changes"; criteria amended above)
- [x] User reviewed the assumptions and corrected or accepted each one. (2026-12-20)
- [x] Blocking questions are answered. (2026-12-20)

---

## Plan v1

**Goal**: A save that fails part-way through a backup delete, a Profile lifts or preferences save, the Erase drop phase or an `ExerciseManager` save leaves the database as it was, and a pytest check stops new unreviewed multi-step saves.

**Scope**
- **In**: criteria 1–11 above, delivered as one PR from `fix/957-multi-step-writes` in the scratch copy, with the check in the last commit.
- **Out**: everything under Section 0's "Out of scope". The PR changes no response shape, schema, JavaScript module or computed number.

**Design by item**

- **N1 `delete_backup`.** The two deletes become one transaction: the items delete runs with `commit=False`, and the header delete commits both. If the header delete fails, `execute_query`'s rollback discards the uncommitted items delete. The route and its 404/500 responses do not change.
- **N2 lifts and S2 preferences.** Each route validates the whole payload first and builds the list of rows. It then writes them with one call to a new batch helper in `utils/database.py` (`upsert_user_profile_lifts`, `upsert_user_profile_preferences`). Each helper runs one `executemany` of the existing upsert statement, so a failure on any row rolls back the batch. The single-row helpers stay as they are, because `promote_calibration_to_profile` still calls `upsert_user_profile_lift`. Response bodies and messages stay byte-identical. The client (`user-profile-forms.js:219-224`) treats the 400 `VALIDATION_ERROR` and the 500 "Failed to save reference lifts" as terminal, so no JavaScript change is expected.
- **N3 Erase drop phase.** Python's `sqlite3` runs in legacy transaction mode here and does not open a transaction before DDL, so `commit=False` alone would leave each `DROP TABLE` in autocommit. The plan therefore wraps the drop phase in `plan_action_transaction()`. That helper takes the writer slot with `BEGIN IMMEDIATE`, waits for a busy writer the way Plan actions do, commits once and rolls back on any exception. Inside it, `drop_all_owned_tables(db)` issues each drop with `commit=False`. `run_all_initializers(force_base=True)` runs only after the commit, as today. The snapshot step does not change.
- **S5 `ExerciseManager`.** `save_exercise` and `remove_exercise_by_name` pass `commit=False` on every write except the last. `_sync_isolated_muscles` writes with `commit=False`, and the handler's `__exit__` commits on a clean exit and rolls back on an exception.
- **P1/P2.** Test-only. Make `recompute_calibration_after_log` / `update_calibration_for_exercise` raise, then assert that the log change persists on a fresh connection and the route returns success.
- **Forced-failure mechanism.** The house pattern is a SQLite trigger with `RAISE(ABORT, ...)` on the later statement, then a comparison of rows on a fresh connection. It covers N1 (a `BEFORE DELETE ON program_backups` trigger, which fails on today's code because the items are already committed), N2, S2 and S5.
  - A trigger cannot abort `DROP TABLE`: the implicit delete inside a drop fires no triggers. Erase needs another real failure. The candidates:
    - **(a) Recommended: a foreign-key guard.** A test-only table holds a row that references an owned table mid-way through the drop order, with no `ON DELETE` action (for example `user_selection`, twelfth of sixteen). With `foreign_keys = ON`, SQLite refuses the drop with "FOREIGN KEY constraint failed" after `program_backups` has already been dropped in the same transaction.
    - **(b) `connection.set_authorizer`.** Deny `SQLITE_DROP_TABLE` for one table. This is a real SQLite error, but the test has to hook the handler's connection.
    - **(c) Patch `execute_query`.** Raise `sqlite3.OperationalError` on the Nth drop. This is simple, but the error is simulated.
  - Each test reopens the database on a new connection and compares tables and row counts with the state before the request.
- **Review record.** A new tracked `docs/multi-step-writes/REVIEW_RECORD.md` holds the verdict table from the audit, with S2 moved to "fixed". It adds the reconciliation table: one line per candidate in the `952e0786` re-run, saying fixed by #954/#956/#972, removed, or audited here, with the verdict. It lists the limitation about the 17 names, and the command and revision that reproduce the re-run.
- **The check** (last commit). A new `tests/test_multi_step_write_guard.py` parses every `.py` file under `routes/`, `utils/` and `app.py` with `ast`.
  - **A write** is an `execute_query`/`executemany` call without a literal `commit=False` whose SQL is DML (`INSERT`/`UPDATE`/`DELETE`/`REPLACE`) or `DROP`, or cannot be resolved to a literal (an f-string or a variable). An f-string such as `f"DROP TABLE IF EXISTS {table}"` resolves to its literal prefix and counts as a `DROP`.
  - **A known committing helper** is any scanned function that contains a write. The check derives the set from the source and matches call sites by simple name, one level deep. A call that passes `commit=False` does not count.
  - **A function fails** when it has two write units (its own writes plus calls to committing helpers), or one unit inside a loop or comprehension.
  - **Named exceptions** sit in a dict in the test module, keyed by `"<path>::<qualified name>"`, each with a reason and a pointer to the review record. Schema-setup functions are listed one by one. Stale entries fail the check.
  - **Self-tests** seed each shape as source text: two default-commit writes, a write in a loop, a committing helper called in a loop, and a dynamic `DROP TABLE` in a loop. Each must be flagged, and the `commit=False` variants must pass. The pre-fix bodies of `delete_backup`, `save_user_profile_lifts`, `save_user_profile_preferences` and `drop_all_owned_tables`, copied from `afd7d60a`, must each be flagged.
  - **Limitations** go in the module docstring: cross-function and cross-connection sequences, helpers deeper than one level, writes through `connection.execute`/`cursor.execute`/`.commit()`, SQL built in another module, aliasing or `getattr`, database-plus-file pairs, and `scripts/`.

**Artifacts**
| Path | Change | Notes |
|---|---|---|
| `utils/program_backup.py` | modify | N1: `delete_backup` as one transaction |
| `utils/database.py` | modify | Add the batch helpers `upsert_user_profile_lifts` and `upsert_user_profile_preferences`; single-row helpers unchanged |
| `routes/user_profile.py` | modify | N2/S2: validate the whole payload, then one batch write; responses byte-identical |
| `utils/schema_registry.py` | modify | `drop_all_owned_tables` drops with `commit=False` |
| `app.py` | modify | `erase_data` runs the drop phase inside `plan_action_transaction()` |
| `utils/exercise_manager.py` | modify | S5: `save_exercise`, `remove_exercise_by_name` and `_sync_isolated_muscles` as one transaction each |
| `tests/test_program_backup.py` | modify | N1 forced-failure test (trigger), success path still deletes all |
| `tests/test_user_profile_routes.py` | modify | N2/S2: invalid-later-entry and forced database-failure tests for both endpoints, fresh-connection checks |
| `tests/test_database_user_profile.py` | modify | Batch helper unit tests |
| `tests/test_erase_data_atomicity.py` | new | N3: real drop failure, fresh-connection check of all 16 tables and rows, no rebuild, 500 envelope |
| `tests/test_schema_registry.py`, `tests/test_app_factory.py` | modify if needed | Keep the order and step assertions true with `commit=False` and the transaction wrapper |
| `tests/test_exercise_manager.py` | modify | S5 forced-failure tests |
| `tests/test_workout_log_calibration_route.py` | modify | P1/P2 recompute-raises tests |
| `e2e/profile-review-state.spec.ts` | modify | Lines 649–682: replace the "partially saved Bench" case with one that expects Bench unchanged after the rejected save; keep Retry, draft and promotion reconciliation assertions |
| `e2e/user-profile.spec.ts` | check only | The rejected saves at lines 624–692 appear not to depend on partial saving (read, not run); edit only if a run shows otherwise |
| `docs/product/APP_FLOW.md` | modify | Replace line 751 ("A server validation error can follow writes to earlier rows in the same request.") with the all-or-nothing outcome for lifts and preferences |
| `docs/multi-step-writes/REVIEW_RECORD.md` | new | Tracked verdicts plus the `952e0786` reconciliation |
| `tests/test_multi_step_write_guard.py` | new (last commit) | The check, the named exceptions, the self-tests and the limitations |
| `docs/test_inventory/TEST_INVENTORY.md`, `.json` | regenerate | Test counts move |

**Effort**: M · **Owner**: implementation workers dispatched by the lead (Fable) under the worker model table; this writer does not implement · **Depends on**: #967 not touching the same files (it owns `utils/maintenance.py` only); #984 for N4

**Sequence**
1. **Prepare the input.** In the scratch copy, re-run `artifacts/issue-957/scan_multiwrite.py` at `952e0786` and save it beside `scan_main.json`. The lead's `scan_952e0786.json` exists only in the main checkout's `artifacts/issue-957/`, which this work must not read. A re-run in the copy is reproducible.
2. **N1.** Write the forced-failure test, see it fail on today's code, make the fix, see it pass. Commit.
3. **N2 and S2.** Add the batch helpers and their unit tests. Change both routes to validate first and write once. Add the invalid-later-entry and forced database-failure tests for both endpoints, proved to fail first. Update `APP_FLOW.md` line 751. Commit.
4. **The E2E update.** Change `e2e/profile-review-state.spec.ts` lines 649–682, then run it and `e2e/user-profile.spec.ts`. If a run shows the client needs a change, stop and report it to the lead, because that adds `static/js/**` obligations. Commit.
5. **N3.** Write the Erase forced-failure test with the chosen real failure and fresh-connection checks, and see it fail on today's code. Wrap the drop phase in a transaction, add `commit=False` to the drops and adjust `test_schema_registry.py`/`test_app_factory.py` if needed. Commit.
6. **S5.** Add the `ExerciseManager` forced-failure tests, see them fail, then fix. Commit.
7. **P1/P2.** Add the calibration recompute-raises tests. They should pass on today's code; prove them by temporarily removing the guard. Commit.
8. **The review record.** Write `docs/multi-step-writes/REVIEW_RECORD.md` from the audit and the step 1 re-run. Commit.
9. **The check (last commit).** Add `tests/test_multi_step_write_guard.py` and populate the named exceptions from what the merged tree still flags, cross-checked against the record. Regenerate `docs/test_inventory/` and run the pyright baseline diff.
10. **The gate.** `/verify-and-polish` on the final head: the full `/verify-suite`, then `code-reviewer` and the specialists, then the handover and the PR's Follow-up disposition, including the audit's three outside leads and the Erase-rebuild residual.

**State transitions**

| Start state → event | Expected result | Test |
|---|---|---|
| Backup with items → delete, header delete fails | Today: items gone, header listed, Restore wipes plan and log. After: header and items unchanged on a fresh connection; 500 "Failed to delete backup" | `test_program_backup.py` (new) |
| Backup with items → delete fails → delete again | Second delete removes header and items; 200 | `test_program_backup.py` (new) |
| Missing backup id → delete | Unchanged: 404 `NOT_FOUND` | existing |
| Saved Bench and Squat → lifts payload with valid Bench and out-of-range Squat | Today: Bench saved, 400. After: neither row changes; 400 `VALIDATION_ERROR`; form keeps drafts, Retry shown | `test_user_profile_routes.py` (new), `profile-review-state.spec.ts` (updated) |
| Saved lifts → valid payload, database fails on a later row | No row from the payload persists on a fresh connection; 500 "Failed to save reference lifts"; client treats it as terminal | `test_user_profile_routes.py` (new) |
| Rejected lifts save → promote a lift from that payload | Promotion writes the learned set; the confirmation shows the stored (unchanged) value as Current; Squat draft stays in error with Retry enabled | `profile-review-state.spec.ts` (updated) |
| Rejected lifts save → user corrects → Retry | Whole payload saves; status saved | `profile-review-state.spec.ts` (existing, line 684 test) |
| Lifts save whose response is lost after commit | Unchanged: the whole batch committed; Check saved lifts reads it | `profile-review-state.spec.ts` (existing, line 614 test) |
| Saved preferences → payload with an invalid later rep range | Today: earlier tiers saved, 400. After: no tier changes; 400 `VALIDATION_ERROR` | `test_user_profile_routes.py` (new) |
| Saved preferences → database fails on a later tier | No tier changes on a fresh connection; 500 "Failed to save preferences" | `test_user_profile_routes.py` (new) |
| Populated database → Erase, one drop fails | Today: earlier tables (backups first) dropped, 500, later requests fail until restart. After: all 16 owned tables and rows exist on a fresh connection, no rebuild runs, 500 "Failed to erase data"; the snapshot file still exists (N4 behavior, #984) | `test_erase_data_atomicity.py` (new) |
| Erase failed → Erase again | Second Erase drops, rebuilds and returns 200 as today | `test_erase_data_atomicity.py` (new) |
| Erase while another write holds the writer slot | The drop phase waits up to the busy timeout. If the slot stays busy it fails with nothing dropped and returns 500 | reviewer to decide whether a test is needed |
| Drops commit → rebuild fails | Unchanged and out of scope: tables missing until restart; 500 | Follow-up disposition |
| Exercise with mappings → `save_exercise`, mapping write fails | Today: row updated, mappings deleted. After: row and mappings unchanged; exception raised | `test_exercise_manager.py` (new) |
| Exercise with mappings → `remove_exercise_by_name`, exercise delete fails | Today: mappings gone. After: unchanged | `test_exercise_manager.py` (new) |
| Scored log → edit or delete, recompute raises | Log change persists; route reports success; calibration row unchanged | `test_workout_log_calibration_route.py` (new) |
| New function with an unreviewed multi-step save → pytest | Check fails and names the function | `test_multi_step_write_guard.py` (new) |
| Exception entry whose function was removed or fixed → pytest | Check fails on the stale entry | `test_multi_step_write_guard.py` (new) |

**Expected gates** (draft for `test-strategist`)
- pytest: full suite (DB/schema row: `utils/database.py`, `utils/program_backup.py`). Targeted first: the test files in the artifact table, plus `tests/test_erase_data_guard.py` and `tests/test_backup_execution_contract.py`.
- e2e: `profile-review-state.spec.ts`, `user-profile.spec.ts`, `erase-flow.spec.ts`, `program-backup.spec.ts` (isolated, as in CI), `learned-calibration.spec.ts`. Then the full `/verify-suite`.
- other: regenerate `docs/test_inventory/` (required `Test Inventory Drift`); run `scripts/pyright_baseline_diff.py` (zero net-new); manual backup/restore smoke (DB/schema row); `npm run test:js` only if a JavaScript file changes.
- reviewers at diff time: `code-reviewer` plus `architecture-reviewer` (DB/schema row, QUALITY_GATE example 9). `product-risk-reviewer` is the council's call, because the Profile outcome changes but no computed number does.

**Open choices for the reviewers** (Plan v1's recommendation first)
1. Lifts and preferences write shape: one `executemany` batch helper each, or `commit=False` on the single-row helpers inside an explicit transaction.
2. N1: `commit=False` on the items delete, which works whatever the stored foreign key looks like, or delete only the header and rely on `ON DELETE CASCADE` as `prune_auto_backups` does.
3. Erase transaction: reuse `plan_action_transaction()` despite its Plan-specific name, or issue `BEGIN IMMEDIATE` on the existing handler.
4. Erase forced failure: the foreign-key guard table (a), `set_authorizer` (b), or a patched `execute_query` (c).
5. What the check counts as a write: DML, `DROP` and unresolvable SQL, ignoring idempotent `CREATE ... IF NOT EXISTS` and `ALTER TABLE ... ADD COLUMN`; or every DDL statement, which lengthens the schema-setup exception list.
6. Committing-helper detection: derived from source one level deep; or a transitive closure (noisier, as the audit scan showed); or a hand-kept list (goes stale).
7. Helpers with two mutually exclusive branches (`upsert_user_profile_*`, `set_calibration_settings`): named exceptions, or branch-aware counting.
8. Where the review record lives: a tracked `docs/multi-step-writes/REVIEW_RECORD.md`, or the check module's docstring.
9. One PR with the check last (the lead's recommendation), or a split.
10. Whether the busy-writer Erase case needs its own test.

**Owner decisions Plan v1 needs**: none new. If a reviewer's proposal would change a response, widen scope beyond Section 0, or touch `static/js/**`, it returns to the owner at Gate 1.

---

## Agent provenance

**Date** — `2026-12-20` · **Matrix and Plan v2 writer** — `fresh` · **Round-2 correction writer** — `fresh` · **Round-3 correction writer** — `fresh`

The lead is the primary Claude Code session (Fable) running the council. Every agent below was dispatched with `opus` except the three record-only `product-manager` writers (round 4 record, Gate 1 sign-off record and closeout retention line), which were dispatched with `sonnet`. Every round-2 and round-3 reviewer was a fresh agent.

| Role and work | Model, if known | Agent ID |
|---|---|---|
| `product-manager` — Section 0 | `opus` (dispatched) | `a6ccd502d95c74eca` |
| `product-manager` — Section 0 Gate 0 update and Plan v1 | `opus` (dispatched); self-reported `claude-opus-5-5` | `acea15d63cf7e9f26` |
| `product-manager` — response matrix and Plan v2 (fresh writer) | `opus` (dispatched); self-reported `claude-opus-5-5` | `a4f68ecbbf0564a5f` |
| `architecture-reviewer` — round 1 | `opus` (dispatched) | `a960452f3d0de62f3` |
| `test-strategist` — round 1 | `opus` (dispatched) | `a9a3f0a8c56c30a9a` |
| `product-risk-reviewer` — round 1 | `opus` (dispatched) | `af4170224f00d9f7e` |
| `architecture-reviewer` — round 2 (fresh) | `opus` (dispatched) | `a3815becaf9be2193` |
| `test-strategist` — round 2 (fresh) | `opus` (dispatched) | `ad3a9d3200d9fae05` |
| `product-risk-reviewer` — round 2 (fresh) | `opus` (dispatched) | `a5402d1d34589f237` |
| `product-manager` — round-2 response matrix rows and Plan v2 correction (fresh writer) | `opus` (dispatched); self-reported `claude-opus-5-5` | `a40cda85451341e8b` |
| `architecture-reviewer` — round 3 (fresh) | `opus` (dispatched) | `a5177dc0f771e22ed` |
| `test-strategist` — round 3 (fresh) | `opus` (dispatched) | `a0fb4e9b9ae9bebbb` |
| `product-risk-reviewer` — round 3 (fresh) | `opus` (dispatched) | `a8707d71e595fb3d6` |
| `product-manager` — round-3 response matrix rows and second Plan v2 correction (fresh writer) | `opus` (dispatched); self-reported `claude-opus-5-5` | `a698974de20e63036` |
| `architecture-reviewer` — round 4 (fresh) | `opus` (dispatched) | `a4693d6a8d81beab6` |
| `test-strategist` — round 4 (fresh) | `opus` (dispatched) | `a27097461cdabdfa4` |
| `product-risk-reviewer` — round 4 (fresh) | `opus` (dispatched) | `ae7294a86c7b2e5b0` |
| `product-manager` — round-4 record (fresh writer) | `sonnet` (dispatched) | `aca08ad1765f8f9c1` |
| `product-manager` — Gate 1 sign-off record (fresh) | `sonnet` (dispatched) | `aba4f9ec029d2fce5` |
| `product-manager` — closeout retention line (fresh) | `sonnet` (dispatched) | `not recorded` |

---

## Reviewer findings

Round 1 on Plan v1, 2026-12-20. Each report is copied as returned, from `artifacts/issue-957/council-round1.md` in the scratch copy. All three reviewers read the scratch copy at `afd7d60a`.

### architecture-reviewer

**Verdict: sound with changes**

I found no blocking issues. One finding is should-fix and three are notes.

**1. should-fix: Plan v1 "N3 Erase drop phase" and the `utils/schema_registry.py` row of the artifact table.** After the change, `drop_all_owned_tables` is only atomic if its caller has already opened a transaction, and nothing enforces that.
- Evidence: the drop loop is `utils/schema_registry.py:171-172`, and today's caller is `app.py:179-180`, which passes a plain `with DatabaseHandler() as db:`. Nothing in `utils/` sets `isolation_level` or `autocommit`, so the connection runs in legacy mode. In that mode a `DROP` issued outside an explicit `BEGIN` commits on its own, even with `commit=False`.
- Risk: once the fix lands, the function holds only `commit=False` drops. So the new check (criterion 9) will pass it, because it skips `commit=False` calls. If any later caller passes a plain handler again, Erase is back to the N3 shape: backups dropped, plan, log and profile left. No test or check would catch it, because `tests/test_schema_registry.py:103-129` uses a `MagicMock`.
- Fix: make `drop_all_owned_tables` refuse to run outside a transaction (raise when `not db.connection.in_transaction`). Leave the `with plan_action_transaction() as db: drop_all_owned_tables(db)` call shape in `app.py` unchanged. That keeps the `app_module.drop_all_owned_tables` monkeypatch seam at `tests/test_app_factory.py:511`. It also keeps the order assertion at `tests/test_schema_registry.py:127` true, because a `MagicMock`'s `in_transaction` is truthy.

**2. note: Sequence step 1 is out of date.** The plan says to re-run the scanner because `scan_952e0786.json` exists only in the main checkout. That file is now in the scratch copy at `artifacts/issue-957/scan_952e0786.json`.
- Risk: none if step 1 is run as written. It just repeats work, and the record could cite two different scan files.
- Fix: use the file that is already there, and re-run the scanner only to confirm it produces the same output.

**3. note: shared-state edits are not declared (charter item 8).**
- The plan edits `app.py` (artifact table), and step 10's "handover" probably means `docs/MASTER_HANDOVER.md`. The plan does not name either as a shared-state edit.
- The plan says #967 owns only `utils/maintenance.py`. I did not verify that. The main checkout is on the local branch `fix/967-disable-manual-eim-rebuild` at `61930d23`, and I did not check whether that commit touches `app.py`, `utils/database.py` or `utils/exercise_manager.py`.
- Risk: a merge conflict, or one branch silently overwriting the other.
- Fix: list both files as shared-state edits in Plan v2, and compare against #967's files before opening the PR.

**4. note: things I checked that hold.**
- **Placement:** the batch helpers go in `utils/database.py`, next to the single-row upserts at `:734` and `:758`. Nothing new is re-exported from `utils/__init__.py`; I grepped it and none of these names are there. `routes/` still calls only `utils/`.
- **Responses:** they stay on `success_response()` / `error_response()` (`routes/user_profile.py:622-628`, `:652-658`).
- **Normalization:** no new normalization is needed. `KEY_LIFTS`, `VALID_TIERS` and `VALID_REP_RANGES` already constrain the persisted values.
- **N1 rollback:** if the header delete fails, `execute_query` rolls back itself (`utils/database.py:381-382`, the `commit=True` path).
- **S5 rollback:** if a `commit=False` write fails, the exception reaches `__exit__`, which rolls back (`:541-547`).
- **Erase inside `plan_action_transaction`:** the lock is reentrant, so the drops' own lock calls work inside the wrapper. Its rollback on `BaseException` (`utils/plan_action_transaction.py:40-42`) covers the drops.

**Positions on the open choices**
1. **`executemany` batch helper.** One statement under Python's implicit `BEGIN` rolls back as a whole through `execute_query`'s error path (`utils/database.py:444-445`). The other option, `commit=False` on the single-row helpers, adds caller-side transaction duties.
2. **`commit=False` on the items delete.** It is explicit, and it does not depend on every historical layout having `ON DELETE CASCADE`.
3. **Reuse `plan_action_transaction()`.** A bare `BEGIN IMMEDIATE` does not take the write lock in this code, so each `DROP` would take it separately. That brings back the case the helper's comment at `:21-22` describes: a backup holding the SQLite writer slot while it waits for the lock, which ends in a 30 s stall and a failed write. Keep the name: renaming it would break the monkeypatches in `tests/test_workout_plan_routes.py:21`, `:643` and `:750`.
4. **(a), the foreign-key guard.** It is a real SQLite error and needs no hooks into the handler. I did not run it to confirm the drop fails at statement time rather than at commit.
5. **DML, `DROP` and SQL that cannot be resolved.** `CREATE ... IF NOT EXISTS` is safe to repeat. Counting every DDL statement only lengthens the exception list.
6. **Derive the helper set from source, one level deep.**
7. **Named exceptions.** `upsert_user_profile_*` uses an early `return`, not an `if/else` (`utils/database.py:751-755`), so branch-aware counting would also need return-flow analysis.
8. **The tracked `REVIEW_RECORD.md`.** I did not verify whether a docs index test requires the new file to be registered.
9. **One PR, with the check last.**
10. **No separate busy-writer test.** The helper's busy and timeout behaviour is already tested (`tests/test_workout_plan_routes.py:643`, `:750`), and `erase_data` turns any `Exception` into the 500 response (`app.py:190-192`).

**Not verified:** that a `DROP TABLE` blocked by the foreign key fails at statement time in this Python 3.15 / SQLite build; which files #967 touches; whether the docs folder has an index that the new file must be added to.

### test-strategist

**Verdict: sound with changes**

Nothing blocks, but nine findings need attention. Six are should-fix: each one either reds a required check or lets a test pass without proving anything. The plan's discipline of watching each new test fail before the fix catches most false greens. The ones below it does not catch.

1. **Should-fix: the `tsc` step is missing from "Expected gates".** `tsconfig.json:13` includes `e2e/**/*.ts`. Editing `profile-review-state.spec.ts` therefore puts the blocking `tsc --noEmit` step of the required `Type Check` job in play (QUALITY_GATE.md:231). The plan lists only the pyright diff. **Loss:** a type slip in the spec edit reds a required check that was never run locally.

2. **Should-fix: rollback tests for lifts, preferences and `ExerciseManager` must compare values, not row counts.** `upsert_user_profile_lift` and `_preference` use `ON CONFLICT DO UPDATE` (`utils/database.py:742-749`, `:765-771`). In the "saved lifts, then the database fails on a later row" case, the row count is the same whether or not the batch rolled back. For Erase the plan says "compares tables and row counts" (Plan v1, "Forced-failure mechanism"). **False green:** a count check passes even when earlier rows were overwritten. Compare `weight_kg`/`reps`/`rep_range` on a fresh connection, and send payload values that differ from the stored ones.

3. **Should-fix: pin the drop order in the Erase test.** Option (a) only proves anything while `user_selection` is dropped after `program_backups` (`utils/schema_registry.py:27-44`). **False green:** if the order changes so the guarded table is dropped first, nothing is dropped before the failure, and the test passes on non-atomic code. Assert `OWNED_TABLES_DROP_ORDER.index("program_backups") < index("user_selection")`, and assert the error is the foreign-key failure.

4. **Should-fix: the P1/P2 tests should force a real SQLite failure.** The calibration guards are in `utils/workout_log_service.py:107-114` and `:140-145`. The functions are imported there, so a patch on `utils.strength_calibration` has no effect; patch `utils.workout_log_service.*`. The bigger issue: a monkeypatched `raise` never reaches `execute_query`'s `connection.rollback()` (`utils/database.py:381-382`). **False green:** if someone later adds `commit=False` to the log `UPDATE`/`DELETE` (the pattern this PR spreads), a real failure in the calibration write rolls back the user's log edit, and the monkeypatch test stays green. Use a `RAISE(ABORT)` trigger on `learned_strength_calibrations` with calibration enabled. With a monkeypatch, "calibration row unchanged" is also trivially true. The existing seam idiom is in `tests/test_workout_log_routes.py:484-509`.

5. **Should-fix: two gaps in the check's write classifier.**
   - `execute_query` resolves `WITH … DELETE` to its main verb (`utils/database.py:335-338`). If the AST check classifies SQL by its first word, a CTE write is invisible to it. **False green:** an unreviewed multi-step save that uses a CTE passes the check. Reuse `_statement_operation`, and add self-tests for CTE writes and SQL with leading whitespace.
   - Exception keys `"<path>::<qualname>"` must use `as_posix()`. Otherwise keys written on Windows do not match on the Ubuntu pytest job, and the stale-entry rule reds one platform.
   - The scan must recurse, because `utils/_fatigue/` and `utils/_profile_estimator/` exist.

6. **Should-fix: document a limitation of the check.** For DDL, `commit=False` does not open a transaction (Plan v1's own N3 point). The check accepts `drop_all_owned_tables` even if the `plan_action_transaction()` wrapper is later removed. The Erase test covers N3 itself, but this belongs in the documented limitations.

7. **Note: Erase reuses a helper whose busy-writer tests live elsewhere.** Those tests are in `tests/test_workout_plan_routes.py:582-844`; add that file to the targeted run. Separately, `tests/test_schema_registry.py:127` reads only `call.args[0]`, so nothing at unit level pins `commit=False`; add a kwargs assertion.

8. **Note: the main proof of the Profile outcome change does not run in CI.** `profile-review-state.spec.ts` and `measurement-units.spec.ts` are in `$ExcludedSpecs` (`scripts/run-playwright-shards.ps1:152-161`). Only `npm run test:e2e` runs them locally. Record that local run as evidence.
   - Keep both loop variants at `e2e/profile-review-state.spec.ts:649` and only retitle and re-assert "partially saved Bench". Removing it changes the per-spec count (24) and drops the only valid-earlier, invalid-later browser case.
   - The plan's targeted list omits `measurement-units.spec.ts`, which posts lifts; add it.

9. **Note: two smaller plan details.**
   - `create_startup_backup()` returns `None` under `TESTING=1` (`utils/auto_backup.py:102`). The Erase row's "snapshot file still exists" cannot be asserted unless the test monkeypatches it, as `tests/test_app_factory.py:497-510` does.
   - Sequence step 1 is stale: `artifacts/issue-957/scan_952e0786.json` is now in the copy. The review record should say whether it used that file or a re-run.

**Required gates (QUALITY_GATE: High risk, DB/schema row)**
- **pytest:** full suite, run through `/verify-suite`. Targeted first:
  - Backup: `test_program_backup.py`, `test_program_backup_execution_fields.py`, `test_backup_execution_contract.py`
  - Profile: `test_user_profile_routes.py`, `test_database_user_profile.py`
  - Erase and schema: `test_app_factory.py`, `test_erase_data_guard.py`, `test_schema_registry.py`, `test_auto_backup.py`, `test_runtime_init.py`, plus the Erase callers `test_volume_progress.py`, `test_measurement_units.py`, `test_week_start.py`
  - `ExerciseManager` and the transaction helper: `test_exercise_manager.py`, `test_catalog_upgrade.py`, `test_workout_plan_routes.py`
  - Calibration: `test_workout_log_routes.py`, `test_workout_log_calibration_route.py`
  - New: `test_erase_data_atomicity.py`, `test_multi_step_write_guard.py`
- **Vitest:** `npm run test:js`, part of `/verify-suite` and a required check.
- **E2E:** `npm run test:e2e`, which runs the excluded specs too. Targeted first: `profile-review-state`, `user-profile`, `measurement-units`, `erase-flow`, `learned-calibration`, and `program-backup` alone.
  - Known red: `program-backup.spec.ts`, test "can create a backup from the dedicated page". If it fails, record the failure and an isolated rerun.
- **Other:** manual backup/restore smoke; `npx tsc --noEmit`; `scripts/pyright_baseline_diff.py` zero net-new (`tests/` is in scope, and AST attribute access often produces diagnostics); regenerate `docs/test_inventory/`.
- **Reviewers:** `code-reviewer` and `architecture-reviewer`. `product-risk-reviewer` is not required by the tier mapping, because no computed number changes.

**Conftest and fixture work:** none. Each test gets its own temporary database (`tests/conftest.py:218-265`), so test-only triggers and the foreign-key guard table cannot leak. Create them in the test's database, never in `schema_template`. There is no new table and no new blueprint.

**Positions on the open choices**
1. `executemany` batch helper: agree.
2. `commit=False` on the items delete: agree. The trigger test fails first on today's code.
3. Reuse `plan_action_transaction()`: agree from a test standpoint, since its busy behavior is already tested. The name is architecture's call.
4. Erase forced failure: (a), with the order assertion from finding 3. (c) only simulates the error.
5. DML, `DROP` and unresolvable SQL: agree, with CTE handling (finding 5).
6. Helpers derived from source one level deep: agree. Seed the helper-in-a-loop self-test across modules.
7. Named exceptions: they need less untested logic than branch-aware counting, and the stale-entry rule keeps them honest.
8. Tracked `REVIEW_RECORD.md`: agree.
9. One PR with the check last: agree.
10. Busy-writer Erase test: a cheap test is worth adding but not blocking. The case fails closed with nothing dropped, so no data is lost.

### product-risk-reviewer

**Verdict: sound with changes**

Neither finding is blocking: there is no calculation change, no non-goal violation and no conflict with a parked workstream.

1. **should-fix — Criterion 11 limits the migration notes to Profile, but Backup and Erase also change what a user sees after a failure.**
   - Plan lines: 88 (criterion 11) and the Artifacts row for `APP_FLOW.md` (line 184). Only Profile line 751 is named.
   - Evidence: `docs/product/APP_FLOW.md:284-292` lists the three Erase steps and says nothing about failure. `docs/product/APP_FLOW.md:844` (Backup Delete) says the same.
   - Invariant at risk: the CLAUDE.md §1 refactor rule requires migration notes for any change to backup behaviour.
   - What the user loses without it: after the fix, a failed Erase drop phase leaves every table and row in place, and a failed backup delete leaves the backup whole. Neither the docs nor the PR would say so. Someone shown "The app could not confirm whether your data was erased…" (`static/js/welcome.js:14`) who checks APP_FLOW would still think the data could be half-erased.
   - Fix: extend criterion 11 to cover the Erase and Backup delete failure outcomes. Add a sentence under "The erase contract": a failure during step 2 leaves all data in place, and a failure in step 3 can still leave tables missing.

2. **note — The client checks the saved-lifts reply row by row, in payload order. "Byte-identical" has to keep that order.**
   - Plan line: 147 (the batch helper) and criterion 3.
   - Evidence: `static/js/modules/user-profile-forms.js:226-233`. `acknowledgedLiftSave` requires `response.data.length === payload.length` and compares `payload[index]` to each returned row.
   - Risk if the route builds its reply from anything other than the validated list in request order (a dict, deduplication, rows read back from the database): a successful save would not count as acknowledged. Retry and promotion would then pause for lifts that did save.
   - Fix: build `saved_entries` from the validated list in request order. Add one route test with two entries that checks the reply order.

3. **note — The calibration tests (P1/P2) will fix a stale learned calibration in place as the expected outcome.**
   - Plan lines: 223 (State transitions) and criterion 7.
   - Evidence: `utils/workout_log_service.py:107-114` and `:140-145`. The log write commits and a calibration failure is only logged.
   - This is not resuming the parked calibration work: no number or threshold changes. Promotion is already protected, because `utils/strength_calibration.py:578-586` refuses a missing source log.
   - What the user sees: Workout Controls keeps offering the old learned suggestion for that exercise until its next scored change.
   - Fix: the "partial saving intended" reason for P1/P2 in `REVIEW_RECORD.md` should name that consequence, not just "log preserved".

4. **note — Residual Backup item: backups already left empty by a past failure are not repaired.**
   - Plan line: 79 (criterion 2).
   - Evidence: `utils/program_backup.py:804-807` today. Section 0 says restoring such a backup clears plan and log; I did not verify this in `restore_backup`.
   - Fix: put "existing header-only backups" in the PR's Follow-up disposition next to the Erase-rebuild residual. No scope change.

**Checked and clean:** calculation semantics (no edits in `effective_sets`, the weekly or session summaries, `progression_plan`, `volume_*` or `_fatigue/**`); local-first; terminology (no new copy; the 400 and both 500 messages unchanged and treated as final by the client, `user-profile-forms.js:219-224`); workflows; schema; Profile all-or-nothing (owner's choice; a rejected payload loses no draft because Profile blocks leaving while a group shows an error, `user-profile-forms.js:485-487`; the rewritten E2E case still covers valid Bench with invalid Squat, `e2e/profile-review-state.spec.ts:649-681`).

**Positions on the open choices (product angle only)**
1. Either write shape is fine, as long as the reply keeps request order (finding 2).
2. `commit=False` on the items delete: it does not depend on the foreign-key setting.
3. Either works; `plan_action_transaction` mentions Plan only in a log message (`utils/plan_action_transaction.py:55`).
4. test-strategist's call.
5–7. code-reviewer's lane.
8. The tracked `docs/multi-step-writes/REVIEW_RECORD.md`: the owner asked for a tracked review record.
9. One PR with the check last, as the owner approved.
10. Busy-writer Erase test: not needed for a product reason. The busy timeout is 30 s (`utils/database.py:90`) and the Erase client also waits 30 s (`APP_FLOW.md:301`), so the user already sees "could not confirm" in this case. With the fix, nothing is dropped and that message stays true. Record the expected result in the State transitions row instead of "reviewer to decide".

**Not verified:** that a 500 from Erase reaches the "unknown" message in `welcome.js` (relied on `APP_FLOW.md:302-303`); that restoring an empty backup clears plan and log; whether preferences reach the server one tier at a time or as a full set.

### Facts the lead verified after the reviews

Copied as supplied by the lead.

- Probe on the copy's interpreter (Python 3.15.1, SQLite 3.53.4, in-memory database, `foreign_keys = ON`): a bare `DROP TABLE` leaves `in_transaction` False and survives `rollback()`; inside `BEGIN IMMEDIATE`, dropping a table referenced by a row in a guard table fails at statement time with `IntegrityError: FOREIGN KEY constraint failed`; `rollback()` then restores the table dropped earlier in the transaction together with its rows.
- Restoring a backup whose items are gone clears plan and log and inserts nothing: read in `utils/program_backup.py:680-751` (no refusal applies when the item list is empty).
- #967's staged files in the main checkout on 2026-12-20: `utils/maintenance.py`, `tests/test_maintenance.py`, `utils/CLAUDE.md`, `docs/product/BACKEND_SCHEMA.md`, `docs/test_inventory/TEST_INVENTORY.md` and `.json`. Only the two generated inventory files overlap with this plan; whichever PR merges second regenerates them.

### Round 2 — final check of Plan v2

Round 2 on Plan v2, 2026-12-20. Copied from `artifacts/issue-957/council-round2.md` in the scratch copy. All three reviewers were fresh agents on Opus and read the scratch copy at `afd7d60a`. Each "Row status" line is the lead's summary of the reviewer's table; the findings are the reviewers' own text.

#### architecture-reviewer — round 2

**Verdict: pass with nonblocking notes**

Row status (lead's summary): A1, A2 and A3 carried out; A4 holds. A3 relies on the lead's list of #967's files, which the reviewer did not check.

**New findings**

1. **Nonblocking. Design N1 and Design S5: the shared write lock is released between the `commit=False` statements.**
   - Evidence: `execute_query` releases `_DB_LOCK` after every statement (`utils/database.py:395-399`). After a `commit=False` DELETE or upsert, the connection still holds an open SQLite write transaction. `plan_action_transaction.py:21-22` describes this hazard, and round 1 used it to justify the Erase wrapper.
   - Consequence: if another thread writes between the two statements in `delete_backup`, or during `save_exercise` / `remove_exercise_by_name`, that thread can take the lock and wait up to 30 s on SQLite. It then fails with "database is locked", while the first save stalls for that time.
   - Atomicity still holds: either the commit or the rollback in `__exit__` runs (`utils/database.py:541-547`), so no data is lost. `add_exercise_with_id` already uses this pattern (`utils/exercise_manager.py:105-120`), and S5 has no production caller.
   - If wanted, either use `plan_action_transaction()` for N1 or record the stall in the review record.

2. **Nonblocking. Design S5: two sentences can be read differently.**
   - It says "`commit=False` on every write except the last", and also says `_sync_isolated_muscles` writes with `commit=False`.
   - In `save_exercise` the last writes are inside `_sync_isolated_muscles` (`utils/exercise_manager.py:193`, `:216-225`), so both its DELETE and its `executemany` must pass `commit=False`, and the commit comes from `__exit__`.
   - The rollback path holds whichever reading the implementer takes. The forced-failure test would not catch a leftover committing `executemany` in `_sync`, because that is the final statement.
   - Consequence: none for data. The new check would still pass either form.

3. **No problem, confirmed.** The new check passes the fixed functions: `delete_backup` keeps one committing write; `remove_exercise_by_name` keeps one; the routes make one batch call each, outside any loop; `drop_all_owned_tables` has zero committing writes. T6's limitation and the A1 refusal together cover a removed transaction wrapper.

**Not verified:** #967's file list; whether `erase_data`, `run_all_initializers` or `create_startup_backup` trip the new check and need exception entries; whether the profile routes build the reply in request order today.

#### test-strategist — round 2

**Verdict: BLOCKING on finding 1 only**

Row status (lead's summary): T1, T2, T3, T4, T6, T7, T8, T9a and T9b carried out; T5 partly (see finding 1). Gate list complete under QUALITY_GATE.md. No conftest or fixture work needed.

**New findings**

**1. Blocking: the check's self-tests leave out the pre-fix `ExerciseManager` functions (Plan v2 "The check", Self-tests).** Criterion 9 says to run the check against the pre-fix text of the functions fixed under criteria 2–6, and that includes S5. The plan seeds only `delete_backup`, the two Profile saves and `drop_all_owned_tables`.
- Evidence: in `utils/exercise_manager.py:186-193`, pre-fix `save_exercise` has one inline write whose SQL is built with `.format()`, so it can't be resolved and counts as a write. It then calls a helper through an attribute, `ExerciseManager._sync_isolated_muscles(...)`.
- The planned helper-in-a-loop self-test may only seed a plain-name call (`helper(...)`). If the call matcher handles only plain-name calls, pre-fix `save_exercise` scores one write unit and passes.
- Consequence: a later "write, then call a committing static method" save goes through the check unflagged, and no self-test reds. That is a false green on a shape the audit actually found.
- Fix: add pre-fix `save_exercise` and `remove_exercise_by_name` to the pre-fix list, and add a `Class.method(...)` helper-call self-test.

**2. Nonblocking: the stale-entry rule has no seeded self-test.** State transitions row "Exception entry whose function was removed or fixed" assigns a test, but the Self-tests bullet doesn't seed a missing-function entry or one that no longer trips the check. On the merged tree that rule never fires, so a no-op version still passes. Add both seeds to the Self-tests list (criterion 10).

**3. Nonblocking: the Erase test should say how it observes the `IntegrityError`.** `erase_data` turns every exception into a 500 (`app.py:190-192`). So "all tables present plus a 500" alone could also come from the A1 refusal firing early. The "Erase again → 200" row would catch most such cases. Still, name the mechanism (`caplog` works, because the logger keeps propagation on), or spy that `DROP TABLE program_backups` ran before the failure.

**4. Nonblocking: the targeted pytest list misses files that name the changed functions.** Searching for `erase_data|drop_all_owned_tables|delete_backup|ExerciseManager|save_exercise` across `tests/` also hits `test_db_migration.py`, `test_historical_startup_upgrade.py`, `test_routine_log_privacy.py`, `test_runtime_paths.py`, `test_utils_package.py`, `test_weekly_summary.py`. The full `/verify-suite` covers them, so nothing is lost. I did not check what each one asserts.

**Not verified:** the per-spec count of 24; whether a docs index test needs `REVIEW_RECORD.md` registered.

#### product-risk-reviewer — round 2

**Verdict: pass with nonblocking notes**

Row status (lead's summary): R1, R2, R3 and R4 carried out. No new calculation, local-first, non-goal, copy or workflow risk. The amended criterion 11 matches what Plan v2 changes.

**Do preferences arrive one tier at a time or as a full set?** As a full set. `preferencesPayload` (`static/js/modules/user-profile-forms.js:31-38`) collects the checked radio of every `.preference-group` into one object, posted to `/api/user_profile/preferences` with `changeImmediate: true` (`:478-483`). The template renders one fieldset per tier (`templates/user_profile.html:439`); each radio's value is a preset key (`:445`).
- No plan claim is wrong. All-or-nothing on a full set means a failed save leaves every tier as it was; Retry resends the whole set.
- The form cannot send an invalid rep range, so the State transitions row "Saved preferences → payload with an invalid later rep range" can only be reached with a hand-written request.
- What a user can actually see change for preferences is the database-failure case: before the fix the tiers written before the failing one stay saved and Workout Controls uses that mix until Retry; after the fix it keeps using the old set.

**Nonblocking notes**

1. **The APP_FLOW wording for preferences (Docs bullet).** Any one sentence replacing line 751 should not suggest that the Rep-Range Preferences form can get a validation error. It cannot: the radios only offer valid values. For preferences, the outcome a user can reach is "a failed save changes no tier." Evidence: `templates/user_profile.html:445` and `user-profile-forms.js:31-38`. Consequence if left vague: the docs describe an error the user can never trigger. No data loss.
2. **Criterion 11 and Plan v2 agree.** The user-visible outcomes that change are: Profile lifts (validation error or database failure); preferences (database failure only); the Erase drop phase; Backup delete. S5 has no production caller and P1/P2 are tests only, so neither needs a user-facing note.

**Not verified:** that `VALID_TIERS` holds exactly the template's three tier keys; that `jsonify` key order leaves the preferences reply byte-identical (the client does not compare that reply); the run-time behaviour when the 30 s busy timeout and the client's 30 s wait run out together (row C10); that a 500 from Erase reaches the "could not confirm" message in `welcome.js`.

### Round 3 — check of the round-2 correction

Round 3 on the corrected Plan v2, 2026-12-20. Copied from `artifacts/issue-957/council-round3.md` in the scratch copy. All three reviewers were fresh agents on Opus and read the scratch copy at `afd7d60a`. Each "Row status" line is the lead's summary; the findings are the reviewers' own text.

#### architecture-reviewer — round 3

**Verdict: BLOCKING on one finding**

Row status (lead's summary): A5 and A6 carried out; T10 and T11 carried out as written, apart from the finding below. `remove_exercise_by_name` having no committing write is sound: `__exit__` commits or rolls back (`utils/database.py:541-547`).

**New finding (blocking):** "The check", the T10 helper-matching rule, together with Sequence 9.
- **Evidence:** `DatabaseHandler.executemany` contains `self.cursor.executemany(query, prepared_sets)` (`utils/database.py:425`). The SQL is a variable and there is no `commit` argument, so under the plan's definition of a write that method becomes a committing helper named `executemany`. With matching by final name, every committing `db.executemany(...)` call then counts twice: once as a write and once as a helper call. That flags code that is correct today:
  - the reorder route at `routes/workout_plan.py:448`
  - `utils/legacy_upgrade.py:412`
  - `utils/maintenance.py:101`
  - both new batch helpers, `upsert_user_profile_lifts` and `upsert_user_profile_preferences` (one committing `executemany` each)
- **Consequence:** Sequence 9 builds the named exceptions from whatever the merged tree still flags. These atomic functions would get entries, which exempts them for good, so a later second write added to them would pass unflagged. The self-tests don't catch this: they only show that helper calls are flagged, never that a single committing primitive call passes.
- **Fix:** Exclude the write primitives (`execute_query`, `executemany`) and `DatabaseHandler`'s own methods from the helper set. Add a self-test showing that a function with one committing `db.executemany(...)` passes.

**Other name clashes:** searched `utils/` and `routes/` for generic method names (`save`, `update`, `remove`, `add` and similar). The only hit is `DatabaseHandler.close` (`database.py:526`), which has no counted write.

**Not verified:** whether the implementer would match `cursor.executemany` as a write (the plan text says to, and the Limitations entry excludes only `cursor.execute`); the check was not run and the affected functions were not counted beyond the calls listed.

#### test-strategist — round 3

**Verdict: pass with nonblocking notes**

Row status (lead's summary): T10, T11, T12 and T13 carried out; no corrected passage lets a test pass without proving its claim. Final-name matching only adds flags and never removes one.

**Nonblocking notes**
1. **The pre-fix seed has to include the helper's body.** On the merged tree, `_sync_isolated_muscles` passes `commit=False`, so it is no longer a committing helper. If the seed copies only `save_exercise`, the self-test reds. That is fail-closed, not a false green, but the plan should say to copy both bodies from `afd7d60a`.
2. **Two attribute forms have no seed.** `module.func(...)` and `self.method(...)` are not seeded. If the matcher reads the attribute name off any attribute call, one seed covers all three forms, but the plan doesn't say it works that way.
3. **No seed checks the passing side of the matcher.** No self-test confirms that a single helper call with no write of its own passes. If the matcher over-counts, the extra flags on the merged tree could be absorbed as named exceptions without anyone noticing. One passing seed would catch that.

**Not verified:** whether any test fixture turns off propagation on the `hypertrophy_toolbox` logger; that a drop blocked by the foreign key fails at statement time (rests on the lead's probe).

#### product-risk-reviewer — round 3

**Verdict: pass with nonblocking notes**

Row status (lead's summary): R5, R6, T10–T13, A5 and A6 carried out. No calculation, non-goal or Section 0 conflict.

**New finding (nonblocking):** **A5: the lock stall is recorded only in REVIEW_RECORD.md.** Backup Delete is the one N1/S5 path a user can reach (S5 has no production caller). If another write starts in the short gap between its two statements, that other write can wait up to 30 s and then fail with "database is locked". Nothing is lost and atomicity still holds. Neither the APP_FLOW Backup Delete wording nor the migration notes mention it. This is a single-user local app, and `add_exercise_with_id` already uses the same pattern, so it does not block. A one-line mention in the PR migration notes would cover it.

**Not verified:** whether the failure message for a database error on the preferences save matches "changes no tier"; the run-time behaviour of the A5 stall.

### Round 4 — final check of the second correction

Round 4 on Plan v2 as corrected after rounds 2 and 3, 2026-12-20. Copied from `artifacts/issue-957/council-round4.md` in the scratch copy. All three reviewers ran on Opus, as fresh agents, on the scratch copy at `afd7d60a`. All three passed it. Under QUALITY_GATE "Review rounds", the nonblocking findings are recorded without editing the reviewed plan.

#### architecture-reviewer — round 4

**Verdict: pass with nonblocking notes**

Rows (lead's summary): A7, T14, T15, T16 and R7 carried out. The reviewer agrees with the plan writer's reading of "flagged in error": the check does not follow branches, so under its own rules the C7 helpers have two write units and correctly stay named exceptions.

**New findings (both nonblocking)**

1. **The plan does not say how the check recognises a handler.** Today's call sites use three receiver names: `db`, `handler` (`utils/database.py:623-777`, `utils/schema_registry.py:73`) and `db_handler` (`utils/workout_plan_service.py:42,45`). All the passing-side seeds use `db.`. If the implementer treats only the name `db` as a handler, every self-test still passes, but `handler.` and `db_handler.` writes stop counting. That case is partly caught: the C7 entries would then no longer trip the check, and the stale-entry rule fails on that. Two fixes are within the plan's rules: define a handler call as any `.execute_query`/`.executemany` call whose receiver is not a `cursor` or `connection` chain, and add one seed that uses a `handler.` receiver.

2. **Sequence 9 contradicts itself.** Its rule is to "confirm that the flagged function really makes a multi-step committing save". At run time the C7 branch helpers never make two commits, so read literally that rule would exclude them. The same step then lists them as exceptions anyway, and Named exceptions settles the meaning, so this is a wording problem only.

**Not verified:** the check was not run; the merged tree's flag set was not confirmed free of other double counts.

#### test-strategist — round 4

**Verdict: pass with nonblocking notes**

Rows (lead's summary): T14, T15, T16, A7 and R7 carried out. The reviewer agrees with the plan writer's reading of "flagged in error".

**Nonblocking notes**

1. **One of the T14 tests can pass without proving the A7 fix.** If the test seeds only a function calling `db.executemany(...)`, there is no `DatabaseHandler` method in the scanned source to count twice. The test then passes whether or not the exclusion exists. The real-tree run does catch a missing exclusion: the reorder route at `routes/workout_plan.py:448` would be flagged, and Sequence 9 forbids exempting it. Fix: add a stub class to that test whose `executemany` method contains a write.
2. **The helper-call test that must pass needs the helper inside the same test source.** If the helper isn't there, the call isn't recognised as a helper call and the test passes trivially. It should also assert that the helper is in the helper set.
3. **The plan never says how a write is told apart by what it is called on.** Writes in the copy are called on three different names: `db.`, `handler.` (`utils/database.py:623-777`, `utils/schema_registry.py:73`) and `db_handler.` (`utils/workout_plan_service.py:42-45`). Checking for those names would silently miss writes on any other name, which is a false green. Confirmed in the copy: the only raw cursor `.executemany(` call is `utils/database.py:425`, which is inside `DatabaseHandler` and no longer scanned; raw `connection.execute` calls use a different method name, so they are never counted. Suggested line: count any attribute call whose last name is `execute_query` or `executemany`, whatever it is called on. Add one test case that writes through `handler.`.

**Not verified:** the check was not run; not every multi-line write call was confirmed caught by the search used.

#### product-risk-reviewer — round 4

**Verdict: pass**

Rows (lead's summary): R7, A7, T14, T15 and T16 carried out. No new findings: A7 and T14–T16 change only the test-only check; R7 adds one line to the PR text and changes no behaviour or APP_FLOW wording.

**Not verified:** the full Section 0 text beyond the R7 passage; the run-time behaviour of the lock stall; that the A7 helper exclusion matches every scanned call site.

---

## Response matrix

Every finding gets a row. Dispositions are the lead's proposals; the owner confirms them at Gate 1. No finding is deferred. Rows T10–T13, A5, A6, R5 and R6 come from round 2, and rows A7, T14, T15, T16 and R7 come from round 3; each is marked as such. Round-4 rows (A8/T19, A9, T17, T18) are implementation notes recorded without editing Plan v2, under QUALITY_GATE "Review rounds".

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| **A1** `drop_all_owned_tables` is atomic only if the caller opened a transaction; nothing enforces it | architecture-reviewer | accept | The function raises when `db.connection.in_transaction` is false, before any drop. A test covers the refusal. The `app.py` call shape stays as Plan v1. Plan v2: Design N3, Sequence 5, State transitions |
| **A2** Sequence step 1 is stale: `scan_952e0786.json` is already in the copy | architecture-reviewer | accept | Use the file in the copy. Re-run the scanner only to confirm identical output. The record says which it used. Plan v2: Sequence 1, Review record |
| **A3** Shared-state edits not declared; #967 overlap unverified | architecture-reviewer | accept | Declare `app.py` and any tracked handover edit. Record the #967 file list the lead verified. Regenerate the inventory after rebasing if #967 merges first. Plan v2: Shared-state edits, Sequence 10 |
| **A4** Placement, responses, normalization and rollback paths hold | architecture-reviewer | accept (no change) | None |
| **T1** `tsc --noEmit` missing from the gates | test-strategist | accept | Added to Expected gates and to Sequence 4 |
| **T2** Rollback tests must compare values, not row counts | test-strategist | accept | Every forced-failure test compares full row values on a fresh connection, with payload values that differ from the stored ones. Plan v2: Forced-failure mechanism |
| **T3** Pin the drop order and the error in the Erase test | test-strategist | accept | The test asserts `OWNED_TABLES_DROP_ORDER.index("program_backups") < index("user_selection")` and that the error is the foreign-key failure. Plan v2: Forced-failure mechanism |
| **T4** P1/P2 need a real SQLite failure, not a monkeypatched raise | test-strategist | accept | `RAISE(ABORT)` trigger on `learned_strength_calibrations` with calibration enabled. Plan v2: Design P1/P2 |
| **T5** Classifier gaps: CTE writes, posix keys, recursive scan | test-strategist | accept | Resolve the main verb as `_statement_operation` does; `as_posix()` keys; recurse into subpackages; a self-test for each. Plan v2: The check |
| **T6** Document that `commit=False` on DDL opens no transaction | test-strategist | accept | Listed in the check's limitations. A1's runtime refusal covers the Erase case. Plan v2: The check |
| **T7** Add the transaction helper's tests to the targeted run; pin `commit=False` at unit level | test-strategist | accept | `test_workout_plan_routes.py` joins the targeted list. `test_schema_registry.py` asserts `commit=False` in the call kwargs. Plan v2: Artifacts, Expected gates |
| **T8** Profile E2E proof is local-only; keep both loop variants; add `measurement-units.spec.ts` | test-strategist | accept | Record the local `npm run test:e2e` run as evidence. Retitle and re-assert the case; keep both loop variants and the per-spec count of 24. Add the spec to the targeted list. Plan v2: Artifacts, Sequence 4, Expected gates |
| **T9a** "Snapshot file still exists" cannot be asserted under `TESTING=1` | test-strategist | accept | The lead allowed either option. Plan v2 drops the assertion from the Erase row: the snapshot step does not change, and N4 belongs to #984. Plan v2: State transitions |
| **T9b** Sequence step 1 is stale; the record should say which scan it used | test-strategist | accept | Same action as A2 |
| **R1** Migration notes and APP_FLOW cover the Profile change only | product-risk-reviewer | accept | Criterion 11 amended in Section 0 (documentation only). APP_FLOW gets the Erase and Backup delete failure outcomes too. Plan v2: Design APP_FLOW, Artifacts, Sequence 2 and 5 |
| **R2** The lifts reply must keep request order | product-risk-reviewer | accept | Build the reply from the validated list in request order. A route test with two entries asserts the order. Plan v2: Design N2/S2, State transitions |
| **R3** The P1/P2 record should name the stale-suggestion consequence | product-risk-reviewer | accept | REVIEW_RECORD wording. Plan v2: Review record, State transitions |
| **R4** Existing header-only backups are not repaired | product-risk-reviewer | accept | A row in the PR's Follow-up disposition. No scope change. Plan v2: Scope Out, Sequence 11, State transitions |
| **C1** Lifts and preferences write shape | all three | accept Plan v1's recommendation | One `executemany` batch helper each |
| **C2** N1 transaction shape | all three | accept Plan v1's recommendation | `commit=False` on the items delete |
| **C3** Erase transaction | all three | accept Plan v1's recommendation | Reuse `plan_action_transaction()` under its current name |
| **C4** Erase forced failure | all three | accept Plan v1's recommendation | (a) The foreign-key guard table |
| **C5** What the check counts as a write | all three | accept Plan v1's recommendation | DML, `DROP` and SQL that cannot be resolved |
| **C6** Committing-helper detection | all three | accept Plan v1's recommendation | Derived from source, one level deep |
| **C7** Helpers with mutually exclusive branches | all three | accept Plan v1's recommendation | Named exceptions |
| **C8** Where the review record lives | all three | accept Plan v1's recommendation | Tracked `docs/multi-step-writes/REVIEW_RECORD.md` |
| **C9** PR shape | all three | accept Plan v1's recommendation | One PR, with the check in the last commit |
| **C10** Busy-writer Erase test. **The reviewers differ; owner decides at Gate 1.** Positions: architecture-reviewer, not needed (the helper's busy and timeout behaviour is tested at `tests/test_workout_plan_routes.py:643`, `:750`, and `erase_data` turns any exception into the 500). test-strategist, a cheap test is worth adding but not blocking (it fails closed with nothing dropped). product-risk-reviewer, not needed for a product reason (both the busy timeout and the client wait are 30 s, so the user already sees "could not confirm", and that message stays true). | all three | reject | No test added. The helper's busy and timeout behaviour is already tested in `tests/test_workout_plan_routes.py`, and the case fails closed with nothing dropped. The State transitions row records the expected result instead of "reviewer to decide". **Flagged for the owner at Gate 1.** |
| **T10** (round 2) Self-tests omit the pre-fix `ExerciseManager` functions; a `Class.method(...)` helper call may go unmatched | test-strategist (blocking) | accept | Add pre-fix `save_exercise` and `remove_exercise_by_name` to the pre-fix list. The call matcher resolves attribute calls (`Class.method(...)`, `module.func(...)`, `self.method(...)`) by their final name. Self-tests seed a helper called by plain name and by attribute, in and out of a loop. Plan v2: The check |
| **T11** (round 2) Stale-entry rule has no seeded self-test | test-strategist | accept | Self-tests seed an exception entry naming a missing function and one naming a function that does not trip the check; each must fail. Plan v2: The check |
| **T12** (round 2) The Erase test does not say how it observes the `IntegrityError` | test-strategist | accept | The test asserts through `caplog` that the logged exception is the foreign-key `IntegrityError`, and confirms on the same connection path that the earlier drops ran before the failure (a spy on the handler's statements). Plan v2: Forced-failure mechanism, Artifacts |
| **T13** (round 2) The targeted pytest list misses six files that name the changed functions | test-strategist | accept | Add the six files to the targeted run. Plan v2: Expected gates |
| **A5** (round 2) `_DB_LOCK` is released between `commit=False` statements in N1 and S5; a concurrent writer can stall up to 30 s and fail | architecture-reviewer | accept as recorded limitation | No design change. Atomicity holds and no data is lost; the pattern already exists in `add_exercise_with_id`. The review record states the stall for N1 and S5. Plan v2: Review record, Artifacts |
| **A6** (round 2) Design S5 wording is ambiguous | architecture-reviewer | accept | State it exactly: in `save_exercise` every write, including both writes inside `_sync_isolated_muscles`, passes `commit=False` and `__exit__` commits; say the same explicitly for `remove_exercise_by_name`. Plan v2: Design S5, Artifacts |
| **R5** (round 2) APP_FLOW wording must not imply a validation error on the preferences form | product-risk-reviewer | accept | The Profile sentence separates lifts (a validation error or a database failure saves nothing) from preferences (a failed save changes no tier). Plan v2: Docs |
| **R6** (round 2) Preferences arrive as a full set; the invalid-later-tier row needs a hand-written request | product-risk-reviewer | accept (record) | Note it on that State transitions row; the test stays, as a route-level case. Plan v2: State transitions |
| **A7** (round 3) The helper set includes `DatabaseHandler`'s own write primitives, so every committing `db.executemany(...)` counts twice and correct code is flagged, then exempted for good | architecture-reviewer (blocking) | accept | The check does not scan the body of the `DatabaseHandler` class, and the helper set never contains `execute_query`, `executemany` or any `DatabaseHandler` method. A write is a call to `.execute_query(...)` or `.executemany(...)` on a handler; calls on a raw cursor or connection are not counted and stay a documented limitation. Sequence 9 adds a rule: before an exception entry is written, the implementer confirms the flagged function really makes a multi-step committing save; a function flagged in error is a defect in the check, never an exception entry. Plan v2: The check (Scope, A write, A known committing helper, Named exceptions, Limitations), Sequence 9 |
| **T14** (round 3) No seed checks the passing side | test-strategist; architecture-reviewer (A7 fix) | accept | Self-tests that must pass: one committing `db.executemany(...)`; one committing `db.execute_query(...)`; a single helper call with no write of its own. Plan v2: The check (Self-tests), Artifacts |
| **T15** (round 3) The pre-fix `save_exercise` seed must include the pre-fix `_sync_isolated_muscles` body | test-strategist | accept | The pre-fix seeds copy every function body they depend on from `afd7d60a`. Plan v2: The check (Self-tests) |
| **T16** (round 3) `module.func(...)` and `self.method(...)` have no seed | test-strategist | accept | The matcher reads the final attribute name of any attribute call; seeds cover `Class.method`, `module.func` and `self.method`. Plan v2: The check (A known committing helper, Self-tests), Artifacts |
| **R7** (round 3) The backup-delete stall appears only in the review record | product-risk-reviewer | accept | One line in the PR migration notes. Plan v2: Docs, Sequence 11 |
| **A8 / T19** (round 4) How the check recognises a handler call is not stated | architecture-reviewer, test-strategist | accept — implementation note | The implementer handoff states: count every attribute call whose final name is `execute_query` or `executemany`, on any receiver, except a receiver chain ending in `cursor` or `connection`; add a self-test that writes through `handler.` |
| **A9** (round 4) Sequence 9's "really makes a multi-step committing save" reads against the C7 entries | architecture-reviewer | accept — implementation note | The Named exceptions definition governs: "flagged in error" means the check counted something that is not a write unit under its own rules. The handoff says so |
| **T17** (round 4) The passing `db.executemany(...)` self-test does not prove the A7 exclusion on its own | test-strategist | accept — implementation note | The seed includes a stub handler class whose `executemany` contains a write |
| **T18** (round 4) The passing helper-call self-test needs the helper in the same seed | test-strategist | accept — implementation note | The seed includes the helper and asserts it is in the helper set |

---

## Plan v2 — as corrected after council round 2 and again after round 3 (2026-12-20)

Plan v2 replaces Plan v1 and can be read on its own. Matrix row IDs in brackets show where a finding changed the plan. This is Plan v2 as corrected after round 2 and again after round 3, both on 2026-12-20. Each passage the first correction changed is marked `[round 2: <row>]`, and each passage the second correction changed is marked `[round 3: <row>]`. There is no Plan v3.

**Goal**: A save that fails part-way through a backup delete, a Profile lifts or preferences save, the Erase drop phase or an `ExerciseManager` save leaves the database as it was, and a pytest check stops new unreviewed multi-step saves.

**Scope**
- **In**: Section 0 criteria 1–11, with criterion 11 as amended after council round 1 [R1]. One PR from `fix/957-multi-step-writes` in the scratch copy `artifacts/issue-957-impl`, with the check in the last commit [C9].
- **Out**:
  - N4, the partial startup snapshot file, and whether Erase may proceed without a snapshot: #984.
  - The schema rebuild that Erase runs after a successful drop phase.
  - `utils/maintenance.py` / `normalize_and_rebuild_eim`: #967.
  - The audit's three outside leads (`clear_all_logs` leaving calibration rows, the comments at `strength_calibration.py:706-707`/`:803-804`, `_trim_exercise_name_whitespace`): the PR's Follow-up disposition.
  - Repairing backups already left header-only by a past failure: the PR's Follow-up disposition [R4].
  - Cross-function shapes a static check cannot see: documented limitations of the check.
  - The PR changes no response shape, schema, JavaScript module or computed number.

**Settled design choices** (open choices 1–10 in Plan v1)

| # | Settled choice | Row |
|---|---|---|
| 1 | One `executemany` batch helper each for lifts and preferences | C1 |
| 2 | N1: `commit=False` on the items delete; the header delete commits both | C2 |
| 3 | Erase: reuse `plan_action_transaction()` under its current name | C3 |
| 4 | Erase forced failure: the foreign-key guard table | C4 |
| 5 | The check counts DML, `DROP` and SQL that cannot be resolved; idempotent `CREATE ... IF NOT EXISTS` and `ALTER TABLE ... ADD COLUMN` are ignored | C5 |
| 6 | Committing helpers derived from source, one level deep | C6 |
| 7 | Helpers with mutually exclusive branches become named exceptions | C7 |
| 8 | Tracked `docs/multi-step-writes/REVIEW_RECORD.md` | C8 |
| 9 | One PR, check in the last commit | C9 |
| 10 | **Rejected: a separate busy-writer Erase test.** Reason: the helper's busy and timeout behaviour is already tested in `tests/test_workout_plan_routes.py`, and the case fails closed with nothing dropped. The expected result is recorded in State transitions instead. The reviewers differ, so the owner confirms at Gate 1 | C10 |

**Design by item**

- **N1 `delete_backup`** (`utils/program_backup.py`). The items delete runs with `commit=False`, and the header delete commits both [C2]. If the header delete fails, `execute_query` rolls back on its `commit=True` path (`utils/database.py:381-382`) and discards the uncommitted items delete. This works whatever the stored foreign key looks like. The route and its 404/500 responses do not change.
- **N2 lifts and S2 preferences** (`routes/user_profile.py`, `utils/database.py`).
  - Each route validates the whole payload before the first write and builds an ordered list of validated rows.
  - It writes them with one call to a new batch helper, `upsert_user_profile_lifts` or `upsert_user_profile_preferences`, placed beside the single-row upserts in `utils/database.py` [C1]. Each runs one `executemany` of the existing upsert statement, so a failure on any row rolls back the batch. Nothing new is re-exported from `utils/__init__.py`.
  - The single-row helpers stay as they are, because `promote_calibration_to_profile` still calls `upsert_user_profile_lift`.
  - The lifts reply (`saved_entries`) is built from the validated list in request order: not from a dict, not deduplicated, not read back from the database [R2]. The client's `acknowledgedLiftSave` (`static/js/modules/user-profile-forms.js:226-233`) compares the reply to the payload row by row.
  - Response bodies and messages stay byte-identical. The client treats the 400 `VALIDATION_ERROR` and the 500 messages as terminal (`user-profile-forms.js:219-224`), so no JavaScript change is expected. If one turns out to be needed, stop and return to the owner, because it adds `static/js/**` obligations.
- **N3 Erase drop phase** (`app.py`, `utils/schema_registry.py`).
  - `erase_data` runs `with plan_action_transaction() as db: drop_all_owned_tables(db)` [C3]. The helper takes the write lock and the writer slot with `BEGIN IMMEDIATE`, waits for a busy writer the way Plan actions do, commits once and rolls back on any exception. Its name stays, because tests monkeypatch it (`tests/test_workout_plan_routes.py:21`, `:643`, `:750`).
  - `drop_all_owned_tables` issues each drop with `commit=False`. Before the first drop it raises (for example `RuntimeError` naming the function) when `not db.connection.in_transaction`, so a future caller that passes a plain handler cannot drop tables one by one [A1]. The `app_module.drop_all_owned_tables` monkeypatch seam at `tests/test_app_factory.py:511` keeps working.
  - Background, verified by the lead's probe on Python 3.15.1 / SQLite 3.53.4: a bare `DROP TABLE` commits on its own and survives `rollback()`; inside `BEGIN IMMEDIATE` a foreign-key-blocked drop fails at statement time, and `rollback()` restores tables dropped earlier together with their rows.
  - `run_all_initializers(force_base=True)` runs only after the commit, as today. The snapshot step does not change.
- **S5 `ExerciseManager`** (`utils/exercise_manager.py`) [round 2: A6]. Both functions already run inside one `with DatabaseHandler() as db:` block.
  - In `save_exercise`, every write passes `commit=False`: the exercise upsert and both writes inside `_sync_isolated_muscles`, its `DELETE` and its `executemany`. No write in the function commits on its own.
  - In `remove_exercise_by_name`, every write passes `commit=False` the same way: the mappings delete and the exercise delete. No write in the function commits on its own.
  - In both, the handler's `__exit__` commits once on a clean exit and rolls back on an exception (`utils/database.py:541-547`).
- **P1/P2 calibration failure** (tests only). Enable calibration, then install a `RAISE(ABORT)` trigger on `learned_strength_calibrations` covering the writes the recompute makes, so the failure is a real SQLite error that goes through `execute_query`'s rollback [T4]. Assert on a fresh connection that the log edit or delete persists with its values, that the route reports success, and that the calibration row's values are unchanged. Follow the seam idiom in `tests/test_workout_log_routes.py:484-509`. Any patch targets `utils.workout_log_service.*`, where the functions are imported, not `utils.strength_calibration`.
- **Forced-failure mechanism.**
  - N1, N2, S2, S5 and P1/P2 use a SQLite trigger with `RAISE(ABORT, ...)` on the later statement. For N1 this is a `BEFORE DELETE ON program_backups` trigger, which fails on today's code because the items are already committed.
  - Every forced-failure test compares full row values on a fresh connection against the state before the request: `weight_kg`/`reps`/`rep_range`, the exercise row and its mappings, backup header and items, log rows. Payloads use values that differ from the stored ones, so an overwrite cannot pass as a rollback [T2].
  - Erase uses a foreign-key guard [C4]. A trigger cannot abort `DROP TABLE`. The test creates a guard table in its own database (never in `schema_template`) holding a row that references a `user_selection` row, with no `ON DELETE` action. With `foreign_keys = ON`, the drop of `user_selection` (twelfth of sixteen) fails after `program_backups` has already been dropped in the same transaction.
  - The Erase test asserts its precondition, `OWNED_TABLES_DROP_ORDER.index("program_backups") < OWNED_TABLES_DROP_ORDER.index("user_selection")`, and that the failure is `sqlite3.IntegrityError` "FOREIGN KEY constraint failed" [T3]. It then checks on a fresh connection that all 16 owned tables exist and that their rows match the pre-request values [T2].
  - How the test observes the failure [round 2: T12]. `erase_data` turns every exception into the 500 (`app.py:190-192`), so a 500 with every table present could also come from the A1 refusal firing before any drop. The test therefore asserts through `caplog` that the logged exception is the foreign-key `sqlite3.IntegrityError`; the app logger keeps propagation on, so `caplog` sees it. A spy on the statements the handler executes confirms, on the same connection path, that the earlier drops, including `DROP TABLE program_backups`, ran before the failure.
  - A separate test calls `drop_all_owned_tables` on a plain `DatabaseHandler` with no open transaction and asserts it raises and drops nothing [A1].
  - `tests/test_schema_registry.py` adds an assertion that each drop call passes `commit=False` in its kwargs [T7].
- **Docs** (`docs/product/APP_FLOW.md`) [R1].
  - Profile: replace line 751 ("A server validation error can follow writes to earlier rows in the same request.") with the all-or-nothing outcome, stated separately for each form [round 2: R5]. Reference lifts: a validation error or a database failure saves nothing from that request. Rep-Range Preferences: a failed save changes no tier. The preferences wording must not suggest a validation error, because the form's radios offer only valid preset values (`templates/user_profile.html:445`, `static/js/modules/user-profile-forms.js:31-38`).
  - The erase contract (lines 284-292): add that a failure during step 2 leaves all data in place, and a failure in step 3 can still leave tables missing.
  - Backup Delete (line 844 and the paragraph after the table): add that a failed delete leaves the backup and all its items in place.
  - The PR's migration notes state the same three outcome changes.
  - The migration notes also carry one line on the Backup Delete lock stall [round 3: R7]: if another write starts in the short gap between the delete's two statements, that write can wait up to 30 s and then fail with "database is locked"; nothing is lost and the delete stays all-or-nothing. The full limitation stays in the review record (row A5).
- **Review record** (`docs/multi-step-writes/REVIEW_RECORD.md`, new, tracked) [C8].
  - The verdict table from the audit, with S2 moved to "fixed". Each verdict has a one-line reason and a file reference. Schema setup and the #967 item are recorded with the reason they fall outside the fix list.
  - The P1/P2 "partial saving intended" reason names the consequence: the log change is kept, and Workout Controls keeps offering the old learned suggestion for that exercise until its next scored change [R3].
  - The reconciliation table: one line per candidate in the `952e0786` scan, saying fixed by #954/#956/#972, removed, or audited here with its verdict. The source is `artifacts/issue-957/scan_952e0786.json`, already in the copy. The record says it used that file, and whether a confirming re-run of `scan_multiwrite.py` at `952e0786` gave identical output [A2, T9b]. It also gives the command and revision that reproduce the scan.
  - It states that the issue's original 17 names were not preserved, so the scan stands in for them.
  - It records a limitation of the N1 and S5 fixes [round 2: A5]. `execute_query` releases the shared write lock `_DB_LOCK` after every statement (`utils/database.py:395-399`), while the connection keeps an open SQLite write transaction after a `commit=False` write. If another thread writes between the statements of `delete_backup`, `save_exercise` or `remove_exercise_by_name`, it can wait up to the 30 s busy timeout and then fail with "database is locked", and the first save stalls for that time. Atomicity still holds and no data is lost: either the commit or the rollback in `__exit__` runs. `add_exercise_with_id` already uses this pattern (`utils/exercise_manager.py:105-120`), and S5 has no production caller. No design change.
  - If a docs index or inventory test requires new docs files to be registered, register this one.
- **The check** (`tests/test_multi_step_write_guard.py`, last commit).
  - **Scope.** Parses every `.py` file under `routes/` and `utils/`, recursively, including `utils/_fatigue/` and `utils/_profile_estimator/`, plus `app.py`, with `ast` [T5]. It does not scan the body of the `DatabaseHandler` class in `utils/database.py`; the module-level functions in that file, such as the upsert helpers, are still scanned [round 3: A7].
  - **A write** is a call to `.execute_query(...)` or `.executemany(...)` on a handler [round 3: A7], without a literal `commit=False`, whose SQL is DML (`INSERT`/`UPDATE`/`DELETE`/`REPLACE`) or `DROP`, or cannot be resolved to a literal [C5]. Calls on a raw cursor or connection (`cursor.execute(...)`, `cursor.executemany(...)`, `connection.execute(...)`, `connection.executemany(...)`) are not counted; they are a documented limitation [round 3: A7]. The SQL is classified by its main verb using the same rule as `_statement_operation` in `utils/database.py` (reuse it), so `WITH … DELETE` counts as a write and leading whitespace does not hide one [T5]. An f-string such as `f"DROP TABLE IF EXISTS {table}"` resolves to its literal prefix and counts as a `DROP`. Idempotent `CREATE ... IF NOT EXISTS` and `ALTER TABLE ... ADD COLUMN` are not writes.
  - **A known committing helper** is any scanned function that contains a write. The set is derived from the source, one level deep [C6]. It never contains `execute_query`, `executemany` or any `DatabaseHandler` method, so a call such as `db.executemany(...)` counts once, as a write, and never also as a helper call [round 3: A7]. Call sites are matched by the called function's final name: a plain-name call (`helper(...)`) resolves to its name, and the matcher reads the final attribute name of any attribute call, so `Class.method(...)`, `module.func(...)` and `self.method(...)` all resolve to the helper's name [round 2: T10] [round 3: T16]. A call that passes `commit=False` does not count.
  - **A function fails** when it has two write units (its own writes plus calls to committing helpers), or one unit inside a loop or comprehension. The failure names the function.
  - **Named exceptions** sit in a dict in the test module, keyed by `"<posix relative path>::<qualified name>"` built with `as_posix()` so keys match on Windows and Ubuntu [T5]. Each entry names one function, gives its reason and points to the review record. Schema-setup functions are listed one by one. Helpers with mutually exclusive branches, such as the single-row `upsert_user_profile_*` and `set_calibration_settings`, are named exceptions [C7]. An entry naming a missing function, or one that no longer trips the check, fails the check.
    - A function flagged in error is a defect in the check, never an exception entry [round 3: A7]. "In error" means the check counted something that is not a write unit under the rules above, as the double count removed by row A7 did. The fix goes in the check. The `upsert_user_profile_*` and `set_calibration_settings` helpers are not flagged in error: the check does not follow branches, so under its rules they have two write units. They stay named exceptions under row C7.
  - **Self-tests** seed each shape as source text: two default-commit writes, a write in a loop, a committing helper called in a loop (with the helper in another module [C6]), a dynamic `DROP TABLE` in a loop, a CTE write, SQL with leading whitespace, and a file in a subpackage [T5]. Each must be flagged, and the `commit=False` variants must pass. A posix-key test confirms key form.
    - Passing side [round 3: T14]: the self-tests seed a function with one committing `db.executemany(...)`, a function with one committing `db.execute_query(...)`, and a function whose only write unit is a single call to a committing helper, with no write of its own. Each must pass.
    - Helper calls [round 2: T10] [round 3: T16]: the self-tests seed a committing helper called by plain name and by each attribute form, `Class.method(...)`, `module.func(...)` and `self.method(...)`, each inside a loop and outside a loop after the caller's own write. Each must be flagged.
    - Stale entries [round 2: T11]: the self-tests seed an exception entry naming a missing function, and one naming a function that does not trip the check. Each must fail the check.
    - Pre-fix bodies: `delete_backup`, `save_user_profile_lifts`, `save_user_profile_preferences`, `drop_all_owned_tables`, `ExerciseManager.save_exercise` and `ExerciseManager.remove_exercise_by_name` [round 2: T10], copied from `afd7d60a`, must each be flagged. Pre-fix `save_exercise` has one write of its own (SQL built with `.format()`, so unresolvable), and reaches two write units only when its attribute call to `ExerciseManager._sync_isolated_muscles(...)` counts, so it proves the attribute matcher on real code.
    - Each pre-fix seed also copies from `afd7d60a` every function body it depends on [round 3: T15]. For `save_exercise` that is the pre-fix `_sync_isolated_muscles`, whose `DELETE` and `executemany` still commit there. On the merged tree `_sync_isolated_muscles` writes with `commit=False` and is no longer a committing helper, so a seed without it would not reach two write units.
    - The merged tree passes.
  - **Limitations** go in the module docstring: cross-function and cross-connection sequences; helpers deeper than one level; writes through a raw cursor or connection (`cursor.execute`, `cursor.executemany`, `connection.execute`, `connection.executemany`) and explicit `.commit()` calls [round 3: A7]; the body of the `DatabaseHandler` class, which is not scanned [round 3: A7]; SQL built in another module; aliasing or `getattr`; database-plus-file pairs; `scripts/`; and DDL with `commit=False`, which opens no transaction in legacy mode, so the check would accept `drop_all_owned_tables` even if its `plan_action_transaction()` wrapper were removed. That case is covered by A1's runtime refusal and by the Erase test [T6].

**Artifacts**
| Path | Change | Notes |
|---|---|---|
| `utils/program_backup.py` | modify | N1: `delete_backup` as one transaction |
| `utils/database.py` | modify | Batch helpers `upsert_user_profile_lifts` and `upsert_user_profile_preferences` beside the single-row upserts; single-row helpers unchanged |
| `routes/user_profile.py` | modify | N2/S2: validate the whole payload, then one batch write; reply in request order [R2]; responses byte-identical |
| `utils/schema_registry.py` | modify | `drop_all_owned_tables` refuses outside a transaction [A1] and drops with `commit=False` |
| `app.py` | modify (shared state [A3]) | `erase_data` runs the drop phase inside `plan_action_transaction()` |
| `utils/exercise_manager.py` | modify | S5: every write in `save_exercise` (including both writes in `_sync_isolated_muscles`) and in `remove_exercise_by_name` passes `commit=False`; `__exit__` commits [round 2: A6] |
| `tests/test_program_backup.py` | modify | N1 forced-failure test (trigger, values compared [T2]); a retried delete removes all |
| `tests/test_user_profile_routes.py` | modify | N2/S2: invalid-later-entry and forced database-failure tests for both endpoints, fresh-connection value checks [T2]; two-entry reply-order test [R2] |
| `tests/test_database_user_profile.py` | modify | Batch helper unit tests |
| `tests/test_erase_data_atomicity.py` | new | N3: foreign-key guard, drop-order precondition and error assertion [T3], the logged `IntegrityError` through `caplog` and a statement spy showing the earlier drops ran [round 2: T12], fresh-connection value check of all 16 tables [T2], no rebuild, 500 envelope; retry succeeds |
| `tests/test_schema_registry.py` | modify | `commit=False` kwargs assertion [T7]; refusal outside a transaction [A1] |
| `tests/test_app_factory.py` | modify if needed | Keep the step and seam assertions true with the transaction wrapper |
| `tests/test_exercise_manager.py` | modify | S5 forced-failure tests, values compared [T2] |
| `tests/test_workout_log_calibration_route.py` | modify | P1/P2 tests with a real `RAISE(ABORT)` trigger [T4] |
| `e2e/profile-review-state.spec.ts` | modify | Lines 649–682: keep both loop variants; retitle and re-assert the "partially saved Bench" case so it expects Bench unchanged after the rejected save; keep Retry, draft and promotion reconciliation assertions; per-spec count stays 24 [T8] |
| `e2e/user-profile.spec.ts` | check only | Rejected saves at lines 624–692 appear not to depend on partial saving; edit only if a run shows otherwise |
| `e2e/measurement-units.spec.ts` | check only | Posts lifts; run it [T8]; edit only if a run shows otherwise |
| `docs/product/APP_FLOW.md` | modify | Profile line 751, the erase contract and Backup Delete failure outcomes [R1] |
| `docs/multi-step-writes/REVIEW_RECORD.md` | new | Tracked verdicts, P1/P2 consequence [R3], `952e0786` reconciliation stating its source [A2], the N1/S5 lock-stall limitation [round 2: A5] |
| `tests/test_multi_step_write_guard.py` | new (last commit) | The check, named exceptions, self-tests and limitations [T5, T6]; attribute-call matching, helper-call and stale-entry seeds, pre-fix `ExerciseManager` bodies [round 2: T10, T11]; `DatabaseHandler` body not scanned and its methods kept out of the helper set [round 3: A7]; passing-side seeds [round 3: T14]; pre-fix seeds carry the bodies they depend on [round 3: T15]; `module.func` and `self.method` seeds [round 3: T16] |
| `docs/test_inventory/TEST_INVENTORY.md`, `.json` | regenerate (shared state [A3]) | Test counts move; overlaps #967 |
| `docs/MASTER_HANDOVER.md` | modify only if the gate's handover step edits it (shared state [A3]) | — |

**Shared-state edits** [A3]
- `app.py`: one function, `erase_data`.
- `docs/MASTER_HANDOVER.md`: only if the `/verify-and-polish` handover step edits the tracked file.
- `docs/test_inventory/TEST_INVENTORY.md` and `.json`: generated, and also staged by #967. Whichever PR merges second rebases and regenerates them.
- #967's staged files as verified by the lead on 2026-12-20: `utils/maintenance.py`, `tests/test_maintenance.py`, `utils/CLAUDE.md`, `docs/product/BACKEND_SCHEMA.md` and the two inventory files. No other overlap. Compare again against #967's files before opening the PR.

**Effort**: M · **Owner**: implementation workers dispatched by the lead (Fable) under the worker model table; this writer does not implement · **Depends on**: #967 not touching the same files (verified above, except the generated inventory); #984 for N4

**Sequence**
1. **Input.** Use `artifacts/issue-957/scan_952e0786.json`, already in the copy. Re-run `artifacts/issue-957/scan_multiwrite.py` at `952e0786` only to confirm identical output, and note the result for the record [A2, T9b].
2. **N1.** Write the forced-failure test, see it fail on today's code, make the fix, see it pass. Add the Backup Delete failure outcome to `APP_FLOW.md` [R1]. Commit.
3. **N2 and S2.** Add the batch helpers and their unit tests. Change both routes to validate first, write once and reply in request order. Add the invalid-later-entry, forced database-failure (values compared) and reply-order tests for both endpoints, each proved to fail first where it can. Update `APP_FLOW.md` line 751. Commit.
4. **The E2E update.** Change `e2e/profile-review-state.spec.ts` as in the artifact table. Run `npx tsc --noEmit` [T1]. Run `profile-review-state`, `user-profile` and `measurement-units` locally through `npm run test:e2e`; these specs are excluded from the CI shards, so record the local run as evidence [T8]. If a run shows the client needs a change, stop and report it to the lead. Commit.
5. **N3.** Write the Erase forced-failure test (order precondition, foreign-key error, fresh-connection value check) and the refusal test, and see them fail on today's code. Wrap the drop phase in `plan_action_transaction()`, add the in-transaction refusal and `commit=False`, and add the kwargs assertion to `test_schema_registry.py` [A1, T3, T7]. Adjust `test_app_factory.py` if needed. Add the erase-contract sentence to `APP_FLOW.md` [R1]. Commit.
6. **S5.** Add the `ExerciseManager` forced-failure tests, see them fail, then fix. Commit.
7. **P1/P2.** Add the trigger-based calibration-failure tests [T4]. They should pass on today's code; prove each by temporarily removing the guard in `utils/workout_log_service.py` (`:107-114`, `:140-145`) and seeing it fail, then restore the guard. Commit.
8. **The review record.** Write `docs/multi-step-writes/REVIEW_RECORD.md` from the audit and step 1, with the P1/P2 consequence [R3]. Register it if a docs index test requires that. Commit.
9. **The check (last commit).** Add `tests/test_multi_step_write_guard.py` and populate the named exceptions from what the merged tree still flags, cross-checked against the record. Before an exception entry is written, confirm that the flagged function really makes a multi-step committing save. A function flagged in error is a defect in the check: fix the check, never add an exception entry [round 3: A7]. The schema-setup functions and the C7 branch helpers are listed as set out under Named exceptions. Regenerate `docs/test_inventory/` and run `scripts/pyright_baseline_diff.py`.
10. **Shared state.** Compare against #967's files. If #967 has merged, rebase onto `origin/main` and regenerate the inventory [A3].
11. **The gate.** `/verify-and-polish` on the final head: the full `/verify-suite`, then `code-reviewer` and `architecture-reviewer`, then the handover and the PR's Follow-up disposition. The disposition includes the audit's three outside leads, the Erase-rebuild residual and existing header-only backups [R4]. The PR's migration notes cover the Profile, Erase and Backup delete outcome changes [R1], plus one line on the Backup Delete lock stall [round 3: R7].

**State transitions**

| Start state → event | Expected result | Test |
|---|---|---|
| Backup with items → delete, header delete fails | Today: items gone, header listed, Restore wipes plan and log. After: header and every item unchanged by value on a fresh connection; 500 "Failed to delete backup" | `test_program_backup.py` (new) |
| Backup with items → delete fails → delete again | Second delete removes header and items; 200 | `test_program_backup.py` (new) |
| Missing backup id → delete | Unchanged: 404 `NOT_FOUND` | existing |
| Backup already left header-only by a past failure → Restore | Unchanged and out of scope: plan and log cleared, nothing inserted (`utils/program_backup.py:680-751`) [R4] | PR Follow-up disposition |
| Saved Bench and Squat → lifts payload with valid Bench and out-of-range Squat | Today: Bench saved, 400. After: neither row's values change; 400 `VALIDATION_ERROR`; form keeps drafts, Retry shown | `test_user_profile_routes.py` (new), `profile-review-state.spec.ts` (updated) |
| Saved lifts → valid payload with values different from stored, database fails on a later row | No row from the payload persists; stored values unchanged on a fresh connection; 500 "Failed to save reference lifts"; client treats it as terminal | `test_user_profile_routes.py` (new) |
| Valid two-entry lifts payload → save | Both rows saved; reply lists them in request order; the client acknowledges the save [R2] | `test_user_profile_routes.py` (new) |
| Rejected lifts save → promote a lift from that payload | Promotion writes the learned set; the confirmation shows the stored (unchanged) value as Current; Squat draft stays in error with Retry enabled | `profile-review-state.spec.ts` (updated) |
| Rejected lifts save → user corrects → Retry | Whole payload saves; status saved | `profile-review-state.spec.ts` (existing, line 684 test) |
| Lifts save whose response is lost after commit | Unchanged: the whole batch committed; Check saved lifts reads it | `profile-review-state.spec.ts` (existing, line 614 test) |
| Saved preferences → payload with an invalid later rep range | Today: earlier tiers saved, 400. After: no tier's value changes; 400 `VALIDATION_ERROR`. Reachable only with a hand-written request: the form posts the full set of tiers, and its radios offer only valid preset values (`user-profile-forms.js:31-38`, `templates/user_profile.html:445`) [round 2: R6] | `test_user_profile_routes.py` (new), kept as a route-level case [round 2: R6] |
| Saved preferences → database fails on a later tier | No tier's value changes on a fresh connection; 500 "Failed to save preferences" | `test_user_profile_routes.py` (new) |
| Populated database → Erase, the `user_selection` drop fails on the foreign-key guard | Today: earlier tables (backups first) dropped, 500, later requests fail until restart. After: all 16 owned tables exist with unchanged rows on a fresh connection; no rebuild runs; 500 "Failed to erase data". The snapshot step is unchanged (N4, #984) [T9a] | `test_erase_data_atomicity.py` (new) |
| Erase failed → Erase again (guard row removed) | Second Erase drops, rebuilds and returns 200 as today | `test_erase_data_atomicity.py` (new) |
| `drop_all_owned_tables` called with a plain handler, no open transaction | Raises before the first drop; every table remains [A1] | `test_erase_data_atomicity.py` or `test_schema_registry.py` (new) |
| Erase while another write holds the writer slot | The drop phase waits up to the 30 s busy timeout. If the slot stays busy it fails with nothing dropped and returns 500. The client also waits 30 s, so the user may first see the unconfirmed result, which stays true. No separate test [C10, owner confirms at Gate 1] | Helper busy and timeout behaviour: existing `tests/test_workout_plan_routes.py:643`, `:750` |
| Drops commit → rebuild fails | Unchanged and out of scope: tables missing until restart; 500. `APP_FLOW.md` now says so [R1] | PR Follow-up disposition |
| Exercise with mappings → `save_exercise`, mapping write fails | Today: row updated, mappings deleted. After: row and mappings unchanged by value; exception raised | `test_exercise_manager.py` (new) |
| Exercise with mappings → `remove_exercise_by_name`, exercise delete fails | Today: mappings gone. After: unchanged by value | `test_exercise_manager.py` (new) |
| Scored log → edit or delete, calibration write hits a `RAISE(ABORT)` trigger | Log change persists by value; route reports success; calibration row's values unchanged; Workout Controls keeps the old learned suggestion until the next scored change [T4, R3] | `test_workout_log_calibration_route.py` (new) |
| New function with an unreviewed multi-step save, including a CTE write or a file in a subpackage → pytest | Check fails and names the function [T5] | `test_multi_step_write_guard.py` (new) |
| Exception entry whose function was removed or fixed → pytest | Check fails on the stale entry, on Windows and Ubuntu alike [T5] | `test_multi_step_write_guard.py` (new) |

**Expected gates**
- **pytest:** full suite through `/verify-suite` (High risk, DB/schema row). Targeted first:
  - Backup: `test_program_backup.py`, `test_program_backup_execution_fields.py`, `test_backup_execution_contract.py`
  - Profile: `test_user_profile_routes.py`, `test_database_user_profile.py`
  - Erase and schema: `test_app_factory.py`, `test_erase_data_guard.py`, `test_schema_registry.py`, `test_auto_backup.py`, `test_runtime_init.py`, `test_volume_progress.py`, `test_measurement_units.py`, `test_week_start.py`
  - `ExerciseManager` and the transaction helper: `test_exercise_manager.py`, `test_catalog_upgrade.py`, `test_workout_plan_routes.py` [T7]
  - Calibration: `test_workout_log_routes.py`, `test_workout_log_calibration_route.py`
  - New: `test_erase_data_atomicity.py`, `test_multi_step_write_guard.py`
  - Other files that name the changed functions [round 2: T13]: `test_db_migration.py`, `test_historical_startup_upgrade.py`, `test_routine_log_privacy.py`, `test_runtime_paths.py`, `test_utils_package.py`, `test_weekly_summary.py`
- **Vitest:** `npm run test:js`, part of `/verify-suite` and a required check.
- **E2E:** `npm run test:e2e`, which also runs the specs excluded from the CI shards. Targeted first: `profile-review-state`, `user-profile`, `measurement-units` [T8], `erase-flow`, `learned-calibration`, and `program-backup` alone. Record the local run of the excluded specs as evidence [T8]. Known red: `program-backup.spec.ts` "can create a backup from the dedicated page"; if it fails, record the failure and an isolated rerun.
- **Other:** `npx tsc --noEmit` [T1]; `scripts/pyright_baseline_diff.py` zero net-new, with `tests/` in scope; regenerate `docs/test_inventory/` (required `Test Inventory Drift`); manual backup/restore smoke.
- **Reviewers at diff time:** `code-reviewer` and `architecture-reviewer` (DB/schema row, QUALITY_GATE example 9). `product-risk-reviewer` is not required by the tier mapping, because no computed number changes.

**Owner decisions at Gate 1**
1. Approve Plan v2.
2. Confirm the criterion 11 amendment in Section 0 (documentation only) [R1].
3. Confirm row C10: no separate busy-writer Erase test. The reviewers differ on this row.

Decided 2026-12-20: all three approved by the owner (see Sign-off).

---

## Sign-off

- [x] Gate 0 complete when required by the risk tier; otherwise marked not applicable. (2026-12-20)
- [x] Every finding has a disposition. (2026-12-20)
- [x] Agent provenance complete — date, roles, model where known, resumed or fresh, and each agent ID or `not recorded`. (2026-12-20)
- [x] Owner approved Plan v2 (Gate 1). (2026-12-20) The owner selected "Approve Plan v2" in a decision dialog whose question named Plan v2, the criterion 11 documentation amendment and matrix row C10. The description read: "Approves Plan v2 as written, the criterion 11 documentation amendment, and no separate busy-writer Erase test. I start implementation in the scratch copy and stop again at Gate 2 with the diff and evidence, before any commit is pushed." This also confirms the criterion 11 amendment (row R1) and row C10 (no separate busy-writer Erase test).
- [x] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate. (2026-12-20) The diff-time gate is `/verify-and-polish` (High risk). The owner asked for a stop at Gate 2 before any commit is pushed.

*Round 2 on Plan v2 ran on 2026-12-20, and Plan v2 was corrected once in place. Round 3 checked that correction on 2026-12-20, and Plan v2 was corrected a second time in place. Round 4 (2026-12-20): all three reviewers passed Plan v2 as corrected after rounds 2 and 3. Four nonblocking notes are recorded as implementation notes (matrix rows A8/T19, A9, T17, T18). Plan v2 was approved by the owner at Gate 1 on 2026-12-20 (see the boxes above).*

Docs retention at closeout: keep active — `docs/multi-step-writes/REVIEW_RECORD.md` and `docs/multi-step-writes/PLANNING.md`; current replacement source: none; reason: `tests/test_multi_step_write_guard.py` points every named exception at a verdict in `REVIEW_RECORD.md`, so the record stays the maintained home of those verdicts; `PLANNING.md` holds the approved requirements and council record the PR cites, and retiring it is a separate bounded change under DOC_RETENTION. Open follow-ups are in the PR's Follow-up disposition.

---

## See also
- [`.claude/commands/council-plan.md`](../../.claude/commands/council-plan.md) — how to run the council.
- [QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md) — change-type → required tests/reviewers.
