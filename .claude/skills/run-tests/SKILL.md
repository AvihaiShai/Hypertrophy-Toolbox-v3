---
description: Run pytest. With no arguments runs the full suite in the parallel fast lane; pass a file path, `file::test` or pytest options to narrow scope.
argument-hint: "[path, test-id or pytest options]"
---

Requested arguments: $ARGUMENTS

Run one command with the Bash tool, from the repository root:

- **No arguments** — the full suite, in the fast lane `tests/CLAUDE.md` documents:
  `.venv/Scripts/python.exe -m pytest tests/ -q -n 8 --dist loadfile`
  Start it in the background: it outlasts a foreground call.
- **Arguments given** — exactly those, serially, with any argument that contains a space quoted:
  `.venv/Scripts/python.exe -m pytest <arguments> -q`
  `tests/` alone is the serial full suite, the diagnostic form.

Call Python directly, not `npm run test:py`: that wrapper splits an argument at its spaces, so `-k "a or b"` fails.

Wait for the command to exit. Run it bare: a pipe or a trailing `; echo` hides its exit code. Only exit code 0 is a pass; 5 means no test ran. A test that fails in the fast lane and passes serially is a finding, not a pass.

Report the command, the exit code, pass/fail/skip counts and any tracebacks verbatim. On exit code 0 say "local verification passed" and name what ran; CI is the authority for the required checks. If a test fails, do not attempt a fix unless I ask.
