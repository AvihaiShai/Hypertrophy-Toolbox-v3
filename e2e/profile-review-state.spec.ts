import type { APIRequestContext, Page, Response, Route } from '@playwright/test';
import { test, expect, type ConsoleAllowlist } from './console-guard';
import { ROUTES, SELECTORS } from './fixtures';

const LIFTS = '/api/user_profile/lifts';
const PREFERENCES = '/api/user_profile/preferences';
const CALIBRATION = '/api/user_profile/calibration';
const DASHBOARD = `${CALIBRATION}/dashboard`;
const PROMOTE = `${CALIBRATION}/promote`;
const REMOVE = `${CALIBRATION}/unignore_transfer`;
const CLEAR = `${CALIBRATION}/clear_ignored_transfers`;
const RESET = `${CALIBRATION}/reset_all`;
const BENCH = 'Barbell Bench Press';
const BENCH_KEY = 'barbell_bench_press';
const SQUAT_KEY = 'barbell_back_squat';
const LEARNED_EMPTY = 'No learned calibrations yet — log scored sets to build them.';
const IGNORED_EMPTY = 'No ignored related transfers.';

type Lift = { lift_key: string; weight_kg: number | null; reps: number | null };
type Transfer = { source_exercise_name: string; target_exercise_name: string };
type Learned = {
  exercise_name: string;
  existing_reference: Pick<Lift, 'weight_kg' | 'reps'> | null;
  promotable: boolean;
  promote_weight_kg: number;
  promote_reps: number;
};
type Dashboard = { learned: Learned[]; ignored_transfers: Transfer[] };
type Promotion = Lift & { overwrote: boolean; previous: Learned['existing_reference'] };

const exercisePair = (source: string, target: string): Transfer => ({
  source_exercise_name: source,
  target_exercise_name: target,
});
// Dashboard order is newest first, with descending insertion ID as the tie-breaker.
const firstPair = exercisePair(BENCH, 'Incline Dumbbell Bench Press');
const secondPair = exercisePair(BENCH, 'Machine Chest Press');
const thirdPair = exercisePair('Dumbbell Bench Press', 'Machine Chest Press');
const pairPayload = (pair: Transfer) => ({
  source_exercise: pair.source_exercise_name,
  target_exercise: pair.target_exercise_name,
});
const savedLift = (key: string, weight: number | null, reps: number | null): Lift => ({
  lift_key: key, weight_kg: weight, reps,
});
const review = (page: Page) => page.locator('[data-calibration-review]');
const liftForm = (page: Page) => page.locator('#profile-lifts-form');
const liftStatus = (page: Page) => liftForm(page).locator('[data-autosave-status]');
const liftField = (page: Page, key: string, field: 'weight' | 'reps') =>
  liftForm(page).locator(`#lift-${key}-${field}`);
const promote = (page: Page) => review(page).locator(`[data-promote-exercise="${BENCH}"]`);
const remove = (page: Page, { source_exercise_name, target_exercise_name }: Transfer) =>
  review(page).locator(
    `[data-unignore-source="${source_exercise_name}"][data-unignore-target="${target_exercise_name}"]`,
  );
const dashboardRetry = (page: Page) => review(page).getByRole('button', { name: /Retry/i });

function signal() {
  let release!: () => void;
  const reached = new Promise<void>((resolve) => { release = resolve; });
  return { reached, release };
}

function reply(page: Page, path: string, method: string) {
  return page.waitForResponse((response) =>
    new URL(response.url()).pathname === path && response.request().method() === method);
}

async function readSuccess<T>(response: Pick<Response, 'ok' | 'json' | 'url'>): Promise<T> {
  const json = await response.json();
  expect(response.ok(), `${response.url()}: ${JSON.stringify(json)}`).toBe(true);
  expect(json).toMatchObject({ ok: true, status: 'success' });
  return json.data;
}

async function post(request: APIRequestContext, path: string, data: unknown = {}) {
  return readSuccess(await request.post(path, { data }));
}

async function dashboard(request: APIRequestContext) {
  return readSuccess<Dashboard>(await request.get(DASHBOARD));
}

function expectedHttp503(method: 'GET' | 'POST', ...paths: string[]): ConsoleAllowlist {
  const requestId = '\\[req_\\d+_[a-z0-9]+\\]';
  return {
    expected: [
      {
        match: 'Failed to load resource: the server responded with a status of 503 (Service Unavailable)',
        reason: 'Chromium reports the deliberate Profile HTTP 503 without its request URL',
      },
      ...paths.flatMap((path) => {
        const request = `\\{url: ${path}, method: ${method}`;
        return [
          {
            match: new RegExp(`^${requestId} API Error: ${request}, status: 503, error: Object\\}$`),
            reason: `fetch-wrapper reports the injected 503 from ${method} ${path}`,
          },
          {
            match: new RegExp(`^${requestId} API Error \\(final\\): ${request}, error: Object\\}$`),
            reason: `fetch-wrapper reports the final injected failure from ${method} ${path}`,
          },
        ];
      }),
    ],
  };
}

async function fail(route: Route, method: 'GET' | 'POST', message: string) {
  expect(route.request().method()).toBe(method);
  await route.fulfill({
    status: 503,
    json: { ok: false, status: 'error', message, error: { code: 'INTERNAL_ERROR', message } },
  });
}

async function openProfile(page: Page) {
  const loaded = reply(page, DASHBOARD, 'GET');
  const response = await page.goto(ROUTES.USER_PROFILE);
  expect(response?.ok()).toBe(true);
  await readSuccess<Dashboard>(await loaded);
}

async function seedLearnedBench(request: APIRequestContext) {
  await post(request, '/clear_workout_log');
  await post(request, '/clear_workout_plan');
  await post(request, RESET);
  await post(request, '/api/user_profile/calibration_settings', { mode: 'suggest' });
  await post(request, '/add_exercise', {
    routine: 'GYM - Full Body - Workout A', exercise: BENCH, sets: 3,
    min_rep_range: 6, max_rep_range: 8, weight: 100, rir: 2,
  });
  await post(request, '/export_to_workout_log');
  const logs = await readSuccess<{ id: number; exercise: string }[]>(
    await request.get('/get_workout_logs'),
  );
  expect(logs).toHaveLength(1);
  expect(logs[0].exercise).toBe(BENCH);
  expect(await post(request, '/update_workout_log', {
    id: logs[0].id,
    updates: { scored_weight: 112.5, scored_min_reps: 8, scored_max_reps: 8, scored_rir: 2 },
  })).toMatchObject({ calibration: { status: 'updated' } });
  expect((await dashboard(request)).learned).toEqual([
    expect.objectContaining({
      exercise_name: BENCH, promotable: true, promote_weight_kg: 112.5, promote_reps: 8,
    }),
  ]);
}

async function clearScoredFixture(request: APIRequestContext) {
  await post(request, '/clear_workout_log');
  await post(request, '/clear_workout_plan');
  await post(request, '/api/user_profile/calibration_settings', { mode: 'off' });
}

async function cleanReview(request: APIRequestContext) {
  await post(request, RESET);
  await post(request, CLEAR);
}

async function seedPairs(request: APIRequestContext, pairs: Transfer[]) {
  for (const pair of pairs) {
    expect(await post(request, `${CALIBRATION}/ignore_transfer`, pairPayload(pair)))
      .toMatchObject(pairPayload(pair));
  }
  expect((await dashboard(request)).ignored_transfers).toEqual(
    expect.arrayContaining(pairs.map((pair) => expect.objectContaining(pair))),
  );
}

async function expectLift(page: Page, lift: Lift) {
  const weight = liftField(page, lift.lift_key, 'weight');
  await expect.poll(async () => {
    const value = await weight.inputValue();
    return value === '' ? null : Number(value);
  }, { message: `weight for ${lift.lift_key}` }).toBe(lift.weight_kg);
  await expect(liftField(page, lift.lift_key, 'reps')).toHaveValue(String(lift.reps ?? ''));
}

async function reloadProfile(page: Page) {
  expect((await page.reload())?.ok()).toBe(true);
}

async function confirmFrom(page: Page, action: ReturnType<typeof promote>, accept: boolean) {
  const confirm = page.waitForEvent('dialog');
  const click = action.press('Enter');
  const dialog = await confirm;
  const message = dialog.message();
  try {
    expect(dialog.type()).toBe('confirm');
  } finally {
    if (accept) await dialog.accept();
    else await dialog.dismiss();
  }
  await click;
  return message;
}

function observeWrites(page: Page, paths: string[]) {
  const writes: { path: string; data: unknown }[] = [];
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname;
    if (request.method() === 'POST' && paths.includes(path)) {
      writes.push({ path, data: request.postDataJSON() });
    }
  });
  return writes;
}

test.describe('Profile review state', () => {
  test.beforeEach(async ({ request }) => {
    await cleanReview(request);
  });
  test.afterEach(async ({ request }) => {
    await clearScoredFixture(request);
    await cleanReview(request);
  });

  for (const state of [
    { name: 'populated lists', learned: true, ignored: true },
    { name: 'empty learned list', learned: false, ignored: true },
    { name: 'empty ignored list', learned: true, ignored: false },
    { name: 'two empty lists', learned: false, ignored: false },
  ]) {
    test(`uses the completed dashboard for ${state.name}`, async ({ page, request }) => {
      if (state.learned) await seedLearnedBench(request);
      if (state.ignored) await seedPairs(request, [firstPair]);
      await openProfile(page);

      const learnedEmpty = review(page).getByText(LEARNED_EMPTY, { exact: true });
      const ignoredEmpty = review(page).getByText(IGNORED_EMPTY, { exact: true });
      if (state.learned) {
        await expect(promote(page)).toBeVisible();
        await expect(learnedEmpty).toBeHidden();
      } else {
        await expect(learnedEmpty).toBeVisible();
      }
      if (state.ignored) {
        await expect(remove(page, firstPair)).toBeVisible();
        await expect(ignoredEmpty).toBeHidden();
      } else {
        await expect(ignoredEmpty).toBeVisible();
      }
      const empties = review(page).locator('.ui-empty-state:visible');
      const visibleMessages = [state.learned ? null : LEARNED_EMPTY, state.ignored ? null : IGNORED_EMPTY];
      await expect(empties).toHaveCount(state.learned && state.ignored ? 0 : 1, { timeout: 2500 });
      for (const message of visibleMessages) {
        if (message) await expect(empties).toContainText(message);
      }
    });
  }

  test.describe(() => {
    test.use({ consoleAllowlist: expectedHttp503('GET', DASHBOARD) });

    test('shows loading and load failure before a real empty result returned by Retry', async ({ page }) => {
      const entered = signal();
      const releaseFirstRead = signal();
      let failReads = true;
      let firstRead = true;
      await page.route(`**${DASHBOARD}`, async (route) => {
        expect(route.request().method()).toBe('GET');
        if (firstRead) {
          firstRead = false;
          entered.release();
          await releaseFirstRead.reached;
        }
        if (failReads) await fail(route, 'GET', 'Failed to load calibration dashboard');
        else await route.fallback();
      });

      await page.goto(ROUTES.USER_PROFILE);
      await entered.reached;
      try {
        await expect.soft(review(page).getByText(LEARNED_EMPTY, { exact: true })).toBeHidden({ timeout: 1000 });
        await expect.soft(review(page).getByText(IGNORED_EMPTY, { exact: true })).toBeHidden({ timeout: 1000 });
        await expect.soft(review(page).getByText(/Loading.*calibration|Loading review/i)).toBeVisible({ timeout: 1000 });
      } finally {
        releaseFirstRead.release();
      }
      await expect(review(page).getByText(/(?:fail|unable|couldn.t).*load|load.*fail/i)).toBeVisible({ timeout: 6000 });
      await expect(review(page).getByText(LEARNED_EMPTY, { exact: true })).toBeHidden();
      await expect(review(page).getByText(IGNORED_EMPTY, { exact: true })).toBeHidden();

      failReads = false;
      const retried = reply(page, DASHBOARD, 'GET');
      await dashboardRetry(page).click();
      expect(await readSuccess(await retried)).toEqual({ learned: [], ignored_transfers: [] });
      await expect(dashboardRetry(page)).toBeHidden();
      await expect(review(page).locator('.ui-empty-state:visible')).toContainText(LEARNED_EMPTY);
      await expect(review(page).locator('.ui-empty-state:visible')).toContainText(IGNORED_EMPTY);
    });

    test('applies an exact pair removal once and retries its failed refresh as a read', async ({ page, request }) => {
      await seedLearnedBench(request);
      await seedPairs(request, [firstPair, secondPair, thirdPair]);
      await openProfile(page);
      const writes = observeWrites(page, [REMOVE, RESET, CLEAR, PROMOTE]);
      await expect.soft(promote(page)).toHaveAccessibleName(/Promote.*Barbell Bench Press/i, { timeout: 1000 });
      await expect.soft(remove(page, firstPair)).toHaveAccessibleName(
        /Remove.*Barbell Bench Press.*Incline Dumbbell Bench Press/i, { timeout: 1000 },
      );
      await expect.soft(remove(page, secondPair)).toHaveAccessibleName(
        /Remove.*Barbell Bench Press.*Machine Chest Press/i, { timeout: 1000 },
      );

      let failRefresh = true;
      await page.route(`**${DASHBOARD}`, async (route) => {
        expect(route.request().method()).toBe('GET');
        if (failRefresh) await fail(route, 'GET', 'Failed to load calibration dashboard');
        else await route.fallback();
      });

      const removed = reply(page, REMOVE, 'POST');
      await remove(page, secondPair).press('Enter');
      expect(await readSuccess(await removed)).toEqual(pairPayload(secondPair));
      const committed = (await dashboard(request)).ignored_transfers;
      expect(committed).toHaveLength(2);
      expect(committed).toEqual(expect.arrayContaining([
        expect.objectContaining(firstPair), expect.objectContaining(thirdPair),
      ]));
      await expect.soft(remove(page, secondPair)).toBeHidden({ timeout: 1000 });
      await expect(remove(page, firstPair)).toBeVisible();
      await expect(remove(page, thirdPair)).toBeVisible();
      await expect(promote(page)).toBeVisible();
      await expect(review(page).getByText(/last (?:successfully )?loaded|last successful|previously loaded/i)).toBeVisible({ timeout: 6000 });
      await expect(dashboardRetry(page)).toBeVisible();
      await expect(remove(page, firstPair)).toBeFocused();

      failRefresh = false;
      const retried = reply(page, DASHBOARD, 'GET');
      await dashboardRetry(page).click();
      expect((await readSuccess<Dashboard>(await retried)).ignored_transfers).toEqual(committed);
      await expect(dashboardRetry(page)).toBeHidden();
      await expect(remove(page, secondPair)).toBeHidden();
      expect(writes).toEqual([{ path: REMOVE, data: pairPayload(secondPair) }]);
    });
  });

  test('keeps the newest refresh and leaves deliberately moved focus alone', async ({ page, request }) => {
    await seedPairs(request, [firstPair, secondPair, thirdPair]);
    await openProfile(page);
    const writes = observeWrites(page, [REMOVE]);
    const oldRead = signal();
    const releaseOldRead = signal();
    const newRead = signal();
    const releaseNewRead = signal();
    let olderId: string | undefined;
    await page.route(`**${DASHBOARD}`, async (route) => {
      expect(route.request().method()).toBe('GET');
      if (olderId !== undefined) {
        newRead.release();
        await releaseNewRead.reached;
        await route.fallback();
        return;
      }
      olderId = route.request().headers()['x-request-id'];
      expect(olderId).toBeTruthy();
      const older = await route.fetch();
      const snapshot = await readSuccess<Dashboard>(older);
      expect(snapshot.ignored_transfers).toEqual(expect.arrayContaining([
        expect.objectContaining(secondPair), expect.objectContaining(thirdPair),
      ]));
      expect(snapshot.ignored_transfers).toHaveLength(2);
      oldRead.release();
      await releaseOldRead.reached;
      if (!route.request().failure()) await route.fulfill({ response: older });
    });

    await remove(page, firstPair).press('Enter');
    await oldRead.reached;
    // A newer read may cancel the older fetch as soon as it starts.
    const superseded = Promise.race([
      page.waitForEvent('console', (message) => message.text().includes(`[${olderId}] API Success:`)),
      page.waitForEvent('requestfailed', (request) => request.headers()['x-request-id'] === olderId),
    ]);
    try {
      const latest = reply(page, DASHBOARD, 'GET');
      await remove(page, secondPair).press('Enter');
      await newRead.reached;
      const outside = liftField(page, SQUAT_KEY, 'weight');
      await outside.focus();
      releaseNewRead.release();
      const latestSnapshot = await readSuccess<Dashboard>(await latest);
      expect(latestSnapshot.ignored_transfers).toEqual([expect.objectContaining(thirdPair)]);
      await expect(remove(page, thirdPair)).toBeVisible();
      await expect(remove(page, secondPair)).toBeHidden();

      await expect(outside).toBeFocused();
      releaseOldRead.release();
      await superseded;
      await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => resolve())));
      await expect(remove(page, firstPair)).toBeHidden();
      await expect(remove(page, secondPair)).toBeHidden();
      await expect(remove(page, thirdPair)).toBeVisible();
      await expect(outside).toBeFocused();
      expect(writes).toEqual([
        { path: REMOVE, data: pairPayload(firstPair) },
        { path: REMOVE, data: pairPayload(secondPair) },
      ]);
    } finally {
      releaseOldRead.release();
      releaseNewRead.release();
    }
  });

  test.describe(() => {
    test.use({ consoleAllowlist: expectedHttp503('POST', REMOVE) });

    test('keeps rejected actions in place and restores focus after the last and bulk removals', async ({ page, request }) => {
      await seedLearnedBench(request);
      await seedPairs(request, [firstPair, secondPair, thirdPair]);
      await openProfile(page);
      const writes = observeWrites(page, [REMOVE, RESET, CLEAR]);
      const rejectedResponse = (route: Route) => fail(route, 'POST', 'Could not remove the ignored transfer');
      await page.route(`**${REMOVE}`, rejectedResponse);
      const rejected = reply(page, REMOVE, 'POST');
      await remove(page, firstPair).press('Enter');
      expect((await rejected).status()).toBe(503);
      await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(/(?:couldn.t|could not|failed to).*remove/i);
      await expect(remove(page, firstPair)).toBeFocused();
      expect((await dashboard(request)).ignored_transfers).toHaveLength(3);
      await page.unroute(`**${REMOVE}`, rejectedResponse);

      const removed = reply(page, REMOVE, 'POST');
      await remove(page, firstPair).press('Enter');
      expect(await readSuccess(await removed)).toEqual(pairPayload(firstPair));
      await expect(remove(page, firstPair)).toBeHidden();
      await expect.soft(remove(page, secondPair)).toBeFocused({ timeout: 1500 });

      const clear = review(page).getByRole('button', { name: /Clear all ignored transfers/i });
      const cleared = reply(page, CLEAR, 'POST');
      expect(await confirmFrom(page, clear, true)).toMatch(/Clear all ignored/i);
      await readSuccess(await cleared);
      await expect.soft(clear).toBeHidden({ timeout: 1500 });
      await expect.soft(review(page).getByRole('heading', { name: 'Ignored related transfers' }))
        .toBeFocused({ timeout: 1500 });
      expect((await dashboard(request)).ignored_transfers).toEqual([]);
      await expect(promote(page)).toBeVisible();

      const reset = review(page).getByRole('button', { name: /Reset all learned calibration/i });
      const resetDone = reply(page, RESET, 'POST');
      expect(await confirmFrom(page, reset, true)).toMatch(/Reset all learned/i);
      await readSuccess(await resetDone);
      await expect.soft(reset).toBeHidden({ timeout: 1500 });
      await expect.soft(review(page).getByRole('heading', { name: 'Learned calibrations' }))
        .toBeFocused({ timeout: 1500 });
      expect((await dashboard(request)).learned).toEqual([]);
      expect(writes).toEqual([
        { path: REMOVE, data: pairPayload(firstPair) },
        { path: REMOVE, data: pairPayload(firstPair) },
        { path: CLEAR, data: {} },
        { path: RESET, data: {} },
      ]);
    });
  });
});

test.describe('Profile promotion persistence', () => {
  test.beforeEach(async ({ request }) => {
    await cleanReview(request);
    await post(request, LIFTS, [savedLift(BENCH_KEY, null, null), savedLift(SQUAT_KEY, null, null)]);
    await seedLearnedBench(request);
  });
  test.afterEach(async ({ request }) => {
    await clearScoredFixture(request);
    await cleanReview(request);
    await post(request, LIFTS, [savedLift(BENCH_KEY, null, null), savedLift(SQUAT_KEY, null, null)]);
  });

  test('persists the returned first promotion when another lift autosaves and Profile reloads', async ({ page, request }) => {
    await openProfile(page);
    await expectLift(page, savedLift(BENCH_KEY, null, null));
    const chest = page.locator('[data-bodymap-pane="front"] [data-bodymap-muscle="Chest"]').first();
    const band = page.locator('[data-insights-band]');
    await expect(chest).toBeVisible();
    await expect(chest).not.toHaveClass(/state-measured/);
    const previousBand = await band.locator('[data-band-count]').innerText();
    const writes = observeWrites(page, [PROMOTE, LIFTS]);
    const promoted = reply(page, PROMOTE, 'POST');
    expect(await confirmFrom(page, promote(page), true)).toMatch(/112\.5 kg\s*[×x]\s*8/);
    const returned = await readSuccess<Promotion>(await promoted);
    expect(returned).toMatchObject({ ...savedLift(BENCH_KEY, 112.5, 8), overwrote: false, previous: null });
    expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 112.5, reps: 8 });
    await expect.soft(chest).toHaveClass(/state-measured/, { timeout: 1000 });
    await expect.soft(band.locator('[data-band-count]')).not.toHaveText(previousBand, { timeout: 1000 });
    expect(writes).toEqual([{ path: PROMOTE, data: { exercise: BENCH, overwrite: false } }]);

    const bulk = reply(page, LIFTS, 'POST');
    await liftField(page, SQUAT_KEY, 'weight').fill('102');
    await liftField(page, SQUAT_KEY, 'reps').fill('6');
    const posted = await readSuccess<Lift[]>(await bulk);
    expect(posted).toContainEqual(savedLift(SQUAT_KEY, 102, 6));
    expect.soft(posted).toContainEqual(savedLift(BENCH_KEY, returned.weight_kg, returned.reps));
    await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
    await reloadProfile(page);
    await expectLift(page, savedLift(SQUAT_KEY, 102, 6));
    await expectLift(page, savedLift(BENCH_KEY, returned.weight_kg, returned.reps));
    await expect(chest).toHaveClass(/state-measured/);
    expect((await dashboard(request)).learned[0].existing_reference)
      .toEqual({ weight_kg: returned.weight_kg, reps: returned.reps });
  });

  test('settles an older full-array write before confirming and merges only untouched promotion fields', async ({ page, request }) => {
    await post(request, LIFTS, [savedLift(BENCH_KEY, 90, 5)]);
    await openProfile(page);
    const olderArrived = signal();
    const releaseOlder = signal();
    const promotionArrived = signal();
    const releasePromotion = signal();
    const ordering: string[] = [];
    const writes = observeWrites(page, [LIFTS, PROMOTE]);
    let firstBulk = true;
    let prompt = '';
    page.on('dialog', async (dialog) => {
      ordering.push('confirm');
      prompt = dialog.message();
      await dialog.accept();
    });
    await page.route(`**${LIFTS}`, async (route) => {
      expect(route.request().method()).toBe('POST');
      if (!firstBulk) {
        await route.fallback();
        return;
      }
      firstBulk = false;
      const received: Lift[] = route.request().postDataJSON();
      const bench = received.find((lift) => lift.lift_key === BENCH_KEY);
      expect([Number(bench?.weight_kg), Number(bench?.reps)]).toEqual([95, 5]);
      expect(received).toContainEqual(savedLift(SQUAT_KEY, null, null));
      olderArrived.release();
      await releaseOlder.reached;
      const older = await route.fetch();
      expect(await readSuccess<Lift[]>(older)).toContainEqual(savedLift(BENCH_KEY, 95, 5));
      ordering.push('old write committed');
      await route.fulfill({ response: older });
    });
    await page.route(`**${DASHBOARD}`, async (route) => {
      expect(route.request().method()).toBe('GET');
      ordering.push('dashboard read');
      await route.fallback();
    });
    await page.route(`**${PROMOTE}`, async (route) => {
      expect(route.request().method()).toBe('POST');
      ordering.push('promotion dispatched');
      promotionArrived.release();
      await releasePromotion.reached;
      await route.fallback();
    });

    try {
      await liftField(page, BENCH_KEY, 'weight').fill('95');
      await liftForm(page).evaluate((form: HTMLFormElement) => form.requestSubmit());
      await olderArrived.reached;
      expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 90, reps: 5 });
      await liftField(page, BENCH_KEY, 'reps').fill('7');
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'pending');
      await promote(page).press('Enter');
      releaseOlder.release();
      await promotionArrived.reached;
      expect.soft(ordering).toEqual(['old write committed', 'dashboard read', 'confirm', 'promotion dispatched']);
      expect.soft(prompt).toMatch(/95 kg\s*[×x]\s*5/);
      expect.soft(prompt).toMatch(/(?:unsaved|draft)[\s\S]*95 kg\s*[×x]\s*7/i);
      expect.soft(prompt).toMatch(/112\.5 kg\s*[×x]\s*8/);
      expect.soft(writes).toHaveLength(2);
      expect(writes.find((write) => write.path === PROMOTE)?.data)
        .toEqual({ exercise: BENCH, overwrite: true });

      const merged = page.waitForResponse((response) =>
        new URL(response.url()).pathname === LIFTS &&
        response.request().method() === 'POST' &&
        response.request().postDataJSON().some((lift: Lift) => lift.lift_key === SQUAT_KEY && Number(lift.weight_kg) === 104),
      );
      // The final weight equals its value at confirmation. The two real edits still own it.
      await liftField(page, BENCH_KEY, 'weight').fill('109');
      await liftField(page, BENCH_KEY, 'weight').fill('95');
      await liftField(page, SQUAT_KEY, 'weight').fill('104');
      await liftField(page, SQUAT_KEY, 'reps').fill('6');
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'pending');
      await liftForm(page).evaluate((form: HTMLFormElement) => form.requestSubmit());
      await expect.soft(liftStatus(page)).toHaveAttribute('data-autosave-status', 'pending', { timeout: 1000 });
      expect.soft(writes.filter((write) => write.path === LIFTS)).toHaveLength(1);

      const promotion = reply(page, PROMOTE, 'POST');
      releasePromotion.release();
      const returned = await readSuccess<Promotion>(await promotion);
      expect(returned).toMatchObject({ ...savedLift(BENCH_KEY, 112.5, 8), overwrote: true });
      const persisted = await readSuccess<Lift[]>(await merged);
      expect(persisted).toContainEqual(savedLift(SQUAT_KEY, 104, 6));
      expect(persisted).toContainEqual(savedLift(BENCH_KEY, 95, returned.reps));
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
      await reloadProfile(page);
      await expectLift(page, savedLift(BENCH_KEY, 95, returned.reps));
      await expectLift(page, savedLift(SQUAT_KEY, 104, 6));
      expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 95, reps: 8 });
    } finally {
      releaseOlder.release();
      releasePromotion.release();
    }
  });

  test.describe(() => {
    test.use({ consoleAllowlist: expectedHttp503('POST', LIFTS, PROMOTE) });

    test('native cancellation and a rejected promotion preserve a draft that can be saved and promoted again', async ({ page, request }) => {
      await post(request, LIFTS, [savedLift(BENCH_KEY, 90, 5)]);
      await openProfile(page);
      let failSave = true;
      await page.route(`**${LIFTS}`, async (route) => {
        if (failSave) await fail(route, 'POST', 'Reference lift write rejected');
        else await route.fallback();
      });
      const writes = observeWrites(page, [PROMOTE]);
      await liftField(page, BENCH_KEY, 'weight').fill('96');
      await liftField(page, BENCH_KEY, 'weight').blur();
      const failedSave = reply(page, LIFTS, 'POST');
      await liftForm(page).evaluate((form: HTMLFormElement) => form.requestSubmit());
      expect((await failedSave).status()).toBe(503);
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'error');

      expect(await confirmFrom(page, promote(page), false)).toMatch(/90 kg\s*[×x]\s*5/);
      await expect(promote(page)).toBeFocused();
      await expectLift(page, savedLift(BENCH_KEY, 96, 5));
      expect(writes).toEqual([]);
      expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 90, reps: 5 });

      const reject = (route: Route) => fail(route, 'POST', 'Failed to promote calibration');
      await page.route(`**${PROMOTE}`, reject);
      const rejected = reply(page, PROMOTE, 'POST');
      await confirmFrom(page, promote(page), true);
      expect((await rejected).status()).toBe(503);
      await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(/failed to promote|couldn.t promote/i);
      await expectLift(page, savedLift(BENCH_KEY, 96, 5));
      expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 90, reps: 5 });
      await page.unroute(`**${PROMOTE}`, reject);

      failSave = false;
      const recovered = reply(page, LIFTS, 'POST');
      await liftForm(page).getByRole('button', { name: 'Retry', exact: true }).click();
      expect(await readSuccess<Lift[]>(await recovered)).toContainEqual(savedLift(BENCH_KEY, 96, 5));
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
      const successful = reply(page, PROMOTE, 'POST');
      expect.soft(await confirmFrom(page, promote(page), true)).toMatch(/96 kg\s*[×x]\s*5/);
      const returned = await readSuccess<Promotion>(await successful);
      expect(returned).toMatchObject({
        ...savedLift(BENCH_KEY, 112.5, 8), overwrote: true, previous: { weight_kg: 96, reps: 5 },
      });
      await reloadProfile(page);
      await expectLift(page, returned);
      expect(writes).toEqual([
        { path: PROMOTE, data: { exercise: BENCH, overwrite: true } },
        { path: PROMOTE, data: { exercise: BENCH, overwrite: true } },
      ]);
    });
  });
});

test('Profile estimator state reproduces the squat-only Moderate Leg Press example after reload', async ({ page, request }) => {
  await post(request, '/clear_workout_log');
  await cleanReview(request);
  const exercise = await readSuccess(await request.get('/get_exercise_info/Leg%20Press'));
  expect(exercise).toMatchObject({
    exercise_name: 'Leg Press', primary_muscle_group: 'Quadriceps', mechanic: 'Compound',
    equipment: expect.stringMatching(/machine/i),
  });
  await openProfile(page);
  const liftKeys = await liftForm(page).locator('.reference-lift-row[data-lift-key]').evaluateAll(
    (rows) => rows.map((row) => (row as HTMLElement).dataset.liftKey!),
  );
  const blanks = liftKeys.map((key) => savedLift(key, null, null));
  await post(request, LIFTS, blanks);
  await post(request, PREFERENCES, { accessory: 'light' });
  await reloadProfile(page);
  try {
    const lifts = reply(page, LIFTS, 'POST');
    await liftField(page, SQUAT_KEY, 'weight').fill('100');
    await liftField(page, SQUAT_KEY, 'reps').fill('5');
    const loneSquat = savedLift(SQUAT_KEY, 100, 5);
    const saved = await readSuccess<Lift[]>(await lifts);
    expect(saved.filter(({ weight_kg, reps }) => weight_kg !== null || reps !== null)).toEqual([loneSquat]);
    await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');

    const preferences = reply(page, PREFERENCES, 'POST');
    await page.locator('#profile-preferences-form [data-tier="accessory"] label')
      .filter({ has: page.locator('input[value="moderate"]') }).click();
    expect(await readSuccess(await preferences)).toMatchObject({ accessory: 'moderate' });
    await reloadProfile(page);
    await expectLift(page, loneSquat);
    await expectLift(page, savedLift('leg_press', null, null));
    await expect(page.locator('#profile-preferences-form [data-tier="accessory"] input[value="moderate"]')).toBeChecked();
    expect(await readSuccess(await request.get('/get_workout_logs'))).toEqual([]);
    expect((await dashboard(request)).learned).toEqual([]);
    expect(await readSuccess(await request.get('/api/user_profile/estimate', {
      params: { exercise: 'Leg Press' },
    }))).toMatchObject({ source: 'profile', reason: 'profile_cross', weight: 38, min_rep: 6, max_rep: 8 });
  } finally {
    await post(request, LIFTS, blanks);
    await post(request, PREFERENCES, { accessory: 'moderate' });
  }
});
