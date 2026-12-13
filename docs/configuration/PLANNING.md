# Configuration and Profile

**Gate 0 approved by the owner on December 13, 2026 · [Gate 1 approved for Plan v2 at `1e98bdd1`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/899#issuecomment-7662571791)**

The [signed requirements at `ad3c5231`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/ad3c5231) merged in [#897](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/897) at `16012bf1`. The owner separately authorized implementation. The Gate 1 conditions require an explicit client save timeout and preservation of the historical #736 probes. Merge requires separate confirmation.

[Approved Plan v2](#plan-v2) · [Response matrix](#response-matrix) · [Sign-off](#sign-off) · [Design and migration notes](DESIGN.md) · [Test cases and release checks](VERIFICATION.md) · [Review process](../ai_workflow/QUALITY_GATE.md)

## Section 0 — Requirements brief

### Raw request

> i think profle tab should split some settings from there to be called "configuration"
>
> 1.first day of the week
> 2, imperial or metric system
> 3.learned calibration
> 4.fatigue context

> it should not be a seprte pr?

> create the new pr, planning, design, what it should do and behave, migration from other areas UI & BE changes, tests and other thinks that I might forgot or i miss due to blind spot

### Problem

People currently go to Profile both to describe their training and to change how the app behaves. Finding the start of the calendar week among personal details or finding advice settings below the reference lifts requires knowing where they were put. Moving the controls risks losing choices, breaking links and separating a learned lift from the unsaved reference it might replace.

### Approved experience

Open **Configuration** beside **Profile** to choose the first day of the week and measurement system, set up learned suggestions and adjust fatigue context. Each group saves independently. Profile keeps personal details, lifts, rep ranges, insights, coverage and learned records.

![Configuration on desktop and mobile, showing the General, Learned Calibration and Fatigue Context sections](layout.svg)

*The mockup illustrates the approved destinations. The layout and navigation spacing still need design review.*

### Gate 0 decisions

| Decision | Owner’s choice | What this means |
| --- | --- | --- |
| Navigation | **A. Separate page** | Put `/configuration` immediately after Profile in the main navigation. Keep it reachable in one click on desktop. The [width check](DESIGN.md#navigation-fit) shows where spacing needs work. |
| Learned Calibration | **A. Settings only** | Move the settings to Configuration. Keep learned-record review, promotion, reset and ignored transfers on Profile so promotion can check unsaved reference lifts. Link **Review learned lifts** to Profile and **Calibration settings** back to Configuration. |
| Measurement system | **B. Move the existing editor once** | [#898](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/898) shipped [#893](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/893) on Profile. Move that selector and its tests to Configuration in the same change that removes it from Profile. Keep one editor and one saved preference throughout. |

### Acceptance criteria

1. Given any page, when I choose Configuration beside Profile by keyboard or pointer, I reach `/configuration`, can identify the active page and can return using Profile or browser Back. A direct visit and reload show the saved state.
2. Given an empty database, when I open Configuration, I see Monday, Metric, learned suggestions off and fatigue context off. Reading creates no preference or profile rows.
3. Given saved choices, when I upgrade or edit demographics, all choices survive. Changing one setting leaves unrelated fields, exercise records, dates, measurements, goals and plan data intact.
4. Given any allowed week start, when it saves, the weekly option reflects the confirmed seven-day span even with fatigue advice off. Reopened Fatigue, estimates and calendars agree with [#892](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/892).
5. Given learned suggestions off, when I choose Suggest, related exercise learning becomes available. Switching off disables it and retains learned records. I can follow **Review learned lifts** to Profile even while suggestions are off, review records, promote or reset lifts, manage ignored transfers and return via **Calibration settings**. Promotion cannot silently overwrite a newer lift.
6. Given fatigue context off, when I enable it, I can pick a source and window independently of calibration. The note can appear in Workout Controls and Progression. Suggested values and scoring remain unchanged by this switch.
7. Given my saved unit choice on Profile, when I upgrade, Configuration shows that choice in the only measurement selector. Profile has no second editor. When I switch systems, entry, display and Excel exports agree. Saved values retain their physical meaning and drafts cannot silently change units.
8. Given a rejected, delayed or unconfirmed write, when I retry or return, the UI distinguishes a confirmed value from an unknown outcome. Other settings stay usable. Reopening the page never resubmits an edit.
9. Given either theme, a narrow screen, zoom or keyboard navigation, when I use the page, I can read every label, status and disabled choice, reach all controls and recover from errors without horizontal page scrolling.

### Calculation surface

**None for this split.** Reuse the existing preference readers, validation and calculations. Week boundaries belong to #892. Conversion, training increments, rounding and Excel behavior belong to #893. The eventual implementation PR must document the UI migration and prove parity on saved data.

### Scope and assumptions

**In scope** — discoverability, ownership of the four controls, links, accessible interaction, preserving existing saves, UI and backend integration points, compatibility, test migration and rollback.

**Out of scope** — changes to scoring or learning rules, changes to the approved unit math, [CSV work](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/894), moving theme, scale or muscle naming, a global reset, new accounts or cloud sync.

- The three choices above are settled. The exact navigation spacing remains a design question for Gate 1.
- Downstream pages use confirmed preferences on load, on request or when an existing page rechecks them. No continuous cross-tab synchronization is assumed. The draft and stale-page rules are in [Design](DESIGN.md).
- Reuse existing storage and API contracts. Moving the settings leaves the learned-record dashboard and reference-lift controller together on Profile.

### Section 0 sign-off — Gate 0

- [x] Owner approved the acceptance criteria for the Configuration and Profile split.
- [x] Owner approved the requirements and assumptions with choices **A / A / B** as recorded above.
- [x] Recorded Profile as the shipped location in #898 and Configuration as the destination for the selector and its tests. [#895](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/895) remains separate. The [visual checks](VERIFICATION.md#coverage-that-is-easy-to-lose) require coordination before any overlapping reference updates.

---

## Plan v1

**Goal** — Give people one place to change the four settings while keeping their saved choices, training data and learned-lift review intact.

**Scope**

- **In** — Ship the navigation, Configuration page, Profile removals, recovery behavior, links, help and migrated tests together. This is a Large change because the header appears on every page.
- **Out** — No new blueprint, settings API, schema, backfill, local preference copy, live tab synchronization or calculation changes. Keep the Section 0 exclusions and leave existing Profile and Plan record actions in place.

**Effort** — L. The implementation owner remains unassigned. The plan assumes the shipped #896 and #898 controls on main. The owner still needs to review the layout and spacing proposal at Gate 1. [#898](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/898) left Linux measurement references including Profile outstanding. Coordinate these and [#895](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/895) before any overlapping visual updates. Approval for those updates stays separate.

### Artifacts

Only this planning document changes in the council review. These are proposed implementation paths.

| Path | Change | Purpose |
| --- | --- | --- |
| `routes/user_profile.py`, `templates/error.html` | Modify | Serve read-only `GET /configuration` on `user_profile_bp`. Supply a retry link on Configuration read failure. Trim unused Profile context. |
| `templates/configuration.html` | Add | Extend `base.html`. Render General above Learned Calibration and Fatigue Context. Stack the panels in reading order on narrow screens. |
| `templates/base.html`, `templates/user_profile.html`, `templates/welcome.html` | Modify | Add `nav-configuration` through `destination` after Profile. Replace moved controls with links, retain review and name Configuration in the erase warning. |
| `static/css/navbar.css`, `static/css/pages-user-profile.css` | Modify | Test compact spacing and share the existing page bundle. Close the empty Profile grid area. Preserve eight global and ten distinct route bundles. |
| `static/js/modules/user-profile-settings.js` → `static/js/modules/configuration.js` | Move and adapt | Initialize week, learning and fatigue only on Configuration. Track separate saves, verification and focus. |
| `static/js/modules/measurement-settings.js` | Modify | Keep the versioned entry in `base.html` as sole units binder. Bind the selector only on Configuration. Keep shared formatting, rechecks and `measurements:changed`. |
| `static/js/modules/user-profile.js`, `static/js/modules/user-profile-forms.js` | Modify | Remove moved bindings. Protect drafts during navigation. Keep `bindCalibrationReview(referenceLifts, refreshLiftCoverage)` and units refresh on Profile. |
| `docs/product/APP_FLOW.md`, `docs/product/DESIGN_BRIEF.md`, `scripts/smoke_packaged_app.py` | Modify | Update current page, navigation, calendar, units and advice guidance. Smoke the packaged page and module. |
| `tests/test_user_profile_routes.py`, `tests/test_week_start.py`, `tests/test_measurement_units.py`, `static/js/modules/__tests__/configuration.test.js` | Migrate pytest assertions and add Vitest cases | Move rendered settings checks, keep Profile review checks and exercise each save outcome. |
| `e2e/fixtures.ts`, `e2e/week-start-fixture.ts`, specs below, `docs/test_inventory/` | Modify and regenerate | Use the new route in helpers and callers. Extend existing specs. Preserve downstream assertions. |
| `e2e/profile-frame.check.ts`, `e2e/configuration-frame.check.ts`, `e2e/scripts/run_frame_check.py`, `e2e/scripts/integrated_review/matrix-preparation/routes.cjs` | Update Profile and add Configuration coverage | Check both frames and move the fatigue readout probe. Preserve Profile dashboard checks. |
| `e2e/visual.spec.ts`, `e2e/visual-helpers.ts`, `e2e/__screenshots__/`, `docs/CSS_PHASE4_WP4_4_A_BASELINE.json` | Extend captures and review references | Verify the last visible Profile review content and Configuration status independently. Preserve both mobile Profile segments per theme. |

### Sequence

1. Pin current behavior on isolated fixtures, including a populated #898 profile. Compare with an empty install. Inventory existing selector, bookmark and test consumers before moving the controls.
2. In one `DatabaseHandler` context, pass the connection to `get_week_start`, `get_measurement_system`, `get_calibration_settings` and `get_fatigue_context_settings`. Reuse `WEEK_STARTS` and `week_label`. Avoid dashboard, lift and coverage work on Configuration. Log read failures through `get_logger` and return HTTP 500 with no editable defaults. Keep `measurement_system` in Profile context for `base.html` and remove unused settings reads.
3. Move all four editors, bindings and their tests together. Use native labelled controls, visible help, one polite status per group and persistent errors with recovery actions. Keep keyboard focus local. Test the [spacing trial](DESIGN.md#navigation-fit) at 1360–1535 px with 13 px link text, 4 px icon gap and 4 px side padding. Preserve dropdown items and target heights. Return to the owner if labels, focus or utilities do not fit.
4. Keep existing `/api/user_profile/` contracts and `success_response` / `error_response` envelopes. Use `fetch-wrapper.js` with zero retries, no global loading overlay and no duplicate announcements. Lock only the saving group. Check transport status, success envelope and returned field types and values against the submitted choice, including the exact server-generated week label. Ignore superseded reads and late replies.
5. Restore that group’s confirmed state on a standard HTTP 400 validation rejection. On timeout, transport failure, server error or malformed response, show **Save unconfirmed**. Allow a fresh, uncached GET for `measurement_system`, `calibration_settings` or `fatigue_context_settings`. For POST-only `week_start`, offer a fresh Configuration load once other writes settle. A read during a possible outstanding write shows only the observed value. Keep the affected group paused with a warning and a way to check again. Never replay a POST on return.
6. Handle old Profile fragments in the browser on arrival and hash change. Replace history for `#profile-week-start`, `#profile-measurement-system`, `#profile-calibration-form` and the three `#profile-fatigue-context-` targets ending in `form`, `title` or `content`. Focus the corresponding Configuration target below the fixed header. Keep review, lift and unknown hashes on Profile. Open collapsed review before focus. Warn before leaving pending saves or dirty drafts, including through migrated links. Recheck clean restored pages and preserve dirty inputs.
7. Prove the upgrade and rollback on isolated non-default data. Revert the UI, navigation, tests and docs together to restore the Profile editors. Keep saved preferences and the #896 and #898 storage and calculation behavior. Record migration notes, evidence and remaining failures in the implementation PR.

### State transitions

The [verification cases](VERIFICATION.md#state-transitions-and-test-ownership) give the detailed inputs. Browser names below refer to `e2e/<name>.spec.ts`.

| Start state → event | Expected result | Test |
| --- | --- | --- |
| Empty → open Profile → Configuration → reload | Monday, Metric, learning off and fatigue off with both sources and this week. No row creation, POST or Configuration dashboard fetch. Exactly one editor per setting. | `tests/test_user_profile_routes.py`, `user-profile`, `smoke-navigation` |
| Saved choices → read failure → retry | Error page without controls, then saved values. Profile still loads when the separate advice getters fail. | `tests/test_user_profile_routes.py` |
| Imperial and non-default advice → upgrade → edit age → restart → switch units → rollback | Preserve unrelated fields and records. One units POST. Only Profile has the editor after rollback with the latest value. | `tests/test_measurement_units.py`, `measurement-units`, packaged upgrade and rollback smoke |
| Fatigue off → Sunday → Saturday → Monday | Update even the disabled weekly option. Preserve dates, demographic timestamp, local week bounds and picker alignment. | `tests/test_week_start.py`, `fatigue`, `progression`, `workout-log` |
| Week saving → another selection → concurrent fatigue save finishes before or after it | One week write. Only confirmed week determines the label. Fatigue stays independent. | `configuration.test.js`, `user-profile` |
| Each group → validation rejection → deliberate retry | Restore confirmed values and dependent enabled states. Error outlasts toast. A successful retry survives reload. | `configuration.test.js`, `user-profile`, `measurement-units`, `learned-calibration`, `fatigue-context` |
| Commit then lose reply, or request never arrives → failed check → fresh read | Distinguish observed and confirmed values. No silent rewrite, including after Back. Other groups remain usable. | `configuration.test.js`, `user-profile`, `browser-navigation-state` |
| Profile draft or pending save → navigation → units change in another tab → restore | Offer to stay. Clean pages refresh on return. Preserve the draft’s physical meaning and reject stale responses. Test entry, Plan → Log and both Excel modes. | `browser-navigation-state`, `measurement-units`, `workout-plan` |
| Old bookmark → Configuration → Back → Plan lift link | Visible focus, no history loop. Lift link still reaches Profile. | `browser-navigation-state`, `workout-plan` |
| Suggest and related → Off → Suggest | UI clears and disables related while off. API omission preserves the flag. Keep learned records and `min_sessions_for_related`. | `tests/test_strength_calibration.py`, `learned-calibration` |
| Off → Review learned lifts → conflicting draft → promotion reply lost → Calibration settings | Preserve draft and verification safeguards. Refresh lift, insights and coverage after confirmed promotion. Both links work with learning off. | `tests/test_calibration_integration.py`, `profile-review-state`, `user-profile` |
| Reset all or remove final ignored pair → log same exercise again | Cancel or failure keeps records. Success restores empty state and focus. Eligible records can return without stale entries. | `profile-review-state`, `learned-calibration` |
| Fatigue on → choose source and window → off → reopen → enable | Retain both choices. Only the advisory payload changes in single and batch estimates. Summary badges and Fatigue stay available. | `tests/test_fatigue_context.py`, `fatigue-context`, `progression` |
| Saved choices → full snapshot → program restore → cancel erase → confirm erase | Snapshot includes choices. Program restore and cancellation preserve them. Erase restores defaults. | `tests/test_auto_backup.py`, `tests/test_erase_data_guard.py`, `program-backup`, `erase-flow` |

### Expected gates for implementation

- Run [the union of applicable gates](../ai_workflow/QUALITY_GATE.md#change-type--gates-table) through `/verify-and-polish`, including full pytest, `tests/test_app_factory.py` with unchanged blueprint membership, full Chromium, `code-reviewer` and `unslop-reviewer`. Run Vitest separately with `npm run test:js`, TypeScript, the pyright baseline diff and regenerated test inventory with `--check`.
- Run locally in serial with fresh test databases. Include all transition specs explicitly, especially `measurement-units`, plus `profile-native-geometry`, `nav-dropdown`, `accessibility`, `dark-mode`, `summary-pages`, `volume-progress`, `fatigue-stage4-smokes` and `ui-hardening`. Isolate backup and erase. Check every changed spec, the frame runner, packaged smoke and manual keyboard, pointer and recovery flows.
- Apply the [width and accessibility matrix](VERIFICATION.md#coverage-that-is-easy-to-lose), including both themes, scales 6 and 8, zoom, open-menu resize, scrolling, glyphs and real button hit tests. Extend the axe register, menu order checks and `tests/test_{axe,css_cascade,visual_selector,visual_capture}_contracts.py` without weakening guarantees.
- Run seven-surface Stylelint and lint the edited page bundle. Run the full seeded `PW_VISUAL_SEED=1` Windows and Linux matrix including Configuration at 375, 768 and 1440 px in both themes and Deep Gate Visual (Linux). Inspect expected, actual and diff images. No threshold, mask, retry or exemption changes. Update reviewed manifest entries by hand and corresponding counts in `tests/test_css_wp4_4_a_baseline_contracts.py`. A retry-only pass remains unresolved.

---

## Agent provenance

| Role | Agent ID | Notes |
| --- | --- | --- |
| `product-manager` — Plan v1 | `/root/product_manager` | Read the existing signed Section 0 and drafted Plan v1. |
| `product-manager` — response matrix + Plan v2 | `/root/product_manager` | Resumed for the manager’s proposed dispositions and revised plan. |
| `architecture-reviewer` | `/root/architecture_reviewer` | Reviewed Plan v1. |
| `test-strategist` | `/root/test_strategist` | Reviewed Plan v1. |
| `product-risk-reviewer` | `/root/product_risk_reviewer` | Reviewed Plan v1. |

**Same product-manager resumed for the matrix + Plan v2?** Yes, via Codex `followup_task` to `/root/product_manager`.

**Evidence gap** — none.

---

## Reviewer findings

### architecture-reviewer (agent `/root/architecture_reviewer`)

```text
`docs/configuration/PLANNING.md:114–115,130` — The recovery plan loses the distinction between an observed value and a confirmed save across a fresh page load.
  Risk: A timed-out week POST can commit after `/configuration` renders the old value. The existing endpoint returns only `week_start` and `period_label` (`routes/user_profile.py:551–559`), so another read cannot establish whether that POST finished. The page can falsely confirm the old value or leave the group locked indefinitely.
  Fix: Carry an unresolved-group marker across reload and Back without storing preference values, define when editing resumes if the outcome remains unknown, and test a POST that commits after the verification read.

**Needs revision**
```

### test-strategist (agent `/root/test_strategist`)

```text
## Required gates

- Planning docs only — no tests. Gate 0 recorded. Gate 1 awaits owner approval after the three council reviews.
- Implementation — `/verify-and-polish` with `/verify-suite` (full pytest and Chromium), `code-reviewer`, `unslop-reviewer` and `/handover`. The `smoke_packaged_app` pytest hits do not exercise the proposed packaged page or module.
- Keep Plan v1’s separate Vitest, inventory, type, Stylelint, manual smoke, frame, packaged and seeded Windows/Linux visual checks, including Deep Gate Visual (Linux). Full Chromium includes `validation-boundary.spec.ts`, `error-handling.spec.ts` and `empty-states.spec.ts`. Record the isolated result if the historical `e2e/program-backup.spec.ts:79` flake recurs. Navbar failures block.

## Existing coverage

- Profile route, settings and review — `tests/test_{user_profile_routes,week_start,measurement_units,calibration_integration,fatigue_context}.py` and `e2e/{user-profile,measurement-units,learned-calibration,fatigue-context,profile-review-state}.spec.ts`.
- Shared error template and navigation — `tests/test_error_page_contract.py`, `tests/test_css_wp4_4_navbar_contracts.py`, `e2e/{smoke-navigation,nav-dropdown,accessibility,dark-mode}.spec.ts`.
- Frame and screenshots — `tests/test_{frame_routes_runner,workout_log_frame_runner}.py`, `e2e/profile-frame.check.ts`, `e2e/{visual,profile-native-geometry}.spec.ts`.

## Coverage gaps

1. **Preserve the historical #736 probes.** `e2e/scripts/integrated_review/Copy-QualifiedMatrix.ps1` pins `routes.cjs` by SHA-256. `matrix.cjs` fixes 11 routes and 132 ordinary cases. Editing `routes.cjs` breaks reproduction. Remove this path from implementation and put the live fatigue readout assertion in `e2e/configuration-frame.check.ts`. Specify a failing control for the new route. `run_frame_check.py:309` refuses even a candidate without a control ref. A pre-split 404 cannot prove a geometry check catches a defect.
2. **Separate empty-install and populated tests.** `e2e/user-profile.spec.ts:18–38` writes demographics, lifts and preferences before each test. Use a fresh isolated browser run without that setup for the empty state. Assert zero rows before and after both GETs in `tests/test_user_profile_routes.py`. Keep the age edit on Profile between Configuration visits.
3. **Extend two omitted contracts.** Add `/configuration` to `tests/test_error_page_contract.py` with retry-link presence and absence on unrelated failures. Add it to the one-header/one-stylesheet route list in `tests/test_css_wp4_4_navbar_contracts.py`. Account explicitly for the pinned 40 total and 36 unlayered rules if the spacing trial adds CSS rules.

## Conftest / fixture work

No `tests/conftest.py`, schema or `EXPECTED_BLUEPRINTS` change. Regenerate inventory after frame registration because `tests/test_workout_log_frame_runner.py` parametrizes over `frame.ROUTES`.

## Verdict

Full gate required — `/verify-suite` through `/verify-and-polish` for implementation. Read-only plan review. No tests run.
```

### product-risk-reviewer (agent `/root/product_risk_reviewer`)

```text
Sequence §5 and State transitions — Recovery has no exit when a save never reaches the server.
  Invariant at risk: Gate 0 acceptance criteria 8–9 and `CLAUDE.md` §1, Profile workflow.
  Risk: Repeated checks can keep showing the old value with the editor paused indefinitely. A full reload to check week start can also lose the warning while a delayed write may still commit.
  Fix: Define when verification unlocks the group, how uncertainty survives a week-start reload or Back, and how users can deliberately resume editing after an inconclusive check without automatically replaying a save.

**Needs revision**
```

---

## Response matrix

The manager proposes the following dispositions for owner review.

| Finding | Reviewer | Disposition | Action in v2 |
| --- | --- | --- | --- |
| Reload can erase uncertainty before a delayed write commits. | architecture-reviewer | Accept | Remember affected groups through reload and Back. Test a late commit after reading the old value. |
| A request that never arrives can leave a group locked forever. | product-risk-reviewer | Accept | Offer an explicit way to resume after a fresh read with a warning and no automatic write. |
| 1. Historical probes are pinned and the new route needs a valid failing control. | test-strategist | Accept | Preserve #736 byte for byte. Test the live readout in the new frame check against a reachable pre-fix page. |
| 2. Profile setup populates the supposed empty install. | test-strategist | Accept | Separate the empty browser run and zero-row route assertions from the populated age edit. |
| 3. Error and navbar contracts omit the new page. | test-strategist | Accept | Test the conditional retry link and single header and stylesheet. Review exact CSS rule counts. |
| Fixture and inventory requirements | test-strategist | Accept | Reuse fixtures and blueprint membership. Regenerate inventory after frame registration and test changes. |
| Implementation gates and existing coverage | test-strategist | Accept | Carry forward the named suites, packaged smoke, isolated runs, visual checks and final reviews. |

---

## Plan v2

**For the owner at Gate 1** — Review the proposed [navigation spacing](DESIGN.md#navigation-fit), the [save recovery flow](#save-recovery) and the revised verification plan. The layout remains a proposal. Gate 0 settled the destinations and the single measurement editor.

**Goal** — Put week start, units, learned suggestions and fatigue context on one Configuration page immediately after Profile. Preserve existing choices and keep learned records beside the reference lifts they can replace.

**Scope and effort** — Large. The implementation owner is unassigned. Deliver the page, shared navigation, Profile removals, help, bindings and tests together against main with #896 and #898. Keep Profile demographics, lifts, rep presets, review, insights and coverage there. Preserve Plan’s record actions, Summary badges and the Fatigue analysis page. Keep storage, API contracts, week boundaries, learning rules, conversions, rounding, training increments, scoring and Excel behavior unchanged. No schema change, data copy, CSV work, global reset, theme or scale migration, continuous tab sync, accounts or cloud services.

### Implementation artifacts

| Path | Proposed change |
| --- | --- |
| `routes/user_profile.py`, `templates/error.html` | Add read-only `GET /configuration` on `user_profile_bp`. Limit retry to this page’s read failure. Remove unused settings reads from Profile. |
| `templates/configuration.html`, `templates/base.html`, `templates/user_profile.html`, `templates/welcome.html` | Add the page and navigation link. Move the four editors. Link Profile and Configuration both ways. Include Configuration in the erase warning. |
| `static/css/navbar.css`, `static/css/pages-user-profile.css` | Test compact navbar spacing. Share the page bundle and close the vacated grid space. Retain eight global and ten distinct page bundles. |
| `static/js/modules/user-profile-settings.js` → `static/js/modules/configuration.js` | Move week, learning and fatigue bindings into the new page entry. Coordinate the four groups’ independent statuses, recovery and navigation. |
| `static/js/modules/measurement-settings.js`, `static/js/modules/user-profile.js`, `static/js/modules/user-profile-forms.js` | Keep the versioned shared units entry as sole selector binder. Remove moved Profile bindings. Protect drafts, handle old fragments and retain review and units refresh. |
| `docs/product/APP_FLOW.md`, `docs/product/DESIGN_BRIEF.md`, `scripts/smoke_packaged_app.py` | Update active navigation, calendar, advice and units guidance. Check the new route and module in the packaged app. |
| `tests/test_user_profile_routes.py`, `tests/test_week_start.py`, `tests/test_measurement_units.py`, `static/js/modules/__tests__/configuration.test.js` | Move rendered settings assertions. Add route isolation and deterministic save, verification and browser storage tests. Keep Profile review and shared units tests. |
| `e2e/fixtures.ts`, `e2e/week-start-fixture.ts`, existing specs named below | Add route and selectors. Move all `weekChoice` callers and the units helpers `choice`, `choose` and the settings tab in `switchFromOtherTab`. Keep end-to-end checks on consumer pages. |
| `e2e/profile-frame.check.ts`, `e2e/configuration-frame.check.ts`, `e2e/scripts/run_frame_check.py` | Measure Profile without the fatigue panel. Register Configuration and check its live fatigue readout, alignment and overflow. |
| `e2e/visual.spec.ts`, `e2e/visual-helpers.ts`, `e2e/__screenshots__/`, `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`, `docs/test_inventory/` | Extend coverage and verify each page’s end. Update only reviewed visual references and manifests. Regenerate test inventory. |

### Implementation sequence

1. **Establish two starting states.** Use a fresh isolated runtime and browser without the `user-profile.spec.ts` setup that posts demographics, lifts and preferences. Check defaults before any writes. Separately exercise a populated #898 installation with Imperial, Saturday, Suggest with related lifts and enabled logged-only fatigue over four weeks. Use throwaway fixtures throughout.
2. **Read the settings.** Pass one `DatabaseHandler` context to `get_week_start`, `get_measurement_system`, `get_calibration_settings` and `get_fatigue_context_settings`. Reuse `WEEK_STARTS` and `week_label`. Configuration skips coverage and the review dashboard. On read failure use `get_logger` and the shared HTTP 500 template with a retry link and no editors. Keep Profile’s `measurement_system` for base template formatting. Keep `bindCalibrationReview(referenceLifts, refreshLiftCoverage)` on Profile.
3. **Move the controls together.** Extend `base.html`, using `destination` for `nav-configuration`, a decorative bundled cog, visible label and server-rendered `aria-current`. Test 13 px link text, 4 px icon gap and 4 px side padding at 1360–1535 px on list and utility links. Preserve dropdown items, hit areas, compact scroll and mobile menu. Bring clipping or readability problems back for design review. Show General above Learned Calibration and Fatigue Context, stacking in that order as space narrows. Use labelled native controls, visible help, one polite status per group and persistent errors with keyboard-accessible recovery.
4. **Keep the existing writes.** Use `fetch-wrapper.js` with no retries or page-wide loading overlay. Preserve `success_response` and `error_response`. Avoid duplicate toast and live announcements. Validate transport status via the wrapper’s status helpers, envelope, types and echoed fields. Require both `week_start` and the matching server-generated `period_label`. Learning sends `mode` and `allow_related_exercise_learning`. Fatigue sends `enabled`, `context_source` and `context_period`. Units send only `measurement_system`. Follow the recovery flow below.
5. **Preserve links and drafts.** Handle initial Profile fragments and hash changes in the browser. Use history replacement for `#profile-week-start`, `#profile-measurement-system`, `#profile-calibration-form` and `#profile-fatigue-context-` with suffix `form`, `title` or `content`. Focus the matching Configuration target below the header. Keep review, lift and unknown hashes on Profile. **Review learned lifts** opens the Profile disclosure before focus. **Calibration settings** returns to the new section. Intercept in-app departures, including migrated links, while edits are pending or dirty. Offer to stay and recover. Never depend on an unload save. Recheck clean restored pages. Keep draft values and entry units intact through Back, visibility changes and `measurements:changed`.
6. **Verify the move and its reversal.** Run the gates below. On the same populated test database, reverse the page, bindings, navigation, help and test changes together. Reopen Profile with the latest choices. Keep #896 and #898 support and all data. Document the UI migration, parity evidence, upgrade, rollback and any failures in the implementation PR.

### Save recovery

Each group keeps its own confirmed state and request revision. Only one write per group can be active. Other groups stay usable. A stale read or reply cannot replace a newer result. The fatigue response never sets the weekly label.

1. **Before sending**, mark the affected group in tab-scoped `sessionStorage`. Store group identifiers only. Restore the warning on load and `pageshow`, including Back. When storage is blocked, preserve the marker on the current history entry with `replaceState`. If both mechanisms fail, keep it in memory, warn that leaving can lose the warning and offer an in-page check. On a return without reliable state, explain the limitation and treat displayed values as observations. Never infer a save from navigation.
2. **On a valid matching reply**, apply the confirmed values. On a standard HTTP 400 `VALIDATION_ERROR`, restore the previous values and dependent controls with a persistent explanation. Clear the marker for the settled request. A newer reply cannot resolve an earlier uncertain request.
3. **On timeout, server error, transport loss or malformed success**, show **Save unconfirmed** and pause only this group. **Check saved value** performs a fresh uncached GET under `/api/user_profile/` for `measurement_system`, `calibration_settings` or `fatigue_context_settings`. Week start is POST-only. Read `GET /configuration` uncached and inspect the rendered week and label in a detached document so other edits survive. A fresh page load after other saves settle also works. Validate the response before displaying it. A failed check retains the warning and offers **Check again**.
4. **After a successful fresh read**, show the value as **Currently stored**, even if it matches the attempted change. Explain “An earlier save may still finish and replace this value.” Offer **Check again** or **Resume editing** immediately. Resuming acknowledges the warning, unlocks that group and uses the observation as the next editing baseline. It sends no POST and makes no claim about the previous write. Retire the acknowledged pause marker and keep the late-write caution visible for this visit. Only a deliberate new edit writes. Neither elapsed time nor repeated reads prove server completion.

### Revised state transitions

Browser names denote `e2e/<name>.spec.ts`. The JS cases live in `static/js/modules/__tests__/configuration.test.js`. Exercise recovery against real persistence with controlled request and response delivery.

| Start state → event | Observable result | Tests |
| --- | --- | --- |
| Empty → Profile → Configuration → reload | Zero rows in `user_profile`, `user_profile_preferences`, `user_profile_lifts`, `user_calibration_settings` and `fatigue_context_settings` before and after each GET. Monday, Metric, learning off, fatigue off, both sources and this week. No POST or Configuration dashboard request. | `tests/test_user_profile_routes.py`, isolated fresh browser smoke, `smoke-navigation` |
| Read fails → retry | No writable defaults. Only Configuration errors offer its retry link. Restored choices appear on success. Profile survives failure of separate advice getters. | `tests/test_error_page_contract.py`, `tests/test_user_profile_routes.py` |
| Populated install → upgrade → Configuration → edit age on Profile → Configuration → restart → switch units → rollback | Preserve all choices, unrelated records and timestamps. Exactly one editor per group on Configuration, zero on Profile until rollback. One units POST. | `user-profile`, `measurement-units`, `tests/test_measurement_units.py`, packaged smoke |
| Fatigue off → Sunday → Saturday → Monday | Disabled option follows the confirmed week. Dates and demographics timestamp stay intact. Test local midnight, adjacent days and both ends of each span. | `tests/test_week_start.py`, `fatigue`, `progression`, `workout-log` |
| Slow week save → second selection → concurrent fatigue save finishes in either order | One week write. Label stays tied to the week result. Focus and unrelated controls remain usable. | JS, `user-profile` |
| Each group → validation rejection → intentional retry | Only rejected values and dependent controls roll back. Error outlasts toast. Retry saves once and survives reload. | JS, `user-profile`, `measurement-units`, `learned-calibration`, `fatigue-context` |
| Delayed POST → timeout → read old value → reload or Back → late commit → check again | Warning survives return. First observation never confirms the save. Later check shows the new value. No replay. Include the week page read. | JS, `browser-navigation-state`, `user-profile` |
| POST never arrives or commits with lost or malformed reply → check fails → check succeeds → resume | Keep unrelated edits usable. Offer resume even when the old value persists. Confirm no write until a deliberate edit. Repeat with storage blocked and verify fallback warnings. | JS, `browser-navigation-state`, `measurement-units` |
| Draft or pending save → navigate → change units in another tab → return | Preserve physical meaning and dirty fields. Recheck clean pages. Keep unit formatting, entry, Plan → Log, progression steps and both Excel modes consistent. | `measurement-units`, `browser-navigation-state`, `workout-plan`, `tests/test_measurement_units.py` |
| Old bookmark → Configuration → Back → Plan lift link | Visible focus, no history loop, original lift still reachable. | `browser-navigation-state`, `workout-plan` |
| Suggest with related enabled → Off → Suggest | UI clears and disables related while off. API omission preserves the flag. Keep records and `min_sessions_for_related`. | `learned-calibration`, `tests/test_strength_calibration.py` |
| Off → review → promotion conflict or lost response → return | Preserve a newer draft. Verify promotion before refreshing lift, insights and coverage. Both links remain usable. | `profile-review-state`, `user-profile`, `tests/test_calibration_integration.py` |
| Reset all or remove last ignored pair → log qualifying sets for same exercise | Cancellation or failure preserves records. Success restores empty state and focus. Records can return without stale entries. | `profile-review-state`, `learned-calibration` |
| Enable fatigue → change source and window → disable → reopen → enable | Keep choices, learning and scoring. Only the advisory block changes in single and batch estimates. | `fatigue-context`, `progression`, `tests/test_fatigue_context.py` |
| Full snapshot → program restore → cancel erase → confirm erase | Snapshot includes choices. Restore and cancellation preserve them. Erase returns defaults. | `tests/test_auto_backup.py`, `tests/test_erase_data_guard.py`, `program-backup`, `erase-flow` |

### Expected implementation gates

These checks apply to future implementation. This planning PR changes documentation only and requires no tests.

1. **Frame evidence.** This supersedes the instruction in [Verification](VERIFICATION.md#coverage-that-is-easy-to-lose) and Plan v1 to update integrated review probes. Keep the historical #736 files, including `routes.cjs`, byte for byte. Put the live fatigue readout assertion in `e2e/configuration-frame.check.ts`. Before registration, identify a reachable implementation revision serving Configuration with a measured geometry defect, such as controls overflowing a narrow panel. Pin its real commit in the frame registry when available. Require the check to fail on that defect with HTTP 200, then pass on the fixed candidate. A pre-split 404 or missing ref cannot qualify. Run the registered frame checks, `tests/test_frame_routes_runner.py` and `tests/test_workout_log_frame_runner.py`.
2. **Contracts and inventory.** Add the Configuration retry presence and unrelated absence checks in `tests/test_error_page_contract.py`. Add the page to the one-header and one-navbar-stylesheet list in `tests/test_css_wp4_4_navbar_contracts.py`. Preserve its exact 40 total and 36 unlayered rule checks unless reviewed CSS changes the counts. Document the selector delta and pin measured totals if so. Extend `tests/test_{axe,css_cascade,visual_selector,visual_capture}_contracts.py` without weakening guarantees. Keep `tests/conftest.py`, schema and `EXPECTED_BLUEPRINTS` unchanged. After frame registration and test edits, regenerate with `scripts/generate_test_inventory.py` and run `--check` because pytest parametrizes over `frame.ROUTES`.
3. **Full suite.** Use `/verify-and-polish` with `/verify-suite` for full pytest including `tests/test_app_factory.py` and full Chromium. Run locally in serial on isolated databases. Run every changed spec and all transition cases explicitly, including `measurement-units` and `profile-review-state`. Include `validation-boundary`, `error-handling`, `empty-states`, `summary-pages`, `volume-progress`, `fatigue-stage4-smokes` and `ui-hardening`. Run backup and erase on separate fresh seeds. Record an isolated result for any recurrence of the historical `program-backup.spec.ts:79` flake. Run `npm run test:js`, TypeScript and the pyright baseline diff separately.
4. **Navigation and accessibility.** Run `smoke-navigation`, `nav-dropdown`, `accessibility` and `dark-mode`. Extend the axe route register and menu order, positional and glyph checks. Apply the [width matrix](VERIFICATION.md#coverage-that-is-easy-to-lose) at scales 6 and 8 in both themes with Scientific labels. Check zoom, keyboard, pointer, focus, disabled controls, status announcements, errors, scroll, open-menu resize and utility hit testing manually. Navbar failures block.
5. **Visual evidence.** Run seven-surface Stylelint and lint the changed page bundle. Run `profile-native-geometry` and full `PW_VISUAL_SEED=1` Windows and Linux visual matrices, including Configuration at 375, 768 and 1440 px in both themes and Deep Gate Visual (Linux). Preserve two mobile Profile segments per theme and verify that the last one includes the end of the review panel. Check the final Configuration status separately. Coordinate #895 and #898’s outstanding Linux references including Profile before overlapping updates. Obtain separate approval. Review expected, actual and diff images. Preserve thresholds, masks, exemptions and retries. A retry-only green remains unresolved. Update reviewed manifests by hand and counts in `tests/test_css_wp4_4_a_baseline_contracts.py`, then rerun contracts and comparisons.
6. **Release evidence.** Run the actual packaged smoke for the page and module. Existing pytest references to the script cannot establish this. Complete manual upgrade and rollback, then `code-reviewer`, `unslop-reviewer`, any additional [diff-based gates](../ai_workflow/QUALITY_GATE.md) and `/handover`. Report failures and attach the migration and visual evidence.

---

## Sign-off

- [x] Gate 0 completed with owner choices A / A / B.
- [x] Every finding has a proposed disposition.
- [x] Agent provenance complete, including continuity and the evidence-gap entry.
- [x] [Owner approved Plan v2 at Gate 1](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/899#issuecomment-7662571791).
- [x] Ready to implement.

**Implementation authorized separately.** Visual reference changes and merge still require owner approval.

## See also

[Council procedure](../../.claude/commands/council-plan.md) · [Plan review template](../ai_workflow/PLAN_REVIEW_TEMPLATE.md) · [Quality gates](../ai_workflow/QUALITY_GATE.md)
