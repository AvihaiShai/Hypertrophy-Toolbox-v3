const assert = require('node:assert/strict');
const { settleOrdinary } = require('../../ordinary-browser.cjs');

function describe(node, title) {
  const box = rect => ({ left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom,
    width: rect.width, height: rect.height });
  const identify = element => element && (element.id ? '#' + element.id : element.localName + '.' + [...element.classList].join('.'));
  const hit = (rect, fraction) => {
    const x = rect.left + rect.width * fraction;
    const y = rect.top + rect.height / 2;
    const owner = document.elementFromPoint(x, y);
    return { x, y, owner: identify(owner), owned: Boolean(owner && node.contains(owner)) };
  };
  const rect = box(node.getBoundingClientRect());
  const visible = node.checkVisibility({ opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true });
  const viewport = [innerWidth, innerHeight];
  const scroll = [scrollX, scrollY];
  const text = node.innerText?.trim().replace(/\s+/g, ' ') ?? '';
  if (title) {
    const tree = document.createTreeWalker(node, NodeFilter.SHOW_TEXT, {
      acceptNode: textNode => textNode.nodeValue.trim() && !textNode.parentElement.closest('[aria-hidden="true"]')
        ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT,
    });
    const fragments = [];
    const segmenter = new Intl.Segmenter('en', { granularity: 'grapheme' });
    for (let child = tree.nextNode(); child; child = tree.nextNode()) {
      for (const { segment, index } of segmenter.segment(child.nodeValue)) {
        if (!segment.trim()) continue;
        const range = document.createRange();
        range.setStart(child, index);
        range.setEnd(child, index + segment.length);
        for (const part of range.getClientRects()) {
          const fragment = box(part);
          fragments.push({ segment, rect: fragment, hits: [0.2, 0.5, 0.8].map(fraction => hit(fragment, fraction)) });
        }
      }
    }
    return { rect, visible, viewport, scroll, text, fragments,
      navBottom: document.querySelector('#navbar')?.getBoundingClientRect().bottom };
  }
  const interactive = node.matches('button, a[href], input:not([type="hidden"]), select, textarea, summary, [role="tab"], [role="menuitem"]');
  const unavailable = Boolean(node.closest('[aria-disabled="true"],[inert],[aria-hidden="true"]')) || node.matches(':disabled');
  const hits = [0.2, 0.5, 0.8].map(fraction => hit(rect, fraction));
  const labelledBy = (node.getAttribute('aria-labelledby') || '').trim().split(/\s+/)
    .map(id => document.getElementById(id)?.innerText?.trim()).filter(Boolean).join(' ');
  const offscreen = rect.left < 0 || rect.top < 0 || rect.right > viewport[0] || rect.bottom > viewport[1];
  const clippedByScroll = [];
  for (let parent = node.parentElement; parent && parent !== document.documentElement; parent = parent.parentElement) {
    const css = getComputedStyle(parent);
    const area = parent.getBoundingClientRect();
    const scrollableX = ['auto', 'scroll'].includes(css.overflowX) && parent.scrollWidth > parent.clientWidth;
    const scrollableY = ['auto', 'scroll'].includes(css.overflowY) && parent.scrollHeight > parent.clientHeight;
    if ((scrollableX && (rect.left < area.left || rect.right > area.right)) ||
        (scrollableY && (rect.top < area.top || rect.bottom > area.bottom))) clippedByScroll.push(identify(parent));
  }
  return { rect, visible, viewport, scroll, text, interactive, unavailable, hits,
    label: labelledBy || node.getAttribute('aria-label') || [...(node.labels ?? [])].map(label => label.innerText.trim()).join(' ') || text,
    offscreen, clippedByScroll, focused: node.contains(document.activeElement),
    nativeSelect: node instanceof HTMLSelectElement ? { option: node.selectedIndex, value: node.value } : null,
    attrs: Object.fromEntries(['href', 'aria-controls', 'aria-expanded', 'aria-pressed', 'aria-selected', 'data-backup-id', 'data-goal-id']
      .map(name => [name, node.getAttribute(name)])) };
}

function controlGeometry(receipt) {
  return receipt.visible && receipt.interactive && !receipt.unavailable && receipt.rect.width > 0 &&
    receipt.rect.height > 0 && receipt.hits[1].owned && (receipt.hits[0].owned || receipt.hits[2].owned);
}

async function paint(page, target, rectangles, textOnly, prefix) {
  const attr = 'data-step5-visibility-probe';
  const selector = '[' + attr + ']';
  assert.equal(await page.locator(selector).count(), 0);
  async function geometry() {
    const snapshot = await target.evaluate(describe, textOnly);
    return { bounds: snapshot.rect, scroll: snapshot.scroll, fragments: snapshot.fragments?.map(part => part.rect),
      focused: snapshot.focused, nativeSelect: snapshot.nativeSelect };
  }
  const original = await geometry();
  const viewport = await page.evaluate(() => [innerWidth, innerHeight]);
  const clip = {
    x: Math.max(0, Math.floor(Math.min(...rectangles.map(rect => rect.left)))),
    y: Math.max(0, Math.floor(Math.min(...rectangles.map(rect => rect.top)))),
    right: Math.min(viewport[0], Math.ceil(Math.max(...rectangles.map(rect => rect.right)))),
    bottom: Math.min(viewport[1], Math.ceil(Math.max(...rectangles.map(rect => rect.bottom)))),
  };
  assert.ok(clip.right > clip.x && clip.bottom > clip.y);
  const screenshot = suffix => page.screenshot({ animations: 'allow', caret: 'initial',
    clip: { x: clip.x, y: clip.y, width: clip.right - clip.x, height: clip.bottom - clip.y },
    ...(prefix && { path: prefix + '-' + suffix + '.png' }) });
  await target.evaluate((node, name) => node.setAttribute(name, ''), attr);
  let buffers;
  try {
    await settleOrdinary(page);
    const before = await screenshot('visible');
    let css = selector + ', ' + selector + ' * { visibility: hidden !important; }';
    if (textOnly) {
      css = selector + ', ' + selector + ' * { color: transparent !important; -webkit-text-fill-color: transparent !important; text-shadow: none !important; }';
    } else if (original.focused) {
      // Removing a focused button from the visibility tree can blur it before a real Escape interaction.
      css = selector + ' { opacity: 0 !important; }';
    }
    const style = await page.addStyleTag({ content: css });
    let hidden;
    try {
      await settleOrdinary(page);
      hidden = await screenshot('hidden');
    }
    finally { await style.evaluate(node => node.remove()); }
    await settleOrdinary(page);
    const restored = await screenshot('restored');
    buffers = [before, hidden, restored];
    assert.deepEqual(await geometry(), original, 'Paint probe changed target or scroll geometry');
  } finally {
    await target.evaluate((node, name) => node.removeAttribute(name), attr);
  }
  return page.evaluate(async ({ images, rectangles, x, y }) => {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d', { willReadFrequently: true });
    const frames = [];
    for (const source of images) {
      const image = new Image();
      image.src = 'data:image/png;base64,' + source;
      await image.decode();
      canvas.width = image.width;
      canvas.height = image.height;
      context.drawImage(image, 0, 0);
      frames.push(rectangles.map(rect => {
        const left = Math.max(0, Math.floor(rect.left) - x);
        const top = Math.max(0, Math.floor(rect.top) - y);
        const right = Math.min(image.width, Math.ceil(rect.right) - x);
        const bottom = Math.min(image.height, Math.ceil(rect.bottom) - y);
        return right > left && bottom > top ? context.getImageData(left, top, right - left, bottom - top).data : [];
      }));
    }
    return rectangles.map((_, index) => {
      const [before, hidden, restored] = frames.map(frame => frame[index]);
      let changed = 0;
      let restoreDiff = 0;
      let stablePaint = 0;
      let materialRestoreDiff = 0;
      for (let position = 0; position < before.length; position += 4) {
        const channels = [position, position + 1, position + 2];
        if (channels.some(channel => before[channel] !== hidden[channel])) changed++;
        if (channels.some(channel => before[channel] !== restored[channel])) restoreDiff++;
        if (channels.some(channel => Math.abs(before[channel] - restored[channel]) > 12)) materialRestoreDiff++;
        if (channels.some(channel => {
          const removed = before[channel] - hidden[channel];
          const returned = restored[channel] - hidden[channel];
          return Math.abs(removed) >= 8 && Math.abs(returned) >= 8 && Math.sign(removed) === Math.sign(returned);
        })) stablePaint++;
      }
      return { changed, restoreDiff, stablePaint, materialRestoreDiff, pixels: before.length / 4 };
    });
  }, { rectangles, x: clip.x, y: clip.y, images: buffers.map(buffer => buffer.toString('base64')) });
}

async function titleWitness(page, title, prefix) {
  const target = page.locator('#main-content h1');
  const count = await target.count();
  if (count !== 1) return { count, pass: false };
  const measurement = await target.evaluate(describe, true);
  const { visible, fragments, navBottom, viewport, text } = measurement;
  const geometry = visible && text === title && Number.isFinite(navBottom) && fragments.length > 0 &&
    fragments.every(({ rect, hits }) => rect.width > 0 && rect.height > 0 && rect.left >= 0 && rect.right <= viewport[0] &&
      rect.top >= navBottom && rect.bottom <= viewport[1] && hits.every(point => point.owned));
  const raster = geometry ? await paint(page, target, fragments.map(part => part.rect), true, prefix) : [];
  return { count, ...measurement, geometry, raster,
    pass: Boolean(geometry && raster.length === fragments.length && raster.every(part => part.changed > 1 && part.restoreDiff === 0)) };
}

async function scrollState(locator) {
  return locator.evaluateHandle(node => {
    const ancestors = [];
    for (let parent = node.parentElement; parent && parent !== document.documentElement; parent = parent.parentElement) {
      if (parent.scrollWidth > parent.clientWidth || parent.scrollHeight > parent.clientHeight ||
          parent.scrollLeft || parent.scrollTop) ancestors.push(parent);
    }
    const read = () => ({ window: [scrollX, scrollY], local: ancestors.map(element => ({
      owner: element.id || element.className || element.localName, offsets: [element.scrollLeft, element.scrollTop],
    })) });
    const before = read();
    return { before, read, restore: () => {
      for (const [index, element] of ancestors.entries()) {
        const [left, top] = before.local[index].offsets;
        element.scrollTo({ left, top, behavior: 'instant' });
      }
      const [left, top] = before.window;
      scrollTo({ left, top, behavior: 'instant' });
      return read();
    } };
  });
}

async function trustedClick(page, locator, target, point) {
  const receipt = await locator.evaluateHandle(node => {
    const events = [];
    const witness = event => events.push({ type: event.type, trusted: event.isTrusted, x: event.clientX, y: event.clientY,
      insideExpectedElement: node.contains(event.target) });
    node.addEventListener('pointerdown', witness, true);
    node.addEventListener('click', witness, true);
    return { events, stop: () => {
      node.removeEventListener('pointerdown', witness, true);
      node.removeEventListener('click', witness, true);
    } };
  });
  try {
    await page.mouse.click(point.x, point.y);
    const events = await receipt.evaluate(value => value.events);
    assert.deepEqual(events.map(event => [event.type, event.trusted, event.insideExpectedElement]),
      [['pointerdown', true, true], ['click', true, true]], target.selector);
    assert.ok(events.every(event => Math.abs(event.x - point.x) <= 1 && Math.abs(event.y - point.y) <= 1),
      'Trusted events missed sampled coordinates: ' + target.selector);
    return events;
  } finally {
    await receipt.evaluate(value => value.stop());
    await receipt.dispose();
  }
}

async function controlWitness(page, spec, activate, prepareActivation) {
  let locator = page.locator(spec.selector);
  if (spec.row) locator = page.locator(spec.row).filter({ hasText: spec.record }).locator(spec.selector);
  const count = await locator.count();
  const { name, selector, record, reach = 'scroll', expected = 'enabled' } = spec;
  const receipt = { name, selector, record, expected, reach, count, pass: false };
  assert.ok(name && selector);
  if (count !== 1) return receipt;
  await settleOrdinary(page);
  receipt.before = await locator.evaluate(describe, false);
  if (expected === 'hidden-disabled') {
    receipt.pass = receipt.before.unavailable && !receipt.before.visible;
    return receipt;
  }
  const scroll = await scrollState(locator);
  const baseline = await scroll.evaluate(state => state.before);
  receipt.scroll = { before: baseline };
  try {
    const initiallyReachable = controlGeometry(receipt.before);
    const scrollEligible = receipt.before.offscreen || receipt.before.clippedByScroll.length > 0;
    if (!initiallyReachable && scrollEligible && reach === 'scroll' && receipt.before.visible && receipt.before.interactive) {
      await locator.evaluate(node => node.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' }));
      await settleOrdinary(page);
      receipt.exercisedScroll = true;
    }
    receipt.after = await locator.evaluate(describe, false);
    receipt.scroll.after = await scroll.evaluate(state => state.read());
    receipt.scroll.moved = JSON.stringify(receipt.scroll.before) !== JSON.stringify(receipt.scroll.after);
    const label = receipt.after.label.trim().replace(/\s+/g, ' ');
    receipt.labelMatches = spec.label instanceof RegExp ? spec.label.test(label)
      : label.toLowerCase() === (spec.label ?? name).toLowerCase();
    const reachable = controlGeometry(receipt.after) && receipt.labelMatches &&
      receipt.scroll.after.window[0] === baseline.window[0] &&
      (initiallyReachable || (reach === 'scroll' && receipt.exercisedScroll && receipt.scroll.moved));
    if (reachable) {
      const [raster] = await paint(page, locator, [receipt.after.rect], false);
      receipt.raster = raster;
      // Native select chrome repaints on restoration. Qualify pixels that show the same contrast against the hidden arm
      // in both captures, with the native option, focus, bounds and scroll state preserved by the paint probe.
      receipt.pass = raster.stablePaint > 4 &&
        (Boolean(receipt.after.nativeSelect) || raster.materialRestoreDiff * 4 < raster.stablePaint);
      if (activate && receipt.pass) {
        if (prepareActivation) receipt.activationStartingState = await prepareActivation(locator);
        const live = await locator.evaluate(describe, false);
        assert.ok(controlGeometry(live), 'Named control lost reach before activation: ' + selector);
        receipt.events = await trustedClick(page, locator, spec, live.hits[1]);
        receipt.effect = await activate(locator, live);
        receipt.pass = Boolean(receipt.effect);
      }
    }
  } catch (error) {
    receipt.failure = error.message;
    receipt.pass = false;
  } finally {
    try {
      if (spec.preserveScroll !== true) {
        receipt.scroll.restored = await scroll.evaluate(state => state.restore());
        receipt.pass = receipt.pass && JSON.stringify(receipt.scroll.before) === JSON.stringify(receipt.scroll.restored);
      }
    } finally {
      await scroll.dispose();
    }
  }
  return receipt;
}

module.exports = { controlWitness, scrollState, titleWitness };
