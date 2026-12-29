/**
 * E2E Test: Backup Center
 *
 * Covers the dedicated backup page plus its entry points from Workout Plan.
 */
import {
  armMotion, armScroll, expectInstantVertical, noNamedMotion, observed, readMotion, readScroll, stationaryHover,
} from './motion-feedback';
import { randomUUID } from 'node:crypto';
import type { APIRequestContext, Page, Route, TestInfo } from '@playwright/test';
import { test, expect, ROUTES, SELECTORS, waitForPageReady, expectToast } from './fixtures';
import { test as guardedTest } from './console-guard';
import { setConfiguration, expectConfiguration } from './profile-state-fixture';
import {
  activeCount, apiData, awaitBackupUi, backupApi, backupPath, backupRow, blockUnexpectedBackupWrites,
  cancel, captureVolumeEvents, confirm, detail, dispatchIfPresent, expectDetail, expectPlanRows,
  expectNoAvailableMutation, filter, holdBackupResponse, inspectLegacySnapshot, launchAction, library,
  makeLegacySnapshot, makeSnapshot, observeWrites, openLibrary, panel, readLog,
  readPlan, record, records, restorePath, result, routine, saveFirst, search, selectBackup,
  setPlan, setPlanAndLog, shapeLegacySnapshot, simultaneousFixture, sort, waitForBackupResponse,
} from './program-backup-acceptance';
import type { Backup } from './program-backup-acceptance';
import { requireIsolatedFixtureServer } from './body-composition-fixture';
import { moreButton } from './workout-plan-redesign';
import { BACKUP_FIELDS, readSmallTable } from './body-backup-table';
import { LONG_EXERCISE, loadPlan, planRows } from './workout-plan-fixture';
import {
  checkWarning, eraseInAnotherTab, expectRefused, missEraseNotice, openSettled, pinnedWrites, REAL_REFUSAL,
  refreshFromWarning, startEmpty, writeReply,
} from './stale-tab';

test.beforeAll(({}, { config }) => requireIsolatedFixtureServer(config));

/** The server's refusal for the `refused-with-rest` fixture, whose other rows can still be restored (#819). */
const PARTLY_REFUSED_MESSAGE =
  "Backup 'Partly Refused Program' was not restored. Your current plan and workout log were " +
  'preserved; nothing was changed. 1 row(s) hold execution settings that cannot be restored: ' +
  'GYM - Full Body - Workout A / Bench Press: execution style "tabata" is not recognized. ' +
  'The backup itself was left unchanged; it cannot be restored in full until these values are corrected.';

guardedTest('Backup Restore refreshes a Plan page in another tab (#1100)', async ({ page, context }) => {
  const request = page.request;
  await setPlan(request, [backupRow('Bench Press', 72)]);
  const backup = await makeSnapshot(request, 'Cross-tab restore ' + randomUUID(), 'One saved exercise');
  await setPlan(request, [backupRow('Barbell Squat', 85)]);
  await loadPlan(page);
  await expect(planRows(page)).toHaveText([/Barbell Squat/]);
  const actor = await context.newPage();
  await openLibrary(actor, backup.name);
  await selectBackup(actor, backup);
  await launchAction(actor, 'restore', backup);
  await confirm(actor).click();
  await expectToast(page, 'Backup Restore finished in another tab.');
  await expect(planRows(page)).toHaveText([/Bench Press/]);
  await expect(result(actor)).toBeVisible();
  expect(await readPlan(request)).toMatchObject([backupRow('Bench Press', 72)]);
});

guardedTest.describe('Backup Center left open across Erase All Data (#1029)', () => {
  guardedTest.use({ consoleAllowlist: { expected: [REAL_REFUSAL] } });

  /** The first backup of an empty library, selected in a tab that will miss the erase. */
  async function openOldBackup(page: Page) {
    await startEmpty(page.request);
    await setPlan(page.request, [backupRow('Bench Press', 72)]);
    const before = await makeSnapshot(page.request, 'Before reset', 'Old library');
    await missEraseNotice(page);
    await openSettled(page, ROUTES.BACKUP);
    await selectBackup(page, before);
    return before;
  }

  /** Save through the page of `tab`. The list must then hold exactly one more backup. */
  async function saveBackup(tab: Page, name: string) {
    const known = await library(tab.request);
    await openSettled(tab, ROUTES.BACKUP);
    await tab.locator('#backup-center-name').fill(name);
    const saved = writeReply(tab, 'POST ' + backupApi);
    await tab.locator('#backup-center-save-submit').click();
    expect((await saved).ok()).toBe(true);
    const added = (await library(tab.request)).filter(({ id }) => !known.some(old => old.id === id));
    expect(added).toHaveLength(1);
    return detail(tab.request, added[0].id);
  }

  async function eraseAndSaveNew(page: Page, before: Backup) {
    const tab = await eraseInAnotherTab(page);
    await setPlan(page.request, [backupRow('Bench Press', 85)]);
    const after = await saveBackup(tab, 'After reset');
    expect(after, 'the new backup reuses the ID that the old tab still shows').toMatchObject({
      id: before.id, name: 'After reset', items: [{ exercise: 'Bench Press', weight: 85 }],
    });
    return after;
  }

  async function freshBackupPage(page: Page, backup: Backup) {
    const fresh = await page.context().newPage();
    await openSettled(fresh, ROUTES.BACKUP);
    await selectBackup(fresh, backup);
    return fresh;
  }

  guardedTest('an old Delete confirmation is refused and the new backup with the same ID stays', async ({ page }) => {
    const before = await openOldBackup(page);
    await launchAction(page, 'delete', before);
    const after = await eraseAndSaveNew(page, before);
    const saved = await library(page.request);
    const writes = pinnedWrites(page);
    const write = 'DELETE ' + backupPath(before.id);

    await expect(panel(page)).toContainText('Before reset');
    await expectRefused(page, write, () => confirm(page).click());
    await checkWarning(page);
    expect(await library(page.request)).toEqual(saved);
    expect(await detail(page.request, after.id)).toEqual(after);
    await refreshFromWarning(page);
    await expect(records(page)).toHaveCount(1);
    await expect(record(page, after.id)).toContainText('After reset');

    const fresh = await freshBackupPage(page, after);
    await launchAction(fresh, 'delete', after);
    const deleted = writeReply(fresh, write);
    await confirm(fresh).click();
    expect((await deleted).ok()).toBe(true);
    await expect(records(fresh)).toHaveCount(0);
    expect(await library(page.request)).toEqual([]);
    expect(writes).toEqual([write]);
  });

  guardedTest('an old Restore confirmation is refused and the new plan and log stay', async ({ page }) => {
    const before = await openOldBackup(page);
    await launchAction(page, 'restore', before);
    const after = await eraseAndSaveNew(page, before);
    const { plan, log } = await setPlanAndLog(page.request, [backupRow('Bench Press', 101)]);
    expect(log).toHaveLength(1);
    const writes = pinnedWrites(page);
    const write = 'POST ' + restorePath(before.id);

    await expect(panel(page)).toContainText('Before reset');
    await expectRefused(page, write, () => confirm(page).click());
    await checkWarning(page);
    await expect(result(page)).toBeHidden();
    expect(await readPlan(page.request)).toEqual(plan);
    expect(await readLog(page.request)).toEqual(log);
    expect(await detail(page.request, after.id)).toEqual(after);
    await refreshFromWarning(page);

    const fresh = await freshBackupPage(page, after);
    await launchAction(fresh, 'restore', after);
    const restored = writeReply(fresh, write);
    await confirm(fresh).click();
    expect((await restored).ok()).toBe(true);
    await expect(result(fresh)).toBeVisible();
    expectPlanRows(await readPlan(page.request), after.items);
    expect(await readLog(page.request)).toEqual([]);
    expect(writes).toEqual([write]);
  });

  for (const { field, title } of [
    { field: 'name', title: 'an old rename is refused and the new backup keeps its name' },
    { field: 'note', title: 'an old note edit is refused and the new backup keeps its note' },
  ]) {
    guardedTest(title, async ({ page }) => {
      const before = await openOldBackup(page);
      const edit = async (tab: Page, value: string) => {
        await tab.locator(`#backup-detail-edit-${field}`).click();
        await tab.locator(`#backup-detail-${field}-input`).fill(value);
      };
      const save = (tab: Page) => tab.locator(`#backup-detail-${field}-save`).click();
      await edit(page, 'Old draft');
      const after = await eraseAndSaveNew(page, before);
      const writes = pinnedWrites(page);
      const write = 'PATCH ' + backupPath(before.id);

      await expectRefused(page, write, () => save(page));
      await checkWarning(page);
      expect(await detail(page.request, after.id)).toEqual(after);
      await refreshFromWarning(page);
      await expect(record(page, after.id)).toContainText('After reset');

      const fresh = await freshBackupPage(page, after);
      await edit(fresh, 'Edited after reset');
      const edited = writeReply(fresh, write);
      await save(fresh);
      expect((await edited).ok()).toBe(true);
      expect(await detail(page.request, after.id)).toEqual({ ...after, [field]: 'Edited after reset' });
      expect(writes).toEqual([write]);
    });
  }

  guardedTest('an old Save is refused and adds nothing to the new library', async ({ page }) => {
    const before = await openOldBackup(page);
    await page.locator('#backup-center-name').fill('Old draft');
    await eraseAndSaveNew(page, before);
    const saved = await library(page.request);
    const writes = pinnedWrites(page);
    const write = 'POST ' + backupApi;

    await expectRefused(page, write, () => page.locator('#backup-center-save-submit').click());
    await checkWarning(page);
    expect(await library(page.request)).toEqual(saved);
    await refreshFromWarning(page);
    await expect(records(page)).toHaveCount(1);
    expect(await library(page.request), 'the refresh does not send the draft').toEqual(saved);

    await saveBackup(await page.context().newPage(), 'Saved after the refusal');
    expect(await library(page.request)).toHaveLength(2);
    expect(writes).toEqual([write]);
  });

  guardedTest('a refused save-first sends no restore and keeps the new plan, log and library', async ({ page }) => {
    const before = await openOldBackup(page);
    await launchAction(page, 'restore', before);
    const after = await eraseAndSaveNew(page, before);
    const { plan, log } = await setPlanAndLog(page.request, [backupRow('Bench Press', 101)]);
    const saved = await library(page.request);
    const writes = pinnedWrites(page);
    const save = 'POST ' + backupApi;
    const restore = 'POST ' + restorePath(before.id);

    await expectRefused(page, save, () => saveFirst(page).click());
    await checkWarning(page);
    await expect(saveFirst(page), 'the snapshot is not reported as saved').toContainText('Save current plan first');
    // Reach the restore that follows a saved snapshot, although the warning covers its button.
    await expect(confirm(page)).toHaveAttribute('aria-disabled', 'false');
    await confirm(page).dispatchEvent('click');
    await awaitBackupUi(page);
    await checkWarning(page);
    await expect(result(page)).toBeHidden();
    expect(writes, 'the refused save is not followed by a restore').toEqual([save]);
    expect(await readPlan(page.request)).toEqual(plan);
    expect(await readLog(page.request)).toEqual(log);
    expect(await library(page.request)).toEqual(saved);
    await refreshFromWarning(page);

    const fresh = await freshBackupPage(page, after);
    await launchAction(fresh, 'restore', after);
    const snapshot = writeReply(fresh, save);
    await saveFirst(fresh).click();
    expect((await snapshot).ok()).toBe(true);
    await expect(saveFirst(fresh)).toBeDisabled();
    const restored = writeReply(fresh, restore);
    await confirm(fresh).click();
    expect((await restored).ok()).toBe(true);
    await expect(result(fresh)).toBeVisible();
    expectPlanRows(await readPlan(page.request), after.items);
    expect(await readLog(page.request)).toEqual([]);
    const added = (await library(page.request)).filter(({ id }) => id !== after.id);
    expect(added).toHaveLength(1);
    expectPlanRows(plan, (await detail(page.request, added[0].id)).items);
    expect(writes).toEqual([save]);
  });

  guardedTest.describe('with rows left out', () => {
    guardedTest.use({ consoleAllowlist: { expected: [
      REAL_REFUSAL,
      ...backupFailureDiagnostics('POST', '/api/backups/[0-9]+/restore', 400, 'Error restoring backup', PARTLY_REFUSED_MESSAGE).expected,
    ] } });

    /** A backup with one row that cannot be restored, one retired exercise and one good row. */
    async function partlyRefusedBackup(request: APIRequestContext, name: string) {
      await setPlan(request, [backupRow('Bench Press', 71)]);
      const backup = await makeSnapshot(request, name, `Backup acceptance fixture ${randomUUID()}`);
      return shapeLegacySnapshot(request, backup, 'refused-with-rest');
    }

    /** The first attempt names the row that cannot be restored. Confirm then means Restore the rest. */
    async function reachRestoreTheRest(tab: Page, backup: Backup) {
      await openSettled(tab, ROUTES.BACKUP);
      await selectBackup(tab, backup);
      await launchAction(tab, 'restore', backup);
      const refusal = writeReply(tab, 'POST ' + restorePath(backup.id));
      await confirm(tab).click();
      expect((await refusal).status()).toBe(400);
      await expectRefusedState(tab, backup.name, RESTORE_REST_NOTE);
    }

    guardedTest('an old Restore the rest is refused and the new plan and log stay', async ({ page }) => {
      await startEmpty(page.request);
      const before = await partlyRefusedBackup(page.request, 'Partly Refused Program');
      const leftOut = { leave_out_item_ids: [inspectLegacySnapshot(before).items[0].id] };
      await missEraseNotice(page);
      await reachRestoreTheRest(page, before);

      await eraseInAnotherTab(page);
      const after = await partlyRefusedBackup(page.request, 'Partly refused after reset');
      expect(after.id, 'the old request names a backup and a row of the new library').toBe(before.id);
      expect(inspectLegacySnapshot(after).items[0].id).toBe(leftOut.leave_out_item_ids[0]);
      const { plan, log } = await setPlanAndLog(page.request, [backupRow('Bench Press', 101)]);
      const writes = pinnedWrites(page);
      const bodies = observeWrites(page);
      const write = 'POST ' + restorePath(before.id);

      await expectRefused(page, write, () => confirm(page).click());
      await checkWarning(page);
      expect(bodies.map(({ body }) => body)).toEqual([leftOut]);
      await expect(result(page)).toBeHidden();
      expect(await readPlan(page.request)).toEqual(plan);
      expect(await readLog(page.request)).toEqual(log);
      expect(await detail(page.request, after.id)).toEqual(after);
      await refreshFromWarning(page);

      const fresh = await page.context().newPage();
      await reachRestoreTheRest(fresh, after);
      const restored = writeReply(fresh, write);
      await confirm(fresh).click();
      const response = await restored;
      expect(response.ok()).toBe(true);
      expect(response.request().postDataJSON()).toEqual(leftOut);
      await expect(result(fresh)).toBeVisible();
      expectPlanRows(await readPlan(page.request), after.items.filter(item => item.exercise === 'Dumbbell Bench Press'));
      expect(await readLog(page.request)).toEqual([]);
      expect(writes).toEqual([write]);
    });
  });

  guardedTest('without an erase, an open Delete confirmation still works beside another tab', async ({ page }) => {
    const before = await openOldBackup(page);
    await launchAction(page, 'delete', before);
    const other = await saveBackup(await page.context().newPage(), 'Saved in the other tab');
    expect(other.id).not.toBe(before.id);

    const deleted = writeReply(page, 'DELETE ' + backupPath(before.id));
    await confirm(page).click();
    expect((await deleted).ok()).toBe(true);
    await expect(record(page, before.id)).toHaveCount(0);
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    expect((await library(page.request)).map(({ id }) => id)).toEqual([other.id]);
  });
});

guardedTest('program restore keeps the settings chosen after the snapshot', async ({ page, request }) => {
  await setPlan(request, [backupRow('Bench Press', 80)]);
  const snapshot = await makeSnapshot(request, 'Configuration ' + randomUUID(), 'Settings stay independent');
  try {
    await setConfiguration(request);
    await setPlan(request, []);
    await apiData(request, 'POST', restorePath(snapshot.id), {});
    expect(await readPlan(request)).toMatchObject([{ exercise: 'Bench Press', weight: 80 }]);
    await expectConfiguration(page);
  } finally {
    await setConfiguration(request, true);
    await apiData(request, 'DELETE', backupPath(snapshot.id));
  }
});

test.describe('Backup Center Entry Points', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('backup center link is visible next to clear plan and targets the browse intent', async ({ page }) => {
    await moreButton(page).click();
    const programActions = page.getByRole('menu', { name: 'More' });
    const libraryBtn = page.locator('#load-program-btn');

    await expect(programActions.locator('#save-program-btn')).toHaveCount(0);
    await expect(programActions.getByRole('menuitem')).toHaveText([
      'Export All Tables', 'Backup Center', 'Generate Starter Plan', 'Clear Plan',
    ]);
    await expect(libraryBtn).toBeVisible();
    await expect(libraryBtn).toContainText('Backup Center');
    await expect(libraryBtn).toHaveAttribute('href', '/backup?intent=browse');
  });

  test('backup center link lands on the browse pane', async ({ page }) => {
    await moreButton(page).click();
    await page.locator('#load-program-btn').click();
    await waitForPageReady(page);
    await expect(page).toHaveURL(/\/backup\?intent=browse/);
    await expect(page.locator('#backup-search')).toBeFocused();
    await expect(page.locator('#backup-library-panel')).toHaveClass(/is-targeted/);
  });
});

test.describe('Backup Center Page', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.request.post('/clear_workout_plan', { failOnStatusCode: false });
    const seedResponse = await page.request.post('/add_exercise', {
      data: {
        routine: 'GYM - Full Body - Workout A',
        exercise: 'Bench Press',
        sets: 3,
        min_rep_range: 6,
        max_rep_range: 8,
        weight: 100,
      },
    });
    expect(seedResponse.ok()).toBeTruthy();
    await page.goto(ROUTES.BACKUP);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }) => {
    consoleErrors.assertNoErrors();
  });

  test('dedicated backup center page renders', async ({ page }) => {
    await expect(page.locator(SELECTORS.PAGE_BACKUP)).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Backup Center' })).toBeVisible();
    await expect(page.locator('#backup-center-save-form')).toBeVisible();
    await expect(page.locator('#backup-center-list')).toBeVisible();
    await page.evaluate(() => localStorage.setItem('darkMode', 'true'));
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    const bodyInk = await page.locator('body').evaluate(el => getComputedStyle(el).color);
    for (const field of ['backup-center-name', 'backup-center-note']) {
      await expect(page.locator(`label[for="${field}"]`)).toHaveCSS('color', bodyInk);
    }
  });

  test('backup center requires a backup name', async ({ page }) => {
    await page.locator('#backup-center-name').fill('');
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, 'Please enter a name for the backup.');
    await expect(page.locator('#backup-center-name')).toBeFocused();
  });

  test('can create a backup from the dedicated page', async ({ page }) => {
    const backupName = `Backup Center E2E ${Date.now()}`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-note').fill('Created from the dedicated backup center.');
    await page.locator('#backup-center-save-submit').click();

    await expectToast(page, backupName);
    await page.locator('#backup-search').fill(backupName);
    await expect(page.locator('#backup-center-list')).toContainText(backupName);
  });

  test('restore and delete actions use inline confirmation on the detail pane', async ({ page }) => {
    const backupName = `Backup Action E2E ${Date.now()}`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    await page.locator('#backup-search').fill(backupName);

    const record = page.locator('[data-role="backup-record"]').filter({ hasText: backupName }).first();
    await expect(record).toBeVisible();
    await record.click();

    await expect(page.locator('#backup-detail-name')).toContainText(backupName);

    await page.locator('#backup-detail-restore').click();
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-action-title')).toContainText('Confirm restore');
    await expect(page.locator('#confirmRestoreModal')).toHaveCount(0);

    await page.locator('#backup-action-cancel').click();
    await expect(page.locator('#backup-action-confirm')).not.toBeVisible();

    await page.locator('#backup-detail-delete').click();
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-action-title')).toContainText('Confirm delete');
    await expect(page.locator('#confirmDeleteModal')).toHaveCount(0);
  });

  test('restore confirmation mentions logged sessions and offers a save-first snapshot', async ({ page }) => {
    const backupName = `Restore Copy E2E ${Date.now()}`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    await page.locator('#backup-search').fill(backupName);
    await page.locator('[data-role="backup-record"]').filter({ hasText: backupName }).first().click();

    await page.locator('#backup-detail-restore').click();

    await expect(page.locator('#backup-action-text')).toContainText('logged sessions will be cleared');
    await expect(page.locator('#backup-restore-save-first')).toBeVisible();

    await page.locator('#backup-action-cancel').click();
    await expect(page.locator('#backup-action-confirm')).not.toBeVisible();
  });

  test.describe('in a time zone behind UTC', () => {
    // The config pins the browser to UTC, where a UTC stamp looks local; a zone behind UTC
    // exposes it (#820).
    test.use({ timezoneId: 'America/Los_Angeles' });

    test('save-first snapshot creates a pre-restore backup before restore', async ({ page }) => {
      const backupName = `Save First E2E ${Date.now()}`;

      await page.locator('#backup-center-name').fill(backupName);
      await page.locator('#backup-center-save-submit').click();
      await expectToast(page, backupName);

      await page.locator('#backup-search').fill(backupName);
      await page.locator('[data-role="backup-record"]').filter({ hasText: backupName }).first().click();

      await page.locator('#backup-detail-restore').click();
      await page.clock.setFixedTime(new Date('2026-01-02T03:04:05Z'));
      await page.locator('#backup-restore-save-first').click();

      const snapshotName = 'Pre-restore snapshot (2026-01-01 19:04:05)';
      await expectToast(page, `Current plan saved as "${snapshotName}".`);
      await page.locator('#backup-search').fill(snapshotName);
      await expect(page.locator('#backup-center-list')).toContainText(snapshotName);
    });
  });

  // The injected envelopes in these cases exercise the result rendering and reason lists.
  test('restore renders a warning inline result panel when nothing can be restored', async ({ page }) => {
    const backupName = `Restore Result E2E ${Date.now()}`;
    const message = `Nothing was restored from '${backupName}'. Skipped 1 row (1 missing from the catalog). Your current plan and workout log were cleared.`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    const backupId = await openRestoreFor(page, backupName);
    await page.route(url => url.pathname === restorePath(backupId), async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          message,
          data: {
            backup_id: backupId,
            backup_name: backupName,
            restored_count: 0,
            skipped: ['Missing from catalog'],
            invalid: [],
          },
        }),
      });
    });
    await page.locator('#backup-action-confirm-btn').click();

    await expect(page.locator('#backup-restore-result')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('#backup-restore-result')).toHaveClass(/is-warning/);
    await expect(page.locator('#backup-restore-result-title')).toHaveText(message);
    await expect(page.locator('#backup-restore-result-list li')).toHaveCount(1);
  });

  test('restore with missing exercises shows skipped names inline', async ({ page }) => {
    const backupName = `Partial Restore E2E ${Date.now()}`;
    const message = `Restored 3 exercises from '${backupName}'. Skipped 2 rows (2 missing from the catalog).`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    const backupId = await openRestoreFor(page, backupName);
    await page.route(url => url.pathname === restorePath(backupId), async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          message,
          data: {
            backup_id: backupId,
            backup_name: backupName,
            restored_count: 3,
            skipped: ['Missing Exercise A', 'Missing Exercise B'],
            invalid: [],
          },
        }),
      });
    });
    await page.locator('#backup-action-confirm-btn').click();

    await expect(page.locator('#backup-restore-result')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('#backup-restore-result')).not.toHaveClass(/is-warning/);
    await expect(page.locator('#backup-restore-result-title')).toHaveText(message);
    await expect(page.locator('#backup-restore-result-list li')).toHaveCount(2);
    await expect(page.locator('#backup-restore-result-list li').nth(0)).toContainText('Missing Exercise A');
    await expect(page.locator('#backup-restore-result-list li').nth(1)).toContainText('Missing Exercise B');
  });

  test('restore with invalid rows names the routine, exercise and reason', async ({ page }) => {
    const backupName = `Invalid Restore E2E ${Date.now()}`;
    const message = `Restored 2 exercises from '${backupName}'. Skipped 1 row (1 with invalid values).`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    const backupId = await openRestoreFor(page, backupName);
    await page.route(url => url.pathname === restorePath(backupId), async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          status: 'success',
          message,
          data: {
            backup_id: backupId,
            backup_name: backupName,
            restored_count: 2,
            skipped: [],
            invalid: [
              {
                routine: 'GYM - Full Body - Workout A',
                exercise: 'Incline Press',
                reason: 'Minimum reps must be a finite number.',
              },
            ],
          },
        }),
      });
    });
    await page.locator('#backup-action-confirm-btn').click();

    await expect(page.locator('#backup-restore-result')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('#backup-restore-result-title')).toHaveText(message);

    const item = page.locator('#backup-restore-result-list li');
    await expect(item).toHaveCount(1);
    await expect(item).toContainText('Incline Press');
    await expect(item).toContainText('GYM - Full Body - Workout A');
    await expect(item).toContainText('Minimum reps must be a finite number.');
  });

  for (const [description, restoredCount] of [
    ['after a partial restore', 1],
    ['when every row is skipped', 0],
  ] as const) {
    test(`restore shows exact skip counts and reasons ${description}`, async ({ page }) => {
      const backupName = `Mixed Restore ${restoredCount} E2E ${Date.now()}`;
      const outcome = restoredCount === 1
        ? `Restored 1 exercise from '${backupName}'.`
        : `Nothing was restored from '${backupName}'.`;
      const skips = 'Skipped 3 rows (2 missing from the catalog, 1 with invalid values).';
      const message = restoredCount === 1
        ? `${outcome} ${skips}`
        : `${outcome} ${skips} Your current plan and workout log were cleared.`;

      await page.locator('#backup-center-name').fill(backupName);
      await page.locator('#backup-center-save-submit').click();
      await expectToast(page, backupName);

      const backupId = await openRestoreFor(page, backupName);
      await page.route(url => url.pathname === restorePath(backupId), async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            ok: true,
            status: 'success',
            message,
            data: {
              backup_id: backupId,
              backup_name: backupName,
              restored_count: restoredCount,
              // Two rows shared this retired exercise name. The API lists it once.
              skipped: ['Retired Exercise'],
              invalid: [
                {
                  routine: 'GYM - Full Body - Workout A',
                  exercise: 'Incline Press',
                  reason: 'Sets must be at least 1.',
                },
              ],
            },
          }),
        });
      });
      await page.locator('#backup-action-confirm-btn').click();

      const panel = page.locator('#backup-restore-result');
      await expect(panel).toBeVisible();
      if (restoredCount === 0) {
        await expect(panel).toHaveClass(/is-warning/);
      } else {
        await expect(panel).not.toHaveClass(/is-warning/);
      }
      await expect(page.locator('#backup-restore-result-title')).toHaveText(message);
      await expectToast(page, message);
      await expect(page.locator(SELECTORS.TOAST_BODY)).toHaveText(message);

      const groups = page.locator('#backup-restore-result-list > li');
      await expect(groups).toHaveCount(2);
      await expect(groups.nth(0)).toContainText('Missing from the catalog');
      await expect(groups.nth(0).locator('ul > li')).toHaveText(['Retired Exercise']);
      await expect(groups.nth(1)).toContainText('Invalid values');
      await expect(groups.nth(1).locator('ul > li')).toHaveText([
        'Incline Press (GYM - Full Body - Workout A) - Sets must be at least 1.',
      ]);
    });
  }

  test('sort by Name A-Z reorders the library', async ({ page }) => {
    const zebra = `Zebra ${Date.now()}`;
    const apple = `Apple ${Date.now()}`;
    const mango = `Mango ${Date.now()}`;

    await page.request.post('/api/backups', { data: { name: zebra } });
    await page.request.post('/api/backups', { data: { name: apple } });
    await page.request.post('/api/backups', { data: { name: mango } });

    await page.reload();
    await waitForPageReady(page);

    await page.locator('#backup-sort').selectOption('name-asc');

    const backupNames = page.locator('[data-role="backup-record"] .backup-record-name');
    const names = await backupNames.allTextContents();
    const appleIndex = names.indexOf(apple);
    const mangoIndex = names.indexOf(mango);
    const zebraIndex = names.indexOf(zebra);

    expect(appleIndex).toBeGreaterThanOrEqual(0);
    expect(mangoIndex).toBeGreaterThanOrEqual(0);
    expect(zebraIndex).toBeGreaterThanOrEqual(0);
    expect(appleIndex).toBeLessThan(mangoIndex);
    expect(mangoIndex).toBeLessThan(zebraIndex);
  });

  test('sort preference persists across reload', async ({ page }) => {
    await page.locator('#backup-sort').selectOption('oldest');
    await page.reload();
    await waitForPageReady(page);

    await expect(page.locator('#backup-sort')).toHaveValue('oldest');
  });

  test('saving with zero active exercises shows a warning and requires re-confirm', async ({ page }) => {
    const backupName = `Empty Snapshot ${Date.now()}`;

    await page.request.post('/clear_workout_plan', { failOnStatusCode: false });
    await page.reload();
    await waitForPageReady(page);

    const beforeResponse = await page.request.get('/api/backups');
    const beforeData = await beforeResponse.json();
    const beforeCount = Array.isArray(beforeData.data) ? beforeData.data.length : 0;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();

    await expect(page.locator('#backup-save-empty-warning')).toBeVisible();
    await expect(page.locator('#backup-center-save-submit')).toBeEnabled();

    const afterFirstResponse = await page.request.get('/api/backups');
    const afterFirstData = await afterFirstResponse.json();
    const afterFirstCount = Array.isArray(afterFirstData.data) ? afterFirstData.data.length : 0;
    expect(afterFirstCount).toBe(beforeCount);

    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    await page.locator('#backup-search').fill(backupName);
    await expect(page.locator('#backup-center-list')).toContainText(backupName);
    await expect(page.locator('#backup-save-empty-warning')).toBeHidden();
  });

  test('multi-line note renders with preserved line breaks', async ({ page }) => {
    const backupName = `Line Break Note ${Date.now()}`;
    const note = 'Line 1\nLine 2';

    await page.request.post('/api/backups', {
      data: {
        name: backupName,
        note,
      },
    });

    await page.reload();
    await waitForPageReady(page);
    await page.locator('#backup-search').fill(backupName);
    await page.locator('[data-role="backup-record"]').filter({ hasText: backupName }).first().click();

    await expect(page.locator('#backup-detail-note')).toBeVisible();
    await expect(page.locator('#backup-detail-note')).toHaveJSProperty('textContent', note);
    await expect(page.locator('#backup-detail-note')).toHaveCSS('white-space', 'pre-wrap');
  });

  test('rename backup from detail panel persists on reload', async ({ page }) => {
    const backupName = `Rename E2E ${Date.now()}`;
    const renamedBackupName = `${backupName} After`;

    await page.locator('#backup-center-name').fill(backupName);
    await page.locator('#backup-center-save-submit').click();
    await expectToast(page, backupName);

    await page.locator('#backup-search').fill(backupName);
    await page.locator('[data-role="backup-record"]').filter({ hasText: backupName }).first().click();

    await page.locator('#backup-detail-edit-name').click();
    await page.locator('#backup-detail-name-input').fill(renamedBackupName);
    await page.locator('#backup-detail-name-save').click();
    await expectToast(page, 'Backup renamed successfully.');

    await page.reload();
    await waitForPageReady(page);
    await page.locator('#backup-search').fill(renamedBackupName);

    const renamedRecord = page.locator('[data-role="backup-record"]').filter({ hasText: renamedBackupName }).first();
    await expect(renamedRecord).toBeVisible();
    await expect(page.locator('#backup-center-list')).toContainText(renamedBackupName);
  });
});

test.describe('Program Backup API Integration', () => {
  async function createBackup(request: APIRequestContext, label: string) {
    const name = `${label} ${randomUUID()}`;
    const response = await request.post(backupApi, { data: { name } });
    expect(response.status()).toBe(200);
    const payload = await response.json();
    expect(payload).toMatchObject({ ok: true, status: 'success', data: { name } });
    const id: number = payload.data.id;
    expect(Number.isInteger(id) && id > 0, `a positive integer id, not ${id}`).toBe(true);
    return { id, name };
  }

  async function expectReadable(request: APIRequestContext, backup: { id: number; name: string }) {
    const response = await request.get(backupPath(backup.id));
    expect(response.status()).toBe(200);
    const payload = await response.json();
    expect(payload).toMatchObject({ ok: true, status: 'success', data: backup });
    expect(Array.isArray(payload.data.items), 'items is an array').toBe(true);
  }

  test('GET /api/backups returns list', async ({ request }) => {
    const response = await request.get('/api/backups');
    expect(response.ok()).toBeTruthy();
    
    const data = await response.json();
    expect(data.ok === true || data.status === 'success' || data.success === true).toBeTruthy();
    expect(data).toHaveProperty('data');
    expect(Array.isArray(data.data)).toBe(true);
  });

  test('POST /api/backups creates backup', async ({ request }) => {
    const response = await request.post('/api/backups', {
      data: {
        name: 'API Test Backup ' + Date.now(),
        note: 'Created via E2E test'
      }
    });
    
    expect(response.ok()).toBeTruthy();
    
    const data = await response.json();
    expect(data.ok === true || data.status === 'success' || data.success === true).toBeTruthy();
    expect(data.data).toHaveProperty('id');
    expect(data.data).toHaveProperty('name');
  });

  test('POST /api/backups requires name', async ({ request }) => {
    const response = await request.post('/api/backups', {
      data: { note: 'No name provided' }
    });
    
    expect(response.ok()).toBeFalsy();
    expect(response.status()).toBe(400);
  });

  test('GET /api/backups/:id returns backup details', async ({ request }) => {
    const created = await createBackup(request, 'Detail Test');
    try {
      await expectReadable(request, created);
    } finally {
      await request.delete(backupPath(created.id));
    }
  });

  test('DELETE /api/backups/:id deletes backup', async ({ request }) => {
    const kept = await createBackup(request, 'Keep Test');
    try {
      const doomed = await createBackup(request, 'Delete Test');
      expect(doomed.id).not.toBe(kept.id);
      await expectReadable(request, doomed);

      const deleteResponse = await request.delete(backupPath(doomed.id));
      expect(deleteResponse.status()).toBe(200);
      expect(await deleteResponse.json()).toMatchObject({ ok: true, status: 'success' });

      const goneResponse = await request.get(backupPath(doomed.id));
      expect(goneResponse.status(), 'the deleted backup is gone').toBe(404);
      expect(await goneResponse.json()).toMatchObject({ ok: false, error: { code: 'NOT_FOUND' } });
      await expectReadable(request, kept);
    } finally {
      await request.delete(backupPath(kept.id));
    }
  });
});

declare global {
  interface Window {
    /** Panel-visibility transition log, installed by the save-first continuity arms. */
    __u2?: boolean[];
  }
}

const SNAPSHOT_COVERAGE_NOTE =
  'Saves the current workout plan only — logged sessions are not included in this snapshot.';
const RESTORE_TARGET_GONE_WARNING =
  'The backup you were restoring is no longer available. Please choose it again.';
/**
 * Arms that force a failed request, keyed by title prefix, with the one diagnostic
 * program-backup.js logs for that failure by design. Every other arm tolerates nothing.
 */
const TOLERATED_CONSOLE_DIAGNOSTIC_BY_ARM: Record<string, string> = {
  'u10 ': 'Error creating backup:',
  'u12 ': 'Error restoring backup:',
  'u13 ': 'Error restoring backup:',
  'u14 ': 'Error restoring backup:',
  'u15 ': 'Error restoring backup:',
};
/** The server's refusal message for the `refused` fixture (#567); the toast shows it verbatim. */
const RESTORE_REFUSED_MESSAGE =
  "Backup 'Refused Program' was not restored. Your current plan and workout log were " +
  'preserved; nothing was changed. 1 row(s) hold execution settings that cannot be restored: ' +
  'GYM - Full Body - Workout A / Bench Press: execution style "tabata" is not recognized. ' +
  'The backup itself was left unchanged; it cannot be restored in full until these values are corrected.';
const TABATA_REFUSED_ROW = 'GYM - Full Body - Workout A / Bench Press: execution style "tabata" is not recognized';
const actionTitle = (page: Page) => page.locator('#backup-action-title');
const actionText = (page: Page) => page.locator('#backup-action-text');
const refusedList = (page: Page) => page.locator('#backup-action-refused-list');
const refusedNote = (page: Page) => page.locator('#backup-action-refused-note');
const RESTORE_REST_NOTE =
  'Restore the rest to replace the current workout plan and clear all logged sessions, leaving these rows out.';
const NOTHING_ELSE_NOTE = 'Nothing else in this backup can be restored.';

/**
 * The refused panel for a refusal of the one tabata row. The note says whether anything else
 * can be restored, and the confirm button is offered as "Restore the rest" exactly then.
 */
async function expectRefusedState(
  page: Page,
  name: string,
  note: typeof RESTORE_REST_NOTE | typeof NOTHING_ELSE_NOTE,
): Promise<void> {
  await expect(panel(page)).toBeVisible();
  await expect(actionTitle(page)).toHaveText('Restore refused');
  await expect(actionText(page)).toHaveText(
    `1 row(s) of "${name}" hold execution settings that cannot be restored:`,
  );
  await expect(refusedList(page)).toBeVisible();
  await expect(refusedList(page).locator('li')).toHaveText([TABATA_REFUSED_ROW]);
  await expect(refusedNote(page)).toHaveText(note);
  if (note === RESTORE_REST_NOTE) {
    await expect(confirm(page)).toBeVisible();
    await expect(confirm(page)).toHaveText(/^\s*Restore the rest\s*$/);
    await expect(confirm(page)).toBeEnabled();
  } else {
    await expect(confirm(page)).toBeHidden();
  }
  await expect(cancel(page)).toBeEnabled();
}

async function saveBackupFromForm(page: Page, backupName: string): Promise<void> {
  await page.locator('#backup-center-name').fill(backupName);
  await page.locator('#backup-center-save-submit').click();
  await expectToast(page, backupName);
}

/** Search, select, and open the restore confirmation. Returns the selected record's id. */
async function openRestoreFor(page: Page, backupName: string, searchTerm?: string): Promise<number> {
  await page.locator('#backup-search').fill(searchTerm ?? backupName);
  await page.locator('[data-role="backup-record"]').filter({ hasText: backupName }).first().click();
  await expect(page.locator('#backup-detail-name')).toContainText(backupName);

  await page.locator('#backup-detail-restore').click();
  await expect(page.locator('#backup-action-confirm')).toBeVisible();

  const id = await page
    .locator('[data-role="backup-record"].is-selected')
    .first()
    .getAttribute('data-backup-id');
  return Number(id);
}

/**
 * Record every `#backup-action-confirm[hidden]` **transition** into `window.__u2`.
 *
 * The oracle is the ordering, not a state sample: `expectToast` resolves two round
 * trips before the refresh tears the panel down, so a sample taken there reads the
 * pre-teardown panel and passes on a mutant that never re-asserts.
 *
 * The live property is compared against the last recorded value rather than read off
 * `record.oldValue`. Assigning `hidden = true` to an already-hidden panel still queues
 * a mutation record, and `clearPendingAction()` does exactly that on the blocked paths
 * — an `oldValue`-derived oracle decodes that no-op as a re-assert and reports a false
 * positive.
 */
async function installPanelTransitionOracle(page: Page): Promise<void> {
  await page.evaluate(() => {
    const panel = document.getElementById('backup-action-confirm');
    if (!panel) throw new Error('#backup-action-confirm is missing');
    window.__u2 = [];
    let last = panel.hidden === true;
    new MutationObserver(() => {
      const nowHidden = panel.hidden === true;
      if (nowHidden === last) return;
      last = nowHidden;
      window.__u2?.push(last);
    }).observe(panel, { attributes: true, attributeFilter: ['hidden'] });
  });
}

async function saveFirstAndAwaitReassert(page: Page): Promise<void> {
  await installPanelTransitionOracle(page);
  await page.locator('#backup-restore-save-first').click();
  await page.waitForFunction(() => (window.__u2?.length ?? 0) >= 2, undefined, { timeout: 15000 });
}

/** Answer every `POST /api/backups/<id>/restore` with a 500 envelope. */
async function failRestorePost(page: Page): Promise<void> {
  await page.route('**/api/backups/*/restore', async (route) => {
    await route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({
        ok: false,
        status: 'error',
        error: { code: 'SERVER_ERROR', message: 'Restore failed' },
      }),
    });
  });
}

/** Answer every `POST /api/backups/<id>/restore` with the 400 refusal envelope (#567). */
async function refuseRestorePost(page: Page): Promise<void> {
  await page.route('**/api/backups/*/restore', async (route) => {
    await route.fulfill({
      status: 400,
      contentType: 'application/json',
      body: JSON.stringify({
        ok: false,
        status: 'error',
        message: RESTORE_REFUSED_MESSAGE,
        error: {
          code: 'VALIDATION_ERROR',
          message: RESTORE_REFUSED_MESSAGE,
          requestId: 'e2e-restore-refused',
          reason: 'RESTORE_REFUSED',
          rows: [
            {
              routine: 'GYM - Full Body - Workout A',
              exercise: 'Bench Press',
              field: 'execution_style',
              value: 'tabata',
              problem: 'execution style "tabata" is not recognized',
            },
          ],
        },
      }),
    });
  });
}

test.describe('Backup Center save-first confirmation continuity', () => {
  test.beforeEach(async ({ page, consoleErrors }) => {
    consoleErrors.startCollecting();
    await page.request.post('/clear_workout_plan', { failOnStatusCode: false });
    const seedResponse = await page.request.post('/add_exercise', {
      data: {
        routine: 'GYM - Full Body - Workout A',
        exercise: 'Bench Press',
        sets: 3,
        min_rep_range: 6,
        max_rep_range: 8,
        weight: 100,
      },
    });
    expect(seedResponse.ok()).toBeTruthy();
    await page.goto(ROUTES.BACKUP);
    await waitForPageReady(page);
  });

  test.afterEach(async ({ consoleErrors }, testInfo) => {
    const arm = Object.keys(TOLERATED_CONSOLE_DIAGNOSTIC_BY_ARM).find((prefix) =>
      testInfo.title.startsWith(prefix),
    );
    if (!arm) {
      consoleErrors.assertNoErrors();
      return;
    }
    for (const entry of consoleErrors.errors) {
      expect(
        entry,
        `${arm.trim()} tolerates exactly its own deliberate failure; anything else is a real console error`,
      ).toContain(TOLERATED_CONSOLE_DIAGNOSTIC_BY_ARM[arm]);
    }
  });

  test('u1 save-first tears the confirmation down and then re-asserts it', async ({ page }) => {
    const backupName = `U2 Reassert ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await saveFirstAndAwaitReassert(page);

    expect(await page.evaluate(() => window.__u2)).toEqual([true, false]);

    await expect(page.locator('#backup-action-title')).toContainText('Confirm restore');
    await expect(page.locator('#backup-action-text')).toContainText('logged sessions will be cleared');
    await expect(page.locator('#backup-action-confirm-btn')).toContainText('Confirm Restore');
    await expect(page.locator('#backup-action-snapshot-note')).toHaveText(SNAPSHOT_COVERAGE_NOTE);
    await expect(page.locator('#backup-action-confirm-btn')).toBeEnabled();
    await expect(page.locator('#backup-restore-save-first')).toBeDisabled();
    await expect(page.locator('#backup-restore-save-first')).toContainText('Current plan saved');
  });

  test('u2 the re-asserted confirmation still executes the original restore', async ({ page }) => {
    const backupName = `U2 Confirm ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await saveFirstAndAwaitReassert(page);

    await page.locator('#backup-action-confirm-btn').click();

    await expectToast(page, 'Restored');
    await expect(page.locator('#backup-restore-result')).toBeVisible();
  });

  test('u3 Cancel still clears the re-asserted confirmation', async ({ page }) => {
    const backupName = `U2 Cancel ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await saveFirstAndAwaitReassert(page);

    await expect(page.locator('#backup-action-cancel')).toBeEnabled();
    await page.locator('#backup-action-cancel').click();

    await expect(page.locator('#backup-action-confirm')).toBeHidden();
  });

  test('u4 changing the sort order clears a pending restore and keeps the selection', async ({ page }) => {
    const backupName = `U2 Sort ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    const selectedId = await openRestoreFor(page, backupName);

    await page.locator('#backup-sort').selectOption('name-asc');

    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await expect(page.locator('[data-role="backup-record"].is-selected')).toHaveAttribute(
      'data-backup-id',
      String(selectedId),
    );
  });

  test('u5 a matching type filter clears a pending restore and keeps the selection', async ({ page }) => {
    const backupName = `U2 Filter ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    const selectedId = await openRestoreFor(page, backupName);

    await page.locator('.backup-filter-btn[data-filter="manual"]').click();

    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await expect(page.locator('[data-role="backup-record"].is-selected')).toHaveAttribute(
      'data-backup-id',
      String(selectedId),
    );
  });

  test('u6 a matching search clears a pending restore and keeps the selection', async ({ page }) => {
    const stamp = Date.now();
    const backupName = `U2 Search ${stamp}`;
    await saveBackupFromForm(page, backupName);
    const selectedId = await openRestoreFor(page, backupName);

    await page.locator('#backup-search').fill(String(stamp));

    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await expect(page.locator('[data-role="backup-record"].is-selected')).toHaveAttribute(
      'data-backup-id',
      String(selectedId),
    );
  });

  test('u7 a mid-flight selection change blocks the re-assert', async ({ page }) => {
    const stamp = Date.now();
    const target = `U2 Flight A ${stamp}`;
    const other = `U2 Flight B ${stamp}`;
    await saveBackupFromForm(page, target);
    await saveBackupFromForm(page, other);

    await openRestoreFor(page, target, `U2 Flight`);
    const otherRecord = page.locator('[data-role="backup-record"]').filter({ hasText: other }).first();
    await expect(otherRecord).toBeVisible();

    const hold = await holdBackupResponse(page, 'POST', backupApi);
    await installPanelTransitionOracle(page);
    try {
      await page.locator('#backup-restore-save-first').click();
      await hold.waitUntilHeld();
      await otherRecord.click({ timeout: 4000 });
      await expect(page.locator('#backup-detail-name')).toHaveText(other);
      await hold.settle();
      await awaitBackupUi(page);
    } finally {
      hold.release();
    }

    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await expect(page.locator('#backup-detail-name')).toHaveText(other);
    await expect.poll(() => page.evaluate(() => window.__u2)).toEqual([true]);
  });

  test('u8 a mid-flight Cancel blocks the re-assert', async ({ page }) => {
    const backupName = `U2 Cancel Flight ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);

    const hold = await holdBackupResponse(page, 'POST', backupApi);
    await installPanelTransitionOracle(page);
    try {
      await page.locator('#backup-restore-save-first').click();
      await hold.waitUntilHeld();
      await page.locator('#backup-action-cancel').click({ timeout: 4000 });
      await expect(page.locator('#backup-action-confirm')).toBeHidden();
      await hold.settle();
      await awaitBackupUi(page);
    } finally {
      hold.release();
    }

    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await expect.poll(() => page.evaluate(() => window.__u2)).toEqual([true]);
  });

  test('u9 a vanished restore target is not re-asserted and says so', async ({ page }) => {
    const stamp = Date.now();
    const target = `U2 Vanish ${stamp}`;
    const survivor = `U2 Survivor ${stamp}`;
    await saveBackupFromForm(page, survivor);
    await saveBackupFromForm(page, target);

    const targetId = await openRestoreFor(page, target);

    const post = await holdBackupResponse(page, 'POST', backupApi);
    let list: Awaited<ReturnType<typeof holdBackupResponse>> | undefined;
    try {
      await page.locator('#backup-restore-save-first').click();
      await post.waitUntilHeld();
      await apiData(page.request, 'DELETE', backupPath(targetId));
      expect((await page.request.get(backupPath(targetId))).status()).toBe(404);
      list = await holdBackupResponse(page, 'GET', backupApi);
      await post.settle();
      await list.waitUntilHeld();
      await expect(page.locator(SELECTORS.TOAST_BODY)).not.toContainText(RESTORE_TARGET_GONE_WARNING);
      await list.settle();
    } finally {
      post.release();
      list?.release();
    }
    await expectToast(page, RESTORE_TARGET_GONE_WARNING);
    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await expect(page.locator('#backup-detail-name')).not.toContainText(target);
  });

  test('u10 a failed snapshot leaves the confirmation and its buttons intact', async ({ page }) => {
    const backupName = `U2 Save Fail ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);

    await page.route('**/api/backups', async (route) => {
      if (route.request().method() !== 'POST') {
        await route.continue();
        return;
      }
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: false,
          status: 'error',
          error: { code: 'SERVER_ERROR', message: 'Snapshot failed' },
        }),
      });
    });

    await page.locator('#backup-restore-save-first').click();

    await expectToast(page, 'Failed to save current plan first');
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-restore-save-first')).toBeEnabled();
    await expect(page.locator('#backup-restore-save-first')).toContainText('Save current plan first');
    await expect(page.locator('#backup-action-confirm-btn')).toBeEnabled();
    await expect(page.locator('#backup-action-confirm-btn')).toContainText('Confirm Restore');
    await expect(page.locator('#backup-action-cancel')).toBeEnabled();
    await expect(page.locator('#backup-center-list')).toHaveCSS('pointer-events', 'auto');
  });

  test('u11 the re-asserted confirmation is announced and focus lands on Cancel', async ({ page }) => {
    const backupName = `U2 Announce ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await saveFirstAndAwaitReassert(page);

    await expect(page.locator('#backup-action-confirm')).toHaveAttribute('role', 'alert');
    await expect(page.locator('#backup-action-cancel')).toBeFocused();
  });

  test('u12 a failed restore after save-first keeps "Current plan saved" disabled', async ({ page }) => {
    const backupName = `U2 Restore Fail Saved ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await saveFirstAndAwaitReassert(page);

    let snapshotPosts = 0;
    page.on('request', (request) => {
      if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/backups') {
        snapshotPosts += 1;
      }
    });
    await failRestorePost(page);

    await page.locator('#backup-action-confirm-btn').click();

    await expectToast(page, 'Failed to restore backup');
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-action-confirm-btn')).toBeEnabled();
    await expect(page.locator('#backup-action-confirm-btn')).toContainText('Confirm Restore');
    await expect(page.locator('#backup-action-cancel')).toBeEnabled();
    await expect(page.locator('#backup-restore-save-first')).toBeDisabled();
    await expect(page.locator('#backup-restore-save-first')).toContainText('Current plan saved');

    // A disabled button dispatches no click, so a forced click must not reach the handler.
    await page.locator('#backup-restore-save-first').click({ force: true });

    // Accepted behaviour, unchanged: Cancel then reopen offers a fresh snapshot.
    await page.locator('#backup-action-cancel').click();
    await expect(page.locator('#backup-action-confirm')).toBeHidden();
    await page.locator('#backup-detail-restore').click();
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-restore-save-first')).toBeEnabled();
    await expect(page.locator('#backup-restore-save-first')).toContainText('Save current plan first');

    expect(snapshotPosts, 'a failed restore must not allow a second snapshot').toBe(0);
  });

  test('u13 a failed restore without save-first keeps "Save current plan first" enabled', async ({ page }) => {
    const backupName = `U2 Restore Fail Unsaved ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await failRestorePost(page);

    await page.locator('#backup-action-confirm-btn').click();

    await expectToast(page, 'Failed to restore backup');
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-action-confirm-btn')).toBeEnabled();
    await expect(page.locator('#backup-action-confirm-btn')).toContainText('Confirm Restore');
    await expect(page.locator('#backup-action-cancel')).toBeEnabled();
    await expect(page.locator('#backup-restore-save-first')).toBeEnabled();
    await expect(page.locator('#backup-restore-save-first')).toContainText('Save current plan first');
  });

  test('u14 a refused restore shows the server message and keeps it on screen past the 3 s default', async ({ page }) => {
    const backupName = `U2 Restore Refused ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    await refuseRestorePost(page);

    // Page time is driven by the test from here on, so "still there after 3 s" is asserted
    // without a hard wait. Installed before the click: the toast's hide timer is created
    // after it and is therefore a controlled one.
    await page.clock.install();

    await page.locator('#backup-action-confirm-btn').click();

    const toast = page.locator(SELECTORS.TOAST);
    const toastBody = page.locator(SELECTORS.TOAST_BODY);
    await expectToast(page, `Failed to restore backup: ${RESTORE_REFUSED_MESSAGE}`);
    await expect(toast).toHaveClass(/bg-danger/);

    // Nothing was restored, so no result panel; the confirmation stays usable.
    await expect(page.locator('#backup-restore-result')).toBeHidden();
    await expect(page.locator('#backup-action-confirm')).toBeVisible();
    await expect(page.locator('#backup-action-confirm-btn')).toBeEnabled();
    await expect(page.locator('#backup-action-confirm-btn')).toContainText('Confirm Restore');
    await expect(page.locator('#backup-action-cancel')).toBeEnabled();

    // A pointer resting on the toast pauses Bootstrap's hide timer and would keep any toast
    // on screen, so park it elsewhere before advancing time.
    await page.mouse.move(0, 0);

    // 5 s of page time covers the toast's show transition, the 3 s default lifetime and the
    // hide transition. A toast on the default duration is gone by now; the refusal names the
    // offending rows and must still be readable.
    await page.clock.runFor(5000);

    await expect(toast).toBeVisible();
    await expect(toastBody).toContainText(RESTORE_REFUSED_MESSAGE);
  });

  test('u15 Restore the rest follows a stale, a fresh and a nothing-to-restore answer, and focus never stays on the confirm button', async ({ page, request }) => {
    const backupName = `U2 Restore The Rest ${Date.now()}`;
    await saveBackupFromForm(page, backupName);
    await openRestoreFor(page, backupName);
    const planBefore = await readPlan(request);
    const logBefore = await readLog(request);

    const notRestored =
      `Backup '${backupName}' was not restored. Your current plan and workout log were preserved; nothing was changed.`;
    const tabataProblem = 'execution style "tabata" is not recognized';
    const timeCapProblem = 'time cap 60 is not used by the standard style';
    const timeCapRow = `${routine} / Bench Press: ${timeCapProblem}`;
    const refusal = (itemId: number, field: string, value: string, problem: string) => ({
      message:
        `${notRestored} 1 row(s) hold execution settings that cannot be restored: ${routine} / Bench Press: ` +
        `${problem}. The backup itself was left unchanged; it cannot be restored in full until these values are corrected.`,
      reason: 'RESTORE_REFUSED',
      rows: [{ routine, exercise: 'Bench Press', field, value, problem }],
      refused_item_ids: [itemId],
      restorable_count: 2,
    });
    const answers = [
      refusal(11, 'execution_style', 'tabata', tabataProblem),
      {
        message: `${notRestored} The backup no longer has rows that restore refuses, so confirm the restore again.`,
        reason: 'RESTORE_CONFIRMATION_STALE',
      },
      refusal(12, 'time_cap_seconds', '60', timeCapProblem),
      {
        message:
          `${notRestored} Every row that could be restored holds execution settings that cannot be restored, ` +
          'so leaving them out would restore nothing.',
        reason: 'NOTHING_TO_RESTORE',
      },
    ];
    const toastFor = (answer: number) => `Failed to restore backup: ${answers[answer].message}`;

    // Every restore POST is answered here, in order, so the plan and log are never touched.
    const bodies: unknown[] = [];
    await page.route('**/api/backups/*/restore', async (route) => {
      const error = answers[bodies.length];
      bodies.push(route.request().postDataJSON());
      await route.fulfill({
        status: error ? 400 : 500,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: false,
          status: 'error',
          message: error?.message ?? 'Unexpected restore request',
          error: error
            ? { code: 'VALIDATION_ERROR', requestId: `e2e-restore-${bodies.length}`, ...error }
            : { code: 'SERVER_ERROR', message: 'Unexpected restore request' },
        }),
      });
    });

    // (a) A keyboard Confirm is refused with one row and two restorable: Enter again must not
    // restore the rest, so focus leaves the confirm button.
    await confirm(page).focus();
    await expect(confirm(page)).toBeFocused();
    await page.keyboard.press('Enter');
    await expectToast(page, toastFor(0));
    await expectRefusedState(page, backupName, RESTORE_REST_NOTE);
    await expect(cancel(page)).toBeFocused();

    // (b) The backup no longer refuses anything: the ordinary confirmation returns.
    await confirm(page).click();
    await expectToast(page, toastFor(1));
    await expect(actionTitle(page)).toHaveText('Confirm restore');
    await expect(actionText(page)).toHaveText(
      `Restore "${backupName}"? The current workout plan and all logged sessions will be cleared.`,
    );
    await expect(refusedList(page)).toBeHidden();
    await expect(refusedList(page).locator('li')).toHaveCount(0);
    await expect(refusedNote(page)).toBeHidden();
    await expect(confirm(page)).toBeVisible();
    await expect(confirm(page)).toHaveText(/^\s*Confirm Restore\s*$/);
    await expect(cancel(page)).toBeFocused();

    // (c) The plain restore is refused again for a different row: only that row is listed.
    await confirm(page).click();
    await expectToast(page, toastFor(2));
    await expect(actionTitle(page)).toHaveText('Restore refused');
    await expect(refusedList(page).locator('li')).toHaveText([timeCapRow]);
    await expect(refusedNote(page)).toHaveText(RESTORE_REST_NOTE);
    await expect(confirm(page)).toBeVisible();
    await expect(confirm(page)).toHaveText(/^\s*Restore the rest\s*$/);
    await expect(cancel(page)).toBeFocused();

    // (d) Leaving that row out would restore nothing: Restore the rest is withdrawn.
    await confirm(page).click();
    await expectToast(page, toastFor(3));
    await expect(refusedNote(page)).toHaveText(NOTHING_ELSE_NOTE);
    await expect(confirm(page)).toBeHidden();
    await expect(refusedList(page).locator('li')).toHaveText([timeCapRow]);
    await expect(cancel(page)).toBeFocused();

    expect(bodies).toEqual([{}, { leave_out_item_ids: [11] }, {}, { leave_out_item_ids: [12] }]);
    await expect(page.locator('#backup-restore-result')).toBeHidden();
    expect(await readPlan(request)).toEqual(planBefore);
    expect(await readLog(request)).toEqual(logBefore);
  });
});

const backupDetailActions = [
  '#backup-detail-restore', '#backup-detail-delete', '#backup-detail-edit-name',
  '#backup-detail-edit-note', '#backup-restore-save-first', '#backup-action-confirm-btn',
];

function failureResponse(route: Route, message: string) {
  return route.fulfill({
    status: 503,
    json: { ok: false, status: 'error', error: { code: 'SERVER_ERROR', message } },
  });
}

guardedTest.describe('Backup acceptance · selection ownership', () => {
  for (const type of ['restore', 'delete'] as const) {
    guardedTest(`switching to a held same-name detail invalidates ${type} at open and submit`, async ({ page, request }) => {
      const { a, b, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      await blockUnexpectedBackupWrites(page);
      await launchAction(page, type, a);

      const bDetail = await holdBackupResponse(page, 'GET', backupPath(b.id));
      try {
        await record(page, b.id).click();
        await bDetail.waitUntilHeld();
        await expect(page.locator('[data-role="backup-record"].is-selected')).toHaveAttribute('data-backup-id', String(b.id));

        // Exercise the old confirmation's submission and every launcher independently while the new GET is held.
        await dispatchIfPresent(page, '#backup-action-confirm-btn', `#backup-detail-${type}`, '#backup-action-confirm-btn');
        await dispatchIfPresent(page, '#backup-detail-edit-name', '#backup-detail-edit-note', '#backup-restore-save-first');
        expect(writes).toEqual([]);
        await expect(page.locator('#backup-action-confirm')).toBeHidden();
        await expect(page.locator('#backup-detail-name-input, #backup-detail-note-input')).toHaveCount(0);
        await expectNoAvailableMutation(page);
        expect(await detail(request, a.id)).toEqual(a);
        expect(await detail(request, b.id)).toEqual(b);
      } finally {
        bDetail.release();
      }
    });
  }

  for (const destination of ['C first', 'no search matches', 'no filter matches'] as const) {
    guardedTest(`a held detail cannot publish after ${destination}`, async ({ page, request }) => {
      const { a, b, c, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      await blockUnexpectedBackupWrites(page);
      const held = await holdBackupResponse(page, 'GET', backupPath(b.id));
      try {
        await record(page, b.id).click();
        await held.waitUntilHeld();
        if (destination === 'C first') {
          await record(page, c.id).click();
          await expectDetail(page, c);
          await sort(page).focus();
        } else if (destination === 'no search matches') {
          await search(page).fill('No backup matches this acceptance search');
        } else {
          await filter(page, 'Auto').click();
        }
        if (destination !== 'C first') {
          await expect(records(page)).toHaveCount(0);
          await expectNoAvailableMutation(page);
        }

        await held.settle();
        await awaitBackupUi(page);
        if (destination === 'C first') {
          await expectDetail(page, c);
          await expect(sort(page)).toBeFocused();
        } else {
          await expect(records(page)).toHaveCount(0);
          await expect(page.locator('#backup-detail-name')).toBeHidden();
          await expectNoAvailableMutation(page);
          await expect(destination === 'no search matches' ? search(page) : filter(page, 'Auto')).toBeFocused();
          await dispatchIfPresent(page, ...backupDetailActions);
        }
        expect(writes).toEqual([]);
      } finally {
        held.release();
      }
    });
  }

  for (const field of ['name', 'note'] as const) {
    guardedTest(`the old ${field} editor cannot submit after selection and the current editor persists only its own change`, async ({ page, request }) => {
      const { a, b, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      const allowWrites = await blockUnexpectedBackupWrites(page);
      await page.locator(`#backup-detail-edit-${field}`).click();
      const input = page.locator(`#backup-detail-${field}-input`);
      await expect(input).toBeFocused();
      await input.fill('Do not persist this discarded edit');
      const obsoleteSave = await page.locator(`#backup-detail-${field}-save`).elementHandle();
      const held = await holdBackupResponse(page, 'GET', backupPath(b.id));
      try {
        await record(page, b.id).click();
        await held.waitUntilHeld();
        expect(obsoleteSave).not.toBeNull();
        await obsoleteSave!.dispatchEvent('click');
        expect(writes).toEqual([]);
        await expect(input).toBeHidden();
        await held.settle();
        await expectDetail(page, b);
      } finally {
        held.release();
      }

      allowWrites();
      await page.locator(`#backup-detail-edit-${field}`).click();
      await expect(input).toBeFocused();
      if (field === 'name') {
        await input.fill('  ');
        await input.press('Enter');
        await expectToast(page, /name is required/i);
        await expect(input).toBeFocused();
        expect(writes).toEqual([]);
      }
      const value = field === 'name' ? `${name} renamed` : 'Line 1\nLine 2';
      await input.fill(`  ${value}  `);
      const updated = waitForBackupResponse(page, 'PATCH', backupPath(b.id));
      if (field === 'name') await input.press('Enter');
      else await page.locator('#backup-detail-note-save').click();
      expect((await updated).ok()).toBe(true);
      await awaitBackupUi(page);
      expect(writes).toEqual([{ method: 'PATCH', path: backupPath(b.id), body: { [field]: value } }]);
      expect(await detail(request, a.id)).toEqual(a);
      expect(await detail(request, b.id)).toEqual({ ...b, [field]: value });
    });
  }
});

function backupFailureDiagnostics(method: string, path: string, status: 400 | 503, handler: string, message: string) {
  const requestId = '\\[req_[0-9a-z_]+\\]';
  // Chromium abbreviates long message properties in object previews.
  const previews = message.length > 100 ? [message, `${message.slice(0, 50)}…${message.slice(-49)}`] : [message];
  const escapedMessage = previews.map(preview => preview.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
  const code = status === 400 ? 'VALIDATION_ERROR' : 'SERVER_ERROR';
  const reason = 'The app reports the intentionally rejected Backup API operation.';
  return { expected: [
    { match: `Failed to load resource: the server responded with a status of ${status} (${status === 400 ? 'BAD REQUEST' : 'Service Unavailable'})`, reason },
    { match: new RegExp(`^${requestId} API Error: \\{url: ${path}, method: ${method}, status: ${status}, error: Object\\}$`), reason },
    { match: new RegExp(`^${requestId} API Error \\(final\\): \\{url: ${path}, method: ${method}, error: Object\\}$`), reason },
    { match: new RegExp(`^${handler}: \\{code: ${code}, message: (?:${escapedMessage}), requestId: req_[0-9a-z_]+(?:, status: ${status})?\\}$`), reason },
  ] };
}

const failedDetailMessage = 'Backup acceptance detail unavailable';

guardedTest.describe('Backup acceptance · failed details', () => {
  guardedTest.use({
    consoleAllowlist: backupFailureDiagnostics('GET', '/api/backups/[0-9]+', 503, 'Error fetching backup details', failedDetailMessage),
  });

  for (const activate of ['keyboard', 'pointer'] as const) {
    guardedTest(`a sole failed record stays inert and retries by ${activate}`, async ({ page, request }) => {
      await page.setViewportSize({ width: activate === 'keyboard' ? 767 : 768, height: 920 });
      const { a, b, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      let allowRetry = false;
      await page.route(url => url.pathname === backupPath(b.id), route =>
        route.request().method() === 'GET' && !allowRetry
          ? failureResponse(route, failedDetailMessage)
          : route.fallback());
      const writes = observeWrites(page);
      await blockUnexpectedBackupWrites(page);
      await search(page).fill(b.note!);
      await expect(records(page)).toHaveCount(1);
      await expect(record(page, b.id)).toHaveClass(/is-selected/);
      await expect(page.getByText(new RegExp(failedDetailMessage))).toBeVisible();
      await expect(search(page)).toBeFocused();
      await dispatchIfPresent(page, ...backupDetailActions);
      await expectNoAvailableMutation(page);
      await expect(panel(page)).toBeHidden();
      expect(writes).toEqual([]);

      const retry = page.getByRole('button', { name: /retry/i });
      await expect(retry).toBeVisible();
      allowRetry = true;
      const reloaded = waitForBackupResponse(page, 'GET', backupPath(b.id));
      if (activate === 'keyboard') {
        for (let step = 0; step < 12; step += 1) {
          await page.keyboard.press('Tab');
          if (await retry.evaluate(element => element === document.activeElement)) break;
        }
        await expect(retry).toBeFocused();
        await page.keyboard.press('Enter');
      } else {
        await retry.click();
      }
      expect((await reloaded).ok()).toBe(true);
      await expectDetail(page, b);
      await expect(retry).toBeHidden();
      const launcher = await launchAction(page, 'restore', b);
      await expect(launcher).toBeEnabled();
      expect(writes).toEqual([]);
    });
  }

  guardedTest('an older detail failure cannot replace an active editor or move its keyboard focus', async ({ page, request }) => {
    const { a, b, c, name } = await simultaneousFixture(request);
    await openLibrary(page, name);
    await selectBackup(page, a);
    await page.route(url => url.pathname === backupPath(b.id), route =>
      route.request().method() === 'GET' ? failureResponse(route, failedDetailMessage) : route.fallback());
    const held = await holdBackupResponse(page, 'GET', backupPath(b.id), route => failureResponse(route, failedDetailMessage));
    try {
      await record(page, b.id).click();
      await held.waitUntilHeld();
      await selectBackup(page, c);
      await page.locator('#backup-detail-edit-note').click();
      const editor = page.locator('#backup-detail-note-input');
      await editor.fill('Newer editor draft');
      await expect(editor).toBeFocused();
      await held.settle();
      await awaitBackupUi(page);
      await expectDetail(page, c);
      await expect(editor).toBeFocused();
      await expect(editor).toHaveValue('Newer editor draft');
      await expect(page.getByText(new RegExp(failedDetailMessage))).toBeHidden();
    } finally {
      held.release();
    }
  });
});

guardedTest.describe('Backup acceptance · preview and Save entry', () => {
  guardedTest('real preview keeps both adjacent rows and every field at 767, 768 and 1440px', async ({ page, request }) => {
    await setPlan(request, [
      { ...backupRow(LONG_EXERCISE, 0), rir: 0, rpe: null },
      { ...backupRow('Bench Press', 62.5), rpe: 8.5 },
    ], true);
    const snapshot = await makeSnapshot(request, 'Long name for geometry ' + randomUUID(), 'A note about the next block');
    expect(snapshot.items).toHaveLength(2);
    await openLibrary(page, snapshot.name);
    await selectBackup(page, snapshot);
    const table = page.locator('.backup-detail-table');
    const rows = page.locator('#backup-detail-items-body tr:has(td[data-label="Exercise"])');
    await expect(rows).toHaveCount(2);
    for (const width of [767, 768, 1440]) {
      await page.setViewportSize({ width, height: 920 });
      const read = await readSmallTable(table, BACKUP_FIELDS, 2, width < 768, [2, 3, 4, 5, 6]);
      const detail = width + 'px viewport, measured pane ' + read.paneWidth + 'px';
      expect.soft(read.orderedHeaders, detail).toBe(true);
      expect.soft(read.orderedFields, detail).toBe(true);
      expect.soft(read.tableWidth, detail).toBeLessThanOrEqual(read.paneWidth + 1);
      expect.soft(read.separator, detail).toBeGreaterThanOrEqual(3);
      const longRow = read.values.find(values => values[1] === LONG_EXERCISE);
      expect(longRow?.slice(4, 6), detail).toEqual(['0', '0']);
      expect(longRow?.[6], detail).toMatch(/^[—–-]$/);
    }
  });

  guardedTest('save intent focuses the name and accepts duplicate 100-character names with optional notes', async ({ page, request }) => {
    await setPlan(request, [backupRow('Bench Press', 71)]);
    await page.goto('/backup?intent=save');
    const name = page.locator('#backup-center-name');
    const note = page.locator('#backup-center-note');
    const save = page.locator('#backup-center-save-submit');
    await expect(name).toBeFocused();
    await expect(name).toBeInViewport();
    await expect(name).toHaveAttribute('maxlength', '100');
    await expect(note).toHaveAttribute('maxlength', '500');
    await save.click();
    await expectToast(page, /enter a name/i);
    await expect(name).toBeFocused();
    const title = randomUUID().padEnd(100, 'x');
    const fullNote = 'a'.repeat(500);
    const ids: number[] = [];
    for (const content of [fullNote, '']) {
      await name.fill(title);
      await note.fill(content);
      const committed = waitForBackupResponse(page, 'POST', backupApi);
      await save.click();
      const response = await committed;
      expect(response.status()).toBe(200);
      const { data } = await response.json();
      ids.push(data.id);
      expect(await detail(request, data.id)).toMatchObject({ name: title, note: content || null });
    }
    expect(new Set(ids).size).toBe(2);
    await expect(page.getByText(/Workout Plan page's save button/i)).toHaveCount(0);
  });
});

async function tabToBackupControl(page: Page, id: string) {
  const stops: string[] = [];
  for (let step = 0; step < 10; step += 1) {
    await page.keyboard.press('Tab');
    const focusedId = await page.evaluate(() => document.activeElement?.id ?? '');
    stops.push(focusedId);
    if (focusedId === id) break;
  }
  expect(stops.at(-1), `Tab order leading to ${id}: ${stops.join(', ')}`).toBe(id);
  return stops;
}

guardedTest.describe('Backup acceptance · keyboard and Save First', () => {
  for (const width of [767, 768]) {
    guardedTest(`Delete never exposes or accepts Save First at ${width}px`, async ({ page, request }) => {
      await page.setViewportSize({ width, height: 980 });
      const { a, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      await blockUnexpectedBackupWrites(page);
      const before = await library(request);
      await launchAction(page, 'delete', a);
      const renderedBox = await saveFirst(page).count() ? await saveFirst(page).boundingBox() : null;
      const stops = await tabToBackupControl(page, 'backup-action-confirm-btn');
      await dispatchIfPresent(page, '#backup-restore-save-first');
      await cancel(page).focus();
      await page.keyboard.press('Enter');
      expect(renderedBox).toBeNull();
      expect(stops).toContain('backup-action-cancel');
      expect(stops).not.toContain('backup-restore-save-first');
      expect(writes).toEqual([]);
      expect(await library(request)).toEqual(before);
    });

    guardedTest(`Enter creates one manual plan-only Save First snapshot at ${width}px`, async ({ page, request }) => {
      await page.setViewportSize({ width, height: 980 });
      await setPlan(request, [backupRow('Bench Press', 71)]);
      const source = await makeSnapshot(request, `Keyboard restore ${randomUUID()}`, 'Keep this source note');
      const { plan, log } = await setPlanAndLog(request);
      await openLibrary(page, source.name);
      await expectDetail(page, source);
      const before = await library(request);
      const writes = observeWrites(page);
      const launcher = await launchAction(page, 'restore', source);
      await expect(launcher).toBeFocused();
      await tabToBackupControl(page, 'backup-restore-save-first');
      const saved = waitForBackupResponse(page, 'POST', backupApi);
      await page.keyboard.press('Enter');
      const response = await saved;
      expect(response.ok()).toBe(true);
      const { data } = await response.json();
      const backup = await detail(request, data.id);
      await expect(cancel(page)).toBeFocused();
      await expect(panel(page)).toHaveAttribute('role', 'alert');
      await expect(panel(page)).toContainText(source.name);
      await expect(saveFirst(page)).toBeDisabled();
      await expect(saveFirst(page)).toContainText('Current plan saved');
      await expect(page.locator('#backup-action-snapshot-note')).toHaveText(SNAPSHOT_COVERAGE_NOTE);
      expect(writes).toEqual([{ method: 'POST', path: backupApi, body: { name: backup.name, note: backup.note } }]);
      expect(backup).toMatchObject({ backup_type: 'manual', item_count: plan.length });
      expect(backup.note).toMatch(/\bmanual\b/i);
      expect(backup.note).toMatch(/\bplan\b/i);
      expect(backup.note).not.toMatch(/\bautomatic\b/i);
      expectPlanRows(plan, backup.items);
      expect(await detail(request, source.id)).toEqual(source);
      expect(await readLog(request)).toEqual(log);
      expect(await library(request)).toHaveLength(before.length + 1);
    });
  }

  for (const type of ['restore', 'delete'] as const) {
    guardedTest(`ordinary ${type} keeps launcher focus and explicit Cancel returns to it without writing`, async ({ page, request }) => {
      const { a, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      const launcher = page.locator(`#backup-detail-${type}`);
      await launcher.focus();
      await page.keyboard.press('Enter');
      await expect(panel(page)).toBeVisible();
      await expect(panel(page)).toContainText(a.name);
      await expect(launcher).toBeFocused();
      const namedWarning = page.locator('[role="alert"], [role="status"], [aria-live="assertive"], [aria-live="polite"]')
        .filter({ hasText: a.name })
        .filter({ hasText: new RegExp(type, 'i') })
        .first();
      await expect.soft(namedWarning, 'ordinary confirmation announces the named action').toBeVisible();
      await tabToBackupControl(page, 'backup-action-cancel');
      await page.keyboard.press('Enter');
      expect(writes).toEqual([]);
      await expect(panel(page)).toBeHidden();
      await expect(launcher).toBeFocused();
      expect(await detail(request, a.id)).toEqual(a);
    });
  }

  for (const intent of ['search', 'sort', 'filter'] as const) {
    guardedTest(`Save First waits through real POST and library GET while preserving newer ${intent}`, async ({ page, request }) => {
      const { a, b, c, name } = await simultaneousFixture(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      const saved = await holdBackupResponse(page, 'POST', backupApi);
      const refreshed = await holdBackupResponse(page, 'GET', backupApi);
      try {
        await launchAction(page, 'restore', a);
        await saveFirst(page).click();
        await saved.waitUntilHeld();
        if (intent === 'search') {
          await search(page).fill('No backup matches after Save First');
          await expect(records(page)).toHaveCount(0);
        } else {
          await record(page, b.id).click({ timeout: 4000 });
          await expectDetail(page, b);
        }
        const saveResponse = await saved.settle();
        const { data } = await saveResponse.json();
        await refreshed.waitUntilHeld();
        if (intent === 'sort') {
          await sort(page).selectOption('oldest');
          await sort(page).focus();
        } else if (intent === 'filter') {
          await filter(page, 'Manual').click();
        }
        await refreshed.settle();
        await awaitBackupUi(page);
        await expect(panel(page)).toBeHidden();
        if (intent === 'search') {
          await expect(search(page)).toHaveValue('No backup matches after Save First');
          await expect(search(page)).toBeFocused();
          await expect(records(page)).toHaveCount(0);
          await expect(page.locator('#backup-detail-name')).toBeHidden();
          await expectNoAvailableMutation(page);
        } else {
          await expectDetail(page, b);
          await expect(records(page)).toHaveCount(3);
          expect(await records(page).evaluateAll(nodes => nodes.map(node => Number(node.getAttribute('data-backup-id')))))
            .toEqual(intent === 'sort' ? [a.id, b.id, c.id] : [c.id, b.id, a.id]);
          if (intent === 'sort') {
            await expect(sort(page)).toHaveValue('oldest');
            await expect(sort(page)).toBeFocused();
          } else {
            await expect(filter(page, 'Manual')).toHaveAttribute('aria-pressed', 'true');
            await expect(filter(page, 'Manual')).toBeFocused();
          }
        }
        expect(writes).toEqual([{ method: 'POST', path: backupApi, body: { name: data.name, note: data.note } }]);
        expect(await detail(request, data.id)).toMatchObject({ backup_type: 'manual', item_count: 1 });
        expect(await detail(request, a.id)).toEqual(a);
      } finally {
        saved.release();
        refreshed.release();
      }
    });
  }
});

const failedOperationMessage = 'Backup acceptance operation unavailable';

guardedTest.describe('Backup acceptance · late Save First failure', () => {
  guardedTest.use({
    consoleAllowlist: backupFailureDiagnostics('POST', backupApi, 503, 'Error creating backup', failedOperationMessage),
  });

  guardedTest('keeps a newer no-match filter and focus without saving a snapshot', async ({ page, request }) => {
    const { a, name } = await simultaneousFixture(request);
    const before = await library(request);
    await openLibrary(page, name);
    await selectBackup(page, a);
    const writes = observeWrites(page);
    const held = await holdBackupResponse(page, 'POST', backupApi, route => failureResponse(route, failedOperationMessage));
    try {
      await launchAction(page, 'restore', a);
      await saveFirst(page).click();
      await held.waitUntilHeld();
      await filter(page, 'Auto').click();
      await expect(records(page)).toHaveCount(0);
      expect((await held.settle()).status()).toBe(503);
      await awaitBackupUi(page);
      expect(writes).toHaveLength(1);
      expect(writes[0]).toMatchObject({ method: 'POST', path: backupApi });
      expect(await library(request)).toEqual(before);
      await expect(filter(page, 'Auto')).toHaveAttribute('aria-pressed', 'true');
      await expect(filter(page, 'Auto')).toBeFocused();
      await expect(records(page)).toHaveCount(0);
      await expect(panel(page)).toBeHidden();
      await expect(page.locator('#backup-detail-name')).toBeHidden();
      await expectNoAvailableMutation(page);
    } finally {
      held.release();
    }
  });
});

for (const status of [200, 503] as const) {
  guardedTest.describe(`Backup acceptance · pending metadata ${status}`, () => {
    if (status === 503) {
      guardedTest.use({ consoleAllowlist: backupFailureDiagnostics(
        'PATCH', '/api/backups/[0-9]+', status, 'Error updating backup metadata', failedOperationMessage,
      ) });
    }

    guardedTest('a newer rename can only save deliberately after the pending note settles', async ({ page, request }) => {
      const { a, b, name } = await simultaneousFixture(request);
      const before = await library(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      const updated = await holdBackupResponse(page, 'PATCH', backupPath(a.id), route =>
        status === 200 ? route.continue() : failureResponse(route, failedOperationMessage));
      const note = 'Persisted while browsing another record';
      const draft = 'Keep this newer rename draft';
      const firstWrite = { method: 'PATCH', path: backupPath(a.id), body: { note } };
      try {
        await page.locator('#backup-detail-edit-note').click();
        await page.locator('#backup-detail-note-input').fill(note);
        await page.locator('#backup-detail-note-save').click();
        await updated.waitUntilHeld();
        await selectBackup(page, b);
        await page.locator('#backup-detail-edit-name').click();
        const rename = page.locator('#backup-detail-name-input');
        const save = page.locator('#backup-detail-name-save');
        await rename.fill(draft);
        await expect(save).toBeVisible();
        await expect.soft(save).toBeDisabled({ timeout: 2000 });
        const background = () => save.evaluate(button => getComputedStyle(button).backgroundColor);
        const blockedBackground = await background();
        await rename.press('Enter');
        expect(writes).toEqual([firstWrite]);
        expect(await detail(request, a.id)).toEqual(a);
        expect(await detail(request, b.id)).toEqual(b);

        expect((await updated.settle()).status()).toBe(status);
        await awaitBackupUi(page);
        await expect(rename).toBeFocused();
        await expect(rename).toHaveValue(draft);
        await expect(save).toBeEnabled();
        await expect.soft.poll(background, { timeout: 2000 }).not.toBe(blockedBackground);
        expect(writes).toEqual([firstWrite]);

        const committed = waitForBackupResponse(page, 'PATCH', backupPath(b.id));
        await save.click();
        expect((await committed).ok()).toBe(true);
        await expectDetail(page, { ...b, name: draft });
        await awaitBackupUi(page);
        expect(writes).toEqual([firstWrite, { method: 'PATCH', path: backupPath(b.id), body: { name: draft } }]);
        expect(await detail(request, a.id)).toEqual(status === 200 ? { ...a, note } : a);
        expect(await detail(request, b.id)).toEqual({ ...b, name: draft });
        expect(await library(request)).toHaveLength(before.length);
      } finally {
        updated.release();
      }
    });
  });
}

guardedTest.describe('Backup acceptance · review races', () => {
  for (const type of ['restore', 'delete'] as const) {
    guardedTest(`same-record rename invalidates the old ${type} warning`, async ({ page, request }) => {
      const { a, b, name } = await simultaneousFixture(request);
      const renamed = { ...a, name: `${name} renamed A` };
      const before = await library(request);
      await openLibrary(page, name);
      await selectBackup(page, a);
      const writes = observeWrites(page);
      await launchAction(page, type, a);
      await expect(confirm(page)).toBeEnabled();

      await page.locator('#backup-detail-edit-note').click();
      await expect.soft(panel(page)).toBeHidden({ timeout: 2000 });
      await expect(page.locator('#backup-detail-note-input')).toBeFocused();
      await page.locator('#backup-detail-note-cancel').click();
      await launchAction(page, type, a);

      await page.locator('#backup-detail-edit-name').click();
      await expect.soft(panel(page)).toBeHidden({ timeout: 2000 });
      await expect(page.locator('#backup-detail-name-input')).toBeFocused();
      await page.locator('#backup-detail-name-input').fill(renamed.name);
      const updated = waitForBackupResponse(page, 'PATCH', backupPath(a.id));
      await page.locator('#backup-detail-name-save').click();
      expect((await updated).ok()).toBe(true);
      await expectDetail(page, renamed);
      await awaitBackupUi(page);
      expect(await detail(request, a.id)).toEqual(renamed);
      expect(await detail(request, b.id)).toEqual(b);
      expect(writes).toEqual([{ method: 'PATCH', path: backupPath(a.id), body: { name: renamed.name } }]);
      await expect(panel(page)).toBeHidden({ timeout: 2000 });

      await launchAction(page, type, renamed);
      const method = type === 'restore' ? 'POST' : 'DELETE';
      const path = type === 'restore' ? restorePath(a.id) : backupPath(a.id);
      const committed = waitForBackupResponse(page, method, path);
      await confirm(page).click();
      expect((await committed).ok()).toBe(true);
      await awaitBackupUi(page);
      expect(writes).toEqual([
        { method: 'PATCH', path: backupPath(a.id), body: { name: renamed.name } },
        { method, path, body: type === 'restore' ? {} : null },
      ]);
      expect(await library(request)).toHaveLength(before.length - Number(type === 'delete'));
      expect(await detail(request, b.id)).toEqual(b);
      if (type === 'restore') expectPlanRows(await readPlan(request), a.items);
      else expect((await request.get(backupPath(a.id))).status()).toBe(404);
    });
  }

  guardedTest('returning to A before its PATCH commits refreshes metadata and preserves the newer draft', async ({ page, request }) => {
    const { a, b, name } = await simultaneousFixture(request);
    const renamed = { ...a, name: `${name} committed A` };
    const before = await library(request);
    await openLibrary(page, name);
    await selectBackup(page, a);
    const writes = observeWrites(page);
    const update = await holdBackupResponse(page, 'PATCH', backupPath(a.id), route => route.continue());
    try {
      await page.locator('#backup-detail-edit-name').click();
      await page.locator('#backup-detail-name-input').fill(renamed.name);
      await page.locator('#backup-detail-name-save').click();
      await update.waitUntilHeld();
      await selectBackup(page, b);
      const revisit = waitForBackupResponse(page, 'GET', backupPath(a.id));
      await selectBackup(page, a);
      expect((await (await revisit).json()).data).toEqual(a);
      for (const type of ['restore', 'delete']) {
        const launcher = page.locator(`#backup-detail-${type}`);
        if (await launcher.isEnabled()) await launcher.click();
        if (await panel(page).isVisible()) {
          await expect.soft(confirm(page)).toBeDisabled({ timeout: 2000 });
          await cancel(page).click();
        }
      }
      await page.locator('#backup-detail-edit-note').click();
      const note = page.locator('#backup-detail-note-input');
      await note.fill('Keep the newer draft on the second visit to A');
      await expect(note).toBeFocused();

      expect((await update.settle()).ok()).toBe(true);
      await awaitBackupUi(page);
      expect(await detail(request, a.id)).toEqual(renamed);
      expect(await detail(request, b.id)).toEqual(b);
      expect(await library(request)).toHaveLength(before.length);
      expect(writes).toEqual([{ method: 'PATCH', path: backupPath(a.id), body: { name: renamed.name } }]);
      await expect(note).toBeFocused();
      await expect(note).toHaveValue('Keep the newer draft on the second visit to A');
      await expectDetail(page, renamed);
      await launchAction(page, 'restore', renamed);
      await expect(confirm(page)).toBeEnabled();
    } finally {
      update.release();
    }
  });

  guardedTest('typing in the submitting editor keeps the newer draft for a second Save', async ({ page, request }) => {
    const { a, b, name } = await simultaneousFixture(request);
    await openLibrary(page, name);
    await selectBackup(page, a);
    const writes = observeWrites(page);
    const update = await holdBackupResponse(page, 'PATCH', backupPath(a.id), route => route.continue());
    const submitted = 'Note submitted with the first Save';
    const draft = 'Newer note typed while the first Save was pending';
    const note = page.locator('#backup-detail-note-input');
    const save = page.locator('#backup-detail-note-save');
    const patch = (note: string) => ({ method: 'PATCH', path: backupPath(a.id), body: { note } });
    try {
      await page.locator('#backup-detail-edit-note').click();
      await note.fill(submitted);
      await save.click();
      await update.waitUntilHeld();
      await note.fill(draft);
      await expect(note).toBeFocused();
      expect(await detail(request, a.id)).toEqual(a);
      expect(writes).toEqual([patch(submitted)]);

      expect((await update.settle()).ok()).toBe(true);
      await awaitBackupUi(page);
      expect(await detail(request, a.id)).toEqual({ ...a, note: submitted });
      expect(writes).toEqual([patch(submitted)]);
      await expectDetail(page, { ...a, note: submitted });
      await expect(note).toHaveValue(draft, { timeout: 2000 });
      await expect(note).toBeFocused();
      await expect(save).toBeEnabled();

      const committed = waitForBackupResponse(page, 'PATCH', backupPath(a.id));
      await save.click();
      expect((await committed).ok()).toBe(true);
      await expectDetail(page, { ...a, note: draft });
      expect(await detail(request, a.id)).toEqual({ ...a, note: draft });
      expect(await detail(request, b.id)).toEqual(b);
      expect(writes).toEqual([patch(submitted), patch(draft)]);
    } finally {
      update.release();
    }
  });

  guardedTest('a draft is recoverable after the committed note removes its backup from search', async ({ page, request }) => {
    const tag = `Draft recovery ${randomUUID()}`;
    const token = `search-${randomUUID()}`;
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const a = await makeSnapshot(request, `${tag} A`, `Original note with ${token}`);
    const b = await makeSnapshot(request, `${tag} B`, 'Unrelated note for backup B');
    await openLibrary(page, token);
    await expect(records(page)).toHaveCount(1);
    await selectBackup(page, a);
    const writes = observeWrites(page);
    const update = await holdBackupResponse(page, 'PATCH', backupPath(a.id), route => route.continue());
    const submitted = 'First saved note without the search term';
    const draft = `  Newer draft with ${token}\nsecond line  `;
    const editor = page.locator('#backup-detail-edit-note');
    const note = page.locator('#backup-detail-note-input');
    const save = page.locator('#backup-detail-note-save');
    const discard = page.locator('#backup-detail-note-cancel');
    const firstWrite = { method: 'PATCH', path: backupPath(a.id), body: { note: submitted } };
    try {
      await editor.click();
      await note.fill(submitted);
      await save.click();
      await update.waitUntilHeld();
      await note.fill(draft);
      await expect(note).toBeFocused();
      expect(await detail(request, a.id)).toEqual(a);

      expect((await update.settle()).ok()).toBe(true);
      await awaitBackupUi(page);
      expect(await detail(request, a.id)).toEqual({ ...a, note: submitted });
      expect(writes).toEqual([firstWrite]);
      await expect(search(page)).toHaveValue(token);
      await expect(search(page)).toBeFocused();
      await expect(records(page)).toHaveCount(0);
      await expect(page.getByTestId('backup-center-list')).toHaveText('No backups match the current search or filter.');
      await expect(panel(page)).toBeHidden();
      await expectNoAvailableMutation(page);

      await search(page).fill(tag);
      await selectBackup(page, b);
      await editor.click();
      await expect(note).toHaveValue(b.note!);
      await discard.click();
      await selectBackup(page, { ...a, note: submitted });
      await expect(note).toBeHidden();
      await editor.click();
      await expect(note).toHaveValue(draft, { timeout: 2000 });
      await expect(note).toBeFocused();

      const committed = waitForBackupResponse(page, 'PATCH', backupPath(a.id));
      await save.click();
      expect((await committed).ok()).toBe(true);
      await expectDetail(page, { ...a, note: draft.trim() });
      expect(await detail(request, a.id)).toEqual({ ...a, note: draft.trim() });
      expect(await detail(request, b.id)).toEqual(b);

      await editor.click();
      await note.fill('This unsaved edit is explicitly discarded');
      await discard.click();
      await editor.click();
      await expect(note).toHaveValue(draft.trim());
      expect(writes).toEqual([firstWrite, { method: 'PATCH', path: backupPath(a.id), body: { note: draft.trim() } }]);
    } finally {
      update.release();
    }
  });

  guardedTest('saving before the initial library GET settles retains all saved snapshots and current browsing', async ({ page, request }) => {
    const { a, b, c, name } = await simultaneousFixture(request);
    const previous = await library(request);
    const newName = `${name} Z new snapshot`;
    const note = 'Saved while the initial library response was held';
    const writes = observeWrites(page);
    const initial = await holdBackupResponse(page, 'GET', backupApi);
    try {
      await page.goto(ROUTES.BACKUP);
      await initial.waitUntilHeld();
      const committed = waitForBackupResponse(page, 'POST', backupApi);
      await page.locator('#backup-center-name').fill(newName);
      await page.locator('#backup-center-note').fill(note);
      await page.locator('#backup-center-save-submit').click();
      const response = await committed;
      expect(response.ok()).toBe(true);
      const { data: created } = await response.json();
      const saved = await detail(request, created.id);
      await expectDetail(page, saved);
      await sort(page).selectOption('name-asc');
      await filter(page, 'Manual').click();
      await search(page).fill(name);
      await expectDetail(page, saved);
      await expect(search(page)).toBeFocused();

      const responseBeforeSave = await initial.settle();
      expect((await responseBeforeSave.json()).data).toEqual(previous);
      await awaitBackupUi(page);
      const persisted = await library(request);
      expect(persisted.map(snapshot => snapshot.id)).toEqual([saved.id, ...previous.map(snapshot => snapshot.id)]);
      expect(saved).toMatchObject({ name: newName, note, backup_type: 'manual', item_count: 1 });
      for (const existing of [a, b, c]) expect(await detail(request, existing.id)).toEqual(existing);
      expect(writes).toEqual([{ method: 'POST', path: backupApi, body: { name: newName, note } }]);
      await expect(search(page)).toHaveValue(name);
      await expect(search(page)).toBeFocused();
      await expect(filter(page, 'Manual')).toHaveAttribute('aria-pressed', 'true');
      await expect(sort(page)).toHaveValue('name-asc');
      await expectDetail(page, saved);

      const visibleIds = () => records(page).evaluateAll(nodes => nodes.map(node => Number(node.getAttribute('data-backup-id'))));
      const autoCount = persisted.filter(snapshot => snapshot.backup_type === 'auto').length;
      const stats = page.locator('.backup-summary-value');
      await expect.soft(stats).toHaveText(['1', String(persisted.length), String(persisted.length - autoCount), String(autoCount)], { timeout: 2000 });
      await expect.soft.poll(visibleIds, { timeout: 2000 }).toEqual([c.id, b.id, a.id, saved.id]);
      await search(page).clear();
      await filter(page, 'All').click();
      const sortedIds = [...persisted].sort((left, right) => left.name.localeCompare(right.name, undefined, { sensitivity: 'base' })).map(snapshot => snapshot.id);
      await expect.poll(visibleIds).toEqual(sortedIds);
      await expectDetail(page, saved);
    } finally {
      initial.release();
    }
  });
});

guardedTest.describe('Backup acceptance · unavailable initial library', () => {
  const unavailable = 'Backup acceptance library temporarily unavailable';
  guardedTest.use({ consoleAllowlist: backupFailureDiagnostics('GET', backupApi, 503, 'Error fetching backups', unavailable) });

  guardedTest('ordinary Save recovers the existing inventory after initial library failure', async ({ page, request }) => {
    const { a, name } = await simultaneousFixture(request);
    const previous = await library(request);
    let initialOutage = true;
    // The initial logical fetch retries automatically. Let later reads reach the real server once the UI reports failure.
    await page.route(url => url.pathname === backupApi, route =>
      initialOutage && route.request().method() === 'GET' ? failureResponse(route, unavailable) : route.fallback());
    await page.goto(ROUTES.BACKUP);
    await expect(page.locator('#backup-center-list')).toHaveText(`Failed to load backups: ${unavailable}`);
    initialOutage = false;

    const newName = `${name} after initial failure`;
    const note = 'Created on the page that showed the initial library error';
    const writes = observeWrites(page);
    const committed = waitForBackupResponse(page, 'POST', backupApi);
    await page.locator('#backup-center-name').fill(newName);
    await page.locator('#backup-center-note').fill(note);
    await page.locator('#backup-center-save-submit').click();
    const response = await committed;
    expect(response.ok()).toBe(true);
    const { data: created } = await response.json();
    const saved = await detail(request, created.id);
    await expectDetail(page, saved);
    expect(saved).toMatchObject({ name: newName, note, backup_type: 'manual', item_count: 1 });
    expect(writes).toEqual([{ method: 'POST', path: backupApi, body: { name: newName, note } }]);
    const persisted = await library(request);
    expect(persisted.filter(snapshot => snapshot.id !== saved.id)).toEqual(previous);

    const visibleIds = () => records(page).evaluateAll(nodes => nodes.map(node => Number(node.getAttribute('data-backup-id'))));
    await expect.soft.poll(visibleIds, { timeout: 3000 }).toEqual(persisted.map(snapshot => snapshot.id));
    const autoCount = persisted.filter(snapshot => snapshot.backup_type === 'auto').length;
    await expect(page.locator('.backup-summary-value')).toHaveText(['1', String(persisted.length), String(persisted.length - autoCount), String(autoCount)]);
    await expectDetail(page, saved);

    await search(page).fill(a.note!);
    await expect(records(page)).toHaveCount(1, { timeout: 3000 });
    await expectDetail(page, a);
    await expect(search(page)).toBeFocused();
  });
});

for (const type of ['restore', 'delete'] as const) {
  const method = type === 'restore' ? 'POST' : 'DELETE';
  const endpoint = type === 'restore' ? restorePath : backupPath;
  for (const outcome of ['success', 'failure'] as const) {
    guardedTest.describe(`Backup acceptance · late ${type} ${outcome}`, () => {
      if (outcome === 'failure') {
        guardedTest.use({
          consoleAllowlist: backupFailureDiagnostics(
            method, type === 'restore' ? '/api/backups/[0-9]+/restore' : '/api/backups/[0-9]+',
            503, `Error ${type === 'restore' ? 'restoring' : 'deleting'} backup`, failedOperationMessage,
          ),
        });
      }

      guardedTest('settles one owned write while preserving a newer named confirmation and focus', async ({ page, request }) => {
        const tag = `Late backup operation ${randomUUID()}`;
        await setPlan(request, [backupRow('Bench Press', 71)]);
        const a = await makeSnapshot(request, `${tag} A`, 'Write owner A');
        const b = await makeSnapshot(request, `${tag} B`, 'New active backup B');
        const before = await setPlanAndLog(request);
        const notifications = await captureVolumeEvents(page);
        await openLibrary(page, tag);
        await selectBackup(page, a);
        const writes = observeWrites(page);
        const operation = await holdBackupResponse(
          page, method, endpoint(a.id),
          outcome === 'failure' ? route => failureResponse(route, failedOperationMessage) : undefined,
        );
        try {
          await launchAction(page, type, a);
          await confirm(page).click();
          await operation.waitUntilHeld();
          await selectBackup(page, b);
          const newerType = type === 'restore' ? 'delete' : 'restore';
          await launchAction(page, newerType, b);
          await search(page).focus();
          const response = await operation.settle();
          expect(response.status()).toBe(outcome === 'success' ? 200 : 503);
          await awaitBackupUi(page);
          expect(writes).toEqual([{ method, path: endpoint(a.id), body: type === 'restore' ? {} : null }]);
          const appliedRestore = type === 'restore' && outcome === 'success';
          if (appliedRestore) {
            expectPlanRows(await readPlan(request), a.items);
            expect(await readLog(request)).toEqual([]);
          } else {
            expect(await readPlan(request)).toEqual(before.plan);
            expect(await readLog(request)).toEqual(before.log);
          }
          await expect(activeCount(page)).toHaveText(appliedRestore ? '1' : String(before.plan.length));
          expect(await notifications()).toEqual(appliedRestore ? ['program-backup-restore'] : []);
          expect(await detail(request, b.id)).toEqual(b);
          if (type === 'delete' && outcome === 'success') {
            expect((await request.get(backupPath(a.id))).status()).toBe(404);
            await expect(record(page, a.id)).toHaveCount(0);
          } else {
            expect(await detail(request, a.id)).toEqual(a);
          }
          await expectDetail(page, b);
          await expect(panel(page)).toBeVisible();
          await expect(panel(page)).toContainText(b.name);
          await expect(confirm(page)).toHaveText(new RegExp(`Confirm ${newerType}`, 'i'));
          await expect(confirm(page)).toBeEnabled();
          await expect(search(page)).toHaveValue(tag);
          await expect(search(page)).toBeFocused();
          await expect(result(page)).toBeHidden();
          const toast = page.locator(SELECTORS.TOAST);
          if (await toast.isVisible()) {
            await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(a.name);
            await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(new RegExp(type, 'i'));
          }
        } finally {
          operation.release();
        }
      });
    });
  }
}

guardedTest.describe('Backup acceptance · Delete commit', () => {
  guardedTest('repeated submits issue one same-name Delete and recover focus when the confirmed row disappears', async ({ page, request }) => {
    const { a, b, c, name } = await simultaneousFixture(request);
    const before = await setPlanAndLog(request);
    await openLibrary(page, name);
    await selectBackup(page, a);
    const writes = observeWrites(page);
    await blockUnexpectedBackupWrites(page);
    const operation = await holdBackupResponse(page, 'DELETE', backupPath(a.id));
    try {
      await launchAction(page, 'delete', a);
      await tabToBackupControl(page, 'backup-action-confirm-btn');
      await page.keyboard.press('Enter');
      await operation.waitUntilHeld();
      await dispatchIfPresent(page, '#backup-action-confirm-btn', '#backup-action-confirm-btn');
      const committed = await operation.settle();
      expect(committed.ok()).toBe(true);
      await awaitBackupUi(page);
      expect(writes).toEqual([{ method: 'DELETE', path: backupPath(a.id), body: null }]);
      await expect(record(page, a.id)).toHaveCount(0);
      await expect(panel(page)).toBeHidden();
      await expect(records(page)).toHaveCount(2);
      const focused = page.locator(':focus');
      const focusedInLibrary = await focused.evaluate(element =>
        Boolean(element.closest('#backup-library-panel, [aria-label="Selected backup details"]') &&
          element.matches('[data-role="backup-record"], input, select, button, section')));
      expect(focusedInLibrary, 'removal should recover focus to a surviving library record or control').toBe(true);
      expect((await request.get(backupPath(a.id))).status()).toBe(404);
      expect(await detail(request, b.id)).toEqual(b);
      expect(await detail(request, c.id)).toEqual(c);
      expect(await readPlan(request)).toEqual(before.plan);
      expect(await readLog(request)).toEqual(before.log);
    } finally {
      operation.release();
    }
  });
});

guardedTest.describe('Backup acceptance · one pending destructive commit', () => {
  guardedTest('does not submit another Restore or Delete until the original Restore settles', async ({ page, request }) => {
    const { a, b, name } = await simultaneousFixture(request);
    await openLibrary(page, name);
    await selectBackup(page, a);
    const writes = observeWrites(page);
    await blockUnexpectedBackupWrites(page);
    const original = await holdBackupResponse(page, 'POST', restorePath(a.id));
    try {
      await launchAction(page, 'restore', a);
      await confirm(page).click();
      await original.waitUntilHeld();
      await dispatchIfPresent(page, '#backup-action-confirm-btn');
      await selectBackup(page, b);
      await launchAction(page, 'delete', b);
      await dispatchIfPresent(page, '#backup-action-confirm-btn');
      expect(writes).toEqual([{ method: 'POST', path: restorePath(a.id), body: {} }]);
      expect((await original.settle()).ok()).toBe(true);
      await awaitBackupUi(page);
      await expect(confirm(page)).toBeEnabled();
      expect(await detail(request, b.id)).toEqual(b);
    } finally {
      original.release();
    }
  });
});

guardedTest.describe('Backup acceptance · actual restore effects', () => {
  for (const scenario of ['full', 'partial', 'true empty', 'all-skipped'] as const) {
    guardedTest(`a real ${scenario} restore reports its outcome and replaces plan and log exactly once`, async ({ page, request }) => {
      const sourcePlan = scenario === 'true empty' ? [] : [backupRow('Bench Press', 71)];
      if (scenario === 'full') sourcePlan.push(backupRow('Dumbbell Bench Press', 58));
      await setPlan(request, sourcePlan);
      const source = scenario === 'partial' || scenario === 'all-skipped'
        ? await makeLegacySnapshot(request, scenario)
        : await makeSnapshot(request, `Acceptance ${scenario} ${randomUUID()}`, 'Source snapshot must survive');
      const expectedStoredCount = { full: 2, partial: 3, 'true empty': 0, 'all-skipped': 2 }[scenario];
      expect(source.item_count).toBe(expectedStoredCount);
      expect(source.items).toHaveLength(expectedStoredCount);
      const before = await setPlanAndLog(request);
      expect(before.plan.map(row => row.weight)).not.toEqual(source.items.map(row => row.weight));
      const notifications = await captureVolumeEvents(page);
      await openLibrary(page, source.name);
      await expectDetail(page, source);
      const writes = observeWrites(page);
      const restored = await holdBackupResponse(page, 'POST', restorePath(source.id));
      try {
        await launchAction(page, 'restore', source);
        await confirm(page).click();
        await restored.waitUntilHeld();
        const response = await restored.settle();
        const body = await response.json();
        const restoredCount = scenario === 'all-skipped' ? 0 : sourcePlan.length;
        const hasSkips = scenario === 'partial' || scenario === 'all-skipped';
        const retiredExercise = 'Acceptance fixture retired exercise';
        const invalidExercise = scenario === 'partial' ? 'Dumbbell Bench Press' : 'Bench Press';
        const invalidReason = 'Sets must be at least 1.';
        const invalid = hasSkips ? [{ routine, exercise: invalidExercise, reason: invalidReason }] : [];
        const skipped = hasSkips ? [retiredExercise] : [];
        const skipText = '. Skipped 2 rows (1 missing from the catalog, 1 with invalid values).';
        const message = scenario === 'partial'
          ? `Restored 1 exercise from '${source.name}'${skipText}`
          : scenario === 'all-skipped'
            ? `Nothing was restored from '${source.name}'${skipText} Your current plan and workout log were cleared.`
            : `Restored ${restoredCount} exercises from '${source.name}'`;
        expect(response.ok()).toBe(true);
        expect(body).toMatchObject({
          ok: true, status: 'success', message,
          data: { backup_id: source.id, backup_name: source.name, restored_count: restoredCount, skipped, invalid },
        });
        await awaitBackupUi(page);
        expect(writes).toEqual([{ method: 'POST', path: restorePath(source.id), body: {} }]);
        expectPlanRows(await readPlan(request), source.items.slice(0, restoredCount));
        expect(await readLog(request)).toEqual([]);
        expect(await detail(request, source.id)).toEqual(source);
        await expect(activeCount(page)).toHaveText(String(restoredCount));
        expect(await notifications()).toEqual(['program-backup-restore']);
        await expect(result(page)).toBeVisible();
        await expect(result(page)).toContainText(message);
        await expectToast(page, message);
        await expect(page.locator(SELECTORS.TOAST)).toHaveClass(restoredCount ? /bg-success/ : /bg-warning/);
        const reasons = page.locator('#backup-restore-result-list');
        if (hasSkips) {
          await expect(reasons).toContainText(retiredExercise);
          await expect(reasons).toContainText(`${invalidExercise} (${routine}) - ${invalidReason}`);
        } else {
          await expect(reasons.locator('li')).toHaveCount(0);
          await expect(result(page)).not.toContainText(/skipped/i);
        }
        if (restoredCount === 0) {
          await expect(result(page)).toContainText(/plan/i);
          await expect(result(page)).toContainText(/workout log|logged sessions/i);
          await expect(result(page)).toContainText(/cleared/i);
        }
      } finally {
        restored.release();
      }
    });
  }
});

guardedTest.describe('Backup acceptance · actual refusal', () => {
  guardedTest.use({
    consoleAllowlist: backupFailureDiagnostics('POST', '/api/backups/[0-9]+/restore', 400, 'Error restoring backup', RESTORE_REFUSED_MESSAGE),
  });

  guardedTest('a real refusal preserves original rows and snapshot, clears an older result, and expires after 30 seconds', async ({ page, request }) => {
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const initial = await makeSnapshot(request, 'Refused Program', `Backup acceptance fixture ${randomUUID()}`);
    const notifications = await captureVolumeEvents(page);
    await openLibrary(page, initial.name);
    await selectBackup(page, initial);
    const writes = observeWrites(page);
    await launchAction(page, 'restore', initial);
    const prior = waitForBackupResponse(page, 'POST', restorePath(initial.id));
    await confirm(page).click();
    expect((await prior).ok()).toBe(true);
    await expect(result(page)).toBeVisible();
    await expect(result(page)).toContainText("Restored 1 exercises from 'Refused Program'");
    expect(await notifications()).toEqual(['program-backup-restore']);
    const toast = page.locator(SELECTORS.TOAST);
    const closeToast = toast.getByRole('button', { name: 'Close' });
    await closeToast.click();
    await expect(toast).toBeHidden();

    // Change the same synthetic snapshot's stored execution style between attempts.
    // A selection change here would hide the old result before refusal is exercised.
    const before = await setPlanAndLog(request, [backupRow('Dumbbell Bench Press', 45)]);
    const source = await shapeLegacySnapshot(request, initial, 'refused');
    expect(source).toEqual(initial);
    const storedSource = inspectLegacySnapshot(source);
    expect(storedSource.items).toHaveLength(1);
    expect(storedSource.items[0]).toMatchObject({ exercise: 'Bench Press', execution_style: 'tabata' });
    await expect(result(page)).toBeVisible();
    await launchAction(page, 'restore', source);
    await page.clock.install();
    await toast.evaluate(element => element.addEventListener('shown.bs.toast', () => {
      element.setAttribute('data-acceptance-toast-shown-at', String(Date.now()));
    }, { once: true }));
    const refusal = waitForBackupResponse(page, 'POST', restorePath(source.id));
    await confirm(page).click();
    await page.mouse.move(1, 1);
    const response = await refusal;
    expect(response.status()).toBe(400);
    expect(await response.json()).toMatchObject({
      ok: false,
      status: 'error',
      error: {
        code: 'VALIDATION_ERROR',
        reason: 'RESTORE_REFUSED',
        message: RESTORE_REFUSED_MESSAGE,
        rows: [{ routine, exercise: 'Bench Press', field: 'execution_style', value: 'tabata' }],
      },
    });
    await expectToast(page, RESTORE_REFUSED_MESSAGE);
    await expect(toast).toHaveClass(/bg-danger/);
    await expect(toast).toHaveAttribute('data-acceptance-toast-shown-at', /^[0-9]+$/);
    const shownAt = Number(await toast.getAttribute('data-acceptance-toast-shown-at'));
    await expect(panel(page)).toBeVisible();
    await expect(panel(page)).toContainText(source.name);
    await expect(actionTitle(page)).toHaveText('Restore refused');
    await expect(refusedList(page).locator('li')).toHaveText([TABATA_REFUSED_ROW]);
    await expect(confirm(page)).toBeHidden();
    await expect(cancel(page)).toBeEnabled();
    await expect(activeCount(page)).toHaveText('1');
    expect(await readPlan(request)).toEqual(before.plan);
    expect(await readLog(request)).toEqual(before.log);
    expect(await detail(request, source.id)).toEqual(source);
    expect(inspectLegacySnapshot(source)).toEqual(storedSource);
    expect(await notifications()).toEqual(['program-backup-restore']);
    expect(writes).toEqual([
      { method: 'POST', path: restorePath(source.id), body: {} },
      { method: 'POST', path: restorePath(source.id), body: {} },
    ]);

    const pauseAt = await page.evaluate(() => Date.now()) + 100;
    await page.clock.pauseAt(new Date(pauseAt));
    await page.clock.runFor(shownAt + 29_700 - pauseAt);
    await expect(toast).toBeVisible();
    await expect(page.locator(SELECTORS.TOAST_BODY)).toContainText(RESTORE_REFUSED_MESSAGE);
    await page.clock.runFor(1_300);
    await expect(toast).toBeHidden();
    await expect(result(page)).toBeHidden();
  });

  guardedTest('a real refusal keeps the manual Save First snapshot and the saved marker', async ({ page, request }) => {
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const fixture = await makeSnapshot(request, 'Refused Program', `Backup acceptance fixture ${randomUUID()}`);
    const source = await shapeLegacySnapshot(request, fixture, 'refused');
    const before = await setPlanAndLog(request);
    const notifications = await captureVolumeEvents(page);
    await openLibrary(page, source.name);
    await selectBackup(page, source);
    const writes = observeWrites(page);
    await launchAction(page, 'restore', source);
    const saved = waitForBackupResponse(page, 'POST', backupApi);
    await saveFirstAndAwaitReassert(page);
    const response = await saved;
    expect(response.ok()).toBe(true);
    const { data } = await response.json();
    const snapshot = await detail(request, data.id);
    const refusal = waitForBackupResponse(page, 'POST', restorePath(source.id));
    await confirm(page).click();
    expect((await refusal).status()).toBe(400);
    await expectToast(page, RESTORE_REFUSED_MESSAGE);
    await expect(panel(page)).toBeVisible();
    await expect(result(page)).toBeHidden();
    await expect(saveFirst(page)).toBeDisabled();
    await expect(saveFirst(page)).toContainText('Current plan saved');
    await expect(actionTitle(page)).toHaveText('Restore refused');
    await expect(confirm(page)).toBeHidden();
    await expect(cancel(page)).toBeEnabled();
    expect(writes).toEqual([
      { method: 'POST', path: backupApi, body: { name: snapshot.name, note: snapshot.note } },
      { method: 'POST', path: restorePath(source.id), body: {} },
    ]);
    expect(snapshot.backup_type).toBe('manual');
    expectPlanRows(before.plan, snapshot.items);
    expect(await readPlan(request)).toEqual(before.plan);
    expect(await readLog(request)).toEqual(before.log);
    expect(await detail(request, source.id)).toEqual(source);
    expect(await detail(request, snapshot.id)).toEqual(snapshot);
    expect(await notifications()).toEqual([]);
  });

  guardedTest('a real refusal with nothing else to restore offers no Restore the rest, survives Save First, and Cancel returns to the ordinary confirmation', async ({ page, request }) => {
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const fixture = await makeSnapshot(request, 'Refused Program', `Backup acceptance fixture ${randomUUID()}`);
    const source = await shapeLegacySnapshot(request, fixture, 'refused');
    const storedSource = inspectLegacySnapshot(source);
    expect(storedSource.items).toHaveLength(1);
    const refusedId = storedSource.items[0].id;
    expect(typeof refusedId).toBe('number');
    const before = await setPlanAndLog(request);
    const notifications = await captureVolumeEvents(page);
    await openLibrary(page, source.name);
    await selectBackup(page, source);
    const writes = observeWrites(page);
    const launcher = await launchAction(page, 'restore', source);
    const refusal = waitForBackupResponse(page, 'POST', restorePath(source.id));
    await confirm(page).click();
    const response = await refusal;
    expect(response.status()).toBe(400);
    expect(await response.json()).toMatchObject({
      ok: false,
      status: 'error',
      error: {
        code: 'VALIDATION_ERROR',
        reason: 'RESTORE_REFUSED',
        message: RESTORE_REFUSED_MESSAGE,
        rows: [{ routine, exercise: 'Bench Press', field: 'execution_style', value: 'tabata' }],
        refused_item_ids: [refusedId],
        restorable_count: 0,
      },
    });
    await expectToast(page, RESTORE_REFUSED_MESSAGE);

    await expectRefusedState(page, source.name, NOTHING_ELSE_NOTE);
    await expect(saveFirst(page)).toBeEnabled();
    await expect(saveFirst(page)).toContainText('Save current plan first');

    // Save First behaves as before and re-renders the same refused state.
    const saved = waitForBackupResponse(page, 'POST', backupApi);
    await saveFirstAndAwaitReassert(page);
    const savedResponse = await saved;
    expect(savedResponse.ok()).toBe(true);
    const snapshot = await detail(request, (await savedResponse.json()).data.id);
    await expectRefusedState(page, source.name, NOTHING_ELSE_NOTE);
    await expect(saveFirst(page)).toBeDisabled();
    await expect(saveFirst(page)).toContainText('Current plan saved');

    // Cancel drops the refusal: the next restore starts from the ordinary confirmation.
    await cancel(page).click();
    await expect(panel(page)).toBeHidden();
    await expect(launcher).toBeFocused();
    await launchAction(page, 'restore', source);
    await expect(actionTitle(page)).toHaveText('Confirm restore');
    await expect(actionText(page)).toHaveText(
      `Restore "${source.name}"? The current workout plan and all logged sessions will be cleared.`,
    );
    await expect(refusedList(page)).toBeHidden();
    await expect(refusedList(page).locator('li')).toHaveCount(0);
    await expect(refusedNote(page)).toBeHidden();
    await expect(confirm(page)).toBeVisible();
    await expect(confirm(page)).toBeEnabled();
    await expect(confirm(page)).toContainText('Confirm Restore');
    await expect(saveFirst(page)).toBeEnabled();
    await expect(saveFirst(page)).toContainText('Save current plan first');

    expect(writes).toEqual([
      { method: 'POST', path: restorePath(source.id), body: {} },
      { method: 'POST', path: backupApi, body: { name: snapshot.name, note: snapshot.note } },
    ]);
    expect(await readPlan(request)).toEqual(before.plan);
    expect(await readLog(request)).toEqual(before.log);
    expect(await detail(request, source.id)).toEqual(source);
    expect(inspectLegacySnapshot(source)).toEqual(storedSource);
    expect(await notifications()).toEqual([]);
  });
});

const CONTENTS_MISSING_MESSAGE =
  "Backup 'Emptied Program' was not restored. Your current plan and workout log were " +
  'preserved; nothing was changed. The backup has lost its contents and cannot be restored.';

guardedTest.describe('Backup acceptance · lost contents', () => {
  guardedTest.use({
    consoleAllowlist: backupFailureDiagnostics('POST', '/api/backups/[0-9]+/restore', 400, 'Error restoring backup', CONTENTS_MISSING_MESSAGE),
  });

  guardedTest('a backup that lost its contents is refused and preserves the plan and log', async ({ page, request }) => {
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const fixture = await makeSnapshot(request, 'Emptied Program', `Backup acceptance fixture ${randomUUID()}`);
    const source = await shapeLegacySnapshot(request, fixture, 'contents-missing');
    expect(source.item_count).toBe(1);
    expect(source.items).toEqual([]);
    const storedSource = inspectLegacySnapshot(source);
    const before = await setPlanAndLog(request, [backupRow('Dumbbell Bench Press', 45)]);
    expect(before.log).not.toEqual([]);
    const notifications = await captureVolumeEvents(page);
    await openLibrary(page, source.name);
    await selectBackup(page, source);
    const writes = observeWrites(page);
    await launchAction(page, 'restore', source);
    const refusal = waitForBackupResponse(page, 'POST', restorePath(source.id));
    await confirm(page).click();
    const response = await refusal;
    expect(response.status()).toBe(400);
    expect(await response.json()).toMatchObject({
      ok: false,
      status: 'error',
      error: { code: 'VALIDATION_ERROR', reason: 'BACKUP_CONTENTS_MISSING', message: CONTENTS_MISSING_MESSAGE },
    });
    await expectToast(page, CONTENTS_MISSING_MESSAGE);
    await expect(page.locator(SELECTORS.TOAST)).toHaveClass(/bg-danger/);
    await awaitBackupUi(page);
    await expect(result(page)).toBeHidden();
    await expect(panel(page)).toBeVisible();
    await expect(actionTitle(page)).toHaveText('Confirm restore');
    expect(await readPlan(request)).toEqual(before.plan);
    expect(await readLog(request)).toEqual(before.log);
    await expect(activeCount(page)).toHaveText('1');
    expect(inspectLegacySnapshot(source).header).toEqual(storedSource.header);
    expect(await notifications()).toEqual([]);
    expect(writes).toEqual([{ method: 'POST', path: restorePath(source.id), body: {} }]);

    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await expect(page.locator('#workout_plan_table_body')).toContainText('Dumbbell Bench Press');
  });
});

guardedTest.describe('Backup acceptance · restore the rest', () => {
  guardedTest.use({
    consoleAllowlist: backupFailureDiagnostics('POST', '/api/backups/[0-9]+/restore', 400, 'Error restoring backup', PARTLY_REFUSED_MESSAGE),
  });

  guardedTest('a real refusal that leaves restorable rows lists the refused row, and Restore the rest restores everything else', async ({ page, request }) => {
    const retiredExercise = 'Acceptance fixture retired exercise';
    const tabataProblem = 'execution style "tabata" is not recognized';
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const fixture = await makeSnapshot(request, 'Partly Refused Program', `Backup acceptance fixture ${randomUUID()}`);
    const source = await shapeLegacySnapshot(request, fixture, 'refused-with-rest');
    expect(source.item_count).toBe(3);
    const storedSource = inspectLegacySnapshot(source);
    expect(storedSource.items.map(item => [item.exercise, item.execution_style])).toEqual([
      ['Bench Press', 'tabata'], [retiredExercise, null], ['Dumbbell Bench Press', null],
    ]);
    const refusedId = storedSource.items[0].id;
    expect(typeof refusedId).toBe('number');
    const before = await setPlanAndLog(request);
    const notifications = await captureVolumeEvents(page);
    await openLibrary(page, source.name);
    await selectBackup(page, source);
    const writes = observeWrites(page);
    await launchAction(page, 'restore', source);

    const refusal = waitForBackupResponse(page, 'POST', restorePath(source.id));
    await confirm(page).click();
    const refused = await refusal;
    expect(refused.status()).toBe(400);
    expect(await refused.json()).toMatchObject({
      ok: false,
      status: 'error',
      error: {
        code: 'VALIDATION_ERROR',
        reason: 'RESTORE_REFUSED',
        message: PARTLY_REFUSED_MESSAGE,
        rows: [{ routine, exercise: 'Bench Press', field: 'execution_style', value: 'tabata', problem: tabataProblem }],
        refused_item_ids: [refusedId],
        restorable_count: 1,
      },
    });
    await expectToast(page, PARTLY_REFUSED_MESSAGE);
    await expectRefusedState(page, source.name, RESTORE_REST_NOTE);
    expect(await readPlan(request)).toEqual(before.plan);
    expect(await readLog(request)).toEqual(before.log);
    expect(await notifications()).toEqual([]);

    const restored = waitForBackupResponse(page, 'POST', restorePath(source.id));
    await confirm(page).click();
    const response = await restored;
    const message =
      `Restored 1 exercise from '${source.name}'. Skipped 2 rows (1 missing from the catalog, 1 with invalid values).`;
    expect(response.ok()).toBe(true);
    expect(await response.json()).toMatchObject({
      ok: true,
      status: 'success',
      message,
      data: {
        backup_id: source.id,
        backup_name: source.name,
        restored_count: 1,
        skipped: [retiredExercise],
        invalid: [{ routine, exercise: 'Bench Press', reason: tabataProblem }],
      },
    });
    await awaitBackupUi(page);
    expect(writes).toEqual([
      { method: 'POST', path: restorePath(source.id), body: {} },
      { method: 'POST', path: restorePath(source.id), body: { leave_out_item_ids: [refusedId] } },
    ]);
    expectPlanRows(await readPlan(request), source.items.filter(item => item.exercise === 'Dumbbell Bench Press'));
    expect(await readLog(request)).toEqual([]);
    expect(await detail(request, source.id)).toEqual(source);
    expect(inspectLegacySnapshot(source)).toEqual(storedSource);
    await expect(activeCount(page)).toHaveText('1');
    expect(await notifications()).toEqual(['program-backup-restore']);
    await expect(panel(page)).toBeHidden();
    await expectToast(page, message);
    await expect(result(page)).toBeVisible();
    await expect(page.locator('#backup-restore-result-title')).toHaveText(message);
    const groups = page.locator('#backup-restore-result-list > li');
    await expect(groups).toHaveCount(2);
    await expect(groups.nth(0)).toContainText('Missing from the catalog:');
    await expect(groups.nth(0).locator('li')).toHaveText([retiredExercise]);
    await expect(groups.nth(1)).toContainText('Invalid values:');
    await expect(groups.nth(1).locator('li')).toHaveText([`Bench Press (${routine}) - ${tabataProblem}`]);
  });
});

guardedTest.describe('Backup acceptance · legacy Auto scope', () => {
  guardedTest('counts, latest names, and filters retain real Auto records while user saves stay manual', async ({ page, request }) => {
    await setPlan(request, [backupRow('Bench Press', 71)]);
    const legacy = await makeLegacySnapshot(request, 'legacy-auto');
    const manual = await makeSnapshot(request, `Acceptance manual ${randomUUID()}`, 'Existing manual note');
    expect(legacy.backup_type).toBe('auto');
    const initial = await library(request);
    const autoCount = initial.filter(snapshot => snapshot.backup_type === 'auto').length;
    await openLibrary(page, 'Acceptance');
    await expect(page.locator('#backup-auto-count')).toHaveText(String(autoCount));
    await expect(page.locator('#backup-manual-count')).toHaveText(String(initial.length - autoCount));
    await expect(page.locator('#backup-total-count')).toHaveText(String(initial.length));
    await expect(page.locator('#backup-latest-auto')).toContainText(legacy.name);
    await expect(page.locator('#backup-latest-manual')).toContainText(manual.name);

    await search(page).fill(legacy.name);
    await filter(page, 'Auto').click();
    await expect(records(page)).toHaveCount(1);
    await expect(record(page, legacy.id)).toContainText('Auto');
    await expectDetail(page, legacy);
    await filter(page, 'Manual').click();
    await expect(records(page)).toHaveCount(0);
    await search(page).fill(manual.name);
    await expect(record(page, manual.id)).toContainText('Manual');
    await expectDetail(page, manual);

    const name = `Acceptance user save ${randomUUID()}`;
    const writes = observeWrites(page);
    const requestDone = waitForBackupResponse(page, 'POST', backupApi);
    await page.locator('#backup-center-name').fill(`  ${name}  `);
    await page.locator('#backup-center-note').fill('  Landed session plan  ');
    await page.locator('#backup-center-save-submit').click();
    const response = await requestDone;
    expect(response.ok()).toBe(true);
    const { data } = await response.json();
    await expect(page.locator('#backup-latest-manual')).toContainText(name);
    await expect(page.locator('#backup-auto-count')).toHaveText(String(autoCount));
    await expect(page.locator('#backup-latest-auto')).toContainText(legacy.name);
    await expect(page.locator('#backup-manual-count')).toHaveText(String(initial.length - autoCount + 1));
    await expect(page.locator('#backup-total-count')).toHaveText(String(initial.length + 1));
    expect(writes).toEqual([{ method: 'POST', path: backupApi, body: { name, note: 'Landed session plan' } }]);
    expect(await detail(request, data.id)).toMatchObject({ name, note: 'Landed session plan', backup_type: 'manual', item_count: 1 });
    expect(await detail(request, legacy.id)).toEqual(legacy);
    expect(await detail(request, manual.id)).toEqual(manual);
    await expect(page.getByText(/legacy auto snapshots/i)).toBeVisible();
  });
});



async function expectBrowseBlockStart(page: Page, info: TestInfo, label: string) {
  const read = () => page.locator('#backup-library-panel').evaluate(async panel => {
    const sample = () => {
      const port = document.scrollingElement!;
      const offset = port.scrollTop;
      const panelTop = panel.getBoundingClientRect().top;
      const margin = parseFloat(getComputedStyle(panel).scrollMarginTop) || 0;
      const padding = parseFloat(getComputedStyle(port).scrollPaddingTop) || 0;
      const expectedPanelTop = margin + padding;
      return { offset, panelTop, margin, padding, expectedPanelTop,
        blockStart: offset + panelTop - expectedPanelTop, maximum: port.scrollHeight - port.clientHeight };
    };
    const samples = [sample()];
    for (let frame = 0; frame < 2; frame++) {
      await new Promise<void>(resolve => requestAnimationFrame(() => resolve()));
      samples.push(sample());
    }
    return samples;
  });
  let samples: Awaited<ReturnType<typeof read>> = [];
  try {
    await expect.poll(async () => {
      samples = await read();
      return Math.max(...samples.map(sample => Math.abs(sample.panelTop - sample.expectedPanelTop)));
    }, { message: 'Browse reaches and stays at the library block-start destination after focus' }).toBeLessThanOrEqual(1);
    const endpoint = samples.at(-1)!;
    expect(endpoint.blockStart, 'Browse requires an offscreen document jump').toBeGreaterThan(20);
    expect(endpoint.blockStart, 'the intended panel block-start is inside the document scroll range')
      .toBeLessThan(endpoint.maximum);
    return endpoint.expectedPanelTop;
  } finally {
    await info.attach(label + ' library block-start', {
      body: JSON.stringify(samples), contentType: 'application/json',
    });
  }
}

function expectInstantBackupBrowse(jump: Awaited<ReturnType<typeof readScroll>>, expectedPanelTop: number) {
  const name = 'reduced-motion-scroll-js';
  expect(Math.abs(jump.immediate.top - jump.before.top), name + ' Browse jumps in the action task')
    .toBeGreaterThan(20);
  // Native anchoring can adjust the document offset as content above the
  // library reflows. The targeted panel must already be in the right place.
  expect(Math.abs(jump.immediate.targetTop - expectedPanelTop), name + ' Browse lands at block-start')
    .toBeLessThanOrEqual(1);
  expect(Math.abs(jump.frames[0].targetTop - expectedPanelTop), name + ' first frame keeps Browse at block-start')
    .toBeLessThanOrEqual(1);
}

guardedTest.describe('Motion acceptance · Backup intent scrolling', () => {
  guardedTest.beforeAll(({}, { config }) => requireIsolatedFixtureServer(config));

  for (const [intent, panelId, fieldId] of [
    ['save', 'backup-save-panel', 'backup-center-name'],
    ['browse', 'backup-library-panel', 'backup-search'],
  ] as const) {
    for (const reducedMotion of ['no-preference', 'reduce'] as const) {
      guardedTest('offscreen ' + intent + ' intent and focus · ' + reducedMotion, async ({ page }, info) => {
        await page.emulateMedia({ reducedMotion });
        const height = intent === 'save' ? 300 : 340;
        await page.setViewportSize({ width: 390, height });
        await armScroll(page, '#' + panelId);
        await page.goto('/backup?intent=' + intent);
        const field = page.locator('#' + fieldId);
        await expect(field).toBeFocused();
        const jump = await readScroll(page, info, intent);
        await expect(field).toBeInViewport({ ratio: 1 });
        let browsePanelTop: number | undefined;
        if (intent === 'browse') {
          browsePanelTop = await expectBrowseBlockStart(page, info, intent);
          await expect(field).toBeFocused();
          await expect(field).toBeInViewport({ ratio: 1 });
        }
        expect(jump.before.targetTop, 'real destination starts below the viewport').toBeGreaterThan(height);
        expect(jump.before.focus, 'focus follows the explicit initial jump').not.toBe(fieldId);
        const endpoint = await field.evaluate(node => ({
          top: node.getBoundingClientRect().top,
          navbar: document.querySelector('#navbar')!.getBoundingClientRect().bottom,
          offset: window.scrollY,
        }));
        expect(endpoint.top, 'focused input clears the fixed navbar').toBeGreaterThanOrEqual(endpoint.navbar);
        expect(Math.abs(endpoint.offset - jump.before.top), 'the destination requires a real jump').toBeGreaterThan(40);
        if (reducedMotion === 'reduce') {
          if (browsePanelTop === undefined) expectInstantVertical(jump, 'reduced-motion-scroll-js');
          else expectInstantBackupBrowse(jump, browsePanelTop);
        } else expect(jump.frames.some(sample => Math.abs(sample.top - jump.before.top) > 1 &&
          Math.abs(sample.top - endpoint.offset) > 2), 'ordinary intent has an interior offset').toBe(true);
      });
    }
  }

  guardedTest('reduced-motion-scroll-js · real browse rejects temporary smooth and then recovers', async ({ context }, info) => {
    const viewport = { width: 390, height: 340 };
    let knownPanelTop = 0;
    for (const arm of ['known-good', 'smooth', 'restored'] as const) {
      // A fresh tab starts with the context defaults. Apply the reduced
      // preference and handset dimensions on the tab that owns this arm.
      const tab = await context.newPage();
      const errors: string[] = [];
      tab.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
      tab.on('pageerror', error => errors.push(error.message));
      try {
        await tab.emulateMedia({ reducedMotion: 'reduce' });
        await tab.setViewportSize(viewport);
        await armScroll(tab, '#backup-library-panel', arm === 'smooth');
        expect((await tab.goto('/backup?intent=browse'))?.ok()).toBe(true);
        expect(await tab.evaluate(() => ({
          width: innerWidth, height: innerHeight,
          reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
        })), arm + ' runs with matching handset and preference').toEqual({ ...viewport, reducedMotion: true });
        const search = tab.locator('#backup-search');
        await expect(search).toBeFocused();
        await expect(search).toBeInViewport({ ratio: 1 });
        expect(await search.evaluate(input => input.getBoundingClientRect().top >=
          document.querySelector('#navbar')!.getBoundingClientRect().bottom), 'the focused search clears the fixed navbar')
          .toBe(true);
        const jump = await readScroll(tab, info, 'backup-browse-' + arm);
        expect(jump.before.targetTop, 'Browse starts below the actual viewport').toBeGreaterThan(viewport.height);
        const expectedPanelTop = await expectBrowseBlockStart(tab, info, 'backup-browse-' + arm);
        const verify = () => expectInstantBackupBrowse(jump, expectedPanelTop);
        if (arm === 'smooth') {
          expect(jump.frames.some(sample => sample.focus !== 'backup-search' &&
            Math.abs(sample.top - jump.before.top) > 1 && Math.abs(sample.targetTop - knownPanelTop) > 1),
          'smooth perturbation presents an interior scroll offset before focus').toBe(true);
          expect(verify).toThrow('reduced-motion-scroll-js');
        } else {
          verify();
          if (arm === 'known-good') knownPanelTop = jump.frames[0].targetTop;
          else expect(Math.abs(jump.frames[0].targetTop - knownPanelTop), 'restoration reaches the original rendered endpoint')
            .toBeLessThanOrEqual(1);
        }
        expect(errors, 'the intentional scroll mutation creates no application errors').toEqual([]);
      } finally {
        await tab.close();
      }
    }
  });
});



guardedTest.describe('Backup acceptance · Created date', () => {
  // The config pins the browser to UTC, where local time labelled GMT still reads right.
  // Kolkata is +05:30 with no daylight saving, so a mislabelled time shows (#843).
  guardedTest.use({ timezoneId: 'Asia/Kolkata' });

  guardedTest('list and detail show the local time the backup was saved', async ({ page, request }) => {
    const name = 'Created date ' + randomUUID();
    const saved = await apiData<Backup & { created_at: string }>(request, 'POST', backupApi, { name });
    const [, year, month, day, time] = saved.created_at.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/) ?? [];
    const shown = `${day}/${month}/${year}, ${time}`;

    await openLibrary(page, name);
    await expect(record(page, saved.id)).toContainText(shown);
    await selectBackup(page, saved);
    await expect(page.locator('#backup-detail-created')).toHaveText(`Created ${shown}`);
  });
});

guardedTest.describe('Motion acceptance · Backup alert paint', () => {
  guardedTest.beforeAll(({}, { config }) => requireIsolatedFixtureServer(config));

  guardedTest('real empty-save alert stays put and preserves the warning and enabled submit', async ({ page, request }, info) => {
    await setPlan(request, []);
    await page.goto('/backup');
    const submit = page.getByRole('button', { name: 'Save Current Program', exact: true });
    const alert = '#backup-save-empty-warning';
    await page.locator('#backup-center-name').fill('Motion empty warning fixture');
    await expect(page.locator(alert)).toBeHidden();
    await submit.scrollIntoViewIfNeeded();
    let submitted = false;
    page.on('request', req => {
      if (new URL(req.url()).pathname === '/api/backups' && req.method() === 'POST') submitted = true;
    });
    await armMotion(page, [alert]);
    await submit.click();
    const notice = page.getByRole('alert').and(page.locator(alert));
    await expect(notice).toContainText('Your active plan is empty');
    await expect(notice).toContainText('Click Save again to confirm');
    await expect(submit).toBeEnabled();
    expect(submitted, 'warning does not save on the first activation').toBe(false);
    const frames = await readMotion(page, info, 'backup-empty-save-alert');
    noNamedMotion(observed(frames, alert), /slideIn|fadeIn/i, 'actual notice has no decorative entrance');
    stationaryHover(frames, alert);
  });
});
