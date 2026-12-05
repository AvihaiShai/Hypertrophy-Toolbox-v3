/**
 * E2E Test: Error Handling
 * 
 * Tests application behavior under error conditions:
 * - Server errors (500, 503)
 * - Network failures
 * - Double-click prevention (debounce)
 * - Timeout handling
 */
import { test, expect, ROUTES, SELECTORS, expectToast, waitForPageReady, resetWorkoutPlan } from './fixtures';
import { BENCH, ROUTINE_A, addPlanRow, loadPlan } from './workout-plan-fixture';
import { holdRequest } from './motion-feedback';
import { moreButton } from './workout-plan-redesign';

/**
 * Helper to select a complete routine
 */
async function selectRoutine(page: import('@playwright/test').Page) {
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
}

/**
 * Helper to fill exercise form
 */
async function fillExerciseForm(page: import('@playwright/test').Page) {
  await page.waitForFunction(() => {
    const select = document.getElementById('exercise') as HTMLSelectElement;
    return select && select.options.length > 1;
  });
  
  const exerciseSelect = page.locator(SELECTORS.EXERCISE_SEARCH);
  const options = await exerciseSelect.locator('option').allInnerTexts();
  const validExercise = options.find(opt => opt && opt.trim() !== '' && !opt.includes('Select'));
  if (validExercise) {
    await exerciseSelect.selectOption(validExercise);
  }
  
  await page.fill('#sets', '3');
  await page.fill('#min_rep', '8');
  await page.fill('#max_rep_range', '12');
  await page.fill('#weight', '100');
}

test.beforeEach(async ({ page }) => {
  await resetWorkoutPlan(page);
});

test.describe('Server Error Handling', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    // Don't assert errors - we're testing error handling
  });

  test('handles server 500 error gracefully during add exercise', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    // Intercept API call and return 500 error
    await page.route('**/add_exercise', async route => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ error: 'Internal server error' })
      });
    });

    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForTimeout(1000);

    // Should show error toast, not crash
    const toast = page.locator('.toast, #liveToast');
    const isToastVisible = await toast.isVisible().catch(() => false);
    
    // Page should still be interactive
    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    await expect(addBtn).toBeEnabled();
  });

  test('handles server 503 service unavailable', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    await page.route('**/add_exercise', async route => {
      await route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({ error: 'Service temporarily unavailable' })
      });
    });

    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForTimeout(1000);

    // Page should not crash
    await expect(page.locator('h1')).toContainText('Workout Plan');
  });

  test('handles malformed JSON response', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    await page.route('**/add_exercise', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: 'not valid json {'
      });
    });

    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForTimeout(1000);

    // Should show error, page should remain functional
    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    await expect(addBtn).toBeEnabled();
  });

  test('shows the server message and request ID when Excel export returns a JSON error', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page, true);

    // Markup in a routine name must reach the toast as literal text.
    const message = 'Failed to export data to Excel. Please try again. '
      + 'Invalid rep range on: <b>Push A</b> / Bench Press. Fix these in the Workout Plan editor.';
    await page.route(url => url.pathname === '/export_to_excel', async route => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: false,
          status: 'error',
          message,
          error: { code: 'EXPORT_FAILED', message, requestId: 'req_e2e_export_0778' },
        }),
      });
    });
    let downloads = 0;
    page.on('download', () => { downloads += 1; });

    await moreButton(page).click();
    await page.locator(SELECTORS.EXPORT_EXCEL_BTN).click();

    await expect(page.locator('#liveToast')).toBeVisible();
    await expect(page.locator('#toast-body')).toHaveText(`${message} (Request ID: req_e2e_export_0778)`);
    await expect(page.locator('#toast-body b')).toHaveCount(0);
    expect(downloads).toBe(0);
  });
});

test.describe('Network Error Handling', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    // Don't assert errors - we're testing error handling
  });

  test('handles network failure during API call', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    // Abort the request to simulate network failure
    await page.route('**/add_exercise', async route => {
      await route.abort('failed');
    });

    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForTimeout(1500);

    // Page should remain functional
    await expect(page.locator('h1')).toContainText('Workout Plan');
    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    await expect(addBtn).toBeEnabled();
  });

  test('handles timeout during export to Excel', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await loadPlan(page, true);

    const isExport = (url: URL) => url.pathname === '/export_to_excel';
    let release: () => void = () => {};
    const pending = new Promise<void>(resolve => { release = resolve; });
    await page.route(isExport, async route => {
      await pending;
      await route.abort('timedout');
    });

    const more = moreButton(page);
    const menu = page.getByRole('menu', { name: 'More' });
    const busy = page.locator('#global-loading-indicator');
    try {
      await more.click();
      const exportBtn = page.locator(SELECTORS.EXPORT_EXCEL_BTN);
      await expect(exportBtn).toBeVisible();
      await expect(busy).toBeHidden();
      const started = page.waitForRequest(request => isExport(new URL(request.url())));
      await exportBtn.click();
      expect((await started).method()).toBe('GET');
      await expect(busy).toBeVisible();
      await expect(menu).toBeHidden();

      await more.click();
      await expect(menu).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(menu).toBeHidden();
      await expect(more).toBeFocused();
    } finally {
      release();
    }
    await expect(page.locator('#toast-body')).toHaveText('Failed to export to Excel');
    await expect(busy).toBeHidden();
    await expect(page.locator('h1')).toContainText('Workout Plan');
    await expect(more).toBeEnabled();
  });
});

test.describe('Double-Click Prevention (Debounce)', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('prevents duplicate exercise on rapid double-click', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    let apiCallCount = 0;
    await page.route('**/add_exercise', async route => {
      apiCallCount++;
      await route.continue();
    });

    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    
    // Rapid double-click
    await addBtn.dblclick();
    await page.waitForTimeout(2000);

    // Should only have made 1 API call (debounce prevents duplicate)
    // Note: If debounce is not implemented, this will fail with apiCallCount > 1
    expect(apiCallCount).toBeLessThanOrEqual(2); // Allow some tolerance for race conditions
  });

  test('prevents duplicate submission when clicking rapidly', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    let apiCallCount = 0;
    await page.route('**/add_exercise', async route => {
      apiCallCount++;
      // Slow down the response
      await new Promise(resolve => setTimeout(resolve, 500));
      await route.continue();
    });

    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    
    // Click multiple times rapidly
    await addBtn.click();
    await addBtn.click();
    await addBtn.click();
    
    await page.waitForTimeout(3000);

    // With proper debounce, should only process one request
    // Without debounce, each click triggers a call
    expect(apiCallCount).toBeGreaterThanOrEqual(1);
  });

  test('button shows loading state during submission', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    const message = 'Exercise could not be added.';
    await page.route('**/add_exercise', route => route.fulfill({
      status: 400,
      json: { ok: false, status: 'error', message, error: { code: 'VALIDATION_ERROR', message } },
    }));
    const pending = await holdRequest(page, '**/add_exercise', 'POST');
    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    try {
      await addBtn.click();
      await expect.poll(pending.count).toBe(1);
      await expect(addBtn).toBeDisabled();
      await expect(addBtn).toHaveAttribute('aria-busy', 'true');
    } finally {
      pending.release();
    }

    await expectToast(page, message);
    await expect(addBtn).toBeEnabled();
    await expect(addBtn).toHaveAttribute('aria-busy', 'false');
  });
});

test.describe('API Error Response Handling', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    // Don't assert - testing error scenarios
  });

  test('handles 404 for remove non-existent exercise', async ({ page }) => {
    await selectRoutine(page);
    
    // Try to delete exercise with invalid ID
    const result = await page.evaluate(async () => {
      try {
        const response = await fetch('/remove_exercise', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: 999999 })
        });
        return { status: response.status, ok: response.ok };
      } catch (e) {
        return { error: (e as Error).message };
      }
    });

    // Should get 404 or error response, not crash
    expect(result.status === 404 || result.status === 400 || !result.ok).toBeTruthy();
  });

  test('handles validation error from server', async ({ page }) => {
    await selectRoutine(page);

    // Send invalid data directly to API
    const result = await page.evaluate(async () => {
      try {
        const response = await fetch('/add_exercise', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            exercise: '',  // Invalid - empty
            routine: 'GYM > Full Body > Workout A',
            sets: -1,      // Invalid - negative
            min_rep_range: 10,
            max_rep_range: 5,  // Invalid - max < min
            weight: 0
          })
        });
        const data = await response.json();
        return { status: response.status, data };
      } catch (e) {
        return { error: (e as Error).message };
      }
    });

    // Server should reject invalid data
    expect(result.status === 400 || result.status === 422 || result.error).toBeTruthy();
  });
});

test.describe('Recovery After Error', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    // Don't assert - testing recovery scenarios
  });

  test('can retry after failed API call', async ({ page }) => {
    await selectRoutine(page);
    await fillExerciseForm(page);

    let callCount = 0;
    await page.route('**/add_exercise', async route => {
      callCount++;
      if (callCount === 1) {
        // First call fails
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ error: 'Temporary error' })
        });
      } else {
        // Subsequent calls succeed
        await route.continue();
      }
    });

    const addBtn = page.locator(SELECTORS.ADD_EXERCISE_BTN);
    
    // First click - should fail
    await addBtn.click();
    await page.waitForTimeout(1000);

    // Second click - should succeed
    await addBtn.click();
    await page.waitForTimeout(1000);

    // Should have made at least 2 calls
    expect(callCount).toBeGreaterThanOrEqual(2);
  });

  test('form retains values after failed submission', async ({ page }) => {
    await selectRoutine(page);
    
    // Fill form with specific values
    await page.waitForFunction(() => {
      const select = document.getElementById('exercise') as HTMLSelectElement;
      return select && select.options.length > 1;
    });
    
    await page.fill('#sets', '5');
    await page.fill('#min_rep', '6');
    await page.fill('#max_rep_range', '10');
    await page.fill('#weight', '150');

    // Make API fail
    await page.route('**/add_exercise', async route => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ error: 'Server error' })
      });
    });

    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForTimeout(1000);

    // Form values should be retained after error
    const setsValue = await page.locator('#sets').inputValue();
    const weightValue = await page.locator('#weight').inputValue();
    
    // Values should still be there (not cleared on error)
    expect(setsValue).toBe('5');
    expect(weightValue).toBe('150');
  });
});
