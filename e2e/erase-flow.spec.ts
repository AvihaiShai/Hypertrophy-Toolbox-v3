import { randomUUID } from 'node:crypto';
import { readdirSync, realpathSync, statSync } from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import {
  checkWarning, eraseInAnotherTab, expectRefused, missEraseNotice, pinnedWrites, REAL_REFUSAL,
  refreshFromWarning, STALE, startEmpty, writeReply,
} from './stale-tab';
import { addPlanRow, BENCH, loadPlan, planData, ROUTINE_A, SQUAT } from './workout-plan-fixture';
import type { Locator, Page, Route, TestInfo } from '@playwright/test';
import { test, expect } from './console-guard';
import { ROUTES } from './fixtures';
import { setConfiguration, expectConfiguration } from './profile-state-fixture';
import { expectEarlyModalDismissal } from './motion-interactions';
import {
  cancelErase, clickEraseBackdrop, closeErase, confirmErase, documentBoot, ERASE_MESSAGE, ERASE_REFUSAL, ERASE_UNSENT,
  eraseBanner, eraseError, eraseModal, eraseModalTransition, erasePanel, erasePending, eraseReceipt,
  eraseSuccess, eraseTrigger, eraseUnknown, expectDialogTargets, holdGate, isEraseEndpoint, loadHome,
  mockErase, nextDocument, NO_BACKUP, openErase, readDialogGeometry, readViewportArea, RECOVERY_DIRECTIONS,
  TEST_SNAPSHOT, trackDocuments, verifyEraseRequest, verifyReload,
} from './home-fixture';

test.describe.configure({ retries: 0 });

const VALIDATION = eraseError('VALIDATION_ERROR', 'Erase requires confirm=ERASE_ALL_DATA in the request body.');
const SERVER_ERROR = eraseError('INTERNAL_ERROR', 'The app could not confirm whether your data was erased.');
const CLIENT_DEADLINE = 30_000;
const RELOAD_DELAY = 2_000;
const WRAPPER_ERROR = '\\[req_\\d+_[a-z0-9]+\\] API Error';
const POST_CONTEXT = '\\{url: /erase-data, method: POST';

const STATUS_TEXT = { 400: 'Bad Request', 409: 'Conflict', 500: 'Internal Server Error' } as const;

function failedEraseConsole(status?: keyof typeof STATUS_TEXT) {
  const final = { match: new RegExp(`^${WRAPPER_ERROR} \\(final\\): ${POST_CONTEXT}, error: Object\\}$`),
    reason: 'The shared wrapper reports the deliberately unsuccessful Erase POST' };
  if (!status) return [final];
  return [final, {
    match: `Failed to load resource: the server responded with a status of ${status} (${STATUS_TEXT[status]})`,
    reason: 'The intercepted response deliberately returns that HTTP error',
  }, {
    match: new RegExp(`^${WRAPPER_ERROR}: ${POST_CONTEXT}, status: ${status}, error: Object\\}$`),
    reason: 'The shared wrapper reports the intercepted Erase HTTP status',
  }];
}

async function expectNoMoreDocuments(page: Page) {
  const before = await documentBoot(page);
  await expect(nextDocument(page, RELOAD_DELAY + 250)).rejects.toThrow(/Timeout/);
  expect((await documentBoot(page)).timeOrigin, 'the current document stays in place').toBe(before.timeOrigin);
}

async function expectUnobscured(locator: Locator, label: string, requireHit = true) {
  const area = await readViewportArea(locator);
  expect.soft(area.exposed, `${label} is visible before test-driven scrolling`).toBe(true);
  if (requireHit) expect.soft(area.unobscured, `${label} is unobscured before test-driven scrolling`).toBe(true);
  expect.soft(area.top, `${label} clears the fixed navbar`).toBeGreaterThanOrEqual(area.navBottom - 1);
  expect.soft(area.bottom, `${label} fits the viewport`).toBeLessThanOrEqual(area.viewportHeight + 1);
  expect.soft(area.left, `${label} left edge fits`).toBeGreaterThanOrEqual(-1);
  expect.soft(area.right, `${label} right edge fits`).toBeLessThanOrEqual(area.viewportWidth + 1);
  return area;
}

async function expectLocalToast(page: Page, outcome: 'success' | 'error') {
  const toast = page.locator(outcome === 'success' ? '#successToast' : '#errorToast');
  await expect(toast).toBeVisible();
  const surface = await expectUnobscured(toast, `${outcome} toast`, false);
  const message = toast.locator('.toast-body span');
  await expect(message).toContainText(/\S/);
  await expectUnobscured(message, `${outcome} toast text`, false);
  return surface;
}

function expectNoToastOverlap(toast: Awaited<ReturnType<typeof readViewportArea>>, target: Awaited<ReturnType<typeof readViewportArea>>, label: string) {
  expect(target.textFragments, `${label} has painted text`).not.toEqual([]);
  const overlaid = target.textFragments.some(fragment =>
    Math.min(toast.right, fragment.right) - Math.max(toast.left, fragment.left) > 1 &&
    Math.min(toast.bottom, fragment.bottom) - Math.max(toast.top, fragment.top) > 1);
  expect.soft(overlaid, `${label} and the toast do not paint over each other`).toBe(false);
}

async function expectReceipt(page: Page, filename: string | null, requireBanner = true, noBackup = NO_BACKUP) {
  const receipt = eraseReceipt(page);
  await expect(receipt).toBeVisible({ timeout: 2500 });
  await expect(receipt).toBeFocused();
  await expect(eraseTrigger(page)).toBeDisabled();
  const toast = page.locator('#successToast');
  const toastArea = await toast.isVisible() ? await readViewportArea(toast) : null;
  const heading = receipt.getByRole('heading', { name: 'Your data was erased.' });
  const headingArea = await expectUnobscured(heading, 'the contextual result title');
  const details = receipt.getByText(filename ? RECOVERY_DIRECTIONS : noBackup, { exact: true });
  await expect(details).toBeVisible({ timeout: 2500 });
  const detailsArea = await expectUnobscured(details, 'the contextual result details');
  if (toastArea) {
    expectNoToastOverlap(toastArea, headingArea, 'The result title');
    expectNoToastOverlap(toastArea, detailsArea, 'The result details');
  }
  if (filename) {
    const file = receipt.getByText(`data/auto_backup/${filename}`, { exact: true });
    const area = await expectUnobscured(file, 'the exact returned filename');
    if (toastArea) expectNoToastOverlap(toastArea, area, 'The exact returned filename');
    expect.soft(await file.evaluate(node => getComputedStyle(node).userSelect), 'the exact path can be copied').not.toBe('none');
    expect.soft(area.scrollY, 'the filename is shown at the scrolled Erase position').toBeGreaterThan(0);
    if (requireBanner || await eraseBanner(page).count()) {
      await expect(eraseBanner(page)).toHaveCount(1);
      await expect(eraseBanner(page)).toContainText(`data/auto_backup/${filename}`);
    }
  } else {
    await expect(receipt.locator('code:visible')).toHaveCount(0);
    await expect(eraseBanner(page)).toHaveCount(0);
  }
  return headingArea.scrollY;
}

async function expectUnknownResult(page: Page) {
  await expect(eraseModal(page)).toBeHidden();
  const unknown = eraseUnknown(page);
  await expect(unknown).toBeVisible({ timeout: 2500 });
  expect(await unknown.evaluate(node => node.contains(document.activeElement) ||
    !!document.activeElement?.contains(node) && document.activeElement !== document.body), 'the persistent unknown status gets focus').toBe(true);
  const area = await expectUnobscured(unknown, 'the unknown outcome message');
  await expect(eraseTrigger(page)).toBeDisabled();
  expectNoToastOverlap(await expectLocalToast(page, 'error'), area, 'The unknown outcome message');
  await expect(eraseReceipt(page)).toHaveCount(0);
  await expect(eraseBanner(page)).toHaveCount(0);
}

async function pauseClock(page: Page) {
  await page.clock.pauseAt(new Date(Date.now() + 1000));
}

async function finishPausedHide(page: Page, act: () => Promise<void>) {
  await eraseModalTransition(page, 'hidden', async () => {
    await act();
    await expect(eraseModal(page)).not.toHaveClass(/\bshow\b/, { timeout: 2500 });
    await page.clock.runFor(500);
  });
}

function blockedSessionTransfer(page: Page) {
  return page.addInitScript(() => {
    const store = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (this === sessionStorage) throw new DOMException('session storage blocked by test', 'SecurityError');
      return store.call(this, key, value);
    };
  });
}

async function closePaint(close: Locator) {
  return close.evaluate(node => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const ctx = canvas.getContext('2d')!;
    const rgba = (color: string) => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 1, 1);
      return [...ctx.getImageData(0, 0, 1, 1).data];
    };
    const surface = rgba(getComputedStyle(node.closest('.modal-content')!).backgroundColor);
    const button = getComputedStyle(node);
    const luminance = (rgb: number[]) => [0.2126, 0.7152, 0.0722].reduce((sum, weight, index) => {
      const value = rgb[index] / 255;
      return sum + weight * (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
    }, 0);
    const backdrop = luminance(surface);
    return ['::before', '::after'].map(pseudo => {
      const stroke = getComputedStyle(node, pseudo);
      const color = rgba(stroke.backgroundColor);
      const opacity = Number(button.opacity) * Number(stroke.opacity) * color[3] / 255;
      const ink = luminance(surface.slice(0, 3).map((value, index) => value + (color[index] - value) * opacity));
      return {
        visible: stroke.content !== 'none' && stroke.display !== 'none' && stroke.visibility === 'visible'
          && parseFloat(stroke.width) >= 12 && parseFloat(stroke.height) >= 1,
        contrast: (Math.max(ink, backdrop) + 0.05) / (Math.min(ink, backdrop) + 0.05),
      };
    });
  });
}

test('Home starts without an Erase receipt or banner', async ({ page, baseURL }, info) => {
  await loadHome(page, baseURL!, 1440, 900, 'light');
  await expect(eraseBanner(page)).toHaveCount(0);
  await expect(eraseReceipt(page)).toHaveCount(0);
  await expect(eraseTrigger(page)).toBeEnabled();

  const before = await documentBoot(page);
  expect(before.type).toBe('navigate');
  const documents = trackDocuments(page);
  const requested = nextDocument(page);
  let waiterResolved = false;
  void requested.then(() => { waiterResolved = true; }, () => undefined);
  const genericEvent = page.waitForEvent('framenavigated', { predicate: frame => frame === page.mainFrame() });
  await page.evaluate(() => history.replaceState({ ...history.state, eraseHarnessSentinel: true }, ''));
  await genericEvent;
  expect(await documentBoot(page), 'ordinary replaceState stays on the same document').toEqual(before);
  expect(waiterResolved, 'replaceState cannot satisfy the document reload waiter').toBe(false);
  expect(documents, 'replaceState issues no document request').toEqual([]);

  await page.reload();
  const after = await verifyReload(page, before, requested);
  expect(documents).toEqual([before.url]);
  expect(await page.evaluate(() => history.state?.eraseHarnessSentinel)).toBe(true);
  await info.attach('same-document replaceState and real reload', {
    body: JSON.stringify({ before, after, documents }), contentType: 'application/json',
  });
});

test('one real reset preserves the post-startup marker in the exact returned scratch snapshot', async ({ page, baseURL }, info) => {
  const verifyFiles = await markScratchDatabase(page, baseURL, info);
  await loadHome(page, baseURL!, 1440, 900, 'light');
  await openErase(page);
  await expect(eraseModal(page)).toContainText(/Configuration/i);
  await expect(eraseModal(page)).toContainText('Your custom exercises and their muscle mappings will be kept.');
  await eraseModalTransition(page, 'hidden', () => cancelErase(page).click());
  await expectConfiguration(page);
  await loadHome(page, baseURL!, 1440, 900, 'light');
  await openErase(page);
  const sent: unknown[] = [];
  const documents = trackDocuments(page);
  const before = await documentBoot(page);
  page.on('request', request => {
    if (isEraseEndpoint(new URL(request.url()), baseURL!)) sent.push(request.postDataJSON());
  });
  const response = page.waitForResponse(result => isEraseEndpoint(new URL(result.url()), baseURL!));
  const reloaded = nextDocument(page);
  await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
  const completed = await response;
  expect(completed.status()).toBe(200);
  verifyEraseRequest(completed.request());
  const result = await completed.json();
  expect(result).toMatchObject({ ok: true, status: 'success', message: ERASE_MESSAGE,
    data: { auto_backup: { filename: expect.stringMatching(SNAPSHOT_FILENAME) } } });
  const filename: string = result.data.auto_backup.filename;
  await expect(eraseBanner(page)).toHaveCount(1);
  await expect(eraseBanner(page)).toContainText(`data/auto_backup/${filename}`);
  expect(sent).toEqual([{ confirm: 'ERASE_ALL_DATA' }]);
  const contextual = await eraseReceipt(page).isVisible();
  expect.soft(contextual, 'the genuine snapshot filename appears in the contextual receipt before reload').toBe(true);
  if (contextual) await expectReceipt(page, filename);
  expect(documents).toEqual([]);
  const after = await verifyReload(page, before, reloaded);
  expect(documents).toHaveLength(1);
  expect(sent).toHaveLength(1);
  await verifyFiles(filename);
  await info.attach('genuine erase document reload', {
    body: JSON.stringify({ filename, before, after, documents, requests: sent }), contentType: 'application/json',
  });
  await expectReceipt(page, filename);
  await expectConfiguration(page, true);
});

for (const { width, height, theme } of [
  { width: 320, height: 568, theme: 'light' }, { width: 360, height: 844, theme: 'dark' },
  { width: 390, height: 844, theme: 'light' }, { width: 1440, height: 900, theme: 'dark' },
] as const) {
  const filename = width === 360 || width === 1440 ? null : TEST_SNAPSHOT;
  test(`confirmed ${filename ? 'filename' : 'null'} remains at the scrolled origin after one reload (${width}px ${theme})`,
    async ({ page, baseURL }, info) => {
      const response = holdGate();
      const dispatched = holdGate();
      const sent = await mockErase(page, baseURL!, async route => {
        dispatched.release();
        await response.wait;
        await route.fulfill({ json: eraseSuccess(filename) });
      });
      try {
        await loadHome(page, baseURL!, width, height, theme);
        const documents = trackDocuments(page);
        await openErase(page);
        const triggerScroll = await page.evaluate(() => scrollY);
        expect(triggerScroll).toBeGreaterThan(0);
        await confirmErase(page).click();
        await dispatched.wait;
        const beforeBoot = await documentBoot(page);
        const reloaded = nextDocument(page);
        await eraseModalTransition(page, 'hidden', async () => response.release());
        await expectLocalToast(page, 'success');
        const before = await expectReceipt(page, filename);
        expect.soft(Math.abs(before - triggerScroll), 'the result stays near the scrolled Erase action').toBeLessThan(height);
        await eraseTrigger(page).dispatchEvent('click');
        await confirmErase(page).dispatchEvent('click');
        await expect(eraseModal(page)).toBeHidden();
        expect(documents).toEqual([]);

        let popup: Page | undefined;
        if (width === 320) {
          const newTab = page.waitForEvent('popup');
          await page.evaluate(() => { window.open(location.href, '_blank'); });
          popup = await newTab;
        }

        const afterBoot = await verifyReload(page, beforeBoot, reloaded);
        const after = await expectReceipt(page, filename);
        expect.soft(Math.abs(after - before), 'reload restores the local receipt rather than the top banner').toBeLessThan(height);
        expect(sent).toHaveLength(1);
        verifyEraseRequest(sent[0]);
        if (popup) {
          await popup.waitForLoadState('domcontentloaded');
          await expect(eraseReceipt(popup), 'a second tab does not consume the armed result').toHaveCount(0);
          await popup.reload();
          await expect(eraseReceipt(popup), 'reloading a second tab cannot consume the result').toHaveCount(0);
          await popup.close();
        }
        await expectNoMoreDocuments(page);
        expect(documents).toHaveLength(1);
        await page.reload();
        await expect(eraseReceipt(page), 'a later reload cannot replay a consumed result').toHaveCount(0);
        const planMuscleRegion = page.locator('#muscle-selector-container #svg-container svg#body-anterior-hypertrophy-advanced')
          .locator('path[data-canonical-muscles="chest"][d]').first();
        // Plan fetches the muscle map on boot, even while its generator dialog is closed.
        await page.goto(ROUTES.WORKOUT_PLAN);
        await expect(planMuscleRegion, 'the Plan muscle map loads before leaving for Home').toBeAttached();
        await page.goto(ROUTES.HOME);
        await expect(eraseReceipt(page), 'a new navigation cannot replay a consumed result').toHaveCount(0);
        await page.goBack();
        await expect(planMuscleRegion, 'the Plan muscle map is present before the second Back').toBeAttached();
        await page.goBack();
        await expect(eraseReceipt(page), 'history traversal cannot replay a consumed result').toHaveCount(0);
        expect(sent).toHaveLength(1);
        await info.attach('Home result scroll', {
          body: JSON.stringify({ triggerScroll, before, after, beforeBoot, afterBoot }), contentType: 'application/json',
        });
      } finally {
        response.release();
      }
    });
}

test('a held request blocks duplicate activation, all dismissal paths and keeps the pending status in view',
  async ({ page, baseURL }, info) => {
    const held = holdGate();
    const dispatched = holdGate();
    const sent = await mockErase(page, baseURL!, async route => {
      dispatched.release();
      await held.wait;
      await route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) });
    });
    try {
      await loadHome(page, baseURL!, 320, 568, 'dark');
      await openErase(page);
      const close = closeErase(page);
      const readyClose = await closePaint(close);
      await confirmErase(page).evaluate(node => {
        // Dispatch in one task, even if the first handler synchronously disables the button.
        for (let index = 0; index < 3; index++) node.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      });
      await dispatched.wait;
      await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      expect.soft(sent, 'same-task Confirm activations produce exactly one request').toHaveLength(1);
      verifyEraseRequest(sent[0]);
      const pending = erasePending(page);
      await expect(pending).toBeFocused({ timeout: 2000 });
      const geometry = await readDialogGeometry(page);
      expectDialogTargets(geometry);
      await expect(close).toBeDisabled();
      const pendingClose = await closePaint(close);
      for (const [index, stroke] of pendingClose.entries()) {
        expect.soft(stroke.visible, 'the disabled Close retains both painted strokes').toBe(true);
        expect.soft(stroke.contrast, 'the disabled Close remains identifiable against the dialog').toBeGreaterThanOrEqual(3);
        expect.soft(readyClose[index].contrast - stroke.contrast, 'the pending Close visibly loses ready-state emphasis')
          .toBeGreaterThanOrEqual(0.25);
      }
      await info.attach('short phone pending dialog bounds', { body: JSON.stringify(geometry, null, 2), contentType: 'application/json' });
      await info.attach('Close deciding and pending paint', {
        body: JSON.stringify({ readyClose, pendingClose }), contentType: 'application/json',
      });

      // Bootstrap removes .show when it admits a hide, before the fade finishes.
      const shownDialog = eraseModal(page).and(page.locator('.show'));
      for (const button of [confirmErase(page), cancelErase(page), closeErase(page)]) {
        await expect(button).toBeDisabled();
        const bounds = await button.boundingBox();
        expect(bounds).not.toBeNull();
        await page.mouse.click(bounds!.x + bounds!.width / 2, bounds!.y + bounds!.height / 2);
        await expect(shownDialog).toBeVisible();
        await expect(pending).toBeFocused();
      }
      for (const key of ['Enter', 'Space', 'Escape', 'Tab', 'Shift+Tab']) {
        await page.keyboard.press(key);
        await expect(shownDialog).toBeVisible();
        expect(await eraseModal(page).evaluate(dialog => dialog.contains(document.activeElement)), `${key} retains focus within pending`).toBe(true);
      }
      await clickEraseBackdrop(page);
      await expect(shownDialog).toBeVisible();
      expect(sent).toHaveLength(1);
      await eraseModalTransition(page, 'hidden', async () => held.release());
    } finally {
      held.release();
    }
  });

test.describe('Generation refusal during Erase', () => {
  test.use({ consoleAllowlist: { expected: [{
    match: 'Failed to load resource: the server responded with a status of 409 (Conflict)',
    reason: 'Simulated stale Erase response',
  }] } });
  test('reports that nothing was erased and requires a user refresh', async ({ page, baseURL }) => {
    const message = 'This page is out of date. Refresh it before making changes.';
    const sent = await mockErase(page, baseURL!, route =>
      route.fulfill({ status: 409, json: eraseError('STALE_GENERATION', message) }));
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    const before = await planData(page.request);
    await loadHome(page, baseURL!, 320, 568, 'light');
    await openErase(page);
    const disclosure = eraseModal(page).getByText(/Your custom exercises and their muscle mappings will be kept/);
    await disclosure.scrollIntoViewIfNeeded();
    await expect(disclosure).toBeInViewport();
    expectDialogTargets(await readDialogGeometry(page));
    await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
    const warning = page.getByRole('alertdialog');
    await expect(warning).toContainText('Nothing was erased by this request.');
    await expect(warning).toContainText(message);
    await expect(eraseUnknown(page)).toHaveCount(0);
    await expect(eraseReceipt(page)).toHaveCount(0);
    expect(await planData(page.request)).toEqual(before);
    const reloaded = nextDocument(page);
    await warning.getByRole('button', { name: 'Refresh page' }).click();
    await reloaded;
    await expect(eraseTrigger(page)).toBeEnabled();
    await openErase(page);
    await cancelErase(page).click();
    expect(sent).toHaveLength(1);
  });
});

test.describe('Home confirmation left open across another erase (#1029)', () => {
  test.use({ consoleAllowlist: { expected: [REAL_REFUSAL] } });
  test('the server refuses the old confirmation, keeps the new data and a refreshed Home can erase', async ({ page, baseURL }, info) => {
    const { database } = await verifyScratchServer(page, baseURL, info);
    const recoveryFiles = () => readdirSync(path.join(path.dirname(database), 'auto_backup')).sort();
    await startEmpty(page.request);
    await addPlanRow(page.request, ROUTINE_A, SQUAT);
    await missEraseNotice(page);
    await loadHome(page, baseURL!, 1440, 900, 'light');
    await openErase(page);
    await eraseInAnotherTab(page);
    expect(await planData(page.request)).toEqual([]);
    await addPlanRow(page.request, ROUTINE_A, BENCH, { weight: 101 });
    const saved = await planData(page.request);
    const files = recoveryFiles();
    expect(files.length).toBeGreaterThan(0);
    const writes = pinnedWrites(page);

    await eraseModalTransition(page, 'hidden', () =>
      expectRefused(page, 'POST /erase-data', () => confirmErase(page).click()));
    await checkWarning(page, 'Nothing was erased by this request. ' + STALE);
    await expect(eraseReceipt(page)).toHaveCount(0);
    await expect(eraseUnknown(page)).toHaveCount(0);
    await expect(eraseBanner(page)).toHaveCount(0);
    await expect(page.locator('#successToast')).toBeHidden();
    expect(await planData(page.request)).toEqual(saved);
    expect(recoveryFiles(), 'a refused erase neither adds nor removes a recovery file').toEqual(files);
    expect(writes).toEqual(['POST /erase-data']);

    await refreshFromWarning(page);
    await openErase(page);
    const erased = writeReply(page, 'POST /erase-data');
    await confirmErase(page).click();
    expect((await erased).status()).toBe(200);
    await expect(eraseReceipt(page)).toBeVisible();
    expect(await planData(page.request)).toEqual([]);
    expect(writes).toEqual(['POST /erase-data', 'POST /erase-data']);
  });
});

for (const { name, status, code, message } of [
  { name: 'a failed backup', status: 500, code: 'BACKUP_FAILED', message: 'The recovery snapshot failed. Your data was kept.' },
  { name: 'a rolled-back erase', status: 500, code: 'ERASE_ROLLED_BACK', message: 'The erase failed. Your data was kept.' },
  { name: 'a missing database', status: 409, code: 'NO_DATABASE',
    message: 'There is no database to erase. Restart the app and check the catalog.' },
  { name: 'an incomplete database', status: 409, code: 'DATABASE_INCOMPLETE',
    message: 'The database is missing tables, so nothing was erased. Restarting may restore missing tables.' },
] as const) test.describe(`Erase stopped by ${name}`, () => {
  test.use({ consoleAllowlist: { expected: failedEraseConsole(status) } });
  test('keeps the data and allows a fresh confirmation', async ({ page, baseURL }) => {
    if (code === 'ERASE_ROLLED_BACK') {
      await loadPlan(page);
      await page.locator('#weight').fill('60');
      await page.locator('#weight').blur();
    }
    const sent = await mockErase(page, baseURL!, (route, attempt) => attempt
      ? route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) })
      : route.fulfill({ status, json: eraseError(code, message) }));
    await loadHome(page, baseURL!, 390, 844, 'light');
    const documents = trackDocuments(page);
    await openErase(page);
    await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
    await expect(erasePanel(page).getByText(message, { exact: true })).toBeFocused({ timeout: 2500 });
    await expect(eraseTrigger(page)).toBeEnabled();
    await expect(eraseReceipt(page)).toHaveCount(0);
    await expect(eraseBanner(page)).toHaveCount(0);
    if (code === 'ERASE_ROLLED_BACK') {
      await loadPlan(page);
      await expect(page.locator('#weight')).toHaveValue('60');
      await loadHome(page, baseURL!, 390, 844, 'light');
    }
    await openErase(page);
    expect(sent).toHaveLength(1);
    expect(documents).toHaveLength(code === 'ERASE_ROLLED_BACK' ? 2 : 0);
    await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
    await expectReceipt(page, TEST_SNAPSHOT);
    expect(sent).toHaveLength(2);
    sent.forEach(verifyEraseRequest);
  });
});

for (const { reason, details } of [
  { reason: 'empty', details: 'No backup was needed because there was no user data.' },
  { reason: 'testing', details: 'Backups are disabled in test mode.' },
  { reason: null, details: undefined },
]) {
  test(`Erase snapshot receipt survives reload for ${reason ?? 'a same-second filename'}`, async ({ page, baseURL }) => {
    const filename = reason ? null : 'database_20261129_125959_1.db';
    const response = eraseSuccess(filename);
    const json = reason ? { ...response, data: { ...response.data, auto_backup_skipped: reason } } : response;
    const sent = await mockErase(page, baseURL!, route => route.fulfill({ json }));
    await loadHome(page, baseURL!, 390, 844, 'light');
    await openErase(page);
    const before = await documentBoot(page);
    const reloaded = nextDocument(page);
    await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
    await expectReceipt(page, filename, true, details);
    await verifyReload(page, before, reloaded);
    await expectReceipt(page, filename, true, details);
    expect(sent).toHaveLength(1);
    verifyEraseRequest(sent[0]);
  });
}

test.describe('canonical HTTP 400', () => {
  test.use({ consoleAllowlist: { expected: failedEraseConsole(400) } });
  test('verified validation refusal requires a fresh intentional confirmation', async ({ page, baseURL }) => {
    const sent = await mockErase(page, baseURL!, (route, attempt) =>
      attempt ? route.fulfill({ json: eraseSuccess(null) }) : route.fulfill({ status: 400, json: VALIDATION }));
    await loadHome(page, baseURL!, 1440, 900, 'light');
    const documents = trackDocuments(page);
    await openErase(page);
    await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
    await expect(erasePanel(page).getByText(ERASE_REFUSAL, { exact: true })).toBeVisible({ timeout: 2500 });
    await expect(page.locator('#errorToast')).toBeVisible();
    await expect(eraseTrigger(page)).toBeEnabled();
    expect(sent).toHaveLength(1);
    expect(documents).toEqual([]);
    await openErase(page);
    expect(sent).toHaveLength(1);
    await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
    await expect(eraseReceipt(page)).toBeVisible();
    expect(sent).toHaveLength(2);
    sent.forEach(verifyEraseRequest);
  });
});

const ambiguous: { name: string; status?: 400 | 500; abort?: boolean; wrapperError?: boolean; send: (route: Route) => Promise<void> }[] = [
  { name: 'the HTTP 500 error envelope', status: 500, send: route => route.fulfill({ status: 500, json: SERVER_ERROR }) },
  { name: 'a validation code with HTTP 500', status: 500, send: route => route.fulfill({ status: 500, json: VALIDATION }) },
  { name: 'noncanonical HTTP 400 validation', status: 400,
    send: route => route.fulfill({ status: 400, json: { ok: false, code: 'VALIDATION_ERROR', message: VALIDATION.message } }) },
  { name: 'a lost network response', abort: true, send: route => route.abort('failed') },
  { name: 'an invalid JSON response', wrapperError: true,
    send: route => route.fulfill({ status: 200, contentType: 'application/json', body: '{' }) },
  { name: 'an unexpected HTML 2xx response',
    send: route => route.fulfill({ status: 200, contentType: 'text/html', body: '<main>Unexpected response</main>' }) },
  { name: 'a canonical filename body with HTTP 202', wrapperError: true,
    send: route => route.fulfill({ status: 202, json: eraseSuccess(TEST_SNAPSHOT) }) },
  { name: 'a canonical null body with HTTP 202', wrapperError: true,
    send: route => route.fulfill({ status: 202, json: eraseSuccess(null) }) },
  { name: 'a canonical body claiming HTTP 200 with real HTTP 201', wrapperError: true,
    send: route => route.fulfill({ status: 201, json: { ...eraseSuccess(TEST_SNAPSHOT), httpStatus: 200 } }) },
];

for (const scenario of ambiguous) {
  test.describe(scenario.name, () => {
    const expected = scenario.status || scenario.abort || scenario.wrapperError ? failedEraseConsole(scenario.status) : [];
    if (scenario.abort) expected.push({ match: 'Failed to load resource: net::ERR_FAILED', reason: 'The test aborts the Erase response' });
    test.use({ consoleAllowlist: { expected } });
    test('leaves a persistent unknown result with no repeat or reload', async ({ page, baseURL }) => {
      await page.clock.install();
      const sent = await mockErase(page, baseURL!, scenario.send);
      await loadHome(page, baseURL!, 320, 568, 'light');
      const documents = trackDocuments(page);
      await openErase(page);
      await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
      await expectUnknownResult(page);
      await eraseTrigger(page).dispatchEvent('click');
      await confirmErase(page).dispatchEvent('click');
      await page.clock.fastForward(RELOAD_DELAY * 2);
      expect(documents).toEqual([]);
      expect(sent).toHaveLength(1);
      verifyEraseRequest(sent[0]);
    });
  });
}

test('Erase refuses native Fetch redirects while ordinary wrapper callers keep their defaults', async ({ page, baseURL }) => {
  const probePath = '/__home_wrapper_status_probe';
  await page.addInitScript(probe => {
    const fetch = window.fetch.bind(window);
    window.fetch = (input, init) => {
      const request = new Request(input, init);
      const pathname = new URL(request.url).pathname;
      if (pathname === '/erase-data' || pathname === probe) {
        document.documentElement.setAttribute(pathname === probe ? 'data-test-probe-redirect' : 'data-test-erase-redirect', request.redirect);
      }
      return fetch(input, init);
    };
  }, probePath);
  await page.route(new URL(probePath, baseURL!).href, route => route.fulfill({ status: 201, json: { created: true } }));
  const sent = await mockErase(page, baseURL!, route => route.fulfill({ json: { ok: true, status: 'success', data: {} } }));
  await loadHome(page, baseURL!, 390, 844, 'light');
  const result = await page.evaluate(async ({ modulePath, probePath }) => {
    const { api } = await import(modulePath);
    return api.post(probePath, {}, { showLoading: false, showErrorToast: false });
  }, { modulePath: '/static/js/modules/fetch-wrapper.js', probePath });
  expect(result).toMatchObject({ created: true });
  await expect(page.locator('html')).toHaveAttribute('data-test-probe-redirect', 'follow');

  const documents = trackDocuments(page);
  await openErase(page);
  await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
  await expect.soft(page.locator('html'), 'the immutable native Erase Request rejects redirects')
    .toHaveAttribute('data-test-erase-redirect', 'error', { timeout: 1000 });
  await expectUnknownResult(page);
  await eraseTrigger(page).dispatchEvent('click');
  await confirmErase(page).dispatchEvent('click');
  await expectNoMoreDocuments(page);
  expect(documents).toEqual([]);
  expect(sent).toHaveLength(1);
  verifyEraseRequest(sent[0]);
});

function historyEntryKey(page: Page) {
  return page.evaluate(() => (window as Window & { navigation?: { currentEntry?: { key: string } } }).navigation?.currentEntry?.key);
}

for (const confirmed of [true, false]) {
  test(`same-document skip-link Back preserves the ${confirmed ? 'confirmed' : 'unconfirmed'} Erase lock and outcome`,
    async ({ page, baseURL }, info) => {
      const sent = await mockErase(page, baseURL!, route => route.fulfill({ json: confirmed
        ? eraseSuccess(TEST_SNAPSHOT) : { ok: true, status: 'success', data: {} } }));
      await loadHome(page, baseURL!, 390, 844, 'light');
      await eraseTrigger(page).scrollIntoViewIfNeeded();
      const plain = await documentBoot(page);
      const plainEntry = await historyEntryKey(page);
      expect(plainEntry).toBeTruthy();
      const documents = trackDocuments(page);
      await page.getByRole('link', { name: 'Skip to main content' }).focus();
      await page.keyboard.press('Enter');
      await expect(page).toHaveURL(/#main-content$/);
      const fragment = await documentBoot(page);
      const fragmentEntry = await historyEntryKey(page);
      expect(fragment.timeOrigin).toBe(plain.timeOrigin);
      expect(fragmentEntry).toBeTruthy();
      expect(fragmentEntry).not.toBe(plainEntry);

      await openErase(page);
      await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
      if (confirmed) await expectReceipt(page, TEST_SNAPSHOT);
      else await expectUnknownResult(page);
      await page.evaluate(() => {
        window.addEventListener('popstate', event => {
          document.documentElement.setAttribute('data-test-erase-history', String(event.isTrusted));
        }, { once: true });
      });
      await page.goBack();
      await expect(page.locator('html')).toHaveAttribute('data-test-erase-history', 'true');
      expect(await documentBoot(page)).toEqual(plain);
      expect(await historyEntryKey(page)).toBe(plainEntry);
      expect(documents).toEqual([]);
      await expect.soft(eraseTrigger(page), 'same-document Back keeps Erase locked').toBeDisabled({ timeout: 1000 });
      const outcome = confirmed
        ? eraseReceipt(page).getByText(`data/auto_backup/${TEST_SNAPSHOT}`, { exact: true }) : eraseUnknown(page);
      await expect.soft(outcome, 'same-document Back preserves the local outcome').toBeVisible({ timeout: 1000 });
      if (await outcome.isVisible()) await expectUnobscured(outcome, 'the outcome after same-document Back');
      await expectNoMoreDocuments(page);
      expect(documents).toEqual([]);
      // Probe the public actions only while the trigger remains disabled. A broken
      // lock is already recorded above, and requires no extra destructive intent.
      if (await eraseTrigger(page).isDisabled()) {
        await eraseTrigger(page).dispatchEvent('click');
        await confirmErase(page).dispatchEvent('click');
        await expect(eraseModal(page)).toBeHidden();
      }
      const loaded = nextDocument(page);
      await page.reload();
      const after = await verifyReload(page, plain, loaded);
      await expect(eraseReceipt(page)).toHaveCount(0);
      await expect(eraseBanner(page)).toHaveCount(0);
      expect(documents).toEqual([plain.url]);
      expect(sent).toHaveLength(1);
      verifyEraseRequest(sent[0]);
      await info.attach('same-document Back and later ordinary reload', {
        body: JSON.stringify({ plain, plainEntry, fragment, fragmentEntry, after, documents }), contentType: 'application/json',
      });
    });
}

test.describe('a stalled dispatched request', () => {
  test.use({ consoleAllowlist: { expected: failedEraseConsole() } });
  test('exits at 30 seconds to unknown and allows ordinary inspection', async ({ page, baseURL }) => {
    const held = holdGate();
    const activated = holdGate();
    const sent = await mockErase(page, baseURL!, async route => {
      activated.release();
      await held.wait;
      // The browser may already have cancelled the interception at the timeout.
      if (page.isClosed()) return;
      await route.abort('aborted').catch(error => {
        if (!(error instanceof Error) || !/invalid interception|already handled|target.*closed/i.test(error.message)) throw error;
      });
    });
    try {
      await page.clock.install();
      await loadHome(page, baseURL!, 320, 568, 'dark');
      const documents = trackDocuments(page);
      await openErase(page);
      await confirmErase(page).click();
      await activated.wait;
      await expect.soft(erasePending(page)).toBeFocused({ timeout: 2000 });
      await pauseClock(page);
      await finishPausedHide(page, () => page.clock.fastForward(CLIENT_DEADLINE));
      await expectUnknownResult(page);
      await page.clock.fastForward(RELOAD_DELAY * 2);
      expect(documents).toEqual([]);
      expect(sent).toHaveLength(1);
      verifyEraseRequest(sent[0]);
      held.release();
      await page.clock.resume();
      await page.getByRole('link', { name: 'Start Planning', exact: true }).click();
      await expect(page).toHaveURL(/\/workout_plan$/);
      expect(sent).toHaveLength(1);
    } finally {
      held.release();
    }
  });
});

test('a timed-out pre-dispatch import cannot submit after its late resolution', async ({ page, baseURL }) => {
  await page.clock.install();
  const held = holdGate();
  const importing = holdGate();
  const originalSpecifier = /import\((['"])(\.\/modules\/fetch-wrapper\.js)\1\)/g;
  let patched = false;
  await page.route(url => url.origin === new URL(baseURL!).origin && url.pathname === '/static/js/welcome.js', async route => {
    const original = await route.fetch();
    const source = await original.text();
    expect([...source.matchAll(originalSpecifier)], 'one actual lazy import is selected').toHaveLength(1);
    const isolated = source.replace(originalSpecifier, 'import($1$2?erase-e2e-late-import$1)');
    expect(isolated.replace('?erase-e2e-late-import', '')).toBe(source);
    patched = true;
    await route.fulfill({ response: original, body: isolated });
  });
  await page.route(url => url.pathname === '/static/js/modules/fetch-wrapper.js' && url.search === '?erase-e2e-late-import', async route => {
    const response = await route.fetch();
    expect(response.ok()).toBe(true);
    importing.release();
    await held.wait;
    await route.fulfill({ response });
  });
  const sent = await mockErase(page, baseURL!, route => route.fulfill({ json: eraseSuccess(null) }));
  try {
    await loadHome(page, baseURL!, 1440, 900, 'light');
    expect(patched).toBe(true);
    await openErase(page);
    await confirmErase(page).click();
    await importing.wait;
    await pauseClock(page);
    await finishPausedHide(page, () => page.clock.fastForward(CLIENT_DEADLINE));
    await expect(erasePanel(page).getByText(ERASE_UNSENT, { exact: true })).toBeVisible();
    await expect(eraseTrigger(page)).toBeEnabled();
    expect(sent).toEqual([]);
    const module = page.waitForEvent('requestfinished', { predicate: request => new URL(request.url()).search === '?erase-e2e-late-import' });
    held.release();
    await module;
    await page.evaluate(() => undefined);
    await page.clock.fastForward(RELOAD_DELAY * 2);
    expect(sent, 'the late ordinary module never dispatches the expired confirmation').toEqual([]);
  } finally {
    held.release();
  }
});

for (const blockHistory of [false, true]) {
  test(`confirmed receipt ${blockHistory ? 'offers one manual reload if transfer fails' : 'survives the history fallback'}`,
    async ({ page, baseURL }, info) => {
      await blockedSessionTransfer(page);
      const held = holdGate();
      const dispatched = holdGate();
      const sent = await mockErase(page, baseURL!, async route => {
        await held.wait;
        await route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) });
      });
      page.on('request', request => { if (isEraseEndpoint(new URL(request.url()), baseURL!)) dispatched.release(); });
      try {
        await loadHome(page, baseURL!, 320, 568, 'dark');
        await page.evaluate(blockHistory => {
          history.replaceState({ ...history.state, eraseHarnessSentinel: true }, '');
          if (blockHistory) {
            history.replaceState = () => { throw new DOMException('history state blocked by test', 'SecurityError'); };
          }
        }, blockHistory);
        const documents = trackDocuments(page);
        await openErase(page);
        await confirmErase(page).click();
        await dispatched.wait;
        const before = await documentBoot(page);
        const automatic = blockHistory ? null : nextDocument(page);
        await eraseModalTransition(page, 'hidden', async () => held.release());
        const beforeScroll = await expectReceipt(page, TEST_SNAPSHOT);
        expect(await page.evaluate(() => history.state?.eraseHarnessSentinel)).toBe(true);
        const manual = eraseReceipt(page).getByRole('button', { name: 'Reload page', exact: true });
        if (blockHistory) {
          await expectNoMoreDocuments(page);
          expect(documents).toEqual([]);
          await expect(manual).toBeVisible();
          await expectUnobscured(manual, 'manual reload after blocked receipt transfer');
          const loaded = nextDocument(page);
          await manual.click();
          await verifyReload(page, before, loaded);
          await expect(eraseReceipt(page)).toHaveCount(0);
        } else {
          await expect(manual).toHaveCount(0);
          const after = await verifyReload(page, before, automatic!);
          const afterScroll = await expectReceipt(page, TEST_SNAPSHOT);
          expect(await page.evaluate(() => history.state?.eraseHarnessSentinel)).toBe(true);
          await expectNoMoreDocuments(page);
          await info.attach('history fallback receipt after real reload', {
            body: JSON.stringify({ filename: TEST_SNAPSHOT, before, after, beforeScroll, afterScroll, documents }),
            contentType: 'application/json',
          });
        }
        expect(documents).toHaveLength(1);
        expect(sent).toHaveLength(1);
        verifyEraseRequest(sent[0]);
      } finally {
        held.release();
      }
    });
}

function historyGraph(page: Page) {
  return page.evaluate(() => {
    const state = history.state;
    return {
      keys: Object.keys(state ?? {}).sort(), sentinel: state?.sentinel, value: state?.left?.value,
      rootCycle: !!state && state.self === state, childAlias: !!state && state.left === state.right,
    };
  });
}

test('history receipt transfer preserves a cyclic and aliased pre-existing graph', async ({ page, baseURL }, info) => {
  await blockedSessionTransfer(page);
  const sent = await mockErase(page, baseURL!, route => route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) }));
  await loadHome(page, baseURL!, 390, 844, 'dark');
  await page.evaluate(() => {
    const child = { value: 736 };
    const state: { sentinel: string; left: object; right: object; self?: unknown } = { sentinel: 'keep', left: child, right: child };
    state.self = state;
    history.replaceState(state, '');
  });
  const initial = await historyGraph(page);
  expect(initial).toEqual({ keys: ['left', 'right', 'self', 'sentinel'], sentinel: 'keep', value: 736, rootCycle: true, childAlias: true });
  const before = await documentBoot(page);
  const documents = trackDocuments(page);
  const requested = nextDocument(page);
  await openErase(page);
  await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
  const afterProbe = await historyGraph(page);
  expect.soft(afterProbe, 'the history transfer probe preserves the state graph').toEqual(initial);
  await expectReceipt(page, TEST_SNAPSHOT);
  const manual = eraseReceipt(page).getByRole('button', { name: 'Reload page', exact: true });
  const needsManual = await manual.isVisible();
  if (needsManual) {
    await expectNoMoreDocuments(page);
    expect(documents).toEqual([]);
    await manual.click();
  }
  const after = await verifyReload(page, before, requested);
  if (needsManual) await expect(eraseReceipt(page)).toHaveCount(0);
  else await expectReceipt(page, TEST_SNAPSHOT);
  const afterReload = await historyGraph(page);
  expect.soft(afterReload, 'receipt consumption preserves the graph and removes its own marker').toEqual(initial);
  await expectNoMoreDocuments(page);
  expect(documents).toEqual([before.url]);
  await page.reload();
  await expect(eraseReceipt(page)).toHaveCount(0);
  await expect(eraseBanner(page)).toHaveCount(0);
  expect(sent).toHaveLength(1);
  verifyEraseRequest(sent[0]);
  await info.attach('history graph across transfer and reload', {
    body: JSON.stringify({ initial, afterProbe, afterReload, before, after, needsManual }), contentType: 'application/json',
  });
});

test('an unavailable optional banner helper leaves the filename receipt and reload working', async ({ page, baseURL }) => {
  await page.addInitScript(() => {
    // Withhold the shared registration on both document boots while keeping the
    // ordinary app module, the native Fetch wrapper and Bootstrap functional.
    Object.defineProperty(window, 'showAutoBackupBanner', { configurable: true, get: () => undefined, set: () => undefined });
  });
  const sent = await mockErase(page, baseURL!, route => route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) }));
  await loadHome(page, baseURL!, 390, 844, 'light');
  const bannerAvailable = () => page.evaluate(() => typeof (window as Window & { showAutoBackupBanner?: unknown }).showAutoBackupBanner);
  expect(await bannerAvailable()).toBe('undefined');
  const before = await documentBoot(page);
  const documents = trackDocuments(page);
  const requested = nextDocument(page);
  void requested.catch(() => undefined);
  await openErase(page);
  await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
  await expectReceipt(page, TEST_SNAPSHOT, false);
  await expectLocalToast(page, 'success');
  await verifyReload(page, before, requested);
  expect(await bannerAvailable()).toBe('undefined');
  await expectReceipt(page, TEST_SNAPSHOT, false);
  await expectNoMoreDocuments(page);
  expect(documents).toEqual([before.url]);
  expect(sent).toHaveLength(1);
  verifyEraseRequest(sent[0]);
});

for (const store of ['session', 'history'] as const) {
  test(`an interrupted automatic ${store} reload cannot replay its receipt on a later reload`, async ({ page, baseURL }, info) => {
    if (store === 'history') await blockedSessionTransfer(page);
    const sent = await mockErase(page, baseURL!, route => route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) }));
    await loadHome(page, baseURL!, 390, 844, 'light');
    await page.evaluate(() => history.replaceState({ eraseHarnessSentinel: true }, ''));
    const before = await documentBoot(page);
    const entry = await historyEntryKey(page);
    expect(entry).toBeTruthy();
    const documents = trackDocuments(page);
    const cdp = await page.context().newCDPSession(page);
    const paused = holdGate();
    const requests = new Map<string, { loader: string; url: string; method: string }>();
    const failed = new Map<string, { canceled?: boolean; error: string }>();
    const commits: string[] = [];
    let interrupted = { networkId: '', status: 0 };
    cdp.on('Network.requestWillBeSent', event => {
      if (event.type === 'Document') requests.set(event.requestId, {
        loader: event.loaderId, url: event.request.url, method: event.request.method,
      });
    });
    cdp.on('Network.loadingFailed', event => failed.set(event.requestId, { canceled: event.canceled, error: event.errorText }));
    cdp.on('Page.frameNavigated', event => { if (!event.frame.parentId) commits.push(event.frame.loaderId); });
    cdp.on('Fetch.requestPaused', event => {
      interrupted = { networkId: event.networkId ?? '', status: event.responseStatusCode ?? 0 };
      paused.release();
    });
    try {
      await cdp.send('Network.enable');
      await cdp.send('Page.enable');
      // Chromium pauses the real Home response before handing it to the new document.
      await cdp.send('Fetch.enable', { patterns: [{ urlPattern: before.url, resourceType: 'Document', requestStage: 'Response' }] });
      await openErase(page);
      await eraseModalTransition(page, 'hidden', () => confirmErase(page).click());
      await expectReceipt(page, TEST_SNAPSHOT);
      await paused.wait;
      expect(interrupted.status, 'the issued reload obtained a real Home response').toBe(200);
      expect(requests.get(interrupted.networkId)).toMatchObject({ loader: expect.any(String), url: before.url, method: 'GET' });
      expect(documents).toEqual([before.url]);
      expect(commits).toEqual([]);

      await cdp.send('Page.stopLoading');
      await expect.poll(() => {
        const failure = failed.get(interrupted.networkId);
        return !!failure && (failure.canceled === true || failure.error.includes('ERR_ABORTED'));
      }, { message: 'Chromium canceled the same issued reload' }).toBe(true);
      await cdp.send('Fetch.disable');
      expect(commits).toEqual([]);
      expect(await documentBoot(page)).toEqual(before);
      expect(await historyEntryKey(page)).toBe(entry);
      await expectReceipt(page, TEST_SNAPSHOT);
      await expect.soft(eraseReceipt(page).getByRole('button', { name: 'Reload page', exact: true }),
        'an interrupted automatic reload exposes the one-shot fallback').toBeVisible({ timeout: 1000 });

      const requested = nextDocument(page);
      await page.reload();
      const after = await verifyReload(page, before, requested);
      expect(await historyEntryKey(page)).toBe(entry);
      expect(await page.evaluate(() => history.state?.eraseHarnessSentinel)).toBe(true);
      expect(commits).toHaveLength(1);
      expect(documents).toEqual([before.url, before.url]);
      expect(sent).toHaveLength(1);
      verifyEraseRequest(sent[0]);
      await info.attach('issued reload canceled before document commit', {
        body: JSON.stringify({ store, before, after, entry, interrupted, requests: [...requests], failed: [...failed], commits, documents }),
        contentType: 'application/json',
      });
      await expect(eraseReceipt(page), 'a later reload cannot consume an interrupted attempt').toHaveCount(0, { timeout: 1000 });
      await expect(eraseBanner(page)).toHaveCount(0);
    } finally {
      await cdp.detach();
    }
  });
}

const SNAPSHOT_FILENAME = /^database_\d{8}_\d{6}(?:_[1-9]\d*)?\.db$/;

function verifyScratchPath(file: string, scratch: string): void {
  expect(path.isAbsolute(file)).toBe(true);
  const relative = path.relative(scratch, file);
  expect(relative, 'the path is inside this session’s isolation run').toMatch(/^(?!\.\.(?:[\\/]|$)).+/);
  expect(path.isAbsolute(relative)).toBe(false);
  expect(realpathSync(file), 'the complete path resolves inside the verified scratch directory').toBe(file);
}

function verifyRegularFile(file: string, scratch: string): void {
  verifyScratchPath(file, scratch);
  expect(statSync(file).isFile()).toBe(true);
}

async function verifyScratchServer(page: Page, baseURL: string | undefined, info: TestInfo) {
  const base = new URL(baseURL ?? '');
  expect(base.protocol).toBe('http:');
  expect(base.hostname).toBe('127.0.0.1');
  expect(info.retry, 'the genuine erase never executes a Playwright retry').toBe(0);

  const root = realpathSync(process.cwd());
  const scratch = realpathSync(process.env.HT_ISOLATION_RUN ?? '');
  const server = info.config.webServer;
  let database: string;
  let runtime: string;
  if (server) {
    // The root config starts a fresh disposable server and seeder.
    expect(info.config.configFile).toBe(path.join(root, 'playwright.config.ts'));
    expect(server.reuseExistingServer).toBe(false);
    expect(new URL(server.url ?? '').origin).toBe(base.origin);
    database = process.env.PW_DB_PATH ?? '';
    expect(server.env?.DB_FILE).toBe(database);
    runtime = process.env.HT_RUNTIME_DIR ?? '';
    expect(server.env?.HT_RUNTIME_DIR).toBe(runtime);
    expect(server.env?.TESTING).not.toBe('1');
  } else {
    // The verified-browser launcher starts the local server and publishes its identity.
    database = process.env.PW_DB_PATH ?? '';
    runtime = process.env.HT_RUNTIME_DIR ?? '';
    expect(path.isAbsolute(database)).toBe(true);
    expect(path.isAbsolute(runtime)).toBe(true);
    expect(process.env.DB_FILE).toBe(database);
    expect(process.env.TESTING).not.toBe('1');
    expect(database).toBe(path.join(runtime, 'data', 'database.db'));
    const identity = await page.request.get('/__frame_identity');
    expect(identity.ok()).toBe(true);
    expect(await identity.json()).toMatchObject({ database, runtime, source: root });
  }
  verifyScratchPath(runtime, scratch);
  expect(statSync(runtime).isDirectory()).toBe(true);
  verifyRegularFile(database, scratch);
  return { database, scratch };
}

function readEraseEvidence(file: string, scratch: string, routine: string) {
  verifyRegularFile(file, scratch);
  const connection = new DatabaseSync(file, { readOnly: true, timeout: 5000 });
  try {
    return {
      choices: connection.prepare(`
        SELECT week_start, measurement_system, mode, allow_related_exercise_learning,
               enabled, context_source, context_period
        FROM user_profile CROSS JOIN user_calibration_settings CROSS JOIN fatigue_context_settings
      `).all(),
      marker: connection.prepare('SELECT id, routine, exercise, sets FROM user_selection WHERE routine = ?').all(routine),
      catalog: connection.prepare('SELECT exercise_name, movement_pattern FROM exercises WHERE exercise_name = ?').all(SQUAT),
      exercisesCount: connection.prepare('SELECT COUNT(*) AS count FROM exercises').get()?.count,
      tables: connection.prepare("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name").all(),
    };
  } finally {
    connection.close();
  }
}

async function markScratchDatabase(page: Page, baseURL: string | undefined, info: TestInfo) {
  const { database, scratch } = await verifyScratchServer(page, baseURL, info);
  const routine = `Erase proof ${randomUUID()}`;
  const initial = readEraseEvidence(database, scratch, routine);
  expect(initial.marker).toEqual([]);
  expect(initial.exercisesCount).toBeGreaterThanOrEqual(100);
  expect(initial.catalog).toMatchObject([{ exercise_name: SQUAT }]);

  // Plant the unique marker through the same API as the Plan UI after server startup.
  await addPlanRow(page.request, routine, SQUAT);
  await setConfiguration(page.request);
  const before = readEraseEvidence(database, scratch, routine);
  expect(before.choices).toEqual([{
    week_start: 'saturday', measurement_system: 'imperial', mode: 'suggest', allow_related_exercise_learning: 1,
    enabled: 1, context_source: 'logged', context_period: 'last_4_weeks',
  }]);
  expect(before.marker, 'the API marker is in the pre-erase scratch database').toMatchObject([
    { id: expect.any(Number), routine, exercise: SQUAT, sets: 3 },
  ]);

  return async (filename: string) => {
    expect(filename, 'the server reports a single snapshot basename').toMatch(SNAPSHOT_FILENAME);
    const snapshotDirectory = path.join(path.dirname(database), 'auto_backup');
    const snapshot = path.join(snapshotDirectory, filename);
    const copied = readEraseEvidence(snapshot, scratch, routine);
    const live = readEraseEvidence(database, scratch, routine);
    await info.attach('erase SQLite proof', {
      body: JSON.stringify({ database, snapshot, before, copied, live }, null, 2),
      contentType: 'application/json',
    });
    expect(copied, 'the exact returned snapshot contains the post-startup marker and catalog').toEqual(before);
    expect(live, 'live user tables are recreated without the marker and the catalog survives').toEqual({ ...before, marker: [], choices: [] });
  };
}

test.describe('Motion acceptance · isolated Home Erase', () => {
  for (const preference of ['no-preference', 'reduce'] as const) {
    test('early Close, Cancel and Escape are accepted with zero Erase requests (' + preference + ')',
      async ({ page, baseURL }) => {
        await page.emulateMedia({ reducedMotion: preference });
        const requests = await mockErase(page, baseURL!, route => route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) }));
        await loadHome(page, baseURL!, 390, 844, 'light');

        await expectEarlyModalDismissal(page, eraseTrigger(page), eraseModal(page));
        expect(requests).toHaveLength(0);
        await expect(eraseReceipt(page)).toHaveCount(0);
        await expect(eraseTrigger(page)).toBeEnabled();
      });

    test('a held genuine Erase rejects dismissal and produces one verified completion (' + preference + ')',
      async ({ page, baseURL }, info) => {
        await page.emulateMedia({ reducedMotion: preference });
        const verifyFiles = await markScratchDatabase(page, baseURL, info);
        const hold = holdGate();
        const dispatched = holdGate();
        const sent = await mockErase(page, baseURL!, async route => {
          dispatched.release();
          await hold.wait;
          await route.continue();
        });

        try {
          await loadHome(page, baseURL!, 320, 568, 'dark');
          await openErase(page);
          const documents = trackDocuments(page);
          const before = await documentBoot(page);
          const confirm = confirmErase(page);
          await confirm.evaluate(node => {
            node.addEventListener('click', event => {
              if (event.isTrusted) node.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
            }, { once: true });
          });
          await confirm.click();
          await dispatched.wait;
          expect(sent).toHaveLength(1);
          verifyEraseRequest(sent[0]);

          const pending = erasePending(page);
          const modal = eraseModal(page);
          const shown = modal.and(page.locator('.show'));
          await expect(pending).toBeVisible();
          await expect(pending).toBeFocused();
          expectDialogTargets(await readDialogGeometry(page));
          for (const button of [confirm, cancelErase(page), closeErase(page)]) {
            await expect(button).toBeDisabled();
            const point = await button.evaluate(node => {
              const { x, y, width, height } = node.getBoundingClientRect();
              return { x: x + width / 2, y: y + height / 2 };
            });
            await page.mouse.click(point.x, point.y);
            await expect(shown).toBeVisible();
            await expect(pending).toBeFocused();
          }
          for (const key of ['Enter', 'Space', 'Escape', 'Tab', 'Shift+Tab']) {
            await page.keyboard.press(key);
            await expect(shown).toBeVisible();
            expect(await modal.evaluate(node => node.contains(document.activeElement) &&
              !document.activeElement?.matches('button:disabled')), key + ' retains valid pending focus').toBe(true);
          }
          await clickEraseBackdrop(page);
          await expect(shown).toBeVisible();
          expect(await modal.evaluate(node => node.contains(document.activeElement))).toBe(true);
          expect(sent).toHaveLength(1);
          expect(documents).toEqual([]);

          const response = page.waitForResponse(result => isEraseEndpoint(new URL(result.url()), baseURL!));
          const reloaded = nextDocument(page);
          await eraseModalTransition(page, 'hidden', async () => hold.release());
          const result = await response;
          expect(result.status()).toBe(200);
          verifyEraseRequest(result.request());
          const payload = await result.json();
          expect(payload).toMatchObject({ ok: true, status: 'success', message: ERASE_MESSAGE,
            data: { auto_backup: { filename: expect.stringMatching(SNAPSHOT_FILENAME) } } });
          const filename: string = payload.data.auto_backup.filename;
          await expectReceipt(page, filename);
          const after = await verifyReload(page, before, reloaded);
          await expectReceipt(page, filename);
          expect(documents).toHaveLength(1);
          expect(sent).toHaveLength(1);
          await verifyFiles(filename);
          await info.attach('held genuine Erase completion', {
            body: JSON.stringify({ preference, before, after, documents, filename }),
            contentType: 'application/json',
          });
        } finally {
          hold.release();
        }
      });
  }
});
