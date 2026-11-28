import type { APIRequestContext, Locator, Page } from '@playwright/test';
import { expect } from './strict-fixtures';

export const CALCULATE_VOLUME = '/api/calculate_volume';
export const DISTRIBUTION_FIELDS = ['Muscle Group', 'Weekly Sets', 'Sets per Session', 'Status'];
export const HISTORY_FIELDS = ['Date', 'Active', 'Training Days', 'Total Volume', 'Actions'];
export const VOLUME_INPUT = '#sliders input[type="range"]';
export const distributionRows = (page: Page) => page.locator('#results-body > tr');
export const distribution = (page: Page) => page.locator('.results-section [role="region"]');
export const historyTable = (page: Page) => page.locator('table:has(#history-body)');
export const historyDelete = (page: Page, id: number) => page.locator(`#history-body .delete-plan[data-plan-id="${id}"]`);
export const volumeModal = (page: Page) => page.locator('#deleteVolumePlanModal');

export const VOLUMES = {
  basic: { Chest: 18, 'Latissimus-Dorsi': 12, Biceps: 6, Quadriceps: 24, Hamstrings: 33 },
  advanced: { 'upper-pectoralis': 18, lats: 12, 'short-head-biceps': 6, 'inner-quadriceps': 24, 'medial-hamstrings': 33 },
};
export type VolumeMode = keyof typeof VOLUMES;

export async function calculateVolume(page: Page, volumes?: Record<string, number>) {
  const calculation = page.waitForResponse(response => new URL(response.url()).pathname === CALCULATE_VOLUME &&
    response.request().method() === 'POST' && (!volumes || Object.entries(volumes).every(([muscle, value]) =>
      response.request().postDataJSON().volumes[muscle] === value)));
  await page.locator('#calculate-volume').click();
  const response = await calculation;
  expect(response.status()).toBe(200);
  const payload = await response.json();
  expect(payload.ok).toBe(true);
  return payload.data;
}

export async function renderVolume(page: Page, mode: VolumeMode = 'basic') {
  if (!await page.locator(`#mode-${mode}`).isChecked()) await page.locator(`label[for="mode-${mode}"]`).click();
  const sliders = page.locator(VOLUME_INPUT);
  const count = mode === 'basic' ? 18 : 32;
  await expect(sliders).toHaveCount(count);
  await sliders.evaluateAll((nodes, volumes) => {
    for (const node of nodes as HTMLInputElement[]) {
      const value = volumes[node.dataset.muscle!];
      if (value === undefined) continue;
      node.value = String(value);
      node.dispatchEvent(new Event('input', { bubbles: true }));
    }
  }, VOLUMES[mode] as Record<string, number>);
  const data = await calculateVolume(page, VOLUMES[mode]);
  const hamstrings = mode === 'basic' ? 'Hamstrings' : 'medial-hamstrings';
  expect(data.results[hamstrings]).toEqual({ weekly_sets: 33, sets_per_session: 11, status: 'excessive' });
  await expect(distributionRows(page)).toHaveCount(count);
  const excessive = distributionRows(page).filter({ hasText: hamstrings }).filter({ hasText: 'Excessive' }).first();
  await expect(excessive).toContainText('11');
  return data;
}

export async function saveVolumeFixture(request: APIRequestContext, volumes: Record<string, number>, active = false, days = 3) {
  const response = await request.post('/api/save_volume_plan', {
    data: { training_days: days, mode: 'basic', volumes, activate: active },
  });
  expect(response.status()).toBe(200);
  const { data, ok } = await response.json();
  expect(ok).toBe(true);
  expect(data).toEqual({ plan_id: expect.any(Number), activated: active });
  return data.plan_id as number;
}

export async function deleteVolumeFixtures(request: APIRequestContext, ids: number[]) {
  for (const id of ids) expect((await request.delete(`/api/volume_plan/${id}`)).status()).toBe(200);
}

export async function observeVolumeModal(page: Page, action: Locator, event: 'shown' | 'hidden') {
  const modal = volumeModal(page);
  await modal.evaluate((node, event) => {
    node.removeAttribute('data-test-modal-event');
    node.addEventListener(`${event}.bs.modal`, () => node.setAttribute('data-test-modal-event', event), { once: true });
  }, event);
  await action.click();
  await expect(modal).toHaveAttribute('data-test-modal-event', event);
  return modal;
}

export async function readVolumePort(port: Locator) {
  return port.evaluate((element: HTMLElement) => {
    const last = element.querySelector('tbody tr:last-child');
    const rect = element.getBoundingClientRect();
    const box = last?.getBoundingClientRect();
    const visibleTop = rect.top + element.clientTop;
    const visibleBottom = visibleTop + element.clientHeight * element.currentCSSZoom;
    return {
      offset: element.scrollTop,
      maximum: element.scrollHeight - element.clientHeight,
      horizontalOverflow: element.scrollWidth - element.clientWidth,
      overflow: getComputedStyle(element).overflowY,
      maximumHeight: getComputedStyle(element).maxHeight,
      tabIndex: element.tabIndex,
      focused: element === document.activeElement,
      lastInside: !!box && box.height > 0 && box.top >= visibleTop - 1 && box.bottom <= visibleBottom + 1,
    };
  });
}

/** The last native control before Distribution in the current document order. */
export async function focusBeforeDistribution(page: Page) {
  const preceding = await distribution(page).evaluateHandle(region => {
    return Array.from(document.querySelectorAll<HTMLElement>(
      '#main-content :is(button, select, input, a[href], summary, [tabindex])',
    )).filter(node => node.tabIndex >= 0 && !node.matches(':disabled') && node.getClientRects().length &&
      node.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
      Boolean(node.compareDocumentPosition(region) & Node.DOCUMENT_POSITION_FOLLOWING) && !node.contains(region)).at(-1);
  });
  const control = preceding.asElement();
  expect(control, 'a visible preceding control').not.toBeNull();
  await control!.focus();
  expect(await control!.evaluate(element => document.activeElement === element)).toBe(true);
  await page.keyboard.press('Tab');
  await preceding.dispose();
}

export async function expectDistributionKeyboardScroll(page: Page) {
  const port = distribution(page);
  await port.evaluate(element => element.scrollTo({ top: 0, behavior: 'instant' }));
  const initial = await readVolumePort(port);
  expect(initial.maximum, 'real calculated rows overflow the vertical port').toBeGreaterThan(0);
  expect(initial.overflow).toMatch(/^(auto|scroll)$/);
  expect(initial.lastInside, 'the final calculated row starts beyond the scrollport').toBe(false);
  expect.soft(initial.horizontalOverflow).toBeLessThanOrEqual(1);
  await focusBeforeDistribution(page);
  const focused = await readVolumePort(port);
  expect.soft(focused.tabIndex, 'the overflowing region participates in Tab order').toBe(0);
  expect.soft(focused.focused, 'Tab enters Distribution from a real preceding control').toBe(true);
  if (focused.focused) {
    await page.keyboard.press('PageDown');
    await expect.poll(async () => (await readVolumePort(port)).offset).toBeGreaterThan(initial.offset);
    await page.keyboard.press('End');
    await expect.poll(async () => (await readVolumePort(port)).lastInside).toBe(true);
    expect((await readVolumePort(port)).offset).toBeGreaterThan(initial.offset);
  }
}

/** Edges derive from real DOM boxes. Hit testing rejects an oversized wrapper around a smaller input. */
export async function rangeHitTarget(slider: Locator, minimum: number) {
  await slider.scrollIntoViewIfNeeded();
  return slider.evaluate((node, minimum) => {
    const { left, right, top, bottom, width, height } = node.getBoundingClientRect();
    const scaledMinimum = minimum * node.currentCSSZoom;
    const x = (left + right) / 2;
    return {
      width, height, scaledMinimum,
      hits: [top + 1, bottom - 1].map(y => node === document.elementFromPoint(x, y)),
      fits: left >= 0 && right <= document.documentElement.clientWidth + 1 && top >= 0 && bottom <= innerHeight + 1,
    };
  }, minimum);
}

export function expectRangeTarget(reading: Awaited<ReturnType<typeof rangeHitTarget>>) {
  expect.soft(reading.height, 'rendered input height').toBeGreaterThanOrEqual(reading.scaledMinimum - 0.02);
  expect.soft(reading.width, 'rendered input width').toBeGreaterThanOrEqual(reading.scaledMinimum - 0.02);
  expect.soft(reading.hits, 'native range receives pointer hits just inside both vertical edges').toEqual([true, true]);
  expect.soft(reading.fits, 'the control fits the actual viewport at this scale').toBe(true);
}
