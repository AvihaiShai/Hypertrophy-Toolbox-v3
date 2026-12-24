---
description: Full local verification — runs pytest, then Vitest, then the Chromium E2E suite, stopping at the first failure. This is the final pass. Use it once per PR, after every planned review is complete, when the change's risk tier or path rules in docs/ai_workflow/QUALITY_GATE.md call for it.
---

**Before you start.** This is the final pass, and it runs the long suites. Start it only when both hold: every planned review is complete, including the other agent's, and every finding is resolved ([when the pass may start](../../../docs/ai_workflow/QUALITY_GATE.md#when-the-pass-may-start)). Otherwise do not run it, even if I typed this command: tell me which review or finding is outstanding, and run only the affected tests with [run-tests](../run-tests/SKILL.md) or [run-e2e](../run-e2e/SKILL.md). Only my explicit instruction to run it before the reviews are complete overrides this. If a long suite or an earlier pass already ran on this PR, give the reason for the repeat before you start.

Run these with the Bash tool, from the repository root, as three separate calls. Start each one only after the previous command has exited with code 0.

1. **pytest** — the no-arguments block in [run-tests](../run-tests/SKILL.md), including its setup lines
2. **Vitest** — `npm run test:js`
3. **Chromium E2E** — `npm run test:e2e`. It runs the functional-seed specs, then the visual-seed specs only if the first group passed. Environment and port rules: [run-e2e](../run-e2e/SKILL.md).

- Start steps 1 and 3 in the background: each outlasts a foreground call. A command that is still running has no result, so wait for it to exit.
- Run each command bare: a pipe or a trailing `; echo` hides its exit code.
- On a non-zero exit code, stop. The remaining steps are **not run**.
- The project allowlist does not cover the `npm` commands, so they may prompt for permission. If one is declined, that step and the later ones are **not run**; do not substitute another command.

Report each step as passed, failed, incomplete (interrupted) or not run, with its exit code and counts, and say which E2E seed groups ran. Say "local verification passed" only if all three commands exited with code 0.

That is not CI coverage. CI is the authority for the required checks. It also covers type checking, linting, the frontend build, the security and npm audits and test-inventory drift, none of which run here, and most of its test jobs run on Linux.
