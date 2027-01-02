/**
 * E2E Test: Learned Calibration (MVP)
 *
 * Covers the UI surfaces added for learned strength calibration:
 * - Configuration settings toggle (off/suggest) with persistence and inline feedback (real backend).
 * - Workout Controls learned-source badge, "show the math" details, and the
 *   Apply / Keep / Reset-per-exercise affordances (estimate mocked so the flow
 *   is deterministic without seeding a scored-log history in the shared DB).
 *
 * Guardrails: Apply only populates the inputs (never persists); Reset clears the
 * row and falls back to the prior estimate chain. See
 * docs/user_profile/LEARNED_CALIBRATION_PLAN.md.
 */
import { test, expect } from './console-guard';
import { ROUTES, SELECTORS, waitForPageReady } from './fixtures';
import { addPlanRow, ROUTINE_B } from './workout-plan-fixture';
import {
  BENCH, clearScoredFixture, confirmFrom, dashboard, expectedHttpError, observeWrites, openProfile, post,
  promote, readSuccess, reply, review, seedLearnedBench,
} from './profile-state-fixture';
import type { Locator, Page } from '@playwright/test';

const CALIBRATION_SETTINGS = '/api/user_profile/calibration_settings';
const CALIBRATION_DASHBOARD = '/api/user_profile/calibration/dashboard';
const CALIBRATION_PROMOTE = '/api/user_profile/calibration/promote';
const CALIBRATION_RESET = '/api/user_profile/calibration/reset';
const CALIBRATION_IGNORE = '/api/user_profile/calibration/ignore_transfer';
const ESTIMATE = '/api/user_profile/estimate';

// Keep the shared DB clean: calibration mode is persistent, so force it back
// off around every test.
test.beforeEach(async ({ page }) => {
  await page.request.post(CALIBRATION_SETTINGS, {
    data: { mode: 'off', allow_related_exercise_learning: false },
  });
});
test.afterEach(async ({ page }) => {
  await page.request.post(CALIBRATION_SETTINGS, {
    data: { mode: 'off', allow_related_exercise_learning: false },
  });
});

test.describe('Learned Calibration — Configuration settings', () => {
  test('enable then disable learned suggestions', async ({ page }) => {
    await page.goto(ROUTES.CONFIGURATION);
    await waitForPageReady(page);

    const section = page.locator('.profile-calibration');
    await expect(section).toBeVisible();
    await expect(section).toContainText('Learned Calibration');

    const offRadio = section.locator('input[name="calibration_mode"][value="off"]');
    const suggestRadio = section.locator('input[name="calibration_mode"][value="suggest"]');
    const relatedCheckbox = section.locator('input[name="allow_related_exercise_learning"]');
    await expect(offRadio).toBeChecked();
    await expect(relatedCheckbox).toBeDisabled();

    // Enable — radios are visually hidden, so click the wrapping label.
    const enableResp = page.waitForResponse(
      (r) => r.url().includes(CALIBRATION_SETTINGS) && r.request().method() === 'POST',
    );
    await section.locator('.segmented-option', { hasText: 'Suggest' }).click();
    const enabledResponse = await enableResp;
    await expect(suggestRadio).toBeChecked();
    await expect(relatedCheckbox).toBeEnabled();
    expect(enabledResponse.request().postDataJSON()).toEqual({ mode: 'suggest', allow_related_exercise_learning: false });
    await expect(section.locator('[data-calibration-text]')).toContainText('On');

    const relatedResp = page.waitForResponse(
      (r) => r.url().includes(CALIBRATION_SETTINGS) && r.request().method() === 'POST',
    );
    await relatedCheckbox.check();
    await relatedResp;
    await expect(relatedCheckbox).toBeChecked();
    await expect(section.locator('[data-calibration-text]')).toContainText('related learned');

    // Disable — back to off.
    const disableResp = page.waitForResponse(
      (r) => r.url().includes(CALIBRATION_SETTINGS) && r.request().method() === 'POST',
    );
    await section.locator('.segmented-option', { hasText: 'Off' }).click();
    const disabledResponse = await disableResp;
    await expect(offRadio).toBeChecked();
    await expect(relatedCheckbox).toBeDisabled();
    await expect(relatedCheckbox).not.toBeChecked();
    await expect(section.locator('[data-calibration-text]')).toContainText('Off');
    expect(disabledResponse.request().postDataJSON()).toEqual({ mode: 'off', allow_related_exercise_learning: false });
    await page.reload();
    await expect(offRadio).toBeChecked();
    const resumed = reply(page, CALIBRATION_SETTINGS, 'POST');
    await offRadio.press('ArrowRight');
    await readSuccess(await resumed);
    await expect(relatedCheckbox).toBeEnabled();
    await expect(relatedCheckbox).not.toBeChecked();
  });

  test('suggest mode persists across reload', async ({ page }) => {
    await page.request.post(CALIBRATION_SETTINGS, {
      data: { mode: 'suggest', allow_related_exercise_learning: true },
    });
    await page.goto(ROUTES.CONFIGURATION);
    await waitForPageReady(page);
    await expect(
      page.locator('input[name="calibration_mode"][value="suggest"]'),
    ).toBeChecked();
    await expect(page.locator('input[name="allow_related_exercise_learning"]')).toBeChecked();
  });

  test.describe('rejected calibration', () => {
    test.use({ consoleAllowlist: { expected: expectedHttpError('POST', 400, CALIBRATION_SETTINGS) } });
    test('restores Off and disabled related learning until a deliberate retry', async ({ page }) => {
      await page.goto(ROUTES.CONFIGURATION);
      const off = page.locator('[name="calibration_mode"][value="off"]');
      const related = page.locator('[name="allow_related_exercise_learning"]');
      const writes = observeWrites(page, [CALIBRATION_SETTINGS]);
      const message = 'Learning rejected';
      await page.route('**' + CALIBRATION_SETTINGS, route => route.fulfill({ status: 400, json: {
        ok: false, status: 'error', message, error: { code: 'VALIDATION_ERROR', message },
      } }), { times: 1 });
      await off.press('ArrowRight');
      await expect(page.locator('main [aria-live], main [role="status"]').filter({ hasText: /rejected|failed|could not|unable/i }).first()).toBeVisible();
      await expect(off).toBeChecked();
      await expect(related).toBeDisabled();
      await off.press('ArrowRight');
      await expect(related).toBeEnabled();
      await page.reload();
      await expect(page.locator('[name="calibration_mode"][value="suggest"]')).toBeChecked();
      expect(writes).toHaveLength(2);
    });
  });
});

test.describe('Learned Calibration — Profile review', () => {
  test('promotes a learned row to a Profile reference lift', async ({ page }) => {
    await page.route(`**${CALIBRATION_DASHBOARD}`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          data: {
            learned: [
              {
                exercise_name: 'Barbell Bench Press',
                confidence: 'medium',
                sample_count: 1,
                estimated_1rm: 126.67,
                suggested_weight: 102.5,
                suggested_min_reps: 6,
                suggested_max_reps: 8,
                last_observed_at: '2026-06-06 10:00:00',
                last_observed_day: '2026-06-06',
                promotable: true,
                lift_key: 'barbell_bench_press',
                lift_label: 'Barbell Bench Press',
                existing_reference: null,
                promote_weight_kg: 100,
                promote_reps: 8,
              },
            ],
            ignored_transfers: [],
          },
        }),
      });
    });
    await page.route(`**${CALIBRATION_PROMOTE}`, async (route) => {
      expect(route.request().postDataJSON()).toEqual({
        exercise: 'Barbell Bench Press',
        overwrite: false,
      });
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          data: {
            lift_key: 'barbell_bench_press',
            lift_label: 'Barbell Bench Press',
            weight_kg: 100,
            reps: 8,
            overwrote: false,
            previous: null,
          },
        }),
      });
    });

    await page.goto(ROUTES.USER_PROFILE);
    await waitForPageReady(page);

    const review = page.locator('[data-calibration-review]');
    await expect(review.locator('[data-learned-table]')).toBeVisible();
    await expect(review).toContainText('Barbell Bench Press');
    const button = review.locator('[data-promote-exercise="Barbell Bench Press"]');
    await expect(button).toBeVisible();

    page.once('dialog', async (dialog) => {
      expect(dialog.message()).toContain('Save 100 kg × 8');
      expect(dialog.message()).toContain('declared Profile reference lift');
      await dialog.accept();
    });
    await button.click();
    await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(
      'Promoted to Profile reference lift: Barbell Bench Press 100 kg × 8',
    );
  });

  test('promote overwrite confirm shows old and new reference values', async ({ page }) => {
    await page.route(`**${CALIBRATION_DASHBOARD}`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          data: {
            learned: [
              {
                exercise_name: 'Barbell Bench Press',
                confidence: 'medium',
                sample_count: 1,
                estimated_1rm: 126.67,
                suggested_weight: 102.5,
                suggested_min_reps: 6,
                suggested_max_reps: 8,
                last_observed_at: '2026-06-06 10:00:00',
                last_observed_day: '2026-06-06',
                promotable: true,
                lift_key: 'barbell_bench_press',
                lift_label: 'Barbell Bench Press',
                existing_reference: { weight_kg: 90, reps: 5 },
                promote_weight_kg: 100,
                promote_reps: 8,
              },
            ],
            ignored_transfers: [],
          },
        }),
      });
    });
    await page.route(`**${CALIBRATION_PROMOTE}`, async (route) => {
      expect(route.request().postDataJSON()).toEqual({
        exercise: 'Barbell Bench Press',
        overwrite: true,
      });
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          data: {
            lift_key: 'barbell_bench_press',
            lift_label: 'Barbell Bench Press',
            weight_kg: 100,
            reps: 8,
            overwrote: true,
            previous: { weight_kg: 90, reps: 5 },
          },
        }),
      });
    });

    await page.goto(ROUTES.USER_PROFILE);
    await waitForPageReady(page);

    const button = page.locator('[data-promote-exercise="Barbell Bench Press"]');
    page.once('dialog', async (dialog) => {
      expect(dialog.message()).toContain('Current: 90 kg × 5');
      expect(dialog.message()).toContain('New (from your logged set): 100 kg × 8');
      await dialog.accept();
    });
    await button.click();
    await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(
      'Promoted to Profile reference lift: Barbell Bench Press 100 kg × 8',
    );
  });

  test.describe('promotion preview and verification wording', () => {
    const learnedRow = (extra: { exercise_name: string } & Record<string, unknown>) => ({
      confidence: 'medium',
      sample_count: 1,
      estimated_1rm: 30,
      suggested_weight: 24,
      suggested_min_reps: 6,
      suggested_max_reps: 8,
      last_observed_at: '2026-06-06 10:00:00',
      last_observed_day: '2026-06-06',
      promotable: true,
      existing_reference: null,
      promote_reps: 8,
      ...extra,
    });
    const PER_HAND = learnedRow({
      exercise_name: 'Dumbbell Incline Bench Press',
      lift_key: 'incline_dumbbell_bench_press',
      lift_label: 'Incline Dumbbell Bench Press',
      lift_basis: 'per_hand',
      promote_weight_kg: 24,
    });
    const VARIANT = learnedRow({
      exercise_name: 'Dumbbell High Incline Bench Press',
      lift_key: 'incline_bench_press',
      lift_label: 'Incline Barbell Bench Press',
      lift_basis: 'total',
      promote_weight_kg: 48,
      measured_weight_kg: 24,
      measured_lift_basis: 'per_hand',
    });
    const TOTAL_TO_PER_HAND = learnedRow({
      exercise_name: 'Machine Dumbbell Bench Press',
      lift_key: 'dumbbell_bench_press',
      lift_label: 'Dumbbell Bench Press',
      lift_basis: 'per_hand',
      promote_weight_kg: 40,
      measured_weight_kg: 80,
      measured_lift_basis: 'total',
    });
    const WEIGHTED = learnedRow({
      exercise_name: 'Weighted Pull-ups',
      lift_key: 'weighted_pullups',
      lift_label: 'Weighted Pull-ups',
      lift_basis: 'total',
      promote_weight_kg: 20,
    });
    const CASES = [
      { system: 'metric', exercise: PER_HAND, preview: 'Save 24 kg per hand × 8 as your declared Profile reference lift for Incline Dumbbell Bench Press?' },
      { system: 'metric', exercise: VARIANT, preview: 'Save 48 kg total (from 24 kg per hand) × 8 as your declared Profile reference lift for Incline Barbell Bench Press?' },
      { system: 'metric', exercise: TOTAL_TO_PER_HAND, preview: 'Save 40 kg per hand (from 80 kg total) × 8 as your declared Profile reference lift for Dumbbell Bench Press?' },
      { system: 'imperial', exercise: PER_HAND, preview: 'Save 52.91 lb per hand × 8 as your declared Profile reference lift for Incline Dumbbell Bench Press?' },
      { system: 'imperial', exercise: VARIANT, preview: 'Save 105.82 lb total (from 52.91 lb per hand) × 8 as your declared Profile reference lift for Incline Barbell Bench Press?' },
      { system: 'imperial', exercise: TOTAL_TO_PER_HAND, preview: 'Save 88.18 lb per hand (from 176.37 lb total) × 8 as your declared Profile reference lift for Dumbbell Bench Press?' },
      { system: 'metric', exercise: WEIGHTED, preview: 'Save 20 kg × 8 as your declared Profile reference lift for Weighted Pull-ups?' },
    ];

    async function withDashboard(page: Page, system: string, learned: ReturnType<typeof learnedRow>[], check: () => Promise<void>) {
      const settings = '/api/user_profile/measurement_system';
      const saved = await readSuccess<{ measurement_system: string }>(await page.request.get(settings));
      try {
        await post(page.request, settings, { measurement_system: system });
        await page.route(`**${CALIBRATION_DASHBOARD}`, route => route.fulfill({
          json: { ok: true, status: 'success', data: { learned, ignored_transfers: [] } },
        }));
        await openProfile(page);
        await check();
      } finally {
        await post(page.request, settings, { measurement_system: saved.measurement_system });
      }
    }

    for (const { system, exercise, preview } of CASES) {
      const wording = exercise === WEIGHTED ? 'omits the basis label' : 'shows the load basis';
      test(`${exercise.exercise_name} preview ${wording} in ${system}`, async ({ page }) => {
        await withDashboard(page, system, [exercise], async () => {
          const button = page.locator(`[data-promote-exercise="${exercise.exercise_name}"]`);
          await expect(button).toBeVisible();
          const dialogMessage = page.waitForEvent('dialog').then(async dialog => {
            await dialog.dismiss();
            return dialog.message();
          });
          await button.click();
          expect(await dialogMessage).toContain(preview);
        });
      });
    }

    test('shows total for each Profile lift with a total hint even without a conversion', async ({ page }) => {
      const hinted = [
        ['incline_bench_press', 'Incline Barbell Bench Press'],
        ['bulgarian_split_squat', 'Bulgarian Split Squat'],
        ['reverse_lunge', 'Reverse Lunge'],
        ['triceps_extension', 'Triceps Extension'],
        ['side_bend', 'Side Bend'],
      ].map(([key, label]) => learnedRow({
        exercise_name: label, lift_key: key, lift_label: label, lift_basis: 'total', promote_weight_kg: 60,
      }));
      await withDashboard(page, 'metric', hinted, async () => {
        for (const { exercise_name } of hinted) {
          const button = page.locator(`[data-promote-exercise="${exercise_name}"]`);
          expect(await confirmFrom(page, button, false)).toContain(
            `Save 60 kg total × 8 as your declared Profile reference lift for ${exercise_name}?`,
          );
        }
      });
    });

    test('an unverified promotion labels the saved weight with the target basis', async ({ page }) => {
      await withDashboard(page, 'metric', [TOTAL_TO_PER_HAND], async () => {
        // An incomplete reply triggers a separate read of the saved Profile.
        await page.route(`**${CALIBRATION_PROMOTE}`, route => route.fulfill({
          json: { ok: true, status: 'success', data: {} },
        }));
        await page.route(`**${ROUTES.USER_PROFILE}`, route => route.fulfill({
          contentType: 'text/html',
          body: `<form id="profile-lifts-form">
            <div class="reference-lift-row" data-lift-key="dumbbell_bench_press">
              <input type="number" name="weight_kg" value="35">
              <input type="number" name="reps" value="6">
            </div>
          </form>`,
        }));
        await confirmFrom(page, page.locator('[data-promote-exercise="Machine Dumbbell Bench Press"]'), true);
        const notice = page.getByRole('group', { name: 'Promotion verification for Dumbbell Bench Press' });
        await expect(notice.getByRole('status')).toContainText('The saved value read was 35 kg per hand × 6.');
      });
    });
  });
});

test.describe('Learned Calibration — Workout Controls badge & actions', () => {
  const LEARNED_ESTIMATE = {
    ok: true,
    status: 'success',
    data: {
      weight: 142.5,
      sets: 3,
      min_rep: 6,
      max_rep: 8,
      rir: 2,
      rpe: 8,
      source: 'learned',
      reason: 'learned_calibration',
      is_dumbbell: false,
      trace: {
        source: 'learned',
        confidence: 'high',
        sample_count: 3,
        steps: [
          {
            label: 'Learned from your logged sets',
            value: '120 kg × 6–8',
            detail: 'Calibrated from 3 scored logs for this exact exercise (confidence: high).',
          },
          {
            label: 'Estimated strength',
            value: '~152 kg e1RM',
            detail: 'Canonical Epley estimate from your best recent top set.',
          },
        ],
      },
    },
  };

  const FALLBACK_ESTIMATE = {
    ok: true,
    status: 'success',
    data: {
      weight: 60,
      sets: 3,
      min_rep: 6,
      max_rep: 8,
      rir: 3,
      rpe: 7,
      source: 'log',
      is_dumbbell: false,
      trace: {
        source: 'log',
        steps: [{ label: 'From your last logged set', value: '60 kg × 6–8' }],
      },
    },
  };

  const RELATED_ESTIMATE = {
    ok: true,
    status: 'success',
    data: {
      weight: 35,
      sets: 3,
      min_rep: 8,
      max_rep: 10,
      rir: 2,
      rpe: 8,
      source: 'related_learned',
      reason: 'related_calibration',
      is_dumbbell: true,
      trace: {
        source: 'related_learned',
        confidence: 'high',
        sample_count: 4,
        source_exercise: 'Barbell Bench Press',
        target_exercise: 'Incline Dumbbell Bench Press',
        transfer_ratio: 0.72,
        load_basis: 'total_to_per_hand',
        steps: [
          {
            label: 'Related learned calibration',
            value: 'Learned from Barbell Bench Press',
            detail: '4 scored logs, confidence: high. Exact learned/log data for Incline Dumbbell Bench Press was not available.',
          },
          {
            label: 'Transfer',
            value: 'Barbell Bench Press -> Incline Dumbbell Bench Press',
            detail: 'Relationship: manual; ratio 0.72; load basis: total to per hand (factor 0.5).',
          },
        ],
      },
    },
  };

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

  test('shows learned badge, details, Apply, and Reset fallback', async ({ page }) => {

    // Mutable mock: learned until a reset clears it, then fall back.
    let learnedActive = true;
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(learnedActive ? LEARNED_ESTIMATE : FALLBACK_ESTIMATE),
      });
    });
    await page.route(`**${CALIBRATION_RESET}`, async (route) => {
      learnedActive = false;
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ok: true, status: 'success', data: { exercise: 'Barbell Bench Press' } }),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    // Badge reflects the learned source + confidence.
    const badge = page.locator('#workout-estimate-learned-badge');
    await expect(badge).toBeVisible();
    await expect(badge).toHaveAttribute('data-confidence', 'high');
    await expect(badge).toContainText('Learned');
    await expect(page.locator('#workout-estimate-provenance')).toContainText('learned');

    // Open the explanation details.
    const toggle = page.locator('#workout-estimate-trace-toggle');
    const container = page.locator('#workout-estimate-trace');
    await expect(toggle).toBeVisible();
    await toggle.click();
    await expect(container).toBeVisible();
    await expect(container).toContainText('Learned from your recent logs');
    await expect(container).toContainText('Estimated strength');

    // Apply populates the Weight input (client-side only).
    const weightInput = page.locator('#weight');
    await page.locator('[data-learned-apply]').click();
    await expect(weightInput).toHaveValue('142.5');
    await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText('Suggestion applied');

    // Reset clears learned data and re-fetches → fallback, badge hidden.
    const resetDone = page.waitForResponse((r) => r.url().includes(CALIBRATION_RESET));
    const refetch = page.waitForResponse((r) => r.url().includes(ESTIMATE));
    await page.locator('[data-learned-reset]').click();
    await resetDone;
    await refetch;
    await expect(badge).toBeHidden();
    await expect(page.locator('#workout-estimate-provenance')).toContainText('from your last set');
  });

  test('Keep current collapses details without changing the badge', async ({ page }) => {
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(LEARNED_ESTIMATE),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    const toggle = page.locator('#workout-estimate-trace-toggle');
    const container = page.locator('#workout-estimate-trace');
    await toggle.click();
    await expect(container).toBeVisible();

    await page.locator('[data-learned-keep]').click();
    await expect(container).toBeHidden();
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    // Badge stays — Keep current does not dismiss the learned source.
    await expect(page.locator('#workout-estimate-learned-badge')).toBeVisible();
  });

  test('shows related badge and Ignore source fallback', async ({ page }) => {

    let relatedActive = true;
    await page.route(`**${ESTIMATE}**`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(relatedActive ? RELATED_ESTIMATE : FALLBACK_ESTIMATE),
      });
    });
    await page.route(`**${CALIBRATION_IGNORE}`, async (route) => {
      relatedActive = false;
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          data: {
            source_exercise: 'Barbell Bench Press',
            target_exercise: 'Incline Dumbbell Bench Press',
          },
        }),
      });
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await selectFirstExercise(page);

    const badge = page.locator('#workout-estimate-learned-badge');
    await expect(badge).toBeVisible();
    await expect(badge).toContainText('Related');
    await expect(page.locator('#workout-estimate-provenance')).toContainText('related exercise');

    const toggle = page.locator('#workout-estimate-trace-toggle');
    const container = page.locator('#workout-estimate-trace');
    await toggle.click();
    await expect(container).toContainText('Learned from a related exercise');
    await expect(container).toContainText('Barbell Bench Press');
    await expect(page.locator('[data-related-ignore]')).toBeVisible();

    const ignoreDone = page.waitForResponse((r) => r.url().includes(CALIBRATION_IGNORE));
    const refetch = page.waitForResponse((r) => r.url().includes(ESTIMATE));
    await page.locator('[data-related-ignore]').click();
    await ignoreDone;
    await refetch;
    await expect(badge).toBeHidden();
    await expect(page.locator('#workout-estimate-provenance')).toContainText('from your last set');
  });
});

test.describe('Learned Calibration — Clear Log (real data)', () => {
  test.beforeEach(({ page }) => seedLearnedBench(page.request));
  test.afterEach(({ page }) => clearScoredFixture(page.request));

  test('Cancel keeps learned values and Confirm resets them on Profile and Workout Controls', async ({ page }) => {
    const source = async () => (await readSuccess<{ source: string }>(
      await page.request.get(ESTIMATE, { params: { exercise: BENCH } }),
    )).source;
    expect(await source()).toBe('learned');

    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);
    const modal = page.locator('#clearLogModal');
    await page.locator('#clear-log-btn').click();
    await expect(modal).toContainText('Suggestions learned from it will be reset');
    await expect(modal).toContainText('Your saved reference lifts are kept');
    await modal.getByRole('button', { name: 'Cancel' }).click();
    await expect(modal).toBeHidden();
    expect((await dashboard(page.request)).learned).toHaveLength(1);

    await page.locator('#clear-log-btn').click();
    await expect(modal).toBeVisible();
    const cleared = reply(page, '/clear_workout_log', 'POST');
    const reloaded = page.waitForEvent('load');
    await modal.locator('#confirm-clear-log-btn').click();
    await readSuccess(await cleared);
    await reloaded;

    await openProfile(page);
    await expect(review(page).locator('[data-learned-empty]')).toBeVisible();
    await expect(promote(page)).toHaveCount(0);
    expect(await source()).not.toMatch(/learned|log/);
  });
});

test.describe('Learned Calibration — assisted machine (real data)', () => {
  const ASSISTED = 'Machine Assisted Pull Up';
  test.afterEach(({ page }) => clearScoredFixture(page.request));

  test('logged help has no maximum and no promotion, and a logged 0 is suggested', async ({ page }) => {
    const { request } = page;
    await post(request, '/clear_workout_log');
    await post(request, '/clear_workout_plan');
    await post(request, '/api/user_profile/measurement_system', { measurement_system: 'metric' });
    await post(request, CALIBRATION_SETTINGS, { mode: 'suggest' });
    await addPlanRow(request, 'GYM - Full Body - Workout A', ASSISTED, { max_rep_range: 8 });
    await post(request, '/export_to_workout_log');
    const [log] = await readSuccess<{ id: number }[]>(await request.get('/get_workout_logs'));

    for (const help of [60, 0]) {
      await post(request, '/update_workout_log', {
        id: log.id, updates: { scored_weight: help, scored_min_reps: 7, scored_max_reps: 7, scored_rir: 2 },
      });

      await openProfile(page);
      const row = review(page).locator('[data-learned-content]').getByRole('row').filter({ hasText: ASSISTED });
      await expect(row.getByRole('cell').nth(3)).toHaveText('—');
      await expect(row.getByRole('cell').nth(4)).toHaveText(new RegExp(`^${help} kg`));
      await expect(row.getByRole('button')).toBeDisabled();
      await expect(row).toContainText('Promotion unavailable for this entry.');

      await page.goto(ROUTES.WORKOUT_PLAN);
      await waitForPageReady(page);
      await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
      await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
      await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');
      await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(ASSISTED);
      await expect(page.locator('#workout-estimate-learned-badge')).toBeVisible();
      await expect(page.locator('#weight')).toHaveValue(String(help));
      await page.locator('#workout-estimate-trace-toggle').click();
      const details = page.locator('#workout-estimate-trace');
      await expect(details).toContainText('Learned from your logged sets');
      await expect(details).not.toContainText('Estimated strength');
    }
  });
});

test.describe('Learned Calibration — plan history changes', () => {
  test.beforeEach(async ({ page }) => {
    await post(page.request, '/api/user_profile/measurement_system', { measurement_system: 'metric' });
    await seedLearnedBench(page.request);
  });
  test.afterEach(({ page }) => clearScoredFixture(page.request));

  async function checkReloadedSuggestion(page: Page, survives: boolean) {
    type Estimate = { source: string; weight: number };
    const fresh = await readSuccess<Estimate>(
      await page.request.get(ESTIMATE, { params: { exercise: BENCH } }),
    );
    if (survives) expect(fresh).toMatchObject({ source: 'learned', weight: 115 });
    else expect(fresh.source).toMatch(/^(default|cold_start|profile)$/);

    await openProfile(page);
    const loaded = reply(page, CALIBRATION_DASHBOARD, 'GET');
    await page.reload();
    await readSuccess(await loaded);
    if (survives) {
      await expect(review(page).locator('[data-learned-content]')).toContainText(BENCH);
      await expect(review(page).locator('[data-learned-content]')).toContainText('115 kg');
      expect((await dashboard(page.request)).learned).toMatchObject([
        { exercise_name: BENCH, sample_count: 1, suggested_weight: fresh.weight },
      ]);
    } else {
      await expect(review(page).locator('[data-learned-empty]')).toBeVisible();
      expect((await dashboard(page.request)).learned).toEqual([]);
    }

    await page.goto(ROUTES.WORKOUT_PLAN);
    await page.reload();
    await waitForPageReady(page);
    await page.locator(SELECTORS.ROUTINE_ENV).selectOption('GYM');
    await page.locator(SELECTORS.ROUTINE_PROGRAM).selectOption('Full Body');
    await page.locator(SELECTORS.ROUTINE_DAY).selectOption('Workout A');
    const estimated = reply(page, ESTIMATE, 'GET');
    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption(BENCH);
    expect(await readSuccess<Estimate>(await estimated)).toMatchObject({
      source: fresh.source, weight: fresh.weight,
    });
    await expect(page.locator('#workout-estimate-learned-badge')).toBeVisible({ visible: survives });
    await expect(page.locator('#weight')).toHaveValue(String(fresh.weight));
    const labels: Record<string, string> = {
      learned: 'learned from your recent logs', default: 'default values',
      cold_start: 'from population estimate', profile: 'from your profile',
    };
    await expect(page.locator('#workout-estimate-provenance')).toContainText(labels[fresh.source]);
  }

  test('removing the latest exercise falls back to the other routine', async ({ page }) => {
    const { request } = page;
    await addPlanRow(request, ROUTINE_B, BENCH, { max_rep_range: 8 });
    await post(request, '/export_to_workout_log');
    const logs = await readSuccess<{ id: number; routine: string; workout_plan_id: number }[]>(
      await request.get('/get_workout_logs'),
    );
    const latest = logs.find(row => row.routine === ROUTINE_B)!;
    await post(request, '/update_workout_log', {
      id: latest.id, updates: { scored_weight: 150, scored_min_reps: 6, scored_max_reps: 8, scored_rir: 2 },
    });
    expect((await dashboard(request)).learned).toMatchObject([{ sample_count: 2, suggested_weight: 152.5 }]);
    await post(request, '/remove_exercise', { id: latest.workout_plan_id });
    await checkReloadedSuggestion(page, true);
  });

  test('Clear Plan removes the last learned suggestion', async ({ page }) => {
    await post(page.request, '/clear_workout_plan');
    await checkReloadedSuggestion(page, false);
  });

  test('Starter Plan overwrite forgets replaced history', async ({ page }) => {
    expect(await post(page.request, '/generate_starter_plan', {
      training_days: 1, persist: true, overwrite: true,
    })).toMatchObject({ persisted: true });
    await checkReloadedSuggestion(page, false);
  });

  test('restoring a plan forgets its logged strength', async ({ page }) => {
    const backup = await readSuccess<{ id: number }>(
      await page.request.post('/api/backups', { data: { name: 'Learned strength restore' } }),
    );
    try {
      await post(page.request, `/api/backups/${backup.id}/restore`);
      await checkReloadedSuggestion(page, false);
    } finally {
      await readSuccess(await page.request.delete(`/api/backups/${backup.id}`));
    }
  });
});

test.describe('Learned Calibration — Golden Path (Real Data)', () => {
  // Test the full end-to-end loop without route mocks:
  // 1. Seed plan with an exercise
  // 2. Import into Workout Log
  // 3. Edit scored metrics to simulate an aggressive set
  // 4. Return to Workout Plan and verify the real Learned Estimate is shown
  test('end-to-end loop triggers auto-calibration on log save', async ({ page }) => {

    // 1. Enable suggestion mode
    const settingsResponse = await page.request.post(CALIBRATION_SETTINGS, { data: { mode: 'suggest' } });
    expect(settingsResponse.ok()).toBeTruthy();

    // 2. Seed the workout plan with Barbell Bench Press
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    // Select the routine structure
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

    const estimateDoneSeed = page.waitForResponse((r) => r.url().includes(ESTIMATE));
    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption('Barbell Bench Press');
    await estimateDoneSeed;

    // Add one plan row. A single recent valid scored log is enough for the
    // shipped MVP to reach usable medium confidence.
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await page.waitForSelector('#workout_plan_table_body tr');

    // 3. Go to Workout Log
    await page.goto(ROUTES.WORKOUT_LOG);
    await waitForPageReady(page);

    // Import the planned row, then use the UI to create the real scored log.
    const importResponse = page.waitForResponse((r) => r.url().includes('/export_to_workout_log') && r.request().method() === 'POST');
    await page.locator('#import-from-plan-btn').click();
    expect((await importResponse).ok()).toBeTruthy();

    // Wait for the row to be present
    await page.waitForSelector('.workout-log-table tbody tr');
    const row = page.locator('.workout-log-table tbody tr').first();

    const editScoredField = async (cell: Locator, value: string) => {
      const responseDone = page.waitForResponse(
        (response) => response.url().includes('/update_workout_log')
          && response.request().method() === 'POST',
      );
      await cell.locator('.editable-text').click();
      await cell.locator('input').fill(value);
      await cell.locator('input').blur();
      expect((await responseDone).ok()).toBeTruthy();
      // Let any competing delayed submission surface before the next edit.
      await page.waitForTimeout(650);
    };

    // Weight
    const weightCell = row.locator('td[data-field="scored_weight"]');
    await editScoredField(weightCell, '140');

    // Min Reps
    const minRepsCell = row.locator('td[data-field="scored_min_reps"]');
    await editScoredField(minRepsCell, '6');

    // Max Reps
    const maxRepsCell = row.locator('td[data-field="scored_max_reps"]');
    await editScoredField(maxRepsCell, '6');

    // RIR — one browser edit must produce one write and one calibration update.
    let updatePostCount = 0;
    const calibrationResponseChecks: Promise<boolean>[] = [];
    page.on('request', (request) => {
      if (
        new URL(request.url()).pathname === '/update_workout_log'
        && request.method() === 'POST'
      ) {
        updatePostCount += 1;
      }
    });
    page.on('response', (response) => {
      if (
        new URL(response.url()).pathname === '/update_workout_log'
        && response.request().method() === 'POST'
      ) {
        calibrationResponseChecks.push(
          response.json().then((body) => body?.data?.calibration?.status === 'updated'),
        );
      }
    });

    const rirCell = row.locator('td[data-field="scored_rir"]');
    await rirCell.locator('.editable-text').click();
    await rirCell.locator('input').fill('2');

    const updateResponse = page.waitForResponse((r) => r.url().includes('/update_workout_log') && r.request().method() === 'POST');
    await rirCell.locator('input').blur();
    expect((await updateResponse).ok()).toBeTruthy();
    await page.waitForTimeout(650);

    expect(updatePostCount).toBe(1);
    const calibrationUpdateCount = (await Promise.all(calibrationResponseChecks)).filter(Boolean).length;
    expect(calibrationUpdateCount).toBe(1);

    await page.waitForSelector(SELECTORS.TOAST_CONTAINER + ' .toast.show');
    await page.locator(SELECTORS.TOAST_CONTAINER).locator('.btn-close').first().click();

    // 5. Go back to Workout Plan and select the exercise to see the learned estimate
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

    const estimateDoneReal = page.waitForResponse((r) => r.url().includes(ESTIMATE));
    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption('Barbell Bench Press');
    await estimateDoneReal;

    // 6. Verify real badge (no mocks)
    const badge = page.locator('#workout-estimate-learned-badge');
    await expect(badge).toBeVisible();
    await expect(badge).toContainText('Learned');
    await expect(badge).toContainText('medium');
    await expect(page.locator('#workout-estimate-provenance')).toContainText('learned');
  });
});
