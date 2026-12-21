# Plan Review — Pinned-Chromium contrast check on CI (#921)

*Status: Section 0 drafted 2026-12-15, with the owner's four additions of the same day folded in, then revised for evidence row E13. Gate 0 approved with amendments on 2026-12-15 (recorded below Section 0). Plan v1 drafted 2026-12-15; round-1 council reviews, response matrix and Plan v2 written the same day. Round 2 complete the same day: all three reviewers approved Plan v2, and the final edits for their findings were made afterwards. At Gate 1 the owner accepted points 1 and 3–7 and asked for amendments OA1 and OA2, written into Plan v2 the same day. Gate 1 approved 2026-12-15, with final amendments F1–F3. Implementation is authorized locally only (branch, implement, verify, once #928 releases the checkout); push and hosted steps stay separately gated. Gate 2 approved 2026-12-16 with three exceptions, and a local commit authorized. Committed locally with the implementation on `feat/921-contrast-check-ci`; not pushed.*

---

## Section 0 — Requirements Brief

### Summary for the owner

**What is proposed.** One new GitHub Actions workflow that runs only when someone starts it by hand. It runs on a hosted Windows runner. It runs the existing contrast tool, unchanged, on the fixed incoming commit `fe6e35de…` and on a candidate commit you supply. A separate check then validates each side's report on its own: exact case identities, no duplicates, nothing missing, 20 incoming and 29 candidate, each case's outcome, and agreement with `comparison.json`. It also proves the lockfile's pinned Chromium ran. The workflow uploads the evidence on every outcome.

**How a result reads.** A run is green only when every check passes. Otherwise it is red and names **every** failure class that applies:
- historical-control failure;
- candidate contrast regression;
- infrastructure or execution failure;
- missing, malformed or incomplete evidence.

A fully green candidate side does not make the run green when a historical control failed. There are no automatic retries, threshold changes or baseline changes.

**What does not change.** The three contrast files, the 4.5:1 threshold, the historical controls, the fixed incoming commit, every existing workflow and every required check.

**How it finishes.** Merging the workflow does not finish #921. The first dispatch from `main` with candidate `e629a835…` is the acceptance run. It supplies #918's outstanding evidence. #921 stays open until that run is recorded and you close it.

**What to expect.** That first run is also the comparison's first on a hosted runner and in Chromium 160. On 2026-12-15, in installed Chrome 159, one historical control measured **4.492916** against a must-stay-below line of 4.5. The margin in pinned Chromium is unknown. A historical-control failure with no candidate regression is a realistic first result. *Historical control measurement* below says how it would be investigated.

**What needs deciding** (details under *Open questions*):

| # | Decision | Recommendation |
|---|---|---|
| Q1 | Which result satisfies "Done when" | A complete run whose only failure, if any, is a candidate regression. A historical-control failure goes to Q7. |
| Q2 | Test before merge? | A labelled rehearsal on a throwaway branch, if you authorize the push. It cannot test input refusal. |
| Q3 | Where to implement | Wait for the other session to release the checkout. |
| Q4 | Allowed candidate commits | Only commits reachable from this repository's branches and tags. |
| Q5 | Evidence retention | 90 days, plus a permanent summary comment you authorize. |
| Q6 | The other pinned-browser scripts | No CI job. Record each one's reason in `docs/E2E_TESTING.md`. |
| Q7 | If a historical control does not reproduce | Record it red; compare evidence; isolate the browser only by runs you authorize; then you choose. |
| Q8 | Correct #921's text? | Yes, by a comment you authorize, after Q1 and Q7. |

The red Frame Check on `main` is out of scope. It is tracked in #925.

**Size.** Large: a new workflow, new tests and a new verification step. Gate 1 council review follows Gate 0.

**Evidence references.** `E1` to `E12` are rows in `artifacts/issue-921/GATE0_EVIDENCE.md`. The lead measured them read-only on 2026-12-15. That folder is gitignored, so the key facts are restated below. "Checked in source" means this brief's author re-read the file at `336c47c6`. "Owner, 2026-12-15" marks facts from the owner's additions.

The quoted request preserves the original reading list. Current [approval](../../CLAUDE.md#scope-and-approval) and [checkout](../../CLAUDE.md#checkout-isolation-and-retirement) rules replace the [autonomy](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/90c11e67c44e72062d83b022f1d641f5442a92c5/docs/ai_workflow/AUTONOMY.md) and [parallel workflow](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/90c11e67c44e72062d83b022f1d641f5442a92c5/docs/ai_workflow/PARALLEL_WORKFLOW.md) guides.

**Raw request** (verbatim)

> Start work on GitHub issue #921 — Run the pinned-Chromium contrast
> check on CI, because Smart App Control can block it locally.
>
> Repository: AvihaiShai/Hypertrophy-Toolbox-v3
>
> Use Claude Fable 5.2 with high reasoning effort.
>
> Start with Gate 0 (requirements only).
>
> Read first:
> - CLAUDE.md
> - AGENTS.md
> - docs/MASTER_HANDOVER.md
> - docs/ai_workflow/QUALITY_GATE.md
> - docs/ai_workflow/AUTONOMY.md
> - docs/ai_workflow/PARALLEL_WORKFLOW.md
> - GitHub issue #921, including its latest acceptance criteria
> - Relevant history and decisions from #916, #918, #922 and #924
> - docs/E2E_TESTING.md
> - e2e/scripts/contrast/run-contrast.py
> - e2e/scripts/contrast/contrast-probe.cjs
> - Existing relevant GitHub Actions workflows and workflow contract tests
>
> Follow the repository's manager-led workflow and mandatory delegation.
> Use only the agents required by the applicable workflow.
>
> OBJECTIVE
>
> Provide a reliable, manually triggered GitHub Actions workflow
> that executes the existing pinned-Chromium contrast comparison
> on an appropriate hosted Windows runner.
>
> The first real execution must supply the outstanding verification
> evidence for #918.
>
> Required historical revisions:
>
> Incoming:
> fe6e35de701e6750a07bb2cb8a6be2f4760ffffb
>
> Candidate:
> e629a835a9f2c8b07aab2559674d7f253c81d2c4
>
> Investigate and define requirements for:
>
> 1. Workflow architecture and runner selection.
> 2. Full Git history and safe validation of candidate commit IDs.
> 3. Reproducible Python, Node, Playwright and Chromium versions.
> 4. Preservation of the existing fixed incoming commit constraint.
> 5. Validation of all expected cases: 20 incoming and 29 candidate
>    for the historical comparison.
> 6. Failure handling for missing reports, partial execution, zero
>    cases, browser launch failures and failed assertions.
> 7. Artifact collection on success and failure, including comparison
>    reports, individual reports, per-case evidence and environment
>    identification.
> 8. GitHub Actions security, least-privilege permissions, dependency
>    pinning, input handling and artifact retention.
> 9. Workflow contract tests, negative tests and mutation checks.
> 10. Documentation for future manual executions.
> 11. The remaining pinned-browser scripts listed in #921, determining
>     whether each needs CI coverage or a documented disposition.
>
> IMPORTANT DESIGN QUESTION
>
> GitHub workflow_dispatch requires the workflow to exist on the
> default branch before its first manual execution.
>
> Propose a safe validation and rollout sequence that accounts for
> this constraint. Clearly distinguish pre-merge validation from
> post-merge execution and final acceptance.
>
> Do not mark #921 complete or close it automatically upon merging
> the workflow. Completion requires actual execution evidence for
> the historical comparison.
>
> BOUNDARIES
>
> - Keep this workflow manually triggered and non-required.
> - Preserve existing required CI checks and branch protection.
> - Do not change existing contrast thresholds, baselines, rendering
>   semantics or acceptance criteria.
> - Do not substitute installed Chrome for pinned Chromium.
> - Do not launch the blocked pinned browser locally.
> - Never weaken Windows security settings.
> - Preserve the approved local Hypothesis 6.155.7 exception.
> - Do not synchronize .venv to requirements.txt.
> - Do not alter unrelated application behavior or #902 work.
> - Check existing sessions and working-tree state before writing.
> - Do not switch branches, create worktrees or interfere with
>   another active session without appropriate owner approval.
> - Preserve all untracked planning documents.
>
> DELIVERABLE FOR THIS SESSION
>
> Perform the requirements investigation and prepare Gate 0
> using the repository's canonical planning workflow.
>
> Include:
> - Current-state findings, with evidence.
> - Proposed scope and explicit non-goals.
> - Acceptance criteria.
> - Risks and failure modes.
> - Decisions requiring owner input, with your recommendation
>   and trade-offs for each.
> - Expected verification and reviewer requirements.
> - Proposed rollout and completion criteria.
>
> Challenge any incorrect assumptions in issue #921 and report
> them with evidence.
>
> Stop at Gate 0 for my approval.
>
> Do not implement, commit, push, open a PR, dispatch workflows,
> merge or close any issue yet.

**Owner additions, 2026-12-15** (verbatim, relayed by the coordinator)

> 1. Validate each side's report.json independently. Require exact expected case identities, uniqueness, completeness, expected counts (20 incoming, 29 candidate), individual outcomes and consistency with comparison.json, accounting for the three intentionally excluded legacy cases.
>
> 2. Preserve existing contrast thresholds and historical controls. Explicitly distinguish:
> - Historical-control failure
> - Candidate contrast regression
> - Infrastructure or execution failure
> - Missing, malformed or incomplete evidence
> Each applicable failure must keep the workflow red. No automatic retries, threshold relaxation or baseline changes.
>
> 3. Document the 4.492916 historical measurement and explain how a first-run discrepancy on pinned Chromium 160 will be investigated. Include the proposed decision process if the historical control no longer reproduces.
>
> 4. Correction: the December 14 scheduled Frame Check reported 9 of 13 routes passed, with four failures: workout_log, workout_plan, progression and volume_splitter. Run ID 49374659839, commit 0f7cd75d. Keep this outside #921. You are authorized to open a separate tracking issue after confirming there is no existing duplicate.

**Problem**

The contrast comparison for #918 must run in the lockfile's pinned Chromium. On the owner's PC, Smart App Control blocks that browser (`docs/E2E_TESTING.md`, "Windows Smart App Control"). No other place runs it. So #918's contrast evidence is still outstanding, and any future pinned contrast check has nowhere to run.

The tool also has gaps that matter once nobody watches it run. It can exit green with fewer cases than planned. It does not prove which browser ran. Its summary file cannot show all 29 candidate cases. Its exit code does not say whether a red came from the candidate, from a historical control, from the machine or from missing files. Without an independent check and a complete evidence record, a CI run could look green without proving anything, or look red without saying why.

### Current-state findings

| # | Finding | Evidence |
|---|---|---|
| F1 | `run-contrast.py` requires `--incoming` to equal `fe6e35de…` (`HOME_SQUASH`). It already refuses a candidate that is not 40 lowercase hex, does not resolve, equals incoming, or does not descend from it. | Checked in source: lines 22, 47–50, 213, 219–222 |
| F2 | For each commit the tool archives the app, seeder, compiled CSS, seed database and lockfile. It seeds a private database, starts a private server, then runs the probe **from the workflow's own checkout**, not from the commit under test. Both phases run even if the first one fails. | Checked in source: lines 25–26, 76–120, 161, 233–238 |
| F3 | The case list comes from `plannedCases()` by phase only: 20 incoming, 29 candidate (26 `stock` + 3 `legacy`). This holds for any candidate. A case key is journey, width, theme, scale, variant and focus state, with no phase, so the 20 incoming keys are the same keys as 20 of the 26 candidate `stock` keys. | Checked in source: `contrast-probe.cjs` lines 792–834, 847; E3 |
| F4 | Both sides have controls. Without `--assert-incoming`, 11 incoming cases must stay **below** 4.5:1 (criterion `old`) and 9 must reach it; the README calls the latter "passing controls on Home". On the candidate side, 26 `stock` cases must reach 4.5:1 and the 3 `legacy` cases (reversible legacy paint) must stay below it. With `--assert-incoming`, the 11 incoming controls are judged as "must reach", and the README says that run "should exit nonzero". | Checked in source: probe lines 801–807, 893–896; `e2e/scripts/contrast/README.md` lines 8, 11, 14, 18 |
| F5 | The tool can be wrongly green: an empty or shortened case list exits 0. | Checked in source: probe line 953; E3 |
| F6 | `comparison.json` keeps only `stock` cases: 26 keys, of which 20 carry both phases and 6 (Plan add, Body save, Backup create, both themes) carry `incoming: null`. The 3 `legacy` cases are only in `candidate/report.json` and their `case.json` files. `comparison.json` is not written at all if an uncaught error (for example `JSONDecodeError` from preflight, or a `KeyError`) escapes `main()`. | Checked in source: `run-contrast.py` lines 170–197, 234–240; E3 |
| F7 | A browser launch failure happens before the probe's `try`, so that phase writes no `report.json`. A partial run still writes `report.json` with fewer cases. | Checked in source: probe lines 942–952 |
| F8 | The probe calls bare `chromium.launch()` (Playwright's own browser). It checks Playwright package versions against the lockfile. It records the browser version and platform, but not the revision, executable, OS, runner image, Python or Node. Nothing fails on a different browser version. | Checked in source: probe lines 933–944; E7 |
| F9 | The lockfile pins Playwright 1.66.0, which is Chromium 160.0.8195.19, revision 1259. The last recorded pinned pass of this comparison was 2026-11-29 on 1.61.0 / Chromium 149. No run in Chromium 160 was found. | Checked: `package-lock.json` lines 557–2891; `docs/E2E_TESTING.md` line 84; E4 |
| F10 | Installed Chrome 159.0.8154.59 at the two historical commits, 2026-12-15: 20/20 and 29/29 pass, both sides `assert_incoming: false`. Only the two dark Profile toast controls sit near 4.5:1. All margins: see *Historical control measurement* below. | E4, E13; coordinator, 2026-12-15 |
| F11 | The incoming app runs on the workflow checkout's Python packages, not its own: `requirements.txt` is not archived. Since `fe6e35de`, `requirements.txt` changed XlsxWriter, playwright and hypothesis. The contrast tool, lockfile and requirements are identical between the candidate and `main`. | Checked in source: lines 25–26; E2 |
| F12 | Both historical commits resolve, are ancestors of `main`, and incoming is an ancestor of candidate. | E2 |
| F13 | The hosted `windows-2022` runner installs Chrome Headless Shell 160.0.8195.19 / r1259. Under Chromium 149, frame measurements transferred byte-identically between hosted and the owner's PC. | E5 |
| F14 | The 2026-12-14 scheduled Frame Check (run `49374659839`, commit `0f7cd75d`) passed 9 of 13 routes. `workout_log`, `workout_plan`, `progression` and `volume_splitter` failed; the contrast probe also drives three of them. The last full green run was 2026-12-07 (12 of 12, Chromium 149). The cause is not attributed. Tracked in #925, outside #921. | Owner, 2026-12-15; E5 (corrected) |
| F15 | Time limits: each phase's browser run is capped at 1200 s, so the tool can take over 40 minutes before it gives up. Local runs take about 2.5 minutes. The `pwsh` preflight has no timeout and its first call can stall 10–30+ s. | Checked in source: lines 91–94, 162; E5, E6 |
| F16 | A local run directory is 252 MB. Only 17 MB is PNGs. The rest is exported source trees, `source.zip` files and private runtimes with `.db` files. | E7 |
| F17 | Actions policy: only six allowed actions, full-SHA pins required, read-only default token, 90-day maximum retention, 13 required contexts, Workflow Lint (actionlint + zizmor). `cache: pip`/`npm` save after candidate code has run, into a scope `main` workflows read. `fetch-depth: 0` fetches branches and tags only. | E8 |
| F18 | `frame-check.yml` is the nearest model: `contents: read`, `windows-2022`, `persist-credentials: false`, input passed through `env`, upload `if: always()` excluding `.db` and `runtime/`, 14-day retention. It also has a schedule and uses `cache: pip`/`npm`, which this workflow should not copy. | Checked in source |
| F19 | `ALL_WORKFLOWS` in `tests/test_release_workflow_contracts.py` is a literal, and a test fails when a workflow file appears without being registered. The Node and Python version contract tests list workflows by name. New tests change `docs/test_inventory/`. | Checked in source: lines 43–45, 420–437; E9 |
| F20 | `workflow_dispatch` needs the file on the default branch. Once there, `--ref <branch>` runs that branch's version. The repository has rehearsed workflows before through a temporary `push` trigger on a throwaway branch. #778 qualified `frame-check.yml` by post-merge dispatches, including a deliberately invalid input. | E10 |
| F21 | Remaining pinned-browser scripts: `k62-diagnostic.cjs` asserts Playwright 1.61.0 and Chromium 149, so it cannot run on today's lockfile anywhere. The integrated-review matrix needs a checkout of its delivery commit. The motion capture compares fixed commits with a human review. The `css_audit` probes compare supplied checkouts for future CSS packets. | Checked: `scripts/k62-diagnostic.cjs` lines 22, 243; E11 |
| F22 | The only checkout holds another live session's uncommitted edits (`.claude/commands/verify-and-polish.md` and three skill files) and four untracked planning folders. | E1 |
| F23 | **Status `incomplete` can hide a contrast result.** Six dark candidate `stock` cases carry a reversible legacy control *inside* the case: four Profile drafts, document selection and the warning toast. Those embedded controls, the unselected-text checks (digits and document text, both phases) and the restored-paint checks assert inside the journey. A miss throws. `scenario()` catches every throw and writes status `incomplete`, with the reason only in `error`; it never writes `contrast-failure` for these. The messages carry the cause: `… expected below 4.5:1 but measured N`, `… weakest color pair measured N`, and `Legacy warning should paint below 4.5:1` (whose reading is kept in `evidence.legacy.minimum`). Other throws, such as clipping, focus, selection geometry or the uncovered-digit control, are not contrast results. | Checked in source: probe lines 262–266, 284, 301–311, 431–432, 450–455, 553–558, 897–901, 204–216; E13 |

**Evidence notes.** Every E-row claim about code was confirmed in source. Two qualifications:
- **E4** gave only the weakest margins. E13 now gives all of them for installed Chrome 159 (see *Historical control measurement*). Pinned-Chromium margins, in 149 or 160, remain **unknown**.
- **E12** reports what issue #921 says. This brief's author cannot read GitHub, so the issue wording below rests on E12.

### Historical control measurement and a first-run discrepancy

**The measurement.** On 2026-12-15, in installed Chrome 159.0.8154.59, the incoming case `profileToast-320-dark-scale8-stock-close-focused` measured **4.492916097996769**. Its criterion is `old`: it passes only while it stays **below** 4.5:1. The margin is 0.0071. The neighbouring control `profileToast-320-dark-scale8-stock-normal` measured 4.441614672891048. The closest candidate "must reach" reading was 6.11. (Coordinator, 2026-12-15; E4.)

**All installed-Chrome margins** (E13, same run):

| Group | Must | Readings |
|---|---|---|
| Incoming controls (11) | stay below 4.5 | 4.4929 and 4.4416 (the two dark Profile toasts), 3.0471 (dark warning), eight at or below 1.51 |
| Incoming controls (9) | reach 4.5 | lowest 5.4762 (dark Volume toast) |
| Candidate `legacy` cases (3) | stay below 4.5 | 1.4719, 1.4894, 1.5189 |
| Candidate `stock` cases (26) | reach 4.5 | lowest 6.1104 (dark warning) |
| Controls embedded in 6 dark candidate `stock` cases | stay below 4.5 | four Profile drafts 1.0213, document selection 1.4143, warning toast 3.0471 |

Only the two dark Profile toast controls sit near the line.

**Where that run is kept.** `artifacts/issue-888-impl/artifacts/design-736/step5-review/contrast-preparation/comparison-jgtfsn0o` (E13). It exists. It sits inside the #888 scratch copy, so retiring that copy would delete it.

**What is not known.** Earlier pinned runs in Chromium 149 were judged green, but their measured values were not kept. So every margin in pinned Chromium, 149 or 160, is unknown. Installed Chrome 159 is not the browser the workflow will run.

**Why it matters.** This control proves the probe can still see the historical defect. If Chromium 160 or the hosted runner renders that toast slightly lighter, the value can reach 4.5:1. The control then fails, with no change in the candidate.

**How a first-run discrepancy is investigated** (subject to Q7):
1. The run stays red as a historical-control failure. It is recorded, not rerun.
2. That case's evidence is compared with the retained installed-Chrome run: `case.json`, the ink, backdrop and witness PNGs, scroll position, text and sampled colours. The question is whether the same page state rendered slightly differently, or whether the page reached a different state.
3. The two new variables, the hosted runner and Chromium 160, are separated only through runs the owner authorizes.
4. The owner decides what follows. Neither the 4.5:1 line nor the control's criterion is edited inside #921.

### Corrections and tightenings to issue #921

Based on E12's reading of the issue.

1. **"20 incoming and 29 candidate at these commits."** The counts come from the probe in the workflow's checkout, not from the commits (F3).
2. **A count read from `comparison.json`** would see 26 keys, not 29 (F6). Counts must come from each phase's `report.json` and `case.json` files; `comparison.json` is checked for agreement.
3. **"Uses the lockfile's Playwright version."** It is the workflow checkout's lockfile, not the candidate's (F2, F11).
4. **"The job completes for the two commits above, which supplies the evidence."** Ambiguous. A run can finish all 49 cases and still be red (F10). See Q1.
5. **"Records the exact Chromium version."** The tool records it but does not enforce it, and records neither revision, OS nor runner image (F8).
6. **A red first run has two new variables** besides the candidate: the hosted runner and Chromium 160 (F9, F13).
7. **"Not checked" scripts.** At least `k62-diagnostic.cjs` cannot run on today's lockfile on any machine. Smart App Control is not why it has no run (F21).
8. **Controls exist on both sides.** A "29 pass" includes 3 candidate controls that pass by staying *below* 4.5:1, and six candidate `stock` cases that each carry an embedded control. A "20 pass" includes 9 controls that must reach it (F4, F23).
9. **`--assert-incoming` must not be passed.** It turns 11 incoming controls into "must reach" checks that are expected to fail (F4). The case count does not change, so a count check cannot detect it.

**Acceptance criteria**

*Terms used below.*
- A **historical control** is any incoming case, any candidate `legacy` case, and the legacy control embedded in each of the six dark candidate `stock` cases (F23).
- A **candidate must-reach reading** is any reading on a candidate `stock` case that must reach 4.5:1: the case's own reading, its unselected-text check and its restored-paint check.
- A **contrast miss** is either a case with status `contrast-failure`, or a case with status `incomplete` whose recorded error is one of the contrast assertions in F23. The miss belongs to whatever reading failed, not to the case's status.

*Trigger, security and isolation (topics 1, 8)*

1. Given the new workflow file, when its triggers are read, then `workflow_dispatch` is the only trigger. It has no `push`, `pull_request`, `schedule` or other trigger.
2. Given the new workflow, when its permissions and steps are read, then the token has `contents: read` only, no step references a secret, checkout sets `persist-credentials: false`, every action is from the allowed list and pinned to a full SHA, and no `${{ }}` expression appears inside a `run:` script. Workflow Lint (actionlint and zizmor) passes on it.
3. Given the 13 required contexts and the release-expected list, when the PR merges, then the new job is in neither list. No existing workflow file and no existing check name changes.
4. Given the new workflow, when it is read, then it uses no dependency cache (`cache:` on setup actions or `actions/cache`).
5. Given the new workflow, when it is read, then it runs on a fixed Windows image label, not a `-latest` label.

*Inputs and history (topics 2, 4, 8)*

6. Given a dispatch, when the candidate value is not exactly 40 lowercase hex characters, or does not resolve to a commit in the fetched history, or equals the incoming commit, or does not descend from it, then the job fails before any dependency is installed, no browser starts, and the run names the reason.
7. Given the workflow, when its inputs are read, then there is no incoming input, and no input can change the expected case list, thresholds or classification. Every run compares against `fe6e35de701e6750a07bb2cb8a6be2f4760ffffb`. The candidate value reaches scripts only through an environment variable.
8. Given a dispatch, when the checkout step finishes, then all branches and tags with full history are present, so both historical commits resolve.

*Reproducible versions and the browser (topics 3, 4)*

9. Given a run, when dependencies install, then Python comes from `.python-version`, Python packages from `requirements.txt`, npm packages from `package-lock.json` through `npm ci`, and the browser from the installed Playwright's own Chromium.
10. Given a finished phase, when its `report.json` records a browser version other than the one the lockfile's Playwright declares for Chromium, then the run is red as an infrastructure or execution failure and names "browser mismatch". Installed Chrome is never used.
11. Given a dispatch, when the tool runs, then `--assert-incoming` is not passed, and both phases' `source.json` record `assert_incoming: false`. Any other value is missing, malformed or incomplete evidence.

*Per-side validation (topic 5; owner addition 1)*

12. Given a finished run, when the verification step reads `incoming/report.json`, then it checks that side on its own: valid JSON; `head` is the incoming commit and `phase` is `incoming`; exactly the 20 expected case keys, each once; a `case.json` for every key whose key and status match the report; and each case's outcome.
13. Given a finished run, when the verification step reads `candidate/report.json`, then it applies the same checks with the candidate commit, phase `candidate` and the 29 expected keys.
14. Given both reports pass criteria 12 and 13, when `comparison.json` is read, then it holds exactly the 26 expected `stock` keys. Each of the 20 shared keys carries both phases. Each of the 6 candidate-only keys carries `incoming: null`. Each status matches that side's `report.json`. The 3 `legacy` keys are absent from it and present in `candidate/report.json`. Its `outcomes` are 0 for both phases on a green run.
15. Given the expected keys, when they are looked up, then they are a fixed list in the repository, not computed from the probe during the run.

*Failure classes (topic 6; owner addition 2)*

16. Given a run, when it ends, then it is green only if every check in criteria 6–14 passes and every case has status `pass`. Otherwise it is red, and the job summary and verification record name **every** class that applies, with the conditions behind each:
    - **Historical-control failure**: a contrast miss on a historical control, including an embedded legacy control, or on a must-reach reading of an incoming case.
    - **Candidate contrast regression**: a contrast miss on a candidate must-reach reading.
    - **Infrastructure or execution failure**: refused input, setup or install fault, browser launch failure, browser mismatch, step timeout, tool crash, a nonzero tool exit with no case failure to explain it, or a case with status `incomplete` whose error is not one of F23's contrast assertions. An `incomplete` case whose cause cannot be established is named an execution failure, with "cause not established" stated. It is never a pass.
    - **Missing, malformed or incomplete evidence**: a missing or unreadable `report.json`, `case.json`, `source.json` or `comparison.json`; wrong head or phase; zero cases; fewer cases than expected; a duplicate or unknown key; a status that disagrees between files; `assert_incoming` not false; a missing environment record.
17. Given a run whose candidate side passed every case, when a historical control failed, then the run is red.
18. Given a contrast miss of either kind, when it is reported, then it shows the case key, side, which reading missed (the case's own reading, an embedded legacy control, unselected text or restored paint), the criterion, the measured value, and whether the case's status was `contrast-failure` or `incomplete`. The measured value comes from the recorded reading or, where the probe did not record it, from the error message.
19. Given the tool step fails, when the job continues, then the verification and upload steps still run. Given the tool exits nonzero and the verification step finds nothing, then the run is still red.
20. Given the workflow, when it is read, then nothing retries a failed step or case, and no step has `continue-on-error` that could turn a red into a green.

*Evidence and environment (topics 7, 8)*

21. Given a run that passes, fails, or reaches its step timeout, when the job ends, then one artifact is uploaded. It holds `comparison.json` if written, each phase's `report.json`, `source.json`, `identity.json`, `preflight.json` and seed, server and browser logs, every `case.json` and PNG, the verification record and the environment record.
22. Given the uploaded artifact, when its file list is read, then it contains no `.db` file, no exported `source/` tree, no `source.zip` and no `runtime/` tree.
23. Given a run, when the environment record is read, then it names the incoming commit, the candidate commit, the workflow's own commit and ref, Chromium version and revision, the Playwright packages' versions, Node and Python versions, OS version, runner image name and version, and run ID and attempt.
24. Given the new workflow, when it is read, then the artifact retention matches the Q5 decision.

*Unchanged contracts (topic 4; owner addition 2)*

25. Given the PR diff, when it is compared with its base, then `run-contrast.py`, `contrast-probe.cjs` and `contrast-paint.cjs` are byte-identical. The 4.5:1 threshold, every case's criterion, the historical controls and the fixed incoming commit are unchanged. No baseline file changes.

*Tests (topic 9)*

26. Given the contract tests, when each of these is broken in a copy of the workflow, then a test fails, and when it is restored, the test passes: dispatch-only trigger, `contents: read`, no secrets, not required and not release-expected, full-SHA pins, `persist-credentials: false`, no shell interpolation, no cache, fixed runner label, verification and upload on `always()`, the exclusions of criterion 22, a step timeout shorter than the job timeout, no incoming input, no `--assert-incoming`, and no retry or `continue-on-error`.
27. Given the verification step's tests, run without a browser, when fed prepared report sets, then a correct 20/29 set with a consistent `comparison.json` passes, and each condition in criterion 16 yields its class. These must be red: 26 candidate keys; a substituted key with the right count; a duplicate; an empty list; a missing report; malformed JSON; a status that disagrees with `comparison.json`; a `legacy` key inside `comparison.json`; a green candidate with one failed historical control. Each F23 message on an `incomplete` case yields its class: an embedded legacy control miss gives historical-control failure; a must-reach miss on a candidate case gives candidate contrast regression; a must-reach miss on an incoming case gives historical-control failure. An `incomplete` case with any other error, or an unreadable one, gives execution failure and never a pass. A set with failures in two classes names both. Removing any one check from the verifier makes at least one test fail. A contract test fails if the probe's assertion messages that the verifier relies on change.
28. Given the PR, when CI runs, then the new workflow is registered in `ALL_WORKFLOWS` and in the Node and Python version contracts, `docs/test_inventory/` is regenerated, full pytest is green, and pyright reports no net-new diagnostic.

*Documentation and remaining scripts (topics 10, 11; owner addition 3)*

29. Given `docs/E2E_TESTING.md`, when a maintainer reads it, then it says how to start a run, which candidates are refused, what each of the four failure classes means, where the evidence is, how long it is kept, that a red is never retried to reach green, and the investigation steps for a historical control that does not reproduce, as decided in Q7.
30. Given `docs/E2E_TESTING.md`, when the remaining pinned-browser scripts are looked up, then each script in F21 has a recorded disposition and reason.

*Rollout (design question)*

31. Given the PR, when its text is read, then it uses "Refs #921" and "Refs #918" and no closing keyword. After merge, #921 is still open.
32. Given the workflow is on `main`, when it is dispatched from `main` with an invalid candidate, then the run is refused before dependencies install. When it is then dispatched from `main` with `e629a835a9f2c8b07aab2559674d7f253c81d2c4`, its result and the measured value of `profileToast-320-dark-scale8-stock-close-focused` are recorded under the Q1 rule.

**Calculation surface**
- `none`. No function in `utils/` or any training calculation changes. The contrast measurement, its thresholds and criteria stay byte-identical (criterion 25).

**In scope**
- One new manual-only workflow that runs the existing contrast tool on a hosted Windows runner.
- A separate verification step: per-side validation, `comparison.json` agreement, browser identity, the four failure classes and the environment record.
- Evidence upload on every outcome, with exclusions.
- Contract tests, verifier tests and mutation checks; registration in the existing workflow contracts; test inventory regeneration.
- Documentation for running and reading the check, the control investigation steps, and a disposition for each remaining pinned-browser script.
- The rollout and acceptance run described below.

**Out of scope / non-goals**
- Any change to `run-contrast.py`, `contrast-probe.cjs`, `contrast-paint.cjs`, thresholds, criteria, historical controls, baselines, rendering or the fixed incoming commit.
- Making the check required, scheduled, or triggered by push or pull request.
- Automatic retries of any kind.
- Changing existing workflows, required checks or branch protection.
- Running pinned Chromium locally, or using installed Chrome in its place.
- Changing Windows security settings, the local Hypothesis 6.155.7 exception, or `.venv`.
- CI jobs for the remaining pinned-browser scripts (subject to Q6).
- The red Frame Check on `main`: tracked in #925.
- A change to a historical control, if one is needed: a separately reviewed change (Q7).
- Any #902 work or application behavior.
- Closing #921 on merge.

**Assumptions made**
- ⚠️ A separate workflow file, modelled on `frame-check.yml`, without its schedule and caches.
- ⚠️ `windows-2022`, the image of `visual-windows` and Frame Check. No retirement date was found (E5).
- ⚠️ No dependency caching, because a cache saved after candidate code ran is readable by `main` workflows (F17).
- ⚠️ A separate verification step, so the three contrast files stay byte-identical.
- ⚠️ The expected case keys live as a fixed list in the repository. A list computed from the probe during the run could not catch a changed probe.
- ⚠️ "Historical control" covers all 20 incoming cases (11 must stay below, 9 must reach), every must-reach reading inside an incoming case, the 3 candidate `legacy` cases and the 6 embedded legacy controls, because each checks the probe rather than the candidate. The owner's term may mean only the 11 must-stay-below incoming cases.
- ⚠️ The cause of an `incomplete` case is read from its recorded error, matched against the probe's assertion messages (F23), without changing the probe. Any `incomplete` that does not match is an execution failure. If Gate 1 finds the messages too weak to classify reliably, the fallback is "execution failure, cause not established", never a pass.
- ⚠️ The expected Chromium version is taken from the installed Playwright's own browser registry, which the lockfile pins.
- ⚠️ The Node version follows the existing workflows and their version contract.
- ⚠️ The historical comparison is the README's paired command, without `--assert-incoming` (F4). The 2026-11-29 run's exact command line was not re-read.
- ⚠️ `e2e/scripts/contrast/README.md` may get a pointer to the CI workflow. It is not one of the three files criterion 25 protects.
- ⚠️ Planning size is Large, so Gate 1 council review follows.

### Risks and failure modes

| Risk | Effect | Handling |
|---|---|---|
| The 4.492916 control reaches 4.5:1 under Chromium 160 or on the hosted runner | Historical-control failure with no candidate regression | Red (criterion 17). Recorded, not rerun. Investigated per Q7. No threshold or criterion change. |
| Pinned-Chromium margins were never kept | No baseline to say whether a change is large or small | Acceptance run records every measured minimum (criterion 18 and the artifact). In installed Chrome, every other control sits well clear of 4.5:1 (E13). |
| A contrast miss inside a case is written as `incomplete` (F23) | A historical-control failure or candidate regression is mislabelled as an execution failure | The verifier classifies by the reading that missed (criteria 16, 18, 27). Unmatched errors are execution failures, never passes. |
| The verifier depends on the probe's assertion wording (F23) | A future edit to a message silently moves misses into "execution failure" | A contract test pins those messages (criterion 27). The run stays red either way. |
| Accepting the candidate side alone after a control failure | The probe's power to see the old defect in this browser is then unproven | Q7 option D2 states this trade-off. |
| Frame Check failures on 3 routes the probe drives (F14, #925) | Cases may end `incomplete` in Chromium 160 | Classed as infrastructure or execution failure; cross-referenced with #925. Not fixed in #921. |
| Shortened or emptied case list exits 0 (F5) | False green | Identity check against a fixed list (criteria 12–15, 27). |
| `comparison.json` missing, showing 26, or disagreeing (F6) | Wrong count or no summary | Each side validated from its own report; `comparison.json` checked for agreement; absence is incomplete evidence. |
| Browser launch failure leaves no report (F7) | Looks like any other missing report | Both classes named: execution failure from the browser log, plus missing evidence. If the log cannot tell, "missing report" with the log attached. |
| Wrong browser runs (F8) | Evidence about the wrong renderer | Version check (criterion 10) and revision in the environment record. |
| Tool hangs up to 1200 s per phase (F15) | 40+ minute job; a job-level timeout would cancel the upload | Step timeout shorter than job timeout; verification and upload on `always()` (criteria 19, 21, 26). |
| Runner dies outright | No upload possible | Recorded as a failed run. Rerun only under the Q1 rule. |
| Candidate code runs on the runner (E8) | Candidate code could misuse the token or cache | Read-only token, no secrets, no stored credentials, no cache, candidates limited by Q4. |
| Dispatch from a branch runs that branch's workflow (F20) | A modified workflow could produce "evidence" | Environment record names the workflow commit and ref. Acceptance requires a dispatch from `main`. |
| Incoming runs on newer Python packages (F11) | Not the incoming commit's original environment | A known property of the existing tool; versions in the environment record. |
| Hosted image updates over time | Results drift between runs | Image name and version in the environment record. |
| Artifact expiry | Evidence lost | Permanent summary comment (Q5). |
| Retiring the #888 scratch copy `artifacts/issue-888-impl` | Deletes the installed-Chrome run Q7 compares against | Keep that copy, or move the run out of it on the owner's word, until #921 closes. |
| Shared checkout with another live session (F22) | Edits collide | Q3. |
| A rehearsal leaves a branch and run history (F20) | Clutter in the Actions tab | Owner deletes the branch; run labelled "rehearsal". |

### Expected verification and reviewers

From the change-type table in `docs/ai_workflow/QUALITY_GATE.md`:

- **CI workflows** (`.github/workflows/**`): full pytest; `code-reviewer` and `architecture-reviewer`, because a job is added.
- **E2E spec** (`e2e/**`), if the verifier lives under `e2e/scripts/`: its own tests. No local browser run is needed. Pinned Chromium is never launched locally.
- **Tooling / scripts** (`scripts/**`), if the verifier lives there instead: the targeted tests; `code-reviewer`.
- **AI workflow**, only if `e2e/CLAUDE.md` changes: `code-reviewer` or careful self-review.
- **Product docs** (`docs/E2E_TESTING.md`): none beyond the above.
- Required checks the table does not derive: `Test Inventory Drift` (regenerate), and the pyright baseline diff for any new `.py`.
- Plan stage: Gate 1 council with `architecture-reviewer`, `test-strategist` and `product-risk-reviewer`.
- Finish: `/verify-and-polish`. Reviewers check the final head after the suites. ⚠️ Vitest and the browser suite are not required by any matching row. If Gate 1 adds them, any browser run uses installed Chrome only.

### Rollout and completion criteria

1. **Gate 0**: you approve this brief and answer Q1–Q8.
2. **Gate 1**: council-reviewed Plan v2, approved by you.
3. **Implementation**: in the checkout Q3 names. Local tests only, none launching a browser.
4. **Pre-merge rehearsal** (only if Q2 approves): a throwaway branch with one extra commit adding a `push` trigger. Labelled **rehearsal, not acceptance**. That commit never reaches the PR.
5. **PR**: "Refs #921", "Refs #918". Reviewers on the final head. You merge.
6. **Post-merge qualification** from `main`: one dispatch with an invalid candidate, which must be refused before installs.
7. **Acceptance run** from `main` with candidate `e629a835…`. Recorded under Q1, including the measured value of the 4.492916 control.
8. **If a historical control failed**: the Q7 process runs before anything else is decided.
9. **Record**: a summary comment on #921 and #918, posted when you authorize it.
10. **Completion of #921**: you close it after steps 6–9. Nothing closes it automatically.

| Stage | Proves | Does not prove |
|---|---|---|
| Local tests | Workflow contracts and verifier logic, all four classes | That the hosted runner and browser work |
| Rehearsal | The workflow file works end to end on the hosted runner | Input refusal (a `push` event carries no inputs); that `main`'s file is the one that ran |
| Post-merge invalid dispatch | Input refusal on `main` | The measurement |
| Acceptance run | #918's evidence, in pinned Chromium on `main`'s workflow | Which variable caused a control failure, if one occurs |

### Topic coverage

| Request topic | Criteria |
|---|---|
| 1. Architecture and runner | 1, 5; assumptions |
| 2. Full history and candidate validation | 6, 8 |
| 3. Reproducible versions | 9, 10, 23 |
| 4. Fixed incoming commit | 7, 25 |
| 5. All expected cases | 12–15 |
| 6. Failure handling | 16–20 |
| 7. Artifacts and environment | 21, 22, 23 |
| 8. Security, pinning, inputs, retention | 2, 3, 4, 6, 7, 24 |
| 9. Contract, negative and mutation tests | 26, 27, 28 |
| 10. Documentation | 29 |
| 11. Remaining scripts | 30; Q6 |
| Design question: rollout | 31, 32; Q2 |
| Owner addition 1 | 12–15, 27 |
| Owner addition 2 | 16–20, 25 |
| Owner addition 3 | *Historical control measurement*; 29, 32; Q7 |
| Owner addition 4 | F14; out of scope (#925) |

**Open questions for the user**

**Q1. Which result satisfies the first "Done when" box?**
Under criteria 16–17 every failure is red. The question is what a red means for #921.
- *A. A green run only.* Clear, but a control shifting in Chromium 160 could block #921 indefinitely.
- *B. Any complete run with all 49 measured, red or green (lead's proposal).* If green, #918's evidence is a pass. If red for contrast, the failure is recorded, #921 stays open and you decide. No rerun to reach green. Only a run that failed before any browser case started (runner or download fault) may be rerun; the failed run is still recorded.
- *C. B, made specific by class.* Green: #921's box is met and #918 passes. Candidate contrast regression only: #921's box is met, because the workflow did its job; #918 has a finding. Historical-control failure, alone or with others: #921's box is not met; the Q7 process runs. Infrastructure or evidence failure: not a valid run; rerun only under B's rule.
- **Recommendation: C.** It keeps B's rules and says what each red means. One addition to B's rerun rule: a run cut off by the runner after cases started may be rerun only on your word, never automatically.

**Q2. Pre-merge validation.**
- *A. Rehearsal (lead's proposal).* After local browser-free tests, run the same file on a throwaway branch with one extra commit adding a `push` trigger. Labelled rehearsal. It needs your authorization to push, and you delete the branch. It finds runner or install faults before merge.
- *B. No rehearsal.* Qualify after merge, as #778 did. Less ceremony; a broken first version lands on `main` and is fixed by a follow-up PR.
- **Recommendation: A**, with limits stated up front. A `push` event carries no inputs, so the rehearsal commit must also supply the candidate, and it cannot test input refusal; that stays a post-merge step. Any contrast red in the rehearsal, including a historical-control failure, is reported to you at once and starts the Q7 evidence comparison early. It does not block the merge, because the workflow is the deliverable. Whether rehearsal runs appear under the same Actions entry as the merged workflow is not established.

**Q3. Where implementation happens.**
- *A. Wait until the other session releases the checkout (lead's proposal).* No collision risk. Delay depends on that session.
- *B. An owner-approved one-off scratch copy under `artifacts/`,* as done for #819 and #902 P2. Starts now; costs setup and a later handover.
- **Recommendation: A.** Fall back to B only if the wait becomes long.

**Q4. Which commits may be candidates?**
- *A. Only commits reachable from this repository's branches and tags (lead's proposal).* A squash-merged PR is tested through its squash commit.
- *B. Also pull-request refs.* Would allow fork code to run on the runner.
- *C. Only `main`.* Safest, but cannot check an unmerged PR, which is the main future use.
- **Recommendation: A.** Candidate code runs on the runner (E8); A limits it to code a collaborator pushed. The tool already requires the candidate to descend from incoming.

**Q5. Artifact retention.**
- *A. 90 days, the maximum, plus a permanent summary comment on #921 and #918 (lead's proposal).* Posting is your authorized step.
- *B. 14 days, as Frame Check.* Less storage; the acceptance evidence expires quickly.
- **Recommendation: A.** The comment should carry every failing case's measured minimum and the 4.492916 control's new value, since the artifact expires.

**Q6. Remaining pinned-browser scripts.**
- *A. No CI job for any; record each reason in `docs/E2E_TESTING.md` (lead's proposal).* Reconsider the `css_audit` probes when a CSS packet next needs one.
- *B. A CI path for the `css_audit` probes now.* They compare two supplied checkouts, so a generic job is speculative.
- **Recommendation: A.** `k62-diagnostic.cjs` cannot run on today's lockfile anywhere; the matrix and motion tools served #736, which is closed (F21).

**Q7. If a historical control does not reproduce, what is the process?** (Owner addition 3; lead's proposal, checked below.)
- *Step 1. Record the run and keep it red.* No rerun, no threshold or criterion edit.
- *Step 2. Compare that case's evidence with the retained installed-Chrome run* (`artifacts/issue-888-impl/artifacts/design-736/step5-review/contrast-preparation/comparison-jgtfsn0o`): `case.json`, ink, backdrop and witness PNGs, scroll position, text and sampled colours. This tells a rendering shift (same state, slightly different pixels) from a wrong page state (different scroll, text or focus). A wrong page state is an execution problem, not a contrast result. Limit: the baseline is installed Chrome 159, not pinned Chromium, so a small difference cannot be pinned on either the runner or Chromium 160 from this step alone.
- *Step 3. Separate the runner from Chromium 160, only through runs you authorize.* Pinned Chromium cannot be run locally, so the practical split is a diagnostic hosted run with the Playwright 1.61.0 lockfile (Chromium 149), dispatched from a separate branch with `--ref`. Its result is diagnosis, never acceptance. Same runner, different browser: if 149 still passes, Chromium 160 moved the value. Whether today's tool runs cleanly on that older lockfile has not been checked.
- *Step 4. You choose:*
  - *D1. Keep the comparison unresolved.* #921 stays open. Honest, but #918's evidence stays outstanding.
  - *D2. Accept the candidate side as separate evidence, with the control failure recorded.* Unblocks #918. Trade-off: the control exists to prove the probe still sees the old defect in this browser. Without it, a candidate pass is weaker evidence.
  - *D3. Open a separately reviewed change to the control*, outside #921, with its own Gate 0. Restores a working control, at the cost of a new packet.
- **Recommendation: steps 1–3 as written, then D3 if step 3 shows Chromium 160 moved the value; D2 only alongside D3, never alone.** I agree with the lead's process. Two additions: name step 2's limit, and keep the installed-Chrome run until #921 closes. It lives inside the #888 scratch copy, so that copy must not be retired before then.

**Q8. Correct #921's wording?** (Added by this brief.)
- *A. Post the corrections above as a comment on #921, on your authorization.*
- *B. Leave the issue as it is.* Its "Done when" stays ambiguous (correction 4).
- **Recommendation: A**, after Q1 and Q7 are answered, so the comment states the agreed completion rule.

### Gate 0 decision (2026-12-15)

The owner's decision, verbatim (relayed by the coordinator from `artifacts/issue-921/GATE0_APPROVAL.md`):

> Gate 0 approved for #921, subject to the amendments below.
>
> Astra independently reviewed the full Section 0 brief, the
> contrast implementation, historical evidence and assumptions.
>
> Record the following owner decisions in PLANNING.md.
>
> Q1: C, with clarification.
> A complete, valid run whose only failure is a genuine candidate
> contrast regression can satisfy #921's infrastructure objective.
> The workflow remains red, #918 must not be recorded as passing,
> and the regression must be tracked separately. Closing #921
> requires my explicit approval.
>
> Q2: A.
> Plan the pre-merge rehearsal. The temporary branch, push and
> execution require separate authorization. A rehearsal is never
> acceptance evidence.
>
> Q3: A.
> Wait for the #902 session to release the existing checkout before
> implementation. Preserve all unrelated files and planning documents.
>
> Q4: A, with safeguards.
> Explicitly verify candidate reachability from this repository's
> branches or tags. Object existence alone is insufficient.
> Document the trust boundary for executing candidate code.
> Acceptance evidence must come from the reviewed workflow on main.
>
> Q5: A.
> 90-day retention plus permanent evidence summaries on #921
> and #918. Posting requires separate authorization.
>
> Q6: A.
> Document the proposed dispositions. No additional CI jobs.
>
> Q7: Approve the proposed investigation process with these amendments:
> - Preserve all thresholds and historical controls.
> - Keep historical-control failures red.
> - Prefer D3 if a control requires modification.
> - Do not accept D2 without a separate owner decision.
> - A Chromium 149 diagnostic requires separate authorization.
> - A hosted runner with the same label is not necessarily the same
>   environment. Changing Playwright versions also changes another
>   variable. Do not claim that Chromium 160 is conclusively the cause
>   unless the evidence isolates that variable.
> - Preserve the installed-Chrome evidence under artifacts/issue-888-impl.
>
> Q8: A.
> Prepare the issue correction comment after recording these decisions.
> Do not post it without separate authorization.
>
> Additional acceptance requirements:
>
> 1. Browser identity
>    Verify and record the actual launched browser executable path,
>    its SHA-256, browser version, revision and agreement with the
>    expected Playwright-managed browser. Version alone is insufficient.
>    Establish feasibility at Gate 1 without changing the three
>    protected contrast scripts.
>
> 2. Artifact handling
>    Produce a minimum diagnostic artifact whenever the runner remains
>    available, including on input refusal, installation failure,
>    browser launch failure and timeout.
>    Upload all available evidence and identify missing files explicitly.
>    Never fabricate missing evidence or mark an incomplete run green.
>
> 3. Historical controls
>    I accept the proposed classification covering all 20 incoming
>    cases, the three standalone candidate legacy cases and the six
>    embedded legacy controls. Preserve the 20/29 case totals.
>
> 4. Security and independence
>    Preserve least-privilege permissions, full-SHA action pins,
>    no dependency caches, no persisted checkout credentials,
>    no secrets, and independent verification of evidence.
>    Address how the verifier and its expected case definitions
>    remain trustworthy when candidate code executes.
>
> I accept the remaining assumptions in Section 0.
>
> Record this Gate 0 approval and the amendments in the planning
> document. Preserve the original requirements and evidence history.
>
> Proceed to Gate 1 planning only, following the canonical manager-led
> /council-plan workflow, including all three mandatory independent
> council reviewers:
>
> - architecture-reviewer
> - test-strategist
> - product-risk-reviewer
>
> Produce Plan v1, the independent reviews, the response matrix
> and Plan v2. Explicitly reconcile every finding and demonstrate
> traceability to all approved acceptance criteria.
>
> Present the completed Gate 1 package for my approval.
>
> No implementation, workflow dispatch, branch creation, push,
> issue comment, PR creation or merge is authorized at this stage.
> Do not interfere with #902 or launch pinned Chromium locally.

### Approved amendments to the acceptance criteria

Criteria 1–32 above stay as written. This table records what the owner's decision changes or adds. Where a row says "supersedes", the amended wording binds, and the earlier text stays above as history.

| # | Source | Changes | Binding wording |
|---|---|---|---|
| 24 | Q5 | Resolves criterion 24 | The retention for both uploaded artifacts is **90 days**. |
| 30 | Q6 | Confirms criterion 30 | Each disposition is documented. No CI job is added for any of those scripts. |
| 33 | Q1 | Adds; supersedes the Q1 recommendation's line "Candidate contrast regression only: #921's box is met" | Given a complete, valid run whose only failure is a genuine candidate contrast regression, when it is recorded, then the workflow is red, #918 is not recorded as passing, the regression is tracked separately, and the run may count toward #921's infrastructure objective. #921 closes only with the owner's explicit approval. |
| 34 | Q2 | Adds | Given the pre-merge rehearsal, when it is planned, then the temporary branch, the push and the execution each need separate owner authorization, and the rehearsal's result is never used as acceptance evidence. |
| 35 | Q3 | Adds | Given implementation is ready to start, when the checkout is still held by the #902 session, then no work starts until that session releases it. Every unrelated file and planning document is preserved. |
| 36 | Q4 | Adds; tightens criterion 6 | Given a dispatch, when the candidate commit exists but is contained in no branch under `refs/remotes/origin` and no tag, then the run is refused before any dependency is installed. Object existence alone does not pass. |
| 37 | Q4 | Adds | Given `docs/E2E_TESTING.md`, when a maintainer reads it, then it states the trust boundary for running candidate code, in the words of Plan v1's *Trust design*. |
| 38 | Q4 | Adds; tightens criterion 32 | Given a run, when its verdict is recorded, then it is marked acceptance-eligible only if it was a `workflow_dispatch` of the reviewed workflow on `refs/heads/main`. Any other run is marked "not acceptance evidence". |
| 39 | Q5 | Adds | Given an acceptance run, when its result is known, then a permanent evidence summary is drafted for #921 and #918. Posting it needs separate owner authorization. |
| 40 | Q7 | Adds; supersedes two statements in Q7 | Given a historical-control failure, when it is investigated, then thresholds and controls are preserved, the run stays red, D3 is preferred if a control must change, D2 is not taken without a separate owner decision, a Chromium 149 diagnostic needs separate authorization, no record claims Chromium 160 is the cause unless the evidence isolates that variable, and the installed-Chrome evidence under `artifacts/issue-888-impl` is preserved. **Supersedes** Q7 step 3's "Same runner, different browser: if 149 still passes, Chromium 160 moved the value" (a hosted runner with the same label is not necessarily the same environment, and changing Playwright changes another variable), and the Q7 recommendation's "D2 only alongside D3". |
| 41 | Q8 | Adds | Given the corrections to #921, when they are prepared, then the comment text is drafted in this document and not posted without separate authorization. |
| 42 | Addition 1 | Adds; **supersedes criterion 10's version-only check** | Given a finished phase, when the browser is checked, then the record holds the launched executable's path, its SHA-256, the browser version and revision, and each agrees with the expected Playwright-managed browser. Any disagreement, or any value that cannot be read, turns the run red as an infrastructure or execution failure. Version alone never passes. The three contrast files are not changed to achieve this. |
| 43 | Addition 2 | Adds; **supersedes criterion 21's opening condition** ("a run that passes, fails, or reaches its step timeout") | Given any run where the runner stays available, including input refusal, install failure, browser launch failure and timeout, when the job ends, then a diagnostic artifact is uploaded with all evidence that exists, and the verdict lists every expected file that is missing by name. Missing evidence is never fabricated, and an incomplete run is never green. |
| 44 | Addition 3 | Adds; turns the Section 0 assumption on "historical control" into a criterion | Given the expected case definitions, when they are read, then all 20 incoming cases, the 3 standalone candidate `legacy` cases and the 6 embedded legacy controls are historical controls, and the totals stay 20 incoming and 29 candidate. |
| 45 | Addition 4 | Adds | Given candidate code has run, when the verdict is computed, then the verifier and the expected case definitions come from the reviewed workflow commit, on a machine where candidate code never ran, and the expected browser identity was captured before any candidate code ran. Least privilege, full-SHA pins, no caches, no persisted credentials and no secrets stay as in criteria 2 and 4. |

**Open point for Gate 1.** Criterion 21 says "one artifact is uploaded". The two-job design in Plan v1 uploads two: the raw evidence from the first job and the verdict from the second. Plan v1 proposes amending criterion 21 to "two artifacts, evidence and verdict". That is the owner's decision.

### Section 0 sign-off — GATE 0
- [x] User confirms the acceptance criteria match intent. (2026-12-15, with amendments 33–45)
- [x] User reviewed the assumptions and corrected or accepted each one. (2026-12-15: "I accept the remaining assumptions in Section 0.")
- [x] Blocking questions are answered. (2026-12-15: Q1–Q8 decided above.)

---

## Plan v1

*Drafted 2026-12-15 for council review. Not approved. No implementation is authorized.*

**Goal**: Give the repository a manual, non-required GitHub Actions check that runs the existing pinned-Chromium contrast comparison on a hosted Windows runner, decides the verdict independently of candidate code, and keeps the evidence, so that #918's outstanding contrast evidence can be supplied from `main`.

**Scope**
- **In**:
  - `.github/workflows/contrast-check.yml`: two jobs, dispatch only.
  - `scripts/contrast_ci/`: candidate check, browser identity capture, environment record, verifier and the fixed expected definitions.
  - Tests: workflow contracts with mutations, candidate check, verifier, expected-definition binding, browser identity parsing.
  - Registration in the three existing workflow contract files; test inventory regeneration.
  - `docs/E2E_TESTING.md` section and one row in `e2e/CLAUDE.md`'s CI inclusion table.
  - The rollout steps in *Sequence*, each authorized separately where marked.
- **Out**:
  - Any change to `run-contrast.py`, `contrast-probe.cjs`, `contrast-paint.cjs`, `e2e/scripts/contrast/README.md`, thresholds, criteria or controls.
  - Any change to an existing workflow file.
  - CI jobs for other pinned-browser scripts.
  - #925 (Frame Check), #902 work, application code.

### Design decisions

**DD1. Two jobs (lead's proposal, adopted).** `contrast-run` runs the tool and uploads raw evidence. `contrast-verdict` runs on a fresh machine, with a clean checkout of the same workflow commit, and decides the verdict. Reason: candidate code runs as the same user as every later step of its job (E16). In one job it could edit the verifier or the expected list before they run. A second job shares only the uploaded artifact and the declared job outputs. Criterion 45 needs this; nothing simpler meets it.

**DD2. Both jobs on `windows-2022`.** The first job must be Windows (the tool's preflight is Windows-only, and the comparison was qualified there). The second job could be Linux, but two facts favour Windows:
- `case.json` and `report.json` hold Windows paths.
- `source.json` records SHA-256 of the three tool files as checked out with CRLF line endings (E16). A Windows checkout of the same commit gives the same bytes, so the verifier compares hashes directly, with no normalization code.

**DD3. No dependency cache, no secrets, `contents: read`, `persist-credentials: false`, full-SHA pins** (criteria 2, 4, 45). Pins reuse the reviewed values already in `frame-check.yml` and `ci.yml`. `actions/download-artifact` is pinned only in `ci.yml` (`9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`, line 1280), not in `deep-gate.yml`. So the existing test `test_new_deep_gate_workflows_reuse_reviewed_pins_and_drop_checkout_credentials`, which compares only against `deep-gate.yml`, cannot simply be extended to this workflow (E17). A separate contract compares against the union of `deep-gate.yml` and `ci.yml` pins.

**DD4. New code lives in `scripts/contrast_ci/`**, beside the existing CI helpers (`scripts/ci_fan_in.py`, `scripts/ci_executed_report.py`). It is not under `e2e/scripts/contrast/`, which keeps the three protected files and their folder untouched.

**DD5. The verifier is stdlib-only Python.** The verdict job installs no dependencies, so nothing from PyPI or npm enters the job that decides the verdict.

**Departures from the lead's proposal**
- **Expected browser path comes from a real launch, not from an API.** `chromium.executablePath()` returns the full browser, but the probe's headless launch starts the separate headless shell (E14 trap). The identity step therefore launches Playwright's default headless Chromium once, before any candidate code, and reads the `<launching>` path Playwright itself logs. It does not rebuild the path from a folder convention or call internal registry code.
- **A post-run re-hash in the first job.** Criterion 42 needs the SHA-256 of the launched executable. The verdict job cannot hash a file on another machine. So the first job re-hashes the expected path after the tool, using an inline `Get-FileHash` in the workflow text, never a checkout script. This value is weaker than the pre-run hash and is documented as such.
- **The verdict job also checks the tool and lockfile hashes** recorded in `source.json` against its own clean checkout. This is cheap and catches a run made with modified tool files.
- **Stage outcomes travel as job outputs**, alongside the browser identity, so the verdict job knows which stage stopped even when no evidence file exists.
- **`setup-python` runs before the candidate check**, so the check is a tested Python script, not inline shell. Setting up Python installs no dependency, so criterion 6 still holds.

### Workflow shape

`.github/workflows/contrast-check.yml`, name `Contrast Check (Windows, manual)`. Trigger: `workflow_dispatch` with one input, `candidate` (string, required, no default). Top-level `permissions: contents: read`. No `concurrency` block: each run has its own runners and its own artifacts, and no state is shared.

**Job `contrast-run`**, name `Contrast run (Windows, manual)`, `runs-on: windows-2022`, `timeout-minutes: 60`.

| # | Step (id) | Runs | `timeout-minutes` | Writes | After candidate code? |
|---|---|---|---|---|---|
| 1 | Checkout | `actions/checkout`, `fetch-depth: 0`, `persist-credentials: false` | default | repository with all branches and tags | no |
| 2 | Set up Python | `actions/setup-python`, `python-version-file: '.python-version'`, no cache | default | — | no |
| 3 | Check the candidate (`check`) | `python -B scripts/contrast_ci/check_candidate.py`; candidate from `env: CONTRAST_CANDIDATE` | 5 | `artifacts/contrast-ci/run/input-check.json` | no |
| 4 | Set up Node.js | `actions/setup-node`, `node-version: '24'`, no cache | default | — | no |
| 5 | Install Python dependencies (`pip`) | `pip install -r requirements.txt` | 10 | — | no |
| 6 | Install npm dependencies (`npm`) | `npm ci` | 10 | — | no |
| 7 | Install Playwright Chromium (`playwright`) | `npx playwright install --with-deps chromium` | 10 | browsers under the default Playwright folder | no |
| 8 | Record the expected browser (`expected-browser`) | `node scripts/contrast_ci/browser_identity.cjs`; sets step outputs | 5 | `artifacts/contrast-ci/run/expected-browser.json` | no |
| 9 | Record the environment (`environment`) | `python -B scripts/contrast_ci/record_environment.py` | 5 | `artifacts/contrast-ci/run/environment.json` | no |
| 10 | Run the contrast comparison (`tool`) | inline `pwsh`: removes `GITHUB_ENV`, `GITHUB_PATH`, `GITHUB_OUTPUT`, `GITHUB_STATE` and `GITHUB_STEP_SUMMARY` from its environment, sets `DEBUG=pw:browser`, writes the start time, then runs `python -B e2e/scripts/contrast/run-contrast.py --incoming fe6e35de701e6750a07bb2cb8a6be2f4760ffffb --candidate $env:CONTRAST_CANDIDATE`, teeing output | 30 | `artifacts/contrast-ci/run/tool-start.json`, `artifacts/contrast-ci/run/tool.log`; the tool's own `artifacts/design-736/step5-review/contrast-preparation/comparison-*/` | **runs candidate code** |
| 11 | Re-hash the expected browser (`rehash`), `if: always()` | inline `pwsh`: `Get-FileHash` on the path from step 8's output; writes end time | 5 | `artifacts/contrast-ci/run/rehash.json`; step output | yes |
| 12 | Upload evidence, `if: always()` | `actions/upload-artifact`, name `contrast-evidence`, `retention-days: 90` | 10 | artifact | yes |

- **Job outputs:** step 8's `path`, `sha256`, `size`, `version`, `revision`; step 11's `sha256`; and `steps.<id>.outcome` for `check`, `pip`, `npm`, `playwright`, `expected-browser`, `environment`, `tool`, `rehash`. ⚠️ That `steps.<id>.outcome` is accepted in job outputs is to be confirmed by actionlint at implementation. If it is not, the verdict job falls back to `needs.contrast-run.result` plus which files exist, and says so in its record.
- **Upload path** (one input list):
  ```
  artifacts/contrast-ci/run
  artifacts/design-736/step5-review/contrast-preparation
  !artifacts/design-736/step5-review/contrast-preparation/**/source/**
  !artifacts/design-736/step5-review/contrast-preparation/**/source.zip
  !artifacts/design-736/step5-review/contrast-preparation/**/runtime/**
  !artifacts/design-736/step5-review/contrast-preparation/**/*.db
  ```
  `upload-artifact` stores files relative to their common folder, which shifts when only one of the two roots exists (for example after a refusal). The verifier therefore finds every file by name, never by a fixed artifact layout.
- **After step 10, job 1 runs no script from the checkout.** Steps 11 and 12 are inline workflow text and a pinned action, because candidate code could have edited the checkout (E16).

**Job `contrast-verdict`**, name `Contrast verdict (Windows, manual)`, `runs-on: windows-2022`, `timeout-minutes: 15`, `needs: contrast-run`, job-level `if: always()` so it runs after any outcome of job 1, including failure, timeout or a lost runner.

| # | Step | Runs | `timeout-minutes` | Writes |
|---|---|---|---|---|
| 1 | Checkout | `actions/checkout`, default depth, `persist-credentials: false` (same workflow commit) | default | clean checkout |
| 2 | Set up Python | `actions/setup-python`, `.python-version`, no cache | default | — |
| 3 | Download evidence, `if: always()` | `actions/download-artifact`, name `contrast-evidence`, path `artifacts/contrast-ci/evidence` | 5 | downloaded files, or nothing |
| 4 | Decide the verdict, `if: always()` | `python -B scripts/contrast_ci/verify.py --evidence artifacts/contrast-ci/evidence --expected scripts/contrast_ci/expected.json --record artifacts/contrast-ci/verdict/verdict.json --summary-file "$env:GITHUB_STEP_SUMMARY"`; job-1 outputs, `needs.contrast-run.result`, the candidate input, `github.ref`, `github.event_name`, `github.sha`, `github.workflow_sha`, `github.run_id` and `github.run_attempt` passed through `env:` | 5 | `artifacts/contrast-ci/verdict/verdict.json`, job summary; exits 1 unless green |
| 5 | Upload verdict, `if: always()` | `actions/upload-artifact`, name `contrast-verdict`, `retention-days: 90` | 5 | artifact |

**Timeouts and why.**
- Local runs take about 2.5 minutes for both phases (E6). A hosted Frame Check job with the same installs takes 7–8 minutes (F18). So a normal job 1 should take roughly 10–15 minutes.
- Tool step 30: the tool caps each phase at 1200 s. One hung phase plus one normal phase stays under 30, so the tool's own handling is kept. Both phases hanging is cut off at 30 and classed as a timeout.
- Job 1 60: a hang detector, about four times the expected job. Because 30 < 60, steps 11 and 12 still have time to run after a tool timeout (E6).
- Install steps 10 each and short steps 5: hang detectors only.
- Job 2 15: it downloads, reads JSON and uploads.

### Browser identity (criterion 42; E14)

1. **Expected identity, before candidate code** (job 1, step 8, `browser_identity.cjs`):
   - Starts a child Node process with `DEBUG=pw:browser` that calls Playwright's default headless `chromium.launch()`, as the probe does, then closes it.
   - Reads the single `pw:browser <launching> <path> …` line from the child's stderr.
   - Hashes that file (SHA-256) and records its size.
   - Records `browser.version()` from the child.
   - Reads `chromium-headless-shell` from the installed `playwright-core/browsers.json` for the expected revision and version (no checksum is published there, E14).
   - Requires the path's folder name to carry that revision (`chromium_headless_shell-<revision>`), and requires the child's version to equal the registry's.
   - Writes `expected-browser.json` and sets the step outputs. The runner reads outputs when the step ends, before candidate code exists on the machine (E16).
   - A failure here is a **browser launch failure before the comparison**; the tool never starts.
2. **Launched identity, during the tool.** The tool copies its caller's environment to the probe (E14), so `DEBUG=pw:browser` makes each phase's `browser.log` carry the `<launching>` line. No contrast file changes. No app code reads `DEBUG` (E14).
3. **After the tool** (job 1, step 11): inline `Get-FileHash` on the expected path.
4. **Comparison** (verdict job). Each phase must show:
   - exactly one `<launching>` line;
   - a path equal to the expected path;
   - a `report.json` `browser` field equal to the expected version;
   - a revision equal to the registry revision.

   The pre-run and post-run hashes must be equal. Any miss is `browser-mismatch`, and an unreadable value is `browser-identity-missing`. Both are infrastructure or execution failures.
5. **What this cannot show.** Candidate code could replace the binary before its own phase's launch and restore it afterwards. Both hashes would then match. See *Trust design*.
6. **Not yet measured** (E14): whether the extra log lines change probe timing on the hosted runner, and the runner binary's hash. Only a hosted run shows these.

### Trust design (criteria 36–38, 45; E16)

**Where candidate code runs.** Only in job 1, step 10. That means the candidate's seeder (`e2e/scripts/prepare_e2e_db.py`), its `app.py`, `utils` and `routes` inside the private server process, and its JavaScript inside the browser page. The incoming phase runs first and runs the fixed incoming commit. The probe itself comes from the workflow's checkout (E16).

**What candidate code can reach.** Everything that the job's user can reach on that machine: the checkout, `node_modules`, the installed browser, the evidence folder, and any script a later step of job 1 would run. It cannot reach a token with write rights (top-level `contents: read`, `persist-credentials: false`, no secrets). It cannot reach a cache (none is used).

**What is isolated from it.**
- The verdict job's machine, checkout, verifier and expected definitions. Candidate code never runs there.
- Values set before step 10: the expected browser identity and stage outcomes, held by the runner as job outputs.
- The workflow file: its inline steps 10–12 are read by the runner, not from the checkout on disk.
- The `GITHUB_*` file variables, removed from the tool's environment so they are not handed to candidate code. Candidate code could still search the disk for them. That is a reduction in exposure, not a guarantee.

**How the verifier stays trustworthy.**
- It runs from the workflow commit's clean checkout on the second machine.
- Its expected case list is a fixed file bound by a pytest contract to the unmodified probe's `plannedCases()` (E15), so a drift between the two reds CI before merge.
- It re-checks the tool and lockfile hashes recorded in `source.json` against its own checkout.

**What cannot be guaranteed.** The verdict job checks evidence produced on a machine where candidate code ran with full user rights. A candidate written to forge its evidence could do so, including the post-run hash. Reachability (criterion 36) limits candidates to commits a collaborator pushed to this repository.

**Trust boundary, in the words the documentation will use:**

> The candidate commit's code runs on the first job's machine, with the same rights as the workflow's own steps. Run this check only on a commit that is on one of this repository's branches or tags. The verdict is decided on a second, fresh machine, using the checker and case list from the reviewed workflow commit; candidate code never runs there and cannot change them. The verdict cannot prove that the evidence itself is genuine: a candidate written to forge its own evidence could do so. The check protects against broken or mistaken candidates, not against a hostile one. Acceptance evidence comes only from a dispatch of the reviewed workflow on `main`.

### Candidate check (criteria 6, 7, 36; E17)

`scripts/contrast_ci/check_candidate.py`, run in job 1 step 3, before any dependency install. It reads the incoming commit from `scripts/contrast_ci/expected.json` and the candidate from `CONTRAST_CANDIDATE`. It refuses, naming each reason, unless every check passes:

1. Exactly 40 characters of `[0-9a-f]`.
2. `git rev-parse --verify <oid>^{commit}` returns the same `<oid>`.
3. `<oid>` is not the incoming commit.
4. `git merge-base --is-ancestor <incoming> <oid>` succeeds.
5. `git for-each-ref --contains <oid> refs/remotes/origin refs/tags` returns at least one ref (E17). A commit object that exists but that no ref contains is refused.

It writes `input-check.json`: `ok`, each check's result, up to 20 containing refs, and the input as a JSON-escaped string cut to 200 characters. Exit 1 on refusal.

### Verifier (criteria 11–20, 23, 38, 42–45)

**Inputs.**
- The downloaded evidence folder (any layout).
- `scripts/contrast_ci/expected.json`. It holds the incoming commit and the ordered case lists. Each case has `key`, `criterion` (`old`/`readable`), `variant`, an `embedded_control` flag (true for the six dark candidate cases: Bench and Squat drafts at 320 and 1440, document selection, warning toast) and `historical` (per criterion 44).
- Environment values from job 2's `env:`: job-1 outputs, `needs.contrast-run.result`, candidate, ref, event, workflow commit, run ID and attempt.

**Checks, per side, independently** (criteria 12–13):
- `report.json` is present and parses.
- `head` and `phase` match.
- The keys equal the expected list exactly, each once. Missing, unknown and duplicate keys are each listed.
- Each key has a `case.json` with the same key and status, and with `criteria` equal to the expected criterion.
- Each `source.json` has `assert_incoming: false`.
- Each `source.json` `tools` hash equals the clean checkout's file hash, and its `runner_lock_sha256` equals the clean lockfile's hash.
- `report.json`'s `playwrightPackages` equal the clean lockfile's versions.

**Cross-check** (criterion 14): `comparison.json` holds exactly the 26 `stock` keys, `incoming: null` on the 6 candidate-only keys, statuses equal to each side's report, no `legacy` key, and `outcomes` 0/0 on a green run.

**Classification rules** (criteria 16–18):

| Evidence | Class |
|---|---|
| Incoming case, status `contrast-failure` | Historical-control failure |
| Candidate `legacy` case, status `contrast-failure` | Historical-control failure |
| Candidate `stock` case, status `contrast-failure` | Candidate contrast regression |
| `incomplete`, error's first line matches `expected below 4.5:1 but measured N` or `Legacy warning should paint below 4.5:1` | Historical-control failure (embedded legacy control) |
| `incomplete`, error matches `weakest color pair measured N`, incoming side | Historical-control failure |
| `incomplete`, error matches `weakest color pair measured N`, candidate side | Candidate contrast regression |
| `incomplete`, any other or unreadable error | Infrastructure or execution failure (`case-incomplete`, or `cause-not-established`) |
| Refusal, install fault, launch fault, browser mismatch, tool timeout or crash, unexplained nonzero exit, lost runner | Infrastructure or execution failure |
| Any missing, unreadable or inconsistent file, wrong head or phase, zero or missing or duplicate or unknown cases, `assert_incoming` not false, tool or lockfile hash mismatch, missing environment record | Missing, malformed or incomplete evidence |

The error patterns are anchored to the probe's exact message text. A contract test fails if that text changes in `contrast-probe.cjs`. Every class that applies is named. Green requires no class at all, `needs.contrast-run.result == success`, and the `tool` outcome `success`.

**Timeout versus crash.** When the tool step failed and `comparison.json` is absent, the verifier compares `tool-start.json` with `rehash.json`'s end time. An elapsed time at or above 30 minutes is `tool-timeout`; anything else is `tool-crashed`. Without both times it is `tool-stopped, cause not established`.

**Outputs.**
- `verdict.json`, schema `contrast-ci-verdict/1`:
  ```json
  {
    "schema": "contrast-ci-verdict/1",
    "result": "green | red",
    "acceptance_eligible": false,
    "classes": ["historical-control-failure", "..."],
    "conditions": [{"class": "...", "code": "...", "side": "incoming|candidate|run", "key": "...", "detail": "..."}],
    "sides": {"incoming": {"expected": 20, "found": 0, "missing": [], "unknown": [], "duplicates": [], "statuses": {}},
              "candidate": {"expected": 29, "found": 0, "missing": [], "unknown": [], "duplicates": [], "statuses": {}}},
    "misses": [{"key": "...", "side": "...", "reading": "case|embedded-legacy|unselected|restored",
                "criterion": "old|readable", "measured": 0.0, "status": "contrast-failure|incomplete"}],
    "browser": {"expected": {}, "launched": {"incoming": "...", "candidate": "..."},
                "sha256_before": "...", "sha256_after": "...", "agrees": false},
    "stages": {"check": "...", "pip": "...", "npm": "...", "playwright": "...", "expected-browser": "...",
               "environment": "...", "tool": "...", "rehash": "...", "job": "..."},
    "missing_files": [{"file": "...", "reason": "stage not reached | not produced"}],
    "environment": {},
    "run": {"incoming": "...", "candidate": "...", "workflow_sha": "...", "ref": "...", "event": "...",
            "run_id": "...", "attempt": "..."},
    "verifier": {"commit": "...", "expected_sha256": "..."}
  }
  ```
- The job summary shows the result, every class with its conditions, the per-side expected and found counts, the misses with measured values, browser identity, missing files, and "Acceptance evidence: yes/no".
- Exit code 0 only when green.

`acceptance_eligible` is true only for `workflow_dispatch` on `refs/heads/main` with a green or fully measured run (criterion 38). Whether the run counts toward #921 is then decided under criterion 33, by the owner.

### Failure handling

| Stage that fails | Evidence that exists | Listed as missing | Classes named | Why red |
|---|---|---|---|---|
| Candidate refused (step 3) | `input-check.json` | everything after step 3, "stage not reached" | infrastructure/execution (`input-refused`); missing evidence | job 1 fails; verdict has classes |
| Install fails (steps 5–7) | `input-check.json` | `expected-browser.json` onward | infrastructure/execution (`install-failed`, naming the step); missing evidence | same |
| Browser launch fails before the comparison (step 8) | input check; partial `expected-browser.json` if written | environment onward | infrastructure/execution (`browser-launch-failed`); missing evidence | same |
| Browser launch fails in a phase | that phase's `browser.log` (with the `<launching>` line), no `report.json` | that phase's `report.json`, `case.json` files | infrastructure/execution (`browser-launch-failed`); missing evidence | tool exits nonzero; verdict has classes |
| Tool step timeout | whatever the tool wrote; `tool-start.json`; `rehash.json` | `comparison.json`, unfinished reports | infrastructure/execution (`tool-timeout`); missing evidence | step fails; verdict has classes |
| Tool crash (uncaught error, F6) | per-phase files written so far | `comparison.json` | infrastructure/execution (`tool-crashed`); missing evidence | same |
| Job 1 timeout | possibly nothing uploaded | every file | infrastructure/execution (`job-timeout`); missing evidence | job 1 cancelled; verdict job still runs |
| Runner lost | nothing | every file | infrastructure/execution (`runner-lost`); missing evidence | `needs.contrast-run.result` not success; no artifact |
| Verdict runner lost | job 1 artifact only | the verdict | none recorded | job 2 fails; the workflow is red; a rerun of job 2 alone is allowed, as it executes no candidate code |

No stage fabricates a missing file. The verifier never infers a pass from an absent file.

### Artifacts

| Path | Change | Notes |
|---|---|---|
| `.github/workflows/contrast-check.yml` | new | Two jobs as above |
| `scripts/contrast_ci/expected.json` | new | Incoming commit; 20 + 29 ordered cases with criterion, variant, embedded-control and historical flags |
| `scripts/contrast_ci/check_candidate.py` | new | Format, existence, distinctness, ancestry, reachability |
| `scripts/contrast_ci/browser_identity.cjs` | new | Expected browser path, hash, size, version, revision; exports its parsing functions for tests |
| `scripts/contrast_ci/record_environment.py` | new | Node, Python, Playwright packages, OS version, `ImageOS`/`ImageVersion`, commits, run ID and attempt |
| `scripts/contrast_ci/verify.py` | new | Checks, classification, `verdict.json`, job summary |
| `tests/test_release_workflow_contracts.py` | modify | Add to `ALL_WORKFLOWS` and the parser census; contrast workflow contracts and their mutations |
| `tests/test_node_version_contract.py` | modify | Add the workflow |
| `tests/test_python_version_contract.py` | modify | Add the workflow |
| `tests/test_contrast_ci_check_candidate.py` | new | Temporary Git repository cases |
| `tests/test_contrast_ci_verify.py` | new | Fixture report sets, no browser |
| `tests/test_contrast_ci_expected_cases.py` | new | Binds `expected.json` to the probe and the tool |
| `tests/contrast_planned_cases.cjs` | new | Evaluates `plannedCases()` source with stub journeys (E15) |
| `tests/test_contrast_ci_browser_identity.py` | new | Runs Node over `browser_identity.cjs`'s parsing functions with fixture text |
| `docs/E2E_TESTING.md` | modify | How to run and read the check; trust boundary; investigation steps; script dispositions |
| `e2e/CLAUDE.md` | modify | One row in the CI inclusion contract table: manual, non-required |
| `docs/test_inventory/*` | regenerate | New tests |

**Effort**: L · **Owner**: implementing agent named by the manager, after Gate 1 · **Depends on**: Gate 1 approval; the #902 session releasing the checkout (Q3, criterion 35); no other packet.

**Sequence** ([A] = needs separate owner authorization)
1. Gate 1: council reviews, response matrix, Plan v2, owner approval.
2. Wait for the #902 session to release the checkout. Check `git status` and running sessions first. Preserve every unrelated and untracked file.
3. Implement on a new branch from `main` [A: branch creation].
4. Local tests only, none launching a browser: the new test files, the three modified contract files, full pytest, the pyright baseline diff, test inventory regeneration. Record each mutation run (see *Tests*).
5. Rehearsal [A: throwaway branch] [A: push] [A: execution]. One extra commit on top of the PR branch adds `push: branches: [<throwaway>]` and replaces the `candidate` input mapping with the literal `e629a835a9f2c8b07aab2559674d7f253c81d2c4`, because a `push` event carries no inputs. The verdict records "not acceptance evidence". Its result is reported to the owner. A contrast red starts the Q7 comparison early but does not block the merge. The owner deletes the branch.
6. Open the PR [A]. Text: "Refs #921", "Refs #918", no closing keyword. Reviewers on the final head after the suites.
7. Owner merges.
8. Post-merge qualification [A: dispatch]: `gh workflow run contrast-check.yml --ref main -f candidate=0000000000000000000000000000000000000000`. Expect refusal at step 3, `input-check.json` uploaded, verdict red with `input-refused`.
9. Acceptance run [A: dispatch]: `gh workflow run contrast-check.yml --ref main -f candidate=e629a835a9f2c8b07aab2559674d7f253c81d2c4`.
10. Record the result in this document: classes, misses, the measured value of `profileToast-320-dark-scale8-stock-close-focused`, browser identity, run ID and attempt.
11. If a historical control failed: the Q7 process as amended (criterion 40). A Chromium 149 diagnostic is [A].
12. If a genuine candidate regression: a separate tracking issue [A], #918 not recorded as passing (criterion 33).
13. Draft the #921 and #918 summaries; post them [A] (criterion 39). Post the #921 correction comment [A] (criterion 41).
14. The owner decides whether to close #921 [A] (criterion 33).

**State transitions**

| Start state → event | Expected result | Test |
|---|---|---|
| Workflow not on `main` → dispatch attempt | GitHub refuses; nothing runs | none needed (platform behaviour, E10) |
| Rehearsal branch → push | Both jobs run; verdict says "not acceptance evidence" | rehearsal (step 5) |
| Idle → dispatch with an invalid candidate | Refused at step 3; evidence artifact holds `input-check.json`; verdict red, `input-refused`, missing files listed | `test_contrast_ci_check_candidate.py`; verifier fixture "refusal"; post-merge step 8 |
| Idle → dispatch with an unreachable but existing commit | Refused at step 3 (`not-reachable`) | `test_contrast_ci_check_candidate.py` (dangling commit made with `commit-tree`) |
| Valid candidate → install fails | Evidence holds `input-check.json`; verdict red, `install-failed` | verifier fixture "install failed" |
| Installed → expected-browser launch fails | Tool never starts; verdict red, `browser-launch-failed` | verifier fixture |
| Tool running → a phase's browser fails to launch | Other phase still runs (F2); verdict red with both classes | verifier fixture |
| Tool running → step timeout | Upload still runs; verdict red, `tool-timeout`, missing files listed | verifier fixture; contract test step < job timeout; hosted only for the real timing |
| Tool running → uncaught error | No `comparison.json`; verdict red, `tool-crashed` | verifier fixture |
| Job 1 running → runner lost | No artifact; verdict job still runs; red, `runner-lost`, every file missing | verifier fixture "no evidence"; contract test job-level `if: always()` |
| Full run → all pass | Green; acceptance-eligible if on `main` | verifier fixture "green"; acceptance run (step 9) |
| Full run → candidate regression only | Red; #918 not passing; may count toward #921 on owner approval | verifier fixture; criterion 33 record |
| Full run → historical control failed, candidate all green | Red, historical-control failure | verifier fixture (criterion 17) |
| Full run → embedded control throws (`incomplete`) | Red, historical-control failure, measured value from the message | verifier fixture per message |
| Full run → failures in two classes | Red, both classes named | verifier fixture |
| Red run → owner-authorized rerun of the same run | New attempt with its own `attempt`; the earlier attempt's artifacts and verdict remain | verifier records `attempt`; no automatic retry exists (contract test) |
| Job 1 done → verdict runner lost | Workflow red; only job 2 may be rerun; it reads the same evidence | rehearsal or manual; hosted only |
| Two dispatches at once | Independent runs, artifacts per run; no shared cache | contract test "no cache, no concurrency group needed" |
| Dispatch with `--ref <branch>` | Runs the branch's file; verdict "not acceptance evidence" | verifier fixture on ref; criterion 38 |
| Artifact expired after 90 days | The summary comment remains (if posted) | none (platform behaviour) |

**Tests** (each contract below is checked against the real workflow text and against a mutated copy: the real text passes, the mutated copy fails, so every contract is exercised in both directions)

| Test | Proves criterion |
|---|---|
| Trigger set is exactly `{workflow_dispatch}`; mutation adds `push` | 1 |
| Top-level `permissions` is only `contents: read`; no `secrets.` anywhere; `persist-credentials: false` on every checkout; no `${{` in any `run:`; mutations for each | 2, 45 |
| Every `uses:` is a 40-hex pin present in `deep-gate.yml` ∪ `ci.yml`; mutation swaps a pin | 2, 45 |
| Job names absent from `PR_REQUIRED_CONTEXTS` and `RELEASE_EXPECTED_CONTEXTS`; mutation renames a job to a required name | 3 |
| No `cache:` key and no `actions/cache`; mutation adds `cache: 'pip'` | 4, 45 |
| Both jobs `runs-on: windows-2022`; mutation `windows-latest` | 5 |
| Inputs are exactly `{candidate}`; candidate reaches scripts only via `env:`; mutation adds `incoming` input | 7 |
| Check step precedes `setup-node`, `pip`, `npm ci` and `playwright install`; mutation reorders | 6, 36 |
| Checkout of job 1 has `fetch-depth: 0` | 8 |
| `python-version-file`; `node-version: '24'` (existing contract files) | 9 |
| Tool step: literal incoming equals `HOME_SQUASH` and `expected.json`; no `--assert-incoming`; sets `DEBUG=pw:browser`; removes the five `GITHUB_*` variables; mutations for each | 7, 11, 42, 45 |
| Steps 11–12 and job-2 steps 3–5 are `if: always()`; job 2 has `needs: contrast-run` and job-level `if: always()`; mutations remove each | 19, 43 |
| No `continue-on-error`, no retry loop; mutation adds one | 20 |
| Upload paths include the exclusions; `retention-days: 90` on both uploads; mutations | 22, 24 |
| Tool step `timeout-minutes` < job 1 `timeout-minutes`; mutation sets them equal | 26, 43 |
| After the tool step, job 1 runs no checkout script; mutation adds `python scripts/...` after it | 45 |
| Job 2 runs the verifier and expected file from its own checkout path; mutation points it at the evidence folder | 45 |
| `ALL_WORKFLOWS`, parser census, Node and Python version lists include the workflow | 28 |
| `test_contrast_ci_check_candidate.py`: valid commit; short ID; uppercase; non-hex; unknown commit; equals incoming; not a descendant; dangling commit no ref contains | 6, 36 |
| `test_contrast_ci_expected_cases.py`: `plannedCases()` evaluated from the probe's source equals `expected.json` in keys, order and criteria; 20/29; the 6 embedded flags; historical flags per criterion 44; the three message texts exist verbatim in the probe; incoming equals `HOME_SQUASH` | 12, 13, 15, 44 |
| `test_contrast_ci_verify.py`, green fixture: consistent 20/29 set passes | 12–14, 16 |
| Same, red fixtures: 26 candidate keys; substituted key; duplicate; empty; missing report; malformed JSON; status disagreeing with `comparison.json`; a `legacy` key in `comparison.json`; `assert_incoming: true`; wrong head; tool hash mismatch; candidate green with a failed historical control; each F23 message; unknown `incomplete` error; refusal; install failure; launch failure; timeout; crash; no evidence; browser path, version, revision or hash mismatch; two classes at once; non-`main` ref | 11–20, 38, 42, 43 |
| Verifier mutation run, manual and recorded in the PR: remove each check in turn, confirm at least one test fails, restore | 27 |
| `test_contrast_ci_browser_identity.py`: parses the `<launching>` line from fixture stderr; picks `chromium-headless-shell`, not `chromium`, from a fixture `browsers.json`; rejects a path whose folder lacks the revision; the script never calls `executablePath(` | 42 |

**Expected gates** (for `test-strategist` to confirm)
- pytest: the five new or modified contract files above, the four new test files, then full pytest (CI workflows row).
- e2e: none. No spec changes, and pinned Chromium is never launched locally.
- other:
  - pyright baseline diff for the new `.py` files;
  - `scripts/generate_test_inventory.py` regenerated;
  - Workflow Lint (actionlint, zizmor) in CI;
  - `/verify-and-polish` at the end. Its browser phase, if run, uses installed Chrome only.
- Reviewers at diff time: `code-reviewer` and `architecture-reviewer` (a job is added), then `unslop-reviewer`, all on the final head.

### Traceability

"Hosted only" means no local test can prove it; the named rollout step does.

| Criterion | Delivered by | Proved by |
|---|---|---|
| 1 | workflow `on:` | contract test |
| 2 | workflow permissions, checkouts, pins, `env:` mapping | contract tests; Workflow Lint |
| 3 | job names; no existing workflow edited | contract test; PR diff review |
| 4 | no cache keys | contract test |
| 5 | `runs-on` | contract test |
| 6 | `check_candidate.py`, step order | candidate tests; order contract; post-merge step 8 (hosted only for the real refusal) |
| 7 | one input; tool step literal | contract tests; expected-cases test |
| 8 | `fetch-depth: 0` | contract test; acceptance run (hosted only for real resolution) |
| 9 | setup steps, `pip`, `npm ci`, `playwright install` | version contracts; rehearsal (hosted only) |
| 10 | superseded by 42 | see 42 |
| 11 | tool step, verifier | contract test; verifier fixture |
| 12, 13 | verifier, `expected.json` | verifier fixtures; expected-cases test |
| 14 | verifier cross-check | verifier fixtures |
| 15 | `expected.json` | expected-cases test |
| 16, 17, 18 | verifier classification | verifier fixtures |
| 19 | `if: always()` steps, job 2 | contract tests; rehearsal (hosted only for a real failure path) |
| 20 | no retry, no `continue-on-error` | contract test |
| 21 | evidence and verdict artifacts (see Gate 1 point on "one artifact") | contract tests; rehearsal and acceptance run (hosted only) |
| 22 | upload exclusions | contract test; artifact listing on the rehearsal (hosted only) |
| 23 | `record_environment.py`, verifier `run` block | verifier fixture; acceptance run (hosted only for real values) |
| 24 | `retention-days: 90` | contract test |
| 25 | no edit to the three files | PR diff review; `source.json` tool-hash check at run time |
| 26 | contract tests themselves | mutation rows above |
| 27 | verifier tests | manual mutation run recorded in the PR |
| 28 | registrations, inventory | CI (`Test Inventory Drift`, full pytest, pyright) |
| 29 | `docs/E2E_TESTING.md` | review |
| 30 | `docs/E2E_TESTING.md` dispositions | review |
| 31 | PR text | review at sequence step 6 |
| 32 | sequence steps 8–10 | hosted only |
| 33 | sequence steps 10, 12, 14 | owner record |
| 34 | sequence step 5 | owner authorizations |
| 35 | sequence step 2 | process check before branch creation |
| 36 | `check_candidate.py` check 5 | candidate tests (dangling commit) |
| 37 | `docs/E2E_TESTING.md` trust boundary | review |
| 38 | verifier `acceptance_eligible` | verifier fixture; acceptance run on `main` (hosted only) |
| 39 | sequence step 13 | owner authorization |
| 40 | `docs/E2E_TESTING.md` investigation steps; sequence step 11 | review; owner decisions |
| 41 | draft comment below | review; owner authorization |
| 42 | `browser_identity.cjs`, `DEBUG=pw:browser`, re-hash step, verifier | browser-identity tests; verifier fixtures; **hosted only** for the real launched path, hash and timing |
| 43 | `if: always()` upload, verifier `missing_files` | verifier fixtures; contract tests; **hosted only** for a real refusal (step 8) and a real timeout (not planned to be forced) |
| 44 | `expected.json` flags | expected-cases test |
| 45 | two jobs, outputs, env removal, verifier from clean checkout | contract tests; rehearsal (hosted only) |

### Draft correction comment for #921

*Draft, not posted. Posting needs separate owner authorization (criterion 41).*

> **Corrections after Gate 0 (2026-12-15)**
>
> Gate 0 for this issue is approved. The planning record is `docs/contrast-ci/PLANNING.md`. These points correct or tighten the issue text:
>
> 1. The 20 incoming and 29 candidate cases come from the contrast probe in the workflow's own checkout, not from the two commits.
> 2. `comparison.json` keeps only `stock` cases, so it shows 26 keys. The three `legacy` candidate cases are only in `candidate/report.json`. Counts are checked from each side's `report.json`, and `comparison.json` is checked for agreement.
> 3. The Playwright version used is the one in the workflow checkout's lockfile, not the candidate's.
> 4. "The job completes for the two commits above, which supplies the evidence" is replaced by this rule. A green run supplies #918's evidence as a pass. A complete, valid run whose only failure is a genuine candidate contrast regression may count toward this issue's infrastructure goal, but the workflow stays red, #918 is not recorded as passing, and the regression is tracked separately. A historical-control failure keeps the run red and starts a recorded investigation. Closing this issue needs the owner's explicit approval.
> 5. The tool records the Chromium version but does not enforce it. The CI check will verify and record the launched executable's path, SHA-256, version and revision.
> 6. The first run will also be the comparison's first on a hosted runner and in Chromium 160. One historical control measured 4.4929 against a must-stay-below line of 4.5 in installed Chrome 159. A historical-control failure with no candidate regression is a realistic first result.
> 7. `k62-diagnostic.cjs` asserts Playwright 1.61.0 and Chromium 149, so it cannot run on today's lockfile anywhere. Smart App Control is not why it has no run.
> 8. Both sides contain controls: 11 incoming cases must stay below 4.5:1, 9 must reach it, 3 candidate `legacy` cases must stay below it, and 6 candidate cases carry an embedded legacy control.
> 9. The historical comparison runs without `--assert-incoming`. That flag would judge 11 incoming controls as "must reach", which is expected to fail.

### Points for the owner at Gate 1

1. **Criterion 21, "one artifact".** The two-job design uploads two artifacts: `contrast-evidence` (job 1) and `contrast-verdict` (job 2). Proposal: amend criterion 21 to "two artifacts, evidence and verdict, both kept 90 days".
2. **Trust limit.** The verdict is independent, but the evidence is produced where candidate code ran and could be forged by a hostile candidate. The plan limits candidates to commits on this repository's branches and tags. Accept this boundary, or ask for more.
3. **An extra browser launch.** Job 1 launches pinned Chromium once on the hosted runner before the comparison, to learn its real path. This happens on the runner only, never locally.
4. **Tracking a candidate regression** (criterion 33) needs an issue to be opened. That is a separately authorized step each time.
5. **Hosted-only proof.** Criteria 32, 42 and 43, and parts of 9, 21–23 and 45, can be proved only by the rehearsal or the runs from `main`. The rehearsal is the first point where the `DEBUG=pw:browser` timing effect and the runner's browser hash become known.
6. **Rerunning only the verdict job.** If job 1 finished and the verdict runner was lost, rerunning job 2 alone re-reads the same evidence and measures nothing again. The plan treats that as allowed on the owner's word. It is not a rerun under the Q1 rule. Confirm or refuse.

---

## Agent provenance

Compact record, per `.claude/commands/council-plan.md`. It replaces the template's longer block.

- **Date:** 2026-12-15.
- **Lead:** the primary session, on `claude-fable-5-2`. The `manager` agent was not used.
- **Roles that ran, with model (read from their transcripts):**

| Role | Agent ID | Model | Notes |
|---|---|---|---|
| `product-manager` | `a986cd6ce5833603a` | `claude-opus-5-5` | Wrote Section 0, Plan v1, the response matrix and Plan v2 |
| `architecture-reviewer` | `a1b18b3962bd251fa` | `claude-opus-5-5` | Round 1; resumed for round 2 because its inputs had changed |
| `test-strategist` | `a60207496a8653919` | `claude-opus-5-5` | Round 1; resumed for round 2 (T1, T2 had blocked) |
| `product-risk-reviewer` | `a3bc90fdfff22655e` | `claude-opus-5-5` | Round 1; resumed for round 2 (P1 had blocked) |

- **Resumed or fresh:** resumed. The same `product-manager` wrote Section 0, Plan v1, the matrix and Plan v2, and made the final edits. All three reviewers were resumed under their round-1 IDs for round 2.
- **Round 2:** complete, 2026-12-15. All three approved Plan v2, and none of their findings blocks. The final edits after round 2 were checked by the lead, not re-read by the council (see *Sign-off*).
- **Gate 1 amendments (2026-12-15):** the owner's amendments OA1 and OA2 were written into the response matrix and Plan v2 by a **fresh** `product-manager` (agent ID `not recorded`; model `claude-opus-5-5`), because `a986cd6ce5833603a` could not be resumed. It worked from the lead's evidence file, `artifacts/issue-921/GATE1_AMENDMENTS_EVIDENCE.md`, and the lead's later Git facts. The same fresh `product-manager` then recorded the owner's final Gate 1 decisions F1–F3 and the sign-off. No reviewer re-read the amendments; the owner waived a further council review (F3).
- **Gate 2 corrections (2026-12-16):** the same fresh `product-manager` recorded the owner's Gate 2 classification corrections, after reading the implemented workflow and verifier directly. No council round (owner).
- **Gate 2 decision (2026-12-16):** a fresh `product-manager` (agent ID `not recorded`; model `claude-opus-5-5`) recorded the owner's Gate 2 approval and its three exceptions. No council round.

---

## Reviewer findings

*Round 1. Each output is verbatim from `artifacts/issue-921/council/`. Only heading levels were lowered so the document outline stays readable.*

### architecture-reviewer (agent `a1b18b3962bd251fa`)

**Verdict: Needs revision, with no blocking issues.** The two-job design meets criterion 45. Its registration plan and evidence claims match the source. Four non-blocking corrections are needed. The most important is A1: the trust boundary text that criterion 37 would publish claims candidate code cannot reach a cache, and that is wrong.

#### Findings

**A1. Non-blocking, but fix it before the text becomes documentation.** Plan v1, *Trust design*, PLANNING.md:756 ("It cannot reach a cache (none is used)"), :761, :773; risk row :386.
- **Problem:** "After step 10, job 1 runs no script from the checkout" (:710) is true, but job 1 still runs JavaScript action code after the candidate. That covers step 12 (`actions/upload-artifact`) and the post-job steps of `actions/checkout`, `setup-python` and `setup-node`. The runner loads that code from its on-disk actions folder, which candidate code can rewrite with the same user rights; on hosted Windows runners that user is an administrator. Those actions receive the run's runtime token, which can write Actions cache entries in the dispatching ref's cache scope and upload artifacts into the same run. This is from general knowledge of Actions and was not tested here, as with E17.
- **Concrete failure:**
  - The acceptance run is dispatched from `main` (criterion 38), so it writes into `main`'s cache scope. `ci.yml` and `frame-check.yml:67,73` restore `cache: 'pip'`/`'npm'` there.
  - A candidate could also upload a fake `contrast-verdict` artifact before job 2 does. Job 2's own upload would then fail, so the run stays red, but the fake artifact remains.
  - The text published for criterion 37 would state a boundary that does not hold, and criterion 4 (no cache) would not deliver the protection F17 gives as its reason.
- **Fix:** In *Trust design* and the boundary text, say that candidate code can reach the run's runtime token, and through it the dispatching ref's Actions cache and this run's artifacts. Name job 2's conclusion and job summary as the authoritative verdict, not any artifact found by name. Keep Q4 reachability as the control, and fix the risk row to match.

**A2. Non-blocking.** Plan v1 *Artifacts* :887 (`e2e/CLAUDE.md`, one row in the CI inclusion table); *Sequence* step 2 :894.
- **Problem:** `e2e/CLAUDE.md` is a never-claimed shared path (`docs/ai_workflow/WORKSTREAM_OWNERSHIP.md:31`). #902 already has an owner-approved finding, F9, to move the dated history out of that same CI inclusion contract section: `docs/astra-fable-workflow/PLANNING.md:1382` and `:1460`, delivered by P8(b) at `:808-811`. The plan lists the edit but does not declare it as a shared-path edit, and criterion 35 only waits for the checkout to be released.
- **Concrete failure:** A conflict in the same table, or P8(b)'s history move dropping or rewording the new row.
- **Fix:** Declare the shared-path edit. In *Sequence* step 2, check the state of #902 P8(b) and rebase on it. Keep the `e2e/CLAUDE.md` row to a single line that points to `docs/E2E_TESTING.md`.

**A3. Non-blocking.** Plan v1 *Failure handling* :852-866 and *Points for the owner* 5 :1045; `e2e/scripts/contrast/run-contrast.py:90-96`; `scripts/preflight-worktree-environment.ps1:94-117`.
- **Problem:** The per-phase `pwsh` preflight has never run on a hosted runner. Only `run-contrast.py`, `collect_k62.py`, `motion/launch.py` and `run-matrix.py` call it, and no workflow runs those. It reads the User and Machine registry scopes and rejects reparse points in paths. On a refusal, `check_output` raises before `preflight.json` is written. The only record left is `comparison.json`'s `outcomes` string, "Command '[...]' returned non-zero exit status 1.", and the JSON listing the reasons is lost.
- **Concrete failure:** On a hosted runner where the preflight refuses, both phases produce no report. The verdict can only say "nonzero exit with no case failure, cause not established". The rehearsal cannot tell a runner-environment refusal from a tool fault.
- **Fix:** Add a `preflight-refused` row, recognised from the `outcomes` string and classed as an infrastructure failure. List the preflight under hosted-only proof. Optionally, add a job-1 step before the candidate runs that runs the same preflight against the output root and saves its JSON as evidence.

**A4. Non-blocking.** Plan v1 *Workflow shape*, upload path note :709 ("finds every file by name, never by a fixed artifact layout"); *Verifier checks* :794-801.
- **Problem:** Each side has 20 or 29 files that are all named `case.json`, and `report.json`, `source.json` and `browser.log` each appear once per phase. "By name" is not enough. The verifier needs an anchor: exactly one `comparison-*` folder, then `<phase>/<key>/case.json` relative to it. The plan does not say what happens when there are zero or more than one.
- **Concrete failure:** With `comparison.json` absent, which is the crash or timeout case the plan targets, the lookup has no defined root. Evidence with two roots would be read in whatever order the files are found.
- **Fix:** State the anchoring rule. Treat more than one `comparison-*` root, or a phase file outside `<root>/<phase>/`, as malformed evidence, and add one fixture for each.

#### Checked and found sound
- **Charter items 1–7 and 9 do not apply.** No `routes/`, `utils/`, `app.py`, blueprint, table, DB access, JSON route or `utils/__init__.py` change. The CI helpers rightly avoid `get_logger()`, which would create `logs/` on its first call.
- **Registration:** `ALL_WORKFLOWS` is a literal, and the on-disk census reds a new workflow file that is not registered (`tests/test_release_workflow_contracts.py:45` and `:419-440`). The parser census is at `:443-468`. The Python and Node version lists are at `test_python_version_contract.py:59-69` and `test_node_version_contract.py:14-19`. `test_ci_expansion_contracts.py` imports `ALL_WORKFLOWS` (`:52-53`), so its credential, interpolation, lint-suppression and dependency-review contracts (`:777`, `:786`, `:837`, `:1033`) cover the new file automatically.
- **DD3 pins:** `download-artifact@9000827c…` appears only at `ci.yml:1280`, and the reviewed-pins test compares against `deep-gate.yml` only (`:1789-1801`). Both claims are accurate.
- **Rehearsal:** `ci.yml` pushes trigger only on `main` and `develop` (`ci.yml:4-7`), so a push to a throwaway branch does not start CI. `release_gate.py:359-361` treats check runs it does not expect as informational, so a red dispatch on `main` HEAD does not block a release.
- **Probe facts:** `plannedCases()` gives 20 and 29 cases, with 11 `old` and 9 `readable` on the incoming side and no `record` criterion reachable (`contrast-probe.cjs:792-834`). The launch happens before the `try`, and `report.json` is written in `finally` (`:942-952`). The three messages the verifier matches are at `:264`, `:265` and `:555`. The `tools` and lockfile hashes in `source.json` come from the workflow's own checkout (`run-contrast.py:98-107`). There is no root `.gitattributes`, so the DD2 CRLF reasoning holds.
- **No `build:css` step:** leaving it out, unlike `frame-check.yml:83-84`, is correct. The tool serves `static/` from `git archive` of each commit (`run-contrast.py:25-26` and `:81`), not from the workflow checkout.

#### Could not check
- Whether a rerun of job 2 alone (owner point 6) still gets job 1's outputs and the `contrast-evidence` artifact from the earlier attempt. Platform behaviour; only a hosted run can show it.
- Whether `if: always()` steps still run after a job-level timeout, and whether job outputs are populated when job 1 is cancelled. The plan already hedges both.
- The runtime-token and cache-write reach in A1 is from general knowledge of Actions, not tested.
- Whether #902 P8(b) has already been opened or merged. I did not run git or read GitHub.

**Needs revision.**

### test-strategist (agent `a60207496a8653919`)

#### Overall verdict

**Approve with changes. Two findings block (T1, T2); the rest do not.** By the change-type table, the gate is the CI-workflows row's **full pytest**. It is not `/verify-suite`. The plan's test design is mostly sound and traces to criteria 1–45. Two problems need fixing first:
- **T1:** the plan's finishing gate would launch the pinned Chromium that Windows blocks on this PC.
- **T2:** the verifier tests would check hand-written evidence that does not match what the probe actually writes.

#### Required gates

- **pytest:** the union is `tests/test_contrast_ci_check_candidate.py`, `tests/test_contrast_ci_verify.py`, `tests/test_contrast_ci_expected_cases.py`, `tests/test_contrast_ci_browser_identity.py`, `tests/test_release_workflow_contracts.py`, `tests/test_node_version_contract.py` and `tests/test_python_version_contract.py`, plus the T4 file. Then **full `pytest`**, which the CI-workflows row requires (QUALITY_GATE.md:109).
- **e2e:** none. No spec changes and no feature-map entry matches. Changing `e2e/CLAUDE.md` falls under the E2E row ("run the spec", and there is no spec) and the AI-workflow row (self-review or `code-reviewer`).
- **Required checks the table does not route to** (QUALITY_GATE.md:123–127, plus `ci.yml`):
  - `Test Inventory Drift`: regenerate the inventory.
  - `Type Check`: run the pyright baseline diff. `tsc` is not affected, because `tsconfig.json:13` covers `e2e/**/*.ts` only.
  - **`Code Linting`**: this is the flake8 blocking set, required (`release_gate.py:43`). The plan leaves it out (T3).
  - `JS Unit (Vitest)`: not affected. `vitest.config.js:23` covers `static/js/**` only.
- **Workflow Lint:** not a required check, but criterion 2 needs it green on the PR.
- **Reviewers:**
  - Diff time: `code-reviewer` and `architecture-reviewer`, because jobs are added. The scripts row adds `code-reviewer`. `unslop-reviewer` runs on the final head.
  - Plan stage: the three council reviewers.
  - Owner gates: the [A] authorizations in Sequence and criteria 33–41 stay as written.

#### Findings

**T1 — blocking. The finishing gate cannot run under the owner's no-local-pinned-browser rule.**
- **Where:** Plan v1 "Expected gates" (PLANNING.md:969) and Section 0 (PLANNING.md:406) say "`/verify-and-polish` at the end. Its browser phase, if run, uses installed Chrome only."
- **What goes wrong:**
  - `/verify-and-polish` runs `/verify-suite` (`.claude/commands/verify-and-polish.md:10`). Its E2E step runs `npm run test:e2e`, which runs the visual-seed specs after the functional ones (`.claude/skills/verify-suite/SKILL.md:9`).
  - Those visual-seed specs always use pinned Chromium. `HT_PW_CHANNEL` has no effect on them (`docs/E2E_TESTING.md:41–42, 50–52`).
  - So following the plan as written either launches the browser Smart App Control blocks, breaking the owner's Gate 0 boundary, or ends with a "passed" gate whose visual phase never ran. That contradicts E2E_TESTING.md:109–112.
  - No row that matches this change requires any E2E run.
- **Change:**
  - In Plan v2, name the finishing gate as full pytest, plus `code-reviewer`, `architecture-reviewer` and `unslop-reviewer` on the final head.
  - If the owner still wants `/verify-and-polish`, run only the functional-seed group in installed Chrome, record the visual-seed group as "not run (pinned Chromium; not routed)", and never call the gate passed.
  - Both skill files carry uncommitted #902 edits. Re-read them once that session releases the checkout.

**T2 — blocking. The verifier fixtures are hand-written, not taken from real probe output.**
- **Where:** Plan "Classification rules" (PLANNING.md:812–819, "error's first line matches… anchored to the probe's exact message text") and the Tests row at PLANNING.md:958.
- **What the probe actually writes:**
  - The `error` field is `error.stack` (probe:898). Its first line is `AssertionError [ERR_ASSERTION]: Reversible legacy selected digits expected below 4.5:1 but measured 4.6`, not the bare message.
  - The per-case entries in `report.json` hold only `{key, status, contrast, error}` (probe:907). `variant`, `criteria` (plural, probe:850), `phase`, `legacy.minimum` and an absolute Windows `output` path are only in `case.json`.
  - The `source.json` field names come from `run-contrast.py:100–109`.
  - The `tools` hashes were taken from CRLF files on Windows. There is no root `.gitattributes`, and CI's pytest runs on Ubuntu (`ci.yml:1042`).
- **Concrete failures:**
  - A regex anchored at the start of the line, tested only against hand-written bare messages, passes its tests. On the hosted run, a real historical-control miss then falls through to "execution failure, cause not established". Under the Q1/criterion 33 rule that class means "not a valid run", so the Q7 investigation never starts. That is a wrong result in exactly the case the owner flagged as realistic (the 4.4929 control).
  - A field-name slip such as `criterion` vs `criteria` makes the acceptance run red as "malformed evidence", which wastes an authorized dispatch. Or a `.get()` default makes a check pass vacuously.
  - A hash test that reads the live checkout passes on the owner's Windows PC but fails on Ubuntu CI.
- **Change:**
  1. Build the message fixtures by running the probe's own `expectContrast` (probe:262–267) and the line-555 assertion under Node with a stubbed reading. Feed the real `error.stack` to the classifier, the same way E15 evaluates `plannedCases()`.
  2. Build the green fixture from the retained run's real `report.json`, `case.json`, `source.json` and `comparison.json`, without PNGs, committed under `tests/fixtures/contrast_ci/`. Both `report.json` files exist under `artifacts/issue-888-impl/.../comparison-jgtfsn0o/`. Build the red fixtures by changing copies of it.
  3. Pass the verifier the clean-checkout root (and lockfile) as parameters, so the hash tests build CRLF and LF files in `tmp_path` and do not depend on the OS.

**T3 — non-blocking. The gate list misses one required check and miscounts the test files.**
- `Code Linting` (`ci.yml:89–121`, flake8 `F401/F811/E9…` repo-wide) is required (`release_gate.py:43`) and will cover every new `.py` file. Add it to the "other" gates.
- "The five new or modified contract files… the four new test files" (PLANNING.md:963) is three modified files plus four (five with T4) new ones. Correct the count so the targeted run can be checked against it.

**T4 — non-blocking. `record_environment.py` has no test.**
- The Artifacts table (PLANNING.md:876) lists no test for it. The traceability row for criterion 23 says "verifier fixture; acceptance run", but the verifier only checks that the record exists.
- **What goes wrong:** if a field is missing, for example `ImageVersion` is unset or the Python version is not read, a green run passes without the environment record that criterion 23 requires.
- **Change:** add `tests/test_contrast_ci_record_environment.py`. Run it with a controlled environment and assert every field from criterion 23. Make the verifier check each field, and add a fixture with one field missing that must come out as missing evidence.

**T5 — non-blocking. The browser-identity parsing tests need real launch-line shapes.**
- **The real format:** the only recorded `<launching>` line has a timestamp prefix and an unquoted path containing spaces (`launchlog.txt:1`, `C:\Program Files\Google\Chrome\...\chrome.exe --disable-field-trial-config ...`).
- **What goes wrong:** a parser that splits on spaces passes a hand-written fixture but cannot read such a path. That matters on any machine whose Playwright cache path has a space.
- **Change:**
  - Fixtures must include a spaced path, a hosted-style `ms-playwright\chromium_headless_shell-1259\...` path, and the timestamp prefix.
  - Parse the path up to the first ` --` argument.
  - Run the `browsers.json` selection test against the installed `node_modules/playwright-core/browsers.json` as well as a fixture. Then a Playwright upgrade (#603) that renames the entry fails pytest rather than the first hosted run.

**T6 — non-blocking. The expected-case binding copies the case-key format.**
- **The copy:** case keys are built in `scenario()` (probe:847), not in `plannedCases()`. The feasibility harness copies that expression (`planned.cjs:15–16`). If line 847 changes, `expected.json` and the copy still agree while the real keys differ, and the first hosted run fails on "unknown/missing keys".
- **Change:** pin the exact text of line 847 in `test_contrast_ci_expected_cases.py`, or evaluate it from the probe source.
- **Also:** do not use `skipif(node is None)` (as in `test_css_audit_digest_normalization_contracts.py:34`). Call `node` directly, as `test_css_motion_redesign_contracts.py:16` does. Otherwise the only proof of criteria 15 and 44 could skip silently.

**T7 — non-blocking. The test does not pin the reading attribution for criterion 18.**
- The `misses[].reading` field (PLANNING.md:834) depends on six name prefixes plus one message:
  - `Unselected digits`, `Ordinary unselected text` → unselected;
  - `Restored selected digits`, `Restored document selection` → restored;
  - `Reversible legacy selected digits`, `Reversible legacy document selection`, and `Legacy warning should paint…` → embedded legacy.
- These are at probe lines 284, 307, 310, 432, 452, 454 and 555. The planned test pins only the three message suffixes (PLANNING.md:956).
- **Change:** pin the full set of `expectContrast(` call sites, with their name and criterion, and the line-555 assertion. A new or renamed contrast reading then fails pytest instead of being silently attributed to the wrong reading.

**T8 — non-blocking. The candidate-check tests need Git isolation and a realistic ref layout.**
- **Where:** `check_candidate.py` (PLANNING.md:777–785).
- **What goes wrong:**
  - The script runs Git in its working directory. A pytest run with `GIT_DIR` or `GIT_INDEX_FILE` exported has already leaked a fixture commit onto a real branch (the leaked "assets" commit noted in project memory).
  - Check 5 depends on `refs/remotes/origin/*` existing. A plain `git init` repository has none, so the positive case could pass for the wrong reason.
- **Change:**
  - The script takes an explicit `--repo`.
  - The tests strip `GIT_*` from the environment, set `GIT_CEILING_DIRECTORIES`, and use `-c user.name/-c user.email`, following `test_css_theme_dark_p3_audit_contracts.py:648–664`.
  - Clone a temporary bare "origin" so the layout matches `actions/checkout`.
  - Add a case where the commit is reachable only from a local `refs/heads` branch, and decide whether that is allowed.

**T9 — non-blocking. The `acceptance_eligible` rule is not defined well enough to test.**
- "workflow_dispatch on `refs/heads/main` with a green or fully measured run" (PLANNING.md:850) leaves "fully measured" open. As written, it could mark a run with evidence- or infrastructure-class failures as eligible, which contradicts criterion 33 and Q1 C.
- **Change:** define it as `event == workflow_dispatch` and `ref == refs/heads/main`, with no infrastructure class and no evidence class. Add fixtures for a push event on `main`, a dispatch on `main` with an infrastructure class, and a dispatch on `main` with only a candidate regression (eligible).

**T10 — non-blocking. Criterion 22 is proved only by looking at the artifact once.**
- The upload exclusions (PLANNING.md:700–708) are proved by a text contract plus "artifact listing on the rehearsal (hosted only)" (PLANNING.md:996).
- **Change:** have the verifier assert that the downloaded evidence holds no `*.db`, `source.zip`, `source/` or `runtime/`, and add a fixture that contains one. That checks criterion 22 on every run.

**T11 — non-blocking. The inline `pwsh` steps are only checked as text.**
- **Where:** step 11 (PLANNING.md:696) hashes step 8's output path and writes the end time. After a refusal (step 3), that path is empty.
- **What goes wrong:** if `Get-FileHash ''` throws before `rehash.json` is written, the timeout-or-crash decision (PLANNING.md:821) loses its end time.
- **Change:** add a pytest that takes step 11's `run:` text out of the workflow and runs it under `pwsh` with a temporary environment, once with an empty path and once with a real file. The repository already runs `pwsh` in tests. Also add fixtures for elapsed times just under and at the 30-minute boundary.

**T12 — non-blocking; owner choice. The timeout path is never run on a hosted runner.**
- Criterion 43 is proved for timeouts by fixtures only ("not planned to be forced", PLANNING.md:1017).
- **Why it matters:** the timeout is the path most likely to break the upload on Windows. Leftover `node`/Chrome processes may still hold files open.
- **Option:** a second rehearsal variant with `timeout-minutes: 1` on the tool step, as a separately authorized [A] item. Alternatively, record criterion 43's timeout clause as unproven on a hosted runner.

#### Existing coverage

- `e2e/scripts/contrast/{run-contrast.py, contrast-probe.cjs, contrast-paint.cjs}` (unchanged): **no pytest or spec references any of them today**. A search of `tests/` for `contrast-probe|run-contrast` returned nothing. The new expected-cases test becomes their first binding.
- `.github/workflows/contrast-check.yml` (new):
  - `test_release_workflow_contracts.py::test_the_workflow_directory_holds_exactly_the_files_this_file_reads` (:419–440) fails until the file is added to `ALL_WORKFLOWS` (:45).
  - The parser checks at :443 and :471 cover it once registered.
  - The read-only-token test (:1324), the pin-reuse test (:1789) and the no-expressions-in-shell test (:1804) use explicit `parametrize` lists. Add the new file to them, or duplicate them as the plan proposes.
  - The pin claim is confirmed. `download-artifact` appears only at `ci.yml:1280`, and `deep-gate.yml` pins only checkout, setup-python, setup-node and upload-artifact.
- `test_node_version_contract.py:13–27` and `test_python_version_contract.py:59–77` list workflows by name. The Node test requires the count of `node-version: '24'` to equal the number of `setup-node` uses. Job 2 has no Node setup, so that holds.
- `scripts/contrast_ci/*` (new): none. A search for the directory name `contrast_ci` will find only the new tests, so the scripts-row union is non-empty after implementation.
- `docs/E2E_TESTING.md` and `e2e/CLAUDE.md`: no test parses either file. A search of `tests/` for both names found nothing.

#### Conftest / fixture work

- None. No blueprint or table is added, so neither `EXPECTED_BLUEPRINTS` nor `clean_db` changes.
- Avoid importing a bare `verify` module through `sys.path` insertion: the name is generic and the module cache is shared across the pytest process. Load it by package or by file path.

#### Known-red awareness

- QUALITY_GATE "Known exceptions": `e2e/program-backup.spec.ts` matters only if the functional E2E group is run under T1's fallback.
- Not canonical, from project memory: full local `pytest -n 8` has turned three Volume fixture cases red through an `app.log` rotation race. They pass alone. If they appear in the full gate, record them as such; do not count them as caused by this change.

#### Checked and found sound

- **F1, F6, F23 against `run-contrast.py`:**
  - The incoming commit (`HOME_SQUASH`) is fixed at :22 and :213, and the candidate checks are at :47–50 and :219–222.
  - `comparison.json` holds only stock cases (:175) and is written outside the `try` (:239).
  - `runner_env` copies the environment (:66), so `DEBUG` reaches the probe.
  - The `tools` hashes are at :106–107.
- **The probe:**
  - Case keys and criteria come from the phase (:792–834).
  - Every throw becomes `incomplete` (:897–901).
  - `report.json` is written in `finally` (:949–952).
  - An empty case list exits 0 (:953).
  - The three message texts exist (:264, :265, :555).
  - The journeys are declared as `async function <name>` (:321–777), so the stub harness's `.name` matches.
- `pytest-core` installs Node 24 and runs `npm ci` (`ci.yml:1067–1080`), so Node-backed tests run in CI.
- There is no root `.gitattributes`.
- The retained installed-Chrome `report.json` files exist for use as fixtures.

#### Not checked

- Whether `fe6e35de` application code reads `DEBUG`. E14 searched the current tree only, and I had no Git access.
- Whether job outputs and the artifact survive a job-1 timeout, and whether a re-run of job 2 alone can download attempt 1's artifact. Both can only be proved on a hosted runner.
- How actionlint and zizmor treat `steps.<id>.outcome` in job outputs.
- Whether redirecting native stderr in hosted `pwsh` changes step 10's exit status.

### product-risk-reviewer (agent `a3bc90fdfff22655e`)

**Verdict: Needs revision.** P1 blocks because it would put a wrong label in the record. P2 to P6 do not block. Nothing breaks a calculation contract or a non-goal.

**P1 — The verdict's "acceptance evidence" flag goes beyond criterion 38 and can contradict the owner's Q1 decision. Blocking.**
- **Where:** Plan v1, *Verifier → Outputs*: "`acceptance_eligible` is true only for `workflow_dispatch` on `refs/heads/main` with a green or fully measured run". The job summary prints "Acceptance evidence: yes/no".
- **Failure:** "Fully measured" is not defined. Under that wording, a dispatch from `main` that measures all 49 cases but has a historical-control failure gets "Acceptance evidence: yes". Q1-C says that run does not meet #921's box and must go to Q7. Criterion 38 only makes main-dispatch a necessary condition; it does not add a "measured" test. The draft #921 comment, item 4, also says "A green run supplies #918's evidence", without "acceptance run from `main`".
- **Fix:** Make the flag about where the run came from only, and rename it (for example `provenance: main-dispatch`). Add a separate rule-based field that applies the Q1 decision:
  - green → "#918: pass";
  - only candidate contrast regression, every case finished → "red; #918 not passing; may count toward #921 with owner approval; track the regression";
  - any historical-control failure → "#921 not met; Q7";
  - only infrastructure or evidence failures → "not a valid run".
- Add one fixture for each of these four outcomes, and change the comment's item 4 to say "a green acceptance run from `main`".

**P2 — Message matching must cope with `error.stack`, and it must also tell which reading failed. Non-blocking.**
- **Where:** classification table ("error's first line matches …"; "anchored to the probe's exact message text") and the expected-cases test ("three message texts").
- **Source:**
  - The probe saves `evidence.error = error.stack` (`contrast-probe.cjs:898`), so the first line starts with `AssertionError [ERR_ASSERTION]: `.
  - The messages begin with a name (`:264-265`): "Unselected digits", "Ordinary unselected text", "Restored selected digits", "Restored document selection", "Reversible legacy …" (`:284, 307, 310, 432, 452, 454`).
  - `:555` reads "Legacy warning should paint below 4.5:1".
- **Failure:**
  - If the match is anchored to the start of the line, every contrast miss inside a journey becomes "execution failure". Under Q1-C that is "not a valid run", so it could be rerun, which skips Q7's "recorded, not rerun".
  - Fixtures typed by hand with the bare message would still pass.
  - Without the name prefix, criterion 18's `reading` (case / embedded-legacy / unselected / restored) cannot be derived reliably.
- **Fix:** Build the fixtures' errors from a real Node `assert.ok(false, msg)` stack. Match the text after the AssertionError prefix. Pin the name-to-reading mapping in the contract test as well as the three suffixes.

**P3 — A miss on an embedded control leaves that candidate case unfinished. The plan's framing hides this. Non-blocking.**
- **Where:** classification table, state row "embedded control throws", and Q7 D2 (criterion 40).
- **Source:** `contrast-probe.cjs:307-312, 452-455, 555-558`. The throw comes before the restored check, the native-selection proof and the end-of-case checks at `:882-896`.
- **Failure:** In each of the six cases, the candidate's restored reading and later checks never run. If the owner later considers D2 ("accept the candidate side"), a record could claim 29/29 candidate cases when up to six never finished. Criterion 17's "candidate side passed every case" cannot hold either.
- **Fix:** When an embedded control misses, the verifier marks that case's remaining candidate readings "not taken". The summary must never count the case toward a candidate-side pass. The D2 option text should say that D2 covers at most 23 finished candidate cases plus partial readings.

**P4 — A rehearsal red followed by a green acceptance run could pass #918 with an unexplained red on the same inputs. Non-blocking.**
- **Where:** Sequence steps 5, 9 and 10.
- **Failure:** The rehearsal measures the same commits in the same pinned browser. If it shows a historical-control or candidate miss and the `main` run then comes out green, recording only the acceptance run amounts to reaching green by rerunning, which Q1 and Q7 step 1 rule out.
- **Fix:** Step 10 records the rehearsal's misses and readings next to the acceptance result. Any disagreement on the same reading is reported as a nondeterminism finding, and #918 is not recorded as passing until the owner decides.

**P5 — The plan does not turn "preserve the installed-Chrome evidence" into an actual step. Non-blocking.**
- **Where:** criterion 40, Q7 step 2, and the Sequence (no step covers it).
- **Source:** `artifacts/issue-888-impl/.../comparison-jgtfsn0o/comparison.json` exists today. The only record of the hold is in this untracked PLANNING.md. `docs/MASTER_HANDOVER.md` does not mention it, and artifact cleanups are recurring.
- **Failure:** Someone retires the #888 copy, and Q7's only baseline disappears. Separately, `docs/E2E_TESTING.md` (a public, tracked file) would point maintainers to a gitignored path that exists only on the owner's PC.
- **Fix:** Add a sequence step that confirms the folder exists and records the hold wherever artifact cleanups check first. The ledger and index were not opened in this review; the memory notes say "read BOTH November ledgers + INDEX.md before any new list". The docs should describe the baseline as "the owner's retained installed-Chrome run, location recorded in #921", not give the scratch path.

**P6 — The plan ignores the per-phase error text in `comparison.json`. Non-blocking.**
- **Source:**
  - `run-contrast.py:162` caps each phase at 1200 s.
  - `:236-237` catches `TimeoutExpired` and launch or setup errors and stores the message as `outcomes[phase]`.
  - `comparison.json` is still written (`:239`).
- **Failure:** In the *Failure handling* table, "tool step timeout" only covers the 30-minute step. When one phase times out internally, the summary shows a missing report but may not name the real cause, even though `comparison.json` records it. Owner addition 2 requires each cause to be named.
- **Fix:** When an outcome is a string, the verifier names it as an infrastructure or execution failure (for example `phase-error`) and quotes the text. Add one fixture for it.

**Checked and found sound**
- **Calculation surface:** none. No file under `utils/` or `routes/` and no training calculation is touched. The three contrast files, the 4.5:1 threshold and the criteria are protected (criterion 25 and the `source.json` tool-hash check, `run-contrast.py:106-107`).
- **Local-first and privacy:**
  - The seed is the committed `e2e/fixtures/database.visual.seed.db`, wiped of user state by the seeder (`run-contrast.py:23, 113-115`).
  - `runtime/`, `.db` files, `source/` and `source.zip` are left out of the upload, so no user data reaches the public repository's artifacts. This matches the upload-privacy rule in `e2e/CLAUDE.md`.
  - The plan adds no telemetry, no accounts and no remote database.
- **No impact** on the seven core workflows, the backup contract or the database schema. No parked work is resumed: fatigue and #902 are untouched.
- **Case classification:**
  - `plannedCases()` (`contrast-probe.cjs:792-834`) gives 20 incoming cases (11 `old`, 9 `readable`) and 29 candidate cases. No case uses `record`.
  - The six embedded controls are exactly the dark candidate Profile drafts (4), document selection and the warning toast (`:301, 450, 715`).
  - Candidate `legacy` cases contain no contrast assertion inside the journey, so the "weakest color pair, candidate side → regression" rule cannot mislabel one.
- **Owner decisions recorded:** Q2, Q4 and Q7 (with the 149 diagnostic needing authorization, and no claim that Chromium 160 is the cause), plus criteria 33–45. The trust-boundary text matches E16.
- **Terminology:** no app vocabulary (RIR, RPE, Effective sets and so on) appears in the copy. The four failure-class names follow owner addition 2.

**Could not check**
- The text of issues #921 and #918 (I cannot read GitHub; the plan relies on E12).
- Anything about the hosted runner: browser hash, effect of `DEBUG` on timing, whether `steps.<id>.outcome` is accepted in job outputs, and whether rerunning only job 2 can download the previous attempt's artifact. These belong to the architecture and code reviewers.
- Whether the retained installed-Chrome run contains any `incomplete` errors that could serve as real fixtures.

Files referenced:
- `d:\development\Hypertrophy-Toolbox-v3-main\docs\contrast-ci\PLANNING.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\contrast\contrast-probe.cjs`
- `d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\contrast\run-contrast.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\artifacts\issue-921\GATE1_FEASIBILITY.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\artifacts\issue-888-impl\artifacts\design-736\step5-review\contrast-preparation\comparison-jgtfsn0o\comparison.json`
- `d:\development\Hypertrophy-Toolbox-v3-main\e2e\CLAUDE.md`

---

## Response matrix

*Dispositions are the lead's proposals from `artifacts/issue-921/council/DISPOSITIONS.md`, for the owner to confirm at Gate 1. "Verified" means the lead or the `product-manager` re-read the source on 2026-12-15. L1–L6 are the lead's own findings; L4–L6 were added after Plan v2's first draft. Round 2 rows (A2-1, T2-1 to T2-5, P2-1 to P2-3, and the A4 cosmetic point) were accepted by the lead and applied after round 2. Owner decisions of 2026-12-15: points 1 and 3–7 accepted, each within its stated authorization boundary; point 2 superseded by OA1. OA1 and OA2 are the owner's Gate 1 amendments, written from the lead's evidence (`artifacts/issue-921/GATE1_AMENDMENTS_EVIDENCE.md`).*

| Finding | Reviewer | Disposition | Action in v2 (Plan v2 section) |
|---|---|---|---|
| A1 Trust text wrongly says candidate code cannot reach a cache; action code after the tool holds the runtime token | architecture-reviewer | accept | The trust text now says candidate code can reach the runtime token and, through it, the dispatching ref's Actions cache and this run's artifacts. The token behaviour is marked "general knowledge, not tested". Job 2's conclusion and job summary are named the authoritative verdict; no artifact found by name is trusted. Q4 reachability stays the control. The risk is now an owner point because acceptance runs from `main`. (*Trust design*; *Points for the owner*, 2) |
| A2 `e2e/CLAUDE.md` is a shared path that #902 P8(b) also edits | architecture-reviewer | accept | Declared as a shared-path edit. Sequence step 2 checks #902 P8(b)'s state and rebases on it. One row only, pointing to `docs/E2E_TESTING.md`. Lead verified #902 P8 is open. (*Artifacts*; *Sequence*, step 2) |
| A3 The tool's preflight refusal loses its reasons; preflight never run on a hosted runner | architecture-reviewer | accept, with a correction | **Correction, verified:** the preflight script does run on hosted `windows-2022` (`ci.yml` job `worktree-windows`, lines 983–1016). What has never run there is the contrast tool's call to it. A new job-1 step runs the same preflight before the tool, saves its JSON as `run-preflight.json`, and stops the run as `preflight-refused`. The verifier also recognises a preflight refusal in `outcomes`. (*Workflow shape*, step 10; *Verifier*; *Failure handling*) |
| A4 "Find by name" has no anchor for 49 `case.json` files | architecture-reviewer | accept | Anchor rule: exactly one `comparison-*` folder; phase files only at `<root>/<phase>/`, case files at `<root>/<phase>/<key>/case.json`. Zero roots is missing evidence; two or more, or a file outside, is malformed. One fixture each. (*Verifier*, "Locating evidence") |
| T1 `/verify-and-polish` would launch pinned Chromium locally | test-strategist | accept (blocking) | Verified. `/verify-and-polish` is removed as the finishing gate. The finishing gate is full pytest, the required checks, then `code-reviewer`, `architecture-reviewer` and `unslop-reviewer` on the final head. No local E2E run is required or planned. This replaces Section 0's "Finish" line and Plan v1's gate line. (*Expected gates*) |
| T2 Verifier fixtures are hand-written, not real probe output | test-strategist | accept, fixture trimmed (blocking) | Verified: the first line of a real error is `AssertionError [ERR_ASSERTION]: …`. Error fixtures are produced by the probe's own `expectContrast` and line-555 assertion under Node. The green fixture is a trimmed copy of the retained run's real JSON (keys, statuses, criteria, minimums, errors and field names kept; paint samples, POST bodies and absolute paths removed). The raw files are 15 MB, which is why it is trimmed. The trim is described in the test file's docstring. The verifier takes the checkout root as a parameter; hash tests build CRLF and LF files themselves. (*Verifier*; *Tests*; *Artifacts*) |
| T3 `Code Linting` missing; test-file count wrong | test-strategist | accept | `Code Linting` added. Count corrected: three modified test files, six new test files, one Node helper. (*Expected gates*) |
| T4 `record_environment.py` untested | test-strategist | accept | New `tests/test_contrast_ci_record_environment.py`. The verifier checks every criterion-23 field; a fixture with one field missing gives missing evidence. (*Tests*; *Verifier*) |
| T5 Launch-line parsing needs real shapes | test-strategist | accept | Fixtures carry the timestamp prefix, a spaced path and a hosted-style path; the path is read up to the first ` --`. The registry selection also runs against the installed `browsers.json`. (*Browser identity*; *Tests*) |
| T6 Case-key expression copied, and Node tests could skip | test-strategist | accept | The key expression at probe line 847 is evaluated from the probe source. Node is called directly; no `skipif`. (*Tests*) |
| T7 Reading attribution not pinned | test-strategist | accept | Every `expectContrast(` call site is pinned with its name and criterion, plus the line-555 assertion. (*Verifier*; *Tests*) |
| T8 Candidate-check tests need Git isolation and a real ref layout | test-strategist | accept | `--repo` argument; tests strip `GIT_*`, set `GIT_CEILING_DIRECTORIES`, use `-c user.name/-c user.email`, and clone a temporary bare origin. A commit reachable only from a local `refs/heads` branch is refused, as criterion 36 names remote branches and tags only. (*Candidate check*; *Tests*) |
| T9 `acceptance_eligible` undefined | test-strategist | accept the gap; **reject the proposed definition** | Rejected part: "no infrastructure and no evidence class" would still mark a historical-control failure eligible, which conflicts with Q1 (P1). P1's split is used instead. T9's three fixtures are kept, with P1's expected values. (*Verifier*, "Outputs"; *Tests*) |
| T10 Exclusions proved only by one manual look | test-strategist | accept | The verifier checks the downloaded evidence for `*.db`, `source.zip`, `source/` and `runtime/`; one fixture. (*Verifier*; *Tests*) |
| T11 Inline `pwsh` steps only checked as text | test-strategist | accept, extended | Tests run the "Record run end" step's text under `pwsh` with an empty path and with a real file. They also run the tool step's text with a stand-in command that exits 3, proving the exit code survives the tee and that the five `GITHUB_*` variables are absent. Boundary fixtures sit at the recorded limit (as revised by L4). (*Tests*) |
| T12 The timeout path never runs on a hosted runner | test-strategist | owner decides; recommend yes | A second rehearsal variant with a 1-minute tool timeout, on the same throwaway branch, separately authorized. (*Sequence*, step 5; *Points for the owner*, 4) |
| P1 `acceptance_eligible` can contradict Q1 | product-risk-reviewer | accept (blocking) | Verified. Replaced by two fields: `provenance` (where the run came from) and `q1_outcome` (the Q1 rule applied). Any contrast miss in an invalid run is still reported and is not cleared by a rerun. Fixtures for each outcome. Comment item 4 now says "a green acceptance run from `main`". (*Verifier*, "Outputs"; *Draft correction comment*) |
| P2 Matching must handle `error.stack` and attribute the reading | product-risk-reviewer | accept | Same change as T2 and T7. (*Verifier*; *Tests*) |
| P3 An embedded-control miss leaves the candidate case unfinished | product-risk-reviewer | accept | Readings after a throw are recorded as "not taken". Such a case never counts toward a candidate-side pass. A candidate regression found through an `incomplete` case did not finish, so the run is not "every case finished"; what that means for #921 is an owner point. D2 covers at most 23 finished candidate cases plus partial readings. (*Verifier*; *Points for the owner*, 6) |
| P4 Rehearsal red then acceptance green | product-risk-reviewer | accept | Sequence step 10 records the rehearsal's readings beside the acceptance run. A disagreement on the same reading is a nondeterminism finding, and #918 is not recorded as passing until the owner decides. (*Sequence*, step 10; *State transitions*) |
| P5 Preserving the installed-Chrome run is not a step | product-risk-reviewer | accept, refined | Sequence step 2 confirms the folder exists and records the hold in `artifacts/INDEX.md` (lead checked: no hold recorded there today). Public docs say "the owner's retained installed-Chrome run", not the private path. **Refinement (product-manager):** the artifact ledgers are the owner's, so the INDEX.md entry is marked [A]. (*Sequence*, step 2; *Artifacts*) |
| P6 Per-phase error text in `comparison.json` ignored | product-risk-reviewer | accept in part | **Correction, verified:** the phase's 1200 s timeout is raised inside the child process (`run-contrast.py:117–120`, `:162`), so the parent records exit code `1`, not text; the traceback goes to that phase's `server.log`. Text appears only for setup failures (archive, preflight, seeder). So: a string outcome is `phase-setup-failed`, quoted; the internal timeout is detected from `TimeoutExpired` in `server.log` as `phase-timeout`. One fixture each. (*Verifier*; *Failure handling*) |
| L1 The comment points to an untracked file | lead | accept | The implementation PR commits this planning document. The comment links to it only once it is on `main`; until then it carries the text it needs. Results after merge go into the issue summary, not a follow-up commit. (*Sequence*, steps 6 and 10; *Draft correction comment*) |
| L2 No evidence exists when checkout or `setup-python` fails | lead | accept | The always-run inline step "Record run end" writes `run-end.json` (stage outcomes, image name and version, OS, commits, run ID and attempt, end time, re-hash) even when every earlier step failed. It replaces Plan v1's separate re-hash step. The evidence upload uses `if-no-files-found: error`. Its text is tested with every outcome empty. (*Workflow shape*, step 12; *Tests*) |
| L3 Keep it proportionate | lead | accept | Shared where possible: one inline step for run end and re-hash, which replaces Plan v1's separate re-hash step and its output; one Node helper for all probe-source evaluation; the reading map and message fixtures in the same test files. Stage outcomes stay as job outputs, with `run-end.json` as the fallback. (*Workflow shape*; *Artifacts*) |
| L4 The timeout rule uses a fixed 30 minutes. The 1-minute rehearsal would then label a real timeout `tool-crashed`, and the start time is written after the runner's clock starts | lead | accept | Step 11 writes its own `limit_minutes` into `tool-start.json`. A contract test binds that value to the step's `timeout-minutes`. The verifier calls it a timeout when the elapsed time is at least the limit minus 15 seconds; that margin covers `pwsh` start-up. Boundary fixtures are at both limits, plus a missing-limit case. The rehearsal variant changes both values together. (*Workflow shape*, step 11; *Verifier*, "Phase-level causes"; *Failure handling*; *Sequence*, step 5; *State transitions*; *Tests*) |
| L5 On a failed launch, `browser.log` carries `<launching>` twice: the debug line and the error's call log | lead | accept | Only lines containing `pw:browser <launching>` (and `pw:browser <launched>`) are counted and parsed, in `browser_identity.cjs` and in the verifier. A real-shaped failed-launch fixture must count as one launch. (*Browser identity*; *Verifier*; *State transitions*; *Tests*) |
| L6 Two open items settled: (a) the preflight needs only the approved root to exist; (b) neither historical commit reads `DEBUG` | lead | accept | (a) **Verified against the script** (`scripts/preflight-worktree-environment.ps1`): line 110 throws "Approved root must exist"; the runtime and database paths are checked only for shape and containment (lines 111–115), and missing entries are tolerated (lines 24–27). It also requires drive-qualified paths (line 7). Step 10 therefore creates the output root first and passes absolute paths. The "confirmed at implementation" note is removed. (b) Recorded from the lead's `git grep` at both commits; the `product-manager` has no Git access and confirmed only that the current tree reads no `DEBUG`. (*Workflow shape*, step 10; *Browser identity*, item 2) |
| **Round 2** | | | |
| A2-1 Owner point 2's trade-off is wrong: candidate code reaches the token directly, as the runner's administrator account, so removing actions would not close the gap, and a separate unprivileged account could narrow it | architecture-reviewer | accept | The reviewer's corrected trade-off is used word for word. The token wording now reads "directly, and through the actions that run after it". The "not tested" mark is kept. The recommendation is unchanged. (*Trust design*, "What candidate code can reach" and the boundary text; *Points for the owner*, 2) |
| A4 (round 2, cosmetic) "Exactly once" should be "at most once" for the workflow's own files | architecture-reviewer | accept | Changed to "at most once"; a second copy is malformed, an absent one is listed in `missing_files`. (*Verifier*, "Locating evidence") |
| T2-1 Inline-step tests don't run the text the way GitHub does, and step 10 is untested | test-strategist | accept | Each step runs inside GitHub's `pwsh` wrapper (dot-sourced, `$ErrorActionPreference = 'stop'` before, `exit $LASTEXITCODE` after). The stand-in writes stderr before exiting 3. The `GITHUB_*` variables are set in the parent first. Exactly one substitution is asserted. Step 10 is tested with a refusing stand-in, and `run-preflight.json` must be written. No `skipif` for `pwsh`. Step 10 saves the JSON before checking the exit code. (*Workflow shape*, steps 10–11; *Tests*; *Artifacts*) |
| T2-2 Nothing stops the browser-identity test launching pinned Chromium locally | test-strategist | accept | `require.main === module` guard, asserted by the test. The test runs Node with `PLAYWRIGHT_BROWSERS_PATH` set to an empty `tmp_path`. (*Artifacts*; *Tests*) |
| T2-3 Phase-level fixtures are hand-written | test-strategist | accept | Outcome strings come from `str(subprocess.CalledProcessError(1, [...]))` over the tool's argument list. `server.log` holds a real `TimeoutExpired` traceback. The expected-cases test pins `preflight-worktree-environment.ps1`, `Workspace preflight failed` and `timeout=1200` in `run-contrast.py`. (*Tests*) |
| T2-4 Stages and not-taken readings not pinned | test-strategist | accept | Steps 1, 2 and 4 get ids, and the `stages` schema lists every step. Fixtures cover `checkout` and `setup-node` failures that name the step. `expected.json` gains an ordered `readings` list per case, with `embedded-legacy` and `restored` only where `embedded_control` is true. A rule-bound test checks it, and the `not_taken` fixtures cover a case with and without an embedded control. (*Workflow shape*; *Verifier*; *Failure handling*; *State transitions*; *Tests*) |
| T2-5 Fixture hygiene and brittle hash tests | test-strategist | accept | A hygiene assertion rejects any drive-qualified path or `Users\` in the fixtures. The green test rewrites the recorded `tools`, `runner_lock_sha256` and `playwrightPackages` to match its `tmp_path` files. The expected-cases test is what binds the fixture's keys to the live probe. (*Tests*; *Artifacts*) |
| P2-1 `rerun` says "allowed" when evidence is simply missing | product-risk-reviewer | accept | "Allowed" only on positive evidence that the tool step never started (`tool` outcome `skipped`, nothing contradicting it, no `comparison-*` root). Otherwise "only on the owner's word", plus "cause not established" when no evidence exists. A fixture covers the no-evidence case. (*Verifier*, "Outputs"; *State transitions*; *Tests*) |
| P2-2 `q1_outcome` hard-codes #918 and #921, and drops P4's caveat | product-risk-reviewer | accept | `q1_outcome` is generic and names the candidate commit. Sequence step 10 maps rules 1–5 to #918 and #921, only for candidate `e629a835…` dispatched from `main`. Comment item 4 adds "subject to the comparison with the rehearsal". The meaning of Q1 and criterion 33 is unchanged. (*Verifier*, "Outputs"; *Sequence*, step 10; *Draft correction comment*; *Traceability*, 33) |
| P2-3 The phase-timeout row describes evidence that cannot exist | product-risk-reviewer | accept | Verified against `contrast-probe.cjs:849`, `:902–905`, `:949–951`. The real state is no `report.json`, `case.json` for finished cases only, and one case folder without `case.json`. The row, the rule and the fixture use that shape, and it also yields `report-missing` and `case-json-missing`. (*Verifier*, "Phase-level causes"; *Failure handling*; *State transitions*; *Tests*) |
| **Owner, Gate 1** | | | |
| OA1 Investigate `cache-mode: none`; keep existing lint gates; else limit acceptance candidates to ancestors of `main` and document residual risk | owner (Gate 1) | accept: `cache-mode` not usable under the existing lint gates; rule on `main`'s history for `main` dispatches: merged-head rule with a tree condition (F1-a, approved 2026-12-15); plain ancestor rule (F1-b) not chosen | `cache-mode` is not used, with the reason and a follow-up. Check 6: on `refs/heads/main` the candidate must be on `refs/remotes/origin/main`'s first-parent chain (else `not-on-main`), or the second parent of a merge commit on it whose tree equals that merge's tree (else `merged-head-tree-differs`). Residual risks (a)–(d) documented and accepted. (*Design decisions*, DD3; *Candidate check*; *Trust design*; *Failure handling*; *Tests*; *State transitions*; *Traceability*; *Final Gate 1 decisions*, F1) |
| OA2 Protected time reserve for diagnostics and uploads, with a contract test | owner (Gate 1) | accept: every step capped; sum of caps + runner allowance ≤ job limit | Every step has `timeout-minutes`. Job 1 `timeout-minutes: 120` (95 + 15 reserve + 5 allowance = 115); job 2 `timeout-minutes: 30` (15 + 10 reserve + 5 allowance = 30). A timeout-reserve contract test replaces "tool step < job". The 5-minute allowance is an engineering assumption. Approved as proposed, 2026-12-15. (*Workflow shape*; *Timeouts and why*; *Tests*; *Failure handling*; *Traceability*; *Final Gate 1 decisions*, F2) |

I have no disagreement with any proposed disposition, in either round. The P5 row adds one [A] mark, explained in the row. Product-risk round 2 also asked, under P5, that the fixture docstring say the readings come from installed Chrome 159 and are not a baseline. That is applied in *Artifacts*.

---

## Plan v2

*Revised 2026-12-15 after round 1. Amended the same day for the owner's Gate 1 amendments OA1 (cache reach) and OA2 (timeout reserve), then for the final decisions F1–F3. Self-contained with Section 0 and the Gate 0 record. Approved at Gate 1 on 2026-12-15. Implementation is authorized locally only; see *Final Gate 1 decisions*.*

**Goal**: Give the repository a manual, non-required GitHub Actions check that runs the existing pinned-Chromium contrast comparison on a hosted Windows runner, decides the verdict independently of candidate code, and keeps the evidence, so that #918's outstanding contrast evidence can be supplied from `main`.

**Scope**
- **In**:
  - `.github/workflows/contrast-check.yml`: two jobs, dispatch only.
  - `scripts/contrast_ci/`: candidate check, browser identity, environment record, verifier and the fixed expected definitions.
  - Tests: workflow contracts with mutations, inline-step execution, candidate check, verifier with real-shaped fixtures, expected-definition binding, browser identity, environment record.
  - Registration in the three existing workflow contract files; test inventory regeneration.
  - `docs/E2E_TESTING.md` section, and one row in `e2e/CLAUDE.md` (a shared path, see *Sequence* step 2).
  - This planning document, committed in the implementation PR.
  - The rollout in *Sequence*, each [A] step authorized separately.
- **Out**:
  - Any change to `run-contrast.py`, `contrast-probe.cjs`, `contrast-paint.cjs`, `e2e/scripts/contrast/README.md`, thresholds, criteria, controls or the 20/29 totals.
  - Any change to an existing workflow file.
  - CI jobs for other pinned-browser scripts (Q6).
  - Any local run of pinned Chromium, and any local E2E run as a gate.
  - #925, #902 work, application code.

### Design decisions

**DD1. Two jobs.** `contrast-run` runs the tool and uploads raw evidence. `contrast-verdict` runs on a fresh machine, with a clean checkout of the same workflow commit, and decides the verdict. Candidate code runs as the same user as every later step of its job (E16), so in one job it could edit the verifier or the expected list. A second job shares only the uploaded artifact and declared job outputs. Criterion 45 needs this.

**DD2. Both jobs on `windows-2022`.** The tool's preflight is Windows-only. The verdict job reads Windows paths, and compares the CRLF tool hashes recorded in `source.json` against a Windows checkout of the same commit, with no normalization code (no root `.gitattributes`).

**DD3. Least privilege and pins** (criteria 2, 4, 45): `permissions: contents: read`; `persist-credentials: false` on every checkout; no secrets; no dependency cache; full-SHA pins reused from `frame-check.yml` and `ci.yml`. `actions/download-artifact` is pinned only in `ci.yml` (`9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`), so the pin contract compares against `deep-gate.yml` ∪ `ci.yml`.

*`cache-mode` (OA1).* GitHub's `cache-mode` key (generally available since 2026-09-10, enforced by the cache service) would remove this run's cache write access. The workflow does not use it:
- The pinned actionlint 1.7.12 rejects the key, at workflow and at job level, as `unexpected key "cache-mode"` (the lead ran it on 2026-12-15).
- The existing lint contracts in `tests/test_ci_expansion_contracts.py` forbid every suppression: `LINTER_ARGV` pins actionlint's exact argv, so an `-ignore` token reds, and `LINT_CONFIG_FILES` requires that no actionlint config file exists.
- zizmor 1.30.1 should accept the key (source reading, not run); zizmor 1.31.0 and later model it.
- **Follow-up, not in this plan:** once an upstream actionlint release supports `cache-mode` (rhysd/actionlint PR #745, open on 2026-12-15) and `ci.yml`'s pin is bumped in a separate change, add workflow-level `cache-mode: none` with a contract test.

Until then, check 6 in *Candidate check* bounds the cache risk on `main` (see *Trust design*). Source: `artifacts/issue-921/GATE1_AMENDMENTS_EVIDENCE.md`, OA1.

**DD4. New code in `scripts/contrast_ci/`**, beside the existing CI helpers. Nothing is added under `e2e/scripts/contrast/`.

**DD5. The verifier is stdlib-only Python**, so the verdict job installs no dependency.

**DD6. The authoritative verdict is job 2's conclusion and its job summary.** Any artifact, including one named `contrast-verdict`, is a copy for convenience. Candidate code could upload an artifact under that name (A1).

### Workflow shape

`.github/workflows/contrast-check.yml`, name `Contrast Check (Windows, manual)`. Trigger: `workflow_dispatch` with one input, `candidate` (string, required, no default). Top-level `permissions: contents: read`. No `concurrency` block: each run has its own runners and artifacts, and nothing is shared.

**Job `contrast-run`**, name `Contrast run (Windows, manual)`, `runs-on: windows-2022`, `timeout-minutes: 120` (OA2; see *Timeouts and why*).

| # | Step (id) | Runs | `timeout-minutes` | Writes | After candidate code? |
|---|---|---|---|---|---|
| 1 | Checkout (`checkout`) | `actions/checkout`, `fetch-depth: 0`, `persist-credentials: false` | 5 | repository with all branches and tags | no |
| 2 | Set up Python (`setup-python`) | `actions/setup-python`, `python-version-file: '.python-version'`, no cache | 5 | — | no |
| 3 | Check the candidate (`check`) | `python -B scripts/contrast_ci/check_candidate.py --repo .`; candidate from `env: CONTRAST_CANDIDATE`; the run's ref from `env: CONTRAST_REF`, mapped from `github.ref` (OA1) | 5 | `artifacts/contrast-ci/run/input-check.json` | no |
| 4 | Set up Node.js (`setup-node`) | `actions/setup-node`, `node-version: '24'`, no cache | 5 | — | no |
| 5 | Install Python dependencies (`pip`) | `pip install -r requirements.txt` | 10 | — | no |
| 6 | Install npm dependencies (`npm`) | `npm ci` | 10 | — | no |
| 7 | Install Playwright Chromium (`playwright`) | `npx playwright install --with-deps chromium` | 10 | browsers in Playwright's default folder | no |
| 8 | Record the expected browser (`expected-browser`) | `node scripts/contrast_ci/browser_identity.cjs`; sets step outputs | 5 | `artifacts/contrast-ci/run/expected-browser.json` | no |
| 9 | Record the environment (`environment`) | `python -B scripts/contrast_ci/record_environment.py` | 5 | `artifacts/contrast-ci/run/environment.json` | no |
| 10 | Preflight the output root (`preflight`) | Creates the tool's output root (`artifacts/design-736/step5-review/contrast-preparation`) first, because the script requires the approved root to exist. Then runs `pwsh -NoProfile -File scripts/preflight-worktree-environment.ps1` with that root and stand-in runtime and database paths beneath it, all as absolute drive-qualified paths, as the tool passes them. The runtime and database paths may be absent; the script checks only their shape and containment (L6). The tool's own `mkdir(..., exist_ok=True)` accepts the existing root. The script's JSON output is saved to `run-preflight.json` before its exit code is checked, because it exits 1 on refusal (script line 125); then the step exits nonzero (T2-1). Also absorbs the first-call stall (#614). | 5 | `artifacts/contrast-ci/run/run-preflight.json` | no |
| 11 | Run the contrast comparison (`tool`) | inline `pwsh`: removes `GITHUB_ENV`, `GITHUB_PATH`, `GITHUB_OUTPUT`, `GITHUB_STATE` and `GITHUB_STEP_SUMMARY` from its environment; sets `DEBUG=pw:browser`; writes the start time and the step's own limit (`limit_minutes`, a literal equal to this step's `timeout-minutes`, bound by a contract test; L4); runs, on one line, `python -B e2e/scripts/contrast/run-contrast.py --incoming fe6e35de701e6750a07bb2cb8a6be2f4760ffffb --candidate $env:CONTRAST_CANDIDATE`, teeing stdout and stderr; exits with the tool's exit code. GitHub wraps a `pwsh` step with `$ErrorActionPreference = 'stop'` and a closing `exit $LASTEXITCODE`, so the step text must keep the tool's stderr from ending the step early and must still return the tool's own code; the workflow-steps test runs it inside that wrapper (T2-1) | 30 | `artifacts/contrast-ci/run/tool-start.json`, `artifacts/contrast-ci/run/tool.log`; the tool's own `artifacts/design-736/step5-review/contrast-preparation/comparison-*/` | **runs candidate code** |
| 12 | Record run end (`run-end`), `if: always()`, reserve | inline `pwsh`: end time; every earlier step's outcome (passed in through `env:`); `ImageOS`, `ImageVersion`, OS version; incoming, candidate, workflow commit, ref, run ID and attempt; `Get-FileHash` of the expected path when that path is non-empty and exists, otherwise `null` with a reason. Never throws. | 5 | `artifacts/contrast-ci/run/run-end.json` | yes |
| 13 | Upload evidence (`upload`), `if: always()`, reserve | `actions/upload-artifact`, name `contrast-evidence`, `retention-days: 90`, `if-no-files-found: error` | 10 | artifact | yes |

Job 1 budget (OA2): steps 1–11 sum to 95 minutes; the reserve, steps 12 and 13, is 15; the runner allowance is 5, an engineering assumption, not a measured figure (see *Timeouts and why*). 95 + 15 + 5 = 115 ≤ 120.

- **Job outputs:**
  - From step 8: `path`, `sha256`, `size`, `version`, `revision`. The runner reads them when step 8 ends, before any candidate code exists.
  - The outcomes of steps 1–13, through `steps.<id>.outcome` (steps 1, 2 and 4 now carry ids, T2-4; step 13 carries `id: upload`, exported as `upload-outcome` and passed to the verdict step as `STAGE_UPLOAD`, Gate 2 correction). `run-end.json` records steps 1–11; the outcomes of steps 12 and 13 come only from the job outputs. ⚠️ Whether job outputs accept `steps.<id>.outcome` is confirmed by actionlint at implementation. If not, the verdict uses `run-end.json` and `needs.contrast-run.result`, and says so.
- **Upload path:**
  ```
  artifacts/contrast-ci/run
  artifacts/design-736/step5-review/contrast-preparation
  !artifacts/design-736/step5-review/contrast-preparation/**/source/**
  !artifacts/design-736/step5-review/contrast-preparation/**/source.zip
  !artifacts/design-736/step5-review/contrast-preparation/**/runtime/**
  !artifacts/design-736/step5-review/contrast-preparation/**/*.db
  ```
- **After step 11, job 1 runs no script from the checkout.** Steps 12 and 13 are inline workflow text and a pinned action. The action code itself still runs after the candidate; see *Trust design*.
- **No `build:css` step.** The tool serves each commit's own compiled CSS from `git archive` (E2; architecture-reviewer confirmed).

**Job `contrast-verdict`**, name `Contrast verdict (Windows, manual)`, `runs-on: windows-2022`, `timeout-minutes: 30` (OA2), `needs: contrast-run`, job-level `if: always()`.

| # | Step | Runs | `timeout-minutes` | Writes |
|---|---|---|---|---|
| 1 | Checkout | `actions/checkout`, default depth, `persist-credentials: false` | 5 | clean checkout of the workflow commit |
| 2 | Set up Python | `actions/setup-python`, `.python-version`, no cache | 5 | — |
| 3 | Download evidence, `if: always()` | `actions/download-artifact`, name `contrast-evidence`, path `artifacts/contrast-ci/evidence` | 5 | downloaded files, or nothing |
| 4 | Decide the verdict, `if: always()`, reserve | `python -B scripts/contrast_ci/verify.py --evidence artifacts/contrast-ci/evidence --expected scripts/contrast_ci/expected.json --checkout-root . --record artifacts/contrast-ci/verdict/verdict.json --summary-file "$env:GITHUB_STEP_SUMMARY"`. Job-1 outputs, `needs.contrast-run.result`, the candidate input, `github.ref`, `github.event_name`, `github.sha`, `github.workflow_sha`, `github.run_id` and `github.run_attempt` arrive through `env:`. | 5 | `verdict.json`, job summary; exit 1 unless green |
| 5 | Upload verdict copy, `if: always()`, reserve | `actions/upload-artifact`, name `contrast-verdict`, `retention-days: 90` | 5 | artifact (a convenience copy; DD6) |

Job 2 budget (OA2): steps 1–3 sum to 15 minutes; the reserve, steps 4 and 5, is 10; the runner allowance is 5, the same engineering assumption. 15 + 10 + 5 = 30 ≤ 30.

**Timeouts and why.**
- Expected job 1 time: about 10–15 minutes. Local tool runs take about 2.5 minutes (E6), and a hosted Frame Check job with the same installs takes 7–8 minutes.
- Tool step 30: the tool caps each phase at 1200 s inside the child. One hung phase plus one normal phase stays under 30, so the tool's own handling is kept. Two hung phases are cut off at 30 and classed `tool-timeout`.
- **The defect in the earlier budget (OA2).** Job 1 had `timeout-minutes: 60`, and steps 1, 2 and 4 had no step limit. A step's default limit is 360 minutes, so those steps were bounded only by the job. The capped steps before the reserve already added up to 80 minutes, more than 60. A slow install plus a hung tool could therefore reach the job limit before step 12 or step 13 ran. The old claim, "because 30 < 60, steps 12 and 13 still have time", did not hold, and the old contract test ("tool step < job") could not detect it. Job 2 had the same gap: checkout and setup-python were unbounded, and the verdict steps had no reserve. Source: `artifacts/issue-921/GATE1_AMENDMENTS_EVIDENCE.md`, OA2.
- **The reserve rule.** Every step has its own `timeout-minutes`. The reserve steps run last, with `if: always()`. The sum of every step's cap, plus a runner allowance of 5 minutes, is at most the job limit. The allowance covers job set-up and the post-job action steps, which have no step limit. It is an engineering assumption, not a measured figure; the timeout rehearsal and the hosted runs are what test it. While the allowance holds, no combination of earlier steps reaching their own limits can use up the reserve, and a job timeout cannot fire before the reserve steps finish or reach their own limits.
- **Job 1 120.** Steps 1–11: 5 + 5 + 5 + 5 + 10 + 10 + 10 + 5 + 5 + 5 + 30 = 95. Reserve: run-end 5 + evidence upload 10 = 15. Allowance 5. 95 + 15 + 5 = 115 ≤ 120. The expected job time stays about 10–15 minutes; 120 is a ceiling reached only if several steps hang.
- **Job 2 30.** Steps 1–3: 5 + 5 + 5 = 15. Reserve: decide verdict 5 + verdict upload 5 = 10. Allowance 5. 15 + 10 + 5 = 30 ≤ 30.
- **Timeout rehearsal.** With the tool step at 1 minute, job 1's sum is 66 + 15 + 5 = 86 ≤ 120, so the rule still holds.
- Install steps 10, other non-reserve steps 5: hang detectors only.

### Browser identity (criterion 42; E14)

1. **Expected identity, before candidate code** (job 1, step 8, `browser_identity.cjs`):
   - Starts a child Node process with `DEBUG=pw:browser` that calls Playwright's default headless `chromium.launch()`, as the probe does, records `browser.version()`, and closes it.
   - Reads the `pw:browser <launching> …` line from the child's stderr. Only lines containing `pw:browser <launching>` count: a failed launch also repeats the `<launching>` text in the error's call log (L5). The line has a timestamp prefix, and the path may contain spaces, so the path is everything after `<launching> ` up to the first ` --` (T5).
   - Hashes that file (SHA-256) and records its size.
   - Reads the `chromium-headless-shell` entry of the installed `playwright-core/browsers.json` for revision and version. It never uses `chromium.executablePath()`, which returns the full browser (E14 trap).
   - Requires the path's folder to carry `chromium_headless_shell-<revision>` and the child's version to equal the registry's.
   - Writes `expected-browser.json` and the step outputs.
   - A failure here is `browser-launch-failed` before the comparison; the tool never starts.
2. **Launched identity, during the tool.** The tool copies its caller's environment to the probe (E14), so `DEBUG=pw:browser` puts the `<launching>` line into each phase's `browser.log`. No contrast file changes. Neither historical commit reads an environment variable named `DEBUG`; both read only `FLASK_DEBUG` (lead's `git grep` at `fe6e35de…` and `e629a835…`, 2026-12-15; L6). The current tree agrees.
3. **After the tool:** step 12 re-hashes the expected path.
4. **Comparison** (verdict job). For each phase:
   - exactly one line containing `pw:browser <launching>`, parsed the same way. Call-log repeats of `<launching>` in an error are ignored (L5);
   - its path equals the expected path;
   - `report.json`'s `browser` equals the expected version;
   - the expected revision appears in the path.

   The pre-run and post-run hashes must be equal. Any miss is `browser-mismatch`, and any unreadable value is `browser-identity-missing`. Both are infrastructure or execution failures.
5. **Limits.** Candidate code could swap the binary before its own phase and restore it after; both hashes would match. Whether the extra log lines change timing, and the hosted binary's hash, are known only after a hosted run (E14).

### Trust design (criteria 36–38, 45; E16; A1)

**Where candidate code runs.** Only in job 1, step 11: the candidate's seeder, its `app.py`, `utils` and `routes` inside the private server process, and its JavaScript in the browser page. The incoming phase runs first, on the fixed incoming commit. The probe comes from the workflow's checkout.

**What candidate code can reach.** Everything the job's user can reach on that machine (an administrator on hosted Windows): the checkout, `node_modules`, the installed browser, the evidence folder, and the on-disk code of the actions that run after it (step 13's upload and the post-job steps of checkout, setup-python and setup-node). It can reach the run's runtime token directly, because it runs in the same administrator account as the runner's worker process, which holds that token for the whole job, and also through the actions that run after it. Removing those actions would therefore not close this (A2-1). Running the tool under a separate unprivileged account would narrow it, at the cost of more workflow code; this plan does not propose that (A2-1, moved here from the former owner point 2). With that token it can write Actions cache entries in the dispatching ref's cache scope, which for an acceptance run is `main`'s, and upload artifacts into this run. *(Token reach is from general knowledge of GitHub Actions, not tested.)* It cannot reach a token with repository write rights: `contents: read`, `persist-credentials: false`, no secrets.

**What is isolated from it.**
- The verdict job's machine, checkout, verifier and expected definitions. Candidate code never runs there.
- Step 8's outputs, held by the runner before candidate code exists.
- The workflow file's inline steps, which the runner reads from the workflow, not from the checkout on disk.
- The `GITHUB_*` file variables, removed from the tool's environment. Candidate code could still search the disk for them; this reduces exposure, it does not guarantee it.

**How the verifier stays trustworthy.** It runs from the workflow commit's clean checkout on the second machine. Its expected case list is a fixed file, bound by pytest to the unmodified probe's `plannedCases()` and key expression (E15, T6). It re-checks the tool and lockfile hashes recorded in `source.json` against its own checkout.

**What cannot be guaranteed.** The evidence is produced where candidate code ran with full user rights. A hostile candidate could forge it, poison the dispatching ref's Actions cache, or upload a fake artifact. Reachability (criterion 36) limits candidates to commits a collaborator pushed to this repository. On `main`, check 6 (OA1, F1-a as approved, *Candidate check*) limits them further: to commits on `main`'s first-parent chain, and to merged heads whose tree equals their merge commit's tree.

**Why a rule on `main`'s history bounds the cache risk (OA1).** From the lead's evidence (`artifacts/issue-921/GATE1_AMENDMENTS_EVIDENCE.md`, OA1) and the lead's Git facts of 2026-12-15:
- `ci.yml` runs on pushes to `main`. Its jobs execute the merged application code in `main`'s cache scope, with the default write access.
- **The intermediate-commit gap is real.** `main`'s history holds pull-request merge commits. A merge brings the branch's own commits into that history, but `ci.yml` on a push to `main` runs only the merge result, and reviewers see the branch's final diff. So an ancestor of `main` that was only a commit inside a pull-request branch may never have run in `main`'s cache scope. The evidence file's "its code has already had that reach" does not hold for such a commit.
- **Verified Git facts** (lead, against `origin/main`, 2026-12-15): the incoming `fe6e35de701e6750a07bb2cb8a6be2f4760ffffb` is on `main`'s first-parent chain. The acceptance candidate `e629a835a9f2c8b07aab2559674d7f253c81d2c4` is not. It is exactly the second parent of `6d0f899c`, "Merge pull request #918 from AvihaiShai/fix/888-routine-names-out-of-urls", which is on the first-parent chain and whose first parent is `e50e10c0`. So the candidate is #918's final, reviewed pull-request head. 187 commits separate it from the incoming commit.
- So a plain first-parent rule would refuse the acceptance candidate. F1-a accepts first-parent commits and merged heads, which excludes intermediate commits. F1-b, the plain ancestor rule, would also have accepted intermediate commits; the owner did not choose it.
- **The tree condition closes the merged-head gap.** A merged head's own code can differ from the merge result that ran on `main`, for example when `main` moved before the merge, or when the merge itself was edited. Check 6 accepts a merged head only when its tree equals its merge commit's tree. Then the candidate's files are exactly the merge result's files, which `ci.yml` ran on `main`. Both Astra and the lead confirmed that `e629a835…` and `6d0f899c` have the same tree, `026266d075c2e6b07383f9e69712a384c2940ddd` (lead, 2026-12-15).

What remains (accepted by the owner, 2026-12-15):
- (a) a historical `main` commit or eligible merged head, run again, still has that reach;
- (b) dispatches on other refs still accept any reachable commit, and they write that ref's own cache scope;
- (c) the runtime token still reaches this run's artifacts (DD6 unchanged);
- (d) forged evidence (unchanged).

Risk (e), an intermediate pull-request commit gaining `main`'s cache reach, applied only to F1-b, which was not chosen.

The claim that `main` runs and pull-request runs do not restore another branch's caches comes from GitHub's documented rules for cache scopes. It was not tested here.

**Trust boundary, in the words the documentation will use:**

> The candidate commit's code runs on the first job's machine, with the same rights as the workflow's own steps. It can reach this run's runtime token (directly, and through the actions that run after it), and with it the Actions cache of the branch the run was started from and this run's artifacts. On `main`, the check accepts only a commit on `main`'s first-parent chain, or the second parent of a merge commit on that chain whose file tree is identical to the merge's, so that its code is exactly what ran on `main`. That second parent is normally the final head of a pull request merged into `main` (a local merge pushed straight to `main` also qualifies; an octopus merge's third and later parents do not). On any other branch or tag, it accepts any commit on one of this repository's branches or tags, and such a run can write only that branch's or tag's cache. The workflow does not turn cache access off with `cache-mode: none`, because the pinned workflow linter does not yet accept that key. The verdict is the second job's result and its job summary, decided on a fresh machine with the checker and case list from the reviewed workflow commit; candidate code never runs there. Do not trust a verdict file found by name alone. The verdict cannot prove that the evidence is genuine: a candidate written to forge its evidence could do so. The check protects against broken or mistaken candidates, not against a hostile one. Acceptance evidence comes only from a dispatch of the reviewed workflow on `main`.

The quote shows F1-a with the tree condition, as approved at Gate 1.

### Candidate check (criteria 6, 7, 36; E17)

`scripts/contrast_ci/check_candidate.py --repo <path>`, run in job 1 step 3, before any dependency install. It reads the incoming commit from `scripts/contrast_ci/expected.json`, the candidate from `CONTRAST_CANDIDATE`, and the run's ref from `CONTRAST_REF` (mapped from `github.ref` through `env:`; OA1). It runs Git only with `-C <repo>`. It refuses, naming every failed check, unless all pass:

1. Exactly 40 characters of `[0-9a-f]`.
2. `git rev-parse --verify <oid>^{commit}` returns the same `<oid>`.
3. `<oid>` is not the incoming commit.
4. `git merge-base --is-ancestor <incoming> <oid>` succeeds.
5. `git for-each-ref --contains <oid> refs/remotes/origin refs/tags` returns at least one ref. A commit reachable only from a local `refs/heads` branch, or from no ref, is refused.
6. **Merged-head rule for `main` runs (OA1; F1-a, approved 2026-12-15).** When `CONTRAST_REF` is `refs/heads/main`, the candidate must be either a commit on `main`'s first-parent chain (`git -C <repo> rev-list --first-parent refs/remotes/origin/main`), or `<merge>^2` for any merge commit on that list. That second parent is normally a merged pull request's final head, but a local merge pushed straight to `main` also qualifies; an octopus merge's third and later parents are refused. Neither: refusal code `not-on-main`. On any other ref, check 5 alone applies. If `CONTRAST_REF` is missing or empty, the check refuses (fail closed).
   - **Tree condition (owner, Gate 1).** A second-parent candidate is eligible only when `git -C <repo> rev-parse <oid>^{tree}` equals `git -C <repo> rev-parse <merge>^{tree}` for a merge on that list whose second parent it is. Otherwise: refusal code `merged-head-tree-differs`. First-parent commits are unaffected.
   - F1-b, the plain ancestor rule, was not chosen. A plain first-parent rule was not offered, because it would refuse the acceptance candidate.

Check 6 adds a condition for `main` runs only. Criterion 36 is unchanged. Check 6 accepts the incoming `fe6e35de701e6750a07bb2cb8a6be2f4760ffffb` (on the first-parent chain) and the acceptance candidate `e629a835a9f2c8b07aab2559674d7f253c81d2c4` (the second parent of first-parent merge `6d0f899c`, with the identical tree `026266d075c2e6b07383f9e69712a384c2940ddd`; lead and Astra, 2026-12-15). So check 6 does not block the acceptance run. The rehearsal runs on a throwaway branch, where check 6 does not apply. **Cost of F1-a:** a squash-merged pull request's intermediate commits, a merge commit's other side branches, and a merged head whose tree differs from its merge's cannot be checked from `main`. A branch dispatch can still check them, and that is not acceptance evidence.

It writes `input-check.json`: `ok`, each check's result, the ref, up to 20 containing refs, and the input as a JSON-escaped string cut to 200 characters. Exit 1 on refusal.

### Verifier (criteria 11–20, 22, 23, 33, 38, 42–45)

**Inputs.**
- `--evidence`: the downloaded folder, any layout.
- `--expected`: `scripts/contrast_ci/expected.json`. It holds the incoming commit and the ordered case lists. Each case has `key`, `criteria` (`old` or `readable`, the probe's own field name), `variant`, `embedded_control` (true for the six dark candidate cases: Bench and Squat drafts at 320 and 1440, document selection, warning toast), `historical` (criterion 44), and `readings`: the ordered readings the case takes, by the reading names in the table below. `embedded-legacy` and `restored` appear only where `embedded_control` is true (T2-4).
- `--checkout-root`: the clean checkout, for the three tool-file hashes and the lockfile.
- Environment values: step-8 outputs, stage outcomes, `needs.contrast-run.result`, candidate, ref, event, workflow commit, run ID and attempt.

**Locating evidence (A4).**
- Exactly one folder named `comparison-*` is the root. Zero roots: `comparison-root-missing` (missing evidence). Two or more: `comparison-root-ambiguous` (malformed).
- Phase files are read only from `<root>/<phase>/`: `report.json`, `source.json`, `identity.json`, `preflight.json`, `seed.log`, `server.log`, `browser.log`. Case files only from `<root>/<phase>/<key>/case.json`. Any `report.json`, `source.json` or `case.json` elsewhere is `file-outside-root` (malformed).
- The workflow's own files (`input-check.json`, `expected-browser.json`, `environment.json`, `run-preflight.json`, `tool-start.json`, `tool.log`, `run-end.json`) must each appear at most once, outside the root. A second copy is malformed. An absent one is listed in `missing_files` (A4, round 2).
- Excluded content (T10): any `*.db`, `source.zip`, `source/` or `runtime/` folder in the evidence is `excluded-content-present` (malformed).

**Checks, per side, independently** (criteria 12–13). Field names are the probe's and tool's own (T2):
- `report.json` parses; `head` and `phase` match.
- `report.json` `cases[]` entries (`key`, `status`, `contrast`, `error`) equal the expected keys exactly, each once. Missing, unknown and duplicate keys are each listed.
- Each key has a `case.json` with the same `key` and `status`, and `criteria` equal to the expected value.
- `source.json` has `assert_incoming: false`; its `tools` hashes equal the checkout's three files; its `runner_lock_sha256` equals the checkout's lockfile hash.
- `report.json` `playwrightPackages` equal the checkout lockfile's versions.
- No check uses a default value to fill a missing field. A missing field is malformed evidence.

**Cross-check** (criterion 14): `comparison.json` holds exactly the 26 `stock` keys, `incoming: null` on the 6 candidate-only keys, statuses equal to each side's report, no `legacy` key, and `outcomes` 0/0 on a green run.

**Environment** (criterion 23, T4): every field below must be present. A missing one is `environment-field-missing` (missing evidence):
- incoming and candidate commits;
- workflow commit and ref;
- Chromium path, SHA-256, version and revision;
- the three Playwright package versions;
- Node and Python versions;
- OS version, `ImageOS` and `ImageVersion`;
- run ID and attempt.

**Reading the error of an `incomplete` case** (T2, P2, T7). Take the first line of `error` (an `error.stack`). Strip the prefix `AssertionError [ERR_ASSERTION]: `. Then match:

| Message (after the prefix) | Probe line | Reading | Criterion |
|---|---|---|---|
| `Unselected digits weakest color pair measured N` | 284 | unselected | readable |
| `Reversible legacy selected digits expected below 4.5:1 but measured N` | 307 | embedded-legacy | old |
| `Restored selected digits weakest color pair measured N` | 310 | restored | readable |
| `Ordinary unselected text weakest color pair measured N` | 432 | unselected | readable |
| `Reversible legacy document selection expected below 4.5:1 but measured N` | 452 | embedded-legacy | old |
| `Restored document selection weakest color pair measured N` | 454 | restored | readable |
| `Legacy warning should paint below 4.5:1` (value from `case.json` `legacy.minimum`) | 555 | embedded-legacy | old |

Any other text, or no prefix, is `case-incomplete` (or `cause-not-established` if `error` is absent or unreadable), an infrastructure or execution failure. After a matched miss, the readings that follow it in that case's `readings` list, and the case-level verdict, are recorded as `not_taken` (P3). A case without an embedded control therefore never lists `embedded-legacy` or `restored` as not taken (T2-4).

**Phase-level causes** (A3, P6):
- `outcomes[phase]` is a string: `phase-setup-failed`, quoting it. If the string names the preflight command or reads `Workspace preflight failed`: `preflight-refused`.
- `outcomes[phase]` is a nonzero integer and that phase's `server.log` contains `TimeoutExpired`: `phase-timeout`. The timeout kills the Node probe, so neither its `report.json` (written in `main()`'s `finally`) nor the current case's `case.json` (written in `scenario()`'s `finally`) is written (`contrast-probe.cjs:849`, `:902–905`, `:949–951`). That phase then has no `report.json`, a `case.json` only for finished cases, and one case folder without `case.json`. Its `browser.log` has the `pw:browser <launched>` line, so the launch-failure rule does not apply. The verifier also names `report-missing` and `case-json-missing` for it (missing evidence) (P2-3).
- No `report.json`, and `browser.log` has a line containing `pw:browser <launching>` but none containing `pw:browser <launched>`: `browser-launch-failed`. Otherwise: `report-missing` with "cause not established". Only `pw:browser` lines are counted (L5).
- Tool step failed with no `comparison.json` (L4): the verifier reads `limit_minutes` from `tool-start.json` and the end time from `run-end.json`. If the elapsed time is at least the limit minus **15 seconds**, the result is `tool-timeout`. If it is less, the result is `tool-crashed`. If the limit or either time is missing, the result is `tool-stopped` with "cause not established".
  - The 15 seconds covers `pwsh` start-up before the start time is written, since the runner's clock starts earlier.
  - A crash in the last 15 seconds before the limit is labelled a timeout. Both are infrastructure or execution failures, so only the condition code differs.

**Classification** (criteria 16–18):

| Evidence | Class |
|---|---|
| Incoming case `contrast-failure` | Historical-control failure |
| Candidate `legacy` case `contrast-failure` | Historical-control failure |
| Candidate `stock` case `contrast-failure` | Candidate contrast regression |
| Matched `incomplete` miss, reading `embedded-legacy` | Historical-control failure |
| Matched `incomplete` miss, `unselected` or `restored`, incoming side | Historical-control failure |
| Matched `incomplete` miss, `unselected` or `restored`, candidate side | Candidate contrast regression |
| Unmatched `incomplete`; refusal; install, preflight, phase-setup or launch fault; browser mismatch; any timeout or crash; evidence upload failure; job cancelled or timed out; lost runner; unexplained job result; unexplained nonzero exit | Infrastructure or execution failure |
| Any missing, unreadable, misplaced or inconsistent file; wrong head or phase; zero, missing, duplicate or unknown cases; `assert_incoming` not false; tool or lockfile hash mismatch; excluded content; missing environment field | Missing, malformed or incomplete evidence |

A matched `incomplete` miss is classified by this table even when its reading is not in the case's `readings` list. That pairing is also named `reading-not-expected` (missing or malformed evidence), and only the case-level verdict is recorded as not taken (Gate 2 correction).

**Job-level causes** (Gate 2 correction). J is `needs.contrast-run.result`. A step outcome `failure` yields that step's own code. Then:
- `evidence-upload-failed`: step 13's outcome (`STAGE_UPLOAD`) is `failure`, or `cancelled` at its step limit.
- **Job cancelled.** J is `cancelled`, or J is missing and a step is `cancelled`: only `job-cancelled-or-timed-out`, named once. A cancelled step gets no code of its own. A manual cancel and a job timeout look the same, so neither is claimed.
- **Step cancelled at its own limit.** J is present and not `cancelled`, and a step is `cancelled`: that step reached its own step limit. The `tool` step goes through the timing rule exactly as for `failure`, so a step-level tool timeout still yields `tool-timeout`. Any other step gets its own code, with the detail "cancelled at its step limit". A cancelled `check` step gives `setup-failed`, never `input-refused`.
- `runner-lost` ("cause not established"): J is neither `success` nor `cancelled`, no step failed or was cancelled at its limit, and job outputs and evidence are both absent.
- `job-result-unexplained` ("cause not established"): the same result, but job outputs or evidence are present.

GitHub does not document whether a step that reaches its own `timeout-minutes` records `failure` or `cancelled`. Both are handled, and the timeout rehearsal shows which one GitHub uses.

A candidate refusal is `input-refused`. Its conditions copy each failed check from `input-check.json`; check 6 adds `not-on-main` and `merged-head-tree-differs` (OA1), and a missing `CONTRAST_REF` is refused too.

Every class that applies is named. Green requires no class, `needs.contrast-run.result == success`, and the tool outcome `success`.

**Outputs** (P1 replaces Plan v1's `acceptance_eligible`).
- `provenance`, from the event and ref only:
  - `main-dispatch`: `workflow_dispatch` on `refs/heads/main`;
  - `branch-dispatch`: `workflow_dispatch` on any other ref;
  - `rehearsal-push`: a `push` event;
  - `other`: anything else.

  Only `main-dispatch` can be acceptance evidence (criterion 38).
- `q1_outcome`, the first matching rule. It is generic: it names the candidate commit and never an issue number, because the workflow serves any future candidate (P2-2). Sequence step 10 maps it to #918 and #921, for the acceptance candidate only.
  1. Any historical-control failure: "red; historical-control failure; Q7 investigation; not cleared by a rerun".
  2. A candidate contrast regression, no other class, and every case finished: "red; candidate contrast regression in a complete, valid run for candidate `<oid>`; track the regression separately".
  3. A candidate contrast regression in any other run (unfinished cases, or other classes present): "red; candidate contrast regression for candidate `<oid>` in a run that is not complete; track the regression separately; not cleared by a rerun".
  4. Only infrastructure or evidence classes, no contrast miss: "not a valid run".
  5. Green: "green; acceptance evidence for candidate `<oid>`" if `main-dispatch`, otherwise "green; not acceptance evidence".

  For any provenance other than `main-dispatch`, rules 1–4 add "not acceptance evidence".
- `rerun`, for rule 4 only (P2-1):
  - "allowed: the tool step never started", only on positive evidence: the `tool` outcome is `skipped` in the job outputs or in `run-end.json`, no source says otherwise, and no `comparison-*` root exists.
  - Otherwise "only on the owner's word" (Q1 rule). It adds "cause not established" when no evidence exists at all, for example after a lost runner.

  An absent file is never read as "nothing started".
- `verdict.json`, schema `contrast-ci-verdict/2`:
  ```json
  {
    "schema": "contrast-ci-verdict/2",
    "result": "green | red",
    "provenance": "main-dispatch | branch-dispatch | rehearsal-push | other",
    "q1_outcome": "...",
    "rerun": "allowed: the tool step never started | only on the owner's word[; cause not established] | n/a",
    "classes": ["historical-control-failure", "..."],
    "conditions": [{"class": "...", "code": "...", "side": "incoming|candidate|run", "key": "...", "detail": "..."}],
    "sides": {"incoming": {"expected": 20, "found": 0, "finished": 0, "missing": [], "unknown": [], "duplicates": [], "statuses": {}},
              "candidate": {"expected": 29, "found": 0, "finished": 0, "missing": [], "unknown": [], "duplicates": [], "statuses": {}}},
    "misses": [{"key": "...", "side": "...", "reading": "case|embedded-legacy|unselected|restored",
                "criteria": "old|readable", "measured": 0.0, "status": "contrast-failure|incomplete",
                "not_taken": ["..."]}],
    "browser": {"expected": {}, "launched": {"incoming": "...", "candidate": "..."},
                "sha256_before": "...", "sha256_after": "...", "agrees": false},
    "stages": {"checkout": "...", "setup-python": "...", "check": "...", "setup-node": "...", "pip": "...",
               "npm": "...", "playwright": "...", "expected-browser": "...", "environment": "...",
               "preflight": "...", "tool": "...", "run-end": "...", "upload": "...", "job": "..."},
    "missing_files": [{"file": "...", "reason": "stage not reached | not produced"}],
    "environment": {},
    "run": {"incoming": "...", "candidate": "...", "workflow_sha": "...", "ref": "...", "event": "...",
            "run_id": "...", "attempt": "..."},
    "verifier": {"commit": "...", "expected_sha256": "..."}
  }
  ```
- The job summary shows the result, `provenance`, `q1_outcome`, every class with its conditions, the per-side expected, found and finished counts, every miss with its reading, measured value and not-taken readings, browser identity, and missing files. A case with a miss is never counted toward a candidate-side pass.
- Exit code 0 only when green.

### Failure handling

| Stage that fails | Evidence that exists | Listed as missing | Classes named | Why red |
|---|---|---|---|---|
| Checkout or `setup-python` | `run-end.json` | everything else, "stage not reached" | infrastructure (`setup-failed`, naming the step from its id, T2-4); missing evidence | job 1 fails; verdict has classes |
| Candidate refused (`input-check.json` readable, `ok: false`) | `input-check.json`, `run-end.json` | everything after step 3 | infrastructure (`input-refused`, naming each failed check, for example `not-reachable`, `not-on-main` or `merged-head-tree-differs`); missing evidence | same |
| `check` step failed without a readable refusal (`input-check.json` missing, unreadable or duplicated, or not `ok: false`) | `run-end.json`; the record if present | everything after step 3 | infrastructure (`setup-failed` for `check`, "cause not established"; R1, Gate 2 correction); the evidence condition that applies; missing evidence | same |
| `setup-node`, `pip`, `npm ci` or `playwright install` | the above | `expected-browser.json` onward | infrastructure (`install-failed`, naming the step); missing evidence | same |
| Expected browser fails to launch (step 8) | the above; partial `expected-browser.json` if written | environment onward | infrastructure (`browser-launch-failed`); missing evidence | same |
| Preflight refuses (step 10) | `run-preflight.json` with the reasons | `tool-start.json` onward | infrastructure (`preflight-refused`); missing evidence | same |
| A phase's setup fails (archive, preflight, seeder) | `comparison.json` with the quoted string | that phase's reports | infrastructure (`phase-setup-failed` or `preflight-refused`); missing evidence | tool exits nonzero; verdict has classes |
| Browser launch fails in a phase | that phase's `browser.log` | that phase's `report.json`, `case.json` files | infrastructure (`browser-launch-failed`); missing evidence | same |
| A phase hits the tool's 1200 s cap | `server.log` with `TimeoutExpired`; `browser.log` with the launched line; no `report.json`; `case.json` for finished cases only; one case folder without `case.json` (P2-3) | that phase's `report.json` and every unwritten `case.json` | infrastructure (`phase-timeout`); missing evidence (`report-missing`, `case-json-missing`) | same |
| Tool step reaches its limit (30 minutes; 1 in the timeout rehearsal) | files written so far; `tool-start.json` with `limit_minutes`; `run-end.json` | `comparison.json`, unfinished reports | infrastructure (`tool-timeout`, from the recorded limit, L4, whether the step records `failure` or `cancelled` while job 1 is not cancelled; Gate 2 correction); missing evidence | step fails; verdict has classes |
| Another step reaches its own limit, recorded `cancelled` while job 1 is not cancelled | files written so far | files after that step | infrastructure: that step's own code, "cancelled at its step limit"; a `check` step gives `setup-failed`, never `input-refused` (Gate 2 correction); missing evidence | step fails; verdict has classes |
| Tool crashes (uncaught error, F6) | per-phase files so far | `comparison.json` | infrastructure (`tool-crashed`); missing evidence | same |
| Job 1 reaches 120 minutes (not expected while the reserve rule holds; OA2), or is cancelled by hand | possibly nothing | every file not produced | infrastructure (`job-cancelled-or-timed-out`, named once, when J is `cancelled` or J is missing and a step is `cancelled`; cancelled steps get no code of their own; a cancel and a timeout look the same, so neither is claimed; Gate 2 correction); missing evidence | job 1 cancelled; verdict job still runs |
| Evidence upload (step 13) fails, or reaches its step limit | the job summary; whatever job outputs reached job 2 | every file | infrastructure (`evidence-upload-failed`, from `STAGE_UPLOAD`; Gate 2 correction); missing evidence | job 1 fails; verdict has classes |
| Runner lost: job 1 neither succeeded nor was cancelled, no step failed or was cancelled at its limit, and job outputs and evidence are both absent | nothing | every file | infrastructure (`runner-lost`, "cause not established"; Gate 2 correction narrows it to this case); missing evidence | `needs.contrast-run.result` not success |
| The same job result, with job outputs or evidence present | what exists | files not produced | infrastructure (`job-result-unexplained`, "cause not established"; Gate 2 correction) | same |
| Verdict upload fails (for example a name clash with an artifact planted by candidate code) | the job summary | the verdict copy | none added | job 2 fails; its summary stays authoritative |
| Verdict runner lost | job 1's artifact | the verdict | none recorded | job 2 fails; workflow red (owner point 5) |

No stage fabricates a file. No absent file is read as a pass.

### Artifacts

| Path | Change | Notes |
|---|---|---|
| `.github/workflows/contrast-check.yml` | new | Two jobs, as above |
| `scripts/contrast_ci/expected.json` | new | Incoming commit; 20 + 29 ordered cases with `criteria`, `variant`, `embedded_control`, `historical`, `readings` |
| `scripts/contrast_ci/check_candidate.py` | new | `--repo`; format, existence, distinctness, ancestry, reachability; check 6 on `main` runs (OA1: merged-head rule with the tree condition, F1-a) |
| `scripts/contrast_ci/browser_identity.cjs` | new | Expected browser; exports its parsing and registry functions for tests. The launch runs only under a `require.main === module` guard, so requiring the file in a test never starts a browser (T2-2) |
| `scripts/contrast_ci/record_environment.py` | new | Node, Python, Playwright packages, OS, `ImageOS`, `ImageVersion` |
| `scripts/contrast_ci/verify.py` | new | Location, checks, classification, `verdict.json`, job summary; loaded by file path in tests, not as a bare `verify` module |
| `tests/test_release_workflow_contracts.py` | modify | `ALL_WORKFLOWS`, parser census, the explicit parametrize lists (read-only token, no shell expressions); contrast workflow contracts and mutations; pin test against `deep-gate.yml` ∪ `ci.yml` |
| `tests/test_node_version_contract.py` | modify | Add the workflow |
| `tests/test_python_version_contract.py` | modify | Add the workflow |
| `tests/test_contrast_ci_check_candidate.py` | new | Isolated Git with a bare origin |
| `tests/test_contrast_ci_verify.py` | new | Fixtures from the trimmed real run plus probe-generated errors. The docstring states what was trimmed, and that the readings come from installed Chrome 159 and are not a baseline |
| `tests/test_contrast_ci_expected_cases.py` | new | Binds `expected.json`, the key expression, the reading map, the incoming commit and the tool's phase-error texts to the probe and the tool |
| `tests/test_contrast_ci_browser_identity.py` | new | Launch-line parsing; registry selection on a fixture and on the installed `browsers.json` |
| `tests/test_contrast_ci_record_environment.py` | new | Controlled environment; every criterion-23 field |
| `tests/test_contrast_ci_workflow_steps.py` | new | Runs the inline `pwsh` text of steps 10, 11 and 12 inside GitHub's `pwsh` wrapper (T2-1) |
| `tests/contrast_probe_source.cjs` | new | One Node helper: evaluates `plannedCases()`, the key expression at probe line 847, and real `expectContrast` and line-555 errors from the probe's source text, with stubs (E15) |
| `tests/fixtures/contrast_ci/` | new | Trimmed copy of the retained run's JSON: both `report.json`, every `case.json`, both `source.json`, `comparison.json`. No PNGs, paint samples, POST bodies or absolute paths; a test asserts no file holds a drive-qualified path or `Users\` (T2-5). Its readings come from installed Chrome 159, not pinned Chromium, and are not a baseline (product-risk round 2, P5) |
| `docs/E2E_TESTING.md` | modify | How to run and read the check; the four classes and `q1_outcome`; trust boundary; investigation steps as amended (criterion 40), naming the baseline as "the owner's retained installed-Chrome run"; D2 limited to at most 23 finished candidate cases plus partial readings; script dispositions |
| `e2e/CLAUDE.md` | modify (shared path) | One row in the CI inclusion table, pointing to `docs/E2E_TESTING.md` |
| `docs/contrast-ci/PLANNING.md` | commit | This document (L1) |
| `docs/test_inventory/*` | regenerate | New tests |

**Effort**: L · **Owner**: implementing agent named by the lead, after Gate 1 · **Depends on**: Gate 1 approval; the #902 session releasing the checkout (criterion 35); the state of #902 P8(b) for `e2e/CLAUDE.md`.

### Sequence

[A] marks a step that needs separate owner authorization.

1. **Gate 1.** Approved 2026-12-15, with final amendments F1–F3 (see *Final Gate 1 decisions*).
2. **Before any branch:**
   - Wait for #928 to release the checkout; its session holds it now, on `fix/928-isolate-pytest-logs`. This is the only wait that remains. Check `git status` and running sessions, and preserve every unrelated and untracked file and the planning documents.
   - ~~Wait for the #902 session to release the checkout (criterion 35).~~ **Satisfied 2026-12-15** (lead): the checkout's reflog shows it left the #902 and #919 branches, and PR #929 (#919) is merged.
   - Check #902 P8(b)'s state. If it has landed, base on it. If it is pending, keep the `e2e/CLAUDE.md` edit to its one row (A2).
   - Confirm `artifacts/issue-888-impl/artifacts/design-736/step5-review/contrast-preparation/comparison-jgtfsn0o` exists.
   - ~~Record the hold in `artifacts/INDEX.md` [A] (P5).~~ **Done:** authorized by the owner and written by the lead on 2026-12-15, under "Retained after cleanup".
3. **Branch** from current `main`. Authorized at Gate 1 (2026-12-15), once the checkout is released.
4. **Implement and test locally** (authorized at Gate 1). No browser is launched. Build the trimmed fixtures from a read-only copy of the retained run. Run the new and modified test files, full pytest, flake8, the pyright baseline diff, and test inventory regeneration. Record each mutation run.
5. **Rehearsal**:
   - Branch [A], push [A], run [A]. One throwaway commit on top of the PR branch adds `push: branches: [<throwaway>]` and replaces every `inputs.candidate` mapping with the literal `e629a835a9f2c8b07aab2559674d7f253c81d2c4` (a `push` event carries no inputs). The implemented workflow has five: the `env:` of job 1's steps 3, 9, 11 and 12 and of job 2's verdict step. Before the push, a search of the workflow for `inputs.candidate` is checked by hand and must find none. The verdict's `provenance` is `rehearsal-push`.
   - Optional timeout variant [A] (owner point 4): a second throwaway commit sets the tool step's `timeout-minutes: 1` **and** its recorded `limit_minutes` to 1, together (L4). The contract test that binds them does not run on the throwaway branch, so both edits are checked by hand before the push. Expected verdict: `tool-timeout`. The reserve rule still holds at 1 minute (86 ≤ 120; see *Timeouts and why*).
   - Report results to the owner. A contrast red starts the Q7 comparison early and does not block the merge. The owner deletes the branch.
6. **PR** [A]. Text "Refs #921", "Refs #918", no closing keyword. It commits this planning document (L1). Reviewers check the final head after the suites.
7. **Owner merges.**
8. **Post-merge refusal check** [A]: `gh workflow run contrast-check.yml --ref main -f candidate=0000000000000000000000000000000000000000`. Expect refusal at step 3, evidence uploaded, verdict red with `input-refused`.
9. **Acceptance run** [A]: `gh workflow run contrast-check.yml --ref main -f candidate=e629a835a9f2c8b07aab2559674d7f253c81d2c4`.
10. **Record**, in the draft issue summaries, not by a commit (L1): `result`, `provenance`, `q1_outcome`, classes, misses, the measured value of `profileToast-320-dark-scale8-stock-close-focused`, browser identity, run ID and attempt.
    - Put the rehearsal's readings beside the acceptance run's (P4).
    - A disagreement on the same reading is reported as a nondeterminism finding. #918 is not recorded as passing until the owner decides.
    - **Mapping to the issues** (P2-2). This applies only when the candidate is `e629a835a9f2c8b07aab2559674d7f253c81d2c4` and `provenance` is `main-dispatch`. The verifier itself names no issue. The meaning of Q1 and criterion 33 is unchanged.

      | `q1_outcome` rule | Record for #918 and #921 |
      |---|---|
      | 5, green | #918: pass, subject to the comparison with the rehearsal above |
      | 2, regression in a complete, valid run | #918 not passing; may count toward #921's infrastructure objective only with the owner's approval; the regression is tracked separately (criterion 33) |
      | 3, regression in a run that is not complete | #918 not passing; the regression is tracked separately; does not by itself meet #921 (owner point 6) |
      | 1, historical-control failure | #921 not met; Q7 investigation (step 11) |
      | 4, not a valid run | Neither issue moves; rerun only as the `rerun` field allows |
11. **Historical-control failure**: the Q7 process as amended (criterion 40). A Chromium 149 diagnostic is [A]. No record names Chromium 160 as the cause unless the evidence isolates it.
12. **Candidate regression**: a separate tracking issue [A]. #918 is not recorded as passing (criterion 33).
13. **Post** the #921 and #918 summaries [A] (criterion 39) and the #921 correction comment [A] (criterion 41).
14. **Owner decides** whether to close #921 [A] (criterion 33).

### State transitions

| Start state → event | Expected result | Test |
|---|---|---|
| Workflow not on `main` → dispatch attempt | GitHub refuses; nothing runs | none (platform behaviour, E10) |
| Rehearsal branch → push | Both jobs run; `provenance: rehearsal-push`; "not acceptance evidence" | rehearsal (step 5); verifier fixture on provenance |
| Idle → dispatch, checkout fails | `run-end.json` only; red, `setup-failed` naming `checkout` | workflow-steps test with every outcome empty; verifier fixture (T2-4) |
| Idle → dispatch with an invalid candidate | Refused at step 3; `input-check.json` readable with `ok: false`; red, `input-refused`; files after step 3 listed missing | candidate tests; verifier fixture; post-merge step 8 |
| Idle → `check` step fails without a readable refusal (record missing, unreadable, duplicated, or not `ok: false`) | Red, `setup-failed` for `check`, "cause not established", plus the evidence condition that applies; never `input-refused` (R1, Gate 2 correction) | verifier fixtures: record missing; unreadable; `ok: true` |
| Idle → dispatch with an existing commit no remote branch or tag contains | Refused (`not-reachable`) | candidate tests (dangling commit; local-branch-only commit) |
| Dispatch on `main` with a candidate that is neither on `main`'s first-parent chain nor the second parent of a merge on it, for example an intermediate pull-request commit | Refused at step 3; red, `input-refused` (`not-on-main`) (OA1) | candidate tests on a `--no-ff` fixture repo (intermediate commit; commit only on another remote branch); verifier fixture: `not-on-main` is one more `input-refused` condition |
| Dispatch on `main` with a merged head whose tree differs from its merge's tree (`main` moved before the merge, or an evil merge) | Refused at step 3; red, `input-refused` (`merged-head-tree-differs`) (F1-a tree condition) | candidate tests on the `--no-ff` fixture repo (both cases); verifier fixture: `merged-head-tree-differs` is one more `input-refused` condition |
| Dispatch on `main` with a first-parent commit, or a merged head whose tree equals its merge's tree | Check 6 passes | candidate tests on the `--no-ff` fixture repo |
| Dispatch with `CONTRAST_REF` missing | Refused at step 3 (fail closed); red, `input-refused` | candidate tests |
| Valid candidate → install fails | Red, `install-failed` naming the step (for example `setup-node`) | verifier fixture (T2-4) |
| Installed → expected-browser launch fails | Tool never starts; red, `browser-launch-failed` | verifier fixture |
| Installed → preflight refuses | Tool never starts; reasons kept; red, `preflight-refused` | verifier fixture; rehearsal (hosted only) |
| Tool running → a phase's setup fails | Other phase still runs (F2); red, `phase-setup-failed` quoting the text | verifier fixture |
| Tool running → a phase's browser fails to launch | Other phase still runs; red with both classes; the call-log repeat of `<launching>` is not counted as a second launch | verifier fixture with a real-shaped failed-launch `browser.log` (L5) |
| Tool running → a phase hits 1200 s | No `report.json` for that phase; one case folder without `case.json`; red, `phase-timeout` plus `report-missing` and `case-json-missing` | verifier fixture in that shape, with `server.log` from a real `TimeoutExpired` (P2-3, T2-3) |
| Tool running → step reaches its limit | Upload still runs; red, `tool-timeout`, judged from the recorded `limit_minutes`, whether the tool step records `failure` or `cancelled` while job 1 is not cancelled (Gate 2 correction) | verifier boundary fixtures (L4), with the tool outcome `failure` and `cancelled`; workflow-steps test; timeout-reserve contract (OA2); timeout rehearsal at 1 minute if authorized (hosted only) |
| Job 1 running → several earlier steps each reach their own limits | The job limit is not reached before steps 12 and 13 finish or reach their own limits; red, naming the failed steps from their outcomes (OA2) | timeout-reserve contract test; timeout rehearsal (hosted only, tool step only) |
| Tool running → uncaught error | No `comparison.json`; red, `tool-crashed` | verifier fixture |
| Job 1 running → runner lost | No job outputs and no artifact; verdict job still runs; red, `runner-lost` ("cause not established"), every file missing; `rerun` "only on the owner's word; cause not established" | verifier fixture "no evidence" (P2-1); contract test (job-level `if: always()`) |
| Job 1 ends neither `success` nor `cancelled`, no step failed or was cancelled at its limit, outputs or evidence present | Red, `job-result-unexplained` ("cause not established"), not `runner-lost` (Gate 2 correction) | verifier fixture |
| Job 1 running → cancelled by hand, or reaches its job limit (J `cancelled`, or J missing and a step `cancelled`) | Red, `job-cancelled-or-timed-out`, named once; a cancelled step yields no code of its own (Gate 2 correction) | verifier fixtures: J `cancelled`; J missing with one step `cancelled` |
| Job 1 running → a step other than the tool reaches its own limit, recorded `cancelled` (J present, not `cancelled`) | Red, that step's own code with "cancelled at its step limit"; a cancelled `check` step gives `setup-failed`, never `input-refused` (Gate 2 correction) | verifier fixtures, including a cancelled `check` step |
| Steps 1–12 done → evidence upload fails | Red, `evidence-upload-failed` from `STAGE_UPLOAD` (Gate 2 correction) | verifier fixture; contract test: step 13 has `id: upload` and `upload-outcome` reaches the verdict step as `STAGE_UPLOAD` |
| Full run → matched miss whose reading is not in the case's `readings` | Classified by the table (historical for `embedded-legacy` or the incoming side, otherwise a candidate regression), plus `reading-not-expected` (Gate 2 correction) | verifier fixtures, one per side |
| Full run → all pass, from `main` | Green; `q1_outcome` "green; acceptance evidence for candidate `<oid>`"; for the acceptance candidate, step 10 records #918 as passing, subject to the rehearsal comparison | verifier fixture (trimmed real run); acceptance run |
| Full run → all pass, from another ref | Green; "not acceptance evidence" | verifier fixture |
| Full run → candidate regression only, every case finished | Red; `q1_outcome` rule 2 | verifier fixture |
| Full run → candidate regression through an `incomplete` case | Red; `q1_outcome` rule 3; later readings `not_taken` | verifier fixture with a probe-generated error |
| Full run → historical control failed, candidate all green | Red; rule 1 (criterion 17) | verifier fixture |
| Full run → embedded control throws | Red; historical-control failure; value from the message or `legacy.minimum`; case not counted as a candidate pass | verifier fixtures per message |
| Full run → failures in two classes | Red; both named | verifier fixture |
| Rehearsal red → acceptance green on the same reading | Nondeterminism finding; #918 not recorded as passing until the owner decides | sequence step 10 record |
| Candidate code plants a `contrast-verdict` artifact | Job 2's upload fails; job 2 red; its summary stays authoritative | documented limit (A1); not testable locally |
| Red run → owner-authorized rerun | New attempt with its own `attempt`; the earlier attempt's artifacts and verdict remain | verifier records `attempt`; contract test: no automatic retry |
| Job 1 done → verdict runner lost → owner reruns job 2 | Re-reads the same evidence; whether it can download attempt 1's artifact is unproven | hosted only (owner point 5) |
| Two dispatches at once | Independent runs and artifacts; no shared cache | contract test: no cache |
| Dispatch with `--ref <branch>` | Runs the branch's file; `branch-dispatch`; not acceptance evidence | verifier fixture |
| Artifact expires after 90 days | The posted summary remains | none (platform behaviour) |

### Tests

Every workflow contract is checked against the real text, which must pass, and against a mutated copy, which must fail.

| Test | Proves criterion |
|---|---|
| Trigger set is exactly `{workflow_dispatch}`; mutation adds `push` | 1 |
| Only `contents: read`; no `secrets.`; `persist-credentials: false` on every checkout; no `${{` in any `run:`; a mutation for each | 2, 45 |
| Every `uses:` is a 40-hex pin present in `deep-gate.yml` ∪ `ci.yml`; mutation swaps a pin | 2, 45 |
| Job names absent from `PR_REQUIRED_CONTEXTS` and `RELEASE_EXPECTED_CONTEXTS`; mutation renames one to a required name | 3 |
| No `cache:` key and no `actions/cache`; mutation adds `cache: 'pip'` | 4, 45 |
| No `cache-mode` key at workflow or job level, so a future addition is a deliberate change made with the actionlint bump (OA1, DD3); mutation adds `cache-mode: none` | 4, 45 |
| Both jobs `runs-on: windows-2022`; mutation `windows-latest` | 5 |
| Inputs exactly `{candidate}`, reaching scripts only via `env:`; mutation adds `incoming` | 7 |
| Check step precedes `setup-node`, `pip`, `npm ci` and `playwright install`; mutation reorders | 6, 36 |
| `CONTRAST_REF` reaches step 3 through `env:`, mapped from `github.ref`; mutation removes it (OA1) | 6, OA1 |
| Job 1 checkout has `fetch-depth: 0` | 8 |
| `python-version-file` and `node-version: '24'` (existing contract files) | 9 |
| Tool step: incoming literal equals `HOME_SQUASH` and `expected.json`; no `--assert-incoming`; `DEBUG=pw:browser`; removes the five `GITHUB_*` variables; a mutation for each | 7, 11, 42, 45 |
| Steps 12–13 and job-2 steps 3–5 are `if: always()`; job 2 has `needs: contrast-run` and job-level `if: always()`; evidence upload has `if-no-files-found: error`; mutations remove each | 19, 43 |
| No `continue-on-error` and no retry; mutation adds one | 20 |
| Upload exclusions present; `retention-days: 90` on both uploads; mutations | 22, 24 |
| Timeout-reserve contract (OA2), in `tests/test_release_workflow_contracts.py`. For each job:<br>- every step declares an integer `timeout-minutes`;<br>- the reserve steps are exactly the named set (job 1: run-end and evidence upload; job 2: decide verdict and verdict upload), each `if: always()`, ordered after every non-reserve step, and at or above its floor (run-end 5, evidence upload 10, verdict 5, verdict upload 5);<br>- the sum of all step caps plus `RUNNER_ALLOWANCE_MINUTES` (5, a named constant whose comment says it is an engineering assumption for job set-up and post-job action steps, not a measured figure, tested only by the timeout rehearsal and hosted runs) is at most the job's `timeout-minutes`. This also covers criterion 26's "step timeout shorter than the job timeout".<br>Mutations, each red and green again on restore: remove checkout's `timeout-minutes`; raise the tool step to 60; lower the evidence upload to 2; lower job 1 to 60; move run-end before the tool; drop `if: always()` from the evidence upload. | 26, 43 |
| The `limit_minutes` value written in step 11's text equals that step's `timeout-minutes`; mutation changes one of them (L4) | 16, 43 |
| After the tool step, job 1 runs no checkout script; mutation adds `python scripts/...` | 45 |
| Job 2 runs the verifier and `expected.json` from its own checkout with `--checkout-root .`; mutation points it at the evidence | 45 |
| `ALL_WORKFLOWS`, parser census, explicit parametrize lists, Node and Python version lists include the workflow | 28 |
| `test_contrast_ci_workflow_steps.py` (T2-1). Each step's text runs inside GitHub's `pwsh` wrapper: written to a file, dot-sourced, with `$ErrorActionPreference = 'stop'` before it and `exit $LASTEXITCODE` after it. No `skipif` for `pwsh`, because the Ubuntu image has it.<br>- Step 12 runs with an empty expected path and with a real file. It writes `run-end.json` and never throws.<br>- Step 11 runs with a stand-in that writes to stderr and exits 3. The five `GITHUB_*` variables are set in the parent first. The test asserts that the substitution replaced exactly one occurrence; that exit code 3 survives the tee; that the stderr text reaches `tool.log`; that the five variables are absent in the stand-in's environment; and that `tool-start.json` carries `limit_minutes`.<br>- Step 10 runs with a stand-in preflight that prints `ok:false` JSON and exits 1. `run-preflight.json` must be written, and the step must exit nonzero. | 19, 43, 45 |
| `test_contrast_ci_check_candidate.py` (`GIT_*` stripped, `GIT_CEILING_DIRECTORIES`, `-c user.*`, bare origin): valid commit; short ID; uppercase; non-hex; unknown commit; equals incoming; not a descendant; dangling commit; commit only on a local branch.<br>Check 6 (OA1, F1-a with the tree condition), on a fixture repo whose `main` has `--no-ff` merges of branches with at least two commits. With a `main` ref: a first-parent commit is accepted; a merged head whose tree equals its merge's tree (`main` had not moved; a pure `--no-ff` merge) is accepted; a merged head whose merge combines both sides (`main` moved before the merge) is refused `merged-head-tree-differs`; a merged head whose merge tree was edited during the merge (an evil merge) is refused `merged-head-tree-differs`; an intermediate commit of a merged branch is refused `not-on-main`; a commit only on another remote branch is refused `not-on-main`. A non-`main` ref with a branch-only commit is accepted. `CONTRAST_REF` missing is refused (fail closed) | 6, 36, OA1 |
| `test_contrast_ci_expected_cases.py` (Node called directly, no `skipif`): `plannedCases()` and the line-847 key expression, evaluated from the probe's source, equal `expected.json` in keys, order and `criteria`; 20/29; six embedded flags; historical flags; every `expectContrast(` call site and the line-555 assertion equal the reading map; each case's `readings` lists `embedded-legacy` and `restored` exactly when `embedded_control` is true, and only names from the reading map; incoming equals `HOME_SQUASH`; `run-contrast.py` still contains `preflight-worktree-environment.ps1`, `Workspace preflight failed` and `timeout=1200`, the texts the phase-level rules depend on (T2-3) | 12, 13, 15, 18, 44 |
| `test_contrast_ci_verify.py`, green: the trimmed real run passes. `--checkout-root` points at files the test builds in `tmp_path`. The test rewrites the recorded `tools`, `runner_lock_sha256` and `playwrightPackages` in its copy to match those files, so a future probe edit or Playwright bump cannot turn this test red. The expected-cases test, not this fixture, binds the fixture's keys to the live probe (T2-5). A hygiene assertion fails if any fixture file contains a drive-qualified path or `Users\` (T2-5). | 12–14, 16 |
| Same, red, each built by changing a copy of the trimmed run: 26 candidate keys; substituted key; duplicate; empty; missing report; malformed JSON; missing field (no default); status disagreeing with `comparison.json`; a `legacy` key in `comparison.json`; `assert_incoming: true`; wrong head; tool hash mismatch (CRLF and LF built in `tmp_path`); zero, two, and misplaced `comparison-*` roots; excluded content; one environment field missing | 11–14, 16, 22, 23, 43 |
| Same, classification: each of the seven probe-generated errors on each side; an unmatched error; a missing error; `contrast-failure` per side and variant; a candidate all-green run with one failed control; two classes at once.<br>- `not_taken`: an unselected-text miss on a candidate case with an embedded control and on one without, each with its exact `not_taken` list (T2-4).<br>- Phase-level fixtures built from real exceptions (T2-3): `phase-setup-failed` and `preflight-refused` outcome strings from `str(subprocess.CalledProcessError(1, [...]))` over the tool's own preflight argument list, plus the `Workspace preflight failed` text.<br>- `phase-timeout`: a `server.log` holding a real `TimeoutExpired` traceback, in the shape P2-3 describes (no `report.json`, finished cases only, one case folder without `case.json`). It also yields `report-missing` and `case-json-missing`.<br>- Stage fixtures in which `checkout` fails and `setup-node` fails; each condition names the step (T2-4).<br>- Launch failure, using a real-shaped `browser.log` with both the `pw:browser <launching>` line and the call-log repeat, which must count as one launch (L5); timeout boundaries from the recorded limit (L4): with `limit_minutes` 30, 29:44 is `tool-crashed` and 29:45 is `tool-timeout`; with `limit_minutes` 1, 0:44 is `tool-crashed` and 0:45 is `tool-timeout`; a missing `limit_minutes` is `tool-stopped`; refusal, including `not-on-main` and `merged-head-tree-differs` refusals, each one more `input-refused` condition with its own fixture (OA1); install failure; no evidence | 16–18, 42, 43 |
| Same, outputs:<br>- `provenance` for a push on `main`, a dispatch on `main` and a dispatch on a branch.<br>- `q1_outcome` for each of rules 1–5, including T9's three cases with P1's values. The texts name the candidate commit and contain no issue number (P2-2).<br>- `rerun`: "allowed" when the `tool` outcome is `skipped`; "only on the owner's word" when cases started; "only on the owner's word; cause not established" with no evidence at all (P2-1).<br>- Browser path, version, revision and hash mismatches. | 33, 38, 42 |
| Verifier mutation run, manual and recorded in the PR: remove each check in turn, confirm at least one test fails, restore | 27 |
| `test_contrast_ci_browser_identity.py`: launch lines with a timestamp prefix, a spaced path and a hosted-style path; path read up to the first ` --`; a failed-launch stderr in which the call log repeats `<launching>` yields one launch line (L5); `chromium-headless-shell` chosen over `chromium` on a fixture and on the installed `browsers.json`; a path without the revision rejected; the script never calls `executablePath(`; the script's launch sits under a `require.main === module` guard (asserted); and Node runs with `PLAYWRIGHT_BROWSERS_PATH` set to an empty `tmp_path`, so an accidental launch fails at once instead of starting the locally blocked browser (T2-2) | 42 |
| `test_contrast_ci_record_environment.py`: controlled environment; every criterion-23 field present; a missing `ImageVersion` reported, not defaulted | 23 |

### Expected gates

*This replaces Section 0's "Finish: `/verify-and-polish`" line and Plan v1's gate list (T1).*
- **Targeted pytest:**
  - three modified files: `test_release_workflow_contracts.py`, `test_node_version_contract.py`, `test_python_version_contract.py`;
  - six new files: `test_contrast_ci_check_candidate.py`, `test_contrast_ci_verify.py`, `test_contrast_ci_expected_cases.py`, `test_contrast_ci_browser_identity.py`, `test_contrast_ci_record_environment.py`, `test_contrast_ci_workflow_steps.py`.
- **Full pytest** (CI workflows row). If the three Volume fixture cases go red through the known `app.log` rotation race under `-n 8`, record them as such; they pass alone.
- **Required checks the table does not route to:** `Code Linting` (flake8 on the new `.py` files); `Type Check` (pyright baseline diff; `tsc` unaffected); `Test Inventory Drift` (regenerate). `JS Unit (Vitest)` is unaffected.
- **Workflow Lint** (actionlint, zizmor) green on the PR (criterion 2).
- **No E2E run.** No spec changes, and pinned Chromium is never launched locally. `/verify-and-polish` is not used as the finishing gate.
- **Reviewers at diff time:** `code-reviewer` and `architecture-reviewer` (jobs added; scripts row), then `unslop-reviewer`, all on the final head after the suites. The `e2e/CLAUDE.md` row is covered by `code-reviewer`.
- **Gate 2:** owner review of the finished diff and its evidence before any commit (F3).

### Traceability

"Hosted only" means no local test can prove it; the named rollout step does.

| Criterion | Delivered by | Proved by |
|---|---|---|
| 1 | workflow `on:` | contract test |
| 2 | permissions, checkouts, pins, `env:` mapping | contract tests; Workflow Lint |
| 3 | job names; no existing workflow edited | contract test; PR diff review |
| 4 | no cache keys | contract test |
| 5 | `runs-on` | contract test |
| 6 | `check_candidate.py`; step order | candidate tests; order contract; step 8 (hosted only for the real refusal) |
| 7 | one input; tool-step literal | contract tests; expected-cases test |
| 8 | `fetch-depth: 0` | contract test; acceptance run (hosted only for real resolution) |
| 9 | setup and install steps | version contracts; rehearsal (hosted only) |
| 10 | superseded by 42 | see 42 |
| 11 | tool step; verifier `assert_incoming` check | contract test; verifier fixture |
| 12, 13 | verifier per-side checks; `expected.json` | verifier fixtures; expected-cases test |
| 14 | verifier cross-check | verifier fixtures |
| 15 | `expected.json`, bound to the probe | expected-cases test |
| 16 | verifier classification | verifier fixtures |
| 17 | `q1_outcome` rule 1 | verifier fixture (candidate green, one control failed) |
| 18 | reading map; `misses[]` | expected-cases test (call sites); verifier fixtures |
| 19 | `if: always()` steps; job 2 | contract tests; workflow-steps test; rehearsal (hosted only for a real failure path) |
| 20 | no retry, no `continue-on-error` | contract test |
| 21 | evidence and verdict artifacts (owner point 1) | contract tests; rehearsal and acceptance run (hosted only) |
| 22 | upload exclusions; verifier excluded-content check | contract test; verifier fixture; every run |
| 23 | `record_environment.py`, `run-end.json`, verifier environment check | environment test; verifier fixture; acceptance run (hosted only for real values) |
| 24 | `retention-days: 90` | contract test |
| 25 | no edit to the three files | PR diff review; `source.json` tool-hash check on every run |
| 26 | the contract tests and their mutations, including the timeout-reserve contract (OA2) | mutation rows above |
| 27 | verifier tests | manual mutation run recorded in the PR |
| 28 | registrations; inventory | CI (`Test Inventory Drift`, full pytest, pyright, `Code Linting`) |
| 29 | `docs/E2E_TESTING.md` | review |
| 30 | `docs/E2E_TESTING.md` dispositions | review |
| 31 | PR text | review at step 6 |
| 32 | steps 8–10 | hosted only |
| 33 | `q1_outcome` (generic); the step-10 mapping to #918 and #921 for the acceptance candidate; steps 12, 14 | verifier fixtures; owner record |
| 34 | step 5 | owner authorizations |
| 35 | step 2 | process check before branch creation |
| 36 | `check_candidate.py` check 5 | candidate tests (dangling and local-only commits) |
| 37 | `docs/E2E_TESTING.md` trust boundary | review |
| 38 | `provenance` | verifier fixtures; acceptance run on `main` (hosted only) |
| 39 | step 13 | owner authorization |
| 40 | `docs/E2E_TESTING.md` investigation steps; steps 2, 11 | review; owner decisions |
| 41 | draft comment below | review; owner authorization |
| 42 | `browser_identity.cjs`; `DEBUG=pw:browser`; `run-end.json` re-hash; verifier | browser-identity tests; verifier fixtures; **hosted only** for the real path, hash and timing |
| 43 | `run-end.json`; `if: always()` upload with `if-no-files-found: error`; verifier `missing_files`; every step capped, with a protected reserve for steps 12–13 and job 2's steps 4–5 (OA2) | workflow-steps test; verifier fixtures; contract tests, including the timeout-reserve contract; **hosted only** for a real refusal (step 8) and a real timeout (step 5 variant, if authorized). The contract proves the budget arithmetic only; the timeout rehearsal is still the only proof that steps 12–13 run after a real step timeout on Windows |
| 44 | `expected.json` flags | expected-cases test |
| 45 | two jobs; step-8 outputs; `GITHUB_*` removal; verifier from the clean checkout | contract tests; workflow-steps test; rehearsal (hosted only) |
| OA1 (Gate 1 addition, F1-a with the tree condition) | `check_candidate.py` check 6; `CONTRAST_REF` through `env:`; no `cache-mode` key | candidate tests on the `--no-ff` fixture repo (first-parent, equal-tree merged head, moved-`main` merge, evil merge, intermediate commit); verifier fixtures for `not-on-main` and `merged-head-tree-differs`; contract tests; acceptance run on `main` (hosted only) |

### Draft correction comment for #921

*Draft, not posted. Posting needs separate owner authorization (criterion 41).*

> **Corrections after Gate 0 (2026-12-15)**
>
> Gate 0 for this issue is approved. The planning record will be committed with the implementation PR. These points correct or tighten the issue text:
>
> 1. The 20 incoming and 29 candidate cases come from the contrast probe in the workflow's own checkout, not from the two commits.
> 2. `comparison.json` keeps only `stock` cases, so it shows 26 keys. The three `legacy` candidate cases are only in `candidate/report.json`. Counts are checked from each side's `report.json`, and `comparison.json` is checked for agreement.
> 3. The Playwright version used is the one in the workflow checkout's lockfile, not the candidate's.
> 4. "The job completes for the two commits above, which supplies the evidence" is replaced by this rule:
>    - A green acceptance run, dispatched from `main`, supplies #918's evidence as a pass, subject to the comparison with the rehearsal. If the rehearsal disagrees on the same reading, #918 is not recorded as passing until the owner decides.
>    - A complete, valid run whose only failure is a genuine candidate contrast regression may count toward this issue's infrastructure goal, with the owner's approval. The workflow stays red, #918 is not recorded as passing, and the regression is tracked separately.
>    - A historical-control failure keeps the run red and starts a recorded investigation.
>    - A run that failed for infrastructure or evidence reasons is not a valid run.
>    - A contrast miss is never cleared by rerunning.
>    - Closing this issue needs the owner's explicit approval.
> 5. The tool records the Chromium version but does not enforce it. The CI check will verify and record the launched executable's path, SHA-256, version and revision.
> 6. The first run will also be the comparison's first on a hosted runner and in Chromium 160. One historical control measured 4.4929 against a must-stay-below line of 4.5 in installed Chrome 159. A historical-control failure with no candidate regression is a realistic first result.
> 7. `k62-diagnostic.cjs` asserts Playwright 1.61.0 and Chromium 149, so it cannot run on today's lockfile anywhere. Smart App Control is not why it has no run.
> 8. Both sides contain controls: 11 incoming cases must stay below 4.5:1, 9 must reach it, 3 candidate `legacy` cases must stay below it, and 6 candidate cases carry an embedded legacy control. A miss on an embedded control stops that case, so its later readings are not taken.
> 9. The historical comparison runs without `--assert-incoming`. That flag would judge 11 incoming controls as "must reach", which is expected to fail.

### Owner decisions at Gate 1 (2026-12-15)

The owner accepted points 1 and 3–7, each within its stated authorization boundary. Point 2 is superseded by OA1. The numbers below are the ones other sections cite.

1. **Criterion 21: two artifacts.** Accepted: "two artifacts, evidence and verdict, both kept 90 days; job 2's conclusion and summary are authoritative". This is a Gate 1 addition; Section 0's text is unchanged.
2. **Trust limit.** Superseded by OA1: check 6 for `main` runs (*Candidate check*) and the residual risks in *Trust design*. Decided under F1 below.
3. **One extra pinned-Chromium launch on the hosted runner**, before the comparison. Accepted. It never runs locally.
4. **Timeout rehearsal (T12).** Accepted. It still needs its own authorization (*Sequence*, step 5).
5. **Rerunning only the verdict job**, if job 1 finished and the verdict runner was lost. Accepted: allowed on the owner's word; not a rerun under the Q1 rule.
6. **A candidate regression found in an unfinished case (P3).** Accepted: for the acceptance candidate, such a run is red, #918 is not passing, the regression is tracked separately, and it does not count toward #921 by itself. The owner decides case by case.
7. **Evidence hold in `artifacts/INDEX.md` (P5).** Authorized, and done: the lead wrote the entry on 2026-12-15, under "Retained after cleanup".

At that first decision, nothing further was authorized: no implementation, branch, push, workflow run, PR, issue comment or diagnostic run. The final decisions below widen this to local work only.

### Final Gate 1 decisions (2026-12-15)

The owner approved Gate 1 with these final amendments.

- **F1. F1-a approved, with a tree condition (OA1).** On a `main` dispatch, the candidate must be a commit on `main`'s first-parent chain, or the second parent of any merge commit on that chain. That second parent is normally a merged pull request's final head, but a local merge pushed straight to `main` also qualifies; an octopus merge's third and later parents are refused (`not-on-main`). A second-parent candidate is eligible only when its tree equals that merge commit's tree; otherwise it is refused `merged-head-tree-differs`. First-parent commits are unaffected.
  - Astra and the lead confirmed that `e629a835…` and `6d0f899c` share the tree `026266d075c2e6b07383f9e69712a384c2940ddd` (2026-12-15).
  - The residual risks (a)–(d) in *Trust design* are accepted. The existing lint gates are kept. The `cache-mode: none` follow-up (DD3) stays.
  - F1-b, the plain ancestor rule, is **not chosen**.
  - Tests: the candidate-check contract cases on the `--no-ff` fixture repo, with *State transitions* rows and a verifier fixture for `merged-head-tree-differs`.
- **F2. Approved as proposed (OA2):** job 1 `timeout-minutes: 120`, job 2 `timeout-minutes: 30`, the reserve rule, the reserve contract and all six mutations. The 5-minute runner allowance is an engineering assumption, not a measured figure. It covers job set-up and the post-job action steps, and the timeout rehearsal and hosted runs are what test it.
- **F3. No further council review.** All mandatory implementation and final-head gates stay: the *Expected gates* reviewers on the final head after the suites, and Gate 2.
- **Authorized now:** create the implementation branch from current `main`, implement locally and verify locally, once #928's session releases the checkout. Preserve unrelated changes and the planning documents.
- **Still separately gated:** push, rehearsal branch, hosted execution, PR, merge, issue comment, Chromium diagnostic, issue closure.

### Gate 2 corrections (2026-12-16)

At Gate 2 the owner asked for changes before approval: "Failure classification — correct the known departures where reliably distinguishable. Avoid claiming a specific infrastructure cause when the available evidence cannot establish it. Align the unreachable-case classification with the approved requirements and add regression coverage." The owner added: "Preserve the approved Gate 1 architecture, trust boundary, timeout reserves, candidate eligibility rules and F1–F3 amendments. No scope expansion or additional council round."

The implementation changed as follows, and this plan now matches it (product-manager read `.github/workflows/contrast-check.yml` and `scripts/contrast_ci/verify.py`, 2026-12-16):
1. Step 13 has `id: upload`. Its outcome is job output `upload-outcome`, passed to the verdict step as `STAGE_UPLOAD`. The job outputs previously carried steps 1–12 only.
2. New infrastructure or execution conditions (*Verifier*, "Job-level causes"):
   - `evidence-upload-failed` when `STAGE_UPLOAD` is `failure`, or `cancelled` at its step limit;
   - `job-cancelled-or-timed-out`, which replaces `job-timeout` (no longer emitted), because a manual cancel looks the same as a timeout. It applies only when J (`needs.contrast-run.result`) is `cancelled`, or J is missing and a step is `cancelled`;
   - `job-result-unexplained`, "cause not established";
   - `runner-lost`, narrowed to the case where job outputs and evidence are both absent.
3. **A step cancelled at its own limit** (J present and not `cancelled`) is treated as not succeeding. The `tool` step goes through the timing rule, so a step-level tool timeout still yields `tool-timeout`. Any other step gets its own code with "cancelled at its step limit". A cancelled `check` step gives `setup-failed`, never `input-refused`. GitHub does not document whether a step that reaches its own `timeout-minutes` records `failure` or `cancelled`, so both are handled. Sequence step 5's expected `tool-timeout` holds under both, but only while job 1's result is not `cancelled`. If GitHub records a step timeout by cancelling the whole job, the verdict is `job-cancelled-or-timed-out` instead. The timeout rehearsal settles which happens.
4. **`input-refused` needs a readable refusal (R1).** It is emitted only when `input-check.json` is readable and says `ok: false`. If the `check` step failed and the record is missing, unreadable or duplicated, or does not say `ok: false`, the verdict is `setup-failed` for `check`, "cause not established", plus the evidence condition that applies. The script may have failed to start or to write its record.
5. A matched miss is historical when its reading is `embedded-legacy` or its side is incoming, otherwise a candidate regression, as the classification table says. `reading-not-expected` is kept.
6. `verdict.json` `stages` gains `upload`. `environment.json` drops its unused `details` block. The three scripts lose CLI options nobody passed.

Unchanged: the Gate 1 architecture, the trust boundary, the timeout reserves, the candidate eligibility rules (check 6 with the tree condition) and F1–F3. No further council round.

### Gate 2 decision (2026-12-16)

The owner approved Gate 2 on 2026-12-16 and accepted three exceptions as recommended:
1. **G2 is an equivalent mutation.** The one surviving verifier mutant drops `job == "success"` from the green rule. It is accepted as equivalent, and the redundant safety check stays. Criterion 27's final result is 171 of 172 mutants killed (`artifacts/issue-921/gate/CRITERION27_MUTATION_REPORT.md`).
2. **`job-cancelled-or-timed-out`** is accepted in place of Plan v2's `job-timeout`.
3. **Standalone candidate `legacy` cases.** The classification table is confirmed: a must-reach miss there is a candidate regression, as the table says. The alternative reading of criteria 16 and 44 is not applied.

The final full pytest run was not entirely green: 3 failures, 8707 passes and 8 skips. All three failures are in `tests/test_volume_fixture_timestamps.py` and come from the `logs/app.log` rotation race that #928 fixes. The owner acknowledged them under the existing approved plan.

Deferred by the owner, not done: the optional tightening items (R2, the step-8 cause split; S2, a stricter `input-refused`; S3/N3, identity-field checks; T1, a direct test of `main()`) and the cosmetic items from the unslop review.

- **Authorized now:** a local commit of the reviewed #921 changes, including this planning document.
- **Still separately gated:** push, PR creation, rehearsal branch, hosted execution, merge, issue updates and closure.

---

## Round 2 re-reads

*All three round-1 reviewers re-read Plan v2. They were resumed under the same agent IDs. The architecture reviewer was included because its inputs had changed. Each output is verbatim from `artifacts/issue-921/council/*-r2.md`; only heading levels were lowered. Line numbers in these outputs refer to the document before the final edits below.*

### architecture-reviewer, round 2 (agent `a1b18b3962bd251fa`)

**Verdict for Plan v2: Plan is sound.** A1–A4 are all resolved. The revision introduced one new problem, non-blocking: a trade-off sentence in owner point 2 gives the owner a wrong picture of what could close the cache gap (A2-1). None of the response-matrix rows conflicts with the source I checked.

#### Round 1 findings

- **A1 – resolved.**
  - The trust text now says candidate code can reach the runtime token, and through it the dispatching ref's Actions cache and this run's artifacts (Plan v2 *Trust design*, PLANNING.md:1514, :1524, :1528).
  - DD6 (:1433) makes job 2's conclusion and job summary the authoritative verdict. The "planted `contrast-verdict`" row is in *Failure handling* (:1674) and *State transitions* (:1761).
  - Owner point 2 (:1896–1898) states the risk to `main`'s cache. That sentence's trade-off is A2-1.
- **A2 – resolved.**
  - The edit is declared as a shared path in *Scope* (:1411) and *Artifacts* (:1701).
  - *Sequence* step 2 (:1714) checks the state of #902 P8(b), and the edit is kept to one row pointing to `docs/E2E_TESTING.md`.
  - Whichever of the two lands second carries the rebase. That is proportionate for a single row.
- **A3 – resolved, and the lead's correction is accurate.**
  - The preflight script does run on hosted `windows-2022` through the `worktree-windows` job (`ci.yml:988-998` first call, `:1016` tests). It runs there with `TEMP` redirected to `runner.temp` (`ci.yml:1008-1013`), because the validator rejects `~` short-name components (`preflight-worktree-environment.ps1:14`). The contrast tool's paths come from the checkout root, not `TEMP`, so that rejection does not apply.
  - New step 10 (:1452) runs before any candidate code, saves the reasons, and stops the run. This matches the script:
    - the approved root must exist (`:110`), and identity needs that existing root (`:45`);
    - the runtime and database paths are checked only for shape and containment, and missing entries are tolerated (`:24-27`, `:111-115`);
    - paths must be drive-qualified (`:7`).
  - The verifier's `preflight-refused` and `phase-setup-failed` codes cover the tool's own per-phase call, which loses its JSON (`run-contrast.py:91-96`).
- **A4 – resolved.** The anchor rule at :1550–1554 defines one `comparison-*` root, fixed phase and case locations, and codes for a missing, ambiguous or misplaced root. Each has a fixture (:1797).
  - One cosmetic point: :1553 says the workflow's own files "must each appear exactly once". For a run refused early, read that as "at most once". Absent files are already listed in `missing_files`, and both codes fall in the same evidence class, so no wrong result follows.

#### New finding

**A2-1. Non-blocking.** Plan v2 *Points for the owner* 2, the trade-off at PLANNING.md:1898, plus the route stated in *Trust design* :1514 and the boundary text :1528.
- **Problem:** The trade-off says "Closing that gap would mean running candidate code without any action after it, which leaves no way to upload evidence." Both halves are inaccurate.
  - Removing the later actions would not close the gap. On hosted Windows the steps run as an administrator, in the same account as the runner's worker process, which holds the runtime token for the whole job. Administrator-level candidate code can read it there whether or not any action runs afterwards. This is general knowledge of Actions, not tested, the same basis as the plan's own note.
  - The gap can be narrowed, which the sentence says cannot happen. For example, the tool step could run under a separate, unprivileged local account created in the job, and evidence would still be uploaded afterwards.
- **Concrete failure:** The owner decides point 2 on a trade-off that is wrong about which option is available and what it would protect. Criterion 37's published boundary would also name the actions as the only route to the token.
- **Fix:** Rewrite the trade-off:
  > Candidate code runs as the same administrator account as the runner, so it can reach the runtime token directly, not only through later actions. Removing actions would not close this. Running the tool under a separate unprivileged account would narrow it, at the cost of more workflow code. This plan does not propose that.

  In :1514 and :1528, change "Through those actions it can reach…" to "It can reach the run's runtime token (directly, and through the actions that run after it)…". The recommendation to accept, with Q4 reachability as the control, does not need to change.

#### Checked and sound in v2
- **Reading map:** it matches every `expectContrast(` call site at `contrast-probe.cjs:284, 307, 310, 432, 452, 454` and the line-555 assertion. `legacy.minimum` is set before that assertion (`:554-555`), so the value in owner point 6 / row 7 can be read.
- **Registration:** the explicit parametrize lists are now named (:1689). These are `test_release_workflow_contracts.py:1324` and `:1804`, beside `ALL_WORKFLOWS` (`:45`) and the census (`:419-468`).
- **Merging the re-hash into step 12:** this drops v1's job output for the post-run hash. That loses no protection, because v1's value was also produced after candidate code ran.
- **Timeout rule:** making the timeout rule follow the recorded `limit_minutes` (L4) is consistent with the 1-minute rehearsal variant and its hand check (:1721). `ci.yml` pushes trigger only on `main` and `develop` (`ci.yml:4-5`), so the binding test does not run on the throwaway branch, as the plan says.
- **Charter items 1–7 and 9:** still not applicable. The only shared paths are `e2e/CLAUDE.md`, which is declared, and `artifacts/INDEX.md`, which is gitignored and marked [A]. Committing `docs/contrast-ci/PLANNING.md` (L1) triggers no docs-inventory contract that I could find. The `docs/ai_workflow/*.md` glob in `test_agent_workflow_contracts.py:85` does not cover `docs/contrast-ci/`.

#### Could not check
- L6(b): neither historical commit reads `DEBUG`. That rests on the lead's `git grep` at `fe6e35de…` and `e629a835…`. I did not run git.
- Whether `actions/upload-artifact` v7 refuses a duplicate artifact name in the same run, which the "planted artifact makes job 2 red" row relies on. Platform behaviour.
- The runtime-token, cache-scope and administrator-account claims in A2-1. General knowledge, not tested.
- Whether `steps.<id>.outcome` is accepted in job outputs. The plan already defers this to actionlint, with a fallback.
- Whether the trimmed fixtures in `tests/fixtures/contrast_ci/` are scrubbed of absolute local paths in error stacks and `source.json`, which matters because the repository is public. The plan says they will be. Only the diff can show it.

**Plan is sound.**

### test-strategist, round 2 (agent `a60207496a8653919`)

**Verdict on Plan v2: approve. No finding blocks.** Plan v2 resolves my two blocking findings, T1 and T2, and every other round-1 finding is resolved or left to the owner as intended. I found five new issues in the revision. All are non-blocking test-design gaps, and each is a one- or two-line change to the plan. The gates in "Expected gates" (PLANNING.md:1804–1814) now match the change-type table: full pytest, `Code Linting`, `Type Check`, `Test Inventory Drift`, Workflow Lint, no E2E run, and the right reviewers.

#### Round-1 findings

| # | Status | Why |
|---|---|---|
| **T1** (blocking) | **Resolved** | `/verify-and-polish` is gone as the finishing gate, and "No E2E run" is stated (PLANNING.md:1806, :1813). That matches the CI-workflows row (QUALITY_GATE.md:109). No row that matches this change requires E2E. |
| **T2** (blocking) | **Resolved** | Three changes close it. The `error.stack` prefix is stripped before matching. Error fixtures are generated from the probe's own code. The green fixture is a trimmed copy of the real run. I re-checked all seven rows of the message table (PLANNING.md:1577–1585) against the probe: lines 284, 307, 310, 432, 452, 454 and 555, plus the message formats at :264–265. All match. The plan now uses `criteria`, the probe's own field name (:850). `--checkout-root` with CRLF and LF files built in `tmp_path` removes the Windows-vs-Ubuntu hash dependency. A wording point on that test is T2-5. |
| T3 | Resolved | `Code Linting` was added, and the file count is now correct: three modified and six new test files, plus one helper. |
| T4 | Resolved | A new test file was added, the verifier checks each field, and missing `ImageVersion` is a fixture (PLANNING.md:1802). |
| T5 | Resolved | The fixtures cover the timestamp prefix, a path with spaces and a hosted-style path. The path is read up to the first ` --`, and the test also reads the installed `browsers.json`. |
| T6 | Resolved | The line-847 key expression is evaluated from the probe source, and Node is called directly with no `skipif`. |
| T7 | Resolved | Every `expectContrast(` call site and the line-555 assertion are pinned against the reading map (PLANNING.md:1795). |
| T8 | Resolved | `--repo` with `git -C`, stripped `GIT_*` variables, `GIT_CEILING_DIRECTORIES`, a bare origin, and a case for a commit on a local branch only. |
| T9 | Resolved, through P1 | I accept the rejection of my proposed definition. "No infrastructure and no evidence class" would have marked a historical-control failure as eligible, which is wrong under Q1. The `provenance` and `q1_outcome` fields keep my three fixtures with the correct expected values (PLANNING.md:1799). |
| T10 | Resolved | `excluded-content-present` is checked on every run (PLANNING.md:1554), with a fixture. |
| T11 | Mostly resolved | Steps 11 and 12 now run under `pwsh` in a test. The test does not yet run them the way GitHub does, and step 10 is not covered: see T2-1. |
| T12 | Owner decision | This is owner point 4. The L4 recorded limit makes a 1-minute rehearsal read correctly as `tool-timeout`, and the boundary fixtures for both limits are consistent with it (PLANNING.md:1798). |

#### New findings

**T2-1 — non-blocking. The inline-step tests do not run the step text the way GitHub does, and step 10 is not tested.**
- **Where:** the `test_contrast_ci_workflow_steps.py` row (PLANNING.md:1793), workflow steps 10 and 11 (PLANNING.md:1452–1453).
- **What goes wrong:**
  - GitHub does not run a `shell: pwsh` step as plain text. It adds `$ErrorActionPreference = 'stop'` before the script and an `exit $LASTEXITCODE` line after it. A test that runs the bare text can pass while the step behaves differently on the runner.
  - The real tool writes Python tracebacks to stderr. A stand-in that only exits 3 never exercises how stderr behaves through `2>&1 | Tee-Object`.
  - Step 10 exists to keep the preflight's reasons (A3). But the preflight exits 1 when it refuses (`scripts/preflight-worktree-environment.ps1:125`). If step 10's text stops on that exit before saving the JSON, `run-preflight.json` is lost, which is exactly the A3 problem. No test covers step 10.
  - If the test sets no `GITHUB_*` variables in the parent environment first, "absent in the stand-in's environment" passes without proving anything.
- **Change:**
  - Run each step's text inside GitHub's wrapper, as a dot-sourced file.
  - Make the stand-in write to stderr before it exits 3.
  - Set the five `GITHUB_*` variables in the parent environment first.
  - Assert that the stand-in substitution replaced exactly one occurrence.
  - Add step 10, using a stand-in preflight that prints `ok:false` JSON and exits 1. Assert that `run-preflight.json` is written and the step exits nonzero.
  - No `skipif` for `pwsh`. The Ubuntu runner image includes `pwsh`.

**T2-2 — non-blocking. Nothing stops the browser-identity test from launching pinned Chromium on the owner's PC.**
- **Where:** `browser_identity.cjs` "exports its parsing and registry functions for tests" (PLANNING.md:1686), and the test row at PLANNING.md:1801.
- **What goes wrong:** if the script starts its launch when it is `require`d, then every local full-pytest run launches the headless shell that Smart App Control blocks. That breaks the owner's no-local-pinned-browser rule, and the never-retry protocol would then apply to every later run.
- **Change:** in the plan text, require a `require.main === module` guard. Have the test run Node with `PLAYWRIGHT_BROWSERS_PATH` set to an empty `tmp_path`, so an accidental launch fails at once with "Executable doesn't exist" instead of loading the real binary. Add a contract assertion that the guard is present.

**T2-3 — non-blocking. The phase-level fixtures are still hand-written.**
- **Where:** "Phase-level causes" (PLANNING.md:1589–1592), the fixtures for `phase-setup-failed`, `preflight-refused` and `phase-timeout` (PLANNING.md:1798).
- **What goes wrong:** the real outcome string is `str(CalledProcessError)` over the tool's argument list (`run-contrast.py:91–94`), or the text from `require` at :95. The timeout is a `subprocess.TimeoutExpired` traceback in `server.log`, from the limit at :162. A hand-written string can match the verifier's rule while the real string does not. The preflight refusal would then be labelled `phase-setup-failed`, not `preflight-refused`. That is a wrong label, though still red.
- **Change:**
  - Build the outcome string with `str(subprocess.CalledProcessError(1, [...]))`, using the same argument list as the tool.
  - Build the `server.log` line from a real `TimeoutExpired`.
  - Pin `preflight-worktree-environment.ps1`, `Workspace preflight failed` and `timeout=1200` in `run-contrast.py` from the expected-cases test.

**T2-4 — non-blocking. Some stage names and readings are not pinned by fixtures.**
- **Stages:** the job outputs export steps 3 and 5–11 (PLANNING.md:1459), and the `stages` schema omits checkout, `setup-python`, `setup-node` and `run-end` (PLANNING.md:1646–1647). But the failure table names `setup-failed` and an `install-failed` that names `setup-node` (PLANNING.md:1662, :1664). Only `run-end.json` can supply those outcomes, so steps 1, 2 and 4 need ids.
  - **Change:** add ids to steps 1, 2 and 4. Add fixtures in which `setup-node` fails and checkout fails, and assert the condition names the step.
- **Not-taken readings:** `not_taken` (P3, PLANNING.md:1587) has no fixture for which readings a case actually takes. Legacy and restored readings exist only where `embedded_control` is true. Without a fixture, the summary could report a control as "not taken" on a case that never has one, which distorts the partial-readings count D2 relies on.
  - **Change:** add an unselected-text miss on a candidate case with an embedded control and on one without. Assert each `not_taken` list.

**T2-5 — non-blocking. Fixture hygiene in a public repository, and test brittleness.**
- **Where:** `tests/fixtures/contrast_ci/` (PLANNING.md:1699) and the green-fixture row (PLANNING.md:1796).
- **What goes wrong:**
  - The trim is described only in prose. Any kept string, such as a console message or toast text, can still carry a drive-qualified path or the owner's user folder, and the repository is public.
  - "tmp_path files of known hashes" does not say how they become "known". If the test hashes the current probe files, then any future probe edit or Playwright bump (#603) turns this unrelated green test red.
- **Change:**
  - Add an assertion that no fixture file contains a drive-qualified path or `Users\`.
  - State that the test rewrites the recorded `tools`, `runner_lock_sha256` and `playwrightPackages` values in its copy, to match the `tmp_path` files it builds. The expected-cases test, not this fixture, is what binds the fixture to the live probe.

#### Gates (unchanged from round 1, now matching the plan)

- **pytest:** the nine targeted files, then full pytest.
- **e2e:** none.
- **Other:** `Code Linting`, pyright baseline diff, inventory regeneration, Workflow Lint on the PR.
- **Reviewers:** `code-reviewer`, `architecture-reviewer` and `unslop-reviewer` on the final head.
- **Fixtures:** no `tests/conftest.py` change.

#### Checked and found sound

- **L6(a), preflight requirements:** checked against the script. The approved root must exist (:110). Runtime and database paths are checked for shape and containment only (:111–115). Missing entries are tolerated (:24–27). Paths must be drive-qualified (:7). The script exits 1 when it refuses (:125).
- **P6, where the 1200 s timeout surfaces:** `TimeoutExpired` is raised in the `--serve-private` child, so the parent only sees its return code (`run-contrast.py:117–120`, :162). Text outcomes come only from what `materialize` catches at :236–237.
- **L5, counting launches:** counting only lines that contain `pw:browser` is consistent with `launchlog.txt`.
- **L4, timeout boundaries:** the fixtures at 29:44 / 29:45 and 0:44 / 0:45 match the "limit minus 15 s" rule.
- **Committing `docs/contrast-ci/PLANNING.md`:** no test or inventory scan picks up `docs/**` planning files.

#### Could not check

- How the hosted runner's `pwsh` version treats redirected native stderr under `$ErrorActionPreference = 'stop'`. T2-1 contains the risk but does not prove the runner's behaviour.
- Whether a step-level timeout on hosted Windows kills the tool's child processes (Python, Node, Chrome) before the upload runs. Only the timeout rehearsal shows this.
- The lead's `git grep` for `DEBUG` at both historical commits (L6(b)). I had no Git access.
- The token reach described in A1, and whether a re-run of job 2 alone can download attempt 1's artifact.

### product-risk-reviewer, round 2 (agent `a3bc90fdfff22655e`)

**Round 2 verdict: Plan respects product invariants.** P1, the only blocking finding, is resolved. P2–P6 are resolved too; P6 by the lead's correction, which is right. Plan v2 introduces three new problems. None blocks, but each would put a wrong label or a wrong state in a record, so they are worth fixing in the Plan v2 text before Gate 1 sign-off.

#### Round 1 findings

**P1 — Resolved.**
- *Verifier → Outputs* drops `acceptance_eligible` and splits it in two:
  - `provenance` depends only on the event and ref, which matches criterion 38.
  - `q1_outcome` applies the owner's Q1-C decision in order. Any historical-control failure wins first (rule 1). Rule 2 needs a candidate regression, no other class and every case finished, which matches the owner's "complete, valid run" wording. Unfinished runs fall to rule 3.
- Every rule has a fixture.
- Draft comment item 4 now says "green acceptance run, dispatched from `main`".
- One leftover from the text I suggested is P2-2 below.

**P2 — Resolved.**
- The plan strips the `AssertionError [ERR_ASSERTION]: ` prefix before matching.
- All seven reading-map rows match the source at `contrast-probe.cjs:284, 307, 310, 432, 452, 454, 555`, including the names and criteria.
- Error fixtures are generated from the probe's own `expectContrast` and line-555 assertion.
- The expected-cases test pins every call site.

**P3 — Resolved.**
- Readings after a throw are recorded as `not_taken`.
- A case with a miss never counts toward a candidate-side pass.
- The D2 limit ("at most 23 finished") is written into `docs/E2E_TESTING.md`.
- Treating an unfinished regression as rule 3 is correctly handed to the owner as point 6.

**P4 — Resolved in the Sequence (step 10).** The verifier output and the comment text do not carry it yet; see P2-2.

**P5 — Resolved.**
- Step 2 confirms the folder exists. I checked: it is there today.
- Step 2 also records the hold in `artifacts/INDEX.md`, which exists and is correctly marked [A].
- Public docs name it only as "the owner's retained installed-Chrome run".
- A side benefit: the trimmed green fixture commits the run's minimums, so the readings themselves survive even if the scratch copy goes (the PNGs do not). The fixture docstring should say the readings come from installed Chrome 159, not pinned Chromium, and are not a baseline.

**P6 — Resolved, and the correction is right.** My round-1 source claim was wrong:
- `materialize()` calls the `--serve-private` child with no timeout (`run-contrast.py:117-120`).
- The 1200 s `TimeoutExpired` is raised inside that child (`:162`).
- So the parent records exit code `1`, and the traceback goes to `server.log`.

Matching `TimeoutExpired` in `server.log` (`phase-timeout`) and quoting string outcomes (`phase-setup-failed`) covers both paths.

#### New findings

**P2-1 — The `rerun` field says "allowed" when the evidence is simply missing. Non-blocking.**
- **Where:** *Verifier → Outputs*, `rerun`: "allowed: no browser case started" when no phase has a `pw:browser <launching>` line and no `report.json` exists. *Failure handling* rows "Runner lost" and "Job 1 reaches 60 minutes" have "nothing" or "possibly nothing" as evidence.
- **Failure:**
  - A runner lost in the middle of the comparison leaves no artifact, so the rule prints "allowed: no browser case started" even though cases may have run.
  - The approved Q1 rule says a run cut off after cases started may be rerun "only on your word". The plan's own principle is "No absent file is read as a pass", and here an absent file is read as "nothing started".
  - The rule also ignores `case.json` files, which survive a kill even when `report.json` does not (see P2-3).
- **Fix:** Print "allowed" only on positive evidence that the tool step never started, for example the tool stage outcome `skipped` in `run-end.json` or the job outputs. Every other run gets "only on the owner's word", with "cause not established" when there is no evidence. Add a fixture for the no-evidence case.

**P2-2 — `q1_outcome` hard-codes #918 and #921, and rule 5 drops P4's caveat. Non-blocking.**
- **Where:** *Verifier → Outputs*, rules 1–5 ("#921 not met", "#918 not passing", "#918 pass"), and draft comment item 4.
- **Failure:**
  - The workflow is generic; Q4 says its main future use is unmerged PRs. So every future green dispatch from `main`, on any candidate, would print "#918 pass" in its job summary.
  - After #921 closes, every red run would still print "#921 not met".
  - For the acceptance run itself, rule 5 and comment item 4 call a green `main` run "#918 pass" with no mention of step 10. Under P4, #918 is not recorded as passing if the rehearsal disagrees.
- **Fix:** Keep issue numbers out of the verifier.
  - Make `q1_outcome` generic, for example "green; acceptance evidence for candidate `<oid>`" and "historical-control failure; Q7 investigation".
  - Map outcomes to #918 and #921 only in the step-10 record, and only when the candidate is `e629a835a9f2c8b07aab2559674d7f253c81d2c4`.
  - Add "subject to the comparison with the rehearsal" to comment item 4's first bullet.

**P2-3 — The phase-timeout row describes evidence that cannot exist. Non-blocking.**
- **Where:** *Failure handling*, "A phase hits the tool's 1200 s cap", which lists "partial report".
- **Source:**
  - On timeout, `subprocess.run` kills the Node probe (`run-contrast.py:161-162`).
  - The probe writes `report.json` only in `main()`'s `finally` (`contrast-probe.cjs:949-951`), which never runs after a kill.
  - The case in progress already has its folder (`:849`) but no `case.json`, because that is written in `scenario()`'s `finally` (`:902-905`).
- **Failure:** A fixture built as written ("partial report") tests a state that never happens. The real state is no `report.json`, a launched line in `browser.log`, and an empty case folder. That state goes untested, and in it the `report-missing` and `browser-launch-failed` rules in *Phase-level causes* also come into play.
- **Fix:** Change the row to "no `report.json`; `case.json` for finished cases only; one case folder without `case.json`". Build the `phase-timeout` fixture in that shape, and state that it also yields `report-missing`.

#### Checked and sound

- **No product-invariant drift.** No file under `utils/` or `routes/` changes, and no training calculation, schema, core workflow or backup contract is affected. Thresholds, criteria, the 20/29 totals and the three contrast files stay protected (Scope Out; the `source.json` hash check).
- **Local-first and privacy hold.** The upload exclusions are unchanged, and the verifier now also refuses `*.db`, `source.zip`, `source/` and `runtime/` in the evidence. The trimmed fixture drops absolute paths and POST bodies. Committing `PLANNING.md` (L1) follows existing practice: other planning docs under `docs/` already carry agent IDs.
- **Owner decisions are respected:**
  - Q1 rerun wording ("not cleared by a rerun") on rules 1–3.
  - Q7 amendments (step 11; no claim that Chromium 160 is the cause).
  - Q4 limited to remote branches and tags.
  - Every rollout action marked [A].
- **Terminology:** the four failure-class names are unchanged.

#### Could not check

- Whether job outputs survive a lost runner, which decides how reliable P2-1's fix can be (hosted behaviour).
- Whether a rerun of job 2 alone can download attempt 1's artifact. The plan already marks this as unproven.
- The text of issues #921 and #918, and the contents of `artifacts/INDEX.md` (I only confirmed it exists).
- The retained run's `case.json` contents, so I cannot say whether the trim keeps everything the verifier reads.

Files referenced:
- `d:\development\Hypertrophy-Toolbox-v3-main\docs\contrast-ci\PLANNING.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\contrast\run-contrast.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\e2e\scripts\contrast\contrast-probe.cjs`
- `d:\development\Hypertrophy-Toolbox-v3-main\artifacts\INDEX.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\artifacts\issue-888-impl\artifacts\design-736\step5-review\contrast-preparation\comparison-jgtfsn0o\comparison.json`

---

## Sign-off

Per `.claude/commands/council-plan.md` step 5. Its provenance line replaces the template's.

- [x] Gate 0 complete when required by planning size; otherwise marked not applicable. (2026-12-15, with amendments)
- [x] Every finding has a disposition. (Round 1: 28 rows; round 2: 10 rows, including the A4 cosmetic point; owner at Gate 1: 2 rows, OA1 and OA2. All 40 have a disposition, confirmed at Gate 1 on 2026-12-15.)
- [x] Provenance record complete — date, roles, model where known, resumed or fresh, and each agent ID or `not recorded`.
- [x] User approved Plan v2. (2026-12-15, with final amendments F1–F3)
- [x] Ready to implement. (Local only: branch from current `main`, implement and verify once #928 releases the checkout. Push and hosted steps are separately gated.)
- [x] Gate 2 approved (2026-12-16), with the three exceptions above; local commit authorized. Push and hosted steps are separately gated.

**Note on the final edits.** All three reviewers approved Plan v2 in round 2, and none of their findings blocks. The edits for the round-2 findings (A2-1, the A4 cosmetic point, T2-1 to T2-5, P2-1 to P2-3) and the fixture note from P5 were made after round 2. They were checked by the lead, not re-read by the council.

Amended 2026-12-15 for OA1 and OA2, then approved at Gate 1 the same day with final amendments F1–F3 (see *Final Gate 1 decisions*).
