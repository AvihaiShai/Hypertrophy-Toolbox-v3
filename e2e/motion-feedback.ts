import type { Locator, Page, TestInfo } from '@playwright/test';
import { expect } from './strict-fixtures';

type Paint = {
  rect: number[];
  visible: boolean;
  animation: string;
  transform: string;
  opacity: string;
  shadow: string;
  background: string;
  backgroundPosition: string;
  outline: string;
  filter: string;
  color: string;
  focused: boolean;
};

type Frame = {
  time: number;
  rendered: Record<string, Paint>;
  scroll: number;
  focus: string;
  theme: string;
  themeGuard: boolean;
  trustedInput: boolean;
};

type MeterWindow = Window & { motionFeedback?: Frame[]; stopMotionFeedback?: () => void };

function installMeter(selectors: string[]) {
  const win = window as MeterWindow;
  win.stopMotionFeedback?.();
  let running = true;
  let input = false;
  const trusted = (event: Event) => { if (event.isTrusted) input = true; };
  const inputEvents = ['click', 'keydown', 'input', 'dragstart'];
  for (const event of inputEvents) document.addEventListener(event, trusted, true);
  const frames: Frame[] = [];
  win.motionFeedback = frames;
  win.stopMotionFeedback = () => {
    running = false;
    for (const event of inputEvents) document.removeEventListener(event, trusted, true);
  };
  const collect = (time: number) => {
    if (!running) return;
    const rendered: Record<string, Paint> = {};
    for (const selector of selectors) {
      const node = document.querySelector(selector);
      if (!node) continue;
      const style = getComputedStyle(node);
      const { x, y, width, height } = node.getBoundingClientRect();
      rendered[selector] = {
        rect: [x, y, width, height],
        visible: width > 0 && height > 0 && node.checkVisibility({ checkVisibilityCSS: true }),
        animation: style.animationName,
        transform: style.transform,
        opacity: style.opacity,
        shadow: style.boxShadow,
        background: style.backgroundColor,
        backgroundPosition: style.backgroundPosition,
        outline: style.outline,
        filter: style.filter,
        color: style.color,
        focused: node === document.activeElement,
      };
    }
    frames.push({
      time,
      rendered,
      scroll: window.scrollY,
      focus: (document.activeElement as HTMLElement | null)?.id || '',
      theme: document.documentElement.dataset.theme || '',
      themeGuard: document.documentElement.classList.contains('theme-animating'),
      trustedInput: input,
    });
    if (frames.length >= 600) win.stopMotionFeedback?.();
    if (running) requestAnimationFrame(collect);
  };
  requestAnimationFrame(collect);
}

export async function armMotion(page: Page, selectors: string[]) {
  await page.evaluate(installMeter, selectors);
  await page.waitForFunction(() => ((window as MeterWindow).motionFeedback?.length ?? 0) >= 2);
}

export async function armColdMotion(page: Page, selectors: string[]) {
  await page.addInitScript(installMeter, selectors);
}

export async function readMotion(page: Page, info: TestInfo, label: string) {
  const frames = await page.evaluate(() => new Promise<Frame[]>(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(() =>
      resolve((window as MeterWindow).motionFeedback ?? [])));
  }));
  expect(frames.length, label + ' sampled presentation opportunities').toBeGreaterThan(1);
  await info.attach(label, { body: JSON.stringify(frames), contentType: 'application/json' });
  return frames;
}

export function observed(frames: Frame[], selector: string) {
  const paints = frames.map(frame => frame.rendered[selector]).filter(paint => paint?.visible);
  expect(paints.length, selector + ' was rendered').toBeGreaterThan(1);
  return paints;
}

export function ordinaryWitness(paints: Paint[], name: RegExp, channel: keyof Paint, detector: string) {
  const authored = paints.filter(paint => name.test(paint.animation));
  expect(authored.length, detector + ' named animation').toBeGreaterThanOrEqual(2);
  expect(new Set(authored.map(paint => JSON.stringify(paint[channel]))).size, detector + ' rendered interpolation')
    .toBeGreaterThan(1);
}

export function noNamedMotion(paints: Paint[], name: RegExp, detector: string) {
  expect(paints.map(paint => paint.animation).filter(animation => name.test(animation)), detector).toEqual([]);
}

export function stationaryHover(frames: Frame[], selector: string) {
  const paints = observed(frames, selector);
  const rest = paints[0].rect;
  expect(Math.max(...paints.flatMap(paint => paint.rect.map((value, i) => Math.abs(value - rest[i])))),
    selector + ' stays in place through hover').toBeLessThanOrEqual(0.25);
}

export async function holdRequest(page: Page, pattern: string, method: string) {
  let release!: () => void;
  const held = new Promise<void>(resolve => { release = resolve; });
  let count = 0;
  await page.route(pattern, async route => {
    if (route.request().method() === method) {
      count += 1;
      await held;
    }
    await route.fallback();
  });
  return { release, count: () => count };
}

export async function expectKeyboardPaint(trigger: Locator) {
  await expect(trigger).toBeFocused();
  const paint = await trigger.evaluate(node => {
    const style = getComputedStyle(node);
    return node.matches(':focus-visible') &&
      ((style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) || style.boxShadow !== 'none');
  });
  expect(paint, 'the keyboard focus indicator is painted').toBe(true);
}

export async function expectImmediateDisclosure(
  page: Page, trigger: Locator, panel: string, indicator: string, info: TestInfo, label: string,
) {
  await expect(trigger).toHaveAttribute('aria-expanded', /^(false|true)$/);
  const expands = await trigger.getAttribute('aria-expanded') === 'false';
  await trigger.scrollIntoViewIfNeeded();
  await armMotion(page, [panel, indicator]);
  await trigger.click();
  const region = page.locator(panel);
  await expect(trigger).toHaveAttribute('aria-expanded', String(expands));
  if (expands) await expect(region).toBeVisible();
  else await expect(region).toBeHidden();
  // Allow an authored transition to reach its endpoint, while keeping the first
  // sample after trusted activation available for comparison.
  await trigger.evaluate(async node => {
    const animations = node.getAnimations({ subtree: true })
      .filter(a => Number.isFinite(a.effect?.getComputedTiming().endTime));
    await Promise.allSettled(animations.map(animation => animation.finished));
  });
  const frames = await readMotion(page, info, label);
  const after = frames.filter(frame => frame.trustedInput);
  expect(after.length, label + ' observed trusted activation').toBeGreaterThan(1);
  expect(Boolean(after[0].rendered[panel]?.visible), label + ' region on the first input frame').toBe(expands);
  const icons = observed(after, indicator);
  expect(icons.map(icon => icon.transform), label + ' immediate indicator transform')
    .toEqual(icons.map(() => icons.at(-1)!.transform));
}



type ScrollSample = { top: number; left: number; targetTop: number; targetBottom: number; focus: string };
type ScrollCall = {
  options: ScrollIntoViewOptions | boolean | undefined;
  before: ScrollSample;
  immediate: ScrollSample;
  frames: ScrollSample[];
};

function interceptScrollIntoView(config: { target: string; forceSmooth: boolean; port?: string }) {
  const win = window as Window & { motionScroll?: ScrollCall[] };
  const original = Element.prototype.scrollIntoView;
  win.motionScroll = [];
  Element.prototype.scrollIntoView = function(options) {
    if (!this.matches(config.target)) return original.call(this, options);
    const sample = (): ScrollSample => {
      const target = this.getBoundingClientRect();
      const port = config.port ? document.querySelector(config.port) : document.scrollingElement;
      return {
        top: port?.scrollTop ?? 0,
        left: port?.scrollLeft ?? 0,
        targetTop: target.top,
        targetBottom: target.bottom,
        focus: (document.activeElement as HTMLElement | null)?.id || '',
      };
    };
    const before = sample();
    const called = config.forceSmooth ? { ...(typeof options === 'object' ? options : {}), behavior: 'smooth' } as const : options;
    original.call(this, called);
    const record: ScrollCall = { options, before, immediate: sample(), frames: [] };
    win.motionScroll!.push(record);
    const collect = () => {
      record.frames.push(sample());
      if (record.frames.length < 34) requestAnimationFrame(collect);
    };
    requestAnimationFrame(collect);
  };
}

export async function armScroll(page: Page, target: string, forceSmooth = false, cold = true, port?: string) {
  const config = { target, forceSmooth, port };
  if (cold) await page.addInitScript(interceptScrollIntoView, config);
  else await page.evaluate(interceptScrollIntoView, config);
}

export async function readScroll(page: Page, info: TestInfo, label: string) {
  await page.waitForFunction(() =>
    ((window as Window & { motionScroll?: ScrollCall[] }).motionScroll?.[0]?.frames.length ?? 0) >= 3);
  const calls = await page.evaluate(() => (window as Window & { motionScroll?: ScrollCall[] }).motionScroll ?? []);
  expect(calls, label + ' one real target scroll').toHaveLength(1);
  await info.attach(label, { body: JSON.stringify(calls), contentType: 'application/json' });
  return calls[0];
}

export function expectInstantVertical(call: ScrollCall, detector: string) {
  const distance = Math.abs(call.immediate.top - call.before.top);
  expect(distance, detector + ' moves in the action task before later focus').toBeGreaterThan(20);
  expect(Math.abs(call.frames[0].top - call.immediate.top), detector + ' first frame is on the endpoint')
    .toBeLessThanOrEqual(1);
}
