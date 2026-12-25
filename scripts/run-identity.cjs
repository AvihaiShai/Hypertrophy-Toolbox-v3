'use strict';

// Which server a browser test session may use, and how that server proves who it is.
//
// The server of an isolation run names the run in each reply and refuses a request
// that names another one. See RunCheck in utils/db_isolation.py. The functions here are
// the other half: they name the run in each request and stop the tests as soon as
// anything else answers.
//
// With PW_REUSE_SERVER=1 the tests use a server that is already running. They then only
// know a gateway in the main process, which passes nothing but GET and HEAD on to it.

const { randomBytes } = require('node:crypto');
const { subscribe, unsubscribe } = require('node:diagnostics_channel');
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const path = require('node:path');
const { commandOperands, isListing, isWorker, publicId } = require('./playwright-run.cjs');

const RUN_HEADER = 'X-HT-Run';
const PROCESS_HEADER = 'X-HT-Process';
const TEST_HEADER = 'X-HT-Test';
// Mirrors SERVER_LOST in utils/db_isolation.py.
const SERVER_LOST = "keep the run's own server";
const BLOCKED = 'send a write to a reused server';
const ANSWER_MS = 10_000;

/**
 * The specs that may use a server that is already running. A spec joins this list only
 * after a recorded run showed that it sends nothing but GET and HEAD, and that the
 * content of the database is the same afterwards.
 */
const READ_ONLY_SPECS = [
  'dark-mode.spec.ts', 'exercise-catalog-fetch.spec.ts', 'fatigue-stage4-smokes.spec.ts', 'profile-native-geometry.spec.ts',
];

/** The one accepted form of an address: this computer by number, a port, and nothing else. */
function requireLocalOrigin(address, name = 'PW_BASE_URL') {
  const match = /^http:\/\/127\.0\.0\.1:([1-9]\d{0,4})\/?$/.exec(address);
  if (!match) {
    throw new Error(`${name} must be exactly http://127.0.0.1:<port>, without a path or credentials, got "${address}".`);
  }
  return { origin: `http://127.0.0.1:${match[1]}`, port: Number(match[1]) };
}

// The record of a run, shared by its server, its gateway and every worker

/** Where this session's failures are recorded: the run of its own server, or its folder in reuse mode. */
function sessionFolder(env = process.env) {
  const folder = env.PW_REUSE_SESSION || env.HT_ISOLATION_RUN;
  if (!folder) throw new Error('This Playwright process did not inherit the folder of its session.');
  return folder;
}

/** Every failure that any participant recorded. Mirrors recorded_refusals() in utils/db_isolation.py. */
function recordedFailures(folder) {
  let names = [];
  try {
    names = fs.readdirSync(folder).filter(name => /^refusals-.*\.jsonl$/.test(name)).sort();
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  return names.flatMap(name => fs.readFileSync(path.join(folder, name), 'utf8').trimEnd().split('\n').map(line => {
    try {
      return JSON.parse(line);
    } catch {
      return { operation: 'unknown', path: name, reason: 'its record is damaged', test: '' };
    }
  }));
}

/** Returns a function that lists what was recorded since its last call. Each participant has a file, so new lines are not the last ones. */
function watchFailures(folder) {
  const read = () => recordedFailures(folder);
  let known = read();
  return () => {
    const before = known.map(item => JSON.stringify(item));
    known = read();
    return known.filter(item => {
      const index = before.indexOf(JSON.stringify(item));
      if (index !== -1) before.splice(index, 1);
      return index === -1;
    });
  };
}

function recordFailure(folder, { operation, path: target, reason, test = '' }) {
  fs.mkdirSync(folder, { recursive: true });
  const line = JSON.stringify({ operation, path: target, reason, test, pid: process.pid });
  fs.appendFileSync(path.join(folder, `refusals-${process.pid}-playwright.jsonl`), `${line}\n`);
}

const describe = failures => failures.map(item => `  ${item.operation}: ${item.path} (${item.reason})`).join('\n');

// The identity of the server

// Node reports each reply to a request of this process here, before anybody handles it.
const REPLY_RECEIVED = 'http.client.response.finish';
const identityChecks = new WeakSet();

const connectAnywhere = net.Socket.prototype.connect;
/** The connection of a request that keepProcessTo() does not stop. */
const createConnection = ({ host, port }) => connectAnywhere.call(new net.Socket(), { host, port });

/** Request one address without following a redirect. Resolves to the status and the headers. */
function ask(origin, headers) {
  return new Promise((resolve, reject) => {
    const request = http.get(origin, { createConnection, headers, timeout: ANSWER_MS }, response => {
      response.resume();
      response.once('end', () => resolve({ status: response.statusCode, headers: response.headers }));
      response.once('error', reject);
    });
    identityChecks.add(request);
    request.once('timeout', () => request.destroy(new Error(`no answer within ${ANSWER_MS} ms`)));
    request.once('error', reject);
  });
}

const samePath = (one, other) => {
  try {
    return path.relative(fs.realpathSync.native(one), fs.realpathSync.native(other)) === '';
  } catch {
    return false;
  }
};

const LEADS_AWAY = 'a redirect leads to another server';

/** Take the target out of a reply, so that neither a client nor a page that is given the reply can follow it. */
function removeLocation(response) {
  delete response.headers.location;
  // Playwright builds the reply for the test from this list. Node relies on its length.
  response.rawHeaders.forEach((name, index, raw) => {
    if (index % 2 === 0 && name.toLowerCase() === 'location') raw[index] = 'X-HT-Removed-Location';
  });
}

/** Compare a reply with the run and with what its server wrote about itself, or return undefined. */
function whyForeign({ status, headers }, { runId, folder, env, origin }) {
  if (status !== 200) return `it answered with status ${status}`;
  if (headers[RUN_HEADER.toLowerCase()] !== runId) return 'it does not name this run';
  if (env.PW_REUSE_SESSION) return undefined;
  let own;
  try {
    own = JSON.parse(fs.readFileSync(path.join(folder, 'server.json'), 'utf8'));
  } catch {
    return 'it left no usable record in the run folder';
  }
  if (headers[PROCESS_HEADER.toLowerCase()] !== String(own.pid)) return 'another process recorded itself as the server';
  if (`http://127.0.0.1:${own.port}` !== origin) return `the recorded server uses port ${own.port}`;
  if (!samePath(own.database, env.DB_FILE)) return `it uses another database: ${own.database}`;
  if (!samePath(own.runtime, env.HT_RUNTIME_DIR)) return `it uses another runtime folder: ${own.runtime}`;
  return undefined;
}

const pause = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

/**
 * Stop unless the server at *origin* is the one of this session. It sends no test data.
 *
 * A wrong server is recorded, so that every remaining test of every worker stops here
 * before it sends a request. A failed connection is not: Windows sometimes has no free
 * port for one, and the owner records the end of its own app.
 */
async function requireOwnServer(origin, env = process.env) {
  const folder = sessionFolder(env);
  const runId = env.HT_RUN_ID;
  if (!runId) throw new Error('This Playwright process did not inherit the ID of its isolation run.');
  const lost = recordedFailures(folder).filter(item => item.operation === SERVER_LOST);
  if (lost.length) throw new Error(`This session lost its server, so nothing more is sent.\n${describe(lost)}`);

  let reply;
  for (let attempt = 1; reply === undefined; attempt += 1) {
    try {
      reply = await ask(origin, { [RUN_HEADER]: runId });
    } catch (error) {
      if (attempt === 3) throw new Error(`The server of this run does not answer at ${origin}: ${error.message}`);
      await pause(500);
    }
  }
  const reason = whyForeign(reply, { runId, folder, env, origin });
  if (reason) {
    recordFailure(folder, { operation: SERVER_LOST, path: origin, reason });
    throw new Error(`The server at ${origin} is not the one of this run: ${reason}. No test data was sent to it.`);
  }
}

/**
 * Make every reply to a Playwright request client prove the run. Returns a function that undoes it.
 *
 * A client can throw instead of returning a reply, for example because of its status. So
 * the reply is read where Node receives it, and a wrong one is recorded in any case.
 * After that the request clients of this process send nothing more. route.fetch() and the page
 * itself are not stopped before the test ends, but the test and the session fail all the same.
 *
 * A redirect to another server counts as a wrong reply, and its target is removed. keepProcessTo()
 * would stop the request that follows it, but here it is clear that the own server sent it.
 */
function checkReplies(client, origin, env = process.env) {
  const prototype = Object.getPrototypeOf(client);
  const original = prototype.fetch;
  const port = Number(new URL(origin).port);
  const isOurs = address => new URL(address, origin).origin === origin;
  let foreign;
  const lose = (address, reason) => {
    if (foreign) return;
    foreign = `The session lost its server at ${address}: ${reason}.`;
    recordFailure(sessionFolder(env), { operation: SERVER_LOST, path: address, reason });
  };
  const check = (address, status, headers) => {
    if (headers[RUN_HEADER.toLowerCase()] !== env.HT_RUN_ID) lose(address, `a reply with status ${status} does not name this run`);
  };
  const stopIfForeign = () => {
    if (foreign) throw new Error(foreign);
  };
  const onReply = ({ request, response }) => {
    // requireOwnServer() judges the replies to its own requests.
    if (response.socket.remotePort !== port || identityChecks.has(request)) return;
    const address = `${origin}${request.path}`;
    check(address, response.statusCode, response.headers);
    const { location } = response.headers;
    if (location && URL.parse(location, address)?.origin !== origin) lose(address, LEADS_AWAY);
    // The client gets the reply only after this, so it never sees the target.
    if (foreign) removeLocation(response);
  };
  subscribe(REPLY_RECEIVED, onReply);
  prototype.fetch = async function fetch(target, options) {
    stopIfForeign();
    try {
      const response = await original.call(this, target, options);
      const requested = typeof target === 'string' ? target : target.url();
      if (isOurs(requested) || isOurs(response.url())) check(response.url(), response.status(), response.headers());
      return response;
    } finally {
      stopIfForeign();
    }
  };
  return () => {
    prototype.fetch = original;
    unsubscribe(REPLY_RECEIVED, onReply);
  };
}

// The way to any other server

const ELSEWHERE = 'send a request to another server';
const ONLY_OWN = 'a test may only use the server of its own run';
const isThisComputer = host => /^(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0|\[?::1\]?)$/i.test(host);

function refuse(target, env) {
  // HT_ISOLATION_RUN can name the run of a server that is still in use. Listing tests must not fail that run.
  if (isListing(process.argv)) return;
  const folder = sessionFolder(env);
  // UI mode loads the specs before the run starts, and the folder of the run must not exist by then.
  // The folder of a reuse session belongs to this session alone, and its first failure creates it.
  if (env.PW_REUSE_SESSION || fs.existsSync(folder)) recordFailure(folder, { operation: ELSEWHERE, path: target, reason: ONLY_OWN });
}

// The process ID of Playwright's main process, or 'checked' once that one has checked the server.
const MAIN_PROCESS = 'PW_MAIN_PROCESS';

/**
 * Whether this process may use the server of the session.
 *
 * A worker may, because it starts after startSession() has checked the server. The main process
 * may until that check, because Playwright asks there until its server answers. It loads specs only
 * afterwards. No other process has a reason: UI mode and the editor load specs in one of their own,
 * also when no server runs and somebody else can have its port.
 */
const mayUseServer = env => !isListing(process.argv) && (isWorker(env) || env[MAIN_PROCESS] === String(process.pid));

const isWebSocket = ({ headers = {} }) =>
  Object.entries(headers).some(([name, value]) => /^upgrade$/i.test(name) && /^websocket$/i.test(value));

/**
 * Let this process connect to nothing but the server at *origin*, and to that one only if
 * mayUseServer() agrees. Returns a function that undoes it.
 *
 * That covers the request clients, route.fetch() and Node's own fetch(), and each step of a
 * redirect. Every configuration calls it, because a spec can already send something while
 * Playwright loads it. ask() and the gateway are exempt: they check the other server themselves.
 */
function keepProcessTo(origin, env = process.env) {
  env[MAIN_PROCESS] ??= String(process.pid);
  const own = new URL(origin);
  const isOwn = ({ host, port }) => host === own.hostname && Number(port) === Number(own.port);
  // With "Show browser" in VS Code, the browser belongs to the editor. A worker reaches it through a WebSocket at this address.
  const editor = isWorker(env) && env.PW_TEST_CONNECT_WS_ENDPOINT ? new URL(env.PW_TEST_CONNECT_WS_ENDPOINT) : undefined;
  const isEditor = target => editor !== undefined && isWebSocket(target) && isThisComputer(editor.hostname) &&
    isThisComputer(target.host ?? 'localhost') && Number(target.port) === Number(editor.port);
  const isAllowed = target => Boolean(target.path) || (mayUseServer(env) && (isOwn(target) || isEditor(target)));
  const before = net.Socket.prototype.connect;
  net.Socket.prototype.connect = function connectToOwnServer(...given) {
    // net.connect() passes its arguments on as one list.
    const [first, second] = Array.isArray(given[0]) ? given[0] : given;
    const target = typeof first === 'object' && first !== null ? first
      : Number(first) >= 0 ? { port: first, host: typeof second === 'string' ? second : undefined } : { path: first };
    if (isAllowed(target)) return connectAnywhere.apply(this, given);
    const address = `${target.host ?? 'localhost'}:${target.port}`;
    // The own address is closed to this process at the moment, but it is not another server.
    if (!isOwn(target)) refuse(address, env);
    const lookup = (name, options, callback) => callback(new Error(`Nothing was sent to ${address}: ${ONLY_OWN}.`));
    return connectAnywhere.call(this, { host: 'refused.invalid', port: 1, lookup });
  };
  return () => { net.Socket.prototype.connect = before; };
}

/**
 * Keep the browsers of this process at the server at *origin*. Returns *browserArgs*, and *stop*.
 *
 * A browser follows redirects without asking anyone here. So the arguments make it look up every
 * other address at one of two listeners of this process, which record the request and hang up.
 * One stands for this computer and records everything, also what is encrypted. The other one
 * stands for the internet, where Chrome sends requests of its own, and records only writes.
 */
async function keepBrowserTo(origin, env = process.env) {
  const own = new URL(origin);
  const listen = async isRecorded => {
    const listener = http.createServer(request => {
      if (isRecorded(request.method)) refuse(`${request.method} http://${request.headers.host}${request.url}`, env);
      request.socket.destroy();
    });
    listener.on('clientError', (error, socket) => {
      if (error.rawPacket?.length && isRecorded()) refuse('an encrypted request to this computer', env);
      socket.destroy();
    });
    await new Promise((resolve, reject) => {
      listener.once('error', reject);
      listener.listen(0, '127.0.0.1', resolve);
    });
    listener.unref();
    return listener;
  };
  const here = await listen(() => true);
  const elsewhere = await listen(method => method !== undefined && !['GET', 'HEAD'].includes(method));
  const rules = [
    // The first rule that fits counts. ::* is every address like ::1.
    `MAP ${own.host} ${own.host}`,
    ...['localhost', '*.localhost', 'localhost.', '*.localhost.', '127.*', '0.0.0.0', '::*'].map(name => `MAP ${name} 127.0.0.1:${here.address().port}`),
    `MAP * 127.0.0.1:${elsewhere.address().port}`,
  ];
  return {
    // A proxy would look the address up by itself.
    browserArgs: [`--host-resolver-rules=${rules.join(',')}`, '--no-proxy-server'],
    stop: () => {
      for (const listener of [here, elsewhere]) {
        listener.close();
        listener.closeAllConnections();
      }
    },
  };
}

// Reuse mode

/** Stop unless every spec that this command line can select may use a running server. */
function requireReadOnlySpecs(argv, { root = process.cwd(), allowed = READ_ONLY_SPECS } = {}) {
  const { createFileMatcher, forceRegExp, parseLocationArg } = require('playwright/lib/util');
  const filters = commandOperands(argv).map(argument => createFileMatcher(forceRegExp(parseLocationArg(argument).file)));
  const folder = path.join(root, 'e2e');
  const refused = fs.readdirSync(folder)
    .filter(name => /\.(?:spec|test)\.[cm]?[jt]sx?$/.test(name))
    .filter(name => !filters.length || filters.some(matches => matches(path.join(folder, name))))
    .filter(name => !allowed.includes(name));
  if (refused.length) {
    throw new Error(
      `PW_REUSE_SERVER=1 is only for specs that were proved to change nothing. Not allowed: ${refused.join(', ')}. ` +
      `Allowed: ${allowed.join(', ') || 'none'}. Unset it, and every session gets a server of its own.`
    );
  }
}

/** Whether this process belongs to a session that uses a server which is already running. */
const isReusing = (env = process.env, argv = process.argv) =>
  Boolean(env.PW_REUSE_SESSION) || (env.PW_REUSE_SERVER === '1' && !env.CI && !isListing(argv));

const REUSED = Symbol.for('hypertrophy-toolbox.reused-server');
// Only the main process may know these. They would lead a spec past the gateway.
const PRIVATE_TO_MAIN = [
  'PW_ISOLATION_TOKEN', 'PW_BASE_URL', 'PW_PORT', 'HT_PORT', 'HT_ISOLATION_RUN', 'HT_ISOLATION_TOKEN',
  'DB_FILE', 'PW_DB_PATH', 'HT_RUNTIME_DIR',
];

/**
 * Whether *folder* is where the run *runId* was created. Mirrors load_run() in utils/db_isolation.py:
 * the record also holds the identity of its folder, so a copy does not count. The server never
 * writes its refusals into a copy.
 */
function isFolderOfRun(folder, runId) {
  try {
    const record = JSON.parse(fs.readFileSync(path.join(folder, 'record.json'), 'utf8'));
    const found = fs.lstatSync(folder, { bigint: true });
    // On Windows, Node knows only the lower half of the volume number that Python records.
    const same = (bits, one, other) => BigInt.asUintN(bits, BigInt(one)) === BigInt.asUintN(bits, other);
    return record.id === runId && found.isDirectory() &&
      same(32, record.identity[0], found.dev) && same(64, record.identity[1], found.ino);
  } catch {
    return false;
  }
}

/**
 * Prepare a session that uses a running server: a new folder for its reports, and an
 * environment without the token, the address and the paths of that server.
 */
function prepareReuse(origin, { env = process.env, argv = process.argv, root = process.cwd(), allowed } = {}) {
  if (env.PW_REUSE_SESSION) return env.PW_REUSE_SESSION;
  requireReadOnlySpecs(argv, { root, allowed });
  const token = env.PW_ISOLATION_TOKEN;
  if (!token) throw new Error('PW_REUSE_SERVER=1 needs the token of the running server in PW_ISOLATION_TOKEN.');
  const serverFolder = env.HT_ISOLATION_RUN;
  if (!serverFolder) {
    throw new Error(
      "PW_REUSE_SERVER=1 needs the folder of the running server's run in HT_ISOLATION_RUN, because the server " +
      'records its refusals there. The shell that started the server has it.'
    );
  }
  if (!isFolderOfRun(serverFolder, publicId(token))) {
    throw new Error(`HT_ISOLATION_RUN is not the run that PW_ISOLATION_TOKEN belongs to, or a copy of it: ${serverFolder}`);
  }
  globalThis[REUSED] = { origin, runId: publicId(token), serverFolder: path.resolve(serverFolder) };
  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
  for (const name of PRIVATE_TO_MAIN) delete env[name];
  Object.assign(env, {
    HT_DB_ISOLATION: 'required', HT_RUN_ID: publicId(token),
    PW_REUSE_SESSION: path.join(root, 'artifacts', 'e2e', `reuse-${stamp}-${randomBytes(3).toString('hex')}`),
  });
  return env.PW_REUSE_SESSION;
}

/** The address of the gateway. The main process loads the configuration before there is one. */
function reuseURL(env = process.env) {
  if (env.PW_GATEWAY_URL) return env.PW_GATEWAY_URL;
  if (env.TEST_WORKER_INDEX !== undefined) throw new Error('This Playwright worker did not inherit the gateway of its session.');
  return 'http://127.0.0.1:1';
}

/** Headers that belong to one connection, not to the message. */
const PER_CONNECTION = ['connection', 'keep-alive', 'proxy-connection', 'te', 'trailer', 'transfer-encoding', 'upgrade'];

/**
 * Stand between the tests and the running server, and pass only GET and HEAD on.
 *
 * It never starts or looks for a server, never follows a redirect and never tells the
 * tests the server's own address. A blocked write is recorded under the test that sent it.
 * What the server was refused is in *serverFolder*, which the tests do not know. So the
 * gateway copies it into the session's own *folder*, before it passes the reply on.
 */
async function startGateway({ origin, runId, folder, serverFolder }) {
  const first = await ask(origin, { [RUN_HEADER]: runId }).catch(error => {
    throw new Error(`There is no running server to reuse at ${origin}, and none is started: ${error.message}`);
  });
  const processId = first.headers[PROCESS_HEADER.toLowerCase()];
  if (first.status !== 200 || first.headers[RUN_HEADER.toLowerCase()] !== runId || !processId) {
    throw new Error(
      `The server at ${origin} is not reused: it did not name the run that belongs to PW_ISOLATION_TOKEN ` +
      `(status ${first.status}). Its run may have ended.`
    );
  }
  const refusedToServer = watchFailures(serverFolder);
  const earlier = recordedFailures(serverFolder);
  if (earlier.length) {
    throw new Error(
      `The server at ${origin} is not reused: its run already recorded a refusal. Start it in a new run.\n${describe(earlier)}`
    );
  }
  const copyRefusals = () => {
    // The server does not know the test, so run-guard.ts charges this to every test that runs now.
    for (const item of refusedToServer()) recordFailure(folder, { ...item, test: '' });
  };

  const block = (request, reason) => recordFailure(folder, {
    operation: BLOCKED, path: `${request.method} ${request.url}`, reason, test: request.headers[TEST_HEADER.toLowerCase()],
  });
  // The gateway belongs to this session. Without the ID, a blocked write would look like another server's reply.
  const answer = (response, status, message) => {
    response.writeHead(status, { 'content-type': 'text/plain', connection: 'close', [RUN_HEADER]: runId });
    response.end(`${message}\n`);
  };

  let url;
  const gateway = http.createServer((request, response) => {
    request.resume();
    const overrides = Object.keys(request.headers).filter(name => /^x-(?:http-)?method(?:-override)?$/.test(name));
    const hasBody = 'transfer-encoding' in request.headers || Number(request.headers['content-length'] ?? 0) > 0;
    const problem = !['GET', 'HEAD'].includes(request.method) ? 'only GET and HEAD are passed on'
      : overrides.length ? `${overrides[0]} can turn it into another method`
        : hasBody ? 'it carries data'
          : !request.url.startsWith('/') ? 'it names another server' : undefined;
    if (problem) {
      block(request, problem);
      answer(response, 405, `Not sent to the reused server: ${problem}.`);
      return;
    }

    const headers = { ...request.headers, [RUN_HEADER.toLowerCase()]: runId };
    for (const name of [...PER_CONNECTION, TEST_HEADER.toLowerCase()]) delete headers[name];
    const target = new URL(origin);
    const forward = attempt => {
      if (response.destroyed) return;
      const upstream = http.request({
        host: target.hostname, port: target.port, method: request.method, path: request.url, headers, createConnection,
      }, reply => {
        copyRefusals();
        const refuse = reason => {
          reply.destroy();
          recordFailure(folder, { operation: SERVER_LOST, path: request.url, reason });
          answer(response, 502, `Not passed on: ${reason}.`);
        };
        if (reply.headers[RUN_HEADER.toLowerCase()] !== runId || reply.headers[PROCESS_HEADER.toLowerCase()] !== processId) {
          refuse('another server answered');
          return;
        }
        const passed = { ...reply.headers };
        for (const name of PER_CONNECTION) delete passed[name];
        if (passed.location) {
          // Not new URL(request.url, origin): a path can begin with two slashes, like the name of a server.
          const leads = URL.parse(passed.location, new URL(`${origin}${request.url}`));
          if (![origin, url].includes(leads?.origin)) {
            refuse(LEADS_AWAY);
            return;
          }
          // Always a full address, because //host/ and other spellings without a scheme name a server too.
          passed.location = `${url}${leads.pathname}${leads.search}${leads.hash}`;
        }
        response.writeHead(reply.statusCode, passed);
        reply.pipe(response);
        reply.once('error', () => response.destroy());
      });
      upstream.once('error', error => {
        if (response.headersSent || response.destroyed) response.destroy();
        // Windows sometimes has no free port for a connection. Reading twice changes nothing.
        else if (attempt < 3) setTimeout(forward, 500, attempt + 1);
        else answer(response, 502, `The reused server did not answer: ${error.message}`);
      });
      response.once('close', () => upstream.destroy());
      upstream.end();
    };
    forward(1);
  });
  for (const event of ['upgrade', 'connect']) {
    gateway.on(event, (request, socket) => {
      block(request, 'only GET and HEAD are passed on');
      socket.destroy();
    });
  }
  await new Promise((resolve, reject) => {
    gateway.once('error', reject);
    gateway.listen(0, '127.0.0.1', resolve);
  });
  url = `http://127.0.0.1:${gateway.address().port}`;
  return {
    url,
    close: async () => {
      await new Promise(resolve => {
        gateway.close(() => resolve());
        gateway.closeAllConnections();
      });
      copyRefusals();
    },
  };
}

// The start and the end of a session

/** Check the server before any test starts. Returns the function that checks the finished session. */
async function startSession(origin, env = process.env) {
  const reused = env.PW_REUSE_SESSION ? globalThis[REUSED] : undefined;
  const folder = sessionFolder(env);
  let gateway;
  env[MAIN_PROCESS] = 'checked';
  if (env.PW_REUSE_SESSION) {
    gateway = await startGateway({ ...reused, folder });
    // Workers read the configuration again, and it takes the address from here.
    env.PW_GATEWAY_URL = gateway.url;
  } else {
    await requireOwnServer(origin, env);
  }
  return async () => {
    // Nobody checks the replies to a page, so the server could have changed or ended during the last test.
    try {
      if (!recordedFailures(folder).length) await requireOwnServer(gateway?.url ?? origin, env);
    } finally {
      await gateway?.close();
    }
    const failures = recordedFailures(folder);
    if (failures.length) {
      throw new Error(`This run cannot pass. It recorded ${failures.length} refused operation(s):\n${describe(failures)}`);
    }
  };
}

module.exports = {
  READ_ONLY_SPECS, RUN_HEADER, TEST_HEADER, checkReplies, isReusing, keepBrowserTo, keepProcessTo, prepareReuse, recordedFailures,
  requireLocalOrigin, requireOwnServer, requireReadOnlySpecs, reuseURL, sessionFolder, startGateway, startSession,
  watchFailures,
};
