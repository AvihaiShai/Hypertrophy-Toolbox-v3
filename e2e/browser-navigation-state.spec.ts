/**
 * E2E Test: Browser Navigation State (Stateless Mode)
 *
 * Contract:
 * - Routine cascade always resets on back/refresh.
 * - Deep-link query for routine is ignored.
 */
import type { Page } from '@playwright/test';
import { test, expect } from './console-guard';
import { expectedNetworkFailure, observeWrites, openProfile, post, reply, signal } from './profile-state-fixture';
import { WEEK_LABELS, WEEK_START, weekChoice, withWeekStart } from './week-start-fixture';
import { ROUTES, SELECTORS, waitForPageReady } from './fixtures';

test.describe('Configuration bookmarks', () => {
  const targets = [
    ['profile-week-start', '[name="week_start"]'],
    ['profile-measurement-system', '[name="measurement_system"]'],
    ['profile-calibration-form', '.profile-calibration'],
    ...['form', 'title', 'content'].map(part => ['profile-fatigue-context-' + part, '.profile-fatigue-context']),
  ];
  for (const [bookmark, target] of targets) {
    test(bookmark + ' moves once and Back returns to the prior page', async ({ page }) => {
      await page.setViewportSize({ width: 375, height: 812 });
      await page.goto(ROUTES.WORKOUT_PLAN);
      await page.goto(ROUTES.USER_PROFILE + '#' + bookmark).catch(error => {
        if (!String(error).includes('interrupted by another navigation')) throw error;
      });
      await expect(page).toHaveURL(/\/configuration#.+/);
      await expect.poll(() => page.locator(target).evaluate(el => {
        const active = document.activeElement;
        if (!active || active === document.body || !(el.contains(active) || active.contains(el))) return false;
        const box = active.getBoundingClientRect();
        return box.top >= document.querySelector('#navbar')!.getBoundingClientRect().bottom - 1 && box.top < innerHeight;
      })).toBe(true);
      await page.goBack();
      await expect(page).toHaveURL(/\/workout_plan$/);
    });
  }

  test('live hash changes preserve lift, review and unknown destinations on Profile', async ({ page }) => {
    await openProfile(page);
    for (const hash of ['profile-calibration-content', 'lift-barbell_bench_press-weight', 'unknown']) {
      await page.evaluate(value => { location.hash = value; }, hash);
      await expect(page).toHaveURL(ROUTES.USER_PROFILE + '#' + hash);
    }
    await page.evaluate(() => { location.hash = 'profile-week-start'; });
    await expect(page).toHaveURL(/\/configuration#.+/);
    await expect(weekChoice(page)).toBeFocused();
  });
});

test.describe('Delayed Configuration delivery', () => {
  test.use({ consoleAllowlist: { expected: expectedNetworkFailure('POST', WEEK_START) } });
  for (const blocked of [false, true]) {
    test('timeout, reload and a late week commit with session storage ' + (blocked ? 'blocked' : 'available'),
      async ({ page }) => {
        await page.clock.install();
        if (blocked) await page.addInitScript(() => {
          Object.defineProperty(window, 'sessionStorage', { get() { throw new DOMException('Blocked', 'SecurityError'); } });
        });
        await withWeekStart(page, 'monday', async () => {
          await page.reload();
          const writes = observeWrites(page, [WEEK_START]);
          const received = signal();
          const deliver = signal();
          // Hold the only browser request outside Flask until after the browser has aborted it.
          await page.route('**' + WEEK_START, async route => {
            received.release();
            await deliver.reached;
            await route.abort('aborted').catch(error => {
              if (!/invalid interception|already handled|target.*closed/i.test(String(error))) throw error;
            });
          }, { times: 1 });
          try {
            const aborted = page.waitForEvent('requestfailed', req => req.url().endsWith(WEEK_START));
            const week = weekChoice(page);
            await week.selectOption('saturday');
            await received.reached;
            await page.clock.fastForward(120_000);
            await expect(page.locator('main')).toContainText(/Save unconfirmed/i);
            await aborted;
            await expect(week).toBeDisabled();
            await expect(page.getByRole('combobox', { name: 'Measurement system' })).toBeEnabled();
            const check = page.getByRole('button', { name: /Check saved value|Check again/i });
            const read = reply(page, ROUTES.CONFIGURATION, 'GET');
            await check.click();
            expect((await read).request().isNavigationRequest()).toBe(false);
            await expect(page.locator('main')).toContainText(/Currently stored/i);
            await expect(week).toHaveValue('monday');
            await expect(week).toBeDisabled();
            await page.reload();
            await expect(page.locator('main')).toContainText(/Save unconfirmed|Currently stored/i);
            await expect(week).toBeDisabled();
            expect(writes).toEqual([{ path: WEEK_START, data: { week_start: 'saturday' } }]);
            // Deliver the captured payload once, independently of the cancelled connection.
            await post(page.request, WEEK_START, writes[0].data);
            await check.press('Enter');
            await expect(week).toHaveValue('saturday');
            await expect(page.locator('[name="fatigue_context_period"] option[value="this_week"]')).toHaveText(WEEK_LABELS.saturday);
            await expect(page.locator('main')).toContainText(/Currently stored/i);
            await page.getByRole('button', { name: /Resume editing/i }).click();
            await expect(week).toBeEnabled();
            await expect(page.locator('main')).toContainText(/earlier save may still finish/i);
            await page.reload();
            await expect(week).toBeEnabled();
            expect(writes).toHaveLength(1);
          } finally {
            deliver.release();
          }
        });
      });
  }
});

type RoutineState = {
  env: string;
  program: string;
  day: string;
  hidden: string;
};

async function readRoutineState(page: Page): Promise<RoutineState> {
  const env = await page.locator(SELECTORS.ROUTINE_ENV).inputValue();
  const program = await page.locator(SELECTORS.ROUTINE_PROGRAM).inputValue();
  const day = await page.locator(SELECTORS.ROUTINE_DAY).inputValue();
  const hidden = await page.locator('#routine').inputValue();
  return { env, program, day, hidden };
}

async function selectRoutine(page: Page): Promise<void> {
  await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
  await page.waitForFunction(() => {
    const select = document.getElementById('routine-program') as HTMLSelectElement;
    return !!select && select.options.length > 1;
  });
  await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
  await page.waitForFunction(() => {
    const select = document.getElementById('routine-day') as HTMLSelectElement;
    return !!select && select.options.length > 1;
  });
  await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');
}

function expectBlankState(state: RoutineState): void {
  expect(state.env).toBe('');
  expect(state.program).toBe('');
  expect(state.day).toBe('');
  expect(state.hidden).toBe('');
}

test.describe('Browser Navigation Stateless Behavior', () => {
  test('back navigation resets full routine selection', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectRoutine(page);

    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
    await page.goBack();
    await waitForPageReady(page);

    const state = await readRoutineState(page);
    expectBlankState(state);
  });

  test('page refresh resets full routine selection', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectRoutine(page);

    await page.reload();
    await waitForPageReady(page);

    const state = await readRoutineState(page);
    expectBlankState(state);
  });

  test('deep-link routine query is ignored in stateless mode', async ({ page }) => {
    await page.goto('/workout_plan?routine=GYM%20-%20Full%20Body%20-%20Workout%20A');
    await waitForPageReady(page);

    const state = await readRoutineState(page);
    expectBlankState(state);
  });
});
