import {
  type FramePass, type FrameRead, expectFrameRun, expectNoThemedUiSelectors, fontsLoaded, freezeMotion,
  gutter, installFrameSettings, openFramePass, readFrame, readStylesheets, sharedChecks, THEMES,
  writeMetrics,
} from './frame-check';
import { LONG_EXERCISE, PROFILE_LIFT_SAVE, serveProfileDashboard } from './profile-view-fixture';
import { expect, ROUTES, test } from './strict-fixtures';

const FRAME = {
  header: '[data-visual-header]',
  panels: '[data-section="onboarding"], .profile-overview-grid, .user-profile-layout',
};
// 2560 px at scale 6 is the widest uncapped frame (#848); C1 to C5 judge it like the rest.
const PASSES: FramePass[] = THEMES.flatMap(theme => [
  ...[390, 767, 768, 1359, 1360, 1440, 2560].map(width => ({ width, scale: 6, theme })),
  ...[320, 360, 390].map(width => ({ width, scale: 8, theme })),
]);

function measureProfile(main: Element) {
  const section = (name: string) => main.querySelector(`[data-section="${name}"]`)!;
  const round = (value: number) => Math.round(value * 2) / 2;
  const bounds = (node: Element) => {
    const { top, right, bottom, left, width, height } = node.getBoundingClientRect();
    return {
      top: round(top), right: round(right), bottom: round(bottom), left: round(left),
      width: round(width), height: round(height),
    };
  };
  const panels = Object.fromEntries([
    'profile insights', 'muscle coverage', 'demographics', 'reference lifts',
    'reference lifts anterior', 'reference lifts posterior', 'rep preferences',
    'learned calibration', 'fatigue context',
  ].map(name => [name, bounds(section(name))]));
  const {
    'profile insights': insights, 'muscle coverage': map, demographics,
    'reference lifts': lifts, 'reference lifts anterior': anterior,
    'reference lifts posterior': posterior, 'rep preferences': preferences,
    'learned calibration': calibration, 'fatigue context': fatigue,
  } = panels;
  type Box = ReturnType<typeof bounds>;
  const above = (upper: Box, lower: Box) => upper.bottom <= lower.top + 1;
  const aligned = (first: Box, second: Box) => Math.abs(first.left - second.left) <= 1 &&
    Math.abs(first.right - second.right) <= 1;
  const beside = (left: Box, right: Box) => left.right <= right.left + 1 &&
    Math.abs(left.top - right.top) <= 1;
  const within = (inner: Box, outer: Box) => inner.width > 0 && inner.height > 0 &&
    inner.left >= outer.left - 1 && inner.right <= outer.right + 1;
  const childrenFit = (name: string) => {
    const parent = section(name);
    return [...parent.querySelectorAll('input:not([type="radio"]):not([type="checkbox"]), select, button, [role="region"]')]
      .filter(control => control.getClientRects().length &&
        !control.closest('table') && getComputedStyle(control).visibility === 'visible')
      .every(control => within(bounds(control), panels[name]));
  };
  const overview = bounds(main.querySelector('.profile-overview-grid')!);
  const workspace = bounds(main.querySelector('.user-profile-layout')!);
  const rowEnvelope = {
    ...calibration, left: Math.min(calibration.left, fatigue.left),
    right: Math.max(calibration.right, fatigue.right),
  };
  const ordinaryControls = [...main.querySelectorAll('.collapse-toggle, [data-bodymap-side]')];
  const targets = ordinaryControls.map(node => {
    const { width, height } = node.getBoundingClientRect();
    return Math.round(100 * Math.min(width, height) / node.currentCSSZoom) / 100;
  });
  const stripedSwatch = section('muscle coverage').querySelector('.profile-bodymap-legend .state-cross_muscle');
  const fallback = section('muscle coverage').querySelector('[data-canonical-muscles="chest"].state-cross_muscle');
  const fillUsesPattern = (node: Element | null) => {
    if (!node) return false;
    const pattern = /url\(["']?[^#)]*#([^"')]+)/.exec(getComputedStyle(node).fill);
    return !!(pattern && node.closest('svg')?.querySelector(`pattern[id="${pattern[1]}"]`)?.children.length);
  };
  return {
    panels, workspace, overview,
    targets,
    patternedFallback: {
      swatch: !!stripedSwatch && [...stripedSwatch.querySelectorAll('rect, path, use')].some(fillUsesPattern),
      region: fillUsesPattern(fallback),
    },
    overviewStack: above(insights, map) && aligned(insights, map),
    overviewSplit: beside(insights, map),
    mobile: [demographics, lifts, preferences, calibration, fatigue].every((panel, index, ordered) =>
      index === 0 || (above(ordered[index - 1], panel) && aligned(ordered[0], panel))),
    tablet: beside(demographics, lifts) && above(demographics, preferences) &&
      aligned(demographics, preferences) && lifts.right > preferences.right &&
      lifts.bottom >= preferences.bottom - 1 && above(preferences, calibration) &&
      above(lifts, fatigue) && beside(calibration, fatigue),
    desktop: beside(demographics, preferences) && above(demographics, lifts) &&
      above(preferences, lifts) && aligned(workspace, lifts) && above(lifts, calibration) &&
      beside(calibration, fatigue),
    liftsStack: above(anterior, posterior) && aligned(anterior, posterior),
    liftsSplit: beside(anterior, posterior),
    contained: [insights, map].every(panel => within(panel, overview)) &&
      [demographics, lifts, preferences, calibration, fatigue].every(panel => within(panel, workspace)) &&
      [anterior, posterior].every(panel => within(panel, lifts)) && aligned(workspace, rowEnvelope) &&
      Object.keys(panels).every(childrenFit),
  };
}

test('Profile follows shared frame and split-panel geometry at each breakpoint', async ({ page, baseURL }) => {
  const run = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  await serveProfileDashboard(page);
  expect((await page.request.post(PROFILE_LIFT_SAVE, { data: [
    { lift_key: 'barbell_bench_press', weight_kg: null, reps: null },
    { lift_key: 'dumbbell_bench_press', weight_kg: 30, reps: 8 },
  ] })).ok()).toBe(true);
  const entries: Array<FramePass & FrameRead> = [];
  const failures: string[] = [];
  for (const pass of PASSES) {
    await openFramePass(page, run.baseURL, ROUTES.USER_PROFILE, pass);
    await freezeMotion(page);
    const profile = page.getByTestId('user-profile-page');
    await expect(profile.getByText(LONG_EXERCISE, { exact: true })).toBeVisible();
    await expect(profile.locator('[data-bodymap-pane="front"] svg')).toBeVisible();
    await expect(profile.locator('[data-sr-muscle="Chest"]')).toHaveAttribute('data-sr-state', 'cross_muscle');
    await fontsLoaded(page);
    await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));

    const reading = await readFrame(page, FRAME, measureProfile);
    entries.push({ ...pass, ...reading });
    const record = (condition: boolean, message: string) => {
      if (!condition) failures.push(`${pass.width}/${pass.scale}/${pass.theme} ${message}`);
    };
    const phone = pass.width < 768;
    const wide = pass.width >= 1360;
    record(reading.edges.length === 4, 'all outer frame edges measured');
    const zoom = pass.scale === 8 ? 1.2 : 1;
    record(reading.edges.every(edges => edges.every(edge => Math.abs(edge / zoom - gutter(pass.width)) <= 1)),
      'outer frame gutters');
    record(wide ? reading.overviewSplit : reading.overviewStack, 'overview panel positions');
    record(phone ? reading.mobile : wide ? reading.desktop : reading.tablet, 'setup and review panel positions');
    record(wide ? reading.liftsSplit : reading.liftsStack, 'Anterior and Posterior positions');
    record(reading.contained, 'split panels and controls fit their frames');
    record(reading.targets.length === 11 && reading.targets.every(size => size >= (phone ? 43.98 : 23.98)),
      'disclosures and map sides have appropriate hit areas');
    record(reading.patternedFallback.swatch && reading.patternedFallback.region, 'fallback legend and region are striped');
    const table = profile.getByRole('table').filter({ has: page.getByRole('columnheader', { name: 'Action' }) });
    record(await table.count() === (phone ? 0 : 1), 'only the active learned presentation is exposed');

    if (pass.scale === 8) {
      const wrapped = await profile.getByText(LONG_EXERCISE, { exact: true }).evaluate(node => {
        const text = document.createRange();
        text.selectNodeContents(node);
        const lines = new Set(Array.from(text.getClientRects(), rect => Math.round(rect.top)));
        return lines.size > 1 && Array.from(text.getClientRects()).every(rect => rect.right <= innerWidth + 1);
      });
      record(wrapped, 'long exercise wraps and fits');
      record(await profile.locator('[data-promote-exercise="Barbell Bench Press"]').evaluate(node => {
        const box = node.getBoundingClientRect();
        return Math.min(box.width, box.height) / node.currentCSSZoom >= 43.98;
      }), 'promotion has a 44 px phone target');
    }
  }

  const common = sharedChecks(entries);
  writeMetrics(run.run, [...entries, { common, failures }]);
  expectNoThemedUiSelectors(readStylesheets(run.source));
  if (run.control) {
    expect(common.C1, 'the original gutters differ').toBe(false);
    expect(failures).toEqual(expect.arrayContaining([
      '767/6/light only the active learned presentation is exposed',
      '1359/6/light setup and review panel positions',
      '1359/6/light Anterior and Posterior positions',
      '390/6/light fallback legend and region are striped',
    ]));
    return;
  }
  expect.soft(common).toEqual({ C1: true, C2: true, C3: true, C4: true, C5: true });
  expect(failures).toEqual([]);
});
