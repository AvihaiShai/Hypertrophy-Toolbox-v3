import { expect, ROUTES, test } from './strict-fixtures';
import {
  expectFrameRun, expectNoThemedUiSelectors, fontsLoaded, installFrameSettings,
  openFramePass, readFrame, readStylesheets, sharedChecks, THEMES, writeMetrics,
} from './frame-check';
import type { FramePass, FrameRead } from './frame-check';
import {
  addGoal, CONTROL_GOALS, FATIGUE_SETTINGS, goalRows, goalsPanel, removeGoals,
  selectExercise, SIX_SUGGESTION_TYPES,
} from './progression-fixture';
import { BENCH, planPost } from './workout-plan-fixture';

const surfaces = {
  header: '.ui-page-header, .page-header',
  panels: '.exercise-selector, #suggestionsContainer, .current-goals',
};

function measureProgression(main: Element) {
  const title = main.querySelector('h1')!;
  const frameNode = main.matches('.ui-page-frame') ? main : main.querySelector('.ui-page-frame, .progression-plan-container')!;
  const frame = frameNode.getBoundingClientRect();
  const nav = document.getElementById('nav-progression-plan')!;
  const paintedGlyph = (icon: Element | null) => {
    if (!icon) return false;
    const rect = icon.getBoundingClientRect();
    const style = getComputedStyle(icon, '::before');
    return rect.width > 0 && rect.height > 0 && style.fontFamily.includes('Font Awesome') &&
      !['""', "''", 'none', 'normal', ''].includes(style.content) &&
      document.fonts.check(style.fontWeight + ' ' + style.fontSize + ' ' + style.fontFamily, style.content.slice(1, -1));
  };
  return {
    frame: [frame.left, frame.width, document.documentElement.clientWidth - frame.right],
    titleHeight: getComputedStyle(title).lineHeight,
    activeNav: nav.getAttribute('aria-current'),
    bodyOverflow: document.body.scrollWidth - document.documentElement.clientWidth,
    brandGlyph: paintedGlyph(document.querySelector('#nav-brand [data-nav-icon]')),
    progressGlyph: nav.getBoundingClientRect().width > 0 ? paintedGlyph(nav.querySelector('[data-nav-icon]')) : null,
    goalGlyphs: [...main.querySelectorAll('.complete-goal, .delete-goal')].map(button =>
      paintedGlyph(button.querySelector('i'))),
  };
}

type Entry = FramePass & FrameRead & ReturnType<typeof measureProgression> & { populated: boolean };

test('ordinary Progression frame on populated and empty pages', async ({ page, baseURL }) => {
  const run = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  const entries: Entry[] = [];
  const checks: { name: string; passed: boolean }[] = [];
  const passes: FramePass[] = [];
  for (const width of [320, 360, 390, 767, 768, 1440, 2160]) {
    const scales = width < 390 ? [8] : [390, 768, 1440].includes(width) ? [6, 8] : [6];
    for (const scale of scales) for (const theme of THEMES) passes.push({ width, scale, theme });
  }
  const request = page.request;
  // The frame launcher starts from the committed visual fixture's three goals.
  for (const goal of CONTROL_GOALS.slice(3)) await addGoal(request, goal);
  await planPost(request, FATIGUE_SETTINGS, { enabled: true, context_source: 'both', context_period: 'this_week' });

  async function measure(pass: FramePass, populated: boolean) {
    await openFramePass(page, run.baseURL, ROUTES.PROGRESSION, pass);
    await fontsLoaded(page);
    const label = `${pass.width}/${pass.scale}/${pass.theme} ${populated ? 'selected' : 'empty'}`;
    const record = (name: string, passed: boolean) => checks.push({ name: `${label} ${name}`, passed });
    const headings = ['Select Exercise to Progress', 'Current Goals'];
    if (populated) {
      const payload = await selectExercise(page, BENCH);
      expect(payload.data.map(item => item.type)).toEqual(SIX_SUGGESTION_TYPES);
      expect(payload.fatigue_context?.headline, 'real optional fatigue advice').toBeTruthy();
      const advisory = page.locator('[data-fatigue-context]');
      await expect(advisory).toContainText(payload.fatigue_context!.headline!);
      await expect(advisory).toContainText('This does not change your suggestion.');
      await expect(goalRows(page)).toHaveCount(5);
      await expect(goalsPanel(page).getByText('In Progress', { exact: true })).toHaveCount(5);
      headings.push('Progression Suggestions');
    } else {
      await expect(goalRows(page)).toHaveCount(0);
      record('factual empty panel', await goalsPanel(page).getByText('No current goals.', { exact: true }).isVisible());
    }
    await expect(page.getByRole('heading', { name: 'Progression Plan', level: 1 })).toBeVisible();
    for (const name of headings) record(`${name} h2`, await page.getByRole('heading', { name, level: 2, exact: true }).isVisible());

    // Read from the live navbar lower edge before scrolling to any targets.
    await expect(page.locator('#navbar')).not.toHaveClass(/\bnb-compact\b/);
    const read = await readFrame(page, surfaces, measureProgression);
    entries.push({ ...pass, ...read, populated });
    record('expected header and panels', read.edges.length === (populated ? 4 : 3));
    record('body fits viewport', read.bodyOverflow <= 0);
    record('current navigation and loaded glyphs', read.activeNav === 'page' && read.brandGlyph &&
      read.progressGlyph !== false && read.goalGlyphs.length === (populated ? 10 : 0) && read.goalGlyphs.every(Boolean));
    if (pass.scale === 6) {
      record('title font size and line height', pass.width < 768
        ? read.title === 20 && read.titleHeight === '28px'
        : read.title === 24 && read.titleHeight === '32px');
    }
    if (pass.width === 2160) {
      record('centered 1800 px frame', read.frame.every((value, i) => value === [180, 1800, 180][i]));
      record('capped inner gutters', read.edges.every(pair => pair.every(edge => edge === 212)));
    }
  }

  for (const pass of passes) await measure(pass, true);
  const ids = await goalRows(page).locator('.delete-goal').evaluateAll(buttons =>
    buttons.map(button => Number(button.getAttribute('data-goal-id'))));
  await removeGoals(request, ids);
  for (const pass of passes) await measure(pass, false);

  const common = sharedChecks(entries.filter(entry => entry.width !== 2160));
  writeMetrics(run.run, [...entries, { common, checks }]);
  expectNoThemedUiSelectors(readStylesheets(run.source));
  if (run.control) {
    expect(common.C1, 'the shipping control still has the legacy frame').toBe(false);
    expect(checks.filter(check => !check.passed && check.name.endsWith('factual empty panel'))).not.toHaveLength(0);
  } else {
    for (const [name, passed] of Object.entries(common)) expect.soft(passed, name).toBe(true);
    expect(checks.filter(check => !check.passed)).toEqual([]);
  }
});
