# Accessibility exception register

Named, owner-visible accessibility debt found while making the a11y suite honest
(Testing Strategy Phase 2, [`PLANNING.md`](PLANNING.md)).

Nothing here is a silent pass. There are two sections, and they record opposite things:

- **[Unasserted contracts](#unasserted-contracts)** (X1–X6) — something a test **could** assert but
  deliberately does not. A row exists because asserting it today would either force a production
  change that owner decision 4 does not authorize, or would assert behavior the app never shipped.
- **[Axe register](#axe-register)** (X7–X17; X8, X11, X12, X13 and X17 are resolved) — WCAG findings and their resolution history.
  These *are* asserted: `AXE_REGISTER` in [`e2e/accessibility.spec.ts`](../../e2e/accessibility.spec.ts)
  pins each surface's exact node count, so a violation can neither grow nor disappear unnoticed.
  What each row records is why the defect is not **fixed** here.

Rows keep their history after they are resolved and name the PR that closed them.

## Unasserted contracts

| # | Surface / selector | Rule | Finding | Why not asserted | Disposition |
|---|---|---|---|---|---|
| **X1** | `#routine-env`, `#routine-program`, `#routine-day`, `#exercise` (and the `.wpdd` dropdowns) | WCAG 4.1.2 Name, Role, Value | An invalid required field carried **no `aria-invalid`**; the attribute appeared **zero** times across `templates/`, `static/js/` and `static/css/`. Assistive tech was told *that* something was wrong — the toast is `role="alert" aria-live="assertive"` and focus moves to the control — but never *which* control. | Could not be asserted first: no honest test can demand an attribute that does not exist yet, and axe had nothing to evaluate. The owner granted a **named Decision-4 carve-out on 2026-08-14** — defect established by inspection, regression assertion written alongside the fix. | **RESOLVED — shipped in #364** (`ebfa716`, Packet E). Set and cleared at the sites that own `.is-invalid-required`. On `#exercise` it lands on the `.wpdd-button`, not the native select, which is `aria-hidden="true"`. Asserted by the existing `accessibility.spec.ts` "error states are not color-only" node — no test node added. Packet D cross-checks the fix from the other side: `state:validation-error` reports no new rule, so the attribute is valid everywhere it is now applied. |
| **X2** | `.is-invalid-required` vs `.is-invalid` | — | The app marks required-field errors with the custom class `.is-invalid-required` (`workout-plan-add-exercise.js`), while Bootstrap's `.is-invalid` is used only for scored-value validation on log inputs (`ui-handlers.js`). The old a11y test looked for `.is-invalid` and so could never have matched the required-field surface. | Not a rename but a **restyle**. Bootstrap's `.form-select.is-invalid` adds `--bs-form-select-bg-icon` **and `padding-right: 4.125rem`**, which would put a second icon beside the existing caret and shift layout on the three narrow side-by-side cascade selects. The two classes also mark genuinely different states, and WP4.4-d2 certified these exact selectors (C42–C49, [`CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md`](../CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md)). R1 never bit: no committed capture induces the invalid state, so the risk was live rendering, not baselines. | **DECLINED by owner 2026-08-14. Do not re-propose.** |
| **X3** | `.selection-field.has-validation-error label`, `.cascade-dropdown-wrapper.has-validation-error label` | WCAG 1.4.1 Use of Colour | The *field-level* error signal is colour + box-shadow + a shake animation only. The label turns red; nothing else about the field changes. | The **page-level** signal is not colour-only — a toast names the missing field and focus moves to it — so the shipped behavior satisfies the contract the test asserts. Strengthening the field-level signal is a design change. | Covered at page level by `accessibility.spec.ts` "error states are not color-only". |
| **X4** | `accessibility.spec.ts` "text remains readable when zoomed 200%" | WCAG 1.4.4 Resize Text | The test sets `body.style.zoom = '2'` and asserts a container is still visible. That is not real browser zoom and cannot detect reflow or clipping. | A genuine SC 1.4.4 check needs viewport-scaling work — a redesign, not an assertion repair. | Annotated in the spec. Left weak, deliberately. |
| **X5** | `accessibility.spec.ts` touch targets | WCAG 2.2 SC 2.5.8 / 2.5.5 | The floor asserted is **32 px**, not 44 px. | SC 2.5.8 (AA) requires 24×24; the 44×44 figure is SC 2.5.5, which is **AAA**. 32 px is this app's deliberate, declared floor in three route bundles. Raising it is a product decision and would red multiple bundles. | Intentional. AA-conformant. |
| **X6** | `static/js/darkMode.js` `.theme-animating` | — | **A regression with a named cause, not a mechanism the app never shipped.** The rule `html.theme-animating, html.theme-animating *, …::before, …::after { transition: none !important; animation: none !important; }` lived in `static/css/styles.css` and was deleted by **`ee82643`** ("chore(redesign): P10 remove legacy CSS sources", 2026-04-23) while `darkMode.js` was left intact. The class matched nothing for four months, so `theme-dark.css`'s unconditional `transition: all 0.3s` ran on every switch — measured at **`0.3s`** on `body`, against `0s` once restored. | The original entry blocked this on rule R1. **That was false.** Visual specs never click the toggle — `visual-helpers.ts` sets the theme in an init script, so `applyTheme` runs with `animate=false` and the class is never added — and `prepareForScreenshot()` already injects `transition-duration: 0s !important` before every capture. No capture could move. | **RESOLVED — shipped in #365** (`a49da8d`, Packet F). Restored into `motion.css`, which already owns global transition suppression; `theme-dark.css` is digest-pinned and `a11y.css` has a pinned `!important` count. Both halves of the CSS/JS pair are contract-pinned, since the failure mode was the two drifting apart. `setThemeAndSettle` is deliberately retained — it still guards the 0.2s `!important` dark form-control transition. |

## Axe register

Standards-based `@axe-core/playwright` 4.14.0 scan, WCAG conformance tags only (`wcag2a`,
`wcag2aa`, `wcag21a`, `wcag21aa`, `wcag22aa`); axe's `best-practice` tag is excluded because it
encodes axe's house style rather than a standard. Coverage is 11 routes × 2 themes plus three
deterministic states, all in `e2e/accessibility.spec.ts`, which runs in the **required** functional
gate.

Every row below is a real defect. **None was fixed by Packet D, by owner decision of 2026-08-14:**
Packet D takes the explicit-exception path — axe still executes every WCAG rule, and each existing
violation is pinned by surface, rule id and exact node count rather than suppressed. The
colour/token rewrite and the two-platform visual re-baseline are ruled out for that arc, and the
production corrections for X7–X13 and X15 were recorded as **owner-deferred**, not declined and not
blocking.

**Four of those deferrals have since been fully taken up.** The Summary and Fatigue redesign resolves X8. X11, X12 and X13 shipped in **#393** as the
accessibility labelling packet: all three are WCAG 4.1.2 naming defects fixable by attribute alone,
which is what kept them clear of the colour/token and re-baseline exclusions. `select-name`,
`label` and `aria-prohibited-attr` no longer appear in `AXE_REGISTER` at all. X7 has also been
partially remediated by the 2026-08-27 dark-palette work; its remaining route-specific findings stay
registered below.

That is a scope decision, not a verdict on the defects. Owner decision 4 authorizes a production
change only as its own packet with migration notes, and the contrast rows are additionally bound by
standing rule **R1** — no required check measures visual output, so a token fix would stale 66 win32
+ 66 linux captures with CI green.

**Measurement note — dark counts require document-wide settlement.** The merge-time Packet D
reconciliation raised `volume_splitter:dark` from 2 to 3 and `fatigue:dark` from 4 to 6, attributing
the extra nodes to #365's restored transition suppression. That direction was wrong: the body-only
`setThemeAndSettle` helper could return while descendants were still transitioning, so 3 and 6 were
non-final paint. Two subsequent 114-test stress runs exposed the mistake. Waiting on
`document.getAnimations()` still returned too early (7/114 failures); holding a document-wide
computed-paint signature, including pseudo-elements, stable made the final readings reproduce as
**2** and **4** in every repeat before the 2026-08-27 palette work. The follow-up dark action and
Body Composition palette then reduced the affected route counts deliberately; `/volume_splitter`
dark was clean at that stage, while `/fatigue` dark still had four findings. `/weekly_summary` and `/session_summary`
dark reached 0 through the shared ink ramp alone and were confirmed against a control run on
`main`, where both still reported their registered single node. The required source contract still pins the
settlement scope. Re-measuring with a body-only or transition-list-only helper can disagree by design.

**2026-10-19 — axe 4.14 upgrade, PR #524.** The [upstream release](https://github.com/dequelabs/axe-core/releases/tag/v4.14.0)
enables `label-content-name-mismatch` by default. The [original PR run](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/39181118853)
reported this rule on six buttons across nine registered surfaces: four buttons on
`workout_plan:{light,dark}` and both plan states, plus each summary's export button on
`weekly_summary:{light,dark}`, `session_summary:{light,dark}` and `state:populated-table`.
Every pre-existing rule and node count was unchanged. Six `aria-label` corrections now include
the visible button wording; visible text and actions are unchanged. The full Chromium
`accessibility.spec.ts` passed **38/38**, with retries disabled and the isolated functional seed,
including all 11 routes in both themes and all three states. `tests/test_axe_contracts.py`
passed **8/8**. `AXE_REGISTER` is unchanged: no rule was disabled, excluded or newly tolerated.
The package and runtime engine pins advance together to 4.14; X17 records the repaired defect.

**Workout Plan redesign (#736).** The Plan uses native selects for catalog filters and
retains the enhanced exercise picker. The redesigned surfaces and the updated light estimate
caption clear the registered Plan contrast findings. The Chromium readings below give the
previous and current node counts for every affected rule.

| Registered surface | `aria-allowed-attr` | `aria-hidden-focus` | `color-contrast` |
|---|---:|---:|---:|
| `workout_plan:light` | 5 → 1 | 14 → 2 | 6 → 0 |
| `workout_plan:dark` | 5 → 1 | 14 → 2 | 1 → 0 |
| `state:modal-open` | 5 → 1 | 0 → 0 | 7 → 0 |
| `state:validation-error` | 5 → 1 | 14 → 2 | 5 → 0 |

**Summary and Fatigue redesign ([#756](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/756)).**
The registered light Weekly and Session Summary scans each went from four contrast findings to zero.
The light populated-table state and the dark Fatigue route also went from four to zero. The two
dark Summary scans caught a separate regression on the empty-plan link. Applying the primary ink to
the underlined link cleared that finding on both routes. The populated production scans on all
three routes also passed in both themes. [Design and measurement record](../summary_fatigue_redesign/PLANNING.md)

**Body Composition and Backup redesign (#736).** On the isolated functional fixture, the
whole-document light scan for each route went from two contrast findings to zero. Both dark
scans remained clean. A second run on a fresh database confirmed all four entries. Populated,
empty and interactive states have separate frame coverage.
[Design and measurement record](../body_backup_redesign/PLANNING.md)

| # | Surface / selector | Rule | Finding | Registered as | Disposition |
|---|---|---|---|---|---|
| **X7** | Route/theme pairs registered with `color-contrast`; `/progression`, `/workout_log`, `/workout_plan`, `/weekly_summary`, `/session_summary`, `/fatigue`, `/body_composition` and `/backup` are clean in both themes. Dark `/volume_splitter` and `/user_profile` are also clean | WCAG 1.4.3 Contrast (Minimum) | Muted greys and the default link blue fall under 4.5:1 against several surfaces. Measured light examples remain `.stat-label` **2.56:1** (`#94a3b8` on `#ffffff`) and `.step-link` **4.3:1** (`#0d6efd` on `#f8fafc`). The first 2026-08-27 shared dark-palette correction cleared the repeated insights-tile labels on `/user_profile`, reducing that dark route from **80** nodes to **2**, and reduced `/workout_plan` dark from **7** to **6**. The follow-up muted action ramp reduced `/workout_plan` dark again from **6** to **1** (leaving `label[for="routine-env"]` at that point), while the dedicated Backup Center palette reduced `/backup` dark from **2** to **0**. The next follow-up removed all **4** `/body_composition` dark findings through readable page-owned copy/chart surfaces and all **2** `/volume_splitter` dark findings through the muted success-action ramp. The Workout Log pilot cleared the two light-theme action findings. The earlier Workout Log soft-tone pass cleared all **3** of its dark findings through calmer action colors and readable route-owned guidance text. The muted action ramp then cleared the two reset-action buttons that an earlier draft of this packet still recorded, so `/user_profile` dark finished at **0**, down from **80**. The brighter shared dark ink ramp also cleared the single remaining node on each summary page — `/weekly_summary` and `/session_summary` dark both went **1** to **0** — even though neither route bundle was edited; that is the shared `--ink-2` / `--ink-3` lift reaching them, and it was measured, not predicted. `/user_profile` light remains the worst surface at **84** nodes. At that point both Summary pages were clean in dark and reported **4** nodes in light. The Summary redesign cleared all four on each route. The Workout Plan redesign (#736) cleared the remaining Plan contrast findings in both themes and both registered Plan states. | `color-contrast`, exact node count per route per theme; the clean dark routes are explicit empty lists | **PARTIALLY REMEDIATED.** The Plan, Summary, Body Composition and Backup contrast findings are resolved in #736. The other registered findings remain owner-deferred. |
| **X8** | `/fatigue` dark, including the subtitle, period label, empty-state text and Workout Plan link | WCAG 1.4.3 Contrast (Minimum) | The shared bundles originally produced four contrast findings at settled paint. An earlier reading of six included two transitioning elements. The light route was already clean. The redesign uses theme-aware text and link colors in the Fatigue component styles. | Historical `color-contrast` ×4 on `fatigue:dark`. Both route/theme entries now require zero. | **RESOLVED in [#756](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/756).** Both registered route scans and both populated production scans passed. |
| **X9** | `#exercise_button` | WCAG 4.1.2 Name, Role, Value | `workout-dropdowns.js` sets `aria-activedescendant` on the enhanced exercise picker's button. The implicit button role does not allow the attribute. | `aria-allowed-attr` ×1 on `workout_plan:{light,dark}`, `state:modal-open` and `state:validation-error` | **PARTIALLY REMEDIATED IN #736.** Native filters remove the four other findings. The remaining picker defect is owner-deferred. |
| **X10** | `#exercise.wpdd-native` | WCAG 4.1.2 Name, Role, Value | `workout-dropdowns.js` sets `aria-hidden="true"` on the hidden native select behind the exercise picker and leaves it tabbable. | One of the two `aria-hidden-focus` nodes on `workout_plan:{light,dark}` and `state:validation-error`. X15 accounts for the other node. | **PARTIALLY REMEDIATED IN #736.** Native filters remove twelve findings. The remaining picker defect is owner-deferred. |
| **X11** | `/progression` `#exerciseSelect` | WCAG 4.1.2 Name, Role, Value | The control the entire page is driven by has no `<label>`, `aria-label` or `aria-labelledby`. Its visible heading ("Select Exercise to Progress") is an `<h4>` with no programmatic association. | was `select-name` ×1 on `progression:{light,dark}`; both keys are now `[]` | **RESOLVED — shipped in #393.** The `<h4>` took `id="exerciseSelectLabel"` and the select an `aria-labelledby` pointing at it, so the accessible name is the visible heading rather than a duplicated string. `/progression` is now clean in both themes — the first route besides `fatigue:light` to register an empty array. Attribute-only: all 6 win32 `progression-*` captures byte-matched with no re-baseline. `tests/test_css_cascade_contracts.py:406` pins `id="exerciseSelect"` as a literal substring, so the new attribute was appended after it rather than reordering the tag. |
| **X12** | `/volume_splitter` `.form-range.volume-slider[data-muscle]` (all 18) | WCAG 4.1.2 Name, Role, Value | Every muscle slider is unlabelled. The muscle name is rendered as adjacent text, never associated. The page is almost entirely a form, so this is the single largest functional loss in the app for a screen-reader user. | was `label` ×18 on `volume_splitter:{light,dark}`; both rows are now `color-contrast` only | **RESOLVED — shipped in #393.** `createSliderRow()` gives the `.muscle-name` span an id and points the range input's `aria-labelledby` at it. Deliberately **not** a `for=` on the wrapping `<label>`: that label also contains the live `.current-value` pill, so the association would name the slider "Neck 12" and mutate the name on every drag. Ids are keyed on the render index, which `renderSliders()` makes unique by construction. **Advanced mode was verified separately:** it renders 32 sliders through the same `createSliderRow()`, and an A/B there took `label` ×32 to zero. Measured via `?mode=advanced` with no interaction, its default paint is `color-contrast` ×2 — **identical to basic**, so advanced mode contributes no violation of its own and the register loses nothing by scanning the default paint. What is genuinely unscanned is the *post-Calculate* state, recorded as **X16**. |
| **X13** | `/workout_log` `.btn-group` | WCAG 4.1.2 Name, Role, Value | A `div` carries `aria-label` with no `role` to hang it on, so the name is discarded. | was `aria-prohibited-attr` ×1 on `workout_log:{light,dark}`; both rows are now `color-contrast` only | **RESOLVED — shipped in #393, by removing the name rather than by adding a role.** Three fixes clear this node identically and all were measured: deleting the element, `role="group"`, and dropping the `aria-label`. **Deletion was preferred on review and rejected by measurement** — the element is empty (`childElementCount` 0, a `0×0` rect, referenced by no JS, CSS or test), but as `display: inline-flex` it still generates a line box, so removing it shortened the page `1440×1095` → `1440×1074` and failed all six win32 `workout-log-*` captures on a size mismatch, which no pixel threshold can absorb. **A 0×0 `getBoundingClientRect()` is not evidence that a node contributes no layout.** Between the two remaining options the name was dropped, because `role="group"` would announce a named group of export controls that do not exist: `GET /export_workout_log` is implemented and tested but bound to no UI at all ([`docs/product/APP_FLOW.md`](../product/APP_FLOW.md) §Known discrepancies). **The honest fix is the missing export button, which is a product gap, not an accessibility one** — binding it makes the group real and non-empty, and would carry the 12-capture re-baseline that deletion also needs. |
| **X14** | The three deterministic states | — | `state:modal-open`, `state:validation-error` and `state:populated-table` are scanned in **light only** — the matrix the plan approved ("11 routes × 2 themes + 3 deterministic states"). Dark contrast for these same *surfaces* is covered by the route scans; what is not covered is dark contrast of the state-specific chrome (modal body, toast, injected rows). | Not registered — this row records the boundary itself | Intentional. Widening it doubles the state scans for the required gate; raise it with the runtime budget in [`PLANNING.md`](PLANNING.md) §6. |
| **X15** | `/workout_plan` `#vpDrawer` (Volume targets) | WCAG 4.1.2 Name, Role, Value | The collapsed drawer carries `aria-hidden="true"` while its contents remain focusable. | One of the two `aria-hidden-focus` nodes on `workout_plan:{light,dark}` and `state:validation-error`. X10 accounts for the other node. | **OWNER-DEFERRED 2026-08-14.** The redesigned drawer retains this finding. |
| **X16** | `/volume_splitter` `div[aria-label="Volume distribution table"]` — the results-table wrapper, **after Calculate**, in **both** modes | WCAG 2.1.1 Keyboard | The results table scrolls (`.volume-insights-panel .tbl-wrap` takes `overflow: auto` and a `max-height` in `pages-volume-splitter.css`) but contains no focusable descendant, so a sighted keyboard-only user cannot scroll it. The wrapper already has `role="region"` and a name, which gives landmark navigation but **not** keyboard scrolling. **Scope, measured rather than derived:** of the 13 `.tbl-wrap` instances in `templates/`, computed `overflow-x` at 1440×900 is `auto` on **four** — both `/volume_splitter` wrappers (`pages-volume-splitter.css:844-854`, which also give them a `max-height`), `/workout_log`, and `/body_composition` (`.bc-table-wrap`, `pages-body-composition.css:281`) — and `visible` on the other nine, which `.tbl-wrap--full` (`layout.css:1104-1108`) resets. All 13 carry `role="region"` + `aria-label` and none carries `tabindex`. Only the results wrapper currently *overflows*, because only it pairs a scrolling overflow with a bounded `max-height`. | **Not registered, deliberately.** The route scan is a bare `goto` and `.results-section` ships `d-none` until `calculateVolume()` runs, so no registered surface reaches this state in either mode. Registering it was reviewed and **rejected**: an `AXE_REGISTER` entry pins the *whole* findings list, so it would drag in `color-contrast` nodes that are data- and viewport-dependent — the count follows the muscle list and the `max-height: min(45vh, 430px)` at `pages-volume-splitter.css:849`, so a taller viewport stops the overflow and a seed change moves the contrast. Pinning that would make the register red for reasons with no accessibility content, inverting its own drift rule. | **Found while fixing X12, and initially mis-attributed by me to advanced mode.** A four-way control settled it (all light theme, fresh load each): basic default and advanced default both read `color-contrast` ×2 and nothing else; basic+Calculate reads ×3 + `scrollable-region-focusable` ×1; advanced+Calculate reads ×4 + ×1. **The axis is Calculate, not mode.** The extra contrast nodes are `#save-activate-volume` and `#export-volume` — buttons the calculation reveals — **not** the results cells. A second latent instance sits beside it: `.volume-history-section .tbl-wrap` (`max-height: 260px`) is silent only because the functional seed saves no volume plans. Fix is one pixel-neutral attribute (`tabindex="0"` on wrappers that already have role and name) and would ship unasserted, since no registered surface reports the rule — so fix and coverage belong in one owner-gated packet, the way X1 was done. |
| **X17** | `/workout_plan` `.btn-export-excel`, `#generate-plan-btn`, `#clear-filters-btn`, `#clear-plan-btn`; `/weekly_summary` and `/session_summary` `.btn-export-excel` | WCAG 2.5.3 Label in Name | The explicit accessible names omitted or interrupted the visible button wording, such as "Export All Tables" being named "Export workout plan to Excel". axe 4.14 enables detection of this existing defect by default. | Never tolerated: `label-content-name-mismatch` failed the unchanged exact register on nine route/theme/state surfaces before the repair. | **RESOLVED by the PR #524 repair, 2026-10-19.** Six `aria-label` edits put the visible wording first, retaining Excel/export context and the entire-plan warning. The full accessibility spec passes with axe 4.14 and the previous register unchanged. |

### Why `aria-hidden-focus` is absent from `state:modal-open`

While the modal is open, axe's `focusable-modal-open` check returns `undefined`. The
`#exercise` and `#vpDrawer` findings go into `incomplete` and the register reads
`violations` only. `state:validation-error` runs with the modal closed and reports both nodes.

## Rules for this file

1. A row is not a licence to weaken an assertion. Assertions stay as strong as the shipped behavior
   allows; the register records what shipped behavior does *not* cover.
2. A row marked **Owner decision needed** must not be fixed as a side effect of another packet; it
   needs an explicit decision first. X1, X2 and X6 all carried that requirement and were decided on
   2026-08-14 — X1 granted a named Decision-4 carve-out and shipped, X6 restored and shipped, X2
   declined. X7–X13 and X15 were decided on the same day as **owner-deferred**: real defects,
   measured and pinned, whose production fixes were out of scope for that arc. X11, X12 and X13
   were later taken up and shipped in #393. X8 was resolved in #756. The outstanding parts of X7, X9, X10 and X15 remain deferred.
3. A resolved row stays, with its resolution recorded. Deleting one loses the reason the gap
   existed, which is what makes a repeat detectable — X6 is the worked example: the mechanism was
   deleted once already and nothing noticed for four months.
4. **Do not cite rule R1 without checking it — and check it by running the captures.** X6 sat
   unscheduled behind an R1 claim that was falsifiable and false. Before deferring a change as
   baseline-affecting, confirm a committed capture actually reaches the state in question. X13 is
   the mirror case and the sharper one: there the R1 risk was *real* and a DOM measurement said it
   was not. **A geometry read in `page.evaluate()` is not the oracle; `visual.spec.ts` is.** Run the
   affected captures before claiming a change is pixel-neutral. The same holds for scope: X16's
   affected-site count was first written as 13 from a one-rule reading, then argued down to 2 from a
   careful cascade reading of `.tbl-wrap--full`. Reading computed `overflow-x` on every instance
   gave **4**, and neither derivation had predicted `/workout_log`. Measure the property, do not
   derive it from the stylesheets.
5. X7–X10 and X15 are pinned at exact node counts. If a count moves, the fix is to find out *why* —
   a new violation is a defect, and a vanished one means this file is stale. Editing `AXE_REGISTER`
   to make a red go away is the one thing that turns it back into a suppression list.
6. Every rule id tolerated by `AXE_REGISTER` must appear here as a code span.
   `tests/test_axe_contracts.py` enforces that in the required pytest gate. **A rule id whose only
   code span sits in a row marked RESOLVED does not satisfy this rule for a *new* registration.**
   Rule 3 keeps resolved rows forever, so `select-name`, `label` and `aria-prohibited-attr` now have
   permanent code spans here while appearing nowhere in the register. If one is ever registered
   again on some other surface, that gate would pass on the strength of a closed row — write the
   new row first. Detection is unaffected either way: the spec compares the *whole* violation list
   per surface, so an unregistered rule reds regardless of what this file says.
