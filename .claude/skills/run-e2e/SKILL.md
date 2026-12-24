---
description: Run Playwright E2E tests (Chromium) through the maintained runner, which selects the database seed. With no arguments runs the full suite; pass spec filenames to narrow. The full suite waits until every planned review is complete; a run of the affected specs may start at any time.
argument-hint: "[spec-file ...] [playwright options]"
---

**Before a full run** (no arguments, or the Elevated Chromium selection): this is a long suite. Start it only when both hold: every planned review is complete, including the other agent's, and every finding is resolved ([when the pass may start](../../../docs/ai_workflow/QUALITY_GATE.md#when-the-pass-may-start)). If a full Chromium run already ran on this PR, say why it must be repeated before you start. If I typed this command myself, run it and tell me about any review that is still outstanding. A run that names only the specs the change affects is focused and may start at any time.

Requested arguments: $ARGUMENTS

Run one command with the Bash tool, from the repository root:

- **No arguments** — `npm run test:e2e`. Warn me before starting and run in the background ([2026-12-15 estimate](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/927/files) of over 20 minutes). It runs the functional-seed specs, then the visual-seed specs only if the first group passed.
- **Arguments given** — `npm run test:e2e -- <arguments>`, with any argument that contains a space quoted.

The runner picks the seed from arguments that end in `.spec.ts`, so name every spec by its full filename. `visual`, `visual.spec.ts:75` or options with no spec send visual specs to the functional seed, where they can fail falsely. Narrow with `--grep "<title>"` beside the filename, without `|`; a `:line` suffix is safe only on a functional spec in a request with no visual spec. If you change the requested arguments to fit, say so.

- Leave `PW_VISUAL_SEED` and `PW_REUSE_SERVER` unset: the runner sets the seed, and a reused server keeps its own database. If port 5000 is taken, set `PW_PORT` to a free port such as 5070; do not stop the listener.
- Browser selection and confirmed Smart App Control blocks follow [docs/E2E_TESTING.md](../../../docs/E2E_TESTING.md#browser-selection).
- The project allowlist does not cover this command, so it may prompt for permission. If it is declined, report the run as not run; do not substitute `npx playwright test`, which skips the seed selection.

Wait for the command to exit. Run it bare: a pipe or a trailing `; echo` hides its exit code. Only exit code 0 is a pass.

Report the command, the exit code, which seed groups ran and the pass/fail counts of each. On exit code 0 say "local verification passed" and name what ran; CI is the authority for the required checks.
