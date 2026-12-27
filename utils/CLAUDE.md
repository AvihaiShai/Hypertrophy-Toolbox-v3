# utils/ — Orientation

## Purpose
All business logic and DB access. Routes call into here; nothing in here imports from `routes/`. Each module owns one concern.

## Conventions
- DB access via `with DatabaseHandler() as db:` only (`database.py`). No `sqlite3.connect()` calls.
- Logger via `get_logger()` (`logger.py`). Never `print()` or a custom logger.
  Three exceptions write to stdout/stderr, because `get_logger()` would create the runtime
  tree as a side effect: `python_version.py`, the pre-flight interpreter guard, whose
  batch-file callers need the message on stderr (rationale in its docstring),
  `maintenance.py`, whose disabled rebuild command must refuse without creating runtime files,
  and `db_isolation.py`, which reports a refusal while the process ends.
- `db_isolation.py` uses only the standard library, because launchers load it by file path beside
  an older copy of the app. Call its `require_database()` before opening or replacing a database
  file ([rule](../.claude/rules/database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy)).
- Normalize before persisting: `normalize_muscle()`, `normalize_equipment()`, etc. from `normalization.py`.
- `utils/__init__.py` is **not** an authoritative facade for new code — import the concrete module (`from utils.db_initializer import ...`).
- Every calendar-week total must read Profile's first day through `utils.week_start.get_week_start()` once per operation. Use that choice for `week_bounds(local_date, choice)`, `week_label(choice)` and `picker_weekday(choice)` as applicable. Test each new consumer across a non-Monday boundary. For example, with Sunday selected, a late Saturday workout and an early Sunday workout fall in different weeks. Keep rolling windows and undated plan totals independent of this setting.

- Read the Profile measurement choice once per operation with `utils.measurement_units.get_measurement_system()`. Keep database values, API numbers, backups and Plan → Log transfers in full-precision kg/cm. Use the shared Python helpers at calculation and Excel boundaries and `static/js/modules/measurement-units.js` in browser views. Preserve original values for untouched fields. Only fresh estimates use the equipment grid. Progression uses one signed step from the actual load. Test each new consumer in both systems, including an off-grid edit and a unit switch.

## Gotchas
- **Effective sets are informational only** (`effective_sets.py`). Never auto-adjust or block user actions on them.
- See [Connection config](../.claude/rules/database.md#connection-config) for the different Flask and database defaults when `FLASK_DEBUG` is unset.
- **`internal_error` in `errors.py` is unreachable today, and correct.** The class-keyed `Exception` handler owns unhandled exceptions, and production code never calls `abort()`, so only an explicit `abort(500)` or a raised `InternalServerError` reaches it. Keep it: no request is logged by both handlers. Moved from §2 and §3c of the retired [app.py review plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/APP_PY_REVIEW_PLAN.md#3c-third-round-check--the-internal_error-candidate-2026-08-01).
- **`session_summary.py` vs `weekly_summary.py` — not duplicates.** `calculate_session_summary()` groups by routine with an optional date filter; `calculate_weekly_summary()` aggregates all routines weekly with no date filter and tracks frequency. The first imports only `EFFECTIVE_STATUS_MAP` from the second.

## See also
- `.claude/rules/database.md` — schema table, DatabaseHandler pattern, adding a table
- `.claude/rules/debugging.md` — logging / request-id / typical failures
- root [CLAUDE.md](../CLAUDE.md) §2–§3 (architecture, conventions) and §5 (risks)
