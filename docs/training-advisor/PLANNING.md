# Plan Review — Routine Review on Workout Plan (#871)

*Implements `docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md`. Section 0 authored via `/requirements` on 2026-12-07 against `main` at `37ae8388`; the #865 assumption was rechecked against `ecf81340`. Revised the same day, before sign-off, to close four ambiguities found in review: which sets count, how uncertainty is shown, how the mapping pass bar is scored, and what happens when a routine or the plan empties. **Gate 0 was approved by the owner on 2026-12-07.** The owner's decisions are recorded under "Open questions", and criteria 36–37 were added from them.*

*Issue: [#871](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/871), the first release on the Training Advisor roadmap in [#794](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/794). Planning size: **Large** — a new endpoint and a new calculation — so it needs Gate 0 and a council-reviewed Gate 1 ([plan-stage routing](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/90c11e67c44e72062d83b022f1d641f5442a92c5/docs/ai_workflow/QUALITY_GATE.md#plan-stage-routing)).*

---

## Section 0 — Requirements Brief

**Raw request** (verbatim)
> Post the proposed status table at the top of #794, open a linked child issue for the read-only routine review, then run /requirements on the child. Keep the table marked proposed and stop after drafting Section 0 for my Gate 0 sign-off.
> - Use four Weighted Pull Ups sets and a Basic biceps target of 3 for the UI test. The drawer shows 3 / 3 and Routine Review shows 2 biceps credits. Assert 3.75 only in the separate API fixture.
> - Keep my training plan local. Use synthetic fixtures in public CI and report only aggregate unresolved row and set counts from my plan.
> - List @AvihaiShai as the proposed independent mapping judge, pending my confirmation at Gate 0. Freeze the expected exercise roles before tuning the mappings. If I author the mappings, name a different judge.
> - Include the release checks in the child issue. Extend the existing required Playwright specs, require zero axe violations with the disclosure open in both themes, and run the separate desktop contract. After #848, run the affected Plan captures on Windows and Linux and get my visual sign-off. Regenerate the test inventory, check the zero-diagnostic Pyright baseline, and prove a named staple resolves in the frozen app if the mapping ships as a data file.
> Keep the refresh criterion explicit. A saved set edit, swap, or execution-style change must update an open review. A delayed response for routine A must never replace the result for routine B.

The child issue the request refers to is #871. Its body is the detailed statement of scope, and this brief turns it into testable criteria.

**Problem**

A trainee editing a routine on Workout Plan cannot see where its prescribed sets go.

- On Workout Plan, per-muscle planned sets appear only in Volume targets, and only when a Volume Splitter plan is active (`get_volume_progress()` returns no rows otherwise).
- Those numbers come straight from the catalog's muscle columns, which misplace some common exercises. In the shipped seed, `Lateral Raise` has the broad primary `Shoulders`, which is rolled up to the front delt, and `Dumbbell Bench Wrist Curl` has `Chest` as its primary.
- When the app cannot place a set, nothing says so. The trainee cannot tell a muscle that gets no work from a muscle the app could not assess.

The missing outcome: for one routine, the trainee can see how many sets it prescribes, how those sets are credited to each muscle and from which exercises, and which sets the app could not credit and why. The review describes the routine. It does not judge whether the routine is enough.

**Acceptance criteria**

*Which sets count*

1. Given a routine with three Bench Press sets and two sets of a standard exercise that has no reviewed mapping, when the trainee opens **Review this routine** on that routine's tab, then the headline shows 5 prescribed sets, with 3 chest credits and 1.5 triceps credits attributed to Bench Press, and the line "2 sets not counted toward muscle credits — exercise mapping unavailable."
2. Given that routine plus one mobility drill and one EMOM row, when the review shows it, then the headline still shows 5 prescribed sets. The mobility drill is listed separately as excluded and the EMOM row separately as an unsupported format, each with the sets or rounds it prescribes, and neither earns credit.
3. Given a plan row with no stored execution style (a row older than that column), when it is counted, then it is treated as standard, as the rest of the app treats it.
4. Given an exercise the catalog labels Mobility/Recovery, when no reviewed exception exists, then it is excluded. Given a reviewed exception, then the exception wins in either direction: a strength exercise the catalog mislabels is counted, and a stretch the catalog labels Strength is excluded. In the shipped seed, `Band Hip Thrust` is labelled Mobility/Recovery and `Bodyweight Butterfly Stretch` is labelled Strength.
5. Given a standard exercise that is changed to EMOM and saved, when the review is open, then its sets leave the headline, its former credits disappear, and the row is listed as an unsupported format.
6. Given an exercise that lists the same muscle in more than one role, when it is credited, then the strongest reviewed role counts once per set, and each physical set counts once however many muscles are tagged.

*What uncertainty looks like*

7. Given an exercise whose direct role is reviewed and whose helper role is not, when the review shows it, then the known credits stay visible and the helper muscle's total is shown as a lower bound (for example "at least 2"). No other muscle's total is marked.
8. Given an exercise with no reviewed mapping at all, when the review shows it, then the review as a whole is marked incomplete in its summary, and that exercise's sets are named as not counted, as in criterion 1.
9. Given a muscle with a reviewed zero on an exercise, when the trainee opens that exercise's detail, then the zero is stated there in words. It reads differently from an unknown role, never by colour alone, and it makes no total a lower bound and no review incomplete.

*Two counting methods on one page*

10. Given four Weighted Pull Ups sets and an active Basic biceps target of 3, when the trainee looks at Volume targets and at the review, then Volume targets shows 3 / 3, the review shows 2 biceps credits, and the review carries this line: "Routine review gives full credit for direct work and half credit for indirect work. Volume targets uses a different counting method, so the totals can differ."
11. Given three Barbell Curl sets plus one Weighted Pull Ups set, when both endpoints are read in an API test, then `/api/volume_progress` reports 3.75 planned biceps sets and the new endpoint reports 3.5 biceps credits. This pair is asserted in the API tests only, because the drawer rounds 3.75 to one decimal.

*Scope and empty states*

12. Given routines A and B, when the trainee switches tabs, then the review's scope changes immediately to the selected routine. On **All**, the scope is labelled "All routines, once each" and counts each routine once, including a gym plan and its home alternative.
13. Given no active Volume Splitter plan, when the trainee opens the review, then it works.
14. Given an open review on routine A, when A's last exercise is removed and the page returns to All (existing behaviour, pinned in `e2e/workout-plan.spec.ts`), then the review stays open and shows "All routines, once each" for the remaining routines.
15. Given an open review, when the whole plan is cleared, then the review shows an empty state and not an error.

*Refresh and failure*

16. Given an open review, when a set edit, a swap, an execution-style change, an add, a remove or a clear is saved, then the review updates without a page reload.
17. Given a request for routine A that has not returned, when the trainee switches to routine B, then A's delayed response never replaces B's result.
18. Given an open review of routine A with a request in flight, when a newer edit to A is saved, then the earlier response never replaces the result that includes the newer edit.
19. Given a closed review, when the plan changes, then no request is needed until the review is opened.
20. Given an open review, when its request fails, then it shows "Review unavailable · Retry", keeps focus, and the plan can still be edited.

*What must not change*

21. Given any number of reads of the new endpoint, when the database is compared before and after, then the plan, log, targets and settings are logically identical.
22. Given the existing test suites, when this feature is added, then Volume targets progress, effective sets, and the Weekly Summary and Session Summary goldens are unchanged.

*Mappings*

23. Given the eight staples (Barbell Row, Bench Press, Cable Fly, Dumbbell Press, Face Pull, Incline Dumbbell Press, Lateral Raise, Overhead Press), when the mappings are evaluated, then each resolves through an exact reviewed entry and matches the judge's expected roles completely. The synthetic cases in criteria 1, 10 and 11 give exactly their stated results.
24. Given 32 further distinct exercises, none of them a staple, drawn from generated gym and home plans and spread across movement patterns by a selection rule that is recorded with the list, when the judge labels them, then each label names the Basic muscles with a direct role and those with an indirect role, and every other Basic muscle is an expected zero. The list and its labels are frozen before any mapping is tuned. A label changes afterwards only by the owner's recorded decision, never to fit a result.
25. Given the frozen labels, when the mappings are first evaluated, then that first run is scored and reported as it ran. For each exercise–muscle pair, an answer that differs from the label is an **error**: credit where the label expects zero, an explicit zero where the label expects credit, or direct in place of indirect and the reverse. An unknown is a **withheld judgment** and not an error.
26. Given the release candidate, when it is scored, then there are zero errors across the eight staples, the synthetic cases and the 32 judged exercises. Beside that result the report gives how many of the 32 were answered completely, partly and not at all, and it keeps the first-run numbers. A family that produced an error is narrowed or replaced by exact entries.
27. Given generated gym and home plans, when the mappings are evaluated, then the report gives unresolved appearances and affected sets. A plan row with at least one unknown role is one unresolved appearance, and all of its prescribed sets are affected sets: a four-set row with two unknown helpers is one appearance and four sets. This figure is reported and carries no pass bar.
28. Given an exercise whose catalog fields were edited after review, or an exercise the trainee created, when it matches no reviewed entry, then it is unknown and is never credited by a nearby rule.

*Test data and privacy*

29. Given the public repository, when tests and fixtures are committed, then they are synthetic. The owner's plan is checked locally. Decisions about individual exercises on it stay local, and only aggregate counts of unresolved rows and affected sets, counted as in criterion 27, are reported.

*Release checks*

30. Given the new browser tests, when they are added, then they extend the existing required Playwright specs and no spec file is added (the required list is pinned at 25).
31. Given the review open, when the accessibility scan runs in the light and dark themes, then it reports zero axe violations, and the review is fully usable by keyboard.
32. Given the change, when the gates run, then `e2e/workout-plan-desktop-contract.spec.ts` is run explicitly, and the table-region overflow checks from #848 pass at 1920 and 2560 px with the review open.
33. Given the affected Plan visual captures, when they are run on Windows and Linux, then the differences are reviewed by eye, only intentional changes are updated, and the owner gives visual sign-off.
34. Given the change, when it is ready, then the test inventory is regenerated and no Pyright diagnostic is added to the zero-diagnostic baseline.
35. Given a mapping that ships as a data file, when the app is frozen, then the file is included by the PyInstaller spec, the packaging contract test and the packaged smoke check, and a named staple is shown to resolve in the frozen app.

*Added at Gate 0 from the owner's decisions*

36. Given a review that was open, when the page is reloaded, then the review starts collapsed. No open state is stored.
37. Given the interface pull request, when it is ready to ship, then every unresolved standard exercise on the owner's plan has been either fixed or explicitly accepted by the owner. Those decisions stay local, and only the aggregate counts in criterion 29 are published.

**Calculation surface**

- **Existing functions changed: none.** `utils.volume_progress.get_volume_progress()`, `utils.effective_sets.calculate_effective_sets()` and the Weekly and Session Summary calculations keep their inputs, outputs and rules, including the additive repeated-role rule in ADR-009.
- **New calculation added:** the Routine Review credit count. It counts the prescribed sets of standard-format rows that are not excluded as mobility or recovery. Each such set gives 1 credit to a muscle with a reviewed direct role and 0.5 to a muscle with a reviewed indirect role, with the strongest role counted once per muscle per exercise. Module and function names are a planning-stage decision.
- **Worked example, same inputs.** Four Weighted Pull Ups sets; the seed lists biceps in both helper slots.
  - Before: Volume targets reports 3.0 planned biceps sets (4 × (0.5 + 0.25)). No Routine Review count exists.
  - After: Volume targets still reports 3.0. Routine Review reports 2.0 biceps credits (4 × 0.5).
- **Second example.** Three Barbell Curl sets plus one Weighted Pull Ups set: Volume targets 3.75 before and after; Routine Review 3.5.
- **Migration notes:** each PR description will state that it adds a read-only endpoint and a new count, that no existing calculation, response shape or schema changes, and how the two counts differ. Coverage will pin both numbers in both examples, so a later refactor cannot merge the two meanings.

**In scope**

- A read-only review of one routine on Workout Plan: prescribed sets, per-muscle credits with the contributing exercises, and the sets that could not be credited, with the reason.
- Basic muscle groups only.
- The **All** tab as a labelled total, "All routines, once each".
- Reviewed mappings: exact entries for the eight staples, reviewed families elsewhere, exact entries for ambiguous variants, and reviewed exceptions to the catalog's Mobility/Recovery label.
- One read-only endpoint on the existing Workout Plan blueprint, and the disclosure below the routine tabs.
- The judged exercise set, the mapping evaluation report, the release checks in criteria 23–35 and the owner's-plan check in criterion 37.

**Out of scope / non-goals**

- Targets, goal badges and any "goal met" or "not enough" claim.
- Weekly or per-session thresholds and warnings.
- A week preview (include, skip or repeat a routine). It is the first follow-up on #794.
- Time estimates, suggestions and swap previews.
- Any write: schedules, today-only workouts, completed-set capture, dismissals, preferences.
- Advanced muscle subdivisions.
- Any change to existing numbers, labels or response shapes, and any schema migration.
- Correcting the catalog's muscle or utility columns. The review reads the catalog; it does not repair it.
- A way for the trainee to supply or fix a mapping from the review.
- Telling warm-up sets from working sets. The plan has no warm-up field, so the headline is "prescribed sets".

**Assumptions made**

*Checked in the repository for this brief (not assumptions):* the plan table has no warm-up column (`utils/db_initializer.py`); a missing execution style is treated as standard (`MISSING_STYLE` in `utils/backup_execution_contract.py`); the catalog's `utility` column holds the Mobility/Recovery label and mislabels the two seed exercises named in criterion 4; removing a routine's last exercise returns the page to All (`e2e/workout-plan.spec.ts`).

*The owner accepted every assumption below at Gate 0 on 2026-12-07.*

- Any stored execution style other than `standard` is an unsupported format. Such a row is listed with the sets or rounds it prescribes and is not converted into standard sets.
- Reviewed exceptions to the Mobility/Recovery label are part of the reviewed mapping data and are judged the same way as roles.
- Bench Press is expected to give chest a direct role and triceps an indirect role (criterion 1). The front-delt role, and every other expected role, is the judge's to set.
- The judge decides direct and indirect roles with the published counting method as the reference (Pelland et al., Table 1, as reported in #794). The paper was not opened for this brief.
- "Basic muscle groups" means `BASIC_MUSCLE_GROUPS` in `utils/volume_taxonomy.py`.
- A unilateral exercise is counted as prescribed, with no doubling per side. Each exercise in a superset is counted separately.
- The review lists only muscles that have credit or an unknown contribution. It does not list every Basic muscle at zero.
- Credits are shown to one decimal place, which is exact for multiples of 0.5.
- The review starts collapsed on each page load, including a reload (criterion 36), and stays open across in-page refreshes.
- The on-screen wording quoted in the criteria ("Review this routine", "All routines, once each", the not-counted line, the two-methods line, "at least", "Review unavailable · Retry") is final copy. The wording that marks a review incomplete is not yet written; the plan proposes it for Gate 1.
- The judged list of 32 exercises and its labels are committed to the public repository. They come from generated plans, not from the owner's plan.
- The aggregate counts from the owner's plan are reported in the pull request description.
- The review's styling goes in the Workout Plan page bundle, not a shared stylesheet. A shared-stylesheet change would bring the full visual matrix into the gates.
- #865 merged on 7 December 2026 (PR #870, `ecf81340`) after this brief was drafted. It adds the image, video and checkbox name to what a swap updates in the row, and the swap still sends the volume-change notification (`workout-plan-replacement.js`), so criterion 16's swap refresh builds on it unchanged.

**Open questions for the user** — RESOLVED at Gate 0 (2026-12-07)

| # | Question | Owner's decision |
|---|---|---|
| 1 | **Scope.** Is describing the prescribed work, with no verdict on whether it is enough, worth shipping on its own? | Yes. The read-only descriptive scope is approved. |
| 2 | **Judge and author.** Who judges the mappings and who authors them? | The owner (@AvihaiShai) judges independently. The implementing agent authors. |
| 3 | **Judged set and pass bar.** | The eight staples plus 32 distinct generated exercises spread across movement patterns. Labels are frozen before tuning. Zero errors to pass. Withheld judgments are reported. |
| 4 | **Bar for showing the review.** | Before the interface ships, each unresolved standard exercise on the owner's plan is fixed or explicitly accepted by the owner. Those decisions stay local and only aggregate counts are published. Generated plans have no percentage threshold. |
| 5 | **Open state after a reload.** | The review starts collapsed after each reload. |

**Owner Gate 0 sign-off (verbatim, 2026-12-07)**
> Gate 0 approved for #871. Criteria 1–35 match my intent, and I accept the assumptions. I approve the read-only descriptive scope. I’ll judge the mappings independently, and the implementing agent will author them. I approve the eight staples plus 32 distinct generated exercises spread across movement patterns, with labels frozen before tuning, zero errors to pass, and withheld judgments reported. Before the interface ships, each unresolved standard exercise on my plan must be fixed or explicitly accepted by me. Keep those decisions local and publish only the aggregate counts. Generated plans have no percentage threshold. Start the review collapsed after each reload.

Folded into the brief from these decisions: "spread across movement patterns" in criterion 24, and criteria 36–37.

### Section 0 sign-off — GATE 0 — APPROVED
- [x] User confirms the acceptance criteria match intent. — owner, 2026-12-07
- [x] User reviewed the assumptions and corrected or accepted each one. — owner, 2026-12-07
- [x] Blocking questions are answered. — owner, 2026-12-07

---

## Plan v1

*Drafted 2026-12-07 by `product-manager` for `/council-plan` step 1, against `main` at `ecf81340`, after the owner approved Gate 0. Section 0 above is unchanged. D1–D7 below record the decisions Section 0 left to planning. "Proposed wording" covers the copy it left open, and "Questions for Gate 1" lists what only the owner can settle.*

**Goal**: On Workout Plan, a trainee opens **Review this routine** below the routine tabs. For the selected routine, or for all routines once each, it shows how many sets are prescribed, how those sets are credited to each Basic muscle and by which exercises, and which sets the app could not credit and why. A new read-only count produces these numbers from reviewed exercise mappings and leaves every existing number unchanged.

**Scope**

- **In**: everything under Section 0 "In scope", delivered as criteria 1–37 and traced in the table at the end of this plan:
  - one read-only `GET` on the existing `workout_plan` blueprint;
  - a new calculation module and the reviewed mapping data;
  - the judged-set evaluation and its report;
  - a local-only check of the owner's plan;
  - the disclosure interface;
  - the release checks.
- **Out**: everything under Section 0 "Out of scope / non-goals", plus these planning-level exclusions:
  - No new blueprint, so the pin in `tests/test_app_factory.py` stays at 13. No new Playwright spec file, so the required list stays at 25.
  - No change to the Volume targets drawer, its events or its stored open state. The review adds one event of its own and also listens to the drawer's existing event.
  - No mapping data file, so no PyInstaller, packaging-contract or packaged-smoke change. Criterion 35 does not arise (D2).
  - No agent copies `data/database.db`, and no endpoint exports the plan for the owner's check (D5).
  - No stored review state of any kind (criterion 36).

### Decisions

**D1 — Module, functions, route and response**

| Item | Decision |
|---|---|
| Calculation module | `utils/routine_review.py` (new): a pure core plus one database read, with no writes. |
| Mapping data | `utils/routine_review_mappings.py` (new; D2). |
| Read | One `SELECT` joins `user_selection` to `exercises`. It reads `id, routine, exercise, sets, execution_style, emom_rounds, emom_interval_seconds, time_cap_seconds` and the catalog fields the fingerprint uses (D2). It filters by routine when one is given and returns rows in plan order. |
| Route | `GET /api/routine_review` on `workout_plan_bp` in `routes/workout_plan.py`, next to `GET /api/volume_progress`. With no `routine` parameter it reviews all routines once each; `?routine=<name>` reviews that routine. |
| Errors | A `routine` parameter that is present but blank returns `error_response("VALIDATION_ERROR", "routine must not be blank", 400)`. An unexpected failure is logged with `logger.exception` and returns `error_response("INTERNAL_ERROR", "Failed to build routine review", 500)`. A routine with no rows, for example one that was just emptied, is not an error: it returns 200 with empty totals and `scope.routines: []`. |
| Success | `jsonify(success_response(data=build_routine_review(routine)))`, the same form `/api/volume_progress` uses. |

Public functions in `utils/routine_review.py`:

- `build_routine_review(routine=None, *, db=None) -> dict[str, Any]` reads the plan and returns the response `data`.
- `review_rows(rows, *, scope, mappings=SHIPPED_MAPPINGS) -> dict[str, Any]` is pure, holds every counting rule, and is unit-tested with injected mappings.
- `resolve_roles(row, mappings) -> RoleResolution` tries an exact entry, then a family, then gives up.

Response `data` fields:

| Field | Type | Meaning |
|---|---|---|
| `mapping_version` | string | The first 12 hex characters of a SHA-256 over the canonical form of the shipped mapping data. It changes whenever the data changes, with no manual bump. |
| `scope` | object | `kind` is `"all"` or `"routine"`; `routine` is the name or `null`; `routines` lists the routine names actually included, sorted. |
| `prescribed_sets` | int | The sets of standard-format rows that are not excluded (criteria 1–2). |
| `incomplete` | bool | `true` when at least one counted row has no reviewed mapping (criterion 8). A partly reviewed row does not set it (criterion 7; Q2). |
| `not_counted` | object | `rows` and `sets` of counted rows with no reviewed mapping. These are the numbers behind the criterion-1 line. |
| `unresolved` | object | `appearances` and `affected_sets`, defined exactly as in criterion 27. A standard-format, non-excluded row with no mapping or at least one unknown role is one appearance, and all of its sets are affected. This is the only definition: the evaluator (criterion 27) and the owner's check (criteria 29 and 37) both read this field. |
| `muscles` | list | One entry per Basic muscle with credit or an unknown contribution, in `BASIC_MUSCLE_GROUPS` order. Each has `muscle`, `credits` (float), `lower_bound` (bool) and `contributions`; each contribution has `plan_row_id`, `exercise`, `routine`, `role`, `sets` and `credits`. |
| `exercises` | list | One entry per counted row, in plan order: `plan_row_id`, `exercise`, `routine`, `sets`, `status` (`credited` / `partly_credited` / `not_counted`), `resolution` (`exact` / `family` / `none`), `source`, `utility_basis` (`catalog` / `reviewed_exception`), and `roles`, which holds four lists: `direct`, `indirect`, `reviewed_zero` and `unknown`. |
| `excluded` | list | Mobility or recovery rows: `plan_row_id`, `exercise`, `routine`, `sets` and `basis` (`catalog_utility` / `reviewed_exception`). |
| `unsupported_format` | list | Non-standard rows: `plan_row_id`, `exercise`, `routine`, `execution_style`, `sets`, `emom_rounds`, `emom_interval_seconds` and `time_cap_seconds`. |

In this shape, criterion 1 gives `prescribed_sets: 5`, `incomplete: true` and `not_counted: {rows: 1, sets: 2}`. It also gives a `Chest` entry with `credits: 3.0` and a `Triceps` entry with `credits: 1.5`, each with one Bench Press contribution. Any further role the judge sets for Bench Press, such as the front delt, adds its own entry.

**D2 — Mapping storage: a Python module**

The recommendation is hand-authored Python data in `utils/routine_review_mappings.py`, not a JSON or CSV file. Four reasons:

- **Packaging.** `routes/workout_plan.py` imports `utils/routine_review.py`, which imports `utils/routine_review_mappings.py`. PyInstaller follows that static chain and bundles the module like every other `utils` module. Criterion 35 applies only to a data file, so it does not arise, and `Hypertrophy-Toolbox.spec`, `tests/test_packaging_contract.py` and `scripts/smoke_packaged_app.py` stay untouched.
- **Runtime safety.** Nothing resolves a path (the `runtime_paths` rule applies to files), reads a file or parses data at request time. Importing the module does no database or file work, so the `create_app()` import contract that `test_factory_does_no_logging_setup_or_database_work` pins in `tests/test_app_factory.py` still holds.
- **Types.** The entries are frozen dataclasses, so Pyright checks them.
- **Cost.** Python data is harder for a non-developer to edit. The owner judges through the labels file and the evaluation report (D4) and never edits this module.

Representation:

| Concept | Representation |
|---|---|
| Role | `Literal["direct", "indirect", "zero", "unknown"]`. Each entry maps a Basic muscle to a role, and a muscle appears at most once per entry. A muscle the entry does not list is an implicit reviewed zero: it is scored but not shown. A muscle listed as `"zero"` is a reviewed zero that the exercise detail states in words (criterion 9). A test enforces one authoring rule: the entry lists every Basic muscle that the catalog's primary, secondary and tertiary columns name after the `COARSE_TO_BASIC` roll-up. A trainee who sees a muscle in the catalog therefore also sees the review's answer for it. |
| Catalog fields relied on | `CatalogFingerprint(primary, secondary, tertiary, equipment, mechanic, utility, movement_pattern, movement_subpattern)`, stored as literal values, trimmed, with blank stored as `None`. The fingerprint does not include difficulty, grips, force, stabilizers, synergists, isolated muscles or media, so editing those fields changes nothing. |
| Exact entry | `ExactEntry(name, roles, fingerprint, source)` in `EXACT: Mapping[str, ExactEntry]`, keyed by the exact catalog name. Used for the eight staples and for ambiguous variants. |
| Family | `Family(key=(movement_pattern, movement_subpattern, basic_primary), roles, source, members: Mapping[str, CatalogFingerprint])`. `members` lists catalog names, each with its own fingerprint, written down at authoring time from the initialized seed catalog. The key records why the members belong together; the runtime never matches on it. |
| Mobility/Recovery exception | `UtilityException(name, counted: bool, fingerprint, source)` in `UTILITY_EXCEPTIONS`. `counted=True` counts an exercise the catalog labels Mobility/Recovery; `counted=False` excludes one it labels otherwise (criterion 4). |
| Per-decision source | `source: str` on every exact entry, family and exception, for example `"Pelland et al. Table 1 via #794; author"` or `"owner decision 2026-12-xx"`. A test rejects an empty source. |
| Version | `SHIPPED_MAPPINGS.version`, the content hash from D1. |

At request time, roles resolve in this order (criterion 28):

1. An exact entry applies when the name matches **and** the row's current fingerprint equals the stored one.
2. Otherwise a family applies when the name is one of its listed members **and** that member's fingerprint matches.
3. Otherwise nothing applies, and every role is unknown.

A trainee-created exercise appears in no list, so no rule credits it, even when its pattern, subpattern and primary match a family's key. An edited catalog row fails its fingerprint and drops to unknown. Utility exceptions follow the same rule: when the fingerprint does not match, the catalog's own label decides.

Fingerprints must come from the catalog **as the running app sees it**, not from the raw seed file. At startup, normalization rewrites muscle and equipment values, and `KNOWN_EXERCISE_METADATA_FIXES` in `utils/db_initializer.py` fills a blank `equipment` on Barbell Row, Barbell Curl, Bench Press and Cable Fly. A fingerprint copied from the raw seed would make those staples unknown in the real app. `tests/test_routine_review_mappings.py` therefore compares against a seed copy that has been through `run_all_initializers()` and `upgrade_catalog_from_seed()`.

**D3 — Counting rules (the new calculation)**

For each plan row in scope, in this order:

1. **Execution style.** `NULL` or blank means `MISSING_STYLE` (`"standard"`, from `utils/backup_execution_contract.py`). The comparison ignores case (criterion 3).
2. **Utility.** A matching utility exception decides (`basis: reviewed_exception`). Otherwise a catalog `utility` of `Mobility/Recovery` excludes the row, compared trimmed and case-insensitively (`basis: catalog_utility`). Otherwise the row is counted (criterion 4).
3. **Exclusions and formats.** An excluded row goes to `excluded` whatever its format. A counted row with a non-standard style goes to `unsupported_format` (criteria 2 and 5). Neither adds to `prescribed_sets` or to any credit.
4. **Prescribed sets.** Every remaining row adds its `sets` to `prescribed_sets` once, however many muscles it touches (criterion 6).
5. **Credits.** Roles resolve as in D2. For each muscle, `direct` adds `sets × 1`, `indirect` adds `sets × 0.5`, `unknown` sets that muscle's `lower_bound`, and `zero` adds nothing (criteria 6, 7 and 9). Validation allows one role per muscle per entry, so the strongest reviewed role counts once by construction.
6. **Incomplete and unresolved.** A row with resolution `none` adds to `not_counted` and sets `incomplete` (criteria 1 and 8). A row with resolution `none` or any `unknown` role adds one appearance, and all of its sets, to `unresolved` (criterion 27).

Unilateral exercises are not doubled, and each superset member counts separately (Section 0 assumptions). Credits are exact multiples of 0.5, so the server does no rounding. The count neither imports nor changes `utils/volume_progress.py`, `utils/effective_sets.py`, `utils/weekly_summary.py` or `utils/session_summary.py`.

**D4 — Judged set, freeze and evaluation**

`scripts/evaluate_routine_review.py select` implements this selection rule (criterion 24) and records it verbatim in the list file:

1. **Scratch catalog.** Copy `data/catalog.seed.db` to a scratch directory under `artifacts/routine-review-eval/`. Point `HT_RUNTIME_DIR` and `DB_FILE` at that directory before importing `utils`, then run `run_all_initializers()` and `upgrade_catalog_from_seed()`. The script never opens `data/database.db`.
2. **Generated plans.** Generate plans with `generate_starter_plan(persist=True, overwrite=True)`, clearing the scratch plan between plans. The matrix is environment {gym, home} × training days {1–5} × experience {novice, intermediate, advanced} × goal {hypertrophy, strength, general}, which is 90 configurations. Each runs with `random.seed(s)` for s in {0, 1, 2}, because the generator breaks ties with unseeded `random.uniform` (`utils/plan_generator.py`). That makes 270 plans. If generation is slow, the seed count is reduced before the list is generated, and the reduction is recorded.
3. **Candidates.** Take the distinct exercise names in those plans and remove: the eight staples; Weighted Pull Ups and Barbell Curl, whose roles criteria 10–11 already fix (Q7); and every exercise whose catalog utility is Mobility/Recovery, which becomes a utility candidate instead.
4. **Buckets.** Group candidates by catalog `movement_pattern` in `MovementPattern` enum order, with exercises that have no pattern in a last bucket. Within a bucket, rank by how often the exercise appears across the 270 plans, then by name.
5. **Choice.** Take one exercise from each non-empty bucket in turn until 32 are chosen.
6. **Utility candidates.** Every Mobility/Recovery exercise removed in step 3, plus `Band Hip Thrust` and `Bodyweight Butterfly Stretch` (criterion 4).

The list file is `tests/fixtures/routine_review/judged_set.json`. It records the rule, the matrix and seeds, the seed catalog's SHA-256, the repository commit the generator ran at, and the candidate count in each bucket. For each chosen exercise it records the name, equipment, movement pattern and subpattern, and whether the exercise came from gym plans, home plans or both. It leaves out the catalog's muscle columns on purpose, so the judge is not anchored on the values the review exists to correct.

**Labels and freeze.** The recommendation is **Option A**: the hash is published first and the labels are revealed later.

1. `scripts/evaluate_routine_review.py labels-template --out <path outside the repository>` writes a blank labels file. Each staple and judged exercise gets empty `direct` and `indirect` lists, and every Basic muscle left unlisted is an expected zero. Each utility candidate gets `counted` or `excluded`.
2. The owner fills the file outside the repository and runs `scripts/evaluate_routine_review.py hash-labels <path>`. The hash is a SHA-256 of the `labels` section as canonical JSON: sorted keys, no whitespace, UTF-8. He posts it on #871 as "Routine Review labels frozen: sha256 `<hash>`". Nobody gives the path to the implementing agent.
3. The implementer records the hash as `labels_sha256` in `judged_set.json`. That commit comes before the first commit that contains `utils/routine_review_mappings.py`.
4. The implementer writes the mappings without seeing the labels.
5. The owner hands the file over. It is committed unchanged as `tests/fixtures/routine_review/judged_labels.json`, and a test pins the hash of its `labels` section to `labels_sha256`.
6. A later label change goes only into a `label_changes` list in the same file. Each entry gives the exercise, the label before and after, the date, and the owner's decision quoted verbatim. The `labels` section itself never changes, so the pin keeps holding.

Four records make the freeze checkable: the owner's timestamped comment on #871; the commit order on the PR branch, since GitHub keeps a PR's commit list after a squash merge; the hash pin; and the first-run section, which records the `mapping_version` it ran against.

**Option B** is cheaper. The owner fills the labels inside the repository, they are committed before the mapping file, and the implementer is told not to read them. The freeze is still checkable, but nothing shows that the first run was blind. If the author can read the answers, the first-run score says nothing about how the families will perform on exercises outside the judged set. The owner chooses at Gate 1 (Q4).

**Scoring** (criteria 23, 25 and 26) lives in `scripts/evaluate_routine_review.py`. It compares the mapping's answer with the label for each of the 18 Basic muscles of every staple and judged exercise:

| Mapping answer vs label | Result |
|---|---|
| Same role: direct and direct, indirect and indirect, or zero and zero (an implicit zero counts) | correct |
| Credit where the label expects zero | error |
| An explicit or implicit zero where the label expects credit | error |
| Direct where the label says indirect, or the reverse | error |
| `unknown`, or no mapping at all | withheld judgment, not an error |

An exercise is "answered completely" when none of its 18 answers is withheld, "partly" when some are, and "not at all" when all are. Utility candidates are scored the same way, counted or excluded against their labels.

**Evaluation report.** `docs/training-advisor/MAPPING_EVALUATION.md` is written only by `scripts/evaluate_routine_review.py evaluate`. It contains:

- **Inputs:** the labels hash, the `mapping_version`, the seed catalog hash, and the generator matrix and seeds.
- **First run:** written once by `evaluate --first-run`, which refuses to run if the section already exists. For the staples, the three synthetic cases (criteria 1, 10 and 11) and the 32, it gives errors by type and withheld judgments, the complete, partly and not-at-all counts, and every exercise–muscle pair that erred. Later runs copy this section forward byte for byte.
- **Release candidate:** the same tables for the current mappings, the families narrowed or replaced since the first run, and the label changes with the owner's decisions.
- **Family coverage:** each family's members, and how many of them were judged (Q5).
- **Generated plans (criterion 27):** unresolved appearances and affected sets for each configuration and in total, taken from the `unresolved` field (D1). There is no pass bar.
- **Data source:** a closing line stating that nothing in the report comes from the owner's plan.

**D5 — The owner's-plan check (criteria 29 and 37)**

The check is `scripts/routine_review_owner_check.py`. It uses only the standard library (`argparse`, `json`, `urllib.request`) and imports nothing from the app, so it has no logging or runtime side effects.

- **Data.** It reads `GET /api/routine_review` for all routines from the app that is already running. Nobody copies `data/database.db`: once PR 1 merges, the owner's app on `main` serves the data, and criterion 21 guarantees the read changes nothing.
- **Target.** `--base-url` defaults to `http://127.0.0.1:5000`. The script rejects a response that lacks `mapping_version` and `unresolved`, so it cannot report from a different program listening on that port.
- **Output.** It prints to the terminal, for the owner only, each unresolved row: the exercise, routine, sets, and either "no mapping" or the unknown muscles. One aggregate line follows: `unresolved_appearances=N affected_sets=M unaccepted=K mapping_version=…`.
- **Accepted exercises.** `--accepted <file>` optionally names exercises the owner accepts as unresolved, one per line. The owner keeps that file outside the repository.
- **Ship check.** The script writes no file. It exits 0 only when every unresolved exercise is accepted, which is the check criterion 37 requires before PR 2 ships.
- **Who runs it.** The owner runs it in his own terminal; no agent runs it against his app. Only the names he chooses to share reach the implementing agent, as fix requests (Q6).
- **Fixes.** Each fix is an ordinary mapping entry that the owner approves. Fixes are batched into PR 2 and re-evaluated to zero errors, and nothing ever describes them as coming from his plan.
- **What is published.** PR 2's description carries only the two aggregate counts, unresolved appearances and affected sets, and states that every remaining one is accepted.

**D6 — Front end (PR 2)**

| Concern | Decision |
|---|---|
| Markup | `templates/workout_plan.html`, directly after `#routine-tabs` and before `#superset-actions`. The toggle is `<button type="button" id="routine-review-toggle" class="ui-btn ui-btn--ghost" aria-expanded="false" aria-controls="routine-review">Review this routine</button>`. The region is `<section id="routine-review" class="routine-review" aria-labelledby="routine-review-heading" data-review-state="closed" hidden>`. This is the button-plus-region pattern `#filters-toggle` already uses. The page renders it closed on every load. |
| Module | `static/js/modules/routine-review.js` (new). `createRoutineReview({ toggle, region, getScope, api })` returns an instance that holds all state, so each Vitest case can build a fresh one. `initializeRoutineReview()` wires the page's instance with `getScope = () => workoutPlanState.currentRoutineTabFilter`. The same file exports the small pure helpers `formatCredits`, `scopeLabel` and `reviewUrl`. `initializeWorkoutPlan()` in `static/js/app.js` calls it, next to `initializePlanVolumePanel()`. |
| Events | A new `notifyPlanViewChange(scope)` in `static/js/modules/workout-plan-events.js` dispatches `workout-plan:view-change`. `static/js/modules/workout-plan.js` calls it in two places. The first is the end of `renderWorkoutPlan()`, which covers every refresh that refetches the plan: an execution-style save, add, remove, clear, superset link, and the fallback to All. The second is the `onRoutineTabSelect` callback, which covers tab clicks; the selected-tab state is already updated when it runs. `workout-plan-table.js` is not edited. The review also listens to the existing `workout-plan:volume-affecting-change`, which covers set edits and swaps that update the row in place. |
| One stale signal | Both events call one function, `invalidate()`. While the review is closed, it does nothing: no request and no flag (criterion 19). While the review is open, it calls `load()`. Opening the review always calls `load()`. |
| Scope change | `load()` compares the requested scope with the one on screen. A different scope updates the scope line at once, clears the body and sets `data-review-state="loading"` (criterion 12). The same scope keeps the current result visible, sets `data-review-state="updating"` and `aria-busy="true"`, and shows "Updating…". That is the one visible sign that the result on screen is stale. |
| Late responses | Each `load()` takes `ticket = ++latest`. A response renders only if its ticket is still the latest and the review is still open; any other response is dropped (criteria 17–18). There is no `AbortController`, so a superseded request can never surface as a failure. The call is `api.get(reviewUrl(scope), { showErrorToast: false, showLoading: false, retries: 0 })`, because the review has its own Retry. |
| Failure | The `error` state shows "Review unavailable · Retry", where Retry is a button that calls `load()`. Focus never falls to `<body>`. If focus was inside the region when it re-renders, it moves to Retry; otherwise it stays where it was. There is no toast, modal or overlay, so the plan stays editable (criterion 20). |
| Empty | When the scope has no rows (the plan was cleared, or a routine was just emptied), the state is `empty` and the empty-state line shows instead of an error (criteria 14–15). When a routine's last exercise is removed, the page falls back to All and `renderWorkoutPlan()` sends a view change. The All result then replaces any response for the emptied routine. |
| Persistence | The review reads and writes nothing in `localStorage` or `sessionStorage`, so a reload starts collapsed (criterion 36). This differs on purpose from the Volume targets drawer, which stores `vpDrawer.open`. |
| Numbers | Credits follow the drawer's convention (`formatSets` in `plan_volume_panel.js`): whole numbers as they are, anything else to one decimal, so "2" and "1.5" (Q1). A lower bound reads "at least N" (criterion 7). |
| Layout and style | All styles go in `static/css/pages-workout-plan.css`. That includes the dark-theme rules, which this bundle already carries; no shared bundle changes. The toggle is hidden while `data-plan-state="loading"`, as the tabs are. Long exercise names wrap. The region adds no horizontal overflow at 320 px, and the table region keeps its #848 fit at 1920 and 2560 px. |
| `data-review-state` | One of `closed`, `loading`, `updating`, `ready`, `empty` or `error`. Browser tests wait on this attribute instead of on timeouts. |

**D7 — Pull requests**

| PR | Contents | Closes |
|---|---|---|
| PR 1 — "Routine Review: reviewed mappings, credit count and read-only API (#871)" | `utils/routine_review.py`, `utils/routine_review_mappings.py`, the route, the judged set and labels, the evaluation script and report, the owner-check script, ADR-016, this planning document, the pytest files and the regenerated inventory. | — |
| PR 2 — "Routine Review disclosure on Workout Plan (#871)" | The template, JS module, events and CSS; the Vitest file and its pins; the browser-test extensions; the visual baselines; the `APP_FLOW.md` and `CSS_OWNERSHIP_MAP.md` rows; and any mapping fixes from the owner's check, with a re-run evaluation. | #871 |

PR 1 merges first, for two reasons: the endpoint has no interface until PR 2, and the owner's check (D5) needs the endpoint running on `main`. Each PR is opened ready for review, and work stops there. A merge needs the owner's confirmation naming the PR.

Each PR description carries migration notes, as the refactor invariant in root `CLAUDE.md` §1 requires:

- **PR 1:** "Adds a read-only `GET /api/routine_review` on the existing `workout_plan` blueprint and a new count, Routine Review credits. A reviewed direct role earns 1 credit per set and a reviewed indirect role 0.5; the strongest role counts once per muscle per exercise; only standard-format, non-excluded rows count. No existing calculation, response shape, schema or stored value changes, and there is no migration. Volume targets (`get_volume_progress()`) still adds 1, 0.5 and 0.25 by catalog column (ADR-009). The two counts differ by design. Four Weighted Pull Ups sets give 3.0 planned biceps sets and 2.0 biceps credits. Three Barbell Curl sets plus one Weighted Pull Ups set give 3.75 and 3.5. `tests/test_routine_review_routes.py` pins both pairs." The description also states that:
  - the mapping lives in a Python module, so criterion 35 does not arise;
  - the labels hash matches the owner's comment on #871;
  - the first-run numbers, the release-candidate numbers and the withheld counts are as reported;
  - the listed families have no judged member.
- **PR 2:** "Adds the Review this routine disclosure, with no stored state. Adds the `workout-plan:view-change` event; the Volume targets drawer and its events are unchanged. Plan visual captures change, with the owner's sign-off on Windows and Linux." The description also gives the owner's-plan aggregate counts (D5) and the list of extended browser specs.

### Proposed wording for Gate 1

Section 0 fixed some copy as final: "Review this routine", "All routines, once each", the not-counted line, the two-methods line, "at least" and "Review unavailable · Retry". The rest is proposed below for the owner to accept or edit.

| Where | Proposed text |
|---|---|
| Incomplete marker beside the headline (criterion 8; the wording Section 0 left open) | "Incomplete review — the muscle totals leave out sets the app could not credit." |
| Headline | "5 prescribed sets" / "1 prescribed set" |
| Not-counted line, singular | "1 set not counted toward muscle credits — exercise mapping unavailable." |
| Scope line, one routine | The selected tab's label, as the tab shows it. |
| Muscle with only unknown contributions | "at least 0" (Q3) |
| Exercise detail, roles | "Direct — 1 credit per set", "Indirect — 0.5 credit per set", "Reviewed: no credit", "Not yet reviewed" |
| Excluded list heading | "Not counted: mobility or recovery" |
| Unsupported list heading and rows | "Not counted: format not supported", with rows such as "EMOM · 10 rounds" and "AMRAP · 3 sets" |
| Loading / updating | "Loading review…" / "Updating…" |
| Empty state | "No exercises to review." |

On the All tab, the button still reads "Review this routine" (final copy), and the scope line says "All routines, once each".

**Artifacts**

PR 1:

| Path | Change | Notes |
|---|---|---|
| `utils/routine_review.py` | new | `build_routine_review()`, `review_rows()`, `resolve_roles()` and the read query (D1, D3). |
| `utils/routine_review_mappings.py` | new | The dataclasses, `EXACT`, `FAMILIES`, `UTILITY_EXCEPTIONS`, `SHIPPED_MAPPINGS` and the content-hash version (D2). |
| `routes/workout_plan.py` | modify | One `GET /api/routine_review` handler and one import. |
| `scripts/evaluate_routine_review.py` | new | Subcommands `select`, `labels-template`, `hash-labels`, `list-family` and `evaluate [--first-run]` (D4). `list-family` prints a family's candidate members with their fingerprints from the initialized seed catalog. |
| `scripts/routine_review_owner_check.py` | new | The local owner check (D5). |
| `tests/fixtures/routine_review/judged_set.json` | new | The list, the rule, its inputs and `labels_sha256`. |
| `tests/fixtures/routine_review/judged_labels.json` | new | The owner's labels, committed at the reveal, with `label_changes`. |
| `docs/training-advisor/MAPPING_EVALUATION.md` | new | The generated report (D4). |
| `docs/training-advisor/PLANNING.md` | new (tracked) | This document. It contains nothing from the owner's plan. |
| `docs/DECISIONS.md` | modify | ADR-016: Routine Review credits reviewed roles at 1 and 0.5 as a count separate from Volume targets, and the two are not to be merged. |
| `tests/test_routine_review.py` | new | Unit tests of `review_rows()` and `build_routine_review()`, using injected mappings and rows copied from an initialized seed catalog. |
| `tests/test_routine_review_routes.py` | new | Response envelope, validation, the criterion-11 pair, the read-only check, no volume plan, and an empty plan. |
| `tests/test_routine_review_mappings.py` | new | Validates the mapping data against the initialized seed catalog. |
| `tests/test_routine_review_evaluation.py` | new | The judged-set rule, the labels pin, the scorer, zero errors, and whether the report matches the shipped mappings. |
| `tests/test_routine_review_owner_check.py` | new | The owner check's aggregation and its no-write behaviour, from synthetic payloads. |
| `docs/test_inventory/TEST_INVENTORY.md`, `.json` | regenerate | For the new pytest files. |

PR 2:

| Path | Change | Notes |
|---|---|---|
| `templates/workout_plan.html` | modify | The toggle and region below the tabs (D6). |
| `static/js/modules/routine-review.js` | new | The disclosure, request sequencing and rendering (D6). |
| `static/js/modules/workout-plan-events.js` | modify | `notifyPlanViewChange()`. |
| `static/js/modules/workout-plan.js` | modify | Two calls to `notifyPlanViewChange()`. |
| `static/js/app.js` | modify | Imports and calls `initializeRoutineReview()`. |
| `static/css/pages-workout-plan.css` | modify | Review styles for both themes. |
| `static/js/modules/__tests__/routine-review.test.js` | new | Runs in jsdom: sequencing, no request while closed, states, focus, formatting and no storage. |
| `tests/test_vitest_inventory_contracts.py` | modify | `EXPECTED_TOTAL_CASES`, `EXPECTED_TOTAL_FILES` and `EXPECTED_PER_FILE`. |
| `e2e/workout-plan.spec.ts` | modify | A new "Routine Review" describe block; the "returns to All" characterization extended; the #848 fit loop extended with the review open. |
| `e2e/volume-progress.spec.ts` | modify | Criterion 10, using the strict `test`, and criterion 13. |
| `e2e/accessibility.spec.ts` | modify | An axe scan with the review open in both themes via `scanCleanState`, and the keyboard path. |
| `e2e/fixtures.ts` | modify | `API_ENDPOINTS.ROUTINE_REVIEW`. |
| `e2e/workout-plan-desktop-contract.spec.ts` | modify only if needed | Its section-order assertion, if the new row changes the order. It is run explicitly either way. |
| `e2e/__screenshots__/win32/…`, `e2e/__screenshots__/linux/…` | regenerate after owner approval | Only the Plan captures that change. |
| `docs/product/APP_FLOW.md` | modify | A row mapping Review this routine to `GET /api/routine_review`, with its success, empty and failure outcomes. |
| `docs/CSS_OWNERSHIP_MAP.md` | modify | The `pages-workout-plan.css` row gains "Routine Review disclosure". |
| `utils/routine_review_mappings.py`, `docs/training-advisor/MAPPING_EVALUATION.md` | modify only if there are fixes | Fixes from the owner's check, re-evaluated. |
| `docs/test_inventory/…` | regenerate | For the Vitest and Playwright count changes. |

**Effort**: L overall. PR 1 is L, mostly the time to author and validate the mappings; PR 2 is M.

**Owner**:
- `automation-qa` writes the pytest and Playwright acceptance tests from the approved brief and Plan v2, before implementation starts.
- `senior-developer` writes everything else, including the Vitest cases, because `automation-qa` may write only under `tests/**` and `e2e/**` ([historical role boundaries](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/90c11e67c44e72062d83b022f1d641f5442a92c5/docs/ai_workflow/AUTONOMY.md)).
- The owner judges the mappings, decides fixes, and approves the visuals and the merges.

**Depends on**:
- Gate 1.
- #848 (merged, `37ae8388`) and #865 (merged, `ecf81340`).
- The owner's labels, before PR 1's first evaluation.
- PR 1's merge, before the owner's check runs and before PR 2 is verified on a base rebased onto `main`.

All work happens sequentially in the existing checkout, with no worktree. Commits stage named paths only, because the checkout is shared and `.mcp.json` holds another session's change.

**Sequence**

| # | Who | Step |
|---|---|---|
| 1 | manager / owner | Council, Plan v2 and Gate 1. |
| 2 | automation-qa | Write the failing pytest acceptance tests for criteria 1–9, 11–13, 15, 21 and 28, plus the owner-check script's contract (29), using synthetic plan rows and catalog rows copied from the seed. |
| 3 | senior-developer | Run `scripts/evaluate_routine_review.py select` and `labels-template`, then commit `judged_set.json`. |
| 4 | owner | Label outside the repository, hash the labels, and post the hash on #871 (Option A). |
| 5 | senior-developer | Commit `labels_sha256`. Then write `utils/routine_review.py`, the route, the mappings (without the labels), ADR-016 and the owner-check script, until the step-2 tests pass. |
| 6 | owner → senior-developer | Hand over the labels; commit `judged_labels.json`; the hash pin passes. |
| 7 | senior-developer | Run `evaluate --first-run` and commit the report as it ran, before any tuning. |
| 8 | senior-developer | Fix errors by narrowing or replacing any family that produced one. Re-run `evaluate` until there are zero errors, then commit the report. |
| 9 | senior-developer | Run the PR 1 gates below, `/verify-and-polish`, `product-risk-reviewer` on the calculation and response shape, and `/handover`. Open PR 1 ready for review and stop. |
| 10 | owner | Confirm the PR 1 merge by name. |
| 11 | owner | On `main`, run `scripts/routine_review_owner_check.py`, decide fix or accept for each unresolved exercise, and share only the names to fix. |
| 12 | automation-qa | Write the failing Playwright extensions for criteria 1, 2, 5, 7–10, 12–20, 31, 32 and 36. |
| 13 | senior-developer | Write the template, JS, events, CSS, the Vitest file and its pins, the documentation rows, and any mapping fixes with a re-run evaluation. |
| 14 | senior-developer / owner | Run the PR 2 gates below, including the visual runs. The owner gives by-eye sign-off on both platforms, re-runs the check until it exits 0, and supplies the two aggregate counts. |
| 15 | senior-developer | Run `/verify`, `/verify-and-polish` and `/handover`. Open PR 2 ready for review and stop. |
| 16 | owner | Confirm the PR 2 merge by name. |

**Expected gates** (proposed; `test-strategist` to confirm)

PR 1:
- Targeted pytest: `tests/test_routine_review.py`, `tests/test_routine_review_routes.py`, `tests/test_routine_review_mappings.py`, `tests/test_routine_review_evaluation.py`, `tests/test_routine_review_owner_check.py`, `tests/test_workout_plan_routes.py` and `tests/test_app_factory.py`.
- The existing suites criterion 22 relies on, run unchanged: `tests/test_volume_progress.py`, `tests/test_effective_sets.py`, `tests/test_weekly_summary_golden.py`, `tests/test_session_summary.py` and `tests/test_session_summary_routes.py`. The diff touches none of their sources or fixtures.
- The full `/verify-suite` inside `/verify-and-polish`, because this is Large work with a new calculation.
- Pyright: `scripts/pyright_baseline_diff.py` reports no net-new diagnostic against `docs/ci_cd_phase3/pyright-baseline.json`.
- `scripts/generate_test_inventory.py`, then `--check`.
- Reviewers: `code-reviewer`, `unslop-reviewer`, and `product-risk-reviewer` for the new response shape and the new count.

PR 2:
- `npm run test:js` (the required `JS Unit (Vitest)` check) and `tests/test_vitest_inventory_contracts.py`.
- Chromium: `e2e/workout-plan.spec.ts`, `e2e/volume-progress.spec.ts`, `e2e/accessibility.spec.ts`, `e2e/exercise-interactions.spec.ts`, `e2e/superset-edge-cases.spec.ts`, `e2e/ui-hardening.spec.ts` and `e2e/empty-states.spec.ts`, then the full suite through `/verify-suite`.
- An explicit run of `PW_VISUAL_SEED=1 npx playwright test e2e/workout-plan-desktop-contract.spec.ts --project=chromium` (criterion 32).
- Visual checks (criterion 33):
  - On Windows, run `e2e/visual.spec.ts` and `e2e/visual-baseline-thumbnails.spec.ts` with `PW_VISUAL_SEED=1`.
  - On Linux, run `gh workflow run deep-gate-visual.yml --ref <branch> -f visual_mode=generate`.
  - The owner reviews the diffs by eye. Only the intended Plan captures are regenerated, scoped with `-g`.
- Stylelint on `static/css/pages-workout-plan.css`.
- `scripts/generate_test_inventory.py` and `--check`, plus the Pyright baseline diff if any `.py` file changes through mapping fixes.
- A `/verify` runtime check of the disclosure in the running app, then `code-reviewer` and `unslop-reviewer`. `manual-qa-reviewer` runs only if the owner authorizes it.
- Verification on a base rebased onto `main` after PR 1 merges.

**Traceability — criteria to steps and tests**

| # | Plan | Test location |
|---|---|---|
| 1 | D3; steps 5, 13 | `tests/test_routine_review.py`: 3 Bench Press + 2 unmapped sets give 5 sets, 3.0 chest, 1.5 triceps and `not_counted` of 1 row / 2 sets. `e2e/workout-plan.spec.ts` Routine Review: the not-counted line rendered from a mocked response, and real Bench Press credits. |
| 2 | D3; 5, 13 | `tests/test_routine_review.py`: the mobility row and the EMOM row are listed separately and the headline stays 5. `e2e/workout-plan.spec.ts`: both lists render with their sets or rounds. |
| 3 | D3 | `tests/test_routine_review.py`: a `NULL` `execution_style` counts as standard. |
| 4 | D2, D3 | `tests/test_routine_review.py`: catalog Mobility/Recovery is excluded, and injected exceptions win in both directions. `tests/test_routine_review_mappings.py`: the shipped exceptions for the two seed exercises match the judge's labels. |
| 5 | D3, D6 | `tests/test_routine_review_routes.py`: `POST /api/execution_style` to EMOM, then GET. `e2e/workout-plan.spec.ts`: an open review updates after the style is saved. |
| 6 | D2, D3 | `tests/test_routine_review.py`: 4 Weighted Pull Ups sets give 4 sets and 2.0 biceps. `tests/test_routine_review_mappings.py`: no muscle appears in two roles. |
| 7 | D3, D6 | `tests/test_routine_review.py`: an unknown helper sets `lower_bound` on that muscle only. Vitest: "at least 2". `e2e/workout-plan.spec.ts`: mocked response. |
| 8 | D3, D6 | `tests/test_routine_review.py`: `incomplete` is true if and only if a row has no mapping. `e2e/workout-plan.spec.ts`: the marker shows, from a mocked response. |
| 9 | D2, D6 | `tests/test_routine_review.py`: a reviewed zero sets no lower bound and does not make the review incomplete. Vitest: a zero and an unknown read differently, in words. `e2e/workout-plan.spec.ts`: mocked response. |
| 10 | D6; 13 | `e2e/volume-progress.spec.ts`: the drawer shows "3 / 3", the review shows "2", and the two-methods line appears. `tests/test_routine_review_routes.py`: 3.0 vs 2.0. |
| 11 | D3 | `tests/test_routine_review_routes.py`: 3.75 and 3.5 from the two endpoints. |
| 12 | D1, D6 | `tests/test_routine_review.py`: All counts a gym routine and a home routine once each. `e2e/workout-plan.spec.ts`: the scope line changes before a held response returns, and the All label shows. |
| 13 | D1 | `tests/test_routine_review_routes.py`: with no volume plan, the full result returns. `e2e/volume-progress.spec.ts`. |
| 14 | D6 | `e2e/workout-plan.spec.ts`: the "returns to All" characterization, with the review open. |
| 15 | D1, D6 | `tests/test_routine_review_routes.py`: an empty plan returns 200 with empty totals. `e2e/workout-plan.spec.ts`: Clear Plan with the review open shows the empty state. |
| 16 | D6 | `e2e/workout-plan.spec.ts`: set edit, swap, execution style, add, remove and clear. Vitest: either event triggers a load while the review is open. |
| 17 | D6 | Vitest: A's late response is dropped after B's. `e2e/workout-plan.spec.ts`: `page.route` holds A's response. |
| 18 | D6 | Vitest. `e2e/workout-plan.spec.ts`: the first response is held while a newer set edit is saved. |
| 19 | D6 | Vitest: no `api.get` call while closed. `e2e/workout-plan.spec.ts`: the request counter stays at 0 while closed. |
| 20 | D6 | Vitest: the error state and focus. `e2e/workout-plan.spec.ts`: a 500 shows "Review unavailable · Retry", focus is kept, an inline edit still saves, and Retry recovers. |
| 21 | D1 | `tests/test_routine_review_routes.py`: every table's rows are identical before and after repeated GETs. |
| 22 | D3 | The existing suites in the PR 1 gate list, unchanged, plus `e2e/volume-progress.spec.ts` and `e2e/summary-pages.spec.ts` inside `/verify-suite`. |
| 23 | D4; 7–8 | `tests/test_routine_review_evaluation.py`: the staples resolve exactly and completely, and the synthetic cases give exact results. `tests/test_routine_review_mappings.py`: every staple has an exact entry. |
| 24 | D4; 3–6 | `tests/test_routine_review_evaluation.py`: 32 distinct exercises with no staple or synthetic-case exercise, the bucket spread, the labels pin, and `label_changes` entries that quote the owner. |
| 25 | D4; 7 | `tests/test_routine_review_evaluation.py`: the scorer classifies each error type and each withheld judgment. Report section First run. |
| 26 | D4; 8 | `tests/test_routine_review_evaluation.py`: zero errors, the report's release `mapping_version` equals the shipped one, and the First run section is present. |
| 27 | D1, D4 | `tests/test_routine_review.py`: a four-set row with two unknown helpers is 1 appearance and 4 affected sets. Report section Generated plans. |
| 28 | D2 | `tests/test_routine_review.py`: an edited fingerprint, a trainee-created exercise that matches a family key, and a refreshed movement pattern all give unknown. |
| 29 | D5 | `tests/test_routine_review_owner_check.py`: the aggregate line carries no exercise names, and no file is written. Code review confirms the fixtures are synthetic. |
| 30 | D7 | `tests/test_playwright_shard_launcher_contracts.py` stays at 25, and no spec file is added. |
| 31 | D6 | `e2e/accessibility.spec.ts`: `scanCleanState` with the review open in light and dark, and opening, closing and Retry by keyboard. |
| 32 | D6 | `e2e/workout-plan.spec.ts`: the #848 fit loop with the review open at 1920 and 2560 px, plus the explicit desktop-contract run. |
| 33 | 14 | Visual runs on Windows and Linux, with the owner's sign-off recorded in PR 2. |
| 34 | gates | `scripts/generate_test_inventory.py --check` and `scripts/pyright_baseline_diff.py`. |
| 35 | D2 | Not triggered, because the mapping is a Python module; PR 1's description says so. |
| 36 | D6 | `e2e/workout-plan.spec.ts`: open, reload, and the review is collapsed with storage keys unchanged. Vitest: no storage access. |
| 37 | D5; 11, 14 | The owner's check exits 0 on his machine, and PR 2's description carries only the aggregate counts. |

**Open risks for the reviewers**

1. **Startup rewrites the fields that fingerprints rely on.** Normalization and `KNOWN_EXERCISE_METADATA_FIXES` change catalog values when the app starts. Fingerprints copied from the raw seed would make the staples unknown in the real app. The plan compares against an initialized catalog and relies on the E2E server, which runs the real startup, to show Bench Press resolving.
2. **Older installs.** `upgrade_catalog_from_seed()` never refreshes user-owned columns, so an install made from an older seed may hold values that differ from today's seed and fall back to unknown. That failure is safe, and the owner's check measures it on the install that matters.
3. **The generator is not deterministic.** Seeding `random` for each plan makes the selection reproducible at freeze time. After the freeze the list is fixed, so later generator changes cannot move it. The criterion-27 numbers are recomputed on each run and may drift; they carry no bar.
4. **A brief transitional state on remove and clear.** `removeExercise()` and `clearWorkoutPlan()` send their notification before the plan re-renders. A response for the emptied routine can therefore render briefly before the All result replaces it. The tests assert the settled state. A reviewer may prefer to hold the request triggered by the volume event until the next view change.
5. **Two requests on add.** An add fires both events. The ticket makes the last response win. There is no debounce, which keeps browser-test timing simple; a microtask coalesce is the obvious alternative.
6. **Families with no judged member** go unmeasured by the evaluation (Q5).
7. **Visual cost.** Every Plan capture that shows the area under the tabs changes, and the owner's by-eye sign-off on two platforms gates PR 2. The five byte-gate-exempt captures are covered by the desktop contract spec instead.
8. **Under Option B, nothing can show that the first run was blind** (Q4).

**Questions for Gate 1**

| # | Question | Plan's proposal |
|---|---|---|
| Q1 | Section 0 says credits are "shown to one decimal place", but criteria 1 and 10 say "3 chest credits" and "2 biceps credits". Show "2" or "2.0"? | "2" and "1.5", the drawer's convention, so the criteria read literally. |
| Q2 | Does a partly reviewed exercise (criterion 7) also mark the review incomplete? | No. Only an exercise with no mapping does (criterion 8); a partly reviewed one shows lower bounds. |
| Q3 | Should a muscle whose only contribution is an unknown role show as "at least 0"? | Yes, so one pattern covers every lower bound. |
| Q4 | Which labels workflow: Option A (the hash goes on #871 and the mapping author does not see the labels until the first run) or Option B (the labels are committed first and the author is told not to read them)? | Option A. |
| Q5 | When no member of a family was judged, should the family ship, or should its members ship as unknown? | Ship it, and list it in the report and in PR 1's description so the owner can decide family by family. |
| Q6 | Fixing an exercise from the owner's plan means adding a public mapping entry for that catalog exercise, which is never described as coming from his plan. Is that acceptable? May the implementing agent see the names the owner chooses to share for fixing? | Yes to both. Everything else from the check stays in the owner's terminal. |
| Q7 | Criteria 10–11 fix the biceps as indirect for Weighted Pull Ups and direct for Barbell Curl. The plan keeps both exercises out of the 32 and does not ask the owner to label them. Confirm? | Confirm. |
| Q8 | Does the owner accept the wording table above? | Accept or edit each line. |

---

## Agent provenance

*Required for every council run. The manager records each agent ID returned by its `Agent(...)` call and supplies the `product-manager` its own ID back, because an agent cannot know its own ID. The `product-manager` stamps the IDs the manager supplies — **never invent an ID**, never rerun completed council work to manufacture continuity, and record an unrecoverable ID as an evidence gap.*

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `a93660c619ccc8e8e` | Author of Plan v1 (2026-12-07). Section 0 was written in an earlier `/requirements` run. This ID was stamped at step 4 rather than by a separate follow-up message, so that the file was not edited while the reviewers were reading it. |
| `product-manager` — response matrix + Plan v2 | `a93660c619ccc8e8e` | The same agent, resumed by `SendMessage`. It wrote the reviewer findings, the response matrix and Plan v2 on 2026-12-08. The step-4 write was stopped before anything was written, so after the pause it was resumed from the manager's saved brief (`artifacts/issue-871-council/step4-brief.md`). |
| `architecture-reviewer` | `a213f1e7129c3a507` | Step 2 reviewer. |
| `test-strategist` | `a486f452dfe30e1f8` | Step 2 reviewer. |
| `product-risk-reviewer` | `a45a50369bdcf9752` | Step 2 reviewer. |

**Same product-manager resumed for the matrix + Plan v2?** `yes` — resumed via `SendMessage` to the Plan v1 agent ID `a93660c619ccc8e8e`, including after the pause on 2026-12-08.

**Evidence gap**: none.

---

## Reviewer findings

*Recorded verbatim, as the manager relayed them in the step-4 brief. Each heading carries the reviewer's agent ID, which matches the Agent provenance table, and the reviewer's verdict.*

### architecture-reviewer (agent `a213f1e7129c3a507`) — Verdict: sound with changes; no blocking finding

**AR-1 (non-blocking): the end-to-end tests run on a different catalog from the shipped app**
Plan passage: Open risk 1, "relies on the E2E server, which runs the real startup, to show Bench Press resolving". D2's last paragraph takes the fingerprints from `data/catalog.seed.db`.
Code:
- `playwright.config.ts:88,176` seeds through `e2e/scripts/prepare_e2e_db.py:38`, which uses `DEFAULT_SEED = .../e2e/fixtures/database.visual.seed.db`.
- On existing rows, `utils/catalog_upgrade.py:55-60` refreshes only `movement_pattern`, `movement_subpattern`, `youtube_video_id` and `media_path`.
- So in the E2E database, the primary, secondary and tertiary muscles, equipment, mechanic and utility come from the visual fixture, not the shipped seed.
Risk: if any fingerprinted field differs for Bench Press, Weighted Pull Ups or Barbell Curl, two required specs go red with no mapping defect: criterion 1 in `workout-plan.spec.ts` and criterion 10 in `volume-progress.spec.ts`. Or someone re-captures fingerprints from the E2E database, and the shipped app falls back to unknown. Either way, a green E2E run says nothing about the shipped catalog.
Change: in `tests/test_routine_review_mappings.py`, also build the E2E catalog (visual fixture, then `run_all_initializers()`, then `upgrade_catalog_from_seed()`). Assert that every exercise an E2E spec relies on resolves the same way, with the same roles, in both catalogs. Correct the wording of risk 1.

**AR-2 (non-blocking): the default style comes from the backup-restore contract**
Plan passage: D3 step 1, "`NULL` or blank means `MISSING_STYLE` … from `utils/backup_execution_contract.py`. The comparison ignores case".
Code:
- `utils/backup_execution_contract.py:1-9` says its values are deliberately not shared with the plan page, and that changes to them go through ADR-015.
- Lines 15-16 compare "exactly: no case folding and no trimming. An empty string is a present value".
- D3 cites this module but does the opposite: blank counts as standard, and case is ignored.
Risk: a later restore-compatibility decision under ADR-015 would silently change a Workout Plan count. That couples two contracts the module keeps apart on purpose.
Change: define the review's own default in `utils/routine_review.py`, citing the column default (`utils/db_initializer.py:210`) and the route default (`routes/workout_plan.py:865`). The criterion-3 test stays as the pin.

**AR-3 (non-blocking): the evaluation script sets environment variables, but tests also import it**
Plan passage: D4 step 1 sets `HT_RUNTIME_DIR` and `DB_FILE` "before importing `utils`". Separately, `tests/test_routine_review_evaluation.py` tests the selection rule, the scorer and the zero-errors result from `scripts/evaluate_routine_review.py`.
Code:
- `utils/config.py:22` reads `DB_FILE` once, at import. Under pytest, `utils` is already imported, so setting the variable has no effect.
- If the assignment sits at the top of the module, importing it leaks both variables into the pytest worker. That changes the runtime root (backups, logs) and the TESTING check in `init_runtime()` (`utils/runtime_init.py:52-78`) for every later test in that worker.
Risk: tests that pass or fail depending on file order, and stray files written under `artifacts/routine-review-eval/` during pytest.
Change: state that the environment assignment and every `utils` import happen inside `main()` only. Selection and scoring become side-effect-free functions. Tests point the database by assigning `utils.config.DB_FILE`, as `e2e/scripts/prepare_visual_db.py:76-92` already does.

**AR-4 (non-blocking): the criterion 10–11 numbers depend on entries the plan never pins**
Plan passage: D1 and D2 say exact entries are "used for the eight staples and for ambiguous variants". D4 step 3 and Q7 drop Weighted Pull Ups and Barbell Curl from the judged set. Sequence step 8 says "narrowing or replacing any family that produced one".
Risk: if either exercise resolves through a family, narrowing that family can change or remove its biceps role. That breaks the 3.5 and 2.0 assertions in `tests/test_routine_review_routes.py` and `e2e/volume-progress.spec.ts`. The numbers would be held up by unpinned data.
Change: give both exercises exact entries, and have `tests/test_routine_review_mappings.py` assert `resolution == "exact"` for both.

**AR-5 (non-blocking): "plan order" is not defined**
Plan passage: D1 says the read "returns rows in plan order", and the `exercises` field is "in plan order".
Code: the two existing plan readers sort differently:
- `routes/workout_plan.py:203-206` uses `exercise_order, routine, exercise`, guarded by `column_exists`.
- `utils/volume_progress.py:144` uses `routine, id`.
Risk: `automation-qa` writes the tests from Plan v2 before implementation starts, so the tests and the code can pick different orders.
Change: name the exact `ORDER BY` in D1. I suggest matching `get_workout_plan()`, because the review mirrors the table.

**AR-6 (non-blocking): the Workout Plan stylesheet has line-number and count pins**
Plan passage: D6, "All styles go in `static/css/pages-workout-plan.css`". The PR 2 gates list only Stylelint for CSS.
Code:
- `tests/test_css_wp4_4_a_baseline_contracts.py:157-159` pins the `workout-dropdowns` layer at lines 6–77 of that file.
- The same file checks the total number of `!important` declarations against Stylelint (around line 130).
- `tests/css_motion_scope.cjs:11-27` lists which selectors in this bundle may carry motion.
- `tests/test_css_cascade_contracts.py` reads the bundle about a dozen times.
Risk: inserting rules above line 77, or adding `!important` or a transition, turns these required pytest contracts red. The PR 2 gate list would not catch that before `/verify-suite`.
Change: append the review rules after the layer block, with no `!important` and no motion (or register the motion on purpose). Add those three test files to PR 2's targeted gates.

Checked and found sound: module boundaries; no new blueprint (pin of 13 holds); no schema change; the `db=None` read pattern; response contract; logging; no normalization needed; no `utils/__init__.py` re-export; packaging (criterion 35 does not arise); the front-end hooks (tab state updates before `onRoutineTabSelect`; set edits and swaps notify after the server responds; remove and clear notify before re-render; `api.get` supports `retries`); ADR-016 is the next free number.
Not checked: whether the two catalogs differ for the three exercises (no SQL run); which staples have blank equipment in the seed — the fixes list also names Face Pull, Incline Dumbbell Press and Lateral Raise; the contents of the extended E2E specs; generator determinism beyond `random.uniform` at `utils/plan_generator.py:514`; the ADR-009 text; quality-gate routing. No tests run.

### test-strategist (agent `a486f452dfe30e1f8`) — Verdict: blocking on TS-1 and TS-2; sound with the non-blocking changes once those are fixed

**TS-1 — blocking. The evaluation script's `select` step has no guard against the owner's real database.**
- Plan passage: D4 steps 1–2. They point `HT_RUNTIME_DIR` and `DB_FILE` at scratch "before importing `utils`", then call `generate_starter_plan(persist=True, overwrite=True)` and clear the plan between runs. The plan states "The script never opens `data/database.db`".
- Test or gate: no traceability row or test covers this promise.
- Why it blocks: Step 3 runs this script in the shared main checkout, where `data/database.db` is the owner's live plan. `utils.config.DB_FILE` is fixed at import time from the environment (`utils/config.py:22`). After that, nothing checks where writes go. One import-order mistake would delete the owner's routines.
- Precedents in the repo: `assert_safe_output` in `e2e/scripts/prepare_e2e_db.py:100`; the `real_app_client` refusal in `tests/conftest.py:149-157`.
- Change: Plan v2 should require a guard after the imports and before the first write. It resolves `utils.config.DB_FILE` and refuses unless the path is inside `artifacts/routine-review-eval/` and is not `data/database.db`. Add a test to `tests/test_routine_review_evaluation.py` showing the guard refuses the live path and an outside path and accepts scratch. The test should not run the generator.

**TS-2 — blocking. The browser tests run against a different catalog than the one the mappings are checked against.**
- Plan passage: Open risk 1 ("relies on the E2E server, which runs the real startup, to show Bench Press resolving"), and traceability rows 1 and 10, which use real data.
- Test or gate: E2E Functional (Chromium).
- Evidence: The functional E2E database is built from `e2e/fixtures/database.visual.seed.db` (`DEFAULT_SEED`, `e2e/scripts/prepare_e2e_db.py:38`), not from `data/catalog.seed.db`. At startup, `upgrade_catalog_from_seed()` refreshes only `movement_pattern`, `movement_subpattern`, `youtube_video_id` and `media_path` on existing rows. So six of the eight fingerprint fields (primary, secondary, tertiary, equipment, mechanic, utility) come from the visual seed. That seed has an older schema: it lacks `youtube_video_id` (`tests/test_visual_capture_contracts.py:7-14`). `test_routine_review_mappings.py` checks only the initialized `catalog.seed.db`.
- Not verified: I could not query either database, so I don't know whether the rows actually differ.
- Why it blocks: If they differ, the owner-specified UI test for criterion 10 ("3 / 3" in the drawer, "2" in the review) cannot pass with real data. That would surface only after PR 1 has merged. The only ways out would be mocking that test, which goes against the owner's intent, or tuning fingerprints to match a test fixture.
- Change: Correct open risk 1: the E2E server proves resolution on the visual-seed catalog, not on a fresh install. Add a PR 1 pytest that builds a database with `prepare_e2e_db.prepare()` into a temporary directory and runs the startup initializers and the catalog upgrade. It should assert that Bench Press, Weighted Pull Ups and Barbell Curl resolve through exact entries, and that 4 Weighted Pull Ups sets give 3.0 planned biceps sets on `/api/volume_progress` against a Basic target.

**TS-3 — non-blocking. Tests should use one initialized catalog, not raw seed rows.**
- Plan passage: Sequence step 2 says tests use "catalog rows copied from the seed". The Artifacts row for `tests/test_routine_review.py` says "an initialized seed catalog", and D2 warns against using the raw seed.
- Problem: In the raw seed, equipment is blank for staples that `KNOWN_EXERCISE_METADATA_FIXES` fills at startup (`utils/db_initializer.py:26-49`); the plan names Bench Press, Barbell Row, Cable Fly and Barbell Curl. Route tests for criteria 1 and 11 built from raw rows would pin the wrong fingerprints and fail against correct mappings.
- Change: Use one fixture that provides the initialized catalog to every test needing real catalog rows (routes, mappings, evaluation), and say where it lives. One option is to reuse `real_app_client` (`tests/conftest.py:116-177`). It follows the fresh-install path, which skips the catalog upgrade. State whether that path or "`run_all_initializers()` + `upgrade_catalog_from_seed()`" is the reference.

**TS-4 — non-blocking. Scope and authorship of `tests/test_routine_review_evaluation.py`.**
- Plan passage: the Artifacts row ("the judged-set rule … whether the report matches"), traceability rows 24–26, and Sequence step 2.
- (a) Don't re-run `select` in this test. Validate the committed `judged_set.json` instead: 32 distinct exercises, no staples, no Weighted Pull Ups or Barbell Curl, and bucket counts that agree with the recorded rule. A re-run would mean 270 generator runs and would change process environment variables under conftest's patched `utils.config.DB_FILE`. It would also fail unrelated future PRs that touch `utils/plan_generator.py`. Don't pin `seed_catalog_sha256` against the live seed either.
- (b) Test the first-run rules directly. Add unit tests that `evaluate --first-run` refuses when the section already exists, and that later runs copy the section byte for byte. Row 26 currently checks only that the section is present.
- (c) Name authors for the unassigned tests. No step writes `tests/test_routine_review_mappings.py`, `tests/test_routine_review_evaluation.py`, the pytest half of criterion 10, or the unit case for criterion 27. Name who writes each and when. Under Option A, tests that read the labels must not be in the mapping author's hands before step 7.

**TS-5 — non-blocking. PR 1's targeted pytest list is incomplete, and D2 cites the wrong test.**
- Plan passage: Expected gates, PR 1, first bullet; D2 "Runtime safety".
- Missing from the list: the Route/API derivation also requires the tests that search finds for `routes.workout_plan` or `workout_plan_bp`: `tests/test_workout_plan_service.py`, `tests/test_superset_service.py` and `tests/test_replace_exercise.py` (these run subprocess import-order checks on `routes.workout_plan`, which gains a new import); `tests/test_priority7_error_handling.py`, `tests/test_program_backup.py` and `tests/test_harness_isolation.py`.
- Wrong citation: `test_factory_does_no_logging_setup_or_database_work` runs after the module-scoped `app_module` fixture has already imported `app` (`tests/test_app_factory.py:72-88, 264-287`). It cannot see import-time work. The tests that do are `tests/test_real_app_db_isolation.py` and `tests/test_runtime_init.py`, through `stage_probe_installation` (`tests/app_factory_support.py:74-86`).
- New boundary tests: copy the pattern in `tests/test_workout_plan_service.py:149-178` (import in either order, and no import from `routes`). Add a syntax-tree check that `utils/routine_review.py` imports none of `utils.volume_progress`, `utils.effective_sets`, `utils.weekly_summary` or `utils.session_summary`. Without it, D3's claim and ADR-016 have no test.

**TS-6 — non-blocking. The `/verify-suite` browser step fails by construction.**
- Problem: The skill runs plain `npx playwright test --project=chromium` (`.claude/skills/verify-suite/SKILL.md:11`). That runs the three visual specs against the functional seed, where they fail; a local run on 2026-08-23 had 63 failures.
- Change: Use `npm run test:e2e` as the green evidence. It runs the functional seed first, then the three visual specs with `PW_VISUAL_SEED=1`. If `/verify-suite`'s own command is run, compare its failure list with the same command on `main`; don't report it as green.

**TS-7 — non-blocking. Mocked responses can drift from the real response.**
- Plan passage: traceability rows 1, 7, 8, 9 and 20 test rendering only against hand-written payloads, so a change to the server's response would leave those tests green.
- Change: Have `tests/test_routine_review_routes.py` pin the exact key sets from the D1 table: `data`, `scope`, `not_counted`, `unresolved`, `muscles[]`, `contributions[]`, `exercises[]`, `roles`, `excluded[]` and `unsupported_format[]`. Keep the E2E mock payloads in one JSON fixture under `e2e/fixtures/`, and add a pytest that checks it against a real `review_rows()` result.

**TS-8 — non-blocking. The late-response tests for criteria 17–18 can pass without testing anything.**
- Problem: The assertion can run before the held response is released and processed. And if the held response's body matches the newer one, a wrong replacement would be invisible.
- Change: Make the held body visibly different. Release it, wait for `page.waitForResponse` plus a deterministic settle signal (for example a double `requestAnimationFrame`), then assert. Prove each test fails with the ticket check removed, as `.claude/rules/testing.md` requires. Use no `waitForTimeout`; hard waits are pinned per file in the inventory.

**TS-9 — non-blocking. The criterion 20 failure test will trip the console guard.**
- Problem: `workout-plan.spec.ts` and `accessibility.spec.ts` use `console-guard.ts`, which fails on any console error. A mocked 500 produces two: Chromium's "Failed to load resource: the server responded with a status of 500 (Internal Server Error)", and `[req_…] API Error:` from `static/js/modules/fetch-wrapper.js:237, 274`, which logs even with `showErrorToast: false`.
- Change: Add anchored allowlist entries scoped to the criterion 20 block and the Retry-by-keyboard block. The precedent is `e2e/workout-plan.spec.ts:855-868` and `:1962-1970`.

**TS-10 — non-blocking. Name the accessibility states that are scanned (criterion 31).**
- Problem: The functional seed wipes the plan, so scanning "with the review open" without setup scans only the empty state.
- Change: Scan these states in light and dark: a mocked populated review with a lower bound, the incomplete marker, the not-counted line, the excluded and unsupported lists, and one exercise detail open; and the error state with Retry. The keyboard path should include opening an exercise detail. The existing route scan (`e2e/accessibility.spec.ts:1047-1065`, `workout_plan:dark: []`) already covers the closed toggle.

**TS-11 — non-blocking. Corrections to PR 2's gate list.**
- (a) Pyright: run the baseline diff unconditionally. PR 2 always edits `tests/test_vitest_inventory_contracts.py`, and QUALITY_GATE requires the diff whenever any `.py` file changes.
- (b) CSS contract tests: these read `pages-workout-plan.css` directly. Run them before the long gate: `tests/test_css_cascade_contracts.py` (`:948-985`): no `!important` beyond the three pinned, no empty rules, no `.routine-tab(-btn)` selector; `tests/test_css_wp4_4_a_baseline_contracts.py:157-159`: pins the layer span at lines 6–77, so new rules must be appended after it; `tests/test_css_motion_redesign_contracts.py`; `tests/test_visual_selector_contracts.py`.
- (c) Commit before full pytest: `tests/test_css_theme_dark_p3_audit_contracts.py::test_this_packet_wrote_no_production_css` (`:633-640`) fails on any uncommitted `static/css` change.
- (d) Missing specs from the feature map: `e2e/validation-boundary.spec.ts`, `e2e/error-handling.spec.ts` and `e2e/api-integration.spec.ts`.
- (e) Criterion 30 evidence: `tests/test_playwright_shard_launcher_contracts.py:67` pins the size of the required list, not "no spec file added". Add a `git diff --diff-filter=A` check showing no new `*.spec.ts`.

**TS-12 — non-blocking. Corrections to the visual re-baseline procedure (criterion 33).**
- (a) Linux: the `generate` mode has no `-g`. It updates all three specs (`.github/workflows/deep-gate-visual.yml:150-158`). The owner picks files from the uploaded artifact, then a `compare` dispatch on the branch must pass.
- (b) Windows CI check: `Visual Regression (Windows baselines)` is not required for merge, but it is in `RELEASE_EXPECTED_CONTEXTS` (`scripts/release_gate.py:57-65`). Require it green on PR 2, or the next release gate is blocked.
- (c) Windows thumbnails: the 15 win32 thumbnail captures have no CI path. Record the local run as their only evidence.

**TS-13 — non-blocking. Strengthen `tests/test_routine_review_owner_check.py`.** Add cases for: the exit code (0 only when every unresolved exercise is accepted; this is criterion 37); rejecting a response that lacks `mapping_version` or `unresolved`; a syntax-tree check that the script imports nothing from `app`, `routes` or `utils` (D5's claim); one real `/api/routine_review` body from the Flask test client, so a renamed field fails pytest rather than the owner's terminal.

**TS-14 — non-blocking. A Vitest comment's assumption stops being true.** `static/js/modules/__tests__/exercises.test.js:41-46` says the only `volume-affecting-change` listener is debounced, so call order "is not observable". The review's undebounced listener makes it observable (the plan's open risk 4). PR 2 should update the comment and decide whether any relation it describes becomes a contract. A comment-only edit leaves case identities unchanged.

Required gates the test-strategist derived (fold into Plan v2's Expected gates):
- PR 1 pytest: the five new `tests/test_routine_review*.py` files; `tests/test_workout_plan_routes.py` and `tests/test_app_factory.py`; the search-derived files in TS-5; `tests/test_real_app_db_isolation.py` and `tests/test_runtime_init.py`; the five suites criterion 22 relies on, plus `tests/test_volume_splitter_api.py`, `tests/test_effective_raw_parity.py` and `tests/test_weekly_summary.py`. E2E: no change-type row requires one. Other: `/verify-suite` read as in TS-6; regenerate the test inventory and run `--check`; the Pyright baseline diff. Reviewers: `code-reviewer` and `product-risk-reviewer`.
- PR 2 pytest: `tests/test_vitest_inventory_contracts.py`; the CSS contract tests in TS-11(b); full pytest after the CSS commit. Vitest: `npm run test:js`. E2E: `workout-plan`, `exercise-interactions`, `superset-edge-cases`, `ui-hardening`, `volume-progress`, `accessibility`, `empty-states`, `validation-boundary`, `error-handling`, `api-integration`; `npm run test:e2e`; the desktop-contract spec with `PW_VISUAL_SEED=1`; `visual.spec.ts` and `visual-baseline-thumbnails.spec.ts` with `PW_VISUAL_SEED=1`. Other: Stylelint on `static/css/pages-workout-plan.css`; regenerate the inventory; the Pyright diff; the Linux generate and compare runs.
Existing coverage confirmed: `EXPECTED_BLUEPRINTS` pinned at 13 (`tests/test_app_factory.py:41-55, 125`); required spec list pinned at 25 (`tests/test_playwright_shard_launcher_contracts.py:67`); Vitest literals in `tests/test_vitest_inventory_contracts.py:63-83` (297 cases, 17 files); "returns to All" at `e2e/workout-plan.spec.ts:1745`; the page-width fit loop at `e2e/workout-plan.spec.ts:3105`; `scanCleanState` at `e2e/accessibility.spec.ts:1067`.
Conftest notes: a module-scoped initialized-catalog fixture needs `--dist loadfile` under xdist; in `e2e/fixtures.ts` only an `API_ENDPOINTS` entry is added.
Known reds: `e2e/program-backup.spec.ts:79` appears only in full Chromium runs; under `-n 8`, three Volume fixture cases can fail through an `app.log` rotation race — re-run them alone before treating a failure as real.
Not checked: neither database was queried; no tests, Vitest, Playwright or inventory generator were run; #871, #794 and the owner's plan were not read; architecture claims beyond their test impact; live branch protection; how long 270 plan generations take.

### product-risk-reviewer (agent `a45a50369bdcf9752`) — Verdict: blocking on PR-1 only; everything else sound with changes

**PR-1 (blocking): D5 "Fixes", D7 PR 2 row, PR 2 Artifacts row, Sequence step 13 and Q6. The PR 2 mapping diff shows which exercises are on the owner's plan.**
- Rule at risk: criteria 29 and 37 ("Decisions about individual exercises on it stay local") and the local-first stance. The repository is public.
- What the plan says: D5 says fixes are batched into PR 2 and "nothing ever describes them as coming from his plan". But the planning document becomes public in PR 1 ("new (tracked)"), and it says three times that PR 2 contains "any mapping fixes from the owner's check".
- Risk: PR 1 merges before the owner's check, so anyone who diffs PR 2's `utils/routine_review_mappings.py` against PR 1 can see which exercises on the owner's plan were unresolved and that he chose to fix them. The evaluation report has the same problem. After the PR 2 re-run it lists "the families narrowed or replaced since the first run", so its closing line ("nothing in the report comes from the owner's plan") becomes misleading.
- Fix: Reword Q6 to say plainly that a PR 2 mapping diff publicly identifies those exercises as being on his plan. Offer the alternative that does not disclose them: fold each requested fix into a wider pass over its whole family or movement-pattern bucket, so the diff cannot single them out, or leave them unknown and accepted. Remove "from the owner's check" from the tracked text, and qualify the report's closing line.

**PR-2 (non-blocking): "credit" and "direct" already mean something else in shipped copy.**
- Plan passages: the proposed wording ("Direct — 1 credit per set") and ADR-016 in the Artifacts table.
- Rule at risk: terminology drift (charter item 4).
- Evidence: `templates/partials/_summary_panels.html:46` says: "Raw Sets are planned sets credited to each muscle. Total credits the primary muscle at 100%, secondary at 50% and tertiary at 25%. Credits add when one muscle appears in several roles. Direct Only counts primary sets at 100%." `_volume_controls.html:6-8` and ADR-009 ("credited the sum") use the same meaning.
- Risk: Routine Review credits do not add across roles, and its "direct" is a reviewed role, not the catalog's primary column. Weighted Pull Ups, the criterion-10 test exercise, lists biceps in two roles (confirmed Lats / Biceps / Biceps in `data/catalog.seed.db`). That is exactly where the two definitions disagree: the summary pages' Total mode gives 3.0 and the review gives 2.0. The approved two-methods line names only Volume targets.
- Fix: Add a Gate 1 question showing the owner this overlap. Have ADR-016 define Routine Review credits against ADR-009's additive "credited" and against "Direct Only". Leave existing summary copy alone; changing it is out of scope.

**PR-3 (non-blocking): Session Summary already shows planned per-muscle volume per routine.**
- Plan passages: the Goal, ADR-016, and the PR 1 migration note.
- Rule at risk: workflow ownership (charter item 5; CLAUDE.md §1 core workflows).
- Evidence: `docs/product/APP_FLOW.md:506-527` describes Session Summary as "The same volume picture, grouped by routine". It has a Routine filter and its volume comes from `user_selection` (`utils/session_summary.py:26-48`).
- Risk: One routine now gets a per-muscle breakdown on both Plan and Analyze, with different numbers. ADR-016 and the migration note only distinguish Volume targets, so a later "consolidation" could merge the review into Session Summary, or the reverse, with nothing on record saying not to.
- Fix: Have ADR-016 and the PR 1 migration note name Weekly Summary and Session Summary (Raw, Effective, Total / Direct Only) as existing views of planned volume that the review sits beside and does not replace. Cross-reference them in the new APP_FLOW row.

**PR-4 (non-blocking): the migration note gives only one of the two differences between the counts.**
- Plan passages: the D7 PR 1 migration note and ADR-016.
- Rule at risk: the refactor invariant's migration notes (CLAUDE.md §1).
- Evidence: `aggregate_planned_sets()` (`utils/volume_progress.py:298-345`) has no execution-style or utility filter. Volume targets therefore counts EMOM and AMRAP rows and Mobility/Recovery rows. The review excludes them.
- Risk: After the criterion-5 change to EMOM, the review drops the sets while the drawer still counts them. The note explains only the 1 / 0.5 versus 1 / 0.5 / 0.25 weights, so this second difference would look like a defect.
- Fix: Add the format and utility exclusion to the PR 1 note and ADR-016, with criterion 5 as the worked example (drawer unchanged, review drops the row's sets).

**PR-5 (non-blocking): muscle display names are not specified (D6 "Numbers"; the wording table).**
- Rule at risk: terminology and the browser-wide Simple/Scientific naming setting.
- Evidence: `APP_FLOW.md:216-235` says that setting "applies on every page" and lists the surfaces that follow it. The drawer shows raw `BASIC_MUSCLE_GROUPS` strings such as "Front-Shoulder" (`plan_volume_panel.js:64`), while the Plan table uses the naming-mode labels.
- Risk: In Scientific mode the Plan table and the review would name the same muscle differently on one page. The plan never says which convention the review follows.
- Fix: State that the review shows Basic group names exactly as the drawer does, in both modes, so criterion 10 compares row for row. Add the review and the drawer to APP_FLOW's naming-mode section as surfaces that do not follow the toggle, or let the owner choose the other way at Gate 1.

**PR-6 (non-blocking): the wording table has no per-muscle or contribution row text.**
- Rule at risk: Effective vs Raw clarity. Credits are a weighted count and should not appear as a bare number next to set counts.
- Risk: If "Biceps 2" appears without a unit beside the drawer's "3 / 3", it reads as sets.
- Fix: Add proposed copy for the muscle row ("Biceps — 2 credits", "at least 2 credits") and the contribution row ("Weighted Pull Ups · 4 sets · indirect · 2 credits"). That keeps the unit visible and puts raw sets next to each credit.

**PR-7 (non-blocking): D2 resolution order, Open risk 2 and D5. On the owner's own install, catalog drift can only be accepted, never fixed.**
- Rule at risk: the single-user stance and criterion 37's "fixed or explicitly accepted".
- Evidence: `CATALOG_OWNED_COLUMNS` (`utils/catalog_upgrade.py:55-60`) refreshes only movement pattern, subpattern and media. Muscle, equipment, mechanic and utility are user-owned and never refreshed.
- Risk: A staple whose values on the owner's install differ from today's seed (an older seed, or his own edit) shows "mapping unavailable" on the only real install. D2 keys one fingerprint per name, so there is no fix path. Also, `resolution: none` and the owner check's "no mapping" do not separate "entry exists, fields differ" from "no entry", so he cannot tell which case he is deciding on.
- Fix: Have the owner check report a fingerprint mismatch separately, giving the differing field names but not their values. Decide in Plan v2 whether an entry may carry more than one reviewed fingerprint, and note the disclosure implication from PR-1.

**PR-8 (non-blocking): criterion 9 is narrowed without asking the owner.**
- Plan passages: D2, Role row ("implicit reviewed zero: it is scored but not shown").
- Rule at risk: owner-signed criterion 9 ("a muscle with a reviewed zero ... is stated there in words").
- Risk: Under the plan, only zeros for muscles the catalog names are stated. Other reviewed zeros are silent. That is a sensible reading, but the owner never approved it.
- Fix: Add the narrowing to the Gate 1 questions or to traceability row 9 so the owner confirms it.

Confirmed in code: `get_volume_progress()` uses additive 1 / 0.5 / 0.25 (3.0 for the worked example); `BASIC_MUSCLE_GROUPS` has 18 entries and `COARSE_TO_BASIC` rolls "Shoulders" to Front-Shoulder; `MISSING_STYLE` is "standard"; the generator matrix values match and it calls unseeded `random.uniform`; set edits and swaps send `workout-plan:volume-affecting-change`; execution-style saves refresh through `fetchWorkoutPlan()` to `renderWorkoutPlan()`; `onRoutineTabSelect` runs after the selected tab is updated; the template IDs exist; ADR-016 is the next free ADR number; no planned edit touches `utils/volume_*`, `effective_sets.py`, the summaries or `utils/_fatigue/**`, resumes parked fatigue or calibration work, or adds auth, sync or telemetry.
Not checked: seed values for the other staples and the two utility-label exercises (binary grep only); whether drag-reorder triggers a re-render; how `/api/execution_style` validates letter case; the "returns to All" characterization; the issue bodies; test selection, SQL, Pyright and packaging.

### manager (not a reviewer) — findings recorded at step 3

**M-1: criterion 22 names "Session Summary goldens", and none exists.** There is no Session Summary golden file; the only golden tests are `tests/test_weekly_summary_golden.py` and `tests/test_fatigue_golden.py` (manager, read-only query 2026-12-07). The plan reads the criterion as covering the Session Summary suites. A Gate 1 question asks the owner to confirm that reading; Section 0 is not edited.

**M-2: catalog comparison facts** (manager, read-only query 2026-12-07). The manager compared `data/catalog.seed.db` (the shipped seed) with `e2e/fixtures/database.visual.seed.db` (the E2E fixture) as raw files: 1,897 rows each, 1,896 names in common.
- They differ in 1,105 (exercise, field) pairs over the eight fingerprint fields: primary muscle 634, movement pattern 454, equipment 16, secondary 1. Mechanic, utility, tertiary and subpattern do not differ.
- All 634 primary differences but one are a blank in the fixture where the seed has a value: 501 are `Unassigned` in the seed and 133 are a real muscle. One exercise has different muscles in the two files.
- Correction to Plan v1's D2 and open risk 1: the shipped seed already has equipment for the staples (Bench Press `Barbell`, Cable Fly `Cables`, and so on). The blanks are in the E2E fixture, and `KNOWN_EXERCISE_METADATA_FIXES` fills them at startup there. That list holds more names than the four Plan v1 gives.
- For the exercises the browser tests rely on, Bench Press and Barbell Curl differ only by that blank equipment, which the startup fix fills. Weighted Pull Ups is identical in both files: `Latissimus Dorsi / Biceps / Biceps`, equipment `Plate`, utility `basic` in lower case (Dumbbell Press has utility `Basic`). So the mismatch TS-2 feared does not hold for those three **after startup**, but nothing tests it yet.
- `generate_starter_plan(persist=False)` returns the generated plan without writing. With `persist=True, overwrite=True` it deletes from `user_selection` **and `workout_log`** for the routine family (`_delete_routine_family`, `utils/plan_generator.py:800`). Generation itself only reads the catalog.

---

## Response matrix

*Every finding has a row. The dispositions are the manager's step-3 proposals, written here by `product-manager`. The owner confirms or changes them at Gate 1. None is deferred and none is rejected.*

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| AR-1 — the browser tests run on the E2E fixture catalog, not the shipped one | architecture-reviewer | accept, merged with TS-2 | Open risk 1 corrected. D8 adds `build_e2e_catalog()`. `tests/test_routine_review_mappings.py` asserts that every exercise a browser test relies on resolves through the same entry, with the same roles, in the reference catalog and the E2E catalog. The D4 report gives the number of shipped entries that do not match on the E2E catalog (with PR-7). |
| AR-2 — the default style is borrowed from the restore contract | architecture-reviewer | accept | D3 step 1 defines `REVIEW_DEFAULT_STYLE = "standard"` in `utils/routine_review.py`, citing `utils/db_initializer.py:210` and `routes/workout_plan.py:865`. A stored `NULL` reads as standard. A stored value counts as standard only when it equals `"standard"` exactly, the same exact comparison the route makes against its valid styles (`routes/workout_plan.py:875-876`). Any other value, including `''`, is an unsupported format. The D8 syntax-tree test forbids importing `utils.backup_execution_contract`. |
| AR-3 — the evaluation script's environment variables leak into pytest | architecture-reviewer | accept, merged with TS-1 | D4 "Script safety": the environment assignment and every `utils` import happen inside `main()` only. Selection, scoring, hashing and report rendering are side-effect-free functions. Tests point the database by assigning `utils.config.DB_FILE`. |
| AR-4 — the criterion 10–11 numbers rest on unpinned entries | architecture-reviewer | accept | D2 gives Weighted Pull Ups and Barbell Curl exact entries. The mappings test asserts `resolution == "exact"` for both, and for the eight staples, in both catalogs. |
| AR-5 — "plan order" is undefined | architecture-reviewer | accept | D1 "Read" uses `ORDER BY us.exercise_order, us.routine, us.exercise` when `column_exists(db, "user_selection", "exercise_order")`, otherwise `ORDER BY us.routine, us.exercise`. These are the clauses and the guard `get_workout_plan()` uses (`routes/workout_plan.py:184-206`). |
| AR-6 — the stylesheet has line-number and count pins | architecture-reviewer | accept, merged with TS-11(b) | D6 "Layout and style": the review's rules are appended after the `workout-dropdowns` layer block (lines 6–77), with no `!important`, no motion, no empty rule and no `.routine-tab` selector. The CSS contract tests join PR 2's targeted gates. |
| TS-1 — the evaluation script has no guard against the owner's live database | test-strategist | accept (blocking; addressed in v2; recheck 2026-12-08: cleared) | D4 "Script safety": generation uses `persist=False` and is fed to `review_rows()`, so no plan or log row is ever written. The environment and imports are set inside `main()`. `assert_scratch_database()` runs after the imports and before any database work. `tests/test_routine_review_evaluation.py` tests that it refuses the live path, refuses an outside path and accepts scratch, without running the generator. |
| TS-2 — the browser tests use a different catalog | test-strategist | accept (blocking; addressed in v2; recheck 2026-12-08: cleared) | Everything in AR-1, plus a test in `tests/test_routine_review_routes.py`: four Weighted Pull Ups sets, copied from the E2E catalog, give 3.0 planned biceps sets on `/api/volume_progress` against a Basic target and 2.0 biceps credits on `/api/routine_review`. The manager's query (M-2) shows the three exercises agree after startup; this test makes that a pin. |
| TS-3 — tests should share one initialized catalog | test-strategist | accept | D8 adds `tests/routine_review_support.py`. Its `build_reference_catalog()` follows the fresh-install path (a seed copy, then `run_all_initializers(force_base=False)`), and that is the reference. Its `build_e2e_catalog()` builds the second catalog. Each test module builds them once through module-scoped fixtures. The raw-seed wording is corrected per M-2. |
| TS-4 — scope and authorship of the evaluation test | test-strategist | accept (a), (b), (c) | (a) The test validates the committed `judged_set.json`; it does not re-run `select` or pin the seed hash. (b) Unit tests cover the `--first-run` refusal and the byte-for-byte copy-forward. (c) The D8 authorship table names an author and a step for every test file. Tests that read the labels contain no labels, and the mapping author does not write or edit them before step 7. |
| TS-5 — PR 1's targeted list is incomplete, and D2 cites the wrong test | test-strategist | accept | The PR 1 gate list is completed. D2 now cites `tests/test_real_app_db_isolation.py` and `tests/test_runtime_init.py` for import-time work. D8 adds subprocess import-order tests and a syntax-tree import check. |
| TS-6 — the `/verify-suite` browser step fails by construction | test-strategist | accept | Confirmed in `package.json`: `test:e2e` runs `scripts/run-playwright.ps1`, which runs every functional-seed spec and then the three visual-seed specs with `PW_VISUAL_SEED=1`. `npm run test:e2e` is the green evidence. A plain `/verify-suite` Chromium run is compared against `main` and never reported green. |
| TS-7 — mocked responses can drift from the real one | test-strategist | accept | D1 lists the exact key sets, and the route tests pin them. PR 2 keeps every browser mock in `e2e/fixtures/routine-review-mocks.json`, and a pytest compares each mock's key sets and value types with a real `review_rows()` result. |
| TS-8 — the late-response tests can pass without testing anything | test-strategist | accept | D6 adds a `data-review-handled` counter as the settle signal. Held response bodies are visibly different. Each test is shown to fail with the ticket check removed. No `waitForTimeout`. |
| TS-9 — the failure test trips the console guard | test-strategist | accept | Anchored allowlist entries, scoped to the criterion-20 block and the Retry-by-keyboard block, following `e2e/workout-plan.spec.ts:855-868` and `:1962-1970`. |
| TS-10 — the scanned accessibility states are not named | test-strategist | accept | Traceability row 31 names the states. The bar is zero violations, and nothing is added to `AXE_REGISTER`. D6 now defines the exercise-detail disclosure that the scan and the keyboard path open. |
| TS-11 — corrections to PR 2's gate list | test-strategist | accept (a)–(e) | The Pyright diff runs unconditionally. The CSS contract tests are targeted. CSS is committed before full pytest. Three specs are added. A `git diff --diff-filter=A` check provides the criterion-30 evidence. |
| TS-12 — corrections to the visual re-baseline procedure | test-strategist | accept (a)–(c) | The Linux generate run updates all three specs; the owner picks files from the artifact, and then a compare dispatch must pass. `Visual Regression (Windows baselines)` must be green on PR 2. The local win32 thumbnail run is recorded as the only evidence for those 15 captures. |
| TS-13 — strengthen the owner-check tests | test-strategist | accept | D5 tests cover the exit code, the rejection of a body that lacks `mapping_version` or `unresolved`, a syntax-tree check (no import from `app`, `routes` or `utils`), and one real body from the Flask test client. |
| TS-14 — a Vitest comment's assumption stops being true | test-strategist | accept | PR 2 updates the comment at `static/js/modules/__tests__/exercises.test.js:41-46`. The new comment says the review's listener is not debounced and that the review's correctness rests on its ticket, not on call order. No relation in that comment becomes a contract. The edit is comment-only, so no case identity changes. |
| PR-1 — mapping diffs after PR 1 reveal what is on the owner's plan | product-risk-reviewer | accept (blocking; addressed in v2 by a changed procedure; recheck 2026-12-08: cleared on the reviewer's stated condition, a five-entry floor counted on what a pass changes, which is applied) | D5 and the Sequence move the first owner check to the PR 1 branch: it runs locally after the first evaluation run and before anything is pushed. A fix for an exercise on the owner's plan is a bucket-wide reviewed pass; otherwise the exercise stays unknown and accepted. No tracked text ties a mapping change to the owner's plan. The report's closing line becomes "No number in this report is computed from the owner's plan." Q6 is reworded. **Not fully carried out:** Plan v1 above is kept verbatim as the reviewed record, so the phrase PR-1 asks to remove ("fixes from the owner's check") still appears there (v1 D5, the D7 PR 2 row, the PR 2 Artifacts row and step 13). Plan v2 supersedes it, and Q6 asks whether the committed copy of this document keeps v1 verbatim. |
| PR-2 — "credit" and "direct" already mean something else | product-risk-reviewer | accept | ADR-016 defines a Routine Review credit, and the direct and indirect roles, against ADR-009's additive "credited" and against "Direct Only". Existing summary copy is unchanged. Q9. |
| PR-3 — Session Summary already shows planned per-muscle volume by routine | product-risk-reviewer | accept | ADR-016, the PR 1 migration note and the new `APP_FLOW.md` row name Weekly Summary and Session Summary as existing views that the review sits beside and does not replace. |
| PR-4 — the migration note gives only one of the two differences | product-risk-reviewer | accept | The PR 1 note and ADR-016 state that Volume targets counts EMOM, AMRAP and Mobility/Recovery rows and the review does not, with criterion 5 as the worked example. |
| PR-5 — muscle display names are not specified | product-risk-reviewer | accept | D6: the review shows the drawer's Basic group names in both naming modes. The `APP_FLOW.md` naming section lists the drawer and the review as surfaces that do not follow the toggle. Q11. |
| PR-6 — the muscle and contribution rows show no unit | product-risk-reviewer | accept | The wording table adds a muscle row, a lower-bound row and contribution rows, with "credits" and the sets visible. |
| PR-7 — catalog drift on the owner's install can only be accepted | product-risk-reviewer | accept | D1 adds `mismatch_fields`. D2 lets an entry carry more than one reviewed fingerprint. D5 prints "catalog fields differ" with the field names. The D4 report counts the entries that do not match on the E2E catalog. Q10. |
| PR-8 — criterion 9 is narrowed without asking the owner | product-risk-reviewer | accept, as a Gate 1 question | Q12. Traceability row 9 cites it. |
| M-1 — there is no Session Summary golden | manager | accept, as a Gate 1 question | Q13. The PR 1 gates read criterion 22 as the Session Summary suites plus the Weekly Summary golden. |
| M-2 — catalog comparison facts | manager | accept | D2 and Open risk 1 are corrected: the shipped seed has the staples' equipment, and the blanks are in the E2E fixture. D4 generation uses `persist=False`. |

### Blocking-finding recheck

*The same two reviewers were resumed on 2026-12-08 to re-read Plan v2: `test-strategist` (`a486f452dfe30e1f8`) for TS-1 and TS-2, and `product-risk-reviewer` (`a45a50369bdcf9752`) for PR-1. Their points are recorded as the manager relayed them. The R- IDs label the recheck points, and Plan v2 carries each one where the table below says.*

**test-strategist (`a486f452dfe30e1f8`) — Verdict: cleared. TS-1 is cleared, TS-2 is cleared, and nothing new is blocking.**

TS-1:
- `persist=False` writes nothing. `persist()` returns `{}` when `persist` is false (`utils/plan_generator.py:1369-1370`), and `_add_persistence_result` skips it (`:1522-1532`). The generator only reads: the catalog at `:431`, and `user_selection` at `:1179` only in merge mode, which is off by default.
- The guard checks the right variable. `utils.config.DB_FILE` is read once at import (`utils/config.py:22`), and every default `DatabaseHandler()` reads that attribute at call time (`utils/database.py:299`, `:258`).
- "Would the planned guard test catch a misdirected database? No. The test only checks the guard function's yes/no answer. It still passes if `main()` never calls the guard, calls it too late, or checks a different value than the one the database code uses." Not blocking with `persist=False`.
- Hardening (non-blocking):
  - (R-TS-a) Make the order explicit: guard, then seed copy, then initialize, all on the one guarded path, in a single function. Test it with a path outside scratch and assert that no file is written.
  - (R-TS-b) Guard the second catalog's output path too. `prepare()` empties user-state tables on whatever path it is given, and its own `assert_safe_output` runs only in that script's `main()` (`e2e/scripts/prepare_e2e_db.py:62-87, 100`).
  - (R-TS-c) Wording: `DB_FILE` must name a database file inside the scratch directory, not the directory itself.

TS-2:
- `prepare()` can be called inside pytest, provided `DB_FILE` is saved before the call and restored in a `finally`: `apply_migrations()` reassigns `utils.config.DB_FILE` and never puts it back (`e2e/scripts/prepare_visual_db.py:83-84`). The import also leaves `e2e/scripts` on `sys.path`.
  - (R-TS-d) Recommended instead: the existing pattern in `tests/test_visual_capture_contracts.py:82-117`, which runs the seeder as a subprocess into a module-scoped temporary file, and `:359-383`, which runs the upgrade on a copy with `DB_FILE` assigned through monkeypatch.
  - (R-TS-e) `copy_catalog_rows` should copy only the columns both databases share.
- The catalog upgrade on the reference catalog. The seed has no `catalog_version` table (pinned by `tests/test_catalog_seed.py:58-60`), so the upgrade runs on every fresh install at its second launch; the reference is the first-launch state. Among the fingerprint fields, the upgrade can change only movement pattern and subpattern, and only for seed rows with an empty-string pattern, or with a blank pattern and a non-NULL subpattern.
  - (R-TS-f) Add a pin to `tests/test_routine_review_mappings.py`: build the reference catalog, copy it, run the upgrade and then the initializers on the copy, and assert that all eight fingerprint fields are unchanged for every row.

New in v2:
- (R-TS-g) Outside pytest, `initialize_database()` returns immediately on its second call in one process (`utils/db_initializer.py:566-577`); pytest bypasses this through `TESTING=1`. The evaluation script builds two catalogs in one process, so the second would get no normalization, equipment fixes or pattern filling. That inflates the drift count, and it would corrupt the complete and partly counts if the reference were built second. Fix: build each catalog with `run_all_initializers(force_base=True)`, or each in its own process. No pytest catches this.
- The `data-review-handled` counter is sound.
  - (R-TS-h) The test reads the starting count only after the newer response has rendered and while no other request is pending. Vitest pins the increment on the dropped-response and error paths.
- The exact default-style comparison is sound.
  - (R-TS-i) Pin five cases in `tests/test_routine_review.py`: NULL, missing column, `'standard'`, `''` and `'Standard'`. Note the difference from the Plan table.

**product-risk-reviewer (`a45a50369bdcf9752`) — Verdict: still blocking on one narrow gap (PR-1 partly cleared); nothing else new is blocking.** The confirmation that followed is recorded after the table below.

Cleared: PR 2 carries no mapping change. The v2 text drops the wording and adds the no-attribution rule. The report's change list and closing line are true under the new procedure. The PR descriptions give no owner-plan counts or reasons. Q6 offers (a), (b) and (c).

Still open: "the pre-push passes can still single out one exercise".
- Sequence steps 8, 9 and 10 commit the zero-error report first, then run the owner check, then commit the owner-requested passes. GitHub keeps a PR's commit list after a squash merge, and the public Sequence says what step 10 is. D5's no-attribution claim is therefore not true of step 10 together with the commit order.
- A family keyed on (pattern, subpattern, Basic primary) can have one to three members, so a pass over that family is option (c) in practice.
- A variant fingerprint for drift on the owner's install, whose values appear in no public catalog, singles out one exercise and publishes his catalog values. It cannot be made bucket-wide.
- **Required change (R-PR-a):** a pass counts as (a) only when its unit is the movement-pattern bucket or a family with several members. A variant fingerprint qualifies only when its values come from a public catalog (the current seed or the E2E fixture) and the pass covers the bucket. Anything narrower is (c), so under the recommended answer the exercise is accepted instead. Match this in Q10.
- Recommended (R-PR-b): run the check right after step 7, as D5 already says, and make the owner-requested passes in the same tuning commits as the step-8 error fixes, or squash those commits locally before pushing while keeping the step-7 first-run commit separate.
- Plan v1's retained wording discloses nothing under v2.
- (R-PR-c) Say in D7 that any mapping pass after PR 1 goes in its own PR, never PR 2, or the exercise is accepted.
- (R-PR-d) Minor: agents working in this checkout can read `logs/app.log`. State that the new module and route never log exercise names or row values.
- Default style: criterion 3 is met (`NULL` and a missing column read as standard); the strict reading matches the Gate 0 assumption; and the app never writes `''` or `"Standard"`.
  - (R-PR-e) `renderExecutionStyleBadge()` (`static/js/modules/workout-plan-helpers.js:110-141`) shows "STD" for any value that is not exactly `amrap` or `emom`, so such a row would show STD in the table while the review lists it as unsupported. Record in D3 that the review is deliberately stricter than the badge for values the app never writes, and define the label for a blank stored value so that the unsupported row does not render with an empty label.

**Manager fact (read-only query 2026-12-08).** `data/catalog.seed.db` has 1,897 rows, none with an empty-string or NULL movement pattern, none with an empty-string subpattern, and none with a blank pattern and a non-NULL subpattern. It has no `catalog_version` table. On today's seed, therefore, the upgrade cannot change a reference fingerprint; R-TS-f keeps that true.

| Recheck point | Reviewer | Disposition | Where Plan v2 now carries it |
|---|---|---|---|
| R-TS-a — guard, copy and initialize in one function, tested with an outside path that writes nothing | test-strategist | accept | D4 "Script safety", `build_scratch_catalog()`; D8 evaluation-test row; safety-checks table. |
| R-TS-b — guard the second catalog's output path | test-strategist | accept | D4 "Script safety", `build_e2e_scratch_catalog()`; D8 evaluation-test row. |
| R-TS-c — `DB_FILE` names a file, not the directory | test-strategist | accept | D4 "Script safety", environment bullet. |
| R-TS-d — subprocess seeder plus monkeypatch, as in `tests/test_visual_capture_contracts.py` | test-strategist | accept | D8 "Catalog helper", `build_e2e_catalog()`, with the reason for the choice. |
| R-TS-e — copy shared columns only | test-strategist | accept | D8 "Catalog helper", `copy_catalog_rows()`. |
| R-TS-f — the upgrade leaves reference fingerprints unchanged | test-strategist | accept | D2 "Reference catalog"; D8 mappings-test row; safety-checks table. |
| R-TS-g — the once-per-process initialization skip | test-strategist | accept | Each catalog is built with `run_all_initializers(force_base=True)`, and the E2E seeder also runs in its own process: D2 "Reference catalog", D4 "Script safety", D8 "Catalog helper". |
| R-TS-h — settle-counter reading rule and Vitest pins | test-strategist | accept | D6 "Settle signal"; D8 "Browser-test rules". |
| R-TS-i — five default-style cases | test-strategist | accept | D3 step 1; traceability row 3. |
| R-PR-a — what counts as option (a) | product-risk-reviewer | accept (the required change; applied, and confirmed with the condition below) | D5 "Fix path"; Q6; Q10; open risks 2 and 9. |
| PR-1 confirmation condition — the five-entry floor counts the entries a pass actually changes | product-risk-reviewer | accept (added as written) | D5 "Fix path", in the sentence after the definition of option (a); Q6 option (a); Q10's recommended answer. |
| R-PR-b — check before tuning; owner-requested passes committed with the error fixes | product-risk-reviewer | accept | Sequence steps 7–10; D5 "When and where". |
| R-PR-c — mapping passes after PR 1 go in their own PR | product-risk-reviewer | accept | D7, paragraph after the PR table; Sequence step 15. |
| R-PR-d — no exercise names or row values in logs | product-risk-reviewer | accept | D1 "Logging"; D8 routes-test row; safety-checks table. |
| R-PR-e — stricter than the table badge; label for a blank stored value | product-risk-reviewer | accept | D3 step 1; the wording table; traceability row 3. |

**product-risk-reviewer confirmation (2026-12-08, `a45a50369bdcf9752`, resumed).**
- Confirmed: the commit-order channel is removed; PR 2 carries no mapping change; and Q6, Q10 and open risks 2 and 9 are consistent.
- It accepted the author's reading of "covers the bucket", provided that the five-entry floor counts the entries a pass actually changes.
- It found one remaining gap: the unit rule measured the container, not the diff. Adding one exercise to an existing family of five would therefore name that exercise in a post-PR 1 mapping PR.
- It stated that PR-1 is cleared, with no further recheck, once the D5 sentence ("The unit is measured by what the pass changes, not by the size of the family or bucket: …") and the matching Q6 and Q10 clauses ("and the pass adds or changes at least five entries") are added as written.

**This edit added both, as written.**

PR-1 status: **cleared on the reviewer's stated condition, which is applied. No further recheck.**

---

## Plan v2

*Written 2026-12-08 by `product-manager` (`a93660c619ccc8e8e`, resumed), from Plan v1, the three reviews and the manager's step-3 dispositions. Plan v2 is complete on its own: `automation-qa` and `senior-developer` work from this section and do not need Plan v1. Finding IDs in brackets mark what changed from v1 and why; the response matrix above gives each finding's disposition. The owner approved Gate 1 on 2026-12-08 with corrections C1–C3, recorded in "Gate 1 approval and corrections" below; C- IDs in brackets mark those changes. The blocking-finding recheck is recorded above: TS-1 and TS-2 are cleared, and PR-1 is cleared on the reviewer's stated condition, which is applied here. R- IDs in brackets mark the changes made after the recheck. On 2026-12-08 Plan v2 was also amended on the owner's Gate 1 instruction (A1–A6, recorded in the next subsection), and A- IDs in brackets mark those changes. The council reviewers did not review the amendments or the corrections.*

### Gate 1 amendments — 2026-12-08

*Written by `product-manager` (`a93660c619ccc8e8e`, resumed) in one pass, on the owner's instruction as relayed by the manager. Background, as the manager reported it: the owner had an outside read-only review of Plan v2 carried out; the manager checked its three findings against the plan text and confirmed them; and the instruction below is the owner's decision on them.*

**Review status.** These amendments were written on the owner's instruction after the council finished and were NOT reviewed by the three council reviewers (`architecture-reviewer`, `test-strategist`, `product-risk-reviewer`).

**The owner's instruction (verbatim)**

> "Please have the same planning agent amend Plan v2 for #871 in one pass.
> - Q12: Require each mapping to declare whether all remaining muscles are reviewed zero or unknown, with no default. Use that declaration consistently in scoring, unresolved counts, and the one-line exercise detail.
> - Q10: Test each fingerprint against its named, initialized public catalog. Keep at least one reference-catalog fingerprint for each mapped exercise.
> - Owner check and Q4: Require --expected-version on both local checks and fail on mismatch. Give me the blind mapping commit ID and mapping_version before I reveal my labels. The first-run report must match that version.
> - Q3/Q8: Show "credit unknown" when no credit is established and "at least N credits" when a positive amount is known.
> - Q5: List families with no independently judged member together at PR 1 review. Ship only the ones I explicitly accept.
> - Q6: Before my private check, record which groups qualify for a mapping pass and how they are selected, using only generated-plan evidence. Keep the five-entry minimum. Anything outside that rule stays unknown unless addressed through independently justified public work. I'll decide locally whether to accept each remaining gap or hold the interface release.
> Update the affected tests and acceptance checks in the plan, then stop for my Gate 1 decision."

**The manager's readings** — they are the manager's, not the owner's; the owner can correct them:
- **A1, the manager's reading of "consistently".** Under `remaining="zero"`, each unlisted muscle is a deliberate reviewed zero, scored as an answer: correct or error. Under `remaining="unknown"`, each unlisted muscle is treated exactly like a listed `unknown` role everywhere: a withheld judgment in scoring, a `lower_bound` on that muscle, and an unresolved appearance for the row, with all its sets (criterion 27).
- **A3, the manager's reading of "both local checks".** Both candidates are covered: `scripts/routine_review_owner_check.py` and `scripts/evaluate_routine_review.py evaluate --first-run` each require `--expected-version`, and each fails on a mismatch.
- **A6, the manager's reading.** Which passes are made is decided by the pre-check record alone, never by what the owner's check shows. No exercise name from the check therefore reaches the implementing agent, and the old sub-question "may the agent see the names you share" falls away. Anything outside the recorded rule stays unknown unless independently justified public work addresses it later: its own PR, justified by public evidence, never attributed to the owner's plan, and never in PR 2. The statement that the exit status, as well as the two aggregate counts, leaves the owner's terminal is also the manager's wording; the owner's instruction does not say it. *Note 2026-12-08: the exit-status wording was withdrawn by the owner's correction C3; only the two aggregate counts leave his terminal.*
- **The owner's acceptance (2026-12-08, his words, verbatim):** "I accept the remainder rule, the expected-version checks, and selection of mapping passes from generated-plan evidence before my private check." It is recorded as stated and is not read as accepting more. The exit-status wording above is excepted: the owner withdrew it in C3.

**Amendments, and the Plan v2 places they changed**

| ID | Owner's point | Plan v2 places changed |
|---|---|---|
| A1 | Q12: a required remainder declaration | D1 (response fields, key sets); D2 (Role, Exact entry and Family rows; resolution step 3); D3 steps 5–6; D4 (labels step 1, scoring table, completeness sentence); D6 (Content and Exercise detail rows); D8 (the core, routes, mappings, evaluation, mock-parity, browser and Vitest rows); wording table; traceability rows 7, 9 and 25–27; Q12. The earlier rule that made an unlisted muscle a reviewed zero by default is gone from Plan v2. |
| A2 | Q10: each fingerprint tested against its named public catalog | D2 (Catalog fields relied on, Several fingerprints, Mobility/Recovery exception rows); D8 mappings row; the safety-checks table; traceability row 28; open risk 2; Q10. |
| A3 | Q4 and the owner check: expected version, blind-mapping handover | D4 (Labels and freeze, the records that make the freeze checkable, report Inputs, First run); D5 (Expected version, Ship check, Tests); D7 (PR 1 branch handling, PR 1 description); D8 (evaluation and owner-check rows); Artifacts; Sequence steps 5–8 and 15; traceability rows 24–26, 29 and 37; the safety-checks table; Q4. |
| A4 | Q3 and Q8: "credit unknown" and "at least N credits" | D6 Content row; wording table; traceability row 7; Q3; Q8 note. The earlier lower-bound wording for a muscle with no known credit is gone from Plan v2. |
| A5 | Q5: unjudged families ship only on explicit acceptance | D4 (report Family coverage, Release candidate); D7 (PR 1 description); D8 (mappings row, Option A rule); Artifacts (`family_acceptance.json`); Sequence step 11; Expected gates (PR 1); traceability row 26; the safety-checks table; open risk 6; Q5. |
| A6 | Q6: mapping passes pre-registered from generated-plan evidence | Scope (Out); D4 (new "Pre-registered mapping passes", pure helpers, report sections); D5 (When and where; "Mapping passes are pre-registered" replaces the old fix path; Gaps after the check; What is published); D7 (Mapping changes after PR 1, descriptions); D8 evaluation row; Artifacts (`pass_register.json`, `first_run_mappings.json`); Sequence steps 7–10 and 15; traceability rows 26, 29 and 37; the safety-checks table; open risks 2 and 9; Q6; Q10. |

**Design choices made inside A1–A6.** These are the product-manager's choices, for the owner to check:
- **A1 — remainder declaration.**
  - Every `ExactEntry` and `Family` takes the field `remaining: Literal["zero", "unknown"]`, a dataclass field with no default.
  - In the response, `roles.remaining` is `"zero"` or `"unknown"`; for a row with no mapping it is `null`, and that row adds no lower bound to any muscle.
  - `roles.unknown` keeps listing only the muscles the entry names as unknown. Remainder muscles appear in `muscles` and `contributions` instead.
  - The remainder line reads "All other muscles — reviewed: no credit" or "All other muscles — not yet reviewed".
- **A2 — named catalogs.** `CatalogFingerprint` gains `catalog: Literal["reference", "e2e_fixture"]`. It is ignored in matching and included in the content hash, and the same rule applies to utility exceptions.
- **A3 — expected version and blind handover.**
  - A version mismatch exits with code 2 and prints one line naming both versions, with no counts.
  - The blind values are recorded as `blind_mapping_commit` and `blind_mapping_version` in `tests/fixtures/routine_review/judged_set.json`, in the step-6 labels commit.
  - `evaluate --first-run` also writes `tests/fixtures/routine_review/first_run_mappings.json`, the canonical mapping it ran with. Its version must equal the blind version.
  - The PR 1 branch is never rebased or force-pushed after the blind commit.
- **A5 — unjudged families.** The owner's acceptance is recorded in `tests/fixtures/routine_review/family_acceptance.json`: family key, his words quoted, the date, and a link to his PR 1 comment. Families he does not accept are removed by a mapping commit, followed by `evaluate` and the regenerated report. A test enforces that every shipped family is judged or accepted.
- **A6 — the pass register.** `tests/fixtures/routine_review/pass_register.json` is written by `evaluate --first-run` in the step-7 commit. The selection rule is in D4 "Pre-registered mapping passes": a movement-pattern bucket qualifies when at least five distinct exercises in it are unresolved in the generated plans; buckets are ranked by affected sets; and a pass touches only those names and changes at least five entries.

**Consequences to check at Gate 1**
1. **A1 — unresolved rows and display.** An entry that declares `remaining="unknown"` makes every row of that exercise an unresolved appearance, and puts "credit unknown" or "at least N credits" on every Basic muscle it leaves unlisted. On an exercise that lists 3 muscles, that is up to 15 marked muscles. Authors are therefore expected to declare `"zero"` wherever the whole remainder has been reviewed, and the first run's complete/partly counts will show how often they did not.
2. **A1 against criterion 7.** Criterion 7 says "No other muscle's total is marked". That holds for an entry whose remainder is `"zero"`, and the criterion-7 test uses such an entry. An entry with remainder `"unknown"` also marks its unlisted muscles, which is what the Q12 decision requires. The plan reads criterion 7 as describing a remainder-`"zero"` entry; Section 0 is not edited.
3. **A3 — commit survival.** The blind mapping commit (step 5) and the first-run commit (step 7) must survive unsquashed and un-rebased on the PR 1 branch, or the recorded ID proves nothing. PR 1 is therefore never rebased or force-pushed after step 5. When `main` moves, `main` is merged into the PR 1 branch, and verification runs on that branch in the existing checkout. The merged tree is the tree a rebase would give, and no copy or worktree is made.
4. **A5 — the PR opens red.** PR 1 opens with one test red: the family test, naming the families awaiting the owner's decision. It stays red until he decides. His accept and reject statements are public, and they concern families, not his plan. *Note 2026-12-08: superseded by C1. PR 1 opens as a draft while the family test is red, and the full gate runs only on the revision after his family decisions.*
5. **A6 — exercises generated plans never produce.** PR 1's passes can only resolve exercises that appear in generated plans. An exercise on the owner's plan that the generator never produces cannot be fixed in PR 1, and under criterion 37 it must be accepted, or PR 2 is held. That could be many gaps.
6. **A2 and A6 — drift on the owner's install.** A variant fingerprint must equal a row of one of the two public catalogs. Drift on his install that matches neither catalog therefore has no fix path.
7. **What leaves the owner's terminal.** Besides the two aggregate counts, the exit status now leaves it. That is the manager's wording from the brief, not the owner's: his instruction does not say it. Plan v2 before the amendments already published the equivalent statement, since PR 2's description "states that every remaining one is accepted". Criterion 29 names only the aggregate counts. Exit status 0 means "every remaining gap accepted", which criterion 37 requires before PR 2 ships anyway. *Note 2026-12-08: the exit-status wording was withdrawn by the owner's correction C3. Only the two aggregate counts leave his terminal and are published; PR 2's description no longer states that every gap is accepted.*

### Gate 1 approval and corrections — 2026-12-08

*Recorded by `product-manager` (`a93660c619ccc8e8e`, resumed) in one pass, as relayed by the manager.*

**The owner's Gate 1 statement (verbatim)**

> "Gate 1 approved for #871 with the following corrections. Open PR 1 as a draft to collect my family decisions, then run the full gate on the resulting revision before marking it ready. Allow a failed completeness check on one of the eight required staples to authorize a targeted correction against its frozen labels, preserving the first-run result. Keep my check's exit status local and publish only the two agreed counts.
>
> I accept the remainder rule, the expected-version checks, and selection of mapping passes from generated-plan evidence before my private check. I accept the recommended answers to Q1, Q2, Q7, Q8, Q9, Q11 and Q13, and keeping Plan v1 verbatim. Record these decisions in Plan v2 before implementing PR 1."

**Review status.** Like A1–A6, the corrections C1–C3 were not reviewed by the three council reviewers.

**Corrections, and the Plan v2 places they changed**

| ID | Owner's point | Plan v2 places changed |
|---|---|---|
| C1 | Open PR 1 as a draft to collect the family decisions; run the full gate on the resulting revision before marking it ready. This replaces the A5 flow in which PR 1 opened ready for review with the family test red. | D4 "Family coverage"; D7 (who opens ready for review); D8 Option A rule; Depends on; Sequence step 11; PR 1 Expected-gates note; open risk 6; consequence 4 of the amendments record (dated note). |
| C2 | A failed staple completeness check (criterion 23) authorizes a targeted correction against the staple's frozen labels, preserving the first-run result. | D4 (rule 6, new "Staple completeness correction", the change-classification check, Release-candidate bullet); D8 evaluation row; Sequence steps 9–10; traceability rows 23 and 26; the safety-checks table. |
| C3 | The check's exit status stays local; only the two agreed counts are published. | Scope (Out); D5 (Ship check, Gaps after the check, What is published); D7 (PR 2 description); Sequence steps 8 and 15; traceability rows 29 and 37; the A6 manager's reading and consequence 7 (dated notes). |

**Readings.**
- **C2, the manager's reading.** "One of the eight required staples" means any staple that fails; each is corrected on its own.
- **C2, the product-manager's reading.** A staple "fails the completeness check" when, in the first run, it does not resolve through an exact reviewed entry, or any of its 18 answers is withheld or an error (criterion 23). An error on a staple could already be fixed as an evaluation-error fix; C2 adds the cases the A6 rule left unfixable, such as a withheld answer or a non-exact resolution.
- **C1, the product-manager's reading.** "The full gate" means the PR 1 gates listed under Expected gates, plus `/verify-and-polish`, `product-risk-reviewer` and `/handover`, as the manager specified.

**Decisions recorded.** The owner accepted the remainder rule, the expected-version checks and the selection of mapping passes from generated-plan evidence before his private check, in the words quoted under "The manager's readings" above. He accepted the recommended answers to Q1, Q2, Q7, Q8, Q9, Q11 and Q13, and keeping Plan v1 verbatim (Q6's sub-question). The Questions table marks each as decided, and no question remains open.

### Step 4 change — independent judge, 2026-12-08

*C4. Recorded by `product-manager` (`a93660c619ccc8e8e`, resumed), as relayed by the manager. This is an owner decision made after Gate 1.*

**The owner's words (verbatim)**

To the session:

> "I want to approve the feature, but I don't want to author the exercise answer key. Please propose an independent reviewer for the 40 exercises, separate from whoever writes the app's mappings."

On #871, from his account, at 2026-12-08T19:54:27Z:

> "The owner appointed Codex as the independent mapping judge for step 4. Codex prepared the expected labels before Fable authored the blind mappings. The labels stay private until Fable provides the blind mapping commit ID and `mapping_version`.
>
> Routine Review labels frozen: sha256 `db4ce68d58c7233be4f2aede6cf63a56b63d72fcba7b9055c54358257ab8a4a2`"

To the session, afterwards:

> "The independent answer key is frozen on #871. Proceed with step 5. Send me the blind mapping commit ID and mapping_version before asking for the labels."

**What changes**
- The labels for the 8 staples, the 32 judged exercises and the 2 utility candidates were authored by Codex, another vendor's model, which the owner appointed. The owner did not author them himself.
- Wherever Plan v2, or Section 0 and Plan v1 by reference, says the owner labels or speaks of "the owner's labels", read "the independent judge's labels, appointed and frozen by the owner". This also replaces the Gate 0 decision that the owner judges independently (Section 0, open question 2), by the owner's own later decision. Section 0 and Plan v1 are not edited.

**What does not change**
- Option A and the whole freeze order: the hash on #871 first, then the blind mapping commit ID and `mapping_version` to the owner, and only then are the labels revealed.
- The owner still holds the labels file privately and hands it over at step 6.
- `label_changes` still needs the owner's decision, quoted verbatim.
- Scoring, the zero-errors bar, family acceptance, the owner's private plan check, and C1–C3 are untouched.

**Independence rule** (the manager's reading of "separate from whoever writes the app's mappings"). The mapping author, `senior-developer` (a Claude model), never sees the labels before the step-6 handover. At no step does it use `/consult` or any other-vendor model for mapping content, because that is the judge's vendor.

**Review status and evidence.** Like A1–A6 and C1–C3, C4 was not reviewed by the three council reviewers. The session did not see the labels or how they were prepared; the only evidence is the owner's #871 comment and its hash.

### Label corrections — 2026-12-08

*C5. Recorded by `product-manager` (`a93660c619ccc8e8e`, resumed), as relayed by the manager. This is an owner decision made after the first run.*

**Where things stood.** These facts are as the manager relayed them; the product-manager did not verify them.
- Steps 5–7 happened.
- The blind mapping commit is `097ff04c7f3cc7ead4a4e28bcebbf9805c5beda8`, and its `mapping_version` is `7734a4e2f90c`.
- The labels were committed unchanged in `a0092f39`, and the hash was verified.
- The first run is commit `0bb3f2395a55f3a542aab72be32b1a2135f3a7a6`, and it scored 8 errors.
- *The manager's note, not the owner's reason:* when the first run was reported, the manager pointed out that two of the frozen labels credited bracing or grip (Lower Back on Barbell Row, Forearms on Hanging L Sit), which the mapping sources read #794's mapping notes as giving no credit.

**The owner's words (verbatim)**

> "I approve four label corrections. Change Lower Back from indirect to zero on Barbell Row, Barbell Romanian Deadlift, and Dumbbell Straight-back Straight-leg Deadlift. Change Forearms from indirect to zero on Hanging L Sit.
>
> Quote this decision in label_changes. Preserve the frozen labels, their hash, and the original first-run result of 8 errors. Apply the four corrections when scoring the release candidate, and add a test that verifies both scoring paths. Then continue step 9 and open PR 1 as a draft."

**The four corrections**

| Exercise | Muscle | Before | After |
|---|---|---|---|
| Barbell Row | Lower Back | indirect | zero |
| Barbell Romanian Deadlift | Lower Back | indirect | zero |
| Dumbbell Straight-back Straight-leg Deadlift | Lower Back | indirect | zero |
| Hanging L Sit | Forearms | indirect | zero |

**The rule that follows**
- **Frozen labels unchanged.** The `labels` section of `judged_labels.json`, its hash and `labels_sha256` never change. The corrections live only in `label_changes`. Each entry gives the exercise, the full label before and after, the date, and the owner's decision quoted verbatim.
- **Two scoring paths.**
  - The first run is always scored on the frozen labels. Its section, with 8 errors, is copied forward byte for byte, and `first_run_mappings.json` and `pass_register.json` are unchanged.
  - The release candidate is scored on the frozen labels with `label_changes` applied, by `apply_label_changes()` in `scripts/evaluate_routine_review.py`. The report says how many label changes were applied. Zero errors (criterion 26) and staple completeness for the release candidate (criterion 23) are measured against these corrected labels.
- **First-run judgments stay frozen.** The first run's errors and failed staples decide change kinds (a) and (d) (D4 "Pre-registered mapping passes"). They remain the ones measured under the frozen labels.
- **Test.** `tests/test_routine_review_evaluation.py` pins both paths. The same mappings scored on the frozen labels and on the corrected labels give each path's expected result, and applying the changes leaves the `labels` section and its hash untouched.
- **Consequence.** Two of the eight first-run errors (Barbell Row / Lower Back and Hanging L Sit / Forearms) are not errors under the corrected labels, so the blind answers there stand. The First-run section still shows all eight.
- **The manager's reading.** "Before" and "after" hold the exercise's full label object, and changes apply in list order. In each "after", the muscle is removed from the `indirect` list, which makes it an expected zero under criterion 24; that last point is the product-manager's reading.

**Review status.** Like A1–A6 and C1–C4, C5 was not reviewed by the three council reviewers.

### Logging paths — 2026-12-09

*C6. Recorded by `product-manager` (`a93660c619ccc8e8e`, resumed), as relayed by the manager. This is an owner decision made after PR 1's full gate.*

**Where things stood.** These facts are as the manager relayed them; the product-manager did not verify them.
- PR 1 is PR #876.
- After the full gate, the owner asked whether `code-reviewer` and then `unslop-reviewer` had checked the final diff at head `1f010d52`, after the browser suite had run.
- They had reviewed only the previous revision, so both re-reviewed `1f010d52`. Neither found a blocking defect.
- The second code review reported two logging paths.

**The owner's words (verbatim)**

> "Hold the merge. Please fix the two Routine Review logging paths: malformed database text appearing in a traceback, and a routine name being attached to a slow-query warning. Keep the fix scoped to Routine Review and test both cases with synthetic names. Defer the utility-label report fix and infinity handling. Run the gate on the new head and send me the reviewed commit for merge approval."

**The two paths**
- **Malformed text in a traceback.** A TEXT value that is not valid UTF-8 makes SQLite's decode error quote the stored text, and the route's `logger.exception` wrote that error into the traceback.
- **Routine name on a slow-query warning.** The shared slow-query warning in `DatabaseHandler.fetch_all` attaches the SQL parameters to its log record, so `?routine=<name>` put the routine name on that record.

**The rule**
- The fix lives in `utils/routine_review.py` only. The shared database and logging modules are unchanged.
- A failed plan read raises a fixed message that carries no stored value.
- No log record of a review request carries the routine name in its message, its exception text or its attributes.
- Route tests pin both cases with synthetic names.

**Deferred by the owner**
- The report line's miscount for a future utility-label change.
- An infinite `sets` value.

**Gate order the owner asked for.** First the suites run on the new head. Then `code-reviewer` reviews it, then `unslop-reviewer`. Then the reviewed commit is sent to the owner for merge approval.

**Review status.** Like A1–A6 and C1–C5, C6 was not reviewed by the three council reviewers.

### Request line — 2026-12-10

*C7. Recorded by `product-manager` (`a9b91813b4034fcc4`, a fresh agent, not the earlier `a93660c619ccc8e8e`), as relayed by the manager. This is an owner instruction for PR 2, given with PR 1's merge approval.*

**Where things stood.** These facts are as the manager relayed them; the product-manager did not verify them.
- PR 1 (#876) was merged on 2026-12-09 as merge commit `ae6884fc`, on the owner's words below. PR 2 work starts on branch `feat/871-routine-review-ui`.
- When the app runs as `python app.py`, Werkzeug's development server prints each request line to the console. If PR 2's interface sent PR 1's `GET /api/routine_review?routine=<name>`, the routine name would be printed there. That line is not written to `logs/app.log`, and C6's rule ("No log record of a review request carries the routine name…") did not cover it.

**The owner's words (verbatim)**

> "Merge PR #876 at 4a40e2d3 using a merge commit. For PR 2, keep routine names out of the development server's request log and verify that through the Workout Plan interface."

**The mechanism — the manager's decision, not the owner's wording.** The owner has been told of it and can change it.
- `GET /api/routine_review` reviews all routines once each and accepts no `routine` parameter. A request, GET or POST, whose query string carries `routine`, with any value, returns `error_response("VALIDATION_ERROR", "Send the routine in the request body", 400)`. The value is never echoed.
- `POST /api/routine_review` with a JSON object body `{"routine": "<name>"}` reviews that one routine. A body that is missing, is not a JSON object, or has no string `routine` returns `error_response("VALIDATION_ERROR", "routine is required", 400)`. A `routine` that is blank after trimming returns `error_response("VALIDATION_ERROR", "routine must not be blank", 400)`.
- The response `data` is unchanged in both forms: `scope.kind` is `"all"` for the GET and `"routine"` for the POST. The POST form is still read-only: it writes nothing. The 500 path is unchanged.
- The interface sends the All tab as `api.get('/api/routine_review', …)` and a routine tab as `api.post('/api/routine_review', { routine: <name> }, …)`, with the same options as before (`showErrorToast: false, showLoading: false, retries: 0`). No request the review sends carries a routine name in its URL. The exported pure helper `reviewUrl` is replaced by `reviewRequest(scope)`, which returns the method, URL and body.
- `scripts/routine_review_owner_check.py` is unaffected: it sends the parameterless GET.

*The product-manager's reading.* The development server prints the request line of every request it answers, a refused one included. Refusing `?routine=` therefore stops the old form from working, but it does not by itself keep a name out of the console. What keeps names out is that the interface never puts one in a URL, and layers 2 and 3 below verify that.

**The verification**, in three layers:
1. **Route tests.** `tests/test_routine_review_routes.py` (`automation-qa`, Sequence step 13) pins the request contract above. A request-log test serves the app through a real Werkzeug development server (`werkzeug.serving.make_server`, the request handler `app.run` uses), captures the `werkzeug` logger, and sends the interface's POST with a synthetic routine name. It asserts that the response reviews that routine, and that no captured record contains the name, raw or percent-encoded. It also asserts that the captured records do contain the `POST /api/routine_review` request line, so the capture is proven to see request lines.
2. **Browser assertion.** In the Routine Review block of `e2e/workout-plan.spec.ts` (`automation-qa`, step 13), the test works through the Workout Plan page with a synthetic routine on the plan: it selects that routine's tab, opens the review, switches tabs and triggers an in-place refresh. It asserts that each one-routine review request is a POST to `/api/routine_review` with an empty query string and the routine in its JSON body, and that no request URL the page sends during that flow contains the synthetic name.
3. **Recorded runtime check.** At Sequence step 16, as part of the `/verify` runtime check, the app is started as `python app.py` on a scratch database with its console output captured. The Workout Plan interface is driven through the same flow, and the captured console is shown to contain no occurrence of the synthetic routine name. The result goes in the PR 2 description.

*The product-manager's note on layers 2 and 3.* Layer 3 checks the whole captured console. Neither putting the synthetic routine on the plan nor the flow itself may therefore use the Add-exercise routine dropdown: its existing request puts the routine name in its URL (below), so the name would be printed whatever Routine Review does. Layer 2 checks only the requests sent during the flow.

**Out of scope, reported to the owner.** These are the manager's findings from reading the code. Two existing requests outside Routine Review already put a routine name in the request line, and PR 2 does not change them:
- `GET /get_routine_exercises/<routine>`, sent by the Add-exercise routine dropdown on Workout Plan (`static/js/modules/workout-plan.js:314`);
- Session Summary's `?routine=` filter (`routes/session_summary.py:47`).

**Plan v2 places changed:** Scope (In and Out); D1 (Route, Errors and Logging rows); D6 (Module and Late responses rows); D7 (PR 2 contents, and the PR 2 description with a migration note); D8 (the step-2 and step-13 rows); Artifacts (PR 2); Sequence steps 13, 14 and 16; the PR 2 Expected gates; traceability rows 19 and 21; the safety-checks table.

**Review status.** Like A1–A6 and C1–C6, C7 was not reviewed by the three council reviewers.

**Goal**: On Workout Plan, a trainee opens **Review this routine** below the routine tabs. For the selected routine, or for all routines once each, it shows how many sets are prescribed, how those sets are credited to each Basic muscle and by which exercises, and which sets the app could not credit and why. A new read-only count produces these numbers from reviewed exercise mappings and leaves every existing number unchanged.

**Scope**

- **In**: everything under Section 0 "In scope", delivered as criteria 1–37 and traced in the table at the end of this plan:
  - one read-only endpoint, `/api/routine_review`, on the existing `workout_plan` blueprint: a `GET` for all routines once each, and a `POST` that carries one routine in its JSON body; neither writes anything [C7];
  - a new calculation module and the reviewed mapping data;
  - the judged-set evaluation and its report;
  - a local-only check of the owner's plan;
  - the disclosure interface;
  - the release checks.
- **Out**: everything under Section 0 "Out of scope / non-goals", plus these planning-level exclusions:
  - No new blueprint, so the pin in `tests/test_app_factory.py` stays at 13. No new Playwright spec file, so the required list stays at 25.
  - No change to the Volume targets drawer, its events or its stored open state.
  - No change to existing summary-page copy, including its use of "credit" and "Direct Only" [PR-2].
  - No mapping data file, so no PyInstaller, packaging-contract or packaged-smoke change. Criterion 35 does not arise (D2).
  - No agent copies `data/database.db` or runs the owner's check. No agent sees any of the check's output except the two aggregate counts [PR-1, A6, C3].
  - No stored review state of any kind (criterion 36).
  - The review does not follow the muscle naming toggle (Q11) [PR-5].
  - No change to the two existing requests outside Routine Review that already put a routine name in their request line: `GET /get_routine_exercises/<routine>` (the Add-exercise routine dropdown on Workout Plan) and Session Summary's `?routine=` filter (C7 record) [C7].

### Decisions

**D1 — Module, functions, route and response** [AR-5, PR-7, TS-7, A1]

| Item | Decision |
|---|---|
| Calculation module | `utils/routine_review.py` (new): a pure core plus one database read, with no writes. It also defines `REVIEW_DEFAULT_STYLE` (D3) [AR-2]. |
| Mapping data | `utils/routine_review_mappings.py` (new; D2). |
| Read [AR-5] | One `SELECT` joins `user_selection us` to `exercises e` on `us.exercise = e.exercise_name`. It reads `us.id, us.routine, us.exercise, us.sets`, the execution columns and the eight fingerprint fields (D2). It filters `WHERE us.routine = ?` when a routine is given. It orders with `ORDER BY us.exercise_order, us.routine, us.exercise` when `column_exists(db, "user_selection", "exercise_order")`, otherwise with `ORDER BY us.routine, us.exercise`. These are the clauses and the guard `get_workout_plan()` uses (`routes/workout_plan.py:184-206`). The four execution columns (`execution_style`, `time_cap_seconds`, `emom_interval_seconds`, `emom_rounds`) are selected only when `column_exists(db, "user_selection", "execution_style")`, again as in `get_workout_plan()`; without them, every row reads as having no stored style. `column_exists` comes from `utils.schema_registry`. |
| Route | One handler for `/api/routine_review` on `workout_plan_bp` in `routes/workout_plan.py`, next to `GET /api/volume_progress`, accepts GET and POST [C7]. `GET /api/routine_review` takes no `routine` parameter and reviews all routines once each. `POST /api/routine_review` with a JSON object body `{"routine": "<name>"}` reviews that one routine; like the GET, it writes nothing. PR 1 reviewed one routine with `?routine=<name>`; PR 2 moves that form to the POST body, so that no request the interface sends carries a routine name in its URL (C7 record). |
| Errors | A request, GET or POST, whose query string carries `routine`, with any value, returns `error_response("VALIDATION_ERROR", "Send the routine in the request body", 400)`, and the value is never echoed [C7]. A POST whose body is missing, is not a JSON object, or has no string `routine` returns `error_response("VALIDATION_ERROR", "routine is required", 400)`, and a body `routine` that is blank after trimming returns `error_response("VALIDATION_ERROR", "routine must not be blank", 400)` [C7]. An unexpected failure is logged with `logger.exception` and returns `error_response("INTERNAL_ERROR", "Failed to build routine review", 500)`. A routine with no rows is not an error: it returns 200 with empty totals and `scope.routines: []`. |
| Logging [R-PR-d] | Neither `utils/routine_review.py` nor the new route ever logs exercise names, routine names or row values, because agents working in this checkout can read `logs/app.log`. The route's only log call is the fixed `logger.exception("Error building routine review")` message, and the module logs nothing per row. A route test asserts this (D8). A failed plan read raises a fixed message, and the routine name is kept out of every log record of the request, including the attributes of the shared slow-query warning [C6]. It is also kept out of the development server's request line, because the one-routine form carries the routine in the POST body, not in the URL [C7]. |
| Success | `jsonify(success_response(data=build_routine_review(routine)))`, the same form `/api/volume_progress` uses. |

Public functions in `utils/routine_review.py`:

- `build_routine_review(routine=None, *, db=None) -> dict[str, Any]` reads the plan and returns the response `data`.
- `review_rows(rows, *, scope, mappings=SHIPPED_MAPPINGS) -> dict[str, Any]` is pure and holds every counting rule. It takes rows as dicts with the read's keys, so the evaluator can pass generated plans to it (D4), and it is unit-tested with injected mappings.
- `resolve_roles(row, mappings) -> RoleResolution` tries an exact entry, then a family, then gives up (D2). It also reports `mismatch_fields`.

Response `data` fields:

| Field | Type | Meaning |
|---|---|---|
| `mapping_version` | string | The first 12 hex characters of a SHA-256 over the canonical form of the shipped mapping data. It changes whenever the data changes. |
| `scope` | object | `kind` is `"all"` or `"routine"`; `routine` is the name or `null`; `routines` lists the routine names actually included, sorted. |
| `prescribed_sets` | int | The sets of standard-format rows that are not excluded (criteria 1–2). |
| `incomplete` | bool | `true` when at least one counted row has no reviewed mapping (criterion 8). A partly reviewed row does not set it (Q2). |
| `not_counted` | object | `rows` and `sets` of counted rows that have no reviewed mapping, whatever the cause (no entry, or catalog fields differ). |
| `unresolved` | object | `appearances` and `affected_sets`, defined exactly as in criterion 27. This is the only definition: the evaluator (criterion 27) and the owner's check (criteria 29 and 37) both read this field. |
| `muscles` | list | One entry per Basic muscle with credit or an unknown contribution, in `BASIC_MUSCLE_GROUPS` order, including every Basic muscle left unlisted by an entry whose `remaining` is `"unknown"` [A1]. Each has `muscle`, `credits` (float), `lower_bound` (bool) and `contributions`. Each contribution has `plan_row_id`, `exercise`, `routine`, `role` (`direct`, `indirect` or `unknown`), `sets` and `credits` (0 for `unknown`). |
| `exercises` | list | One entry per counted row, in read order: `plan_row_id`, `exercise`, `routine`, `sets`, `status` (`credited` / `partly_credited` / `not_counted`), `resolution` (`exact` / `family` / `none`), `mismatch_fields`, `source`, `utility_basis` (`catalog` / `reviewed_exception`) and `roles`. `roles` holds four lists, `direct`, `indirect`, `reviewed_zero` and `unknown`, plus `remaining`. |
| `exercises[].roles.remaining` [A1] | string or `null` | The entry's declaration for every Basic muscle it does not list: `"zero"` (each is a reviewed zero) or `"unknown"` (each is treated as a listed `unknown`). It is `null` only when `resolution` is `none`; such a row adds nothing to any muscle (D3). `roles.unknown` and `roles.reviewed_zero` list only the muscles the entry names; remainder muscles appear in `muscles` and `contributions`, not in those lists. |
| `exercises[].mismatch_fields` [PR-7] | list of strings | Empty unless `resolution` is `none` **and** the name has a reviewed exact entry or family membership whose stored fingerprints all differ from the row. In that case it lists the **names** of the fields that differ from the closest stored fingerprint (fewest differences; ties go to the first stored), drawn from `primary`, `secondary`, `tertiary`, `equipment`, `mechanic`, `utility`, `movement_pattern` and `movement_subpattern`. It never includes values. |
| `excluded` | list | Mobility or recovery rows: `plan_row_id`, `exercise`, `routine`, `sets` and `basis` (`catalog_utility` / `reviewed_exception`). |
| `unsupported_format` | list | Non-standard rows: `plan_row_id`, `exercise`, `routine`, `execution_style` (as stored), `sets`, `emom_rounds`, `emom_interval_seconds` and `time_cap_seconds`. |

The exact key sets [TS-7], which `tests/test_routine_review_routes.py` pins:

- `data`: `mapping_version, scope, prescribed_sets, incomplete, not_counted, unresolved, muscles, exercises, excluded, unsupported_format`
- `scope`: `kind, routine, routines`
- `not_counted`: `rows, sets`
- `unresolved`: `appearances, affected_sets`
- `muscles[]`: `muscle, credits, lower_bound, contributions`
- `contributions[]`: `plan_row_id, exercise, routine, role, sets, credits`
- `exercises[]`: `plan_row_id, exercise, routine, sets, status, resolution, mismatch_fields, source, utility_basis, roles`
- `roles`: `direct, indirect, reviewed_zero, unknown, remaining` [A1]
- `excluded[]`: `plan_row_id, exercise, routine, sets, basis`
- `unsupported_format[]`: `plan_row_id, exercise, routine, execution_style, sets, emom_rounds, emom_interval_seconds, time_cap_seconds`

In this shape, criterion 1 gives `prescribed_sets: 5`, `incomplete: true` and `not_counted: {rows: 1, sets: 2}`. It also gives a `Chest` entry with `credits: 3.0` and a `Triceps` entry with `credits: 1.5`, each with one Bench Press contribution. Any further role the judge sets for Bench Press, such as the front delt, adds its own entry.

**D2 — Mapping storage: a Python module** [TS-3, TS-5, M-2, AR-1, TS-2, AR-4, PR-7, PR-8, A1, A2]

Mappings are hand-authored Python data in `utils/routine_review_mappings.py`, not a JSON or CSV file, for four reasons:

- **Packaging.** `routes/workout_plan.py` imports `utils/routine_review.py`, which imports `utils/routine_review_mappings.py`. PyInstaller follows that static chain and bundles the module like every other `utils` module. Criterion 35 applies only to a data file, so it does not arise, and `Hypertrophy-Toolbox.spec`, `tests/test_packaging_contract.py` and `scripts/smoke_packaged_app.py` stay untouched.
- **Runtime safety.** Nothing resolves a path, reads a file or parses data at request time. Importing the module does no database or file work. The tests that can see import-time work are `tests/test_real_app_db_isolation.py` and `tests/test_runtime_init.py`, through `stage_probe_installation` (`tests/app_factory_support.py`), and both run in PR 1's gates [TS-5].
- **Types.** The entries are frozen dataclasses, so Pyright checks them.
- **Cost.** Python data is harder for a non-developer to edit. Judging happens through the labels file, written by the independent judge the owner appointed, and through the evaluation report (D4); neither the judge nor the owner edits this module [C4].

Representation:

| Concept | Representation |
|---|---|
| Role | `Literal["direct", "indirect", "zero", "unknown"]`. Each entry maps the Basic muscles it lists to a role, and a muscle appears at most once per entry. A muscle listed as `"zero"` is a reviewed zero that the exercise detail names (criterion 9). One authoring rule is kept, and a test enforces it: for each stored fingerprint, the entry lists every Basic muscle that the fingerprint's primary, secondary and tertiary values name after the `COARSE_TO_BASIC` roll-up. A zero for a catalog-named muscle is therefore always stated by name [PR-8]. |
| Remainder declaration [A1] | Every exact entry and every family also declares `remaining: Literal["zero", "unknown"]`, a required dataclass field with **no default**, saying what every Basic muscle it does not list is. Constructing an entry without it fails, and a mappings test asserts that the value is one of the two. **`remaining="zero"`**: each unlisted muscle is a deliberate reviewed zero, scored as an answer (correct or error). **`remaining="unknown"`**: each unlisted muscle is treated exactly like a listed `unknown` role everywhere: a withheld judgment in scoring, a `lower_bound` on that muscle, and an unresolved appearance for the row (D3); this is the manager's reading of "consistently". The exercise detail states the remainder in one line (D6). Q12 is decided. |
| Catalog fields relied on [A2] | `CatalogFingerprint(catalog, primary, secondary, tertiary, equipment, mechanic, utility, movement_pattern, movement_subpattern)`. `catalog` is `Literal["reference", "e2e_fixture"]` and names the public catalog the values were taken from: `"reference"` is the initialized `data/catalog.seed.db` (`build_reference_catalog()`, D8), and `"e2e_fixture"` is the initialized `e2e/fixtures/database.visual.seed.db` (`build_e2e_catalog()`, D8). Matching compares only the eight field values, never `catalog`; the content hash covers `catalog` as well. Values are stored literally, trimmed, with blank stored as `None`, and compared exactly, so `basic` and `Basic` differ. The fingerprint leaves out difficulty, grips, force, stabilizers, synergists, isolated muscles and media, so editing those fields changes nothing. |
| Several fingerprints [PR-7, A2] | An exact entry carries `fingerprints: tuple[CatalogFingerprint, ...]` with at least one; a family maps each member name to such a tuple. A row matches when its current fields equal **any** stored fingerprint. A fingerprint beyond the first is added only by review, records its own source, and is covered by the content hash. Every exact entry, family member and utility exception keeps at least one `catalog="reference"` fingerprint. `tests/test_routine_review_mappings.py` builds both named catalogs and asserts that each stored fingerprint's eight values equal the row of that exercise in the catalog it names. A variant for catalog drift is therefore possible only when its values equal a row of one of the two public catalogs, and it is added only by a pre-registered pass or by independent public work (D5, D7) [A6]. If a browser-test exercise ever differs between the reference and E2E catalogs, the remedy is a reviewed `"e2e_fixture"` fingerprint, never re-capturing the reference from the E2E catalog. |
| Exact entry | `ExactEntry(name, roles, remaining, fingerprints, source)` in `EXACT: Mapping[str, ExactEntry]`, keyed by the exact catalog name. Exact entries cover the eight staples, **Weighted Pull Ups and Barbell Curl** [AR-4], and ambiguous variants. |
| Family | `Family(key=(movement_pattern, movement_subpattern, basic_primary), roles, remaining, source, members: Mapping[str, tuple[CatalogFingerprint, ...]])`. `members` lists catalog names written down at authoring time from the reference catalog. The key records why the members belong together; the runtime never matches on it. A family ships only if a member is among the 32 judged exercises or the owner has accepted it (D4 "Family coverage") [A5]. |
| Mobility/Recovery exception | `UtilityException(name, counted: bool, fingerprints, source)` in `UTILITY_EXCEPTIONS`. `counted=True` counts an exercise the catalog labels Mobility/Recovery; `counted=False` excludes one it labels otherwise (criterion 4). Its fingerprints follow the same per-catalog rule and keep a reference fingerprint [A2]. |
| Per-decision source | `source: str` on every exact entry, family, exception and added fingerprint, for example `"Pelland et al. Table 1 via #794; author"` or `"owner decision 2026-12-xx"`. A test rejects an empty source. |
| Version | `SHIPPED_MAPPINGS.version`, the content hash from D1. |

At request time, roles resolve in this order (criterion 28):

1. An exact entry applies when the name matches **and** the row's current fingerprint equals one of the stored ones.
2. Otherwise a family applies when the name is one of its listed members **and** the fingerprint equals one of that member's stored ones.
3. Otherwise nothing applies. The row is not counted (D3 step 6), each of its 18 answers is withheld in scoring, it adds no lower bound to any muscle, and `roles.remaining` is `null` [A1]. If the name has an entry or membership, `mismatch_fields` names the differing fields (D1) [PR-7].

A trainee-created exercise appears in no list, so no rule credits it, even when its pattern, subpattern and primary match a family's key. An edited catalog row fails its fingerprints and drops to unknown. Utility exceptions follow the same rule: when no fingerprint matches, the catalog's own label decides.

**Reference catalog** [TS-3, M-2, R-TS-g, R-TS-f]. Fingerprints are captured from, and tested against, the catalog a fresh install has at its first launch: a copy of `data/catalog.seed.db` run through the full schema initialization. The evaluation script and the test helper both call `run_all_initializers(force_base=True)`. That runs the same steps `init_runtime()` runs on a first launch; `force_base=True` only bypasses the guard that makes `initialize_database()` return early on a second call in one process (`utils/db_initializer.py:566-577`). Without it, the second catalog the script builds would get no normalization, equipment fixes or pattern filling [R-TS-g]. Fingerprints are never taken from a raw file, because startup normalization can rewrite muscle and equipment values. The seed has no `catalog_version` table, so a real install runs `upgrade_catalog_from_seed()` at its second launch. On today's seed that upgrade cannot change a fingerprint field (manager, read-only query 2026-12-08), and the pin in D8 keeps that true [R-TS-f]. Correction to Plan v1: the shipped seed already carries equipment for the staples. The blanks that `KNOWN_EXERCISE_METADATA_FIXES` (`utils/db_initializer.py:26-75`) fills at startup are in the E2E fixture (manager, read-only query 2026-12-07). That list holds 16 names: Barbell Row, Barbell Curl, Bench Press, Cable Fly, Calf Raise, Face Pull, Hammer Curl, Incline Dumbbell Press, Lateral Raise, Leg Curl, Leg Press, Overhead Press, Pull Up, Romanian Deadlift, Squat and Tricep Pushdown.

**E2E catalog** [AR-1, TS-2]. The browser tests run on a different catalog. `prepare_e2e_db.prepare()` copies `e2e/fixtures/database.visual.seed.db` and applies migrations. At server start the app runs `run_all_initializers(force_base=False)` and `upgrade_catalog_from_seed()`, and the upgrade refreshes only movement pattern, subpattern and media on existing rows. As raw files, the two catalogs differ in 1,105 (exercise, field) pairs over the fingerprint fields. For Bench Press and Barbell Curl the only difference is the blank equipment the startup fix fills, and Weighted Pull Ups is identical (manager, read-only query 2026-12-07). They should therefore agree after startup; D8 adds the test that makes this a pin.

**D3 — Counting rules (the new calculation)** [AR-2, A1]

For each plan row in scope, in this order:

1. **Execution style** [AR-2]. `utils/routine_review.py` defines `REVIEW_DEFAULT_STYLE = "standard"`, with a comment citing the column default (`utils/db_initializer.py:210`, `execution_style TEXT DEFAULT 'standard'`) and the route's default (`routes/workout_plan.py:865`, `data.get('execution_style', 'standard')`). A stored `NULL`, or a missing column, reads as `REVIEW_DEFAULT_STYLE` (criterion 3). A stored value counts as standard only when it equals `"standard"` exactly, with no case folding and no trimming. That is the same exact comparison the route makes against `{'standard', 'amrap', 'emom'}` (`routes/workout_plan.py:875-876`). Any other stored value, including an empty string or `"Standard"`, is an unsupported format, listed with the value as stored. Nothing is imported from `utils/backup_execution_contract.py`. This changes Plan v1, which treated blank as standard and ignored case. `tests/test_routine_review.py` pins five cases: `NULL`, a missing column, `'standard'`, `''` and `'Standard'` [R-TS-i].

   *Deliberately stricter than the Plan table* [R-PR-e]. The table's badge (`renderExecutionStyleBadge()`, `static/js/modules/workout-plan-helpers.js:110-141`) shows "STD" for any value that is not exactly `amrap` or `emom`. A row holding `''` or `"Standard"` would therefore show STD in the table while the review lists it as an unsupported format. The app never writes such values: the route and restore both compare exactly. The review is stricter on purpose, so that it never credits a value the app does not produce. In the unsupported list, `amrap` and `emom` rows read "AMRAP · 3 sets" and "EMOM · 10 rounds". Any other stored value, a blank one included, reads "Unrecognized format · 3 sets", so no row renders with an empty label (wording table).
2. **Utility.** A matching utility exception decides (`basis: reviewed_exception`). Otherwise a catalog `utility` of `Mobility/Recovery` excludes the row, compared trimmed and case-insensitively, because catalog utility values vary in case (`basis: catalog_utility`). Otherwise the row is counted (criterion 4).
3. **Exclusions and formats.** An excluded row goes to `excluded` whatever its format. A counted row with a non-standard style goes to `unsupported_format` (criteria 2 and 5). Neither adds to `prescribed_sets` or to any credit.
4. **Prescribed sets.** Every remaining row adds its `sets` to `prescribed_sets` once, however many muscles it touches (criterion 6).
5. **Credits.** Roles resolve as in D2. For each listed muscle, `direct` adds `sets × 1`, `indirect` adds `sets × 0.5`, `unknown` sets that muscle's `lower_bound` and adds a contribution with role `unknown` and 0 credits, and `zero` adds nothing (criteria 6, 7 and 9). Each Basic muscle the entry does not list follows the entry's `remaining`: under `"zero"` it adds nothing; under `"unknown"` it is treated exactly like a listed `unknown`, setting `lower_bound` and adding a 0-credit `unknown` contribution [A1]. A row with resolution `none` adds nothing to any muscle. Validation allows one role per muscle per entry, so the strongest reviewed role counts once by construction.
6. **Incomplete and unresolved.** A row with resolution `none` adds to `not_counted` and sets `incomplete` (criteria 1 and 8). A row adds one appearance, and all of its sets, to `unresolved` (criterion 27) when its resolution is `none`, when its entry lists any `unknown` role, or when its entry declares `remaining="unknown"` and leaves at least one Basic muscle unlisted [A1]. The last two cases also give the row the status `partly_credited`.

Unilateral exercises are not doubled, and each superset member counts separately (Section 0 assumptions). Credits are exact multiples of 0.5, so the server does no rounding. `utils/routine_review.py` imports none of `utils.volume_progress`, `utils.effective_sets`, `utils.weekly_summary`, `utils.session_summary` or `utils.backup_execution_contract`, and a syntax-tree test enforces that (D8) [TS-5, AR-2].

**D4 — Judged set, freeze and evaluation** [TS-1, AR-3, TS-4, PR-1, PR-7, M-2, A1, A3, A5, A6]

*Script safety* [TS-1, AR-3]. `scripts/evaluate_routine_review.py` is built so that it cannot write to the owner's database and leaks nothing into pytest:

- **Import-safe module.** At the top level it imports only the standard library. The environment assignment and every `utils` import happen inside `main()`. `HT_RUNTIME_DIR` names the run's scratch directory, `artifacts/routine-review-eval/<UTC timestamp>/`. `DB_FILE` names a database **file** inside it, `reference.db`, not the directory [R-TS-c]. The script never calls `init_runtime()`.
- **Pure helpers.** Selection (`select_judged_set(...)`), scoring (`score(...)`), hashing (`labels_hash(...)`), the pass register (`select_pass_buckets(...)`) [A6], the change classification (`classify_changes(...)`) [A6] and report rendering are side-effect-free functions that take data and return data. Tests import and call them directly, and point any database by assigning `utils.config.DB_FILE`.
- **Guard.** `assert_scratch_database(path, repo_root)` resolves the path it is given. It raises with a message unless the path names a file inside `<repo_root>/artifacts/routine-review-eval/` and is not `<repo_root>/data/database.db`. The precedents are `assert_safe_output` (used at `e2e/scripts/prepare_e2e_db.py:100`) and the `real_app_client` refusal (`tests/conftest.py:149-157`).
- **One guarded build path per catalog** [R-TS-a, R-TS-b, R-TS-g]. Every catalog the script uses is built by one function that guards before it writes anything, so the guard cannot be skipped, called too late, or check a different value from the one the database code reads:
  - `build_scratch_catalog(target, repo_root, source=<repo>/data/catalog.seed.db)`, for the reference catalog: (1) `assert_scratch_database(target, repo_root)`; (2) copy `source` to `target`; (3) assign `utils.config.DB_FILE = str(target)` and check the guard again on `Path(utils.config.DB_FILE)`, the value every default `DatabaseHandler()` reads; (4) run `run_all_initializers(force_base=True)`.
  - `build_e2e_scratch_catalog(target, repo_root)`, for the older-catalog drift count: (1) `assert_scratch_database(target, repo_root)`, before anything touches the path, because the E2E seeder empties user-state tables on whatever path it is given [R-TS-b]; (2) run `e2e/scripts/prepare_e2e_db.py --output <target>` as a subprocess with `sys.executable`; (3) assign `utils.config.DB_FILE` and check the guard again; (4) run `run_all_initializers(force_base=True)` and then `upgrade_catalog_from_seed()`.
  - `force_base=True` makes each build run the full initialization even when it is the second build in the process (R-TS-g; D2 "Reference catalog"). The E2E seeder also runs in its own process.
  - `main()` calls the two build functions and touches no database by any other route.
  - Tests: `tests/test_routine_review_evaluation.py` calls both functions with `repo_root` set to a temporary directory. With the live-database path, and with a path outside the scratch directory, each function raises, and the test asserts that no file was created at the target path and that `utils.config.DB_FILE` is unchanged. With a path inside the temporary scratch directory, the reference build succeeds on a small synthetic source. None of these tests runs the generator.
- **No plan writes.** Generation calls `generate_starter_plan(persist=False)`, which returns the plan without writing. Each generated entry is joined, read-only, with the scratch catalog's row for that exercise and passed to `review_rows()` as a row. No plan or log row is ever written. Plan v1's `persist=True, overwrite=True` would have deleted from `user_selection` and `workout_log` for the routine family (`_delete_routine_family`, `utils/plan_generator.py:800`; manager, read-only query 2026-12-07).

*Selection rule* (criterion 24). The `select` subcommand implements this rule and records it verbatim in the list file:

1. **Scratch catalog.** Build the reference catalog with `build_scratch_catalog()` (above).
2. **Generated plans.** The matrix is environment {gym, home} × training days {1–5} × experience {novice, intermediate, advanced} × goal {hypertrophy, strength, general}, which is 90 configurations. Each runs with `random.seed(s)` for s in {0, 1, 2}, because the generator breaks ties with unseeded `random.uniform` (`utils/plan_generator.py:514`). That makes 270 plans. If generation is slow, the seed count is reduced before the list is generated, and the reduction is recorded.
3. **Candidates.** Take the distinct exercise names in those plans and remove: the eight staples; Weighted Pull Ups and Barbell Curl, whose roles criteria 10–11 already fix (Q7); and every exercise whose catalog utility is Mobility/Recovery, which becomes a utility candidate instead.
4. **Buckets.** Group candidates by catalog `movement_pattern` in `MovementPattern` enum order, with exercises that have no pattern in a last bucket. Within a bucket, rank by how often the exercise appears across the 270 plans, then by name.
5. **Choice.** Take one exercise from each non-empty bucket in turn until 32 are chosen.
6. **Utility candidates.** Every Mobility/Recovery exercise removed in step 3, plus `Band Hip Thrust` and `Bodyweight Butterfly Stretch` (criterion 4).

The list file is `tests/fixtures/routine_review/judged_set.json`. It records the rule, the matrix and seeds, the seed catalog's SHA-256, the repository commit the generator ran at, and the candidate count in each bucket. For each chosen exercise it records the name, equipment, movement pattern and subpattern, and whether the exercise came from gym plans, home plans or both. It leaves out the catalog's muscle columns so the judge is not anchored on the values the review exists to correct.

*Labels and freeze.* **Option A**, decided by the owner (Q4), with the blind-mapping handover [A3]: the hash is published first, the blind mapping's commit ID and version are given to the owner next, and only then are the labels revealed.

1. `scripts/evaluate_routine_review.py labels-template --out <path outside the repository>` writes a blank labels file. Each staple and judged exercise gets empty `direct` and `indirect` lists, and every Basic muscle left unlisted is an expected zero. Each utility candidate gets `counted` or `excluded`. Labels carry no remainder declaration: criterion 24 makes every Basic muscle a label leaves unlisted an expected zero. The mapping's `remaining` (D2) is separate, and it is what the scorer reads for the mapping's answer [A1].
2. The independent judge appointed by the owner fills the file outside the repository, and the file is hashed with `scripts/evaluate_routine_review.py hash-labels <path>`. The hash is a SHA-256 of the `labels` section as canonical JSON: sorted keys, no whitespace, UTF-8. The owner posts it on #871 as "Routine Review labels frozen: sha256 `<hash>`". Nobody gives the path to the implementing agent [C4].
3. The implementer records the hash as `labels_sha256` in `judged_set.json`. That commit comes before the first commit that contains `utils/routine_review_mappings.py`.
4. The implementer writes the mappings without seeing the labels and commits them as the **blind mapping commit**. They then give the owner that commit's full ID and its `mapping_version` (`SHIPPED_MAPPINGS.version`). Nothing changes the mapping file between this commit and the first run [A3].
5. Only after receiving both values does the owner hand over the labels. They are committed unchanged as `tests/fixtures/routine_review/judged_labels.json`. In the same commit, `judged_set.json` records `blind_mapping_commit` and `blind_mapping_version`, the two values given to the owner [A3]. A test pins the hash of the labels' `labels` section to `labels_sha256`.
6. The first run is `evaluate --first-run --expected-version <blind_mapping_version>`. It refuses, and writes nothing, unless the expected version equals the current `SHIPPED_MAPPINGS.version`. It writes the First-run section, `tests/fixtures/routine_review/first_run_mappings.json` (the canonical serialization of the mappings it ran with) and `tests/fixtures/routine_review/pass_register.json` ("Pre-registered mapping passes", below) [A3, A6]. A test pins three values as equal: the First-run section's `mapping_version`, `blind_mapping_version`, and the version computed from `first_run_mappings.json`.
7. A later label change goes only into a `label_changes` list in `judged_labels.json`. Each entry gives the exercise, the label before and after, the date, and the owner's decision quoted verbatim. The `labels` section itself never changes. The release candidate is scored with `label_changes` applied, in list order; the first run never is [C5].

*Commit survival* [A3]. The blind mapping commit and the first-run commit stay on the PR 1 branch exactly as they were made. Neither is squashed into another commit, and the branch is never rebased or force-pushed after the blind mapping commit. When `main` moves, `main` is merged into the PR 1 branch, and verification runs on that branch in the existing checkout. The merged tree is the tree a rebase would give, and no copy or worktree is made. A rewritten commit would leave the recorded ID pointing at nothing.

Five records make the freeze checkable:
- the owner's timestamped comment on #871;
- the blind mapping commit ID and `mapping_version`, given to the owner before the reveal and recorded in `judged_set.json`;
- the commit order on the PR branch, with both kept commits (GitHub keeps a PR's commit list after a squash merge);
- the hash pin;
- the first-run section and `first_run_mappings.json`, whose version equals the blind version.

Option B (labels committed first, author told not to read them) was not chosen.

*Scoring* (criteria 23, 25 and 26) compares the mapping's answer with the label for each of the 18 Basic muscles of every staple and judged exercise:

| Mapping answer vs label | Result |
|---|---|
| Same role: direct and direct, indirect and indirect, or zero and zero, where the mapping's zero is either listed or an unlisted muscle under `remaining="zero"` | correct |
| Credit where the label expects zero | error |
| A zero (listed, or unlisted under `remaining="zero"`) where the label expects credit | error |
| Direct where the label says indirect, or the reverse | error |
| `unknown` (listed, or unlisted under `remaining="unknown"`), or no mapping at all | withheld judgment, not an error |

The mapping's answer for an unlisted muscle is read only from the entry's `remaining` declaration; there is no default [A1]. An exercise is "answered completely" when none of its 18 answers is withheld, "partly" when some are, and "not at all" when all are. An entry with `remaining="unknown"` that leaves any muscle unlisted is therefore at best "partly". Utility candidates are scored the same way, counted or excluded against their labels.

*Evaluation report.* `docs/training-advisor/MAPPING_EVALUATION.md` is written only by `scripts/evaluate_routine_review.py evaluate` and contains:

- **Inputs:** the labels hash; the current `mapping_version`, which is the version the owner reads independently before his step-15 check [A3]; the blind mapping commit and version [A3]; the seed catalog hash; and the generator matrix and seeds.
- **First run:** written once by `evaluate --first-run --expected-version …`, which refuses to run if the section already exists or the version does not match [A3]. For the staples, the three synthetic cases (criteria 1, 10 and 11) and the 32, it gives errors by type and withheld judgments, the complete, partly and not-at-all counts, and every exercise–muscle pair that erred. It also carries **Pre-registered passes**, the human-readable form of `pass_register.json` [A6]. Later runs copy this section forward byte for byte [TS-4(b)].
- **Release candidate:** the same tables for the current mappings, scored against the labels with `label_changes` applied, together with the number of label changes applied [C5]; then the list of families and entries added, narrowed, replaced or removed since the first run, and the label changes with the owner's decisions. Each change gives its public basis: an evaluation-error fix, a registered pass on a named bucket, a staple completeness correction [C2], or the removal of an unjudged family the owner did not accept. No other kind of change is allowed, and a test checks this ("Pre-registered mapping passes", below) [PR-1, A5, A6].
- **Family coverage** [A5]: each family's members, and how many of them were judged. The families with no independently judged member are listed together, each marked as pending the owner's decision, accepted (with his words quoted from `tests/fixtures/routine_review/family_acceptance.json`), or removed. The same list appears in the description of the draft PR 1, for his decision at PR 1 review (Sequence step 11) [C1]. Q5 is decided.
- **Older-catalog drift** [PR-7, AR-1]: the number of shipped exact entries and family members that match no stored fingerprint on the initialized E2E-fixture catalog, with a count of the differing field names. This is the only measure of older-install drift available in the repository. The script builds that catalog with `build_e2e_scratch_catalog()` [R-TS-b].
- **Generated plans** (criterion 27): unresolved appearances and affected sets for each configuration and in total, from the `unresolved` field. There is no pass bar.
- **Closing line** [PR-1]: "No number in this report is computed from the owner's plan."

*Pre-registered mapping passes* [A6]. Which mapping passes PR 1 makes is fixed before the owner's private check by a tracked record, the **pass register**. `evaluate --first-run` writes it to `tests/fixtures/routine_review/pass_register.json` and into the First-run section, in the step-7 commit. That is strictly before the owner's check at step 8 and before any tuning commit. Its only evidence is the first run's generated-plans evaluation (criterion 27): the 270 generated plans on the reference catalog, reviewed with the blind mappings. Nothing from the owner's plan or his check enters it. The rule:

1. A group is a catalog `movement_pattern` bucket in the reference catalog, the same buckets as the selection rule; exercises with no pattern form the last bucket.
2. For each bucket b, U_b is the set of distinct exercise names in b that appear in an unresolved row (criterion 27's definition) of any generated plan, and S_b is the sum of those rows' affected sets over all generated plans.
3. Bucket b qualifies when U_b holds at least five names: the five-entry minimum.
4. The register lists each qualifying bucket with its U_b and S_b, in descending S_b, ties broken in `MovementPattern` enum order. No other bucket qualifies.
5. A pass on bucket b may add or change entries only for names in U_b: exact entries, family members, or fingerprints that meet the per-catalog rule (D2). It must add or change at least five entries; otherwise no pass is made on b.
6. During tuning, PR 1 makes no mapping change except: evaluation-error fixes (narrowing or replacing a family or entry that erred in the first run, criterion 26); registered passes; staple completeness corrections (below) [C2]; and, at PR 1 review, the removal of unjudged families the owner did not accept (A5).

Anything outside this rule stays unknown in PR 1. After PR 1, only independently justified public work in its own PR can address it (D7).

*Staple completeness correction* [C2]. Criterion 23 requires each of the eight staples to resolve through an exact reviewed entry and to match the judge's expected roles completely. A staple fails this check when, in the first run, it does not resolve through its exact entry, or any of its 18 answers is withheld or an error.
- Each staple that fails may get a targeted correction of its own exact entry only: its roles, `remaining` and fingerprints. The correction is made against that staple's labels as corrected by `label_changes`, which is what the release-candidate check uses. Whether a staple failed in the first run is still judged on the frozen labels [C5]. Each failing staple is corrected on its own; this is the manager's reading of "one of the eight required staples".
- The first-run result is preserved. The First-run section is still copied forward byte for byte, and `first_run_mappings.json` is unchanged.
- The correction appears in the Release-candidate change list with its public basis, "staple completeness correction".
- Fingerprints added by such a correction follow the per-catalog rule (D2).

The checks, in `tests/test_routine_review_evaluation.py`:
- **The register's own consistency.** Every listed bucket has at least five names, each name belongs to that bucket in the reference catalog, and the order follows S_b.
- **The change classification.** `classify_changes()` compares `first_run_mappings.json` with the shipped mappings. Every exercise whose entry, roles, `remaining` or fingerprints changed must be one of:
  - (a) under a family or entry that erred in the first run;
  - (b) in a registered bucket's U_b, with at least five changes counted for that bucket;
  - (c) a member of a family removed under A5;
  - (d) one of the eight staples that failed the completeness check in the first run, changed only in its own exact entry [C2].
- **The commit order.** The register's step-7 commit comes before any tuning commit. This is checked at PR 1 review from the PR's commit list, because a test cannot see branch history after a squash merge.

**D5 — The owner's-plan check (criteria 29 and 37)** [PR-1, PR-7, TS-13, A3, A6]

The check is `scripts/routine_review_owner_check.py`. It uses only the standard library (`argparse`, `json`, `urllib.request`) and imports nothing from `app`, `routes` or `utils`. It has three parts: `fetch_review(base_url)`, a pure `summarize(payload, accepted, expected_version)`, and `main()`.

- **Data.** It reads `GET /api/routine_review` for all routines from the app that is already running. Nobody copies `data/database.db`, and criterion 21 guarantees the read changes nothing.
- **When and where** [PR-1, R-PR-b, A6]. The first run happens **locally on the PR 1 branch, right after the first-run commit (Sequence step 7), which already holds the pass register (D4), and before any tuning or push (step 8)**. This checkout is the owner's install, so he starts the app from it with his normal launch and runs the script in his own terminal. No agent runs it, and PR 1 does not have to merge first. The check runs again before PR 2 ships (criterion 37, step 15).
- **Expected version** [A3]. `--expected-version <mapping_version>` is required: argparse refuses a run without it. The script compares the value with the `mapping_version` the app serves. On a mismatch it prints one line naming both versions, prints no counts and no exercise lines, and exits non-zero (code 2), on every run.
  - At step 8, the expected version is the blind mapping version. `senior-developer` states it, and the owner checks it against the value he received at the blind-mapping handover (D4) and against the report's Inputs.
  - At step 15, it is the version shipped on `main`. `senior-developer` states it, and the owner reads it independently from the Inputs section of `docs/training-advisor/MAPPING_EVALUATION.md` on `main`.
- **Target.** `--base-url` defaults to `http://127.0.0.1:5000`. The script also rejects a response that lacks `mapping_version` or `unresolved`.
- **Output, for the owner only.** For each unresolved row it prints the exercise, the routine, the sets, and one of: "no reviewed entry"; "catalog fields differ: <field names>", taken from `mismatch_fields` and never including values [PR-7]; or the unknown muscles. A two-line summary follows, so that the line he can share carries only the two publishable counts [C3]:
  - `unresolved_appearances=N affected_sets=M`
  - `local only: unaccepted=K mapping_version=…`

  Only the first line leaves his terminal [C3].
- **Accepted exercises.** `--accepted <file>` optionally names exercises the owner accepts as unresolved, one per line. He keeps that file outside the repository.
- **Ship check.** The script writes no file. It exits 0 only when the version matches and every unresolved exercise is accepted. The exit code is the owner's local ship check: it stays in his terminal, and `senior-developer` is not told it [C3].
- **Mapping passes are pre-registered, not driven by the check** [A6]. This replaces the earlier fix path, in which the owner shared names from his check. Which passes PR 1 makes is decided by the pass register alone (D4 "Pre-registered mapping passes"), written from generated-plan evidence before the owner's check. Nothing his check shows changes which passes are made, so no exercise name from the check reaches the implementing agent (the manager's reading). The five-entry minimum stays: a pass adds or changes at least five entries (exact entries, family members or fingerprints), and only for names the register lists for that bucket. A variant fingerprint must equal a row of a named public catalog and pass the per-catalog test (D2) [A2]. Anything outside the register stays unknown in PR 1. Later it can change only through independently justified public work in its own PR (D7): justified by public evidence, never attributed to the owner's plan, and never in PR 2.
- **Gaps after the check** [A6]. The owner decides locally, for each remaining gap, whether to accept it or to hold the interface release. Criterion 37 is unchanged: before PR 2 ships, every unresolved standard exercise on his plan is fixed or explicitly accepted. The owner decides that locally: he confirms PR 2's merge by name only when it holds, and otherwise holds the release. Only the two aggregate counts (unresolved appearances and affected sets) leave his terminal [C3].
- **No tracked attribution** [PR-1]. No tracked text — this plan, the report, commit messages or PR descriptions — ties a mapping change to the owner's plan.
- **What is published** [A6, C3]. PR 2's description carries only the two aggregate counts from the final check (unresolved appearances and affected sets). It does not state the exit status, or that every gap is accepted.
- **Tests** [TS-13, A3]. `tests/test_routine_review_owner_check.py` covers:
  - `--expected-version` is required; a mismatch exits non-zero and prints neither counts nor exercise names; a match proceeds [A3];
  - the exit code: 0 only when the version matches and every unresolved exercise is accepted;
  - rejecting a body that lacks `mapping_version` or `unresolved`;
  - an aggregate line that carries no exercise names;
  - no file written;
  - the "catalog fields differ" line naming fields without values;
  - a syntax-tree check that the script imports nothing from `app`, `routes` or `utils`;
  - one real `/api/routine_review` body from the Flask test client, on a synthetic plan, passed through `summarize()`.

**D6 — Front end (PR 2)** [TS-8, TS-10, PR-5, PR-6, AR-6, TS-11, TS-14, A1, A4]

| Concern | Decision |
|---|---|
| Markup | `templates/workout_plan.html`, directly after `#routine-tabs` and before `#superset-actions`. The toggle is `<button type="button" id="routine-review-toggle" class="ui-btn" aria-expanded="false" aria-controls="routine-review">Review this routine</button>`. The owner requested a visible frame during PR 2 screenshot review. The region is `<section id="routine-review" class="routine-review" aria-labelledby="routine-review-heading" data-review-state="closed" data-review-handled="0" hidden>`. This is the button-plus-region pattern `#filters-toggle` already uses. The page renders it closed on every load. |
| Content | When the review is ready, the region shows, in order: the scope line; the headline and, if incomplete, the incomplete marker; the not-counted line when there is one; the muscle list, one row per muscle, each followed by its contribution rows (a muscle with no established credit and an unknown contribution reads "credit unknown"; one with a positive known amount and an unknown contribution reads "at least N credits") [A4]; the exercises section; the excluded list; the unsupported list; and the two-methods line, which always shows (criterion 10). |
| Exercise detail [TS-10] | In the exercises section, each counted row is a `<button type="button" aria-expanded="false" aria-controls="routine-review-exercise-<plan_row_id>">`, for example "Bench Press · 3 sets". Expanding it shows the row's roles in words: direct, indirect, each listed reviewed zero and each listed unknown. Then exactly one remainder line follows, read from `roles.remaining`: "All other muscles — reviewed: no credit" or "All other muscles — not yet reviewed" (criterion 9) [A1]. For a row with no mapping it says "Exercise mapping unavailable." and shows no remainder line. Open details stay open across in-page refreshes, held in memory by plan row id and never stored; a reload starts with all of them closed. |
| Module | `static/js/modules/routine-review.js` (new). `createRoutineReview({ toggle, region, getScope, api })` returns an instance that holds all state, so each Vitest case can build a fresh one. `initializeRoutineReview()` wires the page's instance with `getScope = () => workoutPlanState.currentRoutineTabFilter`. The same file exports the small pure helpers `formatCredits`, `scopeLabel` and `reviewRequest(scope)`, which returns the method, URL and body of the review request; it replaces the earlier `reviewUrl` [C7]. `initializeWorkoutPlan()` in `static/js/app.js` calls it, next to `initializePlanVolumePanel()`. |
| Events | A new `notifyPlanViewChange(scope)` in `static/js/modules/workout-plan-events.js` dispatches `workout-plan:view-change`. `static/js/modules/workout-plan.js` calls it in two places. The first is the end of `renderWorkoutPlan()`, which covers every refresh that refetches the plan: an execution-style save, add, remove, clear, superset link, and the fallback to All. The second is the `onRoutineTabSelect` callback, which covers tab clicks. `workout-plan-table.js` is not edited. The review also listens to the existing `workout-plan:volume-affecting-change`, which covers set edits and swaps that update the row in place. |
| One stale signal | Both events call one function, `invalidate()`. While the review is closed, it does nothing (criterion 19). While the review is open, it calls `load()`. Opening the review always calls `load()`. |
| Scope change | A different scope updates the scope line at once, clears the body and sets `data-review-state="loading"` (criterion 12). The same scope keeps the current result visible, sets `data-review-state="updating"` and `aria-busy="true"`, and shows "Updating…". |
| Late responses | Each `load()` takes `ticket = ++latest`. A response renders only if its ticket is still the latest and the review is still open; any other response is dropped (criteria 17–18). There is no `AbortController`. The call follows `reviewRequest(scope)` [C7]. On the All tab it is `api.get('/api/routine_review', { showErrorToast: false, showLoading: false, retries: 0 })`. On a routine tab it is `api.post('/api/routine_review', { routine: <name> }, { showErrorToast: false, showLoading: false, retries: 0 })`. No request the review sends carries a routine name in its URL (C7 record). |
| Settle signal [TS-8, R-TS-h] | Whenever a response is handled (rendered, dropped, or failed), the module increments `data-review-handled` on the region. A browser test reads the starting count only after the newer response has rendered and while no other request is pending. It then releases the held response, waits with `page.waitForResponse` and then for the counter to increase, and only then asserts. Vitest pins the increment on the dropped-response path and on the error path. |
| Failure | The `error` state shows "Review unavailable · Retry", where Retry is a button that calls `load()`. There is no toast, modal or overlay, so the plan stays editable (criterion 20). |
| Focus | Focus never falls to `<body>`. When the region re-renders while focus is inside it, focus goes to: Retry in the failure state; otherwise the element with the same role and plan row id, if it still exists; otherwise the region heading, which has `tabindex="-1"`. When focus is outside the region, it stays where it is. |
| Empty | When the scope has no rows, the state is `empty` and the empty-state line shows instead of an error (criteria 14–15). After a routine's last exercise is removed, the page falls back to All, `renderWorkoutPlan()` sends a view change, and the All result replaces any response for the emptied routine. |
| Persistence | The review reads and writes nothing in `localStorage` or `sessionStorage` (criterion 36). |
| Numbers and units [PR-6] | Credits follow the drawer's convention: whole numbers as they are, anything else to one decimal (Q1). Credits always carry the word "credit" or "credits", and contribution rows show the raw sets beside the credits (see the wording table). |
| Muscle names [PR-5] | The review shows the `BASIC_MUSCLE_GROUPS` strings exactly as the Volume targets drawer does (for example "Front-Shoulder"), in both naming modes. It does not listen to `filterViewModeChanged` (Q11). |
| Layout and style [AR-6, TS-11] | All styles go in `static/css/pages-workout-plan.css`, including both themes, and are appended after the `workout-dropdowns` layer block (lines 6–77, pinned by `tests/test_css_wp4_4_a_baseline_contracts.py`), at the end of the file. There is no `!important`, no transition or animation (so `tests/css_motion_scope.cjs` is not edited), no empty rule, and no selector containing `.routine-tab`. The toggle is hidden while `data-plan-state="loading"`, as the tabs are. Long names wrap. The region adds no horizontal overflow at 320 px, and the table region keeps its #848 fit at 1920 and 2560 px. The CSS change is committed before full pytest runs [TS-11(c)]. |
| `data-review-state` | One of `closed`, `loading`, `updating`, `ready`, `empty` or `error`. |
| Comment update [TS-14] | `static/js/modules/__tests__/exercises.test.js:41-46` currently says the only `volume-affecting-change` listener is debounced. The new comment says the review adds an undebounced listener, whose correctness rests on its ticket and not on call order, and that no relation described there becomes a contract. The edit is comment-only, so no case identity changes. |

**D7 — Pull requests and migration notes** [PR-1, PR-2, PR-3, PR-4, A3, A5, A6]

| PR | Contents | Closes |
|---|---|---|
| PR 1 — "Routine Review: reviewed mappings, credit count and read-only API (#871)" | `utils/routine_review.py`; `utils/routine_review_mappings.py`, including the evaluation-error fixes and the registered passes made during tuning; the route; the judged set and labels; `first_run_mappings.json`, `pass_register.json` and `family_acceptance.json`; the evaluation script and report; the owner-check script; ADR-016; this planning document; the pytest files and helper; the regenerated inventory. | — |
| PR 2 — "Routine Review disclosure on Workout Plan (#871)" | The route change in `routes/workout_plan.py`, which moves the one-routine form to a POST body, and its route tests [C7]; the template, JS module, events and CSS; the Vitest file, its pins and the comment update; the browser-test extensions and the mock fixture; the visual baselines; the `APP_FLOW.md` and `CSS_OWNERSHIP_MAP.md` rows; and the ADR-016 Context sentence in `docs/DECISIONS.md`, corrected to name both forms [C7]. | #871 |

PR 1 is pushed only after the first-run commit, the owner's first check and the tuning (Sequence steps 7–10). After the blind mapping commit, its branch is never rebased or force-pushed (D4 "Commit survival") [A3]. PR 2 is verified on a base rebased onto `main` after PR 1 merges. PR 2 is opened ready for review, and work stops there. PR 1 is opened as a **draft** to collect the owner's family decisions. It is marked ready for review only after the full gate has run on the revision that follows those decisions (Sequence step 11), and work stops there [C1]. A merge needs the owner's confirmation naming the PR.

*Mapping changes after PR 1* [R-PR-c, A6]. PR 2 carries no mapping change. After PR 1 merges, a mapping changes only through independently justified public work, which:
- goes in its own PR, never in PR 2;
- is justified by public evidence, such as generated-plan evidence, a newly judged set or a catalog change;
- adds or changes at least five entries;
- keeps zero errors;
- is never attributed to the owner's plan.

The owner's check never prompts such a PR (the manager's reading of Q6). Before PR 2 ships, every remaining gap on his plan is either accepted or PR 2 is held (criterion 37, Sequence step 15).

**ADR-016** (in PR 1, `docs/DECISIONS.md`) records:

1. **Definition.** A Routine Review credit is 1 per set for a reviewed direct role and 0.5 for a reviewed indirect role, with one role per muscle per exercise; credits never add across roles. "Direct" and "indirect" are reviewed roles from `utils/routine_review_mappings.py`, not the catalog's primary, secondary and tertiary columns.
2. **Against ADR-009** [PR-2]. Volume targets, and the summary pages' Total mode, credit catalog roles at 1, 0.5 and 0.25 and add them when one muscle appears in several roles ("credited the sum"). Direct Only counts catalog primary sets at 100%. Four Weighted Pull Ups sets (catalog Lats / Biceps / Biceps) give 3.0 biceps in Volume targets and Total mode, and 2.0 biceps credits in the review.
3. **Formats and utility** [PR-4]. Volume targets (`aggregate_planned_sets()`) counts every row, including EMOM, AMRAP and Mobility/Recovery rows. The review counts only standard-format rows that are not excluded. Worked example, criterion 5: changing a standard row to EMOM leaves the drawer unchanged and drops that row's sets from the review.
4. **Neighbouring views** [PR-3]. Weekly Summary and Session Summary (Raw, Effective, Total and Direct Only) remain the Analyze views of planned volume, and Session Summary already groups by routine. The review sits beside them on Plan and neither replaces them nor merges with them; any consolidation needs an owner decision.
5. **Keep them apart.** The counts are not to be merged; the tests pin both worked pairs.

The PR 1 description carries this migration note (refactor invariant, root `CLAUDE.md` §1):

> "Adds a read-only `GET /api/routine_review` on the existing `workout_plan` blueprint and a new count, Routine Review credits (ADR-016). A reviewed direct role earns 1 credit per set and a reviewed indirect role 0.5; the strongest role counts once per muscle per exercise; only standard-format, non-excluded rows count. No existing calculation, response shape, schema or stored value changes, and there is no migration. The new count differs from Volume targets (`get_volume_progress()`, additive 1 / 0.5 / 0.25 by catalog column, ADR-009) in two ways. First, the weights: four Weighted Pull Ups sets give 3.0 planned biceps sets and 2.0 biceps credits, and three Barbell Curl sets plus one Weighted Pull Ups set give 3.75 and 3.5. Second, the rows: Volume targets counts EMOM, AMRAP and Mobility/Recovery rows and the review does not, so changing a row to EMOM leaves the drawer unchanged and drops that row from the review. Weekly Summary and Session Summary are unchanged; the review sits beside them. `tests/test_routine_review_routes.py` pins both pairs."

The PR 1 description also states that:
- the mapping lives in a Python module, so criterion 35 does not arise;
- the labels hash matches the owner's comment on #871;
- the first-run numbers, the release-candidate numbers, the withheld counts and the older-catalog drift count are as reported;
- the blind mapping commit ID and `blind_mapping_version`, and that the First-run section matches that version [A3];
- the pass register's qualifying buckets, and the passes made on them [A6];
- the families with no independently judged member, listed together for the owner's decision; after his decision, the ones he accepted (his words quoted) and the ones removed [A5].

It gives no owner-plan counts, and it attributes no mapping change to the owner's plan [PR-1, A6].

The PR 2 description carries:
> "Adds the Review this routine disclosure, with no stored state. Adds the `workout-plan:view-change` event; the Volume targets drawer and its events are unchanged. The review shows Basic group names in both naming modes. Plan visual captures change, with the owner's sign-off on Windows and Linux."

It also gives the two aggregate counts from the final owner check (D5), and nothing else from that check: neither its exit status nor a statement that every gap is accepted [A6, C3]. It lists the extended browser specs.

Because PR 2 changes how one routine's review is requested, its description also carries this migration note (refactor invariant, root `CLAUDE.md` §1) [C7]:
> "Moves the one-routine form of the Routine Review request from the `?routine=<name>` query parameter of `GET /api/routine_review` to `POST /api/routine_review` with the JSON body `{"routine": "<name>"}`, so that no request the review sends puts a routine name in its URL. The parameterless `GET /api/routine_review`, which reviews all routines once each, is unchanged, and so is the response shape. The POST form writes nothing. No schema, stored value or calculation changes. A request whose query string carries `routine` now returns 400 `VALIDATION_ERROR`."

It also gives the result of the recorded request-line check from Sequence step 16 (C7 record) [C7].

**D8 — Test catalogs, ownership and boundaries** [TS-2, TS-3, TS-4, TS-5, TS-7, A1, A2, A3, A5, A6]

*Catalog helper.* `tests/routine_review_support.py` is a new helper module, not a test file, and `tests/conftest.py` is not edited. It provides:

- `build_reference_catalog(path)`: copies `data/catalog.seed.db` to `path`, assigns `utils.config.DB_FILE` through `pytest.MonkeyPatch.context()` (so it is always restored, even at module scope), and runs `run_all_initializers(force_base=True)` [R-TS-g]. This is the fresh-install first-launch state, and it is the reference (D2).
- `build_e2e_catalog(path)` [R-TS-d]: follows the pattern already used in `tests/test_visual_capture_contracts.py`. It runs `e2e/scripts/prepare_e2e_db.py --output <path>` as a **subprocess**, as `:82-117` does. Then, with `utils.config.DB_FILE` assigned through `pytest.MonkeyPatch.context()`, as `:359-383` does, it runs `run_all_initializers(force_base=True)` and `upgrade_catalog_from_seed()`, as the app's startup does. Calling `prepare()` in-process is rejected for two reasons: `apply_migrations()` reassigns `utils.config.DB_FILE` and never restores it (`e2e/scripts/prepare_visual_db.py:83-84`), and the import leaves `e2e/scripts` on the pytest process's `sys.path`. The subprocess keeps both effects out of the test process and reuses a precedent the suite already trusts.
- `copy_catalog_rows(source_path, dest_db, names)` [R-TS-e]: copies the named `exercises` rows, and their `exercise_isolated_muscles` rows, into a test's database. It copies only the columns both databases share; the visual fixture, for example, lacks `youtube_video_id`.

Each test module that needs real rows builds the catalogs once through module-scoped fixtures. That needs `--dist loadfile` under xdist, which is already the documented parallel lane.

*Real-data exercises.* `E2E_REAL_DATA_EXERCISES` in `tests/test_routine_review_mappings.py` lists every exercise whose credits a browser test asserts with real data: at least Bench Press, Weighted Pull Ups and Barbell Curl. `automation-qa` keeps the list in step with the specs. The mappings test asserts that each listed exercise, and each staple, resolves through the same exact entry with the same roles in both catalogs.

*Who writes which test, and when* [TS-4(c)]:

| Test file | Author | Step | Covers |
|---|---|---|---|
| `tests/routine_review_support.py` | automation-qa | 2 | The catalog builders and the row copier. |
| `tests/test_routine_review.py` | automation-qa | 2 | Criteria 1–9, 12, 27 (the unit case) and 28. The remainder declaration [A1]: for `remaining="zero"` and `remaining="unknown"`, the credits, lower bounds, contributions, status and unresolved counts; and a row with no mapping has `roles.remaining` `null` and adds no lower bound. Boundary tests: subprocess import-order checks importing `utils.routine_review` and `routes.workout_plan` in either order (the pattern in `tests/test_workout_plan_service.py:149-178`). A syntax-tree check that `utils/routine_review.py` and `utils/routine_review_mappings.py` import nothing from `routes`, and that `utils/routine_review.py` imports none of the five modules named in D3 [TS-5]. |
| `tests/test_routine_review_routes.py` | automation-qa | 2 | Criteria 5, 10 (the API half), 11, 13, 15 and 21; the exact key sets, including `roles.remaining` [TS-7, A1]; the E2E-catalog assertion: four Weighted Pull Ups sets copied from the E2E catalog give 3.0 planned biceps sets on `/api/volume_progress` against a Basic target and 2.0 credits on `/api/routine_review` [TS-2]; the logging check, in which no log record emitted during review requests on a synthetic plan contains any of its exercise or routine names, including on the 500 path [R-PR-d]; and two cases with synthetic names [C6]: stored text that is not valid UTF-8 makes the review fail with a fixed message, and no log record carries that text; a one-routine request whose plan read triggers the slow-query warning leaves the routine name out of every record's message, exception text and attributes. PR 1 sent that request as `?routine=<name>`; from step 13 it is the POST form, with `{"routine": "<name>"}` in the body [C7]. |
| `tests/test_routine_review_mappings.py` | automation-qa | 2 | The data rules: valid muscles, one role per muscle, the catalog-named-muscle rule, non-empty sources, a deterministic version. The remainder declaration [A1]: every exact entry and family declares `remaining`, the value is one of the two, and constructing an entry without it fails. The per-catalog fingerprint test [A2]: each stored fingerprint's eight values equal that exercise's row in the initialized catalog it names (reference or E2E fixture, built with the helpers above); every exact entry, family member and utility exception keeps at least one `catalog="reference"` fingerprint. The family test [A5]: every shipped family has a member among the 32 judged exercises in `judged_set.json`, or its key is on the accepted list in `family_acceptance.json`. It is red, by design, until the owner's family decision at Sequence step 11, and its failure message names the pending families. Family members satisfying their keys; `resolution == "exact"` for the eight staples, Weighted Pull Ups and Barbell Curl in both catalogs [AR-4, AR-1]; the upgrade pin, which builds the reference catalog, copies it, runs `upgrade_catalog_from_seed()` and then `run_all_initializers(force_base=True)` on the copy, and asserts that all eight fingerprint fields are unchanged for every row [R-TS-f]; shipped utility exceptions against the labels, which reads the labels. |
| `tests/test_routine_review_evaluation.py` | automation-qa | 2 | The guard and build-path tests on `build_scratch_catalog()` and `build_e2e_scratch_catalog()`: they refuse the live path and an outside path while writing nothing and leaving `DB_FILE` unchanged, and accept a temporary scratch path (D4) [TS-1, R-TS-a, R-TS-b]. Structural checks on the committed `judged_set.json`: 32 distinct exercises, no staple, Weighted Pull Ups, Barbell Curl or Mobility/Recovery exercise, every name in the reference catalog, bucket counts consistent with the recorded rule, with no `select` re-run and no seed-hash pin [TS-4(a)]. Scorer unit tests on synthetic labels, including unlisted muscles read from `remaining`, scored as an answer under `"zero"` and withheld under `"unknown"` [A1]. First-run refusal and byte-for-byte copy-forward [TS-4(b)]. `--first-run` refuses a mismatched `--expected-version` and writes nothing [A3]. The labels pin, zero errors, and whether the report matches the shipped `mapping_version`; these read the labels and the report. The version pin [A3]: the First-run section's `mapping_version`, `blind_mapping_version` in `judged_set.json`, and the version computed from `first_run_mappings.json` are equal. The pass register's consistency, and the change-classification check, including kind (d), the staple completeness correction, which must touch only the failing staple's own exact entry and must leave the First-run section and `first_run_mappings.json` unchanged (D4 "Pre-registered mapping passes") [A6, C2]. |
| `tests/test_routine_review_owner_check.py` | automation-qa | 2 | D5, including the required `--expected-version` and the mismatch exit [TS-13, A3]. |
| `tests/test_routine_review_routes.py`: the mock-parity test, the request-contract tests and the request-log test [C7] | automation-qa | 13 | **Mock parity:** every payload in `e2e/fixtures/routine-review-mocks.json` has the D1 key sets, `roles.remaining` included, and the value types of a real `review_rows()` result [TS-7, A1]. **Request contract** [C7]: the parameterless GET reviews all routines once each (`scope.kind` `"all"`); a POST with the JSON object body `{"routine": "<name>"}` reviews that routine (`scope.kind` `"routine"`) with the same `data` shape; a GET or POST whose query string carries `routine`, with any value, returns 400 `VALIDATION_ERROR` "Send the routine in the request body", and the response does not contain the value; a POST whose body is missing, is not a JSON object, or has no string `routine` returns 400 "routine is required"; a body `routine` that is blank after trimming returns 400 "routine must not be blank"; and repeated POSTs change no table (criterion 21). PR 1's route tests that send `?routine=<name>` move to the POST form, because the query form now returns 400. **Request log** [C7]: the test serves the app through a real Werkzeug development server (`werkzeug.serving.make_server`, the request handler `app.run` uses), captures the `werkzeug` logger, and sends the interface's POST with a synthetic routine name. It asserts that the response reviews that routine; that no captured record contains the name, raw or percent-encoded; and that the captured records do contain the `POST /api/routine_review` request line, so the capture is proven to see request lines. |
| `e2e/fixtures/routine-review-mocks.json`, and the extensions to `e2e/workout-plan.spec.ts`, `e2e/volume-progress.spec.ts` and `e2e/accessibility.spec.ts` | automation-qa | 13 | The browser criteria (traceability), including, from mocks, the exercise detail's remainder line for both `remaining` values and the "credit unknown" and "at least N credits" muscle rows [A1, A4]. The request-line assertion, in the Routine Review block of `e2e/workout-plan.spec.ts` [C7]: with a synthetic routine on the plan, the test selects its tab, opens the review, switches tabs and triggers an in-place refresh. It asserts that each one-routine review request is a POST to `/api/routine_review` with an empty query string and the routine in its JSON body, and that no request URL the page sends during that flow contains the synthetic name. |
| `static/js/modules/__tests__/routine-review.test.js`, the pins in `tests/test_vitest_inventory_contracts.py`, and the comment in `exercises.test.js` | senior-developer | 14 | Vitest sits outside `automation-qa`'s `tests/**` and `e2e/**` boundary ([historical role boundaries](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/90c11e67c44e72062d83b022f1d641f5442a92c5/docs/ai_workflow/AUTONOMY.md)). The Vitest cases include the remainder line for both values and no remainder line for a row with no mapping [A1], and "credit unknown" when no credit is established versus "at least N credits" when a positive amount is known [A4]. |

*Option A rule* [TS-4(c)]. The tests that read `judged_labels.json` or the report are written from the brief alone and contain no labels. They stay red until steps 6–10, which is expected and recorded. The mapping author (`senior-developer`) does not write or edit them before step 7; if one needs a change before then, `automation-qa` makes it. The family test [A5] stays red until the owner's family decision at step 11. While it is red, PR 1 is a draft, and the full gate runs only on the revision after the decision [C1].

*Browser-test rules* [TS-8, TS-9]:
- Late-response tests (criteria 17–18) hold the earlier response with `page.route` and give it a visibly different body. They read the starting `data-review-handled` count only after the newer response has rendered and while no other request is pending [R-TS-h]. Then they release the held response, wait for `page.waitForResponse` and for the counter to increase, and only then assert. Each test is shown to fail when the ticket check is removed, and that mutation is reverted.
- Vitest (`routine-review.test.js`) pins the `data-review-handled` increment on the dropped-response path and on the error path [R-TS-h].
- No `waitForTimeout`.
- The criterion-20 block and the Retry-by-keyboard block each take anchored console-allowlist entries for Chromium's "Failed to load resource: the server responded with a status of 500 (Internal Server Error)" and for the `[req_…] API Error:` line from `fetch-wrapper.js`, following `e2e/workout-plan.spec.ts:855-868` and `:1962-1970`.
- New tests take `test` from `e2e/console-guard.ts`. In `e2e/volume-progress.spec.ts` they take the strict `test` that file already imports from `e2e/strict-fixtures.ts`.

### Proposed wording for Gate 1 [PR-6]

Section 0 fixed some copy as final: "Review this routine", "All routines, once each", the not-counted line, the two-methods line, "at least" and "Review unavailable · Retry". The rest is proposed below for the owner to accept or edit. It uses "credit", "direct" and "indirect" as the signed two-methods line does (Q9).

| Where | Proposed text |
|---|---|
| Incomplete marker beside the headline (criterion 8) | "Incomplete review — the muscle totals leave out sets the app could not credit." |
| Headline | "5 prescribed sets" / "1 prescribed set" |
| Not-counted line, singular | "1 set not counted toward muscle credits — exercise mapping unavailable." |
| Scope line, one routine | The selected tab's label, as the tab shows it. |
| Muscle row [PR-6] | "Biceps — 2 credits", "Chest — 1 credit", "Triceps — 1.5 credits" |
| Muscle row with a lower bound and a positive known amount [PR-6, A4] | "Biceps — at least 2 credits" |
| Muscle row with no established credit and an unknown contribution [A4] | "Biceps — credit unknown" (Q3, decided) |
| Contribution row [PR-6] | "Weighted Pull Ups · 4 sets · indirect · 2 credits"; for an unknown role, "Weighted Pull Ups · 4 sets · role not yet reviewed" |
| Exercise detail button | "Bench Press · 3 sets" |
| Exercise detail, roles | "Direct — 1 credit per set", "Indirect — 0.5 credit per set", "Reviewed: no credit", "Not yet reviewed" |
| Exercise detail, remainder line [A1] | "All other muscles — reviewed: no credit" (`remaining="zero"`) / "All other muscles — not yet reviewed" (`remaining="unknown"`) |
| Exercise detail, no mapping | "Exercise mapping unavailable." |
| Excluded list heading | "Not counted: mobility or recovery" |
| Unsupported list heading and rows | "Not counted: format not supported", with rows such as "EMOM · 10 rounds" and "AMRAP · 3 sets" |
| Unsupported row whose stored style is blank or unrecognized [R-PR-e] | "Unrecognized format · 3 sets" |
| Loading / updating | "Loading review…" / "Updating…" |
| Empty state | "No exercises to review." |

On the All tab, the button still reads "Review this routine" (final copy), and the scope line says "All routines, once each".

**Artifacts**

PR 1:

| Path | Change | Notes |
|---|---|---|
| `utils/routine_review.py` | new | `REVIEW_DEFAULT_STYLE`, `build_routine_review()`, `review_rows()`, `resolve_roles()` and the read query (D1, D3). |
| `utils/routine_review_mappings.py` | new | The dataclasses with fingerprint tuples, `EXACT`, `FAMILIES`, `UTILITY_EXCEPTIONS`, `SHIPPED_MAPPINGS` and the content-hash version (D2). |
| `routes/workout_plan.py` | modify | One `GET /api/routine_review` handler and one import. |
| `scripts/evaluate_routine_review.py` | new | Import-safe; `assert_scratch_database()`; subcommands `select`, `labels-template`, `hash-labels`, `list-family` and `evaluate [--first-run --expected-version <v>]` (D4) [A3]. |
| `scripts/routine_review_owner_check.py` | new | Standard library only; requires `--expected-version` (D5) [A3]. |
| `tests/fixtures/routine_review/judged_set.json` | new | The list, the rule, its inputs and `labels_sha256`, plus `blind_mapping_commit` and `blind_mapping_version`, recorded in the step-6 commit [A3]. |
| `tests/fixtures/routine_review/judged_labels.json` | new | The independent judge's labels, frozen by the owner, committed at the reveal, with `label_changes` [C4]. |
| `tests/fixtures/routine_review/first_run_mappings.json` | new | The canonical mapping the first run used, written by `evaluate --first-run` in the step-7 commit [A3, A6]. |
| `tests/fixtures/routine_review/pass_register.json` | new | The pre-registered passes, written by `evaluate --first-run` in the step-7 commit (D4) [A6]. |
| `tests/fixtures/routine_review/family_acceptance.json` | new | The owner's acceptance of unjudged families: family key, his words quoted, the date and a link to his PR 1 comment, recorded at step 11 [A5]. |
| `docs/training-advisor/MAPPING_EVALUATION.md` | new | The generated report (D4). |
| `docs/training-advisor/PLANNING.md` | new (tracked) | This document (Q6 covers Plan v1's retained wording). |
| `docs/DECISIONS.md` | modify | ADR-016 (D7). |
| `tests/routine_review_support.py` | new | The catalog builders and row copier (D8). |
| `tests/test_routine_review.py`, `tests/test_routine_review_routes.py`, `tests/test_routine_review_mappings.py`, `tests/test_routine_review_evaluation.py`, `tests/test_routine_review_owner_check.py` | new | D8 authorship table. |
| `docs/test_inventory/TEST_INVENTORY.md`, `.json` | regenerate | For the new pytest files. |

PR 2:

| Path | Change | Notes |
|---|---|---|
| `routes/workout_plan.py` | modify | The `/api/routine_review` handler accepts GET and POST: the one-routine form moves to a JSON body, and a `routine` query parameter returns 400 (D1) [C7]. |
| `templates/workout_plan.html` | modify | The toggle and region below the tabs (D6). |
| `static/js/modules/routine-review.js` | new | The disclosure, exercise details, sequencing, settle counter and rendering (D6). |
| `static/js/modules/workout-plan-events.js` | modify | `notifyPlanViewChange()`. |
| `static/js/modules/workout-plan.js` | modify | Two calls to `notifyPlanViewChange()`. |
| `static/js/app.js` | modify | Imports and calls `initializeRoutineReview()`. |
| `static/css/pages-workout-plan.css` | modify | Review styles appended at the end, for both themes. |
| `static/js/modules/__tests__/routine-review.test.js` | new | Runs in jsdom. |
| `static/js/modules/__tests__/exercises.test.js` | modify (comment only) | TS-14. |
| `tests/test_vitest_inventory_contracts.py` | modify | `EXPECTED_TOTAL_CASES`, `EXPECTED_TOTAL_FILES` and `EXPECTED_PER_FILE`. |
| `tests/test_routine_review_routes.py` | modify | The mock-parity test, the request-contract tests and the request-log test; PR 1's `?routine=<name>` requests move to the POST form (D8) [C7]. |
| `e2e/fixtures/routine-review-mocks.json` | new | Every mocked review payload (TS-7). |
| `e2e/workout-plan.spec.ts` | modify | A new "Routine Review" describe block; the "returns to All" characterization (`:1745`) extended; the #848 fit loop (`:3105`) extended with the review open. |
| `e2e/volume-progress.spec.ts` | modify | Criteria 10 and 13. |
| `e2e/accessibility.spec.ts` | modify | Scans of the named states, and the keyboard path. |
| `e2e/fixtures.ts` | modify | `API_ENDPOINTS.ROUTINE_REVIEW` only. |
| `e2e/workout-plan-desktop-contract.spec.ts` | modify only if needed | Its section-order assertion. It is run explicitly either way. |
| `e2e/__screenshots__/win32/…`, `e2e/__screenshots__/linux/…` | regenerate after owner approval | Only the Plan captures that change. |
| `docs/product/APP_FLOW.md` | modify | A row for Review this routine → `GET /api/routine_review` on the All tab and `POST /api/routine_review`, with the routine in its body, on a routine tab [C7], with its success, empty and failure outcomes, cross-referencing Weekly Summary and Session Summary [PR-3]. The Muscle naming mode section gains a sentence listing the Volume targets drawer and Routine Review as surfaces that do not follow the toggle [PR-5]. |
| `docs/CSS_OWNERSHIP_MAP.md` | modify | The `pages-workout-plan.css` row gains "Routine Review disclosure". |
| `docs/DECISIONS.md` | modify | ADR-016's Context line says the review is "served by `GET /api/routine_review`". PR 2 corrects that sentence to name both forms, and changes nothing else in the ADR [C7]. |
| `docs/test_inventory/…` | regenerate | For the Vitest and Playwright count changes, and the pytest count change from the new route tests [C7]. |

**Effort**: L overall. PR 1 is L, mostly the time to author and validate the mappings; PR 2 is M.

**Owner**:
- `automation-qa` writes the pytest and Playwright acceptance tests (D8).
- `senior-developer` writes everything else, including the Vitest cases.
- The owner appointed the independent judge who labelled the judged set [C4]. He receives the blind mapping commit and version before he reveals the judge's labels, runs his check, decides which unjudged families ship and which gaps to accept, and approves the visuals and the merges.

**Depends on**:
- Gate 1: approved by the owner on 2026-12-08 with corrections C1–C3, and no question remains open. The blocking-finding recheck is recorded: TS-1 and TS-2 are cleared, and PR-1 is cleared on the reviewer's stated condition, which is applied. Neither the A1–A6 amendments nor the C1–C3 corrections were reviewed by the council reviewers.
- #848 (merged, `37ae8388`) and #865 (merged, `ecf81340`).
- The blind mapping handover before the owner reveals the independent judge's labels [C4]; the labels before the first evaluation; and his first check after the first-run commit, which holds the pass register, and before the tuning [PR-1, R-PR-b, A3, A6].
- The owner's family decision while PR 1 is a draft, before the full gate and before PR 1 is marked ready [A5, C1].
- PR 1's merge before PR 2 is verified on a base rebased onto `main`, and any post-PR 1 mapping PR (D7) merged before PR 2 ships.

All work happens sequentially in the existing checkout, with no worktree. Commits stage named paths only, because the checkout is shared.

**Sequence**

| # | Who | Step |
|---|---|---|
| 1 | manager / owner | Record the blocking-finding recheck; Gate 1. |
| 2 | automation-qa | Write the failing PR 1 pytest files and the helper (D8), before any production code exists. |
| 3 | senior-developer | Write `scripts/evaluate_routine_review.py`, guard first; run `select`, and run `labels-template` with an output path outside the repository; commit `judged_set.json` locally. Nothing is pushed. |
| 4 | independent judge (Codex) / owner | The independent judge labels outside the repository; the labels are hashed, and the owner posts the hash on #871 (Option A) [C4]. |
| 5 | senior-developer → owner | Commit `labels_sha256`. Write `utils/routine_review.py`, the route, the mappings (without the labels; every entry declares `remaining`), ADR-016 and the owner-check script, until the step-2 tests pass, apart from those that read the labels or the report. Commit the mappings as the **blind mapping commit**, then give the owner its full commit ID and `mapping_version`. The mapping file does not change again before step 7 [A1, A3]. |
| 6 | owner → senior-developer | Only after receiving both values, hand over the labels. Commit `judged_labels.json`, and record `blind_mapping_commit` and `blind_mapping_version` in `judged_set.json` in the same commit; the hash pin passes [A3]. |
| 7 | senior-developer | Run `evaluate --first-run --expected-version <blind_mapping_version>`. It writes the First-run section, `first_run_mappings.json` and the pass register (`pass_register.json`). Commit them as they ran, in a commit of their own, before any tuning; this commit precedes the owner's check [A3, A6]. |
| 8 | owner | Before any tuning, and with `senior-developer` paused, start the app from this checkout (the PR 1 branch) and run `scripts/routine_review_owner_check.py --expected-version <v>` in his own terminal. `senior-developer` states `v`, the blind version; the owner checks it against the value from step 5 and the report's Inputs. He decides locally, gap by gap, whether to accept or to hold the interface release. Only the two aggregate counts leave his terminal; the exit code stays local and `senior-developer` is not told it. Nothing from this check changes the passes [PR-1, R-PR-b, A3, A6, C3]. |
| 9 | senior-developer | Tuning, as one body of work. Fix evaluation errors by narrowing or replacing any family or entry that produced one. Correct, in its own exact entry only, any staple that failed the completeness check (criterion 23) in the first run on the frozen labels; make the correction against its labels as corrected by `label_changes` [C2, C5]. Make passes only on buckets in the pass register, each adding or changing at least five entries for names in that bucket's list. Re-run `evaluate` until there are zero errors and the change-classification check passes [R-PR-a, R-PR-b, A6]. |
| 10 | senior-developer | Commit the tuning, the mapping changes and the regenerated report together. Commit messages describe changes only by their public basis: an evaluation-error fix, a staple completeness correction [C2], or a registered pass on a named bucket. If the tuning spans several local commits, squash only those before pushing. The step-5 blind mapping commit and the step-7 first-run commit stay separate and are never rewritten [PR-1, R-PR-b, A3, A6]. |
| 11 | senior-developer / owner | In this order [A5, C1]:<br>(i) `senior-developer` runs the PR 1 targeted pytest list, in which the family test is the only expected red; pushes; and opens PR 1 as a **draft**, with the unjudged families listed together in its description.<br>(ii) The owner states on the PR which of those families he accepts. This is a decision, not a merge confirmation.<br>(iii) `senior-developer` records his words in `family_acceptance.json`, removes every other unjudged family, re-runs `evaluate`, commits and pushes.<br>(iv) On that resulting revision the full gate runs: the PR 1 gates (below), `/verify-and-polish`, `product-risk-reviewer` and `/handover`.<br>(v) Only then is PR 1 marked ready for review, and work stops. |
| 12 | owner | Confirm the PR 1 merge by name. |
| 13 | automation-qa | Write the failing PR 2 browser extensions, the mock fixture and the mock-parity pytest (D8). Also write the request-contract and request-log tests in `tests/test_routine_review_routes.py`, moving PR 1's `?routine=<name>` requests there to the POST form, and the request-line assertion in `e2e/workout-plan.spec.ts` (D8; C7 record) [C7]. |
| 14 | senior-developer | The route change in `routes/workout_plan.py`: GET for all routines, POST with the routine in its body, and 400 for a `routine` query parameter (D1) [C7]. Template, JS, including `reviewRequest(scope)` (D6) [C7], events, CSS (committed before full pytest), the Vitest file and pins, the comment update, and the `APP_FLOW.md` and `CSS_OWNERSHIP_MAP.md` rows. The ADR-016 Context sentence in `docs/DECISIONS.md`, corrected to name both forms [C7]. |
| 15 | senior-developer / owner | PR 2 gates, including the visual runs. The owner gives by-eye sign-off on both platforms. He runs his check with `--expected-version` set to the version on `main`, which `senior-developer` states and which he reads independently from the report's Inputs. For each remaining gap he decides locally to accept it or to hold PR 2 (criterion 37). He supplies only the two aggregate counts; the exit code stays local [C3]. He confirms PR 2's merge (step 17) only when criterion 37 holds. No mapping change follows from this check; only independently justified public work, in its own PR and never in PR 2, can change a mapping (D7) [R-PR-c, A3, A6]. |
| 16 | senior-developer | `/verify`, which includes the recorded request-line check [C7]: the app is started as `python app.py` on a scratch database with its console output captured, the Workout Plan interface is driven through the C7 flow (select a synthetic routine's tab, open the review, switch tabs, trigger an in-place refresh), and the captured console is shown to contain no occurrence of the synthetic routine name; the result goes in the PR 2 description (C7 record). Then `/verify-and-polish` and `/handover`; open PR 2 ready for review, and stop. |
| 17 | owner | Confirm the PR 2 merge by name. |

**Expected gates** [TS-5, TS-6, TS-11, TS-12]

PR 1:
- Targeted pytest:
  - the new files `tests/test_routine_review.py`, `tests/test_routine_review_routes.py`, `tests/test_routine_review_mappings.py`, `tests/test_routine_review_evaluation.py` and `tests/test_routine_review_owner_check.py`;
  - `tests/test_workout_plan_routes.py` and `tests/test_app_factory.py`;
  - the search-derived files `tests/test_workout_plan_service.py`, `tests/test_superset_service.py`, `tests/test_replace_exercise.py`, `tests/test_priority7_error_handling.py`, `tests/test_program_backup.py` and `tests/test_harness_isolation.py`;
  - for import-time work, `tests/test_real_app_db_isolation.py` and `tests/test_runtime_init.py`.
- Unchanged suites that criterion 22 relies on (Q13): `tests/test_volume_progress.py`, `tests/test_effective_sets.py`, `tests/test_weekly_summary_golden.py`, `tests/test_session_summary.py` and `tests/test_session_summary_routes.py`, plus `tests/test_volume_splitter_api.py`, `tests/test_effective_raw_parity.py` and `tests/test_weekly_summary.py`. The diff touches none of their sources or fixtures.
- Full pytest inside `/verify-and-polish`. For the browser half [TS-6], `npm run test:e2e` is the green evidence: it runs `scripts/run-playwright.ps1`, which runs every functional-seed spec and then `visual.spec.ts`, `visual-baseline-thumbnails.spec.ts` and `workout-plan-desktop-contract.spec.ts` with `PW_VISUAL_SEED=1`. If `/verify-suite`'s plain `npx playwright test --project=chromium` is run, its failure list is compared with the same command on `main` and never reported green. No change-type row requires an E2E spec for PR 1.
- `scripts/generate_test_inventory.py`, then `--check`.
- Pyright: `scripts/pyright_baseline_diff.py` shows no net-new diagnostic.
- Reviewers: `code-reviewer`, `unslop-reviewer` and `product-risk-reviewer`.
- Before the draft is opened at step 11, the PR 1 targeted pytest list runs. The family test in `tests/test_routine_review_mappings.py` is the only expected red, and it names the pending families. The full gate (all of the PR 1 gates above, `/verify-and-polish`, `product-risk-reviewer` and `/handover`) runs only on the revision that follows the owner's family decision. PR 1 is marked ready for review only after that gate passes [A5, C1].

PR 2:
- Targeted pytest: `tests/test_vitest_inventory_contracts.py`, `tests/test_routine_review_routes.py`, and the CSS contracts `tests/test_css_cascade_contracts.py`, `tests/test_css_wp4_4_a_baseline_contracts.py`, `tests/test_css_motion_redesign_contracts.py` and `tests/test_visual_selector_contracts.py` [AR-6, TS-11(b)]. Because PR 2 now modifies `routes/workout_plan.py`, the list also takes `tests/test_routine_review_owner_check.py`, whose real-body case goes through the changed handler, and `tests/test_workout_plan_routes.py` and `tests/test_app_factory.py`, as PR 1's list did for the route [C7]. Full pytest runs after the CSS change is committed [TS-11(c)].
- Vitest: `npm run test:js` (the required `JS Unit (Vitest)` check).
- Chromium: `e2e/workout-plan.spec.ts`, `e2e/exercise-interactions.spec.ts`, `e2e/superset-edge-cases.spec.ts`, `e2e/ui-hardening.spec.ts`, `e2e/volume-progress.spec.ts`, `e2e/accessibility.spec.ts`, `e2e/empty-states.spec.ts`, `e2e/validation-boundary.spec.ts`, `e2e/error-handling.spec.ts` and `e2e/api-integration.spec.ts` [TS-11(d)]; then `npm run test:e2e`, which includes the desktop-contract spec under `PW_VISUAL_SEED=1` (criterion 32).
- Visual (criterion 33) [TS-12]:
  - Windows: run `e2e/visual.spec.ts` and `e2e/visual-baseline-thumbnails.spec.ts` locally with `PW_VISUAL_SEED=1`. After the owner's by-eye review, regenerate only the intended Plan captures, scoped with `-g`. The local run is the only evidence for the 15 win32 thumbnail captures, and that is recorded.
  - `Visual Regression (Windows baselines)` must be green on PR 2: it is in `RELEASE_EXPECTED_CONTEXTS`.
  - Linux: `gh workflow run deep-gate-visual.yml --ref <branch> -f visual_mode=generate` updates all three specs. The owner picks the intended files from the uploaded artifact, and then a `compare` dispatch on the branch must pass.
- Stylelint on `static/css/pages-workout-plan.css`.
- `scripts/generate_test_inventory.py` and `--check`.
- The Pyright baseline diff, unconditionally [TS-11(a)].
- Criterion 30 [TS-11(e)]: `git diff --diff-filter=A --name-only origin/main...HEAD -- "e2e/*.spec.ts"` returns nothing.
- A `/verify` runtime check of the disclosure, including the recorded request-line check through the Workout Plan interface (Sequence step 16; C7 record), whose result goes in the PR 2 description [C7]; `code-reviewer` and `unslop-reviewer`; `manual-qa-reviewer` only if the owner authorizes it.
- Verification on a base rebased onto `main` after PR 1 merges.

**Traceability — criteria to steps and tests**

| # | Plan | Test location |
|---|---|---|
| 1 | D3; steps 5, 14 | `tests/test_routine_review.py`: 3 Bench Press sets plus 2 unmapped sets give 5 sets, 3.0 chest, 1.5 triceps and `not_counted` of 1 row / 2 sets. `e2e/workout-plan.spec.ts`: the not-counted line from a mock in `routine-review-mocks.json`, and real Bench Press credits, whose cross-catalog agreement is pinned by `tests/test_routine_review_mappings.py`. |
| 2 | D3 | `tests/test_routine_review.py`: the mobility row and the EMOM row are listed separately, and the headline stays 5. `e2e/workout-plan.spec.ts`: both lists render, from a mock. |
| 3 | D3 [AR-2, R-TS-i, R-PR-e] | `tests/test_routine_review.py` pins five cases: `NULL` and a missing column count as standard; `'standard'` counts as standard; `''` and `'Standard'` are unsupported formats, listed with the value as stored. Vitest: a blank or unrecognized stored style renders "Unrecognized format · N sets". The review is deliberately stricter here than the table's STD badge (D3). |
| 4 | D2, D3 | `tests/test_routine_review.py`: catalog Mobility/Recovery is excluded, and injected exceptions win in both directions. `tests/test_routine_review_mappings.py`: the shipped exceptions for the two seed exercises match the judge's labels. |
| 5 | D3, D6 | `tests/test_routine_review_routes.py`: `POST /api/execution_style` to EMOM, then GET. `e2e/workout-plan.spec.ts`: an open review updates after the style is saved. |
| 6 | D2, D3 | `tests/test_routine_review.py`: 4 Weighted Pull Ups sets give 4 sets and 2.0 biceps. `tests/test_routine_review_mappings.py`: one role per muscle. |
| 7 | D3, D6 [A1, A4] | `tests/test_routine_review.py`: an entry with `remaining="zero"` and one listed unknown helper sets `lower_bound` on that muscle only; an entry with `remaining="unknown"` also marks every unlisted muscle. Vitest: "Biceps — at least 2 credits" when a positive amount is known, and "Biceps — credit unknown" when none is established. `e2e/workout-plan.spec.ts`: both rows, from a mock. |
| 8 | D3, D6 | `tests/test_routine_review.py`: `incomplete` is true if and only if a row has no mapping (Q2). `e2e/workout-plan.spec.ts`: the marker shows, from a mock. |
| 9 | D2, D6 (Q12, decided) [PR-8, A1] | `tests/test_routine_review.py`: a reviewed zero, listed or under `remaining="zero"`, sets no lower bound and does not make the review incomplete. `tests/test_routine_review_mappings.py`: the catalog-named-muscle rule, and the required `remaining` declaration. Vitest: a listed zero and a listed unknown read differently, in words, and the detail shows exactly one remainder line for each `remaining` value. `e2e/workout-plan.spec.ts`: the exercise detail and its remainder line, from a mock. |
| 10 | D6, D8 [TS-2] | `e2e/volume-progress.spec.ts`: the drawer shows "3 / 3", the review shows "Biceps — 2 credits", and the two-methods line appears. `tests/test_routine_review_routes.py`: 3.0 vs 2.0, on reference-catalog rows and on E2E-catalog rows. |
| 11 | D3 | `tests/test_routine_review_routes.py`: 3.75 and 3.5 from the two endpoints. |
| 12 | D1, D6 | `tests/test_routine_review.py`: All counts a gym routine and a home routine once each. `e2e/workout-plan.spec.ts`: the scope line changes before a held response returns, and the All label shows. |
| 13 | D1 | `tests/test_routine_review_routes.py`: with no volume plan, the full result returns. `e2e/volume-progress.spec.ts`. |
| 14 | D6 | `e2e/workout-plan.spec.ts`: the "returns to All" characterization, with the review open. |
| 15 | D1, D6 | `tests/test_routine_review_routes.py`: an empty plan returns 200 with empty totals. `e2e/workout-plan.spec.ts`: Clear Plan with the review open shows the empty state. |
| 16 | D6 | `e2e/workout-plan.spec.ts`: set edit, swap, execution style, add, remove and clear. Vitest: either event triggers a load while the review is open. |
| 17 | D6, D8 [TS-8] | Vitest: A's late response is dropped after B's. `e2e/workout-plan.spec.ts`: a held response with a different body, the settle counter, and a ticket mutation shown to fail. |
| 18 | D6, D8 [TS-8] | Vitest. `e2e/workout-plan.spec.ts`: as for 17, with a newer set edit. |
| 19 | D6 | Vitest: no `api.get` or `api.post` call while closed [C7]. `e2e/workout-plan.spec.ts`: the request counter stays at 0 while closed. |
| 20 | D6, D8 [TS-9] | Vitest: the error state and focus. `e2e/workout-plan.spec.ts`: a 500 shows "Review unavailable · Retry", focus is kept, an inline edit still saves, and Retry recovers; the block has its own console allowlist. |
| 21 | D1 | `tests/test_routine_review_routes.py`: every table's rows are identical before and after repeated GETs, and, from step 13, before and after repeated one-routine POSTs [C7]. |
| 22 | D3 (Q13) | The unchanged suites in the PR 1 gate list, plus `e2e/volume-progress.spec.ts` and `e2e/summary-pages.spec.ts` inside `npm run test:e2e`. |
| 23 | D4; steps 7–10 [C2] | `tests/test_routine_review_evaluation.py`: the staples resolve exactly and completely, and the synthetic cases give exact results. A staple that failed this check in the first run (judged on the frozen labels) may change only in its own exact entry, against its labels as corrected by `label_changes`; the First-run section and `first_run_mappings.json` stay unchanged, and the change is listed as a staple completeness correction. The release-candidate check uses the corrected labels, and the test pinning both scoring paths is in this file [C5]. `tests/test_routine_review_mappings.py`: exact entries for the staples, Weighted Pull Ups and Barbell Curl. |
| 24 | D4; steps 3–6 [TS-4, A3] | `tests/test_routine_review_evaluation.py`: structural checks on the committed list; the labels pin; `label_changes` entries that quote the owner; and the recorded `blind_mapping_commit` and `blind_mapping_version`. |
| 25 | D4; step 7 [A1, A3] | `tests/test_routine_review_evaluation.py`: the scorer classifies each error type and each withheld judgment, reading unlisted muscles from `remaining`. `--first-run` refuses a mismatched `--expected-version` and writes nothing. The First-run section's version equals `blind_mapping_version` and the version of `first_run_mappings.json`. Report section First run. |
| 26 | D4; steps 9–11 [TS-4, A3, A5, A6, C2, C5] | `tests/test_routine_review_evaluation.py`: zero errors against the labels with `label_changes` applied, with the first run still scored on the frozen labels (both scoring paths pinned); the release `mapping_version` equals the shipped one; the first-run refusal and byte-for-byte copy-forward; every change since the first run is an evaluation-error fix, a registered pass of at least five entries, a staple completeness correction, or an A5 removal. `tests/test_routine_review_mappings.py`: every shipped family is judged or accepted. |
| 27 | D1, D3, D4 [A1] | `tests/test_routine_review.py`: a four-set row with two unknown helpers is 1 appearance and 4 affected sets; so is a four-set row whose entry declares `remaining="unknown"` and leaves a muscle unlisted; a `remaining="zero"` entry with no listed unknown is not an appearance. Report section Generated plans. |
| 28 | D2 [PR-7, A2] | `tests/test_routine_review.py`: an edited fingerprint, a trainee-created exercise matching a family key, and a refreshed movement pattern all give unknown. An edited row gives `mismatch_fields` naming the edited field. A second reviewed fingerprint matches, whichever catalog it names. `tests/test_routine_review_mappings.py`: each stored fingerprint equals its named catalog's initialized row, and every mapped exercise keeps a reference fingerprint. |
| 29 | D5 [TS-13, A3, A6] | `tests/test_routine_review_owner_check.py`: the aggregate line carries no names, no file is written, there are no app imports, a real body is read, `--expected-version` is required, and a mismatch exits non-zero with no counts. These exit-code cases test the script's local behaviour; the exit code itself is never published [C3]. Code review confirms the fixtures are synthetic. |
| 30 | D7 [TS-11(e)] | `tests/test_playwright_shard_launcher_contracts.py` stays at 25, and the `git diff --diff-filter=A` check finds no new spec. |
| 31 | D6 [TS-10] | `e2e/accessibility.spec.ts`, light and dark, with `scanCleanState`. State 1: a mocked populated review with a lower bound, the incomplete marker, the not-counted line, the excluded and unsupported lists, and one exercise detail open. State 2: the error state with Retry. The keyboard path covers opening the review, opening an exercise detail, closing, and Retry. The bar is zero violations, and nothing is added to `AXE_REGISTER`. The existing route scan covers the closed toggle. |
| 32 | D6 | `e2e/workout-plan.spec.ts`: the #848 fit loop with the review open at 1920 and 2560 px. The desktop-contract spec runs in `npm run test:e2e`. |
| 33 | step 15 [TS-12] | Windows local runs and `Visual Regression (Windows baselines)`; Linux generate and then compare; the owner's sign-off recorded in PR 2. |
| 34 | gates | `scripts/generate_test_inventory.py --check` and `scripts/pyright_baseline_diff.py`. |
| 35 | D2 | Not triggered, because the mapping is a Python module; PR 1's description says so. |
| 36 | D6 | `e2e/workout-plan.spec.ts`: open, reload, and the review is collapsed with storage keys unchanged. Vitest: no storage access. |
| 37 | D5, D7; steps 8, 15 [PR-1, R-PR-c, A3, A6, C3] | Before PR 2 ships, the owner runs his check with the expected version on his machine and decides criterion 37 locally. He confirms PR 2's merge by name only when it holds, and otherwise holds PR 2. PR 2's description carries only the two aggregate counts; neither the exit status nor a statement that every gap is accepted is published. |

**Safety and contract checks outside the criteria**

| Check | Finding | Test location |
|---|---|---|
| The evaluation script builds each catalog only through a guarded build function, refuses any path outside its scratch directory without writing a file, and never writes plan or log rows | TS-1, AR-3, R-TS-a, R-TS-b | `tests/test_routine_review_evaluation.py` |
| Both catalogs resolve the browser-test exercises identically | AR-1, TS-2 | `tests/test_routine_review_mappings.py`, `tests/test_routine_review_routes.py` |
| The catalog upgrade leaves every reference fingerprint unchanged | R-TS-f | `tests/test_routine_review_mappings.py` |
| Import order and import boundaries | TS-5, AR-2 | `tests/test_routine_review.py` |
| Response key sets, and browser mocks that match a real result | TS-7 | `tests/test_routine_review_routes.py` |
| No exercise or routine names in log records from review requests | R-PR-d | `tests/test_routine_review_routes.py` |
| No request the review sends carries a routine name in its URL, so the development server's request line never shows one; a `routine` query parameter is refused | C7 | `tests/test_routine_review_routes.py` (the request-contract and request-log tests), `e2e/workout-plan.spec.ts` (the request-line assertion), and the recorded runtime check at Sequence step 16 |
| Every entry declares `remaining`, with no default | A1 | `tests/test_routine_review_mappings.py` |
| Every fingerprint equals the initialized row of the public catalog it names, and every mapped exercise keeps a reference fingerprint | A2 | `tests/test_routine_review_mappings.py` |
| The first run used the blind mapping the owner was given (First-run version = `blind_mapping_version` = version of `first_run_mappings.json`), and `--first-run` and the owner check both refuse a mismatched expected version | A3 | `tests/test_routine_review_evaluation.py`, `tests/test_routine_review_owner_check.py` |
| Every shipped family has a judged member or the owner's recorded acceptance | A5 | `tests/test_routine_review_mappings.py` |
| Every mapping change since the first run is an evaluation-error fix, a registered pass of at least five entries, a staple completeness correction confined to that staple's exact entry, or an A5 removal | A6, C2 | `tests/test_routine_review_evaluation.py` |

**Open risks for the reviewers**

1. **Two catalogs** (corrected) [AR-1, TS-2, M-2]. The browser tests prove resolution on the E2E-fixture catalog, not on a fresh install. As raw files the two catalogs differ in 1,105 fingerprint-field pairs, although the three exercises the browser tests rely on agree after startup. The cross-catalog test pins that agreement, and the report's drift count measures the rest.
2. **Older installs** [PR-7, A2, A6]. `upgrade_catalog_from_seed()` never refreshes user-owned columns, so the owner's install may hold values that differ from today's seed. Such rows show as "catalog fields differ", with field names, in his check. A variant fingerprint must equal a row of a named public catalog, which a test checks. It can be added only by a registered pass or by independent public work, never because of what his check shows (Q10 and Q6, decided). Drift on his install that matches neither public catalog therefore has no fix path: he accepts the gap or holds PR 2.
3. **The generator is not deterministic.** Seeding `random` for each plan makes the selection reproducible at freeze time. After the freeze the list is fixed. The criterion-27 numbers are recomputed and may drift; they carry no bar.
4. **A brief transitional state on remove and clear.** The notification fires before the plan re-renders, so a response for the emptied routine can render briefly before the All result replaces it. The tests assert the settled state, and the comment in `exercises.test.js` is updated [TS-14].
5. **Two requests on add.** The ticket makes the last response win; there is no debounce.
6. **Families with no judged member** [A5]. The evaluation cannot measure them. They are listed together at PR 1 review, only those the owner explicitly accepts ship, and a test enforces this (Q5, decided). PR 1 stays a draft while that test is red, and the full gate runs only on the revision after his decision [C1].
7. **Visual cost** [TS-12]. Every Plan capture that shows the area under the tabs changes. The Linux generate run updates all three visual specs at once. The owner's by-eye sign-off on two platforms, and a green Windows visual check, gate PR 2.
8. **Blindness of the first run** [A3]. Option A was chosen (Q4, decided). It is checkable only if the blind mapping commit and the first-run commit survive unrewritten on the PR 1 branch (D4 "Commit survival").
9. **Narrow or late mapping changes** [PR-1, R-PR-a, R-PR-c, A6]. Any mapping change is public. PR 1's passes are fixed before the owner's check by the pass register, from generated-plan evidence only, and each changes at least five entries, so no pass follows from his plan. After PR 1, only independently justified public work, in its own PR, can change a mapping. What his check shows can lead only to acceptance or a held release. Exercises on his plan that generated plans never produce therefore cannot be fixed in PR 1.
10. **Plan v1's retained wording** [PR-1]. Plan v1 is kept verbatim as the reviewed record and still says PR 2 would carry "fixes from the owner's check". That procedure was replaced before anything was done (Q6).

**Questions for Gate 1**

Every question was decided by the owner on 2026-12-08. Q3, Q4, Q5, Q6 (the fix path), Q10 and Q12 were decided through the Gate 1 amendments A1–A6, and their rows give his answer in his words. Q1, Q2, Q7, Q8, Q9, Q11, Q13 and Q6's sub-question about Plan v1 were decided by his Gate 1 statement: he accepted each recommended answer, which stands as the decision. The last column names what each decision changes.

| # | Question | Decision | Affects |
|---|---|---|---|
| Q1 | Section 0 says credits are "shown to one decimal place", but criteria 1 and 10 say "3 chest credits" and "2 biceps credits". Show "2" or "2.0"? | Decided 2026-12-08: the owner accepted the recommended answer. "2" and "1.5", the drawer's convention, so the criteria read literally. | D6 "Numbers and units"; the wording table; the Vitest formatting cases; the text assertions for criteria 1, 7 and 10. |
| Q2 | Does a partly reviewed exercise (criterion 7) also mark the review incomplete? | Decided 2026-12-08: the owner accepted the recommended answer. No. Only an exercise with no mapping does (criterion 8). | D1 `incomplete`; D3 step 6; the tests for criteria 7 and 8. |
| Q3 [A4] | **Decided 2026-12-08.** How should a muscle read when its contribution includes an unknown role? | The owner's decision (verbatim): "Show "credit unknown" when no credit is established and "at least N credits" when a positive amount is known." | The wording table; D6 Content row; Vitest and browser cases; traceability row 7. The earlier lower-bound wording for a muscle with no known credit is withdrawn. |
| Q4 [A3] | **Decided 2026-12-08.** Which labels workflow? | The owner's decision (verbatim): "Require --expected-version on both local checks and fail on mismatch. Give me the blind mapping commit ID and mapping_version before I reveal my labels. The first-run report must match that version." Plan v2 applies it as Option A with the blind-mapping handover; the reading of "both local checks" is the manager's. | D4 freeze steps and commit survival; D5 "Expected version"; Sequence steps 5–8 and 15; the D8 evaluation and owner-check rows; traceability rows 24–26, 29 and 37. |
| Q5 [A5] | **Decided 2026-12-08.** When no member of a family was judged, should the family ship? | The owner's decision (verbatim): "List families with no independently judged member together at PR 1 review. Ship only the ones I explicitly accept." | D4 "Family coverage"; D7 PR 1 description; `family_acceptance.json`; the D8 family test; Sequence step 11; open risk 6. |
| Q6 [PR-1, R-PR-a, A6] | **Fix path decided 2026-12-08.** How are mapping passes chosen, given that every mapping change is public?<br>**Sub-question, decided 2026-12-08:** should the committed copy of this document keep Plan v1 verbatim, including its superseded wording that PR 2 would carry "fixes from the owner's check"? The owner accepted the recommended answer: keep Plan v1 verbatim. | The owner's decision on the fix path (verbatim): "Before my private check, record which groups qualify for a mapping pass and how they are selected, using only generated-plan evidence. Keep the five-entry minimum. Anything outside that rule stays unknown unless addressed through independently justified public work. I'll decide locally whether to accept each remaining gap or hold the interface release." Plan v2 applies it through the pass register (D4); the reading that no name from his check reaches the agent is the manager's, and the earlier sub-question about sharing names falls away.<br>Sub-question decided: keep Plan v1 verbatim; under Plan v2 it discloses nothing, as the product-risk recheck confirmed. | D4 "Pre-registered mapping passes" and report; D5; D7 "Mapping changes after PR 1"; Sequence steps 7–10 and 15; traceability rows 26, 29 and 37; open risks 2 and 9. |
| Q7 | Criteria 10–11 fix the biceps as indirect for Weighted Pull Ups and direct for Barbell Curl. The plan keeps both exercises out of the 32, gives them exact entries and does not ask you to label them. Confirm? | Decided 2026-12-08: the owner accepted the recommended answer. Confirmed. | D4 selection step 3; D2 exact entries [AR-4]. |
| Q8 | Does the owner accept the wording table? | Decided 2026-12-08: the owner accepted the recommended answer. The wording table is accepted as written, including the rows added by A1 (the remainder line) and A4 ("credit unknown", "at least N credits"). | D6 copy; the text assertions in Vitest and the browser tests. |
| Q9 [PR-2] | The summary pages already use "credit" for an additive count (ADR-009: Total credits primary 100%, secondary 50%, tertiary 25%, adding across roles) and "Direct Only" for the catalog primary. The review uses "credit", "direct" and "indirect" for reviewed roles that never add. Keep the signed wording? | Decided 2026-12-08: the owner accepted the recommended answer. Keep it: Section 0's signed two-methods line already uses these words. ADR-016 defines the review's meaning against ADR-009 and Direct Only, and existing summary copy is not changed. | ADR-016 text. Choosing other words would change the wording table and require amending Section 0's signed copy. |
| Q10 [PR-7, A2] | **Decided 2026-12-08.** How are fingerprints, including variants for older catalogs, checked and kept? | The owner's decision (verbatim): "Test each fingerprint against its named, initialized public catalog. Keep at least one reference-catalog fingerprint for each mapped exercise." Plan v2 adds `catalog` to every fingerprint. Variants are added only by a registered pass or by independent public work (Q6), never because of what his check shows. | D2 fingerprints; the D8 mappings row; the safety-checks table; traceability row 28; open risk 2. |
| Q11 [PR-5] | Should the review follow the Simple/Scientific naming toggle, or show the drawer's Basic group names in both modes? | Decided 2026-12-08: the owner accepted the recommended answer. The drawer's names in both modes, so criterion 10 compares row for row. `APP_FLOW.md` lists the drawer and the review as surfaces that do not follow the toggle. | D6 "Muscle names"; the `APP_FLOW.md` naming section. |
| Q12 [PR-8, A1] | **Decided 2026-12-08.** How are reviewed zeros, and muscles a mapping does not list, stated and scored? | The owner's decision (verbatim): "Require each mapping to declare whether all remaining muscles are reviewed zero or unknown, with no default. Use that declaration consistently in scoring, unresolved counts, and the one-line exercise detail." Plan v2 applies it as the required `remaining` field; the reading of "consistently" is the manager's. Catalog-named zeros are still stated by name. | D1 `roles.remaining`; D2 Role and Remainder rows; D3 steps 5–6; D4 scoring; D6 exercise detail; wording table; traceability rows 7, 9 and 25–27. |
| Q13 [M-1] | Criterion 22 names "Session Summary goldens", but no such file exists; the only golden tests are the Weekly Summary and Fatigue goldens. Read it as the Session Summary suites? | Decided 2026-12-08: the owner accepted the recommended answer. Yes: `tests/test_session_summary.py` and `tests/test_session_summary_routes.py`, beside `tests/test_weekly_summary_golden.py`, all unchanged. | The PR 1 gate list; traceability row 22. |

No question remains open. The owner approved Gate 1 on 2026-12-08 with corrections C1–C3, recorded in "Gate 1 approval and corrections".

---

## Sign-off

- [x] Gate 0 complete when required by planning size; otherwise marked not applicable. — Large; Gate 0 approved by the owner on 2026-12-07.
- [x] Every finding has a disposition. — 30 rows in the response matrix (AR-1–6, TS-1–14, PR-1–8, M-1–2), and 14 recheck points (R-TS-a–i, R-PR-a–e), all accepted. All are proposals for Gate 1. The blocking-finding recheck is recorded: TS-1 is cleared, TS-2 is cleared, and PR-1 is cleared on the reviewer's stated condition, which is applied.
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed `yes`, the three reviewer IDs, and an evidence-gap line (`none`).
- Note: the Gate 1 amendments A1–A6 (2026-12-08) were written on the owner's instruction after the council finished and were NOT reviewed by the three council reviewers. The same applies to the Gate 1 corrections C1–C3 (2026-12-08).
- Note: C4, the owner's decision of 2026-12-08 to appoint an independent judge for step 4, is recorded in Plan v2 and was not reviewed by the three council reviewers.
- Note: C5, the owner's four label corrections of 2026-12-08 (applied to the release-candidate scoring only), is recorded in Plan v2 and was not reviewed by the three council reviewers.
- Note: two edits on 2026-12-09 follow the diff-time product-risk review of PR #876 (non-blocking findings): the C5 "Where things stood" list, and the D5 two-line summary [C3]. They were not council-reviewed.
- Note: C6, the owner's decision of 2026-12-09 to hold PR #876's merge and fix two Routine Review logging paths, is recorded in Plan v2 and was not reviewed by the three council reviewers.
- Note: C7, the owner's instruction for PR 2 to keep routine names out of the development server's request log, given with his PR 1 merge approval, is recorded in Plan v2 on 2026-12-10. Its mechanism is the manager's decision, not the owner's wording. It was not reviewed by the three council reviewers.
- [x] Owner approved Plan v2 (Gate 1). — owner, 2026-12-08, "with corrections C1–C3, recorded in Plan v2".
- [x] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate.

---

## Implementation evidence

### Sequence step 3 — `senior-developer`, 2026-12-08

- **Changed paths** (uncommitted; the manager commits): `scripts/evaluate_routine_review.py` (new) and `tests/fixtures/routine_review/judged_set.json` (new, written by `select`).
- **Written:** `assert_scratch_database`, `build_scratch_catalog`, `build_e2e_scratch_catalog`, `select_judged_set`, `labels_hash`, `labels_template`, `render_labels_template`, `validate_labels`, `first_run_section` and `render_later_run`; the subcommands `select`, `labels-template` and `hash-labels`. `evaluate` and `list-family` exit 1 with "not implemented in this step". Left for step 5: `score`, `classify_changes`, `select_pass_buckets`, the first-run writer and both of those subcommands.
- **Checks run:**
  - Import probe (the step-2 test's command): no `app`, `routes` or `utils` module is loaded.
  - Guard proof: both builders refuse the live `data/database.db`, a path outside the scratch directory, a `..` traversal and a repository-root path. No file is created, `utils.config.DB_FILE` is unchanged, and no database module is imported. The step-2 test's five parametrized guard cases are refused on a temporary root, and its scratch path is accepted without being created.
  - `data/database.db` metadata (never opened) before and after every run: 839680 bytes, mtime 2026-12-03 17:14:55.1262569 +0200, unchanged.
  - Report helpers: the step-2 copy-forward cases (LF, CRLF and both mixes) and both refusal cases, replayed in memory, pass.
  - `select`: 270 plans in 61.9 s (61.5 s on the repeat), so the seed-reduction clause was not applied. A second run, to `artifacts/routine-review-eval/select-repeat/`, is byte-identical, and a third, in memory, selects the same 32.
  - The step-2 judged-set structural assertions, replayed on the fixture, pass.
  - `labels-template` wrote outside the repository. `hash-labels` on the blank template prints a SHA-256 and exits 1 because the utility values are blank. A label or utility change moves the hash; edits outside `labels` and a CRLF re-layout do not. `labels_hash` equals the tests' `canonical_sha256`.
  - Pyright 1.1.410, from the offline npm cache, on the script: 0 errors, 0 warnings.
- **Known reds:** the five step-2 pytest files cannot collect until `utils.routine_review` and `utils.routine_review_mappings` exist (step 5), as expected. flake8 is not installed locally; an AST check found no unused import.
- **Migration notes:** none. This step adds a script and a fixture; no runtime behaviour, schema, response shape or calculation changes.
- **Readings for the manager:**
  1. "How often the exercise appears" is read as plan rows, so an exercise in two routines of one plan counts twice. Counting plans instead swaps the fourth squat pick, `Barbell Full Squat - quadriceps focused`, for `Safety Barbell Squat - glutes focused`. The reading is recorded in the file's `readings`.
  2. No generated plan holds a Mobility/Recovery exercise, although the reference catalog has 345, so the utility candidates are only `Band Hip Thrust` and `Bodyweight Butterfly Stretch`. Neither appears in a generated plan.
  3. Of the ten excluded names, only `Dumbbell Press` and `Weighted Pull Ups` appear in generated plans. No generated exercise lacks a pattern, so there is no null bucket.
  4. `hash-labels` also checks the file against what the frozen-label tests require: the names, muscle spellings, one role per muscle, the utility values and no BOM. It prints the paste-ready line only when every check passes.
- **Blockers:** none. Step 4 (label, hash and post on #871) is the owner's.

### Sequence step 5 — `senior-developer`, 2026-12-08

- **Changed paths** (uncommitted; the manager commits): `utils/routine_review_mappings.py` (new), `utils/routine_review.py` (new), `scripts/routine_review_owner_check.py` (new), `routes/workout_plan.py` (one import and `GET /api/routine_review`), `scripts/evaluate_routine_review.py` (`score`, `classify_changes`, `select_pass_buckets`, the report and first-run writers, `evaluate`, `list-family`; generated plans now keep each row's routine and sets), `docs/DECISIONS.md` (ADR-016). Nothing under `tests/` or `e2e/`.
- **Blind mappings:** `mapping_version` `7734a4e2f90c`. There are 17 exact entries: the eight staples, Weighted Pull Ups, Barbell Curl and seven ambiguous variants. There are 34 families with 246 members and 2 utility exceptions. All 265 fingerprints name the reference catalog; after initialization the staples and the three browser-test exercises are identical in both catalogs. Every entry declares `remaining="zero"` and lists each muscle whose share is not established as `unknown`. The labels were not seen; roles come from the reference catalog rows, #794's mapping notes and fixture B, and the author's exercise-science judgement.
- **Checks run:**
  - The five new test files: `test_routine_review.py` 46 passed; `test_routine_review_routes.py` 12 passed, 1 failed; `test_routine_review_mappings.py` 20 passed, 3 failed; `test_routine_review_evaluation.py` 52 passed, 2 failed, 9 errors; `test_routine_review_owner_check.py` 15 passed.
  - The PR 1 targeted list (the five files plus the ten named in Expected gates, `-n 8 --dist loadfile`): 496 passed, 1 skipped (a pre-existing skip in `test_priority7_error_handling.py`), and only the reds below.
  - Pyright 1.1.410 over the repository: 0 errors, 0 warnings; `scripts/pyright_baseline_diff.py`: PASS, 0 net-new.
  - `evaluate` was not run. Against a scratch repository root with no labels it refuses and writes nothing: the absent labels (exit 1), a mismatched version (exit 2), `--first-run` without a version (exit 2), and a later run with no first run (exit 1).
  - The evaluation's pure parts, run in memory on public data with synthetic labels: the three synthetic cases pass, and the rendered report has the six sections in order with one `mapping_version` each in Inputs and First run.
  - `data/database.db` was never opened: 839680 bytes, mtime 2026-12-03 17:14:55.1262569 +0200, before and after.
- **Known reds:**
  - Later-step fixtures: `judged_labels.json` (step 6; 6 errors and 1 failure), `blind_mapping_commit` (step 6; 1 failure), `MAPPING_EVALUATION.md` (step 7; 3 errors), `pass_register.json` (step 7; 1 failure) and `family_acceptance.json` (step 11; 1 failure).
  - The family test (step 11): 16 families have no judged member.
  - A contradiction between a test and D1: `test_an_unexpected_failure_is_a_500_with_one_fixed_log_message` expects exactly one ERROR record, but D1's `error_response("INTERNAL_ERROR", …, 500)` always logs its own `API error: INTERNAL_ERROR - Failed to build routine review` at ERROR (`utils/errors.py:128`). The route follows D1; neither the test nor the code was bent.
- **Generated plans** (public data, the blind mappings): 3372 unresolved appearances and 9225 affected sets of 5130 rows and 13230 sets. 254 of the 309 distinct exercises resolve, and 107 are credited completely.
- **Migration notes:** adds a read-only `GET /api/routine_review` on the existing blueprint and a new count (ADR-016). No existing calculation, response shape, schema or stored value changes.
- **Open for the manager:**
  1. The 500-path contradiction above.
  2. Family members are only the generated-plan exercises the author reviewed one by one. 717 other non-mobility catalog exercises share a shipped family key but are not members. After the blind mapping commit a member can be added only by a registered pass for a generated-plan name, so widening membership is possible only before that commit.

### Sequence step 9 — `senior-developer`, 2026-12-08

- **Changed paths** (uncommitted; the manager commits): `utils/routine_review_mappings.py`, `scripts/evaluate_routine_review.py`, and `docs/training-advisor/MAPPING_EVALUATION.md` (rewritten by `evaluate`; its First-run section is unchanged). `first_run_mappings.json`, `pass_register.json`, `judged_set.json` and the labels are unchanged.
- **Mappings:** `mapping_version` `3a64fc78d6d9` (blind `7734a4e2f90c`). There are 19 exact entries, 34 families with 244 members, and 2 utility exceptions. 110 exercises changed, each with a public basis: 5 staple completeness corrections, 8 evaluation-error fixes and 97 registered passes.
  - **(d) Staple completeness corrections**, against the labels as corrected by the owner on 2026-12-08: Barbell Row (Middle-Traps direct → indirect; Lower Back stays zero); Cable Fly (Front-Shoulder zero → indirect); Face Pull (Middle-Traps indirect → direct); Lateral Raise (Traps zero → indirect); Overhead Press (Traps zero → indirect).
  - **(a) Evaluation-error fix:** in the overhead-press family (8 members), Traps changes from zero to indirect. The family's judged member had erred.
  - **(b) Registered passes,** on 8 of the 9 registered buckets:
    - squat, 31 names: adductors become indirect and hamstrings and erectors zero in all four squat families, and quadriceps become direct in the two glute-focused families. Glutes stay unknown where the labels split.
    - hinge, 13 names: in the straight-leg deadlift family, glutes become direct, adductors indirect and erectors zero. Good mornings get glutes direct and adductors indirect, with erectors still unknown. In the hyperextensions, including the judged ball hyperextension, glutes and hamstrings become indirect.
    - horizontal_pull, 10 names: rows credit the mid-back retractors and rear delt as indirect.
    - vertical_pull, 12 names: in the pull-up family, Weighted Pull Ups and Bodyweight Assisted Pull Up, the mid-back retractors become indirect and the rear delt zero.
    - upper_isolation, 8 names: supinated curls credit the forearms as indirect, and cable kickbacks credit the hamstrings as indirect.
    - vertical_push, 7 names: dips credit the front delt as indirect.
    - horizontal_push, 8 names: decline, squeeze, Spoto and close-grip presses credit the front delt as indirect.
    - core_static, 8 names: static planks become abdominals only, with side-plank glutes still unknown. The two plank up-downs become exact entries with triceps and front delt indirect, and the suitcase crunch becomes abdominals only.
    - No pass was made on core_dynamic, because fewer than five changes were justified.
- **Scoring paths:** `apply_label_changes(labels, label_changes)` is added. The First run and the first-run errors and failed staples that classify changes use the frozen labels. The release candidate is scored against the corrected labels, and the Release-candidate section says so in one line. `classify_changes` now gives a failing staple changed only in its own exact entry kind (d) before (a). The report's change list names the bucket of each registered pass.
- **Checks run:**
  - The later `evaluate` run gives 0 errors. The First-run section has the same SHA-256 before and after, and every change has a public basis.
  - Release candidate against the corrected labels: staples 0 errors, 0 withheld, all 8 complete; judged set 0 errors, 9 withheld, 26 complete, 6 partly. Against the frozen labels the only errors are the four owner-corrected pairs.
  - Generated plans: unresolved appearances and affected sets fall from 3372 and 9225 to 1485 and 3990; 173 of the 309 distinct exercises are credited completely, up from 107.
  - The five test files: the only reds are `test_every_shipped_family_is_judged_or_accepted` and `test_family_acceptances_quote_the_owner`, which wait for step 11.
  - The PR 1 targeted list: 519 passed, 1 pre-existing skip and those 2 reds.
  - Pyright 1.1.410: the baseline gate passes with 0 net-new diagnostics.
  - `data/database.db` was never opened; its size and mtime are unchanged.
- **Not changed, and why:**
  - **Hip-thrust family:** its member Band Hip Thrust is in no generated plan, so it is not in the hinge U_b, and any role change would alter a name with no public basis. Stability Ball Hip Thrust keeps 4 withheld answers.
  - **Lateral-raise and fly families:** they keep Traps and Front-Shoulder at zero, against the corrected Lateral Raise and Cable Fly staple labels. Their members were fully credited in the first run, so they are in no U_b, and no rule allows a change.
  - **L-sit family:** it keeps its blind roles; the owner's correction cleared its only error.
- **Families with no judged member** await the owner at step 11: the same 16 as at step 5.

### Sequence step 11(iii) — `senior-developer`, 2026-12-09

- **Owner's decision** (PR #876 comment 7532699469): "I accept families 3 and 5–16 for #871 in PR #876. Families 1, 2 and 4 are not accepted; remove them." The manager recorded it in `tests/fixtures/routine_review/family_acceptance.json`.
- **Changed paths** (uncommitted; the manager commits): `utils/routine_review_mappings.py` loses three Family entries and nothing else; the diff is 198 deletions and no insertions. `docs/training-advisor/MAPPING_EVALUATION.md` is rewritten by `evaluate`; its First-run section is unchanged.
- **Removed (kind c):** `lower_isolation / leg_curl / Hamstrings` (16 members), `upper_isolation / lateral_raise / Middle-Shoulder` (7) and `horizontal_push / fly / Chest` (6). These 29 exercises now have no mapping.
- **Mappings:** `mapping_version` `a24d21962fad`. There are 19 exact entries, 31 families with 215 members, and 2 utility exceptions.
- **Checks run:**
  - The later `evaluate` run gives 0 errors against the corrected labels. The First-run section, `first_run_mappings.json` and `pass_register.json` have the same SHA-256 before and after.
  - Every change has a public basis: 5 staple completeness corrections, 8 evaluation-error fixes, 97 registered passes and 29 removals of an unjudged family the owner did not accept.
  - Family coverage: 18 judged, 13 accepted with the owner's words quoted, 3 removed, and none pending.
  - Release candidate: staples 0 errors, 0 withheld, 8 complete; judged set 0 errors, 9 withheld, 26 complete, 6 partly.
  - Generated plans: unresolved appearances and affected sets rise from 1485 and 3990 to 1815 and 4650. 225 of the 309 distinct exercises resolve (254 before), and 144 are credited completely.
  - The five test files are all green: 46, 13, 23, 73 and 15 passed. The PR 1 targeted list: 521 passed and 1 pre-existing skip.
  - Pyright 1.1.410: the baseline gate passes with 0 net-new diagnostics.
  - `data/database.db` was never opened; its size and mtime are unchanged.

### Gate fix round — senior-developer, 2026-12-09

- **Changed paths** (uncommitted; the manager commits): `utils/routine_review.py`, `scripts/routine_review_owner_check.py`, `scripts/evaluate_routine_review.py`, `docs/DECISIONS.md` (ADR-016 Decision 1) and `docs/training-advisor/MAPPING_EVALUATION.md` (rewritten by `evaluate`). `utils/routine_review_mappings.py` is byte-identical to HEAD `314a047c`, so `mapping_version` stays `a24d21962fad`.
- **Fixes:**
  - `_sets` no longer quotes a non-numeric stored value: it raises `ValueError("plan row has a non-numeric sets value") from None`. `None` still reads as 0, and numeric values are unchanged.
  - The comment on `REVIEW_DEFAULT_STYLE` cites the column default and `_validate_and_normalize_execution_params()` by name, not by line number. `_ROLE_ORDER` is replaced by the imported `ROLES`.
  - The owner check closes with two lines, `unresolved_appearances=N affected_sets=M` and `local only: unaccepted=K mapping_version=V`. Its docstrings now say which line may leave the terminal, and the `except` is narrowed to `(OSError, ValueError)`.
  - The Release-candidate preface adds the not-blind sentence and a computed line listing the release candidate's errors against the frozen labels alone. Family coverage shows each family's number in the PR's family table, for the accepted and the removed families.
  - The `_start_run` docstring is corrected. The evaluation script now imports `FINGERPRINT_COLUMNS` and, for `labels_hash`, `canonical_sha256` from their utils modules instead of keeping copies.
  - ADR-016 Decision 1 gains the two sentences on rows with no mapping and on `remaining`.
- **Checks run:**
  - The later `evaluate` run gives 0 errors. The First-run section, `first_run_mappings.json` and `pass_register.json` have the same SHA-256 before and after.
  - The frozen-labels line lists 4 errors, exactly the four label_changes pairs.
  - The five test files: 46, 14, 23, 75 and 16 passed. One owner-check run was red while automation-qa's edit was landing, and it passed on every rerun. The PR 1 targeted list: 525 passed and 1 pre-existing skip.
  - Pyright 1.1.410: the baseline gate passes with 0 net-new diagnostics.
  - `data/database.db` was never opened; its size and mtime are unchanged.
- **Left as is:** the mobility literal in `is_mobility_recovery`. It belongs to the frozen selection rule, and importing the database-backed `utils.routine_review` into that pure selection helper would add import side effects.

### Logging-path fix — senior-developer, 2026-12-09

- **Owner's instruction:** "Please fix the two Routine Review logging paths: malformed database text appearing in a traceback, and a routine name being attached to a slow-query warning. Keep the fix scoped to Routine Review and test both cases with synthetic names. Defer the utility-label report fix and infinity handling."
- **Changed path** (uncommitted; the manager commits): `utils/routine_review.py` only. `utils/database.py`, `utils/logger.py`, `routes/workout_plan.py`, `utils/routine_review_mappings.py` (`mapping_version` `a24d21962fad`), `docs/training-advisor/MAPPING_EVALUATION.md` and every `tests/fixtures/routine_review/` file are byte-identical to HEAD `1f010d52`. `evaluate` was not re-run.
- **A, malformed text:** `build_routine_review()` turns any `sqlite3.Error` from the plan read into `RoutineReviewReadError("The plan could not be read for the routine review (sqlite3 <class>[ <sqlite_errorname>]).")`, raised after the `except` block has ended, so it has no `__context__` and no `__cause__` and the sqlite3 error is not reachable from the log record. For non-UTF-8 text the message is `The plan could not be read for the routine review (sqlite3 OperationalError).` The route still logs its one fixed `logger.exception` and returns the fixed 500. `_sets` likewise raises its fixed `ValueError("plan row has a non-numeric sets value")` after its handler has ended, so that error also has no `__context__` and no `__cause__`.
- **B, slow-query warning:** the read binds the routine as a private `str` subclass, `_MaskedText`, whose `repr()` and `str()` return `<routine>`. The shared warning's `str(params)` therefore shows `(<routine>,)`, while sqlite3 binds the real text. The masked value is used only at the SQL call site, and D1's `WHERE us.routine = ?` is kept.
- **Checks run:**
  - On Python 3.15.1 with SQLite 3.53.4 under `-W error`, the subclass binds its real text.
  - A scratch probe through the route returned the same response with and without masking, and the filter matched only the named routine. With the slow branch forced, three slow-query records were emitted; the plan read's record carries `params` `(<routine>,)`, and the synthetic name is in no record.
  - A malformed row returns the fixed 500 with exactly the two fixed ERROR records, and no record holds the stored text or sqlite3's decode message.
  - The five test files, including automation-qa's three new logging tests: 46, 17, 23, 75 and 16 passed. The PR 1 targeted list: 528 passed and 1 pre-existing skip.
  - Pyright 1.1.410: the baseline gate passes with 0 net-new diagnostics.
  - `data/database.db` was never opened; its size and mtime are unchanged.
- **Deferred, as instructed:** the report's utility-label miscount in the frozen-labels line, and the OverflowError for an infinite `sets` value.

### Sequence step 14 — `senior-developer`, 2026-12-10

- **Changed paths** (uncommitted; the manager commits by named paths):
  - `routes/workout_plan.py`: one handler for GET and POST on `/api/routine_review` (C7). A query string that carries `routine`, any value or a bare key, returns 400 "Send the routine in the request body" without echoing it. A POST whose body is missing, malformed, a form, not a JSON object, or has no string `routine` returns "routine is required"; a blank one returns "routine must not be blank". The body value is passed on untrimmed, as PR 1 passed the query value. Success and the 500 path are unchanged, and there is no new log call.
  - `templates/workout_plan.html`: the toggle and the region after `#routine-tabs`, with the D6 markup.
  - `static/js/modules/routine-review.js` (new): `createRoutineReview()`, `initializeRoutineReview()`, `formatCredits()`, `scopeLabel()` and `reviewRequest()`.
  - `static/js/modules/workout-plan-events.js`: `notifyPlanViewChange(scope)`.
  - `static/js/modules/workout-plan.js`: the two calls, at the end of `renderWorkoutPlan()` and in `onRoutineTabSelect`.
  - `static/js/app.js`: the import, and the call next to `initializePlanVolumePanel()`.
  - `static/css/pages-workout-plan.css`: 130 lines appended at the end of the file. They use theme tokens only and contain no `!important`, transition, animation, empty rule or `.routine-tab` selector.
  - `static/js/modules/__tests__/routine-review.test.js` (new, 25 cases); `static/js/modules/__tests__/exercises.test.js` (comment only); `tests/test_vitest_inventory_contracts.py` (323 cases, 18 files, the new row and the docstring history).
  - `docs/product/APP_FLOW.md`: the Review this routine row, naming both request forms, and the naming-mode sentence. `docs/CSS_OWNERSHIP_MAP.md`: the Plan bundle row. `docs/DECISIONS.md`: ADR-016's Context sentence only.
  - `utils/routine_review.py` and `utils/routine_review_mappings.py` are byte-identical to HEAD, and `mapping_version` is `a24d21962fad`.
- **Checks run:**
  - The targeted pytest list (11 files): 480 passed and 4 failed. The four are the inventory pins under Known reds. `tests/test_routine_review_routes.py` alone: 42 passed. The four CSS contract files, after the last CSS edit: 124 passed.
  - `npm run test:js`: 18 files, 323 passed.
  - Vitest mutations: each of 21 single mutations of `routine-review.js` fails at least one case, and the module was restored byte for byte. They cover the ticket check on the render and error paths, the settle counter on both paths, a routine name in the URL, retries, a load while closed, both remainder lines, "credit unknown", "Unrecognized format", the credit format, updating versus loading, open details, focus, the empty state, the unmapped detail, stored open state, a console call, the All label, and zero versus unknown wording.
  - Stylelint on `static/css/pages-workout-plan.css`: 0 errors and 58 warnings, all on lines that existed before; the new block adds none.
  - Pyright 1.1.410 with `scripts/pyright_baseline_diff.py`: PASS, 0 net-new (0 errors, 0 warnings).
  - Chromium, `workout-plan`, `volume-progress` and `accessibility`: 200 passed. Then the plan's ten specs (`workout-plan`, `exercise-interactions`, `superset-edge-cases`, `ui-hardening`, `volume-progress`, `accessibility`, `empty-states`, `validation-boundary`, `error-handling`, `api-integration`) on the final code: 413 passed and 1 failed, `ui-hardening.spec.ts:369` (see Known reds). `workout-plan-desktop-contract.spec.ts`, run with `PW_VISUAL_SEED=1`: 16 passed.
  - Ticket mutation (criteria 17–18): with both ticket checks removed, both late-response tests failed. In the first, A's held "9 prescribed sets" body replaced routine B's result. In the second, the earlier "9 prescribed sets" body replaced the edit's "4 prescribed sets". With the module restored byte for byte, both passed.
  - `git diff --diff-filter=A --name-only origin/main...HEAD -- "e2e/*.spec.ts"` returns nothing.
  - Runtime check: the app was started on port 5080 with `DB_FILE` and `HT_RUNTIME_DIR` both under `artifacts/routine-review-eval/runtime/`. At 320, 360, 1280 and 1920 px in both themes, and at 320 and 360 px with app scale 8 and a mocked review of long unbroken names and 1000.5, 100 and 10 credits, neither the page nor the region scrolled sideways and no element left the region. The toggle is `display: none` while `data-plan-state="loading"`. The console showed no error or warning apart from the mocked 500's three expected lines.
  - `data/database.db` was never opened: 839680 bytes, mtime 2026-12-03 17:14:55.1262569 +0200, unchanged.
- **Known reds:**
  - Until the inventory is regenerated, four pins in `tests/test_vitest_inventory_contracts.py`: `test_vitest_totals_are_pinned`, `test_vitest_per_file_counts_are_pinned`, `test_markdown_totals_row_is_pinned` and `test_markdown_lists_every_vitest_file_with_its_count`.
  - `e2e/ui-hardening.spec.ts:369` (toast Close focus indicator, on the Plan page with an empty plan) is the known flake, and this change makes it more frequent. Root cause: `<html>` has `scroll-behavior: smooth` (Bootstrap reboot), so the test's Shift+Tab to Add Exercise starts a smooth scroll of several hundred milliseconds (scrollY 47 → 389 over 50 frames at 1280 × 720, measured), and the test's "before" capture can land mid-scroll, which leaves no stable pixel to compare. The review toggle makes the empty plan 56 px taller, so the scroll is longer. Alone, five runs at a time: the front end at HEAD failed 4 of 10, the toggle hidden by CSS 6 of 15, and this change 11 of 15, plus the one failure in the ten-spec run. The test belongs to automation-qa; a fix there (for example waiting for the scroll to settle before the first capture) is the manager's call.
  - Visual, Windows, compare only (`PW_VISUAL_SEED=1`, `--update-snapshots=none`, `-g "workout-plan|workout_plan"`): 4 failed and 30 passed. The four are `e2e/visual.spec.ts` `workout-plan-mobile-light`, `workout-plan-mobile-dark`, `workout-plan-tablet-light` and `workout-plan-tablet-dark`: the page grows by the toggle row (mobile 2268 → 2328 px, tablet 1410 → 1466 px). The twelve `visual-baseline-thumbnails.spec.ts` Plan tests pass (nine compared byte for byte, three byte-exempt), because they capture the exercise table only. The two byte-exempt desktop captures render with the toggle but are not compared. No baseline was written. Linux was not run.
- **Migration notes:** D7's PR 2 migration note applies as written. The one-routine form moves from `?routine=<name>` to a POST with `{"routine": "<name>"}`, and a `routine` query parameter now returns 400 `VALIDATION_ERROR`. The response shape, schema, stored values and calculations are unchanged. The page adds the `workout-plan:view-change` event; the Volume targets drawer and its events are unchanged.
- **Calculation surface:** no calculation changed. The worked example is asserted through the interface by `e2e/volume-progress.spec.ts`: four Weighted Pull Ups sets read 3 / 3 in Volume targets and "Biceps — 2 credits" in the review. That test is in the 200 above.
- **Readings for the manager:**
  1. The region heading is the scope line, prefixed by a visually hidden "Routine review: ", so the region's accessible name says what it is. The Muscles and Exercises sections have visible headings "Muscles" and "Exercises". None of these three strings is in the accepted wording table.
  2. The two-methods line shows in every ready review, not in the loading, empty or error states. The not-counted line shows when `not_counted.rows` is above 0.
  3. An EMOM row with no stored round count reads "EMOM · N sets". The wording table has no row for that case.
  4. A refresh counts as "the same scope" only while a result (ready or empty) for that scope is shown. After an error, or while the first load is pending, a refresh shows "Loading review…".
  5. Closing the review clears its content, so reopening always shows "Loading review…". Open exercise details stay open in memory until the page is reloaded, across closing and reopening.
  6. `createRoutineReview()` attaches its own toggle, region and document listeners and returns `invalidate()` and `destroy()`, so each Vitest case can build and drop an instance. `initializeRoutineReview()` wires the page's instance.
  7. All review text is 14 px. `base.css` sizes every `<p>` with `--type-body`, which rendered 12 px, and the review overrides that inside the region.
  8. The toggle stays visible on an empty plan; opening it there shows "No exercises to review."
- **For the owner:**
  - `.vitest/json/output.json` is an untracked file in the repository root. Vitest's JSON reporter wrote it during the first mutation run, before the runs were pointed at `artifacts/`. Plain `rm` is denied in this checkout, so deleting it is the owner's.
  - `docs/product/DESIGN_BRIEF.md` was not edited. Its `--surface-1` `var()` count (62) matched HEAD and is now 63. Its Plan bundle line count (1,999), the `pages-*.css` total and the `--ink-1` and `--ink-2` counts were already stale at HEAD, and this change moves them further: the Plan bundle goes from 2,028 to 2,158 lines, `--ink-1` from 123 to 126 references and `--ink-2` from 132 to 134.
- **Blockers:** none.
