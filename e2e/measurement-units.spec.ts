import type { APIRequestContext, Page } from '@playwright/test';
import { test as base, expect } from './console-guard';
import { API_ENDPOINTS, ROUTES, SELECTORS, waitForBodyCompositionReady, waitForWorkoutPlanReady } from './fixtures';
import { SNAPSHOT, bodyRows, deleteBodySnapshots, requireIsolatedFixtureServer, saveProfile } from './body-composition-fixture';
import {
  BENCH_KEY, DASHBOARD, LIFTS, PROMOTE, clearScoredFixture, confirmFrom, expectedHttpError, expectedNetworkFailure, liftField, observeWrites,
  openProfile, post, promote, readSuccess, reply, savedLift, seedLearnedBench, signal,
} from './profile-state-fixture';
import { BENCH, SQUAT, ROUTINE_A, addPlanRow, loadPlan, planData, planRow } from './workout-plan-fixture';
import { SAVE_GOAL, SUGGESTIONS, goalRow, removeGoals, selectExercise, suggestionCards } from './progression-fixture';
import cases from './fixtures/measurement-units.json';

const UNITS = '/api/user_profile/measurement_system';
const PROFILE = '/api/user_profile';
const KG = 0.45359237;
type System = 'metric' | 'imperial';
const choice = (page: Page) => page.getByRole('combobox', { name: 'Measurement system' });
const feet = (page: Page) => page.locator('#profile-demographics-form').getByLabel(/\b(ft|feet)\b/i);
const inches = (page: Page) => page.locator('#profile-demographics-form').getByLabel(/\binches\b|\(in\)|\bin$/i);

async function choose(page: Page, system: System) {
  const saved = reply(page, UNITS, 'POST');
  await choice(page).selectOption(system);
  expect(await readSuccess(await saved)).toEqual({ measurement_system: system });
  await expect(choice(page)).toBeEnabled();
  await expect(choice(page)).toHaveValue(system);
}

async function configurationTab(page: Page) {
  const settings = await page.context().newPage();
  await settings.goto(ROUTES.CONFIGURATION);
  await expect(choice(settings)).toHaveCount(1);
  return settings;
}

async function switchFromOtherTab(page: Page, settings: Page, system: System) {
  await choose(settings, system);
  await page.bringToFront();
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.locator('html')).toHaveAttribute('data-measurement-system', system);
}

async function logs(request: APIRequestContext) {
  return readSuccess<{ id: number; planned_weight: number; scored_weight: number | null }[]>(
    await request.get('/get_workout_logs'),
  );
}

const test = base.extend<{ restoreSystem: void }>({
  restoreSystem: [async ({ request }, use) => {
    const original = await readSuccess<{ measurement_system: System }>(await request.get(UNITS));
    try {
      await post(request, UNITS, { measurement_system: 'metric' });
      await use();
    } finally {
      await post(request, UNITS, original);
    }
  }, { auto: true }],
});

test.beforeAll(({}, { config }) => requireIsolatedFixtureServer(config));

test.describe('Preference recovery', () => {
  test.use({ consoleAllowlist: { expected: expectedHttpError('POST', 400, UNITS) } });
  test('a pending change keeps confirmed units and a failed save can be retried', async ({ page, request }) => {
    await saveProfile(request, { weight_kg: 45.359237 });
    const profile = await page.context().newPage();
    await openProfile(profile);
    await expect(choice(profile)).toHaveCount(0);
    await page.goto(ROUTES.CONFIGURATION);
    const select = choice(page);
    await expect(select).toHaveCount(1);
    await expect(select).toHaveValue('metric');
    expect((await select.locator('option').allTextContents()).map(s => s.trim()).sort()).toEqual(['Imperial', 'Metric']);
    const held = signal();
    const writes = observeWrites(page, [UNITS]);
    await page.route('**' + UNITS, async route => {
      if (route.request().method() !== 'POST') return route.fallback();
      await held.reached;
      const message = 'Measurement save rejected';
      await route.fulfill({ status: 400, json: { ok: false, status: 'error', message,
        error: { code: 'VALIDATION_ERROR', message } } });
    }, { times: 1 });
    const weight = profile.locator('#profile-weight');
    try {
      await select.selectOption('imperial');
      await expect(select).toBeDisabled();
      await expect.poll(() => writes.length).toBe(1);
      await expect(weight).toHaveAccessibleName(/kg/i);
    } finally {
      held.release();
    }
    await expect(select).toBeEnabled();
    await expect(select).toHaveValue('metric');
    await expect(page.locator('[role="alert"]:visible, [aria-live]:visible')
      .filter({ hasText: /rejected|failed|could not|unable/i }).first()).toBeVisible();
    await switchFromOtherTab(profile, page, 'imperial');
    await expect(weight).toHaveValue('100');
    await expect(weight).toHaveAccessibleName(/lb/i);
    await page.reload();
    await expect(select).toHaveValue('imperial');
    expect(writes).toHaveLength(2);
  });
});

test.describe('Unconfirmed measurement saves', () => {
  test.use({ consoleAllowlist: { expected: [
    ...expectedNetworkFailure('POST', UNITS), ...expectedHttpError('GET', 503, UNITS),
  ] } });
  for (const outcome of ['never arrived', 'lost reply', 'malformed reply'] as const) {
    test(outcome + ' requires a check, acknowledgement and explicit new edit', async ({ page }) => {
      await page.goto(ROUTES.CONFIGURATION);
      const writes = observeWrites(page, [UNITS]);
      await page.route('**' + UNITS, async route => {
        if (route.request().method() !== 'POST') return route.fallback();
        if (outcome !== 'never arrived') {
          const committed = await route.fetch();
          expect(await readSuccess(committed)).toEqual({ measurement_system: 'imperial' });
        }
        if (outcome === 'malformed reply') {
          return route.fulfill({ json: { ok: true, status: 'success', data: { measurement_system: 'metric' } } });
        }
        return route.abort('failed');
      }, { times: 1 });
      await choice(page).selectOption('imperial');
      const main = page.getByRole('main');
      await expect(main).toContainText(/Save unconfirmed/i);
      await expect(choice(page)).toBeDisabled();
      await expect(page.getByRole('combobox', { name: 'First day of the week' })).toBeEnabled();
      await page.route('**' + UNITS, route => route.fulfill({ status: 503, json: {
        ok: false, status: 'error', message: 'Unavailable', error: { code: 'INTERNAL_ERROR', message: 'Unavailable' },
      } }), { times: 1 });
      await page.getByRole('button', { name: /Check saved value/i }).press('Enter');
      const again = page.getByRole('button', { name: /Check again/i });
      await expect(again).toBeVisible();
      await expect(main).toContainText(/Save unconfirmed/i);
      const resume = page.getByRole('button', { name: /Resume editing/i });
      await expect(resume).toBeHidden();
      const checked = reply(page, UNITS, 'GET');
      await again.click();
      await readSuccess(await checked);
      await expect(main).toContainText(/Currently stored/i);
      await expect(choice(page)).toHaveValue(outcome === 'never arrived' ? 'metric' : 'imperial');
      await expect(choice(page)).toBeDisabled();
      await resume.click();
      await expect(choice(page)).toBeEnabled();
      await expect(main).toContainText(/earlier save may still finish/i);
      expect(writes).toEqual([{ path: UNITS, data: { measurement_system: 'imperial' } }]);
      await choose(page, outcome === 'never arrived' ? 'imperial' : 'metric');
      expect(writes).toHaveLength(2);
    });
  }
});

test('storage and history failures leave an in-page recovery path and a visible warning', async ({ page }) => {
  await page.goto(ROUTES.CONFIGURATION);
  await page.evaluate(() => {
    Object.defineProperty(window, 'sessionStorage', { get() { throw new DOMException('Blocked', 'SecurityError'); } });
    history.replaceState = () => { throw new DOMException('Blocked', 'SecurityError'); };
  });
  const writes = observeWrites(page, [UNITS]);
  await page.route('**' + UNITS, route => route.fulfill({
    json: { ok: true, status: 'success', data: {} },
  }), { times: 1 });
  await choice(page).selectOption('imperial');
  const main = page.getByRole('main');
  await expect(main).toContainText(/Save unconfirmed/i);
  await expect(main).toContainText(/leav|warning.*lost|lose.*warning/i);
  await page.getByRole('button', { name: /Check saved value/i }).click();
  await expect(main).toContainText(/Currently stored/i);
  await page.getByRole('button', { name: /Resume editing/i }).click();
  await expect(choice(page)).toBeEnabled();
  expect(writes).toHaveLength(1);
});

test.describe('Restored pages', () => {
  test.use({ consoleAllowlist: { expected: expectedHttpError('GET', 400, UNITS) } });
  test('failed refresh retains an editable metric draft until a successful recheck', async ({ page, request }) => {
    await loadPlan(page);
    const weight = page.locator('#weight');
    await weight.fill('45.359237');
    await post(request, UNITS, { measurement_system: 'imperial' });
    await page.route('**' + UNITS, route => route.fulfill({ status: 400, json: {
      status: 'error', ok: false, error: { code: 'VALIDATION_ERROR', message: 'Refresh failed' },
    } }), { times: 1 });
    const refresh = async () => {
      const response = reply(page, UNITS, 'GET');
      await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
      return response;
    };
    expect((await refresh()).status()).toBe(400);
    await expect(weight).toHaveValue('45.359237');
    await expect(weight).toHaveAccessibleName(/kg|kilogram/i);
    await expect(weight).toBeEditable();
    await readSuccess(await refresh());
    await expect(weight).toHaveValue('100');
  });
});

test('staying on Profile protects a partial metric weight when another tab switches units', async ({ page, request }) => {
  await saveProfile(request, { weight_kg: 75 });
  const settings = await configurationTab(page);
  await openProfile(page);
  const weight = page.locator('#profile-weight');
  const writes = observeWrites(page, [PROFILE]);
  await weight.fill('');
  await weight.pressSequentially('1e');
  await expect.poll(() => weight.evaluate((el: HTMLInputElement) => el.validity.badInput)).toBe(true);
  const confirm = page.waitForEvent('dialog');
  const leaving = page.locator(SELECTORS.NAV_CONFIGURATION).click();
  const dialog = await confirm;
  expect(dialog.type()).toBe('confirm');
  await dialog.dismiss();
  await leaving;
  await expect(page).toHaveURL(ROUTES.USER_PROFILE);
  await switchFromOtherTab(page, settings, 'imperial');
  await expect(weight).toHaveAccessibleName(/kg/i);
  await expect.poll(() => weight.evaluate((el: HTMLInputElement) => el.validity.badInput)).toBe(true);
  expect(writes).toEqual([]);
  const saved = reply(page, PROFILE, 'POST');
  await weight.press('End');
  await weight.pressSequentially('2');
  await weight.blur();
  expect(await readSuccess(await saved)).toMatchObject({ weight_kg: 100 });
});

test('rounded carry and untouched quantities survive switching and unrelated saves', async ({ page, request }) => {
  const height = cases.heights[2];
  const weight = cases.weights[4];
  await saveProfile(request, { weight_kg: weight.kg!, height_cm: height.cm });
  await openProfile(page);
  const settings = await configurationTab(page);
  for (const system of ['imperial', 'metric', 'imperial'] as const) await switchFromOtherTab(page, settings, system);
  await expect(feet(page)).toHaveValue(String(height.feet));
  await expect(inches(page)).toHaveValue(String(height.inches));
  await expect(page.locator('#profile-weight')).toHaveValue(weight.display);
  const saved = reply(page, PROFILE, 'POST');
  await page.locator('#profile-age').fill('33');
  expect(await readSuccess(await saved)).toMatchObject({ age: 33, weight_kg: weight.kg, height_cm: height.cm });
  await page.reload();
  await expect(page.locator('#profile-weight')).toHaveValue(weight.display);
  await expect(feet(page)).toHaveValue('6');
  await expect(inches(page)).toHaveValue('0');
});

test('rounded physical limits allow unrelated edits and reject out-of-range input', async ({ page, request }) => {
  await saveProfile(request, { height_cm: 100, weight_kg: 300 });
  await openProfile(page);
  await switchFromOtherTab(page, await configurationTab(page), 'imperial');
  const weight = page.locator('#profile-weight');
  await expect(weight).toHaveValue('661.39');
  await expect(weight).toHaveJSProperty('willValidate', true);
  expect(await weight.evaluate((input: HTMLInputElement) => input.checkValidity())).toBe(true);
  await expect(feet(page)).toHaveValue('3');
  await expect(inches(page)).toHaveValue('3.37');
  const saved = reply(page, PROFILE, 'POST');
  await page.locator('#profile-age').fill('34');
  expect(await readSuccess(await saved)).toMatchObject({ age: 34, height_cm: 100, weight_kg: 300 });
  await weight.fill('662');
  expect(await weight.evaluate((input: HTMLInputElement) => input.validity.rangeOverflow)).toBe(true);
});

test('entered feet, inches, weight and per-hand values post canonical numbers and preserve blank versus zero',
  async ({ page, request }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await saveProfile(request);
    await post(request, LIFTS, [savedLift('dumbbell_bench_press', null, null), savedLift('bodyweight_pullups', null, null)]);
    await openProfile(page);
    await switchFromOtherTab(page, await configurationTab(page), 'imperial');
    const weight = page.locator('#profile-weight');
    await feet(page).fill('5');
    await inches(page).fill('12');
    await expect.poll(() => inches(page).evaluate((el: HTMLInputElement) => el.checkValidity())).toBe(false);
    await inches(page).fill('10');
    const profile = page.waitForResponse(r => new URL(r.url()).pathname === PROFILE &&
      r.request().method() === 'POST' && Math.abs(Number(r.request().postDataJSON().weight_kg) - 45.359237) < 1e-6);
    await weight.fill('100');
    expect(await readSuccess(await profile)).toMatchObject({ weight_kg: expect.closeTo(45.359237, 10), height_cm: 177.8 });
    for (const [key, value] of [['dumbbell_bench_press', 101.4], ['bodyweight_pullups', 0]] as const) {
      const input = liftField(page, key, 'weight');
      await expect(input).toHaveValue('');
      const response = reply(page, LIFTS, 'POST');
      await input.fill(String(value));
      await input.blur();
      const saved = await response;
      expect(saved.ok()).toBe(true);
      expect(saved.request().postDataJSON()).toContainEqual(expect.objectContaining({
        lift_key: key, weight_kg: expect.closeTo(value * KG, 10),
      }));
    }
    await page.reload();
    await expect(liftField(page, 'dumbbell_bench_press', 'weight')).toHaveValue('101.4');
    await expect(liftField(page, 'bodyweight_pullups', 'weight')).toHaveValue('0');
    await expect(inches(page)).toHaveValue('10');
  });

test('a second tab refreshes a legacy metric draft, then preserves a new pound edit across restores',
  async ({ page }) => {
    await loadPlan(page);
    await page.evaluate(() => sessionStorage.setItem('hypertrophy_workout_controls_v1', JSON.stringify({
      generation: document.querySelector<HTMLMetaElement>('meta[name="ht-generation"]')!.content,
      weight: '45.359237', sets: '4', rir: '2', rpe: '8', min_rep: '6', max_rep_range: '9',
    })));
    const settings = await configurationTab(page);
    await choose(settings, 'imperial');
    await loadPlan(page, true);
    const weight = page.locator('#weight');
    await expect(weight).toHaveValue('100');
    await expect(page.locator('#sets')).toHaveValue('4');
    await weight.fill('101.4');
    await weight.blur();
    await choose(settings, 'metric');
    const checked = reply(page, UNITS, 'GET');
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
    await readSuccess(await checked);
    await expect(weight).toHaveAccessibleName(/kg|kilogram/i);
    await expect.poll(async () => Number(await weight.inputValue())).toBeCloseTo(45.994266318, 2);
    await choose(settings, 'imperial');
    await page.bringToFront();
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await expect(weight).toHaveValue('101.4');
    await loadPlan(page, true);
    await expect(weight).toHaveValue('101.4');
    await expect(page.locator('#sets')).toHaveValue('4');
  });

test('an older recheck cannot undo a confirmed preference or reinterpret a newer entry', async ({ page, request }) => {
  await saveProfile(request, { weight_kg: 45.359237 });
  await openProfile(page);
  const held = signal();
  const began = signal();
  await page.route('**' + UNITS, async route => {
    if (route.request().method() !== 'GET') return route.fallback();
    const response = await route.fetch();
    began.release();
    await held.reached;
    await route.fulfill({ response });
  }, { times: 1 });
  const old = reply(page, UNITS, 'GET');
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
  try {
    await began.reached;
    await post(request, UNITS, { measurement_system: 'imperial' });
    const newer = reply(page, UNITS, 'GET');
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await readSuccess(await newer);
    await expect(page.locator('#profile-weight')).toHaveAccessibleName(/lb/i);
  } finally {
    held.release();
  }
  await readSuccess(await old);
  const saved = reply(page, PROFILE, 'POST');
  await page.locator('#profile-weight').fill('101.4');
  expect(await readSuccess(await saved)).toMatchObject({ weight_kg: expect.closeTo(45.994266318, 10) });
  await expect(page.locator('#profile-weight')).toHaveAccessibleName(/lb/i);
});

test('body composition converts tape entry, mass and history without changing the percentage',
  async ({ page, request }) => {
    await saveProfile(request, { gender: 'F', height_cm: 177.8, weight_kg: 72 });
    await post(request, UNITS, { measurement_system: 'imperial' });
    await page.goto(ROUTES.BODY_COMPOSITION);
    await waitForBodyCompositionReady(page);
    for (const [field, value] of [['neck', 14.5], ['waist', cases.waist.inches], ['hip', 38]] as const) {
      const input = page.locator('#bc-' + field);
      await expect(input).toHaveAccessibleName(/\b(in|inches)\b/i);
      await input.fill(String(value));
    }
    const estimate = page.locator('[data-bc-bfp]');
    await expect(estimate).toContainText('%');
    const percentage = Number.parseFloat(await estimate.innerText());
    await expect(page.locator('[data-bc-fat-mass]')).toContainText('lb');
    const response = reply(page, SNAPSHOT, 'POST');
    await page.locator('#bc-save').click();
    const snapshot = await readSuccess<{ id: number; bfp_navy: number }>(await response);
    try {
      expect(snapshot).toMatchObject({ neck_cm: expect.closeTo(36.83, 10), waist_cm: cases.waist.cm,
        hip_cm: expect.closeTo(96.52, 10) });
      expect(percentage).toBeCloseTo(snapshot.bfp_navy, 1);
      await expect(bodyRows(page).first()).toContainText('lb');
      await page.reload();
      await expect(bodyRows(page).first()).toContainText('lb');
      await post(request, UNITS, { measurement_system: 'metric' });
      await page.reload();
      await expect(bodyRows(page).first()).toContainText('kg');
      await expect(bodyRows(page).first()).toContainText(percentage.toFixed(1));
    } finally {
      await deleteBodySnapshots(request, [snapshot.id]);
    }
  });

test('out-of-range and incomplete tape entries cannot create a BMI-only snapshot', async ({ page, request }) => {
  await saveProfile(request, { gender: 'M', height_cm: 177.8, weight_kg: 72 });
  await post(request, UNITS, { measurement_system: 'imperial' });
  await page.goto(ROUTES.BODY_COMPOSITION);
  await waitForBodyCompositionReady(page);
  const writes = observeWrites(page, [SNAPSHOT]);
  const neck = page.locator('#bc-neck');
  const error = page.locator('#bc-form-error');
  const save = page.locator('#bc-save');
  await neck.fill('5');
  await page.locator('#bc-waist').fill('32');
  await save.click();
  await expect(error).toContainText(/neck.*7\.87 in.*98\.43 in/i);
  await expect(neck).toBeFocused();
  await page.locator('#bc-waist').fill('');
  await neck.fill('');
  await neck.pressSequentially('1e');
  await save.click();
  await expect(error).toContainText(/neck.*inches/i);
  await expect(neck).toBeFocused();
  expect(writes).toEqual([]);
  await neck.press('ControlOrMeta+a');
  await neck.press('Backspace');
  await neck.fill('15');
  await save.click();
  await expect(error).toContainText('Provide neck and waist');
  await expect(page.locator('#bc-waist')).toBeFocused();
  expect(writes).toEqual([]);
  await neck.fill('');
  await expect(error).toBeHidden();
  await expect(page.locator('[data-bc-method-label]')).toHaveText('BMI method (fallback)');
  const saved = reply(page, SNAPSHOT, 'POST');
  await save.click();
  const snapshot = await readSuccess<{ id: number; bfp_navy: number | null }>(await saved);
  try {
    expect(snapshot).toMatchObject({ neck_cm: null, waist_cm: null, hip_cm: null, bfp_navy: null });
    expect(snapshot).toHaveProperty('bfp_bmi', expect.any(Number));
    expect(writes).toHaveLength(1);
  } finally {
    await deleteBodySnapshots(request, [snapshot.id]);
  }
});

test.describe('Imperial training workflows', () => {
  test.beforeEach(async ({ request }) => {
    await clearScoredFixture(request);
    await post(request, UNITS, { measurement_system: 'imperial' });
  });
  test.afterEach(async ({ request }) => {
    await clearScoredFixture(request);
  });

  test('collapsed math refreshes and an older estimate cannot replace the latest exercise', async ({ page, request }) => {
    await post(request, LIFTS, [savedLift(BENCH_KEY, 45.359237, 8), savedLift('barbell_back_squat', 100, 8)]);
    const settings = await configurationTab(page);
    await loadPlan(page);
    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');
    const endpoint = '/api/user_profile/estimate';
    const select = page.locator(SELECTORS.EXERCISE_SEARCH);
    const first = reply(page, endpoint, 'GET');
    await select.selectOption(BENCH);
    await readSuccess(await first);
    await waitForWorkoutPlanReady(page);
    const toggle = page.locator('#workout-estimate-trace-toggle');
    const trace = page.locator('#workout-estimate-trace');
    await toggle.click();
    await expect(trace).toContainText(/100\s*lb/i);
    await toggle.click();
    await page.locator('#weight').fill('101.4');
    const refresh = reply(page, endpoint, 'GET');
    await switchFromOtherTab(page, settings, 'metric');
    await readSuccess(await refresh);
    await toggle.click();
    await expect(trace).toContainText(/45\.359\d*\s*kg/i);
    await expect(trace).not.toContainText(/\blb\b/);
    expect(Number(await page.locator('#weight').inputValue())).toBeCloseTo(101.4 * KG, 10);
    const held = signal();
    const began = signal();
    await page.route('**' + endpoint + '?*', async route => {
      const response = await route.fetch();
      began.release();
      await held.reached;
      await route.fulfill({ response });
    }, { times: 1 });
    const delayed = page.waitForRequest(request => new URL(request.url()).searchParams.get('exercise') === SQUAT &&
      new URL(request.url()).pathname === endpoint);
    try {
      await select.selectOption(SQUAT);
      await began.reached;
      await switchFromOtherTab(page, settings, 'imperial');
      const next = page.waitForResponse(response => new URL(response.url()).pathname === endpoint &&
        new URL(response.url()).searchParams.get('exercise') === BENCH);
      await select.selectOption(BENCH);
      const current = await readSuccess<{ weight: number }>(await next);
      await waitForWorkoutPlanReady(page);
      await toggle.click();
      await expect(trace).toContainText(/100\s*lb/i);
      held.release();
      const stale = await (await delayed).response();
      expect(stale).not.toBeNull();
      await readSuccess(stale!);
      await waitForWorkoutPlanReady(page);
      await expect(trace).toBeVisible();
      await expect(trace).not.toContainText(/\bkg\b/);
      expect(Number(await page.locator('#weight').inputValue())).toBeCloseTo(current.weight / KG, 2);
    } finally {
      held.release();
    }
  });

  test('a manual load stays off the suggestion grid through Controls, Plan and Log', async ({ page, request }) => {
    await post(request, LIFTS, [savedLift(BENCH_KEY, 45.359237, 8)]);
    await loadPlan(page);
    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');
    const estimate = reply(page, '/api/user_profile/estimate', 'GET');
    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(BENCH);
    await readSuccess(await estimate);
    await waitForWorkoutPlanReady(page);
    await page.locator('#workout-estimate-trace-toggle').click();
    const trace = page.locator('#workout-estimate-trace');
    await expect(trace).toContainText(/100\s*lb/i);
    await expect(trace).not.toContainText(/\bkg\b/i);
    await expect(trace).toContainText('2.5 lb increments');
    const workingWeight = trace.locator('li').filter({ hasText: 'Working weight' });
    await expect(workingWeight.locator('.workout-estimate-trace-step-value'))
      .toHaveText(`${await page.locator('#weight').inputValue()} lb`);
    await page.locator('#weight').fill('101.4');
    const added = reply(page, API_ENDPOINTS.ADD_EXERCISE, 'POST');
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await readSuccess(await added);
    const [row] = await planData(request);
    expect(row.weight).toBeCloseTo(45.994266318, 10);
    const cell = planRow(page, row.id).locator('[data-field="weight"]');
    await expect(cell).toContainText('101.4');
    await cell.getByRole('button').click();
    const edit = cell.locator('input');
    await expect(edit).toHaveValue('101.4');
    await edit.fill('100');
    const updated = reply(page, API_ENDPOINTS.UPDATE_EXERCISE, 'POST');
    await edit.press('Enter');
    await readSuccess(await updated);
    expect((await planData(request))[0].weight).toBeCloseTo(45.359237, 10);
    await post(request, API_ENDPOINTS.EXPORT_TO_LOG);
    const [log] = await logs(request);
    expect(log.planned_weight).toBeCloseTo(45.359237, 10);
    expect(log.scored_weight).toBeNull();
    await page.goto(ROUTES.WORKOUT_LOG);
    const record = page.locator(`tr[data-log-id="${log.id}"]`);
    await expect(record.locator('[data-field="planned_weight"]')).toContainText('100');
    const scored = record.locator('[data-field="scored_weight"]');
    await scored.locator('.log-trigger').click();
    await scored.locator('input').fill('101.4');
    const logged = reply(page, '/update_workout_log', 'POST');
    await scored.locator('input').press('Enter');
    await readSuccess(await logged);
    expect((await logs(request))[0].scored_weight).toBeCloseTo(45.994266318, 10);
    await page.reload();
    await expect(scored.locator('.editable-text')).toContainText('101.4');
    await expect(scored.locator('.progression-indicator')).toHaveAttribute('title', /1\.4\s*lb/i);
  });

  test('summaries show unrounded load volume and still download an Excel attachment', async ({ page, request }) => {
    await addPlanRow(request, ROUTINE_A, BENCH, { sets: 1, min_rep_range: 10, max_rep_range: 10, weight: 45.359237, rir: 1 });
    for (const route of [ROUTES.SESSION_SUMMARY, ROUTES.WEEKLY_SUMMARY]) {
      await page.goto(route);
      const table = page.locator('.ui-summary-table').first();
      await expect(table).toContainText('lb·reps');
      const row = table.locator('tbody tr').filter({ hasText: 'Chest' }).first();
      await expect(row.locator('[data-label^="Total Volume"]')).toHaveText(/^1,?000(?:\s*lb·reps)?$/);
    }
    const download = page.waitForEvent('download');
    await page.getByTestId('export-excel-btn').click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(/\.xlsx$/i);
    expect(await file.failure()).toBeNull();
  });

  test('promotion keeps the exact measured set, displaying the selected unit in the confirmation and chart',
    async ({ page, request }) => {
      await saveProfile(request);
      await seedLearnedBench(request);
      await post(request, LIFTS, [savedLift(BENCH_KEY, 40, 5)]);
      const [log] = await logs(request);
      await post(request, '/update_workout_log', { id: log.id, updates: { scored_weight: 45.359237 } });
      await openProfile(page);
      const promotion = reply(page, PROMOTE, 'POST');
      expect(await confirmFrom(page, promote(page), true)).toMatch(/100\s*lb/i);
      expect(await readSuccess(await promotion)).toMatchObject({ weight_kg: 45.359237, overwrote: true });
      await expect(liftField(page, BENCH_KEY, 'weight')).toHaveValue('100');
      await page.reload();
      const chart = page.locator(`[data-bar-slug="${BENCH_KEY}"] .profile-insights-bar-track`);
      await expect(chart).toHaveAccessibleName(/lb/i);
      await expect(chart).not.toHaveAccessibleName(/kg/i);
      await switchFromOtherTab(page, await configurationTab(page), 'metric');
      await page.reload();
      expect(Number(await liftField(page, BENCH_KEY, 'weight').inputValue())).toBeCloseTo(45.359237, 10);
    });

  test('a metric backup previews in pounds and restores the original kilograms', async ({ page, request }) => {
    const name = 'Measurement backup ' + Date.now();
    await addPlanRow(request, ROUTINE_A, BENCH, { weight: 45.994266318 });
    const { id } = await readSuccess<{ id: number }>(await request.post('/api/backups', { data: { name } }));
    try {
      const path = '/api/backups/' + id;
      expect(await readSuccess(await request.get(path))).toMatchObject({ items: [{ weight: 45.994266318 }] });
      await post(request, '/clear_workout_plan');
      await page.goto(ROUTES.BACKUP);
      await page.locator('#backup-search').fill(name);
      await page.locator('[data-role="backup-record"]').filter({ hasText: name }).click();
      await expect(page.locator('#backup-detail-items-body [data-label^="Weight"]')).toContainText('101.4');
      await expect(page.locator('#backup-detail-panel')).toContainText(/\blb\b/i);
      await page.locator('#backup-detail-restore').click();
      const restored = reply(page, path + '/restore', 'POST');
      await page.locator('#backup-action-confirm-btn').click();
      await readSuccess(await restored);
      expect((await planData(request))[0].weight).toBe(45.994266318);
      await loadPlan(page);
      await expect(page.locator('#workout_plan_table_body [data-field="weight"]').first()).toContainText('101.4');
    } finally {
      await expect(await request.delete('/api/backups/' + id)).toBeOK();
    }
  });

  test('goal editor applies one 5 lb step and preserves an explicit target off the grid', async ({ page, request }) => {
    await post(request, PROFILE, { experience_years: 1 });
    await addPlanRow(request, ROUTINE_A, BENCH, { weight: 103 * KG });
    await page.goto(ROUTES.PROGRESSION);
    await selectExercise(page, BENCH);
    const trigger = suggestionCards(page).locator('button[data-goal-type="weight"]');
    await expect(trigger).toContainText(/108\s*lb/i);
    await trigger.click();
    await expect(page.locator('#currentValue')).toHaveValue('103');
    await expect(page.locator('#targetValue')).toHaveValue('108');
    await page.locator('#targetValue').fill('111.4');
    const saved = reply(page, SAVE_GOAL, 'POST');
    await page.getByRole('button', { name: 'Save Goal' }).click();
    const response = await saved;
    const { goal_id: id } = await readSuccess<{ goal_id: number }>(response);
    try {
      const body = response.request().postDataJSON();
      expect(Number(body.current_value)).toBeCloseTo(103 * KG, 10);
      expect(Number(body.target_value)).toBeCloseTo(111.4 * KG, 10);
      const goal = goalRow(page, id);
      await expect(goal).toContainText(/111\.4\s*lb/i);
    } finally {
      await removeGoals(request, [id]);
    }
  });

  test('a partial pound target keeps its own label across a two-tab Metric switch', async ({ page, request }) => {
    await addPlanRow(request, ROUTINE_A, BENCH, { weight: 103 * KG });
    const settings = await configurationTab(page);
    await page.goto(ROUTES.PROGRESSION);
    await selectExercise(page, BENCH);
    await suggestionCards(page).locator('button[data-goal-type="weight"]').click();
    const target = page.locator('#targetValue');
    await target.fill('');
    await target.pressSequentially('1e');
    await switchFromOtherTab(page, settings, 'metric');
    await expect(page.locator('#currentValue')).toHaveAccessibleName(/kg/);
    await expect(target).toHaveAccessibleName(/lb/);
    await target.pressSequentially('2');
    await target.blur();
    await expect(target).toHaveAccessibleName(/kg/);
    expect(Number(await target.inputValue())).toBeCloseTo(45.359237, 10);
    const saved = reply(page, SAVE_GOAL, 'POST');
    await page.getByRole('button', { name: 'Save Goal' }).click();
    const response = await saved;
    const { goal_id: id } = await readSuccess<{ goal_id: number }>(response);
    try {
      expect(Number(response.request().postDataJSON().target_value)).toBeCloseTo(45.359237, 10);
      await expect(goalRow(page, id)).toContainText(/45\.359237\d* kg/);
    } finally {
      await removeGoals(request, [id]);
    }
  });

  test('Log and Controls retain the entry label until partial numbers are complete', async ({ page, request }) => {
    await addPlanRow(request, ROUTINE_A, BENCH, { weight: 103 * KG });
    await post(request, API_ENDPOINTS.EXPORT_TO_LOG);
    const settings = await configurationTab(page);
    await page.goto(ROUTES.WORKOUT_LOG);
    const cell = page.locator('[data-field="scored_weight"]').first();
    const trigger = cell.locator('.log-trigger');
    // #937: the unit names the weight, so it sits beside "Weight", not after the exercise.
    const checkTrigger = (unit: 'lb' | 'kg') =>
      expect(trigger).toHaveAccessibleName(new RegExp(`^Edit logged Weight \\(${unit}\\) for ${BENCH}(\\s|$)`));
    await checkTrigger('lb');
    await trigger.click();
    const editor = cell.locator('input');
    const checkNames = async (unit: 'lb' | 'kg') => {
      const name = `Logged Weight (${unit}) for ${BENCH}`;
      await expect(editor).toHaveAccessibleName(name);
      await expect(cell.locator('.number-spinner-minus')).toHaveAccessibleName(`Decrease ${name}`);
      await expect(cell.locator('.number-spinner-plus')).toHaveAccessibleName(`Increase ${name}`);
    };
    await checkNames('lb');
    await editor.pressSequentially('1e');
    await switchFromOtherTab(page, settings, 'metric');
    await checkNames('lb');
    await expect(cell.locator('.log-field-label')).toHaveText('Weight (lb)');
    await editor.pressSequentially('2');
    const save = reply(page, '/update_workout_log', 'POST');
    await editor.press('Enter');
    await readSuccess(await save);
    await expect(cell.locator('.log-field-label')).toHaveText('Weight (kg)');
    expect((await logs(request))[0].scored_weight).toBeCloseTo(45.359237, 10);
    await checkTrigger('kg');
    await trigger.click();
    await checkNames('kg');
    await switchFromOtherTab(page, settings, 'imperial');
    await checkNames('lb');
    await switchFromOtherTab(page, settings, 'metric');
    await checkNames('kg');
    await loadPlan(page);
    const control = page.locator('#weight');
    await control.fill('');
    await control.pressSequentially('1e');
    await switchFromOtherTab(page, settings, 'imperial');
    await expect(control).toHaveAccessibleName(/kilograms/);
    await expect(page.locator('label[for="weight"]')).toContainText('kg');
    await control.pressSequentially('2');
    await control.blur();
    await expect(control).toHaveValue('220.46');
    await expect(control).toHaveAccessibleName(/lb/);
  });

  for (const [system, fallback, years, load, target] of [
    ['imperial', true, 1, 103, '98'], ['imperial', true, 5, 103, '93'], ['imperial', false, 1, 103, '0'],
    ['metric', true, 1, 103, '100.5'], ['metric', true, 5, 103, '100.5'], ['metric', false, 1, 103, '0'],
  ] as const) {
    test(`assisted goal honors ${fallback ? 'the missing-target fallback' : 'an explicit zero'} in ${system} with ${years} years of experience`,
      async ({ page, request }) => {
        await post(request, UNITS, { measurement_system: system });
        await post(request, PROFILE, { experience_years: years });
        const exercise = 'Machine Assisted Pull Up';
        await addPlanRow(request, ROUTINE_A, exercise, { weight: system === 'imperial' ? load * KG : load });
        await page.route('**' + SUGGESTIONS, async route => {
          const response = await route.fetch();
          const json = await response.json();
          const item = json.data.find((s: { type: string }) => s.type === 'weight');
          item.suggested_value = item.suggested_weight = fallback ? null : 0;
          await route.fulfill({ response, json });
        });
        const reads = observeWrites(page, ['/get_current_value']);
        await page.goto(ROUTES.PROGRESSION);
        await selectExercise(page, exercise);
        const card = suggestionCards(page).filter({ has: page.locator('button[data-goal-type="weight"]') });
        await expect(card.locator('.card-title')).toHaveText('Reduce Assistance');
        await card.locator('button[data-goal-type="weight"]').click();
        await expect(page.locator('#currentValue')).toHaveValue(String(load));
        await expect(page.locator('#targetValue')).toHaveValue(target);
        expect(reads).toEqual([]);
        if (fallback && years === 1) {
          const saved = reply(page, SAVE_GOAL, 'POST');
          await page.getByRole('button', { name: 'Save Goal' }).click();
          const response = await saved;
          const { goal_id: id } = await readSuccess<{ goal_id: number }>(response);
          try {
            expect(response.request().postDataJSON().progression_option).toBe('Increase Weight');
            const row = goalRow(page, id);
            await expect(row.locator('[data-label="Goal Type"]')).toHaveText('Reduce Assistance');
            await row.locator('.delete-goal').click();
            await expect(page.locator('#deleteGoalSubject')).toContainText(system === 'imperial'
              ? /Reduce Assistance.*103 lb.*98 lb/ : /Reduce Assistance.*103(\.0)? kg.*100\.5 kg/);
          } finally {
            await removeGoals(request, [id]);
          }
        }
      });
  }

  test.describe('Learned assistance on an open Profile', () => {
    test.use({ consoleAllowlist: { expected: expectedNetworkFailure('GET', DASHBOARD) } });

    test('an open Profile recalculates learned assistance after a unit switch and an experience change', async ({ page, request }) => {
      const settings = await configurationTab(page);
      await choose(settings, 'metric');
      await post(request, '/api/user_profile/calibration_settings', { mode: 'suggest' });
      await addPlanRow(request, ROUTINE_A, 'Machine Assisted Pull Up', { weight: 30, max_rep_range: 8 });
      await post(request, '/export_to_workout_log');
      const [log] = await logs(request);
      await post(request, '/update_workout_log', {
        id: log.id, updates: { scored_weight: 30, scored_min_reps: 8, scored_max_reps: 8, scored_rir: 2 },
      });
      await openProfile(page);
      const learned = page.locator('[data-calibration-review] [data-learned-content]');
      await expect(learned).toContainText('27.5 kg');

      // Without the new number, the converted old one (60.63 lb) must not stay.
      await page.route('**' + DASHBOARD, route => route.abort());
      await switchFromOtherTab(page, settings, 'imperial');
      await expect(page.locator('[data-calibration-review]')).toContainText('Unable to refresh the calibration dashboard');
      await expect(learned).toContainText('Machine Assisted Pull Up');
      await expect(learned).not.toContainText(/lb|kg/);
      await page.unroute('**' + DASHBOARD);
      await page.locator('[data-calibration-review]').getByRole('button', { name: 'Retry' }).click();
      await expect(learned).toContainText('61.14 lb');

      await page.locator('#profile-experience').fill('5');
      await expect(learned).toContainText('56.14 lb');
    });
  });

  for (const system of ['metric', 'imperial'] as const) {
    test(`assisted goal leaves the target to the user without a step to suggest in ${system}`, async ({ page, request }) => {
      const exercise = 'Machine Assisted Pull Up';
      await post(request, UNITS, { measurement_system: system });
      await addPlanRow(request, ROUTINE_A, exercise, { weight: 0, max_rep_range: 8 });
      const reads = observeWrites(page, ['/get_current_value']);
      const openGoal = async (type: string, text: string, current: string) => {
        await page.goto(ROUTES.PROGRESSION);
        await selectExercise(page, exercise);
        const card = suggestionCards(page).filter({ has: page.locator(`button[data-goal-type="${type}"]`) });
        await expect(card.locator('.card-text')).toContainText(text);
        await card.getByRole('button').click();
        await expect(page.locator('#goalSettingModal')).toBeVisible();
        await expect(page.locator('#currentValue')).toHaveValue(current);
        await expect(page.locator('#targetValue')).toHaveValue('');
      };
      await openGoal('weight', 'Choose the assistance on the machine', '');

      await post(request, '/export_to_workout_log');
      await openGoal('weight', 'Choose the assistance on the machine', '');

      const [log] = await logs(request);
      await post(request, '/update_workout_log', {
        id: log.id, updates: { scored_weight: 0, scored_min_reps: 8, scored_max_reps: 8, scored_rir: 2 },
      });
      await openGoal('weight', 'No assistance is left to remove', '0');
      await openGoal('double_progression_weight', 'No assistance is left to remove', '0');
      expect(reads).toEqual([]);
    });
  }
});
