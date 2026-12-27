/** Pin only Playwright's *direct* API clients. Never set browser headers or modify route.fetch(). */
import type { APIRequestContext } from '@playwright/test';

type Fetch = APIRequestContext['fetch'];
interface Client {
  raw: Fetch;
  generation?: Promise<string>;
}

const clients = new WeakMap<APIRequestContext, Client>();
const header = 'x-ht-generation';

async function identify(raw: Fetch): Promise<string> {
  const page = await raw('/', { headers: { 'Cache-Control': 'no-store' } });
  const value = page.headers()[header];
  if (!page.ok() || !/^[0-9a-f]{32}$/.test(value ?? '')) {
    throw new Error('GET / did not provide a database generation');
  }
  return value;
}

export function installGenerationClient(request: APIRequestContext, origin: string): void {
  const client: Client = { raw: request.fetch.bind(request) };
  clients.set(request, client);
  // Playwright's get/post/patch/delete methods delegate to this instance's fetch.
  // Pin *before* the first direct read too, and share the lookup across concurrent calls.
  request.fetch = async (target, options = {}) => {
    const url = typeof target === 'string' ? target : target.url();
    if (new URL(url, origin).origin !== origin) return client.raw(target, options);
    const pinned = await (client.generation ??= identify(client.raw));
    const method = options.method ?? (typeof target === 'string' ? 'GET' : target.method());
    if (['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase())) {
      return client.raw(target, options);
    }
    const headers = new Headers(options.headers ?? (typeof target === 'string' ? {} : target.headers()));
    headers.set(header, pinned);
    return client.raw(target, { ...options, headers: Object.fromEntries(headers) });
  };
}

/** Only for deliberate fresh setup after erase. A read, failure or retry never renews a client. */
export async function renewGeneration(request: APIRequestContext): Promise<void> {
  const client = clients.get(request)!;
  client.generation = identify(client.raw);
  await client.generation;
}

/** Negative cases pass their exact headers through the normal isolation checks. */
export function rawFetch(request: APIRequestContext, ...args: Parameters<Fetch>) {
  return clients.get(request)!.raw(...args);
}
