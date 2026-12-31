/**
 * E2E Test: Workout Plan
 * 
 * Tests the workout plan page functionality including:
 * - Routine selection cascade
 * - Filters apply/clear
 * - Add exercise flow
 * - Export actions
 */
import {
  effortEditor, verifyEffortAfterSwap, verifyEffortControls, verifyEffortHistory, verifyEffortTransfer, verifyPlanEffortResize,
} from './effort-sync';
import {
  armColdMotion, armMotion, armScroll, expectImmediateDisclosure, expectInstantVertical, expectKeyboardPaint, holdRequest,
  noNamedMotion, observed, ordinaryWitness, readMotion, readScroll, stationaryHover,
} from './motion-feedback';
import { armMotionTrace, nextMotionFrames, targetPaint, targetPosition } from './motion-interactions';
import type { Locator, Page, Request, Response, Route } from '@playwright/test';
import { test, expect } from './console-guard';
import { confirmErase, eraseError, eraseModalTransition, eraseReceipt, nextDocument, openErase } from './home-fixture';
import { renewGeneration } from './generation-client';
import { carriesRoutine, collectConsoleUrls } from './request-privacy';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import reviewMocks from './fixtures/routine-review-mocks.json';
import roleCells from './fixtures/exercise-role-cells.json';
import utilityCells from './fixtures/exercise-utility-cells.json';
import {
  API_ENDPOINTS,
  ROUTES,
  SELECTORS,
  expectToast,
  waitForPageReady,
  waitForWorkoutPlanReady,
  resetWorkoutPlan,
} from './fixtures';
import {
  BENCH, DEADLIFT, ROUTINE_A, ROUTINE_B, ROW, SQUAT, addHistoricalPlanRow, addPlanRow, addTheWidePhoneValues,
  allTab, details, loadPlan, planData, planPost, planRow, planRows, routineTab, unassignedTab, type PlanRow,
} from './workout-plan-fixture';
import {
  addPanel, filledPlanActions, filterToggle, moreButton, phonePlanProblems, planHeader, planPanel,
  planViewToggle, setDetails, setPlanView, setSupersetChoice, singleAddAction,
} from './workout-plan-redesign';

/**
 * Toggle the muscle-naming mode. The `#muscleModeToggle` button lives in the
 * navbar and can sit outside the viewport at desktop widths (same navbar-overflow
 * family as the dark-mode toggle in nav-dropdown.spec.ts), which makes
 * Playwright's actionability click time out. Dispatch the click directly — the
 * button's handler is what we're exercising, not its on-screen hit-testing.
 */
async function clickMuscleModeToggle(page: Page): Promise<void> {
  await page.evaluate(() => {
    const toggle = document.querySelector('#muscleModeToggle') as HTMLElement | null;
    toggle?.click();
  });
}

/**
 * #888 D2: the Add-exercise dropdown's unfiltered catalog is `GET /get_all_exercises`, the URL
 * the cascade's empty-routine steps (environment, program) also send. A wait on that URL must
 * therefore be tied to the step that sent it: `catalogOf` waits for the first catalog request
 * *issued* after it is armed, so an earlier step's response still in flight cannot satisfy it.
 */
function isCatalogRequest(request: Request) {
  return request.method() === 'GET' && new URL(request.url()).pathname === '/get_all_exercises';
}

async function catalogOf(page: Page, step: () => Promise<unknown>) {
  const sent = page.waitForRequest(isCatalogRequest);
  await step();
  const response = await (await sent).response();
  expect(response, 'the dropdown catalog request was answered').not.toBeNull();
  return response!;
}

/** Choose environment and program, waiting out each step's own refetch, then the day; return the day's catalog. */
async function chooseRoutineDay(page: Page, day: string) {
  await catalogOf(page, () => page.locator('#routine-env').selectOption('GYM'));
  await catalogOf(page, () => page.locator('#routine-program').selectOption('Full Body'));
  return catalogOf(page, () => page.locator('#routine-day').selectOption(day));
}

test.beforeEach(async ({ page }) => {
  await resetWorkoutPlan(page);
});

// Both transfer actions start with independent Plan and Log fixtures.
test.describe('Paired effort', () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test.beforeEach(async ({ page }) => { await planPost(page.request, '/clear_workout_log'); });
  test.afterEach(async ({ page }) => { await planPost(page.request, '/clear_workout_log'); });

  test('desktop Export to Workout Log saves, reloads, skips duplicates and clears both scores', async ({ page }) => {
    await verifyEffortTransfer(page, 'Plan');
  });

  test('mobile Import from Plan saves, reloads, skips duplicates and clears both scores', async ({ page }) => {
    await verifyEffortTransfer(page, 'Log');
  });

  test('typing, paste, steps and incomplete drafts preserve the last valid controls', async ({ page }) => {
    await verifyEffortControls(page);
  });

  test('resizing Plan from desktop to phone keeps the RPE draft focused and cancellable', async ({ page }) => {
    await verifyPlanEffortResize(page);
  });

  for (const surface of ['Plan', 'Log'] as const) {
    const editor = effortEditor(surface);
    test(surface + ' previews all whole values and cancels typing, stepping and invalid drafts without writes', async ({ page }) => {
      await editor.verifyDrafts(page);
    });

    for (const reject of [false, true]) {
      test.describe(surface + (reject ? ' delayed rejection' : ' delayed success'), () => {
        if (reject) test.use({ consoleAllowlist: { expected: editor.rejectionErrors } });
        test('locks just this pair, preserves another draft and accepts a retry after unlock', async ({ page }) => {
          await editor.verifyLock(page, reject);
        });
      });
    }
  }

  test('historical targets survive scoring, duplicate import and explicit same-value re-entry', async ({ page }) => {
    await verifyEffortHistory(page);
  });

  test('a late Plan read cannot replace a newer effort pair', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    const [entry] = await planData(page.request);
    await loadPlan(page);
    const row = planRow(page, entry.id);
    const held = await holdNextRoute(page, PLAN_PATH);
    await startPlanRead(page);
    const route = await held.next;
    const before = await route.fetch();
    expect((await before.json()).data).toMatchObject([{ rir: 2, rpe: 8 }]);
    try {
      const refresh = page.waitForResponse(PLAN_PATH);
      await row.locator('[data-field="rir"] button').click();
      const input = row.locator('[data-field="rir"] input');
      await input.fill('1');
      await expect(row.locator('[data-field="rpe"] button')).toHaveText('9');
      await input.press('Enter');
      expect((await (await refresh).json()).data).toMatchObject([{ rir: 1, rpe: 9 }]);
    } finally {
      await route.fulfill({ response: before });
    }
    await finishPlanRead(page);
    await allTab(page).click();
    await expect(row.locator('.plan-prescription')).toContainText('RIR 1 · RPE 9');
  });

  test('a late swap response cannot replace the newer effort pair in the cached Plan', async ({ page }) => {
    await verifyEffortAfterSwap(page);
  });
});

test.describe('Workout Plan Page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    // Deliberately still `waitForPageReady`. The readiness marker covers the
    // profile-estimate write and nothing else, and several tests in this block
    // read the plan table without waiting for the `fetchWorkoutPlan()` that
    // fills it. Here `networkidle` is doing real work, so dropping it would be
    // removing a guarantee rather than replacing one.
    await waitForPageReady(page);
  });


  test('page loads with all controls visible', async ({ page }) => {
    // Page is workout plan
    const workoutPage = page.locator(SELECTORS.PAGE_WORKOUT_PLAN);
    await expect(workoutPage).toBeVisible();
    await expect(page.locator('h1')).toContainText('Workout Plan');

    await expect(page.locator('#filters-form')).toBeHidden();
    await filterToggle(page).click();
    await expect(page.locator('#filters-form')).toBeVisible();

    // Routine cascade selectors should be visible
    await expect(page.locator(SELECTORS.ROUTINE_ENV)).toBeVisible();
    await expect(page.locator(SELECTORS.ROUTINE_PROGRAM)).toBeVisible();
    await expect(page.locator(SELECTORS.ROUTINE_DAY)).toBeVisible();

    // Exercise dropdown should be visible
    await expect(page.locator(SELECTORS.EXERCISE_SEARCH)).toBeVisible();

    // Action buttons should be visible
    await expect(page.locator(SELECTORS.ADD_EXERCISE_BTN)).toBeVisible();
    await expect(page.locator(SELECTORS.EXPORT_EXCEL_BTN)).toBeHidden();
    await moreButton(page).click();
    await expect(page.locator(SELECTORS.EXPORT_EXCEL_BTN)).toBeVisible();
    await expect(page.locator(SELECTORS.EXPORT_TO_LOG_BTN)).toBeVisible();

    await expect(page.getByRole('region', { name: 'Empty plan' })).toBeVisible();
    await expect(page.locator(SELECTORS.EXERCISE_TABLE)).toBeHidden();
  });

  test('routine breadcrumb renders option labels as literal text', async ({ page }) => {
    const label = '<b data-codeql-injected>Workout & recovery</b>';
    // No request URL may carry the injected label (checked at the end).
    const sentUrls: string[] = [];
    page.on('request', request => sentUrls.push(request.url()));
    await page.selectOption('#routine-env', 'GYM');
    await page.selectOption('#routine-program', 'Full Body');
    await page.selectOption('#routine-day', 'Workout A');
    const breadcrumb = page.locator('#routine-breadcrumb');
    await expect(breadcrumb).toHaveText('GYM→Full Body→Workout A');

    // Synthetic options test the sink; ordinary options come from fixed configuration.
    await page.locator('#routine-program').evaluate((element, value) => {
      (element as HTMLSelectElement).add(new Option(value, value));
    }, label);
    await page.selectOption('#routine-program', label);
    await expect(breadcrumb.locator('.breadcrumb-program')).toHaveText(label);
    await page.locator('#routine-day').evaluate((element, value) => {
      const select = element as HTMLSelectElement;
      select.add(new Option(value, value));
      select.disabled = false;
    }, label);
    await page.selectOption('#routine-day', label);
    await expect(breadcrumb.locator('.breadcrumb-routine')).toHaveText(label);
    await expect(breadcrumb).toHaveClass(/has-selection/);
    await expect(breadcrumb.locator('[data-codeql-injected]')).toHaveCount(0);

    await page.locator('#routine-env').evaluate((element, value) => {
      (element as HTMLSelectElement).add(new Option(value, value));
    }, label);
    await page.selectOption('#routine-env', label);
    await expect(breadcrumb.locator('.breadcrumb-env')).toHaveText(label);
    await expect(breadcrumb.locator('[data-codeql-injected]')).toHaveCount(0);
    await expect(breadcrumb).not.toHaveClass(/has-selection/);
    await page.waitForLoadState('networkidle');
    expect(sentUrls.filter(url => url.includes('data-codeql-injected')),
      'no request URL carries the chosen routine label').toEqual([]);
  });

  test('routine cascade: selecting environment enables program dropdown', async ({ page }) => {
    const envSelect = page.locator(SELECTORS.ROUTINE_ENV);
    const programSelect = page.locator(SELECTORS.ROUTINE_PROGRAM);
    const daySelect = page.locator(SELECTORS.ROUTINE_DAY);

    // Initially, program and day dropdowns should be disabled
    await expect(programSelect).toBeDisabled();
    await expect(daySelect).toBeDisabled();

    // Select GYM environment
    await envSelect.selectOption('GYM');

    // Program dropdown should now be enabled
    await expect(programSelect).toBeEnabled();
    // Day dropdown should still be disabled until program is selected
    await expect(daySelect).toBeDisabled();
  });

  test('routine cascade: selecting program enables workout dropdown', async ({ page }) => {
    const envSelect = page.locator(SELECTORS.ROUTINE_ENV);
    const programSelect = page.locator(SELECTORS.ROUTINE_PROGRAM);
    const daySelect = page.locator(SELECTORS.ROUTINE_DAY);

    // Select environment
    await envSelect.selectOption('GYM');
    await expect(programSelect).toBeEnabled();

    // Wait for program options to populate
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-program') as HTMLSelectElement;
      return select && select.options.length > 1;
    });

    // Select program (e.g., "Full Body")
    await programSelect.selectOption('Full Body');

    // Workout day dropdown should now be enabled
    await expect(daySelect).toBeEnabled();

    // Verify workout days are populated
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-day') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
  });

  test('routine cascade: complete selection updates hidden field', async ({ page }) => {
    // Select full routine cascade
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

    // Check hidden routine field has the composite value
    const hiddenRoutine = await page.locator('#routine').inputValue();
    expect(hiddenRoutine).toContain('GYM');
    expect(hiddenRoutine).toContain('Full Body');
    expect(hiddenRoutine).toContain('Workout A');
  });

  test('add exercise: successfully adds exercise to plan', async ({ page }) => {
    // First select a routine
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

    // Wait for exercise dropdown to be populated
    await page.waitForFunction(() => {
      const select = document.getElementById('exercise') as HTMLSelectElement;
      return select && select.options.length > 1;
    });

    // Select an exercise from the dropdown - pick one that's less likely to be in the plan
    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const options = await exerciseSelect.locator('option').all();
    
    // Try to find an exercise that may not be in the plan (pick from later options)
    let exerciseValue: string | null = null;
    for (let i = Math.min(10, options.length - 1); i >= 1; i--) {
      exerciseValue = await options[i].getAttribute('value');
      if (exerciseValue) break;
    }
    
    if (exerciseValue) {
      await exerciseSelect.selectOption(exerciseValue);
    }

    // Get initial row count
    const initialRows = await page.locator('#workout_plan_table_body tr').count();

    // Click add exercise button
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();

    // Wait for either: row count to increase OR a toast notification to appear
    // (Toast appears for successful add OR duplicate rejection)
    await Promise.race([
      page.waitForFunction((prevCount) => {
        const rows = document.querySelectorAll('#workout_plan_table_body tr');
        return rows.length > prevCount;
      }, initialRows, { timeout: 5000 }),
      page.waitForSelector('.toast', { timeout: 5000 })
    ]);

    // Verify either row was added OR toast appeared (both indicate the action worked)
    const newRows = await page.locator('#workout_plan_table_body tr').count();
    const toastVisible = await page.locator('.toast').isVisible().catch(() => false);
    
    // Test passes if rows increased OR a toast notification appeared
    expect(newRows > initialRows || toastVisible).toBe(true);
  });

  test('add exercise: an exercise used by another routine stays offered and addable', async ({ page }) => {
    // Regression: /get_routine_exercises used to LEFT JOIN user_selection and
    // keep only rows matching the queried routine or unassigned, so an exercise
    // already used by Workout A vanished from Workout B's dropdown. Since #888 the
    // dropdown sends the nameless GET /get_all_exercises; the property still holds.
    await catalogOf(page, () => page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM'));
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-program') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
    await catalogOf(page, () => page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body'));
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-day') as HTMLSelectElement;
      return select && select.options.length > 1;
    });

    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const addButton = page.locator(SELECTORS.ADD_EXERCISE_BTN);

    /** Pick the routine day, then wait out the dropdown refetch it triggers. */
    const selectDay = async (day: string): Promise<string> => {
      const catalogLoaded = await catalogOf(page, () => page.locator(SELECTORS.ROUTINE_DAY).selectOption(day));
      expect(catalogLoaded.status()).toBe(200);
      await page.waitForFunction(() => {
        const select = document.getElementById('exercise') as HTMLSelectElement;
        return select && select.options.length > 1;
      });
      return page.locator('#routine').inputValue();
    };

    /** The plan row for one exercise within one routine. */
    const planRow = (routine: string, exercise: string) =>
      page
        .locator(`#workout_plan_table_body tr[data-routine="${routine}"]`)
        .filter({ hasText: exercise });

    const routineA = await selectDay('Workout A');

    // Whichever exercise the catalog offers first is the one we reuse.
    const sharedExercise = await exerciseSelect.locator('option').nth(1).getAttribute('value');
    expect(sharedExercise).toBeTruthy();

    await exerciseSelect.selectOption(sharedExercise!);
    await addButton.click();
    await expect(planRow(routineA, sharedExercise!)).toHaveCount(1);

    // Same cascade, different day — the exercise must still be on offer.
    const routineB = await selectDay('Workout B');
    expect(routineB).not.toBe(routineA);
    await expect(exerciseSelect.locator(`option[value="${sharedExercise}"]`)).toHaveCount(1);

    await exerciseSelect.selectOption(sharedExercise!);
    await addButton.click();
    await expect(planRow(routineB, sharedExercise!)).toHaveCount(1);
  });

  test('add exercise: adding to a routine hidden by the active tab names the routine in the toast', async ({ page }) => {
    const workoutATab = page.locator('#routine-tabs [data-routine="GYM - Full Body - Workout A"]');
    const workoutBTab = page.locator('#routine-tabs [data-routine="GYM - Full Body - Workout B"]');
    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const addButton = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    const toast = page.locator(SELECTORS.TOAST);
    const toastBody = page.locator(SELECTORS.TOAST_BODY);
    const exerciseNames = page.locator('#workout_plan_table_body .exercise-name');

    const selectDay = async (day: string) => {
      const catalogLoaded = await catalogOf(page, () => page.locator(SELECTORS.ROUTINE_DAY).selectOption(day));
      expect(catalogLoaded.ok()).toBe(true);
    };

    const addExercise = async (exercise: string) => {
      await exerciseSelect.selectOption(exercise);
      await addButton.click();
    };

    await catalogOf(page, () => page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM'));
    await catalogOf(page, () => page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body'));
    await selectDay('Workout A');
    await addExercise('Barbell Squat');
    await expect(workoutATab.locator('.tab-count')).toHaveText('1');
    await expect(allTab(page)).toHaveAttribute('aria-selected', 'true');
    await expect(toast).toBeVisible();
    await expect(toastBody).toHaveText('Exercise added successfully');

    await selectDay('Workout B');
    await addExercise('Barbell Bench Press');
    await expect(workoutBTab.locator('.tab-count')).toHaveText('1');
    await workoutBTab.click();
    await addExercise('Dumbbell Bench Press');
    await expect(workoutBTab.locator('.tab-count')).toHaveText('2');
    await expect(toast).toBeVisible();
    await expect(toastBody).toHaveText('Exercise added successfully');
    await expect(exerciseNames).toHaveText(['Barbell Bench Press', 'Dumbbell Bench Press']);

    await selectDay('Workout A');
    await addExercise('Barbell Deadlift');
    await expect(workoutATab.locator('.tab-count')).toHaveText('2');
    await expect(toast).toBeVisible();
    await expect(toastBody).toHaveText(
      "Exercise added to GYM - Full Body - Workout A. Open that routine's tab to see it.",
    );
    await expect(workoutBTab).toHaveAttribute('aria-selected', 'true');
    await expect(exerciseNames).toHaveText(['Barbell Bench Press', 'Dumbbell Bench Press']);
  });

  test('clear filters button resets all filter dropdowns', async ({ page }) => {
    await filterToggle(page).click();
    // Find filter dropdowns and set some values
    const filterForm = page.locator('#filters-form');
    const filterSelects = filterForm.locator('select.filter-dropdown');
    
    // Try to set a filter if available (equipment filter, for example)
    const firstFilter = filterSelects.first();
    await firstFilter.waitFor({ state: 'visible' });
    
    // Get the first non-empty option
    const firstFilterOptions = await firstFilter.locator('option').all();
    if (firstFilterOptions.length > 1) {
      // Select first non-empty option
      const optionValue = await firstFilterOptions[1].getAttribute('value');
      if (optionValue) {
        await firstFilter.selectOption(optionValue);
      }
    }

    // Click clear filters button
    await page.locator(SELECTORS.CLEAR_FILTERS_BTN).click();

    // Verify filter is reset to empty/All
    const filterValue = await firstFilter.inputValue();
    expect(filterValue).toBe('');
  });

  test('filter dropdowns exist and have options', async ({ page }) => {
    await filterToggle(page).click();
    const filterForm = page.locator('#filters-form');
    await expect(filterForm).toBeVisible();

    // Check that at least some filter dropdowns exist (they're dynamically generated)
    const filterSelects = filterForm.locator('select.filter-dropdown');
    const count = await filterSelects.count();
    expect(count).toBeGreaterThan(0);
  });

  test('exercise table has correct structure', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page, true);
    const table = page.locator(SELECTORS.EXERCISE_TABLE);
    await expect(table).toBeVisible();

    // Check table headers exist
    const headers = table.locator('thead th');
    const headerCount = await headers.count();
    expect(headerCount).toBeGreaterThan(5); // Should have multiple columns

    // Check expected columns exist
    const tableHtml = await table.locator('thead').innerHTML();
    expect(tableHtml.toLowerCase()).toContain('routine');
    expect(tableHtml.toLowerCase()).toContain('exercise');
    expect(tableHtml.toLowerCase()).toContain('sets');
    expect(tableHtml.toLowerCase()).toContain('weight');
  });

  test('muscle naming toggle syncs workout table column visibility', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page, true);
    const tableModeToggle = page.locator('.tbl-view-mode-toggle[data-table-key="workout_plan"]');
    // The grouped desktop table (#848) shows Scientific-only data as a whole
    // Movement column and as a Tertiary line inside the Muscles cell.
    const advancedOnlyHeader = page.locator('th[data-group="movement"]');
    const advancedOnlyLine = planRows(page).first().locator('[data-label="Tertiary Muscle"]');

    await expect(tableModeToggle).toBeVisible();
    await expect(tableModeToggle).toContainText('Simple');
    await expect(advancedOnlyHeader).toBeHidden();
    await expect(advancedOnlyLine).toBeHidden();

    await clickMuscleModeToggle(page);

    await expect(tableModeToggle).toContainText('Advanced');
    await expect(advancedOnlyHeader).toBeVisible();
    await expect(advancedOnlyLine).toBeVisible();

    await clickMuscleModeToggle(page);

    await expect(tableModeToggle).toContainText('Simple');
    await expect(advancedOnlyHeader).toBeHidden();
    await expect(advancedOnlyLine).toBeHidden();
  });

  test('catalog captions follow both views for distinct parts and groups', async ({ page }) => {
    const cases = [
      ['Cable Neck Flexion', 'Primary', 'Neck', 'Neck'],
      ['Barbell Situp', 'Primary', 'Abs', 'Upper / Lower Abdominals'],
      ['Barbell Curtsy Lunge', 'Primary', 'Quads', 'Rectus Femoris / Outer Quadricep'],
      ['Cable Hip Adduction', 'Primary', 'Adductors', 'Hip Adductors'],
      ['Barbell Hip Thrust', 'Tertiary', 'Lower Back', 'Erector Spinae'],
      ['TRX Y Raise', 'Tertiary', 'Middle Traps', 'Middle Trapezius'],
      ['Machine Reverse Fly', 'Secondary', 'Rotator Cuff', 'Rotator Cuff'],
      [BENCH, 'Secondary', 'Triceps', 'Lateral Head Triceps, Medial Head Triceps'],
    ];
    for (const [exercise] of cases) await addPlanRow(page.request, ROUTINE_A, exercise);
    await loadPlan(page, true);
    for (const advanced of [false, true]) {
      if (advanced) await clickMuscleModeToggle(page);
      for (const [exercise, role, simple, scientific] of cases) {
        const row = planRows(page).filter({ hasText: exercise });
        await expect(row.locator(`[data-label="${role} Muscle"] .plan-group-value`))
          .toHaveText(advanced ? scientific : simple);
      }
    }
    const situp = planRows(page).filter({ hasText: 'Barbell Situp' });
    await expect(situp.locator('[data-label="Isolated Muscles"] .plan-group-value')).toHaveText('Rectus Abdominis');
    const lunge = planRows(page).filter({ hasText: 'Barbell Curtsy Lunge' });
    await expect(lunge.locator('[data-label="Secondary Muscle"] .plan-group-value')).toHaveText('Gluteus Maximus');
    await expect(lunge.locator('[data-label="Isolated Muscles"] .plan-group-value')).toHaveText('Gluteus Medius');
    await filterToggle(page).click();
    const response = page.waitForResponse(result => new URL(result.url()).pathname === '/filter_exercises');
    await page.locator('#tertiary_muscle_group').selectOption({ label: 'Erector Spinae' }, { force: true });
    const direct = await response;
    expect(direct.request().postDataJSON()['Tertiary Muscle Group']).toEqual({
      kind: 'label', value: 'Erector Spinae',
    });
    expect((await direct.json()).data).toContain('Barbell Hip Thrust');
  });

  test('muscle filter selections survive simple-to-scientific toggle', async ({ page }) => {
    const muscleFilters = [
      '#primary_muscle_group',
      '#secondary_muscle_group',
      '#tertiary_muscle_group',
      '#advanced_isolated_muscles',
    ];

    await page.waitForFunction(() => {
      const primary = document.getElementById('primary_muscle_group') as HTMLSelectElement | null;
      return Boolean(primary && Array.from(primary.options).some(option => option.value === 'chest'));
    });

    await page.evaluate((selectors) => {
      selectors.forEach((selector) => {
        const select = document.querySelector(selector) as HTMLSelectElement | null;
        if (!select) return;
        select.value = 'chest';
        select.dispatchEvent(new Event('change', { bubbles: true }));
      });
    }, muscleFilters);

    await clickMuscleModeToggle(page);

    await page.waitForFunction((selectors) => {
      return selectors.every((selector) => {
        const select = document.querySelector(selector) as HTMLSelectElement | null;
        return Boolean(select && select.value === 'chest' && select.selectedOptions[0]?.textContent?.includes('Chest'));
      });
    }, muscleFilters);
  });

  test('exact catalog choice survives a group key collision and a mode round trip', async ({ page }) => {
    // Include raw values in the HTML before the first dropdown rebuild.
    const values = ['lower-back', 'box\r\ncustom\u0000', ' \t '];
    await page.route('**/workout_plan', async route => {
      const response = await route.fetch();
      const raw = values.map(value => {
        const json = JSON.stringify(value);
        return `<option value='${json}' data-catalog="raw">${json} (catalog)</option>`;
      }).join('');
      const body = (await response.text()).replace(/<select id="primary_muscle_group"[^>]*>[\s\S]*?<\/option>/,
        match => match + raw);
      await route.fulfill({ response, body });
    });
    await page.reload();
    await waitForPageReady(page);
    await filterToggle(page).click();
    const select = page.locator('#primary_muscle_group');
    for (const raw of values.slice(1)) {
      const post = page.waitForRequest(request => new URL(request.url()).pathname === '/filter_exercises');
      await select.selectOption(JSON.stringify(raw), { force: true });
      expect((await post).postDataJSON()['Primary Muscle Group']).toEqual({ kind: 'raw', value: raw });
    }
    const posted = page.waitForRequest(request => new URL(request.url()).pathname === '/filter_exercises');
    await select.selectOption({ label: '"lower-back" (catalog)' }, { force: true });
    expect((await posted).postDataJSON()).toEqual({
      'Primary Muscle Group': { kind: 'raw', value: 'lower-back' },
    });
    const mode = page.locator('#muscleModeToggle');
    await clickMuscleModeToggle(page);
    await expect(mode).toHaveClass(/scientific-mode/);
    await expect(select.locator('option:checked')).toHaveAttribute('data-catalog', 'raw');
    await clickMuscleModeToggle(page);
    await expect(mode).not.toHaveClass(/scientific-mode/);
    await expect(select.locator('option:checked')).toHaveAttribute('data-catalog', 'raw');
    await catalogOf(page, () => page.locator('#clear-filters-btn').click());
    await expect(select).toHaveValue('');
  });

  test('catalog-only isolated targets return after a Simple mode round trip', async ({ page }) => {
    await filterToggle(page).click();
    const target = page.locator('#advanced_isolated_muscles');
    const mode = page.locator('#muscleModeToggle');
    await clickMuscleModeToggle(page);
    await expect(mode).toHaveClass(/scientific-mode/);
    await expect(target.locator('option[value="mid-lower-pectoralis"]')).toHaveCount(1);
    await clickMuscleModeToggle(page);
    await expect(mode).not.toHaveClass(/scientific-mode/);
    await clickMuscleModeToggle(page);
    await expect(mode).toHaveClass(/scientific-mode/);
    const filtered = page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
    await target.selectOption('mid-lower-pectoralis', { force: true });
    const matches = (await (await filtered).json()).data as string[];
    expect(matches).toHaveLength(8);
    await expect.poll(() => page.locator('#exercise').evaluate(select =>
      Array.from((select as HTMLSelectElement).options, option => option.value).filter(Boolean).sort()
    )).toEqual(matches.sort());
  });

  test('Force, Mechanic, Utility and Difficulty list every stored value and filter by it', async ({ page }) => {
    await filterToggle(page).click();
    const options = (id: string) => page.locator(`#${id}`).evaluate(select =>
      Array.from((select as HTMLSelectElement).options, option => option.textContent).slice(1));
    expect(await options('force')).toEqual(['Hold', 'Pull', 'Push']);
    expect(await options('mechanic')).toEqual(['Compound', 'Hold', 'Isolation']);
    expect(await options('utility')).toEqual(['Auxiliary', 'Basic', 'Conditioning', 'Mobility/Recovery', 'Strength']);
    expect(await options('difficulty')).toEqual(['Advanced', 'Beginner', 'Intermediate']);

    const choose = async (id: string, value: string) => {
      const filtered = page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
      await page.locator(`#${id}`).selectOption(value, { force: true });
      const response = await filtered;
      return { sent: response.request().postDataJSON(), names: (await response.json()).data as string[] };
    };
    const matching = async (filters: Record<string, string>) =>
      (await (await page.request.post('/filter_exercises', { data: filters })).json()).data as string[];
    // Beginner includes the exercises stored as novice, which has no option of its own.
    const beginner = await choose('difficulty', 'Beginner');
    expect(beginner.sent).toEqual({ Difficulty: 'Beginner' });
    expect(beginner.names).toEqual(await matching({ Difficulty: 'novice' }));
    expect(beginner.names).toContain('Cable Pushdown');
    // Strength has no approved meaning, so it is sent and matched as stored.
    const strength = await choose('utility', 'Strength');
    expect(strength.sent).toEqual({ Difficulty: 'Beginner', Utility: 'Strength' });
    expect(strength.names.length).toBeGreaterThan(600);
    expect(strength.names.length).toBeLessThan(beginner.names.length);
    expect(beginner.names).toEqual(expect.arrayContaining(strength.names));
    expect(await matching({ Difficulty: 'Beginner', Utility: 'strength' })).toEqual([]);
    await expect.poll(() => page.locator('#exercise').evaluate(select =>
      Array.from((select as HTMLSelectElement).options, option => option.value).filter(Boolean).sort()
    )).toEqual(strength.names.sort());
  });

  test('the Plan page names roles as the shared Excel cases expect', async ({ page }) => {
    // tests/test_exports.py checks the Excel cells against the same cases.
    const shown = await page.evaluate(async ({ cases, modulePath }) => {
      // The function that writes the three role lines of a Plan row.
      const { transformMuscleDisplay } = await import(modulePath) as {
        transformMuscleDisplay(value: string, type: string, details: string | null): string;
      };
      const view = (window as unknown as { FilterViewMode: { setViewMode(mode: string): void } }).FilterViewMode;
      const named = (mode: string) => {
        view.setViewMode(mode);
        return cases.map(([role, details]) => transformMuscleDisplay(role, 'primary', details || null));
      };
      const names = { simple: named('simple'), scientific: named('advanced') };
      view.setViewMode('simple');
      return names;
    }, { cases: roleCells, modulePath: '/static/js/modules/workout-plan-table.js' });
    expect(shown).toEqual({
      simple: roleCells.map(([, , simple]) => simple),
      scientific: roleCells.map(([, , , scientific]) => scientific),
    });
  });

  test('Utility reads alike on first render and after a swap, from stored text the API leaves alone', async ({ page }) => {
    // tests/test_exports.py checks the Excel cells against the same cases.
    const shown = await page.evaluate(cases => {
      const view = (window as unknown as { FilterViewMode: { transformUtilityDisplay(value: string): string } })
        .FilterViewMode;
      return cases.map(([stored]) => view.transformUtilityDisplay(stored));
    }, utilityCells);
    expect(shown).toEqual(utilityCells.map(([, name]) => name));

    await addPlanRow(page.request, ROUTINE_B, 'Cable Pushdown');
    await loadPlan(page, true);
    type Stored = PlanRow & { utility: string | null };
    const stored = (await planData(page.request) as Stored[]).find(record => record.exercise === 'Cable Pushdown')!;
    expect(stored.utility).toBe('Basic');
    const cell = planRow(page, stored.id).locator('td[data-label="Utility"]');
    await expect(cell).toHaveText('Basic');

    const swapped = page.waitForResponse(response => new URL(response.url()).pathname === '/replace_exercise');
    await planRow(page, stored.id).getByRole('button', { name: 'Swap exercise' }).click();
    const updated = (await (await swapped).json()).data.updated_row as Stored;
    await expect(planRow(page, stored.id).locator('.exercise-name')).toHaveText(updated.exercise);
    const names = Object.fromEntries(utilityCells) as Record<string, string>;
    await expect(cell).toHaveText(updated.utility ? names[updated.utility] ?? updated.utility : 'N/A');
    expect(Object.keys(names)).toContain(updated.utility);
    await planPost(page.request, '/remove_exercise', { id: stored.id });
  });

  test('direct Hamstrings association stays narrower than the group on a mode round trip', async ({ page }) => {
    await filterToggle(page).click();
    const target = page.locator('#advanced_isolated_muscles');
    const mode = page.locator('#muscleModeToggle');
    const filtered = () => page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
    const groupResponse = filtered();
    await target.selectOption('hamstrings', { force: true });
    const group = (await (await groupResponse).json()).data as string[];
    await clickMuscleModeToggle(page);
    await expect(mode).toHaveClass(/scientific-mode/);
    const directResponse = filtered();
    await target.selectOption({ label: 'Hamstrings' }, { force: true });
    const response = await directResponse;
    expect(response.request().postDataJSON()['Advanced Isolated Muscles']).toEqual({
      kind: 'label', value: 'hamstrings',
    });
    const direct = (await response.json()).data as string[];
    expect(direct).toHaveLength(5);
    expect(group).toEqual(expect.arrayContaining(direct));
    expect(group.length).toBeGreaterThan(direct.length);
    for (const advanced of [false, true]) {
      await clickMuscleModeToggle(page);
      await expect.poll(() => mode.evaluate(btn => btn.classList.contains('scientific-mode'))).toBe(advanced);
      await expect(target.locator('option:checked')).toHaveAttribute('data-catalog', 'label');
      await expect.poll(() => page.locator('#exercise').evaluate(select =>
        Array.from((select as HTMLSelectElement).options, option => option.value).filter(Boolean).sort()
      )).toEqual(direct.sort());
    }
  });

  test('Glutes excludes Adductors through a muscle naming round trip', async ({ page }) => {
    const fullCatalog = (await (await page.request.get('/get_all_exercises')).json()).data as string[];
    await filterToggle(page).click();
    const primary = page.locator('#primary_muscle_group');
    const results = () => page.locator('#exercise').evaluate(select =>
      Array.from((select as HTMLSelectElement).options, option => option.value).filter(Boolean).sort());
    const filtered = page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
    await primary.selectOption({ label: 'Glutes' }, { force: true });
    const expected = (await (await filtered).json()).data.sort() as string[];
    expect(expected).toContain('Band Hip Thrust');
    expect(expected).not.toContain('Cable Hip Adduction');
    expect(expected).not.toContain('Weighted Lying Hip Adduction');
    expect(expected.length).toBeLessThan(fullCatalog.length);
    await expect.poll(results).toEqual(expected);

    const filterRequests: Request[] = [];
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/filter_exercises') filterRequests.push(request);
    });
    const mode = page.locator('#muscleModeToggle');
    await clickMuscleModeToggle(page);
    await expect(mode).toHaveClass(/scientific-mode/);
    await expect(primary).toHaveValue('glutes');
    await expect.poll(results).toEqual(expected);

    await clickMuscleModeToggle(page);
    await expect(mode).not.toHaveClass(/scientific-mode/);
    await expect(primary.locator('option:checked')).toHaveText('Glutes');
    await expect.poll(results).toEqual(expected);
    expect(filterRequests).toHaveLength(0);

    const adductors = page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
    await primary.selectOption({ label: 'Adductors' }, { force: true });
    const matches = (await (await adductors).json()).data;
    expect(matches).toEqual(expect.arrayContaining(['Cable Hip Adduction', 'Weighted Lying Hip Adduction']));
    await expect.poll(results).toEqual(matches.sort());

    await catalogOf(page, () => page.locator('#clear-filters-btn').click());
    await expect.poll(results).toEqual(fullCatalog.sort());
  });

  test('routine tabs navigation exists', async ({ page }) => {
    // Routine tabs container should exist
    const routineTabs = page.locator('#routine-tabs');
    await expect(routineTabs).toBeVisible();

    // "All" tab should be present
    const allTab = page.locator('#tab-all');
    await expect(allTab).toBeVisible();
    await expect(allTab).toHaveClass(/active/);
  });

  test('export button is clickable and triggers action', async ({ page }) => {
    // Make sure we have some data first by adding an exercise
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

    // Select and add exercise
    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const firstOption = await exerciseSelect.locator('option').nth(1).getAttribute('value');
    if (firstOption) {
      await exerciseSelect.selectOption(firstOption);
    }
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();

    // Wait for row to be added
    await page.waitForSelector('#workout_plan_table_body tr');

    await moreButton(page).click();
    // Setup download handling
    const downloadPromise = page.waitForEvent('download', { timeout: 5000 }).catch(() => null);

    // Click export button
    await page.locator(SELECTORS.EXPORT_EXCEL_BTN).click();

    // Either download starts or toast shows
    const download = await downloadPromise;
    if (download) {
      expect(download.suggestedFilename()).toContain('xlsx');
    }
    // If no download, check for toast (could be empty plan warning)
  });

  test('weight field accepts decimals and preserves manual edits (Issue #5)', async ({ page }) => {
    // Wait for the exercise dropdown to be populated.
    await page.waitForFunction(() => {
      const select = document.getElementById('exercise') as HTMLSelectElement;
      return select && select.options.length > 1;
    });

    const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
    const options = await exerciseSelect.locator('option').all();
    const firstValue = await options[1].getAttribute('value');
    const secondValue =
      options.length > 2 ? await options[2].getAttribute('value') : null;
    expect(firstValue).toBeTruthy();
    expect(secondValue).toBeTruthy();

    // Select an exercise — this is the one-shot trigger that should apply
    // the profile estimate to the Weight field.
    await exerciseSelect.selectOption(firstValue!);

    // Wait for the estimate to be *applied*, not merely answered. The marker is
    // set synchronously inside the change handler, so unlike a `waitForResponse`
    // registered after `selectOption` it cannot miss a fast response, and it
    // clears only once the value has been written to the input.
    await waitForWorkoutPlanReady(page);

    const weightInput = page.locator('#weight');
    await expect(weightInput).toHaveAttribute('type', 'number');
    const stepAttr = await weightInput.getAttribute('step');
    expect(['any', '0.25']).toContain(stepAttr);

    // Decimal input must persist in the field.
    await weightInput.fill('17.5');
    await expect(weightInput).toHaveValue('17.5');

    // Blur to commit, then re-read — the manual decimal value must survive
    // the change-event clamp/normalization handler.
    await weightInput.blur();
    await expect(weightInput).toHaveValue('17.5');

    // Re-selecting the same exercise should NOT overwrite the user's edit
    // (selectOption with the same value does not fire `change` in the DOM,
    // but assert the value is still intact regardless).
    await expect(weightInput).toHaveValue('17.5');

    // Switching to a different exercise IS the trigger to re-apply the
    // estimate — the manual value may now be replaced by the new estimate.
    if (secondValue && secondValue !== firstValue) {
      await exerciseSelect.selectOption(secondValue);
      await waitForWorkoutPlanReady(page);
      // Weight should now be whatever the new estimate decided — just
      // assert it is a valid non-empty numeric value (not "17.5" frozen).
      const newValue = await weightInput.inputValue();
      expect(newValue).not.toBe('');
      expect(Number.isNaN(parseFloat(newValue))).toBe(false);
    }
  });

  test('Workout Controls "show the math" expander opens with steps and improvement hint (Issue #17)', async ({ page }) => {
    // Seed a cold-start scenario so the trace + improvement hint appear.
    await page.request.post('/api/user_profile', {
      data: {
        gender: 'M',
        age: 30,
        height_cm: 180,
        weight_kg: 75,
        experience_years: 3,
      },
    });
    // Wipe any saved reference lifts that might have leaked from prior tests.
    await page.request.post('/api/user_profile/lifts', {
      data: [
        { lift_key: 'barbell_bench_press', weight_kg: null, reps: null },
        { lift_key: 'barbell_bicep_curl', weight_kg: null, reps: null },
      ],
    });

    await page.reload();
    await waitForWorkoutPlanReady(page);

    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-program') as HTMLSelectElement | null;
      return Boolean(select && select.options.length > 1);
    });
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
    await page.waitForFunction(() => {
      const select = document.getElementById('routine-day') as HTMLSelectElement | null;
      return Boolean(select && select.options.length > 1);
    });
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');

    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption('Barbell Bench Press');
    await waitForWorkoutPlanReady(page);

    const toggle = page.locator('#workout-estimate-trace-toggle');
    const container = page.locator('#workout-estimate-trace');
    // Toggle is visible (trace is non-empty) and starts collapsed.
    await expect(toggle).toBeVisible();
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await expect(container).toBeHidden();

    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'true');
    await expect(container).toBeVisible();

    // Cold-start trace must call out its key inputs (Issue #17 §"What might
    // affect the score" — bodyweight, experience, preset, rounding).
    await expect(container).toContainText('Cold-start 1RM');
    await expect(container).toContainText('Light');
    await expect(container).toContainText(/Bodyweight ratio/);

    // Improvement hint surfaces a Profile-page link anchored to the
    // suggested lift row.
    const hintLink = container.locator('[data-trace-improvement-link]');
    await expect(hintLink).toBeVisible();
    const href = await hintLink.getAttribute('href');
    expect(href).toMatch(/\/user_profile.*barbell_bench_press/);
  });

  test('a partial log row yields the Profile back-squat suggestion, muscle-based until the direct field is saved (#977 AC1)', async ({ page }) => {
    const LOW_BAR = 'Barbell Low Bar Squat';
    const GLUTES = 'Barbell Low Bar Squat - glutes focused';
    const LIFT_KEYS = ['barbell_back_squat', 'hip_thrust'];
    const TIERS = ['complex', 'accessory', 'isolated'];
    const okPost = async (url: string, data: unknown) => {
      const response = await page.request.post(url, { data });
      expect(response.ok(), `${url} should succeed`).toBeTruthy();
      return response;
    };

    // Saved values to restore: units from the API, lifts and presets from the
    // server-rendered Profile page (there is no JSON read for them).
    const units = (await (await page.request.get('/api/user_profile/measurement_system')).json()).data.measurement_system;
    const profileHtml = await (await page.request.get('/user_profile')).text();
    const inputValue = (id: string) => {
      const match = profileHtml.match(new RegExp(`id="${id}"[^>]*?value="([^"]*)"`));
      expect(match, `${id} rendered on /user_profile`).not.toBeNull();
      return match![1] === '' ? null : Number(match![1]);
    };
    const savedLifts = LIFT_KEYS.map((key) => ({
      lift_key: key, weight_kg: inputValue(`lift-${key}-weight`), reps: inputValue(`lift-${key}-reps`),
    }));
    const savedPresets = Object.fromEntries(TIERS.map((tier) => {
      const match = profileHtml.match(new RegExp(`name="${tier}" value="(\\w+)" checked`));
      expect(match, `${tier} preset rendered on /user_profile`).not.toBeNull();
      return [tier, match![1]];
    }));
    const createdLogIds: number[] = [];

    const selectAndReadEstimate = async (exercise: string) => {
      const estimated = page.waitForResponse((r) => r.url().includes('/api/user_profile/estimate')
        && new URL(r.url()).searchParams.get('exercise') === exercise);
      await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(exercise);
      await estimated;
      await waitForWorkoutPlanReady(page);
    };
    const openMath = async () => {
      const toggle = page.locator('#workout-estimate-trace-toggle');
      if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click();
      const container = page.locator('#workout-estimate-trace');
      await expect(container).toBeVisible();
      return container;
    };

    try {
      await okPost('/api/user_profile/measurement_system', { measurement_system: 'metric' });
      await okPost('/api/user_profile/preferences', { complex: 'heavy', accessory: 'moderate', isolated: 'light' });
      await okPost('/api/user_profile/lifts', [
        { lift_key: 'barbell_back_squat', weight_kg: null, reps: null },
        { lift_key: 'hip_thrust', weight_kg: 40, reps: 6 },
      ]);
      await okPost('/add_exercise', {
        routine: 'GYM - Full Body - Workout A', exercise: LOW_BAR, sets: 3,
        min_rep_range: 6, max_rep_range: 8, rir: 2, rpe: 8, weight: 40,
      });
      await okPost('/export_to_workout_log', {});
      const logs = (await (await page.request.get('/get_workout_logs')).json()).data as Array<{ id: number; exercise: string }>;
      const logRow = logs.find((row) => row.exercise === LOW_BAR);
      expect(logRow, 'the exported log row').toBeTruthy();
      createdLogIds.push(logRow!.id);
      await okPost('/update_workout_log', { id: logRow!.id, updates: { scored_weight: 2.5 } });

      await page.reload();
      await waitForWorkoutPlanReady(page);
      await chooseRoutineDay(page, 'Workout A');

      // Direct field blank: the glute-focused squat keeps its hip-thrust estimate, labelled muscle-based.
      await selectAndReadEstimate(GLUTES);
      await expect(page.locator('#weight')).toHaveValue('26.25');
      await expect(page.locator('#workout-estimate-provenance')).toHaveText('from your profile (muscle-based)');
      const muscleMath = await openMath();
      await expect(muscleMath).toContainText('Muscle-based estimate from your saved reference lift');
      await expect(muscleMath).toContainText('Accessory tier used because no direct Barbell Back Squat reference is saved.');

      // Save the direct field, reselect: a fresh fetch now uses it directly.
      await okPost('/api/user_profile/lifts', [{ lift_key: 'barbell_back_squat', weight_kg: 90, reps: 6 }]);
      await selectAndReadEstimate(LOW_BAR);
      await selectAndReadEstimate(GLUTES);
      await expect(page.locator('#weight')).toHaveValue('91.25');
      await expect(page.locator('#workout-estimate-provenance')).toHaveText('from your profile');

      // AC1: the weight-only log row for the low-bar squat is skipped.
      await selectAndReadEstimate(LOW_BAR);
      await expect(page.locator('#weight')).toHaveValue('91.25');
      await expect(page.locator('#min_rep')).toHaveValue('4');
      await expect(page.locator('#max_rep_range')).toHaveValue('6');
      await expect(page.locator('#rir')).toHaveValue('1');
      await expect(page.locator('#workout-estimate-provenance')).toHaveText('from your profile');
      const math = await openMath();
      await expect(math).toContainText('From your saved reference lift');
      await expect(math).toContainText('Barbell Back Squat 90 kg × 6');
      await expect(math).toContainText('Preset: Heavy');

      const plan = (await (await page.request.get('/get_workout_plan')).json()).data as Array<{ exercise: string; weight: number }>;
      expect(plan.filter((row) => row.exercise === LOW_BAR).map((row) => row.weight)).toEqual([40]);
      const after = (await (await page.request.get('/get_workout_logs')).json()).data as Array<{ id: number; scored_weight: number; scored_max_reps: number | null }>;
      const kept = after.find((row) => row.id === logRow!.id);
      expect([kept?.scored_weight, kept?.scored_max_reps]).toEqual([2.5, null]);
    } finally {
      for (const id of createdLogIds) {
        await page.request.post('/delete_workout_log', { data: { id } });
      }
      await resetWorkoutPlan(page);
      await okPost('/api/user_profile/lifts', savedLifts);
      await okPost('/api/user_profile/preferences', savedPresets);
      await okPost('/api/user_profile/measurement_system', { measurement_system: units });
    }
  });

  test('incline references carry their load basis: per hand for dumbbells, total for barbells, in kg and lb (#978)', async ({ page }) => {
    const DUMBBELL = 'Dumbbell Incline Bench Press';
    const BARBELL = 'Barbell Incline Bench Press';
    const LIFT_KEYS = ['incline_dumbbell_bench_press', 'incline_bench_press'];
    const TIERS = ['complex', 'accessory', 'isolated'];
    const okPost = async (url: string, data: unknown) => {
      const response = await page.request.post(url, { data });
      expect(response.ok(), `${url} should succeed`).toBeTruthy();
      return response;
    };

    const units = (await (await page.request.get('/api/user_profile/measurement_system')).json()).data.measurement_system;
    const profileHtml = await (await page.request.get('/user_profile')).text();
    const inputValue = (id: string) => {
      const match = profileHtml.match(new RegExp(`id="${id}"[^>]*?value="([^"]*)"`));
      expect(match, `${id} rendered on /user_profile`).not.toBeNull();
      return match![1] === '' ? null : Number(match![1]);
    };
    const savedLifts = LIFT_KEYS.map((key) => ({
      lift_key: key, weight_kg: inputValue(`lift-${key}-weight`), reps: inputValue(`lift-${key}-reps`),
    }));
    const savedPresets = Object.fromEntries(TIERS.map((tier) => {
      const match = profileHtml.match(new RegExp(`name="${tier}" value="(\\w+)" checked`));
      expect(match, `${tier} preset rendered on /user_profile`).not.toBeNull();
      return [tier, match![1]];
    }));

    const selectAndReadEstimate = async (exercise: string) => {
      const estimated = page.waitForResponse((r) => r.url().includes('/api/user_profile/estimate')
        && new URL(r.url()).searchParams.get('exercise') === exercise);
      await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(exercise);
      await estimated;
      await waitForWorkoutPlanReady(page);
    };
    const openMath = async () => {
      const toggle = page.locator('#workout-estimate-trace-toggle');
      if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click();
      const container = page.locator('#workout-estimate-trace');
      await expect(container).toBeVisible();
      return container;
    };
    const step = (container: Locator, label: string) => container.locator('li').filter({
      has: page.locator('.workout-estimate-trace-step-label', { hasText: new RegExp(`^${label}$`) }),
    });
    const reloadToPlan = async () => {
      await page.reload();
      await waitForWorkoutPlanReady(page);
      await chooseRoutineDay(page, 'Workout A');
    };

    try {
      await okPost('/api/user_profile/measurement_system', { measurement_system: 'metric' });
      await okPost('/api/user_profile/preferences', { complex: 'heavy', accessory: 'moderate', isolated: 'light' });
      await okPost('/api/user_profile/lifts', [
        { lift_key: 'incline_dumbbell_bench_press', weight_kg: 24, reps: 8 },
        { lift_key: 'incline_bench_press', weight_kg: 24, reps: 8 },
      ]);
      await reloadToPlan();

      // Metric, dumbbell: per-hand reference and per-hand working weight.
      await selectAndReadEstimate(DUMBBELL);
      await expect(page.locator('#weight')).toHaveValue('26');
      await expect(page.locator('#weight-hand-hint')).toBeVisible();
      const dumbbellMath = await openMath();
      await expect(step(dumbbellMath, 'Reference lift')).toContainText('24 kg × 8');
      await expect(step(dumbbellMath, 'Reference lift').locator('.workout-estimate-trace-step-value')).toHaveText(/ \(per hand\)$/);
      await expect(step(dumbbellMath, 'Working weight').locator('.workout-estimate-trace-step-value')).toHaveText('26 kg (per hand)');

      // Metric, barbell: total reference, no hand hint and no conversion step.
      await selectAndReadEstimate(BARBELL);
      await expect(page.locator('#weight')).toHaveValue('26.25');
      await expect(page.locator('#weight-hand-hint')).toBeHidden();
      const barbellMath = await openMath();
      await expect(step(barbellMath, 'Reference lift').locator('.workout-estimate-trace-step-value')).toHaveText(/ \(total\)$/);
      await expect(step(barbellMath, 'Dumbbell load conversion')).toHaveCount(0);
      await expect(step(barbellMath, 'Working weight').locator('.workout-estimate-trace-step-value')).not.toContainText('per hand');

      // Imperial: converted lb numbers, never kg.
      await okPost('/api/user_profile/measurement_system', { measurement_system: 'imperial' });
      await reloadToPlan();
      await selectAndReadEstimate(DUMBBELL);
      await expect(page.locator('#weight')).toHaveValue('55');
      await expect(page.locator('#weight-hand-hint')).toBeVisible();
      const dumbbellLb = await openMath();
      const dumbbellReference = step(dumbbellLb, 'Reference lift');
      await expect(dumbbellReference).toContainText(/lb/);
      await expect(dumbbellReference.locator('.workout-estimate-trace-step-value')).toHaveText(/ \(per hand\)$/);
      await expect(dumbbellReference.locator('.workout-estimate-trace-step-value')).not.toContainText('kg');
      await expect(step(dumbbellLb, 'Working weight').locator('.workout-estimate-trace-step-value')).toHaveText('55 lb (per hand)');

      await selectAndReadEstimate(BARBELL);
      await expect(page.locator('#weight')).toHaveValue('57.5');
      await expect(page.locator('#weight-hand-hint')).toBeHidden();
      const barbellLb = await openMath();
      const barbellReference = step(barbellLb, 'Reference lift').locator('.workout-estimate-trace-step-value');
      await expect(barbellReference).toHaveText(/ \(total\)$/);
      await expect(barbellReference).not.toContainText('kg');
      await expect(step(barbellLb, 'Dumbbell load conversion')).toHaveCount(0);
      await expect(step(barbellLb, 'Working weight').locator('.workout-estimate-trace-step-value')).toHaveText('57.5 lb');
    } finally {
      await resetWorkoutPlan(page);
      await okPost('/api/user_profile/lifts', savedLifts);
      await okPost('/api/user_profile/preferences', savedPresets);
      await okPost('/api/user_profile/measurement_system', { measurement_system: units });
    }
  });

  test('generate starter plan modal opens', async ({ page }) => {
    // Click generate starter plan button
    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await expect(generateBtn).toBeVisible();
    await generateBtn.click();

    // Modal should open
    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible({ timeout: 5000 });
    await expect(modal.locator('.modal-title')).toContainText('Generate Starter Plan');

    // Verify modal has expected content/structure
    await expect(modal.locator('.modal-body')).toBeVisible();
    await expect(modal.locator('.btn-close')).toBeVisible();
  });
});

test.describe('Plan Generator v1.5.0 Features', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForWorkoutPlanReady(page);
  });


  for (const width of [390, 768, 1440]) {
    test(`overhead restriction has visible, accessible help at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await moreButton(page).click();
      await page.locator('#generate-plan-btn').click();
      const modal = page.locator('#generatePlanModal');
      const help = 'Excludes overhead presses, overhead raises and exercises that hold a weight overhead. ' +
        'Pulling and hanging exercises remain available.';
      const checkbox = modal.getByRole('checkbox', { name: 'No Overhead Movements' });
      await expect(modal.getByText(help, { exact: true })).toBeVisible();
      await expect(checkbox).toHaveAccessibleDescription(help);
      for (const part of [modal, modal.locator('.modal-body'), modal.locator('#gen-no-overhead-help')]) {
        expect(await part.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
      }
      await checkbox.check();
      await expect(modal.locator('#gen-no-deadlift')).not.toBeChecked();
    });
  }

  test('generate plan modal has priority muscles option', async ({ page }) => {
    // Open the generate plan modal
    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await generateBtn.click();

    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Check for priority muscles selector (v1.5.0 feature)
    const priorityMuscles = modal.locator('#priority-muscles, [name="priority_muscles"], select[data-field="priority_muscles"]');
    
    // If the priority muscles field exists, verify it works
    if (await priorityMuscles.count() > 0) {
      await expect(priorityMuscles).toBeVisible();
    }

    // Close modal
    await page.keyboard.press('Escape');
  });

  test('generate plan modal has time budget option', async ({ page }) => {
    // Open the generate plan modal
    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await generateBtn.click();

    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Check for time budget input (v1.5.0 feature)
    const timeBudget = modal.locator('#time-budget, [name="time_budget_minutes"], input[data-field="time_budget"]');
    
    // If the time budget field exists, verify it accepts numeric input
    if (await timeBudget.count() > 0) {
      await expect(timeBudget).toBeVisible();
      // Time budget should accept numbers
      await timeBudget.fill('45');
      await expect(timeBudget).toHaveValue('45');
    }

    // Close modal
    await page.keyboard.press('Escape');
  });

  test('generate plan modal has merge mode toggle', async ({ page }) => {
    // Open the generate plan modal
    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await generateBtn.click();

    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Check for merge mode checkbox (v1.5.0 feature)
    const mergeMode = modal.locator('#merge-mode, [name="merge_mode"], input[type="checkbox"][data-field="merge_mode"]');
    
    // If merge mode toggle exists, verify it's functional
    if (await mergeMode.count() > 0) {
      await expect(mergeMode).toBeVisible();
    }

    // Close modal
    await page.keyboard.press('Escape');
  });

  test('generator API returns priority muscles option', async ({ request }) => {
    const response = await request.get('/get_generator_options');
    expect(response.ok()).toBeTruthy();
    
    const data = await response.json();
    expect(data.data).toHaveProperty('priority_muscles');
    expect(data.data.priority_muscles).toHaveProperty('available');
    expect(Array.isArray(data.data.priority_muscles.available)).toBe(true);
    expect(data.data.priority_muscles.available.length).toBeGreaterThan(0);
    expect(data.data.priority_muscles).toHaveProperty('max_selections');
    expect(data.data.priority_muscles.max_selections).toBe(2);
  });

  test('generator API returns time budget presets', async ({ request }) => {
    const response = await request.get('/get_generator_options');
    expect(response.ok()).toBeTruthy();
    
    const data = await response.json();
    expect(data.data).toHaveProperty('time_budget');
    expect(data.data.time_budget).toHaveProperty('min');
    expect(data.data.time_budget).toHaveProperty('max');
    expect(data.data.time_budget).toHaveProperty('presets');
    expect(Array.isArray(data.data.time_budget.presets)).toBe(true);
  });

  test('Starter Plan respects corrected movement patterns in a three-day preview', async ({ request }) => {
    const response = await request.post('/generate_starter_plan', {
      data: {
        training_days: 3, environment: 'gym', experience_level: 'intermediate', persist: false,
        equipment_whitelist: ['Barbell', 'Dumbbells', 'Cables', 'Machine', 'Bodyweight'],
      },
    });
    expect(response.status()).toBe(200);
    const { data } = await response.json();
    const rows = Object.values<{ exercise: string; pattern: string }[]>(data.routines).flat();
    const holds = rows.filter(row => row.pattern === 'core_static');
    expect(holds.length).toBeGreaterThan(0);
    expect(holds.map(row => row.exercise)).not.toContain('Dumbbell Suitcase Crunch');
    const changes: Record<string, [string, string | null, string, string | null]> = JSON.parse(
      readFileSync(path.join(__dirname, '../tests/fixtures/catalog_patterns_1081.json'), 'utf8'),
    );
    for (const row of rows) {
      const correction = changes[row.exercise];
      if (correction) expect(row.pattern, row.exercise).toBe(correction[2]);
    }
  });

  test('generator API validates priority muscles limit', async ({ request }) => {
    const plannedSets = async (priorityMuscles: string[]) => {
      const response = await request.post('/generate_starter_plan', {
        data: {
          training_days: 2,
          environment: 'gym',
          priority_muscles: priorityMuscles,
          persist: false
        }
      });
      expect(response.status()).toBe(200);
      const { data } = await response.json();
      return Object.values<number>(data.sets_per_routine).reduce((sum, sets) => sum + sets, 0);
    };

    // The generator accepts a longer list and uses only the first two muscles.
    // Each of these three adds sets to this plan on its own.
    const none = await plannedSets([]);
    const chest = await plannedSets(['Chest']);
    const quadriceps = await plannedSets(['Quadriceps']);
    for (const alone of [chest, quadriceps, await plannedSets(['Back'])]) {
      expect(alone).toBeGreaterThan(none);
    }

    // More than either muscle alone: both are used.
    const firstTwo = await plannedSets(['Chest', 'Quadriceps']);
    expect(firstTwo).toBeGreaterThan(Math.max(chest, quadriceps));
    // A third muscle changes nothing.
    expect(await plannedSets(['Chest', 'Quadriceps', 'Back'])).toBe(firstTwo);
  });
});

// ============================================================================
// Toast severity contract (Track A1) — app.js's generateStarterPlan() previously
// called showToast(message, type) instead of showToast(type, message). toast.js's
// legacy-signature fallback (modules/toast.js:236-248) treats any non-boolean 2nd
// arg as a falsy legacyIsError, so both the client-side validation warning and
// the server-error path silently rendered as a green "success" toast. These
// tests pin the correct severity class (bg-warning / bg-danger) as well as the
// message, so a regression back to the reversed argument order fails loudly.
// ============================================================================

test.describe('Starter plan toast severity contract', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForWorkoutPlanReady(page);
  });


  test('no-equipment-selected guard renders a warning toast, not success', async ({ page }) => {
    await moreButton(page).click();
    await page.locator('#generate-plan-btn').click();
    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Uncheck every equipment box via the modal's own "None" shortcut so
    // generateStarterPlan() hits the client-side equipment-required guard
    // (app.js: showToast('warning', 'Please select at least one equipment type.'))
    // instead of reaching the API.
    await page.locator('button[onclick*="checked = false"]').click();

    await page.locator('#generatePlanSubmit').click();

    const toast = page.locator('#liveToast');
    await expect(toast).toBeVisible({ timeout: 5000 });
    await expect(toast).toHaveClass(/bg-warning/);
    await expect(toast).not.toHaveClass(/bg-success/);
    await expect(page.locator('#toast-body')).toContainText('Please select at least one equipment type.');

    // Submission was blocked client-side, so the modal stays open.
    await expect(modal).toBeVisible();
  });

  test('a generated plan that failed to save leaves the modal open for retry', async ({ page }) => {
    await page.route('**/generate_starter_plan', route => route.fulfill({
      json: { ok: true, status: 'success', data: {
        persisted: false, persist_error: 'Failed to save generated plan', routines: {}, total_exercises: 0,
      } },
    }));
    await moreButton(page).click();
    await page.locator('#generate-plan-btn').click();
    await page.locator('#generatePlanSubmit').click();
    await expect(page.locator('#toast-body')).toContainText('Failed to save generated plan');
    await expect(page.locator('#liveToast')).toHaveClass(/bg-danger/);
    await expect(page.locator('#generatePlanModal')).toBeVisible();
    await expect(page.locator('#generatePlanSubmit')).toBeEnabled();
  });

  // Only the deliberately rejected HTTP request needs a console allowance.
  test.describe('server rejection', () => {
    // This test fulfils /generate_starter_plan with a 400 on purpose, so these
    // four errors are the assertion's own stimulus, not a defect. Each is
    // anchored; the request id is the only variable part.
    test.use({
      consoleAllowlist: {
        expected: [
          {
            match: /^Failed to load resource: the server responded with a status of 400 \(Bad Request\)$/,
            reason: 'Chromium reports the deliberately-mocked 400 from /generate_starter_plan',
          },
          {
            match: /^\[req_[0-9a-z_]+\] API Error: \{url: \/generate_starter_plan, method: POST, status: 400, error: Object\}$/,
            reason: 'fetch-wrapper.js logs the non-2xx it was given by the route mock',
          },
          {
            match: /^\[req_[0-9a-z_]+\] API Error \(final\): \{url: \/generate_starter_plan, method: POST, error: Object\}$/,
            reason: 'fetch-wrapper.js logs once more after exhausting retries on the mocked 400',
          },
          {
            // `UNKNOWN_ERROR` is what normalizeError() falls back to for a body
            // with no `code`. Deliberately pinned: if the route or fetch-wrapper
            // starts emitting a real code, this reds and the pattern should be
            // re-derived from the new output rather than widened.
            match: /^Error generating plan: \{code: UNKNOWN_ERROR, message: No exercises available for the selected filters\., requestId: req_[0-9a-z_]+\}$/,
            reason: 'app.js generateStarterPlan() logs the rejection whose toast this test asserts',
          },
        ],
      },
    });

    test('server-rejected generation renders an error toast with the server message, not success', async ({ page }) => {
      await page.route('**/generate_starter_plan', async route => {
        await route.fulfill({
          status: 400,
          contentType: 'application/json',
          body: JSON.stringify({ message: 'No exercises available for the selected filters.' }),
        });
      });

      await moreButton(page).click();
      await page.locator('#generate-plan-btn').click();
      const modal = page.locator('#generatePlanModal');
      await expect(modal).toBeVisible({ timeout: 5000 });

      await page.locator('#generatePlanSubmit').click();

      const toast = page.locator('#liveToast');
      await expect(toast).toBeVisible({ timeout: 5000 });
      await expect(toast).toHaveClass(/bg-danger/);
      await expect(toast).not.toHaveClass(/bg-success/);
      await expect(page.locator('#toast-body')).toContainText('No exercises available for the selected filters.');
    });
  });
});

// ============================================================================
// Muscle selector — single MuscleMap body map
//
// One MuscleMap anatomy figure (id="body-{anterior,posterior}-hypertrophy-advanced")
// is used for both front and back. There is no Simple/Advanced toggle; regions
// are single-key (data-canonical-muscles) and select exactly their muscle.
// ============================================================================

test.describe('Muscle selector body map', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForWorkoutPlanReady(page);

    await moreButton(page).click();
    await page.locator('#generate-plan-btn').click();
    await expect(page.locator('#generatePlanModal')).toBeVisible({ timeout: 5000 });
    // Wait for the inline SVG fetch + render in the modal.
    await expect(
      page.locator('#muscle-selector-container #svg-container svg')
    ).toBeVisible({ timeout: 5000 });
  });


  test('mounts the MuscleMap figure with no Simple/Advanced toggle', async ({ page }) => {
    const svg = page.locator('#muscle-selector-container #svg-container svg');
    await expect(svg).toHaveAttribute('id', /body-anterior-hypertrophy-advanced/);
    // The Simple/Advanced toggle has been removed.
    await expect(page.locator('#muscle-selector-container [data-view]')).toHaveCount(0);
  });

  test('clicking a region selects exactly that muscle, not neighbours', async ({ page }) => {
    await page
      .locator('#muscle-selector-container svg [data-canonical-muscles="chest"]')
      .first()
      .click();

    await expect(
      page.locator('#muscle-selector-container .legend-item[data-muscle="chest"] .legend-checkbox.checked')
    ).toBeVisible();
    for (const other of ['abs', 'biceps']) {
      await expect(
        page.locator(`#muscle-selector-container .legend-item[data-muscle="${other}"] .legend-checkbox.checked`)
      ).toHaveCount(0);
    }
  });

  test('back tab loads the posterior figure and front selection persists', async ({ page }) => {
    const svg = page.locator('#muscle-selector-container #svg-container svg');

    // Select a front muscle.
    await page.locator('#muscle-selector-container svg [data-canonical-muscles="chest"]').first().click();
    await expect(
      page.locator('#muscle-selector-container .legend-item[data-muscle="chest"] .legend-checkbox.checked')
    ).toBeVisible();

    // Back tab → posterior MuscleMap figure; select the glutes region.
    await page.locator('#muscle-selector-container [data-side="back"]').click();
    await expect(svg).toHaveAttribute('id', /body-posterior-hypertrophy-advanced/);
    await page.locator('#muscle-selector-container svg [data-canonical-muscles="gluteal"]').first().click();
    await expect(
      page.locator('#muscle-selector-container .legend-item[data-muscle="glutes"] .legend-checkbox.checked')
    ).toBeVisible();

    // Front selection survives the tab round trip.
    await page.locator('#muscle-selector-container [data-side="front"]').click();
    await expect(svg).toHaveAttribute('id', /body-anterior-hypertrophy-advanced/);
    await expect(
      page.locator('#muscle-selector-container .legend-item[data-muscle="chest"] .legend-checkbox.checked')
    ).toBeVisible();
  });
});

// ============================================================================
// §5 — Exercise reference video modal (PLANNING.md §5)
//
// Pattern A: a single video button per row. Curated exercises open a modal
// that embeds via youtube.com/embed. Uncurated exercises open a YouTube
// search tab directly. Closing the modal clears the iframe src.
// ============================================================================

test.describe('Exercise reference video modal (workout-plan)', () => {
  test.beforeEach(async ({ page }) => {

    // Block the real YouTube embed network. These specs assert the iframe `src`
    // attribute + link wiring, not playback; loading the real embed pulls in
    // YouTube scripts that emit intermittent console errors (e.g. a
    // compute-pressure permissions-policy violation) which flake the
    // console-error collector in CI. A 204 keeps the src attribute intact
    // without committing a cross-origin document in the iframe.
    await page.route(/^https:\/\/www\.youtube\.com\/embed\//, (route) =>
      route.fulfill({ status: 204 }),
    );

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForWorkoutPlanReady(page);

    // Seed one exercise into the plan so a row renders with the play button.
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
    await page.waitForSelector('#workout_plan_table_body tr');
  });


  test('every row has an accessible play button next to Swap', async ({ page }) => {
    const rows = page.locator('#workout_plan_table_body tr');
    const rowCount = await rows.count();
    expect(rowCount).toBeGreaterThan(0);

    const firstRow = rows.first();
    const playBtn = firstRow.locator('.btn-video');
    await expect(playBtn).toBeVisible();

    // The exercise picked above (the first option) has no curated video in the
    // shipped catalog → search-variant icon + accessible name.
    const ariaLabel = await playBtn.getAttribute('aria-label');
    expect(ariaLabel).toMatch(/^Search YouTube for a /);
    await expect(playBtn.locator('i')).toHaveClass(/fa-search/);

    const swapBtn = firstRow.locator('.btn-swap');
    await expect(swapBtn).toBeVisible();
  });

  test('uncurated exercise (NULL youtube_video_id) opens a YouTube search tab — no modal', async ({ page }) => {
    // Stub window.open so the click captures the target URL without spawning a
    // real YouTube tab (deterministic, network-free).
    await page.evaluate(() => {
      // @ts-expect-error - test-only capture
      window.__openedUrl = null;
      window.open = (url) => {
        // @ts-expect-error - test-only capture
        window.__openedUrl = url;
        return null;
      };
    });

    const playBtn = page.locator('#workout_plan_table_body tr .btn-video').first();
    await playBtn.click();

    // Goes straight to YouTube search results — the modal never opens.
    const opened = await page.evaluate(() => {
      // @ts-expect-error - test-only capture set above
      return window.__openedUrl as string | null;
    });
    expect(opened).toMatch(/^https:\/\/www\.youtube\.com\/results\?search_query=/);
    await expect(page.locator('#exerciseVideoModal')).toBeHidden();
  });

  test('valid id opens embed mode; close clears iframe src', async ({ page }) => {
    // Drive the modal directly via its public API. This exercises the JS
    // logic without mutating the live exercises table — equivalent to a
    // curated youtube_video_id arriving in the row data.
    // Open and wait for Bootstrap to FINISH the show transition
    // (`shown.bs.modal`). Interacting before the transition completes makes
    // Bootstrap drop the dismiss click — hide() is a no-op while transitioning —
    // which left the modal open (the actual 1-in-N CI flake here). Registering
    // the listener before show() closes the race.
    await page.evaluate(() => {
      return new Promise<void>((resolve) => {
        const el = document.getElementById('exerciseVideoModal');
        el?.addEventListener('shown.bs.modal', () => resolve(), { once: true });
        // @ts-expect-error - exposed by static/js/modules/exercise-video-modal.js
        window.openExerciseVideoModal('dQw4w9WgXcQ', 'Test Exercise');
      });
    });

    const modal = page.locator('#exerciseVideoModal');
    await expect(modal).toBeVisible();

    // Embed visible.
    await expect(page.locator('#exerciseVideoEmbedWrap')).toBeVisible();

    const iframe = page.locator('#exerciseVideoIframe');
    // Auto-retrying assertion (not a one-shot getAttribute) — robust even though
    // openExerciseVideoModal sets src synchronously.
    await expect(iframe).toHaveAttribute(
      'src',
      /^https:\/\/www\.youtube\.com\/embed\/dQw4w9WgXcQ/,
    );

    const externalLink = page.locator('#exerciseVideoExternalLink');
    const externalHref = await externalLink.getAttribute('href');
    expect(externalHref).toBe('https://www.youtube.com/watch?v=dQw4w9WgXcQ');
    expect(await externalLink.getAttribute('target')).toBe('_blank');
    expect(await externalLink.getAttribute('rel')).toBe('noopener noreferrer');

    // Close — iframe src must be blanked so playback stops. The blank happens in
    // the `hidden.bs.modal` handler (exercise-video-modal.js), which can fire a
    // tick after Playwright considers the modal hidden; poll so the read can't
    // race the handler.
    await page.locator('#exerciseVideoModal .btn-close').click();
    await expect(modal).toBeHidden();
    await expect
      .poll(async () => {
        const srcAfter = await iframe.getAttribute('src');
        return srcAfter === '' || srcAfter === null;
      })
      .toBe(true);
  });

  test('opening for a different exercise swaps the URL cleanly', async ({ page }) => {
    // First open: id A, expect iframe src to match A and title to mention A.
    await page.evaluate(() => {
      // @ts-expect-error - exposed by exercise-video-modal.js
      window.openExerciseVideoModal('dQw4w9WgXcQ', 'First Exercise');
    });
    await expect(page.locator('#exerciseVideoModal')).toBeVisible();
    await expect(page.locator('#exerciseVideoIframe')).toHaveAttribute(
      'src',
      /embed\/dQw4w9WgXcQ/,
    );
    await expect(page.locator('#exerciseVideoModalExerciseName')).toContainText(
      'First Exercise',
    );

    // Second call (modal still open): contents must update in place to id B.
    await page.evaluate(() => {
      // @ts-expect-error - exposed by exercise-video-modal.js
      window.openExerciseVideoModal('aaaaaaaaaaa', 'Second Exercise');
    });
    await expect(page.locator('#exerciseVideoIframe')).toHaveAttribute(
      'src',
      /embed\/aaaaaaaaaaa/,
    );
    await expect(page.locator('#exerciseVideoModalExerciseName')).toContainText(
      'Second Exercise',
    );
  });

  test('malformed id opens a YouTube search tab — no modal', async ({ page }) => {
    const opened = await page.evaluate(() => {
      let captured: string | null = null;
      window.open = (url) => {
        captured = String(url);
        return null;
      };
      // @ts-expect-error - exposed by exercise-video-modal.js
      window.openExerciseVideoModal('not-an-id', 'Fake Exercise');
      return captured;
    });
    await expect(page.locator('#exerciseVideoModal')).toBeHidden();
    expect(opened).toMatch(/^https:\/\/www\.youtube\.com\/results\?search_query=/);
    expect(opened).toContain('Fake');
  });
});

test.describe('§4 free-exercise-db thumbnails', () => {
  // The first successful plan response chooses the opening routine and reveals the table.
  async function loadMockExercises(page: Page, exercises: Record<string, unknown>[]) {
    await page.route(url => url.pathname === API_ENDPOINTS.GET_WORKOUT_PLAN, route => {
      if (route.request().method() !== 'GET') return route.fallback();
      return route.fulfill({ json: { ok: true, data: exercises } });
    });
    await loadPlan(page);
    await expect(page.locator('#workout')).toHaveAttribute('data-plan-state', 'populated');
    await expect(planRows(page)).toHaveCount(exercises.length);
  }

  test('mocked row with media_path renders a thumbnail img with safe src', async ({ page }) => {
    await loadMockExercises(page, [
      {
        id: 9001,
        routine: 'GYM - Full Body - Workout A',
        exercise: 'Band Good Morning',
        media_path: 'Band_Good_Morning/0.jpg',
        primary_muscle_group: 'Hamstrings',
        sets: 3,
        min_rep_range: 8,
        max_rep_range: 12,
        rir: 2,
        weight: 50,
      },
    ]);

    const row = planRow(page, 9001);
    await expect(row).toBeVisible();

    const thumb = row.locator('img.exercise-thumbnail');
    await expect(thumb).toBeVisible();

    const src = await thumb.getAttribute('src');
    expect(src).toBe('/static/vendor/free-exercise-db/exercises/Band_Good_Morning/0.jpg');
    expect(src).not.toContain('..');

    const alt = await thumb.getAttribute('alt');
    expect(alt).toBe('Band Good Morning reference');

    expect(await thumb.getAttribute('loading')).toBe('lazy');
    expect(await thumb.getAttribute('width')).toBe('32');
    expect(await thumb.getAttribute('height')).toBe('32');
  });

  test('mocked row with NULL media_path renders no img and no console errors', async ({ page }) => {
    await loadMockExercises(page, [
      {
        id: 9002,
        routine: 'GYM - Full Body - Workout A',
        exercise: 'Some Uncurated Exercise',
        media_path: null,
        primary_muscle_group: 'Quadriceps',
        sets: 3,
        min_rep_range: 5,
        max_rep_range: 8,
        rir: 1,
        weight: 80,
      },
    ]);

    const row = planRow(page, 9002);
    await expect(row).toBeVisible();
    await expect(row.locator('img.exercise-thumbnail')).toHaveCount(0);
  });

  test('mocked row with HTML-special exercise name renders escaped (no raw markup leaks)', async ({ page }) => {
    await loadMockExercises(page, [
      {
        id: 9003,
        routine: 'GYM - Full Body - Workout A',
        exercise: `Coach's <Test> Press`,
        media_path: 'Band_Good_Morning/0.jpg',
        primary_muscle_group: 'Chest',
        sets: 3,
        min_rep_range: 8,
        max_rep_range: 12,
        rir: 2,
        weight: 60,
      },
    ]);

    const row = planRow(page, 9003);
    // textContent strips markup; if escapeHtml is working, the literal angle brackets are present.
    await expect(row.locator('.exercise-name')).toHaveText(`Coach's <Test> Press`);
    // And no nested <Test> element was injected from the angle brackets.
    expect(await row.locator('.exercise-name Test').count()).toBe(0);

    const thumb = row.locator('img.exercise-thumbnail');
    const alt = await thumb.getAttribute('alt');
    expect(alt).toBe(`Coach's <Test> Press reference`);
  });

  test('escapeHtml + resolveExerciseMediaSrc behave per the §4.3/§4.4 contract', async ({ page }) => {
    await loadPlan(page);
    const result = await page.evaluate(async () => {
      const mod = await import('/static/js/modules/exercise-helpers.js');
      return {
        escapeMixed: mod.escapeHtml(`Coach's <Test> Press`),
        escapeAmp: mod.escapeHtml('A & B'),
        escapeNull: mod.escapeHtml(null),
        validJpg: mod.resolveExerciseMediaSrc('Band_Good_Morning/0.jpg'),
        validUpperExt: mod.resolveExerciseMediaSrc('Foo/0.PNG'),
        invalidEmpty: mod.resolveExerciseMediaSrc(''),
        invalidNull: mod.resolveExerciseMediaSrc(null),
        invalidAbs: mod.resolveExerciseMediaSrc('/abs/path/0.jpg'),
        invalidParent: mod.resolveExerciseMediaSrc('../etc/passwd'),
        invalidBackslash: mod.resolveExerciseMediaSrc('dir\\img.jpg'),
        invalidColon: mod.resolveExerciseMediaSrc('C:/temp/0.jpg'),
        invalidExt: mod.resolveExerciseMediaSrc('dir/img.exe'),
        invalidNoExt: mod.resolveExerciseMediaSrc('dir/img'),
        encodesSpace: mod.resolveExerciseMediaSrc('weird name/0.jpg'),
      };
    });

    expect(result.escapeMixed).toBe('Coach&#39;s &lt;Test&gt; Press');
    expect(result.escapeAmp).toBe('A &amp; B');
    expect(result.escapeNull).toBe('');
    expect(result.validJpg).toBe('/static/vendor/free-exercise-db/exercises/Band_Good_Morning/0.jpg');
    expect(result.validUpperExt).toBe('/static/vendor/free-exercise-db/exercises/Foo/0.PNG');
    expect(result.invalidEmpty).toBeNull();
    expect(result.invalidNull).toBeNull();
    expect(result.invalidAbs).toBeNull();
    expect(result.invalidParent).toBeNull();
    expect(result.invalidBackslash).toBeNull();
    expect(result.invalidColon).toBeNull();
    expect(result.invalidExt).toBeNull();
    expect(result.invalidNoExt).toBeNull();
    expect(result.encodesSpace).toBe('/static/vendor/free-exercise-db/exercises/weird%20name/0.jpg');
  });
});

/**
 * `workout-plan-desktop-contract.spec.ts` asserts the drag-handle *column*
 * exists, but that is server-rendered markup that renders with or without
 * SortableJS.
 *
 * `Sortable.create()` in `static/js/modules/workout-plan-table.js` is unguarded,
 * so a missing library throws — and the collector cannot see that either (see
 * `fixtures.ts`). The throw aborts `populateWorkoutPlanTable()` before
 * `initializeSupersetActions()`, so it takes the superset action bar down too.
 */
test.describe('Workout Plan drag-and-drop library', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });


  test('SortableJS loads locally and is usable by the plan table', async ({ page }) => {
    const sortable = await page.evaluate(() => {
      const scoped = (window as unknown as Record<string, unknown>).Sortable as
        | Record<string, unknown>
        | undefined;
      return {
        type: typeof scoped,
        create: typeof scoped?.create,
        // Proves the payload is the real library rather than any object that
        // happens to answer to the name.
        version: typeof scoped?.version === 'string' ? scoped.version : null,
      };
    });

    expect(sortable.type).toBe('function');
    expect(sortable.create).toBe('function');
    expect(sortable.version).toBe('1.14.0');
  });
});

// Hold one browser request until the test delivers the real Flask response.
async function holdNextRoute(page: Page, pattern: string) {
  let capture!: (route: Route) => void;
  const next = new Promise<Route>(resolve => { capture = resolve; });
  await page.route(pattern, capture, { times: 1 });
  return { next };
}

const PLAN_PATH = '**' + API_ENDPOINTS.GET_WORKOUT_PLAN;
type PlanReads = { fetchWorkoutPlan(): Promise<void>; pendingPlanRead?: Promise<void> };

function startPlanRead(page: Page) {
  return page.evaluate(() => {
    const plan = window as unknown as PlanReads;
    plan.pendingPlanRead = plan.fetchWorkoutPlan();
  });
}

function finishPlanRead(page: Page) {
  return page.evaluate(() => (window as unknown as PlanReads).pendingPlanRead);
}

function cachedPlanIds(page: Page): Promise<number[]> {
  return page.evaluate(async () => (await import('/static/js/modules/workout-plan-state.js'))
    .workoutPlanState.allExercisesCache.map((row: { id: number }) => row.id));
}

test.describe('Plan redesign acceptance', () => {
  test('opens on the first routine, exposes All by pointer and keyboard, and never remembers the choice', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_B, DEADLIFT);
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    await loadPlan(page);
    await waitForWorkoutPlanReady(page);
    const first = routineTab(page, ROUTINE_A);
    const all = allTab(page);
    const storage = () => page.evaluate(() => ({
      local: Object.fromEntries(Object.entries(localStorage).sort()),
      session: Object.fromEntries(Object.entries(sessionStorage).sort()),
      cookies: document.cookie.split('; ').sort(),
    }));
    const before = await storage();
    await expect(first, 'a populated page opens on the first routine in display order').toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT]);

    await all.click();
    await expect(all).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT, DEADLIFT]);
    expect(await storage()).toEqual(before);
    await loadPlan(page, true);
    await waitForWorkoutPlanReady(page);
    await expect(first).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT]);
    expect(await storage()).toEqual(before);

    await all.focus();
    await page.keyboard.press('Enter');
    await expect(all).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT, DEADLIFT]);
    expect(await storage()).toEqual(before);

    const planPath = '**' + API_ENDPOINTS.GET_WORKOUT_PLAN;
    const refresh = await holdNextRoute(page, planPath);
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
    const route = await refresh.next;
    expect(route.request().method()).toBe('GET');
    const selectedAll = all.and(page.locator('[aria-selected="true"]'));
    expect(await selectedAll.isVisible(), 'restoring the page must not paint the previous All selection').toBe(false);
    const otherRoutineRow = planRows(page).filter({ hasText: DEADLIFT });
    expect(await otherRoutineRow.isVisible(), 'the previous All view must not expose another routine’s actions').toBe(false);
    await expect(page.getByRole('region', { name: 'Empty plan' })).toBeHidden();

    const refreshed = page.waitForResponse(planPath);
    await route.continue();
    const response = await refreshed;
    expect(response.status()).toBe(200);
    expect((await response.json()).ok).toBe(true);
    await expect(first).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT]);
    expect(await storage()).toEqual(before);
  });

  test('the newest plan read wins when an older reply arrives last (#910)', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    await loadPlan(page);
    await waitForWorkoutPlanReady(page);
    expect(await cachedPlanIds(page), 'the imported state module is the instance the page filled')
      .toEqual((await planData(page.request)).map(row => row.id));

    const held = await holdNextRoute(page, PLAN_PATH);
    await startPlanRead(page);
    const route = await held.next;
    const stale = await route.fetch();
    expect((await stale.json()).data.map((row: PlanRow) => row.exercise)).toEqual([SQUAT]);
    await addPlanRow(page.request, ROUTINE_A, DEADLIFT);
    await page.evaluate(() => (window as unknown as PlanReads).fetchWorkoutPlan());
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT, DEADLIFT]);

    await route.fulfill({ response: stale });
    await finishPlanRead(page);
    await expect.soft(planRows(page).locator('.exercise-name'), 'rendered rows').toHaveText([SQUAT, DEADLIFT]);
    expect(await cachedPlanIds(page), 'cached rows').toEqual((await planData(page.request)).map(row => row.id));
  });

  test('a read started during a back-forward restore opens on its own first routine (#910)', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_B, DEADLIFT);
    await loadPlan(page);
    await waitForWorkoutPlanReady(page);
    await expect(routineTab(page, ROUTINE_B)).toHaveAttribute('aria-selected', 'true');
    // Playwright stops page interception when the last page route expires, which would release the newer held read.
    await page.route(PLAN_PATH, route => route.fallback());

    const restore = await holdNextRoute(page, PLAN_PATH);
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
    const restoreRoute = await restore.next;
    const stale = await restoreRoute.fetch();
    expect((await stale.json()).data.map((row: PlanRow) => row.routine)).toEqual([ROUTINE_B]);
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    const newer = await holdNextRoute(page, PLAN_PATH);
    await startPlanRead(page);
    const newerRoute = await newer.next;

    const restored = page.waitForEvent('console', message => /API Success: \{url: \/get_workout_plan,/.test(message.text()));
    await restoreRoute.fulfill({ response: stale });
    await restored;
    // A later task: the restore read's remaining microtasks, and the pageshow handler's, have drained.
    await page.evaluate(() => undefined);
    await newerRoute.continue();
    await finishPlanRead(page);
    await expect(routineTab(page, ROUTINE_A)).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT]);
  });

  test.describe('restore refresh failure', () => {
    test.use({
      consoleAllowlist: { expected: [
        {
          match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
          reason: 'Chromium reports each deliberately failed restore refresh attempt',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error: \{url: \/get_workout_plan, method: GET, status: 500, error: Object\}$/,
          reason: 'fetch-wrapper.js reports each injected 500 before retrying the GET',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error \(final\): \{url: \/get_workout_plan, method: GET, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the final failure once its GET retries are spent',
        },
        {
          match: /^Error loading workout plan: \{code: INTERNAL_ERROR, message: Injected failure, requestId: req_[0-9a-z_]+\}$/,
          reason: 'workout-plan.js logs the failed restore refresh',
        },
      ] },
    });

    test('a failed back-forward restore refresh of an empty plan shows the empty state', async ({ page }) => {
      await page.goto(ROUTES.WORKOUT_PLAN);
      await waitForWorkoutPlanReady(page);
      const workout = page.locator('#workout');
      await expect(workout).toHaveAttribute('data-plan-state', 'empty');
      await page.route(PLAN_PATH, route => route.fulfill({
        status: 500,
        json: { ok: false, status: 'error', message: 'Injected failure', error: { code: 'INTERNAL_ERROR', message: 'Injected failure' } },
      }));

      const restoring = await page.evaluate(() => {
        window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
        return document.getElementById('workout')?.dataset.planState;
      });
      expect(restoring).toBe('loading');
      await expect(workout).toHaveAttribute('data-plan-state', 'empty');
      await expect(page.getByRole('region', { name: 'Empty plan' })).toBeVisible();
    });
  });

  test('a delayed Sets save updates the mounted row after clicking All', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    await addPlanRow(page.request, ROUTINE_B, DEADLIFT);
    const [squat] = await planData(page.request);
    await loadPlan(page);
    await setDetails(page, squat.id, true);
    const row = planRow(page, squat.id);
    const field = row.locator('[data-field="sets"]');
    await field.getByRole('button').click();
    await field.getByRole('spinbutton').fill('5');
    const held = await holdNextRoute(page, '**/update_exercise');
    const all = allTab(page);
    await all.click();
    const route = await held.next;
    expect(route.request().method()).toBe('POST');
    expect(route.request().postDataJSON()).toEqual({ id: squat.id, updates: { sets: '5' } });
    await expect(all).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT, DEADLIFT]);
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    expect((await response.json()).ok).toBe(true);
    await route.fulfill({ response });
    await expect(row.locator('.plan-prescription')).toHaveText('5 sets × 6–10 · 50 kg · RIR 2 · RPE 8');
    await expect(field).toHaveText('5');
    await expect(all).toHaveAttribute('aria-selected', 'true');
  });

  for (const older of ['combined filters', 'routine catalog', 'all catalog'] as const) {
    test(`keeps the latest filter results after a delayed ${older} response`, async ({ page }) => {
      await loadPlan(page);
      await waitForPageReady(page);
      await filterToggle(page).click();
      const chest = page.locator('#filters-form select[data-filter-key="Primary Muscle Group"]');
      const equipment = page.locator('#filters-form select[data-filter-key="Equipment"]');
      const muscleChip = page.getByRole('button', { name: 'Remove filter: Primary Muscle Group: Chest', exact: true });
      const filterPath = '**/filter_exercises';
      if (older !== 'routine catalog') {
        const initial = page.waitForResponse(filterPath);
        await chest.selectOption({ label: 'Chest' }, { force: true });
        expect((await initial).status()).toBe(200);
      } else {
        // #888 TS-S3: the day's catalog request now shares GET /get_all_exercises with the
        // empty-routine refetches that choosing environment and program send. Wait those out,
        // so the request held below is the day's and not a leftover of an earlier step.
        await catalogOf(page, () => page.locator('#routine-env').selectOption('GYM'));
        await catalogOf(page, () => page.locator('#routine-program').selectOption('Full Body'));
      }
      const path = older === 'combined filters' ? filterPath : '**/get_all_exercises';
      const held = await holdNextRoute(page, path);
      if (older === 'combined filters') await equipment.selectOption({ label: 'Barbell' }, { force: true });
      else if (older === 'routine catalog') await page.locator('#routine-day').selectOption('Workout A');
      else await muscleChip.click();
      const route = await held.next;
      if (older === 'routine catalog') {
        // The held request is the one the day choice sent: the routine is already set, and the URL names none.
        await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
        expect(new URL(route.request().url()).search, 'the routine catalog request has no query string').toBe('');
      }
      const stale = await route.fetch();
      expect(stale.status()).toBe(200);
      const latest = page.waitForResponse(filterPath);
      if (older === 'combined filters') await muscleChip.click();
      else await equipment.selectOption({ label: 'Barbell' }, { force: true });
      const response = await latest;
      expect(response.request().method()).toBe('POST');
      expect(response.request().postDataJSON()).toEqual({ Equipment: 'Barbell' });
      expect(response.status()).toBe(200);
      const { ok, data: names } = await response.json();
      expect(ok).toBe(true);
      expect(names).toContain(SQUAT);
      expect((await stale.json()).data).not.toEqual(names);
      const badge = page.locator('#exercise-match-count');
      await expect(badge).toHaveText(`${names.length} matching`);
      const delivered = page.waitForResponse(path);
      await route.fulfill({ response: stale });
      expect(await (await delivered).finished()).toBeNull();
      // Drain the older response's browser-side consumers before inspecting stable state.
      await page.waitForLoadState('networkidle');
      await expect(page.locator('#filter-chips button')).toHaveCount(1);
      await expect(page.getByRole('button', { name: 'Remove filter: Equipment: Barbell', exact: true })).toBeVisible();
      await expect(page.locator('#exercise option:not([value=""])')).toHaveText(names);
      await expect(badge).toHaveText(`${names.length} matching`);
      await expect(page.locator('#toast-body .toast-message')).toHaveText(`Found ${names.length} exercises matching Equipment`);
    });
  }

  for (const width of [390, 1440]) {
    test(`shows only Add Exercise as filled primary and puts volume above the tabs at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      for (const populated of [false, true]) {
        if (populated) await addPlanRow(page.request, ROUTINE_A, SQUAT);
        const volume = page.waitForResponse(response => new URL(response.url()).pathname === '/api/volume_progress');
        await loadPlan(page);
        expect((await volume).ok()).toBe(true);
        await expect(planRows(page)).toHaveCount(populated ? 1 : 0);
        expect(await filledPlanActions(page), populated ? 'populated plan' : 'empty plan').toEqual(singleAddAction);
        await expect(planHeader(page)).toBeVisible();
        await expect(planPanel(page).locator('#vpActiveSummary')).toBeVisible();
        await expect(planPanel(page).locator('#vpToggle')).toBeVisible();
        const top = await page.locator('#workout').evaluate(workout => {
          const y = (selector: string) => workout.querySelector(selector)!.getBoundingClientRect().top;
          return { volume: y('#vpActiveSummary'), targets: y('#vpToggle'), tabs: y('#routine-tabs') };
        });
        expect(Math.max(top.volume, top.targets)).toBeLessThan(top.tabs);
      }
      await planPanel(page).locator('#vpToggle').click();
      const drawer = page.locator('#vpDrawer');
      await expect(drawer).toHaveAttribute('aria-hidden', 'false');
      await expect(drawer.getByRole('heading', { name: 'Volume targets' })).toBeVisible();
      await loadPlan(page, true);
      await expect(drawer).toHaveAttribute('aria-hidden', 'false');
      await drawer.locator('.vp-close').click();
      await expect(drawer).toHaveAttribute('aria-hidden', 'true');
    });

    test(`collapses filters and renders all 12 dropdown triggers when opened at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await loadPlan(page);
      const toggle = filterToggle(page);
      const dropdowns = page.locator('#filters-form .wpdd-button');
      await expect(toggle, 'filters open only on demand').toHaveAttribute('aria-expanded', 'false');
      await expect(dropdowns).toHaveCount(12);
      expect(await dropdowns.evaluateAll(nodes => nodes.every(node => !node.getClientRects().length))).toBe(true);
      await toggle.click();
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
      const widths = await dropdowns.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().width));
      expect(widths).toHaveLength(12);
      for (const triggerWidth of widths) expect(triggerWidth).toBeGreaterThan(0);
    });
  }

  test('names active filter chips and removing one sends one filter request', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loadPlan(page);
    const toggle = filterToggle(page);
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await toggle.click();
    const select = (key: string) => page.locator('#filters-form select[data-filter-key="' + key + '"]');
    const muscle = select('Primary Muscle Group');
    const equipment = select('Equipment');
    const isFilter = (url: string) => new URL(url).pathname === '/filter_exercises';
    for (const [locator, label] of [[muscle, 'Chest'], [equipment, 'Barbell']] as const) {
      const response = page.waitForResponse(result => isFilter(result.url()) && result.request().method() === 'POST');
      await locator.selectOption({ label }, { force: true });
      expect((await response).ok()).toBe(true);
    }
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    const muscleChip = page.getByRole('button', { name: 'Remove filter: Primary Muscle Group: Chest', exact: true });
    const equipmentChip = page.getByRole('button', { name: 'Remove filter: Equipment: Barbell', exact: true });
    await expect(muscleChip).toBeVisible();
    await expect(equipmentChip).toBeVisible();
    const calls: object[] = [];
    const catalogCalls: string[] = [];
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (isFilter(request.url()) && request.method() === 'POST') calls.push(request.postDataJSON());
      // #888: the unfiltered catalog the dropdown would fall back to is GET /get_all_exercises.
      if (isCatalogRequest(request)) catalogCalls.push(path);
    });
    const filtered = page.waitForResponse(response => isFilter(response.url()) && response.request().method() === 'POST');
    await muscleChip.click();
    expect((await filtered).ok()).toBe(true);
    await expect(muscle).toHaveValue('');
    await expect(equipment).not.toHaveValue('');
    await expect(muscleChip).toBeHidden();
    await expect(equipmentChip).toBeVisible();
    expect(calls, 'removing one chip posts exactly the remaining filter').toEqual([{ Equipment: 'Barbell' }]);

    const cascadeChoices = [
      ['#routine-env', 'GYM'],
      ['#routine-program', 'Full Body'],
      ['#routine-day', 'Workout A'],
    ] as const;
    for (const [selector, value] of cascadeChoices) {
      const before = calls.length;
      const filtered = page.waitForResponse(response => isFilter(response.url()) && response.request().method() === 'POST');
      await page.locator(selector).selectOption(value);
      expect((await filtered).ok()).toBe(true);
      expect(calls.slice(before), `${selector} reapplies the Equipment filter once`).toEqual([{ Equipment: 'Barbell' }]);
    }
    await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
    const exercise = page.locator('#exercise');
    await exercise.selectOption({ index: 1 }, { force: true });
    await expect(exercise).not.toHaveValue('');
    expect(calls, 'chip removal and the three cascade changes each post once').toHaveLength(1 + cascadeChoices.length);
    expect(catalogCalls, 'active filters bypass the unfiltered routine catalog').toEqual([]);

    await page.locator('#clear-filters-btn').click();
    await expectToast(page, 'Filters cleared successfully');
    await expect(equipmentChip).toBeHidden();
    const values = await page.locator('#filters-form select, #routine, #routine-env, #routine-program, #routine-day, #exercise')
      .evaluateAll(nodes => nodes.map(node => (node as HTMLInputElement).value));
    expect(values).toEqual(Array(17).fill(''));
  });

  test.describe('phone Details', () => {
    test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });

    test('reveals the approved Simple and Advanced fields by touch and keyboard and closes after reload', async ({ page }) => {
      await addPlanRow(page.request, ROUTINE_A, SQUAT);
      const [record] = await planData(page.request);
      await loadPlan(page);
      const row = planRow(page, record.id);
      await expect(row).toBeVisible();
      const disclosure = details(page, record.id);
      await expect(disclosure, 'a closed card shows a Details disclosure').toHaveAttribute('aria-expanded', 'false');
      const common = row.locator('[data-field], .execution-style-cell, .superset-checkbox, [data-label="Primary Muscle"], [data-label="Actions"]');
      const extra = row.locator(
        '[data-label="Tertiary Muscle"], [data-label="Utility"], [data-label="Movement Pattern"], ' +
        '[data-label="Movement Subpattern"], [data-label="Stabilizers"], [data-label="Synergists"]',
      );
      await expect(common).toHaveCount(10);
      await expect(extra).toHaveCount(6);
      for (const cell of await common.all()) await expect(cell).toBeHidden();
      await disclosure.tap();
      await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
      for (const cell of await common.all()) await expect(cell).toBeVisible();
      for (const cell of await extra.all()) await expect(cell).toBeHidden();
      await disclosure.tap();
      await setPlanView(page, 'advanced');
      await disclosure.focus();
      await page.keyboard.press('Space');
      await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
      for (const cell of await extra.all()) await expect(cell).toBeVisible();
      await loadPlan(page, true);
      await expect(disclosure).toHaveAttribute('aria-expanded', 'false');
      for (const cell of await common.all()) await expect(cell).toBeHidden();
    });
  });

  test('dark card Swap uses shared ghost colors and hovered numbers stay unobscured', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.addInitScript(() => localStorage.setItem('darkMode', 'true'));
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    const [record] = await planData(page.request);
    await loadPlan(page);
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    const swap = planRow(page, record.id).getByRole('button', { name: 'Swap exercise' });
    const reference = details(page, record.id);
    const colors = (control: Locator) => control.evaluate(async node => {
      await Promise.all(node.getAnimations().map(animation => animation.finished));
      const style = getComputedStyle(node);
      return [style.color, style.backgroundColor, style.borderTopColor];
    });
    expect.soft(await colors(swap), 'idle ghost').toEqual(await colors(reference));
    await reference.hover();
    const hovered = await colors(reference);
    await swap.hover();
    expect.soft(await colors(swap), 'hovered ghost').toEqual(hovered);

    await setDetails(page, record.id, true);
    const cell = planRow(page, record.id).locator('[data-field="sets"]');
    await cell.getByRole('button').hover();
    expect(await cell.evaluate(node => {
      const pseudo = getComputedStyle(node, '::after');
      return pseudo.display !== 'none' && pseudo.visibility !== 'hidden' && pseudo.content.includes('✎');
    }), 'the legacy pencil must not cover the Sets value').toBe(false);
  });

  for (const width of [320, 360, 390]) {
    test(`fits widest realistic values and card actions at ${width} px and scale 8`, async ({ page, baseURL }) => {
      await page.setViewportSize({ width, height: 844 });
      const { squat, deadlift } = await addTheWidePhoneValues(page.request);
      expect(baseURL, 'the isolated Playwright server has a base URL').toBeDefined();
      await page.context().addCookies([{ name: 'ui-scale-level', value: '8', url: baseURL! }]);
      await page.addInitScript(() => localStorage.setItem('ui-scale-level', '8'));
      await loadPlan(page);
      await expect(page.locator('html')).toHaveAttribute('data-scale', '8');
      expect(await page.locator('html').evaluate(el => Number(getComputedStyle(el).zoom))).toBe(1.2);
      await page.evaluate(() => document.fonts.ready);
      await expect(planRow(page, squat.id), 'the phone renders a Plan card').toHaveClass(/\bui-record-card\b/);
      expect(await phonePlanProblems(page), 'closed cards').toEqual([]);
      await setDetails(page, squat.id, true);
      for (const [field, value] of Object.entries({ sets: 10, min_rep_range: 30, max_rep_range: 30, weight: 102.5, rir: 10, rpe: 9.5 })) {
        await expect(planRow(page, squat.id).locator('[data-field="' + field + '"]')).toHaveText(String(value));
      }
      expect(await phonePlanProblems(page), 'Squat Details').toEqual([]);
      await setSupersetChoice(planRow(page, squat.id), true);
      await expect(page.locator('#superset-actions')).toBeVisible();
      expect(await phonePlanProblems(page), 'selection bar and Squat Details').toEqual([]);
      await setSupersetChoice(planRow(page, squat.id), false);
      await setDetails(page, squat.id, false);
      await setDetails(page, deadlift.id, true);
      await expect(planRow(page, deadlift.id).locator('[data-field="weight"]')).toHaveText('999.5');
      expect(await phonePlanProblems(page), '999.5 kg Deadlift Details').toEqual([]);
    });
  }

  test('card Details closes on link and execution-style rerenders but stays open on swap and inline edit', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    for (const exercise of [BENCH, ROW, SQUAT]) await addPlanRow(page.request, ROUTINE_A, exercise);
    const rows = await planData(page.request);
    const bench = rows.find(row => row.exercise === BENCH)!;
    const row = rows.find(record => record.exercise === ROW)!;
    const squat = rows.find(record => record.exercise === SQUAT)!;
    await loadPlan(page);
    await setDetails(page, bench.id, true);
    await setDetails(page, row.id, true);
    await setSupersetChoice(planRow(page, bench.id), true);
    await setSupersetChoice(planRow(page, row.id), true);
    const link = page.waitForResponse(response => new URL(response.url()).pathname === '/api/superset/link');
    await page.locator('#link-superset-btn').click();
    expect((await link).ok()).toBe(true);
    await expect(details(page, bench.id)).toHaveAttribute('aria-expanded', 'false');
    await expect(details(page, row.id)).toHaveAttribute('aria-expanded', 'false');

    await setDetails(page, squat.id, true);
    await planRow(page, squat.id).locator('.execution-style-cell .badge').click();
    const picker = page.locator('.execution-style-picker');
    await picker.getByText('AMRAP', { exact: true }).click();
    const style = page.waitForResponse(response => new URL(response.url()).pathname === '/api/execution_style' &&
      response.request().method() === 'POST');
    await picker.getByRole('button', { name: 'Apply' }).click();
    const saved = await style;
    expect(saved.ok()).toBe(true);
    expect(saved.request().postDataJSON()).toMatchObject({ exercise_id: squat.id, execution_style: 'amrap' });
    await expect(details(page, squat.id)).toHaveAttribute('aria-expanded', 'false');

    await setDetails(page, squat.id, true);
    const swap = page.waitForResponse(response => new URL(response.url()).pathname === '/replace_exercise');
    await planRow(page, squat.id).getByRole('button', { name: 'Swap exercise' }).click();
    const swapped = await swap;
    expect(swapped.ok()).toBe(true);
    expect(swapped.request().postDataJSON()).toEqual({ id: squat.id, strategy: 'ai' });
    await expect.poll(async () => (await planData(page.request)).find(record => record.id === squat.id)?.exercise)
      .not.toBe(SQUAT);
    await expect(details(page, squat.id)).toHaveAttribute('aria-expanded', 'true');

    const field = planRow(page, squat.id).locator('[data-field="sets"]');
    await field.getByRole('button').click();
    const editor = field.getByRole('spinbutton');
    await editor.fill('4');
    const update = page.waitForResponse(response => new URL(response.url()).pathname === '/update_exercise');
    await editor.press('Enter');
    expect((await update).ok()).toBe(true);
    await expect(field).toHaveText('4');
    await expect(details(page, squat.id)).toHaveAttribute('aria-expanded', 'true');

    const removed = page.waitForResponse(response => new URL(response.url()).pathname === '/remove_exercise');
    await planRow(page, squat.id).getByRole('button', { name: 'Remove' }).click();
    const deletion = await removed;
    expect(deletion.ok()).toBe(true);
    expect(deletion.request().postDataJSON()).toEqual({ id: squat.id });
    await expectToast(page, /Exercise removed successfully/);
    await expect(planRow(page, squat.id)).toHaveCount(0);
  });
});

test.describe('Plan redesign characterization', () => {
  test('returns to All when the selected routine loses its last exercise', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    await addPlanRow(page.request, ROUTINE_B, DEADLIFT);
    await loadPlan(page);
    await routineTab(page, ROUTINE_A).click();
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT]);
    const deleted = page.waitForResponse(response => new URL(response.url()).pathname === '/remove_exercise');
    await planRows(page).getByRole('button', { name: 'Remove' }).click();
    expect((await deleted).ok()).toBe(true);
    await expect(routineTab(page, ROUTINE_A)).toHaveCount(0);
    await expect(allTab(page)).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([DEADLIFT]);
  });

  test('returns to All with the Routine Review still open when the selected routine loses its last exercise', async ({ page }) => {
    // #871 criterion 14: the characterization above, with the review open.
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    await addPlanRow(page.request, ROUTINE_B, DEADLIFT);
    await loadPlan(page);
    await routineTab(page, ROUTINE_A).click();
    await openReview(page);
    const region = reviewRegion(page);
    await expect(region.getByRole('button', { name: `${SQUAT} · 3 sets`, exact: true })).toBeVisible();
    const deleted = page.waitForResponse(response => new URL(response.url()).pathname === '/remove_exercise');
    await planRows(page).getByRole('button', { name: 'Remove' }).click();
    expect((await deleted).ok()).toBe(true);
    await expect(routineTab(page, ROUTINE_A)).toHaveCount(0);
    await expect(allTab(page)).toHaveAttribute('aria-selected', 'true');
    await expect(planRows(page).locator('.exercise-name')).toHaveText([DEADLIFT]);

    await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'true');
    await expect(region).toBeVisible();
    await expect(region).toContainText(ALL_ROUTINES);
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(region).toContainText(phrase('3 prescribed sets'));
    await expect(region.getByRole('button', { name: `${DEADLIFT} · 3 sets`, exact: true })).toBeVisible();
    await expect(region.getByRole('button', { name: `${SQUAT} · 3 sets`, exact: true })).toHaveCount(0);
  });
});

test.describe('Plan redesign acceptance', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
  });

  test('phone Add exercise preserves cascade, validation, estimate request, hidden-routine toast and control values', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page);
    await expect(addPanel(page), 'phone Add exercise is in the dedicated panel').toBeVisible();
    const routine = page.locator('#routine');
    const add = page.locator('#add_exercise_btn');
    const exercise = page.locator('#exercise');
    const addRequests: string[] = [];
    page.on('request', request => {
      if (request.method() === 'POST' && new URL(request.url()).pathname === '/add_exercise') {
        addRequests.push(request.url());
      }
    });
    await expect(routine).toHaveValue('');
    await expect(exercise).toHaveValue(/\S/);
    await add.click();
    await expectToast(page, /^Please select: Routine$/);

    await page.locator('#clear-filters-btn').click();
    await expect(exercise).toHaveValue('');
    await expectToast(page, 'Filters cleared successfully');
    await add.click();
    await expectToast(page, /^Please select: Routine and Exercise$/);
    expect(addRequests, 'neither invalid submission posts an exercise').toHaveLength(0);

    const routineResult = await chooseRoutineDay(page, 'Workout B');
    expect(routineResult.ok()).toBe(true);
    // The day's catalog request is the nameless one, and its URL carries the routine in no form.
    const catalogUrl = new URL(routineResult.url());
    expect(catalogUrl.pathname + catalogUrl.search).toBe('/get_all_exercises');
    for (const form of [ROUTINE_B, encodeURIComponent(ROUTINE_B), encodeURI(ROUTINE_B), ROUTINE_B.replace(/ /g, '+')]) {
      expect(routineResult.url(), 'the catalog URL carries no form of the routine').not.toContain(form);
    }
    await expect(routine).toHaveValue(ROUTINE_B);
    const estimates = page.waitForResponse(response => new URL(response.url()).pathname === '/api/user_profile/estimate');
    await page.locator('#exercise').selectOption(SQUAT, { force: true });
    expect((await estimates).ok()).toBe(true);
    await waitForWorkoutPlanReady(page);

    const values = { weight: '102.5', sets: '4', rir: '2', rpe: '8', min_rep: '8', max_rep_range: '12' };
    for (const [id, value] of Object.entries(values)) await page.locator('#' + id).fill(value);
    const added = page.waitForResponse(response => new URL(response.url()).pathname === '/add_exercise');
    await add.click();
    const response = await added;
    expect(response.ok()).toBe(true);
    expect(response.request().postDataJSON()).toEqual({
      exercise: SQUAT, routine: ROUTINE_B, sets: '4', min_rep_range: '8', max_rep_range: '12',
      rir: 2, rpe: 8, weight: 102.5,
    });
    await expectToast(page, 'Exercise added to ' + ROUTINE_B + ". Open that routine's tab to see it.");
    await expect(planRows(page).locator('.exercise-name')).toHaveText([BENCH]);
    await routineTab(page, ROUTINE_B).click();
    await expect(planRows(page).locator('.exercise-name')).toHaveText([SQUAT]);

    await loadPlan(page, true);
    await waitForWorkoutPlanReady(page);
    await expect(routine).toHaveValue('');
    for (const [id, value] of Object.entries(values)) await expect(page.locator('#' + id)).toHaveValue(value);
    await page.goto(ROUTES.VOLUME_SPLITTER);
    await page.goBack();
    await expect(routine).toHaveValue('');
    await expect(page.locator('#routine-env')).toHaveValue('');
  });

  test('phone exports the current mode to Excel, follows Backup Center and exports to Workout Log', async ({ page }) => {
    await planPost(page.request, '/clear_workout_log');
    try {
      await addPlanRow(page.request, ROUTINE_A, SQUAT);
      await loadPlan(page);
      const more = moreButton(page);
      await expect(more, 'phone export actions are in the header and More menu').toBeVisible();
      await setPlanView(page, 'advanced');
      await more.click();
      // Hold the workbook request so the busy indicator is observable.
      const isExcelExport = (url: URL) => url.pathname === '/export_to_excel';
      let releaseExport: () => void = () => {};
      const held = new Promise<void>(resolve => { releaseExport = resolve; });
      await page.route(isExcelExport, async route => {
        await held;
        await route.continue();
      });
      const busy = page.locator('#global-loading-indicator');
      const excel = page.waitForResponse(response => isExcelExport(new URL(response.url())));
      const downloaded = page.waitForEvent('download');
      try {
        await page.getByRole('menuitem', { name: /Export All Tables/ }).click();
        await expect(busy).toBeVisible();
      } finally {
        releaseExport();
      }
      const [exported, workbook] = await Promise.all([excel, downloaded]);
      expect(exported.ok()).toBe(true);
      expect(exported.request().method()).toBe('GET');
      expect(new URL(exported.url()).searchParams.get('view_mode')).toBe('advanced');
      expect(workbook.suggestedFilename()).toMatch(/\.xlsx$/);
      await expectToast(page, 'Successfully exported to Excel');
      await expect(busy).toBeHidden();

      await expect(more).toHaveAttribute('aria-expanded', 'false');
      await more.click();
      await page.getByRole('menuitem', { name: /Backup Center/ }).click();
      await expect(page).toHaveURL(/\/backup\?intent=browse$/);

      await loadPlan(page);
      const log = page.waitForResponse(response => new URL(response.url()).pathname === '/export_to_workout_log');
      await planHeader(page).getByRole('button', { name: 'Export to workout log' }).click();
      const response = await log;
      expect(response.ok()).toBe(true);
      expect(response.request().postDataJSON()).toEqual({});
      await expectToast(page, 'Successfully exported to workout log');
      await expect(page).toHaveURL(/\/workout_log$/);
      await expect(page.locator('#workout-log-table tbody .exercise-name')).toHaveText([SQUAT]);
    } finally {
      await planPost(page.request, '/clear_workout_log');
    }
  });

  test('phone starter generation keeps its payload and Clear Plan resets the six controls', async ({ page }) => {
    await loadPlan(page);
    const more = moreButton(page);
    await expect(more, 'the phone header exposes Starter and Clear Plan from More').toBeVisible();
    await more.click();
    await page.getByRole('menuitem', { name: 'Generate Starter Plan' }).click();
    const generate = page.locator('#generatePlanModal');
    await expect(generate).toBeVisible();
    await generate.locator('#gen-training-days').selectOption('3');
    await generate.locator('#gen-goal').selectOption('hypertrophy');
    const starter = page.waitForResponse(response => new URL(response.url()).pathname === '/generate_starter_plan');
    await generate.locator('#generatePlanSubmit').click();
    const generated = await starter;
    expect(generated.ok()).toBe(true);
    expect(generated.request().postDataJSON()).toMatchObject({
      training_days: 3, goal: 'hypertrophy', overwrite: true,
      movement_restrictions: null, priority_muscles: null, persist: true,
    });
    const result = await generated.json();
    expect(result.data.total_exercises).toBeGreaterThan(0);
    await expectToast(page, /Plan generated successfully/);
    await expect(planRows(page).first()).toBeVisible();

    const defaults = { weight: '25', sets: '3', rir: '3', rpe: '7', min_rep: '6', max_rep_range: '8' };
    for (const [id, value] of Object.entries(defaults)) await page.locator('#' + id).fill(String(Number(value) + 1));
    await more.click();
    await page.getByRole('menuitem', { name: 'Clear Plan' }).click();
    const clear = page.getByRole('dialog', { name: 'Clear Workout Plan' });
    await expect(clear).toBeVisible();
    const warning = 'This deletes all exercises in this plan and any workout log entries imported from it. You cannot undo this.';
    await expect(clear.getByText(warning, { exact: true })).toBeVisible();
    await expect(clear).toHaveAccessibleDescription(warning);
    const cleared = page.waitForResponse(response => new URL(response.url()).pathname === '/clear_workout_plan');
    await clear.locator('#confirmClearPlanBtn').click();
    const response = await cleared;
    expect(response.ok()).toBe(true);
    expect(response.request().postData()).toBeNull();
    await expectToast(page, /Workout plan cleared successfully/);
    await expect(planRows(page)).toHaveCount(0);
    for (const [id, value] of Object.entries(defaults)) await expect(page.locator('#' + id)).toHaveValue(value);
    expect(await page.evaluate(() => sessionStorage.getItem('hypertrophy_workout_controls_v1'))).toBeNull();
  });

  test('phone card keeps thumbnail preview and plays and dismisses the curated reference video', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    const [record] = await planData(page.request);
    const mediaPath = 'Barbell_Bench_Press_-_Medium_Grip/0.jpg';
    await page.route('**/get_workout_plan', async route => {
      const response = await route.fetch();
      const body = await response.json();
      body.data = body.data.map((row: { id: number }) =>
        row.id === record.id ? { ...row, media_path: mediaPath, youtube_video_id: 'dQw4w9WgXcQ' } : row);
      await route.fulfill({ response, json: body });
    });
    await page.route('https://www.youtube.com/embed/**', route => route.fulfill({ body: '<!doctype html><title>Video fixture</title>' }));
    await loadPlan(page);
    const card = planRow(page, record.id);
    await expect(card, 'the video is reachable from a closed phone card').toHaveClass(/\bui-record-card\b/);
    await expect(details(page, record.id)).toHaveAttribute('aria-expanded', 'false');
    const thumbnail = card.locator('img.exercise-thumbnail');
    await expect(thumbnail).toHaveAttribute('src', '/static/vendor/free-exercise-db/exercises/' + mediaPath);
    await thumbnail.hover();
    await expect(page.locator('#exercise-image-preview')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.locator('#exercise-image-preview')).toBeHidden();

    const modal = page.locator('#exerciseVideoModal');
    await modal.evaluate(element => {
      element.addEventListener('shown.bs.modal', () => element.setAttribute('data-test-opened', ''), { once: true });
    });
    await card.locator('[data-action="play-video"]').click();
    await expect(modal).toHaveAttribute('data-test-opened', '');
    await expect(page.locator('#exerciseVideoIframe')).toHaveAttribute('src', /^https:\/\/www\.youtube\.com\/embed\/dQw4w9WgXcQ/);
    await expect(modal.getByRole('button', { name: 'Close reference video', exact: true })).toBeVisible();
    await modal.getByRole('button', { name: 'Close', exact: true }).click();
    await expect(modal).toBeHidden();
    await expect(page.locator('#exerciseVideoIframe')).toHaveAttribute('src', /^(|about:blank)$/);
  });

  test.describe('swap errors', () => {
    test.use({
      consoleAllowlist: { expected: [
        {
          match: 'Failed to load resource: the server responded with a status of 400 (Bad Request)',
          reason: 'Chromium reports the deliberate missing-metadata response',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error: \{url: \/replace_exercise, method: POST, status: 400, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the deliberately injected 400 response',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error \(final\): \{url: \/replace_exercise, method: POST, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the final failure for the injected 400 response',
        },
        {
          match: /^Error swapping exercise: \{code: VALIDATION_ERROR, message: Exercise is missing muscle group or equipment metadata, requestId: req_[0-9a-z_]+\}$/,
          reason: 'workout-plan-replacement.js logs the rejected swap before showing its toast',
        },
      ] },
    });

    test('phone card reports each established swap rejection and keeps its exercise', async ({ page }) => {
      await addPlanRow(page.request, ROUTINE_A, SQUAT);
      const [record] = await planData(page.request);
      await loadPlan(page);
      const card = planRow(page, record.id);
      await expect(card, 'Swap is available immediately on the phone card').toHaveClass(/\bui-record-card\b/);
      const cases = [
        {
          status: 200, reason: 'no_candidates', code: 'NO_CANDIDATES',
          message: 'No alternative exercises found for Quadriceps with Barbell',
          toast: 'No alternative found for this muscle/equipment.', severity: /bg-warning/,
        },
        {
          status: 200, reason: 'duplicate', code: 'DUPLICATE',
          message: 'All candidate exercises are already in this routine',
          toast: 'All alternatives are already in this routine.', severity: /bg-warning/,
        },
        {
          status: 400, reason: 'missing_metadata', code: 'VALIDATION_ERROR',
          message: 'Exercise is missing muscle group or equipment metadata',
          toast: 'Exercise is missing muscle group or equipment metadata', severity: /bg-danger/,
        },
      ];
      const posted: object[] = [];
      for (const { status, reason, code, message, toast, severity } of cases) {
        await page.route('**/replace_exercise', async route => {
          posted.push(route.request().postDataJSON());
          await route.fulfill({ status, json: { ok: false, status: 'error', message, error: { code, reason, message } } });
        }, { times: 1 });
        await card.getByRole('button', { name: 'Swap exercise' }).click();
        await expectToast(page, toast);
        await expect(page.locator('#liveToast')).toHaveClass(severity);
        await expect(card.locator('.exercise-name')).toHaveText(SQUAT);
      }
      expect(posted).toEqual(cases.map(() => ({ id: record.id, strategy: 'ai' })));
      expect((await planData(page.request))[0].exercise).toBe(SQUAT);
    });
  });
});



test.describe('Exercise picker keyboard access', () => {
  for (const width of [390, 1250]) {
    test('search announces and commits a visible option at ' + width + ' px', async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await loadPlan(page);
      const trigger = page.locator('#exercise_button');
      const native = page.locator('#exercise');
      const next = page.locator('#filters-toggle');
      const popup = page.getByRole('dialog', { name: 'Select exercise' });
      const search = popup.getByRole('combobox', { name: 'Search options' });
      const listbox = popup.getByRole('listbox', { name: 'Select exercise' });
      await next.focus();
      await page.keyboard.press('Shift+Tab');
      await expect(trigger).toBeFocused();
      await expect(native).toHaveAttribute('tabindex', '-1');
      await expect(trigger).toHaveAttribute('aria-haspopup', 'dialog');
      const original = await native.inputValue();
      await trigger.press('Tab');
      await expect(next).toBeFocused();

      await page.locator('label[for="exercise_button"]').click();
      await expect(search).toBeFocused();
      await expect(search).toHaveAttribute('aria-controls', (await listbox.getAttribute('id'))!);
      await search.fill('no matching exercise xyz');
      await expect(listbox.getByRole('option')).toHaveCount(0);
      await expect(search).not.toHaveAttribute('aria-activedescendant');
      await search.press('Enter');
      await expect(search).toBeFocused();
      await expect(native).toHaveValue(original);

      await search.fill('bench press');
      const choices = listbox.getByRole('option');
      const second = choices.nth(1);
      await expect(second).toBeVisible();
      await expect(search).toHaveAttribute('aria-activedescendant', (await choices.first().getAttribute('id'))!);
      await search.press('ArrowDown');
      await expect(search).toBeFocused();
      await expect(search).toHaveAttribute('aria-activedescendant', (await second.getAttribute('id'))!);
      await expect(second).toHaveAttribute('aria-selected', 'true');
      await expect(native).toHaveValue(original);
      const value = (await second.getAttribute('data-value'))!;
      await search.press('Enter');
      await expect(native).toHaveValue(value);
      await expect(trigger).toHaveAccessibleName('Select exercise, ' + value);
      await expect(trigger).toBeFocused();
      await expect(popup).toBeHidden();

      await trigger.press('Enter');
      await search.press('ArrowDown');
      await search.press('Escape');
      await expect(native).toHaveValue(value);
      await expect(trigger).toBeFocused();
      await trigger.press('Enter');
      await search.press('Tab');
      await expect(next).toBeFocused();
      await expect(popup).toBeHidden();
    });
  }

  test('the exercise picker keeps its search when filters leave a short list', async ({ page }) => {
    await loadPlan(page);
    await filterToggle(page).click();
    let names: string[] = [];
    for (const [key, label] of [['Primary Muscle Group', 'Front Shoulders'], ['Equipment', 'Barbell']]) {
      const filtered = page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
      await page.locator('#filters-form select[data-filter-key="' + key + '"]').selectOption({ label }, { force: true });
      const response = await filtered;
      expect(response.ok()).toBe(true);
      names = (await response.json()).data;
    }
    const native = page.locator('#exercise');
    await expect(native.locator('option:not([value=""])')).toHaveText(names);
    // Twelve options or fewer used to drop the search field.
    expect(names.length).toBeGreaterThan(1);
    expect(await native.locator('option').count()).toBeLessThanOrEqual(12);

    const trigger = page.locator('#exercise_button');
    await trigger.click();
    await expect(trigger).toHaveAttribute('aria-haspopup', 'dialog');
    const popup = page.getByRole('dialog', { name: 'Select exercise' });
    const search = popup.getByRole('combobox', { name: 'Search options' });
    await expect(search).toBeFocused();
    const query = names[1].toLowerCase();
    const expected = names.filter(name => name.toLowerCase().includes(query));
    await search.fill(query);
    await expect(popup.getByRole('listbox', { name: 'Select exercise' }).getByRole('option')).toHaveText(expected);
    await search.press('Enter');
    await expect(native).toHaveValue(expected[0]);
    await expect(popup).toBeHidden();
  });

  test('a rebuilt short filter list keeps focus and skips disabled choices', async ({ page }) => {
    await loadPlan(page);
    await filterToggle(page).click();
    const trigger = page.locator('#primary_muscle_group_button');
    const native = page.locator('#primary_muscle_group');
    await trigger.press('Enter');
    await expect(page.getByRole('combobox', { name: 'Search options' })).toBeFocused();
    const values = await native.evaluate((element: HTMLSelectElement) => {
      const short = Array.from(element.options).filter(option => option.value).slice(0, 3);
      short[1].disabled = true;
      element.replaceChildren(...short);
      element.selectedIndex = 0;
      return short.map(option => option.value);
    });
    const listbox = page.getByRole('listbox', { name: 'Primary Muscle Group filter' });
    await expect(listbox).toBeFocused();
    await expect(trigger).toHaveAttribute('aria-haspopup', 'listbox');
    await expect(trigger).toHaveAttribute('aria-controls', (await listbox.getAttribute('id'))!);
    await listbox.press('ArrowDown');
    const last = listbox.getByRole('option').last();
    await expect(listbox).toHaveAttribute('aria-activedescendant', (await last.getAttribute('id'))!);
    await listbox.press('Enter');
    await expect(native).toHaveValue(values[2]);
    await expect(trigger).toBeFocused();
    await trigger.press('ArrowUp');
    await page.keyboard.press('Enter');
    await expect(native).toHaveValue(values[0]);
    await trigger.press('ArrowDown');
    await page.keyboard.press('Enter');
    await expect(native).toHaveValue(values[2]);
    await trigger.press('Space');
    await listbox.press('ArrowUp');
    // The active filter's chip is the last stop before the first filter field.
    await listbox.press('Shift+Tab');
    await expect(page.locator('#filter-chips .ui-chip').last()).toBeFocused();
    await expect(native).toHaveValue(values[2]);
    await expect(listbox).toBeHidden();
  });
});

test.describe('Add exercise form styling', () => {
  // Relative luminance contrast of two computed colors (rgb() or color(srgb ...)).
  function contrast(first: string, second: string) {
    const luminance = (value: string) => {
      const parts = value.match(/[\d.]+/g)!.map(Number);
      const channels = value.startsWith('color(') ? parts.slice(0, 3) : parts.slice(0, 3).map(part => part / 255);
      const [r, g, b] = channels.map(c => c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const [light, dark] = [luminance(first), luminance(second)].sort((a, b) => b - a);
    return (light + 0.05) / (dark + 0.05);
  }

  test('marks active filters and the toggle, matches list type to its field and centers the prescription', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    // Reduced motion removes the field transitions, so computed colors are final when read.
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await loadPlan(page);
    const paint = (selector: string) => page.locator(selector).evaluate(element => {
      const style = getComputedStyle(element);
      return { background: style.backgroundColor, border: style.borderTopColor, width: style.borderTopWidth };
    });
    const toggle = filterToggle(page);
    const resting = await paint('#filters-toggle');
    expect(resting.width).toBe('1px');
    expect(contrast(resting.border, await page.locator('.plan-add').evaluate(panel => getComputedStyle(panel).backgroundColor)))
      .toBeGreaterThanOrEqual(3);

    await toggle.click();
    const idle = await paint('#force_button');
    const filtered = page.waitForResponse(response => new URL(response.url()).pathname === '/filter_exercises');
    await page.locator('#primary_muscle_group').selectOption({ label: 'Front Shoulders' }, { force: true });
    expect((await filtered).ok()).toBe(true);
    await expect(page.locator('#primary_muscle_group_button')).toHaveClass(/\bfilter-active\b/);
    await expect(toggle).toHaveClass(/\bhas-active-filters\b/);
    for (const theme of ['light', 'dark']) {
      await page.evaluate(value => document.documentElement.setAttribute('data-theme', value), theme);
      const panel = await page.locator('.plan-add').evaluate(element => getComputedStyle(element).backgroundColor);
      const active = await paint('#primary_muscle_group_button');
      expect(await paint('#filters-toggle'), theme).toEqual(active);
      expect(contrast(active.border, panel), theme).toBeGreaterThanOrEqual(3);
      if (theme === 'light') {
        expect(active.background).not.toBe(idle.background);
        expect(active.border).not.toBe(idle.border);
      }
    }
    await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'light'));

    await page.locator('#clear-filters-btn').click();
    await expect(page.locator('#primary_muscle_group_button')).not.toHaveClass(/\bfilter-active\b/);
    await expect(toggle).not.toHaveClass(/\bhas-active-filters\b/);
    expect(await paint('#primary_muscle_group_button')).toEqual(idle);

    const type = (selector: string) => page.locator(selector).first().evaluate(element => {
      const style = getComputedStyle(element);
      return [style.fontFamily, style.fontSize, style.lineHeight].join(' ');
    });
    await page.locator('#exercise_button').click();
    const field = await type('#exercise_button');
    expect(await type('#exercise_button_listbox [role="option"]')).toBe(field);
    expect(await type('#exercise_button_popup .wpdd-search')).toBe(field);
    await page.keyboard.press('Escape');

    for (const id of ['weight', 'sets', 'rir', 'rpe', 'min_rep', 'max_rep_range']) {
      await expect(page.locator('#' + id)).toHaveCSS('text-align', 'center');
    }
  });
});

test.describe('Exercise picker without JavaScript', () => {
  test.use({ javaScriptEnabled: false });
  test('the labelled native select remains reachable and supports keyboard selection', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    const native = page.getByRole('combobox', { name: 'Select exercise' });
    await expect(native).toBeVisible();
    await page.locator('#filters-toggle').focus();
    await page.keyboard.press('Shift+Tab');
    await expect(native).toBeFocused();
    await native.press('Home');
    const first = await native.inputValue();
    await native.press('ArrowDown');
    await expect(native).not.toHaveValue(first);
    await native.press('Tab');
    await expect(page.locator('#filters-toggle')).toBeFocused();
  });
});

const motionAdd = '#add_exercise_btn';
const motionAddSpinner = '#add_exercise_btn .fa-spin';
const motionInvalidExercise = '#exercise_button';
const motionExercise = '#exercise';

function motionResponse(page: Page, endpoint: string) {
  return page.waitForResponse(response =>
    new URL(response.url()).pathname === endpoint && response.request().method() === 'POST');
}

async function selectMotionRoutine(page: Page, waitForCatalog = false) {
  // The cascade uses native selects. Keyboard selection produces trusted changes.
  let dayCatalog: Response | undefined;
  for (const selector of ['#routine-env', '#routine-program', '#routine-day']) {
    const select = page.locator(selector);
    await expect(select.locator('option')).not.toHaveCount(1);
    if (waitForCatalog) dayCatalog = await catalogOf(page, () => select.press('ArrowDown'));
    else await select.press('ArrowDown');
  }
  await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
  return dayCatalog;
}

async function prepareMotionAdd(page: Page) {
  await loadPlan(page);
  // The day's catalog is the nameless GET /get_all_exercises, tied to the day step because
  // every cascade step sends that URL.
  const catalog = await selectMotionRoutine(page, true);
  expect(catalog!.ok()).toBe(true);
  expect(new URL(catalog!.url()).search).toBe('');
  expect(catalog!.url()).not.toContain(encodeURIComponent(ROUTINE_A));
  const picker = page.locator('.wpdd:has(#exercise) .wpdd-button');
  await expect(picker).toBeVisible();
  await picker.click();
  const search = page.locator('#exercise_button_popup').getByRole('combobox');
  await search.fill(BENCH);
  await page.locator('#exercise_button_listbox .wpdd-option').filter({ hasText: new RegExp('^' + BENCH + '$') }).click();
  await expect(page.locator('#exercise')).toHaveValue(BENCH);
  await waitForWorkoutPlanReady(page);
}

async function addWithHeldMotion(page: Page, info: import('@playwright/test').TestInfo, label: string) {
  const pending = await holdRequest(page, '**/add_exercise', 'POST');
  const added = motionResponse(page, '/add_exercise');
  const button = page.locator(motionAdd);
  let loadingFrames: Awaited<ReturnType<typeof readMotion>>;
  try {
    await button.click();
    await expect.poll(pending.count).toBe(1);
    await expect(button).toBeDisabled();
    await expect(button).toHaveAttribute('aria-busy', 'true');
    await expect(button).toHaveText('Adding...');
    await expect(page.locator('#global-loading-indicator')).toBeVisible();
    await armMotion(page, [motionAddSpinner, '#global-loading-indicator']);
    // Native mouse input on a disabled button must leave the pending request alone.
    const box = (await button.boundingBox())!;
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await button.press('Enter');
    expect(pending.count(), 'a pending Add accepts no duplicate activation').toBe(1);
    loadingFrames = await readMotion(page, info, label + '-loading');
    await armMotion(page, [motionAdd]);
  } finally {
    pending.release();
  }
  const response = await added;
  expect(response.status()).toBe(200);
  expect((await response.json()).ok).toBe(true);
  await expectToast(page, /exercise added/i);
  await expect(button).toBeEnabled();
  await expect(button).toHaveAttribute('aria-busy', 'false');
  await expect(page.locator('#global-loading-indicator')).toBeHidden();
  await expect(planRows(page).locator('.exercise-name')).toHaveText([BENCH]);
  expect(await planData(page.request)).toMatchObject([{ exercise: BENCH, routine: ROUTINE_A, sets: 4 }]);
  return { loading: observed(loadingFrames, motionAddSpinner), add: observed(await readMotion(page, info, label + '-add'), motionAdd) };
}

test.describe('Motion acceptance · Plan validation and saved feedback', () => {
  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    test('real invalid, value change, pending and saved Add, and pending and saved Swap · ' + reducedMotion, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion });
      await loadPlan(page);
      const add = page.locator(motionAdd);
      let addPosts = 0;
      page.on('request', request => {
        if (new URL(request.url()).pathname === '/add_exercise' && request.method() === 'POST') addPosts++;
      });
      await armMotion(page, ['#routine-env', '#liveToast']);
      await add.click();
      await expectToast(page, /Please select: Routine/i);
      await expect(page.locator('#routine-env')).toHaveAttribute('aria-invalid', 'true');
      expect(addPosts, 'invalid submission sends no Add request').toBe(0);
      const rejected = await readMotion(page, info, 'invalid-routine');
      await selectMotionRoutine(page);
      const exerciseTrigger = page.locator(motionInvalidExercise);
      await exerciseTrigger.click();
      await page.locator('#exercise_button_listbox .wpdd-option[data-value=""]').click();
      await expect(page.locator(motionExercise)).toHaveValue('');
      await armMotion(page, [motionInvalidExercise, '#liveToast']);
      await add.click();
      await expectToast(page, /Please select: Exercise/i);
      await expect(exerciseTrigger).toHaveAttribute('aria-invalid', 'true');
      expect(addPosts, 'missing exercise also sends no Add request').toBe(0);
      const missingExercise = await readMotion(page, info, 'invalid-exercise');
      if (reducedMotion === 'no-preference') {
        ordinaryWitness(observed(rejected, '#routine-env'), /^shake$/, 'transform', 'invalid cascade shake');
        ordinaryWitness(observed(missingExercise, motionInvalidExercise), /shake-invalid/, 'transform', 'invalid exercise shake');
      } else {
        noNamedMotion(observed(rejected, '#routine-env'), /shake/, 'reduced cascade shake');
        noNamedMotion(observed(missingExercise, motionInvalidExercise), /shake/, 'reduced exercise shake');
      }
      // Return to a new Plan document so the success arm uses the same fixture as
      // the independent Add mutation cases.
      await prepareMotionAdd(page);
      const sets = page.locator('#sets');
      await sets.scrollIntoViewIfNeeded();
      await armMotion(page, ['#sets']);
      await sets.fill('4');
      await expect(sets).toHaveValue('4');
      const valuePaint = observed(await readMotion(page, info, 'sets-value'), '#sets');
      if (reducedMotion === 'no-preference') {
        const changed = valuePaint.filter(paint => /inputValuePulse/.test(paint.animation));
        expect.soft(changed.length, 'changed Sets named animation').toBeGreaterThanOrEqual(2);
        expect.soft(new Set(changed.map(paint => paint.opacity)).size, 'changed Sets rendered interpolation').toBeGreaterThan(1);
      } else {
        noNamedMotion(valuePaint, /inputValuePulse/, 'reduced changed Sets');
      }

      const addPaint = await addWithHeldMotion(page, info, 'normal');
      expect(addPosts).toBe(1);
      if (reducedMotion === 'no-preference') {
        ordinaryWitness(addPaint.add, /success-pulse/, 'shadow', 'successful Add pulse');
        ordinaryWitness(addPaint.loading, /fa-spin/, 'transform', 'pending Add spinner');
      } else {
        expect.soft(addPaint.add.map(paint => paint.animation), 'reduced successful Add').not.toContain('success-pulse');
        expect.soft(new Set(addPaint.add.map(paint => paint.shadow)).size, 'reduced Add ring stays static').toBe(1);
        noNamedMotion(addPaint.loading, /fa-spin/, 'reduced pending Add');
      }

      const [record] = await planData(page.request);
      const row = planRow(page, record.id);
      const swap = row.locator('.btn-swap');
      const swapSpinner = 'tr[data-exercise-id="' + record.id + '"] .btn-swap-icon--spinner';
      const rowSelector = 'tr[data-exercise-id="' + record.id + '"]';
      const pending = await holdRequest(page, '**/replace_exercise', 'POST');
      const swapped = motionResponse(page, '/replace_exercise');
      try {
        await swap.click();
        await expect.poll(pending.count).toBe(1);
        await expect(swap).toBeDisabled();
        await expect(swap).toContainText('Swap');
        await expect(page.locator(swapSpinner + ' svg circle')).toBeVisible();
        await armMotion(page, [swapSpinner]);
        const loading = observed(await readMotion(page, info, 'swap-spinner'), swapSpinner);
        if (reducedMotion === 'no-preference') ordinaryWitness(loading, /swapButtonSpin/, 'transform', 'pending Swap');
        else noNamedMotion(loading, /swapButtonSpin/, 'reduced pending Swap');
        await armMotion(page, [rowSelector]);
      } finally {
        pending.release();
      }
      const response = await swapped;
      expect(response.status()).toBe(200);
      const payload = await response.json();
      expect(payload.ok).toBe(true);
      const replacement: string = payload.data.new_exercise;
      expect(replacement).toBeTruthy();
      expect(replacement).not.toBe(BENCH);
      await expect(row.locator('.exercise-name')).toHaveText(replacement);
      await expectToast(page, 'Replaced "' + BENCH + '" → "' + replacement + '"');
      await expect(swap).toBeEnabled();
      expect(await planData(page.request)).toMatchObject([{ id: record.id, exercise: replacement, sets: 4 }]);
      const swappedPaint = observed(await readMotion(page, info, 'swapped-row'), rowSelector);
      if (reducedMotion === 'no-preference') ordinaryWitness(swappedPaint, /swapHighlight/, 'background', 'successful Swap');
      else noNamedMotion(swappedPaint, /swapHighlight/, 'reduced successful Swap');
    });
  }

  for (const feedback of ['add', 'loading'] as const) {
    test('missing-ordinary-feedback · ' + feedback + ' detector rejects suppression and recovers', async ({ page }, info) => {
      for (const arm of ['known-good', 'suppressed', 'restored'] as const) {
        await planPost(page.request, '/clear_workout_plan');
        await prepareMotionAdd(page);
        await page.locator('#sets').fill('4');
        const temporary = arm === 'suppressed' ? await page.addStyleTag({
          content: (feedback === 'add' ? 'html #add_exercise_btn.is-success' : 'html #add_exercise_btn .fa-spin') +
            ' { animation: none !important; }',
        }) : null;
        try {
          const paints = await addWithHeldMotion(page, info, feedback + '-' + arm);
          const detector = 'missing-ordinary-feedback · ' + feedback;
          const verify = () => ordinaryWitness(paints[feedback], feedback === 'add' ? /success-pulse/ : /fa-spin/,
            feedback === 'add' ? 'shadow' : 'transform', detector);
          if (arm === 'suppressed') expect(verify, 'only the rendered feedback detector rejects the mutation').toThrow(detector);
          else verify();
        } finally {
          await temporary?.evaluate(style => style.parentNode?.removeChild(style));
        }
      }
    });
  }
});



test.describe('Motion acceptance · Plan picker, cascade and filtering', () => {
  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    test('native cascade distinguishes cold/history entry and genuine enablement · ' + reducedMotion, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion });
      const program = '#routine-program';
      const day = '#routine-day';
      await armColdMotion(page, [program, day]);
      await loadPlan(page);
      await expect(page.locator(program)).toBeDisabled();
      await expect(page.locator(day)).toBeDisabled();
      const cold = await readMotion(page, info, 'plan-cold-cascade');
      for (const selector of [program, day]) noNamedMotion(observed(cold, selector), /enablePulse/, 'cold cascade ' + selector);
      await armMotion(page, [program, day]);
      const environment = page.locator('#routine-env');
      const programSelect = page.locator(program);
      const daySelect = page.locator(day);
      await expect(environment.locator('option')).not.toHaveCount(1);
      await environment.press('ArrowDown');
      await expect(programSelect).toBeEnabled();
      // Keyboard focus suppresses the shadow, so sample before advancing.
      await nextMotionFrames(page);
      await expect(programSelect.locator('option')).not.toHaveCount(1);
      await programSelect.press('ArrowDown');
      await expect(daySelect).toBeEnabled();
      await nextMotionFrames(page);
      await expect(daySelect.locator('option')).not.toHaveCount(1);
      await daySelect.press('ArrowDown');
      await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
      for (const selector of [program, day]) await expect(page.locator(selector)).toBeEnabled();
      await expectKeyboardPaint(daySelect);
      const enabled = await readMotion(page, info, 'trusted-cascade');
      expect(enabled.some(frame => frame.trustedInput)).toBe(true);
      for (const selector of [program, day]) {
        const paints = observed(enabled, selector);
        if (reducedMotion === 'no-preference') {
          ordinaryWitness(paints.filter(paint => !paint.focused), /enablePulse/, 'shadow', 'visible user enablement of ' + selector);
        } else {
          noNamedMotion(paints, /enablePulse/, 'reduced cascade ' + selector);
        }
      }

      await page.goto(ROUTES.HOME);
      await page.goBack();
      await expect(page.locator('#routine')).toHaveValue('');
      await expect(page.locator(program)).toBeDisabled();
      await expect(page.locator(day)).toBeDisabled();
      // BFCache can retain the first meter; arm a new in-document sample if it did.
      const restored = await readMotion(page, info, 'plan-history-cascade');
      const afterReturn = restored.filter(frame => !frame.trustedInput);
      for (const selector of [program, day]) noNamedMotion(observed(afterReturn, selector), /enablePulse/, 'history cascade ' + selector);
    });

    test('filter keeps its chips and rebuilt keyboard options without a decorative glow · ' + reducedMotion, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion });
      await loadPlan(page);
      await filterToggle(page).click();
      const select = page.locator('select[data-filter-key="Primary Muscle Group"]');
      const trigger = page.locator('.wpdd:has(select[data-filter-key="Primary Muscle Group"]) .wpdd-button');
      const popover = page.locator('#' + await trigger.getAttribute('aria-controls'));
      await trigger.click();
      const response = motionResponse(page, '/filter_exercises');
      await armMotion(page, [motionExercise, '#exercise_button']);
      await popover.getByRole('option', { name: 'Chest', exact: true }).click();
      const filter = await response;
      expect(filter.ok()).toBe(true);
      expect(filter.request().postDataJSON()).toEqual({ 'Primary Muscle Group': 'chest' });
      const payload = await filter.json();
      const exercises: string[] = payload.data ?? payload;
      expect(exercises.length).toBeGreaterThan(0);
      await expect(select).not.toHaveValue('');
      await expect(page.getByRole('button', { name: /remove filter: primary muscle group: chest/i })).toBeVisible();
      await expect(page.locator('#exercise-match-count')).toHaveText(exercises.length + ' matching');
      await expect(page.locator('#exercise option')).toHaveCount(exercises.length + 1);
      const frames = await readMotion(page, info, 'filter-selection');
      // The underlying select represents filter provenance even when visually
      // replaced by the accessible trigger.
      const nativeAnimations = frames.map(frame => frame.rendered[motionExercise]?.animation);
      expect.soft(nativeAnimations, 'the real rebuilt select drops the filter glow').not.toContain('glowPulse');
      noNamedMotion(observed(frames, '#exercise_button'), /glowPulse/i, 'no glow on the enhanced trigger');

      const picker = page.locator('#exercise_button');
      await picker.press('Enter');
      const search = page.locator('#exercise_button_popup').getByRole('combobox');
      await expect(search).toBeFocused();
      const option = exercises[0];
      await search.fill(option);
      const choice = page.locator('#exercise_button_listbox').getByRole('option', { name: option, exact: true });
      await expect(choice).toBeVisible();
      await expect(search).toHaveAttribute('aria-activedescendant', (await choice.getAttribute('id'))!);
      await search.press('Enter');
      await expect(page.locator('#exercise')).toHaveValue(option);
      await expect(picker).toBeFocused();
      await expectKeyboardPaint(picker);
      await expect(choice).toBeHidden();
    });

    test('Execution Style Picker opens below and above without entry travel and saves by key · ' + reducedMotion, async ({ page }, info) => {
      await page.setViewportSize({ width: 1250, height: 900 });
      await page.emulateMedia({ reducedMotion });
      for (const name of [BENCH, ROW, SQUAT, DEADLIFT, 'Barbell Curl']) await addPlanRow(page.request, ROUTINE_A, name);
      const records = await planData(page.request);
      await loadPlan(page);
      await setPlanView(page, 'advanced');
      const surface = '.execution-style-picker';
      const picker = page.locator(surface);
      for (const above of [false, true]) {
        const record = above ? records.at(-1)! : records[0];
        await setDetails(page, record.id, true);
        const badge = planRow(page, record.id).locator('.execution-style-cell .badge');
        await badge.scrollIntoViewIfNeeded();
        await badge.evaluate((node, above) => {
          const rect = node.getBoundingClientRect();
          const top = above ? innerHeight - 100 : 180;
          window.scrollBy({ top: rect.top - top, behavior: 'instant' });
        }, above);
        await armMotion(page, [surface]);
        await badge.click();
        await expect(picker).toBeVisible();
        const frames = await readMotion(page, info, above ? 'execution-picker-above' : 'execution-picker-below');
        const paints = observed(frames, surface);
        await expect(picker).toHaveClass(above ? /picker-dropup/ : /^(?!.*picker-dropup)/);
        const decorative = paints.filter(paint => /picker-appear/.test(paint.animation));
        expect.soft(decorative, 'Execution Style Picker entry is immediate').toEqual([]);
        expect.soft(paints.every(paint => paint.opacity === '1' && paint.transform === 'none'),
          'picker visible at its endpoint').toBe(true);
        const standard = picker.locator('input[value="standard"]');
        const amrap = picker.locator('input[value="amrap"]');
        await expect(standard).toBeChecked();
        // The shipped radio inputs are removed from tab order by display:none.
        // Exercise the real labeled choice and the picker controls accessible by key.
        await picker.locator('label:has(input[value="amrap"])').click();
        await expect(amrap).toBeChecked();
        await expect(picker.getByText(/Time Cap/)).toBeVisible();
        await picker.getByRole('button', { name: 'Close', exact: true }).press('Tab');
        const timeCap = picker.getByRole('spinbutton');
        await expect(timeCap).toBeFocused();
        await expectKeyboardPaint(timeCap);
        if (!above) {
          await picker.getByRole('button', { name: 'Cancel', exact: true }).press('Enter');
          await expect(picker).toHaveCount(0);
          continue;
        }
        const apply = picker.getByRole('button', { name: /\bApply$/ });
        await expect(apply).toBeVisible();
        const save = motionResponse(page, '/api/execution_style');
        await apply.press('Enter');
        expect((await save).ok()).toBe(true);
        await expectToast(page, /Execution style set to AMRAP/);
        await expect(picker).toHaveCount(0);
        expect((await planData(page.request)).find(row => row.id === record.id)).toMatchObject({ execution_style: 'amrap' });
      }
    });
  }

  test('held real muscle diagram request displays an animated skeleton and then the SVG', async ({ page }, info) => {
    const held = await holdRequest(page, '**/body_anterior.svg', 'GET');
    try {
      await loadPlan(page);
      await expect.poll(held.count).toBe(1);
      await moreButton(page).click();
      await page.locator('#generate-plan-btn').click();
      const skeleton = '#muscle-selector-container .skeleton';
      await expect(page.locator(skeleton)).toBeVisible();
      await armMotion(page, [skeleton]);
      ordinaryWitness(observed(await readMotion(page, info, 'pending-bodymap-asset'), skeleton),
        /skeleton-shimmer/, 'backgroundPosition', 'Plan muscle map skeleton');
    } finally {
      held.release();
    }
    await expect(page.locator('#muscle-selector-container #svg-container svg')).toBeVisible();
    await expect(page.locator('#muscle-selector-container .skeleton')).toHaveCount(0);
  });
});



test.describe('Motion acceptance · Plan disclosure and actual scrollports', () => {
  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    test('estimate disclosure opens and closes with its real chevron · ' + reducedMotion, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion });
      await prepareMotionAdd(page);
      const toggle = page.locator('#workout-estimate-trace-toggle');
      const region = '#workout-estimate-trace';
      const indicator = '#workout-estimate-trace-toggle .fa-chevron-down';
      await expect(toggle).toBeVisible();
      await expectImmediateDisclosure(page, toggle, region, indicator, info, 'Plan estimate open');
      await expect(page.locator(region)).not.toBeEmpty();
      await expectImmediateDisclosure(page, toggle, region, indicator, info, 'Plan estimate close');
    });

    test('Add first exercise reaches the actual offscreen environment · ' + reducedMotion, async ({ page }, info) => {
      await page.setViewportSize({ width: 390, height: 480 });
      await page.emulateMedia({ reducedMotion });
      await loadPlan(page);
      const add = page.getByRole('button', { name: 'Add first exercise', exact: true });
      await add.scrollIntoViewIfNeeded();
      await add.evaluate(node => window.scrollBy({
        top: node.getBoundingClientRect().bottom - innerHeight + 12, behavior: 'instant',
      }));
      const field = page.locator('#routine-env');
      await armScroll(page, '#routine-env', false, false);
      await add.click();
      await expect(field).toBeFocused();
      await expect(field).toBeInViewport({ ratio: 1 });
      const call = await readScroll(page, info, 'plan-environment-target');
      expect(call.before.targetTop, 'Plan environment starts offscreen below Add first').toBeGreaterThan(480);
      if (reducedMotion === 'reduce') expectInstantVertical(call, 'Plan reduced environment scroll');
      expect(await field.evaluate(node =>
        node.getBoundingClientRect().top >= document.querySelector('#navbar')!.getBoundingClientRect().bottom)).toBe(true);
    });

    test('populated Advanced table scrolls to an offscreen cell · ' + reducedMotion, async ({ page }, info) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.emulateMedia({ reducedMotion });
      await addPlanRow(page.request, ROUTINE_A, BENCH);
      await loadPlan(page);
      await setPlanView(page, 'advanced');
      const wrapper = page.locator('.tbl-wrap:has(#workout_plan_table_body)');
      const port = wrapper.locator('.plan-table-region');
      const trace = await planTableScroll(port);
      await info.attach('advanced-overflow-scroll', { body: JSON.stringify(trace), contentType: 'application/json' });
      if (reducedMotion === 'reduce') {
        assertPlanTableInstant(trace);
        await expect(wrapper, 'reduced motion also neutralizes the inherited table-wrapper declaration')
          .toHaveCSS('scroll-behavior', 'auto');
      }
    });
  }

  test('reduced-motion-scroll-css · real scrollport rejects temporary smooth and then recovers', async ({ page }, info) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page);
    await setPlanView(page, 'advanced');
    const port = page.locator('.plan-table-region:has(#workout_plan_table_body)');
    for (const arm of ['known-good', 'smooth', 'restored'] as const) {
      const temporary = arm === 'smooth' ? await page.addStyleTag({
        content: 'html #main-content .plan-table-region { scroll-behavior: smooth !important; }',
      }) : null;
      try {
        const trace = await planTableScroll(port);
        await info.attach('plan-table-' + arm, { body: JSON.stringify(trace), contentType: 'application/json' });
        const verify = () => assertPlanTableInstant(trace);
        if (arm === 'smooth') {
          expect(trace.frames.some(x => x > 1 && x < trace.distance - 1), 'perturbation supplies interior scrolling').toBe(true);
          expect(verify).toThrow('reduced-motion-scroll-css');
        } else verify();
      } finally {
        await temporary?.evaluate(style => style.parentNode?.removeChild(style));
      }
    }
  });
});

async function planTableScroll(port: Locator) {
  const result = await port.evaluate(async element => {
    const wrapper = element as HTMLElement;
    const cell = wrapper.querySelector('#workout_plan_table_body td[data-label="Actions"]')!;
    wrapper.scrollTo({ left: 0, behavior: 'instant' });
    const portRight = wrapper.getBoundingClientRect().right;
    const originalLeft = cell.getBoundingClientRect().left;
    const distance = wrapper.scrollWidth - wrapper.clientWidth;
    wrapper.scrollTo({ left: distance });
    const immediate = wrapper.scrollLeft;
    const frames: number[] = [];
    // Sampling stops at the real endpoint, or after a bounded missed endpoint.
    for (let i = 0; i < 48; i++) {
      await new Promise<void>(resolve => requestAnimationFrame(() => resolve()));
      frames.push(wrapper.scrollLeft);
      if (frames.length >= 3 && Math.abs(wrapper.scrollLeft - distance) <= 1) break;
    }
    return { distance, immediate, frames, originalLeft, portRight, finalLeft: cell.getBoundingClientRect().left };
  });
  // If the table ever fits at 1440 px, move the callers to a width where it overflows.
  expect(result.distance, 'precondition: the populated Advanced table overflows its region at this width')
    .toBeGreaterThan(100);
  expect(result.originalLeft, 'precondition: Actions starts outside the scrollport').toBeGreaterThan(result.portRight);
  expect(result.finalLeft, 'Actions enters the same scrollport').toBeLessThan(result.portRight);
  expect(Math.abs(result.frames.at(-1)! - result.distance), 'native scroll reaches its real destination').toBeLessThanOrEqual(1);
  return result;
}

function assertPlanTableInstant(trace: Awaited<ReturnType<typeof planTableScroll>>) {
  expect(Math.abs(trace.frames[0] - trace.distance), 'reduced-motion-scroll-css first frame reaches the endpoint')
    .toBeLessThanOrEqual(1);
  expect(Math.abs(trace.immediate - trace.distance), 'reduced-motion-scroll-css scrolls within the action task')
    .toBeLessThanOrEqual(1);
}

/*
 * Grouped desktop Plan table (#848). From 1360 px the table groups four sets of
 * fields into stacked cells: Muscles, Movement, Supporting muscles and Reps.
 * These tests follow its DOM and accessibility contract: one `td[data-group]`
 * per group, one `.plan-group-item[data-label]` child per field, an aria-hidden
 * `.plan-group-key` whose `title` is the full label, a visually hidden full
 * label, and the value in `.plan-group-value`.
 */

const CURL = 'Barbell Curl';
type ViewMode = 'simple' | 'advanced';

const GROUPED_HEADERS: Record<ViewMode, string[]> = {
  simple: [
    'Select for Superset', '', 'Routine', 'Exercise', 'Muscles',
    'Sets', 'Reps', 'RIR', 'RPE', 'Weight (kg)', 'Style', 'Grips', 'Actions',
  ],
  advanced: [
    'Select for Superset', '', 'Routine', 'Exercise', 'Muscles', 'Utility', 'Movement',
    'Sets', 'Reps', 'RIR', 'RPE', 'Weight (kg)', 'Style', 'Grips', 'Supporting muscles', 'Actions',
  ],
};

/** Each line's full label and the key shown before it. Movement lines have no key. */
const GROUP_KEYS: Record<'muscles' | 'movement' | 'supporting', [string, string][]> = {
  muscles: [['Primary Muscle', 'P'], ['Secondary Muscle', 'S'], ['Tertiary Muscle', 'T'], ['Isolated Muscles', 'I']],
  movement: [['Movement Pattern', ''], ['Movement Subpattern', '']],
  supporting: [['Stabilizers', 'Stab'], ['Synergists', 'Syn']],
};

type RawMuscles = {
  primary_muscle_group: string; secondary_muscle_group: string;
  tertiary_muscle_group: string; advanced_isolated_muscles: string;
};
/** Catalog fields /get_workout_plan joins onto each plan row. */
type CatalogField = keyof RawMuscles | 'stabilizers' | 'synergists' | 'movement_pattern' | 'movement_subpattern';
type CatalogRow = PlanRow & Partial<Record<CatalogField, string | null>>;

/**
 * Expected text at 1440 px, including the #1083 Barbell Curl repair, per
 * column and mode. Each grouped line must show the same string, including "N/A"
 * for an empty value. `raw` is the catalog value behind each muscle column,
 * checked against the API so a catalog change fails as a precondition rather than
 * as a display mismatch.
 */
const UNGROUPED_TEXT: Record<string, {
  raw: RawMuscles;
  simple: [string, string][];
  advanced: [string, string][];
  movement: [string, string][];
  supporting: [string, string][];
}> = {
  [BENCH]: {
    raw: {
      primary_muscle_group: 'Chest', secondary_muscle_group: 'Triceps', tertiary_muscle_group: 'Front-Shoulder',
      advanced_isolated_muscles: 'Chest; Lateral Head Triceps; Medial Head Triceps',
    },
    simple: [
      ['Primary Muscle', 'Chest'],
      ['Secondary Muscle', 'Triceps'],
      ['Isolated Muscles', 'Chest; Triceps'],
    ],
    advanced: [
      ['Primary Muscle', 'Upper / Lower Pectoralis'],
      ['Secondary Muscle', 'Lateral Head Triceps, Medial Head Triceps'],
      ['Tertiary Muscle', 'Anterior Deltoid'],
      ['Isolated Muscles', 'Chest; Lateral Head Triceps; Medial Head Triceps'],
    ],
    movement: [['Movement Pattern', 'horizontal_push'], ['Movement Subpattern', 'press']],
    supporting: [['Stabilizers', 'biceps brachii short head'], ['Synergists', 'triceps brachii']],
  },
  [CURL]: {
    raw: {
      primary_muscle_group: 'Biceps', secondary_muscle_group: '', tertiary_muscle_group: '',
      advanced_isolated_muscles: 'Biceps Brachii',
    },
    simple: [['Primary Muscle', 'Biceps'], ['Secondary Muscle', 'N/A'], ['Isolated Muscles', 'Biceps']],
    advanced: [
      ['Primary Muscle', 'Biceps Brachii'],
      ['Secondary Muscle', 'N/A'],
      ['Tertiary Muscle', 'N/A'],
      ['Isolated Muscles', 'Biceps Brachii'],
    ],
    movement: [['Movement Pattern', 'upper_isolation'], ['Movement Subpattern', 'bicep_curl']],
    supporting: [['Stabilizers', 'anterior deltoid'], ['Synergists', 'brachialis']],
  },
};

type GroupLine = {
  label: string; key: string; keyTitle: string | null; keyHidden: boolean;
  value: string; spoken: string; top: number; bottom: number;
};

/** The rendered lines of each grouped cell in one row, read in one browser task. */
function readGroupLines(row: Locator) {
  return row.evaluate(tr => {
    const shown = (node: Element) => node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible';
    // What assistive technology reads for a line: every text node outside aria-hidden.
    const spoken = (node: Element) => {
      let text = '';
      const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
      for (let current = walker.nextNode(); current; current = walker.nextNode()) {
        if (!current.parentElement?.closest('[aria-hidden="true"]')) text += current.textContent ?? '';
      }
      return text.replace(/\s+/g, ' ').trim();
    };
    const groups: Record<string, GroupLine[]> = {};
    for (const cell of tr.querySelectorAll('td[data-group]')) {
      groups[cell.getAttribute('data-group') ?? ''] = [...cell.querySelectorAll('.plan-group-item')].filter(shown).map(item => {
        const key = item.querySelector('.plan-group-key');
        const box = item.getBoundingClientRect();
        return {
          label: item.getAttribute('data-label') ?? '',
          key: key && shown(key) ? key.textContent?.trim() ?? '' : '',
          keyTitle: key?.getAttribute('title') ?? null,
          keyHidden: !key || !!key.closest('[aria-hidden="true"]'),
          value: item.querySelector('.plan-group-value')?.textContent?.trim() ?? '',
          spoken: spoken(item),
          top: box.top,
          bottom: box.bottom,
        };
      });
    }
    return groups;
  });
}

/** A line as a screen reader hears it: "<full label>: <value>". */
const spokenLine = (line: GroupLine) => line.spoken.replace(/^([^:]+?)\s*:\s*/, '$1: ');

/** The keyed, labelled lines a group must render for one exercise in one mode. */
function expectGroupLines(lines: GroupLine[] | undefined, expected: [string, string][], group: keyof typeof GROUP_KEYS, where: string) {
  const keys = new Map(GROUP_KEYS[group]);
  expect(lines?.map(line => [line.label, line.value]), `${where}: ${group} lines and values`).toEqual(expected);
  expect(lines?.map(line => line.key), `${where}: ${group} keys`).toEqual(expected.map(([label]) => keys.get(label)));
  expect(lines?.map(spokenLine), `${where}: ${group} full labels as read aloud`)
    .toEqual(expected.map(([label, value]) => `${label}: ${value}`));
  for (const line of lines ?? []) {
    if (!line.key) continue;
    expect(line.keyHidden, `${where}: the ${line.key} key is hidden from assistive technology`).toBe(true);
    expect(line.keyTitle, `${where}: the ${line.key} key names its full label on hover`).toBe(line.label);
  }
  for (const [index, line] of (lines ?? []).entries()) {
    if (index) {
      expect(line.top, `${where}: ${line.label} is stacked below the line before it`)
        .toBeGreaterThanOrEqual(lines![index - 1].bottom - 0.5);
    }
  }
}

const escapeRegExp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** A grouped cell's accessible name: each full label, then its value, in order. */
const groupCellName = (lines: [string, string][]) =>
  new RegExp('^' + lines.map(([label, value]) => escapeRegExp(label) + ':? ' + escapeRegExp(value)).join(' ') + '$');

async function visibleHeaders(page: Page) {
  return page.getByTestId('exercise-table').locator('thead th').evaluateAll(headers => headers
    .filter(header => header.getClientRects().length > 0 && getComputedStyle(header).visibility === 'visible')
    .map(header => (header.textContent ?? '').trim().replace(/\s+/g, ' ')));
}

/** Each visible group header, and whether every body cell of that group sits in its column. */
function readGroupColumns(page: Page) {
  return page.getByTestId('exercise-table').evaluate(table => {
    const shown = (node: Element) => node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible';
    return [...table.querySelectorAll<HTMLTableCellElement>('thead th[data-group]')].filter(shown).map(header => {
      const box = header.getBoundingClientRect();
      const cells = [...table.querySelectorAll<HTMLTableCellElement>(`tbody td[data-group="${header.dataset.group}"]`)];
      return {
        group: header.dataset.group,
        scope: header.getAttribute('scope'),
        inColumn: cells.length > 0 && cells.every(cell => {
          const cellBox = cell.getBoundingClientRect();
          return shown(cell) && cell.cellIndex === header.cellIndex &&
            Math.abs(cellBox.left - box.left) <= 1 && Math.abs(cellBox.right - box.right) <= 1;
        }),
      };
    });
  });
}

/** Min and Max sit side by side in the Reps cell, and nothing outside them is read aloud. */
function readRepsCell(row: Locator) {
  return row.locator('td[data-group="reps"]').evaluate(cell => {
    const fields = [...cell.querySelectorAll('[data-field]')];
    const [min, max] = fields.map(field => field.getBoundingClientRect());
    const spokenExtras: string[] = [];
    const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    for (let current = walker.nextNode(); current; current = walker.nextNode()) {
      const text = current.textContent?.trim();
      if (text && !current.parentElement?.closest('[data-field], [aria-hidden="true"]')) spokenExtras.push(text);
    }
    return {
      fields: fields.map(field => field.getAttribute('data-field')),
      sideBySide: !!min && !!max && min.right <= max.left + 0.5 && Math.abs(min.top - max.top) <= 1,
      spokenExtras,
    };
  });
}

/**
 * The catalog's longest muscle, movement and supporting-muscle values, by the
 * exercise that carries each one and its length. Measured on 2026-12-30 from the
 * catalog in e2e/fixtures/database.visual.seed.db (the catalog both seeds serve).
 * The lengths are asserted from /get_workout_plan, so a catalog that loses one of
 * these values fails here instead of passing on shorter text.
 */
const LONGEST_VALUES: [string, CatalogField, number][] = [
  ['Medicine Ball Chest Press Slam', 'advanced_isolated_muscles', 106],
  ['Dumbbell Guillotine Incline Bench Press', 'synergists', 29],
  [BENCH, 'stabilizers', 25],
  ['Band Crunch', 'primary_muscle_group', 17],
  ['Abductor Leg Raise Side Lying', 'secondary_muscle_group', 17],
  ['Kettlebell Gorilla Row', 'tertiary_muscle_group', 17],
  ['Assisted Bulgarian Split Squat', 'movement_subpattern', 16],
  ['Band Bayesian Curl', 'movement_pattern', 15],
];
/** The catalog's longest exercise name (78 characters). */
const LONGEST_NAME = 'Core Stability 5 Crosslateral Limb Raise Into Knee Elbow Tuck Push Up Position';
/** The widest numbers the server accepts on a row; it sets no upper bound on reps. */
const WIDEST_NUMBERS = { sets: 10, min_rep_range: 1000, max_rep_range: 1000, weight: 999.5, rir: 10, rpe: 9.5 };

/** Whether the table fits its region, measured at scrollLeft 0 in one browser task. */
function measurePlanFit(page: Page) {
  return page.locator('.plan-table-region').evaluate(region => {
    region.scrollLeft = 0;
    const shown = (node: Element) => node.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible';
    const fits = (inner: DOMRect, outer: DOMRect) => inner.left >= outer.left - 0.5 && inner.right <= outer.right + 0.5 &&
      inner.top >= outer.top - 0.5 && inner.bottom <= outer.bottom + 0.5;
    const textBoxes = (node: Element) => {
      const range = document.createRange();
      range.selectNodeContents(node);
      return [...range.getClientRects()].filter(box => box.width > 0 && box.height > 0);
    };
    const name = (node: Element) => [node.closest('tr')?.querySelector('.exercise-name')?.textContent?.trim(),
      node.closest('[data-label]')?.getAttribute('data-label'), node.textContent?.trim()].join(' / ');
    const left = region.getBoundingClientRect().left + region.clientLeft;
    const right = left + region.clientWidth;
    const insideRegion = (node: Element) => {
      const box = node.getBoundingClientRect();
      return box.width > 0 && box.left >= left - 0.5 && box.right <= right + 0.5;
    };
    const problems: string[] = [];
    const values = [...region.querySelectorAll('tbody .plan-group-value')].filter(shown);
    for (const value of values) {
      const item = value.closest('.plan-group-item');
      const cell = value.closest('td');
      const boxes = textBoxes(value);
      if (!item || !cell || !boxes.length ||
          boxes.some(box => !fits(box, item.getBoundingClientRect()) || !fits(box, cell.getBoundingClientRect()))) {
        problems.push('grouped value leaves its line or cell: ' + name(value));
      }
    }
    const numbers = [...region.querySelectorAll(
      'tbody :is([data-field="min_rep_range"], [data-field="max_rep_range"], [data-field="weight"], [data-field="rpe"]) .ui-field',
    )].filter(shown);
    for (const control of numbers) {
      const field = control.closest('[data-field]')!;
      const cell = control.closest('td')!;
      const boxes = textBoxes(control);
      if (!boxes.length || boxes.some(box => !fits(box, control.getBoundingClientRect()) ||
          !fits(box, field.getBoundingClientRect()) || !fits(box, cell.getBoundingClientRect()))) {
        problems.push('number leaves its control, field or cell: ' + name(control));
      }
      if (new Set(boxes.map(box => Math.round(box.top))).size > 1) problems.push('number wraps: ' + name(control));
    }
    const actions = region.querySelector('thead th[data-label="Actions"]');
    return {
      overflow: region.scrollWidth - region.clientWidth,
      actionsHeader: !!actions && shown(actions) && insideRegion(actions),
      removes: [...region.querySelectorAll('tbody [data-action="delete"]')].map(insideRegion),
      exerciseWidth: region.querySelector('thead th[data-label="Exercise"]')?.getBoundingClientRect().width ?? 0,
      groupValues: values.length,
      numbers: numbers.length,
      problems,
    };
  });
}

test.describe('Grouped desktop Plan table', () => {
  test('groups the columns into keyed, labelled lines and keeps the Reps names in both modes at 1440 px', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await addPlanRow(page.request, ROUTINE_A, CURL);
    const records = await planData(page.request);
    await loadPlan(page);
    await expect(planRows(page)).toHaveCount(2);

    for (const mode of ['simple', 'advanced'] as const) {
      await setPlanView(page, mode);
      expect(await visibleHeaders(page), `${mode}: visible headers in order`).toEqual(GROUPED_HEADERS[mode]);
      expect(await readGroupColumns(page), `${mode}: each group cell sits under its own column header`).toEqual(
        (mode === 'simple' ? ['muscles', 'reps'] : ['muscles', 'movement', 'reps', 'supporting'])
          .map(group => ({ group, scope: 'col', inColumn: true })),
      );
      for (const record of records) {
        const where = `${record.exercise} in ${mode}`;
        const text = UNGROUPED_TEXT[record.exercise];
        const row = planRow(page, record.id);
        const groups = await readGroupLines(row);
        expectGroupLines(groups.muscles, text[mode], 'muscles', where);
        await expect(row.locator('td[data-group="muscles"]'), `${where}: Muscles cell accessible name`)
          .toHaveAccessibleName(groupCellName(text[mode]));
        if (mode === 'advanced') {
          expectGroupLines(groups.movement, text.movement, 'movement', where);
          expectGroupLines(groups.supporting, text.supporting, 'supporting', where);
          await expect(row.locator('td[data-group="supporting"]'), `${where}: Supporting muscles cell accessible name`)
            .toHaveAccessibleName(groupCellName(text.supporting));
          await expect(row.locator('td[data-label="Utility"]')).toBeVisible();
        } else {
          expect(groups.movement ?? [], `${where}: no Movement lines in Simple`).toEqual([]);
          expect(groups.supporting ?? [], `${where}: no Supporting muscles lines in Simple`).toEqual([]);
          await expect(row.locator('td[data-group="movement"]')).toBeHidden();
          await expect(row.locator('td[data-group="supporting"]')).toBeHidden();
          await expect(row.locator('td[data-label="Utility"]')).toBeHidden();
          await expect(row.locator('[data-label="Tertiary Muscle"]')).toBeHidden();
        }

        for (const [field, label, value] of [
          ['min_rep_range', 'Min Rep', record.min_rep_range], ['max_rep_range', 'Max Rep', record.max_rep_range],
        ] as const) {
          const control = row.locator(`[data-field="${field}"]`);
          await expect(control, `${where}: ${label} shows the bare value`).toHaveText(String(value));
          await expect(control.getByRole('button'), `${where}: ${label} button name`)
            .toHaveAccessibleName(`Edit ${label}: ${value}`);
        }
        expect(await readRepsCell(row), `${where}: Min and Max side by side, separator not read aloud`).toEqual({
          fields: ['min_rep_range', 'max_rep_range'], sideBySide: true, spokenExtras: [],
        });
      }
    }
  });

  test('shows the ungrouped columns\' muscle text in each mode on first render and after each toggle', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await addPlanRow(page.request, ROUTINE_A, CURL);
    const records: CatalogRow[] = await planData(page.request);
    for (const record of records) {
      const raw = Object.fromEntries(Object.keys(UNGROUPED_TEXT[record.exercise].raw)
        .map(key => [key, record[key as keyof RawMuscles] ?? '']));
      expect(raw, `precondition: ${record.exercise} has the catalog muscles the ungrouped text was rendered from`)
        .toEqual(UNGROUPED_TEXT[record.exercise].raw);
    }
    const expectMuscleText = async (mode: ViewMode, moment: string) => {
      await expect(planViewToggle(page)).toHaveAttribute('data-view-mode', mode);
      for (const record of records) {
        const groups = await readGroupLines(planRow(page, record.id));
        const where = `${record.exercise}, ${mode} ${moment}`;
        expect(groups.muscles?.map(line => [line.label, line.value]), where)
          .toEqual(UNGROUPED_TEXT[record.exercise][mode]);
        expect(groups.muscles?.map(spokenLine), `${where}: full labels as read aloud`)
          .toEqual(UNGROUPED_TEXT[record.exercise][mode].map(([label, value]) => `${label}: ${value}`));
      }
    };

    await loadPlan(page);
    await expect(planRows(page)).toHaveCount(2);
    await expectMuscleText('simple', 'first render');
    await setPlanView(page, 'advanced');
    await expectMuscleText('advanced', 'after a toggle');
    await setPlanView(page, 'simple');
    await expectMuscleText('simple', 'after toggling back');

    // The chosen mode persists, so a reload renders Scientific first.
    await setPlanView(page, 'advanced');
    await loadPlan(page, true);
    await expect(planRows(page)).toHaveCount(2);
    await expect(page.getByTestId('exercise-table')).toHaveClass(/\btbl--view-advanced\b/);
    await expectMuscleText('advanced', 'first render');
    await setPlanView(page, 'simple');
    await expectMuscleText('simple', 'after a toggle from a Scientific first render');
  });

  // Each width runs twice: as #848 measured it, and with the Routine Review open (#871 criterion 32).
  // 1920 and 2560 px run a third time with the week preview open and a count at 7 (#885 criterion 35).
  for (const [viewport, reviewOpen, weekOpen] of [{ width: 1903, height: 1080 }, { width: 1920, height: 1080 }, { width: 2560, height: 1440 }]
    .flatMap(viewport => [[viewport, false, false], [viewport, true, false], [viewport, true, true]] as const)
    .filter(([viewport, , weekOpen]) => !weekOpen || viewport.width >= 1920)) {
    // 1903 px is 1920 px less a classic 17 px Windows page scrollbar, which headless Chromium hides.
    test(`fits the long-value Plan without sideways scrolling at ${viewport.width} px in both modes` +
      (weekOpen ? ' with the week preview open' : reviewOpen ? ' with the Routine Review open' : ''), async ({ page }) => {
      await page.setViewportSize(viewport);
      const exercises = [...new Set([...LONGEST_VALUES.map(([exercise]) => exercise), LONGEST_NAME])];
      for (const exercise of exercises) await addHistoricalPlanRow(page.request, ROUTINE_A, exercise, WIDEST_NUMBERS);
      const records: CatalogRow[] = await planData(page.request);
      expect(records.map(record => record.exercise).sort()).toEqual([...exercises].sort());
      for (const record of records) expect(record, record.exercise).toMatchObject(WIDEST_NUMBERS);
      for (const [exercise, field, length] of LONGEST_VALUES) {
        const carrier = records.find(record => record.exercise === exercise)!;
        expect(String(carrier[field] ?? '').length, `${exercise} carries the catalog's longest ${field}`).toBe(length);
        expect(Math.max(...records.map(record => String(record[field] ?? '').length)), `longest ${field} in the fixture`)
          .toBe(length);
      }

      await loadPlan(page);
      await expect(planRows(page)).toHaveCount(records.length);
      await page.evaluate(() => document.fonts.ready.then(() => undefined));
      // The week preview lives in the review on All; every row is in routine A, so the table is the same.
      if (weekOpen) await allTab(page).click();
      if (reviewOpen) await openReview(page);
      if (weekOpen) {
        await openWeekPreview(page);
        await setWeekCount(page, LABEL_A, 7);
      }
      for (const mode of ['simple', 'advanced'] as const) {
        await setPlanView(page, mode);
        if (weekOpen) {
          await expect(weekCount(page, LABEL_A)).toHaveValue('7');
          await expect(reviewRegion(page)).toContainText(`${LONGEST_NAME} · 70 sets (10 × 7 sessions`);
        }
        const fit = await measurePlanFit(page);
        const where = `${mode} at ${viewport.width} px` +
          (weekOpen ? ' with the week preview open' : reviewOpen ? ' with the review open' : '');
        const linesPerRow = mode === 'simple' ? 3 : 8;
        expect(fit.groupValues, `${where}: every grouped value was measured`).toBe(records.length * linesPerRow);
        expect(fit.numbers, `${where}: every Reps, Weight and RPE value was measured`).toBe(records.length * 4);
        expect.soft(fit.overflow, `${where}: the table region does not scroll sideways`).toBeLessThanOrEqual(1);
        expect.soft(fit.actionsHeader, `${where}: the Actions header is inside the region at scrollLeft 0`).toBe(true);
        expect.soft(fit.removes, `${where}: every Remove is inside the region at scrollLeft 0`)
          .toEqual(records.map(() => true));
        expect.soft(fit.problems, `${where}: values stay inside their own boxes`).toEqual([]);
        expect.soft(fit.exerciseWidth, `${where}: Exercise header width`).toBeGreaterThanOrEqual(220);
        if (reviewOpen) {
          await expect(reviewRegion(page)).toHaveAttribute('data-review-state', 'ready');
          expect.soft(await reviewRegion(page).evaluate(region => region.scrollWidth - region.clientWidth),
            `${where}: the review does not scroll sideways`).toBeLessThanOrEqual(1);
          expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth),
            `${where}: the page does not scroll sideways`).toBeLessThanOrEqual(0);
        }
      }
    });
  }

  test('the overflowing Scientific table scrolls right from the keyboard at 1440 px', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page);
    await expect(planRows(page)).toHaveCount(1);
    await setPlanView(page, 'advanced');
    const region = page.getByRole('region', { name: 'Workout plan exercises table' });
    const overflow = await region.evaluate(element => {
      element.scrollLeft = 0;
      return element.scrollWidth - element.clientWidth;
    });
    // If the table ever fits at 1440 px, move this test to a width where it overflows.
    expect(overflow, 'precondition: the populated Scientific table is wider than its region at 1440 px').toBeGreaterThan(0);
    await region.focus();
    await expect(region).toBeFocused();
    await page.keyboard.press('ArrowRight');
    await expect.poll(() => region.evaluate(element => element.scrollLeft), {
      message: 'ArrowRight scrolls the focused table region',
    }).toBeGreaterThan(0);
  });
});



test.describe('Motion acceptance · shared control hover and picker scroll', () => {
  test('formerly lifting picker Cancel stays still under a mouse and cancels', async ({ page }, info) => {
    await page.setViewportSize({ width: 1250, height: 900 });
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    const [record] = await planData(page.request);
    await loadPlan(page);
    await setDetails(page, record.id, true);
    await planRow(page, record.id).locator('.execution-style-cell .badge').click();
    const selector = '.execution-style-picker .btn-cancel-exec';
    const cancel = page.locator(selector);
    await expect(cancel).toHaveText('Cancel');
    await cancel.scrollIntoViewIfNeeded();
    await cancel.evaluate(async node => {
      await Promise.allSettled(node.closest('.execution-style-picker')!.getAnimations()
        .filter(animation => Number.isFinite(animation.effect?.getComputedTiming().endTime))
        .map(animation => animation.finished));
    });
    await armMotion(page, [selector]);
    await cancel.hover();
    const frames = await readMotion(page, info, 'formerly-lifting-control');
    await cancel.click();
    await expect(page.locator('.execution-style-picker')).toHaveCount(0);
    expect((await planData(page.request))[0].execution_style).toBe('standard');
    stationaryHover(frames, selector);
  });

  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    test('keyboard exercise choice scrolls the real offscreen listbox option · ' + reducedMotion, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion });
      await loadPlan(page);
      const trigger = page.locator('#exercise_button');
      const selector = '#exercise_button_popup';
      const popup = page.locator(selector);
      const list = popup.getByRole('listbox');
      const search = popup.getByRole('combobox');
      await trigger.press('Enter');
      await expect(list).toBeVisible();
      await expect(search).toBeFocused();
      const last = list.getByRole('option').last();
      const id = await last.getAttribute('id');
      const value = await last.getAttribute('data-value');
      expect(id).toBeTruthy();
      expect(value).toBeTruthy();
      expect(await popup.evaluate((node, id) => ({
        distance: node.scrollHeight - node.clientHeight,
        offscreen: document.getElementById(id!)!.getBoundingClientRect().top > node.getBoundingClientRect().bottom,
      }), id)).toMatchObject({ distance: expect.any(Number), offscreen: true });
      await armScroll(page, '#' + id, false, false, selector);
      await search.press('End');
      const call = await readScroll(page, info, 'last-real-picker-result');
      if (reducedMotion === 'reduce') expectInstantVertical(call, 'reduced exercise listbox jump');
      else expect(call.frames.some(frame => frame.top > call.before.top + 1), 'ordinary listbox scroll shows movement').toBe(true);
      await expect(search).toBeFocused();
      await expect(search).toHaveAttribute('aria-activedescendant', id!);
      await expect.poll(() => last.evaluate(node => node.getBoundingClientRect().bottom <=
        node.closest('.wpdd-popover')!.getBoundingClientRect().bottom)).toBe(true);
      await search.press('Enter');
      await expect(page.locator('#exercise')).toHaveValue(value!);
      await expectKeyboardPaint(trigger);
      await expect(list).toBeHidden();
    });
  }
});


test.describe('Motion acceptance · Execution Style footer held paint', () => {
  for (const theme of ['light', 'dark'] as const) {
    test('Cancel and Apply have held color on settled hover and keyboard focus · ' + theme, async ({ page }, info) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.emulateMedia({ reducedMotion: 'no-preference', colorScheme: theme });
      await page.addInitScript(value => localStorage.setItem('darkMode', String(value === 'dark')), theme);
      await addPlanRow(page.request, ROUTINE_A, BENCH);
      const [record] = await planData(page.request);
      await loadPlan(page);
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      await setPlanView(page, 'advanced');
      const badge = planRow(page, record.id).locator('.execution-style-cell .badge');
      const picker = page.locator('.execution-style-picker');
      const writes: object[] = [];
      page.on('request', request => {
        if (new URL(request.url()).pathname === '/api/execution_style' && request.method() === 'POST') {
          writes.push(request.postDataJSON());
        }
      });

      for (const action of ['Cancel', 'Apply'] as const) {
        await badge.click();
        await expect(picker).toBeVisible();
        const choice = picker.locator('label:has(input[value="amrap"])');
        await choice.click();
        await expect(choice.locator('input')).toBeChecked();
        const field = picker.getByRole('spinbutton');
        const selector = '.execution-style-picker ' + (action === 'Cancel' ? '.btn-cancel-exec' : '.btn-save-exec');
        const button = page.locator(selector);
        await expect(button).toBeEnabled();
        await field.press('Tab');
        if (action === 'Apply') await page.keyboard.press('Tab');
        await expectKeyboardPaint(button);
        await button.hover();
        await expectKeyboardPaint(button);
        expect(await button.evaluate(node => node.matches(':hover')), action + ' is really hovered').toBe(true);
        const settlePaint = () => button.evaluate(async node => {
          const finite = node.getAnimations().filter(animation =>
            Number.isFinite(animation.effect?.getComputedTiming().endTime));
          await Promise.allSettled(finite.map(animation => animation.finished));
        });
        await settlePaint();

        const point = await button.evaluate(node => {
          const { left, top, width, height } = node.getBoundingClientRect();
          const x = left + width / 2;
          const y = top + height / 2;
          return node.contains(document.elementFromPoint(x, y)) ? { x, y } : null;
        });
        const outside = await picker.locator('h6').evaluate(node => {
          const { left, top, width, height } = node.getBoundingClientRect();
          const x = left + width / 2;
          const y = top + height / 2;
          return node.contains(document.elementFromPoint(x, y)) ? { x, y } : null;
        });
        expect(point, action + ' is a native pointer target').not.toBeNull();
        expect(outside, 'picker heading is a safe native release target').not.toBeNull();
        await page.mouse.move(point!.x, point!.y);
        const read = await armMotionTrace(page, { button: selector, heading: '.execution-style-picker h6' });
        await nextMotionFrames(page);
        await page.mouse.down();
        let heldTrace;
        try {
          await nextMotionFrames(page);
          await nextMotionFrames(page);
          heldTrace = await read(false);
          await page.mouse.move(outside!.x, outside!.y);
        } finally {
          await page.mouse.up();
        }
        await nextMotionFrames(page);

        const trace = await read();
        await info.attach(theme + ' ' + action + ' held and outside release', {
          body: JSON.stringify(trace), contentType: 'application/json',
        });
        const down = trace.events.find(event => event.name === 'pointerdown' && event.matches.includes('button'));
        const release = trace.events.find(event => event.name === 'pointerup' && event.matches.includes('heading'));
        expect(down, action + ' receives trusted native pointerdown').toMatchObject({ trusted: true });
        expect(release, action + ' receives a trusted release outside its bounds').toMatchObject({ trusted: true });
        const before = trace.frames.filter(frame => frame.at < down!.at && frame.targets.button?.hit).at(-1)?.targets.button;
        const held = heldTrace.frames.filter(frame => frame.at >= down!.at);
        expect(before, action + ' has a settled hovered paint sample').toBeDefined();
        expect(held.length, action + ' has multiple real held frames').toBeGreaterThan(1);
        expect(held.every(frame => frame.targets.button?.active && frame.targets.button.hit),
          action + ' is active and hit-testable on every frame of the native hold').toBe(true);
        const pressed = targetPaint(held[0].targets.button!);
        expect.soft(pressed, theme + ' ' + action + ' first held frame changes foreground, fill or border')
          .not.toEqual(targetPaint(before!));
        expect.soft(held.map(frame => targetPaint(frame.targets.button!)),
          theme + ' ' + action + ' has stable paint from the first held frame').toEqual(held.map(() => pressed));
        const baseline = targetPosition(before!);
        const displacement = trace.frames.flatMap(frame => frame.targets.button ?
          targetPosition(frame.targets.button).map((edge, index) => Math.abs(edge - baseline[index])) : []);
        expect(Math.max(...displacement), action + ' keeps all four bounds stable').toBeLessThanOrEqual(0.25);
        expect(trace.events.filter(event => event.name === 'click' && event.matches.includes('button')),
          'a release outside never activates the footer control').toEqual([]);
        await expect(picker).toBeVisible();
        await expect(choice.locator('input')).toBeChecked();
        expect(writes).toEqual([]);
        expect((await planData(page.request)).find(row => row.id === record.id)?.execution_style).toBe('standard');

        if (action === 'Cancel') {
          await button.click();
          await expect(picker).toBeHidden();
          expect(writes, 'true Cancel makes no persisted change').toEqual([]);
          expect((await planData(page.request)).find(row => row.id === record.id)?.execution_style).toBe('standard');
        } else {
          const saved = motionResponse(page, '/api/execution_style');
          await button.click();
          const response = await saved;
          expect(response.ok()).toBe(true);
          expect((await response.json()).ok).toBe(true);
          await expectToast(page, /Execution style set to AMRAP/);
          await expect(picker).toBeHidden();
          expect(writes).toEqual([expect.objectContaining({ exercise_id: record.id, execution_style: 'amrap' })]);
          expect((await planData(page.request)).find(row => row.id === record.id)?.execution_style).toBe('amrap');
        }
      }
    });
  }
});

/*
 * Routine Review (#871): Plan v2 D6 and D8 in docs/training-advisor/PLANNING.md, with the
 * owner's C7 request contract. The All tab sends GET /api/routine_review; a routine tab sends
 * POST /api/routine_review with { routine } in its JSON body, so no URL carries a routine name.
 *
 * Real-data credits are asserted only for Bench Press and Weighted Pull Ups, which
 * E2E_REAL_DATA_EXERCISES in tests/test_routine_review_mappings.py pins across both catalogs.
 * Every other state comes from e2e/fixtures/routine-review-mocks.json, whose payloads
 * tests/test_routine_review_routes.py holds to a real review's key sets, types and consistency.
 */
const REVIEW_BENCH = 'Bench Press';
const REVIEW_PULL_UPS = 'Weighted Pull Ups';
// Each other's only same-muscle, same-equipment alternative, so the swap is deterministic
// (exercise-interactions.spec.ts). Their review credits are never asserted.
const SWAP_FROM = 'Machine Reverse Fly';
const SWAP_TO = 'Machine Overhand Row';
const MOCK_A = reviewMocks.routines.a;
const MOCK_B = reviewMocks.routines.b;
const ALL_ROUTINES = 'All routines, once each';
const INCOMPLETE = 'Incomplete review — the muscle totals leave out sets the app could not credit.';
const TWO_METHODS = 'Routine review gives full credit for direct work and half credit for indirect work. ' +
  'Volume targets uses a different counting method, so the totals can differ.';
// C7: a space and a non-ASCII letter, so its encoded forms differ from it; the ASCII token survives every encoding.
const URL_SENTINEL_ROUTINE = 'Wrenfield Ølstue Day';
const URL_SENTINEL_TOKEN = 'Wrenfield';
const REVIEW_FAILURE = {
  ok: false, status: 'error', message: 'Failed to build routine review',
  error: { code: 'INTERNAL_ERROR', message: 'Failed to build routine review' },
};

function reviewToggle(page: Page) {
  return page.locator('#routine-review-toggle');
}

function reviewRegion(page: Page) {
  return page.locator('#routine-review');
}

function isReviewUrl(url: URL) {
  return url.pathname === API_ENDPOINTS.ROUTINE_REVIEW;
}

function reviewBody(data: object) {
  return { ok: true, status: 'success', data };
}

/** The routine a review request names in its JSON body, or undefined for a GET or a body without one. */
function reviewedRoutine(request: Request): unknown {
  if (request.method() !== 'POST') return undefined;
  try {
    return (request.postDataJSON() as { routine?: unknown } | null)?.routine;
  } catch {
    return undefined;
  }
}

function reviewCall(request: Request) {
  return { method: request.method(), search: new URL(request.url()).search, routine: reviewedRoutine(request) };
}

/** Whole text only: "5 prescribed sets" must not match inside "15 prescribed sets", nor "1 set" inside "1 sets". */
function phrase(text: string) {
  return new RegExp('(?<![\\w.])' + escapeRegExp(text) + '(?!\\w)');
}

async function reviewHandled(page: Page) {
  return Number(await reviewRegion(page).getAttribute('data-review-handled'));
}

async function openReview(page: Page, state: 'ready' | 'empty' | 'error' = 'ready') {
  const toggle = reviewToggle(page);
  await expect(toggle).toHaveText('Review this routine');
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(reviewRegion(page)).toBeVisible();
  await expect(reviewRegion(page)).toHaveAttribute('data-review-state', state);
}

function collectReviewRequests(page: Page) {
  const requests: Request[] = [];
  page.on('request', request => {
    if (isReviewUrl(new URL(request.url()))) requests.push(request);
  });
  return requests;
}

async function mockReview(page: Page, data: object) {
  await page.route(isReviewUrl, route => route.fulfill({ json: reviewBody(data) }));
}

/** Hold the next review request until `release()`, then answer it with `respond` (the server by default). */
async function holdNextReview(page: Page, respond: (route: Route) => Promise<void> = route => route.continue()) {
  let open: () => void = () => {};
  const gate = new Promise<void>(resolve => { open = resolve; });
  const requests: Request[] = [];
  const endpoint = new URL(API_ENDPOINTS.ROUTINE_REVIEW, page.url());
  // A function matcher installs a wildcard interceptor. Keep static requests outside this one-shot route.
  const matcher = new RegExp('^' + escapeRegExp(endpoint.href) + '(?:\\?.*)?$');
  await page.route(matcher, async route => {
    requests.push(route.request());
    await gate;
    await respond(route);
  }, { times: 1 });
  return { release: () => open(), requests };
}

function readStorageKeys(page: Page) {
  return page.evaluate(() => {
    const keys = (storage: Storage) => Array.from({ length: storage.length }, (_, index) => storage.key(index) ?? '').sort();
    return { local: keys(localStorage), session: keys(sessionStorage) };
  });
}

function markSamePage(page: Page) {
  return page.evaluate(() => { (window as unknown as { routineReviewSamePage?: boolean }).routineReviewSamePage = true; });
}

function isSamePage(page: Page) {
  return page.evaluate(() => (window as unknown as { routineReviewSamePage?: boolean }).routineReviewSamePage === true);
}

async function editPlanSets(page: Page, id: number, sets: number) {
  const field = planRow(page, id).locator('[data-field="sets"]');
  await field.getByRole('button').click();
  const editor = field.getByRole('spinbutton');
  await editor.fill(String(sets));
  const update = page.waitForResponse(response => new URL(response.url()).pathname === API_ENDPOINTS.UPDATE_EXERCISE);
  await editor.press('Enter');
  expect((await update).ok()).toBe(true);
  await expect(field).toHaveText(String(sets));
}

async function savePlanExecutionStyle(page: Page, id: number, style: 'EMOM' | 'AMRAP' | 'Standard') {
  await planRow(page, id).locator('.execution-style-cell .badge').click();
  const picker = page.locator('.execution-style-picker');
  await picker.getByText(style, { exact: true }).click();
  const saved = page.waitForResponse(response => new URL(response.url()).pathname === '/api/execution_style' &&
    response.request().method() === 'POST');
  await picker.getByRole('button', { name: 'Apply' }).click();
  const response = await saved;
  expect(response.ok()).toBe(true);
  await expect(picker).toHaveCount(0);
  return response.request().postDataJSON() as { emom_rounds?: number };
}

async function fillExerciseForm(page: Page, exercise: string, sets: number, day: string) {
  expect((await chooseRoutineDay(page, day)).ok()).toBe(true);
  const estimates = page.waitForResponse(response => new URL(response.url()).pathname === '/api/user_profile/estimate');
  await page.locator('#exercise').selectOption(exercise, { force: true });
  expect((await estimates).ok()).toBe(true);
  await waitForWorkoutPlanReady(page);
  await page.locator('#sets').fill(String(sets));
}

async function submitThroughForm(page: Page, exercise: string, sets: number, day: string) {
  await fillExerciseForm(page, exercise, sets, day);
  const added = page.waitForResponse(response => new URL(response.url()).pathname === API_ENDPOINTS.ADD_EXERCISE);
  await page.locator('#add_exercise_btn').click();
  expect((await added).ok()).toBe(true);
}

async function addThroughForm(page: Page, exercise: string, sets: number, day = 'Workout A') {
  await submitThroughForm(page, exercise, sets, day);
  await expect(planRows(page).locator('.exercise-name').filter({ hasText: new RegExp('^' + escapeRegExp(exercise) + '$') }))
    .toHaveCount(1);
}

async function swapPlanRowTo(page: Page, id: number, replacement: string) {
  const swapped = page.waitForResponse(response => new URL(response.url()).pathname === API_ENDPOINTS.REPLACE_EXERCISE);
  await planRow(page, id).getByRole('button', { name: 'Swap exercise' }).click();
  const response = await swapped;
  expect(response.ok()).toBe(true);
  expect((await response.json()).data.new_exercise, 'precondition: the only same-muscle, same-equipment alternative')
    .toBe(replacement);
  await expect(planRow(page, id).locator('.exercise-name')).toHaveText(replacement);
}

async function removePlanRow(page: Page, id: number) {
  const removed = page.waitForResponse(response => new URL(response.url()).pathname === API_ENDPOINTS.REMOVE_EXERCISE);
  await planRow(page, id).getByRole('button', { name: 'Remove' }).click();
  expect((await removed).ok()).toBe(true);
  await expect(planRow(page, id)).toHaveCount(0);
}

async function clearPlanFromMore(page: Page) {
  await moreButton(page).click();
  await page.getByRole('menuitem', { name: 'Clear Plan' }).click();
  const dialog = page.getByRole('dialog', { name: 'Clear Workout Plan' });
  await expect(dialog).toBeVisible();
  const cleared = page.waitForResponse(response => new URL(response.url()).pathname === '/clear_workout_plan');
  await dialog.locator('#confirmClearPlanBtn').click();
  expect((await cleared).ok()).toBe(true);
  await expect(planRows(page)).toHaveCount(0);
}

/** Words a detail line states next to one muscle and no other listed muscle (criterion 9, D6 Exercise detail). */
function exclusiveRoleWords(panel: Locator, muscles: string[], words: string[]) {
  return panel.evaluate((root, { muscles, words }) => {
    const text = (node: Element) => node.textContent ?? '';
    const nodes = [root, ...root.querySelectorAll('*')];
    return Object.fromEntries(muscles.map(muscle => [muscle, words.filter(phrase => {
      const holders = nodes.filter(node => text(node).includes(muscle) && text(node).includes(phrase));
      const smallest = holders.filter(node => !holders.some(other => other !== node && node.contains(other)));
      return smallest.some(node => muscles.every(other => other === muscle || !text(node).includes(other)));
    })]));
  }, { muscles, words });
}

/*
 * Week preview (#885): Section 0 and Plan v2 in docs/training-advisor-week-preview/PLANNING.md.
 * The preview lives inside the Routine Review on All, behind its own button, and builds the week
 * in the browser from the All review the page already loaded, so a count change sends nothing (D1).
 * Controls are found by role and accessible name from the Interface wording table; the region,
 * heading and status line are #871's. The mocked states come from the week_example and
 * week_unassigned payloads, which tests/test_routine_review_routes.py rebuilds from their rows.
 */
const WEEK_EXAMPLE = reviewMocks.payloads.week_example;
const WEEK_UNASSIGNED = reviewMocks.payloads.week_unassigned;
// The payloads' routines; tests/test_routine_review_routes.py pins them.
const WEEK_A = 'Synthetic Routine A';
const WEEK_B = 'Synthetic Routine B';
const LABEL_A = 'GYM · Full Body · Workout A';
const LABEL_B = 'GYM · Full Body · Workout B';
const HOME_A = 'Home Workout - Full Body - Workout A';
const HOME_A_LABEL = 'Home Workout · Full Body · Workout A';
// The longest label the routine cascade can build (ROUTINE_CONFIG, static/js/modules/routine-cascade.js).
const WIDEST_ROUTINE = 'Home Workout - 6 Days Split - Workout A';
const WIDEST_LABEL = 'Home Workout · 6 Days Split · Workout A';
const PREVIEW_A_WEEK = 'Preview a week';
const WEEK_SCOPE = 'Week preview (not saved)';
const WEEK_PROMPT = "Choose this week's routines: set how many times you'll do each one.";
const UNASSIGNED = 'Unassigned';
// The entry for rows with no routine name; a routine named "Unassigned" reads as UNASSIGNED.
const UNASSIGNED_ENTRY = 'Unassigned (no routine name)';
const UNASSIGNED_DESCRIPTION = 'rows with no routine name';

function notCounted(sets: number) {
  return `${sets} sets not counted toward muscle credits — exercise mapping unavailable.`;
}

function weekToggle(page: Page) {
  return reviewRegion(page).getByRole('button', { name: PREVIEW_A_WEEK, exact: true });
}

/** Every count control, in the preview's order. */
function weekCounts(page: Page) {
  return reviewRegion(page).getByRole('spinbutton', { name: /^Times this week: / });
}

function weekCount(page: Page, label: string) {
  return reviewRegion(page).getByRole('spinbutton', { name: `Times this week: ${label}`, exact: true });
}

/** Type a count and commit it with Enter, which fires the number input's `change` in Chromium (D3). */
async function commitCount(input: Locator, count: number) {
  await input.fill(String(count));
  await input.press('Enter');
  await expect(input).toHaveValue(String(count));
}

async function setWeekCount(page: Page, label: string, count: number) {
  await commitCount(weekCount(page, label), count);
}

async function openWeekPreview(page: Page) {
  const toggle = weekToggle(page);
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(page.locator('#routine-review-heading')).toHaveAccessibleName(`Routine review: ${WEEK_SCOPE}`);
}

async function openAllReview(page: Page) {
  await allTab(page).click();
  await openReview(page);
  await expect(reviewRegion(page)).toContainText(ALL_ROUTINES);
}

async function expectWeekCounts(page: Page, expected: [label: string, value: string][]) {
  const counts = weekCounts(page);
  await expect(counts).toHaveCount(expected.length);
  for (const [index, [label, value]] of expected.entries()) {
    await expect(counts.nth(index), `count control ${index + 1}`).toHaveAccessibleName(`Times this week: ${label}`);
    await expect(counts.nth(index), label).toHaveValue(value);
  }
}

/** Each `shown` text as a whole phrase, and no `absent` text anywhere in the region. */
async function expectWeekText(page: Page, shown: string[], absent: string[] = []) {
  const region = reviewRegion(page);
  for (const text of shown) await expect(region, `shows "${text}"`).toContainText(phrase(text));
  for (const text of absent) await expect(region, `does not show "${text}"`).not.toContainText(text);
}

function readStorageEntries(page: Page) {
  return page.evaluate(() => {
    const entries = (storage: Storage) => Array.from({ length: storage.length }, (_, index) => storage.key(index) ?? '')
      .sort().map(key => [key, storage.getItem(key)]);
    return { local: entries(localStorage), session: entries(sessionStorage) };
  });
}

async function readCookies(page: Page) {
  return (await page.context().cookies())
    .map(({ name, value, domain, path }) => ({ name, value, domain, path }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

test.describe('Routine tab identity (#886)', () => {
  test('blank and reserved routine names each keep their own tab, label and rows', async ({ page }) => {
    const named = [ROUTINE_A, ROUTINE_B, 'Unknown', 'all', 'All', ' ALL ', UNASSIGNED];
    // The server cannot store a blank routine through /add_exercise, so the plan is mocked.
    const rows = ['', '   ', '\t', ...named].map((routine, index) => ({
      id: 9101 + index, routine, exercise: `Synthetic Exercise ${index + 1}`,
      sets: 3, min_rep_range: 6, max_rep_range: 10, rir: 2, weight: 50,
    }));
    const idsOf = (routine: string) => rows.filter(row => row.routine === routine).map(row => String(row.id));
    await page.route(url => url.pathname === API_ENDPOINTS.GET_WORKOUT_PLAN, route => route.fulfill({ json: { ok: true, data: rows } }));
    await page.goto(ROUTES.WORKOUT_PLAN);
    await expect(page.locator('#workout')).toHaveAttribute('data-plan-state', 'populated');

    const tabs = page.locator('#routine-tabs [role="tab"]');
    const selectedTabs = page.locator('#routine-tabs [role="tab"][aria-selected="true"]');
    const shownIds = () => planRows(page).evaluateAll(nodes => nodes.map(node => node.getAttribute('data-exercise-id') ?? ''));
    const comparable = (text: string) => text.replace(/\s+/g, ' ').trim().toLowerCase();

    // Part 1: what any reader of the page can see. It names no attribute that #886 added.
    const openingIds = await shownIds();
    await expect.soft(selectedTabs, 'exactly one tab is selected on load').toHaveCount(1);
    const labels = (await tabs.locator('.tab-label').allTextContents()).map(comparable);
    expect.soft(new Set(labels).size, `every tab reads differently: ${JSON.stringify(labels)}`).toBe(labels.length);
    const byRoutineTab: string[] = [];
    for (const [index, label] of labels.entries()) {
      const tab = tabs.nth(index);
      await tab.click();
      await expect.soft(selectedTabs, `tab ${index} "${label}": one tab is selected`).toHaveCount(1);
      const shown = await shownIds();
      expect.soft(String(shown.length), `tab ${index} "${label}": the table shows the tab's count`)
        .toBe((await tab.locator('.tab-count').textContent())?.trim());
      if (index > 0) byRoutineTab.push(...shown);
    }
    expect.soft(byRoutineTab.sort(), 'the routine tabs together show every plan row exactly once')
      .toEqual(rows.map(row => String(row.id)));

    // Part 2: the approved result.
    const order = await page.evaluate(names => names.sort((a, b) => a.trim().localeCompare(b.trim())), [...named]);
    expect(openingIds, 'the plan opens on the first named routine').toEqual(idsOf(order[0]));
    const strip = await page.locator('#routine-tabs').ariaSnapshot();
    const names = [...strip.matchAll(/- tab "(.*) (\d+)"/g)].map(([, name, count]) => [name, Number(count)] as const);
    expect(names[0], strip).toEqual(['All', rows.length]);
    expect(names.at(-1), strip).toEqual([UNASSIGNED_ENTRY, 3]);
    expect(names, strip).toHaveLength(named.length + 2);
    expect(new Set(names.map(([name]) => comparable(name))).size, `accessible names are distinct: ${strip}`).toBe(names.length);

    for (const routine of named) {
      await routineTab(page, routine).click();
      expect(await shownIds(), `"${routine}" shows its own row`).toEqual(idsOf(routine));
    }
    // #941: each render after a tab switch labels the rows with no routine name in their Routine cell.
    const routineCell = (row: { id: number }) => planRow(page, row.id).locator('td[data-label="Routine"]');
    const realUnassigned = routineCell(rows.find(row => row.routine === UNASSIGNED)!);
    await unassignedTab(page).click();
    expect(await shownIds()).toEqual(rows.slice(0, 3).map(row => String(row.id)));
    for (const row of rows.slice(0, 3)) await expect(routineCell(row)).toHaveText(UNASSIGNED_ENTRY);
    await allTab(page).click();
    expect(await shownIds()).toHaveLength(rows.length);
    for (const row of rows.slice(0, 3)) await expect(routineCell(row)).toHaveText(UNASSIGNED_ENTRY);
    await expect(realUnassigned).not.toContainText('(no routine name)');
    await expect(realUnassigned).toHaveText(UNASSIGNED);
  });
});

test.describe('Routine Review', () => {
  test('starts closed, sends nothing while closed, opens with one POST and starts collapsed after a reload', async ({ page }) => {
    // Criteria 19 and 36; D6 Markup and Persistence; the C7 request form.
    await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
    const [bench] = await planData(page.request);
    const requests = collectReviewRequests(page);
    const initialDrawer = page.waitForResponse(response => new URL(response.url()).pathname === '/api/volume_progress');
    await loadPlan(page);
    await waitForWorkoutPlanReady(page);
    expect((await initialDrawer).ok()).toBe(true);
    const toggle = reviewToggle(page);
    const region = reviewRegion(page);
    await expect(toggle).toHaveText('Review this routine');
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await expect(toggle).toHaveAttribute('aria-controls', 'routine-review');
    await expect(region).toBeHidden();
    await expect(region).toHaveAttribute('aria-labelledby', 'routine-review-heading');
    await expect(region).toHaveAttribute('data-review-state', 'closed');
    await expect(region).toHaveAttribute('data-review-handled', '0');

    // A tab click and a set edit while closed. The drawer refetches 150 ms after the edit's
    // event, so once its response is in, a closed review that reacted would have sent a request.
    await allTab(page).click();
    await routineTab(page, ROUTINE_A).click();
    const drawer = page.waitForResponse(response => new URL(response.url()).pathname === '/api/volume_progress');
    await editPlanSets(page, bench.id, 4);
    expect((await drawer).ok()).toBe(true);
    expect(requests.map(reviewCall), 'no review request while the review is closed').toEqual([]);

    const storage = await readStorageKeys(page);
    await openReview(page);
    expect(requests.map(reviewCall)).toEqual([{ method: 'POST', search: '', routine: ROUTINE_A }]);
    expect(requests[0].postDataJSON()).toEqual({ routine: ROUTINE_A });
    await expect(region).toContainText(phrase('4 prescribed sets'));
    expect(await readStorageKeys(page), 'opening the review stores nothing').toEqual(storage);

    const drawerAfterReload = page.waitForResponse(response => new URL(response.url()).pathname === '/api/volume_progress');
    await loadPlan(page, true);
    expect((await drawerAfterReload).ok()).toBe(true);
    await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'false');
    await expect(reviewRegion(page)).toBeHidden();
    await expect(reviewRegion(page)).toHaveAttribute('data-review-state', 'closed');
    await expect(reviewRegion(page)).toHaveAttribute('data-review-handled', '0');
    expect(requests, 'the reload sent no review request').toHaveLength(1);
    expect(await readStorageKeys(page), 'the reload finds no stored review state').toEqual(storage);
  });

  test('shows the real Bench Press credits, contribution rows and the two-methods line', async ({ page }) => {
    // Criterion 1 (real credits) and criterion 10's line; D6 Content and Exercise detail.
    await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
    const [bench] = await planData(page.request);
    await loadPlan(page);
    await openReview(page);
    const region = reviewRegion(page);
    for (const text of [
      '3 prescribed sets', 'Chest — 3 credits', 'Triceps — 1.5 credits',
      'Bench Press · 3 sets · direct · 3 credits', 'Bench Press · 3 sets · indirect · 1.5 credits', TWO_METHODS,
    ]) {
      await expect(region).toContainText(phrase(text));
    }
    await expect(region).not.toContainText(INCOMPLETE);
    await expect(region).not.toContainText('not counted toward muscle credits');
    const detail = region.getByRole('button', { name: 'Bench Press · 3 sets', exact: true });
    await expect(detail).toHaveAttribute('aria-expanded', 'false');
    await expect(detail).toHaveAttribute('aria-controls', `routine-review-exercise-${bench.id}`);
  });

  test('a populated review lists credits, lower bounds, uncounted sets, exclusions and formats', async ({ page }) => {
    // Criteria 1 (the not-counted line), 2, 7 and 8, from a mock.
    await addPlanRow(page.request, MOCK_A, REVIEW_BENCH);
    await mockReview(page, reviewMocks.payloads.populated);
    await loadPlan(page);
    await openReview(page);
    const region = reviewRegion(page);
    for (const text of [
      MOCK_A, '12 prescribed sets', INCOMPLETE,
      '2 sets not counted toward muscle credits — exercise mapping unavailable.',
      'Chest — 3 credits', 'Triceps — 1.5 credits', 'Latissimus-Dorsi — 4 credits', 'Middle-Traps — 3 credits',
      'Biceps — at least 2 credits', 'Forearms — credit unknown',
      'Synthetic Weighted Pulldown · 4 sets · indirect · 2 credits',
      'Synthetic Cable Row · 3 sets · role not yet reviewed',
      'Not counted: mobility or recovery', 'Not counted: format not supported', TWO_METHODS,
    ]) {
      await expect(region).toContainText(phrase(text));
    }
    // Criterion 7: only the muscles with an unknown contribution are marked.
    for (const muscle of ['Chest', 'Triceps', 'Latissimus-Dorsi', 'Middle-Traps']) {
      await expect(region).not.toContainText(`${muscle} — at least`);
      await expect(region).not.toContainText(`${muscle} — credit unknown`);
    }
    // Criterion 2: each excluded and unsupported row is listed with its sets or rounds.
    for (const [name, prescribed] of [
      ['Synthetic Hip Opener', '2 sets'], ['Synthetic Butterfly Stretch', '1 set'],
      ['Synthetic Burpee Ladder', 'EMOM · 10 rounds'], ['Synthetic Push-up Finisher', 'AMRAP · 3 sets'],
      ['Synthetic Legacy Dip', 'Unrecognized format · 3 sets'],
    ]) {
      const item = region.getByRole('listitem').filter({ hasText: name });
      await expect(item, `${name} is listed once`).toHaveCount(1);
      await expect(item).toContainText(phrase(prescribed));
      await expect(region.getByRole('button', { name: new RegExp('^' + escapeRegExp(name)) }), `${name} is not counted`)
        .toHaveCount(0);
    }
    for (const [id, name] of [
      [101, 'Synthetic Flat Press · 3 sets'], [102, 'Synthetic Unmapped Lunge · 2 sets'],
      [103, 'Synthetic Cable Row · 3 sets'], [104, 'Synthetic Weighted Pulldown · 4 sets'],
    ] as const) {
      const detail = region.getByRole('button', { name, exact: true });
      await expect(detail).toHaveAttribute('aria-expanded', 'false');
      await expect(detail).toHaveAttribute('aria-controls', `routine-review-exercise-${id}`);
    }
  });

  test('an exercise detail states each role in words and exactly one remainder line', async ({ page }) => {
    // Criterion 9 and the remainder line for both `remaining` values (A1), from a mock.
    await addPlanRow(page.request, MOCK_A, REVIEW_BENCH);
    await mockReview(page, reviewMocks.payloads.details);
    await loadPlan(page);
    await openReview(page);
    const region = reviewRegion(page);
    const remainder = (panel: Locator) => panel.getByText(/^All other muscles — /);
    const openDetail = async (name: string, id: number) => {
      const button = region.getByRole('button', { name, exact: true });
      await expect(button).toHaveAttribute('aria-controls', `routine-review-exercise-${id}`);
      await button.click();
      await expect(button).toHaveAttribute('aria-expanded', 'true');
      const panel = page.locator(`#routine-review-exercise-${id}`);
      await expect(panel).toBeVisible();
      return panel;
    };

    const incline = await openDetail('Synthetic Incline Press · 3 sets', 201);
    const roleWords = ['Direct — 1 credit per set', 'Indirect — 0.5 credit per set', 'Reviewed: no credit', 'Not yet reviewed'];
    await expect.poll(() => exclusiveRoleWords(incline, ['Chest', 'Triceps', 'Forearms', 'Rear-Shoulder'], roleWords), {
      message: 'each listed muscle shares a line with its own role words, and a reviewed zero reads differently from an unknown',
    }).toEqual({
      Chest: ['Direct — 1 credit per set'], Triceps: ['Indirect — 0.5 credit per set'],
      Forearms: ['Reviewed: no credit'], 'Rear-Shoulder': ['Not yet reviewed'],
    });
    await expect(remainder(incline)).toHaveCount(1);
    await expect(remainder(incline)).toHaveText('All other muscles — reviewed: no credit');

    const landmine = await openDetail('Synthetic Landmine Press · 2 sets', 202);
    await expect(remainder(landmine)).toHaveCount(1);
    await expect(remainder(landmine)).toHaveText('All other muscles — not yet reviewed');

    const lunge = await openDetail('Synthetic Unmapped Lunge · 2 sets', 203);
    await expect(lunge).toContainText('Exercise mapping unavailable.');
    await expect(remainder(lunge)).toHaveCount(0);

    // Open details stay open across an in-page refresh (D6).
    const handled = await reviewHandled(page);
    await page.evaluate(() => document.dispatchEvent(new CustomEvent('workout-plan:volume-affecting-change', {
      detail: { reason: 'e2e-routine-review-refresh' },
    })));
    await expect.poll(() => reviewHandled(page), { message: 'the refresh was handled' }).toBeGreaterThan(handled);
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    for (const name of ['Synthetic Incline Press · 3 sets', 'Synthetic Landmine Press · 2 sets', 'Synthetic Unmapped Lunge · 2 sets']) {
      await expect(region.getByRole('button', { name, exact: true })).toHaveAttribute('aria-expanded', 'true');
    }
    // D6 Focus: the last-clicked detail held focus inside the region, so the re-render returns it there.
    await expect(region.getByRole('button', { name: 'Synthetic Unmapped Lunge · 2 sets', exact: true })).toBeFocused();
  });

  test('a scope with no exercises shows the empty state, not an error', async ({ page }) => {
    // Criterion 15, from a mock; the real Clear Plan path is in the refresh test below.
    await addPlanRow(page.request, MOCK_A, REVIEW_BENCH);
    await mockReview(page, reviewMocks.payloads.empty);
    await loadPlan(page);
    await openReview(page, 'empty');
    const region = reviewRegion(page);
    await expect(region).toContainText('No exercises to review.');
    await expect(region).not.toContainText('Review unavailable');
    await expect(region.getByRole('button', { name: 'Retry', exact: true })).toHaveCount(0);
  });

  test('switching tabs changes the scope at once and labels All as all routines once each', async ({ page }) => {
    // Criterion 12; D6 Scope change. Each next response is held, so the scope line must change before it returns.
    await addPlanRow(page.request, MOCK_A, REVIEW_BENCH);
    await addPlanRow(page.request, MOCK_B, REVIEW_PULL_UPS, { sets: 4 });
    const requests = collectReviewRequests(page);
    await loadPlan(page);
    await routineTab(page, MOCK_A).click();
    await openReview(page);
    const region = reviewRegion(page);
    await expect(region).toContainText(MOCK_A);
    await expect(region).toContainText(phrase('Chest — 3 credits'));

    let previous = ['3 prescribed sets', 'Chest — 3 credits'];
    for (const [tab, label, settled] of [
      [MOCK_B, MOCK_B, ['4 prescribed sets', 'Biceps — 2 credits']],
      ['all', ALL_ROUTINES, ['7 prescribed sets', 'Chest — 3 credits', 'Biceps — 2 credits']],
    ] as const) {
      const gate = await holdNextReview(page);
      try {
        await (tab === 'all' ? allTab(page) : routineTab(page, tab)).click();
        await expect.poll(() => gate.requests.length, { message: `${label}: one review request is held` }).toBe(1);
        await expect(region).toHaveAttribute('data-review-state', 'loading');
        await expect(region).toContainText(label);
        await expect(region).toContainText('Loading review…');
        for (const text of previous) await expect(region, `${label}: the previous result is cleared`).not.toContainText(phrase(text));
      } finally {
        gate.release();
      }
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      for (const text of settled) await expect(region).toContainText(phrase(text));
      previous = [...settled];
    }
    expect(requests.map(reviewCall)).toEqual([
      { method: 'POST', search: '', routine: MOCK_A },
      { method: 'POST', search: '', routine: MOCK_B },
      { method: 'GET', search: '', routine: undefined },
    ]);
  });

  test('an open review refreshes in place after a set edit, an add and a swap', async ({ page }) => {
    // Criterion 16 (set edit, add, swap); D6 "same scope keeps the current result" and Updating….
    await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
    await addPlanRow(page.request, ROUTINE_A, SWAP_FROM);
    const rows = await planData(page.request);
    const bench = rows.find(row => row.exercise === REVIEW_BENCH)!;
    const fly = rows.find(row => row.exercise === SWAP_FROM)!;
    await loadPlan(page);
    await routineTab(page, ROUTINE_A).click();
    await markSamePage(page);
    await openReview(page);
    const region = reviewRegion(page);
    await expect(region).toContainText(phrase('6 prescribed sets'));
    await expect(region).toContainText(phrase('Chest — 3 credits'));

    const gate = await holdNextReview(page);
    try {
      await editPlanSets(page, bench.id, 4);
      await expect.poll(() => gate.requests.length, { message: 'the set edit sent a review request' }).toBe(1);
      await expect(region).toHaveAttribute('data-review-state', 'updating');
      await expect(region).toHaveAttribute('aria-busy', 'true');
      await expect(region).toContainText('Updating…');
      await expect(region, 'the current result stays visible while it updates').toContainText(phrase('6 prescribed sets'));
    } finally {
      gate.release();
    }
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(region).not.toHaveAttribute('aria-busy', 'true');
    for (const text of ['7 prescribed sets', 'Chest — 4 credits', 'Triceps — 2 credits']) {
      await expect(region).toContainText(phrase(text));
    }

    await addThroughForm(page, REVIEW_PULL_UPS, 4);
    await expect(region).toContainText(phrase('11 prescribed sets'));
    await expect(region).toContainText(phrase('Biceps — 2 credits'));
    await expect(region.getByRole('button', { name: `${REVIEW_PULL_UPS} · 4 sets`, exact: true })).toBeVisible();

    await swapPlanRowTo(page, fly.id, SWAP_TO);
    await expect(region.getByRole('button', { name: `${SWAP_TO} · 3 sets`, exact: true })).toBeVisible();
    await expect(region.getByRole('button', { name: `${SWAP_FROM} · 3 sets`, exact: true })).toHaveCount(0);
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'true');
    expect(await isSamePage(page), 'no page reload').toBe(true);
  });

  test('an execution-style change, a remove and Clear Plan update an open review', async ({ page }) => {
    // Criteria 5, 15 and 16 (execution style, remove, clear).
    await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
    await addPlanRow(page.request, ROUTINE_A, REVIEW_PULL_UPS, { sets: 4 });
    const rows = await planData(page.request);
    const bench = rows.find(row => row.exercise === REVIEW_BENCH)!;
    const pullUps = rows.find(row => row.exercise === REVIEW_PULL_UPS)!;
    await loadPlan(page);
    // The Execution Style badge is a Scientific-view column at this width.
    await setPlanView(page, 'advanced');
    await routineTab(page, ROUTINE_A).click();
    await markSamePage(page);
    await openReview(page);
    const region = reviewRegion(page);
    await expect(region).toContainText(phrase('7 prescribed sets'));
    await expect(region).toContainText(phrase('Chest — 3 credits'));

    const saved = await savePlanExecutionStyle(page, bench.id, 'EMOM');
    expect(saved.emom_rounds, 'precondition: the picker saved a round count').toEqual(expect.any(Number));
    await expect(region).toContainText(phrase('4 prescribed sets'));
    await expect(region).not.toContainText('Chest — ');
    await expect(region).toContainText('Not counted: format not supported');
    await expect(region.getByRole('listitem').filter({ hasText: REVIEW_BENCH })).toContainText(`EMOM · ${saved.emom_rounds} rounds`);
    await expect(region.getByRole('button', { name: `${REVIEW_BENCH} · 3 sets`, exact: true })).toHaveCount(0);

    await removePlanRow(page, pullUps.id);
    await expect(region.getByRole('button', { name: `${REVIEW_PULL_UPS} · 4 sets`, exact: true })).toHaveCount(0);
    await expect(region).not.toContainText('Biceps — ');
    await expect(region).toContainText(`EMOM · ${saved.emom_rounds} rounds`);
    await expect(region).toHaveAttribute('data-review-state', 'ready');

    await clearPlanFromMore(page);
    await expect(region).toHaveAttribute('data-review-state', 'empty');
    await expect(region).toContainText('No exercises to review.');
    await expect(region).not.toContainText('Review unavailable');
    await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'true');
    expect(await isSamePage(page), 'no page reload').toBe(true);
  });

  test('a late response for routine A never replaces the result for routine B', async ({ page }) => {
    // Criterion 17; D8 late-response technique. A's response is held and carries a visibly different body.
    await addPlanRow(page.request, MOCK_A, REVIEW_BENCH);
    await addPlanRow(page.request, MOCK_B, REVIEW_PULL_UPS, { sets: 4 });
    let releaseA: () => void = () => {};
    const heldA = new Promise<void>(resolve => { releaseA = resolve; });
    const requestsForA: Request[] = [];
    await page.route(isReviewUrl, async route => {
      const routine = reviewedRoutine(route.request());
      if (routine === MOCK_A) {
        requestsForA.push(route.request());
        await heldA;
        await route.fulfill({ json: reviewBody(reviewMocks.payloads.lateA) });
      } else if (routine === MOCK_B) {
        await route.fulfill({ json: reviewBody(reviewMocks.payloads.lateB) });
      } else {
        await route.continue();
      }
    });
    const region = reviewRegion(page);
    try {
      await loadPlan(page);
      await routineTab(page, MOCK_A).click();
      await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await reviewToggle(page).click();
      await expect.poll(() => requestsForA.length, { message: "A's request is held" }).toBe(1);
      await expect(region).toHaveAttribute('data-review-state', 'loading');
      await routineTab(page, MOCK_B).click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(phrase('6 prescribed sets'));
      const handled = await reviewHandled(page);
      const late = page.waitForResponse(response => response.request() === requestsForA[0]);
      releaseA();
      expect((await late).ok()).toBe(true);
      await expect.poll(() => reviewHandled(page), { message: "A's late response was handled" }).toBeGreaterThan(handled);
    } finally {
      releaseA();
    }
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(region).toContainText(MOCK_B);
    await expect(region).toContainText(phrase('6 prescribed sets'));
    await expect(region.getByRole('button', { name: 'Synthetic Fresh Marker Row · 6 sets', exact: true })).toBeVisible();
    await expect(region).not.toContainText('Synthetic Stale Marker Press');
    await expect(region).not.toContainText(phrase('9 prescribed sets'));
  });

  test('an earlier response for routine A never replaces the result that includes a newer edit', async ({ page }) => {
    // Criterion 18: the opening request is held and answered with a visibly different body
    // after the set edit's own request has rendered the real result.
    await addPlanRow(page.request, MOCK_A, REVIEW_BENCH);
    const [bench] = await planData(page.request);
    await loadPlan(page);
    const gate = await holdNextReview(page, route => route.fulfill({ json: reviewBody(reviewMocks.payloads.lateA) }));
    const region = reviewRegion(page);
    try {
      await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await reviewToggle(page).click();
      await expect.poll(() => gate.requests.length, { message: 'the opening request is held' }).toBe(1);
      await expect(region).toHaveAttribute('data-review-state', 'loading');
      await editPlanSets(page, bench.id, 4);
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(phrase('4 prescribed sets'));
      await expect(region).toContainText(phrase('Chest — 4 credits'));
      const handled = await reviewHandled(page);
      const earlier = page.waitForResponse(response => response.request() === gate.requests[0]);
      gate.release();
      expect((await earlier).ok()).toBe(true);
      await expect.poll(() => reviewHandled(page), { message: 'the earlier response was handled' }).toBeGreaterThan(handled);
    } finally {
      gate.release();
    }
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(region).toContainText(phrase('4 prescribed sets'));
    await expect(region).toContainText(phrase('Chest — 4 credits'));
    await expect(region).not.toContainText('Synthetic Stale Marker Press');
    await expect(region).not.toContainText(phrase('9 prescribed sets'));
  });

  test('no request URL carries the routine name while the review is used', async ({ page }) => {
    // C7: select a synthetic routine's tab, open the review, switch to All and back, refresh in place.
    await addPlanRow(page.request, URL_SENTINEL_ROUTINE, REVIEW_BENCH);
    await addPlanRow(page.request, 'Aster Review Day', REVIEW_PULL_UPS, { sets: 4 });
    const sentinelRow = (await planData(page.request)).find(row => row.routine === URL_SENTINEL_ROUTINE)!;
    await loadPlan(page);
    const sent: Request[] = [];
    page.on('request', request => sent.push(request));
    const region = reviewRegion(page);

    await routineTab(page, URL_SENTINEL_ROUTINE).click();
    await openReview(page);
    await expect(region).toContainText(URL_SENTINEL_ROUTINE);
    await expect(region).toContainText(phrase('3 prescribed sets'));
    await allTab(page).click();
    await expect(region).toContainText(ALL_ROUTINES);
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(region).toContainText(phrase('7 prescribed sets'));
    await routineTab(page, URL_SENTINEL_ROUTINE).click();
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    await expect(region).toContainText(phrase('3 prescribed sets'));
    await editPlanSets(page, sentinelRow.id, 4);
    await expect(region).toContainText(phrase('4 prescribed sets'));
    await expect(region).toHaveAttribute('data-review-state', 'ready');

    const reviews = sent.filter(request => isReviewUrl(new URL(request.url())));
    const posts = reviews.filter(request => request.method() === 'POST');
    const gets = reviews.filter(request => request.method() === 'GET');
    expect(reviews.length - posts.length - gets.length, 'review requests are GET or POST only').toBe(0);
    expect(posts.length, 'opening, returning to the routine and the set edit each send a POST').toBeGreaterThanOrEqual(3);
    expect(gets.length, 'the All tab sends a GET').toBeGreaterThanOrEqual(1);
    for (const post of posts) {
      expect(new URL(post.url()).search, 'a routine review POST has no query string').toBe('');
      expect(post.postDataJSON(), 'a routine review POST names the routine in its body').toEqual({ routine: URL_SENTINEL_ROUTINE });
    }
    for (const get of gets) {
      expect(new URL(get.url()).search, 'the All review GET has no query string').toBe('');
    }
    expect(sent.map(request => request.method() + ' ' + request.url())
      .filter(url => carriesRoutine(url, [URL_SENTINEL_ROUTINE], [URL_SENTINEL_TOKEN])),
    'request URLs that carry the routine name').toEqual([]);
  });

  test.describe('week preview', () => {
    test.describe('count continuity', () => {
      // Capture the actual server result now, but let the browser see it only after later requests.
      async function delayReply(page: Page, path: string, start: () => Promise<void>) {
        const held = await holdNextRoute(page, '**' + path);
        await start();
        const route = await held.next;
        const response = await route.fetch();
        expect(response.ok()).toBe(true);
        return () => route.fulfill({ response });
      }

      async function startPreview(page: Page, closed: boolean, label = LABEL_A, includeB = false) {
        await openAllReview(page);
        await openWeekPreview(page);
        await setWeekCount(page, label, 2);
        if (includeB) await setWeekCount(page, LABEL_B, 1);
        if (closed) await reviewToggle(page).click();
        const requests = collectReviewRequests(page);
        return async () => {
          // Drain all released requests, including earlier reads whose responses arrived last.
          await page.waitForLoadState('networkidle');
          if (closed) {
            expect(requests, 'closed review made no preview request').toHaveLength(0);
            await openReview(page);
          }
          await expect(reviewRegion(page)).toHaveAttribute('data-review-state', 'ready');
        };
      }

      async function generate(page: Page, overwrite: boolean, days = '1') {
        await moreButton(page).click();
        await page.locator('#generate-plan-btn').click();
        const modal = page.locator('#generatePlanModal');
        await modal.locator('#gen-training-days').selectOption(days);
        await modal.locator('#gen-overwrite').setChecked(overwrite);
        const generated = page.waitForResponse('**/generate_starter_plan');
        await modal.locator('#generatePlanSubmit').click();
        expect((await generated).ok()).toBe(true);
        await expect(modal).toBeHidden();
      }

      for (const timing of ['delayed removal reply', 'delayed add request', 'settled removal reply']) {
        for (const continuous of [true, false]) {
          test(`T64: ${timing}, second tab removes the curl ${continuous ? 'after' : 'before'} the insert`, async ({ page, context }) => {
            await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
            const [original] = await planData(page.request);
            await loadPlan(page);
            const finish = await startPreview(page, false);
            const table = await holdRequest(page, '**/get_workout_plan', 'GET');
            const review = await holdRequest(page, '**/api/routine_review', 'GET');
            const other = await context.newPage();
            let releaseRemove: (() => Promise<void>) | undefined;
            let pendingAdd: Route | undefined;
            try {
              await submitThroughForm(page, 'Barbell Curl', 2, 'Workout A');
              if (timing === 'delayed add request') {
                await fillExerciseForm(page, REVIEW_PULL_UPS, 4, 'Workout A');
                const held = await holdNextRoute(page, '**/add_exercise');
                await page.locator('#add_exercise_btn').click();
                pendingAdd = await held.next;
              }
              const removeBench = () => planRow(page, original.id).getByRole('button', { name: 'Remove' }).click();
              if (timing === 'settled removal reply') {
                const removed = page.waitForResponse('**/remove_exercise');
                await removeBench();
                expect((await removed).ok()).toBe(true);
                await expect.poll(table.count).toBe(2);
              } else {
                releaseRemove = await delayReply(page, API_ENDPOINTS.REMOVE_EXERCISE, removeBench);
              }
              const [curl] = await planData(page.request);
              expect(curl.exercise).toBe('Barbell Curl');
              await loadPlan(other);
              if (!continuous) {
                await removePlanRow(other, curl.id);
                expect(await planData(page.request)).toHaveLength(0);
              }
              if (pendingAdd) {
                const added = page.waitForResponse('**/add_exercise');
                await pendingAdd.continue();
                pendingAdd = undefined;
                expect((await added).ok()).toBe(true);
              } else {
                await submitThroughForm(page, REVIEW_PULL_UPS, 4, 'Workout A');
              }
              if (continuous) {
                expect(await planData(page.request)).toHaveLength(2);
                await removePlanRow(other, curl.id);
              }
            } finally {
              if (pendingAdd) await pendingAdd.continue();
              if (releaseRemove) await releaseRemove();
              table.release();
              review.release();
              await other.close();
            }
            await finish();
            expect(await planData(page.request)).toMatchObject([{ routine: ROUTINE_A, exercise: REVIEW_PULL_UPS, sets: 4 }]);
            const checkPreview = async () => {
              await expectWeekCounts(page, [[LABEL_A, continuous ? '2' : '0']]);
              await expectWeekText(page, [continuous ? '8 prescribed sets' : WEEK_PROMPT],
                [continuous ? WEEK_PROMPT : '8 prescribed sets']);
            };
            await checkPreview();
            await reviewToggle(page).click();
            await openReview(page);
            await checkPreview();
          });
        }
      }

      for (const order of ['add then remove', 'remove then add']) {
        test(`T63: a second tab replaces the confirmed row before refresh, ${order}`, async ({ page, context }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          const [original] = await planData(page.request);
          await loadPlan(page);
          const finish = await startPreview(page, false);
          const table = await holdRequest(page, '**/get_workout_plan', 'GET');
          const review = await holdRequest(page, '**/api/routine_review', 'GET');
          const other = await context.newPage();
          try {
            await submitThroughForm(page, 'Barbell Curl', 2, 'Workout A');
            const removed = page.waitForResponse('**/remove_exercise');
            await planRow(page, original.id).getByRole('button', { name: 'Remove' }).click();
            expect((await removed).ok()).toBe(true);
            await expect.poll(table.count).toBe(2);
            await expect(weekCount(page, LABEL_A)).toHaveValue('2');
            const [replacement] = await planData(page.request);
            expect(replacement.exercise).toBe('Barbell Curl');

            await loadPlan(other);
            if (order === 'add then remove') {
              await addThroughForm(other, REVIEW_PULL_UPS, 4);
              await expect(planRows(other)).toHaveCount(2);
              await removePlanRow(other, replacement.id);
            } else {
              await removePlanRow(other, replacement.id);
              await expect(planRows(other)).toHaveCount(0);
              await addThroughForm(other, REVIEW_PULL_UPS, 4);
            }
          } finally {
            table.release();
            review.release();
            await other.close();
          }
          await finish();
          await expect(planRows(page).locator('.exercise-name')).toHaveText(REVIEW_PULL_UPS);
          await expectWeekCounts(page, [[LABEL_A, '0']]);
          await expectWeekText(page, [WEEK_PROMPT]);
        });
      }

      for (const order of ['before', 'after']) {
        test(`T52: a second tab adds a row ${order} this tab removes the last row it knows`, async ({ page, context }) => {
          const before = order === 'before';
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          const [original] = await planData(page.request);
          await loadPlan(page);
          const finish = await startPreview(page, false);
          const table = await holdRequest(page, '**/get_workout_plan', 'GET');
          const review = await holdRequest(page, '**/api/routine_review', 'GET');
          const other = await context.newPage();
          const handled = await reviewHandled(page);
          let remainingIds: unknown;
          try {
            await loadPlan(other);
            if (before) await addThroughForm(other, REVIEW_PULL_UPS, 4);
            const removed = page.waitForResponse('**/remove_exercise');
            await planRow(page, original.id).getByRole('button', { name: 'Remove' }).click();
            const response = await removed;
            expect(response.ok()).toBe(true);
            remainingIds = (await response.json()).data?.remaining_ids;
            // Both follow-up reads are held, so this tab has seen neither the added row nor an empty plan.
            await expect.poll(table.count).toBe(1);
            await expect.poll(review.count).toBeGreaterThan(0);
            if (!before) {
              expect(await planData(page.request)).toHaveLength(0);
              await addThroughForm(other, REVIEW_PULL_UPS, 4);
            }
            expect(await cachedPlanIds(page)).toEqual([original.id]);
          } finally {
            table.release();
            review.release();
            await other.close();
          }
          await expect.poll(() => reviewHandled(page)).toBeGreaterThan(handled);
          await finish();
          const plan = await planData(page.request);
          expect(plan).toMatchObject([{ routine: ROUTINE_A, exercise: REVIEW_PULL_UPS, sets: 4 }]);
          await expect(planRows(page).locator('.exercise-name')).toHaveText(REVIEW_PULL_UPS);
          await expectWeekCounts(page, [[LABEL_A, before ? '2' : '0']]);
          await expectWeekText(page, [before ? '8 prescribed sets' : WEEK_PROMPT],
            [before ? WEEK_PROMPT : '8 prescribed sets']);
          expect(remainingIds, 'rows left in the routine when the removal committed').toEqual(before ? [plan[0].id] : []);
        });
      }

      test.describe('a removal whose reply is lost (#905)', () => {
        test.use({
          consoleAllowlist: { expected: [
            {
              match: 'Failed to load resource: net::ERR_CONNECTION_RESET',
              reason: 'Chromium reports the deliberately dropped reply to /remove_exercise',
            },
            {
              match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/remove_exercise, method: POST, error: Object\}$/,
              reason: 'fetch-wrapper.js reports the dropped reply to /remove_exercise',
            },
            {
              match: /^Error removing exercise: \{code: NETWORK_ERROR, message: Failed to fetch, requestId: req_\d+_[a-z0-9]+\}$/,
              reason: 'exercises.js reports the removal whose outcome could not be established',
            },
          ] },
        });

        // The server commits the removal, but the connection drops before its reply.
        // Without its edit id the server keeps no receipt, as after a restart.
        async function removeAndLoseReply(page: Page, id: number, { receipt = true } = {}) {
          const posts: string[] = [];
          page.on('request', request => {
            if (new URL(request.url()).pathname === API_ENDPOINTS.REMOVE_EXERCISE) posts.push(request.url());
          });
          const held = await holdNextRoute(page, '**' + API_ENDPOINTS.REMOVE_EXERCISE);
          await planRow(page, id).getByRole('button', { name: 'Remove' }).click();
          const route = await held.next;
          const headers = await route.request().allHeaders();
          expect(headers['x-plan-edit-id']).toMatch(/^[0-9a-f]{32}$/);
          if (!receipt) delete headers['x-plan-edit-id'];
          expect((await route.fetch({ headers })).ok()).toBe(true);
          return { posts, drop: () => route.abort('connectionreset') };
        }

        for (const receipt of [true, false]) {
          const outcome = receipt ? 'keeps the count from its receipt' : 'resets the count without a receipt';
          test(`T69: a row added before the lost removal ${outcome}`, async ({ page }) => {
            await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
            const [original] = await planData(page.request);
            await loadPlan(page);
            const finish = await startPreview(page, false);
            const table = await holdRequest(page, '**/get_workout_plan', 'GET');
            const review = await holdRequest(page, '**/api/routine_review', 'GET');
            let posts: string[] = [];
            try {
              await submitThroughForm(page, 'Barbell Curl', 2, 'Workout A');
              const removal = await removeAndLoseReply(page, original.id, { receipt });
              posts = removal.posts;
              await removal.drop();
              await expectToast(page, receipt ? 'Exercise removed successfully' : 'Unable to remove exercise');
            } finally {
              table.release();
              review.release();
            }
            if (!receipt) await page.evaluate(() => (window as unknown as PlanReads).fetchWorkoutPlan());
            await finish();
            await expect(planRows(page).locator('.exercise-name')).toHaveText('Barbell Curl');
            await expectWeekCounts(page, [[LABEL_A, receipt ? '2' : '0']]);
            await expectWeekText(page, [receipt ? '4 prescribed sets' : WEEK_PROMPT]);
            expect(posts, 'the removal is never sent again').toHaveLength(1);
          });
        }

        for (const order of ['before', 'after']) {
          test(`T70: a second tab adds a row ${order} the lost removal of the last row this tab knows`, async ({ page, context }) => {
            const before = order === 'before';
            await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
            const [original] = await planData(page.request);
            await loadPlan(page);
            const finish = await startPreview(page, false);
            const other = await context.newPage();
            let posts: string[] = [];
            try {
              await loadPlan(other);
              if (before) await addThroughForm(other, REVIEW_PULL_UPS, 4);
              const removal = await removeAndLoseReply(page, original.id);
              posts = removal.posts;
              if (!before) {
                expect(await planData(page.request)).toHaveLength(0);
                await addThroughForm(other, REVIEW_PULL_UPS, 4);
              }
              expect(await cachedPlanIds(page)).toEqual([original.id]);
              await removal.drop();
              await expectToast(page, 'Exercise removed successfully');
            } finally {
              await other.close();
            }
            await expect(planRows(page).locator('.exercise-name')).toHaveText(REVIEW_PULL_UPS);
            await finish();
            await expectWeekCounts(page, [[LABEL_A, before ? '2' : '0']]);
            await expectWeekText(page, [before ? '8 prescribed sets' : WEEK_PROMPT],
              [before ? WEEK_PROMPT : '8 prescribed sets']);
            expect(posts, 'the removal is never sent again').toHaveLength(1);
          });
        }
      });

      test.describe('a request that gets no reply (#909)', () => {
        const READ_TIMEOUT = 'The app did not reply in time. Reload the page to try again.';
        const WRITE_TIMEOUT = 'The app did not reply in time. Reload the page to check the current data before trying again.';
        const STARTER_UNCONFIRMED =
          'Could not confirm whether the Starter Plan was saved. Reload the page and check your plan first.';
        // Chromium shortens a longer console string, so the allowlist entry below needs the whole text.
        const PLAN_PAUSED = 'An earlier plan change got no reply. Reload the page to check your plan before making this change.';
        const requestId = 'req_\\d+_[a-z0-9]+';
        const finalError = (path: string, method: string) => ({
          match: new RegExp(`^\\[${requestId}\\] API Error \\(final\\): \\{url: ${escapeRegExp(path)}, method: ${method}, error: Object\\}$`),
          reason: `fetch-wrapper.js reports the request to ${path} that got no reply`,
        });
        const callerError = (prefix: string, message: string, timedOut = true) => ({
          match: new RegExp(`^${prefix}: \\{code: NETWORK_ERROR, message: ${escapeRegExp(message)}, requestId: ${requestId}` +
            `${timedOut ? ', timedOut: true' : ''}\\}$`),
          reason: 'the caller reports the request whose outcome could not be established',
        });
        test.use({
          consoleAllowlist: { expected: [
            finalError(API_ENDPOINTS.ADD_EXERCISE, 'POST'),
            finalError(API_ENDPOINTS.GET_WORKOUT_PLAN, 'GET'),
            finalError('/generate_starter_plan', 'POST'),
            finalError(API_ENDPOINTS.REMOVE_EXERCISE, 'POST'),
            callerError('Error adding exercise', WRITE_TIMEOUT),
            callerError('Error loading workout plan', READ_TIMEOUT),
            callerError('Error generating plan', WRITE_TIMEOUT),
            callerError('Error removing exercise', WRITE_TIMEOUT),
            callerError('Error adding exercise', 'Failed to fetch', false),
            {
              match: new RegExp(`^Error adding exercise: \\{code: PLAN_EDIT_PAUSED, message: ${escapeRegExp(PLAN_PAUSED)}\\}$`),
              reason: 'workout-plan-add-exercise.js reports the edit refused behind the unconfirmed Starter Plan',
            },
            {
              match: 'Failed to load resource: net::ERR_CONNECTION_RESET',
              reason: 'Chromium reports the deliberately dropped request to /add_exercise',
            },
          ] },
        });

        // Only the page's timers jump. Requests, the server and Playwright's own waits stay real.
        async function loadPlanWithClock(page: Page) {
          await page.clock.install();
          await loadPlan(page);
        }

        function sentTo(page: Page, path: string, method: string) {
          const sent: string[] = [];
          page.on('request', request => {
            const { pathname } = new URL(request.url());
            if (pathname.startsWith(path) && request.method() === method) sent.push(pathname);
          });
          return sent;
        }

        // Keep the first matching request unanswered. The route stays installed, because Playwright
        // stops intercepting, and so releases a held request, when the last page route expires.
        async function withhold(page: Page, path: string, method: string) {
          let capture!: (route: Route) => void;
          const next = new Promise<Route>(resolve => { capture = resolve; });
          let taken = false;
          await page.route('**' + path, route => {
            if (taken || route.request().method() !== method) return route.fallback();
            taken = true;
            capture(route);
          });
          return { next };
        }

        // The request is 30 seconds old at the first check and 46 at the second, on the page's clock.
        async function crossDeadline(page: Page, pending: () => Promise<void>, expired: () => Promise<void>) {
          const toast = page.locator(SELECTORS.TOAST_BODY);
          await test.step('before the deadline the request is still pending', async () => {
            await page.clock.fastForward(30_000);
            await pending();
            await expect(toast).not.toContainText('did not reply in time');
            await expect(toast).not.toContainText('Could not confirm');
          });
          await test.step('after the deadline the caller reports it', async () => {
            await page.clock.fastForward(16_000);
            await expired();
          });
        }

        test('a plan edit with no reply ends Updating… and the next edit settles', async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await loadPlanWithClock(page);
          const finish = await startPreview(page, false);
          const posts = sentTo(page, API_ENDPOINTS.ADD_EXERCISE, 'POST');
          const region = reviewRegion(page);
          const add = page.locator('#add_exercise_btn');
          await fillExerciseForm(page, 'Barbell Curl', 2, 'Workout A');
          const held = await withhold(page, API_ENDPOINTS.ADD_EXERCISE, 'POST');
          await add.click();
          const route = await held.next;
          try {
            await crossDeadline(page, async () => {
              await expect(region).toHaveAttribute('data-review-state', 'updating');
              await expect(region).toContainText('Updating…');
              await expect(add).toBeDisabled();
            }, async () => {
              await expectToast(page, WRITE_TIMEOUT);
              await expect(region).toHaveAttribute('data-review-state', 'ready');
              await expect(region).not.toContainText('Updating…');
              await expect(add).toBeEnabled();
            });
          } finally {
            await route.abort().catch(() => {});
          }
          expect(posts, 'the edit is sent once').toHaveLength(1);
          expect(await planData(page.request), 'the held edit never reached the server').toHaveLength(1);
          await expectWeekCounts(page, [[LABEL_A, '2']]);

          await submitThroughForm(page, REVIEW_PULL_UPS, 4, 'Workout A');
          await finish();
          await expect(planRows(page)).toHaveCount(2);
          await expectWeekCounts(page, [[LABEL_A, '2']]);
          await expectWeekText(page, ['14 prescribed sets']);
          expect(posts, 'only the new edit is sent').toHaveLength(2);
        });

        test('a dropped connection fails at once with its own message, not as a missing reply', async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await loadPlanWithClock(page);
          const posts = sentTo(page, API_ENDPOINTS.ADD_EXERCISE, 'POST');
          await fillExerciseForm(page, 'Barbell Curl', 2, 'Workout A');
          const held = await withhold(page, API_ENDPOINTS.ADD_EXERCISE, 'POST');
          await page.locator('#add_exercise_btn').click();
          await (await held.next).abort('connectionreset');
          await expectToast(page, 'Failed to fetch');
          await expect(page.locator(SELECTORS.TOAST_BODY)).not.toContainText('did not reply in time');
          expect(posts).toHaveLength(1);
          expect(await planData(page.request)).toHaveLength(1);
        });

        test('a plan read with no reply ends loading, is not retried and the next read renders', async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await loadPlanWithClock(page);
          const reads = sentTo(page, API_ENDPOINTS.GET_WORKOUT_PLAN, 'GET');
          const loading = page.locator('#global-loading-indicator');
          const held = await withhold(page, API_ENDPOINTS.GET_WORKOUT_PLAN, 'GET');
          await startPlanRead(page);
          const route = await held.next;
          try {
            await crossDeadline(page, async () => {
              await expect(loading).toHaveClass(/\bactive\b/);
            }, async () => {
              await expectToast(page, READ_TIMEOUT);
              await expect(loading).not.toHaveClass(/\bactive\b/);
              await finishPlanRead(page);
            });
            // A GET has two retries left, and their delays have long passed.
            await page.clock.fastForward(10_000);
          } finally {
            await route.abort().catch(() => {});
          }
          expect(reads, 'no retry starts after the deadline').toHaveLength(1);
          await expect(planRows(page).locator('.exercise-name')).toHaveText(REVIEW_BENCH);

          await addPlanRow(page.request, ROUTINE_A, REVIEW_PULL_UPS, { sets: 4 });
          await page.evaluate(() => (window as unknown as PlanReads).fetchWorkoutPlan());
          await expect(planRows(page).locator('.exercise-name')).toHaveText([REVIEW_BENCH, REVIEW_PULL_UPS]);
          expect(reads).toHaveLength(2);
        });

        test('a Starter Plan with no reply ends its pending state and is generated once', async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await loadPlanWithClock(page);
          const finish = await startPreview(page, false);
          const posts = sentTo(page, '/generate_starter_plan', 'POST');
          const modal = page.locator('#generatePlanModal');
          const submit = modal.locator('#generatePlanSubmit');
          await moreButton(page).click();
          await page.locator('#generate-plan-btn').click();
          await modal.locator('#gen-training-days').selectOption('1');
          await modal.locator('#gen-overwrite').setChecked(true);
          const held = await withhold(page, '/generate_starter_plan', 'POST');
          await submit.click();
          const route = await held.next;
          // The server generates and saves the plan. Only its reply is withheld.
          const reply = await route.fetch();
          expect(reply.ok()).toBe(true);
          const saved = await planData(page.request);
          expect(saved.length).toBeGreaterThan(1);
          try {
            await crossDeadline(page, async () => {
              await expect(submit).toBeDisabled();
              await expect(submit).toHaveText('Generating...');
              await expect(weekCount(page, LABEL_A)).toHaveJSProperty('readOnly', true);
              await expect(reviewRegion(page)).toContainText('Updating…');
            }, async () => {
              await expectToast(page, STARTER_UNCONFIRMED);
              await expect(submit).toBeEnabled();
              await expect(modal).toBeVisible();
            });
          } finally {
            // The page cancelled the request, so its late reply has nowhere to arrive.
            await route.abort().catch(() => {});
          }
          // The error toast covers the footer's Cancel button.
          await modal.getByRole('button', { name: 'Close' }).click();
          await expect(modal).toBeHidden();
          // The preview recovers by itself. No table read has happened yet: the table still shows the old plan.
          await expect(reviewRegion(page)).toHaveAttribute('data-review-state', 'ready');
          await expect(planRows(page)).toHaveCount(1);
          const count = weekCounts(page).first();
          await expect(count).toBeEditable();
          await commitCount(count, 3);

          // The Starter Plan may still be saved after a later edit, so that edit is refused, not sent.
          const adds = sentTo(page, API_ENDPOINTS.ADD_EXERCISE, 'POST');
          await fillExerciseForm(page, 'Barbell Curl', 2, 'Workout A');
          await page.locator('#add_exercise_btn').click();
          await expectToast(page, PLAN_PAUSED);
          expect(adds, 'the refused edit is never sent').toHaveLength(0);
          expect(await planData(page.request), 'nothing changed the generated plan').toEqual(saved);

          await page.evaluate(() => (window as unknown as PlanReads).fetchWorkoutPlan());
          await finish();
          await expect(planRows(page)).toHaveCount(saved.length);
          expect(posts, 'the plan is generated once').toHaveLength(1);
        });

        for (const receipt of [true, false]) {
          const outcome = receipt ? 'settles from its receipt' : 'stays uncertain without a receipt';
          test(`a removal that commits with no reply ${outcome}`, async ({ page }) => {
            await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
            const [original] = await planData(page.request);
            await loadPlanWithClock(page);
            const finish = await startPreview(page, false);
            await submitThroughForm(page, 'Barbell Curl', 2, 'Workout A');
            await expect(planRows(page)).toHaveCount(2);
            const posts = sentTo(page, API_ENDPOINTS.REMOVE_EXERCISE, 'POST');
            const lookups = sentTo(page, '/api/plan_edits/', 'GET');
            const held = await withhold(page, API_ENDPOINTS.REMOVE_EXERCISE, 'POST');
            await planRow(page, original.id).getByRole('button', { name: 'Remove' }).click();
            const route = await held.next;
            const headers = await route.request().allHeaders();
            const editId = headers['x-plan-edit-id'];
            expect(editId).toMatch(/^[0-9a-f]{32}$/);
            // Without its edit id the server keeps no receipt, as after a restart.
            if (!receipt) delete headers['x-plan-edit-id'];
            expect((await route.fetch({ headers })).ok()).toBe(true);
            expect((await planData(page.request)).map(row => row.exercise)).toEqual(['Barbell Curl']);
            try {
              await crossDeadline(page, async () => {
                await expect(planRow(page, original.id)).toHaveCount(1);
                await expect(reviewRegion(page)).toContainText('Updating…');
                expect(lookups, 'no lookup starts while the removal is pending').toHaveLength(0);
              }, async () => {
                await expectToast(page, receipt ? 'Exercise removed successfully' : 'Unable to remove exercise: ' + WRITE_TIMEOUT);
              });
            } finally {
              await route.abort().catch(() => {});
            }
            expect(lookups.length, 'the page asks for the receipt').toBeGreaterThan(0);
            expect(new Set(lookups)).toEqual(new Set(['/api/plan_edits/' + editId]));
            if (!receipt) {
              // Nothing confirmed the removal, so the page keeps the row until its next read.
              await expect(planRow(page, original.id)).toHaveCount(1);
              await page.evaluate(() => (window as unknown as PlanReads).fetchWorkoutPlan());
            }
            await finish();
            await expect(planRows(page).locator('.exercise-name')).toHaveText('Barbell Curl');
            // The routine keeps the row that the table had already confirmed, and so its count.
            await expectWeekCounts(page, [[LABEL_A, '2']]);
            await expectWeekText(page, ['4 prescribed sets']);
            expect(posts, 'the removal is never sent again').toHaveLength(1);
          });
        }
      });

      for (const closed of [false, true]) {
        const state = closed ? 'closed' : 'open';

        test(`T6/T25: add replies after removal and a table read, review ${state}`, async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          const [bench] = await planData(page.request);
          await loadPlan(page);
          const finish = await startPreview(page, closed);
          await fillExerciseForm(page, 'Barbell Curl', 2, 'Workout A');
          const release = await delayReply(page, API_ENDPOINTS.ADD_EXERCISE,
            () => page.locator('#add_exercise_btn').click());
          try {
            await removePlanRow(page, bench.id);
            await expect(planRows(page).locator('.exercise-name')).toHaveText('Barbell Curl');
          } finally {
            await release();
          }
          await finish();
          await expectWeekCounts(page, [[LABEL_A, '2']]);
          await expectWeekText(page, ['4 prescribed sets']);
        });

        test(`T9: late remove after a read already lacks that row, review ${state}`, async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await addPlanRow(page.request, ROUTINE_A, 'Overhead Press', { sets: 2 });
          const removed = (await planData(page.request)).find(row => row.sets === 2)!;
          await loadPlan(page);
          const finish = await startPreview(page, closed);
          const release = await delayReply(page, API_ENDPOINTS.REMOVE_EXERCISE,
            () => planRow(page, removed.id).getByRole('button', { name: 'Remove' }).click());
          try {
            if (closed) {
              await page.evaluate(() => (window as unknown as { fetchWorkoutPlan(): Promise<void> }).fetchWorkoutPlan());
              await expect(planRows(page).locator('.exercise-name')).toHaveText(REVIEW_BENCH);
            } else {
              // Reopen on All while the table still includes the deleted row.
              const handled = await reviewHandled(page);
              await reviewToggle(page).click();
              await reviewToggle(page).click();
              await expect.poll(() => reviewHandled(page)).toBeGreaterThan(handled);
            }
          } finally {
            await release();
          }
          await finish();
          await expectWeekCounts(page, [[LABEL_A, '2']]);
          await expectWeekText(page, ['6 prescribed sets']);
        });

        test(`T10/T23: two removals and a same-name recreation, review ${state}`, async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await addPlanRow(page.request, ROUTINE_A, 'Overhead Press', { sets: 2 });
          await addPlanRow(page.request, ROUTINE_B, REVIEW_BENCH, { sets: 2 });
          const [first, second] = (await planData(page.request)).filter(row => row.routine === ROUTINE_A);
          await loadPlan(page);
          const finish = await startPreview(page, closed, LABEL_A, true);
          const release = await delayReply(page, API_ENDPOINTS.REMOVE_EXERCISE,
            () => planRow(page, first.id).getByRole('button', { name: 'Remove' }).click());
          try {
            await removePlanRow(page, second.id);
            await expect(planRows(page)).toHaveCount(1);
            await expect(planRow(page, first.id)).toHaveCount(0);
          } finally {
            await release();
          }
          await addThroughForm(page, 'Barbell Curl', 3);
          await finish();
          await expectWeekCounts(page, [[LABEL_A, '0'], [LABEL_B, '1']]);
          await expectWeekText(page, ['2 prescribed sets'], ['Barbell Curl']);
        });

        test(`T11: Starter Plan regenerates a deleted copy, review ${state}`, async ({ page }) => {
          await loadPlan(page);
          const copy = 'GYM - 3 Days Split - Workout A_gen1';
          await generate(page, true, '3');
          await expect(routineTab(page, 'GYM - 3 Days Split - Workout A')).toBeVisible();
          await generate(page, false, '3');
          await expect(routineTab(page, copy)).toBeVisible();
          const label = 'GYM · 3 Days Split · Workout A_gen1';
          const finish = await startPreview(page, closed, label);
          await generate(page, true, '3');
          await expect(routineTab(page, copy)).toHaveCount(0);
          await generate(page, false, '3');
          await expect(routineTab(page, copy)).toBeVisible();
          await finish();
          await expect(weekCount(page, label)).toHaveValue('0');
          await expectWeekText(page, [WEEK_PROMPT]);
        });

        test(`T22: replace a row before the first table refresh, review ${state}`, async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          const [original] = await planData(page.request);
          await loadPlan(page);
          const finish = await startPreview(page, closed);
          if (!closed) await expectWeekText(page, ['6 prescribed sets']);
          const table = await holdRequest(page, '**/get_workout_plan', 'GET');
          try {
            await submitThroughForm(page, 'Barbell Curl', 2, 'Workout A');
            if (!closed) await expectWeekText(page, ['10 prescribed sets']);
            await expect(planRows(page)).toHaveCount(1);
            const removed = page.waitForResponse('**/remove_exercise');
            await planRow(page, original.id).getByRole('button', { name: 'Remove' }).click();
            expect((await removed).ok()).toBe(true);
            await expect.poll(table.count).toBe(2);
          } finally {
            table.release();
          }
          await finish();
          await expect(planRow(page, original.id)).toHaveCount(0);
          await expect(planRows(page).locator('.exercise-name')).toHaveText('Barbell Curl');
          await expectWeekCounts(page, [[LABEL_A, '2']]);
          await expectWeekText(page, ['4 prescribed sets']);
        });

        test(`T24: Clear Plan during an update cannot revive a count, review ${state}`, async ({ page }) => {
          await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
          await loadPlan(page);
          const finish = await startPreview(page, closed);
          const release = await delayReply(page, API_ENDPOINTS.GET_WORKOUT_PLAN, () => page.evaluate(() => {
            void (window as unknown as { fetchWorkoutPlan(): Promise<void> }).fetchWorkoutPlan();
          }));
          try {
            await clearPlanFromMore(page);
            await addThroughForm(page, 'Barbell Curl', 2);
          } finally {
            await release();
          }
          await finish();
          await expectWeekCounts(page, [[LABEL_A, '0']]);
          await expectWeekText(page, [WEEK_PROMPT]);
        });

        for (const replaceFirst of [false, true]) {
          const trace = replaceFirst ? 'T44 continuous edits' : 'T38/T42';
          test(`${trace}: overwrite then add before any read, review ${state}`, async ({ page }) => {
            await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
            const [bench] = await planData(page.request);
            await loadPlan(page);
            const finish = await startPreview(page, closed);
            const table = await holdRequest(page, '**/get_workout_plan', 'GET');
            const review = await holdRequest(page, '**/api/routine_review', 'GET');
            try {
              if (replaceFirst) {
                await submitThroughForm(page, 'Barbell Curl', 2, 'Workout A');
                const deleted = page.waitForResponse('**/remove_exercise');
                await planRow(page, bench.id).getByRole('button', { name: 'Remove' }).click();
                expect((await deleted).ok()).toBe(true);
                await expect.poll(table.count).toBe(2);
              }
              await generate(page, true);
              await expect.poll(table.count).toBe(replaceFirst ? 3 : 1);
              if (!closed) {
                await expect(weekCount(page, LABEL_A)).not.toBeEditable();
                await expect(weekCount(page, LABEL_A)).toHaveValue('2');
                await expect(reviewRegion(page)).toContainText('Updating…');
              }
              const generated = await planData(page.request);
              expect(generated.some(row => row.routine === ROUTINE_A && row.id !== bench.id)).toBe(true);
              const addition = [REVIEW_PULL_UPS, REVIEW_BENCH, BENCH, ROW, DEADLIFT, SQUAT]
                .find(exercise => !generated.some(row => row.exercise === exercise));
              expect(addition).toBeDefined();
              await submitThroughForm(page, addition!, 3, 'Workout A');
            } finally {
              table.release();
              review.release();
            }
            await finish();
            await expectWeekCounts(page, [[LABEL_A, '0']]);
            await expectWeekText(page, [WEEK_PROMPT]);
            await setWeekCount(page, LABEL_A, 1);
            await expect(reviewRegion(page).locator('.routine-review__headline')).toBeVisible();
          });
        }
      }
    });

    test('is offered on All only and lists each routine once, in tab order, at 0 with the opening prompt', async ({ page }) => {
      // #885 criteria 1, 2, 17, 29 and 32 (accessible names); D3 Availability, D4.
      // A lowercase routine sorts first by localeCompare, as the tabs do, but last by code point.
      const lowercase = 'aster week day';
      await addPlanRow(page.request, ROUTINE_B, REVIEW_PULL_UPS, { sets: 4 });
      await addPlanRow(page.request, HOME_A, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      await addPlanRow(page.request, lowercase, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_A, REVIEW_PULL_UPS);
      await loadPlan(page);
      const region = reviewRegion(page);

      // Criterion 17: a routine tab shows #871's review of that routine, with no preview controls.
      await routineTab(page, ROUTINE_A).click();
      await openReview(page);
      await expect(region).toContainText(LABEL_A);
      await expect(region).toContainText(phrase('6 prescribed sets'));
      await expect(weekToggle(page)).toHaveCount(0);
      await expect(weekCounts(page)).toHaveCount(0);

      // All, before the preview is opened, is the shipped review.
      await allTab(page).click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(ALL_ROUTINES);
      await expect(region).toContainText(phrase('16 prescribed sets'));
      await expect(weekToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await expect(weekCounts(page)).toHaveCount(0);
      await expect(region).not.toContainText(WEEK_PROMPT);

      // Criteria 1, 2 and 29: one count per routine, in the tabs' order, every count at 0, and a prompt.
      await openWeekPreview(page);
      const tabs = await page.locator('#routine-tabs button[data-routine-scope="routine"]')
        .evaluateAll(buttons => buttons.map(button => button.getAttribute('data-routine')));
      expect(tabs, 'precondition: the tab order').toEqual([lowercase, ROUTINE_A, ROUTINE_B, HOME_A]);
      const labels = [lowercase, LABEL_A, LABEL_B, HOME_A_LABEL];
      await expectWeekCounts(page, labels.map(label => [label, '0']));
      for (const label of labels) {
        // D4: a native number input that takes whole numbers from 0 to 7.
        await expect(weekCount(page, label)).toHaveAttribute('type', 'number');
        await expect(weekCount(page, label)).toHaveAttribute('min', '0');
        await expect(weekCount(page, label)).toHaveAttribute('max', '7');
        await expect(weekCount(page, label)).toHaveAttribute('step', '1');
      }
      await expect(region).toContainText(WEEK_SCOPE);
      await expect(region).toContainText(WEEK_PROMPT);
      await expectWeekText(page, [], [ALL_ROUTINES, 'prescribed set', 'No exercises to review.', 'Review unavailable']);
      // No weekday and no control for a single occurrence.
      for (const role of ['checkbox', 'combobox', 'radio', 'listbox'] as const) {
        await expect(region.getByRole(role), `no ${role} in the preview`).toHaveCount(0);
      }

      // Criterion 2: every count at 1 still reads as the unsaved week preview, never as All.
      for (const label of labels) await setWeekCount(page, label, 1);
      await expectWeekText(page, ['16 prescribed sets'], [ALL_ROUTINES, WEEK_PROMPT]);
      await expect(region).toContainText(WEEK_SCOPE);

      // Criterion 17 again: another routine's tab shows only that routine's review.
      await routineTab(page, ROUTINE_B).click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(LABEL_B);
      await expect(region).toContainText(phrase('4 prescribed sets'));
      await expect(weekToggle(page)).toHaveCount(0);
      await expect(weekCounts(page)).toHaveCount(0);
      await expect(region).not.toContainText(WEEK_SCOPE);
    });

    test('the example plan gives criteria 4 to 7 and shows each routine\'s count beside the scaled lines', async ({ page }) => {
      // #885 criteria 4-7 and 12 from the week_example mock (Section 0's worked example); PR-F2, PR-F3.
      await addPlanRow(page.request, WEEK_A, REVIEW_BENCH);
      await addPlanRow(page.request, WEEK_B, REVIEW_BENCH, { sets: 2 });
      await mockReview(page, WEEK_EXAMPLE);
      await loadPlan(page);
      await openAllReview(page);
      const once = [
        '7 prescribed sets', 'Chest — 3 credits', 'Front-Shoulder — 3.5 credits', 'Triceps — 2.5 credits',
        'Middle-Shoulder — 1 credit', 'Traps — 1 credit', notCounted(2), INCOMPLETE,
      ];
      await expectWeekText(page, once);

      await openWeekPreview(page);
      await expectWeekCounts(page, [[WEEK_A, '0'], [WEEK_B, '0']]);
      await expect(reviewRegion(page)).toContainText(WEEK_PROMPT);

      // Criterion 4: A 1, B 1 equals Routine Review on All, number for number.
      await setWeekCount(page, WEEK_A, 1);
      await setWeekCount(page, WEEK_B, 1);
      await expectWeekText(page, [
        ...once, TWO_METHODS, `${WEEK_A} × 1`, 'Bench Press · 3 sets (3 × 1 session)',
        `Bench Press · 3 sets (3 × 1 session of ${WEEK_A}) · direct · 3 credits`,
        `Overhead Press · 2 sets (2 × 1 session of ${WEEK_B}) · direct · 2 credits`,
      ], [WEEK_PROMPT, ALL_ROUTINES]);

      // Criteria 5 and 12: A 2, B 0.
      await setWeekCount(page, WEEK_B, 0);
      await setWeekCount(page, WEEK_A, 2);
      await expectWeekText(page, [
        '10 prescribed sets', 'Chest — 6 credits', 'Front-Shoulder — 3 credits', 'Triceps — 3 credits', notCounted(4),
        INCOMPLETE, TWO_METHODS, `${WEEK_A} × 2`, 'Bench Press · 6 sets (3 × 2 sessions)',
        'Synthetic Unmapped Lunge · 4 sets (2 × 2 sessions)',
        `Bench Press · 6 sets (3 × 2 sessions of ${WEEK_A}) · direct · 6 credits`,
        `Bench Press · 6 sets (3 × 2 sessions of ${WEEK_A}) · indirect · 3 credits`,
      ], ['Middle-Shoulder — ', 'Traps — ', 'Overhead Press', `${WEEK_B} ×`]);
      await expect(reviewRegion(page).getByRole('status')).toContainText('Week preview updated: 10 prescribed sets.');

      // Criterion 6: A 2, B 1.
      await setWeekCount(page, WEEK_B, 1);
      await expectWeekText(page, [
        '12 prescribed sets', 'Chest — 6 credits', 'Front-Shoulder — 5 credits', 'Triceps — 4 credits',
        'Middle-Shoulder — 1 credit', 'Traps — 1 credit', notCounted(4), `${WEEK_B} × 1`,
        'Overhead Press · 2 sets (2 × 1 session)',
      ]);

      // Criterion 7: A 0, B 1. The unmapped row is in a skipped routine.
      await setWeekCount(page, WEEK_A, 0);
      await expectWeekText(page, [
        '2 prescribed sets', 'Front-Shoulder — 2 credits', 'Triceps — 1 credit', 'Middle-Shoulder — 1 credit', 'Traps — 1 credit',
      ], ['Chest — ', 'not counted toward muscle credits', INCOMPLETE, 'Bench Press', 'Synthetic Unmapped Lunge', `${WEEK_A} ×`]);
    });

    test('a gym routine and its home alternative are separate entries that count only once included', async ({ page }) => {
      // #885 criterion 13 on the real server. Bench Press stands in for the unmapped exercise, so the
      // prescribed sets carry the criterion; its Chest credits are pinned across both catalogs.
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      await addPlanRow(page.request, HOME_A, REVIEW_BENCH, { sets: 4 });
      await loadPlan(page);
      await openAllReview(page);
      await expect(reviewRegion(page)).toContainText(phrase('7 prescribed sets'));

      await openWeekPreview(page);
      await expectWeekCounts(page, [[LABEL_A, '0'], [HOME_A_LABEL, '0']]);
      await expect(reviewRegion(page)).toContainText(WEEK_PROMPT);
      await expectWeekText(page, [], ['prescribed set', 'Chest — ']);
      await setWeekCount(page, LABEL_A, 1);
      await expectWeekText(page, ['3 prescribed sets', 'Chest — 3 credits'], [WEEK_PROMPT]);
      await setWeekCount(page, HOME_A_LABEL, 1);
      await expectWeekText(page, ['7 prescribed sets', 'Chest — 7 credits']);
    });

    test('rows with no routine name get one Unassigned entry, last and apart from a routine named Unassigned', async ({ page }) => {
      // #885 criteria 14-16 from the week_unassigned mock: blank and whitespace-only routines form
      // the Unassigned entry, and a real routine named "Unassigned" keeps its own (PR-F4, AR-3).
      await addPlanRow(page.request, WEEK_A, REVIEW_BENCH);
      await mockReview(page, WEEK_UNASSIGNED);
      await loadPlan(page);
      await openAllReview(page);
      await expect(reviewRegion(page)).toContainText(phrase('9 prescribed sets'));

      await openWeekPreview(page);
      const counts = weekCounts(page);
      await expect(counts).toHaveCount(3);
      const [named, literal, unassigned] = [counts.nth(0), counts.nth(1), counts.nth(2)];
      await expect(named).toHaveAccessibleName(`Times this week: ${WEEK_A}`);
      await expect(literal).toHaveAccessibleName(`Times this week: ${UNASSIGNED}`);
      await expect(unassigned).toHaveAccessibleName(`Times this week: ${UNASSIGNED_ENTRY}`);
      await expect(unassigned).toHaveAccessibleDescription(new RegExp(escapeRegExp(UNASSIGNED_DESCRIPTION)));
      await expect(literal).not.toHaveAccessibleDescription(new RegExp(escapeRegExp(UNASSIGNED_DESCRIPTION)));
      await expect(reviewRegion(page)).toContainText(UNASSIGNED_DESCRIPTION);
      for (const count of [named, literal, unassigned]) await expect(count).toHaveValue('0');

      // Criterion 16: A 1, Unassigned 0.
      await commitCount(named, 1);
      await expectWeekText(page, ['3 prescribed sets', 'Chest — 3 credits', 'Front-Shoulder — 1.5 credits', 'Triceps — 1.5 credits'],
        ['Middle-Shoulder — ', 'Traps — ', 'Overhead Press', 'Synthetic Hip Opener']);
      // A 1, Unassigned 1 equals All for criterion 16's plan; the whitespace-only routine's row is Unassigned.
      await commitCount(unassigned, 1);
      await expectWeekText(page, [
        '5 prescribed sets', 'Chest — 3 credits', 'Front-Shoulder — 3.5 credits', 'Triceps — 2.5 credits',
        'Middle-Shoulder — 1 credit', 'Traps — 1 credit',
        `Overhead Press · 2 sets (2 × 1 session of ${UNASSIGNED_ENTRY}) · direct · 2 credits`,
        `Synthetic Hip Opener · 2 sets (2 × 1 session of ${UNASSIGNED_ENTRY})`,
      ]);
      // A 0, Unassigned 2.
      await commitCount(named, 0);
      await commitCount(unassigned, 2);
      await expectWeekText(page, [
        '4 prescribed sets', 'Front-Shoulder — 4 credits', 'Triceps — 2 credits', 'Middle-Shoulder — 2 credits',
        'Traps — 2 credits', `Synthetic Hip Opener · 4 sets (2 × 2 sessions of ${UNASSIGNED_ENTRY})`,
      ], ['Chest — ']);
      // Criterion 15: the routine named "Unassigned" counts its own rows only, and the counts never merge.
      await commitCount(unassigned, 0);
      await commitCount(literal, 1);
      await expectWeekText(page, ['4 prescribed sets', 'Chest — 4 credits', 'Front-Shoulder — 2 credits', 'Triceps — 2 credits'],
        ['Middle-Shoulder — ', 'Traps — ', 'Overhead Press', 'Synthetic Hip Opener']);
      await expect(unassigned).toHaveValue('0');
      // Every count at 1 equals the All payload (criterion 8).
      await commitCount(named, 1);
      await commitCount(unassigned, 1);
      await expectWeekText(page, [
        '9 prescribed sets', 'Chest — 7 credits', 'Front-Shoulder — 5.5 credits', 'Triceps — 4.5 credits',
        'Middle-Shoulder — 1 credit', 'Traps — 1 credit',
      ]);
    });

    test('counts survive a routine tab and closing the review, and the tab shows its own review once', async ({ page }) => {
      // #885 criteria 17 and 18; AR-2: a one-routine result never drops a count.
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_B, REVIEW_PULL_UPS, { sets: 4 });
      await loadPlan(page);
      await markSamePage(page);
      await openAllReview(page);
      await openWeekPreview(page);
      await setWeekCount(page, LABEL_A, 2);
      await setWeekCount(page, LABEL_B, 1);
      const week = ['10 prescribed sets', 'Chest — 6 credits', 'Biceps — 2 credits'];
      await expectWeekText(page, week);
      const region = reviewRegion(page);

      await routineTab(page, ROUTINE_A).click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(LABEL_A);
      await expectWeekText(page, ['3 prescribed sets', 'Bench Press · 3 sets · direct · 3 credits', 'Chest — 3 credits'],
        [WEEK_SCOPE, 'Biceps — ']);
      await expect(weekToggle(page)).toHaveCount(0);
      await expect(weekCounts(page)).toHaveCount(0);

      await allTab(page).click();
      await expect(weekToggle(page)).toHaveAttribute('aria-expanded', 'true');
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '1']]);
      await expectWeekText(page, week);

      await reviewToggle(page).click();
      await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await expect(region).toBeHidden();
      await reviewToggle(page).click();
      await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'true');
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '1']]);
      await expectWeekText(page, week);
      expect(await isSamePage(page), 'no page reload').toBe(true);
    });

    test('counts live in page memory only: a reload starts collapsed at 0 and nothing is stored', async ({ page }) => {
      // #885 criteria 2 and 19; TS-F4 (cookies). The routine's ASCII token finds it in any stored value.
      const marked = 'Kestrelmoor Week Day';
      await addPlanRow(page.request, marked, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_B, REVIEW_PULL_UPS, { sets: 4 });
      await loadPlan(page);
      await openAllReview(page);
      const storage = await readStorageEntries(page);
      const cookies = await readCookies(page);

      await openWeekPreview(page);
      await setWeekCount(page, marked, 3);
      await setWeekCount(page, LABEL_B, 2);
      await expectWeekText(page, ['17 prescribed sets']);
      expect(await readStorageEntries(page), 'changing counts stores nothing').toEqual(storage);
      expect(await readCookies(page), 'changing counts sets no cookie').toEqual(cookies);

      await loadPlan(page, true);
      const region = reviewRegion(page);
      await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await expect(region).toBeHidden();
      await expect(region).toHaveAttribute('data-review-state', 'closed');
      const reloaded = await readStorageEntries(page);
      expect({ local: reloaded.local.map(([key]) => key), session: reloaded.session.map(([key]) => key) },
        'the reload finds no new stored key').toEqual({ local: storage.local.map(([key]) => key), session: storage.session.map(([key]) => key) });
      expect(JSON.stringify(reloaded), 'no stored value names the routine').not.toContain('Kestrelmoor');
      expect(await readCookies(page), 'the reload finds no new cookie').toEqual(cookies);

      await openAllReview(page);
      await expect(weekToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await expect(weekCounts(page)).toHaveCount(0);
      await openWeekPreview(page);
      await expectWeekCounts(page, [[LABEL_B, '0'], [marked, '0']]);
      await expect(region).toContainText(WEEK_PROMPT);
      await expect(region).not.toContainText('prescribed set');
    });

    test('opening the review on All sends one GET; the preview and its count changes send nothing', async ({ page }) => {
      // #885 criteria 25 and 27; TS-F3: every request is logged, unfiltered. The routine name is C7's sentinel.
      await addPlanRow(page.request, URL_SENTINEL_ROUTINE, REVIEW_BENCH);
      await addPlanRow(page.request, 'Aster Review Day', REVIEW_PULL_UPS, { sets: 4 });
      await loadPlan(page);
      await allTab(page).click();
      await expect(reviewToggle(page)).toHaveAttribute('aria-expanded', 'false');
      await page.evaluate(() => document.fonts.ready.then(() => undefined));
      // Plan thumbnails load lazily, and opening the review moves them into view. Load them all first,
      // so the log below holds only what the review and the preview send.
      await page.evaluate(() => { for (const image of Array.from(document.images)) image.loading = 'eager'; });
      await page.waitForFunction(() => Array.from(document.images).every(image => image.complete));
      const sent: Request[] = [];
      page.on('request', request => sent.push(request));
      const described = () => sent.map(request => `${request.method()} ${new URL(request.url()).pathname}${new URL(request.url()).search}`);

      await openReview(page);
      await expect(reviewRegion(page)).toContainText(phrase('7 prescribed sets'));
      expect(described(), 'opening the review on All sends only the parameterless GET').toEqual([`GET ${API_ENDPOINTS.ROUTINE_REVIEW}`]);

      await openWeekPreview(page);
      for (const [label, count] of [[URL_SENTINEL_ROUTINE, 2], ['Aster Review Day', 1], [URL_SENTINEL_ROUTINE, 7], [URL_SENTINEL_ROUTINE, 0]] as const) {
        await setWeekCount(page, label, count);
      }
      await expectWeekText(page, ['4 prescribed sets', 'Biceps — 2 credits'], ['Chest — ']);
      expect(described(), 'opening the preview and changing counts sent no request').toEqual([`GET ${API_ENDPOINTS.ROUTINE_REVIEW}`]);
      const carriesName = (url: string) => {
        let decoded = url;
        try {
          decoded = decodeURIComponent(url.replace(/\+/g, ' '));
        } catch {
          // A URL that does not decode is checked as sent.
        }
        return url.includes(URL_SENTINEL_TOKEN) || decoded.includes(URL_SENTINEL_ROUTINE) || decoded.includes(URL_SENTINEL_TOKEN);
      };
      expect(sent.map(request => request.method() + ' ' + request.url()).filter(carriesName),
        'request URLs that carry the routine name').toEqual([]);
    });

    test('a set edit, an add, a swap and a new routine update the open preview and keep its counts', async ({ page }) => {
      // #885 criteria 20 and 21 (set edit, add, swap, a routine that appears).
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_A, SWAP_FROM);
      await addPlanRow(page.request, ROUTINE_B, REVIEW_BENCH, { sets: 2 });
      const rows = await planData(page.request);
      const bench = rows.find(row => row.routine === ROUTINE_A && row.exercise === REVIEW_BENCH)!;
      const fly = rows.find(row => row.exercise === SWAP_FROM)!;
      await loadPlan(page);
      await markSamePage(page);
      await openAllReview(page);
      await openWeekPreview(page);
      await setWeekCount(page, LABEL_A, 2);
      await expectWeekText(page, ['12 prescribed sets', 'Chest — 6 credits', 'Triceps — 3 credits']);

      await editPlanSets(page, bench.id, 4);
      await expectWeekText(page, ['14 prescribed sets', 'Chest — 8 credits', 'Triceps — 4 credits',
        'Bench Press · 8 sets (4 × 2 sessions)']);
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '0']]);

      await addThroughForm(page, REVIEW_PULL_UPS, 4);
      await expectWeekText(page, ['22 prescribed sets', 'Biceps — 4 credits', `${REVIEW_PULL_UPS} · 8 sets (4 × 2 sessions)`]);

      await swapPlanRowTo(page, fly.id, SWAP_TO);
      await expectWeekText(page, ['22 prescribed sets', `${SWAP_TO} · 6 sets (3 × 2 sessions)`], [SWAP_FROM]);
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '0']]);

      // Criterion 21: a routine that appears while the preview is open joins at 0 and adds nothing.
      await addThroughForm(page, 'Barbell Curl', 3, 'Workout C');
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '0'], ['GYM · Full Body · Workout C', '0']]);
      await expectWeekText(page, ['22 prescribed sets'], ['Barbell Curl']);
      expect(await isSamePage(page), 'no page reload').toBe(true);
    });

    for (const scenario of ['closed review', 'failed refresh']) {
      test(`recreating a routine resets only its count after a ${scenario}`, async ({ page }) => {
        await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
        await addPlanRow(page.request, ROUTINE_B, REVIEW_BENCH, { sets: 2 });
        const b = (await planData(page.request)).find(row => row.routine === ROUTINE_B)!;
        await loadPlan(page);
        await openAllReview(page);
        await openWeekPreview(page);
        await setWeekCount(page, LABEL_A, 1);
        await setWeekCount(page, LABEL_B, 2);
        await expectWeekText(page, ['7 prescribed sets']);

        const closed = scenario === 'closed review';
        if (closed) await reviewToggle(page).click();
        else await page.route(isReviewUrl, route => route.fulfill({ status: 200, json: REVIEW_FAILURE }));
        const requests = collectReviewRequests(page);
        await removePlanRow(page, b.id);
        if (!closed) {
          await expect(reviewRegion(page)).toHaveAttribute('data-review-state', 'error');
          await page.unroute(isReviewUrl);
        }
        await addThroughForm(page, 'Barbell Curl', 3, 'Workout B');
        if (closed) {
          expect(requests).toHaveLength(0);
          await openReview(page);
        }
        await expect(reviewRegion(page)).toHaveAttribute('data-review-state', 'ready');
        await expectWeekCounts(page, [[LABEL_A, '1'], [LABEL_B, '0']]);
        await expectWeekText(page, ['3 prescribed sets'], ['Barbell Curl']);
      });
    }

    test('an execution-style change, a removed routine and Clear Plan update the open preview', async ({ page }) => {
      // #885 criteria 20, 21 and 30 (execution style, remove, a routine that returns, clear).
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_A, REVIEW_PULL_UPS, { sets: 4 });
      await addPlanRow(page.request, ROUTINE_B, REVIEW_BENCH, { sets: 2 });
      const rows = await planData(page.request);
      const benchA = rows.find(row => row.routine === ROUTINE_A && row.exercise === REVIEW_BENCH)!;
      const benchB = rows.find(row => row.routine === ROUTINE_B)!;
      await loadPlan(page);
      // The Execution Style badge is a Scientific-view column at this width.
      await setPlanView(page, 'advanced');
      await markSamePage(page);
      await openAllReview(page);
      await openWeekPreview(page);
      await setWeekCount(page, LABEL_A, 2);
      await setWeekCount(page, LABEL_B, 1);
      await expectWeekText(page, ['16 prescribed sets', 'Chest — 8 credits', 'Biceps — 4 credits']);

      const saved = await savePlanExecutionStyle(page, benchA.id, 'EMOM');
      expect(saved.emom_rounds, 'precondition: the picker saved a round count').toEqual(expect.any(Number));
      const rounds = saved.emom_rounds!;
      await expectWeekText(page, [
        '10 prescribed sets', 'Chest — 2 credits', 'Biceps — 4 credits',
        `Bench Press · EMOM · ${rounds * 2} rounds (${rounds} × 2 sessions of ${LABEL_A})`,
      ]);
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '1']]);

      // Criterion 21: removing B's last exercise drops B and forgets its count; B comes back at 0.
      await removePlanRow(page, benchB.id);
      await expectWeekCounts(page, [[LABEL_A, '2']]);
      await expectWeekText(page, ['8 prescribed sets'], ['Chest — ']);
      await addThroughForm(page, 'Barbell Curl', 3, 'Workout B');
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '0']]);
      await expectWeekText(page, ['8 prescribed sets'], ['Barbell Curl']);

      // Criterion 30 after Clear Plan: the existing empty state and no week preview.
      await clearPlanFromMore(page);
      const region = reviewRegion(page);
      await expect(region).toHaveAttribute('data-review-state', 'empty');
      await expect(region).toContainText('No exercises to review.');
      await expect(weekToggle(page)).toHaveCount(0);
      await expect(weekCounts(page)).toHaveCount(0);
      await expect(region).not.toContainText(WEEK_PROMPT);
      expect(await isSamePage(page), 'no page reload').toBe(true);
    });

    test('an empty plan offers no week preview until the plan has rows', async ({ page }) => {
      // #885 criterion 30.
      await loadPlan(page);
      await openReview(page, 'empty');
      const region = reviewRegion(page);
      await expect(region).toContainText('No exercises to review.');
      await expect(weekToggle(page)).toHaveCount(0);

      await addThroughForm(page, REVIEW_BENCH, 3);
      await allTab(page).click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(ALL_ROUTINES);
      await expect(region).toContainText(phrase('3 prescribed sets'));
      await expect(weekToggle(page)).toHaveAttribute('aria-expanded', 'false');
    });

    for (const width of [320, 360]) {
      test(`the open preview adds no sideways page scroll at ${width} px with the widest content`, async ({ page }) => {
        // #885 criterion 35; TS-F11: the longest cascade label, a count of 7, the longest exercise name
        // and a decimal credit (Bench Press gives Triceps 1.5 per session).
        await page.setViewportSize({ width, height: 844 });
        await addPlanRow(page.request, WIDEST_ROUTINE, REVIEW_BENCH);
        await addHistoricalPlanRow(page.request, WIDEST_ROUTINE, LONGEST_NAME, WIDEST_NUMBERS);
        await loadPlan(page);
        await page.evaluate(() => document.fonts.ready.then(() => undefined));
        await openAllReview(page);
        const sideways = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(await sideways(), `precondition: the open review alone does not scroll sideways at ${width} px`).toBeLessThanOrEqual(0);

        await openWeekPreview(page);
        await setWeekCount(page, WIDEST_LABEL, 7);
        await expectWeekText(page, [`${REVIEW_BENCH} · 21 sets (3 × 7 sessions of ${WIDEST_LABEL}) · indirect · 10.5 credits`]);
        await expect(reviewRegion(page)).toContainText(`${LONGEST_NAME} · 70 sets (10 × 7 sessions`);
        expect(await sideways(), `${width} px: the open preview adds no sideways page scroll`).toBeLessThanOrEqual(0);
      });
    }
  });

  test.describe('failure', () => {
    // These errors are the stimulus of the tests: every review request is answered with a 500.
    // The review sends no retries, so each failed request logs each line once. A routine tab's
    // review is a POST; the All review behind the week preview is a GET (#885, TS-F2).
    test.use({
      consoleAllowlist: {
        expected: [
          {
            match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
            reason: 'Chromium reports the deliberately mocked 500 from /api/routine_review',
          },
          {
            match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/api\/routine_review, method: POST, status: 500, error: Object\}$/,
            reason: 'fetch-wrapper.js reports the mocked 500 for the routine review',
          },
          {
            match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/api\/routine_review, method: POST, error: Object\}$/,
            reason: 'fetch-wrapper.js reports the final failure of the routine review request',
          },
          {
            match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/api\/routine_review, method: GET, status: 500, error: Object\}$/,
            reason: 'fetch-wrapper.js reports the mocked 500 for the All review behind the week preview',
          },
          {
            match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/api\/routine_review, method: GET, error: Object\}$/,
            reason: 'fetch-wrapper.js reports the final failure of the All review behind the week preview',
          },
        ],
      },
    });

    test('a failed review shows Review unavailable · Retry, keeps focus, leaves the plan editable and recovers', async ({ page }) => {
      // Criterion 20; D6 Failure and Focus.
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      const [bench] = await planData(page.request);
      let failing = true;
      await page.route(isReviewUrl, route => failing
        ? route.fulfill({ status: 500, json: REVIEW_FAILURE })
        : route.continue());
      await loadPlan(page);
      const toggle = reviewToggle(page);
      const region = reviewRegion(page);
      const retry = region.getByRole('button', { name: 'Retry', exact: true });
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await toggle.focus();
      await page.keyboard.press('Enter');
      await expect(region).toHaveAttribute('data-review-state', 'error');
      await expect(region).toContainText('Review unavailable · Retry');
      await expect(retry).toBeVisible();
      await expect(toggle, 'focus outside the region stays where it was').toBeFocused();
      await expect(page.locator(SELECTORS.TOAST), 'no toast').toBeHidden();
      await expect(page.locator('.modal.show'), 'no modal').toHaveCount(0);

      let handled = await reviewHandled(page);
      await retry.focus();
      await page.keyboard.press('Enter');
      await expect.poll(() => reviewHandled(page), { message: 'the failed Retry was handled' }).toBeGreaterThan(handled);
      await expect(region).toHaveAttribute('data-review-state', 'error');
      await expect(retry, 'focus inside the re-rendered failure goes to Retry').toBeFocused();

      handled = await reviewHandled(page);
      await editPlanSets(page, bench.id, 4);
      expect((await planData(page.request))[0].sets, 'the edit saved while the review failed').toBe(4);
      await expect.poll(() => reviewHandled(page), { message: "the edit's refresh was handled" }).toBeGreaterThan(handled);
      await expect(region).toHaveAttribute('data-review-state', 'error');

      failing = false;
      await retry.click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(region).toContainText(phrase('Chest — 4 credits'));
      await expect(retry).toHaveCount(0);
      await expect(page.locator('#routine-review-heading'), 'focus moves to the heading, never to <body>').toBeFocused();
    });

    test('a failed week refresh keeps the counts and shows no totals until Retry succeeds with the edit and the new count', async ({ page }) => {
      // #885 criteria 22 and 24 on All; PR-F1 and G1-3: a plan edit, a failed GET, a count change
      // during the failure, then a successful Retry.
      await addPlanRow(page.request, ROUTINE_A, REVIEW_BENCH);
      await addPlanRow(page.request, ROUTINE_B, REVIEW_PULL_UPS, { sets: 4 });
      const bench = (await planData(page.request)).find(row => row.exercise === REVIEW_BENCH)!;
      let failing = false;
      await page.route(isReviewUrl, route => failing
        ? route.fulfill({ status: 500, json: REVIEW_FAILURE })
        : route.continue());
      await loadPlan(page);
      await openAllReview(page);
      await openWeekPreview(page);
      await setWeekCount(page, LABEL_A, 1);
      await setWeekCount(page, LABEL_B, 1);
      await expectWeekText(page, ['7 prescribed sets', 'Chest — 3 credits']);
      const region = reviewRegion(page);
      const retry = region.getByRole('button', { name: 'Retry', exact: true });

      // The edit saves, its refresh fails: Retry, no totals, and the counts kept.
      failing = true;
      const handled = await reviewHandled(page);
      await editPlanSets(page, bench.id, 4);
      expect((await planData(page.request)).find(row => row.id === bench.id)?.sets, 'the edit saved while the review failed').toBe(4);
      await expect.poll(() => reviewHandled(page), { message: "the edit's refresh was handled" }).toBeGreaterThan(handled);
      await expect(region).toHaveAttribute('data-review-state', 'error');
      await expect(region).toContainText('Review unavailable · Retry');
      await expect(retry).toBeVisible();
      await expectWeekText(page, [], ['prescribed set', 'Chest — ', 'Biceps — ']);
      await expectWeekCounts(page, [[LABEL_A, '1'], [LABEL_B, '1']]);

      // A count change during the failure keeps focus and Retry, and draws no totals from before the edit.
      await setWeekCount(page, LABEL_A, 2);
      await expect(weekCount(page, LABEL_A)).toBeFocused();
      await expect(region).toHaveAttribute('data-review-state', 'error');
      await expect(retry).toBeVisible();
      await expectWeekText(page, [], ['prescribed set', 'Chest — ', 'Biceps — ']);

      // Retry succeeds: the totals carry both the edit (4 Bench Press sets) and A's new count.
      failing = false;
      await retry.click();
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(retry).toHaveCount(0);
      await expectWeekCounts(page, [[LABEL_A, '2'], [LABEL_B, '1']]);
      await expectWeekText(page, ['12 prescribed sets', 'Chest — 8 credits', 'Biceps — 2 credits',
        `Bench Press · 8 sets (4 × 2 sessions of ${LABEL_A}) · direct · 8 credits`]);
    });
  });
});

// --------------------------------------------------------------------------- #888: dropdown requests carry no routine name

// Criterion 11: the cascade offers only fixed names, so the cascade case searches for the full
// cascade name. The synthetic day is injected as an option, as the breadcrumb test does, and its
// routine is seeded through the API like a restored one. A space and a non-ASCII letter make its
// encoded forms differ from it; the ASCII token survives every encoding.
const SENTINEL_DROPDOWN_DAY = 'Thornbury Ærie Day';
const SENTINEL_DROPDOWN_TOKEN = 'Thornbury';
const SENTINEL_DROPDOWN_ROUTINE = 'GYM - Full Body - ' + SENTINEL_DROPDOWN_DAY;

/**
 * The request the dropdown sends when `step` changes the routine. The pre-#888 route is matched
 * too, so a regression fails on the URL assertions rather than on a timeout.
 */
async function dropdownRequestOf(page: Page, step: () => Promise<unknown>) {
  const sent = page.waitForRequest(request => {
    const path = new URL(request.url()).pathname;
    return isCatalogRequest(request) || (request.method() === 'POST' && path === '/filter_exercises') ||
      (request.method() === 'GET' && path.startsWith('/get_routine_exercises/'));
  });
  await step();
  const request = await sent;
  const response = await request.response();
  expect(response, 'the dropdown request was answered').not.toBeNull();
  expect(response!.ok()).toBe(true);
  return request;
}

async function addSentinelDayOption(page: Page) {
  await page.locator('#routine-day').evaluate((element, day) => {
    const select = element as HTMLSelectElement;
    if (![...select.options].some(option => option.value === day)) select.add(new Option(day, day));
  }, SENTINEL_DROPDOWN_DAY);
}

test.describe('Add-exercise dropdown requests carry no routine name (#888)', () => {
  test('choosing a routine with and without an active filter puts its name in no URL and no console URL', async ({ page }) => {
    // Criteria 1 and 19. An exercise used by another routine must stay offered (the :262 regression).
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await addPlanRow(page.request, SENTINEL_DROPDOWN_ROUTINE, SQUAT);
    const catalog = (await (await page.request.get('/get_all_exercises')).json()).data as string[];
    const filtered = (await (await page.request.post('/filter_exercises', { data: { Equipment: 'Barbell' } })).json())
      .data as string[];
    expect(catalog).toContain(BENCH);
    expect(filtered.length, 'the filter matches something').toBeGreaterThan(0);
    expect(filtered, 'the filter narrows the catalog, so an ignored filter would show').not.toEqual(catalog);

    const sent: Request[] = [];
    page.on('request', request => sent.push(request));
    const consoleUrls = collectConsoleUrls(page);
    await loadPlan(page);
    await waitForPageReady(page);
    const routine = page.locator('#routine');
    const offered = page.locator('#exercise option:not([value=""])');
    const day = page.locator('#routine-day');

    // No filter: GET /get_all_exercises, the whole catalog, for the cascade name and the synthetic one.
    await catalogOf(page, () => page.locator('#routine-env').selectOption('GYM'));
    await catalogOf(page, () => page.locator('#routine-program').selectOption('Full Body'));
    await addSentinelDayOption(page);
    for (const [choice, name] of [['Workout B', ROUTINE_B], [SENTINEL_DROPDOWN_DAY, SENTINEL_DROPDOWN_ROUTINE]] as const) {
      const request = await dropdownRequestOf(page, () => day.selectOption(choice));
      await expect(routine).toHaveValue(name);
      expect(request.method() + ' ' + new URL(request.url()).pathname + new URL(request.url()).search,
        `no filter: ${choice} loads the unfiltered catalog`).toBe('GET /get_all_exercises');
      await expect(offered, `no filter: ${choice} offers the whole catalog`).toHaveText(catalog);
    }

    // An active filter: POST /filter_exercises, and the filter stays effective for each routine.
    await filterToggle(page).click();
    const equipment = page.locator('#filters-form select[data-filter-key="Equipment"]');
    const applied = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/filter_exercises' && response.request().method() === 'POST');
    await equipment.selectOption({ label: 'Barbell' }, { force: true });
    expect((await applied).ok()).toBe(true);
    for (const [choice, name] of [['Workout A', ROUTINE_A], [SENTINEL_DROPDOWN_DAY, SENTINEL_DROPDOWN_ROUTINE]] as const) {
      const request = await dropdownRequestOf(page, () => day.selectOption(choice));
      await expect(routine).toHaveValue(name);
      expect(request.method() + ' ' + new URL(request.url()).pathname, `filter: ${choice} re-applies the filter`)
        .toBe('POST /filter_exercises');
      expect(new URL(request.url()).search).toBe('');
      expect(request.postDataJSON()).toEqual({ Equipment: 'Barbell' });
      await expect(offered, `filter: ${choice} offers the filtered result`).toHaveText(filtered);
    }

    await page.waitForLoadState('networkidle');
    const names = [ROUTINE_A, ROUTINE_B, SENTINEL_DROPDOWN_ROUTINE];
    expect(sent.map(request => request.method() + ' ' + request.url())
      .filter(url => carriesRoutine(url, names, [SENTINEL_DROPDOWN_TOKEN])),
    'request URLs that carry a chosen routine name').toEqual([]);
    const lines = await consoleUrls();
    expect(lines.filter(line => line.urls.some(url => /^\/(get_all_exercises|filter_exercises)\b/.test(url))).length,
      'the console logged the dropdown requests, so the check is not vacuous').toBeGreaterThan(0);
    expect(lines.filter(line => [line.text, ...line.urls].some(text => carriesRoutine(text, names, [SENTINEL_DROPDOWN_TOKEN])))
      .map(line => line.text), 'console messages with a request URL that carries a routine name').toEqual([]);
  });

  test.describe('a failed catalog', () => {
    const reason = 'The test answers the day choice\'s GET /get_all_exercises with a 500 on purpose';
    test.use({
      consoleAllowlist: {
        expected: [
          { match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)', reason },
          { match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/get_all_exercises, method: GET, status: 500, error: Object\}$/, reason },
          { match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/get_all_exercises, method: GET, error: Object\}$/, reason },
          { match: /^Error fetching routine exercises: \{code: PROBE, message: Catalog failed, requestId: req_\d+_[a-z0-9]+\}$/, reason },
        ],
      },
    });

    test('shows the routine toast and sends no URL that carries the routine name', async ({ page }) => {
      // Plan v1 state transitions: "Routine chosen → catalog request fails".
      const sent: Request[] = [];
      page.on('request', request => sent.push(request));
      await loadPlan(page);
      await waitForPageReady(page);
      await catalogOf(page, () => page.locator('#routine-env').selectOption('GYM'));
      await catalogOf(page, () => page.locator('#routine-program').selectOption('Full Body'));
      const failed: string[] = [];
      // Armed only now, so the steps above keep their real answers; every retry of the day's request fails.
      await page.route('**/get_all_exercises', route => {
        failed.push(route.request().url());
        return route.fulfill({
          status: 500,
          json: { ok: false, status: 'error', message: 'Catalog failed', error: { code: 'PROBE', message: 'Catalog failed' } },
        });
      });
      await page.locator('#routine-day').selectOption('Workout B');
      await expect(page.locator('#routine')).toHaveValue(ROUTINE_B);
      await expectToast(page, 'Failed to load exercises for routine');
      expect(failed.length, 'the day choice sent the catalog request that failed').toBeGreaterThan(0);
      expect(failed.every(url => new URL(url).pathname === '/get_all_exercises' && new URL(url).search === '')).toBe(true);
      expect(sent.map(request => request.url()).filter(url => carriesRoutine(url, [ROUTINE_B], [])),
        'request URLs that carry the routine name').toEqual([]);
    });
  });
});

test.describe('Generation refusal during Remove', () => {
  test.use({ consoleAllowlist: { expected: [{
    match: 'Failed to load resource: the server responded with a status of 409 (Conflict)',
    reason: 'Simulated stale Remove response',
  }] } });
  test('stops without a receipt lookup or replay and a refreshed page can remove', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    const before = await planData(page.request);
    await loadPlan(page);
    const generation = await page.locator('meta[name="ht-generation"]').getAttribute('content');
    const sent: string[] = [];
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (path === API_ENDPOINTS.REMOVE_EXERCISE || path.startsWith('/api/plan_edits/')) sent.push(path);
    });
    const message = 'This page is out of date. Refresh it before making changes.';
    await page.route('**/remove_exercise', async route => {
      const headers = route.request().headers();
      expect(headers['x-ht-generation']).toBe(generation);
      expect(headers['x-plan-edit-id']).toMatch(/^[0-9a-f]{32}$/);
      await route.fulfill({ status: 409, json: eraseError('STALE_GENERATION', message) });
    }, { times: 1 });
    const remove = planRow(page, before[0].id).getByRole('button', { name: 'Remove' });
    await remove.click();
    const warning = page.getByRole('alertdialog');
    await expect(warning).toContainText(message);
    await page.keyboard.press('Escape');
    await expect(warning).toBeVisible();
    await expect(page.getByText(/Exercise removed successfully/)).toHaveCount(0);
    expect(await planData(page.request)).toEqual(before);
    const reloaded = nextDocument(page);
    await warning.getByRole('button', { name: 'Refresh page' }).click();
    await reloaded;
    await expect(remove).toBeVisible();
    expect(sent).toEqual(['/remove_exercise']);
    await remove.click();
    await expect(planRows(page)).toHaveCount(0);
    expect(await planData(page.request)).toEqual([]);
    expect(sent).toEqual(['/remove_exercise', '/remove_exercise']);
  });
});

test('Generation reset discards all six Workout Controls in both tabs, including a missed notification',
  async ({ page, context }) => {
    const other = await context.newPage();
    // This tab misses both notification mechanisms. A restored page must
    // still compare its own generation with the server on pageshow.
    await other.addInitScript(() => {
      Object.defineProperty(window, 'BroadcastChannel', { value: undefined });
      window.addEventListener('storage', event => event.stopImmediatePropagation());
    });
    const fields = ['weight', 'sets', 'rir', 'rpe', 'min_rep', 'max_rep_range'];
    async function check(tab: Page, expected: string[]) {
      for (const [i, id] of fields.entries()) await expect(tab.locator('#' + id)).toHaveValue(expected[i]);
    }
    for (const [tab, weight] of [[page, '60'], [other, '61']] as const) {
      await loadPlan(tab);
      const values = [weight, '5', '2', '8', '9', '12'];
      for (const [i, id] of fields.entries()) await tab.locator('#' + id).fill(values[i]);
      await tab.locator('#max_rep_range').blur();
      await loadPlan(tab, true);
      await check(tab, values);
    }
    const initial = await page.locator('meta[name="ht-generation"]').getAttribute('content');
    // Leave a live confirmation open. Its own initial check finishes before
    // Erase, so only the other tab's notification can invalidate it here.
    const listening = await context.newPage();
    await listening.goto(ROUTES.HOME);
    await waitForPageReady(listening);
    await openErase(listening);
    const staleRequests: string[] = [];
    listening.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (path === '/' || path === '/erase-data') staleRequests.push(path);
    });

    await page.goto(ROUTES.HOME);
    await openErase(page);
    const reloaded = nextDocument(page);
    await confirmErase(page).click();
    await reloaded;
    await expect(eraseReceipt(page)).toBeVisible();
    const current = await page.locator('meta[name="ht-generation"]').getAttribute('content');
    expect(current).toMatch(/^[0-9a-f]{32}$/);
    expect(current).not.toBe(initial);
    await expect(listening.getByRole('alertdialog')).toContainText('This page is out of date.');
    await renewGeneration(page.request);
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    const saved = await planData(page.request);
    // Programmatic activation also has to stop behind the inert UI.
    await eraseModalTransition(listening, 'hidden', () => confirmErase(listening).dispatchEvent('click'));
    expect(staleRequests).toEqual([]);
    expect(await planData(page.request)).toEqual(saved);
    await resetWorkoutPlan(page);

    await expect(other.getByRole('alertdialog')).toHaveCount(0);
    await other.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
    await expect(other.getByRole('alertdialog')).toContainText('This page is out of date.');
    const defaults = ['25', '3', '3', '7', '6', '8'];
    await check(other, defaults);
    for (const tab of [page, other]) {
      await loadPlan(tab);
      await check(tab, defaults);
      expect(await tab.evaluate(() => sessionStorage.getItem('hypertrophy_workout_controls_v1'))).toBeNull();
    }
  });

test.describe('Add Exercise waits for the selected exercise estimate (#1097)', () => {
  const ESTIMATE = '**/api/user_profile/estimate**';
  // Every value differs from the suggestion and from the page defaults.
  const PREVIOUS = { min_rep: '2', max_rep_range: '3', sets: '7', rir: '5', weight: '60' };
  const SUGGESTED = { weight: 42.5, sets: 4, min_rep_range: 9, max_rep_range: 11, rir: 1, rpe: 9 };
  const DEFAULTS = { weight: 25, sets: 3, min_rep_range: 6, max_rep_range: 8, rir: 3, rpe: 7 };
  const addButton = (page: Page) => page.locator(SELECTORS.ADD_EXERCISE_BTN);

  /** Hold the estimate reply, then answer with the suggestion or with a server error. */
  async function holdEstimate(page: Page, status = 200) {
    let release!: () => void;
    const held = new Promise<void>(resolve => { release = resolve; });
    let count = 0;
    await page.route(ESTIMATE, async route => {
      count += 1;
      await held;
      const { min_rep_range: min_rep, max_rep_range: max_rep, ...rest } = SUGGESTED;
      const body = status === 200
        ? { ok: true, status: 'success', data: { ...rest, min_rep, max_rep, source: 'profile', reason: 'profile', is_dumbbell: false } }
        : { ok: false, status: 'error', message: 'Injected failure', error: { code: 'INTERNAL_ERROR', message: 'Injected failure' } };
      await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
    });
    return { release, count: () => count };
  }

  /** Leave another exercise's values in the controls, select Squat and click Add while its estimate is held. */
  async function addWhileEstimateIsHeld(page: Page, status = 200) {
    await resetWorkoutPlan(page);
    await loadPlan(page);
    await selectMotionRoutine(page);
    for (const [id, value] of Object.entries(PREVIOUS)) await page.fill('#' + id, value);
    const adds: Request[] = [];
    page.on('request', request => {
      if (request.method() === 'POST' && new URL(request.url()).pathname === API_ENDPOINTS.ADD_EXERCISE) adds.push(request);
    });
    const estimate = await holdEstimate(page, status);
    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(SQUAT);
    await expect.poll(estimate.count).toBe(1);
    await addButton(page).click();
    return { adds, estimate };
  }

  const added = (page: Page) => page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === API_ENDPOINTS.ADD_EXERCISE);

  test('one click saves the selected exercise with its own six values, not the previous ones', async ({ page }) => {
    const { adds, estimate } = await addWhileEstimateIsHeld(page);
    await expect(addButton(page)).toHaveAttribute('aria-busy', 'true');
    expect(adds, 'nothing is sent while the estimate is pending').toHaveLength(0);
    expect(await planData(page.request)).toEqual([]);
    const saved = added(page);
    estimate.release();
    expect((await saved).status()).toBe(200);
    await expectToast(page, /exercise added/i);
    expect(adds).toHaveLength(1);
    expect(await planData(page.request)).toMatchObject([{ exercise: SQUAT, routine: ROUTINE_A, ...SUGGESTED }]);
    expect(await planData(page.request)).toHaveLength(1);
  });

  test('sets and weight typed during the wait are saved with the other suggested values', async ({ page }) => {
    const { adds, estimate } = await addWhileEstimateIsHeld(page);
    await page.fill('#sets', '6');
    // The weight is still being typed when the suggested values arrive.
    await page.fill('#weight', '4');
    expect(adds, 'nothing is sent while the estimate is pending').toHaveLength(0);
    estimate.release();
    await expectToast(page, 'Your changes were kept, so ' + SQUAT + ' was not added yet.');
    await expect(addButton(page)).toHaveAttribute('aria-busy', 'false');
    await expect(page.locator('#min_rep')).toHaveValue(String(SUGGESTED.min_rep_range));
    expect(adds, 'a row with an unfinished value is not sent').toHaveLength(0);
    expect(await planData(page.request)).toEqual([]);
    await page.fill('#weight', '47.5');
    const saved = added(page);
    await addButton(page).click();
    expect((await saved).status()).toBe(200);
    await expect(page.locator('#sets')).toHaveValue('6');
    await expect(page.locator('#weight')).toHaveValue('47.5');
    expect(await planData(page.request)).toMatchObject([
      { exercise: SQUAT, routine: ROUTINE_A, ...SUGGESTED, sets: 6, weight: 47.5 },
    ]);
    expect(adds).toHaveLength(1);
  });

  const NOT_ADDED = 'The exercise waiting to be added was not added.';

  /** The estimate lands while the Clear Plan or Starter Plan request is still unanswered. */
  async function landEstimateUnderHeldRequest(page: Page, adds: Request[], estimate: { release: () => void }, held: { count: () => number }) {
    await expect.poll(held.count).toBe(1);
    // Ended at the confirmation, before either reply.
    await expect(addButton(page)).toHaveAttribute('aria-busy', 'false');
    estimate.release();
    await expect(page.locator('#weight')).toHaveValue(String(SUGGESTED.weight));
    await expect(page.locator('html')).not.toHaveAttribute('data-workout-controls-busy');
    expect(adds, 'the waiting Add is not sent when its estimate lands').toHaveLength(0);
  }

  test('Clear Plan confirmed while Add waits sends no Add into the cleared plan', async ({ page }) => {
    const { adds, estimate } = await addWhileEstimateIsHeld(page);
    const clear = await holdRequest(page, '**/clear_workout_plan', 'POST');
    await moreButton(page).click();
    await page.getByRole('menuitem', { name: 'Clear Plan' }).click();
    const cleared = motionResponse(page, '/clear_workout_plan');
    await page.getByRole('dialog', { name: 'Clear Workout Plan' }).locator('#confirmClearPlanBtn').click();
    await landEstimateUnderHeldRequest(page, adds, estimate, clear);
    clear.release();
    expect((await cleared).ok()).toBe(true);
    await expectToast(page, NOT_ADDED);
    // A successful clear resets the controls, as it does with no Add waiting.
    await expect(page.locator('#weight')).toHaveValue(String(DEFAULTS.weight));
    expect(adds).toHaveLength(0);
    expect(await planData(page.request)).toEqual([]);
  });

  test('a Starter Plan generated while Add waits does not receive the earlier Add', async ({ page }) => {
    const { adds, estimate } = await addWhileEstimateIsHeld(page);
    const generation = await holdRequest(page, '**/generate_starter_plan', 'POST');
    await moreButton(page).click();
    await page.locator('#generate-plan-btn').click();
    const modal = page.locator('#generatePlanModal');
    await modal.locator('#gen-training-days').selectOption('1');
    await modal.locator('#gen-overwrite').setChecked(true);
    const generated = motionResponse(page, '/generate_starter_plan');
    const refreshed = page.waitForResponse(response => new URL(response.url()).pathname === '/get_workout_plan');
    await modal.locator('#generatePlanSubmit').click();
    await landEstimateUnderHeldRequest(page, adds, estimate, generation);
    generation.release();
    const result = await (await generated).json();
    expect(result.data.persisted).not.toBe(false);
    // The message first: it leaves the screen after three seconds.
    await expectToast(page, NOT_ADDED);
    await expect(modal).toBeHidden();
    await refreshed;
    expect(adds).toHaveLength(0);
    // Every saved row is one the generator returned, and none carries the waiting Add's values.
    const saved = await planData(page.request);
    expect(saved).toHaveLength(result.data.total_exercises);
    expect(saved.filter(row => row.weight === SUGGESTED.weight && row.sets === SUGGESTED.sets)).toEqual([]);
  });

  test('another tab overwrites with a Starter Plan while Add waits (#1100, storage fallback)', async ({ page, context }) => {
    await context.addInitScript(() => {
      Object.defineProperty(window, 'BroadcastChannel', { value: undefined });
    });
    const actor = await context.newPage();
    const { adds, estimate } = await addWhileEstimateIsHeld(page);
    await loadPlan(actor);
    await moreButton(actor).click();
    await actor.locator('#generate-plan-btn').click();
    const modal = actor.locator('#generatePlanModal');
    await modal.locator('#gen-training-days').selectOption('1');
    await modal.locator('#gen-overwrite').setChecked(true);
    const generation = await holdRequest(actor, '**/generate_starter_plan', 'POST');
    await modal.locator('#generatePlanSubmit').click();
    let generated: Promise<Response>;
    try {
      await expect.poll(generation.count).toBe(1);
      await expectToast(page, NOT_ADDED + ' Starter Plan with Overwrite started in another tab.');
      await expect(addButton(page)).toBeEnabled();
      generated = motionResponse(actor, '/generate_starter_plan');
    } finally {
      generation.release();
    }
    const { data } = await (await generated).json();
    expect(data.persisted).toBe(true);
    await expectToast(page, NOT_ADDED + ' Starter Plan with Overwrite finished in another tab.');
    await expect(planRows(page)).toHaveCount(data.total_exercises);
    estimate.release();
    await expect(page.locator('#weight')).toHaveValue(String(SUGGESTED.weight));
    await waitForWorkoutPlanReady(page);
    expect(adds).toHaveLength(0);
    expect(await planData(page.request)).toHaveLength(data.total_exercises);
    await expect(modal).toBeHidden();
  });

  test.describe('a failed estimate', () => {
    test.use({
      consoleAllowlist: { expected: [
        {
          match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
          reason: 'Chromium reports the injected estimate failure',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error: \{url: \/api\/user_profile\/estimate\?exercise=Barbell%20Squat, method: GET, status: 500, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the injected 500 on the estimate request',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error \(final\): \{url: \/api\/user_profile\/estimate\?exercise=Barbell%20Squat, method: GET, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the final failure of the estimate request, which has no retry',
        },
      ] },
    });

    test('saves nothing, says so, and lets the next click save the displayed defaults', async ({ page }) => {
      const { adds, estimate } = await addWhileEstimateIsHeld(page, 500);
      expect(adds, 'nothing is sent while the estimate is pending').toHaveLength(0);
      estimate.release();
      await expectToast(page, 'Suggested values for ' + SQUAT + ' could not be loaded, so it was not added.');
      await expect(addButton(page)).toBeEnabled();
      await expect(addButton(page)).toHaveAttribute('aria-busy', 'false');
      expect(adds).toHaveLength(0);
      expect(await planData(page.request)).toEqual([]);
      await expect(page.locator('#weight')).toHaveValue('25');
      await expect(page.locator('#sets')).toHaveValue('3');
      const saved = added(page);
      await addButton(page).click();
      expect((await saved).status()).toBe(200);
      expect(await planData(page.request)).toMatchObject([{ exercise: SQUAT, routine: ROUTINE_A, ...DEFAULTS }]);
      expect(adds).toHaveLength(1);
    });
  });
});

test.describe('Default workout weights by equipment (#1076)', () => {
  const PUSH_UP = 'Incline Push Up';
  const TRX_PUSHUP = 'TRX Pushup';
  const BAND_ROW = 'Band Row';
  const VITRUVIAN_PRESS = 'Vitruvian Bench Press';
  const ESTIMATE = '/api/user_profile/estimate';
  const UNITS = '/api/user_profile/measurement_system';
  const WARNING = 'Suggested values could not be loaded. Default values are shown. Check them before adding.';
  const GENERIC = { weight: '25', sets: '3', min_rep: '6', max_rep_range: '8', rir: '3', rpe: '7' };
  const NO_ADDED_LOAD = { ...GENERIC, weight: '0' };
  const SAVED = {
    exercise: PUSH_UP, routine: ROUTINE_A, weight: 0, sets: 3, min_rep_range: 6, max_rep_range: 8, rir: 3, rpe: 7,
  };
  // The server's reply when it failed before it read the exercise's equipment.
  const UNREAD_EXERCISE = {
    weight: 25, sets: 3, min_rep: 6, max_rep: 8, rir: 3, rpe: 7, source: 'default', reason: 'default_missing',
    is_dumbbell: false, trace: { source: 'default', steps: [{ label: 'Default starting point', value: '25 kg × 6–8' }] },
  };
  const INJECTED_500 = { status: 500, json: {
    ok: false, status: 'error', message: 'Injected failure', error: { code: 'INTERNAL_ERROR', message: 'Injected failure' },
  } };

  const addButton = (page: Page) => page.locator(SELECTORS.ADD_EXERCISE_BTN);
  const exercise = (page: Page) => page.locator(SELECTORS.EXERCISE_SEARCH);
  const storedControls = (page: Page) => page.evaluate(() => sessionStorage.getItem('hypertrophy_workout_controls_v1'));

  async function openPlan(page: Page) {
    await loadPlan(page);
    expect((await chooseRoutineDay(page, 'Workout A')).ok()).toBe(true);
    await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
  }

  /** Select an exercise and wait until its estimate, or the failure of its estimate, has been handled. */
  async function select(page: Page, name: string) {
    await exercise(page).selectOption(name);
    await waitForWorkoutPlanReady(page);
  }

  async function expectControls(page: Page, values: Record<string, string>) {
    for (const [id, value] of Object.entries(values)) {
      await expect(page.locator('#' + id), id).toHaveValue(value);
    }
  }

  async function expectAddedLoadHint(page: Page, shown: boolean) {
    const hint = page.locator('#weight-load-hint');
    const weight = page.locator('#weight');
    if (shown) {
      await expect(hint).toBeVisible();
      await expect(weight).toHaveAccessibleDescription(/added load/i);
    } else {
      await expect(hint).toBeHidden();
      // A hidden description is still announced while the input refers to it.
      await expect(weight).not.toHaveAccessibleDescription(/added load/i);
    }
  }

  async function expectEstimateWarning(page: Page) {
    const toast = page.locator(SELECTORS.TOAST);
    await expect(toast).toBeVisible();
    await expect(toast).toHaveAttribute('role', 'alert');
    await expect(toast).toHaveClass(/\bbg-warning\b/);
    await expect(toast.locator('.toast-message')).toHaveText(WARNING);
  }

  function recordAdds(page: Page) {
    const adds: Request[] = [];
    page.on('request', request => {
      if (request.method() === 'POST' && new URL(request.url()).pathname === API_ENDPOINTS.ADD_EXERCISE) adds.push(request);
    });
    return adds;
  }

  /** Click Add with the displayed values, then read the one saved row from the server and from the table. */
  async function addAndExpectSaved(page: Page, weight = 0, name = PUSH_UP) {
    const added = motionResponse(page, API_ENDPOINTS.ADD_EXERCISE);
    await addButton(page).click();
    expect((await added).status()).toBe(200);
    const saved = await planData(page.request);
    expect(saved).toMatchObject([{ ...SAVED, exercise: name, weight }]);
    await expect(planRow(page, saved[0].id).locator('[data-field="weight"]')).toHaveText(String(weight));
  }

  async function importAndExpectUnscoredZero(page: Page, name: string) {
    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
    const imported = motionResponse(page, '/export_to_workout_log');
    // The page reloads itself after a successful import.
    const reloaded = page.waitForEvent('load');
    await page.locator('#import-from-plan-btn').click();
    expect((await imported).status()).toBe(200);
    await reloaded;

    const row = page.locator('.workout-log-table tr[data-log-id]');
    await expect(row).toHaveCount(1);
    await expect(row.locator('.exercise-name')).toHaveText(name);
    await expect(row.locator('.log-plan-value[data-field="planned_weight"]')).toHaveText(/^0(?:\.0)?$/);
    const { data: logs } = await (await page.request.get('/get_workout_logs')).json();
    expect(logs).toMatchObject([{ exercise: name, routine: ROUTINE_A, planned_weight: 0, scored_weight: null }]);
    return row;
  }

  /** Answer the page's estimate requests with a failure or a given estimate, at once or after release(). */
  async function answerEstimate(page: Page, reply: 'aborted' | 'HTTP 500' | object, hold = false) {
    let release!: () => void;
    const held = new Promise<void>(resolve => { release = resolve; });
    if (!hold) release();
    let count = 0;
    await page.route('**' + ESTIMATE + '**', async route => {
      count += 1;
      await held;
      if (reply === 'aborted') await route.abort();
      else if (reply === 'HTTP 500') await route.fulfill(INJECTED_500);
      else await route.fulfill({ json: { ok: true, status: 'success', data: reply } });
    });
    return { release, count: () => count };
  }

  /** Clear the plan through its dialog and return the reply. */
  async function confirmClearPlan(page: Page) {
    const modal = page.locator('#clearPlanModal');
    // Bootstrap ignores hide() until the dialog's opening transition has ended.
    await modal.evaluate(element => {
      element.addEventListener('shown.bs.modal', () => element.setAttribute('data-test-shown', 'true'), { once: true });
    });
    await moreButton(page).click();
    await page.getByRole('menuitem', { name: 'Clear Plan' }).click();
    await expect(modal).toHaveAttribute('data-test-shown', 'true');
    const cleared = motionResponse(page, '/clear_workout_plan');
    await modal.locator('#confirmClearPlanBtn').click();
    const response = await cleared;
    await expect(modal).toBeHidden();
    return response;
  }

  async function expectClearedSelection(page: Page) {
    await expect(exercise(page)).toHaveValue('');
    await expect(page.locator('#exercise_button .wpdd-button-text')).toHaveText('Select Exercise');
    await expect(exercise(page).locator('option[value=""]')).toHaveCount(1);
    await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
    await expect(page.locator('#routine-day')).toHaveValue('Workout A');
    await expectControls(page, GENERIC);
    await expectAddedLoadHint(page, false);
    expect(await storedControls(page), 'the stored controls record is absent').toBeNull();
  }

  async function expectAddAsksForExercise(page: Page, adds: Request[]) {
    await addButton(page).click();
    await expectToast(page, 'Please select: Exercise');
    expect(adds, 'an Add without an exercise sends nothing').toHaveLength(0);
    expect(await planData(page.request)).toEqual([]);
  }

  async function withImperialUnits(page: Page, check: () => Promise<void>) {
    const units = (await (await page.request.get(UNITS)).json()).data.measurement_system;
    try {
      await planPost(page.request, UNITS, { measurement_system: 'imperial' });
      await openPlan(page);
      await expect(page.locator('label[for="weight"] [data-entry-unit]')).toHaveText('lb');
      await check();
    } finally {
      await planPost(page.request, UNITS, { measurement_system: units });
    }
  }

  test.beforeEach(async ({ page }) => {
    await resetWorkoutPlan(page);
    await openPlan(page);
  });

  test.afterEach(async ({ page }) => {
    await resetWorkoutPlan(page);
  });

  test('an empty profile suggests 0 with the added-load hint, and Add saves 0', async ({ page }) => {
    await select(page, PUSH_UP);
    await expectControls(page, NO_ADDED_LOAD);
    await expectAddedLoadHint(page, true);
    await addAndExpectSaved(page);
  });

  test('switching Barbell, Bodyweight, Barbell shows 25, 0, 25 and the hint only for Bodyweight', async ({ page }) => {
    for (const [name, values, hint] of [
      [SQUAT, GENERIC, false], [PUSH_UP, NO_ADDED_LOAD, true], [SQUAT, GENERIC, false],
    ] as const) {
      await select(page, name);
      await expectControls(page, values);
      await expectAddedLoadHint(page, hint);
    }
  });

  test('#1098 TRX and Band show 0, Vitruvian shows 25, and only Band shows the resistance hint', async ({ page }) => {
    const hint = page.locator('#weight-load-hint');
    const weight = page.locator('#weight');
    const bandHint = '(band resistance, if known)';
    for (const [name, values, hinted] of [
      [TRX_PUSHUP, NO_ADDED_LOAD, false],
      [BAND_ROW, NO_ADDED_LOAD, true],
      [VITRUVIAN_PRESS, GENERIC, false],
      [BAND_ROW, NO_ADDED_LOAD, true],
    ] as const) {
      await select(page, name);
      await expectControls(page, values);
      if (hinted) {
        await expect(hint).toBeVisible();
        await expect(hint).toHaveText(bandHint);
        await expect(weight).toHaveAccessibleDescription(bandHint);
      } else {
        await expect(hint).toBeHidden();
        await expect(weight).not.toHaveAttribute('aria-describedby', /weight-load-hint/);
      }
    }
    await select(page, '');
    await expect(hint).toBeHidden();
    await expect(weight).not.toHaveAttribute('aria-describedby', /weight-load-hint/);
  });

  test('a default reply for an exercise the server could not read shows 0 and the warning', async ({ page }) => {
    const estimate = await answerEstimate(page, UNREAD_EXERCISE);
    await select(page, PUSH_UP);
    await expectEstimateWarning(page);
    expect(estimate.count()).toBe(1);
    await expectControls(page, NO_ADDED_LOAD);
    await expectAddedLoadHint(page, true);
  });

  test('a weight typed after the selection is saved', async ({ page }) => {
    await select(page, PUSH_UP);
    await expect(page.locator('#weight')).toHaveValue('0');
    await page.fill('#weight', '12');
    await addAndExpectSaved(page, 12);
  });

  test('Clear Plan clears the exercise and keeps the routine, and selecting it again shows 0', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    const adds = recordAdds(page);
    await select(page, PUSH_UP);
    await expectControls(page, NO_ADDED_LOAD);
    expect((await confirmClearPlan(page)).ok()).toBe(true);
    await expectClearedSelection(page);
    await expectAddAsksForExercise(page, adds);
    await select(page, PUSH_UP);
    await expectControls(page, NO_ADDED_LOAD);
    await expectAddedLoadHint(page, true);
    await addAndExpectSaved(page);
  });

  test('Clear Plan clears the exercise before the first list rebuild adds an empty option', async ({ page }) => {
    const catalog = await holdRequest(page, '**/get_all_exercises', 'GET');
    try {
      await loadPlan(page);
      await selectMotionRoutine(page);
      const adds = recordAdds(page);
      await expect(exercise(page).locator('option[value=""]'), 'precondition: the server-rendered list').toHaveCount(0);
      await select(page, PUSH_UP);
      await expect(page.locator('#weight')).toHaveValue('0');
      expect((await confirmClearPlan(page)).ok()).toBe(true);
      expect(catalog.count(), 'the list rebuild is still waiting').toBeGreaterThan(0);
      await expectClearedSelection(page);
      await expectAddAsksForExercise(page, adds);
    } finally {
      catalog.release();
    }
  });

  test('Clear Filters and a reload keep a displayed weight of 0', async ({ page }) => {
    await select(page, PUSH_UP);
    await expectControls(page, NO_ADDED_LOAD);
    await page.locator(SELECTORS.CLEAR_FILTERS_BTN).click();
    await expectToast(page, 'Filters cleared successfully');
    await expect(exercise(page)).toHaveValue('');
    await expectControls(page, NO_ADDED_LOAD);
    await expectAddedLoadHint(page, false);
    await loadPlan(page, true);
    await waitForWorkoutPlanReady(page);
    await expectControls(page, NO_ADDED_LOAD);
  });

  test('importing the saved row into Workout Log keeps a planned weight of 0', async ({ page }) => {
    await planPost(page.request, '/clear_workout_log');
    try {
      await select(page, PUSH_UP);
      await expect(page.locator('#weight')).toHaveValue('0');
      await addAndExpectSaved(page);
      await importAndExpectUnscoredZero(page, PUSH_UP);
    } finally {
      await planPost(page.request, '/clear_workout_log');
    }
  });

  test('#1098 importing and scoring a TRX exercise changes the last set from planned zero to scored zero', async ({ page }) => {
    await planPost(page.request, '/clear_workout_log');
    try {
      await select(page, TRX_PUSHUP);
      await expectControls(page, NO_ADDED_LOAD);
      await addAndExpectSaved(page, 0, TRX_PUSHUP);
      const row = await importAndExpectUnscoredZero(page, TRX_PUSHUP);

      async function saveScore(field: 'scored_max_reps' | 'scored_weight', value: string) {
        const cell = row.locator('td[data-field="' + field + '"]');
        await cell.locator('.log-trigger').click();
        const input = cell.locator('input[type="number"]');
        await input.fill(value);
        const saved = motionResponse(page, '/update_workout_log');
        await input.press('Enter');
        expect((await saved).ok()).toBe(true);
        await expect(cell.locator('.editable-text')).toHaveText(value);
      }

      await saveScore('scored_max_reps', '8');
      const planned = await page.request.get(ESTIMATE, { params: { exercise: TRX_PUSHUP } });
      expect(planned.ok()).toBe(true);
      expect((await planned.json()).data).toMatchObject({
        source: 'log', weight: 0, min_rep: 8, max_rep: 8, trace: { weight_basis: 'planned' },
      });

      await saveScore('scored_weight', '0');
      await openPlan(page);
      const scored = page.waitForResponse(response => {
        const url = new URL(response.url());
        return url.pathname === ESTIMATE && url.searchParams.get('exercise') === TRX_PUSHUP;
      });
      await select(page, TRX_PUSHUP);
      const response = await scored;
      expect(response.ok()).toBe(true);
      expect((await response.json()).data).toMatchObject({
        source: 'log', weight: 0, min_rep: 8, max_rep: 8, trace: { weight_basis: 'scored' },
      });
      await expectControls(page, { ...NO_ADDED_LOAD, min_rep: '8', max_rep_range: '8' });
      await expect(page.locator('#workout-estimate-provenance')).toContainText('from your last set');
    } finally {
      await planPost(page.request, '/clear_workout_log');
    }
  });

  test('imperial units show 0 lb for Bodyweight and the converted default for Barbell', async ({ page }) => {
    await withImperialUnits(page, async () => {
      await select(page, SQUAT);
      const pounds = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2, useGrouping: false }).format(25 / 0.45359237);
      await expectControls(page, { ...GENERIC, weight: pounds });
      await expectAddedLoadHint(page, false);
      await select(page, PUSH_UP);
      await expectControls(page, NO_ADDED_LOAD);
      await expectAddedLoadHint(page, true);
      await addAndExpectSaved(page);
    });
  });

  test.describe('when the estimate request fails', () => {
    test.use({
      consoleAllowlist: { expected: [
        {
          match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
          reason: 'Chromium reports the injected estimate failure',
        },
        {
          match: 'Failed to load resource: net::ERR_FAILED',
          reason: 'Chromium reports the aborted estimate request',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error: \{url: \/api\/user_profile\/estimate\?exercise=(?:Incline%20Push%20Up|Barbell%20Squat), method: GET, status: 500, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the injected 500 on the estimate request',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error \(final\): \{url: \/api\/user_profile\/estimate\?exercise=(?:Incline%20Push%20Up|Barbell%20Squat), method: GET, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the final failure of the estimate request, which has no retry',
        },
      ] },
    });

    for (const failure of ['aborted', 'HTTP 500'] as const) {
      test(`Bodyweight shows 0 and a warning, and Add saves 0 (${failure})`, async ({ page }) => {
        await answerEstimate(page, failure);
        await select(page, PUSH_UP);
        await expectEstimateWarning(page);
        await expectControls(page, NO_ADDED_LOAD);
        await expectAddedLoadHint(page, true);
        await expect(addButton(page)).toBeEnabled();
        await addAndExpectSaved(page);
      });

      test(`Barbell shows the generic 25 and the warning (${failure})`, async ({ page }) => {
        await answerEstimate(page, failure);
        await select(page, SQUAT);
        await expectEstimateWarning(page);
        await expectControls(page, GENERIC);
        await expectAddedLoadHint(page, false);
        await expect(addButton(page)).toBeEnabled();
      });
    }

    test('a waiting Add saves nothing and keeps its own message, then the next click saves 0', async ({ page }) => {
      const adds = recordAdds(page);
      await page.locator('#toast-body').evaluate(body => {
        const shown: string[] = [];
        Object.assign(window, { shownToasts: shown });
        new MutationObserver(() => shown.push(body.querySelector('.toast-message')?.textContent ?? ''))
          .observe(body, { childList: true, subtree: true });
      });
      const estimate = await answerEstimate(page, 'HTTP 500', true);
      await exercise(page).selectOption(PUSH_UP);
      await expect.poll(estimate.count).toBe(1);
      await addButton(page).click();
      await expect(addButton(page)).toHaveAttribute('aria-busy', 'true');
      estimate.release();
      const notAdded = `Suggested values for ${PUSH_UP} could not be loaded, so it was not added.`;
      await expectToast(page, notAdded);
      await expect(addButton(page)).toBeEnabled();
      await expectControls(page, NO_ADDED_LOAD);
      expect(adds, 'the waiting Add is not sent').toHaveLength(0);
      expect(await planData(page.request)).toEqual([]);
      await addAndExpectSaved(page);
      expect(adds).toHaveLength(1);
      const shown = await page.evaluate(() => (window as unknown as { shownToasts: string[] }).shownToasts);
      expect(shown[0], 'the recorder saw the first message').toContain(notAdded);
      expect(shown, 'the message of the waiting Add is the only alert about the failure').not.toContain(WARNING);
    });

    test('a weight typed before the failure is kept', async ({ page }) => {
      const estimate = await answerEstimate(page, 'HTTP 500', true);
      await exercise(page).selectOption(PUSH_UP);
      await expect.poll(estimate.count).toBe(1);
      await page.fill('#weight', '12');
      estimate.release();
      await expectEstimateWarning(page);
      await waitForWorkoutPlanReady(page);
      await expectControls(page, { ...GENERIC, weight: '12' });
      await addAndExpectSaved(page, 12);
    });

    test('imperial units show 0 lb, and Add saves 0', async ({ page }) => {
      await withImperialUnits(page, async () => {
        await answerEstimate(page, 'HTTP 500');
        await select(page, PUSH_UP);
        await expectEstimateWarning(page);
        await expectControls(page, NO_ADDED_LOAD);
        await expectAddedLoadHint(page, true);
        await addAndExpectSaved(page);
      });
    });
  });

  test.describe('when Clear Plan fails', () => {
    test.use({
      consoleAllowlist: { expected: [
        {
          match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
          reason: 'Chromium reports the injected Clear Plan failure',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error: \{url: \/clear_workout_plan, method: POST, status: 500, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the injected 500 on the Clear Plan request',
        },
        {
          match: /^\[req_[0-9a-z_]+\] API Error \(final\): \{url: \/clear_workout_plan, method: POST, error: Object\}$/,
          reason: 'fetch-wrapper.js reports the final failure of the Clear Plan request',
        },
        {
          match: /^Error clearing workout plan: \{code: INTERNAL_ERROR, message: Injected failure, requestId: req_[0-9a-z_]+\}$/,
          reason: 'exercises.js reports the failed Clear Plan',
        },
      ] },
    });

    test('the exercise, the six values and the hint stay as they were', async ({ page }) => {
      const typed = { weight: '12.5', sets: '5', min_rep: '9', max_rep_range: '11', rir: '2', rpe: '8' };
      await select(page, PUSH_UP);
      await expect(page.locator('#weight')).toHaveValue('0');
      for (const [id, value] of Object.entries(typed)) await page.fill('#' + id, value);
      const record = await storedControls(page);
      expect(record).not.toBeNull();
      await page.route('**/clear_workout_plan', route => route.fulfill(INJECTED_500));
      expect((await confirmClearPlan(page)).status()).toBe(500);
      await expectToast(page, 'Unable to clear workout plan: Injected failure');
      await expect(exercise(page)).toHaveValue(PUSH_UP);
      await expect(page.locator('#routine')).toHaveValue(ROUTINE_A);
      await expectControls(page, typed);
      await expectAddedLoadHint(page, true);
      expect(await storedControls(page)).toBe(record);
    });
  });
});

test('Clear Plan in another tab removes the open editor without saving its draft (#1100)', async ({ page, context }) => {
  await resetWorkoutPlan(page);
  await addPlanRow(page.request, ROUTINE_A, SQUAT);
  await loadPlan(page);
  const actor = await context.newPage();
  await loadPlan(actor);
  const field = planRows(page).locator('[data-field="sets"]');
  await field.getByRole('button').click();
  await field.getByRole('spinbutton').fill('8');
  const edits: Request[] = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/update_exercise') edits.push(request);
  });
  await clearFromPlanPage(actor);
  await expectToast(page, 'Clear Plan finished in another tab.');
  await expect(page.locator('#liveToast')).toHaveClass(/bg-warning/);
  await expect(page.locator('#workout')).toHaveAttribute('data-plan-state', 'empty');
  await expect(planRows(page)).toHaveCount(0);
  expect(await planData(page.request)).toEqual([]);
  expect(edits).toHaveLength(0);
});

async function clearFromPlanPage(actor: Page) {
  await moreButton(actor).click();
  await actor.getByRole('menuitem', { name: 'Clear Plan' }).click();
  const cleared = motionResponse(actor, '/clear_workout_plan');
  await actor.locator('#confirmClearPlanBtn').click();
  expect((await cleared).ok()).toBe(true);
}

test.describe('An edit of a row that is no longer in the plan (#1100)', () => {
  const GONE = 'This exercise is no longer in the plan. Nothing was saved, and the list is reloading.';
  const REFUSED = '(update_exercise|replace_exercise)';
  test.use({
    consoleAllowlist: { expected: [
      {
        match: 'Failed to load resource: the server responded with a status of 404 (NOT FOUND)',
        reason: 'Chromium reports the refused edit of a row that another tab removed',
      },
      {
        match: new RegExp('^\\[req_[0-9a-z_]+\\] API Error: \\{url: /' + REFUSED + ', method: POST, status: 404, error: Object\\}$'),
        reason: 'fetch-wrapper.js reports the 404 for the row that is gone',
      },
      {
        match: new RegExp('^\\[req_[0-9a-z_]+\\] API Error \\(final\\): \\{url: /' + REFUSED + ', method: POST, error: Object\\}$'),
        reason: 'fetch-wrapper.js reports the final failure for the same 404',
      },
    ] },
  });

  /** One Squat row on a loaded Plan page. The page keeps showing it whatever the server does next. */
  async function pageWithOneRow(page: Page) {
    await resetWorkoutPlan(page);
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    const [squat] = await planData(page.request);
    await loadPlan(page);
    await expect(planRow(page, squat.id)).toBeVisible();
    return squat;
  }

  test('a tab that misses the Clear Plan notice gets NOT_FOUND on its inline edit', async ({ page, context }) => {
    // Observe delivery but keep both phases from the Plan listener. Other channels work normally.
    await page.addInitScript(() => {
      window.BroadcastChannel = class extends BroadcastChannel {
        constructor(name: string) {
          super(name);
          if (name === 'ht:plan-replaced') this.addEventListener('message', event => {
            event.stopImmediatePropagation();
            document.documentElement.dataset.missed = event.data.phase;
          });
        }
      };
    });
    const squat = await pageWithOneRow(page);
    const actor = await context.newPage();
    await loadPlan(actor);
    await clearFromPlanPage(actor);
    await expect(page.locator('html')).toHaveAttribute('data-missed', 'finished');
    const field = planRow(page, squat.id).locator('[data-field="weight"]');
    await field.getByRole('button').click();
    const editor = field.getByRole('spinbutton');
    await editor.fill('77');
    const update = motionResponse(page, '/update_exercise');
    await editor.press('Enter');
    const refused = await update;
    expect(refused.status()).toBe(404);
    expect(await refused.json()).toMatchObject({ ok: false, error: { code: 'NOT_FOUND' } });
    await expectToast(page, GONE);
    await expect(planRows(page)).toHaveCount(0);
    expect(await planData(page.request)).toEqual([]);
  });

  test('an inline edit after Clear Plan from another tab is refused, says so and reloads the list', async ({ page }) => {
    const squat = await pageWithOneRow(page);
    // The other tab: the same browser context clears the plan. This page is not told.
    await resetWorkoutPlan(page);
    await expect(planRow(page, squat.id)).toBeVisible();

    const field = planRow(page, squat.id).locator('[data-field="sets"]');
    await field.getByRole('button').click();
    const editor = field.getByRole('spinbutton');
    await editor.fill('4');
    const update = page.waitForResponse(response => new URL(response.url()).pathname === '/update_exercise');
    await editor.press('Enter');

    expect((await update).status()).toBe(404);
    await expectToast(page, GONE);
    await expect(planRows(page)).toHaveCount(0);
    expect(await planData(page.request)).toEqual([]);
  });

  test('a swap after a Backup Restore from another tab is refused and the restored row is shown unchanged', async ({ page }) => {
    const squat = await pageWithOneRow(page);
    // The other tab: save a backup and restore it. Every row gets a new id.
    const saved = await planPost(page.request, '/api/backups', { name: 'Issue 1100' });
    await planPost(page.request, '/api/backups/' + saved.data.id + '/restore');
    const [restored] = await planData(page.request);
    expect(restored.id).not.toBe(squat.id);
    await expect(planRow(page, squat.id)).toBeVisible();

    const swap = page.waitForResponse(response => new URL(response.url()).pathname === API_ENDPOINTS.REPLACE_EXERCISE);
    await planRow(page, squat.id).locator('.btn-swap').click();

    expect((await swap).status()).toBe(404);
    await expectToast(page, GONE);
    await expect(planRow(page, squat.id)).toHaveCount(0);
    await expect(planRow(page, restored.id)).toBeVisible();
    expect(await planData(page.request)).toEqual([restored]);
  });
});
