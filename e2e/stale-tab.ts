/**
 * Two tabs across a real Erase All Data (#1029). The old tab misses the notice from the
 * other tab, so its write reaches the server and the server itself has to refuse it.
 */
import { expect, type APIRequestContext, type Page } from '@playwright/test';
import { renewGeneration } from './generation-client';
import { confirmErase, ERASE_CONFIRMATION, eraseReceipt, openErase } from './home-fixture';
import { ROUTES, waitForPageReady } from './strict-fixtures';

export const STALE = 'This page is out of date. Refresh it before making changes.';
/** Flask writes the reason phrase in capitals. A mocked reply says "Conflict". */
export const REAL_REFUSAL = {
  match: 'Failed to load resource: the server responded with a status of 409 (CONFLICT)',
  reason: 'The server refuses the write of the page that was open before the erase.',
};

/** Deliberate fresh setup: an empty database whose IDs start at 1 again. */
export async function startEmpty(request: APIRequestContext) {
  const response = await request.post('/erase-data', { data: ERASE_CONFIRMATION });
  expect(response.ok(), await response.text()).toBe(true);
  await renewGeneration(request);
}

/** Call before the page loads. Without this, the notice pauses the page before it can send anything. */
export function missEraseNotice(page: Page) {
  return page.addInitScript(() => {
    Object.defineProperty(window, 'BroadcastChannel', { value: undefined });
    window.addEventListener('storage', event => event.stopImmediatePropagation());
  });
}

/** Load a page and let its own first check finish, so that only a write can discover the erase. */
export async function openSettled(page: Page, route: string) {
  await page.goto(route);
  await waitForPageReady(page);
}

/** Erase through the Home confirmation in a second tab. Returns that tab and renews `page.request`. */
export async function eraseInAnotherTab(page: Page): Promise<Page> {
  const tab = await page.context().newPage();
  await openSettled(tab, ROUTES.HOME);
  await openErase(tab);
  await Promise.all([tab.waitForEvent('domcontentloaded'), confirmErase(tab).click()]);
  await expect(eraseReceipt(tab)).toBeVisible();
  await renewGeneration(page.request);
  await expect(page.getByRole('alertdialog'), 'the old tab has not noticed the erase').toHaveCount(0);
  return tab;
}

/** Every write the page sends. Only a write carries the page's generation. */
export function pinnedWrites(page: Page) {
  const writes: string[] = [];
  page.on('request', request => {
    if (request.headers()['x-ht-generation']) writes.push(`${request.method()} ${new URL(request.url()).pathname}`);
  });
  return writes;
}

export function writeReply(page: Page, write: string) {
  return page.waitForResponse(response =>
    `${response.request().method()} ${new URL(response.url()).pathname}` === write);
}

export async function expectRefused(page: Page, write: string, act: () => Promise<unknown>) {
  const received = writeReply(page, write);
  await act();
  const response = await received;
  expect(response.status(), `${write} from the old page`).toBe(409);
  expect(await response.json()).toMatchObject({
    ok: false, status: 'error', message: STALE, error: { code: 'STALE_GENERATION', message: STALE },
  });
}

/** The refresh guidance stays, holds focus and is not accompanied by a success toast. */
export async function checkWarning(page: Page, message = STALE) {
  const warning = page.getByRole('alertdialog', { name: 'Changes paused' });
  await expect(warning).toContainText(message);
  const refresh = warning.getByRole('button', { name: 'Refresh page' });
  await expect(refresh).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(warning).toBeVisible();
  await expect(page.locator('#liveToast')).not.toHaveClass(/bg-success/);
  return refresh;
}

export async function refreshFromWarning(page: Page) {
  const refresh = page.getByRole('alertdialog').getByRole('button', { name: 'Refresh page' });
  await Promise.all([page.waitForEvent('domcontentloaded'), refresh.click()]);
  await waitForPageReady(page);
  await expect(page.getByRole('alertdialog')).toHaveCount(0);
}
