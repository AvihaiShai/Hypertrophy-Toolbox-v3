# Quality Gate

## Risk tiers

| | **Small** | **Standard** | **Elevated** | **High risk** |
|---|---|---|---|---|
| What it is | Copy, labels, isolated styling, comments and documents. No stored data, computed number, request flow or control state can change | Everything in between: UI behavior, a bounded feature, an ordinary bug fix, a refactor that keeps its contracts | A change that would be High risk but meets every condition under [Elevated](#elevated-a-bounded-high-risk-change) | A mistake can lose, corrupt or expose data, or change a computed training number: schema and migrations, database integrity, backup and restore, destructive operations, calculation correctness, sensitive data exposure, the startup sequence, and CI enforcement |
| Local tests | The targeted tests the change-type table names | The targeted tests the change-type table names | Full pytest, full Vitest and the [Elevated Chromium selection](#elevated-a-bounded-high-risk-change), plus any smoke the change-type row names | Full applicable verification: [`/verify-suite`](../../.claude/skills/verify-suite/SKILL.md) plus any smoke the change-type row names |
| Review | Careful self-review | Careful self-review | One independent reviewer checks the final revision | One independent reviewer checks the final revision |

The CI checks required by branch protection run on every PR at every tier, and
merging a PR always needs the owner's confirmation naming it. The long local suites
run once per PR, and only [when the pass may start](#when-the-pass-may-start).

- **CI enforcement means the checks themselves.** A change is High risk when it adds,
  removes, renames or weakens a required check, or the script or assertion a required
  check relies on to block. Adding, changing or removing ordinary tests is not.
- **A change that touches a stated non-goal** ([CLAUDE.md §1](../../CLAUDE.md#non-goals))
  stops for the owner's decision before any work.
- **Consequence outranks location.** A one-file change that can delete plan or log
  rows is High risk, or Elevated if it qualifies, even where the change-type table
  calls its path business logic.

### Elevated: a bounded High-risk change

A High-risk change is Elevated only if **all** of these hold. Otherwise, or if you are
unsure, it stays High risk.

- Its only High-risk effects are on a calculation used by one feature, or on how
  individual plan or log rows are added, edited or removed, or how the page confirms it.
- It does not change which rows a delete or update matches.
- You traced every consumer, and each one is a known feature with tests you can name.
- It leaves commit, rollback and atomicity behavior unchanged. A new read inside an
  existing transaction is fine if those guarantees stay intact.
- It touches none of these: schema, migrations, database integrity, backup and restore,
  erase, startup, sensitive data, CI enforcement, or shared test, database or page
  infrastructure (such as `base.html` or `fetch-wrapper.js`).
- It does not add or change a bulk insert, update or delete. A batch written one row at
  a time is still bulk.

A calculation is shared if its result reaches more than one page, an export or saved
data. Shared calculations stay High risk, and so does a change that alters behavior
across several workflows.

| Recent PR | Tier | Why |
|---|---|---|
| #1019, #1020 | Elevated | Change the reply to removing one plan row and how Workout Plan uses it. No saved data changes. #1020 adds a list to the reply. #1019 adds an edit ID, refuses a malformed or repeated one, and adds a lookup for a lost reply. The delete and its transaction guarantees are unchanged, so Weekly and Session Summary specs are not selected |
| #1028 | High risk | Changes commit behavior, erase and backup |
| #1032 | High risk | Changes shared estimates, calibration and validation used by several workflows |

**Chromium selection.** Pass both groups to `npm run test:e2e --` in one command, each
spec as `e2e/<name>.spec.ts`. Naming the specs does not make it a focused run: the
selection is a long suite and runs only [when the pass may start](#when-the-pass-may-start).

1. The specs for the change and every traced consumer, selected as described in
   [One planned final pass](#one-planned-final-pass).
2. Every spec that no PR check runs, whatever the change: `exercise-catalog-fetch`,
   `listener-cleanup`, `measurement-units`, `profile-native-geometry`,
   `profile-review-state`, `visual-baseline-thumbnails` and
   `workout-plan-desktop-contract`. A new spec that no job in `ci.yml` runs joins this list.

Path-specific requirements and live UI verification still apply. Name the tier, the
traced consumers and the selected specs in the PR's verification notes. Before the PR is
ready to merge, `Visual Regression (Windows baselines)` must pass as well as the required
checks. It covers `visual.spec.ts`, which this selection may leave out.

If a failure's cause is unproven, or the scope turns out wider than traced, the change is
High risk and needs full verification.

### Review rounds at Elevated and High risk

These rules apply to the author and the reviewer, whichever agent holds each role. A
review round is all the reviews of one revision taken together, whatever the number of
reviewers or findings. A PR gets at most two.

- **A finding blocks only if it shows one of these:** data lost, corrupted or exposed;
  a wrong result or a broken operation in supported use, meaning a state the app or its
  documented commands can produce; an agreed acceptance criterion that is not met;
  broken database isolation; or a required check or test that is weakened or can pass
  when it should fail. The author records any other finding in one line under Known
  limits in the PR description. It then counts as resolved, and it gets no follow-up
  issue unless the owner asks for one.
- **Round 1 covers the whole behavior.** The reviewer checks the changed
  behavior, its assumptions, every other way to reach the same effect and what happens
  when a step fails, not only the lines in the diff. The findings come back as one list
  that marks each one as blocking or not.
- **Fix the class of a blocking finding, not only the reported case.** Before pushing a
  fix, the author looks for the same defect on every sibling path and fixes those too.
  The reply to the review lists the paths checked, so that round 2 can check the list.
- **Each fixed case in code gets a test** that fails without the fix: the reported case
  and every sibling found. One parameterized test may cover several cases, as long as
  each case fails without the fix.
- **One push per round.** The author pushes all the fixes for a round together, once
  their affected tests pass.
- **Round 2 checks the fixes** and anything they broke. It does not reopen other scope
  or ask for optional improvements. A later check that the final revision holds no other
  change, for example after a merge from `main`, is not a third round.
- **A blocking finding after round 2 stops the patching.** The author gives the owner
  the alternatives, such as another design or a narrower scope, with their trade-offs
  and a recommendation, and the owner decides.

**At High risk, the reviewer checks the approach before implementation.** The author
describes in a few lines what will change, how it can fail and what counts as done, and
the independent reviewer replies once. This adds no document, reviewer or owner approval.
When the change protects a boundary, such as which database, server, file or rows an
operation may reach, prefer one shared check that allows only what is known to be safe.
A design that blocks unsafe paths one by one leaves open every path nobody listed. If
the change has to list paths, say why in the PR.

In the PR's verification notes, give the number of review rounds that raised a blocking
finding.

## Change-type → gates table

| Change type | Path globs | Required gates |
|---|---|---|
| Route / API | `routes/**`, `app.py` | route pytest target (`tests/test_<route>_routes.py` or `tests/test_<route>.py`) + blueprint-registration coverage in `tests/test_app_factory.py` (`EXPECTED_BLUEPRINTS`) |
| DB / schema | `utils/db_initializer.py`, `utils/database.py`, `utils/program_backup.py`, `utils/auto_backup.py` | full `pytest` + manual backup/restore smoke |
| Business logic | `utils/**.py` (non-DB) | `pytest tests/test_<module>.py` |
| Frontend (template) | `templates/**` | matching Chromium specs from the feature map below |
| Frontend (JS) | `static/js/**` | matching Chromium specs from the feature map below + manual smoke if interactive + `npm run test:js` (required check `JS Unit (Vitest)`) + **regenerate `docs/test_inventory/` whenever a `*.test.js` case is added, removed or renamed** |
| CSS | `scss/**` | `/build-css` + `e2e/visual.spec.ts` if visual surface changes |
| CSS (static bundles) | `static/css/**`, excluding the generated `bootstrap.custom.min.css*` (see the `scss/**` row) | **Shared surfaces** (`base`, `layout`, `components`, `navbar`, `a11y`, `motion`, `theme-dark`, `tokens`): full `pytest` — the cascade contracts (`tests/test_css_cascade_contracts.py`, `tests/test_visual_selector_contracts.py`) run inside that total; any edit to them must be explicitly scoped, justified, and must not weaken an existing guarantee — + Chromium `smoke-navigation`, `nav-dropdown`, `accessibility`, `dark-mode`, `summary-pages`, `volume-progress`, `fatigue`, `fatigue-stage4-smokes`, `ui-hardening` + the full `visual.spec.ts` matrix on each platform (see the [test inventory](../test_inventory/TEST_INVENTORY.md) for current counts) + seven-surface Stylelint (`node scripts/css_audit/stylelint_surfaces.mjs`), no category may rise without a recorded owner exception + the Linux visual deep gate (`Deep Gate Visual (Linux)`, `.github/workflows/deep-gate-visual.yml`; `gh workflow run deep-gate-visual.yml`), read under ADR-011 and the retired [visual-determinism plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md#81-what-it-looked-like) §8.1 (a green reached through retries is not a pass); the inherited-reds ledger is spent and is not a reconciliation target. **Page bundles** (`pages-*.css`): that page's specs from the feature map below + its `visual.spec.ts` variants + Stylelint on the edited file |
| E2E spec | `e2e/**` | run the spec; intentionally re-baseline if visual |
| Tooling / scripts | `scripts/**` at the repository root only — `e2e/scripts/**` stays with the **E2E spec** row above; when two rows match a path, the more specific glob wins | The union from the stem + directory-token search under Targeted-test derivation. If it is empty, `/verify-suite`. **`/verify-suite` regardless of what the search returns** when the changed script writes the `exercises` catalog (`fatigue_stage1_cleanup.py`, `fatigue_movement_pattern_cleanup.py`, `apply_free_exercise_db_mapping.py`, `apply_youtube_curated.py`), writes a committed baseline (`css_audit/emit_baseline.py`), sits on the packaged-artifact path (`stage_package_assets.py`, imported by `Hypertrophy-Toolbox.spec`), or implements one of the two script-backed blocking gates below (`generate_test_inventory.py`, `pyright_baseline_diff.py`). Adding or removing a `.py` or `.mjs` file other than `__init__.py` or `p3_*` under `scripts/css_audit/` also requires `tests/test_css_theme_dark_p3_audit_contracts.py` |
| CI workflows | `.github/workflows/**` | full `pytest` — workflow and tooling contracts (`test_playwright_shard_launcher_contracts`, `test_playwright_runner_contracts`, `test_python_version_contract`, `test_node_version_contract`, `test_css_cascade_contracts`, `test_compiled_css_drift_gate_contracts`, `test_release_workflow_contracts`) have no dedicated path routing + regenerate `docs/test_inventory/` if the `e2e-functional-shard` spec list changed |
| AI workflow / agent config | `.claude/**`, `CLAUDE.md`, `*/CLAUDE.md`, `docs/ai_workflow/**` | manual dry-run; run tests only if source behavior changed |
| Product docs only | `docs/**`, `*.md` excluding AI workflow files above | none unless examples/scripts changed |

> **Notes on the `static/css/**` row.** Run the full matrix locally with `npm run test:e2e -- e2e/visual.spec.ts`.
> Leave `PW_VISUAL_SEED` and `PW_REUSE_SERVER` unset so the [runner](../../.claude/skills/run-e2e/SKILL.md) starts a server with the visual seed.
> Direct Playwright runs of this matrix require `PW_VISUAL_SEED=1` at server startup.
> The functional seed can cause page-height mismatches from missing plan rows even on unchanged CSS.
>
> **Do not read a red count out of this file.** The visual state is platform-specific and moves whenever baselines are regenerated; the producers are [`MASTER_HANDOVER.md`](../MASTER_HANDOVER.md)'s Windows ledger and the Deep Gate Visual (Linux) compare run itself for Linux — consult those, and never resolve a red with `--update-snapshots`. The Linux ledger [`CSS_PHASE4_WP4_4_LINUX_INHERITED_REDS.json`](../CSS_PHASE4_WP4_4_LINUX_INHERITED_REDS.json) is spent (2026-08-29) and is retained as history only. Declarations covered by the `oracleBlindSpots` register in [`CSS_PHASE4_WP4_4_A_BASELINE.json`](../CSS_PHASE4_WP4_4_A_BASELINE.json) may not cite the pixel matrix as evidence at all and need a computed-style differential instead. `tests/test_css_wp4_4_a_baseline_contracts.py` holds that register equal to the live `prepareForScreenshot()` declarations in `e2e/visual-helpers.ts`; the [original §8 write-up](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md#8-oracle-blind-spot-register-f2) is history. The routing above is derived from the gates the WP4.4 packets actually ran — [the WP4.4-a evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md#12-gates) §12, plus [`_E_LAYOUT_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md) §6, [`_D2_A11Y_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md) §5, [`_F2_NAVBAR_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_F2_NAVBAR_EVIDENCE.md) §5–6, [`_H_COMPONENTS_DEAD_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_H_COMPONENTS_DEAD_EVIDENCE.md) §10, [`_J_THEME_DARK_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_J_THEME_DARK_EVIDENCE.md) §7 and the arc summary [`_K_INTEGRATION_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_K_INTEGRATION_EVIDENCE.md) §7 — under ruling **N10** in the [retired WP4.4 plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/PLANNING.md), which closes finding F21.

## Live UI verification

For a user-visible runtime change, perform live verification (`/verify`)
in addition to the checks above. Follow the [launch and shutdown guide](../../.claude/skills/run-hypertrophy-toolbox/SKILL.md)
in the current checkout. For flows that write, use the
[supervised headless Playwright check](../E2E_TESTING.md#agent-browser-checks)
so each request names the run in `X-HT-Run`. Use isolated headless Playwright
MCP with `--output-mode stdout` for read-only checks. An unnamed write
fails the run. Exercise the shortest real UI path to the change and
one safe adjacent action. Capture the steps and observed results in the
transcript, then shut down the app you started, including on failure.
For non-runtime work use the evidence specified by the applicable rows above.

## Blocking CI gates the change-type table does not derive

Three required checks fail on changes the table above does not route to. None is
*narrowly* path-scoped — all three are triggered by broad, cross-cutting conditions — so
they are named here once rather than duplicated into every row.

| Check name (branch protection, verbatim) | What actually blocks | Fix when it reds |
|---|---|---|
| `Test Inventory Drift` | `scripts/generate_test_inventory.py --check` against the committed `docs/test_inventory/`. The job has been red-on-drift since 2026-08-01; it entered branch protection later, re-derived 2026-08-04. The check is a whole-file text diff, so *any* difference reds. | Run `python scripts/generate_test_inventory.py` and commit the regenerated artifact. Never hand-edit it. Never edit the workflow. Check the diff for unintended local test files before committing. |
| `Type Check (tsc blocking + pyright measure-only)` | **Two** blocking steps, despite the name. `tsc --noEmit` must report zero errors. Separately, `scripts/pyright_baseline_diff.py` fails on net-new pyright diagnostics against `docs/ci_cd_phase3/pyright-baseline.json`. Only the pyright *count* step is measure-only; the baseline diff beside it is not. | Fix the net-new diagnostic. Re-baselining to make it pass is an owner decision, not a repair. |
| `JS Unit (Vitest)` | `npm run test:js -- --coverage` on every PR and push, with no path filter. A failing case, or a `static/js/**/*.test.js` file that cannot be collected, reds it, so a change to `static/js/**`, `vitest.config.js` or the npm dependency tree can trip it. Coverage is report-only, with no threshold. Required since 2026-12-07 ([#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801)). | Run `npm run test:js` locally. `/run-tests` runs pytest only. `/verify-suite` reaches Vitest only after full pytest passes. Fix the test or the code. Never add `if:`, `needs:` or `continue-on-error` to the job, and never rename it. |

**What trips `Test Inventory Drift`.** The artifact pins six change surfaces, not one:

| Pinned surface | Changed path that trips it |
|---|---|
| Per-file pytest node counts | `tests/**` — add, remove, rename, or move a test between files |
| Per-spec Playwright counts | `e2e/**/*.spec.ts` — add, remove, or rename any test |
| Per-file Vitest case counts **and every case's identity** | `static/js/**/*.test.js` — add, remove, **rename**, `.skip` or `.todo` any case; and `static/js/**/*.js`, because a production module that throws while being imported breaks collection |
| `waitForTimeout` lines per file | `e2e/**/*.ts` — add or delete a single hard wait |
| Required functional spec set, derived from the workflow | `.github/workflows/ci.yml` — the `e2e-functional-shard` spec list, or a rename of that job |

The Vitest row is the only one that pins **identities** rather than counts alone, because a
renamed case leaves every count untouched. It is collected with `vitest list`, which never runs
a test — whether the cases pass is the separate `JS Unit (Vitest)` check in the table at the top of this section. Two
consequences worth knowing before you see the red: a `.skip`-ed case is indistinguishable here
from a deleted one, and a collection failure is **not drift** — regenerating is the wrong repair
and the generator's own message says so.

**Regeneration refuses to drop a Vitest case.** If a case in the committed inventory is no
longer collected, the generator stops before writing and names it. When the deletion, skip or
rename is intended, rerun with `--retire '<file> > <case name>'`, once per case; otherwise
restore the test. The check runs only when regenerating, never under `--check`, so it does not
decide `Test Inventory Drift`. When it refuses in CI's report step, that job is already red, and
the uploaded `test-inventory` artifact is the committed copy, not a regeneration. A hand-edited
artifact bypasses the check, so never hand-edit it.

The pyright baseline diff is repo-wide, not per-path: run it when the diff touches any
`.py`. No glob narrows it.

**The pyright job's name understates what it enforces, and the name stays anyway.**
"measure-only" is accurate for the count step and wrong for the job. The label is
frozen under the CI job naming rule below: this job sits in branch protection, so
renaming it orphans the required context and every PR then blocks on a check that
will never report again. Correct the understanding here; do not correct the label.

The comment at `.github/workflows/ci.yml` above the `test-inventory` job used to say
that job "is not in branch protection". It was corrected on 2026-11-19 (#582, AUD-0112)
and now agrees with this table and the CI job naming section below.

## Targeted-test derivation

For each changed file:

- `routes/X.py` → try `tests/test_X_routes.py`, then `tests/test_X.py`, plus any tests found by `rg "routes\.X|X_bp|/route_name" tests`
- `utils/X.py` → try `tests/test_X.py`, plus any tests found by `rg "utils\.X|from utils.X import" tests`
- `templates/X.html` or `static/js/**/X*` → normalize underscores to hyphens and use the feature map below
- `static/css/**` → the **CSS (static bundles)** row above, not the `/verify-suite` fallback; for `pages-*.css` also normalize the page name and use the feature map below to pick that page's specs
- `scripts/**` (repository root; `e2e/scripts/**` is an E2E spec change) → search `tests` for the file **stem** and, for a file below `scripts/`, its **parent directory name** — separator-free, never as a path. The dominant idioms here are `from scripts.x import y` and `ROOT / "scripts" / "x"`, and a slash-path search matches neither: `rg -n "pyright_baseline_diff" tests`, `rg -n "css_audit" tests`. **Never search the bare `scripts/` prefix** — it matches most of the suite and suppresses the fallback. Take the union of every module found; if it is empty, `/verify-suite`. A hit proves a *mention*, not coverage — some are assertion messages, sample inputs, or comments — so confirm the test asserts the behavior you changed, and escalate to `/verify-suite` when it does not
- `app.py` → `tests/test_app_factory.py` plus the tests that name the function, filter or route you changed (`rg -n "<name>" tests`). Run full `pytest` only when the edit changes something every request passes through — the `after_request` hook, a context processor, error handling or configuration loading. An edit to `init_runtime()` ordering or the entry points is High risk and gets full verification from its tier
- `tests/conftest.py`, `pytest.ini`, `pyproject.toml`, `requirements.txt` → full `pytest`; every test depends on them
- `vitest.config.js` → `npm run test:js`; `playwright.config.ts` → the Chromium run through `/run-e2e`; `package.json` and `package-lock.json` → both
- `.claude/**`, `CLAUDE.md`, `*/CLAUDE.md`, `docs/ai_workflow/**` → manual dry-run per the AI workflow / agent config row above; run tests only if source behavior changed

Run the union. If the union is empty, run `/verify-suite`.

## One planned final pass

Run the required local verification once per PR, on the final revision, and only
[when the pass may start](#when-the-pass-may-start). A pass is every check the change
requires, across all runners. Once is not a cap on finding a failure's cause: a failed
check still needs a fix and a passing run, and [after the pass](#after-the-pass) says
when a run is repeated. The risk tiers and independent review above do not change.

**Select once, for the whole diff.** Take every file changed since the merge base
together, not commit by commit.

1. Collect the checks from the risk tier, the change-type table, the derivation rules
   above and the feature map below.
2. Trace who consumes the changed behavior, starting with callers and importers of a
   shared module, and add their tests. The feature map lists a page's own specs, not
   its downstream pages.
   - **Stored data changes:** the diff affects which rows or values are written or
     deleted, or their order within a transaction. Add the tests of every page and
     calculation that reads them. For plan or log rows, check Workout Plan (including
     week preview, supersets, replacement and Starter Plan), Workout Log, Weekly and
     Session Summary, Progression, fatigue, volume progress, profile estimates,
     calibration, exports and backup.
   - **Calculations, reads or display change:** add the tests of every page, export and
     calculation that uses the result.
   - **Only request or response handling changes:** saved values stay the same,
     including any a page later saves from the response, and every request the app
     could already send is accepted, refused or converted as before. Adding a read-only
     lookup still counts here. So does refusing a malformed or repeated ID that the
     same change introduces, if requests without an ID still work and every new user
     action sends a fresh one. Add the tests of the callers that use the request,
     response or lookup.

   If the diff does not show that writes are unchanged, treat it as a stored-data change.

   Specs marked `—` in the [test inventory](../test_inventory/TEST_INVENTORY.md) are
   outside the required functional gate, and no PR check runs some of them, such as
   `measurement-units` and `profile-review-state`. Include them when the change can
   reach them.
3. Merge overlaps and run each check once. Full `pytest` covers targeted pytest, and
   `/verify-suite` covers all three suites. Path-specific requirements and live UI
   verification still apply.
4. If the scope is unclear, run `/verify-suite`.

### When the pass may start

The long suites are full `pytest`, a Chromium run of the whole suite or of the Elevated
selection, and `/verify-suite`. At every tier, do not start one until both of these hold:

- **Every planned review is complete.** Planned reviews are the independent review the
  tier requires, any review agents you start yourself, and the other agent's review:
  Codex's of a PR that Claude wrote, Claude's of a PR that Codex wrote. At Elevated and
  High risk, assume the other agent will review unless the owner explicitly says
  otherwise. At Small and Standard, the planned reviews are your own and any the owner
  has asked for.
- **Every finding is resolved,** including the ones you found yourself. A finding that
  does not block is resolved once it is recorded under Known limits, as
  [review rounds](#review-rounds-at-elevated-and-high-risk) describes.

Until then, run only the affected tests, alongside the CI that each push starts. Affected
tests cover the edit being checked: the tests of the code that edit touched. They may
run at any time. So may `npm run test:js`, which is not a long suite, as often as needed.

Judge a run by what it covers, not by how the command is written. A run that covers a
whole suite or the Elevated selection is a long suite even when every test file or spec
is named, and leaving a few out does not change that.

Hand the PR to a reviewer with the affected-test and CI results and say that the final
pass has not run. A reviewer does not ask for it sooner, and does not run a long suite
as part of the review.

Only the owner's explicit instruction to run a long suite before the reviews are complete
changes this timing. A request for full or High-risk verification does not: it says what
the pass contains, not when it starts. Neither does a skill command, whoever typed it.
Without that instruction, say which review or finding is outstanding and do not start.

Then run the pass once. The reviewer still checks the final revision.

### After the pass

A passing result stands while its inputs are unchanged. Judge
pytest, Vitest, Chromium and live checks separately. Inputs include the code, tests,
fixtures, configuration and dependencies the check uses, and any files it reads. A
merge from `main` counts as an edit. Pytest also reads templates, JavaScript, CSS,
workflows and docs, so rerun it unless you can show that no test reads the changed file.

The rows below apply once the pass has run. An edit made before it, including a review
fix, needs only its affected tests. The start condition applies to a repeat of a long
suite too: a fix made after the pass is reviewed before that rerun. Until then, rerun
the failed tests alone.

| What happened | What to run |
|---|---|
| A later edit | Reassess the whole PR as above, then rerun every check whose inputs changed. At High risk that means the full suite, not a selection from it. At Elevated, a rerun is likewise all of pytest, all of Vitest or the whole Chromium selection |
| The scope is now wider than what was tested | The full selection for the new scope |
| A check failed | Find the cause and fix it, then rerun the failed check and run any check that had not run. A fix that edits the PR is a later edit, so the first row applies too. A failed run is never a pass, even if its tests pass alone. The [known exceptions](#known-exceptions-to-treat-as-pre-existing) keep their own rule |
| A failure's cause is unproven, or its fix could change other results | Full verification |

A repeat is a second or later run of a long suite, or a full run of a runner that already
ran in the pass. Before starting one, give the reason: the row above that requires it,
or the owner's instruction. `npm run test:js` runs made before the pass are not repeats
and need no reason.

In the PR's verification notes, give the number of full local runs of each runner
(pytest, Vitest and Chromium), counting failed and aborted runs, and the reason for each
repeat. Give the Vitest runs made before the pass as a separate count. List failures you
reproduced on `main` separately from regressions the PR caused.

## Frontend feature → E2E map

| Template / JS hint | Primary E2E specs |
|---|---|
| `welcome`, `base`, `navbar`, `darkMode` | `smoke-navigation.spec.ts`, `nav-dropdown.spec.ts`, `dark-mode.spec.ts` |
| `workout_plan`, `workout-plan`, `filters`, `exercises`, `routine-cascade` | `workout-plan.spec.ts`, `exercise-interactions.spec.ts`, `superset-edge-cases.spec.ts` |
| `clearWorkoutPlan`, Clear Plan, `clear-plan` | `ui-hardening.spec.ts` (modal dismissal, control defaults and absent storage key after clear/reload); also run the workout-plan specs above |
| `workout_log`, `workout-log` | `workout-log.spec.ts` |
| `weekly_summary`, `session_summary`, `summary`, `charts` | `summary-pages.spec.ts` |
| `progression_plan`, `progression-plan` | `progression.spec.ts` |
| `volume_splitter`, `volume-splitter`, `plan_volume_panel` | `volume-splitter.spec.ts`, `volume-progress.spec.ts` |
| `user_profile`, `user-profile`, `bodymap`, `muscle-selector` | `user-profile.spec.ts` |
| `backup`, `program-backup`, `backup-center` | `program-backup.spec.ts` |
| validation, error, empty state, accessibility changes | `validation-boundary.spec.ts`, `error-handling.spec.ts`, `empty-states.spec.ts`, `accessibility.spec.ts` |
| API wrapper / endpoint-shape changes | `api-integration.spec.ts` |
| broad layout or CSS visual changes | `visual.spec.ts` |

## CI job naming — the `(non-required)` suffix is not a status claim

**Branch protection matches a check by its exact display name.** Renaming a job that
sits in the required-contexts list orphans that context: the gate silently stops being
enforced and the PR blocks on a check that will never report again.

Three jobs carry a `(non-required)` suffix while being **genuinely required** in branch
protection today:

- `E2E Fatigue Context (Chromium, non-required)`
- `E2E Erase Flow (Chromium, isolated, non-required)`
- `JS Supply Chain (npm audit, non-required)` — promoted 2026-08-22 (npm-audit M4 /
  lever L3). This list said "two jobs" until then.

**Treat their suffix as historical and leave all three names byte-for-byte alone.** They
were promoted into branch protection without a matching rename, and correcting the label
now would cost more than the inaccuracy does. The same reasoning already keeps
`Type Check (tsc blocking + pyright measure-only)` frozen.

The rule that follows:

| Situation | Action |
|---|---|
| Job is **in** branch protection | Never rename it alone. A rename is only safe when paired with a branch-protection context update in the same change. **Never convert it to `uses:` either** — see below. |
| Job is **not** in branch protection | Rename freely — and drop a stale `(non-required)` suffix when its meaning changes. |
| Promoting a job to blocking | Removing `continue-on-error` and returning a real exit code makes the **job** fail. It does **not** make the merge block until the context is added to branch protection — those are two separate changes. |

### Converting a job to `uses:` renames its check

A job that calls a reusable workflow reports its status as **`<caller job name> / <called
job name>`**, not as the caller's name alone. Converting a job to `uses:` is therefore a
rename by side effect, and it orphans the context if that job sits in branch protection —
the same failure as an outright rename, with none of the visual warning.

Both halves are load-bearing once a composite context is protected. `packaged-smoke-windows`
was converted in Packet R1 precisely because it is **not** protected; its composite name is
`Packaged Smoke (Windows bootloader, non-required) / Build and smoke`, and that whole string
is what R1-D4 would promote after 10 green runs. Renaming the child job in
`_packaged-windows.yml` after promotion breaks the gate exactly as renaming the parent would.

Three jobs now call that workflow — `ci.yml`'s `packaged-smoke-windows`, `release.yml`'s
`packaged-windows`, and `deep-gate.yml`'s `frozen-windows` (Packet R2-b). **The child name is
therefore shared by three composite checks**, so renaming it is three renames at once. Adding
a fourth caller mints a fourth composite name and must be a deliberate act: declare it in
`PACKAGED_CALLERS` in `tests/test_release_workflow_contracts.py`, which compares that
declaration against the callers measured from the workflow files in both directions.

`deep-gate.yml`'s conversion was safe because that workflow triggers only on `schedule` and
`workflow_dispatch` and so produces no branch-protection context at all. A contract test
asserts that trigger set rather than the job names alone — adding a `pull_request:` trigger
there would invalidate the premise, and it reds.

**The body is now shared as widely as the name.** `_packaged-windows.yml` sits on the PR path
through `ci.yml`, gates a release through `release.yml`, and is the weekly gate's only
packaged-artifact evidence. Once R1-D4 promotes the composite context it is also a *required*
check. Treat any edit to that file as an edit to the critical merge path, whatever prompted it
— including one made for the weekly gate's benefit. Its contract tests deliberately forbid
`inputs:` there and `with:` at every caller, so all three callers run one identical build; if a
future packet genuinely needs per-caller variation, change the declaration and the test
together rather than adding an input with a default.

`tests/test_release_workflow_contracts.py` asserts that no job whose `name:` appears in the
required-context list uses `uses:`.

`Test Inventory Drift` was renamed under the second row when it became blocking on
2026-08-01, while it was still unprotected. **That second, deliberate step has since
been taken.** Re-derived 2026-08-04 from
`gh api repos/:owner/:repo/branches/main/protection`, branch protection required
**11** contexts and `Test Inventory Drift` was one of them — so it now sits under the
*first* row above and must never be renamed alone.

**Re-derived 2026-08-22 from the same command: branch protection now requires
12 contexts.** `JS Supply Chain (npm audit, non-required)` was promoted that day
(npm-audit step M4 / lever L3,
[`NPM_AUDIT_SEVERITY_POLICY_DECISION.md`](../NPM_AUDIT_SEVERITY_POLICY_DECISION.md)
§5.2), which is the same second-row-to-first-row move `Test Inventory Drift` made, and
the count in the 2026-08-04 sentence above is left as the measurement it was.
`BASE_PR_REQUIRED_CONTEXTS` in [`scripts/release_gate.py`](../../scripts/release_gate.py)
preserves that twelve-context floor. `PR_REQUIRED_CONTEXTS` adds `JS Unit (Vitest)`
for the separately activated C4 stage; code/contracts preparation does not change
live protection. pytest cannot see branch protection, so verify the live check/app
bindings separately before settings activation or release.

**Re-derived 2026-12-07: branch protection now requires 13 contexts.**
[#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801) added
`JS Unit (Vitest)`; the live set now equals `PR_REQUIRED_CONTEXTS`, and the
twelve-context sentences above stay as measured.

## Known exceptions to treat as pre-existing

The historical DB-state-pollution flake in [`e2e/program-backup.spec.ts`](../../e2e/program-backup.spec.ts),
`can create a backup from the dedicated page`, passed in the 2026-05-10 full run.
If it recurs, record the failure and the result of running the spec alone.
Only an isolated pass confirms the flake. In that case, run any remaining visual-seed
specs.
The original run still counts as a failure.

`nav-dropdown.spec.ts` is no longer a known red as of 2026-06-11; failures there should block navbar/theme changes.
