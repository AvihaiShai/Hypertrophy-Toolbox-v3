import type { Locator, Page, TestInfo } from '@playwright/test';
import fs from 'node:fs';
import {
  type FramePass, type FrameRead, expectFrameRun, expectNoThemedUiSelectors, fontsLoaded,
  installFrameSettings, openFramePass, readFrame, readStylesheets, sharedChecks, THEMES, writeMetrics,
} from './frame-check';
import { waitForVolumeSplitterReady } from './fixtures';
import { modalProblems, modalStyle } from './modal-style';
import { test, expect, ROUTES } from './strict-fixtures';
import {
  CALCULATE_VOLUME, calculateVolume, deleteVolumeFixtures, DISTRIBUTION_FIELDS, distribution, distributionRows,
  expectRangeTarget, focusBeforeDistribution, HISTORY_FIELDS, historyDelete, historyTable, observeVolumeModal,
  rangeHitTarget, readVolumePort, renderVolume, saveVolumeFixture, VOLUME_INPUT, volumeModal, VOLUMES,
} from './volume-layout';
import { clearRangeHost, rangePaintMutations, readRangePaint } from './volume-range-paint';
import { readVolumeFields, removeFirstVolumeFieldLabel } from './volume-table';

const VOLUME = ROUTES.VOLUME_SPLITTER;
const HEADER = '.volume-splitter-header, .ui-page-header';
const FRAME = { header: HEADER, panels: '.volume-toolbar, .volume-dashboard__body' };
const INSIGHTS = '.results-section, .ai-suggestions-section, .volume-history-section';
const WIDTHS = [390, 767, 768, 1359, 1360, 1440];
// 2560 px at scale 6 is the widest uncapped frame (#848); C1 to C5 judge it like the rest.
const PASSES: FramePass[] = THEMES.flatMap(theme => [
  ...[...WIDTHS, 2560].map(width => ({ width, scale: 6, theme })),
  ...[320, 360, 390].map(width => ({ width, scale: 8, theme })),
]);

async function attachReading(info: TestInfo, name: string, reading: unknown) {
  const path = info.outputPath(`${name}.json`);
  fs.mkdirSync(info.outputDir, { recursive: true });
  fs.writeFileSync(path, JSON.stringify(reading, null, 2) + '\n');
  await info.attach(name, { path, contentType: 'application/json' });
}

async function volumePage(page: Page, baseURL: string, pass: FramePass) {
  await openFramePass(page, baseURL, VOLUME, pass);
  await waitForVolumeSplitterReady(page);
  await fontsLoaded(page);
  // Wait out a real incoming transition, if any, before taking geometry.
  // The dedicated press/reveal/overlay checks always use ordinary animation.
  await page.locator('#main-content').evaluate(async main => {
    await Promise.allSettled(main.getAnimations().map(animation => animation.finished));
  });
}

function measureWorkspace(main: Element) {
  const workspace = main.querySelector('.volume-dashboard__body')!;
  const aside = workspace.querySelector('.volume-insights-panel')!;
  const editor = workspace.querySelector('.volume-input-section')!;
  const bounding = (node: Element) => {
    const { left, right, top, bottom, width, height } = node.getBoundingClientRect();
    return { left, right, top, bottom, width, height };
  };
  const fits = (inner: ReturnType<typeof bounding>, outer: ReturnType<typeof bounding>) =>
    inner.width > 1 && inner.height > 1 && inner.left >= outer.left - 1 && inner.right <= outer.right + 1;
  const envelope = bounding(workspace);
  const editorBox = bounding(editor);
  const asideBox = bounding(aside);
  const panels = Array.from(workspace.querySelectorAll('.results-section, .ai-suggestions-section, .volume-history-section'));
  // Distribution fills the aside; Suggestions and History share the input's column.
  const columns = panels.map(panel => aside.contains(panel) ? asideBox : editorBox);
  const setup = main.querySelector('.volume-toolbar')!;
  const probe = document.createElement('span');
  probe.style.cssText = 'position:absolute;visibility:hidden;background:var(--surface-2);color:var(--ink-1)';
  main.append(probe);
  const { backgroundColor: sharedSurface, color: sharedInk } = getComputedStyle(probe);
  probe.remove();
  const panelSkin = [setup, editor, ...panels].map(panel => {
    const { backgroundColor, color } = getComputedStyle(panel);
    return { shared: panel.matches('.ui-panel'), surface: backgroundColor === sharedSurface, ink: color === sharedInk };
  });
  const contentFits = (panel: Element) => Array.from(panel.querySelectorAll('h2, .tbl-wrap, .suggestions-container'))
    .every(child => fits(bounding(child), bounding(panel)));
  return {
    aside: getComputedStyle(aside).position,
    workspace: [envelope.width, editorBox.width, asideBox.width],
    sideBySide: editorBox.right + 1 < asideBox.left && Math.abs(editorBox.top - asideBox.top) <= 1,
    stacked: editorBox.bottom <= asideBox.top + 1 && Math.abs(editorBox.left - asideBox.left) <= 1,
    panels: panels.length,
    panelSkin,
    contained: [editorBox, asideBox].every(box => fits(box, envelope)) &&
      panels.map(bounding).every((box, index) => Math.abs(box.left - columns[index].left) <= 1 &&
        Math.abs(box.right - columns[index].right) <= 1 && fits(box, columns[index])) &&
      panels.every(contentFits) && contentFits(editor),
  };
}

async function reachable(control: Locator) {
  if (!await control.isVisible() || !await control.isEnabled()) return false;
  await control.scrollIntoViewIfNeeded();
  return control.evaluate(node => {
    const box = node.getBoundingClientRect();
    const inside = box.left >= 0 && box.right <= document.documentElement.clientWidth + 1 &&
      box.top >= 0 && box.bottom <= innerHeight + 1 && box.width > 1 && box.height > 1;
    const atCenter = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    return inside && !!atCenter && node.contains(atCenter);
  });
}

async function readTableBodyFill(table: Locator) {
  return table.evaluate(element => {
    const panel = element.closest('.ui-panel')!;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const context = canvas.getContext('2d', { willReadFrequently: true })!;
    const fill = (target: Element) => {
      const layers = [];
      for (let node: Element | null = target; node; node = node.parentElement) {
        const style = getComputedStyle(node);
        layers.unshift({ element: node.tagName, color: style.backgroundColor, image: style.backgroundImage });
        if (node === panel) break;
      }
      context.clearRect(0, 0, 1, 1);
      for (const layer of layers) {
        context.fillStyle = layer.color;
        context.fillRect(0, 0, 1, 1);
      }
      return { rgba: Array.from(context.getImageData(0, 0, 1, 1).data), layers };
    };
    const rows = Array.from(element.querySelectorAll<HTMLTableRowElement>('tbody > tr')).slice(0, 2);
    return {
      panel: fill(panel).rgba,
      rows: rows.map(row => ({
        label: row.cells[0].innerText,
        fill: fill(row),
        cells: Array.from(row.cells).map(fill),
      })),
    };
  });
}

function sharesPanelFill(reading: Awaited<ReturnType<typeof readTableBodyFill>>, fields: number) {
  return reading.panel[3] === 255 && reading.rows.length === 2 && reading.rows.every(row =>
    row.label.trim() && row.cells.length === fields && [row.fill, ...row.cells].every(fill =>
      fill.rgba.every((channel, index) => channel === reading.panel[index]) &&
      fill.layers.every(layer => layer.image === 'none')));
}

test('ordinary Volume frame, contained columns and single responsive row sources', async ({ page, baseURL }) => {
  const frame = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  const ids: number[] = [];
  const widePlan = Object.fromEntries([
    'Neck', 'Front-Shoulder', 'Middle-Shoulder', 'Rear-Shoulder', 'Biceps', 'Triceps', 'Chest', 'Forearms',
    'Abdominals', 'Quadriceps', 'Hamstrings', 'Calves', 'Latissimus-Dorsi', 'Glutes', 'Hip-Adductors', 'Lower Back',
    'Traps', 'Middle-Traps',
  ].map(muscle => [muscle, 60]));
  const entries: Array<FramePass & FrameRead> = [];
  const evidence: unknown[] = [];
  const checks: { label: string; passed: boolean }[] = [];
  try {
    ids.push(await saveVolumeFixture(page.request, widePlan, true, 7));
    for (const variation of [1, 2, 3, 4, 5, 6, 7, 8]) {
      ids.push(await saveVolumeFixture(page.request, { Chest: 10 + variation, Hamstrings: 33 }));
    }

    for (const pass of PASSES) {
      const label = (message: string) => `${pass.width}/${pass.scale}/${pass.theme} ${message}`;
      const record = (message: string, passed: boolean) => checks.push({ label: label(message), passed });
      await volumePage(page, frame.baseURL, pass);
      await expect(historyTable(page).locator('tbody tr')).toHaveCount(ids.length);
      await expect(historyTable(page).locator('tbody')).toContainText('1080');
      const initial = await readFrame(page, FRAME);
      entries.push({ ...pass, ...initial });
      const mode = pass.scale === 8 || pass.width >= 768 ? 'advanced' : 'basic';
      await renderVolume(page, mode);
      await page.evaluate(() => scrollTo({ top: 0, left: 0, behavior: 'instant' }));
      const read = await readFrame(page, FRAME, measureWorkspace);
      entries.push({ ...pass, ...read });
      evidence.push({ ...pass, initial, populated: read });
      record('header, setup and workspace envelopes', initial.edges.length === 3 && read.edges.length === 3);
      record('input column and all three insights panels fit, each aligned with its column', read.contained && read.panels === 3);
      record('setup, input and insight surfaces use the shared panel theme',
        read.panelSkin.length === 5 && read.panelSkin.every(panel => panel.shared && panel.surface && panel.ink));
      record('the aside is sticky only at the large viewport breakpoint',
        pass.width >= 1360 ? read.aside === 'sticky' : read.aside !== 'sticky');
      record('large viewport columns split, narrower viewport stacks', pass.width >= 1360 ? read.sideBySide : read.stacked);

      const cards = pass.width < 768;
      const result = page.locator('table:has(#results-body)');
      const history = historyTable(page);
      if (pass.theme === 'dark' && pass.scale === 6 && [390, 1440].includes(pass.width)) {
        await page.mouse.move(1, 1);
        const fills = { distribution: await readTableBodyFill(result), history: await readTableBodyFill(history) };
        evidence.push({ ...pass, fills });
        record('Distribution rows and cells keep the shared panel fill', sharesPanelFill(fills.distribution, DISTRIBUTION_FIELDS.length));
        record('History rows and cells keep the shared panel fill', sharesPanelFill(fills.history, HISTORY_FIELDS.length));
      }
      const historyPort = await readVolumePort(history.locator('..'));
      record('long History grows in page flow without an extra scroll stop',
        historyPort.maximumHeight === 'none' && historyPort.maximum <= 1 && historyPort.tabIndex < 0 && historyPort.lastInside);
      if (cards) {
        const port = await readVolumePort(distribution(page));
        record('phone Distribution runs in page flow without an extra stop', port.maximum <= 1 && port.tabIndex < 0);
      }
      for (const [table, fields, rows] of [[history, HISTORY_FIELDS, ids.length],
        [result, DISTRIBUTION_FIELDS, mode === 'basic' ? 18 : 32]] as const) {
        const geometry = await readVolumeFields(table, fields, rows, cards);
        evidence.push({ ...pass, table: fields[0], geometry });
        record(`${fields[0]} paints all ${fields.length} ordered fields in each single-source row`,
          geometry.rows === rows && geometry.errors.length === 0);
        const body = table.locator('tbody');
        const [accessibleRows, cells, rowHeadings] = await Promise.all([
          body.getByRole('row').count(), body.getByRole('cell').count(), body.getByRole('rowheader').count(),
        ]);
        record(`${fields[0]} exposes one accessible row with its fields per record`,
          accessibleRows === rows && cells + rowHeadings === rows * fields.length);
        record(`${fields[0]} uses the viewport-specific header presentation`, geometry.orderedHeadings);
        if (!cards) {
          const counts = await Promise.all(fields.map(name => table.getByRole('columnheader', { name, exact: true }).count()));
          record(`${fields[0]} exposes every native column heading by name`, counts.every(count => count === 1));
        }
      }

      for (const id of ids) {
        const row = history.locator('tbody tr').filter({ has: page.locator(`.delete-plan[data-plan-id="${id}"]`) });
        const active = id === ids[0];
        const star = row.getByRole('button', { name: new RegExp(`^${active ? 'Deactivate' : 'Activate'}\\b.*\\b${id}\\b`) });
        record(`plan ${id} has a named star, Load and Delete in one row`, await star.count() === 1 &&
          await row.getByRole('button', { name: /^Load\b/ }).count() === 1 &&
          await row.getByRole('button', { name: /^Delete\b/ }).count() === 1);
      }
      const actions = page.locator('#history-body tr').last().locator('button');
      record('final History row actions are actually reachable', (await Promise.all([0, 1, 2].map(i => actions.nth(i).isVisible()))).every(Boolean) &&
        await reachable(actions.nth(0)) && await reachable(actions.nth(1)) && await reachable(actions.nth(2)));

      const sliders = page.locator(VOLUME_INPUT);
      const rangeSizes = await sliders.evaluateAll((nodes, minimum) => nodes.map(node => {
        const box = node.getBoundingClientRect();
        return box.height >= minimum * node.currentCSSZoom - 0.02 && box.width > 0 &&
          box.left >= 0 && box.right <= document.documentElement.clientWidth + 1;
      }), cards ? 44 : 24);
      record('every native input has the viewport and scale-appropriate hit height', rangeSizes.every(Boolean));
      if (pass.scale === 8) {
        const first = await rangeHitTarget(sliders.first(), 44);
        const last = await rangeHitTarget(sliders.last(), 44);
        evidence.push({ ...pass, rangeTargets: [first, last] });
        record('first and last native inputs fit and receive edge hits', [first, last].every(reading =>
          reading.fits && reading.hits.every(Boolean) && reading.height >= reading.scaledMinimum - 0.02));
      }

      if (pass.width === 390 && pass.scale === 8) {
        const style = await removeFirstVolumeFieldLabel(page, result, DISTRIBUTION_FIELDS[0]);
        try {
          const clipped = await readVolumeFields(result, DISTRIBUTION_FIELDS, 32, true);
          expect(clipped.errors.some(error => error.startsWith('0: ') && error.includes(DISTRIBUTION_FIELDS[0])),
            'the field oracle rejects a visually suppressed label').toBe(true);
        } finally {
          await style.evaluate(node => (node as Element).remove());
        }
      }
      if (pass.width === 768) {
        const thead = result.locator('thead');
        const previous = await thead.getAttribute('style');
        await thead.evaluate(node => node.style.setProperty('clip-path', 'inset(50%)', 'important'));
        expect((await readVolumeFields(result, DISTRIBUTION_FIELDS, 32, false)).orderedHeadings,
          'desktop header geometry rejects a clipped semantic heading').toBe(false);
        await thead.evaluate((node, previous) => {
          if (previous === null) node.removeAttribute('style');
          else node.setAttribute('style', previous);
        }, previous);
      }
      if (pass.width === 1440) {
        await page.setViewportSize({ width: 1440, height: 600 });
        const headings = await page.locator(INSIGHTS).locator('h2').all();
        record('short desktop still has one heading per insight', headings.length === 3);
        for (const heading of headings) {
          record(`short desktop can reach ${await heading.innerText()}`, await reachable(heading));
        }
        const save = page.locator('#save-activate-volume');
        record('short desktop can reach Distribution and final History actions', await reachable(save) && await reachable(actions.last()));
        record('short desktop has no page-level horizontal scroll', await page.evaluate(() =>
          document.documentElement.scrollWidth <= document.documentElement.clientWidth));
      }
    }
  } finally {
    await deleteVolumeFixtures(page.request, ids);
  }
  const common = sharedChecks(entries);
  writeMetrics(frame.run, [...evidence, { common, checks }]);
  expectNoThemedUiSelectors(readStylesheets(frame.source));
  expect.soft(common).toEqual({ C1: true, C2: true, C3: true, C4: true, C5: true });
  expect(checks.filter(check => !check.passed).map(check => check.label)).toEqual([]);
});

for (const theme of THEMES) {
  test(`native Volume inputs retain named keyboard behavior and painted recommendation endpoints (${theme})`, async ({ page, baseURL }, info) => {
    const frame = await expectFrameRun(page, baseURL);
    await installFrameSettings(page);
    await volumePage(page, frame.baseURL, { theme, width: 390, scale: 6 });
    const days = page.getByLabel('Training Days');
    await expect(days).toHaveValue('3');
    expect(await days.locator('option').evaluateAll(nodes => nodes.map(node => (node as HTMLOptionElement).value)))
      .toEqual(['1', '2', '3', '4', '5', '6', '7']);
    const slider = page.getByRole('slider', { name: 'Neck', exact: true });
    await expect(slider).toHaveValue('0');
    const initial = await readRangePaint(slider, 12, 20);
    expect(initial.endpoints, 'Chromium renders the native band at 12/60–20/60').toHaveLength(2);
    expect.soft(initial.band, 'the recommendation is painted with the indigo primary token').toEqual(initial.indigo);
    expect(clearRangeHost(initial)).toBe(true);
    expectRangeTarget(await rangeHitTarget(slider, 44));

    const tip = page.locator('[data-tippy-root] .tippy-box:visible');
    await slider.hover();
    await expect(tip).toContainText(/Recommended weekly sets:\s*12\s*[–-]\s*20/);
    await page.mouse.move(1, 1);
    await expect(tip).toHaveCount(0);
    await slider.focus();
    await expect(tip).toContainText(/Recommended weekly sets:\s*12\s*[–-]\s*20/);
    await expect(slider).toHaveAccessibleDescription(/Recommended weekly sets:\s*12\s*[–-]\s*20/);
    for (const [key, value] of [['End', '60'], ['ArrowLeft', '59'], ['Home', '0'], ['ArrowRight', '1'], ['Home', '0']]) {
      const reply = page.waitForResponse(response => new URL(response.url()).pathname === CALCULATE_VOLUME &&
        response.request().postDataJSON().volumes.Neck === Number(value));
      await page.keyboard.press(key);
      expect((await reply).status()).toBe(200);
      await expect(slider).toHaveValue(value);
      await expect(slider).toHaveAccessibleName('Neck');
      await expect(page.locator('.current-value[data-muscle="Neck"]')).toHaveText(value);
    }
    await page.locator('#reset-volume').click();
    const start = 29;
    const end = 47;
    await page.route(`**${CALCULATE_VOLUME}`, async route => {
      const submitted = route.request().postDataJSON();
      const response = await route.fetch({ postData: { ...submitted, ranges: { ...submitted.ranges, Neck: { min: start, max: end } } } });
      await route.fulfill({ response });
    }, { times: 1 });
    const updated = await calculateVolume(page);
    expect(updated.ranges.Neck).toEqual({ min: start, max: end });
    await expect.poll(async () => (await readRangePaint(slider, start, end)).endpoints.length).toBe(2);
    const repainted = await readRangePaint(slider, start, end);
    expect((await readRangePaint(slider, 12, 20)).endpoints).toEqual([]);
    await rangePaintMutations(page, slider, start, end);
    expect((await readRangePaint(slider, start, end)).endpoints).toEqual(repainted.endpoints);
    const updatedTip = /Recommended weekly sets:\s*29\s*[–-]\s*47/;
    await slider.hover();
    expect.soft(await tip.innerText(), 'mouse tooltip uses the returned range').toMatch(updatedTip);
    await page.mouse.move(1, 1);
    await expect(tip).toHaveCount(0);
    await slider.focus();
    expect.soft(await tip.innerText(), 'keyboard tooltip uses the returned range').toMatch(updatedTip);
    await expect.soft(slider).toHaveAccessibleDescription(updatedTip, { timeout: 1000 });
    await expect(slider).toHaveAccessibleName('Neck');
    await attachReading(info, 'native-paint', { initial, repainted });

    await volumePage(page, frame.baseURL, { theme, width: 1440, scale: 6 });
    expectRangeTarget(await rangeHitTarget(slider, 24));
    for (const [mode, count] of [['basic', 18], ['advanced', 32]] as const) {
      if (mode === 'advanced') await page.locator('label[for="mode-advanced"]').click();
      const native = page.locator(VOLUME_INPUT);
      await expect(native).toHaveCount(count);
      const names: string[] = JSON.parse((await page.locator('#volume-splitter-app').getAttribute(`data-${mode}-muscles`))!);
      expect(new Set(names).size).toBe(count);
      expect(await native.evaluateAll(nodes => nodes.map(node => {
        const { min, max, step } = node as HTMLInputElement;
        return [min, max, step];
      }))).toEqual(Array.from({ length: count }, () => ['0', '60', '1']));
      await Promise.all(names.map(async name => expect(await page.getByRole('slider', { name, exact: true }).count(), name).toBe(1)));
    }
  });
}

test('a genuine short Distribution has no inert tab stop as the viewport changes', async ({ page, baseURL }) => {
  const frame = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  await volumePage(page, frame.baseURL, { width: 1440, theme: 'light', scale: 6 });
  // The Flask endpoint accepts sparse volumes. Use that real response so the
  // same production renderer produces a genuinely non-overflowing table.
  await page.route(`**${CALCULATE_VOLUME}`, async route => {
    const submitted = route.request().postDataJSON();
    const response = await route.fetch({ postData: { ...submitted, volumes: { Chest: 18 } } });
    await route.fulfill({ response });
  }, { times: 1 });
  const data = await calculateVolume(page);
  expect(data.results).toEqual({ Chest: { weekly_sets: 18, sets_per_session: 6, status: 'optimal' } });
  await expect(distributionRows(page)).toHaveCount(1);
  const port = distribution(page);
  expect(await readVolumePort(port)).toMatchObject({ maximum: 0, tabIndex: -1, lastInside: true });
  await focusBeforeDistribution(page);
  await expect(port).not.toBeFocused();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await readVolumePort(port)).toMatchObject({ maximum: 0, tabIndex: -1 });
  await focusBeforeDistribution(page);
  await expect(port).not.toBeFocused();
});

async function captureModalControl(page: Page, control: Locator) {
  const button = (await control.boundingBox())!;
  const viewport = page.viewportSize()!;
  const x = Math.max(0, Math.floor(button.x) - 6);
  const y = Math.max(0, Math.floor(button.y) - 6);
  const clip = { x, y, width: Math.min(viewport.width, Math.ceil(button.x + button.width) + 6) - x,
    height: Math.min(viewport.height, Math.ceil(button.y + button.height) + 6) - y };
  const raster = (await page.screenshot({ clip, scale: 'css' })).toString('base64');
  return { button, clip, raster };
}

async function readModalFocusPaint(page: Page, control: Locator, pointer: Awaited<ReturnType<typeof captureModalControl>>) {
  const keyboard = await captureModalControl(page, control);
  for (const key of ['x', 'y', 'width', 'height'] as const) {
    expect(Math.abs(keyboard.button[key] - pointer.button[key]), `keyboard focus keeps the control ${key}`)
      .toBeLessThanOrEqual(1);
  }
  return control.evaluate(async (element, { keyboard, pointer }) => {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d', { willReadFrequently: true })!;
    const pixels = async (raster: string) => {
      const image = new Image();
      image.src = `data:image/png;base64,${raster}`;
      await image.decode();
      canvas.width = image.width;
      canvas.height = image.height;
      context.drawImage(image, 0, 0);
      return context.getImageData(0, 0, canvas.width, canvas.height).data;
    };
    const before = await pixels(pointer.raster);
    const after = await pixels(keyboard.raster);
    const token = document.createElement('span');
    token.style.cssText = 'display: none; color: var(--accent)';
    element.append(token);
    context.fillStyle = getComputedStyle(token).color;
    token.remove();
    context.clearRect(0, 0, 1, 1);
    context.fillRect(0, 0, 1, 1);
    const ink = [...context.getImageData(0, 0, 1, 1).data].slice(0, 3);
    const luminance = (rgb: number[]) => rgb.reduce((sum, component, channel) => {
      const s = component / 255;
      return sum + [0.2126, 0.7152, 0.0722][channel] * (s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4);
    }, 0);
    const inkLuminance = luminance(ink);
    const { x, y, width, height } = keyboard.button;
    let count = 0;
    let minimum = Infinity;
    for (let row = 0; row < canvas.height; row++) {
      for (let column = 0; column < canvas.width; column++) {
        const px = keyboard.clip.x + column + 0.5;
        const py = keyboard.clip.y + row + 0.5;
        if (px >= x && px <= x + width && py >= y && py <= y + height) continue;
        const offset = (row * canvas.width + column) * 4;
        if (!ink.every((channel, index) => Math.abs(channel - after[offset + index]) <= 2)) continue;
        const priorX = keyboard.clip.x + column - pointer.clip.x;
        const priorY = keyboard.clip.y + row - pointer.clip.y;
        if (priorX < 0 || priorX >= pointer.clip.width || priorY < 0 || priorY >= pointer.clip.height) continue;
        const priorOffset = (priorY * pointer.clip.width + priorX) * 4;
        const adjacent = [...before.slice(priorOffset, priorOffset + 3)];
        if (adjacent.every((channel, index) => Math.abs(channel - after[offset + index]) <= 2)) continue;
        const backdrop = luminance(adjacent);
        minimum = Math.min(minimum, (Math.max(inkLuminance, backdrop) + 0.05) / (Math.min(inkLuminance, backdrop) + 0.05));
        count++;
      }
    }
    return { focusVisible: element.matches(':focus-visible'), outline: getComputedStyle(element).outline,
      pixels: count, minimumContrast: count ? minimum : 0 };
  }, { keyboard, pointer });
}

for (const pass of PASSES.filter(({ width, scale }) => [390, 768, 1440].includes(width) || scale === 8)) {
  test(`real Volume row opens shared confirmation (${pass.width}/${pass.scale}/${pass.theme})`, async ({ page, baseURL }, info) => {
    const frame = await expectFrameRun(page, baseURL);
    await installFrameSettings(page);
    const id = await saveVolumeFixture(page.request, VOLUMES.basic, true);
    const deletes: string[] = [];
    page.on('request', request => {
      if (request.method() === 'DELETE') deletes.push(new URL(request.url()).pathname);
    });
    try {
      await volumePage(page, frame.baseURL, pass);
      const trigger = historyDelete(page, id);
      expect(await trigger.isVisible(), `real Delete trigger for plan #${id}`).toBe(true);
      const dialog = await observeVolumeModal(page, trigger, 'shown');
      await expect(dialog).toHaveAccessibleName('Delete Volume Plan');
      const forPlan = new RegExp(`\\b${id}\\b`);
      await expect.soft(dialog).toHaveAccessibleDescription(forPlan, { timeout: 1000 });
      await expect(dialog).toHaveAccessibleDescription(/active plan.*Plan tab/i);
      const measurements = await modalStyle(dialog);
      if (pass.scale === 6) {
        expect.soft(modalProblems(measurements, {
          id: 'deleteVolumePlanModal', width: 480, fill: '--ui-danger-fill',
        }, pass.width)).toEqual([]);
      }
      for (const name of ['Close', 'Cancel', 'Delete']) {
        const control = dialog.getByRole('button', { name, exact: true });
        expect.soft(await reachable(control), `the real dialog ${name} remains reachable`).toBe(true);
        if (pass.width < 768) expect.soft(await control.evaluate(node => {
          const box = node.getBoundingClientRect();
          return Math.min(box.width, box.height) / node.currentCSSZoom;
        }), `phone target for ${name}`).toBeGreaterThanOrEqual(43.98);
      }
      await attachReading(info, 'real-row-modal-styles', measurements);
      if (pass.width === 1440) {
        const original = await dialog.getAttribute('aria-describedby');
        await dialog.evaluate((node, wrong) => {
          const description = document.createElement('span');
          description.id = 'test-volume-wrong-id';
          description.textContent = `Delete plan #${wrong}`;
          node.append(description);
          node.setAttribute('aria-describedby', description.id);
        }, id + 1000);
        await expect(dialog).toHaveAccessibleDescription(`Delete plan #${id + 1000}`);
        await expect(dialog, 'the description oracle rejects a wrong plan ID').not.toHaveAccessibleDescription(forPlan);
        await dialog.evaluate((node, previous) => {
          node.querySelector('#test-volume-wrong-id')!.remove();
          if (previous === null) node.removeAttribute('aria-describedby');
          else node.setAttribute('aria-describedby', previous);
        }, original);
      }
      const focusOrder = ['Cancel', 'Delete', 'Close'];
      const controls = focusOrder.map(name => dialog.getByRole('button', { name, exact: true }));
      await page.mouse.move(1, 1);
      await expect(controls[0]).toBeFocused();
      expect(await controls[0].evaluate(button => button.matches(':focus-visible'))).toBe(false);
      const pointer = await Promise.all(controls.map(control => captureModalControl(page, control)));
      await observeVolumeModal(page, controls[0], 'hidden');
      await expect(dialog).toBeHidden();
      await expect(trigger).toBeFocused();

      await observeVolumeModal(page, trigger, 'shown', 'keyboard');
      const keyboard = [];
      for (const [index, control] of controls.entries()) {
        if (index) await page.keyboard.press('Tab');
        await expect(control).toBeFocused();
        keyboard.push({ name: focusOrder[index], ...await readModalFocusPaint(page, control, pointer[index]) });
      }
      await observeVolumeModal(page, controls[2], 'hidden', 'keyboard');
      await expect(trigger).toBeFocused();
      expect(deletes).toEqual([]);
      await attachReading(info, 'keyboard focus paint against pointer', keyboard);
      expect(keyboard.filter(read => !read.focusVisible || read.pixels < 5 || read.minimumContrast < 3),
        'all three Delete dialog controls paint a contrasting keyboard indicator').toEqual([]);
    } finally {
      await deleteVolumeFixtures(page.request, [id]);
    }
  });
}

for (const preference of ['no-preference', 'reduce'] as const) {
  test(`ordinary press, disclosure and real Bootstrap motion (${preference})`, async ({ page, baseURL }, info) => {
    const frame = await expectFrameRun(page, baseURL);
    await installFrameSettings(page);
    await page.emulateMedia({ reducedMotion: preference });
    const id = await saveVolumeFixture(page.request, VOLUMES.basic);
    try {
      await volumePage(page, frame.baseURL, { theme: 'light', width: 1440, scale: 6 });
      const calculate = page.locator('#calculate-volume');
      const readPress = () => calculate.evaluate(async node => {
        await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
        await Promise.allSettled(node.getAnimations().map(animation => animation.finished));
        const style = getComputedStyle(node);
        const { x, y, width, height } = node.getBoundingClientRect();
        return { position: [x, y, width, height], colors: [style.color, style.backgroundColor, style.borderTopColor],
          active: node.matches(':active'), transition: style.transitionProperty };
      });
      await calculate.hover();
      const before = await readPress();
      await page.mouse.down();
      const pressed = await readPress();
      expect(pressed.active).toBe(true);
      expect.soft(pressed.position, 'press feedback leaves geometry fixed').toEqual(before.position);
      expect.soft(pressed.colors, 'press feedback changes color').not.toEqual(before.colors);
      expect.soft(pressed.transition, 'the control names its transition properties').not.toBe('all');
      await page.mouse.move(1, 1);
      await page.mouse.up();

      const panel = page.locator('.results-section');
      await expect(panel).toBeHidden();
      await panel.evaluate(node => {
        const watcher = new MutationObserver(() => {
          if (!node.getClientRects().length) return;
          watcher.disconnect();
          requestAnimationFrame(() => node.setAttribute('data-test-reveal-motion', String(node.getAnimations().length)));
        });
        watcher.observe(node, { attributes: true, attributeFilter: ['class', 'hidden'] });
      });
      await renderVolume(page);
      await expect(panel).toHaveAttribute('data-test-reveal-motion', '0');

      const modal = volumeModal(page);
      await modal.evaluate(node => {
        document.addEventListener('transitionrun', event => {
          const target = event.target as Element;
          const property = (event as TransitionEvent).propertyName;
          const backdrop = target.matches('.modal-backdrop');
          if (target !== node && !node.contains(target) && !backdrop) return;
          if (target !== node && !target.matches('.modal-dialog') && !backdrop) return;
          if (!['transform', 'opacity'].includes(property)) return;
          const phase = (backdrop ? target : node).classList.contains('show') ? 'opening' : 'closing';
          const count = Number(node.getAttribute(`data-test-motion-${phase}`));
          node.setAttribute(`data-test-motion-${phase}`, String(count + 1));
        });
      });
      await observeVolumeModal(page, historyDelete(page, id), 'shown');
      const opened = Number(await modal.getAttribute('data-test-motion-opening'));
      await observeVolumeModal(page, modal.getByRole('button', { name: 'Cancel' }), 'hidden');
      const closed = Number(await modal.getAttribute('data-test-motion-closing'));
      await attachReading(info, 'real-motion-readings', { before, pressed, opened, closed });
      if (preference === 'reduce') expect([opened, closed]).toEqual([0, 0]);
      else {
        expect(opened, 'the ordinary row-open modal animates').toBeGreaterThan(0);
        expect(closed, 'the ordinary Cancel also animates').toBeGreaterThan(0);
      }
    } finally {
      await deleteVolumeFixtures(page.request, [id]);
    }
  });
}
