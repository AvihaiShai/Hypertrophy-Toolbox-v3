---
paths:
  - "utils/logger.py"
  - "utils/request_id.py"
  - "utils/errors.py"
  - "logs/**"
---

# Debugging guide

## Request tracing
1. `add_request_id_middleware()` in `utils/request_id.py` stores the incoming `X-Request-ID` or a new ID from `generate_request_id()` in `flask.g.request_id`.
2. The middleware returns it in `X-Request-ID`. In `utils/errors.py`, `success_response()` uses `requestId` and `error_response()` uses `error.requestId`.
3. `RequestIdFilter` in `utils/logger.py` adds the ID to log records.
4. Log format: `%(asctime)s [%(levelname)s] [%(request_id)s] %(name)s: %(message)s [%(filename)s:%(lineno)d]`

## Searching logs
The first `get_logger()` call in `utils/logger.py` sets up `<runtime root>/logs/app.log` (10 MiB, five backups) and the console (INFO+). There is no per-request access or timing log. `setup_logging()` takes no app and attaches no request hooks.

## Slow request detection
- Queries >100ms: WARNING from `DatabaseHandler.execute_query`, `fetch_one` and `fetch_all` in `database.py`.

## Typical failures
| Symptom | Cause | Evidence |
|---|---|---|
| `database is locked` | Concurrent writes (e.g. reloader spawned 2 processes) | Check `_DB_LOCK` in `utils/database.py`; disable reloader |
| Empty exercise list on fresh start | Catalog seed not bootstrapped | `bootstrap_runtime_database()` in `utils/catalog_seed.py` |
| `FK constraint failed` | Inserting a log with a `workout_plan_id` missing from `user_selection.id` | `_initialize_workout_log_table()` in `utils/db_initializer.py` |
| 404 on new route in production and tests | Missing blueprint registration | [Adding a blueprint](routes.md#adding-a-blueprint--three-places) |
| Missing or 0-exercise runtime database after starting through a `flask` command or a WSGI server | `FLASK_APP` (or `--app`) pointed at the module-level `app` object, or no target was set (Flask auto-discovers `app.py`). That object is uninitialized: `init_runtime()` never ran, so there was no migration, seed, schema pass, catalog upgrade or startup snapshot. A first request may create an empty database file. A normal restart skips seed copying into an existing file; in the scratch probe, schema initialization and catalog upgrade still recovered the catalog | Use the factory target `app:create_initialized_app` (`.vscode/launch.json`, `e2e/run_puppeteer_summary_regression.ps1`). Recovery (only for an empty file with no user data): stop the app, confirm the file has 0 exercises, delete it plus its `-wal`/`-shm` sidecars, restart |
| Effort factor is 1.0 | Both RIR and RPE are missing | `get_effort_factor()` in `utils/effective_sets.py` uses neutral effort. Other factors still apply. |
