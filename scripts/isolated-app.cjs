'use strict';

// The only way for a Node script to start the application. The app runs inside an
// isolation run of its own, with its own database, runtime folder and free port.
// scripts/run_isolated.py owns that run and ends the app when this process ends.

const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { isInside, problemWith } = require('./playwright-run.cjs');
const { RUN_HEADER } = require('./run-identity.cjs');

const REPO_ROOT = path.resolve(__dirname, '..');

const BUILT_INSIDE = 'the starting database is now always built inside the isolation run by i_seed_probe_db.py';
const RETIRED = {
  '--work-db': 'the app now gets its own database inside an isolation run',
  '--frozen-db': BUILT_INSIDE,
  '--seed': BUILT_INSIDE,
  '--python': "the app now always runs on this checkout's .venv",
};

/** Stop before anything starts when an option of the older scripts is given. */
function refuseRetiredOptions(argv) {
  for (const [option, instead] of Object.entries(RETIRED)) {
    if (argv.some(value => value === option || value.startsWith(`${option}=`))) {
      throw new Error(`${option} is no longer accepted: ${instead}. Leave it out.`);
    }
  }
}

/** Mirror of user_data_root() in utils/runtime_paths.py; a contract test compares them. */
function userDataRoot(env = process.env) {
  if (process.platform === 'win32') {
    const base = env.LOCALAPPDATA || env.APPDATA || path.join(os.homedir(), 'AppData', 'Local');
    return path.join(base, 'HypertrophyToolbox');
  }
  if (process.platform === 'darwin') {
    return path.join(os.homedir(), 'Library', 'Application Support', 'HypertrophyToolbox');
  }
  return path.join(env.XDG_DATA_HOME || path.join(os.homedir(), '.local', 'share'), 'hypertrophy-toolbox');
}

/** The path with every link on the way to it followed, also when its end does not exist yet. */
function realPath(target) {
  if (fs.existsSync(target)) return fs.realpathSync(target);
  const parent = path.dirname(target);
  return parent === target ? target : path.join(realPath(parent), path.basename(target));
}

/** Create a new output folder, or accept an empty one. Nothing is ever deleted. */
function freshOutput(folder) {
  const target = path.resolve(folder);
  let problem;
  for (const owner of [REPO_ROOT, userDataRoot()]) {
    for (const personal of [path.join(owner, 'data'), path.join(owner, 'logs')]) {
      for (const name of [target, realPath(target)]) {
        if (path.relative(personal, name) === '' || isInside(personal, name) || isInside(name, personal)) {
          problem = `would use the application's own data: ${personal}`;
        }
      }
    }
  }
  problem ??= problemWith(target);
  if (problem) throw new Error(`The output folder ${problem}: ${target}\nName a new folder. Nothing was changed.`);
  fs.mkdirSync(target, { recursive: true });
  return target;
}

function python() {
  const venv = process.platform === 'win32'
    ? path.join(REPO_ROOT, '.venv', 'Scripts', 'python.exe')
    : path.join(REPO_ROOT, '.venv', 'bin', 'python');
  return fs.existsSync(venv) ? venv : 'python';
}

/**
 * Serve a checkout and return once its own app answers. *seed* is 'probe' or 'empty'.
 *
 * Send *headers* with every request, also from the browser (extraHTTPHeaders). The app
 * refuses a write without them, so that no other server can take one by mistake.
 *
 * Call stop({ passed: true }) only after the script's own controls passed: that
 * deletes the run's private data. Call it before writing the results: it throws
 * when the app was refused a database, and such a run must not leave a result.
 * A script that ends in any other way, even by being killed, stops the app and
 * keeps everything.
 */
function startIsolatedApp({ root = REPO_ROOT, seed, onStderr = () => {} }) {
  const owner = spawn(
    python(),
    [
      path.join(__dirname, 'run_isolated.py'), 'app', '--root', path.resolve(root), '--seed', seed,
      '--requester', String(process.pid),
    ],
    { cwd: REPO_ROOT, stdio: ['pipe', 'pipe', 'pipe'] },
  );
  let output = '';
  let messages = '';
  let exitCode = null;
  owner.stdin.on('error', () => {});
  owner.stderr.setEncoding('utf8').on('data', chunk => {
    messages = (messages + chunk).slice(-4000);
    onStderr(chunk);
  });

  return new Promise((resolve, reject) => {
    const closed = new Promise(done => owner.once('close', code => {
      exitCode = code ?? 'signal';
      done();
      reject(new Error(`The isolated app for ${root} did not start:\n${messages}`));
    }));
    owner.once('error', reject);
    owner.stdout.setEncoding('utf8').on('data', chunk => {
      output += chunk;
      if (!output.includes('\n')) return;
      const app = JSON.parse(output);
      console.error(`Isolation run: ${app.run}`);
      resolve({
        ...app,
        headers: { [RUN_HEADER]: app.runId },
        hasExited: () => exitCode !== null,
        async stop({ passed }) {
          owner.stdin.end(passed ? 'passed\n' : '');
          await closed;
          console.error(messages.trimEnd().split('\n').at(-1));
          if (exitCode !== 0) {
            throw new Error(`The isolated app stopped with code ${exitCode}, so this run cannot pass:\n${messages}`);
          }
        },
      });
    });
  });
}

module.exports = { freshOutput, refuseRetiredOptions, startIsolatedApp, userDataRoot };
