/**
 * E2E Test: Body Composition (Issue #21)
 *
 * Smoke + save-flow coverage for the standalone /body_composition page.
 */
import type { Page, Route } from '@playwright/test';
import { test, expect } from './console-guard';
import { expectToast, ROUTES, SELECTORS, waitForBodyCompositionReady, waitForPageReady } from './fixtures';
import {
  BODY_FIELDS, type BodySnapshot, SNAPSHOT, SNAPSHOTS, bodyRows, createBodySnapshot,
  deleteBodySnapshots, listBodySnapshots, mixedBodyHistory, requireIsolatedFixtureServer, saveProfile, trend,
} from './body-composition-fixture';
import parityCases from './fixtures/body-fat-parity.json';

const ROUTE = ROUTES.BODY_COMPOSITION;

test.beforeAll(({}, { config }) => requireIsolatedFixtureServer(config));

test.beforeEach(async ({ request }) => {
  await saveProfile(request);
  await deleteBodySnapshots(request, (await listBodySnapshots(request)).map(snapshot => snapshot.id));
});

test.describe('Body Composition page', () => {
  test('navbar link routes to /body_composition', async ({ page }) => {
    await page.goto('/');
    await waitForPageReady(page);
    const navLink = page.locator('#nav-body-composition');
    await expect(navLink).toBeVisible();
    await navLink.click();
    // Wait for the navigation to commit first. `waitForLoadState('load')` is
    // defined against the *currently committed* document, so on an in-flight
    // navigation it resolves instantly against `/` — and the readiness
    // predicate then evaluates on `/`, where the attribute never exists. That
    // would be a strict weakening at this one site: an uncommitted navigation
    // kept the frame busy, so `networkidle` did wait here.
    await page.waitForURL(/\/body_composition/);
    await waitForBodyCompositionReady(page);
    await expect(page).toHaveURL(/\/body_composition/);
    await expect(page.locator('[data-page="body-composition"]')).toBeVisible();
  });

  test('renders form + empty trend with no snapshots', async ({ page }) => {
    await page.goto(ROUTE);
    await waitForBodyCompositionReady(page);
    await expect(page.locator('#bc-form')).toBeVisible();
    await expect(page.locator('[data-bc-trend-empty]')).toBeVisible();
    await expect(page.locator('[data-bc-empty]')).toBeVisible();
    // ACE band segments are rendered client-side once the JS module boots.
    await expect(page.locator('.bc-band-segment').first()).toBeVisible();
  });

  test('save snapshot adds row to history and updates trend', async ({ page }) => {
    await page.goto(ROUTE);
    await waitForBodyCompositionReady(page);

    await page.locator('#bc-neck').fill('38');
    await page.locator('#bc-waist').fill('85');

    // Live results should update before save.
    await expect(page.locator('[data-bc-bfp]')).not.toHaveText('—', { timeout: 5000 });
    await expect(page.locator('[data-bc-method-label]')).toHaveText('U.S. Navy method');
    await expect(page.locator('[data-bc-fat-mass]')).toHaveText('12.9 kg');
    await expect(page.locator('[data-bc-lean-mass]')).toHaveText('67.1 kg');
    const created = page.waitForResponse(response =>
      new URL(response.url()).pathname === SNAPSHOT && response.request().method() === 'POST');
    await page.locator('#bc-save').click();
    const saved = await created;
    expect(saved.ok()).toBe(true);
    const { data: snapshot } = await saved.json();
    await expectHistoryRow(page, snapshot);
    const html = await page.request.get(ROUTE);
    expect(html.status()).toBe(200);
    expect(await readSsrRows(page, await html.text())).toEqual([expectedRow(snapshot)]);

    const rows = page.locator('[data-bc-history-body] tr');
    await expect(rows).toHaveCount(1, { timeout: 5000 });
    await expect(page.locator('[data-bc-empty]')).toBeHidden();
    await expect(page.locator('[data-bc-trend-empty]')).toBeHidden();

    const polyline = page.locator('[data-bc-trend-line]');
    await expect(polyline).toHaveAttribute('points', /\d/);

    // Delete the row and confirm the empty state returns.
    await rows.first().locator('[data-bc-delete]').click();
    await expect(page.locator('[data-bc-history-body] tr')).toHaveCount(0, { timeout: 5000 });
    await expect(page.locator('[data-bc-empty]')).toBeVisible();
    await expect(page.locator('[data-bc-trend-empty]')).toBeVisible();
    await expect(polyline).toHaveAttribute('points', '');
    expect(await listBodySnapshots(page.request)).toEqual([]);
  });

  test('BMI fallback shows when tape fields are blank', async ({ page }) => {
    await page.goto(ROUTE);
    await waitForBodyCompositionReady(page);
    await expect(page.locator('[data-bc-method-label]')).toHaveText('BMI method (fallback)');
    await expect(page.locator('[data-bc-bfp]')).not.toHaveText('—');
  });

  test('JS preview matches Python persisted Navy BFP within rounding', async ({ page }) => {
    await page.goto(ROUTE);
    await waitForBodyCompositionReady(page);

    await page.locator('#bc-neck').fill('38');
    await page.locator('#bc-waist').fill('85');

    const previewText = await page.locator('[data-bc-bfp]').textContent();
    const previewMatch = previewText?.match(/([\d.]+)\s*%/);
    expect(previewMatch, `expected BFP preview text, got "${previewText}"`).not.toBeNull();
    const previewValue = Number(previewMatch![1]);

    await page.locator('#bc-save').click();
    await expect(page.locator('[data-bc-history-body] tr')).toHaveCount(1, { timeout: 5000 });

    const listResp = await page.request.get('/api/body_composition/snapshots');
    expect(listResp.ok()).toBeTruthy();
    const payload = await listResp.json();
    const snap = payload?.data?.[0];
    expect(snap, 'snapshot list should not be empty').toBeTruthy();
    expect(snap.bfp_navy, 'Navy BFP should be persisted').not.toBeNull();

    // JS displays bfp.toFixed(1); server stores the raw float. They must
    // round-trip to within ±0.05 % BFP — anything larger means the JS and
    // Python formulas have drifted.
    expect(Math.abs(previewValue - Number(snap.bfp_navy.toFixed(1)))).toBeLessThanOrEqual(0.05);
  });

  for (const parityCase of parityCases) {
    test(`shared JS/Python parity: ${parityCase.id}`, async ({ page }) => {
      const profileResp = await page.request.post('/api/user_profile', {
        data: {
          gender: parityCase.profile.gender,
          age: parityCase.profile.age,
          height_cm: parityCase.profile.height_cm,
          weight_kg: parityCase.profile.weight_kg,
          experience_years: 5,
        },
      });
      expect(profileResp.ok(), 'parity profile seed must succeed').toBeTruthy();

      await page.goto(ROUTE);
      await waitForBodyCompositionReady(page);
      if (parityCase.tape) {
        await page.locator('#bc-neck').fill(String(parityCase.tape.neck_cm));
        await page.locator('#bc-waist').fill(String(parityCase.tape.waist_cm));
        if ('hip_cm' in parityCase.tape) {
          await page.locator('#bc-hip').fill(String(parityCase.tape.hip_cm));
        }
      }

      await expect(page.locator('[data-bc-method-label]')).toHaveText(parityCase.expected.method);
      await expect(page.locator('[data-bc-bfp]')).toHaveText(`${parityCase.expected.bfp.toFixed(1)} %`);
      await expect(page.locator('[data-bc-bmi]')).toHaveText(parityCase.expected.bmi.toFixed(1));
      await expect(page.locator('[data-bc-band-label]')).toHaveText(parityCase.expected.ace);
      await expect(page.locator('[data-bc-band-tick]')).toBeVisible();
      await expect(page.locator('[data-bc-jp-current]')).toHaveText(
        `${parityCase.expected.bfp.toFixed(1)} %`,
      );
      await expect(page.locator('[data-bc-jp-ideal]')).toHaveText(
        `${parityCase.expected.jackson_pollock_ideal.toFixed(1)} %`,
      );
    });
  }
});

test.describe('Body Composition initial readiness', () => {
  test('exposes the initial snapshot fetch until it has rendered', async ({ page }) => {

    // Seed a profile and one snapshot, so the render this test waits for has
    // something to draw. With an empty history `renderTrend()` leaves the
    // server-rendered empty state as it found it, and the post-release
    // assertion could not tell a completed render from no render at all.
    const profileResp = await page.request.post('/api/user_profile', {
      data: { gender: 'M', age: 30, height_cm: 180, weight_kg: 80, experience_years: 5 },
    });
    expect(profileResp.ok(), 'profile seed must succeed').toBeTruthy();
    const snapResp = await page.request.post('/api/body_composition/snapshot', {
      data: { neck_cm: 38, waist_cm: 85, hip_cm: null, notes: null },
    });
    expect(snapResp.ok(), 'snapshot seed must succeed').toBeTruthy();

    let markRequestStarted!: () => void;
    const requestStarted = new Promise<void>((resolve) => {
      markRequestStarted = resolve;
    });
    let releaseSnapshots!: () => void;
    const snapshotsRelease = new Promise<void>((resolve) => {
      releaseSnapshots = resolve;
    });

    await page.route('**/api/body_composition/snapshots', async (route) => {
      markRequestStarted();
      await snapshotsRelease;
      await route.continue();
    });

    await page.goto(ROUTE);
    await requestStarted;

    // The marker is present while the fetch is genuinely in flight...
    const root = page.locator('html');
    await expect(root).toHaveAttribute('data-body-composition-history-busy', '1');

    // ...and the helper does not settle while it is. This is the assertion that
    // makes the helper a real wait rather than a no-op: without the marker it
    // would resolve here, on a page whose history has not arrived.
    //
    // Deliberately NOT `expect.poll(() => readySettled).toBe(false)`. `poll`
    // succeeds on its first satisfying observation, so it passes the instant it
    // sees `false` — which is also what it sees when the helper is about to
    // resolve a microtask later. It cannot distinguish "blocked" from "not
    // settled yet", and a no-op helper survives it. Yielding across two full
    // CDP round trips gives a no-op every chance to resolve, then the state is
    // read once, synchronously. No hard wait is involved.
    let readySettled = false;
    const ready = waitForBodyCompositionReady(page).then(() => {
      readySettled = true;
    });
    await page.evaluate(() => new Promise(requestAnimationFrame));
    await page.evaluate(() => new Promise(requestAnimationFrame));
    expect(
      readySettled,
      'the helper resolved while the snapshot fetch was still blocked',
    ).toBe(false);

    releaseSnapshots();
    await ready;

    // Non-retrying reads FIRST. An auto-retrying matcher here would absorb up
    // to its timeout of "the render finished shortly after the helper
    // returned", which is precisely the failure being tested — a marker cleared
    // before renderTrend() ran would still go green.
    const busyAfter = await page.locator('html').getAttribute('data-body-composition-history-busy');
    const points = await page.locator('[data-bc-trend-line]').getAttribute('points');
    expect(busyAfter, 'the marker must be removed, not set to another value').toBeNull();
    expect(points ?? '', 'the trend line must be drawn by the initial render').toMatch(/\d/);

    // Retrying assertions afterwards, where absorbing a late update is harmless.
    await expect(page.locator('[data-bc-trend-empty]')).toBeHidden();
  });
});

const HISTORY_BUSY = 'data-body-composition-history-busy';
const MIXED_TREND = '6.00,10.00 160.00,43.85 314.00,110.00';
const UNAVAILABLE = 'Body history acceptance service unavailable';
const HISTORY_UNAVAILABLE = /(?:history|trend).*(?:unavailable|could not|failed)|(?:unavailable|could not|failed).*(?:history|trend)/i;
const snapshotName = (snapshot: BodySnapshot) => 'Delete snapshot from ' + snapshot.captured_at;
const unavailableInHistory = (page: Page) => page.locator('[data-section="snapshot history"]').getByText(HISTORY_UNAVAILABLE);
const rowIds = (page: Page) => bodyRows(page).evaluateAll(rows =>
  rows.map(row => Number(row.getAttribute('data-bc-snapshot-id'))));

function expectedRow(snapshot: BodySnapshot) {
  const format = (value: number | null, unit: string) => value === null ? '—' : value.toFixed(1) + ' ' + unit;
  return {
    id: String(snapshot.id), labels: BODY_FIELDS,
    values: [snapshot.captured_at, format(snapshot.bfp_navy, '%'), format(snapshot.bfp_bmi, '%'),
      format(snapshot.lean_mass_kg, 'kg'), format(snapshot.fat_mass_kg, 'kg')],
    action: snapshotName(snapshot),
  };
}

function readSsrRows(page: Page, html: string) {
  return page.evaluate(source => {
    const document = new DOMParser().parseFromString(source, 'text/html');
    return Array.from(document.querySelectorAll<HTMLTableRowElement>('[data-bc-history-body] tr')).map(row => ({
      id: row.dataset.bcSnapshotId,
      labels: Array.from(row.cells, cell => cell.dataset.label),
      values: Array.from(row.cells).slice(0, -1).map(cell => cell.textContent?.trim()),
      action: row.querySelector('button[data-bc-delete]')?.getAttribute('aria-label'),
    }));
  }, html);
}

async function expectHistoryRow(page: Page, snapshot: BodySnapshot) {
  const expected = expectedRow(snapshot);
  const row = bodyRows(page).and(page.locator('[data-bc-snapshot-id="' + expected.id + '"]'));
  await expect(row).toBeVisible();
  const cells = row.locator('td');
  expect(await cells.evaluateAll(nodes => nodes.map(node => node.getAttribute('data-label')))).toEqual(expected.labels);
  for (const [index, value] of expected.values.entries()) await expect(cells.nth(index)).toHaveText(value);
  await expect(row.getByRole('button', { name: expected.action, exact: true })).toBeVisible();
}

async function openBody(page: Page) {
  await page.goto(ROUTE);
  return waitForBodyCompositionReady(page);
}

function countBodyWrites(page: Page) {
  const writes: string[] = [];
  page.on('request', request => {
    const pathname = new URL(request.url()).pathname;
    if (pathname === SNAPSHOT || pathname.startsWith(SNAPSHOTS + '/')) {
      writes.push(request.method() + ' ' + pathname);
    }
  });
  return writes;
}

async function holdInitialHistory(page: Page, reject = false) {
  let heldRequestId: string | undefined;
  let captured: BodySnapshot[] = [];
  let release = () => {};
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route(url => url.pathname === SNAPSHOTS, async route => {
    const requestId = route.request().headers()['x-request-id'];
    if (heldRequestId !== undefined) {
      if (reject && heldRequestId === requestId) await failBodyRequest(route);
      else await route.continue();
      return;
    }
    heldRequestId = requestId;
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    captured = (await response.json()).data;
    await gate;
    if (reject) await failBodyRequest(route);
    else await route.fulfill({ response });
  });
  return { release, wait: () => expect.poll(() => captured.map(snapshot => snapshot.id)) };
}

test('decimal tape edits, partial feedback, category band and references stay usable', async ({ page }) => {
  await saveProfile(page.request, { gender: 'F', age: 42, height_cm: 165, weight_kg: 60 });
  await openBody(page);
  const waist = page.getByLabel('Waist (cm)');
  const hip = page.getByLabel('Hip (cm)');
  const writes = countBodyWrites(page);
  await page.getByLabel('Neck (cm)').fill('32.2');
  await waist.fill('70.8');
  await expect(hip).toBeVisible();
  await expect(page.locator('#bc-form-error')).toContainText(/neck, waist, and hip/i);
  await expect(page.locator('#bc-form-error')).toBeVisible();
  await expect(page.locator('[data-bc-method-label]')).toHaveText('BMI method (fallback)');
  await page.locator('#bc-save').click();
  await expect(hip).toBeFocused();
  expect(writes).toEqual([]);
  await hip.fill('95.4');
  await expect(page.locator('#bc-form-error')).toBeHidden();
  await expect(page.locator('[data-bc-bfp]')).toHaveText('25.4 %');
  await expect(page.locator('[data-bc-fat-mass]')).toHaveText('15.2 kg');
  await expect(page.locator('[data-bc-lean-mass]')).toHaveText('44.8 kg');
  await expect(page.locator('[data-bc-band-label]')).toHaveText('Average');
  const band = await page.locator('.bc-band-segment').evaluateAll(segments =>
    segments.map(segment => [segment.getAttribute('data-band-label'), getComputedStyle(segment).backgroundColor]));
  expect(band).toEqual([
    ['Essential fat', 'rgb(108, 140, 255)'], ['Athletes', 'rgb(54, 179, 126)'],
    ['Fitness', 'rgb(243, 193, 67)'], ['Average', 'rgb(239, 139, 59)'], ['Obese', 'rgb(208, 77, 77)'],
  ]);
  await expect(page.locator('[data-bc-band-tick]')).toBeVisible();
  await page.getByText('How to measure', { exact: true }).click();
  await expect(page.getByText(/largest horizontal hip circumference/i)).toBeVisible();
  const citation = page.getByText(/Hodgdon & Beckett, 1984/);
  await expect(citation).toBeVisible();
  await expect(citation).toContainText('American Council on Exercise');
  await expect(citation).toContainText('Ideal Body Fat Percentages by Age');
});

test('the main Body estimate shows one percent unit in the accepted headline style', async ({ page }) => {
  await openBody(page);
  const amount = page.locator('[data-bc-bfp]');
  await expect(amount).toHaveText('21.2 %');
  const headline = amount.locator('..');
  expect((await headline.innerText()).match(/%/g)).toHaveLength(1);
  await expect(headline.getByText(/^body fat(?: estimate)?$/i)).toBeVisible();
  await expect(amount).toHaveCSS('font-size', '24px');
  await expect(amount).toHaveCSS('font-weight', '600');
});

test('the inserted half-tie BMI value matches the same snapshot in server HTML', async ({ page }) => {
  await saveProfile(page.request, { age: 20, height_cm: 200, weight_kg: 89.5 });
  await openBody(page);
  await page.locator('#bc-save').click();
  await expect(bodyRows(page)).toHaveCount(1);
  const [snapshot] = await listBodySnapshots(page.request);
  expect(snapshot.bfp_navy).toBeNull();
  expect(snapshot.bfp_bmi).toBe(15.25);
  const inserted = await bodyRows(page).locator('td[data-label="BFP (BMI)"]').innerText();
  expect(inserted).toBe('15.3 %');
  const html = await page.request.get(ROUTE);
  expect(html.status()).toBe(200);
  const [persisted] = await readSsrRows(page, await html.text());
  expect(persisted.id).toBe(String(snapshot.id));
  expect(persisted.values[2]).toBe('15.3 %');
});

test('real dated rows and the mixed Navy/BMI trend survive a missing age', async ({ page }) => {
  const history = await mixedBodyHistory(page.request);
  await saveProfile(page.request, { age: null });
  const writes = countBodyWrites(page);
  await openBody(page);
  expect(await rowIds(page)).toEqual(history.map(snapshot => snapshot.id));
  await expect(trend(page)).toHaveAttribute('points', MIXED_TREND);
  const profileLink = page.locator('[data-section="missing-demographics"]').getByRole('link', { name: 'User Profile' });
  await expect(profileLink).toBeVisible();
  for (const metric of ['bfp', 'fat-mass', 'lean-mass', 'bmi', 'band-label', 'jp-current', 'jp-ideal']) {
    await expect(page.locator('[data-bc-' + metric + ']')).toHaveText('—');
  }
  await expect(page.locator('#bc-save')).toBeEnabled();
  await page.locator('#bc-save').click();
  await expectToast(page, /complete your user profile/i);
  expect(writes).toEqual([]);
  expect(await listBodySnapshots(page.request)).toEqual(history);
  await profileLink.click();
  await expect(page).toHaveURL(/\/user_profile$/);
});

test('tied dates keep descending IDs in server-rendered rows and preserve all history fields', async ({ page }) => {
  const date = '2026-03-10T08:00:00Z';
  const first = await createBodySnapshot(page.request, date);
  const earlier = await createBodySnapshot(page.request, '2026-01-10T08:00:00Z', 96);
  const second = await createBodySnapshot(page.request, date, 85);
  expect(second.id).toBeGreaterThan(first.id);
  await openBody(page);
  expect(await rowIds(page)).toEqual([second.id, first.id, earlier.id]);
  const html = await page.request.get(ROUTE);
  expect(html.status()).toBe(200);
  expect(await readSsrRows(page, await html.text())).toEqual([second, first, earlier].map(expectedRow));
  for (const snapshot of [second, first, earlier]) await expectHistoryRow(page, snapshot);
});

test('a held initial history response cannot repaint a deleted point', async ({ page }) => {
  const history = await mixedBodyHistory(page.request);
  const [newest, middle, oldest] = history;
  const initial = await holdInitialHistory(page);
  const writes = countBodyWrites(page);
  try {
    await page.goto(ROUTE);
    await initial.wait().toEqual(history.map(snapshot => snapshot.id));
    await expect(page.locator('html')).toHaveAttribute(HISTORY_BUSY, '1');
    await page.getByRole('button', { name: snapshotName(newest), exact: true }).press('Enter');
    await expect(bodyRows(page)).toHaveCount(2);
    await expect(trend(page)).toHaveAttribute('points', '6.00,10.00 314.00,110.00');
    await expect(page.locator('html')).toHaveAttribute(HISTORY_BUSY, '1');
    initial.release();
    await openReadyHistory(page);
    expect(await trend(page).getAttribute('points')).toBe('6.00,10.00 314.00,110.00');
    expect(await rowIds(page)).toEqual([middle.id, oldest.id]);
    expect(writes).toEqual(['DELETE ' + SNAPSHOTS + '/' + newest.id]);
    expect(await listBodySnapshots(page.request)).toEqual([middle, oldest]);
  } finally {
    initial.release();
  }
});

test('a held initial history response cannot clear either last-row empty message', async ({ page }) => {
  const snapshot = await createBodySnapshot(page.request, '2026-03-10T08:00:00Z', 85);
  const initial = await holdInitialHistory(page);
  const historyEmpty = page.locator('[data-bc-empty]');
  const trendEmpty = page.locator('[data-bc-trend-empty]');
  try {
    await page.goto(ROUTE);
    await initial.wait().toEqual([snapshot.id]);
    const refreshed = page.waitForResponse(response =>
      new URL(response.url()).pathname === SNAPSHOTS && response.status() === 200);
    await page.getByRole('button', { name: snapshotName(snapshot), exact: true }).press('Enter');
    expect((await (await refreshed).json()).data).toEqual([]);
    await expect(bodyRows(page)).toHaveCount(0);
    await expect(historyEmpty).toBeVisible();
    await expect(trendEmpty).toBeVisible();
    expect(await listBodySnapshots(page.request)).toEqual([]);
    initial.release();
    await openReadyHistory(page);
    expect(await historyEmpty.isVisible()).toBe(true);
    expect(await trendEmpty.isVisible()).toBe(true);
    expect(await trend(page).getAttribute('points')).toBe('');
  } finally {
    initial.release();
  }
});

const openReadyHistory = (page: Page) => waitForBodyCompositionReady(page);

function failBodyRequest(route: Route) {
  return route.fulfill({
    status: 503, json: { ok: false, status: 'error', error: { code: 'INTERNAL_ERROR', message: UNAVAILABLE } },
  });
}

test.describe('Body Composition explicit HTTP failures', () => {
  const requestId = '\\[req_[0-9a-z_]+\\]';
  const url = SNAPSHOTS + '(?:/[0-9]+)?';
  test.use({ consoleAllowlist: { expected: [
    { match: 'Failed to load resource: the server responded with a status of 503 (Service Unavailable)',
      reason: 'Chromium reports deliberate Body Composition fixture HTTP 503s' },
    { match: new RegExp('^' + requestId + ' API Error: \\{url: ' + url + ', method: (?:GET|DELETE), status: 503, error: Object\\}$'),
      reason: 'fetch-wrapper reports each deliberate Body snapshot fixture failure' },
    { match: new RegExp('^' + requestId + ' API Error \\(final\\): \\{url: ' + url + ', method: (?:GET|DELETE), error: Object\\}$'),
      reason: 'fetch-wrapper reports the final deliberate Body snapshot fixture failure' },
  ] } });

  test('failed Delete preserves its row and focus, then successful Delete repairs lost focus', async ({ page }) => {
    const [newest, middle, oldest] = await mixedBodyHistory(page.request);
    await openBody(page);
    const newestDelete = page.getByRole('button', { name: snapshotName(newest), exact: true });
    const target = SNAPSHOTS + '/' + newest.id;
    const writes = countBodyWrites(page);
    const matchesTarget = (url: URL) => url.pathname === target;
    await page.route(matchesTarget, failBodyRequest);
    await newestDelete.press('Enter');
    await expectToast(page, UNAVAILABLE);
    await expect(newestDelete).toBeFocused();
    expect(await rowIds(page)).toEqual([newest.id, middle.id, oldest.id]);
    expect((await listBodySnapshots(page.request)).map(snapshot => snapshot.id)).toEqual([newest.id, middle.id, oldest.id]);
    await page.unroute(matchesTarget);
    await newestDelete.press('Enter');
    await expect(bodyRows(page)).toHaveCount(2);
    expect(writes).toEqual(['DELETE ' + target, 'DELETE ' + target]);
    const focused = page.locator('[data-section="snapshot history"] :focus');
    await expect(focused).toHaveCount(1);
  });

  test('a held initial failure cannot overwrite the successful Save plot', async ({ page }) => {
    const [newest] = await mixedBodyHistory(page.request);
    const initial = await holdInitialHistory(page, true);
    try {
      await page.goto(ROUTE);
      const before = await listBodySnapshots(page.request);
      await initial.wait().toEqual(before.map(snapshot => snapshot.id));
      await expect(page.locator('html')).toHaveAttribute(HISTORY_BUSY, '1');
      await page.locator('#bc-save').click();
      await expect(bodyRows(page)).toHaveCount(4);
      const committed = await listBodySnapshots(page.request);
      expect(committed).toHaveLength(4);
      expect(committed[1].id).toBe(newest.id);
      await expect(trend(page)).toHaveAttribute('points', '6.00,10.00 108.67,43.85 211.33,110.00 314.00,43.85');
      await expectToast(page, 'Snapshot saved.');
      const failed = page.waitForResponse(response =>
        new URL(response.url()).pathname === SNAPSHOTS && response.status() === 503);
      initial.release();
      await failed;
      await openReadyHistory(page);
      expect(await trend(page).getAttribute('points')).toBe('6.00,10.00 108.67,43.85 211.33,110.00 314.00,43.85');
      await expect(unavailableInHistory(page)).toBeHidden();
      expect(await page.locator(SELECTORS.TOAST_BODY).innerText()).toBe('Snapshot saved.');
      expect(await rowIds(page)).toEqual(committed.map(snapshot => snapshot.id));
    } finally {
      initial.release();
    }
  });

  test('a current post-Delete history failure keeps committed rows and replaces stale chart with local feedback', async ({ page }) => {
    const [newest, middle, oldest] = await mixedBodyHistory(page.request);
    await openBody(page);
    await expect(trend(page)).toHaveAttribute('points', MIXED_TREND);
    await page.route(url => url.pathname === SNAPSHOTS, failBodyRequest);
    await page.getByRole('button', { name: snapshotName(newest), exact: true }).press('Enter');
    await expect(bodyRows(page)).toHaveCount(2);
    await expect(page.locator('html')).not.toHaveAttribute(HISTORY_BUSY, '1');
    expect(await listBodySnapshots(page.request)).toEqual([middle, oldest]);
    const unavailable = unavailableInHistory(page);
    await expect(unavailable).toBeVisible();
    expect(await unavailable.evaluate(node =>
      !!node.closest('[role="status"], [role="alert"], [aria-live="polite"], [aria-live="assertive"]'))).toBe(true);
    await expect(page.locator('[data-bc-empty]')).toBeHidden();
    if (await page.locator('[data-bc-trend-svg]').isVisible()) {
      await expect(trend(page)).not.toHaveAttribute('points', MIXED_TREND);
    }
  });
});
