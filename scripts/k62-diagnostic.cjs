// K62 rest-state measurements. The sampler and count definitions come from diagnostic-preview.cjs.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { format } = require('node:util');
const { chromium } = require('@playwright/test');
const { version: playwright } = require('@playwright/test/package.json');
const { debug } = require('playwright-core/lib/utilsBundle');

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
const interPath = '/static/vendor/inter/fonts/inter-latin.woff2';
// Names from e2e/scripts/build_visual_seed.py. The rendered IDs come from the seeded tables.
const exerciseNames = ['Barbell Bench Press', 'Barbell Bent Over Row', 'Barbell Curl',
  'Barbell Deadlift', 'Barbell Seated Military Press', 'Barbell Squat'];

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

async function visibleText(locator) {
  assert.ok(await locator.isVisible(), `${locator} must be visible`);
  return (await locator.innerText()).trim();
}

function distinctIds(records, diagnostic) {
  const ids = records.map(record => record.id);
  assert.ok(ids.every(id => /^[1-9]\d*$/.test(id)), diagnostic);
  assert.equal(new Set(ids).size, records.length, diagnostic);
}

async function workoutRows(page, plan) {
  const selector = plan ? '#workout_plan_table_body tr[data-exercise-id]' : '#workout-log-table tbody tr[data-log-id]';
  const records = await page.locator(`${selector}:visible`).evaluateAll((rows, attribute) => rows.map(row => ({
    id: row.getAttribute(attribute), name: row.querySelector('.exercise-name')?.textContent.trim(),
  })), plan ? 'data-exercise-id' : 'data-log-id');
  assert.deepEqual(records.map(row => row.name).sort(), exerciseNames, selector);
  distinctIds(records, selector);
  return { records: records.sort((a, b) => Number(a.id) - Number(b.id)) };
}

async function seededTable(page, progression) {
  const selector = progression ? '.current-goals tbody' : '[data-bc-history-table] tbody, .bc-table tbody';
  const records = await page.locator(selector).evaluateAll((groups, isProgression) => groups.map(body =>
    Array.from(body.rows).filter(row => row.checkVisibility()).map(row => isProgression
      ? row.querySelector('[data-goal-id]')?.getAttribute('data-goal-id') ?? null
      : row.getAttribute('data-bc-snapshot-id'))), progression);
  const populated = records.filter(ids => ids.length);
  assert.equal(populated.length, 1, selector);
  const visibleIds = populated[0].map(Number).sort((a, b) => a - b);
  assert.deepEqual(visibleIds, [1, 2, 3], selector);
  return { visible_ids: visibleIds };
}

async function summaryReadiness(page, weekly) {
  const filter = new URL(page.url()).searchParams;
  const period = await visibleText(page.locator('.fatigue-badge__period'));
  const score = await visibleText(page.locator('.fatigue-badge__score'));
  assert.equal(period, weekly ? 'Planned weekly volume' : 'Heaviest planned routine: GYM - Full Body - Workout A');
  assert.match(score, /^[1-9]\d*$/);
  const contribution = await page.locator('#contribution-mode').inputValue();
  assert.equal(contribution, 'total');
  const categoryRows = await page.locator('#categories-table-body tr:visible').evaluateAll(rows =>
    rows.filter(row => row.cells.length === 3).map(row => ({
      category: row.cells[0].textContent.trim(),
      subcategory: row.cells[1].textContent.trim(),
      // The archived refresh renders the same three columns without data-label.
      exercises: Number((row.querySelector('[data-label="Total Exercises"]') ?? row.cells[2]).textContent),
    })));
  assert.ok(categoryRows.length > 0 && categoryRows.every(row =>
    row.category && row.subcategory && Number.isInteger(row.exercises) && row.exercises > 0),
  'Expected populated exercise category rows');
  const filters = Object.fromEntries(['routine', 'start_date', 'end_date'].map(key => [key, filter.get(key)]));
  assert.ok(Object.values(filters).every(value => value === null), 'Expected default routine and date filters');
  return { contribution, period, score: Number(score), category_rows: categoryRows, filters };
}

async function backupReadiness(page) {
  const selector = '#backup-center-list [data-role="backup-record"][data-backup-id]:visible';
  const records = await page.locator(selector).evaluateAll(rows => rows.map(row => ({
    id: row.dataset.backupId,
    name: row.querySelector('.backup-record-name')?.textContent.trim(),
    kind: row.querySelector('.backup-record-badge')?.textContent.trim(),
    exercises: row.querySelector('.backup-record-meta span')?.textContent.trim(),
    selected: row.classList.contains('is-selected'),
  })));
  assert.equal(records.length, 4, selector);
  distinctIds(records, selector);
  assert.equal(new Set(records.map(record => record.name)).size, 4, selector);
  assert.ok(records.every(record => record.name && record.kind === 'Manual' && /^\d+ exercises$/.test(record.exercises)), selector);
  const selected = records.filter(record => record.selected);
  assert.equal(selected.length, 1, selector);
  const detailCount = await visibleText(page.locator('#backup-detail-count'));
  assert.equal(`${detailCount} exercises`, selected[0].exercises);
  const totals = await Promise.all(['total', 'manual', 'auto'].map(key =>
    visibleText(page.locator(`#backup-${key}-count`))));
  assert.deepEqual(totals, ['4', '4', '0']);
  return { records: records.sort((a, b) => Number(a.id) - Number(b.id)), totals: totals.map(Number) };
}

async function fatigueReadiness(page) {
  assert.equal(await page.getByTestId('fatigue-page').getAttribute('data-heatmap-state'), 'ready');
  assert.equal(await page.getByTestId('fatigue-period-select').inputValue(), 'this_week');
  assert.ok(await page.getByTestId('fatigue-no-logged').isVisible());
  const bars = await page.locator('[data-testid="fatigue-muscle-bar"]:visible').evaluateAll(items => items.map(bar => ({
    muscle: bar.dataset.muscle,
    planned: Number(bar.querySelector('[data-testid="fatigue-bar-planned"] [role="meter"]')?.getAttribute('aria-valuenow')),
    logged: Number(bar.querySelector('[data-testid="fatigue-bar-logged"] [role="meter"]')?.getAttribute('aria-valuenow')),
  })));
  assert.equal(bars.length, 9);
  assert.ok(bars.every(bar => bar.muscle && bar.planned > 0 && bar.logged === 0));
  const regions = await page.locator('[data-heatmap-panel] svg .muscle-region[data-heatmap-band]:visible')
    .evaluateAll(items => items.filter(region => region.dataset.heatmapBand).map(region => region.dataset.canonicalMuscles).sort());
  assert.ok(regions.includes('chest'), 'Expected a scored planned chest region');
  return { period: 'this_week', bars: bars.sort((a, b) => a.muscle.localeCompare(b.muscle)), scored_regions: regions };
}

async function fixtureReadiness(page, route) {
  switch (route) {
    case '/':
      assert.equal(await visibleText(page.locator('#welcome #science-heading')), 'Science-Based Training');
      return { science_heading: 'Science-Based Training' };
    case '/workout_plan': return workoutRows(page, true);
    case '/workout_log': return workoutRows(page, false);
    case '/weekly_summary': return summaryReadiness(page, true);
    case '/session_summary': return summaryReadiness(page, false);
    case '/progression': return seededTable(page, true);
    case '/body_composition': return seededTable(page, false);
    case '/volume_splitter': {
      const sliders = await page.locator('#sliders input.volume-slider:visible').evaluateAll(inputs =>
        inputs.map(input => input.dataset.muscle).sort());
      assert.ok(sliders.includes('Chest') && sliders.every(Boolean), 'Expected real volume sliders');
      assert.equal((await page.locator('#history-body').textContent()).trim(), 'No saved volume plans yet.');
      assert.equal(await page.locator('#history-body [data-plan-id]').count(), 0);
      return { sliders, saved_plans: 0 };
    }
    case '/backup': return backupReadiness(page);
    case '/user_profile':
      assert.equal(await visibleText(page.locator('[data-body-fat-value]')), '17.2%');
      assert.ok(await page.locator('[data-bodymap-pane="front"] svg .muscle-region').first().isVisible());
      return { latest_body_fat: '17.2%', coverage: 'front' };
    case '/fatigue': return fatigueReadiness(page);
    default: assert.fail(`No readiness witness for ${route}`);
  }
}

async function verifyInter(page, responses, fixtureId, route) {
  assert.ok(responses.length > 0, `${route} must fetch the bundled Latin Inter font`);
  for (const response of responses) {
    assert.equal(response.status(), 200, route);
    assert.equal(await response.headerValue('X-HT-K62-Run'), fixtureId, route);
    assert.equal(await response.finished(), null, route);
  }
  const loaded = await page.evaluate(() => ({
    family: getComputedStyle(document.body).fontFamily.split(',')[0].replace(/["']/g, '').trim(),
    face: [...document.fonts].some(face => face.family.replace(/["']/g, '') === 'Inter' && face.status === 'loaded'),
  }));
  assert.deepEqual(loaded, { family: 'Inter', face: true }, route);
  return interPath;
}

async function launchBrowser() {
  // Capture the binary used by the default launch. executablePath() can identify
  // the full Chromium install while a headless launch uses the separate shell.
  const savedLog = debug.log;
  const savedNamespaces = debug.disable();
  let executable;
  debug.log = (...args) => {
    const match = format(...args).match(/<launching> (.+?) --/);
    if (match) executable = match[1];
  };
  debug.enable('pw:browser');
  try {
    const browser = await chromium.launch();
    try {
      assert.ok(executable && path.isAbsolute(executable), 'Expected Playwright to report its Chromium executable');
      const executableHash = createHash('sha256').update(fs.readFileSync(executable)).digest('hex');
      return { browser, executableHash };
    } catch (error) {
      await browser.close();
      throw error;
    }
  } finally {
    debug.log = savedLog;
    debug.enable(savedNamespaces);
  }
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
  const { browser, executableHash } = await launchBrowser();
  const report = { node: process.version, settings: { ...options, scale, theme: 'light', zoom: '1' },
    browser: { chromium: browser.version(), playwright, executable_sha256: executableHash }, routes: {}, readiness: {} };
  try {
    assert.equal(report.browser.chromium, chromiumVersion);
    for (const route of routes) {
      // The server refuses a write that does not name its isolation run.
      const context = await browser.newContext({
        baseURL, ...options, extraHTTPHeaders: { 'X-HT-Run': process.env.HT_RUN_ID },
      });
      try {
        await context.addCookies([{url:baseURL, name:'ui-scale-level', value:scale}]);
        await context.addInitScript(level => {
          localStorage.setItem('darkMode','false');
          localStorage.setItem('ui-scale-level',level);
        }, scale);
        const page = await context.newPage();
        const fontResponses = [];
        page.on('response', response => {
          const url = new URL(response.url());
          if (response.request().resourceType() === 'font' && url.origin === baseURL && url.pathname === interPath) {
            fontResponses.push(response);
          }
        });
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
        report.readiness[route].font = await verifyInter(page, fontResponses, provenance.fixture_id, route);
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
