# Master Handover — Current State history (archived)

**Status:** archived history, not current state.

**Replacement:** the dated *Current State* block in
[`docs/MASTER_HANDOVER.md`](../../../MASTER_HANDOVER.md#current-state) and the work queue it names.

This file holds the former body of that section, moved here on 2026-10-19, with each later
outgoing block added at the top. It runs from 2026-10-22 (the 14:10Z block at `b77cb742`)
back to 2026-06-07 and includes the *Known Windows visual reds* and *Known LINUX visual reds*
ledgers. Separately labelled unmerged drafts, including #531's 22:05Z draft, are also
retained separately in this file; they were never current on `main`.

**Links:** the text is unchanged apart from relative link targets repaired to resolve from this
folder, including targets for records archived after this history was moved.

**Historical wording:** the following describe the handover on the day each block was written, not
today:
- the words "LATEST", "current", "above", "below" and "at the top of this file";
- citations elsewhere of the form `MASTER_HANDOVER.md:NNNN`.

A constraint stated here is live only if the current block, or the record that owns it, still
carries it.

---

## Superseded main block - 2026-10-22T14:10Z at `b77cb742`

Moved by the 2026-11-13 refresh at `9338543a`. Body unchanged; relative link targets rebased to
this folder. The *Maintenance rule* and the two visual-red ledger stubs that closed the block
stay in the live handover and are not repeated here; the full ledgers are below.

> **2026-10-22T14:10Z — current state, measured against GitHub `main`
> `b77cb742f3af5222d9d80b608d497390c4b3e4f2` (#557).** PR, Actions, issue, branch-protection
> and repository-security readings were taken together at 13:50–14:10Z. This record grants no
> merge, settings or packet authority.

**Work queue and owner decisions:** [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md)
§0 is the single actionable queue (Q12, [`project_direction/AGREED_PLAN.md`](../../../project_direction/AGREED_PLAN.md)
§11). Its §0.2 holds every open owner decision and §0.4 every open obligation; this block does not
repeat them. Earlier Current State blocks are in
[`archive/2026/master-handover/CURRENT_STATE_HISTORY.md`](../../../archive/2026/master-handover/CURRENT_STATE_HISTORY.md);
the queue's earlier readings are in
[`archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md`](../../../archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md).
The maintenance rule for this block is the subsection headed *Maintenance rule*.

### Trunk, CI and live readings

| Reading | Value |
|---|---|
| GitHub `main` | `b77cb742` (#557). Push run `39783010460` succeeded (29 jobs; PR-only Dependency Review skipped) |
| Open PRs | None at 13:51Z. Re-read live state before acting |
| Branch protection | 12 exact contexts, each bound to GitHub Actions `app_id: 15368`; `strict: false`; `enforce_admins: false`. `JS Unit (Vitest)` is not a required context |
| Repository security | Secret scanning and push protection enabled on 2026-10-21 under S2's bounded owner authority ([`SETTINGS_ACTIVATION.md`](../../../ci_cd_expansion/SETTINGS_ACTIVATION.md)). CodeQL default setup is not configured. Dependabot security updates stay off under D-6; 0 open Dependabot alerts |
| Orphan workflow | `345538425` is `disabled_manually` (C5); its historical run `33274031928` is retained |
| Linux visual compare | No compare run since the two `main` dispatches after #548; both succeeded without writing a baseline but needed retries, which is not a pass (queue §0.2, H-LINUX-UNSYNC-01). Issue #537 closed at #548's merge |
| Weekly gates (Mondays 03:17 UTC) | Neither `deep-gate.yml` nor `deep-gate-visual.yml` has a scheduled run since the #533 split; their first scheduled slot is **2026-10-26**. Manual dispatches do not count toward the scheduled threshold |
| `release.yml` | Three `workflow_dispatch` runs, all successful; `push: tags` has never fired, and no GitHub Release exists |
| Pyright baseline | 0 / 0 / 0 with no headroom. A net-new diagnostic fails `Type Check`; the fix is the code, never the baseline |
| Test counts | [`test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md) is the single producer |

### Landed since the 2026-10-20 reading (`b86e9ad7`)

First-parent order. Merges #481–#538 are listed in the archived blocks.

| PR | Merge | What |
|---|---|---|
| #536, #535 | `3b21384c`, `a305e5a4` | Dependabot bumps: Hypothesis, Sass |
| #531 | `71c4cc6d` | Previous handover refresh, single queue, `AGREED_PLAN.md` publication (Q9) |
| #539 | `1f5ae0f0` | CI/CD B3: PR-only Dependency Review |
| #540 | `43f5df33` | CI/CD A2: Operation A Windows tests parallelized; Operation A itself is not complete |
| #544, #547 | `b4a2653c`, `aafba153` | JS-unit ledger rows 65–113; owner Q4 name and conditional D2 ruling |
| #541, #542, #543 | `c9c0d838`, `6dd7dc83`, `f3d72be4` | WS1 documentation slices: OPEN_WORK, `ACTIVE_DEVELOPMENT.md` and cross-model plan splits |
| #546 | `28484dda` | CI/CD B2 workflow-lint residuals closed: cache, cooldowns, lint scope |
| #548 | `c2020735` | Linux baselines synced with the #464 restyle (GATE1 option C, owner-approved PNGs); closed #537 |
| #545 | `d98f45d3` | WS3: application construction separated from runtime startup |
| #549 | `dee3c379` | CI/CD A3: functional E2E split across four runners |
| #551 | `a12b680f` | U1-FOLLOWUP-1: 24 Volume Splitter Vitest cases |
| #552 | `155181d6` | CI/CD G6: nine previously skipped cases enforced |
| #550 | `61da31cb` | JS-unit ledger rows 114–122; D2's recorded condition met |
| #554 | `73de866e` | Q4: JS job renamed `JS Unit (Vitest)`; not yet required |
| #556 | `c7782854` | WS4 slice 1: `POST /remove_exercise` database work moved to `utils/workout_plan_service.py`, behaviour unchanged |
| #555 | `10b31185` | S2 safeguards record and the prepared C1–C3 settings packet |
| #553 | `5361ad6f` | U1-FOLLOWUP-1 closeout; the obligation is discharged |
| #557 | `b77cb742` | CI/CD G7: each Playwright job summary reports its retries; completes the core sequence B3 → G7 |

### Holds in force

Constraints to know before acting. Decisions and obligations live in queue §0.2 and §0.4.

- **Worktree cleanup campaign (Operation A and later operations):** closed by owner decision on
  2026-11-10. `PREVENTION_COMPLETE` was not declared and is no longer pursued; the
  [`WORKTREE_CLEANUP_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md) §1.2 operation order no
  longer binds. The standing rule and the limits accepted at closure are in
  [`PARALLEL_WORKFLOW.md`](../../../ai_workflow/PARALLEL_WORKFLOW.md#completion-and-retained-worktrees):
  one checkout by default, and any additional worktree or clone needs explicit owner approval.
  The guard still denies worktree removal and branch or ref deletion, so retirement is an owner
  action. Retained refs are in [`worktree_cleanup/CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §20.
- **Sequencing.** Application-factory, service-extraction and dependency-group slices each still
  need their own gates, and WS5 implementation is eligible only after its manifest and
  applicable gates are approved (Q8(a) in
  [`AGREED_PLAN.md`](../../../project_direction/AGREED_PLAN.md) §11). Q8(a)'s boundary that each slice
  uses a standalone clone is superseded by the standing rule above.
- **Visual baselines:** regenerating Linux or Win32 baselines requires separate owner
  authorization; a red comparison is not a regeneration mandate; `--update-snapshots` is never
  the resolution of a red.
- **Owner-only actions:** every merge, approved by PR number and head SHA; repository settings;
  credentials, spending and release publication. Queue §0.2 lists the settings states and the
  dependency-PR rule.

### Dated items

- `braces` / #513: closed 2026-10-18 by #519. The 2026-11-14 waiver expiry no longer applies, and
  the deliberately skipped watcher bump stays skipped.
- Fatigue Stage-4 handoff: earliest archive review 2026-11-20 (queue §7).

### Standing constraints and parked work

- **Decisions:** ADR-003 through ADR-012 in [`DECISIONS.md`](../../../DECISIONS.md) are settled and remain
  in force.
- **CI:**
  - Required check names are fixed. Three required contexts carry a deliberately false
    "(non-required)" suffix: E2E Fatigue Context, E2E Erase Flow and JS Supply Chain.
  - A test-node change regenerates `docs/test_inventory/`.
  - Coverage is non-blocking.
- **Product:**
  - Effective sets are informational only.
  - Calculation paths add `product-risk-reviewer` ([`QUALITY_GATE.md`](../../../ai_workflow/QUALITY_GATE.md)).
- **Parked and closed work:** queue §5 and §6 list them, and queue §0.5 carries the open items of
  [`LEFTOVERS_BY_PRIORITY.md`](../../../LEFTOVERS_BY_PRIORITY.md). Reopening any of them takes a new owner
  decision. This includes:
  - P3 beyond `P3-a0`;
  - R4, which forbids unlinking `theme-dark.css`;
  - Fatigue (see the *Active Workstreams* fatigue row; calibration guardrails in
    [`ACTIVE_DEVELOPMENT.md`](../../../ACTIVE_DEVELOPMENT.md), cited by `scripts/fatigue_stage4_observer.py`);
  - the app.py review.
- **Accessibility:** owner-deferred exceptions live in
  [`testing_phase2/A11Y_EXCEPTIONS.md`](../../../testing_phase2/A11Y_EXCEPTIONS.md), which tests read.

### Preserved obligations in feature folders

- [`agent_roles/`](../../../agent_roles/PLANNING.md): Phase 6 is conditional.
- [`ki005_controls_persistence/`](../../../ki005_controls_persistence/PLANNING.md): Stage 4 restoration held.
- [`testing_d4_invariants/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_d4_invariants/PLANNING.md): Packet C is deferred.
- [`finding1_residual/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md): residual behavior needs a current reference.
- [`backup_confirmation_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/backup_confirmation_continuity/PLANNING.md): residual-risk reconciliation.
- [`release_pipeline/`](../../../release_pipeline/PLANNING.md): R3, deep-gate entry conditions.
- [`deep_gate_linux_visual_failure_20260831/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md): option C landed as #548; scheduled-compare evidence is pending (queue §0.2).
- [`visual_determinism/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md): the ADR-011 residual.
- [`service_extraction/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c2aeec449541a72bbcc1feef4538576d87f38da8/docs/service_extraction/PLANNING.md): WS4 handlers after slice 1, each with its own gates.
- [`worktree_cleanup/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md): Operation A ([`CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19–§20).
- [`ci_cd_expansion/`](../../../ci_cd_expansion/PLANNING.md): post-split scheduled qualification; settings C1b/C1c, C2, C3 and C4; B4, D1 and F1/F3 unstarted.

The full list is [`README.md`](../../../README.md) *Feature folders → Active*.

### Next safe step

Nothing starts automatically; each item keeps its own authority and gates, and queue §0.2–§0.4
holds the detail.

- **2026-10-26:** read the scheduled suite and visual runs separately and record them through
  [`ci_cd_expansion/PLANNING.md`](../../../ci_cd_expansion/PLANNING.md) §§16.9–16.10. A manual dispatch
  cannot substitute.
- **WS5** is next in line for the `ci.yml` slot (queue §0.3); it still needs its own approval
  and gates.
- **Settings:** C1b/C1c, C2, C3 and C4 await the owner
  ([`SETTINGS_ACTIVATION.md`](../../../ci_cd_expansion/SETTINGS_ACTIVATION.md); queue §0.2).
- **Ledger:** §13.0 rows are owed for every merge after row 122 (queue §0.4).

## Superseded main block — 2026-10-20T15:05Z at `b86e9ad7`

Moved by the 2026-10-22 refresh at `b77cb742`. Body unchanged; relative link targets rebased to
this folder. The two visual-red ledger stubs that closed the block stay in the live handover and
are not repeated here; the full ledgers are below.

> **2026-10-20T15:05Z — current state, measured against GitHub `main` `b86e9ad7`
> (#538); the merge receipt and local commit object are verified.** Readings below
> were taken 15:03–15:05Z. B2, E1+D3 and the necessary D3 trigger repair are merged;
> #531 carries this closeout. The superseded unmerged #531 draft and earlier blocks
> are retained in
> [`archive/2026/master-handover/CURRENT_STATE_HISTORY.md`](../../../archive/2026/master-handover/CURRENT_STATE_HISTORY.md).
> The maintenance rule for this block is the subsection headed *Maintenance rule*.

**Work queue and owner decisions:** [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md)
§0 is the single actionable queue (Q12, [`project_direction/AGREED_PLAN.md`](../../../project_direction/AGREED_PLAN.md)
§11). Its §0.2 holds every open owner decision and §0.4 every open obligation; this block does not
repeat them. The queue's §§1–4, 8 and 10–26 are earlier readings, moved on 2026-10-20 to
[`archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md`](../../../archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md).

### Trunk, CI and live readings

| Reading | Value |
|---|---|
| GitHub `main` | `b86e9ad7` (#538); main push `39444332091` running at this reading. B2 and E1+D3 main pushes succeeded, each 26/26; CI PLANNING §§15.6, 16.9–16.10 |
| Open PRs | Three at the reading: #531 carries this closeout; #535/#536 are new Dependabot PRs outside the named delegation. Re-read live state before acting |
| Live split checks | Suite 6/6; Linux compare 65 failed / 18 passed, no baseline write. Watch closed suite #534; visual #537 remains open. Completion-to-issue observations: visual 24 s, corrected suite 27 s; CI PLANNING §§16.9–16.10 |
| Dependabot alerts | 0 at 15:05Z |
| Branch protection | Re-read this session: 12 required contexts; `strict: false`; `JS Unit (Vitest, non-required)` absent. A1 kept the required name `Run Tests`, now a fan-in job |
| Weekly gates (Mondays 03:17 UTC) | Pre-split: 8 scheduled failures through 2026-10-19; only the visual job failed in the latest two. After #533, read `deep-gate.yml` and `deep-gate-visual.yml` separately at job and compare-step level. First post-split scheduled slot, 2026-10-26, is pending for both |
| `release.yml` | Two `workflow_dispatch` runs only; `push: tags` has never fired, and no GitHub Release exists |
| Pyright baseline | 0 / 0 / 0 with no headroom. A net-new diagnostic fails `Type Check`; the fix is the code, never the baseline |
| Test counts | [`test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md) is the single producer |

### Landed since the 09:13Z reading (`e486e3b5`)

Merges #481–#520 are listed in the archived 09:13Z block. Queue §0.6 lists the closures that
contradict older queue sections.

| PR | What |
|---|---|
| #522, #523, #525 | Dependabot version bumps |
| #524 | Button accessible names aligned for the axe 4.14 upgrade |
| #526, #527, #528 | Handover condensed (WS1b); owner approvals distinguished from reviewer passes (WS2(b)); five closed records archived |
| #529 | CI/CD E3: bounded bisect of H-LINUX-UNSYNC-01 ([`GATE2.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE2.md)) |
| #530 | CI/CD A1: guard-hook tests split out behind a fail-closed `Run Tests` fan-in |
| #532 | CI/CD B2: workflow lint; first main-push lint job and both linters succeeded (CI PLANNING §15.6) |
| #533 | CI/CD E1+D3: separate Linux visual workflow and deterministic watchdog; rebased-head CI 26/26 before merge (CI PLANNING §16.9) |
| #538 | D3 literal workflow-name filter repaired after live qualification exposed the unescaped plus; full pytest 5,569 passed / 2 skipped, PR CI 26/26, corrected automatic delivery and recovery verified |

### Holds in force

Constraints to know before acting. Decisions and obligations live in queue §0.2 and §0.4.

- **Operation A:** `PREVENTION_COMPLETE` is not declared, and there is no standing teardown
  authority. The owner-only remainder is
  [`worktree_cleanup/CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19.6; retained refs are in §20.
- **Sequencing.**
  - The [`WORKTREE_CLEANUP_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md) §1.2 order still binds
    Operations B–E: prevention, then open-development closeout, then separately approved cleanup.
  - Under the owner's 2026-10-19 delegation (Q8(a) in
    [`AGREED_PLAN.md`](../../../project_direction/AGREED_PLAN.md) §11; not a Gate 0 or Gate 1 signature),
    isolated application-factory, service-extraction and dependency-group work does not wait for
    `PREVENTION_COMPLETE`; each still needs its own gates. WS4 implementation follows WS3; WS5
    implementation is eligible only after its manifest and applicable gates are approved; §11's
    Q8(a) boundaries apply (a standalone clone with independent Git storage and private
    environments, and a check of live freezes and blocked-recovery states before work).
- **Visual baselines:** regenerating Linux or Win32 baselines requires separate owner
  authorization; a red comparison is not a regeneration mandate; `--update-snapshots` is never
  the resolution of a red.
- **Owner-only actions:** merges outside the named #531–#533 closeout and necessary D3
  repair #538; repository settings, C4 promotion, credentials, spending and release publication.
  Each dependency PR still needs its own merge authority; Dependabot security updates remain
  off under D-6, so alerts need human-opened PRs.

### Dated items

- `braces` / #513: closed 2026-10-18 by #519. The 2026-11-14 waiver expiry no longer applies, and
  the deliberately skipped watcher bump stays skipped.
- Fatigue Stage-4 handoff: earliest archive review 2026-11-20 (queue §7).

### Standing constraints and parked work

- **Decisions:** ADR-003 through ADR-012 in [`DECISIONS.md`](../../../DECISIONS.md) are settled and remain
  in force.
- **CI:**
  - Required check names are fixed. Three required contexts carry a deliberately false
    "(non-required)" suffix: E2E Fatigue Context, E2E Erase Flow and JS Supply Chain.
  - A test-node change regenerates `docs/test_inventory/`.
  - Coverage is non-blocking.
- **Product:**
  - Effective sets are informational only.
  - Calculation paths add `product-risk-reviewer` ([`QUALITY_GATE.md`](../../../ai_workflow/QUALITY_GATE.md)).
- **Parked and closed work:** queue §5 and §6 list them, and queue §0.5 carries the open items of
  [`LEFTOVERS_BY_PRIORITY.md`](../../../LEFTOVERS_BY_PRIORITY.md). Reopening any of them takes a new owner
  decision. This includes:
  - P3 beyond `P3-a0`;
  - R4, which forbids unlinking `theme-dark.css`;
  - Fatigue (see the *Active Workstreams* fatigue row; calibration guardrails in
    [`ACTIVE_DEVELOPMENT.md`](../../../ACTIVE_DEVELOPMENT.md), cited by `scripts/fatigue_stage4_observer.py`);
  - the app.py review.
- **Accessibility:** owner-deferred exceptions live in
  [`testing_phase2/A11Y_EXCEPTIONS.md`](../../../testing_phase2/A11Y_EXCEPTIONS.md), which tests read.

### Preserved obligations in feature folders

- [`agent_roles/`](../../../agent_roles/PLANNING.md): Phase 6 is conditional.
- [`ki005_controls_persistence/`](../../../ki005_controls_persistence/PLANNING.md): Stage 4 restoration held.
- [`testing_d4_invariants/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_d4_invariants/PLANNING.md): Packet C is deferred.
- [`finding1_residual/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md): residual behavior needs a current reference.
- [`backup_confirmation_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/backup_confirmation_continuity/PLANNING.md): residual-risk reconciliation.
- [`release_pipeline/`](../../../release_pipeline/PLANNING.md): R3, deep-gate entry conditions.
- [`deep_gate_linux_visual_failure_20260831/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md): option C (Linux baseline sync) taken after [`GATE2.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE2.md); a compare run on `main` remains.
- [`visual_determinism/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md): the ADR-011 residual.
- [`volume_failure_feedback/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/volume_failure_feedback/PLANNING.md): U1-FOLLOWUP-1.
- [`toast_action_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md): U1-FOLLOWUP-1's amended condition.
- [`worktree_cleanup/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md): Operation A ([`CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19–§20).
- [`ci_cd_expansion/`](../../../ci_cd_expansion/PLANNING.md): Post-split scheduled qualification; later packets remain unstarted.

The full list is [`README.md`](../../../README.md) *Feature folders → Active*.

### Next safe step

The named merge closeout completes when #531 lands after its fresh CI. The next evidence
is the 2026-10-26 scheduled slot, read independently for the suite and visual workflow;
record it through [`ci_cd_expansion/PLANNING.md`](../../../ci_cd_expansion/PLANNING.md) §§16.9–16.10.
`run_visual` removal is accepted and zizmor stays online while non-required (§16.8).
A green suite or a manual dispatch cannot satisfy the scheduled visual threshold.
Issue #537 closes on the first `main` compare run after the Linux baseline sync merges.
Nothing else starts automatically; B3, C4/settings and later packets keep their own authority
and gates.

### Maintenance rule

- Replace this block in place and move the outgoing block to the archive file; never prepend a
  new block.
- `docs/MASTER_HANDOVER.md` is a never-claimed shared path, so coordinate each edit
  ([`WORKSTREAM_OWNERSHIP.md`](../../../ai_workflow/WORKSTREAM_OWNERSHIP.md) rule 4).
- Status and next steps come from this block. The *Next safe step* above is the current one. The
  *Open Decisions*, *Blockers* and *Next Safe Step* sections after this block are historical.
  *Active Workstreams* rows keep their own dates.
- In those retained sections, a reference to an old Current State block or entry ("at the top
  of this file", "this file's 2026-08-29 Current State block", "the top of `## Current State`"
  and similar) now means the archive file. "The block above" or "the block below" inside one of
  those sections still means the neighbouring block there, and references to the two ledger
  headings at the end of this block still resolve here.

---

## Superseded unmerged #531 draft — 2026-10-19T22:05Z

Retained from reviewed head `20264e1b`. This draft was superseded before #531
merged and was never the current-state block on `main`. Its readings remain
the evidence of that instant. Relative links are repaired for this location.

> **2026-10-19T22:05Z — current state, measured against `origin/main` `f3adacf1` (#530, the
> head), after `git fetch origin`.** This block replaces the 09:13–09:18Z block of the same date
> (at `e486e3b5`); it and the blocks of 2026-06-07 → 2026-09-08 are preserved in
> [`archive/2026/master-handover/CURRENT_STATE_HISTORY.md`](CURRENT_STATE_HISTORY.md).
> The maintenance rule for this block is the subsection headed *Maintenance rule*.

**Work queue and owner decisions:** [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md)
§0 is the single actionable queue (Q12, [`project_direction/AGREED_PLAN.md`](../../../project_direction/AGREED_PLAN.md)
§11). Its §0.2 holds every open owner decision and §0.4 every open obligation; this block does not
repeat them. The queue's §4, §8, §15 and §§11–26 remain earlier readings.

### Trunk, CI and live readings

| Reading | Value |
|---|---|
| `origin/main` | `f3adacf1` (#530); its `main` CI run `39308234107` succeeded |
| Open PRs | Zero at 22:05Z. This is a reading at one instant; run `gh pr list --state open` |
| Open issues / Dependabot alerts | 0 / 0 |
| Branch protection | 12 required contexts; `strict: false`; `JS Unit (Vitest, non-required)` absent. A1 kept the required name `Run Tests`, now a fan-in job |
| Scheduled deep gate (Mondays 03:17 UTC) | **8 consecutive scheduled failures**, 2026-08-31 → last run 2026-10-19; next slot 2026-10-26. In the two latest runs, only `Visual regression (Linux baselines)` failed. Read every run at job level, with `visual-linux` confirmed executed; never read the overall green |
| `release.yml` | Two `workflow_dispatch` runs only; `push: tags` has never fired, and no GitHub Release exists |
| Pyright baseline | 0 / 0 / 0 with no headroom. A net-new diagnostic fails `Type Check`; the fix is the code, never the baseline |
| Test counts | [`test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md) is the single producer |

### Landed since the 09:13Z reading (`e486e3b5`)

Merges #481–#520 are listed in the archived 09:13Z block. Queue §0.6 lists the closures that
contradict older queue sections.

| PR | What |
|---|---|
| #522, #523, #525 | Dependabot version bumps |
| #524 | Button accessible names aligned for the axe 4.14 upgrade |
| #526, #527, #528 | Handover condensed (WS1b); owner approvals distinguished from reviewer passes (WS2(b)); five closed records archived |
| #529 | CI/CD E3: bounded bisect of H-LINUX-UNSYNC-01 ([`GATE2.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE2.md)) |
| #530 | CI/CD A1: guard-hook tests split out behind a fail-closed `Run Tests` fan-in |

### Holds in force

Constraints to know before acting. Decisions and obligations live in queue §0.2 and §0.4.

- **Operation A:** `PREVENTION_COMPLETE` is not declared, and there is no standing teardown
  authority. The owner-only remainder is
  [`worktree_cleanup/CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19.6; retained refs are in §20.
- **Sequencing.**
  - The [`WORKTREE_CLEANUP_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md) §1.2 order still binds
    Operations B–E: prevention, then open-development closeout, then separately approved cleanup.
  - Under the owner's 2026-10-19 delegation (Q8(a) in
    [`AGREED_PLAN.md`](../../../project_direction/AGREED_PLAN.md) §11; not a Gate 0 or Gate 1 signature),
    isolated application-factory, service-extraction and dependency-group work does not wait for
    `PREVENTION_COMPLETE`; each still needs its own gates. WS4 implementation follows WS3; WS5
    implementation is eligible only after its manifest and applicable gates are approved; §11's
    Q8(a) boundaries apply (a standalone clone with independent Git storage and private
    environments, and a check of live freezes and blocked-recovery states before work).
- **Visual baselines:** regenerating Linux or Win32 baselines requires separate owner
  authorization; a red comparison is not a regeneration mandate; `--update-snapshots` is never
  the resolution of a red.
- **Owner-only actions:** merges (including each dependency PR; Dependabot security updates are off
  under D-6, so alerts need human-opened PRs), repository settings, C4 promotion, credentials,
  spending and release publication.

### Dated items

- `braces` / #513: closed 2026-10-18 by #519. The 2026-11-14 waiver expiry no longer applies, and
  the deliberately skipped watcher bump stays skipped.
- Fatigue Stage-4 handoff: earliest archive review 2026-11-20 (queue §7).

### Standing constraints and parked work

- **Decisions:** ADR-003 through ADR-012 in [`DECISIONS.md`](../../../DECISIONS.md) are settled and remain
  in force.
- **CI:**
  - Required check names are fixed. Three required contexts carry a deliberately false
    "(non-required)" suffix: E2E Fatigue Context, E2E Erase Flow and JS Supply Chain.
  - A test-node change regenerates `docs/test_inventory/`.
  - Coverage is non-blocking.
- **Product:**
  - Effective sets are informational only.
  - Calculation paths add `product-risk-reviewer` ([`QUALITY_GATE.md`](../../../ai_workflow/QUALITY_GATE.md)).
- **Parked and closed work:** queue §5 and §6 list them, and queue §0.5 carries the open items of
  [`LEFTOVERS_BY_PRIORITY.md`](../../../LEFTOVERS_BY_PRIORITY.md). Reopening any of them takes a new owner
  decision. This includes:
  - P3 beyond `P3-a0`;
  - R4, which forbids unlinking `theme-dark.css`;
  - Fatigue (see the *Active Workstreams* fatigue row; calibration guardrails in
    [`ACTIVE_DEVELOPMENT.md`](../../../ACTIVE_DEVELOPMENT.md), cited by `scripts/fatigue_stage4_observer.py`);
  - the app.py review.
- **Accessibility:** owner-deferred exceptions live in
  [`testing_phase2/A11Y_EXCEPTIONS.md`](../../../testing_phase2/A11Y_EXCEPTIONS.md), which tests read.

### Preserved obligations in feature folders

- [`agent_roles/`](../../../agent_roles/PLANNING.md): Phase 6 is conditional.
- [`ki005_controls_persistence/`](../../../ki005_controls_persistence/PLANNING.md): Stage 4 restoration held.
- [`testing_d4_invariants/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_d4_invariants/PLANNING.md): Packet C is deferred.
- [`finding1_residual/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md): residual behavior needs a current reference.
- [`backup_confirmation_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/backup_confirmation_continuity/PLANNING.md): residual-risk reconciliation.
- [`release_pipeline/`](../../../release_pipeline/PLANNING.md): R3, deep-gate entry conditions.
- [`deep_gate_linux_visual_failure_20260831/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md): options B–D after [`GATE2.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE2.md).
- [`visual_determinism/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md): the ADR-011 residual.
- [`volume_failure_feedback/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/volume_failure_feedback/PLANNING.md): U1-FOLLOWUP-1.
- [`toast_action_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md): U1-FOLLOWUP-1's amended condition.
- [`worktree_cleanup/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md): Operation A ([`CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19–§20).
- [`ci_cd_expansion/`](../../../ci_cd_expansion/PLANNING.md): packets after A1.

The full list is [`README.md`](../../../README.md) *Feature folders → Active*.

### Next safe step

In flight, with no PR at this reading: CI/CD B2, then E1 + D3 stacked on B2's branch (B2 edits
every `deep-gate.yml` checkout and adds the lint that gates the new workflows); one `ci.yml` PR is
in flight at a time. Their authority is the owner's instruction of 2026-10-20 (local; UTC
2026-10-19), which the B2 PR (unmerged) adds to [`ci_cd_expansion/PLANNING.md`](../../../ci_cd_expansion/PLANNING.md)
§7 and §15; it is not on `main` at `f3adacf1`. Nothing else starts automatically. Agents may run
`/status`, triage Dependabot PRs, and do read-only design work. Other work waits on an owner
decision in queue §0.2, or on its own Gate 0/1 sign-off.

### Maintenance rule

- Replace this block in place and move the outgoing block to the archive file; never prepend a
  new block.
- `docs/MASTER_HANDOVER.md` is a never-claimed shared path, so coordinate each edit
  ([`WORKSTREAM_OWNERSHIP.md`](../../../ai_workflow/WORKSTREAM_OWNERSHIP.md) rule 4).
- Status and next steps come from this block. The *Next safe step* above is the current one. The
  *Open Decisions*, *Blockers* and *Next Safe Step* sections after this block are historical.
  *Active Workstreams* rows keep their own dates.
- In those retained sections, a reference to an old Current State block or entry ("at the top
  of this file", "this file's 2026-08-29 Current State block", "the top of `## Current State`"
  and similar) now means the archive file. "The block above" or "the block below" inside one of
  those sections still means the neighbouring block there, and references to the two ledger
  headings at the end of this block still resolve here.

---

> **2026-10-19 — current state, measured against `origin/main` `e486e3b5` (#520, the head; #521
> merged just before it).** Readings were taken 2026-10-19 between 09:13Z and 09:18Z. This block
> replaces the dated status blocks of 2026-06-07 → 2026-09-08, which are preserved in
> [`archive/2026/master-handover/CURRENT_STATE_HISTORY.md`](../../../archive/2026/master-handover/CURRENT_STATE_HISTORY.md).
> Until the queue below is reconciled past 2026-09-02, this block is the authoritative statement
> of state since that date. Linked records hold the detail.

**Work queue (owner chose it on 2026-10-19):** [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md) — decision queue §15.4, parked §5, closed §6.

That queue was last reconciled on 2026-09-02 at `5d3bc95` (§26). The main merges since then are
listed below and have not yet been folded into it.

**Maintenance rule.**
- Replace this block in place and move the outgoing block to the archive file; never prepend a
  new block.
- `docs/MASTER_HANDOVER.md` is a never-claimed shared path, so coordinate each edit
  ([`WORKSTREAM_OWNERSHIP.md`](../../../ai_workflow/WORKSTREAM_OWNERSHIP.md) rule 4).
- Status and next steps come from this block. The *Next safe step* below is the current one. The
  *Open Decisions*, *Blockers* and *Next Safe Step* sections after this block are historical.
  *Active Workstreams* rows keep their own dates.
- In those retained sections, a reference to an old Current State block or entry ("at the top
  of this file", "this file's 2026-08-29 Current State block", "the top of `## Current State`"
  and similar) now means the archive file. "The block above" or "the block below" inside one of
  those sections still means the neighbouring block there, and references to the two ledger
  headings at the end of this block still resolve here.

### Trunk, CI and live readings

| Reading | Value |
|---|---|
| `origin/main` | `e486e3b5`; its `main` CI run was green |
| Open PRs | At 09:13Z, four, all Dependabot version bumps. This is a reading at one instant; run `gh pr list --state open` |
| Open issues / Dependabot alerts | 0 / 0 |
| Branch protection | 12 required contexts; `strict: false`; `JS Unit (Vitest, non-required)` absent |
| Scheduled deep gate (Mondays 03:17 UTC) | **Red for 8 consecutive runs**, 2026-08-31 → 2026-10-19. In the two latest runs, only `Visual regression (Linux baselines)` failed. Read every run at job level, with `visual-linux` confirmed executed; never read the overall green |
| `release.yml` | Dispatch runs only; `push: tags` has never fired |
| Pyright baseline | 0 / 0 / 0 with no headroom. A net-new diagnostic fails `Type Check`; the fix is the code, never the baseline |
| Test counts | [`test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md) is the single producer |

### Landed since the queue's last cutoff (`5d3bc95`, 2026-09-02)

| Date | PR | What |
|---|---|---|
| 09-02 | #481 | H-LINUX-UNSYNC-01 Gate 1 closeout ([`GATE1.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md)) |
| 09-03 | #482, #483 | Optional-audit revalidation and `fast-uri`; guard blocks MSYS path-conversion overrides |
| 09-06 → 09-08 | #484, #485, #490 | Operation A prevention and lifecycle controls; auto-mode confirmation denial; retention protections kept in auto mode |
| 09-16 | #491, #494 | `Run Tests` timeout raised 20 → 35 min, plus colord/js-yaml; guard denies agent `git rm` |
| 10-17 | #509 | Werkzeug, undici and source-map-js fixed; temporary `braces` allowlist entry (since retired) |
| 10-17 | #508, #510, #511 | Guard registration contract closes 15 fail-open charter shapes; guard argument, field-scan and `agent_id` tightening (source only); Vitest inventory collector pinned |
| 10-17 | #516, #517 | `braces` ruling and renewal proposal ([`NPM_AUDIT_SEVERITY_POLICY_DECISION.md`](../../../NPM_AUDIT_SEVERITY_POLICY_DECISION.md) §6.2–§6.3) |
| 10-18 | #514, #515 | Feature navigation repaired ([`README.md`](../../../README.md) *Feature folders*); retention age gate replaced by replacement and reference checks |
| 10-18 | 8 PRs, #487–#518 | Dependabot version bumps |
| 10-18 | #507 | Worktree-cleanup closeout record ([`worktree_cleanup/CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md)) |
| 10-18 | #519 | `braces` remediated by an exact-fork override; waiver retired; allowlist empty; issue #513 closed ([`BRACES_REMEDIATION.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/BRACES_REMEDIATION.md)) |
| 10-19 | #521 | CI/CD B1: actions pinned to full SHAs, workflow permissions narrowed ([`ci_cd_expansion/PLANNING.md`](../../../ci_cd_expansion/PLANNING.md)) |
| 10-19 | #520 | WS1a: two closed records archived |

### Holds in force

- **Operation A: `PREVENTION_COMPLETE` is not declared.**
  - Merged source: #484, #485, #490, #494, #508 and #510.
  - #510 excluded deployment; installation and acceptance are owner-only
    ([CLOSEOUT §19.5–§19.6](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md)).
  - The owner-only remainder is listed in [`CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19.6:
    - a fresh preflight and guard-contract session;
    - a *natural* 07:00 `OperationA-WorktreeAudit` firing, or a ruling on `StartWhenAvailable`;
    - a review of the 21 non-zero audit exits;
    - disposition of the ~89 `ORPHANED_ANNOTATION` rows and the drive baseline (until then,
      worktree creation fails closed);
    - guard runtime qualification;
    - the G07 and C02 decisions;
    - whether to sync the main checkout.
- **No standing teardown authority.**
  - The 2026-10-16/17 directives were scoped to named targets and are spent
    ([`CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §15–§18, §20).
  - Still parked: Operation E and main reconciliation, `worktree_cleanup_amendment/`, and
    Operations F/G.
  - Still retained: the branches, stashes and `refs/closeout/…` pins listed in §20.
  - The two `docs/worktree_cleanup/PLANNING.md` lineages are unreconciled, and the local copy is
    not to be staged.
  - Reviewer findings M3, M4 and L1 have unknown dispositions. Items waived in §11 are not passes.
- **Sequencing.**
  - The [`WORKTREE_CLEANUP_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md) §1.2 order still binds
    Operations B–E: prevention, then open-development closeout, then separately approved cleanup.
  - Under the owner's 2026-10-19 delegation (not a Gate 0 or Gate 1 signature), isolated
    application-factory, service-extraction and dependency-group work does not wait for
    `PREVENTION_COMPLETE`; each still needs its own gates.
- **Visual baselines.**
  - Regenerating Linux or Win32 baselines requires separate owner authorization.
  - A red comparison is not a regeneration mandate.
  - `--update-snapshots` is never the resolution of a red.

### Owner decisions open

1. **R2.3 — Q4/D2** (make `JS Unit` required): unsigned. The strict mark `2026-09-10T23:18:21Z`
   has passed; that is a precondition, not a signature. The ledger ends at row 64, and later runs
   are unrecorded; see [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0.
2. **R2.4** (`visual-linux` in the release gate): unsigned. ADR-007's three-consecutive-green
   threshold is unmet.
3. **R3:** the tag trigger is unproved. Only a real version tag that the owner names can prove it.
4. **H-LINUX-UNSYNC-01** (options A–D, queue §26.5): CI/CD Gate 0 (CI-D1) approved the requirement
   for bounded compare-only bisect A of `31659a59..b36ea9e`. Running it (packet E3) needs a named
   diagnostic extension and execution authority. Fixes, broader matrices and baseline changes are
   unauthorized.
5. **CI/CD expansion** ([`ci_cd_expansion/PLANNING.md`](../../../ci_cd_expansion/PLANNING.md)): core
   Plan v2 approved at Gate 1. B1 was the only authorized packet and is merged. Every other packet
   needs its own execution authority, and repository settings are owner-run.
6. **U1-FOLLOWUP-1** is open and required, but unplanned. Its condition is to be re-read against
   [`toast_action_continuity/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md) §4.3
   ([`volume_failure_feedback/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/volume_failure_feedback/PLANNING.md) §v2.14).
7. **Dependency PRs (Track D1):** triage is open to agents; landing one needs explicit owner
   authorization. Dependabot security updates are off (D-6), so alerts need human-opened PRs.

### Dated items

- `braces` / #513: closed 2026-10-18 by #519. The 2026-11-14 waiver expiry no longer applies, and
  the deliberately skipped watcher bump stays skipped.
- Fatigue Stage-4 handoff: earliest archive review 2026-11-20 (queue §7).

### Standing constraints and parked work

- **Decisions:** ADR-003 through ADR-012 in [`DECISIONS.md`](../../../DECISIONS.md) are settled and remain
  in force.
- **CI:**
  - Required check names are fixed. Three required contexts carry a deliberately false
    "(non-required)" suffix: E2E Fatigue Context, E2E Erase Flow and JS Supply Chain.
  - A test-node change regenerates `docs/test_inventory/`.
  - Coverage is non-blocking.
- **Product:**
  - Effective sets are informational only.
  - Calculation paths add `product-risk-reviewer` ([`QUALITY_GATE.md`](../../../ai_workflow/QUALITY_GATE.md)).
- **Parked and closed work:** queue §5 and §6 list them. Reopening any of them takes a new owner
  decision. This includes:
  - P3 beyond `P3-a0`;
  - R4, which forbids unlinking `theme-dark.css`;
  - Fatigue (see the *Active Workstreams* fatigue row; calibration guardrails in
    [`ACTIVE_DEVELOPMENT.md`](../../../ACTIVE_DEVELOPMENT.md), cited by `scripts/fatigue_stage4_observer.py`);
  - the app.py review.
- **Accessibility:** owner-deferred exceptions live in
  [`testing_phase2/A11Y_EXCEPTIONS.md`](../../../testing_phase2/A11Y_EXCEPTIONS.md), which tests read.

### Preserved obligations in feature folders

- [`agent_roles/`](../../../agent_roles/PLANNING.md): Phase 6 is conditional.
- [`ki005_controls_persistence/`](../../../ki005_controls_persistence/PLANNING.md): Stage 4 restoration held.
- [`testing_d4_invariants/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_d4_invariants/PLANNING.md): Packet C is deferred.
- [`finding1_residual/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md): residual behavior needs a current reference.
- [`backup_confirmation_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/backup_confirmation_continuity/PLANNING.md): residual-risk reconciliation.
- [`release_pipeline/`](../../../release_pipeline/PLANNING.md): R3, deep-gate entry conditions.
- [`deep_gate_linux_visual_failure_20260831/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md): decision 4.
- [`visual_determinism/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md): the ADR-011 residual.
- [`volume_failure_feedback/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/volume_failure_feedback/PLANNING.md): U1-FOLLOWUP-1.
- [`toast_action_continuity/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md): U1-FOLLOWUP-1's amended condition.
- [`worktree_cleanup/`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md): Operation A ([`CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19–§20).
- [`ci_cd_expansion/`](../../../ci_cd_expansion/PLANNING.md): packets after B1.

The full list is [`README.md`](../../../README.md) *Feature folders → Active*.

### Next safe step

No engineering packet is in flight, and none starts automatically. Agents may run `/status`,
triage Dependabot PRs, and do read-only design work. Other work waits on an owner decision listed
above, or on its own Gate 0/1 sign-off.

> **2026-09-08 — OPERATION A SOURCE INTEGRATION READY FOR OWNER REVIEW; NOT DEPLOYED.**
> The owner-authorized standalone clone combines the installed rev-4 retention
> protections with #485's conservative auto-mode confirmation denial. Final staged
> source/test diff is `3d6b7add…`; raw guard is `92fcb656…` with its Git LF-normalized
> byte bridge recorded. Fresh isolated validation passed: **1,506 guard/workflow
> tests**, **252 standalone cases**, **12 final-source encoding/parser checks**,
> Pyright **249 files / zero diagnostics**, Flake8 and inventory `--check`.
> Comment/docstring-only final edits have explicit executable-equivalence evidence;
> unchanged lifecycle/snapshot/preflight evidence retains its historical scope.
> Source/tests are staged locally; no new commit, publication, merge or deployment
> occurred. #484/#485 and their saved CI remain completed historical packets.
>
> The [planning continuation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md) records actual review
> provenance, findings and owner decisions. The
> [exact review/deployment proposal](../../../../artifacts/operation-a-source-integration-20260908/REVIEW_AND_DEPLOYMENT_PROPOSAL.md)
> binds all **93** external target preimages; any drift stops the entire proposed
> rollout before any replacement. Publication and exact deployment require separate
> owner approval. The [current Gate A matrix](../../../../artifacts/operation-a-source-integration-20260908/EVIDENCE_MATRIX_5_4_CURRENT.md)
> distinguishes saved installation/report evidence from current missing scheduling:
> no matching task is present, the operational log is disabled, and removal cause
> is unknown. A concrete saved-XML restoration proposal remains unexecuted.
>
> Completed suppression-state captures stay complete historical evidence. Hold only
> the three pending interception/profile captures until matching reviewed source
> lands and is deployed; active-guidance coverage is independent, and these pending
> captures did not block source integration or validation. The earlier September 5
> current-state block is historical, including its pending claims for gates later
> completed. All old records and local drafts remain preserved.
> **PREVENTION_COMPLETE remains unmet. No development closeout, stabilization,
> Operations B–E, cleanup, source-checkout write or scheduling change occurred.**

> **2026-09-05 — OPERATION A INTERACTIVE ACCEPTANCE PASSED; GATE 2 PACKET PREPARED.**
> The saved owner-run production acceptance was independently re-read against its
> four raw evidence files. Their byte counts and hashes match the review receipt;
> the exact PowerShell 7.6.5 caller and all nine target-terminal fields match.
> Source-console database/runtime settings stayed unchanged, and the target is
> registered, unblocked and annotated. Audit exit **1** is the expected result for
> the retained new child missing from the disposable fixture's old baseline.
> This satisfies disposable interactive Windows acceptance only. Its pre-capture
> `PENDING` raw receipt remains unchanged as historical evidence.
> See [the current planning continuation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md) for the
> acceptance hashes and integration evidence. The reviewed bootstrap packet is
> preserved locally; Operation A is integrated on a separate branch over freshly
> verified upstream main `0f1ac2e`. Fresh checks passed: **516** guard/workflow tests,
> **168** standalone guard cases, Pyright **247 files / zero diagnostics**, and
> regenerated inventory **3,174** deterministic pytest nodes. Unchanged lifecycle,
> snapshot, preflight and owner-acceptance evidence is reused with explicit limits.
> Original evidence/fixtures and unrelated upstream work are preserved. The exact
> diff and refreshed publication proposal are prepared for Gate 2; final captures
> are refreshed after this documentation update. Old publication commands must not run.
> The four earlier Operation A blocks below are historical: their pending Gate 1
> and interactive-acceptance statements are superseded by the signed approval and
> verified pass. Unrelated upstream work and its dated handover entries are retained.
> Gate 2 owner approval, publication/merge, external installation and actual hook
> interception, lifecycle baseline and active monitoring remain open.
> **PREVENTION_COMPLETE is not declared; Operations B–E and cleanup remain unauthorized.**

> **2026-09-02 (LATEST) — H-LINUX-UNSYNC-01 GATE 1 EXECUTED AND CLOSED OUT; NO FIX, NO
> BASELINE CHANGE AND NO R2.4 DECISION IS AUTHORIZED.**
> Fixed cutoff: GitHub API response clock **`2026-09-01T22:34:04Z`**. Fresh fetch resolved
> `origin/main` to **`5d3bc95a5251f74d74ff9350a1de11a4131d7999`**; repo-wide open PRs: **zero**.
> PRs [#478](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/478), [#479](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/479),
> [#476](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/476), [#480](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/480) and
> [#477](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/477) merged after the 2026-09-01 block's cutoff, each with an
> **18/18** post-merge `main` pipeline: `33523146853`, `33523178261`, `33547291593`,
> `33563897334` and `33564812258`.
>
> - **The bounded Gate-1 diagnostic ran exactly once** — run `33565764116`, event
>   `workflow_dispatch`, attempt 1, job `100048464157`, **12 of 12 steps successful**. On one
>   runner and one browser installation, with the committed Linux baseline asserted identical
>   across arms: **control `31659a5` passed 3/3** and **treatment `e093081` failed 3/3** at
>   `20112 pixels (ratio 0.01 of all image pixels)`, with **one** actual SHA-256 and **one**
>   diff SHA-256 across the three treatment runs. That is GATE0's acceptance criterion 2
>   exactly. **The compare-only guard held — no baseline was written.** The job's own
>   `success` conclusion is *not* the result: the workflow records each Playwright exit code
>   as evidence rather than failing on it.
> - **It supports H-LINUX-UNSYNC-01 for that one capture and excludes runner-image, browser
>   and within-arm nondeterminism for it** — the control tree passes 3/3 on the *newer*
>   runner image (`20260823.283.1`) that GATE0 could not exclude. **It names no causal commit
>   and no mechanism, and generalizes to none of the other 64 failing captures.** Sass
>   `1.102.0` (control) versus `1.103.1` (treatment) is each arm's own pinned toolchain and
>   stays an unranked candidate. Full record:
>   [`GATE1.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md).
> - **The temporary `linux-visual-gate1.yml` is deleted and its `ALL_WORKFLOWS` contract line
>   reverted.** The workflow-directory census is bidirectional, so the two must move together.
>   No pytest node is added or removed, so `docs/test_inventory/` does not move. Re-running the
>   experiment needs a fresh authorization.
> - **Five JS-unit ledger observations are owed** — `33523146853`, `33523178261`,
>   `33547291593`, `33563897334` and `33564812258`, enumerated at job level in
>   [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md) §26.4. This packet does not
>   append them and predicts no row numbers; the ledger still ends at **row 64**. **The future
>   merge of this PR creates another owed observation which it cannot record.**
> - **T0 remains `2026-08-27T23:18:21Z`; the strict mark remains `2026-09-10T23:18:21Z`.**
>   R2.3 / Q4-D2 remains time-gated and unsigned, branch protection still has 12 required
>   contexts with `strict: false` and JS Unit absent, and **U1-FOLLOWUP-1 remains barred
>   before the strict mark.**
> - **R2.4 remains unsigned and `visual-linux` remains outside the release gate.** ADR-007 and
>   ADR-011 are unchanged, and baseline regeneration remains forbidden without separate owner
>   authorization. A red comparison is not a regeneration mandate.
> - **One owner decision is now due:** what follows Gate 1 — **A** bisect
>   `31659a59..b36ea9e`, **B** widen the capture matrix, **C** authorize Linux baseline
>   synchronization, or **D** stop and keep the failure as a recorded bounded residual.
>   **A is recommended and none is taken here**; A would authorize diagnosis only, never a fix.

> **2026-09-01 (LATEST) — POST-MERGE DOCUMENTATION RECONCILIATION AT `c809d02`.**
> **[UPDATED 2026-09-02 — this block is historical and no longer current; it was superseded by the 2026-09-02 H-LINUX-UNSYNC-01 Gate-1 closeout block above.]**
> Fixed cutoff: GitHub API response clock **`2026-08-31T23:05:48Z`**. Fresh fetch resolved
> `origin/main` to **`c809d02461c5c7f9a63d9d92b883e54809ae9adb`**; repo-wide open PRs: **zero**.
> PRs [#468](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/468),
> [#474](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/474),
> [#475](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/475),
> [#472](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/472) and
> [#473](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/473) are all merged, with
> successful **18/18** post-merge `main` pipelines: `33417691219`, `33427706446`, `33433259003`,
> `33445653153` and `33447737415` respectively.
>
> - The canonical JS-unit ledger now ends at **row 64**. Rows **56–64** are exact job-level
>   observations; all are `push`, attempt 1, 18/18-success carriers with successful exact-name
>   JS-unit jobs. The declared 245-case sequence is **39 consecutive greens (rows 26–64)** with
>   zero red, missing, skipped or cancelled. The test tree and `vitest.config.js` remain
>   byte-identical to the restart head, and inventory remains **13 files / 245 cases**.
> - **T0 remains `2026-08-27T23:18:21Z`; strict mark remains
>   `2026-09-10T23:18:21Z`. R2.3 / Q4-D2 remains time-gated and unsigned.** Branch protection
>   still has 12 contexts, `strict: false`, and JS Unit is absent. **U1-FOLLOWUP-1 remains barred
>   before the strict mark.**
> - Selector-robustness **Gate 1 is complete on `main`** through #474. Linux
>   **H-LINUX-UNSYNC-01 Gate 0 is complete on `main`** through docs-only #475, while its diagnostic
>   Gate 1 remains **unexecuted and unauthorized at the cutoff**.
> - **R2.4 remains unsigned and `visual-linux` remains outside the release gate.** R3's current
>   gate body is proved by dispatch, but `release.yml` still has zero `push`/tag runs; the real
>   tag-trigger half remains unproved.
> - [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md) §25 is the new dated evidence
>   layer. Its §§21–24 fixed-cutoff sections remain historical and were not rewritten. The future
>   merge of this reconciliation PR will create another owed ledger observation which it cannot
>   record.
> **2026-09-05 — OPERATION A BOOTSTRAP CORRECTION; PRODUCTION ACCEPTANCE PENDING.**
> The direct native invocation retry failed with the same Windows Terminal error.
> A separate owner-run diagnostic successfully used system Windows PowerShell to
> invoke the exact PowerShell 7.6.5 caller through an encoded command, with the
> expected target directory and isolated environment. Its system-host control
> failed on an unavailable `Get-FileHash` cmdlet; that failure is not a pass.
> The production launcher now applies the successful bootstrap transport, checks
> its prerequisites before Git creation, and keeps caller/target paths encoded.
> The outer host closes after the caller exits; failures pause for inspection
> without leaving an interactive prompt with inherited source settings.
> It does not change module paths or persistent settings. The diagnostic is not
> acceptance of the corrected creator: a fresh owner-run creation and actual new-
> terminal observation remain pending. Earlier terminal-fix evidence is historical;
> see the [planning continuation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md) for new evidence.
> Publication, installation, monitoring and PREVENTION_COMPLETE remain pending.

> **2026-09-05 — OPERATION A TERMINAL ACCEPTANCE REPAIR; OWNER RETRY PENDING.**
> Owner-run synthetic creation, snapshot/runtime checks, source-environment
> preservation and the expected annotation/baseline audit completed, but Windows
> Terminal failed to launch the PowerShell host whose path contains a space.
> A bounded correction passes the terminal arguments through native invocation
> and checks the dispatch exit code. Actual Windows Terminal acceptance still
> requires the owner's retry; automated payload checks do not attest the UI.
> The original 27-file implementation diff/receipt below is historical after this
> correction. Updated evidence belongs in the separate terminal-fix receipt and
> the [planning continuation](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md); publication commands
> pinned to the original digest remain stale. PREVENTION_COMPLETE remains pending.

> **2026-09-05 — OPERATION A IMPLEMENTED; OWNER REVIEW AND INSTALLATION PENDING.**
> The owner explicitly signed Plan v2 Gate 1 for A, including the named SQLite/
> diagnostics exception and lifecycle mechanism. That recorded authorization
> supersedes the historical planning checkpoint immediately below.
> Implementation in the isolated cleanup-plan checkout adds suppression-scope
> checks, validated SQLite seeding, retained-failure creation and read-only lifecycle
> reconciliation. No user-level change, source cleanup, B–E operation, push or merge
> has been performed. Exact external proposals remain private and unapplied.
>
> Validation: the five-module union passed **686 tests** before the final missing-
> config refusal fix; the complete affected lifecycle/snapshot modules then passed
> **173 tests** on the final behavior, with no failures or skips. The direct guard
> contract passed **168 cases** across installed Windows PowerShell 5.1 / PowerShell
> 7 hosts and both profiles/modes. Pyright 1.1.410 reports **246 files, zero
> diagnostics, zero net-new**. Code review, manual guidance review, synthetic manual
> CLI execution and unslop findings are resolved; these are repository evidence,
> not owner installation or live lifecycle attestations.
>
> See [the signed planning record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md) for final inventory/
> preservation receipts and [owner acceptance instructions](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/OPERATION_A_OWNER_ACCEPTANCE.md)
> for exact proposed deltas, baseline/lifecycle choices and disposable Windows
> acceptance. **PREVENTION_COMPLETE is not declared:** merge, owner installation,
> actual hook interception and active lifecycle monitoring remain unverified.

> **2026-09-05 — WORKTREE CLEANUP: OPERATION A PLAN V2 READY FOR GATE 1.**
> Gate 0 requirements are signed (2026-09-05). The canonical packet is
> [`worktree_cleanup/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/archive/2026/worktree-plans/operation-a/PLANNING.md); its technical design
> is [`ai_workflow/WORKTREE_CLEANUP_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/ai_workflow/WORKTREE_CLEANUP_PLAN.md).
> Gate 1 owner approval for Operation A is pending. This planning lane authorizes
> no implementation, user-level settings changes, or Operations B–E.

> **2026-08-30 (LATEST) — V1 AND THE FROZEN-WINDOWS RESIDUAL ARE CLOSED BY OWNER DECISION;
> NO ENGINEERING CHANGE IS AUTHORIZED.**
> **[UPDATED 2026-09-01 — this block is historical and no longer current; it was superseded by the 2026-09-01 reconciliation block above.]**
>
> - **V1 / §15.4 item 7:** the terminal visual contract is **81 byte-gated captures plus five
>   explicitly exempt captures protected by pinned semantic contracts, per platform**. Run
>   `33274031928` remains the evidence that the approved capture-side hypothesis was tested and
>   falsified. The rendering defect is an accepted bounded residual, not declared fixed. Any
>   future investigation requires a newly named, testable rendering hypothesis and separate
>   authorization (ADR-011).
> - **Packet R1 / §15.4 item 11:** job-level `continue-on-error` on the reusable-workflow caller
>   job `frozen-windows` is invalid and non-reachable because GitHub's official
>   [supported-keywords list](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#supported-keywords-for-jobs-that-call-a-reusable-workflow)
>   excludes the key. The historical local mutation result proves only a local contract gap, not
>   a runtime false green (ADR-012).
> - The §15.4 blocking set remains **items 4, 5 and 6**. Items **1, 2, 3, 7, 8 and 11** are
>   discharged. This closeout changes documentation and evidence prose only.
>
> **2026-08-29 (SUPERSEDED by the 2026-08-30 block above) — TESTING STRATEGY D4 IS SIGNED, with a bounded scope and two product
> rulings. No production code has changed, and no packet is in flight.**
> `origin/main` is at **`116d3c5`**, re-measured **`2026-08-29T19:36:33Z`**, with **ZERO PRs open**
> at that same instant — the open-PR count is an INSTANT, not a state. The block below this one
> still says `225b7b0`; that was true when written, and #449 (`5664c0e`), #451 (`fe15225`) and
> #450 (`116d3c5`) have merged since. That is a dated derived view ageing, not a defect.
>
> **D4 is signed** ([`TESTING_STRATEGY_PLANNING.md`](../../../TESTING_STRATEGY_PLANNING.md) §8.1e). The
> authorized scope is `hypothesis` over **`utils/effective_sets.py` only**, in two sequential
> packets — **A** role-weight accumulation, **B** `get_rep_range_factor()` totality. D4's other
> named targets are **struck**: the volume splitter has no calculation surface, the plan generator
> is DB-backed with unseeded `random`, progression already has 30 example tests, and
> `get_effort_factor()` has an 11-integer domain already swept. **The signature authorizes no
> production code change on its own** — both packets take Gate 1 with `product-risk-reviewer`.
>
> **Two product rulings landed as [`DECISIONS.md`](../../../DECISIONS.md) ADR-009**, and both are
> calculation-semantics changes, so treat them as load-bearing: **(1)** a muscle occupying two
> P/S/T roles is credited the **sum** of those role weights (primary + secondary = **1.5×**),
> matching Raw Sets and `utils/_fatigue/per_muscle.py`; `DIRECT_ONLY` stays primary-only.
> **(2)** `get_rep_range_factor()` becomes **total**: `<6` → 0.85, `6–20` → 1.0, `>20–30` → 0.85,
> `>30` → 0.70, missing data neutral at 1.0. **Ingress rep validation is out of scope.**
>
> **The defect these rulings fix is live and measured.** `calculate_effective_sets()` keys
> `muscle_contributions` by muscle name, so a repeated muscle is **overwritten** by the lower role
> weight — and **38 of the 1,897 rows in the shipped `data/catalog.seed.db` repeat a muscle across
> the roles**. On `Dumbbell Wrist Curl` (Forearms, Forearms, —) at 3 sets / RIR 0 / 8–12 reps the
> **Effective** column reports **3.0** where **Raw** reports **4.5**, on the same screen. **No test
> in the repository passes the same muscle string to two roles**, and the weekly-summary golden's
> fixture uses all-distinct muscles — so the defect is neither covered nor golden-pinned.
>
> **Packet A must be atomic across three modules.** Accumulating inside `calculate_effective_sets()`
> alone makes it *worse*: `utils/weekly_summary.py` and `utils/session_summary.py` iterate the
> three-role tuple and re-read the same dict key per role, so an accumulated value is added once per
> duplicate role — 3.0× where 1.5× is ruled. The fix lands as one change across
> `effective_sets.py` + `weekly_summary.py` + `session_summary.py`, with explicit regression tests
> on both summary paths. Packet C (the DB-backed parity property) stays **deferred**; summary-level
> regression coverage does **not**.
>
> **R2.2 is discharged** in the Open Work Execution Plan's decision queue. The `js-unit` half of D2
> is now the only unsigned row in the Testing Strategy decision table. Execution plan:
> [`testing_d4_invariants/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_d4_invariants/PLANNING.md).
>
> ⚠️ **AMENDED 2026-08-30 while this block was still unmerged.** Three things above have moved and
> the reading is left standing as the record of its moment. **`origin/main` is now `5d98824`** —
> #454, #455 and #452 merged after the `116d3c5` measurement. **The decision queue now reads FIVE
> stop-work items, not seven**: #455 discharged item 1 and #454 ruled item 7, both after this block
> was drafted. And **Packet A is now in flight**, so *"no packet is in flight"* is spent — it was
> true of the signature itself, which authorized no code.

> **[UPDATED 2026-08-30 — this block carried the `(LATEST)` marker until the D4 block above was
> written. It is otherwise unedited, and nothing in it is retracted: the JS-unit T0 declaration
> stands exactly as recorded. Its *"D4 remains unsigned"* reading is the one sentence the block
> above supersedes.]**
> **2026-08-29 — THE JS-UNIT WINDOW'S T0 IS DECLARED. #431 IS RULED THE FINAL VITEST
> EXPANSION PACKET and NO engineering packet is in flight.**
> ⚠️ **`main` has moved five times since this block was written, and the ruling is unaffected.**
> At `2026-08-29T23:54:19Z` `origin/main` is **`7d9a836`** — #452 (`5d98824`), #453 (`fcc0e59`),
> #460 (`e9f942f`), #459 (`bd686c9`) and #461 (`7d9a836`) have all landed since. The heads named
> below are the reading this block was measured at, kept as the dated reading it is: a derived
> view ageing is not a defect. **T0 is unchanged** — `static/js`, its `__tests__` tree and
> `vitest.config.js` are byte-identical at every one of those heads.
>
> `origin/main` was at **`116d3c5`**, in full
> `116d3c56284822f8b644c565eb12059cae1ace27` — PR
> [#450](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/450), the JS-unit ledger rows
> 27–40 and plan reconciliation, merged **`2026-08-29T18:37:54Z`** — with **18 of 18** checks green
> on that commit (run `33268787682`). **Zero open PRs repo-wide** at `2026-08-29T19:32:58Z`, an
> instant rather than a state.
>
> **The owner ruling, 2026-08-29.** **PR [#431](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/431)
> (`288667d`) is the FINAL Vitest expansion packet**, where *"final expansion packet"* means the
> last change merged before this qualification window that added, removed, renamed or materially
> changed a case under `static/js/**/*.test.js`. Therefore:
>
> - **Qualifying T0: `2026-08-27T23:18:21Z`** — job `98703428098`, run `33125767570`
> - **Strict 14-day mark: `2026-09-10T23:18:21Z`**
> - **U1-FOLLOWUP-1 remains OPEN and required**, its no-landing-before date re-anchored from the
>   spent `2026-09-05T17:59:26Z` to **`2026-09-10T23:18:21Z`**. Its quoted condition is stale
>   (U3b's **K13**) and must be re-read against
>   [`toast_action_continuity/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md) §4.3 before the
>   packet is planned. A post-mark landing does **not** retroactively invalidate a completed cycle.
> - **U3b's KI-011 Vitest helper coverage is RETIRED**, not deferred — `OQ-10` authorized E2E-only
>   coverage and created no Vitest follow-up. Reviving it needs a **new packet and its own Gate 0**.
>
> **The ruling declares a T0 and nothing else.** **Q4 and D2 remain UNSIGNED**, `js-unit` remains
> **non-required** — branch protection re-read live at **12** required contexts,
> `JS Unit (Vitest, non-required)` **absent**, `strict` **false** — and no JS test, production
> file, workflow, job name or repository setting was touched. **Reaching the strict mark is a
> precondition, never a signature.**
>
> **The ledger ends at row 48.** [#452](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/452) merged as **`5d98824`** at
> **`2026-08-29T22:43:37Z`**, putting the T0 declaration and rows 41–43 on `main`. The closeout pass
> carrying this block writes **five more**: **row 44**, #452's own post-merge run, and **rows 45–48**,
> minted by four owner merges that landed while it was open and that touched no ledger. All nine are
> read **at job level** and every one is `success` / 18-of-18 / attempt 1: **row 41** = #450's
> landing, run `33268787682`, job `99143431684`, `2026-08-29T18:38:17Z`; **row 42** =
> [#454](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/454)'s (`8c844df`, the V1 ruling), run `33273789390`, job `99156860069`,
> `2026-08-29T20:33:41Z`; **row 43** = [#455](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/455)'s (`2cb938c`, Packet R1), run
> `33278243462`, job `99168706068`, `2026-08-29T22:18:29Z`; **row 44** = #452's own, run
> `33279287312`, job `99171566275`, `2026-08-29T22:44:02Z`; **row 45** = [#453](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/453)'s
> (`fcc0e59`, **D4 signed**), run `33280011412`, job `99173480852`, `2026-08-29T23:03:22Z`;
> **row 46** = [#460](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/460)'s (`e9f942f`, **D4 Packet A**), run `33280802586`, job
> `99175526987`, `2026-08-29T23:22:12Z`; **row 47** = [#459](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/459)'s (`bd686c9`, the
> *Packet R1* disambiguation), run `33281331253`, job `99176888772`, `2026-08-29T23:35:50Z`; and
> **row 48** = [#461](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/461)'s (`7d9a836`, **D4 Packet B**), run `33281647166`, job
> `99177700301`, `2026-08-29T23:44:01Z`.
>
> **Rows 46 and 48 change an effective-sets calculation** — the first *semantic* production change
> inside this window. It is not the window's first production diff (rows 31, 35 and 36 were the Track
> P1 pyright burn-down), and it is **not a restart**: Q2's clause keys on a change to a **JS test
> case**, not on production code and not on the pytest corpus, which did move.
>
> **Whoever merges this closeout pass owes the next unclaimed row**, which it cannot record — the
> standing §11.10 mechanism, unchanged. **No fixed number is written here, deliberately.**
> Track D1's own rule forbids it and this pass proved the rule twice over: it named a number once,
> #453 took it within the hour, and #460, #459 and #461 took three more while the correction was
> being written. The window now holds **23 consecutive green results on the 245-case suite; 0 red,
> missing, skipped or cancelled**, and the corpus is **13 files / 245 cases at all twenty-three
> heads** `288667d` → `7d9a836`. **Read the operative T0 from
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0, never from here** —
> the ruling is recorded there, at *OWNER RULING — #431 IS THE FINAL EXPANSION PACKET*, and
> [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md) §19 is its dated evidence log
> (§18 is Packet R1's — [#455](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/455), the deep-gate mutation
> probes, not the release/tag packet of the same name — landed by #455 while this pass was open).
>
> **⚠️ Naming key — "R1" means two unrelated things in this repository.**
>
> | Reads as | Means | Landed |
> |---|---|---|
> | *"Packet R1"*, *"the release/tag pipeline"* | the **release/tag pipeline** packet | [#374](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/374) (`5222db2`), 2026-08-14 — its `push: tags` trigger has **still never fired** |
> | **R1** in `OPEN_WORK_EXECUTION_PLAN.md` §15.1 / §15.4, and in item 5 below | the **deep-gate mutation probes** | [#455](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/455) (`2cb938c`), 2026-08-29 |
>
> **R1-D1 … R1-D6, and R1-D3 in particular, always belong to #374** — the release pipeline's
> own decision namespace, unrelated to #455 despite the shared letter and number. **Check which
> packet a citation means before acting on it.** The #374 references throughout this file — the
> 2026-08-14 block and the Testing Phase 4 rows — are historical and accurate as written, and are
> deliberately not relabelled.
>
> **What is still open**, re-derived from §15.4 as it stands after this branch merged
> `origin/main` — **not** carried from either side. **Two owner rulings landed while this pass was
> open**: [#454](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/454) (`8c844df`) ruled
> **V1 — investigate**, and [#455](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/455)
> (`2cb938c`) landed **Packet R1**, discharging §15.4 item 1 and adding item 11. With **item 8 now
> answered** as well, **the blocking set is items 2–6 — five decisions**: R2.1, R2.2, R2.3 (Q4 / D2),
> R2.4 and R3. ⚠️ **RE-DERIVED 2026-08-30 — that count is spent.**
> [#453](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/453) (`fcc0e59`) **signed D4**,
> discharging **item 3 (R2.2)** in place. **The blocking set is now items 2, 4, 5 and 6 — four
> decisions**: R2.1, R2.3 (Q4 / D2), R2.4 and R3, and **item 3 joins items 1 and 8 as
> discharged**. ⚠️ **RE-DERIVED AGAIN 2026-08-30 — that count is spent too, and this reading is
> taken off §15.4's merged table rather than decremented from the one above it.**
> [#457](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/457) ruled **R2.1** as
> **ADR-010** and shipped its follow-through, discharging **item 2**, so **the blocking set is
> items 4, 5 and 6 — three decisions**: R2.3 (Q4 / D2), R2.4 and R3. **V1's measurement RAN the
> same day** — run [`33274031928`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33274031928),
> the capture-side hypothesis **falsified** — and it **moves that count by nothing**: item 7 was
> already outside the blocking set and stays outside it. What changed is *what* item 7 asks, which
> was then the **terminal policy alone**, its workflow-approval clause being spent. **Superseded
> 2026-08-30: items 7 and 11 are discharged by ADR-011 and ADR-012.** The table still holds nine
> rows; items 1, 2, 3 and 8 are also discharged. Nothing is renumbered. Track P1 stays closed at
> 0 / 0 / 0, Track D1's
> queue stays empty, the deep-gate clock stays at **2 of 3** with the third due 2026-08-31
> 03:17 UTC, and `release.yml`'s `push: tags` trigger has still **never** fired.

> **2026-08-29 (SUPERSEDED by the later blocks above; preserved as the `225b7b0` reading it was) — Track P1 is CLOSED at 0 / 0 / 0, `main` is at `225b7b0`, and NO
> engineering packet is in flight. Everything still open is either an owner decision or parked.
> `js-unit` is still NOT promoted, and the JS-unit window's T0 is still CONDITIONAL and
> UNDECLARED.**
> `origin/main` is at **`225b7b0`**, in full
> `225b7b0e6428418fa48a389b67365376debb0957` — PR
> [#448](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/448), the `REFACTOR_PLAN.md`
> reconciliation to Track P1's closure, merged **`2026-08-29T16:56:57Z`** — with all **18** checks
> green on that commit. Post-merge run
> [`33264331296`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33264331296),
> **read at job level**, **18 jobs and 18 `success`**, never off the overall green. The two
> commits before it are
> [#445](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/445) (`158ee40`, the
> owner-facing status board added as §15 of the Open Work Execution Plan, merged
> `2026-08-29T13:47:38Z`, run
> [`33255921889`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33255921889),
> 18/18) and, before that, `3532f86` (#447), where Track P1 closed.
>
> **The open-PR count is an INSTANT, not a state, and this one was re-measured after #448 landed.**
> Read at **`2026-08-29T17:06:46Z`** from the API `Date` header: **THREE** PRs are open, all
> documentation-only — [#450](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/450)
> (`OPEN_WORK_EXECUTION_PLAN.md` + `STEP12_JS_UNIT_GATE0.md`),
> [#451](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/451)
> (`OPEN_WORK_EXECUTION_PLAN.md` + `toast_type_word_collision/PLANNING.md`), and the PR carrying
> this block, which counts itself per §11.10. **Zero are dependency PRs.** An earlier reading in
> this same pass, at `14:47:26Z`, also returned three — but a *different* three, because **#448 has
> since merged and #451 opened at `15:53:10Z`**. Neither #450 nor #451 touches either file this
> pass edits, so there is no conflict; both claim work this block would otherwise have listed as
> owed, and item 6 records that.
> The block below says **TWO**; that was true when it was written — #415 and #416 both merged on
> 2026-08-26.
>
> **1 — Track P1 (pyright reduction) is CLOSED at 0 diagnostics / 0 distinct keys / 0 files.**
> [`ci_cd_phase3/pyright-baseline.json`](../../../ci_cd_phase3/pyright-baseline.json) reads
> `_meta.total_diagnostics` **0** and `_meta.distinct_keys` **0** at `225b7b0`, with an empty
> `diagnostics` list. Two merges closed it after the six-PR evening wave: **[#446](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/446)**
> (`1226e46`) took **37 / 16 / 11 → 9 / 2 / 1**, and **[#447](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/447)** (`3532f86`) closed the
> last nine in `routes/workout_plan.py` under an **explicit owner authorization that lifted that
> file's off-limits designation for that one bounded packet — spent, not repealed.** The
> allowlist is now empty and carries **no headroom**: a single net-new diagnostic reds the
> required `Type Check (tsc blocking + pyright measure-only)` context, and the repair is to fix
> the diagnostic, never to re-widen the baseline. The narrative record is
> [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md) §16.2; do not re-derive it here.
>
> **2 — There is NO automatic next engineering packet.** T0, U1, U2 and both halves of U3 are
> on `main` — KI-010 as `288667d` ([#431](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/431)) and
> KI-011 as `5b35966` ([#426](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/426)) — R0 is closed, and Track P1 is closed. Everything that
> remains is **owner-decision-gated or parked**: the eight live decisions and one owed record in
> [`OPEN_WORK_EXECUTION_PLAN.md`](../../../OPEN_WORK_EXECUTION_PLAN.md) §15.4, and §5's eight parked
> items. **No agent may start any of them.** The single track an agent may continue unattended
> is **Track D1**, dependency-PR triage — and its queue is **empty**. Note the limit §15.1 sets
> on it: an agent may *triage* a bump unattended, but **landing one still needs explicit owner
> authorization.**
>
> **3 — The JS-unit ledger on `main` ends at ROW 26, and rows 27–38 are OWED.** Row 26 is job
> [`98703428098`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33125767570/job/98703428098) of run [`33125767570`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33125767570)
> (`push` / `288667d`, [#431](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/431)), **`success`**, completed **`2026-08-27T23:18:21Z`** —
> the row at which the window restarted. **Twelve** `main` `ci.yml` runs have completed a green
> `JS Unit` job since, none written into §13.0. **All twelve were re-read at job level in this
> pass** — each run's `/jobs` enumerated and matched on the exact context string
> `JS Unit (Vitest, non-required)`, then that job's own `conclusion` and `completed_at` read off
> it, never the run's overall conclusion — and all twelve are 18 jobs / 18 `success`. **The
> identifiers for rows 27–36 are deliberately not transcribed here** — rows 27–33 are numbered in
> §14.3, row 34 in §14.5 and rows 35–36 in §16.3 of the Open Work Execution Plan. **Rows 37 and 38
> are the exceptions, because no other document carries them.** Row 37 is
> job [`99109487854`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33255921889/job/99109487854) of run
> [`33255921889`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33255921889), **`success`**, completed **`2026-08-29T13:48:04Z`**,
> minted by #445's own merge, which #445 could not record. **Row 38 is job
> [`99131593513`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33264331296/job/99131593513) of run
> [`33264331296`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/33264331296),
> **`success`**, completed **`2026-08-29T16:57:25Z`**, minted by #448's own merge**, which #448
> likewise could not record. Following §16.3's discipline, **both are published here as
> measurements to be re-verified at §13.0 before transcription, not as rows already recorded.**
>
> **The completeness check, with both instruments on the record.** The interval is
> `2026-08-27T23:18:21Z` (row 26's `completed_at`) → `2026-08-29T17:06:46Z`, this pass's final
> read. **The broad query** —
> `gh api "…/actions/runs?branch=main&per_page=100"`, filtered to
> `created_at > 2026-08-27T23:18:00Z` — returns **exactly those twelve runs and nothing else**,
> all `ci.yml` / `push`; twelve results against a 100-item page, so no truncation is possible.
> **The narrow query** enumerated **all five** non-`ci.yml` workflows the repository has, by
> workflow id, and each returns **zero** `main` runs in the interval — by path:
> `.github/workflows/_packaged-windows.yml`, `.github/workflows/deep-gate.yml`,
> `.github/workflows/release.yml`, and the two Dependabot ones,
> `dynamic/dependabot/dependabot-updates` and `dynamic/dependabot/update-graph`. **So this stretch hides no attempt and, unlike the
> 2026-08-24 window recorded below, contains no classified non-attempt run at all.** The
> checkable reason for the Dependabot half is the schedule, not the queue: all three ecosystems
> in [`.github/dependabot.yml`](../../../../.github/dependabot.yml) are `interval: "weekly"`,
> `day: "monday"`, and this interval — Thursday to Saturday — **contains no Monday**. **The
> single authoritative ledger is
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0** — a row may be
> written only there, and no count may be read off this paragraph at a later session.
>
> ✅ **ITEM 4 IS SUPERSEDED 2026-08-29 — T0 IS DECLARED: `2026-08-27T23:18:21Z`, strict mark
> `2026-09-10T23:18:21Z`.** The owner ruled #431 the final expansion packet. **Of the two
> expansions item 4 names, one survives and one does not:** **U1-FOLLOWUP-1** remains OPEN and
> required, re-anchored to the new mark; **U3b's KI-011 helper coverage is RETIRED**. The item is
> preserved below as the `225b7b0` reading it was.
>
> **4 — T0 is CONDITIONAL and UNDECLARED, and the old marks are SPENT.** [#431](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/431) took
> the Vitest corpus **231 → 245**, engaging owner ruling Q2's restart clause. **The old T0
> `2026-08-22T17:59:26Z` and the old strict mark `2026-09-05T17:59:26Z` no longer exist** —
> every restatement of them below this block is history, not live guidance. Whether
> `2026-08-27T23:18:21Z` is the new T0 turns on **whether #431 was the final expansion packet**,
> which is an **owner determination and is OWED**: two Vitest expansions are still unlanded —
> U3b's KI-011 helper coverage and **U1-FOLLOWUP-1**. **Read the operative T0 from §13.0, never
> from here.** The corpus at `225b7b0` is **13 files / 245 cases**, re-read from
> [`TEST_INVENTORY.json`](../../../test_inventory/TEST_INVENTORY.json).
>
> **5 — Live state, re-queried in this pass rather than carried over.**
>
> | Reading | Value at `225b7b0` | Moved since §16.4's reading at `3532f86`? |
> |---|---|---|
> | Open PRs (`gh pr list --state open`) | **3** at `17:06:46Z`, all documentation-only — [#450](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/450) (`OPEN_WORK_EXECUTION_PLAN.md` + `STEP12_JS_UNIT_GATE0.md`), [#451](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/451) (`OPEN_WORK_EXECUTION_PLAN.md` + `toast_type_word_collision/PLANNING.md`), and the PR carrying this block, which counts itself. **A count is an instant:** it was **1** (#445) at §16.4, **0** at `13:57Z`, a *different* **3** at `14:47:26Z`, and this **3** after #448 merged and #451 opened | **Yes**, repeatedly |
> | Open dependency PRs | **0** — Track D1's queue is still empty | No |
> | Open Dependabot alerts | **0** | — §16.4 took no alerts reading |
> | Open issues | **0** | — |
> | `deep-gate.yml` `schedule` runs | **2**, both `success` — `31993105305`, `32688747703` | No. The third is due **2026-08-31 03:17 UTC** and has not occurred |
> | `deep-gate.yml` runs, all events | **110** — 2 `schedule`, 108 `workflow_dispatch` | — |
> | `release.yml` runs | **0** `push`, **1** `workflow_dispatch` — `31840756293`, `2026-08-14T21:03:46Z` | No. `push: tags` has **still never fired** |
> | Live branch protection | **12** required contexts; `JS Unit (Vitest, non-required)` **absent**; `strict` **false** | No |
> | `pyright-baseline.json` `_meta` | `total_diagnostics` **0**, `distinct_keys` **0** | No — closed at `3532f86` |
> | Vitest corpus | **13 files / 245 cases** | No |
>
> **R1-D3's clock is still 2 of 3**, and `scripts/release_gate.py`'s 12-required / 13-expected
> list on `main` has **still never executed by any trigger** — its lone `workflow_dispatch` run
> predates `a937116`, the commit that last changed the file.
>
> **6 — What this pass did NOT do, and what is still owed.**
>
> - **Ledger rows 27–38 are not written here** — §13.0 is the only place a row may be written —
>   and **a concurrent session has claimed that pass as [#450](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/450)**,
>   open at `2026-08-29T17:06:46Z`, which writes rows **27–37** into §13.0 and refreshes the plan's
>   status layer. **Do not duplicate it.** Note the arithmetic: #450 was written against rows
>   27–37, and **#448's merge has since minted row 38**, so #450 must extend to it before it lands —
>   the same self-counting behaviour §11.10 describes, one merge further on. The debt returns only
>   if #450 is closed unmerged.
> - **The OD-1 waiver record is still owed ON `main`, and is claimed by an open PR.** #431 merged
>   roughly 8 d 18 h ahead of its own Gate 0 embargo, by the owner's own ruling. It is a **record
>   gap, not an improper merge** — and the owner has since confirmed the waiver preceded that
>   merge. **A concurrent session claimed the record as
>   [#451](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/451)**, open at
>   `2026-08-29T17:06:46Z`, which writes it as **OD-1-W** in
>   `toast_type_word_collision/PLANNING.md` §0.14 and annotates the surviving "OD-1 STILL BINDS"
>   text as superseded. **Do not duplicate it.** Until #451 lands, `main` still carries the
>   embargo text with nothing beside it explaining which governs.
> - ~~**`REFACTOR_PLAN.md`'s continuous-track row is still materially stale on `main`.**~~
>   ✅ **DISCHARGED 2026-08-29 — [#448](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/448)
>   MERGED as `225b7b0`**, `2026-08-29T16:56:57Z`, post-merge run `33264331296` 18/18 green at job
>   level. That row now reads **"Done — closed 2026-08-29 at 0 / 0 / 0"**, and the trajectory it
>   carries names a revision for every point. **It was the last of the three surfaces §16.4 flagged
>   that actively asserted the track was open**, so none of the three does any more: this file's
>   Current State is refreshed by this block, and `ACTIVE_DEVELOPMENT.md`'s by its sibling.
> - **Three readings on the Open Work Execution Plan's §15 board now sit past its own derivation
>   stamp.** The board is stamped *"Derived at `3532f86`, 2026-08-29"*, and the merges of #445 and
>   #448 have moved three of its fields: **§15.2 debt 1** reads *"rows 27–36 … ten `main` runs"*,
>   where the range is now **27–38** and twelve; **§15.1's Track D1 row** reads *"the one open PR is
>   this plan's own"*, where #445 and #448 have both merged and three PRs are open; and **§15.2
>   debt 2** carries the OD-1 waiver as owed, which #451 writes. **This is a dated view ageing, not
>   a defect** — debt 1 explicitly predicted that merging #445 would mint row 37 and that it could
>   not record it, which is §11.10's designed self-counting behaviour, and no §4 or §5 status
>   field moved, so §15's *"fix the board in the same commit"* rule did not fire. Refreshing the
>   board is outside this pass's two-file scope: **[#450](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/450) carries it**
>   along with the ledger rows, and **[#451](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/451)
>   carries debt 2's half.**
> - **No decision was taken.** No branch-protection or repository-settings change, no tag, no
>   workflow dispatch, no dependency merge.
> - **Three further surfaces in THIS file are stale and are annotated in place rather than
>   rewritten** — the *Active Workstreams* "Testing strategy review" row, the *Open Decisions*
>   `js-unit` bullet, and the *Next Safe Step* section. All three restate the spent T0 marks, and
>   **one of them — the Next Safe Step section — also calls KI-010 and KI-011 open.** §16.4's
>   staleness table named only this file's **Current State**; these three sit outside dated
>   blocks, so the blanket in item 4 does not reach them.
>
> **The current next action, stated explicitly, because none of it starts itself:**
>
> 1. **Do NOT start a ledger append for rows 27–38** — [#450](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/450) already
>    carries rows 27–37 into §13.0 and must extend to **row 38**, which #448's merge minted after
>    that PR was written. Review or land that PR instead. **The standing rule is unchanged
>    and still applies to every merge, including this one**: whoever merges a PR mints the next
>    sequential row from a run that does not exist until the merge does, so it can never record
>    its own — and this PR's own merge will mint a row too. Append at
>    job level, re-verifying against the API rather than transcribing from any status document,
>    and record any red, missing, skipped or cancelled `ci.yml` result.
> 2. **Inspect the 2026-08-31 scheduled deep gate ONLY after it executes** — at **job** level,
>    with `visual-linux` confirmed *executed* rather than skipped, never read off the overall
>    green. Expect scheduler drift of up to an hour (45 m 52 s on 2026-08-17, 48 m 58 s on
>    2026-08-24). A green there is the **third** consecutive green scheduled run and closes
>    R1-D3's clock; **acting on a closed clock is still a separate owner decision.**
> 3. **Do NOT start a `REFACTOR_PLAN.md` refresh — it is DONE.**
>    [#448](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/448) merged as `225b7b0`.
>    **Do NOT start the OD-1 waiver record either** —
>    [#451](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/451) carries it and is open;
>    review or land that PR instead, and the record returns as work only if #451 is closed
>    unmerged.
> 4. ~~**The owner determination on whether #431 was the final Vitest expansion packet is OWED**,
>    and it blocks the Q4 / D2 decision on promoting `js-unit`.~~ ✅ **MADE 2026-08-29 — #431 WAS
>    FINAL.** **T0 `2026-08-27T23:18:21Z`**, **strict mark `2026-09-10T23:18:21Z`**. Q4 / D2 are
>    unblocked **on timing only** and both remain **unsigned**.
> 5. **Everything else waits on the owner** — §15.4. *(Repaired 2026-08-29: this
>    read "items 1–8 **and 10**"; item 10 was the OD-1 waiver record, which is neither a
>    decision nor outstanding — it landed as **OD-1-W** in `fe15225` (#451) and sits under
>    §15.2 *Discharged*. **Item 7 (V1) has since been ruled**, **item 1 (R1) discharged**, and
>    **item 11 added**.)* ⚠️ **RE-CORRECTED 2026-08-29: item 8 is answered too** and is
>    marked discharged in place, keeping its number so existing pointers resolve. **Counted off
>    the merged table, the blocking set was items 2–6 — five decisions; **re-derived
>    2026-08-30 after #453 signed D4 and discharged item 3, it is items 2, 4, 5 and 6 —
>    four decisions**; ⚠️ **RE-DERIVED AGAIN 2026-08-30, for the R2.1 ruling (ADR-010),
>    which discharges item 2: it is items 4, 5 and 6 — three decisions.** Each reading
>    above was true of the table it described and none is rewritten.
>    At that dated reading, items 7 and 11 were open without stopping work; both were discharged
>    2026-08-30 by ADR-011 and ADR-012. Nothing there may be started by an agent, and reaching a clock's
>    threshold is not authorization.
>
> **This reconciliation changed documentation only** — exactly two files, this one and
> [`ACTIVE_DEVELOPMENT.md`](../../../ACTIVE_DEVELOPMENT.md). No production, test, workflow, dependency,
> inventory, generated, config, branch-protection or repository-settings file was touched.

> **2026-08-24 (LATEST) — the 2026-08-24 scheduled deep gate EXECUTED and was green at job
> level; R1-D3's clock is recorded at 2 of 3; the qualification ledger gains row 5. `js-unit`
> is still NOT promoted and T0 is unmoved.**
> `origin/main` is at **`31659a5`** (PR
> [#414](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/414), the post-#413 status
> reconciliation, merged **`2026-08-23T19:22:55Z`**), with all **18** checks green on that
> commit — post-merge run
> [`32661056527`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/32661056527),
> **read at job level**, 18 jobs and 18 `success`. **The repository has TWO open PRs** — both
> Dependabot, both opened `2026-08-24T00:25Z`, neither merged: **#415** (`pyinstaller`
> 6.22.0 → 6.22.2) and **#416** (`sass` 1.102.0 → 1.103.1). The block below says "zero";
> that was true when it was written.
> **[UPDATED 2026-08-29 — this block carried the `(LATEST)` marker until the block above was
> written; `git rev-list --count 31659a5..225b7b0` is **35** and `git merge-base --is-ancestor`
> confirms `31659a5` is still an ancestor of `main`. Nothing below is edited except this annotation. **Four** of its claims are
> spent, and all four are corrected above rather than here: its *"`origin/main` is at
> `31659a5`"*; its *"TWO open PRs"* — #415 and #416 both merged on **2026-08-26** and there are
> now **three**, none of them a dependency PR; its **five**-row ledger reading — `main`'s ledger now ends at **row 26** with
> rows **27–38** owed, and §13.0 remains the only place that count lives; and its *"T0 is
> UNCHANGED"* / *"the strict 14-day mark is `2026-09-05T17:59:26Z`"* pair — **#431 engaged Q2's
> restart clause on 2026-08-27 and BOTH marks are SPENT**. Two further statements have moved:
> **KI-010 and KI-011 are no longer OPEN** (`288667d` and `5b35966`), and its next-action item
> **4** is discharged. Its next-action item **1** is **still live and undischarged** — the
> 2026-08-31 deep gate has not yet run. **Its next-action item 2 survives only in part:** the
> obligation to continue the ledger stands, but its terminus `2026-09-05T17:59:26Z` is **spent**,
> and the ledger now runs against §13.0's conditional T0 instead. Item **3** is unchanged. **Its
> remaining assertions were not re-measured in this pass, with three exceptions that item 5's
> table above did re-measure and confirms** — 12 required contexts with `js-unit` absent,
> `push: tags` never fired, and the schedule clock at 2 of 3. For everything else the live
> readings are item 5's table and §16.4 of the Open Work Execution Plan.]**
>
> **1 — The scheduled deep gate ran, and it is the second consecutive green `schedule`-event
> run.** Run
> [`32688747703`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/32688747703),
> event **`schedule`**, head **`31659a5`**, `2026-08-24T04:05:58Z → 04:24:03Z`, attempt 1. Its
> 03:17:00Z cron delivered **48 m 58 s** late — a second observation of scheduler drift after
> 2026-08-17's 45 m 52 s, not a bound and **not a missed run**. **All seven jobs were read
> individually and all seven are `success`** — never off the overall green:
>
> | Job | Job id | Conclusion |
> |---|---|---|
> | Full E2E incl. accessibility (Chromium) | `97318476914` | `success` |
> | First install (catalog seed) smoke | `97318476932` | `success` |
> | Empty-schema initializer smoke | `97318476965` | `success` |
> | Old-DB migration compatibility | `97318476896` | `success` |
> | `Frozen executable (real bootloader, Windows) / Build and smoke` | `97318476906` | `success` — the **composite** name |
> | **Visual regression (Linux baselines)** | **`97318476983`** | `success` — **executed, not skipped** |
> | Dependency Health Check | `97318476761` | `success` |
>
> **Proven at step level, because the job's green alone is not the pass condition.** On job
> `97318476983`: *Assert committed visual seed present* **passed**, *Run visual specs*
> **passed**, and *Assert compare mode wrote no baseline* **passed** — that last step is the
> load-bearing one, `always()`-guarded and grepping `git status --porcelain` over
> `e2e/__screenshots__`, so it runs and reports even on a failing job. *Upload generated Linux
> baselines* and *Upload Playwright report + diffs* were both **skipped**, which corroborates
> compare mode without proving it. **No baseline was regenerated and none was needed.** This
> is the inspection the runbook further down this file demanded; it is now discharged for
> 2026-08-24.
>
> **2 — R1-D3's clock is 2 of 3, and the "open owner question" is retired as live guidance.**
> **The question is SETTLED by an owner ruling dated 2026-08-24, recorded in
> [`DECISIONS.md`](../../../DECISIONS.md) ADR-007 under R1-D3: the 2026-08-17 run COUNTS.** ADR-007 is
> the authority; this block is a reading of it, not a substitute for it. It was recorded
> rather than inferred because a repository-wide search that day found the question *raised*
> in three places — [`release_pipeline/PLANNING.md`](../../../release_pipeline/PLANNING.md), ADR-007
> itself, and this file's release/tag-pipeline R1 block (#374) — and **answered nowhere**. The reasoning behind the
> ruling, kept for the reader: the binding text is R1-D3 as the release
> plan's Section 0 records it verbatim — *"Revisit only after the 2026-08-17 run and at least
> 3 consecutive green scheduled runs"* — which **names** the 2026-08-17 run and nowhere
> excludes it from the count; and that plan's own 2026-08-17 supersession already reads
> 2026-08-24 as **the second** consecutive green run. The contamination that prompted the
> question was an objection about the *pre-#388 file*, which has not existed on `main` since
> 2026-08-16; it was never an objection to counting the run. **Measured, not inferred:**
> `gh run list --workflow=deep-gate.yml --event=schedule` returns exactly **two** runs
> repo-wide, **both `success`** — `31993105305` (2026-08-17) and `32688747703` (2026-08-24).
> **The clock stands at 2 of 3; the third is due 2026-08-31 03:17 UTC.** Only a fresh owner
> ruling superseding the 2026-08-24 one could move that — discounting the first run would put
> the clock at **1 of 3** with the third due 2026-09-07. **D3 itself stays deferred
> regardless: nothing here puts `visual-linux` into the release gate, and closing a clock is
> not the same as taking the decision it gates.** `release.yml`'s `push: tags` trigger has **still
> never fired**, and no run green or otherwise has yet shown this gate is **able to go red**.
>
> **Item 1 of the block below is corrected, not deleted.** It said a green 2026-08-24 *"would
> be the second consecutive green scheduled run, and whether the first counts toward R1-D3's
> three remains an open owner question"*. Its first half is now measured fact; its second half
> contradicted both this file's own #374 R1 record and the release plan's live reading, and is
> resolved above.
>
> **3 — The qualification ledger now holds FIVE rows, and the count still lives in exactly one
> place.** Read live at job level at **`2026-08-24T17:03:00Z`**: **five** green `main`
> `JS Unit (Vitest, non-required)` results since and including T0, with **zero** red, **zero**
> missing, **zero** skipped and **zero** cancelled. Row 5 is job **`97247194117`** of run
> `32661056527` (`push` / `31659a5`, PR #414, 18/18), completed **`2026-08-23T19:23:22Z`**.
> **The single authoritative ledger is
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0, *LIVE LEDGER*
> (its post-#414 block).** Do not duplicate its rows here, and do not read a count off this
> paragraph at a later session.
>
> **The ledger's qualification SCOPE is now stated, because 2026-08-24 is the first day the
> broad query and the narrow one disagree.** §6.1 fixes qualification at **`ci.yml`
> (`CI/CD Pipeline`)**. Four `main` runs in the window belong to other workflows — three
> Dependabot `dynamic` update runs (`32676594582`, `32676594619`, `32676594928`, path
> `dynamic/dependabot/dependabot-updates`, one `Dependabot` job each) and the deep gate above
> (`32688747703`, `deep-gate.yml`, seven jobs). **None is a qualification attempt and none may
> be recorded as a `js-unit` job "missing"**: neither workflow declares that job at all —
> `deep-gate.yml` contains zero occurrences of `js-unit` / `JS Unit`. **The broad
> every-workflow API query is kept** as the completeness check that no attempt is hidden; only
> its result is classified rather than tallied straight into the *Missing* row. #415 and #416
> will produce `ci.yml` runs on their **PR branches**, which are not `main` runs and never
> enter the ledger.
>
> **T0 is UNCHANGED, and #414 did not move it.** **T0 = `2026-08-22T17:59:26Z`** — the
> `completed_at` of job **`97070630453`** on `main` run `32589375849`, the post-merge run for
> **Packet C** (#410). The **strict 14-day mark is `2026-09-05T17:59:26Z`**. #414 was
> documentation-only — three files (`docs/ACTIVE_DEVELOPMENT.md`, this file, and
> [`testing_phase3/STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md)) — and changed **no JS test case**: the Vitest
> suite is **13 files / 231 cases** across `b0aa393 → 31659a5`, so owner ruling Q2's restart
> clause never engaged. **No PR's `mergedAt` is T0.**
>
> **What this did NOT change.** **`js-unit` is still non-required** — branch protection was
> re-read live on 2026-08-24 and carries **12** required contexts, with
> `JS Unit (Vitest, non-required)` **absent**; promoting it would add a **13th**, and no
> repository setting was touched. **Q4** and **D2** are still untouched and unauthorized;
> **D4** and the `js-unit` half of **D2** are still **unsigned**, and D2 needs its own separate
> owner signature even once the window closes. **KI-010 and KI-011 remain OPEN.** **NT-4 stays
> CLOSED**, **NT-7** stays open and unexercised, and `Test Inventory Drift` still pins **six**
> surfaces. Testing Phase 4 stays **open** on §7.3 entry criteria 2 and 3.
>
> **The current next action, stated explicitly, because none of it starts itself:**
>
> 1. **Inspect the 2026-08-31 scheduled deep gate ONLY after it executes** — at **job** level,
>    with `visual-linux` confirmed *executed* rather than skipped, never read off the overall
>    green. A green there is the **third** consecutive green scheduled run and closes R1-D3's
>    clock under the reading recorded above; **acting on a closed clock is still a separate
>    owner decision.** Expect scheduler drift of up to an hour — 45 m 52 s on 2026-08-17,
>    48 m 58 s on 2026-08-24.
> 2. **Continue the qualification ledger until `2026-09-05T17:59:26Z`**, in §13.0, at job
>    level, recording any red, missing, skipped or cancelled **`ci.yml`** result. A red
>    **resets the window to zero**.
> 3. **Q4 and D2 remain unsigned pending a separate owner decision**, and D2 needs its own
>    separate owner signature even once the window closes.
> 4. **#415 and #416 are unreviewed and unmerged.** Nothing in this reconciliation touches
>    them; each is an ordinary Dependabot triage.
>
> **This reconciliation changed documentation only** — its diff is exactly six files
> (`docs/release_pipeline/PLANNING.md`, [`testing_phase3/STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md),
> `docs/TESTING_STRATEGY_PLANNING.md`, `docs/DECISIONS.md`, `docs/ACTIVE_DEVELOPMENT.md` and
> this file). No production, test, workflow, package, Vitest-config, inventory-generator,
> generated-inventory, branch-protection or repository-settings file was touched.

> **2026-08-23 (LATEST) — repository state reconciled through PR #413. Phase 3 step 12's
> expansion sequence is still COMPLETE on `main`, `js-unit` is still NOT promoted, and the
> 14-day qualification window is still running with T0 unmoved.**
> `origin/main` is at **`b0aa393`** (PR
> [#413](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/413), the Q6 documentation
> correction, merged **`2026-08-23T18:03:43Z`**), with all **18** checks green on that commit —
> post-merge run
> [`32656837264`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/32656837264),
> **read at job level**, 18 jobs and 18 `success`. The repository has **zero open PRs**.
> **[UPDATED 2026-08-24 — this block carried the `(LATEST)` marker until the block above was
> written; `origin/main` has since moved **one** commit to `31659a5` (#414). Nothing below is
> edited except this annotation. **Three** of its claims are spent, and all three are corrected
> above rather than here: its *"`origin/main` is at `b0aa393`"*; its *"zero open PRs"* — there
> are now **two**, Dependabot #415 and #416; and its **four**-row ledger reading — there are now
> **five** rows, and §13.0's post-#414 block is the only place that count lives. Its
> next-action item **1** is **discharged and half-corrected**: the 2026-08-24 deep gate ran
> (7/7 green at job level, record above), and its clause *"whether the first counts toward
> R1-D3's three remains an open owner question"* is **resolved** above at **2 of 3**.
> Everything else it asserts — T0 and the strict mark, the A → B → C → F shape, Packet D
> dropped and the letter E vacant, NT-4 closed and NT-7 open, the six pinned surfaces,
> `js-unit` non-required at **12** required contexts, Q4 / D2 / D4 unsigned, KI-010 and KI-011
> open, and `push: tags` never fired — was re-checked on 2026-08-24 and still stands.]**
>
> **Two commits landed after the block below, and this block records both.** Neither is a
> step-12 expansion packet; both are documentation-only.
>
> | PR | Commit | Merged (UTC) | Terminal result |
> |---|---|---|---|
> | **#412** | `ca28ec0` | `2026-08-23T12:25:37Z` | **Post-#411 status reconciliation.** Four documentation files: `docs/ACTIVE_DEVELOPMENT.md`, `docs/MASTER_HANDOVER.md`, `docs/TESTING_STRATEGY_PLANNING.md` and [`testing_phase3/STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md). Post-merge run `32639359162`, **18/18 green** at job level. |
> | **#413** | `b0aa393` | `2026-08-23T18:03:43Z` | **Q6 — the stale JS-unit coverage/jsdom claims, corrected.** Exactly **three** tracked files: `docs/TESTING_STRATEGY_PLANNING.md` (the prose sites and the §8.6 rows annotated in place, live reading in a new **§2.1a**), [`testing_phase3/STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) (the Q6 register row and §13.0's ledger row 3), and **`vitest.config.js` — comment-only, no executable configuration changed**. **Zero** files under `static/js/**`; no workflow, dependency, inventory, generated or branch-protection change. Post-merge run `32656837264`, **18/18 green** at job level. |
>
> **Q6 is DISCHARGED.** It shipped as the separate docs-only packet the block below asked for,
> based on `main` @ `ca28ec0` in its own isolated worktree, and every figure was **re-measured**
> rather than carried over: **13 files / 231 cases**, statements **7.8 %** (582 / 7,453), **57**
> files under `static/js` excluding `*.test.js`, **13** with any coverage, **44** at exactly
> **0 %**, and **5** test files carrying the jsdom pragma. The superseded **`9 of 57` / `5.6 %`**
> figure is the **2026-08-15** reading of run `31856035853` and is **preserved as that record**
> — do not quote it as current. `vitest.config.js`'s comment now quotes **no** module counts at
> all, so it cannot rot again.
>
> **T0 is UNCHANGED, and neither #412 nor #413 moved it.**
> **T0 = `2026-08-22T17:59:26Z`** — the `completed_at` of job **`97070630453`**
> (`JS Unit (Vitest, non-required)`) on `main` run `32589375849`, the post-merge run for
> **Packet C** (#410). The **strict 14-day mark is `2026-09-05T17:59:26Z`**. Both #412 and #413
> are documentation-only and changed **no JS test case** — the Vitest suite is **13 files / 231
> cases** across `2c95bae → ca28ec0 → b0aa393` — so owner ruling Q2's restart clause never
> engaged. **No PR's `mergedAt` is T0**, and neither is any workflow-level timestamp.
>
> **The qualification ledger now holds FOUR rows, and it lives in exactly one place.** Read live
> at job level on **2026-08-23 after #413**: **four** green `main` `JS Unit (Vitest,
> non-required)` results since and including T0, with **zero** red, **zero** missing, **zero**
> skipped and **zero** cancelled, and **no `schedule`-event run** in the window — all four are
> `push`. A superset query (every workflow on `main` from `2026-08-22T17:00:00Z`, deliberately
> earlier than T0) returned exactly those four runs, so the ledger omits nothing. **The single
> authoritative ledger is
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0, *LIVE LEDGER*
> (its post-#413 block).** Do not duplicate its rows here, and do not read a count off this
> paragraph at a later session.
>
> **What this did NOT change.** **`js-unit` is still non-required** — branch protection was
> re-read live on 2026-08-23 and carries **12** required contexts, with
> `JS Unit (Vitest, non-required)` **absent**; promoting it would add a **13th**, and no
> repository setting was touched. **Q4** (the `(non-required)` rename that must happen *before*
> promotion or be consciously forgone) and **D2** are still untouched and unauthorized; **D4**
> and the `js-unit` half of **D2** are still **unsigned**. **KI-010 and KI-011 remain OPEN.**
> **NT-4 stays CLOSED** by measurement and **NT-7** stays open and unexercised.
> `Test Inventory Drift` still pins **six** surfaces. Testing Phase 4 stays **open**,
> `release.yml`'s `push: tags` trigger has **still never fired**, and the next scheduled
> deep-gate run is still **2026-08-24** — **nothing about it is claimed anywhere yet.**
>
> **The current next action, stated explicitly, because none of it starts itself:**
>
> 1. **Inspect the 2026-08-24 scheduled deep gate ONLY after it executes** — at **job** level,
>    with `visual-linux` confirmed *executed* rather than skipped, never read off the overall
>    green. Expect a scheduler delay of up to an hour; the 2026-08-17 run started 45m52s late.
>    A green result there **would** be the second consecutive green scheduled run, and whether
>    the first counts toward R1-D3's three remains an **open owner question** — but nothing is
>    claimed until it has run.
> 2. **Continue the qualification ledger until `2026-09-05T17:59:26Z`**, in §13.0, at job level,
>    recording any red, missing, skipped or cancelled result. A red **resets the window to
>    zero**.
> 3. **Q4 and D2 remain unsigned pending a separate owner decision**, and D2 needs its own
>    separate owner signature even once the window closes — the expansion packets confer none.
>
> **This reconciliation changed documentation only** — its diff is exactly three files
> ([`testing_phase3/STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md), this file and `docs/ACTIVE_DEVELOPMENT.md`).
> No production, test, workflow, package, Vitest-config, inventory-generator,
> generated-inventory, branch-protection or repository-settings file was touched.

> **2026-08-23 — Phase 3 step 12's expansion sequence is COMPLETE on `main`: Packets
> A, B, C and F are all MERGED. `js-unit` is still NOT promoted, and the 14-day qualification
> window is running.**
> `origin/main` is at **`2c95bae`** (PR
> [#411](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/411), Packet F, merged
> **`2026-08-22T21:52:14Z`**), with all **18** checks green on that commit — post-merge run
> [`32600832091`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/32600832091),
> **read at job level**, 18 jobs and 18 `success`. The repository has **zero open PRs**.
> **[UPDATED 2026-08-23 — this block carried the `(LATEST)` marker until the block above was
> written. `origin/main` has since moved **two** commits to `b0aa393` (#412 `ca28ec0`, then
> #413 `b0aa393`), so its *“`origin/main` is at `2c95bae`”* and its *“zero open PRs”* are the
> reading of their own moment. Nothing below is edited except this annotation. **Two** of its
> claims are spent, and both are corrected above rather than here: its **two**-row ledger
> reading of `2026-08-23T10:11:56Z` — there are now **four** rows, and §13.0 is the only place
> that count lives — and its next-action item **1, “Q6 is a separate correction packet”**, which
> is **DISCHARGED** by #413. Everything else it asserts — T0 and the strict mark, the
> A → B → C → F shape, Packet D dropped and the letter E vacant, NT-4 closed and NT-7 open, the
> six pinned surfaces, `js-unit` non-required at **12** required contexts, Q4 / D2 / D4
> unsigned, KI-010 and KI-011 open, and the 2026-08-24 deep gate — was re-checked on 2026-08-23
> and still stands.]**
>
> **Nine commits landed after the block below, and this block records all of them.** Only **two**
> are step-12 packets; the other seven are the Packet-B KI follow-up (#407, `f3b9313`), the two
> npm-audit enforcement steps (#405 `f252f5f`, and **#409 `a937116`, which took required contexts
> 11 → 12**), and four Dependabot bumps (#395 `d6da70b`, #396 `f972373`, #397 `924e363`,
> #408 `b52df68`). None is left unrecorded. The two that matter here:
>
> | PR | Commit | Merged (UTC) | Terminal result |
> |---|---|---|---|
> | **#410** | `9cb6cdc` | `2026-08-22T17:59:03Z` | **Packet C — `exercises.js`.** Test-only: one new file, `static/js/modules/__tests__/exercises.test.js`. Post-merge run `32589375849`, **18/18 green** at job level. This was the **final expansion packet**, so it — not #411 — started the qualification clock. |
> | **#411** | `2c95bae` | `2026-08-22T21:52:14Z` | **Packet F — Vitest inventory + drift enforcement.** Seven tracked files: `scripts/generate_test_inventory.py` (+1 collector, `SCHEMA_VERSION` 1→2), a new `tests/test_vitest_inventory_contracts.py`, both regenerated `docs/test_inventory/` artifacts, `docs/ai_workflow/QUALITY_GATE.md`, `.claude/rules/testing.md`, and the step-12 packet document. **Zero** files under `static/js/**`, `.github/workflows/**` or `scripts/release_gate.py`; **no branch-protection or repository-setting change**. Post-merge run `32600832091`, **18/18 green** at job level. |
>
> **The step-12 sequence, stated so the shape is not re-derived.** It is **A → B → C → F**, and all
> four are now on `main` — **A** (shipped inside the Gate 0 PR
> [#387](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/387), `9e5997a`), **B** (#406,
> `987588a`), **C** (#410, `9cb6cdc`), **F** (#411, `2c95bae`).
> **Packet D is DROPPED**, closed unstarted by owner ruling Q3 (`backup-center.js` is not covered by
> step 12, and its 0 % coverage is an accepted recorded gap). **The letter E is deliberately vacant
> in step 12** — `testing_phase3/PLANNING.md` keeps "Packet E" for step 11's restore-path fuzz, and
> reusing the letter would recreate the collision the 2026-08-15 relabel removed. Neither is leftover
> work; do not queue either.
>
> **T0 is established and it did NOT move when Packet F merged.**
> **T0 = `2026-08-22T17:59:26Z`** — the `completed_at` of job **`97070630453`**
> (`JS Unit (Vitest, non-required)`) on `main` run `32589375849`, the post-merge run for **Packet C**.
> The **strict 14-day mark is `2026-09-05T17:59:26Z`**. Packet F changed **no JS test case** — the
> Vitest suite is **13 files / 231 cases** on both sides of `2c95bae` — so owner ruling Q2's restart
> clause never engaged, and a required predecessor is explicitly allowed to land inside the window.
> **#411's own `mergedAt` is not T0**, and neither is any workflow-level timestamp.
>
> **The qualification-window ledger, at job level, read `2026-08-23T10:11:56Z`:** **two** `main`
> `JS Unit (Vitest, non-required)` results since and including T0 — `97070630453` (`success`) and
> `97098730892` (`success`, `2026-08-22T21:52:42Z`) — with **zero** red, **zero** missing, **zero**
> skipped and **zero** cancelled. A superset query — every workflow on `main` from
> `2026-08-22T17:00:00Z`, deliberately earlier than T0 — returned exactly those two runs, so the
> ledger omits nothing.
> The ledger lives in **one place** and is **extended, never restated from memory**:
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) **§13.0**, *LIVE LEDGER*. Do not
> duplicate its rows here.
>
> **NT-4 is CLOSED, by measurement.** Packet F's one remaining unmeasured cross-platform assumption —
> that Linux and Windows agree on `vitest list --json`'s sorted identity list — was taken by the PR's
> ubuntu `Test Inventory Drift` job **`97094899990`** (run `32599231895`, runner label
> `ubuntu-latest`, conclusion `success`, `2026-08-22T21:19:58Z`), whose *"Check committed inventory
> against a fresh Linux regeneration"* step passed against a Windows-generated artifact. It may now be
> written up as measured. **NT-7 (`describe.each`) remains open and unexercised.**
> [2026-11 note: closed. `static/js/modules/__tests__/toast.test.js:589,:625` use `describe.each`; the runtime-collected inventory lists the expanded rows (`TEST_INVENTORY.json:1237-1249`, `B43-error` ... `B43-warning`); #511 (`72ad8b6d`) pinned the collector to runtime collection. The evidence that `vitest list` expands `.each` is indirect (inventory rows), not a fresh run.]
>
> **`Test Inventory Drift` now pins SIX surfaces, not five.** The sixth is per-file Vitest case counts
> **plus every case's identity** — the only surface pinning identities rather than counts, because a
> renamed case moves no count. The practical consequence, which reverses the rule Packets A–C ran
> under: **from `2c95bae` onward, adding, removing, renaming, `.skip`-ing or `.todo`-ing any
> `static/js/**/*.test.js` case trips a required check and must ship a regenerated
> `docs/test_inventory/` artifact in the same PR.** `js-unit`'s own pass/fail still gates nothing.
>
> **What this did NOT change.** **`js-unit` is still non-required** — branch protection was re-read
> live on 2026-08-23 and carries **12** required contexts, with `JS Unit (Vitest, non-required)`
> **absent**; promoting it would add a **13th**, and no repository setting was touched by either
> packet. **Q4** (the `(non-required)` rename that must happen *before* promotion or be consciously
> forgone), **Q6**, and **D2** are all still untouched and unauthorized; **D4** and the `js-unit`
> half of **D2** are still **unsigned**. **KI-010 and KI-011 remain OPEN** — neither packet fixed
> either. Testing Phase 4 stays **open**, `release.yml`'s `push: tags` trigger has **still never
> fired**, and the next scheduled deep-gate run is still **2026-08-24**.
>
> **The current next action, stated explicitly, because none of it starts itself:**
>
> 1. **Q6 is a separate correction packet** — the stale coverage/jsdom prose in
>    `STEP12_JS_UNIT_GATE0.md` §1. It is **not** folded into any reconciliation and needs its own
>    authorization.
> 2. **Inspect the 2026-08-24 scheduled deep gate after it executes** — at **job** level, with
>    `visual-linux` confirmed *executed* rather than skipped, never off the overall green. Expect a
>    scheduler delay of up to an hour; the 2026-08-17 run started 45m52s late. It is the **second**
>    consecutive green scheduled run, and whether the first counts toward R1-D3's three remains an
>    **open owner question**.
> 3. **Continue the qualification ledger until `2026-09-05T17:59:26Z`**, in §13.0, at job level,
>    recording any red, missing, skipped or cancelled result. A red **resets the window to zero**.
> 4. **Q4 and D2 remain unsigned until then**, and D2 needs its own separate owner signature even
>    once the window closes — the expansion packets confer none.
>
> **This reconciliation changed documentation only.** No production, test, workflow, package,
> Vitest-config, inventory-generator, generated-inventory, branch-protection or repository-settings
> file was touched.

> **2026-08-22 — Phase 3 step 12 Packet B is MERGED; two toast defects are now
> registered as open Known Issues.**
> **[This block carried the `(LATEST)` marker until 2026-08-23; the block above is now the latest.
> Its *"`origin/main` is at `987588a`"* went stale as **nine** further commits landed — #407
> (`f3b9313`), #405 (`f252f5f`), Dependabot #395 (`d6da70b`), #409 (`a937116`), #396 (`f972373`),
> #397 (`924e363`), #408 (`b52df68`), then #410 (`9cb6cdc`) and #411 (`2c95bae`). Nothing in it is
> edited except the annotation below. Its Packet-B facts, its KI-010/KI-011 rows and its
> `toast.js`-unchanged proof are all still accurate and are not re-derived above.]**
> `origin/main` is at **`987588a`** (PR
> [#406](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/406), merged 2026-08-22
> local — `2026-08-21T23:10:23Z`, which is how GitHub lists it),
> with all **18** checks green on that commit (post-merge run `32535888704`).
>
> **Packet B shipped as a pure characterization packet.** It added exactly one file,
> `static/js/modules/__tests__/toast.test.js`, with **47 cases (B1–B45)**, taking the Vitest
> suite from **11 files / 155 cases to 12 files / 202**. **No production JavaScript changed** —
> `static/js/modules/toast.js` is identical across the merge by git object id (`42863b46` on
> both sides — asserted through git’s normalisation, never a raw byte compare, per §10.12).
> `package.json`, `vitest.config.js`, the CI workflow and the test inventory are untouched,
> and the job is still
> named `JS Unit (Vitest, non-required)`, so `js-unit` remains **non-required**. The full
> execution record — the 47-case matrix, the 32-row mutation run, the coverage movement and
> the three harness defects found along the way — is
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §10, and is **not**
> duplicated here.
>
> **Two real production defects were measured, pinned, and left OPEN.** Characterization is not
> mitigation, so both are now rows in
> [`UI_SCENARIOS_GAP_ANALYSIS.md`](../../../UI_SCENARIOS_GAP_ANALYSIS.md) §0:
>
> | Row | Defect | Status |
> |---|---|---|
> | **KI-010** | `showToast('error', true)` — a legacy two-argument call whose message equals a type word renders body text `"true"` and swallows the intended message. **8** live two-argument call sites carry the collision-capable shape, plus **5** in the one-argument form; one server-copy change from reachable. | **Open** — `B45` pins the *defective* output, so a fix must invert it |
> | **KI-011** | Any later toast clears `toastBody.innerHTML` and removes the still-live "Activate for Plan tab" action button. Reachable when the immediate history refresh in `volume-splitter.js` fails and emits an error toast. | **Open** — `B30–B35` are deliberately placement-neutral, so they neither fix nor mitigate it; no fixed-behavior regression test exists yet |
>
> KI-004's stale `templates/base.html:228` citation is corrected to `:236` in the same
> documentation-only follow-up.
>
> **What this did NOT change.** **Packet C**, **Packet F**, promotion of `js-unit`
> (**Q4** / **D2**) and **Q6** are all still unstarted and each still needs its own owner
> confirmation.
> **[UPDATED 2026-08-23 — the first half of that sentence is now FALSE and is annotated, not
> rewritten. **Packet C MERGED** as #410 (`9cb6cdc`) and **Packet F MERGED** as #411 (`2c95bae`),
> each on its own separate owner confirmation, exactly as this sentence required. **The second half
> stands unchanged: `js-unit` promotion (Q4 / D2) and Q6 are still unstarted and still need their
> own owner confirmation**, and D4 plus the `js-unit` half of D2 are still unsigned. True as written
> on 2026-08-22.]**
> **D4** and the `js-unit` half of **D2** remain unsigned. Neither toast defect is
> fixed. **This KI follow-up** — a packet separate from Packet B — changed **documentation only**:
> [`UI_SCENARIOS_GAP_ANALYSIS.md`](../../../UI_SCENARIOS_GAP_ANALYSIS.md),
> [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) and this file, and nothing
> else. Packet B itself added the one test file named above.

> **2026-08-21 — Testing Strategy D7 is SIGNED and the auto-backup
> recovery procedure is published in [`README.md`](../../../../README.md).**
> **[This block carried the `(LATEST)` marker until 2026-08-22; the block above is now the
> latest. Its *"`origin/main` is at `4d53487`"* went stale two commits later — #404
> (`0984d2e`) first, then #406 (`987588a`). Nothing in it is edited. Two of its "what this
> did NOT change" items were re-checked when the block above was written and are still true:
> D4 and the `js-unit` half of D2 remain unsigned. The rest of that list was not re-measured
> here and is left as written.]**
> `origin/main` is at **`4d53487`** (PR #403, merged 2026-08-21), with all **18**
> checks green on that commit. The block below was written as #403's own head and
> therefore names `1f9c05a` as `origin/main`; that was true when it was written
> and became false the moment it merged.
>
> **The owner signed D7 exactly as recommended:** retain the "no in-app restore"
> stance for the startup database snapshots, and publish the already-reviewed
> manual recovery procedure in `README.md`. The ruling, the scope it authorized,
> and the three wording deltas from the reviewed draft are recorded in
> [`TESTING_STRATEGY_PLANNING.md`](../../../TESTING_STRATEGY_PLANNING.md) **§8.1d**.
>
> **This closes the "`README.md` is untouched" claim that every status block
> below repeats.** The draft had been committed, labelled, inside
> [`finding1_residual/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md) precisely
> because landing it *was* the D7 action; the signature is what released it. That
> planning document is annotated in place rather than rewritten — its
> "not landed" statements were correct when written.
>
> **Every recovery instruction was re-verified against the implementation before
> landing**, not carried over on the strength of the earlier review:
> `utils/auto_backup.py` (`AUTO_BACKUP_KEEP = 7`; the `< 100` skip counts
> `exercises` and returns at `:66`, *before* `_rotate()` at `:80`, so a skipped
> snapshot rotates nothing), `utils/database.py` (`FLASK_DEBUG` defaults to `'1'`
> at `:88`, so a real launcher run is `journal_mode = DELETE` and has a
> `-journal` sidecar; the corruption path unlinks `-wal`/`-shm` *before* renaming
> to `database.db.corrupted_<timestamp>`), `utils/runtime_paths.py` +
> `utils/config.py` (all four snapshot-folder rows, and `DB_FILE` outranking
> `HT_RUNTIME_DIR`), `utils/runtime_migration.py` (the legacy `data\auto_backup\`
> set is copied, never moved), `utils/program_backup.py` (`restore_backup()`
> runs `DELETE FROM workout_log`), `utils/schema_registry.py` (`exercises` is
> absent from `OWNED_TABLES_DROP_ORDER`) and `app.py` (`create_startup_backup()`
> runs before the erase, and is skipped only on a freshly seeded first launch).
>
> **Documentation only.** No Python, JavaScript, workflow, schema, test,
> inventory, dependency or generated file changed; the test inventory is
> byte-identical and `scripts/generate_test_inventory.py --check` is clean.
>
> **What this did NOT change.** Testing Strategy **D4 remains unsigned**, as does
> the `js-unit` half of **D2**. Testing Phase 4 stays **open**, `release.yml`'s
> `push: tags` trigger has **still never fired**, and the next scheduled
> deep-gate run is still **2026-08-24**. The `scan_export_bounds()` numeric
> `min > max` behavior decision and the `utils/rep_range_integrity.py` docstring
> correction are both still open and still unauthorized. `needs:` and job-level
> `continue-on-error:` remain **unmeasured** and unauthorized. Dependabot PRs
> **#395–#397** were not touched. The in-app "nothing tells the user a quarantine
> happened" gap is recorded as needing its own decision and was deliberately
> **not** folded into D7.

> **2026-08-21 — post-merge reconciliation through PR #402.**
> **[This block carried the `(LATEST)` marker until later on 2026-08-21; the
> block above is now the latest. It shipped as #403 (`4d53487`), so its own
> `origin/main is at 1f9c05a` became stale on merge. Nothing in it is edited
> except the annotations marked `[UPDATED 2026-08-21]`.]**
> `origin/main` is at **`1f9c05a`**, with all **18** checks green on that commit.
> Two PRs merged after the block below was written; that block *is* #401, so it
> could not record either of them.
>
> | PR | Commit | Terminal result |
> |---|---|---|
> | **#401** | `96b3ef2` | Docs only — the post-#400 reconciliation, which is the block immediately below. |
> | **#402** | `1f9c05a` | Tests only, shipped as squash **`1f9c05a`**. Bars a job-level `if:` on the five `deep-gate.yml` jobs that accepted one unmeasured. Changed `tests/test_release_workflow_contracts.py` plus the two generated inventory files and nothing else. |
>
> **The five-job gap the block below records as open is CLOSED.** `full-e2e`,
> `first-install`, `empty-schema`, `old-db-migration` and `dependency-health` are
> now contract-pinned against **any** job-level `if:` key. The key alone is the
> violation — `^    if:` matched against the comment-stripped job block, so a
> value on the next line, or a tab after the colon, is caught as well as the
> ordinary `if: ${{ false }}`; the value is captured only for the failure
> message. A companion census test pins the job **ids**, because the pre-existing
> `== 7` vacuity floor reds on a job *added* but stays green on one *renamed*.
>
> **`visual-linux` remains the one deliberately conditional job**, unchanged by
> #402. Its condition is still pinned by #400 as the exact set of disjuncts
> `{github.event_name == 'schedule', inputs.run_visual}` — matched as
> `if: ${{ … }}`, split on `||`, with `&&` barred by name because a scheduled
> event carries no inputs. **`frozen-windows` keeps its prior unconditional
> protection** from the `PACKAGED_CALLERS` delegation contract and
> `test_the_weekly_gate_still_smokes_a_real_bootloader_on_windows`; #402 reads its
> job id back out of `PACKAGED_CALLERS` rather than repeating it, so the two
> classifications cannot drift apart.
>
> **#402 changed no workflow and no runtime behavior.**
> `.github/workflows/` is byte-identical to the commit before it; `deep-gate.yml`
> was mutated only inside an isolated worktree and restored. No production file,
> schema, API shape, response contract or calculation is involved.
>
> **Inventory after #402:** six collected nodes added —
> `tests/test_release_workflow_contracts.py` **44 → 50**, deterministic total
> **2740 → 2746**; file counts unchanged at **123** deterministic files and
> **124** pytest files. Regenerated by the generator, never hand-edited. Do not
> restate these anywhere — read them from
> [`test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md).
>
> **Mutation evidence.** `if: ${{ false }}` inserted after each of the five jobs'
> `name:` key was a **false green before this packet** — all five arms, and all
> five applied at once, left every contract the file then held passing. Each is
> now killed individually by its own parametrized arm, so the failing node id
> names the offending job.
>
> **Identified during #402, not established as defects and not authorized.**
> `needs:` and a job-level `continue-on-error:` are two further shapes that could
> stop one of these five jobs from gating. Neither is barred, **and neither has
> been measured** — they are named so they are not lost, not recorded as known
> false greens. Each needs its own mutation proof and its own separately
> authorized packet before anything is claimed about it.
>
> **Unchanged by #402.** Testing Strategy **D4 and D7 remain unsigned**,
> `README.md` is still untouched,
> **[UPDATED 2026-08-21 — D7 is now SIGNED and `README.md` now carries the
> recovery section; see `TESTING_STRATEGY_PLANNING.md` §8.1d. D4 and the rest
> of this sentence are unchanged.]** Testing Phase 4 stays **open**, `release.yml`'s
> `push: tags` trigger has **still never fired**, the next scheduled deep-gate run
> is still **2026-08-24**, and the `schedule` trigger itself remains the one
> unproven part of this workflow. The `scan_export_bounds()` numeric `min > max`
> behavior decision and the `utils/rep_range_integrity.py` docstring correction
> are both still open and still unauthorized; #402 took neither.

> **2026-08-20 — post-merge reconciliation through PR #400.**
> **[This block carried the `(LATEST)` marker until 2026-08-21; the block above
> is now the latest. Nothing in it is edited except the annotations marked
> `[UPDATED 2026-08-21]`.]** Four PRs
> merged on 2026-08-20 and no status surface recorded any of them; this block is
> that record, and the claims they falsified are annotated in place below rather
> than deleted. `origin/main` is at **`81771d1`**, with all **18** checks green on
> that commit. **[UPDATED 2026-08-21 — this block shipped as #401 (`96b3ef2`),
> and `origin/main` has since moved to `1f9c05a` (#402). The SHA above was
> correct when written and is kept as written.]**
>
> | PR | Commit | Terminal result |
> |---|---|---|
> | **#393** | `eff4362` | **Register rows X11, X12 and X13 are RESOLVED.** Three WCAG 4.1.2 Name/Role/Value defects, all fixed by attribute alone: `/progression`'s `#exerciseSelect` is named from its visible `<h4>`, all 18 `/volume_splitter` muscle sliders from their `.muscle-name` span, and the prohibited `aria-label` was dropped from `/workout_log`'s role-less `.btn-group`. `select-name`, `label` and `aria-prohibited-attr` no longer appear in `AXE_REGISTER` at all. **No `color-contrast` count moved and no baseline was regenerated.** One new row, **X16**, was recorded in the same packet — the post-Calculate `/volume_splitter` results wrapper, documented and **deliberately not registered**. |
> | **#394** | `c208745` | **The FINDING-1 residual is closed at both of its user-visible surfaces.** A poisoned rep range now names the routine and exercise that must be repaired instead of producing a bare 500, and repair through the Plan editor works whichever rep column is edited first. New read-only `utils/rep_range_integrity.py`, wired into four routes plus the `update_exercise` sibling read. **No calculation file, schema, HTTP status code or JSON envelope key changed** — the six raising sites still raise, and site 7's silent wrong number is still unfixed. |
> | **#399** | `280c211` | Tests only. Closed **seven** false-green shapes in the deep-gate / release workflow contract surface, proven by **13 mutation arms — all 13 missed before the change**. Its squash subject says "five"; the packet grew past that count during the work and the subject was never rewritten, so read the enumerated list in that commit's own body, which is seven. History is not being rewritten to fix it. |
> | **#400** | `81771d1` | Tests only. Closed the **two** shapes #399 named and did not reach: `visual-linux`'s `schedule` disjunct (a `schedule` event carries **no `inputs` at all**, so deleting that disjunct leaves a weekly run that skips its visual comparison and still reports green), and `steps()` answering a 4→6-space reindent with `[]` instead of an error. **A whole-file reindent is a semantic no-op that silently empties an indentation-pinned parser** — three of the four workflows stayed fully green under it, and the fourth was caught only by dict-lookup `KeyError`s, never by the loops. |
>
> **Deep-gate contract status, stated precisely, because the numbers disagree.**
> `deep-gate.yml` declares **seven** jobs. Exactly **two** are pinned against a
> job-level `if:` — `frozen-windows` (#399) and `visual-linux` (#400, which pins
> the exact *set of disjuncts* rather than a string). The other **five** —
> `full-e2e`, `first-install`, `empty-schema`, `old-db-migration` and
> `dependency-health` — still accept a job-level `if:` unmeasured. **That is
> five, not the "six" #400's own body states**; re-derived 2026-08-20 by listing
> the file's job keys and grepping `tests/test_release_workflow_contracts.py` for
> each name. Pinning them is a **future packet, deliberately not taken here**, and
> it is a *newly identified* gap — not a leftover from the shape set #399 and #400
> closed.
> **[UPDATED 2026-08-21 — the "future packet" sentence is SUPERSEDED. #402
> (`1f9c05a`) pinned all five against any job-level `if:` key. The count of five,
> and the reason it is five rather than six, were correct and are what #402
> implemented. See the `(LATEST)` block above.]**
>
> **Inventory after #400:** **2740** deterministic pytest nodes across **123**
> files, **124** pytest files in total; `tests/test_release_workflow_contracts.py`
> is **44** and the new `tests/test_rep_range_integrity.py` is **48**.
> **[UPDATED 2026-08-21]** — superseded by #402: **2746** nodes and **50** in that
> contract file; **123**/**124** and the `test_rep_range_integrity.py` figure are
> unchanged. Do not
> restate these anywhere — read them from
> [`test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md).
>
> **What these four did NOT change.** Testing Strategy **D4 and D7 remain
> unsigned** and **`README.md` is untouched**
> **[UPDATED 2026-08-21 — both halves are now false: D7 is SIGNED and the
> recovery section landed in `README.md`, `TESTING_STRATEGY_PLANNING.md`
> §8.1d. True as written for #393/#394/#399/#400.]**: #394 states in its own body that
> landing the recovery section *is* the D7 action, so it deliberately left both
> alone and committed the procedure as a labelled draft inside
> [`finding1_residual/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/finding1_residual/PLANNING.md). Testing
> Phase 4 stays **open**, `release.yml`'s `push: tags` trigger has **still never
> fired**, and the next scheduled deep-gate run is still **2026-08-24**.

> **2026-08-14 — the release/tag pipeline SHIPPED as Packet R1 (#374).**
> *(Every bare "R1" in this block means **#374**, not the deep-gate mutation probes of
> [#455](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/455) — see the naming key above.)*
> **[This block carried the `(LATEST)` marker until 2026-08-20; the block above
> is now the latest. Nothing else in it is edited.]** This
> supersedes, as current state, every claim below that "the release/tag half of
> Testing Phase 4" remains deferred. Design record, council and residuals:
> [`release_pipeline/PLANNING.md`](../../../release_pipeline/PLANNING.md); owner decisions:
> [`DECISIONS.md`](../../../DECISIONS.md) **ADR-007** (R1-D1 … R1-D6); manual layer:
> [`RELEASE_CHECKLIST.md`](../../../RELEASE_CHECKLIST.md).
>
> **What landed.** `.github/workflows/release.yml` — `push: tags: ['v*']` plus a
> `workflow_dispatch` carrying one `dry_run` input — runs five blocking jobs and a
> fan-in gate: `version-guard` (exact `v<APP_VERSION>`, both version sources),
> `ci-provenance` (the 11 protected contexts **plus** `Visual Regression (Windows
> baselines)` must already have concluded success on the tagged SHA),
> `packaged-windows`, `first-install` and `old-db-migration`. The decision logic
> lives in `scripts/release_gate.py` rather than inline shell so it can be unit
> tested. The frozen build moved into `.github/workflows/_packaged-windows.yml`, a
> `workflow_call` reusable workflow that `ci.yml` now calls — one definition, two
> callers, per F5-8. *(**Superseded by Packet R2-b**, which added `deep-gate.yml`'s
> `frozen-windows` as the third caller: one definition, **three** callers, and no
> inline copy left anywhere. The R1-era count above is kept as the record of what
> R1 itself shipped.)*
>
> **Merged as #374 → `5222db2`; the post-merge dry-run PASSED.** Main's CI on that
> SHA settled at 18 check-runs all `success`, and `release.yml` was then dispatched
> against `main` with `dry_run: true` —
> [run 31840756293](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/31840756293),
> conclusion `success`, all six jobs green. The logs were **read, not trusted**:
> provenance reported `all 12 expected check-runs succeeded` with a per-name table of
> ids and URLs, version-guard reported `versions agree at 3.0.1, tag v3.0.1 not yet
> published`, the fan-in named all five job ids, both smokes returned real 200s, and
> the provenance job's token banner showed `Checks: read, Contents: read,
> Metadata: read` and nothing more.
>
> **What this does NOT establish — do not report it as validated.** *No release tag
> has been created and none will be by this packet.* The `push: tags` trigger has
> **never fired**; what ran was a `workflow_dispatch` against a branch (owner option
> (c)). The tag path, the tag-identity comparison and the on-`main` ancestry check
> are all still unexecuted. The
> first genuine release tag is also the first execution of the trigger path, and
> `RELEASE_CHECKLIST.md` step 1 — confirm a run exists — is the only compensation,
> because a trigger that never fires reports nothing and no
> gate can detect its own absence. **Testing Phase 4 remains OPEN**: §7.3 entry
> criteria 2 and 3 are unmet (no visual job executes in the release gate; the fan-in
> is proven by contract test, not by a deliberately reddened dry run).
>
> **Nothing here bears on the weekly scheduled deep gate.** `deep-gate.yml` was not
> touched by R1, deliberately — a scheduled workflow runs the default branch's HEAD copy
> of its own file, so an edit before **2026-08-17 03:17 UTC** would mean that run
> validates something other than what shipped. **[UPDATED 2026-08-17 — the cron fired; run 31993105305, 7/7 green]** The deep gate remains
> *implemented but not runtime-validated*; its runbook below is unchanged **except for a
> superseding warning added 2026-08-16** — the `gh` commands themselves are byte-identical,
> but the target Monday moved from 2026-08-17 to 2026-08-24. Read that warning first.
>
> **[UPDATED 2026-08-15 — one narrow exception was taken.]** **Packet R2-a** split the
> `old-db-migration` HTTP assertion in `deep-gate.yml` under an explicit owner exception
> to that freeze: in the combined `[ ... ] && [ ... ]` form a non-200 on `/` fell through
> to the schema assertions and the job reported success, so the first authoritative
> scheduled run would have executed a job that could not fail on a broken landing page.
> **Only that assertion and an adjacent comment changed** — no job composition, runner,
> step order, schedule, `visual-linux` or compare-mode behavior, and no baseline.
> Converting `frozen-windows` to the reusable workflow is **Packet R2-b**, implemented
> 2026-08-15 as PR **#388**: `deep-gate.yml`'s `frozen-windows`
> becomes `uses: ./.github/workflows/_packaged-windows.yml`, giving that build one
> definition and three callers (`ci.yml`, `release.yml`, `deep-gate.yml`) with no copy
> left. It was **held from merge** for the reason in the paragraph above; that hold was
> **waived by explicit owner override on 2026-08-16** and #388 merged ahead of the
> scheduled run. The six-row checklist and the full cost of the waiver are in
> [`release_pipeline/PLANNING.md`](../../../release_pipeline/PLANNING.md) § Packet R2-b →
> *Hold discharged by owner override*. **No `schedule`-event deep-gate run had ever
> executed as of the 2026-08-16 merge** — the first one fired 2026-08-17; see the
> RESOLVED paragraph below.
>
> **What the override forfeited, in one line:** the 2026-08-17 03:17 UTC scheduled run is
> permanently spent as clean first-execution evidence of the *shipped* deep gate, because
> a scheduled workflow runs the default branch's HEAD copy of itself and that copy is now
> R2-b's. The substitute is `workflow_dispatch`
> [31970872927](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/31970872927)
> on `main` @ `d583225`, `run_visual=true visual_mode=compare`, 2026-08-16T20:33:14Z →
> 20:51:03Z: **7/7 jobs success**, read individually, `visual-linux` **executed not
> skipped**, with `Assert compare mode wrote no baseline` passing and the generate-upload
> step skipped. That validates the seven job **bodies** and says **nothing** about the
> `schedule` trigger — a dispatch never can.
>
> **RESOLVED 2026-08-17: the cron fired, for the first time ever.** Run
> [31993105305](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/31993105305),
> event `schedule`, SHA `63b206e`, **7/7 jobs success** read individually, `visual-linux`
> **executed** with compare proven at step level. It ran R2-b's file, so it is still not
> evidence about the *held* file — that is forfeited for good — but it does establish the
> `schedule` trigger, and the deep gate as it now exists. **The weekly gate is no longer
> "unvalidated at runtime".** That one run started **45m52s** after its 03:17Z cron
> (04:02:52Z) — a single observation, not a bound; GitHub gives scheduled workflows no
> delivery guarantee. Do not read a late run as a missed one. 2026-08-24 is now simply the
> **second** consecutive green scheduled run, which is what R1-D3's three-run clock needs.
> Judge it at job level with `visual-linux` confirmed executed — never off the overall
> green. Full record: [`release_pipeline/PLANNING.md`](../../../release_pipeline/PLANNING.md)
> § The first `schedule`-event run.
>
> **R-10 is now DISCHARGED.** It said the converted job had never executed *as a `uses:`
> job*, since `workflow_dispatch` needs the file on the default branch. That first
> post-merge dispatch has now run:
> [31972476567](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/31972476567)
> on `main` @ `949b15e`, **7/7 jobs success**, the packaged job reported under its composite
> name `Frozen executable (real bootloader, Windows) / Build and smoke` and running the real
> `--mode bootloader` smoke. It was dispatched with `run_visual=true visual_mode=compare`,
> so `visual-linux` executed too and wrote no baseline. **It remains a dispatch and proves
> nothing about the `schedule` trigger.**
>
> **Two things R2-b still does not establish.** The B9 `concurrency:` decision for
> `deep-gate.yml` is untouched (**R-11**).
> `_packaged-windows.yml` uploads no build artifact, so all three callers discard `dist/`
> (**R-12**). Separately, the deep-gate smoke moves from the script's default port **5000**
> to **`--port 5123`** — a deliberate change, not preserved behavior.
>
> **Also deferred, unchanged:** R1-D3 (`visual-linux` in the release gate — revisit
> after three consecutive green **scheduled** runs; **one has now occurred**
> (2026-08-17, green). Whether it counts toward the three is an **open owner
> question** — it ran R2-b's file rather than the pre-#388 one. Measure the count,
> per ADR-007),
> R1-D4 (promoting
> `Packaged Smoke (Windows bootloader, non-required) / Build and smoke` after 10 green
> runs under that **composite** name), R1-D5 (booting the frozen executable against a
> historical-schema database).

> **2026-08-14 — TESTING STRATEGY PHASE 2 IS COMPLETE.** All packets
> are on `origin/main` at `f627161`. Five further PRs merged after `fbb76f5`:
>
> | PR | Terminal result |
> |---|---|
> | **#364** | `ebfa716` — **Packet E.** Register row **X1** closed. `aria-invalid` is now set and cleared on invalid required controls; on `#exercise` it lands on the `.wpdd-button`, because the native select it replaces is `aria-hidden="true"`. Shipped under a **named Decision-4 carve-out**: the defect was established by inspection, since no honest test can demand an attribute that does not yet exist. Coverage extended an existing node, so the inventory did not move. |
> | **#365** | `a49da8d` — **Packet F.** Register row **X6** closed. The `.theme-animating` transition suppression was a **regression**, not unbuilt behavior: `ee82643` deleted the rule from the retired `static/css/styles.css` and left `darkMode.js` intact, so for four months the class matched nothing. Restored into `motion.css`; both halves of the CSS/JS pair are contract-pinned. Its recorded R1 (#374) blocker was **false** and is corrected in the register. |
> | **#367** | `a64ea76` — the X1/X2/X6 owner decisions recorded. **X2 DECLINED, do not re-propose** (Bootstrap's `.is-invalid` adds an icon *and* `padding-right: 4.125rem`, so unifying the classes is a restyle, not a rename). Register rules gained "resolved rows stay" and "**do not cite R1 without checking it**" — which now also means checking WHICH R1: #374 or #455. |
> | **#368** | `9be1a3f` — four more specs migrated onto the strict console guard. |
> | **#366** | `f627161` — **Packet D (axe) SHIPPED**, closing Phase 2. `@axe-core/playwright` pinned at 4.13.0; 14 nodes added to the required `accessibility.spec.ts` over 11 routes × 2 themes plus three deterministic states. |
>
> **Packet D took the owner's explicit-exception path.** axe **executes every
> WCAG rule**; each existing violation is pinned by surface, rule id and exact
> node count, so a new rule, a changed count *and* a silently-fixed one are all
> red. It is not `disableRules()`, impact filtering, broad suppression, or a
> global `color-contrast` exemption. **No production file, stylesheet,
> screenshot, snapshot manifest or baseline changed** across E, F or D;
> baselines stay at **81 win32 / 81 linux**.
>
> **The registered accessibility debt is X7–X13 and X15, all OWNER-DEFERRED on
> 2026-08-14** — measured and pinned, neither blocking Phase 2 nor permanently
> declined. It covers `color-contrast` (worst surface `/user_profile` at 84
> light / 80 dark), `aria-allowed-attr`, `aria-hidden-focus`, `select-name`,
> `label` and `aria-prohibited-attr`. The colour/token rewrite and the
> two-platform visual re-baseline are **out of scope for this arc** by owner
> decision. Full rows: [`docs/testing_phase2/A11Y_EXCEPTIONS.md`](../../../testing_phase2/A11Y_EXCEPTIONS.md).
>
> **[UPDATED 2026-08-20 — three of those rows are closed and the rule-id list
> above is stale.]** **#393** (`eff4362`) took up X11, X12 and X13 as
> attribute-only WCAG 4.1.2 naming fixes, so the owner-deferred set is now
> **X7–X10 and X15**, and `select-name`, `label` and `aria-prohibited-attr`
> appear nowhere in `AXE_REGISTER` — the rules still covered are
> `color-contrast`, `aria-allowed-attr` and `aria-hidden-focus`. The 84-light /
> 80-dark `/user_profile` contrast reading is unchanged: **no `color-contrast`
> count moved**. Separately, #393 recorded a new row **X16** (the post-Calculate
> `/volume_splitter` results wrapper), documented and **deliberately not
> registered** — an `AXE_REGISTER` entry pins the whole findings list, so
> registering it would drag in data- and viewport-dependent contrast nodes. Its
> fix plus coverage is one owner-gated packet. The register file itself was
> updated by #393 and is correct; this block was not.
>
> **Two measurement corrections are worth carrying forward.** X10 had attributed
> all fourteen `aria-hidden-focus` nodes to `.wpdd-native`; a direct probe found
> **13** such selects plus **`#vpDrawer`**, a different element with a different
> fix, now split out as **X15**. And the dark `color-contrast` counts are
> sensitive to *when* the scan runs: a body-only theme-settle helper can return
> while descendants are still cross-fading, which inflated two surfaces. The
> helper now holds a **document-wide computed-paint signature** (including
> pseudo-elements) stable, and a required source contract pins that scope.
>
> **Still not complete**, unchanged by this entry: the heavier `$orchestrate`
> mechanism, and D4/D7 plus the `js-unit` half of D2.
> **[UPDATED 2026-08-21 — D7 left this list: signed as
> keep-the-stance-and-document, §8.1d. True as written on 2026-08-14.]** The first scheduled
> deep-gate run is still due **2026-08-17 03:17 UTC**. *(The release/tag half of
> Testing Phase 4 shipped later the same day as Packet R1 (#374) — see the block above.
> Phase 4 itself remains open. D6 left this list the same day too: signed as
> retain-informational, #373 (`bae49ce`), ADR-008 / `TESTING_STRATEGY_PLANNING.md`
> §8.1c.)*

> **Superseded 2026-08-14 on two claims.** The block below states that Packet D
> remains queued with no work in flight, and that the release/tag half of Testing
> Phase 4 remains where its source plan leaves it. Both were true when written and
> are now false: Packet D shipped as **#366** (`f627161`), and the release/tag
> pipeline shipped as Packet R1, **#374** (`5222db2`). Everything else in it stands.

> **2026-08-14 — the pack's docs-only tail has landed; canonical status
> is reconciled against `origin/main` at `fbb76f5`.** **Eleven** further PRs
> merged after `7e4c1e9` (#352), the pack reconciliation that recorded the
> feature-PR checkpoint in the block below. All were squash-merged with every
> required check green. This entry is their terminal record.
>
> | PR | Terminal result |
> |---|---|
> | **#351** | `5a03d47` — removed the duplicated body-map caveat from `templates/_fatigue_heatmap.html`, added a mapping test, and regenerated **all twelve** fatigue visual captures (six Linux, six win32). **The stale-Linux consequence is discharged**, and #339's platform asymmetry with it. |
> | **#357** | `e84d19c` — **P2.7 closed.** `tests/test_consult_adapter.py` now derives its escape path from `REPO.name` instead of the literal `Hypertrophy-Toolbox-v3-main`, so the node passes in the canonical main checkout as well as in every worktree and on CI. |
> | **#358** | `a83a452` — pinned the canonical council plan path in the agent-workflow contract surface. |
> | **#359** | `fbb76f5` — seven live fatigue guardrails now name `utils/_fatigue/per_muscle.py::MUSCLE_VOLUME_LANDMARKS` and `utils/_fatigue/core.py::SESSION_FATIGUE_BANDS` / `WEEKLY_FATIGUE_BANDS` instead of the `utils/fatigue.py` re-export facade. **It did not merge documentation-only, as its own PR body predicted it would:** the owner widened scope by one line so `scripts/fatigue_stage4_observer.py:265` — the highest-consequence guardrail, printed on the `--analyze` signal path at the moment an agent is told tuning is eligible — names the leaves too. That was the only code-side site; the correction is **complete**, not pending an owner decision. |
> | **#360** | `56316c5` — the executable runbook for validating the first scheduled deep-gate run, at the point where the obligation was already stated. |
> | **#361** | `a224b39` — root `AGENTS.md` added to the committed agent-workflow contract surface; a retired known-red dropped from the test-strategist charter. This discharges the cross-model plan's **Packet C** (charter and contract hygiene). |
> | **#362** | `52331bf` — **Testing Phase-2 Packet C (strict console) SHIPPED.** `e2e/console-guard.ts` fails on every console error and page error, with anti-catch-all allowlist rules enforced at setup rather than by convention; `accessibility`, `smoke-navigation` and `workout-plan` migrated onto it. No production file touched, no Playwright test node added, removed or renamed. |
>
> **#353–#356 landed in the same run** and are recorded here so the ledger has no
> hole: `7f8549c` (#353) discharged the product-docs entry's own stale caveat;
> `52c5a78` (#354) recorded the consult failure as P2.7, which #357 then closed;
> `710ef61` (#355) strengthened the Volume Splitter readiness oracle and
> corrected its record; `5177176` (#356) routed `scripts/**` and named the
> blocking gates in the quality gate.
>
> **What is still not complete, measured at this reconciliation.** Testing
> Phase-2 **Packet D (axe) remains queued** — the repository had **zero open
> PRs** when this was written, so no Packet D work is in flight and no
> completion date is predicted for it here. The release/tag half of Testing
> Phase 4, the heavier `$orchestrate` mechanism, and D4/D7 plus the `js-unit`
> half of D2 remain exactly where their source plans leave them.
> **[UPDATED 2026-08-21 — D7 has since moved: signed as
> keep-the-stance-and-document, §8.1d. True as written on 2026-08-14.]** The first
> scheduled deep-gate run is still due **2026-08-17 03:17 UTC**, and #351's
> Linux regeneration is what that run will now compare against.

> **Superseded 2026-08-14, later the same day, on four claims.** The block
> below is the feature-PR checkpoint record and is otherwise accurate; read its
> sessions 1–9 table as current. Four of its statements have since been
> overtaken and are corrected in the entry above: **(1)** *"Packets C (strict
> console) and D (axe) remain queued, not shipped"* — Packet C shipped as #362
> and Packet D as #366; **(2)** *"#351 is open as a clean, green draft at
> `2e53e63` … Until it merges, the stale-Linux consequence remains real"* — #351
> merged as `5a03d47`; **(3)** *"the canonical reconciliation is the remaining
> pack-owned write"* — that write is this reconciliation, and **eleven** further
> PRs preceded it; **(4)** *"the release/tag half of Testing Phase 4 … remain
> proposals"* — it shipped as Packet R1, #374 (`5222db2`).

> **2026-08-14 — the ten-session 2026-08-13 integration pack has
> reached its verified feature-PR checkpoint.** Prompts 1–9 have terminal
> outcomes; the canonical reconciliation is the remaining pack-owned write.
> Every merged feature PR below completed all 18 CI checks green on its final
> head. No feature branch, worktree, local evidence artifact, or database was
> deleted.
>
> | Session | Terminal result |
> |---|---|
> | 1 — test honesty | **#334** → `43ba09c`; the stronger seven-module packet won. Duplicate **#337** closed unmerged. |
> | 2 — profile-estimator Pyright | **#336** → `01d890d`; baseline **139/45 → 132/42**, with runtime instruction streams unchanged. |
> | 3 — compiled CSS drift | **#335** → `542df07`; the required frontend-build job now clean-builds and byte-diffs both the bundle and `.map`. |
> | 4 — Fatigue Stage 4 | **#338** → `700b5da`; Phase-2 Stage 4 closed for no real-use evidence/no threshold change; 2D-D remains parked and no evidence file was deleted. |
> | 5 — Fatigue heatmap | **#339** → `ea82ef1`; visualization only, with no fatigue formula, threshold, schema or API change. |
> | 6 — Testing Phase 2 refresh | **Packet A #342** → `1438a14`; nine false-green accessibility assertions repaired with no test-node change. Packets C (strict console) and D (axe) have since shipped as #362 and #366; Phase 2 is complete. |
> | 7 — product docs | **#340** → `53af816`, corrected by **#343** → `d1efc93` and **#345** → `18c7916`; the focused handover **#349** → `d5bd466`. |
> | 8 — cross-model consult | **#344** → `9906105`; Gate 2 was ratified after merge in **#348** → `a459520`. The heavier `$orchestrate` mechanism remains planned and deliberately unimplemented. |
> | 9 — product residuals | Local-first assets **#341** → `ddbec6a`; routine-change superset reset **#346** → `538919a`; readiness slices **#347** → `c97c865` and **#350** → `d93a3dd`. |
>
> **What is deliberately not called complete.** ~~Testing Phase-2 Packets C/D
> still have implementation work; the release/tag half of Testing Phase 4~~ and
> the heavier orchestration mechanism remain proposals; and the first scheduled
> deep-gate execution is still due **2026-08-17 03:17 UTC**. ~~Visual follow-up
> **#351** is open as a clean, green draft at `2e53e63`~~: it contains the six
> reviewed Linux fatigue baselines left stale by #339 plus a database-guide
> correction. ~~Until it merges, the stale-Linux consequence remains real.~~
>
> **[UPDATED 2026-08-15 — three of this paragraph's claims have been overtaken,
> patched in place the same way the Session-6 row four lines above already was.]**
> Packets C and D shipped as **#362** (`52331bf`) and **#366** (`f627161`), closed
> by **#372** (`385ce52`); the release/tag half shipped as **#374** (`5222db2`) with
> **#375** (`d3c3436`); and **#351** merged as `5a03d47`, so the stale-Linux
> consequence is discharged. **Only the heavier orchestration mechanism is still a
> proposal.** The deep-gate sentence was correct when written: that run had **not**
> happened. **[UPDATED 2026-08-17 — the cron fired; run 31993105305, 7/7 green]**
>
> **The live-gate proof from this pack.** #339 was the sole post-#335 merge that
> changed SCSS and both compiled artifacts. Its Linux CI run reproduced the
> committed bundle and source map byte-for-byte, validating the `.map` pathspec
> against real traffic rather than only synthetic mutation cases.

> **2026-08-13 — the Product Documentation suite is SHIPPED, and has
> already been corrected twice.** Three PRs, all merged, all 18/18 green:
> **#340** (`53af816`) built it, **#343** (`d1efc93`) and **#345** (`18c7916`)
> corrected drift. **The `Product documentation suite` row under
> `## Active Workstreams` no longer reads PROPOSED; that row is now the shipped
> record.**
>
> **What shipped.** `docs/product/` — `README.md` (suite index, canonical-source
> map, conflict rules, verbatim non-goals, terminology, re-verification commands),
> `APP_FLOW.md`, `BACKEND_SCHEMA.md`, `DESIGN_BRIEF.md`. Plus `docs/product/**`
> added to the Always-active retention class, the suite indexed from
> `docs/README.md`, and a back-pointer in each of `.claude/rules/routes.md`,
> `database.md`, and `frontend.md` so whoever edits a route, the schema, or a
> token is told which document to update in the same change.
>
> **D1 (PRD) and D3 (TECH_DESIGN) were deliberately NOT built.** The owner
> permitted them only if the council proved a concrete requirement that could not
> live inside the four selected documents; the council was asked directly and
> found none. See [`PRODUCT_DOCS_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/product-docs/PRODUCT_DOCS_PLAN.md) §8.5. **"Finish
> the six-document suite" is a reopened decision, not leftover work — do not
> queue it.**
>
> **The drift lesson, which is the durable part.** The suite went stale **twice
> within an hour of merging**, both times from packets in flight simultaneously
> that could not have updated documents which did not yet exist: **#341**
> (local-first assets) vendored every CDN dependency and removed the third-party
> hosts the suite had just tabulated; **#339** (fatigue heatmap) added a panel and
> a JS module to `/fatigue`, a page the suite described as entirely
> server-rendered. Both corrections were verified against live evidence rather
> than a re-read — "no external requests" by capturing every browser request
> across four pages, the heatmap's channel state by measuring a planned-only page.
> §8.9–§8.10 record this as the suite's real maintenance cost. The rules-file
> pointers cover the steady state; **nothing covers a burst of parallel feature
> work** short of a parity test the suite deliberately declines.
>
> **Review volume:** 47 plan-stage council findings + 22 from two
> post-implementation reviewers and a reverse route census — **69 accepted and
> fixed, none rejected, none deferred** (§8.3–§8.10). The generalization worth
> keeping: *structural checks confirm a thing exists; they do not confirm the
> sentence about it is true.*
>
> **Scope of this entry — and its since-closed caveat.** This entry covers the
> documentation suite only. It originally warned that five same-day packets were
> not yet recorded here: **#339** (fatigue heatmap), **#341** (local-first
> assets), **#344** (cross-model consult), **#346** (superset selection on
> routine change), **#347** (Volume Splitter readiness waits). **That warning is
> discharged** — the August integration pack (**#352**, `7e4c1e9`) recorded all
> five, in this file and in `CHANGELOG.md`. Nothing from that list is outstanding.

> **2026-08-13 — Q10, the CSS visual-oracle blind-spot register repair,
> is SHIPPED.** PR **#331** squash-merged as **`5dd0b22`**, **18/18 checks green**
> including `Visual Regression (Windows baselines)`. **The "sized but not
> implemented" framing in the 2026-08-02 P3-termination block below, and the Q10
> row under `## Next Safe Step`, are superseded as current state by this entry.**
> Both are annotated in place; read them as history.
>
> **What the defect was.** `measure.verify_blind_spots()` compared the curated
> register against `e2e/visual-helpers.ts` in **one direction only** — for each
> register entry, does its `helperEvidence` substring still occur somewhere in the
> file. Nothing asked what the helper applied that no entry described, and the
> contract pinned only `len(register) == len(BLIND_SPOT_REGISTER)`, which an
> addition does not move either. Two neutralizers had already escaped through that
> gap with full pytest green: the dark `.summary-header` paint flattening and the
> sticky-table `position: static` demotion.
>
> **What is true now.** The full-page register is **bidirectionally verified**, and
> exact. Both channels `prepareForScreenshot()` uses are derived mechanically — the
> injected `addStyleTag()` stylesheet and the post-load inline
> `element.style.setProperty()` stage — then matched on `(stage, selector,
> property)` with `value`, `important` and `classification` compared. Census:
> **22 entries covering all 52 declarations**, spanning 21 rule blocks (20
> stylesheet = 18 neutralizer + 2 `--visual-surface-*` support-token, plus 1
> inline). Unmapped: **0**. Unparsable structure fails closed rather than being
> skipped. **The P3-a0 §9.1 sizing (18 blocks / 19 unmapped declarations) is stale
> — do not re-cite it.**
>
> **A second neutralizer channel exists, and it is NOT in the register.**
> `prepareForElementScreenshot()` runs `prepareForScreenshot()` and then injects a
> **second** stylesheet, used by locator captures only (`#navbar` visibility, the
> closed-drawer / backdrop `display`). Nothing reached it — not the old verifier,
> not the repaired one, and no contract. It was found during the pre-merge review,
> not by the original packet. It stays **outside `BLIND_SPOT_REGISTER` by
> construction**, because that register describes the full-page stage every capture
> shares; it is derived and pinned independently by
> `measure.element_capture_rules()` and
> `test_the_element_capture_stage_adds_no_unpinned_neutralizer`. **Any future audit
> of capture-time neutralizers must read BOTH functions.**
>
> **What the squash changed — including the baseline JSON.** Nine files: both
> contract files, `scripts/css_audit/measure.py`, `scripts/css_audit/p3_ceiling.py`,
> the Q10 and WP4.4-a evidence documents, the two test-inventory files, and
> **`docs/CSS_PHASE4_WP4_4_A_BASELINE.json`, which did move** — in
> `oracleBlindSpots` alone (6 → 22 entries), with every other top-level key
> value-identical and key order unchanged. (The later corrective commit on the
> branch left that JSON untouched; the squash as a whole did not.)
> `emit_baseline.py` was **not** run in write mode, and must not be: a whole-file
> regeneration moves `sourceCommit`, `surfaces`, `totals` and `isFamily`, and the
> `isFamily` movement reds
> `test_is_family_enumeration_is_complete_and_classified`. Patch **only** that
> array.
>
> **No CSS, SCSS, template, `e2e/visual-helpers.ts`, screenshot or database file
> changed** — no pixel moved and no rebaseline was involved.
>
> **Two documentation follow-ups were completed inside #331**, not deferred:
> `CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md` §8's six-row table (a genuine
> undercount — the missing sixteen rows were applied by `prepareForScreenshot()`
> all along and were absent from the register, not from the helper) together with
> its overstated *"the register cannot drift from the file it describes"* claim;
> and `p3_ceiling.blind_spot_repair_sizing()`'s docstring plus its
> `verifyBlindSpotsDirection: "one-way"` field. That instrument deliberately keeps
> its pre-repair substring matcher as an independently-authored cross-check, and
> now corroborates the repair at 20 blocks / 18 mapped / 2 token / 0 unmapped.
>
> Full record:
> [`CSS_Q10_BLIND_SPOT_REGISTER_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/css-q10-blind-spot-register/CSS_Q10_BLIND_SPOT_REGISTER_EVIDENCE.md).

> **2026-08-11 — the Workout Plan bug queue below is empty. All three
> items shipped, and two of them are still written up as open further down this
> file.**
>
> | PR | Merged as | What |
> |---|---|---|
> | #316 | `9794676` | `/get_all_exercises` fetched twice per navigation — a duplicate `#routine` `change` registration in `static/js/app.js`. Pinned by `e2e/exercise-catalog-fetch.spec.ts`. |
> | #317 | `19c47bb` | The Unlink button rendered when it should have been hidden. `superset-edge-cases.spec.ts` now asserts `toBeHidden()`. |
> | #320 | `bcfac69` | `GET /get_routine_exercises/<routine>` dropped every exercise assigned only to a *different* routine, so an exercise used in Workout A could not be added to Workout B. |
>
> **This entry supersedes, as current state, items 1 and 4 of the *Open and
> owner-gated* list in the 2026-08-09 block below.** Item 1 is closed outright by
> #317. Item 4 is **half** closed: the `/get_all_exercises`-twice observation is
> fixed by #316, while the external CDN fetches on `templates/base.html` are
> unchanged and **remain open**. Items 2 and 3 are untouched and still open. Both
> list entries are annotated in place; read them as history.
>
> **#320's shape, because the next reader will meet the same trap.** The endpoint
> now returns the complete catalog via the `get_exercises()` helper the module
> already imported — one line, which also deletes the route's raw SQL and its
> empty-result fallback. The response envelope is unchanged
> (`{"ok": true, "data": [str, …]}`); only its contents are now complete. **That
> deleted fallback is why the bug survived so long: it fired whenever every
> catalog exercise was already assigned somewhere, so a regression test that
> seeds only assigned exercises passes against the broken code.** Seed at least
> one unassigned exercise or the assertion cannot bite. Distinctness is
> structural (`exercises.exercise_name` is the PRIMARY KEY, with no
> `COLLATE NOCASE`, so SQLite's `ORDER BY … ASC` and Python's `sorted()` agree).
> Duplicate protection is untouched — it lives in
> `utils/exercise_manager.add_exercise` keyed on `(routine, exercise)`.
>
> No schema, no calculation, no CI and no JS-consumer change. #320 was
> independently reviewed in an isolated worktree before merge: both regression
> layers were re-run against the reverted route (**4 pytest failures**; the E2E
> polling **23× against 0 elements**), a six-mutation battery confirmed no added
> assertion is vacuous, and CI was re-required after `origin/main` was merged in
> — **18/18**, including the `Visual Regression (Windows baselines)` job #322
> added, at **66 passed** with `Assert no baseline was written` green.

> **2026-08-11 — the D3 weekly scheduled deep gate is SHIPPED, and has
> *(Same-day sibling of the Workout Plan entry above; unrelated work — that
> one closes the bug queue, this one ships the weekly CI schedule.)*
> not yet run.** Owner-approved 2026-08-11; PR **#323** squash-merged as
> **`3b1160b`**, 18/18 checks green.
>
> **What landed.** `deep-gate.yml` gains `schedule: '17 3 * * 1'` — **Mondays
> 03:17 UTC**, 06:17 Asia/Jerusalem in IDT — beside a byte-identical
> `workflow_dispatch`. `visual-linux` was gated `if: ${{ inputs.run_visual }}`,
> and a `schedule` event carries **no `inputs` context**, so on the weekly
> trigger it would have skipped while the workflow still reported green. It now
> runs on `schedule` as well as on an opt-in dispatch.
>
> **A scheduled run cannot generate baselines.** Four mechanisms: the
> `inputs.visual_mode || 'compare'` fallback; a re-pin to compare on
> `github.event_name == 'schedule'` (so it holds even if the input default is
> ever flipped); `--update-snapshots` reachable from `MODE=generate` alone and
> occurring exactly once in the file; and a new **`Assert compare mode wrote no
> baseline`** step that fails the job if a non-generate run leaves anything in
> `e2e/__screenshots__`. That last one is #322's idiom, adopted here because
> Playwright *creates* a missing baseline instead of failing — a green compare
> was never by itself proof that nothing was written, and an unattended run has
> nobody to notice. The baseline-upload step now keys on the resolved mode, so
> upload and generation cannot disagree. **`workflow_dispatch` remains the only
> route to `generate`.**
>
> **What this does NOT establish — do not report it as validated.** *No
> scheduled execution has occurred.* Everything verified so far is static
> analysis of the five expressions, a local rehearsal of the shell logic, and a
> local compare run (100 passed, nothing written). **The first authoritative
> scheduled run is Monday 2026-08-17 03:17 UTC**, and the thing to check is the
> **job set, not the overall green**: it must show **all seven jobs with
> `visual-linux` executed rather than skipped**. Until that run is inspected,
> the weekly gate is *implemented but unvalidated at runtime*.
>
> > ⚠️ **The 2026-08-17 targets above and below are superseded — read this before
> > running the runbook.** The sentence above and the runbook heading below both
> > still name 2026-08-17; they are preserved verbatim as the dated record, and
> > this warning overrides both. This block was written when 2026-08-17 03:17 UTC was the first
> > authoritative scheduled run. **#388 (Packet R2-b) merged 2026-08-16**, and a
> > scheduled workflow executes the default branch's HEAD copy of its own file, so
> > the 2026-08-17 run exercises **R2-b's** file rather than the one this block was
> > written to validate. It is **contaminated as evidence about the held file**: a green
> > there does not validate what was held, and a red would have been **ambiguous**
> > between "the scheduled gate never worked" and "R2-b broke it". *(It ran green, so
> > that ambiguity never arose — an outcome, not a vindication. The run is still not
> > evidence about the pre-#388 file, which stays permanently forfeited.)*
> >
> > **Which Monday to run this on.** ✅ **2026-08-17 has been run and inspected.** The
> > question it was set — *did the `schedule` trigger fire at all?* — is answered **yes**:
> > run 31993105305, 7/7 green, `visual-linux` executed, compare proven at step level.
> > Next scheduled run is **2026-08-24**; inspect it the same way, as the second of the
> > three consecutive green runs R1-D3 requires. Expect a scheduler delay of up to an
> > hour: the first real run started 04:02:52Z against a 03:17Z cron.
> >
> > **One change to the commands below:** the packaged job now reports as
> > `Frozen executable (real bootloader, Windows) / Build and smoke`, so step 2's
> > job list will show the composite name — expecting the bare name will read as a
> > missing job. Step 3's compare-mode proof is unchanged and still mandatory. See
> > [`release_pipeline/PLANNING.md`](../../../release_pipeline/PLANNING.md) § Packet R2-b →
> > *Hold discharged by owner override* and *Next clean checkpoint*.
>
> **Runbook — run this on or after 2026-08-17 03:17 UTC.** The schedule itself
> needs no further setup: `deep-gate.yml` already carries `cron: '17 3 * * 1'`
> and 2026-08-17 is a Monday. What remains is **inspection**, which nothing in
> the repository can perform for itself.
>
> ```bash
> # 1. Find the scheduled run. --event=schedule is NOT optional: without it a
> #    manual workflow_dispatch is indistinguishable from the cron run, and
> #    every deep-gate run to date has been a dispatch.
> gh run list --workflow=deep-gate.yml --event=schedule --limit 5 \
>   --json databaseId,createdAt,conclusion
>
> # 2. Inspect the JOB SET of that run id. Seven jobs must appear and
> #    `visual-linux` must read success or failure -- never "skipped".
> gh run view <id> --json jobs --jq '.jobs[]|"\(.name): \(.conclusion)"'
>
> # 3. Confirm it really compared rather than regenerated. In a compare run the
> #    guard step RUNS; in a generate run it is skipped and the job passes
> #    trivially, proving nothing.
> gh api repos/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/<id>/jobs \
>   --jq '.jobs[]|select(.name|test("Visual regression"))|.id'
> gh api repos/AvihaiShai/Hypertrophy-Toolbox-v3/actions/jobs/<jobid> \
>   --jq '.steps[]|"\(.conclusion)  \(.name)"'
> #    Expect: "success  Assert compare mode wrote no baseline"
> #    A "skipped" there means the run generated baselines and validated nothing.
> ```
>
> **The pass condition is the job set, not the overall conclusion** — seven jobs
> present with `visual-linux` executed. A red `visual-linux` still validates the
> *gate*; it would then be a separate baseline question.
>
> **Division of labour with #322, so nobody duplicates it:** `ci.yml`'s
> `visual-windows` byte-compares the **win32** corpus on every PR and push to
> `main`; `deep-gate.yml`'s `visual-linux` compares the **linux** corpus weekly
> and on demand. Neither belongs in the other file.
>
> **This entry supersedes, as current state:** *"The weekly scheduled deep gate
> is therefore actionable — it is **not** authorized, not implemented … Adding
> the `schedule:` trigger remains a separate owner decision"* in the 2026-08-04
> block below; the identical *"still **not authorized and not implemented**"*
> clause in the **Known LINUX visual reds** ledger; and the *"actionable but
> still unauthorized and unimplemented"* clause in the **Testing strategy
> review** row of `## Active Workstreams`, which is corrected in place. Those
> dated blocks stay as the record of what was true when written.
> [`archive/ci_cd/CI_CD_IMPROVEMENT_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/archive/ci_cd/CI_CD_IMPROVEMENT_PLAN.md) carried **two** live no-cron
> prohibitions — §0 *and* Step 4.1 — and #323 superseded both.
>
> **Follow-up, now merged:** **#325** (`4d01698`) bounds all seven jobs with
> `timeout-minutes`. None declared one, so each inherited GitHub's 360-minute
> default — which mattered little while every run was launched by hand and
> matters once one runs unattended weekly. Values are hang detectors, not
> budgets: each is the number `ci.yml` already uses for the nearest equivalent
> job (`full-e2e` 45, `visual-linux` 25, `frozen-windows` 45, the four smokes
> 15), every one at ≥2× its worst observed run over 20 runs. Worst case drops
> from 6 h to 45 min. *(Still seven bounded jobs after Packet R2-b, but
> `frozen-windows` no longer declares its own: a `uses:` job may not, so its 45
> is declared in `_packaged-windows.yml` instead.)* **No `concurrency:` group was added** — that is the other
> half of the B9 CI-hygiene finding and remains a separate decision.
> Also worth knowing: **GitHub disables a scheduled workflow after 60 days with
> no repository activity.** Not a risk at current cadence.

> **2026-08-09 — the test-runtime optimization arc is CLOSED on both
> lanes.** Branch `wt/playwright-shards` (unpushed, no PR), based on
> `perf/test-schema-template`.
>
> **Local pytest — shipped.** `-n 8 --dist loadfile` is the recommended fast
> lane; serial is diagnostic. Measured **serial median ≈195s → N=8 median ≈76s**.
> The root cause of the original 543s was `synchronous=FULL` + `journal_mode=DELETE`
> fsyncing every DDL commit, fixed by a session-scoped schema template the `app`
> fixture copies. **CI pytest parallelism is unchanged and separately unmeasured** —
> do not derive a CI worker count from these numbers. The `loadfile` ceiling
> belongs to the scheduler (`test_guard_destructive_command.py` is the indivisible
> floor on Windows), not to the suite; xdist tuning and a `loadgroup` design were
> deliberately deferred. Detail: [`tests/CLAUDE.md`](../../../../tests/CLAUDE.md).
>
> **Local Playwright sharding — REJECTED by evidence, recorded as ADR-006.**
> N=1 is the only supported configuration (477/477 in 719.0s). Same-machine N>1
> fails because Werkzeug closes the connection per request, so all ~34k requests
> (89.9% static assets) each hold an ephemeral port for the 120s recycle window;
> N=2 peaked at 16,318 of 16,384 ports and **still failed 4/477 from a measured
> clean start** (gate waited 120.8s; leftovers 0, TIME_WAIT on candidate ports 0).
> The earlier N=2/N=3/N=4 matrix is invalid for timing — each inherited the
> previous run's TIME_WAIT. Every remedy is forbidden or worse than the problem
> (OS/TCP tuning, keep-alive, cache policy, a new WSGI server, retries, timeout
> inflation, shared contexts, reduced coverage). **No remediation cycle was
> consumed.** The launcher now defaults to `-Shards 1` and warns at runtime on
> N>1, which stays runnable only so the diagnosis reproduces.
>
> **CI Playwright is unaffected and unchanged.** Each `e2e-functional-shard` leg
> has its own runner, port pool, server and seeded DB, so it shares none of the
> implicated machine state. Its N=2 design remains valid.
>
> **Phase 7C profiling — the ranked finding is `networkidle`, not hard waits.**
> `waitForPageReady()` executes ~435×/run; its `networkidle` half costs a
> near-constant ~490–538ms of *pure dead time* (the `domcontentloaded` half costs
> 0.4ms). That is **213–234s, ~30% of the 711.3s suite** — roughly 3.5× ADR-005's
> whole 61.3s hard-wait inventory, and invisible to it because the inventory
> counts `waitForTimeout`. **It cannot simply be deleted**: a before/after on
> `validation-boundary.spec.ts` ran 15.7s faster and broke one assertion, because
> `networkidle` is accidentally the app-ready signal for the page's post-load
> fetches. Second-ranked is `superset-edge-cases.spec.ts` (12.3s of runtime hard
> waits, observable `waitForResponse` already available in the same file) — the
> one place ADR-005's own replacement criterion is met. Full ranked list, both
> oracle controls, and the raw-evidence index:
> [`docs/E2E_PERFORMANCE_PROFILE.md`](../../../E2E_PERFORMANCE_PROFILE.md).
>
> **Findings 1 and 2 were then owner-approved and SHIPPED as two packets.**
>
> | Packet | Change | Control → after | Result |
> |---|---|---|---|
> | 2 (findings 2) | 7 `linkBtn.click()` + `waitForTimeout(1000)` → `waitForResponse(SUPERSET_LINK)` + row re-render | 66.8s → **60.7s** (−6.1s) | 12/12 × 8 runs |
> | 1 (finding 1) | `data-workout-controls-busy` signal; `validation-boundary.spec.ts` off `networkidle` | 55.8s → **46.7s** (−9.1s, 16.3%) | **23/23 × 5 repeats** |
>
> **The readiness signal is the durable piece.** `networkidle` was not protecting
> page load — it was accidentally waiting out the `/api/user_profile/estimate`
> fetch that rewrites the six Workout Controls after an exercise is selected.
> `data-workout-controls-busy` on `<html>` makes that state observable (set
> synchronously before the first `await`, cleared in `finally`); it is
> display-only and read by nothing in the app. `waitForWorkoutPlanReady()` waits
> for `load` + its absence. **At the end of packet 1, `waitForPageReady` remained
> unchanged and backed the other 21 specs.** The next measured candidates were
> `workout-plan.spec.ts` (36 modeled calls, ~17.6s, same page, so no new marker)
> and then `ui-hardening.spec.ts` (64 modeled calls, ~31.4s); packets 4 and 5
> below record their completed, path-by-path rollouts.
>
> **Packet 3 then fixed the vacuous assertions in `superset-edge-cases.spec.ts`.**
> All 27 runtime conditionals that could bypass an assertion are gone, along with
> the four `.catch(() => …)` fallbacks; 12 tests preserved, hard waits unchanged
> at 10. Two mutations prove it: renaming the `superset-checkbox` class (nothing
> is selectable at all) took the old spec to **11 passed / 1 failed** and the new
> one to **12 failed**; disabling `unlink_partner_for_removal()` was passed by the
> old test 4 and fails the new one. 12/12 over 5 runs, median 56.3s.
>
> **Packet 4 rolled the readiness signal into `workout-plan.spec.ts`, partially
> and on purpose.** 17 of 36 calls converted (control 50.7s → 47.4s median,
> 35/35 × 5, assertion count unchanged at 158). Two sites deliberately keep
> `networkidle`: `Workout Plan Page`, whose tests read the plan table without
> waiting for `fetchWorkoutPlan()`, and `§4 thumbnails`, which injects rows that
> the real fetch would repaint over. **The marker subsumes the estimate write and
> nothing else** — on a fresh `goto` it is a no-op, so converting a `beforeEach`
> is really deleting `networkidle` and is only safe where the spec self-covers.
>
> **Packet 5 rolled it into `ui-hardening.spec.ts`** — 26 of 27 sites / 71 of 75
> runtime calls converted; control 77.7s → **59.1s** median (**18.6s, 23.9%**),
> 37/37 × 5, assertions unchanged at 89, hard waits at 1. The one retained site
> is the `/workout_log` block: the marker is workout-plan-scoped, so there it
> would degrade to a bare `load` while real log fetches go unwaited.
>
> **Instrumentation beat the model here.** The static counter predicted 64 calls
> / 31.4s; measuring found **75 / 40.7s (51.8% of the spec)** — it misses calls
> made from helpers. Treat its per-spec figures as a floor.
>
> **The suite-wide projection is revised down.** Three measured conversions give
> 0.40 / 0.19 / 0.26 s per call, because the 500ms tail is only fully recoverable
> when nothing else needed that time. A realistic total is **~85–175s, not the
> ~218s** finding 1 projected — measure each rollout, do not extrapolate.
>
> **Packet 6 converted `superset-edge-cases` (7/7 sites); packet 7 then removed
> the thing that had blocked `exercise-interactions`.** It was never a property
> of the page — it was an unguarded `rowLocator.count()` in
> `ensureRoutineHasExercises()` that *decided whether the helper seeded*, read
> from a table `fetchWorkoutPlan()` fills asynchronously. Packet 7 made both
> halves explicit and awaited: the seeding decision now comes from
> `/get_workout_plan`, and the helper polls until the browser has rendered
> `minimumCount` rows of the test routine
> (`tr[data-exercise-id][data-routine=…]`) before returning. **Test-only — no
> production change, `waitForPageReady` untouched.** All 7 retained sites / 21
> calls converted, `networkidle` in that spec 21 → 0; control 32.8s → **22.8s**
> median (**10.0s, 30.5%**), 21/21 × 5, zero retries, flakes or skips, hard waits
> unchanged at 7, assertions **up** 25 → 29 (setup only — a helper that used to
> skip seeding silently now fails loudly).
>
> **Instrumentation beat the static model again, this time on variance.** The
> realized count is 21 *or* 23 for the same spec depending on DB state, because
> the helper's post-seed reload fires once per seeding event and the delete tests
> remove rows. Per-spec call counts are not a fixed property of a file.
>
> **The workout-plan rollout is closed: five specs, 147 calls, 49.2s — 6.9% of the
> 711.3s local group.** What still runs `networkidle` is retained deliberately
> and documented: `workout-plan.spec.ts`'s two blocks (19 tests that read the
> plan table directly — no shared helper to repair, so it is a different change)
> and `ui-hardening`'s `/workout_log` block. Everything else is on other pages.
>
> **Open and owner-gated:** *(historical list as written on 2026-08-09. All four
> items are now closed; the annotations below own their terminal state.)*
> 1. ~~**PRODUCT DEFECT — the Unlink button renders when it should be hidden.**~~
>    **CLOSED 2026-08-11 by #317 (`19c47bb`)** — `superset-edge-cases.spec.ts` now
>    asserts `toBeHidden()`. Retained as history:
>    `updateSupersetActionButtons()` sets `display:none` inline, but three
>    `!important` rules in `components.css` (`button.btn…`, two `.btn-calm-danger`)
>    outrank it. Cosmetic only — `handleUnlinkSuperset()` refuses the action — but
>    `toBeHidden()` cannot be asserted until it is fixed.
> 2. ~~**Should the superset selection clear on a routine-day change?**~~
>    **CLOSED 2026-08-13 by #346 (`538919a`)** — a completed composite
>    routine/day choice clears transient superset selection; Clear Filters does
>    not.
> 3. ~~Rolling the readiness signal onto **other pages**.~~ **CLOSED by two
>    measured slices:** Volume Splitter #347 (`c97c865`) and Body Composition
>    #350 (`d93a3dd`). The remaining sites either issue no request after `load`,
>    have later browser-owned asset traffic a marker cannot represent, or are
>    deliberate/capture waits. No further page meets the replacement criterion.
> 4. Finding 4's two production observations. **Fully closed:** the duplicate
>    exercise-catalog request was fixed by #316 (`9794676`), and **#341
>    (`ddbec6a`) removed every runtime CDN dependency** by serving the complete
>    asset set locally.
>
> Beyond the one readiness marker, nothing changed production behavior, CI, or
> the live database.

> **2026-08-04 — the Linux visual gate is GREEN and the baseline recovery
> packet is CLOSED.** `origin/main` = `02e73c7`.
>
> **What landed.**
>
> | PR | Merged as | What |
> |---|---|---|
> | #294 | `73c5c46` | The six Linux `progression-*` baselines left stale by #291 (the removed `Available exercises: 6` line and its 19px of page height). |
> | #297 | `ac2923b` | Retires P1.0 / P1.1 from the LEFTOVERS queue. |
> | #298 | `f8988f9` | Takes **five** plan-desktop captures off byte comparison and replaces their coverage with computed-style / geometry / DOM assertions. |
> | #296 | **CLOSED, not merged** | The investigation behind #298. Its record was moved into [`visual_determinism/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md) §8 first; none of the six capture controls it measured shipped, because none closed the defect and they moved 53 baselines while failing to. |
>
> **The gate now passes.** All **seven** deep-gate jobs are green, including
> `visual-linux`, on three consecutive post-merge `compare` runs at `f8988f9`
> ([30938024828](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30938024828),
> [30938041808](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30938041808),
> [30938059183](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30938059183)) —
> **100 passed each, zero `retry #`, zero `flaky`, zero failed attempts**. Five
> further consecutive compares on the PR head gave the same result: **eight clean
> runs**. For contrast, three compares on `main` immediately *before* #298 gave 84
> passed / 2 failed + 1 flaky / 1 flaky — one run in three.
>
> **The expected visual run is 100 tests, not 84.** 66 (`visual.spec.ts`) + 18
> (`visual-baseline-thumbnails.spec.ts`) + **16** (`workout-plan-desktop-contract.spec.ts`,
> new in #298). No visual test was removed.
>
> **The terminal contract is 81 byte-gated captures plus five explicitly exempt captures
> protected by pinned semantic contracts, per platform.** The five are exempt by measurement, not by
> convenience: `workout-plan-desktop-{light,dark}`, `plan-desktop-{light,dark}-advanced`,
> `plan-desktop-dark-simple`. Chromium rasters exactly those five nondeterministically
> on `ubuntu-24.04`; over 8 experiment sets / 21 generations they flip between two
> states at *byte-identical layout*, and six documented capture controls failed to
> close it. The exemption is from **byte comparison only** — all five still run at
> 1440×900, still fail on a console error, and still assert the page rendered. No
> tolerance, retry, mask or crop changed. **This is a measured exemption, not a
> Chromium fix**, and it leaves a documented cosmetic-regression gap. **OWNER DISPOSITION
> 2026-08-30:** accept that bounded residual as terminal policy (ADR-011). Any future investigation
> requires a newly named, testable rendering hypothesis and separate authorization.
>
> **Detailed authority — do not re-derive from this file:**
> [`visual_determinism/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md) **§8**
> (evidence, three falsified theories, the per-capture replacement table at §8.10)
> and [`e2e/CLAUDE.md`](../../../../e2e/CLAUDE.md) (the operational contract).
> `BYTE_GATE_EXEMPT` in `e2e/visual-helpers.ts` is the single source of truth for
> the set and is pinned as a strict equality by
> `tests/test_visual_capture_contracts.py`. **Do not add to it.**
>
> **D3's visual precondition is now SATISFIED, and that is all this entry says.**
> The weekly scheduled deep gate is therefore *actionable* — it is **not**
> authorized, not implemented, and no workflow change is made or implied here.
> Adding the `schedule:` trigger remains a separate owner decision.
>
> **This entry supersedes, as current state:** the `Status: OPEN` line in *Known
> LINUX visual reds* below; the `visual-linux is the single failing deep-gate job`
> and `Do not add the weekly schedule:` claims in the **Testing strategy review**
> row of `## Active Workstreams`; the **Linux visual-baseline recovery packet** row
> in `## Next Safe Step`; and the *"must verify **84** baselines"* figure in the
> 2026-08-02 P3 block below. Those blocks are left in place as the dated record of
> what was true when written — read them as history, not as state.
>
> **Live collision boundary:** **#300** (`wt/css-tbl-helpers`, draft) is open and
> touches `static/css/layout.css`, `tests/test_css_wp4_4_layout_contracts.py` and
> the test inventory. **#299** (`wt/pyright-vp`) merged as `02e73c7`. Neither
> touches this file.

> **2026-08-02 — CSS closeout proposal P3 is TERMINATED at `P3-a0`.**
> Owner decision, 2026-08-02. **`P3-a0` is the arc's only implemented packet.
> `P3-a1` is NOT funded and `P3-b` … `P3-e` are NOT authorized. P3 ends when a0
> merges, and reopening it requires a new owner decision.**
>
> **Why it stopped.** a0 was commissioned as a read-only audit that would price the
> rest of the arc *before* any instrument existed. It assessed all nineteen
> committed `scripts/css_audit/` tools and found the price is **nine new tools, not
> the seven Plan v1 proposed** — the assessment raised the estimate rather than
> lowering it. Against the deletion yield the owner had already accepted at **Q6**
> (*"a small certified deletion plus a reusable instrument, not a gutted file"*),
> nine tools does not clear the cost/risk bar. **The audit paid for itself by
> stopping the work**, which is what the a0/a1 split existed to make possible.
>
> **Three a0 outputs outlive the arc — do not re-derive them:**
>
> | Output | Where | Why it still matters |
> |---|---|---|
> | The **ceiling emitter** | `scripts/css_audit/p3_ceiling.py` | Converts 14 prose deletion ceilings into a mechanical enumeration that runs on any tree. It also found that `tests/test_css_cascade_contracts.py:1007` is a **bare substring check satisfied by 4 lines, not 2** — `-webkit-backdrop-filter: blur(8px) !important;` *contains* the pinned literal — so `.frame-header`'s dark blur override can be deleted **entirely** with that gate still green. The pin protects nothing it claims to protect. |
> | The **nineteen-tool assessment** | evidence §6 | The only thing that could price a1, and **the artifact that terminated the arc.** |
> | The **N8 denominator reconciliation** | evidence §8 | 11 failed + 57 passed + **16 that never ran** = 84. The 16 are serial-mode collateral in `visual-baseline-thumbnails.spec.ts`. **`totalCount: 11` is a FLOOR, not the inherited-red count** — the Linux baseline recovery packet must verify **84** baselines, not the 68 the ledger describes. |
>
> **SUPERSEDED 2026-08-13 — Q10 shipped. See the 2026-08-13 entry at the top of
> `## Current State`.** The paragraph below records a0's position as of
> **2026-08-02** and is kept as history; its "not implemented" and "one-way
> verified today" statements are no longer true. Q10 was taken by the standalone
> route it names, as PR **#331** / **`5dd0b22`**: the register is now
> bidirectionally verified at **22 entries / 52 declarations**, so the defect no
> longer stands for future CSS packets. Its sizing also under-read the work.
>
> > Sized but **not** implemented and **not** tied to P3: the **Q10 blind-spot-register
> > repair** (evidence §9) — ≈170–200 lines across two files plus one JSON array,
> > standalone, gated by full pytest alone. `QUALITY_GATE.md:39` routes *every future
> > CSS packet* into that register and it is one-way verified today, so the defect
> > stands for all of them until someone takes it. With no P3-a1 to own a P3-local
> > register, the standalone route is now the only route.
>
> **The stale P3 lines elsewhere in this file are now CORRECTED.** `## Open
> Decisions` and `## Blockers` both predated the sign-off and the termination.
> Under the owner's final **D3** ruling a terminal packet may write **only** this
> lead block and `## Next Safe Step`, so `P3-a0` left them untouched rather than
> exceed its authority and escalated them instead. The owner authorized a separate
> documentation packet, which corrected both **2026-08-02**. No P3 claim in this
> file now contradicts this entry.
>
> Full record: [`CSS_THEME_DARK_P3_A0_AUDIT_EVIDENCE.md`](../../../CSS_THEME_DARK_P3_A0_AUDIT_EVIDENCE.md)
> and [`css_theme_dark_p3/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_theme_dark_p3/PLANNING.md).

> **2026-08-01 — WPB.4 SHIPPED. Track B is closed.** Weekly summary now
> buckets falsy-routine rows into one synthetic `Unassigned` session instead of
> dropping them from frequency, matching `session_summary.py:90`. This was the
> last open Track B packet.
>
> **Every "WPB.4 remains unimplemented / gated" statement in this file is
> superseded.** Those sentences live inside dated historical progress entries
> (around lines 1188, 1206, 1231, 1245) and are left intact as the point-in-time
> record they are — do not read them as current state.
>
> The production change is two lines in `_aggregate_weekly_volumes`. The WP2.3
> golden was intentionally regenerated and the reviewed delta is confined to the
> `Calves` sentinel: **16 values, 4 fields × 4 modes**, with weekly totals, reps,
> volume, status and classifications **bit-identical**.
>
> **Three owner decisions are load-bearing and must not be silently reversed:**
> **D1** — `global_sessions` (`utils/weekly_summary.py:252`) still **excludes**
> the synthetic bucket. It is the fallback denominator only for muscles clearing
> `>= 1.0` in no session, so including it would perturb every unrelated
> low-frequency muscle. *A `Forearms` row in a regenerated golden diff means the
> wrong option was implemented.*
> **D4** — the "Routines" column keeps its label and now counts the unnamed
> bucket; UI and visual-baseline scope were deliberately not expanded.
> **D5** — criterion 10's browser assertion was replaced by a DB-backed unmocked
> route-JSON assertion. **No product write path can create a falsy routine** —
> `utils/exercise_manager.py:36` rejects it and no route can update `routine`, so
> these rows arrive only from restored backups, legacy data, or direct edits.
>
> Gate 0 and Gate 1 were both owner-signed after a full `/council-plan`: three
> reviewers, **19 findings, all dispositioned**. The council caught three defects
> that would each have surfaced after the golden was regenerated, including that
> `GENERATE_GOLDEN` is **shared** with `tests/test_fatigue_golden.py` — leaving it
> set silently re-baselines a second protected zone while reporting `skipped`.
> Full record: [`wpb4_unassigned_bucket/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/wpb4_unassigned_bucket/PLANNING.md).
> **2026-08-01 — TESTING STRATEGY PHASE 0 + PHASE 1 ARE COMPLETE.**
> Eight pull requests merged the same day. The repository now measures its own test surface
> instead of describing it, and the destructive-path E2E guard is a required check.
>
> **This closes Phase 0 and Phase 1 of [`TESTING_STRATEGY_PLANNING.md`](../../../TESTING_STRATEGY_PLANNING.md) only.**
> Owner sign-off covered **D1** (coverage as non-blocking measurement) and the
> `e2e-erase-flow` half of **D2**. **D3-D7 remain unsigned and untouched; Phases 2-5 remain
> proposals.** **[UPDATED 2026-08-21 — true as written on 2026-08-01. D3 and D5 were
> signed 2026-08-02, D6 on 2026-08-14 and D7 on 2026-08-21; only D4 is still unsigned.]** Do not dispatch Phase 2+ work from this block.
>
> | PR | What | Squash |
> |---|---|---|
> | #229 | §8 parallel-execution constraints; D1 + D2(erase-flow) recorded as signed | `fe5917b` |
> | #231 | Generated test inventory + measure-only drift job (Phase 0.1) | `037d98c` |
> | #233 | CI hardening: 14 job timeouts, workflow-scoped concurrency, pinned `pip-audit`, Playwright skew closed (Phase 0.2) | `99c5a36` |
> | #237 | `.github/dependabot.yml` + full-graph `npm audit`, measure-only (Phase 0.3) | `11cb732` |
> | #248 | `e2e-erase-flow` promoted to a required check (Phase 0.4, D2) | `83958e5` |
> | #253 | `pytest-cov`, non-blocking, no threshold (Phase 1.5, D1) | `bb4858e` |
> | #254 | `@vitest/coverage-v8`, report-only (Phase 1.6) | `70b8931` |
> | #255 | §8.6 execution log | `20ede92` |
>
> **Branch protection is now 10 required contexts**, up from 9. *(Dated: this was true
> when written. Re-derived 2026-08-04 the API returns **11** — `Test Inventory Drift`
> was added in #267. Always re-derive with
> `gh api repos/:owner/:repo/branches/main/protection` rather than quoting a count
> from prose.)* The tenth is
> `E2E Erase Flow (Chromium, isolated, non-required)` — appended via the protection API after
> reading the existing list, never replacing it. **That parenthetical is now false and must
> stay**: the string *is* the branch-protection context, so renaming the job orphans the check
> and blocks every open pull request. `E2E Fatigue Context (Chromium, non-required)` carries the
> identical load-bearing lie and has been required since 2026-07-05.
>
> **Post-merge validation on `main`.** The three merges that changed CI behaviour were each
> confirmed green on `main` itself, not merely on their pull requests:
>
> | Commit | Result |
> |---|---|
> | `bb4858e` (#253, Python coverage) | ✅ green on `main` |
> | `70b8931` (#254, JS coverage) | ✅ green on `main` |
> | `20ede92` (#255, execution log) | ✅ green on `main` — **16/16 jobs, 10/10 required contexts** |
>
> ### Coverage baselines — informational only, no thresholds anywhere
>
> | | Value | Scope |
> |---|---|---|
> | **Python** | **87%** — 7,801 statements, 1,040 missed | `utils` + `routes` |
> | **JS** | **5.14%** statements — **47 of 55 modules at exactly 0%** | `static/js/**` |
>
> **There is no `--cov-fail-under`, no Vitest `thresholds` key, and no ratchet.** These are
> baselines for a *future* baseline-diff (the `scripts/pyright_baseline_diff.py` pattern), and
> §7.1 is explicit that "observed − 2%" is a tolerance rather than a ratchet. Do not add a bare
> threshold. `js-unit` stays **non-required** — D2's js-unit half is unsigned.
>
> ### Four corrections the plan needed, each found by executing it
>
> 1. **`utils/double_progression*` does not exist.** Phase 1 step 5 named it as a core module to
>    watch. There is no such file; the logic lives in `utils/progression_plan.py` (98%).
> 2. **`app.py` has zero pytest coverage and cannot be measured today** — its only import site is
>    the `app_client` fixture at `tests/test_pattern_coverage.py:329`, which no test in its class
>    requests. Blindspot **B2**, arriving independently through the coverage data.
> 3. **The pytest node count is not platform-invariant.** `tests/test_guard_destructive_command.py:58`
>    parametrizes over the PowerShell hosts actually installed — 322 nodes on Windows, 163 on the
>    ubuntu runner. The inventory models this rather than flattening a test that exists precisely
>    because the two hosts behave differently.
> 4. **`npm audit --omit=dev` is a false green here**: `dependencies: {prod: 1, dev: 246}`, so it
>    scans one package of 246 and reports zero against four high-severity advisories.
>
> ### Generated inventory replaces every hand-counted total
>
> [`docs/test_inventory/TEST_INVENTORY.md`](../../../test_inventory/TEST_INVENTORY.md) (+ `.json`) is now
> the single producer. **541** Playwright tests / 30 specs, **426** in the required functional
> gate (the docs had said 404), **1,994** deterministic pytest nodes / 92 files, **93** hard
> waits. `.claude/rules/testing.md` lost its Baselines block and its per-spec `Tests` column and
> now points here. Regenerate with `scripts/generate_test_inventory.py`; never restate a count.
>
> ### Two flips deliberately deferred, with written trigger conditions
>
> - **Inventory drift check** is measure-only. **§8.4's condition is now fully met** — all five
>   app.py packets merged (P1 `24a6f68`, P2 `d453010`, P3 `573bb7e`, P4 `16a4e53`, P5 `e71e3859`)
>   and **WPB.4 merged as `9fe5dbd` (#256)** with 18/18 checks green. The flip is unblocked and is
>   the owner's call. *Corrected 2026-08-01: this previously read "app.py P1/P2/P5 have merged — but
>   **WPB.4 has not** (in flight as #256)", which implied P3/P4 were outstanding and that the flip
>   was still gated. Both were true when written and are false now.*
> - ~~**`npm audit`** is measure-only pending a documented severity/exception policy (Phase 0 step 3).
>   All four current findings are transitive devDependencies of the build/test toolchain.~~
>   **Flipped 2026-08-21.** The policy was signed 2026-08-15
>   (`docs/NPM_AUDIT_SEVERITY_POLICY_DECISION.md` §6.1) and the four findings — five by the
>   time they were measured — were cleared by #390, so `js-supply-chain` now **enforces**
>   against `scripts/npm_audit_gate.mjs` and an empty `docs/npm_audit_allowlist.json`.
>   ~~It stays out of branch protection; promoting it is lever L3, still undecided.~~
>   **Superseded 2026-08-22: lever L3 / step M4 was authorized by the owner and taken.**
>   `JS Supply Chain (npm audit, non-required)` is now a **required** context —
>   branch protection went **11 → 12**, the job name unchanged byte-for-byte, and
>   `REQUIRED_CONTEXTS` in `scripts/release_gate.py` moved with it.
>
> **Both flips have now been taken** — inventory drift in #267, npm audit in the enforcement
> PR — and neither was the one-token change this line claimed. Each is **two** edits: the
> step must stop ending in `exit 0` *and* the job must lose `continue-on-error`, or the gate
> stays half-open. `ci.yml` records that beside each condition.
>
> ### Operational lesson worth keeping
>
> `continue-on-error: true` keeps a job from *blocking* but still paints a **red ✗**, which reads
> as failure to every other session. For a genuinely-green measure-only job, capture the exit code
> and report via `::warning`, then `exit 0` — the `css-stylelint-measure` idiom.
>
> ### Cross-session incident, same day
>
> `main` was red from `d453010` (app.py P2, #232) to `bd121c9` (#234). `Run Tests` is required, so
> **every** pull request in the repository was unmergeable for the duration. Root cause: a
> module-scoped `real_app_client` fixture depending on `app.py` import order — **not** the
> trailing-slash behaviour the failing assertions pointed at. P2 and P5 were each green on their
> own PR; the defect existed only with both on `main`. Fixed by Session A in #234.
> **A green pull request is not evidence of a green `main`** when several packets land in the same
> window, and nothing in the current CI shape detects a cross-PR interaction before it lands.
>
> ### Dependabot is live
>
> `.github/dependabot.yml` covers pip, npm and github-actions weekly. The first sweep opened 13
> pull requests (#239-#252) because nothing had ever been updated; steady state will be far
> smaller. **None have been merged** — triage is owner-gated and several are majors.

### Known Windows visual reds — historical WP4.0 observations inside the accepted terminal residual

> **OWNER DISPOSITION 2026-08-30:** these observations remain evidence that the rendering defect
> was not fixed, but they are no longer open policy items. They fall within ADR-011's terminal
> contract: 81 byte-gated captures plus five explicitly exempt captures protected by pinned
> semantic contracts, per platform. Any future investigation requires a newly named, testable
> rendering hypothesis and separate authorization.

> **⚠️ CORRECTED 2026-08-04 — the "exactly these two" claim below is STALE and is
> withdrawn.** This section used to read *"A correctly seeded Windows visual run
> (`PW_VISUAL_SEED=1`) reds on **exactly these two** tests and nothing else."* That was
> true when written. It is false now.
>
> **Measured against unmodified `main` at `02e73c7`: `e2e/visual.spec.ts` fails 58 of 66
> on Windows**, reproducibly — repeat runs of the identical unmodified tree gave the same
> 58 failed / 8 passed. **Nine of the eleven pages fail in every viewport and both
> themes.** The eight that pass are `progression` × 6 and `workout-plan desktop
> {light,dark}` × 2 — the latter only because #298 took those two captures off the byte
> gate. That is the signature of a stale corpus, not of two localized defects.
>
> **RESOLVED 2026-08-08 by #309 (`10ba89f`) — the corpus was regenerated and the suite
> works as a merge gate again.** The staleness described above is history. The paragraphs
> that follow it are kept as the record of the condition and of how it was measured; they
> are **not** current state.
>
> | | Then (`02e73c7`) | Measured at `21df713` |
> |---|---|---|
> | `e2e/visual.spec.ts` (win32) | 58 failed / 8 passed | **66 passed** |
> | `e2e/visual-baseline-thumbnails.spec.ts` (win32) | not exercised | **18 passed** |
> | tracked corpus | 160 | **162** (`66 + 15` win32, `66 + 15` linux) |
>
> **Every win32 figure here is pinned to a commit on purpose — read it as a measurement,
> never as a standing property.** The 66/18 result was first taken after #309 and was
> **re-verified at `21df713`** (2026-08-10), i.e. with #316, #317 and #318 included, using
> `PW_VISUAL_SEED=1` and `git status --porcelain e2e/__screenshots__` empty after every
> run. **A CSS packet no longer needs a same-CSS control run to demonstrate
> non-attribution on Windows** — the byte gate can separate a regression from inherited
> staleness on its own, *for as long as the pin above still describes `main`*. Issue #304
> is **closed**; #309's full record is
> [`visual_baseline_win32/EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/visual_baseline_win32/EVIDENCE.md).
>
> ### The win32 corpus can go stale silently — re-measure, do not assume
>
> **Neither win32 suite runs in required CI.** The non-required `visual-windows` job now
> runs `visual.spec.ts` on every PR and push to `main`, so its 66 tests can red on drift.
> `visual-baseline-thumbnails.spec.ts` remains outside CI because #322 proved one of its
> captures is nondeterministic on `windows-2022`; its 15 baselines can still stale silently.
> The other three of its 18 captures are `BYTE_GATE_EXEMPT` and have no PNG. That is
> precisely how the broader condition #304 documented arose. Treat the thumbnail corpus
> after the pin as unmeasured until it is re-run locally.
>
> **Equally, do not assume the reverse.** "A CSS/template change landed, therefore the
> corpus is stale" is a hypothesis, not a finding, and it has already been wrong once:
> **#317 was a genuine rendering fix** (`templates/workout_plan.html`
> `style="display: none"` → `hidden`, plus `#superset-actions .btn[hidden]{display:none
> !important}` so the Unlink button actually hides) that shipped with **zero baselines
> regenerated** — and it moved **no capture at all**. The reason is mechanical and worth
> keeping: the parent `#superset-actions` container is itself `display: none` in rest
> state, so the fix changes visibility *inside an already-hidden container* and only
> manifests after a user selects exercises. **The visual suites capture rest state**, so
> interaction-state fixes are pixel-invisible to them. Verified by compare at `21df713`:
> 66 + 18 passed, nothing written.
>
> The rule that follows: **run the compare before regenerating anything.** Regenerating
> "because a rendering change landed" would have rewritten 81 reviewed PNGs here for no
> pixel reason, and every regeneration costs an owner by-eye review.
>
> **What that green does not prove.** It is a byte comparison over the 66 + 15 captures
> that still *have* baselines. The five captures in `BYTE_GATE_EXEMPT`
> (`e2e/visual-helpers.ts`) are not among them — see the note under the table below. And
> the owner's by-eye approval in #309 attests that the *regenerated pixels* were reviewed,
> not that every future diff is safe to accept.
>
> **Windows now has a CI path for the stable primary suite.** `ci.yml` carries a
> `visual-windows` job on **every PR and every push to `main`**, pinned to `windows-2022`,
> running the 66-test `visual.spec.ts` suite with `PW_VISUAL_SEED=1`. A CSS or template
> change that invalidates that suite's win32 corpus now reds a check instead of going
> unnoticed.
>
> **The long-standing assumption that this was impossible is disproven.** #304 argued a
> Windows CI job was impractical because `e2e/__screenshots__/win32/` was generated on the
> owner's **local** machine (#309) rather than by a workflow, so runner rendering "would"
> differ — different Chromium build, font set, DirectWrite. **That was never measured.** It
> was measured on 2026-08-10, deep-gate run
> [31437353755](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/31437353755)
> on `windows-2022`: `Running 84 tests using 1 worker` → **`84 passed (2.8m)`**. Five of
> those tests are `BYTE_GATE_EXEMPT` and capture nothing, so the run wrote **81** captures —
> 66 from `visual.spec.ts`, 15 from `visual-baseline-thumbnails.spec.ts` — and every one
> matched the local corpus byte for byte, zero failures. (`visual.spec.ts` has 66 tests
> *and* 66 captures: its two segmented `user-profile-mobile` tests add two files and its two
> exemptions remove two. The counts coincide; they are not the same quantity.) The 66
> primary tests then passed on both #322 attempts. **The renderers agree for that primary
> corpus, so it is portable between them.**
>
> **The thumbnail suite is not in this job.** #322's two CI attempts both failed
> `plan-desktop-light-simple`; its diff varied within a single Playwright attempt
> (including 40,504 → 13,067 → 27,688 pixels), which proves a rendering race rather than
> a stale baseline. The other 17 tests did not run because the describe is serial. No
> tolerance, retry, exemption or PNG was changed. Fix the race before widening the job to
> `visual-baseline-thumbnails.spec.ts`; until then its **15** baseline-backed captures
> retain the silent-stale window.
>
> **CI still cannot produce a baseline.** The job is compare-only — no generate mode,
> `--update-snapshots` never passed, and a final step fails it if anything under
> `e2e/__screenshots__` changed during the run, because Playwright *creates* a missing
> baseline rather than failing. `e2e/__screenshots__/win32` still changes only through a
> reviewed local run.
>
> **The pin is load-bearing.** The renderer agreement is a property of `windows-2022` plus
> the Chromium pinned by `package.json`; `windows-latest` is a moving alias and an image
> promotion would move fonts underneath the gate. If this job ever reds across many
> unrelated captures at once, suspect the runner image or a Playwright bump before
> suspecting the diff.
>
> **It is not yet a *required* context.** Adding it to branch protection is a separate owner
> action — and note that check names are exact-match there, so the job's name must not be
> edited casually once it is required.
>
> **Per-PR CI covers `visual.spec.ts`, not the thumbnail suite.** The 66 primary tests run
> in `ci.yml`; `visual-baseline-thumbnails.spec.ts` remains an opt-in deep-gate/local
> check. A green PR is therefore evidence about the primary win32 corpus only, not the 18
> thumbnail captures.
>
> The two WP4.0 entries below remain accurate as *history* — they are the two defects
> that were known when the corpus was current — and their "never rebaseline, never gate
> on an exact pixel count, both are bands" rules still bind. Read the table as a record
> of those two, **not** as a complete list of what a Windows run reds on today.
>
> **Scope of the correction:** it covers `visual.spec.ts` only (66 tests/platform). Entry
> 2 lives in `visual-baseline-thumbnails.spec.ts` (18 tests), which was **not** exercised
> by that measurement and is therefore neither confirmed nor cleared by it.
>
> **Trap that corrupts any two-run visual comparison.** Playwright **creates** a missing
> baseline instead of erroring rather than failing cleanly. The specific instance that
> corrupted the measurement above is **fixed**: the four
> `user-profile-mobile-{dark,light}-segment-{1,2}.png` files were missing from win32
> because `expectFullPageScreenshot` segments that page and only the **linux** set had
> been regenerated in #281 — **#309 added the win32 four**, and both platforms now carry
> them, so no `visual.spec.ts` capture is missing on either. The general hazard still
> binds whenever a capture is added or renamed:
> 1. run 1 *fails* a missing baseline while creating it and run 2 then *passes* it, so a
>    control-then-candidate comparison silently measures **run order**. Delete any
>    auto-created file before each run, or the comparison is worthless.
> 2. auto-created files land as untracked, so a broad `git add` commits an accidental
>    rebaseline. Check `git status --porcelain e2e/__screenshots__` after every visual
>    run; the tree should stay at **162 tracked = 162 on disk** — 160 before #309, which
>    was a net **+2** on win32 (**−2** unsegmented `user-profile-mobile-{dark,light}.png`,
>    **+4** segmented); 170 before #298 removed ten.

*Durable ledger of the WP4.0 pair. Neither is a regression; both predate the app.py review.
**Never rebaseline either, and never gate on an exact pixel count — both are bands.***

| # | Test | Spec | Observed | Historical | Status |
|---|---|---|---:|---:|---|
| 1 | `visual baseline: workout-plan › workout-plan desktop dark` | `visual.spec.ts` | 875 px (882 retry) | band 875/882 ∪ 1,039/1,046 | **historical accepted residual** — animated navbar logo |
| 2 | `§4 visual baseline — workout_plan thumbnails › plan-desktop-light-advanced` | `visual-baseline-thumbnails.spec.ts` | **6,084 px** (6,098 retry) | **6,262 px** | **historical accepted residual** — see below |

> **Neither entry is byte-compared any more, and #309's green does not speak to either.**
> Both capture names sit in `BYTE_GATE_EXEMPT` (`e2e/visual-helpers.ts`), and
> `tests/test_visual_capture_contracts.py::test_the_exempt_captures_have_no_baseline_on_either_platform`
> pins that **all five exempt captures have no PNG on either platform** — verified: zero
> committed files for `workout-plan-desktop-{light,dark}` and
> `plan-desktop-{light-advanced,dark-advanced,dark-simple}`. So the 66 + 18 passing runs
> above render these two pages but perform **no pixel diff** on them; they are not
> evidence that the two observations below are fixed.
>
> That exemption is **#298's** doing, not #309's. Their coverage moved to
> `e2e/workout-plan-desktop-contract.spec.ts`, which asserts the same properties through
> computed style, geometry and DOM structure. The two rows remain as historical observations
> about rendering, but ADR-011 closed them as policy residuals on 2026-08-30. No byte gate measures
> them; the pinned semantic contract is their terminal protection.

**Entry 2 — `plan-desktop-light-advanced`, recorded explicitly (2026-08-01).**

- **Failure:** 6,084 px differing (6,098 on the in-run retry), ratio 0.01.
- **Reproduction:** re-run of the same spec, same seed, same host at the **pre-P4 commit
  `99c5a36`** reproduces it exactly — one failure plus 16 serial skips. Therefore
  **pre-existing and NOT caused by app.py-review P4 (`16a4e53`)**; a `?v=` query string cannot
  change rendering, and the differing pixels sit on the skip-link and a navbar element, not on
  thumbnail content.
- **Classification:** pre-existing, non-P4 defect. It is the second of the two **WP4.0** known reds
  long recorded in this file as the pair *"workout-plan desktop-dark 1,039 px;
  plan-desktop-light-advanced 6,262 px"*.
- **What is new:** only the **pixel-count drift**, 6,262 → 6,084/6,098. Treat it as a band exactly
  as entry 1 already is. Nothing else about it changed.
- **Status: OPEN, deferred for a separate fix decision.** Not owned by the app.py review plan, which
  is closed. See [`APP_PY_REVIEW_PLAN.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/APP_PY_REVIEW_PLAN.md) §7a for the measurement context.

**Reading these correctly.** A failure inside `visual-baseline-thumbnails.spec.ts` skips the
remainder of that spec — `e2e/visual-baseline-thumbnails.spec.ts:45` sets
`test.describe.configure({ mode: 'serial' })`. The resulting "N did not run" is **serial-mode
collateral, never a documented tail**. And a visual run made *without* `PW_VISUAL_SEED=1` seeds via
`prepare_e2e_db.py` — the user-state-wiped functional seed — which cannot match visual baselines and
reds dozens of tests spuriously; that is a harness misconfiguration, not a product defect.

### Known LINUX visual reds — stale baselines after the WP4.4 CSS arc (2026-08-02)

> **CLOSED 2026-08-04 — this ledger is history, not current state.** The Linux gate is
> green: all seven deep-gate jobs pass, `visual-linux` included, across three consecutive
> post-merge compares at `f8988f9` (100 passed each, zero retries, zero flaky). The
> baselines were brought current by #294 (`73c5c46`) and #298 (`f8988f9`). The measured
> scale, cause and diff figures below are retained as the dated record of the 2026-08-02
> condition — **do not read them as today's state, and do not re-run the unblock
> sequence.** Current state and authority: the 2026-08-04 lead block in `## Current State`,
> then [`visual_determinism/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md) §8.

*Separate ledger, separate platform, separate cause. **Do not conflate these with the Windows pair
above.*** The Windows ledger is two deferred defects. This is a whole baseline set that has fallen
behind the CSS it describes.

- **Where:** the `visual-linux` job in `deep-gate.yml`, against `e2e/__screenshots__/linux/`.
- **Scale:** **11 failed, 57 passed, 16 did not run** on deep-gate run
  [30722690389](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/30722690389)
  (`44fe838`), reproduced on `30721970863` (`d49cc80`). Because the suite is serial, **11 is a floor,
  not the count**. `visual-linux` is the *only* failing deep-gate job — all six others pass.
- **Cause:** the 84 committed Linux PNGs were last written by `46e340e` (2026-07-27, **WP4.4-a**, the
  first packet of the shared-bundle CSS arc). **57 commits touching `scss/` / `static/css/` /
  `templates/` landed after that** — the rest of the arc (b→k, P1, P2). The baselines describe a
  rendering that no longer exists.
- **Diffs range 807 px → 93,671 px** against a 800 px oracle, across `welcome`, `workout-plan`
  light+dark, `workout-log` light+dark, `weekly-summary`, `session-summary`, `progression`,
  `body-composition`, `volume-splitter` and `plan-desktop-light-advanced`.
- **Status (2026-08-02, as written): OPEN — blocks the Phase 4 / D3 scheduled deep-gate.** The
  unblock is an **owner action**: deep-gate `workflow_dispatch` with
  `run_visual=true, visual_mode=generate`, then download `visual-baselines-linux`, **review the
  PNGs by eye**, and commit. The workflow is built so CI never pushes pixels. That review is also
  the only thing that can tell expected CSS-arc drift apart from a real regression hiding among the
  eleven — **pixel counts alone cannot**, and this entry does not claim otherwise.
  **→ Status 2026-08-04: CLOSED.** That sequence was carried out and reviewed; the gate is green
  and D3's visual precondition is satisfied. Nothing here is outstanding.
- **Do not** raise `maxDiffPixels`. That prohibition still stands and was honoured — the oracle is
  still 800 px with `threshold: 0`. The companion clause *"do not add the weekly `schedule:`
  trigger until a compare run is green"* has had its condition met (eight consecutive clean
  compares), so scheduling is now *actionable*; it is still **not authorized and not implemented**,
  and remains a separate owner decision. Full diagnosis of the original condition:
  [`TESTING_STRATEGY_PLANNING.md` §8.7](../../../TESTING_STRATEGY_PLANNING.md).


> **2026-07-29 — Owner-directed runtime alignment:** Python **3.14.6+** is now
> the repository-wide minimum for source runs, tests, CI and executable builds.
> `.python-version` pins the exact CI interpreter; Pyright targets 3.14; runtime
> and Windows entry points select the registered pinned minor and reject older
> registered or retained-venv interpreters.
> All pinned runtime/build dependencies were resolved in an isolated CPython
> 3.14.6 environment. This tooling/runtime-policy change does not alter the
> WP4.4 packet ordering or next-safe-step below.
>
> **2026-08-01 — WP4.4 IS COMPLETE. The `i` → `j` → `k` tail is merged
> and the arc is closed.** Every packet from `a` to `k` has landed. `i` merged as
> `5f7b5ac` (PR #212) with an in-scope corrective at `666471e` (PR #215); `j`
> merged as `47c7687` (PR #216); `k` is this closeout.
>
> **The arc removed 539 net lines from the seven shared bundles and changed
> nothing observable.** A whole-page computed differential between the arc base
> `46e340e` and the arc end reports **0 differences across 2,275,668 computed
> values** in both themes, 66 contexts, 0 element drift. Stylelint across the
> seven surfaces fell **2,883 → 2,751 (−132)**, with every surface down;
> `!important` fell by 48. Full evidence and the three open proposals are in
> [`CSS_PHASE4_WP4_4_K_INTEGRATION_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_K_INTEGRATION_EVIDENCE.md).
>
> **Do not quote the WP4.1 per-surface Stylelint baseline as WP4.4's
> contribution.** Against it `components.css` reads +143 and the arc reads +70,
> which would report this arc as a regression. Those figures were taken at
> `9ee7638`, before WP4.3; `components.css` was already 1,989 when WP4.4 began.
> The arc-base measurement above is the correct comparison.
>
> Still deferred and untouched: the **235** declarations WP4.4-h withheld (C8),
> the superset dark-tint gap (G4), and unlinking `theme-dark.css` (R4).
> Historical context for the tail:
> [`N4_CONTINUATION_AUTHORITY.md`](../../../css_phase4_wp4_4/N4_CONTINUATION_AUTHORITY.md)
> and [`EXECUTION_HANDOFF_I_K.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_phase4_wp4_4/EXECUTION_HANDOFF_I_K.md).
>
> | Packet | PR | Squash | Nature |
> |---|---|---|---|
> | **a** shared-surface baseline + cascade harness | #187 | `46e340e` | read-only, no production CSS |
> | **c** `motion.css` dead success paint | #188 | `1b13bfc` | pure deletion, 3 declarations |
> | **b** `base.css` four dead rule blocks | #192 | `3bec677` | pure deletion, −44 lines |
> | **e** `layout.css` 34 unreachable rule blocks | #195 | `1346a35` | pure deletion, −218 lines, 0 insertions |
> | **d1** `a11y.css` superseded scale/menu generation | #197 | `59e5b10` | pure deletion, −99 lines, 0 insertions |
> | **f1** `navbar.css` unreachable legacy fallback | #199 | `1127486` | pure deletion, −6 lines, 0 insertions |
> | **d2** `a11y.css` `!important` re-weighting | #201 | `0a912d9` | 1 annotation de-weighted; 50 retained |
> | **f2** `navbar.css` generation consolidation | #205 | `6a5465c` | 3 exact duplicate rules folded; layer/importance frozen |
> | **g** `components.css` read-only cascade audit | #207 | `4b7ca58` | read-only; 342 zero-winner nominations, 0 deletions |
> | **g-correction** zero-winner terminology | #209 | `a895cb0` | documentation only, 1 file |
> | **h** `components.css` certified dead declarations | #208 | `b2b1cb7` | 101 declarations deleted, −138 lines |
> | **visual harness prerequisite** | #211 | `1019d34` | inert Progression hook + property-level determinism correction; no snapshot or effective-render change |
>
> **Execution order — fully discharged:**
>
> ```
> a ✔ → c ✔ → b ✔ → e ✔ → d1 ✔ → f1 ✔ → d2 ✔ → f2 ✔ → g ✔ → h ✔ → N4 ✔ → helper ✔ → i ✔ → j ✔ → k ✔
> ```
>
> **No packet in this arc is next. Do not dispatch one.** The `i` → `j` → `k`
> tail merged on 2026-07-31/08-01; the three open closeout proposals and their
> sequencing are in `## Next Safe Step`.
>
> > **Superseded 2026-08-01.** These two blocks previously showed `i ▶ → j → k`
> > and read *"Packet i is next and active."* Correct on 2026-07-31. Packet `k`
> > added the completion block at the top of this section but left these
> > unmarked, so the same section asserted both outcomes at once.
>
> ### N4 checkpoint — DISCHARGED
>
> N4 requires that, before any WP4.4-i edit, i's **enumerated repair shape** and
> **both pre-change inventories** are presented and approved. Both inventories are
> prepared and merged; **the owner approved the continuation on 2026-07-31.**
>
> | N4 deliverable | State |
> |---|---|
> | Inventory A — the complete `:is()` family | ✔ [`CSS_PHASE4_WP4_4_N4_INVENTORY_A_IS_FAMILY.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_N4_INVENTORY_A_IS_FAMILY.md) |
> | Inventory B — G3 Workout Log regions A–C | ✔ [`CSS_PHASE4_WP4_4_N4_INVENTORY_B_REGIONS_ABC.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_N4_INVENTORY_B_REGIONS_ABC.md) |
> | Enumerated repair shape | ✔ presented (N9 admits two CSS-local shapes) |
> | **Owner approval** | **✔ GIVEN — see the continuation authority** |
>
> Per **N3**, i may still end in abandonment, and that outcome is pre-authorized
> as an acceptable arc result, not a failure.
>
> **The separate Packet-a layer-span decision is resolved for this arc: DEFER.**
> WP4.4-h withheld **235** measured-dead declarations because deleting them
> would move `components.css`'s `@layer workout` span (`openLine 3539 /
> closeLine 4104`) and red a contract outside h's write set. Recovering them
> requires re-pinning that span. **Do not re-pin or touch them during i–k; record a
> separately certified future packet at closeout.**
>
> ### The binding lesson from g + h
>
> **A zero-winner ownership result is not a removal verdict.** An
> inline-`!important` sentinel proves only that a selector reaches an element and
> that the probe restores cleanly. **Only a removal oracle grants deletion
> authority.** WP4.4-g's census nominated 342 zero-winners; WP4.4-h's removal
> oracle proved **35 of them are live on removal**. Of the 336 that entered the
> 264-context certification run, the split was **35 removal-live / 180
> `deadCertified` / 121 unmatched**; the remaining six (D384–D389) never entered
> it. Any future packet that reads "won zero longhands" as "safe to delete" is
> repeating an error this arc has already measured.
>
> **WP4.4-h outcome — 101 of 388 measured-dead declarations deleted, and the gap
> is the point.** Shipped: **101 declarations**, **138 lines**, **20 `!important`
> declarations**, **87 cuts**, **11 whole rules** deleted from `components.css`.
> `components.css` SHA-256 after:
> `883e6aa85564c42b36ca801529081b279f119e5c99a539dc235bc84d72107964`.
>
> **What h withheld, and why each exclusion is pinned as a count rather than as
> prose:**
>
> | Withheld | Declarations | Reason |
> |---|---:|---|
> | Packet-a layer-span pin | **235** | dead by measurement, but the only legal deletion window is lines 4105–5345; deleting earlier moves the frozen `@layer workout` span. **Separate owner decision.** |
> | `.btn.btn-video` family | **18** | no differential blast coverage — appears only in the seeded DOM, so removal cannot be structurally certified |
> | Removal-oracle withdrawals | **2** | 1 proved live, 1 never probed |
> | `.value-changed` | **6** | reachable only through a JavaScript-applied class (M10 / PR#3) |
> | `:is()` family | **0** | **none eligible and none touched** — the whole family belongs to i, owner-gated under N4 |
> | Custom properties / pseudo-state / pseudo-element / keyframe steps | 0 each | never eligible (M9, M12) |
>
> **Region H is unchanged.** It is locked byte-for-byte by `REGION_H_SHA256`
> (`tests/test_css_cascade_contracts.py:43`) and lives in
> `pages-workout-log.css`; h wrote one production file, `components.css`, so G9
> holds by construction as well as by rule. Note that G9/Region H is a **different
> lock from G3/regions A–C** — h's Region H finding does not discharge G3, which
> is why Inventory B exists.
>
> Evidence:
> [`CSS_PHASE4_WP4_4_H_COMPONENTS_DEAD_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_H_COMPONENTS_DEAD_EVIDENCE.md)
> and
> [`CSS_PHASE4_WP4_4_G_COMPONENTS_AUDIT_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_G_COMPONENTS_AUDIT_EVIDENCE.md)
> (terminology-corrected).
>
> > **Superseded 2026-07-31.** This block previously read *"EIGHT of eleven
> > packets are merged"* and *"`g` is next."* Both were correct on 2026-07-30 and
> > are stale now that `g` (#207), the g terminology correction (#209) and `h`
> > (#208) have all merged. **Every statement anywhere in this file that names a
> > next packet for WP4.4 is superseded: no packet is next.**
>
> **WP4.4-f2 outcome — consolidation stopped at the ownership bar.** Three
> exact duplicate source rules were folded into their existing generation
> owners: the layered navbar scrollbar declarations, layered dark-toggle
> defaults, and identical-match-set calm container declarations. Style rules
> **193 → 190**, declarations **692 → 690**, physical lines **1,536 → 1,533**.
> The single `@layer navbar` block remains at lines 6–883; all **93**
> `!important` occurrences, all **72** custom-property declarations, layer
> membership, and `--nav-gap` / `--nav-padding-y` / `--nav-padding-x` are
> unchanged. The 155 f1 nominations and remaining near-duplicate media
> conditions were not chased.
>
> **Exact ownership and M6a controls passed.** The consolidated scrollbar and
> light-theme toggle background remain live winners; mobile container
> `max-width` and row gap remain live, while the desktop base `max-width`
> remains overridden. The exhaustive post matrix produced **486/486** green
> candidate, restore and focus checks. A genuinely transitioned known-live
> control exposed **7** live `CSSTransition` objects, settled them outside the
> cascade, and failed under `--no-settle` as required.
>
> Gates: contracts **62 passed**, full pytest **2,271 passed / 1 skipped**,
> required functional/navigation/accessibility Chromium **127 passed** plus
> `fatigue.spec.ts` **8 passed**, visual **65 / 1 ledgered red** at
> 875/882/875 px inside the established band *(historical — that ledgered red is
> `workout-plan-desktop-dark`, byte-gate-exempt since #298 with no baseline on either
> platform, so the figure cannot be reproduced today)*, Stylelint **−5** across the seven
> surfaces with no category increase, and all 14 PR checks green. Evidence:
> [`CSS_PHASE4_WP4_4_F2_NAVBAR_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_F2_NAVBAR_EVIDENCE.md).
>
> **WP4.4-d2 outcome — one certified annotation is the correct yield.** All 51
> `!important` annotations remaining in `a11y.css` were adjudicated.
> `.is-invalid { box-shadow }` was de-weighted and remains the same effective
> owner wherever it owned before. `!important` **51 → 50**; declarations
> **240 → 240**, style rules **94 → 94**, custom properties **17 → 17** and
> `@layer` **0 → 0**. No selector, value, declaration, rule order or media
> placement changed.
>
> **The second apparent candidate failed certification and was retained.**
> The broad census called
> `.selection-field.has-validation-error label { color }` removable, but its
> synthetic never constructed the exact doubly-matched label: it added
> `has-validation-error` to `.selection-field`, never to
> `.cascade-dropdown-wrapper`. A targeted exact-structure probe found that
> de-weighting moves ownership to the later `pages-workout-plan.css:4449` rule
> in **15/15** light-mode measurements, despite an identical computed value.
> This is the binding reason a census oracle needs a declaration-owner
> adjudicator behind it.
>
> **M6a correction from d2: the CSS-only transition suppressor is beatable.**
> The unlayered universal `transition: none !important` loses to layered
> `!important` under the inversion and to more-specific unlayered
> `!important`. `d2` settled `CSSTransition` objects through the Web Animations
> API and proved CTLF's `--no-settle` red path. The committed
> `scripts/css_audit/runtime_probe.mjs` still carries the beatable suppressor;
> no remaining packet may assume that stylesheet rule alone enforces M6a.
>
> Gates: contracts **22 passed / 22 red paths proven**, pytest **2,268 passed /
> 1 skipped**, nine functional specs **127 passed**, visual **65 passed / 1
> ledgered red** inside the established band, Stylelint **−1** with no other
> rule increased, and all 14 PR checks green. Evidence:
> [`CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md).
>
> **WP4.4-f1 outcome — a small diff is the correct outcome here.** `f1` deleted
> exactly **one** rule, `body:not(:has(#navbar)) .navbar` (−6 lines), against a
> plan projection of −150 to −400. The projection is not an acceptance
> criterion and scope was not widened to approach it. `navbar.css` is linked
> only from `base.html:22`, which renders `#navbar` unconditionally, so that
> selector's guard is unsatisfiable in every document that loads the file;
> census agreed at 0/522 contexts.
>
> **The "three live generations" count is now established, not assumed** —
> layered scoped (103 rules), legacy `.navbar` fallback (2), unlayered override
> tail (89), plus 5 `@keyframes` steps.
>
> **Binding retention finding: generation B is NOT dead legacy, and the file's
> own comments lie about it.** `navbar.css:885` and `:893` describe the
> `.navbar` rule as an overridden legacy fallback that "only applies outside
> #navbar". It is the live winner: it is **unlayered** while
> `#navbar { position: sticky }` sits inside `@layer navbar`, so for *normal*
> declarations the class selector beats the ID selector and `position: fixed` is
> what the browser computes — corroborated by WP4.4-a §5 defect 5, which had to
> clip captures below a **fixed** top bar. A packet trusting those comments
> would unpin the navbar. Retained whole and contract-pinned, layer membership
> included.
>
> **Method addition carried forward: a selector relaxation that is not provably
> a superset manufactures deadness.** `f1`'s first census run nominated 39
> rules and **38 were instrumentation artifacts** — `>` combinators corrupted,
> substitution run inside `:not()` producing the invalid `:not()`, `@keyframes`
> steps parsed as style rules, and a CDP `styleSheetAdded` listener attached
> *after* `CSS.enable` (which reported 0 matched declarations and would have
> made every rule look cascade-dead). Every one was caught by a control, not by
> reading the verdicts.
>
> **The animated-logo known-red band is 875/882 ∪ 1,039/1,046.** `f1` measured
> **875 px, 882 on retry**, reproducing `b` and `c` exactly. A same-CSS pixel
> control with `navbar.css` restored byte-identical to `main` produced the
> identical 875/882, so the count is independent of the packet. Treat it as a
> band, never a constant, and never "fix" it by raising `maxDiffPixels`.
>
> **`f2` disposition of the two `f1` findings:** (1) **155
> matched-but-never-winning `navbar.css` declarations** were nominated by a
> declaration-owner sweep over 150 states and remain **NOT certified**; all 155
> are retained. (2) `f2` adjudicated exact source structures and consolidated
> only three owner-proven duplicates. It did not chase the remaining
> near-duplicate media conditions (`max-width: 991px` vs `991.98px`) or use a
> broad census verdict as certification.
>
> **WP4.4-e outcome and the method lesson worth carrying.** The plan carried
> **one** candidate into `e` (`body.dark-mode`); the audit found **42**
> fully-unreachable rules, including an entire `.tbl-col-chooser` widget the app
> has never rendered. 34 blocks were deleted; 9 were deferred.
>
> `body.dark-mode` was re-proved rather than inherited, and cleared on the right
> basis: the rule *is* functional (all seven `--tbl-*` tokens change in 11/22
> contexts) but its selector is *never satisfied*. Deleted on **unreachability**,
> **not** the ordinary non-winner rule — which does not apply to custom
> properties, and that block declared only custom properties.
>
> **Binding method addition: a rest-state differential cannot falsify an
> unreachable rule.** If nothing carries the class, deleting the rule changes
> nothing on any rendered page, so a zero-diff result is *consistent with*
> deadness but is not proof of it. Pair it with (a) a runtime **full-selector**
> census taken before any synthetic is injected, and (b) synthetic injection
> whose control fails the selector by exactly one compound, reading properties
> **derived from the rule's own declarations**.
>
> Four instrumentation defects were caught by controls before anything was
> deleted, every one pointing the deletion-favourable way: hand-written property
> lists; a single-viewport probe blind to `@media`-gated rules; a census counting
> the leaf class (Bootstrap's shared `.row` / `.active`) instead of the full
> selector; and a control byte-identical to its own test element when the leaf is
> a bare tag. Full detail in
> [`CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md) §3f.
>
> Also recorded there: **FontAwesome 5.15.4 independently defines `.sr-only`**
> (`templates/base.html:16`, CDN-only, no fallback), with a `white-space: nowrap`
> residual versus the deleted `layout.css` copy.
>
> > **Superseded 2026-07-29 (later).** This block previously listed three merged
> > packets with `e` next. `e` merged in PR #195.
>
> **WP4.4-b** deleted the `.skeleton` block beaten by `motion.css` at equal
> specificity, plus the three unreachable classes `.loading-spinner`,
> `.fade-enter` and `.fade-enter-active`. All 12 `:root` custom properties were
> retained and contract-pinned under M9 — no custom property was deleted under
> the ordinary non-winner rule. Gates: packet contracts **8 passed**, full
> pytest **2,204 passed / 1 skipped**, the five required specs **68 passed**,
> visual **65 passed / 1 ledgered known red**, Stylelint **−2** with no rule
> increased. Evidence:
> [`CSS_PHASE4_WP4_4_B_BASE_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_B_BASE_EVIDENCE.md).
>
> > **Superseded 2026-07-29.** This block previously read *"Packet WP4.4-a is
> > COMPLETE … and packet WP4.4-c is COMPLETE … `b`, `d1`, `e` and `f1` are now
> > eligible and none is started."* Correct on 2026-07-28; stale once PR #192
> > merged `b`. Retained because the `c`-first-discharge reasoning below still
> > stands.
>
> **WP4.4-c** deleted the three cascade-dead `.is-success` paint declarations
> from `motion.css`, retaining the `success-pulse` animation. `.is-success` is
> applied only to `#add_exercise_btn`, which never renders those three
> properties from `motion.css`.
>
> **What actually beats them — the layered `!important` inversion (G10 / A6).**
> Several rules match this element. The winner is the layered one; every
> unlayered rule is a fallback that never renders:
>
> | Source | Layer | Verdict |
> |---|---|---|
> | `motion.css` `.is-success`, specificity `(0,1,0)` | unlayered, `!important` | deleted, proven non-winner |
> | `components.css:242` `#add_exercise_btn.btn`, specificity `(1,1,0)` | unlayered, `!important` | **runner-up only** — an unlayered fallback that never renders |
> | `components.css:3154` `.btn.btn-calm-primary`, specificity `(0,2,0)` | unlayered, `!important` | runner-up only, same reason |
> | `components.css:3540-3548` `#workout[data-page="workout-plan"] .btn.btn-calm-primary` | **inside `@layer workout`**, `!important` | **the actual winner** |
>
> **Important-layer ordering is resolved before specificity.** For `!important`
> declarations layer order is inverted, so the explicit `workout` layer outranks
> the implicit final unlayered layer — the layered rule wins regardless of the
> unlayered rules being more specific. Specificity is only the tie-break *within*
> a layer, which is why `components.css:242` outranks `.is-success` yet still
> never paints.
>
> The computed values settle it: the merged evidence records
> `background-color: rgb(76, 110, 245)` and `color: rgb(255, 255, 255)` — that is
> `var(--accent)` `#4c6ef5` and `var(--accent-ink)` from the layered accent rule,
> **not** line 242's seafoam `#98DFD6` / `#006D77`.
>
> **Method note, recorded because it produced a wrong answer.** An audit that
> greps only for the literal `#add_exercise_btn` finds lines 242/248/254 and
> misses `.btn.btn-calm-primary` entirely. The element is
> `class="btn btn-primary btn-calm-primary"`
> ([`templates/workout_plan.html:247`](../../../../templates/workout_plan.html)) inside
> `<div id="workout" data-page="workout-plan">` (line 10), so the generic
> selector matches it. **Resolve ownership against the element's real classes and
> ancestors, never by ID-literal search.** Per ruling
> F1 the packet did **not** rely on `visual.spec.ts` — `prepareForScreenshot()`
> zeroes animation and transition before capture, so it cannot falsify this
> packet. Ownership was resolved over `CSS.getMatchedStylesForNode` across 11
> routes × 2 themes under both `prefers-reduced-motion` states, with **0
> motion-record differences**. It also re-pinned the Packet-a baseline contract
> to verify the seven surfaces at the baseline's own `sourceCommit`, and added
> an ancestry assertion so a pin to an unreachable pre-squash commit reds
> readably instead of dying on a fresh clone.
>
> WP4.4-a was read-only — **no production CSS changed**. It delivered the
> measured baseline every later packet must cite
> ([`CSS_PHASE4_WP4_4_A_BASELINE.json`](../../../CSS_PHASE4_WP4_4_A_BASELINE.json)), the
> committed cascade harness under `scripts/css_audit/`, and nine contracts each
> proven to fail before acceptance. Evidence:
> [`CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md`](../../../CSS_PHASE4_WP4_4_A_BASELINE_EVIDENCE.md).
>
> **Harness self-checks: 22/22 contexts pass** same-CSS control, sentinel and
> 0-tolerance pixel control, on consecutive full-matrix runs. The M4 resolution
> check compares **9,842 ordered cascade pairs** against Chrome's own
> matched-rule data with **0 inversions**. Every self-check failed first, and
> each failure was a real defect — the most important is now binding method rule
> **M6a**.
>
> **M6a (binding on every remaining WP4.4 packet).** *Suppress transitions
> before applying, reading AND removing a sentinel.* A sentinel written to a
> transitioned property reads back its **pre-sentinel** value for the transition
> duration, so `getComputedStyle` reports "no effect" on an element the sentinel
> reached perfectly — a false deadness verdict. Inline `!important` does not
> help; the lag is in the computed value, not the cascade. Measured live on
> `header` and `select`, which carry `transition: all 0.3s`.
>
> **Corrections that supersede the plan's projections** (detail in Plan v2
> §"Measured corrections from Packet a", C1–C8):
>
> - The shared `:is()` family specificity range is **(1,3,0)–(1,5,3)**, not
>   (1,3,1)/(1,3,2). **19 `:is(` tokens = 17 rules.** Packet `i` may not assume
>   a uniform family specificity.
> - The visual matrix is **66 tests per platform** (11 pages), not 60. N7
>   authorized `/fatigue` baseline **creation** on Windows *and* Linux; zero
>   existing snapshots were modified. `.claude/rules/testing.md` corrected
>   48 → 66.
> - **`templates/error.html` is not reachable by a 404.** `app.py:194` returns a
>   hard-coded inline document with **no stylesheet link**; `error.html` renders
>   only when a route handler catches an exception. No packet may treat a bad
>   URL as exercising it.
> - Seven-surface Stylelint is **2,883** (`components.css` **1,989**), not the
>   projected 2,681/1,787. V4's thresholds of 86/8 were *global* WP4.1 figures;
>   the true seven-surface values are **26/2**.
> - **Eleven inherited Linux `desktop` reds across two spec files** and the
>   **eight uncertifiable Welcome elements** are ledgered machine-readably in
>   [`CSS_PHASE4_WP4_4_LINUX_INHERITED_REDS.json`](../../../CSS_PHASE4_WP4_4_LINUX_INHERITED_REDS.json).
>   N8 packets (h, i, j, k) reconcile against it. **Do not rebaseline the
>   eleven**, and **no packet may classify a declaration affecting those eight
>   elements as dead using the rest-state harness.** *Corrected from ten under
>   proposal P1 — the `visual-baseline-thumbnails.spec.ts` red was omitted
>   because the ledger's v1 shape held only one spec file.*
>
> **WP4.4-c (`motion.css`) is COMPLETE — PR #188, squash `1b13bfc`.** Superseded
> 2026-07-28; this paragraph previously read "Next: WP4.4-c" and stated the
> merge-ordering constraint in the future tense. Its primary proof was the
> Packet-a motion oracle under both `reduce` and `no-preference` with M6a
> applied; `visual.spec.ts` was a **backstop only**, because it neutralizes
> motion before every capture (F1). No Linux deep gate ran at `c` under N8, and
> no snapshots were updated. The **`c`-before-`b`/`d1`/`e`/`f1` constraint is
> discharged** — it existed because `c` changes the oracle environment those
> packets depend on, and `c` has now merged.
>
> **2026-07-27 — WP4.3j-d-hover-paint is COMPLETE in PR #186.**
> Exactly four declarations are gone from the two retained Region G Workout Log
> hover rules: light/dark `background` and `box-shadow`. Both selector lists and
> both live filters are byte-identical; the rules are now filter-only.
> `!important` **217 → 213**, Stylelint total **5,498 → 5,490** and focused
> **431 → 423**, with no category increase.
>
> **Real-hover proof:** 51 targets × 36 properties × 6 contexts = **11,016**
> records, with **0 computed-value differences, 0 declaration-owner differences,
> and 6/6 byte-identical frame captures**. Same-CSS controls were 0 before and
> after in all contexts; resolution self-check was **2,924 / 0 mismatches per
> side**; sentinels were **24/24 effective per side**. The known-live filters
> remained the winning owners 6/6. Positive control: **408 records lost
> candidates and 0 gained any**; rule counts stayed fixed.
>
> The previous Region H sha256 contract was over-broad: its first-occurrence
> anchor began inside an earlier deletion note and accidentally covered Region
> G. WP4.3j-d anchors the unique banner, asserts the **282-line** span, and locks
> the corrected hash. The defect caused a false failure, never a false pass. A
> separate hover contract pins both complete selector lists, exact filters,
> filter-only bodies, and the retained Region C hover family; it goes red against
> the full pre-deletion bundle, a removed filter, and a restored background.
>
> Gates: visuals **6/6** update-free, contracts **33/33**, focused functional
> Chromium **33/33**, full pytest **1,859 passed / 1 skipped**. Evidence:
> [`CSS_PHASE4_WP4_3J_D_HOVER_PAINT_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_D_HOVER_PAINT_EVIDENCE.md).
> WP4.4 remains unstarted and owner-gated.
>
> **2026-07-27 — WP4.3j-c-dead SHIPPED: the 37 cascade-dead rules the
> j-c audit nominated are deleted from `static/css/pages-workout-log.css`.**
> Regions **D** (dark cell glass, 3 rules), **E** (positional metric-lane glass,
> 20), **F** (dark-mode visibility, 8) and **six of the eight region-G**
> final-override rules — 69 declarations in all. **Lines 2,025 → 1,621 (−404);
> `!important` 285 → 217 (−68); `@media` unchanged at 9.**
>
> **The audit was treated as a nomination, not as proof.** The branch was cut
> fresh from merged `main` at `69dcf5e`, not continued from the pre-squash audit
> history, and the scope was re-resolved *structurally* — by selector shape and
> declared properties, not by the audit's line numbers. A first attempt keyed on
> region G's line range swept up 26 rules including region H; the shape test
> ("every arm targets `.tbl`/`.tbl--responsive`, not `.workout-log-table`")
> returns exactly 6. The deleter refuses to write on any failed assertion.
>
> **Pre-deletion re-verification:** all 37 rules resolve to exactly one CSSOM
> rule in all six contexts, all 37 genuinely **match** live elements (none is
> merely dead by selector), and **none ever wins** any audited record. The two
> retained region-G hover rules own `filter` — 51 records each.
>
> **Before/after differential: 0 computed-value differences and 0
> declaration-owner differences across 15,336 records**, with **6/6 zero-diff**
> `.workout-log-frame` captures (byte-identical PNGs). Same-CSS control 0
> differing pixels 6/6 on **both** sides; resolution self-check 9,358 checks / 0
> mismatches on both sides; sentinels 38/38 effective per context on both sides;
> 0 unexplained zero-diffs. Owner identity excludes the rule's `order` index,
> which necessarily shifts when 37 rules are removed — comparing it would report
> 15,336 spurious differences.
>
> **Two positive controls that the deletion reached the browser:** matching-rule
> count fell by **exactly 37** in every context (2,196→2,159 / 2,052→2,015 /
> 1,950→1,913), and **5,496 records lost candidates while 0 gained any** — the
> deleted rules were demonstrably in the cascade and demonstrably never winning
> it.
>
> **Retained and contract-asserted:** the two region-G hover rules with their
> exact winning `filter` declarations (not partially cleaned — that is a separate
> decision); regions A, B, C, H and I, with the region-H `(1,5,2)` lane system
> locked **byte-for-byte by sha256**; the nine unverified declarations; the
> transparent 1 px header top border; the five empty media shells, the 992 px
> overflow rule and the late legend query; modal/editable-input/badge styling.
> A third `filter: saturate(…)` remains in the file — the region-C light hover
> loser, out of scope.
>
> **The premise is now protected.** The deadness is conditional on
> `#workout-log-table` keeping `table` and `table-calm`; the contract asserts
> those classes on the template and that no JavaScript removes or toggles them.
> Neither file was modified — the tests only read them.
>
> **Gates:** visuals **6/6** update-free (`PW_VISUAL_SEED=1`, no baseline
> written), contracts **32/32** with the red path proven five ways (whole
> pre-deletion bundle, removing a live hover filter, one byte inside region H,
> resurrecting a region-E rule, dropping `table-calm` from the template), focused
> functional Chromium **33/33**, full pytest **1,858 passed / 1 skipped**.
> **Stylelint total 5,784 → 5,498 and focused 717 → 431 (both −286), no category
> increased** — `declaration-no-important` −68, `declaration-property-value-
> disallowed-list` −56, and **`no-descending-specificity` 200 → 38 (−162)**, the
> biggest category move of the Phase-4 arc. Unlike j-b-dead, where Stylelint
> moved by zero, the whole total-warning reduction comes from this one file.
> Evidence:
> [`CSS_PHASE4_WP4_3J_C_DEAD_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_C_DEAD_EVIDENCE.md).
>
> **Two measured corrections to the j-c audit.** Its projected `71 !important`
> (`285 → 214`) counted region F over a line span that also covers the retained
> editable-input and badge rules; the eight region-F rules carry 8, so the
> measured movement is **68** (`285 → 217`). D (8), E (30) and G (22) match
> exactly. And of the nine unverified declarations it places "all in region H",
> eight are — the ninth is the region-A header `text-transform`. Both regions are
> retained, so the scope is unaffected.
>
> **Method rule added — *every deadness sweep must carry a known-live control.***
> Two new oracle defects each made rules look *deader* than they are: (1)
> `Array.from(rule.style)` enumerates **expanded longhands**, so identifying a
> source rule by comparing its authored property names against `propKey` matched
> nothing for every shorthand-declaring rule — **29 of the 37** reported "matches
> no element"; (2) Chrome **re-serializes `:nth-child(even)` as
> `:nth-child(2n)`**, hiding the other **13**. Both are invisible to the question
> the packet asks — "does it ever win?" answered **0** under the broken *and* the
> fixed matcher — so a run that only checked for wins would have shipped on a
> matcher that matched nothing. What exposed them was the two retained hover
> rules, known live winners, reporting **0 wins**.
>
> **Sequencing constraint discharged.** A WP4.4 repair of the shared `:is()`
> selector would have resurrected these rules; that is why the deletion had to
> come first. WP4.4 remains unstarted and owner-gated.
>
> **2026-07-27 — WP4.3j-c, the preceding packet, was an evidence-only audit; no
> production file changed.** It audited the overlapping header and table-cell
> glass systems in `static/css/pages-workout-log.css` — the base light header and
> cell blocks, their dark counterparts, the comprehensive dark-mode visibility
> block, the final override block, the late frame/table glass block, and the
> shared `components.css` table-cell owner (read only) — across all 17 columns,
> both themes, and desktop/tablet/mobile.
>
> **Headline: the Workout Log table is painted by the shared `components.css`
> `.table.table-calm` system, not by the page's own glass systems.** Of **322**
> distinct declarations audited in regions A–I, **227 never win anywhere**, 31
> are live, 55 mixed, 9 unverified, and **0 are winning-but-overpainted**.
> Regions **D (dark cell, 3 rules), E (metric-lane `nth-child` glass, 20 rules)
> and F (dark-mode visibility, 8 rules)** are dead in their entirety. The cause is
> the ID-bearing `:is()` arm in the shared selector, which exports `(1,3,1)` /
> `(1,3,2)` ID-level specificity to the `.workout-log-page` branch that matches;
> every page-local rule in regions A–G is ID-free at `(0,1,1)`–`(0,4,3)`, so no
> amount of `!important` reaches it. **The one page-local family that does render
> is region H**, the only one written with an ID (`(1,5,2)`) — and the only place
> in the file where the problem was diagnosed rather than answered with more
> `!important`. Regions A–G are a stack of four successive attempts to restyle
> cells that had already lost the cascade.
>
> **Per-column result: the split is 2-way, not 17-way.** Columns 1–4/15–17 are
> owned by `components.css`; columns 5–14 take background and header colour from
> region H. No individual column deviates from its group, and the live
> differentiation is class-driven (`metric-lane`), not positional — a useful
> qualifier on the j-a note about 196 positional `nth-child` rules.
>
> **Audit gates:** same-CSS pixel control **0 differing pixels, 6/6 contexts**;
> resolution self-check **9,358 checks / 0 mismatches**; sentinel probes
> **222/222 verified effective**; **0** unexplained zero-diffs; **15,336**
> ownership records against 2,196/2,052/1,950 matching rules. Evidence:
> [`CSS_PHASE4_WP4_3J_C_AUDIT_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_C_AUDIT_EVIDENCE.md).
>
> **Correction to shipped evidence.** [`CSS_PHASE4_WP4_3J_A_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_A_EVIDENCE.md) records
> that the dark-mode visibility block's `color: #e0e0e0` declarations are "live
> winners, not dead." They are **cascade-dead** — the computed dark cell colour is
> `rgb(238, 241, 246)` from `components.css` `var(--ink-1, #eef1f6)` at `(1,4,2)`.
> The j-a packet is unaffected (it deleted `background-color`, not these), but its
> stated reason for retaining the block was wrong: it ranked a page-local
> declaration against its page-local neighbours instead of against every loaded
> stylesheet — the same error class as the j-b `:is()` trap.
>
> **Deletion candidate documented, NOT authorized, NOT started:** regions D + E +
> F plus 6 of the 8 rules in region G — **37 rules, 436 lines, 71 `!important`** —
> explicitly retaining the L1527/L1538 hover `filter` declarations, which are the
> winning owners of `filter`. The evidence names the exact selectors, the required
> oracle, and the proposed gates. **Do not begin it without new owner approval.**
> Sequencing note: a WP4.4 repair of the shared `:is()` selector would
> **resurrect** regions A–G unless they are deleted first.
>
> **Method rule added — *a probe that changes nothing proves nothing.*** Four
> oracle defects each produced a confident false "dead CSS" verdict before being
> caught: (1) CSSOM cannot expand a `var()`-bearing shorthand, so querying
> longhands alone hid exactly the shared owners that win (338 resolution
> mismatches → 0 after adding shorthand fallback); (2) an injected stylesheet
> sentinel at `(1,1,2)` silently lost to the page's own `(1,5,2)` rules, and its
> zero pixel diff read as deadness — sentinels must be applied **inline
> `!important`** and asserted to have moved the computed value; (3) a running CSS
> transition outranks even important author declarations, so a computed value read
> immediately after applying a sentinel returns the pre-transition value; (4)
> `page.screenshot` does not paint clip regions beyond the viewport — at mobile a
> naive frame-top clip returned a near-blank image and **every** sentinel on it
> read as zero-diff. Also: `img.decode()` on a never-fetched `loading="lazy"`
> image never settles, which hung the run at mobile width.
>
> **2026-07-26 — WP4.3j-b-dead SHIPPED: the deletion packet the j-b
> audit nominated but did not authorize.** It removed the three responsive
> families j-b proved inert from `static/css/pages-workout-log.css`: the complete
> eight-query `RESPONSIVE FRAME ADJUSTMENTS` block, the `thead th` / `td`
> padding/type blocks in the first responsive ladder, and the base
> `.workout-log-frame` `padding: var(--frame-padding, 1.25rem)` declaration.
> **Lines 2,180 → 2,025 (−155); `@media` 17 → 9.**
>
> **The j-b findings were re-proven from scratch, not trusted.** A fresh 14-width
> browser walk (1200/1201 … 2560/2561) examined **385 declaration-instances** in
> the deletion scope and found **0** that ever owned a computed value. Before vs
> after: **0 differing records / 504** and **14/14 zero-diff** frame pixels.
> Measured invariants, identical on both sides at every probe: cell padding
> `12px 16px`, font size `14.08px`, frame padding `0px`.
>
> **Two oracle lessons, both worth keeping.** (1) The **full-page pixel oracle is
> unusable on this route** — a same-CSS control drifted at 10 of 14 widths, all of
> it inside the animated navbar strip `y ∈ [18,40]`. The oracle was scoped to
> `.workout-log-frame`, where the claim lives. (2) A regex specificity model with
> a naive `,` split **reported an owner that contradicted the measured computed
> value**, because it shreds the `components.css` `:is(...)` selector and does not
> give `:is()` the specificity of its most specific argument. A reported owner
> that disagrees with the computed value is a broken oracle, not a finding.
>
> **Stylelint moved by zero, and that is reported as zero** — focused 717 → 717,
> total 5,784 → 5,784, no category increased, `!important` 285 → 285. None of the
> deleted declarations triggered a rule in this config. The win is 155 lines that
> could never render.
>
> Gates: visuals **6/6** update-free (`PW_VISUAL_SEED=1`, no baseline updated),
> contracts **31/31** (30 + one new, red path proven), focused functional Chromium
> **33/33**, full pytest **1,857 passed / 1 skipped** (baseline 1,856 + the new
> contract). Evidence:
> [`CSS_PHASE4_WP4_3J_B_DEAD_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_B_DEAD_EVIDENCE.md).
>
> Deliberately retained and asserted present by the contract: the `992px` table
> overflow rule, page padding, delete-button/icon sizing, routine-cell widths and
> typography, and the late legend query. The five first-ladder media **shells**
> that became empty were kept with an explanatory comment — collapsing them is
> structural work, not deletion of dead declarations. **j-c and WP4.4 remain
> unstarted and owner-gated.**
>
> **2026-07-26 — WP4.3j-a is merged; WP4.3j-b closed as an audit-only
> no-op.** WP4.3j-a reached `main` through PR #181 at **`99dfee1`**, removing
> five overpainted dark-mode table-cell `background-color` declarations.
> Production delta: five deletions; `!important` **292 → 287**; focused and
> total Stylelint **−10**; Workout Log visuals **6/6** update-free; contracts
> **30/30**; focused functional Chromium **33/33**; full pytest **1,856 passed /
> 1 skipped**. Evidence:
> [`CSS_PHASE4_WP4_3J_A_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_A_EVIDENCE.md).
>
> WP4.3j-b investigated the apparent duplicate responsive `@media` ladders and
> made **zero CSS changes**. The premise collapsed: the regions target different
> selector/property families, while the measured table padding/type declarations
> are suppressed by the important shared `components.css` table-cell rule and
> the measured frame-padding declarations are suppressed by
> `html body .workout-log-frame { padding: 0 !important; }`. Fourteen browser
> probes across both sides of the 1200–2561px transitions found invariant table
> padding `12px 16px`, font size `14.08px`, and frame padding `0px`. The
> `992px` table-overflow rule, the first ladder's page/button/routine families,
> and the separate legend query were **not measured and are not classified as
> dead**. Evidence:
> [`CSS_PHASE4_WP4_3J_B_EVIDENCE.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3J_B_EVIDENCE.md).
>
> Two follow-ups are recorded but owner-gated and **not started**: a separate
> Workout Log dead-CSS packet limited to the proven-inert property families,
> and WP4.4 review of the shared `:is()` selector whose ID-bearing argument
> exports ID-level specificity to every branch. Do not begin either without
> explicit owner direction.
>
> **2026-07-26 — the root-cleanup / data-packaging track is COMPLETE
> and CLOSED. Every packet — A0, A, A2, A3, B1, B2, B3, C1, C2, C3 — is merged.
> The track's last code-bearing commit is `2a30bda` (#179); later commits belong
> to documentation closeout or the resumed CSS track.** This supersedes the 2026-07-25
> CSS note below **as to HEAD only**; that note remains the authoritative record
> of the WP4.3i arc and its commit ladder, and every CSS constraint it lists is
> still binding. Closed record:
> [`docs/rootdircleanup.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/root-cleanup/rootdircleanup.md) — read it for the *reasoning*
> behind the invariants below, but **do not execute its checklists**; all 225 are
> ticked and its §13 Definition of Done is met. Exact ladder:
>
> | Packet | Commit | PR | What it did |
> |---|---|---|---|
> | Plan approval | `a559222` / `8583224` | #166 | Committed the approved plan so a main-based worktree could read it |
> | A0 | `b715a02` | #167 | Pinned the build environment (`requirements-build.txt`, `pyinstaller==6.21.0`); dropped stale pandas/NumPy hidden imports |
> | A0 docs | `8dba5b2` | #168 | Synced Packet A prerequisites with shipped state |
> | A | `a3121bf` / `22350ec` | #169 | Immutable `data/catalog.seed.db`; untracked `data/database.db`; first-run bootstrap; `data/` packaging allowlist |
> | A2 | `3b3fb2b`, `7a3787c` / `631f61a` | #170 | `static/`+`templates/` staged from a `git ls-files` manifest instead of a filesystem walk |
> | B decisions | `906b2fe` | #171 | Recorded the five owner-approved Packet B policies |
> | A3 | `e576cda` | #172 | SHA-256 staging verification, `manifest.sha256`, real `windows-latest` bootloader gate |
> | B1 | `a7883d4` | #173 | `utils/runtime_paths.py` resolver; logs left the install directory; no import-time directory creation |
> | B2 | `abfc048` | #174 | Frozen `DB_FILE` switch **atomically with** verified non-destructive legacy migration |
> | B3 | `43691f2` | #175 | Content-addressed catalog versioning; additive/update-only catalog upgrade |
> | C1 | `d620af8` | #176 | Generated output routed to the gitignored `artifacts/`; docs synced with A0–B3 |
> | C2 | `3365627` | #177 | Corrected launcher environment, Python version, and distribution docs |
> | C3 | `1e28b3b` | #178 | `.idea/` untracked (left on disk); `.vscode/launch.json` fixed; ADR-002 root policy |
> | Follow-up | `2a30bda` | #179 | Closed doc gaps; `new-worktree.ps1` console text now mentions the seed copy |
>
> **pytest baseline: 1,856 passed / 1 skipped** (re-verified on `43691f2`,
> 2026-07-26; unchanged through `2a30bda` — Packets C1–C3 altered no runtime
> behavior). The single skip is the POSIX-only executable-bit staging test that
> cannot assert on Windows. Baseline ladder across the track:
> 1,753 → 1,772 (A) → 1,785 (A2) → 1,792 (A3) → 1,812 (B1) → 1,837 (B2) → 1,856 (B3)
> → 1,856 (C1–C3, docs only). PR #179 also ran the **full** Playwright suite green
> — both functional shards, smoke, backup, fatigue context, and erase flow.
>
> **What changed that earlier docs may still contradict:**
> - **The tracked database is gone.** `data/database.db` is untracked and ignored;
>   the tracked catalog is the immutable `data/catalog.seed.db` (negated in
>   `.gitignore` after the broad `*.db` rule). No `skip-worktree` flag remains.
> - **An absent database is no longer an empty one.** First launch copies the seed
>   — 1,897 exercises, zero user rows. Seeding is called only from real `app.py`
>   startup, never from `run_all_initializers()`, so pytest fixtures stay empty.
> - **Frozen builds no longer write to their installation directory.** Database,
>   backups, and logs resolve through `utils/runtime_paths.py`
>   (`%LOCALAPPDATA%\HypertrophyToolbox` when frozen); `HT_RUNTIME_DIR` relocates
>   the whole tree and is the supported portable-install mechanism. Source
>   checkouts and worktrees remain repository-local, deliberately — one OS-level
>   SQLite file shared across worktrees is the WAL corruption
>   `scripts/new-worktree.ps1` exists to prevent.
> - **Legacy data migrates once, non-destructively.** The old database is opened
>   read-only, copied to a temporary sibling, verified there, then published
>   atomically. It is never deleted, moved, or written to. Every failure path
>   returns the legacy path and reports recovery steps — never a clean seed.
> - **Existing installs get catalog updates.** Additive/update-only: inserts
>   missing exercises, refreshes only the four columns no user can edit
>   (`movement_pattern`, `movement_subpattern`, `youtube_video_id`, `media_path`),
>   and never deletes or renames a catalog exercise. A missing shipped value never
>   erases a populated one.
> - **Packaging is allowlist-based and verified against the real build output**,
>   with a `windows-latest` deep-gate job launching the actual bootloader.
>
> **Root cleanup Packet C SHIPPED, closing the track.** What it settled, all
> owner-approved 2026-07-26 and now merged:
> - **C1** — generated output (baselines, reports, screenshots, scratch DBs) goes
>   under the gitignored `artifacts/`, never the repository root.
> - **C2** — `venv/` (build + user launcher) and `.venv/` (dev) stay separate,
>   because `venv/` carries pinned PyInstaller and no pandas/NumPy while `.venv/`
>   carries undeclared pandas + NumPy; only the docs that misdescribed them were
>   fixed. Declared **"Python 3.11+, developed and built on 3.14."**
>   **Superseded 2026-07-29 by ADR-003:** Python 3.14.6 is now the minimum
>   everywhere, with `.python-version` as the exact CI/environment-manager pin.
>   `QUICK_START.md` kept, its unpinned `pip install pyinstaller` corrected.
> - **C3** — `.vscode/launch.json` fixed (its `flask run` config bypassed
>   `app.py`'s `use_reloader=False` guard) and kept tracked; `.idea/` untracked
>   with `git rm --cached`, left on disk; the root-file policy recorded as
>   **ADR-002** in `docs/DECISIONS.md`, pointed to from `CLAUDE.md` §3.
> - **Not done, deliberately:** splitting `requirements.txt`. Test tooling never
>   reaches the distribution (verified by inspecting `dist/`), and 14
>   required-check CI steps install it.
> - **Nothing moved out of the repository root** — all 24 tracked root files map
>   to an approved ADR-002 category. The audit that opened by assuming the root
>   was clutter found **no root file that was clutter**; the real defects were the
>   tracked user database, recursive packaging inputs, a frozen app writing into
>   its own install directory, and installs that could never receive catalog
>   updates. All four are fixed.
>
> **2026-07-25 — the WP4.3i Workout Plan dead-CSS arc is fully SHIPPED
> and PUSHED. `origin/main` was `95f30c1` at the time of this entry** (superseded
> as to HEAD by the 2026-07-26 note above; the CSS constraints below still bind).
> WP4.3i-dead and
> WP4.3i-filter-btn reached `origin/main` via **PR #165**, merged 2026-07-25 as
> **merge commit `95f30c1`** — a true merge commit, not a squash, so `db23801`,
> `cb5ff6e`, and the docs commit `0cd44eb` all remain individually reachable and
> the commit ladder below stays valid. The 2026-07-24 note further down is
> superseded as to HEAD (`00eb6f9` is no longer HEAD) but remains accurate for
> the WP4.3h + i-i/i-b…i-g arc it records. Exact ladder:
>
> | Packet | Commit | State |
> |---|---|---|
> | WP4.3i-h | `bfadf9d` | on `origin/main` (PR #164, squash) |
> | WP4.3i-dead | `db23801` | on `origin/main` via PR #165 — cherry-pick of `93a3134` |
> | WP4.3i-filter-btn | `cb5ff6e` | on `origin/main` via PR #165 |
> | closeout docs | `0cd44eb` | on `origin/main` via PR #165 |
> | PR #165 merge | `95f30c1` | `origin/main` HEAD, merged 2026-07-25 |
>
> PR #165 landed green: **14/14 checks passed** (all nine required contexts,
> including the `E2E Functional (Chromium)` fan-in gate), `mergeStateStatus`
> **CLEAN**, and branch protection required **0** approving reviews. Its diff was
> exactly six files — the two CSS/test changes, the two evidence docs, and the
> two status docs — with the CSS change **0 insertions / 81 deletions**.
>
> **WP4.3i-h — obsolete theme-selector rule removal (`bfadf9d`, PR #164).**
> Pure deletion in `static/css/pages-workout-plan.css`: 18 dead
> `[data-bs-theme]` / `.dark-mode` rules, **−113 lines**, zero insertions. The
> authoritative pytest run used the canonical tracked catalog
> (`HEAD:data/database.db`) and returned **1,751 passed / 0 failed**. Worktree
> and branch were cleaned after merge. Owner ruling recorded for the token
> track: page-local value-scale tokens (`--wp-white-a05`…) carrying exact rgba,
> priority i-j/i-m/i-n/i-o, with i-k/i-l deferred.
>
> **WP4.3i-dead — overridden rest-state declaration removal (`db23801`).**
> Deletion only: **14** declarations, 33 lines, 0 insertions;
> `!important` 520 → 513. The sweep nominated **24**; scope shrank to 14 because
> a same-CSS CONTROL run over the forced interaction states produced **52
> differing records** — those states animate, so forced-state snapshots are not
> a stable oracle. The rest-state differential is stable: control **0 diffs /
> 31,074 records**, old-vs-new **0 diffs / 31,074 records**. **The 10
> interaction-state declarations are DEFERRED, not dead** — they are left in
> place deliberately and the contract test asserts they are still present.
> Gates: cascade/selector contracts **26/26**, full pytest **1,752 / 0**,
> focused Stylelint **1,221 → 1,204 (−17)**, total **5,877 → 5,860**, no
> category increased. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_DEAD_EVIDENCE.md`.
> **Method rule established here: a sentinel sweep alone over-reports deadness.
> Every future dead-CSS packet on this page must pair the sweep with a
> rest-state differential AND a same-CSS control run.**
>
> **WP4.3i-filter-btn — dead `#filter-btn` family removal (`cb5ff6e`, authored
> on branch `wt/css-wp4-3i-filter-btn` over base `db23801`, shipped to
> `origin/main` via PR #165 on 2026-07-25).** Deletion only: the **five**
> rules gated exclusively on `#filter-btn`, an element that exists nowhere in
> the application — **48 lines, 27 declarations, 25 `!important`, 37 colour
> literals**, 0 insertions. All 10 comma-separated arms were inspected; every
> one is `#filter-btn`-gated, so no live grouped arm was lost. There is no Apply
> Filters button: filtering is change-driven through `filterExercises()` in
> `static/js/modules/filters.js`, and the live hooks (`#clear-filters-btn`, the
> 12 `button.wpdd-button.wpdd-filter` triggers) are untouched. Runtime DOM
> probes returned 0 both before and after exercising a filter. Gates:
> cascade/selector contracts **27/27** (new
> `test_workout_plan_drops_dead_filter_button_family`, red path proven twice),
> Workout Plan Chromium (`workout-plan` + `exercise-interactions`) **56
> passed**, full pytest **1,753 / 0** on the canonical catalog. Focused
> Stylelint **1,204 → 1,138 (−66)** — the largest single lint reduction of the
> WP4.3i arc and the only packet to move `selector-max-id` and
> `selector-max-specificity` (**−10 each**); total **5,860 → 5,794**, no
> category increased. Cascade layers byte-identical (every deletion sits above
> the layered region). Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_FILTER_BTN_EVIDENCE.md`.
>
> **Known animated-logo visual red — the pixel count is NOT an invariant.**
> `workout-plan desktop dark` is the established WP4.0 animated-navbar-logo red.
> In the i-filter-btn run it failed at **1,039 px on the first attempt and
> 1,046 px on the retry within the same run**; i-h and i-dead happened to land
> on 1,039 twice. Diff-image inspection confirms red pixels appear **only** on
> the animated navbar logo — the filter panel, controls, exercise-selection
> block and plan table are all ghosted-unchanged. Treat this as animated-media
> drift in a band, not a fixed signature; do not gate on the exact number. The
> other five variants (`desktop light`, `tablet light/dark`, `mobile
> light/dark`) are byte-identical. **No visual baseline was updated in any
> packet**; `git status -- e2e/__screenshots__` is empty, and no Bootstrap
> output, SCSS, or database file appears in any diff.
>
> **Attempted and deliberately NOT committed — do not re-dispatch:**
> - **WP4.3i-jm** — stopped, nothing committed. The sentinel sweep proved 40 of
>   97 packet literals never render (Inline Controls **0/21**), and the Page
>   Header is contract-locked by the shipped WP4.3i-c. The best legal variant
>   was net-zero Stylelint.
> - **WP4.3i-o** — not committed. The premise (11 tokenizable `#fff` uses)
>   collapsed to **2** verified-live, semantically-equivalent uses: 3 dead by
>   selector, 1 surface-not-ink, 4 unverified/JS-created, 1 white-on-white
>   latent. Two consumers do not justify a token.
>
> **NEXT-STATE CONSTRAINTS — all owner-gated, none started:**
> 1. **Do not remove the 10 deferred interaction-state declarations.** They
>    require animation stabilization plus a same-CSS control reaching **zero**
>    differing records before any deletion is permissible.
> 2. **Do not touch the WP4.3i-c Page Header contract.**
> 3. **Do not tokenize the remaining white literals** merely to remove
>    literals — the i-o investigation found only two live, semantically
>    equivalent consumers.
> 4. The remaining Workout Plan **raw-literal → token extraction and
>    `!important` weighting review** is redesign-sized and has **not started**.
> 5. **WP4.3j (Workout Log** — `pages-workout-log.css`, 2,185 lines /
>    293 `!important`, still uncovered**)** and **WP4.4 (shared bundles /
>    navbar / `theme-dark.css`)** have **not started**.
> 6. Two findings stay DEFERRED and unacted: the superset dark-tint gap
>    (`--superset-bg-1..4` has no live dark override) and the dead
>    `body.dark-mode` in `static/css/layout.css:1120` (→ WP4.4).
> 7. Before dispatching any next packet, check `gh pr list` and existing
>    `wt/css-wp4-3i-*` / `wt/wp4-3-*` branches — WP4.3g was once duplicated.
>
> **Wait for explicit owner direction before beginning another refactor packet.**
>
> **2026-07-24 — WP4.3h User Profile + the full WP4.3i Workout Plan
> dead-CSS/dead-fallback arc SHIPPED (superseded as to HEAD by the 2026-07-25
> note above; `00eb6f9` is no longer HEAD).** Both landed after the 2026-07-21
> WP4.3g note below. Both are on `origin/main` and reached it before the i-h /
> i-dead / i-filter-btn packets recorded above; the "local `main` ==
> `origin/main`" claim in this entry was true on 2026-07-24 only.
>
> **WP4.3h — User Profile dark/token cleanup (2026-07-22, base `bc9da14`; merge
> `e34d254`).** Only `static/css/pages-user-profile.css` changed, plus the
> cascade-contract test. Audit finding: unlike the summary bundles, this 1,843-line
> bundle (**zero** `!important`) was already authored on the shared token
> vocabulary — nearly every hex is a `var(--token, #fallback)`, deliberately left
> intact exactly as WP4.3a–g left shared-token fallbacks. Only the genuinely
> repeated **raw** literals (color-mix operands and a few direct `fill:`/
> `box-shadow:` values) were extracted into eight page-local semantic tokens (six
> theme-independent `:root`, two `[data-theme='dark']` dark-only). Every
> substitution is exact-value → byte-identical render. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3H_EVIDENCE.md`.
>
> **WP4.3i — Workout Plan non-`--bs-*` dead-*fallback* arc COMPLETE (2026-07-22 →
> 2026-07-24; base `e34d254` → `00eb6f9`). The wider dead-*CSS* sweep continued
> afterwards in i-h / i-dead / i-filter-btn — see the 2026-07-25 note above.**
> A multi-packet sweep of
> `pages-workout-plan.css`. The original **i-a** (tokenize the "2026 Glass Style"
> filter cluster) was **abandoned and reverted** (`354fa4d`) once a browser
> sentinel sweep proved none of those values rendered; owner direction was to
> **delete browser-proven-dead CSS** rather than formalize tokens a later packet
> would remove. Shipped sub-packets:
> - **i-i** (`3e8624c`) — removed the dormant filter glass cluster (deletion-only, supersedes i-a).
> - **i-b** (`cd49703`) — removed dormant `wpdd` duplicate rules.
> - **i-c** (`db691d9`) — cleaned header/frame ownership.
> - **i-d** (`2522272`) — dropped dead Muscle Selector local-token fallbacks.
> - **i-e** (`011d59e`) — dropped dead dropdown-popover local-token fallbacks.
> - **i-f** (`6593a8d`) — dropped dead table global-token fallbacks.
> - **i-g** (`392d7e3`, HEAD merge `00eb6f9`) — stripped the seven remaining dead **defined-token** fallbacks, keeping two live ones intact: `--superset-row-color` (assigned dynamically inline per superset row) and `--wpdd-shadow-lg`. Closes the non-`--bs-*` dead-fallback arc.
>
> i-g gates: cascade/selector contracts **24/24** (new
> `test_workout_plan_drops_remaining_dead_defined_token_fallbacks` locks the
> "no non-`--bs-*` dead fallback remains except the two live tokens" milestone
> invariant), Vitest **105/105**, full pytest **1,750 passed**, focused Workout
> Plan visual **5 passed + 1 known red** (`workout-plan desktop-dark` **1,039 px**,
> the exact WP4.0 baseline — pre-existing animated-media drift, computed-value-inert;
> light desktop/tablet/mobile byte-identical). Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_EVIDENCE.md` (i-i) plus [`_B`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_B_EVIDENCE.md)/[`_C`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_C_EVIDENCE.md)/[`_D`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_D_EVIDENCE.md)/[`_E`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3I_E_EVIDENCE.md)/[`_F`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/CSS_PHASE4_WP4_3I_F_EVIDENCE.md)/[`_G`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/c7c7c07f3e26652b898f0197bdd4930b38bb5c88/docs/CSS_PHASE4_WP4_3I_G_EVIDENCE.md).
>
> **Remaining on `pages-workout-plan.css` as measured on 2026-07-24: ~218
> hardcoded hex / 520 `!important`** — the harder redesign-sized work
> (raw-literal→exact-value token extraction plus the `!important` weighting
> review), multi-packet, NOT started. *(The `!important` figure has since fallen
> to **513** at `db23801` and **488** at `cb5ff6e`; see the 2026-07-25 note
> above for current counts.)* Then **WP4.3j (Workout Log** —
> `pages-workout-log.css`, 2,185 lines / 293 `!important`, still uncovered**)**
> and **WP4.4 (shared bundles / navbar / theme-dark)**. **Wait for explicit
> direction before beginning any.**
>
> **2026-07-21 — WP4.3e/f/g SHIPPED; everything below is PUSHED;
> `main` == `origin/main` at `bc9da14`.** The three remaining WP4.3 route
> packets reached `origin/main` as squash-merges — **WP4.3e Welcome** via
> **PR #160** (`5e7d290`), **WP4.3f Session Summary** via **PR #161**
> (`08256f0`), and **WP4.3g Weekly Summary** via **PR #162** (`bc9da14`, current
> HEAD). Local `main` == `origin/main`; no worktree divergence remains. The three
> dated entries immediately below record each packet. **Wait for explicit
> direction before beginning WP4.4.**
>
> **2026-07-19 — everything through WP4.3d is PUSHED; `main` == `origin/main`
> at `bdec996` (superseded as to HEAD by the 2026-07-21 note above).** The dated entries below that end with "Nothing was pushed" are
> **historical point-in-time records**, superseded by this note. The whole
> WP4.0–WP4.3d line plus the origin-only security fix #157 reached `origin/main`
> via **PR #158** (`ae081cd`); the Agent Workflow v2 line — agent charters and the
> KI-005 Workout-Controls persistence feature — reached it via **PR #156**
> (`bdec996`). Local `main` was fast-forwarded to match; no worktree divergence
> remains. **Agent Workflow v2 Phase 5 (end-to-end dry-run on KI-005) ran and
> shipped** — full gate evidence in `docs/ki005_controls_persistence/PLANNING.md`
> (Gate 0 2026-07-12; Gate 1 owner rulings 2026-07-12 and 2026-07-13; blind
> `automation-qa` acceptance tests; council review). The `wt/agent-workflow`
> worktree branch is fully merged and can be retired.
>
> **2026-07-21 — WP4.3g Weekly Summary dark/token cleanup merged to
> `origin/main` via PR #162 (`bc9da14`, current HEAD).** Only
> `static/css/pages-weekly-summary.css` changed in production, plus the
> cascade-contract test (evidence doc dated 2026-07-20; PR merged 2026-07-21).
> The repeated weekly-summary dark-mode, ink, and border literals were extracted
> into eleven page-local `--wk-*` semantic tokens (a `:root` block for two light
> tokens and a `[data-theme='dark']` block for nine dark tokens, mirroring the
> WP4.3f session-summary set — the two bundles were byte-identical for this
> region); every substitution is exact-value and self-verified by var()
> expansion, so no rendered element changes. The two findings WP4.3f deferred
> were resolved: (a) the twelve dead `#session-summary-*` selector arms were
> dropped, each affected rule keeping its live `#weekly-summary`/class arms so no
> declaration is lost; (b) a browser computed-declaration-owner audit in both
> themes across the page's three tables proved both parallel dark table systems
> retain live winners, so neither whole dark rule is safely removable — they were
> left intact and the audit documented. Stylelint **6,294 → 6,254** (focused
> **184 → 144**); important and duplicate counts unchanged, specificity **-3**.
> Gates: combined cascade contracts **19/19**, focused Weekly Summary Chromium
> visual **6/6** update-free, required Chromium **426/426**, pytest **1,740 + 2
> catalog known-reds**; full visuals reproduce only the two WP4.0 known reds on
> the untouched workout-plan page. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3G_EVIDENCE.md`. **Wait for explicit direction before
> beginning WP4.4.**
>
> **2026-07-19 — WP4.3f Session Summary dark/token cleanup merged to
> `origin/main` via PR #161 (`08256f0`).** Only
> `static/css/pages-session-summary.css` changed in production, plus the
> cascade-contract test. The repeated solid-color dark-mode, ink, and border
> literals in the session-summary-only bundle were extracted into eleven
> page-local semantic tokens (two light `:root` tokens, nine `[data-theme='dark']`
> tokens, mirroring the WP4.3d volume-splitter pattern); distinct roles keep
> distinct tokens even when values coincide (`#495057` backs both a light label
> ink and a dark strong border, split by CSS property). Pure value-preserving
> extraction — no custom property removed, no rule deleted; shared volume-badge
> colors, light striping, glass overlays, and all breakpoints untouched. Stylelint
> focused **183 → 146 (-37 hardcoded**; no important/specificity/duplicate
> increase), total **6,331 → 6,294**. Gates: contracts **18/18**, focused Session
> Summary Chromium visual **6/6** update-free, required Chromium **426/426**,
> pytest **1,739 + 2 permitted catalog known-reds**, Vitest **105/105**, tsc pass.
> All six Windows variants render byte-identical; the full visual suite reproduces
> only the exact WP4.0 known reds (workout-plan desktop-dark **1,039 px**;
> plan-desktop-light-advanced **6,262 px**). Two findings were documented and
> deferred to WP4.3g: dead `#weekly-*` selector arms and the two parallel dark
> table systems on shared `.summary-*` classes. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3F_EVIDENCE.md`.
>
> **2026-07-19 — WP4.3e Welcome dark/token cleanup merged to `origin/main` via
> PR #160 (`5e7d290`).** Only `static/css/pages-welcome.css` changed in
> production, plus the cascade-contract test (working diff +100 / -44). Four
> exact-repeat white-ink and translucent-white overlay expressions were extracted
> to page-local semantic tokens (`--wl-on-accent`, `--wl-overlay-soft/-strong/`
> `-border`), and seven dead zero-consumer custom properties were removed (the
> `--wl-featured-start/-end/-gradient` trio, the `--wl-accent-glow`/
> `--wl-shadow-glow` chain, `--wl-info`, `--wl-duration-slow`). Every substitution
> is exact-value and every removal is an unused variable, so no cascade winner
> moves. Stylelint focused **144 → 111 (-33 hardcoded values**; no
> important/specificity/duplicate increase), total **6,364 → 6,331**. Gates:
> contracts **17/17**, focused Welcome Chromium visual **6/6** update-free,
> required Chromium **426/426**, pytest **1,738 + 2 permitted catalog known-reds**,
> Vitest **105/105**, tsc pass. All six Windows Welcome variants render
> byte-identical; the full visual suite reproduces only the exact WP4.0 known reds
> (workout-plan desktop-dark **1,039 px**; plan-desktop-light-advanced
> **6,262 px**). Evidence: `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3E_EVIDENCE.md`.
>
> **2026-07-19 — WP4.3d Volume Splitter dark/token cleanup integrated locally as
> merge `40bc09f`.** Exact repeated status,
> accent, heading, and dark-surface values now use page-local semantic tokens.
> Browser declaration-owner proof removed only redundant route dark properties
> already owned by shared components or later type-specific rules; every live
> result border/background/shadow/focus owner remains. Thirty-seven stable
> dynamic targets per theme have identical selectors, classes, computed values,
> and inline styles; stylesheet order and hooks are unchanged. Stylelint is
> **6,364 warnings (-40)**: hardcoded values **-36** and important declarations
> **-4**, with duplicate/specificity counts unchanged and zero parse/config
> errors. Gates: contracts **16/16**, Flake8 **0**, tsc, Node **64/64**, Vitest
> **105/105**, Volume Splitter Chromium **27/27**, required Chromium **407/407**,
> and pytest **1,737 + 2 exact catalog known-reds**. All six Windows variants
> pass update-free; all twelve route images and all 156 screenshots are
> byte-identical. Full visuals reproduce only the exact **1,039/6,262** known
> reds. Generated Bootstrap and both protected DBs are unchanged. The narrow
> post-merge git-diff, contract, PostCSS, Flake8, tsc, Node-syntax, and Vitest
> gates passed; protected identities remained unchanged. Nothing was pushed;
> the isolated worktree and branch remain for review. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3D_EVIDENCE.md`. **Wait for explicit direction before
> beginning Welcome, another WP4.3 page, or WP4.4.**
>
> **2026-07-18 — WP4.3c Progression dark/token cleanup integrated locally as
> merge `e7feffa`.** Exact
> repeated route values now use semantic page-local tokens, including a narrowly
> scoped dark Flatpickr vocabulary. Browser proof removed only the dead shared-
> owned dark card-copy rule and redundant fatigue colors; live dark goal-badge,
> fatigue-mix, and calendar declarations remain. Computed values for 33 dynamic
> targets are identical in both themes, with stylesheet order and hooks unchanged.
> Stylelint is **6,404 warnings (-24)** with duplicate, specificity, and important
> counts unchanged and zero parse/config errors. Gates: contracts **15/15**,
> Flake8 **0**, tsc, Node **64/64**, Vitest **105/105**, Progression Chromium
> **26/26**, required Chromium **407/407**, and pytest **1,736 + 2 exact catalog
> known-reds**. All six Windows Progression variants pass update-free; all twelve
> committed route images and all 156 screenshots are byte-identical. The full
> visual suites reproduce only the exact **1,039/6,262** known reds. Generated
> Bootstrap and both protected DBs are unchanged. The narrow post-merge
> git-diff, CSS-contract, PostCSS, Flake8, tsc, Node-syntax, and Vitest gates
> passed; all 156 screenshot hashes and protected identities remained unchanged.
> Nothing was pushed. Evidence: `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_3C_EVIDENCE.md`. **Wait for
> explicit direction before beginning Volume Splitter, another WP4.3 page, or
> WP4.4.**
>
> **2026-07-18 — WP4.3b Body Composition dark/token cleanup integrated locally
> as merge `92291ed`.** Three exact repeated values now use semantic page-local
> tokens.
> Browser proof established that shared important component rules—not the route
> or late generic theme rule—own the heading color in both themes, so the dead
> route declarations were removed. The unused dark `--bc-accent-soft` remap was
> also removed with no rendered computed-style delta. Stylelint is **6,428
> warnings (-7)** with duplicate, specificity, and important counts unchanged
> and zero parse/config errors. Gates: contracts **14/14**, Flake8 **0**, tsc,
> Node **64/64**, Vitest **105**, Body Composition Chromium **9/9**, required
> Chromium **407/407**, and pytest **1,735 + 2 exact catalog known-reds**. All
> six Windows route variants pass update-free; all twelve committed Body
> Composition images are byte-identical. The full visual suites reproduce only
> the exact **1,039/6,262** known reds. All 156 screenshots, generated Bootstrap,
> and both protected DBs are byte-identical. The narrow post-merge git-diff,
> CSS-contract, Flake8, tsc, Node-syntax, and Vitest gates passed; all 156
> screenshot hashes and protected DB/Bootstrap identities remained unchanged.
> Nothing was pushed and Progression, another WP4.3 page, and WP4.4 had not
> started. Evidence: `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_3B_EVIDENCE.md`. **Wait for explicit
> direction before beginning another packet.**
>
> **2026-07-18 — WP4.3a Backup token cleanup integrated locally as merge
> `dc607fe`.**
> Backup retains page-local ownership: five exact repeated values now use
> semantic `--backup-*` tokens, unused `--backup-warm` is removed, and the
> existing exact border token is reused. There was no page-local dark selector
> to remove and no exact shared-token equivalent for the core feature palette.
> A browser audit preserved computed values and declaration-owner identities for
> 16 dynamic targets in both themes, including the late `theme-dark.css`
> heading/table boundary. Stylelint is **6,435 warnings (-9)** with duplicate,
> specificity, and important counts unchanged and zero parse/config errors.
> Gates: contracts **13/13**, Flake8 **0**, tsc, Node **64/64**, Vitest **105**,
> Backup Chromium **20/20**, required Chromium **407/407**, and pytest **1,734 +
> 2 exact catalog known-reds**. All six Backup variants pass update-free; the
> full visual suites reproduce only the exact **1,039/6,262** known reds. All
> 156 screenshots, generated Bootstrap, and both protected DBs are
> byte-identical. The narrow post-merge git-diff, CSS-contract, Flake8, tsc,
> Node-syntax, and Vitest gates passed; all 156 screenshot hashes and protected
> DB/Bootstrap identities remained unchanged. Nothing was pushed and WP4.3b had
> not started. Evidence: `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_3A_EVIDENCE.md`. **Begin only
> WP4.3b Body Composition dark-mode/token cleanup in a new visual-seeded
> isolated worktree.**
>
> **2026-07-18 — WP4.2 shared-frame dedupe integrated locally as merge
> `d695188`.** The four-copy frame infrastructure is owned
> once in `components.css`, under zero-specificity direct route-container scope;
> log and summary surfaces remain route-owned. A rejected document-wide
> `html:has(...)` gate changed Chromium mask compositing on Progression despite
> changing no matched rule or computed value; direct scope restores the committed
> screenshot byte-for-byte. Net CSS reduction: **3,668 lines**. Final Stylelint:
> **6,444 warnings**, duplicate selectors **50**, duplicate properties **2**,
> descending specificity **673**, declaration-important **2,341**, lexical
> `!important` **2,345**, selector ID/specificity ceilings **191/188**, and zero
> parse/config errors. Gates: contracts **12**, Flake8 **0**, tsc, Node **64/64**,
> Vitest **105**, pytest **1,733 + 2 unchanged catalog known-reds**, affected
> Chromium **84/84**, required Chromium **407/407**. Update-free visuals match
> the exact **1,039/6,262** WP4.0 known-reds; all 156 snapshots, Bootstrap, and
> both protected DBs are byte-identical. The narrow post-merge gates passed;
> nothing was pushed and WP4.3 had not started. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_2_EVIDENCE.md`. **Begin only WP4.3a Backup page
> dark-mode/token cleanup in a new visual-seeded isolated worktree.**
>
> **2026-07-17 — WP4.1 token vocabulary consolidation complete in isolated
> `wt/wp4-1-token-vocabulary`.** A frozen 21-source inventory records the
> hardcoded-value surface, duplicate responsive/fixed spacing scales, and all
> six local namespaces. New `--layout-space-*` tokens receive the exact former
> responsive values; `--space-*` remains a deprecated compatibility alias and
> `--s-*` remains fixed. Only exact welcome status/duration and navbar spacing
> matches were aliased. Pinned Stylelint 16.11.0 records a committed 7,202-warning
> baseline and runs in a new non-required measure-only CI job; no required context
> was renamed. Gates: contracts **10**, flake8 **0**, tsc/node syntax passed,
> Vitest **105**, full pytest **1,731 + 2 unchanged catalog known-reds**, affected
> Chromium **47/47**, and required Chromium **407/407**. Update-free Windows
> comparisons reproduced the exact WP4.0 reds at **1,039** and **6,262** pixels
> on every attempt. All 156 snapshots, generated Bootstrap CSS, and the main,
> Phase-4, and visual-seed DBs stayed byte-identical. No snapshot was updated and
> no push was made; pinned-Linux WP4.0 evidence remains authoritative. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_1_EVIDENCE.md`. WP4.2 followed in the block above.
>
> **2026-07-17 — WP4.0 fresh known-red ledger complete on unchanged
> `wt/wp4-cascade-foundation` head `e46b67e`.** Fresh gates: contracts **7**,
> blocking flake8 **0**, tsc passed, Vitest **93**, full pytest **1,722 + 2
> visual-seed catalog known-reds**, and required Chromium **407/407**.
> Update-free Windows comparison: visual **59 + 1 animated-frame red**;
> serial thumbnails **1 + 1 animated-frame red + 16 not run**. Fresh pinned
> Linux compare [run 29539611526](https://github.com/avihay1989/Hypertrophy-Toolbox-v3/actions/runs/29539611526):
> **51 passed + 11 animated-frame reds + 16 not run**, plus one profile
> initial-attempt GIF flake that passed retry. Every report/diff was inspected;
> all differences are confined to the signature, exercise GIF/video-control, or
> transient skip-link frames—not cascade/layout drift. The 156 snapshots,
> Bootstrap artifact, main live DB, and five unrelated main-checkout WP2.2 files
> stayed byte-identical; no snapshot was updated. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_0_EVIDENCE.md`. WP2.2 is committed as `c461840` and optional
> WP3.6 plus the final Phase-3 documentation as `0cbedac`; they were integrated by
> a history-preserving merge, without changing the immutable WP4.0 measurement
> provenance at `e46b67e`. Post-merge gates: diff check, blocking flake8, tsc, and
> node syntax passed; Vitest **105/105**; full pytest **1,728 passed + the same two
> catalog known-reds**; profile/calibration/fatigue-context Chromium **38/38**;
> required Chromium **407/407**; selector/cascade contracts **7/7**. Update-free
> Windows comparisons reproduced byte-identical prior red artifacts; all 156
> screenshots and both live DBs remained byte-identical. No push was made, so the
> existing pinned-Linux WP4.0 evidence remains the available Linux result.
> **WP4.1 is next and has not started.**
>
> **2026-07-17 — WP4.0a complete (`9c08c10`, Linux baselines `ab9dc7b`).**
> Screenshot normalization uses stable `data-visual-*` hooks; nav/summary color
> assertions resolve their owning CSS variables. Profile and Backup expand the
> visual matrix from 48 to 60 images per platform. All 12 new images on both
> platforms were reviewed and passed update-free comparison; the 48 old Windows
> images stayed byte-identical. Linux generate run 29536203369 passed **78/78**;
> artifact review rejected 17 changed legacy variants and imported only the 12
> missing images. Compare run 29536626464 proved those **12/12** byte-identical;
> its **51 passed + 11 animated-GIF-only reds + 16 not run** are confined to
> existing signature/exercise-thumbnail pixels. Gates: focused contracts **7**,
> focused route tests **111**, flake8 **0**, tsc passed, Vitest **93**, full
> pytest **1,722 + the same 2 catalog known-reds**, and required Chromium
> **407/407**. No legacy snapshot was rebaselined and the live DB stayed
> byte-identical. WP4.0 followed in the block above. Evidence:
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_0A_EVIDENCE.md`.
>
> **2026-07-16 — Phase 4 WP4.-1 cascade/load-order foundation complete in the
> isolated `wt/wp4-cascade-foundation` worktree (base `8c6acb6`).** `tokens.css`
> now loads before the SCSS-built Bootstrap artifact and every global/route
> consumer. A single declaration freezes the old implicit layer precedence as
> `workout`, `navbar`, `workout-dropdowns`, `welcome`. Runtime ownership remains
> 8 global + 10 route bundles; no class, token value, API, SCSS, or snapshot
> changed. The Bootstrap CSSOM inventory records 1,429 unique selector entries:
> 1,314 Bootstrap, 58 fatigue-partial, and 57 volume-panel-partial entries; see
> `https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/archive/2026/css-foundation-route-cleanup/CSS_PHASE4_WP4_-1_EVIDENCE.md`. Gates: focused contracts **4 passed**;
> blocking flake8 **0**; tsc passed; Vitest **93 passed**; full pytest **1,719
> passed + 2 unchanged visual-seed catalog known-reds**; complete required
> Chromium set **407 passed**. Seeded visuals reproduced the unchanged GIF-frame
> reds at the exact pre-change pixel counts; `visual.spec.ts` independently ran
> **47 passed + 1 GIF-only red**. No snapshot was updated, Bootstrap output and
> the screenshot tree stayed byte-identical, and the main live DB hash stayed
> unchanged. **WP4.0a followed; no later Phase-4 packet is included in this
> WP4.-1 record.**
>
> **2026-07-17 — Optional WP3.6 user-profile split completed and WP2.2 reviewed.**
> The 1,483-line `user-profile.js` is now a 25-line coordinator over focused data,
> forms/autosave, insights, bodymap, settings, and calibration-review modules. This is a
> move-only split: initialization order, DOM hooks, request endpoints/payloads, toasts,
> error rollback, and both intentionally distinct optimistic-toggle paths are preserved.
> Pure estimator-seam tests were added. Gates: Vitest **105 passed**, focused Python
> **75 passed**, full pytest **1,723 passed**, and user-profile + learned-calibration +
> fatigue-context Chromium **38 passed** using `artifacts/e2e/database.e2e.db`. Review
> of the committed WP2.2 recovery found no correctness or contract issues. Phase 3 is
> complete. Phase-4 WP4.-1, WP4.0a, and WP4.0 are also complete and locally integrated;
> WP4.1 is next but not started. WPB.4 remains behavior-changing and unimplemented:
> retain one synthetic `Unassigned` session, leave denominator behavior unresolved,
> and require owner acceptance plus intentional review of the exact golden delta.
>
> **2026-07-16 — Missing WP2.2 recovered and verified (on top of `main` @ `8c6acb6`).**
> The mandatory plan-generator decomposition was the only Phase-2 packet absent from
> history even though WP2.1a–f and WP2.3–WP2.6 had landed before the completed Phase-3
> core sequence. `utils/plan_generator.py` now delegates exercise scoring, priority-set
> allocation, persistence preparation/inserts, and public result assembly to focused
> helpers. Behavior is frozen: `_score_exercise` keeps its signature and random tie-break
> order; priority allocation remains accessory-first; row insert failures still log and
> continue while connection/setup failures re-raise; response fields are unchanged.
> Added six focused contracts in `tests/test_plan_generator_refactor_contracts.py`.
> Verification: pre-change **1,717 pytest passed**; focused post-change **97 passed**;
> full post-change **1,723 passed**; complete `api-integration` + `workout-plan` Chromium
> specs **92 passed**. Blocking flake8 selection and `git diff --check` passed. The E2E
> run used `artifacts/e2e/database.e2e.db`; the live `data/database.db` was untouched.
> Phase 2 is now complete. Phase 3 core work through WP3.5 and optional WP3.6 are
> complete. WPB.4 remains behavior-changing and gated on product-risk review.
>
> **2026-07-07 — Plan v3 Phase 1 COMPLETE (`main` @ `f9bfb50`).** All eight
> route/service-boundary work packets have landed: WP1.1 central filter registry (#123),
> WP1.2 both unique-value contracts (#126), WP1.3 replace-exercise service (#127),
> WP1.4 superset service (#130), WP1.5 workout-log service (#124), WP1.6 body-composition
> service (#125), WP1.7 volume-splitter service (#121), and WP1.8 export service (#122).
> Routes now parse/validate HTTP and shape responses while `utils/*` owns business logic
> and DB access; endpoint URLs and response envelopes were preserved throughout.
> **WP1.4 note:** the final audit caught that `remove_exercise`'s partner-unlink SQL was
> still inline; it was extracted to `utils/supersets.unlink_partner_for_removal(db, …)`,
> which reuses the caller's `DatabaseHandler` (shared connection + write lock) so the
> partner-null / log-delete / exercise-delete sequence and its removal log are unchanged.
> Two Track B contract WPs also shipped this day: **WPB.3** (#128, `73f40ad`) made
> `GET /export_to_excel` read-only by removing its hidden `recalculate_exercise_order`
> write — the stale plan wording about `/export_to_workout_log` HTTP methods was already
> satisfied, so that was the sole real defect; **WPB.6** (#129, `f9bfb50`) removed the
> five frontend-unreferenced endpoints (`/get_routine_options`, `/get_user_selection`,
> `/get_exercise_details/<id>`, `/get_filtered_exercises`,
> `/get_unique_values/<table>/<column>`) plus the endpoint-only
> `fetch_registered_unique_values`, keeping `fetch_filter_values` and
> `ExerciseManager.fetch_unique_values`. Integrated PR #129 CI (rebased onto post-WP1.4
> `main`): **1708 pytest passed**; required Chromium functional shards **205 + 202**;
> smoke **10**, backup **20**, erase **2**, fatigue-context **6**; full Playwright
> inventory **504 tests / 30 specs**. The live `data/database.db` was never staged.
> Track B remaining: **WPB.4** only (weekly-summary `Unassigned` bucket), still gated on
> WP2.3 golden fixtures + product-risk review. **Phase 2 (Python module structure and
> schema ownership) is next** per `docs/REFACTOR_PLAN.md`.
>
> **2026-07-05 — Plan v3 Phase -1 SHIPPED (`main` @ `cbd5a25`).** Scan evidence,
> documentation truth sync, hermetic catalog tests, prerequisite characterization,
> vacuous-E2E repair, and the single-main-landmark contract are complete (PRs #105,
> #106, #108, #109, #110; scan evidence was already integrated as WP-1.0). Final PR
> #110 CI: **1684 pytest passed**; required Chromium functional shards **206 + 202**;
> dedicated fatigue-context **6 passed** and erase-flow **2 passed**. Full Playwright
> inventory: **505 tests across 30 specs**. The live `data/database.db` was not staged.
> Track B has also shipped WPB.1 (#103), WPB.2 (#107), WPB.5 (#101), WPB.7 (#102),
> WPB.8 (#104), and WPB.9: its dedicated job landed in #100, then became the ninth
> required branch-protection context after ten consecutive green PRs (#100–#109).
> WPB.3, WPB.4, and WPB.6 remain prerequisite-gated. Phase 0 is next; WP0.1 and WP0.2
> have read-only execution audits but no Phase-0 source changes have landed yet.
>
> **2026-07-04 — Deep Refactor Plan v3 Track A SHIPPED (`main` @ `55bca22`, PRs #91–#98).** All eight confirmed bug-fix packets are complete: toast severity contract (A1), workout-log single-submit path (A2), assisted-progression badge consistency including date edits (A3), seven route error-page contracts plus fatigue XHR handling (A4), atomic backup creation (A5), execution-picker/dropdown listener cleanup (A6), removal of the unconditional export cleanup delay with retry-on-lock behavior (A7), and CTE-prefixed write classification for `DatabaseHandler` locking (A8). Work ran in isolated worktrees; live `data/database.db` was never staged. Final integrated PR #98 CI: **1629 pytest passed**; required Chromium functional shards **202 + 202 passed**; smoke, backup, lint, security, frontend, and type gates all green. Track B is owner-approved and its "Track A complete" prerequisites are now satisfied. Plan-v3 structural refactor execution remains unapproved/unchecked.
>
> **2026-06-11 — Issue #8 navbar/dark-mode known-red fix ready.** Fixed the `e2e/nav-dropdown.spec.ts` 1440px dark-mode-toggle actionability red by compacting only the cramped desktop navbar utility chrome (`1360px–1500px`: hide decorative signature/dividers and the scale control, keep muscle + dark toggles reachable) and restoring the spec to a real Playwright `locator.click()`. Promoted `e2e/nav-dropdown.spec.ts` into the required `e2e-functional-shard` spec list without renaming any check context; `program-backup` remains isolated in `e2e-backup`, visual specs remain manual deep gate only. Current docs updated: `e2e/CLAUDE.md`, `docs/ai_workflow/QUALITY_GATE.md`, `docs/CI_CD_IMPROVEMENT_PLAN.md`, `docs/UI_SCENARIOS_GAP_ANALYSIS.md`, `docs/LEFTOVERS_BY_PRIORITY.md`, and changelog. Local verification: `npx playwright test e2e/nav-dropdown.spec.ts --project=chromium --reporter=line` -> **7 passed**. `data/database.db` remains runtime dirt only.
>
> **2026-06-11 — A12 pyright Python-version reconcile SHIPPED (PR #76, squash `e2778c0`).** Aligned pyright's analysis target to the CI runtime — `pyrightconfig.json` `pythonVersion` 3.12 → **3.11** — because every other CI job (tests/lint/e2e/frontend/security) already runs 3.11, so the type gate had been validating against a Python version the tests never execute on. Also: `typecheck` job `setup-python` 3.12 → 3.11 + py3.12 notice/summary/comment text → py3.11; the hardcoded regenerate-note in `scripts/pyright_baseline_diff.py`; and `docs/ci_cd_phase3/pyright-baseline.json` regenerated under 3.11. **Job `name:` byte-for-byte unchanged** (`Type Check (tsc blocking + pyright measure-only)`) — required branch-protection context preserved; **no branch-protection change**. **Old-vs-new diagnostic delta = ZERO:** **190 diagnostics / 58 distinct keys** under 3.11, identical to 3.12 (symmetric difference 0; no net-new/removals/swaps); `reportMissingImports` = 0 (intrinsic, venv/platform-independent) so the regenerated baseline reproduced on CI's Linux runner — Type Check green, 0 net-new. Only the baseline `_meta.note` version string changed. **Verification:** local gate PASS (0 net-new); `tests/test_pyright_baseline_diff.py` 13 passed; CI all 8 required checks green, `CLEAN`. Local `main` = `origin/main` tip **`e2778c0`** (0 commits ahead); `data/database.db` never staged. **Remaining A12 is optional/deferred (nothing blocking):** app-JS `tsc` expansion (`static/js/modules/*`, 29 files / ~14.6k untyped LOC — large), JS unit tests (Vitest/Jest — greenfield, owner-direction), known-red E2E baseline audit (13+17 reds live only in the manual deep gate, never gate a PR).
>
> **2026-06-11 — A8 F401 flip SHIPPED (PR #74, squash `18de45e`) — leftovers A8 fully closed.** Completed the last flake8 measure-only→blocking flip. Drove `flake8 --select=F401` (unused imports) from **56 → 0**: removed genuinely-unused imports across ~30 test files plus `app.py`, `routes/body_composition.py`, `routes/user_profile.py`, `utils/fatigue_data.py`, and two `scripts/`; deleted the stray root-level `replace.py` throwaway (one-off template editor, no callers). Added `F401` to the **blocking** `--select` in `.github/workflows/ci.yml`'s "Lint with flake8" step and dropped it from the measure-only diagnostics (only `F841` `except … as e` idiom remains measured, non-flip; removed the dead `flake8_meaningful.txt` artifact path). The A8 "load-bearing re-exports" caveat proved **moot**: `utils/__init__.py` guards re-exports with `__all__` (zero F401 there), and `app.py`'s two hits were plain unused `flask` symbols (`render_template`, `url_for`), not side-effect imports. **Verification:** `flake8 --select=F401` = 0; full blocking set `E9,F63,F7,F82,F811,E711,E712,F401` = 0; **pytest 1595 passed**; CI all checks green, `CLEAN`. Shipped as a narrow PR, kept separate from the same-session A11 docs sync (PR #73 `dbedeee`). Local `main` = `origin/main` tip **`18de45e`** (0 commits ahead); `data/database.db` never staged. **Remaining CI backlog: A12 misc (pyright py3.11-vs-3.12 reconcile now DONE — A12 block above, PR #76 `e2778c0`; remaining optional: expand tsc to app JS, JS unit tests, audit 13+17 known-red E2E baseline). No measure-only flake8 flip candidates remain.**
>
> **2026-06-11 — A11 `e2e-functional` sharding SHIPPED (PR #71, squash `17b9d7f`) — leftovers A11 closed.** Split the required functional E2E coverage into a 2-way matrix job `e2e-functional-shard` (`name: E2E Functional Shard ${{ matrix.shard }}/2`, `fail-fast: false`, shards `[1, 2]`) plus a tiny `e2e-functional` fan-in gate that preserves the branch-protection context **`E2E Functional (Chromium)`** byte-for-byte. Each shard runs the identical explicit functional spec list from A10 with only `--shard=${{ matrix.shard }}/2` appended, on its own runner/server/freshly-seeded throwaway DB. **No `playwright.config.ts` change** (`fullyParallel: false` stays); **no branch-protection change**; the new per-shard contexts are intentionally non-required. Per-shard failure artifacts upload as `playwright-functional-shard-<i>-of-2`. **CI proof:** green path on PR #71 had Shard 1/2 = 205 passed, Shard 2/2 = 190 passed, fan-in green, `mergeStateStatus: CLEAN`; red-path throwaway PR #72 broke one shard-1 assertion, Shard 1 failed, Shard 2 still ran/passed (`fail-fast:false`), fan-in failed, smoke unaffected. Realized wall-clock critical path ≈ **8m28s** vs pre-A11 single job **12m58s** (~4m30s / ~35% saved at 2x runner cost). Docs updated: `e2e/CLAUDE.md`, [`docs/ci_cd_phase1/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a0c32d637ee1e5e450d3e858a8ff75538956263f/docs/archive/ci_cd/phase1/PLANNING.md), `docs/LEFTOVERS_BY_PRIORITY.md`. Guardrails honored: no production/pyright/flake8/tsc/schema/API/calculation/visual-baseline changes; `data/database.db` remains runtime dirt only. Local `main` = `origin/main` tip **`17b9d7f`** (0 commits ahead, after prerequisite PR #70 `cf63ef9`). **Remaining CI backlog after A11: A12 misc; F401 was the last measure-only flip candidate — now flipped to blocking (see A8 block above, PR #74 `18de45e`).**
>
> **2026-06-11 — A10 E2E spec promotion SHIPPED (PR #69, squash `45b6bec`) — leftovers A10 closed.** Promoted the three measure-first specs (`accessibility`, `fatigue-stage4-smokes`, `volume-progress`) into the **required** `e2e-functional` Chromium job by adding them to its spec list in `.github/workflows/ci.yml`. **No job rename / no branch-protection change** — the required context `E2E Functional (Chromium)` is unchanged, just wider coverage. **CI proof: the widened job ran "395 tests… 395 passed (12.2m)"** (exactly +45 over the prior 350 → the three specs ran integrated, not skipped); all 8 required checks green, `CLEAN`. Evidence behind the promotion: a throwaway `--repeat-each=5` ubuntu stability probe (`probe/a10-e2e-promotion-stability`, since deleted) → **225/225 green, zero flakes**, plus the 2026-06-05 deep-gate full-e2e green and a local pass. Their asserts are coarse thresholds (tap-target ≥32/≥44, viewport-bound ±1px, overflow boolean), not pixel-exact snapshots. Also updated `e2e/CLAUDE.md` (CI inclusion contract) + `docs/LEFTOVERS_BY_PRIORITY.md` (A10 done). **Guardrails at A10 time:** `nav-dropdown` + visual specs stayed excluded; issue #8 later fixed and promoted `nav-dropdown` on 2026-06-11, while `visual.spec.ts` / `visual-baseline-thumbnails.spec.ts` remain excluded. No production/pyright-baseline/flake8/tsc/schema/API/calc/visual-baseline change; `data/database.db` never staged. **⚠️ Post-merge watch:** monitor the first ~10 real PR runs of `e2e-functional` for any geometry flake — `volume-progress`'s ±1px viewport-bound asserts and `fatigue-stage4-smokes`'s overflow boolean are the only plausible cross-OS-sensitive spots; if one flakes, revert that single spec line only (one-line change, no protection impact). Local `main` was `origin/main` tip **`45b6bec`** after A10; A11 shipped next (see current block above). **A7–A11 all shipped; remaining P2 fast-follow is A12 misc; F401 still measure-only.**
>
> **2026-06-10 — pyright baseline-allowlist gate SHIPPED (PR #66, squash `8d110fa`) — leftovers A9 closed.** Flipped pyright to **blocking on net-new errors only** without fixing any existing error — the typing analog of the A8 flake8 flip. The `typecheck` job keeps the measure-only pyright count + artifact, then runs a **blocking** baseline-diff step. New: committed snapshot `docs/ci_cd_phase3/pyright-baseline.json` (**190 diagnostics / 58 distinct keys** under the committed `pyrightconfig.json`, py3.12 + Windows, pyright 1.1.410 — the old ~138 plan figure predates the calibration/fatigue code growth); reusable `scripts/pyright_baseline_diff.py` (normalizes `file` to repo-relative POSIX → cross-OS keys; keys by `file+rule+message+severity`; **multiset** counts so duplicates aren't hidden; fails only when a key's current count exceeds baseline; resolved baseline diagnostics never fail; `--write-baseline` regenerates; stdlib-only); `tests/test_pyright_baseline_diff.py` (**13 cases** incl. duplicate-count + resolved-baseline). The baseline **reproduced exactly on CI's Linux fresh-venv runner** (every diagnostic is intrinsic — zero `reportMissingImports` — so it's stub-independent). **Guardrails honored:** no existing pyright error fixed; `pyrightconfig.json`, F401, flake8, tsc, and all production/schema/API/calculation code untouched; `data/database.db` never staged. **Gotcha hit + fixed:** the typecheck job's `name:` is a branch-protection **required-check context** — an initial cosmetic rename orphaned the required check and left the PR green-but-`BLOCKED`; reverted the name and pinned it with a warning comment (did not touch branch protection — owner's call). **Verification:** local diff unchanged → PASS, deliberate temp error → FAIL(1); `pytest tests/test_pyright_baseline_diff.py` → **13 passed**; **CI all 8 checks green**, `mergeStateStatus: CLEAN`. Local `main` = `origin/main` tip **`8d110fa`** (0 commits ahead). Intervening since the `6b6b528` block below: PR #65 (`e26b895`, handover sync after A8). **A8 + A9 done; remaining P2 fast-follows: A10 (promote excluded specs), A11 (shard e2e), A12 (misc); F401 still measure-only.**
>
> **2026-06-10 — flake8 blocking-rule flip SHIPPED (PR #64, squash `6b6b528`) — leftovers A8 closed.** First rung of the Phase 3 flake8 "path to blocking": added `F811` (redefinition), `E711` (`== None`), `E712` (`== True/False`) to the blocking `--select=E9,F63,F7,F82` in the `lint` job — all three already sat at **0**, so the flip is safe. Aligned that step's `--exclude` with the measure-only `EXCL` (`.venv,...,node_modules`) as cheap hardening. The measure-only diagnostics now track **F401 as the sole remaining flip candidate** — its flip still needs a guardrailed cleanup PR first (`utils/__init__.py` re-exports + `app.py` side-effects are load-bearing). Also fixed the one E712 site: `tests/test_plan_generator.py:594` `== True` → `is True`. **Scope:** `.github/workflows/ci.yml`, `tests/test_plan_generator.py`, `docs/LEFTOVERS_BY_PRIORITY.md` (A8 marked done), `docs/ci_cd_phase3/PLANNING.md` (follow-up note). No production-code/calculation/schema/API change; `data/database.db` never staged. **Verification:** `flake8 --select=F811,E711,E712` → **0**; `pytest tests/test_plan_generator.py` → **38 passed**; **CI all 8 checks green** (`mergeStateStatus: CLEAN`, no change-requests). Local `main` = `origin/main` tip **`6b6b528`** (0 commits ahead). **Intervening since the `284dca4` block below:** PR #61 (`6acc537`, calibration leftovers/handover sync), PR #62 (`89062d1`, close P1 leftovers), PR #63 (`0d33563`, stabilize accessibility modal focus check) — all docs/test hygiene.
>
> **2026-06-10 — Stage 4 observer evidence-pipeline test-hardening SHIPPED (PR #59, squash `672491c`).** Tests-only, no source behavior change. Adds `tests/test_fatigue_stage4_observer.py` — **26 pytest cases** that lock the read-only / append-once / signal-bar contracts of the two scripts that *collect* the Stage 4 evidence gating Learned Calibration **Phase 2D-D** (`scripts/fatigue_stage4_observer.py` + `scripts/fatigue_stage4_status.py`). Purpose: protect the evidence-collection path so a future 2D-D unblock decision can trust the data the observer produces. Coverage: `_direction` band math, `_pending_combos` dedup, `_append_csv` header-once + parent-dir, `analyze`'s **≥2 same-direction = signal / 1 = noise** bar, and the **2D-D gate invariant** (`observe` on an empty `workout_log` → returns 0, appends nothing, no DB write; seeded log → logged-side unfilled rows, re-run no duplicates) plus `fatigue_stage4_status.main` JSON facts. All DB access via the isolated tmp-path test DB; live `data/database.db` untouched and not staged. **Guardrails:** no `utils/fatigue.py` thresholds/bands/landmarks, no estimator-priority/calibration-formula change, no 2D-D implementation (still BLOCKED). **Verification:** `tests/test_fatigue_stage4_observer.py` → **26 passed**; adjacent fatigue suites + new file → **201 passed**; **full `pytest tests/` → 1582 passed** (1556 documented baseline + 26 new). Files: `tests/test_fatigue_stage4_observer.py` (new), `docs/MASTER_HANDOVER.md` + `docs/ACTIVE_DEVELOPMENT.md` + `docs/fatigue_meter/PHASE2_PLANNING.md` (this docs refresh). **Since merged:** PR #60 (`284dca4`, `chore(mcp): drop puppeteer server, keep context7`) landed on top; local `main` = `origin/main` tip `284dca4` (0 commits ahead).
>
> **2026-06-09 — Learned Calibration Phase 2D-C SHIPPED to `origin/main` (PR #58, squash `5bf4880`).** Manual fatigue-context **nudge controls** are the third Phase 2D slice. Squash-merged from `feat/calibration-phase-2d-c-manual-nudge` (feature commit `0d0eabd`); branch deleted locally + remotely. Local `main` fast-forwarded to `origin/main` (0 commits ahead). CI all 8 checks green before merge. Working tree dirt is only runtime `data/database.db` (never staged).
> - **Workout Controls only.** A neutral manual-adjustment affordance rendered **inside the existing 2D-A fatigue-context section** of the Workout Controls "show the math" trace: ± steppers for **Weight** and **Sets** plus a **"Reset to suggestion"** button.
> - **Neutral manual nudge, not a fatigue-derived delta.** Each stepper moves the input by its **own native step** (weight `step` attr, else 1; sets 1), clamped to `min`. No fatigue band/percent → magnitude mapping (that is gated to 2D-D). **Weight + sets only; reps deferred.**
> - **Client-side only.** Buttons set input values directly (no `input` event → no user-dirty mark, no re-estimate); no API/write path, no persistence to `user_selection` / `workout_log` / `user_profile_lifts` (same contract as the MVP `Apply suggestion`). **Reset restores the estimator suggestion exactly** from the last resolved estimate (`latestTracePayload` weight + sets).
> - **Reuses the shared 2D-A toggle.** No new setting; toggle-off (block omitted server-side) removes the nudge controls too. **No schema/backend behavior change.**
> - **Code**: `static/js/modules/workout-plan.js` (nudge builders + handlers appended to `buildFatigueContextSection`); `static/css/pages-workout-plan.css` (neutral ink-toned `.workout-estimate-fatigue-nudge*` styles, light + dark — hand-maintained route bundle, no SCSS rebuild); `e2e/fatigue-context.spec.ts` (+1 spec proving per-input nudge / zero non-GET writes / exact reset, +1 toggle-off absence assertion).
> - **Guardrails**: no estimator suggestion-number change, no estimator-priority change, no fatigue-threshold/landmark/formula change (`utils/fatigue.py` untouched), no plan-row writes, no `workout_log`/`user_profile_lifts` writes, no auto-apply. **2D-D remains out of scope and gated.**
> - **Verification (2026-06-09):** full `pytest tests/` → **1556 passed** (client-side-only slice — no pytest delta from the 2D-B baseline); Chromium E2E `fatigue-context.spec.ts` + `workout-plan.spec.ts` + `learned-calibration.spec.ts` + `progression.spec.ts` + `user-profile.spec.ts` → **98 passed**. `data/database.db` not staged.
>
> **2026-06-09 — Learned Calibration Phase 2D-B SHIPPED to `origin/main` (PR #57, squash `9fb1337`).** The second Phase 2D slice extends the advisory fatigue-context layer to the **Progression page only** (`POST /get_exercise_suggestions`), reusing the 2D-A **shared toggle, settings, and copy verbatim** (one `fatigue_context_settings` row; no per-surface toggle). Strictly additive and default-off — every variant still ends with "This does not change your suggestion." Squash-merged from `feat/calibration-phase-2d-b-progression-context` (feature commit `8d358b0`); branch deleted locally + remotely. Local `main` fast-forwarded to `origin/main` (0 commits ahead).
> - **Additive response.** `/get_exercise_suggestions` keeps `data` as the suggestions **list** (existing contract untouched) and attaches the same `fatigue_context` block as a **top-level sibling** on the envelope, present only when the shared toggle is on and the exercise's primary muscle resolves; omitted otherwise. The attach is exception-guarded so it can never break suggestions.
> - **Batch helper, one page build.** New `utils/fatigue_context.build_fatigue_context_batch()` reads settings once and calls the shipped `build_fatigue_page_context` **at most once** per request (lazy — only when a ranked muscle resolves); per-exercise output is identical to the single builder via shared `_neutral_block` / `_block_from_page` helpers. **No new fatigue math.**
> - **UI.** A distinct "Fatigue context" chip + advisory section renders below the suggestion cards (`#suggestionsFatigueContext`), never merged into a card.
> - **Code**: `utils/fatigue_context.py` (extract helpers + batch); `routes/progression_plan.py`; `templates/progression_plan.html`; `static/js/modules/progression-plan.js`; `static/css/pages-progression.css` (hand-maintained route bundle — no SCSS rebuild); `tests/test_fatigue_context.py` (+5 batch tests); `tests/test_progression_plan_routes.py` (+3 contract tests, incl. `data` byte-for-byte unchanged); `e2e/progression.spec.ts` (+1 real-backend spec — placed here because `progression.spec.ts` runs in CI, `fatigue-context.spec.ts` does not).
> - **Guardrails**: no suggestion-number change, no progression-decision change, no estimator-priority change, no fatigue-threshold/landmark/formula change, no plan-row writes, no auto-apply; `utils/fatigue.py` untouched. 2D-C/2D-D out of scope.
> - **Verification (2026-06-08, pre-merge):** focused pytest **115 passed**; broader affected pytest **217 passed**; full `pytest tests/` **1556 passed** (1548 2D-A baseline + 8 new); Chromium E2E `progression.spec.ts` **26 passed**; `fatigue-context.spec.ts` + `user-profile.spec.ts` **29 passed**. **CI on PR #57: all 8 checks green** (Code Linting, Security Audit, Frontend Build, Run Tests, Type Check, E2E Smoke/Functional/Backup); `mergeStateStatus: CLEAN`, mergeable, no change-requests. `data/database.db` never staged.
>
> **2026-06-08 — Learned Calibration Phase 2D-A SHIPPED to `origin/main` (PR #56, squash `39fdd17`).** Advisory **fatigue context** is the first Phase 2D slice. The four local commits (`facd241` advisory fatigue context + `34840ee` 2D-A technical plan + `38d3b1c` 2D owner decisions + the prior docs refresh) merged as one squash commit `39fdd17` via feature branch `feat/calibration-phase-2d-fatigue-context`. Local `main` is **in sync with `origin/main` (0 commits ahead)** after a `git reset --mixed origin/main`; the feature branch was deleted locally **and** remotely by the squash-merge. Working tree dirty only on `data/database.db` (runtime; do not commit — never staged).
>
> **Phase 2D-A — advisory fatigue context (additive, post-estimate, default-off).** A read-only fatigue note for the muscle an exercise trains, shown inside Workout Controls "show the math" and behind an **independent** Profile toggle separate from Learned Calibration. It is strictly advisory — every variant ends with "This does not change your suggestion."
> - **Separate settings table** — new single-row `fatigue_context_settings` (`enabled` default 0, `context_source` ∈ `planned`/`logged`/`both` default `both`, `context_period` ∈ `this_session`/`this_week`/`last_4_weeks` default `this_week`). Wired into startup, `/erase-data` drop + reinit, and `tests/conftest.py` init/erase/clean lists. Not part of program backup (settings tables never were — restoring an old snapshot leaves it default-off).
> - **Additive only** — `routes/user_profile.py` attaches an optional `fatigue_context` block **after** `estimate_for_exercise()` returns (route/decorator layer); disabled → key omitted, response byte-for-byte unchanged. New `GET/POST /api/user_profile/fatigue_context_settings` (`success_response`/`error_response`, `VALIDATION_ERROR` on bad source/period).
> - **No new fatigue math** — reuses the shipped `utils.fatigue_data.build_fatigue_page_context` bands/percentages verbatim; maps the exercise's primary muscle via `canonicalize_muscle_for_fatigue`. Shows both planned + logged when they disagree; neutral advisory fallback for unranked / unknown / `Unassigned` (never high/low, never blocks). The advisory builder is fully exception-guarded so it can never break an estimate response.
> - **Code**: new `utils/fatigue_context.py` (settings helpers + `build_fatigue_context` + `attach_fatigue_context`); `utils/database.py` (`add_fatigue_context_settings_table`); `app.py`; `routes/user_profile.py`; `templates/user_profile.html` + `static/js/modules/user-profile.js` (independent toggle); `templates/workout_plan.html` + `static/js/modules/workout-plan.js` + `static/css/pages-workout-plan.css` (neutral "Fatigue context" chip + advisory section below the strength steps); `tests/test_fatigue_context.py` (24 cases incl. a regression guard proving estimate number/source/trace unchanged + a decorator-resilience test); `e2e/fatigue-context.spec.ts` (5 specs).
> - **Guardrails**: no suggestion-number change, no estimator-priority change, no fatigue-threshold/landmark/formula changes, no plan-row (`user_selection`) writes, no auto-apply. `utils/fatigue.py` untouched.
>
> **Verification (2026-06-08):** `pytest tests/test_fatigue_context.py tests/test_user_profile_routes.py` → **53 passed**; `pytest tests/test_database_user_profile.py tests/test_db_migration.py tests/test_harness_isolation.py tests/test_fatigue.py tests/test_fatigue_routes.py` → **159 passed**; `npx playwright test e2e/fatigue-context.spec.ts e2e/learned-calibration.spec.ts e2e/user-profile.spec.ts --project=chromium` → **37 passed**; **full `pytest tests/` → 1548 passed**. **CI: all 8 checks green before merge** (Security Audit, Code Linting, Frontend Build, Run Tests, Type Check, E2E Smoke/Functional/Backup); `mergeStateStatus: CLEAN`, mergeable. `data/database.db` never staged.
>
> **Remaining Phase 2D work:** **2D-A, 2D-B, and 2D-C are shipped** (PRs #56 / #57 / #58 — see top blocks). **2D-D** (actual suggestion modification — letting fatigue/volume change the suggested number) was **gate-reviewed 2026-06-09 and BLOCKED on insufficient Stage 4 real-use evidence; not started, do not start.** It would be the first advisory→prescriptive step (2D-A/B/C all keep the number unchanged), so it must not proceed without explicit owner approval **and** evidence. Current evidence (insufficient): live `workout_log` **0 rows**; `docs/fatigue_meter/stage4_calibration_log.csv` **absent** (no observer output); **0 of the required ≥2** same-direction real-use disagreements; the one historical real anchor (W20) agreed with the engine, and the synthetic `hard_4d` mismatch does not count. Unblock requires: a non-empty representative multi-week `workout_log`; ≥2 same-direction real-use disagreements via the observer/felt-label path; explicit owner approval to cross advisory→prescriptive; and decisions on touched output(s), magnitude, and double-counting (G4) with learned calibration. Conditional narrowest future sketch (NOT actionable): sets-only, user-accepted, client-side, no auto-apply, no persistence. Split + gate detail: [docs/user_profile/LEARNED_CALIBRATION_PLAN.md](../../../user_profile/LEARNED_CALIBRATION_PLAN.md) §"Phase 2D-D Gate Review — BLOCKED (2026-06-09)".
>
> **2026-06-07 — Learned Calibration Phase 2C SHIPPED to `main` (PR #55, squash `d3cb404`).** Promote-to-Profile is the last shipped learned-calibration slice. Local `main` is in sync with `origin/main`; feature branch `feat/calibration-phase-2c-promote-profile` merged and deleted. Working tree dirty only on `data/database.db` (runtime; do not commit).
>
> **Phase 2C — promote exact learned calibration rows to Profile reference lifts.** A per-row "Promote to reference lift" action on the `/user_profile` learned-calibration review table graduates an exact learned calibration into the user's declared Profile reference lift (`user_profile_lifts`). It writes the **measured top set** (`scored_weight × scored_max_reps` from the source `workout_log` row via `last_log_id`), basis-converted between dumbbell per-hand and total/system load. Eligibility: exact learned row with `medium`/`high` confidence, `match_direct_lift_key()` resolves to a known `KEY_LIFTS` slug, source log still has a usable scored top set, source exercise not `excluded` by `classify_tier()`.
> - **No schema change** — both endpoints of the write already exist (`learned_strength_calibrations` → `user_profile_lifts` via `upsert_user_profile_lift()`); no `conftest`/`/erase-data`/backup changes.
> - **No estimator-priority change** — `exact learned → exact log → related learned → Profile → cold-start → default` unchanged. While learned mode is on and the row is usable, Workout Controls still serves the learned suggestion; the promoted Profile value only surfaces via the pre-existing Profile/cold-start fallback and the cohort/accuracy displays. Learned row is **not deleted** by promotion (graduates, idempotent).
> - **No silent overwrite** — overwriting an existing reference lift requires UI confirm (old → new); server enforces a `REFERENCE_LIFT_EXISTS` 400 backstop. Route `POST /api/user_profile/calibration/promote` (`VALIDATION_ERROR` / `NOT_PROMOTABLE` / `REFERENCE_LIFT_EXISTS`); dashboard now uses `get_calibration_dashboard` with additive per-row promotion annotations.
> - **Code**: `utils/strength_calibration.py` (`_promotion_basis_factor`, `resolve_promotion_target`, `promote_calibration_to_profile`, dashboard annotations); `routes/user_profile.py`; `templates/user_profile.html` + `static/js/modules/user-profile.js` (promote button, confirm copy, toast); tests + `e2e/learned-calibration.spec.ts`.
>
> **Verification (2026-06-07):** **Full pytest baseline: 1524 passed.** Focused calibration suites green locally (64 passed). Playwright Chromium `learned-calibration.spec.ts` 8 passed, `user-profile.spec.ts` 24 passed. **CI: all 8 checks green** (Run Tests, E2E functional/smoke/backup, lint, frontend build, security, type-check). PR mergeable + CLEAN, no change-requests. `data/database.db` never staged.
>
> **Prior learned-calibration ships (all on `main`):** MVP (PR #37 `fd2e2f5`), Phase 2A related-transfer plumbing (PR #53 `0f8b4b7`), Phase 2B review surface (PR #54 `bad70c6`). Plan + status: [docs/user_profile/LEARNED_CALIBRATION_PLAN.md](../../../user_profile/LEARNED_CALIBRATION_PLAN.md).
>
> **Remaining learned-calibration Phase 2 work:** **Phase 2D — fatigue/volume-aware suggestions.** Design review is complete; **Phase 2D-A (advisory fatigue context) shipped 2026-06-08 (PR #56, `39fdd17`)** and **Phase 2D-B (progression fatigue context) shipped 2026-06-09 (PR #57, `9fb1337`)** — see the top block. 2D-C/2D-D remain open (do not start). Kept separate from strength transfer so fatigue logic does not become a hidden modifier inside Workout Controls.

- **Branch**: local `main`, **in sync with `origin/main` (0 commits ahead)**. Current tip is `284dca4` (PR #60 `chore(mcp): drop puppeteer server, keep context7`), on top of `672491c` (PR #59 Stage 4 observer evidence-pipeline tests — 26 new pytest cases, full-suite baseline 1582), `8cb4c55` (Phase 2D-D gate-review BLOCKED docs), `f442632` (post-PR #58 docs refresh), `5bf4880` (PR #58 Phase 2D-C manual fatigue-context nudge controls — squash of feature commit `0d0eabd`), on top of `f694333` (docs refresh after the PR #57 Phase 2D-B merge `9fb1337`), `9fb1337` (PR #57 Phase 2D-B — squash of feature commit `8d358b0`), `acb67b0` (docs refresh after the PR #56 Phase 2D-A merge `39fdd17`). Feature branch `feat/calibration-phase-2d-c-manual-nudge` merged and **deleted locally + remotely**. Feature branch `feat/calibration-phase-2d-b-progression-context` merged and **deleted locally + remotely**. The 2D-A squash was `39fdd17` — squash of `facd241` + `34840ee` 2D-A technical plan + `38d3b1c` 2D owner decisions + the prior docs refresh — on top of the Phase 2C baseline `eb4dbf6` (2026-06-07 learned-calibration Phase 2C handover close-out). Feature branch `feat/calibration-phase-2d-fatigue-context` merged and **deleted locally + remotely** by the squash-merge. The learned-calibration track landed on top of the 2026-05-29 handover-sync state: `eb4dbf6` (docs close-out), `d3cb404` (PR #55 Phase 2C promote-to-Profile), `bad70c6` (PR #54 Phase 2B review surface), `0f8b4b7` (PR #53 Phase 2A related-transfer plumbing); the prior tip was `df9b6f9` (movement_pattern cleanup) / `f2cdc23` (Stage 4 observer tooling) on top of `39193f6`. Expected working-tree dirt after this docs refresh is only `data/database.db` (runtime; **do not commit**). Feature branches `feat/calibration-phase-2c-promote-profile` (PR #55), `feat/calibration-phase-2b` (PR #54), and the Phase 2A branch merged and deleted; earlier `feat/body-composition-issue-21` (PR #31), `feat/fatigue-meter-phase-2` (PR #34), `feat/fatigue-meter-phase-2-stage-2` (PR #35) likewise. Earlier history on `main` (newest first): 2026-05-29 handover sync (this commit); `f2cdc23` Stage 4 calibration observer tooling (2026-05-29); `df9b6f9` `movement_pattern` cleanup (2026-05-25, 454 NULLs → 0); `39193f6` Phase 2 Stage 4 handoff refresh (2026-05-24); `1a93f66` Phase 2 Stage 3 docs close (2026-05-24); `d5b80bf` PR #35 Phase 2 Path 1 ship; `be22286` PR #34 Phase 2 Stage 1 close (catalog NULL cleanup); `24c6f46` PR #33 Phase 2 Stage 0 lock; `f01ccb9` Phase 2 planning extract; `15ea316` worktree-cleanup handoff sync; `21859a1` worktree-disposition docs sync (LEFTOVERS row #14 closed); `1956089` YouTube curation backlog closed (LEFTOVERS row #12 closed); `ff244aa` YouTube curation +20 rows (cumulative 56, closed by diminishing returns); `b5b8c7a` §4.6 visual-baseline `toHaveScreenshot()` lock-in; `f944366` KI-009 docs; `4bbe06b` xlsxwriter exporter (KI-009 fix); `6d87284` filter cache deletion (KI-001 resolved); 2026-05-23 docs hygiene; `0ae5b39` ui-hardening + Known Issues; `40d7dd2` Body Composition visual baselines; `89561df` navbar icon accents + motion; `ef475cc` navbar hover dropdowns; `18ad223` workout-cool §3.6 Profile bodymap; `de3e4d0` Profile #17/#18 hooks; `cf21191` YouTube curation 36 rows; `cbf745a` response-contract migration; `94482d7` PR #32 captured_at + parity.
- **Recent merges to `origin/main`** (newest first):
  - `5bf4880` — **PR #58** `feat(calibration): add manual fatigue-context nudge controls` (merged 2026-06-09). Phase 2D-C: a neutral client-side manual-adjustment affordance inside the Workout Controls 2D-A fatigue-context section — ± steppers for Weight + Sets plus "Reset to suggestion". Neutral manual nudge (each stepper moves the input by its own native step, clamped to `min`), **not** a fatigue-derived delta (gated to 2D-D); weight + sets only, reps deferred; client-side only (no API/write path, no persistence to `user_selection`/`workout_log`/`user_profile_lifts`); Reset restores the estimator suggestion exactly; reuses the shared 2D-A toggle; no schema/backend change. Code: `static/js/modules/workout-plan.js`, `static/css/pages-workout-plan.css`, `e2e/fatigue-context.spec.ts` (+1 spec, +1 toggle-off assertion). Verification: full pytest **1556 passed** (client-side-only — no pytest delta); Chromium E2E `fatigue-context` + `workout-plan` + `learned-calibration` + `progression` + `user-profile` **98 passed**; CI all 8 checks green pre-merge. 2D-D out of scope and gated.
  - `9fb1337` — **PR #57** `feat(calibration): add progression fatigue context surface` (merged 2026-06-09). Phase 2D-B: extends the 2D-A advisory fatigue-context layer to the Progression page only (`POST /get_exercise_suggestions`), reusing the shared toggle/settings/copy verbatim. Suggestions `data` list unchanged; additive `fatigue_context` block attached as a top-level sibling, present only when the shared toggle is on and the muscle resolves. New `build_fatigue_context_batch()` builds the fatigue page context at most once per request (no per-exercise scan, no new fatigue math). Guardrails: no suggestion-number change, no progression-decision change, no estimator-priority change, no fatigue-threshold/landmark/formula change, no plan-row writes, no auto-apply; `utils/fatigue.py` untouched. Verification: focused 115 / broader 217 / full pytest **1556 passed**; Chromium E2E progression 26, fatigue-context + user-profile 29; CI all 8 checks green pre-merge.
  - `39fdd17` — **PR #56** `feat(calibration): Phase 2D-A advisory fatigue context foundation` (merged 2026-06-08). Squash of the four-commit local stack (advisory fatigue context + 2D-A technical plan + 2D owner decisions + docs refresh). Additive, post-estimate, default-off advisory layer; new `fatigue_context_settings` table + `GET/POST /api/user_profile/fatigue_context_settings`; optional `fatigue_context` block attached after `estimate_for_exercise()`; neutral "Fatigue context" chip/details in Workout Controls; independent Profile toggle. Guardrails: no suggestion-number change, no estimator-priority change, no fatigue-threshold/landmark/formula change, no plan-row writes, no auto-apply; `utils/fatigue.py` untouched. Verification: 53 + 159 targeted pytest, 37 Chromium E2E, full pytest **1548 passed**; CI all 8 checks green pre-merge.
  - `d5b80bf` — **PR #35** `feat(fatigue): add stage 2 fatigue breakdown surface` (2026-05-23). Phase 2 Path 1 squash. Adds per-muscle fatigue accumulator (planned + logged + this-session/this-week/last-4-weeks windows) in `utils/fatigue.py`, `routes/fatigue.py` blueprint with `GET /fatigue?period=<window>`, `templates/fatigue.html` + `templates/_fatigue_muscle_bar.html` (planned + logged side-by-side bars sorted by % MRV desc), two SFR cards with `fatigue == 0 → "—"` sentinel, period selector dropdown, nav link in Analyze dropdown, "View per-muscle breakdown →" link on `_fatigue_badge.html`, SCSS additions, registered blueprint in `app.py` + `tests/conftest.py`. **91 new pytest cases** (79 unit + 12 integration; total 1351 → 1442). `e2e/fatigue.spec.ts` 8/8 Chromium green. Pre-merge restore point: backup id 5, label `pre-fatigue-meter-phase-2-stage-2-merge-2026-05-23`. Phase 1 surface preserved byte-identical (`calculate_set_fatigue`, `aggregate_session_fatigue`, `aggregate_weekly_fatigue`, `classify_*`, `*_FATIGUE_BANDS`, `PATTERN_WEIGHTS`, `LOAD_MULTIPLIER_BUCKETS`, `INTENSITY_MULTIPLIER_BUCKETS`, `tests/test_fatigue.py` Phase-1 classes, `scripts/fatigue_calibration_report.py::SCENARIOS`). Stage 3 verify-suite gate closed 2026-05-24 (`1a93f66`); Stage 4 calibration window OPEN 2026-05-24, earliest close 2026-06-07. *(Stage 4 subsequently **closed 2026-08-13** as no-evidence / no-change — PR #338, squash `700b5da`; see the Fatigue meter row in the workstream table.)*
  - `be22286` — **PR #34** `chore(fatigue): close Phase 2 Stage 1 prerequisites` (2026-05-23). Catalog cleanup pass — 633 `primary_muscle_group` NULLs eliminated. Inference rule (longest-alias-first, word-boundary regex against `utils.constants.MUSCLE_ALIAS ∪ MUSCLE_GROUPS`) resolved 132 of 633 to real muscles; remaining 501 dormant rows assigned the sentinel `"Unassigned"` (added to `utils/volume_taxonomy.COARSE_TO_BASIC → "Abdominals"` and `COARSE_TO_REPRESENTATIVE_ADVANCED → "upper-abdominals"` to keep volume rollup invariants satisfied). Regression test `tests/test_catalog_invariants.py::test_catalog_primary_muscle_group_has_no_nulls` added. Pre-flight backup id 5 captured (label `pre-fatigue-meter-phase-2-2026-05-23`). Reproducer script `scripts/fatigue_stage1_cleanup.py` (idempotent); dry-run twin `scripts/fatigue_stage1_cleanup_dryrun.py`. pytest 1350 → 1351. `movement_pattern` cleanup (454 NULLs) shipped 2026-05-25 via local `df9b6f9` (76 inferred, 378 `"unassigned"` sentinel; pytest 1442 → 1443) — see [PHASE2_PLANNING.md §10](../../../fatigue_meter/PHASE2_PLANNING.md) Open follow-ups item #5.
  - `24c6f46` — **PR #33** `docs(fatigue): lock Phase 2 Path 1 scope via Stage 0 walk` (2026-05-23). Stage 0 decisions D2.1–D2.10 + stretch decisions + catalog re-scope synced into `docs/fatigue_meter/BRAINSTORM.md §13.1 Phase 2 Decision Log` (Phase 1 D1–D13 rows preserved untouched). `docs/fatigue_meter/PHASE2_PLANNING.md` authored as canonical Phase 2 source. No code, no schema, no API.
  - `20b4b24` — **PR #31** `feat(body-composition): add page, API, and nav slot` (2026-05-20). Squash bundles the two pre-squash Body Composition Issue #21 commits: backend formula module + migration + tests (`utils/body_fat.py`, `add_body_composition_snapshots_table()` in `utils/database.py`, `tests/test_body_fat.py` 42 cases, `tests/test_db_migration.py` 7 cases) and the page + API + UI + Playwright slice (`routes/body_composition.py` blueprint with 4 endpoints, `templates/body_composition.html` page, `static/js/modules/body-composition.js` formula-mirror + wiring, `static/css/pages-body-composition.css` route bundle, navbar slot in `templates/base.html` + `static/css/navbar.css` + `static/js/modules/navbar.js`, `app.py` + `tests/conftest.py` blueprint registration, `tests/test_body_composition_routes.py` 18 cases, `e2e/body-composition.spec.ts` 4 specs, smoke + nav-dropdown updates). CI 6/6 green at merge. Opus review verdict: ready to merge. Non-blocking follow-ups recorded for later: (1) `captured_at` ISO format validation, (2) JS↔Python numeric parity Playwright assertion, (3) minor docs test-count drift refresh. `utils/fatigue.py`, `tests/test_fatigue.py`, `scripts/fatigue_calibration_report.py` were not touched.
  - `63c745d` — **PR #28** `fix(fatigue-badge): compact, intentional widget on summary pages` (2026-05-20). Presentation-only — 16 files changed, 184 insertions(+), 88 deletions(-). Restructures `templates/_fatigue_badge.html` (drops `.card`/`.card-body`, switches to a `<section>` grid; eyebrow + info icon header row, score + band readout row, period label right column on desktop / stacked on mobile). Rewrites `scss/_fatigue.scss` (translucent surface harmonized with `.summary-frame` glass; score 2.1rem/700 tabular-nums; band pill chip; dashed-outline empty-state pill; tighter padding drops desktop badge height ~162px → ~86px). Rebuilds `static/css/bootstrap.custom.min.css` + source map. Refreshes 12 visual snapshots for weekly+session × {desktop,tablet,mobile} × {light,dark}. **No `utils/fatigue.py`, no thresholds, no APIs, no calibration, no scenario-script changes.** Existing Playwright selectors (`.fatigue-badge`, `.fatigue-badge__info-btn`, `.fatigue-badge__band`) preserved. PR-recorded verification: pytest fatigue+summary 150 passed; `e2e/fatigue-stage4-smokes.spec.ts` 5 passed; `e2e/summary-pages.spec.ts` 20 passed; `e2e/visual.spec.ts` 42 passed (after intentional re-baseline).
  - `330b2a9` — **PR #27** `docs: refresh handoff after fatigue synthetic override` (2026-05-20). Docs-only — refreshed `docs/ACTIVE_DEVELOPMENT.md` + `docs/MASTER_HANDOVER.md` to reflect PR #25 + PR #26 on `origin/main` (current-SHA bump 631b5f8 → 2b34b50, recent-merges list, CI rows, fatigue-meter workstream-row update, 2026-05-20 override note in the "DO NOT REOPEN" block). No code, script, test, template, route, or runtime files touched.
  - `2b34b50` — **PR #26** `docs(fatigue): record synthetic calibration override` (2026-05-20). Docs-only — adds the 2026-05-20 owner-approved synthetic-override / coherence pass section to `docs/fatigue_meter/calibration-notes.md` (101 insertions, single file). Reuses the existing 2026-05-11 generated calibration report (`scripts/fatigue_calibration_report.py` with `persist=False`, seed=42, commit `fa8c326`) without re-running; documents the 3-of-4 coherence result (`hard_4d` mismatches with intended `heavy` → computed `moderate`); records two proposal hypotheses (A threshold drift, B scenario miscal — B preferred) but applies neither. No `utils/fatigue.py`, no scenario script, no DB changes. Stage 4 NOT claimed complete; parked state still in effect.
  - `1eebe54` — **PR #25** `docs: close stale handoff workstreams` (2026-05-19). Docs-only — reconciles `docs/MASTER_HANDOVER.md` + `docs/ACTIVE_DEVELOPMENT.md` after verifying that the redesign post-P8 triage queue (10 of 11 shipped; #1 deferred by owner) and the phase5_3i_plan workstream (planning doc shipped `c0da18e` + deleted `635fa3e`; `12c90ac` refactors held 5+ weeks under 1160-test baseline) were already closed on `origin/main` and the prior handover was stale. Local-only debug session-state files for both got CLOSED banners outside the repo.
  - `631b5f8` — **PR #22** `test(workout-cool §4.6): add visual-baseline thumbnail spec + seed` (2026-05-18). Adds `e2e/visual-baseline-thumbnails.spec.ts` (18 tests: desktop / tablet / mobile × light / dark × simple / advanced for plan; desktop / tablet / mobile × light / dark for log) + `scripts/seed_visual_baseline.py` + `.gitignore` entry for `e2e/artifacts/`. Behavioural assertions only — screenshot PNGs are inspection artifacts, not committed pixel baselines.
  - `bfd9087` — **PR #23** `chore: post-section-4 handoff refresh + nav e2e + dependency pins` (2026-05-18). Replaces closed PR #21 (which was `CONFLICTING` because its branch carried the seven pre-squash §4 commits on top of the squash already on `main`). Rebased the three follow-ups onto `origin/main` and re-pushed. Carries: `e2e/nav-dropdown.spec.ts` off-viewport dark-mode-toggle fix via `evaluate(() => toggle.click())`; Playwright 1.58.1→1.60.0, sass 1.69→1.94, typescript 5.3→5.9, `@types/node` 20.10→20.19.32, node engine `>=16`→`>=18`; Flask 3.1.1→3.1.3, pandas 2.2.3→3.0.3, click 8.1.7→8.3.3 (XlsxWriter removed); handoff doc refresh.
  - `8b348a5` — **PR #20** `feat(workout-cool §4): free-exercise-db exercise thumbnails` (2026-05-15). Squash bundles checkpoints 3–6: mapping proposal + curation (1784 auto / 98 confirmed / 10 manual / 5 rejected = 113 reviewed), `media_path` route contracts, DB whitespace repair, thumbnail UI + `escapeHtml()` / `resolveExerciseMediaSrc()` helpers, `safe_media_path` Jinja filter.
  - `7a77315` — **PR #19** `feat(workout-cool §4): vendor free-exercise-db assets (checkpoint 2)` (2026-05-14). `static/vendor/free-exercise-db/` assets, `LICENSE`, `NOTICE.md`, `VERSION`, `exercises.json`, 873 `0.jpg` images.
- **§4 is shipped and verified.** All four §4 deliverables (checkpoints 1–6 squash + visual baseline + dependency pins + nav e2e stabilization) are on `origin/main`.
- **§5 reference-video infrastructure + curated content are both shipped.** The modal, schema, route contracts, importer, and tests exist; `data/youtube_curated_top_n.csv` carries **56 curated rows + header** (cumulative across `cf21191` 36 rows + `ff244aa` +20 rows, 2026-05-22 → 2026-05-23). Long-tail uncurated exercises use the YouTube search fallback by design. Curation is **closed by diminishing returns** — see [docs/workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md](../../../workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md) "Curation Closed".
- **CI history on `origin/main`** (most recent four PRs):
  - PR #28 (2026-05-20): see PR description for verification numbers. Local pytest / Playwright not re-run in this docs-refresh.
  - PR #27 (2026-05-20): docs-only.
  - PR #26 (2026-05-20): 6/6 green — security-audit 25s, lint 27s, frontend-build 17s, dependency-check 29s, test 1m18s, e2e-smoke 1m12s. Docs-only diff.
  - PR #25 (2026-05-19): 6/6 green — security-audit 24s, lint 27s, frontend-build 23s, dependency-check 28s, test 1m36s, e2e-smoke 1m22s. Docs-only diff.
  - PR #23 (2026-05-18): 6/6 green — security-audit 23s, lint 26s, frontend-build 12s, dependency-check 28s, test 1m13s, e2e-smoke 1m29s. Confirms the Flask 3.1.3 / pandas 3.0.3 / click 8.3.3 / Playwright 1.60 / sass 1.94 / TS 5.9 / node 18 bumps are CI-clean.
  - PR #22 (2026-05-18): 6/6 green — 1m53s total. Visual-baseline spec is not in the CI smoke job; reviewer runs it manually via `npx playwright test e2e/visual-baseline-thumbnails.spec.ts --project=chromium` (worktree run on 2026-05-18: 18 passed in 21.3s).
- **Local verifications on 2026-05-18**:
  - `tests/test_free_exercise_db_mapping.py` — 85 passed in 3.34s.
  - `e2e/visual-baseline-thumbnails.spec.ts` in the visual-baseline worktree — 18 passed in 21.3s, including a confirmed thumbnail asset (`/static/vendor/free-exercise-db/exercises/Lateral_Raise_-_With_Bands/0.jpg → 200`).
- **Apply-mapping status**: `exercises.media_path` populated for **108 rows** (98 confirmed + 10 manual) in the main-checkout DB and the visual-baseline worktree DB. The committed CSV (`data/free_exercise_db_mapping.csv`) is reproducible/idempotent; rerunning `scripts/apply_free_exercise_db_mapping.py` on a fresh DB will produce the same 108 rows.
