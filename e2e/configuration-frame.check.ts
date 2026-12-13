import {
  type FramePass, type FrameRead, expectFrameRun, expectNoThemedUiSelectors, fontsLoaded, freezeMotion,
  gutter, installFrameSettings, openFramePass, readFrame, readStylesheets, sharedChecks, THEMES, writeMetrics,
} from './frame-check';
import { expect, ROUTES, test } from './strict-fixtures';

const FRAME = { header: '[data-visual-header]', panels: '[data-section="general"], #configuration > .configuration-grid' };

function geometry(main: Element) {
  const rect = (selector: string) => main.querySelector(selector)!.getBoundingClientRect();
  const general = rect('[data-section="general"]');
  const week = rect('#profile-week-start');
  const units = rect('#profile-measurement-system');
  const learning = rect('.profile-calibration');
  const fatigue = rect('.profile-fatigue-context');
  const fields = [...main.querySelectorAll('select, label, legend, button, a, [data-setting-status]')];
  return {
    generalFirst: general.bottom <= learning.top && general.bottom <= fatigue.top,
    sideBySide: week.right <= units.left && Math.abs(week.top - units.top) <= 1 &&
      learning.right <= fatigue.left && Math.abs(learning.top - fatigue.top) <= 1,
    stacked: week.bottom <= units.top && learning.bottom <= fatigue.top,
    contained: fields.filter(el => el.getClientRects().length > 0).every(el => {
      const box = el.getBoundingClientRect();
      const panel = el.closest('.profile-panel')!.getBoundingClientRect();
      return box.left >= panel.left - 1 && box.right <= panel.right + 1 && el.scrollWidth <= el.clientWidth + 1;
    }),
  };
}

test('Configuration keeps all four groups and the fatigue readout in the frame', async ({ page, baseURL }) => {
  const run = await expectFrameRun(page, baseURL);
  await installFrameSettings(page);
  const entries: Array<FramePass & FrameRead> = [];
  const failures: string[] = [];
  for (const theme of THEMES) {
    for (const scale of [6, 8]) {
      for (const width of [320, 375, 767, 768, 1359, 1360, 1440, 1535, 1536, 2560]) {
        const pass = { theme, scale, width };
        await openFramePass(page, run.baseURL, ROUTES.CONFIGURATION, pass);
        await freezeMotion(page);
        await fontsLoaded(page);
        await expect(page.locator('[data-fatigue-context-text]')).toHaveText(/^(On|Off) — fatigue context/);
        const reading = await readFrame(page, FRAME, geometry);
        entries.push({ ...pass, ...reading });
        const zoom = scale === 8 ? 1.2 : 1;
        const key = [width, scale, theme].join('/');
        if (reading.edges.length !== 3 || reading.edges.some(pair => pair.some(edge =>
          Math.abs(edge / zoom - gutter(width)) > 1))) failures.push(key + ' gutters');
        if (!reading.contained || !reading.generalFirst) failures.push(key + ' containment');
        if (!(width < 768 ? reading.stacked : reading.sideBySide)) failures.push(key + ' layout');
      }
    }
  }
  const common = sharedChecks(entries);
  writeMetrics(run.run, [...entries, { common, failures }]);
  expectNoThemedUiSelectors(readStylesheets(run.source));
  if (run.control) {
    expect(failures).toContain('1440/6/light layout');
    return;
  }
  expect.soft(common).toEqual({ C1: true, C2: true, C3: true, C4: true, C5: true });
  expect(failures).toEqual([]);
});
