/**
 * E2E Test: Browser Navigation State (Stateless Mode)
 *
 * Contract:
 * - Routine cascade always resets on back/refresh.
 * - Deep-link query for routine is ignored.
 */
import type { APIRequestContext, Page } from '@playwright/test';
import {
  checkWarning, eraseInAnotherTab, expectRefused, missEraseNotice, openSettled, pinnedWrites, REAL_REFUSAL,
  refreshFromWarning, STALE, startEmpty, writeReply,
} from './stale-tab';
import { createBodySnapshot, listBodySnapshots, saveProfile, SNAPSHOT } from './body-composition-fixture';
import { addGoal, CONTROL_GOALS, DELETE_GOAL, goalRow } from './progression-fixture';
import { addPlanRow, BENCH, loadPlan, planData, planRows, ROUTINE_A } from './workout-plan-fixture';
import { test, expect } from './console-guard';
import {
  CALIBRATION, dashboard, expectedNetworkFailure, observeWrites, openProfile, post, readSuccess, reply,
  seedLearnedBench, signal,
} from './profile-state-fixture';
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

const GENERATION_HEADER = 'x-ht-generation';
const UNAVAILABLE = 'Restart the app, then refresh this page before making changes.';
const PROFILE = '/api/user_profile';
const UNITS = PROFILE + '/measurement_system';
const LEARNING = PROFILE + '/calibration_settings';
const FATIGUE = PROFILE + '/fatigue_context_settings';
const AGE = '#profile-age';
const AGE_STATUS = '#profile-demographics-form [data-autosave-status]';

const unavailable = { status: 503, json: { ok: false, status: 'error', message: UNAVAILABLE, error: {
  code: 'GENERATION_UNAVAILABLE', message: UNAVAILABLE, requestId: 'refused',
} } };

async function eraseAndReplace(request: APIRequestContext) {
  await startEmpty(request);
  await saveProfile(request, { gender: 'F', age: 40, height_cm: 165, weight_kg: 60 });
}

async function checkReplacement(page: Page, age = '40') {
  const response = await page.request.get(ROUTES.USER_PROFILE);
  expect(response.ok()).toBe(true);
  const values = await page.evaluate(html => {
    const stored = new DOMParser().parseFromString(html, 'text/html');
    return ['gender', 'age', 'height', 'weight'].map(id =>
      (stored.getElementById('profile-' + id) as HTMLInputElement).value);
  }, await response.text());
  expect(values[0]).toBe('F');
  expect(values.slice(1).map(Number)).toEqual([Number(age), 165, 60]);
}

test.describe('Generation checks on navigation', () => {
  test('Profile loaded across erase compares the old pin on first display and refresh permits a new edit',
    async ({ page, request }) => {
      await saveProfile(request);
      let original: string | undefined;
      await page.route('**' + ROUTES.USER_PROFILE, async route => {
        const response = await route.fetch();
        original = response.headers()[GENERATION_HEADER];
        await eraseAndReplace(request);
        await route.fulfill({ response });
      }, { times: 1 });
      const probe = reply(page, '/', 'GET');
      await page.goto(ROUTES.USER_PROFILE);
      const current = (await probe).headers()[GENERATION_HEADER];
      expect(original).toBeTruthy();
      expect(current).not.toEqual(original);
      await expect(page.locator('meta[name="ht-generation"]')).toHaveAttribute('content', original!);
      const refresh = await checkWarning(page);
      const writes = observeWrites(page, [PROFILE]);
      await page.locator('#profile-demographics-form').evaluate((form: HTMLFormElement) => form.requestSubmit());
      await checkReplacement(page);
      expect(writes).toHaveLength(0);
      // The new meta is parsed before Profile binds its autosave listeners.
      await Promise.all([page.waitForEvent('domcontentloaded'), refresh.click()]);
      await expect(page.locator('meta[name="ht-generation"]')).toHaveAttribute('content', current);
      await page.locator(AGE).fill('41');
      await expect(page.locator(AGE_STATUS)).toHaveAttribute('data-autosave-status', 'saved');
      await checkReplacement(page, '41');
      expect(writes).toHaveLength(1);
    });

  test('Back after erase cannot refill the old Profile into a new document', async ({ page, request }) => {
    await saveProfile(request);
    await openProfile(page);
    const original = await page.locator('meta[name="ht-generation"]').getAttribute('content');
    await page.locator(AGE).fill('35');
    await expect(page.locator(AGE_STATUS)).toHaveAttribute('data-autosave-status', 'saved');
    await page.goto(ROUTES.HOME);
    await eraseAndReplace(request);
    const writes = observeWrites(page, [PROFILE]);
    await page.goBack();
    await expect(page).toHaveURL(ROUTES.USER_PROFILE);
    if (await page.locator('meta[name="ht-generation"]').getAttribute('content') === original) {
      const refresh = await checkWarning(page);
      await Promise.all([page.waitForEvent('domcontentloaded'), refresh.click()]);
    }
    await expect(page.locator(AGE)).toHaveValue('40');
    await expect(page.locator('#profile-gender')).toHaveValue('F');
    await checkReplacement(page);
    expect(writes).toHaveLength(0);
  });

  test('restored Profile drops queued edits and ignores a late previous-generation success', async ({ page, request }) => {
    await saveProfile(request);
    await openProfile(page);
    const writes = observeWrites(page, [PROFILE]);
    const sent = signal();
    const release = signal();
    await page.route('**' + PROFILE, async route => {
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      sent.release();
      await release.reached;
      await route.fulfill({ response });
    }, { times: 1 });
    try {
      await page.locator(AGE).fill('35');
      await sent.reached;
      await page.locator(AGE).fill('36');
      await page.locator('#profile-demographics-form').evaluate((form: HTMLFormElement) => form.requestSubmit());
      await eraseAndReplace(request);
      await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
      await checkWarning(page);
      const delivered = reply(page, PROFILE, 'POST');
      release.release();
      await (await delivered).finished();
      await expect(page.locator(AGE_STATUS)).toContainText(STALE);
      await expect(page.locator(AGE_STATUS + ' [data-autosave-retry]')).toBeDisabled();
      await checkReplacement(page);
      expect(writes).toHaveLength(1);
    } finally {
      release.release();
    }
  });
});

test.describe('Starter Plan queue across an erase in another tab', () => {
  test.use({ consoleAllowlist: { expected: [REAL_REFUSAL] } });

  test('a refused starter stops the removal queued behind it and keeps the new plan', async ({ page }) => {
    const starter = '/generate_starter_plan';
    const write = 'POST ' + starter;
    const generate = async () => {
      await page.locator('#more-btn').click();
      await page.locator('#generate-plan-btn').click();
      await page.locator('#generatePlanSubmit').click();
    };
    await startEmpty(page.request);
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    const [old] = await planData(page.request);
    await missEraseNotice(page);
    await openSettled(page, ROUTES.WORKOUT_PLAN);
    const writes = pinnedWrites(page);
    const receipts: string[] = [];
    page.on('request', request => {
      if (request.url().includes('/api/plan_edits/')) receipts.push(request.url());
    });
    const submitted = signal();
    const deliver = signal();
    // Hold the request in front of the server. The server answers it after the erase.
    await page.route('**' + starter, async route => {
      submitted.release();
      await deliver.reached;
      await route.continue();
    }, { times: 1 });
    try {
      await generate();
      await submitted.reached;
      // Enter the production queue while Starter owns its modal.
      await page.evaluate(id => {
        const app = window as Window & { removeExercise?: (id: number) => Promise<void> };
        void app.removeExercise!(id);
      }, old.id);
      const fresh = await eraseInAnotherTab(page);
      await addPlanRow(page.request, ROUTINE_A, BENCH, { weight: 101 });
      const saved = await planData(page.request);
      expect(saved, 'the queued removal names the new row').toMatchObject([{ id: old.id, weight: 101 }]);

      await expectRefused(page, write, async () => deliver.release());
      await checkWarning(page);
      expect(await planData(fresh.request)).toEqual(saved);
      await refreshFromWarning(page);
      expect(await planData(fresh.request), 'the refresh does not replay the queue').toEqual(saved);
      expect(writes).toEqual([write]);

      const accepted = writeReply(page, write);
      await generate();
      expect((await accepted).ok()).toBe(true);
      expect((await planData(fresh.request)).length).toBeGreaterThan(1);
      expect(writes).toEqual([write, write]);
      expect(receipts, 'a known refusal needs no receipt lookup').toEqual([]);
    } finally {
      deliver.release();
    }
  });
});

/** Each surface repeats one edit: refused from the page left open, then accepted after its refresh. */
const surfaces: {
  name: string; route: string; write: string;
  seed: (request: APIRequestContext) => Promise<unknown>;
  read: (page: Page) => Promise<unknown>;
  /** Bring a loaded page to the point where one more action sends the write. */
  prepare?: (page: Page) => Promise<unknown>;
  edit: (page: Page) => Promise<unknown>;
}[] = [{
  name: 'Plan removal', route: ROUTES.WORKOUT_PLAN, write: 'POST /remove_exercise',
  seed: request => addPlanRow(request, ROUTINE_A, BENCH),
  read: page => planData(page.request),
  edit: page => planRows(page).first().getByRole('button', { name: 'Remove' }).click(),
}, {
  name: 'Log clear', route: ROUTES.WORKOUT_LOG, write: 'POST /clear_workout_log',
  seed: async request => {
    await addPlanRow(request, ROUTINE_A, BENCH);
    await post(request, '/export_to_workout_log');
  },
  read: async page => readSuccess(await page.request.get('/get_workout_logs')),
  edit: async page => {
    await page.locator('#clear-log-btn').click();
    await page.locator('#confirm-clear-log-btn').click();
  },
}, {
  name: 'Configuration week start', route: ROUTES.CONFIGURATION, write: 'POST ' + WEEK_START,
  seed: request => post(request, WEEK_START, { week_start: 'sunday' }),
  read: page => storedValues(page, ROUTES.CONFIGURATION, '[name="week_start"]'),
  edit: page => weekChoice(page).selectOption('saturday'),
}, {
  name: 'Configuration measurement system', route: ROUTES.CONFIGURATION, write: 'POST ' + UNITS,
  seed: request => post(request, UNITS, { measurement_system: 'imperial' }),
  read: async page => Object.entries(await readSuccess<object>(await page.request.get(UNITS))),
  edit: page => page.locator('[name="measurement_system"]').selectOption('metric'),
}, {
  name: 'Configuration learned calibration', route: ROUTES.CONFIGURATION, write: 'POST ' + LEARNING,
  seed: request => post(request, LEARNING, { mode: 'suggest', allow_related_exercise_learning: true }),
  read: async page => Object.entries(await readSuccess<object>(await page.request.get(LEARNING))),
  edit: page => page.locator('[name="allow_related_exercise_learning"]').click(),
}, {
  name: 'Configuration fatigue context', route: ROUTES.CONFIGURATION, write: 'POST ' + FATIGUE,
  seed: request => post(request, FATIGUE, { enabled: true, context_source: 'logged', context_period: 'last_4_weeks' }),
  read: async page => Object.entries(await readSuccess<object>(await page.request.get(FATIGUE))),
  edit: page => page.locator('[name="fatigue_context_source"]').selectOption('planned'),
}, {
  name: 'Plan learned reset', route: ROUTES.WORKOUT_PLAN, write: 'POST ' + CALIBRATION + '/reset',
  seed: request => seedLearnedBench(request),
  read: async page => (await dashboard(page.request)).learned,
  prepare: async page => {
    const estimated = reply(page, '/api/user_profile/estimate', 'GET');
    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(BENCH);
    await estimated;
    await page.locator('#workout-estimate-trace-toggle').click();
  },
  edit: page => page.locator('[data-learned-reset]').click(),
}, {
  name: 'Body Composition save', route: ROUTES.BODY_COMPOSITION, write: 'POST ' + SNAPSHOT,
  seed: async request => {
    await saveProfile(request);
    await createBodySnapshot(request, '2026-01-10T08:00:00Z', 96);
  },
  read: page => listBodySnapshots(page.request),
  edit: page => page.locator('#bc-save').click(),
}, {
  name: 'Progression goal deletion', route: ROUTES.PROGRESSION, write: 'DELETE ' + DELETE_GOAL + 1,
  seed: request => addGoal(request, CONTROL_GOALS[0]),
  read: page => storedValues(page, ROUTES.PROGRESSION, '.delete-goal'),
  edit: async page => {
    await goalRow(page, 1).locator('.delete-goal').click();
    await page.locator('#confirmDeleteGoal').click();
  },
}, {
  name: 'Volume save and activate', route: ROUTES.VOLUME_SPLITTER, write: 'POST /api/save_volume_plan',
  seed: request => post(request, '/api/save_volume_plan', { mode: 'basic', training_days: 4, volumes: { Chest: 18 } }),
  read: async page => Object.entries(await readSuccess<object>(await page.request.get('/api/volume_history'))),
  edit: async page => {
    await page.locator('.volume-slider').first().press('End');
    await page.locator('#calculate-volume').click();
    await page.locator('#save-activate-volume').click();
  },
}];

/** The values in a newly rendered page, read without navigating the tab under test. */
async function storedValues(page: Page, route: string, selector: string) {
  const response = await page.request.get(route);
  expect(response.ok()).toBe(true);
  return page.evaluate(({ html, selector }) => {
    const stored = new DOMParser().parseFromString(html, 'text/html');
    return [...stored.querySelectorAll<HTMLElement>(selector)].map(element =>
      element instanceof HTMLSelectElement ? element.value : element.dataset.goalId);
  }, { html: await response.text(), selector });
}

test.describe('Real refusals after an erase in another tab', () => {
  test.use({ consoleAllowlist: { expected: [REAL_REFUSAL] } });

  for (const { name, route, write, seed, read, prepare, edit } of surfaces) {
    test(name + ' is refused once, keeps the new data and works after a refresh', async ({ page }) => {
      await startEmpty(page.request);
      await seed(page.request);
      await missEraseNotice(page);
      await openSettled(page, route);
      await prepare?.(page);
      const fresh = await eraseInAnotherTab(page);
      await seed(page.request);
      const saved = await read(fresh);
      expect(saved).not.toHaveLength(0);
      const writes = pinnedWrites(page);
      const receipts: string[] = [];
      page.on('request', request => {
        if (request.url().includes('/api/plan_edits/')) receipts.push(request.url());
      });

      await expectRefused(page, write, () => edit(page));
      await checkWarning(page);
      expect(await read(fresh)).toEqual(saved);
      await refreshFromWarning(page);
      await expect(page.locator('main')).not.toContainText('Save unconfirmed');
      expect(await read(fresh), 'the refresh does not replay the edit').toEqual(saved);
      expect(writes).toEqual([write]);

      await prepare?.(page);
      const accepted = writeReply(page, write);
      await edit(page);
      expect((await accepted).ok()).toBe(true);
      expect(await read(fresh)).not.toEqual(saved);
      expect(writes).toEqual([write, write]);
      expect(receipts, 'a known refusal needs no receipt lookup').toEqual([]);
    });
  }
});

test('an erase clears the receipt of a committed plan edit', async ({ page }) => {
  await startEmpty(page.request);
  await addPlanRow(page.request, ROUTINE_A, BENCH);
  await missEraseNotice(page);
  await openSettled(page, ROUTES.WORKOUT_PLAN);
  const removed = writeReply(page, 'POST /remove_exercise');
  await planRows(page).first().getByRole('button', { name: 'Remove' }).click();
  const response = await removed;
  expect(response.ok()).toBe(true);
  const receipt = async () => readSuccess(
    await page.request.get('/api/plan_edits/' + response.request().headers()['x-plan-edit-id']));
  expect(await receipt()).toMatchObject({ state: 'committed', response: { ok: true } });
  const fresh = await eraseInAnotherTab(page);
  expect(await receipt()).toEqual({ state: 'unknown', response: null });
  await addPlanRow(page.request, ROUTINE_A, BENCH);
  await loadPlan(fresh);
  await expect(planRows(fresh)).toHaveCount(1);
});

test.describe('Generation unavailable', () => {
  test.use({ consoleAllowlist: { expected: [{
    match: 'Failed to load resource: the server responded with a status of 503 (Service Unavailable)',
    reason: 'Simulated unavailable generation or offline Home probe.',
  }] } });

  test('a silent Profile save shows restart guidance, disables Retry and leaves stored age unchanged',
    async ({ page, request }) => {
      await saveProfile(request);
      await openProfile(page);
      const writes = observeWrites(page, [PROFILE]);
      await page.route('**' + PROFILE, route => route.fulfill(unavailable));
      await page.locator(AGE).fill('35');
      const refresh = await checkWarning(page, UNAVAILABLE);
      await expect(page.locator(AGE_STATUS + ' [data-autosave-retry]')).toBeDisabled();
      await Promise.all([page.waitForEvent('domcontentloaded'), refresh.click()]);
      await expect(page.locator(AGE)).toHaveValue('34');
      expect(writes).toHaveLength(1);
    });

  test('probe failure pauses writes until a successful recheck without replay', async ({ page, baseURL }) => {
    let checks = 0;
    await page.route(new URL('/', baseURL).href, route =>
      ++checks === 1 ? route.fulfill({ status: 503 }) : route.continue());
    await openProfile(page);
    const check = page.getByRole('button', { name: 'Check again', exact: true });
    await expect(check).toBeVisible();
    const writes = observeWrites(page, [PROFILE]);
    await page.locator('#profile-demographics-form').evaluate((form: HTMLFormElement) => form.requestSubmit());
    const probe = reply(page, '/', 'GET');
    await check.click();
    expect((await probe).ok()).toBe(true);
    expect(checks).toBe(2);
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    expect(writes).toHaveLength(0);
    await page.locator(AGE).fill('42');
    await expect(page.locator(AGE_STATUS)).toHaveAttribute('data-autosave-status', 'saved');
    expect(writes).toHaveLength(1);
  });
});
