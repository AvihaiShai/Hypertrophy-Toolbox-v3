# Backend Schema

*Every table, column, constraint, index, and relationship in the runtime SQLite database.*

**Derived from:** a freshly built runtime database at revision `d1efc93`, read back with
`PRAGMA table_info`, `table_xinfo`, `index_list`, `index_info`, and `foreign_key_list`.
**On conflict, the code wins.** The DDL owners are `utils/db_initializer.py`,
`utils/database.py`, `utils/program_backup.py`, `utils/catalog_upgrade.py`, `utils/reset_generation.py`, and
`utils/schema_registry.py`; the orchestration order is `run_all_initializers()` in
`utils/schema_registry.py`.

For *how* to access the database, add a table, or reason about connection PRAGMAs and runtime
paths, see [`../../.claude/rules/database.md`](../../.claude/rules/database.md). This document
is the field-level inventory only.

---

## Single user, by design

There is no `user_id` column anywhere, no tenancy, no ownership, and no authentication table.
That is not an omission to be corrected — it is the product shape. The application is
single-user and local-first, and `.claude/rules/routes.md` states the operating consequence:
**do not expose this application to an untrusted network.**

Several tables are deliberately single-row: `user_profile`, `user_calibration_settings`, and
`fatigue_context_settings` each enforce `CHECK (id = 1)`, as do `catalog_version` and
`reset_generation`. The last two hold installation metadata.

## How this inventory was derived

The two builds originally compared at `d1efc93` both gain one table in #1029, `reset_generation`.

| Path | How | Result |
|---|---|---|
| **A — empty file** | `run_all_initializers(force_base=True)` against a non-existent database at an isolated `DB_FILE` | 20 tables, 17 indexes |
| **B — real first run** | copy `data/catalog.seed.db`, then `run_all_initializers()` on top — the order `app.py` actually uses | 20 tables, 17 indexes |

**The two paths agree exactly**: identical table sets, identical index sets, and zero
column-shape differences. This matters because the shipped seed is a byte-copied artifact, so
its schema could in principle have drifted from what the initializers build; it has not.

Path B is the one a user's database is actually created by: `app.py` calls
`bootstrap_runtime_database()` (which copies the seed when `DB_FILE` is missing) before
`run_all_initializers()`. Path B's database also arrives populated — 1,897 catalog exercises
and 1,597 isolated-muscle rows — while every user-owned table starts empty. The initializers add
`catalog_version` and `reset_generation` to the shipped tables.

### Two objects that neither path creates

`utils/maintenance.py` still holds three `CREATE INDEX` statements on
`exercise_isolated_muscles` in `REBUILD_EIM_SQL`, but the command that ran them is disabled.
`python -m utils.maintenance normalize_and_rebuild_eim` now prints "Manual isolated-muscle
rebuild is disabled because it can discard saved muscle labels and associations. No database
changes were made." to stderr and exits nonzero. Calling `normalize_and_rebuild_eim()` raises
`RebuildDisabledError` with the same text. Neither the command nor the function opens a database
connection or creates runtime files; the refusal is the only effect. The command used to rewrite
the original muscle text and drop saved pairs not present in it. Disabling it prevents future
loss only: it does not recover pairs or text lost by earlier runs, and a lossless rebuild is
separate work (#982).

One of the three indexes, `idx_eim_muscle`, **is** in the runtime schema — the initializers
create it independently. The other two, a UNIQUE `idx_eim_exercise_muscle` and a single-column
`idx_eim_ex`, are not created at startup, and nothing adds them to a database that lacks them.
They may still exist in a long-lived database because an earlier manual run added them. Existing
indexes are left in place.

The UNIQUE one is redundant: `exercise_isolated_muscles` already declares
`PRIMARY KEY (exercise_name, muscle)`, which SQLite implements as
`sqlite_autoindex_exercise_isolated_muscles_1`. Recorded here so a future reader who finds those
indexes in a long-lived database knows where they came from.

## Constraint enforcement — read this before trusting a foreign key

SQLite does **not** enforce foreign keys by default; enforcement is a per-connection setting.
This application turns it on in `_configure_connection()` in `utils/database.py`, so every
access through `DatabaseHandler` is enforced.

The practical consequence: **a `sqlite3` shell or an ad-hoc script you write yourself has
foreign keys OFF unless you set `PRAGMA foreign_keys = ON` first**, and will happily create rows
the application would reject. This was verified while building this document — a raw
`sqlite3.connect()` on the freshly derived database reports `PRAGMA foreign_keys` = `0`.

There are no views and no triggers. `user_version` is `0`; the schema is not versioned by that
mechanism. Backup *payloads* carry their own `schema_version` column, which is unrelated.

---

## Relationship diagram

Only the five enforced foreign keys are drawn as relationships. Convention-only references are
listed in the table below the diagram — drawing them here would imply an enforcement that does
not exist.

```mermaid
erDiagram
    exercises ||--o{ exercise_isolated_muscles : "FK cascade"
    exercises ||--o{ user_selection : "FK cascade"
    user_selection ||--o{ workout_log : "FK cascade"
    volume_plans ||--o{ muscle_volumes : "FK cascade"
    program_backups ||--o{ program_backup_items : "FK cascade"

    exercises {
        TEXT exercise_name PK
        TEXT primary_muscle_group
        TEXT secondary_muscle_group
        TEXT tertiary_muscle_group
        TEXT advanced_isolated_muscles
        TEXT equipment
        TEXT movement_pattern
    }
    exercise_isolated_muscles {
        TEXT exercise_name PK
        TEXT muscle PK
    }
    user_selection {
        INTEGER id PK
        TEXT routine
        TEXT exercise FK
        INTEGER sets
        INTEGER min_rep_range
        INTEGER max_rep_range
        REAL weight
        TEXT superset_group
        TEXT execution_style
        INTEGER exercise_order
    }
    workout_log {
        INTEGER id PK
        INTEGER workout_plan_id FK
        TEXT routine
        TEXT exercise
        REAL scored_weight
        INTEGER scored_rir
        TIMESTAMP created_at
    }
    volume_plans {
        INTEGER id PK
        INTEGER training_days
        INTEGER is_active
        TEXT mode
    }
    muscle_volumes {
        INTEGER id PK
        INTEGER plan_id FK
        TEXT muscle_group
        INTEGER weekly_sets
        REAL sets_per_session
    }
    program_backups {
        INTEGER id PK
        TEXT name
        TEXT backup_type
        INTEGER schema_version
        INTEGER item_count
    }
    program_backup_items {
        INTEGER id PK
        INTEGER backup_id FK
        TEXT routine
        TEXT exercise
        INTEGER sets
        REAL weight
    }
```

### Enforced foreign keys — all five of them

| Child | Column | Parent | On delete |
|---|---|---|---|
| `exercise_isolated_muscles` | `exercise_name` | `exercises.exercise_name` | CASCADE |
| `user_selection` | `exercise` | `exercises.exercise_name` | CASCADE |
| `workout_log` | `workout_plan_id` | `user_selection.id` | CASCADE |
| `muscle_volumes` | `plan_id` | `volume_plans.id` | CASCADE |
| `program_backup_items` | `backup_id` | `program_backups.id` | CASCADE |

Every one is `ON DELETE CASCADE` with `ON UPDATE NO ACTION`. Fifteen of the twenty tables
have no foreign key at all.

Two consequences worth stating outright, because they are load-bearing and non-obvious:

- Deleting a catalog exercise **cascades into the user's plan**, and deleting a plan row
  **cascades into its logged history**.
- `program_backup_items` cascades from `program_backups`, so deleting a backup deletes its rows.

### Convention-only references — no constraint, no cascade

These columns hold an exercise name or a muscle label and are joined to as if they were foreign
keys, but nothing enforces them. A row can name an exercise that does not exist, and nothing
will cascade when the referent is deleted.

| Table | Column | Points at, by convention |
|---|---|---|
| `workout_log` | `exercise` | `exercises.exercise_name` |
| `workout_log` | `routine` | `user_selection.routine` |
| `progression_goals` | `exercise` | `exercises.exercise_name` |
| `learned_strength_calibrations` | `exercise_name` | `exercises.exercise_name` |
| `exercise_transfer_ratios` | `source_exercise_name`, `target_exercise_name` | `exercises.exercise_name` |
| `ignored_calibration_transfers` | `source_exercise_name`, `target_exercise_name` | `exercises.exercise_name` |
| `program_backup_items` | `exercise` | `exercises.exercise_name` |
| `muscle_volumes` | `muscle_group` | canonical muscle labels in `utils/constants.py` |

`workout_log` is the important one: **only** `workout_plan_id` is constrained. The `exercise`
and `routine` columns are denormalized copies, which is what lets a logged session survive its
plan row being edited — and also what lets it name an exercise the catalog no longer has.

The backup-restore path deals with this explicitly rather than relying on the database: it
checks each snapshot row's exercise against the catalog before inserting and reports the
skipped ones (`utils/program_backup.py`).

---

## Tables

Grouped by what they are for. In every table below, `notnull=no` means the column is nullable
and `Default = —` means no default was declared.

Note a SQLite quirk visible throughout: an `INTEGER PRIMARY KEY` column reports as *nullable*
because it is an alias for the implicit `rowid` and is auto-assigned. It is not actually
nullable.

### Exercise catalog — shipped content, user-editable

Owned by `utils/db_initializer.py` and refreshed by `utils/catalog_upgrade.py`. These are the
only tables that arrive with data. They are deliberately **absent** from
`OWNED_TABLES_DROP_ORDER`, so the catalog survives an erase.

The October 30 and November 11, 2025 database files shipped with a keyless catalog.
Startup copies its columns by name into the name-keyed table. The October 30
conversion also preserves the muscle volume rows and their ID sequence while
adding the cascade needed to delete a saved volume plan. Startup also detects this exact
child table independently on fully initialized databases. It verifies the backup and rebuilds
the child without changing catalog or plan protection. The November 15 file
retains its alias tables and both original normalization triggers. They still apply
to new exercises and edits to muscle-group fields. A metadata-only refresh does
not rewrite those fields. Existing labels may not match current filters until #966.

In the October-format non-cascading log, a removed plan row could leave a dangling
`workout_plan_id`. After verifying the backup and copied rows, conversion sets only such
links to NULL. Plan protection prevents subsequent link inference for these logs.

Historical catalog and mapping variants can retain numeric primary keys and their sequences.
Exercise names and mapping pairs remain unique, and mapping exercise references cascade on
deletion. Converted catalogs retain existing metadata, including NULLs. A later seed refresh can
add missing exercises and mappings and populate metadata columns introduced in that upgrade.
Erase retains the catalog and its protection.

#### `exercises`

The exercise catalog: 1,897 rows in the shipped seed. Where its values came from — original,
imported or guessed by a script — is recorded in [`CATALOG_PROVENANCE.md`](CATALOG_PROVENANCE.md).

| Column | Type | Null | Default |
|---|---|---|---|
| `exercise_name` | TEXT | yes | — |
| `primary_muscle_group` | TEXT | yes | — |
| `secondary_muscle_group` | TEXT | yes | — |
| `tertiary_muscle_group` | TEXT | yes | — |
| `advanced_isolated_muscles` | TEXT | yes | — |
| `utility` | TEXT | yes | — |
| `grips` | TEXT | yes | — |
| `stabilizers` | TEXT | yes | — |
| `synergists` | TEXT | yes | — |
| `force` | TEXT | yes | — |
| `equipment` | TEXT | yes | — |
| `mechanic` | TEXT | yes | — |
| `difficulty` | TEXT | yes | — |
| `movement_pattern` | TEXT | yes | — |
| `movement_subpattern` | TEXT | yes | — |
| `youtube_video_id` | TEXT | yes | — |
| `media_path` | TEXT | yes | — |

**PK** `exercise_name` (TEXT). **Indexes**: `sqlite_autoindex_exercises_1` (PK);
`idx_exercise_name_nocase` — `UNIQUE (exercise_name COLLATE NOCASE)`, which is what makes
exercise names case-insensitively unique even though the PK itself is case-sensitive.

The last four columns — `movement_pattern`, `movement_subpattern`, `youtube_video_id`,
`media_path` — are also declared in `utils/db_initializer.py`'s `CREATE TABLE`, so on a fresh
build they arrive with the table. The `ALTER TABLE` statements that add them are guarded by a
`PRAGMA table_info` check taken *after* the create, so they fire only on a pre-existing database
that lacks them.

The #1072 seed stores `Erector Spinae` in the tertiary role and readable, ordered detail
lists. Equipment uses `Smith Machine`, `Medicine Ball`, `BOSU Ball` and `TRX`. Force, mechanic,
difficulty and the Basic and Auxiliary utility labels use consistent case. The 35 `novice`
values are `Beginner`. For 41 stretches, `force` is `Hold` and `mechanic` is NULL.
These are seed values. Existing rows retain their labels during a catalog refresh.

#### `exercise_isolated_muscles`

The seed has 1,597 exercise/muscle pairs with lowercase keys. #1072 renames 200 keys
in place, including `latissimus-dorsi` to `lats`. The pairs are independent of the detail
text and the conversion preserves associations that appear only here.

| Column | Type | Null | Default |
|---|---|---|---|
| `exercise_name` | TEXT | no | — |
| `muscle` | TEXT | no | — |

**PK** `(exercise_name, muscle)`. **FK** `exercise_name` → `exercises` CASCADE.
**Indexes**: `sqlite_autoindex_exercise_isolated_muscles_1` (PK, UNIQUE); `idx_eim_muscle`.

#### `catalog_version`

Records which shipped catalog the runtime database has absorbed. Single row.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `version` | INTEGER | no | — |
| `content_hash` | TEXT | no | — |
| `applied_at` | TEXT | no | — |

**PK** `id`, with `CHECK (id = 1)`. `content_hash` is a SHA-256 over the shipped catalog's rows;
`upgrade_catalog_from_seed()` compares against it to decide whether an additive refresh is
needed. Deliberately excluded from `OWNED_TABLES_DROP_ORDER` — it is catalog metadata.

### Reset metadata

#### `reset_generation`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY, CHECK (id = 1) |
| `generation` | TEXT | NOT NULL, validated as a lowercase UUID4 without hyphens |

Startup creates and seeds this singleton in one transaction. A valid row survives a restart.
Supported existing databases, including legacy layouts, go through the schema upgrade guard.
It verifies a pre-upgrade backup before changing a populated file and rechecks the inspected
state under the writer reservation. Startup replaces a missing or invalid value in a recognized
table with a fresh generation. It refuses an incompatible layout. Requests never repair it.

The server captures the generation before page data is read and publishes it on uncached
HTML in the `ht-generation` meta tag and `X-HT-Generation` response header. Pages can
render without this metadata if unavailable. Writes must send the current value in the
`X-HT-Generation` request header
([writes need the page generation](APP_FLOW.md#writes-need-the-page-generation)). Program backups
neither capture nor restore the generation.

For rollback, close all app processes. Preserve the failed database and its sidecars together.
Use the verified `data/auto_backup/pre_upgrade_*.db` copy for that exact upgrade, keep
the original backup intact and restore a copy to the configured database path with no
stale sidecars. Start the previous compatible version and verify the plan, log and catalog.
Restoring the copy discards later edits from the active database.

### The program

#### `user_selection`

**The workout plan.** One row per exercise in one routine. This is the central user-owned table.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `routine` | TEXT | no | — |
| `exercise` | TEXT | no | — |
| `sets` | INTEGER | no | — |
| `min_rep_range` | INTEGER | no | — |
| `max_rep_range` | INTEGER | no | — |
| `rir` | INTEGER | yes | — |
| `rpe` | REAL | yes | — |
| `weight` | REAL | no | — |
| `superset_group` | TEXT | yes | NULL |
| `execution_style` | TEXT | yes | `'standard'` |
| `time_cap_seconds` | INTEGER | yes | NULL |
| `emom_interval_seconds` | INTEGER | yes | NULL |
| `emom_rounds` | INTEGER | yes | NULL |
| `exercise_order` | INTEGER | yes | — |

**PK** `id`. **FK** `exercise` → `exercises.exercise_name` CASCADE.
**Indexes**: `idx_user_selection_exercise`; and a UNIQUE constraint over
`(routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)` —
`sqlite_autoindex_user_selection_1`.

That composite UNIQUE is worth understanding: it prevents an *identical* duplicate row in a
routine, but the same exercise may appear twice in one routine as long as any one of those eight
values differs. It also means `NULL` in `rir` or `rpe` behaves per SQL semantics — NULLs are
distinct, so two rows differing only by a NULL are both allowed.

Five columns genuinely arrive by `ALTER TABLE` on a fresh build: `execution_style`,
`time_cap_seconds`, `emom_interval_seconds`, `emom_rounds` from `utils/db_initializer.py`, and
`exercise_order` from `utils/schema_registry.py` — which also backfills existing rows. That is why
they sit at the end of the column order. Historical conversions retain saved positions and assign
missing positions in ID order after the highest saved position.

`superset_group` is the exception that looks like one and is not: it is declared in the
`CREATE TABLE` above, and its `ALTER` is a guarded upgrade path for databases that predate it.

`superset_group` is the superset link: two rows sharing a non-NULL value are performed
back-to-back.

#### `workout_log`

Logged performance. Each row snapshots the plan values (`planned_*`) alongside what was actually
done (`scored_*`).

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `workout_plan_id` | INTEGER | yes | — |
| `routine` | TEXT | no | — |
| `exercise` | TEXT | no | — |
| `planned_sets` | INTEGER | yes | — |
| `planned_min_reps` | INTEGER | yes | — |
| `planned_max_reps` | INTEGER | yes | — |
| `planned_rir` | INTEGER | yes | — |
| `planned_rpe` | REAL | yes | — |
| `planned_weight` | REAL | yes | — |
| `scored_weight` | REAL | yes | — |
| `scored_min_reps` | INTEGER | yes | — |
| `scored_max_reps` | INTEGER | yes | — |
| `scored_rir` | INTEGER | yes | — |
| `scored_rpe` | REAL | yes | — |
| `last_progression_date` | TEXT | yes | — |
| `created_at` | TIMESTAMP | yes | `CURRENT_TIMESTAMP` |

**PK** `id`. **FK** `workout_plan_id` → `user_selection.id` CASCADE. No other index.

Every `scored_*` column is nullable, which is the contract that lets a user log partially — and
which the fatigue and progression code must handle. `workout_plan_id` is itself nullable, so a
log row can exist detached from any plan row.

`created_at` is the only session date. There is no separate `session_date`; date filtering keys
off this column.

### Progression

#### `progression_goals`

User-created targets. Written only by explicit user action; nothing writes here automatically.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `exercise` | TEXT | no | — |
| `goal_type` | TEXT | no | — |
| `current_value` | REAL | yes | — |
| `target_value` | REAL | yes | — |
| `goal_date` | DATE | no | — |
| `created_at` | DATETIME | no | — |
| `completed` | BOOLEAN | yes | `0` |
| `completed_at` | DATETIME | yes | — |
| `progression_option` | TEXT | yes | — |

**PK** `id`. No FK, no index. New goals store the metric in `goal_type` and optionally the clicked
card's exact title in `progression_option`. Application code validates the title against its metric.
The nine titles are stored values, so a rename requires migration notes. Some older rows hold a suggestion
type in `goal_type` (`double_progression_weight`, `reduce_weight`, `double_progression_reps` or
`maintain_progress`). Startup adds the nullable column to existing databases and preserves those rows.

### Volume planning

#### `volume_plans`

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `training_days` | INTEGER | no | — |
| `created_at` | DATETIME | no | — |
| `is_active` | INTEGER | no | `0` |
| `mode` | TEXT | no | `'basic'` |

**PK** `id`. **Index**: `idx_volume_plans_single_active` —
`UNIQUE (is_active) WHERE is_active = 1`.

That partial unique index is the interesting one: it permits any number of rows with
`is_active = 0` while allowing **at most one** active plan. The "only one active plan" rule is
enforced by the database, not only by application code. `is_active` and `mode` are `ALTER TABLE`
additions in `utils/database.py`.

#### `muscle_volumes`

Per-muscle allocation belonging to one volume plan.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `plan_id` | INTEGER | no | — |
| `muscle_group` | TEXT | no | — |
| `weekly_sets` | INTEGER | no | — |
| `sets_per_session` | REAL | no | — |
| `status` | TEXT | no | — |

**PK** `id`. **FK** `plan_id` → `volume_plans.id` CASCADE. No index beyond the PK — including
none on `plan_id`, so the child lookup is a scan.

### Profile and estimation

#### `user_profile`

Single row. Holds demographics for Workout Controls strength estimates and the app's calendar preference.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `gender` | TEXT | yes | — |
| `age` | INTEGER | yes | — |
| `height_cm` | REAL | yes | — |
| `weight_kg` | REAL | yes | — |
| `experience_years` | REAL | yes | — |
| `updated_at` | DATETIME | yes | — |
| `week_start` | TEXT | no | `'monday'` |
| `measurement_system` | TEXT | no | `'metric'` |

**PK** `id`, `CHECK (id = 1)`. All demographic fields are nullable.
`CHECK (week_start IN ('monday', 'sunday', 'saturday'))` limits the calendar choice.

At startup, `add_user_profile_tables()` adds `week_start` only if missing. Existing rows default
to Monday. Reading a missing row also returns Monday without creating a profile. A preference
save changes only `week_start`, preserving demographics and their `updated_at`. Erasing data
restores the default. A full database backup carries the setting, while program backups contain
only plans. Restoring a database that predates this column uses Monday after initialization.

`CHECK (measurement_system IN ('metric', 'imperial'))` limits the measurement choice.
The same initializer checks for this column separately before adding it. Both migrations
can run repeatedly in either order. Existing profiles default to Metric. Reading a missing
profile returns Metric without inserting a row. Saving the preference upserts only the
choice, preserving `week_start`, demographic values and their timestamp.

The migration leaves measurements untouched. Stored loads and lengths retain full precision
in kilograms and centimeters. Program backups carry the original loads and leave the Profile
setting alone on restore. Full database backups include the setting. Erase and pre-upgrade
database restores start in Metric.

#### `user_profile_lifts`

Reference lifts, one row per lift key.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `lift_key` | TEXT | no | — |
| `weight_kg` | REAL | yes | — |
| `reps` | INTEGER | yes | — |
| `updated_at` | DATETIME | yes | — |

**PK** `id`. **UNIQUE** `lift_key`. Weight and reps are nullable, so a lift can be present but
unfilled — which the estimator treats as absent rather than as zero.

#### `user_profile_preferences`

Rep-range preference per exercise tier. At most three rows.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `tier` | TEXT | yes | — |
| `rep_range` | TEXT | yes | — |
| `updated_at` | DATETIME | yes | — |

**PK** `id`. **UNIQUE** `tier`.
**CHECK** `tier IN ('complex', 'accessory', 'isolated')` and
`rep_range IN ('heavy', 'moderate', 'light')`.

### Learned calibration

Opt-in machinery that observes logged performance and proposes per-exercise starting numbers.
Off unless enabled.

#### `user_calibration_settings`

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `mode` | TEXT | no | `'off'` |
| `allow_related_exercise_learning` | INTEGER | no | `0` |
| `min_sessions_for_related` | INTEGER | yes | — |
| `updated_at` | DATETIME | yes | — |

**PK** `id`, `CHECK (id = 1)`. **CHECK** `mode IN ('off', 'suggest')` — the enum has exactly two
members, and neither of them applies anything automatically.

#### `learned_strength_calibrations`

One row per exercise the system has learned something about.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `exercise_name` | TEXT | no | — |
| `lift_key` | TEXT | yes | — |
| `primary_muscle` | TEXT | yes | — |
| `estimated_1rm` | REAL | yes | — |
| `suggested_weight` | REAL | yes | — |
| `suggested_min_reps` | INTEGER | yes | — |
| `suggested_max_reps` | INTEGER | yes | — |
| `suggested_rir` | INTEGER | yes | — |
| `suggested_rpe` | REAL | yes | — |
| `confidence` | TEXT | yes | — |
| `sample_count` | INTEGER | yes | — |
| `last_log_id` | INTEGER | yes | — |
| `last_observed_at` | TEXT | yes | — |
| `source` | TEXT | yes | — |
| `created_at` | DATETIME | yes | — |
| `updated_at` | DATETIME | yes | — |

**PK** `id`. **UNIQUE** `exercise_name`. `last_log_id` names a `workout_log` row but carries no
FK, so deleting that log row leaves the reference dangling.

#### `exercise_transfer_ratios`

How strength on one exercise maps onto another.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `source_exercise_name` | TEXT | no | — |
| `target_exercise_name` | TEXT | no | — |
| `source_lift_key` | TEXT | yes | — |
| `target_lift_key` | TEXT | yes | — |
| `ratio` | REAL | no | — |
| `load_basis` | TEXT | no | — |
| `relationship_type` | TEXT | no | — |
| `confidence` | TEXT | no | `'medium'` |
| `notes` | TEXT | yes | — |
| `created_at` | DATETIME | yes | `CURRENT_TIMESTAMP` |
| `updated_at` | DATETIME | yes | `CURRENT_TIMESTAMP` |

**PK** `id`. **UNIQUE** `(source_exercise_name, target_exercise_name)`.
**CHECKs**: `ratio > 0`;
`load_basis IN ('total_to_total', 'total_to_per_hand', 'per_hand_to_total', 'per_hand_to_per_hand')`;
`relationship_type IN ('same_lift_key', 'same_pattern', 'manual')`;
`confidence IN ('low', 'medium', 'high')`.

`load_basis` is the dumbbell trap made explicit — 40 kg of dumbbell bench press is 20 kg per
hand, and a ratio is meaningless without knowing which convention each side uses.

#### `ignored_calibration_transfers`

Transfers the user has dismissed.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `source_exercise_name` | TEXT | no | — |
| `target_exercise_name` | TEXT | no | — |
| `created_at` | DATETIME | yes | `CURRENT_TIMESTAMP` |

**PK** `id`. **UNIQUE** `(source_exercise_name, target_exercise_name)`.

### Fatigue

#### `fatigue_context_settings`

This row controls whether estimates and suggestions include a fatigue context badge and which workouts it summarizes.
Weekly Summary and Session Summary always display their projected fatigue badge.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `enabled` | INTEGER | no | `0` |
| `context_source` | TEXT | no | `'both'` |
| `context_period` | TEXT | no | `'this_week'` |
| `updated_at` | DATETIME | yes | — |

**PK** `id`, `CHECK (id = 1)`.
**CHECK** `context_source IN ('planned', 'logged', 'both')` and
`context_period IN ('this_session', 'this_week', 'last_4_weeks')`.

Default `enabled = 0`: the fatigue context badge is off until the user turns it on.

### Body composition

#### `body_composition_snapshots`

One row per measurement.

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `captured_at` | TEXT | no | — |
| `bodyweight_kg` | REAL | no | — |
| `height_cm` | REAL | no | — |
| `neck_cm` | REAL | yes | — |
| `waist_cm` | REAL | yes | — |
| `hip_cm` | REAL | yes | — |
| `age_years` | INTEGER | no | — |
| `gender` | TEXT | no | — |
| `bfp_navy` | REAL | yes | — |
| `bfp_bmi` | REAL | no | — |
| `fat_mass_kg` | REAL | yes | — |
| `lean_mass_kg` | REAL | yes | — |
| `notes` | TEXT | yes | — |

**PK** `id`. **Index**: `idx_body_composition_snapshots_captured_at` on `captured_at DESC`.

The nullability encodes the two estimation methods: `bfp_bmi` is `NOT NULL` because height,
weight, age, and gender are always present, while `bfp_navy` is nullable because it needs the
circumference measurements, which are optional. `fat_mass_kg` and `lean_mass_kg` are nullable
for the same reason — they derive from whichever percentage was available.

### Program backups

Owned by `utils/program_backup.py`. **These are the first two entries in
`OWNED_TABLES_DROP_ORDER`** — see the erase note below.

#### `program_backups`

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `name` | TEXT | no | — |
| `note` | TEXT | yes | — |
| `backup_type` | TEXT | no | `'manual'` |
| `schema_version` | INTEGER | no | `1` |
| `item_count` | INTEGER | no | `0` |
| `created_at` | TIMESTAMP | yes | `CURRENT_TIMESTAMP` |

**PK** `id`. **UNIQUE** `(name, created_at)`.
**Indexes**: `idx_backups_created_at` on `created_at DESC`; `idx_backups_type`.

`create_backup()` writes `created_at` as naive **local** time (`datetime.now()`), not the
column's UTC default. The backup API returns it as ISO 8601 without an offset, the form a
browser reads as local time (#843).

`schema_version` is a **reserved informational label**, not an enforced compatibility contract:
it is written and returned but never read to make a decision, and `restore_backup()` is
deliberately version-blind. See [ADR-008](../DECISIONS.md). It is the column the *Constraint enforcement*
section above flags as unrelated to SQLite's `user_version`. Being `NOT NULL`, it also has no
reachable `NULL` state.

The column's own default is still `1`, but no backup takes it: `create_backup()` always writes
`BACKUP_SCHEMA_VERSION`, which is **`2`** since the four execution columns were added to
`program_backup_items`. A backup saved before that keeps `1`; the upgrade rewrites no
header.

#### `program_backup_items`

| Column | Type | Null | Default |
|---|---|---|---|
| `id` | INTEGER | yes | — |
| `backup_id` | INTEGER | no | — |
| `routine` | TEXT | no | — |
| `exercise` | TEXT | no | — |
| `sets` | INTEGER | no | — |
| `min_rep_range` | INTEGER | no | — |
| `max_rep_range` | INTEGER | no | — |
| `rir` | INTEGER | yes | — |
| `rpe` | REAL | yes | — |
| `weight` | REAL | no | — |
| `exercise_order` | INTEGER | yes | — |
| `superset_group` | TEXT | yes | NULL |
| `execution_style` | TEXT | yes | NULL |
| `time_cap_seconds` | INTEGER | yes | NULL |
| `emom_interval_seconds` | INTEGER | yes | NULL |
| `emom_rounds` | INTEGER | yes | NULL |

**PK** `id`. **FK** `backup_id` → `program_backups.id` CASCADE.
**Index**: `idx_backup_items_backup_id`.

The last four columns are declared in the `CREATE TABLE`, and `initialize_backup_tables()` adds
any that are missing to an existing table by `ALTER TABLE`, as it does for `superset_group`.
They postdate this document's derivation revision: their rows above were read back with
`PRAGMA table_info` on 2026-11-14, from a freshly created table and from an older table after
the migration, and the two agree.

**A snapshot contains plan rows and nothing else.** Compare this column list to
`user_selection`: there is no logged history, no profile, no goals, no body composition, no
volume plan, and no settings. Backing up and restoring does not preserve anything but the
program.

**It does carry every plan column except `id`**, the four execution columns included, so an
exercise's AMRAP or EMOM settings survive a backup and restore. Two differences from
`user_selection` are deliberate:

- `execution_style` defaults to `NULL` here, not `'standard'`. `NULL` means *missing*: it is
  what a row saved before the columns existed reads as, and restore writes `'standard'` for it.
  A missing timing value is restored as `NULL`, never as a default.
- The values are copied as stored and are not validated when the backup is taken. Restore
  checks them against a pinned acceptance contract (`utils/backup_execution_contract.py`) and
  refuses the whole restore — changing nothing — when a row it would write holds an execution
  value it cannot interpret. See [ADR-015](../DECISIONS.md) and
  [`APP_FLOW.md`](APP_FLOW.md#what-restore-actually-does).

---

## What an erase actually destroys

After confirmation and the [snapshot check](APP_FLOW.md#the-erase-contract),
`POST /erase-data` calls `erase_user_data()` in `utils/erase.py`. The writer clears
16 of the 20 application tables. It starts with `workout_log` so logs go before their
plan rows, then follows `OWNED_TABLES_DROP_ORDER` in `utils/schema_registry.py` for
the remaining tables. The deletes run in this order.

1. `workout_log`
2. `program_backup_items`, `program_backups`
3. `ignored_calibration_transfers`, `exercise_transfer_ratios`,
   `learned_strength_calibrations`, `user_calibration_settings`
4. `fatigue_context_settings`, `user_profile_preferences`, `user_profile_lifts`,
   `user_profile`, `body_composition_snapshots`
5. `user_selection`, `progression_goals`, `muscle_volumes`, `volume_plans`

**Erase clears the Backup Center library** even when the current plan is empty.
The tables stay in place. Erase resets their AUTOINCREMENT counters in `sqlite_sequence`
when present. It keeps `exercises`, `exercise_isolated_muscles` and `catalog_version`,
including custom exercises and catalog edits. The generation is excluded from user-data
detection and changes exactly once in the erase transaction, even on an empty erase.

### Historical protection indexes

A converted database can carry both `ix_953_catalog_name_v1` and `ix_953_plan_order_v1`.
The plan index prevents startup from inferring links for historical logs with NULL plan IDs.
Erase removes those logs, so it drops the valid plan index and retains catalog protection.
Ordinary startup can then link **new** matching log and plan rows. An index with the wrong
table or key, or a plan index without its catalog partner, fails validation before deletion.
On an analyzed database SQLite removes statistics belonging to the dropped index.
Other statistics remain part of the preservation check.

### What the transaction verifies

The writer checks for remaining user rows, their counters and the plan index before committing.
It verifies the exact new generation separately. A rollback restores the original value.
It compares digests of the other schema definitions, retained table content and unrelated
counters. For ordinary tables the comparison includes the implicit row ID exposed
by `_rowid_`. A custom column of that name can hide it. Tables declared `WITHOUT ROWID`
use their stored keys. The comparison detects changes such as a cascade into a retained row.
It cannot establish which triggers ran or detect a change undone before the comparison.
The checks apply to the database opened for the transaction. They cannot guarantee that
another process will leave that file at the same path after the connection closes.

See [the erase contract](APP_FLOW.md#the-erase-contract) for refusal, rollback and
restart behavior. Recovery from a saved SQLite copy is manual.

---

## Where the database lives

One resolver, `utils/runtime_paths.py`, owns every mutable path — so the same schema described
above lives in a different place in a source checkout than in a frozen install.

The precedence rules, the legacy-database migration, and the corruption-recovery behavior are
owned by [`../../.claude/rules/database.md`](../../.claude/rules/database.md) and are deliberately
not restated here.
