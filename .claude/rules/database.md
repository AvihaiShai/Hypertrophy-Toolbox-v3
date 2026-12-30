---
paths:
  - "utils/database.py"
  - "utils/db_initializer.py"
  - "utils/schema_registry.py"
  - "utils/catalog_upgrade.py"
  - "utils/config.py"
  - "utils/db_isolation.py"
  - "scripts/run_isolated.py"
  - "utils/runtime_init.py"
  - "utils/runtime_migration.py"
  - "utils/runtime_paths.py"
  - "utils/upgrade_guard.py"
  - "utils/program_backup.py"
  - "utils/auto_backup.py"
---

# Database guide

## Schema

> The full runtime schema is **20 tables**.
> Five modules create them — `utils/db_initializer.py`, `utils/database.py`,
> `utils/program_backup.py`, `utils/catalog_upgrade.py`, `utils/reset_generation.py` — and `utils/schema_registry.py` adds one
> column by `ALTER TABLE`. Field-level detail (every column, type, nullability, default, unique
> constraint, index, CHECK, and the enforced-versus-by-convention relationship split) is in
> [`docs/product/BACKEND_SCHEMA.md`](../../docs/product/BACKEND_SCHEMA.md), derived by PRAGMA from
> a freshly built database. Read that before concluding a table or column does not exist.

## DatabaseHandler pattern (required for all DB access)
```python
from utils.database import DatabaseHandler
with DatabaseHandler() as db:
    rows = db.fetch_all("SELECT ... WHERE col = ?", (value,))    # list[dict]
    row = db.fetch_one("SELECT ... WHERE id = ?", (id,))         # dict | None
    db.execute_query("INSERT INTO t (c) VALUES (?)", (val,))     # write (locks)
```
Slow queries (>100ms) auto-logged as WARNING (`DatabaseHandler.execute_query`, `fetch_one` and `fetch_all` in `database.py`).

## Adding a DB table — three places

Every schema build goes through one registry, `run_all_initializers()` in
`utils/schema_registry.py`: `init_runtime()` (`utils/runtime_init.py`) on startup, including
its upgrade paths, and the test suite's `schema_template` in `tests/conftest.py`
(`force_base=True`). `erase_data()` in `app.py` does not build schema. It clears rows through
`erase_user_data()` in `utils/erase.py`. An initializer that receives `db` must not commit, roll
back or open its own connection, because the startup upgrade transaction commits once. Neither
`app.py` nor `tests/conftest.py` calls an `add_*_table()` function directly. Root `CLAUDE.md` §2
states the current model.

1. Write creation function in `utils/database.py`:
```python
def add_myfeature_table() -> None:
    with DatabaseHandler() as db:
        db.execute_query("""CREATE TABLE IF NOT EXISTS myfeature (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ...
        )""")
```
2. Add it to `run_all_initializers()` in `utils/schema_registry.py`; startup and the test
   `schema_template` both pick it up from there.
3. For user state, add the table to `OWNED_TABLES_DROP_ORDER` and the `clean_db` fixture's
   `DELETE` list in `tests/conftest.py`. Check the foreign keys. Erase clears `workout_log`
   first, then the remaining registry entries in order. Keep each child before its parent.
   Update the independent expected statements in `tests/test_erase_data_outcomes.py`.

## Connection config
`_configure_connection()` in `utils/database.py` sets these PRAGMAs per connection:
- `foreign_keys = ON`
- `busy_timeout = 30000` ms
- If `FLASK_DEBUG=1` (the database default) or `FLASK_ENV=development`, use `DELETE` journal mode and `FULL` sync. Otherwise use `WAL` and `NORMAL`.

With `FLASK_DEBUG` unset, `main()` in `app.py` defaults it to `'0'`. Running `python app.py` then starts Flask without debug mode while the database uses `DELETE` and `FULL`.

## Thread safety
`DatabaseHandler.execute_query()` and `executemany()` serialize writes with `_DB_LOCK` (`threading.RLock` in `utils/database.py`).
While a request is guarded, each of these write statements reserves the writer and compares the reset generation first (`utils/write_guard.py`). Without a guard (startup, scripts, tests calling utils directly) nothing changes.

## Seed database
`data/catalog.seed.db` is an immutable, physically sanitized catalog asset.
`bootstrap_runtime_database()` in `utils/catalog_seed.py` copies it atomically
to a missing configured `DB_FILE` during `init_runtime()`. Startup validates and
hashes the private copy before publication. After schema initialization the
publisher inserts that identity only if no other startup has recorded one.
Existing databases are never replaced. The bootstrap is deliberately not called by
`DatabaseHandler`, config imports, or `run_all_initializers()`, so isolated
tests and explicit empty-schema initialization remain empty. Where the catalog's
values came from is recorded in `docs/product/CATALOG_PROVENANCE.md`; a change to
seed values adds a line to its "Later changes" section.

The #1072 seed stores preferred labels and isolated-muscle keys. No startup step
converts existing labels or pairs. The reversible record in `tests/fixtures/catalog_labels_1072.json`
is for tests and Routine Review evaluation only. Undo #1072 before reconstructing #1083 history.

For an approved seed repair, start with an isolated copy of the current shipped
seed. Never use a live database or a personal backup. Check the expected old
values before applying the approved changes in one transaction. Commit, run
`VACUUM`, check integrity and foreign keys, then compare the schema and every
table with the original. Publish only the exact approved differences. Keep all
released content hashes in order and append one for the final seed. Replace
that unreleased hash if the seed changes during review.

On corruption, `_attempt_database_recovery()` quarantines the bad file as
`<name>.corrupted_<timestamp>` (`QUARANTINE_MARKER` / `QUARANTINE_STAMP_FORMAT` in
`utils/database.py`) and a fresh empty DB is created on next init. `utils/auto_backup.py` reads the
same name: `describe_quarantine()` feeds the page-wide notice (`inject_recovery_notice` in
`app.py`), and snapshot rotation keeps the newest `AUTO_BACKUP_KEEP` snapshots stamped at or before
the oldest quarantined file while it exists.

## Runtime paths (`utils/runtime_paths.py`)
One resolver owns every mutable path. Precedence, highest first: `DB_FILE`
(database only) → `HT_RUNTIME_DIR` (whole runtime tree) → frozen per-user OS
data directory → the repository. Never derive a runtime path from `__file__`,
and never create runtime directories at import time — `get_db_connection()`
creates a missing database parent, and logging creates its own directory.

Database, backups, and logs all follow the resolver. A frozen install writes to
`%LOCALAPPDATA%\HypertrophyToolbox\` and adds nothing to its own installation
directory; a source checkout still uses `<repo>/data` and `<repo>/logs`.

`utils/runtime_migration.py::prepare_runtime_database()` runs in `init_runtime()`
**before** `bootstrap_runtime_database()` — seeding first would create an empty
database that migration would then correctly decline to replace. It opens the
legacy database `mode=ro`, refuses when `-wal`/`-journal` sidecars are
outstanding, verifies the copy (`integrity_check`, `foreign_key_check`, row
counts) before publishing it atomically, and never deletes or writes to the
original. A `MigrationError`, `sqlite3.Error` or `OSError` failure returns the
legacy path and logs recovery steps; any other exception propagates. It never
seeds a clean database after finding real data.

## Isolation of tests, agents and tools (`utils/db_isolation.py`)
A process with `HT_DB_ISOLATION=required`, `TESTING=1`, `CLAUDECODE` or `CODEX_THREAD_ID`
in its environment is **isolated** for its whole life. It may use a database, a runtime folder
or a file log only inside the folder of its own active *isolation run*. Everything else is
refused and nothing falls back. There is no override. A launch without a marker, which is how
the owner starts the app, behaves as before.

| Need | Use |
|---|---|
| Verify the app as an agent | `scripts/run_isolated.py agent` ([launch, check and stop](../skills/run-hypertrophy-toolbox/SKILL.md)) |
| Run one command | `scripts/run_isolated.py exec [--seed functional\|visual] -- <command>` |
| Pytest | Nothing. `tests/conftest.py` makes one run per session and its workers join it |
| Browser tests | `npm run test:e2e`. See [`docs/E2E_TESTING.md`](../../docs/E2E_TESTING.md#isolation-runs) |
| A Python launcher | `isolated_run()` in `scripts/launcher_isolation.py`. It serves the app through `serving()`, `load_app()` and `serve()` in `scripts/run_server.py` |
| A Node script | `startIsolatedApp()` in `scripts/isolated-app.cjs` |

- A run is always a **new** folder. `private/` holds the database and runtime, and is deleted
  only when the program that requested the run saw a pass without any refusal. `logs/`,
  `reports/` and the record always stay. A run expires after 24 hours.
- **New code that opens, creates, replaces or deletes a database** calls `require_database(path)`
  first. A starting database goes through `require_source()`. A builder that has no reason to touch
  personal data also calls `refuse_personal()`, which applies without a marker too.
  `tests/test_tool_isolation.py` fails for a file that opens SQLite without a check.
- An audit hook backs these checks up. It cannot see SQL `ATTACH` or other programs.
- A refusal that code swallows still fails: it is recorded in the run's `refusals-*.jsonl`, the
  process ends with exit code 86, pytest fails the test, and `run_isolated.py`, the npm runner and
  the launchers return 86. A direct `npx playwright test` fails the test that caused it. A test
  that expects a refusal uses `expected_refusal()`. Never remove a marker to get past one.
- **A test server belongs to its run.** `RunCheck` wraps the whole app in `create_app()`. The
  server of a run names itself in the reply headers `X-HT-Run` and `X-HT-Process`. A request that
  names another run gets status 409 before Flask sees it, also from the owner's app. Every request
  is refused once the run is over. In an ordinary launch without that request header nothing changes.
- **Serve an app for a test only through `scripts/run_server.py`.** Its owner holds the port until
  the test client has gone, so no other server can answer in between. Without an active run and its
  owner it does not even import the app, also in a shell without a marker. It refuses port 5000, an
  archive without `create_app()` and an app that uses other paths. It also refuses a write that
  names no run. `tests/test_run_server.py` fails for a script in `e2e/` or `scripts/` that runs
  a web server itself. Its one exception, the Puppeteer regression, only reads and checks the run ID
  before it starts.
- A run ID is public. The token it comes from is not: never print it or put it in a report.

This prevents accidents. It is not a security boundary.

## Schema upgrades (`utils/upgrade_guard.py`)
`prepare_schema_upgrade()` runs in `init_runtime()` before the first initializer. It
inspects the existing database on a connection that cannot write.

1. Refuse unsupported layouts or values that cannot be preserved. Missing exercise parents,
   dangling links in cascading log layouts and conflicting keys are examples.
2. When any table holds a row and an upgrade needs missing tables, columns or a layout rebuild,
   write `auto_backup/pre_upgrade_<stamp>.db` and verify the copy. Raise `UpgradeBackupError`
   if verification fails. Snapshot rotation never deletes these files.
3. Convert supported historical layouts atomically. Preserve IDs, sequences, mappings, saved
   positions and valid or NULL log links. For the October non-cascading log only, clear links
   to deleted plan rows after verifying the backup and the copied rows. Report the count only
   after commit. Assign missing positions in ID order after the
   highest saved position. Roll back on failure.

The tracked October 30 and November 11 databases shipped with a quoted, keyless
catalog. Match the stored SQL before rebuilding it with a name key. The November 15
additive path retains both normalization triggers only when their full stored SQL,
owners and alias table match the shipped definitions. Compare fixture schemas with
the original database blobs, including triggers and indexes. An initializer alone
cannot reproduce the file a user launched.

An otherwise current database can retain the October `muscle_volumes` table. Its exact stored
SQL independently requires a verified backup and a rebuild with cascading plan deletion.
Leave existing protection markers intact. The conservative dependency check can refuse a
custom trigger that mentions a protected table even inside quoted text.

It opens the file with `sqlite3` directly because `DatabaseHandler` can switch the journal mode
or quarantine the file, and the inspection must come before any change.

During conversion, `migration_transaction()` owns the `DatabaseHandler`. Schema and
row comparisons read its existing connection directly so they see the uncommitted
changes and can compare raw SQLite text bytes. Writes use the handler.

When an initializer adds a column to an existing table, add it to `ADDED_COLUMNS`. A new table
belongs in `OWNED_TABLES_DROP_ORDER` or `REQUIRED_TABLES`. `tests/test_upgrade_guard.py` fails if
either is missed, because that change would run without a backup.

Conversion records separate catalog and plan protection. Plan protection prevents inference
of historical NULL links. Erase clears those logs and drops the plan index only for a valid
pair, so later startups may infer links for new logs. It keeps the catalog index. SQLite
removes the dropped index's statistics on analyzed databases. See the
[transaction checks](../../docs/product/BACKEND_SCHEMA.md#what-the-transaction-verifies).

## Catalog upgrades (`utils/catalog_upgrade.py`)
The seed only initializes a new install. `upgrade_catalog_from_seed()` brings an
existing runtime catalog up to the shipped one and runs from `init_runtime()`
only — never from `run_all_initializers()`, which the test suite uses to build
deliberately empty schemas.

Additive and update-only. It inserts exercises the runtime database lacks
(with their isolated muscles), refreshes only `movement_pattern`,
`movement_subpattern`, `youtube_video_id`, `media_path` on existing rows, and
**never deletes or renames**. Everything else is user-owned: `save_exercise()`
lets a user rewrite an exercise's muscle groups, equipment, mechanic, and
difficulty — including on catalog exercises — and derives
`exercise_isolated_muscles` from `advanced_isolated_muscles`. A `NULL` shipped
value never overwrites a populated one. Protected historical catalogs retain existing metadata.
Missing shipped exercises and mappings can be added, and metadata columns introduced by the same
upgrade can be populated.

The SHA-256 over the shipped rows identifies the catalog in `catalog_version`
(catalog metadata excluded from `OWNED_TABLES_DROP_ORDER`). Outside first
publication and verified conversion, automatic changes require a recognized
prior record and a recognized successor. With uncertain history and apparent
changes, startup preserves both catalog tables and logs one warning with the
reason. Repairing a plan column alone gives no catalog authorization.
If a protected schema repair adds metadata columns and the catalog refresh
is deferred, a partial index per new column marks the pending backfill. The next
authorized refresh fills only NULL values in those columns and drops the
indexes in the same transaction as the receipt. Pre-existing columns stay intact.
Adding a column to `save_exercise`'s editable list
fails `tests/test_catalog_upgrade.py`.

## Env vars (`utils/config.py`)
| Variable | Default | Effect |
|---|---|---|
| `DB_FILE` | `<runtime root>/data/database.db` | SQLite path; wins over every resolved path. Tests patch `utils.config.DB_FILE` directly. |
| `HT_RUNTIME_DIR` | unset | Relocates the whole runtime tree (database, backups, logs) in one move. The supported portable-install mechanism. |
| `FLASK_DEBUG` | `'0'` in `main()` in `app.py`; `'1'` in `_configure_connection()` | Controls Flask debug AND journal mode |
| `FLASK_USE_RELOADER` | `'0'` | Auto-reload (off by default — avoids WAL corruption) |
| `TESTING` | unset | Set to `'1'` by `tests/conftest.py`. Also [isolates](#isolation-of-tests-agents-and-tools-utilsdb_isolationpy) the process |
| `HT_DB_ISOLATION` | unset | `required` isolates the process. Any other value is an error |
| `HT_ISOLATION_RUN`, `HT_ISOLATION_TOKEN` | unset | Set by a run's requester for its children. Never set or print them by hand |
| `HT_RUN_ID` | unset | The public ID of that run. A browser script sends it as `X-HT-Run` |
| `HT_SERVER_SOCKET`, `HT_SERVER_REQUESTER` | unset | From a run's owner to its server: the open port, and the process whose end frees it |
| `MAX_EXPORT_ROWS` | `1000000` | Export cap |

## Startup sequence (`init_runtime()`, `utils/runtime_init.py`)
Importing `app` does none of this. Only the entry points call `init_runtime()` —
`main()` in `app.py`, `app_launcher.main()` and `create_initialized_app()` — once per
process; a repeat with the same database and runtime root is a no-op, and a different
one raises `RuntimeError`.
```
init_runtime():
  prepare_runtime_database()      ← moves a legacy database to the runtime root, once
  utils.config.DB_FILE = ...      ← whatever that decided (legacy path on failure)
  bootstrap_runtime_database()    ← copies catalog seed only when DB_FILE is missing
  prepare_schema_upgrade()        ← inspects, backs up or refuses; skipped when the seed just ran
  historical conversion: rebuild, run registry and apply protected catalog in one transaction
  protected restart: maintain missing positions and apply protected catalog updates
  ordinary startup: run_all_initializers(force_base=False), then upgrade_catalog_from_seed() unless seeded
  create_startup_backup(require_user_data=True)  ← skipped for the first-run seed copy and when no owned table holds a row
```
Under the reloader only the serving child of `python app.py` calls it. The per-table
`initialize_*` / `add_*_table` functions are registered in `utils/schema_registry.py`, not
called individually from `app.py`. Seeding and the catalog upgrade run **only** from
`init_runtime()`, never from `run_all_initializers()`: the test suite creates empty schemas on
purpose, and its `app` fixture is `create_app()` without `init_runtime()`.

`user_selection.exercise_order` is not in the base schema: `initialize_exercise_order()`
(`utils/schema_registry.py`) adds it by `ALTER TABLE`. The pre-migration guard that follows
from this is under Gotchas in `routes/CLAUDE.md`.

## Typical failures
See [Typical failures](debugging.md#typical-failures) for database locks, an empty exercise list and foreign key errors.
