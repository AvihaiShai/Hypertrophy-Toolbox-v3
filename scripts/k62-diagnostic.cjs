// K62 rest-state measurements. The sampler and count definitions come from diagnostic-preview.cjs.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('@playwright/test');
const { version: playwright } = require('@playwright/test/package.json');

const routes = ['/', '/workout_plan', '/workout_log', '/weekly_summary', '/session_summary',
  '/progression', '/body_composition', '/volume_splitter', '/backup', '/user_profile', '/fatigue'];
const options = {
  viewport: { width: 1440, height: 900 },
  deviceScaleFactor: 1,
  colorScheme: 'light',
  reducedMotion: 'no-preference',
  locale: 'en-US',
  timezoneId: 'UTC',
};
const scale = '6';
const chromiumVersion = '149.0.7827.55';

function measure() {
  const rows = [];
  const buttons = 'button,input[type="button"],input[type="submit"],input[type="reset"],[role="button"],a.btn,a.ui-btn';
  for (const el of document.body.querySelectorAll('*')) {
    const bounds = el.getBoundingClientRect();
    if (!bounds.width || !bounds.height || !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    const style = getComputedStyle(el);
    const corners = [style.borderTopLeftRadius, style.borderTopRightRadius,
      style.borderBottomRightRadius, style.borderBottomLeftRadius];
    const button = el.matches(buttons) ? {
      height: Number(bounds.height.toFixed(2)), corners, fontFamily: style.fontFamily,
      fontSize: style.fontSize, fontWeight: style.fontWeight, lineHeight: style.lineHeight,
      padding: [style.paddingTop, style.paddingRight, style.paddingBottom, style.paddingLeft],
    } : null;
    if (style.boxShadow === 'none' && corners.every(corner => corner === '0px') && !button) continue;
    rows.push({tag: el.localName, id: el.id, classes: el.getAttribute('class') || '',
      shadow: style.boxShadow, corners, button});
  }
  return {theme:document.documentElement.dataset.theme, zoom:getComputedStyle(document.documentElement).zoom,
    width:innerWidth, height:innerHeight, rows};
}

async function settle(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    const finite = document.getAnimations().filter(a => a.playState === 'running' &&
      Number.isFinite(a.effect?.getComputedTiming().endTime));
    await Promise.allSettled(finite.map(a => a.finished));
    for (const animation of document.getAnimations()) {
      if (animation.effect?.getComputedTiming().iterations === Infinity) {
        animation.pause();
        animation.currentTime = 0;
      }
    }
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  });
}

async function fixtureReadiness(page, route) {
  if (route === '/progression' || route === '/body_composition') {
    const progression = route === '/progression';
    const groups = page.locator(progression ? '.current-goals tbody' : '[data-bc-history-table] tbody, .bc-table tbody');
    const visibleRecords = await groups.evaluateAll((tables, isProgression) => tables.map(body =>
      Array.from(body.rows).filter(row => row.checkVisibility()).map(row => isProgression
        ? row.querySelector('[data-goal-id]')?.getAttribute('data-goal-id') ?? null
        : row.getAttribute('data-bc-snapshot-id'))), progression);
    const populated = visibleRecords.filter(records => records.length);
    assert.equal(populated.length, 1, route);
    assert.deepEqual([...populated[0]].sort(), ['1', '2', '3'], route);
    return { visible_ids: [1, 2, 3] };
  }
  if (route === '/weekly_summary' || route === '/session_summary') {
    const score = page.locator('.fatigue-badge__score');
    assert.ok(await score.isVisible(), route);
    assert.match((await score.innerText()).trim(), /^\d+$/, route);
    return { projected: 'scored', date_filter: 'default' };
  }
  if (route === '/fatigue') {
    const fatigue = page.getByTestId('fatigue-page');
    assert.equal(await fatigue.getAttribute('data-heatmap-state'), 'ready');
    assert.equal(await page.getByTestId('fatigue-period-select').inputValue(), 'this_week');
    assert.ok(await page.getByTestId('fatigue-bar-list').isVisible());
    assert.ok(await page.getByTestId('fatigue-no-logged').isVisible());
    return { heatmap: 'ready', period: 'this_week', planned: 'populated', logged: 'empty' };
  }
  return { heading: 'visible' };
}

async function main() {
  const [baseURL, output] = process.argv.slice(2);
  assert.match(baseURL, /^http:\/\/127\.0\.0\.1:[1-9][0-9]*$/);
  const provenance = JSON.parse(fs.readFileSync(path.join(output, 'identity.json'), 'utf8'));
  const fixture = await fetch(new URL('/__diagnostic_fixture', baseURL), {
    redirect: 'error', signal: AbortSignal.timeout(10000),
  });
  assert.equal(fixture.status, 200);
  assert.deepEqual(await fixture.json(), provenance);
  assert.equal(playwright, '1.61.0');
  const browser = await chromium.launch();
  const report = { node: process.version, settings: { ...options, scale, theme: 'light', zoom: '1' },
    browser: { chromium: browser.version(), playwright }, routes: {}, readiness: {} };
  try {
    assert.equal(report.browser.chromium, chromiumVersion);
    const session = await browser.newBrowserCDPSession();
    const { arguments: launchArguments } = await session.send('Browser.getBrowserCommandLine');
    const executable = launchArguments[0].replace(/^"|"$/g, '');
    assert.ok(path.isAbsolute(executable), 'Expected an absolute Chromium executable');
    report.browser.executable_sha256 = createHash('sha256').update(fs.readFileSync(executable)).digest('hex');
    await session.detach();
    for (const route of routes) {
      const context = await browser.newContext({ baseURL, ...options });
      try {
        await context.addCookies([{url:baseURL, name:'ui-scale-level', value:scale}]);
        await context.addInitScript(level => {
          localStorage.setItem('darkMode','false');
          localStorage.setItem('ui-scale-level',level);
        }, scale);
        const page = await context.newPage();
        // Fix Date/Date.now while leaving timers, rAF and CSS animations on the live clock.
        await page.clock.setFixedTime(new Date(provenance.as_of_utc));
        const response = await page.goto(route, {waitUntil:'networkidle'});
        assert.equal(response.status(), 200, route);
        assert.equal(response.url(), baseURL + route, route);
        assert.equal(await response.headerValue('X-HT-K62-Run'), provenance.fixture_id, route);
        const heading = page.locator('main h1').first();
        await heading.waitFor();
        assert.ok((await heading.innerText()).trim(), route);
        await settle(page);
        const result = await page.evaluate(measure);
        assert.equal(result.theme, 'light', route);
        assert.equal(result.zoom, '1', route);
        assert.equal(result.width, 1440, route);
        assert.equal(result.height, 900, route);
        const environment = await page.evaluate(() => ({
          locale: navigator.language, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          dpr: devicePixelRatio, light: matchMedia('(prefers-color-scheme: light)').matches,
          motion: matchMedia('(prefers-reduced-motion: no-preference)').matches,
          scale: localStorage.getItem('ui-scale-level'), now: new Date().toISOString(),
        }));
        assert.deepEqual(environment, { locale: 'en-US', timezone: 'UTC', dpr: 1, light: true,
          motion: true, scale, now: new Date(provenance.as_of_utc).toISOString() }, route);
        const cookie = (await context.cookies()).find(item => item.name === 'ui-scale-level');
        assert.equal(cookie?.value, scale, route);
        report.readiness[route] = await fixtureReadiness(page, route);
        report.routes[route] = result;
      } finally { await context.close(); }
    }
  } finally { await browser.close(); }
  const rows = Object.values(report.routes).flatMap(item => item.rows);
  report.counts = {
    shadows:new Set(rows.map(row=>row.shadow).filter(s=>s!=='none')).size,
    cornerRadii:new Set(rows.flatMap(row=>row.corners).filter(r=>r!=='0px')).size,
    buttonSignatures:new Set(rows.filter(row=>row.button).map(row=>JSON.stringify(row.button))).size,
  };
  fs.writeFileSync(path.join(output, 'raw.json'), JSON.stringify(report, null, 2), { flag: 'wx' });
}
main().catch(error => { console.error(error); process.exitCode = 1; });
