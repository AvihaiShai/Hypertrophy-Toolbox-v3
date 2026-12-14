# Design Brief

*The visual system that actually ships — tokens, theming, typography, motion, and accessibility,
measured rather than assumed.*

The original Chromium capture at `d1efc93` covered **11 routes × 2 themes × 3 viewports**
(66 loads, all HTTP 200), plus reduced-motion and keyboard-focus passes. The #736 sections
describe the integrated product through `115650d37d3f86b3bcdce87978d3e9a7ef15eb35`.
The historical stylesheet census was taken at `46827e602551e4bb83d595439c6f58fa1d8ac2e0`.
The Motion section counts references in the revised stylesheets. Browser measurements identify
their own revisions.

For how the CSS is structured and how to add to it, see
[`../../.claude/rules/frontend.md`](../../.claude/rules/frontend.md) and
[`../CSS_OWNERSHIP_MAP.md`](../CSS_OWNERSHIP_MAP.md).

## Workout Log

The Workout Log uses a shared page frame with 16 px gutters on phones, 24 px from 768 px,
and 32 px from 1360 px. The empty state gives Import the indigo fill. Once exercises appear,
Import uses an outline and the exercise results take priority. Inter text uses weights 400,
500 and 600. Controls and thumbnails have an 8 px radius, cards use 12 px and status labels
use a pill. Fields have a 1 px `--ink-3` border on `--surface-2` in light and on `--surface-0`
in dark. Light and dark status colors and surfaces come from the same component tokens.

The record list uses one card column below 768 px and two from 768 px. Logged fields start
wrapped. Once fonts are ready, the script measures which cards can use one row. Four fields
wrap two and two, and five wrap three and two with RIR and RPE together. The fit updates on
width and saved-value changes. Opening an editor immediately reserves space below its field
row so the input and spinner buttons clear Details. With a draft active, pressing another
card's Details keeps the editor focused until release. A completed click saves the edited
row once and opens the chosen card. Dragging off Details leaves the draft active.
From 1360 px, the grouped table has a 1275 px minimum width inside its own scroll region.
Planned and Logged headings sit over their columns, and numeric values align with their
individual headings. The comparison mark has a 12 px track to the left of the logged value.
Wide values can use the space to the right and wrap within the field. The reference video
button sits beside the exercise name in the table and at the end of the name row on cards.
The Clear Log dialog uses the shared confirmation style. [Log styles](../../static/css/pages-workout-log.css) ·
[Field fitting](../../static/js/modules/workout-log.js#L300) ·
[Frame checks](../../e2e/workout-log-frame.check.ts) ·
[Ordinary interaction checks](../../e2e/workout-log-ordinary.check.ts)

## The shared frame

All eleven tool routes opt into an Inter frame with a maximum width of 2560 px, set by
`--ui-frame-max` and centred in wider windows. The cap is in CSS pixels, so app scales below
the default bring side margins back on a 2560 px screen. It uses
16 px gutters below 768 px, 24 px from 768 px and 32 px from 1360 px. At default app scale,
the frame reserves 16 px below the regular fixed header on phones and 24 px from 768 px.
The regular header is 56 px below 1360 px and 64 px from 1360 px. It compacts on scroll.

The frame starts at Inter 400 with 14 / 20 px body text. Titles use weight 600 at 20 / 28 px
below 768 px and 24 / 32 px from 768 px. The three Analyze routes, Body Composition and
Backup use 24 / 32 px titles at every width. The opt-in frame check allows visible text
sizes of 12, 14, 16, 18, 20 and 24 px and weights of 400, 500 and 600. Opaque surfaces and
thin borders define the ordinary panels. Named overlays and legacy components also use
elevation. [Shared layout](../../static/css/layout.css#L1674) ·
[Header](../../static/css/navbar.css) · [Title variants](../../static/css/components.css#L1) ·
[Frame checks](../../e2e/frame-check.ts#L171)

## Bundle structure and load order

The base template loads eight shared application bundles, the Bootstrap build and local
vendor sheets. Ten route bundles fill the page slot across the tool routes.

```
vendor/inter/inter.css → tokens.css → bootstrap.custom.min.css → vendor/fontawesome/css/all.min.css
  → base.css → layout.css → components.css → navbar.css → a11y.css
  → {% block page_css %}      ← this route's page bundle, if it has one
  → motion.css → theme-dark.css
```

The stylesheets are served from the application's origin. The original network capture
recorded zero external requests across its four page-load cases. The reference-video
interaction can load YouTube. Progression loads the vendored Flatpickr stylesheet before
its page bundle. Fatigue has no page bundle. Its heatmap styling comes from
`scss/_fatigue.scss`, compiled into Bootstrap. The error template leaves the page slot empty.

The cascade depends on the order above. `motion.css` and `theme-dark.css` follow page styles
and win source-order ties at equal cascade priority and specificity. [Base template](../../templates/base.html#L11) ·
[Bootstrap imports](../../scss/custom-bootstrap.scss#L90) · [Reference video](APP_FLOW.md#working-with-the-plan-list)

| Bundle | Lines | Role |
|---|---:|---|
| `tokens.css` | 516 | Design tokens and responsive bands |
| `base.css` | 79 | Body background and base typography |
| `layout.css` | 1,704 | Containers, grids, page scaffolding |
| `components.css` | 4,826 | Buttons, cards, tables, badges, fields and overlays |
| `navbar.css` | 251 | Navigation, its panels and utilities |
| `a11y.css` | 553 | Focus, scale capability, contrast and screen-reader affordances |
| `motion.css` | 91 | Transitions and the reduced-motion override |
| `theme-dark.css` | 459 | Shared dark-mode overrides |
| `pages-*.css` (10) | 4,363 total | Route-specific styling. Plan has 1,999 lines and Log has 145 |

---

## Color

The shared palette covers surfaces, text, selection and semantic states. The reference counts cover
application stylesheets and exclude comments and the compiled Bootstrap bundle.

| Token | Light | Dark | Role | `var()` refs |
|---|---|---|---|---:|
| `--surface-0` | `#eef1f6` | `#101419` | Page background / inset dark controls | 12 |
| `--surface-1` | `#f4f6fa` | `#192028` | Recessed / secondary surface | 63 |
| `--surface-2` | `#ffffff` | `#26313d` | Raised surface for cards, panels and navigation | 58 |
| `--ink-1` | `#0f1220` | `#f3f6fa` | Primary text | 120 |
| `--ink-2` | `#4a5170` | `#c3ccd7` | Secondary text, table headers | 129 |
| `--ink-3` | `#8a90a8` | `#96a2b1` | Tertiary text, hints | 43 |
| `--accent` | `#4c6ef5` | `#4c6ef5` | Single accent — indigo | 74 |
| `--accent-ink` | `#ffffff` | `#ffffff` | Text on accent | 6 |
| `--selection-highlight` | `#cfe2ff` | `#cfe2ff` | Opaque highlight for selected text | 6 |
| `--selection-ink` | `#212529` | `#212529` | Selected text | 6 |
| `--success` | `#10b981` | `#10b981` | Positive state | 3 |
| `--warning` | `#f59e0b` | `#f59e0b` | Caution state | 3 |
| `--danger` | `#ef4444` | `#ef4444` | Destructive / error | 8 |

The shared accent and semantic tokens keep their values in both themes. Migrated filled
primary actions use white on `--ui-primary` (#4263eb light, #5264ad dark). The danger outline
uses `--ui-danger` (#c0362c light, #f08a80 dark). Filled confirmations use white on
`--ui-danger-fill` (#c0362c light, #a84f49 dark). Pending and achieved badges have their own
theme-specific ink and fill tokens, and include text. Fields use `--ui-field-surface`, which
maps to `--surface-2` in light and `--surface-0` in dark. Legacy actions also use the
separate `--action-*` palette. [Theme values](../../static/css/tokens.css#L388) ·
[Shared controls](../../static/css/components.css#L4251)

### Elevation and glass

| Token | Light | Dark | `var()` refs |
|---|---|---|---:|
| `--shadow-neu-out` | soft dual shadow, `rgba(167,175,200,.35)` + white highlight | compact black shadow + subtle top edge | 12 |
| `--shadow-neu-in` | inset variant of the above | compact inset black shadow + inner outline | 6 |
| `--shadow-elev-1` | `0 1px 2px / 0 2px 8px rgba(15,18,32,.06)` | `0 2px 8px rgba(0,0,0,.28)` | 7 |
| `--shadow-elev-2` | `0 8px 24px rgba(15,18,32,.10)` | `0 12px 32px rgba(0,0,0,.38)` | 11 |
| `--calm-glass-bg` | `rgba(255,255,255,.55)` | `rgba(25,32,40,.94)` | 10 |
| `--calm-glass-border` | `rgba(255,255,255,.65)` | `rgba(185,203,224,.16)` | 13 |
| `--calm-glass-blur` | `18px` | `18px` | 9 |
| `--calm-glass-sat` | `180%` | `180%` | 8 |

Both neumorphic and flat elevation shadows are theme-aware. Dark mode uses compact black shadows
and a subtle top edge instead of opposing light/dark neumorphic lobes, keeping boundaries visible
without creating additional apparent surface bands.

The fixed navbar and its panels use opaque `--surface-2` in both themes. A 1 px `--ui-hairline`
edge separates the header from the page. The header has zero shadow and backdrop blur.

---

## Typography

| Owner | Stack | Applies to |
|---|---|---|
| `base.css` — hardcoded on `body` | `'Inter', Arial, sans-serif` | Body text and anything inheriting from it |
| `--font-sans` token | `Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif` | Shared components |
| Shared header, page frames and `--wpdd-font` | `Inter, sans-serif` | Navigation, migrated pages including Home, and the exercise picker |

`base.css` sets the body stack to `Inter, Arial, sans-serif`. Home uses Inter in the shared
page frame and page title. Navbar controls use Inter 500 at 14 / 20 px. The brand uses 16 px
at weight 600.

The application stylesheets reference `--font-sans` 13 times. Six references supply the
full fallback stack inline.

Inter is **vendored**, not fetched: `static/vendor/inter/inter.css` declares weights
400/500/600/700 at `font-display: swap`, pointing at seven `woff2` subsets — latin, latin-ext,
greek, greek-ext, cyrillic, cyrillic-ext, vietnamese — by relative path in the same directory. It
therefore resolves offline, so the fallback entries in the stacks above are a genuine fallback
rather than the normal offline state.

### Type scale

Seven legacy type tokens vary by viewport. The original capture recorded these values:

| Token | 390px | 1440px | 1920px |
|---|---|---|---|
| `--font-size-xs` | `0.6rem` | `0.65rem` | `0.7rem` |
| `--font-size-sm` | `0.65rem` | `0.7rem` | `0.75rem` |
| `--font-size-base` | `0.7rem` | `0.75rem` | `0.8rem` |
| `--font-size-lg` | `0.75rem` | `0.8rem` | `0.875rem` |
| `--font-size-xl` | `0.85rem` | `0.9rem` | `1rem` |
| `--font-size-2xl` | `0.95rem` | `1.05rem` | `1.125rem` |
| `--font-size-3xl` | `1.1rem` | `1.2rem` | `1.375rem` |

The base step is below `1rem` at every band. This is a deliberately dense, data-table-oriented
interface, not a reading interface.

`--font-size-xs` is **defined at all seven bands and referenced by nothing.**

---

## The responsive band system

This is the most distinctive thing about the system and the easiest to miss. `tokens.css` redefines
its sizing tokens inside **seven** width bands:

| Band | Range | Intent |
|---|---|---|
| HD | ≤ 1280px | Very compact |
| Laptop | 1281–1366px | Compact |
| Scaled laptop | 1367–1536px | Compact+ |
| HD+ | 1537–1600px | Medium compact |
| FHD | 1601–1920px | Standard compact |
| QHD | 1921–2560px | Standard |
| 4K | ≥ 2561px | Large |

The original capture recorded these property values:

| Token | 390px | 1440px | 1920px |
|---|---|---|---|
| `--btn-height` | `24px` | `28px` | `30px` |
| `--layout-space-lg` | `0.5rem` | `0.65rem` | `0.75rem` |
| `--input-height-md` | `26px` | `30px` | `32px` |
| `--table-font-size` | `0.7rem` | `0.75rem` | `0.8rem` |

Two consequences worth knowing before changing anything:

- **There is no mobile band.** The narrowest band is `max-width: 1280px`, so a 390px phone gets
  the same tokens as a 1280px laptop. The tool layout changes at the separate 768 px and 1360 px breakpoints.
- **A screenshot only ever proves one band.** Any pixel comparison is band-specific; the visual
  suite's viewport choice decides which of the seven is under test.

The navbar `−`/`+` buttons control **application scale** independently of the responsive bands
and browser zoom. They write a `ui-scale-level` cookie (1–8), which `app.py` maps to factors
from `0.75` to `1.2`. Invalid values fall back to level 6 (factor `1`). Browsers that support
CSS `zoom` show the control subject to the existing responsive visibility. Browsers without
CSS `zoom` support hide the control and its trailing divider.
Firefox validation covers version 160.0.1, tested on 2026-11-18.

### Home layout

Home uses the shared frame, page title, panel and button styles. The feature grid has one
column below 768 px, two at 768 px and five at 1360 px. Heading and keyboard order stay the
same across the grid layouts. Workflow steps and Science-Based Training topics use one
column below 768 px and three from 768 px. Start Planning uses the shared primary fill. The Erase trigger
uses the danger outline, and the confirmation uses the shared 480 px modal with a scrollable
body and a filled danger Confirm action. The opaque surface and shadow distinguish the modal
while the page behind it stays undimmed. Bootstrap still handles outside clicks. Shared
counter-zoom keeps the dialog text and controls near their default size as the rest of Home
changes scale. On short screens the warning scrolls inside the dialog while its controls
remain in view. Status, receipt and toast are placed together in Data Management so the focused
result remains visible when the toast appears. [Home stage evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/home_redesign/PLANNING.md#gate-2)

### Spacing, radius, and container tokens

Two spacing scales coexist, on purpose:

- **`--s-1` … `--s-7`** (4, 8, 12, 16, 24, 32, 48px) — fixed component spacing, never responsive.
  This is the canonical scale.
- **`--layout-space-xs` … `--layout-space-2xl`** — responsive layout spacing. Only `xs`, `sm`,
  `md`, `lg`, and `xl` are actually redefined per band; **`--layout-space-2xl` is declared once at
  `2rem` and never varies**, so despite its name it behaves like a fixed token.
  The older `--space-*` aliases have nine references across two bundles.

| Radius token | Value | Role | `var()` refs |
|---|---:|---|---:|
| `--ui-control-radius` | 8 px | Controls, thumbnails and compact phone table cards | 32 |
| `--ui-panel-radius` | 12 px | Panels, Plan and Log cards, and the More menu | 9 |
| `--ui-pill-radius` | 999 px | Badges and filter chips | 12 |
| `--ui-modal-radius` | 16 px | Shared overlays and exercise previews | 15 |

The older `--frame-border-radius` at 8 px has one reference. There are also 17 literal
`border-radius: 8px` declarations. The `--container-max-fhd` (1800 px) and
`--container-max-qhd` (2200 px) tokens both have consumers in the legacy `.container` rules.
The shared frame's cap is the separate `--ui-frame-max` (2560 px). [Tokens](../../static/css/tokens.css#L419)

### Token definitions with no application stylesheet references

Twenty of the 113 distinct names defined in `tokens.css` have zero `var()` references
in the application stylesheets. The original `d1efc93` source had 17 of 79 under the same
counting rule. `--btn-height` remains among the definitions with zero references.

`--btn-height`, `--btn-padding-y`, `--container-max-sm` through `--container-max-xxl`,
`--font-size-xs`, `--frame-gap`, `--input-height-sm`, `--input-height-lg`,
`--input-min-width`, `--r-sm`, `--r-lg`, `--r-xl`, `--r-pill`, `--s-7`,
`--space-xs`, `--space-xl`, and `--space-2xl`.

---

## Components

### Plan Volume Summary and Session Summary

Both pages use the shared page frame, a 24 / 32 px title at every width and a secondary
workbook export action. The projected-fatigue panel precedes muscle group volume,
exercise categories and the conditional isolated-muscle panel. Movement pattern
coverage follows on Weekly. The contribution selector, visible four-band legend and
keyboard-operated definitions and formula disclosure sit with the volume table.
The contribution selector offers Total and Direct Only, with visible help explaining both modes.
On an empty plan, the link back to Workout Plan uses underlined primary text in both themes.

Below 768 px each table row becomes a labelled card with an 8 px corner and a 1 px
`--ink-3` boundary. From 768 px the same cells sit beneath column headers in a
focusable region, with a 1 px row divider. Numeric data uses right-aligned 14 px
tabular Inter. Headers and phone field labels use 12 px Inter. Status text accompanies
the danger, orange, success and purple swatches. Session warnings use a second pill
on the ordinary row surface. Weekly names each warning's priority and each routine's
position relative to its returned target range.

### Fatigue meter and projected fatigue

The three Analyze pages share a 24 / 32 px title and 24 / 32 px primary readouts.
Projected fatigue pairs its score with a labelled band and swatch. Its 44 px help
button opens the explanation inside the panel, keeping it readable on a zoomed phone.

The Fatigue header keeps the descriptive caveat with the period selector. One panel
shows planned and logged stimulus-to-fatigue ratios side by side from 768 px and
stacks them on phones. The open Body map has labelled front and back views, channel
controls and five named swatches. The same theme-specific hues color the muscle
regions and the list’s meter fills. The per-muscle panel shows each channel’s
score and band beside its track. Ranked tracks mark the reference at 66.66% of
their width. Unranked readings use a short fill and the “No range” label.

### Workout Plan redesign

The Plan uses the Workout Log frame and the same 16, 24 and 32 px gutters. The list comes
first, with the Add exercise panel below it. The first routine opens on each visit with
All available. Filters start collapsed at every width and each active filter has a named,
removable chip. The Filters toggle is an outlined button with a filter icon. A filter with a
value, and the toggle while any filter applies, take a 16% `--ui-primary` tint and an edge
mixed 72% `--ui-primary` with `--ink-1`; that edge measured 7.42:1 against the panel in
light and 4.08:1 in dark. The Exercise picker keeps its search field when filters leave a
short list, and picker lists use the field's 14 / 20 px Inter. The Add exercise
prescription fields (Weight, Sets, RIR, RPE, Min Rep, Max Rep) center their values.
Export to Workout Log stays in the header and management actions stay in
More. The page title uses Inter 600 at 20 / 28 px
below 768 px and 24 / 32 px from 768 px. Section headings use Inter 600 at 18 / 24 px.
Panels use opaque `--surface-2` with 12 px corners. Controls and exercise thumbnails use
8 px corners, and Add exercise uses white text on `--ui-primary` (`#4263eb` light,
`#5264ad` dark). Form fields use a 1 px `--ink-3` border on `--surface-2` in light
and on `--surface-0` in dark.

| Viewport | Plan list |
|---|---|
| Below 768 px | One column of exercise cards |
| 768 px to below 1360 px | Two columns of exercise cards |
| From 1360 px | One table inside a focusable region that scrolls horizontally only while the table is wider than it. Cells have 6 px vertical and 8 px horizontal padding, and the numeric columns align to the end with tabular numerals |

From 1360 px the table groups related fields into stacked cells in both naming modes:
Muscles (184 px) holds Primary, Secondary, Tertiary and Isolated lines keyed P, S, T and I;
Movement (144 px) holds the pattern above the subpattern in `--ink-2`; Supporting muscles
(160 px) holds Stabilizers and Synergists keyed Stab and Syn; and Reps (136 px) holds the Min
and Max buttons side by side, 52 px each. Keys are Inter 500 at 12 / 16 px in `--ink-2`,
hidden from assistive technology, and each line carries its full field name as hidden text.
Scientific mode shows 16 columns with a 1782 px minimum table width, which fits a 1920 px
window at default app scale. Simple mode shows 13 at 1322 px, so at that scale the whole row,
Remove included, fits a 1440 px window that has a vertical scrollbar. To get there its Select
(40 px), Sets, RIR and RPE (64 px), Reps (128 px, 48 px buttons), Weight (80 px), Style
(96 px), Grips (92 px) and Actions (104 px) columns are 4 to 16 px narrower than in Scientific
mode. Rows grow with the stacked lines. Below 1360 px each grouped value is laid out as its own
labelled card field.

The outlined **Review this routine** button sits below the routine tabs. Sets, both rep
bounds, RIR, RPE and weight are centered within their controls in display and edit mode.
Cards show the routine, exercise and prescription at a glance. Details reveals the
remaining row fields and actions. Cards and table rows share the same data and editing
controls. Linked exercises use a neutral rail and a Superset badge in both themes.

Inside the open review on All, a small **Preview a week** button with the review's chevron
sits below the status line. Opening it lists one count per routine in auto-filling columns
of at least 280 px, as the muscle totals use: the routine as its tab shows it, then a 64 px
native number field. The Unassigned entry carries the note "rows with no routine name" in
`--ink-2` below its label. The week's totals reuse the review's type and colours, and its
exercises sit under each routine's "<routine> × N" heading in Inter 600 at 14 / 20 px. Every
colour is a theme token, so one rule set serves both themes.

### Configuration

Configuration follows Profile in the menu and desktop bar. From 1360 through 1535 px, destination and utility links use 13 px text with a 4 px icon gap and 4 px side padding. The compact rule adds one unlayered rule to `navbar.css`, bringing the count to 41 rules overall and 37 unlayered.

General contains week start and units. Learned Calibration and Fatigue Context follow in a second row. Below 768 px each pair stacks in reading order. Each setting has its own live status and recovery controls. The Configuration page shares Profile’s page stylesheet.

### User Profile

User Profile uses the shared page frame, opaque panels and indigo controls. The eight panel
disclosures start open and toggle immediately with Hide or Show and a chevron. The native
**How does this work?** disclosure starts closed. Reference lift inputs keep their own labels,
including per-hand weight for dumbbells and added load for bodyweight sets. The shared image
preview opens on pointer hover or keyboard focus. On a wide screen the preview uses a fitting side of the thumbnail. On a phone it can appear below or above it. Short viewports reduce the photograph proportionally to keep its caption and the focused thumbnail visible.

The shared component stylesheet owns the flush panel, text-and-chevron disclosure, compact empty state, rep-range radio labels, pressed map control and outlined disabled select. It also supplies the checkbox, error notice and stat tile. Profile places those elements within its responsive grids. Disabled Fatigue Context selects have a dashed border and readable text in both themes.

| Viewport | Profile layout |
|---|---|
| Below 768 px | Insights, Coverage Map, Demographics, Reference Lifts, Rep-Range Preferences and learned-record review stack. Anterior lifts appear above Posterior lifts |
| 768 px to below 1360 px | Insights stays above Coverage Map. Reference Lifts spans two rows to the right of Demographics and Rep-Range Preferences. Learned-record review spans the row below |
| From 1360 px | Insights and Coverage Map sit side by side. Insights shows its list sections two per row; a lone visible section keeps the full width. An expanded Insights card shorter than Coverage Map ends level with it, and its summary, profile fields and suggested lifts share the extra height; a collapsed card keeps its own height. Demographics and Rep-Range Preferences share the next row, followed by a full-width lift form with Anterior and Posterior side by side. Learned-record review spans the final row |

The Insights ring is 88 px and holds only the count, such as 0/64, in Inter 600 at
16 / 20 px; 64/64 clears the ring's inner edge by about 9 px. **Usable reference lifts** sits
beside the ring, above the personalisation pill and its note. The count is not repeated there
on screen; screen readers hear it with the label, for example "0 of 64 Usable reference lifts".

The Coverage Map pairs Front and Back controls with a patterned legend and muscle details.
Details flow below the illustration on phones. Activating a region with a lift target
opens its section and moves focus to the matching input.

Learned Calibration shows labelled cards below 768 px and a semantic table from 768 px.
Numeric table cells align to the right with tabular numerals. A table that overflows has a
named keyboard scroll region. Loading and retryable failures have explicit feedback.
A successful empty result uses one shared panel with the applicable learned-calibration
and ignored-transfer messages.

### Navigation and data entry

The fixed header aligns the brand glyph with `--ui-gutter` at 16 px below 768 px, 24 px from
768 px, and 32 px from 1360 px. At application scale 6 the regular header measures 56 px at
390 and 768 px, and 64 px at 1440 px. It compacts on scroll. The menu below 1360 px starts at
the header's bottom edge and scrolls independently to the final control. From 1360 px, the
destinations and utilities fit on one row at scales 6 and 8. The 45 px hamburger keeps its
three-stroke symbol and a pointer target above 44 px at scale 8.

Destinations use bundled Font Awesome Free 5 solid glyphs at `1em`, in the label color. The
server marks the current link with `aria-current="page"`. A 2 px edge in the current color
appears below the link on desktop and along its leading edge in the menu. Analyze also has an
edge when one of its destinations is current. Enabled controls use `--surface-1` on hover.
The glyph and the control hold their position while hovered. The six retired GIFs and the
Session PNG remain packaged. [Navigation checks](../../e2e/nav-dropdown.spec.ts) ·
[Navigation decisions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/navigation_redesign/PLANNING.md)

Progression uses the shared page frame and left-aligns its native exercise selector with
its heading. The selector is up to 480 px wide. Suggestions use one column below 768 px,
two columns from 768 px and four from 1360 px. Fatigue advice sits below the suggestions.

Current Goals shows labelled cards below 768 px. Complete and Remove use the full width
of the Actions field and wrap when their 44 px targets need more room. From 768 px, all
seven columns share a horizontally scrollable region. Goal Type wraps between words and
Goal Date stays on one line. The region has a 2 px focus outline
and an associated hint while the table overflows. The shared `--ink-3` edge defines the
card outlines and table dividers. Pending and achieved badges display “In Progress” and
“Completed”. The date field supports typing and a Flatpickr calendar inside the goal dialog.
The revealed calendar retains its dedicated dark palette and shadow.
[Calendar options](../../static/js/modules/progression-plan.js#L125) ·
[Calendar styling](../../static/css/pages-progression.css#L190)

Template icons must have a glyph in the bundled Font Awesome Free 5 solid font.

### Volume Splitter

Setup spans the page. Below 1360 px the panels stack as Muscle Volume, Distribution, Suggestions and Volume History, so the calculation result follows the sliders. From 1360 px Muscle Volume, Suggestions and Volume History stack in the left column, and Distribution sits at the top of a sticky right column that stays empty until the first calculation. Basic and Advanced use the shared segmented radio control. Its visible labels show the checked and keyboard-focus states. Calculate uses the filled indigo button.

Each slider displays a numeric value next to the muscle name. The recommendation is an indigo interval on the **native track**. The input accepts a pointer across a 44 px height below 768 px and 24 px from 768 px. Distribution pairs each status pill with the text Low, Optimal, High or Excessive.

Distribution and Volume History use labelled cards below 768 px and native table headings from 768 px. Numeric columns use tabular figures aligned to the right. The phone History card keeps the star with the Active field and gives Load and Delete a labelled Actions field. History grows with its rows. Distribution's column headings stay at the top of its list while it scrolls. On phones the Distribution cards grow in page flow. From 768 px to below 1360 px, the list is capped at the smaller of 320 px and 45% of the window height. From 1360 px it shows as many complete rows as fit between the column's top and the bottom of the window at the current scale, and refits when the page scrolls, the window resizes or the scale changes. Save Volume Plan and Save & Activate sit beside the Distribution heading at every width, where a save toast cannot cover them. When Distribution overflows at table widths, Tab enters the named region and Page Down or End reaches the remaining rows.

Delete Volume Plan uses the shared confirmation dialog, starts focus on Cancel and shows a filled danger action for confirmation. Keyboard focus has an indigo outline on each action. The shared Bootstrap modal animates opening and closing in ordinary motion and reaches its endpoints immediately with reduced motion. Recovering from a keyboard Retry places focus on the Distribution heading without adding a Tab stop.

### Body Composition

The calculator and history use full-width shared panels. The calculator places its form and
results side by side from 1360 px. The estimate uses 24 / 32 px type at weight 600 and shows
the percent unit once. The ACE band retains its five colors, position tick and named category.
The active category appears in a pill with its band color.

Snapshot History uses the shared table with six labelled fields per card below 768 px and six
native columns at wider widths. The four numeric columns are right-aligned. The shared
`--ink-3` edge draws card borders and table dividers. A loaded trend appears above the history
table. The panel shows a single empty state or separate feedback when the trend is unavailable.
Deleting a snapshot uses a single action and returns focus to a nearby Delete control or the
History heading.

### Backup Center

The shared page frame pairs a 24 / 32 px title with four statistics in one panel above
the Save form and library.
The details sit below the library records and use its full available width. Save and
Confirm Restore use the indigo primary button. Restore, Cancel and Save current plan first
use the secondary treatment. Delete uses the danger outline and Confirm Delete uses the
filled danger treatment. Restore and Delete confirm inline within the named snapshot details.

The exercise preview uses the same shared table as Progression and Summary. Below 768 px
the native headers are visually clipped and the labelled cards show all eight values.
From 768 px it shows eight native headers
and the numeric values align to the right. The shared `--ink-3` edge marks the card
boundary and separates adjacent table rows. Loading, failed details and an empty snapshot
have visible feedback independent of the table.

### Shared controls and overlays

The starter-plan, Clear Plan, shared reference-video, Clear Log, both Progression goal dialogs,
Volume Delete and Home Erase use the shared Bootstrap modal styles. The modals counter-zoom
where CSS zoom is available and leave the page undimmed. Plan's Volume targets drawer has its own
translucent backdrop. The Execution Style picker uses an anchored popover. [Shared controls and overlays](../../static/css/components.css)

| Token | Light | Dark | Role | `var()` refs |
|---|---|---|---|---:|
| `--ui-modal-radius` | `16px` | `16px` | Modal and drawer corners, the exercise picker popover and the exercise image preview | 15 |
| `--ui-danger-fill` | `#c0362c` | `#a84f49` | Filled destructive confirmations and their held press color | 4 |
| `--ui-drawer-backdrop` | `rgba(10, 15, 30, 0.34)` | `rgba(10, 15, 30, 0.34)` | Backdrop behind the open drawer | 1 |

| Component | Style |
|---|---|
| Selected toggle and neutral badge | The selected toggle uses `--ink-1` text and an `--ink-3` border on `--surface-1`. The neutral badge uses `--ink-2` on `--surface-1`. |
| Text field | The opt-in `ui-field--text` variant uses start alignment, 14 / 20 px regular text and a 40 px minimum height. Below 768 px it uses 16 / 24 px text and a 44 px minimum height. |
| Button states and variants | The `ui-controls` group gives its buttons a 45 px minimum size on phones to retain a 44 px target after rounding at app scale 8. It honors the hidden attribute and displays disabled controls in `--ink-2` on `--surface-1`. An icon button has a minimum width of 40 px. A danger outline uses the danger ink for its border as well as its label. |
| Filter chip | A 32 px pill button with 12 / 16 px type and an `--ink-3` border. Its minimum height is 44 px below 768 px. |
| Routine tabs | Tabs wrap. Each tab has an 8 px radius, 14 / 20 px type and a minimum height of 40 px, increasing to 44 px below 768 px. The selected tab uses `--ink-1` text and an `--ink-3` border on `--surface-1`. |
| Menu | The popover aligns with the right edge of the actions row. It uses a `--surface-2` fill, a 12 px radius, a hairline and `--shadow-elev-2`. It is at least 200 px wide when space permits. Items have a minimum height of 40 px, increasing to 44 px below 768 px. The destructive item uses `--ui-danger`. |
| Ruled table and record card | A 1 px `--ink-3` edge draws each card under 1360 px and each table body cell's bottom border from 1360 px. |
| Modal | An opaque `--surface-2` surface, a 16 px radius, a 1 px hairline and `--shadow-elev-2`. The surface, header and footer use `backdrop-filter: none`. The plain header title uses weight 600 and 18 / 24 px type. The body and footer have 16 px padding, with 8 px between footer actions. Dialogs leave a gutter on either side and cap at 480 px for confirmations, 800 px by default and 1120 px for the wide variant. |
| Drawer | The right-hand sheet fills the viewport height and is up to 360 px wide. It uses `--surface-2`, `--shadow-elev-2`, a hairline on the left and 16 px radii on the left corners. The body scrolls vertically and has 16 px padding. Intentional opening and closing use a 240 ms transform transition. |

The close buttons have declared dimensions of 40 × 40 px, increasing to 44 × 44 px below 768 px.

### Scoped treatments

- Plan keeps the custom exercise picker, elevated preview and local desktop table scroll.
  The enhanced picker has one tab stop and exposes the active option during keyboard selection.
  Closing Volume targets with focus inside returns focus to its opener. Its empty-state link uses
  underlined primary text in both themes. [Plan decisions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/workout_plan_redesign/PLANNING.md) ·
  [Exceptions register](../testing_phase2/A11Y_EXCEPTIONS.md#axe-register)
- Analyze retains labeled severity colors and Fatigue SVG and meter paint. Body Composition
  uses color for the five labeled ACE bands and the trend SVG. Profile keeps its Coverage SVG
  patterns, chart paint and native lift-promotion confirmation. [Analyze decisions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/summary_fatigue_redesign/PLANNING.md) ·
  [Body and Backup decisions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/body_backup_redesign/PLANNING.md) · [Profile decisions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/profile_redesign/PLANNING.md)
- Volume Splitter paints the recommendation interval on the native range track. Its gradient
  belongs to the track pseudo-elements. From 1360 px Distribution's column sticks and its list
  shows only complete rows that fit the window. Distribution gets a named scroll region when
  needed. History grows in page flow.
  [Volume decisions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/volume_splitter_redesign/PLANNING.md) ·
  [Track paint](../../static/css/pages-volume-splitter.css#L111)

---

## Theming mechanism

Dark mode is a `localStorage` toggle, not a media query — though it defaults to one.

1. A parser-blocking `static/js/theme-init.js` in the document head reads `localStorage.darkMode`
   and sets the `<html>` theme before the first stylesheet can paint.
2. `static/js/darkMode.js` initializes the navbar control from that already-applied theme.
3. If nothing is stored the scripts use `prefers-color-scheme` **and keep following system changes** until
   the user makes an explicit choice.
4. Clicking the navbar toggle writes `'true'` / `'false'` and stops following the system.
5. The theme is applied by setting `data-theme="light"` or `data-theme="dark"` on `<html>`.

`tokens.css` redefines six surface/ink tokens plus the neumorphic and elevation shadows and two
glass tokens under `[data-theme="dark"]`. `theme-dark.css` carries overrides for older components.
Navigation uses the shared tokens in `navbar.css`. Its current-location marker and keyboard
focus ring use an accent mixed with the primary ink in each theme.

## Motion

| Token | Value | `var()` refs | Production consumers |
|---|---|---:|---|
| `--dur-fast` | `150ms` | 71 | Named control paint, the Log score editor's background, Plan listbox options and the compact header's `min-height` |
| `--dur-base` | `240ms` | 4 | Phone menu `height`, modal root `opacity`, modal dialog `transform` and Volume targets drawer `transform` |
| `--ease-out` | `cubic-bezier(0.22, 1, 0.36, 1)` | 76 | Both transition durations and the Plan Add confirmation ring |

The four overlay declarations reach 18 production surfaces across their owning templates, counting the root and dialog separately for each of the eight Bootstrap modals. The phone menu fills the available height below the fixed bar. Main content stays inert and body scrolling stays locked throughout mobile travel. Crossing 1360 px releases both while Bootstrap finishes its callback. Modal opacity and dialog travel run together in both directions. With reduced motion, the app releases the hidden backdrop's zero-duration wait so Bootstrap can expose the dialog before the next paint. Dialog focus and dismissal still follow Bootstrap's lifecycle. The drawer slides in and out on intentional actions, and its backdrop switches immediately. A saved open drawer is fully exposed on the first styled frame after reload. Its targets become available when the active plan data renders. [Navigation behavior](../../static/js/modules/navbar-enhancements.js) · [Shared overlay styles](../../static/css/components.css) · [Modal behavior](../../static/js/modules/modal-focus-trap.js) · [Drawer controls](../../templates/workout_plan.html#L440) · [Volume targets](../../static/js/modules/plan_volume_panel.js)

Enabled controls give immediate color feedback during a held press in either theme, with fixed bounds. This includes Log Clear and Volume Calculate. Danger buttons and menu items tint the surface during a held press. Filled destructive actions darken and retain white text. A control that becomes disabled settles immediately. Clear Log changes color on the first rendered touch frame and returns to its resting color on the first frame after cancellation. A tap opens the confirmation, and keyboard focus remains visible. Held text measured 4.90:1 in light and 4.79:1 in dark with both mouse and touch. Plan Filters, exercise Details and the estimate trace reveal immediately, including their indicators. Log Details and Profile disclosures also reveal immediately. The Log score editor retains its immediate space reservation when it opens. [Log record checks](../../e2e/workout-log-ordinary.check.ts) · [Press, navigation and disclosure acceptance](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/motion_redesign/PLANNING.md#3-implement-and-measure-the-approved-interaction-contracts)

Pages, alerts and the Execution Style picker paint at their endpoints. Plan reports filter results through the selected chips, match count and rebuilt Exercise options. Ordinary motion retains the Add confirmation ring, Swap loader and highlight, the Plan Add field value pulse, invalid-field shake, genuine routine enablement feedback and loading indicators. A pair's dashed marker stays visible while either linked row is dragged. The partner pulse plays during that drag in ordinary motion. [Motion rules](../../static/css/motion.css) · [Plan feedback styles](../../static/css/pages-workout-plan.css)

The site-wide reduced-motion rule suppresses animations and transitions on elements and pseudo-elements. Loading, validation, focus, successful writes and the drag marker still report their states. Backup Save and Browse jump to their destinations in reduced motion, as do the Profile body-map link and Plan keyboard picker scrolling. Plan's table scroll region also uses immediate scrolling with reduced motion. The theme switch briefly applies `theme-animating` in either direction so surface and foreground colors switch together. [Backup navigation](../../static/js/modules/backup-center.js) · [Profile body-map navigation](../../static/js/modules/user-profile-bodymap.js) · [Theme switch](../../static/js/darkMode.js)

The baselines use Chromium 149.0.7827.55 and the seeded #764 squash `c5b7bf67293ad179cb2d0454258eefd7b086ec32`. Both matched runs exercised ten endpoints across the two motion preferences. The source census above counts authored `var()` references. The modal inventory and source checks identify their owners. Ordinary recording and reduced-motion traces establish rendered channels, phase timing and native completion. [Motion evidence procedure](../../e2e/scripts/motion/README.md) · [Motion approval and verification plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/motion_redesign/PLANNING.md#plan-v2)

---

## Accessibility

- **Skip link.** The first tabbable element on every page is a "Skip to main content" link
  targeting `#main-content`, which carries `tabindex="-1"` so it can receive programmatic focus.
  The original focus pass confirmed that one `Tab` from a fresh load reaches `.nb-skip-link`.
- **The shared keyboard outline defaults to 2 px.** Navigation insets its
  `--nav-current` outline by 2 px. Home uses wider Erase focus outlines at selected app
  scales, and Volume Delete uses the shared accent ring. [Shared focus](../../static/css/a11y.css#L224) ·
  [Home focus](../../static/css/pages-welcome.css#L186)
- **Native selection uses dark ink on opaque blue.** The same pair serves document text, number
  fields and the legacy editable selectors. Both themes declare `#212529` on `#cfe2ff`.
  [Selection styles](../../static/css/components.css#L1620)
- **Status is never carried by color alone.** Volume classes, fatigue bands, and warnings all
  render a text label beside the color.
- **Controls are labelled.** Theme and muscle naming have visible labels alongside their icons.
  The hamburger and scale buttons have accessible names. The scale indicator announces changes
  with `aria-live="polite"`.
- **The open navbar menu traps focus.** While the hamburger menu is open, Tab wraps inside it and
  page content is inert with scrolling locked. Escape and a click on empty panel space close it and
  return focus to the toggler. Widening the viewport to 1360px or wider releases the trap, the
  scroll lock and the inert state.
- **Modals trap focus.** `static/js/modules/modal-focus-trap.js` loads globally from `base.html`.
- **Toasts announce.** The toast element itself carries `role="alert"`, `aria-live="assertive"`,
  and `aria-atomic="true"`. At widths up to 480 px the shared layout caps the zoomed toast
  width and allows wrapping. Close has a two-color keyboard focus ring.
- **Success toasts use an opaque green gradient beneath the gloss.** The light stops are
  `#144b38`, `#124331` and `#103b2b`. The dark stops are `#1b654a`, `#18583f` and
  `#154b37`. Both carry white message text and a white Close glyph. The carried Volume
  action uses `--ink-1` on `--surface-2`. [Success paint](../../static/css/components.css#L2520) ·
  [Profile contrast evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/profile_redesign/PLANNING.md#light-success-announcement)
- **Warning toasts use dark text and a dark Close glyph on amber.** The dark theme uses
  90% opacity at each gradient stop to keep the message readable over dark page content.
  The light gradient uses 60%, 55% and 60% opacity. The Log validation message measured
  6.09:1 in dark and 10.03:1 in light. [Integrated evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/736#issuecomment-7257969773) · [Warning paint](../../static/css/components.css#L2649) ·
  [Light warning and Close](../../static/css/a11y.css#L370)

The historical application matrix used Chromium. The separate Firefox scale validation
appears above. [Browser coverage decision](../DECISIONS.md#adr-004-the-browser-matrix-is-chromium-only)

---

## Historical rendered diagnostics

The issue’s earlier desktop count was **39 shadows, 21 radii and 21 button signatures**
under a previous collector. The November 27, 2026 control at `9852058a5d5dd9a3fc70d75ba359cd441604adf5`
returned **41 / 19 / 29** in two Chromium 149.0.7827.55 captures. The latter procedure counts
distinct computed non-none shadows, nonzero serialized corner values and button signatures
across eleven populated desktop light routes. [Frozen control evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/ui_redesign_final_review/PLANNING.md#frozen-diagnostic-counts) ·
[Diagnostic runbook](../ui_redesign_final_review/K62_RUN.md)

Two fresh controls reproduced all 1,008 historical rows. At integrated revision
`678b2e1f`, the same method captured 812 rows with one shadow, four radii and 57 button
signatures. The closed Plan drawer supplied the shadow and the 16 px corner. Of the 57
signatures, 42 came from the 44 actionable Profile SVG regions. The remaining 15 came
from other controls. [Paired counts and interpretation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/736#issuecomment-7257617368)

## Reproducing these measurements

The source census uses the eight global and ten page stylesheets under `static/css`.
Strip block comments and exclude the compiled Bootstrap artifact and vendor sheets.
Count unique custom property declarations in `tokens.css` and every `var()` reference,
including references with fallback values.

```powershell
$files = Get-ChildItem static/css -Filter '*.css' | Where-Object Name -ne 'bootstrap.custom.min.css'
$css = @{}
foreach ($file in $files) {
    $css[$file.Name] = [regex]::Replace((Get-Content -Raw $file.FullName), '(?s)/\*.*?\*/', '')
}
$defs = [regex]::Matches($css['tokens.css'], '(?<=[{;])\s*(--[\w-]+)\s*:') |
    ForEach-Object { $_.Groups[1].Value } | Sort-Object -CaseSensitive -Unique
$refs = [regex]::Matches(($css.Values -join [char]10), 'var\(\s*(--[\w-]+)(?=\s*[,\)])') |
    ForEach-Object { $_.Groups[1].Value }
$refs | Group-Object -CaseSensitive | Sort-Object Name
$defs | Where-Object { $_ -cnotin $refs }
```

A reference records a source consumer. Computed styles and actual paint depend on the
cascade, browser and UI state. Bind the served assets to the checked-out revision and
record the fixture, viewport, scale, theme and interaction with each browser receipt.
