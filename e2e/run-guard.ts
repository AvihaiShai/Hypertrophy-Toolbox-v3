/**
 * The base of every `test` in this folder: no test talks to a server other than the
 * one of its own isolation run (#1031).
 *
 * - Each worker starts closed. It checks the server before its first `beforeAll`
 *   and again before each test. After one wrong answer every remaining test
 *   fails here, before it sends anything.
 * - Each reply to `request`, `page.request` or a client that a spec creates must name
 *   the run, also when the client reports an error instead of that reply.
 * - Neither this process nor its browser can reach another server, whatever address a
 *   test, a page or a redirect names. An attempt fails the test.
 * - A request or database operation that was refused during the test fails it, even if
 *   the spec ignores the reply.
 *
 * The reserved port and the run check in the server protect a write in the middle of a
 * test. See `scripts/run_server.py` and `RunCheck` in `utils/db_isolation.py`.
 */
import path from 'path';
import { installGenerationClient } from './generation-client';
import { observeGeneration } from './generation-coverage';
import { test as base } from '@playwright/test';
import {
  READ_ONLY_SPECS, TEST_HEADER, checkReplies, isReusing, keepBrowserTo, openWorker, requireOwnServer, sessionFolder,
  watchFailures,
} from '../scripts/run-identity.cjs';

const originOf = (baseURL: string | undefined) => new URL(baseURL ?? '').origin;

export const runGuard = base.extend<{ requestOwner: string; ownServer: void }, { onlyOwnServer: string[]; ownReplies: void }>({
  /** The arguments that keep a browser at the server of this run. */
  onlyOwnServer: [async ({}, use, workerInfo) => {
    const origin = originOf(workerInfo.project.use.baseURL);
    const release = await openWorker(origin);
    try {
      const { browserArgs, stop } = await keepBrowserTo(origin);
      await use(browserArgs).finally(stop);
    } finally {
      release();
    }
  }, { scope: 'worker', auto: true }],

  // A spec that sets launchOptions itself would lose them. tests/test_static_replay_contracts.py forbids it.
  launchOptions: [async ({ launchOptions, onlyOwnServer }, use) => {
    await use({ ...launchOptions, args: [...(launchOptions.args ?? []), ...onlyOwnServer] });
  }, { scope: 'worker' }],

  ownReplies: [async ({ playwright, onlyOwnServer }, use, workerInfo) => {
    const origin = originOf(workerInfo.project.use.baseURL);
    const client = await playwright.request.newContext();
    const restore = checkReplies(client, origin);
    await client.dispose();
    await use();
    restore();
  }, { scope: 'worker', auto: true }],

  /** Names this attempt of this test, so that a blocked request is charged to its sender. */
  requestOwner: async ({}, use, testInfo) => {
    await use(`${testInfo.testId}.${testInfo.repeatEachIndex}.${testInfo.retry}`);
  },

  // Only the gateway of a reused server needs the sender. Every other request stays as it is.
  extraHTTPHeaders: async ({ extraHTTPHeaders, requestOwner }, use) => {
    await use(isReusing() ? { ...extraHTTPHeaders, [TEST_HEADER]: requestOwner } : extraHTTPHeaders);
  },

  ownServer: [async ({ requestOwner }, use, testInfo) => {
    const file = path.basename(testInfo.file);
    if (isReusing() && !READ_ONLY_SPECS.includes(file)) {
      throw new Error(`${file} is not proved to be read-only, so it may not use a running server.`);
    }
    await requireOwnServer(originOf(testInfo.project.use.baseURL));
    const newFailures = watchFailures(sessionFolder());
    await use();
    const refused = newFailures()
      // The gateway names the sender of a write. A server does not know it, so every test that ran at that moment fails.
      .filter(item => !isReusing() || !item.test || item.test === requestOwner);
    if (refused.length) {
      throw new Error(`Refused during this test:\n${refused.map(item => `${item.operation}: ${item.path} (${item.reason})`).join('\n')}`);
    }
  }, { auto: true }],
});

// App tests also exercise generation handling. The isolation tests use runGuard
// alone for stand-in servers whose synthetic pages deliberately POST arbitrary data.
export const test = runGuard.extend({
  request: async ({ request, baseURL }, use) => {
    installGenerationClient(request, originOf(baseURL));
    await use(request);
  },

  context: async ({ context, baseURL }, use) => {
    const origin = originOf(baseURL);
    installGenerationClient(context.request, origin);
    const checkWrites = observeGeneration(context, origin);
    await use(context);
    await checkWrites();
  },
});
