import { seedEffortHistory } from './effort-history';
import { randomUUID } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { expect, type APIRequestContext, type Page, type Route } from '@playwright/test';

export const backupApi = '/api/backups';
export const routine = 'GYM - Full Body - Workout A';
const backupRequestPath = /^\/api\/backups(?:\/\d+(?:\/restore)?)?$/;

export type BackupRow = {
  routine: string;
  exercise: string;
  sets: number;
  min_rep_range: number;
  max_rep_range: number;
  weight: number;
  rir?: number | null;
  rpe?: number | null;
  exercise_order?: number;
  superset_group?: string | null;
  execution_style?: string;
  time_cap_seconds?: number | null;
  emom_interval_seconds?: number | null;
  emom_rounds?: number | null;
};

export type Backup = {
  id: number;
  name: string;
  note: string | null;
  backup_type: 'manual' | 'auto';
  item_count: number;
  items: BackupRow[];
};

export type Write = { method: string; path: string; body: unknown };

export const backupRow = (exercise: string, weight: number): BackupRow => ({
  routine, exercise, sets: 3, min_rep_range: 6, max_rep_range: 8, weight,
  rir: 2, rpe: 8,
});

export const backupPath = (id: number) => `${backupApi}/${id}`;
export const restorePath = (id: number) => `${backupPath(id)}/restore`;
export const records = (page: Page) => page.locator('[data-role="backup-record"]');
export const record = (page: Page, id: number) =>
  page.locator(`[data-role="backup-record"][data-backup-id="${id}"]`);
export const search = (page: Page) => page.getByRole('searchbox', { name: 'Search backups' });
export const sort = (page: Page) => page.getByRole('combobox', { name: 'Sort backups' });
export const filter = (page: Page, name: string) =>
  page.getByRole('group', { name: 'Filter backups by type' }).getByRole('button', { name, exact: true });
export const panel = (page: Page) => page.locator('#backup-action-confirm');
export const confirm = (page: Page) => page.locator('#backup-action-confirm-btn');
export const cancel = (page: Page) => page.locator('#backup-action-cancel');
export const saveFirst = (page: Page) => page.locator('#backup-restore-save-first');
export const result = (page: Page) => page.locator('#backup-restore-result');
export const activeCount = (page: Page) => page.locator('#backup-active-count');

export async function apiData<T>(request: APIRequestContext, method: string, path: string, data?: unknown): Promise<T> {
  const response = await request.fetch(path, { method, ...(data === undefined ? {} : { data }) });
  const payload = await response.json();
  expect(response.ok(), `${method} ${path}: ${JSON.stringify(payload)}`).toBe(true);
  expect(payload).toMatchObject({ ok: true, status: 'success' });
  return payload.data;
}

export const detail = (request: APIRequestContext, id: number) => apiData<Backup>(request, 'GET', backupPath(id));
export const library = (request: APIRequestContext) => apiData<Backup[]>(request, 'GET', backupApi);
export const readPlan = (request: APIRequestContext) =>
  apiData<BackupRow[]>(request, 'GET', '/get_workout_plan');
export const readLog = (request: APIRequestContext) =>
  apiData<Array<Record<string, unknown>>>(request, 'GET', '/get_workout_logs');

export async function setPlan(request: APIRequestContext, rows: BackupRow[], historical = false) {
  await apiData(request, 'POST', '/clear_workout_log');
  await apiData(request, 'POST', '/clear_workout_plan');
  for (const row of rows) {
    const { rir, rpe, ...fields } = row;
    const { id } = await apiData<{ id: number }>(request, 'POST', '/add_exercise', historical ? fields : row);
    if (historical) seedEffortHistory('plan', { ...row, id }, [null, null], [rir ?? null, rpe ?? null]);
  }
  const plan = await readPlan(request);
  expect(plan).toHaveLength(rows.length);
  for (const row of rows) expect(plan).toContainEqual(expect.objectContaining(row));
  expect(await readLog(request)).toEqual([]);
  return plan;
}

export async function setPlanAndLog(
  request: APIRequestContext,
  rows = [
    backupRow('Bench Press', 103), backupRow('Dumbbell Bench Press', 39),
  ],
) {
  const plan = await setPlan(request, rows);
  await apiData(request, 'POST', '/export_to_workout_log');
  const exported = await readLog(request);
  expect(exported).toHaveLength(plan.length);
  for (const [index, row] of plan.entries()) {
    const matching = exported.find(entry => entry.exercise === row.exercise);
    expect(matching).toMatchObject({ routine: row.routine, planned_weight: row.weight });
    await apiData(request, 'POST', '/update_workout_log', {
      id: matching!.id, updates: { scored_weight: 36 + index, scored_min_reps: 7 + index },
    });
  }
  const log = await readLog(request);
  expect(log).toHaveLength(plan.length);
  for (const [index, row] of plan.entries()) {
    expect(log.find(entry => entry.exercise === row.exercise)).toMatchObject({
      planned_weight: row.weight,
      scored_weight: 36 + index,
      scored_min_reps: 7 + index,
    });
  }
  return { plan, log };
}

/** Compare all snapshot-owned row fields while ignoring the plan's regenerated record ID. */
export function expectPlanRows(plan: BackupRow[], source: BackupRow[]) {
  expect(plan).toHaveLength(source.length);
  for (const [index, item] of source.entries()) {
    const {
      routine, exercise, sets, min_rep_range, max_rep_range, weight, rir, rpe,
      exercise_order, superset_group, execution_style, time_cap_seconds, emom_interval_seconds, emom_rounds,
    } = item;
    expect(plan[index]).toMatchObject({
      routine, exercise, sets, min_rep_range, max_rep_range, weight, rir, rpe,
      exercise_order, superset_group,
      // The public Backup preview omits execution details. These fixtures use the standard defaults.
      execution_style: execution_style ?? 'standard',
      time_cap_seconds: time_cap_seconds ?? null,
      emom_interval_seconds: emom_interval_seconds ?? null,
      emom_rounds: emom_rounds ?? null,
    });
  }
}

export async function makeSnapshot(request: APIRequestContext, name: string, note: string) {
  const header = await apiData<Backup>(request, 'POST', backupApi, { name, note });
  expect(header).toMatchObject({ name, note, backup_type: 'manual' });
  expect(header.id).toBeGreaterThan(0);
  const source = await detail(request, header.id);
  expect(source).toMatchObject({ id: header.id, name, note, backup_type: 'manual', item_count: header.item_count });
  expect(source.items).toHaveLength(header.item_count);
  return source;
}

export async function makeLegacySnapshot(
  request: APIRequestContext,
  fixtureCase: 'partial' | 'all-skipped' | 'refused' | 'refused-with-rest' | 'legacy-auto' | 'contents-missing',
) {
  const token = randomUUID();
  const source = await makeSnapshot(request, `Acceptance ${fixtureCase} ${token}`, `Backup acceptance fixture ${token}`);
  return shapeLegacySnapshot(request, source, fixtureCase);
}

function runLegacyFixture(source: Backup, fixtureCase: 'partial' | 'all-skipped' | 'refused' | 'refused-with-rest' | 'legacy-auto' | 'contents-missing' | 'inspect') {
  const token = source.note?.match(/^Backup acceptance fixture ([0-9a-f-]+)$/)?.[1];
  expect(token, 'legacy edits require a newly minted API fixture note').toBeTruthy();
  const localPython = path.resolve('.venv', 'Scripts', 'python.exe');
  const python = process.platform === 'win32' ? localPython : 'python';
  const seeded = spawnSync(python, ['-B', path.join('e2e', 'scripts', 'seed_backup_acceptance_rows.py')], {
    input: JSON.stringify({ id: source.id, name: source.name, token, case: fixtureCase }),
    encoding: 'utf8',
    timeout: 10000,
  });
  expect(seeded.status, `legacy fixture ${fixtureCase}: ${seeded.stderr || seeded.error}`).toBe(0);
  return seeded.stdout;
}

export async function shapeLegacySnapshot(
  request: APIRequestContext,
  source: Backup,
  fixtureCase: 'partial' | 'all-skipped' | 'refused' | 'refused-with-rest' | 'legacy-auto' | 'contents-missing',
) {
  runLegacyFixture(source, fixtureCase);
  return detail(request, source.id);
}

export function inspectLegacySnapshot(source: Backup) {
  return JSON.parse(runLegacyFixture(source, 'inspect')) as {
    header: unknown[];
    items: Array<Record<string, unknown>>;
  };
}

export async function openLibrary(page: Page, term: string) {
  await page.goto('/backup');
  await expect(records(page).first()).toBeVisible();
  await search(page).fill(term);
}

export async function expectDetail(page: Page, backup: Backup) {
  await expect(page.locator('[data-role="backup-record"].is-selected')).toHaveAttribute('data-backup-id', String(backup.id));
  await expect(page.locator('#backup-detail-name')).toHaveText(backup.name);
  await expect(page.locator('#backup-detail-name')).toBeVisible();
  await expect(page.locator('#backup-detail-note')).toHaveText(backup.note ?? '');
}

export async function selectBackup(page: Page, backup: Backup) {
  await record(page, backup.id).click();
  await expectDetail(page, backup);
}

export async function launchAction(page: Page, type: 'restore' | 'delete', backup: Backup) {
  const launcher = page.locator(`#backup-detail-${type}`);
  await launcher.click();
  await expect(panel(page)).toBeVisible();
  await expect(panel(page)).toContainText(backup.name);
  await expect(confirm(page)).toHaveText(new RegExp(`Confirm ${type}`, 'i'));
  return launcher;
}

export function observeWrites(page: Page) {
  const writes: Write[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (!backupRequestPath.test(path) || request.method() === 'GET') return;
    writes.push({ path, method: request.method(), body: request.postDataJSON() });
  });
  return writes;
}

/** Leave a rejected request in the browser oracle without allowing it to change scratch data. */
export async function blockUnexpectedBackupWrites(page: Page) {
  let blocked = true;
  await page.route(url => backupRequestPath.test(url.pathname), route =>
    blocked && route.request().method() !== 'GET' ? route.abort('blockedbyclient') : route.fallback());
  return () => { blocked = false; };
}

export function waitForBackupResponse(page: Page, method: string, path: string) {
  return page.waitForResponse(response =>
    response.request().method() === method && new URL(response.url()).pathname === path);
}

/** A one-response gate. The real server has finished before the browser can see the response. */
export async function holdBackupResponse(
  page: Page,
  method: string,
  path: string,
  override?: (route: Route) => Promise<void>,
) {
  let release = () => {};
  const gate = new Promise<void>(resolve => { release = resolve; });
  let arrived = false;
  let status: number | undefined;
  await page.route(url => url.pathname === path, async route => {
    if (arrived || route.request().method() !== method) {
      await route.fallback();
      return;
    }
    if (override) {
      arrived = true;
      await gate;
      await override(route);
      return;
    }
    const response = await route.fetch({ maxRedirects: 0 });
    status = response.status();
    arrived = true;
    await gate;
    await route.fulfill({ response });
  });
  return {
    async waitUntilHeld() {
      await expect.poll(() => arrived, `${method} ${path} should reach the response gate`).toBe(true);
      if (!override) expect(status, `real ${method} ${path} at the gate`).toBe(200);
    },
    release,
    async settle() {
      const waiting = waitForBackupResponse(page, method, path);
      release();
      const response = await waiting;
      await response.finished();
      return response;
    },
  };
}

export const simultaneousFixture = async (request: APIRequestContext) => {
  const name = `Acceptance selection ${randomUUID()}`;
  await setPlan(request, [backupRow('Bench Press', 71)]);
  const a = await makeSnapshot(request, name, `${name} · Identity A · Bench`);
  await setPlan(request, [backupRow('Dumbbell Bench Press', 62)]);
  const b = await makeSnapshot(request, name, `${name} · Identity B · Dumbbell`);
  await setPlan(request, [backupRow('Bench Press', 53)]);
  const c = await makeSnapshot(request, name, `${name} · Identity C · Current`);
  expect(new Set([a.id, b.id, c.id]).size).toBe(3);
  return { a, b, c, name };
};

export async function awaitBackupUi(page: Page) {
  // Let the await chain after the last real fetch publish its DOM and focus changes.
  const rendered = () => page.evaluate(() => new Promise<void>(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
  }));
  await rendered();
  await expect(page.locator('#global-loading-indicator.active')).toHaveCount(0);
  await rendered();
}

export async function dispatchIfPresent(page: Page, ...selectors: string[]) {
  for (const selector of selectors) {
    const control = page.locator(selector);
    if (await control.count()) await control.dispatchEvent('click');
  }
}

export async function expectNoAvailableMutation(page: Page) {
  for (const id of [
    'backup-detail-restore', 'backup-detail-delete', 'backup-detail-edit-name', 'backup-detail-edit-note',
    'backup-action-confirm-btn', 'backup-restore-save-first',
  ]) {
    const control = page.locator(`#${id}`);
    if (await control.isVisible()) await expect(control).toBeDisabled();
  }
}

export async function captureVolumeEvents(page: Page) {
  await page.addInitScript(() => {
    const reasons: string[] = [];
    Reflect.set(window, '__backupRestoreVolumeEvents', reasons);
    document.addEventListener('workout-plan:volume-affecting-change', event => {
      if (event instanceof CustomEvent) reasons.push(event.detail.reason);
    });
  });
  return () => page.evaluate(() => Reflect.get(window, '__backupRestoreVolumeEvents') as string[]);
}
