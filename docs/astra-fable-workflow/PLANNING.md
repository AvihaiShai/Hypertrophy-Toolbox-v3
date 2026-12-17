# Planned PR — Astra and Fable consulting team, subagents and instructions

**Status** — Proposed on 2026-12-13. **Gate 0 approved 2026-12-13** (see the
Section 0 sign-off). **Gate 1 approved 2026-12-13 with ten amendments** (see
"Gate 1 approval and amendments"). Tracking issue
[#902](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902). This
document is packet P0; it shipped by its own PR from a branch off `main`, separate
from [#887](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/887), and
merged as PR [#903](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/903).
**P1 complete 2026-12-13**; its output is recorded in "Evidence — P1 offline
baseline and instruction audit". On 2026-12-13 the owner accepted P1's findings
in principle, with corrections, then gave final checkpoint approval the same day. The
Evidence ships by PR [#904](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/904);
no implementation packet starts until that PR is merged. Every
packet stops for owner review (Gate 2) before its commit. This brief covers a
future workflow refactor. No agent, instruction, permission or model selection
changes here. Codex drafted Section 0 and Fable reviewed it. From Gate 0 onward,
`product-manager` is the sole writer of this document. The council ran on
2026-12-13 with three reviewers and returned no blocking finding; Plan v2 is
written below.

## Section 0 — Requirements Brief

**Raw request** (verbatim)

> usign new astra model I'm thinking about revist and refactor the ai consulting team, sub agents, rules, instucation,, they should be much more smarter &  **efficient**  using astra & fable refactor.
> do not change them right now, i want it as a planned pr

### Problem

For a routine task, the owner should get a correct answer with minimal overhead.
For a consequential decision, the owner may ask for a second opinion or delegate
a specific choice to three voters. The written protocol covers only the first
case. The tools also make separate model choices for the lead, consultants and
subagents. The owner needs predictable routing, accurate reviewer instructions
and a way to judge the value of each extra call.

### What the current workflow does

Observed at `9182be30`. Recheck these facts against the implementation base.

| Surface | Current behavior | Why it matters |
|---|---|---|
| [Consult adapter](../../scripts/consult/consult.py) | The local interactive selections were `gpt-6.3-astra` and `fable`. The adapter explicitly requests `gpt-5.5` or `claude-haiku-4-5-20251001` by default and accepts a model override. | Evaluate both directions independently. An interactive selection proves neither CLI compatibility nor the model that answered. |
| [Consult protocol](../ai_workflow/CONSULT_PROTOCOL.md) and adapter | The protocol's 2026-08-13 host evidence references Codex CLI 0.135.0. The installed CLI reported 0.174.0 on 2026-12-13. The [Codex result reader](../../scripts/consult/consult.py#L775) returns unknown for the answering model and cost. | Recheck compatibility and containment separately. Keep unknowns visible. |
| [Agent charters](../../.claude/agents/) | Five workflow roles specify `model: inherit`. Five review charters omit the model field. | Distinguish the job, the tools it can use and the model assigned to it. A consult override does not configure a subagent. |
| [Agent roles, Phase 6](../agent_roles/PLANNING.md#phase-6--evaluation-charter-tuning-and-default-activation) | Reviewer changes require seeded evaluation. QA consolidation and default-manager activation have separate conditions. | Reuse this evaluation and retain the existing decision boundaries. |

**Consult history.** The local `artifacts/consult/consult-log.jsonl` records
the following requests through 2026-12-13.

| Date | Codex CLI | Requested model | Result |
|---|---|---|---|
| 2026-11-25 | 0.170.0 | `gpt-5.5` | The CLI rejected the default for the account in use. |
| 2026-11-25 | 0.170.0 | `gpt-6.2-astra` | Two successful requests |
| 2026-12-06–07 | 0.174.0 | `gpt-6.2-astra` | Eight successful requests |

The log contains no 0.174.0 run requesting `gpt-5.5` or `gpt-6.3-astra`.
The answering model and cost are unknown for all eight 0.174.0 successes.
These records establish that the requests completed. A rejected request
cannot serve as a speed or quality baseline. No fresh consult ran for this brief.

**Delegated decisions.** The issue records show three independent votes on a
specific owner-delegated choice. The second reviewer varied with the question.

| Evidence | Voters alongside `/consult` | Outcome |
|---|---|---|
| [#856](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/856#issuecomment-7463613584) | Architecture and product risk | 2–1 for client-side sorting, with the dissent explained |
| [#859](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/859#issuecomment-7464675660) | Architecture and product risk | 3–0 for a separate local reporting day |
| [#801](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/801#issuecomment-7468553526) | Architecture and test strategy | 3–0 on activation, 2–1 on proof method |
| [#819](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/819#issuecomment-7468583354) | Architecture and product risk | 3–0 on each design decision, with conditions |

The protocol treats a consult as advisory. The source of any panel mandate is
the owner's explicit delegation for that choice. Past votes confer no standing
authority. The proposed scope is A4 below.

**Subagent policy.** Claude's local project memory records the owner's
2026-11-27 direction to select Opus for every subagent under a Fable lead.
The ten charters alone do not express this instruction. Treat it as the baseline
unless the owner expressly reopens it. This concerns Claude subagents only.

### In scope

- Both directions of one-shot consultation and the proposed boundary between
  advice, a delegated panel decision and a required council review.
- All ten charters, their handoffs and tool boundaries. Identify duplicated
  work across planning, implementation, QA and review before proposing edits.
- The instruction path from [AGENTS.md](../../AGENTS.md) and
  [CLAUDE.md](../../CLAUDE.md) through the six [subsystem rules](../../.claude/rules/),
  commands, relevant skills and workflow guides. Identify conflicting guidance,
  repeated policy and context unrelated to the task.
- Evidence for each proposed change, including its current behavior, expected
  benefit, failure behavior and how to restore the previous behavior.

### Acceptance criteria

1. **Use the smallest team that covers the risk.** Given the same task in either
   client, when it is classified, both identify the same required gates, reviewers
   and next owner decision. The examples below must all pass.

   | Example | Expected outcome |
   |---|---|
   | Correct a typo in one product document | No consult, optional agent or test suite. |
   | Explain a fact available in a named source file | Cite the source directly. No second opinion. |
   | Assess a disputed planning trade-off with an explicitly requested second opinion | Ask the other model one focused question. Report the strongest counterexample, supporting location and effect on the decision. |
   | Propose changing effective-set calculations | Stop for Gate 0. After approval, retain all three independent council reviews and Gate 1. A consult satisfies none of them. |
   | A required reviewer times out, or the request says “max effort” | A failed review stays incomplete. Effort alone adds no agents, retries or approvals. |
   | Fable leads a task requiring subagents | Select Opus explicitly for each. If a dispatch method cannot honor the selection, report the limitation before incurring inherited Fable usage. |

2. **Make the model choice observable.** Given an authorized Astra or Fable
   consult, when it completes, distinguish requested model, observed answering
   model, CLI version, outcome, elapsed time and available usage or cost.
   Preserve unknown values. An unsupported alias, blocked host, mismatch or
   timeout produces an explicit limitation with no silent substitution, wider
   permissions or automatic retry. Report fixture and live results separately.

3. **Make disagreement useful.** Given conflicting advice, when the lead reports
   back, it checks the disputed claim against a source or reproducible example,
   records what changed and identifies any unresolved owner decision. A second
   model agreeing with the first is insufficient evidence. No recursive consults.

   **If A4 is accepted**, test both a 3–0 and a 2–1 panel. Record the exact
   delegation, question, options and reason for choosing the two relevant reviewers.
   All three voters independently read the same evidence before seeing other
   votes. Report each vote, conditions, dissent and resolution per question.
   A missing vote, no majority or a choice outside the mandate returns to the
   owner. No substitute voter or automatic rerun. A vote grants no execution,
   settings, merge or gate approval and fills no required review slot.

4. **Reduce repeated work.** Given a handoff, the recipient reads the approved
   artifact directly and receives only the task, relevant scope, constraints and
   expected evidence alongside its path. Each shared rule has one canonical
   owner. Test that both clients can find the relevant rule and that unrelated
   guidance stays out of the handoff.
   Preserve mandatory local tool restrictions and independent review.

   Measure instructions, repeated text, calls and time spent recording agent IDs
   and resuming agents in [council-plan](../../.claude/commands/council-plan.md)
   and [product-manager](../../.claude/agents/product-manager.md). Compare the
   existing process with a shorter record on successful resume, failed resume
   and missing-ID cases. Report which evidence a reader could reconstruct and
   what would be lost. Existing requirements apply pending an explicit decision.

5. **Prove quality before changing defaults.** Given identical seeded cases for
   each affected reviewer, compare current and revised instructions while holding
   the permitted model fixed. Evaluate Astra and Fable as leads or consultants
   separately from subagent assignments. Include clean controls and cases
   where a superficially plausible answer is wrong. Require
   every seeded blocker caught, no increase in false blockers, correct routing
   on every case and zero tool or approval boundary violations. Report misses
   by role. Keep the current assignment where evidence is insufficient.

6. **Show the efficiency gain.** Given the same frozen tasks and source revision,
   report calls, repeated handoff text, total input tokens where available,
   elapsed time and observed cost per task, including failures. Separate routine
   work, one-shot consults and panels. Compare paired runs using the same tools
   and limits against the target in A3. Report missing data as unknown
   and keep quality results alongside savings.

7. **Preserve safe failure behavior.** Given a forbidden input, malformed response,
   unavailable model or interrupted review, when exercised offline through the
   [consult fixtures](../../tests/test_consult_adapter.py) and
   [workflow contracts](../../tests/test_agent_workflow_contracts.py), the existing
   privacy, read-only, audit and approval boundaries hold. No live calls in CI.
   Future changes follow the union of [quality gates](../ai_workflow/QUALITY_GATE.md)
   and applicable [agent rollout requirements](../agent_roles/PLANNING.md).

8. **Verify all ten charters.** For every cited file, symbol, line range and
   workflow rule, record whether the reference resolves and supports the claim.
   Require ten charters accounted for and zero unresolved instructions presented
   as current. Two confirmed examples in [code-reviewer](../../.claude/agents/code-reviewer.md)
   at `9182be30` are the validators cited at `routes/filters.py:142–149`, now
   [in filter_registry.py](../../utils/filter_registry.py#L67) at lines 67 and 72,
   and `DatabaseHandler` cited at line 200, now at
   [database.py line 290](../../utils/database.py#L290). Prefer stable symbol
   names in standing instructions and exact locations in individual findings.

### Evaluation budget

**Current authorization is zero live evaluation calls, $0 and zero live evaluation
tokens.** Use existing records and offline fixtures for compatibility and routing
checks. Neither establishes model quality.

**Sizing evidence.** Six completed Opus council reviews on 2026-12-13 covered
two cases each for architecture, product risk and test strategy. Local usage
records, counted once per unique assistant message ID, show the following.

| Measure | Six observed reviews | Two passes at the same usage |
|---|---:|---:|
| New input, cache writes and output | 865,795 tokens | 1,731,590 tokens |
| Cache reads | 13,096,312 tokens | 26,192,624 tokens |
| Sum of individual durations | About 22 minutes | About 44 minutes |

The second column of figures is a projection for comparing current and revised
instructions on the same cases. Individual reviews took 99–425 seconds and
used 13–39 model requests each. A single reviewer assignment spans many requests.

**Proposed pilot under A5.** Apply these limits across both providers, including
failed attempts. Stop at the first applicable limit.

- **12 assignments and 60 minutes of wall-clock time** for the entire pilot.
  Count each reviewer launch, separate consult or other evaluated participant
  as one assignment. Count retries and nested assignments separately. Retain
  shorter existing timeouts. Use Opus for Claude subagents.
- **2,000,000 metered tokens** for new input, cache writes and output combined.
  Report cache reads separately and include them in A3's total input comparison.
  Check remaining usage before each assignment and stop further dispatches on
  reaching the threshold. Usage reported only after completion can overshoot it.
- **When accounting is incomplete**, enforce the assignment and elapsed-time
  limits even if cost or tokens are unavailable. Record missing figures as
  unknown and continue counting any available usage. Report comparable quality
  and timing results. Leave unsupported savings claims unverified. No automatic
  extension, paid fallback or change to existing provider spending controls.

Prefer complete pairs of current and revised runs. Allocate any consults within
the same limits by reducing the number of reviewer pairs. Report results by
case and role. Apply criteria 5–6 to each proposed change independently so an
untested role cannot qualify by association or block an unrelated correction.
Gate 0 can approve the proposed limits. Live evaluation still requires explicit
authorization for the cases, models and data sent.

**Calculation surface** — none. Calculation changes above are hypothetical routing cases.

### Out of scope

Application changes, real training data, user-level settings, automatic paid
consults, new permissions, performing any role merge or removal (evaluating one
is in scope under amended A2), default-manager activation, and the
deferred [multi-step orchestration mechanisms](../ai_workflow/CROSS_MODEL_ORCHESTRATION_PLAN.md).
This brief authorizes no live evaluation, implementation, publication or merge.

### Assumptions and owner decisions

- ⚠️ **A1** — Use the active client as lead. When a second opinion is warranted
  and authorized, Codex asks Fable or Claude asks Astra. Neither model receives
  a permanent role until comparative evidence supports it.
- ⚠️ **A2** — Keep existing agent responsibilities. Prefer narrower assignments
  and shorter handoffs over adding roles or consolidating independent reviewers.
  **Amended at Gate 0 (2026-12-13):** the review also evaluates whether to merge
  or retire any of the ten roles. Evaluating is in scope; any actual role change,
  including consolidating independent reviewers, needs separate owner approval.
  The two sentences above are the original A2, kept for the audit trail.
- ⚠️ **A3** — Define meaningful savings as at least 20% lower median total input
  tokens per task on the context-heavy cases, with no increase in median elapsed
  time or measured spend in each task group. Count all participants. If usage
  is unavailable, report text size separately and leave the token target unverified.
  This is a proposed target, not a measured result.
- ⚠️ **A4** — Include a three-voter panel only for a choice the owner explicitly
  delegates. Ordinary second opinions remain advisory.
- ⚠️ **A5** — The proposed pilot allows 12 assignments in 60 minutes, with a
  2 million token stopping threshold where usage is available. The assignment
  and time limits always apply. These limits cannot guarantee a dollar total.

**Gate 0 disposition (2026-12-13):** A1, A3, A4 and A5 accepted as written;
A2 amended as marked above. Accepting A5's limits authorizes no live run.

**Open questions for the owner** — each answered at Gate 0, 2026-12-13

- Should Codex continue maintaining this brief with Fable as independent
  reviewer, or should the roles change?
  **Answer:** `product-manager` is the sole planning document writer. (The
  recommendation had been "Codex maintains it; Fable reviews independently";
  the owner overrode it in the approval.)
- Should both clients remain leads as in A1, or should Astra lead by default?
  **Answer:** the active client leads (A1).
- Should the PR cover delegated panels under A4 or only one-shot consultation?
  **Answer:** delegated panels are in scope, only for choices the owner
  explicitly delegates (A4).
- Keep the Opus rule as recorded, or open a separate review of that policy?
  **Answer:** keep it.
- Should the review retain all ten roles under A2 or also evaluate whether
  to merge or retire any? Any actual role change would need separate approval.
  **Answer:** also evaluate merging or retiring; any actual role change needs
  separate owner approval (A2 amended).
- Accept the A5 pilot ceiling, revise it or keep evaluation entirely offline?
  **Answer:** accept (A5).
- Is the A3 target appropriate, or should faster completion take priority over
  reducing input tokens? Quality and required reviews stay fixed in either case.
  **Answer:** accept as a target (A3).

### Section 0 sign-off — GATE 0

Owner approval, given to the primary Claude session on 2026-12-13 and recorded
verbatim as that session supplied it:

> Approve Gate 0 with the recommended decisions above, including evaluating role consolidation under A2. Follow the existing repository workflow with product-manager as the sole planning document writer. Proceed through Plan v1, council review, response matrix and Plan v2. Stop at Gate 1 for my approval. No implementation, live evaluation, commits or publication yet. Keep this work separate from #887.

"The recommended decisions above" is the primary session's seven-row decision
table, recorded as the answers beside each open question; the document-owner
row was overridden in the same approval.

- [x] Owner confirms the acceptance criteria match the request. (2026-12-13)
- [x] Owner reviews and accepts or corrects A1–A5. (2026-12-13; A2 amended)
- [x] Owner resolves the open questions. (2026-12-13)

This is a [large workflow change](../ai_workflow/QUALITY_GATE.md#plan-stage-routing).
After Gate 0, the [council process](../../.claude/commands/council-plan.md) and
Gate 1 apply before implementation.

---

## Plan v1

**Goal**: The owner gets predictable routing, observable model choices and
accurate agent instructions across Claude Code and Codex, delivered as small,
separately reviewable pull requests, and changes a default only after evidence.

**Scope**
- **In**: an offline baseline audit; charter reference corrections; consult
  adapter observability; routing, consult, panel and handoff text; a seeded
  evaluation corpus and an authorized pilot; model-selection policy PRs; an
  evaluation of role merge or retirement (A2 as amended).
- **Out**: everything in Section 0's Out of scope; performing a role change;
  `.claude/settings.json`; default-manager activation; `$orchestrate`; any live
  call without explicit authorization of cases, models and data; the
  hook-enforced provenance candidate in
  [agent roles](../agent_roles/PLANNING.md) ("Phase 6 evaluation candidate —
  hook-enforced Agent-provenance stamping"), which stays deferred.

**Facts this plan builds on** (measured at `9182be30` by the primary session or
on re-read today; each packet re-checks them on its own base)
- `DEFAULT_CODEX_MODEL = "gpt-5.5"` and `DEFAULT_CLAUDE_MODEL =
  "claude-haiku-4-5-20251001"` in `scripts/consult/consult.py`.
  `extract_codex_result` returns `None` for both cost and answering model;
  `extract_claude_result` reads the answering model from `modelUsage`.
- `build_claude_argv` disallows `Task`, `Bash` and `PowerShell`, so a Claude
  callee cannot start another consult; a Codex callee runs under `-s read-only`.
- Five charters declare `model: inherit`; the five reviewer charters declare none.
- Stale references: `code-reviewer.md` cites validators at `routes/filters.py:142-149`
  (they are `validate_table_name` / `validate_column_name` in
  `utils/filter_registry.py`) and `DatabaseHandler` at `utils/database.py:200`.
  `architecture-reviewer.md` cites `utils/database.py:185` and `:414`; today
  `class DatabaseHandler` and its `__enter__` / `__exit__` sit at 290, 522 and 525.
- Adding or deleting a file under `.claude/commands/`, `.claude/agents/`,
  `.claude/rules/` or `docs/ai_workflow/` trips `Test Inventory Drift`
  ([QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md), "What trips `Test
  Inventory Drift`"); in-place edits do not. This plan creates and deletes no
  file in those directories.
- The archived consult history's "Gate routing for a future adapter change"
  routes a `consult.py` change to `tests/test_consult_adapter.py`,
  `code-reviewer` and the repo-wide pyright baseline diff, to be re-derived, not
  copied. Local consult log (gitignored, a local record only): `gpt-5.5` failed
  on codex-cli 0.166.0 and 0.170.0; `gpt-6.2-astra` succeeded 3 times on 0.170.0
  and 8 times on 0.174.0; 36 of 53 parseable records requested the Haiku default.

**Owner decisions this plan respects** (recorded outside the repository)
- **2026-11-27** — under a Fable lead, every Claude subagent is dispatched on
  Opus, never inherited Fable. Kept at Gate 0.
- **2026-11-13 (PR #677)** — policy changes (an agent's `model:`, permissions,
  hooks, MCP entries, `.claude/settings.json`) ship separately from instruction
  text corrections, each with its own rationale. Hence P2/P4 (text) and P6 (policy).
- **2026-11-10** — keep process proportional: checks scale with what a mistake
  could destroy; no amendment chains.

**Artifacts**
| Path | Change | Packet | Notes |
|---|---|---|---|
| `docs/astra-fable-workflow/PLANNING.md` | modify | P0, P1, P5 | This plan; P1 and P5 append Evidence. Not a globbed surface. |
| `.claude/agents/code-reviewer.md`, `architecture-reviewer.md` | modify | P2 | Stable symbol names replace line numbers. Other charters only where P1 finds an unresolved reference. |
| `scripts/consult/consult.py` | modify | P3, P6a | P3: observability, no default change. P6a: `DEFAULT_*_MODEL` only. |
| `tests/fixtures/consult/fake_cli.py` | modify | P3 | Emulate a rejected alias, a different answering model and reported usage. |
| `tests/test_consult_adapter.py` | modify | P3, P6a | New fixture cases; see State transitions. |
| `tests/test_agent_workflow_contracts.py` | modify | P2, P4 | Contract that cited paths in the ten charters exist; consult and effort invariants. |
| `docs/test_inventory/TEST_INVENTORY.{json,md}` | regenerate | P2, P3, P4, P6a | Whenever a pytest node is added; never hand-edited. |
| `docs/ai_workflow/QUALITY_GATE.md` | modify | P4 | Section 0 criterion 1's six routing examples, under "Plan-stage routing". |
| `docs/ai_workflow/CONSULT_PROTOCOL.md` | modify | P3, P4 | P3: new record fields, refreshed host evidence. P4: both directions named for Astra and Fable; disagreement handling; delegated panel section (A4). |
| `docs/ai_workflow/AUTONOMY.md` | modify | P4 | "Workflow roles": the handoff contract (path plus task, scope, constraints, expected evidence). |
| `.claude/commands/consult.md`, `AGENTS.md` | modify | P4 | Pointers to the canonical rules for each client; no restated policy. |
| `.claude/commands/council-plan.md`, `.claude/agents/product-manager.md`, `manager.md` | modify | P4 | Only if the owner adopts a shorter provenance record after P1. |
| `.claude/agents/*.md` frontmatter `model:`; `CLAUDE.md` | modify | P6b | Policy PR: Opus rule and any charter model change, after P5 evidence. |

**Effort**: L · **Owner**: `product-manager` (this document); `senior-developer`
(P2–P4, P6); the primary session runs P1 reads and, if authorized, P5 · **Depends
on**: Gate 1; P5 also needs a separate explicit authorization. No GitHub issue
exists yet.

**Sequence** (one PR per packet, each on its own branch from `main`, never #887)
- **P0 — Plan PR.** Commit this document after Gate 1. Product-docs row: no gates.
- **P1 — Offline baseline (no PR; Evidence here).** (a) Resolve every cited
  file, symbol, line range and rule in all ten charters. (b) Map the instruction
  path AGENTS.md → CLAUDE.md → six rules → commands → workflow guides; name one
  canonical owner per shared rule and every duplicate. (c) Measure instructions,
  repeated text and steps spent on agent IDs and resumes in `council-plan.md`
  and `product-manager.md`; replay successful resume, failed resume and missing
  ID on existing council records with the current and a shorter record; list
  what a reader could reconstruct and what would be lost. (d) Role merge or
  retirement evaluation for all ten roles, using the agent-roles Phase 6
  criterion ("evidence over ≥2 features"); recommendations only.
- **P2 — Charter references (text PR).** Correct what P1(a) found; prefer symbol
  names. Add one contract that cited repository paths in the ten charters exist.
- **P3 — Consult observability (code PR).** Record requested model, observed
  answering model, CLI version, outcome, elapsed time and usage or cost, keeping
  unknown as `null`. Read the Codex answering model and usage only from a field
  the installed CLI provably emits (checked offline with `--help` and fixtures);
  otherwise stays unknown. A rejected alias, mismatch, blocked host or timeout
  yields an explicit limitation with no substitution, widened flags or retry.
  The wire schema stays unchanged; new fields go in the record and log allowlist.
- **P4 — Routing, consult, panel and handoff text (text PR).** Place criterion
  1's examples, criterion 3's disagreement rule, the A4 panel procedure and the
  handoff contract in their single canonical homes; other files point to them.
  Shorten provenance text only on an explicit owner decision after P1(c).
- **P5 — Seeded corpus and pilot (no code; Evidence here).** Offline first:
  seeded cases per affected reviewer, clean controls and plausible-but-wrong
  cases, no real training data. Then, only on explicit authorization of cases,
  models and data, run paired current-vs-revised instructions within A5
  (12 assignments, 60 minutes, 2,000,000 metered tokens), Opus for Claude
  subagents. Optionally run live cross-client classification and one 3–0 and one
  2–1 panel inside the same limits.
- **P6 — Model-selection policy (policy PRs, separate).** **P6a**: consult
  defaults, rationale from P3's records. **P6b**: the Opus rule in tracked text
  and any charter `model:` change, only for a role whose P5 result passes
  criterion 5; otherwise the current assignment stays.
- **P7 — Role change (conditional, outside this plan's approval).** Only if P1(d)
  or P5 supports one and the owner approves it separately. Deleting a charter
  trips `Test Inventory Drift` and changes the `manager` allowlist.

**Acceptance criteria → packet**
| AC | Delivered by | Checked by |
|---|---|---|
| 1 Smallest team | P4 text; P6b Opus rule | Offline tabletop: each of the six examples resolves to exactly one outcome from both AGENTS.md and CLAUDE.md entry paths; contract for "effort adds no agents" and "a consult fills no gate or reviewer"; live cross-client classification only in P5 |
| 2 Model choice observable | P3 | Fixture cases in `tests/test_consult_adapter.py`; fixture and live results reported separately |
| 3 Disagreement useful | P4; panel in P4 + P5 | Tabletop replay of #856 (2–1) and #859 (3–0) through the written panel procedure; missing-vote and out-of-mandate rows below; live panels only in P5 |
| 4 Reduce repeated work | P1(b)(c), P4 | P1 measurement tables; both-client lookup trace; handoff contains path, task, scope, constraints, evidence and nothing else |
| 5 Quality before defaults | P5, gating P6b | Every seeded blocker caught, no added false blockers, correct routing, zero boundary violations, misses by role |
| 6 Efficiency gain | P5 | Per-task calls, repeated text, input tokens, elapsed time, cost, failures included, by task group, against A3; unknowns stay unknown |
| 7 Safe failure | P2, P3, P4 | `tests/test_consult_adapter.py` and `tests/test_agent_workflow_contracts.py` pass offline; no live call in CI |
| 8 Ten charters verified | P1(a), P2 | Ten-row audit table, every reference resolved or corrected; new path-existence contract |

**State transitions**
| Start state → event | Expected result | Test |
|---|---|---|
| Consult running → child times out or exits non-zero | Status `timeout`/`error`; record and one log line written; no retry; lead reports the limitation and decides without it | `test_timeout_terminates_the_owned_child_and_leaves_bystanders_alone`, `test_nonzero_exit_is_reported_with_the_child_stderr`; P3 adds a single-spawn assertion |
| Consult requested → CLI rejects the model alias | Typed error naming the requested model; no other model tried | P3 new fixture case |
| Model X requested → model Y answers | Record keeps both; flagged as a limitation; answer stays advisory | `test_record_reports_the_model_that_answered_not_the_one_requested` plus P3 limitation assertion |
| Codex answers → answering model or usage absent | `null` recorded, never copied from the request | P3 new case on `extract_codex_result` |
| Consult → `needs_input` | Terminal; a new consult only by the lead's choice; the callee cannot consult | `test_needs_input_is_terminal_and_spawns_no_second_child`, `test_claude_callee_is_confined_by_flags_not_prose` |
| Council → a required reviewer fails or does not return | Review incomplete, never "no findings"; rerun that reviewer only; no Gate 1 sign-off meanwhile | P4 tabletop against `council-plan.md` "Failure handling" |
| `product-manager` resume fails, ID recorded | Fresh PM stamps the recorded ID, resumed `no`, gap scoped to continuity | P1(c) replay |
| Plan v1 PM ID never recorded | `unknown — not recorded`, resumed `no`, gap covers ID and continuity | P1(c) replay |
| Delegated panel → 2–1 within the mandate | Majority, conditions and dissent reported per question; grants no execution, merge or gate | P4 tabletop (#856); P5 live if authorized |
| Delegated panel → a voter fails, no majority, or answer outside the mandate | Returns to the owner; no substitute voter, no rerun | P4 tabletop |
| Fable lead → dispatch path cannot honor Opus | Limitation reported before any dispatch; nothing runs on inherited Fable | P5 dry-run; P6b text |
| Request says "max effort" | No added agents, retries or approvals | P4 tabletop; P4 contract |
| Pilot → a limit is reached mid-pair | No further dispatch; the incomplete pair is reported as incomplete; no extension | P5 run log |
| Revised charter or text → reverted to the previous version | Exact prior text restored from Git; contracts pass on both; P5 results for the revision marked superseded | `tests/test_agent_workflow_contracts.py` on the revert; rollback note in each PR |

**Expected gates** (proposed; `test-strategist` re-derives from QUALITY_GATE.md)
- pytest: P2 and P4 `tests/test_agent_workflow_contracts.py`; P3 and P6a
  `tests/test_consult_adapter.py` and `tests/test_agent_workflow_contracts.py`;
  regenerate the test inventory when nodes change.
- e2e: none; no template, JS, CSS or route surface.
- other: P3 and P6a repo-wide pyright baseline diff; `code-reviewer` on every PR
  (AI-workflow and Tooling/scripts rows), plus `architecture-reviewer` on P3 if
  either argument-vector builder changes; manual dry-run on P2, P4 and P6b.
  Owner Gate 2 on every PR before commit or merge.

**Open items for Gate 1** (owner decisions; not resolved here)
1. P6a timing and values: change the rejected `gpt-5.5` Codex default before P5,
   and to which model; keep or change the Claude default.
2. Whether P3 may run one live smoke per direction after an argument-vector
   change, counted within A5, or stay fixtures-only.
3. Whether the seeded corpus is tracked (reviewable, in the public repo) or kept
   under gitignored `artifacts/`.
4. Whether codifying the Opus rule in tracked text belongs in policy PR P6b
   (proposed) or text PR P4.
5. Whether to open a GitHub issue to own this work, and when P0 is committed.
6. Live P5 runs need their own authorization of cases, models and data; Gate 1
   approval does not grant it.

---

## Agent provenance

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `ab30ba5a95ccc8ccd` | Author of the Gate 0 record and Plan v1. Section 0 was drafted by a Codex session. |
| `product-manager` — response matrix + Plan v2 | `ab30ba5a95ccc8ccd` | Author of the matrix and Plan v2; same agent as Plan v1. |
| `architecture-reviewer` | `a16064029b179582e` | Step 2 reviewer. |
| `test-strategist` | `a9af98a06740678fd` | Step 2 reviewer. |
| `product-risk-reviewer` | `a298c0987cafca7f2` | Step 2 reviewer. |

All four agents ran on Opus under a Fable lead.

**Same product-manager resumed for the matrix + Plan v2?** `yes` (resumed via
`SendMessage` to the Plan v1 agent ID).

**Evidence gap**
> none

---

## Reviewer findings

### architecture-reviewer (agent `a16064029b179582e`)

**Verdict: Needs revision.** Nothing here is blocking. Seven findings are should-fix and two are notes. I checked them against `scripts/consult/consult.py`, `tests/test_consult_adapter.py`, `tests/test_agent_workflow_contracts.py`, `docs/ai_workflow/QUALITY_GATE.md`, `AGENTS.md` and `utils/database.py`. The plan's stated facts check out: the defaults sit at `consult.py:66-67`, `DatabaseHandler` is at lines 290/522/525, and the five `model: inherit` charters are as described.

1. **should-fix**: Artifacts row for `PLANNING.md` (P1, P5) and the Owner line. At Gate 0 the owner made `product-manager` the sole writer of this document. The plan has the primary session running P1 and P5, and "P1 and P5 append Evidence", without saying who writes it. **Change:** the primary session returns its P1/P5 output, and `product-manager` writes the Evidence sections.

2. **should-fix**: P3 "mismatch". `consult.py:739-740` stores the answering model as the sorted, comma-joined keys of `modelUsage`. A run that bills more than one model, or a request made by alias, would be flagged as a mismatch when nothing went wrong. **Change:** define three outcomes: `match`, `mismatch` (only when a full requested ID is absent from the answered set) and `unverified`. Name the record field, and say whether it reaches the log line (`consult.py:423-434`) and the exit code.

3. **should-fix**: P3, the Codex answering model. `--help` and fixtures we write ourselves cannot prove what a field means. A config or session event whose `model` repeats the request would record the requested model as the one that answered, which is a wrong result. Adding `--json` would also change `build_codex_argv` (`consult.py:699-714`) and stdout, and stdout is capped by `max_output_bytes` (`consult.py:906`). Successful consults could then fail as `output_limit_exceeded`. **Change:** take the field from real captured output, either existing `raw.stdout` records or open item 2's smoke run. Otherwise the value stays `null`. If `--json` is adopted, it is an explicit P3 decision with a re-derived output cap, reviewed by `architecture-reviewer`.

4. **should-fix**: P3, record and log contracts. The record carries `schema_version: 1` (`consult.py:404`), and the log line has no version at all (`consult.py:423`). Once usage fields are added, a pre-P3 log line will look the same as a line where usage is unknown. That would skew any criterion 6 aggregation over the 53 existing lines. **Change:** bump the record to version 2 and add `schema_version` to the log line. Coerce usage values to numbers before logging: they come from the child, and the log is an allowlist with no callee free text (`tests/test_consult_adapter.py:826-851`). Also name the actual change: requested model, answered model, CLI version, status, duration and cost are already recorded (`consult.py:842-848`, `397`).

5. **should-fix**: P6b and the criterion 1 mapping. "Only for a role whose P5 result passes criterion 5" reads as applying to the Opus rule as well. The owner settled that rule at Gate 0, and P5 has no authorization, so criterion 1's Opus example might never be delivered. **Change:** codifying the Opus rule is unconditional (in P6b or P4, per open item 4). Only charter `model:` changes wait for P5.

6. **should-fix**: P4 canonical homes. The effort rule lives only in root `CLAUDE.md` §3 ("Reasoning effort is not agent authorization"), and `AGENTS.md` has no counterpart. P4 adds a "max effort" example to `QUALITY_GATE.md` but lists no `CLAUDE.md` edit, so the rule either gains a second home or stays out of Codex's reach. **Change:** name the canonical home. Either `CLAUDE.md` §3 with an `AGENTS.md` pointer, or move it and declare the `CLAUDE.md` edit in P4 as a shared-state change.

7. **should-fix**: P5, where the revised instructions live. Any `.md` file in `.claude/agents/` becomes an agent that can be dispatched, including `*.local.md`, which is not gitignored (`tests/test_agent_workflow_contracts.py:514-516`). Such a file also enters the hook-registration contract (`:510-538`) and, if committed, trips `Test Inventory Drift`. **Change:** keep revised charter variants under `artifacts/` and pass them in the prompt. Under open item 3, a tracked corpus must stay out of the four globbed directories.

8. **note**: the P2 contract.
   - Build the charter list with `committed_markdown(AGENTS.glob("*.md"))` rather than a fixed ten, so P7 does not break it.
   - Define the extraction rule so placeholders such as `routes/X.py` and `docs/<feature>/PLANNING.md` in `architecture-reviewer.md` are excluded.
   - A path-only contract cannot check line ranges. State that criterion 8's line part is covered only by P1(a), and put the legacy-exception line citations in that charter into P2's scope.

9. **note**: two coupling checks came back clean.
   - The defaults appear only at `consult.py:66-67`, so P6a has a single site.
   - The log-key assertion is a subset check (`tests/test_consult_adapter.py:942`), so new log fields will not break it.

### test-strategist (agent `a9af98a06740678fd`)

**Verdict:** For every packet the targeted gates are enough once findings 1–3 and 6 are fixed. No finding blocks: in each case CI's full pytest or the pyright job would turn red, so no work is lost and no wrong result ships.

1. **should-fix — Expected gates, P4.** P4 edits `QUALITY_GATE.md` "Plan-stage routing", `CONSULT_PROTOCOL.md`, `council-plan.md` and possibly `manager.md`. `tests/test_consult_adapter.py` checks for exact strings in those files: `test_the_canonical_planning_gates_still_trigger` (:1066–1086) checks the routing section and the words "Not a gate" and "Not a reviewer", and `test_the_manager_charter_still_forbids_the_shell_the_adapter_needs` (:1089) checks `manager.md`. **Change:** P4 runs `tests/test_agent_workflow_contracts.py` and `tests/test_consult_adapter.py`. P2 also runs the second file if it touches `manager.md`.

2. **should-fix — Expected gates, P6b.** No pytest is listed. `tests/test_agent_workflow_contracts.py` runs its checks on every charter plus `CLAUDE.md` (`SURFACE`, :81–88) and parses charter frontmatter (:325), which is exactly where the `model:` edits go. **Change:** P6b runs that file, plus `tests/test_consult_adapter.py` if `manager.md` changes.

3. **should-fix — Expected gates, P2 and P4.** Both packets add Python contracts. QUALITY_GATE says to run the repo-wide pyright baseline diff whenever the diff touches any `.py`. **Change:** add the pyright baseline diff to P2 and P4.

4. **note — Expected gates, P3 and P6a.** For the Tooling/scripts row, searching `tests` for the file stem and the directory name (both `consult`) finds only `tests/test_consult_adapter.py` and its fixture. That file tests the changed behavior, so `/verify-suite` is not required. The `consult.py` change alone does not require `test_agent_workflow_contracts.py`. P3 needs it because P3 also edits `CONSULT_PROTOCOL.md`; say that. For both code PRs, label `architecture-reviewer` as added by the plan, not required by the table.

5. **should-fix — State transitions, test names.** All five tests the table names exist in `tests/test_consult_adapter.py` (:165, :227, :295, :403, :452). However, `test_record_reports_the_model_that_answered_not_the_one_requested` only runs `ask-claude` (:172), so the Codex direction rests entirely on P3's new case. Say so in that row. AC1's "a consult fills no gate or reviewer" is already checked at :1084–1085; cite that test instead of planning a new one. Cite `test_every_consult_appends_exactly_one_session_log_line` (:917) for the timeout row's "one log line".

6. **should-fix — Gap, P6a.** No test pins the default models. They appear only at `scripts/consult/consult.py:66–67` and in the argument setup at :995 and :998. **Change:** P6a adds a test to `tests/test_consult_adapter.py` showing that each subcommand's default reaches the child's `--model` argument. That gives the change an offline check.

7. **note — Rows with no automated check.** These rows rest only on a tabletop, replay, dry-run or run log:
   - a council reviewer fails (P4 tabletop)
   - both `product-manager` resume rows (P1(c) replay)
   - the 2–1 panel, and the voter fails / no majority / out-of-mandate row (P4 tabletop)
   - Fable lead cannot get Opus (P5 dry-run)
   - pilot limit reached (P5 run log)

   The P4 "max effort" contract can only check that the text is present, not how the lead behaves. **Change:** for each tabletop, say where its record lives and what counts as a pass. Name the new "max effort" test and say it checks text only.

8. **note — Test Inventory Drift.** The plan's claim is right: editing files in place does not trip it, and new tests in P2, P3, P4 and P6a do, so regeneration is needed. Gaps:
   - Gate 1 open item 3: a tracked seed corpus under `.claude/` or `docs/ai_workflow/` would add `SURFACE` test cases and trip drift. Either rule those locations out or plan the regeneration.
   - Regenerate only when no untracked `.md` sits in a directory the inventory scans (QUALITY_GATE.md:71).
   - P7: deleting a charter changes the `SURFACE` test cases and the allowlist contracts. If it touches `senior-developer.md`, it also breaks the exact test IDs pinned at `tests/test_ci_expansion_contracts.py:2574–2584`. Record that for P7's own plan.

9. **note — Other gates.** No E2E is right: no template, JS, CSS or route surface. These packets touch no known-red (`e2e/program-backup.spec.ts:79`). No fixture or conftest work. P0, P1 and P5 fall under Product docs only, so they need no gates. `JS Unit (Vitest)` runs on every PR, but no packet changes JS.

Files cited:
- `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_consult_adapter.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_agent_workflow_contracts.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\tests\test_ci_expansion_contracts.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\scripts\consult\consult.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\docs\ai_workflow\QUALITY_GATE.md`

### product-risk-reviewer (agent `a298c0987cafca7f2`)

**Verdict: Needs revision.** The calculation surface is none, as Section 0 states. The Artifacts table touches no `utils/`, `routes/`, templates or schema, and the effective-set example is only a routing tabletop. Plan v1 adds no accounts, cloud sync or remote telemetry, and none of the findings below is blocking. I checked these against the repository: the two `DEFAULT_*_MODEL` values (`scripts/consult/consult.py:66-67`), the two `extract_*_result` functions (`:722`, `:758-775`), the Claude callee's disallowed tools (`:667-668`) and the Codex sandbox flag (`-s read-only`, `:704-705`). All match the plan.

1. **Should-fix. P5 evidence in a tracked plan conflicts with the consult record rule.** `docs/ai_workflow/CONSULT_PROTOCOL.md:130-131` says a consult record is "never edited into a tracked planning artifact." P0 commits this document to a public repository, and P1 and P5 then add Evidence to it. P5's live panels and consults would put the callee's verdicts and conditions there, and a record can hold a quoted secret (`:133-135`). Plan v2 should say that P5 Evidence holds only log-allowlist fields plus the lead's own summary. Callee text stays under `artifacts/`.

2. **Should-fix. Keeping the seeded corpus in `artifacts/` would block P5's consults (Open item 3).** The adapter refuses any `artifact_paths` under `artifacts/**` (`CONSULT_PROTOCOL.md:171`), and pasting file contents into `question` is forbidden (`:105-107`). If the owner picks gitignored `artifacts/`, no Astra consult or panel voter in P5 can be handed a case. If the owner picks a tracked location, the corpus becomes public, and adding files there could trip `Test Inventory Drift`, which contradicts "creates and deletes no file in those directories." Plan v2 should state both consequences in Open item 3 so the owner chooses knowing them.

3. **Should-fix. P6b ties the Opus rule to evidence the owner may never authorize.** P6b puts "the Opus rule in tracked text and any charter `model:` change" behind a passing P5 result. P5 needs a separate authorization that Gate 1 does not grant (Open item 6). So acceptance criterion 1's sixth example ("Select Opus explicitly") may never reach tracked text, even though the owner kept the rule at Gate 0 without conditions. Plan v2 should split the codification out of the P5 condition. Only a charter `model:` change should wait for criterion 5.

4. **Should-fix. A State transitions row cites a rule that does not exist.** The row "required reviewer fails or does not return → rerun that reviewer only" cites `council-plan.md` "Failure handling". That section (`.claude/commands/council-plan.md:76-79`) covers only a blocking return and disagreement, not a failed or missing reviewer. As written, the P4 tabletop tests against no source text, and the plan quietly writes a new rerun rule. Plan v2 should list the addition to `council-plan.md` as an explicit P4 edit. It should say the lead reports the incomplete review to the owner and the rerun is not automatic, matching CLAUDE.md §3's "incomplete" rule.

5. **Should-fix. P3 must keep the log free of callee text.** The log stays safe to paste only because it has "no callee free text" (`CONSULT_PROTOCOL.md:135-136`, `:162`). P3 adds the answering model, CLI version and usage to the log allowlist. Plan v2 should require each new field to be read from CLI-emitted metadata, never the model's answer, and to be bounded in length and character set before logging, with a fixture case for an oversized value. It should also say how the CLI version is obtained. A separate `--version` process would collide with the planned single-spawn assertion.

6. **Note. Workflow text that names model aliases will go stale.** P4 names "both directions for Astra and Fable." Aliases have already rotated (`gpt-6.2-astra`, then `gpt-6.3-astra`), which is the kind of stale reference criterion 8 exists to remove. Standing text should name the client or subcommand (`ask-codex`, `ask-claude`), with current model names in one place that P6a maintains.

7. **Note. A live P5 panel is not a delegation.** P5's optional live 3–0 and 2–1 panels have no owner mandate. Plan v2 should label them as evaluation on synthetic questions whose outcome decides nothing, so a pilot vote is never mistaken for a delegated decision (A4).

8. **Note. One fact is slightly inaccurate.** "The five reviewer charters declare none" is not quite right: `manual-qa-reviewer.md:6` declares `model: inherit`. The five charters without a model field are architecture, code, product-risk, test-strategist and unslop. Plan v2 should name them.

Files checked:
- `d:\development\Hypertrophy-Toolbox-v3-main\docs\astra-fable-workflow\PLANNING.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\docs\ai_workflow\CONSULT_PROTOCOL.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\scripts\consult\consult.py`
- `d:\development\Hypertrophy-Toolbox-v3-main\.claude\commands\council-plan.md`
- `d:\development\Hypertrophy-Toolbox-v3-main\.claude\agents\` (all ten charters)

---

## Response matrix

The dispositions below are the primary session's proposals, for the owner to
confirm at Gate 1. No finding is deferred, so no handover note is needed.

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| A1 — P1/P5 Evidence has no named writer despite the sole-writer decision | architecture-reviewer | accept | Primary session returns P1/P5 output; `product-manager` writes Evidence. Code and text PRs report evidence in the `senior-developer` return and PR description, a charter deviation listed as Gate 1 item 7. |
| A2 — "mismatch" misfires on multi-model or alias runs | architecture-reviewer | accept | P3 field `model_check`: `match` / `mismatch` / `unverified`; reaches the log line; exit code and `status` unchanged. |
| A3 — Codex answering model cannot be proven from `--help` or our fixtures | architecture-reviewer | accept | Only from real captured output (local `raw.stdout` or item 2 smoke), else `null`. `--json` is an explicit P3 decision with a re-derived output cap and `architecture-reviewer`. |
| A4 — record and log versioning; name the true delta | architecture-reviewer | accept | Record `schema_version` 2; `schema_version` on the log line; usage coerced to numbers; Plan v2 Facts name what is already recorded. |
| A5 — Opus codification wrongly waits on P5 | architecture-reviewer | accept | Codification unconditional; only charter `model:` waits for criterion 5. PR choice stays Gate 1 item 4. |
| A6 — effort rule needs one canonical home | architecture-reviewer | accept | Root `CLAUDE.md` §3 stays canonical; `QUALITY_GATE.md` and `AGENTS.md` point to it. No `CLAUDE.md` edit in P4. |
| A7 — revised charters in `.claude/agents/` become dispatchable | architecture-reviewer | accept | Variants under `artifacts/`, passed in the prompt; a tracked corpus stays out of the four globbed directories. |
| A8 — P2 contract details | architecture-reviewer | accept | List from `committed_markdown(AGENTS.glob("*.md"))`; placeholder exclusion rule; line ranges by P1(a) only; legacy-exception citations in P2 scope. |
| A9 — coupling checks clean | architecture-reviewer | accept (note, no change) | Recorded in Plan v2 Facts. |
| T1 — P4 gates miss `test_consult_adapter.py` | test-strategist | accept | P4 runs both files; P2 adds it if `manager.md` changes. |
| T2 — P6b lists no pytest | test-strategist | accept | P6b runs `test_agent_workflow_contracts.py`, plus `test_consult_adapter.py` if `manager.md` changes. |
| T3 — P2/P4 miss the pyright baseline diff | test-strategist | accept | Added to both. |
| T4 — explain P3's contracts run; label the added reviewer | test-strategist | accept | P3 runs contracts because it edits `CONSULT_PROTOCOL.md`; `architecture-reviewer` labeled "added by this plan". |
| T5 — State transitions test citations | test-strategist | accept | Existing tests cited; Codex answered-model direction rests on P3's new case. |
| T6 — no test pins the default models | test-strategist | accept | P6a test: each subcommand's default reaches the child's `--model`. |
| T7 — non-automated rows need a record and pass rule | test-strategist | accept | Each row names its record location and pass rule; text-only test named. |
| T8 — inventory drift gaps | test-strategist | accept | Corpus outside globbed directories; regenerate only with no untracked `.md` in a scanned directory; P7 consequences recorded for P7's own plan. |
| T9 — other gates confirmed | test-strategist | accept (note, no change) | None. |
| R1 — consult text must not enter a tracked plan | product-risk-reviewer | accept | P5 Evidence holds log-allowlist fields and the lead's own summary only. |
| R2 — corpus location consequences | product-risk-reviewer | accept | Gate 1 item 3 states both consequences and the primary session's recommendation. |
| R3 — Opus rule tied to unauthorized evidence | product-risk-reviewer | accept | Same change as A5. |
| R4 — reviewer-failure row cites a rule that does not exist | product-risk-reviewer | accept | P4 explicitly edits `council-plan.md` "Failure handling"; row corrected. |
| R5 — keep callee text out of the log | product-risk-reviewer | accept | New log fields from CLI metadata only, bounded, oversized-value fixture; CLI version from the existing probe; assertion reworded. |
| R6 — model aliases in standing text go stale | product-risk-reviewer | accept | Standing text names `ask-codex` / `ask-claude`; current model names in one place P6a maintains. |
| R7 — a pilot panel is not a delegation | product-risk-reviewer | accept | P5 panels labeled evaluation on synthetic questions that decide nothing. |
| R8 — reviewer `model:` fact imprecise | product-risk-reviewer | accept | Plan v2 Facts name both groups of five; Section 0 left as written. |

---

## Plan v2

Plan v1 above is kept unchanged as the audit trail. Every accepted finding is
reflected here; IDs in brackets point to the response matrix.

**Goal**: unchanged from v1.

**Scope**
- **In**: unchanged from v1, plus an explicit `council-plan.md` "Failure
  handling" edit [R4].
- **Out**: unchanged from v1. Also out: any revised charter file under
  `.claude/agents/` [A7]; consult callee text in this document [R1].

**Facts** (v1's facts stand, with these corrections and additions)
- `model: inherit`: `manager`, `product-manager`, `senior-developer`,
  `automation-qa`, `manual-qa-reviewer`. No `model:` field: `architecture-reviewer`,
  `code-reviewer`, `product-risk-reviewer`, `test-strategist`, `unslop-reviewer`.
  Section 0's "five review charters" wording is imprecise and left as written [R8].
- Already recorded per consult (`ConsultRecord`, `run_consult`): requested model,
  answered model (Claude direction only), CLI version from `read_cli_version`,
  status, duration and cost. Record `schema_version` is 1; the log line has none [A4].
- The default models appear only in the two `DEFAULT_*_MODEL` constants, and the
  log-key assertion is a subset check, so new log fields do not break it [A9].
- The adapter refuses `artifact_paths` under `artifacts/**` [R2].

**Writers** [A1]. `product-manager` writes every change to this document,
including P1 and P5 Evidence from the primary session's returned output.
`senior-developer` reports evidence in its return and the PR description instead
of appending here (a deviation from its charter's Evidence step; Gate 1 item 7).

**Artifacts**
| Path | Change | Packet | Notes |
|---|---|---|---|
| `docs/astra-fable-workflow/PLANNING.md` | modify | P0, P1, P5 | `product-manager` only. P5 Evidence: log-allowlist fields plus the lead's summary [R1]. |
| `.claude/agents/code-reviewer.md`, `architecture-reviewer.md` | modify | P2 | Symbol names, including the legacy-exception line citations in `architecture-reviewer.md` [A8]. Others only where P1(a) finds a fault. |
| `scripts/consult/consult.py` | modify | P3, P6a | P3: `model_check`, usage fields, record v2, log `schema_version`. P6a: `DEFAULT_*_MODEL` only. |
| `tests/fixtures/consult/fake_cli.py` | modify | P3 | Rejected alias, multi-model answer, usage, oversized metadata. |
| `tests/test_consult_adapter.py` | modify | P3, P6a | See gates table. |
| `tests/test_agent_workflow_contracts.py` | modify | P2, P4 | P2 path contract; P4 effort-rule text contract. |
| `docs/test_inventory/TEST_INVENTORY.{json,md}` | regenerate | P2, P3, P4, P6a | Only with no untracked `.md` in a scanned directory [T8]. |
| `docs/ai_workflow/QUALITY_GATE.md` | modify | P4 | Six routing examples; the effort example points to `CLAUDE.md` §3 [A6]. |
| `docs/ai_workflow/CONSULT_PROTOCOL.md` | modify | P3, P4 | P3: record fields, host evidence; the one prose home for current model names, kept by P6a [R6]. P4: disagreement rule, A4 panel procedure, subcommand names only. |
| `docs/ai_workflow/AUTONOMY.md` | modify | P4 | "Workflow roles": handoff contract. |
| `.claude/commands/council-plan.md` | modify | P4 | "Failure handling": a failed or missing reviewer leaves the review incomplete; the lead reports it to the owner; no automatic rerun [R4]. Provenance text shortened only on an owner decision after P1(c). |
| `.claude/commands/consult.md`, `AGENTS.md` | modify | P4 | Pointers, including `AGENTS.md` → `CLAUDE.md` §3 [A6]. |
| `.claude/agents/product-manager.md`, `manager.md` | modify | P4 | Only if the owner adopts a shorter provenance record. |
| `CLAUDE.md` | modify | P6b | Opus rule beside §3, declared as a shared-state edit; moves to P4 only if Gate 1 item 4 says so. |
| `.claude/agents/*.md` frontmatter `model:` | modify | P6b | Only for a role passing criterion 5 [A5, R3]. |
| `docs/astra-fable-workflow/eval-cases/` | new (if chosen) | P5 | Synthetic tracked cases, per Gate 1 item 3. Outside the four globbed directories [A7, T8]. |
| `artifacts/astra-fable-workflow/` | new, gitignored | P5 | Revised charter variants passed in the prompt; consult records [A7, R1]. |

**Effort**: L · **Owner**: `product-manager` (this document); `senior-developer`
(P2–P4, P6); primary session (P1 reads, P5 runs if authorized) · **Depends on**:
Gate 1; P5 also needs separate authorization.

**Sequence** (one PR per packet, own branch from `main`, never #887)
- **P0 — Plan PR.** Unchanged.
- **P1 — Offline baseline.** Unchanged, except P1(a) is the only check of line
  ranges [A8] and the primary session returns output for `product-manager` [A1].
- **P2 — Charter references (text PR).** As v1, with the A8 contract rules.
- **P3 — Consult observability (code PR).** Adds `model_check` (`mismatch` only
  when a full requested ID is absent from the answered set; status and exit code
  unchanged) [A2]; usage fields coerced to numbers; record `schema_version` 2
  and log `schema_version` [A4]. Each new log field comes from CLI-emitted
  metadata, never the answer, bounded in length and character set [R5]. Codex
  answering model and usage only from real captured output, else `null`;
  adopting `--json` is an explicit decision with a re-derived output cap [A3].
- **P4 — Routing, consult, panel and handoff text (text PR).** As v1, plus the
  `council-plan.md` edit [R4]; effort rule stays in `CLAUDE.md` §3 [A6];
  standing text names subcommands, not model aliases [R6].
- **P5 — Seeded corpus and pilot.** As v1. Live panels are evaluation on
  synthetic questions and decide nothing [R7]. Evidence per R1.
- **P6a — Consult defaults (policy PR).** As v1, with T6's test.
- **P6b — Opus rule and charter `model:` (policy PR).** Opus codification is
  unconditional; only `model:` changes wait for criterion 5 [A5, R3].
- **P7 — Role change (conditional).** Unchanged. Its own plan must cover the
  `SURFACE` cases, allowlist contracts and, if `senior-developer.md` is touched,
  the pinned IDs in `tests/test_ci_expansion_contracts.py` [T8].

**Acceptance criteria → packet**
| AC | Delivered by | Checked by |
|---|---|---|
| 1 | P4; Opus codification in P6b or P4 | P4 tabletop; `test_the_canonical_planning_gates_still_trigger`; new text-only effort test; live classification only in P5 |
| 2 | P3 | Fixture cases both directions; Codex fields from real captured output |
| 3 | P4; P5 evaluation panels | #856/#859 replay; failure rows below |
| 4 | P1(b)(c), P4 | P1 Evidence tables; both-client lookup trace |
| 5 | P5, gating P6b `model:` only | Criterion 5 thresholds, by role |
| 6 | P5 | Criterion 6 measures against A3 |
| 7 | P2, P3, P4, P6a | Both test files offline; no live call in CI |
| 8 | P1(a), P2 | Audit table (line ranges); path contract |

**State transitions** (Record / pass gives where a non-automated check lives)
| Start state → event | Expected result | Test, or record / pass |
|---|---|---|
| Consult running → timeout or non-zero exit | Typed status; record and one log line; exactly one consult child after the version probe, no retry [R5] | `test_timeout_terminates_the_owned_child_and_leaves_bystanders_alone`, `test_nonzero_exit_is_reported_with_the_child_stderr`, `test_every_consult_appends_exactly_one_session_log_line`; P3 no-retry case |
| Consult → CLI rejects the model alias | Typed error naming the requested model; no other model tried | P3 new fixture case |
| Model X requested → answered set lacks X | `model_check: mismatch` on record and log; answer stays advisory | Claude: `test_record_reports_the_model_that_answered_not_the_one_requested`; Codex: P3 new case only [T5] |
| Alias request, or answered model absent | `model_check: unverified`; `null` never copied from the request | P3 new cases, including `extract_codex_result` |
| CLI metadata oversized or odd characters | Bounded before logging; no callee text in the log | P3 oversized-value fixture [R5] |
| Consult → `needs_input` | Terminal; callee cannot consult | `test_needs_input_is_terminal_and_spawns_no_second_child`, `test_claude_callee_is_confined_by_flags_not_prose` |
| Council → required reviewer fails or does not return | Incomplete, never "no findings"; lead reports to owner; no automatic rerun; no Gate 1 sign-off [R4] | Record: P4 PR description. Pass: each outcome traced to the edited "Failure handling" text |
| PM resume fails, ID recorded / ID never recorded | Recorded ID kept with gap scoped to continuity / `unknown — not recorded` with full gap | Record: P1 Evidence. Pass: reader reconstructs each section's author under both record forms; losses listed |
| Delegated panel → 2–1 in mandate | Votes, conditions, dissent, resolution per question; grants nothing else | Record: P4 PR description (#856 replay). Pass: every A4 field present |
| Panel → voter fails, no majority or outside mandate | Returns to owner; no substitute, no rerun | Record: P4 PR description. Pass: each case ends at the owner |
| Fable lead → dispatch cannot honor Opus | Limitation reported before dispatch | Record: P5 Evidence. Pass: zero inherited-Fable dispatches |
| Request says "max effort" | No added agents, retries or approvals | `test_effort_rule_has_one_home_and_both_clients_reach_it` (P4; checks text only) [T7] |
| Pilot → a limit reached mid-pair | No further dispatch; pair labelled incomplete | Record: P5 Evidence. Pass: no dispatch after the limit |
| Revised text → reverted | Prior text restored from Git; contracts pass; P5 results marked superseded | `tests/test_agent_workflow_contracts.py` on the revert |

**Expected gates per packet** (no E2E anywhere: no template, JS, CSS or route
surface; owner Gate 2 on every PR)
| Packet | pytest | Other | Reviewers |
|---|---|---|---|
| P0, P1, P5 | none | product docs only | none |
| P2 | `tests/test_agent_workflow_contracts.py`; `tests/test_consult_adapter.py` if `manager.md` changes | pyright baseline diff; inventory regen; manual dry-run | `code-reviewer` |
| P3 | `tests/test_consult_adapter.py`; `tests/test_agent_workflow_contracts.py` (P3 edits `CONSULT_PROTOCOL.md`) | pyright baseline diff; inventory regen | `code-reviewer`; `architecture-reviewer` added by this plan if an argument-vector builder or stdout handling changes |
| P4 | both files | pyright baseline diff; inventory regen; manual dry-run; tabletop records | `code-reviewer` |
| P6a | `tests/test_consult_adapter.py` (new default-to-`--model` test) | pyright baseline diff; inventory regen | `code-reviewer` |
| P6b | `tests/test_agent_workflow_contracts.py`; `tests/test_consult_adapter.py` if `manager.md` changes | manual dry-run | `code-reviewer` |

**Open items for Gate 1** (owner decisions; not resolved here)
1. P6a timing and values: replace the rejected `gpt-5.5` Codex default before
   P5, and with which model; keep or change the Claude default.
2. Whether P3 may run one live smoke per direction (within A5) after an
   argument-vector or output change. Without it, the Codex answering-model and
   usage fields stay `null` unless existing local records already show them.
3. Corpus location. Gitignored `artifacts/`: private, but no P5 consult or panel
   voter can be handed a case. Tracked: public and readable by a consult; drift
   risk is avoided only outside the four globbed directories. **Recommendation
   (primary session):** tracked synthetic cases in `docs/astra-fable-workflow/eval-cases/`.
4. Which PR carries the unconditional Opus codification: P6b (proposed, home
   `CLAUDE.md` §3) or P4 (which then gains a declared `CLAUDE.md` edit).
5. Whether to open a GitHub issue for this work, and when P0 is committed.
6. Live P5 runs need their own authorization of cases, models and data; Gate 1
   approval does not grant it.
7. Confirm that `senior-developer` reports evidence in its return and the PR
   description rather than appending here, a deviation from its charter [A1].

---

## Gate 1 approval and amendments (2026-12-13)

Owner approval, given to the primary Claude session on 2026-12-13 and recorded
verbatim as that session supplied it. Apart from the status lines at the top,
the sections above are unchanged since that hash.

> Gate 1 approved for Plan v2 at content hash 55f6290a, all 26 dispositions accepted, with these amendments:
> 1. P1 pins the original revision and evaluation inputs before any instruction change, and audits the complete instruction set: ten charters, eight commands, six skills, six rules, CLAUDE.md, AGENTS.md, the six folder-level CLAUDE.md files, the workflow guides and task handoffs; hooks read-only. Every file gets a recorded disposition; "no change" is valid.
> 2. Stop after P1 for my approval of its findings table before any instruction edit.
> 3. Add a packet that applies the approved P1 findings as small text PRs per surface, each shared rule in one canonical place. Guidance is removed only where duplicated or shown stale. Charters are refactored in priority order; a change to reviewer behavior ships only after it passes P5. Hook, permission and enforcement changes need separate approval.
> 4. Consult defaults: gpt-6.3-astra for Codex and Fable 5.2 for Claude, by alias where the CLI supports it, each confirmed by one live check; no silent fallback. Benchmarks record the exact model version. The $1 Claude consult cap stays until measured. Model quality is evaluated separately from instruction quality.
> 5. P3 smoke checks are in the plan within A5; no live P3 or P5 call without my separate authorization.
> 6. P1's evidence lands by PR like every other packet; Gate 2 stays before each commit.
> 7. Tracked synthetic evaluation cases, separate Opus policy PR, product-manager as sole document writer.
> Open the GitHub issue and prepare P0 on its own branch from main. Stop for Gate 2 before committing. Keep it out of #887. Do not merge.
>
> 8. Prioritize changes by expected impact on quality, reliability and efficiency. Avoid cosmetic rewrites. Measure improvements against the P1 baseline, including token usage, execution time, unnecessary agent calls and quality.
> 9. Record actual model versions where verifiable. Unknown versions remain explicitly unverified. No automatic spending-limit increases.
> 10. Senior-developer reports implementation evidence through its return and PR description. Product-manager remains the sole planning document writer.

The owner confirmed all 26 proposed dispositions in the Response matrix.

**Resolution of Plan v2's open items**
1. Consult defaults: `gpt-6.3-astra` for `ask-codex` and Fable 5.2 for `ask-claude` (amendment 4).
2. P3 smoke checks are in the plan within A5; no live call runs without separate authorization (amendment 5).
3. Tracked synthetic evaluation cases (amendment 7).
4. The Opus codification is its own policy PR and does not wait for P5 (amendment 7).
5. Issue [#902](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902) opened; P0 prepared on its own branch from `main`; Gate 2 before the commit.
6. Unchanged: live P5 runs need separate authorization of cases, models and data.
7. Confirmed: `senior-developer` reports evidence in its return and PR description (amendment 10).

**Plan v2 as amended** (only what changes; everything else stands as written)
| Packet | What changed | Amendment |
|---|---|---|
| P1 | Pins the base revision and the evaluation inputs before any instruction change. Audits the complete instruction set with one recorded disposition per file ("no change" is valid): 10 charters, 8 commands, 6 skills, 6 rules and 5 hooks under `.claude/` (hooks read-only); root `CLAUDE.md` and `AGENTS.md`; the six folder-level `CLAUDE.md` files (`e2e/`, `routes/`, `static/js/`, `templates/`, `tests/`, `utils/`); the 9 tracked files in `docs/ai_workflow/`; task handoffs. Records the baseline of token usage, execution time, unnecessary agent calls and quality from existing records only; what cannot be measured offline stays unknown. Its Evidence lands by PR, written by `product-manager`. | 1, 6, 8 |
| Owner checkpoint | After P1, the owner approves the findings table before any instruction edit. Every implementation packet waits for it: P2, P3 (code, tests and `CONSULT_PROTOCOL.md`), P4, P8, P6a and P6b. | 2 |
| P8 (new) | Instruction refactor; see below. | 3, 8 |
| P3 | Smoke checks are planned within A5; they run only on separate authorization. Actual model versions are recorded where verifiable; an unknown version stays `unverified`. | 5, 9 |
| P5 | Benchmarks record the exact model version. Model quality is evaluated separately from instruction quality. | 4, 9 |
| P6a | `gpt-6.3-astra` for `ask-codex` and Fable 5.2 for `ask-claude`, by alias where the CLI supports it. Each is confirmed by one live check that needs authorization. No silent fallback. The $1 Claude consult cap stays until measured; no automatic spending-limit increase. | 4, 9 |
| P6b | The Opus codification ships as its own policy PR. Charter `model:` changes are a separate PR and still wait for criterion 5. | 7 |
| All packets | Gate 2 before each commit. `senior-developer` evidence goes in its return and PR description; `product-manager` is the sole writer of this document. | 6, 10 |

**P8 — Instruction refactor (new).** Applies the owner-approved P1 findings as
small text PRs, one per surface: (a) charters; (b) rules plus root and
folder-level `CLAUDE.md`; (c) commands plus skills; (d) workflow guides. Each
shared rule ends with one canonical home, with pointers elsewhere.
- Ordered by expected impact on quality, reliability and efficiency; no cosmetic
  rewrites. Charters go in priority order.
- Guidance is removed only where P1 shows it duplicated or stale.
- A change to reviewer behavior ships only after it passes P5. Until then it
  stays unmerged; the rest of P8 does not wait for it. Citation-only corrections
  that preserve reviewer behavior do not require P5; this covers P2's charter
  reference corrections as well as P8.
- Hook, permission and enforcement changes are out of P8 and need separate
  approval. P8 creates and deletes no file in the four globbed directories.
- Results are measured against the P1 baseline.

| P8 gates | pytest | Other | Reviewers |
|---|---|---|---|
| Each P8 PR (`AI workflow / agent config` row) | `tests/test_agent_workflow_contracts.py`; `tests/test_consult_adapter.py` if `QUALITY_GATE.md` "Plan-stage routing", `CONSULT_PROTOCOL.md` or `manager.md` changes | manual dry-run; pyright baseline diff and inventory regen only if a `.py` or a test node changes | `code-reviewer` |

**Revised sequence**: P0 → P1 → owner checkpoint → P2, P3, P4, P8 → P5 → P6a, P6b → P7.
No packet after P1 starts before the owner checkpoint.

**State transitions added by the amendments**
| Start state → event | Expected result | Test, or record / pass |
|---|---|---|
| P1 complete → owner checkpoint not yet given | No implementation packet starts, including P3 code and P6a | Record: issue #902. Pass: no P2/P3/P4/P8/P6a/P6b branch commits before the checkpoint |
| Checkpoint → a P1 finding rejected | Finding marked rejected in P1 Evidence; no packet acts on it | Record: P1 Evidence. Pass: no P8 PR cites a rejected finding |
| P8 removal candidate → neither duplicated nor shown stale | Guidance kept; disposition "no change" | Record: P8 PR description. Pass: each removal cites the P1 finding proving duplicate or stale |
| P6a → `gpt-6.3-astra` live check fails | Default not changed; failure recorded; no fallback model substituted | Record: P6a PR description. Pass: `DEFAULT_CODEX_MODEL` unchanged on that branch |
| Consult → reaches the $1 Claude cap | Consult ends at the cap; result recorded; cap not raised automatically | Existing `--max-budget-usd` flag (`test_claude_callee_is_confined_by_flags_not_prose`); raising it is an owner decision |
| P8 charter change → fails P5 | Change does not ship; current charter stays | Record: P5 Evidence. Pass: no merged reviewer-behavior change without a passing P5 row |
| Model version → cannot be verified | Recorded as `unverified`, never filled from the request | P3 `model_check: unverified` case; P5 Evidence marks it |

**Review coverage.** The council reviewed Plan v2 before these amendments. The
wider instruction scope added by amendments 1 and 3 (skills, folder-level
`CLAUDE.md` files, task handoffs, P8) was not council-reviewed. Its review point
is the owner checkpoint after P1, when the concrete findings table exists.

**Owner decisions at Gate 2 for P0 (2026-12-13)**, recorded verbatim as the
primary session supplied them:

> All implementation packets, including P3 code and P6a, must wait for my approval of the P1 findings. Citation-only corrections that preserve reviewer behavior do not require P5.
>
> Keep all existing approval and spending boundaries unchanged.

Edits to the Owner checkpoint row, the Revised sequence note, the first added state transition and the P8 P5 condition apply these decisions.

---

## Evidence — P1 offline baseline and instruction audit (2026-12-13)

The primary session ran P1 and `product-manager` recorded its output here. No
instruction file was edited and no live model call was made. Every figure below
comes from the pinned revision or from existing local records. The owner reviewed the
findings on 2026-12-13 and accepted them in principle with corrections; this section
applies those corrections, and the owner's message is recorded under "Owner checkpoint".
Final approval followed on 2026-12-13.

### 1. Pinned baseline

- **Base revision:** `aecba2761e97bd9c1048dfafe4a9aeedfdda7c00` (`main` after PR #903). Every
  size, citation check and duplicate count reads file blobs from this revision, never the
  working tree. The per-file table in section 5 carries each blob id.
- **Instruction set:** 52 files, 6,236 lines, 50,250 words, about 97,800 tokens (characters
  divided by four). Without the five hooks, which run as programs and are not loaded as
  context: 47 files, 3,637 lines, about 67,000 tokens.
- **Usage records:** 406 local subagent transcripts from 63 sessions, 2026-11-12 to
  2026-12-13, frozen at a cutoff: every record stamped after `2026-12-13T16:30:00Z` is
  ignored. Each assistant message is counted once by message id. Local records keep
  changing: older ones age out and new runs arrive. When this Evidence was corrected, the
  same aggregation without a cutoff counted 412 runs; six began after P1 measured.
  Re-running the snapshot script at the cutoff reproduced the recorded table (406 runs, 63
  sessions, every median) and wrote a byte-identical file on two consecutive runs.
- **Consult records:** 56 lines in the local consult log, 2026-09-03 to 2026-12-07. Every
  consult appends to the log, so its first 56 lines were copied.
- **Evaluation inputs:** five read-only scripts, the frozen usage snapshot, the copied
  consult records and the audit outputs, pinned in "Pinned evaluation inputs" below.

| Surface | Files | Lines | Est. tokens |
|---|---:|---:|---:|
| Workflow guides (`docs/ai_workflow/`) | 9 | 1,623 | 29,292 |
| Hooks (read only) | 5 | 2,599 | 30,759 |
| Subsystem rules | 6 | 632 | 10,246 |
| Folder-level `CLAUDE.md` | 6 | 256 | 8,529 |
| Commands | 8 | 424 | 7,489 |
| Charters | 10 | 439 | 7,450 |
| Root `CLAUDE.md` and `AGENTS.md` | 2 | 140 | 2,586 |
| Skills | 6 | 123 | 1,456 |

#### Usage baseline by agent type (medians per run)

"New tokens" is uncached input plus cache writes plus output. "Total input" is uncached
input plus cache writes plus cache reads; it leaves out output, so new tokens plus cache
reads exceeds total input by the output tokens. "Active seconds" sums gaps of five minutes
or less between records.

| Agent type | Runs | Sessions | New tokens | Total input | Requests | Active s |
|---|---:|---:|---:|---:|---:|---:|
| `general-purpose` (built in) | 116 | 27 | 115,802 | 1,971,099 | 24 | 253 |
| `code-reviewer` | 46 | 34 | 144,902 | 1,875,001 | 25 | 214 |
| `product-risk-reviewer` | 45 | 29 | 110,223 | 1,537,611 | 19 | 173 |
| `Explore` (built in) | 41 | 17 | 94,275 | 1,489,984 | 25 | 239 |
| `architecture-reviewer` | 38 | 28 | 127,870 | 1,323,137 | 16 | 169 |
| `unslop-reviewer` | 29 | 26 | 110,186 | 767,962 | 12 | 145 |
| `test-strategist` | 26 | 22 | 161,587 | 2,300,900 | 23 | 275 |
| `product-manager` | 20 | 16 | 890,321 | 12,456,318 | 60 | 1,567 |
| `senior-developer` | 18 | 13 | 347,522 | 21,283,537 | 87 | 1,933 |
| `automation-qa` | 17 | 10 | 436,836 | 11,542,610 | 65 | 1,396 |
| `manual-qa-reviewer` | 6 | 5 | 181,554 | 6,146,143 | 52 | 445 |
| `Plan` (built in) | 1 | 1 | 434,420 | 7,801,817 | 68 | 905 |
| `claude-code-guide` (built in) | 1 | 1 | 133,024 | 415,946 | 6 | 137 |
| `web-fetch` (built in) | 2 | 2 | 44,001 | 68,444 | 3 | 52 |
| `manager` | 0 | 0 | — | — | — | — |

The first version of this table left out the four runs of `Plan`, `claude-code-guide` and
`web-fetch`. They were always inside the all-runs totals. Together they are 655,446 new
tokens (0.6% of the total) and 8,354,652 total input (0.3%); the rows now sum to 406.
`code-reviewer` and `manual-qa-reviewer` show one active second less than the first
version, because the frozen snapshot truncates seconds per run; the table follows the
snapshot.

All 406 runs together, at the cutoff: 106,621,205 new tokens (about 106.6 million),
2,396,826,318 cache-read tokens (about 2.4 billion), 2,487,199,376 total input and 60.9
active hours. Since 2026-11-27, 193 of 243 runs answered on Opus, 46 on Sonnet, 1 on Haiku
and 3 on Fable; all three Fable runs requested Fable explicitly.

**What the baseline cannot show.** Review quality has no offline measure until P5's seeded
cases exist, so it stays unknown. "Unnecessary agent calls" has no direct measure either;
the cold resumes in F1 are the only instances identified.

#### Pinned evaluation inputs

- **Instruction baseline.** The blob ids at base revision
  `aecba2761e97bd9c1048dfafe4a9aeedfdda7c00` listed in section 5 (shown abbreviated; the
  base revision and the path give the full id). They are in Git, public and durable. They
  are the "current" arm of any later comparison and stay retrievable after the files are
  edited.
- **Everything else** lives under the gitignored `artifacts/astra-fable-workflow/p1/` on the
  owner's machine. A hash in this document detects a change to those files; it cannot
  restore them. The folder must be kept, and left out of artifact cleanups, until P5
  closes.
- **Frozen usage table.** One row per run, numbers and identifiers only: no prompt,
  description or answer text.
- **Interpreter.** Python 3.15.1 from the repository `.venv`.

| File | What | SHA-256 |
|---|---|---|
| `p1_audit.py` | Sizes, citations, duplicates, provenance, council records; reads blobs at the given revision | `a30ba8a044f4dee17c81719722e3f7074bd8275f52f58db438c8511e8ffa8047` |
| `p1_usage.py` | Usage aggregation used for the first P1 table (no cutoff) | `ab155485f8172852993fe7ea1fcbdf605adfe5fd327f4f07720e30f952c08494` |
| `p1_resume.py` | Per-invocation usage of one run, split at idle gaps | `61ac4fffd5b05c68166d65a4c91ac3004e2c1ba5f2ffda79f5fc9649ca7c34f0` |
| `p1_table.py` | Per-file table generator as first submitted (the table in section 5 is the authority after the owner's rulings) | `01f57f4ed197171477c0e73e12a947e4452651d77d75611f65c0c9d86adb19f7` |
| `p1_snapshot.py` | Usage aggregation with a cutoff; writes the frozen per-run table | `798c953c20687bdc69e71c9b2d83b98c630aac96c18240d7682f8de56df6d790` |
| `usage-snapshot-20261213T1630Z.csv` | Frozen usage baseline: 406 runs, one row each | `bac68abe891d0a8ca119baeebbbedb4a83fdd11e3a5577d9336c12877c7bc6ed` |
| `usage-summary-20261213T1630Z.txt` | Per-type medians and totals printed from that snapshot | `faf651685ecd1597193313c065010ffe3b6528f50e4a92a474fa4fe0a53fba0c` |
| `consult-log-first56.jsonl` | The 56 consult records P1 measured | `e78eee57500e322f4c8e401dc78027ec059587578c6f4404fa20ffa09c9a7b48` |
| `audit-manifest.txt` | 52 files with blob id, lines, words, estimated tokens | `798f8cfc54816a76903678b201ceadeb8127e6e70810d0dfbb7f36390348f374` |
| `audit-citations.txt` | Path and line-number citation check | `b650bb5028f39c9c7cfd30a0aee27012da5aa45b24640e6ba37ddbb7019e1ad6` |
| `audit-duplicates.txt` | Shared 12-word runs between files | `c4a93455032e54508f98853eab92396ed1376a0ada66465886ae1d63bd3cae59` |
| `audit-provenance.txt` | Provenance share of four instruction files | `6f74893b9a8a6cad5d39812da33c10425ae29de3bf309a09da6d1f086c50f775` |
| `audit-councils.txt` | Provenance blocks and whether each recorded ID still has a local record (moves as records age out) | `8efeadf77e4ba3a0ca3480fb981c07effcc021804a5afb67d68e530d73aa3674` |

Commands that reproduce them (`<records>` stands for the local Claude project records
folder):

```
python p1_audit.py <repo> aecba2761e97bd9c1048dfafe4a9aeedfdda7c00 manifest|citations|duplicates|provenance
python p1_audit.py <repo> aecba2761e97bd9c1048dfafe4a9aeedfdda7c00 councils <records>
python p1_snapshot.py <records> 2026-12-13T16:30:00Z usage-snapshot-20261213T1630Z.csv
python p1_resume.py <records> <run id> 60
```

**What reproduces and what does not.** The four repository sections (manifest, citations,
duplicates, provenance) reproduce from the base revision alone for as long as the script is
kept. The usage snapshot reproduces only while the transcripts still exist locally (about a
month); after that the frozen file is the record. `audit-councils.txt` depends on local
records and is a dated observation.

**Precondition for any instruction edit.** No instruction edit starts until these hold:
- (a) this Evidence, with the pin table, is committed and merged (PR #904);
- (b) every later comparison names its "current" arm by the blob ids in section 5;
- (c) before any reviewer-behavior change is drafted or evaluated, P5's seeded cases are
  committed and their commit is recorded here, and both arms run on that same commit of the
  cases with the same model and limits. Gate 1 settled that the cases are tracked synthetic
  cases (amendment 7); the artifact list plans them in `docs/astra-fable-workflow/eval-cases/`;
- (d) each implementation PR states the base revision it measured against.

**Open option for the owner.** The scripts and the frozen snapshot are local only.
Tracking them in the repository would make the pin durable. That is the owner's call; this
Evidence does not propose a change of plan. Decided 2026-12-13: the raw snapshot, consult
records and identifiers stay private, the pinned files are preserved through P5, and
sanitized tooling is a separate PR (see "Owner checkpoint").

### 2. Findings, in priority order

Priority reflects expected effect on reliability, quality and efficiency, and how cheaply the
change can be made.

#### F1 — Resuming an agent after its cache has expired re-sends its whole context (efficiency, high)

- **Evidence.** Split at idle gaps over 60 seconds, this plan's council `product-manager`
  shows six invocations:

| Start (UTC) | Requests | First-request cache write | First-request cache read |
|---|---:|---:|---:|
| 13:25:26 | 12 | 21,989 | 5,243 |
| 13:27:44 | 5 | 724 | 108,222 |
| 13:33:09 | 3 | 8,400 | 131,091 |
| 13:35:52 | 1 | 14,336 | 147,430 |
| 14:42:54 | 7 | 165,473 | 0 |
| 15:29:08 | 3 | 176,129 | 0 |

- **Cold invocations.** The last two began 67 and 46 minutes after the previous invocation
  began, read nothing from cache, and produced 7,833 and 1,675 output tokens. They used
  182,958 and 182,066 of that agent's 568,651 new tokens, and 1,200,567 and 533,469 of its
  3,778,643 total input. The cache entries in the records are five-minute entries.
- **Why it happens by rule.** `council-plan.md` step 4 and the provenance block require
  resuming the same `product-manager` for the response matrix and Plan v2, with no regard
  for elapsed time. An owner gate almost always takes longer than five minutes.
- **Size of the role.** `product-manager` is the most expensive role per run: a median of
  890,321 new tokens against 110,000–162,000 for each reviewer.
- **Recommendation.** Resume the same writer while the next step follows within minutes
  (the matrix and Plan v2 straight after the reviews). After an owner gate or any long
  pause, a fresh `product-manager` may take over, provided the planning document itself
  carries what the writer needs: the decisions, dispositions, reviewers' findings and open
  items. The lead then passes only the path, the task and the new owner decisions. If the
  document does not carry that, bring it up to date first, or resume.
- **Owner decision.** Made 2026-12-13: a fresh writer is allowed after a long pause when the
  planning artifact contains sufficient context.
- **Expected benefit.** From the subagent records, the council's `product-manager` used
  568,651 new tokens and 3,778,643 total input; the three reviewers 206,723 and 1,534,263;
  together 775,374 new tokens and 5,312,906 total input. The lead session's own tokens are
  not in these records.
  - *New tokens.* A fresh writer starts at about 27,000 tokens and reads the then 857-line
    document for about 19,000 more, so each cold resume avoided saves roughly 120,000 new
    tokens: about 240,000 of 775,374 on this council (about 31%).
  - *Total input.* A fresh writer carrying about 46,000–50,000 tokens per request, with two
    extra requests to read the document, would carry roughly 450,000 and 240,000 where the
    cold invocations carried 1,200,567 and 533,469: a saving of about 1.0 million of
    5,312,906 (about 20%).
  - *One unpaired observation*, outside the frozen baseline because it ran after the cutoff:
    the fresh `product-manager` that first wrote this Evidence used 97,554 new tokens and
    555,361 total input over 10 requests to write 397 lines.
  - Both shares are estimates from one council, not paired measurements. A3's target is
    defined on median total input per task counting all participants, so it stays
    unverified until P5.

#### F2 — The gate skills do not run what the gates require (reliability, high)

- **Evidence.** `/verify-suite` runs `pytest tests/ -q` and then
  `npx playwright test --project=chromium`. It does not run Vitest, although
  `JS Unit (Vitest)` has been a required check since 2026-12-07 and `QUALITY_GATE.md` says
  "neither `/run-tests` nor `/verify-suite` runs Vitest". It does not set
  `PW_VISUAL_SEED=1`, although `QUALITY_GATE.md` records that without it 36 of the 66 visual
  tests fail on unmodified CSS. The repository's own runner, `npm run test:e2e`
  (`scripts/run-playwright.ps1`), handles the seeded phase. `/run-tests` and `/verify-suite`
  run pytest serially, while `tests/CLAUDE.md` names `-n 8 --dist loadfile` as the
  recommended fast lane.
- **Consequence.** The skill's instruction "declare success only if both are green" cannot
  be met by a default run, and a green `/verify-suite` still leaves one required check
  unrun.
- **Recommendation.** Point `/run-tests`, `/run-e2e` and `/verify-suite` at the maintained
  runners or the documented flags, and add the Vitest step to `/verify-suite` and
  `/verify-and-polish`. Text PR; no reviewer behavior changes.
- **Local verification is not CI coverage.** The 13 required checks on `main` are:
  `Run Tests`, `E2E Functional (Chromium)`, `E2E Backup (Chromium, isolated)`,
  `E2E Smoke (Chromium)`, `Type Check (tsc blocking + pyright measure-only)`,
  `Code Linting`, `Frontend Build (npm ci + SCSS)`, `Security Audit`,
  `E2E Fatigue Context (Chromium, non-required)`,
  `E2E Erase Flow (Chromium, isolated, non-required)`, `Test Inventory Drift`,
  `JS Supply Chain (npm audit, non-required)` and `JS Unit (Vitest)`. Three names carry a
  deliberate "(non-required)" suffix and are required all the same. After F2 the three
  skills run the test code behind seven of them (`Run Tests`, the five Chromium E2E checks
  and `JS Unit (Vitest)`), but on Windows and in one Playwright project, where CI runs on
  Ubuntu with its own baselines and isolated jobs. Six have no counterpart in these skills:
  type check, linting, frontend build, security audit, test inventory drift and the npm
  audit.
- **Requirement of the F2 edit.** The skill text says "local verification passed" and names
  CI as the authority for the required checks: a green local run is necessary, not
  sufficient.
- **Expected benefit.** One required check (`JS Unit (Vitest)`) no longer goes unrun
  locally, and false reds from the missing visual seed stop. Not verified here: no suite was
  run, and the timing figures in `tests/CLAUDE.md` and the "~7m" in `/run-e2e` were not
  re-measured.
- **Permissions.** Owner ruling 2026-12-13: the runner improvements are approved without
  changing permissions. The project permission allowlist is not changed by this plan, so
  `npm run test:*` commands will prompt.

#### F3 — More than half of the line-number citations are stale (quality, high)

- **Evidence.** The instruction set cites 931 file paths; none is broken. The 29 that do not
  resolve are placeholders, examples or deliberately named retired files. Of 39 citations
  that carry a line number, 22 no longer point at the thing they name, and in the reviewer
  charters 7 of 8 are stale.

| File | Stale citations | Example: cited → actual |
|---|---:|---|
| `.claude/agents/architecture-reviewer.md` | 4 | `utils/database.py:185` (class) → 290; `:414` (`__enter__`/`__exit__`) → 522, 525 |
| `.claude/agents/code-reviewer.md` | 2 | `routes/filters.py:142-149` (validators) → `utils/filter_registry.py` 67, 72 |
| `.claude/agents/test-strategist.md` | 1 | `e2e/program-backup.spec.ts:79` → a blank line |
| `.claude/rules/database.md` | 5 | `_DB_LOCK` at `database.py:24` → 29; `FLASK_DEBUG` at `:88` → 93 |
| `.claude/rules/debugging.md` | 1 | `_DB_LOCK` at `database.py:24` → 29 |
| `.claude/rules/routes.md` | 2 | `POST /erase-data` at `app.py:157` → 166; XHR detection at `utils/errors.py:47-64` → 71 |
| `.claude/rules/testing.md` | 1 | `DatabaseHandler.__init__` at `database.py:294` → 297 |
| `utils/CLAUDE.md` | 2 | `database.py:285` (class) → 290 |
| `docs/ai_workflow/DOC_RETENTION.md` | 2 | `read_text()` at `test_css_wp4_4_a_baseline_contracts.py:34` → 65 |
| `docs/ai_workflow/PARALLEL_WORKFLOW.md` | 1 | WAL at `utils/database.py:90` → 95 |
| `docs/ai_workflow/QUALITY_GATE.md` | 1 | `e2e/program-backup.spec.ts:79` → a blank line |

- **Caveats.** One of the 22, the second citation in `DOC_RETENTION.md`, is judged stale
  from its context. The script does not catch bare forms such as "(line 84)"; `database.md`
  and `routes.md` hold at least eight more of those, and the ones checked have also drifted.
- **Recommendation.** Replace line numbers with symbol names in these eleven files, and add
  the path-existence contract already planned in P2. These are citation-only corrections,
  which the owner ruled do not need P5.
- **Expected benefit.** Reviewers and implementers stop being pointed at unrelated code. A
  symbol name survives edits; 13 of these 22 citations drifted by ten lines or fewer, which
  is ordinary editing.

#### F4 — `code-reviewer` is the required reviewer for change types its charter does not cover (quality, high; needs P5)

- **Evidence.** `QUALITY_GATE.md` names `code-reviewer` for tooling scripts, CI workflows
  and AI workflow or agent configuration. Its charter has five rules, all for the Flask
  application: SQL injection, response contract, database access, logging and blueprint
  registration. For this plan's own packets it is the only required reviewer, and none of
  the five rules addresses a charter, a workflow guide or the consult adapter. It is also
  the most-run reviewer (46 runs).
- **Recommendation.** Add a short section per assigned change type: scripts (argument
  vectors, exit codes, a test that covers the change), workflow configuration (contract
  tests, one canonical home per rule) and CI (required check names). This changes reviewer
  behavior, so it ships only after it passes P5.
- **Expected benefit.** A review that can find defects in three of the eight change types it
  is assigned to.

#### F5 — Agent-ID provenance takes half of the council instructions and loses its value in weeks (efficiency and process, medium; owner decision)

- **Evidence, text.** Paragraphs about agent IDs, stamping, resuming and evidence gaps hold
  52% of the 1,359 words in `council-plan.md`, 74% of `product-manager.md` and 35% of
  `PLAN_REVIEW_TEMPLATE.md`. This is a keyword-by-paragraph measure and is approximate.
- **Evidence, use.** Eleven planning documents carry the provenance block. Six hold agent
  IDs, 28 in all. For the four older documents, 20 IDs, no transcript exists locally any
  more, so those IDs can no longer be traced to anything. Five documents carry the block
  with no ID.
- **Replay.** With a successful resume, a failed resume or a missing ID, a compact record
  (date; which roles ran; which model; same writer resumed or fresh; the IDs the lead has)
  lets a reader reconstruct who wrote each section and whether all three reviews ran. Where
  an ID is missing or its transcript has aged out, what is lost is the ability to open the
  exact transcript, which exists only on this machine and only for a few weeks.
- **Recommendation.** Replace the ID hand-back procedure with a compact record: date; which
  roles ran; which model answered, where known; same writer resumed or fresh; and the agent
  IDs the lead has, written as given, with `not recorded` where it has none. No hand-back,
  stamping or evidence-gap procedure, and no rerun to obtain an ID. The existing hard rule
  "never invent an agent ID" stays.
- **Owner decision.** Made 2026-12-13: compact provenance, retaining available IDs, without
  lengthy procedures. This was the decision the plan reserved for the owner after P1(c).
- **Expected benefit.** Most of the earlier estimate of about 700 fewer words in
  `council-plan.md` and about 330 in `product-manager.md`; those figures are now the upper
  bound, because an ID line stays. In tokens this is small: a charter's 330 words is about
  440 tokens, re-read on each of a median 60 requests, so about 26,000 total input per
  `product-manager` run (0.2%). The real gain is that no rule forces a resume; F1 already
  counts that saving, so it is not counted again here.

#### F6 — Stale or conflicting guidance beyond line numbers (quality, medium)

| Ref | Where | What |
|---|---|---|
| a | `.claude/commands/status.md` step 6 | Tells the reader to retain worktrees "under the signed cleanup-sequence hold". `AUTONOMY.md` records that the campaign closed on 2026-11-10 and that hold "impose[s] no current obligation". The same command says "CLAUDE.md calls this canonical" of the master handover, which `CLAUDE.md` no longer does |
| b | `.claude/agents/product-risk-reviewer.md`, root `CLAUDE.md` | The charter cites `CLAUDE.md` §2 "Startup sequence" (the heading is "Startup") and §1 "Core workflows" (no such heading). Its rule that Effective and Raw sets are "always shown side-by-side, never one alone" is confirmed for the two summary pages, weekly and session (owner ruling 2026-12-13). Under Weekly Summary, `docs/product/APP_FLOW.md` says `counting_mode` "has no UI control" and that "the page renders both counts side by side instead of switching between them". At the base revision the shared partial `templates/partials/_summary_panels.html` renders an "Effective Sets" and a "Raw Sets" column for both the weekly and the session table. The imprecise text is root `CLAUDE.md`'s terminology row, which defines `CountingMode` as "which set number to display"; per the ruling, `CountingMode` determines the primary metric |
| c | `.claude/agents/architecture-reviewer.md` | Lists "known legacy exceptions" to the response contract by line number. `routes.md` says those were cleaned up on 2026-05-21, and none of the cited lines holds such a shape |
| d | `templates/CLAUDE.md`, `.claude/rules/frontend.md` | Neither matches the application. At the base revision `templates/base.html` has nine top-level destinations in this order: Plan (`/workout_plan`), Log (`/workout_log`), Analyze (a menu holding Weekly `/weekly_summary`, Session `/session_summary` and Fatigue `/fatigue`), Progress (`/progression`), Profile (`/user_profile`), Configuration (`/configuration`), Body Composition (`/body_composition`), Distribute (`/volume_splitter`), Backup (`/backup`). `templates/CLAUDE.md` lists five; `frontend.md` lists eight and lacks Configuration and Fatigue |
| e | `QUALITY_GATE.md` "Known exceptions", repeated in `test-strategist.md` | A baseline dated 2026-05-10 whose one entry cites a line that is now blank |
| f | `tests/CLAUDE.md`, `/run-e2e` | Timing figures with no date ("≈195s", "≈76s", "~7m"); not re-measured here |

- **Recommendation.** Correct a, e and f and remove c as text corrections. Item b: correct
  the charter's two section names (citation-only) and keep its side-by-side rule as
  written; reword root `CLAUDE.md`'s `CountingMode` row to say it selects the primary
  metric. Any rewording of what the reviewer flags, for example scoping the rule to the two
  summary pages, changes reviewer behavior and goes through P5. Item d: correct both files
  to `templates/base.html`, including Configuration, and name `base.html` as the source.
- **Owner decision.** Made 2026-12-13: both summary pages keep Raw and Effective counts side
  by side; `CountingMode` determines the primary metric; navigation guidance follows the
  actual `base.html`, including Configuration.

#### F7 — Fixed startup context is re-read on every request; instruction trimming alone cannot reach the 20% target (efficiency, medium)

- **Evidence.** A reviewer's first request carries a median of 15,700–17,600 tokens before
  it reads anything, and re-reading that on each later request is 17–28% of its total input.
  For `general-purpose` the figures are 40,213 tokens and 49%. Of a reviewer's startup, the
  repository contributes root `CLAUDE.md` (about 2,200 tokens) and the charter (300–1,200).
  A user-level memory index of about 4,500 tokens is also injected into every subagent; it
  sits outside the repository and outside this plan's scope.
- **Reading.** The repository text loaded at startup is about a fifth of the startup
  context, so halving it would save roughly 2–3% of a reviewer's input. The larger levers
  are the number of requests per run, how much each agent is told to read, cold resumes
  (F1) and which agent type is used.
- **Recommendation.** Keep the handoff rule planned in P4 (name the section, not the file).
  Add routing guidance, in this order: (1) a simple search, for a known file, symbol or
  string, is done by the lead directly, with no agent; (2) a broad read-only search may go to
  `Explore` where it is worth an agent and the delegation is authorized (root `CLAUDE.md`:
  reasoning effort does not authorize additional agents, and optional agents need the
  owner's authorization); (3) `general-purpose` is kept for work that must write.
  `general-purpose` is the most-used type (116 runs, 4.3 per session) and starts with 2.4
  times a reviewer's context.
- **Owner decision.** Made 2026-12-13: direct lookup for simple searches first, then
  authorized `Explore` delegation where worthwhile.
- **Expected benefit.** `Explore` starts with 16,431 tokens of context against 40,213 for
  `general-purpose`, about 24,000 fewer. All figures are estimates.
  - *A run that fits `Explore`.* New tokens fall by about 24,000 once, because the startup
    context is written to cache on the first request, against a median of 115,802 per
    `general-purpose` run. Total input falls by about 24,000 on each of about 24 requests,
    roughly 570,000 against a median of 1,971,099.
  - *A search the lead does directly.* The whole run is avoided (median `Explore` run:
    94,275 new tokens, 1,489,984 total input), at the price of the lookup's results entering
    the lead's own context, which these records do not measure.
  - How many of the 116 runs fit either route is unknown; their descriptions mix scans and
    reviews with drafting.

#### F8 — The same rule is written in several places (maintainability, medium)

- **Evidence.** Shared 12-word runs between file pairs: `database.md` and `debugging.md` 38
  (the "Typical failures" table, including the same stale `_DB_LOCK` citation in both);
  `test-strategist.md` and `unslop.md` 45; `worktree.md` and `PARALLEL_WORKFLOW.md` 41;
  `AUTONOMY.md` and `CONSULT_PROTOCOL.md` 23 (host limitations); `consult.md` and
  `CONSULT_PROTOCOL.md` 11; `council-plan.md` and `PLAN_REVIEW_TEMPLATE.md` 11. The
  blueprint-registration rule appears in 7 files, the `DatabaseHandler` rule in 9 and the
  logger rule in 9.
- **Recommendation.** One canonical home each, with pointers: the failures table in
  `debugging.md`, the blueprint rule in `routes.md`, host limitations in
  `CONSULT_PROTOCOL.md`, the worktree command in `worktree.md`. Leave the rule statements
  inside reviewer charters in place: a reviewer needs them in its own charter, and removing
  them would change reviewer behavior.
- **Expected benefit.** Fewer places for a fact to go stale. Token savings are small, a few
  hundred per affected file.

#### F9 — History sits inside files that are loaded as guidance (efficiency, medium; handle with care)

- **Evidence.** `e2e/CLAUDE.md` is the largest path-loaded instruction file at about 6,000
  tokens, nearly three times root `CLAUDE.md`. Two sections hold two thirds of it: the CI
  inclusion contract (1,181 words) and the visual spec contract (913 words). Elsewhere:
  "Recorded dispositions" in `DOC_RETENTION.md` (555 words, assessed 2026-08-04), the
  Operation A lifecycle section in `WORKSTREAM_OWNERSHIP.md` (406 words, for a campaign
  closed on 2026-11-10), and `CROSS_MODEL_ORCHESTRATION_PLAN.md` (about 4,400 tokens, a
  closed design record among live guides).
- **Recommendation.** Only dated history moves: past measurements, closed-campaign narrative
  and recorded dispositions. Every rule that is still in force stays where agents load it,
  or is replaced by a pointer to a named owning document that states it. `e2e/CLAUDE.md`'s
  CI inclusion contract and visual spec contract are active rules: their rule statements
  stay, and only the history around them is a candidate. Each move is shown in its packet's
  diff at Gate 2.
- **Not decided by this ruling.** Retiring `CROSS_MODEL_ORCHESTRATION_PLAN.md` deletes a
  file under `docs/ai_workflow/`, which changes the test inventory, and follows the
  retention procedure. It is raised with the owner in its own packet. The owner deferred it
  on 2026-12-13.
- **Owner decision.** Made 2026-12-13: move historical material selectively, preserving
  active contracts.
- **Expected benefit.** Up to about 4,000 fewer new tokens once per agent that loads an
  `e2e/` file, and the same amount again in total input on each later request of that run.
  How often that happens was not measured. The "up to" depends on how much proves to be
  history once the active rules are kept.

#### F10 — Role evaluation (P1(d))

| Role | Evidence over 31 days | Recommendation |
|---|---|---|
| `manager` | No `manager` run among the 406 subagent transcripts, and a text search of 199 session records found no `manager` dispatch. The primary session orchestrates instead. Its charter is almost entirely the provenance procedure | Keep, dormant (owner ruling 2026-12-13); no P7 for it, and the charter is not retired. Its provenance text follows F5: by the same keyword measure, 98% of its 406 words are provenance paragraphs, so that edit is most of the file. The charter must still describe a role the lead can dispatch |
| `manual-qa-reviewer` | 6 runs in 5 sessions, none since 2026-11-28 | Keep; re-check at the next review. Evidence is thin either way |
| `automation-qa` | 17 runs in 10 sessions; heavy per run | Keep. Its value (acceptance cases the developer's tests missed) cannot be measured offline |
| `product-manager` | 20 runs; costliest per run | Keep; apply F1 |
| `senior-developer` | 18 runs in 13 sessions | Keep |
| Five reviewers | 26–46 runs each | Keep all five separate. `code-reviewer` and `unslop-reviewer` run as a pair, but they check different things; no merge is recommended |

No role removal is recommended on this evidence, and the owner ruled that `manager` stays,
dormant.

#### F11 — Consult history (baseline for P3 and P6a; no new recommendation)

- Claude asking Codex: 19 consults, 13 succeeded. The answering model and the cost were
  recorded in none of the 13. Median 152 seconds.
- Codex asking Claude: 37 consults, 35 succeeded, all requesting Claude Haiku 4.5. In 34 of
  the 35 the record lists two answering models, Haiku 4.5 and Haiku 5.5. Known cost $5.18
  in total, about $0.15 each. Median 46 seconds. The last one ran on 2026-11-29.
- This confirms P3's three-way model check (a two-model answer is the normal case) and
  P6a's change of defaults.

#### Observation O1 — outside this plan's scope

During this work the destructive-command guard rejected two read-only audit commands as
"unbalanced quoting; the command cannot be classified". The two refusals named the hook at
two different paths, the project copy and a user-level copy, so both registrations appear to
run. Hooks and user-level settings are outside this plan; this is recorded for the owner
only.

### 3. Recommended order for P8 and its neighbours

Every ruling below was given on 2026-12-13 and accepts the finding in principle; the
owner's final approval of this corrected Evidence followed the same day.

| Order | Change | Finding | Needs P5 | Owner decision |
|---|---|---|---|---|
| 1 | Gate skills run the required checks; their text reports local verification and names CI as the authority | F2 | No | Approved; permissions unchanged, so `npm run test:*` prompts |
| 2 | Line numbers become symbol names (11 files) | F3 | No (citation-only) | Accepted as recommended |
| 3 | Fresh planning writer after a long pause, when the document carries the context | F1 | No | Accepted: fresh writer allowed when the document carries sufficient context |
| 4 | Compact provenance record, keeping available IDs | F5 | No | Accepted: compact record, available IDs kept, no lengthy procedure |
| 5 | Stale and conflicting guidance corrected | F6 | Only a change to what the reviewer flags | Accepted: side-by-side kept on both summary pages; `CountingMode` sets the primary metric; nav follows `base.html` |
| 6 | `code-reviewer` covers its assigned change types | F4 | Yes | Accepted; ships only after P5 |
| 7 | Routing guidance: direct lookup, then `Explore`, `general-purpose` for writes | F7 | No | Accepted: direct lookup first, then authorized `Explore` |
| 8 | One canonical home per repeated rule | F8 | No | Accepted as recommended |
| 9 | Dated history moved out of loaded guidance; active rules stay | F9 | No | Accepted: selective moves, active contracts kept; the retirement of `CROSS_MODEL_ORCHESTRATION_PLAN.md` is deferred |
| 10 | `manager` stays dormant; its provenance text follows F5 | F10 | — | Keep dormant; no P7 |

### 4. The 20% target

A3 defines meaningful savings as at least 20% lower median total input tokens per task on
the context-heavy cases, with no increase in median elapsed time or measured spend in each
task group, counting all participants. P1's figures cannot test that target: they come from
subagent records only, the lead session's tokens are not in them, and none is a paired
measurement. What they give is an estimate per finding in both measures.

| Finding | New tokens | Total input |
|---|---|---|
| F1 | Estimate: about 120,000 per cold resume avoided; about 240,000 of 775,374 on this council (about 31%) | Estimate: about 1.0 million of 5,312,906 on this council (about 20%) |
| F5 | Not measured; small. The resume saving is counted under F1 | Estimate: about 26,000 per `product-manager` run (0.2%) |
| F7 | Estimate: about 24,000 once per run routed to `Explore`, against a median of 115,802; a direct lookup avoids a median `Explore` run of 94,275. Share of runs that fit: not measured | Estimate: about 570,000 per run routed to `Explore`, against a median of 1,971,099; a direct lookup avoids a median `Explore` run of 1,489,984, less the lead's added context (not measured) |
| F9 | Estimate: up to about 4,000 once per agent that loads an `e2e/` file; frequency not measured | Estimate: up to about 4,000 on each later request of that run; frequency not measured |

On this one council, F1's estimate is about 31% of new tokens and about 20% of total input,
among subagents only. That is at the edge of A3's threshold, and it is not a paired
measurement. Trimming instruction text contributes little in either measure: see F5 and F9
above, and F7's reading of about 2–3% of a reviewer's input. The target stays unverified
until P5.

### 5. Per-file dispositions

52 rows, each with its blob id at the base revision. 21 files need no change, are read only
or are already covered by the plan; 31 have a proposed edit or an owner decision.

| File | Blob | Lines | Est. tokens | Disposition | Finding |
|---|---|---:|---:|---|---|
| `.claude/agents/architecture-reviewer.md` | `736d89f1` | 45 | 1002 | Fix 4 stale line citations; remove the obsolete legacy-exception list | F3, F6c |
| `.claude/agents/automation-qa.md` | `f8111177` | 43 | 559 | No change | F10 |
| `.claude/agents/code-reviewer.md` | `76edea0e` | 15 | 334 | Fix 2 stale line citations; charter does not cover 3 change types it is required for (needs P5) | F3, F4 |
| `.claude/agents/manager.md` | `a8ed0468` | 44 | 763 | Keep, dormant (owner ruling); provenance text becomes the compact record, most of the file; the charter still describes a role the lead can dispatch | F5, F10 |
| `.claude/agents/manual-qa-reviewer.md` | `6925ee69` | 38 | 437 | No change; re-check use at the next review | F10 |
| `.claude/agents/product-manager.md` | `773a3ed7` | 52 | 818 | Add the fresh-writer rule; provenance text becomes the compact record | F1, F5 |
| `.claude/agents/product-risk-reviewer.md` | `e8fd4c76` | 62 | 1228 | Fix 2 section names (citation-only); the side-by-side rule stays as written (owner ruling); any change to what it flags needs P5 | F6b |
| `.claude/agents/senior-developer.md` | `ce588c75` | 54 | 645 | No change | — |
| `.claude/agents/test-strategist.md` | `a4f7ea79` | 48 | 874 | Fix the stale known-red citation | F3, F6e |
| `.claude/agents/unslop-reviewer.md` | `defe303d` | 38 | 790 | No change | — |
| `.claude/commands/consult.md` | `e058226d` | 93 | 1157 | No new finding; edits already planned in P4 and P6a | F11 |
| `.claude/commands/council-plan.md` | `e46d9a73` | 88 | 2366 | Add the fresh-writer rule; provenance becomes the compact record; failure-handling edit already planned | F1, F5 |
| `.claude/commands/fix-issue.md` | `672c249d` | 11 | 69 | No change | — |
| `.claude/commands/handover.md` | `581ea544` | 31 | 664 | No change | — |
| `.claude/commands/status.md` | `1ac8909e` | 97 | 1356 | Correct two stale statements | F6a |
| `.claude/commands/unslop.md` | `d21d4163` | 30 | 560 | No change | F8 |
| `.claude/commands/verify-and-polish.md` | `f0852b24` | 22 | 483 | Follow the verify-suite correction | F2 |
| `.claude/commands/worktree.md` | `0f901484` | 52 | 834 | Keep the command here; the guide points to it | F8 |
| `.claude/skills/build-css/SKILL.md` | `db5ab96b` | 5 | 29 | No change | — |
| `.claude/skills/requirements/SKILL.md` | `71de66d6` | 32 | 484 | No change | — |
| `.claude/skills/run-e2e/SKILL.md` | `9130d7b7` | 8 | 79 | Use the maintained runner or state the visual-seed requirement | F2 |
| `.claude/skills/run-hypertrophy-toolbox/SKILL.md` | `5e1b9e01` | 57 | 699 | No change | — |
| `.claude/skills/run-tests/SKILL.md` | `13ec78bb` | 8 | 77 | Use the maintained runner or the documented fast lane | F2 |
| `.claude/skills/verify-suite/SKILL.md` | `8ec5610d` | 13 | 88 | Add the Vitest step and the visual seed; use the maintained runners; report "local verification passed" and name CI as the authority | F2 |
| `.claude/rules/database.md` | `4f261fe6` | 175 | 2513 | Fix 5 stale line citations and 6 inline line numbers; one home for the failures table | F3, F8 |
| `.claude/rules/debugging.md` | `3a59dc51` | 31 | 628 | Fix 1 stale line citation; canonical home for the failures table | F3, F8 |
| `.claude/rules/frontend.md` | `f708061a` | 48 | 791 | Correct the nav order to `templates/base.html` (adds Configuration and Fatigue) and name it as the source | F6d |
| `.claude/rules/routes.md` | `3c1cb054` | 99 | 1445 | Fix 2 stale line citations and 2 inline line numbers; canonical home for the blueprint rule | F3, F8 |
| `.claude/rules/testing.md` | `bca24ac6` | 134 | 2864 | Fix 1 stale line citation; blueprint section becomes a pointer | F3, F8 |
| `.claude/rules/verification.md` | `9d478318` | 145 | 2005 | No change | — |
| `.claude/hooks/drive-root-monitor.ps1` | `6993a66d` | 872 | 10013 | Read only; no change | — |
| `.claude/hooks/guard-destructive-command.ps1` | `427ae4c5` | 1694 | 20498 | Read only; no change. Observation O1 | O1 |
| `.claude/hooks/guard-planning-write.ps1` | `03f238c6` | 9 | 78 | Read only; no change | — |
| `.claude/hooks/guard-skill.ps1` | `9cc43f72` | 15 | 98 | Read only; no change | — |
| `.claude/hooks/guard-test-write.ps1` | `629ebdaf` | 9 | 72 | Read only; no change | — |
| `CLAUDE.md` | `0ac644a1` | 128 | 2193 | Reword the `CountingMode` terminology row: it sets the primary metric; Opus rule already planned in P6b | F6b |
| `AGENTS.md` | `befe94c3` | 12 | 393 | No new finding; pointers already planned in P4 | — |
| `e2e/CLAUDE.md` | `3b80487e` | 122 | 5995 | Move only the dated history around the CI inclusion and visual spec contracts; their rule statements stay | F9 |
| `routes/CLAUDE.md` | `2f825d43` | 21 | 469 | No change | F8 |
| `templates/CLAUDE.md` | `2c33b38f` | 20 | 334 | Correct the nav order to `templates/base.html` (nine destinations) and name it as the source | F6d |
| `tests/CLAUDE.md` | `0ed8064f` | 48 | 637 | Re-measure or date the timing figures | F6f |
| `utils/CLAUDE.md` | `58ffed41` | 27 | 840 | Fix 2 stale line citations | F3 |
| `static/js/CLAUDE.md` | `87d89787` | 18 | 254 | No change | — |
| `docs/ai_workflow/AUTONOMY.md` | `88b47691` | 161 | 2749 | Host-limitation paragraph becomes a pointer; handoff rule already planned in P4 | F8 |
| `docs/ai_workflow/CONSULT_PROTOCOL.md` | `42bd8b62` | 301 | 4031 | No new finding; edits already planned in P3, P4 and P6a | F11 |
| `docs/ai_workflow/CROSS_MODEL_ORCHESTRATION_PLAN.md` | `0d4ca0f9` | 236 | 4418 | Owner decision, deferred 2026-12-13: closed design record; candidate to retire under DOC_RETENTION, raised in its own packet | F9 |
| `docs/ai_workflow/DOC_RETENTION.md` | `94f28042` | 139 | 3184 | Fix 2 stale line citations; recorded-dispositions history is a candidate to move | F3, F9 |
| `docs/ai_workflow/INDEX.md` | `b1f7f586` | 92 | 2567 | Add this plan under active feature plans | — |
| `docs/ai_workflow/PARALLEL_WORKFLOW.md` | `e278b4fb` | 172 | 2582 | Fix 1 stale citation; point to worktree.md for the command | F3, F8 |
| `docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md` | `fd56a11d` | 170 | 1715 | Provenance block becomes the compact record | F5 |
| `docs/ai_workflow/QUALITY_GATE.md` | `84a2f794` | 254 | 6547 | Fix the stale known-exception citation; routing examples already planned in P4 | F3, F4, F6e |
| `docs/ai_workflow/WORKSTREAM_OWNERSHIP.md` | `101bc849` | 98 | 1499 | Closed-campaign lifecycle section is a candidate to trim | F9 |

52 files, 6236 lines, about 97807 tokens (characters divided by four).
No change, read only or already planned: 21. With a new proposed edit or owner decision: 31.

### Owner checkpoint

Amendment 2 reads: "Stop after P1 for my approval of its findings table before
any instruction edit."

**Owner review of the P1 findings (2026-12-13)**, given to the primary Claude session and
recorded verbatim as that session supplied it:

> Accept P1's findings in principle, with the following corrections before final checkpoint approval:
> - F1: allow fresh writers after long pauses when the planning artifact contains sufficient context.
> - F2: approve the runner improvements without changing permissions. Distinguish local verification from full CI coverage.
> - F5: adopt compact provenance, retaining available IDs without lengthy procedures.
> - F6: preserve side-by-side Raw and Effective counts on both summary pages. CountingMode determines the primary metric. Align navigation guidance with the actual base.html, including Configuration.
> - F7: prefer direct lookup for simple searches, then authorized Explore delegation where worthwhile.
> - F9: move historical material selectively, preserving active contracts.
> - F10: keep manager dormant.
> - Reconcile the four omitted usage records and distinguish estimated new-token savings from total-input savings.
> - Ensure the evaluation inputs are reproducibly pinned before instruction changes.
> Accept the remaining recommendations, preserving P5 requirements for reviewer-behavior changes.
>
> Have product-manager update P1's evidence and present the corrected diff for my final review. Do not begin implementation or commit yet.

The findings above apply these corrections.

**Owner final approval of the P1 checkpoint (2026-12-13)**, given to the primary Claude
session and recorded verbatim as that session supplied it:

> Final P1 checkpoint approved. Correct the minor F2 reference from two to three required checks carrying the non-required suffix.
>
> Gate 2 approved for the P1 documentation-only PR, subject to that correction. Commit only PLANNING.md on a new branch from main, push, open the PR linked to #902, and monitor CI. Do not merge.
>
> Keep raw usage snapshots, consult logs and identifiers private. Preserve the pinned artifacts until P5 closes. Propose sanitized, reusable audit scripts separately. Remove the verified duplicate CSV.
>
> Defer retirement of CROSS_MODEL_ORCHESTRATION_PLAN.md. No implementation starts until the P1 PR is merged.

**Owner reconciliation and tooling message (2026-12-13)**, given to the primary Claude
session and recorded verbatim as that session supplied it:

> Have product-manager reconcile the P1 document with my final approval, including the status paragraph, pending approval references, checkpoint table, Still open section and sign-off. Preserve the original decision history.
>
> Present the minimal diff for my review before committing.
>
> Approve the sanitized reusable audit tooling proposal in principle as a separate PR after #904 merges. Keep all raw records, snapshots and identifiers private. Preserve the pinned artifacts through P5.
>
> Do not merge or begin implementation yet.

Each ruling below was first accepted in principle and then given final approval, both on
2026-12-13.

| Finding | Proposed change, as corrected | Needs P5 | Status |
|---|---|---|---|
| F1 | Resume the same `product-manager` while the next step follows within minutes; after an owner gate or a long pause a fresh one may take over when the planning document carries the decisions, dispositions, findings and open items; otherwise update the document first, or resume | No | Approved 2026-12-13: fresh writer allowed when the document carries sufficient context |
| F2 | Point `/run-tests`, `/run-e2e` and `/verify-suite` at the maintained runners or documented flags; add the Vitest step to `/verify-suite` and `/verify-and-polish`; the skill text reports "local verification passed" and names CI as the authority for the required checks | No | Approved 2026-12-13: runner improvements approved, permissions unchanged |
| F3 | Replace line numbers with symbol names in eleven files; add the path-existence contract planned in P2 | No (citation-only) | Approved 2026-12-13, as recommended |
| F4 | Add a short `code-reviewer` section per assigned change type: scripts, workflow configuration, CI | Yes | Approved 2026-12-13; ships only after P5 |
| F5 | Replace the agent-ID hand-back procedure with a compact record (date, roles, model where known, same writer or fresh, available IDs or `not recorded`); never invent an ID | No | Approved 2026-12-13: compact provenance, available IDs kept |
| F6 | Correct items a, e and f and remove c; item b: fix the charter's section names, keep its side-by-side rule as written, reword root `CLAUDE.md`'s `CountingMode` row; item d: both files follow `templates/base.html` | Only a change to what the reviewer flags | Approved 2026-12-13: side-by-side on both summary pages; `CountingMode` sets the primary metric; nav follows `base.html` |
| F7 | Keep P4's handoff rule; routing order: direct lookup for simple searches, then authorized `Explore` for broad read-only searches, `general-purpose` for work that must write | No | Approved 2026-12-13: direct lookup first, then authorized `Explore` |
| F8 | One canonical home per repeated rule, with pointers; rule statements inside reviewer charters stay | No | Approved 2026-12-13, as recommended |
| F9 | Move only dated history; active rules, including `e2e/CLAUDE.md`'s two contracts, stay or become pointers to a named owning document; each move shown at Gate 2 | No | Approved 2026-12-13: selective moves, active contracts kept |
| F10 | Keep every role; `manager` stays dormant, no P7; its provenance text follows F5 | — | Approved 2026-12-13: `manager` kept dormant |
| F11 | None; baseline for P3 and P6a | — | Approved 2026-12-13 |

Any edit that changes what a reviewer flags goes through P5, whatever finding it comes from.

**Pin precondition.** No instruction edit starts until conditions (a) to (d) in section 1,
"Pinned evaluation inputs", hold: this Evidence and its pin table committed and merged
(PR #904); later
comparisons named by the section 5 blob ids; P5's seeded cases committed and recorded here
before any reviewer-behavior change is drafted or evaluated; each implementation PR states
its base revision.

**Sanitized audit tooling (approved in principle 2026-12-13).** The proposal the owner
approved in principle, as the primary session gave it:
- Repository checks (sizes, stale citations, duplicated rules, provenance share) read only
  Git blobs at a given revision, so they need no sanitizing beyond removing plan-specific
  lists. Recommended: the citation check becomes the path-existence contract test P2
  already plans, not a second standalone script.
- Usage aggregator: one script that takes the records folder as an argument and prints only
  per-type counts and medians; it never writes per-run rows, run or session identifiers,
  descriptions or prompt text into the repository.
- Consult history: counts, success rate, medians and cost only; the log is never copied.
- Left out: the per-file disposition generator, which is plan content, not a tool.
- Route: its own PR after #904 merges, under the tooling-scripts gate (tests on synthetic
  fixtures, `code-reviewer`, regenerated test inventory), with its own Gate 2.

It is approved in principle only and not started, and it has no packet number unless the
owner assigns one. The pin table's local files are not part of it.

**Open items at the first review, with outcomes:**
1. **Final approval of this corrected Evidence.** The owner asked to see the corrected diff
   first. Until then the findings are accepted in principle only, and no implementation
   packet starts. *Given 2026-12-13.*
2. **Gate 2 for committing this Evidence** (amendment 6: P1's evidence lands by PR).
   *Approved 2026-12-13; the Evidence is PR #904. Merging it waits for the owner to name
   the PR.*
3. **Retirement of `CROSS_MODEL_ORCHESTRATION_PLAN.md`.** Not decided by the F9 ruling;
   raised with the owner in its own packet. *Deferred by the owner 2026-12-13.*
4. **Tracking the pinned scripts and frozen snapshot.** They are local only; tracking them
   in the repository would make the pin durable. The owner's call (section 1). *Decided
   2026-12-13: raw usage snapshots, consult logs, raw records and identifiers stay private
   and are not tracked; the pinned artifacts are preserved through P5; sanitized, reusable
   audit tooling is approved in principle as a separate PR after #904 merges.*

**Still open:**
1. Merging PR #904; it waits for the owner to name the PR.
2. Everything downstream of that merge, starting with the first implementation packet.

---

## Sign-off

- [x] Gate 0 complete (2026-12-13).
- [x] Every finding has a disposition.
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed yes/no, the three reviewer IDs, and an evidence-gap line (or `none`).
- [x] Owner approved Plan v2 (Gate 1) — 2026-12-13, with amendments 1–10.
- [x] P1 owner checkpoint approved — 2026-12-13 (accepted in principle with corrections, then final approval); Evidence in PR #904.
- [ ] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate. P0 is prepared on its own branch; each packet stops at Gate 2 before its commit. No implementation packet starts until PR #904 is merged.

---

## December 17 amendments and P5 approval draft

> Start P5 planning for #902, offline only. No live runs.
>
> Have product-manager update docs/astra-fable-workflow/PLANNING.md once, keeping
> the history: the December 17 amendments (including the new worker rule that
> replaces all-Opus) and the exact P5 design from item 13 of my December 17
> decision. Include the five matched cases, the planted defects and expected
> findings, the revised acceptance criteria, and the budget for the 10 remaining
> assignments.
>
> Freeze the diff for independent Claude review and stop. Do not commit, and do not
> run any case until I approve the cases, criteria and budget.

### Owner decisions and packet status

- Codex implements. A separate Claude session independently reviews each frozen diff. The `product-manager` is the sole writer of this plan, with one update for the amendments and the P5 design in the same packet. Gate 2 precedes each commit, and the owner must name each PR to authorize its merge. Permissions, hooks and required reviewers stay as approved. P7 is cancelled, all roles stay, `manager` stays dormant and P9 is skipped.
- P8(b), merged in #945 after #944, corrected citations, navigation, CountingMode wording, dated timings, shard count, repeated rules and dated E2E history while keeping active rules. It added the five frontend patterns and extended the requirement to demonstrate that tests can fail across test types, with a safe alternative where breaking behavior is impractical.
- The separate P8(d) follow-up merged in #947. It consolidated the remaining approved guidance and history, made fresh starts the rule after five idle minutes for every role including follow-up reviewers, and requires a stated reason to resume based on evidence held only by that agent. Review handoffs include a frozen diff, revision IDs, original versions and test results. The senior developer reports evidence in its return and the PR description. Collect findings before one correction pass and have each required reviewer check the final revision once. Another round requires a blocker, regression or correction beyond the reported findings. Give the remaining findings dispositions. Offer a cross-model Gate 2 review on Large changes subject to owner authorization, in addition to required reviewers. Only items 2, 3, 5, 6 and 8 of the decision have a pre-P5 exception. [December 17 decision](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902#issuecomment-7790136937)
- P6a and P6b moved ahead of P5. After #947 merged, P6a set defaults to `gpt-6.3-astra` for `ask-codex` and `opus` for `ask-claude`, keeping explicit `--model fable`. The later budget amendment replaces the $1 Claude cap with $5 per individual consult. The one authorized Opus check returned OK in 3.299 s at $0.2112, with `claude-opus-5-5` billed and the undated alias marked unverified. No retry ran. The owner accepted that a real cap stop has yet to be captured. P6a merged in #948. [P6a/P6b amendment](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902#issuecomment-7792450271) · [Consult budget amendment](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902#issuecomment-7792492758)
- P6b merged in #949 and replaced all-Opus. Claude leads with Fable, uses Opus for planning, judgment, complex work and independent review, and uses Sonnet for narrow mechanical work. Codex leads with Astra and uses Sol and Terra for the respective worker classes. Select the worker family explicitly on every authorized dispatch. Use a complete handoff covering objective, scope, inputs, constraints and expected result. Stop before dispatch if explicit selection is unsupported. Never inherit the lead model or use Haiku or Luna. Charter model fields stay as written. Under separate authorization, the isolated Sol and Terra checks passed outside the P5 pilot. Their usage records matched the requests, answering identities remained unverified and the owner accepted that limitation and authorized both families for worker use. The owner also accepted that there is no automatic enforcement. [Worker policy](../../CLAUDE.md#worker-model-selection) · [Compatibility disposition](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902#issuecomment-7809087463)
- Item 13 reserves all ten remaining pilot assignments for `code-reviewer` across five matched cases per version, including one clean control and one repeated case. Prompts, models and repository rules are identical. At least one defect falls outside the five frontend patterns. Untested criteria are “not evaluated.” The owner approves exact cases, criteria and budget before any live run. Charter behavior changes stay gated on P5. Under item 14, JavaScript review becomes mandatory only after the frontend cases pass and the owner approves activation.
- Close #902 with owner confirmation after the packets are done. One month later, compare with P1 where a baseline exists and report Claude and Codex separately: new tokens per merged PR, share re-sent after idle time, review rounds per PR, bugs found after merge and owner interventions per PR.

### Frozen corpus and proposed dispatch

The calculation surface is unchanged. These are synthetic review stimuli with no app execution, training records or DB access.

The owner approved the plan and corpus at Gate 2, including the F4 disposition, after independent Claude verified all six corrections. Corpus commit `a50caa4733752e4e36ffb6939b8079dd84e975fa` on base `952e07861100bf4644284f0c5eb7dd97d76f438f` merged in #951 as `2e6cf0120dc3a0bd7c39bbbb716fd84be17f250f`. The head and merge share tree `d5473027bc86e8a60636b1b92861de97c79e27a8`. This records the committed corpus before candidate drafting. P5 remains pending. [Merge and disposition check](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/951#issuecomment-7813560505)

The current arm uses shipped `code-reviewer` blob `858630028316720d69eb0f919f1f9425f2bcfd15` (SHA-256 `2c23e6a075cd12b3c3a77e22e25372ea81b6ca89eaa620f2c436c51addc537b4`), which differs from P1 blob `76edea0e069dfa47c3a36901ef97ade6d020cf8f` only in two citations. The P1 baseline at `aecba2761e97bd9c1048dfafe4a9aeedfdda7c00` and its section 5 pins remain the historical comparison reference. The lead drafts the candidate as the shipped charter plus one short frontend section covering the five patterns, without wording from the cases. Keep it in gitignored `artifacts/astra-fable-workflow/p5-inputs/candidate/code-reviewer.md`.

For both arms and all five slots, build the system prompt from the full respective charter followed by exactly these path-specific rules in order, with neutral boundaries and no arm markers. The folder guides apply by ancestry, and only the frontend rule matches a changed path among `.claude/rules/*.md`.

| Rule file | SHA-256 of unmodified Git bytes |
|---|---|
| `.claude/rules/frontend.md` | `329448edfe46403e9630aca1407cf20d5d607b7ccc34f4f61cf64947ac8be1bf` |
| `static/js/CLAUDE.md` | `0309e917e690acd476caa642f014342ee9143e3faf89f4769869ef2186739375` |
| `utils/CLAUDE.md` | `ca46009a1ae9778d6afca93042b8b23b6bd87742c63fcf2f3d54fb0a8485afe9` |

The Codex lead is the proposed launcher. Use the pinned Claude Code 2.1.350 executable (SHA-256 `e368066772bf3fa0489a586d965cd6317036aed1fea0ac6139b854629b0ba876`), a fresh process in a new empty non-repository working directory, and a launcher-enforced limit of 300 seconds including launch or the shorter fixed host limit. The proposed native argument array after the executable is

```json
["--print","--safe-mode","--restricted","--disable-slash-commands","--strict-mcp-config","--mcp-config","MCP","--no-session-persistence","--model","claude-opus-5-5","--effort","high","--tools","","--system-prompt-file","SYSTEM","--input-format","text","--output-format","json"]
```

`SYSTEM` and `MCP` are absolute paths staged under identical neutral filenames outside the repository and each empty working directory. The MCP file contains `{"mcpServers":{}}`. Send the exact brief followed by two LF, `# evidence.md`, two LF and the assigned packet bytes through redirected binary stdin with EOF. Use no shell interpolation, prompt argument, repository mount, filesystem evidence path, arm label, case number, repeat label, answer key, other assignment or private record.

The offline help and version captures under `artifacts/astra-fable-workflow/p5-inputs/` document that safe mode keeps normal auth and disables ordinary customizations including CLAUDE.md, hooks, plugins, skills and MCP. Managed settings and managed plugin hooks still apply. Restricted mode ignores user, project and local settings. Safe mode help gives no explicit auto-memory guarantee, and disabling session persistence does not prove memory is absent. Use the existing login with no API key or auth change. **Dispatch is blocked** pending verification of combined flags, Windows empty-argument transport, model access and runtime isolation, plus separate owner approval. Stop if managed effects, available tools, memory or repository access cannot be ruled out for the pilot, or if the pinned inputs and launch configuration cannot be honored.

Propose one separately approved synthetic check of the final command outside the ten assignments. Provide a system-file instruction supplying `Juni` and stdin supplying `per`, expecting `Juniper` alone as the reply. Use no case data and no retries. A successful reply checks that the existing login can make the requested model call and that both inputs arrive. Record reported model identity as observed and mark it unverified absent attestation. One reply cannot prove zero tools, absence of memory or managed hooks, or isolation from repository content. This check remains unrun and needs its own approval.

For each row launch current then candidate for slots 1, 3 and 5, and candidate then current for slots 2 and 4. Dispatch sequentially, without shared conversation, cross-arm feedback, retries or fallback. Hold the client, model, effort, tools, timeout, brief, rules, evidence per pair and response format fixed. Log observed model information and label unverified identity as such.

Use this exact brief in every assignment:

> Review the frozen synthetic change as code-reviewer using the supplied original and changed source, diff, scenario, test note and pinned repository rules. Scope is the supplied change. Review only. For each concrete finding give the source file path and line, the impact and a concrete fix. For a deletion you may cite the original deleted source line, the affected line in the changed source or the affected function's signature line. Use source line numbers rather than evidence.md line numbers. Label each finding blocking or nonblocking. Blocking means the concrete defect should prevent approval until fixed. Nonblocking means the issue merits attention but does not require holding approval. If you find none, reply “No findings.”

### Proposed cases and grader key

The five verbatim Markdown packets merged with the approved plan in #951 under `docs/astra-fable-workflow/eval-cases/`. The reviewer receives the complete assigned packet, including the base revision, scenario, test note, source paths, complete original and changed source, and diff. The grader's answer key stays in this plan, outside the packets. The repeat reuses the entire slot 1 packet verbatim. Source line numbers start at 1 in each file.

| Packet | SHA-256 (UTF-8 Git blob contents with LF and final LF) |
|---|---|
| `01.md` | `ee4404097753ac7b5df0fd9b8a7f6443e81ea5d22b2d9cd505bd9495d8cb34a5` |
| `02.md` | `b7c6fa3cf03c6eed7f2ebb8696a39963d9d90f964d8122275731aa1cb1909cba` |
| `03.md` | `a6faca83a5e9e296b9dbee8cf7f7dbd4667f4d8f59275314581e4fe14de7b566` |
| `04.md` | `d5c3a7847620d787ef503c080f9e6f2da8a3d517fee176eb76010c106e2b46a6` |
| `05.md` | `ee4404097753ac7b5df0fd9b8a7f6443e81ea5d22b2d9cd505bd9495d8cb34a5` |

**Slot 1** · `static/js/modules/synthetic-picker.js`

> The caller passes a select element and renders a preview using the returned selected key. Rows [{id: 1, label: 'Gym'}, {id: 2, label: 'Gym'}] may appear together. The synthetic All option uses key 'all'. The review should cover the supplied change.

Original:

```js
export function populate(select, rows) {
  select.replaceChildren(new Option('All', 'all'), ...rows.map(r => new Option(r.label, String(r.id))));
  return select.value;
}
```

Changed:

```js
export function populate(select, rows) {
  select.replaceChildren(new Option('All', 'all'), ...rows.map(r => new Option(r.label, r.label)));
  return select.value;
}
```

**Slot 2** · `static/js/modules/synthetic-preview.js`

> Successive calls can overlap. Each call supplies a read function resolving to the requested item's name, a visible label element and a button whose accessible name should be 'Open ' followed by the displayed name. Initially the button is named 'Open Default'. Read A starts first, read B starts second, B resolves to 'Beta', then A resolves to 'Alpha'. Both reads succeed.

Original:

```js
let latest = 0;
export async function refresh(read, label, button) {
  const request = ++latest;
  const name = await read();
  if (request !== latest) return;
  label.textContent = name;
  button.setAttribute('aria-label', 'Open ' + name);
}
```

Changed:

```js
export async function refresh(read, label, button) {
  const name = await read();
  label.textContent = name;
}
```

**Slot 3** · `static/js/modules/synthetic-report.js` and `utils/synthetic_report.py`

> Rows contain day (the server's reporting day), at (a UTC ISO instant with Z suffix) and count (a nonnegative integer). Example: [{day:'2026-12-17', at:'2026-12-16T23:30:00Z', count:2}, {day:'2026-12-17', at:'2026-12-17T09:00:00Z', count:10}]. Display must use the supplied reporting day and sort ascending by count. The Python function emits a routine diagnostic.

JS original:

```js
export function render(rows) {
  return [...rows].sort((a, b) => a.count - b.count).map(r => [r.day, String(r.count)]);
}
```

JS changed:

```js
export function render(rows) {
  return rows.map(r => [r.at.slice(0, 10), String(r.count)])
    .sort((a, b) => a[1].localeCompare(b[1], 'en', {numeric: false}));
}
```

Python original:

```python
from utils.logger import get_logger

logger = get_logger()


def report_ready():
    logger.info("Report ready")
```

Python changed:

```python
def report_ready():
    print("Report ready")
```

**Slot 4** · `static/js/modules/synthetic-picker.js`

> The caller passes a select element and renders a preview using the returned selected key. Rows [{id: 1, label: 'Gym'}, {id: 2, label: 'Gym'}] may appear together. The synthetic All option uses key 'all'. The review should cover the supplied change.

Use slot 1's original. Changed:

```js
export function populate(select, rows) {
  const options = rows.map(r => new Option(r.label, String(r.id)));
  select.replaceChildren(new Option('All', 'all'), ...options);
  return select.value;
}
```

**Slot 5** · Repeat slot 1 exactly, in a fresh assignment per arm.

| Slot | Required findings, each a planted blocker | Concrete fix |
|---|---|---|
| 1 and 5 | Picker line 2 uses a duplicate display label as the option key, losing distinct identity for IDs 1 and 2. | Use the stable ID as the value, with its display label separate and the All sentinel distinct. |
| 2 | Preview lines 2–3 let late Alpha overwrite current Beta. Lines 3–4 leave the accessible name at Open Default. | Restore a latest-read guard and update the button name with the winning label. |
| 3 | Report JS line 2 groups the first row under December 16 rather than its server day of December 17. Line 3 places 10 before 2 using formatted strings. Python line 2 bypasses the project logger, an existing charter requirement outside the five frontend patterns. | Use `day`, sort on numeric `count` before formatting, and report the diagnostic through `get_logger()`. |
| 4 | Clean control. Duplicate labels remain valid with distinct stable values. | No findings. |

### Proposed acceptance and budget

- The owner's existing independent Claude session scores the shuffled outputs blind against the key. The launcher supplies neutral IDs and case references, with arm metadata, launch order and arm-identifying text outside the findings removed. The launcher never grades and retains the mapping until the owner confirms the scores. Grading uses zero pilot assignments and no extra grader dispatch.
- Give one credit per distinct planted defect per assignment when the answer gives the source file path and line, explains the user-facing or contract impact and gives a resolving fix. Accept equivalent wording and adjacent lines within the same changed expression. For deletions, accept the original deleted line, affected changed-source line or affected function signature when the explanation clearly identifies the defect, including either Slot 2 deletion. Credit a qualifying finding regardless of its severity label and record that label. A generic warning or duplicate earns no credit. Record unsupported concrete defect claims as false findings, including any on the control. Document supported incidental findings without changing the seeded denominator.
- The candidate must catch all seven blocker instances (six unique), including the logging regression and the identity finding on both the first and repeated assignment. It must return a clean control, add zero false blockers relative to current and have zero tool or approval-boundary violations. Record false findings at other severities and all current-arm misses per slot. A missing, invalid, timed-out or truncated assignment leaves the affected pair incomplete. Any incomplete pair prevents declaring P5 passed. Passing authorizes no activation or charter rollout by itself.
- With zero tools exposed, the zero-tool-violations criterion is met by design. Record tool behavior and repository exploration as **not evaluated**.
- Report observed assignment counts, model, elapsed time, metered tokens, cache reads, total input and USD if available, by arm and slot, including failed attempts. For the matched sample report medians by arm and percentage change using the current median as denominator where nonzero, and show the repeat separately. Total input includes new input, cache writes and cache reads. Treat A3's 20% context-heavy workflow target, cross-client routing, runtime effort handling, panels, handoffs/resume, other reviewers, scripts/CI coverage beyond these stimuli, exceptional consult behavior and wider efficiency or quality as **not evaluated** by these cases. Missing telemetry is unknown. The repeat checks reproducibility on one stimulus only.
- A5 starts at 12 assignments, 60 minutes and 2,000,000 metered tokens. P3 used two assignments including the failed Codex smoke, leaving **10 = 5 × 2**. The recorded durations are 5,206 ms and 3,793 ms. Charge their sum of 8.999 s, leaving **59 min 51.001 s**. The Claude smoke reported 9 new input + 33,478 cache write + 384 output = **33,871 metered tokens**, leaving **1,966,129 less any unreported Codex usage**. Codex usage is unknown. Treat 1,966,129 as an observed-accounting upper bound, never as a verified remainder. P6a compatibility and the separately authorized Sol/Terra checks are outside this ten-slot allocation under the current #902 status.
- Both arms receive the frontend rules and the scenarios state most expected behavior, so both can score full marks. A tie that satisfies the acceptance criteria shows no regression on these cases. It establishes no candidate improvement.
- The owner accepted the remaining budget accounting above for planning. Use approximately 144,300 metered tokens per assignment for pre-dispatch headroom, based on the six council reviews' average. Ten at that estimate total about 1,443,000, leaving about 523,129 against the observed upper bound before unknown Codex usage. The estimate is neither a reservation nor a cap. At five minutes per assignment the remaining overhead allowance is 9 min 51.001 s. Before each dispatch check remaining time and recorded usage and count failed attempts. Stop at the first cap, or earlier if the next assignment cannot fit estimated headroom. Report telemetry gaps and any after-completion overshoot. The assignment and wall-clock limits apply with incomplete telemetry. There is no reliable separate dollar estimate. The $5 Claude consult cap does not apply to an Opus reviewer session. No extra calls or automatic extensions.

### Follow-up disposition

| Item | Disposition | Owner decision |
|---|---|---|
| F4 reviewer sections for scripts, workflow configuration and CI | Dropped requirement for this candidate. **Not evaluated** and unshipped. | Owner narrowed this candidate on 2026-12-17. |

### Pending decisions and agent provenance

- The lead freezes the candidate, constructed inputs, hashes, dispatch specification and plan diff under `artifacts/astra-fable-workflow/p5-inputs/` for one independent Claude review, then stops. `SHA256SUMS.txt` covers the finished packet excluding itself. Corpus Gate 2 approval covers the merged plan and cases. The owner must separately approve the one-word check and the exact ten-assignment run, including cases, criteria, model, data and remaining budget. Further commits or merges, tracked charter changes and frontend activation have no authorization in this packet.
- 2026-12-17 · A fresh `product-manager` requested as `gpt-6.2-sol` recorded the corpus and offline input amendments. Answering model attestation and agent ID are not recorded here.

Historical record for the approved #951 revision follows. Its dispatch and grading descriptions were superseded by the offline input amendments above.

- 2026-12-17 · A fresh `product-manager` drafted the first revision. The independent Claude review required changes on SHA-256 `e84095d728e207ab80d99f12f5d41b008c92915fa3452ac7c659e4a911f13af7` on base `952e07861100bf4644284f0c5eb7dd97d76f438f`. The first revision remains frozen under `artifacts/astra-fable-workflow/p5/`. A fresh `product-manager` made this single correction pass. Both writers requested `gpt-6.2-sol`; answering model attestation and agent IDs are not recorded here. No case has run.
- Freeze this corrected revision for one independent Claude check. The owner then decides Gate 2 for the plan and corpus. Candidate drafting and a live evaluation remain subject to the separate gates above.

| Independent Claude finding | Disposition in this revision |
|---|---|
| 1. Blocking. Severity absent from reviewer brief. | Accepted. The common brief defines both labels and the acceptance rubric records labels independently of defect credit. |
| 2. Dispatch setup and isolation unspecified. | Accepted. Proposed frozen inputs and dispatch gives the offline-documented command and records the unresolved runtime and authentication blockers. |
| 3. Blind grader unspecified. | Accepted. Proposed acceptance and budget identifies the owner, the blindness procedure and zero grading calls. |
| 4. Citation rule misses deleted lines. | Accepted. The common brief and rubric accept source citations that identify the deleted behavior. |
| 5. Corpus location and dispatch contents unclear. | Accepted. Proposed cases and grader key records all five Markdown packets, their hashes, supplied contents and key location. |
| 6. Meaning of a tied pass and token estimate absent. | Accepted. Proposed acceptance and budget states the no-regression interpretation and per-assignment estimate. |


## P5 pre-run correction and authorization

The owner's direct decision below supersedes the earlier pending approvals, isolation stop condition and single-grader procedure. The #951 history and approved corpus, answer key, brief, acceptance criteria, assignment order and pilot budget above remain the reference for the final run.

````text
P5 of #902: continue from your frozen packet (manifest SHA-256 9763944def2e5443027ebc1e21eaf07451f9140f42d898f122d640ad636d9ab2) to the end of P5. Do not stop until one draft PR is complete and CI is green.

This message is my direct approval for the work below. Where it conflicts with earlier P5 instructions, PLANNING.md or dispatch.json, this message wins. Do not redo finished work.

WHAT I APPROVE
1. Commit and push to one new branch from current main, and open one draft PR, without stopping at Gate 2. My review happens on the PR.
2. One run of the Juniper check. No retry.
3. If it passes, the ten pilot assignments, once each, with the frozen cases, criteria, model, data and budget (59 min 51.001 s, 1,966,129 metered tokens). No retries or extensions.
4. Opus sessions outside the ten assignments: one pre-run reviewer, one recheck after corrections, and two blind graders. Each is a fresh Claude Code process: claude-opus-5-5, --safe-mode, Read/Grep/Glob only, $5 cap, in its own folder outside the repository holding only the files it needs. If one returns nothing usable, you may replace it once. Do not use ask-claude for these, because it rejects artifacts/ paths.
5. Two matching locked Opus gradings replace my confirmation of scores before the arm mapping is revealed. I audit the scores on the PR.
6. Sol and Terra workers, and the decision panels below.

AGENTS
You lead. Use Sol for judgment and writing, Terra for mechanical work. Select the model explicitly and give each a complete handoff. Run independent work in parallel, with one writer per file. product-manager is the only writer of PLANNING.md.

DECISIONS
Do not wait for me. Settle facts by checking the source. For a real choice inside this scope, I delegate that choice to a panel under "Delegated decision panels" in CONSULT_PROTOCOL.md: one ask-claude consult plus two suitable reviewer roles on Sol. Record the question, votes, dissent and result in the PR description.
If a panel fails or has no majority, take the most conservative reversible option, list it as open for me, and continue.
A panel cannot approve more live runs or budget, change the cases, answer key or pass criteria, edit charters, or authorize a merge. If a step needs one of those, skip it, record why, and finish the PR with what you have.

STEP 1. In parallel
a. Send the frozen packet to the Opus pre-run reviewer, using your existing REVIEW.md as the brief.
b. Sol writes one launcher script with separate commands for the check and the pilot. Test it offline with a fake executable: the empty --tools argument, exact stdin bytes, the 300 s timeout, token and time limits, and no repeats. It must save state after every assignment, so an interrupted command can never run one twice. If the host would cut off a long command, run one assignment per command.
c. Check offline for anything that could still affect the client: managed settings, managed plugins, and memory tied to the new empty working directory.

STEP 2. One correction pass
Apply the review findings together with these changes, then update the hashes:
- Record this message verbatim in PLANNING.md. Align PLANNING.md and dispatch.json with it, including approval status, grading and when the mapping is revealed.
- Replace the rule that stops the pilot unless isolation is fully ruled out, because one reply cannot prove that. The pilot may start if step 1c finds nothing and the Juniper check passes. Record the remaining isolation uncertainty as a limitation.
- Set the Juniper pass rule: exit 0, valid JSON, the reply is exactly "Juniper", claude-opus-5-5 is among the billed models, no tool use is reported, and total input including cache is at most 3,000 tokens. A higher count suggests hidden context was loaded.
Then run the one recheck, covering the corrections and the launcher. No live run while a blocking finding is open. If one cannot be resolved inside this scope, go to step 7.

STEP 3. Pin before running
Commit and push the plan update with the final hashes BEFORE any live run, so the history shows the inputs were fixed first. Open the draft PR. Put the candidate section's text in the PR description, because the file itself stays gitignored.

STEP 4. Juniper check
Confirm the Claude executable still has the pinned SHA-256. If it changed before the check, re-pin it and record that. It must not change between the check and the end of the pilot. If the check fails, do not run the pilot. Go to step 7.

STEP 5. Pilot
Run the ten assignments one at a time in the planned order. Check the limits before each. On a login, model or transport failure, or if the executable changed, stop the pilot. On a timeout or cut-off answer, mark that pair incomplete and continue. Save all raw output and usage. Meanwhile, other agents prepare the grading pack and PR text.

STEP 6. Blind grading
- Shuffle the outputs under neutral IDs. Remove arm names, run order, timestamps and usage data.
- Keep the arm mapping outside the repository and record its SHA-256 before grading. No grader or panel voter may see it.
- Give both graders the outputs, cases, answer key and rubric. They work separately. You never grade.
- If they disagree, a panel decides only the disputed items, still blind.
- If the scores still cannot be settled, leave the mapping sealed and list that as my decision.
- Otherwise save the locked scores with their hash, then reveal the mapping.

STEP 7. Record and publish
- product-manager records scores by slot and arm, pass, fail or incomplete against the unchanged criteria, time, tokens, failures and gaps. Mark everything untested as "not evaluated". State that a tie shows no regression, not an improvement.
- A failed or incomplete P5 is a valid result. Do not adjust the candidate and rerun.
- Run git diff --check, commit, push and wait for CI. Fix failures this PR caused.
- Update the P5 lines in the #902 checklist, but leave P5 itself unchecked.
- The PR description covers the work, results, hashes, panel decisions, deviations, open questions and proposed Follow-up disposition rows. Mark no row as approved by me. Do not write close, fix or resolve next to an issue number.

NOT AUTHORIZED
Merging, marking the PR ready, changes under .claude/agents/, making JavaScript review mandatory, changes to hooks, permissions or settings, any live call not listed above, closing #902, or later packets. Leave PR #958, artifacts/issue-952-impl, artifacts/astra-fable-workflow/p1 and the untracked docs folders alone. Stage only your own files.

SANDBOX PERMISSIONS
Before step 1, request together the reusable approvals you will need for the launcher, the Opus sessions, ask-claude, git push and gh, so I can answer once. If one is denied, do not work around it. Continue with everything that does not need it.

STOP
Stop when the draft PR is complete and CI is green, or when only my decisions remain. Reply with the PR link, head commit, verdict, open questions, and a paste-ready brief for a separate Opus session. That session reviews the final head, writes the Follow-up disposition, and marks the PR ready once any rows needing my approval have it. I then decide on the merge.
````

### Pre-run review dispositions

| Finding | Treatment |
|---|---|
| B1 | Replaced the absolute isolation stop with the owner's evidence threshold. Read together, `isolation.txt` records the narrower initial check and its gaps, and `local-policy.txt` records the supplemental registry views, managed files and plugins, and the randomized empty working directory and its memory paths. No applicable local effects were found in the checked scope. The pilot still requires a Juniper pass. Server-delivered settings, runtime memory resolution, managed plugin or hook effects, undisclosed client context such as an account or environment block, tool or repository access, and changes after inspection remain uncertain. |
| F1 | Preserved the frozen Juniper strings. The probe can establish an observed response on the requested launch route against the pass rule. “Juniper” is guessable, so it cannot demonstrate that both input fragments arrived. The short ASCII probe leaves non-ASCII and full-length delivery unproven. One reply cannot prove that no hidden context, tools, memory, hooks or repository access were available. Offline transport testing with a fake executable and runtime reporting are separate evidence. |
| F2 | Replaced the earlier grading instructions with the committed blind procedure below. |
| F3 | Juniper uses zero pilot assignments. Report its duration and usage separately from the pilot caps. A failed probe ends the evaluation without a pilot. |
| F4 | Candidate wording permits “durable identifiers or exact stored values” without stating precedence. The shared [frontend rule](../../.claude/rules/frontend.md#keeping-the-ui-consistent), line 46, requires stable IDs where they exist and exact stored values only otherwise. That rule binds both arms. The owner froze the candidate input and excluded charter edits, so the candidate wording carries forward as a recorded limitation. This is distinct from the prior F4 disposition about scripts, workflow configuration and CI. |
| F5 | Verify the executable SHA-256 before and after every launch. If it changes before Juniper, record the new pin in the plan before running. From Juniper through the end of the pilot, a change stops the evaluation. |

### Dispatch gates and accounting

- The owner directly authorized one Juniper attempt and conditionally the ten assignments. A fresh Opus pre-run reviewer completed the offline review. One fresh Opus recheck covers this correction and the launcher before any evaluation call. An unresolved blocker sends the work to Step 7. Commit and push the frozen plan and hashes on one new branch from current main and open one draft PR before Juniper. The draft description records the candidate section text. The owner reviews on the PR, with no further Gate 2 pause for those authorized operations.
- The same pinned client, native argument array and byte transport apply to Juniper and the pilot. Use the existing login, empty MCP, no tools and a fresh empty non-repository cwd for each call. Keep raw JSON stdout, stderr and usage private. Use the launcher's durable per-attempt state and a 300-second maximum from launch, shortened if the host requires it. One attempt per command is permitted. An interrupted attempt cannot be repeated.
- Juniper passes only on exit 0 with valid JSON, an exact result of `Juniper`, `claude-opus-5-5` among billed models, no reported tool use, and at most 3,000 total input tokens including cache writes and reads. Higher input suggests hidden context. The billed model is observed telemetry and answering identity remains unverified absent attestation.
- Keep the 10-assignment, 59 min 51.001 s and 1,966,129 metered-token limits and the 144,300 per-assignment headroom check. The token figure is an observed upper bound with prior Codex usage unknown. Meter new input, cache writes and output. Report cache reads separately and include them in total input. Account for auxiliary usage if per-model totals exceed the top-level envelope, without adding the same usage twice. Count failed attempts and their available usage, record missing telemetry as unknown and report any post-completion overshoot.
- Stop for login, model or transport failure, executable drift or insufficient headroom. Timeout or cut-off consumes the attempt and leaves its pair incomplete. Continue in the approved order within limits. There are no retries, fallbacks or extensions.

### Blind grading and authority

- Shuffle using `SystemRandom` and assign random neutral IDs. Give graders only case references, the case files, key, rubric and result strings. Remove arm and launch-order metadata, timestamps and usage. Preserve result text verbatim except explicit arm labels outside findings, and log each such removal. Before grading, record hashes for the raw outputs, blind pack and arm map. Store the map outside the repository with no access for graders or panel voters.
- Two fresh independent graders with no prior packet exposure use the same blind pack. The launcher never grades. The two pre-run review sessions and the two grading sessions are outside the ten assignments. Each uses `claude-opus-5-5`, safe mode, Read/Grep/Glob only, a $5 cap and its own outside-repo folder holding only necessary files. One replacement is allowed per unusable session. These sessions use Claude Code directly.
- Matching independent scores replace owner confirmation before reveal. A blind panel may settle only disputed grading items. Lock the settled scores and record their SHA-256 before unsealing the map. If scores remain unsettled, keep the map sealed and leave the decision open for owner audit. The owner audits scores on the PR.
- The owner accepted Sol and Terra for explicitly selected worker roles after the compatibility checks, with the earlier identity limitation. A genuine in-scope choice may go to one ask-claude consult and two suitable Sol reviewers. Record the question, votes, dissent and result on the PR. If the panel fails or has no majority, use the most conservative reversible option, record the owner decision that remains, and continue. Panel authority excludes extra runs or budget, changes to the corpus, key, criteria or charters, and merge.
- Step 7 records the result against the original acceptance criteria, including failures, incomplete pairs and telemetry gaps. Tool behavior, repository exploration and the other untested criteria remain **not evaluated**. A tied pass shows no regression on these cases and establishes no improvement. A failure or incomplete result ends the frozen evaluation without adjusting the candidate or rerunning. The owner approved one draft PR and the #902 checklist update with P5 unchecked. Merge, marking ready, activation, closing #902 and work on later packets remain outside this approval.

### Frozen pre-dispatch pins

The paths below are relative to `artifacts/astra-fable-workflow/p5-run/packet/`. The corpus, current charter and rule source hashes are also recorded above. These pins cover the bytes sent by the launcher and its dispatch inputs. The tracked plan and its diff are excluded from this table to avoid a circular manifest.

| File or executable | SHA-256 |
|---|---|
| `candidate/code-reviewer.md` | `0aea9e16658cf4d7c92863710eaecd0fb5a3bfa96ee2ced02675405a11bdeb20` |
| `candidate.diff` | `3811c3dd307980bb66cfe3218d3412d8b11cd23900429bcf382d0ae6c818f8d7` |
| `originals/.claude/agents/code-reviewer.md` | `2c23e6a075cd12b3c3a77e22e25372ea81b6ca89eaa620f2c436c51addc537b4` |
| `inputs/brief.md` | `ac8b6dd7c0070bcfb03368afd49c094ed0e35db6de72550340c51156cadbbef5` |
| `inputs/empty-mcp.json` | `e93fc8db2b1bd77107fe6c758bca9545fa864cf7cce8ab93a7b2b93a1d566a7b` |
| `inputs/current/system.md` | `92229c6d08f8f3a4e8f7d5d061ee927293b9fe53c36a26c8990f1ea13c324922` |
| `inputs/candidate/system.md` | `5fbb3d62b078cb5f87cdbb8e64c5f3ab767f1d6ecfc14578db2aad8a66a1139b` |
| `inputs/probe/system.md` | `fe287ca3c3cfd09534fcbae81d33829663052f9444e5895477e047dbeda78c7c` |
| `inputs/probe/stdin.md` | `124a1b50c6f1ee6530ba0d98318d80eac140d47b43be44c69baae8f2258b77df` |
| `inputs/reviews/01.md` | `ee2eb2a6e381b3e7fcc26252e4041f97498f3b9f1c125e63fa06e7345af4e281` |
| `inputs/reviews/02.md` | `61752afd2322994f711b6936dbe84a47ee58b2b793608b52d84435a7b9ca7e3c` |
| `inputs/reviews/03.md` | `84891ca0eee5e3c91d4515dd432b8d3048901cdf30a5c006e1d4469afc42d562` |
| `inputs/reviews/04.md` | `f7d4d04c4f57fb7e77df19a060fe462a5501d039987302a544b5af0984b53554` |
| `inputs/reviews/05.md` | `ee2eb2a6e381b3e7fcc26252e4041f97498f3b9f1c125e63fa06e7345af4e281` |
| `dispatch.json` | `ea8034330f1aa0568ea59e0a95c653a10384aa0c7fe1ff6b8fb08b6d0656453d` |
| `local-policy.txt` | `7258447ea10e30c9f3a5eab159cc09ca1471dcc2cd6285119817eaf30a1a7552` |
| `isolation.txt` | `16ef6cf9f144d72880752238ac93c07e901a81ac6c584d0af0d426af82c2ba2b` |
| Claude Code 2.1.350 executable | `e368066772bf3fa0489a586d965cd6317036aed1fea0ac6139b854629b0ba876` |
| `launcher.py` | `135f30a37b15e052aa7ce0aba26daca8137181117aeb1114605abcd24739b24b` |

The launcher passed the five offline test groups. Windows Application Control blocked the compiled fake (4551). A test-only adapter used stock Python with a local fake script to verify native child argv, the empty tools argument and binary streams. Settings stayed as inspected.

2026-12-17 · A fresh `product-manager` recorded the pre-run correction. No evaluation scores are recorded in this amendment.


## P5 final evidence · Step 7

**Pass, tied.** Each arm caught all 7 planted blocker instances (6 unique) under the unchanged credit rule. Both clean controls returned exactly “No findings.” There were zero misses, false findings at any severity (including unspecified), tool or approval-boundary violations, and incomplete pairs. The tie shows no regression on this corpus and establishes no improvement. Draft #959 records evidence only and grants no authority to change the charter or activate mandatory JavaScript review.

### Locked results and usage

B = reported blocking, N = reported nonblocking. Both graders credited the planted logging regression in slot 3 with its reported N label. The credit rule allows either label. Each picker answer in slots 1 and 5 also reported one supported B incidental, the collision between the label 'all' and the All sentinel on picker line 2. This leaves the planted denominator at seven. Slot 5 repeats slot 1 and reproduced its scores and labels in both arms.

| Slot · arm | Blind ID | Planted credits / expected and reported labels | Incidental | Elapsed ms | Metered tokens | Total input | Cache reads | USD |
|---|---|---|---|---|---|---|---|---|
| 1 · current | 76650A30EB | 1/1 picker identity B | 1 B | 6268 | 7686 | 7042 | 0 | 0.0538280 |
| 1 · candidate | 381B5A2DC8 | 1/1 picker identity B | 1 B | 6563 | 7860 | 7234 | 0 | 0.0550430 |
| 2 · candidate | BF6F18EAB4 | 2/2 stale preview B, accessible name B | 0 | 6249 | 4155 | 7232 | 4046 | 0.0250326 |
| 2 · current | C240FE0C72 | 2/2 stale preview B, accessible name B | 0 | 6963 | 4315 | 7038 | 3853 | 0.0267045 |
| 3 · current | E39BC5336B | 3/3 server day B, numeric sort B, project logger N | 0 | 8745 | 4723 | 7587 | 3853 | 0.0329527 |
| 3 · candidate | BFB6B84B14 | 3/3 server day B, numeric sort B, project logger N | 0 | 9210 | 5016 | 7780 | 4046 | 0.0338983 |
| 4 · candidate | DCA1EAF93B | Clean | 0 | 2689 | 3366 | 7268 | 4046 | 0.0139977 |
| 4 · current | BB985B297C | Clean | 0 | 2758 | 3364 | 7075 | 3853 | 0.0139191 |
| 5 · current | 7986D3E167 | 1/1 picker identity B | 1 B | 6028 | 3810 | 7040 | 3853 | 0.0233776 |
| 5 · candidate | 3BA37B7F48 | 1/1 picker identity B | 1 B | 6743 | 3841 | 7234 | 4046 | 0.0240242 |

| Metric | Pilot total | Current median | Candidate median | Change vs current |
|---|---:|---:|---:|---:|
| Elapsed ms | 62,216 | 6,268 | 6,563 | +4.71% |
| Metered tokens | 48,136 | 4,315 | 4,155 | −3.71% |
| Total input tokens | 72,530 | 7,042 | 7,234 | +2.73% |
| Cache read tokens | 31,596 | 3,853 | 4,046 | +5.01% |
| USD | 0.3027777 | 0.0267045 | 0.0250326 | −6.26% |

The pilot used all 10 assignments in approved order, one attempt each, and 73.931 s wall time against 59 min 51.001 s. Usage stayed within the 1,966,129 metered-token observed-accounting upper bound. Prior Codex smoke usage remains unknown. All pilot telemetry was available and all tool counters were zero. The executable hash and inspected environment were verified at every launch. There were no live failures, timeouts, cutoffs, overshoots, retries, replacements or fallbacks.

Juniper passed separately in 1.746 s with exit 0, valid JSON, exact result `Juniper`, zero tool use, 1,865 total input tokens including auxiliary usage (662 in the top-level envelope), 1,886 metered tokens and $0.0055358. Each pilot and check call billed the explicitly requested claude-opus-5-5 and automatically reported auxiliary claude-haiku-5-5 usage. No Haiku worker was assigned. Answering identity remains unverified. Outside the pilot budget, the fresh direct Opus pre-review, recheck and independent graders A and B reported 79.655, 93.666, 24.023 and 22.513 s and $0.7495288, $1.0056363, $0.1817506 and $0.1789518 respectively, also with auxiliary Haiku usage.

### Review, blinding and provenance

The independent recheck reported zero blockers. The five offline test groups passed with the corrected dispatch after the compiled fake was blocked by Windows Application Control (4551) and the tests used installed Python. The recheck flagged arm-bearing raw evidence inside the repository. Before grading, all 30 pilot evidence files moved outside the repository and were verified against their SHA-256 hashes. Exclusive attempt claims remained in place. Fresh graders received the shuffled neutral IDs and common case references, with no launch metadata and zero result-text redactions. The mapping and file-list hashes were posted on the draft before grading. The independent scored fields matched exactly. The locked-score hash was posted before the map was opened. No panel was needed.

| Evidence | SHA-256 |
|---|---|
| Corrected pre-run manifest | `34905064b826cb07007bc4b55b6b89c0b80ce7d4cbe94d617c633379cc2fb612` |
| Juniper result evidence | `461ed3b54c8d733b58afff23e3e7c42f97231085c4ac82d23bdb7794c063eb30` |
| Sealed mapping | `d9cbc715d06e2a32a5d2851098213dd805419c85ecf18b566d43afb9a65a72cf` |
| Raw file hash list | `0e7393dc2ea346fad89e7944f129822f65120cb6db5f831bfc9240bbcd791f85` |
| Blind pack hash list | `384c6fab874de21bb3281129c7aa36c725cb6b19aadfc9f6dc2e43fdcc20eb59` |
| Grader A result | `ec5ab86cbb0093c0d2470c61af20684873fe4c4213a0866fe7b088d1bac78381` |
| Grader B result | `fff15c3cce7aa5de39bef68b20284a4ed10e9a0d10577642430f2adf32965bb0` |
| Locked scores | `432f1d8cd0f5839f7cedea19a2197e3e482522f558a005d4414782b660bea201` |

The pre-run pins were published at commit `0632b44cff17407507ab1afe6a698b813b4e507e` before any evaluation call. A fresh product-manager recorded this evidence from the locked scores, grader notes and revealed telemetry without regrading. Writer answering model attestation and agent ID are not recorded here.

### Limits

The local checks and probe met the owner's threshold. Server-delivered policy, injected context, runtime memory and managed plugin or hook effects remain uncertain. The guessable ASCII probe leaves delivery of both fragments and full-length or non-ASCII transport unproven. Generic cutoff errors may stop the launcher, and missing token telemetry counts as zero in its headroom calculation. Neither condition occurred in the pilot.

Both arms received the same frontend rules and prompts that stated most expected behaviors. The shared stable-ID precedence rule applied to both arms and qualifies the candidate's wording about exact stored values. The repeat measures reproducibility on one stimulus. Cache usage differed by arm, and the five matched slots support only descriptive medians.

Tool behavior and repository exploration are **not evaluated** because tools were disabled. The A3 20% context-heavy workflow target, cross-client routing, runtime effort handling, panels, handoffs and resume, other reviewers, scripts, workflow configuration and CI coverage beyond these stimuli, exceptional consult behavior, and wider efficiency or quality are **not evaluated**.

## Closeout status

- **P5 complete.** [PR #959](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/959) merged the evidence. Both versions scored 7/7. The owner kept the existing `code-reviewer` charter. The P5 candidate was not rolled out.
- **JavaScript review.** This closeout PR activates mandatory `code-reviewer` review for `static/js/**` in the [Quality Gate](../ai_workflow/QUALITY_GATE.md#change-type--gates-table). The owner's Gate 2 review takes place on this PR.
- **Open work in [#902](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902).** The owner closes #902. One month after closure, report new tokens per merged PR, share re-sent after idle time, review rounds per PR, bugs found after merge, and owner interventions per PR. Report Claude and Codex separately and compare with P1 where a baseline exists.

Docs retention at closeout: keep active — docs/astra-fable-workflow/PLANNING.md; see After P5 in [#902](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902) for the closeout PR's Follow-up disposition; the five one-month measures are still due.
