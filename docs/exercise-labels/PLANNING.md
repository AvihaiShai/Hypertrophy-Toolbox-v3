# Plan Review — Exercise label resolution (#966)

## Section 0 — Requirements Brief

**Raw request** (verbatim)
> [https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/966](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/966) - work on this item end to end until it get done. use multiple agents in order to work quicker and smarter.
> use ai consulting team in case needed decisions.

**Problem**

Equivalent catalog spellings can produce different filter results, training totals and generator eligibility depending on installation history. Users need consistent interpretation without losing their original catalog values, exercise identifiers or API compatibility. Replacement, exports and saves also need to respect the catalog vocabulary and retain user data.

**Facts**

- Issue #966 makes training totals, generator eligibility, filters and preservation prerequisites for the release containing #965. Replacement, exports, filter inventory and save safeguards may follow. The relevant counting rules must be verified before #794 consumes those totals.
- #966 reports historical fixture observations, including 253 of 663 October exercises missing expected Simple primary filters, 15 raw sets under `chest` versus zero Basic `Chest` volume, and 73 fresh-seed tertiary `Erectors` entries missed by Lower Back. The casing-inclusive historical tallies identify fixtures. They do not specify the number of rows to transform.
- #620 retains `Front-Shoulder` and maps both `Mid/Upper Back` and `Mid/upper Back` to `Upper Back`. Its consulting decisions cover taxonomy choices and carry no gate sign-off.
- At inspected base `3f64bb5c`, volume progress already has a taxonomy lookup and separate role weights. Weekly and Session Summary aggregation read catalog muscle labels from the result rows. Per-muscle fatigue resolves catalog muscle roles into buckets before accumulating their scores. These consumers require individual compatibility evidence.
- The October historical schema identifies exercises by `exercise_name`. The November fixtures also cover a layout with a numeric ID. [Historical schema fixtures](../../tests/fixtures/historical_schemas.py)

**Acceptance criteria**

Before releasing #965

1. Given the supported muscle-group, isolated-muscle and equipment vocabulary, when an approved alias including the examples in #966 is looked up with case or outer whitespace variation, then it resolves to one stable internal identity. Preferred display names follow #966 and #620. Conflicting alias definitions fail tests, and internal keys never appear in UI, exports or API representations. Existing API spellings and identifiers remain compatible.
2. Given fresh, historical, previously upgraded and user-edited catalogs with mixed labels in primary, secondary and tertiary roles, when users apply individual or combined picker filters, then the exact matching exercise identities agree with the documented filter rules. Include fresh-seed tertiary `Erectors` under Lower Back and verify the approved historical aliases using the existing taxonomy tests. Unknown or ambiguous values, including `box` absent a verified match, remain selectable with their original spelling and whitespace and receive no guessed meaning.
3. Given matched fixtures with canonical or mixed spellings and repeated roles, when Weekly Summary, Session Summary, volume progress and fatigue calculate results, then each agrees with hand-calculated expectations for its existing counting rules and search groupings are checked independently. On an isolated 12-set Chest target, three primary sets leave nine for either `chest` or `Chest`. Routine Review retains its independent fingerprints and credit rules.
4. Given the shipped October 30 fixture, when the advanced gym equipment eligibility check evaluates the original exercises, then all 662 exercises with known equipment pass that check, including aliases such as `kettlebell` for `Kettlebells`, and `box` remains unresolved. Match original entries by their historical exercise names to distinguish them from seed additions.
5. Given normal startup or upgrade has finished, when the stored values in `exercises` and `exercise_isolated_muscles` are captured, catalog reads are exercised and the app is restarted with the same seed and no user edits, then both snapshots after the baseline match the original values byte for byte, including association rows and whitespace. Verify separately that label resolution issues zero writes to either table during reads or restart, including updates that assign existing values.
6. Given the release evidence, when it is reviewed, then the PR migration notes explain user-visible changes and updated tests cover the outcomes above. Evidence for the relevant counting rules is available before #794 uses the totals for recommendations.

Remaining #966 acceptance

7. Given a mixed catalog fixture, when users replace exercises or export catalog-backed data, then those flows interpret known aliases through the shared vocabulary while preserving existing contract spellings and exercise identities. An inventory covers force, mechanic, utility and difficulty. Each offered filter narrows an appropriate mixed fixture or explains why the selection is unavailable.
8. Given seeded and synthetic records containing known and unknown labels together, significant whitespace and an isolated-muscle association absent from the label text, when the records are opened, an unrelated field is saved and the records are reopened, then the original labels and association survive the round trip. Establish this evidence before applying shared normalization to saves.

**Calculation surface**

- In-scope calculation functions for label interpretation at the inspected base are `utils.weekly_summary._aggregate_weekly_volumes`, `utils.session_summary._aggregate_muscle_volumes`, `utils.volume_progress.aggregate_planned_sets`, `utils.volume_taxonomy.canonical_pst`, `utils._fatigue.per_muscle.canonicalize_muscle_for_fatigue` and `utils._fatigue.per_muscle.aggregate_muscles_for_session`. Verify their callers and downstream totals using the existing contribution and effort rules.
- Worked example using the reported historical mismatch as the before behavior. For the same catalog row with primary `chest`, three planned sets, no other contributors and a 12-set Basic `Chest` target, the missed lookup credits zero and leaves 12. A resolved lookup credits three and leaves nine. This is an illustration of the reported behavior, not a replay against the inspected base.
- Document visible effects in the PR migration notes and update automated coverage for each calculation surface, including separate hand-calculated repeated-role expectations and Routine Review compatibility.

**In scope**

- Shared read-time interpretation, picker behavior, training totals, generator equipment eligibility and upgrade/read/restart preservation for the first delivery.
- Replacement and export vocabulary, the four filter inventories and lossless save evidence for the remaining delivery.

**Out of scope / non-goals**

- Permanent catalog conversion, DB re-keying, changes to muscle-credit policy or Routine Review semantics, and #794 recommendation implementation.
- The anatomical rename, Mid/Upper Back regrouping, shared-list hardening, classifier optimization and curated-list changes that #620 left unselected.

**Assumptions made**

- ⚠️ Existing API spelling compatibility applies to the established public fields and values of each endpoint. A picker may display the approved filter name where that does not change the current API representation.
- ⚠️ A stored unknown label should be available as a distinct exact-value selection wherever its catalog field is already exposed as a filter. Catalog storage alone does not imply adding a new control.
- ⚠️ The later save criterion protects untouched labels and associations while allowing deliberate edits through their existing workflow. It does not select a save-time vocabulary conversion.
- ⚠️ Existing export fields that represent raw catalog values retain the stored text verbatim. Exports use the shared vocabulary for matching and grouping.

**Open questions for the user**

- Are there any exceptions to the proposed raw export field behavior? For each exception, identify the field and intended spelling before planning that slice.

### Section 0 sign-off — GATE 0

- [x] User confirms the acceptance criteria match intent.
- [x] User reviewed the assumptions and corrected or accepted each one.
- [x] Blocking questions are answered.

**Owner decision, 2026-12-19** — Criteria 1–8 and all four assumptions were approved as written. Raw export fields have zero exceptions. Each keeps the stored text verbatim, and the vocabulary applies only to export matching and grouping.

**Owner conditions** (verbatim)

> 1. Deliver in two PRs: PR 1 = the "Required before releasing #965" checklist (criteria 1–6); PR 2 = the remaining acceptance (criteria 7–8). The plan says which criteria each PR closes, and only the PR that finishes the last checklist item may carry a closing keyword for #966. Check the PR body for stray "close/fix #966" wording.
> 2. Include a State transitions table in the plan (catalog read, upgrade, restart, save) showing what is written to `exercises` and `exercise_isolated_muscles` at each step. For read and restart the answer must be nothing.
> 3. Before any worker runs, tell me the model it will use. Do not rely on Sol or Terra unless that family's compatibility check has passed (#902); if it hasn't, stop and ask me.
> 4. Stop at Gate 1 for my approval before implementation.
> 5. Do not touch my live database. Use seeded scratch DBs, with DB_FILE set as well as HT_RUNTIME_DIR.
> 6. Never merge. Open the PR, run the required reviewers on the final head after the suites pass, mark it ready, and stop.

---

## Plan v1

**Goal** — Make the same exercise usable in filters, calculations, generation, replacement and exports across catalog histories while preserving user data and public contracts.

**Scope** — PR 1 closes criteria 1–6 and supplies the release evidence for #965 and the counting evidence for #794. PR 2 closes criteria 7–8 and uses PR 1 as its implementation base. Permanent catalog conversion, re-keying, calculation policy changes, Routine Review changes and #794 recommendations are outside both PRs.

**Artifacts**

| Path | Change | Notes |
|---|---|---|
| `utils/exercise_labels.py` (proposed) | PR 1 new | Pure domain-scoped alias lookup and preferred labels, independent of DB, routes and consumer groupings. |
| `utils/filter_predicates.py`, `utils/filter_values.py`, `routes/workout_plan.py`, `static/js/modules/filters.js` | PR 1 adapt where needed | Trace the picker from option rendering and submission through predicates. Preserve public inputs, returned IDs and response shapes. PR 2 inventories force, mechanic, utility and difficulty here. |
| `utils/volume_taxonomy.py`, `utils/volume_progress.py`, `utils/weekly_summary.py`, `utils/session_summary.py`, `utils/_fatigue/per_muscle.py` | PR 1 adapt | Feed resolved identities into consumer-specific grouping and retain presentation adapters. |
| `utils/plan_generator.py` | PR 1 adapt | Resolve stored equipment and the existing eligibility policy's vocabulary at the same boundary. |
| `utils/runtime_init.py`, `utils/db_initializer.py`, `utils/schema_registry.py`, `utils/catalog_upgrade.py`, `utils/legacy_upgrade.py` | PR 1 audit, change startup paths as needed | Preserve existing conversion, backup and seed publication guarantees. Constrain catalog writes to actual lifecycle changes. |
| `utils/exercise_replacement.py`, `utils/export_service.py`, `utils/volume_export.py`, `routes/exports.py` | PR 2 adapt matching or grouping and pin contracts | Inventory output field provenance and preserve raw cells and existing public representations. |
| `utils/exercise_manager.py` | PR 2 characterize and protect | Trace `save_exercise` callers and payload intent before changing the upsert or association synchronization. |
| `tests/test_volume_taxonomy.py`, `tests/test_plan_generator.py`, `tests/test_catalog_upgrade.py`, `tests/test_catalog_invariants.py`, `tests/fixtures/historical_schemas.py` | PR 1 extend | Exercise domain, picker, eligibility and persistence evidence through existing fixtures and historical upgrade coverage. |
| `tests/test_weekly_summary.py`, `tests/test_session_summary.py`, `tests/test_volume_progress.py`, `tests/test_fatigue.py`, `tests/test_routine_review.py` | PR 1 calculation and compatibility evidence | Hand-derived results plus existing route and golden coverage. |
| `tests/test_replace_exercise.py`, `tests/test_exports.py`, `tests/test_exercise_manager.py` | PR 2 extend | Mixed fixtures, raw field comparisons and catalog save round trips. |

**Effort** — L · **Owner** — Implementation lead after Gate 1 · **Depends on** — #965 layout support at inspected base `3f64bb5c`, #620 vocabulary decisions and the shipped historical fixture evidence in `artifacts/issue966/issues.md`.

**Sequence**

1. Define the vocabulary for coarse muscle groups, isolated-muscle tokens and equipment. Resolve approved aliases by trimming outer whitespace and case-folding only for lookup. Validate collisions between aliases and canonical entries within each domain. Keep raw text available alongside optional resolved identity and preferred display label. Use explicit entries for the issue's full alias table, e.g. ` obliques ` → External Obliques, `front-shoulders` → Front-Shoulder, `latissimus-dorsi` → Latissimus Dorsi, both Mid/Upper Back variants → Upper Back, and `kettlebell` → Kettlebells. Distinguish an unknown nonblank value from missing data. Keep `box`, ` box ` and `Box` individually selectable when present, using exact comparisons. Pin external spelling separately for each existing API or derived view.
2. Resolve picker options and predicates together. Keep Primary, Secondary and Tertiary scoped to the selected role, and intersect simultaneous filters. For example a tertiary Lower Back plus Kettlebells selection includes a row with tertiary `Erectors` and equipment `kettlebell`, and excludes rows matching only one of those conditions or matching Lower Back only in a different role. Verify the complete expected ID/name sets, including the fresh seed, representative historical and previously upgraded fixtures, and user edits. Match isolated selections against association rows as whole resolved tokens, including association-only entries. Keep explicit search grouping tables separate from calculation rollups and avoid substring matches that admit unrelated or unresolved labels. Pin the existing filters outside these vocabulary domains during PR 1.
3. Resolve identities before combining repeated roles, then use each consumer's existing weights, modes, rollup and rendered labels. For three sets with Chest in all roles, including mixed aliases, Weekly and Session Summary in Total mode and Basic planned volume each attribute 5.25 raw weighted sets to Chest at 1/0.5/0.25. The summaries attribute three in Direct Only and apply the existing effort and rep factors to their effective totals. Advanced planned volume uses its own isolated-token routing. Independently verify per-muscle fatigue against the sum of the existing role-weighted per-set scores, including the separate Unassigned bucket and intentional absence of certain landmarks. Check the three-primary-set example against a 12-set Basic Chest target and assert nine remaining for both spellings. Compare canonical and mixed fixtures and assert hand-derived results for each. Keep Routine Review's fingerprint and credit logic independent and run its existing fixtures.
4. Count equipment eligibility by original October exercise name before seed additions. Assert all 662 known original rows pass the advanced gym equipment predicate and the unresolved `box` row fails it. Exercise the eligibility gate independently of movement, ranking or prescription decisions. Use the original fixture reference and a scratch catalog built from the shipped source, with provenance for the seed and historical input.
5. Audit startup before accepting the zero-write evidence. `_initialize_base` runs normalizers, name trimming, metadata fixes and movement population on unmarked paths, and table initializers can backfill or rebuild. Remove startup label normalization from applicable paths and gate any remaining catalog-writing initialization by actual applicable schema/data upgrade work. Check marked and unmarked flows, fresh publication followed by a second process, and the seed-hash gate in `_apply_catalog`. An already-published seed must reach restart without an insert or refresh to either catalog table even if its version bookkeeping differs. Preserve the authorized upgrade transaction, backup, ID mapping and user-data invariants. Use stable full-row snapshots with text compared byte for byte and connection-wide SQL instrumentation spanning all app connections and transaction paths, including DML that matches no rows or assigns identical values. Check rebuild, replacement-table and trigger paths during the restart audit as well. Use separate child processes for initial startup and restart so the in-process initialization guard cannot hide writes.
6. In PR 2 inventory force, mechanic, utility and difficulty from rendered options through payload spelling, allowlist, predicates and exact result sets. Cover title/case variants, offered enum options with no selectable rows, combined filters and unavailable choices. Give each offered option a narrowing test or a user-visible availability explanation. For replacement, resolve candidate matching and exclusions before preserving existing ranking and exercise/selection identity contracts. For exports, inventory raw and derived fields across workbook, streaming and summary outputs. Verify raw field text, including whitespace, after serialization and produce derived groupings using the existing outward labels. Inspect transform and reorder helpers for raw-field rewriting.
7. Establish PR 2 save characterization on seed and synthetic fixtures before reusing any shared normalizer on writes. The present full-row upsert and unconditional association sync are the points to test. Distinguish omitted, supplied-unchanged, changed and intentionally cleared fields under the actual caller contract. Preserve unchanged values and independent association rows when saving an unrelated field. Keep existing intentional-edit and validation behavior and use one transaction when a deliberate change affects both tables. Exercise a rejected or interrupted save and recovery without partial association changes.
8. Each PR body lists its criteria, migration notes and test evidence, including counting-rule evidence in PR 1 before #794 consumes those values. Use a plain #966 reference in PR 1. Search the rendered body and source for all closing-keyword forms targeting #966, including case variants and qualified references. The final PR alone may use one closing reference once the full checklist is accounted for. If the PRs overlap in time, make PR 2's dependency explicit and evaluate its final diff and verification against its actual base. Open each approved delivery in draft, pass the required suites, review the final head and mark it ready. Stop without merging.

**State transitions**

| Start state → event | Writes to `exercises` | Writes to `exercise_isolated_muscles` | Observable result and coverage |
|---|---|---|---|
| Initialized catalog → picker, calculations, generator eligibility, replacement suggestions or export reads | Nothing | Nothing | Exact inputs survive. PR 1 snapshot and DML evidence covers its read entry points. PR 2 repeats for replacement/export. |
| Fresh empty runtime → initial seed publication | Shipped rows published by existing seed path | Shipped associations published with seed | Baseline after successful startup. Compare known labels, original and synthetic unknowns, and associations after reads and the following restart. |
| Historical or old-seed catalog → genuine upgrade | Existing layout conversion or approved seed additions and metadata backfills only. Existing labels and logical identities preserved. | Existing associations carried forward, with seed associations for new rows where applicable. | Compare mapped pre/post historic rows, raw labels, associations and linked IDs before establishing the restart baseline. Cover failure before commit and retry via existing upgrade protections. |
| Successfully initialized catalog → new-process restart with same seed and no user edits | Nothing | Nothing | Snapshot equality and zero attempted table writes in fresh, marked and unmarked initialized cases. Preserve unrelated startup behavior. |
| Open existing exercise → save unrelated field → reopen | Only intended field changes | Nothing | Verify exact mixed text, whitespace and association-only rows on seed and synthetic data. PR 2. |
| Existing exercise → deliberately edit a catalog label or isolated selection | Existing intentional-edit semantics for requested fields | Only association changes intended by the save contract | Compare before/after and verify edit and rollback behavior in PR 2. |
| Existing exercise → rejected or failed save → reopen or retry | No committed change on failure | No committed change on failure | Transaction recovery and preservation assertions in PR 2. |

**Expected gates** (for council confirmation)

- Gate 1 requires independent architecture, test strategy and product-risk review, documented dispositions and owner approval of the current Plan v2. Tell the owner each worker's model before dispatch. Verify #902 compatibility for the selected family and stop for the owner if the check has not passed.
- Use seeded scratch databases only, with explicit distinct `DB_FILE` and `HT_RUNTIME_DIR` under `artifacts/` for every runtime or suite entry point and inherited child process. Verify both resolved paths before launch and follow the repository's isolation rules for concurrent work.
- Run the targeted pytest modules above and the callers' route, upgrade, export and calculation goldens. Functional browser evidence should cover workout plan, exercise interactions, volume progress, summary pages and fatigue in PR 1, then replacement and the affected export/filter/save entry points in PR 2. Use the repository's live UI verification for visible behavior. Apply the visual gate if triggered by the final diff.
- Both PRs use `/verify-and-polish` for full pytest, Vitest and Chromium E2E, plus required CI checks, test inventory and type checks. Run code and unslop reviews on the final head after suites pass. Apply the architecture and product-risk code-time gates for the touched startup and calculation surfaces. Rerun applicable suites and final-head reviews after relevant changes. Capture the final head, test results, reviewer dispositions and issue-keyword audit before marking ready.

---

## Agent provenance

**Date** — 2026-12-19 · **Plan v1 writer** — fresh · **Matrix and Plan v2 writer** — resumed

| Role and work | Model | Agent ID |
|---|---|---|
| `product-manager` — Plan v1 | `gpt-6.2-sol` | `/root/plan_writer` |
| `product-manager` — matrix and Plan v2 | `gpt-6.2-sol` | `/root/plan_writer` |
| `architecture-reviewer` | `gpt-6.2-sol` | `/root/architecture` |
| `test-strategist` | `gpt-6.2-sol` | `/root/test_strategy` |
| `product-risk-reviewer` | `gpt-6.2-sol` | `/root/product_risk` |

## Reviewer findings

### architecture-reviewer
> **Architecture review of Plan v1 at `3f64bb5c`**
>
> - **Plan v1 §2, `routes/filters.py:115`, `:177`, `:201`, `:226` — The artifact list omits the picker route that owns Simple and Advanced expansion and a second SQL query.**
>   Risk — Updating `FilterPredicates` alone leaves combined selections on the route’s `LIKE` path, so adding a multi-value muscle selection can change how the same equipment or muscle filter is interpreted. The route also expands Simple keys before checking for a raw catalog value, which can prevent exact selection when a stored value shares a key.
>   Fix — List `routes/filters.py` and the picker template, define how existing public filter values and exact raw selections are distinguished, and route both query branches through the same validated matching logic in `utils/`.
>
> - **Plan v1 §5 and the restart transition, `utils/runtime_init.py:112`, `:120`, `utils/catalog_upgrade.py:221`, `:241`, `:258` — The plan requires a zero-write restart with differing bookkeeping but leaves the publication decision undefined.**
>   Risk — A missing or stale hash can send an already-initialized catalog through the insert and refresh loop. Skipping the loop whenever a hash is missing can strand installations that still need a genuine upgrade.
>   Fix — Specify what evidence identifies a completed seed publication or upgrade in each supported legacy and current layout, where that evidence is committed, and how a genuine upgrade remains retryable after failure.
>
> - **Plan v1 §5 and the upgrade transition, `utils/db_initializer.py:495`, `:555`, `:571`, `:668` — Name trimming is an identity rewrite and needs its own disposition.**
>   Risk — Gating the existing trim under genuine upgrade work still allows the exercise primary key and its child references to change, contrary to the identity preservation requirement.
>   Fix — Explicitly exclude the wholesale name trim from the #966 startup changes and require exact preservation of legacy exercise names and references through genuine upgrades.
>
> - **Plan v1 §7, `utils/exercise_manager.py:148`, `:184`, `:216`, `utils/database.py:326`, `:351`, `:406`, `:426` — The catalog save entry point and transaction boundary are underspecified.**
>   Risk — The inspected checkout has no production caller of `save_exercise` outside its utility definition and compatibility alias. The workout-plan edit route writes selection data. A browser round trip through that route would miss the catalog save, and the current statement-level commits can leave an upsert or association delete committed after a later failure.
>   Fix — Name the catalog utility and its compatibility alias as the save boundary for PR 2, verify the catalog round trip there, and specify a single `DatabaseHandler` transaction covering stored-value comparison, the row write and any association changes.
>
> - **Plan v1 artifacts and expected gates, `.claude/rules/routes.md:6` — The required route behavior documentation is missing.**
>   Risk — The documented picker and any affected replacement or export outcomes can diverge from the delivered behavior.
>   Fix — Include the affected rows of `docs/product/APP_FLOW.md` in each PR that changes a documented route outcome.
>
> **Needs revision**
>
### test-strategist
> ## Required gates
>
> - Both PRs require `/verify-and-polish`, including `/verify-suite` in order, required CI checks, and `code-reviewer` and `unslop-reviewer` on the final head after suites pass. PR 1 also requires `product-risk-reviewer` for summary and fatigue changes. Changes to `utils/db_initializer.py` require full pytest, a manual backup/restore smoke and `architecture-reviewer`. Preserve Gate 1 approval before implementation.
> - PR 1 Chromium targets are `e2e/workout-plan.spec.ts`, `e2e/exercise-interactions.spec.ts`, `e2e/superset-edge-cases.spec.ts`, `e2e/summary-pages.spec.ts`, `e2e/volume-progress.spec.ts` and `e2e/fatigue.spec.ts`. PR 2 adds `e2e/replace-exercise-errors.spec.ts` and reruns affected workout-plan, exercise-interaction, filter and summary download flows. Interactive JS changes require manual smoke and Vitest. Apply `e2e/visual.spec.ts` when the final diff triggers the visual gate.
> - Regenerate the test inventory for applicable case changes. Demonstrate the intended assertion failure for new or strengthened tests before confirming the fix. The historical `e2e/program-backup.spec.ts` DB-pollution flake is relevant to the full gate. Use isolated scratch paths and avoid unapproved baseline changes.
>
> ## Existing coverage
>
> - Picker values, predicates and registry are covered by `tests/test_filter_values.py`, `tests/test_filter_predicates.py` and `tests/test_filter_registry.py`. Include `tests/test_workout_plan_routes.py` and `tests/test_app_factory.py` for route contracts and registration.
> - The planned taxonomy, generator, calculation and Routine Review modules have existing pytest targets. Include `tests/test_weekly_summary_routes.py`, `tests/test_weekly_summary_golden.py`, `tests/test_session_summary_routes.py`, `tests/test_fatigue_routes.py` and `tests/test_fatigue_golden.py` for caller and output compatibility.
> - Startup coverage includes `tests/test_historical_startup_upgrade.py::test_each_historical_layout_upgrades_and_restarts`, `tests/test_catalog_upgrade.py`, `tests/test_runtime_init.py`, `tests/test_schema_registry.py`, `tests/test_catalog_seed_bootstrap.py` and `tests/test_upgrade_guard.py`.
> - PR 2 has replacement, save and export coverage in `tests/test_replace_exercise.py`, `tests/test_exercise_manager.py` and `tests/test_exports.py`. Include `tests/test_export_weekly_summary_sheet.py` and `tests/test_export_blank_rep_bounds_contract.py`.
>
> ## Coverage gaps
>
> - Add `tests/test_exercise_labels.py` for the approved alias table, domain collisions and exact unresolved values. Extend taxonomy, picker route and browser tests for role-scoped intersections, association-only matches and byte-exact unknown option values through render, submission and response. Pin public spellings and IDs at each changed boundary.
> - Extend each calculation target with canonical and mixed-spelling fixtures and independently hand-derived expectations, including repeated roles, Direct Only versus Total, rep and effort factors, advanced isolated routing and fatigue Unassigned behavior. Use a verified October database blob for the 662-original-row generator assertion. The ordinary seed fixture copies the current seed, and the layout fixture alone cannot prove historical row eligibility.
> - Extend `tests/test_historical_startup_upgrade.py` with separate-process fresh, marked, unmarked and stale-bookkeeping restart cases. Pair full-row byte comparisons with connection-wide attempted-write evidence for both tables. Demonstrate that the write detector catches same-value and zero-match DML and covers rebuild and trigger paths.
> - In PR 2, add exact result sets or availability assertions for every offered force, mechanic, utility and difficulty value. Read the serialized workbook and streaming output to assert raw text and separately check derived grouping. Exercise `save_exercise` with omitted, unchanged, explicit edit and clear payloads on seeded and synthetic rows, including association-only rows and interruption with rollback. At the reviewed checkout `save_exercise` has a Python entry point and test callers. Coverage should use that entry point unless a production UI caller is identified.
>
> ## Conftest / fixture work
>
> No blueprint or table registration change is planned. Keep existing per-test isolation, use verified scratch `DB_FILE` and `HT_RUNTIME_DIR` for runtime and child processes, and ensure browser fixture seeding and Flask launch use the same isolated DB. Document the historical blob and seed provenance.
>
> ## Verdict
>
> **Full gate required.** Plan v2 should name the missing gate and test paths, specify the historical data source and zero-write oracle, and anchor the save tests to the existing Python entry point. Review performed against `3f64bb5c` by file inspection.
>
### product-risk-reviewer
> **Plan v1, sequence 3 — Pin summary frequency and logged-session attribution alongside totals.**
> Invariant at risk: CLAUDE.md §1, preservation of Analyze behavior. Weekly frequency uses the unrounded effective contribution by muscle and routine. Session Summary uses resolved muscle membership to attribute log dates to the selected exercise’s routine.
> Risk: Correct Raw sets and Effective sets can coexist with incorrect frequency or missing logged sessions if a downstream lookup still uses the original spelling.
> Fix: Extend the named summary tests with a worked mixed-case repeated-role example. One set at RIR 2 and 8–10 reps with primary `Chest` and secondary `chest` currently yields separate effective contributions of 0.85 and 0.425, each below the weekly frequency threshold. After resolution, the same routine contributes 1.275 to Chest and counts once. Assert that Session Summary also attributes the linked log date once to Chest under that routine. [Weekly aggregation](../../utils/weekly_summary.py#L151) · [Frequency threshold](../../utils/weekly_summary.py#L184) · [Session date attribution](../../utils/session_summary.py#L199) · [Existing frequency test](../../tests/test_weekly_summary.py#L284)
>
> **Plan v1, sequence 3 — Specify worked expectations for Advanced volume and per-muscle fatigue.**
> Invariant at risk: CLAUDE.md §1 and Section 0 criterion 3, preservation of each consumer’s counting rules. Advanced volume routes primary credit through compatible isolated targets and routes secondary and tertiary credit through coarse representatives. Fatigue independently accumulates role scores and keeps Unassigned separate.
> Risk: The 5.25 Basic example would still pass if Advanced incorrectly sent all repeated-role credit through the primary isolated target, or if fatigue dropped secondary and tertiary credit after aliases converged.
> Fix: Add before-and-after expectations in the named volume progress and fatigue tests. For three sets with primary `Chest`, secondary `chest`, tertiary `CHEST`, and an upper-pectoralis isolated target, Advanced should retain 3 upper-pectoralis sets and add 2.25 mid-lower-pectoralis sets when aliases resolve. Fatigue should converge the separate role contributions into a Chest bucket of 5.25 times the fixture’s per-set fatigue score while retaining the Unassigned behavior. [Advanced routing](../../utils/volume_progress.py#L323) · [Coarse representatives](../../utils/volume_taxonomy.py#L133) · [Fatigue accumulation](../../utils/_fatigue/per_muscle.py#L171)
>
> **Needs revision**

### Plan v2 recheck

Reviewed revision SHA-256 `2E0ADDEE57EFB749E603347A7738106857C0FACF44FACC561F487E5EF810D184`. The reviewers and model are recorded above. Product-risk passed this revision.

#### architecture-reviewer

> **Plan v2 §4 and the same-seed restart transition, `utils/exercise_manager.py:196`, `utils/catalog_upgrade.py:241` — An absent seed row is ambiguous when the recorded hash is missing or stale.**
> Risk — A previously initialized catalog can lack a seed exercise because it was intentionally removed. Plan v2 allows the additive upgrade policy to reinsert that exercise and its associations on a same-seed restart, violating the zero-write condition. Its missing/stale hash test covers only catalogs with no applicable row differences.
> Fix — Require positive evidence of a genuine upgrade before catalog writes, and add a same-seed restart case with an intentionally absent seed row and missing or stale bookkeeping. If legacy installations lack evidence to distinguish those states, obtain the owner’s decision on that ambiguity before Gate 1.

#### test-strategist

> **Blocking finding:** The same-seed restart test covers stale or missing bookkeeping only when no applicable deltas exist. The startup sequence allows additive writes or catalog-owned corrections when publication cannot be proved. Gate 0 requires zero catalog writes on same-seed restart, including for previously initialized catalogs with existing user edits. Add a fixture for prior publication with stale or missing bookkeeping and user-edited rows and associations. Assert byte equality and zero attempted writes alongside a genuine changed-seed case that remains upgradeable. If supported catalog edits cannot produce an apparent delta, document and test that invariant.

### Blocking correction recheck

Reviewed revision SHA-256 `A3F461A8A0D0DE212AC13235D1B13986D4D4B973C918EB483BA7863374069163`. The same reviewers and model ran. Test strategy and product risk passed this revision.

#### architecture-reviewer

> **Plan v2 §4, `utils/catalog_upgrade.py:80–88` — The existing receipt cannot establish that a known older seed was applied to this installation.**
> Risk — `catalog_version` contains an ID, version, content hash, and timestamp. A stale or copied record containing a valid older seed hash can have the same observable values as a genuine receipt. The plan requires genuine receipts to authorize catalog writes and copied receipts to prevent them, while naming no evidence that distinguishes those cases. Treating a recognized hash as sufficient can restore intentionally removed exercises on a same-seed restart.
> Fix — Define a durable source that distinguishes those histories and test both cases with the same known older hash. If that evidence is unavailable, specify conservative behavior for indistinguishable histories and obtain owner approval of that tradeoff at Gate 1.

## Response matrix

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| Picker route duplicates matching and leaves raw selection ambiguous | architecture-reviewer | Accept | Unify query paths and add an explicit raw selector alongside legacy strings. |
| Seed publication and hash recovery are underspecified | architecture-reviewer | Accept | Define observed completion, metadata repair and genuine upgrade decisions with transactional evidence. |
| Startup name trimming rewrites identity | architecture-reviewer | Accept | Preserve exact legacy names and references and test name trimming only as explicit maintenance. |
| Catalog save has a distinct entry point and commit risk | architecture-reviewer | Accept | Test the Python entry point and alias and commit the complete change once. |
| Route documentation omitted | architecture-reviewer | Accept | Update affected APP_FLOW rows per PR. |
| Suites and required reviewers | test-strategist | Accept | Run ordered suites, CI, startup backup/restore smoke and final-head reviews per touched surface. |
| Browser and JS scope | test-strategist | Accept | Pin targeted Chromium specs, Vitest and interactive verification. |
| Inventory, test sensitivity and full-suite flake | test-strategist | Accept | Regenerate inventory when applicable, prove regressions fail, and document isolated flake evidence. |
| Existing picker coverage | test-strategist | Accept | Include predicate, value, registry, route and app factory tests. |
| Existing calculation coverage | test-strategist | Accept | Add route and golden targets to the unit targets in v1. |
| Existing startup coverage | test-strategist | Accept | Run the historical, fresh publication, initialization, schema and guard suites. |
| Existing PR 2 coverage | test-strategist | Accept | Run replacement, save, export, weekly sheet and blank-rep-bound suites. |
| Picker and vocabulary gaps | test-strategist | Accept | Add dedicated vocabulary tests and exercise real picker transport, intersections and public contracts. |
| Calculation gaps and verified historical eligibility source | test-strategist | Accept | Add worked oracles for each consumer and pin the historical projection's provenance. |
| Restart cases and DML detector | test-strategist | Accept | Run separate processes and prove zero attempted writes with calibrated SQL instrumentation. |
| Inventory, serialized export and save gaps | test-strategist | Accept | Assert each option, serialized raw fields and Python save transaction scenarios. |
| Fixture isolation and provenance | test-strategist | Accept | Pin both blobs and propagate scratch paths through fixture and browser processes. |
| Summary frequency and log attribution | product-risk-reviewer | Accept | Assert unrounded frequency, one logged date and isolated-stat membership. |
| Advanced volume and fatigue credit | product-risk-reviewer | Accept | Assert distinct Advanced targets and all three weighted fatigue contributions. |
| Ambiguous seed absence on restart can reinsert intentionally deleted data | architecture-reviewer | Accept | Require positive upgrade evidence and defer ambiguous refresh without catalog writes or an applied receipt. Include the policy cost in Gate 1. |
| Stale or missing tracking with actual user edits and deletions is untested | test-strategist | Accept | Test both tracking cases with absent and edited rows and associations, and separately prove a verified changed seed still upgrades. |
| Valid older records are indistinguishable by installation history | architecture-reviewer | Accept | Propose a deterministic trust rule for the existing record with an explicit owner decision at Gate 1. Test identical observable records. |

## Plan v2

**Goal and scope** — Deliver Section 0 through two PRs. PR 1 closes criteria 1–6 before releasing #965, with counting evidence before #794 uses the totals. PR 2 closes criteria 7–8 against PR 1. Retain Plan v1's module boundaries, public contracts and exclusions. Effort L. Implementation starts with the lead after Gate 1.

**Artifacts** — Retain the v1 paths. Add or explicitly cover the following.

| Path | Change |
|---|---|
| `routes/filters.py`, `templates/workout_plan.html`, `static/js/modules/filters.js`, `static/js/modules/workout-plan-page.js`, `static/js/modules/filter-view-mode.js` | PR 1 picker options, mode transitions and request plumbing through one matcher in `utils/filter_predicates.py`. PR 2 inventory. |
| `docs/product/APP_FLOW.md` | Each PR updates affected documented route outcomes. |
| `tests/test_exercise_labels.py`, `tests/test_priority0_filters.py`, `tests/test_historical_startup_upgrade.py` | Vocabulary and compatibility, maintenance boundaries, and end-to-end upgrade/restart evidence. |
| `tests/fixtures/` | Add a sanitized checked-in October exercise name/equipment projection and provenance. |

**Sequence**

1. **PR 1, vocabulary and picker.** Implement v1's three domain vocabularies and pure lookup. Preserve existing scalar string input and one selection per field. Search groups stay explicit, including active Glutes search membership versus the Glutes credit rollup. Add a distinct raw option representation, e.g. an object with `kind: "raw"` and `value` holding the exact stored string, validated per field. Use parameterized exact comparisons for raw choices and one matcher for scalar predicates and expanded groups. OR only the alternatives of an expanded group and AND across fields. Respect the selected role and association-table membership. Preserve raw text through render and submission, public response fields, and IDs. On mode switch preserve synthetic active groups and exact unknown options through the existing dropdown rebuild, including collisions with Simple keys. Refetch only when the effective selection changes and discard late results that no longer match the active selection. Verify mode switch, switch-back and clearing filters with exact exercise sets.
2. **PR 1, calculations.** Distinguish search groups from consumer credit maps. Keep v1's three-set hand calculations, RIR/rep factors, raw/effective and direct/total modes, and Routine Review fixtures. With one set at RIR 2 and 8–10 reps, primary `Chest` and secondary `chest` yield one Chest contribution of 1.275 from 0.85 and 0.425 and count once in weekly routine frequency. Attribute the linked session date once to Chest for that routine. Assert weekly isolated stats with overlapping role membership and duplicate aliases or association rows, retaining the existing per-target attribution and avoiding duplicate credit for one selection and target. With three sets and an upper-pectoralis primary isolated target, check Advanced receives 3 upper-pectoralis and 2.25 mid-lower-pectoralis sets when repeated Chest roles resolve. Check fatigue receives 5.25 times the fixture per-set score in Chest, with Unassigned separate. Compare canonical and mixed fixtures and verify before/after expectations independently.
3. **PR 1, eligibility.** The original source is the October catalog Git blob `da6e4b718073824abeae26e479aa6a2ce3d11524` from `a578b8cc`. The current comparison seed is blob `e4acb137b1b2335edb3fa14c8edc7615632eddb8` at `3f64bb5c`. Generate and review a deterministic projection containing only original exercise names and raw equipment, with its source, extraction method, row count and digest recorded. Use that checked-in projection for repeatable tests without Git history or historical user data. Assert the 662 qualifying original names and the unresolved `box` exercise at the actual advanced gym equipment boundary. Do not count seed additions.
4. **PR 1, startup.** Audit `utils/catalog_seed.py` and the v1 startup paths. Preserve byte-identical exclusive publication and record the applied hash in the existing `catalog_version` table during post-copy runtime initialization after the schema registry ensures it. A structurally valid matching hash of the validated packaged seed takes the no-write path. Verified supported conversion can authorize writes under the existing backup and conversion guarantees. For an ordinary changed-seed upgrade, the proposed Gate 1 policy trusts the application's structurally valid `catalog_version` record under the assumption that its version bookkeeping has not been externally replaced. Recognize the prior version and hash against known shipped seed identities derived by running the existing catalog content-hash routine on verified shipped seeds. Validate the packaged successor and compute its identity with the same routine, requiring a recognized successor relationship to the prior seed. Controlled fixtures use explicit prior and successor seeds and identities computed by that routine. This uses the existing schema and gives identical observable records and seed inputs identical behavior. Keep the additive and catalog-owned correction policy for authorized normal upgrades and limit protected refreshes to newly introduced metadata. Commit the applied hash with genuine upgrade changes and retain the prior record on rollback to enable retry. Preserve exact names, associations, references and user-owned fields. With no applicable deltas on a complete verified layout, recover bookkeeping alone. With apparent deltas and unrecognized, invalid or absent history, leave both catalog tables and the applied record untouched and report the deferred refresh. Remove routine startup label normalization and wholesale name trimming. Test explicit maintenance separately in `test_priority0_filters.py`, retaining its collision and cascade guarantees.

   **Gate 1 decision proposed for explicit owner confirmation.** Accept the existing valid prior record as authoritative under the no-external-edits assumption above. External replacement of bookkeeping by a valid prior record is indistinguishable from a genuine older record and may re-add missing exercises and their associations. This case falls outside ordinary same-seed restarts with no external edits. Complete installations with unverified history and apparent deltas may defer real additions and catalog-owned corrections.
5. **PR 2, consumers and saves.** Inventory each offered force, mechanic, utility and difficulty value through rendering and matching. Assert exact narrowing or explain unavailability for each option. Use the vocabulary in replacement candidate matching and in derived export groupings while preserving ranking, identity and all existing raw fields. Read the serialized workbook and streaming outputs and compare raw whitespace and derived labels separately. Characterize `ExerciseManager.save_exercise` and its `save_exercise` module alias directly. The workout-plan edit route saves selections. Before changing save behavior, test omitted, unchanged, changed and explicitly cleared fields on seeded and synthetic inputs with exact unknowns and association-only data. Compare persisted values, write only intended changes, and synchronize associations only when the existing input indicates a deliberate isolated selection change. Use one `DatabaseHandler` transaction around the read, exercises write and association writes with statement auto-commits disabled. Inject failure between writes and assert rollback and successful retry.
6. **Delivery.** For each PR, record criteria, migration notes, tests, CI and final-head reviewer dispositions. Verify the submitted PR body for stray close/fix/resolve keyword variants against #966, including qualified references. PR 1 uses a plain issue reference. Only PR 2 may carry a closing reference after the last acceptance item is covered. Open PR 1 in draft, run suites, obtain the required reviews on the final head, mark it ready and stop for the owner handoff. Resume PR 2 against the approved PR 1 base when directed, with its own draft, suites, final-head reviews and ready handoff. Never merge.

**Save compatibility** — Preserve the existing November catalog triggers in `tests/fixtures/historical_schemas.py` and keep the trigger-preservation assertion in `tests/test_historical_startup_upgrade.py`. For unrelated saves, omit unchanged muscle columns entirely from the UPDATE assignments so an `UPDATE OF` trigger cannot normalize any untouched roles. Add a PR 2 case with those triggers installed and mixed stored text. Check the stored row and association values after saving through the Python entry point.

**State transitions**

| Start → event | Writes to `exercises` | Writes to `exercise_isolated_muscles` | Evidence |
|---|---|---|---|
| Initialized → catalog read or picker mode change | Nothing | Nothing | Exact results and stale-response rejection. Full-row snapshot plus attempted-write checks on application read paths. |
| Empty → genuine first publication | Publish shipped rows | Publish shipped associations | Capture the applied content identity and baseline after publication. |
| Legacy or changed seed → genuine upgrade | Supported conversion, additive inserts and existing catalog-owned corrections on normal paths. Protected paths refresh only newly introduced metadata. Existing identities and user-owned fields are preserved. | Carry forward original associations and add associations for new seed rows | Historical before/after mapping, normal and protected paths, and commit/rollback/retry checks. |
| Initialized fresh, marked or unmarked → same-seed restart | Nothing | Nothing | Verify the completed hash path and intact missing/stale bookkeeping repair with no applicable deltas. Use separate processes, identical full-row snapshots and zero attempted catalog writes. |
| Complete previously initialized catalog with apparent deltas and missing, invalid or unrecognized tracking → restart | Nothing | Nothing | Exercise missing and stale unrecognized tracking with a deliberately removed seed exercise and its associations plus a surviving exercise with edited text and associations. Assert byte equality, zero attempted writes, no new applied-seed record and deferred-refresh reporting. |
| Existing exercise → unrelated save → reopen | Intended edited field only | Nothing | Seeded and synthetic round trips through Python API. |
| Existing exercise → deliberate label/association edit or clear | Intended fields only | Intended association deltas only | Field and association comparisons plus omission and explicit-clear coverage. |
| Existing exercise → save fails → reopen and retry | No committed change on failure | No committed change on failure | Injected failure after first write, followed by retry. |

**Expected gates**

- PR 1 adds `test_filter_values.py`, `test_filter_predicates.py`, `test_filter_registry.py`, `test_workout_plan_routes.py`, `test_app_factory.py`, `test_weekly_summary_routes.py`, `test_weekly_summary_golden.py`, `test_session_summary_routes.py`, `test_fatigue_routes.py`, `test_fatigue_golden.py`, `test_runtime_init.py`, `test_schema_registry.py`, `test_catalog_seed_bootstrap.py` and `test_upgrade_guard.py` to the v1 unit targets and v2 artifacts. Extend `test_each_historical_layout_upgrades_and_restarts`; use row snapshots and connection-wide attempted-write instrumentation sensitive to same-value and zero-match statements, trigger writes and table rebuilds. Calibrate the detector against all those cases.
- PR 2 adds `test_export_weekly_summary_sheet.py` and `test_export_blank_rep_bounds_contract.py` to the v1 replacement, exercise manager and export targets. Include the affected filter suites.
- PR 1 Chromium targets `workout-plan.spec.ts`, `exercise-interactions.spec.ts`, `superset-edge-cases.spec.ts`, `summary-pages.spec.ts`, `volume-progress.spec.ts` and `fatigue.spec.ts`. PR 2 adds `replace-exercise-errors.spec.ts` and reruns affected workout-plan, exercise-interaction, filter and summary download flows. Run manual UI verification and Vitest for interactive JS, use the visual gate when triggered, and include manual scratch backup/restore smoke for initializer changes.
- Both PRs use `/verify-and-polish` in suite order (full pytest, Vitest, Chromium E2E), required CI checks, inventory and type checks. Confirm regression tests fail as intended before validating fixes. Regenerate the inventory for applicable changes. Use the documented isolated check and failure reporting if the program-backup flake recurs. No unapproved baseline changes. Run `code-reviewer` and `unslop-reviewer` after passing suites on each final head, plus `architecture-reviewer` for startup changes and `product-risk-reviewer` for PR 1 calculations. Rerun suites and final-head review checks after relevant changes.
- Keep every app, test and browser process on verified scratch `DB_FILE` and `HT_RUNTIME_DIR` paths. Set Playwright `PW_DB_PATH` to the same scratch DB as `DB_FILE` for seeding and app launch, including subprocesses. Announce each worker's model before dispatch and require #902 compatibility for Sol or Terra.

The startup suite must prove a recognized different-seed upgrade, including normal seed additions and catalog-owned corrections, rollback, retry and a subsequent untouched same-seed restart. Reuse the established atomic publication test in `tests/test_historical_startup_upgrade.py`. Add paired fixtures with identical observable catalog contents, seed inputs and valid prior records, one from a genuine earlier publication and one with an externally replaced record. Assert the same upgrade decision and resulting rows for both, including re-addition of the same absent row and associations. Separately exercise unrecognized and invalid records, which must defer with apparent deltas.

## Sign-off

- [x] Gate 0 complete.
- [x] Every finding has a disposition.
- [x] Agent provenance recorded for the initial council and writer work.
- [x] All three council reviewers have independently checked the current Plan v2.
- [x] Owner approved the current Plan v2 (Gate 1) on 2026-12-19, including the catalog version trust and deferral policy.
- [x] Ready to implement PR 1 only, subject to the conditions below. PR 2 requires separate owner authorization.

Reviewed and approved Plan v2 SHA-256 before this sign-off was recorded:
`135B4BDEEBC01C096C8685E545CF5409525E04783B1BA4E6CF9E20E76970091E`.

Owner's conditions for PR 1:

1. The known shipped seed identities must include every committed revision of `data/catalog.seed.db` (currently `a3121bfd` and `71eaaeaf`), with a test that pins them.
2. A deferred refresh must log one WARNING to `app.log` naming the reason. State in the PR how the owner would notice it.
3. Confirm whether restoring a backup through `/api/backups` can write an older `catalog_version` record. If it can, stop and inform the owner before implementing step 4.
4. PR 1's migration notes must state that startup no longer normalizes labels or trims exercise names.
