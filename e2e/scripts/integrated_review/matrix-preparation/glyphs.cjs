const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { brotliDecompressSync } = require('node:zlib');
const { settleOrdinary } = require('../../ordinary-browser.cjs');

// Local WOFF2 format-4 cmap method from Step 4 Navigation's check-glyphs.cjs.
function localGlyphIndex(fontPath) {
  const file = fs.readFileSync(fontPath);
  assert.equal(file.toString('ascii', 0, 4), 'wOF2');
  let cursor = 48;
  let offset = 0;
  let cmapStart;
  let cmapLength;
  function size() {
    let number = 0;
    let byte;
    do {
      byte = file[cursor++];
      number = number * 128 + (byte & 127);
    } while (byte & 128);
    return number;
  }
  for (let index = 0; index < file.readUInt16BE(12); index++) {
    const flag = file[cursor++];
    const tag = flag & 63;
    const version = flag >> 6;
    if (tag === 63) cursor += 4;
    const length = size();
    const transformed = tag === 10 || tag === 11 ? version !== 3 : version !== 0;
    const stored = transformed ? size() : length;
    if (tag === 0) {
      cmapStart = offset;
      cmapLength = stored;
    }
    offset += stored;
  }
  assert.ok(cmapLength > 0, 'Local face has no untransformed cmap');
  const raw = brotliDecompressSync(file.subarray(cursor, cursor + file.readUInt32BE(20)));
  const cmap = raw.subarray(cmapStart, cmapStart + cmapLength);
  return code => {
    for (let index = 0; index < cmap.readUInt16BE(2); index++) {
      const table = cmap.subarray(cmap.readUInt32BE(8 + index * 8));
      if (table.readUInt16BE(0) !== 4) continue;
      const segments = table.readUInt16BE(6) / 2;
      for (let segment = 0; segment < segments; segment++) {
        const end = table.readUInt16BE(14 + 2 * segment);
        const start = table.readUInt16BE(16 + 2 * segments + 2 * segment);
        if (code < start || code > end) continue;
        const delta = table.readUInt16BE(16 + 4 * segments + 2 * segment);
        const pointer = 16 + 6 * segments + 2 * segment;
        const range = table.readUInt16BE(pointer);
        if (!range) return (code + delta) & 65535;
        const glyph = table.readUInt16BE(pointer + range + 2 * (code - start));
        if (glyph) return (glyph + delta) & 65535;
      }
    }
    return 0;
  };
}

async function pixelDifference(page, buffers) {
  return page.evaluate(async images => {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d', { willReadFrequently: true });
    async function draw(source) {
      const image = new Image();
      image.src = `data:image/png;base64,${source}`;
      await image.decode();
      canvas.width = image.width;
      canvas.height = image.height;
      context.drawImage(image, 0, 0);
      return context.getImageData(0, 0, canvas.width, canvas.height).data;
    }
    const [before, hidden, restored] = await Promise.all(images.map(draw));
    if (before.length !== hidden.length || before.length !== restored.length) throw Error('Crop dimensions changed');
    let hiddenDelta = 0;
    let restoredDelta = 0;
    let stablePaint = 0;
    let materialRestoreDiff = 0;
    for (let index = 0; index < before.length; index += 4) {
      const channels = [index, index + 1, index + 2];
      if (channels.some(channel => before[channel] !== hidden[channel])) hiddenDelta++;
      if (channels.some(channel => before[channel] !== restored[channel])) restoredDelta++;
      if (channels.some(channel => Math.abs(before[channel] - restored[channel]) > 12)) materialRestoreDiff++;
      if (channels.some(channel => {
        const removed = before[channel] - hidden[channel];
        const returned = restored[channel] - hidden[channel];
        return Math.abs(removed) >= 8 && Math.abs(returned) >= 8 && Math.sign(removed) === Math.sign(returned);
      })) stablePaint++;
    }
    return { hiddenDelta, restoredDelta, stablePaint, materialRestoreDiff, totalPixels: before.length / 4 };
  }, buffers.map(buffer => buffer.toString('base64')));
}

async function captureGlyph(page, sample, prefix, solidGlyphIndex) {
  const icon = page.locator(sample.selector).filter({ visible: true }).first();
  await icon.waitFor({ state: 'visible' });
  await icon.scrollIntoViewIfNeeded();
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const describe = () => icon.evaluate(async (node, expected) => {
    const rect = node.getBoundingClientRect();
    const left = Math.max(0, Math.floor(rect.left));
    const top = Math.max(0, Math.floor(rect.top));
    const clip = { x: left, y: top, width: Math.min(innerWidth, Math.ceil(rect.right)) - left,
      height: Math.min(innerHeight, Math.ceil(rect.bottom)) - top };
    const visibility = node.checkVisibility({ opacityProperty: true, visibilityProperty: true });
    const base = { rect: [rect.left, rect.top, rect.right, rect.bottom], clip, visibility, scroll: [scrollX, scrollY] };
    if (expected.shape) {
      const shape = node.querySelector(expected.shape);
      if (!shape) return { ...base, svg: null };
      const computed = getComputedStyle(shape);
      return { ...base, svg: { element: shape.localName, fill: computed.fill, stroke: computed.stroke,
        fillOpacity: computed.fillOpacity, strokeOpacity: computed.strokeOpacity, opacity: computed.opacity,
        geometry: ['d', 'points', 'r'].map(property => shape.getAttribute(property)).filter(Boolean) } };
    }
    const css = getComputedStyle(node, '::before');
    const glyph = /^"[^\"]+"$/.test(css.content) ? css.content.slice(1, -1) : '';
    const family = css.fontFamily.replace(/["']/g, '');
    const loaded = await document.fonts.load(`${css.fontWeight} ${css.fontSize} "${family}"`, glyph || ' ');
    return { ...base, font: family, weight: css.fontWeight, color: css.color, content: css.content,
      codepoint: [...glyph].map(char => char.codePointAt(0).toString(16)).join(' '),
      pseudoVisibility: css.visibility, loadedFace: loaded.some(face => face.status === 'loaded' && face.weight === css.fontWeight) };
  }, sample);
  const result = await describe();
  assert.ok(result.clip.width > 0 && result.clip.height > 0, sample.selector);
  const target = '[data-step5-ink-target]';
  assert.equal(await page.locator(target).count(), 0);
  const ink = sample.shape ? icon.locator(sample.shape).first() : icon;
  await ink.evaluate(node => node.setAttribute('data-step5-ink-target', ''));
  const screenshot = suffix => page.screenshot({ path: `${prefix}-${suffix}.png`, clip: result.clip,
    animations: 'allow', caret: 'initial' });
  const snapshot = () => icon.evaluate(node => {
    const rect = node.getBoundingClientRect();
    return [rect.left, rect.top, rect.right, rect.bottom, scrollX, scrollY];
  });
  try {
    await settleOrdinary(page);
    const ordinary = await screenshot('ordinary');
    const rule = sample.shape ? `${target}, ${target} * { visibility: hidden !important; }`
      : `${target}::before { visibility: hidden !important; }`;
    const hiddenStyle = await page.addStyleTag({ content: rule });
    let hidden;
    try {
      await settleOrdinary(page);
      hidden = await screenshot('ink-hidden');
      assert.deepEqual(await snapshot(), [...result.rect, ...result.scroll], 'Paint control changed geometry');
    } finally {
      await hiddenStyle.evaluate(node => node.remove());
    }
    await settleOrdinary(page);
    const restored = await screenshot('restored');
    assert.deepEqual(await snapshot(), [...result.rect, ...result.scroll], 'Restoring ink changed geometry');
    const raster = await pixelDifference(page, [ordinary, hidden, restored]);
    const glyphIndex = sample.code ? solidGlyphIndex(parseInt(sample.code, 16)) : null;
    const expectedInk = sample.shape
      ? result.svg && result.svg.geometry.length > 0 && Number(result.svg.opacity) > 0 &&
          ((result.svg.fill !== 'none' && Number(result.svg.fillOpacity) > 0) ||
           (result.svg.stroke !== 'none' && Number(result.svg.strokeOpacity) > 0))
      : result.codepoint === sample.code && result.font === 'Font Awesome 5 Free' && result.weight === '900' &&
          result.loadedFace && glyphIndex > 0 && result.pseudoVisibility === 'visible';
    return { sample, ...result, ...raster, glyphIndex, pass: Boolean(expectedInk && result.visibility &&
      raster.stablePaint > 4 && raster.materialRestoreDiff * 4 < raster.stablePaint), files: ['ordinary', 'ink-hidden', 'restored']
      .map(suffix => `${path.basename(prefix)}-${suffix}.png`) };
  } finally {
    await ink.evaluate(node => node.removeAttribute('data-step5-ink-target'));
  }
}

module.exports = { captureGlyph, localGlyphIndex };
