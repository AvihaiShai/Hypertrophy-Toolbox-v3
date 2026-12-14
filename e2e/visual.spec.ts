import type { Page } from '@playwright/test';
import { expect, test, ROUTES, waitForPageReady } from './strict-fixtures';
import { PROFILE_DASHBOARD } from './profile-view-fixture';
import {
  expectFullPageScreenshot,
  installDeterminism,
  pinnedChromium,
  prepareForScreenshot,
  visualScreenshotOptions,
  waitForProfileVisualContent,
  waitForVisualReady,
  type VisualTheme,
} from './visual-helpers';

test.use(pinnedChromium);

const pages = [
  { name: 'welcome', route: ROUTES.HOME },
  { name: 'workout-plan', route: ROUTES.WORKOUT_PLAN },
  { name: 'workout-log', route: ROUTES.WORKOUT_LOG },
  { name: 'weekly-summary', route: ROUTES.WEEKLY_SUMMARY },
  { name: 'session-summary', route: ROUTES.SESSION_SUMMARY },
  { name: 'progression', route: ROUTES.PROGRESSION },
  { name: 'body-composition', route: ROUTES.BODY_COMPOSITION },
  { name: 'volume-splitter', route: ROUTES.VOLUME_SPLITTER },
  { name: 'user-profile', route: ROUTES.USER_PROFILE },
  { name: 'configuration', route: ROUTES.CONFIGURATION },
  { name: 'backup', route: ROUTES.BACKUP },
  { name: 'fatigue', route: ROUTES.FATIGUE },
] as const;

const viewports = [
  { name: 'mobile', width: 375, height: 812 },
  { name: 'tablet', width: 768, height: 1024 },
  { name: 'desktop', width: 1440, height: 900 },
] as const;

const themes: VisualTheme[] = ['light', 'dark'];

// Flask renders the current week before the browser's fixed clock takes effect.
// Check the real range before aligning the two displayed dates with April 18.
async function alignFatigueWeekToVisualClock(page: Page) {
  const dates = page.getByTestId('fatigue-page').locator('header time');
  await expect(dates).toHaveCount(2);
  const values = await dates.allInnerTexts();
  for (const [index, value] of values.entries()) {
    await expect(dates.nth(index)).toBeVisible();
    await expect(dates.nth(index)).toHaveAttribute('datetime', value);
    expect(value).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(new Date(value).toISOString().slice(0, 10)).toBe(value);
  }
  const [start, end] = values.map(value => new Date(value));
  expect(start.getUTCDay()).toBe(1);
  expect(end.getUTCDay()).toBe(0);
  expect(end.getTime() - start.getTime()).toBe(6 * 86_400_000);

  await dates.evaluateAll(elements => {
    const fixedWeek = ['2026-04-13', '2026-04-19'];
    elements.forEach((element, index) => {
      element.textContent = fixedWeek[index];
      element.setAttribute('datetime', fixedWeek[index]);
    });
  });
}

// The visual fixture data (plan rows + media_path thumbnails) is seeded by the
// web-server command when PW_VISUAL_SEED=1 (see playwright.config.ts), before
// Flask opens the DB. No per-spec runtime DB rewrite — that race-prone path
// (replacing DB_FILE under the running server, with a live-DB fallback) is gone.

for (const appPage of pages) {
  test.describe(`visual baseline: ${appPage.name}`, () => {
    for (const viewport of viewports) {
      for (const theme of themes) {
        test(`${appPage.name} ${viewport.name} ${theme}`, async ({ page }) => {
          await page.setViewportSize({
            width: viewport.width,
            height: viewport.height,
          });

          await installDeterminism(page, { theme });
          const profileDashboard = appPage.name === 'user-profile'
            ? page.waitForResponse(response => response.request().method() === 'GET' &&
                new URL(response.url()).pathname === PROFILE_DASHBOARD)
            : null;
          const [, dashboard] = await Promise.all([page.goto(appPage.route), profileDashboard]);
          if (dashboard) await waitForProfileVisualContent(page, dashboard);
          await waitForPageReady(page);
          if (appPage.name === 'fatigue' && process.env.PW_VISUAL_SEED === '1') {
            await alignFatigueWeekToVisualClock(page);
          }
          await prepareForScreenshot(page);
          // Completeness gate. prepareForScreenshot freezes animation and
          // settles images, but nothing before this asserted that the layout
          // had stopped moving, which is how a truncated baseline was
          // generated on 2026-08-02.
          await waitForVisualReady(page, { name: appPage.name });

          await expectFullPageScreenshot(
            page,
            `${appPage.name}-${viewport.name}-${theme}.png`,
            visualScreenshotOptions(page),
          );
        });
      }
    }
  });
}
