# Open Work Execution Plan

**Status:** retained sequencing, decision gates and closed/parked boundaries from Q12
([`project_direction/AGREED_PLAN.md`](project_direction/AGREED_PLAN.md) §11).
The [GitHub Project board](https://github.com/users/AvihaiShai/projects/5/views/2) and its linked issues
own current public work tracking. Nothing here authorizes a packet, a merge, a setting change or a release.
**Current-state entry point:** [`MASTER_HANDOVER.md`](MASTER_HANDOVER.md) *Current State*.

**Section map.** This file holds §0, §5, §6, §7 and §9. The revision header and §§1–4, 8 and
10–26 moved on 2026-10-20 to
[`archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/open-work/OPEN_WORK_EXECUTION_HISTORY.md), retired to Git history on 2026-12-06;
a bare section number from those ranges, here or in another document, refers to that file.

## 0. Current actionable queue — reconciled 2026-10-22 at `b77cb742`

**Tracking cutover — 2026-10-25.** All public candidates from the completed migration have
verified GitHub destinations. Linked issues own their current status, decisions and completion
evidence; this file retains sequencing, approval boundaries and historical context.
Detailed plans and ledgers retain their contracts, approvals and evidence. Held private records
remain local; public summaries do not replace them. Nothing here grants execution, merge,
settings, baseline or release authority, or reopens closed/parked work.

The heading retains the earlier reconciliation date; the outgoing reading is preserved in the
[pre-cutover snapshot](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/ae5ec18c3293df302393b28195d8e12ceb92d176/docs/OPEN_WORK_EXECUTION_PLAN.md#L12).
This index and its linked destinations supersede historical §4/§8/§15 status words; §25/§26
remain dated logs. [`MASTER_HANDOVER.md`](MASTER_HANDOVER.md) *Current State* remains the entry point.

**Elsewhere:** parked work §5; closed work §6; owner-deferred accessibility exceptions
[`testing_phase2/A11Y_EXCEPTIONS.md`](testing_phase2/A11Y_EXCEPTIONS.md).

### 0.1 Named PR closeout and qualification

The owner delegated decisions and execution for #531–#533 to the consulting team on
2026-10-20. CI PLANNING §16.8 records the three independent advisers and the adopted
decisions. The necessary correction of D3 in #538 is recorded in §16.10; no later packet
is authorized by that repair or by the closeout.

| Item | Landed scope | Record | Next |
|---|---|---|---|
| CI/CD **B2** | #532 merged as `1a5e0e6f`; workflow lint on every PR and main push | CI PLANNING §15.6 | First main push `39428398134` succeeded, 26/26; lint job and both linters executed successfully. C4 promotion remains separate |
| CI/CD **E1 + D3** | #533 merged as `48d6a450`, after rebase and 26/26 fresh-head CI | CI PLANNING §§16.8–16.9 | [#583](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/583) tracks the first 2026-10-26 scheduled suite and visual runs separately; dispatch does not replace scheduled evidence. Manual receipts remain in the cited ledger. |
| D3 **repair #538** | Merged as `b86e9ad7`; exact literal suite filter, with strengthened existing contract | CI PLANNING §16.10 | Full pytest 5,569 passed / 2 skipped; PR CI 26/26. Corrected automatic suite delivery and recovery observed in 27 s; independent visual issue #537 stayed open until #548's merge closed it (H-LINUX row, §0.2) |
| Documentation **#531** | Handover refresh, single queue, Q9 publication and final CI receipts | This section; AGREED_PLAN §11; CI PLANNING §§15.6, 16.9–16.10 | **Merged** as `71c4cc6d` (2026-10-20), discharging this named merge closeout; it authorizes no next packet |

### 0.2 Owner decisions and owner-only actions

| Item | Tracking / retained gates | Record |
|---|---|---|
| **R2.3 — Q4/D2** (`JS Unit` required?) | [#592](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/592) closed the qualification ledger on 2026-12-05; [#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801) decided C4 activation 3:0, and `JS Unit (Vitest)` became the 13th required context on 2026-12-07; proof PR [#872](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/872) shows native blocking and recovery. The 50-job D2 condition and Q4 rename (#554, `73de866e`) stay closed. | [Exact ruling](r23_js_unit_promotion/DECISION.md); [`Q4_RENAME.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/r23_js_unit_promotion/Q4_RENAME.md); [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0 |
| **R2.4** (`visual-linux` in the release gate) | [#591](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/591) tracks the owner decision; [#583](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/583) tracks scheduled evidence. ADR-007's threshold, separate suite/visual clocks and owner signature still apply. | §15.4 item 5 |
| **R3** (real tag trigger) | [#584](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/584) tracks release-body dispatch and genuine owner-named tag proofs separately; dispatch success is not tag-trigger evidence. | §15.4 item 6; §4 R3 |
| **H-LINUX-UNSYNC-01** next step | Option A ran as CI/CD E3 (#529, `c7fec052`): one capture, first-parent boundary #463 → #464, no fix. **2026-10-21:** the owner took GATE1 option C on 2026-10-20 and approved the 77 regenerated Linux PNGs on 2026-10-21. #548 merged them as `c2020735`. GitHub closed #537 at the merge, through the PR body's closing keyword; the watch did not close it. Two later `main` compare dispatches, `39601909853` and `39604203934`, succeeded with compare executed and no baseline written. Each, however, needed Playwright retries for byte-gated captures (2 and 1 flaky), and a green reached through retries is not a pass ([`visual_determinism/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/visual_determinism/PLANNING.md) §8.1). The scheduled visual compare has run on 2026-10-26 (`40295844558`), 2026-11-02 (`41434489444`) and 2026-11-09 (`42610012553`), each concluding `success`, the first two only through a retry; the readings are in [`ci_cd_expansion/PLANNING.md`](ci_cd_expansion/PLANNING.md) §16.11 (#583, #641). Further fixes, wider matrices and baseline changes are unauthorized | [`GATE1.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE1.md), [`GATE2.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/deep_gate_linux_visual_failure_20260831/GATE2.md) |
| CI/CD owner actions | Settings/D1: [#588](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/588). Delivery/signing: [#591](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/591). Named PR/head merge approvals, credentials, spending and publication remain owner-only. C1a/C5 are activated; C1b CodeQL default setup was applied scan-only on 2026-10-24 on the owner's bounded answer ([#588](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/588) comment); C3 was applied on 2026-11-19 (first `main` push run and first Dependabot job not yet observed, [#589](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/589)); the owner declined the C1c native rule and D1 and deferred C2 the same day; C4's JS-only stage was applied on 2026-12-07 (JS Unit: [#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801)). Further actions retain `SETTINGS_ACTIVATION.md`'s gates. | CI PLANNING §3, §4, §6, §7; [`SETTINGS_ACTIVATION.md`](ci_cd_expansion/SETTINGS_ACTIVATION.md); §4 Track D1 |
| Project direction WS3–WS5 | WS3 #545 and WS4 slice 1 #556 shipped. [#593](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/593) records the WS3 follow-ups. [#594](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/594#issuecomment-7439918644) closed WS4 after the redesign with no further handler selected. WS5 acceptance: [#585](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/585) (closed as not planned 2026-11-17). Future handler extractions require separate approval. Gate 2 and workflow-slot sequencing still apply where specified. | AGREED_PLAN §6, §11 |
| Operation A remainder | Closed by owner decision 2026-11-10; `PREVENTION_COMPLETE` was not declared and is no longer pursued (§0.4 *Worktree cleanup campaign*) | [`worktree_cleanup/CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §19.6 |

### 0.3 Sequenced, not started

- **CI/CD core after B2 — complete.** B3 #539, A2 #540, A3 #549, G6 #552 and G7 #557 merged in
  that order; the Q4 rename #554 used the same `ci.yml` slot between G6 and G7. WS5 is next in line
  for the slot (CI PLANNING §22.1); that order grants no authority. F1/F3 are a separate delivery
  milestone and F2 is deferred. On 2026-11-19 the owner declined D1, and a delegated team
  decision ([#590](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/590)) declined
  A4, A5, B4, B5, G1 and G3–G5, recorded D2 as superseded and moved G2 and G8 to
  [#639](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/639) (CI PLANNING §4, §5, §7).
- **Project direction, documentation slices** — #541–#543 shipped. [#595](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/595) tracks
  remaining archive and workflow decisions under AGREED_PLAN §12. The CSS_PHASE4/`scan` batch's
  PRs 1–3 trigger is met; APP_PY has WS3 landed, but its archive and the LEFTOVERS/P1_6 archive
  still need consumer/CI-slot coordination. Every selected slice needs its own approval.
- **Workflow/retention decisions and deferred WS6** are tracked in
  [#595](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/595) under AGREED_PLAN §4, §9.2, §11 and §12. Other proposals remain with their owning
  plan and linked GitHub issue. Parked/declined items keep their triggers;
  tracking them does not select or authorize implementation.

### 0.4 Open obligations

| Obligation | Tracking / retained gates | Record |
|---|---|---|
| **CI/CD qualification** | [#583](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/583) tracks scheduled suite/visual readings; [#589](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/589) holds the 2026-11-19 dispositions of the native/watchdog proofs (ten of its thirteen entries declined; the watchdog proofs remain fixture-only evidence) and the C3 observations. Recorded bounded healing/delivery does not qualify broader cron/backup behavior. | CI PLANNING §§16.9–16.10 |
| **Workflow-lint residuals** | #546 (`28484dda`) closed implementation. The main-run lint and packaged-timing receipts are recorded (§16.11; [#582](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/582)). | CI PLANNING §15.5, §18 |
| **U1-FOLLOWUP-1** | **Closed 2026-10-22 by #553 (`5361ad6f`)**, the approved (a2)+(i) closeout filing for implementation [#551](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/551) (`a12b680f`), whose exact merged-main [JS job](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/actions/runs/39655584237/job/119414814441) succeeded on 14 files / 269 cases. Ledger and Q2: the JS-unit ledger row below | [`u1_followup_1_vitest/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/u1_followup_1_vitest/PLANNING.md#post-merge-receipt-and-closeout-record--2026-10-21); [`volume_failure_feedback/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/volume_failure_feedback/PLANNING.md) §v2.14; historical [`toast_action_continuity/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md) §4.3 |
| **JS-unit ledger debt** | [#592](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/592) closed the ledger on 2026-12-05; custody had passed from #582 on 2026-11-19, with the 85 observations after row 131. [#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801) holds the required-check decision. D2 stays closed; corpus/Q2 restart rulings remain with the qualification owner. No T0 is assigned here. | Retired [`STEP12_JS_UNIT_GATE0.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) §13.0 |
| **Worktree cleanup campaign** | **Closed by owner decision 2026-11-10.** The remaining extra checkouts were retired in one owner-approved pass. Operations E, F and G, `worktree_cleanup_amendment/` and the recovery plans are not pursued. Reviewer findings M3, M4 and L1, the items waived in `CLOSEOUT.md` §11 and the Operation A acceptance captures are waived, not passes. Branches, stashes and `refs/closeout/…` pins are retained. Standing rule and accepted limits: [`PARALLEL_WORKFLOW.md`](ai_workflow/PARALLEL_WORKFLOW.md#completion-and-retained-worktrees) | Retired [`worktree_cleanup/CLOSEOUT.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/worktree_cleanup/CLOSEOUT.md) §11, §15–§20 |
| **Feature-folder obligations** | Agent roles Phase 6 conditional; KI-005 Stage 4 restoration held; release-pipeline R3 and deep-gate entry conditions. The ADR-011 visual residual is held by [ADR-011](DECISIONS.md#adr-011-the-terminal-visual-contract-is-81-byte-gated-captures-plus-five-semantic-exemptions). Retired plans moved their open items to issues: D4 Packet C (#821) and the FINDING-1 quarantine notice (#822) | Each remaining folder's `PLANNING.md`; [`README.md`](README.md) *Feature folders → Active*; the issues named here |
| **Fatigue Stage-4 handoff** | Retired to Git history 2026-12-05 ([last copy](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/fatigue_meter/STAGE4_PARKED_HANDOFF.md)) | §7 |
| **Visual baselines** | Linux or Win32 regeneration needs separate owner authorization; a red is not a mandate | ADR-011; §26.5 |
| **Coordinated Playwright upgrade** | #603 tracks the next shared stable npm/Python version whose published drivers both contain the Windows advisory fix. Keep both Dependabot ignores while waiting. Update both pins in one PR, verify the bundled Chromium revisions and compare Linux and Windows against their current baselines. Obtain owner approval for the exact baseline changes in that PR. Capture the candidate’s first-attempt and retry JSON before extending G7 support. | [#603 review and package evidence](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/603#issuecomment-7428825458) · [Original dependency decision](P1_6_DEPENDENCY_QUEUE_CLOSEOUT.md#34-unblock-condition) |

### 0.5 Owner-gated items carried from `LEFTOVERS_BY_PRIORITY.md`

Owner-gated remainder of [`LEFTOVERS_BY_PRIORITY.md`](LEFTOVERS_BY_PRIORITY.md) as of 2026-10-20.
The issues that tracked it all closed on 2026-12-03 or 2026-12-04, and none of these items is
authorized. Its other open-looking rows are closed (§0.6), parked (§5), or owned
elsewhere: the two WP4.0 Windows rendering observations are ADR-011 residuals under
`MASTER_HANDOVER.md` § *Known Windows visual reds*; the Playwright bump is in §0.4; Testing
Strategy Phases 3 and 5, User Profile v2 and Fatigue Phase 3 are in §5.

| Item | Disposition |
|---|---|
| P2.4 — KI-005 manual-edit provenance staleness (accepted limitation) | [#687](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/687) closed on 2026-12-03 and stays the record of the accepted limitation. Reopen it only if the stale provenance misleads in real use; a UX change then needs a separately scoped proposal that the owner selects |
| LEFTOVERS §4 taxonomy markers | [#620](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/620) closed on 2026-12-03: `Front-Shoulder` stays the canonical label, and both `Mid/Upper Back` spellings keep mapping to `Upper Back`. A separately selected rename requires its own data/consumer migration and protected-calculation review; these markers are not a rename. |
| LEFTOVERS §4a FINDING-1 export feedback | [#784](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/784) closed on 2026-12-04; it tracked the follow-ups planned in [`export_followups/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/export_followups/PLANNING.md). PR #785 shipped the Export All Tables busy indicator. The Clear Plan confirmation now warns that it deletes the workout log entries imported from the plan (2026-12-05 decision). The Workout Log export control, Safari blob handling and the tall error toast were not selected on 2026-12-04, and each needs a new owner decision to reopen. #712's parked cosmetic suggestions remain unselected in [`export_deferred_proposals/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/export_deferred_proposals/PLANNING.md). [#625](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/625) closed on 2026-11-16 (PR #711), and [#712](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/712) decided its eight proposals in PR #780 (the Excel error toast now shows the server message). Site 7 remains unfixed by design. |
| P3 proposals — app-JS TypeScript checking, inert display utilities, cross-model `$orchestrate` and the CSS/refactor tail | [#623](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/623) closed the shared-CSS proposals as not planned on 2026-12-03, keeping the current behavior. `$orchestrate` was outside #623: the [orchestration plan](ai_workflow/CROSS_MODEL_ORCHESTRATION_PLAN.md#sign-off) records it as deferred, and its only trigger is an owner-approved Codex CLI upgrade ([trigger](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/cross-model-orchestration/CROSS_MODEL_ORCHESTRATION_HISTORY.md#the-trigger-for-revisiting)). App-JS TypeScript checking has no issue; [`LEFTOVERS_BY_PRIORITY.md`](LEFTOVERS_BY_PRIORITY.md#p3-proposals-kept-here) keeps it, and the dated [LEFTOVERS §1 P3 record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/6e2ae526453eae67bfcab6a84cd49a6b77d7c7db/docs/LEFTOVERS_BY_PRIORITY.md#p3--valid-proposals-not-forgotten-near-complete-work). `KNOWN_INERT` remains pinned; widening the utilities is a rendering change requiring separate baseline review. Parked boundaries in §5 remain. |
| LEFTOVERS §3 held local artifacts — `artifacts/wp4_4/`, `artifacts/environment-backups/…`, `artifacts/vbl_check/` | Owner housekeeping. Deleting anything further is a new owner decision with its own path-specific authorization; `data/auto_backup/*.db` snapshots belong to backup rotation and are never cleanup targets |

### 0.6 Closures that correct older sections

| Stale statement | Evidence |
|---|---|
| §4, §8 and §15 show deep-gate selector robustness Gate 1 (#474) in flight | #474 merged with an 18/18 post-merge pipeline (§25) |
| §4, §8 and §15 show H-LINUX-UNSYNC-01 as draft Gate 0 #475; §26.5 leaves options A–D due | #475 merged (§25); the Gate-1 diagnostic was executed and closed out by #481 (`22ee9ade`), which added §26; option A ran as E3, merged as #529 (`c7fec052`, 2026-10-19T19:06:05Z). The owner then took option C, which landed as #548 (§0.2) |
| §4, §8 and §15 show #472 and #473 open with MERGE recommendations | Both merged (§25); later Dependabot PRs through #525 and #535/#536 merged; the named closeout #531 merged as `71c4cc6d` |
| LEFTOVERS P3: six E2E specs hard-code `http://127.0.0.1:5000` | No `127.0.0.1:5000` or `localhost:5000` remains under `e2e/` at `f3adacf1`; the last change to those occurrences was #311 (`8b5231ab`) |
| Outside this file: at `f3adacf1`, the CI PLANNING §7 ledger rows for A1 (#530, `f3adacf1`) and E3 (#529) predate their merges, and the B2 / E1 + D3 authority in §0.1 is not yet recorded there | #532 merged those records as `1a5e0e6f`; see §0.1 |
| Outside this file: at `b77cb742`, the CI PLANNING §7 rows for the Q4 rename ("locally preparing"), G6 and G7 ("merge not approved"), and the C4 row's "standalone rename pending", predate their merges | #554 (`73de866e`), #552 (`155181d6`) and #557 (`b77cb742`) merged; updating those rows is the CI lane's |
| Earlier B2/E1+D3 status reads in progress or awaiting `run_visual` acknowledgement | #532/#533 merged; the delegated decision accepts input removal and keeps zizmor online while non-required. #538 repaired the suite filter; bounded live recovery is recorded. CI PLANNING §§15.6, 16.8–16.10; remaining qualification is in §0.4 |


## 5. Parked work — do not place in the active queue

| Area | Historical estimate | Tracking / retained boundary |
|---|---:|---|
| CSS C8 — 235 declarations crossing the frozen `@layer workout` span | 5–10 days | [#623](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/623) closed it as not planned on 2026-12-03: the 235 candidates were never certified deletions, the estimate is retired as a work list, and no new census or shared removal tool is selected. Reopening needs a new owner decision and a newly certified packet. |
| G4 — superset dark-tint gap | 1–3 days | [#623](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/623) closed it as not planned on 2026-12-03 and kept the current superset tint; `test_the_deferred_superset_tint_was_not_added` pins that no dark override is added. Reopening needs a visible defect or an explicit design requirement. |
| Fatigue Phase 3 | 8–15 days | [#630](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/630) closed on 2026-12-03 and [kept the Phase 3 proposals parked](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/630#issuecomment-7384848848), each with the evidence or approval it needs. Product roadmap, not incomplete v1 cleanup. Requires product scope and schema review. |
| User Profile per-exercise ratios | 3–5 days | [#628](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628) closed on 2026-12-05 and [kept it parked](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628#issuecomment-7428343822). v2 roadmap; per-exercise overrides need precedence rules. |
| User Profile auto-refresh from logs | 3–5 days | [#628](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628) closed on 2026-12-05 and [kept it parked](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628#issuecomment-7428343822). v2 roadmap; needs overwrite consent and rules for user-entered references. |
| Bodyweight-aware weighted lift estimates | 2–4 days | [#628](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628) closed on 2026-12-05 and [kept it parked](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628#issuecomment-7428343822). v2 roadmap; needs a load model and migration terms, and its calculation semantics require product-risk review. |
| User Profile confidence indicator | 1–2 days | [#628](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628) closed on 2026-12-05 and [kept it parked](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/628#issuecomment-7428343822). v2 roadmap; define the confidence contract and its statistical meaning before UI work. |
| Testing Strategy Phase 3 step 11 / Phase 5 proposals | Unknown | [#639](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/639) closed on 2026-12-03; [its optional designs remain available](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/639#issuecomment-7384338675) for individual selection. Do not execute until separately selected and planned. |

Parking means “not funded now,” not “safe to delete.” If the owner decides these will not be
built, update their source plans to **Not planned** so they stop appearing as ambiguous open
work.

## 6. Closed work — do not reopen from historical references

- Track A bug fixes, including CTE write-lock detection.
- Track B owner decisions, including weight-zero handling, validation bounds, export read-only
  behavior, null-routine aggregation, and the erase-flow backup banner.
- Refactor Phases -1 through 3 and WP4.4 `a–k`.
- The CSS P3 arc beyond `P3-a0`; it was deliberately terminated and retains no authorization.
- Body Composition implementation.
- Plan-volume integration.
- workout.cool integration; further curation is optional content work, not an incomplete
  integration.
- Bootstrap 5.3.8 and Node 24 AI-workflow ownership claims; both are released and no active
  claim remains.

If current code demonstrates a regression in one of these areas, open a new bug packet with new
evidence. Do not reactivate the old implementation plan.

## 7. Documentation retirement actions

- Preserve scan documents as historical evidence, with an explicit notice that they are not
  active backlog.
- The superseded Fatigue Stage-4 handoff was retired to Git history on 2026-12-05, after its
  2026-11-20 review date ([last copy](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/fatigue_meter/STAGE4_PARKED_HANDOFF.md)).
- Archive completed execution artifacts only under
  [`ai_workflow/DOC_RETENTION.md`](ai_workflow/DOC_RETENTION.md). Do not delete evidence merely
  to reduce the file count.
- Do not deprecate shipped Body Composition, plan-volume, workout.cool, or AI workflow behavior.
  Retire only stale planning surfaces around them.

## 9. Start checklist for every packet

- [ ] Confirm the item is still open in the latest `MASTER_HANDOVER.md` block, **read on `main`**
      — the block moved with #417 (`5111a7f`).
- [ ] Reproduce or re-measure it against current code.
- [ ] Check `ai_workflow/WORKSTREAM_OWNERSHIP.local.md` for path claims.
- [ ] Work in the existing checkout. Use a separate worktree only with explicit owner approval,
      created through `scripts/new-worktree.ps1` (`ai_workflow/PARALLEL_WORKFLOW.md`).
- [ ] Route the change through `ai_workflow/QUALITY_GATE.md`.
- [ ] Keep unrelated dirty-worktree changes untouched.
- [ ] Update the owning plan, current handover, and generated inventories only when required.
- [ ] Pass the gates that packet **itself** owes, as recorded in §4 and §8 — **not every packet
      owes both**; U2 owes Gate 1 only. A gate satisfied by a sibling packet does not carry over.
- [ ] Record a closed, parked, or rejected outcome so the item does not remain ambiguously open.
