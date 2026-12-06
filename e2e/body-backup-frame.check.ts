import AxeBuilder from '@axe-core/playwright';
import type { Locator, Page } from '@playwright/test';
import path from 'node:path';
import { expect, ROUTES, test } from './strict-fixtures';
import { waitForBodyCompositionReady } from './fixtures';
import { BODY_FIELDS, deleteBodySnapshots, listBodySnapshots, saveProfile, trend } from './body-composition-fixture';
import { BACKUP_FIELDS, readSmallTable } from './body-backup-table';
import {
  type FramePass, type FrameRead, expectFrameRun, expectNoThemedUiSelectors, fontsLoaded,
  installFrameSettings, openFramePass, readFrame, readStylesheets, sharedChecks, THEMES, writeMetrics,
} from './frame-check';
import { waitForVisualReady } from './visual-helpers';

const BODY_PANELS = '[data-section="body fat calculator"], [data-section="snapshot history"], [data-section="missing-demographics"]';
const BACKUP_PANELS = '[aria-label="Backup overview"], #backup-save-panel, #backup-library-panel, ' +
  '[data-testid="backup-center-detail"]:not(#backup-library-panel [data-testid="backup-center-detail"])';

const WIDTHS = [320, 360, 390, 767, 768, 1359, 1360, 1440];
// 2560 px at scale 6 is the widest uncapped frame (#848); C1 to C5 judge it like the rest.
const PASSES: FramePass[] = [
  ...WIDTHS.flatMap(width =>
    (width < 390 ? [8] : [6, 8]).flatMap(scale => THEMES.map(theme => ({ width, scale, theme })))),
  ...THEMES.map(theme => ({ width: 2560, scale: 6, theme })),
];
const PHONES = PASSES.filter(pass => pass.width <= 390 && pass.scale === 8);
const BACKUP_NAME = 'Long name for a program snapshot with strength and hypertrophy blocks';
const LONG_EXERCISE = 'Cable Standing Single Arm Internally Rotated Incline Chest Fly';

async function glyph(selector: Locator, name: string) {
  const icons = selector.locator('i.fa-' + name);
  return (await icons.count()) > 0 && (await icons.evaluateAll(nodes => nodes.map(node => {
    const style = getComputedStyle(node, '::before');
    const box = node.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && style.fontFamily.includes('Font Awesome') &&
      /^"[^"]+"$/.test(style.content) &&
      document.fonts.check(style.fontWeight + ' ' + style.fontSize + ' ' + style.fontFamily, style.content.slice(1, -1));
  }))).some(Boolean);
}

async function phoneControl(control: Locator) {
  if (!await control.isVisible()) return false;
  await control.scrollIntoViewIfNeeded();
  const geometry = await control.evaluate(node => {
    const box = node.getBoundingClientRect();
    const min = Math.floor(44 * (node as HTMLElement).currentCSSZoom * 64) / 64;
    return box.width >= min && box.height >= min && box.left >= -1 &&
      box.right <= document.documentElement.clientWidth + 1 && box.top >= 0 && box.bottom <= window.innerHeight;
  });
  if (!geometry) return false;
  try {
    await control.click({ trial: true, timeout: 2_000 });
    return true;
  } catch {
    return false;
  }
}

async function paints(locator: Locator) {
  return await locator.count() === 1 && locator.evaluate(el => {
    const box = el.getBoundingClientRect();
    return box.width > 1 && box.height > 1 &&
      el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  });
}

async function withStyle(locator: Locator, property: string, value: string, inspect: () => Promise<boolean>) {
  const old = await locator.getAttribute('style');
  try {
    await locator.evaluate((el, { property, value }) =>
      (el as HTMLElement).style.setProperty(property, value, 'important'), { property, value });
    return await inspect();
  } finally {
    await locator.evaluate((el, style) => style === null ? el.removeAttribute('style') : el.setAttribute('style', style), old);
  }
}

async function scan(page: Page) {
  const result = await new AxeBuilder({ page }).include('#main-content')
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(result.passes.length).toBeGreaterThan(0);
  return result.violations.map(rule => ({ id: rule.id, targets: rule.nodes.flatMap(node => node.target) }));
}

async function screenshot(page: Page, directory: string, state: string, pass: FramePass) {
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
  await waitForVisualReady(page, { name: '' });
  await page.screenshot({ path: path.join(directory, [state, pass.width, pass.scale, pass.theme].join('-') + '.png'), fullPage: true });
}

function selectedFrame(pass: FramePass) {
  return [390, 768, 1440].includes(pass.width) && pass.scale === 6 ||
    pass.width <= 390 && pass.scale === 8;
}

test('ordinary Body Composition and Backup Center frame contract', async ({ page, baseURL }) => {
  const run = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  const body = process.env.FRAME_ROUTE === 'body_composition';
  const route = body ? ROUTES.BODY_COMPOSITION : ROUTES.BACKUP;
  const root = page.locator(body ? '[data-bc-app]' : '[data-testid="backup-center-page"]');
  const header = root.locator('header:has(h1), .ui-page-header').first();
  const selectors = { header: 'header:has(h1), .ui-page-header', panels: body ? BODY_PANELS : BACKUP_PANELS };
  const frames: Array<FramePass & FrameRead> = [];
  const evidence: object[] = [];
  const checks: { label: string; passed: boolean }[] = [];
  const tableSelector = body ? '.bc-table' : '.backup-detail-table';
  const table = root.locator(tableSelector);
  const detail = root.locator('[data-testid="backup-center-detail"]');
  const restore = root.locator('#backup-detail-restore');
  const confirm = root.locator('#backup-action-confirm-btn');
  const warning = root.locator(body ? '[data-section="missing-demographics"]' : '#backup-action-confirm');
  const aceTick = root.locator('[data-bc-band-tick]');

  if (body) {
    await saveProfile(page.request, { gender: 'F', age: 42, height_cm: 165, weight_kg: 60 });
    expect((await listBodySnapshots(page.request)).map(row => row.id)).toEqual([3, 2, 1]);
  } else {
    const response = await page.request.get('/api/backups/7361');
    expect(response.status()).toBe(200);
    const payload = await response.json();
    expect(payload.data.items).toMatchObject([{ exercise: LONG_EXERCISE, weight: 0, rir: 0, rpe: null },
      { exercise: 'Barbell Bench Press', weight: 62.5, rir: null, rpe: 8.5 }]);
  }

  async function measure(pass: FramePass, state: string) {
    const record = (label: string, passed: boolean) => checks.push({
      label: [state, pass.width, pass.scale, pass.theme, label].join(' / '), passed,
    });
    if (body) await waitForBodyCompositionReady(page);
    await fontsLoaded(page);
    const frame = await readFrame(page, selectors);
    frames.push({ ...pass, ...frame });
    const separateDetail = !body && await detail.evaluate(el => !el.closest('#backup-library-panel'));
    record('header and outer panel count', frame.edges.length ===
      (body ? (state === 'missing profile' ? 4 : 3) : (separateDetail ? 5 : 4)));
    record('shared page frame', await root.evaluate(el => !!el.closest('.ui-page-frame') || !!el.querySelector('.ui-page-frame')));
    record('route header glyph', await glyph(header, body ? 'ruler' : 'folder-open'));
    if (!body) {
      const overview = root.getByRole('region', { name: 'Backup overview' });
      const stats = overview.locator('#backup-active-count, #backup-total-count, #backup-manual-count, #backup-auto-count');
      record('four stats in one shared panel', await overview.count() === 1 && await stats.count() === 4 &&
        await stats.evaluateAll(nodes => {
          const panel = nodes[0].closest('.ui-panel');
          return !!panel && nodes.every(node => node.closest('.ui-panel') === panel);
        }));
    }

    if (state === 'populated') {
      const counts = body ? 3 : 2;
      const fields = body ? BODY_FIELDS : BACKUP_FIELDS;
      const numeric = body ? [1, 2, 3, 4] : [2, 3, 4, 5, 6];
      const cards = pass.width < 768;
      const geometry = await readSmallTable(table, fields, counts, cards, numeric);
      evidence.push({ ...pass, state, geometry, frame });
      record('all data rows and painted fields', geometry.rows === counts && geometry.orderedFields);
      record('all ordered native headings and matching representation', geometry.orderedHeaders);
      if (cards) {
        const counts = await Promise.all(fields.map(name =>
          table.getByRole('columnheader', { name, exact: true }).count()));
        record('all native column headings are accessible by name', counts.every(count => count === 1));
      }
      record('separator contrasts at least 3:1', geometry.separator >= 3);
      record('actual pane fits the full table', geometry.paneWidth > 0 && geometry.tableWidth <= geometry.paneWidth + 1);
      if (body) {
        const calculator = await root.locator('[data-section="body fat calculator"]').evaluate(panel => {
          const outer = panel.getBoundingClientRect();
          const form = panel.querySelector('#bc-form')!.getBoundingClientRect();
          const result = panel.querySelector('[data-bc-results]')!.getBoundingClientRect();
          return {
            sideBySide: form.right <= result.left + 1,
            stacked: form.bottom <= result.top + 1,
            groupsFit: [form, result].every(box => box.width > 0 && box.height > 0 &&
              box.left >= outer.left - 1 && box.right <= outer.right + 1),
            widths: [Math.round(outer.width), Math.round(form.width), Math.round(result.width)],
          };
        });
        evidence.push({ ...pass, state, calculator });
        record('calculator groups fit and stay stacked before 1360px', calculator.groupsFit &&
          (calculator.stacked || pass.width >= 1360 && calculator.sideBySide));
        record('loaded three-point trend', (await trend(page).getAttribute('points'))?.split(' ').length === 3);
        record('visible ACE tick', await aceTick.isVisible());
      } else {
        record('preview includes long names, numeric zero and absent values',
          geometry.values[0]?.[1] === LONG_EXERCISE && geometry.values[0]?.[4] === '0' &&
          geometry.values[0]?.[5] === '0' && /^[—–-]$/.test(geometry.values[0]?.[6] ?? ''));
      }
      if (selectedFrame(pass)) await screenshot(page, run.run, state, pass);
      if (pass.width === 390 && pass.scale === 6) {
        const violations = await scan(page);
        evidence.push({ ...pass, state, violations });
        record('populated route axe', !violations.length);
      }
      if (pass.theme === 'light') {
        if (pass.width === 1440 && pass.scale === 6 && geometry.orderedHeaders) {
          expect(await withStyle(table.locator('thead'), 'clip-path', 'inset(50%)', async () =>
            (await readSmallTable(table, fields, counts, cards, numeric)).orderedHeaders)).toBe(false);
        }
        if (pass.width === 390 && pass.scale === 8 && geometry.orderedFields) {
          const value = table.locator('tbody td').first().locator('span');
          const original = await value.textContent();
          const reread = () => readSmallTable(table, fields, counts, cards, numeric);
          try {
            await value.evaluate((el, text) => { el.textContent = text; }, fields[0]);
            await expect(value).toBeVisible();
            const labelled = await reread();
            expect(labelled.values[0]?.[0], 'cell value matching its heading').toBe(fields[0]);
            expect(labelled.orderedFields, 'visible card label').toBe(true);

            const style = await page.addStyleTag({
              content: `${tableSelector} tbody tr:first-child td:first-child::before { content: none !important; }`,
            });
            try {
              const unlabelled = await reread();
              expect(unlabelled.orderedFields, 'suppressed card label').toBe(false);
              expect(unlabelled.values[0]?.[0]).toBe(fields[0]);
              await expect(value).toBeVisible();
            } finally {
              await style.evaluate(el => (el as Element).remove());
            }
          } finally {
            await value.evaluate((el, text) => { el.textContent = text; }, original);
          }
        }
      }
    } else {
      evidence.push({ ...pass, state, frame });
    }

    if (pass.width <= 390 && pass.scale === 8) {
      const first = root.locator(body ? '#bc-neck' : '#backup-center-name');
      const last = body ? root.locator(state === 'empty' ? '#bc-save' : '[data-bc-delete]').last() :
        root.locator(state === 'empty' ? '[data-filter="auto"]' : '#backup-detail-delete');
      record('first control is reachable with a 44 px target', await phoneControl(first));
      record('last control is reachable with a 44 px target', await phoneControl(last));
      if (!body && state === 'populated') {
        await restore.click();
        record('inline warning fits and is visible', await warning.isVisible() &&
          await warning.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
        record('inline last confirmation is reachable with a 44 px target', await phoneControl(confirm));
        if (pass.width === 390) {
          await screenshot(page, run.run, 'confirm-restore', pass);
          const violations = await scan(page);
          evidence.push({ ...pass, state: 'confirm restore', violations });
          record('interactive restore axe', !violations.length);
        }
        await root.locator('#backup-action-cancel').click();
      }
    }
    if (state === 'missing profile') {
      record('Profile warning remains visible', await warning.getByRole('link', { name: 'User Profile' }).isVisible());
      record('missing profile result', (await root.locator('[data-bc-bfp]').textContent())?.trim() === '—');
    }
    if (state === 'empty') {
      const empty = body ? root.locator('[data-bc-empty]') : root.getByText(/No backups yet/i);
      record('factual empty panel', await empty.isVisible());
      if (pass.width === 390) {
        await screenshot(page, run.run, state, pass);
        const violations = await scan(page);
        evidence.push({ ...pass, state, violations });
        record('empty route axe', !violations.length);
      }
    }
  }

  for (const pass of PASSES) {
    await openFramePass(page, run.baseURL, route, pass);
    if (body) {
      await page.locator('#bc-neck').fill('32.2');
      await page.locator('#bc-waist').fill('70.8');
      await page.locator('#bc-hip').fill('95.4');
      await page.locator('#bc-hip').blur();
    } else {
      await expect(root.locator('#backup-detail-name')).toHaveText(BACKUP_NAME);
      await expect(table.locator('tbody tr:has(td[data-label="Exercise"])')).toHaveCount(2);
      const counts = await root.locator('#backup-active-count, #backup-total-count, #backup-manual-count, #backup-auto-count').allTextContents();
      expect(counts.map(value => value.trim())).toEqual(['6', '6', '5', '1']);
    }
    await measure(pass, 'populated');
  }

  if (body) {
    await saveProfile(page.request, { age: null });
    for (const pass of PHONES) {
      await openFramePass(page, run.baseURL, route, pass);
      await measure(pass, 'missing profile');
      if (pass.width === 390) {
        await screenshot(page, run.run, 'missing-profile', pass);
        const violations = await scan(page);
        evidence.push({ ...pass, state: 'missing profile', violations });
        checks.push({ label: 'missing profile axe / ' + pass.theme, passed: !violations.length });
      }
    }
    await deleteBodySnapshots(page.request, [3, 2, 1]);
    await saveProfile(page.request);
  } else {
    for (const pass of PASSES.filter(pass => [390, 768].includes(pass.width) && pass.scale === 6)) {
      await openFramePass(page, run.baseURL, route, pass);
      await expect(root.locator('#backup-detail-name')).toHaveText(BACKUP_NAME);
      let release = () => {};
      const gate = new Promise<void>(resolve => { release = resolve; });
      await page.route('**/api/backups/7362', async request => {
        const settled = await request.fetch();
        await gate;
        await request.fulfill({ response: settled });
      });
      const record = (state: string, passed: boolean) => checks.push({
        label: [state, pass.width, pass.theme].join(' / '), passed,
      });
      try {
        await root.locator('[data-backup-id="7362"]').click();
        const loading = root.getByText(/loading.*(?:details|snapshot|backup)/i).first();
        await expect(loading).toBeAttached();
        const painted = await paints(loading);
        record('loading feedback paints', painted);
        await screenshot(page, run.run, 'loading', pass);
        if (painted) expect(await withStyle(loading, 'display', 'none', () => paints(loading))).toBe(false);
      } finally {
        release();
      }
      await expect(root.locator('#backup-detail-name')).toHaveText('Frame check empty Auto snapshot');
      const emptyPreview = root.getByText(/does not contain any exercises|no exercises|empty snapshot/i).last();
      record('empty preview feedback paints', await paints(emptyPreview));
      await screenshot(page, run.run, 'empty-preview', pass);
      await root.locator('#backup-search').fill('no matching snapshot in this fixture');
      await expect(root.getByText(/no backups match|no matching snapshots/i)).toBeVisible();
      record('no matches has no data records', await root.locator('[data-role="backup-record"]').count() === 0);
      await screenshot(page, run.run, 'no-match', pass);
      await page.unroute('**/api/backups/7362');
    }
    const response = await page.request.get('/api/backups');
    expect(response.status()).toBe(200);
    const { data } = await response.json();
    expect(data).toHaveLength(6);
    for (const { id } of data) expect((await page.request.delete('/api/backups/' + id)).status()).toBe(200);
  }

  for (const pass of PHONES) {
    await openFramePass(page, run.baseURL, route, pass);
    if (!body) await expect(root.getByText(/No backups yet/i)).toBeVisible();
    await measure(pass, 'empty');
  }
  const common = sharedChecks(frames);
  writeMetrics(run.run, [...evidence, { common, checks }]);
  expectNoThemedUiSelectors(readStylesheets(run.source));
  if (run.control) {
    expect(common.C1, 'legacy gutters are detectable').toBe(false);
    if (!body) {
      for (const theme of THEMES) {
        expect(checks).toContainEqual({
          label: ['populated', 768, 6, theme, 'all ordered native headings and matching representation'].join(' / '),
          passed: false,
        });
        for (const message of ['loading feedback paints', 'empty preview feedback paints']) {
          expect(checks).toContainEqual({ label: [message, 390, theme].join(' / '), passed: false });
        }
      }
    }
  } else {
    expect(common).toEqual({ C1: true, C2: true, C3: true, C4: true, C5: true });
    expect(checks.filter(check => !check.passed)).toEqual([]);
  }
});
