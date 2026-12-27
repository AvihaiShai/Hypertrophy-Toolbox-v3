import { defineConfig, type ReporterDescription } from '@playwright/test';
import path from 'node:path';
import defaults from '../playwright.config';
import { refuseUsedOutputs } from '../scripts/playwright-run.cjs';
import { keepProcessTo } from '../scripts/run-identity.cjs';

// The default test pattern would select every spec, so no check file selects nothing.
const NO_CHECK = 'no-frame-check-selected';

/**
 * The config of every frame-check route (#736, R21): one worker, no retries and the
 * launcher's own scratch server, never a reused one. `e2e/scripts/run_frame_check.py`
 * starts that server and names the route's check file in FRAME_CHECK. A check that is
 * started by hand has no server, so its global setup stops it.
 */
export function frameConfig(check: string | undefined) {
  if (check !== undefined && !/^[\w-]+\.check\.ts$/.test(check)) {
    throw new Error(`A frame check is a .check.ts file in e2e/, got ${check}`);
  }
  const run = process.env.FRAME_RUN;
  const baseURL = process.env.FRAME_URL;
  // The import above allowed only the address of the main config.
  if (baseURL) keepProcessTo(baseURL);
  // The legacy Log config can select a check without FRAME_CHECK or FRAME_RUN.
  const chromium = defaults.projects
    ?.filter(project => project.name === 'chromium')
    .map(project => ({ ...project, use: { ...project.use, channel: undefined } }));
  // The import above checked the outputs of the main config, not these.
  const outputDir = path.resolve(run ? path.join(run, 'playwright') : defaults.outputDir!);
  const reporter: ReporterDescription[] = [['list']];
  refuseUsedOutputs({ configDir: __dirname, outputDir, reporters: reporter });
  return defineConfig({
    testDir: __dirname,
    testMatch: check ?? NO_CHECK,
    workers: 1,
    retries: 0,
    timeout: 180_000,
    reporter,
    projects: check === 'workout-log-ordinary.check.ts'
      ? chromium?.map(project => ({ ...project, use: { ...project.use, launchOptions: { args: [] } } }))
      : chromium,
    use: { ...defaults.use, baseURL },
    outputDir,
    globalSetup: './global-setup.ts',
  });
}

export default frameConfig(process.env.FRAME_CHECK);
