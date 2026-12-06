# Leftovers by Priority

> **Trimmed 2026-12-06. This file is no longer a queue.** It was reconciled on 2026-10-20, and
> its owner-gated remainder moved to [`OPEN_WORK_EXECUTION_PLAN.md`](OPEN_WORK_EXECUTION_PLAN.md) §0.5. This file keeps the rules that outlived their
> items, two P3 proposals, the held-artifact table, the source TODOs, the FINDING-1 record and
> an index of the entries that code, CI and other docs cite. The full v18–v27 record is in the
> [copy at `6e2ae526`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md): audit findings N1–N10, every P1, P2 and P3 entry with its
> original text, the done-or-superseded table, the artifact tables and the evidence logs.
> Retiring the file still waits on its inbound comments in `.github/workflows/ci.yml`
> (`project_direction/AGREED_PLAN.md` §12).

## Status

Every P1 item is retired: P1.0 (#278), P1.1 (#295), P1.2 (#327), P1.3 and P1.8 (#292), P1.4
(#291), P1.5 (#284), P1.6 by owner decision
([closeout](P1_6_DEPENDENCY_QUEUE_CLOSEOUT.md)) and P1.7 (#285). So is every P2 item but one:
P2.1 closed by owner decision on 2026-08-13, P2.2 shipped as #339, #281, #294, #298 and #309
discharged P2.3, P2.5 shipped as #286, P2.6 shipped on 2026-08-04 and P2.7 as #357. The
`npm audit` policy row closed when the policy was enforced on 2026-08-21.

The owner-gated remainder was decided on 2026-12-03:

- **P2.4**, manual-edit provenance staleness, is an accepted limitation
  ([#687](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/687)). Reopen it only if it misleads in real use.
- **§4's two taxonomy markers** stay as they are ([#620](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/620)): `Front-Shoulder` remains
  the canonical label, and both `Mid/Upper Back` aliases keep mapping to `Upper Back`.
- **The shared-CSS proposals**, including wider `d-flex` / `d-inline-block` activation, closed
  as not planned ([#623](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/623)).

The other P3 proposals are parked in [`OPEN_WORK_EXECUTION_PLAN.md`](OPEN_WORK_EXECUTION_PLAN.md) §5 (Fatigue Phase 3, User Profile v2, Testing
Strategy Phases 3 and 5), deferred in the orchestration plan (`$orchestrate`), or closed.
Nothing in this file is dispatchable. The full copy's [§2 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#2-findings-that-are-already-done-superseded-or-no-longer-relevant) lists findings
already done, superseded or no longer relevant: do not resurrect them from unchecked boxes or
old dated prose.

## Entries cited from code, CI and other docs

| Entry | Cited from | Where it lives now |
|---|---|---|
| P1.6, dependency-queue triage | [`P1_6_DEPENDENCY_QUEUE_CLOSEOUT.md`](P1_6_DEPENDENCY_QUEUE_CLOSEOUT.md) | [P1 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p1--small-closeouts-that-remove-real-debt--all-retired-2026-08-13) |
| P1.7, repository-hygiene gaps | [`TESTING_STRATEGY_PLANNING.md`](TESTING_STRATEGY_PLANNING.md) | [P1 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p1--small-closeouts-that-remove-real-debt--all-retired-2026-08-13) |
| P2.1, Fatigue Phase 2 Stage 4 disposition | [`fatigue_meter/PLANNING.md`](fatigue_meter/PLANNING.md), [`fatigue_meter/PHASE2_PLANNING.md`](fatigue_meter/PHASE2_PLANNING.md) | [P2 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p2--productworkflow-activities-that-can-be-explicitly-closed-or-advanced) |
| P2.6, `j_known_live_mutation.mjs` digest | `.github/workflows/ci.yml`, `tests/test_css_audit_digest_normalization_contracts.py`, [`CSS_THEME_DARK_P3_A0_AUDIT_EVIDENCE.md`](CSS_THEME_DARK_P3_A0_AUDIT_EVIDENCE.md) | [P2 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p2--productworkflow-activities-that-can-be-explicitly-closed-or-advanced) |
| P2.7, checkout-name-dependent consult test | `tests/test_consult_adapter.py` | [P2 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p2--productworkflow-activities-that-can-be-explicitly-closed-or-advanced) |
| P3, "Nothing ties the committed `bootstrap.custom.min.css` to its SCSS source" (retired by #335) | `.github/workflows/ci.yml` | [P3 list](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p3--valid-proposals-not-forgotten-near-complete-work) |
| P3, six E2E specs hard-code `http://127.0.0.1:5000` (resolved) | [`OPEN_WORK_EXECUTION_PLAN.md`](OPEN_WORK_EXECUTION_PLAN.md) §0.6 | [P3 list](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p3--valid-proposals-not-forgotten-near-complete-work) |
| P3, inert `d-flex` / `d-inline-block` consumers | `scss/custom-bootstrap.scss`, `tests/test_css_display_utilities_contracts.py` | [Below](#p3-proposals-kept-here) |
| The `npm audit` severity / exception policy row | [`NPM_AUDIT_SEVERITY_POLICY_DECISION.md`](NPM_AUDIT_SEVERITY_POLICY_DECISION.md) | [§6 table](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#6-definition-of-closed-for-this-queue) |
| §3 hold table | [`TESTING_STRATEGY_PLANNING.md`](TESTING_STRATEGY_PLANNING.md), [`OPEN_WORK_EXECUTION_PLAN.md`](OPEN_WORK_EXECUTION_PLAN.md) §0.5 | [Below](#3-held-local-artifacts) |
| §4 source TODOs and §4a FINDING-1 | [`OPEN_WORK_EXECUTION_PLAN.md`](OPEN_WORK_EXECUTION_PLAN.md) §0.5, [`MASTER_HANDOVER.md`](MASTER_HANDOVER.md), `tests/test_program_backup_restore_fuzz.py` | [Below](#4-remaining-source-todos) |

## Rules that outlive their items

Each rule is quoted from the retired entry named in bold. The full entries are in the
[copy at `6e2ae526`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md).

- **P2.3, visual baselines.** Still binds any future baseline work: **never blind-rebaseline**, never raise the global tolerance, never gate on an exact pixel count for a banded red, run the **compare before regenerating anything**, and treat an owner by-eye review as mandatory for each regeneration — it attests to the pixels reviewed, not to future diffs. Also still true: no CI path generates win32 baselines, so a win32 corpus can stale silently and must be re-measured rather than assumed. Any future rendering investigation requires a newly named, testable hypothesis and separate authorization.
- **P2.1, fatigue thresholds.** The closing prohibition survives the retirement and still binds: **never tune thresholds or make 2D-D prescriptive without the documented evidence bar and fresh approval.** The Fatigue Phase 3 proposal adds: "Do not invent domain thresholds."
- **P1.5, modal keyboard tests (KI-006).** **Do not re-open, and do not "restore" the removed guard or fallback click — their absence is the point.**
- **P2.6, line-ending digests.** **The standing obligation survives the closure: any future packet that re-pins that digest must still state which line-ending form it pinned**, and the contract test now reds if the constant stops being the canonical digest of the tracked file. The `.gitattributes` alternative was rejected — it would have re-pinned this one constant by changing how *every* file in the repository is checked out, to fix a defect that lives in one script.
- **P2.7, escape-path tests.** The finding's durable lesson survives the retirement: *a literal directory name is only "outside the repo" until someone clones into a directory with that name*, and the comment left at the fix site says so.
- **P1.2, local artifacts.** The one thing that survives is a boundary, not a task: the authorization was **path-specific** and conferred nothing over `wp4_4` or `environment-backups`, which remain held.
- **§2, A-numbers.** When citing "A-numbers," always name the source document.

## P3 proposals kept here

*The sections from here to the end are quoted as written on their dates. Cross-references
inside them ("above", "below", "the old plan", "the Authority note") point into the
[full copy](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md), and a status word in a dated block is evidence of what was true on that
date, never an instruction.*

The first proposal has no other home. The second is the entry that `scss/custom-bootstrap.scss`
and `tests/test_css_display_utilities_contracts.py` cite. [#623](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/623) closed its widening
as not planned on 2026-12-03 (AUD-0415), keeping the current display-utility scope and the
`KNOWN_INERT` contract.

- **App-JS TypeScript checking:** `tsconfig.json` still covers E2E/config only.
  Expanding it across ~14.6k lines of untyped app JavaScript is a large
  migration, not the cheap A12 task the old plan implied.
- **Inert `d-flex` / `d-inline-block` consumers.** *(Corrected 2026-08-13: the
  bullet was written inside #303 while it was still a draft and said "**draft PR
  #303**, unmerged". **#303 merged 2026-08-08 as `42e8a4d`**, with its Linux
  baselines following in #308 (`99e172d`). That changes only the provenance
  sentence — **this bullet remains a PROPOSAL and nothing in it is authorized.**)*
  OD-2 (implemented and owner-accepted, shipped in **PR #303**, `42e8a4d`)
  restored Bootstrap's `display`
  utility but deliberately narrowed it to `values: none inline` — enough for
  `d-none` and its indivisible `d-lg-inline` partner, and no further. `d-flex`
  (15 call sites) and `d-inline-block` (1, `templates/fatigue.html:22`) are
  therefore **still inert by design**, recorded in `KNOWN_INERT` and pinned by
  `tests/test_css_display_utilities_contracts.py::test_the_deliberately_withheld_utilities_stay_withheld`,
  so the narrowing cannot widen without updating the contract. Activating them is
  a one-line SCSS change but **a rendering change, not a bug fix** — and #303
  merging does **not** pre-authorize it; #303 shipped the narrowing, not its
  widening. Measured
  against a same-machine baseline it moves **12 further visual captures** —
  session-summary ×6 and weekly-summary ×6 at 120k–564k pixels each, because
  those pages build `d-flex` rows in JS — plus the `/fatigue` period select from
  `block` to `inline-block`. Needs its own packet with **dedicated
  visual-baseline review and regeneration**; do not fold it into an unrelated
  change. Measurement:
  [`dnone_display_utilities/EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/dnone_display_utilities/EVIDENCE.md) §3, §7.

## 3. Held local artifacts

The "Hold or review before deleting" table from §3, with sizes measured in August 2026.
Deleting anything further is a new owner decision with its own path-specific authorization.

| Target | Observed size | Why it is protected |
|---|---:|---|
| Any worktree backing an open PR | — | Recheck `gh pr list` immediately before the cleanup pass; the set changes daily. |
| `data/auto_backup/*.db` | 5.6 MB / 7 snapshots | Real recovery snapshots; retention/rotation owns them. |
| `artifacts/wp4_4/` | 643 MB | Theme-dark P3 may need prior instrumentation context. Extract reusable inputs or explicitly reject P3 before deleting. |
| current checkout and current document change | — | Never include in a bulk deletion. The main checkout currently holds uncommitted doc work (see Authority note). |
| local branches not proven patch-equivalent | — | Preserve salvage branches and unique commits; inspect PR/squash history first. |

## 4. Remaining source TODOs

Three `TODO` markers remain in production Python, covering two decisions
(`constants.py` carries the same question on two adjacent alias lines). None is a
quick implementation task without an owner decision. No `TODO`/`FIXME` markers
remain in `static/js/`.

| Location | TODO | Disposition |
|---|---|---|
| [`utils/constants.py:19`](../utils/constants.py#L19) | Consider collapsing `Front-Shoulder` into anatomical deltoid naming. | **OWNER / taxonomy migration.** Cross-module string matching makes this a product/data migration, not a rename. |
| [`utils/constants.py:100-101`](../utils/constants.py#L100-L101) | Decide whether `Mid/Upper Back` remains a dedicated grouping (duplicated on both casing aliases). | **OWNER / taxonomy decision.** Preserve current aliases until decided; resolve both lines together. |
| ~~[`utils/program_backup.py:18`](../utils/program_backup.py#L18)~~ | ~~`schema_version` is written but not consumed.~~ | **RESOLVED 2026-08-14** — Testing Strategy D6 decided as retain-informational, recorded as [ADR-008](DECISIONS.md). The TODO is replaced by a stated contract at the definition site. |

### 4a. FINDING-1 — a restored non-numeric rep range breaks analysis (OWNER-gated)

Found by Testing Strategy Phase 3 Packet E and pinned as a **known-defect test**, not fixed.
`restore_backup()` applies no bounds validation, so a `program_backup_items` row whose
`min_rep_range` holds non-numeric text restores with HTTP 200 and then breaks the analysis
surfaces. Reachable without hand-editing the database: a backup taken before
`validate_workout_bounds` gated that field, or one taken from a `user_selection` row written
through a route that still does not validate it.

**[UPDATED 2026-08-15] The affected-site count is SIX, not four**, and site 3's symptom was
described wrongly. Corrected table:

| Site | Location | Symptom |
|---|---|---|
| 1 | `utils/weekly_summary.py::_aggregate_weekly_volumes` | `GET /weekly_summary` → **HTTP 500** |
| 2 | `utils/effective_sets.py::get_rep_range_factor` | **second, independent** 500 — a site-1-only guard does **not** fix it |
| 3 | `utils/_fatigue/core.py:124` | `'abc' > 0` **raises**; the "Projected fatigue unavailable" badge is the *route-level catch-all* at `routes/weekly_summary.py:94-96`, **not** a designed fallback — and it is invisible today because the page 500s at `:50` first |
| 4 | `utils/session_summary.py` | byte-identical arithmetic off the same `user_selection` join |
| **5** | **`utils/progression_plan.py:312`** | **`GET /progression` → HTTP 500** when `max_rep_range` is the poisoned column (`target_reps = current_reps + 2`). **[CORRECTED 2026-08-20 — the route is `POST /get_exercise_suggestions`, not `GET /progression`; see the update note at the end of this section.]** |
| **6** | **`utils/export_service.py:490`** | **one bad row blocks the entire plan→log export** with a message naming no exercise. **[CORRECTED 2026-08-20 — this surface returns 400, not 500, and since #394 its message does name the routine and exercise; see the update note at the end of this section.]** |

A seventh, non-raising surface: the SQL twin at `utils/weekly_summary.py:323`
(`calculate_isolated_muscles_stats`) does **not** raise — SQLite coerces the unparseable text to 0,
so `('abc' + 8)/2.0` yields **4.0** rather than the intended 7.0. That is a plausible wrong number,
not a detectable sentinel, and it reaches `/weekly_summary`, `/session_summary` and the Excel
export at `utils/export_service.py:362`.

**Why it is not fixed yet.** Site 2 is a calculation surface, so a fix is **Large** under
[`QUALITY_GATE.md`](ai_workflow/QUALITY_GATE.md) — Gate 0 + council + `product-risk-reviewer`. It is
also a *semantic* choice, not a null check: treating a non-numeric rep range as missing yields
`DEFAULT_MULTIPLIER = 1.0` and `avg_reps = 0.0`, i.e. **silently different volume numbers**, versus
rejecting or repairing at restore. That is the partial-vs-refusing owner decision recorded in
[`testing_phase3/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_phase3/PLANNING.md) §3.4.

> **Superseded 2026-08-15 — the owner decided skip, and the restore boundary is fixed.** The
> paragraph above remains the accurate record of *why* the calculation sites were not touched, and
> that reasoning still governs: they are still not touched. What changed is the input gate.

**RESOLVED at the boundary 2026-08-15 — the ingress is closed; the six sites are unchanged.**
The owner selected **skip at restore, per row** (Option B). `restore_backup()` now validates every
item against the canonical `validate_workout_bounds` contract and skips failures instead of
inserting them, so no conformant database can present a non-numeric rep range to any calculator.
**No calculation file, and no `utils/_fatigue/**` file, was modified** — mapping the value onto a
number stays the rejected option, for exactly the reason recorded above.

Nullability detail: `program_backup_items` declares `weight`, `min_rep_range` and `max_rep_range`
NOT NULL with only `rir`/`rpe` nullable, while `validate_workout_bounds` has one `allow_null` flag
for all four fields *and* maps `""` onto null. The restore path therefore never sets that flag; it
omits `rir` — leaving it UNSET — when and only when it is exactly `None`. A blank is rejected on
every column, including `rir`.

**Still open, separately scoped: rows already poisoned by a pre-fix restore.** Runtime behavior for
them is deliberately unchanged — they still reach the six sites and still raise. Repair is possible
today through the Plan editor, but **only in the order Min Rep → Max Rep** **[CORRECTED 2026-08-20 — the rule was "edit the poisoned column first", and #394 removed the constraint entirely; see the update note below]**:
`routes/workout_plan.py:390-401` re-reads the untouched sibling rep column and feeds it to the
validator, so editing Max Rep first returns a 400 naming *Minimum reps*, a field the user did not
touch. A user-facing diagnostic naming the routine and exercise instead of a bare 500 is the
follow-up; it is **not** in the ingress packet because every candidate fix at those sites is a
calculation-semantics change requiring its own Gate 0.

> **[UPDATED 2026-08-20 — the residual described immediately above is CLOSED, and
> five statements in this §4a are corrected.]** **#394** (`c208745`) shipped both
> halves of that follow-up without touching a calculation file. The measured
> corrections were recorded only in
> [`finding1_residual/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md) because §4a was
> read-only for that packet; they are folded in here, which is what that document
> asked a later packet to do.
>
> 1. **The diagnostic shipped.** New read-only `utils/rep_range_integrity.py`
>    names the routine and exercise on all five failing surfaces —
>    `GET /weekly_summary`, `GET /session_summary`, `GET /export_to_excel`,
>    `POST /export_to_workout_log` and `POST /get_exercise_suggestions` — wired
>    in from four route modules. It runs
>    **only inside a handler whose failure has already happened**, so a conformant
>    database never reaches it. **HTTP status codes and the `error_response` JSON
>    envelope are unchanged**; this is message text only.
> 2. **The edit-order trap is CLOSED, and the rule it documented was wrong twice.**
>    §4a says repair works "only in the order Min Rep → Max Rep". The measured
>    2×2 matrix was symmetric: editing the *poisoned* column always worked and
>    editing the *other* one always 400'd, so the real rule was **"edit the
>    poisoned column first"**, not "Min before Max". #394 then removed the trap
>    entirely — the stored sibling is passed to the cross-field comparison only
>    when the validator accepts it in isolation, so **either column may now be
>    repaired first**. User-supplied values are still validated in full and a
>    numeric stored sibling behaves byte-identically.
> 3. **Site 5 is misattributed.** `GET /progression` renders fine — it runs only a
>    `DISTINCT exercise, routine` select. The real surface at
>    `utils/progression_plan.py:312` is **`POST /get_exercise_suggestions`**, and
>    it fires **only when `max_rep_range`** is the poisoned column, because that
>    is the column it reads. (An early probe that showed `/progression` 500ing was
>    a test-fixture artifact: `app.py:133` registers a `datetime` Jinja filter and
>    `tests/conftest.py` does not, so the template raises under the test client
>    only. Not a FINDING-1 symptom.)
> 4. **Site 6 returns 400, not 500.** Its message is the canonical validator
>    string, which names the *field* but never the routine or exercise — which is
>    exactly what correction 1 fixed.
> 5. **Site 7's reachability is overstated above.** On all three surfaces this
>    section claims the 4.0 "reaches", an **unfiltered** calculation raises first
>    and the request 500s before anything renders: `routes/weekly_summary.py:51`
>    before `:82`, `routes/session_summary.py:55` before `:92`, and
>    `utils/export_service.py:317` before `:362`. It renders only through a
>    hand-typed `?routine=` request, which the shipped UI never sends. **Site 7
>    stays unfixed and that remains correct** — correcting it means editing
>    `utils/weekly_summary.py:323`, the explicitly rejected option. This
>    correction is recorded because a later owner reading the un-annotated §4a
>    could otherwise authorize a **Large** `utils/weekly_summary.py` council
>    against a path the UI cannot reach.
>
> **Two residuals #394 states plainly and did not take.** The Excel diagnostic
> reaches the JSON body and `app.log` but never the user's screen —
> `static/js/modules/exports.js:88` discards the server message for a hardcoded
> toast, and `static/**` was out of scope. And the `ValueError` arm of
> `get_suggestions` is deliberately unenriched, because a non-numeric rep range
> raises `TypeError` and no poisoned shape lands there.
