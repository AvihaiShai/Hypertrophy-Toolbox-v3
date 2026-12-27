---
paths:
  - "routes/**/*.py"
---

# Routes guide

> **Changing a route's behavior or outcomes?** Its user-facing description lives in
> [`docs/product/APP_FLOW.md`](../../docs/product/APP_FLOW.md) — per-page control tables mapping
> each control to its endpoint, method, and success / no-result / failure outcome. Update the
> matching row in the same change. This file owns the *pattern*; that one describes the *shipped
> behavior*.

## Response contract (`utils/errors.py`)
```python
# success_response()  {"ok": True, "status": "success", "data": ..., "message": ..., "requestId": ...}
# error_response()    {"ok": False, "status": "error", "message": ..., "error": {"code": ..., "message": ..., "requestId": ...}}
```
`is_xhr_request()` in `utils/errors.py` checks for `X-Requested-With: XMLHttpRequest`, `application/json` in `Accept`, or an `/api/` prefix.

**All JSON routes must use `success_response()` / `error_response()`** (legacy `success`/`error` exceptions cleaned up 2026-05-21).

The replace-exercise "no result" cases (`NO_CANDIDATES`, `DUPLICATE`, `SELECTION_FAILED` in `routes/workout_plan.py`) intentionally pass `status_code=200` to `error_response()` so the response is `200 + {"ok": false, "error": {"code": "...", "reason": "..."}}` — the JS swap handler in `static/js/modules/workout-plan.js` keys off `error.reason` rather than HTTP status, and the E2E spec `e2e/replace-exercise-errors.spec.ts` mocks the same shape. If you add a new "couldn't be processed" outcome, follow the same pattern: `error_response("CODE", "message", 200, reason="...")`.

## Endpoint template
```python
from flask import Blueprint, request
from utils.errors import success_response, error_response
from utils.logger import get_logger

myfeature_bp = Blueprint('myfeature', __name__)
logger = get_logger()

@myfeature_bp.route('/api/myfeature', methods=['POST'])
def my_endpoint():
    try:
        data = request.get_json() or {}
        field = data.get('field')
        if not field:
            return error_response("VALIDATION_ERROR", "field is required", 400)
        result = do_something(field)
        return success_response(data=result, message="Done")
    except Exception as e:
        logger.exception("Error in my_endpoint")
        return error_response("INTERNAL_ERROR", "Unexpected error", 500)
```

## Adding a feature end to end
- [ ] Create `utils/myfeature.py` with business logic.
- [ ] Add `from utils.logger import get_logger` + `logger = get_logger()` at module top.
- [ ] Create `routes/myfeature.py` with a blueprint (template above).
- [ ] Complete [blueprint registration and its test oracle](#adding-a-blueprint--three-places).
- [ ] If a new table is needed, follow `.claude/rules/database.md`.
- [ ] Create `templates/myfeature.html` extending `{% extends "base.html" %}`.
- [ ] Create `static/js/modules/myfeature.js`; use `apiFetch` or `api` from `fetch-wrapper.js`.
- [ ] Add nav link in `templates/base.html` navbar.
- [ ] Write tests in `tests/test_myfeature.py`.

## Adding a blueprint — three places
1. Create `routes/newbp.py` with `newbp_bp = Blueprint('newbp', __name__)`
2. In `app.py`: `from routes.newbp import newbp_bp` + add `newbp_bp` to the blueprint tuple registered inside `create_app()`
3. Add `"newbp"` to `EXPECTED_BLUEPRINTS` in `tests/test_app_factory.py` — the one deliberate second site, a test oracle

The tests' `app` fixture is `create_app()` itself, so missing step 2 = 404s in production and in every test; missing step 3 fails `test_app_factory.py`.

## Filters & SQL injection prevention
Two layers:
1. **Column whitelist** — Call `validate_column_name()` in `utils/filter_registry.py` before using any dynamic column name. It checks `ALLOWED_COLUMNS`, re-exported by `routes/filters.py`.
2. **Parameterized values** — `FilterPredicates.build_filter_query()` in `utils/filter_predicates.py` binds values with `?`. Fields in `PARTIAL_MATCH_FIELDS` use `LIKE ?` with `%value%` (via the mapping table for `advanced_isolated_muscles`). Other fields use exact matches.

To add a filterable column:
- [ ] Add to `ALLOWED_COLUMNS` in `utils/filter_registry.py`
- [ ] Add to `FilterPredicates.VALID_FILTER_FIELDS` in `utils/filter_predicates.py`
- [ ] If partial match: add to `PARTIAL_MATCH_FIELDS`
- [ ] If muscle-type: add mapping in `SIMPLE_TO_DB_MUSCLE` / `SIMPLE_TO_ADVANCED_ISOLATED` (`routes/filters.py`)

## Input validation
Validation is currently path-specific; do not assume browser input attributes are a
server contract. `utils/workout_validation.py` applies the shared persisted-workout
bounds: weight **0–1000 kg inclusive**, RIR **0–10 inclusive**, and minimum reps no
greater than maximum reps. Plan sets and plan rep bounds are whole numbers of **at least
1**; scored reps are whole numbers of **at least 0** (#596). These bounds are enforced for
plan add/update, plan-to-workout-log import, program restore, and scored-log update paths;
invalid writes use the standard HTTP 400 `VALIDATION_ERROR` envelope, and restore skips and
reports an invalid row instead. Scored-log fields retain their nullable/blank
clear contract, while plan required-field validation continues to reject supplied blanks.

## Writes need the page generation
Every routed non-`GET`/`HEAD`/`OPTIONS` request is protected by default (`utils/generation_enforcement.py`): it must send the current `X-HT-Generation` once, or gets 409 `STALE_GENERATION` (503 `GENERATION_UNAVAILABLE` if the stored value is unreadable) before the route runs.
A new read-only `POST` must be added to `READ_ONLY_POSTS` there and to the inventory in `tests/test_generation_route_matrix.py`; a write inside it raises.
Write only through `DatabaseHandler.execute_query()` / `executemany()`: a raw `connection.execute` write bypasses the per-statement check in `utils/write_guard.py`.

## Auth boundaries
**No authentication exists.** Single-user local app. `POST /erase-data` (`erase_data()` in `app.py`) requires `{"confirm": "ERASE_ALL_DATA"}` in body; requests without it return 400. It also requires the current generation, checked after the database checks and before the snapshot. A pre-erase snapshot writes to `data/auto_backup/` before wiping. **Do not expose this app to an untrusted network.**

## Filename sanitization
`utils/export_utils.py` has `sanitize_filename()` to strip path traversal and dangerous characters from export filenames.

## Logger pattern
```python
from utils.logger import get_logger
logger = get_logger()
```
Never use `print()` or `logging.getLogger(...)` directly.
