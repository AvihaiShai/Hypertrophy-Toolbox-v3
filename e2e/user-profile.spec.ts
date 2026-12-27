import { armScroll, expectImmediateDisclosure, expectInstantVertical, readScroll } from './motion-feedback';
import type { APIRequestContext, Page } from '@playwright/test';
import { test as guardedTest } from './console-guard';
import { WEEK_LABELS, WEEK_START, weekChoice, withWeekStart } from './week-start-fixture';
import { installFrameSettings, openFramePass } from './frame-check';
import { test, expect, ROUTES, SELECTORS, waitForPageReady, resetWorkoutPlan } from './strict-fixtures';
import {
  LONG_EXERCISE, LONG_EXERCISE_READINGS, PROFILE_LEARNED_LABELS, serveProfileDashboard,
} from './profile-view-fixture';
import { addPlanRow, BENCH, loadPlan, planData, ROUTINE_A } from './workout-plan-fixture';
import { saveProfile } from './body-composition-fixture';
import {
  checkWarning, eraseInAnotherTab, expectRefused, missEraseNotice, openSettled, pinnedWrites, REAL_REFUSAL,
  refreshFromWarning, STALE, startEmpty, writeReply,
} from './stale-tab';
import {
  type Lift, type Promotion, BENCH_KEY, CALIBRATION, LIFTS, PROMOTE, RESET, SQUAT_KEY,
  clearScoredFixture, confirmFrom, dashboard, expectLift, expectedHttpError, expectedNetworkFailure,
  liftField, liftForm, liftStatus, observeWrites, openProfile, post, promote,
  readSavedLift, readSuccess, reloadProfile, reply, review as profileReview, savedLift, seedLearnedBench, signal,
} from './profile-state-fixture';

test.beforeEach(async ({ page }) => {
  await resetWorkoutPlan(page);
  await page.request.post('/api/user_profile', {
    data: {
      gender: null,
      age: null,
      height_cm: null,
      weight_kg: null,
      experience_years: null,
    },
  });
  await page.request.post('/api/user_profile/lifts', {
    data: [
      { lift_key: 'barbell_bicep_curl', weight_kg: null, reps: null },
      { lift_key: 'barbell_bench_press', weight_kg: null, reps: null },
    ],
  });
  await page.request.post('/api/user_profile/preferences', {
    data: { complex: 'heavy', accessory: 'moderate', isolated: 'light' },
  });
});

guardedTest.describe('First day of the week', () => {
  const weekly = (page: Page) => page.locator('[name="fatigue_context_period"] option[value="this_week"]');
  const settings = '/api/user_profile/fatigue_context_settings';

  guardedTest('independent of advice, persists through enabling advice and editing age', async ({ page }) => {
    const original = await readSuccess<object>(await page.request.get(settings));
    try {
      await post(page.request, settings, { enabled: false, context_period: 'this_week' });
      await withWeekStart(page, 'monday', async () => {
        await page.reload();
        const select = weekChoice(page);
        const enabled = page.locator('[name="fatigue_context_enabled"]');
        await expect(enabled).not.toBeChecked();
        await expect(select).toBeEnabled();
        expect((await select.locator('option').allTextContents()).map(s => s.trim()).sort())
          .toEqual(['Monday', 'Saturday', 'Sunday']);
        for (const day of ['sunday', 'saturday'] as const) {
          const saved = reply(page, WEEK_START, 'POST');
          await select.selectOption(day);
          expect(await readSuccess(await saved)).toEqual({ week_start: day, period_label: WEEK_LABELS[day] });
          await expect(weekly(page)).toHaveText(WEEK_LABELS[day]);
          await page.reload();
          await expect(select).toHaveValue(day);
          if (day === 'sunday') {
            await expect(enabled).not.toBeChecked();
            const changed = reply(page, settings, 'POST');
            await enabled.check();
            await readSuccess(await changed);
            await expect(weekly(page)).toHaveText(WEEK_LABELS.sunday);
          }
        }
        await openProfile(page);
        const age = reply(page, '/api/user_profile', 'POST');
        await page.locator('#profile-age').fill('34');
        await readSuccess(await age);
        await page.reload();
        await expect(page.locator('#profile-age')).toHaveValue('34');
        await page.goto(ROUTES.CONFIGURATION);
        await expect(select).toHaveValue('saturday');
      });
    } finally {
      await post(page.request, settings, original);
    }
  });

  for (const finishesFirst of ['week', 'fatigue']) {
    guardedTest('week and fatigue save independently when ' + finishesFirst + ' finishes first', async ({ page }) => {
      const original = await readSuccess<object>(await page.request.get(settings));
      try {
        await post(page.request, settings, { enabled: false, context_period: 'this_week' });
        await withWeekStart(page, 'monday', async () => {
          await page.reload();
          const writes = observeWrites(page, [WEEK_START, settings]);
          const slow = finishesFirst === 'week' ? settings : WEEK_START;
          const held = signal();
          const pending = signal();
          await page.route('**' + slow, async route => {
            const response = await route.fetch();
            pending.release();
            await held.reached;
            await route.fulfill({ response });
          }, { times: 1 });
          const week = weekChoice(page);
          const fatigue = page.locator('[name="fatigue_context_enabled"]');
          try {
            const startWeek = () => week.selectOption('saturday');
            const startFatigue = () => fatigue.check();
            await (slow === WEEK_START ? startWeek() : startFatigue());
            await pending.reached;
            await (slow === WEEK_START ? startFatigue() : startWeek());
            await expect(slow === WEEK_START ? fatigue : week).toBeEnabled();
            await expect(slow === WEEK_START ? week : fatigue).toBeDisabled();
            await expect(weekly(page)).toHaveText(slow === WEEK_START ? WEEK_LABELS.monday : WEEK_LABELS.saturday);
          } finally {
            held.release();
          }
          await expect(week).toBeEnabled();
          await expect(fatigue).toBeEnabled();
          await expect(weekly(page)).toHaveText(WEEK_LABELS.saturday);
          expect(writes.map(item => item.path).sort()).toEqual([WEEK_START, settings].sort());
        });
      } finally {
        await post(page.request, settings, original);
      }
    });
  }

  guardedTest.describe('save recovery', () => {
    guardedTest.use({ consoleAllowlist: { expected: expectedHttpError('POST', 400, WEEK_START) } });
    guardedTest('holds the last confirmed label and recovers from a rejected change', async ({ page }) => {
      await withWeekStart(page, 'monday', async () => {
        await page.reload();
        const choice = weekChoice(page);
        const writes = observeWrites(page, [WEEK_START]);
        const held = signal();
        await page.route('**' + WEEK_START, async route => {
          await held.reached;
          const message = 'Week save rejected';
          await route.fulfill({ status: 400, json: {
            ok: false, status: 'error', message, error: { code: 'VALIDATION_ERROR', message },
          } });
        }, { times: 1 });
        try {
          await choice.selectOption('saturday');
          await expect(choice).toBeDisabled();
          await expect(weekly(page)).toHaveText(WEEK_LABELS.monday);
          await expect.poll(() => writes.length).toBe(1);
          const confirm = page.waitForEvent('dialog');
          const leaving = page.locator(SELECTORS.NAV_USER_PROFILE).click();
          const dialog = await confirm;
          expect(dialog.type()).toBe('confirm');
          await dialog.dismiss();
          await leaving;
          await expect(page).toHaveURL(ROUTES.CONFIGURATION);
        } finally {
          held.release();
        }
        await expect(choice).toBeEnabled();
        await expect(choice).toHaveValue('monday');
        await expect(weekly(page)).toHaveText(WEEK_LABELS.monday);
        await expect(page.locator('main [role="status"]:visible, main [aria-live]:visible')
          .filter({ hasText: /rejected|fail|could not|unable/i }).first()).toBeVisible();
        await choice.selectOption('saturday');
        await expect(weekly(page)).toHaveText(WEEK_LABELS.saturday);
        await page.reload();
        await expect(choice).toHaveValue('saturday');
        expect(writes).toHaveLength(2);
      });
    });
  });
});

const profileMap = (page: Page) => page.locator('[data-section="muscle coverage"]');
const mapPane = (page: Page, side: 'front' | 'back') => profileMap(page).locator(`[data-bodymap-pane="${side}"]`);
const BODYWEIGHT_LIFT = 'bodyweight_pullups';
const BODYWEIGHT_NAME = 'Bodyweight Pull-ups';
const NO_REFERENCE = /no (?:usable )?reference lifts/i;

async function profileServerReading(page: Page) {
  const response = await page.request.get(ROUTES.USER_PROFILE);
  expect(response.ok()).toBe(true);
  return page.evaluate(html => {
    const root = new DOMParser().parseFromString(html, 'text/html');
    const text = (selector: string) => root.querySelector(selector)?.textContent?.replace(/\s+/g, ' ').trim() ?? '';
    return {
      band: root.querySelector('[data-insights-band]')?.getAttribute('data-band-key'),
      count: text('[data-band-count]'),
      copy: text('[data-band-copy]'),
      map: text('[data-section="muscle coverage"]'),
      inputs: Array.from(root.querySelectorAll('#profile-lifts-form .reference-lift-row[data-lift-key]'),
        node => node.getAttribute('data-lift-key')!),
    };
  }, await response.text());
}

async function saveBodyweightFixture(page: Page, weight: number | null, reps: number | null = 8) {
  const response = await page.request.post(LIFTS, {
    data: [{ lift_key: BODYWEIGHT_LIFT, weight_kg: weight, reps }],
  });
  expect(response.ok()).toBe(true);
}

guardedTest.describe('Profile coverage while a lift save is rejected', () => {
  guardedTest.use({ consoleAllowlist: { expected: expectedHttpError('POST', 503, LIFTS) } });

  guardedTest('counts blank, zero and added bodyweight consistently before, during and after save', async ({ page }) => {
    const initial = await profileServerReading(page);
    const reset = await page.request.post(LIFTS, {
      data: initial.inputs.map(lift_key => ({ lift_key, weight_kg: null, reps: null })),
    });
    expect(reset.ok()).toBe(true);
    const demographics = await page.request.post('/api/user_profile', { data: { experience_years: 0 } });
    expect(demographics.ok()).toBe(true);
    try {
      await saveBodyweightFixture(page, null);
      const first = await profileServerReading(page);
      expect(first.band).toBe('population_only');
      expect(first.count).toMatch(/^0 of \d+$/);
      expect.soft(first.copy).toMatch(NO_REFERENCE);
      expect.soft(first.copy).not.toMatch(/(?:no|empty).*demographic|numbers come from population/i);
      expect(first.map).not.toContain(BODYWEIGHT_NAME);

      await page.goto(ROUTES.USER_PROFILE);
      await expect(mapPane(page, 'front').locator('svg')).toBeVisible();
      const map = profileMap(page);
      const band = page.locator('[data-insights-band]');
      const count = band.locator('[data-band-count]');
      const copy = band.locator('[data-band-copy]');
      const summary = map.locator('[data-sr-muscle="Upper Back"]');
      await expect.soft(band).toHaveAttribute('data-band-key', 'population_only', { timeout: 750 });
      await expect.soft(count).toHaveText(/^0 of \d+$/, { timeout: 750 });
      await expect.soft(copy).toHaveText(first.copy, { timeout: 750 });
      await expect.soft(summary).toContainText(/no usable reference.*population estimate may be available/i, { timeout: 750 });
      await expect(map.getByText(BODYWEIGHT_NAME, { exact: true })).toHaveCount(0);
      const form = liftForm(page);
      const status = liftStatus(page);
      const weight = liftField(page, BODYWEIGHT_LIFT, 'weight');
      const reps = liftField(page, BODYWEIGHT_LIFT, 'reps');
      await expect(weight).toHaveValue('');
      await expect(reps).toHaveValue('8');

      await weight.fill('0');
      await expect(status).toHaveAttribute('data-autosave-status', 'saved');
      const bodyweight = map.getByRole('heading', { name: 'Bodyweight references' });
      await expect.soft(bodyweight).toBeVisible({ timeout: 750 });
      const zeroText = /Bodyweight Pull-ups.*8\s*reps.*(?:0\s*kg|no added (?:weight|load))|Bodyweight Pull-ups.*(?:0\s*kg|no added (?:weight|load)).*8\s*reps/i;
      await expect.soft(map).toContainText(zeroText, { timeout: 750 });
      await expect(band).toHaveAttribute('data-band-key', 'partial');
      await expect(count).toHaveText(/^1 of \d+$/);
      const zero = await profileServerReading(page);
      expect(zero.band).toBe('partial');
      expect(zero.count).toMatch(/^1 of \d+$/);
      expect.soft(zero.map).toMatch(zeroText);

      await weight.fill('');
      await expect(status).toHaveAttribute('data-autosave-status', 'pending');
      await expect.soft(band).toHaveAttribute('data-band-key', 'population_only', { timeout: 750 });
      await expect.soft(count).toHaveText(/^0 of \d+$/, { timeout: 750 });
      await expect(reps).toHaveValue('8');
      await expect(map.getByText(BODYWEIGHT_NAME, { exact: true })).toHaveCount(0);
      await expect(status).toHaveAttribute('data-autosave-status', 'saved');
      expect((await profileServerReading(page)).count).toMatch(/^0 of \d+$/);
      await weight.fill('0');
      await expect(status).toHaveAttribute('data-autosave-status', 'saved');

      let arrived!: () => void;
      let finish!: () => void;
      const requestArrived = new Promise<void>(resolve => { arrived = resolve; });
      const finishRequest = new Promise<void>(resolve => { finish = resolve; });
      await page.route(`**${LIFTS}`, async route => {
        arrived();
        await finishRequest;
        await route.fulfill({
          status: 503, json: { ok: false, status: 'error', message: 'Lift save unavailable' },
        });
      }, { times: 1 });
      const addedText = /Bodyweight Pull-ups.*8\s*reps.*12\.5\s*kg|Bodyweight Pull-ups.*12\.5\s*kg.*8\s*reps/i;
      try {
        await weight.fill('12.5');
        await form.evaluate(node => (node as HTMLFormElement).requestSubmit());
        await requestArrived;
        await expect(status).toHaveAttribute('data-autosave-status', 'saving');
        await expect.soft(map).toContainText(addedText, { timeout: 750 });
        await expect.soft(copy).not.toContainText(/reference lifts are saved|saved reference lifts/i, { timeout: 750 });
        expect.soft((await profileServerReading(page)).map).toMatch(zeroText);
      } finally {
        finish();
      }
      await expect(status).toHaveAttribute('data-autosave-status', 'error');
      await expect.soft(map).toContainText(addedText, { timeout: 750 });
      await expect(weight).toHaveValue('12.5');
      await expect(summary).toHaveAttribute('data-sr-state', 'cold_start_only');
      await expect.soft(copy).not.toContainText(/reference lifts are saved|saved reference lifts/i, { timeout: 750 });
      await page.reload();
      await expect(weight).toHaveValue(/^(0|0\.0)$/);
      await expect.soft(map).toContainText(zeroText, { timeout: 750 });
      await weight.fill('12.5');
      await expect(status).toHaveAttribute('data-autosave-status', 'saved');
      await page.reload();
      await expect(weight).toHaveValue('12.5');
      await expect(reps).toHaveValue('8');
      await expect.soft(map).toContainText(addedText, { timeout: 750 });
      await expect(count).toHaveText(/^1 of \d+$/);
      await expect(summary).toHaveAttribute('data-sr-state', 'cold_start_only');
      expect.soft((await profileServerReading(page)).map).toMatch(addedText);
    } finally {
      await saveBodyweightFixture(page, null, null);
    }
  });
});

const PROFILE_PAGE = '/user_profile';
const submitLifts = (page: Page) => liftForm(page).evaluate((form: HTMLFormElement) => form.requestSubmit());

guardedTest.describe('Profile reference lift persistence', () => {
  const benchBefore = savedLift(BENCH_KEY, 90, 5);
  const promotedBench = savedLift(BENCH_KEY, 112.5, 8);
  const squatBefore = savedLift(SQUAT_KEY, 95, 5);

  async function loseCommittedPromotion(page: Page, expected: Partial<Promotion>) {
    const committed = signal();
    const drop = signal();
    await page.route(`**${PROMOTE}`, async route => {
      expect(await readSuccess(await route.fetch())).toMatchObject(expected);
      committed.release();
      await drop.reached;
      await route.abort('failed');
    });
    return { committed: committed.reached, drop: drop.release };
  }

  guardedTest.beforeEach(async ({ request }) => {
    await post(request, LIFTS, [benchBefore, squatBefore]);
  });

  guardedTest.afterEach(async ({ request }) => {
    await clearScoredFixture(request);
    await post(request, RESET);
    await post(request, LIFTS, [savedLift(BENCH_KEY, null, null), savedLift(SQUAT_KEY, null, null)]);
  });

  guardedTest.describe('uncertain reference lift autosave', () => {
    guardedTest.use({ consoleAllowlist: { expected: [
      ...expectedNetworkFailure('POST', LIFTS),
      ...expectedHttpError('POST', 503, LIFTS),
      ...expectedNetworkFailure('GET', ROUTES.USER_PROFILE),
    ] } });

    for (const overlap of [true, false]) {
      guardedTest(`blocks promotion for an uncertain older lift save ${overlap ? 'during the click' : 'already failed before the click'}`, async ({ page, request }) => {
        const benchBefore = overlap ? savedLift(BENCH_KEY, 90, 5) : savedLift(BENCH_KEY, null, null);
        const squatBefore = savedLift(SQUAT_KEY, 100, 5);
        await post(request, LIFTS, [benchBefore, squatBefore]);
        await seedLearnedBench(request);
        await openProfile(page);
        const writes = observeWrites(page, [LIFTS, PROMOTE]);
        const check = liftForm(page).getByRole('button', { name: /check saved lift/i });
        const dialogs: string[] = [];
        page.on('dialog', async dialog => {
          dialogs.push(dialog.message());
          await dialog.dismiss();
        });
        const uploaded = signal();
        const loseReceipt = signal();
        await page.route(`**${LIFTS}`, async route => {
          const response = await route.fetch();
          const saved = await readSuccess<Lift[]>(response);
          expect(saved).toContainEqual(overlap ? savedLift(BENCH_KEY, 95, 5) : benchBefore);
          expect(saved).toContainEqual(overlap ? squatBefore : savedLift(SQUAT_KEY, 104, 5));
          uploaded.release();
          await loseReceipt.reached;
          if (overlap) await route.abort();
          else await route.fulfill({ status: 503, json: { ok: false, status: 'error',
            error: { code: 'INTERNAL_ERROR', message: 'Prior lift write unconfirmed' },
          } });
        }, { times: 1 });

        try {
          const edited = liftField(page, overlap ? BENCH_KEY : SQUAT_KEY, 'weight');
          await edited.fill(overlap ? '95' : '104');
          await edited.blur();
          await submitLifts(page);
          await uploaded.reached;
          if (overlap) await promote(page).press('Enter');
          loseReceipt.release();
          await expect(check).toBeVisible({ timeout: 3500 });
          await expect(check).toHaveCount(1);
          if (!overlap) {
            await promote(page).evaluate(button => (button as HTMLButtonElement).click());
          }
          expect(dialogs).toEqual([]);
          expect(writes.map(write => write.path)).toEqual([LIFTS]);
          expect(writes[0].data).toEqual(expect.arrayContaining([expect.objectContaining({ lift_key: BENCH_KEY })]));

          const matchingRead = reply(page, ROUTES.USER_PROFILE, 'GET');
          await check.click();
          expect((await matchingRead).ok()).toBe(true);
          await expect(check).toBeEnabled();
          await expect(check).toBeVisible();
          await promote(page).evaluate(button => (button as HTMLButtonElement).click());
          expect(dialogs).toEqual([]);

          if (overlap) {
            const held = signal();
            const releaseCheck = signal();
            const reads: string[] = [];
            await page.route(`**${ROUTES.USER_PROFILE}`, async route => {
              if (route.request().method() !== 'GET') return route.fallback();
              reads.push(route.request().url());
              held.release();
              await releaseCheck.reached;
              if (!route.request().failure()) await route.abort();
            });
            try {
              const checkAborted = page.waitForEvent('requestfailed', {
                predicate: request => new URL(request.url()).pathname === ROUTES.USER_PROFILE, timeout: 6000,
              });
              await check.click();
              await held.reached;
              await expect(check).toBeDisabled();
              await check.evaluate(button => (button as HTMLButtonElement).click());
              await checkAborted;
              await expect(check).toBeEnabled();
              expect(reads).toHaveLength(1);
            } finally {
              releaseCheck.release();
            }
          }

          // Every valid row was submitted. Editing again cannot truthfully report a save.
          await edited.fill(overlap ? '96' : '105');
          await edited.blur();
          await submitLifts(page);
          const retry = liftForm(page).getByRole('button', { name: 'Retry', exact: true });
          await expect(retry).toBeDisabled();
          await expect(liftStatus(page)).not.toHaveAttribute('data-autosave-status', 'saved');
          expect(writes.map(write => write.path)).toEqual([LIFTS]);
          expect(await readSavedLift(page, BENCH_KEY)).toEqual(overlap ? savedLift(BENCH_KEY, 95, 5) : benchBefore);
          expect(await readSavedLift(page, SQUAT_KEY)).toEqual(overlap ? squatBefore : savedLift(SQUAT_KEY, 104, 5));
        } finally {
          loseReceipt.release();
        }
      });
    }

  });

  guardedTest.describe('lost promotion response', () => {
    guardedTest.use({ consoleAllowlist: { expected: [
      ...expectedNetworkFailure('POST', PROMOTE),
      ...expectedHttpError('GET', 503, PROFILE_PAGE),
    ] } });

    guardedTest('reconciles a committed promotion when its response is lost', async ({ page, request }) => {
      await seedLearnedBench(request);
      await openProfile(page);
      const writes = observeWrites(page, [PROMOTE, LIFTS]);
      let reads = 0;
      await page.route(url => url.pathname === PROFILE_PAGE, async route => {
        expect(route.request().method()).toBe('GET');
        reads += 1;
        await route.fallback();
      });
      const { committed, drop } = await loseCommittedPromotion(page, { ...promotedBench, overwrote: true });

      try {
        expect(await confirmFrom(page, promote(page), true)).toMatch(/Current: 90 kg × 5/);
        await committed;
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        await liftField(page, SQUAT_KEY, 'weight').fill('104');
        await submitLifts(page);
        expect(writes).toEqual([{ path: PROMOTE, data: { exercise: BENCH, overwrite: true } }]);

        const bulk = reply(page, LIFTS, 'POST');
        drop();
        await readSuccess(await bulk);
        await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
        await expect.soft(liftField(page, BENCH_KEY, 'weight')).toHaveValue('112.5', { timeout: 1500 });
        await expect.soft(liftField(page, BENCH_KEY, 'reps')).toHaveValue('8', { timeout: 1500 });
        expect.soft(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, 104, 5));
        expect(reads).toBe(1);
        expect(writes.map(write => write.path)).toEqual([PROMOTE, LIFTS]);
      } finally {
        drop();
      }
    });

    guardedTest('protects an unverified lift while checking stale, failed and missing saved-lift reads', async ({ page, request }) => {
      await seedLearnedBench(request);
      await openProfile(page);
      const oldProfile = await request.get(PROFILE_PAGE);
      expect(oldProfile.ok()).toBe(true);
      const oldHtml = await oldProfile.text();
      const writes = observeWrites(page, [PROMOTE, LIFTS]);
      const verificationReads: string[] = [];
      let verification: 'stale' | 'failed' | 'missing' | 'real' = 'stale';
      await page.route(url => url.pathname === PROFILE_PAGE, async route => {
        expect(route.request().method()).toBe('GET');
        verificationReads.push(verification);
        if (verification === 'stale') {
          await route.fulfill({ status: 200, contentType: 'text/html', body: oldHtml });
        } else if (verification === 'failed') {
          await route.fulfill({ status: 503, contentType: 'text/html', body: '<h1>Unavailable</h1>' });
        } else if (verification === 'missing') {
          const withoutBench = await page.evaluate(html => {
            const doc = new DOMParser().parseFromString(html, 'text/html');
            doc.querySelector('#profile-lifts-form [data-lift-key="barbell_bench_press"]')?.remove();
            return doc.documentElement.outerHTML;
          }, oldHtml);
          await route.fulfill({ status: 200, contentType: 'text/html', body: withoutBench });
        } else {
          await route.fallback();
        }
      });
      const { committed, drop } = await loseCommittedPromotion(page, promotedBench);

      try {
        await confirmFrom(page, promote(page), true);
        await committed;
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        await liftField(page, BENCH_KEY, 'weight').fill('117');
        await liftField(page, SQUAT_KEY, 'weight').fill('104');
        await submitLifts(page);
        const unrelated = reply(page, LIFTS, 'POST');
        drop();
        await readSuccess(await unrelated);
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, 104, 5));
        expect.soft(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        const check = profileReview(page).getByRole('button', { name: 'Check saved lift', exact: true });
        await expect(check).toBeVisible({ timeout: 2500 });
        expect(verificationReads).toEqual(['stale']);
        expect(writes[1].data).toEqual(expect.arrayContaining([expect.objectContaining({ lift_key: SQUAT_KEY })]));
        expect(writes[1].data).not.toEqual(expect.arrayContaining([expect.objectContaining({ lift_key: BENCH_KEY })]));
        await expectLift(page, savedLift(BENCH_KEY, 117, 5));
        await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
        const settings = page.getByRole('link', { name: 'Calibration settings' });
        expect(await confirmFrom(page, settings, false)).toContain('Leave this page?');
        await expect(page).toHaveURL(PROFILE_PAGE);
        await expectLift(page, savedLift(BENCH_KEY, 117, 5));

        for (const outcome of ['failed', 'missing'] as const) {
          verification = outcome;
          const reading = reply(page, PROFILE_PAGE, 'GET');
          await check.click();
          const response = await reading;
          expect(response.status()).toBe(outcome === 'failed' ? 503 : 200);
          await response.finished();
          await expect(check).toBeEnabled();
          await expectLift(page, savedLift(BENCH_KEY, 117, 5));
          expect(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
          expect(writes.map(write => write.path)).toEqual([PROMOTE, LIFTS]);
        }
        expect(verificationReads).toEqual(['stale', 'failed', 'missing']);

        await post(request, RESET);
        expect((await dashboard(request)).learned).toEqual([]);
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        verification = 'real';
        const merged = reply(page, LIFTS, 'POST');
        await check.click();
        await readSuccess(await merged);
        await expect(check).toBeHidden();
        await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
        expect(verificationReads).toEqual(['stale', 'failed', 'missing', 'real']);
        expect(writes.map(write => write.path)).toEqual([PROMOTE, LIFTS, LIFTS]);
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(savedLift(BENCH_KEY, 117, 8));
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, 104, 5));
      } finally {
        drop();
      }
    });

    guardedTest('keeps a lost promotion unverified when the saved and proposed lift already match', async ({ page, request }) => {
      await post(request, LIFTS, [promotedBench]);
      await seedLearnedBench(request);
      await openProfile(page);
      const writes = observeWrites(page, [PROMOTE, LIFTS]);
      let reads = 0;
      await page.route(url => url.pathname === PROFILE_PAGE, async route => {
        expect(route.request().method()).toBe('GET');
        reads += 1;
        await route.fallback();
      });
      const { committed, drop } = await loseCommittedPromotion(page, {
        ...promotedBench, overwrote: true, previous: { weight_kg: 112.5, reps: 8 },
      });

      try {
        const prompt = await confirmFrom(page, promote(page), true);
        expect(prompt).toMatch(/Current: 112\.5 kg × 8/);
        expect(prompt).toMatch(/New[^:]*: 112\.5 kg × 8/);
        await committed;
        await liftField(page, BENCH_KEY, 'weight').fill('117');
        await liftField(page, SQUAT_KEY, 'weight').fill('104');
        await submitLifts(page);

        const unrelated = reply(page, LIFTS, 'POST');
        drop();
        await readSuccess(await unrelated);
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, 104, 5));
        expect.soft(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        const check = profileReview(page).getByRole('button', { name: 'Check saved lift', exact: true });
        await expect(check).toBeVisible({ timeout: 2500 });
        expect(reads).toBe(1);

        const again = reply(page, PROFILE_PAGE, 'GET');
        await check.click();
        expect((await again).ok()).toBe(true);
        await expect(check).toBeEnabled();
        await expectLift(page, savedLift(BENCH_KEY, 117, 8));
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
        expect(reads).toBe(2);
        expect(writes.map(write => write.path)).toEqual([PROMOTE, LIFTS]);
        expect(writes[1].data).not.toEqual(expect.arrayContaining([expect.objectContaining({ lift_key: BENCH_KEY })]));
      } finally {
        drop();
      }
    });
  });

  guardedTest.describe('reference lift promoted from a 101-rep scored set', () => {
    guardedTest.use({ consoleAllowlist: { expected: expectedHttpError('POST', 400, LIFTS) } });

    guardedTest('clears the failed lift save when promotion replaces its only invalid draft', async ({ page, request }) => {
      await seedLearnedBench(request);
      await openProfile(page);
      const writes = observeWrites(page, [LIFTS, PROMOTE]);
      const rejected = reply(page, LIFTS, 'POST');
      const reps = liftField(page, BENCH_KEY, 'reps');
      await reps.fill('101');
      await reps.blur();
      const validation = await rejected;
      expect(validation.status()).toBe(400);
      expect(await validation.json()).toMatchObject({ ok: false, status: 'error', error: { code: 'VALIDATION_ERROR' } });
      const retry = liftForm(page).getByRole('button', { name: 'Retry', exact: true });
      await expect(retry).toBeVisible();
      expect(await readSavedLift(page, BENCH_KEY)).toEqual(benchBefore);

      const acknowledged = reply(page, PROMOTE, 'POST');
      expect(await confirmFrom(page, promote(page), true)).toMatch(/Unsaved: 90 kg × 101/);
      expect(await readSuccess(await acknowledged)).toMatchObject(promotedBench);
      await expectLift(page, promotedBench);
      await expectLift(page, squatBefore);
      expect(await readSavedLift(page, BENCH_KEY)).toEqual(promotedBench);
      expect(await readSavedLift(page, SQUAT_KEY)).toEqual(squatBefore);
      await expect.soft(liftStatus(page)).not.toHaveAttribute('data-autosave-status', 'error', { timeout: 1500 });
      await expect.soft(retry).toBeHidden({ timeout: 750 });
      expect(writes.map(write => write.path)).toEqual([LIFTS, PROMOTE]);
    });

    guardedTest('saves unrelated lifts around promoted 101 reps and accepts a valid correction', async ({ page, request }) => {
      await seedLearnedBench(request, 101);
      await openProfile(page);
      const exceptional = savedLift(BENCH_KEY, 112.5, 101);
      const promotion = reply(page, PROMOTE, 'POST');
      expect(await confirmFrom(page, promote(page), true)).toMatch(/112\.5 kg × 101/);
      expect(await readSuccess(await promotion)).toMatchObject(exceptional);
      await expectLift(page, exceptional);
      expect(await readSavedLift(page, BENCH_KEY)).toEqual(exceptional);

      // The actual scored set exceeds the entry limit, on this page and a fresh page.
      for (const weight of [104, 106]) {
        const saved = reply(page, LIFTS, 'POST');
        await liftField(page, SQUAT_KEY, 'weight').fill(String(weight));
        const response = await saved;
        expect(response.ok(), await response.text()).toBe(true);
        await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
        expect(await readSavedLift(page, BENCH_KEY)).toEqual(exceptional);
        expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, weight, 5));
        await reloadProfile(page);
        await expectLift(page, exceptional);
      }

      // A companion edit stays a draft while a different lift can still save.
      await liftField(page, BENCH_KEY, 'weight').fill('115');
      const companion = reply(page, LIFTS, 'POST');
      await liftField(page, SQUAT_KEY, 'weight').fill('108');
      await readSuccess(await companion);
      await expectLift(page, savedLift(BENCH_KEY, 115, 101));
      expect(await readSavedLift(page, BENCH_KEY)).toEqual(exceptional);
      expect(await readSavedLift(page, SQUAT_KEY)).toEqual(savedLift(SQUAT_KEY, 108, 5));

      // A newly entered out-of-range value still follows the form's validation.
      const reps = liftField(page, BENCH_KEY, 'reps');
      const rejected = reply(page, LIFTS, 'POST');
      await reps.fill('102');
      expect(await reps.evaluate((field: HTMLInputElement) => field.validity.rangeOverflow)).toBe(true);
      const validation = await rejected;
      expect(validation.status()).toBe(400);
      expect(await validation.json()).toMatchObject({ ok: false, error: { code: 'VALIDATION_ERROR' } });
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'error');
      expect(await readSavedLift(page, BENCH_KEY)).toEqual(exceptional);

      const correction = reply(page, LIFTS, 'POST');
      await reps.fill('100');
      expect(await readSuccess(await correction)).toContainEqual(savedLift(BENCH_KEY, 115, 100));
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
      await reloadProfile(page);
      await expectLift(page, savedLift(BENCH_KEY, 115, 100));
      await expectLift(page, savedLift(SQUAT_KEY, 108, 5));
    });

    for (const [width, theme] of [[320, 'light'], [390, 'dark']] as const) {
      guardedTest(`keeps the active promotion toast and settled lift draft readable at ${width}px`, async ({ page, request, baseURL }) => {
        await seedLearnedBench(request, 101);
        expect(baseURL).toBeTruthy();
        await installFrameSettings(page);
        await openFramePass(page, baseURL!, ROUTES.USER_PROFILE, { width, theme, scale: 8 });
        await expect(promote(page)).toBeVisible();
        await page.evaluate(() => document.fonts.ready.then(() => {}));

        const promoted = reply(page, PROMOTE, 'POST');
        await confirmFrom(page, promote(page), true);
        expect(await readSuccess(await promoted)).toMatchObject(savedLift(BENCH_KEY, 112.5, 101));

        const weight = liftField(page, BENCH_KEY, 'weight');
        const row = liftForm(page).locator(`[data-lift-key="${BENCH_KEY}"]`);
        const notice = row.locator('[data-lift-save-note]');
        const toast = page.locator('#liveToast.bg-success');
        const value = '112.5 kg × 101';
        await expect(weight).toHaveValue('112.5');
        await weight.fill('115');
        await weight.press('ArrowLeft');
        await weight.evaluate(field => field.scrollIntoView({ behavior: 'instant', block: 'center' }));
        await expect(notice).toContainText(/edits to this lift remain unsaved/i);
        await expect(toast.locator('.toast-message')).toHaveText(`Promoted to Profile reference lift: ${BENCH} ${value}`);
        await expect(toast.getByRole('button', { name: 'Close', exact: true })).toBeVisible();

        const active = await toast.evaluate(async (surface, valueText) => {
          await Promise.all(surface.getAnimations().map(animation => animation.finished));
          const message = surface.querySelector('.toast-message')!;
          const text = message.firstChild!;
          const offset = text.textContent!.indexOf(valueText);
          const glyphs = document.createRange();
          glyphs.selectNodeContents(message);
          const value = document.createRange();
          value.setStart(text, offset);
          value.setEnd(text, offset + valueText.length);
          const bounds = surface.getBoundingClientRect();
          const insideViewport = (rect: DOMRect) => rect.width > 0 && rect.height > 0 &&
            rect.left >= -0.5 && rect.right <= innerWidth + 0.5 && rect.top >= -0.5 && rect.bottom <= innerHeight + 0.5;
          const insideSurface = (rect: DOMRect) => insideViewport(rect) &&
            rect.left >= bounds.left - 0.5 && rect.right <= bounds.right + 0.5;
          const close = surface.querySelector('button[aria-label="Close"]')!;
          const button = close.getBoundingClientRect();
          const target = document.elementFromPoint(button.left + button.width / 2, button.top + button.height / 2);
          const textFits = (range: Range) => range.getClientRects().length > 0 &&
            Array.from(range.getClientRects()).every(insideSurface);
          return {
            active: surface.classList.contains('show'),
            noPageOverflow: document.documentElement.scrollWidth <= innerWidth,
            surfaceFits: insideViewport(bounds),
            messageFits: textFits(glyphs),
            valueFits: textFits(value),
            closeFits: insideSurface(button) && close.contains(target),
          };
        }, value);
        expect.soft(active).toEqual({
          active: true, noPageOverflow: true, surfaceFits: true,
          messageFits: true, valueFits: true, closeFits: true,
        });

        await expect(toast).toBeHidden({ timeout: 7500 });
        await expect(weight).toBeFocused();
        await expect(weight).toHaveValue('115');
        await expect(liftField(page, BENCH_KEY, 'reps')).toHaveValue('101');
        await expect(liftStatus(page)).toContainText('Other lifts saved');
        await expect(notice).toBeInViewport({ ratio: 1 });
        expect(await notice.evaluate(node => {
          const range = document.createRange();
          range.selectNodeContents(node);
          const boxes = Array.from(range.getClientRects());
          return boxes.length > 0 && boxes.every(box => box.left >= 0 && box.right <= innerWidth &&
            box.top >= 0 && box.bottom <= innerHeight &&
            node.contains(document.elementFromPoint((box.left + box.right) / 2, (box.top + box.bottom) / 2)));
        })).toBe(true);
      });
    }
  });
});

test.describe('User Profile presentation', () => {
  test('Coverage Map explains that a region with a lift can open its reference input', async ({ page }) => {
    await page.goto(ROUTES.USER_PROFILE);
    const lead = profileMap(page).locator('.profile-bodymap-lead');
    await expect(lead).toContainText(
      /(?:select|choose|activate).*(?:muscle|region).*(?:open|reach|jump|go|take).*(?:lift|field|input)/i,
    );
    await expect(lead).toContainText(
      /actionable (?:muscle|region)|(?:muscle|region).*(?:with (?:a |an )?(?:reference|lift|action|target)|that (?:has|have))/i,
    );
  });

  test('each rep-range tier shows the three preset names and values on its native radios', async ({ page }) => {
    await page.goto(ROUTES.USER_PROFILE);
    const preferences = page.locator('#profile-preferences-form');
    const presets = [
      ['heavy', /Heavy.*4\s*[–-]\s*6/i],
      ['moderate', /Moderate.*6\s*[–-]\s*8/i],
      ['light', /Light.*10\s*[–-]\s*15/i],
    ] as const;
    for (const tier of ['complex', 'accessory', 'isolated']) {
      const group = preferences.locator(`[data-tier="${tier}"]`);
      await expect(group.getByRole('radio')).toHaveCount(3);
      for (const [preset, label] of presets) {
        const radio = group.locator(`input[type="radio"][value="${preset}"]`);
        const visibleLabel = radio.locator('xpath=..').locator('.ui-segmented__label');
        await expect.soft(visibleLabel).toBeVisible();
        await expect.soft(visibleLabel).toHaveText(label, { timeout: 750 });
        await expect.soft(radio).toHaveAccessibleName(label, { timeout: 750 });
      }
    }
    const complex = preferences.locator('[data-tier="complex"]');
    const heavy = complex.locator('input[value="heavy"]');
    await expect(heavy).toBeChecked();
    await heavy.press('ArrowRight');
    await expect(complex.locator('input[value="moderate"]')).toBeChecked();
    await expect(preferences.locator('[data-autosave-status]')).toHaveAttribute('data-autosave-status', 'saved');
  });

  test('Fatigue Context dependent selects show readable disabled paint at scale 8', async ({ page, baseURL }) => {
    const settings = '/api/user_profile/fatigue_context_settings';
    const reset = () => page.request.post(settings, { data: { enabled: false } });
    expect((await reset()).ok()).toBe(true);
    try {
      await installFrameSettings(page);
      await openFramePass(page, baseURL!, ROUTES.CONFIGURATION, { width: 360, scale: 8, theme: 'light' });
      const form = page.locator('#profile-fatigue-context-form');
      const selects = form.getByRole('combobox');
      const enabled = form.getByRole('checkbox');
      await expect(selects).toHaveCount(2);
      const paint = () => selects.evaluateAll(nodes => nodes.map(node => {
        const style = getComputedStyle(node);
        const canvas = document.createElement('canvas');
        canvas.width = canvas.height = 1;
        const context = canvas.getContext('2d', { willReadFrequently: true })!;
        const colors = [];
        for (let layer: Element | null = node; layer; layer = layer.parentElement) {
          colors.unshift(getComputedStyle(layer).backgroundColor);
        }
        for (const color of colors) {
          context.fillStyle = color;
          context.fillRect(0, 0, 1, 1);
        }
        const luminance = () => Array.from(context.getImageData(0, 0, 1, 1).data).slice(0, 3)
          .reduce((sum, channel, index) => {
            const value = channel / 255;
            return sum + [0.2126, 0.7152, 0.0722][index] *
              (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
          }, 0);
        const backdrop = luminance();
        context.globalAlpha = Number(style.opacity);
        context.fillStyle = style.webkitTextFillColor;
        context.fillRect(0, 0, 1, 1);
        const ink = luminance();
        return {
          shape: [style.backgroundColor, style.borderColor, style.borderStyle, style.backgroundImage, style.appearance],
          contrast: (Math.max(backdrop, ink) + 0.05) / (Math.min(backdrop, ink) + 0.05),
        };
      }));
      for (const select of await selects.all()) await expect(select).toBeDisabled();
      const off = await paint();
      await enabled.check();
      await expect(form.locator('[data-fatigue-context-text]')).toContainText('On');
      for (const select of await selects.all()) await expect(select).toBeEnabled();
      const on = await paint();
      for (const [index, { shape, contrast }] of off.entries()) {
        expect.soft(shape, `disabled fatigue select ${index + 1} differs from its enabled chrome`).not.toEqual(on[index].shape);
        expect.soft(contrast, `disabled fatigue select ${index + 1} retains readable text`).toBeGreaterThanOrEqual(4.5);
      }
      await enabled.uncheck();
      await expect(form.locator('[data-fatigue-context-text]')).toContainText('Off');
      for (const select of await selects.all()) await expect(select).toBeDisabled();
      expect(await paint()).toEqual(off);
    } finally {
      expect((await reset()).ok()).toBe(true);
    }
  });

  test('Learned Calibration keeps Confidence and Last observed table words intact', async ({ page }, info) => {
    await serveProfileDashboard(page);
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto(ROUTES.USER_PROFILE);
    const table = profileReview(page).getByRole('table');
    const labels = [
      table.getByRole('columnheader', { name: 'Confidence', exact: true }),
      table.getByRole('cell', { name: 'Medium', exact: true }),
      table.getByRole('columnheader', { name: 'Last observed', exact: true }),
      table.getByRole('cell', { name: '2026-11-26', exact: true }),
    ];
    const readings = [];
    for (const width of [768, 1440]) {
      await page.setViewportSize({ width, height: 1024 });
      await page.evaluate(() => document.fonts.ready);
      for (const label of labels) {
        await expect(label).toBeVisible();
        const words = await label.evaluate(node => {
          const result = [];
          const text = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
          for (let part = text.nextNode(); part; part = text.nextNode()) {
            for (const word of (part.textContent ?? '').matchAll(/\S+/g)) {
              const range = document.createRange();
              range.setStart(part, word.index);
              range.setEnd(part, word.index + word[0].length);
              const lines = new Set(Array.from(range.getClientRects(), rect => Math.round(rect.top))).size;
              result.push({ word: word[0], lines });
            }
          }
          return result;
        });
        const text = (await label.innerText()).trim();
        readings.push({ width, text, words });
        expect(words.map(word => word.word)).toEqual(text.split(/\s+/));
        for (const { word, lines } of words) {
          expect.soft(lines, `${word} in ${text} at ${width}px`).toBe(1);
        }
      }
    }
    await info.attach('profile-learned-table-word-lines', {
      body: JSON.stringify(readings, null, 2), contentType: 'application/json',
    });
  });

  test('renders each learned value and action once as a labeled phone card or table row', async ({ page }) => {
    await serveProfileDashboard(page);
    await page.setViewportSize({ width: 767, height: 900 });
    await page.goto(ROUTES.USER_PROFILE);
    const review = profileReview(page);
    const exercise = review.getByText(LONG_EXERCISE, { exact: true });
    await expect(exercise).toBeVisible();
    const table = review.getByRole('table');
    await expect.soft(table).toHaveCount(0, { timeout: 750 });
    const card = exercise.locator('xpath=ancestor::*[.//button][1]');
    for (const label of PROFILE_LEARNED_LABELS) {
      await expect.soft(card.getByText(label, { exact: true })).toBeVisible({ timeout: 500 });
    }
    for (const value of LONG_EXERCISE_READINGS) {
      await expect(card.getByText(value, { exact: true })).toBeVisible();
    }
    const unavailable = card.getByRole('button');
    await expect(unavailable).toBeDisabled();
    await expect.soft(card).toContainText(/unavailable|not eligible|cannot be promoted|can't be promoted/i, { timeout: 750 });
    await expect(promote(page)).toHaveCount(1);

    await page.setViewportSize({ width: 768, height: 1024 });
    await expect(table).toBeVisible();
    await expect(table.getByRole('columnheader')).toHaveText(PROFILE_LEARNED_LABELS);
    const row = table.getByRole('row').filter({ hasText: LONG_EXERCISE });
    const cells = row.getByRole('cell');
    await expect(cells).toHaveCount(7);
    await expect(await cells.allTextContents()).toEqual([
      ...LONG_EXERCISE_READINGS, expect.stringMatching(/Promote/i),
    ]);
    const headers = await table.getByRole('columnheader').evaluateAll(nodes =>
      nodes.map(node => getComputedStyle(node).fontSize));
    expect.soft(headers).toEqual(Array(7).fill('12px'));
    const numericCells = await cells.evaluateAll(nodes => nodes.slice(2, 5).map(node => {
      const style = getComputedStyle(node);
      return { size: style.fontSize, alignment: style.textAlign, numbers: style.fontVariantNumeric };
    }));
    for (const cell of numericCells) {
      expect.soft(cell.size).toBe('14px');
      expect.soft(cell.alignment).toMatch(/right|end/);
      expect.soft(cell.numbers).toContain('tabular-nums');
    }
    await expect(exercise).toHaveCount(1);
    await expect(promote(page)).toHaveCount(1);
  });

  test('keeps all seven columns local and keyboard reachable at 768 px', async ({ page }, info) => {
    await serveProfileDashboard(page);
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto(ROUTES.USER_PROFILE);
    const review = profileReview(page);
    const table = review.getByRole('table');
    const action = promote(page);
    await expect(action).toBeVisible();
    const panel = page.locator('[data-section="learned calibration"]');
    const panelBox = await panel.boundingBox();
    const tableBox = await table.boundingBox();
    expect(panelBox).not.toBeNull();
    expect(tableBox).not.toBeNull();
    const scrollRegion = review.getByRole('region').and(review.locator('[tabindex="0"]'))
      .filter({ has: page.locator('[data-learned-table]') });
    const localScroll = await scrollRegion.count();
    if (tableBox!.width > panelBox!.width + 1 || localScroll) {
      await expect(scrollRegion).toHaveCount(1, { timeout: 750 });
      await expect(scrollRegion).toHaveAccessibleName(/learned|calibration/i);
      expect(await scrollRegion.evaluate(node => node.scrollWidth - node.clientWidth)).toBeGreaterThan(1);
      await scrollRegion.focus();
      await expect(scrollRegion).toBeFocused();
      await page.keyboard.press('ArrowRight');
      await expect.poll(() => scrollRegion.evaluate(node => node.scrollLeft)).toBeGreaterThan(0);
    } else {
      await expect(scrollRegion).toHaveCount(0);
    }
    await action.focus();
    await expect(action).toBeFocused();
    const clip = await (localScroll ? scrollRegion : panel).boundingBox();
    const lastColumnAction = await action.boundingBox();
    expect(lastColumnAction!.x).toBeGreaterThanOrEqual(clip!.x - 1);
    expect(lastColumnAction!.x + lastColumnAction!.width).toBeLessThanOrEqual(clip!.x + clip!.width + 1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth))
      .toBeLessThanOrEqual(1);

    if (localScroll) {
      await scrollRegion.focus();
      await page.setViewportSize({ width: 767, height: 900 });
      await expect(scrollRegion).toHaveCount(0);
      await expect(action).toBeFocused();
      await page.setViewportSize({ width: 768, height: 1024 });
      await expect(scrollRegion).toHaveCount(1);
      const scroller = await scrollRegion.elementHandle();
      await scrollRegion.focus();
      await page.setViewportSize({ width: 1800, height: 1024 });
      await expect.poll(() => scroller!.evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(1);
      await expect(scrollRegion).toHaveCount(0);
      await expect.soft(action).toBeFocused({ timeout: 1000 });
      const fittedFocus = await page.evaluate(() => ({
        tag: document.activeElement?.tagName,
        name: document.activeElement?.getAttribute('aria-label'),
      }));

      await page.setViewportSize({ width: 768, height: 1024 });
      await expect(scrollRegion).toHaveCount(1);
      await scrollRegion.focus();
      const settings = page.getByRole('link', { name: 'Calibration settings' });
      await settings.focus();
      await expect(settings).toBeFocused();
      await page.setViewportSize({ width: 1800, height: 1024 });
      await expect(scrollRegion).toHaveCount(0);
      await expect(settings).toBeFocused();
      await info.attach('profile-table-fit-focus', {
        body: JSON.stringify({ fittedFocus, expected: await action.getAttribute('aria-label') }),
        contentType: 'application/json',
      });
    }
  });

  test('restores focus to the same learned action on both sides of a live resize', async ({ page }) => {
    await serveProfileDashboard(page);
    await page.setViewportSize({ width: 767, height: 900 });
    await page.goto(ROUTES.USER_PROFILE);
    const table = profileReview(page).getByRole('table');
    const action = promote(page);
    await expect(action).toBeVisible();
    await action.focus();
    await expect(action).toBeFocused();
    await expect.soft(table).toHaveCount(0, { timeout: 750 });
    await page.setViewportSize({ width: 768, height: 1024 });
    await expect(table).toBeVisible();
    await expect(action).toBeFocused();
    await expect(action).toHaveCount(1);
    await page.setViewportSize({ width: 767, height: 900 });
    await expect.soft(table).toHaveCount(0, { timeout: 750 });
    await expect(action).toBeFocused();
    await expect(action).toHaveCount(1);
  });

  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    test(`Front and Back map actions open collapsed lifts and focus their weight (${reducedMotion})`, async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.emulateMedia({ reducedMotion });
      await page.goto(ROUTES.USER_PROFILE);
      const map = profileMap(page);
      const popover = map.locator('[data-bodymap-popover]');
      const sides = [
        { side: 'front', name: /Chest/i, muscle: 'chest', lift: 'barbell_bench_press', disclosure: 'anterior' },
        { side: 'back', name: /Upper Back|Lats/i, muscle: 'lats', lift: 'barbell_row', disclosure: 'posterior' },
      ] as const;
      for (const { side, name, muscle, lift, disclosure } of sides) {
        const switchTo = map.locator(`[data-bodymap-side="${side}"]`);
        const otherSide = side === 'front' ? 'back' : 'front';
        await switchTo.click();
        await expect(switchTo).toHaveAttribute('aria-pressed', 'true');
        await expect(map.locator(`[data-bodymap-side="${otherSide}"]`)).toHaveAttribute('aria-pressed', 'false');
        await expect(popover).toBeHidden();
        const pane = mapPane(page, side);
        const other = mapPane(page, otherSide);
        await expect(pane.locator('svg')).toBeVisible();
        await expect(other.getByRole('button')).toHaveCount(0);
        const group = pane.getByRole('group').and(pane.locator('svg'));
        await expect.soft(group).toHaveAccessibleName(/Front|Back|Anterior|Posterior/i, { timeout: 600 });

        const paths = pane.locator(`[data-canonical-muscles="${muscle}"]`);
        const buttons = pane.getByRole('button', { name }).and(paths);
        await expect.soft(buttons).toHaveCount(await paths.count(), { timeout: 600 });
        const polygon = paths.first();
        const opticalTarget = pane.locator('[data-canonical-muscles="forearms"]').first();
        await expect(opticalTarget).toBeVisible();
        expect.soft(await opticalTarget.evaluate(node => node.getAttribute('tabindex'))).not.toBe('0');
        await expect(pane.getByRole('button').and(opticalTarget)).toHaveCount(0);

        const input = page.locator(`#lift-${lift}-weight`);
        const content = page.locator(`#profile-lifts-content-${disclosure}`);
        const toggle = page.locator(`[aria-controls="profile-lifts-content-${disclosure}"]`);
        for (const gesture of ['Enter', 'Space', 'click'] as const) {
          if (await content.isVisible()) await toggle.click();
          await expect(toggle).toHaveAttribute('aria-expanded', 'false');
          await expect(input).toBeHidden();
          await polygon.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
          await polygon.focus();
          await expect(popover).toBeVisible();
          if (gesture === 'click') await polygon.click();
          else await polygon.press(gesture);
          await expect.soft(content, `${side} ${gesture} opens the target section`).toBeVisible({ timeout: 750 });
          await expect.soft(toggle).toHaveAttribute('aria-expanded', 'true', { timeout: 600 });
          await expect.soft(toggle.locator('.toggle-text')).toHaveText('Hide', { timeout: 600 });
          await expect.soft(input, `${side} ${gesture} focuses the matching lift`).toBeFocused({ timeout: 600 });
          if (reducedMotion === 'reduce') {
            expect.soft(await input.evaluate(node => new Promise<boolean>(resolve => requestAnimationFrame(() => {
              const rect = node.getBoundingClientRect();
              resolve(rect.width > 0 && rect.top >= 0 && rect.bottom <= innerHeight);
            }))), `${side} ${gesture} reveals the lift without animated scrolling`).toBe(true);
          } else {
            await expect.soft(input).toBeInViewport({ timeout: 1000 });
          }
        }
      }

      const upperBack = mapPane(page, 'back').locator('[data-canonical-muscles="lats"]').first();
      const summary = map.locator('[data-sr-muscle="Upper Back"]');
      await upperBack.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
      await upperBack.focus();
      await expect(popover).toBeVisible();
      await expect.soft(popover.locator('[data-popover-state]')).toHaveText('No usable reference', { timeout: 750 });
      await expect.soft(popover).toContainText(/population estimate may be available/i, { timeout: 750 });
      await expect.soft(summary).toContainText(/no usable reference.*population estimate may be available/i, { timeout: 750 });
      await map.locator('[data-bodymap-side="front"]').click();
      await expect(popover).toBeHidden();
      await map.locator('[data-bodymap-side="back"]').click();
      await upperBack.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
      await upperBack.focus();
      await expect(popover).toBeVisible();
      await page.getByRole('heading', { level: 1, name: 'User Profile' }).click();
      await expect(popover).toBeHidden();
    });
  }

  for (const theme of ['light', 'dark'] as const) {
    test(`reference lift preview leaves the keyboard focus ring unobscured at 320 px (${theme})`,
      async ({ page, baseURL }, info) => {
        await installFrameSettings(page);
        await openFramePass(page, baseURL!, ROUTES.USER_PROFILE, { width: 320, scale: 8, theme });
        const icon = page.locator('[data-lift-key="barbell_bench_press"] .reference-lift-icon');
        await icon.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
        await page.locator('[aria-controls="profile-lifts-content-anterior"]').focus();
        await page.keyboard.press('Tab');
        await expect(icon).toBeFocused();

        const preview = page.getByRole('tooltip').and(page.locator('.exercise-image-preview'));
        const caption = preview.locator('.exercise-image-preview__caption');
        await expect(caption).toHaveText('Barbell Bench Press');
        await preview.locator('img').evaluate(node => (node as HTMLImageElement).decode());
        const readGeometry = () => icon.evaluate(async node => {
          await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
          const tip = document.getElementById('exercise-image-preview')!;
          const label = tip.querySelector('.exercise-image-preview__caption')!;
          const photo = tip.querySelector('img')!.getBoundingClientRect();
          const target = node.getBoundingClientRect();
          const bubble = tip.getBoundingClientRect();
          const captionRect = label.getBoundingClientRect();
          const style = getComputedStyle(node);
          const clearance = (parseFloat(style.outlineWidth) + Math.max(0, parseFloat(style.outlineOffset))) *
            node.currentCSSZoom;
          const ring = {
            left: target.left - clearance, top: target.top - clearance,
            right: target.right + clearance, bottom: target.bottom + clearance,
          };
          const inside = (box: { left: number; top: number; right: number; bottom: number },
                          clip: { left: number; top: number; right: number; bottom: number }) =>
            box.left >= clip.left && box.top >= clip.top && box.right <= clip.right && box.bottom <= clip.bottom;
          const viewport = {
            left: 0, top: Math.max(0, document.querySelector('#navbar')!.getBoundingClientRect().bottom),
            right: innerWidth, bottom: innerHeight,
          };
          const centerX = (target.left + target.right) / 2;
          const centerY = (target.top + target.bottom) / 2;
          return {
            thumbnail: target.toJSON(), tooltip: bubble.toJSON(), caption: captionRect.toJSON(),
            photo: { width: photo.width, height: photo.height },
            viewport,
            ring,
            focusVisible: node.matches(':focus-visible') && style.outlineStyle !== 'none' && clearance > 0,
            ringInsideViewport: inside(ring, viewport),
            tooltipInsideViewport: inside(bubble, viewport),
            captionInsideTooltipAndViewport: inside(captionRect, bubble) && inside(captionRect, viewport),
            centerCovered: centerX > bubble.left && centerX < bubble.right && centerY > bubble.top && centerY < bubble.bottom,
            overlapWidth: Math.max(0, Math.min(ring.right, bubble.right) - Math.max(ring.left, bubble.left)),
            overlapHeight: Math.max(0, Math.min(ring.bottom, bubble.bottom) - Math.max(ring.top, bubble.top)),
          };
        });
        const geometry = await readGeometry();
        await info.attach('profile-thumbnail-focus-geometry', {
          body: JSON.stringify(geometry, null, 2), contentType: 'application/json',
        });
        expect.soft(geometry.focusVisible && geometry.ringInsideViewport).toBe(true);
        expect.soft(geometry.captionInsideTooltipAndViewport && geometry.tooltipInsideViewport).toBe(true);
        expect.soft(Math.abs(geometry.photo.width - geometry.photo.height), 'ordinary mobile keeps the full square photo')
          .toBeLessThan(1);
        expect.soft(geometry.photo.width, 'ordinary mobile fills the preview content width')
          .toBeCloseTo(geometry.caption.width, 0);
        expect.soft(geometry.centerCovered, 'tooltip leaves the thumbnail center uncovered').toBe(false);
        expect.soft(geometry.overlapWidth * geometry.overlapHeight, 'tooltip leaves the painted focus outline clear').toBe(0);

        if (theme === 'light') {
          await page.setViewportSize({ width: 320, height: 400 });
          await icon.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
          await expect(icon).toBeFocused();
          const short = await readGeometry();
          await info.attach('profile-short-thumbnail-focus-geometry', {
            body: JSON.stringify(short, null, 2), contentType: 'application/json',
          });
          expect.soft(short.focusVisible && short.ringInsideViewport).toBe(true);
          expect.soft(short.captionInsideTooltipAndViewport && short.tooltipInsideViewport).toBe(true);
          expect.soft(short.overlapWidth * short.overlapHeight, 'short viewport keeps the focus outline clear').toBe(0);
          expect.soft(short.photo.height, 'short viewport constrains the image').toBeLessThan(geometry.photo.height);
          expect.soft(short.photo.height).toBeGreaterThan(0);
        }

        await page.keyboard.press('Escape');
        await expect(preview).toBeHidden();
        await expect(icon).toBeFocused();
        await expect(icon).not.toHaveAttribute('aria-describedby', /exercise-image-preview/);
      });
  }

  test('the shared thumbnail retains right-side desktop Plan hover and dismissal', async ({ page }) => {
    await addPlanRow(page.request, ROUTINE_A, BENCH);
    await page.setViewportSize({ width: 1440, height: 900 });
    await loadPlan(page);
    const thumbnail = page.getByTestId('exercise-table').locator('img.exercise-thumbnail');
    await expect(thumbnail).toHaveCount(1);
    const preview = page.getByRole('tooltip').and(page.locator('.exercise-image-preview'));
    await thumbnail.hover();
    await expect(preview).toHaveText(BENCH);
    await preview.locator('img').evaluate(node => (node as HTMLImageElement).decode());
    await expect.poll(async () => {
      const box = await preview.boundingBox();
      const trigger = await thumbnail.boundingBox();
      return !!box && !!trigger && box.x >= trigger.x + trigger.width && box.x + box.width <= 1440;
    }, { message: 'wide Plan uses the fitting right side' }).toBe(true);
    await page.mouse.move(1, 1);
    await expect(preview).toBeHidden();
    await thumbnail.hover();
    await expect(preview).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(preview).toBeHidden();
  });

  test('reference lift preview shows the actual image and caption and follows focus, scroll and resize', async ({ page }) => {
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto(ROUTES.USER_PROFILE);
    const icon = page.locator('[data-lift-key="barbell_bench_press"] .reference-lift-icon');
    const preview = page.getByRole('tooltip').and(page.locator('.exercise-image-preview'));
    await icon.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
    await icon.focus();
    await expect(preview).toBeVisible();
    await expect(preview).toHaveText('Barbell Bench Press');
    await expect(icon).toHaveAccessibleDescription('Barbell Bench Press');
    const actualImage = await icon.evaluate(node => (node as HTMLImageElement).currentSrc);
    expect(actualImage).toContain('/free-exercise-db/exercises/');
    const image = preview.locator('img');
    await expect(image).toHaveAttribute('src', actualImage);
    await expect.poll(() => image.evaluate(node => (node as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
    const top = await preview.evaluate(node => node.getBoundingClientRect().top);
    await page.evaluate(() => scrollBy({ top: 80, behavior: 'instant' }));
    await expect.poll(() => preview.evaluate(node => node.getBoundingClientRect().top)).toBeLessThan(top);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect.poll(() => preview.evaluate(node => {
      const box = node.getBoundingClientRect();
      return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight;
    })).toBe(true);
    await page.keyboard.press('Escape');
    await expect(preview).toBeHidden();
    await expect(icon).toBeFocused();
    await expect(icon).not.toHaveAttribute('aria-describedby', /exercise-image-preview/);
    await page.keyboard.press('Tab');
    await icon.focus();
    await expect(preview).toBeVisible();
    await page.keyboard.press('Tab');
    await expect(preview).toBeHidden();
    await icon.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
    await icon.hover();
    await expect(preview).toBeVisible();
    await page.mouse.move(1, 1);
    await expect(preview).toBeHidden();
  });
});

test.describe('User Profile', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.USER_PROFILE);
    await waitForPageReady(page);
  });

  test('onboarding banner is visible and collapsible', async ({ page }) => {
    const banner = page.locator('.profile-onboarding');
    await expect(banner).toBeVisible();
    await expect(banner).toContainText('About this page');
    await expect.soft(banner).toContainText(/start(?:ing)? weight, reps and effort/i, { timeout: 750 });
    await expect(banner).toContainText('Reference Lifts');
    await expect(banner).toContainText('Rep-Range Preferences');
    await expect.soft(banner).not.toContainText(/Min Sets|Max Sets|every exercise/i, { timeout: 750 });

    const toggle = banner.locator('.collapse-toggle');
    await expect(toggle).toHaveAttribute('aria-expanded', 'true');
    await expect(banner.locator('#profile-onboarding-content')).toBeVisible();
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await expect(banner.locator('#profile-onboarding-content')).toBeHidden();
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'true');
    await expect(banner.locator('#profile-onboarding-content')).toBeVisible();
  });

  test('all Profile disclosures work by keyboard and name their section', async ({ page }) => {
    const sections: Array<[string, RegExp]> = [
      ['profile-onboarding-content', /About this page|onboarding/i],
      ['profile-insights-content', /How the system sees you|insights/i],
      ['profile-bodymap-content', /Coverage Map/i],
      ['profile-demographics-content', /Demographics/i],
      ['profile-lifts-content-anterior', /Reference Lifts.*Anterior/i],
      ['profile-lifts-content-posterior', /Reference Lifts.*Posterior/i],
      ['profile-preferences-content', /Rep-Range Preferences/i],
      ['profile-calibration-content', /Learned Calibration/i],
    ];
    const profile = page.getByTestId('user-profile-page');
    await expect(profile.locator('.collapse-toggle')).toHaveCount(sections.length);
    for (const [contentId, title] of sections) {
      const toggle = profile.locator(`.collapse-toggle[aria-controls="${contentId}"]`);
      const content = page.locator(`#${contentId}`);
      const text = toggle.locator('.toggle-text');
      const chevron = toggle.locator('[aria-hidden="true"]').first();
      const name = (verb: string) => new RegExp(`(?=.*${verb})(?=.*(?:${title.source}))`, 'i');

      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
      await expect(content).toBeVisible();
      await expect(text).toHaveText('Hide');
      await expect.soft(toggle).toHaveAccessibleName(name('Hide'), { timeout: 500 });
      const expandedChevron = await chevron.evaluate(el => [
        el.getAttribute('class'), getComputedStyle(el).transform, el.innerHTML,
      ]);

      const normalFocusPaint = await toggle.evaluate(el => getComputedStyle(el).boxShadow);
      await toggle.press('Enter');
      expect(await content.isHidden(), `${contentId} is immediately hidden`).toBe(true);
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await expect(text).toHaveText('Show');
      await expect(chevron).toBeVisible();
      expect.soft(await chevron.evaluate(el => [
        el.getAttribute('class'), getComputedStyle(el).transform, el.innerHTML,
      ]), `${contentId} chevron indicates the changed state`).not.toEqual(expandedChevron);
      await expect.soft(toggle).toHaveAccessibleName(name('Show'), { timeout: 500 });
      await expect(toggle).toBeFocused();
      expect.soft(await toggle.evaluate((el, previousShadow) => {
        const paint = getComputedStyle(el);
        return el.matches(':focus-visible') &&
          ((paint.outlineStyle !== 'none' && parseFloat(paint.outlineWidth) > 0) || paint.boxShadow !== previousShadow);
      }, normalFocusPaint), `visible keyboard focus on ${contentId}`).toBe(true);
      await page.keyboard.press('Tab');
      expect(await content.evaluate(element => element.contains(document.activeElement))).toBe(false);

      await toggle.press('Space');
      expect(await content.isVisible(), `${contentId} is immediately visible`).toBe(true);
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
      await expect(text).toHaveText('Hide');
      await expect(toggle).toBeFocused();
    }
  });

  test('reference lifts explainer toggles open and shows the worked example', async ({ page }) => {
    const explainer = page.locator('.profile-explainer');
    await expect(explainer).toBeVisible();
    await expect(explainer).not.toHaveAttribute('open', '');

    const summary = explainer.locator('.profile-explainer-summary');
    await expect(summary).toContainText('How does this work?');

    await summary.press('Enter');
    await expect(explainer).toHaveAttribute('open', '');

    const body = explainer.locator('.profile-explainer-body');
    await expect(body).toBeVisible();
    await expect.soft(body).toContainText(/(?:min\(reps,\s*12\)|reps.*(?:cap|up to).*12|cap.*reps.*12)/i, { timeout: 750 });
    await expect(body).toContainText('1.00');
    await expect(body).toContainText('0.70');
    await expect(body).toContainText('0.40');
    await expect(body).toContainText('Heavy');
    await expect(body).toContainText('Moderate');
    await expect(body).toContainText('Light');
    const example = body.locator('.profile-explainer-example:visible');
    await expect(example).toHaveAttribute('data-unit-example', 'metric');
    await expect.soft(example).toContainText(/38\s*kg\s*×\s*6[–-]8/i, { timeout: 750 });
    await expect(example).toContainText('Barbell Back Squat');
    await expect(example).toContainText('Leg Press');
    await expect.soft(body).toContainText(/0\.60/, { timeout: 750 });
    await expect.soft(body).toContainText(/per.hand/i, { timeout: 750 });
    await expect.soft(body).toContainText(/round.*equipment/i, { timeout: 750 });
    await expect.soft(body).toContainText(/bodyweight.*(?:recorded reps|reps.*recorded)/i, { timeout: 750 });
    await expect.soft(body).toContainText(/cold.start.*Light/i, { timeout: 750 });
    await summary.press('Space');
    await expect(explainer).not.toHaveAttribute('open', '');
  });

  test('gender select shows Male/Female labels and no Other option (Issue #2)', async ({ page }) => {
    const select = page.locator('#profile-gender');
    const options = select.locator('option:not([value=""])');
    await expect(options).toHaveCount(2);

    const male = select.locator('option[value="M"]');
    await expect(male).toHaveCount(1);
    await expect(male).toHaveText('Male');

    const female = select.locator('option[value="F"]');
    await expect(female).toHaveCount(1);
    await expect(female).toHaveText('Female');

    await expect(select.locator('option[value="Other"]')).toHaveCount(0);
  });

  test('layout renders Demographics + Preferences row above full-width Reference Lifts at desktop width (Issue #24)', async ({ page }) => {
    await page.setViewportSize({ width: 1360, height: 900 });

    const demographics = page.locator('.user-profile-layout > [data-section="demographics"]');
    const referenceLifts = page.locator('.user-profile-layout > [data-section="reference lifts"]');
    const preferences = page.locator('.user-profile-layout > [data-section="rep preferences"]');

    const [demoBox, refBox, prefBox] = await Promise.all([
      demographics.boundingBox(),
      referenceLifts.boundingBox(),
      preferences.boundingBox(),
    ]);
    if (!demoBox || !refBox || !prefBox) {
      throw new Error('Expected all profile sections to render with a bounding box');
    }

    // Issue #24 follow-up: Demographics + Rep-Range Preferences share row 1
    // (mirroring the overview grid above), Reference Lifts spans row 2 at
    // the full page width. The two upper cards share roughly the same top
    // edge with Demographics on the left.
    expect(Math.abs(demoBox.y - prefBox.y)).toBeLessThan(8);
    expect(demoBox.x).toBeLessThan(prefBox.x);

    // Reference Lifts sits below both upper cards.
    expect(refBox.y).toBeGreaterThan(demoBox.y + demoBox.height - 4);
    expect(refBox.y).toBeGreaterThan(prefBox.y + prefBox.height - 4);

    // Reference Lifts spans the full layout width — wider than the sum of
    // the two upper cards minus the inter-column gap.
    expect(refBox.width).toBeGreaterThan(demoBox.width + prefBox.width - 32);
  });

  test('layout collapses to single column on mobile', async ({ page }) => {
    await page.setViewportSize({ width: 600, height: 900 });

    const demographics = page.locator('.user-profile-layout > [data-section="demographics"]');
    const referenceLifts = page.locator('.user-profile-layout > [data-section="reference lifts"]');
    const preferences = page.locator('.user-profile-layout > [data-section="rep preferences"]');

    const [demoBox, refBox, prefBox] = await Promise.all([
      demographics.boundingBox(),
      referenceLifts.boundingBox(),
      preferences.boundingBox(),
    ]);
    if (!demoBox || !refBox || !prefBox) {
      throw new Error('Expected all profile sections to render with a bounding box');
    }

    // Stacked vertically: Reference Lifts below Demographics, Preferences below Reference Lifts.
    expect(refBox.y).toBeGreaterThan(demoBox.y + demoBox.height - 4);
    expect(prefBox.y).toBeGreaterThan(refBox.y + refBox.height - 4);
  });

  test('reference lifts split into anterior and posterior cards at desktop width (Issue #24)', async ({ page }) => {
    await page.setViewportSize({ width: 1360, height: 900 });

    // Both side-by-side cards must render with the standard data-section
    // hooks the route + bodymap rely on.
    const anteriorCard = page.locator('[data-section="reference lifts anterior"]');
    const posteriorCard = page.locator('[data-section="reference lifts posterior"]');
    await expect(anteriorCard).toBeVisible();
    await expect(posteriorCard).toBeVisible();

    const [anteriorBox, posteriorBox] = await Promise.all([
      anteriorCard.boundingBox(),
      posteriorCard.boundingBox(),
    ]);
    if (!anteriorBox || !posteriorBox) {
      throw new Error('Expected both Reference Lifts cards to render with a bounding box');
    }
    // Side-by-side from 1360px: shared top edge, anterior left of posterior.
    expect(Math.abs(anteriorBox.y - posteriorBox.y)).toBeLessThan(8);
    expect(anteriorBox.x).toBeLessThan(posteriorBox.x);

    // Chest sits on the anterior card; Hamstrings sits on the posterior card.
    const chestRow = anteriorCard.locator('.reference-lift-row[data-lift-key="barbell_bench_press"]');
    const hamstringRow = posteriorCard.locator('.reference-lift-row[data-lift-key="romanian_deadlift"]');
    await expect(chestRow).toBeVisible();
    await expect(hamstringRow).toBeVisible();
    await expect(chestRow).toHaveAttribute('data-side', 'anterior');
    await expect(hamstringRow).toHaveAttribute('data-side', 'posterior');

    // Filling a chest reference lift inside the anterior card flips the
    // Coverage map's chest entry to `state-measured` (Issue #19 live update
    // still wires through after the partition lands).
    await chestRow.locator('[name="weight_kg"]').fill('100');
    await chestRow.locator('[name="reps"]').fill('5');
    const chestPolygon = page
      .locator('.profile-bodymap .muscle-region[data-bodymap-muscle="Chest"]')
      .first();
    await expect(chestPolygon).toHaveClass(/state-measured/, { timeout: 4000 });
  });

  test('reference-lift rows stack vertically inside each card at desktop width (Issue #24)', async ({ page }) => {
    await page.setViewportSize({ width: 1360, height: 900 });

    // Issue #15's inner 2-column row layout is intentionally reverted — the
    // ~290 px-wide side cards are too narrow for the existing label/weight/
    // reps row template. Rows must therefore stack vertically inside each
    // card (next row sits below the previous row, not next to it).
    const chestSlugs = [
      'barbell_bench_press',
      'dumbbell_bench_press',
      'incline_bench_press',
    ];
    const [row0, row1, row2] = await Promise.all(
      chestSlugs.map(slug =>
        page
          .locator(`.reference-lift-row[data-lift-key="${slug}"]`)
          .boundingBox()
      )
    );
    if (!row0 || !row1 || !row2) {
      throw new Error('Expected the first three Chest reference-lift rows to render');
    }
    // Each row drops below the previous one, all sharing roughly the same
    // left edge (single column inside the card).
    expect(row1.y).toBeGreaterThan(row0.y + row0.height - 4);
    expect(row2.y).toBeGreaterThan(row1.y + row1.height - 4);
    expect(Math.abs(row0.x - row1.x)).toBeLessThan(8);
    expect(Math.abs(row0.x - row2.x)).toBeLessThan(8);
  });

  test('reference lifts cards stack at tablet width (Issue #24)', async ({ page }) => {
    await page.setViewportSize({ width: 1024, height: 900 });

    const anteriorCard = page.locator('[data-section="reference lifts anterior"]');
    const posteriorCard = page.locator('[data-section="reference lifts posterior"]');

    const [anteriorBox, posteriorBox] = await Promise.all([
      anteriorCard.boundingBox(),
      posteriorCard.boundingBox(),
    ]);
    if (!anteriorBox || !posteriorBox) {
      throw new Error('Expected both Reference Lifts cards to render with a bounding box');
    }
    // Below 1360 px the cards stack vertically — Anterior on top, Posterior
    // below. They should share roughly the same left edge.
    expect(posteriorBox.y).toBeGreaterThan(anteriorBox.y + anteriorBox.height - 4);
    expect(Math.abs(anteriorBox.x - posteriorBox.x)).toBeLessThan(8);
  });

  test('reference lifts cards stack on mobile (Issue #24)', async ({ page }) => {
    await page.setViewportSize({ width: 600, height: 900 });

    const anteriorCard = page.locator('[data-section="reference lifts anterior"]');
    const posteriorCard = page.locator('[data-section="reference lifts posterior"]');

    const [anteriorBox, posteriorBox] = await Promise.all([
      anteriorCard.boundingBox(),
      posteriorCard.boundingBox(),
    ]);
    if (!anteriorBox || !posteriorBox) {
      throw new Error('Expected both Reference Lifts cards to render with a bounding box');
    }
    // Mobile: cards stack identically to tablet, no horizontal overflow.
    expect(posteriorBox.y).toBeGreaterThan(anteriorBox.y + anteriorBox.height - 4);
  });

  test('reference lifts stack one-per-row on mobile inside the card', async ({ page }) => {
    await page.setViewportSize({ width: 600, height: 900 });

    const chestSlugs = ['barbell_bench_press', 'dumbbell_bench_press'];
    const [row0, row1] = await Promise.all(
      chestSlugs.map(slug =>
        page
          .locator(`.reference-lift-row[data-lift-key="${slug}"]`)
          .boundingBox()
      )
    );
    if (!row0 || !row1) {
      throw new Error('Expected the first two Chest reference-lift rows to render');
    }
    // Mobile single-column: row 1 sits below row 0, not next to it.
    expect(row1.y).toBeGreaterThan(row0.y + row0.height - 4);
  });

  test('per-hand hint is visible only next to dumbbell reference-lift rows', async ({ page }) => {
    // Issue #10: dumbbell weights are entered per hand (one dumbbell).
    // The questionnaire surfaces a "(per hand)" hint inline next to the
    // Weight label on every dumbbell-equipped lift, and nowhere else.
    // The fuller "Per hand — one dumbbell" description lives in the
    // hint's title attribute (hover tooltip).
    const dumbbellRow = page.locator(
      '.reference-lift-row[data-lift-key="dumbbell_bench_press"]'
    );
    const dumbbellHint = dumbbellRow.locator('.reference-lift-hand-hint');
    await expect(dumbbellRow).toHaveAttribute('data-dumbbell', 'true');
    await expect(dumbbellHint).toBeVisible();
    await expect(dumbbellHint).toContainText('per hand');
    await expect(dumbbellHint).toHaveAttribute('title', /one dumbbell/);
    const weight = dumbbellRow.locator('[name="weight_kg"]');
    await expect.soft(weight).toHaveAccessibleName(/Dumbbell Bench Press.*Weight.*per hand/i, { timeout: 750 });
    await expect(weight).toHaveAccessibleDescription(/per hand/i);

    // Sanity-check a second dumbbell row (lateral raise) — same hint.
    const lateralRow = page.locator(
      '.reference-lift-row[data-lift-key="dumbbell_lateral_raise"]'
    );
    await expect(lateralRow.locator('.reference-lift-hand-hint')).toBeVisible();

    // Non-dumbbell rows must NOT carry the hint or the data flag.
    const barbellRow = page.locator(
      '.reference-lift-row[data-lift-key="barbell_bench_press"]'
    );
    await expect(barbellRow).not.toHaveAttribute('data-dumbbell', 'true');
    await expect(barbellRow.locator('.reference-lift-hand-hint')).toHaveCount(0);
  });

  test('reference lifts questionnaire renders new Calves / Glutes-Hips / Lower-Back rows under the correct muscle headings (Issue #20)', async ({ page }) => {
    // Each row carries its own data-lift-key + sits inside a group whose
    // first sibling is the muscle-group <h4>. Asserting (a) the row exists
    // and (b) the nearest preceding heading text matches the expected
    // group catches mis-grouped slugs (e.g. a glute compound that ends
    // up under Lower Back) without depending on exact pixel positions.
    const expectations: Array<{ slug: string; group: RegExp }> = [
      // Calves expansion.
      { slug: 'seated_calf_raise', group: /^Calves$/ },
      { slug: 'leg_press_calf_raise', group: /^Calves$/ },
      { slug: 'smith_machine_calf_raise', group: /^Calves$/ },
      { slug: 'single_leg_standing_calf_raise', group: /^Calves$/ },
      { slug: 'donkey_calf_raise', group: /^Calves$/ },
      // Issue #24 — "Legs — Quads & Glutes" → "Quads" (anterior),
      // "Legs — Hamstrings" → "Hamstrings". Glute-dominant compounds +
      // isolations live under "Glutes / Hip" alongside `machine_hip_abduction`
      // (now joined by `hip_thrust`, which moved out of the legacy quads
      // group). Bilateral leg compounds (Bulgarian split squat, reverse
      // lunge) stay anterior under "Quads". Sumo deadlift + seated good
      // morning stay posterior under "Hamstrings".
      { slug: 'barbell_glute_bridge', group: /^Glutes \/ Hip$/ },
      { slug: 'cable_pull_through', group: /^Glutes \/ Hip$/ },
      { slug: 'b_stance_hip_thrust', group: /^Glutes \/ Hip$/ },
      { slug: 'cable_kickback', group: /^Glutes \/ Hip$/ },
      { slug: 'hip_thrust', group: /^Glutes \/ Hip$/ },
      { slug: 'bulgarian_split_squat', group: /^Quads$/ },
      { slug: 'reverse_lunge', group: /^Quads$/ },
      { slug: 'sumo_deadlift', group: /^Hamstrings$/ },
      { slug: 'seated_good_morning', group: /^Hamstrings$/ },
      // Lower back expansion.
      { slug: 'loaded_back_extension', group: /^Lower Back$/ },
      { slug: 'reverse_hyperextension', group: /^Lower Back$/ },
      { slug: 'jefferson_curl', group: /^Lower Back$/ },
    ];

    for (const { slug, group } of expectations) {
      const row = page.locator(`.reference-lift-row[data-lift-key="${slug}"]`);
      await expect(row, `row visible: ${slug}`).toBeVisible();

      const groupHeading = await row.evaluate((el) => {
        // Walk previous siblings up to the closest .reference-lift-group-title.
        let cursor: Element | null = el.previousElementSibling;
        while (cursor) {
          if (cursor.classList.contains('reference-lift-group-title')) {
            return cursor.textContent?.trim() ?? '';
          }
          cursor = cursor.previousElementSibling;
        }
        return '';
      });
      expect(groupHeading, `group heading for ${slug}`).toMatch(group);
    }
  });

  test('Profile nav link gets active highlight on /user_profile and loses it on navigation away (Issue #12)', async ({ page }) => {
    const profileNav = page.locator(SELECTORS.NAV_USER_PROFILE);
    await expect(profileNav).toBeVisible();
    await expect(profileNav).toHaveClass(/\bactive\b/);

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    await expect(page.locator(SELECTORS.NAV_USER_PROFILE)).not.toHaveClass(/\bactive\b/);
    await expect(page.locator(SELECTORS.NAV_WORKOUT_PLAN)).toHaveClass(/\bactive\b/);
  });

  test('profile page saves each section without reloading', async ({ page }) => {
    await expect(page.locator(SELECTORS.PAGE_USER_PROFILE)).toBeVisible();
    await expect(page.locator(SELECTORS.NAV_USER_PROFILE)).toBeVisible();

    const demographicsPill = page.locator('#profile-demographics-form [data-autosave-status]');
    const liftsPill = page.locator('#profile-lifts-form [data-autosave-status]');
    const preferencesPill = page.locator('#profile-preferences-form [data-autosave-status]');

    await page.locator('#profile-gender').selectOption('M');
    await page.locator('#profile-age').fill('30');
    await page.locator('#profile-height').fill('180');
    await page.locator('#profile-weight').fill('80');
    await page.locator('#profile-experience').fill('5');
    await expect(demographicsPill).toHaveAttribute('data-autosave-status', 'saved', { timeout: 5000 });

    const benchRow = page.locator('.reference-lift-row[data-lift-key="barbell_bench_press"]');
    await benchRow.locator('[name="weight_kg"]').fill('100');
    await benchRow.locator('[name="reps"]').fill('5');
    await expect(liftsPill).toHaveAttribute('data-autosave-status', 'saved', { timeout: 5000 });

    await page.locator('label.segmented-option:has(input[name="complex"][value="moderate"])').click();
    await expect(preferencesPill).toHaveAttribute('data-autosave-status', 'saved', { timeout: 5000 });

    await page.reload();
    await waitForPageReady(page);
    await expect(page.locator('#profile-age')).toHaveValue('30');
    await expect(benchRow.locator('[name="weight_kg"]')).toHaveValue('100.0');
    await expect(page.locator('input[name="complex"][value="moderate"]')).toBeChecked();
  });

  test('"How the system sees you" card renders cold-start anchors and updates as the user fills demographics + reference lifts (Issue #17)', async ({ page }) => {
    // The file-level beforeEach only nulls bench + bicep curl. Some other
    // tests in this suite POST `preacher_curl` to the API as part of their
    // setup; null every high-impact slug here to guarantee a clean band.
    await page.request.post('/api/user_profile/lifts', {
      data: [
        'barbell_bench_press', 'barbell_back_squat', 'romanian_deadlift',
        'weighted_pullups', 'military_press', 'barbell_bicep_curl',
        'triceps_extension', 'barbell_row', 'standing_calf_raise',
        'preacher_curl',
      ].map(lift_key => ({ lift_key, weight_kg: null, reps: null })),
    });
    await page.reload();
    await waitForPageReady(page);

    const card = page.locator('[data-section="profile insights"]');
    await expect(card).toBeVisible();
    await expect(card).toContainText('How the system sees you');

    // Empty profile → population_only band, stats tiles flag the empty fields.
    // (Issue #18 replaced the classification line with stats tiles.)
    await expect(card.locator('[data-insights-band]')).toHaveAttribute('data-band-key', 'population_only');
    await expect(card.locator('[data-insights-tile="bodyweight"][data-empty="true"]')).toBeVisible();
    await expect(card.locator('[data-insights-tile="experience"][data-empty="true"]')).toBeVisible();
    // Anchors hidden until demographics are complete.
    await expect(card.locator('[data-insights-anchors]')).toBeHidden();

    // Only the count sits in the ring; the label beside it does not repeat it on screen.
    await expect(card.locator('[data-donut-count]')).toHaveText(/^0\/\d+$/);
    await expect(card.locator('.profile-insights-band-label')).toHaveText(/^0 of \d+ Usable reference lifts$/);
    await expect(card.locator('.profile-insights-band-text')).not.toContainText(/\d+ ?\/ ?\d+/);
    // The widest count, total/total, stays clear of the ring's inner edge.
    expect(await card.locator('[data-insights-donut]').evaluate(ring => {
      const count = ring.querySelector('[data-donut-count]')!;
      const shown = count.textContent!;
      const total = shown.split('/')[1];
      count.textContent = `${total}/${total}`;
      const range = document.createRange();
      range.selectNodeContents(count);
      const text = range.getBoundingClientRect();
      count.textContent = shown;
      const svg = ring.querySelector('svg')!;
      const track = svg.querySelector('circle')!;
      const box = svg.getBoundingClientRect();
      const scale = box.width / svg.viewBox.baseVal.width;
      const inner = (track.r.baseVal.value - Number(track.getAttribute('stroke-width')) / 2) * scale;
      const cx = box.left + box.width / 2;
      const cy = box.top + box.height / 2;
      return Math.max(...[text.left, text.right].flatMap(x =>
        [text.top, text.bottom].map(y => Math.hypot(x - cx, y - cy)))) < inner;
    }), 'total/total touches the ring').toBe(true);

    // On a wide desktop the expanded card ends level with Coverage map; collapsed, it stays compact.
    const viewport = page.viewportSize()!;
    await page.setViewportSize({ width: 1920, height: 1080 });
    const bottomGap = () => page.evaluate(() => {
      const box = (name: string) => document.querySelector(`[data-section="${name}"]`)!.getBoundingClientRect();
      return Math.round(box('muscle coverage').bottom - box('profile insights').bottom);
    });
    await expect.poll(bottomGap).toBe(0);
    const insightsToggle = card.locator('[aria-controls="profile-insights-content"]');
    await insightsToggle.click();
    await expect.poll(bottomGap).toBeGreaterThan(200);
    await insightsToggle.click();
    await expect.poll(bottomGap).toBe(0);
    await page.setViewportSize(viewport);

    // Fill demographics — cold-start anchors should appear with non-empty values.
    await page.locator('#profile-gender').selectOption('M');
    await page.locator('#profile-weight').fill('75');
    await page.locator('#profile-experience').fill('3');
    await expect(card.locator('[data-insights-anchors]')).toBeVisible();
    const anchorList = card.locator('[data-anchor-list]');
    // At least Bench / Squat / Deadlift / OHP anchors render with a 1RM number.
    await expect(anchorList.locator('li[data-anchor-slug="barbell_bench_press"]')).toContainText('kg 1RM');
    await expect(anchorList.locator('li[data-anchor-slug="barbell_back_squat"]')).toContainText('kg 1RM');
    await expect(anchorList.locator('li[data-anchor-slug="romanian_deadlift"]')).toContainText('kg 1RM');
    await expect(anchorList.locator('li[data-anchor-slug="military_press"]')).toContainText('kg 1RM');

    // Save the bench reference — band advances to "partial" + Replaced list shows bench.
    const benchRow = page.locator('.reference-lift-row[data-lift-key="barbell_bench_press"]');
    await benchRow.locator('[name="weight_kg"]').fill('100');
    await benchRow.locator('[name="reps"]').fill('5');
    await expect(card.locator('[data-band-pill]')).toHaveText(/Partially personalised/);
    await expect(card.locator('[data-insights-replaced]')).toBeVisible();
    await expect(
      card.locator('[data-replaced-list] li[data-replaced-slug="barbell_bench_press"]')
    ).toContainText('Barbell Bench Press');
    // The bench shouldn't appear in next-high-impact list anymore.
    await expect(
      card.locator('[data-missing-list] li[data-missing-slug="barbell_bench_press"]')
    ).toHaveCount(0);

    // A wide desktop lays the list sections out two per row; a phone keeps one column.
    const sectionBoxes = () => card.locator('.profile-insights-lists > .profile-insights-section:visible').evaluateAll(
      sections => sections.map(section => {
        const box = section.getBoundingClientRect();
        return { left: Math.round(box.left), top: Math.round(box.top) };
      }));
    await page.setViewportSize({ width: 1920, height: 1080 });
    await expect.poll(async () => {
      const [first, second] = await sectionBoxes();
      return second.top === first.top && second.left > first.left;
    }).toBe(true);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect.poll(async () => new Set((await sectionBoxes()).map(box => box.left)).size).toBe(1);
    await page.setViewportSize(viewport);
  });

  test('Accuracy band advances from population-only to mostly-personalised after saving 5+ reference lifts (Issue #17)', async ({ page }) => {
    const { inputs } = await profileServerReading(page);
    const emptyLifts = inputs.map(lift_key => ({ lift_key, weight_kg: null, reps: null }));
    await post(page.request, LIFTS, emptyLifts);
    await page.reload();
    await waitForPageReady(page);

    const card = page.locator('[data-section="profile insights"]');
    const band = card.locator('[data-insights-band]');
    await expect(band).toHaveAttribute('data-band-key', 'population_only');
    const fillRow = async (slug: string, weight: string, reps: string) => {
      await liftField(page, slug, 'weight').fill(weight);
      await liftField(page, slug, 'reps').fill(reps);
    };

    try {
      await fillRow('barbell_bench_press', '100', '5');
      await fillRow('barbell_row', '80', '5');
      await fillRow('military_press', '60', '5');
      await fillRow('barbell_bicep_curl', '40', '6');
      await fillRow('triceps_extension', '30', '8');

      // Each leg lift must qualify on its own, both while editing and on the saved Profile.
      for (const leg of [
        'barbell_back_squat', 'barbell_glute_bridge', 'cable_pull_through', 'bulgarian_split_squat',
        'b_stance_hip_thrust', 'reverse_lunge', 'sumo_deadlift',
        'dumbbell_bulgarian_split_squat', 'dumbbell_reverse_lunge',
      ]) {
        await expect(band).toHaveAttribute('data-band-key', 'partial');
        await fillRow(leg, '60', '5');
        await expect(card.locator('[data-band-count]')).toHaveText(/^6 of \d+$/);
        await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
        const saved = await profileServerReading(page);
        expect.soft({
          saved: saved.band,
          live: await band.getAttribute('data-band-key'),
          label: await card.locator('[data-band-pill]').innerText(),
        }, leg).toEqual({ saved: 'mostly', live: 'mostly', label: 'Mostly personalised' });
        await fillRow(leg, '', '');
      }
      // A second Chest row must qualify Chest on its own once the bench press is gone.
      await fillRow('barbell_bench_press', '', '');
      await fillRow('barbell_back_squat', '60', '5');
      await expect(band).toHaveAttribute('data-band-key', 'partial');
      await fillRow('incline_dumbbell_bench_press', '24', '8');
      await expect(card.locator('[data-band-count]')).toHaveText(/^6 of \d+$/);
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
      expect({
        saved: (await profileServerReading(page)).band,
        live: await band.getAttribute('data-band-key'),
      }, 'incline_dumbbell_bench_press').toEqual({ saved: 'mostly', live: 'mostly' });
      await fillRow('incline_dumbbell_bench_press', '', '');
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
    } finally {
      await post(page.request, LIFTS, emptyLifts);
    }
  });

  test('demographics-only profile seeds a non-zero cold-start estimate on the Plan page (Issue #16)', async ({ page }) => {
    await page.request.post('/api/user_profile', {
      data: {
        gender: 'M',
        age: 30,
        height_cm: 180,
        weight_kg: 75,
        experience_years: 3,
      },
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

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

    // 75 kg M intermediate (3 yrs) × Chest male ratio 1.00 × intermediate
    // multiplier 1.0 × tier 1.0 × Light pct 0.65 ≈ 48.75 (barbell complex
    // increment 1.25). The forced Light preset gives 10–15 reps / RIR 2 /
    // RPE 8 regardless of complex tier so the seeded suggestion errs
    // toward under-prescription.
    await expect(page.locator('#weight')).toHaveValue('48.75');
    await expect(page.locator('#min_rep')).toHaveValue('10');
    await expect(page.locator('#max_rep_range')).toHaveValue('15');
    await expect(page.locator('#rir')).toHaveValue('2');
    await expect(page.locator('#rpe')).toHaveValue('8');
    await expect(page.locator('#workout-estimate-provenance')).toHaveText(
      'from population estimate',
    );
  });

  test('workout plan applies profile estimate and preserves it after add', async ({ page }) => {
    await page.request.post('/api/user_profile/lifts', {
      data: [{ lift_key: 'preacher_curl', weight_kg: 35, reps: 8 }],
    });

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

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

    let estimateRequests = 0;
    page.on('request', request => {
      if (request.url().includes('/api/user_profile/estimate')) {
        estimateRequests += 1;
      }
    });

    await page.locator(SELECTORS.EXERCISE_SEARCH).selectOption('EZ Bar Preacher Curl');

    // Issue #14: iso→iso direct match no longer double-discounts. Epley(35,8)
    // ≈ 44.33 × 1.00 (iso/iso) × 0.65 (light) ≈ 28.82 → barbell isolated
    // rounding → 28.75 (was 11.25 pre-fix).
    await expect(page.locator('#weight')).toHaveValue('28.75');
    await expect(page.locator('#sets')).toHaveValue('3');
    await expect(page.locator('#min_rep')).toHaveValue('10');
    await expect(page.locator('#max_rep_range')).toHaveValue('15');
    await expect(page.locator('#rir')).toHaveValue('2');
    await expect(page.locator('#rpe')).toHaveValue('8');
    await expect(page.locator('#workout-estimate-provenance')).toHaveText('from your profile');
    expect(estimateRequests).toBe(1);

    const added = reply(page, '/add_exercise', 'POST');
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    const { id } = await readSuccess<{ id: number }>(await added);
    await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(/added/i);
    expect((await planData(page.request)).find(row => row.id === id)).toMatchObject({
      exercise: 'EZ Bar Preacher Curl', sets: 3, weight: 28.75,
      min_rep_range: 10, max_rep_range: 15, rir: 2, rpe: 8,
    });

    // KI-005 / OWNER-2 (Reading A): a successful Add Exercise preserves the
    // PRE-ADD control values. The six assertions below are the contract.
    await expect(page.locator('#weight')).toHaveValue('28.75');
    await expect(page.locator('#sets')).toHaveValue('3');
    await expect(page.locator('#min_rep')).toHaveValue('10');
    await expect(page.locator('#max_rep_range')).toHaveValue('15');
    await expect(page.locator('#rir')).toHaveValue('2');
    await expect(page.locator('#rpe')).toHaveValue('8');

    // KI-005 / OWNER-10 (re-scoped OWNER-8): after a successful Add Exercise the
    // ancillary estimate metadata — provenance explicitly named — must be
    // NEUTRALIZED. Reading A keeps the user's pre-add values, so the estimate
    // metadata no longer necessarily describes what is displayed and must NOT
    // keep claiming a source for it. Neutral wording such as "current values"
    // is fine (or the line may be hidden/cleared); a false source claim such as
    // "from your profile" is not. This assertion is CRITERIA-DERIVED from the
    // OWNER-10 ruling text alone (not from the implementation diff), and OWNER-10
    // supersedes the OWNER-6-pinned `toHaveText('from your profile')` HERE only.
    // The six Reading-A value assertions above and both estimateRequests locks
    // (kept per OWNER-6) are untouched — the PRE-add provenance assertion (an
    // exercise IS selected there, so the claim is true) also stays as-is.
    const postAddProvenance = page.locator('#workout-estimate-provenance');
    if (await postAddProvenance.isVisible()) {
      await expect(postAddProvenance).not.toHaveText(
        /from your profile|from your last set|population estimate|related exercise|learned/i,
      );
    }

    // ...and it preserves them WITHOUT re-fetching/re-applying the estimate:
    // the post-success reset/estimate path is gone (OWNER-2), so the estimate
    // request count must be unchanged from the single deliberate-selection
    // fetch above. A post-add estimate request here would mean the estimate is
    // overwriting the user's values (the rejected Reading B).
    expect(estimateRequests).toBe(1);
  });

  test('coverage map renders, flips Chest to measured after saving bench, and scrolls on click (Issue #19)', async ({ page }) => {
    await page.request.post('/api/user_profile/lifts', {
      data: [
        'barbell_bench_press', 'barbell_back_squat', 'romanian_deadlift',
        'weighted_pullups', 'military_press', 'barbell_bicep_curl',
        'triceps_extension', 'preacher_curl',
      ].map(lift_key => ({ lift_key, weight_kg: null, reps: null })),
    });
    await page.reload();
    await waitForPageReady(page);

    const card = page.locator('[data-section="muscle coverage"]');
    await expect(card).toBeVisible();
    await expect(card).toContainText('Coverage map');

    // (a) Anterior diagram renders with all coverage muscles in the
    //     cold-start outline state on first visit.
    const frontPane = card.locator('[data-bodymap-pane="front"]');
    await expect(frontPane).toBeVisible();
    // Polygons exist and got the data-bodymap-muscle attribute.
    const chestRegions = frontPane.locator('.muscle-region[data-bodymap-muscle="Chest"]');
    await expect(chestRegions.first()).toBeVisible();
    await expect(chestRegions.first()).toHaveClass(/state-cold_start_only/);

    // SR summary mirrors the same state.
    await expect(card.locator('[data-sr-muscle="Chest"]')).toHaveAttribute(
      'data-sr-state',
      'cold_start_only',
    );

    // (b) Filling Barbell Bench Press flips the Chest polygon to measured.
    const benchRow = page.locator('.reference-lift-row[data-lift-key="barbell_bench_press"]');
    await benchRow.locator('[name="weight_kg"]').fill('100');
    await benchRow.locator('[name="reps"]').fill('5');
    await expect(chestRegions.first()).toHaveClass(/state-measured/);
    await expect(card.locator('[data-sr-muscle="Chest"]')).toHaveAttribute(
      'data-sr-state',
      'measured',
    );

    // (c) Hover popover lists the saved lift.
    // Issue #24: scroll the page back to the top so the bodymap polygon
    // sits clear of the 64 px sticky navbar (the half-width Coverage-map
    // card renders the chest region at ~48 × 42 px, small enough that the
    // navbar overlay intercepts a hover whose scrollIntoView lands the
    // polygon at the viewport top after Playwright scrolled down to fill
    // the bench row in the form below). `force: true` then skips the
    // actionability re-check while the popover-driven flex reflow inside
    // `.profile-bodymap-stage` settles.
    await page.evaluate(() => window.scrollTo(0, 0));
    await chestRegions.first().hover({ force: true });
    const popover = card.locator('[data-bodymap-popover]');
    await expect(popover).toBeVisible();
    await expect(popover).toContainText('Barbell Bench Press');
    await expect(popover.locator('[data-popover-state]')).toHaveText('Measured');

    // (d) Clicking a cold-start polygon scrolls its improvement-lift row
    //     into view. Calves only has standing_calf_raise — clicking it
    //     should focus that input. Dispatch the click event directly via
    //     the DOM rather than going through Playwright's pointer click —
    //     `force: true` would fire at the SVG polygon's rectangular
    //     bounding box centre, which can fall outside the polygon's
    //     actual path (so the SVG receives the click and the polygon's
    //     handler never runs); a synthetic `click` on the polygon
    //     element invokes the same listener that a real user click on
    //     the polygon would.
    const calvesRegion = frontPane.locator('.muscle-region[data-bodymap-muscle="Calves"]').first();
    await calvesRegion.evaluate(el => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })));
    await expect(
      page.locator('#lift-standing_calf_raise-weight')
    ).toBeFocused();

    // Side toggle: clicking "Back" hides the front pane and reveals back.
    await card.locator('[data-bodymap-side="back"]').click();
    await expect(frontPane).toBeHidden();
    await expect(card.locator('[data-bodymap-pane="back"]')).toBeVisible();
    await expect(card.locator('[data-bodymap-side="back"]')).toHaveClass(/is-active/);
  });

  test('coverage map renders MuscleMap art; Upper Back / Lower Back regions track their chains (§3.6)', async ({ page }) => {
    await page.request.post('/api/user_profile/lifts', {
      data: [
        'barbell_bench_press', 'barbell_back_squat', 'romanian_deadlift',
        'weighted_pullups', 'military_press', 'barbell_bicep_curl',
        'triceps_extension', 'preacher_curl', 'barbell_row',
      ].map(lift_key => ({ lift_key, weight_kg: null, reps: null })),
    });
    await page.reload();
    await waitForPageReady(page);

    const card = page.locator('[data-section="muscle coverage"]');
    await expect(card).toBeVisible();

    // (a) The Profile coverage map mounts the MuscleMap SVG art.
    //     The generated SVG carries a unique root id we can probe.
    await expect(card.locator('svg#body-anterior-hypertrophy-advanced')).toHaveCount(1);
    await expect(card.locator('svg#body-posterior-hypertrophy-advanced')).toHaveCount(1);

    // (b) MuscleMap back exposes single-key regions: the lat-wing maps to the
    //     Upper Back coverage chain, lower-back to Lower Back. Toggle to the
    //     back pane so the polygons are visible (the default side is 'front').
    await card.locator('[data-bodymap-side="back"]').click();
    const backPane = card.locator('[data-bodymap-pane="back"]');
    await expect(backPane).toBeVisible();
    const upperBackRegion = backPane.locator('.muscle-region[data-canonical-muscles="lats"]').first();
    const lowerBackRegion = backPane.locator('.muscle-region[data-canonical-muscles="lower-back"]').first();
    await expect(upperBackRegion).toBeVisible();
    await expect(upperBackRegion).toHaveAttribute('data-bodymap-muscle', 'Upper Back');
    await expect(lowerBackRegion).toHaveAttribute('data-bodymap-muscle', 'Lower Back');

    // (c) With no lift numbers filled, both chains are cold_start_only.
    await expect(upperBackRegion).toHaveClass(/state-cold_start_only/);
    await expect(lowerBackRegion).toHaveClass(/state-cold_start_only/);

    // (d) Filling barbell_row → Upper Back region flips to measured; the
    //     separate Lower Back region stays cold_start_only.
    const rowInput = page.locator('.reference-lift-row[data-lift-key="barbell_row"]');
    await rowInput.locator('[name="weight_kg"]').fill('80');
    await rowInput.locator('[name="reps"]').fill('5');
    await expect(upperBackRegion).toHaveClass(/state-measured/);
    await expect(lowerBackRegion).toHaveClass(/state-cold_start_only/);
    await expect(card.locator('[data-sr-muscle="Upper Back"]')).toHaveAttribute(
      'data-sr-state',
      'measured',
    );
    await expect(card.locator('[data-sr-muscle="Lower Back"]')).toHaveAttribute(
      'data-sr-state',
      'cold_start_only',
    );

    // (e) Filling the deadlift family promotes the Lower Back region too.
    const deadliftInput = page.locator('.reference-lift-row[data-lift-key="romanian_deadlift"]');
    await deadliftInput.locator('[name="weight_kg"]').fill('120');
    await deadliftInput.locator('[name="reps"]').fill('5');
    await expect(lowerBackRegion).toHaveClass(/state-measured/);

    // (f) Forearms regions have no backend coverage chain → state-not_assessed
    //     and no `data-bodymap-muscle` attribute (a known §3.6 limitation).
    const forearmRegion = backPane.locator('.muscle-region[data-canonical-muscles="forearms"]').first();
    await expect(forearmRegion).toHaveClass(/state-not_assessed/);
    await expect(forearmRegion).not.toHaveAttribute('data-bodymap-muscle', /.+/);
  });

  test('"How the system sees you" card surfaces stats tiles, cohort bar, and donut after demographics + lift (Issue #18)', async ({ page }) => {
    await page.request.post('/api/user_profile/lifts', {
      data: [
        'barbell_bench_press', 'barbell_back_squat', 'romanian_deadlift',
        'weighted_pullups', 'military_press', 'barbell_bicep_curl',
        'triceps_extension', 'preacher_curl',
      ].map(lift_key => ({ lift_key, weight_kg: null, reps: null })),
    });
    await page.reload();
    await waitForPageReady(page);

    const card = page.locator('[data-section="profile insights"]');
    await expect(card).toBeVisible();

    // (a) The four stats tiles always render — even with no demographics.
    for (const key of ['bodyweight', 'height', 'age', 'experience']) {
      await expect(card.locator(`[data-insights-tile="${key}"]`)).toBeVisible();
    }
    // Empty state: tiles carry the data-empty marker the CSS keys off of.
    await expect(card.locator('[data-insights-tile="bodyweight"][data-empty="true"]')).toBeVisible();
    await expect(card.locator('[data-insights-tile="experience"][data-empty="true"]')).toBeVisible();
    // Height + age are flagged unused regardless of fill state.
    await expect(card.locator('[data-insights-tile="height"][data-unused="true"]')).toBeVisible();
    await expect(card.locator('[data-insights-tile="age"][data-unused="true"]')).toBeVisible();

    // Cohort summary shows a "fill these to calibrate" hint when empty.
    await expect(card.locator('[data-cohort-summary]')).toContainText(/fill these to calibrate/);

    // Cohort bars hidden until a canonical compound is filled.
    await expect(card.locator('[data-insights-bars]')).toBeHidden();

    // Fill demographics so the tiles and cohort summary describe the entered data.
    await page.locator('#profile-gender').selectOption('M');
    await page.locator('#profile-weight').fill('75');
    await page.locator('#profile-experience').fill('3');
    await page.locator('#profile-age').fill('34');
    await page.locator('#profile-height').fill('178');

    await expect(card.locator('[data-insights-tile="bodyweight"] [data-tile-value]')).toContainText('75 kg');
    await expect(card.locator('[data-insights-tile="bodyweight"] [data-tile-cohort]')).toContainText(/Cohort: 70/);
    await expect(card.locator('[data-insights-tile="experience"] [data-tile-value]')).toContainText('Intermediate');
    await expect(card.locator('[data-insights-tile="experience"] [data-tile-cohort]')).toContainText(/×1.00/);
    await expect(card.locator('[data-insights-tile="height"] [data-tile-value]')).toContainText('178');
    await expect(card.locator('[data-insights-tile="age"] [data-tile-value]')).toContainText('34');
    const cohort = card.locator('[data-cohort-summary]');
    await expect(cohort).toHaveText(
      /^Estimator cohort: male, age 25[–-]45, bodyweight 70[–-]90 kg, intermediate \(3 yrs trained\)\.$/i,
    );
    await expect(cohort).not.toContainText(/Suggestions are calibrated|fill these to calibrate/i);

    // (b) Saving one canonical compound reveals a cohort bar row.
    const benchRow = page.locator('.reference-lift-row[data-lift-key="barbell_bench_press"]');
    await benchRow.locator('[name="weight_kg"]').fill('100');
    await benchRow.locator('[name="reps"]').fill('5');

    await expect(card.locator('[data-insights-bars]')).toBeVisible();
    const benchBar = card.locator('[data-bar-list] [data-bar-slug="barbell_bench_press"]');
    await expect(benchBar).toBeVisible();
    await expect(benchBar).toContainText('Barbell Bench Press');
    // Epley(100, 5) ≈ 116.7 kg.
    await expect(benchBar).toContainText(/116\.7/);
    // Cold-start anchor 75 × Chest male 1.0 × intermediate 1.0 = 75 kg.
    await expect(benchBar).toContainText(/cold-start ≈ 75/);
    // Cohort upper at the next tier: 75 × (1.2 / 1.0) = 90 kg.
    await expect(benchBar).toContainText(/cohort upper ≈ 90/);

    // (c) Donut count matches the accuracy band count.
    await expect(card.locator('[data-band-count]')).toHaveText(/^1 of \d+$/);
    await expect(card.locator('[data-donut-count]')).toHaveText(/^1\/\d+$/);
  });

  test('Body Composition snapshot surfaces BFP/ACE line and Lean Mass sub-line on Profile (Issues #17 + #18)', async ({ page }) => {
    // Seed demographics + save a Body Composition snapshot via the public
    // API, then reload Profile. The display hooks read the latest snapshot
    // and only render when one exists — so the snapshot itself drives the
    // visibility assertions.
    await page.request.post('/api/user_profile', {
      data: { gender: 'M', age: 34, height_cm: 180, weight_kg: 80, experience_years: 3 },
    });

    // Clean any stale snapshots from prior test runs so the pre-condition
    // assertion (no display hooks) is deterministic.
    const existing = await page.request.get('/api/body_composition/snapshots');
    if (existing.ok()) {
      const body = await existing.json();
      for (const snap of body.data ?? []) {
        await page.request.delete(`/api/body_composition/snapshots/${snap.id}`);
      }
    }

    const card = page.locator('[data-section="profile insights"]');
    await page.reload();
    await waitForPageReady(page);
    // Pre-condition: no snapshot yet, so neither display hook should render.
    await expect(card.locator('[data-body-fat-line]')).toHaveCount(0);
    await expect(card.locator('[data-tile-lean-mass]')).toHaveCount(0);

    // Save a Navy-method snapshot for a male user — BFP ≈ 15.5%, lean mass ≈ 67.6 kg
    // (waist 85, neck 38, height 180). Validates the live Profile-page surface.
    const snapResp = await page.request.post('/api/body_composition/snapshot', {
      data: { neck_cm: 38, waist_cm: 85 },
    });
    expect(snapResp.ok()).toBeTruthy();

    await page.reload();
    await waitForPageReady(page);

    const bfpLine = card.locator('[data-body-fat-line]');
    await expect(bfpLine).toBeVisible();
    await expect(bfpLine).toContainText('Body fat:');
    await expect(bfpLine).toContainText('%');
    await expect(bfpLine).toContainText('(ACE)');

    const leanSubline = card.locator('[data-insights-tile="bodyweight"] [data-tile-lean-mass]');
    await expect(leanSubline).toBeVisible();
    await expect(leanSubline).toContainText(/Lean mass: \d+(\.\d+)? kg/);
  });
});

const HAND_PAIRS = [
  { total: 'incline_bench_press', hand: 'incline_dumbbell_bench_press', group: /^Chest$/ },
  { total: 'bulgarian_split_squat', hand: 'dumbbell_bulgarian_split_squat', group: /^Quads$/ },
  { total: 'reverse_lunge', hand: 'dumbbell_reverse_lunge', group: /^Quads$/ },
] as const;
const TOTAL_HINT_KEYS = [
  'incline_bench_press', 'bulgarian_split_squat', 'reverse_lunge', 'triceps_extension', 'side_bend',
] as const;
const PAIR_KEYS: string[] = HAND_PAIRS.flatMap(pair => [pair.total, pair.hand]);
const clearPairs = () => PAIR_KEYS.map(lift_key => ({ lift_key, weight_kg: null, reps: null }));
const MEASUREMENT_SYSTEM = '/api/user_profile/measurement_system';

async function expectSaved(page: Page, expected: Lift) {
  await expect.poll(() => readSavedLift(page, expected.lift_key)).toEqual(expected);
}

test.describe('Per-hand reference lift pairs (#978)', () => {
  test.beforeEach(async ({ page }) => {
    await post(page.request, LIFTS, clearPairs());
    await page.goto(ROUTES.USER_PROFILE);
    await waitForPageReady(page);
  });
  test.afterEach(async ({ page }) => {
    await post(page.request, MEASUREMENT_SYSTEM, { measurement_system: 'metric' });
    await post(page.request, LIFTS, clearPairs());
  });

  test('each per-hand row follows its total partner with the right hint, and the note sits under Chest and Quads', async ({ page }) => {
    for (const pair of HAND_PAIRS) {
      const total = page.locator(`.reference-lift-row[data-lift-key="${pair.total}"]`);
      const hand = page.locator(`.reference-lift-row[data-lift-key="${pair.hand}"]`);
      await expect(hand, pair.hand).toHaveAttribute('data-dumbbell', 'true');
      await expect(hand.locator('.reference-lift-hand-hint')).toHaveText('(per hand)');
      await expect(total.locator('.reference-lift-hand-hint')).toHaveText('(total)');
      expect(await hand.evaluate(el => el.previousElementSibling?.getAttribute('data-lift-key')), pair.hand)
        .toBe(pair.total);
      expect(await hand.evaluate(el => {
        let cursor: Element | null = el.previousElementSibling;
        while (cursor && !cursor.classList.contains('reference-lift-group-title')) cursor = cursor.previousElementSibling;
        return cursor?.textContent?.trim() ?? '';
      }), pair.hand).toMatch(pair.group);
    }
    await expect(page.locator('.reference-lift-row[data-lift-key="incline_bench_press"] .reference-lift-label-text span'))
      .toHaveText('Incline Barbell Bench Press');
    for (const key of TOTAL_HINT_KEYS) {
      const row = page.locator(`.reference-lift-row[data-lift-key="${key}"]`);
      await expect(row.locator('.reference-lift-hand-hint'), key).toHaveText('(total)');
      await expect(row).not.toHaveAttribute('data-dumbbell', 'true');
    }
    const notes = page.locator('[data-total-load-note]');
    await expect(notes).toHaveCount(2);
    for (const note of await notes.all()) {
      await expect(note).toBeVisible();
      await expect(note).toHaveText(/Fields marked \(total\) hold the total load\. If you saved a per-hand weight in one, enter it in the matching \(per hand\) field\./);
    }
    for (const group of ['Chest', 'Quads']) {
      expect(await page.locator('.reference-lift-group-title', { hasText: new RegExp(`^${group}$`) }).evaluate(el => {
        let cursor = el.nextElementSibling;
        while (cursor && !cursor.classList.contains('reference-lift-group-title')) {
          if (cursor.hasAttribute('data-total-load-note')) return true;
          cursor = cursor.nextElementSibling;
        }
        return false;
      }), group).toBe(true);
    }
  });

  for (const pair of HAND_PAIRS) {
    test(`autosaving ${pair.hand} leaves ${pair.total} unchanged through a reload and a clear (AC3)`, async ({ page }) => {
      const total = savedLift(pair.total, 60, 6);
      await post(page.request, LIFTS, [total]);
      await page.reload();
      await waitForPageReady(page);
      await expectLift(page, total);

      await liftField(page, pair.hand, 'weight').fill('24');
      await liftField(page, pair.hand, 'reps').fill('8');
      await expectSaved(page, savedLift(pair.hand, 24, 8));
      await expect(liftStatus(page)).toHaveAttribute('data-autosave-status', 'saved');
      await reloadProfile(page);
      await waitForPageReady(page);
      await expectLift(page, savedLift(pair.hand, 24, 8));
      await expectLift(page, total);
      expect(await readSavedLift(page, pair.total)).toEqual(total);

      await liftField(page, pair.hand, 'weight').fill('');
      await liftField(page, pair.hand, 'reps').fill('');
      await expectSaved(page, savedLift(pair.hand, null, null));
      await reloadProfile(page);
      await waitForPageReady(page);
      await expectLift(page, savedLift(pair.hand, null, null));
      await expectLift(page, total);
      expect(await readSavedLift(page, pair.total)).toEqual(total);
    });
  }

  test('a saved per-hand weight shows in lb on an imperial Profile while the stored value stays in kg', async ({ page }) => {
    const hand = 'incline_dumbbell_bench_press';
    await post(page.request, LIFTS, [savedLift(hand, 24, 8)]);
    await post(page.request, MEASUREMENT_SYSTEM, { measurement_system: 'imperial' });
    await reloadProfile(page);
    await waitForPageReady(page);
    await expect(liftField(page, hand, 'weight')).toHaveValue('52.91');
    await expect(liftField(page, hand, 'reps')).toHaveValue('8');
    await expect(page.locator(`.reference-lift-row[data-lift-key="${hand}"] [data-entry-unit]`)).toHaveText('lb');
    expect(await readSavedLift(page, hand)).toEqual(savedLift(hand, 24, 8));
  });

  guardedTest.describe('failed lift save', () => {
    const resource = 'Failed to load resource: the server responded with a status of 500';
    guardedTest.use({ consoleAllowlist: { expected: [
      {
        match: new RegExp(`^${resource} \\((?:Internal Server Error|INTERNAL SERVER ERROR)\\)$`),
        reason: 'Chromium reports the deliberate Profile HTTP 500 without its request URL',
      },
      {
        match: /^\[req_\d+_[a-z0-9]+\] API Error(?: \(final\))?: \{url: \/api\/user_profile\/lifts, method: POST, (?:status: 500, )?error: Object\}$/,
        reason: 'fetch-wrapper reports the expected 500 from POST /api/user_profile/lifts',
      },
    ] } });

    guardedTest('shows the form-level error and Retry, and the other row of the pair is unchanged after the retry', async ({ page }) => {
      const pair = HAND_PAIRS[0];
      const total = savedLift(pair.total, 60, 6);
      await post(page.request, LIFTS, [total]);
      await page.goto(ROUTES.USER_PROFILE);
      await waitForPageReady(page);

      let failing = true;
      await page.route(`**${LIFTS}`, route => failing
        ? route.fulfill({ status: 500, json: {
          ok: false, status: 'error', message: 'Failed to save reference lifts',
          error: { code: 'INTERNAL_ERROR', message: 'Failed to save reference lifts' },
        } })
        : route.continue());
      await liftField(page, pair.hand, 'weight').fill('24');
      await liftField(page, pair.hand, 'reps').fill('8');
      const status = liftStatus(page);
      await expect(status).toHaveAttribute('data-autosave-status', 'error');
      const retry = liftForm(page).getByRole('button', { name: 'Retry', exact: true });
      await expect(retry).toBeVisible();
      await expect(status).toContainText('Save failed — Failed to save reference lifts');
      await expect(page.locator(SELECTORS.TOAST)).toContainText('Failed to save reference lifts');
      await expect(page.locator(`.reference-lift-row[data-lift-key="${pair.hand}"] [data-lift-save-note]`)).toBeHidden();
      await expect(page.locator(`.reference-lift-row[data-lift-key="${pair.total}"] [data-lift-save-note]`)).toBeHidden();
      expect(await readSavedLift(page, pair.hand)).toEqual(savedLift(pair.hand, null, null));

      failing = false;
      const saved = reply(page, LIFTS, 'POST');
      await retry.click();
      await readSuccess(await saved);
      await expect(status).toHaveAttribute('data-autosave-status', 'saved');
      await expect(retry).toBeHidden();
      await expectSaved(page, savedLift(pair.hand, 24, 8));
      expect(await readSavedLift(page, pair.total)).toEqual(total);
      await expectLift(page, total);
    });
  });
});

guardedTest.describe('Profile left open across Erase All Data (#1029)', () => {
  guardedTest.use({ consoleAllowlist: { expected: [REAL_REFUSAL] } });
  const PROFILE = '/api/user_profile';
  const demographics = ['gender', 'age', 'height', 'weight'];
  const pill = (page: Page) => page.locator('#profile-demographics-form [data-autosave-status]');

  async function expectStored(tab: Page, expected: [string, number, number, number]) {
    await openSettled(tab, ROUTES.USER_PROFILE);
    const values = await Promise.all(demographics.map(id => tab.locator('#profile-' + id).inputValue()));
    expect([values[0], ...values.slice(1).map(Number)]).toEqual(expected);
  }

  for (const sent of ['after', 'before'] as const) {
    guardedTest(`an age edit sent ${sent} the erase cannot bring the old profile back`, async ({ page }) => {
      await saveProfile(page.request, { gender: 'M', age: 34, height_cm: 180, weight_kg: 80 });
      await missEraseNotice(page);
      await openSettled(page, ROUTES.USER_PROFILE);
      const writes = pinnedWrites(page);
      const waiting = signal();
      const deliver = signal();
      if (sent === 'before') {
        // Hold the save in front of the server. It arrives only after the new profile is saved.
        await page.route('**' + PROFILE, async route => {
          waiting.release();
          await deliver.reached;
          await route.continue();
        }, { times: 1 });
        await page.locator('#profile-age').fill('35');
        await waiting.reached;
      }
      try {
        const tab = await eraseInAnotherTab(page);
        await openSettled(tab, ROUTES.USER_PROFILE);
        await tab.locator('#profile-gender').selectOption('F');
        for (const [id, value] of [['age', '40'], ['height', '165'], ['weight', '60']]) {
          await tab.locator('#profile-' + id).fill(value);
        }
        await expect(pill(tab)).toHaveAttribute('data-autosave-status', 'saved');
        await expectStored(tab, ['F', 40, 165, 60]);

        await expectRefused(page, 'POST ' + PROFILE, async () => {
          if (sent === 'before') deliver.release();
          else await page.locator('#profile-age').fill('35');
        });
        await checkWarning(page);
        await expect(pill(page)).toHaveAttribute('data-autosave-status', 'error');
        await expect(pill(page)).toContainText(STALE);
        await expect(pill(page).locator('[data-autosave-retry]')).toBeDisabled();
        await page.locator('#profile-demographics-form').evaluate((form: HTMLFormElement) => form.requestSubmit());
        await expectStored(tab, ['F', 40, 165, 60]);

        const fresh = await page.context().newPage();
        await expectStored(fresh, ['F', 40, 165, 60]);
        await fresh.locator('#profile-age').fill('41');
        await expect(pill(fresh)).toHaveAttribute('data-autosave-status', 'saved');
        await expectStored(tab, ['F', 41, 165, 60]);
        expect(writes, 'the refused save is never sent again').toEqual(['POST ' + PROFILE]);
      } finally {
        deliver.release();
      }
    });
  }

  const PREFERENCES = PROFILE + '/preferences';
  const pair = { source_exercise: BENCH, target_exercise: 'Incline Dumbbell Bench Press' };
  const preference = (page: Page, value: string) =>
    page.locator(`#profile-preferences-form label:has(input[name="accessory"][value="${value}"])`);

  /** Every part of Profile that the actions below can change. The saved lift differs from the learned one. */
  async function seedProfile(request: APIRequestContext, weight: number) {
    await seedLearnedBench(request);
    await post(request, LIFTS, [savedLift(BENCH_KEY, weight, 5)]);
    await post(request, PREFERENCES, { complex: 'heavy', accessory: 'light', isolated: 'light' });
    await post(request, CALIBRATION + '/ignore_transfer', pair);
  }

  /** What the server holds now, read without the tab under test. */
  async function storedProfile(fresh: Page) {
    const html = await (await fresh.request.get(ROUTES.USER_PROFILE)).text();
    const { learned, ignored_transfers } = await dashboard(fresh.request);
    return {
      lift: await readSavedLift(fresh, BENCH_KEY),
      accessory: await fresh.evaluate(source => new DOMParser().parseFromString(source, 'text/html')
        .querySelector('[name="accessory"][checked]')?.getAttribute('value'), html),
      learned: learned.map(row => row.exercise_name),
      ignored: ignored_transfers.map(row => row.target_exercise_name),
    };
  }

  const actions: {
    name: string; write: string; act: (page: Page) => Promise<unknown>;
    /** The only part of the stored Profile that the accepted action changes. */
    changes: Partial<Awaited<ReturnType<typeof storedProfile>>>;
  }[] = [{
    name: 'reference lift save', write: 'POST ' + LIFTS, changes: { lift: savedLift(BENCH_KEY, 65, 5) },
    act: page => liftField(page, BENCH_KEY, 'weight').fill('65'),
  }, {
    name: 'rep-range preference save', write: 'POST ' + PREFERENCES, changes: { accessory: 'moderate' },
    act: page => preference(page, 'moderate').click(),
  }, {
    name: 'learned lift promotion', write: 'POST ' + PROMOTE, changes: { lift: savedLift(BENCH_KEY, 112.5, 8) },
    act: page => confirmFrom(page, promote(page), true),
  }, {
    name: 'ignored transfer removal', write: `POST ${CALIBRATION}/unignore_transfer`, changes: { ignored: [] },
    act: page => profileReview(page).locator(`[data-unignore-target="${pair.target_exercise}"]`).click(),
  }, {
    name: 'ignored transfer clearing', write: `POST ${CALIBRATION}/clear_ignored_transfers`, changes: { ignored: [] },
    act: page => confirmFrom(page, profileReview(page).locator('[data-clear-ignored-transfers]'), true),
  }, {
    name: 'learned calibration reset', write: 'POST ' + RESET, changes: { learned: [] },
    act: page => confirmFrom(page, profileReview(page).locator('[data-reset-all-calibration]'), true),
  }];

  for (const { name, write, act, changes } of actions) {
    guardedTest(`an old ${name} is refused once, keeps the new Profile and works after a refresh`, async ({ page }) => {
      await startEmpty(page.request);
      await seedProfile(page.request, 60);
      await missEraseNotice(page);
      await openSettled(page, ROUTES.USER_PROFILE);
      await expect(promote(page)).toBeVisible();
      const fresh = await eraseInAnotherTab(page);
      try {
        await seedProfile(page.request, 90);
        const saved = await storedProfile(fresh);
        expect(saved).toEqual({
          lift: savedLift(BENCH_KEY, 90, 5), accessory: 'light', learned: [BENCH], ignored: [pair.target_exercise],
        });
        const writes = pinnedWrites(page);

        await expectRefused(page, write, () => act(page));
        await checkWarning(page);
        expect(await storedProfile(fresh)).toEqual(saved);
        await refreshFromWarning(page);
        await expect(promote(page)).toBeVisible();
        expect(await storedProfile(fresh), 'the refresh does not replay the action').toEqual(saved);
        expect(writes).toEqual([write]);

        const accepted = writeReply(page, write);
        await act(page);
        expect((await accepted).ok()).toBe(true);
        expect(await storedProfile(fresh)).toEqual({ ...saved, ...changes });
        expect(writes).toEqual([write, write]);
      } finally {
        await startEmpty(page.request);
      }
    });
  }
});

test.describe('Motion acceptance · Profile disclosure and body-map focus', () => {
  for (const reducedMotion of ['no-preference', 'reduce'] as const) {
    test('reference lifts disclosure and offscreen Chest target · ' + reducedMotion, async ({ page }, info) => {
      await page.setViewportSize({ width: 390, height: 800 });
      await page.emulateMedia({ reducedMotion });
      await page.goto(ROUTES.USER_PROFILE);
      const panel = '#profile-lifts-content-anterior';
      const indicator = '[aria-controls="profile-lifts-content-anterior"] .toggle-icon';
      const trigger = page.locator('[aria-controls="profile-lifts-content-anterior"]');
      await expectImmediateDisclosure(page, trigger, panel, indicator, info, 'profile-disclosure-first');
      await expectImmediateDisclosure(page, trigger, panel, indicator, info, 'profile-disclosure-second');
      if (await page.locator(panel).isVisible()) await trigger.click();
      const polygon = mapPane(page, 'front').locator('[data-canonical-muscles="chest"]').first();
      await polygon.evaluate(node => node.scrollIntoView({ behavior: 'instant', block: 'center' }));
      const fieldSelector = '#lift-barbell_bench_press-weight';
      await expect(page.locator(fieldSelector)).toBeHidden();
      await armScroll(page, fieldSelector, false, false);
      await polygon.press('Enter');
      const field = page.locator(fieldSelector);
      await expect(field).toBeFocused();
      await expect(field).toBeInViewport({ ratio: 1 });
      const jump = await readScroll(page, info, 'profile-chest');
      expect(jump.before.targetTop, 'the newly revealed lift starts below the viewport').toBeGreaterThan(800);
      if (reducedMotion === 'reduce') expectInstantVertical(jump, 'Profile reduced body-map jump');
      else expect(jump.frames.some(frame => frame.top > jump.before.top + 1),
        'ordinary body-map action moves the document').toBe(true);
      expect(await field.evaluate(node =>
        node.getBoundingClientRect().top >= document.querySelector('#navbar')!.getBoundingClientRect().bottom)).toBe(true);
    });
  }
});
