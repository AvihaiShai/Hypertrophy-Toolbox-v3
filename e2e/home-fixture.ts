// Shared Home navigation, Bootstrap Erase and viewport checks.
import type { Locator, Page, Request, Route } from '@playwright/test';
import { API_ENDPOINTS, expect, ROUTES, waitForPageReady } from './strict-fixtures';

export const eraseTrigger = (page: Page) => page.locator('#eraseDataBtn');
export const eraseModal = (page: Page) => page.locator('#eraseDataModal');
export const confirmErase = (page: Page) => page.locator('#confirmEraseBtn');
export const eraseBanner = (page: Page) => page.locator('#welcome > [data-testid="auto-backup-banner"]');
export const cancelErase = (page: Page) => eraseModal(page).getByRole('button', { name: 'Cancel', exact: true });
export const closeErase = (page: Page) => eraseModal(page).getByRole('button', { name: 'Close', exact: true });
export const erasePending = (page: Page) => eraseModal(page).getByRole('status').filter({ hasText: 'Erasing data…' });
export const erasePanel = (page: Page) => page.locator('#welcome').getByRole('region', { name: 'Data Management', exact: true });
export const eraseReceipt = (page: Page) => erasePanel(page).getByRole('group', { name: 'Your data was erased.', exact: true });
export const eraseUnknown = (page: Page) => erasePanel(page).getByText(
  'The app could not confirm whether your data was erased. Check your workout plan, logs or recovery backups before trying again.',
  { exact: true },
);
export const ERASE_REFUSAL = 'The erase request was rejected. Your data was not erased by this request.';
export const ERASE_UNSENT = 'The erase request could not be sent.';
export const NO_BACKUP = 'No backup file was reported.';
export const RECOVERY_DIRECTIONS = 'Restoring this backup requires manually replacing the SQLite file.';

export const ERASE_CONFIRMATION = { confirm: 'ERASE_ALL_DATA' };
export const ERASE_MESSAGE = 'All data has been erased and tables reinitialized successfully.';
export const TEST_SNAPSHOT = 'database_20261129_125959.db';

function isMainDocumentRequest(page: Page, request: Request) {
  // History state writes emit framenavigated without requesting a document.
  return request.isNavigationRequest() && request.resourceType() === 'document' && request.frame() === page.mainFrame();
}

export function trackDocuments(page: Page) {
  const loads: string[] = [];
  page.on('request', request => { if (isMainDocumentRequest(page, request)) loads.push(request.url()); });
  return loads;
}

export const nextDocument = (page: Page, timeout?: number) => page.waitForEvent('request', {
  predicate: request => isMainDocumentRequest(page, request), timeout,
});

export function documentBoot(page: Page) {
  return page.evaluate(() => ({
    url: location.href,
    timeOrigin: performance.timeOrigin,
    type: (performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined)?.type,
  }));
}

export async function verifyReload(page: Page, before: Awaited<ReturnType<typeof documentBoot>>, requested: Promise<Request>) {
  const request = await requested;
  expect(request.method()).toBe('GET');
  expect(request.url()).toBe(before.url);
  const response = await request.response();
  expect(response?.ok(), 'the main document reload receives a successful response').toBe(true);
  await page.waitForFunction(timeOrigin => performance.timeOrigin !== timeOrigin, before.timeOrigin);
  await page.waitForLoadState('domcontentloaded');
  const after = await documentBoot(page);
  expect(after.timeOrigin, 'reload starts a new document boot').not.toBe(before.timeOrigin);
  expect(after, 'the app can read a genuine document reload from native navigation timing').toMatchObject({
    url: before.url, type: 'reload',
  });
  return after;
}

export const eraseSuccess = (filename: string | null) => ({
  ok: true,
  status: 'success',
  message: ERASE_MESSAGE,
  data: { auto_backup: filename === null ? null : { filename } },
});

export const eraseError = (code: string, message: string) => ({
  ok: false, status: 'error', message, error: { code, message, requestId: 'erase-e2e-response' },
});

export function isEraseEndpoint(url: URL, baseURL: string) {
  return url.href === new URL('/erase-data', baseURL).href;
}

export function verifyEraseRequest(request: Request) {
  expect(request.method()).toBe('POST');
  expect(request.headers()['content-type']).toBe('application/json');
  expect(request.postDataJSON()).toEqual(ERASE_CONFIRMATION);
}

export async function mockErase(page: Page, baseURL: string, respond: (route: Route, index: number) => Promise<void>) {
  const requests: Request[] = [];
  await page.route(url => isEraseEndpoint(url, baseURL), async route => {
    requests.push(route.request());
    await respond(route, requests.length - 1);
  });
  return requests;
}

export function holdGate() {
  let release!: () => void;
  const wait = new Promise<void>(resolve => { release = resolve; });
  return { release, wait };
}

export async function loadHome(page: Page, baseURL: string, width: number, height: number, theme: 'light' | 'dark') {
  const scale = width < 390 ? 8 : 6;
  await page.setViewportSize({ width, height });
  await page.context().addCookies([{ name: 'ui-scale-level', value: String(scale), url: baseURL }]);
  await page.addInitScript(({ theme, scale }) => {
    localStorage.setItem('darkMode', String(theme === 'dark'));
    localStorage.setItem('ui-scale-level', String(scale));
  }, { theme, scale });
  await page.goto(ROUTES.HOME);
  await waitForPageReady(page);
  await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
  await expect(page.locator('html')).toHaveAttribute('data-scale', String(scale));
}

export async function eraseModalTransition(page: Page, event: 'shown' | 'hidden', act: () => Promise<void>) {
  const modal = eraseModal(page);
  const witness = 'data-test-erase-' + event;
  await modal.evaluate((element, { event, witness }) => {
    element.removeAttribute(witness);
    element.addEventListener(`${event}.bs.modal`, () => element.setAttribute(witness, 'true'), { once: true });
  }, { event, witness });
  await act();
  await expect(modal, `Bootstrap emitted ${event}.bs.modal`).toHaveAttribute(witness, 'true');
}

export async function openErase(page: Page) {
  await eraseModalTransition(page, 'shown', () => eraseTrigger(page).click());
  await expect(page.getByRole('dialog', { name: 'Confirm Data Erasure' })).toBeVisible();
}

export async function clickEraseBackdrop(page: Page) {
  const target = await eraseModal(page).evaluate(modal => {
    // Bootstrap handles outside clicks on the modal root, above the backdrop.
    for (const x of [4, innerWidth - 4]) {
      for (const y of [4, innerHeight / 2, innerHeight - 4]) {
        if (document.elementFromPoint(x, y) === modal) return { x, y };
      }
    }
    return null;
  });
  expect(target, 'an actual pointer click can reach the backdrop outside the dialog').not.toBeNull();
  await page.mouse.click(target!.x, target!.y);
}

// Check before Playwright can scroll in response to a click or focus assertion.
export function readViewportArea(target: Locator) {
  return target.evaluate(element => {
    const box = element.getBoundingClientRect();
    const navBottom = document.querySelector('#navbar')?.getBoundingClientRect().bottom ?? 0;
    const fragments = [...element.getClientRects()].map(rect => ({
      left: Math.max(0, rect.left), right: Math.min(innerWidth, rect.right),
      top: Math.max(navBottom, rect.top), bottom: Math.min(innerHeight, rect.bottom),
    })).filter(rect => rect.right > rect.left && rect.bottom > rect.top);
    const exposed = fragments.length > 0;
    const unobscured = exposed && fragments.every(rect =>
      element.contains(document.elementFromPoint((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2)));
    const textFragments = [];
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (!node.textContent?.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      textFragments.push(...[...range.getClientRects()].map(rect => ({
        left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom,
      })));
    }
    return {
      left: box.left, right: box.right, top: box.top, bottom: box.bottom,
      width: box.width, height: box.height, viewportWidth: innerWidth, viewportHeight: innerHeight, navBottom,
      exposed, unobscured, textFragments, scrollY,
    };
  });
}

export function readDialogGeometry(page: Page) {
  return eraseModal(page).evaluate(modal => {
    const shell = modal.querySelector('.modal-content')!;
    const body = modal.querySelector('.modal-body')!;
    const bounds = (node: Element) => {
      const { x, y, top, right, bottom, left, width, height } = node.getBoundingClientRect();
      return { x, y, top, right, bottom, left, width, height };
    };
    const targets = [...modal.querySelectorAll('button, [role="status"]')]
      .filter(node => node.getClientRects().length)
      .map(node => {
        const box = bounds(node);
        const points = [[box.x + box.width / 2, box.y + box.height / 2], [box.left + 3, box.y + box.height / 2],
          [box.right - 3, box.y + box.height / 2], [box.x + box.width / 2, box.top + 3],
          [box.x + box.width / 2, box.bottom - 3]];
        return {
          name: node.getAttribute('aria-label') || node.textContent?.trim(),
          disabled: node.matches(':disabled, [aria-disabled="true"]'),
          box,
          hit: points.every(([x, y]) => node.contains(document.elementFromPoint(x, y))),
        };
      });
    return {
      viewport: { width: innerWidth, height: innerHeight }, shell: bounds(shell),
      body: { ...bounds(body), overflow: getComputedStyle(body).overflowY, client: body.clientHeight,
        scroll: body.scrollHeight, scrollTop: body.scrollTop },
      targets,
    };
  });
}

export function expectDialogTargets(measured: Awaited<ReturnType<typeof readDialogGeometry>>) {
  const { shell, targets, viewport } = measured;
  expect.soft(shell.left, 'the open dialog clears the left viewport edge').toBeGreaterThanOrEqual(0);
  expect.soft(shell.right, 'the open dialog clears the right viewport edge').toBeLessThanOrEqual(viewport.width + 1);
  expect.soft(shell.top, 'the open dialog header is inside the viewport').toBeGreaterThanOrEqual(-1);
  expect.soft(shell.bottom, 'the open dialog footer is inside the viewport').toBeLessThanOrEqual(viewport.height + 1);
  for (const target of targets) {
    const name = target.name ?? 'visible control';
    if (!target.disabled) {
      expect.soft(target.hit, `${name} has five unobscured hit positions before test interaction`).toBe(true);
    }
    if (viewport.width < 768 && name !== 'Erasing data…') {
      expect.soft(target.box.width, `${name} touch width`).toBeGreaterThanOrEqual(43.5);
      expect.soft(target.box.height, `${name} touch height`).toBeGreaterThanOrEqual(43.5);
    }
  }
}


export const HOME_TITLE = 'Welcome - Hypertrophy Toolbox';
export const HOME_H1 = 'Hypertrophy Toolbox';
export const HOME_SECTIONS = ['Core Features', 'Quick Start', 'Science-Based Training', 'Data Management'];
export const HOME_FEATURES = [
  { key: 'ai', name: 'Volume Recommendations', action: 'Try Volume Splitter', href: ROUTES.VOLUME_SPLITTER, nav: 'nav-volume-splitter', glyph: 'f1de' },
  { key: 'effective-sets', name: 'Effective Sets', action: 'View Summary', href: ROUTES.WEEKLY_SUMMARY, nav: 'nav-weekly-summary', glyph: 'f784' },
  { key: 'backup', name: 'Backup Center', action: 'Manage Programs', href: ROUTES.BACKUP, nav: 'nav-backup', glyph: 'f07c' },
  { key: 'planning', name: 'Workout Planning', action: 'Plan Workout', href: ROUTES.WORKOUT_PLAN, nav: 'nav-workout-plan', glyph: 'f0ae' },
  { key: 'analytics', name: 'Progress Analytics', action: 'View Analytics', href: ROUTES.WEEKLY_SUMMARY, nav: 'nav-weekly-summary', glyph: 'f784' },
  { key: 'log', name: 'Workout Log', action: 'Log Workout', href: ROUTES.WORKOUT_LOG, nav: 'nav-workout-log', glyph: 'f518' },
  { key: 'generator', name: 'Auto Starter Plan Generator', action: 'Generate Plan', href: ROUTES.WORKOUT_PLAN, nav: 'nav-workout-plan', glyph: 'f0ae' },
  { key: 'patterns', name: 'Pattern Coverage Analysis', action: 'Open Weekly Summary', href: ROUTES.WEEKLY_SUMMARY, nav: 'nav-weekly-summary', glyph: 'f784' },
  { key: 'supersets', name: 'Supersets', action: 'Create Supersets', href: ROUTES.WORKOUT_PLAN, nav: 'nav-workout-plan', glyph: 'f0ae' },
  { key: 'progression', name: 'Double Progression', action: 'View Progressions', href: ROUTES.PROGRESSION, nav: 'nav-progression-plan', glyph: 'f3bf' },
] as const;
export const HOME_QUICK_START = ['Plan Volume', 'Build Routine', 'Track Progress'];
export const HOME_SCIENCE = [
  'Volume Landmarks', 'Effective Sets', 'Progressive Overload', 'Recovery Optimization', 'Example Rep Ranges', 'Weekly Volume',
];
export const HOME_LINKS = [
  ['Start Planning', ROUTES.WORKOUT_PLAN],
  ['Volume Calculator', ROUTES.VOLUME_SPLITTER],
  ...HOME_FEATURES.map(feature => [feature.action, feature.href]),
  ['Open Splitter', ROUTES.VOLUME_SPLITTER],
  ['Create Plan', ROUTES.WORKOUT_PLAN],
  ['Start Logging', ROUTES.WORKOUT_LOG],
];

export const welcome = (page: Page) => page.locator('#welcome[data-page="welcome"]');

type PatternResponse = {
  ok: boolean;
  status: string;
  data: { total: Record<string, number>; sets_per_routine: Record<string, number>; ideal_sets_range: { min: number; max: number } };
};

export async function followHomeWeekly(page: Page, fixture?: 'empty' | 'populated') {
  const action = welcome(page).locator('[data-feature="patterns"]').getByRole('link');
  await expect(action).toHaveCount(1);
  await expect.soft(action).toHaveText('Open Weekly Summary', { timeout: 1000 });
  await expect(action).toHaveAttribute('href', ROUTES.WEEKLY_SUMMARY);
  const received = page.waitForResponse(resp =>
    new URL(resp.url()).pathname === API_ENDPOINTS.PATTERN_COVERAGE && resp.request().method() === 'GET');
  await action.click();
  const destination = new URL(page.url());
  expect({ path: destination.pathname, fragment: destination.hash }).toEqual({ path: ROUTES.WEEKLY_SUMMARY, fragment: '' });
  const response = await received;
  expect(response.status()).toBe(200);
  const result: PatternResponse = await response.json();
  expect(result).toMatchObject({ ok: true, status: 'success', data: {
    ideal_sets_range: { min: expect.any(Number), max: expect.any(Number) },
  } });

  const routines = Object.entries(result.data.sets_per_routine);
  const patterns = Object.keys(result.data.total);
  const report = page.locator('#pattern-coverage-container');
  if (fixture === 'empty') expect({ routines, patterns }).toEqual({ routines: [], patterns: [] });
  if (fixture === 'populated') expect(routines.length).toBeGreaterThan(0);
  const routineHeading = { name: 'Sets per Routine', exact: true };
  if (routines.length) {
    await expect(report.getByRole('heading', { name: 'Total Sets by Movement Pattern' })).toBeVisible();
    await expect(report.getByRole('heading', routineHeading)).toBeVisible();
    const rows = report.locator('section').filter({ has: page.getByRole('heading', routineHeading) }).getByRole('listitem');
    await expect(rows).toHaveCount(routines.length);
    expect(await rows.evaluateAll(items => items.map(item => ({ name: item.firstChild?.textContent?.trim(),
      sets: item.querySelector('b')?.textContent?.trim() }))), 'each rendered routine has its exact reported set count')
      .toEqual(routines.map(([name, count]) => ({ name: name.trim() ? name : 'Unassigned (no routine name)', sets: `${count} sets` })));
  } else {
    expect(patterns).toEqual([]);
    await expect(report).toHaveText('No exercises in your workout plan yet. Add exercises to see pattern coverage analysis.');
  }

  const heading = page.getByRole('heading', { name: 'Movement Pattern Coverage', level: 2 });
  await expect(heading).toHaveAttribute('id', 'pattern-heading');
  await heading.evaluate(node => node.scrollIntoView({ block: 'center', behavior: 'instant' }));
  await expect.poll(async () => {
    const area = await readViewportArea(heading);
    return area.top >= area.navBottom && area.bottom <= area.viewportHeight && area.unobscured;
  }, { message: 'ordinary scrolling reaches the Weekly report below the fixed navbar' }).toBe(true);
  return { state: routines.length ? 'populated' : 'empty', routineCount: routines.length, patternCount: patterns.length };
}
