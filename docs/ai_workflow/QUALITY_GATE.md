# Quality Gate

*Required gates per change. This file is the single authority for a change's risk tier and for the planning, tests, review and records that follow from it. `/unslop`, `/verify-and-polish` and every agent charter defer to it.*

## Risk tiers

Classify a change by what can go wrong if it is mistaken. The tier sets planning, how
much is verified locally, who reviews and what is recorded. The
[change-type table](#change-type--gates-table) names the tests for the changed paths
at every tier.

| | **Small** | **Standard** | **High risk** |
|---|---|---|---|
| What it is | Copy, labels, isolated styling, comments and documents. No stored data, computed number, request flow or control state can change | Everything in between: UI behavior, a bounded feature, an ordinary bug fix, a refactor that keeps its contracts | A mistake can lose, corrupt or expose data, or change a computed training number: schema and migrations, database integrity, backup and restore, destructive operations, calculation correctness, sensitive data exposure, the startup sequence, and CI enforcement |
| Planning | None | A short plan stated to the owner before the work. Gate 1, meaning the owner approves that written plan with no council, when its scope is unclear | Gate 0 (requirements approval) + Gate 1 (council-reviewed plan approval) |
| Local tests | The targeted tests the change-type table names | The targeted tests the change-type table names | Full applicable verification: [`/verify-suite`](../../.claude/skills/verify-suite/SKILL.md) plus any smoke the change-type row names |
| Review | Careful self-review | One independent reviewer: `code-reviewer` | `code-reviewer` plus `architecture-reviewer`, `product-risk-reviewer` or both, as the change's risks require |
| Review after a correction | None | Only under [Review rounds](#review-rounds) | Every required reviewer checks the final revision |
| Handover | None | Local block ([`/handover`](../../.claude/commands/handover.md) steps 1–2) | Local block, plus any tracked handover edit made before review under [`/verify-and-polish`](../../.claude/commands/verify-and-polish.md#steps) step 1 |
| [Follow-up disposition](#follow-up-disposition) | `None.` unless a required row applies | Rows as listed there | Rows as listed there |

The CI checks required by branch protection run on every PR at every tier, and
merging a PR always needs the owner's confirmation naming it.

**Specialists at High risk** cover every risk the change carries, each specialist
once: `architecture-reviewer` for data loss, schema, migration, backup, restore,
destructive-operation, startup and CI-enforcement risks; `product-risk-reviewer` for
calculation correctness and sensitive data exposure. A change with both kinds of risk
gets both. At Standard, a specialist's concern goes to `code-reviewer` as a named
check in the handoff. An independent reviewer is never the author of the change;
self-review applies only where the Review row allows it. `code-reviewer` carries the
slop checks, and `unslop-reviewer` runs only as a dedicated pass the owner authorizes.

### Classifying a change

- **The riskiest part sets the tier for the whole change.** File count, module count
  and diff size never raise or lower it.
- **JavaScript that changes state, persistence, asynchronous behavior or a calculation
  is never Small**, however short the diff. A shared CSS surface is never Small and
  needs Gate 1. An edit that changes what an agent rule, charter or command requires
  is never Small either.
- **CI enforcement means the checks themselves.** A change is High risk when it adds,
  removes, renames or weakens a required check, or the script or assertion a required
  check relies on to block. Adding, changing or removing ordinary tests is not.
- **A change that touches a stated non-goal** ([CLAUDE.md §1](../../CLAUDE.md#non-goals))
  stops for the owner's decision before any work.
- **Consequence outranks location.** A one-file change that can delete plan or log
  rows is High risk even where the change-type table calls its path business logic.
- **Touching a calculation module without changing any computed result is Standard.**
  Tell the reviewer to confirm that no result changed.
- **A new page or user workflow starts at Gate 0**, whatever its tier. Unclear
  requirements add Gate 0 at any tier.
- **When two tiers fit, take the higher one and say why.** State the tier and its
  reason in the PR description. The owner can reclassify.
- **Lowering or removing a required test, gate or reviewer is the owner's decision**,
  never a classification outcome.

### Plan-stage routing

The Planning row above is the whole rule. Gate 0 runs through
[`/requirements`](../../.claude/skills/requirements/SKILL.md) and the council through
[`/council-plan`](../../.claude/commands/council-plan.md).

**Run the union, never the weaker set.** A tier never removes a test the change-type
table requires for a changed path, and a change that spans several rows runs every
row's tests. The tier decides only whether full verification is added and who reviews.
The empty-union `/verify-suite` fallback under Targeted-test derivation applies only
to implementation-gate derivation; a docs-only change whose row explicitly requires no
tests does not escalate to the full suite.

### Search order

1. Look up a known file, symbol or string directly.
2. For a broad read-only search, use `Explore` only when delegation is worthwhile
   and the owner has authorized it.
3. Reserve `general-purpose` for authorized work that requires writes.

This order grants no permission to delegate. Keep every mandatory role, independent
review and approval gate. Follow [CLAUDE.md §3](../../CLAUDE.md#reasoning-effort-is-not-agent-authorization)
and the [handoff contract](AUTONOMY.md#handoff-contract).

### Routing examples

Claude Code and Codex CLI classify each of these requests the same way. Every handoff
these rows lead to, including an ordinary reviewer task, follows the
[handoff contract](AUTONOMY.md#handoff-contract).

| # | Request | Gates, reviewers and agents | Next owner decision |
|---|---|---|---|
| 1 | Correct a typo in one product document | **Small**, *Product docs only* row: no planning gate, no tests, self-review. No consult and no optional agent | Confirmation to merge the PR |
| 2 | Explain a fact available in a named source file | Not a change, so no gate applies. The lead reads the file and cites the location directly. No agent and no second opinion | None |
| 3 | Assess a disputed planning trade-off, where the owner explicitly asked for a second opinion | One consult with one focused question: `ask-codex` from Claude Code, `ask-claude` from Codex CLI ([CONSULT_PROTOCOL.md](CONSULT_PROTOCOL.md)). The lead reports the strongest counterexample, the location that supports it and its effect on the decision; if the answer conflicts with the lead's own reading, [When advice conflicts](CONSULT_PROTOCOL.md#when-advice-conflicts) applies. The consult fills no gate and no reviewer slot | The trade-off itself, unless the owner delegated it to a [panel](CONSULT_PROTOCOL.md#delegated-decision-panels) |
| 4 | Propose changing effective-set calculations | **High risk** (calculation correctness): Gate 0, then all three council reviews and Gate 1, then the *Business logic* row with full verification, `code-reviewer` and `product-risk-reviewer`. A consult satisfies none of them | Gate 0 |
| 5 | A required reviewer times out, or the request says "max effort" | The review is incomplete and satisfies no required review ([Owner approvals and reviewer passes](#owner-approvals-and-reviewer-passes)); for a council reviewer see [Failure handling](../../.claude/commands/council-plan.md#failure-handling). Effort words alone, with no timeout, add no retries and no approvals, and the task's gates stay as classified; for agents see [CLAUDE.md §3, "Reasoning effort is not agent authorization"](../../CLAUDE.md#reasoning-effort-is-not-agent-authorization) | Incomplete review: what to do about it. Effort words alone: none added |
| 6 | The lead must delegate an independent review and a narrow mechanical task | Use [worker model selection](../../CLAUDE.md#worker-model-selection) for each task and send each worker a separate [handoff](AUTONOMY.md#handoff-contract) | If the required model cannot be selected, the owner decides how to proceed before dispatch |
| 7 | Reorder the words of a control's accessible name across two scripts and a template ([#939](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/939)) | **Small**: text only, three files. Targeted Vitest and the page's Chromium spec, self-review | Confirmation to merge the PR |
| 8 | Show one label for rows with no routine name on every page, touching routes, templates, scripts and two summary modules ([#946](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/946)) | **Standard**: many files, no computed result changes. A short plan, each changed path's targeted tests, and `code-reviewer` told to confirm the summary numbers are unchanged | The plan only if it is unclear; then confirmation to merge |
| 9 | Make a plan save atomic in one module, where a failed save deleted plan and log rows ([#963](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/963)) | **High risk** (destructive operation), although one file: Gate 0 and Gate 1, full verification, `code-reviewer` and `architecture-reviewer` | Gate 0 |

## Owner approvals and reviewer passes

- **Owner approval** — a decision the repository owner gives directly: Gate 0
  (requirements approval), Gate 1 (plan approval), Gate 2 (owner review of the finished
  diff and its evidence before commit or activation, where a governing plan or workflow
  requires it), confirmation to merge a named PR, and any separate operation approval a
  governing plan requires. Gates 0–2 always mean owner approvals. An agent may request
  one and record it once given; an agent's relay, summary or inference of the owner's
  intent is not an owner approval.
- **Reviewer pass** — the verdict of a reviewer this file requires (the Review row of
  the risk tiers and the plan-stage council) or the active plan calls for, or careful
  self-review (not independent) where the tier allows it. A pass is evidence for the
  owner, not a decision.

An agent may not treat a reviewer pass as an owner approval, nor an owner approval as a
reviewer pass; a required test or reviewer is waived only by an explicit, recorded owner
exception, given directly and never inferred or relayed. A review that did not run, or
whose reviewer failed, is incomplete, never "no findings", and does not satisfy a
required review.

For **High-risk** changes, the lead offers an optional cross-model review at Gate 2.
Run it only with explicit owner authorization and follow the
[consult protocol](CONSULT_PROTOCOL.md#what-a-consult-is-not). Its advice never
replaces a required reviewer or owner approval.

### Review rounds

At each review stage, collect all findings on the same revision before making
one correction pass, then rerun the applicable checks. Use the
[handoff contract](AUTONOMY.md#handoff-contract) for initial and follow-up reviews.
What happens after the correction depends on the tier:

- **Standard.** The reviewer checks the corrected revision only when the correction
  fixes a blocking finding, introduces a regression, materially changes behavior or
  goes beyond the reported findings. Otherwise the initial review covers it; say in
  the PR description what the correction changed.
- **High risk, and every plan the council reviews.** Each required reviewer
  independently checks the final revision once. If nothing changed, the initial
  reviews cover that revision. Any later edit to the reviewed plan or diff creates a
  new revision: rerun the applicable checks and have each required reviewer check it
  before seeking owner approval or committing. Start a further round only for a
  blocking finding, a regression or a correction beyond the reported findings;
  otherwise record a new nonblocking finding from the final check without editing
  the reviewed plan or diff.

Never downgrade a blocker to avoid a round. Give every finding a disposition in the
council's response matrix or the PR's [Follow-up disposition](#follow-up-disposition),
as applicable. An incomplete review still requires an owner decision before retrying.

## Follow-up disposition

Every PR description has a **Follow-up disposition** section before the PR is marked
ready. This section is the rule's only home; the commands point here.

**What it lists, at every tier:**
- every review finding that was deferred or skipped;
- every accepted limitation and dropped requirement;
- every owner exception to a required test, gate or reviewer.

**Also, at Standard and High risk:**
- every out-of-scope observation made during the work;
- every existing issue the PR touches.

Give each row exactly one disposition:

| Disposition | Meaning | Approval |
|---|---|---|
| Fixed | Fixed in this PR; cite the commit | — |
| Existing #N | Commented on or amended an existing issue | — |
| New #N | Opened a new issue after searching open and closed issues; record the search terms | — |
| Accepted limitation | Ships knowingly; say what the user sees | Owner approval, given directly; record its date. It covers only the row it names |
| Dropped requirement | An approved requirement this PR does not deliver | Owner approval, given directly; record its date |
| Owner exception | A required test, gate or reviewer the owner waived for this PR; name it | Owner approval, given directly; record its date. It covers only the test, gate or reviewer it names |
| Dropped finding | A review finding or out-of-scope observation that names no concrete loss, wrong result or blocked operation | None; record the reason |

- **Proportionate.** A PR with nothing to list writes `None.` A self-reviewed PR still
  lists every item type above that applies at its tier. It needs no search line when it
  touches no issue.
- **Reconcile before creating.** Comment on or amend an existing issue before opening a new
  one.
- **Ownership.** The session that owns the PR writes the section. When one session
  implements and another reviews, the reviewing session writes it and does the post-merge
  check, so the author does not grade its own deferrals.
- **Readiness.** A PR without this section is not ready, just like a PR with a missing
  reviewer pass. Every accepted-limitation, dropped-requirement and owner-exception row
  needs its owner approval recorded before the PR is marked ready. A merge confirmation
  does not approve a row it does not name.
- **After merge.** When the section has rows, the same session checks each one against
  GitHub and the merge commit, corrects any difference, then posts one PR comment:
  `Disposition verified at <merge commit>: N rows as listed`, or the list of corrections.
  A section that says `None.` needs no check and no comment.

## Change-type → gates table

The [risk tier](#risk-tiers) decides whether a reviewer runs. At High risk, the last
column adds to the specialists that section's risk mapping names; each applicable
specialist reviews once.

| Change type | Path globs | Required gates | Specialist at High risk |
|---|---|---|---|
| Route / API | `routes/**`, `app.py` | route pytest target (`tests/test_<route>_routes.py` or `tests/test_<route>.py`) + blueprint-registration coverage in `tests/test_app_factory.py` (`EXPECTED_BLUEPRINTS`) | —. A response-shape change is a named check for `code-reviewer` |
| DB / schema | `utils/db_initializer.py`, `utils/database.py`, `utils/program_backup.py`, `utils/auto_backup.py` | full `pytest` + manual backup/restore smoke | `architecture-reviewer` |
| Business logic | `utils/**.py` (non-DB) | `pytest tests/test_<module>.py` | `product-risk-reviewer` if a computed result in `effective_sets` / `weekly_summary` / `session_summary` / `progression` / `fatigue` can change |
| Frontend (template) | `templates/**` | matching Chromium specs from the feature map below | — |
| Frontend (JS) | `static/js/**` | matching Chromium specs from the feature map below + manual smoke if interactive + `npm run test:js` (required check `JS Unit (Vitest)`) + **regenerate `docs/test_inventory/` whenever a `*.test.js` case is added, removed or renamed** — the Vitest row of the *What trips `Test Inventory Drift`* table below makes that a required-check trip, the same gap the parametrized-configuration note calls out | —. When a reviewer runs, include `.claude/rules/frontend.md`, `static/js/CLAUDE.md`, and the folder guide for any other changed path in the handoff |
| CSS | `scss/**` | `/build-css` + `e2e/visual.spec.ts` if visual surface changes | — |
| CSS (static bundles) | `static/css/**`, excluding the generated `bootstrap.custom.min.css*` (see the `scss/**` row) | **Shared surfaces** (`base`, `layout`, `components`, `navbar`, `a11y`, `motion`, `theme-dark`, `tokens`): full `pytest` — the cascade contracts (`tests/test_css_cascade_contracts.py`, `tests/test_visual_selector_contracts.py`) run inside that total; any edit to them must be explicitly scoped, justified, and must not weaken an existing guarantee — + Chromium `smoke-navigation`, `nav-dropdown`, `accessibility`, `dark-mode`, `summary-pages`, `volume-progress`, `fatigue`, `fatigue-stage4-smokes`, `ui-hardening` + the full `visual.spec.ts` matrix on each platform (see the [test inventory](../test_inventory/TEST_INVENTORY.md) for current counts) + seven-surface Stylelint (`node scripts/css_audit/stylelint_surfaces.mjs`), no category may rise without a recorded owner exception + the Linux visual deep gate (`Deep Gate Visual (Linux)`, `.github/workflows/deep-gate-visual.yml`; `gh workflow run deep-gate-visual.yml`), read under ADR-011 and the retired [visual-determinism plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md#81-what-it-looked-like) §8.1 (a green reached through retries is not a pass); the inherited-reds ledger is spent and is not a reconciliation target. **Page bundles** (`pages-*.css`): that page's specs from the feature map below + its `visual.spec.ts` variants + Stylelint on the edited file | — |
| E2E spec | `e2e/**` | run the spec; intentionally re-baseline if visual | — |
| Tooling / scripts | `scripts/**` at the repository root only — `e2e/scripts/**` stays with the **E2E spec** row above; when two rows match a path, the more specific glob wins | The union from the stem + directory-token search under Targeted-test derivation. If it is empty, `/verify-suite`. **`/verify-suite` regardless of what the search returns** when the changed script writes the `exercises` catalog (`fatigue_stage1_cleanup.py`, `fatigue_movement_pattern_cleanup.py`, `apply_free_exercise_db_mapping.py`, `apply_youtube_curated.py`), writes a committed baseline (`css_audit/emit_baseline.py`), sits on the packaged-artifact path (`stage_package_assets.py`, imported by `Hypertrophy-Toolbox.spec`), or implements one of the two script-backed blocking gates below (`generate_test_inventory.py`, `pyright_baseline_diff.py`). Adding or removing a `.py` or `.mjs` file other than `__init__.py` or `p3_*` under `scripts/css_audit/` also requires `tests/test_css_theme_dark_p3_audit_contracts.py` | `product-risk-reviewer` if the script writes the `exercises` catalog |
| CI workflows | `.github/workflows/**` | full `pytest` — seven test files parse `ci.yml` (`test_playwright_shard_launcher_contracts`, `test_playwright_runner_contracts`, `test_python_version_contract`, `test_node_version_contract`, `test_css_cascade_contracts`, `test_compiled_css_drift_gate_contracts`, `test_release_workflow_contracts`) and no path glob routes to them + regenerate `docs/test_inventory/` if the `e2e-functional-shard` spec list changed | `architecture-reviewer` if a required job is added, removed, renamed or converted to `uses:` |
| AI workflow / agent config | `.claude/**`, `CLAUDE.md`, `*/CLAUDE.md`, `docs/ai_workflow/**` | manual dry-run; run tests only if source behavior changed | — |
| Product docs only | `docs/**`, `*.md` excluding AI workflow files above | none unless examples/scripts changed | — |

> All three plan-review council reviewers — `architecture-reviewer`, `test-strategist`, `product-risk-reviewer` — are live. Run them at the plan stage via [`/council-plan`](../../.claude/commands/council-plan.md). `test-strategist` runs at the plan stage only.

> **Notes on the `static/css/**` row.** Run the full matrix locally with `npm run test:e2e -- e2e/visual.spec.ts`.
> Leave `PW_VISUAL_SEED` and `PW_REUSE_SERVER` unset so the [runner](../../.claude/skills/run-e2e/SKILL.md) starts a server with the visual seed.
> Direct Playwright runs of this matrix require `PW_VISUAL_SEED=1` at server startup.
> The functional seed can cause page-height mismatches from missing plan rows even on unchanged CSS.
>
> **Do not read a red count out of this file.** The visual state is platform-specific and moves whenever baselines are regenerated; the producers are [`MASTER_HANDOVER.md`](../MASTER_HANDOVER.md)'s Windows ledger and the Deep Gate Visual (Linux) compare run itself for Linux — consult those, and never resolve a red with `--update-snapshots`. The Linux ledger [`CSS_PHASE4_WP4_4_LINUX_INHERITED_REDS.json`](../CSS_PHASE4_WP4_4_LINUX_INHERITED_REDS.json) is spent (2026-08-29) and is retained as history only. Declarations covered by the `oracleBlindSpots` register in [`CSS_PHASE4_WP4_4_A_BASELINE.json`](../CSS_PHASE4_WP4_4_A_BASELINE.json) may not cite the pixel matrix as evidence at all and need a computed-style differential instead. `tests/test_css_wp4_4_a_baseline_contracts.py` holds that register equal to the live `prepareForScreenshot()` declarations in `e2e/visual-helpers.ts`; the [original §8 write-up](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md#8-oracle-blind-spot-register-f2) is history. The routing above is derived from the gates the WP4.4 packets actually ran — [the WP4.4-a evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md#12-gates) §12, plus [`_E_LAYOUT_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md) §6, [`_D2_A11Y_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md) §5, [`_F2_NAVBAR_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_F2_NAVBAR_EVIDENCE.md) §5–6, [`_H_COMPONENTS_DEAD_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_H_COMPONENTS_DEAD_EVIDENCE.md) §10, [`_J_THEME_DARK_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_J_THEME_DARK_EVIDENCE.md) §7 and the arc summary [`_K_INTEGRATION_`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_K_INTEGRATION_EVIDENCE.md) §7 — under ruling **N10** in the [retired WP4.4 plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/PLANNING.md), which closes finding F21.

## Blocking CI gates the change-type table does not derive

Three required checks fail on changes the table above does not route to. None is
*narrowly* path-scoped — all three are triggered by broad, cross-cutting conditions — so
they are named here once rather than duplicated into every row.

| Check name (branch protection, verbatim) | What actually blocks | Fix when it reds |
|---|---|---|
| `Test Inventory Drift` | `scripts/generate_test_inventory.py --check` against the committed `docs/test_inventory/`. The job has been red-on-drift since 2026-08-01; it entered branch protection later, re-derived 2026-08-04. The check is a whole-file text diff, so *any* difference reds. | Run `python scripts/generate_test_inventory.py` and commit the regenerated artifact. Never hand-edit it. Never edit the workflow. **And never regenerate while an untracked or gitignored `.md` sits in a globbed surface directory** — that reds `--check` locally while CI is green, and regenerating bakes the local file into the committed artifact. Commit that file or give it a `.local.md` suffix first. |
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
| Parametrized configuration surface | **adding or deleting any file under `.claude/commands/`, `.claude/agents/`, `.claude/rules/`, or `docs/ai_workflow/`** |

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

The parametrized-configuration row is a genuine gap in the routing above: the `AI workflow / agent config`
row says "run tests only if source behavior changed", but *adding or deleting* a file
in those directories changes a parametrized node count and reds a required check even
though no source behavior moved. Editing an existing file in place does not.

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

## Diff collection (used by `/unslop`)

Collect all changed files before deriving tests:

```powershell
git diff --name-only HEAD
git diff --name-only --cached
git ls-files --others --exclude-standard
```

If a feature branch has an upstream or known base, also include `git diff --name-only <merge-base>...HEAD`. De-duplicate the final list. Do not rely on plain `git diff --name-only`; it misses untracked planning and evidence artifacts.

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

## Two gates, two purposes

- **`/unslop`** — the gate for Small and Standard changes. Targeted tests, then the review the tier requires.
- **`/verify-and-polish`** — the gate for High-risk changes. [`/verify-suite`](../../.claude/skills/verify-suite/SKILL.md) (full pytest, then Vitest, then Chromium E2E, stopping at the first failure), then `code-reviewer` and the specialists the change's risks require.

The [risk tier](#risk-tiers) alone selects between them. Both end with the handover and Follow-up disposition the tier requires.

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
specs as [`/verify-and-polish`](../../.claude/commands/verify-and-polish.md#steps) requires.
The original run still counts as a failure.

`nav-dropdown.spec.ts` is no longer a known red as of 2026-06-11; failures there should block navbar/theme changes.
