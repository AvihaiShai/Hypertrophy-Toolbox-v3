const assert = require('node:assert/strict');
const { execFileSync, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const { tmpdir } = require('node:os');
const path = require('node:path');
const { after, beforeEach, test } = require('node:test');
const {
  assertExpectedOutputs, effectiveOutputs, isListing, prepareRun, publicId, refuseUsedOutputs, requireRepositoryRoot,
} = require('../scripts/playwright-run.cjs');

const temp = fs.realpathSync(fs.mkdtempSync(path.join(tmpdir(), 'playwright run ')));
after(() => fs.rmSync(temp, { recursive: true }));

let root;
beforeEach(() => {
  root = fs.mkdtempSync(path.join(temp, 'root-'));
  // refuseUsedOutputs() remembers its last result for UI mode.
  delete globalThis[Symbol.for('hypertrophy-toolbox.playwright-outputs')];
});

const evidence = name => {
  const folder = path.resolve(root, name);
  fs.mkdirSync(folder, { recursive: true });
  fs.writeFileSync(path.join(folder, 'evidence.txt'), 'keep me');
  return folder;
};
const check = ({ argv = [], env = {}, reporters = [['html', { outputFolder: 'new/report' }]], outputDir = 'new/results' } = {}) =>
  refuseUsedOutputs({ argv, env, root, outputDir, reporters });
const reporter = name => [[name, {}]];

// Every setting that made Playwright clear a folder with results in it.
const SOURCES = {
  '--output <dir>': dir => ({ argv: ['test', '--output', dir] }),
  '--output=<dir>': dir => ({ argv: ['test', `--output=${dir}`] }),
  'a repeated --output, where the last one wins': dir => ({ argv: ['--output', 'other', `--output=${dir}`] }),
  'outputDir in the config': dir => ({ outputDir: dir }),
  'the HTML folder in the config': dir => ({ reporters: [['html', { outputFolder: dir }]] }),
  PLAYWRIGHT_HTML_OUTPUT_DIR: dir => ({ env: { PLAYWRIGHT_HTML_OUTPUT_DIR: dir } }),
  PLAYWRIGHT_HTML_REPORT: dir => ({ env: { PLAYWRIGHT_HTML_REPORT: dir } }),
  'PLAYWRIGHT_HTML_REPORT with --reporter=html': dir => ({
    argv: ['--reporter=html'], env: { PLAYWRIGHT_HTML_REPORT: dir }, reporters: [['list']],
  }),
  'PLAYWRIGHT_HTML_REPORT with --add-reporter html': dir => ({
    argv: ['--add-reporter', 'html'], env: { PLAYWRIGHT_HTML_REPORT: dir }, reporters: [['list']],
  }),
  'PLAYWRIGHT_BLOB_OUTPUT_DIR with the blob reporter': dir => ({
    argv: ['--reporter', 'list,blob'], env: { PLAYWRIGHT_BLOB_OUTPUT_DIR: dir },
  }),
  'PW_TEST_REPORTER, which Playwright adds by itself': dir => ({
    env: { PW_TEST_REPORTER: 'blob', PLAYWRIGHT_BLOB_OUTPUT_DIR: dir },
  }),
  '--output before "--", where a later one is a test file': dir => ({
    argv: ['--output', dir, '--', '--output=other', '--list'],
  }),
  '--output with a search for "--list"': dir => ({ argv: ['--output', dir, '-g', '--list'] }),
  '--output with a search for "--output=other"': dir => ({ argv: ['--output', dir, '-g', '--output=other'] }),
  '--output after a search for "--"': dir => ({ argv: ['-g', '--', `--output=${dir}`] }),
  'the coverage reporter': dir => ({ reporters: [['coverage', { outputDir: dir }]] }),
  'UI mode with --output': dir => ({ argv: ['test', '--ui', '--output', dir] }),
  'headed mode with --output': dir => ({ argv: ['test', '--headed', '--output', dir] }),
};

for (const [source, options] of Object.entries(SOURCES)) {
  test(`${source}: a folder with results stops the run and stays unchanged`, () => {
    for (const name of ['old results', path.join(root, 'absolute')]) {
      const folder = evidence(name);
      assert.throws(() => check(options(name)), error => error.message.includes(`is not empty: ${folder}`));
      assert.equal(fs.readFileSync(path.join(folder, 'evidence.txt'), 'utf8'), 'keep me');
    }
  });

  test(`${source}: a new and an empty folder both work`, () => {
    check(options('brand new'));
    fs.mkdirSync(path.join(root, 'empty'));
    check(options('empty'));
    assert.deepEqual(fs.readdirSync(root), ['empty']);
  });
}

test('a link to an empty folder is refused', () => {
  fs.mkdirSync(path.join(root, 'target'));
  fs.symlinkSync(path.join(root, 'target'), path.join(root, 'link'), 'junction');
  assert.throws(() => check({ argv: ['--output=link'] }), /--output is a link/);
});

const FILES = {
  'json variable': ['json', { PLAYWRIGHT_JSON_OUTPUT_FILE: 'out/old.txt' }],
  'junit variable': ['junit', { PLAYWRIGHT_JUNIT_OUTPUT_FILE: 'out/old.txt' }],
  'json folder and name': ['json', { PLAYWRIGHT_JSON_OUTPUT_DIR: 'out', PLAYWRIGHT_JSON_OUTPUT_NAME: 'old.txt' }],
  'blob file': ['blob', { PLAYWRIGHT_BLOB_OUTPUT_FILE: 'out/old.txt' }],
  'blob name that leads out of the default folder': ['blob', { PLAYWRIGHT_BLOB_OUTPUT_NAME: '../out/old.txt' }],
  'blob name that leads out of its own folder': [
    'blob', { PLAYWRIGHT_BLOB_OUTPUT_DIR: 'new/blob', PLAYWRIGHT_BLOB_OUTPUT_NAME: '../../out/old.txt' },
  ],
  'last-run file': ['list', { PLAYWRIGHT_LAST_RUN_OUTPUT_FILE: 'out/old.txt' }],
};
for (const [source, [name, env]] of Object.entries(FILES)) {
  test(`${source}: an existing file is refused, a new one is not`, () => {
    check({ reporters: reporter(name), env });
    fs.mkdirSync(path.join(root, 'out'));
    fs.writeFileSync(path.join(root, 'out', 'old.txt'), 'keep me');
    delete globalThis[Symbol.for('hypertrophy-toolbox.playwright-outputs')];
    assert.throws(() => check({ reporters: reporter(name), env }), /already exists/);
  });
}

test('an absolute report name is checked where it leads, in a listing too', () => {
  const old = path.join(evidence('out'), 'evidence.txt');
  for (const name of ['blob', 'json', 'junit', 'perfetto']) {
    const env = { [`PLAYWRIGHT_${name.toUpperCase()}_OUTPUT_NAME`]: old };
    for (const argv of [[], ['--list']]) {
      assert.throws(() => check({ argv, env, reporters: reporter(name) }), /OUTPUT_NAME already exists/, name);
    }
    assert.throws(() => check({ reporters: [[name, { fileName: old }]] }), /report already exists/, name);
  }
});

const TEST_ID = '0967d5d1b1e4eb0107c6-1bc57320d29adc319921';
const lastRun = (status, failedTests, more) => JSON.stringify({ status, failedTests, ...more }, undefined, 2);
const LAST_RUN = lastRun('failed', [TEST_ID]);
const NOT_LAST_RUNS = [
  '', '{}', 'null', 'SQLite format 3', '{"status": "failed"}',
  '{"status":"archived","failedTests":[],"notes":"keep these results"}',
  lastRun('archived', []), lastRun('failed', ['a']), lastRun('failed', [TEST_ID, 1]), lastRun('failed', {}),
  lastRun('failed', [], { notes: 'keep' }), JSON.stringify(JSON.parse(LAST_RUN)), `${LAST_RUN}\n`,
];
const LAST_RUN_SETTINGS = {
  PLAYWRIGHT_LAST_RUN_OUTPUT_FILE: name => ({ argv: ['--last-failed'], env: { PLAYWRIGHT_LAST_RUN_OUTPUT_FILE: name } }),
  '--last-failed-file': name => ({ argv: ['--last-failed', '--last-failed-file', name] }),
};
for (const [source, options] of Object.entries(LAST_RUN_SETTINGS)) {
  test(`${source}: --last-failed may replace the result of an earlier run only`, () => {
    const file = path.join(root, 'last.json');
    check(options('last.json'));
    delete globalThis[Symbol.for('hypertrophy-toolbox.playwright-outputs')];
    for (const content of NOT_LAST_RUNS) {
      fs.writeFileSync(file, content);
      assert.throws(() => check(options('last.json')), /is not the result of an earlier run/, content);
    }
    fs.writeFileSync(file, LAST_RUN);
    const { argv: [, ...withoutLastFailed], env } = options('last.json');
    assert.throws(() => check({ argv: withoutLastFailed, env }), /last-run file already exists/);
    check(options('last.json'));
  });

  test(`${source}: --last-failed never reaches the application's own folders`, () => {
    for (const name of ['data/last.json', 'logs/last.json', 'data/..last.json']) {
      fs.mkdirSync(path.join(root, path.dirname(name)), { recursive: true });
      fs.writeFileSync(path.join(root, name), LAST_RUN);
      for (const spelling of [name, path.join(root, name)]) {
        assert.throws(() => check(options(spelling)), /application's own (data|logs) folder/, spelling);
      }
    }
  });
}

// e2e/playwright.frame.config.ts is not in the folder that Playwright starts in.
test("a config's own values start at its folder, everything else at the root", () => {
  const paths = (more = {}, own = false) => {
    const { folders, files } = effectiveOutputs({
      argv: [], env: {}, root, configDir: path.join(root, 'e2e'), outputDir: 'results', reporters: [], ...more,
    });
    return [...folders, ...files].filter(item => Boolean(item.own) === own)
      .map(item => path.relative(root, item.path).replaceAll('\\', '/'));
  };
  assert.deepEqual(paths(), ['e2e/results']);
  assert.deepEqual(paths({ argv: ['--output=results'] }), ['results']);
  // What Playwright writes by itself: 1.66.0 puts the last run elsewhere only if it is told to.
  const patch = 'results/rebaselines.patch';
  assert.deepEqual(paths({}, true), ['e2e/results/.last-run.json', `e2e/${patch}`]);
  assert.deepEqual(paths({ argv: ['--output=results'] }, true), ['results/.last-run.json', patch]);
  assert.deepEqual(paths({ argv: ['--output=results', '--last-failed-file=a'] }, true), [patch]);
  assert.deepEqual(paths({ argv: ['--ui', '--list'] }, true).length, 2);
  assert.deepEqual(paths({ argv: ['--list'] }, true), []);
  for (const [name, options, env, expected] of [
    ['html', {}, {}, 'playwright-report'],
    ['html', { outputFolder: 'report' }, {}, 'e2e/report'],
    ['html', { outputFolder: 'report' }, { PLAYWRIGHT_HTML_OUTPUT_DIR: 'chosen' }, 'chosen'],
    ['coverage', {}, {}, 'coverage'],
    ['coverage', { outputDir: 'report' }, {}, 'e2e/report'],
    ['blob', {}, {}, 'blob-report'],
    ['blob', { outputDir: 'report' }, {}, 'e2e/report'],
    ['perfetto', {}, {}, 'test-results/perfetto.json'],
    ['json', { outputFile: 'a.json' }, {}, 'e2e/a.json'],
    ['json', { outputFile: 'a.json' }, { PLAYWRIGHT_JSON_OUTPUT_FILE: 'b.json' }, 'b.json'],
    ['json', {}, { PLAYWRIGHT_JSON_OUTPUT_NAME: 'b.json' }, 'e2e/b.json'],
    ['junit', {}, { PLAYWRIGHT_JUNIT_OUTPUT_NAME: '../b.xml' }, 'b.xml'],
    ['json', {}, { PLAYWRIGHT_JSON_OUTPUT_DIR: 'chosen', PLAYWRIGHT_JSON_OUTPUT_NAME: 'b.json' }, 'chosen/b.json'],
  ]) {
    assert.deepEqual(paths({ reporters: [[name, options]], env }).slice(1), [expected], `${name} ${JSON.stringify([options, env])}`);
  }
});

test('only a child of the process that made the check does not repeat it', () => {
  evidence('used');
  const child = by => refuseUsedOutputs({
    argv: [], env: { HT_PLAYWRIGHT_CHECKED_BY: String(by), TEST_WORKER_INDEX: '0' }, root, outputDir: 'used', reporters: [],
  });
  assert.equal(child(process.ppid), undefined);
  assert.throws(() => child(process.pid), /is not empty/);
  const env = {};
  check({ env });
  assert.equal(env.HT_PLAYWRIGHT_CHECKED_BY, String(process.pid));
});

test("the application's own folders are refused without a look at what is in them", t => {
  const folder = evidence('data');
  fs.writeFileSync(path.join(folder, 'last.json'), LAST_RUN);
  const seen = [];
  for (const name of ['readFileSync', 'readdirSync', 'existsSync']) {
    const original = fs[name];
    t.mock.method(fs, name, (target, ...rest) => {
      if (String(target).startsWith(folder)) seen.push(`${name} ${target}`);
      return original(target, ...rest);
    });
  }
  assert.throws(() => check(LAST_RUN_SETTINGS['--last-failed-file']('data/last.json')), /application's own data folder/);
  assert.throws(() => check({ argv: ['--output=data'] }), /application's own data folder/);
  assert.throws(() => check({ argv: ['--output=.'] }), /application's own data folder/);
  assert.deepEqual(seen, []);
});

test('Playwright starts in the repository root only', () => {
  const repository = path.join(__dirname, '..');
  requireRepositoryRoot();
  requireRepositoryRoot(repository);
  for (const folder of [path.join(repository, 'e2e'), path.dirname(repository), root]) {
    assert.throws(() => requireRepositoryRoot(folder), /Start Playwright in .* Nothing was changed/, folder);
  }
});

const LISTINGS = [
  [true, ['--list']], [true, ['a.spec.ts', '--output', 'x', '--list']], [true, ['--project', 'chromium', '--list']],
  [true, ['--debug', '--list']], [true, ['--list', '--', 'a.spec.ts']],
  [false, []], [false, ['-g', '--list']], [false, ['--grep', '--list']], [false, ['--', '--list']],
  [false, ['a.spec.ts', '--', '--list']], [false, ['--output', '--list']], [false, ['--grep=--list']],
  [false, ['--ui', '--list']], [false, ['--list', '--ui-port', '0']], [false, ['--ui-host=localhost', '--list']],
];
test('a listing is what Playwright takes for one, and the npm runner gets the same answer', () => {
  const script = path.join(__dirname, '..', 'scripts', 'playwright-run.cjs');
  for (const [listing, argv] of LISTINGS) {
    assert.equal(isListing(['node', 'cli.js', 'test', ...argv]), listing, argv.join(' '));
  }
  process.env.PWTEST_WATCH = '1';
  try {
    assert.equal(isListing(['--list']), false);
  } finally {
    delete process.env.PWTEST_WATCH;
  }
  for (const [listing, argv] of LISTINGS.slice(5, 9).concat([LISTINGS[0]])) {
    assert.equal(execFileSync(process.execPath, [script, ...argv], { encoding: 'utf8' }), `${listing}\n`, argv.join(' '));
  }
  const unreadable = spawnSync(process.execPath, [script, '--list', '--output'], { encoding: 'utf8' });
  assert.deepEqual([unreadable.status, unreadable.stdout], [1, '']);
  assert.match(unreadable.stderr, /argument missing/);
});

test("a link does not hide the application's own folders", () => {
  fs.mkdirSync(path.join(root, 'data'));
  fs.writeFileSync(path.join(root, 'data', 'last.json'), LAST_RUN);
  fs.symlinkSync(path.join(root, 'data'), path.join(root, 'link'), 'junction');
  const own = /application's own data folder/;
  assert.throws(() => check(LAST_RUN_SETTINGS['--last-failed-file']('link/last.json')), own);
  assert.throws(() => check({ argv: ['--output=link/new/results'] }), own);
  assert.throws(() => check({ env: { PLAYWRIGHT_JSON_OUTPUT_FILE: 'link/new.json' }, reporters: reporter('json') }), own);
});

test('two settings may not share a folder or put one inside the other', () => {
  for (const report of ['same', 'same/report', '.', ...(process.platform === 'win32' ? ['SAME'] : [])]) {
    assert.throws(
      () => check({ argv: ['--output', 'same'], env: { PLAYWRIGHT_HTML_OUTPUT_DIR: report } }),
      /--output and PLAYWRIGHT_HTML_OUTPUT_DIR share a folder/, report,
    );
  }
});

// The HTML and blob reporters clear their folders after the tests, when the run holds its evidence.
const OUTPUTS_AT = {
  '--output': name => ({ argv: ['--output', name] }),
  'the HTML report': name => ({ env: { PLAYWRIGHT_HTML_REPORT: name } }),
  'the blob report': name => ({ argv: ['--reporter=blob'], env: { PLAYWRIGHT_BLOB_OUTPUT_DIR: name } }),
  'a JSON file': name => ({ argv: ['--reporter=json'], env: { PLAYWRIGHT_JSON_OUTPUT_FILE: name } }),
  'the last-run file': name => ({ argv: ['--last-failed-file', name] }),
};
const inRun = (output, more) => ({
  ...output,
  env: {
    HT_ISOLATION_RUN: path.join(root, 'all', 'run'), DB_FILE: path.join(root, 'all', 'run', 'private', 'data', 'database.db'),
    HT_RUNTIME_DIR: path.join(root, 'all', 'run', 'private', 'runtime'), ...more, ...output.env,
  },
});
for (const [title, at] of Object.entries(OUTPUTS_AT)) {
  test(`${title} never touches what its own run keeps, whether or not that exists yet`, () => {
    const names = ['all', 'all/run', 'all/run/private', 'all/run/private/data/database.db', 'all/run/new', 'all/run/record.json'];
    for (const step of ['before', 'after']) {
      for (const name of names) {
        assert.throws(() => check(inRun(at(name))), /would touch this run's own database/, `${step} ${name}`);
      }
      for (const place of ['reports', 'playwright']) check(inRun(at(`all/run/${place}/new`)));
      fs.mkdirSync(path.join(root, 'all', 'run'), { recursive: true });
    }
    fs.symlinkSync(path.join(root, 'all'), path.join(root, 'link'), 'junction');
    assert.throws(() => check(inRun(at('link/run/private'))), /would touch this run's own database/);
    const runtime = { HT_RUNTIME_DIR: path.join(root, 'all', 'run', 'reports', 'runtime') };
    assert.throws(() => check(inRun(at('all/run/reports'), runtime)), /would touch this run's own database/);
  });
}

test('a database that the caller places in a report folder stops the run', () => {
  const env = { PW_DB_PATH: 'example/playwright/report/probe.db' };
  prepareRun({ env, argv: [], root });
  const outputs = folder => ({
    env, outputDir: `${folder}/playwright/test-results`, reporters: [['html', { outputFolder: `${folder}/playwright/report` }]],
  });
  assert.throws(() => check(outputs('example')), /the HTML report would touch this run's own database/);
  check(outputs('separate'));
});

const html = { PLAYWRIGHT_HTML_REPORT: 'html' };
const SHARED = {
  'JSON in the HTML report': [['json', 'html'], { ...html, PLAYWRIGHT_JSON_OUTPUT_FILE: 'html/a.json' }],
  'JSON in the HTML report, named after it': [['html', 'json'], { ...html, PLAYWRIGHT_JSON_OUTPUT_FILE: 'html/a.json' }],
  'JUnit in the HTML report': [['junit', 'html'], { ...html, PLAYWRIGHT_JUNIT_OUTPUT_FILE: 'html/deep/a.xml' }],
  'Perfetto in the HTML report': [['perfetto', 'html'], { ...html, PLAYWRIGHT_PERFETTO_OUTPUT_DIR: 'html' }],
  'a blob file in the HTML report': [['blob', 'html'], { ...html, PLAYWRIGHT_BLOB_OUTPUT_FILE: 'html/a.zip' }],
  'the last-run file in the HTML report': [['html'], { ...html, PLAYWRIGHT_LAST_RUN_OUTPUT_FILE: 'html/last.json' }],
  'JSON in the blob report': [['json', 'blob'], { PLAYWRIGHT_BLOB_OUTPUT_DIR: 'blob', PLAYWRIGHT_JSON_OUTPUT_FILE: 'blob/a.json' }],
  'JSON in the default blob report': [['json', 'blob'], { PLAYWRIGHT_JSON_OUTPUT_FILE: 'blob-report/a.json' }],
  'two reports in one file': [['json', 'junit'], { PLAYWRIGHT_JSON_OUTPUT_FILE: 'a', PLAYWRIGHT_JUNIT_OUTPUT_FILE: './a' }],
  'the last-run file is the JSON file': [['json'], { PLAYWRIGHT_JSON_OUTPUT_FILE: 'a', PLAYWRIGHT_LAST_RUN_OUTPUT_FILE: 'a' }],
  'the HTML report in a report file': [['json', 'html'], { PLAYWRIGHT_HTML_REPORT: 'a/html', PLAYWRIGHT_JSON_OUTPUT_FILE: 'a' }],
};
for (const [title, [names, env]] of Object.entries(SHARED)) {
  test(`${title}: refused, in a listing too`, () => {
    for (const argv of [[], ['--list']]) {
      assert.throws(() => check({ argv: [...argv, `--reporter=${names}`], env }), /share a folder or file/);
    }
  });
}

for (const own of ['.last-run.json', 'rebaselines.patch']) {
  test(`a report may lie in the output folder, but not at Playwright's own ${own}`, () => {
    for (const name of ['json', 'junit', 'perfetto', 'blob']) {
      const at = file => ({ argv: [`--reporter=${name}`], env: { [`PLAYWRIGHT_${name.toUpperCase()}_OUTPUT_FILE`]: file } });
      for (const file of [`new/results/${own}`, `new/results/${own}/below`]) {
        assert.throws(() => check(at(file)), /share a folder or file/, `${name} ${file}`);
      }
      check(at(`new/results/${name}`));
      check(at(`new/results/deep/${own}`));
    }
  });
}

test('the last-run file may be named only once', () => {
  const env = { PLAYWRIGHT_JSON_OUTPUT_FILE: 'new/results/.last-run.json' };
  const json = '--reporter=json';
  // Told to put the last run elsewhere, or only listing, Playwright leaves this name alone.
  check({ argv: [json, '--last-failed-file=elsewhere'], env });
  check({ argv: [json, '--list'], env });
  check({ argv: ['--last-failed-file=new/results/.last-run.json'] });
  assert.throws(() => check({ argv: [json, '--ui', '--list'], env }), /share a folder or file/);
});

test('reports that nothing clears later are accepted', () => {
  for (const [names, env] of [
    [['json', 'junit', 'html', 'blob'], { PLAYWRIGHT_JSON_OUTPUT_FILE: 'out/a.json', PLAYWRIGHT_JUNIT_OUTPUT_FILE: 'out/a.xml' }],
    // Playwright clears its output folder before the tests.
    [['json'], { PLAYWRIGHT_JSON_OUTPUT_FILE: 'new/results/a.json' }],
    [['blob'], { PLAYWRIGHT_BLOB_OUTPUT_NAME: 'mine.zip' }],
  ]) {
    check({ argv: [`--reporter=${names}`], env });
  }
});

test("the application's own folders are never an output, even when they do not exist yet", () => {
  for (const name of ['data', 'data/results', 'logs', '.']) {
    assert.throws(() => check({ argv: ['--output', name] }), /application's own (data|logs) folder/, name);
  }
});

test('a listing may name a used output folder, because it does not clear it, but not a used report folder', () => {
  evidence('old');
  check({ argv: ['--list', '--output=old'], reporters: reporter('list') });
  assert.throws(
    () => check({ argv: ['--list', '--reporter=html'], env: { PLAYWRIGHT_HTML_REPORT: 'old' } }), /is not empty/,
  );
});

test("CI keeps only its fixed results folder", () => {
  evidence('artifacts/playwright/test-results');
  evidence('elsewhere');
  const outputDir = 'artifacts/playwright/test-results';
  assert.throws(() => check({ outputDir }), /is not empty/);
  assert.throws(() => check({ env: { CI: 'true' }, outputDir: 'elsewhere' }), /is not empty/);
  check({ env: { CI: 'true' }, outputDir });
});

test('a second load of the same settings does not check again', () => {
  check({ argv: ['--output=used'] });
  evidence('used');
  check({ argv: ['--output=used'] });
  evidence('other');
  assert.throws(() => check({ argv: ['--output=other'] }), /is not empty/);
});

test('global setup reports a folder or a report that the check did not know', () => {
  const resolved = { projects: [{ outputDir: path.join(root, 'new', 'results') }], reporter: [['html', {}]] };
  assert.throws(() => assertExpectedOutputs(resolved), /did not check everything/);
  check();
  // The frame config checks its own folders after the main config's.
  check({ outputDir: 'frame/results' });
  assertExpectedOutputs(resolved);
  assert.throws(
    () => assertExpectedOutputs({ ...resolved, projects: [{ outputDir: path.join(root, 'project') }] }), /project/,
  );
  assert.throws(() => assertExpectedOutputs({ ...resolved, reporter: [['html'], ['blob']] }), /: blob/);
});

test('the installed Playwright reads no output setting that the check does not know', () => {
  const runner = path.join(__dirname, '..', 'node_modules', 'playwright', 'lib', 'runner', 'index.js');
  const source = fs.readFileSync(runner, 'utf8');
  const names = new Set(source.match(/(?:PLAYWRIGHT|PW)_[A-Z_]*(?:OUTPUT|REPORT)[A-Z_]*/g));
  assert.deepEqual([...names].sort(), [
    'PLAYWRIGHT_HTML_OUTPUT_DIR', 'PLAYWRIGHT_HTML_REPORT', 'PLAYWRIGHT_LAST_RUN_OUTPUT_FILE',
    // The last two choose no output.
    'PW_TEST_REPORTER', 'PW_TEST_DEBUG_REPORTERS', 'PW_TEST_HTML_REPORT_OPEN',
  ].sort());
});

test('one session gets one new run, and creates nothing itself', () => {
  const env = {};
  const run = prepareRun({ env, argv: [], root });
  assert.equal(path.dirname(run.folder), path.join(root, 'artifacts', 'e2e'));
  assert.equal(run.database, path.join(run.folder, 'private', 'data', 'database.db'));
  assert.equal(run.runtime, path.join(run.folder, 'private', 'runtime'));
  assert.equal(env.HT_ISOLATION_RUN, run.folder);
  assert.match(env.HT_ISOLATION_TOKEN, /^[0-9a-f]{32}$/);
  assert.deepEqual(
    [env.HT_DB_ISOLATION, env.PW_DB_PATH, env.DB_FILE, env.HT_RUNTIME_DIR],
    ['required', run.database, run.database, run.runtime],
  );
  // The ID goes into requests and reports, so it must not lead back to the token.
  assert.equal(env.HT_RUN_ID, publicId(env.HT_ISOLATION_TOKEN));
  assert.ok(!env.HT_ISOLATION_TOKEN.includes(env.HT_RUN_ID));
  // Workers and a second load of the config inherit it. The server waits for the main process, not for a worker.
  assert.equal(env.HT_SERVER_REQUESTER, String(process.pid));
  const worker = { ...env, HT_SERVER_REQUESTER: '1', TEST_WORKER_INDEX: '1' };
  assert.deepEqual(prepareRun({ env: worker, argv: [], root }), run);
  assert.deepEqual(worker, { ...env, HT_SERVER_REQUESTER: '1', TEST_WORKER_INDEX: '1' });
  assert.notEqual(prepareRun({ env: {}, argv: [], root }).folder, run.folder);
  assert.deepEqual(fs.readdirSync(root), []);
});

test("paths from the caller's shell cannot point the session outside its run", () => {
  const env = { DB_FILE: path.join(root, 'data', 'database.db'), HT_RUNTIME_DIR: root };
  const run = prepareRun({ env, argv: [], root });
  assert.equal(env.DB_FILE, run.database);
  assert.equal(env.HT_RUNTIME_DIR, run.runtime);
});

test('PW_DB_PATH chooses a new folder only', () => {
  const env = { PW_DB_PATH: 'chosen/browser.db' };
  const run = prepareRun({ env, argv: [], root });
  assert.equal(run.folder, path.join(root, 'chosen'));
  assert.equal(run.database, path.join(root, 'chosen', 'browser.db'));
  assert.equal(run.runtime, `${run.database}.runtime`);

  fs.mkdirSync(path.join(root, 'chosen'));
  assert.throws(
    () => prepareRun({ env: { PW_DB_PATH: 'chosen/browser.db' }, argv: [], root }), /needs a folder that does not exist yet/,
  );
  prepareRun({ env: { PW_DB_PATH: 'chosen/browser.db' }, argv: ['--list'], root });
});

test('half a run in the environment is refused, and a worker never starts a run', () => {
  assert.throws(() => prepareRun({ env: { HT_ISOLATION_RUN: root }, argv: [], root }), /must be set together/);
  assert.throws(() => prepareRun({ env: { HT_ISOLATION_TOKEN: 'x' }, argv: [], root }), /must be set together/);
  assert.throws(() => prepareRun({ env: { TEST_WORKER_INDEX: '0' }, argv: [], root }), /did not inherit/);
});

test('every reported output carries the setting that chose it', () => {
  const outputs = effectiveOutputs({ argv: ['--output', 'a'], env: {}, root, outputDir: 'b', reporters: reporter('html') });
  assert.deepEqual(outputs.folders, [
    { source: '--output', path: path.join(root, 'a') },
    { source: 'the HTML report', path: path.join(root, 'playwright-report') },
  ]);
});
