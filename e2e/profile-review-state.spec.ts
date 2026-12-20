import type { APIRequestContext, Page, Route } from '@playwright/test';
import { test, expect } from './console-guard';
import {
  type Dashboard, type Lift, type Promotion, type Transfer,
  BENCH, BENCH_KEY, CALIBRATION, DASHBOARD, LIFTS, PROMOTE, RESET, SQUAT_KEY,
  clearScoredFixture, confirmFrom, dashboard, expectLift, expectedHttpError, expectedNetworkFailure,
  liftField, liftForm, liftStatus, observeWrites, openProfile, post, promote,
  readSavedLift, readSuccess, reloadProfile, reply, review, savedLift, seedLearnedBench, signal,
} from './profile-state-fixture';
import { ROUTES, SELECTORS } from './fixtures';

const PREFERENCES = '/api/user_profile/preferences';
const REMOVE = `${CALIBRATION}/unignore_transfer`;
const CLEAR = `${CALIBRATION}/clear_ignored_transfers`;
const LEARNED_EMPTY = 'No learned calibrations yet — log scored sets to build them.';
const IGNORED_EMPTY = 'No ignored related transfers.';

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
const remove = (page: Page, { source_exercise_name, target_exercise_name }: Transfer) =>
  review(page).locator(
    `[data-unignore-source="${source_exercise_name}"][data-unignore-target="${target_exercise_name}"]`,
  );
const dashboardRetry = (page: Page) => review(page).getByRole('button', { name: /Retry/i });

async function fail(route: Route, method: 'GET' | 'POST', message: string) {
  expect(route.request().method()).toBe(method);
  await route.fulfill({
    status: 503,
    json: { ok: false, status: 'error', message, error: { code: 'INTERNAL_ERROR', message } },
  });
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

test.describe('Profile review state', () => {
  test.beforeEach(async ({ request }) => {
    await cleanReview(request);
  });
  test.afterEach(async ({ request }) => {
    await clearScoredFixture(request);
    await cleanReview(request);
  });

  test('review and settings remain connected while learning is off', async ({ page, request }) => {
    await seedLearnedBench(request);
    await post(request, '/api/user_profile/calibration_settings', { mode: 'off' });
    await page.goto(ROUTES.CONFIGURATION);
    await expect(page.locator('[name="calibration_mode"][value="off"]')).toBeChecked();
    await page.getByRole('link', { name: 'Review learned lifts' }).press('Enter');
    await expect(page).toHaveURL(/\/user_profile#.+/);
    await expect(page.locator('[aria-controls="profile-calibration-content"]')).toHaveAttribute('aria-expanded', 'true');
    await expect(promote(page)).toBeVisible();
    await expect(page.locator('[data-section="learned calibration"]')).toHaveCount(1);
    await expect.poll(() => page.locator('[data-section="learned calibration"]').evaluate(el =>
      el.contains(document.activeElement))).toBe(true);
    await page.getByRole('link', { name: 'Calibration settings' }).press('Enter');
    await expect(page).toHaveURL(/\/configuration#.+/);
    await expect.poll(() => page.locator('.profile-calibration').evaluate(el =>
      el.contains(document.activeElement))).toBe(true);
    await expect(page.locator('[name="calibration_mode"][value="off"]')).toBeChecked();
    expect((await dashboard(request)).learned).toHaveLength(1);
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
    test.use({ consoleAllowlist: { expected: expectedHttpError('GET', 503, DASHBOARD) } });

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

    test('matches SQLite case-insensitive pairs when their confirmed removal refresh fails', async ({ page, request }) => {
      await seedLearnedBench(request);
      const chosen = exercisePair('Barbell BÉnch Press', 'Machine ChÉst Press');
      const asciiVariant = exercisePair('barbell bÉnch press', 'MACHINE CHÉST PRESS');
      const sameSource = exercisePair(chosen.source_exercise_name, 'Incline Dumbbell Bench Press');
      const sameTarget = exercisePair('Dumbbell Bench Press', chosen.target_exercise_name);
      const differentUnicodeSource = exercisePair('Barbell Bénch Press', chosen.target_exercise_name);
      const differentUnicodeTarget = exercisePair(chosen.source_exercise_name, 'Machine Chést Press');
      const survivors = [differentUnicodeTarget, differentUnicodeSource, sameTarget, sameSource];
      await seedPairs(request, [sameSource, asciiVariant, chosen, sameTarget, differentUnicodeSource, differentUnicodeTarget]);
      await openProfile(page);
      await expect(remove(page, chosen)).toHaveAccessibleName(/Remove.*Barbell BÉnch Press.*Machine ChÉst Press/i);
      await expect(remove(page, asciiVariant)).toBeVisible();
      const writes = observeWrites(page, [REMOVE, RESET, CLEAR, PROMOTE]);

      let failRefresh = true;
      await page.route(`**${DASHBOARD}`, async route => {
        expect(route.request().method()).toBe('GET');
        if (failRefresh) await fail(route, 'GET', 'Failed to load calibration dashboard');
        else await route.fallback();
      });

      const removed = reply(page, REMOVE, 'POST');
      await remove(page, chosen).press('Enter');
      expect(await readSuccess(await removed)).toEqual(pairPayload(chosen));
      expect((await dashboard(request)).ignored_transfers).toEqual(survivors.map(pair => expect.objectContaining(pair)));
      await expect(remove(page, chosen)).toBeHidden();
      await expect.soft(remove(page, asciiVariant)).toBeHidden({ timeout: 1500 });
      for (const pair of survivors) await expect(remove(page, pair)).toBeVisible();
      await expect(promote(page)).toBeVisible();
      await expect(review(page).getByText(/last (?:successfully )?loaded|last successful|previously loaded/i)).toBeVisible();
      await expect(dashboardRetry(page)).toBeVisible();
      await expect.soft(remove(page, sameSource)).toBeFocused({ timeout: 1500 });

      failRefresh = false;
      const retried = reply(page, DASHBOARD, 'GET');
      await dashboardRetry(page).click();
      expect((await readSuccess<Dashboard>(await retried)).ignored_transfers)
        .toEqual(survivors.map(pair => expect.objectContaining(pair)));
      await expect(dashboardRetry(page)).toBeHidden();
      expect(writes).toEqual([{ path: REMOVE, data: pairPayload(chosen) }]);
    });
  });

  test('focuses a newly eligible neighboring action when a refresh replaces the focused action', async ({ page, request }) => {
    await seedLearnedBench(request);
    await seedPairs(request, [firstPair]);
    await openProfile(page);
    const nextName = 'Barbell Back Squat';
    const next = review(page).getByRole('button', { name: `Promote to reference lift for ${nextName}`, exact: true });
    await expect(next).toHaveCount(0);
    const reading = signal();
    const finish = signal();
    await page.route(`**${DASHBOARD}`, async route => {
      const snapshot = await readSuccess<Dashboard>(await route.fetch());
      const [bench] = snapshot.learned;
      expect(bench).toMatchObject({ exercise_name: BENCH, promotable: true });
      reading.release();
      await finish.reached;
      await route.fulfill({ json: { ok: true, status: 'success', data: {
        ...snapshot,
        learned: [
          { ...bench, promotable: false },
          { ...bench, exercise_name: nextName, lift_label: nextName, lift_key: SQUAT_KEY },
        ],
      } } });
    }, { times: 1 });

    try {
      await remove(page, firstPair).press('Enter');
      await reading.reached;
      await promote(page).focus();
      await expect(promote(page)).toBeFocused();
      finish.release();
      await expect(review(page).getByRole('button', { name: `Promote to reference lift for ${BENCH}`, exact: true }))
        .toBeDisabled();
      await expect(next).toBeFocused({ timeout: 1500 });
    } finally {
      finish.release();
    }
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
    test.use({ consoleAllowlist: { expected: expectedHttpError('POST', 503, REMOVE) } });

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

  for (const case_ of [
    { name: 'Reset', endpoint: RESET, html: true, message: /could not reset learned calibration/i },
    { name: 'Clear', endpoint: CLEAR, data: [], message: /could not clear the ignored transfers/i },
    { name: 'Remove HTML', endpoint: REMOVE, html: true, message: /could not remove the ignored transfer/i },
    { name: 'Remove empty success', endpoint: REMOVE, data: {}, message: /could not remove the ignored transfer/i },
    { name: 'Remove wrong pair', endpoint: REMOVE, data: pairPayload(secondPair), message: /could not remove the ignored transfer/i },
  ]) {
    test(`keeps review rows and allows retry after malformed ${case_.name} response`, async ({ page, request }) => {
      await seedLearnedBench(request);
      await seedPairs(request, [firstPair, secondPair]);
      await openProfile(page);
      const action = case_.endpoint === REMOVE ? remove(page, firstPair) : review(page).getByRole('button', {
        name: case_.endpoint === RESET ? /reset all learned calibration/i : /clear all ignored transfers/i,
      });
      const accept = () => case_.endpoint === REMOVE ? action.press('Enter') : confirmFrom(page, action, true);
      const releaseRefresh = signal();
      const holdRefresh = async (route: Route) => {
        await releaseRefresh.reached;
        await route.fallback();
      };
      await page.route(`**${DASHBOARD}`, holdRefresh);
      await page.route(`**${case_.endpoint}`, route => case_.html
        ? route.fulfill({ status: 200, contentType: 'text/html', body: '<p>Legacy response</p>' })
        : route.fulfill({ status: 200, json: { ok: true, status: 'success', data: case_.data } }), { times: 1 });
      try {
        const malformed = reply(page, case_.endpoint, 'POST');
        await accept();
        expect((await malformed).status()).toBe(200);
        await expect.soft(page.locator(SELECTORS.TOAST_BODY)).toContainText(case_.message, { timeout: 1500 });
        await expect.soft(promote(page)).toBeVisible({ timeout: 750 });
        for (const pair of [firstPair, secondPair]) {
          await expect.soft(remove(page, pair)).toBeVisible({ timeout: 750 });
        }
        await expect.soft(action).toBeFocused({ timeout: 750 });
        const saved = await dashboard(request);
        expect(saved.learned).toHaveLength(1);
        expect(saved.ignored_transfers).toHaveLength(2);
        expect(test.info().errors).toHaveLength(0);
      } finally {
        releaseRefresh.release();
        await page.unroute(`**${DASHBOARD}`, holdRefresh);
      }

      const confirmed = reply(page, case_.endpoint, 'POST');
      await accept();
      expect(await readSuccess(await confirmed)).toEqual(case_.endpoint === REMOVE ? pairPayload(firstPair) : {});
      await expect(action).toBeHidden();
      const saved = await dashboard(request);
      expect(saved.learned).toHaveLength(case_.endpoint === RESET ? 0 : 1);
      expect(saved.ignored_transfers).toHaveLength(case_.endpoint === REMOVE ? 1 : case_.endpoint === CLEAR ? 0 : 2);
    });
  }

  test('accepts the echoed pair when the ignored transfer was already removed elsewhere', async ({ page, request }) => {
    await seedPairs(request, [firstPair, secondPair]);
    await openProfile(page);
    await post(request, REMOVE, pairPayload(firstPair));
    await expect(remove(page, firstPair)).toBeVisible();
    const acknowledged = reply(page, REMOVE, 'POST');
    await remove(page, firstPair).press('Enter');
    expect(await readSuccess(await acknowledged)).toEqual(pairPayload(firstPair));
    await expect(remove(page, firstPair)).toBeHidden();
    await expect(remove(page, secondPair)).toBeVisible();
    await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(/related calibration restored/i);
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

  test('keeps an incomplete keyboard weight edit during a first promotion', async ({ page }) => {
    await openProfile(page);
    const committed = signal();
    const finish = signal();
    const writes = observeWrites(page, [PROMOTE, LIFTS]);
    await page.route(`**${PROMOTE}`, async route => {
      const response = await route.fetch();
      expect(await readSuccess(response)).toMatchObject(savedLift(BENCH_KEY, 112.5, 8));
      committed.release();
      await finish.reached;
      await route.fulfill({ response });
    });

    const weight = liftField(page, BENCH_KEY, 'weight');
    const reps = liftField(page, BENCH_KEY, 'reps');
    try {
      await confirmFrom(page, promote(page), true);
      await committed.reached;
      await expect(weight).toHaveValue('');
      await weight.press('Period');
      const badInput = () => weight.evaluate((field: HTMLInputElement) => field.validity.badInput);
      expect(await badInput()).toBe(true);
      await expect(weight).toHaveValue('');
      finish.release();
      await expect(reps).toHaveValue('8');
      expect.soft(await badInput()).toBe(true);
      await expect(weight).toBeFocused();
      const saved = reply(page, LIFTS, 'POST');
      await page.keyboard.press('5');
      expect(await readSuccess(await saved)).toContainEqual(savedLift(BENCH_KEY, 0.5, 8));
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
      expect(await readSavedLift(page, BENCH_KEY)).toEqual(savedLift(BENCH_KEY, 0.5, 8));
      expect(writes.map(write => write.path)).toEqual([PROMOTE, LIFTS]);
    } finally {
      finish.release();
    }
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
    test.use({ consoleAllowlist: { expected: expectedNetworkFailure('POST', LIFTS) } });

    test('can promote a lift omitted from the uncertain earlier payload', async ({ page, request }) => {
      await seedLearnedBench(request, 101);
      await post(request, PROMOTE, { exercise: BENCH, overwrite: false });
      await seedLearnedBench(request);
      await openProfile(page);
      const writes = observeWrites(page, [LIFTS, PROMOTE]);
      await page.route(`**${LIFTS}`, async route => {
        await readSuccess(await route.fetch());
        await route.abort();
      }, { times: 1 });
      await liftField(page, SQUAT_KEY, 'weight').fill('104');
      const check = liftForm(page).getByRole('button', { name: /check saved lift/i });
      await expect(check).toBeVisible({ timeout: 3500 });
      expect(writes[0].data).not.toEqual(expect.arrayContaining([expect.objectContaining({ lift_key: BENCH_KEY })]));
      const promoted = reply(page, PROMOTE, 'POST');
      expect(await confirmFrom(page, promote(page), true)).toMatch(/112\.5 kg\s*[×x]\s*101/);
      expect(await readSuccess(await promoted)).toMatchObject(savedLift(BENCH_KEY, 112.5, 8));
      await expectLift(page, savedLift(BENCH_KEY, 112.5, 8));
      await expect(check).toBeVisible();
      expect(writes.map(write => write.path)).toEqual([LIFTS, PROMOTE]);
      const independentSave = reply(page, LIFTS, 'POST');
      await liftField(page, BENCH_KEY, 'weight').fill('115');
      expect(await readSuccess(await independentSave)).toEqual([savedLift(BENCH_KEY, 115, 8)]);
      await expect(check).toBeVisible();
      expect(writes.map(write => write.path)).toEqual([LIFTS, PROMOTE, LIFTS]);
      expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, 104, null));
    });
  });

  test.describe(() => {
    test.use({ consoleAllowlist: { expected: [
      ...expectedHttpError('POST', 400, LIFTS),
      ...expectedHttpError('POST', 400, PROMOTE),
    ] } });

    for (const outcome of ['unsaved Squat', 'unsaved valid Bench'] as const) {
      test(`reconciles lift form status after real validation failure with ${outcome}`, async ({ page, request }) => {
        const bench = savedLift(BENCH_KEY, 90, 5);
        const squat = savedLift(SQUAT_KEY, 100, 5);
        // A rejected payload saves none of its rows (#957), so a valid Bench edit stays a draft.
        const validBench = outcome === 'unsaved valid Bench';
        await post(request, LIFTS, [bench, squat]);
        await openProfile(page);
        const writes = observeWrites(page, [LIFTS, PROMOTE]);
        const rejected = reply(page, LIFTS, 'POST');
        await liftField(page, SQUAT_KEY, 'reps').fill('101');
        const field = liftField(page, BENCH_KEY, validBench ? 'weight' : 'reps');
        await field.fill(validBench ? '95' : '101');
        await field.blur();
        const response = await rejected;
        expect(response.status()).toBe(400);
        expect(await response.json()).toMatchObject({ ok: false, status: 'error', error: { code: 'VALIDATION_ERROR' } });
        const retry = liftForm(page).getByRole('button', { name: 'Retry', exact: true });
        await expect(retry).toBeVisible();
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(bench);
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(squat);

        const acknowledged = reply(page, PROMOTE, 'POST');
        const prompt = await confirmFrom(page, promote(page), true);
        expect(prompt).toMatch(/Current: 90 kg × 5/);
        if (validBench) expect(prompt).toMatch(/Unsaved: 95 kg\s*[×x]\s*5/);
        const promoted = savedLift(BENCH_KEY, 112.5, 8);
        expect(await readSuccess(await acknowledged)).toMatchObject(promoted);
        await expectLift(page, promoted);
        await expectLift(page, savedLift(SQUAT_KEY, 100, 101));
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(promoted);
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(squat);
        await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'error');
        await expect(retry).toBeEnabled();
        expect(writes.map(write => write.path)).toEqual([LIFTS, PROMOTE]);
      });
    }

    test('native cancellation and a rejected promotion preserve a draft that can be saved and promoted again', async ({ page, request }) => {
      await post(request, LIFTS, [savedLift(BENCH_KEY, 90, 5)]);
      await openProfile(page);
      await page.route(`**${LIFTS}`, async (route) => {
        // A real terminal validation response lets us retry an otherwise valid draft unchanged.
        const postData = [{ lift_key: 'unrecognized_test_lift' }, ...route.request().postDataJSON()];
        const response = await route.fetch({ postData });
        await route.fulfill({ response });
      }, { times: 1 });
      const writes = observeWrites(page, [PROMOTE]);
      await liftField(page, BENCH_KEY, 'weight').fill('96');
      await liftField(page, BENCH_KEY, 'weight').blur();
      const failedSave = reply(page, LIFTS, 'POST');
      await liftForm(page).evaluate((form: HTMLFormElement) => form.requestSubmit());
      const validation = await failedSave;
      expect(validation.status()).toBe(400);
      expect(await validation.json()).toMatchObject({ ok: false, error: { code: 'VALIDATION_ERROR' } });
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'error');

      expect(await confirmFrom(page, promote(page), false)).toMatch(/90 kg\s*[×x]\s*5/);
      await expect(promote(page)).toBeFocused();
      await expectLift(page, savedLift(BENCH_KEY, 96, 5));
      expect(writes).toEqual([]);
      expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 90, reps: 5 });

      const reject = async (route: Route) => {
        await post(request, RESET);
        const response = await route.fetch();
        expect(response.status()).toBe(400);
        expect(await response.json()).toMatchObject({ ok: false, error: { code: 'NOT_PROMOTABLE' } });
        await seedLearnedBench(request);
        await route.fulfill({ response });
      };
      await page.route(`**${PROMOTE}`, reject);
      const rejected = reply(page, PROMOTE, 'POST');
      await confirmFrom(page, promote(page), true);
      expect((await rejected).status()).toBe(400);
      await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(/could not promote.*can.t be promoted/i);
      await expectLift(page, savedLift(BENCH_KEY, 96, 5));
      expect((await dashboard(request)).learned[0].existing_reference).toEqual({ weight_kg: 90, reps: 5 });
      await page.unroute(`**${PROMOTE}`, reject);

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
