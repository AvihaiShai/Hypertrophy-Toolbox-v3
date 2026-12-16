# Contrast CI fixture (#921)

`comparison-jgtfsn0o/` is a trimmed copy of the JSON from the owner's retained
installed-Chrome contrast run of 2026-12-15 (incoming `fe6e35de…`, candidate
`e629a835…`, 20 incoming and 29 candidate cases, all `pass`).

**Its readings come from installed Chrome 159 (159.0.8154.59). They are not
pinned Chromium readings and they are not a baseline.** Nothing may compare a
pinned-Chromium run against these numbers as if they were expected values.
`tests/test_contrast_ci_verify.py` uses them only as real-shaped evidence.

## What was kept

- `comparison.json`, unchanged.
- Both `report.json` files, unchanged.
- Both `source.json` files: `head`, `phase`, `assert_incoming`, `seed_sha256`,
  `shared_css_sha256`, `archived_lock_sha256`, `runner_lock_sha256` and `tools`.
- Every `case.json`: `key`, `phase`, `width`, `theme`, `scale`, `variant`,
  `focused`, `criteria`, `route`, `status`, `contrast`, `error` when present,
  and only the `minimum` of each `normal`, `selected`, `legacy`, `restored` and
  `toast` reading.

## What was dropped

- Every PNG, and every paint sample (`reading`, `range`, `state`).
- POST bodies (`posts`), console and blocked-request lists, and other journey
  notes (`promotion`, `lifecycle`, focus records and similar).
- Every absolute path: `case.json` `output`, and `source.json` `root`,
  `source`, `runtime`, `database`, plus its `blobs` list.
- `identity.json`, `preflight.json` and the seed, server and browser logs. The
  verifier tests write their own stand-ins for those.

`build_fixture.py` rebuilds this folder from the retained run and refuses to
write a file that still holds a drive-qualified path or a `Users` folder. A
hygiene test in `tests/test_contrast_ci_verify.py` applies the same rule to every
file here, and fails on any file type other than JSON, Markdown and Python.

## What the tests add at run time

The verifier tests copy this folder into `tmp_path` and add what was dropped or
never recorded: each phase's `identity.json`, `preflight.json` and logs (with a
`DEBUG=pw:browser` launch line), the workflow's own files, and a checkout with the
three tool files and a lockfile. They rewrite the copy's recorded tool and lockfile
hashes, `playwrightPackages` and `browser` to match. Probe error texts come from
`tests/contrast_probe_source.cjs errors`, and phase-level texts from real
`CalledProcessError` and `TimeoutExpired` exceptions, so no absolute path from a
stack trace is ever committed.
