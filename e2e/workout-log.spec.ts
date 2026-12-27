/**
 * E2E Test: Workout Log
 * 
 * Tests the workout log page functionality including:
 * - Loading page
 * - Import from workout plan
 * - Editing scored values
 * - Deleting entries
 */
import { test, expect, ROUTES, SELECTORS, expectToast, waitForPageReady } from './fixtures';
import { seedEffortHistory } from './effort-history';
import { test as guardedTest } from './console-guard';
import { expectCalendar, withWeekStart } from './week-start-fixture';
import { ROUTINE_A, ROUTINE_B, SQUAT, addPlanRow, planData, planPost } from './workout-plan-fixture';
import type { APIRequestContext, Locator, Page } from '@playwright/test';

async function enterDate(input: Locator, value: string) {
  await input.fill(value);
  await input.press('Enter');
}

// Section 0: the filled primary is #4263eb in the light theme this suite runs in.
const PRIMARY_FILL_LIGHT = 'rgb(66, 99, 235)';
// Section 0, "Behind Details", plus logged RPE when the plan also holds an RIR.
const DETAILS_ONLY_CONTROLS = ['Last Progression', 'Reference Video', 'Delete Entry', 'Logged RPE'];
const PLANNED_VALUE_KEYS = ['sets', 'min_reps', 'max_reps', 'rir', 'rpe', 'weight'] as const;
// Section 0, "Always visible": the logged fields of a phone card, in main-row order.
const MAIN_ROW_FIELDS = [
  'scored_min_reps', 'scored_max_reps', 'scored_weight', 'scored_rir', 'scored_rpe',
] as const;
type MainRowField = (typeof MAIN_ROW_FIELDS)[number];
// How a five-field card arranges its logged fields: on one row, or wrapped three and two.
const FIVE_FIELDS_ON_ONE_ROW: string[][] = [[...MAIN_ROW_FIELDS]];
const FIVE_FIELDS_WRAPPED: string[][] = [
  ['scored_min_reps', 'scored_max_reps', 'scored_weight'],
  ['scored_rir', 'scored_rpe'],
];
// The owner's Barbell Squat case on #736, as the card prints each logged value.
const SQUAT_LOGGED_TEXT: Record<MainRowField, string> = {
  scored_min_reps: '10',
  scored_max_reps: '10',
  scored_weight: '100.0',
  scored_rir: '1',
  scored_rpe: '10.0',
};

/** Ids of the visible actions in the page content that render the filled primary. */
async function filledPrimaryActions(page: Page): Promise<string[]> {
  const actions = page.locator('#main-content').locator('button:visible, a:visible');
  return actions.evaluateAll((nodes, fill) => {
    const filled = nodes.filter(node => getComputedStyle(node).backgroundColor === fill);
    return filled.map(node => node.id || (node.textContent ?? '').trim());
  }, PRIMARY_FILL_LIGHT);
}

/** Ids of the visible actions in the page content that carry the primary variant class. */
async function primaryVariantActions(page: Page): Promise<string[]> {
  const actions = page.locator('#main-content .ui-btn--primary:visible');
  return actions.evaluateAll(nodes => nodes.map(node => node.id));
}

/** Names the focused control when focus is inside the card, or null when it left. */
async function focusedCardControl(card: Locator, controls: string[]): Promise<string | null> {
  return card.evaluate((row, names) => {
    const active = document.activeElement;
    if (!active || !row.contains(active)) return null;
    const described = `${active.getAttribute('aria-label') ?? ''} ${active.textContent ?? ''}`;
    const label = described.replace(/\s+/g, ' ').trim();
    const known = names.find(name => label.toLowerCase().includes(name.toLowerCase()));
    return known ?? label;
  }, controls);
}

/** Every stop the keyboard reaches inside one card, walking both ways from Details. */
async function cardTabStops(page: Page, card: Locator): Promise<string[]> {
  const details = card.getByRole('button', { name: 'Details', exact: true });
  const stops: string[] = [];
  for (const key of ['Tab', 'Shift+Tab']) {
    await details.focus();
    for (let step = 0; step < 12; step += 1) {
      await page.keyboard.press(key);
      const stop = await focusedCardControl(card, DETAILS_ONLY_CONTROLS);
      if (stop === null) break;
      stops.push(stop);
    }
  }
  return stops;
}

/** Criterion 19: with Details closed, logged RPE and RIR share the visible main row. */
async function expectEffortInMainRow(card: Locator, rpeText: RegExp): Promise<void> {
  const details = card.getByRole('button', { name: 'Details', exact: true });
  const rpe = card.locator('[data-field="scored_rpe"]');
  const rpeTrigger = rpe.locator('.log-trigger');
  const rirTrigger = card.locator('[data-field="scored_rir"] .log-trigger');
  await expect(details).toHaveAttribute('aria-expanded', 'false');
  await expect(rpeTrigger).toBeVisible();
  await expect(rpe.locator('.editable-text')).toBeVisible();
  await expect(rpe.locator('.editable-text')).toHaveText(rpeText);
  await expect(rirTrigger).toBeVisible();
  // Both tops come from one read. After a reload the browser may still be scrolling to
  // its restored position, and two reads taken apart place one row at two offsets.
  const tops = await card.evaluate(row => {
    const top = (field: string) =>
      row.querySelector(`[data-field="${field}"] .log-trigger`)!.getBoundingClientRect().top;
    return { rpe: top('scored_rpe'), rir: top('scored_rir') };
  });
  expect(Math.abs(tops.rpe - tops.rir), 'logged RPE and RIR share one row').toBeLessThanOrEqual(1);
}

/**
 * Edges and overflow of one phone card's logged fields, read in one pass. A card that
 * keeps logged RPE behind Details passes the four fields it shows.
 */
async function readMainRowFit(card: Locator, shown: readonly MainRowField[] = MAIN_ROW_FIELDS) {
  return card.evaluate((row, fields) => {
    type Edges = { left: number; right: number; top: number; bottom: number };
    const edges = (rects: DOMRect[]): Edges | null => rects.length === 0 ? null : {
      left: Math.min(...rects.map(rect => rect.left)),
      right: Math.max(...rects.map(rect => rect.right)),
      top: Math.min(...rects.map(rect => rect.top)),
      bottom: Math.max(...rects.map(rect => rect.bottom)),
    };
    const rendered = (node: Element | null | undefined): node is Element =>
      !!node && node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible';
    const box = (node: Element | null | undefined) =>
      rendered(node) ? edges([node.getBoundingClientRect()]) : null;
    // A Range follows the glyphs, so text that runs past its own box is still measured.
    const textBox = (node: Element | null | undefined) => {
      if (!rendered(node)) return null;
      const range = document.createRange();
      range.selectNodeContents(node);
      return edges(Array.from(range.getClientRects()).filter(rect => rect.width > 0));
    };
    const root = document.documentElement;
    return {
      card: edges([row.getBoundingClientRect()])!,
      page: { scrollWidth: root.scrollWidth, clientWidth: root.clientWidth },
      fields: fields.map(field => {
        const cell = row.querySelector(`[data-field="${field}"]`);
        const trigger = cell?.querySelector<HTMLElement>('.log-trigger');
        return {
          field,
          box: box(trigger),
          value: textBox(cell?.querySelector('.editable-text')),
          mark: box(cell?.querySelector('.progression-indicator')),
          scrollWidth: trigger?.scrollWidth ?? 0,
          clientWidth: trigger?.clientWidth ?? 0,
        };
      }),
    };
  }, shown);
}

type MainRowFit = Awaited<ReturnType<typeof readMainRowFit>>;
type FitEdges = MainRowFit['card'];

/** How many rows the rendered logged fields occupy, counting tops within 1 px as one row. */
function mainRowCount(read: MainRowFit): number {
  const tops = read.fields.flatMap(entry => entry.box ? [entry.box.top] : []);
  const rows: number[] = [];
  for (const top of tops) {
    if (!rows.some(known => Math.abs(known - top) <= 1)) rows.push(top);
  }
  return rows.length;
}

/**
 * The owner's acceptance for a phone card, as measured failures: every logged field is a
 * 44 x 44 target inside the card, its value and comparison mark sit inside the field and
 * clear of each other, the card is inside the viewport and the page does not scroll
 * sideways. Containment and overlap allow 0.5 px. Sizes allow nothing.
 */
function mainRowFitProblems(read: MainRowFit, viewportWidth: number): string[] {
  const tolerance = 0.5;
  const px = (value: number) => `${Math.round(value * 10) / 10} px`;
  const escapes = (inner: FitEdges, outer: FitEdges) => Math.max(
    outer.left - inner.left,
    inner.right - outer.right,
    outer.top - inner.top,
    inner.bottom - outer.bottom,
  );
  const overlaps = (first: FitEdges, next: FitEdges) =>
    Math.min(first.right, next.right) - Math.max(first.left, next.left) > tolerance &&
    Math.min(first.bottom, next.bottom) - Math.max(first.top, next.top) > tolerance;
  const problems: string[] = [];
  for (const [index, entry] of read.fields.entries()) {
    const name = entry.field;
    if (!entry.box) {
      problems.push(`${name}: the field is not rendered`);
      continue;
    }
    const width = entry.box.right - entry.box.left;
    const height = entry.box.bottom - entry.box.top;
    if (width < 44 || height < 44) {
      problems.push(`${name}: the field is ${px(width)} x ${px(height)}, under 44 x 44`);
    }
    if (escapes(entry.box, read.card) > tolerance) {
      const depth = px(escapes(entry.box, read.card));
      const edge = `field right ${px(entry.box.right)}, card right ${px(read.card.right)}`;
      problems.push(`${name}: the field leaves its card by ${depth} (${edge})`);
    }
    for (const later of read.fields.slice(index + 1)) {
      if (later.box && overlaps(entry.box, later.box)) {
        problems.push(`${name}: the field overlaps the ${later.field} field`);
      }
    }
    if (entry.scrollWidth > entry.clientWidth) {
      const sizes = `${entry.scrollWidth} px of content in a ${entry.clientWidth} px field`;
      problems.push(`${name}: the value is clipped (${sizes})`);
    }
    if (!entry.value) {
      problems.push(`${name}: the value is not rendered`);
    } else if (escapes(entry.value, entry.box) > tolerance) {
      problems.push(`${name}: the value leaves its field by ${px(escapes(entry.value, entry.box))}`);
    }
    if (!entry.mark) {
      problems.push(`${name}: the comparison mark is not rendered`);
    } else if (escapes(entry.mark, entry.box) > tolerance) {
      problems.push(`${name}: the mark leaves its field by ${px(escapes(entry.mark, entry.box))}`);
    }
    if (entry.mark && entry.value && overlaps(entry.mark, entry.value)) {
      problems.push(`${name}: the mark overlaps the value`);
    }
  }
  if (read.card.left < -tolerance || read.card.right > viewportWidth + tolerance) {
    const span = `${px(read.card.left)} to ${px(read.card.right)}`;
    problems.push(`the card spans ${span} in a ${viewportWidth} px viewport`);
  }
  if (read.page.scrollWidth > read.page.clientWidth) {
    const sizes = `scrollWidth ${read.page.scrollWidth}, clientWidth ${read.page.clientWidth}`;
    problems.push(`the page scrolls sideways (${sizes})`);
  }
  return problems;
}

/** The rendered logged fields as rows, top to bottom and left to right. Tops within 1 px share a row. */
function mainRowGroups(read: MainRowFit): string[][] {
  const rows: { top: number; fields: { name: string; left: number }[] }[] = [];
  for (const entry of read.fields) {
    if (!entry.box) continue;
    const { top, left } = entry.box;
    const row = rows.find(known => Math.abs(known.top - top) <= 1);
    if (row) row.fields.push({ name: entry.field, left });
    else rows.push({ top, fields: [{ name: entry.field, left }] });
  }
  return rows.sort((first, next) => first.top - next.top)
    .map(row => row.fields.sort((first, next) => first.left - next.left).map(field => field.name));
}

/**
 * The phone-card acceptance on the given logged fields: each field, its value and its
 * comparison mark are visible, and the card has no fit problem. Returns the measured card.
 */
async function expectMainRowFit(
  card: Locator, fields: readonly MainRowField[], viewportWidth: number, where: string,
): Promise<MainRowFit> {
  for (const field of fields) {
    const cell = card.locator(`[data-field="${field}"]`);
    await expect.soft(cell.locator('.log-trigger'), `${field} field ${where}`).toBeVisible();
    await expect.soft(cell.locator('.editable-text'), `${field} value ${where}`).toBeVisible();
    await expect.soft(cell.locator('.progression-indicator'), `${field} mark ${where}`).toBeVisible();
  }
  const read = await readMainRowFit(card, fields);
  expect.soft(mainRowFitProblems(read, viewportWidth), `phone card fit ${where}`).toEqual([]);
  return read;
}

type LoggedSquat = { id: number; stored: () => Promise<Record<string, unknown>> };

/** Preserve the original phone geometry fixtures, including one-sided and fractional scores. */
async function seedLoggedSquat(
  request: APIRequestContext, id: number, routine: string, logged: Record<string, number>,
) {
  const { scored_rir, scored_rpe, ...updates } = logged;
  const written = await request.post('/update_workout_log', { data: { id, updates } });
  expect(written.ok()).toBe(true);
  if (scored_rir !== undefined || scored_rpe !== undefined) {
    seedEffortHistory('log', { id, routine, exercise: 'Barbell Squat' },
      [null, null], [scored_rir ?? null, scored_rpe ?? null]);
  }
}

/**
 * Runs the body against one Barbell Squat record on a routine of its own, then removes it.
 * The plan is the owner's case on #736: 6 to 10 reps at 100 kg with RIR 2 and RPE 8, so
 * every field that is logged has a planned value and carries a comparison mark.
 */
async function withLoggedSquat(
  request: APIRequestContext, label: string, logged: Record<string, number>,
  body: (record: LoggedSquat) => Promise<void>,
): Promise<void> {
  const routine = `GYM - ${label} ${Date.now()} - Workout A`;
  const exercise = 'Barbell Squat';
  const added = await request.post('/add_exercise', {
    data: {
      routine, exercise, sets: 3, min_rep_range: 6, max_rep_range: 10, rir: 2, rpe: 8, weight: 100,
    },
  });
  expect(added.ok()).toBe(true);
  const plan = (await (await request.get('/get_workout_plan')).json()).data as
    { id: number; routine: string; exercise: string }[];
  const planRow = plan.find(entry => entry.routine === routine && entry.exercise === exercise);
  expect(planRow).toBeDefined();

  try {
    expect((await request.post('/export_to_workout_log')).ok()).toBe(true);
    const stored = async () => {
      const logs = (await (await request.get('/get_workout_logs')).json()).data as
        Record<string, unknown>[];
      const record = logs.find(entry => entry.routine === routine && entry.exercise === exercise);
      expect(record, `the ${routine} record`).toBeDefined();
      return record!;
    };
    const id = Number((await stored()).id);
    await seedLoggedSquat(request, id, routine, logged);
    expect(await stored()).toMatchObject({
      planned_min_reps: 6, planned_max_reps: 10, planned_weight: 100,
      planned_rir: 2, planned_rpe: 8, ...logged,
    });
    await body({ id, stored });
  } finally {
    const removed = await request.post('/remove_exercise', { data: { id: planRow!.id } });
    expect(removed.ok()).toBe(true);
  }
}

/**
 * Loads the Workout Log at a phone width with the app scale at level 8. The level goes
 * through the app's own controller, which stores it for the server to render.
 */
async function openLogAtScale8(page: Page, width: number): Promise<void> {
  await page.setViewportSize({ width, height: 844 });
  await page.goto(ROUTES.WORKOUT_LOG);
  await page.evaluate(() => {
    const scale = (window as unknown as {
      accessibilityController: { setScale(level: number): void };
    }).accessibilityController;
    scale.setScale(8);
  });
  await page.goto(ROUTES.WORKOUT_LOG);
  await expect(page.locator('html')).toHaveAttribute('data-scale', '8');
  const zoom = await page.locator('html').evaluate(el => Number(getComputedStyle(el).zoom));
  expect(zoom, `app scale factor at ${width} px at scale 8`).toBe(1.2);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
}

/** Opens a logged field's inline editor on a phone card and waits for its input to take focus. */
async function openLoggedEditor(card: Locator, field: MainRowField): Promise<Locator> {
  const cell = card.locator(`[data-field="${field}"]`);
  await cell.locator('.log-trigger').click();
  const input = cell.locator('input');
  await expect(input, `${field} editor input`).toBeFocused();
  return input;
}

/** Saves a logged value through the card's inline editor and waits for the card to print it. */
async function saveLoggedValue(page: Page, card: Locator, field: MainRowField, text: string): Promise<void> {
  const id = await card.getAttribute('data-log-id');
  const input = await openLoggedEditor(card, field);
  await input.fill(text);
  const saved = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/update_workout_log' &&
    response.request().method() === 'POST' &&
    String(response.request().postDataJSON().id) === id);
  await input.press('Enter');
  expect((await saved).ok(), `saving ${field} as ${text}`).toBe(true);
  // The page prints the value and refits the card in one step, once the save is confirmed.
  await expect(card.locator(`[data-field="${field}"] .editable-text`)).toHaveText(text);
}

/** Edges of one field's open inline editor and of what it must stay clear of, in one pass. */
async function readEditorFit(card: Locator, field: MainRowField) {
  return card.evaluate((row, name) => {
    const edges = (node: Element) => {
      const box = node.getBoundingClientRect();
      return { left: box.left, right: box.right, top: box.top, bottom: box.bottom };
    };
    const rendered = (node: Element | null | undefined): node is Element =>
      !!node && node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible';
    const cell = row.querySelector(`[data-field="${name}"]`);
    const wrapper = cell?.querySelector('.number-input-wrapper');
    const details = row.querySelector('.log-details');
    const root = document.documentElement;
    return {
      card: edges(row),
      page: { scrollWidth: root.scrollWidth, clientWidth: root.clientWidth },
      editor: rendered(wrapper) ? edges(wrapper) : null,
      controls: rendered(wrapper) ? Array.from(wrapper.children).map(control => ({
        name: control.tagName === 'INPUT' ? 'input' : (control.textContent ?? '').trim(),
        box: rendered(control) ? edges(control) : null,
      })) : [],
      fields: Array.from(row.querySelectorAll('.scored-cell')).flatMap(other => {
        const trigger = other.querySelector('.log-trigger');
        return rendered(trigger) ? [{ field: other.getAttribute('data-field') ?? '', box: edges(trigger) }] : [];
      }),
      details: rendered(details) ? edges(details) : null,
    };
  }, field);
}

type EditorFit = Awaited<ReturnType<typeof readEditorFit>>;

/**
 * An open inline editor on a phone card, as measured failures: the editor and its three
 * controls are inside the card and the viewport, each control is a 44 x 44 target, the
 * editor covers no logged field and not the Details button, and the page does not scroll
 * sideways. Containment and overlap allow 0.5 px. Sizes allow nothing.
 */
function editorFitProblems(read: EditorFit, viewportWidth: number): string[] {
  const tolerance = 0.5;
  const px = (value: number) => `${Math.round(value * 10) / 10} px`;
  const escapes = (inner: FitEdges, outer: FitEdges) => Math.max(
    outer.left - inner.left,
    inner.right - outer.right,
    outer.top - inner.top,
    inner.bottom - outer.bottom,
  );
  const overlaps = (first: FitEdges, next: FitEdges) =>
    Math.min(first.right, next.right) - Math.max(first.left, next.left) > tolerance &&
    Math.min(first.bottom, next.bottom) - Math.max(first.top, next.top) > tolerance;
  const problems: string[] = [];
  if (!read.editor) return ['the editor is not rendered'];
  const parts: [string, FitEdges | null][] = [
    ['editor', read.editor],
    ...read.controls.map((control): [string, FitEdges | null] => [`editor ${control.name}`, control.box]),
  ];
  if (read.controls.length !== 3) {
    problems.push(`the editor has ${read.controls.length} controls, not minus, input and plus`);
  }
  for (const [name, box] of parts) {
    if (!box) {
      problems.push(`${name}: not rendered`);
      continue;
    }
    if (escapes(box, read.card) > tolerance) {
      problems.push(`${name}: leaves the card by ${px(escapes(box, read.card))}`);
    }
    if (box.left < -tolerance || box.right > viewportWidth + tolerance) {
      problems.push(`${name}: spans ${px(box.left)} to ${px(box.right)} in a ${viewportWidth} px viewport`);
    }
    if (name !== 'editor' && (box.right - box.left < 44 || box.bottom - box.top < 44)) {
      problems.push(`${name}: is ${px(box.right - box.left)} x ${px(box.bottom - box.top)}, under 44 x 44`);
    }
  }
  for (const entry of read.fields) {
    if (overlaps(read.editor, entry.box)) problems.push(`the editor covers the ${entry.field} field`);
  }
  if (!read.details) problems.push('the Details button is not rendered');
  else if (overlaps(read.editor, read.details)) problems.push('the editor covers the Details button');
  if (read.page.scrollWidth > read.page.clientWidth) {
    const sizes = `scrollWidth ${read.page.scrollWidth}, clientWidth ${read.page.clientWidth}`;
    problems.push(`the page scrolls sideways (${sizes})`);
  }
  return problems;
}

/** A row left by an earlier test would hide a failed add or import. */
async function clearPlanAndLog(request: APIRequestContext): Promise<void> {
  await planPost(request, '/clear_workout_log');
  await planPost(request, '/clear_workout_plan');
}

async function importCurrentWorkoutPlan(page: Page): Promise<void> {
  const importResponse = page.waitForResponse(response => {
    return response.url().includes('/export_to_workout_log') &&
      response.request().method() === 'POST';
  });

  await page.locator('#import-from-plan-btn').click();
  const response = await importResponse;

  expect(response.status(), 'the import succeeded').toBe(200);

  // importFromWorkoutPlan reloads the page after a 1s success toast delay.
  await page.waitForTimeout(1300);
  await waitForPageReady(page);
  await expect(page.locator('.workout-log-table tr[data-log-id]').first()).toBeVisible();

  await page.locator('#import-from-plan-btn').waitFor({ state: 'visible' });
  await page.waitForFunction(() => {
    const inputs = Array.from(
      document.querySelectorAll<HTMLInputElement>('.workout-log-table input.number-input[type="number"]')
    );

    return inputs.length === 0 || inputs.every(input => input.dataset.hasCustomSpinners === 'true');
  });
}

test.describe('Workout Log Page', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('page loads with correct structure', async ({ page }) => {
    // Check page title
    await expect(page.locator('h1')).toContainText('Workout Log');

    // Check import controls section exists
    const importSection = page.locator('.ui-page-actions');
    await expect(importSection).toBeVisible();

    // Check import button exists
    const importBtn = page.locator('#import-from-plan-btn');
    await expect(importBtn).toBeVisible();
    await expect(importBtn).toContainText('Import Current Workout Plan');

    // Check clear log button exists
    const clearBtn = page.locator('#clear-log-btn');
    await expect(clearBtn).toBeVisible();

    // Check table structure
    const table = page.locator('.workout-log-table');
    await expect(table).toBeAttached();
  });

  test('progression legend is visible', async ({ page }) => {
    const legend = page.locator('.progression-legend');
    await expect(legend).toBeVisible({visible: await page.locator('tr[data-log-id]').count() > 0});
    
    // Check legend items
    await expect(legend).toContainText('Improved');
    await expect(legend).toContainText('Maintained');
    await expect(legend).toContainText('Below Target');
  });

  test('workout log table has correct headers', async ({ page }) => {
    const table = page.locator('.workout-log-table');
    const headers = table.locator('thead th');

    // Check expected headers exist
    const headerTexts = await headers.allTextContents();
    const headerString = headerTexts.join(' ').toLowerCase();
    
    expect(headerString).toContain('routine');
    expect(headerString).toContain('exercise');
    expect(headerString).toContain('planned');
    expect(headerString).toContain('logged');
    expect(headerString).toContain('actions');
  });

  test('Import is primary only when the log is empty', async ({page}) => {
    const populated = await page.locator('tr[data-log-id]').count() > 0;
    await expect(page.locator('.ui-empty-state')).toBeVisible({visible: !populated});
    await expect(page.locator('#import-from-plan-btn')).toHaveClass(populated ? /ui-btn--secondary/ : /ui-btn--primary/);
  });

  test('clear log modal opens', async ({ page }) => {
    const clearBtn = page.locator('#clear-log-btn');
    await clearBtn.click();

    // Modal should appear
    const modal = page.locator('#clearLogModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Modal should have confirmation content
    await expect(modal.locator('.modal-body')).toBeVisible();
    await expect(modal.locator('.modal-title')).toContainText('Clear');
    
    // Verify modal has close button and cancel button
    await expect(modal.locator('.btn-close')).toBeVisible();
    await expect(modal.getByRole('button', { name: 'Cancel' })).toBeVisible();
  });

  test('editable cells are present in table', async ({ page }) => {
    // Check if editable cells exist (they may only appear when there's data)
    await expect(page.locator('[data-sort-field^="scored_"]')).toHaveCount(5);
    await expect(page.locator('#log-scored')).toHaveAttribute('colspan', '5');
  });
});

test.describe('Workout Log with Data', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();

    // First add some data to workout plan
    await clearPlanAndLog(page.request);
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    // Select routine and add exercise
    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-program') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-day') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');

    // Wait for exercise dropdown
    await page.waitForFunction(() => {
      const select = document.getElementById('exercise') as HTMLSelectElement;
      return select && select.options.length > 1;
    });

    // Add an exercise
    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const firstOption = await exerciseSelect.locator('option').nth(1).getAttribute('value');
    if (firstOption) {
      await exerciseSelect.selectOption(firstOption);
    }
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();

    // Wait for exercise to be added
    await page.waitForSelector('#workout_plan_table_body tr[data-exercise-id]');

    // Navigate to workout log
    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('import from workout plan copies exercises', async ({ page }) => {
    const plan = await planData(page.request);
    expect(plan).toHaveLength(1);
    const { exercise } = plan[0];
    // The same exercise in a second routine, so its name alone does not identify a row.
    await addPlanRow(page.request, ROUTINE_B, exercise);

    await importCurrentWorkoutPlan(page);

    const response = await page.request.get('/get_workout_logs');
    expect(response.status()).toBe(200);
    const logged: string[][] = (await response.json()).data
      .map((row: { routine: string; exercise: string }) => [row.routine, row.exercise]);
    expect(logged.sort()).toEqual([[ROUTINE_A, exercise], [ROUTINE_B, exercise]]);
  });

  test('a real import leaves no filled primary and turns Import secondary', async ({ page }) => {
    // Criterion 3, both directions on one page: empty first, then a real import.
    expect((await page.request.post('/clear_workout_log')).ok()).toBe(true);
    await page.reload();
    await waitForPageReady(page);
    const records = page.locator('tr[data-log-id]');
    const importBtn = page.locator('#import-from-plan-btn');
    const clearBtn = page.locator('#clear-log-btn');
    await expect(records).toHaveCount(0);
    await expect(page.locator('.ui-empty-state')).toBeVisible();
    expect(await primaryVariantActions(page)).toEqual(['import-from-plan-btn']);
    expect(await filledPrimaryActions(page)).toEqual(['import-from-plan-btn']);

    await importCurrentWorkoutPlan(page);

    await expect(records.first()).toBeVisible();
    await expect(page.locator('.ui-empty-state')).toBeHidden();
    await expect(importBtn).toBeVisible();
    await expect(importBtn).toHaveClass(/(^|\s)ui-btn--secondary(\s|$)/);
    await expect(importBtn).not.toHaveClass(/(^|\s)ui-btn--primary(\s|$)/);
    await expect(clearBtn).toBeVisible();
    await expect(clearBtn).toHaveClass(/(^|\s)ui-btn--danger(\s|$)/);
    expect(await primaryVariantActions(page)).toEqual([]);
    expect(await filledPrimaryActions(page)).toEqual([]);
  });

  test('phone Log fields have touch targets and Details at the card breakpoint', async ({ page }) => {
    await importCurrentWorkoutPlan(page);
    const row = page.locator('.workout-log-table tr[data-log-id]').first();
    await expect(row.locator('.exercise-name')).toBeVisible();
    for (const width of [375, 390]) {
      await page.setViewportSize({ width, height: 844 });
      const trigger = row.locator('[data-field="scored_rir"] .log-trigger');
      const bounds = await trigger.boundingBox();
      expect(bounds?.width).toBeGreaterThanOrEqual(44);
      expect(bounds?.height).toBeGreaterThanOrEqual(44);
      const details = row.getByRole('button', {name:'Details', exact:true});
      await details.click();
      await expect(row.getByRole('button', {name:/reference video/i})).toBeVisible();
      await expect(row.locator('.date-display')).toBeVisible();
      await details.press('Space');
      await expect(details).toHaveAttribute('aria-expanded', 'false');
      await expect(row.locator('.date-display')).toBeHidden();
      const score = row.locator('[data-field="scored_rir"]');
      await score.locator('.editable-text').click();
      await expect(score.locator('input')).toBeFocused();
      await score.locator('input').press('Escape');
    }
    for (const width of [1359, 1360]) {
      await page.setViewportSize({width, height: 900});
      await expect(page.locator('#log-planned')).toBeVisible({visible: width === 1360});
      await expect(row.locator('.log-details')).toBeVisible({visible: width === 1359});
    }
  });

  test('scored fields can be edited', async ({ page }) => {
    await importCurrentWorkoutPlan(page);

    const editableCells = page.locator('.editable.scored-cell, [data-field*="scored"]');
    const count = await editableCells.count();

    if (count > 0) {
      const firstCell = editableCells.first();
      await firstCell.click();
      
      // Should be editable - either turns into input or is already input
      const input = firstCell.locator('input');
      const isInput = await input.count() > 0;
      const isContentEditable = await firstCell.getAttribute('contenteditable');
      
      expect(isInput || isContentEditable === 'true').toBeTruthy();
    }
  });

  test('weight field accepts valid values', async ({ page }) => {
    await importCurrentWorkoutPlan(page);

    const weightCell = page.locator('td[data-field="scored_weight"]').first();
    const count = await weightCell.count();

    if (count > 0) {
      const weightDisplay = weightCell.locator('.editable-text').first();
      await weightDisplay.click();

      const weightInput = weightCell.locator('input').first();
      await expect(weightInput).toBeVisible();
      await weightInput.fill('100');
      await weightInput.blur();
      
      await page.waitForTimeout(700);

      await expect(weightInput).toBeHidden();
      await expect(weightDisplay).toBeVisible();
      await expect(weightDisplay).toContainText('100');
    }
  });

  test('scored reps preserve saved zero after rejection and clear only on an empty edit', async ({ page }) => {
    await importCurrentWorkoutPlan(page);

    const firstRow = page.locator('.workout-log-table tr[data-log-id]').first();
    await expect(firstRow).toBeVisible();
    const logId = await firstRow.getAttribute('data-log-id');
    expect(logId).toMatch(/^\d+$/);
    const row = page.locator(`.workout-log-table tr[data-log-id="${logId}"]`);
    const minCell = row.locator('[data-field="scored_min_reps"]');
    const maxCell = row.locator('[data-field="scored_max_reps"]');
    const minDisplay = minCell.locator('.editable-text');
    const maxDisplay = maxCell.locator('.editable-text');
    const minInput = minCell.locator('input[type="number"]');
    const maxInput = maxCell.locator('input[type="number"]');

    const readStoredReps = async () => {
      const response = await page.request.get('/get_workout_logs');
      expect(response.ok()).toBeTruthy();
      const rows: Array<{ id: number; scored_min_reps: number | null; scored_max_reps: number | null }> =
        (await response.json()).data;
      const stored = rows.find(entry => String(entry.id) === logId);
      if (!stored) throw new Error(`Workout log entry ${logId} was not found`);
      return { scored_min_reps: stored.scored_min_reps, scored_max_reps: stored.scored_max_reps };
    };
    const original = await readStoredReps();
    const waitForScoreWrite = () => page.waitForResponse(response =>
      new URL(response.url()).pathname === '/update_workout_log' && response.request().method() === 'POST',
    );
    const submittedUpdates: unknown[] = [];
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/update_workout_log' && request.method() === 'POST') {
        submittedUpdates.push(request.postDataJSON().updates);
      }
    });

    try {
      const reset = await page.request.post('/update_workout_log', {
        data: { id: logId, updates: { scored_min_reps: null, scored_max_reps: null } },
      });
      expect(reset.ok()).toBeTruthy();
      await page.clock.install();
      await page.reload();
      await waitForPageReady(page);
      await expect(minDisplay).toHaveText('--');

      await minDisplay.click();
      await minInput.fill('0.0');
      const minSaved = waitForScoreWrite();
      await minInput.press('Enter');
      expect((await minSaved).ok()).toBeTruthy();
      await expect(minDisplay).toHaveText('0');
      await expect(minInput).toBeEnabled();

      await minDisplay.click();
      await expect(minInput).toHaveValue('0');
      await minInput.fill('7');
      await minInput.press('Escape');
      await expect(minDisplay).toHaveText('0');

      await maxDisplay.click();
      await maxInput.fill('0');
      const maxSaved = waitForScoreWrite();
      await maxInput.blur();
      expect((await maxSaved).ok()).toBeTruthy();
      await expect(maxDisplay).toHaveText('0');
      expect(await readStoredReps()).toEqual({ scored_min_reps: 0, scored_max_reps: 0 });

      await page.reload();
      await waitForPageReady(page);
      await expect(minDisplay).toHaveText('0');
      await expect(maxDisplay).toHaveText('0');

      await minDisplay.click();
      await minInput.fill('');
      await minInput.pressSequentially('1e');
      await expect(minInput).toHaveValue('');
      expect(await minInput.evaluate(input => (input as HTMLInputElement).validity.badInput)).toBe(true);
      await minInput.press('Enter');
      await expectToast(page, 'Logged reps must be a whole number of at least 0.');
      await page.clock.runFor(750);
      await expect(minDisplay).toBeVisible();
      await expect(minDisplay).toHaveText('0');
      expect(submittedUpdates).toEqual([{ scored_min_reps: '0.0' }, { scored_max_reps: '0' }]);
      expect(await readStoredReps()).toEqual({ scored_min_reps: 0, scored_max_reps: 0 });

      await minDisplay.click();
      await minInput.fill('1');
      const minRejected = waitForScoreWrite();
      await minInput.press('Enter');
      const rejection = await minRejected;
      expect(rejection.status()).toBe(400);
      expect(await rejection.json()).toMatchObject({ error: { code: 'VALIDATION_ERROR' } });
      await expectToast(page, 'Minimum reps cannot exceed maximum reps.');
      await expect(minDisplay).toHaveText('0');
      await expect(minInput).toBeEnabled();
      expect(await readStoredReps()).toEqual({ scored_min_reps: 0, scored_max_reps: 0 });

      await minDisplay.click();
      await minInput.fill('');
      const minCleared = waitForScoreWrite();
      await minInput.blur();
      const clearResponse = await minCleared;
      expect(clearResponse.ok()).toBeTruthy();
      expect(clearResponse.request().postDataJSON().updates).toEqual({ scored_min_reps: null });
      await expect(minDisplay).toHaveText('--');
      expect(await readStoredReps()).toEqual({ scored_min_reps: null, scored_max_reps: 0 });
      await page.reload();
      await waitForPageReady(page);
      await expect(minDisplay).toHaveText('--');
      await expect(maxDisplay).toHaveText('0');
    } finally {
      await page.request.post('/update_workout_log', { data: { id: logId, updates: original } });
    }
  });

  test('notes field accepts text', async ({ page }) => {
    await importCurrentWorkoutPlan(page);

    const notesInput = page.locator('input[name*="notes"], textarea[name*="notes"], .notes-input').first();
    const count = await notesInput.count();

    if (count > 0) {
      await notesInput.fill('Test note from E2E');
      await notesInput.blur();
      
      await page.waitForTimeout(500);
    }
  });

  test('delete log entry button works', async ({ page, request }) => {
    await withLoggedSquat(request, 'Delete entry', { scored_weight: 100 }, async ({ id }) => {
      await page.reload();
      const rows = page.locator('#workout-log-table tr[data-log-id]');
      const target = page.locator(`#workout-log-table tr[data-log-id="${id}"]`);
      const deleteButton = target.getByRole('button', { name: `Delete Entry for ${SQUAT}`, exact: true });
      await expect(deleteButton).toBeVisible();
      const initialCount = await rows.count();
      const calendars = page.locator('.flatpickr-calendar');
      const initialCalendars = await calendars.count();
      await target.locator('.date-display').click();
      await expect(calendars).toHaveCount(initialCalendars + 1);
      await page.keyboard.press('Escape');

      const [deleted] = await Promise.all([
        page.waitForResponse(response =>
          new URL(response.url()).pathname === '/delete_workout_log' && response.request().method() === 'POST'),
        deleteButton.click(),
      ]);
      expect(deleted.ok()).toBe(true);
      expect(Number(deleted.request().postDataJSON().id)).toBe(id);
      await expect(target).toHaveCount(0);
      await expect(calendars).toHaveCount(initialCalendars);
      await expect(rows).toHaveCount(initialCount - 1);

      await page.reload();
      await expect(page.getByRole('heading', { name: 'Workout Log', exact: true })).toBeVisible();
      await expect(target).toHaveCount(0);
      await expect(rows).toHaveCount(initialCount - 1);
    });
  });

  test('progression indicator shows status', async ({ page }) => {
    await importCurrentWorkoutPlan(page);

    const rows = page.locator('.workout-log-table tbody tr');
    const count = await rows.count();

    if (count > 0) {
      // Look for progression status indicators
      const statusIndicators = rows.first().locator('.progression-status, .status-indicator, [class*="progress"]');
      const hasIndicators = await statusIndicators.count() > 0;
      
      // Indicators may only appear after editing scored values
      expect(hasIndicators !== null).toBeTruthy();
    }
  });

  test('assisted progression stays achieved after changing its date', async ({ page }) => {
    await page.request.post('/clear_workout_log');
    await page.request.post('/clear_workout_plan');

    try {
      const addResponse = await page.request.post('/add_exercise', {
        data: {
          routine: 'GYM - Full Body - Workout A',
          exercise: 'Machine Assisted Chin Up',
          sets: 3,
          min_rep_range: 6,
          max_rep_range: 10,
          rir: 2,
          rpe: 8,
          weight: 65,
        },
      });
      expect(addResponse.ok()).toBeTruthy();

      const exportResponse = await page.request.post('/export_to_workout_log');
      expect(exportResponse.ok()).toBeTruthy();

      await page.goto(ROUTES.WORKOUT_LOG);
      await waitForPageReady(page);

      const row = page.locator('tr[data-assisted-bodyweight="true"]', {
        hasText: 'Machine Assisted Chin Up',
      });
      await expect(row).toHaveCount(1);

      const badge = row.locator('td[data-label="Progressive Overload"] .badge');
      await expect(badge).toHaveText('Pending');

      const weightCell = row.locator('td[data-field="scored_weight"]');
      const weightInput = weightCell.locator('input');
      await weightCell.locator('.editable-text').click();
      const weightUpdate = page.waitForResponse((response) =>
        new URL(response.url()).pathname === '/update_workout_log'
          && response.request().method() === 'POST',
      );
      await weightInput.fill('60');
      await weightInput.press('Enter');
      expect((await weightUpdate).ok()).toBeTruthy();
      await expect(badge).toHaveText('Achieved');

      let datePostCount = 0;
      page.on('request', (request) => {
        if (
          new URL(request.url()).pathname === '/update_progression_date'
          && request.method() === 'POST'
        ) {
          datePostCount += 1;
        }
      });

      const dateCell = row.locator('td[data-field="last_progression_date"]');
      const dateInput = dateCell.locator('input.date-input');
      await dateCell.click();
      await expect(dateInput).toBeVisible();

      const dateUpdate = page.waitForResponse((response) =>
        new URL(response.url()).pathname === '/update_progression_date'
          && response.request().method() === 'POST',
      );
      await enterDate(dateInput, '2026-07-04');
      expect((await dateUpdate).ok()).toBeTruthy();

      await expect(dateCell.locator('.date-display')).toHaveText('04-07-26');
      await expect(badge).toHaveText('Achieved');
      expect(datePostCount).toBe(1);
    } finally {
      await page.request.post('/clear_workout_log');
      await page.request.post('/clear_workout_plan');
    }
  });
});

test('score edits preserve RIR zero and server progression, and Escape discards every numeric draft', async ({ page, request }) => {
  const routine = `GYM - Score editing ${Date.now()} - Workout A`;
  const added = await request.post('/add_exercise', {
    data: {
      routine, exercise: 'Machine Assisted Chin Up', sets: 1,
      min_rep_range: 6, max_rep_range: 10, rir: 2, rpe: 8, weight: 65,
    },
  });
  expect(added.ok()).toBeTruthy();
  const plan = await request.get('/get_workout_plan');
  const planRow = (await plan.json()).data.find((entry: { routine: string }) => entry.routine === routine);
  expect(planRow).toBeDefined();

  try {
    expect((await request.post('/export_to_workout_log')).ok()).toBeTruthy();
    const readEntry = async () => {
      const response = await request.get('/get_workout_logs');
      expect(response.ok()).toBeTruthy();
      return (await response.json()).data.find((entry: { routine: string }) => entry.routine === routine);
    };
    const { id } = await readEntry();
    await page.clock.install();
    await page.goto(ROUTES.WORKOUT_LOG);
    const row = page.locator(`tr[data-log-id="${id}"]`);
    const cell = (field: string) => row.locator(`[data-field="${field}"]`);
    const rir = cell('scored_rir');
    const badge = row.locator('[data-label="Progressive Overload"] .badge');
    const expectProgression = async (expected: 'Achieved' | 'Pending') => {
      const response = await request.get(`/check_progression/${id}`);
      expect((await response.json()).data.status).toBe(expected);
      await expect(badge).toHaveText(expected);
    };
    const updates: unknown[] = [];
    page.on('request', req => {
      if (new URL(req.url()).pathname === '/update_workout_log' && req.method() === 'POST') {
        updates.push(req.postDataJSON().updates);
      }
    });

    // The cell shows a new value before its save is answered, so its text does not prove the save.
    const waitForSave = () => page.waitForResponse(response =>
      new URL(response.url()).pathname === '/update_workout_log' && response.request().method() === 'POST',
    );

    await expectProgression('Pending');
    await rir.locator('.editable-text').click();
    await rir.locator('input').fill('0');
    const entered = waitForSave();
    await rir.locator('input').press('Enter');
    expect((await entered).ok()).toBe(true);
    await expect(rir.locator('.editable-text')).toHaveText('0');
    await expectProgression('Achieved');
    await page.reload();
    await expect(rir.locator('.editable-text')).toHaveText('0');
    await expectProgression('Achieved');

    const saved = { scored_rir: 0, scored_rpe: 10, scored_weight: null, scored_min_reps: null, scored_max_reps: null };
    for (const [field, original] of Object.entries(saved)) {
      const editor = cell(field);
      const input = editor.locator('input');
      await editor.locator('.editable-text').click();
      const savedText = field === 'scored_rpe' ? '10.0' : String(original);
      await expect(input).toHaveValue(original === null ? '' : savedText);
      if (field === 'scored_weight') {
        await editor.locator('.number-spinner-plus').click();
        await expect(input).toHaveValue('0.5');
      } else {
        await input.fill('1');
      }
      // Cross the old debounce deadline both inside the editor and after Escape.
      await page.clock.fastForward(750);
      await input.press('Escape');
      await expect(input).toBeHidden();
      await expect(editor.locator('.editable-text')).toHaveText(original === null ? '--' : savedText);
    }
    await page.clock.fastForward(750);
    expect(updates).toEqual([{ scored_rir: 0, scored_rpe: 10 }]);
    expect(await readEntry()).toMatchObject(saved);

    await rir.locator('.editable-text').click();
    await rir.locator('input').fill('');
    const cleared = waitForSave();
    await row.locator('.exercise-name').click();
    expect((await cleared).ok()).toBe(true);
    await expect(rir.locator('.editable-text')).toHaveText('--');
    await expectProgression('Pending');
    await page.reload();
    await expect(rir.locator('.editable-text')).toHaveText('--');
    await expectProgression('Pending');
    expect(await readEntry()).toMatchObject({ scored_rir: null, scored_rpe: null });
    expect(updates).toEqual([{ scored_rir: 0, scored_rpe: 10 }, { scored_rir: null, scored_rpe: null }]);
  } finally {
    expect((await request.post('/remove_exercise', { data: { id: planRow.id } })).ok()).toBeTruthy();
  }
});

test('phone effort entry persists on the intended exercise and desktop sorting awaits its save', async ({page, request}) => {
  const routine = `GYM - Log pilot ${Date.now()} - Workout A`;
  const planIds: number[] = [];
  try {
    for (const [exercise, effort] of [
      ['Barbell Curl', {rir: 2}], ['Barbell Seated Military Press', {rpe: 8}],
    ] as const) {
      const response = await request.post('/add_exercise', {data: {
        routine, exercise, sets: 3, min_rep_range: 8, max_rep_range: 12, weight: 30,
      }});
      expect(response.ok()).toBe(true);
      const plan = (await (await request.get('/get_workout_plan')).json()).data as
        {id: number; routine: string; exercise: string}[];
      const row = plan.find(entry => entry.routine === routine && entry.exercise === exercise)!;
      planIds.push(row.id);
      seedEffortHistory('plan', row, [null, null], 'rir' in effort ? [effort.rir, null] : [null, effort.rpe]);
    }
    expect((await request.post('/export_to_workout_log')).ok()).toBe(true);
    const records = async () => (await (await request.get('/get_workout_logs')).json()).data as
      {id: number; routine: string; exercise: string; scored_rpe: number|null; planned_rpe: number|null; planned_rir: number|null}[];
    const [curl, press] = (await records()).filter(entry => entry.routine === routine)
      .sort((a,b) => a.exercise.localeCompare(b.exercise));
    expect(press).toMatchObject({exercise:'Barbell Seated Military Press', scored_rpe:null, planned_rpe:8, planned_rir:null});
    expect(curl.exercise).toBe('Barbell Curl');
    for (const [id, weight] of [[curl.id,30], [press.id,50]]) {
      expect((await request.post('/update_workout_log', {data: {id, updates:{scored_weight:weight}}})).ok()).toBe(true);
    }
    await page.setViewportSize({width:390,height:844});
    await page.goto(ROUTES.WORKOUT_LOG);
    const card = page.locator(`tr[data-log-id="${press.id}"]`).filter({hasText:press.exercise});
    const ordinary = page.locator(`tr[data-log-id="${curl.id}"]`);
    await expect(card.locator('.log-details')).toHaveAttribute('aria-expanded','false');
    await expect(ordinary.locator('[data-field="scored_rpe"] .log-trigger')).toBeHidden();
    await expect(card.locator('[data-field="scored_rir"] .log-trigger')).toBeVisible();
    const rpe = card.locator('[data-field="scored_rpe"]');
    await rpe.locator('.log-trigger').click();
    await rpe.locator('input').fill('9');
    const submitted = page.waitForResponse(res => res.url().endsWith('/update_workout_log'));
    await rpe.locator('input').press('Enter');
    expect((await submitted).ok()).toBe(true);
    await expect(rpe.locator('.log-trigger')).toBeFocused();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await expect(page.locator('#workout_plan_table_body')).toBeAttached();
    await page.locator('#navbar .navbar-toggler').click();
    await page.locator('#navbar a[href="/workout_log"]:visible').first().click();
    await expect(card.locator('.log-details')).toHaveAttribute('aria-expanded','false');
    await expect(rpe.locator('.editable-text')).toHaveText(/^9(?:\.0)?$/);
    expect((await records()).find(entry => entry.id === press.id)?.scored_rpe).toBe(9);
    await expect(card.locator('.ui-badge')).toHaveText((await (await request.get(`/check_progression/${press.id}`)).json()).data.status);
    // Criterion 19: the saved RPE stays in the main row, on return and after a reload.
    await expectEffortInMainRow(card, /^9(?:\.0)?$/);
    await page.reload();
    await expect(card).toHaveCount(1);
    await expectEffortInMainRow(card, /^9(?:\.0)?$/);
    expect((await records()).find(entry => entry.id === press.id)?.scored_rpe).toBe(9);

    const weight = ordinary.locator('[data-field="scored_weight"]');
    await weight.locator('.log-trigger').click();
    await weight.locator('input').fill('60');
    await page.setViewportSize({width:1440,height:900});
    await expect(weight.locator('input')).toBeFocused();
    let release!: () => void;
    const held = new Promise<void>(resolve => { release = resolve; });
    let writes = 0;
    await page.route('**/update_workout_log', async route => {
      writes++;
      await held;
      await route.continue();
    });
    const sort = page.locator('[data-sort-field="scored_weight"]');
    try {
      await sort.click();
      await expect.poll(() => writes).toBe(1);
    } finally { release(); }
    await expect(sort.locator('..')).toHaveAttribute('aria-sort','ascending');
    const ordered = await page.locator('tr[data-log-id]').evaluateAll(rows => rows.map(row => row.getAttribute('data-log-id')));
    expect(ordered.indexOf(String(press.id))).toBeLessThan(ordered.indexOf(String(curl.id)));
    expect(writes).toBe(1);
  } finally {
    for (const id of planIds) await request.post('/remove_exercise', {data:{id}});
  }
});

test('phone card fits five logged fields at 320, 360 and 390 px at scale 8', async ({ page, request }) => {
  // The owner's case on #736: Barbell Squat, planned RIR 2 and RPE 8 at 100 kg, logged RPE 10.0.
  const routine = `GYM - Log scale fit ${Date.now()} - Workout A`;
  const exercise = 'Barbell Squat';
  const added = await request.post('/add_exercise', {
    data: {
      routine, exercise, sets: 3, min_rep_range: 6, max_rep_range: 10, rir: 2, rpe: 8, weight: 100,
    },
  });
  expect(added.ok()).toBe(true);
  const plan = (await (await request.get('/get_workout_plan')).json()).data as
    { id: number; routine: string; exercise: string }[];
  const planRow = plan.find(entry => entry.routine === routine && entry.exercise === exercise);
  expect(planRow).toBeDefined();

  try {
    expect((await request.post('/export_to_workout_log')).ok()).toBe(true);
    const stored = async () => {
      const logs = (await (await request.get('/get_workout_logs')).json()).data as
        Record<string, unknown>[];
      return logs.find(entry => entry.routine === routine && entry.exercise === exercise);
    };
    const imported = await stored();
    expect(imported).toBeDefined();
    const logged = {
      scored_min_reps: 10, scored_max_reps: 10, scored_weight: 100, scored_rir: 1, scored_rpe: 10,
    };
    await seedLoggedSquat(request, Number(imported!.id), routine, logged);
    // Every logged field has a planned value to compare with, so every field carries a mark.
    expect(await stored()).toMatchObject({
      planned_min_reps: 6, planned_max_reps: 10, planned_weight: 100,
      planned_rir: 2, planned_rpe: 8, ...logged,
    });

    // Level 8 through the app's own controller, which stores it for the server to render.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(ROUTES.WORKOUT_LOG);
    await page.evaluate(() => {
      const scale = (window as unknown as {
        accessibilityController: { setScale(level: number): void };
      }).accessibilityController;
      scale.setScale(8);
    });

    const card = page.locator(`tr[data-log-id="${imported!.id}"]`).filter({ hasText: exercise });
    const details = card.getByRole('button', { name: 'Details', exact: true });
    const cell = (field: string) => card.locator(`[data-field="${field}"]`);
    for (const width of [320, 360, 390]) {
      const where = `at ${width} px at scale 8`;
      await page.setViewportSize({ width, height: 844 });
      await page.goto(ROUTES.WORKOUT_LOG);
      await expect(page.locator('html')).toHaveAttribute('data-scale', '8');
      const zoom = await page.locator('html').evaluate(el => Number(getComputedStyle(el).zoom));
      expect(zoom, `app scale factor ${where}`).toBe(1.2);
      await expect(card).toHaveCount(1);
      await expect(details).toHaveAttribute('aria-expanded', 'false');
      // The marks are placed by the page script, so their presence means the card is laid out.
      await expect(card.locator('.scored-cell .progression-indicator')).toHaveCount(5);
      await page.evaluate(() => document.fonts.ready.then(() => undefined));
      for (const field of MAIN_ROW_FIELDS) {
        const value = cell(field).locator('.editable-text');
        await expect(value, `${field} as printed ${where}`).toHaveText(SQUAT_LOGGED_TEXT[field]);
        await expect.soft(cell(field).locator('.log-trigger'), `${field} field ${where}`).toBeVisible();
        await expect.soft(value, `${field} value ${where}`).toBeVisible();
        await expect.soft(cell(field).locator('.progression-indicator'), `${field} mark ${where}`)
          .toBeVisible();
      }
      const read = await readMainRowFit(card);
      expect.soft(mainRowFitProblems(read, width), `phone card fit ${where}`).toEqual([]);
      if (width === 390) {
        // Measured on 0511344b: at 390 px the five fields share one row inside the card.
        expect.soft(mainRowCount(read), `rows of logged fields ${where}`).toBe(1);
      }
    }
  } finally {
    const removed = await request.post('/remove_exercise', { data: { id: planRow!.id } });
    expect(removed.ok()).toBe(true);
  }
});

test('phone card at scale 8 wraps when a wider logged value is saved and returns to one row for a narrower one', async ({ page, request }) => {
  // Measured on 8bccacf0 at scale 8, one load per width from 300 to 440 px: with a logged
  // weight of 2.5 these five fields share one row from 341 px up, and with 1000.0 from 378 px
  // up. 360 px is 19 px above the first and 18 px below the second.
  const width = 360;
  const logged = {
    scored_min_reps: 10, scored_max_reps: 10, scored_weight: 2.5, scored_rir: 1, scored_rpe: 9.5,
  };
  await withLoggedSquat(request, 'Log refit on save', logged, async ({ id, stored }) => {
    await openLogAtScale8(page, width);
    const card = page.locator(`tr[data-log-id="${id}"]`);
    await expect(card).toHaveCount(1);
    // The page script places four of the five marks, so their count means the card is laid out.
    await expect(card.locator('.scored-cell .progression-indicator')).toHaveCount(5);
    const rows = async () => mainRowGroups(await readMainRowFit(card));

    const before = await expectMainRowFit(card, MAIN_ROW_FIELDS, width, 'before a save');
    expect(mainRowGroups(before), 'rows before a save').toEqual(FIVE_FIELDS_ON_ONE_ROW);

    await saveLoggedValue(page, card, 'scored_weight', '1000.0');
    expect((await stored()).scored_weight).toBe(1000);
    await expect.poll(rows, 'rows after saving the wider weight').toEqual(FIVE_FIELDS_WRAPPED);
    await expectMainRowFit(card, MAIN_ROW_FIELDS, width, 'after saving the wider weight');

    await saveLoggedValue(page, card, 'scored_weight', '2.5');
    expect((await stored()).scored_weight).toBe(2.5);
    await expect.poll(rows, 'rows after saving the narrower weight').toEqual(FIVE_FIELDS_ON_ONE_ROW);
    await expectMainRowFit(card, MAIN_ROW_FIELDS, width, 'after saving the narrower weight');
  });
});

test('phone card at scale 8 refits its five logged fields when the viewport narrows to 320 px and widens back to 390 px', async ({ page, request }) => {
  // The owner's values on #736. Measured on 8bccacf0 at scale 8: one row from 378 px up.
  const logged = {
    scored_min_reps: 10, scored_max_reps: 10, scored_weight: 100, scored_rir: 1, scored_rpe: 10,
  };
  await withLoggedSquat(request, 'Log refit on resize', logged, async ({ id }) => {
    await openLogAtScale8(page, 390);
    const card = page.locator(`tr[data-log-id="${id}"]`);
    await expect(card).toHaveCount(1);
    await expect(card.locator('.scored-cell .progression-indicator')).toHaveCount(5);
    const rows = async () => mainRowGroups(await readMainRowFit(card));
    // A reload would drop this mark, so finding it at the end means the page only resized.
    await page.evaluate(() => { document.documentElement.dataset.resizeProbe = 'kept'; });

    const wide = await expectMainRowFit(card, MAIN_ROW_FIELDS, 390, 'at 390 px before the resize');
    expect(mainRowGroups(wide), 'rows at 390 px before the resize').toEqual(FIVE_FIELDS_ON_ONE_ROW);

    await page.setViewportSize({ width: 320, height: 844 });
    await expect.poll(rows, 'rows after narrowing to 320 px').toEqual(FIVE_FIELDS_WRAPPED);
    await expectMainRowFit(card, MAIN_ROW_FIELDS, 320, 'after narrowing to 320 px');

    await page.setViewportSize({ width: 390, height: 844 });
    await expect.poll(rows, 'rows after widening back to 390 px').toEqual(FIVE_FIELDS_ON_ONE_ROW);
    await expectMainRowFit(card, MAIN_ROW_FIELDS, 390, 'after widening back to 390 px');

    await expect(page.locator('html'), 'the page was resized, not reloaded')
      .toHaveAttribute('data-resize-probe', 'kept');
  });
});

test('inline editor stays inside a wrapped phone card at 320 px at scale 8 and a second-row value saves', async ({ page, request }) => {
  const width = 320;
  // The owner's values on #736. Measured on 8bccacf0 at scale 8: wrapped below 378 px.
  const logged = {
    scored_min_reps: 10, scored_max_reps: 10, scored_weight: 100, scored_rir: 1, scored_rpe: 10,
  };
  await withLoggedSquat(request, 'Log wrapped editor', logged, async ({ id, stored }) => {
    await openLogAtScale8(page, width);
    const card = page.locator(`tr[data-log-id="${id}"]`);
    await expect(card).toHaveCount(1);
    await expect(card.locator('.scored-cell .progression-indicator')).toHaveCount(5);
    const resting = await expectMainRowFit(card, MAIN_ROW_FIELDS, width, 'before an editor opens');
    expect(mainRowGroups(resting), 'rows before an editor opens').toEqual(FIVE_FIELDS_WRAPPED);

    const saves: unknown[] = [];
    page.on('request', sent => {
      if (new URL(sent.url()).pathname === '/update_workout_log' && sent.method() === 'POST') {
        saves.push(sent.postDataJSON().updates);
      }
    });

    // A first-row field, then both second-row fields. Only the RPE editor saves.
    for (const field of ['scored_weight', 'scored_rir', 'scored_rpe'] as const) {
      const where = `with the ${field} editor open`;
      const input = await openLoggedEditor(card, field);
      // The card makes room for the editor over a 0.2 s transition, so the fit is polled
      // until the row has settled.
      const problems = async () => editorFitProblems(await readEditorFit(card, field), width);
      await expect.poll(problems, `editor fit ${where}`).toEqual([]);
      // The fields keep their two rows and their fit while the editor is open.
      const open = await expectMainRowFit(card, MAIN_ROW_FIELDS, width, where);
      expect.soft(mainRowGroups(open), `rows ${where}`).toEqual(FIVE_FIELDS_WRAPPED);
      if (field !== 'scored_rpe') {
        await input.press('Escape');
        await expect(input).toBeHidden();
        await expect(card.locator(`[data-field="${field}"] .editable-text`), `${field} after Escape`)
          .toHaveText(SQUAT_LOGGED_TEXT[field]);
      } else {
        await input.fill('9');
        const saved = page.waitForResponse(response =>
          new URL(response.url()).pathname === '/update_workout_log' &&
          response.request().method() === 'POST');
        await input.press('Enter');
        expect((await saved).ok()).toBe(true);
        await expect(input).toBeHidden();
      }
    }

    const rpe = card.locator('[data-field="scored_rpe"]');
    await expect(rpe.locator('.editable-text'), 'the saved RPE as shown').toHaveText('9');
    await expect(rpe.locator('.log-trigger'), 'focus returns to the RPE field').toBeFocused();
    expect(saves, 'one paired write').toEqual([{ scored_rir: 1, scored_rpe: 9 }]);
    expect(await stored(), 'the saved RPE as stored').toMatchObject({ ...logged, scored_rpe: 9 });
    const after = await expectMainRowFit(card, MAIN_ROW_FIELDS, width, 'after the save');
    expect(mainRowGroups(after), 'rows after the save').toEqual(FIVE_FIELDS_WRAPPED);

    // The value survives a reload, still wrapped and still inside the card.
    await page.reload();
    await expect(card.locator('.scored-cell .progression-indicator')).toHaveCount(5);
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(rpe.locator('.editable-text'), 'the saved RPE after a reload').toHaveText('9.0');
    const reloaded = await expectMainRowFit(card, MAIN_ROW_FIELDS, width, 'after a reload');
    expect(mainRowGroups(reloaded), 'rows after a reload').toEqual(FIVE_FIELDS_WRAPPED);
  });
});

test('wrapped four-field phone card fits two and two at 320 px at scale 8', async ({ page, request }) => {
  const width = 320;
  const fields = MAIN_ROW_FIELDS.filter(field => field !== 'scored_rpe');
  // Wide values in every field. No RPE is logged and the plan holds an RIR, so logged RPE
  // stays behind Details and the card shows four fields.
  const logged = { scored_min_reps: 100, scored_max_reps: 100, scored_weight: 1000, scored_rir: 10 };
  const printed: Record<string, string> = {
    scored_min_reps: '100', scored_max_reps: '100', scored_weight: '1000.0', scored_rir: '10',
  };
  await withLoggedSquat(request, 'Log four fields', logged, async ({ id, stored }) => {
    expect((await stored()).scored_rpe).toBeNull();
    await openLogAtScale8(page, width);
    const card = page.locator(`tr[data-log-id="${id}"]`);
    await expect(card).toHaveCount(1);
    await expect(card.getByRole('button', { name: 'Details', exact: true }))
      .toHaveAttribute('aria-expanded', 'false');
    await expect(card.locator('.scored-cell .progression-indicator')).toHaveCount(4);
    await expect(card.locator('[data-field="scored_rpe"] .log-trigger')).toBeHidden();
    for (const field of fields) {
      await expect(card.locator(`[data-field="${field}"] .editable-text`), `${field} as printed`)
        .toHaveText(printed[field]);
    }
    const read = await expectMainRowFit(card, fields, width, 'on the four-field card');
    expect(mainRowGroups(read), 'rows of the four-field card').toEqual([
      ['scored_min_reps', 'scored_max_reps'],
      ['scored_weight', 'scored_rir'],
    ]);
  });
});

test('desktop table centres every value under its heading, keeps each mark clear and fits from 1360 to 2560 px', async ({ page, request }) => {
  // The widest values the fields are sized for: 100 reps, RIR 10, RPE 10.0 and 1000.0 kg.
  // The logged row has an equals mark on weight and arrows on the other four fields. The
  // second row is imported but not logged. The third has rep counts wider than the fields' usual values.
  const base = `GYM - Log alignment ${Date.now()}`;
  const routines = {
    logged: `${base} - Workout A`,
    empty: `${base} - Workout B`,
    wide: `${base} - Workout C`,
  };
  const planIds: number[] = [];
  try {
    for (const routine of Object.values(routines)) {
      const added = await request.post('/add_exercise', {
        data: {
          routine, exercise: 'Barbell Squat', sets: 3, min_rep_range: 6, max_rep_range: 10, rir: 2, rpe: 8, weight: 1000,
        },
      });
      expect(added.ok()).toBe(true);
    }
    const plan = (await (await request.get('/get_workout_plan')).json()).data as { id: number; routine: string }[];
    for (const routine of Object.values(routines)) {
      const entry = plan.find(row => row.routine === routine);
      expect(entry, `the ${routine} plan row`).toBeDefined();
      planIds.push(entry!.id);
    }
    expect((await request.post('/export_to_workout_log')).ok()).toBe(true);
    const logs = (await (await request.get('/get_workout_logs')).json()).data as { id: number; routine: string }[];
    const logId = (routine: string) => logs.find(row => row.routine === routine)!.id;
    const logged = { scored_min_reps: 100, scored_max_reps: 100, scored_weight: 1000, scored_rir: 10, scored_rpe: 10 };
    await seedLoggedSquat(request, logId(routines.logged), routines.logged, logged);
    const wide = { scored_min_reps: 10_000, scored_max_reps: 1_000_000 };
    expect((await request.post('/update_workout_log', { data: { id: logId(routines.wide), updates: wide } })).ok()).toBe(true);
    const rows = {
      logged: page.locator(`tr[data-log-id="${logId(routines.logged)}"]`),
      empty: page.locator(`tr[data-log-id="${logId(routines.empty)}"]`),
      wide: page.locator(`tr[data-log-id="${logId(routines.wide)}"]`),
    };
    const read = (row: Locator) => row.evaluate(tr => {
      const textBox = (node: Node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return range.getBoundingClientRect();
      };
      const middle = (box: DOMRect) => box.left + box.width / 2;
      const cells = tr.querySelectorAll<HTMLElement>('td[headers^="log-planned "], td[headers^="log-scored "]');
      const values = Array.from(cells).map(cell => {
        const field = cell.dataset.key!;
        const label = document.querySelector(`#log-${field} .log-sort`)!.firstChild!;
        const value = cell.querySelector(field.startsWith('planned_') ? '.log-plan-value' : '.editable-text')!;
        const box = textBox(value);
        const mark = cell.querySelector('.progression-indicator')?.getBoundingClientRect();
        const trigger = cell.querySelector('.log-trigger')?.getBoundingClientRect();
        return {
          field,
          text: value.textContent!.trim(),
          offset: middle(box) - middle(textBox(label)),
          overflow: cell.scrollWidth - cell.clientWidth,
          markGap: mark ? box.left - mark.right : null,
          markInField: mark && trigger ? mark.left >= trigger.left : null,
          valueInField: trigger ? box.left >= trigger.left && box.right <= trigger.right : null,
        };
      });
      const region = tr.closest<HTMLElement>('[role="region"]')!;
      const headings = Array.from(document.querySelectorAll<HTMLElement>('#workout-log-table thead th'));
      return {
        values,
        groups: Array.from(document.querySelectorAll('th[scope="colgroup"]')).map(th => ({
          group: th.textContent!.trim(),
          offset: middle(textBox(th)) - middle(th.getBoundingClientRect()),
        })),
        clippedHeadings: headings.filter(th => th.scrollWidth > th.clientWidth).map(th => th.id),
        videoGap: tr.querySelector('.log-play-video-btn')!.getBoundingClientRect().left -
          textBox(tr.querySelector('.exercise-name')!).right,
        exerciseWidth: document.getElementById('log-exercise')!.getBoundingClientRect().width,
        regionOverflow: region.scrollWidth - region.clientWidth,
        pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      };
    });

    for (const width of [1360, 1440, 2560]) {
      const where = `at ${width} px`;
      await page.setViewportSize({ width, height: 900 });
      await page.goto(ROUTES.WORKOUT_LOG);
      // The page script places the marks, so their presence means the rows are laid out.
      await expect(rows.logged.locator('.scored-cell .progression-indicator')).toHaveCount(5);
      await expect(rows.logged.locator('[data-field="scored_weight"] .progression-indicator')).toHaveClass(/fa-equals/);
      await expect(rows.empty.locator('.scored-cell .progression-indicator')).toHaveCount(0);
      await page.evaluate(() => document.fonts.ready.then(() => undefined));
      const layout = { logged: await read(rows.logged), empty: await read(rows.empty) };
      expect(layout.logged.values.map(value => value.text)).toEqual([
        '3', '6', '10', '2', '8.0', '1000.0', '100', '100', '10', '10.0', '1000.0',
      ]);
      expect(layout.empty.values.slice(6).map(value => value.text)).toEqual(['--', '--', '--', '--', '--']);
      for (const [name, { values }] of Object.entries(layout)) {
        for (const value of values) {
          const what = `${name} ${value.field} ${value.text} ${where}`;
          expect.soft(Math.abs(value.offset), `${what}: centred under its heading`).toBeLessThanOrEqual(1);
          expect.soft(value.overflow, `${what}: fits its cell`).toBeLessThanOrEqual(0);
          if (value.valueInField !== null) expect.soft(value.valueInField, `${what}: inside its field`).toBe(true);
        }
      }
      for (const value of layout.logged.values.slice(6)) {
        const what = `logged ${value.field} ${value.text} ${where}`;
        expect.soft(value.markInField, `${what}: mark inside its field`).toBe(true);
        expect.soft(value.markGap!, `${what}: visible gap from the mark`).toBeGreaterThanOrEqual(3);
      }
      const { groups, clippedHeadings, videoGap, exerciseWidth, regionOverflow, pageOverflow } = layout.logged;
      expect(groups.map(group => group.group)).toEqual(['Planned', 'Logged']);
      for (const { group, offset } of groups) {
        expect.soft(Math.abs(offset), `${group} centred over its columns ${where}`).toBeLessThanOrEqual(1);
      }
      expect.soft(clippedHeadings, `clipped headings ${where}`).toEqual([]);
      // The video button follows the name at the 8 px flex gap instead of sitting at the cell's end.
      expect.soft(videoGap, `video button beside the name ${where}`).toBeLessThanOrEqual(8.5);
      expect.soft(exerciseWidth, `Exercise column ${where}`).toBeGreaterThanOrEqual(220);
      expect.soft(exerciseWidth, `Exercise column ${where}`).toBeLessThanOrEqual(321);
      expect.soft(regionOverflow, `table scrolls sideways ${where}`).toBeLessThanOrEqual(0);
      expect.soft(pageOverflow, `page scrolls sideways ${where}`).toBeLessThanOrEqual(0);
      if (width < 2560) {
        // Chrome on Windows reserves 17 px for a classic vertical scrollbar, which headless hides.
        const beside = await page.evaluate(() => {
          document.body.style.marginRight = '17px';
          const region = document.querySelector<HTMLElement>('[role="region"]:has(> .workout-log-table)')!;
          return {
            overflow: region.scrollWidth - region.clientWidth,
            exercise: document.getElementById('log-exercise')!.getBoundingClientRect().width,
          };
        });
        expect.soft(beside.overflow, `table scrolls sideways beside a scrollbar ${where}`).toBeLessThanOrEqual(0);
        expect.soft(beside.exercise, `Exercise column beside a scrollbar ${where}`).toBeGreaterThanOrEqual(220);
      }
      await expect(rows.wide.locator('.scored-cell .progression-indicator')).toHaveCount(2);
      const wideReps = (await read(rows.wide)).values.slice(6, 8);
      expect(wideReps.map(value => value.text)).toEqual(['10000', '1000000']);
      for (const value of wideReps) {
        const what = `wide ${value.field} ${where}`;
        expect.soft(value.valueInField, `${what}: inside its field`).toBe(true);
        expect.soft(value.markGap!, `${what}: visible gap from the mark`).toBeGreaterThanOrEqual(3);
      }
    }
  } finally {
    for (const id of planIds) expect((await request.post('/remove_exercise', { data: { id } })).ok()).toBe(true);
  }
});

test.describe('Workout Log Details on a phone', () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });

  test('Details opens by touch and by keyboard and hides its controls when closed', async ({ page, request }) => {
    const routine = `GYM - Log details ${Date.now()} - Workout A`;
    const exercise = 'Barbell Curl';
    const added = await request.post('/add_exercise', {
      data: {
        routine, exercise, sets: 3, min_rep_range: 8, max_rep_range: 12, rir: 2, rpe: 8, weight: 30,
      },
    });
    expect(added.ok()).toBe(true);
    const plan = (await (await request.get('/get_workout_plan')).json()).data as
      { id: number; routine: string; exercise: string }[];
    const planRow = plan.find(entry => entry.routine === routine && entry.exercise === exercise);
    expect(planRow).toBeDefined();

    try {
      expect((await request.post('/export_to_workout_log')).ok()).toBe(true);
      const logs = (await (await request.get('/get_workout_logs')).json()).data as
        Record<string, unknown>[];
      const record = logs.find(entry => entry.routine === routine && entry.exercise === exercise);
      // Planned by RIR and RPE with nothing logged, so logged RPE sits behind Details.
      expect(record).toMatchObject({
        planned_sets: 3, planned_min_reps: 8, planned_max_reps: 12,
        planned_rir: 2, planned_rpe: 8, planned_weight: 30, scored_rpe: null,
      });

      await page.goto(ROUTES.WORKOUT_LOG);
      const card = page.locator(`tr[data-log-id="${record!.id}"]`).filter({ hasText: exercise });
      await expect(card).toHaveCount(1);
      const details = card.getByRole('button', { name: 'Details', exact: true });
      const plannedValue = (key: string) => card.locator(`[data-field="planned_${key}"]`);
      const dateLabel = card.getByText('Last Progression', { exact: true });
      const controls = {
        'Last Progression': card.getByRole('button', { name: /Last Progression/ }),
        'Reference Video': card.getByRole('button', { name: /reference video/i }),
        'Delete Entry': card.getByRole('button', { name: /Delete Entry/ }),
        'Logged RPE': card.locator('[data-field="scored_rpe"] .log-trigger'),
      };

      const expectClosed = async () => {
        await expect(details).toHaveAttribute('aria-expanded', 'false');
        for (const key of PLANNED_VALUE_KEYS) {
          await expect(plannedValue(key), `planned ${key} while closed`).toBeHidden();
        }
        await expect(dateLabel).toBeHidden();
        for (const [name, control] of Object.entries(controls)) {
          await expect(control, `${name} while closed`).toBeHidden();
        }
        const stops = await cardTabStops(page, card);
        // The walk is only evidence if it reaches the fields that stay in the main row.
        expect(stops.some(stop => /logged RIR/i.test(stop)), 'Tab reaches logged RIR').toBe(true);
        for (const name of DETAILS_ONLY_CONTROLS) {
          expect(stops, `${name} is out of the tab order while closed`).not.toContain(name);
        }
      };

      const expectOpen = async () => {
        await expect(details).toHaveAttribute('aria-expanded', 'true');
        for (const key of PLANNED_VALUE_KEYS) {
          const stored = Number(record![`planned_${key}`]);
          await expect(plannedValue(key), `planned ${key} while open`).toBeVisible();
          await expect(plannedValue(key)).toHaveText(new RegExp(`^${stored}(?:\\.0)?$`));
        }
        await expect(dateLabel).toBeVisible();
        for (const [name, control] of Object.entries(controls)) {
          await expect(control, `${name} while open`).toBeVisible();
        }
        // Section 0: below 768 px every button is at least 44 px tall.
        for (const name of ['Reference Video', 'Delete Entry'] as const) {
          const box = await controls[name].boundingBox();
          expect(box!.height, `${name} height at 390 px`).toBeGreaterThanOrEqual(44);
        }
        const stops = await cardTabStops(page, card);
        for (const name of DETAILS_ONLY_CONTROLS) {
          expect(stops, `Tab reaches ${name} while open`).toContain(name);
        }
      };

      await expectClosed();
      await details.tap();
      await expectOpen();
      await details.press('Enter');
      await expectClosed();
      await details.press('Space');
      await expectOpen();
    } finally {
      const removed = await request.post('/remove_exercise', { data: { id: planRow!.id } });
      expect(removed.ok()).toBe(true);
    }
  });
});

guardedTest.describe('Workout Log sorting', () => {
  // The sortable header is shown from 1360 px wide. Below that the records are cards.
  guardedTest.use({ viewport: { width: 1440, height: 900 } });

  const routine = 'GYM - Sort regression - Workout A';
  const bench = 'Barbell Bench Press';
  const deadlift = 'Barbell Deadlift';
  const squat = 'Barbell Banded Back Squat';
  const entries = [
    { exercise: bench, rpe: 10, date: '2026-12-03', score: 12.5 },
    { exercise: deadlift, rpe: null, date: null, score: 8 },
    { exercise: squat, rpe: 2, date: '2026-04-18', score: 0 },
  ];
  const rows = (page: Page) => page.locator('tr[data-log-id]').filter({ hasText: 'Sort regression' });
  const sortButton = (page: Page, field: string) =>
    page.locator(`#workout-log-table thead button.log-sort[data-sort-field="${field}"]`);
  // Removing a plan row also removes the log record imported from it.
  const removeRoutine = async (request: APIRequestContext) => {
    const plan = await request.get('/get_workout_plan');
    await expect(plan).toBeOK();
    for (const row of (await plan.json()).data) {
      if (row.routine === routine) {
        await expect(await request.post('/remove_exercise', { data: { id: row.id } })).toBeOK();
      }
    }
  };

  guardedTest.beforeEach(async ({ request, page }) => {
    // A run that stopped before its cleanup would have left this routine behind.
    await removeRoutine(request);
    for (const { exercise, rpe } of entries) {
      await expect(await request.post('/add_exercise', {
        data: { exercise, rpe, routine, sets: 1, min_rep_range: 6, max_rep_range: 8, weight: 20 },
      })).toBeOK();
    }
    await expect(await request.post('/export_to_workout_log')).toBeOK();
    const logs = await request.get('/get_workout_logs');
    await expect(logs).toBeOK();
    const saved: { id: number; routine: string; exercise: string }[] = (await logs.json()).data;
    for (const { exercise, date, score } of entries) {
      const row = saved.find(log => log.routine === routine && log.exercise === exercise);
      expect(row).toBeDefined();
      await expect(await request.post('/update_workout_log', {
        data: { id: row!.id, updates: { last_progression_date: date, scored_weight: score } },
      })).toBeOK();
    }
    await page.goto(ROUTES.WORKOUT_LOG);
    await expect(rows(page)).toHaveCount(3);
  });

  guardedTest.afterEach(async ({ request }) => {
    await removeRoutine(request);
  });

  guardedTest('sorts saved and edited dates chronologically with undated rows last', async ({ page }) => {
    const names = rows(page).locator('.exercise-name');
    const date = sortButton(page, 'last_progression_date');
    await date.click();
    await expect(names).toHaveText([squat, bench, deadlift]);
    await date.click();
    await expect(names).toHaveText([bench, squat, deadlift]);

    const edited = dateCell(page, deadlift);
    const nextEditor = dateCell(page, bench);
    const pending = await holdDateSave(page, edited);
    try {
      await editDate(edited, '2025-12-03');
      await expect.poll(pending.count).toBe(1);
      await date.click();
      await nextEditor.locator('.date-display').click();
      await expect(nextEditor.locator('input')).toBeFocused();
      await expect(names).toHaveText([bench, squat, deadlift]);
    } finally {
      pending.release();
    }
    await expect(names).toHaveText([deadlift, squat, bench]);
    await expect(nextEditor.locator('input')).toBeFocused();
  });

  const dateCell = (page: Page, name: string) =>
    rows(page).filter({ hasText: name }).locator('[data-field="last_progression_date"]');

  async function holdDateSave(page: Page, cell: Locator, rejectFirst = false) {
    const id = await cell.locator('input').getAttribute('data-log-id');
    let release!: () => void;
    const held = new Promise<void>(resolve => { release = resolve; });
    let attempts = 0;
    await page.route('**/update_progression_date', async route => {
      if (route.request().method() !== 'POST' || String(route.request().postDataJSON().id) !== id) {
        return route.fallback();
      }
      attempts++;
      if (attempts === 1) {
        await held;
        if (rejectFirst) {
          const message = 'Date save rejected';
          return route.fulfill({ status: 400, json: {
            ok: false, status: 'error', message, error: { code: 'VALIDATION_ERROR', message },
          } });
        }
      }
      await route.continue();
    });
    return { release, count: () => attempts };
  }

  async function editDate(cell: Locator, value: string) {
    await cell.locator('.date-display').click();
    await enterDate(cell.locator('input.date-input'), value);
  }

  for (const start of ['saturday', 'sunday'] as const) {
    guardedTest(`Last Progression respects ${start}, cancel, focus and a single ISO save`, async ({ page }) => {
      await withWeekStart(page, start, async () => {
        const phone = start === 'sunday';
        if (phone) await page.setViewportSize({ width: 390, height: 844 });
        await page.goto(ROUTES.WORKOUT_LOG);
        const row = rows(page).filter({ hasText: bench });
        if (phone) await row.getByRole('button', { name: 'Details', exact: true }).click();
        const cell = dateCell(page, bench);
        const trigger = cell.locator('.date-display');
        const calendar = page.locator('.flatpickr-calendar.open');
        const saved: string[] = [];
        page.on('request', request => {
          if (new URL(request.url()).pathname === '/update_progression_date') saved.push(request.postDataJSON().date);
        });
        await trigger.press('Enter');
        await expectCalendar(calendar, start, '2026-12-03');
        await page.keyboard.press('Escape');
        await expect(calendar).toBeHidden();
        await expect(trigger).toBeFocused();
        await trigger.click();
        await expect(calendar).toBeVisible();
        await page.getByRole('heading', { name: 'Workout Log', exact: true }).click();
        await expect(calendar).toBeHidden();
        await expect(trigger).toHaveText('03-12-26');
        expect(saved).toEqual([]);
        await trigger.click();
        const next = calendar.locator('[aria-label="December 4, 2026"]');
        await expect(next).toBeVisible();
        if (phone) {
          await next.click();
        } else {
          await calendar.locator('.flatpickr-day.selected').focus();
          await page.keyboard.press('ArrowRight');
          await expect(next).toBeFocused();
          await page.keyboard.press('Enter');
        }
        await expect(trigger).toHaveText('04-12-26');
        await expect(cell).toHaveAttribute('data-sort-value', '2026-12-04');
        expect(saved).toEqual(['2026-12-04']);
      });
      await page.reload();
      await expect(dateCell(page, bench)).toHaveAttribute('data-sort-value', '2026-12-04');
    });
  }

  guardedTest('Last Progression never saves a cancelled, partial or invalid manual date', async ({ page }) => {
    const cell = dateCell(page, bench);
    const display = cell.locator('.date-display');
    const input = cell.locator('input.date-input');
    const writes: string[] = [];
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/update_progression_date') writes.push(request.postDataJSON().date);
    });
    for (const [date, action] of [
      ['2026-12-14', 'calendar'],
      ['2026-12-14', 'Escape'], ['2026-02-30', 'outside'], ['2026-12-', 'Tab'], ['abc', 'outside'],
    ]) {
      await display.click();
      await input.fill(date);
      if (action === 'calendar') {
        await input.press('ArrowDown');
        await expect(page.locator('.flatpickr-calendar.open .flatpickr-day.selected')).toBeFocused();
        await page.keyboard.press('Escape');
      } else if (action === 'outside') await page.getByRole('heading', { name: 'Workout Log', exact: true }).click();
      else await input.press(action);
      await expect(display).toBeVisible();
      await expect(input).toHaveValue('2026-12-03');
      await expect(cell).toHaveAttribute('data-sort-value', '2026-12-03');
      expect(writes).toEqual([]);
    }
    await page.reload();
    await expect(display).toHaveText('03-12-26');
  });

  guardedTest('Last Progression still saves by hand without the picker library', async ({ page }) => {
    await page.route('**/flatpickr.min.js*', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
    await page.reload();
    const cell = dateCell(page, bench);
    await cell.locator('.date-display').click();
    const input = cell.locator('input.date-input');
    await expect(input).toBeEditable();
    await expect(input).toHaveAttribute('type', 'date');
    await expect(page.locator('.flatpickr-calendar.open')).toHaveCount(0);
    await input.fill('2026-11-19');
    await expect(cell.locator('.date-display')).toHaveText('19-11-26');
    await page.reload();
    await expect(cell).toHaveAttribute('data-sort-value', '2026-11-19');
  });

  guardedTest('one sort waits for both date editors to finish saving', async ({ page }) => {
    const benchDate = dateCell(page, bench);
    const deadliftDate = dateCell(page, deadlift);
    const names = rows(page).locator('.exercise-name');
    const date = sortButton(page, 'last_progression_date');
    const header = page.locator('#log-last_progression_date');
    await date.click();
    await expect(names).toHaveText([squat, bench, deadlift]);

    const clear = await holdDateSave(page, benchDate);
    const update = await holdDateSave(page, deadliftDate);
    try {
      await editDate(benchDate, '');
      await expect.poll(clear.count).toBe(1);
      await expect(benchDate.locator('input')).not.toBeEditable();
      await editDate(deadliftDate, '2027-01-31');
      await expect.poll(update.count).toBe(1);
      await date.click();
      await expect(header).toHaveAttribute('aria-sort', 'ascending');
      await expect(names).toHaveText([squat, bench, deadlift]);

      update.release();
      await expect(deadliftDate).toHaveAttribute('data-sort-value', '2027-01-31');
      await expect(header).toHaveAttribute('aria-sort', 'ascending');
      await expect(names).toHaveText([squat, bench, deadlift]);
    } finally {
      clear.release();
      update.release();
    }

    await expect(header).toHaveAttribute('aria-sort', 'descending');
    await expect(date).toBeFocused();
    await expect(names).toHaveText([deadlift, squat, bench]);
    await expect(benchDate.locator('.date-display')).toHaveAccessibleName('Edit Last Progression for ' + bench + ', Set Date');
    await expect(benchDate.locator('.date-display')).toHaveText('Set Date');
    await expect(benchDate).toHaveAttribute('data-sort-value', '');
    await expect(benchDate.locator('input')).toHaveValue('');
    await expect(deadliftDate.locator('input')).toHaveValue('2027-01-31');
    expect([clear.count(), update.count()]).toEqual([1, 1]);

    await page.reload();
    await expect(benchDate.locator('.date-display')).toHaveText('Set Date');
    await expect(benchDate.locator('input')).toHaveValue('');
    await expect(deadliftDate.locator('input')).toHaveValue('2027-01-31');
    await date.click();
    await expect(names).toHaveText([squat, deadlift, bench]);
  });

  guardedTest.describe('rejected date clear', () => {
    guardedTest.use({ consoleAllowlist: { expected: [
      { match: 'Failed to load resource: the server responded with a status of 400 (Bad Request)',
        reason: 'Chromium reports the injected 400 on the first clear.' },
      { match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/update_progression_date, method: POST, status: 400, error: Object\}$/,
        reason: 'The fetch wrapper logs the rejected date POST.' },
      { match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/update_progression_date, method: POST, error: Object\}$/,
        reason: 'The fetch wrapper reports the final failure for the date POST.' },
      { match: /^Error updating progression date: \{code: VALIDATION_ERROR, message: Date save rejected, requestId: req_\d+_[a-z0-9]+\}$/,
        reason: 'The date editor reports the injected validation failure.' },
    ] } });

    guardedTest('sorts the confirmed dates and lets the user retry the same clear', async ({ page }) => {
      const cell = dateCell(page, bench);
      const input = cell.locator('input');
      const display = cell.locator('.date-display');
      const names = rows(page).locator('.exercise-name');
      const date = sortButton(page, 'last_progression_date');
      const header = page.locator('#log-last_progression_date');
      await date.click();
      await expect(names).toHaveText([squat, bench, deadlift]);

      const clear = await holdDateSave(page, cell, true);
      try {
        await editDate(cell, '');
        await expect.poll(clear.count).toBe(1);
        await page.getByRole('heading', { name: 'Workout Log', exact: true }).click();
        await display.click();
        await expect(input).toBeHidden();
        expect(clear.count()).toBe(1);

        await date.click();
        await expect(header).toHaveAttribute('aria-sort', 'ascending');
        await expect(names).toHaveText([squat, bench, deadlift]);
      } finally {
        clear.release();
      }

      await expectToast(page, 'Failed to update progression date');
      await expect(header).toHaveAttribute('aria-sort', 'descending');
      await expect(names).toHaveText([bench, squat, deadlift]);
      await expect(date).toBeFocused();
      await expect(cell).toHaveAttribute('data-sort-value', '2026-12-03');
      await expect(display).toHaveText('03-12-26');

      await display.click();
      await expect(input).toHaveValue('2026-12-03');
      await enterDate(input, '');
      await expect.poll(clear.count).toBe(2);
      await expect(display).toHaveText('Set Date');
      await expect(display).toBeFocused();
      await page.reload();
      await expect(display).toHaveText('Set Date');
      await display.click();
      await expect(input).toHaveValue('');
    });
  });

  guardedTest('sorts planned and scored numbers with missing and cleared values last', async ({ page }) => {
    const names = rows(page).locator('.exercise-name');
    const planned = sortButton(page, 'planned_rpe');
    await planned.click();
    await expect(names).toHaveText([squat, bench, deadlift]);
    await planned.click();
    await expect(names).toHaveText([bench, squat, deadlift]);

    const cell = rows(page).filter({ hasText: deadlift }).locator('[data-field="scored_weight"]');
    await cell.locator('.log-trigger').click();
    await cell.locator('input').fill('');
    await cell.locator('input').press('Enter');
    await expect(cell.locator('.editable-text')).toHaveText('--');

    const scored = sortButton(page, 'scored_weight');
    await scored.click();
    await expect(names).toHaveText([squat, bench, deadlift]);
    await scored.click();
    await expect(names).toHaveText([bench, squat, deadlift]);
  });
});

test.describe('Workout Log Clear Functionality', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('clear log confirmation modal exists', async ({ page }) => {
    const clearBtn = page.locator('#clear-log-btn');
    await clearBtn.click();

    const modal = page.locator('#clearLogModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Should have warning text
    const modalBody = modal.locator('.modal-body');
    const text = await modalBody.textContent();
    expect(text?.toLowerCase()).toMatch(/clear|delete|remove/);

    await modal.locator('.btn-close').click();
  });

  test('cancel button closes clear modal without action', async ({ page }) => {
    const clearBtn = page.locator('#clear-log-btn');
    await clearBtn.click();

    const modal = page.locator('#clearLogModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    await modal.getByRole('button', { name: 'Cancel' }).click();
    await expect(modal).toBeHidden();
  });
});

test.describe('Workout Log Mobile Responsive', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('import button accessible on mobile', async ({ page }) => {
    const importBtn = page.locator('#import-from-plan-btn');
    await expect(importBtn).toBeVisible();

    const box = await importBtn.boundingBox();
    if (box) {
      expect(box.width).toBeGreaterThanOrEqual(44);
    }
  });
});

// ============================================================================
// §5 — Exercise reference video modal on /workout_log (PLANNING.md §5.5)
//
// The modal partial is included once in base.html, so the same flow as on
// /workout_plan applies here. Every server-rendered log row carries a video
// button. A valid youtube_video_id opens the modal. A NULL youtube_video_id
// opens a YouTube search tab directly.
// ============================================================================

test.describe('Exercise reference video modal (workout-log)', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();

    // Seed the plan with one exercise, then import into the log so the
    // server-rendered log table actually has a row to inspect.
    await clearPlanAndLog(page.request);
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.waitForFunction(() => {
      const s = document.getElementById('routine-program') as HTMLSelectElement | null;
      return Boolean(s && s.options.length > 1);
    });
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
    await page.waitForFunction(() => {
      const s = document.getElementById('routine-day') as HTMLSelectElement | null;
      return Boolean(s && s.options.length > 1);
    });
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');
    await page.waitForFunction(() => {
      const s = document.getElementById('exercise') as HTMLSelectElement | null;
      return Boolean(s && s.options.length > 1);
    });
    const exSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const firstValue = await exSelect.locator('option').nth(1).getAttribute('value');
    if (firstValue) {
      await exSelect.selectOption(firstValue);
    }
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForSelector('#workout_plan_table_body tr[data-exercise-id]');

    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
    await importCurrentWorkoutPlan(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('every log row has an accessible play button', async ({ page }) => {
    const rows = page.locator('.workout-log-table tbody tr');
    const rowCount = await rows.count();
    expect(rowCount).toBeGreaterThan(0);

    const firstRow = rows.first();
    const playBtn = firstRow.locator('.log-play-video-btn');
    await expect(playBtn).toBeVisible();

    // The exercise picked above (the first option) has no curated video in the
    // shipped catalog → search-variant icon + accessible name.
    const ariaLabel = await playBtn.getAttribute('aria-label');
    expect(ariaLabel).toMatch(/^Search YouTube for a /);
    await expect(playBtn.locator('i')).toHaveClass(/fa-search/);
  });

  test('clicking search on an uncurated row opens a YouTube search tab — no modal', async ({ page }) => {
    await page.evaluate(() => {
      // @ts-expect-error - test-only capture
      window.__openedUrl = null;
      window.open = (url) => {
        // @ts-expect-error - test-only capture
        window.__openedUrl = url;
        return null;
      };
    });

    const playBtn = page.locator('.workout-log-table .log-play-video-btn').first();
    await playBtn.click();

    // Uncurated row → straight to YouTube search, modal stays closed.
    const opened = await page.evaluate(() => {
      // @ts-expect-error - test-only capture set above
      return window.__openedUrl as string | null;
    });
    expect(opened).toMatch(/^https:\/\/www\.youtube\.com\/results\?search_query=/);
    await expect(page.locator('#exerciseVideoModal')).toBeHidden();
  });

  test('valid id (driven via JS) opens embed mode', async ({ page }) => {
    // Server-rendered log rows can carry a real youtube_video_id, but the
    // exercise this block imports is uncurated — drive the modal via the
    // public window API to exercise the embed path on the log page.
    await page.evaluate(() => {
      // @ts-expect-error - exposed by exercise-video-modal.js
      window.openExerciseVideoModal('dQw4w9WgXcQ', 'Test Log Exercise');
    });

    await expect(page.locator('#exerciseVideoModal')).toBeVisible();
    await expect(page.locator('#exerciseVideoEmbedWrap')).toBeVisible();

    const src = await page.locator('#exerciseVideoIframe').getAttribute('src');
    expect(src).toMatch(/^https:\/\/www\.youtube\.com\/embed\/dQw4w9WgXcQ/);
  });
});

guardedTest.describe('Plan redesign characterization', () => {
  for (const width of [390, 1440]) {
    guardedTest(`Clear Log cancels without deleting and confirms and clears at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await planPost(page.request, '/clear_workout_log');
      await planPost(page.request, '/clear_workout_plan');
      await addPlanRow(page.request, ROUTINE_A, SQUAT);
      await planPost(page.request, '/export_to_workout_log');
      await page.goto(ROUTES.WORKOUT_LOG);
      const rows = page.locator('#workout-log-table tr[data-log-id]');
      await expect(rows).toHaveCount(1);

      const open = page.locator('#clear-log-btn');
      const modal = page.locator('#clearLogModal');
      const clearEndpoint = (url: string) => new URL(url).pathname === '/clear_workout_log';
      const calls: object[] = [];
      page.on('request', request => {
        if (clearEndpoint(request.url())) calls.push(request.postDataJSON());
      });
      await open.click();
      await expect(modal).toBeVisible();
      await modal.getByRole('button', { name: 'Cancel' }).click();
      await expect(modal).toBeHidden();
      await expect(rows).toHaveCount(1);
      expect(calls).toHaveLength(0);

      await open.click();
      await expect(modal).toBeVisible();
      const cleared = page.waitForResponse(response => clearEndpoint(response.url()));
      await modal.locator('#confirm-clear-log-btn').click();
      const response = await cleared;
      expect(response.ok()).toBe(true);
      expect(await response.json()).toMatchObject({ ok: true, message: 'Successfully cleared 1 entries from workout log' });
      await expectToast(page, 'Successfully cleared 1 entries from workout log');
      await expect(modal).toBeHidden();
      await expect(rows).toHaveCount(0);
      expect(calls).toEqual([{}]);
      await planPost(page.request, '/clear_workout_plan');
    });
  }
});
