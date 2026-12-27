# Motion recorder for #736

This procedure records four ordinary Chromium WebMs and five paired ordinary and reduced action traces. The app comes from the sole clean checkout. The handler, recorder and shared ordinary-settle helper come from one frozen QA commit. Each invocation uses a fresh isolation run and the committed synthetic fixture. The run's database and runtime are deleted when the launcher exits with code 0, and kept otherwise. The expected red run therefore keeps them.

## Pin and materialize

Run in PowerShell from the repository root with the project virtual environment, lockfile-matched Node packages and Playwright Chromium plus FFmpeg installed. Use the same host, Node, Chromium installation and Playwright dependencies for the before, red, candidate and delivered runs. Run sequentially. On Windows `pwsh` supplies the repository environment preflight.

After the QA changes are committed and before switching the checkout to #764, record the full QA commit and tree and materialize the executable inputs.

```powershell
$root = (Resolve-Path -LiteralPath '.').Path
$python = Join-Path $root '.venv/Scripts/python.exe'
$qa = (git rev-parse --verify 'HEAD^{commit}').Trim()
$qaTree = (git rev-parse --verify 'HEAD^{tree}').Trim()
$tracked = Join-Path $root 'e2e/scripts/motion/launch.py'
$mirror = & $python -I -B $tracked materialize --repo-root $root --qa $qa
if ($LASTEXITCODE -ne 0) { throw 'Pinned Motion materialization failed' }
$launcher = Join-Path $mirror 'e2e/scripts/motion/launch.py'
Get-Content -Raw -LiteralPath (Join-Path $mirror 'materialized.json')
```

The launcher resolves each relative source with `git ls-tree` on the full QA commit, reads one verified blob OID with `git cat-file blob`, and writes the bytes under `artifacts/design-736/step5-motion/pinned-motion-<qa>`. Every execution revalidates the mirror against the QA blobs. Checkout text compares after CRLF-to-LF normalization. The synthetic seed uses exact bytes. The QA commit also pins the seeder, lockfile, isolation guard, `scripts/run_server.py` and Windows preflight. The app source comes from the explicitly supplied checkout and must have the expected clean commit and tree. Worktree and fixture identities are checked before and after capture.

The launcher checks canonical paths, ignored scope, reparse points, freshness, runtime, backup and database before allocating a run. It allocates a new directory exclusively and rechecks it before copying the committed seed and starting the application. The private `seed.input.db` copy gives the seeder the same bytes without opening the checkout's fixture in SQLite. The app gets `DB_FILE`, `PW_DB_PATH` and `HT_RUNTIME_DIR` before any app import. The fixture receipt and navigation response carry a per-run nonce and the ephemeral loopback address. Each Log context compares its visible progression badges and exact row IDs and exercise names to the pin-bound seeded query. Initial Log progression updates the badge in the document. The initial scripted `POST /api/save_volume_plan` creates one active synthetic Chest target of 18 sets and the following `GET /api/volume_progress` verifies that plan. Menu readiness loads the actual hidden LinkedIn glyph from the bundled Font Awesome Brands WOFF2 and verifies the exact successful request before arming the trigger. During actions the only planned browser GETs are fixture identification and exact lazy thumbnail URLs on verified Log rows. Any unexpected request, non-GET, off-origin request, failed response or page/console error invalidates that action.

The frozen interval and pixel matching rules have a synthetic self-check. Run it from the pinned mirror before starting the server.

```powershell
node (Join-Path $mirror 'e2e/scripts/motion/capture.cjs') --self-check
if ($LASTEXITCODE -ne 0) { throw 'Motion oracle model failed' }
```

## Before and deliberate red

Use the exact #764 checkout for two independent before runs and the red invocation. PowerShell variables from the preceding section remain in scope.

```powershell
$control = 'c5b7bf67293ad179cb2d0454258eefd7b086ec32'
$controlTree = '3083b1e5b7609b914cbd5762dab19a8be0f32e10'
git switch --detach $control
if ($LASTEXITCODE -ne 0) { throw 'Could not select #764' }
$controlArgs = @('--repo-root', $root, '--qa', $qa, '--expected-head', $control, '--expected-tree', $controlTree)

$firstBefore = & $python -I -B $launcher before @controlArgs
if ($LASTEXITCODE -ne 0) { throw 'First Motion observation failed' }
$reference = Join-Path $firstBefore 'settings.json'
$secondBefore = & $python -I -B $launcher before @controlArgs --reference $reference
if ($LASTEXITCODE -ne 0) { throw 'Second Motion observation failed' }
Get-Content -Raw -LiteralPath (Join-Path $secondBefore 'before-comparison.json')
$comparison = Join-Path $secondBefore 'before-comparison.json'

$red = & $python -I -B $launcher red @controlArgs --reference $reference --comparison $comparison
if ($LASTEXITCODE -ne 1) { throw 'Expected the deliberate Motion assertion failure' }
Get-Content -Raw -LiteralPath (Join-Path $red 'verdict.json')
```

Before mode records behavior with candidate assertions observed as booleans. Fundamental evidence checks still apply, including seeded readiness, trusted inputs, action completion, focus and hit outcomes, and clean network and console evidence. The comparison checks matched readiness, settings and semantic endpoints and reports observed phase and sampling differences for review. It binds two independently allocated runs by their source, method, run paths and nonces. Review any unresolved baseline interval without treating it as proof of stock behavior. Red, candidate, mutation and delivered invocations require both control receipts. Qualify both before observations after any method, dependency, browser or setting change.

The deliberate red runs the candidate assertions against #764. Freeze these expectations before measurement. Report actual identifiers and evidence alongside these expectations.

| Case on #764 | Expected red or positive control |
| --- | --- |
| Ordinary menu | `ordinary-open-travel`, `ordinary-open-240ms`, and the parallel close checks expose the missing authored Collapse height channel. Check the panel handoff separately. |
| Ordinary modal | `ordinary-open-240ms` exposes the 300 ms Bootstrap dialog channel. `ordinary-close-visible-end` and `ordinary-close-completion` expose truncated exit if the root disappears before travel finishes. |
| Ordinary drawer | Real Chest target, backdrop, storage and slide remain active. Both `ordinary-*-240ms` checks expose the 220 ms base setting. |
| Press | Outside release leaves the confirmation closed and seeded Log intact. Explicit keyboard activation opens it and Cancel returns focus. Record actual `press-*` color and bounds results from the base. |
| Log Details | Expands and collapses the seeded row, preserves focus and turns the actual chevron. This is the known immediate disclosure control. |
| All reduced actions | Record the first eligible frame and any independent lifecycle delay. An unresolved interval requires another observed run. |

Exit 1 means candidate assertions failed. Exit 2 means the browser execution or its evidence was invalid. A red run with no observed candidate failure exits 3. The red verdict must identify actual expected failures, with unrelated failures and already-passing checks visible.

The browser publishes its semantic verdict after the final loopback identity check, final receipt write, and browser cleanup. The launcher verifies the run nonce, method, source and mode and matches the child process exit to that post-cleanup verdict. It publishes `complete.json` after its own server shutdown. An incomplete run retains any diagnostics and exits 2. The intended red uses exit 1 with a completed matching verdict.

## Candidate, sensitivity and delivered main

Check out the exact committed candidate in the same checkout, then use its full commit and tree. The after invocation is also used on verified delivered `origin/main`. Carry the original qualified `$reference`, `$comparison` and QA pin forward.

```powershell
$appHead = (git rev-parse --verify 'HEAD^{commit}').Trim()
$appTree = (git rev-parse --verify 'HEAD^{tree}').Trim()
$appArgs = @('--repo-root', $root, '--qa', $qa, '--expected-head', $appHead,
             '--expected-tree', $appTree, '--reference', $reference, '--comparison', $comparison)
$after = & $python -I -B $launcher after @appArgs
if ($LASTEXITCODE -ne 0) { throw 'Motion candidate or delivered capture failed' }
Get-Content -Raw -LiteralPath (Join-Path $after 'verdict.json')
```

Run each sensitivity case on the passing committed candidate. Each invocation creates an isolated run, then executes positive, perturbed and restored actions in fresh contexts. The middle arm must trigger the named detector. Both stock arms must pass. The perturbed mechanism ends when its context closes.

```powershell
$mutations = @('menu-endpoint-jump', 'truncated-modal-exit', 'truncated-drawer-exit',
              'one-frame-button-lift', 'slow-disclosure-descendant', 'reduced-motion-css')
foreach ($case in $mutations) {
    $arm = & $python -I -B $launcher mutation @appArgs --mutation $case
    if ($LASTEXITCODE -ne 0) { throw "Motion sensitivity case failed - $case" }
    Get-Content -Raw -LiteralPath (Join-Path $arm 'verdict.json')
}
```

| Sensitivity case | Perturbation and required detector |
| --- | --- |
| `menu-endpoint-jump` | Set the actual panel's Collapse transition to zero duration. `ordinary-open-travel` rejects missing visible interior travel. |
| `truncated-modal-exit` | Hide the actual dialog root 145 ms after trusted Cancel. Its native close remains scheduled. `ordinary-close-visible-end` rejects the late loss of dialog boundary and title ink. |
| `truncated-drawer-exit` | Hide the actual drawer 145 ms after trusted Close. Its transform continues offscreen. `ordinary-close-visible-end` rejects the late loss of the visible drawer edge. |
| `one-frame-button-lift` | Translate the actual enabled button by four pixels on trusted pointerdown and restore the inline style before the next sampled frame. `press-stable-bounds` rejects displacement, and the mutation requires a native image of the displaced button. |
| `slow-disclosure-descendant` | Give the actual Log chevron a 300 ms rotation while its parent still opens immediately. `disclosure-open-descendants` rejects the animated subtree. |
| `reduced-motion-css` | Give the actual drawer its ordinary transform duration in a reduced context. `reduced-open-first-endpoint` rejects the first eligible frame. |

## Inspect the evidence

Both before runs, the candidate and delivered main use 390×844, scale 6, light mode, DPR 1, en-US and Asia/Jerusalem. Each action starts in a fresh Chromium context with loaded Inter. All four ordinary clips use the same dimensions, context configuration and actions. The paired reduced context executes the same actions. Red and mutation arms use the same ordinary recording load for these four cases. Their diagnostic videos stay under `diagnostic-originals/`. Review the four ordinary files in each completed clean run. Check the hold, action and settled endpoints. The encoder's playback timing can omit single compositor frames. Independent playback, launcher's EBML/size/digest receipt and lossless frame verdicts have separate evidence.

| Clip | Trusted action |
| --- | --- |
| `menu.webm` | Open the Log hamburger, observe the links and tab containment, then dismiss with Escape. |
| `modal.webm` | Open Log Clear, observe contained focus, then click Cancel. |
| `drawer.webm` | Open the Plan Volume targets by keyboard, observe Chest against the synthetic target, then click Close. |
| `press.webm` | Hold the hovered Log Clear button, move outside and release, then verify separate keyboard activation and Cancel. |

Each clean recording has ten `motions-<preference>-<action>.json` files. They include trusted input timestamps, causal DOM or Bootstrap events, readiness, requests, rAF geometry, paint, transitions, native lifecycle, hit and focus and compositor chronology. Trusted input is stamped in Window capture before Bootstrap's delegated Document handlers. For drawer Enter the receipt records its trusted click before the observed ARIA change.

The earliest post-input rAF must already carry the reduced DOM endpoint. Chrome can run rAF callbacks that produce no new compositor frame. The recorder captures the first same-thread renderer presentation with a nonzero BeginFrame identity. The animation and rendering trace intervals enclosing the first rAF must own that identity. Its actual display callback is matched separately from its trace screenshot. The screenshot event's recorded timestamp pairs it with a uniquely timed viewport PNG within less than half a rAF cadence. The screenshot's predicted display time is diagnostic. Overlapping screenshot and PNG times require independently identifiable paint. The comparison averages PNG pixels over each smaller trace-photo pixel's footprint. Full-resolution feature checks retain their own thresholds. The preceding PNG must carry the old feature pixels and the first qualifying presentation must carry the endpoint feature pixels. A real presentation between input and the first rAF remains unresolved because the rAF observer cannot identify the state that frame carried. A later frame cannot substitute for an earlier ambiguous or missing frame. An absent or ambiguous frame, missing causal event, cadence gap, or absent or contradictory feature pixels remains unresolved or fails the relevant predicate. Repeat the exact invocation and retain the original run. [Chrome frame lifecycle](https://chromium.googlesource.com/chromium/src.git/+/refs/heads/main/docs/life_of_a_frame.md) · [Chromium tracing implementation](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/content/browser/devtools/protocol/tracing_handler.cc)

During reduced modal dismissal the trace and PNG capture timestamps can overlap for two distinct displays. When both full-resolution PNGs fall within the unchanged timing windows for both trace screenshots, the recorder checks the first display and the immediate next display from the same source. Each exact sequence must have its own photograph. The first and second PNG must independently match their respective photographs, and each crossed match must fail the same feature comparison. Both assignments depend on actual raster evidence. The first PNG still has to show removal against an independently captured same-scroll reference, and the prior PNG must show the dialog. The adjacent PNG must independently show the settled viewport after native focus return. Ambiguous paint, other temporal overlaps, or insufficient frame identity leave the first presentation unresolved. The two display and screenshot identities, candidate timestamps and comparisons appear in adjacentRasterBinding.

PNG comparison uses measured feature regions and references from the same browser action. Menu checks its actual Log icon and low panel. The modal checks title and content boundary and observes either the painted scrim or the unchanged margin when app CSS hides that backdrop. Its hidden layout bounds are tracked separately from the visible dialog's Bootstrap staging transform. The drawer checks Chest ink, panel edge and exposed backdrop. In ordinary motion the trajectory requires actual edge and content paint at displaced intermediate geometry, the winning named 240 ms channel, and native images near the end of the property lifecycle. An overlay that becomes hidden before the final cadence windows fails the exit check. For press the per-frame bounds are independent of the actual foreground, background and border pixels. The release sequence captures held inside, held outside, released outside and re-hover references. A press action with directly observed stable feature pixels and no paint change may have no new native swap. The reduced press still requires an on-time physical paint change both on onset and during the outside release path. Disclosure checks the actual Log indicator and revealed planned field in addition to the DOM subtree. Native focus and lifecycle completion remain independent. Inspect feature PNGs alongside the receipt when software comparison or playback shows a questionable interval.

Menu and modal opening measurements end before the first deliberate focus-trap Tab. Their `open` screenshot records the natural opening endpoint before the key exercise. Their `before-close` screenshot records the actual viewport after Shift+Tab and Tab and supplies the prior image for dismissal. The raw sequence and both trusted keys remain in the action receipt. Scroll steps during the natural opening and dismissal are measured independently from overlay geometry. This distinguishes the deliberate focus exercise's document scroll from either presentation phase.

When the first reduced modal dismissal still exposes the viewport at the pre-close scroll offset, an independent closed Log context captures that exact offset after the measured action. Ordinary modal close also uses this reference if its latest drawable pose lacks a closed native viewport at that actual scroll and the title's raw paint is unresolved. Native closed references are associated with the compositor pose, since delivery time can report a later scroll during focus return. The independent page uses the same launch settings, nonce, seeded Log rows, scale, viewport and preference. The measured page keeps its genuine gesture and native focus/scroll return. The first reduced image must show actual removal against the same-scroll reference. The later final image and focus still show the settled page.

An ordinary moving PNG is associated with a unique Chromium screenshot on its actual capture clock and a uniquely neighboring native display receipt. The compositor forecast from that identified shot locates the sampled animated pose for geometry. Reduced first-frame qualification still follows the first actual display and its renderer bracket. When the first rAF callback attests the immediately following sequence as the first display, the consecutive same-thread render bracket must identify that sequence. Its callback must either attest the same display or explicitly report no independent presentation before it. The actual first display, unique full-resolution PNG, earlier rAF state, and feature comparisons remain required. The full-resolution reduced menu check uses both the Log icon and the low panel. Its compressed trace corroboration uses the low panel, which spans enough thumbnail pixels.

Ordinary travel requires painted evidence at an intermediate pose. Menu and drawer closing edges include samples on both sides of the boundary. Drawer Chest and modal title ink must appear at a displaced pose and beat the settled-pose comparison. For the fading ordinary modal, the independently visible background at its pre-close scroll separates fading title ink from the Log card text beneath it. Late edge checks use a 4 CSS-pixel observable extent. The fading title check uses a 0.05 opacity observation floor. Receipts show the last matched PNG, the last frame above the floor and the remaining interval through the actual transition event. This interval is marked as an unresolved raster tail, with an independent early-hide check over the whole native lifecycle.

Keep `source.json`, `settings.json`, `identity.json`, `motions.json`, action JSON, snapshots, runtime, nonce and raw recordings private. In the PR publish the authorized evidence paths, source and method digests, synthetic settings and summaries. Use the exact repository-relative paths of the four reviewed candidate WebMs. Mutation runs contain separate positive, perturbed and restored receipts. Scope and remaining gates are in the [signed Motion plan](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/f771e18f7e9d9b1e289cf10f7c965f017f56293a/docs/motion_redesign/PLANNING.md).
