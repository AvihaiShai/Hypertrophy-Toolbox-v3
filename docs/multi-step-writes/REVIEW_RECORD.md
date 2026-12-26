# Multi-step database writes: review record (#957)

This record lists every place reviewed for #957: a function that makes several related
database writes and could stop part-way. Each place has one verdict, using the issue's three
categories:

- **Fixed**: the writes now succeed or fail together, with a forced-failure test.
- **Safe as it is**: no partial state can arise, or it cannot matter.
- **Partial saving intended**: the first write is meant to stay even when a later step fails.

A few places fall outside the fix list. Each is listed with the reason.

File references are to `main` at `78feb820`, the base of this work after its rebase on
2026-12-23. The review was first made at `46cf9d6d`; the 29 commits `main` gained since then
were checked and need no new row. Files that this PR changes are cited by function name only,
because their line numbers move.

## How a save stops part-way

`DatabaseHandler.execute_query()` and `DatabaseHandler.executemany()` in `utils/database.py`
commit after each statement unless the caller passes `commit=False`. A failed statement rolls
back only what is still uncommitted. So when a function makes two default-commit writes and the
second fails, the first stays saved.

Two shapes make a save all-or-nothing:

- Every write passes `commit=False`, and one commit follows: either the handler's `__exit__`,
  which commits on a clean exit and rolls back on an exception, or a final default-commit write.
- The writes run inside `plan_action_transaction()` (`utils/plan_action_transaction.py`), which
  reserves the writer with `BEGIN IMMEDIATE`, commits once and rolls back on any exception.

## Verdicts

### Fixed in this PR

| Function | File | What went wrong before | What changed |
|---|---|---|---|
| `delete_backup` | `utils/program_backup.py` | The items delete committed before the header delete. If the header delete failed, the backup stayed listed with no items. Restoring it cleared the plan and the log and inserted nothing. | The items delete passes `commit=False`. The header delete commits both, and a failure rolls both back. The route and its 404/500 replies are unchanged. |
| `save_user_profile_lifts` | `routes/user_profile.py` | Each lift was validated and written inside the loop. An out-of-range later entry returned 400 after the earlier rows were saved. Reachable from the normal Profile form. | The whole payload is validated before the first write. All rows are written by one `executemany` in `upsert_user_profile_lifts` (`utils/database.py`). The reply lists the rows in request order. |
| `save_user_profile_preferences` | `routes/user_profile.py` | Same shape as the lifts save. A mid-loop rejection needs a hand-written request, because the form offers only valid presets. The owner moved it from "safe" to the fix list. | Same fix, through `upsert_user_profile_preferences` (`utils/database.py`). |
| `erase_data` → `drop_all_owned_tables` | `app.py`, `utils/schema_registry.py` | Each of the 16 `DROP TABLE` statements committed on its own. Program backups are dropped first, so a failure part-way could lose the backups while plan, log and profile remained. | The drops run inside `plan_action_transaction()` and pass `commit=False`. `drop_all_owned_tables` refuses to run outside an open transaction. The schema rebuild after a successful drop phase is unchanged. Since #1026, `erase_data` calls `erase_user_data` (`utils/erase.py`): 17 deletes and one index drop, all with `commit=False`, inside the transaction `prepare_erase()` holds, then one commit. The app no longer calls `drop_all_owned_tables`. |
| `ExerciseManager.save_exercise` and `ExerciseManager._sync_isolated_muscles` | `utils/exercise_manager.py` | The exercise upsert, the mappings delete and the mappings insert each committed. A failure could leave an exercise without its isolated muscles. | Every write passes `commit=False`. The handler's `__exit__` commits once or rolls back. |
| `ExerciseManager.remove_exercise_by_name` | `utils/exercise_manager.py` | The mappings delete committed before the exercise delete. | Both deletes pass `commit=False`. The handler's `__exit__` commits once or rolls back. |

The three `ExerciseManager` functions have no production caller; only tests call them. The
owner chose to fix them anyway, so they are safe if they are wired up later.

### Partial saving intended

| Function | File | Reason |
|---|---|---|
| `update_log_entry` | `utils/workout_log_service.py:51` | The log update commits first. The learned-calibration recompute then runs inside `try`/`except` (`:107-114`), so a calibration failure never rolls back the user's log change (module docstring, `:9-10`). Consequence: the log change is kept, and Workout Controls keeps offering the old learned suggestion for that exercise until its next scored change. Suggestions come from learned calibration only when it is set to Suggest. |
| `delete_log_entry` | `utils/workout_log_service.py:120` | Same design. The delete commits, then the recompute is guarded (`:140-145`). Same consequence as above. |
| `save_volume_plan` route | `routes/volume_splitter.py:125` | The plan is saved in one transaction (`export_volume_plan`), then activated on a second connection (`activate_volume_plan`). If activation reports failure, the route returns 500 "Failed to activate saved plan" and the page says the plan was saved but not activated. If activation raises a database error, the route returns 500 "Failed to save plan" although the plan is saved, and the page says it could not confirm the save and to check Volume History before saving again. The reported-failure path is tested in `tests/test_volume_splitter_api.py` and `e2e/volume-splitter.spec.ts`; the raised-error path has no route test. |

This PR adds tests that make the calibration recompute fail and check that the log change
still persists.

### Safe as it is

| Function | File | Reason |
|---|---|---|
| `upsert_user_profile_demographics`, `upsert_user_profile_lift`, `upsert_user_profile_preference` | `utils/database.py` | One statement per call. The two writes in each body are mutually exclusive branches: one uses the caller's handler, the other opens its own. |
| `set_calibration_settings` | `utils/strength_calibration.py:128` | One statement per call, in one of two mutually exclusive branches. |
| `update_calibration_for_exercise` | `utils/strength_calibration.py:733` | At most one write per call. Each path returns after its write. |
| `_repair_known_exercise_metadata` | `utils/db_initializer.py:499` | Not on the startup path since PR #972. Called only by `e2e/scripts/prepare_visual_db.py` and tests. Each update fills one blank value and can be re-run. |
| `export_volume_plan` | `utils/volume_export.py:8` | Every write passes `commit=False`; the handler's `__exit__` commits once. |
| `activate_volume_plan` | `utils/volume_progress.py:349` | Both writes pass `commit=False`, then one explicit commit, with rollback on failure. |
| `create_backup`, `restore_backup_with_counts` | `utils/program_backup.py` | Each runs its writes inside `BEGIN IMMEDIATE` with one commit and a rollback on failure. When a caller passes its own handler to `create_backup`, the writes pass `commit=False` and join the caller's transaction. |
| `update_exercise_order` route | `routes/workout_plan.py:457` | One `executemany` call. |
| `link_superset`, `unlink_superset` | `utils/supersets.py:120`, `:151` | One write statement each. |
| `delete_volume_plan_record` | `utils/volume_splitter_service.py:147` | One write statement. |
| `clear_workout_plan`, `remove_plan_exercise` | `utils/workout_plan_service.py:19`, `:29` | One transaction each since PR #980 (#956). |
| `export_plan_to_workout_log` | `utils/export_service.py:526` | One transaction since PR #980 (#956). |
| `PlanGenerator.persist` | `utils/plan_generator.py:1369` | One `BEGIN IMMEDIATE` transaction since PR #963 (#954). |

### Outside the fix list

| Function | File | Why it is outside the fix list |
|---|---|---|
| Schema setup: `init_runtime`, `_apply_schema_upgrade`, `run_all_initializers`, `initialize_database`, `_initialize_base`, `_initialize_isolated_muscles_table`, `_initialize_user_selection_table`, `_initialize_workout_log_table`, `initialize_exercise_order`, `convert_legacy_schema`, `legacy_upgrade._rebuild`, `_populate_missing_mappings`, `repair_october_volumes`, `upgrade_catalog_from_seed`, `_apply_catalog`, `upgrade_protected_catalog` | `utils/runtime_init.py:72`, `:149`; `utils/schema_registry.py`; `utils/db_initializer.py:526`, `:564`, `:233`, `:252`, `:306`; `utils/legacy_upgrade.py:418`, `:347`, `:392`, `:384`; `utils/catalog_upgrade.py:230`, `:322`, `:265` | These create or upgrade tables at startup. Since #1026, Erase runs no schema setup. A layout rebuild and a protected-catalog upgrade of an existing database run inside `migration_transaction` (`utils/database.py`), which commits once at the end; the initializers they call run inside it too. The catalog import also runs inside `migration_transaction`. Outside those transactions the ordinary initializers run one committed statement at a time, except `add_progression_goals_table` and `initialize_exercise_order`, which each commit once, at ordinary startup and in the tail of an additive upgrade. In every case each statement creates a missing table, column or index, or fills NULL workout-log plan links or exercise positions, and can be re-run. At startup of an existing database that holds rows, a pending table, column or layout change runs behind the verified pre-upgrade backup from `prepare_schema_upgrade` (`utils/upgrade_guard.py`); a first launch from the seed does not use that backup. A table initializer drops a table in only two cases: `_drop_unsupported_layout` (`utils/db_initializer.py:163`) drops one whose layout is unsupported and refuses while it holds rows, and the plan and log initializers drop their table under `TESTING=1`. The owner chose to exempt schema setup by function name. |
| `normalize_and_rebuild_eim` | `utils/maintenance.py` | A multi-step save when it was audited. PR #985 (#967) then replaced it with a refusal, so it no longer writes anything. |
| `create_startup_backup` | `utils/auto_backup.py:92` | A file write, not a database write: a failed copy can leave a partial snapshot file. Moved to #984 together with the question of whether Erase may go ahead without a snapshot. |

## The check for new multi-step saves

`tests/test_multi_step_write_guard.py` scans `app.py`, `routes/` and `utils/` and fails when a
function makes two committing writes, or one inside a loop. A call to a function that itself
commits counts as a committing write. It also fails when a committing write comes before a
later write that passes `commit=False`, because the first is then saved on its own. That order
rule was added in review on 2026-12-23; it flags no function in the tree, so the exception
list is unchanged.

A reviewed function that still has that shape passes only as a named exception. The exceptions
are listed by function name in that test, each with its reason, and each must agree with a
verdict in this record: the schema-setup functions the check flags, the single-statement
helpers with two exclusive branches, `update_calibration_for_exercise` and
`_repair_known_exercise_metadata`. An entry for a function that no longer exists, or no longer
has the shape, fails the check.

What the check cannot see is listed in the test's module docstring. The main gaps are a route
that calls several writing services one after another, and a write paired with a file write.

### What `commit=False` does not do

Two shapes pass the check and still save their first step when a later step fails. Both were
reported in review on 2026-12-23 and reproduced with the real handler and SQLite.

- **A `WITH`-prefixed write or DDL that passes `commit=False` outside an explicit transaction.**
  `commit=False` opens no transaction. Python's `sqlite3` opens one only before a statement that
  starts with `INSERT`, `UPDATE`, `DELETE` or `REPLACE`, so these statements are saved as soon
  as they run. Inside `plan_action_transaction()` they roll back together, as long as no
  earlier call on that handler has committed.
- **A read sent through `execute_query()` without `commit=False` between deferred writes.**
  `execute_query()` commits after every call that does not pass `commit=False`, whatever the
  statement, except on a `migration=True` handler, which never commits. The read commits the
  pending writes, even inside `plan_action_transaction()`, and ends that transaction. A
  default-commit read before the first write therefore also leaves a later `WITH`-prefixed
  write or DDL without a transaction. `fetch_one()` and `fetch_all()` do not commit.

Neither shape is in the code this PR changes. A probe of `app.py`, `routes/` and `utils/`,
function by function, found:

- no default-commit handler call that is not a write in any function that defers a write;
- four `commit=False` DDL calls in three functions, each inside an explicit transaction:
  `add_progression_goals_table` begins one or joins its caller's,
  `ensure_exercise_order_column` is called only inside one, and `drop_all_owned_tables`
  refuses to run outside one;
- no `WITH`-prefixed write that passes `commit=False` where the SQL is literal. The probe
  cannot read `save_exercise` in `utils/exercise_manager.py`, whose SQL is a plain `INSERT`
  built with `.format()`. Nor can it read `_exec_many` in `utils/maintenance.py`, which runs
  statements it is given with `commit=False`. Only tests call it, and its `REBUILD_EIM_SQL`
  starts with a plain `DELETE`, which opens the transaction for the `WITH` insert and index
  statements after it.

The check does not detect either shape; detection would be a new rule beyond the approved plan
and was not added. Two things changed instead. The check's failure message now says that
`commit=False` alone opens no transaction, and that no call from the moment the handler is
opened until the final commit may commit, reads and calls inside helpers included.
`tests/test_multi_step_write_runtime.py` runs each shape beside a passing control and records,
side by side, that the check accepts the seed and whether the save is atomic.

## Known limitation of the `delete_backup` and `ExerciseManager` fixes

`execute_query` releases the shared write lock `_DB_LOCK` after every statement. After a
`commit=False` write, the connection still holds an open SQLite write transaction. If another
thread writes between the statements of `delete_backup`, `save_exercise` or
`remove_exercise_by_name`, that write can wait up to the 30-second busy timeout and then fail
with "database is locked". The first save stalls for that time.

No data is lost and each save stays all-or-nothing: either the commit or the rollback runs.
`ExerciseManager.add_exercise_with_id` already uses this pattern, and the `ExerciseManager`
functions have no production caller. The design is not changed for this.

The Erase drop phase does not have this limitation, because `plan_action_transaction()` holds
`_DB_LOCK` for the whole transaction. Since #1026 that phase is the delete phase in
`erase_user_data`, and the same holds for it.

## Reconciliation with the issue's scan

The issue says a static scan at `952e0786` listed 17 functions. Those 17 names were never
recorded, so they cannot be matched. This record uses a re-run of the audit scanner at the same
revision instead. Its counting rules may differ from whatever produced 17.

**Source.** The scanner script `scan_multiwrite.py` and its candidate list are attached to the
issue in [this comment](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/957#issuecomment-7887127240).
They are not part of the repository. A confirming re-run on 2026-12-20 gave byte-identical
output (SHA-256 `bdf93f048623b1320c7c41c0ad53fc4f20d191a90187baaac9282185b991b626`).

**To reproduce**, save the script from that comment and run:

```
python -I scan_multiwrite.py <repository path> 952e07861100bf4644284f0c5eb7dd97d76f438f
```

The scanner reads every `.py` file under `routes/` and `utils/`, plus `app.py`, through
`git show <revision>:<path>`, so a dirty working tree does not change its output. It flags a
function that has two or more committing writes or calls to writing functions, or one inside a
loop. It treats `DROP TABLE` as schema DDL, so it does not flag `drop_all_owned_tables`; the
audit found that one by reading the code.

**Result at `952e0786`:** 87 files, 709 functions, 31 candidates, 19 of them with direct writes.

| # | Function at `952e0786` | File | What became of it |
|---|---|---|---|
| 1 | `save_user_profile_lifts` | `routes/user_profile.py` | Audited here: **Fixed** in this PR |
| 2 | `save_user_profile_preferences` | `routes/user_profile.py` | Audited here: **Fixed** in this PR |
| 3 | `clear_workout_plan` (route) | `routes/workout_plan.py` | Fixed by PR #980 (#956): the route calls `workout_plan_service.clear_workout_plan`, which runs both deletes in `plan_action_transaction()` |
| 4 | `_insert_exercise` | `utils/catalog_upgrade.py` | Fixed by PR #972: its writes pass `commit=False` and run inside the catalog import's `migration_transaction` |
| 5 | `upgrade_catalog_from_seed` | `utils/catalog_upgrade.py` | Fixed by PR #972: the import runs inside `migration_transaction`. Now schema setup (see above) |
| 6 | `upsert_user_profile_demographics` | `utils/database.py` | Audited here: **Safe as it is** |
| 7 | `upsert_user_profile_lift` | `utils/database.py` | Audited here: **Safe as it is** |
| 8 | `upsert_user_profile_preference` | `utils/database.py` | Audited here: **Safe as it is** |
| 9 | `_normalize_equipment_values` | `utils/db_initializer.py` | Removed by PR #972 |
| 10 | `_normalize_muscle_group_values` | `utils/db_initializer.py` | Removed by PR #972 |
| 11 | `_populate_movement_patterns` | `utils/db_initializer.py` | Removed by PR #972 |
| 12 | `_repair_known_exercise_metadata` | `utils/db_initializer.py` | Audited here: **Safe as it is** |
| 13 | `initialize_database` | `utils/db_initializer.py` | Audited here: outside the fix list (schema setup) |
| 14 | `ExerciseManager._sync_isolated_muscles` | `utils/exercise_manager.py` | Audited here: **Fixed** in this PR |
| 15 | `ExerciseManager.remove_exercise_by_name` | `utils/exercise_manager.py` | Audited here: **Fixed** in this PR |
| 16 | `ExerciseManager.save_exercise` | `utils/exercise_manager.py` | Audited here: **Fixed** in this PR |
| 17 | `export_plan_to_workout_log` | `utils/export_service.py` | Fixed by PR #980 (#956): the import runs in `plan_action_transaction()` with `commit=False` inserts |
| 18 | `normalize_and_rebuild_eim` | `utils/maintenance.py` | Fixed by PR #985 (#967): replaced with a refusal that writes nothing |
| 19 | `PlanGenerator._delete_routine_family` | `utils/plan_generator.py` | Fixed by PR #963 (#954): its deletes pass `commit=False` inside `persist`'s transaction |
| 20 | `PlanGenerator._insert_plan_routines` | `utils/plan_generator.py` | Fixed by PR #963 (#954): its inserts pass `commit=False` inside `persist`'s transaction |
| 21 | `PlanGenerator._prepare_routines_for_persistence` | `utils/plan_generator.py` | Fixed by PR #963 (#954): it runs inside `persist`'s transaction |
| 22 | `PlanGenerator.persist` | `utils/plan_generator.py` | Fixed by PR #963 (#954): one `BEGIN IMMEDIATE` transaction |
| 23 | `delete_backup` | `utils/program_backup.py` | Audited here: **Fixed** in this PR |
| 24 | `init_runtime` | `utils/runtime_init.py` | Audited here: outside the fix list (schema setup) |
| 25 | `initialize_exercise_order` | `utils/schema_registry.py` | Fixed by PR #965: one transaction with a single `commit=False` `executemany`. Still schema setup (see above) |
| 26 | `run_all_initializers` | `utils/schema_registry.py` | Audited here: outside the fix list (schema setup) |
| 27 | `set_calibration_settings` | `utils/strength_calibration.py` | Audited here: **Safe as it is** |
| 28 | `update_calibration_for_exercise` | `utils/strength_calibration.py` | Audited here: **Safe as it is** |
| 29 | `delete_log_entry` | `utils/workout_log_service.py` | Audited here: **Partial saving intended** |
| 30 | `update_log_entry` | `utils/workout_log_service.py` | Audited here: **Partial saving intended** |
| 31 | `remove_plan_exercise` | `utils/workout_plan_service.py` | Fixed by PR #980 (#956): one `plan_action_transaction()` with `commit=False` writes |

**Totals.**

| Outcome | Count |
|---|---|
| Fixed by another PR: #963 (4), #980 (3), #972 (2), #965 (1), #985 (1) | 11 |
| Removed by PR #972 | 3 |
| Audited here: Fixed in this PR | 6 |
| Audited here: Safe as it is | 6 |
| Audited here: Partial saving intended | 2 |
| Audited here: outside the fix list (schema setup) | 3 |
| **Total** | **31** |

Each "fixed by" and "removed by" line was checked against the merged commit that changed the
function between `952e0786` and `46cf9d6d`.
