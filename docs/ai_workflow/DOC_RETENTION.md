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
> Active workstream class below, and would contradict this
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

## Recorded dispositions

The [orphan assessment, corrections and final dispositions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d162a71e3e8f817485fd5b372e2a4b1bfd0a8b8f/docs/ai_workflow/DOC_RETENTION.md#L60-L105)
preserve the evidence for the retired files. The former date holds no longer apply.
Recheck references against the proposed diff, including shorthand such as
`_B` through `_G` for `CSS_PHASE4_WP4_3I_*`. Distinguish that family from
`CSS_PHASE4_WP4_4_*` and check which files tests actually read.

Keep both JSON baselines in place. [`_baseline()`](../../tests/test_css_wp4_4_a_baseline_contracts.py)
reads `docs/CSS_PHASE4_WP4_4_A_BASELINE.json`. The
[baseline emitter](../../scripts/css_audit/emit_baseline.py) cites
[`CSS_PHASE4_WP4_1_STYLELINT_BASELINE.json`](../CSS_PHASE4_WP4_1_STYLELINT_BASELINE.json)
as historical evidence. Its counters no longer feed a CI report or a test.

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
