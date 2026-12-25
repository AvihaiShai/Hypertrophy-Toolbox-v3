'use strict';

// The isolation run of a browser test session, and the folders that Playwright
// will clear. playwright.config.ts calls both while it loads, in the main
// process, before Playwright deletes or starts anything.

const { createHash, randomBytes } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const RUN = 'HT_ISOLATION_RUN';
const TOKEN = 'HT_ISOLATION_TOKEN';
const CHECKED_BY = 'HT_PLAYWRIGHT_CHECKED_BY';

const isWorker = env => env.TEST_WORKER_INDEX !== undefined;

/** Mirror of public_id() in utils/db_isolation.py. The run ID is no secret; the token is. */
const publicId = token => createHash('sha256').update(`run id:${token}`).digest('hex').slice(0, 16);

/**
 * A "playwright test" command line, as Playwright itself reads it. Its own parser knows
 * that "-g --list" searches for "--list" and that only test files follow "--".
 */
function parseCommand(argv) {
  const { program } = require('playwright/lib/program');
  const { constructor: Command, options } = program.commands.find(command => command.name() === 'test');
  const parser = new Command().exitOverride().configureOutput({ writeErr: () => {} });
  options.forEach(option => parser.addOption(option));
  const { operands } = parser.parseOptions(argv);
  return { options: parser.opts(), operands };
}

const commandOptions = argv => parseCommand(argv).options;

/** The test files that a whole process command line names, after "node cli.js test". */
const commandOperands = argv => parseCommand(argv.slice(argv.indexOf('test') + 1)).operands;

// Every worker asks this, so load the parser only if the answer can be yes.
function isListing(argv) {
  // UI mode and watch mode run tests even with --list.
  if (!argv.includes('--list') || process.env.PWTEST_WATCH) return false;
  const { list, ui, uiHost, uiPort } = commandOptions(argv);
  return list === true && !ui && !uiHost && !uiPort;
}

/** Playwright resolves some outputs from the config and others from the current folder. */
function requireRepositoryRoot(cwd = process.cwd()) {
  const root = path.dirname(__dirname);
  if (path.relative(realPath(root), realPath(cwd))) {
    throw new Error(`Start Playwright in ${root}, not in ${cwd}. Nothing was changed.`);
  }
}

function isInside(folder, candidate) {
  const relative = path.relative(folder, candidate);
  return relative !== '' && relative.split(path.sep)[0] !== '..' && !path.isAbsolute(relative);
}

/** Whether two paths are the same, or one lies inside the other. */
const overlap = (one, other) => !path.relative(one, other) || isInside(one, other) || isInside(other, one);

/** Where a path really leads, although its last parts may not exist yet. */
function realPath(candidate) {
  try {
    return fs.realpathSync.native(candidate);
  } catch {
    const parent = path.dirname(candidate);
    return parent === candidate ? candidate : path.join(realPath(parent), path.basename(candidate));
  }
}

/**
 * Decide where this session's database and runtime live, and pass that on through
 * the environment. Nothing is created here: the run owner that `webServer.command`
 * starts creates the folder, unless a requester such as the npm runner already did.
 *
 * The token only ever travels in the inherited environment. Never put it in
 * `webServer.env`, `use` or `metadata`, because Playwright writes those to reports.
 */
function prepareRun({ env = process.env, argv = process.argv, root = process.cwd() } = {}) {
  if (!env[RUN] !== !env[TOKEN]) {
    throw new Error(`${RUN} and ${TOKEN} must be set together. Start a new terminal, or unset both.`);
  }
  let folder = env[RUN];
  if (!folder) {
    if (isWorker(env)) {
      throw new Error('This Playwright worker did not inherit the isolation run of its session.');
    }
    if (env.PW_DB_PATH) {
      folder = path.dirname(path.resolve(root, env.PW_DB_PATH));
      if (fs.existsSync(folder) && !isListing(argv)) {
        throw new Error(
          `PW_DB_PATH needs a folder that does not exist yet, because it may hold evidence: ${folder}. ` +
          'Every run already gets its own database, so PW_DB_PATH is only needed to choose the place.'
        );
      }
    } else {
      const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
      folder = path.join(root, 'artifacts', 'e2e', `run-${stamp}-${randomBytes(3).toString('hex')}`);
    }
    env[RUN] = folder;
    env[TOKEN] = randomBytes(16).toString('hex');
  }

  const chosen = env.PW_DB_PATH && path.resolve(root, env.PW_DB_PATH);
  const database = chosen || path.join(folder, 'private', 'data', 'database.db');
  const given = chosen && env.HT_RUNTIME_DIR && path.resolve(root, env.HT_RUNTIME_DIR);
  const runtime = given && isInside(folder, given)
    ? given
    : chosen ? `${database}.runtime` : path.join(folder, 'private', 'runtime');

  // The server, the workers and the fixture scripts they start all see the same paths.
  Object.assign(env, {
    HT_DB_ISOLATION: 'required', PW_DB_PATH: database, DB_FILE: database, HT_RUNTIME_DIR: runtime,
    HT_RUN_ID: publicId(env[TOKEN]),
  });
  // The server keeps its port until this process has ended.
  if (!isWorker(env)) env.HT_SERVER_REQUESTER = String(process.pid);
  return { folder, database, runtime };
}

function selectedReporters(env, given, configured) {
  const names = value => (value ? value.split(',').map(name => [name.trim(), {}]) : undefined);
  return [
    ...(names(given.reporter) ?? configured),
    ...(names(given.addReporter) ?? []),
    ...(env.PW_TEST_REPORTER ? [[env.PW_TEST_REPORTER, {}]] : []),
  ];
}

/**
 * The folders Playwright will clear and the files it will overwrite, after the
 * command line and the environment have replaced what the config says.
 *
 * This mirrors Playwright's own rules. tests/test_playwright_output_contracts.py
 * pins the version it was checked against.
 */
function effectiveOutputs({
  env = process.env, argv = process.argv, root = process.cwd(), configDir = root, outputDir, reporters,
}) {
  // The command line, the environment and the default folders start at the root, the config's own values at its folder.
  const at = value => path.resolve(root, value);
  const fromConfig = value => value && path.resolve(configDir, value);
  const given = commandOptions(argv);
  const folders = [{ source: given.output ? '--output' : 'outputDir', path: at(given.output || fromConfig(outputDir)) }];
  const files = [];

  const selected = selectedReporters(env, given, reporters);
  for (const [name, options = {}] of selected) {
    if (name === 'html') {
      const source = ['PLAYWRIGHT_HTML_OUTPUT_DIR', 'PLAYWRIGHT_HTML_REPORT'].find(key => env[key]);
      folders.push({
        source: source ?? 'the HTML report',
        path: at((source && env[source]) || fromConfig(options.outputFolder) || 'playwright-report'),
      });
      continue;
    }
    if (!['blob', 'json', 'junit', 'perfetto', 'coverage'].includes(name)) continue;
    if (name === 'coverage') {
      folders.push({ source: 'the coverage report', path: at(fromConfig(options.outputDir) || 'coverage') });
      continue;
    }
    const key = suffix => `PLAYWRIGHT_${name.toUpperCase()}_OUTPUT_${suffix}`;
    const file = env[key('FILE')] || fromConfig(options.outputFile);
    const folder = env[key('DIR')] || fromConfig(options.outputDir);
    const base = at(folder || { blob: 'blob-report', perfetto: 'test-results' }[name] || configDir);
    if (name === 'blob' && !file) {
      folders.push({ source: env[key('DIR')] ? key('DIR') : 'the blob report', path: base });
    }
    const fallback = name === 'perfetto' ? 'perfetto.json' : undefined;
    const fileName = env[key('NAME')] ?? options.fileName ?? fallback;
    if (file) files.push({ source: env[key('FILE')] ? key('FILE') : `the ${name} report`, path: at(file) });
    // The name may be an absolute path, or lead out of the folder. A blob report is safe inside its own.
    else if (fileName && !(name === 'blob' && isInside(base, path.resolve(base, fileName)))) {
      files.push({ source: env[key('NAME')] ? key('NAME') : `the ${name} report`, path: path.resolve(base, fileName) });
    }
  }

  const lastRun = given.lastFailedFile ?? env.PLAYWRIGHT_LAST_RUN_OUTPUT_FILE;
  // --last-failed reads the previous result, and Playwright then replaces it with the new one.
  if (lastRun) files.push({ source: 'the last-run file', path: at(lastRun), previous: given.lastFailed === true });
  // Playwright writes these into its output folder by itself, after the reports. A listing writes neither.
  if (!isListing(argv)) {
    const own = lastRun ? ['rebaselines.patch'] : ['.last-run.json', 'rebaselines.patch'];
    own.forEach(name => files.push({ source: `Playwright's own ${name}`, path: path.join(folders[0].path, name), own: true }));
  }
  return { folders, files, reporters: selected.map(([name]) => name) };
}

/** Why Playwright must not use this folder, or undefined. */
function problemWith(folder) {
  const found = fs.lstatSync(folder, { throwIfNoEntry: false });
  if (!found) return undefined;
  if (found.isSymbolicLink()) return 'is a link';
  if (!found.isDirectory()) return 'is not a folder';
  return fs.readdirSync(folder).length ? 'is not empty' : undefined;
}

const RESULTS = ['passed', 'failed', 'timedout', 'interrupted'];
const TEST_ID = /^[0-9a-f]{20}-[0-9a-f]{20}$/;

/** Whether this file holds exactly what Playwright's LastRunReporter writes, and nothing else. */
function isLastRun(file) {
  try {
    const text = fs.readFileSync(file, 'utf8');
    const { status, failedTests } = JSON.parse(text);
    return RESULTS.includes(status) && failedTests.every(id => TEST_ID.test(id)) &&
      text === JSON.stringify({ status, failedTests }, undefined, 2);
  } catch {
    return false;
  }
}

// The places in a run folder that hold nothing but outputs: the default one, and that of the frame checks.
const OUTPUT_PLACES = ['reports', 'playwright'];

/** Whether an output would touch what this session's run keeps: its database, runtime, refusals and records. */
function touchesRun(target, env, root) {
  if (!env[RUN]) return false;
  const [run, ...kept] = [env[RUN], env.DB_FILE, env.HT_RUNTIME_DIR].filter(Boolean)
    .map(value => realPath(path.resolve(root, value)));
  const isPlace = OUTPUT_PLACES.map(name => path.join(run, name))
    .some(place => !path.relative(place, target) || isInside(place, target));
  return (overlap(run, target) && !isPlace) || kept.some(value => overlap(value, target));
}

const CHECKED = Symbol.for('hypertrophy-toolbox.playwright-outputs');

/**
 * Stop before Playwright deletes an earlier result. It clears its output and
 * report folders without asking, before any setup code can run.
 */
function refuseUsedOutputs(options) {
  const { env = process.env, argv = process.argv, root = process.cwd() } = options;
  // Workers, and the process that loads test files for UI mode, are children of the process that checked.
  // A Playwright that a test starts is a child of a worker, so it makes its own check.
  if (env[CHECKED_BY] === String(process.ppid)) return undefined;
  const outputs = effectiveOutputs(options);
  // UI mode loads the config again after its own first test run.
  const key = JSON.stringify(outputs);
  const checked = globalThis[CHECKED] ??= new Set();
  if (checked.has(key)) return outputs;

  // CI uploads this fixed path, and its runners start empty.
  const fixed = env.CI ? path.join(root, 'artifacts', 'playwright') : undefined;
  const allowed = item => fixed && (item.path === fixed || isInside(fixed, item.path));
  const problems = [];
  // A listing leaves the output folder alone, but it still writes reports.
  const folders = isListing(argv) ? outputs.folders.slice(1) : outputs.folders;
  // First, so that nothing below reads or lists what is in these folders.
  const isPersonal = item => {
    const target = realPath(item.path);
    const names = ['data', 'logs'].filter(name => overlap(realPath(path.join(root, name)), target));
    names.forEach(name => problems.push(`${item.source} would use the application's own ${name} folder: ${item.path}`));
    return names.length > 0;
  };
  for (const item of folders) {
    const reason = isPersonal(item) || allowed(item) ? undefined : problemWith(item.path);
    if (reason) problems.push(`${item.source} ${reason}: ${item.path}`);
  }
  // The check of the output folder already covers Playwright's own files in it.
  for (const item of outputs.files.filter(file => !file.own)) {
    if (isPersonal(item) || allowed(item) || !fs.existsSync(item.path)) continue;
    if (!item.previous) problems.push(`${item.source} already exists: ${item.path}`);
    else if (!isLastRun(item.path)) problems.push(`${item.source} is not the result of an earlier run: ${item.path}`);
  }
  // Reporters clear their folders when the tests have finished. By then the run holds its
  // evidence, and another reporter may already have written its file.
  const [clearing, reports] = [folders, outputs.files].map(items => items.map(item => ({ ...item, target: realPath(item.path) })));
  const written = [...clearing, ...reports];
  for (const item of written) {
    if (touchesRun(item.target, env, root)) {
      problems.push(
        `${item.source} would touch this run's own database, runtime or records: ${item.path}. ` +
        `In the run folder, use only ${OUTPUT_PLACES.join(' or ')}: ${env[RUN]}`
      );
    }
  }
  written.forEach((item, index) => written.slice(index + 1).forEach(other => {
    // Playwright clears its output folder before the tests, so a report written after them may lie in it.
    const isReportInOutput =
      folders[index] === outputs.folders[0] && reports.includes(other) && isInside(item.target, other.target);
    if (!isReportInOutput && overlap(item.target, other.target)) {
      problems.push(`${item.source} and ${other.source} share a folder or file: ${item.path} and ${other.path}`);
    }
  }));
  if (problems.length) {
    throw new Error(
      `Playwright would delete or overwrite results. Nothing was changed.\n  ${problems.join('\n  ')}\n` +
      'Name a new or empty folder, or leave these settings unset.'
    );
  }
  checked.add(key);
  env[CHECKED_BY] = String(process.pid);
  return outputs;
}

const CLEARING_REPORTERS = ['html', 'blob', 'json', 'junit', 'perfetto', 'coverage'];

/**
 * Compare the checked folders with what Playwright really resolved. It is too late
 * to protect this session's folders, but it shows that the rules above are incomplete.
 */
function assertExpectedOutputs(config) {
  const outputs = [...globalThis[CHECKED] ?? []].map(key => JSON.parse(key));
  const checked = new Set(outputs.flatMap(({ folders }) => folders.map(item => item.path)));
  const reporters = outputs.at(-1)?.reporters ?? [];
  const missed = [
    ...config.projects.map(project => path.resolve(project.outputDir)).filter(folder => !checked.has(folder)),
    ...config.reporter.map(([name]) => name)
      .filter(name => CLEARING_REPORTERS.includes(name) && !reporters.includes(name)),
  ];
  if (missed.length) {
    throw new Error(
      `scripts/playwright-run.cjs did not check everything that Playwright writes: ${missed.join(', ')}. ` +
      'Update effectiveOutputs() before running again.'
    );
  }
}

module.exports = {
  assertExpectedOutputs, commandOperands, effectiveOutputs, isInside, isListing, isWorker, prepareRun, problemWith,
  publicId, refuseUsedOutputs, requireRepositoryRoot,
};

// run_isolated.py asks whether these arguments only list tests.
if (require.main === module) {
  try {
    console.log(isListing(process.argv.slice(2)));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
