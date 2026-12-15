---
description: Documented sequence — full /verify-suite, then code-reviewer, then unslop-reviewer, then handover, then the PR's Follow-up disposition. Use before declaring a feature complete.
---

This is a **sequence guide**, not a chained skill. Run each step, address findings, re-run if needed.

> **Who runs which step.** Steps 2 and 3 spawn subagents, so a `senior-developer` — which sets `disallowedTools: Agent` precisely so developers do not approve their own work ([AUTONOMY.md](../../docs/ai_workflow/AUTONOMY.md#workflow-roles)) — cannot run them. In a manager-led session the manager or primary session runs steps 2–3; the implementing agent runs steps 1 and 4. For step 5, see **Ownership** in [QUALITY_GATE.md](../../docs/ai_workflow/QUALITY_GATE.md#follow-up-disposition).

## Steps
1. **`/verify-suite`** — full pytest, then Vitest, then Chromium E2E, stopping at the first failure. Must pass before continuing, except for the historical flake in `e2e/CLAUDE.md` Gotchas, confirmed by that spec passing alone: report it as a failure, never as "local verification passed", and run the visual-seed specs it left unrun ([list](../../docs/E2E_TESTING.md#current-runner-configuration)). A pass is local verification; CI is the authority for the required checks.
2. **`code-reviewer` agent** — invoke on the staged diff. Cites SQL-injection, response-contract, DB-access, logging, blueprint-registration risks. Address every finding or document why deferred.
3. **`unslop-reviewer` agent** — invoke on the staged diff. Flags AI smells (verbose docstrings, defensive try/except, premature abstractions, restating comments, unrelated churn). Address every finding before commit.
4. **`/handover`** — prepend a session block to `MASTER_HANDOVER.local.md`. If a milestone shipped, edit `docs/MASTER_HANDOVER.md` manually with new test counts and workstream status.
5. **Follow-up disposition** — write the PR description's section under [QUALITY_GATE.md](../../docs/ai_workflow/QUALITY_GATE.md#follow-up-disposition), and check it again after merge.

## Failure handling
- Step 1 fail, other than that confirmed flake → fix the test, re-run from step 1.
- Step 2 fail → fix the violation, re-run from step 1 if logic changed, else continue from step 3.
- Step 3 fail → fix the smell, re-run from step 3.
- Step 5 incomplete → the PR is not ready.
- Do not skip to commit on partial success.

## Difference vs `/unslop`
`/unslop` is the **lighter** post-implementation gate — uses targeted tests instead of the full suite. Use `/unslop` for routine work, `/verify-and-polish` for refactors, schema changes, or anything that touches multiple modules.
