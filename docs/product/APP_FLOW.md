# App Flow

*What each screen is for, what the user can do on it, and what actually happens — including
when it fails.*

**Derived from:** the source tree at revision `d1efc93` — every rendered template and its loaded
JavaScript dependency graph, every frontend network call site, every route handler, and a live
HTTP probe of the running application. Plan routine-cascade behavior was re-verified at revision
`538919a`. **On conflict, the code wins.**

Two rules governed how this document was written, and they are worth stating because they
changed several conclusions:

- **Behavior comes from the handler, never from the markup.** Template copy is marketing; a
  docstring is a comment. Where a docstring and a function body disagreed, the body won, and the
  disagreement is recorded.
- **Tests are gap-detection evidence, not the oracle.** The E2E suite was used to check that
  documented flows exist, never to define what the product is.

---

## The page-load model

Every page extends `templates/base.html`, which loads eight global CSS bundles and a fixed set of
scripts. The central one is `static/js/app.js`: an ES module that statically imports a **34-file
graph** on every page — not code-split, not lazy — and then dispatches by path:

```js
const pageInitializers = {
  '/workout_plan': …, '/workout_log': …, '/weekly_summary': …,
  '/session_summary': …, '/progression': …, '/volume_splitter': …, '/backup': …
};
```

Three consequences that shape everything below:

1. **`app.js` is a shared bundle, but the JS cost is not identical per page.** Six templates load
   an additional page module on top of it, and 18 of the 51 files in `static/js/modules/` are not
   reachable from `app.js` at all:

   | Page | Extra module | Files it adds |
   |---|---|---|
   | `/user_profile` | `user-profile.js` | 8 |
   | `/session_summary` | `session-summary.js` | 3 |
   | `/weekly_summary` | `weekly-summary.js` | 2 |
   | `/workout_plan` | `workout-plan-page.js` + `muscle-selector.js` | 2 |
   | `/fatigue` | `fatigue-heatmap.js` | 2 |
   | `/body_composition` | `body-composition.js` | 1 |
   | `/` | `welcome.js` | 1 |

   The shared `measurement-settings.js` entry loads `configuration.js` when the measurement selector is present on `/configuration`. Profile imports its navigation guard.

   `base.html` separately loads `filter-view-mode.js` and `modal-focus-trap.js` as classic
   scripts — outside the module graph, so they add one file each on every page.

2. **Membership in `pageInitializers` is not the same as having page JavaScript.** `/weekly_summary`,
   `/session_summary`, and `/workout_plan` appear in the map *and* load their own module; the
   live render path for the two summaries is the page module, not `app.js`. Conversely
   `/user_profile`, `/configuration`, `/body_composition`, and `/fatigue` are absent from the map and load a module
   anyway. Only four pages run on `app.js` alone — `/workout_log`, `/progression`,
   `/volume_splitter`, and `/backup` — and all four reach it through the map.

`app.js` also assigns 20 functions onto `window` so inline `onclick=` attributes in templates can
reach them. That is why several controls below have no listener registration you can grep for —
the binding is the `onclick` attribute itself.

## Routine names in requests and logs

> **Routine names.** (1) In pages loaded after this change, no request the app's pages send carries a routine name in its URL, with one exception. When a person opens or reloads a Session Summary address that carries `?routine=<name>`, or returns to one with Back or Forward and the browser requests the page again, that page-load request carries the name. (2) No record the app writes through its logger carries a routine name in its message, its traceback or its attached fields. This covers the lines in `app.log` and the `[LEVEL] [request id] message` lines on the console.
>
> **Not covered.** The development server prints the request line of every request it receives, whoever sent it. A URL that carries a name therefore appears on the console in that line, once per request. This applies to the exception above, to a request from a Workout Plan tab that was opened before the upgrade and still runs the old script, to a bookmark of the removed route, and to a request from another program. The app's own log records for the removed route redact the name. Response bodies, the pages themselves, the database, exports, backups, and the browser's address bar and history hold routine names by design. Log files written before the change keep what they hold. A stored routine name that is not valid UTF-8 can appear in the error text of a failed read anywhere except Routine Review. Exercise names are not covered. The browser's developer-tools console is outside this guarantee. The app's own scripts write request URLs and error objects there (`static/js/modules/fetch-wrapper.js:245-286`). The URLs the app builds no longer carry a routine name (criterion 19), but no wider claim is made about that console.

## Third-party assets — all served locally

**The application loads every asset from its own origin.** The server has no outbound calls, and
nothing is loaded from a CDN, a font service, or any other third party. The one network use is the
optional, click-initiated exercise reference video described at the end of this section.

Third-party code is vendored under `static/vendor/`, each directory carrying its upstream license,
a `NOTICE.md`, and a `VERSION` file recording the exact source it was taken from:

| Asset | Version | Vendored at | Loaded by |
|---|---|---|---|
| Inter web font + `@font-face` CSS | Google Fonts v20 | `static/vendor/inter/` | `templates/base.html` — every page |
| Bootstrap JavaScript bundle | 5.3.9 | `static/vendor/bootstrap/` | `templates/base.html` — every page |
| Font Awesome | 5.15.4 | `static/vendor/fontawesome/` | `templates/base.html` — every page |
| Sortable | 1.14.0 | `static/vendor/sortable/` | `templates/workout_plan.html` |
| flatpickr | 4.6.13 | `static/vendor/flatpickr/` | `templates/progression_plan.html`, `templates/workout_log.html` |
| Popper | 2.11.8 | `static/vendor/popperjs/` | `templates/volume_splitter.html` |
| Tippy | 6.3.7 | `static/vendor/tippy/` | `templates/volume_splitter.html` |

The Inter stylesheet references `woff2` files by relative path under the same vendor directory, so
the font resolves offline too.

**Offline, every page renders exactly as it does online**, with its typography and every
interaction intact — drag-to-reorder on the plan, the date picker on progression, tooltips on the
splitter. The only feature that degrades is the reference video below.

The only external URLs written into the templates are two author links to LinkedIn, in the navbar
and on Home. Both are ordinary links the user must click; neither is fetched on page load.

**Exercise reference videos need the network.** `static/js/modules/exercise-video-modal.js`
builds YouTube URLs when the user clicks an exercise's video control on the Plan or Log page. A
curated video ID sets the shared modal's iframe to `https://www.youtube.com/embed/<id>` and its
external link to `https://www.youtube.com/watch?v=<id>`; an exercise without a valid ID opens
`https://www.youtube.com/results?search_query=…` in a new tab. Nothing is requested before the
click. Offline, the embedded player or search tab cannot load; the rest of the page is unaffected.

## Route surface

82 rules are registered. Removing Flask's `static` endpoint leaves **81 application rules** over
77 distinct URL paths — some paths carry several methods — which split into **11 page routes**
that render HTML and **70 routes** that return JSON or a file.

Exactly one of those 81 is registered **directly on the app rather than on a blueprint**:
`POST /erase-data` in `app.py`. That matters when enumerating the surface, because the test
harness builds a blueprint-only application, so a taxonomy derived from it would silently omit
the one route that destroys all data.

### Blueprint classification

Every registered blueprint, classified as a product surface or as supporting infrastructure,
with the reason.

| Blueprint | Classification | Reason |
|---|---|---|
| `main` | **Product surface** — Home | Renders `/`, the landing and orientation screen |
| `workout_plan` | **Product surface** — Plan | Renders `/workout_plan`; owns plan CRUD, supersets, generation, replacement, estimates |
| `workout_log` | **Product surface** — Log | Renders `/workout_log`; owns logging and progression checks |
| `weekly_summary` | **Product surface** — Analyze | Renders `/weekly_summary`; owns pattern coverage |
| `session_summary` | **Product surface** — Analyze | Renders `/session_summary` |
| `fatigue` | **Product surface** — Fatigue | Renders `/fatigue`, a first-class navbar destination |
| `progression_plan` | **Product surface** — Progress | Renders `/progression`; owns goals and suggestions |
| `volume_splitter` | **Product surface** — Distribute | Renders `/volume_splitter`; owns volume plans |
| `user_profile` | **Product surface** — Profile | Renders `/user_profile` and `/configuration`. Owns profile, lifts, preferences, calibration and fatigue settings |
| `body_composition` | **Product surface** — Body Composition | Renders `/body_composition`, a first-class navbar destination |
| `program_backup` | **Product surface** — Backup | Renders `/backup`, the Backup Center |
| `filters` | **Supporting infrastructure** | Renders no page. Two endpoints serving the Plan page's exercise filtering |
| `exports` | **Supporting infrastructure** | Renders no page. Four file-producing endpoints called from Plan and the summaries |

Eleven blueprints are product surfaces; two are infrastructure. Every one of the eleven is
reachable from the navbar.

## Response contract

Every JSON route returns the same envelope, verified live against the running application for
14 GET endpoints and 9 deliberate failure paths — including the 404 handler.

```jsonc
// success — HTTP 200
{ "ok": true,  "status": "success", "data": …, "message": "…", "requestId": "…" }
// failure
{ "ok": false, "status": "error",   "message": "…",
  "error": { "code": "…", "message": "…", "requestId": "…" } }
```

Codes observed in practice: `VALIDATION_ERROR` (400), `NOT_FOUND` (404), `INTERNAL_ERROR` (500),
`EXPORT_FAILED` (500), `PLAN_NOT_FOUND` (404), plus the three replace-exercise codes below. The
contract itself is owned by [`../../.claude/rules/routes.md`](../../.claude/rules/routes.md).

### Three outcomes, not two

A control has **three** possible ends, and collapsing them to success/failure gets this
application wrong:

| Outcome | Shape | Presented as |
|---|---|---|
| Success | HTTP 200, `ok: true` | Result applied, success toast |
| **No result** | **HTTP 200, `ok: false`, with `error.reason`** | **Warning** — the request was understood and processed; there was simply nothing to do |
| Failure | HTTP 4xx/5xx, `ok: false` | Error toast |

The middle row is real and deliberate. `POST /replace_exercise` returns `NO_CANDIDATES`,
`SELECTION_FAILED`, and `DUPLICATE` with `status_code=200` (`utils/exercise_replacement.py`), and
`static/js/modules/workout-plan-replacement.js` branches on `error.reason` — **not on the HTTP
status and not on `error.code`**. Anything keyed on status alone would report those three as
successes.

**Severity does not track HTTP status here, in either direction.** The reason-to-toast map in
`workout-plan-helpers.js` is what actually decides:

| `error.reason` | HTTP | Toast |
|---|---|---|
| `no_candidates` | 200 | warning |
| `duplicate` | 200 | warning |
| `selection_failed` | 200 | **error** — it has no case and falls through to the default |
| `missing_metadata` | **400** | **warning** |
| `not_found` | 404 | error |

So one 200 outcome is presented as an error and one 400 is presented as a warning. Do not infer
either direction from the status code.

### Writes need the page generation

Every row in this document that issues a request other than `GET`, `HEAD` or `OPTIONS` also has
these two failures, unless the request only reads. The request must carry the
[reset generation](BACKEND_SCHEMA.md#reset_generation) in exactly one `X-HT-Generation` header.

| HTTP | `error.code` | Message | When |
|---|---|---|---|
| 409 | `STALE_GENERATION` | This page is out of date. Refresh it before making changes. | The header is missing, empty, malformed, duplicated or differs from the stored value |
| 503 | `GENERATION_UNAVAILABLE` | Restart the app, then refresh this page before making changes. | The stored value cannot be read. Only startup repairs it |

The refusal comes before body validation and target lookup. Each write transaction compares the
value again, so a write that races an erase is refused too. Nothing is replayed: reload the page
and make the change again. The read-only `POST` routes listed in `READ_ONLY_POSTS`
(`utils/generation_enforcement.py`) and `POST /generate_starter_plan` with JSON `persist` exactly
`false` need no header and cannot write.

Pages also pause changes themselves. A page compares its generation with `GET /` when it loads
and when its tab becomes visible again, and a completed erase notifies other tabs. A stale or
unavailable result opens a **Changes paused** dialog with **Refresh page**. If the check itself
fails, the dialog says “Could not check this page. Check again or refresh before making changes.”
and adds **Check again**. Without generation metadata, Home and the error page stay readable and
show the restart notice instead, and Home disables Erase All Data.

## Action types

Not every control calls the server. Each control below is classified as one of:

- **API** — issues an HTTP request
- **Navigation** — changes location
- **Local state** — writes `localStorage` or a cookie; no request
- **Download** — produces a file the browser saves
- **Presentation** — pure client-side display: modal, tab, sort, collapse, filter of already-loaded data

---

## Global navigation — `templates/base.html`

The fixed header appears on every page. The server marks the current destination in the initial
HTML, including on URLs with a trailing slash or query. Analyze also shows the current-location
marker when Weekly, Session or Fatigue is current. Only the destination link carries
`aria-current="page"`. From 1360 px the destinations and utilities share one row. Below 1360 px
the hamburger opens the panel.

| Control | Action type | Behavior |
|---|---|---|
| Brand / logo | Navigation | → `/` |
| **Plan**, **Log** | Navigation | → `/workout_plan`, `/workout_log` |
| **Analyze** ▾ | Presentation | Button opens **Weekly**, **Session** and **Fatigue**. It responds to Enter and Space, and opens on hover with a desktop pointer. It expands inline within the hamburger panel |
| **Progress** | Navigation | → `/progression` |
| **Profile**, **Configuration**, **Body Composition** | Navigation | → `/user_profile`, `/configuration`, `/body_composition` |
| **Distribute** | Navigation | → `/volume_splitter` |
| **Backup** | Navigation | → `/backup` |
| Menu toggle (hamburger, below 1360 px) | Presentation | Opens an independently scrolling panel from the header to the bottom of the viewport. The destinations and utilities remain reachable on short screens. The toggle, Escape and clicks in empty panel space close it and restore focus to the toggle. Widening to 1360 px closes the panel and releases the scroll lock and focus trap |
| Author link | Navigation | External, `target="_blank" rel="noopener noreferrer"` |
| Scale − / + | Local state | Changes application scale and writes `ui-scale-level` to **localStorage and a cookie** (1–8). The indicator shows the level, and the control at the reached limit stays visible and disabled. `inject_scale_level()` maps the level to a zoom factor, defaulting to level 6 (zoom `1`). CSS counter-zoom keeps the header at its own scale. Browsers without CSS `zoom` hide the control and its trailing divider. Ctrl/Cmd `+`, `-` and `0` still control browser zoom |
| Muscle naming toggle (`#muscleModeToggle`) | Local state | Writes `hypertrophy_filter_view_mode` to `localStorage` and dispatches a `filterViewModeChanged` event. The toggle itself sends **no request**. Button label reads **Simple** or **Scientific**; the stored values are `'simple'` and `'advanced'`. What it changes: [Muscle naming mode](#muscle-naming-mode) |
| Dark mode toggle (`#darkModeToggle`) | Local state | Offers **Dark Mode** with a moon in light mode and **Light Mode** with a sun in dark mode. Writes `darkMode` (`'true'`/`'false'`) to `localStorage` and sets `data-theme` on `<html>`. Follows `prefers-color-scheme` until the user chooses |
| Skip to main content | Presentation | Focuses `#main-content` |

### Muscle naming mode

The navbar muscle-naming button is the control for one browser-wide setting. It is stored only as
`hypertrophy_filter_view_mode` in `localStorage` (`'simple'` when unset), so it survives reloads and
applies on every page. The label stays visible beside the icon both in the desktop row and in
the hamburger panel. **Simple** uses everyday groupings (Biceps, Glutes, Quads). **Scientific** uses anatomical
names (Long Head Bicep, Gluteus Maximus, Rectus Femoris). Changing it updates every surface
below in place. The two summary pages refetch their data when the mode changes. The Plan keeps the current filter results.

| Surface | What changes |
|---|---|
| Plan filter dropdowns — Primary, Secondary, Tertiary, Advanced Isolated Muscles | Options are rebuilt in the new naming. Simple lists groups present in that field. Scientific lists individual catalog entries. Switching modes preserves the selected group or exact entry and its matches, including entries that share a group name |
| Plan table Muscles lines | Each line's text is re-derived from its stored raw value, with no refetch. A swap stores the replacement's raw values and writes the lines in the current naming, so they stay correct through later switches. Simple lists each known group once on the Isolated Muscles line, in first-seen order. Scientific retains the individual parts and shows relevant details from comma- or semicolon-separated lists on the three role lines. Without a matching detail, Quadriceps reads Rectus Femoris / Outer Quadricep, as in Excel. Gluteus Medius stays on the detail line when the role is Gluteus Maximus |
| Plan table **Simple / Advanced** button | A second control for the same setting, created in the table's own controls row. It flips the same stored value, so the two buttons stay in step. In Simple mode the Utility, Movement and Supporting muscles columns and the Tertiary line of Muscles are hidden by CSS; Scientific shows them. The Utility cell reads Basic or Auxiliary for any spelling of those two, on first render and after a swap, and shows every other value exactly as stored. `GET /get_workout_plan` and the swap reply still carry the stored text |
| Weekly Summary and Session Summary | The page refetches its summary (`GET /weekly_summary`, or for Session Summary the refresh its [Muscle Contribution Mode](#session-summary--session_summary) row describes) and re-renders the muscle-group rows in the new naming. The server-rendered isolated-muscle cells are relabelled in place from their stored raw value |
| Excel export | The value is sent as `view_mode` on `GET /export_to_excel`. `advanced` renames the Workout Plan columns (for example `Primary Muscle` becomes `Primary Muscle Group`); any other value is treated as `simple`. On the Workout Plan and Session Summary sheets the three muscle columns follow the mode: Simple writes the group name the pages show (Quads, Glutes, Lower Back), and a muscle with no group, such as Back, keeps its stored text. Scientific writes what the Plan table's Muscles lines show: the exercise's own details for that muscle when its detail list has any (Long Head Bicep, Short Head Bicep), otherwise the Scientific name (Rectus Femoris / Outer Quadricep, Erector Spinae). Every known spelling is resolved first, so `chest` and `Chest` give the same cell. Detail-muscle lists on those sheets and the muscle names on the Isolated Muscles sheet use each known muscle's readable name in both modes, keeping the list's separators. The Utility column reads Basic or Auxiliary for any spelling of those two and shows every other value exactly as stored, as the Plan table does. Text the vocabulary does not know is written as stored. The Weekly Summary sheet keeps the calculation's muscle names in both modes. Both modes append `Time Cap (sec)`, `EMOM Interval (sec)` and `EMOM Rounds` after `Exercise Order` (columns V–X), preserving columns A–U. Timing values are exported as stored, with empty cells for missing values. `POST /export_large_dataset` takes no mode: the two muscle columns of its Session Summary sheet carry each muscle's preferred name (`chest` becomes Chest and `Erectors` becomes Erector Spinae) |

Two Plan surfaces do not follow the toggle: the Volume targets drawer and Review this routine
show the Basic muscle-group names (for example Front-Shoulder) in both modes, so their rows can be
compared one for one.

**Server-side filter expansion.** `POST /filter_exercises` accepts either naming and expands it in
`utils/filter_predicates.py`. Each selected field must match. Within a field any member of the
chosen group qualifies. Glutes finds Gluteus Maximus and excludes hip adduction. Adductors
finds Hip-Adductors and includes Inner Thigh in the isolated filter. Hip Abductors finds TFL there when present. The repaired seed has no TFL association.
Neck and Rotator Cuff have their own groups. Middle Traps displays as Middle Trapezius in
Scientific mode. Lower Back includes Erectors, which is separately selectable as Erector Spinae.
The shared vocabulary in `utils/exercise_labels.py` supplies these names and groups. Isolated
filters match the catalog associations. A display group never changes training credit.

Known catalog aliases match regardless of case or surrounding whitespace. The picker quotes
unknown spellings with a catalog suffix. Selecting one sends `{"kind":"raw","value":"…"}`
for that field and matches the stored text exactly. An individual role or an isolated label that shares a group key sends `{"kind":"label","value":"…"}` to
match that label and its aliases alone. The response still contains exercise names.
Equipment filters and the generator both recognize `kettlebell` as Kettlebells. The picker
also accepts Medicine Ball and BOSU Ball alongside their underscored spellings. Reading the picker, calculating totals and restarting with the same seed leave
both catalog tables untouched. Weekly and session summaries combine equivalent muscle names
and retain each role’s weight. Volume progress and fatigue retain their own credit rules.

**Catalog labels on new installations (#1072).** The Plan API, exercise details, swaps and
superset links return the new stored spellings in the fields they already expose. Examples
include Erector Spinae, readable muscle lists and Basic or Auxiliary. Equipment in exercise
details, swaps and generator options uses Smith Machine, Medicine Ball, BOSU Ball and TRX.
Excel keeps the selected muscle view. The 35 novice entries now say Beginner. Moving Hold
from Mechanic to Force for 41 stretches brings the Force filter to 268 matches and leaves
only Dumbbell Plank Pullthrough under Mechanic Hold. Training calculations stay the same.

Existing databases keep their labels and muscle associations. Readers accept both spellings.
The ordinary catalog refresh still updates only movement and media fields on existing rows.
An older catalog that received the 11 movement subpatterns from #1083 retains the other 59 old
values. Existing plans, logs, backups and exported files are untouched by the label change.

**Force, Mechanic, Utility and Difficulty.** Each of these four filters offers every distinct
value stored in the catalog, apart from blanks. Case and surrounding-whitespace variants of a
preferred name share one option, and `novice` is found under Beginner. Any other stored value,
such as Strength under Utility or Hold under Mechanic, is offered and matched exactly as stored,
including its case. A value with surrounding whitespace or control characters uses the quoted
catalog option described above. `POST /filter_exercises` accepts the `raw` and `label` forms
for these four fields, and the lowercase key `force` alongside `Force`.

---

## Home — `/`

**Purpose.** Orient users to planning, logging and reviewing their training. The shared page
frame contains the header actions and developer credit, ten feature tiles, Quick Start,
Science-Based Training and a separate Data Management panel.

| Control | Action type | Behavior |
|---|---|---|
| 15 workflow links | Navigation | → Plan, Log, Weekly Summary, Progression, Volume Splitter, Backup |
| **Open Weekly Summary** | Navigation | Opens Weekly Summary, where users can scroll to Pattern Coverage Analysis |
| **Erase All Data** (`#eraseDataBtn`) | Presentation → API | Opens a confirmation dialog. Confirming issues one `POST /erase-data` |

`app.js` defensively removes any `#eraseDataBtn` or `.erase-data-btn` found on a page without
`.welcome-container`, so this control cannot leak onto another screen.

### The erase contract

`POST /erase-data` requires `{"confirm": "ERASE_ALL_DATA"}` in the JSON body. A missing or incorrect
confirmation, or a body that is not a JSON object, returns HTTP 400 `VALIDATION_ERROR` before any
data changes. Erase clears user data. Startup owns schema setup and supported upgrades.

The confirmation dialog warns that the erase cannot be undone in the app, lists the data it
deletes and states “Your custom exercises and their muscle mappings will be kept.” and “The
exercise catalog stays available.”

Refusals come in this order, and none of them deletes a row or takes a snapshot: the
confirmation (400), `NO_DATABASE`, `DATABASE_INCOMPLETE` (both 409, below), 503
`GENERATION_UNAVAILABLE`, then 409 `STALE_GENERATION`
([writes need the page generation](#writes-need-the-page-generation)). The recovery snapshot
comes only after all of them.

1. For an existing file, `prepare_erase()` reserves the SQLite writer. On that connection it
   checks for all 16 user tables, then compares the request's generation. Outside test mode,
   a separate reader then checks the user tables in `main`. If any contains a row, it saves and
   verifies a recovery snapshot in `auto_backup/` beside the database, regardless
   of exercise count. The reader and writer rely on the path identifying the same file.
   If the reader reports no user rows, the writer checks that result before deleting.
   A successful snapshot can rotate older copies even if Erase later fails or rolls back.
2. On the reserved connection, Erase checks the user tables again and validates historical
   protection indexes. It clears `workout_log` first, then the other tables in
   `OWNED_TABLES_DROP_ORDER`, with foreign keys enforced. It resets those tables' ID
   counters where present. On a converted database with both valid protection indexes,
   it drops only the plan index. SQLite removes that index's statistics too.
   It replaces the [reset generation](BACKEND_SCHEMA.md#reset_generation) once, even on an empty erase.
3. Before committing, Erase verifies the exact replacement generation, empty user tables,
   cleared counters and absence of the plan index. It compares the remaining
   [retained schema and data](BACKEND_SCHEMA.md#what-an-erase-actually-destroys)
   with their state before the deletes. A difference stops the commit.

A successful commit publishes the new generation on subsequent pages. A rollback keeps
the previous value. Pages opened before the commit can no longer write, and
`GET /api/plan_edits/<edit_id>` answers `unknown` for edits made before it.

A failure opening an existing file, checking for user rows or taking the snapshot returns
HTTP 500 `BACKUP_FAILED` before the deletes. Home shows “The recovery snapshot failed.
Your data was kept.” Erase does not quarantine a damaged file. An ordinary page request
that opens the database can quarantine it, change the journal mode or create a missing file.

If a statement or verification fails and rollback succeeds, Home shows “The erase failed.
Your data was kept.” (HTTP 500 `ERASE_ROLLED_BACK`). Examples include an invalid protection
index and an immediate foreign-key failure. If the commit or rollback itself fails, the
result is HTTP 500 `INTERNAL_ERROR` with “The app could not confirm whether your data was
erased.” This includes a deferred foreign-key error reported at commit.

Two database refusals return HTTP 409 without deleting any rows.

- `NO_DATABASE` means the file was missing or contained no tables. Erase does not create a
  file or touch one that appears after the missing-file check. Home can reload, but Plan
  can fail until restart. With a missing file or an empty database and a usable seed,
  startup can initialize the schema and load the catalog. Check the catalog afterward.
- `DATABASE_INCOMPLETE` means the file contains tables but lacks at least one of the 16
  user tables. A view cannot stand in for a table. Restart can restore missing tables in
  supported layouts. The restart tests cover a missing log and a group of five missing
  tables in an otherwise initialized database.

Restart cannot recover arbitrary edits or missing data. A view named `user_profile` or
`body_composition_snapshots` can block setup, as can a malformed historical catalog index.
In a file containing only a hand-built `user_profile` table, startup can add tables while
leaving the catalog empty. Recreating a missing `program_backups` or `user_selection`
table cannot recover deleted parents for surviving child rows. Preserve recovery copies
before retrying. See the [manual recovery instructions](../../README.md#restoring-one-by-hand).

The reset removes workout plans and logs, progression goals, volume plans, Backup Center
snapshots, body composition measurements, profile information, saved lifts, preferences,
calibration data and Fatigue Context settings. Erase keeps the existing exercise catalog.

Before confirmation, Cancel, Close, Escape and an outside click dismiss the dialog and return
focus to Erase All Data. After confirmation the dialog keeps focus inside, shows “Erasing data…”
and gives the client 30 seconds to receive a result. Home allows a fresh confirmation if the
request never went out or returned a direct HTTP 400 `VALIDATION_ERROR`, HTTP 409
`NO_DATABASE` or `DATABASE_INCOMPLETE`, or HTTP 500 `BACKUP_FAILED` or `ERASE_ROLLED_BACK`. A
redirect, unexpected reply or expired wait after dispatch produces an unconfirmed result. A
dispatched erase can
still complete after the wait ends. The result stays visible by Data Management and Erase stays
unavailable on that document while the user checks their data or recovery backups.

A 409 `STALE_GENERATION` or 503 `GENERATION_UNAVAILABLE` reply closes the confirmation and opens
the **Changes paused** dialog, which starts “Nothing was erased by this request.” and then gives
the refusal message. The user refreshes the page and confirms again if they still want to erase.

Home confirms completion after a direct HTTP 200 with the standard success response. The receipt
shows the exact `data/auto_backup/<filename>` or explains why Erase skipped the snapshot.
On a skip, `data.auto_backup` is `null` and `data.auto_backup_skipped` is `empty` (no user rows)
or `testing` (`TESTING=1`). The optional banner at the top of
Home also names the snapshot when available. Restoring a pre-erase snapshot requires manually
replacing the SQLite file. [Startup snapshot](#startup-snapshot).

About two seconds after success, Home normally reloads once. The receipt carries over only when
that specific reload completes in the same history entry. If the browser cannot transfer the
receipt, or the automatic reload stops while Home remains open, Home keeps the receipt and offers
a one-shot **Reload page** action. Back or Forward within the same Home document keeps the outcome
and the Erase lock, and retires any automatic transfer tied to the abandoned entry. Returning
after leaving Home clears the completed receipt, including when the browser restores the document
from its back/forward cache. An uncertain outcome stays locked while that document is active.

One limitation is accepted (#775). A browser can accept the transfer and then revoke session
storage as the old document leaves. The reloaded Home then opens without the receipt. The erase
is complete and Home sends no second request. A pre-erase snapshot, when one was written, is
still in `data/auto_backup/`. This is revisited only if a supported browser reproduces a loss
that stops the user from identifying their recovery snapshot.

---

## Plan — `/workout_plan`

**Purpose.** Build and edit routines. The workout plan list sits above the Add exercise panel.
On the first load of a populated plan, the first routine in environment, program and workout
order is selected. Choose All to see every exercise, or choose a routine tab to see its rows.
Each tab shows its exercise count. An empty plan offers Generate Starter Plan and Add first
exercise, which moves focus to the environment field.

**Initialization.** `initializeWorkoutPlan()` wires filters, the routine cascade, plan handlers,
the volume panel, the Routine Review disclosure, and the controls animation. It deliberately does **not** call
`handleRoutineSelection()` separately; doing so once left two live listeners on the hidden
`#routine` field and produced a duplicate `/get_all_exercises` fetch per navigation.

### Selecting what to add

| Control | Action type | Endpoint / behavior |
|---|---|---|
| Filters (muscle, equipment, difficulty, …) | Presentation → API | The filter section starts collapsed. Equipment options combine known spellings under Smith Machine, Medicine Ball, BOSU Ball and TRX. The exercise details panel still shows equipment as stored. Changes apply through `POST /filter_exercises` and update the exercise match count. Active filters are shown as removable chips even while the section is closed. Removing a chip clears that filter and refreshes the options. The server validates filter column names and returns `VALIDATION_ERROR` 400 for an unknown column |
| Exercise search | Presentation | The search field inside the exercise picker narrows already-loaded options client-side |
| Clear filters | Presentation → API | Clears the filters and chips, resets the routine cascade and reloads the catalog via `GET /get_all_exercises` |
| Routine cascade — environment → program → day | Presentation → API | Three dependent `<select>`s compose the hidden `#routine` value. Completing the cascade with a real day synchronously clears transient superset checkbox, row-highlight, and action-bar state, then — **only when no filter dropdown holds a value** — issues `GET /get_all_exercises`; with active filters it re-applies them via `POST /filter_exercises` instead. Empty intermediate values — including Clear Filters and the stateless page reset — do not clear that selection. The reset never unlinks a persisted superset or changes the plan rows on display. **The request carries no routine and returns the full catalog** — deliberately: the dropdown it feeds is an *add* control, so every exercise must stay offered no matter which routine already uses it. The former `GET /get_routine_exercises/<routine>` was removed (#888) because its URL carried the routine name; a request for it now gets a 404, and the app's log records write its path as `/get_routine_exercises/<redacted>` |
| Exercise `<select>` | API | On change, `GET /get_exercise_info/<name>` for metadata; `GET /api/user_profile/estimate?exercise=…` for the suggested numbers. When no estimate is available, Bodyweight, Recovery, Yoga, Stretches, Cardio, TRX, BOSU Ball and Band default to 0 kg. Other equipment, including Vitruvian, defaults to 25 kg. The page uses the server's list of exercise defaults if the request fails or the reply could not read the exercise. It then shows "Suggested values could not be loaded. Default values are shown. Check them before adding." and Add stays available. That warning waits for an Add Exercise warning on screen to finish, then shows if the same exercise is still selected. A unit switch asks for the explanation of the shown numbers again. If that request fails, or its reply could not read a listed exercise, the page removes the explanation and its "Reset to suggestion" control, shows no message and leaves the controls and the saved draft as they are |
| Weight / sets / min-rep / max-rep | Presentation | Local inputs. Sets and both rep fields retain their typed values through submission so validation can catch invalid counts. A value typed in any of the four after an exercise is selected stays when that exercise's suggested numbers arrive or fail to load. The Weight label shows "(per hand)" for a dumbbell suggestion, "(added load)" for Bodyweight and "(band resistance, if known)" for Band. The last two hints follow the selected equipment even when a log supplies the weight. The weight field's description names only the hint on screen |
| RIR / RPE | Presentation | Type, paste or step either whole number from 0 through 10. The other field immediately shows 10 minus that number. Focus stays in the edited field. The browser remembers the last valid pair together for this session. A blank or invalid draft cannot replace it |
| Restored controls and suggested effort | Presentation | For equipment that defaults to 0 kg, a logged zero with performed reps counts as a weight. A blank weight falls back to the planned weight, including a planned zero for that equipment. Last-set estimates and new learned suggestions use scored effort first. Only if neither score is usable do they use planned effort. Within each pair, use a valid whole RIR first, then a valid whole RPE. Zero counts. Restored controls use the same order within their saved pair. If no value is usable, use 3 RIR / 7 RPE. Light suggests 2 RIR / 8 RPE for 10–15 reps at 65% of 1RM. Applying a suggestion starts a new draft. A late estimate cannot replace a manual effort edit |
| Estimate trace toggle | Presentation | Expands the derivation behind the suggested numbers. The rounding explanation uses the equipment names shown in the filters |
| **Add Exercise** | API | `POST /add_exercise`. Add requires a complete, valid effort pair and sends both displayed values. Valid values append a row and refresh the table. The response includes the new row ID in `data.id` and the IDs of other rows in that routine at insertion in `data.peer_ids`. The week preview uses these IDs to tell whether the routine stayed populated during overlapping edits. If the active routine tab hides the new row, the success toast names the routine it was added to. A rejected submission shows the validation message and leaves the plan unchanged. An exercise that is already in the routine is refused with HTTP 400 and "Exercise already exists in this routine.", also when two Add requests overlap, so only one of them is saved. An exercise that is not in the catalog under exactly that name, such as one removed while the page was open, is refused with HTTP 400 and a message to refresh the page and choose another. A routine or exercise value that is not text is also refused with HTTP 400. While the selected exercise's suggested numbers are still loading, Add waits and then sends that exercise's values once, with any edits made before the click. An edit made while Add waits may be unfinished, so it stops the automatic send: when the suggested numbers arrive the edit is kept, a warning says the exercise was not added yet, and the next click saves what is displayed. The waiting Add also saves nothing and shows a warning if the exercise or routine changes, the selection is cleared or dropped by a filter, the plan is cleared, or the suggested numbers fail to load. A changed selection ends the wait at once. The filter result and Clear Filters confirmations do not replace that warning while it is on screen. On this page, confirming Clear Plan or sending a Starter Plan request also ends the wait at once, before that request is sent, so the earlier Add cannot enter the cleared or generated plan. No separate warning shows then. The Clear Plan or Starter Plan result message, success or failure, begins with "The exercise waiting to be added was not added." A later message can replace it like any other result message. A Starter Plan form refused before sending leaves the Add waiting. For cancellations from another tab and the late Add limit, see [Plan replacements in other tabs](#plan-replacements-in-other-tabs). After a failed load the controls show the equipment defaults with any manual edits, and the next click saves the displayed values. An exercise selected while another row is being saved still gets its own suggested numbers |

`GET /get_exercise_info/<name>` for an unknown exercise returns HTTP 404 `NOT_FOUND` — verified
live.

Routine Review compares the muscle roles, equipment, mechanic and utility of each exercise with the reviewed values using the same known spellings as the filters. Erectors and Erector Spinae match each other. Neither matches the broader Lower Back role for review credit. Unknown labels and movement patterns still require an exact match after trimming.

### Working with the plan list

Exercise cards appear in one column below 768 px and two columns from 768 px. Each card shows
the routine, exercise and prescription. Swap and video are available on the card and Details
reveals the editable numbers, execution style, superset selection and Remove action. From
1360 px the same rows appear in a table inside the list panel. In both naming modes it stacks
Primary, Secondary, Tertiary and Isolated in one Muscles column, the movement pattern above
the subpattern in a Movement column, and Stabilizers and Synergists in a Supporting muscles
column, and shows Min and Max side by side under Reps. Each value keeps its own label for
screen readers, and Min and Max keep their own **Edit Min Rep** and **Edit Max Rep** buttons.
The table scrolls horizontally only while it is wider than the list panel; at default app
scale it fits a 1920 px window in Scientific mode and, in Simple mode, windows from
1440 px.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| Table load / refresh | API | `GET /get_workout_plan` returns every plan row with its exercise metadata. Called on load and after any mutation |
| Inline field edit | API | `POST /update_exercise` with `{id, updates}`. Weight is limited to 0–1000 kg. A validation failure returns HTTP 400 `VALIDATION_ERROR`, keeps the last saved value visible and leaves all submitted fields unchanged. An edit that would make two rows of one exercise in a routine identical in sets, reps, RIR, RPE and weight also returns 400 and saves nothing. The exception is a row with an empty RIR or RPE: the plan table treats empty values as different, so such rows can be made equal and that edit is saved |
| Inline RIR / RPE | API | Edit either value to change both on that row, including the compact prescription. Enter or leaving the editor saves the pair once. Escape cancels, even after stepping. A blank reverts. Opening and leaving a historical pair preserves it. Deliberately retyping one value updates its companion if needed |
| Drag to reorder | API | Drag by the handle in either layout. A linked partner moves alongside the dragged exercise. `POST /update_exercise_order` saves the order as an atomic batch. Invalid entries return `VALIDATION_ERROR` 400. A batch that names a row no longer in the plan returns `NOT_FOUND` 404 and changes no position, also for the rows that are still there. The list reloads the saved order after validation or write failures |
| Remove row | API | `POST /remove_exercise` removes the selected exercise and its linked logs and clears any surviving superset links in that group together. For each exercise named in those logs, the same transaction recalculates existing learned strength from surviving scored sets or clears it when none are usable. The response includes the IDs of the rows left in that routine at deletion in `data.remaining_ids`, an empty list when none remain. The week preview uses these IDs to tell whether the routine stayed populated. If the deletion fails, all rows and links are preserved. A non-numeric id returns `VALIDATION_ERROR` 400. The page names each removal with a new ID in the `X-Plan-Edit-ID` header. If the reply is lost, it asks `GET /api/plan_edits/<edit_id>` whether the removal committed. If it did, the page shows the saved reply as a normal success. It waits while the removal is still running and never sends it again. If the outcome cannot be established, it shows the usual "Unable to remove exercise" message, and the row may already be gone on the next refresh. A malformed edit ID returns `VALIDATION_ERROR` 400 and a reused one returns `EDIT_ID_REUSED` 409. Neither removes anything |
| Replace exercise | API | `POST /replace_exercise` — **see the three-outcome table above**. Candidates share the current exercise's primary muscle and equipment in any known spelling, so `glutes` with `dumbbell` can replace Gluteus Maximus with Dumbbells. The muscle itself must match, never only its group: Lower Back is not replaced by Erector Spinae. Text the vocabulary does not know matches identical text only. The current exercise and the routine's other exercises are never offered |
| Link superset | API | Select two exercises in the list, then choose Link as Superset. `POST /api/superset/link` requires exactly two ids. The linked exercises each show the same neutral Superset badge and side rail |
| Unlink superset | API | `POST /api/superset/unlink`. The request finds the superset and unlinks it in one step that other writes cannot interrupt. A Backup Restore at the same moment therefore either finishes first, and the request returns `NOT_FOUND` 404, or finishes second, and its restored supersets stay linked. If another write keeps the database busy for 30 seconds, the request fails with an error and changes nothing |
| Execution style | API | `GET /api/execution_style_options`, then `POST /api/execution_style` |
| Any edit of a row that is no longer in the plan | API | The row was removed, or the plan was replaced by Clear Plan, a Starter Plan with Overwrite or a Backup Restore, on this page or in another tab. Inline field edit, RIR / RPE, reorder, Remove, Replace, Link, Unlink and Execution style all return HTTP 404 `NOT_FOUND` and save nothing. The page shows a warning that the exercise is no longer in the plan, then reloads the list, the volume panel and the Routine Review. This also applies when a tab missed a [plan replacement notice](#plan-replacements-in-other-tabs) or another tab removed a single row (#1100) |
| Video / image preview | Presentation | Curated videos open in a modal. The video button opens a YouTube search in a new tab when the exercise lacks a valid video ID. Thumbnails show a preview on hover or focus. The plan table is built client-side, so its media path is validated in JavaScript by `resolveExerciseMediaSrc()` — a mirror of the server-side shape rules in `utils/media_path.py`. The video itself loads from YouTube and needs internet ([third-party assets](#third-party-assets--all-served-locally)) |
| Routine tabs | Presentation | Filters displayed rows. Rows whose routine name is blank or only whitespace share one **Unassigned (no routine name)** tab, shown last; the page never opens on it. The table's Routine column shows the same text for them. A routine whose name reads like another tab's, such as one named `all`, gets a suffix: "all (routine)" |
| Volume targets | Presentation → API | Opens the right-hand drawer. The page loads `GET /api/volume_progress` on initialization and refreshes after changes that affect volume. Use the close button, Escape or the backdrop to dismiss it. The open state is stored locally |
| Review this routine | Presentation → API | Opens a read-only review below the routine tabs. It starts closed on every page load and nothing about it is stored. On the All tab it sends `GET /api/routine_review`, which reviews all routines once each; on a routine tab it sends `POST /api/routine_review` with `{"routine": "<name>"}` in the JSON body, so no routine name appears in a URL. On the Unassigned tab it sends nothing and shows a note on how to review those rows through All and the week preview. A request whose query string carries `routine` gets HTTP 400 `VALIDATION_ERROR`. Success shows the prescribed sets, the credits per Basic muscle with the exercises that earn them, a detail per exercise, and the sets that were not counted and why. A scope with no rows shows "No exercises to review." A failed request shows "Review unavailable · Retry" in place, with no toast, and the plan stays editable. While open, the review reloads after a tab change and after every saved plan change; while closed it sends nothing. Its credits are a separate count from Volume targets and from the Analyze views of planned volume, [Weekly Summary](#weekly-summary--weekly_summary) and [Session Summary](#session-summary--session_summary) ([ADR-016](../DECISIONS.md)) |
| Preview a week | Presentation | Shown inside the review on the All tab when the plan has exercises; the heading then reads "Week preview (not saved)". It lists each routine once, in the routine tabs' order, then an **Unassigned (no routine name)** entry for rows with no routine name, each with a count of how many times it occurs this week, a whole number from 0 to 7. Every count starts at 0, and the review asks the trainee to choose this week's routines. A count change updates the week's prescribed sets, muscle credits and uncredited sets at once and sends no request. Each line shows its routine's count, for example "6 sets (3 × 2 sessions of <routine>)". An entry outside 0 to 7 or not a whole number is not applied. Counts survive tab changes, closing the review and edits to a routine that still has exercises. Removing its last exercise forgets its count, so a routine added again starts at 0. While Starter Plan is updating, the count inputs are read-only until the plan refreshes. Replaced routines start at 0. A count can also reset to 0 if another tab replaces every row the page relies on before the next refresh, including rows you just added, or if you remove the last exercise the page shows while an addition fails without confirming that nothing was saved. If a removal reply is lost, the page uses the receipt from the server to keep the count for a routine that still has exercises. If it cannot confirm the removal and no known row survives, the count resets to 0. Clear Plan and reloading the page reset every count. Nothing is stored. With every count at 1, the week matches the review on All. If a set or round count is too large to calculate accurately, the preview hides the totals and asks the trainee to reduce the counts. When a refresh fails, the counts stay beside "Review unavailable · Retry" and no totals show until Retry succeeds. Weekly Summary, Session Summary and Volume targets count each routine once and ignore the preview's counts. Its credits are a separate count from Volume targets and from the Analyze views of planned volume, [Weekly Summary](#weekly-summary--weekly_summary) and [Session Summary](#session-summary--session_summary) ([ADR-016](../DECISIONS.md), [ADR-017](../DECISIONS.md)) |

Plan sets and rep bounds must be whole numbers of at least 1, within SQLite's integer range.
Inline edits apply these bounds to the submitted count fields. Minimum reps must be at most
maximum reps when both are usable. An inline edit can repair either field when the stored
companion is invalid. The two rep bounds can also be repaired together in one request.
A blank inline count edit reverts to the saved value without sending a write. After a
successful save the cell shows the stored number, so `08` displays as `8`.

### Plan-level actions

Export to Workout Log is in the page header. More opens the menu for Export All Tables,
Backup Center, Generate Starter Plan and Clear Plan.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| **Generate Starter Plan** | Presentation → API | The modal collects days, environment, experience, goal, volume scale, movement restrictions, equipment and up to two priority muscles. An exercise can fill only a slot with its stored movement pattern. A blank pattern is inferred on load. An explicit `unassigned` pattern keeps the exercise out. A preferred subpattern affects ranking within that slot. **No Overhead Movements** (API field `no_overhead_press`) excludes overhead presses, overhead raises and exercises that hold a weight overhead while keeping dips and ordinary front raises eligible, and **No Deadlifts** excludes deadlifts while keeping other hinges eligible. Each exercise needs an explicit equipment type supported by the environment, including Bodyweight. If the request lists equipment, the exercise must also match that list. The optional API filter `target_muscle_groups` requires a matching primary or secondary muscle. Blank and unassigned roles cannot match. The modal’s priority muscles adjust volume without restricting eligibility. A generated routine never lists an exercise twice: a slot whose only matches are already in the routine stays empty, so a narrow equipment selection can give a shorter routine. The same exercise can still appear on different days. Each exercise starts from a load for its movement pattern and experience level, fitted to the exercise in both measurement systems. It starts at 0 when no sensible number exists: Bodyweight, Band, TRX and BOSU Ball exercises, pull-ups, chin-ups and dips including the assisted machines (Machine Dips keeps its load), and one-leg hinges such as single-leg and figure-four hip thrusts. Lunges, split squats, step-ups and other one-leg squats start at half the squat load. That half is deliberately light and not a measured ratio. Dumbbell exercises in the squat, hinge, press, row and pulldown patterns start at half, because dumbbells are recorded per hand. A dumbbell lunge gets both halves. Starting loads are estimates to adjust. Plans and logs that are already saved keep their weights (#1080). The page sends `POST /generate_starter_plan` after earlier plan membership edits settle and waits for its outcome before sending later edits. An Add Exercise still waiting for its suggested numbers has not been sent, so it ends when this request is sent, with or without Overwrite (see **Add Exercise**). Overwrite, append and merge save all generated exercises together. If any row fails to save, the plan has no exercises, or an empty routine would erase a saved routine or its copies, the existing plan and logs stay unchanged. The server returns HTTP 200 with the generated preview, `data.persisted: false` and `data.persist_error`. The page shows the error and keeps the modal open for retry. Only Overwrite [notifies other Plan tabs](#plan-replacements-in-other-tabs). A successful overwrite removes the replaced routines and their linked logs. It updates existing learned strength once per affected exercise using the remaining history. Preview, append and merge leave learned strength alone. Dropdown options are **hardcoded in the template**. The page does not call `GET /get_generator_options`. That endpoint lists each known equipment type once under its filter name. The generator accepts both the original checkbox values and the displayed names. Selecting zero equipment blocks submission. The page warns when it trims more than two priority muscles to two. |
| Export to Workout Log | API → Navigation | Finish saving effort before exporting. New logs copy the stored targets exactly and start with empty scores. `POST /export_to_workout_log` validates the full plan before adding log rows or skipping duplicates. It adds one log for each plan row without a linked log and preserves all existing logs. If a write fails, none of the new logs are saved and the import can be retried. Invalid sets or reps return HTTP 400 `VALIDATION_ERROR` with the affected routine (**Unassigned (no routine name)** for a row with no routine name), exercise and reason, and no row is imported until that plan row is corrected inline. After a successful import, the browser navigates to `/workout_log` after ~1.5 s. |
| Export All Tables | Download | A `GET /get_workout_plan` precheck reads the saved plan; an empty plan shows “No exercises to export” and a failed read shows “Failed to export to Excel”; neither sends an export request. Otherwise `GET /export_to_excel?view_mode=…`, response read as a blob and saved via a temporary `<a download>`. The global loading spinner shows from that request until the response body has been read, and activating the control again while an export is running does nothing. The `view_mode` value is read from `localStorage`. A server failure (for example a failed isolated-muscle statistics read) returns HTTP 500 with `EXPORT_FAILED`, and the download does not start. The error toast shows the server's message, which names the plan rows to fix when an invalid rep range caused the failure, followed by `(Request ID: …)`, with a 30-second auto-hide delay. A network failure or an error reply that is not a JSON envelope shows “Failed to export to Excel”. The server names the file `workout_tracker_summary_<YYYYMMDD_HHMMSS>.xlsx` (host local time); a response without `Content-Disposition` is saved as `workout_plan.xlsx`. A successful read with no mappings permits a workbook without the Isolated Muscles sheet |
| Backup Center | Navigation | → `/backup?intent=browse` |
| Clear Plan | Presentation → API | The dialog warns that clearing the plan deletes its exercises and any workout log entries imported from it. Confirming ends an Add Exercise still waiting for its suggested numbers (see **Add Exercise**) and sends `POST /clear_workout_plan`, which deletes all plan exercises and their linked logs together and preserves unlinked logs. The app updates existing learned strength from surviving scored sets, even with suggestions off. Exercises with no usable sets lose their learned values. On this page a successful clear also clears the exercise selection, keeps the routine, resets the six Workout Controls to the page defaults and removes their stored values. A failure leaves the plan, logs, learned strength, selection and controls unchanged. Clear Plan [notifies other Plan tabs](#plan-replacements-in-other-tabs). |

Unexpected Add Exercise storage failures return HTTP 500 / `INTERNAL_ERROR` with
`Failed to add exercise`; expected input problems retain their specific validation
messages. If starter-plan storage fails, generation still returns HTTP 200 and its
generated data with `persisted: false` and `persist_error: "Failed to save generated plan"`.

### Plan replacements in other tabs

Clear Plan, Starter Plan with Overwrite and Backup Restore notify other Workout Plan
tabs in the same browser and origin (#1100). The tab performing the action keeps
working without a page reload. Ordinary row edits send no notice.

- When the request starts, a receiving tab cancels any Add still waiting for suggested
  values. It immediately names the action and says “The exercise waiting to be added
  was not added.” This holds even if the server later refuses the replacement. A
  refusal causes no further warning or refresh.
- On success, or if the result is unknown, the tab names the action in one warning
  and refreshes the list, volume panel and Routine Review. The warning starts with
  the same sentence if the tab canceled an Add. A draft on a removed row disappears
  without sending an edit. An open editor on a surviving row keeps its draft.
- A background tab shows the latest warning again when it becomes visible.

**Late Add limit.** An Add already on its way can still save one extra row.
If you click Add in another tab after it receives “started” but before it receives
“finished”, the refresh does not cancel that new Add, even if it is still waiting
for suggested values. A tab that misses the notice can also add a row. This can
happen in a frozen tab, a different browser or a page using `127.0.0.1` instead
of `localhost`. You can remove the extra row from the plan.

---

## Log — `/workout_log`

**Purpose.** Record what was actually performed against what was planned. Each row carries both
the `planned_*` snapshot and the `scored_*` values.

Below 1360 px each exercise appears as a card. Two cards fit per row from 768 px.
Each card shows its planned prescription and editable logged reps, weight and RIR.
A logged RPE or an RPE-only prescription adds RPE to the main row. A card too narrow
for its logged fields on one row wraps them onto two. Details opens the
remaining values, Last Progression, Reference Video and Delete Entry. On desktop,
the Planned and Logged groups have individually sortable field headings. Number
columns sort as numbers, so zero and decimals take their numeric place, and Last
Progression sorts by its saved date. A sort waits for pending score and date edits,
then uses the confirmed values. Empty dates and missing or cleared numbers sort last
in both directions. The Routine column shows **Unassigned (no routine name)** for a row with no
routine name, and sorting still uses the stored name.

On an assisted pull-up, chin-up or dip machine the weight is help, so less is better. A
planned weight of 0 there reads **Choose assistance**, here and on Workout Plan. Entering
a weight in the plan replaces the text there. An imported log row keeps its planned 0, so it
keeps the text after help is logged. The stored value and the API stay the number 0. Such a
row shows no weight comparison, because there is no target. More reps, a lower RIR or a
higher RPE than planned still marks it Achieved.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| Import from Plan | API | Finish saving scores before importing. Each new log copies the stored targets, including fractional or missing values, with empty scores. `POST /export_to_workout_log` validates the full plan and adds one log for each plan row without a linked log. All new logs are saved together and existing logs are preserved. If a write fails, the import can be retried with every existing row intact. |
| Logged weight / min reps / max reps | API | `POST /update_workout_log` with `{id, updates: {field: value}}` per field. Enter or leaving the editor saves a changed value once. Escape discards the draft, including spinner changes. Clearing a saved score sends `null` |
| Logged RIR / RPE | API | Edit either whole number (0–10) to update both scores. Enter or leaving the editor saves them together via `POST /update_workout_log`. Escape discards both drafts. Deliberately clearing either score saves two nulls. Each successful score save triggers one calibration attempt. A calibration failure leaves the scores saved |
| Last Progression | API | Pick a date in the calendar or enter YYYY-MM-DD and press Enter. The first column follows Configuration. Escape cancels. `POST /update_progression_date` takes `id` and `date`. An explicit empty string or JSON null clears the saved date and the editor shows **Set Date**. Omitting `date` returns HTTP 400. |
| Progression status check | API | `GET /check_progression/<log_id>` |
| Delete row | API | `POST /delete_workout_log` |
| Any edit of a log entry that is gone | API | A Backup Restore, Clear Plan, a Starter Plan with Overwrite or Clear Log, on this page or in another tab, can delete the entry while this page still shows it. A score, a progression date or a delete for such an entry returns HTTP 404 `NOT_FOUND`. The same 404 applies if the entry disappears between lookup and write. A refused score or delete skips learned-strength recalculation, preserving any manual reset (#1100) |
| Clear Log | Presentation → API | The dialog warns that all logged data is deleted and that suggestions learned from it are reset. Confirming sends `POST /clear_workout_log`, which deletes every log entry and every learned calibration together, also when learned suggestions are off. Reference lifts (including promoted ones), preferences, calibration settings, transfer ratios, ignored transfers and the plan are kept. If either deletion fails, both are preserved and the page shows an error. Clearing an empty log still removes leftover learned calibrations and says so, which repairs a log that was cleared before this behavior existed |
| Reference video / thumbnail | Presentation | A curated video opens the shared video modal. The video button opens a YouTube search in a new tab when the exercise lacks a valid video ID. The Workout Plan's lookup (`resolve_exercise_media_path()`) uses a stored media path when it passes validation and otherwise looks for a bundled picture. This page is server-rendered, so its media path is revalidated at render by the `safe_media_path` Jinja filter — the only template in the application that uses it. The video itself loads from YouTube and needs internet ([third-party assets](#third-party-assets--all-served-locally)) |

Effort edits leave the source Plan and imported targets intact. Each indicator compares its
score to its own target. For example, scoring RIR 1 against a historical 1/7 target gives
1/9, with RIR on target and RPE higher. With no other scores, the badge reads **Achieved**.
Changing planned RPE also changes RIR and can affect effective sets and fatigue. Logging
RPE supplies scored RIR, so effort alone can make a log count toward fatigue.

On both pages, a pending save locks both effort fields on that row. Other rows remain
editable. A rejected edit restores the confirmed values and shows an error. If the reply
is lost, reload to check what was saved. Historical values survive unrelated edits and
transfers, including half steps and pairs that do not total 10.

For API writes, one number determines both values. Two numbers must sum to 10.
Invalid, fractional or conflicting effort rejects the entire request with HTTP 400
`VALIDATION_ERROR`. Add accepts omitted or null values but rejects empty strings.
Plan edits reject explicit nulls and blanks. Log edits accept null or an empty string
as a clear, except alongside a number. Omitting both keys on update preserves effort.

Logged reps accept whole numbers of at least 0 within SQLite's integer range. The minimum cannot
exceed a usable maximum. A saved value displays as the stored number, so a zero displays as `0`,
including after reload, and its progression indicator is shown. A clear displays as `--`. Invalid drafts show a warning and keep the last saved value visible. If the server
rejects a scored edit, it returns HTTP 400 `VALIDATION_ERROR` and leaves the row unchanged.

Neither `GET /export_workout_log` nor `GET /get_workout_logs` has any control bound to it in the
current templates — the page's rows are server-rendered, so the log page never needs to fetch
them. Both are listed in *Known discrepancies* below. The log is also a sheet in Export All
Tables, which refuses when the saved plan is empty. Clearing the plan, or deleting a plan row,
also deletes the log rows imported from it, so an empty saved plan leaves only detached log rows:
older rows with no plan link. Historical conversions keep those links empty, including when a matching plan row exists. No control exports those
while the plan is empty. Opening `/export_workout_log` directly in the browser still downloads
them.

| Read | Healthy result | Read failure |
|---|---|---|
| `GET /workout_log` | HTTP 200 with the normal table, including zero rows when the log is empty | HTTP 500 with “Unable to load workout log.” Browser navigation shows the shared error page. JSON and XHR requests receive `INTERNAL_ERROR`. This describes the current page load, including when navigation follows a successful import. |
| `GET /export_workout_log` | An XLSX attachment when rows exist, or HTTP 404 with JSON `NOT_FOUND` when the log is empty | HTTP 500 with JSON `INTERNAL_ERROR` and no attachment |
| `GET /get_workout_logs` | HTTP 200 with the log list in the JSON success envelope's `data` field, including `[]` when empty | HTTP 500 with JSON `INTERNAL_ERROR` |

---

## Weekly Summary — `/weekly_summary`

**Purpose.** Volume per muscle across the whole program, with effective and raw counts side by
side, a per-muscle volume classification, and movement-pattern coverage.

**This page describes the plan, not the log — and there is no date window.** The query joins
`user_selection` to `exercises` and never touches `workout_log`. `calculate_weekly_summary()`
takes no date argument. The page's own `<title>` says **"Plan Volume Summary"**, which is the
accurate name.

Three specifics that are easy to state wrong:

- **"Frequency" is not sessions performed.** It counts how many distinct routines give that
  muscle at least 1.0 effective sets.
- **The `method` query parameter is accepted and ignored.** It is retained so older callers do
  not raise; it changes nothing.
- **The volume-class badge always derives from effective sets**, even when the displayed number
  is raw. A second legacy classifier computed from the displayed number is emitted alongside it
  under a different key.

### Modes

| Control | Action type | Behavior |
|---|---|---|
| Muscle Contribution Mode `<select>` | API | Re-requests `GET /weekly_summary?contribution_mode=total\|direct` with JSON headers. `TOTAL` credits primary 100%, secondary 50%, tertiary 25%; `DIRECT_ONLY` credits primary only. A failed isolated-muscle read returns HTTP 500 with `INTERNAL_ERROR` and the table shows “Failed to load data.” |
| Export workout data | Download | Uses the Plan page's Export All Tables handler, including its saved-plan precheck. A populated plan downloads the workbook; an empty plan shows “No exercises to export” and sends no export request. |
| Pattern coverage panel | API | `GET /api/pattern_coverage`. A failed read shows a local unavailable message and leaves the volume table usable. Set counts and warnings name rows with no routine name **Unassigned (no routine name)**. Names made of different whitespace keep separate counts, so that label can appear more than once. |
| **Projected fatigue badge** | Presentation + Navigation | Shows the planned week’s score and band, confirmed empty state, or unavailable message. The info tooltip and “View per-muscle breakdown” link remain available. |
| Collapsible explanation | Presentation | `<details>` block |

**`counting_mode` has no UI control.** It is a query parameter (`raw` / `effective`, default
`effective`); the page renders both counts side by side instead of switching between them.
Unrecognized values for either mode fall back to the default rather than erroring.

If the isolated-muscle statistics read fails on initial navigation, the page returns HTTP 500
and shows the shared error page. A successful read with no matches leaves the page available
and hides the isolated-muscle panel.

### How the two numbers relate

Effective sets are computed in **two stages**, and collapsing them into one formula is the most
common way to get this wrong:

1. **Per row**: `effective = raw_sets × effort_factor × rep_range_factor`. No muscle weighting yet.
2. **Per muscle**: that value `× the muscle's contribution weight` (1.0 / 0.5 / 0.25).

`CountingMode.RAW` sets the effort and rep-range factors to 1.0 — **and nothing else.** The
muscle-contribution weighting still applies. So in `TOTAL` mode a 3-set bench press contributes
**1.5 raw sets** to Triceps. That is correct behavior, not a rounding bug.

Two threshold details worth knowing before reading a boundary: the session-volume bands are
lower-inclusive and upper-exclusive, so exactly 10.0 classifies as borderline despite a docstring
saying "≤10 OK"; and the rep-range factor keys off the *average* of min and max, so a 5–8 range is
read as 6.5 rather than as two endpoints.

Those rep-range bands are **total** — every positive average lands in one, with no gap
(`DECISIONS.md` ADR-009 ruling 2): under 6 → 85%, 6–20 → 100%, over 20 up to 30 → 85%, over 30 →
70%. A rep range that is not set, or whose average is zero or negative, stays neutral at 100%.
*(Superseded wording, kept because it described real behavior until 2026-08-30: "an average landing
between buckets matches none of them and falls through to 1.0." That fall-through was the defect
ADR-009 removed — an average of 30.5 scored 1.0, above both its neighbours.)*

> Effective sets, the volume class, and the coverage warnings are **informational**. Nothing here
> adjusts a plan value, blocks an input, or gates a control.

---

## Session Summary — `/session_summary`

**Purpose.** The same volume picture, grouped by routine, with an optional date window and
per-session averages.

| Control | Action type | Behavior |
|---|---|---|
| Routine filter | Page address | Session Summary takes a routine only from its own address (`/session_summary?routine=<name>`), and no control builds that address. Each time a person opens, reloads or returns to such an address, that page-load request carries the name, and the development server prints it in that request's line, once per page load. While a routine is present, the page's own refreshes send it in a POST body, so they do not repeat it. Without a routine, refreshes are unchanged. The rows and the projected fatigue badge are scoped to that routine |
| Start / end date | Page address | `start_date` / `end_date` in the same address. They limit logs only and travel with the routine: in the POST body when a routine is present, in the GET query string otherwise |
| Muscle Contribution Mode | API | The initial refresh, contribution changes and navbar muscle-name changes preserve the URL’s routine and either date bound. With a routine, each refresh is `POST /session_summary` with `Content-Type: application/json` and a JSON body holding `routine`, any date bound and `contribution_mode`; it answers JSON only, with the same data as the JSON GET. A body that is not a JSON object, a blank or non-string `routine`, or a `routine` in the POST's query string gets HTTP 400 `VALIDATION_ERROR`, and the value is not echoed. A non-string `start_date`, `end_date`, `counting_mode` or `contribution_mode` in the body gets the same 400. Without a routine, each refresh is the `GET /session_summary?contribution_mode=…`, with either date bound in the query string. Categories and isolated muscles remain global. A failed isolated-muscle read returns HTTP 500 with `INTERNAL_ERROR` and the table shows “Failed to load data.” |
| **Projected fatigue badge** | Presentation + Navigation | Shows the selected planned routine or the heaviest planned routine, which reads **Unassigned (no routine name)** when it has no name. The date range limits logs only. The breakdown link stays available if the projection fails. |
| Export workout data | Download | Same handler and saved-plan precheck as Weekly Summary. |

If the isolated-muscle statistics read fails on initial navigation, the page returns HTTP 500
and shows the shared error page. A successful read with no matches leaves the page available
and hides the isolated-muscle panel.

**Rows with no routine name.** The Routine column shows **Unassigned (no routine name)**. Rows with
an empty name share a group with a routine really named `Unassigned`. When that routine contributes
to the group in the current Muscle Contribution Mode, the group reads `Unassigned`. The badge keeps
the two apart, so it can still name the rows with no name as the heaviest routine. Names made of
different whitespace stay separate groups with the same label. In the JSON, `routine` holds the
grouping key and `routine_label` the text shown.

**What the date window actually filters.** Volume comes from `user_selection` — the plan. Session
counts come from `workout_log`. The date range filters **only the log side**. So narrowing the
range changes the per-session denominator and the warning level; it never changes the volume
totals. With nothing logged in the window, `sets_per_session` is `null` and the warning level is
`no_data` rather than zero.

The filter and session count use the same local calendar as Fatigue. A session day is
the day the workout was added to the Workout Log, in the computer's time zone when the
summary is calculated. Changing that time zone can move past workouts to a different
day, changing per-session averages, warnings, and the dates in newly exported workbooks.
The Excel `session_date` header note identifies the exporting computer's local calendar.
The Workout Log sheet records `created_at` in UTC.

The same two-stage effective-set arithmetic and the same informational-only rule apply.

---

## Fatigue — `/fatigue`

**Purpose.** A per-muscle fatigue readout over a selectable period — a body heatmap above a
detailed bar list. **This page makes no API calls at all.** Everything is server-rendered, and the
one module it loads reads its data from a `<script type="application/json">` block the server
embeds rather than fetching anything.

| Control | Action type | Behavior |
|---|---|---|
| Period `<select>` | Navigation | Auto-submits its form on change — `GET /fatigue?period=…`, a real navigation and full page reload. There is no Apply button; a submit button exists only inside `<noscript>`, labelled "Update" |
| Body map panel | Presentation | A `<details>` element, open by default. Collapsing it is browser-native; no state is persisted |
| Planned / Logged channel buttons | Presentation | With both channels available, the buttons recolor the figures and update their accessible names and the visible caption. With one channel, the caption identifies it and the switch stays hidden. |
| Body map figures | Presentation | Two SVGs, front and back, colored by each muscle's existing fatigue band. Regions with no reading stay gray |
| Legend | Presentation | Band swatches with text labels |
| Link to Plan | Navigation | When the current plan is empty and the selected period has no logs, the empty state links to `/workout_plan`. The period selector remains available for earlier logs. |

### The body map is a second view of the same numbers

It introduces no metric. The colors come from the same `muscle_rows` the bar list below renders,
so the map and the list can never disagree.

Three details that would otherwise read as bugs, all stated in the page's own copy:

- **Three muscles have no region of their own.** Front-Shoulder and Rear-Shoulder are represented
  by the Middle-Shoulder region; Middle-Traps is represented by the upper-back region, which the
  taxonomy routes to Traps. All three still get their own bar in the list below.
- **Unread regions stay gray**, and the caveat explaining that sits *above* the figures, because
  the per-region detail is hover-only and a touch user never sees it.
- **The panel is progressive enhancement.** With JavaScript off the figures never mount and a note
  stands in for them; the bar list is the primary view and is unaffected. On a page with no
  planned or logged data the panel is not rendered at all.

### What the numbers are, and are not

- **Fatigue uses raw sets.** `CountingMode` is deliberately not consulted, so the fatigue figure
  never changes when a summary page's mode changes. Fatigue and effective sets are **separate
  pipelines** that happen to share the muscle-contribution weights.
- **The headline percentage column is an index, not a volume percentage.** It is
  `100 × fatigue_score / MRV_landmark` (`percent_of_mrv` internally; the page labels it
  "% of typical recoverable range" and never says MRV to the user). The score accumulates
  `per-set fatigue × sets × role weight`; the landmark is a weekly **set count**. Those are not
  the same unit — read the column as "score relative to this muscle's recoverable-volume
  landmark", never as "percentage of your weekly volume".
- **Twelve muscles have landmarks.** Front-Shoulder, Rear-Shoulder, Lower Back, Hip-Adductors,
  Middle-Traps, Neck, and the `Unassigned` sentinel have none, and render `—` with a neutral band.
- **There is no decay.** Phase 1 "weekly" means *the set of routines passed in*, not a rolling
  time-decayed window — the plan source has no date column, so date bucketing is the caller's job
  and the aggregate is a plain sum.
- Logged rows count on the calendar day, in this computer's time zone, on which they were added
  to the Workout Log (Export to Workout Log or Import from Plan). Scored results use that same day.
  **This week** starts on the weekday chosen in Configuration on or before today and includes seven
  consecutive local dates. Both endpoints appear even when the week is empty. Changing the
  setting regroups existing workouts without moving dates. **Most recent session** still uses
  the latest logged day and **Last 4 weeks** still covers today and the preceding 27 dates.
- **A logged row whose `scored_*` fields are all NULL contributes zero.** With `this_session`
  selected and nothing logged, the window is empty rather than an error.
- **Stimulus-to-fatigue ratio renders `—` when fatigue is zero**, rather than infinity.
- **The bands are literature-anchored defaults.** They were reviewed once against felt labels and
  no threshold was changed. They are not calibrated to this user, and they are not a target.

### Two different fatigue surfaces — do not conflate them

| Surface | Where | Gated? |
|---|---|---|
| **Projected fatigue badge** | Weekly Summary and Session Summary | The badge renders on every HTML page request. It uses the current plan and has no settings check. |
| **Fatigue context block** | Progression estimates and suggestions | **Yes.** Controlled from Configuration by `fatigue_context_settings.enabled`, which is **off by default** |

Only the second is the opt-in one. Both are independent of `CountingMode` and `ContributionMode`.

The badge's own tooltip states the constraints plainly: it reads planned routines rather than
logged sets, and it ignores the Counting Mode toggle.

> Everything on this page is descriptive. It does not gate, warn-and-block, or adjust anything.

---

## Progression — `/progression`

**Purpose.** Double-progression guidance per exercise, and user-created goals.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| Exercise `<select>` | API | `POST /get_exercise_suggestions`. Each option reads routine, then exercise; the routine is **Unassigned (no routine name)** when the plan row has none |
| Current value lookup | API | `POST /get_current_value` with `{exercise, goal_type}` |
| Goal form (option, metric, current, target, date) | API | `POST /save_progression_goal` accepts the clicked card title in the optional `progression_option` field. An unknown title, a title paired with the wrong metric, or an empty body returns HTTP 400 (`VALIDATION_ERROR`). Metric-only requests still work. |
| Date field | Presentation | Goal Date is required and starts at four weeks from today. The calendar starts with the weekday selected in Configuration and allows today or later. Both this field and Last Progression fall back to native date entry if Flatpickr is unavailable. |
| Complete goal | API | `POST /complete_progression_goal/<id>` |
| Delete goal | Presentation → API | Modal, then `DELETE /delete_progression_goal/<id>` |
| Current Goals table | Presentation | Labelled cards below 768 px and a seven-column table from 768 px. The focusable table region scrolls horizontally when its contents overflow. The “Scroll sideways to see all goal columns.” hint appears and describes the region only while it overflows. |

**Goal Type** identifies the card the trainee chose. Two goals can have identical values and different titles.
Older goals show their original title when the stored type identifies a single option, including **Technique Improvement**.
Older metric-only weight, reps and sets goals show **Weight · strategy not recorded**, **Reps · strategy not recorded**
or **Sets · strategy not recorded**. The delete dialog shows the same label and uses the stored metric to decide
whether to show Current and Target. In the Excel **Progression Goals** sheet, **Progression Option** carries the
same label beside the existing `goal_type` column. For an assisted exercise, the saved
row, delete confirmation and workbook describe the actual change in assistance. A move
from 103 lb to 98 lb reads **Reduce Assistance**. The stored option identifier stays intact.

### What the suggestion is, and is not

- **The page returns a list, not a decision.** A technique note and three manual options are
  appended on every call regardless of status. The double-progression verdict is one card among
  them.
- **There are three statuses**: `increase_weight`, `increase_reps`, `maintain`. `reduce_weight`
  is not a status — it appears as a *suggestion* inside the `increase_reps` branch when the
  lifter has been below the minimum twice consecutively. Metric also requires over 5 kg, except
  on assisted machines.
- **Missing effort data counts as acceptable effort.** With both RIR and RPE absent, the effort
  check returns true, so a weight increase can be suggested from rep data alone.
- **Progression starts at the actual load.** Metric keeps the existing 2.5 kg default and
  5 kg experienced step. Imperial uses 5 lb for novices and 10 lb for experienced lifters,
  following Profile experience unless the request specifies `is_novice`. Improvement adds
  one step, or subtracts it for assisted lifts. Regression reverses the direction. Reductions
  stop at zero. Explicit targets, including zero, take priority over suggestions.
- **On assisted machines the weight is help**, in both systems. The weight card starts from the
  newest logged help, else from the planned help. A planned 0 is a setting nobody chose, so
  without any other help the card asks the user to choose it and the goal form opens with empty
  values. A logged 0 at the top of the range says that no assistance is left to
  remove and gives no target. After two misses at 0 the card suggests one step of help. The
  learned suggestion on Workout Plan and Profile follows the same decision, including repeated
  misses, so it equals the target on the first card whenever both exist. Learning needs a logged
  set with at least one rep, so after only failed sets there is a target but no learned suggestion.
- **Nothing is written back to the plan.** Every write on this page lands in `progression_goals` —
  insert on save, update on complete, delete on delete — and all three are explicit user actions.
  `user_selection` is never touched, so acting on a suggestion means editing the plan yourself.

---

## Volume Splitter — `/volume_splitter`

**Purpose.** Distribute weekly sets across training days, save a volume plan and choose which plan supplies volume targets on the Plan tab.

| Control | Action type | Endpoint or behavior |
|---|---|---|
| Training Days, Muscle Detail and sliders | Presentation | Choose 1–7 days and 0–60 weekly sets per muscle. Basic has 18 sliders and Advanced has 32. Switching modes retains the values entered in each mode. The native track and tooltip identify the recommended interval. |
| Calculate | API | `POST /api/calculate_volume` with `{mode, training_days, volumes, ranges}`. Distribution shows weekly sets, sets per session and a text status. Retry uses the current inputs. A keyboard retry stays on inline Retry through a repeated failure and moves to Distribution on recovery, or to Calculate when the result is empty. A later user interaction keeps its own focus. |
| Reset | Presentation | Zeroes the current mode's sliders, clears Distribution, Suggestions and calculation feedback, and cancels a queued calculation. |
| Save Volume Plan | API | `POST /api/save_volume_plan` saves the displayed plan. The six-second toast offers to activate the saved ID for the Plan tab. |
| Save & Activate | API | The same endpoint with `activate: true` saves the plan and requests activation. If activation alone fails, the saved plan can be activated from History. |
| Export to Excel | Download | `POST /api/export_volume_excel` downloads the volume workbook. Malformed request or volume shapes, nonfinite numbers and booleans return HTTP 400 `VALIDATION_ERROR`. Parsed falsy roots retain header-only exports. Malformed or empty JSON bodies return 400 `BAD_REQUEST`, and an unsupported content type returns 415. An HTTP failure shows one error toast. The browser names the file `volume_plan_<YYYY-MM-DD>.xlsx` from its own UTC date and ignores the response's `Content-Disposition`. |
| History and Load | API | `GET /api/volume_history` lists saved plans represented by its returned muscle rows, newest first by save time. Load retrieves the full record with `GET /api/volume_plan/<id>` and recalculates its distribution. |
| Star | API | `POST /api/volume_plan/<id>/activate` or `/deactivate` changes the target source on the Plan tab. A missing plan returns 404 `PLAN_NOT_FOUND`. A partial unique index permits one active plan. |
| Delete | Presentation → API | The confirmation names the plan. An active plan's warning explains the effect on Plan tab targets. A conditional warning appears while an activation could change its status. Confirm submits one `DELETE /api/volume_plan/<id>`. After success, the user can close immediately while History refreshes. A failed deletion keeps the dialog available for retry. |
| Active-plan summary | Presentation | Announces which active ID appears in History, when no active row was returned, or when the read failed. The latest successful Save & Activate can move focus here once History verifies the new active ID. |

History totals count the muscle rows returned for each plan. The query limits the joined result to 100 rows before grouping. At 100 distinct returned muscle entries, entries tied at the oldest stored timestamp display **N sets shown**. Zero-muscle plans and plans outside that window can be absent from History. The Plan tab uses the active plan supplied by its own progress endpoint.

**Suggestions** applies local rules to total volume, sets per session and push, pull and leg totals. For example, it flags weekly volume above 30 sets per training day and individual muscles above 10 sets per session. Suggestions are informational. [Volume routes](../../routes/volume_splitter.py) · [History query](../../utils/volume_splitter_service.py) · [Suggestion rules](../../utils/volume_ai.py)

---

## Configuration — `/configuration`

The link follows Profile. General contains the calendar and measurement settings. **Review learned lifts** opens the review on Profile, even with suggestions off. **Calibration settings** returns here. Old Profile bookmarks to the four editors open the matching control here.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| First day of the week | API | Monday by default, with Sunday and Saturday available. `POST /api/user_profile/week_start` saves the choice independently of demographics and advice. While saving, the selector is disabled. Success updates the weekly label. The setting applies to calendar weeks and both date pickers. |
| Measurement system | API | Metric by default. `GET` and `POST /api/user_profile/measurement_system` read and save the choice independently of the calendar and demographics. The selector stays disabled during a save. Existing values and labels keep their confirmed units until success. Excel exports follow the same choice. |
| Learned Calibration | API | `GET`/`POST /api/user_profile/calibration_settings`. Off (`off`) is the default. Suggest (`suggest`) allows eligible recent scored logs to supply starting suggestions and enables the optional related-lift setting |
| Fatigue Context | API | `GET`/`POST /api/user_profile/fatigue_context_settings`. This independent, default-off setting adds a read-only note to Workout Controls and Progression. The source can be Planned and logged, Planned only or Logged only. The window can be Most recent session, This week or Last 4 weeks. Weekly notes label the logged portion with the selected span, including when no logged data is available. Planned totals stay undated. |

Each group saves independently. Validation errors restore the previous values. An interrupted request, an invalid reply or a ten-second timeout pauses the group with **Save unconfirmed**. **Check saved value** reads the currently stored choice. An earlier write could still finish. **Check again** repeats the read. **Resume editing** accepts that risk without writing anything. A failed page read offers a retry without editable defaults.

## Profile — `/user_profile`

**Purpose.** Demographics, reference lifts and rep-range preferences help Workout Controls
suggest starting weight, reps and effort for applicable exercises. Eligible learned or logged
sets can take priority. Suggestions can be overridden on the Plan page.

| Form / control | Action type | Endpoint / behavior |
|---|---|---|
| Demographics (gender, age, height, weight, experience) | API | `POST /api/user_profile`, autosaved. An unrecognized gender is `VALIDATION_ERROR` 400 with the message `gender must be one of M, F` — verified live |
| Reference Lifts | API | One autosave form for Anterior and Posterior. `POST /api/user_profile/lifts` sends a bare array of `{lift_key, weight_kg, reps}` entries. The route also accepts `{"lifts": [...]}`. Weight and reps are individually nullable. Dumbbell weight is per hand and bodyweight fields show added load. Incline bench press, Bulgarian split squat and reverse lunge each have a total-load field (Incline Barbell Bench Press, Bulgarian Split Squat, Reverse Lunge) and a separate per-hand field, and saving one never changes the other. Five fields show a "(total)" hint: the three total partners, Triceps Extension and Side Bend. A static note says to re-enter any per-hand weight previously saved in a total field under the matching per-hand field |
| Rep-Range Preferences | API | `POST /api/user_profile/preferences` autosaves a preset for each tier (Complex, Accessory, Isolated). Heavy is 4–6 reps, Moderate is 6–8 and Light is 10–15 |
| Calibration review | API | `GET /api/user_profile/calibration/dashboard` loads learned calibrations and ignored related transfers. Loading and failure have their own feedback. Retry reloads the dashboard. Failed refresh keeps the last loaded records with confirmed changes applied. **Last observed** is the day the latest scored log was added, in the computer's time zone, the same local calendar as Fatigue. On an assisted machine the logged weight is help, so its row shows no estimated maximum. Its suggestion is calculated from the log at each read. The open page reads again when the measurement system or the saved experience changes, and shows “—” until the new number arrives. A record saved by an earlier version or in the other system is therefore right at once, and a record with no complete log left is not shown. Reading changes no stored value |
| Promote | API | `POST /api/user_profile/calibration/promote` explicitly saves a learned set as a reference lift. The confirmation shows the proposed set and, when replacing a baseline, the current set. It labels per-hand and hinted total weights. When converting in either direction, it shows both weights, for example “40 kg per hand (from 80 kg total)”. Help logged on an assisted machine cannot be promoted. The route can return `NOT_PROMOTABLE` or `REFERENCE_LIFT_EXISTS` (both 400) |
| Reset all learned calibration | API | `POST /api/user_profile/calibration/reset_all` after confirmation |
| Remove one ignored transfer | API | `POST /api/user_profile/calibration/unignore_transfer` restores the pair's eligibility |
| Clear all ignored transfers | API | `POST /api/user_profile/calibration/clear_ignored_transfers` after confirmation |
| Coverage map | Presentation | Front and Back show measured references, cross-muscle fallbacks, no usable reference and areas outside the map's assessment. Activating a region with a lift target opens the relevant section and focuses its weight field |
| How does this work? | Presentation | Initially closed native disclosure above the lift fields. Shows the weighted-reference formula, presets and worked example |
| Link to Plan | Navigation | → `/workout_plan` |

Demographics, Reference Lifts and Rep-Range Preferences show pending, saving and saved
states. Demographics and Rep-Range Preferences keep the inputs and offer Retry if saving
fails. When Reference Lifts reports a validation error or other confirmed save error,
drafts stay in the form and Retry is available. Retry uses the current eligible values.
A Reference Lifts save that fails with a validation error or a database failure saves
nothing from that request. A failed Rep-Range Preferences save changes no tier.

If an earlier manual lift save cannot be confirmed, Retry is disabled for that failure.
Saving and promotion are paused in this tab for every lift sent in that request. Drafts
remain editable, and other eligible rows and forms can still save. **Check saved lifts**
reads the currently stored values once per click and leaves the pause in place. The
earlier save may still finish.

When a promotion cannot be confirmed, Profile automatically checks the saved values for
that lift. If verification fails, any saved weight shown uses the same label as the
reference lift in the prompt. The lift is excluded from autosaves and further promotion while unverified,
and **Check saved lift** can read it again. A read confirms the promotion if the saved
values match the proposal and differ from the previous saved values. A confirmed
promotion rejection leaves the draft available to save.

Use **Configuration** for the four settings. Leaving with unsaved changes prompts for confirmation.
Insights and the map start from saved inputs and update from the form while edits are
pending or after a save fails. The outlined map state indicates that the muscle's chain
has no usable reference. A population estimate may be available. The separate Bodyweight
references list shows complete entries with reps and added load, including explicit zero.
A blank load is incomplete for coverage.

The weighted-reference calculation uses `weight × (1 + min(reps, 12) / 30)` for estimated
1RM, multiplies by the target-to-reference tier ratio capped at 1, and applies a 0.60 factor
for a cross-lift fallback. It converts per-hand load as needed, applies the target tier's
preset and rounds for the equipment. A 100 kg × 5 Barbell Back Squat, with no saved Leg Press
or higher-priority suggestion, gives a Moderate Leg Press estimate of 38 kg × 6–8 reps.
Zero-added-load bodyweight references use their recorded reps. Cold-start estimates use Light.
Workout Plan defaults to 3 sets of 6–8 reps at 3 RIR / 7 RPE. Bodyweight, Recovery,
Yoga, Stretches, Cardio, TRX and BOSU Ball assume no added load. Band starts at 0 kg
because the resistance depends on the band and how far it stretches. Enter the resistance
if known. Vitruvian and other loaded equipment keep the 25 kg default. **Show the math**
lists the equipment the strength model skips, including Vitruvian. Saving a weight of 0
contributes no weight × reps volume. Set counts and effective sets are unchanged. These
defaults apply to new suggestions only. Saved plans and logs stay as they are. Starter Plan sets its
own starting loads, described under Generate Starter Plan.

### Measurements throughout the app

Imperial shows weight in pounds, height in feet and inches and tape measurements in inches.
Values display up to two decimal places. Restored pages and tabs returning to the foreground
check the saved preference. Valid edits convert from their original unit once. Incomplete edits
keep their original controls until complete. Workout Controls store canonical kilograms in the
tab draft and accept older metric drafts. Switching units or saving other fields preserves
untouched values, including blank and zero. One pound equals 0.45359237 kg and one inch equals
2.54 cm. Plan transfers, program backups and numeric API fields retain full metric precision.

Fresh imperial starting estimates round to the nearest equipment increment, with ties upward
and a minimum of one increment for positive loads. Barbells, Smith machines, trap bars and
plates use 2.5 lb with a 45 lb minimum on complex lifts. Dumbbells use 2.5 lb per hand below
25 lb and 5 lb above it. Exactly 25 lb stays unchanged. Machines and cables use 5 lb.
Kettlebells and medicine balls use 2.5 lb. Bodyweight stays at zero. Manual entries,
progression, history and saved reference lifts bypass this rounding.

Summary tables and Excel label load × repetitions in kg·reps or lb·reps. Each workbook uses
one measurement choice, keeps numbers numeric and writes user text literally. Progression
Goals identifies units by row. With no data, `GET /export_to_excel` and `POST /export_summary`
return a No Data sheet. `POST /export_large_dataset` skips empty sheets. An empty
`GET /export_workout_log` returns HTTP 404 `NOT_FOUND`.

A successful dashboard read shows one shared empty panel when either list is empty, with a
message for each empty list. Single-exercise calibration reset and ignoring a transfer are
Plan actions (`POST /api/user_profile/calibration/reset` and
`POST /api/user_profile/calibration/ignore_transfer`).

---

## Body Composition — `/body_composition`

**Purpose.** Record measurements and track body-fat estimates over time.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| Neck / waist / hip / notes | Presentation | Local inputs. Height, weight, age, and gender come from Profile. Incomplete and out-of-range measurements block saving and show an error in the field’s entry unit. Clearing all tape fields allows the BMI fallback. |
| Save snapshot | API | Adds the returned snapshot to the history. Incomplete Profile demographics block the write while keeping existing history visible. `POST /api/body_composition/snapshot` returns `VALIDATION_ERROR` 400 on invalid input |
| History list | API | Starts with the newest saved snapshots, using descending IDs for equal dates. `GET /api/body_composition/snapshots` loads or refreshes the chronological trend using Navy estimates and BMI fallback. If the trend cannot be refreshed after a write, the saved rows still reflect the change |
| Delete snapshot | API | One click removes only the chosen snapshot after a successful `DELETE /api/body_composition/snapshots/<id>`. The route returns `NOT_FOUND` 404 for an unknown ID. When the focused Delete control disappears, focus moves to an adjacent Delete control or the history heading |
| Method explainer | Presentation | `<details>` block |
| Link to Profile | Navigation | → `/user_profile` |

Each snapshot stores a BMI-based estimate and, when the required circumference measurements
were supplied, a Navy estimate. Percentages and metric masses use one decimal place.
Imperial masses use up to two. A previously saved value on an exact rounding boundary can
display 0.1 percentage point or 0.1 kg differently on reload. The saved measurements retain
their original precision.

---

## Backup Center — `/backup`

**Purpose.** Snapshot and restore the workout program.

| Control | Action type | Endpoint / behavior |
|---|---|---|
| Name + note, Save | API | `POST /api/backups`. A blank name is blocked client-side with a warning toast, and independently by the route as `VALIDATION_ERROR` 400. Saving with an empty plan warns once before proceeding. The name is trimmed, required and at most 100 characters; the note is optional, trimmed and at most 500 (a blank note is stored as `NULL`); either limit exceeded is `VALIDATION_ERROR` 400. Duplicate names are allowed. Every backup this route creates is `backup_type` `manual` |
| Backup list | API | `GET /api/backups`. Saving while the library loads keeps the new snapshot visible. The refreshed list includes the earlier snapshots and retains the current search, sort and selection |
| Search / type filter / sort | Presentation | Searches names and notes, filters by All, Manual or Auto, and stores the selected sort across reloads. The overview groups counts for the active plan, saved snapshots, manual backups and legacy Auto records. The Auto filter and count describe library records already marked `auto` |
| Open a backup | API | `GET /api/backups/<id>` → `NOT_FOUND` 404 for an unknown ID. Search, filtering and the list remain available during loading. If details fail to load, Retry details reloads the currently selected record |
| Detail pane "Schema" stat | Presentation | Displays `schema_version` from the detail payload, defaulting to `1` when absent. Informational only — nothing branches on it and restore ignores it ([ADR-008](../DECISIONS.md)). Reads `2` for a backup saved since the execution fields were added to backups and `1` for an earlier one |
| Rename / edit note | API | `PATCH /api/backups/<id>`. At least one of `name` / `note` is required (`VALIDATION_ERROR` 400 otherwise); the same limits as Save apply; an unknown id is `NOT_FOUND` 404 |
| **Restore** | Presentation → API | Confirmation, then `POST /api/backups/<id>/restore`. The confirmation text states plainly that the current plan and all logged sessions will be cleared. Both Restore and **Restore the rest** [notify other Plan tabs](#plan-replacements-in-other-tabs). Every successful restore also clears all learned strength. Saved reference lifts and settings stay in place. Only new scored sets contribute to future learning. A backup holding an execution style or timing value restore cannot interpret is refused as `VALIDATION_ERROR` 400 with `error.reason` `RESTORE_REFUSED`, and nothing is changed: an error toast carries the server's message for 30 seconds, no result panel is shown, and the confirmation stays open as **Restore refused**, which may offer **Restore the rest** ([details](#execution-settings-and-when-a-restore-is-refused)) |
| Save current plan first | API | Offered inside the current Restore confirmation. Creates a manual, plan-only snapshot named `Pre-restore snapshot (YYYY-MM-DD HH:MM:SS)` in the browser's local time. On success the still-current confirmation announces its warning again, marks the plan saved and focuses Cancel while the confirmation still owns focus |
| Delete | Presentation → API | Confirmation, then `DELETE /api/backups/<id>`. A failed delete leaves the backup and all its items in place |

On `/workout_plan`, More → Backup Center opens `/backup?intent=browse` and focuses library
search. Opening `/backup?intent=save` focuses Program name. A blank name also returns
focus to that field.

Restore, Delete and metadata editing require the current record's loaded details. A new
selection, search, filter or sort closes the old confirmation and discards its editor.
Restore and Delete send the ID in the named confirmation. Cancel returns focus to its
launcher. Opening Rename or Edit note closes the previous warning. While a rename is
pending, the old name cannot authorize Restore, Delete or Save current plan first.
Only one metadata edit saves at a time. A second editor retains its draft and enables
Save when the first request finishes. If a saved edit removes its own record from the
search results, a notice explains how to recover any newer draft. Find the same backup
and open the same editor again on this page to resume typing or cancel the draft.
If another record is selected while an operation is pending, its later result
leaves the new selection, confirmation and focus in place. Every successful Restore
updates the plan count and signals the plan change to volume consumers.

### What restore actually does

Restore replaces the whole program in one transaction.

1. Delete every logged session, including unlinked history.
2. Clear all learned strength, including the sources for related suggestions.
3. Remove the current plan across all routines.
4. Insert the restorable rows from the snapshot.

A snapshot contains **plan rows only** — routine, exercise, sets, rep range, RIR, RPE, weight,
order, superset group, and the execution style with its time cap, EMOM interval and EMOM
rounds. It carries no logged history, no profile, no goals, no body composition, no volume
plans, and no settings. Restoring therefore loses all training history permanently, and does
not restore anything outside the program.

Restore classifies rows before writing. `skipped` lists unique exercise names missing from
the catalog. `invalid` reports each row whose sets, rep bounds, weight or RIR fails validation,
with its routine, exercise and reason, followed by any row Restore the rest left out
(below). A failure rolls back all four steps. The response data is `backup_id`, `backup_name`, `restored_count`, `skipped`
and `invalid`. An unknown id returns HTTP 404 `NOT_FOUND`.

When rows are skipped, the API message, Backup Center panel and toast state the total skipped
rows and the counts by reason. A missing exercise used in two routines counts as two skipped
rows and appears once in the details list. The panel lists invalid rows with their reasons.
When zero rows are restored, the panel uses warning styling and the toast reports the outcome
as a warning. An all-skipped snapshot includes its reasons and the server message explains
that the plan and workout log were cleared. A truly empty snapshot keeps the server's
"Restored 0 exercises" message and the panel explicitly says the plan and workout log
were cleared. Restored sets and rep bounds are stored as the whole numbers validation parsed.

A backup with no stored rows is handled in one of two ways, depending on the `item_count`
saved with it:

| Backup | Restore |
|---|---|
| **Lost its contents:** `item_count` is above zero but no rows are stored. A failed delete, save or erase in an older version could leave this | Refused with `VALIDATION_ERROR` 400 and `error.reason` `BACKUP_CONTENTS_MISSING`, before the first `DELETE`. The plan, every logged session and the backup stay as they were, even when the request leaves rows out. The message says the backup has lost its contents and cannot be restored, in an error toast that stays for 30 seconds. The confirmation stays open |
| **Saved from an empty plan:** `item_count` is zero | Restored like any other backup, so the plan and workout log are cleared |

The library still lists a backup that lost its contents, with its original exercise count. Its
rows cannot be recovered in the application.

#### Execution settings, and when a restore is refused

Each restored row gets back the execution style and timing values it had when the backup was
taken. A value the backup does not hold is *missing* — the row was saved before backups carried
these fields, or the backup row holds no value for it (SQL `NULL`). An empty string is a stored
value, not a missing one. A missing style is restored as `standard`; a missing time cap,
interval or rounds value is restored empty, never as a default. So every row of a backup
saved before this change restores as `standard` with no timing values.

A value that is present but cannot be interpreted **refuses the whole restore**, unlike the
per-row skips above. Only rows that would otherwise be restored are checked; a row already
skipped for its catalog entry or its bounds cannot cause a refusal. The cases:

| Case | Example |
|---|---|
| A style that is not exactly `standard`, `amrap` or `emom` — no case folding, no trimming | `tabata`, `EMOM`, ` emom`, an empty string |
| A timing value that is not a whole number | `abc`, `12.5`, an empty string |
| A timing value outside its range: time cap 10–600 s, EMOM interval 15–180 s, EMOM rounds 1–20 | time cap `601` |
| A timing value stored against a style that does not use it | `standard` with a time cap; `emom` with a time cap |

The application cannot write any of these. They reach a backup only when the database was
edited outside it.

A refusal is `VALIDATION_ERROR` 400 with `error.reason` `RESTORE_REFUSED` and `error.rows`,
one `{routine, exercise, field, value, problem}` entry per problem. It also carries
`error.refused_item_ids`, one backup item id per offending row in backup order (a row with two
problems appears once), and `error.restorable_count`, the number of rows a restore leaving
those rows out would write. It is decided before the first `DELETE`, so the plan, every logged
session and the backup itself are exactly as they were. The message says so and names every
offending row; a stored value longer than 40 characters is shown as its first 40 and `…`, a
binary value as `<binary, N bytes>`, and a value that is not an integer in quotes, so an empty
string reads `""`. The Backup Center shows that message in an error toast that stays for 30
seconds instead of the usual 3, and keeps the confirmation open as **Restore refused**, listing
every problem. Nothing in the application repairs such a row, so the backup cannot be restored
in full until the value is corrected in the database. The accepted styles and ranges are
restore's own (`utils/backup_execution_contract.py`), pinned so that a later change to the plan
page's limits cannot silently make an existing backup unrestorable ([ADR-015](../DECISIONS.md)).

**Restore the rest.** When `restorable_count` is above zero, the refused confirmation offers
**Restore the rest**, which posts the same endpoint with `{"leave_out_item_ids": [...]}`, the
ids from `error.refused_item_ids`. It replaces the plan and clears every logged session like
any restore, writes every other restorable row, and reports each left-out row in `invalid`
after the rows skipped for their bounds, with its problems joined by `; ` as the reason; the
message counts them "with invalid values" and the result panel lists them with their problems
(under Invalid values when catalog-missing rows are listed too). The left-out rows stay unchanged in the backup. When `restorable_count` is zero, the
confirmation says nothing else in the backup can be restored and offers no confirm button.
Cancel, or choosing another backup, drops the refusal; after a refusal, focus moves from the
confirm button to Cancel, so a repeated Enter cannot confirm Restore the rest.
Save current plan first works as usual and keeps the refused confirmation. A missing, empty,
malformed or non-object request body is a normal restore. The ids must match the backup's
refused rows exactly when the request arrives; every other outcome is decided before the first
`DELETE` and changes nothing:

| Request | Answer |
|---|---|
| `leave_out_item_ids` that is not a non-empty list of distinct positive integers | `VALIDATION_ERROR` 400 |
| Ids that differ from the rows refused now | A fresh `RESTORE_REFUSED`; the confirmation shows the new list |
| Ids while the backup has no refused row | `VALIDATION_ERROR` 400, `error.reason` `RESTORE_CONFIRMATION_STALE`; the ordinary confirmation returns |
| The matching ids when no other row can be restored | `VALIDATION_ERROR` 400, `error.reason` `NOTHING_TO_RESTORE`; the confirm button is hidden |

### Startup snapshot

Startup takes a snapshot if the database holds at least 100 exercises and any user-state
table holds a row. It skips the first run that just copied the catalog seed. A failed check
or snapshot is logged and startup continues. The 100-exercise threshold applies only at startup.

Startup and Erase use SQLite's online-backup API to copy the whole database. They verify
the copy before publishing it as `auto_backup/database_<timestamp>.db` beside the database.
If the name is taken, a numeric suffix such as `_1.db` keeps both copies distinct.
Skipping or failing to publish a snapshot leaves existing copies untouched.
After a successful copy, rotation keeps the newest 7 snapshots plus up to 7 protected
copies stamped at or before the oldest `database.db.corrupted_<timestamp>` file still
beside the database. These files are outside the Backup Center and have no in-application restore.

### Backup before a database upgrade

When an existing database holds data and needs tables, columns or a layout conversion, startup
first copies it to `data/auto_backup/pre_upgrade_<timestamp>.db` and checks every stored value in
the copy. The number of exercises does not matter, and these files are never deleted automatically. If the
copy cannot be made or checked, the application does not start and the database stays as it was.

Startup converts the databases shipped on October 30, November 11 and November 15, 2025,
as well as supported layouts created by the historical initializers. It preserves plan and log rows,
saved positions and valid links. If an October-format log points to a deleted plan row, startup
keeps the log and clears only the broken link after verifying the backup. The backup holds the
original ID. Startup reports the count and leaves those logs and previously unlinked logs
unlinked even if a plan row matches. Missing positions follow the highest saved position in ID order.
Missing exercise parents, broken links in later cascading layouts and conflicting keys still
stop conversion without changing the database.

Startup also repairs the October volume table on fully initialized databases after verifying a
backup. Deleting a volume plan then removes only that plan and its own muscle targets.
Upgraded catalogs retain older labels. Known spellings resolve when read. A label the vocabulary
does not know is offered and matched exactly as stored.

### Quarantined-database notice

When SQLite reports a malformed, invalid or encrypted file, an ordinary database connection
can rename it to `database.db.corrupted_<timestamp>` and start with an empty one.
While such a file sits beside the live database, every page shows a notice above the
main content naming the newest damaged file, the database folder, the snapshot folder and its
snapshot count, and linking the README recovery steps. It offers no restore control. **Dismiss**
hides it in that browser until a newer damaged file appears; moving every
`database.db.corrupted_*` file out of the folder removes it.

---

## Known discrepancies

Recorded because a reader will otherwise assume the obvious reading. None is fixed here — this is
a documentation packet.

| Where | What |
|---|---|
| `static/js/modules/exports.js` — `exportSummary()` | Builds `/export_weekly_summary` or `/export_session_summary`. **Neither route exists**; the real route is `POST /export_summary`. The function is exported and assigned to `window.exportSummary`, but no template or spec invokes it, so nothing currently calls the broken URL. Its unit test mocks `fetch`, so it passes without ever proving the route exists |
| `static/js/app.js` — `initializeModules()` | Defined, contains a single case, and is never called |
| Registered but unbound | **Six of the 81 routes have no caller anywhere** in `templates/` or `static/js/`: `GET /api/superset/suggest`, `GET /get_generator_options`, `GET /get_workout_logs`, `GET /export_workout_log`, `POST /export_summary`, `POST /export_large_dataset`. Established by censusing every registered rule against the whole frontend, matching each rule's static prefix so dynamically assembled URLs still count. They work when called directly; nothing in the UI calls them. Note the causal link: `/export_summary` is unreachable **because** its only intended caller, `exportSummary()`, builds a different URL — see the row above |

---

## Verifying this document

Route claims come from the live `url_map`. Behavior claims come from handler bodies, never from
docstrings — that rule is what caught the progression-status docstring error, since corrected. Outcome claims for
14 GET endpoints and 9 deliberate failure paths were probed against a running application.

The check that matters most here is the **reverse** one, and it is the easy one to skip. Proving
that every route this document names exists is weak — it cannot catch a control described as wired
when nothing calls it. So every registered rule was censused against the whole frontend in the
other direction, matching each rule's static prefix so a dynamically assembled URL still counts.
That pass found the six unbound routes above, and it corrected three claims in an earlier draft of
this document that described unreachable endpoints as live controls.

**Provenance of the "verified live" annotations.** Those come from a one-shot HTTP probe against
a locally running instance, and **the raw capture is not committed** — it would be a stale
snapshot within a release, which is exactly what this suite's anti-drift rule forbids. So they are
not reproducible from the repository alone; re-running the probe is the way to confirm them.
Everything else in this document *is* statically checkable from source, and was checked that way.

Commands to regenerate the ground truth are in
[`README.md`](README.md#re-verifying-this-suite).
