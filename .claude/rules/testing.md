---
paths:
  - "tests/**"
  - "e2e/**"
  - "static/js/**/*.test.js"
  - "tests/conftest.py"
  - "playwright.config.ts"
---

# Testing guide

## Baselines — do not hand-count

Every test total lives in the generated inventory, not in prose:

**[`docs/test_inventory/TEST_INVENTORY.md`](../../docs/test_inventory/TEST_INVENTORY.md)** — per-spec and per-file counts, the required-functional-gate size, per-file Vitest case counts, and the hard-wait tally. Machine-readable twin: `TEST_INVENTORY.json`, which additionally carries the full sorted list of Vitest case identities under `vitest.cases` — that is what catches a JS case being *renamed*, which no count can see.

```bash
.venv/Scripts/python.exe scripts/generate_test_inventory.py            # regenerate
.venv/Scripts/python.exe scripts/generate_test_inventory.py --check    # diff vs committed
```

CI regenerates and diffs it on every PR (`Test Inventory Drift` — a **required** branch-protection context; the job name carries no suffix). When your change moves a count, regenerate and commit the artifact in the same PR. Regeneration stops if a Vitest case would disappear from the inventory; name an intended deletion, skip or rename with `--retire '<file> > <case name>'`, once per case.

Hand-maintained totals previously rotted into five contradictory numbers at once — the counts that used to sit here were among them. See blindspot B3 in [`docs/TESTING_STRATEGY_PLANNING.md`](../../docs/TESTING_STRATEGY_PLANNING.md). Don't reintroduce one.

## Fixture hierarchy (`tests/conftest.py`)
```
schema_template (session)       — canonical empty schema, built once per worker
test_db_path (function)         — unique `tmp_path` SQLite file per test
  app (function)                — Flask app + a copy of schema_template, all 13 blueprints + erase-data route
    client (function)           — test client bound to the same isolated DB
    db_handler (function)       — DatabaseHandler at the same DB; verifies FK=ON
      clean_db (function)       — DELETEs all rows, preserves tables
        exercise_factory        — INSERTs into exercises
        workout_plan_factory    — INSERTs into user_selection (needs exercise)
        workout_log_factory     — INSERTs into workout_log (needs plan)
```

**Schema comes from a copy, not a rebuild.** `run_all_initializers()` commits
each DDL statement separately, and the pragma profile tests run under fsyncs
every one — `utils/database.py` defaults `FLASK_DEBUG` to `'1'`, selecting
`journal_mode = DELETE` + `synchronous = FULL`. Rebuilding the schema for every
`app` fixture therefore paid a per-statement fsync hundreds of times per run, so
`schema_template` builds it once per worker and `app` copies the file. The copy
is only sound because DELETE mode leaves no `-wal` sidecar; the fixture asserts
that, since a switch to WAL would otherwise yield a silently partial schema. The
erase-data route does not build schema. `schema_template` and the runtime-init
tests exercise the real initializers.

## DB patching pattern — critical
Tests swap DB by **assigning** `utils.config.DB_FILE` (never importing the value):
```python
import utils.config
utils.config.DB_FILE = test_db_path   # ← correct: modifies module attribute
```
`DatabaseHandler.__init__` in `utils/database.py` reads `utils.config.DB_FILE` at call time. If you import `DB_FILE` as a bare name at module scope, the patch won't apply.

## Common pitfalls
| Problem | Cause | Fix |
|---|---|---|
| `no such table` in test | Test bypassed conftest init path | Use the shared `app` / `client` / `db_handler` fixtures or run the same init helpers |
| Route returns 404 in test | Missing blueprint | For the shared `app` fixture, see [Adding a blueprint](routes.md#adding-a-blueprint--three-places). In a self-built minimal app, register the needed blueprint locally. |
| FK constraint failed | Child row without parent | Use `exercise_factory` before `workout_plan_factory` |
| `DatabaseIsolationError` or exit code 86 | Something reached a database, runtime or log outside the session's [isolation run](database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy), often because `utils.config.DB_FILE` was not patched | Use the `test_db_path`, `app` or `clean_db` fixture. A child process must inherit the environment. Never remove a marker |
| "Isolation run kept" after a run | A test failed, or a file was still open | The databases of failed tests are in `private/tmp` of that folder. Passing tests leave none |
| `pytest` command not found | System Python, not venv | Use `.venv/Scripts/python.exe -m pytest` |

## Prove the test can fail

For every new or strengthened test, regardless of framework, see the intended assertion fail before the fix or after an isolated, reversible change to the behavior. If that is impractical, demonstrate the same failure with a known-bad fixture or a replayed faulty response and explain why. A setup error does not count. Restore only your own temporary changes and confirm the test passes. Keep real data and approved baselines untouched during this check.

## Vitest rules

These apply to `static/js/**/*.test.js`.

- **Reset module state explicitly.** `vi.restoreAllMocks()` restores spies, not a module's top-level variables. For a module with top-level mutable state, call `vi.resetModules()` and re-import it in each test, or drive the state back through the module's own exported API. If only a re-import can reset the state, record that as a finding.
- **Copy fixtures from the live template.** Build the DOM in `beforeEach` with `document.body.innerHTML`, copied from the template that loads the module, and cite that template's path in a comment. Keep every attribute the module reads (`min`, `max`, `step`, `value`); without them, bounds tests pass vacuously. Clear `sessionStorage` and `localStorage` in `beforeEach`, because jsdom shares them across a file's tests.
- **Mock collaborators, never the module under test.** Put `vi.mock` at module top level, and spy on `fetch` with `vi.spyOn(globalThis, 'fetch')` rather than reassigning the global. Where a cross-module contract exists, assert the call's arguments, not only the call count.
- **Keep tests deterministic.** Use no real timers; a test that needs them pairs `vi.useFakeTimers()` with `vi.useRealTimers()` in `afterEach`. Do not depend on case order, the network, the filesystem, a dev server or SQLite, and spy on `Date.now()` or `Math.random()` before relying on them.

Moved from §4 of the retired [Step 12 Gate 0 packet](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md#4-determinism-fixture-and-mocking-rules).

## E2E fixtures
Fixtures: `e2e/fixtures.ts` exports `ROUTES`, `API_ENDPOINTS`, `SELECTORS`, `waitForPageReady()`, `waitForWorkoutPlanReady()`, `expectToast()` — plus a **legacy** `test` whose console collector substring-suppresses real null-dereference crashes and is opt-in per describe.

**New and migrated specs take `test` from `e2e/console-guard.ts` instead**, which fails on every console and page error and takes a per-block allowlist of anchored, wildcard-free patterns. `e2e/strict-fixtures.ts` re-exports the same guard with the allowlist removed from its type for the zero-allowance visual/redesign specs. The split is described in `e2e/CLAUDE.md` and bound by `tests/test_console_guard_contracts.py`.

All three fixture modules build on `e2e/static-replay.ts`, which builds on `e2e/run-guard.ts` (every test checks that the server belongs to its own isolation run) and replays repeated same-origin `200` static GETs from memory within a worker to relieve Windows connection pressure (ADR-014, #565). `PW_STATIC_REPLAY=0` disables it for a run; `test.use({ staticReplay: false })` disables it for a block. Wiring and the two native exceptions are bound by `tests/test_static_replay_contracts.py`.

## E2E test map

Per-spec counts are in [`docs/test_inventory/TEST_INVENTORY.md`](../../docs/test_inventory/TEST_INVENTORY.md), which also marks which specs feed the required functional gate. This table covers what the generator cannot derive: what each spec is *for*.

| Spec | User flow | Fixtures needed |
|---|---|---|
| `smoke-navigation.spec.ts` | Page loads, navbar links, full navigation cycle | None |
| `dark-mode.spec.ts` | Toggle dark mode, localStorage persistence | None |
| `nav-dropdown.spec.ts` | Desktop/mobile navbar behavior and actionability | None |
| `workout-plan.spec.ts` | Routine cascade, plan CRUD, filters, generator, controls, media | Exercises in DB |
| `workout-log.spec.ts` | Import/edit/delete/date/mobile/media flows | Plan + log entries |
| `summary-pages.spec.ts` | Weekly + session structure, Effective/Raw columns, contribution mode, pattern coverage | Exercises |
| `progression.spec.ts` | Page, selector, goals CRUD, methodology, status indicators | Exercises + log |
| `volume-splitter.spec.ts` | Sliders, modes, calculate/reset/export/history | None |
| `volume-progress.spec.ts` | Active-plan volume drawer behavior and geometry | Exercises in DB |
| `program-backup.spec.ts` | Backup Center CRUD, restore, confirmations, API | Plan data |
| `erase-flow.spec.ts` | Erase confirmation, recovery receipt and failure messages. The `NO_DATABASE` and `DATABASE_INCOMPLETE` replies are mocked. Verify those two refusals separately on an isolated server. `STALE_GENERATION` is tested mocked and against the real server. | None |
| `exercise-interactions.spec.ts` | Delete, replace, superset, inline edit, details | Exercises in plan |
| `accessibility.spec.ts` | Keyboard, ARIA, focus, skip links, contrast, plus a standards-based `@axe-core/playwright` WCAG scan over 11 routes × 2 themes and 3 deterministic states | None; injects its own rows for the populated-table state |
| `api-integration.spec.ts` | API contracts across core workflows | Varies |
| `empty-states.spec.ts` | Empty plan/log/filters/summaries | None |
| `error-handling.spec.ts` | Server 500/503, malformed JSON, double-click | None (mocked) |
| `superset-edge-cases.spec.ts` | Link >2/<2, delete, unlink, replace, persistence | 2+ exercises |
| `validation-boundary.spec.ts` | Negative, rep range, zero, RIR/RPE bounds, decimals | Exercise available |
| `browser-navigation-state.spec.ts` | Back button, refresh, deep-link | None |
| `replace-exercise-errors.spec.ts` | No alternative, all in routine, missing metadata | Specific setup |
| `body-composition.spec.ts` | Snapshot CRUD, BMI fallback, JS/Python parity | None |
| `fatigue.spec.ts` | Fatigue page, periods, empty/mobile/dark states | None; the two week-boundary tests set `created_at` through `e2e/scripts/set_fatigue_log_timestamps.py` |
| `fatigue-context.spec.ts` | Profile setting and advisory Workout Controls | Mocked estimate API |
| `fatigue-stage4-smokes.spec.ts` | Badge mobile geometry and dark contrast | None |
| `learned-calibration.spec.ts` | Calibration settings, actions, golden path | Profile + log data |
| `listener-cleanup.spec.ts` | Detached picker/dropdown listener cleanup | Exercises in plan |
| `ui-hardening.spec.ts` | Toast, form-state, modal keyboard/focus contracts | Varies |
| `user-profile.spec.ts` | Profile, lifts, settings, body map, insights | None |
| `visual.spec.ts` | Screenshot matrix across pages, three viewports and two themes | Visual seed |
| `visual-baseline-thumbnails.spec.ts` | Plan/log thumbnail screenshot matrix | Visual seed |
| `visual-field-separator.spec.ts` | Rendered separator/outline contrast, 7 surfaces × 3 viewports × 2 themes (computed styles, no screenshots — runs in the required functional gate) | None; injects its own rows |

Support files:
- `e2e/fixtures.ts` — route constants, selectors, helpers, and the legacy console collector
- `e2e/run-guard.ts` — base of every `test`: the server must belong to the run, and a recorded refusal fails the test
- `e2e/console-guard.ts` — strict console/page-error guard with a per-block allowlist
- `e2e/strict-fixtures.ts` — the same guard, narrowed to zero allowance
- `e2e/puppeteer_mcp_summary_regression.py` — Python-based Puppeteer regression (not Playwright)
- `e2e/run_puppeteer_summary_regression.ps1` — PowerShell runner for above, inside an isolation run; serves `flask run --no-reload` against the `app:create_initialized_app` factory, which initializes the runtime database
- `e2e/scripts/seed_summary_regression_db.py` — DB seeder for regression testing

## Adding a new blueprint — the test app follows automatically
The shared `app` fixture in `tests/conftest.py` uses `create_app(config_overrides=...)`. Follow [Adding a blueprint](routes.md#adding-a-blueprint--three-places) for registration and the test oracle.
