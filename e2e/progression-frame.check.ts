import { expect, ROUTES, test } from './strict-fixtures';
import {
  expectFrameRun, expectNoThemedUiSelectors, fontsLoaded, installFrameSettings,
  openFramePass, readFrame, readStylesheets, sharedChecks, THEMES, writeMetrics,
} from './frame-check';
import type { FramePass, FrameRead } from './frame-check';
import {
  addGoal, CONTROL_GOALS, FATIGUE_SETTINGS, goalRows, goalsPanel, removeGoals,
  GOAL_HEADERS, selectExercise, SIX_SUGGESTION_TYPES,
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
    unexpectedTextSizes: [...main.querySelectorAll('*')].flatMap(node => {
      if (!node.getClientRects().length ||
          !Array.from(node.childNodes).some(child => child.nodeType === Node.TEXT_NODE && child.textContent?.trim())) return [];
      const style = getComputedStyle(node);
      if (style.fontFamily.includes('Font Awesome') ||
          [12, 14, 16, 18, 20, 24].includes(Math.round(parseFloat(style.fontSize) * 2) / 2)) return [];
      return [{ tag: node.tagName, classes: node.getAttribute('class'), size: style.fontSize, text: node.textContent?.trim() }];
    }),
  };
}

type Entry = FramePass & FrameRead & ReturnType<typeof measureProgression> & { populated: boolean };

test('ordinary Progression frame on populated and empty pages', async ({ page, baseURL }) => {
  const run = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  const entries: Entry[] = [];
  const checks: { name: string; passed: boolean }[] = [];
  const tableOverflow = new Set<boolean>();
  const passes: FramePass[] = [];
  // 2560 is the widest uncapped frame and 3440 a capped one (#848: the cap is 2560 px).
  for (const width of [320, 360, 390, 767, 768, 1440, 2560, 3440]) {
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
    const layout = await goalsPanel(page).evaluate((panel, { cards, labels }) => {
      const region = panel.querySelector<HTMLElement>('[role="region"]');
      const hint = panel.querySelector('#currentGoalsScrollHint');
      const painted = (node: Element | null) => !!node &&
        node.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && node.getClientRects().length > 0;
      const fitsX = (inner: DOMRect, outer: { left: number; right: number }) =>
        inner.left >= outer.left - 0.5 && inner.right <= outer.right + 0.5;
      const overflow = !!region && region.scrollWidth > region.clientWidth + 1;
      const hintMatches = !!region && !!hint && painted(hint) === overflow &&
        region.getAttribute('aria-describedby') === (overflow ? hint.id : null) &&
        (!overflow || hint.textContent?.trim() === 'Scroll sideways to see all goal columns.');
      const rows = Array.from(panel.querySelectorAll<HTMLTableRowElement>('tbody tr:has(.delete-goal)'));
      const paintedLabels = rows.every(row =>
        row.cells.length === labels.length && Array.from(row.cells).every((cell, i) => {
          const label = labels[i];
          const explicit = Array.from(cell.children).find(child => child.textContent?.trim() === label && painted(child));
          if (explicit) return getComputedStyle(explicit).fontSize === '12px';
          const pseudo = getComputedStyle(cell, '::before');
          return painted(cell) && pseudo.content.replace(/^["'](.*)["']$/, '$1') === label &&
            pseudo.fontSize === '12px' && pseudo.display !== 'none' && pseudo.visibility === 'visible' &&
            parseFloat(pseudo.opacity) > 0 && !/[,/]\s*0(?:\.0+)?\s*\)$/.test(pseudo.color);
        }));
      const actions = rows.map(row => [...row.querySelectorAll('td[data-label="Actions"] button')]);
      const actionNames = actions.every(buttons => buttons.map(button => button.textContent?.trim()).join('/') === 'Complete/Remove');
      const cardTargets = cards && actionNames && actions.every((buttons, row) => buttons.every(button => {
        const zoom = button.currentCSSZoom;
        const minimum = Math.floor(44 * zoom * 64) / 64;
        const box = button.getBoundingClientRect();
        const card = rows[row].getBoundingClientRect();
        return painted(button) && box.width >= minimum && box.height >= minimum && fitsX(box, card) &&
          fitsX(box, { left: 0, right: document.documentElement.clientWidth }) &&
          box.top >= card.top - 0.5 && box.bottom <= card.bottom + 0.5;
      }));

      let finalColumn = false;
      if (region && !cards && rows.length) {
        const originalScroll = region.scrollLeft;
        region.scrollTo({ left: region.scrollWidth, behavior: 'instant' });
        const outer = region.getBoundingClientRect();
        const header = region.querySelector('thead th:last-child');
        if (header && painted(header) && header.textContent?.trim() === 'Actions') {
          const headerBox = header.getBoundingClientRect();
          finalColumn = fitsX(headerBox, outer) && actionNames && rows.every((row, index) => {
            const cell = row.cells[row.cells.length - 1].getBoundingClientRect();
            return Math.abs(cell.left - headerBox.left) <= 1 && Math.abs(cell.right - headerBox.right) <= 1 &&
              actions[index].every(button => painted(button) && fitsX(button.getBoundingClientRect(), outer));
          });
        }
        region.scrollTo({ left: originalScroll, behavior: 'instant' });
      }
      return { hintMatches, paintedLabels, cardTargets, finalColumn, overflow };
    }, { cards: pass.width < 768, labels: GOAL_HEADERS });
    record('conditional table hint and accessible description', layout.hintMatches && (!layout.overflow || populated && pass.width >= 768));
    if (populated && pass.width < 768) {
      record('phone goals visibly paint all seven 12px labels', layout.paintedLabels);
      record('Complete and Remove fit their goal cards with 44px targets', layout.cardTargets);
    }
    if (populated && pass.width >= 768) {
      record('final Actions header and row controls fit at the table end', layout.finalColumn);
      tableOverflow.add(layout.overflow);
    }
    if (pass.scale === 6) {
      record('title font size and line height', pass.width < 768
        ? read.title === 20 && read.titleHeight === '28px'
        : read.title === 24 && read.titleHeight === '32px');
    }
    if (pass.width === 2560) {
      record('uncapped 2560 px frame', read.frame.every((value, i) => value === [0, 2560, 0][i]));
      record('32 px gutters at the cap width', read.edges.every(pair => pair.every(edge => edge === 32)));
    }
    if (pass.width === 3440) {
      record('centered 2560 px frame', read.frame.every((value, i) => value === [440, 2560, 440][i]));
      record('capped inner gutters', read.edges.every(pair => pair.every(edge => edge === 472)));
    }
  }

  for (const pass of passes) await measure(pass, true);
  const ids = await goalRows(page).locator('.delete-goal').evaluateAll(buttons =>
    buttons.map(button => Number(button.getAttribute('data-goal-id'))));
  await removeGoals(request, ids);
  for (const pass of passes) await measure(pass, false);

  // The capped 3440 pass has wider side margins by design, so only C1 leaves it out.
  const { C1 } = sharedChecks(entries.filter(entry => entry.width !== 3440));
  const common = { ...sharedChecks(entries), C1 };
  checks.push({ name: 'populated fixture covers both fitting and overflowing tables', passed: tableOverflow.size === 2 });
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
