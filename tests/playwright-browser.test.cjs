const assert = require('node:assert/strict');
const { mkdtempSync, readFileSync, readdirSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { test } = require('node:test');
const { chromiumOptions } = require('../scripts/playwright-browser.cjs');

const read = file => readFileSync(join(__dirname, '..', file), 'utf8');
const windows = (env, options = {}) => chromiumOptions(options, env, 'win32');

for (const [setting, expected] of [
  [undefined, { channel: 'chrome' }],
  ['', { channel: 'chrome' }],
  ['chrome', { channel: 'chrome' }],
  ['bundled', {}],
  ['chromium', { channel: 'chromium' }],
]) {
  test(`ordinary Windows launch with HT_PW_CHANNEL=${setting}`, () => {
    assert.deepEqual(windows({ HT_PW_CHANNEL: setting }), expected);
  });
}

test('a typo cannot silently change the local browser', () => {
  assert.throws(() => windows({ HT_PW_CHANNEL: 'chorme' }), /HT_PW_CHANNEL/);
});

for (const platform of ['linux', 'darwin']) {
  test(`${platform} keeps the default even with a Windows override`, () => {
    assert.deepEqual(chromiumOptions({}, { HT_PW_CHANNEL: 'chrome' }, platform), {});
  });
}

for (const env of [
  { CI: '1' }, { GITHUB_ACTIONS: 'true' }, { PW_VISUAL_SEED: '1' },
  { FRAME_RUN: 'scratch' }, { FRAME_CHECK: 'workout-log-ordinary.check.ts' },
]) {
  test(`${Object.keys(env)[0]} takes priority over Chrome`, () => {
    assert.deepEqual(windows({ ...env, HT_PW_CHANNEL: 'chrome' }), {});
  });
}

test('standalone launch preserves arguments and honors bundled mode', () => {
  const args = ['--disable-background-networking', '--force-color-profile=srgb'];
  const options = Object.freeze({ args, headless: true });
  assert.deepEqual(windows({}, options), { args, headless: true, channel: 'chrome' });
  assert.deepEqual(windows({ HT_PW_CHANNEL: 'bundled' }, options), options);
  assert.match(read('scripts/baseline_contact_sheet.mjs'), /chromium\.launch\(chromiumOptions\(\)\)/);
});

test('missing Chrome leaves an actionable Playwright failure, without retrying bundled',
  { skip: process.platform !== 'win32' }, t => {
    const { spawnSync } = require('node:child_process');
    // Playwright allocates both profile and artifact directories before resolving Chrome.
    const scratch = mkdtempSync(join(tmpdir(), 'ht-pw-missing-'));
    t.after(() => rmSync(scratch, { recursive: true, force: true }));
    // Isolate Chrome discovery in a child. No browser or OS installation changes.
    const result = spawnSync(process.execPath, ['-e', `
      for (const key of ['LOCALAPPDATA', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'HOMEDRIVE']) {
        // An existing file cannot contain a Chrome installation.
        process.env[key] = process.execPath;
      }
      const { chromium } = require('@playwright/test');
      const { chromiumOptions } = require('./scripts/playwright-browser.cjs');
      chromium.launch(chromiumOptions({}, {})).then(browser => browser.close());
    `], {
      cwd: join(__dirname, '..'),
      env: { ...process.env, TEMP: scratch, TMP: scratch, TMPDIR: scratch },
      encoding: 'utf8',
    });
    assert.equal(result.status, 1);
    assert.match(result.stderr, /distribution 'chrome' is not found/);
  });

test('a pinned executable or explicit channel is authoritative', () => {
  const executable = { executablePath: 'pinned/chromium', headless: true };
  assert.deepEqual(windows({ HT_PW_CHANNEL: 'chrome' }, executable), executable);
  assert.deepEqual(windows({}, { channel: 'msedge' }), { channel: 'msedge' });
  assert.throws(() => windows({}, { ...executable, channel: 'chrome' }), /executablePath/);
});

test('selection belongs only to the Chromium project, never shared Firefox/WebKit settings', () => {
  const config = require('../playwright.config.ts').default;
  assert.equal(config.use.channel, undefined);
  for (const project of config.projects) {
    const expected = project.name === 'chromium' ? chromiumOptions().channel : undefined;
    assert.equal(project.use.channel, expected);
  }
  assert.ok(config.projects.find(p => p.name === 'chromium').use.launchOptions.args.includes('--disable-gpu'));
});

test('direct mixed runs and snapshot updates pin every capture and visual-seed spec', async () => {
  const runner = read('scripts/run-playwright.ps1');
  const group = runner.match(/\$VisualSeedSpecs\s*=\s*@\(([^)]+)\)/)[1];
  for (const file of readdirSync(join(__dirname, '../e2e')).filter(f => f.endsWith('.spec.ts'))) {
    const spec = read('e2e/' + file);
    const capture = /\b(toHaveScreenshot|expectFullPageScreenshot|toMatchSnapshot)\(/.test(spec);
    assert.equal(spec.includes('test.use(pinnedChromium)'), capture || group.includes('e2e/' + file), file);
  }
  const { pinnedChromium } = require('../e2e/visual-helpers.ts');
  let channel = 'chrome';
  await pinnedChromium.channel({}, async value => { channel = value; });
  assert.equal(channel, undefined);
});
