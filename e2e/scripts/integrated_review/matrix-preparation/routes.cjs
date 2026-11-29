const assert = require('node:assert/strict');
const { expect } = require('@playwright/test');
const { settleOrdinary } = require('../../ordinary-browser.cjs');
const { controlWitness } = require('./witnesses.cjs');

const ROUTINE = 'GYM - Full Body - Workout A';
const GOALS = ['Barbell Bench Press', 'Barbell Squat', 'Barbell Deadlift'];
const SNAPSHOTS = ['2026-01-06', '2026-02-03', '2026-03-03'];
const BACKUP = 'Long name for a program snapshot with strength and hypertrophy blocks';
const EMPTY_BACKUP = 'Frame check empty Auto snapshot';
const control = (name, selector, options = {}) => ({ name, selector, ...options });
const fa = (selector, code) => ({ selector, code });
const svg = (selector, shape) => ({ selector, shape });

const focus = async (_page, target) => {
  await expect(target).toBeFocused();
  return { focused: true };
};

function reveal(selector, dismiss = false, verify) {
  return {
    async beforeActivation(page) {
      await expect(page.locator(selector)).toBeHidden();
      return { hidden: selector };
    },
    async activate(page, target) {
      const revealed = page.locator(selector);
      await expect(revealed).toBeVisible();
      const state = verify ? await verify(page, target) : null;
      if (dismiss) {
        await settleOrdinary(page);
        await page.keyboard.press('Escape');
        await expect(revealed).toBeHidden();
        await expect(target).toBeFocused();
      }
      return { revealed: selector, dismissedByEscape: dismiss, state };
    },
  };
}

async function exactTextRows(page, selector, field, values) {
  const rows = page.locator(selector);
  await expect(rows).toHaveCount(values.length);
  const seen = (await rows.locator(field).allTextContents()).map(text => text.trim()).sort();
  assert.deepEqual(seen, [...values].sort());
  await expect(rows.first()).toBeVisible();
  return seen;
}

function waitForResponse(page, route, method = 'GET', xhr = false) {
  return page.waitForResponse(response => new URL(response.url()).pathname === route
    && response.request().method() === method
    && (!xhr || response.request().headers()['x-requested-with'] === 'XMLHttpRequest'));
}

async function getData(response) {
  assert.equal(response.status(), 200, response.url());
  const envelope = await response.json();
  assert.equal(envelope.ok, true, response.url());
  return envelope.data;
}

function summary(route, title, weekly) {
  const prefix = weekly ? 'weekly' : 'session';
  const table = `#${prefix}-summary-table`;
  return {
    route, title, header: '.summary-page > .ui-page-header',
    panels: ['.fatigue-badge', '[aria-labelledby="volume-heading"]', '[aria-labelledby="category-heading"]',
      '[aria-labelledby="isolated-heading"]', ...(weekly ? ['#pattern-coverage-section'] : [])],
    controls: [
      control('Export workout data', '[data-testid="export-excel-btn"]'),
      control('Muscle Contribution Mode', '#contribution-mode'),
      control('Details', '.summary-definitions > summary', reveal('.summary-definitions[open] #volume-formula')),
    ],
    glyphs: [fa('[data-testid="export-excel-btn"] .fa-file-excel', 'f1c3'),
      fa('.fatigue-badge__info-btn .fa-info-circle', 'f05a')],
    observe: page => [waitForResponse(page, route, 'GET', true),
      ...(weekly ? [waitForResponse(page, '/api/pattern_coverage')] : [])],
    async ready(page, requests) {
      const data = await getData(await requests[0]);
      const population = data[`${prefix}_summary`];
      assert.ok(population.length && data.categories.length && data.isolated_muscles.length);
      const expectedMuscles = population.map(item => item.muscle_group).sort();
      const muscleRows = page.locator(`${table} tr:has(td[data-label="Muscle Group"])`);
      await expect(muscleRows).toHaveCount(expectedMuscles.length);
      assert.deepEqual((await muscleRows.locator('td[data-label="Muscle Group"]')
        .evaluateAll(cells => cells.map(cell => cell.dataset.rawValue))).sort(), expectedMuscles);
      await expect(page.locator('#categories-table-body tr:has(td[data-label="Category"])')).toHaveCount(data.categories.length);
      await expect(page.locator('tr:has(td[data-label="Isolated Muscle"])')).toHaveCount(data.isolated_muscles.length);
      if (weekly) {
        const coverage = await getData(await requests[1]);
        assert.ok(Object.keys(coverage.total).length);
        await expect(page.locator('#pattern-coverage-container')).toContainText(/Total Sets by Movement Pattern/i);
      } else {
        const warnings = page.locator(`${table} [data-warning]`);
        await expect(warnings).toHaveCount(expectedMuscles.length);
        assert.ok((await warnings.evaluateAll(nodes => nodes.map(node => node.dataset.warning)))
          .some(warning => ['ok', 'borderline', 'excessive'].includes(warning)), 'expected actual logged-session data');
      }
      return { muscles: expectedMuscles, categories: data.categories.length, isolated: data.isolated_muscles.length };
    },
  };
}

const homeTiles = {
  ai: ['f1de', '/volume_splitter'], 'effective-sets': ['f784', '/weekly_summary'], backup: ['f07c', '/backup'],
  planning: ['f0ae', '/workout_plan'], analytics: ['f784', '/weekly_summary'], log: ['f518', '/workout_log'],
  generator: ['f0ae', '/workout_plan'], patterns: ['f784', '/weekly_summary'], supersets: ['f0ae', '/workout_plan'],
  progression: ['f3bf', '/progression'],
};

const routes = [
  {
    route: '/', title: 'Hypertrophy Toolbox', browserTitle: 'Welcome - Hypertrophy Toolbox',
    header: '#welcome .welcome-container > :has(#hero-heading)',
    panels: ['#welcome .welcome-container > section:not(:has(#hero-heading))'], panelCounts: [4],
    controls: [
      control('Start Planning', '#welcome a.ui-btn[href="/workout_plan"]', { reach: 'initial' }),
      control('Erase All Data', '#eraseDataBtn', reveal('#eraseDataModal.show', true)),
      control('Yaakov Avihai Shai', '.home-credit a', { reach: 'initial' }),
    ],
    glyphs: [fa('#welcome .ui-btn[href="/workout_plan"] .fa-tasks', 'f0ae'),
      ...Object.entries(homeTiles).map(([key, [code]]) => fa(`[data-feature="${key}"] h3 i`, code))],
    async ready(page) {
      const welcome = page.locator('#welcome');
      const tiles = welcome.locator('[data-feature]');
      await expect(tiles).toHaveCount(10);
      await expect(welcome.locator('a[href^="/"]')).toHaveCount(15);
      await expect(welcome.getByRole('link', { name: 'Start Planning', exact: true })).toHaveAttribute('href', '/workout_plan');
      await expect(welcome.locator('.home-credit')).toContainText('Yaakov Avihai Shai');
      for (const [key, [, href]] of Object.entries(homeTiles)) {
        const tile = welcome.locator(`[data-feature="${key}"]`);
        await expect(tile).toBeVisible();
        await expect(tile.getByRole('link')).toHaveAttribute('href', href);
      }
      return { tiles: Object.keys(homeTiles), workflowLinks: 15 };
    },
  },
  {
    route: '/workout_plan', title: 'Workout Plan', header: '#workout header:has(h1)',
    panels: ['#workout section[aria-labelledby="workout-plan-table-heading"]', '#workout .ui-panel:has(#add_exercise_btn)'],
    controls: [
      control('Export to Workout Log', '#export-to-log-btn'),
      control('More', '#more-btn', reveal('#more-menu', true)),
      control('Volume targets', '#vpToggle'),
      control('All routines', '#tab-all', { label: /^All\b/ }),
      control('Filters', '#filters-toggle'),
      control('Add exercise to workout plan', '#add_exercise_btn'),
      control('Link Superset (no rows selected)', '#link-superset-btn', { expected: 'hidden-disabled' }),
    ],
    glyphs: [fa('#more-btn .fa-chevron-down', 'f078'), fa('#vpToggle .fa-chart-bar', 'f080')],
    async ready(page) {
      await expect(page.locator('#workout')).toHaveAttribute('data-plan-state', 'populated');
      await expect(page.locator('#routine-tabs [aria-selected="true"]')).toHaveAttribute('data-routine', ROUTINE);
      await expect(page.locator('#tab-all')).toHaveAttribute('aria-selected', 'false');
      await expect(page.locator('#filters-toggle')).toHaveAttribute('aria-expanded', 'false');
      await expect(page.locator('#filters-form')).toBeHidden();
      const rows = page.locator('#workout_plan_table_body tr:has(td.exercise-cell)');
      await expect(rows.filter({ visible: true })).toHaveCount(6);
      await expect(rows.first()).toContainText('Barbell Bench Press');
      return { routine: ROUTINE, exercises: 6 };
    },
  },
  {
    route: '/workout_log', title: 'Workout Log', header: '.ui-page-header',
    panels: ['.workout-log-frame > [role="region"]'],
    controls: [
      control('Import Current Workout Plan', '#import-from-plan-btn'),
      control('Clear Log', '#clear-log-btn', reveal('#clearLogModal.show', true)),
    ],
    glyphs: [fa('.log-improved.fa-arrow-up', 'f062')],
    async ready(page) {
      const records = page.locator('#workout-log-table tr[data-log-id]');
      await expect(records.filter({ visible: true })).toHaveCount(7);
      await expect(records.filter({ hasText: 'Cable Standing Single Arm Internally Rotated Incline Chest Fly' })).toHaveCount(1);
      await expect(records.locator('.progression-indicator').filter({ visible: true }).first()).toBeVisible();
      const desktop = await page.evaluate(() => matchMedia('(min-width: 1360px)').matches);
      await expect(page.locator(desktop ? '.log-sort' : '.log-details').first()).toBeVisible();
      return { logs: 7, presentation: desktop ? 'table' : 'cards' };
    },
  },
  summary('/weekly_summary', 'Plan Volume Summary', true),
  summary('/session_summary', 'Session Summary', false),
  {
    route: '/fatigue', target: '/fatigue?period=this_session', title: 'Fatigue meter', browserTitle: 'Fatigue · Hypertrophy Toolbox',
    header: '.fatigue-page__header', panels: ['[data-testid="fatigue-sfr-row"]', '[data-heatmap-panel]', '[data-testid="fatigue-bars"]'],
    controls: [
      control('Period', '#fatigue-period'),
      control('Planned', 'button[data-heatmap-channel="planned"]'),
      control('Logged', 'button[data-heatmap-channel="logged"]',
        reveal('[data-heatmap-panel][data-heatmap-channel="logged"] [data-heatmap-figure="front"] svg')),
    ],
    glyphs: [svg('[data-heatmap-figure="front"] svg', '.muscle-region[data-heatmap-band]:not([data-heatmap-band=""])')],
    async ready(page) {
      await expect(page.getByTestId('fatigue-page')).toHaveAttribute('data-heatmap-state', 'ready');
      await expect(page.locator('#fatigue-period')).toHaveValue('this_session');
      await expect(page.locator('[data-heatmap-panel]')).toHaveAttribute('data-heatmap-channel', 'planned');
      await expect(page.locator('[data-heatmap-figure] svg')).toHaveCount(2);
      const embedded = JSON.parse(await page.locator('#fatigue-heatmap-data').textContent());
      assert.ok(embedded.some(row => row.planned) && embedded.some(row => row.logged));
      const bars = page.getByTestId('fatigue-muscle-bar');
      await expect(bars).toHaveCount(embedded.length);
      await expect(bars.locator('[role="meter"]').first()).toBeVisible();
      return { muscleBars: embedded.length, period: 'this_session' };
    },
  },
  {
    route: '/progression', title: 'Progression Plan', header: '.ui-page-header',
    panels: ['.exercise-selector', '#suggestionsContainer', '.current-goals'],
    controls: [
      control('Select Exercise to Progress', '#exerciseSelect'),
      control('Complete', '.complete-goal', { row: '.current-goals tbody tr', record: GOALS[0] }),
      control('Remove', '.delete-goal', { row: '.current-goals tbody tr', record: GOALS[0],
        ...reveal('#deleteGoalModal.show', true, async (page, trigger) => {
          const subject = page.locator('#deleteGoalSubject');
          await expect(subject).toContainText(GOALS[0]);
          const goalId = await trigger.getAttribute('data-goal-id');
          assert.match(goalId, /^\d+$/);
          return { goalId, subject: await subject.innerText() };
        }) }),
    ],
    glyphs: [fa('.current-goals .complete-goal .fa-check', 'f00c')],
    async ready(page) {
      const question = waitForResponse(page, '/get_exercise_suggestions', 'POST');
      await page.locator('#exerciseSelect').selectOption('Barbell Bench Press');
      const suggestions = await getData(await question);
      assert.ok(suggestions.length);
      await expect(page.locator('#suggestionsList button[data-goal-type]').first()).toBeVisible();
      return { goals: await exactTextRows(page, '.current-goals tbody tr', 'td[data-label="Exercise"]', GOALS),
        suggestions: suggestions.length };
    },
  },
  {
    route: '/body_composition', title: 'Body Composition', header: '.body-composition-header',
    panels: ['[data-section="body fat calculator"]', '[data-section="snapshot history"]'],
    controls: [
      control('Neck (cm)', '#bc-neck', { activate: focus }),
      control('Waist (cm)', '#bc-waist'),
      control('Save snapshot', '#bc-save'),
      control('Hip (cm), excluded for the male fixture', '#bc-hip', { expected: 'hidden-disabled' }),
    ],
    glyphs: [fa('.body-composition-header .fa-ruler', 'f545'), svg('[data-bc-trend-svg]', '[data-bc-trend-line]')],
    async ready(page) {
      await expect(page.locator('html')).not.toHaveAttribute('data-body-composition-history-busy', /.*/);
      await expect(page.locator('[data-bc-bfp]')).toHaveText(/\d/);
      await expect(page.locator('[data-bc-trend-svg]')).toBeVisible();
      await expect(page.locator('[data-bc-trend-line]')).toHaveAttribute('points', /\d/);
      return { snapshots: await exactTextRows(page, '[data-bc-history-body] tr[data-bc-snapshot-id]',
        'td[data-label="Date"]', SNAPSHOTS) };
    },
  },
  {
    route: '/volume_splitter', title: 'Volume Splitter', header: '.volume-splitter-header',
    panels: ['.volume-toolbar', '.volume-dashboard__body'],
    controls: [
      control('Training Days', '#training-days'),
      control('Calculate', '#calculate-volume'),
      control('Save Volume Plan', '#export-volume'),
      control('Save & Activate', '#save-activate-volume'),
    ],
    glyphs: [fa('.volume-splitter-header .fa-sliders-h', 'f1de')],
    async ready(page) {
      await expect(page.locator('#sliders input[type="range"]')).toHaveCount(18);
      await expect(page.locator('#history-body')).not.toContainText('Loading saved volume plans');
      assert.ok((await page.locator('#history-body').innerText()).trim());
      let data;
      let response;
      const calculate = await controlWitness(page, this.controls.find(item => item.selector === '#calculate-volume'), async () => {
        data = await getData(await response);
        return { route: '/api/calculate_volume', method: 'POST', resultRows: Object.keys(data.results).length };
      }, () => {
        response = waitForResponse(page, '/api/calculate_volume', 'POST');
        response.catch(() => {});
        return { responseWatch: '/api/calculate_volume' };
      });
      assert.ok(calculate.pass && data, JSON.stringify(calculate));
      const names = Object.keys(data.results);
      assert.ok(names.length);
      await expect(page.locator('#results-body tr:has(td)')).toHaveCount(names.length);
      await expect(page.locator('#results-body tr:has(td)').first()).toBeVisible();
      return { resultRows: names.length, muscleGroups: names, sliders: 18, activation: calculate,
        history: await page.locator('#history-body').innerText() };
    },
  },
  {
    route: '/backup', title: 'Backup Center', header: 'header:has(h1)',
    panels: ['[aria-label="Backup overview"]', '#backup-save-panel', '#backup-library-panel'],
    controls: [
      control('Save Current Program', '#backup-center-save-submit'),
      control('Preview seeded backup', '#backup-center-list button[data-backup-id="7361"]', {
        label: /^Long name for a program snapshot with strength and hypertrophy blocks\b/,
      }),
      control('Preview empty snapshot', '#backup-center-list button[data-backup-id="7362"]', {
        label: /^Frame check empty Auto snapshot\b/,
        async beforeActivation(page, target) {
          await expect(target).toHaveAttribute('aria-pressed', 'false');
          await expect(page.locator('#backup-detail-name')).toHaveText(BACKUP);
          return { selected: false };
        },
        activate: async (page, target) => {
          await expect(page.locator('#backup-detail-name')).toHaveText(EMPTY_BACKUP);
          await expect(page.locator('#backup-detail-items-body tr')).toHaveCount(0);
          await expect(page.locator('#backup-preview-empty')).toBeVisible();
          await expect(target).toHaveAttribute('aria-pressed', 'true');
          return { backupId: '7362', name: EMPTY_BACKUP, previewRows: 0 };
        },
      }),
    ],
    glyphs: [fa('h1 .fa-folder-open', 'f07c')],
    async ready(page) {
      const records = page.locator('#backup-center-list [data-role="backup-record"]');
      await expect(records.filter({ hasText: BACKUP })).toBeVisible();
      await expect(records.filter({ hasText: EMPTY_BACKUP })).toBeVisible();
      await expect(page.locator('#backup-detail-name')).toHaveText(BACKUP);
      return { snapshots: await records.evaluateAll(rows => rows.map(row => row.dataset.backupId)),
        seededSnapshotIds: ['7361', '7362'] };
    },
  },
  {
    route: '/user_profile', title: 'User Profile', header: '[data-visual-header]',
    panels: ['[data-section="onboarding"]', '.profile-overview-grid', '.user-profile-layout'],
    controls: [
      control('Age', '#profile-age', { activate: focus }),
      control('Height (cm)', '#profile-height'),
      control('Weight (kg)', '#profile-weight'),
      control('Barbell bench press reference weight', '#lift-barbell_bench_press-weight', { label: 'Barbell Bench Press Weight (kg)' }),
      control('How does this work?', '.reference-lifts-explainer > summary'),
    ],
    readouts: ['[data-section="fatigue context"] [data-fatigue-context-text]'],
    glyphs: [fa('[data-section="onboarding"] .fa-chevron-up', 'f077'),
      svg('.profile-insights-donut-svg', '.profile-insights-donut-track')],
    observe: page => [waitForResponse(page, '/api/user_profile/calibration/dashboard')],
    async ready(page, requests) {
      const data = await getData(await requests[0]);
      const review = page.locator('[data-calibration-review]');
      await expect(review.locator('[data-calibration-loading], [data-calibration-error]').filter({ visible: true })).toHaveCount(0);
      await expect(review.locator('[data-learned-cards] > li, [data-learned-rows] > tr')).toHaveCount(data.learned.length);
      await expect(review.locator('[data-ignored-list] > li')).toHaveCount(data.ignored_transfers.length);
      if (data.learned.length === 0) await expect(review.locator('[data-learned-empty]')).toBeVisible();
      if (data.ignored_transfers.length === 0) await expect(review.locator('[data-ignored-empty]')).toBeVisible();
      await expect(page.locator('[data-bodymap-pane="front"] svg')).toBeVisible();
      const weight = await page.locator('#profile-weight').evaluate(node => node.valueAsNumber);
      assert.equal(weight, 80);
      const lifts = page.locator('.reference-lift-row');
      await expect(lifts.first()).toBeVisible();
      return { liftKeys: await lifts.evaluateAll(rows => rows.map(row => row.dataset.liftKey)),
        learned: data.learned.length, ignored: data.ignored_transfers.length };
    },
  },
];

module.exports = { control, fa, getData, routes, svg, waitForResponse };
