# Hypertrophy Toolbox v3 Documentation

This directory holds current references, open work, and retained completion history. Use the categories below to distinguish their roles.

## Active Docs

### Product Reference

The [`product/`](product/) suite describes the shipped application — behavior, schema, and design.
It is descriptive and carries no task status; current public tracking is in GitHub, with runtime handover context in `MASTER_HANDOVER.md`.

- **[product/README.md](product/README.md)** - Suite index, canonical-source map, conflict rules, terminology, and how work gets planned
- **[product/APP_FLOW.md](product/APP_FLOW.md)** - Every screen: purpose, controls, action types, and success / no-result / failure outcomes
- **[product/BACKEND_SCHEMA.md](product/BACKEND_SCHEMA.md)** - Every table, column, constraint, index, and relationship, with an ER diagram
- **[product/DESIGN_BRIEF.md](product/DESIGN_BRIEF.md)** - The shipped design system: tokens with measured consumers, theming, typography, motion, accessibility
- **[product/CATALOG_PROVENANCE.md](product/CATALOG_PROVENANCE.md)** - Where the exercise catalog's values came from: original, imported, or guessed by a script

### Project State
- **[docs_cutover/README.md](docs_cutover/README.md)** - Documentation cutover rules, completion criteria and the owner-reviewed pilot boundary
- **[GitHub Project board](https://github.com/users/AvihaiShai/projects/5/views/2)** - Current public work, organized by canonical workstream parents; issues own status, decisions and completion evidence
- **[MASTER_HANDOVER.md](MASTER_HANDOVER.md)** - Runtime handover and operating context; the file new agents read first
- **[CHANGELOG.md](CHANGELOG.md)** - Version history and recent work
- **[DECISIONS.md](DECISIONS.md)** - Durable project decisions and lightweight ADRs
- **[LEFTOVERS_BY_PRIORITY.md](LEFTOVERS_BY_PRIORITY.md)** - Closed queue, trimmed to the rules that outlived its items, held artifacts, source TODOs and the FINDING-1 record; current public tracking is in GitHub
- **[OPEN_WORK_EXECUTION_PLAN.md](OPEN_WORK_EXECUTION_PLAN.md)** - Retained sequencing, decision gates and closed/parked boundaries, with links to current GitHub tracking

Documentation cutover is tracked in [#595](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/595),
with index/status corrections in [#577](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/577)
and operating-guidance reconciliation in [#580](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/580).
Source contracts, approval boundaries and evidence remain in the retained documents; issue publication does not replace or retire a document by itself.

### Working on the project

- [Shared guide](../CLAUDE.md) covers [scope and approval](../CLAUDE.md#scope-and-approval), [checkout isolation](../CLAUDE.md#checkout-isolation-and-retirement) and [subsystem rules](../.claude/rules/). Claude Code loads matching rules automatically.
- [Quality gate](ai_workflow/QUALITY_GATE.md) sets tests, live UI verification and review by risk and changed path.
- [Documentation retention](#documentation-retention) covers keeping, archiving and retiring records.
- Use [the refactoring guidance](../CLAUDE.md#b-refactor-safely) to investigate an unclear failure. Keep generated output in gitignored `artifacts/`, including Playwright reports and pytest caches.
- The [P1.6 dependency closeout](P1_6_DEPENDENCY_QUEUE_CLOSEOUT.md) records the 2026-08-03 decisions on Stylelint (#287) and Playwright (#288) and their Dependabot freezes. See [#603](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/603) for the coordinated Playwright upgrade.

### Runtime, UI, And Testing
- **[CSS_OWNERSHIP_MAP.md](CSS_OWNERSHIP_MAP.md)** - Current CSS loading and ownership map
- **[E2E_TESTING.md](E2E_TESTING.md)** - How to run Playwright, and what each spec covers. For counts see **[test_inventory/TEST_INVENTORY.md](test_inventory/TEST_INVENTORY.md)**, the generated single producer
- **[UI_SCENARIOS_GAP_ANALYSIS.md](UI_SCENARIOS_GAP_ANALYSIS.md)** - Known Issues table (KI-001…KI-013), the contracts the UI tests lock, and unreproduced risks

### Feature Docs
- **[muscle_selector.md](muscle_selector.md)** - Muscle selector component notes
- **[muscle_selector_vendor.md](muscle_selector_vendor.md)** - Vendor SVG attribution

## Feature folders

Active includes current references, deferred work, and records awaiting reconciliation.
Closed describes execution status; current contracts and evidence in those folders stay in place.
The archive container is indexed separately below.

### Active

- [ai_workflow/](ai_workflow/) — verification and review policy
- [ci_cd_expansion/](ci_cd_expansion/) — CI/CD expansion plan, settings-activation records and the machine-read B1 action inventory
- [ci_cd_phase3/](ci_cd_phase3/) — pinned Pyright baseline used by CI
- [product/](product/) — always-active reference for shipped behavior, schema, and design
- [project_direction/](project_direction/) — agreed project direction, owner decisions and workstream sequencing
- [r23_js_unit_promotion/](r23_js_unit_promotion/) — JS-unit Q4/D2 decision record
- [release_pipeline/](release_pipeline/) — shipped pipeline and remaining release/deep-gate entry conditions
- [test_inventory/](test_inventory/) — generated test inventory checked by CI
- [testing_phase2/](testing_phase2/) — current, test-pinned accessibility exceptions

### Closed (history)

- [fatigue_meter/](fatigue_meter/) — shipped meter and heatmap; Stage 4 closed, with calibration contracts and evidence retained
- [msys_destination_validation/](msys_destination_validation/) — guard destination validation and drive-root monitor, merged in #654; delegated acceptance and coverage limits in its closeout
- [user_profile/](user_profile/) — shipped profile; design and estimator/calibration references remain current

## Archive

The [earlier handover entries](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/master-handover/CURRENT_STATE_HISTORY.md), [work queue history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md) and [orchestration history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/cross-model-orchestration/CROSS_MODEL_ORCHESTRATION_HISTORY.md) were retired to Git history on 2026-12-06; each link opens the file at `a9df1390`. Review individual records against the [retirement criteria](#retirement-criteria) before removing them.

For current UI work, use the [design brief](product/DESIGN_BRIEF.md) for the shipped visual design and [app flow](product/APP_FLOW.md) for screen behavior. [PR #813](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/813) links to the retired redesign plans and mockups.

- **[archive/VOLUME_TAXONOMY_AUDIT.md](archive/VOLUME_TAXONOMY_AUDIT.md)** - Phase 0 live database audit (2026-04-25). Completed audit, now archived.
- **[archive/2026/ki005_controls_persistence/PLANNING.md](archive/2026/ki005_controls_persistence/PLANNING.md)** - KI-005 Workout Controls persistence plan and owner rulings (shipped 2026-07-13). The reasons for each rule are summarized in the KI-005 block of [`e2e/ui-hardening.spec.ts`](../e2e/ui-hardening.spec.ts); the held Stage 4 restore is in the [handover](MASTER_HANDOVER.md#preserved-obligations-in-feature-folders).

## Removed From Active Docs

[PR #556](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/556) moved exercise removal into the Workout Plan service. The post-redesign review closed the workstream and recorded the deferred follow-ups in [#594](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/594#issuecomment-7439918644).

Two superseded guides were retired to Git history on 2026-11-11 by #670:
[`FILTER_VIEW_MODE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/04816d8d8d6ee576ae3f2738468e29d8078fa293/docs/FILTER_VIEW_MODE.md)
and [`program_backups.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/04816d8d8d6ee576ae3f2738468e29d8078fa293/docs/program_backups.md),
linked at `04816d8d`, the last commit containing both. Their accurate content lives in
[`product/APP_FLOW.md`](product/APP_FLOW.md) (*Muscle naming mode*, *Backup Center*, *Startup snapshot*).

The old Backup Center hardening plan, Calm Glass redesign plan/audit/mockup, seed-fix plan, and spring-cleanup Phase 4/5 execution plans were completed and superseded by the current source, changelog, CSS map, and Backup Center docs.

Six shipped feature plans were retired to Git history on 2026-11-14 under
[Documentation Retention](#retirement-criteria). Each link opens the
plan at `189756f4`, the main snapshot immediately before this batch:

- [agent_workflow_integrity](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/agent_workflow_integrity/PLANNING.md) — shipped as #292
- [blank_null_rep_bounds](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/blank_null_rep_bounds/PLANNING.md) — Gate 0 #465, fix #467
- [page_readiness](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/page_readiness/PLANNING.md) — shipped as #347, #350 and #355
- [pyright_volume_splitter](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/pyright_volume_splitter/PLANNING.md) — shipped as #328
- [superset_routine_selection](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/superset_routine_selection/PLANNING.md) — shipped as #346
- [wpb4_unassigned_bucket](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/wpb4_unassigned_bucket/PLANNING.md) — shipped as #256

Twelve completed records and navigation stubs were retired to Git history on 2026-11-16
under the same criteria. Each historical link opens the file at `a0c32d63`, the last
commit containing all twelve on this batch branch. Current references are listed alongside it.

| Retired file | Maintained home |
|---|---|
| [archive/2026/fetch-wrapper/WP3_5_FETCH_INVENTORY.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/2026/fetch-wrapper/WP3_5_FETCH_INVENTORY.md) | [Transport closeout](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#wp35-json-api-transport-consolidation) and [fetch wrapper](../static/js/modules/fetch-wrapper.js) |
| [archive/MISSING_TESTS_CHECKLIST.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/MISSING_TESTS_CHECKLIST.md) | [Current test inventory](test_inventory/TEST_INVENTORY.md) and maintained tests |
| [archive/MISSING_TESTS_PART2.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/MISSING_TESTS_PART2.md) | [Current test inventory](test_inventory/TEST_INVENTORY.md) and maintained tests |
| [archive/SUPERSET_FEATURE.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/SUPERSET_FEATURE.md) | [Product flow](product/APP_FLOW.md), [schema](product/BACKEND_SCHEMA.md) and [superset tests](../tests/test_superset.py) |
| [archive/ci_cd/phase1/PLANNING.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/ci_cd/phase1/PLANNING.md) | [E2E inclusion and privacy rules](../e2e/CLAUDE.md), current CI and retained [A11 evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/master-handover/CURRENT_STATE_HISTORY.md) |
| [archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION.md) | [Planning](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION_PLANNING.md) and [execution](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION_EXECUTION.md) siblings, both retired 2026-12-05; #632 records their follow-ups |
| [backup_schema_version/PLANNING.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/backup_schema_version/PLANNING.md) | [ADR-008](DECISIONS.md#adr-008-backup_schema_version-is-a-reserved-informational-label-not-an-enforced-contract), [#373](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/373) and [restore fuzz tests](../tests/test_program_backup_restore_fuzz.py) |
| [deep_gate_robustness_gate0/GATE1_PLAN.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/deep_gate_robustness_gate0/GATE1_PLAN.md) | [Runner contract tests](../tests/test_playwright_runner_contracts.py); [original evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_robustness_gate0/EVIDENCE.md), retired 2026-12-05 |
| [doc_truth/PLANNING.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/doc_truth/PLANNING.md) | [Duplication registry](DUPLICATION_REGISTRY.md), [quality gate](ai_workflow/QUALITY_GATE.md) and [retention rules](#documentation-retention) |
| [p1_4_debug_scaffolding/PLANNING.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/p1_4_debug_scaffolding/PLANNING.md) | [#291](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/291) preserves decisions, visual measurements and residual observations |
| [user_profile/PLANNING.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/user_profile/PLANNING.md) | [Design](user_profile/DESIGN.md), [estimator](../utils/profile_estimator.py) and [tests](../tests/test_profile_estimator.py); [execution log](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/user_profile/EXECUTION_LOG.md), retired 2026-12-05 |
| [worktree_cleanup/AMENDMENT_2026-09-28.md](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/worktree_cleanup/AMENDMENT_2026-09-28.md) | [Retained council record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/drive-root-amendment/PLANNING.md#historical-source-reference-landing) reproduces this navigation stub; the September original remains private |

This index is maintained by hand. It carries no dated freshness stamp on purpose — one
was previously written here and went stale without anyone noticing. Check `git log` for
this file if you need to know when it last changed.

## Documentation retention

Keep active guidance current. Trim shipped checklists to a summary and record durable decisions as ADRs in [DECISIONS.md](DECISIONS.md). Keep commands, paths and verification status concrete. Remove speculation once tests, code or the changelog settle it.

### Retention classes

- **Always active** — `CLAUDE.md`, `docs/MASTER_HANDOVER.md`, `docs/ai_workflow/**`, `docs/product/**`, `docs/DECISIONS.md` and `docs/CHANGELOG.md`. Keep these in the active tree. Update them when workflow or project decisions change. The [product reference](product/README.md) describes shipped behavior and has no task status. Never nominate it as orphaned, archive it or retire it. Reserve `PLANNING.md` and `EXECUTION_LOG.md` for workstreams outside that suite.
- **Active workstream** — keep feature plans, execution logs and research while active, paused or referenced by the handover. Keep current runbooks, files the app, tests, scripts or CI need, and unresolved requirements including those deferred to a named trigger.
- **Local material** — keep `debug/`, `*.local.md` (including local handovers), generated command output, screenshots and test logs out of project history. A committed document may quote a necessary short excerpt. Follow [owner approval and preservation rules](../CLAUDE.md#checkout-isolation-and-retirement) before deleting transient material. Never use local cleanup to remove a tracked record.

### Archive criteria

Archive a plan, audit or migration record only when the work shipped or was explicitly abandoned, the record is closed or shipped, a better current source is named in the active index or feature folder, no open handover follow-up points to it and all inbound references can be fixed in the same change.

Move it to `docs/archive/<year>/<feature>/` with its original name unless misleading. Follow the reference checks below. Note the move in the changelog or handover if it belonged to an active workstream.

### Retirement criteria

Under the owner decision of 2026-11-11, revised 2026-12-05, completed or abandoned plans may leave the checkout when every useful obligation has a maintained home. Archives can stay. Historical evidence may move to Git history when the current guide states the decision and cites the evidence directly through a full commit SHA from main, a PR or an issue.

1. Obtain owner approval for a small, separately reviewed batch of exact files. For each, name the guide, decision, test, source, PR or issue preserving its content. Give unresolved work a tracked home first.
2. Show that decisions, evidence, deferred requirements and human references survive. Absence of machine readers alone is insufficient. Keep uncertain files or archive them if eligible.
3. Complete the reference checks below and remove approved files in the same PR. Record each path in [CHANGELOG.md](CHANGELOG.md) with a link at the last commit on main containing it.

### Reference checks for both procedures

Search the whole repository for filenames and shorthand, including code, scripts, tests, contracts and workflows. Fix references in this index and affected guides, check internal relative links and heading anchors, and inspect unchanged prose against the final diff. Pin historical references to the exact commit. Keep the file if any dependency still needs its path.

The [orphan assessment and dispositions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d162a71e3e8f817485fd5b372e2a4b1bfd0a8b8f/docs/ai_workflow/DOC_RETENTION.md#L60-L105) preserve earlier evidence. The date holds expired. Check shorthand `_B` through `_G` for `CSS_PHASE4_WP4_3I_*` separately from `CSS_PHASE4_WP4_4_*`. Keep both baselines. The [WP4.4 contracts](../tests/test_css_wp4_4_a_baseline_contracts.py) read [the WP4.4 baseline](CSS_PHASE4_WP4_4_A_BASELINE.json). The [emitter](../scripts/css_audit/emit_baseline.py) cites [the Stylelint baseline](CSS_PHASE4_WP4_1_STYLELINT_BASELINE.json) as historical evidence. Its counters no longer feed CI or tests.
