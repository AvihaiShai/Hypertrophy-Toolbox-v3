import type { FullConfig } from '@playwright/test';
import { assertExpectedOutputs } from '../scripts/playwright-run.cjs';

export default function globalSetup(config: FullConfig) {
  assertExpectedOutputs(config);
}
