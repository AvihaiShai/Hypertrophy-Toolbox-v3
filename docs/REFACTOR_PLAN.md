# Deep Refactor Plan — v3 (2026-07-04, full-scan grounded)

> **Trimmed 2026-12-06. The plan is closed.** This file keeps its status, the constraints and
> owner decisions that still bind, the owner review table, and an index of the sections that
> code, CI and other docs cite. The full plan — scan dispositions, every work-packet
> specification, the WP4.3 and WP4.4 narratives and the earlier status updates — is in the
> [copy at `82c0310a`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md).

## Status

Every track is closed. Track A (A1–A8), Track B (WPB.1–WPB.9), Phases −1 through 3 and Phase 4
through WP4.4-k shipped; WP4.4 closed at `k` on 2026-08-01. The continuous Pyright burn-down
closed at 0 diagnostics on 2026-08-29 (#446, #447). The CSS closeout proposal P3 ended at
`P3-a0` (below). No packet is next, and reopening any item takes a new owner decision.

## Sections cited from code, CI and other docs

| Packet | Cited from | Where it lives now |
|---|---|---|
| WP1.7 Volume-splitter service boundary (#121) | `utils/volume_splitter_service.py` | [full section](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#wp17-volume-splitter-service-boundary--shipped-121) |
| WP2.5 Duplication registry | [`DUPLICATION_REGISTRY.md`](DUPLICATION_REGISTRY.md) | [full section](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#wp25-duplication-registry-document-only-decisions) |
| WP3.5 JSON API transport consolidation | [`README.md`](README.md) archive table, `ai_workflow/DOC_RETENTION.md` | [full section](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#wp35-json-api-transport-consolidation) |
| WPB.8 (OD8) erase-flow auto-backup banner | `.github/workflows/ci.yml` | [full section](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#wpb8-od8-wire-showautobackupbanner-into-the-erase-flow) |
| WPB.9 (OD9) required fatigue-context CI job | `.github/workflows/ci.yml` | [full section](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#wpb9-od9-promote-fatigue-contextspects-to-required-ci) |

## Standing constraints

*The blocks from here to the end are quoted as written on their dates. "Above" and "below"
inside them point into the [full plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md).*

### CSS closeout P3

**Status update (2026-08-02, supersedes every status line below, including the
2026-08-01 update):** **CSS closeout proposal P3 is TERMINATED at `P3-a0`.**
Owner decision, 2026-08-02. All three WP4.4 closeout proposals are now settled:
**P1** merged (`d543a4b`, #223), **P2** merged (`4b0670b`, #222), and **P3 ends
at its first packet.**

**`P3-a0` — a read-only audit — is the arc's only implemented packet. `P3-a1` is
NOT funded and `P3-b` … `P3-e` are NOT authorized. Reopening requires a new owner
decision.** a0's assessment of all nineteen committed `scripts/css_audit/` tools
priced `P3-a1` at **nine** new tools rather than the seven Plan v1 proposed —
raising the estimate, not lowering it — which does not clear the cost/risk bar
against the yield accepted at **Q6**.

**Nothing in the Phase 4 end-state below is unlocked by this.** a0 wrote **no**
production CSS and **no** snapshot: `static/css/**` and `e2e/__screenshots__/**`
are byte-identical to `main`. **R4 still stands** — `templates/base.html` is
frozen and `theme-dark.css` is still linked. The 235 Packet-a-span declarations
(C8) and the superset dark-tint gap (G4) remain deferred. The §WP4.4 end-state's
*"or is removed after proof"* half is now **permanently out of reach for this
arc**, not merely deferred within it.

**Three a0 outputs outlive the arc:** the ceiling emitter
`scripts/css_audit/p3_ceiling.py`; the nineteen-tool assessment; and the N8
denominator reconciliation, which closes at 11 failed + 57 passed + **16 that
never ran** = 84 and therefore makes **`totalCount: 11` a floor**. That last one
is reassigned to the separate Linux visual-baseline recovery packet, which is
**not** P3 work and must verify **84** baselines rather than 68. Sized but not
implemented: the standalone **Q10** blind-spot-register repair, ≈170–200 lines,
gated by full pytest alone.

> **Scope note.** Under the owner's final **D3** ruling a terminal packet may write
> **only** the lead block and the next-step section of the three status documents.
> The *"Owner review status table"* at the end of this file recorded P3 as
> planning-only with unsigned gates; `P3-a0` left it untouched rather than exceed
> its authority and escalated it instead. The owner authorized a separate
> documentation packet, which **corrected both of its P3 rows 2026-08-02**.

Record: [`CSS_THEME_DARK_P3_A0_AUDIT_EVIDENCE.md`](CSS_THEME_DARK_P3_A0_AUDIT_EVIDENCE.md)
and [`css_theme_dark_p3/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_theme_dark_p3/PLANNING.md).

### Workout Plan and Workout Log CSS

**Next-state constraints. Items 1–4 are owner-gated and not started; item 5
records the WP4.4 authorization granted at Gate 1:**

1. **Do not remove the 10 deferred interaction-state declarations** from
   WP4.3i-dead. They require animation stabilization plus a same-CSS control
   reaching **zero** differing records; the i-dead contract asserts they are
   still present.
2. **Do not modify the WP4.3i-c Page Header contract.** Section 829 is 15/15
   live and locked.
3. **Do not tokenize the remaining white literals** merely to remove literals —
   the i-o investigation found only **two** live, semantically equivalent
   consumers.
4. The remaining Workout Plan **raw-literal → token extraction and `!important`
   weighting review** is redesign-sized, multi-packet, and **has not started**.
5. *(History: the WP4.3j and WP4.4 progress record, now in the
   [full plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md).)*
6. Deferred and unacted: the superset dark-tint gap (`--superset-bg-1..4` has no
   live dark override) and the dead `body.dark-mode` in
   `static/css/layout.css:1120` (→ WP4.4). *(The `body.dark-mode` rule was later deleted by
   WP4.4-e, PR #195; see the owner review table.)*
7. **WP4.3i-jm and WP4.3i-o were attempted and deliberately not committed** —
   do not re-dispatch them. See `docs/MASTER_HANDOVER.md` for why.

---

## 2. Global rules

1. **Refactor WPs preserve behavior.** Do not change calculations, DB shapes, API shapes,
   status codes, user-visible copy, event timing, or persistence semantics in a refactor PR.
2. **Bug fixes are separate.** Track A below contains behavior changes. One bug or one
   tightly coupled bug family per PR, with a regression test that fails before the fix.
3. **Protected zones may move but may not change:**
   - effective-set factors and informational-only behavior;
   - fatigue thresholds, bands, landmarks, and Stage-4 evidence artifacts;
   - estimator priority chain;
   - progression decisions;
   - weekly/session aggregation and null-routine semantics;
   - volume taxonomy/classification mappings;
   - replace-exercise HTTP-200 error outcomes;
   - the locked fatigue advisory copy;
   - all Phase 2D-D-gated work.
4. **Public/tested is not dead.** Removing a tested function or HTTP endpoint requires an
   owner-approved contract-removal WP. Test deletion is allowed only when that WP names
   the deleted contract and migration impact explicitly.
5. **Dead-code proof is language-aware.** Python checks include decorators, registration
   closures, imports, scripts, tests, CI, and docs. JS checks include imports, DOM wiring,
   inline handlers, dynamic lookup, `window` assignments and actual callers. CSS checks
   include templates, JS-created classes, E2E selectors, and visual-helper overrides.
6. **Gate each source-changing WP.** Run focused tests during
   implementation, then full pytest plus the literal E2E specs named by the WP. Do not record a blanket pre-change baseline; if a failure's origin is unclear reproduce it in an isolated base checkout (CLAUDE.md §4B). Counts may
   change only for explicitly added regression tests or approved contract removals.
   Documentation-only WPs use the repository's docs self-review gate. Phase close uses
   `/verify-suite`.
7. **Preserve import contracts.** Original Python import paths remain valid. Before a
   module split, commit an import/export and import-order characterization test.
8. **One WP = one PR.** Aim for reviewable diffs. Mechanical moves over 400 lines are
   allowed only where marked; do not combine a large move with logic cleanup.
9. **Never stage `data/database.db`; never rename CI job `name:` values.**
10. **Parallel work requires isolation.** Before concurrent work involving the DB, dev
    server, pytest, or E2E, follow `docs/ai_workflow/PARALLEL_WORKFLOW.md` and create
    worktrees with `scripts/new-worktree.ps1`.
11. **Stop quickly.** If a gate fails and one focused correction does not explain it,
    stop and report rather than widening scope; reproduce an unclear failure in an isolated base checkout, never by stashing (CLAUDE.md §4B).
12. **Use symbols, not line numbers, as execution anchors.** Scan line numbers are evidence
    pointers only and will drift.

> **Precedence (2026-12-06).** Where a rule above conflicts with current guidance, the current
> guidance wins: [`CLAUDE.md`](../CLAUDE.md), [`ai_workflow/QUALITY_GATE.md`](ai_workflow/QUALITY_GATE.md)
> and the one-checkout rule in [`ai_workflow/PARALLEL_WORKFLOW.md`](ai_workflow/PARALLEL_WORKFLOW.md)
> (rule 10's worktree step).

---

## 3. Owner-decision queue — RESOLVED 2026-07-04

All ten decisions recorded with the owner on 2026-07-04.

| ID | Decision | Owner decision (2026-07-04) |
|---|---|---|
| OD1 | Is plan weight `0` valid for bodyweight/assisted exercises? | **Allow 0 kg.** Behavior-change WP: fix the falsy-check family (`exercise_manager.py` weight, plus order=0 in remove/reorder), rewrite `test_add_exercise_missing_weight` accordingly. |
| OD2 | What are canonical server bounds for plan/log updates? | **Add sanity bounds.** Behavior-change WP: define and enforce server-side limits (weight ≥0 with sane cap, RIR 0–10, min-reps ≤ max-reps) on add/update paths; new tests; docs then become true. |
| OD3 | Should `GET /export_to_excel` mutate `exercise_order` while assembling a workbook? | **Fix it.** Behavior-change WP: remove the hidden `recalculate_exercise_order` write from Excel export after WP1.8 extracts it. `/export_to_workout_log` was already POST-only and all repository callers already used POST, so no method or frontend migration is needed. |
| OD4 | Null routines: dropped from weekly frequency or bucketed as `Unassigned`? | **Unify as `Unassigned`.** Behavior-change WP on a protected calc zone: weekly summary gains an Unassigned bucket matching session summary. Golden fixtures (WP2.3) must land first; product-risk review required. |
| OD5 | Is the novice branch in `_calculate_weight_increment` a no-op below 20 kg intentionally? | **Make experience matter.** Behavior-change WP on a protected zone: experienced lifters get +5 kg below 20 kg too. Regression tests on both experience levels around the 20 kg boundary. |
| OD6 | Remove/deprecate the five frontend-unreferenced HTTP endpoints? | **Remove them.** Contract-removal WP: delete `/get_routine_options`, `/get_user_selection`, `/get_exercise_details/<id>`, `/get_filtered_exercises`, `/get_unique_values/<table>/<column>` plus their tests, with migration notes. Sequence AFTER WP1.1/WP1.2 (the last one is in scope there). |
| OD7 | Remove the test-only effective-sets pipeline, `advanced_to_basic`, `create_auto_backup_before_erase`? | **Remove all three.** Contract-removal WP(s) with explicit migration notes; authorized test deletions (~26 effective-sets pipeline tests, taxonomy test, backup-contract tests). Note: the pre-erase **file snapshot** in `/erase-data` is live and stays — only the unused DB-table variant goes. |
| OD8 | Wire or delete `showAutoBackupBanner`? | **Wire it up.** Small feature WP: erase flow shows the banner referencing the live file-copy snapshot in `data/auto_backup/` (NOT the OD7-removed DB-table function). E2E on the erase flow. |
| OD9 | Promote `fatigue-context.spec.ts` into required CI? | **Promote to required.** CI WP: add as a NEW job/context (never rename existing required contexts); land after it has run green as non-required for a few PRs. |
| OD10 | Retire the exported/tested streaming-threshold helpers no route uses? | **Keep them.** WP1.8 gives them a clear home during export extraction. |

Owner decisions produce separate WPs — drafted as **Track B** below (2026-07-04).
They are not permission to fold behavior changes into the refactor packets below.
OD1–OD5 supersede the corresponding "Deferred behavior fixes" entries in Track A;
OD6/OD7 removals must be sequenced after the Phase-1 extractions that touch the same
files. OD10 requires no WP (keep as-is; WP1.8 homes the helpers).

---

## Owner review status table — not for agents or LLMs

> **Owner-review aid only.** This table is for the human owner to review progress.
> It is **not** an instruction set, execution queue, authorization to start work,
> or source for autonomous dispatch by agents or LLMs. Agents and LLMs must use
> the detailed work-packet requirements above and wait for explicit owner
> direction wherever the plan requires it.

Snapshot: **2026-08-01**. **WP4.4 is complete and the arc is closed at
`k`.** Every packet `a` through `k` is merged — the tail being `i` (#212,
`5f7b5ac`) with its oracle corrective (#215, `666471e`), `j` (#216, `47c7687`)
and `k` (#217, `c521d3a`). **No packet in this arc is next.** Of the three
closeout proposals, **P1 (#223, `d543a4b`) and P2 (#222, `4b0670b`) are
owner-approved and merged**; **P3** (`theme-dark.css` `:where()` inertia) is
**TERMINATED** — both gates signed 2026-08-02, `P3-a0` shipped (PR #280,
`cd93480`), and the owner terminated the arc at a0. **`P3-a1` … `P3-e` carry no
residual authorization.** See
[`css_theme_dark_p3/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_theme_dark_p3/PLANNING.md). The older
packet counts/status prose is in the full plan.

The continuous pyright burn-down **closed 2026-08-29 at 0 / 0 / 0**; it is neither an
active packet nor a branch, and nothing is queued under it. The standing rules are under
[*Continuous track — pyright baseline burn-down*](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md#continuous-track--pyright-baseline-burn-down) in the full plan.

| Area / packet | Owner-review status | What has been done / current boundary | Why it is not started, deferred, or gated |
|---|---|---|---|
| Owner decisions and plan approval | **Done** | OD1–OD10 are resolved; Track A, Track B, and Plan v3 approvals are recorded. | — |
| Track A — A1–A8 bug fixes | **Done** | All eight fixes shipped in PRs #91–#98 with the integrated test and E2E gates passing. | — |
| Track B — WPB.1–WPB.3 and WPB.5–WPB.9 | **Done** | All owner-decided behavior/contract packets shipped, including the required fatigue-context CI job. | — |
| Track B — WPB.4 `Unassigned` weekly-summary bucket | **Done** | Shipped 2026-08-01. Falsy routines coalesce into one synthetic `Unassigned` session in `_aggregate_weekly_volumes`; the WP2.3 golden was intentionally regenerated and the reviewed delta is confined to the `Calves` sentinel — 16 values across 4 fields × 4 modes, with weekly totals, reps, volume, status and classifications bit-identical. Gate 0 and Gate 1 both owner-signed after a full `/council-plan` (3 reviewers, 19 findings, all dispositioned). | — |
| Phase -1 — evidence, docs, and gate hardening | **Done** | WP-1.0–WP-1.5 shipped. | — |
| Phase 0 — dead code and repository hygiene | **Done** | Phase 0 is closed under the plan’s top-level status. | — |
| Phase 1 — route and service boundaries | **Done** | WP1.1–WP1.8 shipped in PRs #121–#130 while preserving endpoint and response contracts except for separately approved Track B changes. | — |
| Phase 2 — Python structure and schema ownership | **Done** | Phase 2 is closed; this includes the schema registry, duplication registry, protected decompositions, and WP2.2 plan-generator work. | — |
| Phase 3 — JavaScript characterization, extraction, and transport | **Done** | The core JS track is closed; optional WP3.6 was also completed and committed. | — |
| Phase 4 foundation — WP4.-1 through WP4.2 | **Done** | Cascade/load-order foundation, selector hardening, known-red ledger, token consolidation, and shared-frame ownership work are complete. | — |
| WP4.3 page packets completed to the current boundary | **Done** | WP4.3a–WP4.3h are complete; the Workout Plan arc is complete through WP4.3i-filter-btn; Workout Log is complete through WP4.3j-d-hover-paint. WP4.3j-b and WP4.3j-c were audit-only packets, and their authorized deletion follow-ups shipped. | — |
| Workout Plan — 10 deferred interaction-state declarations | **Deferred / gated** | The declarations were investigated and intentionally retained; the existing contract asserts their presence. | Animated interaction states made the deadness oracle unstable. Removal requires animation stabilization and a same-CSS control that reaches zero differing records. |
| Workout Plan — remaining raw-literal/token extraction and `!important` weighting | **Not started / owner-gated** | No implementation packet has started. | The remaining work is redesign-sized and multi-packet; literal removal alone is not sufficient justification. It requires explicit owner direction and a protected visual/cascade plan. |
| Workout Plan — WP4.3i-jm and WP4.3i-o | **Closed / do not resume** | Both investigations were attempted and deliberately left uncommitted. | Their premises did not justify a safe change. They must not be re-dispatched; the detailed reasons remain in `docs/MASTER_HANDOVER.md`. |
| Workout Log — cleanup beyond WP4.3j-d-hover-paint | **Not started / owner-gated** | Work is paused at the completed j-d boundary; retained regions and unverified declarations remain protected by the recorded contracts. | Further cleanup needs a newly scoped packet, explicit owner direction, and fresh cascade/visual measurement. A shared-selector change can alter page-local ownership, so prior deadness findings cannot be generalized. |
| WP4.4-a — shared-surface baseline and cascade harness | **Done** | Merged via PR #187 (squash `46e340e`), read-only, no production CSS changed. Delivered the pinned baseline JSON, the committed harness under `scripts/css_audit/`, nine red-path-proven contracts, and `/fatigue` visual baselines on both platforms under N7. Harness self-checks 22/22; M4 resolution check 9,842 pairs / 0 inversions. | — |
| WP4.4-c — `motion.css` dead success paint | **Done** | Merged via PR #188 (squash `1b13bfc`, 2026-07-28). Deleted the three cascade-dead `.is-success` paint declarations, retaining `success-pulse`; ownership resolved over `CSS.getMatchedStylesForNode` across 11 routes × 2 themes under both `prefers-reduced-motion` states, 0 motion-record differences. Also re-pinned the Packet-a baseline contract to its own `sourceCommit` and added the ancestry assertion. | — |
| WP4.4-b — `base.css` four dead rule blocks | **Done** | Merged via PR #192 (squash `3bec677`, 2026-07-29). Pure deletion, −44 lines: the `.skeleton` block beaten by `motion.css` at equal specificity, plus the three unreachable classes `.loading-spinner`, `.fade-enter`, `.fade-enter-active`. All 12 `:root` custom properties retained and contract-pinned under M9. Packet contracts 8 passed; full pytest 2,204 / 1 skipped; five required specs 68 passed; visual 65 passed / 1 ledgered known red; Stylelint −2, no rule increased. | — |
| WP4.4-e — `layout.css` unreachable rule blocks | **Done** | Merged via PR #195 (squash `1346a35`, 2026-07-29). Pure deletion of **34 rule blocks, −218 lines, 0 insertions**: the `.tbl-col-chooser*` widget (10), `.form-container` (9), `.input-frame .row` (6), `.el-clip`/`.col--*` (3), `.tbl--loading` + `::after` + orphaned `@keyframes tbl-spin` (3), `.sr-only`, standalone `.tbl-toolbar`, `body.dark-mode`. Census 0 on the full selector across 11 routes × 2 themes × 16 widths; 0 declaration-owner differences / 64,961 records; contracts 13 passed with 13/13 red-path proven; pytest 2,230 / 1 skipped; seven required specs 89 passed; visual 65 / 1 ledgered red; Stylelint 2,875 → 2,857 (−18); `!important` 24 → 24; `@layer` 0 → 0. | — |
| WP4.4-d1 — `a11y.css` superseded scale/menu generation | **Done** | Merged via PR #197 (squash `59e5b10`, 2026-07-29). Pure deletion of **14 rule blocks, −99 lines, 0 insertions**: `.scale-control`, `.scale-control-label`, `.scale-btn-group`, `.scale-labels`, `.scale-label`, `.accessibility-menu`, `.accessibility-section*` and their `@media` overrides. The live compact generation (`.scale-control-compact`, `.scale-btn-compact`, `.scale-indicator`) is retained and contract-pinned. Full-selector census **0 for all 14 across 164 contexts** (2 themes × 10 widths × 8 `data-scale` levels + print + reduced-motion); **oracle validity gate passed first** (live generation census > 0 in 160/160). Residual `.scale-control` matches attributed by CDP to the **retained** `@media print` rule at source lines 329–331; **0** rules on `screen`. Contracts 16 passed with **15/15 red-path proven**; pytest 2,245/1 skipped; nine specs 127 passed; visual 65/1 ledgered red; Stylelint 2,857 → 2,851 (−6). `!important` **51 → 51**, custom properties 17 → 17, `@layer` 0 → 0. | — |
| WP4.4-d2 — `a11y.css` `!important` re-weighting | **Done** | Merged via PR #201 (squash `0a912d9`, 2026-07-29). Adjudicated all 51 annotations: `.is-invalid { box-shadow }` certified and de-weighted; 50 retained. The C50 census nomination failed targeted exact-structure certification because ownership moves to `pages-workout-plan.css:4449` in 15/15 light measurements despite the same computed value. `!important` 51 → 50; declarations/rules/custom properties/layers unchanged. Contracts 22 passed with 22/22 red paths proven; pytest 2,268/1 skipped; nine specs 127 passed; visual 65/1 ledgered red; all 14 CI checks green. | — |
| WP4.4-f2 — `navbar.css` generation consolidation | **Done** | Merged via PR #205 (squash `6a5465c`, 2026-07-30). Consolidated three exact duplicate source rules: layered scrollbar declarations, layered dark-toggle defaults, and identical-match-set calm container declarations. Style rules 193 → 190; declarations 692 → 690; lines 1,536 → 1,533. The sole layer remains at lines 6–883; all 93 `!important` occurrences, 72 custom-property declarations and pinned nav variables are unchanged. Exact owner matrix 486/486 green; genuine M6a control settled 7 transitions; contracts 62; pytest 2,271/1; required Chromium 127 + fatigue 8; visual 65/1 inside the band; Stylelint −5; all 14 CI checks green. | — |
| WP4.4 — shared bundles through `h` | **Done** | `g` merged in #207 (`4b7ca58`), its terminology correction in #209 (`a895cb0`), and `h` in #208 (`b2b1cb7`). PR #211 (`1019d34`) then corrected the visual harness prerequisite without snapshots or effective-render change. | Do not re-dispatch. The g/h zero-winner-versus-removal lesson remains binding. |
| `a11y.css` bare `.scale-btn` rules | **Done** | PR #302 (`9c83777`, merged 2026-08-10) independently certified and atomically deleted all eleven rules. No deletion packet remains. | **Do not re-dispatch.** |
| `layout.css` `.tbl-show-*` / `.tbl-hide-*` breakpoint helpers | **Done** | PR #300 (`b6550e6`, merged 2026-08-05) established that the bare `div` probe host caused the apparent oracle limitation and atomically deleted all nine rules. No deletion packet remains. | **Do not re-dispatch.** |
| WP4.4-i — shared `:is()` selector repair | **Done** | Merged via PR #212 (squash `5f7b5ac`, 2026-07-31 18:44 +03), splitting the Progression branch out of the shared `components.css` `:is()` family. Oracle corrective in PR #215 (squash `666471e`, 2026-08-01). | Lesson retained: artifact names do not establish provenance — a before/after pair must be re-derived from the commits it claims. |
| WP4.4-j — `theme-dark.css` triage | **Done** | Merged via PR #216 (squash `47c7687`, 2026-08-01). Deleted 25 shadow-certified declarations from `theme-dark.css`; the preservation rule held — uncertified, custom-property and JS-state work was retained, with no rebaseline and no visible change. | — |
| WP4.4-k — final integration | **Done** | Merged via PR #217 (squash `c521d3a`, 2026-08-01), docs/verification only. Closed out WP4.4 and reconciled `REFACTOR_PLAN.md`, `MASTER_HANDOVER.md` and [`ACTIVE_DEVELOPMENT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/ACTIVE_DEVELOPMENT.md). | N10 stays evidence-only; do not edit `QUALITY_GATE.md`. Corrective subpackets are limited by [`N4_CONTINUATION_AUTHORITY.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/N4_CONTINUATION_AUTHORITY.md); closing the arc spent that authority but did not lift its limits. |
| Superset dark tint and `layout.css` dead `body.dark-mode` | **`body.dark-mode` RESOLVED by WP4.4-e; superset tint still deferred** | `body.dark-mode` was re-proved and **deleted** in PR #195. The rule was *functional* (all seven `--tbl-*` tokens changed in 11/22 contexts when the class was applied) but its selector was *never satisfied*: `<body>` never carries the class and `darkMode.js:64` sets `data-theme` on the root element. Deleted on **unreachability**, explicitly **not** the ordinary non-winner rule, which does not apply to custom properties. The seven tokens keep their live `[data-theme="dark"]` definitions, now contract-pinned. The missing live dark override for `--superset-bg-1..4` remains recorded and unchanged. | The superset tint belongs to `theme-dark.css` ownership (packet `j`), still gated. |
| Continuous pyright baseline burn-down | **Done — closed 2026-08-29 at 0 / 0 / 0** | **Ten packets** took the baseline **132 / 42 / 26 → 0 / 0 / 0**, ending with [#446](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/446) (`1226e46`, **37 / 16 / 11 → 9 / 2 / 1**) and [#447](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/447) (`3532f86`, **9 / 2 / 1 → 0 / 0 / 0**). The earlier profile-estimator slice (#336, `01d890d`) had moved it **139 / 45 / 28 → 132 / 42 / 26**. **No further packet and no baseline regeneration are queued.** | Closed by the residual reaching zero, not by a phase-close packet. **The rule outlives the reduction:** the committed allowlist is empty, so any net-new error- or warning-severity diagnostic reds the required `Type Check` context and must be fixed in code rather than absorbed by a re-widened baseline. |
| Overall refactor plan | **Partially complete; WP4.4 closed at `k`; Track B closed** | Track A and Phases -1 through 3 are complete; **Track B is now complete — WPB.4, its last packet, shipped 2026-08-01**. WP4.4 is complete — every packet `a` through `k` is merged and the arc is closed, discharging the dated N4 authority. **All three closeout proposals are now discharged**: P1 (#223, `d543a4b`) and P2 (#222, `4b0670b`) merged, and **P3 is TERMINATED** — both gates signed 2026-08-02, `P3-a0` shipped (#280, `cd93480`), arc terminated at a0. | Remaining Workout Plan/Log cleanup stays paused. **P3-a1 … P3-e carry no residual authorization; reopening P3 requires a new owner decision.** The 235 layer-pin declarations remain deferred. |
