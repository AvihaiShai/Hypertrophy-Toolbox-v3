# Documentation Retention

*Rules for keeping the docs surface useful without losing historical context.*

## Purpose

Keep active docs focused on current project truth. Archive completed plans when they stop helping daily work, retire them to Git history when nothing useful would be lost, and delete local/debug artifacts that should never become project memory.

> **`docs/product/**` is Always active and is not a feature workstream.** The product reference
> suite ([`../product/README.md`](../product/README.md)) describes the shipped application rather
> than a piece of work in flight, so it never becomes archivable when a feature closes.
>
> Do not run the Archive Criteria against it. The suite describes shipped behavior, not a closed
> workstream record. It deliberately carries no status, so the absence of a handover follow-up
> (criterion 3) is not evidence of staleness. Do not nominate it as an orphan candidate.
>
> No file inside it may be named `PLANNING.md` or `EXECUTION_LOG.md`; those names belong to the
> Active workstream class below and to the `/status` sweep, and would contradict this
> classification.

## Retention Classes

| Class | Examples | Rule |
|---|---|---|
| Always active | `CLAUDE.md`, `docs/MASTER_HANDOVER.md`, `docs/ai_workflow/**`, `docs/product/**`, `docs/DECISIONS.md`, `docs/CHANGELOG.md` | Keep in the active tree. Update when the workflow or durable project truth changes. |
| Active workstream | `docs/<feature>/PLANNING.md`, `docs/<feature>/EXECUTION_LOG.md`, feature research notes | Keep while the workstream is active, paused, or referenced from `docs/MASTER_HANDOVER.md`. |
| Archive | Completed feature plans, old audits, superseded implementation notes | Move to `docs/archive/<year>/<feature>/` after all archive criteria are met. |
| Retire | Completed or abandoned plans, and historical evidence, whose remaining useful information has a maintained home | Remove from the checkout; the record stays in Git history. Only through the Retirement Criteria and Procedure below, one reviewed batch at a time. |
| Delete | `debug/*`, `*.local.md`, generated scratch notes, local command output | Do not archive or retire. These are local-only or transient artifacts. |

## Archive Criteria

Archive a document only when all of these are true:

1. The feature, audit, or migration shipped or was explicitly abandoned.
2. The record is closed or shipped, a current replacement source exists and is named, and every inbound reference will be repaired in the same change.
3. No open follow-up in `docs/MASTER_HANDOVER.md` points at it.
4. The active docs index or feature folder has a better current source of truth.

Archiving remains available. Retirement below is an additional route, not a mandate to empty `docs/archive/`.

## Retirement Criteria

Owner decision 2026-11-11, revised 2026-12-05. A completed or abandoned plan may leave the checkout and remain in Git history instead of moving to `docs/archive/`.

**Keep in the checkout:**

- Current guidance and active runbooks.
- Files required by the app, tests, scripts or CI.
- Unresolved requirements, including records deferred behind a named trigger.

**Retire to Git history:** completed or abandoned plans whose remaining useful information has a maintained home.

**Historical evidence** may be retired when the current guide states the decision and each citation leads to the evidence it relies on. Use a full commit SHA from `main` for an exact file, or a PR or issue that contains the cited evidence. Give unresolved work a tracked home before retirement and repair references in the same PR.

**Approval.** This policy approves no particular deletion. Each retirement is a small batch of exact files, reviewed separately, that shows nothing currently useful disappears. "No test or script reads it" establishes only one part of that. It does not establish that decisions, evidence, deferred requirements or human-facing references are replaceable.

`docs/product/**` stays Always active and is never a retirement candidate.

## Recorded dispositions — orphan candidates (assessed 2026-08-04 at `db1bc5d`)

These were nominated as orphans by the v21/v22 audits. At that assessment, all failed
the former six-month criterion 2. The three date-held candidates below are now eligible
under the revised rule, subject to the remaining archive criteria and same-change reference
repairs. The old hold dates are retained as history; they no longer control eligibility.
Reference counts and source locations must be checked against the actual proposed diff.
The two records archived on 2026-10-25 were retired to Git history on 2026-12-05;
their assessment counts, edit dates and former hold dates remain historical.

Search for the **shorthand** form too. The [retired handover history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/master-handover/CURRENT_STATE_HISTORY.md) cites this family as
`` `_B`/`_C`/`_D`/`_E`/`_F`/`_G` `` after naming one file in full, so a grep for whole
filenames alone reports a false zero.

| Document | Genuine inbound refs | Last meaningful edit | Disposition |
|---|---:|---|---|
| [`CSS_PHASE4_WP4_3I_B_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_B_EVIDENCE.md) | 1 (at assessment) | 2026-07-22 | Retired 2026-12-05, after the handover entry moved to the archive. The Workout Plan cascade contract covers the dropdown ownership cleanup. |
| [`CSS_PHASE4_WP4_3I_C_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_C_EVIDENCE.md) | 1 (at assessment) | 2026-07-22 | Retired 2026-12-05. The Workout Plan cascade contract covers the page header and frame ownership cleanup. |
| [`CSS_PHASE4_WP4_3I_D_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_D_EVIDENCE.md) | 1 (at assessment) | 2026-07-23 | Retired 2026-12-05. The Workout Plan cascade contract covers the muscle-selector token fallbacks. |
| [`CSS_PHASE4_WP4_3I_E_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_E_EVIDENCE.md) | 1 (at assessment) | 2026-07-24 | Retired 2026-12-05. The Workout Plan cascade contract covers the dropdown popover token fallbacks. |
| [`CSS_PHASE4_WP4_3I_F_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/CSS_PHASE4_WP4_3I_F_EVIDENCE.md) | 1 (at assessment) | 2026-07-24 | Retired 2026-12-05. The Workout Plan cascade contract covers the table token fallbacks. |
| [`CSS_PHASE4_WP4_3I_G_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/CSS_PHASE4_WP4_3I_G_EVIDENCE.md) | 1 (at assessment) | 2026-07-24 | Retired 2026-12-05. The Workout Plan cascade contract covers the remaining dead token fallbacks. |
| [`archive/2026/css-wp4-3i-h/CSS_PHASE4_WP4_3I_H_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/css-wp4-3i-h/CSS_PHASE4_WP4_3I_H_EVIDENCE.md) | 0 | 2026-07-25 | Archived 2026-10-25, retired 2026-12-05. `CSS_OWNERSHIP_MAP.md` is the current source. Former hold: 2027-01-25. |
| [`archive/2026/fetch-wrapper/WP3_5_FETCH_INVENTORY.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/2026/fetch-wrapper/WP3_5_FETCH_INVENTORY.md) | 0 | 2026-07-12 | **Retired to Git history 2026-11-16** after full content and reference review; current sources: `static/js/modules/fetch-wrapper.js` and the `REFACTOR_PLAN.md` closeout. Former hold: 2027-01-12. |
| [`archive/CLEANUP_V2_DEAD_CODE_AUDIT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/archive/CLEANUP_V2_DEAD_CODE_AUDIT.md) | 1 | 2026-06-12 | Retired 2026-12-05. PRs #81 and #82 closed the remaining cleanup work. |
| [`archive/2026/profile-dumbbell-load-basis/DUMBBELL_LOAD_BASIS_FIX.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/profile-dumbbell-load-basis/DUMBBELL_LOAD_BASIS_FIX.md) | 0 genuine | 2026-06-04 | Archived 2026-10-25, retired 2026-12-05. Current sources: `user_profile/DESIGN.md` for the per-hand convention and `utils/_profile_estimator/core_math.py::_load_basis_factor` for cross-basis conversion. Former hold: 2026-12-04. Its only recorded hit was this candidate list, not an index link. |

> **Two corrections to the v22 candidate list.**
>
> 1. It recorded `CSS_PHASE4_WP4_3I_D/_E/_F` as carrying **6 inbound references each**
>    and `_B`/`_G`/`_H` as none. Re-derived: six of the seven carry exactly **one**
>    (the shorthand handover citation above); only `_H` is unreferenced.
> 2. The 5–7 reference counts it quoted belong to the similarly named
>    **`CSS_PHASE4_WP4_4_*`** family — one character apart in the filename. Check which
>    family you have before acting.
>
> **What is actually pytest-pinned, precisely.** The `WP4_4_*` **`.md`** files are only
> *mentioned* in test docstrings and one assertion message; no test reads them, so moving
> one does **not** red `Run Tests`. The real pins are the **JSON** siblings, which are
> `read_text()` by `_baseline()` in `tests/test_css_wp4_4_a_baseline_contracts.py`
> (`CSS_PHASE4_WP4_4_A_BASELINE.json`) and by
> `test_stylelint_is_pinned_measure_only_with_committed_baseline` in
> `tests/test_css_cascade_contracts.py`
> (`CSS_PHASE4_WP4_1_STYLELINT_BASELINE.json`). Those two must not move. Leftovers **N7**
> states this pin against the `.md` files; that phrasing is imprecise and is recorded here
> for the next audit revision rather than edited inside this packet.

## Archive Procedure

1. Create `docs/archive/<year>/<feature>/` if it does not already exist.
2. Move the stale document there with its filename preserved unless the old name is misleading.
3. Grep the **whole repo** for the filename, not just docs — `*.py`/`*.ts`/`*.json`/`.github/workflows/*.yml` can hardcode a doc path (e.g. a test asserting an audit doc exists, or a CI step reading a baseline file). A doc-only link sweep misses these and the move reds CI. Fix every code/workflow reference, or keep the file in place if a build/test depends on its path.
4. Update links in `docs/README.md`, `docs/ai_workflow/INDEX.md`, and any affected feature docs.
5. Check relative links inside each moved document, heading anchors, and every CSS or workflow contract that names its path. Validate these and the inbound-reference repairs against the actual diff, including unchanged prose that points at moved or removed sections.
6. Add a short changelog or handover note if the archived document was previously part of an active workstream.

## Retirement Procedure

1. Name the exact files in one small batch and, for each, the maintained home of its remaining useful information (a guide, ADR, test, PR, issue or source file).
2. Show in the batch review that no decision, evidence, deferred requirement or human-facing reference is lost. Record any file that fails this and keep or archive it instead.
3. Run the whole-repo grep from Archive Procedure step 3, including the shorthand forms of each name. Fix every code, workflow and docs reference, or keep the file in place.
4. Repair surviving references in the same change. Where the historical record remains relevant, link to its exact commit (a commit-pinned URL, or SHA and path) rather than leaving a dangling path.
5. Remove the files in that change, so Git history is the record, and record each removed path in `docs/CHANGELOG.md` with a link to the file at the last commit on `main` that contains it.

## Keep Active Procedure

When a document stays active after a milestone, trim it to what future work needs:

- Replace completed checklist noise with a short shipped summary.
- Move durable choices into `docs/DECISIONS.md` as an ADR when they affect future implementation.
- Keep command names, file paths, and current verification status concrete.
- Remove stale speculation once the source code, changelog, or tests carry the truth.

## Delete Procedure

Delete transient artifacts instead of archiving them:

- Files under `debug/`, which are gitignored session scratch.
- `*.local.md`, including `MASTER_HANDOVER.local.md`.
- Generated command output, screenshots, or test logs unless a committed doc explicitly needs a small excerpt.

Tracked plans and other committed records are not deleted under this procedure, even when duplicated; use the Retirement Procedure.
