import { expect, type Locator, type Page } from '@playwright/test';
import { ROUTES } from './fixtures';
import { post } from './profile-state-fixture';

export const WEEK_START = '/api/user_profile/week_start';
export const WEEK_LABELS = {
  monday: 'This week (Mon–Sun)', sunday: 'This week (Sun–Sat)', saturday: 'This week (Sat–Fri)',
};
type Start = keyof typeof WEEK_LABELS;
export const weekChoice = (page: Page) => page.getByRole('combobox', { name: 'First day of the week' });

/** Keep the real preference scoped to the scenario, even when an assertion fails. */
export async function withWeekStart(page: Page, start: Start, run: () => Promise<void>) {
  await page.goto(ROUTES.CONFIGURATION);
  const original = await weekChoice(page).inputValue();
  try {
    expect(await post(page.request, WEEK_START, { week_start: start }))
      .toEqual({ week_start: start, period_label: WEEK_LABELS[start] });
    await run();
  } finally {
    await post(page.request, WEEK_START, { week_start: original });
  }
}

/** The painted date must sit below the right weekday, even if the headings rotate independently. */
export async function expectCalendar(calendar: Locator, start: Start, isoDate: string) {
  const labels = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const first = { monday: 1, sunday: 0, saturday: 6 }[start];
  const headers = calendar.locator('.flatpickr-weekday');
  const ordered = [...labels.slice(first), ...labels.slice(0, first)];
  await expect(headers).toHaveText(ordered);
  const selected = calendar.locator('.flatpickr-day.selected');
  const date = new Date(isoDate + 'T00:00:00Z');
  await expect(selected).toHaveAttribute('aria-label', date.toLocaleDateString('en-US', {
    dateStyle: 'long', timeZone: 'UTC',
  }));
  const heading = headers.nth(ordered.indexOf(labels[date.getUTCDay()]));
  const [box, day] = await Promise.all([heading.boundingBox(), selected.boundingBox()]);
  expect(box).toBeTruthy();
  expect(day).toBeTruthy();
  const center = day!.x + day!.width / 2;
  expect(center).toBeGreaterThan(box!.x);
  expect(center).toBeLessThan(box!.x + box!.width);
}
