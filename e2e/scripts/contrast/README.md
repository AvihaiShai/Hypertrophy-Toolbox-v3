# Shared selection and toast contrast review

Run from the repository root with the existing Python environment and lockfile-pinned Playwright Chromium. Use a verified Home squash and a full candidate commit ID. The capture uses normal Chromium rendering and leaves its output under `artifacts/design-736/step5-review/contrast-preparation/`.

```powershell
$contrastHome = 'fe6e35de701e6750a07bb2cb8a6be2f4760ffffb'
.\.venv\Scripts\python.exe -B .\e2e\scripts\contrast\run-contrast.py --incoming $contrastHome
.\.venv\Scripts\python.exe -B .\e2e\scripts\contrast\run-contrast.py --incoming $contrastHome --assert-incoming

$contrastCandidate = '<full integrated application commit ID>'
.\.venv\Scripts\python.exe -B .\e2e\scripts\contrast\run-contrast.py --incoming $contrastHome --candidate $contrastCandidate
```

The incoming command checks the historical contrast failures and passing controls. The second command applies the candidate threshold to the same stock Home source and should exit nonzero. Each rejection has status `contrast-failure` and positive sample counts. An unfinished journey or invalid capture has status `incomplete`. The paired command requires a passing incoming control and candidate. It exercises reversible legacy paint on the repaired Profile inputs, document text and light success toasts.

Each revision is read from its full local Git object and materialized into a separate isolation run, whose database and runtime are deleted after a pass. The launcher sets `DB_FILE`, `PW_DB_PATH` and `HT_RUNTIME_DIR` to absolute paths before seeding and importing the app. It verifies the scratch path and live fixture identity, runs the private server on an OS-assigned loopback port, and closes that server before the next revision.

Start with `comparison.json` and the phase `report.json`. The per-case `case.json` and PNGs preserve the request chronology, scale/theme/scroll, actual raster and its glyph/backdrop witnesses, representative ink and worst contrast for every digit or message line and for the promoted amount. The witnesses require real paint and stable surrounding pixels. The candidate threshold is **4.5:1** across real selected text and success-message text in both themes. The Log editor and desktop dark Volume success serve as passing controls on Home. The real Log warning must also reach 4.5:1 in both themes. Its light gradient and ink are pinned. The candidate dark arm puts the original translucent gradient back on the active warning, verifies that it falls below 4.5:1, removes the override and measures the restored message.

The Profile Bench fixture makes one controlled browser transport abort before the lift route runs. The historical Profile capture disconnected the server socket. For both Profile drafts and the Log input, trusted keyboard replacement and undo prove the full value was selected. The temporary proof is isolated from product input listeners and verified to issue zero requests. The actual selection raster precedes that proof. Profile promotion verifies real acknowledgement, painted Close focus, keyboard dismissal or natural expiry, and the held draft after dismissal. Volume uses real Save, Save & Activate and the carried action on the first saved plan.
