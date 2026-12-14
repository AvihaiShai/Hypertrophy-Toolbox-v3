/**
 * E2E Test: Accessibility
 * 
 * Tests accessibility features including:
 * - Keyboard navigation
 * - ARIA attributes
 * - Focus management
 * - Skip links
 * - Screen reader support
 * - Color contrast (manual checks noted)
 */
import AxeBuilder from '@axe-core/playwright';
import { test, expect } from './console-guard';
import {
  API_ENDPOINTS,
  expectToast,
  ROUTES,
  SELECTORS,
  waitForBodyCompositionReady,
  waitForPageReady,
  waitForVolumeSplitterReady,
  waitForWorkoutPlanReady,
} from './fixtures';
import type { Locator, Page } from '@playwright/test';
import {
  confirmErase, documentBoot, eraseModal, erasePending, eraseReceipt, eraseSuccess, eraseUnknown, expectDialogTargets,
  holdGate, loadHome, mockErase, nextDocument, openErase, readDialogGeometry, TEST_SNAPSHOT, verifyReload,
} from './home-fixture';
import {
  addGoal, chooser, CONTROL_GOALS, goalRow, goalRows, goalsPanel, removeGoals,
  selectExercise, SIX_SUGGESTION_TYPES, suggestionCards, withScoredBench,
} from './progression-fixture';
import {
  addPlanRow, BENCH, loadPlan, planData, planPost, planRow, planRows, ROUTINE_A, routineTab, ROW, SQUAT,
} from './workout-plan-fixture';
import { summaryResponse } from './summary-records';
import { LONG_EXERCISE, PROFILE_DASHBOARD, serveProfileDashboard } from './profile-view-fixture';
import { moreButton, planHeader, setDetails, setPlanView } from './workout-plan-redesign';
import { requireIsolatedFixtureServer } from './body-composition-fixture';
import reviewMocks from './fixtures/routine-review-mocks.json';
import {
  CALCULATE_VOLUME, calculateVolume, deleteVolumeFixtures, expectDistributionKeyboardScroll, historyDelete, observeVolumeModal,
  readVolumeTextContrast, renderVolume, saveVolumeFixture, VOLUMES,
} from './volume-layout';

/** WCAG 2.1 SC 1.4.3 floor for normal-size body text. */
const MIN_TEXT_CONTRAST = 4.5;

/**
 * WCAG 2.2 SC 2.5.8 (AA) requires 24x24. This app declares a stricter 32px in
 * three route bundles, so that is what is enforced. The 44x44 figure often
 * quoted is SC 2.5.5, which is AAA.
 */
const MIN_TARGET_PX = 32;

/**
 * Computed contrast ratio for an element's text against the first ancestor
 * background with non-zero alpha. The foreground is composited over that
 * background; the background itself is used as-is.
 *
 * Deliberately a second implementation of the math in
 * `visual-field-separator.spec.ts`: that copy lives inside a `page.evaluate()`
 * body, so it is unreachable from here without restructuring that spec.
 */
async function textContrast(
  page: Page,
  selector: string
): Promise<{ ratio: number; foreground: string; background: string }> {
  return page.evaluate((sel) => {
    const el = document.querySelector(sel);
    if (!el) throw new Error(`textContrast: no element matched ${sel}`);

    const parse = (value: string) => {
      const match = value.match(/rgba?\(([^)]+)\)/);
      if (!match) return null;
      const parts = match[1].split(',').map((n) => parseFloat(n));
      return { rgb: [parts[0], parts[1], parts[2]], alpha: parts.length > 3 ? parts[3] : 1 };
    };
    const luminance = (rgb: number[]) => {
      const channel = (v: number) => {
        const x = v / 255;
        return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
      };
      return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2]);
    };

    let node: Element | null = el;
    let background: number[] | null = null;
    while (node) {
      const raw = getComputedStyle(node).backgroundColor;
      const parsed = parse(raw);
      // Unparseable is not the same as transparent. Conflating them would walk
      // past a painted layer and score the text against the wrong backdrop.
      if (!parsed) throw new Error(`textContrast: unparseable background '${raw}' above ${sel}`);
      if (parsed.alpha > 0) {
        if (parsed.alpha < 1) {
          throw new Error(
            `textContrast: backdrop above ${sel} is translucent (${raw}); this helper does not ` +
              'composite stacked translucent layers'
          );
        }
        background = parsed.rgb;
        break;
      }
      node = node.parentElement;
    }
    if (!background) throw new Error(`textContrast: no opaque background above ${sel}`);

    const fg = parse(getComputedStyle(el).color);
    if (!fg) throw new Error(`textContrast: unparseable color on ${sel}`);
    const composited = fg.rgb.map((v, i) => v * fg.alpha + background![i] * (1 - fg.alpha));

    const a = luminance(composited);
    const b = luminance(background);
    const rounded = (rgb: number[]) => `rgb(${rgb.map((n) => Math.round(n)).join(', ')})`;
    return {
      ratio: (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05),
      // The composited value, so the reported colour is the one that was scored.
      foreground: rounded(composited),
      background: rounded(background),
    };
  }, selector);
}

/**
 * Switch theme through the real toggle, assert it took, then wait for the
 * document's computed paint to settle.
 *
 * `data-theme` flips before the colours finish transitioning (`theme-dark.css`
 * puts an unconditional 0.3s transition on `body`), so sampling on the attribute
 * alone reads intermediate values and scores a paint the user never sees.
 *
 * Waiting on `body` alone is insufficient for axe: it can reach its final
 * colour while a descendant such as a form label is still cross-fading.
 */
async function setThemeAndSettle(page: Page, theme: 'light' | 'dark'): Promise<void> {
  const current = await page.locator('html').getAttribute('data-theme');
  if ((current === 'dark') !== (theme === 'dark')) {
    await page.locator(SELECTORS.DARK_MODE_TOGGLE).first().click();
  }

  // Asserted here rather than in the callers so it covers both, and so a
  // missing attribute cannot be silently read as "light".
  await expect(page.locator('html')).toHaveAttribute('data-theme', theme);

  await page.evaluate(async () => {
    const frame = () => new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
    const root = document.documentElement;
    const elements = [root, document.body, ...Array.from(document.body.querySelectorAll('*'))];
    const paintProperties = [
      'color',
      'background-color',
      'border-top-color',
      'border-right-color',
      'border-bottom-color',
      'border-left-color',
      'outline-color',
      'text-decoration-color',
      'opacity',
      'visibility',
    ];
    const styleSignature = (element: Element, pseudo?: '::before' | '::after') => {
      const style = getComputedStyle(element, pseudo);
      return paintProperties.map((property) => style.getPropertyValue(property)).join(',');
    };
    const sample = () =>
      elements
        .map(
          (element) =>
            `${styleSignature(element)};${styleSignature(element, '::before')};${styleSignature(element, '::after')}`
        )
        .join('|');

    // Bounded by frames and by wall clock: a throttled renderer can stop
    // producing frames altogether, which would otherwise hang until the test
    // timeout and report as a generic 30s failure instead of this message.
    const deadline = performance.now() + 5000;
    let previous: string | null = null;
    let stableSince = performance.now();
    while (performance.now() < deadline) {
      await frame();
      if (root.classList.contains('theme-animating')) {
        previous = null;
        stableSince = performance.now();
        continue;
      }
      const now = sample();
      if (now !== previous) stableSince = performance.now();
      if (now === previous && performance.now() - stableSince >= 400) return;
      previous = now;
    }
    throw new Error('setThemeAndSettle: document paint never settled');
  });
}

async function waitForBootstrapModalEvent(page: Page, selector: string, eventName: 'shown.bs.modal' | 'hidden.bs.modal'): Promise<void> {
  await page.evaluate(
    ({ selector, eventName }) => new Promise<void>((resolve, reject) => {
      const modal = document.querySelector(selector);
      if (!modal) {
        reject(new Error(`Modal not found: ${selector}`));
        return;
      }

      const timeoutId = window.setTimeout(() => {
        reject(new Error(`Timed out waiting for ${eventName} on ${selector}`));
      }, 5000);

      modal.addEventListener(eventName, () => {
        window.clearTimeout(timeoutId);
        resolve();
      }, { once: true });
    }),
    { selector, eventName }
  );
}

test.describe('Keyboard Navigation', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);
  });

  test('can tab through navigation links', async ({ page }) => {
    // Start from body
    await page.locator('body').focus();
    
    // Tab through elements
    for (let i = 0; i < 10; i++) {
      await page.keyboard.press('Tab');
    }

    // Should reach a navbar link
    const activeElement = await page.evaluate(() => document.activeElement?.tagName);
    expect(['A', 'BUTTON', 'INPUT', 'SELECT']).toContain(activeElement);
  });

  test('navbar links are keyboard accessible', async ({ page }) => {
    const navLinks = page.locator('.navbar-nav a.nav-link');
    const count = await navLinks.count();

    // At least verify we found some nav links
    expect(count).toBeGreaterThan(0);

    // Every visible link, not the first three: a defect past the sampling cap
    // was structurally invisible to this test.
    for (let i = 0; i < count; i++) {
      const link = navLinks.nth(i);
      if (!(await link.isVisible())) continue;
      await link.focus();
      await expect(link, `nav link ${i} could not take focus`).toBeFocused();
    }
  });

  // This used to call .click(), so keyboard activation could break silently.
  test('enter key activates links', async ({ page }) => {
    const workoutPlanLink = page.locator('#nav-workout-plan');
    await workoutPlanLink.focus();
    await expect(workoutPlanLink).toBeFocused();

    await Promise.all([
      page.waitForURL(/workout_plan/),
      page.keyboard.press('Enter'),
    ]);

    await waitForPageReady(page);
    expect(page.url()).toContain('workout_plan');
  });

  // KI-006: this used to open the modal behind an `isVisible()` guard, press Escape,
  // and then *click the close button* if the modal was still open — so it passed whether
  // or not Escape worked, and skipped silently if the trigger was not visible. Both
  // escapes are removed: the trigger must be usable, and Escape alone must close it.
  test('escape key closes modals', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await expect(generateBtn).toBeVisible();
    await expect(generateBtn).toBeEnabled();

    const shownPromise = waitForBootstrapModalEvent(page, '#generatePlanModal', 'shown.bs.modal');
    await generateBtn.click();
    await shownPromise;

    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible();

    // Escape is the only close path exercised here. No fallback click.
    const hiddenPromise = waitForBootstrapModalEvent(page, '#generatePlanModal', 'hidden.bs.modal');
    await page.keyboard.press('Escape');
    await hiddenPromise;

    await expect(modal).not.toBeVisible();
    await expect(page.locator('.modal-backdrop')).toHaveCount(0);
    await expect(page.locator('body.modal-open')).toHaveCount(0);
  });

  test('dropdown menus are keyboard accessible', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    const select = page.locator(SELECTORS.ROUTINE_ENV);
    await select.focus();
    
    // Should be focused
    await expect(select).toBeFocused();

    // Arrow down should work
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
  });
});

test.describe('ARIA Attributes', () => {
  test('page has proper landmarks', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    // Check for main landmark
    const main = page.locator('main, [role="main"]');
    await expect(main).toBeVisible();

    // Check for navigation landmark
    const nav = page.locator('nav, [role="navigation"]');
    await expect(nav).toBeVisible();
  });

  test('buttons have accessible names', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    const buttons = page.locator('button');
    const count = await buttons.count();

    // Every visible button, not the first ten.
    let checked = 0;
    for (let i = 0; i < count; i++) {
      const button = buttons.nth(i);
      if (!(await button.isVisible())) continue;
      checked++;

      const ariaLabel = await button.getAttribute('aria-label');
      const text = await button.textContent();
      const title = await button.getAttribute('title');

      expect(
        ariaLabel || text?.trim() || title,
        `button ${i} (id=${(await button.getAttribute('id')) ?? '-'}) has no accessible name`
      ).toBeTruthy();
    }

    expect(checked, 'no visible buttons were found to check').toBeGreaterThan(0);
  });

  test('form inputs have labels', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    const inputs = page.locator('input:visible, select:visible');
    const count = await inputs.count();

    // Every visible control, not the first ten.
    let checked = 0;
    for (let i = 0; i < count; i++) {
      const input = inputs.nth(i);
      const id = await input.getAttribute('id');
      if (!id) continue;
      checked++;

      const ariaLabel = await input.getAttribute('aria-label');
      const ariaLabelledBy = await input.getAttribute('aria-labelledby');
      const hasLabel = (await page.locator(`label[for="${id}"]`).count()) > 0;

      expect(
        hasLabel || ariaLabel || ariaLabelledBy,
        `control #${id} has no label, aria-label, or aria-labelledby`
      ).toBeTruthy();
    }

    expect(checked, 'no visible identified controls were found to check').toBeGreaterThan(0);
  });

  test('images have alt text', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    const images = page.locator('img');
    const count = await images.count();

    for (let i = 0; i < count; i++) {
      const img = images.nth(i);
      const alt = await img.getAttribute('alt');
      const role = await img.getAttribute('role');
      
      // Image should have alt or be marked decorative
      expect(alt !== null || role === 'presentation').toBeTruthy();
    }
  });

  test('tables have proper structure', async ({ page }) => {
    await page.route(url => url.pathname === API_ENDPOINTS.GET_WORKOUT_PLAN, route => {
      if (route.request().method() !== 'GET') return route.fallback();
      return route.fulfill({
        json: {
          ok: true,
          data: [{
            id: 9001,
            routine: ROUTINE_A,
            exercise: SQUAT,
            sets: 3,
            min_rep_range: 8,
            max_rep_range: 12,
            weight: 50,
            rir: 2,
          }],
        },
      });
    });
    await loadPlan(page);
    await expect(planRows(page).first()).toBeVisible();
    await expect(page.getByRole('table', { name: 'Workout plan exercises', exact: true })).toBeVisible();

    for (const table of await page.locator('table:visible').all()) {
      expect(await table.locator('thead th[scope="col"]').count()).toBeGreaterThan(0);
    }
  });

  test('modals have proper ARIA attributes', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    const modals = page.locator('.modal');
    const count = await modals.count();

    for (let i = 0; i < count; i++) {
      const modal = modals.nth(i);
      
      // Check for proper modal attributes
      const role = await modal.getAttribute('role');
      const ariaModal = await modal.getAttribute('aria-modal');
      const ariaLabelledBy = await modal.getAttribute('aria-labelledby');
      const ariaHidden = await modal.getAttribute('aria-hidden');
      
      expect(role === 'dialog' || ariaModal === 'true' || ariaHidden).toBeTruthy();
    }
  });
});

test.describe('Focus Management', () => {
  test('focus visible on interactive elements', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    const link = page.locator(SELECTORS.NAV_WORKOUT_PLAN);
    await link.focus();

    // `style.outline` is the shorthand, which Chromium serialises as
    // "<color> <style> <width>" — e.g. "rgb(74, 74, 90) none 3px" when nothing
    // is drawn. It is never the bare string 'none', so the old
    // `style.outline !== 'none'` operand was unconditionally true and
    // short-circuited the rest. Read the longhands instead.
    const indicator = await link.evaluate((el) => {
      const style = getComputedStyle(el);
      return {
        outlineDrawn: style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0,
        shadowDrawn: style.boxShadow !== 'none',
        outlineStyle: style.outlineStyle,
        outlineWidth: style.outlineWidth,
        boxShadow: style.boxShadow,
      };
    });

    expect(
      indicator.outlineDrawn || indicator.shadowDrawn,
      `focused link paints no visible indicator: outline ${indicator.outlineStyle} ` +
        `${indicator.outlineWidth}, box-shadow ${indicator.boxShadow}`
    ).toBe(true);
  });

  // Containment only. The forward/backward wrap contracts are owned by
  // ui-hardening.spec.ts ("UI Hardening — Modal Keyboard & Focus"); this test
  // deliberately does not duplicate them.

  test('modal traps focus', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await expect(generateBtn).toBeVisible();
    await expect(generateBtn).toBeEnabled();

    const shownPromise = waitForBootstrapModalEvent(page, '#generatePlanModal', 'shown.bs.modal');
    await generateBtn.click();
    await shownPromise;

    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible();

    for (let i = 0; i < 12; i++) {
      await page.keyboard.press('Tab');
      const containment = await page.evaluate(() => {
        const active = document.activeElement;
        return {
          inside: !!active?.closest('#generatePlanModal'),
          landedOn: active ? `${active.tagName}#${(active as HTMLElement).id || '-'}` : 'null',
        };
      });
      expect(
        containment.inside,
        `tab ${i + 1} moved focus outside #generatePlanModal, onto ${containment.landedOn}`
      ).toBe(true);
    }
  });

  test('focus returns after modal closes', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    const trigger = moreButton(page);
    await trigger.click();
    const generateBtn = page.locator('#generate-plan-btn');
    await expect(generateBtn).toBeVisible();
    await expect(generateBtn).toBeEnabled();

    const shownPromise = waitForBootstrapModalEvent(page, '#generatePlanModal', 'shown.bs.modal');
    await generateBtn.click();
    await shownPromise;

    const modal = page.locator('#generatePlanModal');
    await expect(modal).toBeVisible({ timeout: 5000 });

    // Close modal via close button for reliability
    const closeBtn = modal.locator('.btn-close').first();
    const hiddenPromise = waitForBootstrapModalEvent(page, '#generatePlanModal', 'hidden.bs.modal');
    await closeBtn.click();
    await hiddenPromise;
    await expect(modal).not.toBeVisible({ timeout: 3000 });

    await expect(trigger).toBeFocused();
  });
});

test.describe('Skip Links', () => {
  test('skip link targets and focuses the single main landmark', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    const main = page.locator('main#main-content');
    await expect(page.locator('main')).toHaveCount(1);
    await expect(main).toHaveAttribute('tabindex', '-1');

    await page.keyboard.press('Tab');
    const skipLink = page.locator('.nb-skip-link');
    await expect(skipLink).toBeFocused();
    await expect(skipLink).toHaveAttribute('href', '#main-content');
    await skipLink.click();
    await expect(main).toBeFocused();
  });
});

test.describe('Color and Contrast', () => {
  test('text is readable in light mode', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);
    await setThemeAndSettle(page, 'light');

    const { ratio, foreground, background } = await textContrast(page, 'body');
    expect(
      ratio,
      `light-mode body text ${ratio.toFixed(2)}:1 (${foreground} on ${background}) is below ${MIN_TEXT_CONTRAST}:1`
    ).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  test('text is readable in dark mode', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);
    await setThemeAndSettle(page, 'dark');

    const { ratio, foreground, background } = await textContrast(page, 'body');
    expect(
      ratio,
      `dark-mode body text ${ratio.toFixed(2)}:1 (${foreground} on ${background}) is below ${MIN_TEXT_CONTRAST}:1`
    ).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  // Scoped to a named in-content link. `locator('a').first()` resolved to the
  // visually-hidden .nb-skip-link, and the old right operand was dead: a
  // computed `color` is always a non-empty string, so the || could never be
  // reached. This is a design contract for this app's content links, not a
  // claim of SC 1.4.1 conformance — that SC scopes to links inside a block of
  // text, which the navbar is not.
  test('links are distinguishable', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    const link = page.getByRole('main').getByRole('link', { name: 'Yaakov Avihai Shai', exact: true });
    await expect(link).toBeVisible();

    const style = await link.evaluate((el) => ({
      color: getComputedStyle(el).color,
      decoration: getComputedStyle(el).textDecorationLine,
    }));
    const bodyColor = await page.evaluate(() => getComputedStyle(document.body).color);

    const distinctColor = style.color !== bodyColor;
    const underlined = style.decoration.includes('underline');
    expect(
      distinctColor || underlined,
      `content link is neither recoloured (${style.color} vs body ${bodyColor}) nor underlined (${style.decoration})`
    ).toBe(true);
  });

  // This never induced an error. On a fresh /workout_plan the old selector did
  // match one node — the .text-danger paragraph inside the hidden
  // #clearPlanModal — but isVisible() skipped every body, so no assertion ran.
  // A bare "the set is non-empty" guard would therefore also have passed
  // without inducing anything.
  test('error states are not color-only', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    // Submitting with nothing selected returns before any network call
    // (workout-plan-add-exercise.js), so this writes nothing to the shared DB.
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();

    // Toast first: it auto-dismisses on a timer, while the invalid-field
    // marking persists. Both are set in the same synchronous handler.
    await expectToast(page, /please select/i);

    // The app marks required fields with .is-invalid-required, not Bootstrap's
    // .is-invalid. Register row X2.
    const invalid = page.locator('.is-invalid-required:visible');
    await expect(
      invalid.first(),
      'no visible invalid field appeared, so the error state was never induced'
    ).toBeVisible();

    // The second non-colour signal: focus moves to the first incomplete
    // control. This holds on the cascade branch, which is the one that runs on
    // a fresh page — routine-cascade.js resets #routine to '' on load, so the
    // routine is always the first thing missing.
    const invalidIsFocused = await page.evaluate(() => {
      const active = document.activeElement;
      return !!active && active.classList.contains('is-invalid-required');
    });
    expect(invalidIsFocused, 'focus did not move to the invalid control').toBe(true);

    // Register row X1. The marking has to reach the accessibility tree too — a
    // red border a screen reader cannot perceive is colour-only again, one
    // layer down. The focused control is the one the user lands on, so it is
    // the one that has to carry the state.
    const ariaInvalid = await page.evaluate(() => document.activeElement?.getAttribute('aria-invalid'));
    expect(ariaInvalid, 'the focused invalid control exposes no aria-invalid="true"').toBe('true');

    // And it has to clear on correction. A stuck aria-invalid is worse than a
    // missing one: it reports a corrected control as still wrong. This is the
    // handleEnvironmentChange -> clearCascadeValidation path in
    // routine-cascade.js, which is synchronous and issues no request.
    await page.selectOption('#routine-env', 'GYM');
    await expect(
      page.locator('#routine-env'),
      'aria-invalid survived the correction, so a corrected control still reports invalid'
    ).not.toHaveAttribute('aria-invalid', 'true');
  });
});

test.describe('Responsive Accessibility', () => {
  test('touch targets are adequately sized on mobile', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 }); // iPhone SE
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    const buttons = page.locator('button:visible, a.btn:visible');
    const count = await buttons.count();

    // Every visible target must pass; the old form sampled five and passed if
    // *one* cleared the bar. Note the 32px declarations live in the workout-plan
    // / workout-log / user-profile bundles, none of which loads on `/`. Here the
    // binding target is #eraseDataBtn, whose height is derived from padding +
    // line-height (measured 37.2px), so the margin is ~5px and moves with font
    // metrics.
    let measured = 0;
    for (let i = 0; i < count; i++) {
      const button = buttons.nth(i);
      const box = await button.boundingBox();
      if (!box) continue;
      measured++;

      const label = (await button.textContent())?.trim().slice(0, 40) || (await button.getAttribute('id')) || `#${i}`;
      expect(
        Math.min(box.width, box.height),
        `touch target "${label}" is ${Math.round(box.width)}x${Math.round(box.height)}, below ${MIN_TARGET_PX}px`
      ).toBeGreaterThanOrEqual(MIN_TARGET_PX);
    }

    expect(measured, 'no visible touch targets were found to measure').toBeGreaterThan(0);
  });

  // KNOWN WEAK: `body.style.zoom` is not real browser zoom. Register row X4.
  test('text remains readable when zoomed 200%', async ({ page }) => {
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);

    // Zoom to 200%
    await page.evaluate(() => {
      document.body.style.zoom = '2';
    });

    // Check that content is still visible
    const mainContent = page.locator('main, .container, .content');
    await expect(mainContent.first()).toBeVisible();

    // Reset zoom
    await page.evaluate(() => {
      document.body.style.zoom = '1';
    });
  });
});

test.describe('Native zoom and application scale', () => {
  for (const modifier of ['ctrlKey', 'metaKey'] as const) {
    test(`${modifier} zoom shortcuts leave application scale unchanged at every focus target`, async ({ page }) => {
      await page.goto(ROUTES.HOME);
      await waitForPageReady(page);

      const observations = await page.evaluate((modifier) => {
        const controller = (window as unknown as {
          accessibilityController: { setScale(level: number): void; currentScale: number };
        }).accessibilityController;
        controller.setScale(7);
        const probes = document.createElement('div');
        probes.innerHTML = '<input><textarea></textarea><div contenteditable="true" tabindex="0"></div>';
        document.body.appendChild(probes);
        document.body.tabIndex = -1;
        const state = () => ({
          level: controller.currentScale,
          stored: localStorage.getItem('ui-scale-level'),
          cookie: document.cookie,
          zoom: document.documentElement.style.zoom,
        });
        const before = state();
        const result = [];
        for (const target of [document.body, ...Array.from(probes.children) as HTMLElement[]]) {
          target.focus();
          for (const key of ['=', '+', '-', '0']) {
            const event = new KeyboardEvent('keydown', {
              key, [modifier]: true, bubbles: true, cancelable: true,
            });
            target.dispatchEvent(event);
            result.push({ target: target.tagName, key, focused: document.activeElement === target,
              prevented: event.defaultPrevented, before, after: state() });
          }
        }
        probes.remove();
        return result;
      }, modifier);

      expect(observations).toHaveLength(16);
      for (const observation of observations) {
        expect(observation.focused, `${observation.target} must hold focus`).toBe(true);
        expect(observation.prevented, `${modifier} ${observation.key} on ${observation.target}`).toBe(false);
        expect(observation.after).toEqual(observation.before);
      }
    });
  }

  test('application scale controls support keyboard activation, limits and reload persistence', async ({ page }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.goto(ROUTES.HOME);
    await waitForPageReady(page);
    const decrease = page.locator('#scale-decrease');
    const increase = page.locator('#scale-increase');
    const indicator = page.locator('#scale-indicator');

    await expect(increase).toBeVisible();
    await expect(indicator).toHaveText('6');
    await increase.focus();
    await page.keyboard.press('Enter');
    await expect(indicator).toHaveText('7');
    await page.keyboard.press('Space');
    await expect(indicator).toHaveText('8');
    await expect(increase).toBeDisabled();
    await expect(increase).toHaveAttribute('aria-disabled', 'true');

    await page.reload();
    await waitForPageReady(page);
    await expect(indicator).toHaveText('8');
    expect(await page.locator('html').evaluate(el => el.style.zoom)).toBe('1.2');
    expect(await page.evaluate(() => localStorage.getItem('ui-scale-level'))).toBe('8');
    expect((await page.context().cookies()).find(cookie => cookie.name === 'ui-scale-level')?.value).toBe('8');

    for (let level = 7; level >= 1; level--) {
      await decrease.click();
      await expect(indicator).toHaveText(String(level));
    }
    await expect(decrease).toBeDisabled();
    await expect(decrease).toHaveAttribute('aria-disabled', 'true');
    expect(await page.locator('html').evaluate(el => el.style.zoom)).toBe('0.75');
  });
});

test.describe('Screen Reader Support', () => {
  test('live regions exist for updates', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    // Check for toast container with aria-live
    const liveRegions = page.locator('[aria-live], [role="alert"], [role="status"]');
    const count = await liveRegions.count();

    expect(count).toBeGreaterThan(0);
  });

  test('progress indicators have ARIA attributes', async ({ page }) => {
    await page.goto(ROUTES.VOLUME_SPLITTER);
    await waitForPageReady(page);

    const progressBars = page.locator('[role="progressbar"], .progress-bar, progress');
    const count = await progressBars.count();

    for (let i = 0; i < count; i++) {
      const bar = progressBars.nth(i);
      const isVisible = await bar.isVisible();
      
      if (isVisible) {
        const ariaValueNow = await bar.getAttribute('aria-valuenow');
        const ariaValueMin = await bar.getAttribute('aria-valuemin');
        const ariaValueMax = await bar.getAttribute('aria-valuemax');
        const value = await bar.getAttribute('value');
        
        // Progress bars should have value attributes
        expect(ariaValueNow || value).toBeTruthy();
      }
    }
  });

  test('headings are hierarchical', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);

    const h1 = page.locator('h1');
    const h2 = page.locator('h2');

    // Should have h1
    const h1Count = await h1.count();
    expect(h1Count).toBeGreaterThanOrEqual(1);

    // If there's h2, there should be h1
    const h2Count = await h2.count();
    if (h2Count > 0) {
      expect(h1Count).toBeGreaterThanOrEqual(1);
    }
  });
});

/* ========================================================================== *
 *  Standards-based axe scan
 * ========================================================================== */

/**
 * Only the WCAG conformance tags. axe's `best-practice` tag is deliberately
 * excluded: those rules encode axe's house style, not a standard, so failing a
 * required gate on them would assert opinion. Everything registered below is a
 * genuine WCAG failure.
 */
const AXE_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];

/**
 * `tests/test_axe_contracts.py` checks the exact `@axe-core/playwright` pin
 * in the manifest and lockfile. Check the engine's major and minor version
 * in the browser too, since its rule set determines the registered node counts.
 */
const AXE_ENGINE_MAJOR_MINOR = '4.14';

interface AxeFinding {
  rule: string;
  nodes: number;
}

/**
 * Every WCAG violation the shipped app produces today, per surface.
 *
 * This is a register, not a suppression list. The assertion is **exact
 * equality**, so it fails three ways: a new rule fires, a registered rule stops
 * firing, or a registered rule's node count moves in either direction. A defect
 * therefore cannot be added silently, and a fixed defect cannot rot here
 * unnoticed — both are red until someone edits this table on purpose.
 *
 * The rule history and resolutions are in `docs/testing_phase2/A11Y_EXCEPTIONS.md`.
 * Each clean surface has its own explicit empty list.
 *
 * Counts were measured, not predicted. To move one, run the spec, read the
 * drift message, and edit deliberately — never to make a red go away.
 */
const AXE_REGISTER: Record<string, AxeFinding[]> = {
  // Home cleared the control's 8 light and 26 dark route-load contrast nodes.
  'home:light': [],
  'home:dark': [],

  'workout_plan:light': [],
  'workout_plan:dark': [],

  'workout_log:light': [],
  // The muted route palette clears the two action-button findings, and its
  // route-owned guidance tone clears the last dark contrast finding.
  'workout_log:dark': [],

  // Step 4 retires the four control findings on each light Summary.
  'weekly_summary:light': [],
  'weekly_summary:dark': [],
  'session_summary:light': [],
  'session_summary:dark': [],

  // Clean since X11 closed: `#exerciseSelect` takes its name from the `<h4>`
  // above it, and nothing else on the route fails.
  'progression:light': [],
  'progression:dark': [],

  'body_composition:light': [],
  'body_composition:dark': [],

  'volume_splitter:light': [],
  'volume_splitter:dark': [],

  'backup:light': [],
  'backup:dark': [],

  // The Profile redesign clears the 84 light contrast nodes. Dark remains clean.
  'user_profile:light': [],
  'user_profile:dark': [],
  'configuration:light': [],
  'configuration:dark': [],

  // The merged control had four settled dark contrast nodes on Fatigue.
  'fatigue:light': [],
  'fatigue:dark': [],

  'state:modal-open': [],
  'state:validation-error': [],

  // Historical structural population, in addition to the production-row scans below.
  'state:populated-table': [],
};

function formatFindings(findings: AxeFinding[]): string {
  if (findings.length === 0) return '(no violations)';
  return findings.map((f) => `${f.rule}×${f.nodes}`).join(', ');
}

function driftMessage(
  key: string,
  observed: AxeFinding[],
  registered: AxeFinding[],
  targetsByRule: Map<string, string[]>
): string {
  const registeredCounts = new Map(registered.map((f) => [f.rule, f.nodes]));
  const detail: string[] = [];
  for (const finding of observed) {
    const before = registeredCounts.get(finding.rule);
    if (before === finding.nodes) continue;
    const targets = (targetsByRule.get(finding.rule) ?? []).slice(0, 5);
    detail.push(
      `  ${finding.rule}: registered ${before ?? 'nothing'}, observed ${finding.nodes}` +
        (targets.length ? `\n      ${targets.join('\n      ')}` : '')
    );
  }
  for (const finding of registered) {
    if (observed.some((o) => o.rule === finding.rule)) continue;
    detail.push(`  ${finding.rule}: registered ${finding.nodes}, no longer reported`);
  }

  return (
    `axe register drift on "${key}".\n` +
    `  registered: ${formatFindings(registered)}\n` +
    `  observed:   ${formatFindings(observed)}\n` +
    (detail.length ? `${detail.join('\n')}\n` : '') +
    'A new or grown violation is a production defect, not a baseline to refresh — ' +
    'report it as an owner-gated packet (PLANNING.md decision 4). A violation that ' +
    'stopped firing means AXE_REGISTER and A11Y_EXCEPTIONS.md are now stale and must ' +
    'both be updated in the same change.'
  );
}

/**
 * Run axe over the page as it currently stands and hold it to the register.
 *
 * Soft, so a route checked in both themes reports both rather than stopping at
 * the first one.
 */
async function expectRegisteredAxeViolations(page: Page, key: string): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(AXE_TAGS).analyze();

  const engine = results.testEngine.version;
  expect
    .soft(
      engine.startsWith(`${AXE_ENGINE_MAJOR_MINOR}.`),
      `axe-core ${engine} is running, but the registered counts were measured on ` +
        `${AXE_ENGINE_MAJOR_MINOR}.x. Re-measure the register before repinning the engine.`
    )
    .toBe(true);

  // A scan that matched nothing at all would satisfy an empty register while
  // proving nothing ran. Passes are the evidence that rules were evaluated
  // against this DOM.
  expect
    .soft(results.passes.length, `axe evaluated no passing rule on "${key}"; the scan did not run`)
    .toBeGreaterThan(0);

  // Without this, a renamed route or a typo'd key falls through to `[]` and
  // quietly asserts "this surface is clean" — the one way a register like this
  // turns into the silent pass it exists to prevent.
  expect
    .soft(
      Object.prototype.hasOwnProperty.call(AXE_REGISTER, key),
      `"${key}" has no AXE_REGISTER entry. A surface with no registered violations ` +
        'must still be listed, with an empty array, so that "clean" is a recorded ' +
        'claim rather than a missing key.'
    )
    .toBe(true);

  const byRule = (a: AxeFinding, b: AxeFinding) => a.rule.localeCompare(b.rule);
  const observed = results.violations
    .map((violation) => ({ rule: violation.id, nodes: violation.nodes.length }))
    .sort(byRule);
  const targetsByRule = new Map(
    results.violations.map((violation) => [
      violation.id,
      violation.nodes.map((node) => node.target.join(' ')),
    ])
  );
  const registered = [...(AXE_REGISTER[key] ?? [])].sort(byRule);

  expect.soft(observed, driftMessage(key, observed, registered, targetsByRule)).toEqual(registered);
}

/**
 * Extra readiness beyond `waitForPageReady` for the three routes that mark an
 * in-flight hydration on `<html>`. The register pins exact node counts, so a
 * scan that raced a late DOM rewrite would not fail once — it would flake.
 */
const EXTRA_READY: Partial<Record<string, (page: Page) => Promise<void>>> = {
  WORKOUT_PLAN: waitForWorkoutPlanReady,
  VOLUME_SPLITTER: waitForVolumeSplitterReady,
  BODY_COMPOSITION: waitForBodyCompositionReady,
};

test.describe('Axe — WCAG scan', () => {
  for (const [name, route] of Object.entries(ROUTES)) {
    const key = name.toLowerCase();

    test(`axe: ${key} (light and dark)`, async ({ page }) => {
      await page.goto(route);
      await waitForPageReady(page);
      await EXTRA_READY[name]?.(page);

      // Both themes in one page load. The theme is real — set through the
      // toggle and settled — because contrast is scored from composited
      // computed colour, and `data-theme` flips before the paint does.
      for (const theme of ['light', 'dark'] as const) {
        await setThemeAndSettle(page, theme);
        await expectRegisteredAxeViolations(page, `${key}:${theme}`);
      }
    });
  }
});

async function scanCleanState(page: Page, state: string, theme: string) {
  const result = await new AxeBuilder({ page }).withTags(AXE_TAGS).analyze();
  expect(result.testEngine.version).toMatch(/^4\.14\./);
  expect(result.passes.length).toBeGreaterThan(0);
  expect.soft(result.violations.map(rule => ({ id: rule.id, targets: rule.nodes.map(node => node.target) })),
    `whole document: ${state} ${theme}`).toEqual([]);
}

test.describe('Workout Plan revealed controls', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: filtered exercise picker and open empty Volume targets (${theme})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.route('**/api/volume_progress', route => route.fulfill({
        json: { ok: true, status: 'success', data: { active_plan_exists: false } },
      }));
      await page.goto(ROUTES.WORKOUT_PLAN);
      await waitForWorkoutPlanReady(page);
      await setThemeAndSettle(page, theme);

      await page.locator('#exercise_button').press('Enter');
      const search = page.getByRole('combobox', { name: 'Search options' });
      await search.fill('bench press');
      await expect(search).toBeFocused();
      await expect(search).toHaveAttribute('aria-activedescendant', /.+/);
      await scanCleanState(page, 'filtered exercise picker', theme);
      await search.press('Escape');

      await page.locator('#vpToggle').press('Enter');
      await expect(page.getByRole('link', { name: 'Open Volume Splitter' })).toBeInViewport();
      await scanCleanState(page, 'open empty Volume targets', theme);
    });
  }
});

const escapeRegExp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/**
 * Every rendered field of one grouped cell as [full label, value], in order. The
 * cell's accessible name must read them as "<label>[:] <value>": on desktop the
 * label is the visually hidden span, and in an open card it is the field's
 * `::before` label, which has no colon.
 */
function groupedFields(row: Locator, group: string) {
  return row.locator(`td[data-group="${group}"]`).evaluate(cell => [...cell.querySelectorAll('.plan-group-item')]
    .filter(item => item.getClientRects().length > 0 && getComputedStyle(item).visibility === 'visible')
    .map(item => [item.getAttribute('data-label') ?? '', item.querySelector('.plan-group-value')?.textContent?.trim() ?? '']));
}

test.describe('Grouped Workout Plan accessibility', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: populated grouped Plan table and open cards expose each labelled field (${theme})`, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.addInitScript(active => localStorage.setItem('darkMode', String(active === 'dark')), theme);
      await planPost(page.request, '/clear_workout_plan');
      try {
        for (const exercise of [BENCH, 'Barbell Curl', SQUAT]) await addPlanRow(page.request, ROUTINE_A, exercise);
        const records = await planData(page.request);
        const bench = records.find(record => record.exercise === BENCH)!;

        // Desktop: the grouped table (#848) in both modes.
        await page.setViewportSize({ width: 1440, height: 900 });
        await loadPlan(page);
        await expect(planRows(page)).toHaveCount(records.length);
        await setThemeAndSettle(page, theme);
        for (const mode of ['simple', 'advanced'] as const) {
          await setPlanView(page, mode);
          await expect(page.getByTestId('exercise-table').locator('th[data-group="muscles"]')).toBeVisible();
          await scanCleanState(page, `populated grouped Plan table at 1440 px, ${mode}`, theme);
        }

        // Phone: an open card in both modes. axe cannot see a cell missing from the
        // accessibility tree, so the aria snapshot must also expose every grouped
        // field with its label inside the row, and Chromium's own tree must keep the
        // grouped cells, which the open card lays out with display: contents.
        await page.setViewportSize({ width: 390, height: 844 });
        await loadPlan(page, true);
        await expect(planRows(page)).toHaveCount(records.length);
        await setThemeAndSettle(page, theme);
        const row = planRow(page, bench.id);
        await expect(planRows(page).first(), 'the Bench Press card is the first row').toHaveAttribute('data-exercise-id', String(bench.id));
        const cdp = await page.context().newCDPSession(page);
        await cdp.send('Accessibility.enable');
        for (const mode of ['simple', 'advanced'] as const) {
          await setPlanView(page, mode);
          await setDetails(page, bench.id, true);
          const { root } = await cdp.send('DOM.getDocument', { depth: 0 });
          for (const group of ['muscles', 'reps']) {
            const { nodeId } = await cdp.send('DOM.querySelector', {
              nodeId: root.nodeId,
              selector: `#workout_plan_table_body tr[data-exercise-id="${bench.id}"] td[data-group="${group}"]`,
            });
            expect(nodeId, `${mode}: the ${group} cell is in the DOM`).toBeGreaterThan(0);
            const { nodes } = await cdp.send('Accessibility.getPartialAXTree', { nodeId, fetchRelatives: false });
            expect({ ignored: nodes[0]?.ignored, role: nodes[0]?.role?.value }, `${mode}: Chromium exposes the ${group} cell`)
              .toEqual({ ignored: false, role: 'cell' });
          }
          const snapshot = await row.ariaSnapshot();
          await info.attach(`open Plan card aria snapshot, ${theme} ${mode}`, { body: snapshot, contentType: 'text/yaml' });
          const groups: [string, number][] = mode === 'simple'
            ? [['muscles', 3]]
            : [['muscles', 4], ['movement', 2], ['supporting', 2]];
          for (const [group, count] of groups) {
            const fields = await groupedFields(row, group);
            expect(fields.length, `${mode}: the open card renders the ${group} fields`).toBe(count);
            const name = fields.map(([label, value]) => escapeRegExp(label) + ':? ' + escapeRegExp(value)).join(' ');
            expect(fields.every(([label, value]) => label && value), `${mode}: every ${group} field has a label and a value`).toBe(true);
            await expect(row.locator(`td[data-group="${group}"]`), `${mode}: ${group} cell exposes each label and value`)
              .toHaveAccessibleName(new RegExp('^' + name + '$'));
            expect(snapshot, `${mode}: the aria snapshot shows the ${group} cell with its labelled fields inside the row`)
              .toMatch(new RegExp('cell "' + name + '"'));
          }
          for (const [label, value] of [['Min Rep', bench.min_rep_range], ['Max Rep', bench.max_rep_range]] as const) {
            await expect(row.getByRole('button', { name: `Edit ${label}: ${value}`, exact: true })).toBeVisible();
            expect(snapshot, `${mode}: the aria snapshot shows the ${label} control inside the row`)
              .toContain(`button "Edit ${label}: ${value}"`);
          }
          await scanCleanState(page, `open grouped Plan card at 390 px, ${mode}`, theme);
        }
      } finally {
        await planPost(page.request, '/clear_workout_plan');
      }
    });
  }
});

/**
 * Routine Review (#871 criterion 31; Plan v2 traceability row 31). The bar is zero violations,
 * and nothing is added to AXE_REGISTER. State 1 is the mocked populated review with a lower
 * bound, the incomplete marker, the not-counted line, the excluded and unsupported lists and one
 * exercise detail open; state 2 is the error state with Retry. The route scan covers the closed toggle.
 */
const ROUTINE_REVIEW_FAILURE = {
  ok: false, status: 'error', message: 'Failed to build routine review',
  error: { code: 'INTERNAL_ERROR', message: 'Failed to build routine review' },
};
// The detail with an unknown role in the populated mock (plan row 103).
const REVIEW_DETAIL = 'Synthetic Cable Row · 3 sets';
const REVIEW_DETAIL_PANEL = '#routine-review-exercise-103';

/** Serve the mocked populated review, or a 500 while `failing()` is true. */
async function serveRoutineReview(page: Page, failing: () => boolean) {
  await page.route(url => url.pathname === API_ENDPOINTS.ROUTINE_REVIEW, route => failing()
    ? route.fulfill({ status: 500, json: ROUTINE_REVIEW_FAILURE })
    : route.fulfill({ json: { ok: true, status: 'success', data: reviewMocks.payloads.populated } }));
}

/*
 * Week preview (#885 criteria 32 and 33; docs/training-advisor-week-preview/PLANNING.md Plan v2,
 * TS-F12). The All review is served from the week_example mock, whose routines are WEEK_A and
 * WEEK_B (tests/test_routine_review_routes.py pins them). Controls are found by role and accessible
 * name from the plan's Interface wording table. Nothing is added to AXE_REGISTER.
 */
const WEEK_A = 'Synthetic Routine A';
const WEEK_B = 'Synthetic Routine B';
const WEEK_PROMPT = "Choose this week's routines: set how many times you'll do each one.";

/** Serve the week_example All review, or a 500 while `failing()` is true. */
async function serveWeekReview(page: Page, failing: () => boolean) {
  await page.route(url => url.pathname === API_ENDPOINTS.ROUTINE_REVIEW, route => failing()
    ? route.fulfill({ status: 500, json: ROUTINE_REVIEW_FAILURE })
    : route.fulfill({ json: { ok: true, status: 'success', data: reviewMocks.payloads.week_example } }));
}

/** Load the Plan page with one row in each week_example routine, so both routines have tabs. */
async function openWeekExampleReview(page: Page) {
  await addPlanRow(page.request, WEEK_A, 'Bench Press');
  await addPlanRow(page.request, WEEK_B, 'Bench Press');
  await loadPlan(page);
  await waitForWorkoutPlanReady(page);
}

function weekCount(region: Locator, routine: string) {
  return region.getByRole('spinbutton', { name: `Times this week: ${routine}`, exact: true });
}

/** Press `key` until `target` holds focus, as a keyboard user reaches it, and fail if it never does. */
async function pressUntilFocused(page: Page, target: Locator, key: 'Tab' | 'Shift+Tab') {
  for (let presses = 0; presses < 40; presses += 1) {
    if (await target.evaluate(node => node === document.activeElement)) break;
    await page.keyboard.press(key);
  }
  await expect(target).toBeFocused();
}

test.describe('Routine Review accessibility', () => {
  // The error state is reached by answering the review with a mocked 500. The review sends no
  // retries, so each failed request logs each line once. A routine tab's review is a POST; the
  // All review behind the week preview is a GET (#885, TS-F2).
  test.use({ consoleAllowlist: { expected: [
    {
      match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
      reason: 'Chromium reports the deliberately mocked 500 from /api/routine_review',
    }, {
      match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/api\/routine_review, method: POST, status: 500, error: Object\}$/,
      reason: 'fetch-wrapper.js reports the mocked 500 for the routine review',
    }, {
      match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/api\/routine_review, method: POST, error: Object\}$/,
      reason: 'fetch-wrapper.js reports the final failure of the routine review request',
    }, {
      match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/api\/routine_review, method: GET, status: 500, error: Object\}$/,
      reason: 'fetch-wrapper.js reports the mocked 500 for the All review behind the week preview',
    }, {
      match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/api\/routine_review, method: GET, error: Object\}$/,
      reason: 'fetch-wrapper.js reports the final failure of the All review behind the week preview',
    },
  ] } });

  for (const theme of ['light', 'dark'] as const) {
    test(`axe: the week preview's opening prompt, raised counts and a failed refresh (${theme})`, async ({ page }) => {
      // #885 criterion 33; TS-F12: the prompt and a raised-count state with totals, from week_example.
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.addInitScript(active => localStorage.setItem('darkMode', String(active === 'dark')), theme);
      let failing = false;
      await serveWeekReview(page, () => failing);
      await planPost(page.request, '/clear_workout_plan');
      try {
        await openWeekExampleReview(page);
        await setThemeAndSettle(page, theme);
        const toggle = page.locator('#routine-review-toggle');
        const region = page.locator('#routine-review');
        await routineTab(page, 'all').click();
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await toggle.click();
        await expect(region).toHaveAttribute('data-review-state', 'ready');
        const preview = region.getByRole('button', { name: 'Preview a week', exact: true });
        await expect(preview).toHaveAttribute('aria-expanded', 'false');
        await preview.click();
        await expect(preview).toHaveAttribute('aria-expanded', 'true');
        await expect(region).toContainText(WEEK_PROMPT);
        await expect(weekCount(region, WEEK_A)).toHaveValue('0');
        await setThemeAndSettle(page, theme);
        await scanCleanState(page, 'week preview opening prompt', theme);

        // Raised counts: totals with the incomplete line, the not-counted line and the scaled row lines.
        for (const [routine, count] of [[WEEK_A, 2], [WEEK_B, 1]] as const) {
          await weekCount(region, routine).fill(String(count));
          await weekCount(region, routine).press('Enter');
        }
        for (const text of ['12 prescribed sets', 'Incomplete review', '4 sets not counted toward muscle credits', `${WEEK_A} × 2`]) {
          await expect(region).toContainText(text);
        }
        await setThemeAndSettle(page, theme);
        await scanCleanState(page, 'week preview with raised counts', theme);

        // A failed refresh on All keeps the counts beside Retry.
        failing = true;
        await page.evaluate(() => document.dispatchEvent(new CustomEvent('workout-plan:volume-affecting-change', {
          detail: { reason: 'e2e-week-preview-error' },
        })));
        await expect(region).toHaveAttribute('data-review-state', 'error');
        await expect(region.getByRole('button', { name: 'Retry', exact: true })).toBeVisible();
        await expect(weekCount(region, WEEK_A)).toHaveValue('2');
        await setThemeAndSettle(page, theme);
        await scanCleanState(page, 'week preview after a failed refresh', theme);
      } finally {
        await planPost(page.request, '/clear_workout_plan');
      }
    });
  }

  test('keyboard: open the week preview, step and type counts with focus kept and nothing announced while typing', async ({ page }) => {
    // #885 criterion 32; Plan v2 D3 "Commit and focus" and AR-1.
    await serveWeekReview(page, () => false);
    await planPost(page.request, '/clear_workout_plan');
    try {
      await openWeekExampleReview(page);
      const toggle = page.locator('#routine-review-toggle');
      const region = page.locator('#routine-review');
      const status = region.getByRole('status');
      await routineTab(page, 'all').focus();
      await page.keyboard.press('Enter');
      await expect(routineTab(page, 'all')).toHaveAttribute('aria-selected', 'true');
      await pressUntilFocused(page, toggle, 'Tab');
      await page.keyboard.press('Enter');
      await expect(region).toHaveAttribute('data-review-state', 'ready');

      const preview = region.getByRole('button', { name: 'Preview a week', exact: true });
      await expect(preview).toHaveAttribute('aria-expanded', 'false');
      await pressUntilFocused(page, preview, 'Tab');
      await page.keyboard.press('Enter');
      await expect(preview).toHaveAttribute('aria-expanded', 'true');
      await expect(region).toContainText(WEEK_PROMPT);

      // Each count is reached in the list's order and stepped with the arrow keys; focus stays put.
      const countA = weekCount(region, WEEK_A);
      const countB = weekCount(region, WEEK_B);
      await pressUntilFocused(page, countA, 'Tab');
      await page.keyboard.press('ArrowUp');
      await expect(countA).toHaveValue('1');
      await expect(status).toHaveText('Week preview updated: 5 prescribed sets.');
      await expect(region).toContainText('5 prescribed sets');
      await expect(countA).toBeFocused();
      await expect(countA, 'a count input is not a disclosure (AR-1)').not.toHaveAttribute('aria-expanded');

      // Typing changes no live text until the value is committed, then announces the new total.
      await status.evaluate(node => {
        const changes = { count: 0 };
        (window as unknown as { weekStatusChanges?: typeof changes }).weekStatusChanges = changes;
        new MutationObserver(records => { changes.count += records.length; })
          .observe(node, { childList: true, characterData: true, subtree: true });
      });
      await page.keyboard.press('Control+A');
      await page.keyboard.type('2');
      await expect(countA).toHaveValue('2');
      expect(await page.evaluate(() => (window as unknown as { weekStatusChanges: { count: number } }).weekStatusChanges.count),
        'the status line does not change while a value is being typed').toBe(0);
      await expect(status).toHaveText('Week preview updated: 5 prescribed sets.');
      await page.keyboard.press('Enter');
      await expect(status).toHaveText('Week preview updated: 10 prescribed sets.');
      await expect(region).toContainText('10 prescribed sets');
      await expect(countA).toBeFocused();

      await pressUntilFocused(page, countB, 'Tab');
      await page.keyboard.press('ArrowUp');
      await expect(countB).toHaveValue('1');
      await expect(status).toHaveText('Week preview updated: 12 prescribed sets.');
      await expect(countB).toBeFocused();

      // The preview closes and reopens from the keyboard with its counts.
      await pressUntilFocused(page, preview, 'Shift+Tab');
      await page.keyboard.press('Enter');
      await expect(preview).toHaveAttribute('aria-expanded', 'false');
      await expect(countA).toBeHidden();
      await expect(preview).toBeFocused();
      await page.keyboard.press('Enter');
      await expect(preview).toHaveAttribute('aria-expanded', 'true');
      await expect(countA).toHaveValue('2');
      await expect(countB).toHaveValue('1');
      await expect(region).toContainText('12 prescribed sets');
    } finally {
      await planPost(page.request, '/clear_workout_plan');
    }
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`axe: Routine Review populated with an exercise detail open, and its error state with Retry (${theme})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.addInitScript(active => localStorage.setItem('darkMode', String(active === 'dark')), theme);
      let failing = false;
      await serveRoutineReview(page, () => failing);
      await planPost(page.request, '/clear_workout_plan');
      try {
        await addPlanRow(page.request, reviewMocks.routines.a, 'Bench Press');
        await loadPlan(page);
        await waitForWorkoutPlanReady(page);
        await setThemeAndSettle(page, theme);
        const toggle = page.locator('#routine-review-toggle');
        const region = page.locator('#routine-review');
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await toggle.click();
        await expect(region).toHaveAttribute('data-review-state', 'ready');
        for (const text of [
          'Biceps — at least 2 credits', 'Incomplete review', 'not counted toward muscle credits',
          'Not counted: mobility or recovery', 'Not counted: format not supported',
        ]) {
          await expect(region).toContainText(text);
        }
        const detail = region.getByRole('button', { name: REVIEW_DETAIL, exact: true });
        await detail.click();
        await expect(detail).toHaveAttribute('aria-expanded', 'true');
        await expect(page.locator(REVIEW_DETAIL_PANEL)).toBeVisible();
        await setThemeAndSettle(page, theme);
        await scanCleanState(page, 'Routine Review populated with an exercise detail open', theme);

        // State 2: an in-page refresh that fails.
        failing = true;
        await page.evaluate(() => document.dispatchEvent(new CustomEvent('workout-plan:volume-affecting-change', {
          detail: { reason: 'e2e-routine-review-error' },
        })));
        await expect(region).toHaveAttribute('data-review-state', 'error');
        await expect(region.getByRole('button', { name: 'Retry', exact: true })).toBeVisible();
        await setThemeAndSettle(page, theme);
        await scanCleanState(page, 'Routine Review error with Retry', theme);
      } finally {
        await planPost(page.request, '/clear_workout_plan');
      }
    });
  }

  test('keyboard: open the review, open and close an exercise detail, close the review, and Retry', async ({ page }) => {
    let failing = false;
    await serveRoutineReview(page, () => failing);
    await planPost(page.request, '/clear_workout_plan');
    try {
      await addPlanRow(page.request, reviewMocks.routines.a, 'Bench Press');
      await loadPlan(page);
      await waitForWorkoutPlanReady(page);
      const toggle = page.locator('#routine-review-toggle');
      const region = page.locator('#routine-review');
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await toggle.focus();
      await page.keyboard.press('Enter');
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(toggle).toBeFocused();

      const detail = region.getByRole('button', { name: REVIEW_DETAIL, exact: true });
      const panel = page.locator(REVIEW_DETAIL_PANEL);
      await pressUntilFocused(page, detail, 'Tab');
      await page.keyboard.press('Enter');
      await expect(detail).toHaveAttribute('aria-expanded', 'true');
      await expect(panel).toBeVisible();
      await expect(detail).toBeFocused();
      await page.keyboard.press('Space');
      await expect(detail).toHaveAttribute('aria-expanded', 'false');
      await expect(panel).toBeHidden();

      await pressUntilFocused(page, toggle, 'Shift+Tab');
      await page.keyboard.press('Enter');
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await expect(region).toBeHidden();
      await expect(toggle).toBeFocused();

      failing = true;
      await page.keyboard.press('Enter');
      await expect(region).toHaveAttribute('data-review-state', 'error');
      const retry = region.getByRole('button', { name: 'Retry', exact: true });
      await pressUntilFocused(page, retry, 'Tab');
      failing = false;
      await page.keyboard.press('Enter');
      await expect(region).toHaveAttribute('data-review-state', 'ready');
      await expect(page.locator('#routine-review-heading'), 'focus moves to the heading, never to <body>').toBeFocused();
    } finally {
      await planPost(page.request, '/clear_workout_plan');
    }
  });
});

test.describe('Home revealed Erase accessibility', () => {
  for (const theme of ['light', 'dark'] as const) {
    for (const viewport of [{ width: 320, height: 568 }, { width: 1440, height: 900 }]) {
      test(`axe: Home revealed deciding, pending, receipt and unknown (${theme}, ${viewport.width}px)`,
        async ({ page, baseURL }, info) => {
          const scan = async (state: string, scope?: string) => {
            const builder = new AxeBuilder({ page }).withTags(AXE_TAGS);
            if (scope) builder.include(scope);
            const result = await builder.analyze();
            expect(result.testEngine.version).toMatch(/^4\.14\./);
            expect(result.passes.length, `${state} ran axe against the revealed surface`).toBeGreaterThan(0);
            const violations = result.violations.map(rule => ({ rule: rule.id, nodes: rule.nodes.length,
              selectors: rule.nodes.map(node => node.target) }));
            await info.attach(`Home axe ${state}`, { body: JSON.stringify({ engine: result.testEngine.version,
              evaluatedRules: result.passes.map(rule => rule.id), violations }, null, 2), contentType: 'application/json' });
            expect.soft(violations, `${state} rules and selectors`).toEqual([]);
          };
          const held = holdGate();
          const incoming = holdGate();
          const requests = await mockErase(page, baseURL!, async (route, attempt) => {
            if (attempt === 0) {
              incoming.release();
              await held.wait;
              await route.fulfill({ json: eraseSuccess(TEST_SNAPSHOT) });
            } else {
              await route.fulfill({ json: { ok: true, status: 'success', data: {} } });
            }
          });
          try {
            await loadHome(page, baseURL!, viewport.width, viewport.height, theme);
            await openErase(page);
            const deciding = await readDialogGeometry(page);
            expectDialogTargets(deciding);
            if (viewport.width === 320) expect.soft(deciding.body.scroll).toBeGreaterThan(deciding.body.client);
            await scan('deciding', '#eraseDataModal');
            await confirmErase(page).click();
            await incoming.wait;
            await expect(erasePending(page)).toBeVisible();
            expectDialogTargets(await readDialogGeometry(page));
            const pendingDialog = await eraseModal(page).evaluateHandle(dialog => dialog);
            try {
              await scan('pending', '#eraseDataModal');
              expect(await pendingDialog.evaluate(dialog => dialog === document.getElementById('eraseDataModal')),
                'the pending scan finishes on the same confirmation element').toBe(true);
              await expect(eraseModal(page)).toHaveClass(/\bshow\b/);
              await expect(erasePending(page)).toBeVisible();
            } finally {
              await pendingDialog.dispose();
            }
            const before = await documentBoot(page);
            const reloaded = nextDocument(page);
            held.release();
            await verifyReload(page, before, reloaded);
            await expect(eraseReceipt(page)).toBeVisible();
            await scan('reloaded receipt');

            await page.goto(ROUTES.HOME);
            await openErase(page);
            await confirmErase(page).click();
            await expect(eraseModal(page)).toBeHidden();
            await expect(eraseUnknown(page)).toBeVisible();
            await scan('unknown');
            expect(requests).toHaveLength(2);
          } finally {
            held.release();
          }
        });
    }
  }
});

test.describe('Profile revealed accessibility', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: Profile empty, phone cards and tablet table (${theme})`, async ({ page }, info) => {
      await page.addInitScript(activeTheme => {
        localStorage.setItem('darkMode', String(activeTheme === 'dark'));
        localStorage.setItem('ui-scale-level', '6');
      }, theme);
      const open = async (width: number, populated: boolean) => {
        await page.setViewportSize({ width, height: width === 768 ? 1024 : 900 });
        await page.unroute(`**${PROFILE_DASHBOARD}`);
        await serveProfileDashboard(page, populated);
        const loading = page.waitForResponse(`**${PROFILE_DASHBOARD}`);
        await page.goto(ROUTES.USER_PROFILE);
        expect((await loading).ok()).toBe(true);
        const profile = page.getByTestId('user-profile-page');
        await expect(profile.locator('[data-bodymap-pane="back"] svg')).toHaveCount(1);
        if (populated) await expect(profile.getByText(LONG_EXERCISE, { exact: true })).toBeVisible();
        else await expect(profile.locator('[data-learned-empty]')).toBeVisible();
        await setThemeAndSettle(page, theme);
        return profile;
      };
      const scan = async (state: string) => {
        const result = await new AxeBuilder({ page }).include('#user-profile').withTags(AXE_TAGS).analyze();
        expect(result.testEngine.version).toMatch(/^4\.14\./);
        expect(result.passes.length).toBeGreaterThan(0);
        await info.attach(`axe-profile-${state}-${theme}`, {
          body: JSON.stringify(result.violations, null, 2), contentType: 'application/json',
        });
        expect.soft(result.violations.map(rule => ({ id: rule.id, nodes: rule.nodes.length })),
          `Profile ${state} (${theme})`).toEqual([]);
      };

      await open(1440, false);
      await scan('hydrated-empty');
      const phone = await open(390, true);
      await phone.locator('[data-bodymap-side="back"]').click();
      await expect(phone.locator('[data-bodymap-pane="back"] svg')).toBeVisible();
      await scan('phone-populated-back');
      const tablet = await open(768, true);
      await tablet.locator('summary').filter({ hasText: 'How does this work?' }).press('Enter');
      await expect(tablet.locator('details[open]')).toBeVisible();
      await expect(tablet.getByRole('columnheader', { name: 'Action' })).toBeVisible();
      await scan('tablet-populated-formulas');
    });
  }
});

test.describe('Volume Splitter production accessibility', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: Volume initial, populated, calculated and real confirmation (${theme})`, async ({ page }, { config }) => {
      requireIsolatedFixtureServer(config);
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.addInitScript(() => localStorage.setItem('ui-scale-level', '6'));
      const open = async () => {
        await page.goto(ROUTES.VOLUME_SPLITTER);
        await waitForVolumeSplitterReady(page);
        await setThemeAndSettle(page, theme);
      };
      await open();
      await scanCleanState(page, 'Volume Splitter initial', theme);
      const id = await saveVolumeFixture(page.request, VOLUMES.basic, true);
      try {
        await open();
        await expect(historyDelete(page, id)).toBeVisible();
        await scanCleanState(page, 'Volume Splitter populated History', theme);
        for (const mode of ['basic', 'advanced'] as const) {
          await renderVolume(page, mode);
          await scanCleanState(page, `Volume Splitter calculated ${mode}`, theme);
          await expectDistributionKeyboardScroll(page);
        }
        const modal = await observeVolumeModal(page, historyDelete(page, id), 'shown');
        await expect(modal).toHaveAccessibleName('Delete Volume Plan');
        await scanCleanState(page, 'Volume Splitter real confirmation', theme);
        await observeVolumeModal(page, modal.getByRole('button', { name: 'Cancel' }), 'hidden');
      } finally {
        await deleteVolumeFixtures(page.request, [id]);
      }
    });
  }
});

test.describe('Volume Splitter revealed Retry accessibility', () => {
  test.use({ consoleAllowlist: { expected: [
    {
      match: 'Failed to load resource: the server responded with a status of 500 (Internal Server Error)',
      reason: 'The test deliberately intercepts one Calculate with an HTTP 500 response',
    }, {
      match: /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/api\/calculate_volume, method: POST, status: 500, error: Object\}$/,
      reason: 'The shared wrapper reports the test Calculate response',
    }, {
      match: /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/api\/calculate_volume, method: POST, error: Object\}$/,
      reason: 'The shared wrapper reports the final intercepted Calculate error',
    }, {
      match: /^Volume calculation: request failed \{code: INTERNAL_ERROR, message: Failed to calculate volume, requestId: req_\d+_[a-z0-9]+\}$/,
      reason: 'The Volume module handles the deliberately failed Calculate',
    },
  ] } });

  for (const theme of ['light', 'dark'] as const) {
    test(`axe: Volume inline Retry and recovery (${theme})`, async ({ page }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.addInitScript(() => localStorage.setItem('ui-scale-level', '6'));
      await page.goto(ROUTES.VOLUME_SPLITTER);
      await waitForVolumeSplitterReady(page);
      await setThemeAndSettle(page, theme);
      // Use the genuine initial zero-volume calculation. Slider edits would
      // leave an automatic calculation that could consume the failure fixture.
      await calculateVolume(page);
      await expect(page.locator('.results-section')).toBeVisible();
      const message = 'Failed to calculate volume';
      // Fail one Calculate after showing actual results to reveal the real Retry surface.
      await page.route(`**${CALCULATE_VOLUME}`, route => route.fulfill({ status: 500, json: {
        ok: false, status: 'error', message, error: { code: 'INTERNAL_ERROR', message },
      } }), { times: 1 });
      const failed = page.waitForResponse(response => new URL(response.url()).pathname === CALCULATE_VOLUME && response.status() === 500);
      await page.locator('#calculate-volume').click();
      expect((await failed).request().method()).toBe('POST');
      const retry = page.getByTestId('volume-calculate-retry');
      await expect(retry).toBeVisible();
      await expect(retry).toHaveAccessibleName(/Retry/);
      await expect(page.locator('.results-section')).toBeHidden();
      const heading = page.getByRole('heading', { name: 'Calculation failed', exact: true });
      await expect(heading).toBeVisible();
      const paint = await heading.evaluate(element => {
        const probe = document.createElement('span');
        probe.style.cssText = 'display: none; color: var(--ui-danger)';
        element.append(probe);
        const colors = { heading: getComputedStyle(element).color, danger: getComputedStyle(probe).color };
        probe.remove();
        return colors;
      });
      expect.soft(paint.heading, `Calculation failed heading resolves the danger token in ${theme}`).toBe(paint.danger);
      await page.mouse.move(1, 1);
      const toast = page.locator('#liveToast');
      await expect(toast).toHaveClass(/\bshow\b/);
      await expect(toast).not.toHaveClass(/\bshowing\b/);
      const toastRetry = toast.getByRole('button', { name: 'Retry volume calculation', exact: true });
      await retry.scrollIntoViewIfNeeded();
      for (const [surface, control] of [['inline Retry', retry], ['error toast Retry', toastRetry]] as const) {
        const contrast = await readVolumeTextContrast(control);
        expect.soft(contrast.sampleCount, `${surface} paints text in ${theme}`).toBeGreaterThan(0);
        expect.soft(contrast.minimum, `${surface} contrast in ${theme} (${contrast.foreground})`).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
      }
      await scanCleanState(page, 'Volume Splitter revealed Retry', theme);
      await retry.focus();
      await page.keyboard.press('Enter');
      await expect(retry).toHaveCount(0);
      await expect(page.locator('.results-section')).toBeVisible();
    });
  }
});

test.describe('Progression production accessibility', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: Progression selected, both goal dialogs and empty (${theme})`, async ({ page }) => {
      test.setTimeout(60_000);
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.addInitScript(() => localStorage.setItem('ui-scale-level', '6'));

      async function scan(state: string) {
        const results = await new AxeBuilder({ page }).withTags(AXE_TAGS).analyze();
        expect(results.testEngine.version).toMatch(/^4\.14\./);
        expect(results.passes.length).toBeGreaterThan(0);
        expect.soft(results.violations.map(rule => ({
          id: rule.id, nodes: rule.nodes.map(node => node.target),
        })), `whole document: Progression ${state} ${theme}`).toEqual([]);
      }

      await withScoredBench(page.request, async () => {
        const ids: number[] = [];
        try {
          for (const goal of CONTROL_GOALS) ids.push(await addGoal(page.request, goal));
          await page.goto(ROUTES.PROGRESSION);
          await waitForPageReady(page);
          await setThemeAndSettle(page, theme);
          await expect(page.locator('html')).toHaveAttribute('data-scale', '6');
          await expect.soft(chooser(page)).toHaveAccessibleName('Select Exercise to Progress', { timeout: 500 });
          const response = await selectExercise(page, BENCH);
          expect(response.data.map(suggestion => suggestion.type)).toEqual(SIX_SUGGESTION_TYPES);
          await expect(suggestionCards(page)).toHaveCount(6);
          await expect(goalRows(page)).toHaveCount(5);
          await expect(goalsPanel(page).getByText('In Progress', { exact: true })).toHaveCount(5);
          expect.soft(await page.locator('main').getByRole('heading', { level: 1 }).allTextContents()).toEqual(['Progression Plan']);
          expect.soft(await page.locator('main').getByRole('heading', { level: 2 }).allTextContents()).toEqual([
            'Select Exercise to Progress', 'Progression Suggestions', 'Current Goals',
          ]);
          await scan('selected');

          const weight = suggestionCards(page).nth(3).getByRole('button');
          const setDialog = page.locator('#goalSettingModal');
          const goalShown = waitForBootstrapModalEvent(page, '#goalSettingModal', 'shown.bs.modal');
          await weight.click();
          await goalShown;
          await expect(setDialog).toBeVisible();
          await expect.soft(setDialog).toHaveAccessibleName('Set Weight Goal', { timeout: 500 });
          await expect(page.locator('.modal-backdrop')).toHaveCount(0);
          await expect(weight).toBeVisible();
          await expect(setDialog, 'scan the fully opaque goal dialog').toHaveCSS('opacity', '1');
          await scan('weight dialog');
          const goalHidden = waitForBootstrapModalEvent(page, '#goalSettingModal', 'hidden.bs.modal');
          await setDialog.locator('#closeGoalModal').click();
          await goalHidden;
          await expect(setDialog).toBeHidden();

          const deleteDialog = page.locator('#deleteGoalModal');
          const deleteShown = waitForBootstrapModalEvent(page, '#deleteGoalModal', 'shown.bs.modal');
          await goalRow(page, ids[0]).getByRole('button', { name: 'Remove' }).click();
          await deleteShown;
          await expect(deleteDialog).toBeVisible();
          await expect.soft(deleteDialog).toHaveAccessibleName('Delete Goal', { timeout: 500 });
          await expect(page.locator('.modal-backdrop.show')).toHaveCount(1);
          await expect(deleteDialog, 'scan the fully opaque delete dialog').toHaveCSS('opacity', '1');
          await scan('delete dialog');
          const deleteHidden = waitForBootstrapModalEvent(page, '#deleteGoalModal', 'hidden.bs.modal');
          await deleteDialog.getByRole('button', { name: 'Cancel' }).click();
          await deleteHidden;
          await expect(deleteDialog).toBeHidden();

          await removeGoals(page.request, ids);
          await page.reload();
          await waitForPageReady(page);
          await setThemeAndSettle(page, theme);
          await expect(goalRows(page)).toHaveCount(0);
          await expect.soft(goalsPanel(page).getByText('No current goals.', { exact: true })).toBeVisible({ timeout: 500 });
          await scan('empty');
        } finally {
          await removeGoals(page.request, ids);
        }
      });
    });
  }
});

/**
 * Three states the routes above cannot reach.
 *
 * Each is scanned in light only, which is what the plan approved ("11 routes ×
 * 2 themes + 3 deterministic states"). Dark-theme contrast for these same
 * surfaces is scored by the route scans above; what is *not* covered is
 * dark-theme contrast of the state-specific chrome, and that gap is recorded as
 * register row X14 rather than implied to be covered.
 */
test.describe('Axe — deterministic states', () => {
  test('axe state: modal open', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await waitForWorkoutPlanReady(page);

    await moreButton(page).click();
    const generateBtn = page.locator('#generate-plan-btn');
    await expect(generateBtn).toBeVisible();
    await expect(generateBtn).toBeEnabled();

    const shownPromise = waitForBootstrapModalEvent(page, '#generatePlanModal', 'shown.bs.modal');
    await generateBtn.click();
    await shownPromise;
    await expect(page.locator('#generatePlanModal')).toBeVisible();

    await expectRegisteredAxeViolations(page, 'state:modal-open');
  });

  test('axe state: required-field validation error', async ({ page }) => {
    await page.goto(ROUTES.WORKOUT_PLAN);
    await waitForPageReady(page);
    await waitForWorkoutPlanReady(page);

    // Submitting with nothing selected returns before any network call
    // (workout-plan-add-exercise.js), so this writes nothing to the DB.
    await page.locator(SELECTORS.ADD_EXERCISE_BTN).click();
    await expectToast(page, /please select/i);
    await expect(page.locator('.is-invalid-required:visible').first()).toBeVisible();

    await expectRegisteredAxeViolations(page, 'state:validation-error');

    // The toast auto-dismisses on a timer. If it expired mid-scan the live
    // region was not in the DOM axe saw, and the registered count would be
    // recording a race. Fail loudly instead of drifting.
    await expect(
      page.locator(SELECTORS.TOAST),
      'the validation toast dismissed before the axe scan finished, so the scanned DOM ' +
        'was not the state this test claims to cover'
    ).toBeVisible();
  });

  test('axe state: populated data table', async ({ page }) => {
    await page.goto(ROUTES.WEEKLY_SUMMARY);
    await waitForPageReady(page);

    // Runtime DOM injection, never a write: axe's table rules are structural
    // (`th-has-data-cells` and `td-has-header` both need data cells, and
    // `td-has-header` needs a table larger than 3×3), and the functional seed
    // wipes user state, so every summary table ships to this gate with nothing
    // but an empty-state message row. With zero data rows those rules are
    // unreachable — the same blind spot that let the field-separator defect
    // survive a full screenshot matrix.
    //
    // The cells are synthetic but the *colours* are not: they inherit the
    // production `td` and backdrop, so scoring their contrast measures shipped
    // tokens against real table-cell text, which no other check reaches on a
    // wiped seed. They deliberately stay plain text rather than reproducing the
    // last column's production `.volume-badge`; that badge, including the
    // medium-orange variant, is outside this structural-table scan.
    const injected = await page.evaluate(() => {
      const table = document.querySelector('table:has(#weekly-summary-table)');
      if (!table) return { headers: 0, rows: 0 };

      const headers = Array.from(table.querySelectorAll('thead th'));
      const body = table.querySelector('tbody') ?? table.appendChild(document.createElement('tbody'));
      const dataRows = () =>
        Array.from(body.querySelectorAll('tr')).filter((r) => r.querySelectorAll('td').length > 1);

      // Three, so the table clears `td-has-header`'s "larger than 3 by 3" gate
      // with the header row counted.
      while (dataRows().length < 3) {
        const row = document.createElement('tr');
        for (const header of headers) {
          const cell = document.createElement('td');
          // Production renders this attribute; the responsive card layout reads
          // it, so omitting it would scan a table this app never paints.
          cell.setAttribute('data-label', (header.textContent || '').trim());
          cell.textContent = '1.0';
          row.appendChild(cell);
        }
        body.appendChild(row);
      }
      return { headers: headers.length, rows: dataRows().length };
    });

    // A missing table would leave nothing injected and the scan would pass
    // against the empty page it was written to avoid.
    expect(injected.headers, 'no volume table on /weekly_summary to populate')
      .toBeGreaterThanOrEqual(3);
    expect(injected.rows, 'fewer than three data rows were injected').toBe(3);

    await expectRegisteredAxeViolations(page, 'state:populated-table');
  });
});

test.describe('Plan redesign acceptance', () => {
  test('More supports click and keyboard, ordered items, Escape and modal focus return', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loadPlan(page);
    const more = moreButton(page);
    await expect(more, 'the header has a More menu trigger').toHaveAttribute('aria-haspopup', 'menu');
    await expect(planHeader(page).getByRole('button', { name: 'Export to workout log' })).toBeVisible();
    for (const selector of ['[data-testid="export-excel-btn"]', '#load-program-btn', '#generate-plan-btn', '#clear-plan-btn']) {
      await expect(page.locator(selector)).toBeHidden();
    }
    const menu = page.getByRole('menu').filter({ has: page.getByRole('menuitem', { name: /Clear Plan/ }) });
    const items = menu.getByRole('menuitem');
    const order = ['Export All Tables', 'Backup Center', 'Generate Starter Plan', 'Clear Plan'];
    await more.click();
    await expect(items).toHaveText(order);
    await page.keyboard.press('Escape');
    await expect(menu).toBeHidden();
    await expect(more).toBeFocused();

    for (const key of ['Enter', 'Space', 'ArrowDown']) {
      await more.focus();
      await page.keyboard.press(key);
      await expect(more).toHaveAttribute('aria-expanded', 'true');
      await expect(items).toHaveText(order);
      await expect(items.first()).toBeFocused();
      await page.keyboard.press('ArrowDown');
      await expect(items.nth(1)).toBeFocused();
      await page.keyboard.press('ArrowUp');
      await expect(items.first()).toBeFocused();
      await page.keyboard.press('Escape');
      await expect(menu).toBeHidden();
      await expect(more).toHaveAttribute('aria-expanded', 'false');
      await expect(more).toBeFocused();
    }

    await more.press('ArrowDown');
    await items.last().click();
    const modal = page.locator('#clearPlanModal');
    await expect(menu).toBeHidden();
    await expect(modal).toBeVisible();
    await modal.getByRole('button', { name: 'Cancel' }).click();
    await expect(modal).toBeHidden();
    await expect(more).toBeFocused();
  });
});


test.describe('Populated Summary and Fatigue accessibility', () => {
  for (const route of [ROUTES.WEEKLY_SUMMARY, ROUTES.SESSION_SUMMARY, ROUTES.FATIGUE]) {
    test('axe production rows and panels on ' + route, async ({page}) => {
      await page.setViewportSize({width:1440,height:900});
      const request = page.request;
      await planPost(request,'/clear_workout_plan');
      try {
        await addPlanRow(request,'Axe press and squat',BENCH,{sets:3});
        await addPlanRow(request,'Axe press and squat',SQUAT,{sets:7});
        await addPlanRow(request,'Axe back',ROW,{sets:4});
        const xhr = route === ROUTES.FATIGUE ? null : summaryResponse(page,route,'total');
        const html = await page.goto(route);
        if (xhr) {
          expect(await html!.text()).toContain('lateral-head-triceps');
          const data = (await (await xhr).json()).data;
          expect(data.isolated_muscles.some((row:{isolated_muscle:string})=>row.isolated_muscle === 'lateral-head-triceps')).toBe(true);
          const weekly = route === ROUTES.WEEKLY_SUMMARY;
          const id = weekly ? '#weekly-summary-table' : '#session-summary-table';
          const table = page.locator('table').filter({has:page.locator(id)});
          await expect(table).toBeVisible();
          const rows = table.locator('tbody tr:visible').filter({has:page.locator('td[data-raw-value]')});
          const expected = data[weekly ? 'weekly_summary' : 'session_summary'];
          expect(new Set(expected.map((r:{muscle_group:string})=>r.muscle_group)).size).toBeGreaterThanOrEqual(3);
          await expect(rows).toHaveCount(expected.length);
          expect(await table.locator('th[scope=col]:visible').count()).toBeGreaterThan(3);
          for (const muscle of ['Chest','Quadriceps','Latissimus Dorsi']) {
            const row = rows.filter({has:page.locator('[data-raw-value="' + muscle + '"]')}).first();
            await expect(row).toBeVisible();
            expect(await row.locator('td:visible').count()).toBeGreaterThan(3);
          }
          if (weekly) {
            await expect(page.locator('#pattern-coverage-container')).toContainText('Axe back');
            const scoped = await new AxeBuilder({page}).include('table:has(#weekly-summary-table)').withTags(AXE_TAGS).analyze();
            expect(scoped.passes.length).toBeGreaterThan(0);
            expect(scoped.violations).toEqual([]);
          }
        } else {
          await expect(page.getByTestId('fatigue-page')).toHaveAttribute('data-heatmap-state','ready');
          await expect(page.getByTestId('fatigue-muscle-bar').first()).toBeVisible();
        }
        for (const theme of ['light','dark'] as const) {
          await setThemeAndSettle(page,theme);
          const results = await new AxeBuilder({page}).withTags(AXE_TAGS).analyze();
          expect(results.passes.length).toBeGreaterThan(0);
          expect.soft(results.violations.map(r=>[r.id,r.nodes.map(n=>n.target)]), route + ':' + theme).toEqual([]);
        }
      } finally { await planPost(request,'/clear_workout_plan'); }
    });
  }
});
