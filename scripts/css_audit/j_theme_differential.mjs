/**
 * WP4.4-j — whole-page computed-value differential across every route, in both
 * themes.
 *
 * j's rollback criteria are asymmetric and both are absolute: *any* dark-mode
 * rendering difference, and *any* light-mode difference at all — a dark-only
 * file that changes light rendering means the classification was wrong. So this
 * measures both themes and treats a light difference as the louder failure.
 *
 * Scope is the whole document, not a subtree. `theme-dark.css` is not confined
 * to one component family the way the `:is()` family in WP4.4-i was; its rules
 * reach tables, forms, cards, the navbar, headings and the welcome hero, so any
 * subtree scope would be a guess about where a regression may appear.
 *
 * Controls, each fatal:
 *   M5  same-CSS control   every context captured twice; any differing record
 *                          invalidates the run before its numbers are quoted
 *   --  own app            refuse to measure a server this run did not start
 *   --  served digest      the bytes the browser cascaded, not the bytes on disk
 *   --  theme applied      `data-theme` must actually land, or the dark half
 *                          measures the light cascade
 *   --  DOM presence       every context must find a nonzero element count
 *   M6a transition settle  a transitioned property reads back its pre-transition
 *                          value, so an unsettled read measures the clock
 *
 * usage:
 *   node scripts/css_audit/j_theme_differential.mjs \
 *     [--root <checkout>] [--routes a,b] [--widths 375,768,1440] \
 *     --out <new folder, default artifacts/wp4_4/j/computed>
 *
 * The starting database is always the output of `i_seed_probe_db.py`.
 */
import { chromium } from '@playwright/test';
import { writeFileSync, readFileSync } from 'node:fs';
import { join, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { freshOutput, refuseRetiredOptions, startIsolatedApp } from '../isolated-app.cjs';

const SELF_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

const argv = process.argv.slice(2);
const arg = (name, fallback = null) => {
  const i = argv.indexOf(name);
  return i < 0 ? fallback : argv[i + 1];
};
refuseRetiredOptions(argv);

const root = resolve(arg('--root', SELF_ROOT));
const outDir = resolve(arg('--out', 'artifacts/wp4_4/j/computed'));
const WIDTHS = arg('--widths', '375,768,1440').split(',').map(Number);
const THEMES = ['light', 'dark'];

const ONLY = arg('--routes') ? new Set(arg('--routes').split(',')) : null;

const ROUTES = [
  { key: 'welcome', url: '/' },
  { key: 'workout-plan', url: '/workout_plan' },
  { key: 'workout-log', url: '/workout_log' },
  { key: 'weekly-summary', url: '/weekly_summary' },
  { key: 'session-summary', url: '/session_summary' },
  { key: 'progression', url: '/progression' },
  { key: 'body-composition', url: '/body_composition' },
  { key: 'volume-splitter', url: '/volume_splitter' },
  { key: 'user-profile', url: '/user_profile' },
  { key: 'backup', url: '/backup' },
  { key: 'fatigue', url: '/fatigue' },
];

/**
 * The union of properties `theme-dark.css` can move, expanded to longhands. A
 * shorthand read back from the CSSOM is not comparable, so every entry is a
 * longhand.
 */
const PROPERTIES = [
  'background-color', 'background-image', 'background-clip', 'background-origin',
  'border-top-width', 'border-right-width', 'border-bottom-width', 'border-left-width',
  'border-top-style', 'border-right-style', 'border-bottom-style', 'border-left-style',
  'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color',
  'border-top-left-radius', 'border-top-right-radius',
  'border-bottom-left-radius', 'border-bottom-right-radius',
  'box-shadow', 'color', 'opacity', 'visibility', 'display',
  'font-weight', 'text-shadow', 'outline-color', 'outline-style', 'outline-width',
  'transition-duration', 'transition-property', 'animation-duration', 'animation-name',
  'backdrop-filter', '-webkit-backdrop-filter', 'fill', 'stroke',
];

const fileSha = (path) => createHash('sha256').update(readFileSync(path)).digest('hex');

async function assertServed(expected) {
  const response = await fetch(`${app.url}/static/css/theme-dark.css`);
  if (!response.ok) throw new Error(`could not fetch theme-dark.css: ${response.status}`);
  const served = createHash('sha256').update(Buffer.from(await response.arrayBuffer())).digest('hex');
  if (served !== expected) {
    throw new Error(`server serves theme-dark.css ${served} but ${root} has ${expected}`);
  }
  return served;
}

async function captureContext(browser, route, theme, width) {
  const context = await browser.newContext({
    viewport: { width, height: 900 },
    colorScheme: theme === 'dark' ? 'dark' : 'light',
    reducedMotion: 'no-preference',
    extraHTTPHeaders: app.headers,
  });
  const page = await context.newPage();
  try {
    await page.goto(`${app.url}${route.url}`, { waitUntil: 'networkidle' });
    await page.evaluate((v) => document.documentElement.setAttribute('data-theme', v), theme);
    const applied = await page.evaluate(() => document.documentElement.getAttribute('data-theme'));
    if (applied !== theme) throw new Error(`data-theme did not land on ${route.key}|${theme}|${width}`);
    // Freeze the animation timeline at the browser level before anything is
    // read. The welcome hero runs eight `animation-iteration-count: infinite`
    // elements that the WP4.4-a ledger records as having no rest state, and
    // pausing them from script races animations that start after the call --
    // that intermittently reddened this run's own same-CSS control. Setting the
    // CDP playback rate to 0 stops the timeline for animations that already
    // exist and any that begin later, and it mutates no CSS, so the cascade
    // under test is untouched.
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Animation.enable');
    await cdp.send('Animation.setPlaybackRate', { playbackRate: 0 });
    await page.evaluate(() => {
      for (const animation of document.getAnimations({ subtree: true })) {
        if (animation.constructor?.name === 'CSSTransition') { animation.finish(); continue; }
        const iterations = animation.effect?.getComputedTiming?.().iterations ?? 1;
        if (iterations === Infinity) { animation.currentTime = 0; animation.pause(); }
        else { animation.finish(); }
      }
    });
    const records = await page.evaluate((props) => {
      const path = (el) => {
        const parts = [];
        for (let n = el; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
          const i = Array.prototype.indexOf.call(n.parentElement?.children ?? [], n) + 1;
          parts.unshift(`${n.tagName.toLowerCase()}:nth-child(${i})`);
        }
        return parts.join('>');
      };
      const out = {};
      for (const el of document.querySelectorAll('body, body *')) {
        const cs = getComputedStyle(el);
        const values = {};
        for (const p of props) values[p] = cs.getPropertyValue(p);
        out[path(el)] = values;
      }
      return out;
    }, PROPERTIES);
    return { records, count: Object.keys(records).length };
  } finally {
    await context.close();
  }
}

// ---------------------------------------------------------------------------

freshOutput(outDir);

const onDisk = fileSha(join(root, 'static/css/theme-dark.css'));
const app = await startIsolatedApp({ root, seed: 'probe' });
const contexts = {};
const presence = {};
const failures = [];
const controlDetail = {};
const served = await assertServed(onDisk);
const browser = await chromium.launch();
try {
  for (const route of ROUTES.filter((r) => !ONLY || ONLY.has(r.key))) {
    for (const theme of THEMES) {
      for (const width of WIDTHS) {
        const label = `${route.key}|${theme}|${width}`;
        const first = await captureContext(browser, route, theme, width);
        // M5: the same context twice. A run whose own captures disagree
        // cannot be quoted, whatever the before/after diff says.
        const second = await captureContext(browser, route, theme, width);
        const a = JSON.stringify(first.records);
        const b = JSON.stringify(second.records);
        if (a !== b) {
          // Record which elements moved. A count alone cannot distinguish a
          // harness defect from the animated elements the WP4.4-a ledger
          // already records as having no rest state.
          const moved = [];
          for (const key of Object.keys(first.records)) {
            const x = first.records[key]; const y = second.records[key] ?? {};
            for (const prop of Object.keys(x)) {
              if (x[prop] !== y[prop]) moved.push({ element: key, prop, a: x[prop], b: y[prop] });
            }
          }
          failures.push(`${label}: same-CSS control differed in ${moved.length} value(s)`);
          controlDetail[label] = moved.slice(0, 40);
        }
        if (first.count === 0) failures.push(`${label}: zero elements captured`);
        contexts[label] = first.records;
        presence[label] = { elements: first.count };
        console.log(`  ${label}: ${first.count} elements`);
      }
    }
  }
} finally {
  await browser.close();
}

await app.stop({ passed: failures.length === 0 });
writeFileSync(join(outDir, 'computed.json'), JSON.stringify({ contexts }));
writeFileSync(join(outDir, 'meta.json'), `${JSON.stringify({
  meta: {
    root,
    themeDarkCssSha256: onDisk,
    servedThemeDarkCssSha256: served,
    // The database before the app opened it: Flask mutates it on startup
    // (initializers, auto-backup), so a later digest differs between two halves
    // fed identical input and makes the diff refuse a legitimate pair.
    frozenDbSha256: app.databaseSha256,
    widths: WIDTHS,
    themes: THEMES,
    routes: ROUTES.map((r) => r.key),
    properties: PROPERTIES,
    controlsPassed: failures.length === 0,
  },
  presence,
  failures,
  controlDetail,
}, null, 2)}\n`);

console.log(`\ntheme-dark.css sha256: ${onDisk}`);
console.log(failures.length ? `FAIL — ${failures.length} control failure(s)` : 'PASS — all controls clean');
process.exit(failures.length ? 1 : 0);
