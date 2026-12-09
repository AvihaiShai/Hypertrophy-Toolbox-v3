/**
 * E2E Test: Plan Volume Progress drawer
 *
 * Covers the §12.3 verification matrix from
 * https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/plan-volume-integration/PLAN_VOLUME_INTEGRATION_EXECUTION.md:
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

    test('Tab skips closed Volume targets and closing from inside returns to either opener', async ({ page }) => {
        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);
        const drawer = page.locator('#vpDrawer');
        const close = drawer.locator('.vp-close');
        const link = drawer.locator('a[href="/volume_splitter"]');
        const add = page.getByTestId('add-exercise-btn');
        const summary = page.locator('#vpActiveSummary');
        const toggle = page.locator('#vpToggle');
        await expect(link).toBeAttached();

        // The portaled drawer ends the document. Give native Tab a destination on its far side.
        await drawer.evaluate(node => {
            const end = document.createElement('button');
            end.textContent = 'After Volume targets';
            node.after(end);
        });
        const end = page.getByRole('button', { name: 'After Volume targets' });
        await add.press('Tab');
        await expect(end).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(add).toBeFocused();

        await summary.press('Enter');
        await expect(summary).toHaveAttribute('aria-expanded', 'true');
        await add.press('Tab');
        await expect(close).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(link).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(end).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(link).toBeFocused();
        await page.keyboard.press('Escape');
        await expect(summary).toBeFocused();
        await expect(summary).toHaveAttribute('aria-expanded', 'false');

        await toggle.press('Enter');
        await add.press('Tab');
        await expect(close).toBeFocused();
        await page.keyboard.press('Enter');
        await expect(toggle).toBeFocused();
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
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
    target: '#vpDrawer progress[aria-label="Chest planned sets"]',
    underlay: '#tab-all',
    header: '#navbar',
};

type ColdDrawerFrame = {
    at: number;
    width: number;
    height: number;
    stored: string | null;
    drawer: { position: string; left: number; right: number; top: number; bottom: number;
        ariaHidden: string | null; visible: boolean };
    expanded: string | null;
    backdropHidden: boolean;
    backdropHit: boolean;
    closeHit: boolean;
    activeSummary: string | null;
    target: { visible: boolean; hit: boolean } | null;
    focusInside: boolean;
    locked: boolean;
};

async function armColdDrawerReload(page: Page) {
    const mutation = process.env.PW_COLD_DRAWER_ONE_FRAME === '1';
    await page.addInitScript(hideOneFrame => {
        const frames: ColdDrawerFrame[] = [];
        const mark = {
            at: performance.now(),
            timeOrigin: performance.timeOrigin,
            readyState: document.readyState,
            drawerAlreadyPresent: Boolean(document.getElementById('vpDrawer')),
            stored: localStorage.getItem('vpDrawer.open'),
        };
        const styles = ['/static/css/bootstrap.custom.min.css', '/static/css/components.css',
            '/static/css/motion.css', '/static/css/pages-workout-plan.css'];
        let preStyleFrames = 0;
        let perturbedAt: number | null = null;
        let raf = requestAnimationFrame(sample);
        const scope = window as Window & { readColdDrawer?: (url: string) => unknown };
        scope.readColdDrawer = (url) => {
            cancelAnimationFrame(raf);
            const responseEnds = (performance.getEntriesByName(url, 'resource') as PerformanceResourceTiming[])
                .map(resource => resource.responseEnd);
            const navigation = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming;
            return { mark, responseEnds, navigation: navigation?.type, preStyleFrames, perturbedAt, frames };
        };

        function sample() {
            const drawer = document.getElementById('vpDrawer');
            const toggle = document.getElementById('vpToggle');
            const backdrop = document.getElementById('vpBackdrop');
            const summary = document.getElementById('vpActiveSummary');
            const close = drawer?.querySelector('.vp-close');
            const loaded = new Set(Array.from(document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'))
                .filter(link => link.sheet).map(link => new URL(link.href).pathname));
            // Eligibility depends on the document and loaded style inputs. A
            // closed, hidden or zero-sized drawer still has an eligible frame.
            if (drawer && toggle && backdrop && close && styles.every(style => loaded.has(style))) {
                const at = performance.now();
                if (hideOneFrame && perturbedAt === null) {
                    const original = drawer.style.visibility;
                    perturbedAt = at;
                    drawer.style.visibility = 'hidden';
                    requestAnimationFrame(() => { drawer.style.visibility = original; });
                }
                const rect = drawer.getBoundingClientRect();
                const style = getComputedStyle(drawer);
                const target = drawer.querySelector('progress[aria-label="Chest planned sets"]');
                const hit = (node: Element) => {
                    const box = node.getBoundingClientRect();
                    return box.width > 0 && box.height > 0 &&
                        node.contains(document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2));
                };
                const visible = (node: Element) => node.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
                frames.push({
                    at, width: innerWidth, height: innerHeight, stored: localStorage.getItem('vpDrawer.open'),
                    drawer: { position: style.position, left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom,
                        ariaHidden: drawer.getAttribute('aria-hidden'), visible: visible(drawer) },
                    expanded: toggle.getAttribute('aria-expanded'),
                    backdropHidden: backdrop.hasAttribute('hidden'),
                    backdropHit: document.elementFromPoint(innerWidth / 4, innerHeight / 2) === backdrop,
                    closeHit: hit(close),
                    activeSummary: summary?.classList.contains('is-active') ? summary.textContent?.trim() ?? null : null,
                    target: target ? { visible: visible(target), hit: hit(target) } : null,
                    focusInside: drawer.contains(document.activeElement),
                    locked: document.body.classList.contains('modal-open') || document.body.style.overflow === 'hidden' ||
                        Boolean(document.querySelector('#main-content[inert], #main-content[aria-hidden="true"]')),
                });
            } else {
                preStyleFrames += 1;
            }
            raf = requestAnimationFrame(sample);
        }
    }, mutation);
    return (url: string) => page.evaluate((responseURL) => {
        const scope = window as Window & { readColdDrawer?: (url: string) => unknown };
        if (!scope.readColdDrawer) throw new Error('Cold drawer observer missing in reload document');
        return scope.readColdDrawer(responseURL) as {
            mark: { at: number; timeOrigin: number; readyState: string; drawerAlreadyPresent: boolean; stored: string | null };
            responseEnds: number[]; navigation: string; preStyleFrames: number; perturbedAt: number | null;
            frames: ColdDrawerFrame[];
        };
    }, url);
}

motionTest.describe('Motion acceptance · Plan Volume targets drawer', () => {
    for (const preference of ['no-preference', 'reduce'] as const) {
        motionTest('cold restoration exposes the already-settled drawer and real targets (' + preference + ')',
            async ({ page, volumePlans }, info) => {
                await page.emulateMedia({ reducedMotion: preference });
                await page.setViewportSize({ width: 1440, height: 900 });
                const planId = await volumePlans.saveAndActivate({
                    mode: 'basic', training_days: 3, volumes: { Chest: { weekly_sets: 12, status: 'optimal' } },
                });
                await page.goto(ROUTES.WORKOUT_PLAN);
                await waitForPageReady(page);

                const toggle = page.locator(MOTION_DRAWER_SELECTORS.toggle);
                await toggle.click();
                await expect(toggle).toHaveAttribute('aria-expanded', 'true');
                await expect.poll(() => page.evaluate(() => localStorage.getItem('vpDrawer.open'))).toBe('true');

                const oldTimeOrigin = await page.evaluate(() => performance.timeOrigin);
                const read = await armColdDrawerReload(page);
                const volumeResponse = page.waitForResponse(response => response.request().method() === 'GET' &&
                    new URL(response.url()).pathname === VOLUME_PROGRESS_ENDPOINT && response.ok());
                await page.reload();
                const response = await volumeResponse;
                const { data } = await response.json() as {
                    data: { rows: Array<{ muscle_group: string; planned: number; target: number }> };
                };
                expect(data, 'the reload received targets for this active Volume plan').toMatchObject({
                    active_plan_exists: true,
                    active_plan: { id: planId },
                    rows: expect.arrayContaining([expect.objectContaining({
                        muscle_group: 'Chest', planned: expect.any(Number), target: 12,
                    })]),
                });
                const chestRows = data.rows.filter(row => row.muscle_group === 'Chest');
                expect(chestRows, 'the response contains one Chest target').toHaveLength(1);
                const [{ planned, target }] = chestRows;
                const setsText = (value: number) => Number.isInteger(value) ? String(value) : value.toFixed(1);
                await waitForPageReady(page);
                const drawer = page.getByRole('complementary', { name: 'Volume targets' });
                await expect(drawer).toBeVisible();
                const chestProgress = page.getByRole('progressbar', { name: 'Chest planned sets', exact: true });
                const chestRow = drawer.locator('.vp-row').filter({ has: chestProgress });
                await expect(chestRow).toHaveCount(1);
                await expect(chestRow.getByRole('progressbar')).toBeVisible();
                await expect(chestRow.locator('.vp-row__sets')).toHaveText(setsText(planned) + ' / ' + setsText(target));
                await nextMotionFrames(page);

                const trace = await read(response.url());
                await info.attach('drawer cold restoration frames', {
                    body: JSON.stringify({ ...trace, responseRows: data.rows }), contentType: 'application/json',
                });
                expect(trace.navigation).toBe('reload');
                expect(trace.mark.timeOrigin).not.toBe(oldTimeOrigin);
                expect(trace.mark).toMatchObject({ readyState: 'loading', drawerAlreadyPresent: false, stored: 'true' });
                expect(trace.frames.length, 'observe the first eligible styled frame and subsequent frames').toBeGreaterThan(1);
                expect(trace.frames[0].at).toBeGreaterThan(trace.mark.at);
                const badEndpoint = trace.frames.find(frame => {
                    const rect = frame.drawer;
                    return frame.stored !== 'true' || rect.ariaHidden !== 'false' || frame.expanded !== 'true' ||
                        frame.backdropHidden || !frame.backdropHit || !frame.closeHit || !rect.visible || rect.position !== 'fixed' ||
                        rect.left < 0 || rect.right - rect.left <= 0 || Math.abs(rect.right - frame.width) > 1 ||
                        Math.abs(rect.top) > 1 || Math.abs(rect.bottom - frame.height) > 1;
                });
                expect(badEndpoint, 'drawer, Close and backdrop are fully exposed starting on the first styled frame').toBeUndefined();
                const responseEnd = trace.responseEnds[0];
                expect(responseEnd, 'performance timing for the real Volume GET in the reloaded document').toBeGreaterThan(trace.mark.at);
                const summaryPrefix = 'Active plan: #' + planId + ',';
                const targetIndex = trace.frames.findIndex(frame => frame.target !== null ||
                    frame.activeSummary?.startsWith(summaryPrefix));
                expect(targetIndex, 'observe the rendered response for the actual active plan').toBeGreaterThanOrEqual(0);
                expect(trace.frames[targetIndex].at).toBeGreaterThanOrEqual(responseEnd);
                expect(trace.frames.slice(targetIndex).find(frame => !frame.target?.hit || !frame.target.visible),
                    'the target is usable as soon as its plan summary or target is rendered').toBeUndefined();
                expect(trace.frames.find(frame => frame.locked || frame.focusInside),
                    'restoration leaves scroll and focus alone').toBeUndefined();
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

motionTest.describe('Motion follow-up · persisted drawer before module startup', () => {
    motionTest('one trusted Close dismisses the exposed drawer while the App module is held across reload',
        async ({ page, volumePlans }, info) => {
            await page.setViewportSize({ width: 1440, height: 900 });
            const planId = await volumePlans.saveAndActivate({
                mode: 'basic', training_days: 3, volumes: { Chest: { weekly_sets: 12, status: 'optimal' } },
            });
            await page.goto(ROUTES.WORKOUT_PLAN);
            await waitForPageReady(page);
            const toggle = page.locator('#vpToggle');
            const drawer = page.locator('#vpDrawer');
            const close = drawer.getByRole('button', { name: 'Close volume targets' });
            const target = drawer.getByRole('progressbar', { name: 'Chest planned sets' });

            const state = (open: boolean) => page.evaluate(expectedOpen => {
                const drawer = document.getElementById('vpDrawer');
                const close = drawer?.querySelector('.vp-close');
                const toggle = document.getElementById('vpToggle');
                const backdrop = document.getElementById('vpBackdrop');
                if (!drawer || !close || !toggle || !backdrop) return null;
                const bounds = drawer.getBoundingClientRect();
                const hitBox = close.getBoundingClientRect();
                return {
                    stored: localStorage.getItem('vpDrawer.open'),
                    hidden: drawer.getAttribute('aria-hidden'),
                    expanded: toggle.getAttribute('aria-expanded'),
                    backdropHidden: backdrop.hasAttribute('hidden'),
                    backdropHit: document.elementFromPoint(innerWidth / 4, innerHeight / 2) === backdrop,
                    atEndpoint: bounds.width > 0 && Math.abs((expectedOpen ? bounds.right : bounds.left) - innerWidth) <= 1,
                    closeHit: close.contains(document.elementFromPoint(hitBox.left + hitBox.width / 2, hitBox.top + hitBox.height / 2)),
                };
            }, open);
            const expected = (open: boolean) => ({
                stored: String(open), hidden: String(!open), expanded: String(open),
                backdropHidden: !open, backdropHit: open, atEndpoint: true, closeHit: open,
            });

            await toggle.click();
            await expect(target).toBeVisible();
            await expect.poll(() => state(true)).toEqual(expected(true));

            const origin = new URL(page.url()).origin;
            const appModule = (url: URL) => url.origin === origin && url.pathname === '/static/js/app.js';
            let release!: () => void;
            const barrier = new Promise<void>(resolve => { release = resolve; });
            let heldModule: string | null = null;
            await page.route(appModule, async route => {
                heldModule = route.request().url();
                await barrier;
                await route.continue();
            }, { times: 1 });
            let released = false;
            const progressPhases: string[] = [];
            page.on('request', request => {
                if (request.method() === 'GET' && new URL(request.url()).pathname === VOLUME_PROGRESS_ENDPOINT) {
                    progressPhases.push(released ? 'after release' : 'while held');
                }
            });
            let volumeReady: Promise<Response> | undefined;
            let moduleReady: Promise<Response> | undefined;
            try {
                await page.reload({ waitUntil: 'commit' });
                await expect.poll(() => heldModule, { message: 'the versioned App module request is parked before execution' })
                    .not.toBeNull();
                await expect.poll(() => state(true)).toEqual(expected(true));
                expect(progressPhases, 'deferred Plan startup has issued no targets request').toEqual([]);

                const read = await armMotionTrace(page, MOTION_DRAWER_SELECTORS);
                await nextMotionFrames(page);
                await close.click();
                await expect.soft.poll(() => state(false), {
                    timeout: 1500, message: 'one trusted Close dismisses and persists the closed drawer before App runs',
                }).toEqual(expected(false));
                const trace = await read();
                await info.attach('drawer state before deferred App startup', {
                    body: JSON.stringify({ heldModule, state: await state(false), progressPhases, trace }),
                    contentType: 'application/json',
                });
                expect(trace.events.filter(event => event.name === 'click' && event.matches.includes('close')))
                    .toEqual([expect.objectContaining({ trusted: true })]);
                expect(progressPhases).toEqual([]);
                moduleReady = page.waitForResponse(response => response.url() === heldModule);
                volumeReady = progressResponsePromise(page);
            } finally {
                released = true;
                release();
            }

            expect((await moduleReady!)?.ok(), 'the actual App module request finishes after release').toBe(true);
            expect((await (await volumeReady!).json()).data).toMatchObject({
                active_plan_exists: true,
                active_plan: { id: planId },
                rows: expect.arrayContaining([expect.objectContaining({ muscle_group: 'Chest', target: 12 })]),
            });
            await waitForPageReady(page);
            expect(progressPhases).toContain('after release');
            await expect(drawer.locator('progress[aria-label="Chest planned sets"]')).toBeAttached();
            await expect.poll(() => state(false), {
                timeout: 1500, message: 'completed module startup leaves the early dismissal intact',
            }).toEqual(expected(false));

            await toggle.click();
            await expect.poll(() => state(true)).toEqual(expected(true));
            await expect(target).toBeVisible();
            await close.click();
            await expect.poll(() => state(false)).toEqual(expected(false));
        });
});

/*
 * Routine Review beside Volume targets (#871 criteria 10 and 13). `motionTest` is this file's
 * strict test with the volume-plan fixture, which Plan v2 D8 asks new tests here to take.
 */
const REVIEW_TWO_METHODS = 'Routine review gives full credit for direct work and half credit for indirect work. ' +
    'Volume targets uses a different counting method, so the totals can differ.';

/** Whole text only, so "3 prescribed sets" never matches inside "13 prescribed sets". */
const reviewPhrase = (text: string) =>
    new RegExp('(?<![\\w.])' + text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?!\\w)');

async function openRoutineReview(page: Page) {
    const toggle = page.locator('#routine-review-toggle');
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'true');
    const region = page.locator('#routine-review');
    await expect(region).toBeVisible();
    await expect(region).toHaveAttribute('data-review-state', 'ready');
    return region;
}

motionTest.describe('Routine Review beside Volume targets', () => {
    motionTest.beforeEach(async ({ page }) => {
        await resetWorkoutPlan(page);
        await clearActivePlans(page);
    });

    motionTest('four Weighted Pull Ups sets read 3 / 3 in Volume targets and 2 biceps credits in the review',
        async ({ page, volumePlans }) => {
            await volumePlans.saveAndActivate({
                mode: 'basic', training_days: 3, volumes: { Biceps: { weekly_sets: 3, status: 'optimal' } },
            });
            await addExerciseToPlan(page, 'Weighted Pull Ups', 4);
            await page.goto(ROUTES.WORKOUT_PLAN);
            await waitForPageReady(page);

            const drawer = page.locator('#vpDrawer');
            await page.locator('#vpToggle').click();
            await expect(drawer).toHaveAttribute('aria-hidden', 'false');
            await expect.poll(() => getDrawerRowText(page, 'Biceps')).toBe('3 / 3');
            await drawer.locator('.vp-close').click();
            await expect(drawer).toHaveAttribute('aria-hidden', 'true');

            const region = await openRoutineReview(page);
            await expect(region).toContainText(reviewPhrase('Biceps — 2 credits'));
            await expect(region).toContainText(reviewPhrase('Weighted Pull Ups · 4 sets · indirect · 2 credits'));
            await expect(region).toContainText(REVIEW_TWO_METHODS);
        });

    motionTest('the review works with no active Volume Splitter plan', async ({ page }) => {
        await addExerciseToPlan(page, 'Bench Press', 3);
        await page.goto(ROUTES.WORKOUT_PLAN);
        await waitForPageReady(page);
        await expect(page.locator('#vpActiveSummary')).toContainText('No active plan');

        const region = await openRoutineReview(page);
        await expect(region).toContainText(reviewPhrase('3 prescribed sets'));
        await expect(region).toContainText(reviewPhrase('Chest — 3 credits'));
        await expect(region).toContainText(REVIEW_TWO_METHODS);
        await expect(region).not.toContainText('Review unavailable');
    });
});
