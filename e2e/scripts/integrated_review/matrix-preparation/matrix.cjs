const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium, expect } = require('@playwright/test');
const { settleOrdinary } = require('../../ordinary-browser.cjs');
const { captureGlyph, localGlyphIndex } = require('./glyphs.cjs');
const { control, fa, routes, svg } = require('./routes.cjs');
const { controlWitness, scrollState, titleWitness } = require('./witnesses.cjs');

const viewports = [{ width: 390, height: 844 }, { width: 768, height: 1024 }, { width: 1440, height: 900 }];
const themes = ['light', 'dark'];
const scales = [6, 8];
const clock = '2026-04-18T09:00:00Z';
const demographics = { gender: 'M', age: 34, height_cm: 180, weight_kg: 80, experience_years: 5 };
const brand = fa('#nav-brand .fa-dumbbell', 'f44b');
const hamburger = svg('.navbar-toggler svg', 'path');
const navigationInk = Object.entries({
  'nav-brand': 'f44b', 'nav-workout-plan': 'f0ae', 'nav-workout-log': 'f518', 'nav-analyze-toggle': 'f201',
  'nav-weekly-summary': 'f784', 'nav-session-summary': 'f783', 'nav-fatigue': 'f242', 'nav-progression-plan': 'f3bf',
  'nav-user-profile': 'f2bd', 'nav-body-composition': 'f545', 'nav-volume-splitter': 'f1de', 'nav-backup': 'f07c',
}).map(([id, code]) => fa(`#${id} [data-visual-icon]`, code));
const supplements = [
  { key: 'navigation-analyze', route: '/', trigger: control('Analyze', '#nav-analyze-toggle'), target: '#nav-analyze-pages',
    relevant: control('Weekly', '#nav-weekly-summary'), glyphs: navigationInk,
    before: control('Toggle navigation menu', '.navbar-toggler', { reach: 'initial' }) },
  { key: 'home-erase-dialog', route: '/', trigger: control('Erase All Data', '#eraseDataBtn'), target: '#eraseDataModal.show',
    relevant: control('Cancel', '#cancelErase'),
    glyphs: [fa('#confirmEraseBtn .fa-trash-alt', 'f2ed')], escape: true },
  { key: 'plan-more', route: '/workout_plan', trigger: control('More', '#more-btn'), target: '#more-menu',
    relevant: control('Clear Plan', '#clear-plan-btn', { label: 'Clear Plan (entire workout plan)' }),
    glyphs: [fa('#clear-plan-btn .fa-trash', 'f1f8')], escape: true },
  { key: 'log-details', route: '/workout_log', trigger: control('Details for the long exercise', '.log-details', {
    row: '#workout-log-table tr[data-log-id]', record: 'Cable Standing Single Arm Internally Rotated Incline Chest Fly', label: 'Details',
  }), target: '.log-details[aria-expanded="true"]',
    glyphs: [fa('.log-details[aria-expanded="true"] .fa-chevron-down', 'f078')] },
  { key: 'fatigue-logged-heatmap', route: '/fatigue', trigger: control('Logged', 'button[data-heatmap-channel="logged"]'),
    target: '[data-heatmap-panel][data-heatmap-channel="logged"]',
    relevant: control('Planned', 'button[data-heatmap-channel="planned"]'),
    glyphs: [svg('[data-heatmap-figure="front"] svg', '.muscle-region[data-heatmap-band]:not([data-heatmap-band=""])')] },
  { key: 'backup-preview', route: '/backup', trigger: control('Preview seeded backup', '#backup-center-list button[data-backup-id="7361"]',
    { label: /^Long name for a program snapshot with strength and hypertrophy blocks\b/ }),
    before: control('Preview empty snapshot', '#backup-center-list button[data-backup-id="7362"]',
      { label: /^Frame check empty Auto snapshot\b/ }),
    target: '#backup-detail-items-body tr', relevant: control('Restore To Current Plan', '#backup-detail-restore'),
    glyphs: [fa('#backup-detail-restore .fa-undo', 'f0e2')],
    visibleRows: 2 },
];

function save(file, value) {
  fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n');
}

function read(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function measurement(config) {
  const main = document.getElementById('main-content');
  const root = document.documentElement;
  const navbar = document.getElementById('navbar');
  const isVisible = node => Boolean(node && node.getBoundingClientRect().width && node.getBoundingClientRect().height &&
    node.checkVisibility({ opacityProperty: true, visibilityProperty: true }));
  const text = node => (node?.innerText || '').trim().replace(/\s+/g, ' ');
  const identifier = node => node.id || `${node.localName}.${[...node.classList].join('.')}`;
  const bounds = node => {
    if (!isVisible(node)) return null;
    const box = node.getBoundingClientRect();
    return { left: box.left, right: box.right, top: box.top, bottom: box.bottom, width: box.width, height: box.height,
      trailingEdge: root.clientWidth - box.right };
  };
  const matched = (selector, scope = main) => [...scope.querySelectorAll(selector)].filter(isVisible);
  const describe = node => ({ id: identifier(node), text: text(node).slice(0, 110), bounds: bounds(node) });
  const heading = matched('h1');
  const header = matched(config.header);
  const actualControls = config.controls.map(selector => ({ selector, items: matched(selector).map(node => ({
    ...describe(node), label: node.getAttribute('aria-label'), disabled: node.matches(':disabled, [aria-disabled="true"]'),
    value: node.value ?? null, expanded: node.getAttribute('aria-expanded'), href: node.getAttribute('href'),
  })) }));
  const firstUsable = matched('button, a[href], input, select, summary').find(node => {
    if (node.matches(':disabled, [aria-disabled="true"], [inert], [inert] *')) return false;
    const rect = bounds(node);
    const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return Boolean(hit && node.contains(hit));
  });
  const typography = {};
  const radius = {};
  const effects = {};
  function record(inventory, value, node) {
    inventory[value] ??= { count: 0, examples: [] };
    inventory[value].count++;
    if (inventory[value].examples.length < 5) inventory[value].examples.push(identifier(node));
  }
  for (const node of matched('*')) {
    const css = getComputedStyle(node);
    if (!css.fontFamily.includes('Font Awesome') && Array.from(node.childNodes)
      .some(child => child.nodeType === Node.TEXT_NODE && child.textContent.trim())) {
      record(typography, `${css.fontSize} / ${css.fontWeight}`, node);
    }
    for (const value of [css.borderTopLeftRadius, css.borderTopRightRadius, css.borderBottomRightRadius, css.borderBottomLeftRadius]) {
      if (value !== '0px') record(radius, value, node);
    }
    for (const name of ['box-shadow', 'backdrop-filter', 'background-image']) {
      const value = css.getPropertyValue(name);
      if (value !== 'none') record(effects, `${name}: ${value}`, node);
    }
  }
  const regions = matched('[role="region"], .plan-table-region, .summary-table-region').map(node => ({
    ...describe(node), tabindex: node.getAttribute('tabindex'), scrollWidth: node.scrollWidth, clientWidth: node.clientWidth,
  }));
  return {
    route: location.pathname, query: location.search, documentTitle: document.title,
    heading: heading.map(describe), titleFont: heading[0] && getComputedStyle(heading[0]).fontSize,
    header: header.map(describe), navbar: bounds(navbar), main: bounds(main), mainMaxWidth: getComputedStyle(main).maxWidth,
    panels: config.panels.map(selector => ({ selector, items: matched(selector).map(describe) })),
    controls: actualControls, firstUsable: firstUsable ? describe(firstUsable) : null,
    readouts: config.readouts.map(selector => ({ selector, items: matched(selector).map(describe) })),
    regions, radius, typography, effects,
    viewport: [innerWidth, innerHeight], scroll: [scrollX, scrollY],
    document: { scrollWidth: root.scrollWidth, clientWidth: root.clientWidth, bodyScrollWidth: document.body.scrollWidth,
      scrollHeight: root.scrollHeight, clientHeight: root.clientHeight },
    computedGutter: getComputedStyle(root).getPropertyValue('--ui-gutter').trim(),
    zoom: Number(getComputedStyle(root).zoom), scale: root.dataset.scale,
    scaleCookie: document.cookie.match(/(?:^|;\s*)ui-scale-level=(\d+)/)?.[1], theme: root.dataset.theme,
  };
}

function readFrame(page, route) {
  return page.evaluate(measurement, { header: route.header, panels: route.panels,
    controls: route.controls.map(item => item.selector), readouts: route.readouts ?? [] });
}

async function open(page, route) {
  const requests = route.observe?.(page) ?? [];
  for (const request of requests) request.catch(() => {});
  const response = await page.goto(route.target ?? route.route, { waitUntil: 'load' });
  assert.equal(response.status(), 200);
  assert.equal(new URL(response.url()).pathname + new URL(response.url()).search, route.target ?? route.route);
  const heading = page.locator('#main-content h1');
  await expect(heading).toHaveCount(1);
  await expect(heading).toHaveText(route.title);
  await expect(heading).toBeVisible();
  await expect(page).toHaveTitle(route.browserTitle ?? `${route.title} - Hypertrophy Toolbox`);
  const readiness = await route.ready(page, requests);
  await page.evaluate(() => scrollTo({ left: 0, top: 0, behavior: 'instant' }));
  await settleOrdinary(page);
  const fonts = await heading.evaluate(async node => {
    const css = getComputedStyle(node);
    const face = await document.fonts.load(`${css.fontWeight} ${css.fontSize} Inter`, node.innerText);
    return { computed: css.fontFamily, interLoaded: face.some(font => font.status === 'loaded') };
  });
  assert.ok(fonts.computed.includes('Inter') && fonts.interLoaded, 'The actual page-title Inter face must load');
  return { status: response.status(), readiness, fonts };
}

function evaluateChecks(result, route, viewport, theme, scale) {
  const edges = [...result.header, ...result.panels.flatMap(panel => panel.items)].map(item => item.bounds);
  const sizes = viewport.width === 390 ? { gutter: 16, offset: 16 } : { gutter: viewport.width === 768 ? 24 : 32, offset: 24 };
  const near = (actual, expected) => Math.round(actual * 2) / 2 === expected;
  const headerOffset = result.header[0] && result.navbar ? result.header[0].bounds.top - result.navbar.bottom : null;
  const headingOffset = result.heading[0] && result.navbar ? result.heading[0].bounds.top - result.navbar.bottom : null;
  return {
    routeAndSettings: result.route === route.route && result.viewport.join() === [viewport.width, viewport.height].join() &&
      result.theme === theme && result.scale === String(scale) && result.scaleCookie === String(scale) &&
      result.zoom === (scale === 6 ? 1 : 1.2),
    expectedFrame: result.header.length === 1 && result.heading.length === 1 && Boolean(result.navbar) &&
      result.panels.every((panel, index) => panel.items.length === (route.panelCounts?.[index] ?? 1)),
    scale6Gutter: scale === 6 ? edges.length > 1 && edges.every(box => near(box.left, sizes.gutter)
      && near(box.trailingEdge, sizes.gutter)) : null,
    scale6HeaderReservation: scale === 6 ? headerOffset !== null && near(headerOffset, sizes.offset) : null,
    scale6ContentMaximum: scale === 6 ? result.mainMaxWidth === '1800px' && result.main.width <= 1800 : null,
    scale8Contained: scale === 8 ? edges.length > 1 && edges.every(box => box.left >= 0 && box.right <= result.document.clientWidth + 0.5)
      && headingOffset > 0 : null,
    noSidewaysPageScroll: result.document.scrollWidth === result.document.clientWidth && result.scroll[0] === 0,
    headerOffset, headingOffset, expectedScale6Gutter: sizes.gutter,
  };
}

async function cover(page, target, pointerEvents) {
  const node = await page.locator(target).evaluateHandle((element, pointerEvents) => {
    const rect = element.getBoundingClientRect();
    const cover = document.createElement('div');
    cover.setAttribute('aria-hidden', 'true');
    Object.assign(cover.style, { position: 'fixed', inset: 'auto', left: rect.left - 1 + 'px',
      top: rect.top - 1 + 'px', width: rect.width + 2 + 'px', height: rect.height + 2 + 'px',
      zIndex: '2147483647', pointerEvents, backgroundColor: '#563f5b' });
    return document.body.appendChild(cover);
  }, pointerEvents);
  return async () => {
    await node.evaluate(element => element.remove());
    await node.dispose();
  };
}

function png(file, minimumWidth, minimumHeight) {
  const buffer = fs.readFileSync(file);
  assert.equal(buffer.toString('hex', 0, 8), '89504e470d0a1a0a');
  const width = buffer.readUInt32BE(16);
  const height = buffer.readUInt32BE(20);
  assert.ok(width >= minimumWidth && height >= minimumHeight);
  return { path: path.basename(file), width, height, bytes: buffer.length, sha256: createHash('sha256').update(buffer).digest('hex') };
}

async function images(page, destination, key, viewport, result) {
  const vp = path.join(destination, `${key}-viewport.png`);
  const full = path.join(destination, `${key}-full.png`);
  await page.screenshot({ path: vp, animations: 'allow', caret: 'initial' });
  await page.screenshot({ path: full, fullPage: true, animations: 'allow', caret: 'initial' });
  const viewportImage = png(vp, viewport.width, viewport.height);
  assert.deepEqual([viewportImage.width, viewportImage.height], [viewport.width, viewport.height]);
  return { viewport: viewportImage, full: png(full, viewport.width, Math.max(viewport.height, result.document.scrollHeight)) };
}

async function inspectControls(page, route) {
  const receipts = [];
  // Observe every control in the starting state. The selected activation may open an overlay or change the layout.
  for (const target of route.controls) receipts.push(await controlWitness(page, target));
  const selected = route.controls.filter(target => target.activate);
  assert.equal(selected.length, route.route === '/volume_splitter' ? 0 : 1);
  const activation = selected.length === 1
    ? await controlWitness(page, selected[0], target => selected[0].activate(page, target),
      selected[0].beforeActivation && (target => selected[0].beforeActivation(page, target)))
    : null;
  return { receipts, activation };
}

// The server refuses a write that does not name its isolation run.
const RUN_HEADERS = { 'X-HT-Run': process.env.HT_RUN_ID };

async function main() {
  const run = path.resolve(process.argv[2]);
  assert.equal(path.dirname(run), __dirname);
  assert.match(path.basename(run), /^run-/);
  const source = read(path.join(run, 'source.json'));
  const { base, ...identity } = read(path.join(run, 'identity.json'));
  const url = new URL(base);
  assert.equal(url.protocol, 'http:');
  assert.equal(url.hostname, '127.0.0.1');
  assert.ok(!['', '5000', '5060', '5061'].includes(url.port));
  assert.equal(base, url.origin);
  assert.equal(identity.database, path.join(run, 'private', 'data', 'database.db'));
  assert.equal(identity.backup, path.join(run, 'private', 'data', 'auto_backup'));
  assert.equal(identity.runtime, path.join(run, 'private', 'runtime'));
  assert.equal(identity.source, path.join(run, 'source'));
  assert.equal(identity.head, source.head);
  const id = await fetch(`${base}/__ordinary_matrix_fixture`, { redirect: 'error' });
  assert.equal(id.status, 200);
  assert.deepEqual(await id.json(), identity);
  const profile = await fetch(`${base}/api/user_profile`, { method: 'POST', redirect: 'error',
    headers: { ...RUN_HEADERS, 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
    body: JSON.stringify(demographics) });
  assert.equal(profile.status, 200);
  assert.equal((await profile.json()).ok, true);

  const faceFile = path.join(identity.source, 'static/vendor/fontawesome/webfonts/fa-solid-900.woff2');
  const fontRoute = '/static/vendor/fontawesome/webfonts/fa-solid-900.woff2';
  const servedFace = await fetch(`${base}${fontRoute}`, { redirect: 'error' });
  assert.equal(servedFace.status, 200);
  assert.ok(fs.readFileSync(faceFile).equals(Buffer.from(await servedFace.arrayBuffer())), 'Served font differs from archived face');
  const glyphIndex = localGlyphIndex(faceFile);
  const output = key => path.join(run, key);
  for (const dir of ['ordinary', 'supplemental', 'negatives']) fs.mkdirSync(output(dir));
  assert.equal(new Set(routes.map(route => route.route)).size, 11);
  assert.equal(routes.length, 11);
  const ordinary = [];
  const supplemental = [];
  const negativeResults = [];
  const browser = await chromium.launch();
  const browserVersion = browser.version();
  const configuration = { locale: 'en-US', timezoneId: 'UTC', deviceScaleFactor: 1, reducedMotion: 'no-preference' };

  async function scenario(route, viewport, theme, scale, key, work) {
    const context = await browser.newContext({ baseURL: base, viewport, ...configuration, colorScheme: theme,
      serviceWorkers: 'block', extraHTTPHeaders: RUN_HEADERS });
    try {
      const external = [];
      await context.route('**/*', request => {
        if (new URL(request.request().url()).origin === base) return request.continue();
        external.push(new URL(request.request().url()).origin);
        return request.abort('blockedbyclient');
      });
      await context.addCookies([{ name: 'ui-scale-level', value: String(scale), url: base }]);
      await context.addInitScript(({ theme, scale }) => {
        localStorage.setItem('darkMode', String(theme === 'dark'));
        localStorage.setItem('ui-scale-level', String(scale));
      }, { theme, scale });
      const page = await context.newPage();
      page.setDefaultTimeout(10000);
      const errors = [];
      const fontResponses = [];
      page.on('response', response => {
        if (new URL(response.url()).pathname === fontRoute) fontResponses.push(response.status());
      });
      page.on('pageerror', error => errors.push({ type: 'page', message: error.message }));
      page.on('console', message => {
        if (message.type() === 'error') errors.push({ type: 'console', message: message.text() });
      });
      await page.clock.setFixedTime(new Date(clock));
      try {
        const readiness = await open(page, route);
        return { ...await work(page, readiness.readiness), ...readiness, external, errors, fontResponses };
      } catch (error) {
        const failurePath = `${key}-failure.png`;
        let failureImage;
        try {
          await page.screenshot({ path: output(failurePath), timeout: 3000, animations: 'allow', caret: 'initial' });
          failureImage = failurePath;
        } catch { /* The original error stays primary when a navigation or rendering failure prevents a capture. */ }
        return { failure: error.message, failureImage, external, errors, fontResponses };
      }
    } finally {
      await context.close();
    }
  }

  async function inks(page, samples, folder, key) {
    const result = [];
    for (const [index, sample] of samples.entries()) {
      let scroll;
      try {
        scroll = await scrollState(page.locator(sample.selector).filter({ visible: true }).first());
        result.push(await captureGlyph(page, sample, path.join(folder, `${key}-ink-${index + 1}`), glyphIndex));
      } catch (error) {
        result.push({ sample, pass: false, failure: error.message });
      } finally {
        if (scroll) {
          assert.deepEqual(await scroll.evaluate(state => state.restore()), await scroll.evaluate(state => state.before),
            'Glyph probe did not restore scroll: ' + sample.selector);
          await scroll.dispose();
        }
      }
    }
    return result;
  }

  function passed(result) {
    return !result.failure && result.errors.length === 0 && result.external.length === 0 && result.fontResponses.includes(200) && result.ink?.length > 0 &&
      result.ink.every(sample => sample.pass) && Object.values(result.checks).every(value => value !== false);
  }

  try {
    for (const scale of scales) for (const viewport of viewports) for (const theme of themes) for (const route of routes) {
      const key = `${route.route.slice(1) || 'home'}-${viewport.width}-${theme}-s${scale}`;
      const folder = output('ordinary');
      const result = await scenario(route, viewport, theme, scale, key, async (page, readiness) => {
        const before = await readFrame(page, route);
        const screenshots = await images(page, folder, key, viewport, before);
        const after = await readFrame(page, route);
        assert.deepEqual([before.viewport, before.scroll, before.navbar, before.header, before.heading, before.panels],
          [after.viewport, after.scroll, after.navbar, after.header, after.heading, after.panels], 'Ordinary screenshot geometry moved');
        const title = await titleWitness(page, route.title);
        const compact = await page.locator('.navbar-toggler').isVisible();
        const ink = await inks(page, [brand, ...(compact ? [hamburger] : []), ...route.glyphs], folder, key);
        const controls = await inspectControls(page, route);
        const checks = { ...evaluateChecks(before, route, viewport, theme, scale),
          visiblePageTitle: title.pass,
          requiredControls: controls.receipts.length === route.controls.length &&
            controls.receipts.some(receipt => receipt.expected === 'enabled' && receipt.pass) &&
            controls.receipts.every(receipt => receipt.pass),
          namedActivation: (controls.activation ?? readiness.activation)?.pass === true,
          requiredReadouts: before.readouts.every(readout => readout.items.length === 1 && Boolean(readout.items[0].text)) };
        return { frame: before, title, controls, screenshots, checks, ink };
      });
      ordinary.push({ key, head: source.head, fixture: identity.fixture, route: route.route, viewport, theme, scale,
        pass: passed(result), ...result });
      fs.appendFileSync(output('ordinary.jsonl'), JSON.stringify(ordinary.at(-1)) + '\n');
    }

    const viewport = viewports[0];
    for (const theme of themes) for (const state of supplements) {
      const route = routes.find(item => item.route === state.route);
      const key = `${state.key}-${viewport.width}-${theme}-s6`;
      const folder = output('supplemental');
      const result = await scenario(route, viewport, theme, 6, key, async page => {
        const step = state.before && await controlWitness(page, { ...state.before, preserveScroll: true }, async trigger => {
          if (state.key === 'backup-preview') {
            await expect(trigger).toHaveAttribute('aria-pressed', 'true');
            await expect(page.locator('#backup-detail-name')).toHaveText('Frame check empty Auto snapshot');
            await expect(page.locator('#backup-preview-empty')).toBeVisible();
            return { selectedBackupId: '7362' };
          }
          await expect(trigger).toHaveAttribute('aria-expanded', 'true');
          await expect(page.locator('#navbarNav')).toBeVisible();
          return { expanded: '#navbarNav' };
        }, async trigger => {
          if (state.key === 'backup-preview') {
            await expect(trigger).toHaveAttribute('aria-pressed', 'false');
            return { selected: false };
          }
          await expect(trigger).toHaveAttribute('aria-expanded', 'false');
          await expect(page.locator('#navbarNav')).toBeHidden();
          return { expanded: false };
        });
        const action = await controlWitness(page, { ...state.trigger, preserveScroll: true }, async (trigger, before) => {
          const target = page.locator(state.target);
          await expect(target.filter({ visible: true })).toHaveCount(state.visibleRows ?? 1);
          if (state.key === 'log-details') {
            await expect(trigger).toHaveAttribute('aria-expanded', 'true');
            assert.equal(before.attrs['aria-expanded'], 'false');
            const linked = before.attrs['aria-controls'].split(/\s+/).find(id => id.startsWith('date-'));
            assert.match(linked, /^date-\d+$/);
            await expect(page.locator('#' + linked)).toBeVisible();
            return { target: state.target, linked };
          }
          if (state.key === 'backup-preview') {
            await expect(trigger).toHaveAttribute('aria-pressed', 'true');
            await expect(page.locator('#backup-detail-name')).toHaveText('Long name for a program snapshot with strength and hypertrophy blocks');
            assert.equal(before.attrs['data-backup-id'], '7361');
          }
          return { target: state.target, visibleCount: state.visibleRows ?? 1 };
        }, async () => {
          await expect(page.locator(state.target).filter({ visible: true })).toHaveCount(0);
          return { visibleCount: 0 };
        });
        await settleOrdinary(page);
        const frame = await readFrame(page, route);
        const screenshots = await images(page, folder, key, viewport, frame);
        const revealedControl = state.relevant ?? (action.effect?.linked && control('Edit Last Progression',
          '#' + action.effect.linked + ' button.date-display', { label: /^Edit Last Progression for Cable Standing Single Arm Internally Rotated Incline Chest Fly,/ }));
        const relevant = revealedControl ? await controlWitness(page, revealedControl) : null;
        const ink = await inks(page, state.glyphs, folder, key);
        let dismissal;
        if (state.escape) {
          const active = () => page.evaluate(() => document.activeElement.id || document.activeElement.localName);
          dismissal = { before: await active(), pass: false };
          try {
            if (state.key === 'home-erase-dialog') await expect(page.locator('#cancelErase')).toBeFocused();
            await page.keyboard.press('Escape');
            await expect(page.locator(state.target)).toBeHidden();
            await expect(page.locator(state.trigger.selector)).toBeFocused();
            dismissal.pass = true;
          } catch (error) {
            dismissal.failure = error.message;
          }
          dismissal.after = await active();
        }
        return { frame, screenshots, ink, step, action, relevant, dismissal, checks: {
          triggerActivation: action.pass && (!state.before || step.pass), revealedControl: relevant?.pass === true,
          dismissedWithEscape: dismissal?.pass ?? null,
          noSidewaysPageScroll: frame.scroll[0] === 0 && frame.document.scrollWidth === frame.document.clientWidth } };
      });
      supplemental.push({ key, route: state.route, viewport, theme, scale: 6, pass: passed(result), ...result });
      save(output('supplemental.json'), supplemental);
    }

    if (source.negativesRequested) {
      const route = routes[0];
      const folder = output('negatives');
      const checks = {
        gutter: '#welcome .welcome-container > :has(#hero-heading) { margin-inline-start: 4px !important; }',
        overflow: 'html, body { overflow-x: visible !important; } body::after { content: ""; display: block; '
          + 'width: calc(100vw + 48px); height: 1px; }',
        glyph: '#nav-brand .fa-dumbbell::before { visibility: hidden !important; }',
      };
      for (const [name, css] of Object.entries(checks)) {
        const result = await scenario(route, viewport, 'light', 6, `negative-${name}`, async page => {
          const frame = async () => evaluateChecks(await readFrame(page, route), route, viewport, 'light', 6);
          const measure = () => name === 'glyph' ? captureGlyph(page, brand, path.join(folder, `${name}-${serial++}`), glyphIndex) : frame();
          let serial = 0;
          const baseline = await measure();
          const style = await page.addStyleTag({ content: css });
          let negative;
          try { negative = await measure(); }
          finally { await style.evaluate(node => node.remove()); }
          const restored = await measure();
          const field = { gutter: 'scale6Gutter', overflow: 'noSidewaysPageScroll', glyph: 'pass' }[name];
          return { baseline, negative, restored, caught: baseline[field] === true && negative[field] === false && restored[field] === true };
        });
        negativeResults.push({ name, ...result });
        save(output('negatives.json'), negativeResults);
      }
      for (const name of ['title-covered', 'title-displaced', 'action-covered', 'action-disabled']) {
        const isTitle = name.startsWith('title');
        const activeRoute = isTitle ? route : routes.find(item => item.route === '/workout_plan');
        const target = '#main-content h1';
        const intended = activeRoute.controls.find(item => item.selector === '#more-btn');
        const unrelated = activeRoute.controls.find(item => item.selector === '#export-to-log-btn');
        const result = await scenario(activeRoute, viewport, 'light', 6, 'negative-' + name, async page => {
          const starting = await readFrame(page, activeRoute);
          const measure = async phase => {
            const raw = await readFrame(page, activeRoute);
            const frame = evaluateChecks(raw, activeRoute, viewport, 'light', 6);
            const witness = isTitle ? await titleWitness(page, activeRoute.title, path.join(folder, name + '-' + phase))
              : await controlWitness(page, intended);
            const unrelatedControl = isTitle ? null : await controlWitness(page, unrelated);
            return { frame, witness, unrelatedControl, sameWrapper: JSON.stringify(raw.header) === JSON.stringify(starting.header),
              oldVisibleMatch: !isTitle && raw.controls.find(item => item.selector === intended.selector).items.length === 1,
              oldFirstUsable: raw.firstUsable };
          };
          const baseline = await measure('baseline');
          let undo;
          if (name === 'title-covered') undo = await cover(page, target, 'none');
          if (name === 'action-covered') undo = await cover(page, intended.selector, 'auto');
          if (name === 'title-displaced') {
            const style = await page.addStyleTag({ content: '#hero-heading { transform: translateY(125vh) !important; }' });
            undo = () => style.evaluate(node => node.remove());
          }
          if (name === 'action-disabled') {
            const button = page.locator(intended.selector);
            assert.equal(await button.getAttribute('disabled'), null);
            await button.evaluate(node => { node.disabled = true; });
            undo = () => button.evaluate(node => { node.disabled = false; });
          }
          let negative;
          try {
            negative = await measure('negative');
            await page.screenshot({ path: path.join(folder, name + '-ordinary.png'), animations: 'allow', caret: 'initial' });
          } finally {
            await undo();
          }
          const restored = await measure('restored');
          const survives = [baseline, negative, restored].every(phase => phase.sameWrapper && phase.frame.expectedFrame &&
            phase.frame.scale6HeaderReservation && phase.frame.scale6Gutter && phase.frame.noSidewaysPageScroll);
          const cause = isTitle
            ? name === 'title-covered'
              ? negative.witness.geometry && negative.witness.raster.every(part => part.changed === 0)
              : negative.witness.fragments.every(({ rect }) => rect.top >= negative.witness.viewport[1])
            : negative.oldVisibleMatch && Boolean(negative.oldFirstUsable) && negative.unrelatedControl.pass &&
              (name === 'action-disabled' ? negative.witness.after?.unavailable : !negative.witness.after?.hits[1].owned);
          return { baseline, negative, restored, caught: Boolean(survives && cause && baseline.witness.pass &&
            !negative.witness.pass && restored.witness.pass) };
        });
        negativeResults.push({ name, ...result });
        save(output('negatives.json'), negativeResults);
      }
    }
  } finally {
    await browser.close();
  }
  save(output('ordinary.json'), ordinary);
  const failures = records => records.filter(record => !record.pass).map(record => record.key);
  const commonEdges = scales.flatMap(scale => viewports.flatMap(viewport => themes.map(theme => {
    const rows = ordinary.filter(row => row.scale === scale && row.viewport.width === viewport.width && row.theme === theme);
    const observed = rows.filter(row => row.frame).flatMap(({ frame }) =>
      [...frame.header, ...frame.panels.flatMap(panel => panel.items)].map(item => item.bounds));
    const serialize = edge => [...new Set(observed.map(box => Math.round(box[edge] * 2) / 2))].sort((a, b) => a - b);
    return { scale, viewport, theme, distinctRoutes: new Set(rows.filter(row => row.frame).map(row => row.route)).size,
      panelsAndHeaders: observed.length, leadingEdges: serialize('left'), trailingEdges: serialize('trailingEdge') };
  })));
  const report = { head: source.head, role: source.role, homeSquash: source.homeSquash, fixture: identity.fixture,
    browserVersion, platform: process.platform, configuration, clientClock: clock, demographics,
    localFontSha256: createHash('sha256').update(fs.readFileSync(faceFile)).digest('hex'),
    ordinaryScale6: ordinary.filter(record => record.scale === 6).length,
    ordinaryScale8: ordinary.filter(record => record.scale === 8).length,
    ordinaryWitnessCounts: Object.fromEntries(scales.map(scale => {
      const rows = ordinary.filter(row => row.scale === scale);
      return [scale, Object.fromEntries(['visiblePageTitle', 'requiredControls', 'namedActivation']
        .map(check => [check, rows.filter(row => row.checks?.[check]).length]))];
    })),
    ordinaryFailures: failures(ordinary), commonEdges, supplemental: supplemental.length, supplementalFailures: failures(supplemental),
    negatives: negativeResults.map(({ name, caught, failure }) => ({ name, caught, failure })) };
  save(output('summary.json'), report);
  assert.equal(report.ordinaryScale6, 66);
  assert.equal(report.ordinaryScale8, 66);
  assert.equal(new Set(ordinary.map(row => row.key)).size, 132);
  assert.equal(report.supplemental, supplements.length * themes.length);
  const qualification = report.ordinaryFailures.length + report.supplementalFailures.length === 0 &&
    (!source.negativesRequested || negativeResults.length === 7 &&
      negativeResults.every(result => result.caught && result.errors.length === 0 && result.external.length === 0));
  process.exitCode = qualification ? 0 : 1;
  console.log(JSON.stringify({ ...report, instrumentPass: qualification }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
