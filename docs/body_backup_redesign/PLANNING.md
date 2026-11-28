# #736 Step 4 — Body Composition and Backup Center

## Section 0 — Requirements brief

### Owner request and decisions

> Work the steps in order, one PR per step or per group of related screens (Weekly and Session Summary go together). For each step:

> **Step 4**, one pull request per group, in this order: Navigation → Weekly + Session + Fatigue → Progression → Body Composition + Backup → Volume Splitter → Profile → Home.

> For all other questions through D24, I accept the published defaults. This is my Gate 0 reply for steps 3–5. Begin step 3 after #748 merges.

The owner provided these instructions in the [run prompt](../../artifacts/design-736/RUN_PROMPT.md), [Astra handover](../../artifacts/design-736/ASTRA_STEP3_HANDOVER_PROMPT.md) and [November 26 reply](../../artifacts/design-736/DECISIONS_REPLY.md). The November 27 handover delegates Gates 1 and 2 to Astra after the required review and verification. The owner retains final approval and closure of #736. [Decision workflow](../../artifacts/design-736/ASTRA_AUTONOMOUS_PROMPT.md)

| Decision | What appears on these pages |
|---|---|
| D8, K28, K53 | Keep the page titles. Use the ruler for Body Composition and the open folder for Backup where their navigation concepts recur. |
| D13, K47, K52 | Use flat surfaces and indigo controls. Keep all five ACE category colors and the active category in visible text. Use 24 px and weight 600 for the Body result. Keep the trend and category tick. |
| D15, K35 | Use labeled cards below 768 px and tables from 768 px. Use 14 px table data and 12 px headings, with right-aligned tabular numbers. |
| D18, K28–29 | Remove generic kickers and retain meaningful captions, measurement references and recovery warnings. List each factual correction in the PR. |
| K36, K44–46 | Fill Save snapshot and Save Current Program in indigo. Place Backup’s four statistics in one panel. Body deletes in one click. Backup uses secondary Restore and outline danger Delete, followed by the existing inline confirmation. Fill Confirm Restore in indigo and Confirm Delete in danger. |
| K11, K27, K39–41, K47, K51, K55 | Use the opt-in shared frame, one factual empty-state panel and meaningful local feedback. Reuse shipped components, keep the visual hooks, remeasure accessibility findings and remove proven obsolete rules within the existing bundles. |

### Problem and control evidence

Body Composition and Backup Center still use the older frame and control hierarchy. Body’s headline repeats the percent unit. Backup can display values without their headings or omit the only visible message in the exercise preview. A lifter can also select one backup and delete a different backup during a pending detail request.

The merged application control is `39531bb32b9a085417be5967cde2740a00c930fd` from [Progression PR #757](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/757). `feat/736-body-backup` started there from freshly fetched `origin/main`.

| Finding | Evidence |
|---|---|
| Backup can act on the prior selection during loading. | On the isolated control, delayed `GET /api/backups/6` for B left B marked selected and A (`id=5`) in the details. Both inline confirmation launchers opened and named A. Confirm Delete issued exactly one `DELETE /api/backups/5` and received HTTP 200. After reload, B and unrelated IDs 1–4 remained and A was gone. Restore was opened and canceled without a restore request. The sequence is distinct from a save-first refresh. [Control observations](../../artifacts/design-736/step4-body-backup/selection-before-kps3exzo/observations.json) · [Loopback run log](../../artifacts/design-736/step4-body-backup/body-selection-32afa185/capture.log) |
| Backup can lose six headings and three message states. | The preview applies `col--med` to six headings and none of their data cells. The shared CSS hides the headings at a container width up to 992 px or a viewport width up to 1200 px. Legacy card rules also hide unlabeled `colspan="8"` cells for loading, error and an empty exercise preview. [Template](../../templates/backup.html#L206) · [Row rendering](../../static/js/modules/backup-center.js#L508) · [Table rules](../../static/css/layout.css#L1400) |
| Backup’s directions conflate two kinds of backup. | Each application Save creates a manual program snapshot. The legacy Auto filter and count describe existing library rows marked Auto. Raw startup and pre-erase SQLite snapshots live separately and have no in-app restore. Workout Plan’s More menu opens the library at `?intent=browse`; the Save form still directs users to a removed Plan save button. The generated save-first note also says “Automatic snapshot taken before restore” for a user-initiated manual snapshot. [Page copy](../../templates/backup.html#L15) · [Plan entry](../../templates/workout_plan.html#L23) · [Create route](../../routes/program_backup.py#L106) · [Recovery scope](../product/APP_FLOW.md#L766) |
| Body’s amount and caption repeat the percent sign. | The existing browser output already formats the percent in the value, as checked by parity tests. The adjacent caption adds “% body fat”. Keep the numeric format and give the caption a single purpose. [Heading](../../templates/body_composition.html#L102) · [Parity case](../../e2e/body-composition.spec.ts#L159) |
| Both pages still use route-specific geometry and hierarchy. | Body has glass and gradient treatments, a 2rem/700 result, a capped warning and an 1100 px split. Backup has a 28 px shell, four elevated stats, dark route overrides and filled styles on the active filter and Restore as well as Save. Its active-filter class is reassigned on click. These are source observations. [Body styles](../../static/css/pages-body-composition.css) · [Backup styles](../../static/css/pages-backup.css) · [Filter state](../../static/js/modules/backup-center.js#L897) |

The pinned ordinary control has 128 states, each with viewport and full-page captures, a fixed synthetic Backup timestamp and zero measured document overflow. At light scale 6 the populated Backup preview exposed only Routine and Exercise headings at 768 px and all eight at 1440 px, with six rendered exercise rows. Body’s title started 85 px from the viewport edge at 390 and 1440 px. The populated Backup title started 48 px from the edge at 768 px and 56 px at 1440 px. These title coordinates are separate from the target outer panel gutters. [Control states](../../artifacts/design-736/step4-body-backup/ordinary-before-negyr387/complete.json) · [Computed readings](../../artifacts/design-736/step4-body-backup/ordinary-before-negyr387/metrics.json)

At 1440 px in light mode, the interactive axe scan identified two nodes with `color-contrast` findings for Body’s Navy state and four each for populated Backup details and inline Restore. The Body dark Navy and Backup dark detail scans had zero findings. These scans cover the listed interactive states. Reconcile the route-load accessibility register separately. [Interactive readings](../../artifacts/design-736/step4-body-backup/ordinary-before-negyr387/metrics.json)

### Same-content mockup

The [reviewable mockup](mockup.html) has SHA-256 `a523d583158a558a49bd29647f61262b051f0814cd1e0e91b24b0169eeb662a5`. Use Preview settings or open `?route=body&state=female&theme=light` and `?route=backup&state=restore&theme=dark`. Its Inter, Font Awesome and token styles come from the repository. All example records are synthetic and change only in memory.

| Page | Captured states |
|---|---|
| Body Composition | Populated, female, BMI, partial tape, empty, missing profile |
| Backup Center | Populated, restore, delete, save first, restored, partial, warning, refused, legacy Auto, empty plan, empty library, no match, empty preview, loading, error |

The existing prototype report covers 84 normal renders, with each of the 21 states at 390 and 1440 px in both themes. It records 16 and 32 px gutters respectively, a document width equal to the viewport, passed font checks and no recorded errors. The populated examples have three Body snapshots and three Backup exercise rows. The keyboard report records the Body row count starting and ending at three after Save and Delete, and focus returning to the respective Backup launcher after Cancel. Its two runs were 390/light and 1440/dark, each with zero HTTP requests. [Prototype measurements](../../artifacts/design-736/step4-body-backup/mockup-c2c2da7/measurements.json) · [Keyboard receipt](../../artifacts/p736-check-af13b98/prototype-keys.json)

The promoted file was then captured directly in 74 views with matching source hash. The set covers 390, 767, 768, 1359, 1360 and 1440 px in both themes. Use these renders and the pinned ordinary control for the council’s presentation review. [Promoted mockup readings](../../artifacts/design-736/step4-body-backup/promoted-mockup-gAo3pE/metrics.json)

The mockup uses readonly tape examples, precomputed category geometry, a simplified trend, shortened references and an empty history in its missing-profile example. Production accepts decimal entries, links to Profile and loads stored history independently of profile completeness. The application’s full guidance, references, note and editing workflows remain the control for behavior. Prototype-specific focus includes moving to Cancel on ordinary open, returning to the launcher on Cancel, and moving focus after record selection or deletion. Production explicitly focuses Cancel after successful save-first reassertion. Ordinary open and Cancel do not explicitly move focus. [Body route](../../routes/body_composition.py#L38) · [Body template](../../templates/body_composition.html#L26) · [Backup event handlers](../../static/js/modules/backup-center.js#L1003)

### Acceptance criteria

| No. | Given, when and then |
|---|---|
| 1 | Given either route in light or dark at 390, 768 and 1440 px, when it opens at app scale 6, the header and real outer panels share gutters of 16, 24 and 32 px respectively. The header starts 16 px below the navbar on phones and 24 px otherwise. Required glyphs render. Use the six accepted text sizes, weights 400/500/600, flat surfaces and 8/12/999 px radius steps where applicable. |
| 2 | Given populated and empty content, incomplete demographics, long names or an inline Backup confirmation, when opened at app scale 8 at 320, 360 and 390 px, the labels, values, warnings and first and last controls are readable and reachable. Phone controls have 44 × 44 px targets. At both scales the document fits its viewport. Check 767/768 and 1359/1360 separately to establish when representations and gutters change. |
| 3 | Given incomplete demographics and existing snapshots, when Body opens, the warning links to Profile, live results show dashes, Save cannot create another snapshot and history still shows saved rows. Given a complete profile, the relevant sex-specific tape fields accept decimal edits. Navy, BMI fallback, partial tape validation, fat and lean mass, BMI, ACE categories and tick, Jackson & Pollock and full citations remain usable. The headline’s percent unit appears once. |
| 4 | Given stored Body history or a newly saved snapshot, when the history is viewed, each row retains **Date, BFP (Navy), BFP (BMI), Lean Mass, Fat Mass, Actions**, in that order, with matching labels, units, dash for absent values and a date-specific Delete name across the server and JS row paths. Initial rows follow date descending with ID descending for equal dates. The initial busy-marked GET hydrates the chronological trend and empty status. Its chart prefers Navy and uses BMI when Navy is absent. Save prepends the returned row. One Delete removes only its ID on success, retains it on failure and restores the empty state after the last row. Post-action trend refreshes preserve the initial readiness contract. |
| 5 | Given direct `/backup`, Workout Plan More → Backup Center (`?intent=browse`) or `/backup?intent=save`, when opened, the library and Save form remain usable. Browse scrolls to the library and focuses search, and save intent scrolls to the Save form and focuses its name. The stats panel retains Current Program, Saved Snapshots, Manual Backups and Auto Recovery, including latest names and zero values. Save accepts a trimmed required name up to 100 characters, optional note up to 500, duplicate names and an empty plan after separate confirmation. A blank name returns focus to the field. |
| 6 | Given a populated or empty library, when searching by name or note, filtering All/Manual/Auto, changing sort or reloading, the pressed filter, selection and stored sort remain accurate. Selected details retain exercise and schema stats, record notes and name/note editing. No matches, no selection, loading, failed details and a backup with no exercises have distinguishable, visible feedback at either table breakpoint. |
| 7 | Given a populated Backup preview, when rendered below 768 px, each exercise has all eight labeled fields. From 768 px they align to eight visible headings in order: **Routine, Exercise, Sets, Rep Range, Weight, RIR, RPE, Superset**. A numeric zero, absent values and long exercise names remain readable. Establish the result at 768 and 1440 px using the actual detail width. Execution style and timing retain their existing restore behavior. |
| 8 | Given a loaded, selected Backup record, when Restore or Delete is invoked, the inline confirmation names the selected record before any destructive request. Cancel sends neither request. Confirm Delete permanently removes only that record. Confirm Restore warns that the entire plan and all logged sessions will be cleared. Its Save current plan first option explicitly covers the plan only. Keyboard users can reach the actions and confirmations on both sides of the table breakpoint. |
| 9 | Given A’s previously loaded details and a pending detail request for newly selected B, when a user attempts Restore or Delete before B settles, no actionable confirmation for A is presented and neither destructive endpoint is called. Once B settles, both confirmations name B. If details fail or a stale response arrives out of order, actions cannot target a record other than the current successfully loaded selection. A successful explicit confirmation issues exactly one request for the confirmed record. |
| 10 | Given a pending Restore, when Save current plan first succeeds, the separate manual plan-only snapshot is saved, the still-current Restore is announced again, its saved-state button stays disabled and focus reaches Cancel. Cancellation and competing selection, search, sort or filter transitions must not rearm a stale confirmation. Preserve failure and vanished-target handling. Successful full, partial and zero-row restores still replace the plan, clear the log and notify volume consumers. The result preserves skipped names and invalid-row reasons. With zero rows restored and rows skipped, the server says the plan and log were cleared. A literally empty stored snapshot currently reports “Restored 0 exercises” and also clears both. A `RESTORE_REFUSED` result preserves plan, log and source backup, keeps confirmation open and shows the server error for 30 seconds with the result panel absent. |
| 11 | Given either theme and the populated, empty or failure states, when the routes are checked, text, panels, status, selection, plots and boundaries remain distinguishable. Retain native table semantics, stable visual selectors and readiness hooks. Require at least 3:1 for the painted card boundary and desktop row separator against their rendered backdrop. Remeasure actual route axe findings and target zero in migrated content. |

**Calculation surface** · `none`. The live estimate and persisted snapshot retain the JavaScript and Python parity oracle, profile inputs, tape and notes input, derived values and validation. Chart order, Navy fallback and plotted values come from the existing pipeline. Restore retains row validation, execution settings, transaction rules and response shape. [Parity fixtures](../../e2e/fixtures/body-fat-parity.json) · [Body history service](../../utils/body_composition_service.py#L250) · [Restore route](../../routes/program_backup.py#L160) · [Restore contract](../product/APP_FLOW.md#L703)

**In scope.** The two route presentations, correction of the identified copy, recoverable feedback, the current-selection outcome for inline actions, and verification of shared components, rendering and preserved route behavior.

**Out of scope.** Calculation changes, API or storage changes, restore policy or transaction changes, raw-file recovery workflows, new runtime CSS bundles and unrelated routes. The owner’s real database, manual library, raw snapshots and migration backups are outside the run boundary.

### Assumptions for the council

Each proposal below needs independent disposition. The council’s recorded decisions belong in the PR’s “Decisions taken without the owner” record.

| Choice | What the user sees | Tradeoff | Proposed outcome to review |
|---|---|---|---|
| ⚠️ Calculator and library layout | One full-gutter outer panel can split its two groups at 1360 px. Narrow widths present the same information in one column. | A 1440 px library split can constrain the eight-column preview when records and values are long. | Measure the actual detail width and table geometry. Keep the split where every heading and value fits, or keep the detail full width where that is needed. |
| ⚠️ ACE pill and empty states | The mockup gives the selected ACE category a small textual pill, and each page one primary empty panel alongside distinct local feedback. | Squeezing the pill or combining empty messages can obscure a meaningful category or state. | Preserve the production band, tick and numerical values, and check scale-8 legibility and announcements. |
| ⚠️ Inline and selection focus | The production focus contract keeps explicit intent, invalid-name, editor and save-first focus. The prototype adds ordinary open and cancel focus moves and focus recovery after rerender or deletion. | Additional programmatic focus changes affect keyboard sequence and can displace a user after an asynchronous update. | Compare existing tab order with the control. Choose bounded focus moves or retain the ordinary production behavior where all controls remain reachable. |
| ⚠️ Selection during detail loading | The selected record and the detail feedback visibly agree. Actions open only for the current loaded record. Options include hiding or disabling actionable content while loading, with a target check when opening and submitting. | Hiding details reduces context during loading. Disabled controls can disrupt focus, and relying only on action styling leaves a stale target callable. | Resolve the demonstrated defect in the existing frontend flow and preserve the inline steps, request contracts and save-first guards. Confirm the approach with ordinary delayed selection and failure evidence. |
| ⚠️ Recovery copy and historical Auto marker | Save first is described as a manual plan snapshot. The stats and filter still represent legacy Auto records. | The historical “Auto Recovery” label can be read as a promise that raw database files are available here. | Preserve the four roles and historic filter value. Clarify their scope with the smallest accurate text change, and review the generated save-first note and existing zero-row success wording where their distinction matters. |
| ⚠️ Shared table and field reuse | Panels, fields, notices and responsive tables follow merged routes through their owning components. | Generalizing a rule can affect Plan, Log, Summary or Progression. Local Backup color overrides can mask shared token winners. | Reuse the shipped components where their contract applies. Keep a scoped component variant for a demonstrated gap and preserve selectors or replace obsolete declarations with observable checks. |

**Blocking owner questions** · None. The November 26 answer covers the applicable published decisions. The November 27 delegation routes the remaining choices to the formal group council.

### Section 0 sign-off — Gate 0

- [x] The owner signed Gate 0 for Step 4 in the November 26 Decisions reply, accepting the published defaults through D24 with the stated D2/D3 exceptions for Workout Plan.
- [x] The applicable decisions are recorded above. Group presentation assumptions are marked for the council under the November 27 delegation.
- [x] No owner-only requirement question remains open for this group.

## Plan v1

**Goal.** Give both routes the shared frame so a lifter can read each measurement at every supported width, recognize the state of the library, and apply an inline action to the backup they selected.

**Effort and ownership.** Large UI migration. Product-manager owns this planning document. The implementation team owns the application, tests and evidence after Gate 1. The predecessor merged in #757 at the control pinned above. The next group is Volume Splitter after this group merges.

| Path | Planned change |
|---|---|
| `templates/body_composition.html`, `static/css/pages-body-composition.css`, `static/js/modules/body-composition.js` | Adopt the shared frame for the warning, calculator, result, trend and history. Keep input and alert hooks. Apply matching history markup and styles to server-rendered and generated rows. Keep `.bc-table tbody tr` as the native snapshot completeness marker. |
| `templates/backup.html`, `static/css/pages-backup.css`, `static/js/modules/backup-center.js` | Consolidate the stats, correct the copy and migrate the form, library, details, preview and inline action/result states. Preserve wrappers, escaping, editor behavior, stored sort and asynchronous guards. Address the reproduced stale detail-to-action binding with the council-approved frontend guard. |
| `static/css/components.css`, `static/css/layout.css`, `static/css/tokens.css` as needed | Start with `ui-page-frame`, shared panel, button, field and empty styles, and the shipped 768 px table treatment. Keep Plan and Log’s separate 1360 px table behavior. Add the smallest scoped variant where needed for the two routes, retaining selectors used by other consumers and the 18-bundle cap. No new `!important`. |
| `e2e/body-composition.spec.ts`, `e2e/program-backup.spec.ts`, `e2e/frame-check.ts`, `e2e/scripts/run_frame_check.py`, route-specific frame checks and affected contract tests | Pin the wrong-selection transaction, values, message visibility, frame geometry and action reachability on scratch fixtures. Reuse C1–C5 and C8. The pilot’s Log-specific C6/C7 do not substitute for measuring six and eight fields on these routes. Keep frame checks opt-in. |
| `docs/product/DESIGN_BRIEF.md`, `docs/product/APP_FLOW.md`, affected accessibility register, test inventory and visual paths below | Record shipped component behavior and corrected statements, reconcile measured a11y findings, regenerate inventory when required and update only the approved native baselines. Keep the mockup beside this plan. |

### Fixture and data boundary

Use isolated synthetic fixtures from the committed visual seed for the application control, each candidate measurement and destructive QA. Keep the seed read-only. Set both `DB_FILE` and `HT_RUNTIME_DIR` to resolved paths in the new scratch run before imports or child processes, keep the server on its own loopback port and verify source, database and runtime identity before use. Startup raw backups derive their location from the database parent. The Body suite deletes returned snapshots and changes demographics. The Backup suite clears and restores the plan. Keep these operations inside the scratch boundary. [Seed helper](../../e2e/scripts/prepare_visual_db.py#L154) · [Frame launcher](../../e2e/scripts/run_frame_check.py) · [Startup backup](../../utils/auto_backup.py#L14)

Use fixed synthetic dates, IDs and known contents. Include profiles for both tape paths, missing demographics with populated history, absent Navy history, manual and historical Auto records, an empty snapshot, long names and notes, zero and missing preview values and multiple records in the delayed-detail case. Build original plan and log rows before restore/refusal checks so the test proves exactly which data changed or survived. Select a deterministic populated Backup explicitly for the eight-column comparison. Keep the native capture fixture and its selection behavior intact.

### Sequence and expected gates

1. Review this plan against the pinned control and promoted mockup with fresh architecture, test strategy and product risk reviewers. Record their actual IDs, findings, votes, dispositions and Plan v2. Resolve substantive blockers before the delegated Gate 1 approval. Record presentation and safety choices in the plan and PR.
2. Establish failing acceptance checks against the control first. Cover missing headings and messages, repeated percent text, outdated directions and shared frame geometry. Hold B’s detail request after loading A and prove that the regression detects the wrong confirmation and request target. Verify the loaded, failed and superseded selection outcomes and exact request counts. Use the ordinary control captures to establish the geometry and test what the user can reach and read.
3. Migrate the child templates and route styles, then match the generated row and action presentation to the static markup. Scope shared changes to their owning components. Preserve Body initial readiness, units, sorting and null handling, and Backup endpoint and generation/sequence contracts. Exercise loaded, rapid, failed and recovered details and the existing save-first transitions.
4. Run Body and Backup application tests, including `e2e/body-composition.spec.ts` and `e2e/program-backup.spec.ts` with U1–U14, plus accessibility, dark mode and rendered separators. Run the affected Body route, parity and history-readiness pytest contracts, Backup program/restore/execution contracts and applicable cascade, selector, separator and runner contracts. Keep false-pass controls for the delayed target, missing preview message and mistaken table geometry. Derive additional tests from actual paths and document any local migration test handled by the owner’s authorized CI fallback.
5. Run the opt-in frame measures on the control and two repeatable candidate runs. Measure the actual outer panels and inner groups at 390/768/1440 in light and dark, scales 6 and 8, with separate 320/360, 767/768 and 1359/1360 observations. Prove visible field counts, labels, row boundaries and status feedback using real DOM and painted geometry. Capture keyboard paths for the chosen focus behavior. Reconcile route a11y exceptions against actual scanning results.
6. Apply the [change-type gates](../ai_workflow/QUALITY_GATE.md#change-type--gates-table) to the final diff. Route CSS uses its own Stylelint and functional/visual checks. Any shared CSS edit uses full pytest, the full shared Chromium feature map, seven-surface Stylelint, the full two-platform visual matrix and the Linux deep gate without retries. Run the release verification, `/verify-and-polish` and the issue’s independent code, maintainability and manual QA requirements. Inventory changes follow the test drift gate.
7. Have a fresh manual reviewer compare normal before/after application renders of the same synthetic content with the mockup and acceptance criteria before regenerating native images. Keep the ordinary 390/768/1440 light and dark evidence and narrow scale-8 cases available separately. Regenerate the named captures below on Windows and Linux through the authorized respective lanes and investigate any unexpected change. Record verified commit, required checks, reviewer outcomes and delegated Gate 2 in the plan and PR. Merge only after approval 3’s conditions hold.

### Native visual allowlist

Each of `e2e/__screenshots__/win32/visual.spec.ts-snapshots/` and `e2e/__screenshots__/linux/visual.spec.ts-snapshots/` contains these twelve eligible PNGs, 24 across both platforms. These native comparisons use the normal visual fixture. The populated Backup and scenario-specific reviews use separate ordinary renders. [Spec names and dimensions](../../e2e/visual.spec.ts#L11)

| Viewport | Body Composition | Backup Center |
|---|---|---|
| 375 × 812 light | `body-composition-mobile-light.png` | `backup-mobile-light.png` |
| 375 × 812 dark | `body-composition-mobile-dark.png` | `backup-mobile-dark.png` |
| 768 × 1024 light | `body-composition-tablet-light.png` | `backup-tablet-light.png` |
| 768 × 1024 dark | `body-composition-tablet-dark.png` | `backup-tablet-dark.png` |
| 1440 × 900 light | `body-composition-desktop-light.png` | `backup-desktop-light.png` |
| 1440 × 900 dark | `body-composition-desktop-dark.png` | `backup-desktop-dark.png` |

## Agent provenance

| Role | Agent ID | Status |
|---|---|---|
| `product-manager` — Section 0 and Plan v1 | `/root/body_backup_pm` | Original group PM, under the manager’s assignment. |
| `product-manager` — response matrix and Plan v2 | Pending | Follow-up after the formal council. |
| `architecture-reviewer` | Pending | Formal council. |
| `test-strategist` | Pending | Formal council. |
| `product-risk-reviewer` | Pending | Formal council. |

**Same product-manager resumed for the matrix and Plan v2?** Pending. **Evidence gap** · Pending completion of the council record.

## Sign-off

- [x] Gate 0 is recorded above.
- [ ] Three independent reviewers have completed the formal council. Every finding has a disposition.
- [ ] Agent provenance and the response matrix are complete. Plan v2 resolves all blocking findings.
- [ ] Gate 1 approved by Astra under the owner’s delegation of 2026-11-27.
- [ ] Ready to implement.
