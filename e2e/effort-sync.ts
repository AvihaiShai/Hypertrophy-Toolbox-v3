/** End-to-end contract for editing effort, including the two independent transfers. */
import type { Locator, Page, Response } from '@playwright/test';
import { expect } from './console-guard';
import { API_ENDPOINTS, ROUTES, SELECTORS, expectToast, waitForWorkoutPlanReady } from './fixtures';
import { holdRequest } from './motion-feedback';
import { seedEffortHistory } from './effort-history';
import {
  BENCH, DEADLIFT, ROUTINE_A, ROW, SQUAT, addHistoricalPlanRow, addPlanRow, allTab, loadPlan,
  planData, planPost, planRow, routineTab,
} from './workout-plan-fixture';
import { setDetails } from './workout-plan-redesign';

const PLAN = API_ENDPOINTS.UPDATE_EXERCISE;
const LOG = '/update_workout_log';
const STORAGE = 'hypertrophy_workout_controls_v1';
const desktop = { width: 1440, height: 900 };
const phone = { width: 390, height: 844 };
type Value = number | null;
type Field = 'rir' | 'rpe' | 'scored_rir' | 'scored_rpe';
type Log = {
  id: number; workout_plan_id: number; routine: string; exercise: string;
  planned_rir: Value; planned_rpe: Value; scored_rir: Value; scored_rpe: Value;
};

const logRow = (page: Page, id: number) => page.locator('tr[data-log-id="' + id + '"]');
const cell = (row: Locator, field: Field) => row.locator('[data-field="' + field + '"]');
const trigger = (row: Locator, field: Field) => cell(row, field).locator('button.ui-field');
const score = (rir: Value, rpe: Value) => ({ scored_rir: rir, scored_rpe: rpe });

async function logs(page: Page): Promise<Log[]> {
  const response = await page.request.get('/get_workout_logs');
  expect(response.ok()).toBe(true);
  const body = await response.json();
  expect(body.ok).toBe(true);
  return body.data;
}

function requests(page: Page, path: string) {
  const writes: object[] = [];
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === path) {
      writes.push(request.postDataJSON());
    }
  });
  return writes;
}

async function open(row: Locator, field: Field) {
  await trigger(row, field).click();
  const editor = cell(row, field).locator('input');
  await expect(editor).toBeFocused();
  return editor;
}

async function commit(row: Locator, field: Field, value: string, key: 'Enter' | 'Tab' = 'Enter') {
  const editor = await open(row, field);
  await editor.press('Control+a');
  if (value) await editor.pressSequentially(value);
  else await editor.press('Backspace');
  const path = field.startsWith('scored') ? LOG : PLAN;
  if (value !== '') {
    const companion: Record<Field, Field> = {
      rir: 'rpe', rpe: 'rir', scored_rir: 'scored_rpe', scored_rpe: 'scored_rir',
    };
    const other = cell(row, companion[field]);
    await expect(other.locator(path === LOG ? '.editable-text' : 'button')).toHaveText(String(10 - Number(value)));
  }
  const saved = row.page().waitForResponse('**' + path);
  await editor.press(key);
  if (key === 'Tab' && path === LOG) {
    // The first Tab lands on the editor's own + button. Only leaving the group commits.
    const plus = cell(row, field).locator('.number-spinner-plus');
    await expect(plus).toBeFocused();
    await plus.press('Tab');
  }
  const response = await saved;
  expect(response.status()).toBe(200);
  expect((await response.json()).ok).toBe(true);
  await expect(trigger(row, field)).toBeEnabled();
}

async function expectPlan(row: Locator, rir: Value, rpe: Value) {
  for (const [key, value] of [['rir', rir], ['rpe', rpe]] as const) {
    const button = trigger(row, key);
    await expect(button).toHaveText(String(value ?? 'N/A'));
    await expect(button).toHaveAttribute('aria-label', 'Edit ' + key.toUpperCase() + ': ' + (value ?? 'N/A'));
  }
  const effort = 'RIR ' + (rir ?? 'N/A') + (rpe === null ? '' : ' · RPE ' + rpe);
  await expect(row.locator('.plan-prescription')).toContainText(effort);
}

// The initial template prints a trailing decimal on RPE. The editor uses integer text.
const displayed = (n: Value) => n === null ? '--' : new RegExp('^' + String(n).replace('.', '\\.') + '(?:\\.0)?$');

async function expectScores(row: Locator, rir: Value, rpe: Value) {
  for (const [key, value] of [['scored_rir', rir], ['scored_rpe', rpe]] as const) {
    const field = cell(row, key);
    await expect(field.locator('.editable-text')).toHaveText(displayed(value));
    await expect(field).toHaveAttribute('data-sort-value', value === null ? '' : displayed(value));
    if (value === null) await expect(field.locator('.progression-indicator')).toHaveCount(0);
  }
}

async function transfer(page: Page, from: 'Plan' | 'Log', count: number) {
  if (from === 'Log' && new URL(page.url()).pathname !== ROUTES.WORKOUT_LOG) await page.goto(ROUTES.WORKOUT_LOG);
  if (from === 'Plan' && new URL(page.url()).pathname !== ROUTES.WORKOUT_PLAN) await loadPlan(page);
  const sent = page.waitForResponse('**' + API_ENDPOINTS.EXPORT_TO_LOG);
  const loaded = page.waitForEvent('framenavigated', frame =>
    frame === page.mainFrame() && new URL(frame.url()).pathname === ROUTES.WORKOUT_LOG);
  await page.locator(from === 'Plan' ? SELECTORS.EXPORT_TO_LOG_BTN : SELECTORS.IMPORT_FROM_PLAN_BTN).click();
  const response = await sent;
  expect(response.request().postDataJSON()).toEqual({});
  expect((await response.json()).ok).toBe(true);
  await loaded;
  await page.waitForLoadState('load');
  await expect(page.locator('tr[data-log-id]')).toHaveCount(count);
}

async function selectBench(page: Page) {
  await loadPlan(page);
  for (const [selector, option] of [
    [SELECTORS.ROUTINE_ENV, 'GYM'], [SELECTORS.ROUTINE_PROGRAM, 'Full Body'], [SELECTORS.ROUTINE_DAY, 'Workout A'],
  ]) {
    const sent = page.waitForRequest('**/get_all_exercises');
    await page.locator(selector).selectOption(option);
    expect((await (await sent).response())?.ok()).toBe(true);
  }
  await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(BENCH);
  await waitForWorkoutPlanReady(page);
}

export async function verifyEffortTransfer(page: Page, from: 'Plan' | 'Log') {
  const mobile = from === 'Log';
  if (mobile) await page.setViewportSize(phone);
  await addHistoricalPlanRow(page.request, ROUTINE_A, SQUAT, { rir: 4, rpe: 8.5 });
  const [neighbor] = await planData(page.request);
  await selectBench(page);
  const added = requests(page, API_ENDPOINTS.ADD_EXERCISE);
  const rir = page.locator('#rir');
  await rir.fill('');
  await rir.press('2');
  await expect(rir).toBeFocused();
  await expect(page.locator('#rpe')).toHaveValue('8');
  await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
  await expect(page.locator('#tab-all .tab-count')).toHaveText('2');
  expect(added).toEqual([expect.objectContaining({ exercise: BENCH, rir: 2, rpe: 8 })]);
  const [unchanged, bench] = await planData(page.request);
  expect(unchanged).toEqual(neighbor);
  expect(bench).toMatchObject({ exercise: BENCH, rir: 2, rpe: 8 });
  const row = planRow(page, bench.id);
  await expectPlan(row, 2, 8);
  if (mobile) await setDetails(page, bench.id, true);
  const planWrites = requests(page, PLAN);
  await commit(row, 'rpe', '9');
  await expectPlan(row, 1, 9);
  await expect(trigger(row, 'rpe')).toBeFocused();
  await allTab(page).click(); // Force the next render to use the in-memory cache.
  await expectPlan(row, 1, 9);
  expect(planWrites).toEqual([{ id: bench.id, updates: { rir: 1, rpe: 9 } }]);
  await loadPlan(page, true);
  await expectPlan(row, 1, 9);
  await expectPlan(planRow(page, neighbor.id), 4, 8.5);
  await expect(rir).toHaveValue('2');
  await expect(page.locator('#rpe')).toHaveValue('8');
  const source = await planData(page.request);
  expect(source).toEqual([neighbor, { ...bench, rir: 1, rpe: 9 }]);

  await transfer(page, from, 2);
  const initial = await logs(page);
  const target = initial.find(entry => entry.workout_plan_id === bench.id)!;
  const other = initial.find(entry => entry.workout_plan_id === neighbor.id)!;
  expect(target).toMatchObject({ exercise: BENCH, planned_rir: 1, planned_rpe: 9, ...score(null, null) });
  expect(other).toMatchObject({ exercise: SQUAT, planned_rir: 4, planned_rpe: 8.5, ...score(null, null) });
  const card = logRow(page, target.id);
  const writes = requests(page, LOG);
  const verify = async (rir: Value, rpe: Value) => {
    await expectScores(card, rir, rpe);
    await expectScores(logRow(page, other.id), null, null);
    await expect(card.locator('[data-field="planned_rir"]')).toHaveText('1');
    await expect(card.locator('[data-field="planned_rpe"]')).toHaveText(displayed(9));
    expect(await logs(page)).toEqual(expect.arrayContaining([other, { ...target, ...score(rir, rpe) }]));
    expect((await planData(page.request)).slice(0, 2)).toEqual(source);
  };
  await verify(null, null);
  if (mobile) {
    await expect(trigger(card, 'scored_rpe')).toBeHidden();
    await card.locator('.log-details').click();
    await expect(trigger(card, 'scored_rpe')).toBeVisible();
    await card.locator('.log-details').click();
  }
  await commit(card, 'scored_rir', '0');
  await verify(0, 10);
  await expect(trigger(card, 'scored_rpe')).toBeVisible();
  await page.reload();
  await verify(0, 10);
  const edit = await open(card, 'scored_rpe');
  await edit.fill('8');
  await expect(cell(card, 'scored_rir').locator('.editable-text')).toHaveText('2');
  if (mobile) {
    await page.setViewportSize(desktop);
    await expect(page.locator('#log-planned')).toBeVisible();
    await page.setViewportSize(phone);
    await expect(card.locator('.log-details')).toBeVisible();
    await expect(edit).toBeFocused();
  }
  await card.locator('.exercise-name').click(); // Blur alone commits once.
  await expect(trigger(card, 'scored_rpe')).toBeEnabled();
  await verify(2, 8);

  await addPlanRow(page.request, ROUTINE_A, DEADLIFT, { rir: 10 });
  await transfer(page, from, 3);
  await verify(2, 8);
  expect(await logs(page)).toContainEqual(expect.objectContaining({
    exercise: DEADLIFT, planned_rir: 10, planned_rpe: 0, ...score(null, null),
  }));
  await commit(card, mobile ? 'scored_rpe' : 'scored_rir', '');
  await verify(null, null);
  if (mobile) await expect(trigger(card, 'scored_rpe')).toBeHidden();
  await page.reload();
  await verify(null, null);
  expect(writes).toEqual([score(0, 10), score(2, 8), score(null, null)]
    .map(updates => ({ id: String(target.id), updates })));
}

export async function verifyEffortControls(page: Page) {
  await selectBench(page);
  const writes = requests(page, API_ENDPOINTS.ADD_EXERCISE);
  const rir = page.locator('#rir');
  const rpe = page.locator('#rpe');
  for (const [field, companion] of [[rir, rpe], [rpe, rir]]) {
    await expect(field).toHaveAttribute('min', '0');
    await expect(field).toHaveAttribute('max', '10');
    await expect(field).toHaveAttribute('step', '1');
    for (let value = 0; value <= 10; value++) {
      await field.fill(String(value));
      await expect(companion).toHaveValue(String(10 - value));
      await expect(field).toBeFocused();
    }
  }
  await rir.fill('1');
  await rir.press('ArrowUp');
  await expect(rpe).toHaveValue('8');
  await expect(rir).toBeFocused();
  await rir.selectText();
  await rir.press('Control+c');
  await rir.fill('4');
  await expect(rpe).toHaveValue('6');
  await rir.selectText();
  await rir.press('Control+v');
  await expect(rir).toHaveValue('2');
  await expect(rpe).toHaveValue('8');
  await expect(rir).toBeFocused();
  for (const invalid of ['', '8.5', '-']) {
    await rpe.fill(invalid === '-' ? '' : invalid);
    if (invalid === '-') {
      await rpe.press('-');
      await expect(rpe).toHaveJSProperty('value', '');
      expect(await rpe.evaluate(node => (node as HTMLInputElement).validity.badInput)).toBe(true);
    }
    await page.locator('#sets').fill('4');
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await expectToast(page, /RIR and RPE as whole numbers/);
    expect(await page.evaluate(key => JSON.parse(sessionStorage.getItem(key)!), STORAGE))
      .toMatchObject({ sets: '4', rir: '2', rpe: '8' });
  }
  expect(writes).toEqual([]);
  await loadPlan(page, true);
  await expect(rir).toHaveValue('2');
  await expect(rpe).toHaveValue('8');
  for (const [record, expectedRir] of [[{ rir: 0, rpe: 7 }, 0], [{ rpe: 0 }, 10], [{ rir: 'x', rpe: 8.5 }, 3]] as const) {
    await page.evaluate(({ key, value }) => sessionStorage.setItem(key, JSON.stringify({
      ...value, generation: document.querySelector<HTMLMetaElement>('meta[name="ht-generation"]')!.content,
    })), { key: STORAGE, value: record });
    await loadPlan(page, true);
    await expect(rir).toHaveValue(String(expectedRir));
    await expect(rpe).toHaveValue(String(10 - expectedRir));
  }
}

export async function verifyPlanEffortResize(page: Page) {
  await addPlanRow(page.request, ROUTINE_A, BENCH);
  const [entry] = await planData(page.request);
  await loadPlan(page);
  const row = planRow(page, entry.id);
  const writes = requests(page, PLAN);
  await expectPlan(row, 2, 8);
  const editor = await open(row, 'rpe');
  await editor.fill('9');
  await expect(trigger(row, 'rir')).toHaveText('1');
  await page.setViewportSize(phone);
  await expect(row.locator('.plan-details-toggle')).toBeVisible();
  await expect(editor).toBeFocused();
  await expect(editor).toBeVisible();
  await expect(editor).toHaveValue('9');
  await expect(row.locator('.plan-prescription')).toContainText('RIR 1 · RPE 9');
  expect(writes).toEqual([]);
  // Send Escape to the focused element without letting a locator refocus the input.
  await page.keyboard.press('Escape');
  await expect(trigger(row, 'rpe')).toBeFocused();
  await expectPlan(row, 2, 8);
  expect(await planData(page.request)).toEqual([entry]);
  expect(writes).toEqual([]);
}

export function effortEditor(surface: 'Plan' | 'Log') {
  const isLog = surface === 'Log';
  const [rir, rpe] = isLog ? ['scored_rir', 'scored_rpe'] as const : ['rir', 'rpe'] as const;
  const endpoint = isLog ? LOG : PLAN;

  async function setup(page: Page) {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await addPlanRow(page.request, ROUTINE_A, SQUAT, { rir: 4 });
    const plan = await planData(page.request);
    if (!isLog) {
      await loadPlan(page);
      return plan.map(entry => planRow(page, entry.id));
    }
    await planPost(page.request, API_ENDPOINTS.EXPORT_TO_LOG);
    const entries = await logs(page);
    const linked = plan.map(source => entries.find(entry => entry.workout_plan_id === source.id)!);
    await planPost(page.request, LOG, { id: linked[0].id, updates: score(2, 8) });
    await page.goto(ROUTES.WORKOUT_LOG);
    return linked.map(entry => logRow(page, entry.id));
  }

  const check = isLog ? expectScores : expectPlan;

  async function verifyDrafts(page: Page) {
    const [row, untouched] = await setup(page);
    const writes = requests(page, endpoint);
    if (isLog) {
      // Unscored RPE moves behind Details on a phone. Keep a desktop editor reachable.
      const empty = await open(untouched, 'scored_rpe');
      await page.setViewportSize(phone);
      await expect(untouched.locator('.log-details')).toHaveAttribute('aria-expanded', 'true');
      await expect(empty).toBeFocused();
      await empty.fill('9');
      await expect(cell(untouched, 'scored_rir').locator('.editable-text')).toHaveText('1');
      await empty.press('Escape');
      await expectScores(untouched, null, null);
      await expect(trigger(untouched, 'scored_rpe')).toBeFocused();
      expect(writes).toEqual([]);
      await page.setViewportSize(desktop);
    }
    for (const [key, other] of [[rir, rpe], [rpe, rir]]) {
      const editor = await open(row, key);
      const companion = isLog ? cell(row, other).locator('.editable-text') : trigger(row, other);
      for (let value = 0; value <= 10; value++) {
        await editor.fill(String(value));
        await expect(companion).toHaveText(String(10 - value));
        await expect(editor).toBeFocused();
      }
      await editor.press('Escape');
      await expect(trigger(row, key)).toBeFocused();
      await check(row, 2, 8);
    }
    const step = await open(row, rir);
    if (isLog) await cell(row, rir).locator('.number-spinner-plus').click();
    else await step.press('ArrowUp');
    await expect(step).toHaveValue('3');
    await expect(step).toBeFocused();
    await step.press('Escape');
    await check(row, 2, 8);
    if (!isLog) {
      const blank = await open(row, rir);
      await blank.fill('');
      await blank.press('Tab');
      await check(row, 2, 8);
    }
    for (const invalid of ['-', '8.5']) {
      const input = await open(row, rpe);
      if (invalid === '-') {
        await input.press('Control+a');
        await input.press('-');
        expect(await input.evaluate(node => (node as HTMLInputElement).validity.badInput)).toBe(true);
      } else await input.fill(invalid);
      await input.press('Enter');
      await expectToast(page, /RIR and RPE must be whole numbers/);
      await check(row, 2, 8);
    }
    await page.reload();
    await check(row, 2, 8);
    expect(writes).toEqual([]);
  }

  const reason = 'The test sends a conflicting pair to exercise the real HTTP 400 recovery path.';
  const rejectionErrors = [
    { match: /^Failed to load resource: the server responded with a status of 400 \((BAD REQUEST|Bad Request)\)$/, reason },
    { match: new RegExp('^\\[req_[0-9a-z_]+\\] API Error: \\{url: ' + endpoint + ', method: POST, status: 400, error: Object\\}$'), reason },
    { match: new RegExp('^\\[req_[0-9a-z_]+\\] API Error \\(final\\): \\{url: ' + endpoint + ', method: POST, error: Object\\}$'), reason },
  ];

  async function verifyLock(page: Page, reject: boolean) {
    const [row, other] = await setup(page);
    const writes = requests(page, endpoint);
    const transfers = requests(page, API_ENDPOINTS.EXPORT_TO_LOG);
    if (reject) {
      await page.route('**' + endpoint, async route => {
        const body = route.request().postDataJSON();
        body.updates[rpe] = 4;
        await route.continue({ postData: JSON.stringify(body) });
      }, { times: 1 });
    }
    const gate = await holdRequest(page, '**' + endpoint, 'POST');
    let response: Promise<Response>;
    const draft = cell(other, rir).locator('input');
    const sort = page.locator('[data-sort-field="scored_rpe"]');
    try {
      const input = await open(row, rir);
      await input.fill('0');
      await expect(cell(row, rpe).locator(isLog ? '.editable-text' : 'button')).toHaveText('10');
      await page.locator(isLog ? SELECTORS.IMPORT_FROM_PLAN_BTN : SELECTORS.EXPORT_TO_LOG_BTN).click();
      await expectToast(page, /still saving/);
      await expect.poll(gate.count).toBe(1);
      if (isLog) {
        // Closing the editor must paint the submitted values together, even before the response.
        await expect(row.locator('[data-field="scored_rir"] .editable-text, [data-field="scored_rpe"] .editable-text'))
          .toHaveText(['0', '10']);
        await sort.click();
        await expect(page.locator('#log-scored_rpe')).not.toHaveAttribute('aria-sort', 'ascending');
      } else {
        await allTab(page).click();
        await expect(allTab(page)).toHaveAttribute('aria-selected', 'true');
      }
      for (const field of [rir, rpe]) {
        const button = trigger(row, field);
        await expect(button).toHaveAttribute('aria-disabled', 'true');
        await expect(isLog ? button : cell(row, field)).toHaveAttribute('aria-busy', 'true');
        // aria-disabled deliberately leaves a keyboard focus target.
        await button.press('Enter');
        await button.click({ force: true });
        await expect(cell(row, field).locator('input')).toBeHidden();
      }
      await open(other, rir);
      await draft.fill('6');
      await expect(draft).toBeFocused();
      expect(writes).toHaveLength(1);
      expect(transfers).toHaveLength(0);
      await page.evaluate(() => {
        const toast = document.querySelector('#liveToast')!;
        toast.addEventListener('show.bs.toast', () => {
          toast.setAttribute('data-shows', String(Number(toast.getAttribute('data-shows')) + 1));
        });
      });
      response = page.waitForResponse('**' + endpoint);
    } finally {
      gate.release();
    }
    expect((await response).status()).toBe(reject ? 400 : 200);
    for (const field of [rir, rpe]) await expect(trigger(row, field)).toBeEnabled();
    await expect(draft).toBeFocused();
    await expect(draft).toHaveValue('6');
    if (reject) {
      await expectToast(page, 'RIR and RPE must add up to 10.');
      await expect(page.locator('#liveToast')).toHaveAttribute('data-shows', '1');
    }
    await check(row, reject ? 2 : 0, reject ? 8 : 10);
    if (isLog) {
      await expect(page.locator('#log-scored_rpe')).toHaveAttribute('aria-sort', 'ascending');
      await expect(row.locator('.ui-badge')).toHaveText(reject ? 'Pending' : 'Achieved');
      await expect(cell(row, rpe).locator('.progression-indicator')).toHaveAttribute('title', reject ? 'Met target RPE' : /Higher effort/);
    }
    await draft.press('Escape');
    await commit(row, rpe, '9', 'Tab');
    await check(row, 1, 9);
    await page.reload();
    await check(row, 1, 9);
    await check(other, isLog ? null : 4, isLog ? null : 6);
    expect(writes).toHaveLength(2);
    expect(transfers).toHaveLength(0);
  }

  return { verifyDrafts, verifyLock, rejectionErrors };
}

export async function verifyEffortHistory(page: Page) {
  await addHistoricalPlanRow(page.request, ROUTINE_A, BENCH, { rir: 1, rpe: 7 });
  await addHistoricalPlanRow(page.request, ROUTINE_A, SQUAT, { rir: 2, rpe: 8.5 });
  await addHistoricalPlanRow(page.request, ROUTINE_A, DEADLIFT, { rir: 0, rpe: null });
  await planPost(page.request, API_ENDPOINTS.ADD_EXERCISE, {
    routine: ROUTINE_A, exercise: ROW, sets: 3, min_rep_range: 6, max_rep_range: 10, weight: 50,
  });
  const [bench, squat, oneSided, missing] = await planData(page.request);
  await planPost(page.request, PLAN, { id: squat.id, updates: { sets: 4 } });
  await loadPlan(page);
  const plan = planRow(page, bench.id);
  const plans = requests(page, PLAN);
  await (await open(plan, 'rir')).press('Tab');
  await expectPlan(plan, 1, 7);
  await expectPlan(planRow(page, squat.id), 2, 8.5);
  await expectPlan(planRow(page, oneSided.id), 0, null);
  await expectPlan(planRow(page, missing.id), null, null);
  expect(plans).toEqual([]);
  await transfer(page, 'Plan', 4);
  const imported = await logs(page);
  const target = imported.find(entry => entry.workout_plan_id === bench.id)!;
  const neighbor = imported.find(entry => entry.workout_plan_id === squat.id)!;
  expect(target).toMatchObject({ planned_rir: 1, planned_rpe: 7, ...score(null, null) });
  expect(neighbor).toMatchObject({ planned_rir: 2, planned_rpe: 8.5 });
  expect(imported.find(entry => entry.workout_plan_id === oneSided.id))
    .toMatchObject({ planned_rir: 0, planned_rpe: null, ...score(null, null) });
  expect(imported.find(entry => entry.workout_plan_id === missing.id))
    .toMatchObject({ planned_rir: null, planned_rpe: null, ...score(null, null) });
  const card = logRow(page, target.id);
  const progression = async (achieved: boolean) => {
    const status = achieved ? 'Achieved' : 'Pending';
    const result = await page.request.get('/check_progression/' + target.id);
    expect((await result.json()).data.status).toBe(status);
    await expect(card.locator('.ui-badge')).toHaveText(status);
    if (achieved) {
      await expectScores(card, 1, 9);
      await expect(cell(card, 'scored_rir').locator('.progression-indicator')).toHaveAttribute('title', 'Met target RIR');
      await expect(cell(card, 'scored_rpe').locator('.progression-indicator')).toHaveAttribute('title', 'Higher effort! (+2.0)');
    } else await expectScores(card, null, null);
  };
  await commit(card, 'scored_rir', '1');
  await progression(true);
  await page.reload();
  await progression(true);
  await commit(card, 'scored_rpe', '');
  await progression(false);
  await page.reload();
  await progression(false);

  seedEffortHistory('log', target, [null, null], [1, 7]);
  await planPost(page.request, LOG, { id: target.id, updates: { scored_weight: 25 } });
  await page.reload();
  const writes = requests(page, LOG);
  await open(card, 'scored_rir');
  await card.locator('.exercise-name').click();
  await expect(trigger(card, 'scored_rir')).toBeVisible();
  await expectScores(card, 1, 7);
  expect(writes).toEqual([]);
  await commit(card, 'scored_rir', '1');
  await progression(true);
  const sameScore = await open(card, 'scored_rir');
  await sameScore.press('Control+a');
  await sameScore.press('1');
  await page.keyboard.press('Enter');
  await expectScores(card, 1, 9);
  expect(writes).toHaveLength(1);

  await loadPlan(page);
  await expectPlan(plan, 1, 7);
  await commit(plan, 'rir', '1');
  await expectPlan(plan, 1, 9);
  const samePlan = await open(plan, 'rir');
  await samePlan.press('Control+a');
  await samePlan.press('1');
  await page.keyboard.press('Enter');
  await expectPlan(plan, 1, 9);
  expect(plans).toHaveLength(1);
  await transfer(page, 'Log', 4);
  await progression(true);
  const unchanged = imported.filter(entry => entry.id !== target.id);
  expect(await logs(page)).toEqual(expect.arrayContaining([...unchanged, { ...target, scored_weight: 25, ...score(1, 9) }]));
  expect(await planData(page.request)).toEqual([{ ...bench, rpe: 9 }, { ...squat, sets: 4 }, oneSided, missing]);
}

export async function verifyEffortAfterSwap(page: Page) {
  await addPlanRow(page.request, ROUTINE_A, 'Machine Reverse Fly');
  const [entry] = await planData(page.request);
  await loadPlan(page);
  const row = planRow(page, entry.id);
  let release!: () => void;
  const held = new Promise<void>(resolve => { release = resolve; });
  let captured = false;
  await page.route('**' + API_ENDPOINTS.REPLACE_EXERCISE, async route => {
    const response = await route.fetch();
    captured = true;
    await held;
    await route.fulfill({ response });
  });
  try {
    await row.getByRole('button', { name: 'Swap exercise' }).click();
    await expect.poll(() => captured).toBe(true);
    await commit(row, 'rir', '1');
    await expectPlan(row, 1, 9);
  } finally {
    release();
  }
  await expect(row.locator('.exercise-name')).toHaveText('Machine Overhand Row');
  await routineTab(page, ROUTINE_A).click();
  await expectPlan(row, 1, 9);
  expect(await planData(page.request)).toMatchObject([{ id: entry.id, exercise: 'Machine Overhand Row', rir: 1, rpe: 9 }]);
}
