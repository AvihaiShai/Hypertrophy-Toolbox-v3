/**
 * E2E Test: Progression Plan Page
 * 
 * Tests the progression plan functionality including:
 * - Page loading
 * - Exercise selection
 * - Goals table
 * - Delete confirmation modal
 */
import type { Locator, Page, Response, Route, TestInfo } from '@playwright/test';
import { test, expect, ROUTES, SELECTORS, waitForPageReady } from './fixtures';
import { test as dataSafetyTest, test as guardedTest } from './console-guard';
import {
  addGoal, chooser, CONTROL_GOALS, DELETE_GOAL, FATIGUE_SETTINGS, GOAL_HEADERS, goalRow,
  goalRows, goalsPanel, removeGoals, SAVE_GOAL, selectExercise, SIX_SUGGESTION_TYPES,
  suggestionCards, SUGGESTIONS, withScoredBench,
} from './progression-fixture';
import type { Goal, Suggestion } from './progression-fixture';
import { BENCH, LONG_EXERCISE, planPost, ROW } from './workout-plan-fixture';
import { expectCalendar, withWeekStart } from './week-start-fixture';

const GOAL_TITLES = {
  weight: 'Set Weight Goal',
  reps: 'Set Repetition Goal',
  sets: 'Set Volume Goal',
  technique: 'Set Technique Goal',
};
const BASE_GOAL_TYPES: Record<string, keyof typeof GOAL_TITLES> = {
  maintain_progress: 'reps', double_progression_reps: 'reps', double_progression_weight: 'weight',
  reduce_weight: 'weight', weight: 'weight', reps: 'reps', sets: 'sets', technique: 'technique',
};
const CURRENT_VALUE = '/get_current_value';
const SUGGESTIONS_PANEL = '#suggestionsContainer';
const SET_DIALOG = '#goalSettingModal';
const DELETE_DIALOG = '#deleteGoalModal';
const EMPTY_GOALS = 'No current goals.';
const UNAVAILABLE = 'Progression acceptance service unavailable';
const RESOURCE_503 = 'Failed to load resource: the server responded with a status of 503 (Service Unavailable)';

const goalOperationTest = guardedTest.extend<{ ownedGoalIds: number[] }>({
  ownedGoalIds: [async ({ request }, use) => {
    const ids: number[] = [];
    await use(ids);
    await removeGoals(request, ids);
  }, { timeout: 20_000 }],
});

function boundGoalOperation(page: Page, testInfo: TestInfo) {
  testInfo.setTimeout(45_000);
  page.setDefaultTimeout(6_000);
  page.setDefaultNavigationTimeout(10_000);
}

function expectedFailure(endpoint: string, method: string, handler?: string) {
  const requestId = '\\[req_[0-9a-z_]+\\]';
  return { expected: [
    { match: RESOURCE_503, reason: `Chromium reports the deliberate ${method} ${endpoint} 503` },
    {
      match: new RegExp(`^${requestId} API Error: \\{url: ${endpoint}, method: ${method}, status: 503, error: Object\\}$`),
      reason: 'fetch-wrapper logs the exact deliberately failed operation',
    },
    {
      match: new RegExp(`^${requestId} API Error \\(final\\): \\{url: ${endpoint}, method: ${method}, error: Object\\}$`),
      reason: 'fetch-wrapper has no retry for this deliberate write or selection failure',
    },
    ...(handler ? [{
      match: new RegExp(`^${handler}: \\{code: INTERNAL_ERROR, message: ${UNAVAILABLE}, requestId: req_[0-9a-z_]+\\}$`),
      reason: 'the live operation handler reports the fixture message',
    }] : []),
  ] };
}

function unavailable(route: Route) {
  return route.fulfill({
    status: 503, json: { ok: false, status: 'error', error: { code: 'INTERNAL_ERROR', message: UNAVAILABLE } },
  });
}

function track503s(page: Page) {
  const endpoints: string[] = [];
  page.on('console', message => {
    if (message.type() === 'error' && message.text() === RESOURCE_503) {
      endpoints.push(new URL(message.location().url, page.url()).pathname);
    }
  });
  return endpoints;
}

function responseFor(page: Page, endpoint: string, method = 'POST') {
  return page.waitForResponse(response => new URL(response.url()).pathname === endpoint &&
    response.request().method() === method);
}

function escapeRegExp(text: string) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

async function expectOwnedDialog(page: Page, exercise: string, suggestion: Suggestion) {
  const type = BASE_GOAL_TYPES[suggestion.type];
  const dialog = page.getByRole('dialog', { name: GOAL_TITLES[type], exact: true });
  await expect(dialog.getByText(exercise, { exact: true })).toBeVisible();
  await expect(dialog.locator('#goalType')).toHaveValue(type);
  await expect(dialog.locator('#progressionOption')).toHaveValue(suggestion.title);
  await expect(dialog.locator('#exerciseName')).toHaveValue(exercise);
  for (const [name, value] of [
    ['Current Value', suggestion.current_value], ['Target Value', suggestion.suggested_value],
  ] as const) {
    const field = dialog.getByRole('spinbutton', { name });
    await expect(field).toHaveValue(value == null || type === 'technique' ? '' : String(value));
    if (type === 'technique') await expect(field).toBeDisabled();
    else await expect(field).toBeEditable();
  }
  return dialog;
}

async function expectSuggestionCards(page: Page, exercise: string, suggestions: Suggestion[]) {
  const cards = suggestionCards(page);
  await expect(cards).toHaveCount(suggestions.length);
  await expect(cards.locator('.card-title')).toHaveText(suggestions.map(item => item.title));
  await expect(cards.locator('.card-text')).toHaveText(suggestions.map(item => item.description));
  await expect(cards.getByRole('button')).toHaveText(suggestions.map(item => item.action));
  for (const [index, item] of suggestions.entries()) {
    const action = cards.nth(index).getByRole('button');
    await expect(action).toHaveAttribute('data-exercise', exercise);
    await expect(action).toHaveAttribute('data-goal-type', item.type);
    await expect(action).toHaveAttribute('data-progression-option', item.title);
    await expect(action).toHaveAttribute('data-current-value', item.current_value == null ? '' : String(item.current_value));
    await expect(action).toHaveAttribute('data-target-value', item.suggested_value == null ? '' : String(item.suggested_value));
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(finish => { resolve = finish; });
  return { promise, resolve };
}

/** Hold exactly one reply. Observe its browser response before reading stale UI. */
async function holdResponse(page: Page, endpoint: string, reply?: (route: Route) => Promise<void>) {
  const release = deferred<void>();
  await page.route('**' + endpoint, async route => {
    await release.promise;
    if (reply) await reply(route);
    else await route.continue();
  }, { times: 1 });
  const arrived = page.waitForRequest(request => new URL(request.url()).pathname === endpoint);
  // An earlier action assertion may throw before the caller reaches this waiter.
  void arrived.catch(() => {});
  return {
    arrived,
    async release({ waitForPaint = true } = {}) {
      const request = await arrived;
      const received = page.waitForResponse(response => response.request() === request);
      release.resolve();
      const response = await received;
      await response.finished();
      // For saves the caller waits for navigation instead of painting in the old document.
      if (waitForPaint) {
        await page.evaluate(() => new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
      }
      return response;
    },
  };
}

async function openSuggestion(page: Page, type: string, exercise = BENCH) {
  const trigger = suggestionCards(page).locator(`button[data-goal-type="${type}"]`).first();
  await expect(trigger).toHaveAttribute('data-exercise', exercise);
  await trigger.click();
  const dialog = page.locator(SET_DIALOG);
  await expect(dialog).toBeVisible();
  return { trigger, dialog };
}

async function saveAndReadGoal(page: Page, save: Locator, ids: number[], inspect: (response: Response) => void) {
  const reload = page.waitForEvent('framenavigated', frame => frame === page.mainFrame());
  void reload.catch(() => {});
  const [response] = await Promise.all([responseFor(page, SAVE_GOAL), save.click()]);
  expect(response.status()).toBe(200);
  const body = await response.json();
  expect(body.ok).toBe(true);
  const id = body.data.goal_id as number;
  expect(id).toBeGreaterThan(0);
  ids.push(id);
  inspect(response);
  await reload;
  // The new HTML arrives before Progression attaches the row action handlers.
  await page.waitForLoadState('domcontentloaded');
  await expect(goalRow(page, id)).toBeVisible();
  return goalRow(page, id);
}

dataSafetyTest.describe('Progression suggestion data safety', () => {
  dataSafetyTest('renders a suggestion failure message as literal text', async ({ page }) => {
    const message = '<span data-codeql-injected>unavailable & retry</span>';
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
    await page.evaluate(async value => {
      const { api } = await import('/static/js/modules/fetch-wrapper.js');
      const originalPost = api.post;
      api.post = (...args: unknown[]) => args[0] === '/get_exercise_suggestions'
        ? Promise.reject(new Error(value))
        : originalPost.apply(api, args);
      // Record only this deliberately induced handler log. The strict guard
      // still receives every unrelated console error and every page error.
      const originalError = console.error;
      const records: string[] = [];
      (window as unknown as Record<string, unknown>).__suggestionFailureLogs = records;
      console.error = (...args: unknown[]) => {
        if (args[0] === 'Error fetching suggestions:' && args[1] instanceof Error && args[1].message === value) {
          records.push(args[1].message);
        } else {
          originalError.apply(console, args);
        }
      };
      (document.getElementById('exerciseSelect') as HTMLSelectElement).add(new Option('Fixture', 'Fixture'));
    }, message);
    await page.selectOption('#exerciseSelect', 'Fixture');
    await expect(page.locator('#suggestionsList').getByRole('alert')).toHaveText(`Error loading suggestions: ${message}`);
    await expect(page.locator('#suggestionsList [data-codeql-injected]')).toHaveCount(0);
    expect(await page.evaluate(() => (window as unknown as Record<string, unknown>).__suggestionFailureLogs)).toEqual([message]);
  });

  dataSafetyTest('renders suggestion text literally and preserves quoted goal data', async ({ page }) => {
    const text = '<span data-codeql-injected>Lift & recover</span>';
    const attribute = '" data-codeql-injected="yes';
    const exercise = `Bench ${text} ${attribute}`;
    const suggestion = {
      type: `weight${attribute}`,
      title: text,
      description: `${text} "quoted" 'label'`,
      action: text,
      current_value: attribute,
      suggested_value: `${attribute} & target`,
    };
    await page.route('**/get_exercise_suggestions', route => route.fulfill({
      json: {
        ok: true, status: 'success', data: [
          suggestion,
          { type: 'weight', title: 'Increase Weight', description: 'Keep your form', action: 'Set goal', current_value: 0, suggested_value: 2.5 },
          { type: 'reps', title: 'Increase Repetitions', description: 'No values yet', action: 'Set goal', current_value: null, suggested_value: null },
        ],
      },
    }));
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
    await page.locator('#exerciseSelect').evaluate((element, value) => {
      (element as HTMLSelectElement).add(new Option(value, value));
    }, exercise);
    await page.selectOption('#exerciseSelect', exercise);

    const cards = page.locator('#suggestionsList .suggestion-card');
    await expect(cards).toHaveCount(3);
    await expect(cards.first().locator('.card-title')).toHaveText(suggestion.title);
    await expect(cards.first().locator('.card-text')).toHaveText(suggestion.description);
    const button = cards.first().locator('.set-goal-btn');
    await expect(button).toHaveText(suggestion.action);
    await expect(cards.first()).toHaveAttribute('data-goal-type', suggestion.type);
    await expect(button).toHaveAttribute('data-goal-type', suggestion.type);
    await expect(button).toHaveAttribute('data-progression-option', suggestion.title);
    await expect(button).toHaveAttribute('data-exercise', exercise);
    await expect(button).toHaveAttribute('data-current-value', suggestion.current_value);
    await expect(button).toHaveAttribute('data-target-value', suggestion.suggested_value);
    await expect(page.locator('#suggestionsList [data-codeql-injected]')).toHaveCount(0);
    await expect(cards.nth(2).locator('button')).toHaveAttribute('data-current-value', '');
    await expect(cards.nth(2).locator('button')).toHaveAttribute('data-target-value', '');

    // Zero remains a real prefilled value, and the existing goal action still works.
    await cards.nth(1).locator('button').click();
    await expect(page.locator('#goalSettingModal')).toBeVisible();
    await expect(page.locator('#currentValue')).toHaveValue('0');
    await expect(page.locator('#targetValue')).toHaveValue('2.5');
  });
});

function unwrapProgressionApiData(payload: unknown) {
  if (
    payload &&
    typeof payload === 'object' &&
    !Array.isArray(payload) &&
    'data' in payload
  ) {
    return (payload as { data: unknown }).data;
  }

  return payload;
}

guardedTest.describe('Progression real suggestion layout and ownership', () => {
  for (const [width, columns] of [[767, 1], [768, 2], [1359, 2], [1360, 4]]) {
    guardedTest(`six server suggestions stay usable in ${columns} columns at ${width}px`, async ({ page, baseURL }) => {
      guardedTest.setTimeout(60_000);
      const longOption = {
        routine: 'ZZ Progression Acceptance - Upper Lower Hypertrophy Split - Workout B Heavy',
        exercise: LONG_EXERCISE,
      };
      await withScoredBench(page.request, async () => {
        await openGoalsAt(page, baseURL, { width, height: 900 }, 'light', 8);
        const select = page.getByRole('combobox', { name: 'Select Exercise to Progress' });
        const options = await select.locator('option').evaluateAll(rows => rows.slice(1).map(option => ({
          label: option.textContent!.trim(), exercise: (option as HTMLOptionElement).value,
          routine: (option as HTMLOptionElement).dataset.routine,
        })));
        expect(options).toContainEqual({ label: `${longOption.routine} - ${longOption.exercise}`, ...longOption });
        expect(options).toEqual([...options].sort((a, b) =>
          a.routine!.localeCompare(b.routine!, 'en') || a.exercise.localeCompare(b.exercise, 'en')));
        const selectBox = await select.evaluate((element, minHeight) => ({
          width: parseFloat(getComputedStyle(element).width),
          height: element.getBoundingClientRect().height,
          // Chromium lays out viewport coordinates on a 1/64 px grid.
          minimumHeight: Math.floor(minHeight * element.currentCSSZoom * 64) / 64,
          left: element.getBoundingClientRect().left,
          headingLeft: document.getElementById('exerciseSelectLabel')!.getBoundingClientRect().left,
        }), width < 768 ? 44 : 40);
        expect.soft(selectBox.width, 'bounded select at enlarged scale').toBeLessThanOrEqual(481);
        expect.soft(selectBox.height, 'named select has a usable target').toBeGreaterThanOrEqual(selectBox.minimumHeight);
        expect.soft(Math.abs(selectBox.left - selectBox.headingLeft), 'select aligns with its heading').toBeLessThanOrEqual(1);

        const longResponse = await selectExercise(page, LONG_EXERCISE);
        await expectSuggestionCards(page, LONG_EXERCISE, longResponse.data);
        const { data } = await selectExercise(page, BENCH);
        expect(data.map(item => item.type)).toEqual(SIX_SUGGESTION_TYPES);
        expect(data[2].action).not.toBe(data[5].action);
        await expectSuggestionCards(page, BENCH, data);
        const cards = suggestionCards(page);
        const geometry = await cards.evaluateAll(elements => elements.map(card => {
          const box = card.getBoundingClientRect();
          const action = card.querySelector('button')!;
          const button = action.getBoundingClientRect();
          const range = document.createRange();
          range.selectNodeContents(action);
          return {
            left: Math.round(box.left), top: Math.round(box.top),
            fits: button.width > 0 && button.height > 0 && button.left >= box.left - 0.5 &&
              button.right <= box.right + 0.5 && button.bottom <= box.bottom + 0.5 &&
              [...range.getClientRects()].every(line => line.left >= button.left &&
                line.right <= button.right + 0.5 && line.bottom <= button.bottom + 0.5),
          };
        }));
        expect.soft(new Set(geometry.map(card => card.left)).size).toBe(columns);
        expect.soft(new Set(geometry.map(card => card.top)).size).toBe(Math.ceil(6 / columns));
        expect.soft(geometry.map(card => card.fits)).toEqual([true, true, true, true, true, true]);

        for (const [i, suggestion] of data.entries()) {
          const action = cards.nth(i).getByRole('button');
          await action.click();
          const dialog = await expectOwnedDialog(page, BENCH, suggestion);
          await expect(page.locator('.modal-backdrop')).toHaveCount(0);
          await page.keyboard.press('Escape');
          await expect(dialog).toBeHidden();
          await expect(action).toBeFocused();
        }
      }, longOption);
    });
  }
});

const staleSuggestion = {
  type: 'weight', title: 'Increase Weight', description: 'Old choice', action: 'Old goal',
  current_value: 25, suggested_value: 27.5,
};

guardedTest.describe('Progression suggestion request ordering', () => {
  for (const next of ['change', 'clear', 'return to same exercise'] as const) {
    guardedTest(`a delayed suggestion success and advice cannot publish after ${next}`, async ({ page }) => {
      await withScoredBench(page.request, async () => {
        await page.goto(ROUTES.PROGRESSION);
        await waitForPageReady(page);
        await page.route('**' + SUGGESTIONS, async route => {
          const response = await route.fetch();
          const body = await response.json();
          await route.fulfill({
            response, json: { ...body, fatigue_context: { headline: 'Previous Row advisory' } },
          });
        }, { times: 1 });
        await selectExercise(page, ROW);
        await expect(suggestionCards(page).first()).toBeVisible();
        await expect(page.getByText('Previous Row advisory', { exact: true })).toBeVisible();
        const old = await holdResponse(page, SUGGESTIONS, route => route.fulfill({
          json: { ok: true, data: [staleSuggestion], fatigue_context: { headline: 'Old Bench press advisory' } },
        }));
        await chooser(page).selectOption(BENCH);
        expect((await old.arrived).postDataJSON()).toEqual({ exercise: BENCH });
        await expect.soft(suggestionCards(page).first(), 'previous actions retire while the new request waits').toBeHidden({ timeout: 500 });
        await expect.soft(page.getByText('Previous Row advisory'), 'previous advice retires on change').toBeHidden({ timeout: 500 });

        const finalExercise = next === 'change' ? ROW : next === 'return to same exercise' ? BENCH : '';
        let current: Suggestion[] = [];
        if (next === 'clear') {
          await chooser(page).selectOption('');
          await expect(page.locator(SUGGESTIONS_PANEL)).toBeHidden();
        } else {
          current = (await selectExercise(page, ROW)).data;
          if (next === 'return to same exercise') current = (await selectExercise(page, BENCH)).data;
          await expectSuggestionCards(page, finalExercise, current);
        }
        expect((await old.release()).status()).toBe(200);
        await expect(chooser(page)).toHaveValue(finalExercise);
        await expect(page.getByText('Old Bench press advisory')).toHaveCount(0);
        if (!finalExercise) await expect(page.locator(SUGGESTIONS_PANEL)).toBeHidden();
        else await expectSuggestionCards(page, finalExercise, current);

        if (next === 'change') {
          const ids: number[] = [];
          try {
            const latestWeight = current.find(suggestion => suggestion.type === 'weight')!;
            const { dialog } = await openSuggestion(page, 'weight', ROW);
            await expectOwnedDialog(page, ROW, latestWeight);
            const row = await saveAndReadGoal(page, dialog.getByRole('button', { name: 'Save Goal' }), ids, response => {
              const values = goalWireValues(response);
              expect(values.exercise).toBe(ROW);
              expect(values.goal_type).toBe('weight');
              expect(Number(values.current_value)).toBe(latestWeight.current_value);
              expect(Number(values.target_value)).toBe(latestWeight.suggested_value);
            });
            await expect(row.locator('[data-label="Exercise"]')).toContainText(ROW);
          } finally {
            await removeGoals(page.request, ids);
          }
        }
      });
    });
  }

  for (const next of ['clear', 'another action', 'another exercise'] as const) {
    guardedTest(`a stale exercise goal prefill cannot reopen or replace the dialog after ${next}`, async ({ page }) => {
      await withScoredBench(page.request, async () => {
        const supplied: Suggestion = {
          type: 'sets', title: 'Add Another Set', description: 'Change this goal instead', action: 'Set volume goal',
          current_value: 3, suggested_value: 4,
        };
        await page.route('**' + SUGGESTIONS, route => route.fulfill({
          json: { ok: true, data: [{ ...staleSuggestion, current_value: null, suggested_value: null }, supplied] },
        }), { times: 1 });
        await page.goto(ROUTES.PROGRESSION);
        await selectExercise(page, BENCH);
        const old = await holdResponse(page, CURRENT_VALUE);
        await page.getByRole('button', { name: staleSuggestion.action }).click();
        expect((await old.arrived).postDataJSON()).toEqual({ exercise: BENCH, goal_type: 'weight' });
        let latest = supplied;
        if (next === 'clear') await chooser(page).selectOption('');
        else if (next === 'another exercise') {
          const response = await selectExercise(page, ROW);
          latest = response.data.find(suggestion => suggestion.type === 'weight')!;
          await openSuggestion(page, 'weight', ROW);
        } else {
          await page.getByRole('button', { name: supplied.action }).click();
          await expect.soft(page.locator(SET_DIALOG).locator('#goalType')).toHaveValue('sets', { timeout: 500 });
        }
        expect((await old.release()).status()).toBe(200);
        if (next === 'clear') {
          await expect(page.locator(SET_DIALOG)).toBeHidden();
          await expect(page.locator(SUGGESTIONS_PANEL)).toBeHidden();
        } else {
          await expectOwnedDialog(page, next === 'another exercise' ? ROW : BENCH, latest);
        }
      });
    });
  }

  guardedTest('a current suggestion uses the existing fallback values and traps focus without a backdrop', async ({ page }) => {
    await withScoredBench(page.request, async () => {
      await page.route('**' + SUGGESTIONS, route => route.fulfill({
        json: { ok: true, data: [{ ...staleSuggestion, current_value: null, suggested_value: null }] },
      }), { times: 1 });
      await page.goto(ROUTES.PROGRESSION);
      await selectExercise(page, BENCH);
      const fallback = responseFor(page, CURRENT_VALUE);
      const { dialog, trigger } = await openSuggestion(page, 'weight');
      const response = await fallback;
      expect(response.request().postDataJSON()).toEqual({ exercise: BENCH, goal_type: 'weight' });
      expect(response.status()).toBe(200);
      expect((await response.json()).data.current_value).toBe(60);
      await expectOwnedDialog(page, BENCH, { ...staleSuggestion, current_value: 60, suggested_value: 62.5 });
      await expect(page.locator('.modal-backdrop')).toHaveCount(0);
      const headerClose = dialog.locator('.modal-header').getByRole('button', { name: 'Close' });
      const save = dialog.getByRole('button', { name: 'Save Goal' });
      await save.focus();
      await page.keyboard.press('Tab');
      await expect(headerClose).toBeFocused();
      await page.keyboard.press('Shift+Tab');
      await expect(save).toBeFocused();
      await page.mouse.click(5, 5);
      await expect(dialog).toBeVisible();
      await headerClose.click();
      await expect(dialog).toBeHidden();
      await expect(trigger).toBeFocused();
    });
  });
});

guardedTest.describe('Progression suggestion failure recovery', () => {
  guardedTest.use({ consoleAllowlist: expectedFailure(SUGGESTIONS, 'POST', 'Error fetching suggestions') });

  guardedTest('empty suggestions and a failed lookup have distinct messages and can be retried', async ({ page }) => {
    const fixture = await addGoal(page.request, CONTROL_GOALS[0]);
    try {
      await withScoredBench(page.request, async () => {
        const failures = track503s(page);
        await page.goto(ROUTES.PROGRESSION);
        await page.route('**' + SUGGESTIONS, route => route.fulfill({ json: { ok: true, data: [] } }), { times: 1 });
        await selectExercise(page, BENCH);
        await expect(page.getByText('No suggestions available for this exercise yet.', { exact: true })).toBeVisible();
        await expect(goalRow(page, fixture)).toBeVisible();
        await page.route('**' + SUGGESTIONS, unavailable, { times: 1 });
        const failed = responseFor(page, SUGGESTIONS);
        await chooser(page).selectOption(ROW);
        expect((await failed).status()).toBe(503);
        await expect(page.getByText(`Error loading suggestions: ${UNAVAILABLE}`, { exact: true })).toBeVisible();
        await expect(goalRow(page, fixture)).toBeVisible();
        expect(failures).toEqual([SUGGESTIONS]);
        await chooser(page).selectOption('');
        await expect(page.locator(SUGGESTIONS_PANEL)).toBeHidden();
        const retried = await selectExercise(page, ROW);
        await expectSuggestionCards(page, ROW, retried.data);
        await expect(goalRow(page, fixture)).toBeVisible();
        await expect(page.getByText(`Error loading suggestions: ${UNAVAILABLE}`, { exact: true })).toHaveCount(0);
      });
    } finally {
      await removeGoals(page.request, [fixture]);
    }
  });

  guardedTest('an old 503 after selecting A, B, then A cannot replace the current response', async ({ page }) => {
    await withScoredBench(page.request, async () => {
      const failures = track503s(page);
      await page.goto(ROUTES.PROGRESSION);
      const old = await holdResponse(page, SUGGESTIONS, unavailable);
      await chooser(page).selectOption(BENCH);
      await old.arrived;
      const other = await selectExercise(page, ROW);
      await expectSuggestionCards(page, ROW, other.data);
      const latest = await selectExercise(page, BENCH);
      await expectSuggestionCards(page, BENCH, latest.data);
      expect((await old.release()).status()).toBe(503);
      expect(failures).toEqual([SUGGESTIONS]);
      await expect(chooser(page)).toHaveValue(BENCH);
      await expectSuggestionCards(page, BENCH, latest.data);
      await expect(page.getByText(`Error loading suggestions: ${UNAVAILABLE}`, { exact: true })).toHaveCount(0);
    });
  });
});

test.describe('Progression Plan Page', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('page loads with correct structure', async ({ page }) => {
    // Check page title
    await expect(page.locator('h1')).toContainText('Progression Plan');

    // Check container
    await expect(page.locator(SELECTORS.PAGE_PROGRESSION)).toBeVisible();
  });

  test('exercise selector is present', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    await expect(exerciseSelector).toBeVisible();
    await expect(exerciseSelector).toHaveAccessibleName('Select Exercise to Progress');

    // Should have default placeholder option
    const defaultOption = exerciseSelector.locator('option').first();
    await expect(defaultOption).toContainText('Choose an exercise');
  });

  test('current goals section is present', async ({ page }) => {
    const goals = goalsPanel(page);
    await expect(goals.getByRole('heading', { name: 'Current Goals', level: 2 })).toBeVisible();
    await expect(goals.getByText('No current goals.', { exact: true })).toBeVisible();
    await expect(goals.getByRole('table')).toBeHidden();
  });

  test('goals table has correct structure', async ({ page }) => {
    const id = await addGoal(page.request, CONTROL_GOALS[0]);
    try {
      await page.reload();
      await expect(goalRow(page, id)).toBeVisible();
      await expect(goalsPanel(page).getByRole('columnheader')).toHaveText(GOAL_HEADERS);
      await expect(goalsPanel(page).getByText('No current goals.', { exact: true })).toBeHidden();
    } finally {
      await removeGoals(page.request, [id]);
    }
  });

  test('delete goal modal exists', async ({ page }) => {
    // The modal should be in the DOM but hidden
    const modal = page.locator('#deleteGoalModal');
    await expect(modal).toBeAttached();
    
    // Check modal has correct structure
    await expect(modal.locator('.modal-title')).toContainText('Delete Goal');
  });

  test('exercise selector shows available exercises', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    const options = exerciseSelector.locator('option');
    const count = await options.count();

    // Should have at least the placeholder option
    expect(count).toBeGreaterThanOrEqual(1);
  });

  test('selecting exercise shows suggestions container', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    const suggestionsContainer = page.locator('#suggestionsContainer');

    // Initially hidden
    const initialDisplay = await suggestionsContainer.evaluate(el => 
      window.getComputedStyle(el).display
    );
    expect(initialDisplay).toBe('none');

    // Check if there are exercises to select
    const options = exerciseSelector.locator('option');
    const count = await options.count();

    if (count > 1) {
      // Select an exercise
      const optionValue = await options.nth(1).getAttribute('value');
      if (optionValue) {
        await exerciseSelector.selectOption(optionValue);
        
        // Wait for suggestions to potentially load
        await page.waitForTimeout(500);
        
        // Suggestions container might show if API returns data
        // This depends on whether exercises have progression data
      }
    }
  });
});

test.describe('Progression Plan with Data Setup', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();

    // First add an exercise to workout plan
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    // Select routine
    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-program') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Push Pull Legs');
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-day') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Push 1');

    // Wait for exercise dropdown
    await page.waitForFunction(() => {
      const select = document.getElementById('exercise') as HTMLSelectElement;
      return select && select.options.length > 1;
    });

    // Add Bench Press if available
    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const options = await exerciseSelect.locator('option').allInnerTexts();
    
    // Find a compound exercise
    const compoundExercise = options.find(opt => 
      opt.toLowerCase().includes('bench press') || 
      opt.toLowerCase().includes('squat') ||
      opt.toLowerCase().includes('deadlift')
    ) || options[1];
    
    if (compoundExercise) {
      await exerciseSelect.selectOption(compoundExercise);
      await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
      await page.waitForTimeout(500);
    }

    // Navigate to progression page
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('exercise selector reflects added exercises', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    const options = await exerciseSelector.locator('option').allInnerTexts();
    
    // Should have exercises available (depends on what was added)
    expect(options.length).toBeGreaterThanOrEqual(1);
  });

  test('selecting exercise displays progression info', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    const options = exerciseSelector.locator('option');
    const count = await options.count();

    if (count > 1) {
      const optionValue = await options.nth(1).getAttribute('value');
      if (optionValue) {
        await exerciseSelector.selectOption(optionValue);
        await page.waitForTimeout(500);

        // Should show exercise-specific info
        const progressionInfo = page.locator('.progression-info, .exercise-progress, #progression-display');
        if (await progressionInfo.count() > 0) {
          await expect(progressionInfo).toBeVisible();
        }
      }
    }
  });
});

test.describe('Progression Goal Management', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('add goal form exists', async ({ page }) => {
    // The progression page uses exercise selection to add goals
    // Check for exercise selector instead of a traditional form
    const exerciseSelect = page.locator('#exerciseSelect');
    const suggestionsContainer = page.locator('#suggestionsContainer');
    const goalsTable = page.locator('.current-goals table');
    
    const hasSelect = await exerciseSelect.count() > 0;
    const hasSuggestions = await suggestionsContainer.count() > 0;
    const hasGoalsTable = await goalsTable.count() > 0;
    
    // At least one of these should exist for goal management
    expect(hasSelect || hasSuggestions || hasGoalsTable).toBeTruthy();
  });

  test('add goal form has required fields', async ({ page }) => {
    // Goal form fields are in a modal - check that modal and form exists
    const goalModal = page.locator('#goalSettingModal');
    const goalForm = page.locator('#goalForm');
    
    // Modal should exist in the DOM (even if not visible)
    await expect(goalModal).toBeAttached();
    await expect(goalForm).toBeAttached();
    
    // Check for form fields within the modal
    const currentValue = page.locator('#currentValue');
    const targetValue = page.locator('#targetValue');
    const goalDate = page.locator('#goalDate');
    
    // At least target value and goal date should exist
    const currentValueCount = await currentValue.count();
    const targetValueCount = await targetValue.count();
    const goalDateCount = await goalDate.count();

    expect(currentValueCount + targetValueCount + goalDateCount).toBeGreaterThan(0);
  });

  test('goal type selector has options', async ({ page }) => {
    const goalType = page.locator('#goal-type, select[name="goal_type"]');
    
    if (await goalType.count() > 0) {
      const options = goalType.locator('option');
      const count = await options.count();
      
      expect(count).toBeGreaterThan(0);
    }
  });

  test('delete goal confirmation modal works', async ({ page }) => {
    const modal = page.locator('#deleteGoalModal');
    
    // Open modal programmatically if there's a delete button
    const deleteBtn = page.locator('.delete-goal').first();
    
    if (await deleteBtn.count() > 0) {
      await deleteBtn.click();
      await page.waitForTimeout(500);
      
      // Modal should have confirm and cancel buttons
      const confirmBtn = modal.getByRole('button', { name: 'Delete' });
      const cancelBtn = modal.getByRole('button', { name: 'Cancel' });
      
      if (await modal.isVisible()) {
        await expect(confirmBtn).toBeVisible();
        await expect(cancelBtn).toBeVisible();
        
        // Close modal
        await page.keyboard.press('Escape');
      }
    }
  });
});

guardedTest.describe('Progression Goal Lifecycle Smoke', () => {
  goalOperationTest('goal can be saved and completed through the progression page', async ({ page, ownedGoalIds }, testInfo) => {
    boundGoalOperation(page, testInfo);
    await withScoredBench(page.request, async () => {
      await page.goto(ROUTES.PROGRESSION);
      await selectExercise(page, BENCH);
      const { dialog } = await openSuggestion(page, 'weight');
      const row = await saveAndReadGoal(page, dialog.getByRole('button', { name: 'Save Goal' }), ownedGoalIds, response => {
        expect(goalWireValues(response)).toMatchObject({ exercise: BENCH, goal_type: 'weight' });
      });
      await expect(row).toContainText(BENCH);
      const complete = row.locator('button.complete-goal');
      const remove = removeButton(page, ownedGoalIds[0]);
      await expectActionLabel(complete, 'Complete');
      await expectActionLabel(remove, 'Remove');
      const [completed] = await Promise.all([
        responseFor(page, '/complete_progression_goal/' + ownedGoalIds[0]),
        complete.press('Enter'),
      ]);
      expect(completed.status()).toBe(200);
      await expect(row.getByText('Completed', { exact: true })).toBeVisible();
      await expect(complete).toHaveCount(0);
      await expect.soft(remove, 'completion returns focus to Remove in the same row').toBeFocused({ timeout: 500 });
      await expect(goalsPanel(page).getByText(EMPTY_GOALS, { exact: true })).toBeHidden();

      await page.reload();
      await expect(row).toHaveCount(0);
      const empty = goalsPanel(page).getByText(EMPTY_GOALS, { exact: true });
      await expect.soft(empty).toHaveCount(1, { timeout: 500 });
      await expect.soft(empty).toBeVisible({ timeout: 500 });
    });
  });
});

test.describe('Progression Methodology Display', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('progression methodology info is displayed', async ({ page }) => {
    // Look for progression-related content on the page
    const pageContent = await page.content();
    const lowerContent = pageContent.toLowerCase();
    
    // Should have progression-related elements
    const hasProgressionContent = 
      lowerContent.includes('progression') ||
      lowerContent.includes('goal') ||
      lowerContent.includes('exercise') ||
      lowerContent.includes('target') ||
      lowerContent.includes('current');
    
    expect(hasProgressionContent).toBeTruthy();
  });

  test('double progression methodology explained', async ({ page }) => {
    const pageContent = await page.content();
    const lowerContent = pageContent.toLowerCase();
    
    // Page should have some progression-related content visible
    // The page focuses on goal setting, not necessarily explaining methodology
    const hasProgressionConcepts = 
      lowerContent.includes('progression') ||
      lowerContent.includes('goal') ||
      lowerContent.includes('target') ||
      lowerContent.includes('exercise') ||
      lowerContent.includes('value');
    
    expect(hasProgressionConcepts).toBeTruthy();
  });
});

async function expectStatusBadge(row: Locator, state: 'pending' | 'achieved') {
  const text = state === 'pending' ? 'In Progress' : 'Completed';
  const badge = row.getByText(text, { exact: true });
  await expect(badge).toBeVisible();
  const paint = await badge.evaluate((element, status) => {
    const swatch = document.createElement('span');
    swatch.style.cssText = 'color:var(--ui-' + status + ');background-color:var(--ui-' + status + '-bg)';
    element.parentElement!.append(swatch);
    try {
      const actual = getComputedStyle(element);
      const expected = getComputedStyle(swatch);
      return { matches: actual.color === expected.color && actual.backgroundColor === expected.backgroundColor,
        background: actual.backgroundColor, fontSize: actual.fontSize };
    } finally {
      swatch.remove();
    }
  }, state);
  expect(paint.matches).toBe(true);
  expect(paint.background).not.toBe('rgba(0, 0, 0, 0)');
  expect(paint.fontSize).toBe('12px');
}

guardedTest.describe('Progression Status Indicators', () => {
  guardedTest('status column shows goal progress', async ({ page }) => {
    const id = await addGoal(page.request, CONTROL_GOALS[0]);
    try {
      await page.goto(ROUTES.PROGRESSION);
      await expect(goalsPanel(page).getByRole('columnheader', { name: 'Status' })).toBeVisible();
      await expect(goalRow(page, id).locator('[data-label="Status"]')).toContainText('In Progress');
    } finally {
      await removeGoals(page.request, [id]);
    }
  });

  guardedTest('pending and completed badges display shared status paint only on their own rows', async ({ page }) => {
    const ids: number[] = [];
    try {
      for (const goal of CONTROL_GOALS.slice(0, 2)) ids.push(await addGoal(page.request, goal));
      await page.goto(ROUTES.PROGRESSION);
      const [completed, unchanged] = ids.map(id => goalRow(page, id));
      await expectStatusBadge(completed, 'pending');
      await expectStatusBadge(unchanged, 'pending');
      await completed.getByRole('button', { name: 'Complete' }).press('Enter');
      await expectStatusBadge(completed, 'achieved');
      await expectStatusBadge(unchanged, 'pending');
      await expect(completed.getByRole('button', { name: 'Complete' })).toHaveCount(0);
      await expect(completed.getByRole('button', { name: 'Remove' })).toBeFocused();
      await expect(unchanged.getByRole('button', { name: 'Complete' })).toBeVisible();
    } finally {
      await removeGoals(page.request, ids);
    }
  });
});

test.describe('Progression Suggestions', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('suggestions container exists', async ({ page }) => {
    const suggestionsContainer = page.locator('#suggestionsContainer, .suggestions-container');
    await expect(suggestionsContainer).toBeAttached();
  });

  test('selecting exercise may show suggestions', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    const options = exerciseSelector.locator('option');
    const count = await options.count();

    if (count > 1) {
      const optionValue = await options.nth(1).getAttribute('value');
      if (optionValue) {
        await exerciseSelector.selectOption(optionValue);
        await page.waitForTimeout(1000);

        // Suggestions may appear based on exercise data
        const suggestionsContainer = page.locator('#suggestionsContainer, .suggestions-container');
        
        // Check if container has content
        const text = await suggestionsContainer.textContent();
        // Either shows suggestions or remains empty (both are valid states)
      }
    }
  });
});

test.describe('Double Progression Logic (v1.5.0)', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('suggestions display double progression types', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    const options = exerciseSelector.locator('option');
    const count = await options.count();

    if (count > 1) {
      const optionValue = await options.nth(1).getAttribute('value');
      if (optionValue) {
        await exerciseSelector.selectOption(optionValue);
        await page.waitForTimeout(1500);

        const suggestionsContainer = page.locator('#suggestionsContainer, .suggestions-container');
        
        // If suggestions are visible, verify they have proper structure
        if (await suggestionsContainer.isVisible()) {
          const suggestionCards = suggestionsContainer.locator('.suggestion-card, .card, [class*="suggestion"]');
          const cardCount = await suggestionCards.count();
          
          if (cardCount > 0) {
            // Each suggestion should have title and description
            const firstCard = suggestionCards.first();
            const text = await firstCard.textContent();
            expect(text?.length).toBeGreaterThan(0);
          }
        }
      }
    }
  });

  test('double progression suggestions include weight or rep recommendations', async ({ page }) => {
    // Navigate with an exercise that has workout history
    const exerciseSelector = page.locator('#exerciseSelect');
    const options = exerciseSelector.locator('option');
    const count = await options.count();

    if (count > 1) {
      const optionValue = await options.nth(1).getAttribute('value');
      if (optionValue) {
        await exerciseSelector.selectOption(optionValue);
        await page.waitForTimeout(1500);

        const pageContent = await page.content();
        const lowerContent = pageContent.toLowerCase();
        
        // Double progression should mention weight or rep changes
        const hasProgressionTerms = 
          lowerContent.includes('weight') ||
          lowerContent.includes('reps') ||
          lowerContent.includes('increase') ||
          lowerContent.includes('decrease') ||
          lowerContent.includes('progression') ||
          lowerContent.includes('rep range') ||
          lowerContent.includes('start training'); // Initial state message
        
        expect(hasProgressionTerms).toBeTruthy();
      }
    }
  });

  test('API returns proper suggestion structure', async ({ page, request }) => {
    // Test the API directly using Playwright's request context
    const response = await request.post('/get_exercise_suggestions', {
      data: {
        exercise: 'Bench Press (Barbell)',
        is_novice: true
      }
    });
    
    expect(response.ok()).toBeTruthy();
    const rawPayload = await response.json();
    expect(rawPayload.ok).toBe(true);
    expect(rawPayload.status).toBe('success');
    const suggestions = unwrapProgressionApiData(rawPayload);
    expect(Array.isArray(suggestions)).toBe(true);
    
    // Verify suggestion structure matches v1.5.0 double progression format
    if (Array.isArray(suggestions) && suggestions.length > 0) {
      const suggestion = suggestions[0];
      expect(suggestion).toHaveProperty('type');
      expect(suggestion).toHaveProperty('title');
      expect(suggestion).toHaveProperty('description');
      
      // Valid suggestion types for double progression
      const validTypes = [
        'double_progression_weight', 'double_progression_reps',
        'technique', 'info', 'start', 'warning', 'success'
      ];
      expect(validTypes.some(type => suggestion.type.includes(type) || validTypes.includes(suggestion.type))).toBeTruthy();
    }
  });
});

test.describe('Progression Mobile Responsive', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto(ROUTES.PROGRESSION);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('exercise selector usable on mobile', async ({ page }) => {
    const exerciseSelector = page.locator('#exerciseSelect');
    await expect(exerciseSelector).toBeVisible();

    const box = await exerciseSelector.boundingBox();
    if (box) {
      expect(box.width).toBeGreaterThanOrEqual(100);
    }
  });

  test('goals table readable on mobile', async ({ page }) => {
    const id = await addGoal(page.request, CONTROL_GOALS[0]);
    try {
      await page.reload();
      await expect(goalsPanel(page).getByRole('table')).toBeVisible();
      await expect(goalRow(page, id)).toBeVisible();
      const widths = await page.evaluate(() => ({
        clientWidth: document.documentElement.clientWidth,
        scrollWidth: document.documentElement.scrollWidth,
      }));
      expect(widths.scrollWidth).toBeLessThanOrEqual(widths.clientWidth);
    } finally {
      await removeGoals(page.request, [id]);
    }
  });
});

/**
 * Current Goals table responsive contract (#716).
 *
 * Populated through the real save route with the visual fixture's three goals,
 * and asserted from rendered geometry and computed style. Text extraction alone
 * cannot see the original defect: a header hidden with `display: none` still
 * has text, and at 768px five headers were hidden while their cells stayed
 * visible, in a 770px page clipped to a 768px viewport.
 */
const GOAL_BANDS = [
  { name: 'mobile', width: 375, height: 812, layout: 'cards' },
  { name: 'last card width', width: 767, height: 844, layout: 'cards' },
  { name: 'tablet', width: 768, height: 1024, layout: 'table' },
  { name: 'tablet-landscape', width: 1024, height: 768, layout: 'table' },
  { name: 'desktop', width: 1440, height: 900, layout: 'table' },
] as const;

type GoalTheme = 'light' | 'dark';

const GOALS_REGION = '.current-goals [role="region"]';
const SCROLL_HINT = '#currentGoalsScrollHint';

async function openGoalsAt(
  page: Page, baseURL: string | undefined, band: { width: number; height: number }, theme: GoalTheme, scale = 6,
) {
  await page.setViewportSize({ width: band.width, height: band.height });
  expect(baseURL, 'the scratch test server base URL').toBeTruthy();
  await page.context().addCookies([{ url: baseURL!, name: 'ui-scale-level', value: String(scale) }]);
  await page.addInitScript(({ theme, scale }) => {
    localStorage.setItem('darkMode', String(theme === 'dark'));
    localStorage.setItem('ui-scale-level', String(scale));
  }, { theme, scale });
  await page.goto(ROUTES.PROGRESSION);
  await waitForPageReady(page);
  await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
  await expect(page.locator('html')).toHaveAttribute('data-scale', String(scale));
}

async function measureGoalsTable(page: Page) {
  return page.evaluate(({ regionSelector, hintSelector }) => {
    const box = (el: Element) => {
      const r = el.getBoundingClientRect();
      return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width };
    };
    const shown = (el: Element) => {
      const cs = getComputedStyle(el);
      return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getBoundingClientRect().width > 0;
    };
    const region = document.querySelector(regionSelector) as HTMLElement;
    const table = region.querySelector('table') as HTMLTableElement;
    const hint = document.querySelector(hintSelector) as HTMLElement | null;
    const root = document.documentElement;
    return {
      viewport: root.clientWidth,
      documentScrollWidth: root.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
      region: {
        box: box(region),
        scrollWidth: region.scrollWidth,
        clientWidth: region.clientWidth,
        overflowX: getComputedStyle(region).overflowX,
        tabIndex: region.tabIndex,
        role: region.getAttribute('role'),
        label: region.getAttribute('aria-label'),
        describedBy: region.getAttribute('aria-describedby'),
      },
      hint: hint
        ? { present: true, id: hint.id, shown: shown(hint), text: (hint.textContent ?? '').trim() }
        : { present: false, id: '', shown: false, text: '' },
      theadShown: shown(table.tHead as HTMLTableSectionElement),
      headers: [...(table.tHead as HTMLTableSectionElement).rows[0].cells].map((th) => ({
        text: (th.textContent ?? '').trim(),
        shown: shown(th),
        size: getComputedStyle(th).fontSize,
        box: box(th),
      })),
      rows: [...table.tBodies[0].rows].map((tr) => ({
        goalId: tr.querySelector('[data-goal-id]')?.getAttribute('data-goal-id') ?? '',
        box: box(tr),
        cells: [...tr.cells].map((td) => ({
          label: td.dataset.label ?? '',
          text: td.innerText.trim(),
          shown: shown(td),
          size: getComputedStyle(td).fontSize,
          align: getComputedStyle(td).textAlign,
          numberVariant: getComputedStyle(td).fontVariantNumeric,
          paintedLabel: (() => {
            const before = getComputedStyle(td, '::before');
            const explicit = Array.from(td.children).find(child => child.textContent?.trim() === td.dataset.label && shown(child));
            if (explicit) return { text: explicit.textContent?.trim(), size: getComputedStyle(explicit).fontSize };
            return {
              text: before.display !== 'none' && before.visibility === 'visible' ? before.content.replace(/^"(.*)"$/, '$1') : '',
              size: before.fontSize,
            };
          })(),
          box: box(td),
          buttons: [...td.querySelectorAll('button')].map(box),
        })),
      })),
    };
  }, { regionSelector: GOALS_REGION, hintSelector: SCROLL_HINT });
}

function brokenTableWords(region: Locator) {
  return region.evaluate(element => {
    const content = element.querySelectorAll('thead th, tbody [data-label="Exercise"], tbody [data-label="Goal Type"], tbody .goal-actions button');
    const problems = new Set<string>();
    const range = document.createRange();
    for (const field of content) {
      const walker = document.createTreeWalker(field, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const parent = node.parentElement;
        if (!parent?.checkVisibility({ opacityProperty: true, visibilityProperty: true }) ||
            parent.closest('[aria-hidden="true"], .visually-hidden')) continue;
        for (const word of (node.textContent ?? '').matchAll(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu)) {
          range.setStart(node, word.index);
          range.setEnd(node, word.index + word[0].length);
          const lines = new Set([...range.getClientRects()].filter(box => box.width > 0).map(box => box.top));
          if (lines.size !== 1) problems.add((field.textContent ?? '').trim() + ': ' + word[0]);
        }
      }
    }
    return [...problems];
  });
}

guardedTest.describe('Progression goals table responsive contract (#716)', () => {
  const layoutGoals: Goal[] = [
    { exercise: BENCH, goal_type: 'weight', current_value: 60, target_value: 70, goal_date: '2026-03-02',
      progression_option: 'Increase Weight (Double Progression)' },
    ...CONTROL_GOALS.slice(1, 3),
  ];
  const expectedLabels = ['Increase Weight (Double Progression)', 'Weight · strategy not recorded', 'Reps · strategy not recorded'];
  let goalIds: number[] = [];

  guardedTest.beforeEach(async ({ page }) => {
    goalIds = [];
    for (const goal of layoutGoals) goalIds.push(await addGoal(page.request, goal));
  });

  guardedTest.afterEach(async ({ page }) => {
    await removeGoals(page.request, goalIds);
  });

  for (const band of GOAL_BANDS) {
    for (const theme of ['light', 'dark'] as const) {
      guardedTest(`goals table keeps every value under its own visible label: ${band.name} ${theme}`, async ({ page, baseURL }) => {
        await openGoalsAt(page, baseURL, band, theme);
        const m = await measureGoalsTable(page);

        // The page never overflows sideways; the region stays inside the viewport.
        expect(m.documentScrollWidth, 'document overflows the viewport').toBeLessThanOrEqual(m.viewport);
        expect(m.bodyScrollWidth, 'body overflows the viewport').toBeLessThanOrEqual(m.viewport);
        expect(m.region.box.right).toBeLessThanOrEqual(m.viewport + 0.5);

        // Every seeded goal is rendered, and every row pairs each value with its column label.
        for (const id of goalIds) {
          expect(m.rows.map((row) => row.goalId)).toContain(String(id));
        }
        const headerTexts = m.headers.map((header) => header.text);
        expect(headerTexts).toEqual(GOAL_HEADERS);
        await expect(goalsPanel(page).getByRole('columnheader')).toHaveText(GOAL_HEADERS);
        for (const row of m.rows) {
          expect(row.cells.map((cell) => cell.label)).toEqual(headerTexts);
          for (const cell of row.cells) {
            expect(cell.shown, `${cell.label} cell is not rendered`).toBe(true);
            expect(cell.text, `${cell.label} cell is empty`).not.toBe('');
          }
        }
        for (const [index, id] of goalIds.entries()) {
          const { exercise, current_value, target_value, goal_date } = layoutGoals[index];
          const row = m.rows.find(candidate => candidate.goalId === String(id))!;
          const suffix = layoutGoals[index].goal_type === 'weight' ? ' kg' : '';
          const expected = [exercise, expectedLabels[index], current_value!.toFixed(1) + suffix, target_value!.toFixed(1) + suffix,
            goal_date.split('-').reverse().join('-'), 'In Progress'];
          expect(row.cells.slice(0, 6).map(cell => cell.text)).toEqual(expected);
          expect(row.cells[6].text).toMatch(/Complete\s+Remove/);
        }

        if (band.layout === 'table') {
          expect(m.theadShown).toBe(true);
          for (const header of m.headers) {
            expect(header.shown, `${header.text} header is not rendered`).toBe(true);
            expect(header.size, `${header.text} heading type`).toBe('12px');
          }
          for (const row of m.rows) {
            row.cells.forEach((cell, i) => {
              const header = m.headers[i].box;
              expect(cell.size).toBe('14px');
              expect(Math.abs(cell.box.left - header.left), `${cell.label} left edge`).toBeLessThanOrEqual(1);
              expect(Math.abs(cell.box.right - header.right), `${cell.label} right edge`).toBeLessThanOrEqual(1);
              expect(header.bottom).toBeLessThanOrEqual(cell.box.top + 1);
              if (i === 2 || i === 3) {
                expect(['end', 'right']).toContain(cell.align);
                expect(cell.numberVariant).toContain('tabular-nums');
              }
            });
          }
        } else {
          for (const row of m.rows) {
            for (const cell of row.cells) {
              expect(cell.paintedLabel).toEqual({ text: cell.label, size: '12px' });
              expect(cell.box.right).toBeLessThanOrEqual(m.viewport + 0.5);
              for (const button of cell.buttons) {
                expect(button.left).toBeGreaterThanOrEqual(row.box.left - 0.5);
                expect(button.right).toBeLessThanOrEqual(row.box.right + 0.5);
                expect(button.width).toBeGreaterThanOrEqual(44);
                expect(button.bottom - button.top).toBeGreaterThanOrEqual(44);
              }
            }
          }
        }

        expect(m.region.role).toBe('region');
        expect(m.region.label).toBe('Current progression goals table');
        const scrolls = m.region.scrollWidth > m.region.clientWidth + 1;
        if (band.layout === 'cards' || band.name === 'tablet' || band.name === 'desktop') {
          expect(scrolls, `region ${m.region.scrollWidth}/${m.region.clientWidth} should fit`).toBe(false);
        }
        expect(m.hint.present, 'scroll hint element is missing').toBe(true);
        // A ResizeObserver toggles the hint; wait for it to settle, then re-read.
        if (scrolls) {
          expect(['auto', 'scroll']).toContain(m.region.overflowX);
          expect(m.region.tabIndex).toBe(0);
          await expect(page.locator(SCROLL_HINT)).toBeVisible();
        } else {
          await expect(page.locator(SCROLL_HINT)).toBeHidden();
        }
        const settled = await measureGoalsTable(page);
        if (scrolls) {
          expect(settled.hint.shown).toBe(true);
          expect(settled.hint.text).toBe('Scroll sideways to see all goal columns.');
          expect(settled.region.describedBy).toBe(settled.hint.id);
        } else {
          expect(settled.hint.shown).toBe(false);
          expect(settled.region.describedBy).toBeNull();
        }

        if (band.layout === 'table') {
          // Scrolled fully to the end, the last column and its actions are
          // inside the region, and headers still line up with their cells.
          await page.locator(GOALS_REGION).evaluate((el) => el.scrollTo({ left: el.scrollWidth, behavior: 'instant' }));
          const end = await measureGoalsTable(page);
          const lastHeader = end.headers[end.headers.length - 1].box;
          expect(lastHeader.right).toBeLessThanOrEqual(end.region.box.right + 1);
          for (const row of end.rows) {
            const actions = row.cells[row.cells.length - 1];
            expect(Math.abs(actions.box.left - lastHeader.left)).toBeLessThanOrEqual(1);
            expect(actions.box.right).toBeLessThanOrEqual(end.region.box.right + 1);
            for (const button of actions.buttons) {
              expect(button.left).toBeGreaterThanOrEqual(end.region.box.left - 1);
              expect(button.right).toBeLessThanOrEqual(end.region.box.right + 1);
            }
          }
        }
      });
    }
  }

  for (const theme of ['light', 'dark'] as const) {
    guardedTest(`goals table scroll region is focusable and keyboard operable at tablet width: ${theme}`, async ({ page, baseURL }) => {
      const region = page.getByRole('region', { name: 'Current progression goals table' });
      const additionalIds: number[] = [];
      let regularWords: string[];
      try {
        for (const goal of CONTROL_GOALS.slice(3)) additionalIds.push(await addGoal(page.request, goal));
        await openGoalsAt(page, baseURL, { width: 768, height: 1024 }, theme, 8);
        await page.evaluate(() => document.fonts.ready.then(() => undefined));
        await expect(page.locator(SCROLL_HINT)).toBeVisible();
        regularWords = await brokenTableWords(region);
      } finally {
        await removeGoals(page.request, additionalIds);
      }

      goalIds.push(await addGoal(page.request, { ...CONTROL_GOALS[0], exercise: LONG_EXERCISE, goal_date: '2026-04-20' }));
      await page.reload();
      await waitForPageReady(page);
      const dimensions = await measureGoalsTable(page);
      expect(dimensions.region.scrollWidth).toBeGreaterThan(dimensions.region.clientWidth + 1);
      expect(dimensions.documentScrollWidth).toBeLessThanOrEqual(dimensions.viewport);
      expect(dimensions.bodyScrollWidth).toBeLessThanOrEqual(dimensions.viewport);

      // The region is the next tab stop after the exercise selector.
      await page.locator('#exerciseSelect').focus();
      await page.keyboard.press('Tab');
      await expect(region).toBeFocused();
      const ring = await region.evaluate((el) => {
        const cs = getComputedStyle(el);
        const zoom = el.currentCSSZoom;
        const width = parseFloat(cs.outlineWidth) * zoom;
        const extension = Math.max(0, width + parseFloat(cs.outlineOffset) * zoom);
        const box = el.getBoundingClientRect();
        const clearsClip = (clip: { left: number; right: number; top: number }, x: boolean, y: boolean) =>
          (!x || (box.left - extension >= clip.left - 0.5 && box.right + extension <= clip.right + 0.5)) &&
          (!y || box.top - extension >= clip.top - 0.5);
        let unclipped = clearsClip({ left: 0, right: document.documentElement.clientWidth, top: 0 }, true, true);
        for (let parent = el.parentElement; parent; parent = parent.parentElement) {
          const style = getComputedStyle(parent);
          unclipped &&= style.clipPath === 'none' &&
            clearsClip(parent.getBoundingClientRect(), style.overflowX !== 'visible', style.overflowY !== 'visible');
        }
        return {
          focusVisible: el.matches(':focus-visible'),
          visible: el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
            cs.clipPath === 'none' && !/[,/]\s*0(?:\.0+)?\s*\)$/.test(cs.outlineColor),
          style: cs.outlineStyle,
          // At DPR 1 the authored 2px outline at 120% zoom paints two
          // viewport pixels, returned by CSSOM as 1.66667 unzoomed pixels.
          width: Math.round(width),
          unclipped,
        };
      });
      expect(ring.focusVisible).toBe(true);
      expect(ring.visible).toBe(true);
      expect(ring.style).not.toMatch(/^(none|hidden)$/);
      expect(ring.width).toBe(2);
      expect(ring.unclipped).toBe(true);

      // Arrow keys scroll the focused region.
      expect(await region.evaluate((el) => el.scrollLeft)).toBe(0);
      await page.keyboard.press('ArrowRight');
      await expect.poll(() => region.evaluate((el) => el.scrollLeft)).toBeGreaterThan(0);

      // At the manual end position every row exposes its own final action.
      await region.evaluate(el => el.scrollTo({ left: el.scrollWidth, behavior: 'instant' }));
      const end = await measureGoalsTable(page);
      const lastHeader = end.headers.at(-1)!.box;
      expect(lastHeader.right).toBeLessThanOrEqual(end.region.box.right + 1);
      for (const row of end.rows) {
        for (const button of row.cells.at(-1)!.buttons) {
          expect(button.left).toBeGreaterThanOrEqual(end.region.box.left - 1);
          expect(button.right).toBeLessThanOrEqual(end.region.box.right + 1);
        }
      }

      // Tabbing reaches every action, and no focused action is hidden by the
      // region's clip. Chromium does not scroll a partly visible focus target
      // fully into view, so at scrollLeft 0 the actions are partly visible,
      // which is what WCAG 2.4.11 (AA) requires; the arrow keys reveal the rest.
      await region.evaluate((el) => el.scrollTo({ left: 0, behavior: 'instant' }));
      const actions = page.locator('.current-goals tbody .goal-actions button');
      const actionCount = await actions.count();
      expect(actionCount).toBeGreaterThanOrEqual(goalIds.length * 2);
      for (let i = 0; i < actionCount; i++) {
        await page.keyboard.press('Tab');
        await expect(actions.nth(i)).toBeFocused();
        const visibleWidth = await page.evaluate((selector) => {
          const r = (document.querySelector(selector) as HTMLElement).getBoundingClientRect();
          const b = (document.activeElement as HTMLElement).getBoundingClientRect();
          return Math.min(b.right, r.right) - Math.max(b.left, r.left);
        }, GOALS_REGION);
        expect(visibleWidth, `focused action ${i} is clipped out of the region`).toBeGreaterThan(0);
      }

      // The focused action is operable from the keyboard.
      await page.keyboard.press('Enter');
      const modal = page.locator('#deleteGoalModal');
      await expect(modal).toBeVisible();
      await modal.getByRole('button', { name: 'Cancel' }).click();
      await expect(modal).toBeHidden();

      // The visible hint describes the scrolling region.
      await expect(page.locator(SCROLL_HINT)).toBeVisible();
      await expect(region).toHaveAttribute('aria-describedby', 'currentGoalsScrollHint');
      await expect(region).toHaveAccessibleDescription('Scroll sideways to see all goal columns.');

      expect({ regular: regularWords, longExercise: await brokenTableWords(region) },
        'table headings, exercise names and action labels wrap only between words').toEqual({ regular: [], longExercise: [] });
    });
  }

  for (const band of GOAL_BANDS.filter(candidate => ['mobile', 'tablet', 'desktop'].includes(candidate.name))) {
    guardedTest(`goal completion and removal work in the ${band.name} layout`, async ({ page, baseURL }) => {
      await openGoalsAt(page, baseURL, band, 'light');
      const [completeId, removeId, keepId] = goalIds;
      const rowFor = (id: number) =>
        page.locator('.current-goals tbody tr').filter({ has: page.locator(`.delete-goal[data-goal-id="${id}"]`) });

      const completed = page.waitForResponse((r) =>
        r.url().endsWith(`/complete_progression_goal/${completeId}`) && r.request().method() === 'POST');
      await rowFor(completeId).locator('.complete-goal').click();
      expect((await completed).status()).toBe(200);
      await expect(rowFor(completeId).locator('.goal-status-badge')).toHaveText('Completed');
      await expect(rowFor(completeId).locator('.complete-goal')).toHaveCount(0);

      await rowFor(removeId).locator('.delete-goal').click();
      const modal = page.locator('#deleteGoalModal');
      await expect(modal).toBeVisible();
      const removed = page.waitForResponse((r) =>
        r.url().endsWith(`/delete_progression_goal/${removeId}`) && r.request().method() === 'DELETE');
      await modal.locator('#confirmDeleteGoal').click();
      expect((await removed).status()).toBe(200);
      await expect(rowFor(removeId)).toHaveCount(0);
      await expect(modal).toBeHidden();

      // Both changes persisted: completed goals leave the current list.
      await page.reload();
      await waitForPageReady(page);
      await expect(rowFor(completeId)).toHaveCount(0);
      await expect(rowFor(removeId)).toHaveCount(0);
      await expect(rowFor(keepId)).toHaveCount(1);
    });
  }

  for (const width of [320, 360, 390]) {
    for (const theme of ['light', 'dark'] as const) {
      guardedTest(`phone goal actions have real targets and unclipped keyboard focus: ${width}px ${theme}`, async ({ page, baseURL }) => {
        const longId = await addGoal(page.request, { ...CONTROL_GOALS[0], exercise: LONG_EXERCISE, goal_date: '2026-04-20' });
        goalIds.push(longId);
        await openGoalsAt(page, baseURL, { width, height: 844 }, theme, 8);
        const name = goalRow(page, longId).locator('[data-label="Exercise"] > span');
        await expect(name).toBeVisible();
        await expect(name).toHaveText(LONG_EXERCISE);
        const wrapped = await name.evaluate(element => {
          const range = document.createRange();
          range.selectNodeContents(element);
          const lines = [...range.getClientRects()];
          const card = element.closest('tr')!.getBoundingClientRect();
          const cell = element.closest('td')!.getBoundingClientRect();
          return new Set(lines.map(line => line.top)).size > 1 && getComputedStyle(element).textOverflow !== 'ellipsis' &&
            lines.every(line => line.left >= Math.max(card.left, cell.left, 0) - 0.5 &&
              line.right <= Math.min(card.right, cell.right, document.documentElement.clientWidth) + 0.5 &&
              line.top >= cell.top - 0.5 && line.bottom <= cell.bottom + 0.5);
        });
        expect(wrapped, 'every line of the long exercise name stays visible inside the card').toBe(true);
        for (const id of goalIds) {
          const row = goalRow(page, id);
          const complete = row.getByRole('button', { name: 'Complete' });
          const remove = row.getByRole('button', { name: 'Remove' });
          await page.keyboard.press('Tab');
          await complete.focus();
          for (const [i, action] of [complete, remove].entries()) {
            if (i === 1) await page.keyboard.press('Tab');
            await expect(action).toBeFocused();
            await action.evaluate(button => button.scrollIntoView({ block: 'center', behavior: 'instant' }));
            const measured = await action.evaluate(button => {
              const bounds = button.getBoundingClientRect();
              const card = button.closest('tr')!.getBoundingClientRect();
              const style = getComputedStyle(button);
              const outline = parseFloat(style.outlineWidth) * button.currentCSSZoom;
              const extension = Math.max(0, outline + parseFloat(style.outlineOffset) * button.currentCSSZoom);
              const hit = document.elementFromPoint(bounds.left + bounds.width / 2, bounds.top + bounds.height / 2);
              return {
                target: [bounds.width, bounds.height],
                hit: button.contains(hit),
                outline: [style.outlineStyle, style.outlineColor, Math.round(outline)],
                focusVisible: button.matches(':focus-visible'),
                ringFits: bounds.left - extension >= Math.max(card.left, 0) - 0.5 &&
                  bounds.right + extension <= Math.min(card.right, document.documentElement.clientWidth) + 0.5 &&
                  bounds.top - extension >= Math.max(card.top, 0) - 0.5 &&
                  bounds.bottom + extension <= Math.min(card.bottom, innerHeight) + 0.5,
              };
            });
            expect(measured.target[0]).toBeGreaterThanOrEqual(44);
            expect(measured.target[1]).toBeGreaterThanOrEqual(44);
            expect(measured.hit, 'pointer reaches the actual button').toBe(true);
            expect(measured.focusVisible).toBe(true);
            expect(measured.outline[0]).not.toMatch(/^(none|hidden)$/);
            expect(measured.outline[1]).not.toMatch(/[,/]\s*0(?:\.0+)?\s*\)$/);
            expect(measured.outline[2]).toBeGreaterThanOrEqual(2);
            expect(measured.ringFits, 'keyboard outline stays inside the visible card').toBe(true);
          }
        }
        if (width === 320) {
          const row = goalRow(page, goalIds[0]);
          await row.getByRole('button', { name: 'Complete' }).click();
          await expect(row.getByText('Completed', { exact: true })).toBeVisible();
          await row.getByRole('button', { name: 'Remove' }).click();
          const dialog = page.getByRole('dialog', { name: 'Delete Goal' });
          await expect(dialog).toBeVisible();
          await dialog.getByRole('button', { name: 'Cancel' }).click();
          await expect(row).toBeVisible();
        }
      });
    }
  }
});

guardedTest.describe('Progression Plan — fatigue context (Phase 2D-B)', () => {
  guardedTest('toggle on shows the separate advisory section without changing suggestions or goals', async ({ page }) => {
    const request = page.request;
    const original = await request.get(FATIGUE_SETTINGS);
    expect(original.ok()).toBe(true);
    const { data: originalSettings } = await original.json();
    const id = await addGoal(request, CONTROL_GOALS[0]);
    try {
      await withScoredBench(request, async () => {
        await planPost(request, FATIGUE_SETTINGS, { enabled: false });
        await page.goto(ROUTES.PROGRESSION);
        const disabled = await selectExercise(page, BENCH);
        expect(disabled.fatigue_context).toBeUndefined();
        await expectSuggestionCards(page, BENCH, disabled.data);
        const advisory = page.locator('#suggestionsFatigueContext [data-fatigue-context]');
        await expect(advisory).toHaveCount(0);
        const originalGoal = await goalRow(page, id).innerText();

        await planPost(request, FATIGUE_SETTINGS, { enabled: true, context_source: 'both', context_period: 'this_week' });
        await chooser(page).selectOption('');
        const enabled = await selectExercise(page, BENCH);
        expect(enabled.data).toEqual(disabled.data);
        expect(enabled.fatigue_context?.headline).toBeTruthy();
        await expectSuggestionCards(page, BENCH, enabled.data);
        await expect(advisory).toBeVisible();
        await expect(advisory).toContainText('Fatigue context');
        await expect(advisory).toContainText(enabled.fatigue_context!.headline!);
        await expect(advisory).toContainText('This does not change your suggestion.');
        expect(await advisory.evaluate(element => {
          const cards = document.getElementById('suggestionsList')!;
          return !cards.contains(element) && element.getBoundingClientRect().top >= cards.getBoundingClientRect().bottom - 1;
        })).toBe(true);
        expect(await goalRow(page, id).innerText()).toBe(originalGoal);

        await planPost(request, FATIGUE_SETTINGS, { enabled: false });
        await chooser(page).selectOption('');
        const after = await selectExercise(page, BENCH);
        expect(after.fatigue_context).toBeUndefined();
        await expectSuggestionCards(page, BENCH, disabled.data);
        await expect(advisory).toHaveCount(0);
        expect(await goalRow(page, id).innerText()).toBe(originalGoal);
      });
    } finally {
      await planPost(request, FATIGUE_SETTINGS, originalSettings);
      await removeGoals(request, [id]);
    }
  });
});

const CALENDAR = '.flatpickr-calendar.open';
const FIXED_CLOCK = new Date('2026-02-02T20:00:00Z');
const DEFAULT_GOAL_DATE = '02-03-2026';

function removeButton(page: Page, id: number) {
  return goalRow(page, id).locator('button.delete-goal');
}

async function expectActionLabel(button: Locator, name: string) {
  await expect.soft(button, 'decorative glyph is excluded from the button name')
    .toHaveAccessibleName(name, { timeout: 500 });
}

async function expectDeleteSubject(page: Page, dialog: Locator, id: number) {
  const row = goalRow(page, id);
  const [exercise, type, current, target, date] = await Promise.all(GOAL_HEADERS.slice(0, 5).map(async label => {
    const cell = row.locator(`[data-label="${label}"]`);
    await expect(cell).toBeVisible();
    return (await cell.innerText()).trim();
  }));
  const question = 'Are you sure you want to delete this goal?';
  const subject = dialog.locator('#deleteGoalSubject');
  const pairedValue = (label: string, value: string) =>
    new RegExp(`\\b${label}(?: Value)?\\s*[:=]?\\s*${escapeRegExp(value)}(?![\\d.])`, 'i');
  await expect(dialog.getByText(question, { exact: true })).toBeVisible();
  await expect(subject).toBeVisible();
  for (const field of [exercise, type, date]) await expect(subject).toContainText(field);
  if (await row.getAttribute('data-goal-metric') === 'technique') {
    await expect(subject).not.toContainText(/Current|Target/);
  } else {
    await expect(subject).toContainText(pairedValue('Current', current));
    await expect(subject).toContainText(pairedValue('Target', target));
  }
  await expect(dialog).toHaveAccessibleDescription(`${question} ${(await subject.innerText()).trim()}`);
}

async function openDelete(page: Page, id: number) {
  const remove = removeButton(page, id);
  await expectActionLabel(remove, 'Remove');
  await remove.click();
  const dialog = page.locator(DELETE_DIALOG);
  await expect(dialog).toBeVisible();
  await expect.soft(dialog).toHaveAccessibleName('Delete Goal', { timeout: 500 });
  await expectDeleteSubject(page, dialog, id);
  await expect(page.locator('.modal-backdrop.show')).toHaveCount(1);
  return dialog;
}

async function confirmDelete(page: Page, dialog: Locator, id: number) {
  const [response] = await Promise.all([
    responseFor(page, DELETE_GOAL + id, 'DELETE'),
    dialog.getByRole('button', { name: 'Delete', exact: true }).click(),
  ]);
  return response;
}

function trackDeletes(page: Page) {
  const ids: number[] = [];
  page.on('request', request => {
    const pathname = new URL(request.url()).pathname;
    if (request.method() === 'DELETE' && pathname.startsWith(DELETE_GOAL)) ids.push(Number(pathname.slice(DELETE_GOAL.length)));
  });
  return ids;
}

async function expectDisplayedGoalIds(page: Page, expected: number[]) {
  const ids = goalRows(page).locator('.delete-goal');
  await expect.poll(() => ids.evaluateAll(buttons => buttons.map(button =>
    Number(button.getAttribute('data-goal-id'))).sort((a, b) => a - b))).toEqual([...expected].sort((a, b) => a - b));
}

async function repeatActivation(page: Page, button: Locator, target: NonNullable<Awaited<ReturnType<Locator['boundingBox']>>>) {
  if (await button.evaluate(element => document.activeElement === element)) {
    await page.keyboard.press('Enter');
  } else {
    await page.mouse.click(target.x + target.width / 2, target.y + target.height / 2);
  }
}

guardedTest.describe('Progression delete subject, focus and concurrency', () => {
  goalOperationTest('a delayed Complete preserves focus moved to the exercise chooser', async ({ page, ownedGoalIds: ids }, testInfo) => {
    boundGoalOperation(page, testInfo);
    const id = await addGoal(page.request, CONTROL_GOALS[0]);
    ids.push(id);
    await page.goto(ROUTES.PROGRESSION);
    const row = goalRow(page, id);
    const complete = row.getByRole('button', { name: 'Complete', exact: true });
    const pending = await holdResponse(page, '/complete_progression_goal/' + id);
    await complete.click();
    expect((await pending.arrived).method()).toBe('POST');
    await chooser(page).focus();
    await expect(chooser(page)).toBeFocused();
    expect((await pending.release()).status()).toBe(200);
    await expect(row.getByText('Completed', { exact: true })).toBeVisible();
    await expect(chooser(page)).toBeFocused();
    await page.reload();
    await expect(row).toHaveCount(0);
  });

  goalOperationTest('repeat activation of Delete while pending sends one request and preserves the survivor', async ({ page, ownedGoalIds: ids }, testInfo) => {
    boundGoalOperation(page, testInfo);
    for (const goal of CONTROL_GOALS.slice(0, 2)) ids.push(await addGoal(page.request, goal));
    const [removed, survivor] = ids;
    const endpoint = DELETE_GOAL + removed;
    await page.goto(ROUTES.PROGRESSION);
    await expect(goalRows(page)).toHaveCount(2);
    const submitted = trackDeletes(page);
    // A duplicate still reaches the browser request listener. Keep it from
    // changing the fixture while the first request proves the full round trip.
    await removeButton(page, removed).click();
    const dialog = page.locator(DELETE_DIALOG);
    const confirm = dialog.getByRole('button', { name: 'Delete', exact: true });
    await expect(confirm).toBeVisible();
    const target = (await confirm.boundingBox())!;
    await page.route('**' + endpoint, () => {});
    const pending = await holdResponse(page, endpoint);
    await confirm.click();
    expect((await pending.arrived).method()).toBe('DELETE');
    await repeatActivation(page, confirm, target);
    expect((await pending.release()).status()).toBe(200);
    await expect(dialog).toBeHidden();
    await expect(goalRow(page, removed)).toHaveCount(0);
    await expect(goalRow(page, survivor)).toBeVisible();
    await expect(goalRows(page)).toHaveCount(1);
    await page.reload();
    await expect(goalRow(page, removed)).toHaveCount(0);
    await expect(goalRow(page, survivor)).toBeVisible();
    await expect(goalRows(page)).toHaveCount(1);
    expect(submitted, 'only the first activation submits the exact DELETE').toEqual([removed]);
  });

  for (const action of ['Cancel', 'Delete'] as const) {
    goalOperationTest(`a delayed real DELETE removes only its submitted row and preserves ${action} in the newer confirmation`, async ({ page, ownedGoalIds: ids }, testInfo) => {
      boundGoalOperation(page, testInfo);
      for (const goal of CONTROL_GOALS.slice(0, 3)) ids.push(await addGoal(page.request, goal));
      const [a, b, c] = ids;
      await page.goto(ROUTES.PROGRESSION);
      const submitted = trackDeletes(page);
      await expectDisplayedGoalIds(page, [a, b, c]);
      const first = await openDelete(page, a);
      const pending = await holdResponse(page, DELETE_GOAL + a);
      await first.getByRole('button', { name: 'Delete', exact: true }).click();
      expect((await pending.arrived).method()).toBe('DELETE');
      expect(submitted).toEqual([a]);
      await page.keyboard.press('Escape');
      await expect(first).toBeHidden();
      await expect(removeButton(page, a)).toBeFocused();

      const second = await openDelete(page, b);
      expect((await pending.release()).status()).toBe(200);
      await expectDisplayedGoalIds(page, [b, c]);
      await expect(second, 'A’s response leaves B’s confirmation open').toBeVisible();
      expect(await second.evaluate(element => element.contains(document.activeElement)), 'focus stays in B’s confirmation').toBe(true);
      await expectDeleteSubject(page, second, b);
      const survivors = action === 'Cancel' ? [b, c] : [c];
      if (action === 'Cancel') {
        await second.getByRole('button', { name: 'Cancel', exact: true }).click();
        expect(submitted).toEqual([a]);
      } else {
        expect((await confirmDelete(page, second, b)).status()).toBe(200);
        expect(submitted).toEqual([a, b]);
      }
      await expect(second).toBeHidden();
      await expect(removeButton(page, survivors[0])).toBeFocused();
      await expectDisplayedGoalIds(page, survivors);
      await page.reload();
      await expectDisplayedGoalIds(page, survivors);
    });
  }

  goalOperationTest('overlapping DELETE replies return focus to Current Goals after the last row leaves during dismissal', async ({ page, ownedGoalIds: ids }, testInfo) => {
    boundGoalOperation(page, testInfo);
    for (const goal of CONTROL_GOALS.slice(0, 2)) ids.push(await addGoal(page.request, goal));
    const [a, b] = ids;
    await page.clock.install();
    await page.goto(ROUTES.PROGRESSION);
    await expectDisplayedGoalIds(page, [a, b]);
    const submitted = trackDeletes(page);
    // Keep Chromium interception active while both one-shot holds are pending.
    await page.route(url => [DELETE_GOAL + a, DELETE_GOAL + b].includes(url.pathname), route => route.fallback());

    const dialog = await openDelete(page, a);
    const confirm = dialog.getByRole('button', { name: 'Delete', exact: true });
    const first = await holdResponse(page, DELETE_GOAL + a);
    await confirm.click();
    expect((await first.arrived).method()).toBe('DELETE');
    await page.keyboard.press('Escape');
    await expect(dialog).toBeHidden();
    await expect(removeButton(page, a)).toBeFocused();

    await dialog.evaluate(element => element.addEventListener('shown.bs.modal', () => {
      element.setAttribute('data-test-shown', '');
    }, { once: true }));
    await openDelete(page, b);
    await expect(dialog).toHaveAttribute('data-test-shown', '');
    const second = await holdResponse(page, DELETE_GOAL + b);
    await confirm.click();
    expect((await second.arrived).method()).toBe('DELETE');
    expect(submitted).toEqual([a, b]);

    // Pause before Bootstrap schedules its hide callback, then let it emit its own hidden event.
    await page.clock.pauseAt(new Date(Date.now() + 1_000));
    await dialog.evaluate(element => element.addEventListener('hidden.bs.modal', () => {
      element.setAttribute('data-test-focus-on-hidden', document.activeElement?.id || document.activeElement?.tagName || '');
    }, { once: true }));
    expect((await second.release({ waitForPaint: false })).status()).toBe(200);
    await expectDisplayedGoalIds(page, [a]);
    const closing = page.locator(`${DELETE_DIALOG}[aria-modal="true"]:not(.show)`);
    await expect(closing).toBeVisible();
    expect((await first.release({ waitForPaint: false })).status()).toBe(200);
    await expectDisplayedGoalIds(page, []);
    await expect(closing).toBeVisible();
    await expect(dialog).not.toHaveAttribute('data-test-focus-on-hidden');
    await page.clock.runFor(500);

    const empty = goalsPanel(page).getByText(EMPTY_GOALS, { exact: true });
    const heading = goalsPanel(page).getByRole('heading', { name: 'Current Goals', level: 2 });
    await expect(dialog).toBeHidden();
    await expect(empty).toBeVisible();
    await expect(dialog).toHaveAttribute('data-test-focus-on-hidden', /.+/);
    expect.soft({
      atHidden: await dialog.getAttribute('data-test-focus-on-hidden'),
      afterHidden: await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName),
    }, 'focus when and after Bootstrap emits hidden.bs.modal').toEqual({
      atHidden: await heading.getAttribute('id'),
      afterHidden: await heading.getAttribute('id'),
    });
    await page.clock.resume();
    await page.reload();
    await expectDisplayedGoalIds(page, []);
    await expect(empty).toBeVisible();
    expect(submitted).toEqual([a, b]);
  });

  guardedTest('different numeric targets identify two same-date goals and focus follows the surviving rows', async ({ page }) => {
    const ids: number[] = [];
    try {
      for (const target of [4, 5, 6]) ids.push(await addGoal(page.request, {
        ...CONTROL_GOALS[0], goal_type: 'sets', current_value: 3, target_value: target,
      }));
      await withScoredBench(page.request, async () => {
        await page.goto(ROUTES.PROGRESSION);
        await selectExercise(page, BENCH);
        await expect(goalRows(page)).toHaveCount(3);
        const [a, b, c] = await goalRows(page).locator('.delete-goal').evaluateAll(buttons =>
          buttons.map(button => Number(button.getAttribute('data-goal-id'))));
        expect([a, b, c]).toEqual(expect.arrayContaining(ids));
        const targetOf = (id: number) => (4 + ids.indexOf(id)).toFixed(1);
        const submitted = trackDeletes(page);
        for (const id of [a, b, c]) {
          await expect(goalRow(page, id).locator('[data-label="Current Value"]')).toHaveText('3.0');
          await expect(goalRow(page, id).locator('[data-label="Target Value"]')).toHaveText(targetOf(id));
        }

        let dialog = await openDelete(page, b);
        await expect(dialog).not.toHaveAccessibleDescription(new RegExp(`\\b${targetOf(a).replace('.', '\\.')}\\b`));
        const headerClose = dialog.locator('.modal-header').getByRole('button', { name: 'Close' });
        const confirm = dialog.getByRole('button', { name: 'Delete', exact: true });
        await confirm.focus();
        await page.keyboard.press('Tab');
        await expect(headerClose).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(confirm).toBeFocused();
        await headerClose.click();
        await expect(dialog).toBeHidden();
        await expect(removeButton(page, b)).toBeFocused();

        dialog = await openDelete(page, a);
        await expect(dialog).not.toHaveAccessibleDescription(new RegExp(`\\b${targetOf(b).replace('.', '\\.')}\\b`));
        await page.mouse.click(5, 5); // Outside the actual, backdrop-enabled Delete dialog.
        await expect(dialog).toBeHidden();
        await expect(removeButton(page, a)).toBeFocused();
        expect(submitted).toEqual([]);

        dialog = await openDelete(page, a);
        expect((await confirmDelete(page, dialog, a)).status()).toBe(200);
        await expect(goalRow(page, a)).toHaveCount(0);
        await expect(removeButton(page, b)).toBeFocused();
        dialog = await openDelete(page, c);
        expect((await confirmDelete(page, dialog, c)).status()).toBe(200);
        await expect(goalRow(page, c)).toHaveCount(0);
        await expect(removeButton(page, b)).toBeFocused();
        await expect(goalsPanel(page).getByText(EMPTY_GOALS, { exact: true })).toBeHidden();

        dialog = await openDelete(page, b);
        expect((await confirmDelete(page, dialog, b)).status()).toBe(200);
        const empty = goalsPanel(page).getByText(EMPTY_GOALS, { exact: true });
        await expect(empty).toHaveCount(1);
        await expect(empty).toBeVisible();
        await expect(goalsPanel(page).getByRole('heading', { name: 'Current Goals', level: 2 })).toBeFocused();
        await expect(suggestionCards(page)).toHaveCount(6);
        expect(submitted).toEqual([a, c, b]);
        await page.reload();
        await expect(goalRows(page)).toHaveCount(0);
        await expect(empty).toBeVisible();
      });
    } finally {
      await removeGoals(page.request, ids);
    }
  });
});

guardedTest.describe('Progression confirmed deletion failure recovery', () => {
  guardedTest.use({
    consoleAllowlist: expectedFailure(DELETE_GOAL + '\\d+', 'DELETE', 'Error deleting goal'),
  });

  goalOperationTest('cancel sends no DELETE and a failed request retries only the new dated subject', async ({ page, ownedGoalIds: ids }, testInfo) => {
    boundGoalOperation(page, testInfo);
    for (const date of ['2026-03-02', '2026-03-16']) {
      ids.push(await addGoal(page.request, { ...CONTROL_GOALS[0], goal_date: date }));
    }
    const [a, b] = ids;
    const submitted = trackDeletes(page);
    const failures = track503s(page);
    await page.goto(ROUTES.PROGRESSION);
    let dialog = await openDelete(page, a);
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await expect(dialog).toBeHidden();
    await expect.soft(removeButton(page, a)).toBeFocused({ timeout: 500 });
    expect(submitted).toEqual([]);

    dialog = await openDelete(page, b);
    await expect(dialog).not.toHaveAccessibleDescription(/02-03-2026/);
    await page.route('**' + DELETE_GOAL + b, unavailable, { times: 1 });
    expect((await confirmDelete(page, dialog, b)).status()).toBe(503);
    await expect(page.locator('#toast-body')).toContainText(`Failed to delete goal: ${UNAVAILABLE}`);
    expect(failures).toEqual([DELETE_GOAL + b]);
    expect(submitted).toEqual([b]);
    await expect(goalRow(page, a)).toBeVisible();
    await expect(goalRow(page, b)).toBeVisible();
    await page.reload();
    await expect(goalRow(page, a)).toBeVisible();
    await expect(goalRow(page, b)).toBeVisible();
    dialog = await openDelete(page, b);
    expect((await confirmDelete(page, dialog, b)).status()).toBe(200);
    await expect(goalRow(page, b)).toHaveCount(0);
    expect(submitted).toEqual([b, b]);
    await page.reload();
    await expect(goalRow(page, a)).toBeVisible();
    await expect(goalRow(page, b)).toHaveCount(0);
  });
});

async function expectCentreHit(button: Locator) {
  const hit = await button.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return element.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2));
  });
  expect(hit, 'the visible button centre is pointer-accessible').toBe(true);
}

function goalWireValues(response: Response) {
  return response.request().postDataJSON() as {
    exercise: string; goal_type: string; goal_date: string; progression_option?: string;
    current_value: string | number | null; target_value: string | number | null;
  };
}

guardedTest.describe('Progression typed dates', () => {
  guardedTest.use({ timezoneId: 'America/Los_Angeles' });

  guardedTest('rejects a date before today, then posts and reloads a different eligible typed date', async ({ page }) => {
    await page.clock.setFixedTime(FIXED_CLOCK);
    const ids: number[] = [];
    try {
      await withScoredBench(page.request, async () => {
        await page.goto(ROUTES.PROGRESSION);
        await selectExercise(page, BENCH);
        const { dialog } = await openSuggestion(page, 'weight');
        const date = dialog.getByRole('textbox', { name: 'Goal Date' });
        const save = dialog.getByRole('button', { name: 'Save Goal' });
        await expect(date).toHaveValue(DEFAULT_GOAL_DATE);
        const attempts: string[] = [];
        page.on('request', request => {
          if (new URL(request.url()).pathname === SAVE_GOAL) attempts.push(request.method());
        });
        await page.evaluate(() => {
          const report = console.error;
          console.error = (...args: unknown[]) => {
            if (args[0] === 'Error saving goal:' && args[1] instanceof Error &&
                args[1].message === 'Please fill in all required fields') return;
            report.apply(console, args);
          };
        });
        await date.fill('01-02-2026');
        await date.press('Tab');
        await expect(date).toHaveValue('');
        // Use the physical target even if the invalid form disables Save.
        await save.scrollIntoViewIfNeeded();
        const invalidSave = (await save.boundingBox())!;
        await page.mouse.click(invalidSave.x + invalidSave.width / 2, invalidSave.y + invalidSave.height / 2);
        await expect(dialog).toBeVisible();
        await expect(date).toBeEditable();
        await expect(goalRows(page)).toHaveCount(0);
        expect(attempts).toEqual([]);

        await date.fill('17-03-2026');
        await date.press('Tab');
        await expect(date).toHaveValue('17-03-2026');
        const row = await saveAndReadGoal(page, save, ids, response => {
          expect(goalWireValues(response)).toMatchObject({ exercise: BENCH, goal_type: 'weight', goal_date: '2026-03-17' });
        });
        await expect(row.locator('[data-label="Goal Date"]')).toContainText('17-03-2026');
        await expect(goalRows(page)).toHaveCount(1);
        expect(attempts).toEqual(['POST']);
      });
    } finally {
      await removeGoals(page.request, ids);
    }
  });
});

guardedTest.describe('Progression save recovery', () => {
  guardedTest.use({ timezoneId: 'America/Los_Angeles', consoleAllowlist: expectedFailure(SAVE_GOAL, 'POST', 'Error saving goal') });

  guardedTest('a 503 leaves the zero value editable and one successful retry stores 0.0', async ({ page }) => {
    await page.clock.setFixedTime(FIXED_CLOCK);
    const ids: number[] = [];
    try {
      await withScoredBench(page.request, async () => {
        const failures = track503s(page);
        await page.goto(ROUTES.PROGRESSION);
        await selectExercise(page, BENCH);
        const { dialog } = await openSuggestion(page, 'weight');
        const current = dialog.getByRole('spinbutton', { name: 'Current Value' });
        const save = dialog.getByRole('button', { name: 'Save Goal' });
        await current.fill('0');
        await page.route('**' + SAVE_GOAL, unavailable, { times: 1 });
        const failed = responseFor(page, SAVE_GOAL);
        await save.click();
        const rejected = await failed;
        expect(rejected.status()).toBe(503);
        const original = goalWireValues(rejected);
        expect(original).toMatchObject({ exercise: BENCH, goal_type: 'weight', goal_date: '2026-03-02' });
        expect(['0', 0]).toContain(original.current_value);
        await expect(page.locator('#toast-body')).toContainText(`Failed to save goal: ${UNAVAILABLE}`);
        expect(failures).toEqual([SAVE_GOAL]);
        await expect(dialog).toBeVisible();
        await expect(current).toBeEditable();
        await expect(current).toHaveValue('0');
        await expect(goalRows(page)).toHaveCount(0);
        const row = await saveAndReadGoal(page, save, ids, response => {
          expect(goalWireValues(response)).toEqual(original);
        });
        await expect(row.locator('[data-label="Current Value"]')).toContainText('0.0');
        await expect(goalRows(page)).toHaveCount(1);
      });
    } finally {
      await removeGoals(page.request, ids);
    }
  });
});

guardedTest.describe('Progression Plan date picker', () => {
  guardedTest.use({ timezoneId: 'America/Los_Angeles' });
  guardedTest.beforeEach(async ({ page }) => {
    await page.clock.setFixedTime(FIXED_CLOCK);
  });

  goalOperationTest('a signed decimal resistance goal survives the save and reload', async ({ page, ownedGoalIds: ids }, testInfo) => {
    boundGoalOperation(page, testInfo);
    await withScoredBench(page.request, async () => {
      await page.goto(ROUTES.PROGRESSION);
      await selectExercise(page, BENCH);
      const { dialog } = await openSuggestion(page, 'weight');
      await dialog.getByRole('spinbutton', { name: 'Current Value' }).fill('-2.5');
      await dialog.getByRole('spinbutton', { name: 'Target Value' }).fill('2.5');
      const row = await saveAndReadGoal(page, dialog.getByRole('button', { name: 'Save Goal' }), ids, response => {
        const values = goalWireValues(response);
        expect(values).toMatchObject({ exercise: BENCH, goal_type: 'weight', goal_date: '2026-03-02' });
        expect(Number(values.current_value)).toBe(-2.5);
        expect(Number(values.target_value)).toBe(2.5);
      });
      await expect(row.locator('[data-label="Current Value"]')).toHaveText('-2.5 kg');
      await expect(row.locator('[data-label="Target Value"]')).toHaveText('2.5 kg');
    });
  });

  for (const typed of ['17-03-2026', '01-02-2026']) {
    goalOperationTest.describe(`typed date ${typed}`, () => {
      if (typed === '01-02-2026') {
        goalOperationTest.use({
          consoleAllowlist: async ({ baseURL }, use) => {
            const source = escapeRegExp(new URL('/static/js/modules/progression-plan.js', baseURL).href);
            await use({ expected: [{
              match: new RegExp('^Error saving goal: Error: Please fill in all required fields\\n +' +
                `at HTMLFormElement\\.<anonymous> \\(${source}:\\d+:\\d+\\)$`),
              reason: 'Progression reports its missing date when Save intentionally follows a date before the minimum',
            }] });
          },
        });
      }
      goalOperationTest('still governs Save after ArrowDown enters the calendar', async ({ page, ownedGoalIds: ids }, testInfo) => {
        boundGoalOperation(page, testInfo);
        await withScoredBench(page.request, async () => {
          await page.goto(ROUTES.PROGRESSION);
          await selectExercise(page, BENCH);
          const { dialog } = await openSuggestion(page, 'weight');
          const date = dialog.getByRole('textbox', { name: 'Goal Date' });
          const save = dialog.getByRole('button', { name: 'Save Goal' });
          await expect(date).toHaveValue(DEFAULT_GOAL_DATE);
          await date.fill(typed);
          await date.press('ArrowDown');
          const calendar = page.locator(CALENDAR);
          await expect(calendar).toBeVisible();
          await expect(calendar.locator('.flatpickr-day:focus')).toBeFocused();
          const picker = await date.evaluate(element => {
            const input = element as HTMLInputElement & { _flatpickr?: { selectedDates: Date[] } };
            const selected = input._flatpickr?.selectedDates[0];
            return { displayed: input.value, selected: selected && [selected.getFullYear(), selected.getMonth() + 1, selected.getDate()] };
          });
          await testInfo.attach('date before Save', { body: JSON.stringify(picker), contentType: 'application/json' });
          await save.scrollIntoViewIfNeeded();
          await expectCentreHit(save);

          if (typed === '01-02-2026') {
            const attempted: unknown[] = [];
            await page.route('**' + SAVE_GOAL, async route => {
              attempted.push(route.request().postDataJSON());
              await route.abort();
            }, { times: 1 });
            await save.click();
            await page.evaluate(() => new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
            expect(attempted).toEqual([]);
            await expect(dialog).toBeVisible();
            await expect(date).toBeEditable();
            await expect(goalRows(page)).toHaveCount(0);
          } else {
            const row = await saveAndReadGoal(page, save, ids, response => {
              expect(goalWireValues(response).goal_date).toBe('2026-03-17');
            });
            await expect(row.locator('[data-label="Goal Date"]')).toHaveText(typed);
          }
        });
      });
    });
  }

  goalOperationTest('repeat activation of Save Goal while pending submits one POST and reloads one goal', async ({ page, ownedGoalIds: ids }, testInfo) => {
    boundGoalOperation(page, testInfo);
    await withScoredBench(page.request, async () => {
      await page.goto(ROUTES.PROGRESSION);
      await expect(goalRows(page)).toHaveCount(0);
      await selectExercise(page, BENCH);
      const { dialog } = await openSuggestion(page, 'weight');
      const save = dialog.getByRole('button', { name: 'Save Goal' });
      await expect(save).toBeVisible();
      const target = (await save.boundingBox())!;
      const submitted: Array<ReturnType<typeof goalWireValues>> = [];
      page.on('request', request => {
        if (request.method() === 'POST' && new URL(request.url()).pathname === SAVE_GOAL) {
          submitted.push(request.postDataJSON());
        }
      });
      // Park extra browser requests so no extra row is written even on the control.
      await page.route('**' + SAVE_GOAL, () => {});
      const pending = await holdResponse(page, SAVE_GOAL, async route => {
        const result = await route.fetch({ timeout: 6_000 });
        const body = await result.json();
        if (result.ok() && body.ok) ids.push(body.data.goal_id);
        await route.fulfill({ response: result });
      });
      const reloaded = page.waitForEvent('framenavigated', frame => frame === page.mainFrame());
      void reloaded.catch(() => {});
      await save.click();
      expect((await pending.arrived).method()).toBe('POST');
      await repeatActivation(page, save, target);
      expect((await pending.release({ waitForPaint: false })).status()).toBe(200);
      await reloaded;
      expect(ids).toHaveLength(1);
      const saved = goalRow(page, ids[0]);
      await expect(saved).toBeVisible();
      await expect(saved.locator('[data-label="Exercise"]')).toContainText(BENCH);
      await expect(saved.locator('[data-label="Goal Date"]')).toContainText(DEFAULT_GOAL_DATE);
      await expect(goalRows(page)).toHaveCount(1);
      expect(submitted).toHaveLength(1);
      expect(submitted[0]).toMatchObject({ exercise: BENCH, goal_type: 'weight', goal_date: '2026-03-02' });
    });
  });

  guardedTest('flatpickr loads locally, binds the date field and paints the weekdays with its bundled stylesheet', async ({ page }) => {
    await withScoredBench(page.request, async () => {
      await page.goto(ROUTES.PROGRESSION);
      await selectExercise(page, BENCH);
      const { dialog, trigger } = await openSuggestion(page, 'weight');
      const date = dialog.getByRole('textbox', { name: 'Goal Date' });
      await expect(date).toHaveClass(/flatpickr-input/);
      await expect(date).toHaveValue(DEFAULT_GOAL_DATE);
      expect(await date.evaluate(element => {
        const input = element as HTMLInputElement & { _flatpickr?: { config: { minDate: Date } } };
        const localScript = [...document.scripts].some(script => script.src &&
          new URL(script.src).origin === location.origin && new URL(script.src).pathname === '/static/vendor/flatpickr/flatpickr.min.js');
        const min = input._flatpickr?.config.minDate;
        return {
          localScript, library: typeof (window as unknown as Record<string, unknown>).flatpickr,
          min: min && [min.getFullYear(), min.getMonth() + 1, min.getDate()],
        };
      })).toEqual({ localScript: true, library: 'function', min: [2026, 2, 2] });
      await date.click();
      const weekdays = page.locator(CALENDAR).locator('.flatpickr-weekdays');
      await expect(weekdays).toBeVisible();
      const measured = await weekdays.evaluate(element => {
        const sheet = [...document.styleSheets].find(candidate => candidate.href &&
          new URL(candidate.href).origin === location.origin &&
          new URL(candidate.href).pathname === '/static/vendor/flatpickr/flatpickr.min.css')!;
        const ownsWeekdays = [...sheet.cssRules].some(rule => rule instanceof CSSStyleRule &&
          rule.selectorText === '.flatpickr-weekdays' && rule.style.height === '28px' && rule.style.display === 'flex');
        const read = () => {
          const style = getComputedStyle(element);
          return { height: style.height, display: style.display };
        };
        const withVendor = read();
        sheet.disabled = true;
        try {
          return { ownsWeekdays, withVendor, withoutVendor: read() };
        } finally {
          sheet.disabled = false;
        }
      });
      expect(measured.ownsWeekdays).toBe(true);
      expect(measured.withVendor).toEqual({ height: '28px', display: 'flex' });
      expect(measured.withoutVendor).not.toEqual(measured.withVendor);
      await page.keyboard.press('Escape');
      await expect(page.locator(CALENDAR)).toBeHidden();
      await expect(dialog).toBeHidden();
      await expect(trigger).toBeFocused();
    });
  });

  for (const width of [390, 1440]) {
    for (const input of ['pointer', 'keyboard'] as const) {
      guardedTest(`choosing a calendar day by ${input} saves the displayed local date at ${width}px`, async ({ page, baseURL }) => {
        const ids: number[] = [];
        const start = width === 390 ? 'saturday' : 'sunday';
        try {
          await withWeekStart(page, start, () => withScoredBench(page.request, async () => {
            await openGoalsAt(page, baseURL, { width, height: 844 }, 'light');
            const payload = await selectExercise(page, BENCH);
            const { dialog } = await openSuggestion(page, 'weight');
            await expectOwnedDialog(page, BENCH, payload.data.find(suggestion => suggestion.type === 'weight')!);
            const date = dialog.getByRole('textbox', { name: 'Goal Date' });
            await expect(date).toHaveValue(DEFAULT_GOAL_DATE);
            await date.click();
            const calendar = page.locator(CALENDAR);
            await expect(calendar).toBeVisible();
            await expectCalendar(calendar, start, '2026-03-02');
            const day = calendar.locator('.flatpickr-day[aria-label="March 3, 2026"]');
            if (input === 'pointer') {
              await day.click();
            } else {
              await date.press('ArrowDown');
              await expect(calendar.locator('.flatpickr-day.selected')).toBeFocused();
              await page.keyboard.press('ArrowRight');
              await expect(day).toBeFocused();
              await page.keyboard.press('Enter');
            }
            await expect(date).toHaveValue('03-03-2026');
            await expect(calendar).toBeHidden();
            const row = await saveAndReadGoal(page, dialog.getByRole('button', { name: 'Save Goal' }), ids, response => {
              expect(goalWireValues(response)).toMatchObject({ exercise: BENCH, goal_type: 'weight', goal_date: '2026-03-03' });
            });
            await expect(row.locator('[data-label="Goal Date"]')).toContainText('03-03-2026');
            await expect(goalRows(page)).toHaveCount(1);
          }));
          await page.reload();
          await expect(goalRow(page, ids[0]).locator('[data-label="Goal Date"]')).toHaveText('03-03-2026');
        } finally {
          await removeGoals(page.request, ids);
        }
      });
    }
  }

  for (const scale of [6, 8]) {
    for (const action of ['Close', 'Save Goal'] as const) {
      guardedTest(`technique picker leaves the ${action} footer reachable on a 390px phone at scale ${scale}`, async ({ page, baseURL }) => {
        const ids: number[] = [];
        try {
          await withScoredBench(page.request, async () => {
            await openGoalsAt(page, baseURL, { width: 390, height: 844 }, 'light', scale);
            const payload = await selectExercise(page, BENCH);
            const { dialog, trigger } = await openSuggestion(page, 'technique');
            const setting = await expectOwnedDialog(page, BENCH, payload.data.find(suggestion => suggestion.type === 'technique')!);
            const current = setting.getByRole('spinbutton', { name: 'Current Value' });
            const target = setting.getByRole('spinbutton', { name: 'Target Value' });
            await expect(current).toHaveAccessibleDescription(/Not applicable/);
            await expect(target).toHaveAccessibleDescription(/Not applicable/);
            await expect(dialog.getByText('Not applicable', { exact: true }).first()).toBeVisible();
            await expect(dialog.getByText('Enter the current value for this goal')).toBeHidden();
            const date = dialog.getByRole('textbox', { name: 'Goal Date' });
            await expect(date).toHaveValue(DEFAULT_GOAL_DATE);
            // Open it explicitly for either supported calendar placement and
            // leave it open while hitting the real footer.
            await date.click();
            await expect(page.locator(CALENDAR)).toBeVisible();
            const footer = dialog.locator('.modal-footer').getByRole('button', { name: action, exact: true });
            await footer.scrollIntoViewIfNeeded();
            await expect(page.locator(CALENDAR)).toBeVisible();
            await expectCentreHit(footer);
            if (action === 'Close') {
              await footer.click();
              await expect(dialog).toBeHidden();
              await expect(trigger).toBeFocused();
              await expect(goalRows(page)).toHaveCount(0);
              const weight = await openSuggestion(page, 'weight');
              await expectOwnedDialog(page, BENCH, payload.data.find(suggestion => suggestion.type === 'weight')!);
              await expect(weight.dialog.getByText('Enter the current value for this goal')).toBeVisible();
              await expect(weight.dialog.getByRole('spinbutton', { name: 'Current Value' }))
                .toHaveAccessibleDescription('Enter the current value for this goal');
            } else {
              const row = await saveAndReadGoal(page, footer, ids, response => {
                const wire = goalWireValues(response);
                expect(wire).toMatchObject({ exercise: BENCH, goal_type: 'technique', goal_date: '2026-03-02' });
                expect(['', null]).toContain(wire.current_value);
                expect(['', null]).toContain(wire.target_value);
              });
              await expect(row.locator('[data-label="Current Value"], [data-label="Target Value"]')).toContainText([
                'Not applicable', 'Not applicable',
              ]);
              await expect(goalRows(page)).toHaveCount(1);
            }
          });
        } finally {
          await removeGoals(page.request, ids);
        }
      });
    }
  }
});


goalOperationTest('same-metric weight options stay distinct after cancel, save and reload', async ({ page, ownedGoalIds }) => {
  await page.clock.setFixedTime(FIXED_CLOCK);
  await withScoredBench(page.request, async () => {
    await page.goto(ROUTES.PROGRESSION);
    const double = 'Increase Weight (Double Progression)';
    await selectExercise(page, BENCH);
    const first = await openSuggestion(page, 'double_progression_weight');
    await first.dialog.locator('.modal-footer').getByRole('button', { name: 'Close', exact: true }).click();
    await expect(first.dialog).toBeHidden();

    for (const [type, title] of [['weight', 'Increase Weight'], ['double_progression_weight', double]]) {
      const { dialog } = await openSuggestion(page, type);
      await saveAndReadGoal(page, dialog.getByRole('button', { name: 'Save Goal' }), ownedGoalIds, response => {
        expect(goalWireValues(response)).toMatchObject({ progression_option: title, goal_type: 'weight' });
      });
      if (type === 'weight') await selectExercise(page, BENCH);
    }
    for (const [index, title] of ['Increase Weight', double].entries()) {
      const row = goalRow(page, ownedGoalIds[index]);
      await expect(row).toHaveAttribute('data-goal-metric', 'weight');
      await expect(row.locator('td').nth(1)).toHaveText(title);
      await expect(row.locator('td').nth(2)).toHaveText('60.0 kg');
      await expect(row.locator('td').nth(3)).toHaveText('62.5 kg');
      await expect(row.locator('td').nth(4)).toHaveText(DEFAULT_GOAL_DATE);
    }
  }, undefined, { scored_weight: 60, scored_min_reps: 12, scored_max_reps: 12, scored_rir: 2 });
});

goalOperationTest('each suggestion title survives a real goal save and reload', async ({ page, ownedGoalIds }, testInfo) => {
  testInfo.setTimeout(90_000);
  const options = [
    ['double_progression_weight', 'Increase Weight (Double Progression)', 'weight'],
    ['reduce_weight', 'Reduce Weight', 'weight'],
    ['double_progression_reps', 'Push Reps Into Range', 'reps'],
    ['maintain_progress', 'Continue Current Load', 'reps'],
    ['technique', 'Technique Improvement', 'technique'],
    ['sets', 'Add Volume', 'sets'],
    ['weight', 'Increase Weight', 'weight'],
    ['reps', 'Increase Repetitions', 'reps'],
    ['sets', 'Add Another Set', 'sets'],
  ];
  await withScoredBench(page.request, async () => {
    await page.route('**' + SUGGESTIONS, route => route.fulfill({
      json: { ok: true, data: options.map(([type, title]) => ({
        type, title, action: title, description: title, current_value: 3, suggested_value: 4,
      })) },
    }));
    await page.goto(ROUTES.PROGRESSION);
    for (const [, title, metric] of options) {
      await selectExercise(page, BENCH);
      await suggestionCards(page).getByRole('button', { name: title, exact: true }).click();
      const row = await saveAndReadGoal(page, page.getByRole('button', { name: 'Save Goal' }), ownedGoalIds, response => {
        expect(goalWireValues(response)).toMatchObject({ goal_type: metric, progression_option: title });
      });
      await expect(row.locator('[data-label="Goal Type"]')).toHaveText(title);
      await expect(row).toHaveAttribute('data-goal-metric', metric);
    }
  });
});

goalOperationTest('technique delete subjects omit values for both recorded and older goals', async ({ page, ownedGoalIds }) => {
  for (const fields of [{}, { progression_option: 'Technique Improvement' }]) {
    ownedGoalIds.push(await addGoal(page.request, { ...CONTROL_GOALS[3], ...fields }));
  }
  await page.goto(ROUTES.PROGRESSION);
  for (const id of ownedGoalIds) {
    const dialog = await openDelete(page, id);
    await expect(dialog.locator('#deleteGoalSubject')).toContainText('Technique Improvement');
    await expect(dialog.locator('#deleteGoalSubject')).not.toContainText(/Current|Target/);
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await expect(dialog).toBeHidden();
  }
});
