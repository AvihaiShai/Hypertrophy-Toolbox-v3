// Which server a browser test session may use (#1031). The servers here are stand-ins in
// this process. The last part runs real Playwright sessions against them. Only the tests of a page start a browser.
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const { tmpdir } = require('node:os');
const path = require('node:path');
const { after, afterEach, beforeEach, test } = require('node:test');
const { inflateRawSync } = require('node:zlib');
const { publicId } = require('../scripts/playwright-run.cjs');
const identity = require('../scripts/run-identity.cjs');

const ROOT = path.dirname(__dirname);
const TOKEN = 'token-of-a-stand-in-run';
const RUN_ID = publicId(TOKEN);
const GENERATION = 'a'.repeat(32);
const SERVER_LOST = "keep the run's own server";
const BLOCKED = 'send a write to a reused server';
const WRITES = ['POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'PROPFIND'];

const temp = fs.realpathSync.native(fs.mkdtempSync(path.join(tmpdir(), 'run identity ')));
after(() => fs.rmSync(temp, { recursive: true, maxRetries: 5 }));

let folder;
let env;
let cleanups;
beforeEach(() => {
  folder = fs.mkdtempSync(path.join(temp, 'run-'));
  fs.mkdirSync(path.join(folder, 'runtime'));
  fs.writeFileSync(path.join(folder, 'database.db'), '');
  env = {
    HT_ISOLATION_RUN: folder, HT_RUN_ID: RUN_ID, DB_FILE: path.join(folder, 'database.db'),
    HT_RUNTIME_DIR: path.join(folder, 'runtime'),
  };
  const { dev, ino } = fs.lstatSync(folder, { bigint: true });
  fs.writeFileSync(path.join(folder, 'record.json'), JSON.stringify({ id: RUN_ID, identity: [String(dev), String(ino)] }));
  cleanups = [];
});
afterEach(async () => {
  for (const cleanup of cleanups.reverse()) await cleanup();
});

/** A server that names the run like the real one. A test changes `reply` to turn it into another one. */
async function standIn(record = {}, wanted = 0, host = '127.0.0.1') {
  const requests = [];
  const own = { requests, headers: { 'X-HT-Run': RUN_ID, 'X-HT-Process': '4711' }, status: 200, onRequest: () => {} };
  const server = http.createServer((request, response) => {
    let body = '';
    request.on('data', chunk => { body += chunk; });
    request.on('end', () => {
      requests.push({ method: request.method, url: request.url, headers: request.headers, body });
      own.onRequest(request, response);
      response.writeHead(own.status, own.headers);
      response.end('from the server');
    });
  });
  await new Promise((resolve, reject) => server.once('error', reject).listen(wanted, host, resolve));
  const { port } = server.address();
  own.origin = `http://${host}:${port}`;
  own.close = () => new Promise(resolve => {
    server.close(resolve);
    server.closeAllConnections();
  });
  own.writes = () => requests.filter(({ method }) => !['GET', 'HEAD'].includes(method));
  cleanups.push(() => server.listening && own.close());
  fs.writeFileSync(path.join(folder, 'server.json'), JSON.stringify({
    pid: 4711, port, database: env.DB_FILE, runtime: env.HT_RUNTIME_DIR, ...record,
  }));
  return own;
}

const failures = (where = folder) => identity.recordedFailures(where);

// The address

test('an address names this computer by number and a port, and nothing else', () => {
  for (const address of ['http://127.0.0.1:5070', 'http://127.0.0.1:5070/']) {
    assert.deepEqual(identity.requireLocalOrigin(address), { origin: 'http://127.0.0.1:5070', port: 5070 });
  }
  for (const address of [
    '', 'http://localhost:5070', 'http://[::1]:5070', 'http://0.0.0.0:5070', 'http://127.1:5070', 'http://127.0.0.1',
    'https://127.0.0.1:5070', 'http://127.0.0.1:5070/erase-data', 'http://127.0.0.1:5070?a', 'http://127.0.0.1:5070#a',
    'http://user:word@127.0.0.1:5070', 'http://127.0.0.1:5070@example.com', 'http://127.0.0.1.example.com:5070',
    'http://127.0.0.1:0', ' http://127.0.0.1:5070', 'http://127.0.0.1:5070\n',
  ]) {
    assert.throws(() => identity.requireLocalOrigin(address), /must be exactly/, address);
  }
});

// The server of this run

test('the server of this run is accepted, and it is told which run asks', async () => {
  const server = await standIn();
  await identity.requireOwnServer(server.origin, env);
  assert.deepEqual(server.requests.map(({ method, url }) => [method, url]), [['GET', '/']]);
  assert.equal(server.requests[0].headers['x-ht-run'], RUN_ID);
  assert.deepEqual(failures(), []);
});

const FOREIGN = {
  "a server without a run, such as the owner's app": [{ headers: {} }, {}, /does not name this run/],
  'the server of another run': [{ headers: { 'X-HT-Run': 'f'.repeat(16), 'X-HT-Process': '4711' } }, {}, /does not name this run/],
  'a server that ended its run': [{ status: 409 }, {}, /status 409/],
  'a redirect to another address': [{ status: 302, headers: { 'X-HT-Run': RUN_ID, Location: 'http://127.0.0.1:1/' } }, {}, /status 302/],
  'a second process of this run': [{ headers: { 'X-HT-Run': RUN_ID, 'X-HT-Process': '4712' } }, {}, /another process/],
  'a server recorded on another port': [{}, { port: 1 }, /uses port 1/],
  'a server with another database': [{}, { database: __filename }, /another database/],
  'a server with another runtime': [{}, { runtime: __dirname }, /another runtime/],
};
for (const [name, [changes, record, reason]] of Object.entries(FOREIGN)) {
  test(`${name} is refused, and nothing is sent afterwards`, async () => {
    const server = Object.assign(await standIn(record), changes);
    await assert.rejects(identity.requireOwnServer(server.origin, env), reason);
    assert.deepEqual(failures().map(({ operation, path: where }) => [operation, where]), [[SERVER_LOST, server.origin]]);
    // It stays refused, even if the right server came back.
    Object.assign(server, { status: 200, headers: { 'X-HT-Run': RUN_ID, 'X-HT-Process': '4711' } });
    await assert.rejects(identity.requireOwnServer(server.origin, env), /lost its server, so nothing more is sent/);
    assert.equal(server.requests.length, 1);
  });
}

test('a server without a record in the run folder is refused', async () => {
  const server = await standIn();
  fs.writeFileSync(path.join(folder, 'server.json'), 'damaged');
  await assert.rejects(identity.requireOwnServer(server.origin, env), /no usable record/);
});

test('a server that does not answer is reported, but may answer the next test', async () => {
  const server = await standIn();
  await server.close();
  await assert.rejects(identity.requireOwnServer(server.origin, env), /does not answer/);
  assert.deepEqual(failures(), []);
});

test('a process that did not inherit its session sends nothing', async () => {
  const server = await standIn();
  await assert.rejects(identity.requireOwnServer(server.origin, { ...env, HT_RUN_ID: undefined }), /did not inherit the ID/);
  await assert.rejects(identity.requireOwnServer(server.origin, { HT_RUN_ID: RUN_ID }), /did not inherit the folder/);
  assert.deepEqual(server.requests, []);
});

test('a damaged record of a refusal still counts', () => {
  fs.writeFileSync(path.join(folder, 'refusals-1-2.jsonl'), '{"operation": "op');
  assert.deepEqual(failures().map(({ operation }) => operation), ['unknown']);
});

// Specs that may use a running server

test('only listed specs may be selected in reuse mode', () => {
  const root = path.join(folder, 'checkout');
  fs.mkdirSync(path.join(root, 'e2e'), { recursive: true });
  for (const name of ['reads.spec.ts', 'reads-more.spec.ts', 'writes.spec.ts', 'helper.ts']) {
    fs.writeFileSync(path.join(root, 'e2e', name), '');
  }
  const select = (...argv) => identity.requireReadOnlySpecs(
    ['node', 'cli.js', 'test', ...argv], { root, allowed: ['reads.spec.ts', 'reads-more.spec.ts'] },
  );
  for (const argv of [
    ['reads'], ['e2e/reads.spec.ts'], ['reads.spec.ts:12'], ['reads.spec.ts:12:3', '--headed'], ['reads.spec', 'more'],
    ['--grep', 'writes', 'reads.spec.ts'], ['--', 'reads.spec.ts'],
  ]) select(...argv);
  for (const argv of [
    [], ['writes'], ['reads.spec.ts', 'writes.spec.ts:3'], ['e2e'], ['spec'], ['.*'], ['--grep', 'reads.spec.ts'],
    ['--project', 'reads.spec.ts'], ['--', 'writes.spec.ts'],
  ]) assert.throws(() => select(...argv), /Not allowed: writes\.spec\.ts\./, argv.join(' '));
});

test('every listed spec exists', () => {
  for (const name of identity.READ_ONLY_SPECS) assert.ok(fs.existsSync(path.join(ROOT, 'e2e', name)), name);
});

test('reuse is never on in CI or for a listing, and a worker keeps the mode of its session', () => {
  assert.equal(identity.isReusing({ PW_REUSE_SERVER: '1' }, []), true);
  for (const value of [undefined, '', '0', 'true']) assert.equal(identity.isReusing({ PW_REUSE_SERVER: value }, []), false);
  assert.equal(identity.isReusing({ PW_REUSE_SERVER: '1', CI: 'true' }, []), false);
  assert.equal(identity.isReusing({ PW_REUSE_SERVER: '1' }, ['--list']), false);
  assert.equal(identity.isReusing({ PW_REUSE_SESSION: folder }, []), true);
});

test('a reuse session hides everything that leads past the gateway', () => {
  const root = path.join(folder, 'checkout');
  fs.mkdirSync(path.join(root, 'e2e'), { recursive: true });
  const hidden = {
    PW_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_RUN: folder, PW_BASE_URL: 'http://127.0.0.1:5099',
    PW_PORT: '5099', HT_PORT: '5099', DB_FILE: 'a', PW_DB_PATH: 'b', HT_RUNTIME_DIR: 'c',
  };
  const caller = { PW_REUSE_SERVER: '1', KEPT: 'yes', ...hidden };
  const session = identity.prepareReuse('http://127.0.0.1:5099', { env: caller, argv: [], root });
  assert.equal(path.dirname(session), path.join(root, 'artifacts', 'e2e'));
  assert.deepEqual(caller, {
    PW_REUSE_SERVER: '1', KEPT: 'yes', HT_DB_ISOLATION: 'required', HT_RUN_ID: RUN_ID, PW_REUSE_SESSION: session,
  });
  // A worker loads the configuration again, without a token.
  assert.equal(identity.prepareReuse('http://127.0.0.1:5070', { env: caller, argv: [], root }), session);
  // Without the folder of that very run, a refusal in the server would go unnoticed.
  const copy = path.join(folder, 'copy');
  fs.mkdirSync(copy);
  fs.copyFileSync(path.join(folder, 'record.json'), path.join(copy, 'record.json'));
  const link = path.join(temp, 'link');
  fs.symlinkSync(folder, link, 'junction');
  for (const [given, message] of [
    [{ PW_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_RUN: copy }, /belongs to, or a copy of it/],
    [{ PW_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_RUN: link }, /belongs to, or a copy of it/],
    [{ HT_ISOLATION_RUN: folder }, /needs the token/],
    [{ PW_ISOLATION_TOKEN: TOKEN }, /needs the folder of the running server's run in HT_ISOLATION_RUN/],
    [{ PW_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_RUN: root }, /is not the run that PW_ISOLATION_TOKEN belongs to/],
    [{ PW_ISOLATION_TOKEN: 'another', HT_ISOLATION_RUN: folder }, /is not the run that PW_ISOLATION_TOKEN belongs to/],
  ]) {
    assert.throws(() => identity.prepareReuse('x', { env: { PW_REUSE_SERVER: '1', ...given }, argv: [], root }), message);
  }

  assert.equal(identity.reuseURL({ PW_GATEWAY_URL: 'http://127.0.0.1:7' }), 'http://127.0.0.1:7');
  // Nothing listens there, so a session without its gateway reaches nothing.
  assert.equal(identity.reuseURL({}), 'http://127.0.0.1:1');
  assert.throws(() => identity.reuseURL({ TEST_WORKER_INDEX: '0' }), /did not inherit the gateway/);
});

// The gateway to a running server

async function gatewayTo(server) {
  const serverFolder = path.join(folder, 'server');
  fs.mkdirSync(serverFolder, { recursive: true });
  const gateway = await identity.startGateway({ origin: server.origin, runId: RUN_ID, folder, serverFolder });
  cleanups.push(gateway.close);
  server.requests.length = 0;
  return gateway;
}

function send(origin, { method = 'GET', target = '/', headers = {}, body } = {}) {
  return new Promise((resolve, reject) => {
    const { hostname, port } = new URL(origin);
    const request = http.request({ hostname, port, method, path: target, headers, agent: false }, response => {
      let text = '';
      response.on('data', chunk => { text += chunk; });
      response.on('end', () => resolve({ status: response.statusCode, headers: response.headers, text }));
      response.on('error', reject);
    });
    request.on('error', reject);
    request.setTimeout(10000, () => request.destroy(new Error('no answer')));
    request.end(body);
  });
}

/** Send exact bytes and return everything that comes back. */
function sendRaw(origin, text) {
  return new Promise((resolve, reject) => {
    let answer = '';
    const socket = net.connect(Number(new URL(origin).port), '127.0.0.1', () => socket.write(text));
    socket.on('data', chunk => { answer += chunk; });
    socket.on('close', () => resolve(answer));
    socket.on('error', reject);
    socket.setTimeout(5000, () => socket.destroy(new Error('no answer')));
  });
}

test('the gateway passes GET and HEAD on, and names the run instead of the test', async () => {
  const server = await standIn();
  const gateway = await gatewayTo(server);
  server.headers = { ...server.headers, ETag: '"1"' };
  const page = await send(gateway.url, { target: '/weekly_summary?mode=raw', headers: { 'X-HT-Test': 'a.0.0', Range: 'bytes=0-1' } });
  assert.deepEqual([page.status, page.text, page.headers.etag], [200, 'from the server', '"1"']);
  assert.equal((await send(gateway.url, { method: 'HEAD' })).status, 200);
  const [get, head] = server.requests;
  assert.deepEqual([get.method, get.url, head.method], ['GET', '/weekly_summary?mode=raw', 'HEAD']);
  assert.deepEqual([get.headers['x-ht-run'], get.headers['x-ht-test'], get.headers.range], [RUN_ID, undefined, 'bytes=0-1']);
  assert.deepEqual(failures(), []);
});

const BLOCKED_REQUESTS = {
  ...Object.fromEntries(WRITES.map(method => [method, { method }])),
  'POST with a body': { method: 'POST', body: '{}', headers: { 'content-type': 'application/json' } },
  'GET with a body': { body: 'data', headers: { 'content-length': '4' } },
  'GET with a body in chunks': { body: 'data', headers: { 'transfer-encoding': 'chunked' } },
  'a GET that a header turns into a DELETE': { headers: { 'X-HTTP-Method-Override': 'DELETE' } },
  'the same with another header': { headers: { 'X-Method-Override': 'DELETE' } },
  'the same with a third header': { headers: { 'X-HTTP-Method': 'DELETE' } },
  'a GET for another server': { target: 'http://127.0.0.1:1/' },
};
for (const [name, request] of Object.entries(BLOCKED_REQUESTS)) {
  test(`the gateway blocks ${name} and charges it to its test`, async () => {
    const server = await standIn();
    const gateway = await gatewayTo(server);
    const { headers, ...rest } = request;
    const answer = await send(gateway.url, { target: '/erase-data', ...rest, headers: { ...headers, 'X-HT-Test': 'sender.0.0' } });
    assert.equal(answer.status, 405);
    assert.deepEqual(server.requests, []);
    assert.deepEqual(failures().map(({ operation, test: sender }) => [operation, sender]), [[BLOCKED, 'sender.0.0']]);
  });
}

test('the gateway opens no other kind of connection', async () => {
  const server = await standIn();
  const gateway = await gatewayTo(server);
  const { port } = new URL(server.origin);
  assert.equal(await sendRaw(gateway.url, 'GET / HTTP/1.1\r\nHost: a\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n'), '');
  assert.equal(await sendRaw(gateway.url, `CONNECT 127.0.0.1:${port} HTTP/1.1\r\nHost: a\r\n\r\n`), '');
  // A second message behind a blocked one is not passed on unseen either.
  await sendRaw(gateway.url, 'POST / HTTP/1.1\r\nHost: a\r\nContent-Length: 0\r\n\r\nDELETE / HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n');
  assert.deepEqual(server.requests, []);
  assert.ok(failures().length >= 3 && failures().every(({ operation }) => operation === BLOCKED));
});

test('a redirect stays behind the gateway', async () => {
  const server = await standIn();
  const gateway = await gatewayTo(server);
  server.status = 302;
  const upstream = new URL(server.origin).host;
  for (const [location, passed] of [
    ['/workout_plan', '/workout_plan'], ['next?a=1#b', '/log/next?a=1#b'], ['?a=1', '/log/today?a=1'],
    [`${server.origin}/plan?a=1#b`, '/plan?a=1#b'], [`${gateway.url}/plan`, '/plan'],
    // The same server without a scheme, and the other spellings that a browser reads that way.
    [`//${upstream}/plan`, '/plan'], [`/\\${upstream}/plan`, '/plan'], [`\\\\${upstream}/plan`, '/plan'],
    [`/\t/${upstream}/plan`, '/plan'], [`//user:word@${upstream}/plan`, '/plan'],
    // Paths that would name another server if the address in front of them were dropped.
    [`${server.origin}//example.com/plan`, '//example.com/plan'], [`${server.origin}//${upstream}/plan`, `//${upstream}/plan`],
  ]) {
    server.headers.Location = location;
    const answer = await send(gateway.url, { target: '/log/today' });
    assert.deepEqual([answer.status, answer.headers.location], [302, `${gateway.url}${passed}`], location);
  }
  // The requested path looks like another server too.
  server.headers.Location = 'next';
  const odd = await send(gateway.url, { target: '//example.com/today' });
  assert.equal(odd.headers.location, `${gateway.url}//example.com/next`);
  assert.deepEqual(failures(), []);
  const elsewhere = [
    'http://127.0.0.1:1/', '//example.com/', 'https://example.com/', '\\\\example.com', '/\\example.com', '/\t/example.com',
    'http://[', 'data:text/html,a',
  ];
  for (const location of elsewhere) {
    server.headers.Location = location;
    const answer = await send(gateway.url);
    assert.deepEqual([answer.status, answer.headers.location], [502, undefined], location);
  }
  assert.deepEqual(failures().map(({ operation }) => operation), elsewhere.map(() => SERVER_LOST));
});

for (const [name, headers] of Object.entries({
  "the owner's app": {}, 'another run': { 'X-HT-Run': 'f'.repeat(16), 'X-HT-Process': '4711' },
  'a new process of the same run': { 'X-HT-Run': RUN_ID, 'X-HT-Process': '4712' },
})) {
  test(`${name} in place of the reused server: its reply is not passed on, and the session is over`, async () => {
    const server = await standIn();
    const gateway = await gatewayTo(server);
    server.headers = headers;
    const answer = await send(gateway.url);
    assert.equal(answer.status, 502);
    assert.doesNotMatch(answer.text, /from the server/);
    assert.deepEqual(failures().map(({ operation }) => operation), [SERVER_LOST]);
    await assert.rejects(
      identity.requireOwnServer(gateway.url, { PW_REUSE_SESSION: folder, HT_RUN_ID: RUN_ID }), /lost its server/,
    );
  });
}

test('a connection that is dropped once does not end the session', async () => {
  const server = await standIn();
  const gateway = await gatewayTo(server);
  let dropped = false;
  server.onRequest = request => {
    if (!dropped) request.socket.destroy();
    dropped = true;
  };
  await identity.requireOwnServer(gateway.url, { PW_REUSE_SESSION: folder, HT_RUN_ID: RUN_ID });
  assert.ok(dropped);
  assert.deepEqual(failures(), []);
});

test('a gateway starts only in front of the running server that the token names', async () => {
  const server = await standIn();
  const start = () => gatewayTo(server);
  server.headers = {};
  await assert.rejects(start(), /is not reused: it did not name the run/);
  server.headers = { 'X-HT-Run': RUN_ID };
  await assert.rejects(start(), /is not reused/);
  Object.assign(server, { status: 409, headers: { 'X-HT-Run': RUN_ID, 'X-HT-Process': '4711' } });
  await assert.rejects(start(), /status 409/);
  await server.close();
  await assert.rejects(start(), /no running server to reuse at .*, and none is started/);
});

// Real Playwright sessions

const SESSION_CONFIG = `
const fs = require('node:fs');
const path = require('node:path');
const { refuseUsedOutputs } = require(${JSON.stringify(path.join(ROOT, 'scripts/playwright-run.cjs'))});
const identity = require(${JSON.stringify(path.join(ROOT, 'scripts/run-identity.cjs'))});
if (!process.env.UNLISTED) identity.READ_ONLY_SPECS.push('probe.spec.cjs');
const reused = identity.isReusing()
  ? identity.prepareReuse(process.env.SERVER_URL, { root: __dirname, allowed: ['probe.spec.cjs'] }) : undefined;
const baseURL = reused ? identity.reuseURL() : process.env.SERVER_URL;
const reporter = [['json', { outputFile: path.join(__dirname, 'reports', 'results.json') }], ['html', { outputFolder: path.join(__dirname, 'reports', 'report'), open: 'never' }],
  ['junit', { outputFile: path.join(__dirname, 'reports', 'junit.xml') }]];
const outputDir = path.join(__dirname, 'reports', 'results');
identity.keepProcessTo(baseURL);
refuseUsedOutputs({ outputDir, reporters: reporter });
module.exports = {
  testDir: path.join(__dirname, 'e2e'), workers: Number(process.env.WORKERS ?? 1), fullyParallel: true, reporter, outputDir,
  globalSetup: ${JSON.stringify(path.join(ROOT, 'e2e/global-setup.ts'))},
  use: { baseURL, extraHTTPHeaders: { [identity.RUN_HEADER]: process.env.HT_RUN_ID ?? '' }, trace: 'on' },
};
`;

function prepareSession(spec) {
  fs.mkdirSync(path.join(folder, 'e2e'));
  fs.writeFileSync(path.join(folder, 'playwright.config.cjs'), SESSION_CONFIG);
  fs.writeFileSync(path.join(folder, 'e2e', 'probe.spec.cjs'), `
    const { runGuard: test } = require(${JSON.stringify(path.join(ROOT, 'e2e/run-guard.ts'))});
    ${spec}`);
}

function startPlaywright(server, [command, ...options], extra) {
  const shell = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(?:PW_|HT_|DB_FILE$|CI$|NODE_TEST)/i.test(name)));
  return spawn(
    process.execPath, [require.resolve('@playwright/test/cli'), command, '-c', path.join(folder, 'playwright.config.cjs'), ...options],
    { cwd: ROOT, env: { ...shell, SERVER_URL: server.origin, ...extra }, stdio: ['ignore', 'pipe', 'pipe'], timeout: 120000 },
  );
}

/** Run *spec* with the shared fixtures. Returns the exit code and the error of each test, or null. */
async function session(server, spec, extra = {}, options = []) {
  prepareSession(spec);
  const child = startPlaywright(server, ['test', ...options], extra);
  let output = '';
  for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { output += chunk; });
  const code = await new Promise(resolve => child.once('close', resolve));
  let report;
  try {
    report = JSON.parse(fs.readFileSync(path.join(folder, 'reports', 'results.json'), 'utf8'));
  } catch {
    return { code, output, tests: {} };
  }
  const specsOf = suite => [...suite.specs, ...(suite.suites ?? []).flatMap(specsOf)];
  const specs = report.suites.flatMap(specsOf);
  const tests = Object.fromEntries(specs.map(({ title, tests: [{ results }] }) => [
    title, results[0]?.errors.length ? results[0].errors.map(({ message }) => message).join('\n') : null,
  ]));
  return { code, output: output + report.errors.map(({ message }) => message).join('\n'), tests };
}

/** The unpacked files of a zip archive. */
function unzip(archive) {
  const end = archive.lastIndexOf('PK\x05\x06', undefined, 'latin1');
  const files = [];
  let entry = archive.readUInt32LE(end + 16);
  for (let left = archive.readUInt16LE(end + 10); left > 0; left -= 1) {
    const [method, size] = [archive.readUInt16LE(entry + 10), archive.readUInt32LE(entry + 20)];
    const start = archive.readUInt32LE(entry + 42);
    const data = start + 30 + archive.readUInt16LE(start + 26) + archive.readUInt16LE(start + 28);
    const packed = archive.subarray(data, data + size);
    files.push(method ? inflateRawSync(packed) : packed);
    entry += 46 + archive.readUInt16LE(entry + 28) + archive.readUInt16LE(entry + 30) + archive.readUInt16LE(entry + 32);
  }
  return files;
}

/** Everything a session wrote, with its traces and the data inside the HTML report unpacked. */
function reported() {
  const where = path.join(folder, 'reports');
  const text = { trace: '', html: '', junit: '', other: '' };
  for (const entry of fs.readdirSync(where, { recursive: true, withFileTypes: true })) {
    if (!entry.isFile()) continue;
    const content = fs.readFileSync(path.join(entry.parentPath, entry.name));
    const kind = { 'trace.zip': 'trace', 'index.html': 'html', 'junit.xml': 'junit' }[entry.name] ?? 'other';
    const embedded = kind === 'html' ? /data:application\/zip;base64,([\w+/=]+)/.exec(content.toString('latin1'))?.[1] : undefined;
    const archives = embedded ? [Buffer.from(embedded, 'base64')] : entry.name.endsWith('.zip') ? [content] : [];
    text[kind] += [content, ...archives.flatMap(unzip)].map(part => part.toString('latin1')).join('\n');
  }
  return text;
}

function assertNoTokenReported(output, title) {
  const text = reported();
  // The search does read each kind of report. The run ID is public, and every request sends it.
  assert.ok(text.trace.includes(RUN_ID) && text.html.includes(title) && text.junit.includes(title));
  for (const [kind, content] of Object.entries({ ...text, output })) assert.ok(!content.includes(TOKEN), kind);
}

const own = () => ({ ...env, HT_DB_ISOLATION: 'required', HT_ISOLATION_TOKEN: TOKEN });

test('a session with its own server passes, and every request names the run', async () => {
  const server = await standIn();
  const { code, output, tests } = await session(server, `
    test('one', async ({ request }) => { await request.post('/plan', { data: {} }); });
    test('two', async ({ playwright, baseURL }) => {
      const client = await playwright.request.newContext({ baseURL });
      await client.delete('/plan');
      await client.dispose();
    });`, own());
  assert.equal(code, 0, output);
  assert.deepEqual(tests, { one: null, two: null });
  assert.deepEqual(server.writes().map(({ method, headers }) => [method, headers['x-ht-run']]), [['POST', RUN_ID], ['DELETE', RUN_ID]]);
  assertNoTokenReported(output, 'two');
});

test('direct clients retain their generation until fresh setup and never lend it to a page', async () => {
  const server = await standIn();
  const newer = 'b'.repeat(32);
  let generation = GENERATION;
  server.onRequest = ({ url }, reply) => {
    if (url === '/') reply.setHeader('X-HT-Generation', generation);
    if (url === '/erase-data') generation = newer;
  };
  const { code, output, tests } = await session(server, `
    ${IN_CHROME}
    const { test: appTest } = require(${JSON.stringify(path.join(ROOT, 'e2e/run-guard.ts'))});
    const { renewGeneration, rawFetch } = require(${JSON.stringify(path.join(ROOT, 'e2e/generation-client.ts'))});
    appTest('direct', async ({ request, page }) => {
      await request.get('/plan');
      await page.request.get('/plan');
      await page.request.post('/erase-data');
      await request.get('/');
      await request.fetch('/dynamic', { method: 'PATCH', headers: { 'X-Plan-Edit-ID': 'edit' } });
      await page.request.delete('/plan');
      await rawFetch(request, '/negative', { method: 'POST' });
      await renewGeneration(request);
      await request.post('/fresh');
    });
    appTest('bypass', async ({ page }) => {
      await page.goto('/');
      await page.evaluate(() => fetch('/api/user_profile/' + 'week_start', { method: 'POST' }).then(r => r.text()));
    });`, own());
  assert.equal(code, 1, output);
  assert.equal(tests.direct, null, output);
  assert.match(tests.bypass, /week_start did not send its document's X-HT-Generation/);
  assert.deepEqual(server.writes().map(({ headers }) => headers['x-ht-generation']),
    [GENERATION, GENERATION, GENERATION, undefined, newer, undefined]);
  assert.equal(server.writes()[1].headers['x-plan-edit-id'], 'edit');
  assert.ok(server.writes().every(({ headers }) => headers['x-ht-run'] === RUN_ID));
});

test('a write that the server refuses is sent only once, and fails its test', async () => {
  const server = await standIn();
  server.onRequest = ({ method }) => {
    server.status = method === 'POST' ? 409 : 200;
    if (method === 'POST') refusal(folder);
  };
  const { code, tests } = await session(server, `
    test('one', async ({ request }) => { await request.post('/plan', { data: {} }); });
    test('two', async ({ request }) => { await request.get('/'); });`, own());
  assert.equal(code, 1);
  assert.match(tests.one, /Refused during this test/);
  assert.equal(tests.two, null);
  assert.equal(server.writes().length, 1);
});

test('a server that is replaced during the last test fails the session, even if no reply was checked', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => {
    if (url === '/last') server.headers = {};
  };
  const { code, output, tests } = await session(server, "test('one', async () => { await fetch(process.env.SERVER_URL + '/last'); });", own());
  assert.deepEqual([code, tests], [1, { one: null }], output);
  assert.match(output, /is not the one of this run: it does not name this run/);
});

test('no later test sends anything after another server took the port', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => {
    if (url === '/last') server.headers = {};
  };
  const { code, tests } = await session(server, `
    test('one', async ({ request }) => { await request.get('/last').catch(() => {}); });
    test('two', async ({ request }) => { await request.post('/erase-data'); });
    test.describe(() => {
      test.beforeAll(async ({ playwright, baseURL }) => {
        await (await playwright.request.newContext({ baseURL })).post('/erase-data');
      });
      test('three', async ({ request }) => { await request.post('/erase-data'); });
    });`, own());
  assert.equal(code, 1);
  // The first one ignored the wrong reply, and still fails.
  assert.match(tests.one, /Refused during this test:[^]*does not name this run/);
  assert.match(tests.two, /lost its server, so nothing more is sent/);
  assert.match(tests.three, /lost its server, so nothing more is sent/);
  assert.deepEqual(server.writes(), []);
  assert.equal(server.requests.at(-1).url, '/last');
});

/** Ways in which a client reports an error instead of the reply that it got. */
const HIDDEN_REPLIES = {
  'a status that the test does not allow': { status: 409, options: '{ failOnStatusCode: true }' },
  'a status that the client does not allow': { status: 409, client: '{ baseURL, failOnStatusCode: true }' },
  'one redirect too many': { status: 302, headers: { Location: '/again' }, options: '{ maxRedirects: 1 }' },
  'a redirect to nowhere': { status: 302, headers: { Location: 'http://[' } },
  'a body that cannot be read': { headers: { 'Content-Encoding': 'gzip' } },
};
for (const [name, { status = 200, headers = {}, options = '{}', client = '{ baseURL }' }] of Object.entries(HIDDEN_REPLIES)) {
  test(`${name} does not hide another server`, async () => {
    const server = await standIn();
    const proper = server.headers;
    // Every other reply is right, so no later check would notice.
    server.onRequest = ({ url }) => {
      const wrong = ['/wrong', '/again'].includes(url);
      Object.assign(server, wrong ? { status, headers } : { status: 200, headers: proper });
    };
    const { code, output, tests } = await session(server, `
      test('one', async ({ playwright, baseURL }) => {
        const client = await playwright.request.newContext(${client});
        await client.get('/wrong', ${options}).catch(() => {});
        await client.post('/erase-data').catch(() => {});
      });
      test('two', async ({ request }) => { await request.get('/later'); });`, own());
    assert.equal(code, 1, output);
    assert.match(tests.one, new RegExp(`a reply with status ${status} does not name this run`));
    assert.match(tests.two, /lost its server, so nothing more is sent/);
    assert.deepEqual(server.writes(), []);
    assert.ok(!server.requests.some(({ url }) => url === '/later'));
  });
}

test('a redirect by another server is noticed, although the last reply is right', async () => {
  const server = await standIn();
  const proper = server.headers;
  server.onRequest = ({ url }) => {
    Object.assign(server, url === '/wrong' ? { status: 302, headers: { Location: '/' } } : { status: 200, headers: proper });
  };
  const { code, output, tests } = await session(server, "test('one', async ({ request }) => { await request.get('/wrong'); });", own());
  assert.equal(code, 1, output);
  // The request itself fails, so the test does not go on with this reply.
  assert.match(tests.one, /The session lost its server at .*\/wrong: a reply with status 302 does not name this run/);
  // The redirect was not followed.
  assert.equal(server.requests.at(-1).url, '/wrong');
});

/** Answer each path in *redirects* with its status and location, and every other path as usual. */
function redirecting(server, redirects) {
  const proper = server.headers;
  server.onRequest = ({ url }) => {
    const { status = 200, location } = redirects[url] ?? {};
    Object.assign(server, { status, headers: location ? { ...proper, Location: location } : proper });
  };
}

const REDIRECTS = [301, 302, 303, 307, 308];

test('a request that the own server redirects to another one fails', async () => {
  const other = await standIn();
  const server = await standIn();
  redirecting(server, { '/away': { status: 302, location: `${other.origin}/` } });
  const { code, output, tests } = await session(server, "test('one', async ({ request }) => { await request.get('/away'); });", own());
  assert.equal(code, 1, output);
  // The request itself fails, so the test does not go on without the reply that it asked for.
  assert.match(tests.one, /The session lost its server at .*\/away: a redirect leads to another server/);
  assert.deepEqual(other.requests, []);
});

// route.fetch() needs a page. It sends its request with _innerFetch(), past the function that checkReplies() replaces.
const AWAY = {
  ...Object.fromEntries(REDIRECTS.map(status => [`a POST with status ${status}`, {
    status, send: "request.post('/away', { data: { name: 'value' }, failOnStatusCode: true })",
  }])),
  'a GET whose error status throws': { status: 302, send: "request.get('/away', { failOnStatusCode: true })" },
  'a redirect without a scheme': { status: 302, send: "request.get('/away', { failOnStatusCode: true })", scheme: false },
  'a POST of route.fetch()': { status: 307, send: "request._innerFetch({ url: '/away', method: 'POST', data: { name: 'value' } })" },
};
for (const [name, { status, send: call, scheme = true }] of Object.entries(AWAY)) {
  test(`${name} never reaches the server that a redirect leads to`, async () => {
    // Like the owner's app, it does not name the run and does not know the address. So the client throws.
    const other = Object.assign(await standIn(), { headers: {}, status: 409 });
    const server = await standIn();
    redirecting(server, { '/away': { status, location: `${scheme ? other.origin : other.origin.slice('http:'.length)}/notice` } });
    const { code, output, tests } = await session(server, `
      test('one', async ({ request }) => {
        const reply = await ${call}.catch(() => {});
        // route.fulfill() would hand it to the page, which follows it.
        if (reply && reply.headers().location) throw new Error('the target is still there');
        await request.post('/erase-data').catch(() => {});
      });
      test('two', async ({ request }) => { await request.get('/later'); });`, own());
    assert.equal(code, 1, output);
    assert.match(tests.one, /Refused during this test:[^]*\/away \(a redirect leads to another server\)/);
    assert.doesNotMatch(tests.one, /the target is still there/);
    assert.match(tests.two, /lost its server, so nothing more is sent/);
    // The client did not even try, so keepProcessTo() had nothing to stop.
    assert.deepEqual(failures().map(({ operation }) => operation), [SERVER_LOST]);
    assert.deepEqual(other.requests, []);
    assert.ok(!server.requests.some(({ url }) => ['/erase-data', '/later'].includes(url)));
  });
}

test('a reply that Node did not report is checked when the client returns it', async () => {
  const origin = 'http://127.0.0.1:1';
  class Client {
    async fetch(url) {
      return { url: () => origin + url, status: () => 200, headers: () => ({ 'x-ht-run': url === '/right' ? RUN_ID : 'other' }) };
    }
  }
  const client = new Client();
  cleanups.push(identity.checkReplies(client, origin, env));
  assert.equal((await client.fetch('/right')).status(), 200);
  await assert.rejects(client.fetch('/wrong'), /\/wrong: a reply with status 200 does not name this run/);
  assert.deepEqual(failures().map(({ operation, path: where }) => [operation, where]), [[SERVER_LOST, `${origin}/wrong`]]);
});

test('a redirect within the own server is followed as before', async () => {
  const server = await standIn();
  const locations = ['/plan', 'plan', '?a=1', `${server.origin}/plan`, `${server.origin.slice('http:'.length)}/plan`];
  const redirects = Object.fromEntries(REDIRECTS.map((status, index) => [`/from/${status}`, { status, location: locations[index] }]));
  redirecting(server, redirects);
  const { code, output, tests } = await session(server, `
    test('one', async ({ request, baseURL }) => {
      for (const [url, { location }] of Object.entries(${JSON.stringify(redirects)})) {
        const expected = new URL(location, baseURL + url).href;
        const options = { method: 'POST', data: { name: 'value' } };
        for (const reply of [
          await request.fetch(url, { ...options, failOnStatusCode: true }), await request._innerFetch({ url, ...options }),
        ]) if (reply.status() !== 200 || reply.url() !== expected) throw new Error(url + ' led to ' + reply.url());
        const kept = await request.get(url, { maxRedirects: 0 });
        if (kept.headers().location !== location) throw new Error(url + ' lost its target');
      }
    });`, own());
  assert.deepEqual([code, tests], [0, { one: null }], output);
  // Only 307 and 308 send the same request again. The client turns the others into a GET.
  for (const [url, { status, location }] of Object.entries(redirects)) {
    const { pathname, search } = new URL(location, server.origin + url);
    const at = server.requests.findIndex(request => request.url === url);
    const { method, url: target, body } = server.requests[at + 1];
    const expected = status >= 307 ? ['POST', '{"name":"value"}'] : ['GET', ''];
    assert.deepEqual([target, method, body], [pathname + search, ...expected], url);
  }
  assert.deepEqual(failures(), []);
});

// Another server that a test, a page or a redirect names

// Also in CI, whose Linux runners have Chrome. The other browser of the tests is not installed for this file.
const IN_CHROME = "test.use({ channel: 'chrome' });";

/** Ways to send something to `OTHER`. None of them may arrive, and each one fails its test, although errors are ignored. */
const DETOURS = {
  'a request client': "await request.post(OTHER + '/x', { data: { name: 'value' } }).catch(() => {});",
  'a request client with an error status': "await request.post(OTHER + '/x', { failOnStatusCode: true }).catch(() => {});",
  'a client with another base address': `
    const client = await playwright.request.newContext({ baseURL: OTHER });
    await client.post('/x').catch(() => {});
    await client.dispose();`,
  'the function that route.fetch() uses': "await request._innerFetch({ url: OTHER + '/x', method: 'POST' }).catch(() => {});",
  "Node's own fetch()": "await fetch(OTHER + '/x', { method: 'POST', body: 'value' }).catch(() => {});",
  "Node's own fetch() after a redirect": "await fetch(process.env.SERVER_URL + '/307', { method: 'POST', body: 'value' }).catch(() => {});",
  'an address by name': "await request.post(OTHER.replace('127.0.0.1', 'localhost') + '/x').catch(() => {});",
};
const IN_PAGE = {
  ...Object.fromEntries(REDIRECTS.map(status => [`a form after a redirect with status ${status}`, `await submit(page, '/${status}');`])),
  'a form': "await submit(page, OTHER + '/x');",
  'a page address': "await page.goto(OTHER + '/x').catch(() => {});",
  'a page address after a redirect': "await page.goto('/302').catch(() => {});",
  'fetch() in a page': "await page.evaluate(url => fetch(url, { method: 'POST', mode: 'no-cors', body: 'value' }).catch(() => {}), OTHER + '/x');",
  'an encrypted request of a page': "await page.evaluate(url => fetch(url, { method: 'POST', mode: 'no-cors' }).catch(() => {}), OTHER.replace('http', 'https') + '/x');",
  'an encrypted request of a page to a name': `
    await page.evaluate(url => fetch(url, { mode: 'no-cors' }).catch(() => {}), OTHER.replace('http://127.0.0.1', 'https://localhost') + '/x');`,
  'an encrypted request of a page to a name with a dot at its end': `
    await page.evaluate(url => fetch(url, { mode: 'no-cors' }).catch(() => {}), OTHER.replace('http://127.0.0.1', 'https://localhost.') + '/x');`,
  'a socket of a page': `await page.evaluate(url => new Promise(resolve => {
    const socket = new WebSocket(url);
    socket.onopen = socket.onerror = resolve;
  }), OTHER.replace('http', 'ws') + '/x');`,
  'a reply that route.fulfill() hands to the page': `
    await page.route('**/given', route => route.fulfill({ status: 307, headers: { Location: OTHER + '/x' } }));
    await submit(page, '/given');`,
  'a page of a context that the test creates': `
    const context = await browser.newContext({ baseURL });
    await (await context.newPage()).goto('/302').catch(() => {});
    await context.close();`,
};
const SUBMIT = `
  async function submit(page, action) {
    await page.setContent('<form method="post"><input name="name" value="value"></form>');
    const ended = page.waitForEvent('requestfailed');
    await page.evaluate(action => { document.forms[0].action = action; document.forms[0].submit(); }, action);
    await ended;
  }`;

async function detours(spec, extra) {
  const other = Object.assign(await standIn(), { headers: {}, status: 409 });
  const server = await standIn();
  redirecting(server, Object.fromEntries(REDIRECTS.map(status => [`/${status}`, { status, location: `${other.origin}/x` }])));
  return { other, server, ...await session(server, `const OTHER = '${other.origin}';\n${spec}`, extra) };
}

function assertStopped({ code, output, tests, other }, names) {
  assert.equal(code, 1, output);
  assert.deepEqual(other.requests, []);
  for (const name of names) {
    assert.match(tests[name], /Refused during this test:[^]*send a request to another server: .*\(a test may only use the server of its own run\)/, name);
  }
  // The own server is fine, so the tests go on.
  assert.equal(tests.last, null, output);
}

const LAST = "test('last', async ({ request }) => { if (!(await request.get('/')).ok()) throw new Error('not ok'); });";

test('a test process never reaches another server, and every attempt fails its test', async () => {
  const names = Object.keys(DETOURS);
  const result = await detours(`${Object.entries(DETOURS).map(([name, body]) =>
    `test(${JSON.stringify(name)}, async ({ request, playwright }) => { ${body} });`).join('\n')}\n${LAST}`, own());
  assertStopped(result, names);
});

for (const [name, options] of [['runs', []], ['only lists', ['--list']]]) {
  test(`a spec that sends something while Playwright loads it reaches nothing, when the session ${name} the tests`, async () => {
    const other = Object.assign(await standIn(), { headers: {} });
    const server = await standIn();
    // While tests are only listed, nobody has checked who has the own port, so that address counts as well.
    const targets = JSON.stringify(options.length ? [other.origin, server.origin] : [other.origin]);
    const { code, output } = await session(server, `
      const send = path => ${targets}.map(origin => fetch(origin + path, { method: 'POST' }).catch(() => {}));
      const sent = send('/import');
      test.describe('group', () => {
        sent.push(...send('/describe'));
        test('one', async () => { await Promise.all(sent); });
      });`, own(), options);
    assert.match(output, /probe\.spec\.cjs/);
    assert.deepEqual(other.requests, []);
    if (options.length) {
      assert.deepEqual([server.requests, failures()], [[], []]);
    } else {
      assert.ok(failures().some(({ operation }) => operation === 'send a request to another server'));
      assert.equal(code, 1, output);
    }
  });
}

test('only the main process can poll the server before a worker checks it', async () => {
  const server = await standIn();
  const reaches = async process => {
    const before = server.requests.length;
    const release = identity.keepProcessTo(server.origin, process);
    await fetch(server.origin, { method: 'POST', headers: { connection: 'close' } }).catch(() => {});
    release();
    return server.requests.length > before;
  };
  assert.equal(await reaches(env), true);
  assert.equal(await reaches({ ...env, PW_MAIN_PROCESS: '1' }), false);
  await identity.startSession(server.origin, env);
  assert.equal(await reaches(env), false);
  assert.equal(await reaches({ ...env, TEST_WORKER_INDEX: '0' }), false);
  assert.deepEqual(failures(), []);
});

test('a worker can connect only between its own successful probe and fixture teardown', async () => {
  const server = await standIn();
  await identity.startSession(server.origin, env);
  const worker = { ...env, TEST_WORKER_INDEX: '0' };
  cleanups.push(identity.keepProcessTo(server.origin, worker));
  const connect = () => new Promise((resolve, reject) => {
    const socket = net.connect(Number(new URL(server.origin).port), '127.0.0.1');
    socket.once('error', reject).once('connect', () => {
      socket.destroy();
      resolve();
    });
  });
  const opening = identity.openWorker(server.origin, worker);
  await assert.rejects(connect(), /Nothing was sent/);
  const close = await opening;
  await connect();
  close();
  await assert.rejects(connect(), /Nothing was sent/);
  server.headers = {};
  await assert.rejects(identity.openWorker(server.origin, worker), /does not name this run/);
  await assert.rejects(connect(), /Nothing was sent/);
});

async function testServer(server, extra) {
  const child = startPlaywright(server, ['test-server', '--host', '127.0.0.1'], extra);
  cleanups.push(() => child.kill());
  const address = await new Promise((resolve, reject) => {
    let output = '';
    for (const stream of [child.stdout, child.stderr]) {
      stream.on('data', chunk => {
        output += chunk;
        const found = /Listening on (ws:\S+)/.exec(output);
        if (found) resolve(found[1]);
      });
    }
    child.once('close', () => reject(new Error(output)));
  });
  const editor = new WebSocket(address);
  await new Promise((resolve, reject) => Object.assign(editor, { onopen: resolve, onerror: reject }));
  cleanups.push(() => editor.close());
  let last = 0;
  return (method, params = {}) => new Promise((resolve, reject) => {
    const id = last += 1;
    editor.addEventListener('message', ({ data }) => {
      const reply = JSON.parse(data);
      if (reply.id === id) (reply.error ? reject(new Error(JSON.stringify(reply.error))) : resolve(reply.result));
    });
    editor.send(JSON.stringify({ id, method, params }));
  });
}

// The editor keeps Playwright's main process, and has the specs loaded again whenever they change.
for (const [kind, given] of [['its own server', () => own()], ['a reused server', () => reusing()]]) {
  test(`specs that an editor loads during and after a session with ${kind} reach nobody at its address`, async () => {
    const server = await standIn();
    const loads = path.join(folder, 'loads.txt');
    prepareSession(`
      const address = process.env.PW_GATEWAY_URL ?? process.env.SERVER_URL;
      require('node:fs').appendFileSync(${JSON.stringify(loads)}, address + '\\n');
      fetch(address + '/import', { method: 'POST' }).catch(() => {});
      test('one', () => {});`);
    const ask = await testServer(server, given());
    assert.equal((await ask('runGlobalSetup')).status, 'passed');
    await ask('listTests');
    assert.equal((await ask('runGlobalTeardown')).status, 'passed');
    const [used] = fs.readFileSync(loads, 'utf8').split('\n');
    if (used === server.origin) await server.close();
    const next = await standIn({}, Number(new URL(used).port));
    await ask('listTests');
    assert.deepEqual(fs.readFileSync(loads, 'utf8'), `${used}\n${used}\n`);
    assert.deepEqual([server.writes(), next.requests, failures()], [[], [], []]);
  });

  for (const state of ['absent', 'failed', 'ended', 'active']) {
    test(`an editor worker with ${kind} cannot post during import when setup is ${state}`, async () => {
      const server = await standIn();
      const loaded = path.join(folder, 'worker.txt');
      prepareSession(`
        const address = process.env.PW_GATEWAY_URL ?? process.env.SERVER_URL;
        if (process.env.TEST_WORKER_INDEX !== undefined) {
          require('node:fs').writeFileSync(${JSON.stringify(loaded)}, address);
          fetch(address + '/import', { method: 'POST' }).catch(() => {});
        }
        test('one', async ({ request }) => { await request.get('/test'); });`);
      const extra = given();
      // Before a gateway starts the worker usually fails to load its config. Exercise
      // the harder case of an address left over from a previous session.
      if (extra.PW_REUSE_SERVER && ['absent', 'failed'].includes(state)) extra.PW_GATEWAY_URL = server.origin;
      const ask = await testServer(server, extra);
      let target = server;
      let address = server.origin;
      if (state === 'absent' || state === 'failed') {
        server.headers = {};
        if (state === 'failed') assert.equal((await ask('runGlobalSetup')).status, 'failed');
      } else {
        const setup = await ask('runGlobalSetup');
        assert.equal(setup.status, 'passed');
        if (extra.PW_REUSE_SERVER) address = Object.fromEntries(setup.env).PW_GATEWAY_URL;
        if (state === 'ended') {
          assert.equal((await ask('runGlobalTeardown')).status, 'passed');
          if (address === server.origin) await server.close();
          target = await standIn({}, Number(new URL(address).port));
          target.headers = {};
        }
      }
      const before = target.requests.length;
      const result = await ask('runTests');
      assert.equal(fs.readFileSync(loaded, 'utf8'), address);
      assert.deepEqual(target.requests.slice(before).map(({ method, url }) => [method, url]),
        state === 'active' ? [['GET', '/'], ['GET', '/'], ['GET', '/test']] : []);
      assert.equal(result.status, state === 'active' ? 'passed' : 'failed');
      if (state === 'active') assert.equal((await ask('runGlobalTeardown')).status, 'passed');
    });
  }
}

test('the editor cannot lend a browser through the test-server protocol', async () => {
  const editor = await standIn();
  const server = await standIn();
  prepareSession(`${IN_CHROME}
    test('page', async ({ page }) => { await page.goto('/'); });`);
  const ask = await testServer(server, own());
  assert.equal((await ask('runGlobalSetup')).status, 'passed');
  const connectWsEndpoint = editor.origin.replace('http:', 'ws:') + '/browser';
  const result = await ask('runTests', { connectWsEndpoint, reuseContext: true });
  assert.deepEqual(editor.requests, []);
  assert.equal(result.status, 'failed');
  assert.ok(failures().some(item => item.path === new URL(editor.origin).host));
  assert.equal((await ask('runGlobalTeardown')).status, 'failed');
});

test('listing tests creates no folder for a run that has not started', async () => {
  const [server, other] = [await standIn(), await standIn()];
  const missing = path.join(folder, 'later');
  cleanups.push(identity.keepProcessTo(server.origin, { ...env, HT_ISOLATION_RUN: missing }));
  await assert.rejects(fetch(other.origin));
  assert.deepEqual(other.requests, []);
  assert.ok(!fs.existsSync(missing));
});

// Two sessions, so that neither comes near its time limit on a slow computer.
for (const [what, isChosen] of [['a form', name => name.startsWith('a form')], ['anything else', name => !name.startsWith('a form')]]) {
  test(`a browser never reaches another server with ${what}, and every attempt fails its test`, async () => {
    const names = Object.keys(IN_PAGE).filter(isChosen);
    const result = await detours(`${IN_CHROME}\n${SUBMIT}\n${names.map(name =>
      `test(${JSON.stringify(name)}, async ({ page, browser, baseURL }) => { await page.goto('/'); ${IN_PAGE[name]} });`).join('\n')}\n${LAST}`, own());
    assertStopped(result, names);
    if (what === 'a form') assert.match(result.tests['a form after a redirect with status 307'], /POST http:\/\/127\.0\.0\.1:\d+\/x/);
  });
}

test('in reuse mode neither a client nor a page gets past the gateway to the running server', async () => {
  const result = await detours(`${IN_CHROME}
    test('client', async ({ request }) => { await request.post(process.env.SERVER_URL + '/x').catch(() => {}); });
    test('page', async ({ page }) => {
      await page.goto('/');
      await page.evaluate(url => fetch(url, { method: 'POST', mode: 'no-cors' }).catch(() => {}), process.env.SERVER_URL + '/x');
    });
    ${LAST}`, reusing());
  assertStopped(result, ['client', 'page']);
  assert.deepEqual(result.server.writes(), []);
});

test('a page still follows a redirect within its own server', async () => {
  const server = await standIn();
  redirecting(server, { '/from': { status: 307, location: '/plan' } });
  const { code, output, tests } = await session(server, `${IN_CHROME}
    test('one', async ({ page, baseURL }) => {
      await page.goto('/');
      const url = await page.evaluate(() => fetch('/from', { method: 'POST', body: 'value' }).then(reply => reply.url));
      if (url !== baseURL + '/plan') throw new Error(url);
    });`, own());
  assert.deepEqual([code, tests], [0, { one: null }], output);
  assert.deepEqual(server.writes().map(({ url, body }) => [url, body]), [['/from', 'value'], ['/plan', 'value']]);
});

test('the editor endpoint permits no upgrade or HTTP write, even on another address at the same port', async () => {
  const editor = await standIn();
  const port = Number(new URL(editor.origin).port);
  const other = await standIn({}, port, '127.0.0.2');
  const server = await standIn();
  const { code, output, tests } = await session(server, `
    const send = (host, method) => new Promise(resolve => {
      require('node:http').request({
        host, port: ${port}, path: '/browser', method, agent: false,
        headers: { Connection: 'Upgrade', Upgrade: 'websocket' },
      }, response => { response.resume(); resolve(); }).once('error', resolve).end();
    });
    test('post', async () => { await send('127.0.0.1', 'POST'); });
    test('other', async () => { await send('127.0.0.2', 'POST'); });
    test('upgrade', async () => { await send('127.0.0.1', 'GET'); });
    ${LAST}`, { ...own(), PW_TEST_CONNECT_WS_ENDPOINT: `ws://127.0.0.1:${port}/browser` });
  assert.deepEqual([editor.requests, other.requests], [[], []]);
  assert.equal(code, 1, output);
  for (const name of ['post', 'other', 'upgrade']) assert.match(tests[name], /Refused during this test/);
  // Each failed test gets a fresh worker. Files are read in PID order.
  assert.deepEqual(failures().map(item => item.path).sort(), [`127.0.0.1:${port}`, `127.0.0.1:${port}`, `127.0.0.2:${port}`]);
  assert.equal(tests.last, null);
});

test('an error status of the own server is still the error that the test asked for', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => { server.status = url === '/missing' ? 404 : 200; };
  const { code, output, tests } = await session(server, `
    test('one', async ({ request }) => {
      const error = await request.get('/missing', { failOnStatusCode: true }).catch(error => error);
      if (!/404 Not Found/.test(error.message)) throw new Error('unexpected: ' + error);
    });`, own());
  assert.deepEqual([code, tests], [0, { one: null }], output);
});

test('a server that is replaced between two tests gets nothing from the second one', async () => {
  const server = await standIn();
  server.onRequest = ({ url }, response) => {
    // The first test still gets its proper reply, so it passes and the worker goes on.
    if (url === '/last') response.once('finish', () => { server.headers = {}; });
  };
  const { code, tests } = await session(server, `
    test('one', async ({ request }) => { await request.get('/last'); });
    test('two', async ({ request }) => { await request.post('/erase-data'); });`, own());
  assert.deepEqual([code, tests.one], [1, null]);
  assert.match(tests.two, /is not the one of this run: it does not name this run\. No test data was sent/);
  assert.deepEqual(server.writes(), []);
});

test('no test starts when the first answer comes from another server', async () => {
  const server = Object.assign(await standIn(), { headers: {} });
  const { code, output, tests } = await session(server, `
    test('one', async ({ request }) => { await request.post('/erase-data'); });`, own());
  assert.equal(code, 1);
  assert.match(output, /is not the one of this run: it does not name this run/);
  assert.deepEqual([tests, server.writes()], [{}, []]);
});

const refusal = where => fs.appendFileSync(
  path.join(where, 'refusals-4711-1.jsonl'), `${JSON.stringify({ operation: 'open a database', path: 'elsewhere', reason: 'personal' })}\n`,
);

test('a refusal in the server fails the test that caused it, although the reply was fine', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => url === '/refused' && refusal(folder);
  const { code, tests } = await session(server, `
    test('one', async ({ request }) => { await request.get('/'); });
    test('two', async ({ request }) => { await request.get('/refused'); });
    test('three', async ({ request }) => { await request.get('/'); });`, own());
  assert.equal(code, 1);
  assert.match(tests.two, /open a database: elsewhere \(personal\)/);
  assert.deepEqual([tests.one, tests.three], [null, null]);
});

test('a test names its own refusal, not an earlier one in the file of another thread', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => {
    const name = { '/first': 'refusals-9-1.jsonl', '/second': 'refusals-1-1.jsonl' }[url];
    if (name) fs.writeFileSync(path.join(folder, name), JSON.stringify({ operation: 'open', path: url, reason: 'personal' }));
  };
  const { tests } = await session(server, `
    test('one', async ({ request }) => { await request.get('/first'); });
    test('two', async ({ request }) => { await request.get('/second'); });`, own());
  assert.match(tests.one, /open: \/first /);
  assert.match(tests.two, /open: \/second /);
  assert.doesNotMatch(tests.two, /first/);
});

test('a refusal outside every test fails the session, although all tests passed', async () => {
  const server = await standIn();
  refusal(folder);
  const { code, output, tests } = await session(server, "test('one', async () => {});", own());
  assert.deepEqual(tests, { one: null });
  assert.equal(code, 1);
  assert.match(output, /This run cannot pass\. It recorded 1 refused operation/);
});

test('a reuse session only reads, and a blocked write fails its own test', async () => {
  const server = await standIn();
  const { code, output, tests } = await session(server, `
    test('reads', async ({ request }) => {
      if (!(await request.get('/weekly_summary')).ok()) throw new Error('not passed on');
    });
    test('writes', async ({ request }) => { await request.post('/erase-data', { data: {} }).catch(() => {}); });
    test('reads later', async ({ request, baseURL }) => {
      await request.get('/');
      const seen = Object.entries(process.env).filter(([, value]) => value === process.env.SERVER_URL || value.includes('${TOKEN.slice(0, 5)}' + '${TOKEN.slice(5)}'));  // traces hold this source
      if (baseURL === process.env.SERVER_URL || seen.length !== 1) throw new Error(seen.join());
    });`, { PW_REUSE_SERVER: '1', PW_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_RUN: folder, HT_ISOLATION_TOKEN: TOKEN });
  assert.equal(code, 1, output);
  assert.match(tests.writes, /send a write to a reused server: POST \/erase-data/);
  assert.deepEqual([tests.reads, tests['reads later']], [null, null], output);
  assert.deepEqual(server.writes(), []);
  assert.ok(server.requests.some(({ url }) => url === '/weekly_summary'));
  // Nothing was recorded in the run of the reused server.
  assert.deepEqual(failures(), []);
  assertNoTokenReported(output, 'reads later');
});

const reusing = () => ({ PW_REUSE_SERVER: '1', PW_ISOLATION_TOKEN: TOKEN, HT_ISOLATION_RUN: folder });

test('a client that follows a redirect in reuse mode stays behind the gateway', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => {
    server.status = url === '/redirect' ? 302 : 200;
    if (url === '/redirect') server.headers.Location = `${server.origin.slice('http:'.length)}/plan`;
    else delete server.headers.Location;
  };
  const { code, output, tests } = await session(server, `
    test('one', async ({ request, baseURL }) => {
      const reply = await request.get('/redirect');
      if (reply.url() !== baseURL + '/plan') throw new Error('left the gateway: ' + reply.url());
    });`, reusing());
  assert.deepEqual([code, tests], [0, { one: null }], output);
});

test('a refusal in the reused server fails the test that caused it, although the reply was fine', async () => {
  const server = await standIn();
  server.onRequest = ({ url }) => url === '/refused' && refusal(folder);
  const { code, output, tests } = await session(server, `
    test('one', async ({ request }) => { await request.get('/'); });
    test('two', async ({ request }) => { await request.get('/refused'); });
    test('three', async ({ request }) => { await request.get('/'); });`, reusing());
  assert.equal(code, 1, output);
  assert.match(tests.two, /open a database: elsewhere \(personal\)/);
  assert.deepEqual([tests.one, tests.three], [null, null]);
  assert.match(output, /This run cannot pass\. It recorded 1 refused operation/);
});

test('a refusal in the reused server that no reply followed fails the session', async () => {
  const server = await standIn();
  const gateway = await gatewayTo(server);
  refusal(path.join(folder, 'server'));
  assert.deepEqual(failures(), []);
  await gateway.close();
  assert.deepEqual(failures().map(({ operation }) => operation), ['open a database']);
  cleanups.pop();
});

test('a server whose run already recorded a refusal is not reused', async () => {
  const server = await standIn();
  refusal(folder);
  const { code, output, tests } = await session(server, "test('one', async () => {});", reusing());
  assert.deepEqual([code, tests], [1, {}], output);
  assert.match(output, /is not reused: its run already recorded a refusal/);
});

test('a blocked write fails its sender, not a test that runs at the same time', async () => {
  const server = await standIn();
  const { code, output, tests } = await session(server, `
    const fs = require('node:fs');
    const until = async ready => { while (!ready()) await new Promise(resolve => setTimeout(resolve, 20)); };
    const session = process.env.PW_REUSE_SESSION;
    const started = ${JSON.stringify(path.join(folder, 'started'))};
    test('reads', async ({ request }) => {
      await request.get('/');
      fs.writeFileSync(started, '');
      await until(() => fs.existsSync(session) && fs.readdirSync(session).some(name => name.startsWith('refusals-')));
    });
    test('writes', async ({ request }) => {
      await until(() => fs.existsSync(started));
      await request.delete('/plan');
    });`, { ...reusing(), WORKERS: '2' });
  assert.equal(code, 1, output);
  assert.equal(tests.reads, null, output);
  assert.match(tests.writes, /send a write to a reused server: DELETE \/plan/);
  assert.deepEqual(server.writes(), []);
});

test('a blocked write that names no test of the session fails the whole session', async () => {
  const server = await standIn();
  const { code, output, tests } = await session(server, `
    test('one', async ({ request }) => { await request.post('/plan', { headers: { 'X-HT-Test': 'ended earlier' } }); });`, reusing());
  assert.deepEqual([code, tests], [1, { one: null }], output);
  assert.match(output, /This run cannot pass\. It recorded 1 refused operation/);
  assert.deepEqual(server.writes(), []);
});

test('a spec that is not listed sends nothing, even if the command line check let it through', async () => {
  const server = await standIn();
  const { code, tests } = await session(server, "test('one', async ({ request }) => { await request.get('/one'); });", { ...reusing(), UNLISTED: '1' });
  assert.equal(code, 1);
  assert.match(tests.one, /probe\.spec\.cjs is not proved to be read-only/);
  assert.ok(!server.requests.some(({ url }) => url === '/one'));
});

test('a reused server that ends during the session is not replaced, and nothing more is sent', async () => {
  const server = await standIn();
  server.onRequest = ({ url }, response) => {
    if (url === '/last') response.once('finish', () => server.close());
  };
  const { code, tests } = await session(server, `
    test('one', async ({ request }) => { await request.get('/last'); });
    test('two', async ({ request }) => { await request.get('/later'); });`, reusing());
  assert.deepEqual([code, tests.one], [1, null]);
  assert.match(tests.two, /is not the one of this run: it answered with status 502/);
  assert.equal(server.requests.at(-1).url, '/last');
});

test('a reused server that ends during the last test fails the session', async () => {
  const server = await standIn();
  server.onRequest = ({ url }, response) => {
    if (url === '/last') response.once('finish', () => server.close());
  };
  const { code, output, tests } = await session(server, "test('one', async ({ request }) => { await request.get('/last'); });", reusing());
  assert.deepEqual([code, tests], [1, { one: null }], output);
  assert.match(output, /it answered with status 502/);
});

test('a reuse session without a running server starts nothing', async () => {
  const server = await standIn();
  await server.close();
  const { code, output, tests } = await session(server, "test('one', async () => {});", reusing());
  assert.deepEqual([code, tests], [1, {}]);
  assert.match(output, /There is no running server to reuse at .*, and none is started/);
});
