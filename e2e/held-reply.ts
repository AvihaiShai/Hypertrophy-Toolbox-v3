/**
 * Settlement signal for one held API reply.
 *
 * A route handler that holds a reply fulfils it with `reply.headers(...)`,
 * which adds one response header carrying a token unique to that reply. The
 * page-side probe wraps `window.fetch`. When a response carries the header, the
 * probe wraps that Response object's body readers and reports the token through
 * an exposed binding once the body read has settled. `consumed()` waits for
 * that report, then makes one page round trip. By then the promise
 * continuations the application chained to the body read have run, so the test
 * can inspect the UI.
 *
 * The token travels on the response, never on the request: Volume Splitter
 * disables the fetch wrapper's default headers, so its requests carry no ID.
 * The fetch wrapper reads the body on both its success and its HTTP-error path,
 * so one report covers both. Nothing here uses timers or animation frames, so
 * the signal also works while `page.clock` is paused.
 */
import type { Page } from '@playwright/test';

const HEADER = 'x-e2e-held-reply';
const BINDING = '__e2eHeldReplyConsumed';

type Arrivals = Map<string, () => void>;
const probes = new WeakMap<Page, Promise<Arrivals>>();
let issued = 0;

function installProbe({ header, binding }: { header: string; binding: string }) {
  const global = window as unknown as Record<string, unknown>;
  const installed = '__e2eHeldReplyProbe';
  if (global[installed]) return;
  Object.defineProperty(global, installed, { value: true });
  const nativeFetch = window.fetch;
  window.fetch = (...args: Parameters<typeof fetch>) => nativeFetch.apply(window, args).then(response => {
    const token = response.headers.get(header);
    if (token === null) return response;
    let reported = false;
    const report = () => {
      if (reported) return;
      reported = true;
      (global[binding] as (token: string) => Promise<unknown>)(token).catch(() => undefined);
    };
    const readers = response as unknown as Record<string, unknown>;
    for (const name of ['arrayBuffer', 'blob', 'bytes', 'formData', 'json', 'text']) {
      const read = readers[name];
      if (typeof read !== 'function') continue;
      Object.defineProperty(response, name, {
        configurable: true,
        value: (...readArgs: unknown[]) => (read.apply(response, readArgs) as Promise<unknown>).then(
          value => { report(); return value; },
          error => { report(); throw error; },
        ),
      });
    }
    return response;
  });
}

function probe(page: Page): Promise<Arrivals> {
  let arrivals = probes.get(page);
  if (!arrivals) {
    arrivals = (async () => {
      const waiting: Arrivals = new Map();
      await page.exposeBinding(BINDING, (_source, token: string) => waiting.get(token)?.());
      const options = { header: HEADER, binding: BINDING };
      await page.addInitScript(installProbe, options);
      await page.evaluate(installProbe, options);
      return waiting;
    })();
    probes.set(page, arrivals);
  }
  return arrivals;
}

/**
 * Create the signal before the request it will hold is issued: the probe must
 * already wrap `window.fetch` when the application calls it.
 */
export async function heldReply(page: Page) {
  const arrivals = await probe(page);
  const token = `reply-${++issued}`;
  const arrived = new Promise<void>(resolve => arrivals.set(token, resolve));
  return {
    /** Headers for fulfilling the held reply: `base` plus this reply's token. */
    headers: (base: Record<string, string> = {}) => ({ ...base, [HEADER]: token }),
    /** Resolves once the page has read this reply's body and its continuations have run. */
    consumed: async () => {
      await arrived;
      await page.evaluate(() => undefined);
    },
  };
}
