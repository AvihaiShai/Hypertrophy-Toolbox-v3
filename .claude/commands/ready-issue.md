---
argument-hint: <issue-number>
---

!`gh issue view $ARGUMENTS --comments`

Make the issue above ready to implement. An agent told "implement this issue" must be able to start
without another round of investigation, scoping and planning.

This pass investigates and plans only. Change no code, test or document. Start no fix. Keep the
issue's scope: put anything wider under "Not in scope" or "Open decisions".

A subagent given this file reads the issue with `gh issue view <n> --comments` first.

## Investigate

Work from `origin/main`, not from the issue text. A template filled in from the issue alone is a
failed pass.

1. Check each fact, link and line reference in the issue against `origin/main`. Record it as still
   true, changed or gone.
2. Trace the failure to the code that produces it. Cite file and line. Say whether the issue names
   the cause or only a symptom, and list other paths with the same cause.
3. Reproduce the problem on an isolated run when that is cheap. Affected tests are allowed. Long
   suites are not. If nothing was run, say the cause was read in code only.
4. Read the matching `.claude/rules/*.md`. Take the risk tier from
   `docs/ai_workflow/QUALITY_GATE.md`.

Mark each finding **confirmed** (reproduced, or read in the code) or **hypothesis**.

## Plan

Cover every item that applies. Leave one out only when it has nothing to say.

- **Problem:** actual behavior, expected behavior, effect on the user.
- **Cause:** with the evidence, and the symptoms it explains.
- **Goal.**
- **In scope / Not in scope.**
- **Fix:** the smallest change that removes the cause. Give alternatives and trade-offs only where
  there is a real choice.
- **Steps:** files, functions, order, and dependencies on other issues.
- **Acceptance:** results that can be checked objectively.
- **Tests:** the pytest, Vitest and Playwright cases, what each asserts, and which must fail before
  the fix.
- **Verify:** how to show the problem before the fix and the result after, with the exact commands
  for the affected tests.
- **Risks:** edge cases, compatibility, and migration notes when the refactor invariant applies.
- **Open decisions:** one question each, with a recommended answer.
- **Done when.**

## Publish

Put the plan at the top of the issue body, between these two lines, then `---`, then the earlier
body unchanged:

```
<!-- ht-issue-plan:v1 -->
<!-- /ht-issue-plan -->
```

Start the plan with `## Execution ready`, `## Needs evidence` or `## Needs decision`, then the date
and the `origin/main` commit it was checked against.

- **Rerun.** If the markers are already there, replace only the text between them. Skip the issue
  when its plan was checked against the current `origin/main` and nothing is open. Never add a
  second block. Never remove evidence, history or a recorded decision.
- **Edit safely.** Read the body again just before editing, because another session may have
  changed it. Write the new body to a file under `artifacts/` and apply it with
  `gh issue edit <n> --body-file <file>`. If the edit is refused, stop and report it.
- **Label.** Set exactly one of these and remove the other two:
  - `ready`: the cause is confirmed and no material decision is open.
  - `needs:refinement`: the cause is unconfirmed or evidence is missing.
  - `needs:owner-decision`: a material decision belongs to the owner.

  Never set `ready` on an assumption. `ready` is not approval to implement.

Report in a few lines: the label, what is confirmed, and each question for the owner.
