---
description: Plan-review council — Plan v1 → 3 reviewers in parallel (architecture / test-strategist / product-risk) → response matrix → Plan v2.
---

Run the plan-review council before committing to a non-trivial implementation. Catches design-level mistakes **before** code is written, when revising is cheap.

Planning-size routing is canonical in
[QUALITY_GATE.md](../../docs/ai_workflow/QUALITY_GATE.md#plan-stage-routing). When that
table requires Gate 0, complete and obtain sign-off on the template's Section 0 before
Step 1 below. Trivial and medium tasks skip Section 0 unless unresolved requirements
justify escalating to Gate 0.

## When to use
- New feature with cross-cutting impact (new blueprint, new table, new calculation).
- Refactor that touches a calculation engine (`utils/effective_sets.py`, `utils/weekly_summary.py`, `utils/session_summary.py`, `utils/progression_plan.py`, `utils/volume_*.py`, `utils/fatigue.py`).
- Schema change.
- Any plan that mentions a non-goal (auth, cloud sync, telemetry) — the council will block early.

## When NOT to use
- One-line bug fix with an obvious test target.
- Comment / typo / product-docs-only edit (i.e. `docs/**` excluding `docs/ai_workflow/**`). Edits to `.claude/**`, root `CLAUDE.md`, folder `CLAUDE.md`, or `docs/ai_workflow/**` are agent config — they change agent behavior and may still warrant the council.
- A plan small enough that targeted review during implementation (`/unslop` or `/verify-and-polish`) covers it.

## Steps

> **Ownership note.** The manager is read-only and performs **no** document writes in any step below. After Gate 0 it delegates every council-document write (Plan v1, the response matrix, Plan v2) to `product-manager`, which owns writes to the active `docs/<feature>/PLANNING.md`. The manager orchestrates: it classifies, delegates drafting, spawns the reviewers, and synthesizes proposed dispositions.

> **Provenance record.** Every council run leaves one compact record in the artifact's **Agent provenance** section: the date; which roles ran; the model each ran on, where known; whether the same `product-manager` was resumed for the matrix and Plan v2 or a fresh one wrote them; and the agent IDs the lead has, written as given, with `not recorded` where it has none. The lead keeps these facts and supplies them with the Step 4 task, and the `product-manager` writes them; while `manager` is dormant, the lead is the primary session running this command. **Never invent an agent ID**, and never rerun council work to obtain one or to show continuity.

1. **Draft Plan v1.** After any size-required Gate 0 sign-off, the read-only manager delegates Plan v1 drafting to `product-manager`, which writes Plan v1 at the canonical `docs/<feature>/PLANNING.md` path using the [docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md](../../docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md) shell. Existing council artifacts at other paths are legacy; do not relocate them merely to satisfy this rule. Include: goal, scope (in/out), artifact list with paths, effort, sequence, expected gates.

   Keep the returned agent ID, if available, for provenance and possible resumption.

2. **Run the three reviewers in parallel.** The manager sends a single message containing three Agent tool calls:
   - `subagent_type: architecture-reviewer` — module boundaries, blueprint/test registration, schema/API contracts.
   - `subagent_type: test-strategist` — pytest/e2e/visual gates and coverage gaps.
   - `subagent_type: product-risk-reviewer` — calculation semantics, local-first invariants, terminology, non-goals.

   Brief each agent the same way, under the [handoff contract](../../docs/ai_workflow/AUTONOMY.md#handoff-contract): give the artifact path and its Plan v1 section, and ask for a review per their charter. Do not summarize the plan for them — they read it cold.

   The manager keeps the three returned agent IDs for the provenance record.

3. **Synthesize proposed dispositions.** The manager collates the reviewers' findings and proposes a disposition for each, ready for the owner to confirm at Gate 1. Use the template's table:

   | Finding | Reviewer | Disposition | Action in v2 |
   |---|---|---|---|
   | <summary> | architecture-reviewer | accept / reject / defer | <change> |

   Every finding gets a disposition. "Defer" is allowed only with a one-line reason and a follow-up note in `MASTER_HANDOVER.local.md`. The manager itself writes nothing into the doc.

4. **Write the response matrix and Plan v2.** Delegate both to `product-manager` in the same document. Reflect accepted findings and mark rejected findings inline with their rationale.

   **Writer continuity (Steps 4–5).** Apply the [handoff contract](../../docs/ai_workflow/AUTONOMY.md#handoff-contract) to every handoff, including after an owner gate. A fresh `product-manager` reads the document directly and may take over only if it contains the decisions, reviewer findings, dispositions and open items needed for the task. If context is missing, have `product-manager` update the document first or resume the original writer under that contract. Preserve the audit trail and record `fresh` for a new writer.

   If Plan v2 differs from the plan the reviewers last checked, have all three independently check Plan v2 once before Gate 1 under [Review rounds](../../docs/ai_workflow/QUALITY_GATE.md#review-rounds).

5. **Get owner sign-off (Gate 1).** If the owner requests Plan v2 amendments, delegate them to `product-manager` under Step 4’s writer continuity rule, including after a long pause. Apply Step 4’s final check to the amended Plan v2 before returning it to the owner. Every item in the [template’s sign-off checklist](../../docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md#sign-off), including the owner’s approval of the current Plan v2, is required before implementation.

6. **Implement.** During implementation, use [`.claude/commands/unslop.md`](unslop.md) or [`.claude/commands/verify-and-polish.md`](verify-and-polish.md) for the post-code gate — those run `code-reviewer` + `unslop-reviewer` against the staged diff. The council does not re-run after code lands; the diff-time gates do.

## Failure handling
- For a blocking finding, have `product-manager` revise the affected plan version and all three reviewers check the correction before proceeding.
- All three return "sound" → still write a Plan v2 (even if it equals v1) so the response matrix exists for future readers.
- Reviewers disagree → user decides; record both findings + the chosen action.
- A required reviewer fails, times out or does not return → the review is **incomplete**, never "no findings". The lead (the manager, or the primary session running this command) reports it to the owner and stops: no automatic rerun, no response matrix or Plan v2 written as if all three reviewed, and no Gate 1 sign-off. Whether to rerun that reviewer is the owner's decision.

## Cost note
Three parallel reviewers triples the agent-call cost vs. a single review. Reserve `/council-plan` for plans where the cost of *building the wrong thing* dominates the cost of three reviews. For routine plans, skip straight to implementation + `/unslop`.

## See also
- [docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md](../../docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md) — the template Plan v1/v2 + matrix lives in.
- [docs/ai_workflow/QUALITY_GATE.md](../../docs/ai_workflow/QUALITY_GATE.md) — change-type → gates the test-strategist applies.
- `.claude/agents/architecture-reviewer.md`, `.claude/agents/test-strategist.md`, `.claude/agents/product-risk-reviewer.md` — reviewer charters.
- [`.claude/commands/unslop.md`](unslop.md), [`.claude/commands/verify-and-polish.md`](verify-and-polish.md) — diff-time gates that run after `/council-plan` is done.
