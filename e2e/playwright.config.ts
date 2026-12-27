import { requireRepositoryRoot } from '../scripts/playwright-run.cjs';

// Playwright looks for a config only where it starts. Without this file, a start in
// e2e/ would find no config, and nothing would check which results it deletes.
requireRepositoryRoot();
throw new Error('Use playwright.config.ts in the repository root. Nothing was changed.');
