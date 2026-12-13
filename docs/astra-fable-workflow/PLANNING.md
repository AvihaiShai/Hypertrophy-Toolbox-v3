# Planned PR — Astra and Fable consulting team, subagents and instructions

**Status** — Proposed on 2026-12-13. **Gate 0 approved 2026-12-13** (see the
Section 0 sign-off). **Gate 1 approved 2026-12-13 with ten amendments** (see
"Gate 1 approval and amendments"). Tracking issue
[#902](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902). This
document is packet P0 and ships by its own PR from a branch off `main`, separate
from [#887](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/887). Every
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

## Sign-off

- [x] Gate 0 complete (2026-12-13).
- [x] Every finding has a disposition.
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed yes/no, the three reviewer IDs, and an evidence-gap line (or `none`).
- [x] Owner approved Plan v2 (Gate 1) — 2026-12-13, with amendments 1–10.
- [ ] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate. P0 is prepared on its own branch; each packet stops at Gate 2 before its commit.
