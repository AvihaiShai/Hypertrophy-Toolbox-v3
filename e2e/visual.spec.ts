import type { Page } from '@playwright/test';
import { expect, test, ROUTES, waitForPageReady } from './strict-fixtures';
import { PROFILE_DASHBOARD } from './profile-view-fixture';
import {
  expectFullPageScreenshot,
  installDeterminism,
  prepareForScreenshot,
  visualScreenshotOptions,
  waitForProfileVisualContent,
  waitForVisualReady,
  type VisualTheme,
} from './visual-helpers';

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

// ---------------------------------------------------------------------------
// TEMPORARY (#885 Plan v2 D6, G1-2). One-off open-preview screenshots for the
// owner's by-eye sign-off. This block exists only on the throwaway branch
// scratch/885-open-preview-capture and on a local working copy while it runs;
// it is never merged. It writes plain PNGs with page.screenshot (no snapshot
// name), so it adds no baseline. It adds one synthetic home-alternative row
// through the app's API and removes it again, so later specs see the seed.
// ---------------------------------------------------------------------------
import { expect as weekExpect } from './strict-fixtures';

const WEEK_SHOT_DIR = process.platform === 'linux'
  ? 'e2e/__screenshots__/linux/week-preview-885'
  : 'artifacts/885-gate/week-preview-win32';
const WEEK_HOME_ROUTINE = 'Home Workout - Full Body - Workout A';

test.describe('one-off week preview capture (#885, never merged)', () => {
  for (const viewport of [{ name: '390', width: 390, height: 844 }, { name: '1440', width: 1440, height: 900 }] as const) {
    for (const theme of themes) {
      test(`week-preview ${viewport.name} ${theme}`, async ({ page }) => {
        const added = await page.request.post('/add_exercise', {
          data: {
            routine: WEEK_HOME_ROUTINE, exercise: 'Barbell Curl', sets: 2,
            min_rep_range: 10, max_rep_range: 15, rir: 1, weight: 30,
          },
        });
        weekExpect(added.ok(), await added.text()).toBe(true);
        try {
          await page.setViewportSize({ width: viewport.width, height: viewport.height });
          await installDeterminism(page, { theme });
          await page.goto(ROUTES.WORKOUT_PLAN);
          await waitForPageReady(page);
          await page.locator('#routine-tabs [data-routine="all"]').click();
          await page.locator('#routine-review-toggle').click();
          const region = page.locator('#routine-review');
          await weekExpect(region).toHaveAttribute('data-review-state', 'ready');
          await region.getByRole('button', { name: 'Preview a week', exact: true }).click();
          const counts = region.getByRole('spinbutton', { name: /^Times this week: / });
          await weekExpect(counts).toHaveCount(2);
          await prepareForScreenshot(page);
          // A full-page shot clipped to the region: an element shot scrolls the
          // region under the fixed navbar, which then covers its heading.
          const shot = async (state: string) => {
            await page.evaluate(() => window.scrollTo(0, 0));
            const box = await region.boundingBox();
            if (!box) throw new Error('the review region has no box');
            await page.screenshot({
              path: `${WEEK_SHOT_DIR}/week-preview-${viewport.name}-${theme}-${state}.png`,
              fullPage: true,
              clip: { x: box.x, y: box.y, width: box.width, height: box.height },
              animations: 'disabled',
              caret: 'hide',
            });
          };
          await shot('1-opening');
          for (const [index, value] of [[0, 2], [1, 1]] as const) {
            await counts.nth(index).fill(String(value));
            await counts.nth(index).press('Enter');
            await weekExpect(counts.nth(index)).toHaveValue(String(value));
          }
          await weekExpect(region.getByRole('status')).toHaveText(/^Week preview updated: \d+ prescribed sets?\.$/);
          await shot('2-counts');
        } finally {
          const plan = await (await page.request.get('/get_workout_plan')).json();
          for (const row of plan.data as { id: number; routine: string }[]) {
            if (row.routine === WEEK_HOME_ROUTINE) {
              const removed = await page.request.post('/remove_exercise', { data: { id: row.id } });
              weekExpect(removed.ok(), await removed.text()).toBe(true);
            }
          }
        }
      });
    }
  }
});
