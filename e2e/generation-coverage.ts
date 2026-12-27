/** Observe actual page traffic, including dynamic endpoints and requests intercepted by a spec. */
import type { BrowserContext, Frame } from '@playwright/test';

const header = 'x-ht-generation';
const readOnlyPosts = new Set([
  '/filter_exercises', '/get_exercise_suggestions', '/get_current_value', '/session_summary',
  '/api/routine_review', '/api/calculate_volume', '/api/export_volume_excel',
  '/export_summary', '/export_large_dataset',
]);

export function observeGeneration(context: BrowserContext, origin: string) {
  const documents = new WeakMap<Frame, string>();
  const failures: string[] = [];
  const popupChecks: Promise<void>[] = [];
  context.on('response', response => {
    if (!response.request().isNavigationRequest() || new URL(response.url()).origin !== origin) return;
    // Background reads, including the GET / recheck, cannot update the expected value.
    try {
      documents.set(response.frame(), response.headers()[header]);
    } catch (error) {
      // A popup can receive its initial document before Playwright creates its frame.
      if (!(error instanceof Error && error.message.includes('Frame for this navigation request is not available'))) {
        throw error;
      }
    }
  });
  context.on('request', request => {
    const method = request.method();
    if (['GET', 'HEAD', 'OPTIONS'].includes(method)) return;
    const url = new URL(request.url());
    if (url.origin !== origin || url.pathname.startsWith('/static/')) return;
    if (method === 'POST') {
      if (readOnlyPosts.has(url.pathname)) return;
      if (url.pathname === '/generate_starter_plan' && request.postDataJSON()?.persist === false) return;
    }
    const actual = request.headers()[header];
    const fail = () => { failures.push(`${method} ${url.pathname} did not send its document's X-HT-Generation`); };
    if (!actual) return fail();
    const frame = request.frame();
    if (documents.has(frame)) {
      if (actual !== documents.get(frame)) fail();
    } else {
      popupChecks.push(frame.evaluate(() => document.querySelector<HTMLMetaElement>('meta[name="ht-generation"]')?.content)
        .then(expected => { if (actual !== expected) fail(); }, fail));
    }
  });
  return async () => {
    await Promise.all(popupChecks);
    if (failures.length) throw new Error(failures.join('\n'));
  };
}
