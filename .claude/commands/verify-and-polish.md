---
description: Documented sequence — full /verify-suite, then any tracked handover edits, then code-reviewer, then unslop-reviewer, then local handover, then the PR's Follow-up disposition. Use before declaring a feature complete.
---

This **sequence guide** runs no skills automatically. Collect all reviewer findings before editing the staged diff.

> **Who runs which step.** Steps 2 and 3 spawn subagents, so a `senior-developer` — which sets `disallowedTools: Agent` precisely so developers do not approve their own work ([AUTONOMY.md](../../docs/ai_workflow/AUTONOMY.md#workflow-roles)) — cannot run them. In a manager-led session the manager or primary session runs steps 2–3; the implementing agent runs steps 1 and 4. The manager or primary session coordinates staging and review of any pre-review handover or feature plan edits. For step 5, see **Ownership** in [QUALITY_GATE.md](../../docs/ai_workflow/QUALITY_GATE.md#follow-up-disposition).

## Steps
1. **`/verify-suite`** — full pytest, then Vitest, then Chromium E2E, stopping at the first failure. Must pass before continuing, except for the historical flake in `e2e/CLAUDE.md` Gotchas, confirmed by that spec passing alone: report it as a failure, never as "local verification passed", and run the visual-seed specs it left unrun ([list](../../docs/E2E_TESTING.md#current-runner-configuration)). A pass is local verification; CI is the authority for the required checks.
   - Before freezing the staged diff for review, ask whether the owner wants a manual edit to the curated `docs/MASTER_HANDOVER.md` (default no). With an explicit yes, edit it manually with current test counts and workstream status. When [`/handover`](handover.md) step 5 applies, `product-manager` owns the docs retention line in the feature plan. The lead stages any resulting tracked edits in the diff before sending it to reviewers.
2. **`code-reviewer` agent** — invoke on the frozen staged diff. Cites SQL-injection, response-contract, DB-access, logging, blueprint-registration risks. Address every initial finding or document why deferred.
3. **`unslop-reviewer` agent** — invoke on the same diff. Flags AI smells (verbose docstrings, defensive try/except, premature abstractions, restating comments, unrelated churn). Address every initial finding in the correction pass.
4. **Local handover** — capture current state and prepend a session block to the gitignored `MASTER_HANDOVER.local.md` using `/handover` steps 1–2.
5. **Follow-up disposition** — write the PR description's section under [QUALITY_GATE.md](../../docs/ai_workflow/QUALITY_GATE.md#follow-up-disposition), and check it again after merge.

## Failure handling
- Step 1 fail, other than that confirmed flake → fix the test, re-run from step 1.
- Steps 2–3 findings → follow [Review rounds](../../docs/ai_workflow/QUALITY_GATE.md#review-rounds). If logic changed, rerun step 1 before final review.
- Step 5 incomplete → the PR is not ready.
- Do not skip to commit on partial success.

## Difference vs `/unslop`
`/unslop` is the **lighter** post-implementation gate — uses targeted tests instead of the full suite. Use `/unslop` for routine work, `/verify-and-polish` for refactors, schema changes, or anything that touches multiple modules.
