/**
 * E2E Test: Plan Volume Progress drawer
 *
 * Covers the §12.3 verification matrix from
 * docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION_EXECUTION.md:
 *  - Active plan drives the drawer on /workout_plan.
 *  - Add / replace / clear / starter-plan changes refresh the panel.
 *  - Advanced mode swaps the row taxonomy.
 *  - Deactivate / delete-active degrades to an empty state.
 *  - Drawer open state persists across reloads.
 */
import type { Page, Response, TestFixture } from '@playwright/test';
import { test as base, expect, ROUTES, SELECTORS, waitForPageReady, resetWorkoutPlan } from './fixtures';

import { test as strict } from './strict-fixtures';
import { armMotionTrace, nextMotionFrames, transitionTime } from './motion-interactions';

const VOLUME_PROGRESS_ENDPOINT = '/api/volume_progress';
const SAVE_VOLUME_ENDPOINT = '/api/save_volume_plan';
const DRAWER_VIEWPORTS = [
    { name: 'desktop', width: 1440, height: 900 },
    { name: 'tablet', width: 768, height: 900 },
    { name: 'mobile', width: 375, height: 812 },
];
const DRAWER_THEMES = ['light', 'dark'] as const;

async function clearActivePlans(page: Page) {
    const response = await page.request.get('/api/volume_history');
    const payload = await response.json();
    const data = payload?.data ?? {};
    for (const planId of Object.keys(data)) {
        await page.request.delete(`/api/volume_plan/${planId}`).catch(() => null);
    }
}

type VolumePlans = {
    volumePlans: {
        saveAndActivate: (body: Record<string, unknown>) => Promise<number>;
        trackSave: (response: Response) => Promise<number>;
    };
};

const volumePlans: TestFixture<VolumePlans['volumePlans'], { page: Page }> =
    async ({ page }, use) => {
        const ids = new Set<number>();
        const trackSave = async (response: { ok(): boolean; json(): Promise<unknown> }) => {
            expect(response.ok(), `expected ${SAVE_VOLUME_ENDPOINT} to succeed`).toBeTruthy();
            const payload = await response.json() as { data?: { plan_id?: number }; plan_id?: number };
            const id = payload?.data?.plan_id ?? payload?.plan_id;
            if (typeof id !== 'number' || !Number.isSafeInteger(id) || id < 1) {
                throw new Error(`${SAVE_VOLUME_ENDPOINT} did not return a saved plan ID`);
            }
            ids.add(id);
            return id;
        };
        try {
            await use({
                trackSave,
                saveAndActivate: async body => trackSave(await page.request.post(SAVE_VOLUME_ENDPOINT, {
                    data: { activate: true, ...body },
                })),
            });
        } finally {
            for (const id of ids) {
                const response = await page.request.delete(`/api/volume_plan/${id}`);
                expect([200, 404], `cleanup of temporary volume plan #${id}`).toContain(response.status());
            }
        }
    };

const test = base.extend<VolumePlans>({ volumePlans });
const motionTest = strict.extend<VolumePlans>({ volumePlans });

async function addExerciseToPlan(page: Page, exercise: string, sets: number, routine = 'GYM - Full Body - Workout A') {
    const response = await page.request.post('/add_exercise', {
        data: {
            routine,
            exercise,
            sets,
            min_rep_range: 6,
            max_rep_range: 10,
            rir: 2,
            rpe: 8,
            weight: 100,
        }
    });
    expect(response.ok(), `expected /add_exercise to succeed for ${exercise}`).toBeTruthy();
}

function progressResponsePromise(page: Page) {
    return page.waitForResponse(
        (response: Response) => response.url().includes(VOLUME_PROGRESS_ENDPOINT) && response.ok(),
        { timeout: 5000 }
    );
}

async function dispatchVolumeChange(page: Page, reason: string) {
    const settled = progressResponsePromise(page);
    await page.evaluate((triggerReason: string) => {
        document.dispatchEvent(new CustomEvent('workout-plan:volume-affecting-change', {
            detail: { reason: triggerReason }
        }));
    }, reason);
    await settled;
}

async function getDrawerRowText(page: Page, muscle: string) {
    const row = page.locator('.vp-row', { has: page.locator('.vp-row__name', { hasText: muscle }) });
    await expect(row).toBeVisible();
    return (await row.locator('.vp-row__sets').innerText()).trim();
}

async function expectDrawerLayoutStable(page: Page, theme: string) {
    const drawer = page.locator('#vpDrawer');
    await expect(drawer).toHaveAttribute('aria-hidden', 'false');
    await expect(drawer.locator('.vp-row').first()).toBeVisible();
    await expect(drawer.locator('.vp-progress').first()).toBeVisible();
    await expect.poll(async () => {
        const box = await drawer.boundingBox();
        const viewport = page.viewportSize();
        if (!box || !viewport) return false;
        return box.x >= -1 && box.x + box.width <= viewport.width + 1;
    }).toBe(true);

    const layout = await page.evaluate(() => {
        const drawerEl = document.getElementById('vpDrawer');
        const rectOf = (element: Element) => {
            const rect = element.getBoundingClientRect();
            return {
                top: rect.top,
                right: rect.right,
                bottom: rect.bottom,
                left: rect.left,
                width: rect.width,
                height: rect.height,
            };
        };

        const header = drawerEl?.querySelector('.vp-drawer__header');
        const body = drawerEl?.querySelector('.vp-drawer__body');
        const firstRow = drawerEl?.querySelector('.vp-row');
        const close = drawerEl?.querySelector('.vp-close');
        const progress = drawerEl?.querySelector('.vp-progress');

        return {
            viewport: { width: window.innerWidth, height: window.innerHeight },
            theme: document.documentElement.getAttribute('data-theme'),
            drawer: drawerEl ? rectOf(drawerEl) : null,
            header: header ? rectOf(header) : null,
            body: body ? rectOf(body) : null,
            firstRow: firstRow ? rectOf(firstRow) : null,
            close: close ? rectOf(close) : null,
            progress: progress ? rectOf(progress) : null,
            drawerBackground: drawerEl ? getComputedStyle(drawerEl).backgroundColor : '',
            bodyOverflowY: body ? getComputedStyle(body).overflowY : '',
        };
    });

    expect(layout.theme).toBe(theme);
    expect(layout.drawer).not.toBeNull();
    expect(layout.header).not.toBeNull();
    expect(layout.body).not.toBeNull();
    expect(layout.firstRow).not.toBeNull();
    expect(layout.close).not.toBeNull();
    expect(layout.progress).not.toBeNull();

    const drawerBox = layout.drawer!;
    const headerBox = layout.header!;
    const bodyBox = layout.body!;
    const firstRowBox = layout.firstRow!;
    const closeBox = layout.close!;
    const progressBox = layout.progress!;

    expect(drawerBox.left).toBeGreaterThanOrEqual(-1);
    expect(drawerBox.top).toBeGreaterThanOrEqual(-1);
    expect(drawerBox.right).toBeLessThanOrEqual(layout.viewport.width + 1);
    expect(drawerBox.bottom).toBeLessThanOrEqual(layout.viewport.height + 1);
    expect(drawerBox.width).toBeLessThanOrEqual(layout.viewport.width + 1);
    expect(drawerBox.height).toBeLessThanOrEqual(layout.viewport.height + 1);

    expect(headerBox.bottom).toBeLessThanOrEqual(bodyBox.top + 1);
    expect(firstRowBox.left).toBeGreaterThanOrEqual(drawerBox.left);
    expect(firstRowBox.right).toBeLessThanOrEqual(drawerBox.right + 1);
    expect(firstRowBox.top).toBeGreaterThanOrEqual(bodyBox.top - 1);
    expect(closeBox.left).toBeGreaterThanOrEqual(drawerBox.left);
    expect(closeBox.right).toBeLessThanOrEqual(drawerBox.right + 1);
    expect(progressBox.width).toBeGreaterThan(0);
    expect(layout.bodyOverflowY).toMatch(/auto|scroll/);

    if (theme === 'dark') {
        expect(layout.drawerBackground).not.toBe('rgb(255, 255, 255)');
    }
}

test.describe('Plan volume progress drawer', () => {
    test.beforeEach(async ({ page, consoleErrors }) => {
        consoleErrors.startCollecting();
        await resetWorkoutPlan(page);
        await clearActivePlans(page);
    });

    test.afterEach(async ({ consoleErrors }) => {
        consoleErrors.assertNoErrors();
    });

    test('happy path basic: drawer reflects planned vs target after add', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 4,
            volumes: {
                Chest: { weekly_sets: 16, status: 'optimal' },
                Triceps: { weekly_sets: 10, status: 'optimal' },
            }
        });

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        const summary = page.locator('#vpActiveSummary');
        await expect(summary).toContainText(/Active plan: #\d+/);

        await page.locator('#vpToggle').click();
        await expect(page.locator('#vpDrawer')).toHaveAttribute('aria-hidden', 'false');

        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toContain('/ 16');

        await addExerciseToPlan(page, 'Bench Press', 3);
        await dispatchVolumeChange(page, 'e2e-add');

        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('3 / 16');
        await expect.poll(async () => getDrawerRowText(page, 'Triceps')).toBe('1.5 / 10');

        const clearResponse = await page.request.post('/clear_workout_plan');
        expect(clearResponse.ok(), 'expected /clear_workout_plan to succeed').toBeTruthy();
        await dispatchVolumeChange(page, 'e2e-revert');

        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('0 / 16');
        await expect.poll(async () => getDrawerRowText(page, 'Triceps')).toBe('0 / 10');
    });

    test('replace exercise still refreshes drawer when sets are unchanged', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 4,
            volumes: {
                Chest: { weekly_sets: 16, status: 'optimal' },
                Quadriceps: { weekly_sets: 16, status: 'optimal' },
            }
        });

        await addExerciseToPlan(page, 'Bench Press', 3);

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        await expect(page.locator('#vpDrawer')).toHaveAttribute('aria-hidden', 'false');

        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('3 / 16');
        await expect.poll(async () => getDrawerRowText(page, 'Quadriceps')).toBe('0 / 16');

        // Simulate the result of an exercise replacement: same sets, different
        // primary muscle. Codex §13.8: drawer must refresh even though `sets`
        // did not change.
        const clearResponse = await page.request.post('/clear_workout_plan');
        expect(clearResponse.ok()).toBeTruthy();
        await addExerciseToPlan(page, 'Squat', 3);
        await dispatchVolumeChange(page, 'replace-exercise');

        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('0 / 16');
        await expect.poll(async () => getDrawerRowText(page, 'Quadriceps')).toBe('3 / 16');
    });

    test('clear plan refreshes drawer to all zeros', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 4,
            volumes: {
                Chest: { weekly_sets: 16, status: 'optimal' },
                Quadriceps: { weekly_sets: 16, status: 'optimal' },
            }
        });

        await addExerciseToPlan(page, 'Bench Press', 3);
        await addExerciseToPlan(page, 'Squat', 4);

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('3 / 16');
        await expect.poll(async () => getDrawerRowText(page, 'Quadriceps')).toBe('4 / 16');

        const clearResponse = await page.request.post('/clear_workout_plan');
        expect(clearResponse.ok()).toBeTruthy();
        await dispatchVolumeChange(page, 'clear-workout-plan');

        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('0 / 16');
        await expect.poll(async () => getDrawerRowText(page, 'Quadriceps')).toBe('0 / 16');
    });

    test('starter plan generate refreshes drawer with populated rows', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 4,
            volumes: {
                Chest: { weekly_sets: 16, status: 'optimal' },
                Quadriceps: { weekly_sets: 16, status: 'optimal' },
                Hamstrings: { weekly_sets: 12, status: 'optimal' },
                'Latissimus-Dorsi': { weekly_sets: 14, status: 'optimal' },
            }
        });

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('0 / 16');

        const generateResponse = await page.request.post('/generate_starter_plan', {
            data: {
                training_days: 2,
                environment: 'gym',
                experience_level: 'intermediate',
                goal: 'hypertrophy',
                volume_scale: 1.0,
                overwrite: true,
                persist: true,
            },
        });

        if (!generateResponse.ok()) {
            test.skip(true, `starter-plan generator unavailable in this environment: status=${generateResponse.status()}`);
            return;
        }

        await dispatchVolumeChange(page, 'starter-plan-generated');

        // Generator output is non-deterministic; assert that at least one
        // tracked muscle row left zero — proving the drawer refetched.
        await expect.poll(async () => {
            const muscles = ['Chest', 'Quadriceps', 'Hamstrings'];
            for (const muscle of muscles) {
                const text = await getDrawerRowText(page, muscle);
                const planned = Number((text.split('/')[0] ?? '0').trim());
                if (planned > 0) return true;
            }
            return false;
        }, { timeout: 5000 }).toBe(true);
    });

    test('deactivate from history collapses drawer to empty state', async ({ page, volumePlans }) => {
        const planId = await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 3,
            volumes: { Chest: { weekly_sets: 12, status: 'optimal' } }
        });

        await page.goto(ROUTES.VOLUME_SPLITTER);
        await waitForPageReady(page);

        const activateBtn = page.locator(`button.activate-plan[data-plan-id="${planId}"]`);
        await expect(activateBtn).toBeVisible();
        await expect(activateBtn).toHaveAttribute('data-active', 'true');
        await Promise.all([
            page.waitForResponse((response) => response.url().includes(`/api/volume_plan/${planId}/deactivate`) && response.ok()),
            activateBtn.click()
        ]);

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        await expect(page.locator('#vpDrawer .vp-state')).toContainText(/No active volume plan/i);
        await expect(page.locator('#vpActiveSummary')).toContainText('No active plan');
    });

    test('drawer open state persists across reload', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 3,
            volumes: { Chest: { weekly_sets: 12, status: 'optimal' } }
        });

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        await expect(page.locator('#vpDrawer')).toHaveAttribute('aria-hidden', 'false');

        await page.reload();
        await waitForPageReady(page);

        await expect(page.locator('#vpDrawer')).toHaveAttribute('aria-hidden', 'false');
    });

    test('deleting the active plan degrades gracefully', async ({ page, volumePlans }) => {
        const planId = await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 3,
            volumes: { Chest: { weekly_sets: 12, status: 'optimal' } }
        });

        const deleteResponse = await page.request.delete(`/api/volume_plan/${planId}`);
        expect(deleteResponse.ok()).toBeTruthy();

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        await expect(page.locator('#vpDrawer .vp-state')).toContainText(/No active volume plan/i);
    });

    test('untargeted muscles render under "Bonus from compounds", not as N / 0', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'basic',
            training_days: 4,
            volumes: {
                Chest: { weekly_sets: 16, status: 'optimal' },
            }
        });

        await addExerciseToPlan(page, 'Bench Press', 4);

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        const drawer = page.locator('#vpDrawer');
        await expect(drawer).toHaveAttribute('aria-hidden', 'false');

        const targetedList = drawer.locator('.vp-list:not(.vp-list--bonus)');
        const bonusSection = drawer.locator('.vp-bonus');
        const bonusList = drawer.locator('.vp-list--bonus');

        await expect(targetedList.locator('.vp-row__name', { hasText: 'Chest' })).toBeVisible();
        await expect.poll(async () =>
            (await targetedList.locator('.vp-row', { has: page.locator('.vp-row__name', { hasText: 'Chest' }) })
                .locator('.vp-row__sets').innerText()).trim()
        ).toBe('4 / 16');

        await expect(bonusSection).toBeVisible();
        await expect(bonusSection.locator('.vp-bonus__heading')).toHaveText('Bonus from compounds');
        await expect(bonusList.locator('.vp-row--bonus').first()).toBeVisible();

        const tricepsBonusRow = bonusList.locator('.vp-row--bonus', {
            has: page.locator('.vp-row__name', { hasText: 'Triceps' })
        });
        await expect(tricepsBonusRow).toBeVisible();
        const tricepsText = (await tricepsBonusRow.locator('.vp-row__sets').innerText()).trim();
        expect(tricepsText).toBe('2 sets');
        expect(tricepsText).not.toMatch(/\/\s*0/);

        await expect(targetedList.locator('.vp-row__name', { hasText: 'Triceps' })).toHaveCount(0);
    });

    test('§10.5: Save & Activate via UI moves keyboard focus to the active-plan summary', async ({ page, volumePlans }) => {
        await page.goto(ROUTES.VOLUME_SPLITTER);
        await waitForPageReady(page);

        await page.locator(SELECTORS.TRAINING_DAYS).selectOption('3');
        await page.locator('#sliders input.volume-slider[data-muscle="Chest"]').evaluate((element) => {
            const input = element as HTMLInputElement;
            input.value = '12';
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
        });
        await page.locator(SELECTORS.CALCULATE_VOLUME_BTN).click();
        await expect(page.locator('.results-section')).not.toHaveClass(/d-none/);

        const summary = page.locator('#volume-active-summary');

        await Promise.all([
            page.waitForResponse((response) =>
                new URL(response.url()).pathname === SAVE_VOLUME_ENDPOINT &&
                response.request().method() === 'POST' &&
                response.ok()
            ).then(volumePlans.trackSave),
            page.waitForResponse((response) =>
                response.url().includes('/api/volume_history') &&
                response.request().method() === 'GET' &&
                response.ok()
            ),
            page.locator('#save-activate-volume').click(),
        ]);

        await expect(summary).toContainText(/Active plan: #\d+/);
        await expect(summary).toBeFocused();
    });

    test('advanced mode keys drawer rows by advanced muscle names', async ({ page, volumePlans }) => {
        await volumePlans.saveAndActivate({
            mode: 'advanced',
            training_days: 4,
            volumes: {
                'upper-pectoralis': { weekly_sets: 8, status: 'optimal' },
                'mid-lower-pectoralis': { weekly_sets: 8, status: 'optimal' }
            }
        });

        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);

        await page.locator('#vpToggle').click();
        const drawer = page.locator('#vpDrawer');
        await expect(drawer.locator('.vp-row__name', { hasText: 'upper-pectoralis' })).toBeVisible();
        await expect(drawer.locator('.vp-row__name', { hasText: 'mid-lower-pectoralis' })).toBeVisible();
    });

    for (const viewport of DRAWER_VIEWPORTS) {
        for (const theme of DRAWER_THEMES) {
            test(`viewport matrix: ${viewport.name} ${theme}`, async ({ page, volumePlans }) => {
                await page.setViewportSize({ width: viewport.width, height: viewport.height });
                await page.addInitScript((desiredTheme) => {
                    localStorage.setItem('darkMode', desiredTheme === 'dark' ? 'true' : 'false');
                }, theme);

                await volumePlans.saveAndActivate({
                    mode: 'basic',
                    training_days: 4,
                    volumes: {
                        Chest: { weekly_sets: 16, status: 'optimal' },
                        Triceps: { weekly_sets: 10, status: 'optimal' },
                        Quadriceps: { weekly_sets: 16, status: 'optimal' },
                    }
                });
                await addExerciseToPlan(page, 'Bench Press', 3);

                await page.goto(ROUTES.WORKOUT_PLAN);
                await waitForPageReady(page);
                await page.locator('#vpToggle').click();

                await expect.poll(async () => getDrawerRowText(page, 'Chest')).toBe('3 / 16');
                await expectDrawerLayoutStable(page, theme);
            });
        }
    }
});

const MOTION_DRAWER_SELECTORS = {
    drawer: '#vpDrawer',
    backdrop: '#vpBackdrop',
    toggle: '#vpToggle',
    summary: '#vpActiveSummary',
    close: '#vpDrawer .vp-close',
    target: '#vpDrawer .vp-row .vp-progress',
    underlay: '#tab-all',
    header: '#navbar',
};

motionTest.describe('Motion acceptance · Plan Volume targets drawer', () => {
    for (const preference of ['no-preference', 'reduce'] as const) {
        motionTest('cold restoration exposes the already-settled drawer and real targets (' + preference + ')',
            async ({ page, volumePlans }, info) => {
                await page.emulateMedia({ reducedMotion: preference });
                await page.setViewportSize({ width: 1440, height: 900 });
                await volumePlans.saveAndActivate({
                    mode: 'basic', training_days: 3, volumes: { Chest: { weekly_sets: 12, status: 'optimal' } },
                });
                await page.goto(ROUTES.WORKOUT_PLAN);
                await waitForPageReady(page);

                const toggle = page.locator(MOTION_DRAWER_SELECTORS.toggle);
                await toggle.click();
                await expect(toggle).toHaveAttribute('aria-expanded', 'true');
                await expect.poll(() => page.evaluate(() => localStorage.getItem('vpDrawer.open'))).toBe('true');

                const read = await armMotionTrace(page, MOTION_DRAWER_SELECTORS, [], true);
                await page.reload();
                await waitForPageReady(page);
                const drawer = page.getByRole('complementary', { name: 'Volume targets' });
                await expect(drawer).toBeVisible();
                await expect(drawer.getByRole('progressbar', { name: 'Chest planned sets' })).toBeVisible();
                await expect(drawer.locator('.vp-row__sets')).toHaveText(/\d+(?:\.\d)? \/ 12/);
                await nextMotionFrames(page);

                const trace = await read();
                await info.attach('drawer cold restoration frames', { body: JSON.stringify(trace), contentType: 'application/json' });
                const open = trace.frames.filter(frame => frame.targets.drawer?.ariaHidden === 'false');
                expect(open.length, 'the cold observer was armed before the drawer became open').toBeGreaterThan(1);
                const first = open[0];
                expect(first.targets.toggle?.expanded).toBe('true');
                expect(first.targets.backdrop?.hidden).toBe(false);
                expect(first.storedDrawerOpen).toBe('true');
                expect(open.map(frame => Math.abs(frame.targets.drawer!.right - frame.width)).every(error => error <= 1),
                    'the drawer sits at the open endpoint from the first open frame').toBe(true);
                const targetFrame = open.find(frame => frame.targets.target && frame.targets.target.width > 0);
                expect(targetFrame?.targets.target?.hit, 'the real target is exposed on its first rendered frame').toBe(true);
                expect(open.filter(frame => frame.modalOpen || frame.inert || frame.overflow === 'hidden' ||
                    frame.focused.includes('drawer')), 'restoration leaves scroll and focus alone').toEqual([]);
            });

        motionTest('Close, Escape and backdrop preserve non-modal controls and allow reopening (' + preference + ')',
            async ({ page, volumePlans }, info) => {
                await page.emulateMedia({ reducedMotion: preference });
                await page.setViewportSize({ width: 1440, height: 900 });
                await volumePlans.saveAndActivate({
                    mode: 'basic', training_days: 3, volumes: { Chest: { weekly_sets: 12, status: 'optimal' } },
                });
                await page.goto(ROUTES.WORKOUT_PLAN);
                await waitForPageReady(page);

                const toggle = page.locator(MOTION_DRAWER_SELECTORS.toggle);
                const summary = page.locator(MOTION_DRAWER_SELECTORS.summary);
                const drawer = page.locator(MOTION_DRAWER_SELECTORS.drawer);
                const close = page.locator(MOTION_DRAWER_SELECTORS.close);
                const stopped = async (open: boolean) => {
                    await expect(drawer).toHaveAttribute('aria-hidden', String(!open));
                    await expect(toggle).toHaveAttribute('aria-expanded', String(open));
                    await expect.poll(() => page.evaluate(() => localStorage.getItem('vpDrawer.open'))).toBe(String(open));
                    await expect.poll(() => drawer.evaluate((node, expectedOpen) => {
                        const rect = node.getBoundingClientRect();
                        return Math.abs((expectedOpen ? rect.right : rect.left) - innerWidth);
                    }, open)).toBeLessThanOrEqual(1);
                };

                await toggle.click();
                await stopped(true);
                await expect(drawer.getByRole('progressbar', { name: 'Chest planned sets' })).toBeVisible();
                await expect(toggle).toBeFocused();
                const read = await armMotionTrace(page, MOTION_DRAWER_SELECTORS);
                await nextMotionFrames(page);
                await close.click();
                await page.keyboard.press('Tab');
                await stopped(false);
                await nextMotionFrames(page);

                const trace = await read();
                await info.attach('drawer exit and keyboard frames', { body: JSON.stringify(trace), contentType: 'application/json' });
                const click = trace.events.find(event => event.name === 'click' && event.matches.includes('close'));
                const tab = trace.events.find(event => event.name === 'keydown' && event.key === 'Tab');
                expect(click).toMatchObject({ trusted: true });
                expect(tab).toMatchObject({ trusted: true });
                const frames = trace.frames.filter(frame => frame.at >= click!.at && frame.targets.drawer?.ariaHidden === 'true');
                expect(frames.length).toBeGreaterThan(0);
                expect(frames[0].targets.backdrop?.hidden, 'the backdrop is immediately hidden on Close').toBe(true);
                expect(frames[0].targets.toggle?.expanded).toBe('false');
                expect(frames[0].storedDrawerOpen).toBe('false');
                const moving = frames.filter(frame => {
                    const panel = frame.targets.drawer!;
                    return panel.right > frame.width + 1 && panel.left < frame.width - 1 &&
                        panel.display !== 'none' && panel.visibility === 'visible' && panel.opacity > 0;
                });
                if (preference === 'no-preference') {
                    expect(moving.length, 'ordinary exit retains visible interior frames').toBeGreaterThan(0);
                    expect(transitionTime(moving[0].targets.drawer!, 'transform')).toBe(240);
                } else {
                    expect(moving, 'reduced exit presents the closed endpoint immediately').toEqual([]);
                    expect(Math.abs(frames[0].targets.drawer!.left - frames[0].width)).toBeLessThanOrEqual(1);
                }
                expect(frames.every(frame => !frame.modalOpen && !frame.inert && frame.overflow !== 'hidden')).toBe(true);
                const eligible = frames.filter(frame => frame.targets.underlay &&
                    frame.targets.underlay.top > (frame.targets.header?.bottom ?? 0) && frame.targets.underlay.bottom < frame.height &&
                    frame.targets.underlay.right < frame.targets.drawer!.left);
                expect(eligible.length, 'a real underlay tab is in the viewport outside the exiting drawer').toBeGreaterThan(0);
                expect(eligible.every(frame => frame.targets.underlay!.hit),
                    'the real underlay tab receives pointer hits wherever the panel does not cover it').toBe(true);
                const afterTab = frames.find(frame => frame.at >= tab!.at);
                expect(afterTab?.focused.includes('drawer'), 'Tab leaves the closing drawer without a trap').toBe(false);
                expect(frames.at(-1)?.targets.summary?.hit, 'the active summary is actionable at the closed endpoint').toBe(true);

                await expect(summary).toHaveClass(/\bis-active\b/);
                await summary.click();
                await stopped(true);
                await expect(summary).toBeFocused();
                await page.keyboard.press('Escape');
                await stopped(false);
                await expect(summary).toBeFocused();
                await toggle.click();
                await stopped(true);
                const point = await page.locator(MOTION_DRAWER_SELECTORS.backdrop).evaluate(node => {
                    for (const x of [8, innerWidth / 4, innerWidth / 2]) {
                        for (const y of [innerHeight / 2, innerHeight - 8]) {
                            if (document.elementFromPoint(x, y) === node) return { x, y };
                        }
                    }
                    return null;
                });
                expect(point, 'a real backdrop point can dismiss the drawer').not.toBeNull();
                await page.mouse.click(point!.x, point!.y);
                await stopped(false);
                await toggle.click();
                await stopped(true);
                await expect(drawer.getByRole('progressbar', { name: 'Chest planned sets' })).toBeVisible();
            });
    }
});
