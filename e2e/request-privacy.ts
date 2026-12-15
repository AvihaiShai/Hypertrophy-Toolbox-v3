/** Checks that request URLs and console lines carry no routine name (#888). */
import type { ConsoleMessage, Page } from '@playwright/test';

/** Whether a URL (or a console line) carries a name in any form a URL could: raw, encoded or decoded. */
export function carriesRoutine(text: string, names: string[], tokens: string[]) {
  let decoded = text;
  try {
    decoded = decodeURIComponent(text.replace(/\+/g, ' '));
  } catch {
    // Text that does not decode is checked as it is.
  }
  const haystacks = [text, decoded].map(value => value.toLowerCase());
  const forms = names.flatMap(name => [
    name, encodeURIComponent(name), encodeURI(name), name.replace(/ /g, '+'), encodeURIComponent(name).replace(/%20/g, '+'),
  ]);
  return [...forms, ...tokens].some(form => haystacks.some(haystack => haystack.includes(form.toLowerCase())));
}

export type ConsoleLine = { text: string; urls: string[] };

/**
 * Every console message, with the `url` field of each object argument.
 * Only the text and the `url` fields are kept; error objects are not inspected.
 */
export function collectConsoleUrls(page: Page) {
  const lines: Promise<ConsoleLine>[] = [];
  const onConsole = (message: ConsoleMessage) => {
    lines.push((async () => {
      const urls: string[] = [];
      for (const arg of message.args()) {
        const value: unknown = await arg.jsonValue().catch(() => undefined);
        const url = value && typeof value === 'object' ? (value as { url?: unknown }).url : undefined;
        if (typeof url === 'string') urls.push(url);
      }
      return { text: message.text(), urls };
    })());
  };
  page.on('console', onConsole);
  return async () => {
    page.off('console', onConsole);
    return (await Promise.all(lines)).filter(line => line.urls.length > 0 || /\burl: \//.test(line.text));
  };
}
