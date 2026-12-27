import { defineConfig, devices } from '@playwright/test';
import fs from 'fs';
import path from 'path';
import { chromiumOptions } from './scripts/playwright-browser.cjs';
import { isListing, prepareRun, refuseUsedOutputs, requireRepositoryRoot } from './scripts/playwright-run.cjs';
import { RUN_HEADER, isReusing, keepProcessTo, prepareReuse, requireLocalOrigin, reuseURL } from './scripts/run-identity.cjs';

requireRepositoryRoot();

const venvPython = process.platform === 'win32'
  ? path.join(process.cwd(), '.venv', 'Scripts', 'python.exe')
  : path.join(process.cwd(), '.venv', 'bin', 'python');
const pythonExecutable = fs.existsSync(venvPython) ? `"${venvPython}"` : 'python';
const configuredWorkers = Number(process.env.PW_WORKERS ?? '1');
const workers = Number.isFinite(configuredWorkers) && configuredWorkers > 0 ? configuredWorkers : 1;

/* One port resolves every URL in this file: the port Flask listens on, the URL
   webServer polls for readiness, and the baseURL specs navigate against. They
   are derived from a single binding rather than written out three times because
   the failure mode of a mismatch is not a clear error — the server comes up
   fine on one port, the browser drives another, and the run hangs until the
   120s webServer timeout with nothing pointing at the cause.

   No test session may use 5000, because the owner's own app runs there (#1031). */
const DEFAULT_PORT = 5070;
const APP_PORT = 5000;
const DEFAULT_HOST = '127.0.0.1';

function resolvePort(): number {
  const raw = process.env.PW_PORT;
  if (raw === undefined || raw === '') {
    return DEFAULT_PORT;
  }
  const parsed = Number(raw);
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > 65535) {
    throw new Error(`PW_PORT must be an integer between 1 and 65535, got "${raw}".`);
  }
  if (parsed === APP_PORT) {
    throw new Error(`Port ${APP_PORT} belongs to the owner's own app. Choose another PW_PORT, or unset it to use ${DEFAULT_PORT}.`);
  }
  return parsed;
}

const port = resolvePort();
const serverURL = `http://${DEFAULT_HOST}:${port}`;

/* Letting PW_BASE_URL disagree with PW_PORT would reintroduce exactly the split
   this block removes, so it is a hard error rather than a precedence rule
   someone has to remember. */
if (process.env.PW_BASE_URL) {
  const declared = requireLocalOrigin(process.env.PW_BASE_URL);
  if (declared.port !== port) {
    throw new Error(
      `PW_BASE_URL (${declared.origin}) and the resolved port (${port}) disagree. ` +
      'Flask would listen on one port while the tests drove another. ' +
      'Set PW_PORT to match, or leave PW_BASE_URL unset to derive it.'
    );
  }
}

/* Every session gets its own new folder with its own database, so no session can
   overwrite another one's data or results.

   PW_REUSE_SERVER=1 is the exception: no server starts, and the read-only specs
   reach the running one through a gateway. See scripts/run-identity.cjs. */
const reused = isReusing() ? prepareReuse(serverURL) : undefined;
const run = reused === undefined ? prepareRun() : undefined;
const baseURL = reused === undefined ? serverURL : reuseURL();
/* Before Playwright loads a spec, because a spec can already send something then. */
keepProcessTo(baseURL);
/* CI keeps one fixed results path, because its jobs upload it and every runner starts empty. */
const artifactsRoot = process.env.TEST_ARTIFACTS_DIR
  ?? (process.env.CI ? 'artifacts' : path.join(run?.folder ?? reused ?? '', 'reports'));
const playwrightArtifactsDir = path.join(artifactsRoot, 'playwright');

/* CI-only JUnit and JSON reporters, gated on process.env.CI so local
   `npx playwright test` (and the --update-snapshots visual-baseline workflow) keep
   the interactive list + html reporters untouched. JUnit keeps one final outcome
   per test; the JSON report keeps every retry attempt for
   scripts/ci_retry_report.py. Each CI job runs on its own runner, so a fixed
   filename never collides — the uploaded artifact is named per job. */
const ciReporters: import('@playwright/test').ReporterDescription[] = process.env.CI
  ? [
      ['junit', { outputFile: path.join(playwrightArtifactsDir, 'junit.xml') }],
      ['json', { outputFile: path.join(playwrightArtifactsDir, 'results.json') }],
    ]
  : [];

/* Playwright empties these folders before any test or setup code runs. The report
   folder is emptied even by --list, so a listing gets no report. */
const reporter: import('@playwright/test').ReporterDescription[] = isListing(process.argv) ? [['list']] : [
  ['list'],
  ['html', { outputFolder: path.join(playwrightArtifactsDir, 'report') }],
  ...ciReporters,
];
const outputDir = path.join(playwrightArtifactsDir, 'test-results');
refuseUsedOutputs({ outputDir, reporters: reporter });

/* Throwaway DB the web server runs against, inside this session's own run folder,
   so the suite never touches the developer's live data/database.db. The
   web-server command seeds it — Playwright starts webServer before globalSetup, so
   seeding in globalSetup would race the server's first DB open (CI failure).

   PW_DB_PATH only chooses another place for it. Its folder must not exist yet. */
/* PW_VISUAL_SEED=1 seeds the throwaway DB with the full visual fixture (plan rows
   + media_path thumbnails preserved) instead of the user-state-wiped functional
   seed, so the visual specs get their data from the web server before Flask opens
   the DB — no per-spec runtime DB rewrite. Default (unset) keeps the functional
   suite on prepare_e2e_db.py. */
const seed = process.env.PW_VISUAL_SEED === '1' ? 'visual' : 'functional';
const defaultViewport = { width: 1440, height: 900 };
const deterministicChromiumArgs = [
  '--disable-font-subpixel-positioning',
  '--font-render-hinting=none',
  '--disable-gpu',
  '--disable-skia-runtime-opts',
  '--run-all-compositor-stages-before-draw',
  '--disable-threaded-animation',
  '--disable-threaded-scrolling',
  '--disable-checker-imaging',
  '--disable-image-animation-resync',
  '--force-color-profile=srgb',
];

/**
 * Playwright configuration for Hypertrophy Toolbox E2E tests
 * @see https://playwright.dev/docs/test-configuration
 */
export default defineConfig({
  testDir: './e2e',
  /* Run tests in files in parallel */
  fullyParallel: false,
  /* Fail the build on CI if you accidentally left test.only in the source code. */
  forbidOnly: !!process.env.CI,
  /* Retry on CI only */
  retries: process.env.CI ? 2 : 0,
  /* Opt out of parallel tests on CI. */
  workers,
  /* Reporter to use. See https://playwright.dev/docs/test-reporters */
  reporter,
  outputDir,
  globalSetup: './e2e/global-setup.ts',
  snapshotPathTemplate: '{testDir}/__screenshots__/{platform}/{testFilePath}-snapshots/{arg}{ext}',
  /* Shared settings for all the projects below. See https://playwright.dev/docs/api/class-testoptions. */
  use: {
    /* Base URL to use in actions like `await page.goto('/')`. Specs and the
       `request` fixture both resolve relative paths against this, which is why
       none of them spell out a host. */
    baseURL,
    /* The server refuses a request that names another run. The ID is not secret. */
    extraHTTPHeaders: { [RUN_HEADER]: process.env.HT_RUN_ID ?? '' },
    locale: 'en-US',
    timezoneId: 'UTC',
    colorScheme: 'light',
    viewport: defaultViewport,
    deviceScaleFactor: 1,
    /* Collect trace when retrying the failed test. See https://playwright.dev/docs/trace-viewer */
    trace: 'on-first-retry',
    /* Screenshot on failure */
    screenshot: 'only-on-failure',
    /* Video recording */
    video: 'on-first-retry',
  },

  /* Configure projects for major browsers */
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        ...chromiumOptions(),
        locale: 'en-US',
        timezoneId: 'UTC',
        colorScheme: 'light',
        viewport: defaultViewport,
        deviceScaleFactor: 1,
        launchOptions: {
          args: deterministicChromiumArgs,
        },
      },
    },
    // Uncomment to add more browsers
    // {
    //   name: 'firefox',
    //   use: { ...devices['Desktop Firefox'] },
    // },
    // {
    //   name: 'webkit',
    //   use: { ...devices['Desktop Safari'] },
    // },
  ],

  /* Run your local dev server before starting the tests */
  webServer: run && {
    /* Own this session's run, seed its DB, then start the app against it. */
    command: `${pythonExecutable} ${path.join('scripts', 'run_isolated.py')} serve --seed ${seed}`,
    url: baseURL,
    reuseExistingServer: false,
    timeout: 120 * 1000,
    /* Added to the inherited environment. Do not copy process.env here: Playwright
       writes this object to its reports, and the environment holds the run's token.

       HT_PORT is the app's own existing knob (utils.config.runtime_port), not a
       new one — app.py already serves on it. Passing the same resolved `port`
       that produced baseURL above is what makes the server and the browser
       agree by construction. */
    env: {
      DB_FILE: run.database,
      HT_RUNTIME_DIR: run.runtime,
      HT_PORT: String(port),
    },
  },

  /* Global timeout settings */
  timeout: 30000,
  expect: {
    timeout: 10000,
  },
});
