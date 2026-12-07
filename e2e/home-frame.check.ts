import type { Locator, Page } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import {
  expectFrameRun, expectFrameSettings, expectNoThemedUiSelectors, fontsLoaded, installFrameSettings,
  openFramePass, readFrame, readStylesheets, sharedChecks, THEMES, writeMetrics,
} from './frame-check';
import {
  cancelErase, clickEraseBackdrop, closeErase, confirmErase, eraseModal, eraseModalTransition, eraseTrigger,
  expectDialogTargets, followHomeWeekly, HOME_FEATURES, mockErase, openErase, readDialogGeometry,
  readViewportArea, welcome,
} from './home-fixture';
import { modalProblems, modalStyle } from './modal-style';
import { expectGlyph, expectReadableLink } from './navigation-geometry';
import { expect, ROUTES, test } from './strict-fixtures';

const HEADER = '#welcome .welcome-container > :has(#hero-heading)';
const SECTIONS = '#welcome .welcome-container > section:not(:has(#hero-heading))';
const WIDTHS = [390, 767, 768, 1359, 1360, 1440];
// 2560 px at scale 6 is the widest uncapped frame (#848); C1 to C5 judge it like the rest.
const PASSES = THEMES.flatMap(theme => [
  ...[...WIDTHS, 2560].map(width => ({ width, scale: 6, theme })),
  ...[320, 360, ...WIDTHS].map(width => ({ width, scale: 8, theme })),
]);
const ERASE_STYLE = { id: 'eraseDataModal', width: 480, fill: '--ui-danger-fill' } as const;
const DATA_HEADING = '#data-mgmt-heading';
const TRANSPARENT = 'rgba(0, 0, 0, 0)';

// Browser-only evaluator: read actual line fragments, not the document's scrollWidth alone.
function measureHome(main: Element) {
  const cards = [...main.querySelectorAll('[data-feature]')];
  const grid = cards[0]?.parentElement;
  const tracks = grid && getComputedStyle(grid).gridTemplateColumns;
  const tilePositions = cards.map(card => {
    const { left, top, width, height } = card.getBoundingClientRect();
    return { key: card.getAttribute('data-feature'), left, top, width, height };
  });
  const swatch = document.createElement('span');
  swatch.style.cssText = 'position:absolute;visibility:hidden;background:var(--surface-2);color:var(--ui-danger);' +
    'border:1px solid var(--ui-hairline);border-radius:var(--ui-panel-radius);outline:1px solid var(--ui-primary)';
  main.append(swatch);
  const tokenStyle = getComputedStyle(swatch);
  const tokens = { surface: tokenStyle.backgroundColor, danger: tokenStyle.color, border: tokenStyle.borderTopColor,
    radius: tokenStyle.borderTopLeftRadius, primary: tokenStyle.outlineColor };
  swatch.remove();
  const panels = [...cards, ...main.querySelectorAll('section[aria-labelledby]:is(:has(> #quickstart-heading), ' +
    ':has(> header #quickstart-heading), :has(#science-heading), :has(#data-mgmt-heading))')]
    .map(panel => {
      const css = getComputedStyle(panel);
      return { surface: css.backgroundColor, border: css.borderTopColor, radius: css.borderTopLeftRadius };
    });
  const controls = [...main.querySelectorAll('#welcome a[href], #eraseDataBtn')].map(control => {
    const css = getComputedStyle(control);
    const { width, height } = control.getBoundingClientRect();
    return { label: control.textContent?.trim(), width, height, fill: css.backgroundColor,
      border: css.borderTopColor, color: css.color };
  });
  const samples = [...main.querySelectorAll('[data-feature] :is(h3, li, dt, dd, a), #erase-data-warning, #data-mgmt-heading')];
  const clipped: string[] = [];
  for (const sample of samples) {
    const walker = document.createTreeWalker(sample, NodeFilter.SHOW_TEXT);
    for (let text = walker.nextNode(); text; text = walker.nextNode()) {
      if (!text.textContent?.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(text);
      const fragments = [...range.getClientRects()];
      const card = sample.closest('[data-feature]');
      const tile = card?.getBoundingClientRect();
      const outside = fragments.some(box => {
        if (box.left < -1 || box.right > innerWidth + 1 || (tile && (box.left < tile.left - 1 || box.right > tile.right + 1))) return true;
        for (let node = text.parentElement; node && node !== main; node = node.parentElement) {
          const css = getComputedStyle(node);
          const clip = node.getBoundingClientRect();
          if (css.visibility !== 'visible' || Number(css.opacity) === 0) return true;
          if (['hidden', 'clip'].includes(css.overflowX) && (box.left < clip.left - 1 || box.right > clip.right + 1)) return true;
          if (['hidden', 'clip'].includes(css.overflowY) && (box.top < clip.top - 1 || box.bottom > clip.bottom + 1)) return true;
        }
        return false;
      });
      if (!fragments.length || outside) clipped.push(text.textContent.trim());
    }
  }
  return { tilePositions, tracks: tracks && tracks !== 'none' ? tracks.split(/\s+/).length : 0, panels,
    controls, tokens, clipped, textSamples: samples.length };
}

test('Home frame paints five, two and one ordered columns without clipping content', async ({ page, baseURL }) => {
  const frame = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  const readings = [];
  for (const pass of PASSES) {
    await openFramePass(page, frame.baseURL, ROUTES.HOME, pass);
    await fontsLoaded(page);
    await expect(page.locator(HEADER)).toHaveCount(1);
    await expect(page.locator(SECTIONS)).toHaveCount(4);
    const read = await readFrame(page, { header: HEADER, panels: SECTIONS }, measureHome);
    readings.push({ ...pass, ...read });
    const label = `${pass.width} px scale ${pass.scale} ${pass.theme}`;
    const columns = pass.width < 768 ? 1 : pass.width < 1360 ? 2 : 5;
    expect.soft(read.edges, `${label} header and section edges`).toHaveLength(5);
    expect.soft(read.tracks, `${label} measured CSS grid tracks`).toBe(columns);
    expect.soft(read.tilePositions.map(tile => tile.key), `${label} ordered tiles`).toEqual(HOME_FEATURES.map(feature => feature.key));
    for (let start = 0; start < read.tilePositions.length; start += columns) {
      const row = read.tilePositions.slice(start, start + columns);
      expect.soft(row.every((tile, index) => tile.width > 0 && tile.height > 0 &&
        Math.abs(tile.top - row[0].top) <= 1 && (index === 0 || tile.left > row[index - 1].left)),
      `${label} row ${start / columns + 1} preserves visual order`).toBe(true);
      if (start) expect.soft(row[0].top, `${label} next row begins lower`).toBeGreaterThan(read.tilePositions[start - columns].top);
    }
    expect.soft(read.textSamples, `${label} concrete text samples`).toBeGreaterThan(30);
    expect.soft(read.clipped, `${label} unclipped titles, lists, links and warning`).toEqual([]);
    expect.soft(read.panels, `${label} ten tiles and three flat panels`).toHaveLength(13);
    expect.soft(read.panels.filter(panel => panel.surface !== read.tokens.surface ||
      panel.border !== read.tokens.border || panel.radius !== read.tokens.radius), `${label} shared panel paint`).toEqual([]);
    expect.soft(read.controls.filter(control => control.fill === read.tokens.primary).map(control => control.label),
      `${label} sole painted page primary`).toEqual(['Start Planning']);
    const erase = read.controls.find(control => control.label === 'Erase All Data');
    expect.soft(erase, `${label} outlined danger trigger`).toMatchObject({ border: read.tokens.danger, color: read.tokens.danger });
    expect.soft([TRANSPARENT, read.tokens.surface], `${label} neutral Erase background`).toContain(erase?.fill);
    if (pass.width < 768) {
      expect.soft(read.controls.filter(control => control.label !== 'Yaakov Avihai Shai' &&
        (control.width < 43.5 || control.height < 43.5)), `${label} 44 px phone workflow controls`).toEqual([]);
    }
  }
  writeMetrics(frame.run, readings);
  expect.soft(sharedChecks(readings), 'C1 to C5 on the concrete Home frame').toEqual({ C1: true, C2: true, C3: true, C4: true, C5: true });
  expectNoThemedUiSelectors(readStylesheets(frame.source));
});

async function expectPaintedHomeGlyph(icon: Locator, codepoint: string, label: string) {
  await expect(icon, `${label} glyph element`).toHaveCount(1);
  await icon.scrollIntoViewIfNeeded();
  const sample = await icon.evaluate(async (node, hex) => {
    const glyph = String.fromCodePoint(parseInt(hex, 16));
    const style = getComputedStyle(node, '::before');
    const face = await document.fonts.load('900 16px "Font Awesome 5 Free"', glyph);
    const bounds = node.getBoundingClientRect();
    const x = bounds.left + bounds.width / 2, y = bounds.top + bounds.height / 2;
    const exposed = [[x, y], [bounds.left + 1, y], [bounds.right - 1, y],
      [x, bounds.top + 1], [x, bounds.bottom - 1]].every(([x, y]) => node.contains(document.elementFromPoint(x, y)));
    let opaque = true;
    for (let ancestor: Element | null = node; ancestor; ancestor = ancestor.parentElement) {
      if (Number(getComputedStyle(ancestor).opacity) !== 1) opaque = false;
    }
    return { glyph: style.content.replace(/^["']|["']$/g, ''), font: style.fontFamily.replace(/["']/g, ''),
      weight: style.fontWeight, loaded: face.some(font => font.status === 'loaded' && font.weight === '900'),
      visible: style.display !== 'none' && style.visibility === 'visible' && Number(style.opacity) === 1 && opaque,
      exposed, positive: bounds.width > 0 && bounds.height > 0, decorative: node.getAttribute('aria-hidden') };
  }, codepoint);
  expect.soft(sample, `${label} rendered Font Awesome glyph`).toEqual({
    glyph: String.fromCodePoint(parseInt(codepoint, 16)), font: 'Font Awesome 5 Free', weight: '900',
    loaded: true, visible: true, exposed: true, positive: true, decorative: 'true',
  });
  await expectReadableLink(icon);
}

test('Home icon paint follows navigation and the lower page remains reachable', async ({ page, baseURL }) => {
  const frame = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  for (const theme of THEMES) {
    await openFramePass(page, frame.baseURL, ROUTES.HOME, { width: 1440, theme, scale: 6 });
    await fontsLoaded(page);
    await page.locator('#nav-analyze-toggle').click();
    for (const [id, glyph] of new Map(HOME_FEATURES.map(feature => [feature.nav, feature.glyph]))) {
      await expectGlyph(page.locator(`#${id}`), glyph);
    }
    await page.keyboard.press('Escape');
    for (const feature of HOME_FEATURES) {
      const tile = welcome(page).locator(`[data-feature="${feature.key}"]`);
      await expectPaintedHomeGlyph(tile.locator('h3 i, .bento-icon-wrap i'), feature.glyph, feature.name);
    }
    for (const [label, glyph] of [['Start Planning', 'f0ae'], ['Volume Calculator', 'f1de']] as const) {
      await expectPaintedHomeGlyph(welcome(page).getByRole('link', { name: label }).locator('i'), glyph, label);
    }
    await expectPaintedHomeGlyph(eraseTrigger(page).locator('i'), 'f2ed', 'Erase All Data');
  }
  await openFramePass(page, frame.baseURL, ROUTES.HOME, { width: 320, theme: 'dark', scale: 8 });
  const controls = welcome(page).locator('a[href], #eraseDataBtn');
  const count = await controls.count();
  expect(count).toBe(17);
  await controls.first().focus();
  for (let index = 1; index < count; index++) {
    await page.keyboard.press('Tab');
    await expect.soft(controls.nth(index), `Home keyboard reading order control ${index + 1}`).toBeFocused();
  }
  const tail = await page.locator(DATA_HEADING).evaluate(node => {
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' });
    const warning = document.getElementById('erase-data-warning');
    return { bottom: window.scrollY + innerHeight, height: document.documentElement.scrollHeight,
      headingHeight: node.getBoundingClientRect().height, warningHeight: warning?.getBoundingClientRect().height ?? 0 };
  });
  expect.soft(tail.bottom, 'natural end of the Home document').toBeCloseTo(tail.height, 0);
  expect.soft(tail.headingHeight, 'Data Management heading is painted').toBeGreaterThan(16);
  expect.soft(tail.warningHeight, 'Data Management warning is painted').toBeGreaterThan(16);
  expect.soft(await readViewportArea(eraseTrigger(page)), 'Erase button remains unobscured at the natural tail')
    .toMatchObject({ exposed: true, unobscured: true });
});

test('Home navigates to populated Weekly coverage on phone and desktop', async ({ page, baseURL }) => {
  const frame = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  for (const width of [320, 1440]) {
    await openFramePass(page, frame.baseURL, ROUTES.HOME, { width, theme: 'light', scale: width === 320 ? 8 : 6 });
    await followHomeWeekly(page, 'populated');
  }
});

for (const preference of ['no-preference', 'reduce'] as const) {
  test(`Home primary press and confirmation keyboard focus remain visible (${preference})`, async ({ page, baseURL }) => {
    test.setTimeout(20_000);
    const frame = await expectFrameRun(page, baseURL);
    await installFrameSettings(page);
    await page.emulateMedia({ reducedMotion: preference });
    await openFramePass(page, frame.baseURL, ROUTES.HOME, { width: 390, theme: 'light', scale: 6 });
    await expectFrameSettings(page, 'light', 6);
    const action = welcome(page).getByRole('link', { name: /Start Planning/ });
    const paint = () => action.evaluate(node => {
      const css = getComputedStyle(node);
      const box = node.getBoundingClientRect();
      return { geometry: [box.x, box.y, box.width, box.height], active: node.matches(':active'),
        paint: [css.color, css.backgroundColor, css.borderTopColor], transition: css.transitionProperty };
    });
    await action.hover();
    const resting = await paint();
    await page.mouse.down();
    const pressed = await paint();
    expect.soft(pressed.active).toBe(true);
    expect.soft(pressed.geometry, 'the active control keeps its hit area').toEqual(resting.geometry);
    expect.soft(pressed.paint, 'press state has a visible paint change').not.toEqual(resting.paint);
    expect.soft(pressed.transition, 'press avoids a transition on all properties').not.toBe('all');
    await page.mouse.move(1, 1);
    await page.mouse.up();
    await openErase(page);
    await page.keyboard.press('Tab');
    const focus = await eraseModal(page).evaluate(modal => {
      const active = document.activeElement;
      const style = active && getComputedStyle(active);
      return { inside: modal.contains(active), visible: active?.matches(':focus-visible'),
        outline: style?.outlineStyle, width: parseFloat(style?.outlineWidth ?? '0'), shadow: style?.boxShadow };
    });
    expect.soft(focus, 'a keyboard-focused confirmation control is painted inside the dialog').toMatchObject({ inside: true, visible: true });
    expect.soft((focus.outline !== 'none' && focus.width >= 2) || focus.shadow !== 'none', 'keyboard focus paints a distinct ring').toBe(true);
    await eraseModalTransition(page, 'hidden', () => page.keyboard.press('Escape'));
  });
}

async function expectSettledEraseDialog(modal: Locator) {
  const settled = await modal.evaluate(async root => {
    const surfaces = [root, root.querySelector('.modal-dialog')!, root.querySelector('.modal-content')!];
    const body = root.querySelector('.modal-body')!;
    const boxes = [...surfaces, body, ...root.querySelectorAll('button')];
    const nextFrame = () => new Promise<number>(resolve => requestAnimationFrame(resolve));
    const deadline = performance.now() + 1500;
    let previous = '';
    let unchanged = 0;
    // Bootstrap can dispatch shown through its transition fallback.
    for (let time = await nextFrame(); time < deadline; time = await nextFrame()) {
      if (!root.classList.contains('show')) return false;
      const rectangles = boxes.map(node => {
        const { x, y, width, height } = node.getBoundingClientRect();
        return [x, y, width, height];
      });
      const moving = surfaces.some(node => node.getAnimations().some(animation =>
        animation instanceof CSSTransition && ['transform', 'opacity'].includes(animation.transitionProperty) &&
        Number.isFinite(animation.effect?.getComputedTiming().endTime) &&
        animation.playState !== 'finished' && animation.playState !== 'idle'));
      const current = moving ? '' : JSON.stringify([scrollX, scrollY, root.scrollTop, body.scrollTop, rectangles]);
      unchanged = !moving && current === previous ? unchanged + 1 : 0;
      if (unchanged === 2) return true;
      previous = current;
    }
    return false;
  });
  expect(settled, 'shown Erase dialog settles across three consecutive animation frames').toBe(true);
}

test('Erase actual trigger paints the shared confirmation and each safe dismissal returns focus', async ({ page, baseURL }, info) => {
  test.setTimeout(60_000);
  const frame = await expectFrameRun(page, baseURL);
  const requests = await mockErase(page, frame.baseURL, route => route.fulfill({ status: 409 }));
  await installFrameSettings(page);
  const measurements = [];
  for (const width of [390, 1440, 320]) {
    for (const theme of THEMES) {
      const scale = width === 320 ? 8 : 6;
      await openFramePass(page, frame.baseURL, ROUTES.HOME, { width, theme, scale });
      if (width === 320) await page.setViewportSize({ width, height: 568 });
      await fontsLoaded(page);
      const trigger = eraseTrigger(page);
      const dialog = eraseModal(page);
      await expect(page.getByRole('dialog', { name: 'Confirm Data Erasure' })).toHaveCount(0);
      await openErase(page);
      expect.soft(await cancelErase(page).evaluate(node => node === document.activeElement),
        'shown.bs.modal focuses the safe Cancel action').toBe(true);
      await expectSettledEraseDialog(dialog);
      const paint = await modalStyle(dialog);
      const geometry = await readDialogGeometry(page);
      measurements.push({ width, theme, scale, paint, geometry });
      fs.writeFileSync(path.join(frame.run, 'erase-modal.json'), JSON.stringify(measurements, null, 2) + '\n');
      await info.attach(`actual Erase dialog, ${width}px scale ${scale} ${theme}`, {
        body: JSON.stringify({ width, theme, scale, paint, geometry }, null, 2), contentType: 'application/json',
      });
      if (scale === 6) expect.soft(modalProblems(paint, ERASE_STYLE, width), `${width} ${theme} actual Erase modal paint`).toEqual([]);
      if (width === 1440) expect.soft(paint.dialog.width, `${theme} exact desktop Erase width`).toBeCloseTo(480, 0);
      expect.soft(paint.controls.filter(control => control.fill === paint.expected.danger).map(control => control.text),
        'only the actual Confirm button is filled danger').toEqual([await confirmErase(page).innerText()]);
      expect.soft(paint.controls.filter(control => control.close || control.text === 'Cancel')
        .every(control => [TRANSPARENT, paint.expected.surface].includes(control.fill)), 'neutral Close and Cancel').toBe(true);
      expectDialogTargets(geometry);
      if (width === 320) {
        expect.soft(geometry.body.overflow, 'short modal body scrolls independently').toMatch(/auto|scroll/);
        expect.soft(geometry.body.scroll, 'short modal body contains overflowing copy').toBeGreaterThan(geometry.body.client);
        const body = dialog.locator('.modal-body');
        await page.mouse.move((geometry.body.left + geometry.body.right) / 2, (geometry.body.top + geometry.body.bottom) / 2);
        await page.mouse.wheel(0, geometry.body.scroll);
        await expect.configure({ soft: true }).poll(() => body.evaluate(node => node.scrollTop), {
          message: 'native wheel reaches short-dialog warning content', timeout: 1500,
        })
          .toBeGreaterThan(0);
        const readTail = () => body.evaluate(node => {
          const viewport = node.getBoundingClientRect();
          const catalog = node.lastElementChild;
          const text = catalog?.textContent?.trim();
          if (text !== 'The exercise catalog stays available.') return { text, fragments: [], visible: false };
          const range = document.createRange();
          range.selectNodeContents(catalog!);
          const fragments = [...range.getClientRects()].filter(box => box.width > 0 && box.height > 0);
          return { text, fragments: fragments.map(box => [box.left, box.top, box.right, box.bottom]),
            visible: fragments.length > 0 && fragments.every(box => box.left >= viewport.left - 0.5
              && box.right <= viewport.right + 0.5 && box.top >= Math.max(0, viewport.top) - 0.5
              && box.bottom <= Math.min(innerHeight, viewport.bottom) + 0.5
              && catalog!.contains(document.elementFromPoint((box.left + box.right) / 2, (box.top + box.bottom) / 2))) };
        });
        await expect.configure({ soft: true }).poll(async () => (await readTail()).visible, {
          message: 'native wheel exposes all painted catalog text within the short scrolling body', timeout: 1500,
        }).toBe(true);
        await info.attach(`short Erase body catalog tail ${theme}`, {
          body: JSON.stringify(await readTail()), contentType: 'application/json',
        });
      }
      const copy = await dialog.innerText();
      expect.soft(copy).toContain('The exercise catalog stays available.');
      expect.soft(copy).toMatch(/all body composition measurements/i);
      expect.soft(copy).toMatch(/exercise transfer ratios/i);
      expect.soft(copy).toMatch(/cannot be undone in the app.+manually replacing the SQLite file/is);
      for (const item of ['workout plans', 'progression goals', 'workout logs', 'volume plans', 'backup center snapshots',
        'saved lifts', 'preferences', 'calibration settings', 'learned calibrations', 'ignored transfers', 'fatigue context']) {
        expect.soft(copy.toLowerCase(), `Erase scope discloses ${item}`).toContain(item);
      }
      // Observe a full native loop in both directions after measuring initial focus.
      const tabbable = dialog.locator('button:enabled:visible, .modal-body[tabindex="0"]:visible');
      const length = await tabbable.count();
      expect(length).toBeGreaterThanOrEqual(3);
      await cancelErase(page).focus();
      const start = await tabbable.evaluateAll(nodes => nodes.findIndex(node => node === document.activeElement));
      for (const [key, direction] of [['Shift+Tab', -1], ['Tab', 1]] as const) {
        for (let step = 1; step <= length; step++) {
          await page.keyboard.press(key);
          const active = await tabbable.evaluateAll(nodes => nodes.findIndex(node => node === document.activeElement));
          expect.soft(active, `${key} moves through and wraps the actual confirmation controls`)
            .toBe((start + length + step * direction) % length);
        }
      }
      const dismiss = [
        ['Cancel', () => cancelErase(page).click()], ['Close', () => closeErase(page).click()],
        ['Escape', () => page.keyboard.press('Escape')], ['backdrop', () => clickEraseBackdrop(page)],
      ] as const;
      for (const [index, [name, close]] of dismiss.entries()) {
        if (index) await openErase(page);
        await eraseModalTransition(page, 'hidden', close);
        expect.soft(await trigger.evaluate(node => node === document.activeElement), `${name} restores visible trigger focus`).toBe(true);
        expect.soft(await readViewportArea(trigger), `${name} trigger geometry`).toMatchObject({ exposed: true, unobscured: true });
        await expect(page.locator('.modal-backdrop')).toHaveCount(0);
        await expect(page.getByRole('dialog', { name: 'Confirm Data Erasure' })).toHaveCount(0);
        expect(requests, `${name} sends no destructive request`).toEqual([]);
      }
    }
  }
});
