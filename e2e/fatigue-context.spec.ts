/**
 * E2E Test: Advisory Fatigue Context (Phase 2D-A)
 *
 * Covers the two UI surfaces:
 * - Configuration settings: an independent fatigue-context toggle (separate from
 *   Learned Calibration), persisted via the real backend.
 * - Workout Controls: a neutral "Fatigue context" chip + an advisory section
 *   rendered INSIDE "show the math", below the strength evidence. The estimate
 *   is mocked so the additive `fatigue_context` block is deterministic.
 *
 * Guardrails asserted: the advisory layer never changes the suggested
 * weight/reps inputs, always carries "This does not change your suggestion.",
 * and is hidden entirely when the estimate omits the block. See
 * docs/user_profile/LEARNED_CALIBRATION_PLAN.md §"Phase 2D-A".
 */
import { test, expect } from './console-guard';
import { ROUTES, SELECTORS, waitForPageReady } from './fixtures';
import { expectedHttpError, observeWrites, readSuccess, reply } from './profile-state-fixture';
import type { Page } from '@playwright/test';

const FATIGUE_CONTEXT_SETTINGS = '/api/user_profile/fatigue_context_settings';
const CALIBRATION_SETTINGS = '/api/user_profile/calibration_settings';
const ESTIMATE = '/api/user_profile/estimate';

// Settings persist in the shared DB — force the toggle back off around each test.
test.beforeEach(async ({ page }) => {
  await page.request.post(FATIGUE_CONTEXT_SETTINGS, { data: { enabled: false } });
});
test.afterEach(async ({ page }) => {
  await page.request.post(FATIGUE_CONTEXT_SETTINGS, { data: { enabled: false } });
});

function estimateWithFatigue(fatigueContext: unknown) {
  return {
    ok: true,
    status: 'success',
    data: {
      weight: 60,
      sets: 3,
      min_rep: 6,
      max_rep: 8,
      rir: 3,
      rpe: 7,
      source: 'profile',
      reason: 'profile',
      is_dumbbell: false,
      trace: {
        source: 'profile',
        steps: [{ label: 'Reference lift', value: '60 kg × 8', detail: 'Direct match' }],
      },
      ...(fatigueContext ? { fatigue_context: fatigueContext } : {}),
    },
  };
}

async function selectFirstExercise(page: Page): Promise<void> {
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

  const estimateDone = page.waitForResponse((r) => r.url().includes(ESTIMATE));
  await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption('Barbell Bench Press');
  await estimateDone;
}

test.describe('Fatigue Context — Configuration settings', () => {
  test('enables independently of learned calibration', async ({ page }) => {
    await page.request.post(CALIBRATION_SETTINGS, { data: { mode: 'off' } });
    await page.goto(ROUTES.CONFIGURATION);
    await waitForPageReady(page);

    const section = page.locator('.profile-fatigue-context');
    await expect(section).toBeVisible();
    await expect(section).toContainText('Fatigue Context');

    const enabled = section.locator('input[name="fatigue_context_enabled"]');
    const source = section.locator('select[name="fatigue_context_source"]');
    const period = section.locator('select[name="fatigue_context_period"]');
    await expect(enabled).not.toBeChecked();
    await expect(source).toBeDisabled();
    await expect(period).toBeDisabled();

    // Enable — the lens selects unlock and the status text flips on.
    const enableResp = page.waitForResponse(
      (r) => r.url().includes(FATIGUE_CONTEXT_SETTINGS) && r.request().method() === 'POST',
    );
    await enabled.check();
    const enabledResponse = await enableResp;
    await expect(source).toBeEnabled();
    await expect(period).toBeEnabled();
    await expect(section.locator('[data-fatigue-context-text]')).toContainText('On');
    expect(enabledResponse.request().postDataJSON()).toEqual({
      enabled: true, context_source: await source.inputValue(), context_period: await period.inputValue(),
    });

    // The Learned Calibration toggle is untouched — the two are independent.
    await expect(
      page.locator('.profile-calibration input[name="calibration_mode"][value="off"]'),
    ).toBeChecked();
  });

  test.describe('rejected fatigue setting', () => {
    test.use({ consoleAllowlist: { expected: expectedHttpError('POST', 400, FATIGUE_CONTEXT_SETTINGS) } });
    test('restores both disabled selects and allows one retry', async ({ page }) => {
      await page.goto(ROUTES.CONFIGURATION);
      const toggle = page.locator('[name="fatigue_context_enabled"]');
      const writes = observeWrites(page, [FATIGUE_CONTEXT_SETTINGS]);
      const message = 'Fatigue change rejected';
      await page.route('**' + FATIGUE_CONTEXT_SETTINGS, route => route.fulfill({ status: 400, json: {
        ok: false, status: 'error', message, error: { code: 'VALIDATION_ERROR', message },
      } }), { times: 1 });
      await toggle.check();
      await expect(page.locator('main [aria-live], main [role="status"]').filter({ hasText: /rejected|failed|could not|unable/i }).first()).toBeVisible();
      await expect(toggle).not.toBeChecked();
      await expect(page.locator('[name="fatigue_context_source"]')).toBeDisabled();
      await expect(page.locator('[name="fatigue_context_period"]')).toBeDisabled();
      await toggle.check();
      await expect(page.locator('[name="fatigue_context_source"]')).toBeEnabled();
      await page.reload();
      await expect(toggle).toBeChecked();
      expect(writes).toHaveLength(2);
    });
  });

  test('persists the selected lens through turning off, reload and re-enabling', async ({ page }) => {
    await page.request.post(FATIGUE_CONTEXT_SETTINGS, {
      data: { enabled: true, context_source: 'both', context_period: 'this_week' },
    });
    await page.goto(ROUTES.CONFIGURATION);
    await waitForPageReady(page);

    const section = page.locator('.profile-fatigue-context');
    const enabled = section.locator('[name="fatigue_context_enabled"]');
    const source = section.locator('[name="fatigue_context_source"]');
    const period = section.locator('[name="fatigue_context_period"]');
    await expect(enabled).toBeChecked();
    for (const act of [() => source.selectOption('logged'), () => period.selectOption('last_4_weeks'), () => enabled.uncheck()]) {
      const saved = reply(page, FATIGUE_CONTEXT_SETTINGS, 'POST');
      await act();
      await readSuccess(await saved);
      await expect(enabled).toBeEnabled();
    }
    await page.reload();
    await expect(enabled).not.toBeChecked();
    await expect(source).toBeDisabled();
    await expect(period).toBeDisabled();
    const saved = reply(page, FATIGUE_CONTEXT_SETTINGS, 'POST');
    await enabled.check();
    expect(await readSuccess(await saved)).toMatchObject({
      enabled: true, context_source: 'logged', context_period: 'last_4_weeks',
    });
    await expect(period).toBeEnabled();
    await expect(section.locator('select[name="fatigue_context_source"]')).toHaveValue('logged');
    await expect(section.locator('select[name="fatigue_context_period"]')).toHaveValue('last_4_weeks');
  });
});

test.describe('Fatigue Context — Workout Controls', () => {
  test('shows chip + advisory below the strength math, leaving inputs unchanged', async ({
    page,
  }) => {
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(
          estimateWithFatigue({
            enabled: true,
            muscle: 'Chest',
            muscle_label: 'Chest',
            has_landmarks: true,
            source: 'both',
            period: 'this_week',
            period_label: 'This week (Mon–Sun)',
            planned: { band: 'moderate', percent_of_mrv: 60, has_landmarks: true },
            logged: { band: 'light', percent_of_mrv: 30, has_landmarks: true },
            disagree: true,
            is_advisory_fallback: false,
            headline: 'Chest fatigue: moderate (planned) · light (logged).',
            advisory: 'This does not change your suggestion.',
          }),
        ),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    // Neutral chip is visible next to the provenance line.
    const chip = page.locator('#workout-estimate-fatigue-chip');
    await expect(chip).toBeVisible();
    await expect(chip).toContainText('Fatigue context');

    // Open "show the math".
    const toggle = page.locator('#workout-estimate-trace-toggle');
    const container = page.locator('#workout-estimate-trace');
    await toggle.click();
    await expect(container).toBeVisible();

    // The fatigue section renders below the strength steps, shows both bands
    // (they disagree), and carries the mandatory advisory line.
    const fatigue = container.locator('[data-fatigue-context]');
    await expect(fatigue).toBeVisible();
    await expect(fatigue).toContainText('Fatigue context');
    await expect(fatigue).toContainText('(planned)');
    await expect(fatigue).toContainText('(logged)');
    await expect(fatigue).toContainText('This does not change your suggestion.');

    // The advisory layer never touches the suggested inputs.
    await expect(page.locator('#weight')).toHaveValue('60');
    await expect(page.locator('#min_rep')).toHaveValue('6');
    await expect(page.locator('#max_rep_range')).toHaveValue('8');
  });

  test('Phase 2D-C: neutral manual nudge edits only the intended input, no write, reset restores', async ({
    page,
  }) => {
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(
          estimateWithFatigue({
            enabled: true,
            muscle: 'Chest',
            muscle_label: 'Chest',
            has_landmarks: true,
            source: 'both',
            period: 'this_week',
            period_label: 'This week (Mon–Sun)',
            planned: { band: 'moderate', percent_of_mrv: 60, has_landmarks: true },
            logged: { band: 'moderate', percent_of_mrv: 58, has_landmarks: true },
            disagree: false,
            is_advisory_fallback: false,
            headline: 'Chest fatigue: moderate.',
            advisory: 'This does not change your suggestion.',
          }),
        ),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    await page.locator('#workout-estimate-trace-toggle').click();
    const fatigue = page.locator('#workout-estimate-trace [data-fatigue-context]');
    await expect(fatigue).toBeVisible();

    // The nudge affordance lives inside the fatigue section.
    const nudge = fatigue.locator('[data-fatigue-nudge]');
    await expect(nudge).toBeVisible();

    // Inputs start at the estimator's suggestion, untouched by the advisory.
    await expect(page.locator('#weight')).toHaveValue('60');
    await expect(page.locator('#sets')).toHaveValue('3');
    await expect(page.locator('#min_rep')).toHaveValue('6');

    // Record any non-GET request — the affordance must be client-side only.
    const writes: string[] = [];
    page.on('request', (req) => {
      if (req.method() !== 'GET') writes.push(`${req.method()} ${req.url()}`);
    });

    // Nudge weight up by one manual step → ONLY weight changes.
    await nudge.locator('[data-nudge="weight"][data-nudge-dir="up"]').click();
    await expect(page.locator('#weight')).toHaveValue('61');
    await expect(page.locator('#sets')).toHaveValue('3');
    await expect(page.locator('#min_rep')).toHaveValue('6');

    // Nudge sets down → ONLY sets changes.
    await nudge.locator('[data-nudge="sets"][data-nudge-dir="down"]').click();
    await expect(page.locator('#sets')).toHaveValue('2');
    await expect(page.locator('#weight')).toHaveValue('61');

    // Reset restores the estimator's original Weight + Sets exactly.
    await nudge.locator('[data-fatigue-nudge-reset]').click();
    await expect(page.locator('#weight')).toHaveValue('60');
    await expect(page.locator('#sets')).toHaveValue('3');

    // No persistence: not a single write request fired across the whole cycle.
    expect(writes).toEqual([]);
  });

  test('renders neutral advisory copy for an unranked muscle', async ({ page }) => {
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(
          estimateWithFatigue({
            enabled: true,
            muscle: 'Neck',
            muscle_label: 'Neck',
            has_landmarks: false,
            source: 'both',
            period: 'this_week',
            period_label: 'This week (Mon–Sun)',
            planned: null,
            logged: null,
            disagree: false,
            is_advisory_fallback: true,
            headline: "Fatigue context isn't ranked for Neck yet.",
            advisory: 'This does not change your suggestion.',
          }),
        ),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    await page.locator('#workout-estimate-trace-toggle').click();
    const fatigue = page.locator('#workout-estimate-trace [data-fatigue-context]');
    await expect(fatigue).toContainText("isn't ranked");
    await expect(fatigue).toContainText('This does not change your suggestion.');
  });

  test('hides chip and section when the estimate omits fatigue context', async ({
    page,
  }) => {
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(estimateWithFatigue(null)),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    await expect(page.locator('#workout-estimate-fatigue-chip')).toBeHidden();
    await page.locator('#workout-estimate-trace-toggle').click();
    await expect(page.locator('#workout-estimate-trace')).toBeVisible();
    await expect(
      page.locator('#workout-estimate-trace [data-fatigue-context]'),
    ).toHaveCount(0);
    // With no fatigue context (toggle off → block omitted), the 2D-C manual
    // nudge affordance is absent too.
    await expect(
      page.locator('#workout-estimate-trace [data-fatigue-nudge]'),
    ).toHaveCount(0);
  });
});
