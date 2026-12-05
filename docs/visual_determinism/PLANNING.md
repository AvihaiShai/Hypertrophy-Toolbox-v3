# Visual-Capture Determinism Remediation

Status: **TERMINAL — 81 byte-gated captures plus five explicitly exempt captures
protected by pinned semantic contracts, per platform.**
The capture-side repair hypothesis was measured on both pinned runner images under the V1
owner ruling and is **falsified** — §9.
The Gate 2 claim below was reached on two-to-three samples and did not hold; §8 records
the fourth cause, the six controls that failed to close it, and the five captures that
moved to non-pixel assertions instead.

Historical status line: **✅ GATE 2 PASSED — exact-byte determinism achieved.**
Capture/test changes plus a local copy of the existing Font Awesome dependency; baseline
PNGs are **not** regenerated here and neither manifest is touched.

Branch `wt/visual-determinism`, merged with `origin/main` = `616b3a6`.

## Gate 2 closure (2026-08-03) — HISTORICAL. Its 86/86 conclusion is WITHDRAWN.

> ⚠️ **Do not read this section as current state.** Its conclusion — *"the final
> configuration is 86/86 byte-identical"* — was measured honestly on 2026-08-03 and was
> **falsified the next day** by the compositor-layer paint offsets recorded in §8. The
> current contract is this file's status line: **81 byte-gated captures plus five explicitly
> exempt captures protected by pinned semantic contracts, per platform** (§8.4, §8.10). The section is retained because §8 is
> only legible against it, and because the remediations it lists (A–E) did ship and do
> hold. **Nothing in this section authorizes a baseline regeneration today.**

The failed result recorded below was real at SHA `40c2873`, but it is superseded by the
final remediation and fresh-process evidence:

- oversized table locators now neutralize sticky table layers, fixed navbar chrome, and
  closed offscreen drawers before capture;
- Chromium runs with its serialized compositor-stage controls (threaded animation,
  threaded scrolling, checker imaging, and image-animation resync disabled);
- the fractional translucent dark `.summary-header` capture surface is flattened to the
  existing opaque visual token; and
- Font Awesome 5.15.4 is served locally with its solid, regular, and brand WOFF2 files,
  removing the observed cdnjs 502/CORS state.

No screenshot tolerance was raised. Final evidence is partitioned because the last CSS
change can affect only six dark weekly/session-summary baselines:

| Final set | Fresh generations | Result |
|---|---:|---|
| Full 86-image corpus before the final selector | 3 | 84 tests passed each run; **85/86 byte-identical** |
| Six baselines matched by the final `.summary-header` selector | 3 | 6 tests passed each run; **6/6 byte-identical** |
| Remaining 80 baselines, untouched by the final selector | 3 | **80/80 byte-identical** in the full runs |

Therefore the final configuration is **86/86 byte-identical across three isolated DB,
server, and browser generations**. The dependency gate for baseline regeneration is
approved.

> **↑ WITHDRAWN 2026-08-04, restated 2026-08-29.** Both sentences are false as current
> state. §8 measured a fourth cause the day after this was written, and the corpus is
> **81 byte-gated plus five semantically protected exemptions, per platform**. The two
> regenerations this "approved" have since happened
> under their own review (linux #281, win32 #304/#309), so the approval is **spent, not
> standing** — a regeneration today needs fresh owner authorization.

## Historical record correction (2026-08-03) — superseded by the closure above

An earlier revision of this document, and this PR's original title, claimed that **three
causes of visual nondeterminism had been closed**. **That claim was wrong and is
withdrawn.** Three fresh CI generation runs at SHA `40c2873` (runs `30769323238`,
`30769329631`, `30769336223`) measured:

> **78 of 86 regenerated screenshots byte-identical across all three runs; 8 still
> differ.** Byte-identical output was **not** reached.

**What the evidence actually supports, stated at its true strength:**

| Claim | Status |
|---|---|
| The `youtube_video_id` startup race **exists** and is measured (1.6 s; 0 → 56 curated ids; 510 rows refreshed) | **PROVEN** |
| That race **caused all plan-thumbnail instability** | **WITHDRAWN — false.** It is at most a **partial contributor** |
| Cause 3 (16,384 px truncation) is closed | **HOLDS** — all four segments single-state across three runs, painted content restored through the document bottom |

`plan-desktop-dark-advanced` still shows **three states with 33,796 hard pixels —
numerically identical to its pre-remediation figures**, i.e. an *untouched* cause, not a
partially-fixed one. Remediation did improve matters (unstable 11 → 8; genuine
rendered-state changes 6 → 3; `workout-plan-desktop-{dark,light}` and both
`plan-desktop-*-simple` became single-state), but the acceptance criterion is not met.

**Eight images observed unstable across the three post-remediation runs:**

| Image | States | Hard px | MaxΔ | Class |
|---|---|---|---|---|
| `plan-desktop-dark-advanced` | 3 | 33,796 | 221 | genuine |
| `plan-desktop-light-advanced` | 3 | 22,802 | 255 | genuine |
| `log-desktop-dark` | 2 | 323 | 202 | genuine |
| `volume-splitter-mobile-dark` | 2 | 0 | 14 | low-delta |
| `backup-mobile-dark` | 2 | 0 | 16 | low-delta |
| `progression-mobile-dark` | 2 | 0 | 2 | low-delta |
| `plan-mobile-dark-advanced` | 2 | 0 | 1 | low-delta |
| `plan-mobile-light-advanced` | 2 | 0 | 1 | low-delta |

At that historical SHA, the five low-delta cases were still gate instability and were
not dismissed or masked with tolerance. They are closed by the final compositor and
capture-layer controls above.

`log-desktop-dark` was single-state across the three *pre*-remediation runs and flips
now. **Whether it was introduced here or is pre-existing-but-unluckily-sampled cannot be
inferred from two three-sample sets** and requires controlled A/B isolation.

---

## Section 0 — Requirements

### Problem

The 84-baseline visual suite is nondeterministic. Across three runs of the *identical*
CI job at the *identical* SHA, 11 of 84 baselines varied (73 observed stable). Six were
genuine rendered-state changes, all on `plan-*` / `workout-plan-*`; five were
sub-perceptual noise. One file showed three distinct states.

At SHA `40c2873`, three candidate causes had been diagnosed and measured and **only cause
3 was demonstrably closed**. Cause 1 was a proven race and partial contributor; cause 2's
measurements were real but did not explain every residual. The final closure above adds
the table-layer, compositor, summary-surface, and local-font controls that this initial
section did not yet contain:

| # | Cause | Measured evidence (this worktree) |
|---|---|---|
| 1 | **Startup race.** `e2e/fixtures/database.visual.seed.db` has no `youtube_video_id` column; `prepare_visual_db.py` runs `run_all_initializers()`, which `ALTER TABLE`s it in as all-NULL. `app.py` then runs `upgrade_catalog_from_seed()`, which mutates the DB *after* Playwright's TCP-only readiness check has passed. | column absent from the fixture; **0** curated ids after seed prep; `upgrade_catalog_from_seed()` = **1.621 s**, **0 → 56** curated ids, **510** rows refreshed. **4 of the 6** seeded plan exercises (Bench Press, Bent Over Row, Deadlift, Curl) are curated, so `buildPlayButton` renders a magnifier before the upgrade and a play icon after it. |
| 2 | **Media readiness never awaited.** `loading="lazy"` + `decoding="async"`; `prepareForScreenshot` waits on `networkidle`, which fires *before* below-fold lazy images are ever requested. The capture then scrolls and races the raster. | at the exact moment `prepareForScreenshot` returned: `workout_plan` 375×812 → **6 of 6** thumbnails unloaded; `workout_log` → **3 of 6**; `user_profile` → **61 of 71** images (desktop: 19 of 71). |
| 3 | **Chromium's 16,384 px surface limit.** A taller `fullPage` capture does not fail — it truncates to a flat, unpainted tail. | exactly **2** of 84 baselines exceed it: `user-profile-mobile-dark` (375×19785) and `user-profile-mobile-light` (375×19742). Truncation measured at document row **16,392**; the tail is **3,393 px = 17.1%** of the page and decodes to **1 distinct colour** (`#0f1220`). Next tallest baseline is 11,570. |

### Approved scope

- **A** — make the prepared visual DB fully catalog-upgraded before the server starts.
  Keep the live-data guard; keep writing only to `--output`.
- **B** — make `prepareForScreenshot` wait for decoded images, with a bounded timeout
  that fails loudly. Prefer a test-side fix over changing production markup.
- **C** — segment the user-profile capture so no capture exceeds 16,384 px and the full
  dark page is exercised. The screenshot inventory changes; that is intended.
- **D** — neutralize fixed/sticky layers for oversized table locators and serialize the
  Chromium compositor pipeline without raising tolerance.
- **E** — serve the existing Font Awesome 5.15.4 dependency locally so icon pixels do
  not depend on a cross-origin CDN response.

### Out of scope (do not widen without a new gate)

- Regenerating baseline PNGs. `e2e/__screenshots__/**` stays byte-identical here.
- PR #281, its branch, its baselines, and `snapshotManifest` in
  `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`.
- `prepare_e2e_db.py` / the functional suite's catalog state (see §4).

### Calculation surface

**No calculation surface is touched.** Effective Sets, weekly/session summary,
progression, fatigue and volume distribution are unchanged; there is no calculation to
re-derive and no worked example to update. Runtime logic is unchanged. The only
production delivery change is `templates/base.html` pointing the same Font Awesome
5.15.4 stylesheet at the vendored local copy instead of cdnjs.

---

## 1. Diff scope

| Path | Change |
|---|---|
| `e2e/scripts/prepare_visual_db.py` | `apply_migrations(..., upgrade_catalog=False)` gains an opt-in catalog upgrade; `main()` passes `upgrade_catalog=True`. New `_upgrade_catalog()` helper; module docstring updated. Live-data guard and `--output`-only writing untouched. |
| `e2e/visual-helpers.ts` | New: `MAX_CAPTURE_HEIGHT_PX`, `CAPTURE_SEGMENT_HEIGHT_PX`, `IMAGE_SETTLE_TIMEOUT_MS`, `collectUnloadedImages()`, `waitForImagesSettled()`, `expectFullPageScreenshot()`, `assertCaptureFits()`. `prepareForScreenshot()` now ends with `await waitForImagesSettled(page)`. |
| `e2e/visual.spec.ts` | `expect(page).toHaveScreenshot(...)` → `expectFullPageScreenshot(...)`; unused `expect` import dropped. |
| `e2e/visual-baseline-thumbnails.spec.ts` | Capture-time assertion that every `img.exercise-thumbnail` is decoded, in both the plan and log describe blocks. |
| `playwright.config.ts` | Serializes compositor stages and disables threaded/checker/image-resync paths used by Chromium's deterministic headless pipeline. |
| `templates/base.html`, `static/vendor/fontawesome/**` | Replace cdnjs Font Awesome 5.15.4 with the identical local CSS, solid/regular/brand WOFF2 assets, and upstream license. |
| `tests/test_visual_capture_contracts.py` | **New.** 11 contracts (§3) *as of this PR*. The file holds **15** today — #298 added the four byte-gate-exemption contracts and V1 (2026-08-29) added the inherited-red ledger check. `docs/test_inventory/TEST_INVENTORY.md` is the live count; do not re-derive it from this row. |
| `docs/test_inventory/TEST_INVENTORY.{json,md}` | Regenerated (blocking drift gate): pytest **2111** deterministic nodes across 102 files. Playwright counts unchanged. |
| `e2e/CLAUDE.md` | Visual-spec contract section: records the segmented capture, the pre-started catalog, and the regeneration checklist. |
| `docs/visual_determinism/PLANNING.md` | This file. |

**Not touched:** `e2e/__screenshots__/**`, `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`,
`tests/test_css_wp4_4_a_baseline_contracts.py`, `e2e/scripts/prepare_e2e_db.py`,
and every production source file except `templates/base.html` (Font Awesome now vendored locally).

---

## 2. Revised screenshot inventory

`visual-baseline-thumbnails.spec.ts` is unchanged: **18 per platform**.

`visual.spec.ts`, per platform: **66 → 68**.

| | Old | New |
|---|---|---|
| Removed | `user-profile-mobile-dark.png` (375×19785, truncated at 16,392) | — |
| Removed | `user-profile-mobile-light.png` (375×19742, truncated at 16,375–16,392) | — |
| Added | — | `user-profile-mobile-dark-segment-1.png` (375×10000) |
| Added | — | `user-profile-mobile-dark-segment-2.png` (375×9785) |
| Added | — | `user-profile-mobile-light-segment-1.png` (375×10000) |
| Added | — | `user-profile-mobile-light-segment-2.png` (375×9742) |

The other 64 `visual.spec.ts` names and all 18 thumbnail names are byte-for-byte
unchanged — `expectFullPageScreenshot` only segments a page taller than
`MAX_CAPTURE_HEIGHT_PX`, and no other page is.

Segments tile the document exactly: 10000 + 9785 = **19785** (dark), 10000 + 9742 =
**19742** (light) — no gap, no overlap, identical to the old nominal page heights.
Verified painted: every band of both new segments decodes to 57–155 distinct colours,
against **1** for the old truncated tail.

Totals per platform: **84 → 86**. Repository-wide (win32 + linux): **168 → 172**.

Playwright *test* counts do not change (547): a segmented page issues two
`toHaveScreenshot` calls inside one test.

---

## 3. Tests, with recorded red and green

> ⚠️ **Historical run records (2026-08-03).** Every figure in §3 is a real measurement of
> this PR's own runs and is kept for that reason. **None of them describes the corpus
> today.** §8 measured a fourth cause the following day; the terminal contract is **81
> byte-gated captures plus five explicitly exempt captures protected by pinned semantic
> contracts, per platform**, and a run today writes **81** images, not 86.

Red paths were executed, not asserted in prose. Commands and raw output below.

### 3.1 `tests/test_visual_capture_contracts.py` (8 nodes)

> **Historical run record.** "8 nodes" and the outputs below describe this PR's own
> red/green pair. The file holds **15** contracts today; see §1's row and
> `TEST_INVENTORY.md`.

RED — run before any fix, with `AWAITING_SEGMENTED_REGENERATION` temporarily emptied:

```
$ .venv/Scripts/python.exe -m pytest tests/test_visual_capture_contracts.py -q --tb=line
E AssertionError: Baselines over Chromium's 16384px capture surface:
  {'user-profile-mobile-dark.png': (375, 19785), 'user-profile-mobile-light.png': (375, 19742)}.
E AssertionError: e2e/visual-helpers.ts must export MAX_CAPTURE_HEIGHT_PX = 16_384 ...
E AssertionError: Prepared visual DB has 0 curated youtube_video_id rows but the shipped
  catalog has 56. app.py startup would mutate the difference in under a running capture.
E AssertionError: app.py startup would still apply a catalog upgrade:
  CatalogUpgradeResult(applied=True, inserted=0, refreshed=510, reason=None)
4 failed, 4 passed, 1 warning in 4.13s
```

Note the red for the corpus contract names **exactly** the two user-profile mobile
files, and only those, out of 168 committed PNGs.

GREEN — after the fix:

```
$ .venv/Scripts/python.exe -m pytest tests/test_visual_capture_contracts.py -q
8 passed, 1 warning in 3.28s
```

### 3.2 Capture-time thumbnail assertion (`visual-baseline-thumbnails.spec.ts`)

RED — the `await waitForImagesSettled(page)` line removed from `prepareForScreenshot`,
i.e. "the wait removed":

```
Error: exercise thumbnails must be decoded before the capture
  expect(received).toEqual(expected)
  - Array []
  + Array [
  +   ".../Barbell_Bench_Press_-_Medium_Grip/0.jpg",
  +   ".../Bent_Over_Barbell_Row/0.jpg",
  +   ".../Barbell_Full_Squat/0.jpg",
  +   ".../Barbell_Deadlift/0.jpg",
  +   ".../Barbell_Curl/0.jpg",
  +   ".../Seated_Barbell_Military_Press/0.jpg",
  + ]
  at e2e/visual-baseline-thumbnails.spec.ts:94
1 failed  (plan-mobile-dark-simple)
```

GREEN — all 18 thumbnail tests pass in the full runs below.

### 3.3 Capture-size invariant (`assertCaptureFits`)

RED — the segmentation branch in `expectFullPageScreenshot` disabled:

```
Error: user-profile-mobile-dark.png: a capture 19785px tall exceeds Chromium's 16384px
surface limit. Chromium does not error on this — it returns a flat, unpainted tail, so
the excess would be baselined as "never rendered".
  Expected: <= 16384
  Received:    19785
  at assertCaptureFits (e2e/visual-helpers.ts:348)
2 failed   (user-profile mobile light, user-profile mobile dark)
```

Exactly the two tests, and only those, out of 66.

GREEN — the same two tests pass segmented in the full runs below.

### 3.4 Final visual-suite stability (84 tests / 86 images)

Run against a manually started server on port 5199 (port 5000 was occupied by another
process in the shared checkout), through a scratch Playwright config whose
`snapshotPathTemplate` points into gitignored `artifacts/` — so `e2e/__screenshots__/**`
was never a write target at any point.

The earlier three-run result was 83/84 and is retained in git history. The final gate used
three fresh prepared databases, Flask processes, and Chromium processes per set. The full
runs passed 84/84 and wrote 86 images each; 85 were byte-identical. The sole remaining
state was a 213-pixel, MaxΔ=1 edge on a translucent `.summary-header`. After flattening
that capture-only surface, all six baselines the selector can affect were byte-identical
across three more fresh generations. Together this proves final **86/86 exact-byte
stability** without a tolerance increase.

> **↑ Superseded 2026-08-04.** That conclusion did not survive §8: five of the 86 flip
> between two rasters at byte-identical layout on `ubuntu-24.04`, and are now exempt from
> byte comparison. "Final" here means final *for this PR*, not final for the corpus.

---

## 4. Known reds and deliberate non-changes

### 4.1 Resolved: cross-process compositor bistability

The original evidence showed two discrete rendered states differing by exactly **18,190 px (1.5%)**, a whole-page
glyph-edge shift (text antialiasing), reproducible to the pixel. Proven pre-existing by
stashing all four `e2e/` changes and re-running the single test five times against a
freshly generated baseline on the **unmodified** helper:

```
PRE-CHANGE run 1: 18190 pixels different
PRE-CHANGE run 2: 1 passed
PRE-CHANGE run 3: 18190 pixels different
PRE-CHANGE run 4: 18190 pixels different
PRE-CHANGE run 5: 1 passed
```

Ruled out as the cause, across six consecutive loads: font faces loaded (31, identical
list), `document.fonts.status`, computed `font-family`, `-webkit-font-smoothing`, the
`<h1>` bounding rect (`49, 107, 277, 22.86`), `scrollHeight` (3144), `clientWidth`,
`devicePixelRatio` — all byte-identical every run. The flip was therefore in
rasterisation, per browser process, not in layout or font selection. Serializing the
compositor stages closes this class: the five residual targets were **5/5 byte-identical
across three fresh processes**, and the final partitioned full gate is 86/86.
*(That last clause is superseded — see §8. Serializing the compositor did close the
**glyph-edge antialiasing** class described in this subsection; it did not close the
**paint-offset rounding** class §8 measured, which is a different defect.)*

### 4.2 `prepare_e2e_db.py` deliberately keeps its uncurated catalog

`prepare_e2e_db.py` imports `apply_migrations` from `prepare_visual_db.py`, so making the
upgrade unconditional would have flipped the functional suite too. It must not:
`e2e/workout-plan.spec.ts:822` asserts *"Seed rows are uncurated → search-variant icon"*
and expects `fa-search`. Hence the `upgrade_catalog=False` default with an explicit
opt-in from the visual seeder only. `test_the_functional_seed_is_not_dragged_into_the_catalog_upgrade`
locks that decision.

The functional suite therefore still carries the same latent startup race. It is out of
scope here and needs its own packet.

### 4.3 The oversize contract carries a bounded, self-cleaning carve-out

> **✅ SPENT — the carve-out is now the empty set (verified 2026-08-29).** Both platforms
> were regenerated with segmented `user-profile-mobile` captures — linux in #281, win32
> in #304/#309 — so no committed baseline exceeds the surface limit and
> `AWAITING_SEGMENTED_REGENERATION` is `set()`. The paragraphs below describe the state
> *during this PR* and are kept for the reasoning, not the status. The equality assertion
> did **not** delete itself: with an empty constant it became a plain "no oversized
> baseline may be committed" guard, which is why it was deliberately kept rather than
> removed. The test's own docstring records that decision.

`AWAITING_SEGMENTED_REGENERATION` names the two retired baselines. The two constraints —
"the contract must be red today on exactly those two files" and "leave
`e2e/__screenshots__/**` untouched" — cannot both hold *and* leave the test green, because
the fix that removes those files is the regeneration step this PR is forbidden to do.

The carve-out is a strict **equality**, not an allowlist: a new oversized baseline fails
it, and so does a stale entry. Once regeneration replaces those names, the computed set
is empty, the constant no longer matches, and the test forces its own deletion.

---

## 5. Migration notes — the regeneration step

> **✅ COMPLETED on both platforms; retained as the method, not as outstanding work.**
> Linux landed in #281 (`864043f`), win32 in #304/#309 (`10ba89f`). All four steps below
> are done: `EXPECTED_SNAPSHOT_COUNTS` reads **66 / 15 per platform**, `snapshotManifest`
> was regenerated, and `AWAITING_SEGMENTED_REGENERATION` is empty. **Re-read this
> checklist before any *future* regeneration** — it is still the correct four-step
> procedure, but step 2's target is now 66/15, not the 66 → 68 written below, and step 3
> carries a later correction: never use `emit_baseline.py` for the manifest.

Regenerating the baselines is a separate, reviewed change. It must do all four of these
together, or CI goes red:

1. Regenerate each independently maintained platform set: delete
   `user-profile-mobile-{dark,light}.png`, add the four `-segment-N.png` files,
   and move that platform 66 → 68. PR #281 performs the Linux half; Windows
   remains an owner-local follow-up.
2. `tests/test_css_wp4_4_a_baseline_contracts.py::EXPECTED_SNAPSHOT_COUNTS` —
   move the regenerated platform's entry **66 → 68**.
   That test asserts the count, the exact sorted filename list, *and* a
   `nameAndSizeSha256` over names + file sizes, so it reds on the first regenerated PNG.
3. `docs/CSS_PHASE4_WP4_4_A_BASELINE.json` → `snapshotManifest` — regenerate with
   `scripts/css_audit/emit_baseline.py`. **Deliberately not touched here** (off-limits
   for this branch); it is the reason step 2 cannot be done early either.
   *(Correction recorded 2026-11-15, AUD-0029 in #580: for any future regeneration, do
   **not** run `emit_baseline.py`. It rebuilds the whole baseline file — re-pins
   `sourceCommit`, re-derives the surface metrics and can drop `stylelintSevenSurfaces` —
   and the win32 regeneration measured 170 leaf values moving to fix one digest. Edit only
   the affected `snapshotManifest` digest by hand, per
   [`.claude/rules/verification.md`](../../.claude/rules/verification.md#visual-baseline-prohibitions),
   which now holds the prohibitions from the retired
   [`visual_baseline_win32/CHECKPOINT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/492768b88ce96b141d4634ec082e3b78a7a4a7ec/docs/visual_baseline_win32/CHECKPOINT.md#6-hard-prohibitions) §6. The step above is retained as originally written.)*
4. Remove the regenerated platform's relative paths from
   `tests/test_visual_capture_contracts.py::AWAITING_SEGMENTED_REGENERATION`.
   The set becomes empty after both platform workflows are complete.

Also expected in that step: the plan-bearing baselines (`plan-*`, `workout-plan-*`,
`workout-log-*`, and any page rendering the video button) move **once**, to the curated
play-icon state, because the fixture is now catalog-upgraded before first paint. That is
the intended convergence, not a regression — it is the state a real user's app reaches
1.6 s after launch.

---

## 6. Evidence — commands and raw results

| Gate | Command | Result |
|---|---|---|
| Full pytest | `.venv/Scripts/python.exe -m pytest tests/ -q` | **2431 passed, 2 skipped** in 444.41s |
| New contracts (red) | `pytest tests/test_visual_capture_contracts.py -q --tb=line`, carve-out emptied, pre-fix | **4 failed, 4 passed** — see §3.1 |
| New contracts (green) | `pytest tests/test_visual_capture_contracts.py -q` | **11 passed** *(this PR's run; the file holds **15** contracts today — see §1)* |
| Test-inventory drift | `python scripts/generate_test_inventory.py --check` | DRIFT (expected: +8 nodes) → regenerated → **"Test inventory is up to date."** |
| pyright net-new | `npx pyright@1.1.410 --outputjson` + `scripts/pyright_baseline_diff.py` | **PASS — 0 net-new (baseline 175, current 175)** |
| tsc | `npx tsc --noEmit` | **exit 0** |
| JS unit | `npm run test:js` | **9 files, 105 tests passed** |
| E2E visual ×3 | fresh DB/server/browser generations, artifacts-only snapshot path | final partitioned gate **86/86 byte-identical** (§3.4) — *this PR's result, superseded the next day by §8; today's terminal contract is 81 byte-gated plus five semantically protected exemptions per platform* |

### `e2e/__screenshots__/**` is untouched

```
$ git status --porcelain e2e/__screenshots__      # (no output)
$ find e2e/__screenshots__ -name "*.png" | wc -l  # 168
$ git rev-parse HEAD:e2e/__screenshots__          # 99777891d27703d2ea7fb3165ca310f7b0cbd8a6
$ git ls-files -s e2e/__screenshots__ | wc -l     # 168
```

Every `--update-snapshots` E2E run used a scratch Playwright config whose
`snapshotPathTemplate` resolves under gitignored `artifacts/`; the committed screenshot
tree was never a write target.

### Production delivery

No application logic changed. Remediation B remains entirely test-side: the capture
forces `loading="eager"` / `decoding="sync"` on the live DOM before waiting, so production
lazy loading stays. The sole production-facing change makes Font Awesome local; it
removes the measured cdnjs 502/CORS failure while preserving version 5.15.4 and all three
font families used by the templates.

### Refactor-invariant check (root `CLAUDE.md` §1)

No plan / log / analyze / progress / distribute / backup behaviour changes: DB schema
unchanged, no API response shape touched, and no calculation module imported by anything
new. Coverage was added (11 contracts — **15** in the file today, see §1) and migration notes
are §5.

---

## 7. Remaining follow-up (not Gate 2 blockers)

1. ~~**Baseline regeneration is not done here** — §5 is its checklist and PR #281 owns it.
   Until it lands, `AWAITING_SEGMENTED_REGENERATION` is carrying two real oversized files.~~
   **✅ CLOSED.** Linux regenerated in #281, win32 in #304/#309; the constant is the empty
   set and no committed baseline exceeds 16,384 px (verified 2026-08-29).
2. **The functional suite's startup race (§4.2)** is unfixed and out of scope.
3. **`e2e/CLAUDE.md` is a shared, never-claimed path** per
   `docs/ai_workflow/PARALLEL_WORKFLOW.md`. It was edited additively (one section) because
   leaving it asserting a 66-file inventory would be doc drift; the owner should be aware
   rather than surprised by a conflict.

---

## 8. Compositor-layer paint offsets (2026-08-04)

A fourth cause, unaddressed by everything above. Recorded here in full because the Gate 2
section reads as final and is not.

### 8.1 What it looked like

`workout-plan desktop light` failed on the ubuntu-24.04 `visual-linux` job at a SHA whose
only content change was six stale progression PNGs. Across two deep-gate compares:

| Run | Result |
|---|---|
| [30866727146](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30866727146) | `workout-plan desktop light` failed all 3 attempts; **1 failed / 83 passed** |
| [30908183232](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30908183232) | **2 flaky / 82 passed** — `workout-plan desktop light` failed twice then passed, `plan-desktop-light-advanced` failed once then passed |

A green conclusion reached through retries is not a pass, so neither run met the bar.

### 8.2 What it actually was

Run 30866727146 kept all three attempts' PNGs. Attempt 1 and retry 2 were **byte-identical**
(`2fe65a80…`); retry 1 was different (`a5f4f8bb…`). Two rasters, one job, one SHA — so the
variable was the renderer, not the page.

Cluster-matching the two rasters resolves **197 differing clusters, essentially all of them
a `dy = 1` shift of unchanged pixel values, most with residual 0**. Row rules, glyph runs
and whole button pills were the same pixels one device row lower. That is paint-offset
rounding, not antialiasing:

```
y=447  A=(23,27,48)     B=(23,27,48)
y=448  A=(122,128,153)  B=(23,27,48)      <- separator in A
y=449  A=(31,35,52)     B=(122,128,153)   <- separator in B, one row down
y=452  A=(31,35,52)     B=(31,35,52)      <- re-synced
```

Chromium rounds an element's paint offset against the subpixel accumulation of the
compositor layer it paints into. `static/css/layout.css` promotes `.tbl-wrap`
(`translateZ(0)`, `backface-visibility: hidden`, `will-change: scroll-position`) and
`.tbl` / `.tbl--responsive` (`translateZ(0)`, hidden backfaces) for scroll smoothness. A
capture is taken at the origin and never scrolls, so it gains nothing from them and
inherits their rounding.

### 8.3 A falsified hypothesis, recorded so it is not retried

`--disable-lcd-text` and `--disable-partial-raster` were proposed for a glyph-antialiasing
flip. The cluster analysis above says no such flip occurred. Two generate runs carrying
both switches ([30922971713](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30922971713) /
[30923013576](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30923013576))
still disagreed on 2 of 86 images, and moved **12 baselines that were never unstable**.
They were dropped. An earlier `translateZ(0)`-removal experiment was also called falsified,
but it had only ever been run in *compare* mode against baselines generated **with**
promotion, so it could not have shown success whatever it did.

### 8.4 Status: RESOLVED by exemption, not by a fix

The defect is **not fixed**. Six independent capture controls were tried and none closed
it (§8.5), so the five captures selected by that evidence were taken off byte comparison
and their coverage rewritten as computed-style, geometry and DOM assertions. Later evidence
also observed the still-byte-gated `plan-desktop-light-simple` above tolerance (§8.6); ADR-011
keeps the terminal exemption set at exactly five. §8.10 is the exemption table; §8.9 is what
the gate did before it.

None of the controls in §8.5 shipped. They are recorded because they are measurements,
and because the next attempt should not re-run them.

### 8.5 The capture controls that were tried, and what each measured

**`dropCompositingHints()`** clears, at capture time only, every identity transform, every
non-`auto` `will-change` and every hidden `backface-visibility` on the page, then settles a
frame. Keyed on *computed* values rather than a selector list (presentation classes are
what CSS refactors rename, per `tests/test_visual_selector_contracts.py`), and restricted
to identity transforms, which paint nothing — removing one cannot move a pixel a real
transform was responsible for.

That took the four unstable images down to one, and the exact-head compare
([30925912334](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30925912334))
still red on `plan-desktop-dark-advanced`. A third raster of that image made the rest of
the mechanism measurable. Row rules in the advanced plan table sit at

```
271.28125   449.4375   608.875   768.3125   927.75   1124.625
```

px below the table top, and the table top is fractional too — **1826.1875 px** on the plan
page, the sum of every fractional height stacked above it. Chromium picks the device row
for a 1px rule from `boundary + fraction(table top)`, so three rasters at one SHA put the
first two rules at 270/449, 270/448 and 271/449 — exactly what fractions of ~0, ~0.19 and
~0.22 predict. Nothing above the table appears in that capture, and it was steering the
capture's pixels anyway.

A paint-origin snap was also tried, on the theory that the table's fractional document
top was the varying quantity. **A geometry probe falsified that.** With `PW_ORIGIN_PROBE=1`
every capture logged document size, viewport, the captured table's rect, its first eight
row rects and its whole ancestor chain to five decimal places. Across two ubuntu-24.04
runs at one SHA, **all 84 records matched exactly** while the PNGs did not. Layout is not
the variable; raster is. The snap was removed rather than kept as a harmless extra.

The remaining controls, all capture-side, all keeping production untouched:

| Control | Where | Measured effect |
|---|---|---|
| `dropCompositingHints()` | `e2e/visual-helpers.ts` | 4/86 unstable → 0/86 over two runs; a later compare still flipped one image |
| `--disable-lcd-text`, `--disable-partial-raster` | `playwright.config.ts` (Linux) | 7/86 → 2/86 over three runs |
| `--num-raster-threads=1` | same | still 2/86, different pair |
| `--max-untiled-layer-{width,height}=20000` | same | still 2/86 |
| explicit document `clip` on full-page captures | `expectFullPageScreenshot` | still 3/86 |

Every one of those controls moved baselines — the fullest set moved 53 of 86 — without
buying determinism, which is why none of them shipped. Merging any of them would have
traded one red gate for a much larger diff and the same red gate.

### 8.6 Historical eight-set experiment matrix (measured through 2026-08-04)

*Correction note, 2026-08-30: this section was previously titled “Which captures flip,
measured over every experiment.” That heading and the prose after the table generalized a
bounded historical sample into a corpus-wide claim. The table itself remains unchanged as
the provenance of those eight experiment sets; later committed-baseline evidence is recorded
separately below rather than being miscounted as a ninth set.*

8 independent sets, 21 generations, 6 capture configurations. A set is "unstable" for an
image when that image is not byte-identical across every run in the set.

| Capture | Sets flipped | Worst diff | Fails the 800px gate? |
|---|---:|---:|---|
| `workout-plan-desktop-dark` | 6/8 | 9,247 px | yes |
| `plan-desktop-dark-advanced` | 5/8 | 24,615 px | yes |
| `workout-plan-desktop-light` | 5/8 | 49,500 px | yes |
| `plan-desktop-light-advanced` | 3/8 | 22,633 px | yes |
| `plan-desktop-dark-simple` | 1/8 | 26,930 px | yes |
| `log-desktop-light` | 1/8 | 178 px | **no** — under tolerance |
| `workout-plan-mobile-light` | 1/8 | 13 px | **no** — under tolerance |

The first five were selected for the exemption from this sample. The last two stay on the
byte gate: they were seen to flip, but by less than the 800px `maxDiffPixels` the suite
already allows, so those observed flips could not red it. `plan-desktop-light-simple` —
same page, same width class, other theme — was observed to flip in **0/8** of these sets
and remained byte-gated. That zero is a historical non-observation, not proof of stability.

**Later Linux evidence (run 2026-08-24; correction recorded 2026-08-30).** Scheduled deep-gate
[run 32688747703](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/32688747703),
job `97318476983`, first failed `plan-desktop-light-simple` by **11,392 pixels** (ratio
0.02), then passed it on Playwright retry #1 and ended **`1 flaky` + `99 passed`**. The
step, job and run were green only after that retry, so this was a **flaky-success**, not a
clean comparison and not a terminal failure. Here, **clean** means no failed attempt,
retry or flaky tally; **flaky-success** means an attempt fails but a configured retry passes
and leaves the job green; **terminal failure** means the comparison remains failed after
the retry policy and the job fails. The failure-only report-and-diff upload was therefore
skipped, and the run retained zero GitHub Actions artifacts. The job log is the surviving
primary evidence.

This later committed-baseline compare used a different evidence unit from the eight
generation-against-generation experiment sets, so rewriting **0/8** as **1/9** would be
false provenance. It does, however, falsify the broader claims that the exempt five were
the only captures ever observed above tolerance and that a green job necessarily compared
cleanly. The V1 probe in §9 later observed `plan-desktop-light-simple` unstable in its
Windows control arm but not its Linux arms; that non-reproduction does not erase this direct
Linux observation. ADR-011 keeps the capture byte-gated and the exemption set at five.

### 8.7 Windows

`e2e/__screenshots__/win32` is a separately maintained owner-local set that no CI job
regenerates, and it was already stale before any of this: against a pristine `main` tree
at the pinned Playwright 1.61, a full local `win32` compare reds broadly, and
`plan-desktop-light-advanced` alone differs from its committed baseline by 541,849 px
(29%).

> **Discharged 2026-08-08 by #309 (`10ba89f`).** The regeneration-and-review follow-up
> this paragraph tracked is done: the win32 corpus was regenerated locally under owner
> by-eye review, and a full local `win32` compare returns **66 passed** for
> `visual.spec.ts` and **18 passed** for `visual-baseline-thumbnails.spec.ts`
> — **measured at `21df713`** (2026-08-10, i.e. including #316/#317/#318), with
> `git status --porcelain e2e/__screenshots__` empty after every run.
>
> **That figure is pinned to a commit deliberately.** Neither win32 suite runs in required
> CI, so a later CSS or template change can stale these baselines with nothing going red;
> treat any commit after the pin as unmeasured until the two suites are re-run locally.
>
> > **Scoped 2026-08-29 — this warning now covers *fifteen* captures, not eighty-one.**
> > The `21df713` pin is **91 commits behind `main`** at `116d3c5`, and #339 and #351 have
> > moved win32 baselines since. But `visual.spec.ts`'s **66** win32 captures stopped being
> > pin-dependent when #322 added `visual-windows` to `ci.yml`: they are byte-compared on
> > every PR and every push to `main`. What the paragraph above still correctly describes is
> > the **15 `visual-baseline-thumbnails.spec.ts` win32 captures**, which remain on no CI
> > path at all. Do not cite `21df713` as the currency of the whole win32 corpus.
> The converse is also not safe to assume — #317 was a real rendering fix that moved **no**
> capture, because it changes visibility inside the `#superset-actions` container, which is
> itself `display: none` in the rest state these suites capture. **Compare first; never
> regenerate on the theory that a change "must" have moved pixels.**
>
> **"no CI job regenerates win32" still holds, but `visual.spec.ts` now runs in CI.**
> `ci.yml` carries a `visual-windows` job on every PR and every push to `main`, pinned to
> `windows-2022`. It is **compare-only** — no generate mode, `--update-snapshots` never
> passed, and it fails if anything under `e2e/__screenshots__` changes during the run — so
> CI measures the 66-test primary corpus and still cannot produce it. Regeneration remains
> a reviewed local run.
>
> **The premise of this section's first sentence is also disproven.** It reasoned that a
> local corpus could not be compared on a runner. Measured on 2026-08-10 (deep-gate run
> 31437353755, `windows-2022`): **84 passed**. Five of those tests are byte-gate-exempt
> (§8.10) and capture nothing, so the run wrote **81** captures — 66 of them from
> `visual.spec.ts`, 15 from the thumbnails spec — and all 81 matched byte for byte, zero
> failures. §3.4's **86** is the pre-exemption inventory measured on 2026-08-03, before
> §8.4; it is not what this run wrote. The 66 primary tests then passed on both #322 CI
> attempts, so that corpus is runner-portable.
>
> **The 18-test thumbnail suite is deliberately excluded from the per-PR job.** On both
> #322 attempts, `plan-desktop-light-simple` failed and its pixel difference varied within
> a single Playwright attempt (including 40,504 → 13,067 → 27,688 px). That is a rendering
> race, not stale baseline drift, and it invalidates the earlier Linux-only 0/8 flip
> measurement below for Windows CI. No tolerance, retry, `BYTE_GATE_EXEMPT` entry or PNG
> changed. Fix the race before widening `visual-windows`; until then the thumbnail corpus
> remains local/opt-in and can stale silently.
>
> The `plan-desktop-light-advanced` figure is historical: that capture is byte-gate exempt
> and has no baseline on either platform. Full detail: `MASTER_HANDOVER.md` §"Known Windows
> visual reds".

The exemption does touch `win32`, and must: the five captures no longer produce a PNG on
*any* platform, so their `win32` files are deleted too. Nothing else in that set changes.

### 8.8 What the gate did before the exemption

After #294 merged (`73c5c46`), three back-to-back `compare` runs on `main` `ac2923b`,
same job, same SHA, no code between them:

| Run | Result |
|---|---|
| [30932981910](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30932981910) | **84 passed** — zero `flaky`, zero `retry #`, zero failed attempts |
| [30933376145](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30933376145) | **2 failed, 1 flaky, 67 passed** (14 skipped — a failure in a `serial` describe skips the rest) |
| [30933393732](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30933393732) | **1 flaky, 83 passed** — green conclusion, reached by a retry |

One run in three meets the bar. That is the number to quote for the *pre-exemption* gate:
it was not red, and it was not green either — it was a coin flip, and a single green
compare proved nothing.

### 8.9 What the exemption does and does not do

It removes **byte comparison** from five captures. It does not skip them, delete them,
narrow the viewport, raise a tolerance, add a retry, mask a region, or crop anything:

- all five tests still run, at the same 1440×900 viewport, on the same seed;
- all five still build the page, settle it, and fail on a console error;
- all five still assert the page rendered (`expectRenderedWithoutByteComparison`);
- the other 81 captures are byte-compared exactly as before, at `maxDiffPixels: 800`
  and `threshold: 0`.

The viewport is deliberately **not** narrowed. Narrowing it would make the raster defect
go away by testing a different layout, which is not the same thing as covering the layout.

### 8.10 The exemption table — what each capture covered, and what covers it now

Replacements live in `e2e/workout-plan-desktop-contract.spec.ts`, which runs the same
1440×900 matrix (2 themes × 2 view modes) in the `visual-linux` job beside the specs it
replaces. `BYTE_GATE_EXEMPT` in `e2e/visual-helpers.ts` is the single source of truth;
`tests/test_visual_capture_contracts.py` pins it as a strict equality, asserts the five
have no committed PNG on either platform, asserts both capture paths honour the
diversion, and asserts the replacement spec contains no `toHaveScreenshot`.

| Removed capture | What the pixels covered | What covers it now |
|---|---|---|
| `workout-plan-desktop-light` | Whole plan page at 1440, light: section presence and order, navbar, table container, page width, light theme surfaces | `page composition and section order: light *` — the three `[data-section]` frames present, visible and in ascending vertical order; navbar, `.tbl-wrap` and the table visible; `[data-visual-surface]` count pinned at 14; no surface painted outside the document box; `clientWidth === 1440` and `scrollWidth > clientWidth`. Plus `theme surfaces and separator contrast: light *` — body background pinned to `rgb(238, 241, 246)` and table text ≥ 4.5:1 |
| `workout-plan-desktop-dark` | Same, dark | Same assertions at `theme = dark`; body background pinned to `rgb(15, 18, 32)` |
| `plan-desktop-light-advanced` | Exercise table at 1440, light, advanced view: the full 22-column disclosure, row content, per-row controls | `progressive column disclosure: light advanced` — the exact ordered list of 22 visible headers, `tbl--view-advanced` on the table, exactly the six `col--low` columns that simple hides, and one visible cell per visible column on all 6 rows |
| `plan-desktop-dark-advanced` | Same, dark | Same, at `theme = dark` |
| `plan-desktop-dark-simple` | Exercise table at 1440, dark, simple view: the reduced 16-column disclosure | `progressive column disclosure: dark simple` — the exact ordered list of 16 visible headers and the same per-row cell count check. `plan-desktop-light-simple` is not exempt and remains byte-compared, so the simple view keeps a pixel baseline in one theme; §8.6 records its later Linux flaky-success above tolerance |

Row-level coverage that all five shared is asserted once per theme/mode in
`row media and controls`: six decoded thumbnails whose `src` stays inside
`/static/vendor/free-exercise-db/exercises/`, six media buttons, six swap controls with a
rendered box, six remove controls, and — the one the plan-bearing baselines were the only
guard for — the **4 curated / 2 uncurated** media split, which moves if
`upgrade_catalog_from_seed()` ever races first paint again (§0 cause 1).

**What is genuinely lost.** Pixel-level appearance of the plan table in four of six
theme/mode combinations: exact spacing, font rendering, badge and button styling,
thumbnail cropping. Structure, disclosure, colour tokens, contrast and control presence
are all still asserted, but a purely cosmetic regression inside those four captures that
changes no computed value would now pass. That is the cost of the exemption and it is not
hidden: `plan-desktop-light-simple`, every tablet and mobile plan capture, and the whole
`workout-log` table matrix remain byte-compared, so the same components are still
pixel-covered elsewhere in the corpus.

## 9. The capture-side hypothesis, measured and falsified (2026-08-29)

§8.5 recorded `dropCompositingHints()` reaching **4/86 unstable → 0/86 over two runs** and
then rejected it because an exact-head *compare* stayed red on `plan-desktop-dark-advanced`.
§8.3 states, of a different experiment, that a compare against baselines generated **with**
the promotion "could not have shown success whatever it did" — and that objection was never
applied to this one. So the single control that reached zero instability had been discarded
on evidence that cannot distinguish *nondeterministic* from *legitimately different*.

Under the V1 owner ruling that gap was measured properly. **The hypothesis is falsified.**
The control was right to be rejected; the reasoning in §8.5 was not.

### 9.1 Method

Throwaway branch `probe/v1-drop-compositing-hints` (`94e8ec6`, `7afb170`), based on
`8c844df`. **Nothing merged, no baseline committed, no tolerance, viewport, mask, crop or
retry changed, and `BYTE_GATE_EXEMPT` was not edited.**

- `dropCompositingHints()` restored verbatim from `947ba57`, called at the end of
  `prepareForScreenshot()` only under `PW_DROP_HINTS=1`.
- `isByteGateExempt()` returns false under `PW_MEASURE_EXEMPT=1`. **Without this the probe
  is blind to the five captures it exists to measure** — an exempt capture returns before
  `toHaveScreenshot` and writes no file even under `--update-snapshots`.
- A `workflow_dispatch` workflow could not be used: GitHub resolves dispatch from the
  **default branch**, returning `HTTP 404: workflow v1-probe.yml not found on the default
  branch`. A push trigger filtered to that one branch name was the only route that left
  `main` untouched.
- Four jobs (2 platforms × 2 arms), each running **three sequential generations** with its
  own prepared DB, Flask process and Chromium process, resetting `e2e/__screenshots__`
  between them. Rasters were compared **only** with rasters from the same platform, arm and
  job — never against a committed baseline.

Run [33274031928](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33274031928),
all four jobs success, all twelve generations exit 0. Images `ubuntu24/20260823.283.1` and
`win22/20260824.284.2`; Playwright 1.61.0, Node 24, Python 3.14.6.

### 9.2 Result

Per platform, own tree only — **86** captures each, which is 81 byte-gated plus the five
exempt that only the bypass makes visible:

| Platform | Arm | Captures | Stable | Unstable |
|---|---|---:|---:|---:|
| ubuntu-24.04 | control | 86 | 83 | **3** |
| ubuntu-24.04 | treatment | 86 | 85 | **1** |
| windows-2022 | control | 86 | 83 | **3** |
| windows-2022 | treatment | 86 | 83 | **3** |

| Platform | Stabilised by the treatment | Unstable in **both** arms | **Newly** unstable |
|---|---|---|---|
| ubuntu-24.04 | `plan-desktop-dark-advanced`, `plan-desktop-dark-simple` | `workout-plan-desktop-dark` | none |
| windows-2022 | `plan-desktop-light-simple` | `plan-desktop-light-advanced`, `workout-plan-desktop-dark` | **`workout-plan-desktop-light`** |

`workout-plan-desktop-dark` is unstable in **all four arms**. On `windows-2022` the treatment
fixed one capture and broke another, netting zero. Linux 3 → 1 over three generations is not
the 0/86 that two runs suggested.

`plan-desktop-light-simple` was unstable in the `windows-2022` **control**, independently
reproducing the #322 finding that keeps `visual-baseline-thumbnails.spec.ts` out of
`visual-windows`.

### 9.3 The residual is not the mechanism §8 diagnosed

§8.2 found **197 differing clusters, “essentially all of them”** a `dy = 1` shift of unchanged
pixel values with residual 0. Testing whether a one-device-row shift reconciles the
differing rows of the residual pairs:

| Pair (gen1 vs gen2) | Differing rows | Explained by a 1-row shift |
|---|---:|---:|
| ubuntu treatment, `workout-plan-desktop-dark` | 461 / 2517 | 9.3% |
| ubuntu control, `workout-plan-desktop-dark` | 208 / 2517 | **0%** |
| windows treatment, `workout-plan-desktop-light` | 493 / 2516 | 7.5% |
| windows treatment, `workout-plan-desktop-dark` | 426 / 2517 | **0%** |

Nothing here matches the paint-offset signature, and the differences are confined to the
lower ~40% of the page (first differing row ~1542–1710 of ~2517). **On `8c844df` the residual
instability is a different defect from the compositor-layer paint-offset rounding §8
measured.** That is a characterization of these four pairs, not a full re-diagnosis — but it
means a future attempt must start from a fresh diagnosis and a **newly named, testable
rendering hypothesis** for the *current* residual rather than from §8's mechanism. **It is
not independent evidence** — it is the same four pairs from the
same run as §9.2 — so it is offered as a pointer for the next diagnosis, not as a second proof.

### 9.4 What this does and does not settle

**Settled:** removing the compositor promotion at capture time does not make the corpus
byte-deterministic on either pinned runner image. The measurement covers all five exemptions
and `plan-desktop-light-simple` explicitly, on both platforms.

**Settled by owner decision, 2026-08-30:** **81 byte-gated captures plus five explicitly
exempt captures protected by pinned semantic contracts, per platform, is the terminal
visual contract.** The exemption is accepted on measured evidence rather than on exhaustion:
the approved capture-side hypothesis was tested and falsified. The rendering defect itself is
not fixed; the bounded semantic replacement is the accepted policy. Any future investigation
requires a newly named, testable rendering hypothesis and separate authorization. The owner
decision is recorded in `DECISIONS.md` ADR-011 and `OPEN_WORK_EXECUTION_PLAN.md` Packet V1.

**Still true, and unchanged by any of this:** a clean committed-baseline compare is not
evidence of determinism, and must not be cited as one.
