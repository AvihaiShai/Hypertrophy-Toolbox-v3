import type { FullConfig } from '@playwright/test';
import { assertExpectedOutputs } from '../scripts/playwright-run.cjs';
import { startSession } from '../scripts/run-identity.cjs';

/** Runs after the server has started. No test starts if this throws, and the returned function runs last. */
export default async function globalSetup(config: FullConfig) {
  assertExpectedOutputs(config);
  return startSession(config.projects[0].use.baseURL ?? '');
}
