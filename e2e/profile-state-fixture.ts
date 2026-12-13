import type { APIRequestContext, Locator, Page, Response } from '@playwright/test';
import { expect, type ConsoleAllowlist } from './console-guard';
import { ROUTES } from './fixtures';

export const LIFTS = '/api/user_profile/lifts';
export const CALIBRATION = '/api/user_profile/calibration';
export const DASHBOARD = `${CALIBRATION}/dashboard`;
export const PROMOTE = `${CALIBRATION}/promote`;
export const RESET = `${CALIBRATION}/reset_all`;
export const BENCH = 'Barbell Bench Press';
export const BENCH_KEY = 'barbell_bench_press';
export const SQUAT_KEY = 'barbell_back_squat';
export type Lift = { lift_key: string; weight_kg: number | null; reps: number | null };
export type Transfer = { source_exercise_name: string; target_exercise_name: string };
type Learned = {
  exercise_name: string;
  existing_reference: Pick<Lift, 'weight_kg' | 'reps'> | null;
  promotable: boolean;
  promote_weight_kg: number;
  promote_reps: number;
};
export type Dashboard = { learned: Learned[]; ignored_transfers: Transfer[] };
export type Promotion = Lift & { overwrote: boolean; previous: Learned['existing_reference'] };

export const savedLift = (key: string, weight: number | null, reps: number | null): Lift => ({
  lift_key: key, weight_kg: weight, reps,
});
export const review = (page: Page) => page.locator('[data-calibration-review]');
export const liftForm = (page: Page) => page.locator('#profile-lifts-form');
export const liftStatus = (page: Page) => liftForm(page).locator('[data-autosave-status]');
export const liftField = (page: Page, key: string, field: 'weight' | 'reps') =>
  liftForm(page).locator(`#lift-${key}-${field}`);
export const promote = (page: Page) => review(page).locator(`[data-promote-exercise="${BENCH}"]`);
export function signal() {
  let release!: () => void;
  const reached = new Promise<void>((resolve) => { release = resolve; });
  return { reached, release };
}

export function reply(page: Page, path: string, method: string) {
  return page.waitForResponse((response) =>
    new URL(response.url()).pathname === path && response.request().method() === method);
}

export async function readSuccess<T>(response: Pick<Response, 'ok' | 'json' | 'url'>): Promise<T> {
  const json = await response.json();
  expect(response.ok(), `${response.url()}: ${JSON.stringify(json)}`).toBe(true);
  expect(json).toMatchObject({ ok: true, status: 'success' });
  return json.data;
}

export async function post(request: APIRequestContext, path: string, data: unknown = {}) {
  return readSuccess(await request.post(path, { data }));
}

export async function dashboard(request: APIRequestContext) {
  return readSuccess<Dashboard>(await request.get(DASHBOARD));
}

export async function openProfile(page: Page) {
  const loaded = reply(page, DASHBOARD, 'GET');
  const response = await page.goto(ROUTES.USER_PROFILE);
  expect(response?.ok()).toBe(true);
  await readSuccess<Dashboard>(await loaded);
}

export async function setConfiguration(request: APIRequestContext, useDefaults = false) {
  await post(request, '/api/user_profile/measurement_system', { measurement_system: useDefaults ? 'metric' : 'imperial' });
  await post(request, '/api/user_profile/week_start', { week_start: useDefaults ? 'monday' : 'saturday' });
  await post(request, '/api/user_profile/calibration_settings', {
    mode: useDefaults ? 'off' : 'suggest', allow_related_exercise_learning: !useDefaults,
  });
  await post(request, '/api/user_profile/fatigue_context_settings', {
    enabled: !useDefaults, context_source: useDefaults ? 'both' : 'logged',
    context_period: useDefaults ? 'this_week' : 'last_4_weeks',
  });
}

export async function expectConfiguration(page: Page, defaults = false) {
  await page.goto(ROUTES.CONFIGURATION);
  await expect(page.getByRole('combobox', { name: 'Measurement system' })).toHaveValue(defaults ? 'metric' : 'imperial');
  await expect(page.getByRole('combobox', { name: 'First day of the week' })).toHaveValue(defaults ? 'monday' : 'saturday');
  await expect(page.locator('[name="calibration_mode"]:checked')).toHaveValue(defaults ? 'off' : 'suggest');
  await expect(page.locator('[name="allow_related_exercise_learning"]')).toBeChecked({ checked: !defaults });
  await expect(page.locator('[name="fatigue_context_enabled"]')).toBeChecked({ checked: !defaults });
  await expect(page.locator('[name="fatigue_context_source"]')).toHaveValue(defaults ? 'both' : 'logged');
  await expect(page.locator('[name="fatigue_context_period"]')).toHaveValue(defaults ? 'this_week' : 'last_4_weeks');
}

export async function seedLearnedBench(request: APIRequestContext, reps = 8) {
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
    updates: { scored_weight: 112.5, scored_min_reps: reps, scored_max_reps: reps, scored_rir: 2 },
  })).toMatchObject({ calibration: { status: 'updated' } });
  expect((await dashboard(request)).learned).toEqual([
    expect.objectContaining({
      exercise_name: BENCH, promotable: true, promote_weight_kg: 112.5, promote_reps: reps,
    }),
  ]);
}

export async function clearScoredFixture(request: APIRequestContext) {
  await post(request, '/clear_workout_log');
  await post(request, '/clear_workout_plan');
  await post(request, '/api/user_profile/calibration_settings', { mode: 'off' });
}

export async function expectLift(page: Page, lift: Lift) {
  const weight = liftField(page, lift.lift_key, 'weight');
  await expect.poll(async () => {
    const value = await weight.inputValue();
    return value === '' ? null : Number(value);
  }, { message: `weight for ${lift.lift_key}` }).toBe(lift.weight_kg);
  await expect(liftField(page, lift.lift_key, 'reps')).toHaveValue(String(lift.reps ?? ''));
}

export async function reloadProfile(page: Page) {
  expect((await page.reload())?.ok()).toBe(true);
}

export async function confirmFrom(page: Page, action: Locator, accept: boolean) {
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

export function observeWrites(page: Page, paths: string[]) {
  const writes: { path: string; data: unknown }[] = [];
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname;
    if (request.method() === 'POST' && paths.includes(path)) {
      writes.push({ path, data: request.postDataJSON() });
    }
  });
  return writes;
}

export async function readSavedLift(page: Page, liftKey: string): Promise<Lift> {
  const response = await page.request.get(ROUTES.USER_PROFILE);
  expect(response.ok()).toBe(true);
  const values = await page.evaluate(({ html, key }) => {
    const document = new DOMParser().parseFromString(html, 'text/html');
    return ['weight', 'reps'].map(field => {
      const input = document.getElementById(`lift-${key}-${field}`) as HTMLInputElement | null;
      if (!input) throw new Error(`Missing server-rendered lift input: ${key} ${field}`);
      return input.value === '' ? null : Number(input.value);
    });
  }, { html: await response.text(), key: liftKey });
  return savedLift(liftKey, values[0], values[1]);
}

type ExpectedErrors = ConsoleAllowlist['expected'];
const requestId = '\\[req_\\d+_[a-z0-9]+\\]';

function expectedFinalFetchError(method: 'GET' | 'POST', path: string): ExpectedErrors[number] {
  return {
    match: new RegExp(`^${requestId} API Error \\(final\\): \\{url: ${path}, method: ${method}, error: Object\\}$`),
    reason: `fetch-wrapper reports the final expected failure from ${method} ${path}`,
  };
}

export function expectedHttpError(method: 'GET' | 'POST', status: 400 | 503, path: string): ExpectedErrors {
  const resourceError = status === 400
    ? /^Failed to load resource: the server responded with a status of 400 \((?:Bad Request|BAD REQUEST)\)$/
    : 'Failed to load resource: the server responded with a status of 503 (Service Unavailable)';
  return [
    {
      match: resourceError,
      reason: `Chromium reports the deliberate Profile HTTP ${status} without its request URL`,
    },
    {
      match: new RegExp(`^${requestId} API Error: \\{url: ${path}, method: ${method}, status: ${status}, error: Object\\}$`),
      reason: `fetch-wrapper reports the expected ${status} from ${method} ${path}`,
    },
    expectedFinalFetchError(method, path),
  ];
}

export function expectedNetworkFailure(method: 'GET' | 'POST', path: string): ExpectedErrors {
  return [
    {
      match: 'Failed to load resource: net::ERR_FAILED',
      reason: `Chromium reports the deliberately dropped Profile ${method} ${path} response`,
    },
    expectedFinalFetchError(method, path),
  ];
}
