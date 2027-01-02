# Changelog

All notable changes to Hypertrophy Toolbox v3.

## Unreleased - 2027-01-02

### Starter Plan weights

- [#1080](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1080) fits the starting weight to the chosen exercise, in metric and imperial. Dumbbells in the main patterns start at half, per hand. Lunges, split squats and step-ups start at half the squat load. Band, TRX and BOSU Ball exercises, pull-ups, dips (except Machine Dips), assisted machines and one-leg hinges start at 0. No starting weight goes up, and ordinary barbell, cable and machine lifts keep theirs.
- An assisted machine planned at 0 reads "Choose assistance" on Workout Plan and Workout Log, and the log shows no weight comparison for it. Weight × reps volume of new plans drops accordingly. Sets, effective sets, saved plans and saved logs do not change.

### Progression on assisted machines

- [#1120](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1120) corrects the direction in metric. Reaching the top of the rep range on an assisted machine now suggests less help, and two misses in a row suggest more, as imperial already did. The increase also appears at 5 kg of help and below.
- When no assistance was chosen in the plan or logged yet, Progression asks for it and calculates no target. Otherwise it starts from the help you logged last, not from the plan. At a logged 0 it says that no assistance is left to remove.
- Learned suggestions on Workout Plan and Profile now follow Progression on these machines, also after repeated misses. Wrong suggestions learned earlier are corrected the next time they are shown.
- Saved goals do not change. A goal saved in the old direction reads "Increase Assistance", and you can delete it on Progression.

### Learned suggestions on assisted machines

- [#1121](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1121) stops treating the help logged on an assisted pull-up, chin-up or dip machine as strength. Profile no longer shows an estimated maximum for it or offers to promote it, and it no longer affects suggestions for other exercises.
- A logged 0 now counts as the newest help, so the next suggestion is 0, or one step of help after two misses. Both changes also apply to suggestions learned earlier, and no saved value is rewritten.
- Help promoted before this version stays in Profile, because the app cannot tell it from a value you typed. Check Bodyweight Pull-ups and Bodyweight Chin-ups under your reference lifts.

## Unreleased - 2026-12-30

### Starter Plan movement patterns

- [#1081](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1081) corrects 114 exercises. Starter Plan follows the stored movement pattern, so a glute kickback can no longer fill a triceps slot and a suitcase crunch can no longer replace a plank.
- Saved plans and logs stay intact. Updated patterns can change weekly coverage, fatigue for past weeks and suggested weights. Routine Review keeps the same muscle credits on the corrected catalog.

### Workout Plan

- [#1076](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1076) suggests 0 kg of added weight, not 25 kg, for a Bodyweight exercise that has no logged set, learned value or reference estimate. The Weight label shows "(added load)" for these exercises. Other equipment keeps the 25 kg default, and saved plan and log rows are not changed.
- When suggested values fail to load, the page shows the defaults with a warning. A successful Clear Plan now also clears the exercise selection.

### Exercise labels

- [#1072](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1072) standardizes muscle, equipment, force, mechanic, utility and difficulty labels on new installations. The API and Excel use the preferred names. The 41 stretches now appear under Force Hold, and novice exercises are listed as Beginner. Calculations and Routine Review credits stay the same.
- Existing databases keep their labels and muscle associations. The app continues to read both spellings.

## Unreleased - 2026-12-29

### Exercise catalog

- [#1083](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1083) repairs 18 exercises on new installations. Corrected muscle assignments can change summaries, volume progress and fatigue. Equipment and difficulty affect exercise selection, and profile-based starting weights can change. Hip Abductors and TFL disappear from the exercise filter when no exercise matches.
- Existing installations with a recognized predecessor normally receive only the 11 corrected movement subpatterns. The remaining 59 values stay as stored. Plans and logs stay intact. Routine Review preserves the reviewed credits whether the catalog refresh runs or is skipped.

## Unreleased - 2026-12-07

### Retired documentation

- With owner approval under #992, ordinary pushes to the task's feature branch and PR creation are part of authorized implementation. The owner still confirms each merge by PR number. The following links preserve the retired guides at `37097c40`.
  - [`docs/ai_workflow/AUTONOMY.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37097c40665d8e52e0306535e33ed18290800985/docs/ai_workflow/AUTONOMY.md) moved to [scope and approval](../CLAUDE.md#scope-and-approval), [checkout safeguards](../CLAUDE.md#checkout-isolation-and-retirement) and [live UI verification](ai_workflow/QUALITY_GATE.md#live-ui-verification).
  - [`docs/ai_workflow/DOC_RETENTION.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37097c40665d8e52e0306535e33ed18290800985/docs/ai_workflow/DOC_RETENTION.md) moved to [documentation retention](README.md#documentation-retention).
  - [`docs/ai_workflow/INDEX.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37097c40665d8e52e0306535e33ed18290800985/docs/ai_workflow/INDEX.md) moved to [the documentation index](README.md#working-on-the-project).

- With owner approval under #992, moved [checkout isolation and retirement](../CLAUDE.md#checkout-isolation-and-retirement) into `CLAUDE.md`.
  The retired [`docs/ai_workflow/PARALLEL_WORKFLOW.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/docs/ai_workflow/PARALLEL_WORKFLOW.md) and
  [`docs/ai_workflow/WORKSTREAM_OWNERSHIP.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/docs/ai_workflow/WORKSTREAM_OWNERSHIP.md) preserve the former procedure.
  Retired [`.claude/commands/worktree.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/.claude/commands/worktree.md) and its tools
  ([`scripts/new-worktree.ps1`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/scripts/new-worktree.ps1), [`scripts/audit-worktrees.ps1`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/scripts/audit-worktrees.ps1), [`scripts/seed_worktree_snapshot.py`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/scripts/seed_worktree_snapshot.py)),
  ending automated checkout creation, collision checks, SQLite seeding and ownership tracking.
  Retired [`tests/test_worktree_lifecycle.py`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/tests/test_worktree_lifecycle.py) and
  [`tests/test_worktree_snapshot.py`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/tests/test_worktree_snapshot.py) with them.
  Windows CI still runs [environment preflight](../tests/test_worktree_environment_preflight.py) on both PowerShell hosts.
- Retired the optional `css-stylelint-measure` CI job and
  [`scripts/stylelint-report.mjs`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/scripts/stylelint-report.mjs). Local lint and the
  [historical baseline](CSS_PHASE4_WP4_1_STYLELINT_BASELINE.json) remain available.
- Retired the [Python 3.15 migration execution record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/3232b0a3fd5238a5f85693bd52944a3050ee43f2/docs/python315_migration/EXECUTION.md), which opens at `3232b0a3`. The migration merged in [#566](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/566) on 2026-10-24. Its rollback advice now lives in [QUICK_START.md](../QUICK_START.md#existing-virtual-environment-uses-an-older-python): run the previous checkout with its own environment against a copy of the data, and never downgrade a 3.15 environment in place. README and ADR-013 link the pinned copy.
- Archived the KI-005 Workout Controls persistence plan to [`archive/2026/ki005_controls_persistence/PLANNING.md`](archive/2026/ki005_controls_persistence/PLANNING.md). The reasons behind each owner rule now sit beside the tests that enforce them, in the KI-005 block of [`e2e/ui-hardening.spec.ts`](../e2e/ui-hardening.spec.ts). The held Stage 4 database restore is stated in [`MASTER_HANDOVER.md`](MASTER_HANDOVER.md#preserved-obligations-in-feature-folders). No behavior changed.
- Retired the fatigue meter's Phase 1 [plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37ae8388557ab0cb7b482ec438db7d994700c3cf/docs/fatigue_meter/PLANNING.md) and [brainstorm](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37ae8388557ab0cb7b482ec438db7d994700c3cf/docs/fatigue_meter/BRAINSTORM.md), on the owner's request. Each link opens the file at `37ae8388`. Phase 1 shipped on 2026-05-03 (PR #7), and the Phase 1 and Phase 2 calibration windows both closed with no threshold change. [`fatigue_meter/PHASE2_PLANNING.md`](fatigue_meter/PHASE2_PLANNING.md) keeps the live calibration guardrails, the deferred Phase 3 work and the brainstorm's non-goals, now including the three it lacked: no sleep or nutrition tracking, no new daily input loops, and hypertrophy-relevant fatigue only. Its parking lot also records the brainstorm's unadopted proposal to exclude cardio entries, which the shipped queries score. That file, `calibration-notes.md`, `data-audit.md` and the `utils/fatigue.py` docstring now link the copies for the sections they cite.

### Page frame

- All eleven pages now use up to 2560 px of width when the browser window is wider than 1800 px, instead of stopping at 1800 px (#848). Wider windows centre the frame, the gutters are unchanged, and nothing changes at 1800 px or narrower. The cap is in CSS pixels, so app scales below 100% bring side margins back on a 2560 px screen.

### Workout Plan

- The **Force, Mechanic, Utility and Difficulty** filters now list every value stored in the catalog (#966). Utility used to offer only Basic and Auxiliary, which left 1,601 of the 1,897 shipped exercises unreachable through it; it now also offers Strength, Mobility/Recovery and Conditioning. Mechanic adds Hold. Beginner now includes the 35 exercises stored as `novice` (1,165 instead of 1,130). Spellings that differ only in case or surrounding spaces share one option. Any other value is offered and matched exactly as stored, including its case, so a client that sent `strength` in lowercase must now send `Strength`. `POST /filter_exercises` also accepts the lowercase key `force`. No stored value, calculation or generated plan changes.
- **Replace exercise** now recognizes every known spelling of the current exercise's primary muscle and equipment (#966). An alternative stored as `glutes` with `dumbbell` used to be missed for an exercise stored as Gluteus Maximus with Dumbbells. The muscle itself must still match, so Lower Back is never replaced by Erector Spinae. Text the vocabulary does not know now matches identical text only; it used to ignore case. On the shipped catalog the alternatives are the same as before. The replies, including the three no-result replies, are unchanged.
- **Excel export** writes muscle names the way the pages show them (#966). On the Workout Plan and Session Summary sheets, Simple mode now writes group names such as Quads, Glutes and Lower Back where it used to write the stored text; a muscle with no group, such as Back, keeps its stored text. Scientific mode now names a muscle as the Plan table does: by the exercise's own details for it, such as Long Head Bicep, Short Head Bicep, or by the Scientific name when the exercise lists none. It does so for every spelling, so `chest` and `Chest` give the same cell. The Session Summary sheet used to ignore the mode. Detail-muscle lists and the Isolated Muscles sheet use readable names such as Middle Trapezius and Upper Pectoralis in place of stored spellings such as `Traps (mid-back)` and `upper-pectoralis`. The file from `POST /export_large_dataset` writes each muscle's preferred name, so `chest` becomes Chest and `Erectors` becomes Erector Spinae. Headers, columns, sheet order and every number are unchanged, and unknown text is written as stored.
- **Utility** reads the same everywhere it is shown (#966): the Plan table, on first render and after a swap, and the Excel Utility column now read Basic or Auxiliary for `basic`, `Basic`, `auxiliary` and `Auxiliary`, matching the filter. They used to show the stored spelling, so two rows could read `basic` and `Basic`. Every other value, such as Strength, is shown exactly as stored. `GET /get_workout_plan` and the swap reply still return the stored text.
- Rows with a blank routine name now have a working **Unassigned (no routine name)** tab, and a routine named `all` no longer acts as the All tab (#886). Rows with an empty routine name used to sit under an "Unknown" tab that showed none of them, and names made only of spaces got tabs with no visible label. A tab whose name would read like another tab's gets a "(routine)" or numbered "(routine 2)" suffix. On the Unassigned tab, Routine Review explains how to review those rows instead of failing. Stored routine names, the API and the schema are unchanged.
- Rows with no routine name now read **Unassigned (no routine name)** on the other pages too (#941): the Plan table, Workout Log, Session Summary and its fatigue line, Weekly Summary pattern coverage, the Progression dropdown, and the error messages that name a plan row with an invalid value. They used to read "N/A", "Unassigned" or nothing at all. A routine named `Unassigned` keeps its name. Session Summary still puts rows with an empty routine name in the same group as a routine named `Unassigned`, and that group reads `Unassigned` whenever the named routine contributes to it. In the Plan table, a name made only of separators, such as ` -  - `, now shows itself instead of "N/A". `/session_summary` JSON adds `routine_label` to each row; `routine`, every number, every grouping, the schema and stored names are unchanged.
- After a swap, the row's **Movement Pattern** and **Movement Subpattern** now show the replacement exercise's values at once (#863). They used to keep the replaced exercise's values until the page reloaded. `POST /replace_exercise` adds `movement_pattern` and `movement_subpattern` to `updated_row`: the replacement's catalog values, or `null`. Its other fields, the schema and stored data are unchanged.
- After a swap, the row's thumbnail, reference-video button and the superset checkbox's screen-reader label now belong to the replacement exercise at once (#865). They used to stay with the replaced exercise until the page reloaded or a routine tab was clicked, and that tab click showed the replaced exercise's image and video under the replacement's name. `POST /replace_exercise` adds `media_path` and `youtube_video_id` to `updated_row`: the image path `GET /get_workout_plan` returns for the same row, and the replacement's curated video id. Each is `null` when the replacement has none. Its other fields, the schema and stored data are unchanged.
- From 1360 px the Plan table stacks related fields into four grouped cells in both Simple and Scientific mode (#848): Muscles (Primary, Secondary, Tertiary and Isolated), Movement (pattern above subpattern), Supporting muscles (Stabilizers and Synergists) and Reps (Min and Max side by side). Scientific shows 16 columns instead of 22 and fits a 1920 px window without sideways scrolling; Simple shows 13 instead of 16. Each value keeps its own label for screen readers, and Min and Max keep their own edit buttons. Phone and tablet cards are unchanged, as are the Excel export, the API, the schema and every calculation.
- After a swap, the row's muscles now show in the current naming mode and stay correct through a Simple/Scientific switch (#848). Before, they showed the raw catalog names, and a switch brought back the replaced exercise's muscles.
- The Style badge is now announced by its visible text followed by "change execution style" (for example "STD, change execution style" or "AMRAP90s, change execution style"), instead of "Click to change execution style" (#848).

### Backup Center

- A refused restore now stays open as **Restore refused**, lists each refused row and offers **Restore the rest**, which restores every other restorable row and lists the left-out ones with their problems in the result; the backup is unchanged (#819). `POST /api/backups/<id>/restore` accepts an optional `leave_out_item_ids`, which must equal the refusal's new `error.refused_item_ids`. A "not used by the style" problem now quotes a value that is not an integer, so an empty string shows as `""`. The schema and stored data are unchanged.

### CI and quality gates

- `JS Unit (Vitest)` is now a required check on `main` (#801), so a failing Vitest case blocks a merge; coverage stays report-only. `/run-tests` and `/verify-suite` do not run Vitest; use `npm run test:js`.
- Retired the CSS contract tests that pinned only closed work (#1006): selectors and classes that stay deleted and that nothing applies, exact line and rule counts, and the findings of the terminated P3 arc. The 16 CSS contract modules go from 215 test functions to 129. Every check of live selectors, tokens, keyframes, load order, `@layer` placement, reduced motion, the capture-helper blind-spot register and the snapshot manifest stays.
  - Full pytest no longer fails on an uncommitted `static/css` edit; `test_this_packet_wrote_no_production_css` is gone.
  - Line numbers in `tests/test_css_cascade_contracts.py` and `tests/test_visual_selector_contracts.py` are no longer compared with the `contractAnchors` and `pinnedDeclarations` blocks of [the WP4.4-a baseline](CSS_PHASE4_WP4_4_A_BASELINE.json), which stay as last measured.
  - The C1–C5 table-helper contracts that earlier entries cite in `tests/test_css_wp4_4_layout_contracts.py` are retired: no template or script applies those classes.
  - Adding or removing a tool under `scripts/css_audit/` still reds `tests/test_css_theme_dark_p3_audit_contracts.py`.

## Unreleased - 2026-12-06

### Backup Center

- Save current plan first now stamps the pre-restore snapshot name in the browser's local time instead of UTC (#820). Earlier snapshots keep their UTC stamps, so a name sort can misplace them among new ones.
- The library's Created date now shows the local time a backup was saved instead of shifting it by the host's UTC offset (#843). The `/api/backups` list, detail and PATCH responses send `created_at` as offset-less local ISO 8601 (`2026-12-06T17:54:32.410833`), as POST already did, instead of a GMT-labelled HTTP date; POST now returns the stored value. Stored rows are unchanged.

### Volume Splitter

- Volume History now lists saved plans newest first across days instead of by the weekday name in their date text (#856). With a full 100-row History, **N sets shown** and the omitted muscle count in the active-plan line now apply to the plans tied at the oldest returned save time, instead of to whichever plan sorted last. The API, schema and stored data are unchanged.

### User Profile

- Learned Calibration's **Last observed** column now shows the local day of the latest scored log instead of its UTC date (#859). On a UTC+2 computer, a log added at 01:30 used to show the previous day. `GET /api/user_profile/calibration/dashboard` adds `last_observed_day` to each learned row: the `YYYY-MM-DD` that `reporting_day()` gives Fatigue, Session Summary and Excel export, or `null`. `last_observed_at`, the schema, stored data, ordering and confidence are unchanged.

### Backup and recovery

- A quarantined database is now reported in the app (#822). While a `database.db.corrupted_<timestamp>` file sits beside the live database, every page shows a dismissible notice naming it, the database folder and the snapshot folder, with a link to the README recovery steps.
- Startup snapshots no longer destroy good ones after a data loss. Startup skips the snapshot, and so rotates nothing out, when no table that Erase All Data drops holds a row. Rotation also never deletes the snapshots taken before the oldest quarantined file while that file exists. The pre-erase snapshot and its response are unchanged. The README recovery steps no longer rename, and later delete, the quarantined file.

### Retired documentation

- Trimmed `LEFTOVERS_BY_PRIORITY.md` from 940 lines to 243, on the owner's request (the Q13 Slice 2 split in `project_direction/AGREED_PLAN.md`). The queue was reconciled in October, and its last owner-gated items were decided on 2026-12-03 (#687, #620, #623). The file keeps the rules that outlived their items, two P3 proposals, the held-artifact table, §4 and §4a, and an index of the entries cited from code and CI. The audit findings, the P1–P3 entries, the done-or-superseded table and the evidence logs are in the [copy at `6e2ae526`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md). Five docs links that named a removed entry now point at that copy.
- Trimmed `REFACTOR_PLAN.md` from 1749 lines to 229, on the owner's request (this overrides the declined Q13 split in `project_direction/AGREED_PLAN.md`). The plan is closed. The file keeps its status, the P3 and CSS constraints that still bind, the global rules, the OD1–OD10 owner decisions, the owner review table and an index of the sections cited from code and CI. The work-packet specifications, scan dispositions and earlier status updates are in the [copy at `82c0310a`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/82c0310a86d7554dedf9696b35849e932732a70f/docs/REFACTOR_PLAN.md). `/status` and two docs links follow.
- Trimmed `UI_SCENARIOS_GAP_ANALYSIS.md` from 714 lines to 74, on the owner's request (this overrides the declined Q13 split in `project_direction/AGREED_PLAN.md`). It keeps the Known Issues table (§0, unchanged), the contracts the UI tests lock, the unreproduced risks and the summary-page backlog. The old status tables, covered risk rows and February 2026 review logs are in the [copy at `c5115858`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c51158584873272c88b5ac1472b703f800282d79/docs/UI_SCENARIOS_GAP_ANALYSIS.md). The comments in `e2e/ui-hardening.spec.ts` and `static/js/modules/__tests__/exercises.test.js` now cite §0 rows instead of the removed §3 and line 105.
- Retired six records whose work is closed (docs batch 9). Each link opens the file at `77058bd0`.
  - The WP4.4 CSS arc's [plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/PLANNING.md) and [N4 continuation authority](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/N4_CONTINUATION_AUTHORITY.md). The arc closed on 2026-08-01 with PRs #212, #216 and #217; `.claude/rules/verification.md` now records it as closed.
  - The [WP4.4-a baseline evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md) (PR #187). Its blind-spot register lives on as `oracleBlindSpots` in [`CSS_PHASE4_WP4_4_A_BASELINE.json`](CSS_PHASE4_WP4_4_A_BASELINE.json), which `tests/test_css_wp4_4_a_baseline_contracts.py` holds equal to `e2e/visual-helpers.ts`. [`ai_workflow/QUALITY_GATE.md`](ai_workflow/QUALITY_GATE.md) now cites that register.
  - The workout.cool [integration plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/PLANNING.md) and [video reference](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md). MuscleMap replaced the body maps; exercise images and reference videos shipped. [`product/APP_FLOW.md`](product/APP_FLOW.md) describes the video control, `scripts/apply_youtube_curated.py` documents the curated-ID import and `static/vendor/free-exercise-db/NOTICE.md` records the image provenance.
  - [`ACTIVE_DEVELOPMENT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/ACTIVE_DEVELOPMENT.md). Its fatigue calibration guardrails and restart recipe moved to [`fatigue_meter/PHASE2_PLANNING.md`](fatigue_meter/PHASE2_PLANNING.md#live-calibration-guardrails), and its stop condition for unclear license or attribution moved to [the former autonomy guide](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37097c40665d8e52e0306535e33ed18290800985/docs/ai_workflow/AUTONOMY.md#when-to-drop-back-to-interactive-mode). `CLAUDE.md`, `ai_workflow/QUALITY_GATE.md` and [`docs/ai_workflow/PARALLEL_WORKFLOW.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/docs/ai_workflow/PARALLEL_WORKFLOW.md) already superseded its other agent rules.
- Retired the [service extraction plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c2aeec449541a72bbcc1feef4538576d87f38da8/docs/service_extraction/PLANNING.md). [PR #556](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/556) moved exercise removal into the Workout Plan service. [Issue #594](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/594#issuecomment-7439918644) records the decision to end the workstream and the remaining removal-specific follow-ups.
- Retired eight records whose work is closed. Each link opens the file at `5e4db330`.
  - JS Unit qualification and rename evidence: [`EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/r23_js_unit_promotion/EVIDENCE.md), [`main-js-jobs.csv`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/r23_js_unit_promotion/main-js-jobs.csv) and [`Q4_RENAME.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/r23_js_unit_promotion/Q4_RENAME.md). PR #547 recorded the accepted qualification and PR #554 shipped the rename with its seeded-failure proof. The [decision record](r23_js_unit_promotion/DECISION.md), the activation sheet and its settings JSON stay; [#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801) holds the activation decision.
  - The docs-cutover [CSS pilot record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/docs_cutover/PILOT_CSS.md) (PR #653). Its [manifest](docs_cutover/PILOT_CSS_MANIFEST.csv) stays and is linked from the cutover README.
  - The [Body Composition tracker](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/archive/body_composition/development_issues.md), shipped by PRs #31 and #32. The formulas and reference tables live in `utils/body_fat.py`.
  - The [workout.cool execution log](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/workout_cool_integration/EXECUTION_LOG.md). Video curation stays parked under #635; its reopening criteria are in [the video reference](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md#curation-closed-2026-05-23-diminishing-returns) and the plan's [coverage target](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/PLANNING.md#47-coverage-target).
  - The [quality-gate routing plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/quality_gate_routing/PLANNING.md) (PR #356). [`ai_workflow/QUALITY_GATE.md`](ai_workflow/QUALITY_GATE.md) states the routing and #598 records the dispositions.
  - The [table-helper cleanup evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/css_table_helpers_cleanup/EVIDENCE.md) (PR #300). The C1–C5 contracts in `tests/test_css_wp4_4_layout_contracts.py` state what replaced the helpers.
- Retired the [Workout Log date-save plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/492768b88ce96b141d4634ec082e3b78a7a4a7ec/docs/workout_log_date_saves/PLANNING.md) at `492768b8` (#812, PR #818); the owner overrode its keep-active line. [`product/APP_FLOW.md`](product/APP_FLOW.md) describes the shipped behaviour. The work queue's `$orchestrate` row now points at the orchestration plan's deferral and trigger instead of #623.

### CSS documentation

- Restored the [WP4.0 screenshot manifest](CSS_PHASE4_WP4_0_SCREENSHOT_MANIFEST.sha256) unchanged from `d193976d`. #817 retired it by mistake; the owner's 2026-12-01 decision to keep it in the checkout still stands.

### Documentation retention

- Retired the [Pyright filter-predicates plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/492768b88ce96b141d4634ec082e3b78a7a4a7ec/docs/pyright_filter_predicates/PLANNING.md) (PR #430); #835 now tracks its two mutation gaps and the dual-shape question. Retired the [Windows baseline recovery checkpoint](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/492768b88ce96b141d4634ec082e3b78a7a4a7ec/docs/visual_baseline_win32/CHECKPOINT.md) (#304); its hard prohibitions now live in [`.claude/rules/verification.md`](../.claude/rules/verification.md#visual-baseline-prohibitions). Both links open the files at `492768b8`. This replaces the archive moves proposed in #826 and #827.
- Retired six records whose work is closed. Each link opens the file at `5a3f74b6`.
  - The [WP4.4-e layout evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md) (PR #195; PR #300 closed its §4a deferral). #623 kept it as published, and the pinned link keeps it unchanged. The C1–C5 contracts in `tests/test_css_wp4_4_layout_contracts.py` state what holds today.
  - The [braces remediation evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/BRACES_REMEDIATION.md) (#513, PR #519). Its rule for revisiting the `@zklogic/braces@3.0.7` override now lives in [NPM audit policy §6.4](NPM_AUDIT_SEVERITY_POLICY_DECISION.md#64-braces-remediation-and-exception-retirement-2026-10-18), and the allowlist note points there.
  - The [CI/CD improvement plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/archive/ci_cd/CI_CD_IMPROVEMENT_PLAN.md) and its [Phase 3 council plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/archive/ci_cd/phase3/PLANNING.md) (PRs #40–#51; Phase 3 shipped in PR #43). Each of the plan's six §6 proposals has a home: distribution in `release.yml` and the packaged Windows smoke, JS unit tests in the `js-unit` job, and mobile and tablet viewports in the required functional specs and the visual matrix. ADR-004 closed cross-browser runs (#590), #639 kept coverage as measurement without a threshold, and the known-red audit is done (`LEFTOVERS_BY_PRIORITY.md`, old A12).
  - The [visual-determinism plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md), whose decision ADR-011 records. Its §8.10 replacement map now sits in the `BYTE_GATE_EXEMPT` header comment in `e2e/visual-helpers.ts`, its §5 regeneration rule in [`.claude/rules/verification.md`](../.claude/rules/verification.md#visual-baseline-prohibitions), and [#837](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/837) checked the functional suite's startup race from its §4.2 (refuted; see *E2E documentation* below).
  - The [#712 export council plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/export_deferred_proposals/PLANNING.md) (#712, PR #780; #784, PR #785). The owner overrode its keep-active line. #712 and #784 record every lead it held as kept, declined or not selected, including the error toast that grows taller than a narrow window.
- Retired 41 files whose work is closed. Each link opens the file at `d9ff0910`.
  - The [#733 menu review screenshots](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/d9ff09105f6af769c64d33719017a475f05a7522/docs/product/review-733) and the [#736 step 1 visual review](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/d9ff09105f6af769c64d33719017a475f05a7522/docs/product/review-736). Nothing in the repository linked to them, and the issue and PR comments that show them link a fixed commit. The owner overrode the rule that keeps `docs/product/**`, for these two folders only.
  - The worktree cleanup campaign records: the [campaign plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md), the [closeout, owner acceptance and evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup) and the three [archived plans](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans) (#688). The owner closed the campaign through PR #669 and overrode #688's decision to keep these records; the standing rule is in [CLAUDE.md](../CLAUDE.md#checkout-isolation-and-retirement). At the time, `tests/test_agent_workflow_contracts.py` scanned every `docs/ai_workflow` file, so retiring the plan removed one of its nodes and changed the test inventory.
  - The [CLAUDE.md audit](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/CLAUDE_MD_AUDIT.md). Both of its debt sections were empty, and `.claude/rules/database.md` and `.claude/rules/routes.md` state the rules it checked. `CLAUDE.md` drops its pointer.
  - The [app.py review plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/APP_PY_REVIEW_PLAN.md), closed 2026-08-01, in the reference-repairing move #595 asked for. Its note on the unreachable `internal_error` handler now lives in `utils/CLAUDE.md`; `app.py`, `utils/CLAUDE.md` and `.claude/rules/database.md` already document its other intentional behaviors.
  - The [local-first assets plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/local-first-assets/PLANNING.md) (PR #341). `tests/test_local_first_assets.py` and `static/vendor/*/NOTICE.md` hold the contract.
  - The [Step 12 JS-unit Gate 0 packet](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md). #592 closed its qualification ledger on 2026-12-05, and #801 holds the activation decision. Its §4 Vitest rules now live in [`.claude/rules/testing.md`](../.claude/rules/testing.md#vitest-rules).
- Retired the three history archives under `archive/2026/`. Each link opens the file at `a9df1390`. The [handover history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/master-handover/CURRENT_STATE_HISTORY.md) was first archived from `MASTER_HANDOVER.md` on 2026-10-19, and later outgoing blocks were added at its top. The [work queue history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md) (§§1–4, 8 and 10–26 of `OPEN_WORK_EXECUTION_PLAN.md`) and the [orchestration history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/cross-model-orchestration/CROSS_MODEL_ORCHESTRATION_HISTORY.md) from `ai_workflow/CROSS_MODEL_ORCHESTRATION_PLAN.md` moved word for word on 2026-10-20. A bare section number from those ranges now refers to the pinned file. The orchestration plan already states the `$orchestrate` deferral and its trigger. The work queue's feature-folder row no longer lists the visual-determinism folder that batch 6 (PR #838) retired.

### E2E documentation

- Corrected the catalog-upgrade "startup race" text that #837 refuted: `app.py` finishes `upgrade_catalog_from_seed()` before the server answers any request, so no page is served from the pre-upgrade catalog. Comments, docstrings and failure messages only; no assertion or behavior changed.

## Unreleased - 2026-12-05

### Retired documentation

- Retired the toast and Volume Splitter failure packets: [U1 calculation failure feedback](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/volume_failure_feedback/PLANNING.md), [U1-FOLLOWUP-1 Vitest coverage](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/u1_followup_1_vitest/PLANNING.md), [U3a type-word collision](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_type_word_collision/PLANNING.md) and [U3b action continuity](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md). `toast.js`, `volume-splitter.js` and their tests state the owner rulings where they apply, and #551 and #553 closed the follow-up.
- Retired the H-LINUX-UNSYNC-01 diagnostic ([Gate 0](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE0.md), [Gate 1](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md), [Gate 2](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE2.md)) after option C landed in #548, the [deep-gate robustness evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_robustness_gate0/EVIDENCE.md) behind #474, the [#565 socket plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/issue565_socket_allocation/PLANNING.md) behind ADR-014, and the [export follow-up plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/export_followups/PLANNING.md) for #784.
- Retired the eleven verbatim [MSYS reviewer reports](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/msys_destination_validation/reviews) and the [reconciliation input](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/msys_destination_validation/evidence/RECONCILIATION_INPUT.md). The kept plan records every disposition and each report's SHA-256.
- Retired the [Fatigue Stage-4 handoff](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/fatigue_meter/STAGE4_PARKED_HANDOFF.md) after its 2026-11-20 review date, the [heatmap plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/fatigue_meter/HEATMAP_PLANNING.md) (#339), the Windows baseline [evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/visual_baseline_win32/EVIDENCE.md) and [dimension table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/visual_baseline_win32/DIMENSION_DELTA.md) (#309; the checkpoint and its prohibitions stay), the [User Profile execution log](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/user_profile/EXECUTION_LOG.md), the Testing Strategy [Phase 2](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_phase2/PLANNING.md) and [Phase 3 Packet E](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_phase3/PLANNING.md) plans, and the [application-factory plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/app_factory/PLANNING.md) (#545). `CLAUDE.md` and `.claude/rules/database.md` state the startup contract.
- Retired the [D4 invariants plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_d4_invariants/PLANNING.md) (ADR-009; #821 tracks the deferred Packet C), the [backup execution-fields plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/backup_export_execution_fields/PLANNING.md) (#567, #568, ADR-015; #819 tracks the two deferred follow-ups), the [backup confirmation plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/backup_confirmation_continuity/PLANNING.md) (#820 tracks residual 7) and the [FINDING-1 residual plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md) (ADR-010; #822 tracks the missing quarantine notice).
- Retired archived records: the [WP4.3i-h evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/css-wp4-3i-h/CSS_PHASE4_WP4_3I_H_EVIDENCE.md), the [Q10 blind-spot register evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/css-q10-blind-spot-register/CSS_Q10_BLIND_SPOT_REGISTER_EVIDENCE.md), the [dumbbell load-basis fix](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/profile-dumbbell-load-basis/DUMBBELL_LOAD_BASIS_FIX.md), the [product documentation plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/product-docs/PRODUCT_DOCS_PLAN.md), the [root-cleanup audit](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/root-cleanup/rootdircleanup.md) behind ADR-002, the [User Profile development issues](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/user-profile/development_issues.md), the [docs audit plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/DOCS_AUDIT_PLAN.md), the plan-volume [planning](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION_PLANNING.md) and [execution](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION_EXECUTION.md) records (#632 holds their follow-ups), the [mapper coverage baseline](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/workout_cool_integration/checkpoint3_coverage.md) and the [one-off scripts](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/one-off-scripts) with their README.

### Documentation archive

- Retired the [July 2026 grounding scan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/archive/2026/grounding-scan) (its README, findings, progress tracker, recommendations and 21 phase reports). The refactor plan and `LEFTOVERS_BY_PRIORITY.md` absorbed its A and B tracks, `DUPLICATION_REGISTRY.md` keeps its duplication ledger, and [#814](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/814) tracks the section C items that had no other home.
- Retired the [former development status history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/2026/active-development/ACTIVE_DEVELOPMENT_HISTORY.md), [starter-plan tracker](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/PLAN_GENERATOR_IMPLEMENTATION.md), [completed dead-code audit](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/CLEANUP_V2_DEAD_CODE_AUDIT.md) and the CI plans for [Linux visual baselines](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/ci_cd/phase4_2/PLANNING.md) and [branch protection](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/ci_cd/phase5/PLANNING.md).

### Documentation

- Retired the #736 redesign plans and their mockups for [Home](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/home_redesign/PLANNING.md), [navigation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/navigation_redesign/PLANNING.md), [Progression](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/progression_redesign/PLANNING.md), [Volume Splitter](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/volume_splitter_redesign/PLANNING.md), [Body Composition and Backup](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/body_backup_redesign/PLANNING.md), [summaries and Fatigue](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/summary_fatigue_redesign/PLANNING.md), [Workout Plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_plan_redesign/PLANNING.md), [Profile](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/profile_redesign/PLANNING.md), [motion](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/motion_redesign/PLANNING.md), the [Workout Log pilot](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_log_pilot/PLANNING.md) and the [integrated review](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/ui_redesign_final_review/PLANNING.md). [The design brief](product/DESIGN_BRIEF.md) describes the shipped design; its decision links and those in the accessibility register now point at these files at `f771e18f`. [#812](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/812) tracks the six behaviors the pilot left as they are. `ui_redesign_final_review/K62_RUN.md` stays as the diagnostic runbook.
- Retired the four optional CSS audits in `refactor_optional/`: [bounded shared CSS](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a01b5823768c71f684dc0589d0aec736d7f75332/docs/refactor_optional/audits/bounded_shared_css_audit.md), [dark theme and P3](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a01b5823768c71f684dc0589d0aec736d7f75332/docs/refactor_optional/audits/theme_dark_and_p3_feasibility.md), [Workout Log](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a01b5823768c71f684dc0589d0aec736d7f75332/docs/refactor_optional/audits/workout_log_optional_audit.md) and [Workout Plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a01b5823768c71f684dc0589d0aec736d7f75332/docs/refactor_optional/audits/workout_plan_optional_audit.md). [#480](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/480) reconciled the shipped cleanups, and [#621](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/621), [#622](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/622) and [#623](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/623) record the final decisions on the remaining proposals.
- Retired the [related-exercise transfer design](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a01b5823768c71f684dc0589d0aec736d7f75332/docs/user_profile/RELATED_EXERCISE_TRANSFER_DESIGN.md). [#53](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/53) shipped it, and [the learned-calibration plan](user_profile/LEARNED_CALIBRATION_PLAN.md) remains the canonical calibration record.
- Retired the [scale-button plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/67c6f11540d62a51eb3682af8f30a74842713592/docs/css_scale_btn_cleanup/PLANNING.md) after [#302](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/302). The [evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_scale_btn_cleanup/EVIDENCE.md) records what was removed, how it was measured and what still applies to the compact controls.
- Retired the [Volume Progress Pyright plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/67c6f11540d62a51eb3682af8f30a74842713592/docs/pyright_volume_progress/PLANNING.md). [#299](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/299) records the type fix. [#719](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/719) added the blank-row tests. [#620](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/620#issuecomment-7383047247) closed with the shared-list limitation accepted under AUD-0202.
- Retired the completed plans for [Coan deadlift classification](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/coan_deadlift_classification/PLANNING.md), [set and rep bounds](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/sets_reps_bounds/PLANNING.md), [summary read errors](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/summary_isolated_read_errors/PLANNING.md), [Workout Log read errors](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/workout_log_read_errors/PLANNING.md) and [volume export validation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/volume_export_validation/PLANNING.md).
- Retired the [fatigue reporting-day](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/fatigue_reporting_day/PLANNING.md), [workout reporting-day](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/workout_reporting_day/PLANNING.md), [mobile menu](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/mobile_menu_panel/PLANNING.md), [Firefox UI scale](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/firefox_ui_scale/PLANNING.md) and [CodeQL exception response](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/codeql_exception_responses/PLANNING.md) plans.
- Retired the [Python 3.15 migration plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/python315_migration/PLANNING.md). The [execution record and rollback instructions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/3232b0a3fd5238a5f85693bd52944a3050ee43f2/docs/python315_migration/EXECUTION.md#upgrade-and-rollback) remained in the checkout until it was retired as well.

### Workout Plan

- Clear Plan now warns that it also deletes workout log entries imported from the plan (#784).

### CSS documentation

- Retired the Workout Plan evidence for [table token fallbacks](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/CSS_PHASE4_WP4_3I_F_EVIDENCE.md) and [remaining defined-token fallbacks](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/CSS_PHASE4_WP4_3I_G_EVIDENCE.md). The [cascade tests](../tests/test_css_cascade_contracts.py) cover both removals.
- Retired the CSS Phase 4 packet evidence through WP4.3j. That covers the archived foundation and route packets [WP4.-1](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_-1_EVIDENCE.md), [WP4.0a](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_0A_EVIDENCE.md), [WP4.1](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_1_EVIDENCE.md), [WP4.2](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_2_EVIDENCE.md), [WP4.3a](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_3A_EVIDENCE.md) and [WP4.3b](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_3B_EVIDENCE.md); the [WP4.0 known-red ledger](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_0_EVIDENCE.md) and its [screenshot manifest](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_0_SCREENSHOT_MANIFEST.sha256); the [WP4.1 token inventory](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_1_TOKEN_INVENTORY.md); the route cleanups for [Progression](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3C_EVIDENCE.md), [Volume Splitter](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3D_EVIDENCE.md), [Welcome](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3E_EVIDENCE.md), [Session Summary](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3F_EVIDENCE.md), [Weekly Summary](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3G_EVIDENCE.md) and [User Profile](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3H_EVIDENCE.md); the Workout Plan packets [i-i](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_EVIDENCE.md), [i-b](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_B_EVIDENCE.md), [i-c](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_C_EVIDENCE.md), [i-d](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_D_EVIDENCE.md), [i-e](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_E_EVIDENCE.md), [i-dead](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_DEAD_EVIDENCE.md) and [i-filter-btn](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_FILTER_BTN_EVIDENCE.md); and the Workout Log packets [j-a](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_A_EVIDENCE.md), [j-b](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_B_EVIDENCE.md), [j-b-dead](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_B_DEAD_EVIDENCE.md), [j-c audit](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_C_AUDIT_EVIDENCE.md), [j-c-dead](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_C_DEAD_EVIDENCE.md) and [j-d](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_D_HOVER_PAINT_EVIDENCE.md). The [refactor plan](REFACTOR_PLAN.md) records each closeout, and the [cascade tests](../tests/test_css_cascade_contracts.py) keep the contracts that still apply. #621, #622 and #623 closed the remaining proposals.
- Retired the WP4.4 packet evidence for [b](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_B_BASE_EVIDENCE.md), [c](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_C_MOTION_EVIDENCE.md), [d1](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D1_A11Y_EVIDENCE.md), [d2](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md), [f1](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_F1_NAVBAR_EVIDENCE.md), [f2](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_F2_NAVBAR_EVIDENCE.md), [g](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_G_COMPONENTS_AUDIT_EVIDENCE.md), [h](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_H_COMPONENTS_DEAD_EVIDENCE.md), [i](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_I_IS_REPAIR_EVIDENCE.md), [j](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_J_THEME_DARK_EVIDENCE.md) and [k](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_K_INTEGRATION_EVIDENCE.md), the N4 inventories [A](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_N4_INVENTORY_A_IS_FAMILY.md) and [B](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_N4_INVENTORY_B_REGIONS_ABC.md), the [visual-helper band proof](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_VISUAL_HELPER_BAND_EVIDENCE.md), the [i–k handoff](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_phase4_wp4_4/EXECUTION_HANDOFF_I_K.md) and the [evidence corrections](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_phase4_wp4_4/EVIDENCE_CORRECTIONS.md) for #581 and #601. The [quality gate](ai_workflow/QUALITY_GATE.md) and the [WP4.4 plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/PLANNING.md) keep the rules and link each record at its last commit. The [baseline evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md) with the oracle blind-spot register, the [N4 continuation authority](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/css_phase4_wp4_4/N4_CONTINUATION_AUTHORITY.md) and the [`e` layout evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md), which #623 kept as published, stay.
- Retired the [table-helper plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_table_helpers_cleanup/PLANNING.md) (#300), the [scale-button evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_scale_btn_cleanup/EVIDENCE.md) and [council findings](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_scale_btn_cleanup/COUNCIL_FINDINGS.md) (#302), the [theme-dark P3 plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_theme_dark_p3/PLANNING.md), which ended at P3-a0, and the [display-utility evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/dnone_display_utilities/EVIDENCE.md) (#303). The accessibility and display-utility contract tests cover the shipped changes, and #623 closed the follow-up proposals. The [table-helper evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/css_table_helpers_cleanup/EVIDENCE.md) stays.

## Unreleased - 2026-12-04

### Export

- Export All Tables (Workout Plan) and Export workout data (Weekly and Session Summary)
  now show the loading spinner while the workbook is requested and read (#784).
  Activating the control again while an export is running does nothing; before, it
  started a second download.

## Unreleased - 2026-12-03

### Export

- When Export All Tables (Workout Plan) or Export workout data (Weekly and Session
  Summary) fails on the server, the error toast now shows the server's message and a
  request ID instead of the fixed text "Failed to export to Excel" (#712). The message
  names the plan rows to fix when an invalid rep range caused the failure, and the toast
  has a 30-second auto-hide delay. A network failure, or an error reply that is not a
  JSON envelope, still shows the fixed text.
- The browser console no longer prints debug lines during an Excel export.

## Unreleased - 2026-11-16

### Catalog

- Reclassified `Barbell Coan Deadlift` (#715) in the shipped catalog. It was the only
  hinge exercise with a Quadriceps primary. It is now Gluteus Maximus primary,
  Quadriceps secondary and Lower Back tertiary, with isolated muscle
  `gluteus-maximus`, to match `Barbell Sumo Deadlift`. The movement pattern stays
  `hinge` / `deadlift`. New installs credit its sets to Gluteus Maximus in the weekly
  and session summaries. Existing installs keep their current values, because muscle
  fields and isolated-muscle mappings are user-owned and the catalog upgrade refreshes
  only movement and media columns. To use the new classification there, edit the
  exercise.

### Plan and log input

- Sets and rep counts are now validated on every write (#596). Plan sets and plan rep
  bounds must be whole numbers of at least 1, and scored reps whole numbers of at least
  0. Negative, zero (for the plan) and fractional counts are rejected with a message
  instead of being stored, so they can no longer produce negative totals in the
  summaries and exports. The Add Exercise form no longer auto-corrects a count; it
  rejects it. Existing rows with invalid counts stay editable so they can be repaired.
- Exporting the plan to the workout log is refused while any plan row has an invalid
  count. The message names the routine and exercise to correct.
- Restoring a backup skips rows with invalid counts and reports how many rows were
  skipped and why. When every row is skipped, the message says the current plan and
  workout log were cleared.
- A saved scored rep of zero now displays as `0`, with its progression indicator.

### Documentation retention

- Retired twelve completed records and navigation stubs to Git history:
  - `docs/archive/2026/fetch-wrapper/WP3_5_FETCH_INVENTORY.md`
  - `docs/archive/MISSING_TESTS_CHECKLIST.md`
  - `docs/archive/MISSING_TESTS_PART2.md`
  - `docs/archive/SUPERSET_FEATURE.md`
  - `docs/archive/ci_cd/phase1/PLANNING.md`
  - `docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION.md`
  - `docs/backup_schema_version/PLANNING.md`
  - `docs/deep_gate_robustness_gate0/GATE1_PLAN.md`
  - `docs/doc_truth/PLANNING.md`
  - `docs/p1_4_debug_scaffolding/PLANNING.md`
  - `docs/user_profile/PLANNING.md`
  - `docs/worktree_cleanup/AMENDMENT_2026-09-28.md`

  [Removed From Active Docs](README.md#removed-from-active-docs) records each maintained
  replacement and its historical copy at `a0c32d637ee1e5e450d3e858a8ff75538956263f`,
  the last-containing commit on this batch branch. Repaired navigation and historical
  references in the same change. Unique evidence, unresolved work and
  `archive/DOCS_AUDIT_PLAN.md` remain in the checkout.

### Documentation archive

- Archived the grounding-scan evidence set (owner-approved 2026-11-15):
  `docs/scan/README.md` → [`archive/2026/grounding-scan/README.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/archive/2026/grounding-scan/README.md) and
  `docs/scan/PHASE_02.md`–`PHASE_22.md` → [`archive/2026/grounding-scan/phases/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/archive/2026/grounding-scan/phases).
  The 21 phase files are byte-identical. The README gains a two-line archive note and nine re-pointed link targets.
  Inbound links and path citations are repaired in the same change; dated inventories that name `docs/scan/`
  are left as history.

## Unreleased - 2026-11-15

### Documentation archive

- Archived the three closed worktree cleanup plans (#688), with approvals, reviewer findings and evidence kept:
  `docs/WORKTREE_CLEANUP_PLAN.md` → [`archive/2026/worktree-plans/p1_2/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/p1_2/PLANNING.md),
  `docs/worktree_cleanup/PLANNING.md` → [`archive/2026/worktree-plans/operation-a/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md) and
  `docs/worktree_cleanup_amendment/PLANNING.md` → [`archive/2026/worktree-plans/drive-root-amendment/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/drive-root-amendment/PLANNING.md).
  Each gains a one-line archive note; other edits are relative-link repairs. The closeout, owner acceptance, evidence files,
  the amendment reference stub and [`ai_workflow/WORKTREE_CLEANUP_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md) stay in place.

### Documentation reconciliation

- Recorded the worktree campaign closure and the already-published amendment, corrected U1 follow-up and fast-uri PR navigation, and linked P2.4's accepted limitation to #687.
- Added the Python 3.15 acceptance closeout from #566 while retaining failed, unrun and retried browser results accurately. Historical evidence and all three Batch 2 candidate plans remain in the checkout.

## Unreleased - 2026-11-14

### Documentation retention

- Retired six shipped feature plans to Git history: `docs/agent_workflow_integrity/PLANNING.md`,
  `docs/blank_null_rep_bounds/PLANNING.md`, `docs/page_readiness/PLANNING.md`,
  `docs/pyright_volume_splitter/PLANNING.md`, `docs/superset_routine_selection/PLANNING.md` and
  `docs/wpb4_unassigned_bucket/PLANNING.md`. The shipped code and its tests carry the behavior;
  [`docs/README.md`](README.md) (*Removed From Active Docs*) links each plan at this batch's main
  base, `189756f473601850c82912f43f25f16396bdc8fa`. The last batch-branch commit containing all
  six is `97003ee62c45fd56a0d4d659da2327ed4c44fbd1`; their contents are identical at both commits.

## Unreleased - 2026-11-11

### Documentation retention

- [Documentation Retention](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37097c40665d8e52e0306535e33ed18290800985/docs/ai_workflow/DOC_RETENTION.md) gains a retirement route: a
  completed or abandoned plan may leave the checkout and remain in Git history, one
  reviewed batch of exact files at a time. Archiving remains available.
- Retired `docs/FILTER_VIEW_MODE.md` and `docs/program_backups.md`. Their accurate content
  now lives in [`product/APP_FLOW.md`](product/APP_FLOW.md) (*Muscle naming mode*, *Backup
  Center*, *Startup snapshot*). The last commit that contains both files is
  `04816d8d8d6ee576ae3f2738468e29d8078fa293`.

## Unreleased - 2026-10-24

### Python 3.15.1 minimum runtime

- Source, test, CI, analysis and executable-build configuration now target Python
  3.15.1 or newer. Windows launcher/build guidance points to the matching release
  and rejects virtual environments created below that floor.
- Existing dependency pins remain unchanged after fresh Windows x64 installations
  and `pip check` passed under the official standard CPython 3.15.1 runtime.
- Added dependency consistency checks to the existing Linux core-test, Windows
  worktree-test and Windows packaged-build environments. The Pyright baseline
  retains zero diagnostics. Full acceptance and the separate no-Python Windows
  Sandbox merge requirement are tracked in the
  [execution record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/python315_migration/EXECUTION.md).

## Unreleased - August 2026

### User-visible

- **Rep-range scoring no longer has gaps.** The Rep Range Factor keys off the
  *average* of your min and max reps, and its old bands were disjoint whole-number
  buckets — so an average that landed between them matched nothing and silently
  scored the neutral **100%**. A **30–31** rep range scored 100%, *higher* than
  both a 30-rep range (85%) and a 31-rep range (70%). The bands are now
  continuous: under 6 reps **85%**, 6–20 **100%**, over 20 up to 30 **85%**, over
  30 **70%**. Five previously-unreachable regions move — a **5–6** range and a
  **20–21** range go 100% → 85%, a **30–31** range goes 100% → 70%, anything
  averaging over 100 reps goes 100% → 70%, and a **0–1** range goes 100% → 85%.
  Every rep range that already matched a band keeps its exact factor, so most
  plans see no change at all. Because Effective Sets can fall for an affected
  exercise, weekly **frequency** for its muscles can *decrease* where a session
  no longer reaches the 1.0-effective-set threshold, and the `/fatigue` page's
  Stimulus and SFR figures move with it. A rep range you never set, or one whose
  average is zero or negative, still scores a neutral 100%. Effective Sets remain
  informational: nothing is blocked or auto-adjusted (ADR-009).

- **A muscle worked in two roles now counts both.** When one exercise names the
  same muscle in more than one of its Primary/Secondary/Tertiary slots, Effective
  Sets credited only the *lower* role and silently dropped the higher one — so
  `Dumbbell Wrist Curl` (Forearms primary **and** secondary) showed **3.0**
  Effective against **4.5** Raw for the same three sets. **38 of the 1,897
  exercises in the shipped catalog** are affected, `Barbell Pronated Pendlay Row`
  and `Kettlebell Farmers Carry` among them. Those roles are now summed, so
  Effective matches Raw for them on `/weekly_summary` and `/session_summary`
  (primary + secondary = 150%). Weekly **frequency** can also increment for such
  a muscle, because a session that previously fell short of the 1.0-effective-set
  threshold may now clear it — *this change* can only move it up. (The rep-range
  entry above ships in the same release and can move frequency **down** for a
  different reason; the two are independent.) **Direct Only
  mode is unchanged** (primary only, at 100%), and exercises whose three muscle
  slots are all different are **completely unaffected**. Effective Sets remain
  informational: nothing is blocked or auto-adjusted (ADR-009).

- **The Fatigue body map no longer repeats its shoulder caveat.** The panel
  stated the merged-region caveat twice: a complete version above the figures,
  where it has to reach the reader before the gray region it explains, and an
  abbreviated copy at the foot of the panel that named only the shoulders and
  silently omitted the upper-back/Middle-Traps half. The trailing copy is gone
  and the complete one is unchanged; a mapping test now pins that both delt
  regions resolve to Middle-Shoulder (#351).
- **Fatigue body heatmap.** `/fatigue` now has an accessible, collapsible
  MuscleMap panel driven by the existing planned/logged channel, period selector
  and four fatigue bands; unranked muscles remain visible and neutral (#339).
- **Routine changes clear transient superset selection.** Choosing a completed
  routine/day no longer leaves the action bar describing rows selected under the
  previous target; Clear Filters still preserves the selection (#346).
- **Faster deterministic page readiness.** Volume Splitter and Body Composition
  tests now wait on their real initial-history lifecycle rather than a global
  network-idle tail, without changing user-visible rendered state (#347, #350).
- **An exercise used in one routine can now be added to another.** Picking a
  routine day rebuilt the Add-Exercise dropdown from
  `GET /get_routine_exercises/<routine>`, which returned that routine's exercises
  plus the ones no routine used — so anything already assigned to a *different*
  routine silently disappeared and became unselectable. The endpoint now always
  returns the complete exercise catalog, sorted and distinct.
  **No migration is required**: the response shape is unchanged
  (`{"ok": true, "data": ["Exercise A", …]}`), only its contents are now complete.
  The dropdown is an *add* control, so it never described the current routine's
  contents in the first place — the plan table does that.
- **Weekly summary: an `Unassigned` volume bucket.** Sets whose routine is blank
  no longer vanish from the weekly view — they coalesce into one synthetic
  `Unassigned` session, matching what the session summary already did. Such rows
  come from restored backups, legacy data, or direct edits (#256).
- **Accessible table field separators.** Separator borders in data tables now meet
  the contrast floor in both themes, with a CI guard so the value cannot silently
  regress (#290).
- **Modal keyboard behavior on Workout Plan and Workout Log.** Escape now reliably
  closes the dialogs and Tab/Shift+Tab wrap within them. Root cause was Bootstrap's
  bounce-back focus trap failing when a dialog's last control was also the
  document's last focusable element — not a Bootstrap version regression (#284).
### Build, assets, and packaging

- All runtime fonts and JavaScript libraries are served locally, restoring
  offline drag/superset controls, progression date picking, tooltips and Inter
  typography while removing every runtime CDN dependency (#341).
- Long-lived static caching is now keyed on the running app version, so a deploy
  cannot serve stale CSS/JS; 404s are no longer long-cached (#262, #266).
- SQLite `-shm`/`-wal` sidecars are gitignored (#285).

### CI and quality gates

- Console errors and page errors now fail the Playwright tests that provoke
  them. `e2e/console-guard.ts` replaces a substring suppressor that silently
  swallowed genuine null-dereference crashes and was opt-in per describe, so a
  block that never opted in had no console oracle at all. A block that
  legitimately provokes an error must declare that exact error: allowlist
  patterns are required to be anchored, `m`-flag-free and wildcard-free, checked
  at setup rather than left to convention (#362).
- The six Linux fatigue visual baselines left stale by the heatmap were
  regenerated together with their six win32 twins, so both platforms are current
  ahead of the first scheduled deep-gate run (#351).
- A consult test hard-coded a checkout directory name as its "escapes the repo
  root" case, so it failed **only** in the canonical `Hypertrophy-Toolbox-v3-main`
  checkout — where `..` and back in resolves to the repository root — and passed
  in every worktree and on CI. No gate could see it. The path is now derived from
  the checkout (#354, #357).
- The Volume Splitter readiness oracle was strengthened so it can no longer pass
  against a page that has not finished its initial history load (#355).
- The required frontend-build job now deletes, rebuilds and byte-diffs both
  `bootstrap.custom.min.css` and its source map, preventing committed SCSS/CSS
  drift (#335).
- Eleven false-green test escape hatches were closed across seven pytest modules
  (#334, merged). An overlapping weaker PR, #337, was closed unmerged because #334
  subsumed it.
- The profile-estimator Pyright baseline shrank without changing runtime
  expressions, and nine accessibility assertions that could not fail were
  repaired without adding test nodes (#336, #342).
- `E2E Erase Flow` promoted to a required check (#248).
- `Test Inventory Drift` flipped to blocking, returning a real exit code, and its
  stale `(non-required)` suffix dropped (#267). Adding it to branch protection is a
  separate API-side change and shipped in no PR; see `ai_workflow/QUALITY_GATE.md`
  for the current required-context list and how to re-derive it.
- Playwright bumped to 1.61.0 across both ecosystems with a lockstep guard (#283).
- Visual baseline generation made deterministic (#286), and the Linux baseline set
  regenerated and owner-accepted after eye review (#281).
- The `css_audit` known-live control now hashes an LF-normalized digest, so it runs
  on Windows and Linux from the same commit (#293).

### Documentation and workflow

- The fatigue threshold guardrails now name the modules where the constants are
  actually defined — `utils/_fatigue/per_muscle.py` and `utils/_fatigue/core.py`
  — instead of the `utils/fatigue.py` re-export facade, which a literal reading
  could satisfy while editing the real values. The one guardrail that lives in
  code, printed by the Stage-4 observer at the moment it reports tuning is
  eligible, was corrected with them (#359).
- An executable runbook for validating the first scheduled deep-gate run,
  including why `--event=schedule` is not optional and why a green `visual-linux`
  proves nothing if the run was in generate mode (#360).
- `AGENTS.md`, Codex's repository entry point, added to the committed
  agent-workflow contract surface; a known-red retired in June dropped from the
  test-strategist charter (#361).
- The quality gate now routes `scripts/**` and names its blocking gates (#356),
  and the canonical council plan path is pinned so the workflow docs agree on it
  (#358).
- Fatigue Phase-2 Stage 4 closed as no real-use evidence/no threshold change;
  Learned Calibration 2D-D remains parked and the observer machinery was kept
  for a possible evidence-backed restart (#338).
- Added the canonical App Flow, Backend Schema and Design Brief product-reference
  suite, then corrected it for local-first assets and the Fatigue heatmap
  (#340, #343, #345).
- Either CLI can now request one bounded, read-only cross-model consult through
  a schema-validated protocol; Gate 2 was ratified after merge. The heavier
  orchestration mechanism remains unimplemented (#344, #348).
- v23 adversarial audit of the leftovers queue published, along with the
  cross-model orchestration draft (#278).
- Theme-dark P3 audit emitted its ceiling, assessed 19 tools, and **terminated the
  arc at `a0`** (#280); the three status documents record that termination (#282).
- Remaining UI/debug scaffolding deleted — debug counter, verbose logs, a
  zero-caller helper, and duplicated debug wrappers (#291).
- The retired `.claude/SHARED_PLAN.md` tier system removed from every active
  workflow document, and the `senior-developer` skill allowlist unblocked so
  `/verify-and-polish` can reach its documented final step (#292).

## Unreleased - July 29, 2026

### Python 3.14.6 minimum runtime

- Source runs, tests, CI, Pyright analysis, and Windows executable builds now
  share a Python 3.14 baseline, with 3.14.6 as the patch-level minimum.
- `.python-version` is the exact CI/environment-manager pin. `START.bat`,
  `build_exe.bat`, `app.py`, and `app_launcher.py` reject older interpreters;
  retained `venv` environments must also meet the minimum.
- All pinned runtime and build dependencies resolve on CPython 3.14.6.
  PyInstaller was pinned to 6.21.0 for this change, which supports Python 3.14.
  (The pin has moved since; `requirements-build.txt` is the current one.)
- Pyright excludes generated output and both virtual-environment roots, and its
  committed allowlist is regenerated under the Python 3.14 analysis target.

## Unreleased - July 26, 2026

### Packaging, runtime data location, and catalog updates (root-cleanup Packets A0–B3)

Shipped via PRs #166–#175. No calculation, API response shape, or exercise
catalog content changed.

**Fresh installs**

- The distribution now ships an immutable exercise catalog, `data/catalog.seed.db`. The first launch copies it to the runtime database and never overwrites an existing one. Previously a build from a clean checkout shipped **zero** exercises, because the only catalog source was the builder's own working copy.
- Packaging is allowlist-based: exactly `catalog.seed.db` and `free_exercise_db_mapping.csv` from `data/`, and `static/`+`templates/` staged from a `git ls-files` manifest rather than a filesystem walk. Ignored and untracked working-copy content — local backups, personal exports, scratch body-map trees and their nested `.git` — can no longer enter a build. The built tree is verified against a `manifest.sha256` record, and a `windows-latest` gate launches the real executable.

**Existing installs — migration**

- Frozen builds no longer keep mutable data inside their installation directory. The database, automatic backups, and logs now live under a per-user application-data directory (`%LOCALAPPDATA%\HypertrophyToolbox` on Windows), resolved centrally by `utils/runtime_paths.py`.
- **Your existing database migrates automatically, once, on first launch after upgrading.** It is copied read-only, verified, and only then published. The original file is never deleted, moved, or written to, and remains exactly where it was. If migration cannot be verified, the app keeps using the original database and reports recovery steps — it never silently starts from an empty catalog.
- Migration refuses to run while unresolved WAL/journal sidecars exist; close the app cleanly and relaunch. Old log files are not migrated. Existing automatic backups are copied best-effort; a failure there is logged and does not block startup.
- Set `HT_RUNTIME_DIR` to relocate the whole runtime tree in one move — the supported mechanism for portable/USB installs. `DB_FILE` still overrides the database path and wins over everything else.
- Source checkouts and worktrees are unaffected and stay repository-local, deliberately: pointing parallel worktrees at one OS-level SQLite file is the WAL corruption [`scripts/new-worktree.ps1`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f991a76c491105e41cd045444eaa19eae80e83da/scripts/new-worktree.ps1) was designed to prevent.

**Existing installs — catalog updates**

- A newer shipped catalog is now applied to existing databases instead of only new ones. The upgrade is additive and update-only: it inserts exercises you don't have and refreshes only the four columns no application path lets you edit (`movement_pattern`, `movement_subpattern`, `youtube_video_id`, `media_path`).
- It **never** deletes or renames a catalog exercise, and never touches user-owned tables. Your edits to an exercise's muscles, equipment, mechanic, difficulty, grips, or force are preserved, as are user-created exercises and every plan or log row referencing them. A value absent from a newer catalog never erases a populated one.

**Repository hygiene**

- `data/database.db` is no longer tracked. The build environment was pinned (`requirements-build.txt`, `pyinstaller==6.21.0` at the time of this entry) and `build_exe.bat` now invokes the committed spec instead of reconstructing a second configuration. The pin itself is not frozen — read `requirements-build.txt` for the current version; what this entry established is that one exists.

## Unreleased - May 23, 2026

### HTTP endpoint removals (Track B WPB.6)

- Removed five frontend-unreferenced contracts: `GET /get_routine_options`, `GET /get_user_selection`, `GET /get_exercise_details/<id>`, `POST /get_filtered_exercises`, and `GET /get_unique_values/<table>/<column>`. They now return the normal Flask 404 response. No database schema or stored data changed.
- Migration replacements: use `GET /get_generator_options` for the supported starter-plan configuration (there is no exact replacement for the retired legacy routine hierarchy); use `GET /get_workout_plan` for current plan rows and select the desired `id`; use `GET /get_exercise_info/<exercise_name>` for catalogue metadata by name; use `POST /filter_exercises` for exercise filtering. There is no public HTTP replacement for generic table/column unique-value queries—the workout-plan page receives its normalized filter values server-side through `utils.filter_values.fetch_filter_values`. The distinct internal `ExerciseManager.fetch_unique_values(table, column)` contract remains supported.
- Removed the endpoint-only `fetch_registered_unique_values()` utility and its characterization tests. The approved test removals reduce pytest collection from **1714 to 1694** (20 tests) and Playwright inventory from **505 to 504** (one API-integration test). Canonical normalization and response-envelope checks were retained against the surviving helpers/endpoints.

### Workout plan/log validation contract (Track B WPB.2)

- Plan adds, plan edits, plan-to-log imports, and scored-log edits now share canonical server-side bounds: weight is **0–1000 kg inclusive**, RIR is **0–10 inclusive**, and minimum reps cannot exceed maximum reps. Invalid writes return the existing `VALIDATION_ERROR` response envelope with HTTP 400; scored-log fields remain nullable. Imports validate every source row before writing, so invalid legacy plans cannot be partially imported.
- Migration note: clients that previously persisted weight above 1000 kg, RIR outside 0–10, or inverted rep ranges through update endpoints must correct those values before retrying. No schema or successful-response shape changed.

### Docs — CI/CD Plan Archived

- Moved the completed CI/CD Improvement Plan and its per-phase council docs (Phases 0–5, shipped via PRs #40–#51) into [archive/ci_cd/](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/tree/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/archive/ci_cd) (`CI_CD_IMPROVEMENT_PLAN.md` + the Phase 1 and 3 plans, [Phase 4.2](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/ci_cd/phase4_2/PLANNING.md) and [Phase 5](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/ci_cd/phase5/PLANNING.md)). The live CI artifact `docs/ci_cd_phase3/pyright-baseline.json` stays in the active tree — it is referenced by a hardcoded path in `.github/workflows/ci.yml` and `scripts/pyright_baseline_diff.py`. Repointed all references in `ci.yml`, `deep-gate.yml`, `docs/README.md`, and `docs/LEFTOVERS_BY_PRIORITY.md`. Deleted the obsolete `docs/archive/PUPPETEER_TEST_FINDINGS.md` (Puppeteer was replaced by Playwright).
- Archived the completed Body Composition Issue #21 tracker → [`archive/body_composition/development_issues.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/archive/body_composition/development_issues.md) (spec-of-record: Navy/BMI formulas, ACE & Jackson-Pollock reference tables, schema, citations). Deleted the spent `docs/body_composition/OPUS_START_PROMPT.md` kickoff prompt. Repointed references in `MASTER_HANDOVER.md`, `ai_workflow/INDEX.md`, `LEFTOVERS_BY_PRIORITY.md`, `user_profile/development_issues.md`, and this changelog.
- Archived two completed one-off audits: `VOLUME_TAXONOMY_AUDIT.md` (Phase 0 live-DB audit, decisions already shipped) → `docs/archive/`, and `workout_cool_integration/checkpoint3_coverage.md` (pre-curation mapper-coverage baseline) → [`archive/workout_cool_integration/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/workout_cool_integration/checkpoint3_coverage.md). Repointed the `ai_workflow/INDEX.md` + `README.md` links. The `user_profile/` and `fatigue_meter/` folders were deliberately left active — they still have parked-open tails (Learned Calibration 2D-D blocked; Fatigue Stage 4 calibration window open).

### Navbar E2E Known-Red Fix

- Fixed issue #8's `nav-dropdown.spec.ts` dark-mode toggle actionability red at the 1440px desktop breakpoint. The navbar now hides decorative utility chrome in the cramped desktop band so the dark-mode toggle remains in-viewport, and the spec uses a real Playwright click again.
- Promoted `e2e/nav-dropdown.spec.ts` into the required functional E2E shard list. Verification: `npx playwright test e2e/nav-dropdown.spec.ts --project=chromium --reporter=line` → 7 passed.

### Fatigue Meter — Phase 2 Stage 2 (Path 1)

- New dedicated `/fatigue` page with **per-muscle local-fatigue accumulator**, **two Stimulus-to-Fatigue Ratio cards** (planned + logged), and a **period selector** (`this session` / `this week` / `last 4 weeks`). Implements the locked Path 1 scope from PR #33 — additive only, no schema change, no `/api/fatigue/*`, no edits to Phase-1 fatigue math, calibration scenarios, or volume modules.
- **Per-muscle math** (`utils/fatigue.py`): each exercise contributes to its primary / secondary / tertiary muscle buckets weighted by the standard `MUSCLE_CONTRIBUTION_WEIGHTS` ladder (1.0 / 0.5 / 0.25, mirrored from `utils/effective_sets.py` but kept local so the math layer stays pure). Raw set count per D2.4 — CountingMode-invariant. New symbols: `canonicalize_muscle_for_fatigue`, `MUSCLE_VOLUME_LANDMARKS` (BRAINSTORM §5 verbatim — 12 muscles), `classify_muscle_fatigue`, `muscle_percent_of_mrv`, `aggregate_muscles_for_session`, `aggregate_logged_muscles`, `summarize_muscle_bars`, `normalize_period`, `compute_period_window`, `filter_rows_by_date_window`, `adapt_logged_row`, `compute_sfr`.
- **Unassigned-bucket invariant** (load-bearing): the Stage 1 sentinel `"Unassigned"` stays its own bar in the fatigue page and is **never** folded into Abdominals, even though `volume_taxonomy.COARSE_TO_BASIC` routes it that way for the volume-rollup invariant. Guarded by an explicit `TestUnassignedIsItsOwnBucket` unit class and a route-level `TestFatigueUnassignedInvariantThroughRoute` integration test.
- **Six muscles missing from §5** (Front-Shoulder, Rear-Shoulder, Lower Back, Hip-Adductors, Middle-Traps, Neck) + the `Unassigned` sentinel render at the bottom with neutral styling and "—" for the % column. **Phase-3 follow-up**: add owner-vetted MEV / MAV / MRV defaults for these six labels (deferred from Stage 2 by owner decision; do not invent thresholds without a fresh override).
- **Data layer** (`utils/fatigue_data.py`): `load_planned_exercises_with_muscles()` + `load_logged_exercises_with_muscles(start, end)` re-query `user_selection` and `workout_log` (D2.9 / D13 — don't reuse aggregated rows; SQL date filter matches the `utils/session_summary.py` `DATE(wl.created_at)` convention). `build_fatigue_page_context(period)` assembles the full template context including merged `muscle_rows` for the dual planned/logged bar partial.
- **UI** (server-rendered, no new JS module): `routes/fatigue.py` blueprint, `templates/fatigue.html`, `templates/_fatigue_muscle_bar.html` (dual sub-bars sorted by % MRV descending), two `.fatigue-sfr-card` cards reusing the existing `.fatigue-{band}` color tokens, period `<select>` with `onchange="this.form.submit()"` + `<noscript>` fallback. Bar SCSS extended in `scss/_fatigue.scss` (no new route bundle — the frontend 17-bundle cap is preserved). Nav: new `nav-fatigue` link inside the Analyze dropdown after `nav-session-summary`. Badge: existing `_fatigue_badge.html` partial gains a "View per-muscle breakdown →" link in a new grid row (consequence: 12 weekly+session visual baselines re-baseline once, matching the PR #28 pattern).
- **Tests**: +91 (1351 → 1442). 79 unit tests in `tests/test_fatigue.py` (per-muscle math, logged-side, period windows, threshold classification, % MRV sort, SFR sentinel, Unassigned invariant, MUSCLE_CONTRIBUTION_WEIGHTS mirror); 12 integration tests in `tests/test_fatigue_routes.py` (route 200 on empty DB, period round-trip + invalid fallback, populated bars, unranked muscles render `—`, SFR cards present + numeric/sentinel, context shape stable, Unassigned-via-route invariant). New `e2e/fatigue.spec.ts` (8 specs, ~7.7s Chromium) covers page load, both SFR cards, period-selector toggle, invalid-period fallback, empty-state, dark-mode parity, 375px viewport, navigation.

### §4.6 Visual Baseline Thumbnails — Locked via `toHaveScreenshot()`

- `e2e/visual-baseline-thumbnails.spec.ts` converted from inspection-only PNGs (saved to `e2e/artifacts/visual-baseline/`) to committed `toHaveScreenshot()` baselines under `e2e/__screenshots__/visual-baseline-thumbnails.spec.ts-snapshots/`. 18 PNGs cover the full §4.6 matrix (`/workout_plan` desktop / tablet / mobile × light / dark × simple / advanced = 12 + `/workout_log` desktop / tablet / mobile × light / dark = 6). Tolerance set at `maxDiffPixelRatio: 0.01` to absorb minor sub-pixel jitter without masking real regressions.
- Verification: snapshot+migrate the seed via `e2e/scripts/prepare_visual_db.py --output artifacts/visual/database.visual-thumbnails.db`, apply `data/free_exercise_db_mapping.csv` (108 rows), run `scripts/seed_visual_baseline.py` (6 plan rows, 4 with `media_path`), then `DB_FILE=artifacts/visual/database.visual-thumbnails.db npx playwright test e2e/visual-baseline-thumbnails.spec.ts --project=chromium --reporter=line` → **18 passed in 14.3s**. Closes `LEFTOVERS_BY_PRIORITY.md` row #13.

### KI-001 — Filter Cache Removed as Dormant Code

- Triage of the long-standing KI-001 "filter cache TTL-only invalidation" risk found the module was dormant: zero `from utils.filter_cache` imports in `routes/`, `utils/`, or `app.py`; `get_cached_unique_values()` only called by `warm_cache()`, which itself was never wired into startup; the route that *would* consume it (`routes/filters.py::get_unique_values`) hit `DatabaseHandler` directly.
- Resolved by deletion. `utils/filter_cache.py` and `tests/test_filter_cache.py` removed. The latent SQLi exposure on `f"SELECT DISTINCT {column} FROM {table}"` (line 85) goes away with the module. Mentions purged from `CLAUDE.md §5`, `routes/CLAUDE.md`, `utils/CLAUDE.md`, `.claude/rules/routes.md`, `.claude/agents/code-reviewer.md`, `.claude/agents/architecture-reviewer.md`, and `docs/UI_SCENARIOS_GAP_ANALYSIS.md` (KI-001 row flipped to ✅ Resolved).

### Profile Page — Body Composition Display Hooks (Issues #17 + #18)

- Added a "Body fat: X% · {ACE band}" line and a "Lean mass: Y kg" sub-line on the Profile insights card. Both read the most recent `body_composition_snapshots` row (Navy BFP when present, else BMI) and only render when a snapshot exists. Display-only — never alters estimator output. Local commit `de3e4d0`.

### Profile Coverage Bodymap — workout-cool Art (§3.6)

- Switched the Profile coverage card from `react-body-highlighter` to the vendored workout-cool SVG art. New `loadWorkoutCoolBodymapSvg()` + `annotateWorkoutCoolBodymapPolygons()` + `CANONICAL_SIMPLE_TO_COVERAGE_MUSCLES` table in `static/js/modules/bodymap-svg.js`; `muscle-selector.js` owns its react-body-highlighter loader/mapping locally for the Plan page's Advanced view. Local commit `18ad223`.
- Multi-muscle BACK regions (workout-cool ships `lats,upper-back,lowerback`) now carry both `data-bodymap-muscle` (representative singular) and `data-bodymap-muscles` (plural, comma-joined). `aggregateCoverageForRegion()` returns the worst coverage state across the set so the polygon fill reflects the least-confident muscle. Locked by `tests/test_profile_estimator.py::test_workout_cool_*` and `e2e/user-profile.spec.ts` (§3.6 case).

### Navbar — Hover Dropdowns + Icon Polish

- Desktop pointer-hover users now open Bootstrap dropdowns on `mouseenter` / `focusin`. Gated on `(hover: hover) and (pointer: fine) and (min-width: 992px)` so touch and mobile remain click-to-open. Keyboard handling (ArrowDown / Enter / Space / Escape) routes through the same open/close timers. Local commit `ef475cc`.
- Added saturated brand-color accents (violet / teal / amber) and a hover/focus pop-and-rotate keyframe to the static nav icons (`#nav-user-profile`, `#nav-body-composition`, `#nav-backup`). Dark-theme overrides and `prefers-reduced-motion` opt-out included. Swapped the Profile icon from `fa-user-circle` to `fa-user-alt`. Local commit `89561df`.

### workout.cool §5 — Curated YouTube IDs (Second Batch + Curation Closed)

- `data/youtube_curated_top_n.csv` expanded from 36 to **56 curated rows + header** with 20 owner-vetted additions; `scripts/apply_youtube_curated.py` re-applied so matching `exercises.youtube_video_id` cells are populated. Commit `ff244aa`.
- Curation closed by diminishing returns. Usage triage against `user_selection` + `workout_log` showed all remaining ~1,841 uncurated catalogue rows sit at 0–1 combined uses except `Barbell Close Grip Bench Press` at 2 uses; the 56-row set already covers every common/core lift with meaningful usage signal. Further expansion would require fabricating unvalidated IDs, which is worse UX than the search fallback. The designed hybrid behavior (curate top-N, search-fallback the long tail) stands. Closes `LEFTOVERS_BY_PRIORITY.md` row #12.

### Visual + Hardening

- Added Body Composition page baselines to `e2e/visual.spec.ts` (6 PNGs: desktop / tablet / mobile × light / dark). The visual-DB seed script now applies `add_body_composition_snapshots_table()` so the page renders without 500ing under the harness. Local commit `40d7dd2`.
- New `e2e/ui-hardening.spec.ts` (12 tests) locks medium-risk smoke contracts: toast stacking (single `#liveToast`, last-message-wins, stale `bg-*` cleared), form-state persistence (reload resets, routine cascade preserves, visibility-change preserves), modal keyboard/focus (open with `aria-modal=true`, `aria-labelledby` resolves, focus moves inside on shown, first Tab stays inside, close removes show + backdrop + `body.modal-open`). `docs/UI_SCENARIOS_GAP_ANALYSIS.md` gains a §0 Known Issues table (KI-001..KI-008). Local commit `0ae5b39`.

## Unreleased - May 22, 2026

### workout.cool §5 — Curated YouTube IDs (First Batch)

- `data/youtube_curated_top_n.csv` populated from header-only to **36 curated rows + header**; `scripts/apply_youtube_curated.py` applied so matching `exercises.youtube_video_id` cells are populated. Matched rows now open the embedded iframe; everything else still uses the YouTube search fallback (designed hybrid behavior). Commit `cf21191`.

## Unreleased - May 21, 2026

### Body Composition Issue #21 Hardening (PR #32)

- `captured_at` ISO format validation added to the snapshot create endpoint with two new pytest cases (one accept, one reject).
- New Playwright JS↔Python numeric parity case in `e2e/body-composition.spec.ts` walks the four formulas (`compute_navy` male + female, `compute_bmi` adult M / F) end-to-end against the JS mirror and asserts byte-identical rounded outputs.
- pytest baseline: 1374 passed (~2m 53s) on `main` post-merge.

### Response Contract Migration

- `/api/pattern_coverage` and the `routes/workout_plan.py` replace-exercise fallback branches (`no_candidates`, `selection_failed`, `duplicate`) now use `success_response()` / `error_response()`. The "no result" cases keep HTTP 200 by passing `status_code=200` to `error_response()` — they're user-facing "couldn't be processed" outcomes that pytest and the JS swap handler treat as 200 + `ok:false`. Commit `cbf745a`. The [`CLAUDE_MD_AUDIT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/CLAUDE_MD_AUDIT.md) §2 exception list is now empty.

## Unreleased - May 20, 2026

### Body Composition Issue #21 (PR #31)

- New `/body_composition` page (standalone tab between Profile and Distribute) with tape-measurement inputs, U.S. Navy + BMI methods, ACE band tick + Jackson & Pollock comparison, trend SVG, and snapshot history table with per-row delete.
- New blueprint `routes/body_composition.py` (`GET /body_composition`, `POST/GET /api/body_composition/snapshot[s]`, `DELETE /api/body_composition/snapshots/<id>`); all four endpoints use the standard `success_response()` / `error_response()` envelopes.
- New pure-math module `utils/body_fat.py` with the four formulas (`compute_navy`, `compute_bmi`, `ace_category`, `jackson_pollock_ideal`) carrying the "must match JS mirror" comment from Issue #17. New JS mirror in `static/js/modules/body-composition.js`.
- New migration `add_body_composition_snapshots_table()` (14 columns; 6 NOT NULL; descending captured_at index) registered in the startup sequence and in `tests/conftest.py`.
- New tests: `tests/test_body_fat.py` (42 cases), `tests/test_body_composition_routes.py` (18 cases), `tests/test_db_migration.py` (7 cases), `e2e/body-composition.spec.ts` (4 Chromium specs).
- Source of truth: [`archive/body_composition/development_issues.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/archive/body_composition/development_issues.md) (Issue #21, now Resolved).

### Fatigue Badge Polish (PR #28)

- Presentation-only restructure of `templates/_fatigue_badge.html` (drops `.card`/`.card-body`, switches to a `<section>` grid; eyebrow + info-icon header row, score + band readout row, period label right column on desktop / stacked on mobile). Rewrites `scss/_fatigue.scss` for a translucent surface harmonized with `.summary-frame` glass; score 2.1rem/700 tabular-nums; band pill chip; dashed-outline empty-state pill. Refreshes 12 visual snapshots. No `utils/fatigue.py`, no thresholds, no APIs, no calibration changes.

### Fatigue Stage 4 Close (Docs Only)

- Owner-approved felt-label calibration review walked PLANNING.md §4.1 → §4.3 to a no-change decision. 4 of 5 anchors agreed with computed bands; the lone disagreement on the `hard_4d` synthetic generator scenario only is treated as scenario under-shoot (Hypothesis B), not threshold drift. `utils/fatigue.py` thresholds remain the §24.B defaults. STAGE4_PARKED_HANDOFF.md is superseded; authoritative status lives in `docs/fatigue_meter/calibration-notes.md`. Phase 2 entry remains a separate owner decision.

## Unreleased - May 18, 2026

### workout.cool §4.6 + Post-§4 Housekeeping (PR #22 + PR #23)

- `e2e/visual-baseline-thumbnails.spec.ts` (18 tests) + `scripts/seed_visual_baseline.py` cover the §4.6 matrix: `/workout_plan` desktop / tablet / mobile × light / dark × simple / advanced (12) + `/workout_log` desktop / tablet / mobile × light / dark (6). Behavioural assertions only — screenshot PNGs are inspection artifacts, not committed pixel baselines.
- Nav-dropdown e2e off-viewport dark-mode-toggle stabilization, dependency pin bumps (Flask 3.1.1→3.1.3, pandas 2.2.3→3.0.3, click 8.1.7→8.3.3, Playwright 1.58.1→1.60.0, sass 1.69→1.94, TypeScript 5.3→5.9, node engine ≥18, XlsxWriter removed).

## Unreleased - May 15, 2026

### workout.cool §4 — free-exercise-db Exercise Thumbnails (PR #20)

- Vendored `static/vendor/free-exercise-db/` (873 `0.jpg` images, `exercises.json`, LICENSE, NOTICE.md, VERSION).
- New mapping pipeline (`scripts/map_free_exercise_db.py`, `scripts/curate_free_exercise_db_mapping.py`, `data/free_exercise_db_mapping.csv` — 1784 auto / 98 confirmed / 10 manual / 5 rejected = 113 reviewed). Apply via `scripts/apply_free_exercise_db_mapping.py`.
- Surfaces `media_path` in `/get_workout_plan` and `/get_workout_logs` JSON. `static/js/modules/exercise-helpers.js` adds `escapeHtml()` + `resolveExerciseMediaSrc()`. Workout-log template uses a new `safe_media_path` Jinja filter for server-side defense in depth.
- Renders 32×32 rounded thumbnails on `/workout_plan` (JS row renderer) and `/workout_log` (server-rendered). `static/css/components.css` adds `.exercise-cell .exercise-thumbnail`.

## Unreleased - May 11, 2026

### AI Workflow Refit

- Completed the local second-brain T3.1 closeout: lightweight ADR format in `docs/DECISIONS.md`, documentation retention rules in `docs/ai_workflow/DOC_RETENTION.md`, and refreshed workflow/doc indexes.
- Marked `.claude/SHARED_PLAN.md` as local audit history in `.gitignore`; active workflow truth is now `docs/MASTER_HANDOVER.md` plus `docs/ai_workflow/INDEX.md`.

### workout.cool Integration §5 — Exercise Reference Video Modal

- Added nullable `youtube_video_id TEXT` support for `exercises`, route contracts for `/get_workout_plan` and `/get_workout_logs`, and a strict header-only curated CSV/apply script path for future manual video IDs.
- Added a shared Bootstrap reference-video modal and per-row play buttons on `/workout_plan` and `/workout_log`. NULL or malformed IDs open a YouTube search fallback; valid IDs use official `https://www.youtube.com/embed/<id>` embeds and clear the iframe on close.
- Content note: curated video IDs are not populated by this ship. Until `data/youtube_curated_top_n.csv` is filled and `scripts/apply_youtube_curated.py` is run, every exercise uses the search fallback. See [`workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md).
- Verification: `tests/test_youtube_video_id.py` 40/40 passed; Chromium Playwright `e2e/workout-plan.spec.ts` + `e2e/workout-log.spec.ts` 52/52 passed.

## Unreleased - May 2, 2026

### Muscle Selector — First-Party Advanced Body Map

- Replaced the workout-plan Advanced-mode SVG source with original first-party body maps under `static/bodymaps/hypertrophy-advanced/`. Simple-mode (workout.cool) art is unchanged.
- Advanced map regions now target sub-muscles directly via `data-canonical-muscles`, so clicking the SVG can select one child such as `upper-chest`, `rhomboids`, or `erector-spinae` without selecting the whole parent group.
- Updated selector hover matching so parent legend rows highlight all covered child regions in the first-party advanced SVGs.
- `static/vendor/react-body-highlighter/` is **retained** — `static/js/modules/bodymap-svg.js` still uses it for the `/user_profile` coverage bodymap. Swapping that surface to first-party art is deferred to a future PR.

### Fatigue Meter Phase 1 — Server-Rendered Projected-Fatigue Badge

- Added a single-score fatigue badge to `/weekly_summary` and `/session_summary`. Computed server-side and rendered as a Bootstrap-card partial (`templates/_fatigue_badge.html`), it surfaces one of four bands — `light`, `moderate`, `heavy`, `very_heavy` — for the planned program.
- New pure-math module `utils/fatigue.py` (stdlib-only, no DB) implements the §24.B model: movement-pattern weights, rep-range and load-bucket multipliers, RIR multipliers, per-set / session / weekly aggregation, and threshold classification. Backed by 55 tests in `tests/test_fatigue.py`.
- New DB shim `utils/fatigue_data.py` runs the badge's read — a fresh `SELECT us.routine, us.sets, us.min_rep_range, us.max_rep_range, us.rir, e.movement_pattern FROM user_selection us LEFT JOIN exercises e …` — per the locked D13 override (do not reuse already-aggregated summary rows).
- Counting Mode invariant — fatigue uses raw set count unconditionally and ignores `?counting_mode=raw|effective` (locked D3 override). `/session_summary` returns byte-identical fatigue HTML under both modes.
- New SCSS partial `scss/_fatigue.scss` provides one accent color per band, dark-mode parity, and a 576px mobile breakpoint. Wired via a single `@import "fatigue";` in `scss/custom-bootstrap.scss`.
- Source for everything that landed: `docs/fatigue_meter/PLANNING.md` (Stage 0 → Stage 2 Chapter 1.6) and the locked decisions in `docs/fatigue_meter/BRAINSTORM.md §13` and §24.A–E.

### Validation

- pytest: 1160 passed (~2m 25s, 2026-05-03) on `feat/fatigue-meter-phase-1-rebased` — 1080 origin/main baseline + 80 new (55 in `tests/test_fatigue.py` covering per-set math, aggregation, threshold classification at band boundaries, and the §24.B worked example "6 exercises × 3 sets at RIR 2, 8–12 reps, mostly compound" → ≈ 32 ± 1; remainder from `tests/test_priority0_filters.py` extensions and rebased prerequisites). Lower than the 1345 figure produced from the original feat-branch tree because origin/main does not carry workout-cool §3+§4+§5 or body composition.
- Playwright (Chromium full suite, 2026-05-03 from clean DB, post-drop of `a0a0a18`): **408 passed, 2 failed in 10.6m**. The single repeatable red is `nav-dropdown.spec.ts:117 dark mode toggle still works after navbar restructure` — a pre-existing failure on `origin/main` itself, unrelated to the fatigue meter (the dark-mode toggle bounding box renders off-viewport at 1440 width; this is what the dropped commit had been masking via `dispatchEvent('click')`). The second failure (`program-backup.spec.ts:79 can create a backup from the dedicated page`) is a DB-state-pollution flake from sequential full-suite execution — passes in isolation from a clean DB. **Effective post-drop state: 409 / 1.** The 12 weekly+session-summary visual snapshots (mobile + tablet + desktop, light + dark) were refreshed in a separate `test(fatigue §1.4)` commit; all other visual baselines remain at origin/main's authoritative copies. See `docs/fatigue_meter/PLANNING.md §2.7` post-drop addendum.
- Copy verified prescriptive-language-free across rendered badge HTML on `/weekly_summary`, `/session_summary`, and the `?counting_mode=raw|effective` variants. Whole-word scan for `should | must | reduce | deload | too | MRV | MEV` returned zero matches.

### Non-Goals (intentionally not in Phase 1)

- No `/fatigue` page, no `/api/fatigue/*` endpoints — server-rendered badge only.
- No DB schema changes — the first schema change in this feature is reserved for Phase 3 (user-calibrated thresholds).
- No prescriptive guidance, no auto-adjusted plans, no blocked actions. Per `BRAINSTORM.md §1`, the badge is descriptive only and never gates a user action.
- No per-muscle / Local-vs-Systemic-vs-Joint channels — deferred to Phase 2.

### Migration Notes

- Pre-flight backup recorded as `/api/backups` row id 5 (`pre-fatigue-meter-2026-05-01`). This is the rollback floor; do not delete until Phase 1 has been live and clean for ≥2 weeks.
- No new Python or JS dependencies. SCSS partial routed through the existing `npm run build:css` pipeline; `static/css/bootstrap.custom.min.css` rebuilt and committed.
- The `feat/fatigue-meter-phase-1` branch was rebased onto `origin/main` via cherry-pick into `feat/fatigue-meter-phase-1-rebased` to lift fatigue commits cleanly onto the post-§3+§4+§5 main without carrying workout-cool §4 image assets or §5 YouTube modal scope. See `docs/fatigue_meter/PLANNING.md §1.5` for the original branch rationale.

## Unreleased - April 24, 2026

### UI / Redesign
- Completed the Calm Glass redesign cleanup and merged the redesigned CSS/runtime surface to `main`.
- Consolidated runtime CSS to 8 global bundles plus 8 route-specific page bundles, including the Backup Center page.
- Removed the legacy CSS sources after the P9/P10 migration and refreshed visual baselines.

### Backup Center
- Hardened the dedicated `/backup` workspace with restore safety, save-current-plan-first flow, inline restore results, skipped-exercise visibility, warning state for zero-restored restores, metadata editing, search, sorting, empty-save warning, and program auto-backup retention support.
- Added Backup Center route/navigation coverage and focused backup E2E coverage.

### Data / Recovery
- Retired the old `SEED_DB_PATH` contract after seed recovery was replaced with quarantine-only recovery plus normal startup initialization.
- Added startup database snapshots under `data/auto_backup/` for local disaster recovery.

### Documentation
- Removed completed execution plans and obsolete redesign/backup handoff artifacts from the active `docs/` surface.
- Refreshed the docs index, CSS ownership map, E2E inventory, Backup Center doc, and live Claude audit snapshot.

## Unreleased - April 11, 2026

### Cleanup
- Closed the spring-cleanup Phase 4 validation path covering `4A`, `4F`, `4G`, `4H`, `4J`, `4K`, `4L`, `4M`, `4N`, and `4O`.
- Landed the 3a-3h cleanup rollup in `12c90ac` and the 4J orphan frontend-module removal in `596acde`.
- Reduced `utils/` Python files from 34 to 27, template files from 15 to 9, `static/js/modules/` files from 24 to 21, and total Python LOC from roughly 27,000 to 25,546.
- Retired the legacy `utils.business_logic` and `utils.data_handler` modules and deleted their dedicated test files after a zero-caller audit.
- Removed the package-level `get_workout_logs` compatibility export from `utils/__init__.py`.
- Updated `app.py` to import `initialize_database` from `utils.db_initializer` directly.

### Bug Fixes
- Fixed plan-only Progression suggestions and current-value prefill before workout-log history exists in `ec748ba`.
- Closed the 4M Weekly/Session summary counter UX follow-up by showing Effective Sets and Raw Sets side-by-side and keeping contribution mode as the only summary-page selector.

### Data
- Regenerated the catalog-only seed database in `0e0ca3b` and verified the seed path hardening against `data/backup/database.db`.

### Validation
- Current pytest baseline: `938 passed, 1 skipped`.
- Full Chromium Playwright's latest recorded full run remains `315 passed`; summary-page Playwright is green at `20 passed`.
- 4M summary follow-up reverified on 2026-04-15 with focused summary pytest (`95 passed`) and summary-page Playwright (`20 passed`).

### Migration Notes
- Stop importing `DataHandler` or `BusinessLogic`; use the concrete live modules that now own those responsibilities instead.
- Stop relying on `from utils import get_workout_logs`; import `get_workout_logs` from `utils.workout_log` directly.
- New code should prefer concrete module imports over package-level re-exports from `utils/__init__.py`.

## v1.5.0 - February 5, 2026

### New Features: Auto Starter Plan Generator Phase 2

#### Double Progression Logic
- Smart progression suggestions based on rep range performance
- When hitting top of rep range (e.g., 12 reps in 8-12 range) → suggests weight increase
- When below minimum (e.g., 6 reps in 8-12 range) → suggests pushing reps back into range
- Detects repeated failures and suggests weight reduction
- Conservative increments for novices (2.5kg) vs experienced lifters (5kg)
- Considers effort (RIR 1-3 or RPE 7-9) before suggesting weight increase

#### Priority Muscle Reallocation
- New `priority_muscles` parameter in plan generator API
- Automatically boosts volume for selected muscle groups
- Adds +1 set to existing accessories targeting priority muscles
- "Clear volume for volume" strategy: reduces non-essential work to make room
- Never removes core movement patterns (squat, hinge, push, pull)
- Available via `/get_generator_options` endpoint

#### Movement Pattern Coverage Analysis
- New `/api/pattern_coverage` endpoint
- Analyzes workout plan for movement pattern balance
- Tracks sets per routine (warns if outside 15-24 range)
- Detects missing core patterns (squat, hinge, horizontal/vertical push/pull)
- Warns about push/pull imbalance (>50% skew)
- Flags excessive isolation-to-compound ratio
- Returns actionable recommendations with severity levels

### API Changes
- `POST /generate_starter_plan`: Added `priority_muscles` parameter
- `GET /get_generator_options`: Added `priority_muscles.available` with all muscle groups
- `GET /api/pattern_coverage`: New endpoint for program analysis
- `POST /get_exercise_suggestions`: Enhanced with double progression logic

### Tests
- Added 25 tests for double progression logic
- Added 15 tests for priority muscle and pattern coverage
- Total test coverage: 294 tests passing

### Documentation
- New [starter-plan implementation tracker](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/PLAN_GENERATOR_IMPLEMENTATION.md) tracking document
- Documents Phase 1 (complete) and Phase 2 features

---

## v1.4.1 - November 10, 2025

### Bug Fixes
- Fixed Columns button dropdown overlap in Workout Plan table
- Fixed Compact/Comfortable density toggle not responding to clicks

### Improvements
- Added Escape key support to close column menu
- Better ARIA labels and keyboard accessibility
- Mobile-responsive menu positioning

---

## v1.4.0 - November 2, 2025

### Dependency Optimization
- Removed jQuery dependency (~85KB saved)
- Removed unused `requests` package
- Set up custom Bootstrap build infrastructure (~50% size reduction when activated)
- Pinned all package versions for reproducible builds

### New
- Native JavaScript table sorting (replaced jQuery DataTables)
- Custom Bootstrap SCSS build system (`npm run build:css`)

---

## v1.3.0 - 2025

### Workout Plan Dropdowns Refresh
- Modern dropdown UI with progressive enhancement
- Full keyboard navigation (Arrow keys, Home/End, Escape, typeahead)
- WCAG 2.2 AA+ accessibility compliance
- Mobile sheet-style dropdowns
- Search functionality for long option lists

---

## v1.2.0 - 2025

### Workout Plan Modernization
- Modern 2025 visual refresh
- CSS custom properties (`--wp-*` tokens)
- Enhanced semantic HTML and ARIA attributes
- Improved form controls and table styling
- Dark mode support
- Reduced motion support

---

## v1.1.0 - 2025

### Navbar Modernization
- Modern 2025 visual refresh with fluid typography
- Sticky header with compact mode on scroll
- Enhanced mobile menu (full-screen overlay, focus trap)
- CSS custom properties (`--nav-*` tokens)
- WCAG 2.2 AA+ accessibility compliance
- Dark mode support

---

## v1.0.0 - 2025

### Welcome Screen Refresh
- Modern 2025 visual design
- Fluid typography with `clamp()`
- CSS custom properties (`--welcome-*` tokens)
- Enhanced accessibility (ARIA labels, keyboard navigation)
- Dark mode and reduced motion support
- Container queries for responsive card layouts
