# CLAUDE.md

Operational guidance for Claude Code. Keep this file under 200 lines and limited to what most tasks need. Subsystem-specific detail lives in `.claude/rules/*.md` and loads only when the matching files enter context. For migrated public work, read the owning [GitHub issue](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues) for current status and decisions; [`docs/OPEN_WORK_EXECUTION_PLAN.md`](docs/OPEN_WORK_EXECUTION_PLAN.md) retains unmigrated entries and sequencing. Folder orientation lives in `<dir>/CLAUDE.md` files.

---

## 1. Product Intent

A local-first Flask web app for designing, logging, and analyzing hypertrophy (muscle-building) resistance-training programs. Single user, no auth, runs on `localhost:5000`. Core workflows: Plan (`/workout_plan`), Log (`/workout_log`), Analyze (`/weekly_summary`, `/session_summary`), Progress (`/progression`), Distribute (`/volume_splitter`), Profile (`/user_profile`) and Backup (`/api/backups`). Per-page controls and outcomes: [`docs/product/APP_FLOW.md`](docs/product/APP_FLOW.md).

### Key terminology
| Term | Meaning |
|---|---|
| RIR | Reps In Reserve — how many reps short of failure |
| RPE | Rate of Perceived Exertion — 1–10 effort scale |
| Effective sets | Raw sets × effort factor × rep-range factor × muscle contribution weight (`calculate_effective_sets()` in `utils/effective_sets.py`) |
| CountingMode | `RAW` or `EFFECTIVE` selects the primary metric (`utils/effective_sets.py`). Weekly and Session summaries show both counts side by side. |
| ContributionMode | `DIRECT_ONLY` (primary only) or `TOTAL` (weighted secondary/tertiary) (`utils/effective_sets.py`) |
| Routine | Named exercise group, e.g. `"GYM - Full Body - Workout A"` |
| Movement pattern | Biomechanical classification: squat, hinge, horizontal_push, etc. (`utils/movement_patterns.py`) |
| Superset | Two exercises linked for back-to-back performance — stored in `user_selection.superset_group` |

### Refactor invariant
Any change to core workflow behavior (plan/log/analyze/progress/distribute/backup) requires migration notes in the PR description and updated test coverage. Do not silently alter calculation logic, DB schema, or API response shapes.

### Non-goals
- No user accounts or authentication — single-user local only.
- No cloud sync or remote database.
- Effective sets are **informational only** — never auto-adjust or block user actions (module docstring, `utils/effective_sets.py`).

---

## 2. Architecture

### Startup
Importing `app` performs no database, data-directory, migration, seed, catalog-upgrade or backup work. The first `get_logger()` call in a process — triggered transitively by importing `app`, any route module or most `utils` modules — still creates `<runtime root>/logs/` and attaches the `app.log` file handler and the console handler.

`create_app()` registers 13 blueprints plus one direct route, `POST /erase-data` (`erase_data()` in `app.py`), which is **not** a blueprint. Only the entry points call `init_runtime()` (`utils/runtime_init.py`), once per process; it runs migration, seeding, the pre-upgrade check, the schema registry, the catalog upgrade and the startup backup in a load-bearing order. The tests' `app` fixture is `create_app()` without it. Sequence, entry points and reasoning: `.claude/rules/database.md`.

### Module boundaries
```
app.py                 ← create_app() + middleware + entry points only; no business logic
  routes/*.py          ← HTTP: validate input → call utils → return response
    utils/*.py         ← all business logic + DB queries
      utils/database.py → DatabaseHandler → SQLite (path resolved by utils/runtime_paths.py)
```

- Routes import from utils; utils never import from routes.
- Prefer concrete module imports such as `utils.db_initializer`; `utils/__init__.py` is no longer the authoritative facade for new code.
- All DB access via `DatabaseHandler` context manager (class + `__enter__` / `__exit__` in `utils/database.py`).
- All JSON responses via `success_response()` / `error_response()` (`utils/errors.py`).
- All logging via `get_logger()` (`utils/logger.py`).

### Deeper references
Subsystem detail lives in `.claude/rules/{routes,database,frontend,testing,debugging,verification}.md`. Read the matching rule before working in that area; Claude Code also loads these rules when a file matching their `paths` frontmatter enters context.

---

## 3. Conventions

### Scope and approval
Once the owner authorizes implementation, the lead may create a task branch,
edit and test within scope, commit, push normally to that feature branch and
open or update its PR. That authority covers the CI edits and tracked file
retirements the owner explicitly approved. Respect narrower instructions and
provider permissions. Preserve unrelated work. Investigation alone grants
no implementation authority.

**New issues.** Right after opening an issue, hand [the readiness pass](.claude/commands/ready-issue.md) for it to a background agent and continue your own task. This needs no owner request and may edit that issue's body and labels; it plans only. Before implementing an issue that has no `ready` label, run the pass first.

Get explicit owner approval before any of the following actions.

- Change live data, the schema, anything covered by the [database rule](.claude/rules/database.md)
  or blueprint registration in `create_app()`. Only the app or a migration
  should write the live database.
- Edit CI workflows, change settings or protected branches, push outside the
  scope above, create a release tag or publish a release.
- Merge a PR. Each merge needs separate confirmation naming the PR.
- Perform destructive operations, including deletions outside `data/auto_backup/`,
  or dispose of unique local material. Follow the checkout rules below.
- Add or change third-party content with unclear licensing or attribution.

Check the actual sandbox and hook coverage. If permissions are unclear or a guard
denies an operation, stop that operation and report it. Never bypass a refusal.
Claude Code tightens its shell guard when it receives `agent_id`. Codex shell
access alone proves no interception. Subagents retain their restrictions.
Use provider-native delegation when authorized. Usage reporting is optional.

After a Claude Code session, use `/fewer-permission-prompts` to propose only read-only
or repo-scoped entries for the allowlist in `.claude/settings.json`. Never allow `Bash(*)`.

### Windows workflow safety
Never set or export `MSYS_NO_PATHCONV` or `MSYS2_ARG_CONV_EXCL`. Even
`bypassPermissions` cannot waive this restriction. In each fresh Windows
session, run [the environment preflight](scripts/preflight-worktree-environment.ps1)
with `-ApprovedRoot`, `-RuntimeRoot` and `-DatabasePath` set to the actual absolute
paths. The check covers process, user and machine scopes, including empty values
and unreadable scopes. Stop and report a refusal. Never clear persistent
settings or try a different checkout to get around it. Use PowerShell end to end,
argument arrays and drive-qualified native output paths. For Git blobs,
resolve exactly one validated full OID with `ls-tree` before passing it to
`cat-file blob`.

### Checkout isolation and retirement
Use one active checkout by default. Subagents stay in their lead's checkout.
A concurrent feature needs its own checkout and lead session. Get explicit owner
approval for each additional worktree or clone, including its purpose and exact
path. Keep scratch output under `artifacts/`.

Before using an additional checkout, verify isolation.
The preflight checks environment scopes and path containment. It cannot detect
collisions with other checkouts. Check the following separately.

- Verify the effective `HT_RUNTIME_DIR` and `DB_FILE`, including inherited values.
  Keep the runtime, logs, `data/database.db`, SQLite sidecars (`-wal`, `-shm`,
  `-journal`) and `data/auto_backup/` private. Never share a database via links
  or environment overrides, even for reads. Never stage the runtime DB in a
  feature checkout. Only the owner may commit it from the main checkout after
  coordinating exclusive access.
- Use private dependencies (`.venv/`, `node_modules/`), temporary files, caches
  and local handover records. Verify the server belongs to this checkout and
  has an exclusive port. Serialize runs that need the same port.
- If isolation is uncertain, stop and report. Retain the checkout and its files.

After merge, propose a retirement review. A merge grants no disposal authority.
Inspect local commits, tracked changes, untracked and ignored files. Verify that
everything unique is preserved before disposal. Retirement is an owner action
and requires path-specific owner approval. Keep local records, cleanup backups,
recovery archives and evidence out of routine backup rotation. The same preservation
and approval rules apply to them.

The cleanup hold ended on 2026-11-10. Record waived `PREVENTION_COMPLETE` captures as unperformed.
The Claude Code repository hook checks MSYS overrides, Windows drive paths and subagent
`git push`, `git merge` and `git rm`. It misses `gh pr merge` and `git merge -n`. It rejects
unclassifiable inputs. Owner approval still applies. Native Bash and PowerShell rules deny
selected recursive deletions, ref deletions, destructive pushes, hard resets, forced cleans
and checkouts, worktree removal and pruning, and `git rm`. Blocked previews include recursive
PowerShell `-WhatIf`, worktree prune and `git rm`. Other spellings can escape these checks.
Syncing separate installed guards requires owner approval and verification. Command checks cannot
inspect scripts, constrain checkout locations or bind other tools. Check the session's sandbox.
The drive-root monitor reports only new direct children of drive roots between session start and stop.

### Logging and paths
`get_logger()` returns the `'hypertrophy_toolbox'` logger (`utils/logger.py`), writing to `<runtime root>/logs/app.log` and the console. The runtime root is the repository in a source checkout and `%LOCALAPPDATA%\HypertrophyToolbox` in a frozen build — never assume repository-local paths (`utils/runtime_paths.py`). `DB_FILE` overrides the SQLite path (tests patch `utils.config.DB_FILE`) and `HT_RUNTIME_DIR` relocates the whole runtime tree; the full env-var table is in `.claude/rules/database.md`.

### Repository root policy
The root holds five categories only — entry points, user-facing start/readme files, build manifests, root-discovered tool config, and repository operating instructions. Generated output (baselines, reports, screenshots, scratch DBs) goes under the gitignored `artifacts/`, never the root. Full table and rationale: `docs/DECISIONS.md` ADR-002.

### Constants and normalization
`utils/constants.py` has canonical enums. Always normalize before persisting: `normalize_muscle()`, `normalize_equipment()`, etc. from `utils/normalization.py`.

### Verification timing
**Mandatory at every tier, for Claude and Codex.** Do not start a long suite (full `pytest`, a Chromium run of the whole suite or of the Elevated selection, or `/verify-suite`) while any planned review is outstanding or any finding is unresolved. At Elevated and High risk, assume the other agent will review unless the owner explicitly says otherwise. Until then, run only the affected tests and rely on CI. Then run the final pass once per PR, and give the reason before any repeat. Only the owner's explicit instruction to run a long suite earlier overrides this; a skill command or a request for full verification does not. Details: [when the pass may start](docs/ai_workflow/QUALITY_GATE.md#when-the-pass-may-start).

### Run commands
`npm run test:e2e -- e2e/smoke-navigation.spec.ts` uses installed Chrome on local
Windows. Use the npm wrapper for mixed or visual runs so each group gets its own
seed. See [browser selection](docs/E2E_TESTING.md#browser-selection).

For ordinary UI screenshots, navigation, DOM checks, functional tests and ad hoc
debugging in temporary JS/TS files or inline Node commands, launch with
`chromium.launch(chromiumOptions({ args }))` from `scripts/playwright-browser.cjs`.
Standalone launches bypass the test config. For an older export or temporary
config without the helper, select `channel: 'chrome'` for ordinary local Windows
Chromium work only. Keep temporary profiles isolated.
Preserve pinned Chromium for baselines, pixel comparisons, frame checks, motion
and browser diagnostics. Never weaken Windows security settings to run a browser.
If Smart App Control blocks a browser or module, stop retrying it and follow
[After a confirmed block](docs/E2E_TESTING.md#after-a-confirmed-block).

For agent verification use `.venv/Scripts/python.exe scripts/run_isolated.py agent`.
See [launch and shutdown](.claude/skills/run-hypertrophy-toolbox/SKILL.md) and [agent settings](tests/CLAUDE.md#agent-settings).
Agent and test processes refuse databases outside their run. Never remove a marker to get past that.

```bash
# Affected tests only, at any time — name them to /run-tests or /run-e2e, or:
.venv/Scripts/python.exe -m pytest tests/test_<module>.py -q
npm run test:e2e -- e2e/<name>.spec.ts
# Full suites, for the final pass only — the /verify-suite skill
# CSS — use the /build-css skill, or: npm run build:css
```

---

## 4. Cross-cutting Playbooks

### A. Add a new feature
Follow the checklist in `.claude/rules/routes.md` (*Adding a feature end to end*).

### B. Refactor safely
1. **Scope**: search the function/class name across `routes/`, `utils/`, `templates/`, `tests/`.
2. **Change**: keep the old interface as a thin wrapper while callers span multiple files.
3. **Gate**: tests, [live UI verification](docs/ai_workflow/QUALITY_GATE.md#live-ui-verification) and review follow the quality gate. No blanket pre-change baseline; if a failure's origin is unclear, reproduce it in an isolated base checkout, not by stashing.

---

## 5. Current State & Risks

Current status and decisions for migrated public work live in the owning [GitHub issues](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues). [`docs/MASTER_HANDOVER.md`](docs/MASTER_HANDOVER.md) retains dated runtime handover and operating context. The response-contract rule and its HTTP-200 "no result" cases are in `.claude/rules/routes.md`.
