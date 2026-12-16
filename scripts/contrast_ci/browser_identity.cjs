'use strict';
// Records the expected Playwright-managed browser for the contrast check on CI (#921,
// criterion 42). The launch runs only when this file is the main module, so requiring
// it in a test never starts a browser. Playwright's executable-path API is not used: it
// names the full browser, while the probe's headless launch starts the separate
// headless shell.
const { spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..', '..');
const OUTPUT = path.join(ROOT, 'artifacts', 'contrast-ci', 'run', 'expected-browser.json');
const SCHEMA = 'contrast-ci-expected-browser/1';
const REGISTRY_NAME = 'chromium-headless-shell';
const LAUNCHING_MARKER = 'pw:browser <launching>';
const ARGUMENTS_START = ' --';
const CHILD_FLAG = '--launch-child';
const CHILD_TIMEOUT_MS = 180000;
const OUTPUT_NAMES = ['path', 'sha256', 'size', 'version', 'revision'];

// Lines that record a launch. Only lines carrying `pw:browser <launching>` count:
// a failed launch repeats the `<launching>` text in the error's call log, and that
// repeat is not a second launch.
function launchLines(text) {
    return String(text).split(/\r?\n/).filter(line => line.includes(LAUNCHING_MARKER));
}

// The executable path in one launch line: everything after `<launching> ` up to the
// first ` --`. The line may carry a timestamp prefix and the path may hold spaces.
function parseLaunchLine(line) {
    const text = String(line).replace(/\r$/, '');
    const marker = text.indexOf(LAUNCHING_MARKER);
    if (marker < 0) throw new Error(`Not a pw:browser launch line: ${JSON.stringify(text)}`);
    const rest = text.slice(marker + LAUNCHING_MARKER.length);
    if (!rest.startsWith(' ')) throw new Error(`Launch line has no path: ${JSON.stringify(text)}`);
    const end = rest.indexOf(ARGUMENTS_START, 1);
    if (end < 0) throw new Error(`Launch line has no arguments after the path: ${JSON.stringify(text)}`);
    const executable = rest.slice(1, end);
    if (executable.trim() === '' || executable !== executable.trim()) {
        throw new Error(`Launch line has an empty or padded path: ${JSON.stringify(text)}`);
    }
    return executable;
}

function launchPaths(text) {
    return launchLines(text).map(parseLaunchLine);
}

function launchedPath(text) {
    const paths = launchPaths(text);
    if (paths.length !== 1) throw new Error(`Expected exactly one pw:browser <launching> line, found ${paths.length}`);
    return paths[0];
}

// The `chromium-headless-shell` entry of a parsed browsers.json. Never the full
// `chromium` entry, which shares its revision and version.
function headlessShellEntry(registry) {
    const browsers = registry && Array.isArray(registry.browsers) ? registry.browsers : null;
    if (!browsers) throw new Error('browsers.json has no browsers list');
    const entries = browsers.filter(entry => entry && entry.name === REGISTRY_NAME);
    if (entries.length !== 1) throw new Error(`browsers.json has ${entries.length} ${REGISTRY_NAME} entries`);
    const entry = entries[0];
    if (entry.revisionOverrides !== undefined) {
        throw new Error(`browsers.json ${REGISTRY_NAME} has revision overrides; the expected revision is not established`);
    }
    for (const field of ['revision', 'browserVersion']) {
        if (typeof entry[field] !== 'string' || entry[field] === '') {
            throw new Error(`browsers.json ${REGISTRY_NAME} has no ${field}`);
        }
    }
    return { name: entry.name, revision: entry.revision, version: entry.browserVersion };
}

// The installed playwright-core's browsers.json, resolved from the repository root.
function registryFile() {
    const manifest = require.resolve('playwright-core/package.json', { paths: [ROOT] });
    return path.join(path.dirname(manifest), 'browsers.json');
}

function readRegistry(file) {
    return headlessShellEntry(JSON.parse(fs.readFileSync(file, 'utf8')));
}

// True when one folder of the path is exactly `chromium_headless_shell-<revision>`.
function checkRevisionInPath(executable, revision) {
    const folder = `chromium_headless_shell-${revision}`;
    return String(executable).split(/[\\/]+/).slice(0, -1).includes(folder);
}

function hashFile(file) {
    const hash = createHash('sha256');
    const buffer = Buffer.alloc(1 << 20);
    const handle = fs.openSync(file, 'r');
    let size = 0;
    try {
        for (;;) {
            const read = fs.readSync(handle, buffer, 0, buffer.length, null);
            if (read === 0) break;
            hash.update(buffer.subarray(0, read));
            size += read;
        }
    } finally {
        fs.closeSync(handle);
    }
    return { sha256: hash.digest('hex'), size };
}

// `name=value` lines for GITHUB_OUTPUT. A value with a line break is refused.
function formatOutputs(record) {
    return OUTPUT_NAMES.map(name => {
        const value = record[name];
        if (value === null || value === undefined || value === '') throw new Error(`No value for output ${name}`);
        const text = String(value);
        if (/[\r\n]/.test(text)) throw new Error(`Output ${name} holds a line break`);
        return `${name}=${text}\n`;
    }).join('');
}

function writeRecord(file, record) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, `${JSON.stringify(record, null, 2)}\n`);
}

// Child mode: launch, report the version on stdout, close.
async function launchChild() {
    const { chromium } = require('@playwright/test');
    const browser = await chromium.launch();
    try {
        process.stdout.write(`${JSON.stringify({ version: browser.version() })}\n`);
    } finally {
        await browser.close();
    }
}

function runChild() {
    const env = { ...process.env, DEBUG: 'pw:browser', DEBUG_COLORS: 'no' };
    return spawnSync(process.execPath, [__filename, CHILD_FLAG], {
        cwd: ROOT, env, encoding: 'utf8', timeout: CHILD_TIMEOUT_MS, windowsHide: true,
    });
}

function childVersion(stdout) {
    const lines = String(stdout).split(/\r?\n/).filter(line => line.trim() !== '');
    if (lines.length === 0) throw new Error('The launch child reported no browser version');
    const reported = JSON.parse(lines[lines.length - 1]).version;
    if (typeof reported !== 'string' || reported === '') throw new Error('The launch child reported an empty browser version');
    return reported;
}

function tail(text, limit = 4000) {
    const value = String(text || '');
    return value.length > limit ? value.slice(-limit) : value;
}

// A fresh record with every field unset; main() fills it in.
function emptyRecord() {
    return {
        schema: SCHEMA, ok: false, error: null,
        registry: null, launch_line: null,
        path: null, sha256: null, size: null, version: null, revision: null,
        checks: { single_launch_line: null, path_carries_revision: null, version_matches_registry: null },
        child: null, outputs_written: false,
    };
}

function main() {
    const record = emptyRecord();
    try {
        const file = registryFile();
        const expected = readRegistry(file);
        record.registry = { file, ...expected };
        record.revision = expected.revision;

        const child = runChild();
        record.child = { status: child.status, signal: child.signal, error: child.error ? String(child.error) : null };
        const lines = launchLines(child.stderr);
        record.checks.single_launch_line = lines.length === 1;
        if (lines.length >= 1) record.launch_line = lines[0];
        if (child.error || child.status !== 0) {
            record.child.stderr_tail = tail(child.stderr);
            throw new Error(`The launch child failed (status ${child.status}, signal ${child.signal}${child.error ? `, ${child.error.message}` : ''})`);
        }
        const executable = launchedPath(child.stderr);
        record.path = executable;
        record.version = childVersion(child.stdout);

        if (!path.isAbsolute(executable)) throw new Error(`Launched path is not absolute: ${executable}`);
        if (!fs.statSync(executable).isFile()) throw new Error(`Launched path is not a file: ${executable}`);
        Object.assign(record, hashFile(executable));

        record.checks.path_carries_revision = checkRevisionInPath(executable, expected.revision);
        record.checks.version_matches_registry = record.version === expected.version;
        if (!record.checks.path_carries_revision) {
            throw new Error(`Launched path has no chromium_headless_shell-${expected.revision} folder: ${executable}`);
        }
        if (!record.checks.version_matches_registry) {
            throw new Error(`Launched version ${record.version} differs from the registry's ${expected.version}`);
        }

        const outputs = formatOutputs(record);
        record.ok = true;
        if (process.env.GITHUB_OUTPUT) {
            fs.appendFileSync(process.env.GITHUB_OUTPUT, outputs);
            record.outputs_written = true;
        }
    } catch (error) {
        record.ok = false;
        record.error = error && error.message ? error.message : String(error);
    }
    writeRecord(OUTPUT, record);
    if (!record.ok) {
        console.error(`Expected browser not established: ${record.error}`);
        return 1;
    }
    console.log(`Expected browser: ${record.path} (${record.version}, r${record.revision}, sha256 ${record.sha256})`);
    return 0;
}

// Only what the tests use. OUTPUT_NAMES and formatOutputs name the step outputs that
// the workflow's job outputs and the verifier read; keep both names stable. The step-8
// binding test pins emptyRecord (the record main() writes) and hashFile (its sha256 and
// size fields); keep those names stable too.
module.exports = {
    OUTPUT_NAMES,
    launchPaths,
    headlessShellEntry,
    checkRevisionInPath,
    formatOutputs,
    emptyRecord,
    hashFile,
};

if (require.main === module) {
    if (process.argv.includes(CHILD_FLAG)) {
        launchChild().catch(error => {
            console.error(error);
            process.exitCode = 1;
        });
    } else {
        process.exitCode = main();
    }
}
