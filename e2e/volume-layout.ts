import type { APIRequestContext, Locator, Page } from '@playwright/test';
import { expect, test } from './strict-fixtures';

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

export async function observeVolumeModal(page: Page, action: Locator, event: 'shown' | 'hidden', input: 'pointer' | 'keyboard' = 'pointer') {
  const modal = volumeModal(page);
  await modal.evaluate((node, event) => {
    node.removeAttribute('data-test-modal-event');
    node.addEventListener(`${event}.bs.modal`, () => node.setAttribute('data-test-modal-event', event), { once: true });
  }, event);
  if (input === 'keyboard') await action.press('Enter');
  else await action.click();
  await expect(modal).toHaveAttribute('data-test-modal-event', event);
  return modal;
}

function volumeTextRegistration(control: Locator) {
  return control.evaluate(element => {
    const selector = element.closest('#liveToast')
      ? '#liveToast .toast-action-slot > button'
      : '[data-testid="volume-calculate-retry"]';
    if (document.querySelector(selector) !== element || document.querySelectorAll(selector).length !== 1) {
      throw new Error('Expected one registered Volume text control');
    }
    const glyphs = [];
    const range = document.createRange();
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      let offset = 0;
      for (const character of (node as Text).data) {
        range.setStart(node, offset);
        offset += character.length;
        range.setEnd(node, offset);
        if (/\s/u.test(character)) continue;
        const { left, top, right, bottom } = range.getBoundingClientRect();
        const hit = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
        if (left < 0 || top < 0 || right > innerWidth || bottom > innerHeight ||
            right <= left || bottom <= top || !element.contains(hit)) {
          throw new Error('Volume text is clipped or covered');
        }
        glyphs.push({ character, left, top, right, bottom });
      }
    }
    if (!glyphs.length) throw new Error('Expected native Volume text bounds');
    let needsOverflowReference = false;
    for (let node: Element | null = element; node; node = node.parentElement) {
      const style = getComputedStyle(node);
      if (style.opacity !== '1') throw new Error('Volume text is not fully revealed');
      if (style.clipPath !== 'none' || style.maskImage !== 'none' || style.clip !== 'auto' ||
          /\b(paint|strict|content)\b/.test(style.contain)) {
        throw new Error('Volume text is clipped or covered by unsupported paint containment');
      }
      const clipX = style.overflowX !== 'visible';
      const clipY = style.overflowY !== 'visible';
      if (!clipX && !clipY) continue;
      const zoom = node.currentCSSZoom;
      const box = node.getBoundingClientRect();
      const left = box.left + node.clientLeft * zoom;
      const top = box.top + node.clientTop * zoom;
      const right = left + node.clientWidth * zoom;
      const bottom = top + node.clientHeight * zoom;
      const radii = [style.borderTopLeftRadius, style.borderTopRightRadius,
        style.borderBottomLeftRadius, style.borderBottomRightRadius];
      const radius = radii.every(value => /^\d+(?:\.\d+)?px$/.test(value))
        ? Math.max(...radii.map(parseFloat)) * zoom : Infinity;
      // A corner can only clip ink outside both straight strips. When a font
      // bounds box approaches any clip edge, use rendered strokes to settle it.
      needsOverflowReference ||= glyphs.some(glyph =>
        (clipX && (glyph.left - 1 < left || glyph.right + 1 > right)) ||
        (clipY && (glyph.top - 1 < top || glyph.bottom + 1 > bottom)) ||
        (radius > 0 && !(glyph.left - 1 >= left + radius && glyph.right + 1 <= right - radius) &&
          !(glyph.top - 1 >= top + radius && glyph.bottom + 1 <= bottom - radius)));
    }
    const { webkitTextFillColor: foreground, background } = getComputedStyle(element);
    return { selector, foreground, background, glyphs, needsOverflowReference, scrollX, scrollY, width: innerWidth, height: innerHeight };
  });
}

export async function readVolumeTextContrast(control: Locator) {
  const page = control.page();
  // A real focus change can start a native scroll before the fixed toast is
  // measured. Let it finish without changing the focus or scroll destination.
  await page.evaluate(async () => {
    await document.fonts.ready;
    let x = scrollX;
    let y = scrollY;
    let steadyFrames = 0;
    while (steadyFrames < 3) {
      await new Promise(requestAnimationFrame);
      steadyFrames = x === scrollX && y === scrollY ? steadyFrames + 1 : 0;
      x = scrollX;
      y = scrollY;
    }
  });
  const registration = await volumeTextRegistration(control);
  const { foreground, glyphs, selector, width, height } = registration;
  const x = Math.max(0, Math.floor(Math.min(...glyphs.map(glyph => glyph.left))) - 1);
  const y = Math.max(0, Math.floor(Math.min(...glyphs.map(glyph => glyph.top))) - 1);
  const right = Math.min(width, Math.ceil(Math.max(...glyphs.map(glyph => glyph.right))) + 1);
  const bottom = Math.min(height, Math.ceil(Math.max(...glyphs.map(glyph => glyph.bottom))) + 1);
  const clip = { x, y, width: right - x, height: bottom - y };
  const capture = async (ink?: string, expected = registration) => {
    const screenshot = await page.screenshot({
      clip, scale: 'css', caret: 'initial',
      ...(ink === undefined ? {} : { style: `${selector} { -webkit-text-fill-color: ${ink} !important; }` }),
    });
    expect(await volumeTextRegistration(control), 'Volume text viewport registration changed during capture').toEqual(expected);
    return screenshot;
  };
  const frames: Record<string, Buffer> = {
    ordinary: await capture(),
    backdrop: await capture('transparent'),
    black: await capture('#000'),
    white: await capture('#fff'),
  };
  if (registration.needsOverflowReference) {
    // Match the control as one descendant, including inside a compound
    // selector such as the toast's, so its immediate ancestors match too.
    const target = `:is(${selector})`;
    const override = await page.addStyleTag({ content: `${target}, :has(${target}) { overflow: visible !important; }` });
    try {
      const unclipped = await volumeTextRegistration(control);
      expect(unclipped, 'Removing overflow preserves the registered Volume text and viewport').toEqual({
        ...registration, needsOverflowReference: false,
      });
      frames.unclippedBlack = await capture('#000', unclipped);
      frames.unclippedWhite = await capture('#fff', unclipped);
    } finally {
      await override.evaluate(style => { style.parentNode?.removeChild(style); });
    }
    expect(await volumeTextRegistration(control), 'Original Volume registration returns after measuring overflow').toEqual(registration);
  }
  const rasters = Object.values(frames).map(frame => frame.toString('base64'));

  const reading = await page.evaluate(async ({ foreground, glyphs, clip, rasters }) => {
    const canvas = document.createElement('canvas');
    canvas.width = clip.width;
    canvas.height = clip.height;
    const context = canvas.getContext('2d', { willReadFrequently: true })!;
    const decode = async (raster: string) => {
      const image = new Image();
      image.src = `data:image/png;base64,${raster}`;
      await image.decode();
      if (image.width !== clip.width || image.height !== clip.height) throw new Error('Volume text viewport crop changed size');
      context.drawImage(image, 0, 0);
      return context.getImageData(0, 0, clip.width, clip.height).data;
    };
    const [actual, backdrop, black, white, unclippedBlack, unclippedWhite] = await Promise.all(rasters.map(decode));
    context.clearRect(0, 0, 1, 1);
    context.fillStyle = foreground;
    context.fillRect(0, 0, 1, 1);
    const ink = Array.from(context.getImageData(0, 0, 1, 1).data);
    const alpha = ink[3] / 255;
    const channels = [0, 1, 2];
    const rgb = (pixels: Uint8ClampedArray, offset: number) => channels.map(channel => pixels[offset + channel]);
    const delta = (a: number[], b: number[]) => Math.max(...a.map((value, channel) => Math.abs(value - b[channel])));
    const luminance = (rgb: number[]) => rgb.reduce((value, component, channel) => {
      const s = component / 255;
      return value + [0.2126, 0.7152, 0.0722][channel] * (s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4);
    }, 0);
    const witnessed = glyphs.map(() => false);
    let minimum = Infinity;
    let worst;
    let sampleCount = 0;
    let offGlyph = 0;
    let unstableOffGlyph = 0;
    let unmatchedCore = 0;
    let clippedCore = 0;
    for (let row = 0; row < clip.height; row++) {
      for (let column = 0; column < clip.width; column++) {
        const offset = (row * clip.width + column) * 4;
        const bg = rgb(backdrop, offset);
        const ordinary = rgb(actual, offset);
        const blackInk = rgb(black, offset);
        const whiteInk = rgb(white, offset);
        const coverage = channels.map(channel => (whiteInk[channel] - blackInk[channel]) / 255);
        if (Math.max(...coverage) <= 2 / 255) {
          offGlyph++;
          if ([ordinary, blackInk, whiteInk].some(pixel => delta(pixel, bg) > 3)) unstableOffGlyph++;
        }
        const hasCore = Math.min(...coverage) >= 48 / 255;
        // The same Chromium glyphs drawn without overflow provide an ink
        // reference. Font-box fringes with no painted core do not count.
        const referenceCore = !hasCore && unclippedBlack && unclippedWhite &&
          channels.every(channel => unclippedWhite[offset + channel] - unclippedBlack[offset + channel] >= 255 / 2);
        if (!hasCore && !referenceCore) continue;
        const x = clip.x + column + 0.5;
        const y = clip.y + row + 0.5;
        const found = glyphs.map(glyph => x >= glyph.left && x < glyph.right && y >= glyph.top && y < glyph.bottom);
        if (!found.some(Boolean)) continue;
        if (!hasCore) {
          clippedCore++;
          continue;
        }

        // The two opposite inks locate strokes independently of the ordinary
        // ink's contrast. Thin, subpixel-antialiased strokes can have only
        // one well-covered color channel. Use that channel to witness ink.
        const inkOverBackground = bg.map((value, channel) => value + alpha * (ink[channel] - value));
        if (channels.some(channel => {
          const change = ordinary[channel] - bg[channel];
          return Math.abs(change) > 3 && Math.sign(change) === Math.sign(inkOverBackground[channel] - bg[channel]);
        })) {
          found.forEach((inside, index) => { if (inside) witnessed[index] = true; });
        }
        // Match the actual paint in the fully registered cores using the
        // captured black and white endpoints, then measure solid ink against
        // the local backdrop under the strokes.
        if (Math.min(...coverage) >= 0.5) {
          const expected = bg.map((value, channel) => value + alpha *
            (blackInk[channel] + coverage[channel] * ink[channel] - value));
          if (delta(ordinary, expected) > 12) unmatchedCore++;
        }
        const bgLuminance = luminance(bg);
        const fgLuminance = luminance(inkOverBackground);
        const ratio = (Math.max(bgLuminance, fgLuminance) + 0.05) / (Math.min(bgLuminance, fgLuminance) + 0.05);
        if (ratio < minimum) {
          minimum = ratio;
          worst = { x, y, ink: inkOverBackground, background: bg };
        }
        sampleCount++;
      }
    }
    const missing = glyphs.filter((_, index) => !witnessed[index]).map(glyph => glyph.character);
    return { sampleCount, minimum, worst, offGlyph, unstableOffGlyph, unmatchedCore, clippedCore, missing };
  }, { foreground, glyphs, clip, rasters });
  const { sampleCount, minimum, worst, offGlyph, unstableOffGlyph, unmatchedCore, clippedCore, missing } = reading;
  let failure;
  if (clippedCore) {
    failure = `Volume text is clipped or covered (${clippedCore} missing core pixels)`;
  } else if (!offGlyph || unstableOffGlyph + unmatchedCore >= Math.max(3, offGlyph * 0.007)) {
    failure = 'Volume text captures do not align with the glyph witnesses';
  } else if (!sampleCount || missing.length) {
    failure = `Volume text has no visible glyph evidence for ${missing.join('')}`;
  }
  if (failure) {
    const info = test.info();
    await info.attach('Volume text capture registration', {
      body: JSON.stringify({ registration, clip, reading }, null, 2), contentType: 'application/json',
    });
    for (const [name, body] of Object.entries(frames)) {
      await info.attach(`Volume text ${name}`, { body, contentType: 'image/png' });
    }
    throw new Error(`${failure} (${unstableOffGlyph}/${offGlyph} changed background pixels, ${unmatchedCore} unmatched core pixels)`);
  }
  return { foreground, sampleCount, minimum, worst };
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

/** Where the four Volume panels sit, and how much of Distribution's list the window shows. */
export async function readVolumeColumns(page: Page) {
  return page.evaluate(() => {
    const box = (selector: string) => {
      const { left, right, top, bottom } = document.querySelector(selector)!.getBoundingClientRect();
      return { left, right, top, bottom };
    };
    const inView = (selector: string) => {
      const node = document.querySelector(selector)!;
      const { left, top, bottom, width, height } = node.getBoundingClientRect();
      const atCenter = document.elementFromPoint(left + width / 2, top + height / 2);
      return top >= 0 && bottom <= innerHeight && !!atCenter && node.contains(atCenter);
    };
    const region = document.querySelector<HTMLElement>('#volume-distribution-region')!;
    const zoom = region.currentCSSZoom;
    const port = region.getBoundingClientRect();
    const portTop = port.top + region.clientTop * zoom;
    const portBottom = portTop + region.clientHeight * zoom;
    const headings = region.querySelector('thead th')!.getBoundingClientRect();
    const rows = Array.from(region.querySelectorAll('tbody > tr'), row => row.getBoundingClientRect());
    const shown = rows.filter(row => row.bottom > headings.bottom + 0.5 && row.top < portBottom - 0.5);
    const next = rows.find(row => row.top >= portBottom - 0.5);
    const column = document.querySelector('.volume-insights-panel')!.getBoundingClientRect();
    const gap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--s-3')) * zoom;
    return {
      panels: {
        input: box('.volume-input-section'), distribution: box('.results-section'),
        suggestions: box('.ai-suggestions-section'), history: box('.volume-history-section'),
      },
      overflow: region.scrollHeight - region.clientHeight,
      shown: shown.length,
      partial: shown.filter(row => row.top < headings.bottom - 0.5 || row.bottom > portBottom + 0.5).length,
      headingsPinned: Math.abs(headings.top - portTop) <= 1,
      columnInWindow: column.top >= 0 && column.bottom <= innerHeight - gap + 0.5,
      roomForNextRow: !!next && column.bottom + next.height <= innerHeight - gap + 0.5,
      save: inView('#export-volume'),
      saveAndActivate: inView('#save-activate-volume'),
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
    // From 1360 px, End can also scroll the page; the list then grows to fit and may show every row.
    const end = await readVolumePort(port);
    expect(end.offset > initial.offset || end.maximum <= 0, 'End scrolled the list or the list grew to show every row')
      .toBe(true);
    expect(end.focused, 'focus stays in the list after End').toBe(true);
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
