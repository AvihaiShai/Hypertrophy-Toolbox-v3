import type { Locator, Page } from '@playwright/test';
import { expect } from '@playwright/test';

type TargetSelectors = Record<string, string>;

type TargetFrame = {
  left: number;
  top: number;
  right: number;
  bottom: number;
  width: number;
  height: number;
  hit: boolean;
  hitTarget: string | null;
  display: string;
  visibility: string;
  opacity: number;
  transform: string;
  background: string;
  color: string;
  border: string;
  active: boolean;
  className: string;
  ariaHidden: string | null;
  expanded: string | null;
  hidden: boolean;
  transitionProperty: string;
  transitionDuration: string;
  transitionTiming: string;
};

type MotionFrame = {
  at: number;
  width: number;
  height: number;
  scroll: number;
  overflow: string;
  inert: boolean;
  ariaHidden: string | null;
  active: string;
  focused: string[];
  modalOpen: boolean;
  storedDrawerOpen: string | null;
  targets: Record<string, TargetFrame | undefined>;
};

type MotionEvent = {
  name: string;
  at: number;
  width: number;
  target: string;
  matches: string[];
  key: string | null;
  trusted: boolean;
};

type MotionTrace = { frames: MotionFrame[]; events: MotionEvent[] };

function installMotionTrace({ selectors, nativeEvents }: {
  selectors: TargetSelectors;
  nativeEvents: string[];
}) {
  const scope = window as Window & { readInteractionMotion?: (stop: boolean) => MotionTrace };
  const frames: MotionFrame[] = [];
  const events: MotionEvent[] = [];
  const types = ['pointerdown', 'pointerup', 'click', 'keydown', 'focusin', 'resize', ...nativeEvents];
  const record = (event: Event) => {
    const target = event.target instanceof Element ? event.target : null;
    const matches = Object.entries(selectors)
      .filter(([, selector]) => target?.closest(selector))
      .map(([name]) => name);
    events.push({
      name: event.type,
      at: performance.now(),
      width: innerWidth,
      target: target?.id ?? '',
      matches,
      key: event instanceof KeyboardEvent ? event.key : null,
      trusted: event.isTrusted,
    });
  };
  for (const type of types) window.addEventListener(type, record, true);
  let next = requestAnimationFrame(sample);
  scope.readInteractionMotion = (stop) => {
    if (stop) {
      cancelAnimationFrame(next);
      for (const type of types) window.removeEventListener(type, record, true);
    }
    return { frames, events };
  };

  function sample() {
    const at = performance.now();
    const targets: MotionFrame['targets'] = {};
    const focused: string[] = [];
    for (const [name, selector] of Object.entries(selectors)) {
      const node = document.querySelector<HTMLElement>(selector);
      if (!node) continue;
      const { left, top, right, bottom, width, height } = node.getBoundingClientRect();
      const style = getComputedStyle(node);
      const clip = { left: Math.max(left, 0), right: Math.min(right, innerWidth),
        top: Math.max(top, 0), bottom: Math.min(bottom, innerHeight) };
      const hitElement = clip.right > clip.left && clip.bottom > clip.top
        ? document.elementFromPoint((clip.left + clip.right) / 2, (clip.top + clip.bottom) / 2)
        : null;
      targets[name] = {
        left, top, right, bottom, width, height, hit: node.contains(hitElement),
        hitTarget: hitElement?.closest('[id]')?.id ?? hitElement?.localName ?? null,
        display: style.display, visibility: style.visibility, opacity: Number(style.opacity),
        transform: style.transform, background: style.backgroundColor, color: style.color, border: style.borderColor,
        active: node.matches(':active'), className: node.className,
        ariaHidden: node.getAttribute('aria-hidden'), expanded: node.getAttribute('aria-expanded'), hidden: node.hasAttribute('hidden'),
        transitionProperty: style.transitionProperty, transitionDuration: style.transitionDuration,
        transitionTiming: style.transitionTimingFunction,
      };
      if (node.contains(document.activeElement)) focused.push(name);
    }
    const main = document.getElementById('main-content');
    frames.push({
      at, width: innerWidth, height: innerHeight, scroll: scrollY, overflow: document.body?.style.overflow ?? '',
      inert: main?.hasAttribute('inert') ?? false, ariaHidden: main?.getAttribute('aria-hidden') ?? null,
      active: document.activeElement?.id ?? '', focused,
      modalOpen: document.body?.classList.contains('modal-open') ?? false,
      storedDrawerOpen: localStorage.getItem('vpDrawer.open'),
      targets,
    });
    next = requestAnimationFrame(sample);
  }
}

export async function armMotionTrace(page: Page, selectors: TargetSelectors, nativeEvents: string[] = [], cold = false) {
  const options = { selectors, nativeEvents };
  if (cold) await page.addInitScript(installMotionTrace, options);
  else await page.evaluate(installMotionTrace, options);
  return (stop = true) => page.evaluate((finish) => {
    const scope = window as Window & { readInteractionMotion?: (stop: boolean) => MotionTrace };
    if (!scope.readInteractionMotion) throw new Error('Motion trace did not arm in this document');
    return scope.readInteractionMotion(finish);
  }, stop);
}

export async function nextMotionFrames(page: Page): Promise<void> {
  await page.evaluate(() => new Promise<void>(resolve =>
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
}

export function nativeMotionEvent(trace: MotionTrace, name: string, target: string): MotionEvent {
  const event = trace.events.find(event => event.name === name && event.target === target);
  expect(event, name + ' for #' + target).toBeDefined();
  return event!;
}

export function targetPosition(target: TargetFrame) {
  return [target.left, target.top, target.right, target.bottom];
}

export function targetPaint(target: TargetFrame) {
  return [target.background, target.color, target.border];
}

export function transitionTime(target: TargetFrame, property: string) {
  const properties = target.transitionProperty.split(',').map(value => value.trim());
  const durations = target.transitionDuration.split(',').map(value => value.trim());
  const index = properties.indexOf(property);
  const value = index < 0 ? '0ms' : durations[index % durations.length];
  return parseFloat(value) * (value.endsWith('ms') ? 1 : 1000);
}

export function modalCancel(modal: Locator) {
  // Log's decorative pseudo-element is included in Chromium's accessible name.
  return modal.getByRole('button', { name: /\bCancel$/ })
    .and(modal.locator('button[data-bs-dismiss="modal"]'));
}

export async function expectEarlyModalDismissal(page: Page, trigger: Locator, modal: Locator) {
  // Freeze native completion to exercise the opening guard even when reduced
  // motion has already presented its endpoint. The rendered tests use ordinary clocks.
  const browser = await page.context().newCDPSession(page);
  await page.clock.install();
  await page.clock.pauseAt(new Date(Date.now() + 1000));
  await browser.send('Animation.enable');
  await browser.send('Animation.setPlaybackRate', { playbackRate: 0 });
  try {
    for (const dismissal of ['Close', 'Cancel', 'Escape'] as const) {
      await modal.evaluate(node => {
        node.setAttribute('data-test-motion-lifecycle', '');
        // Observe dispatch before the app can call hide synchronously inside shown.
        for (const phase of ['show', 'shown', 'hide', 'hidden']) {
          node.addEventListener(phase + '.bs.modal', () => {
            const phases = node.getAttribute('data-test-motion-lifecycle');
            node.setAttribute('data-test-motion-lifecycle', phases + phase + ' ');
          }, { capture: true, once: true });
        }
        const record = (event: Event) => {
          if (event instanceof KeyboardEvent && event.key !== 'Escape') return;
          if (event instanceof MouseEvent && !(event.target as Element).closest('[data-bs-dismiss="modal"]')) return;
          if (!event.isTrusted) return;
          const phases = node.getAttribute('data-test-motion-lifecycle');
          node.setAttribute('data-test-motion-lifecycle', phases + 'dismiss ');
          node.removeEventListener('click', record, true);
          node.removeEventListener('keydown', record, true);
        };
        node.addEventListener('click', record, true);
        node.addEventListener('keydown', record, true);
      });
      await trigger.click();
      const backdropDelay = await modal.evaluate(node => {
        // Reduced motion can finish the hidden backdrop within the trigger turn.
        // Advancing its fallback again would consume the dialog's opening wait.
        if (node.classList.contains('show')) return null;
        const backdrop = document.querySelector('.modal-backdrop');
        if (!backdrop) throw new Error('Expected native Bootstrap backdrop before exposing the dialog');
        const style = getComputedStyle(backdrop);
        const toMs = (value: string) => {
          const first = value.split(',')[0].trim();
          return parseFloat(first) * (first.endsWith('ms') ? 1 : 1000);
        };
        const duration = toMs(style.transitionDuration);
        const delay = toMs(style.transitionDelay);
        // Mirrors the native backdrop wait plus its fallback event padding.
        return duration + delay + 5;
      });
      if (backdropDelay !== null) await page.clock.runFor(Math.ceil(backdropDelay));
      await expect(modal).toHaveClass(/\bshow\b/);
      await expect(modal).toHaveAttribute('data-test-motion-lifecycle', 'show ');
      if (dismissal === 'Escape') {
        await modalCancel(modal).focus();
        await page.keyboard.press('Escape');
      } else {
        const button = dismissal === 'Cancel'
          ? modalCancel(modal)
          : modal.getByRole('button', { name: dismissal, exact: true });
        const point = await button.evaluate(node => {
          const box = node.getBoundingClientRect();
          const x = box.left + box.width / 2;
          const y = box.top + box.height / 2;
          return node.contains(document.elementFromPoint(x, y)) ? { x, y } : null;
        });
        expect(point, dismissal + ' is a real hit target during opening').not.toBeNull();
        await page.mouse.click(point!.x, point!.y);
      }
      await expect(modal).toHaveAttribute('data-test-motion-lifecycle', 'show dismiss ');
      await page.clock.runFor(1500);
      await expect(modal).toHaveAttribute('data-test-motion-lifecycle', 'show dismiss shown hide hidden ');
      await expect(modal).toBeHidden();
      await expect(page.locator('.modal-backdrop')).toHaveCount(0);
      await expect(trigger).toBeFocused();
    }
  } finally {
    await browser.send('Animation.setPlaybackRate', { playbackRate: 1 });
    await browser.detach();
    await page.clock.resume();
  }
}

export async function traceModalAction(
  page: Page,
  trigger: Locator,
  selector: string,
  dismissal: 'Cancel' | 'Close' | 'Escape' | 'backdrop',
) {
  const root = page.locator(selector);
  const cancel = modalCancel(root);
  const read = await armMotionTrace(page, {
    root: selector,
    dialog: selector + ' .modal-dialog',
    content: selector + ' .modal-content',
    dismiss: selector + ' .modal-footer [data-bs-dismiss="modal"]',
    backdrop: '.modal-backdrop',
  }, ['show', 'shown', 'hide', 'hidden'].map(phase => phase + '.bs.modal'));

  await nextMotionFrames(page);
  await trigger.click();
  await expect(root).toHaveAttribute('aria-modal', 'true');
  await expect(cancel).toBeVisible();
  const id = selector.slice(1);
  await expect.poll(async () =>
    (await read(false)).events.some(event => event.name === 'shown.bs.modal' && event.target === id),
    { message: 'native Bootstrap shown event' }).toBe(true);
  expect(await root.evaluate(node => node.contains(document.activeElement)), 'native opening moves focus inside').toBe(true);
  await nextMotionFrames(page);
  if (dismissal === 'Escape') {
    await page.keyboard.press('Escape');
  } else if (dismissal === 'backdrop') {
    const point = await root.evaluate(node => {
      for (const x of [4, innerWidth - 4]) {
        for (const y of [4, innerHeight / 2, innerHeight - 4]) {
          if (document.elementFromPoint(x, y) === node) return { x, y };
        }
      }
      return null;
    });
    expect(point, 'a real outside point reaches the Bootstrap dismissal surface').not.toBeNull();
    await page.mouse.click(point!.x, point!.y);
  } else if (dismissal === 'Cancel') {
    await cancel.click();
  } else {
    await root.getByRole('button', { name: 'Close', exact: true }).click();
  }
  await expect(root).toBeHidden();
  await expect(page.locator('.modal-backdrop')).toHaveCount(0);
  await expect(page.locator('body.modal-open')).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await nextMotionFrames(page);
  return read();
}

export function expectModalMotion(trace: MotionTrace, id: string, preference: 'no-preference' | 'reduce') {
  const show = nativeMotionEvent(trace, 'show.bs.modal', id);
  const shown = nativeMotionEvent(trace, 'shown.bs.modal', id);
  const hide = nativeMotionEvent(trace, 'hide.bs.modal', id);
  const hidden = nativeMotionEvent(trace, 'hidden.bs.modal', id);
  expect(shown.at).toBeLessThan(hide.at);
  const displayed = (frame: MotionFrame) => frame.targets.root && frame.targets.root.display !== 'none';
  const entering = trace.frames.filter(frame => frame.at >= show.at && frame.at < hide.at && displayed(frame));
  const open = entering.filter(frame => frame.at >= shown.at && frame.targets.dismiss?.hit).at(-1);
  expect(open, 'settled modal exposes its actual Cancel target').toBeDefined();
  expect(open!.modalOpen).toBe(true);
  expect(open!.focused).toContain('root');
  expect(open!.targets.backdrop?.opacity).toBeGreaterThan(0);
  const exiting = trace.frames.filter(frame => frame.at >= hide.at && frame.at < hidden.at && displayed(frame));
  if (preference === 'no-preference') {
    const transform = open!.targets.dialog!.transform;
    const intermediate = (frame: MotionFrame) => {
      const root = frame.targets.root!;
      return root.opacity > 0.05 && root.opacity < 0.95 &&
        frame.targets.dialog?.transform !== transform && (frame.targets.content?.height ?? 0) > 0;
    };
    expect(transitionTime(open!.targets.root!, 'opacity'), 'the Bootstrap hide wait uses named root opacity').toBe(240);
    expect(transitionTime(open!.targets.dialog!, 'transform'), 'the Bootstrap show wait uses named dialog travel').toBe(240);
    expect(entering.some(frame => frame.at < shown.at && intermediate(frame)), 'visible root and dialog entry before native shown').toBe(true);
    expect(exiting.some(frame => intermediate(frame) && frame.targets.dismiss?.hit && frame.targets.backdrop),
      'usable, backed content stays visible during ordinary exit before hidden').toBe(true);
  } else {
    expect(entering[0].targets.root?.opacity, 'first presented dialog is opaque in reduced motion').toBe(1);
    expect(entering.every(frame => frame.targets.dialog?.transform === open!.targets.dialog?.transform),
      'reduced entry has no intermediate transform').toBe(true);
    expect(exiting.every(frame => frame.targets.root?.opacity === 0),
      'reduced exit presents invisible paint once dismissed').toBe(true);
  }
  const closed = trace.frames.find(frame => frame.at >= hidden.at);
  expect(closed?.targets.root?.display).toBe('none');
  expect(closed?.targets.root?.hit).toBe(false);
  expect(closed?.modalOpen).toBe(false);
  expect(closed?.targets.backdrop).toBeUndefined();
}

export async function heldPress(page: Page, control: Locator, selector: string, releaseOutside: boolean) {
  await control.hover();
  await control.evaluate(async node => {
    await Promise.allSettled(node.getAnimations().map(animation => animation.finished));
  });
  const read = await armMotionTrace(page, { control: selector });
  await nextMotionFrames(page);
  await page.mouse.down();
  await nextMotionFrames(page);
  await nextMotionFrames(page);
  if (releaseOutside) {
    const point = await control.evaluate(node => {
      const box = node.getBoundingClientRect();
      return { x: box.left > 10 ? box.left - 8 : box.right + 8, y: box.top + box.height / 2 };
    });
    await page.mouse.move(point.x, point.y);
  }
  await page.mouse.up();
  await nextMotionFrames(page);
  return read();
}

export function expectHeldPress(trace: MotionTrace, releaseOutside: boolean) {
  const down = trace.events.find(event => event.name === 'pointerdown' && event.matches.includes('control'));
  const up = trace.events.find(event => event.name === 'pointerup');
  expect(down).toMatchObject({ trusted: true });
  expect(up).toMatchObject({ trusted: true });
  expect(up!.matches.includes('control')).toBe(!releaseOutside);
  const rest = trace.frames.filter(frame => frame.at < down!.at).at(-1)?.targets.control;
  expect(rest?.hit, 'the settled hover really hits the enabled control').toBe(true);
  const held = trace.frames.filter(frame => frame.at >= down!.at && frame.at < up!.at &&
    frame.targets.control?.active && frame.targets.control.hit);
  expect(held.length, 'the trusted pointer was held for visible button frames').toBeGreaterThan(1);
  const painted = targetPaint(held[0].targets.control!);
  expect(painted, 'the first held frame presents press color').not.toEqual(targetPaint(rest!));
  expect(held.every(frame => JSON.stringify(targetPaint(frame.targets.control!)) === JSON.stringify(painted)),
    'color remains at the press endpoint through the hold').toBe(true);
  const bounds = targetPosition(rest!);
  const pressedOrReleasing = trace.frames.filter(frame => frame.at >= down!.at && frame.at < up!.at);
  const movement = pressedOrReleasing.map(frame =>
    Math.max(...targetPosition(frame.targets.control!).map((edge, i) => Math.abs(edge - bounds[i]))));
  expect(Math.max(...movement), 'none of the four button edges lifts, scales or slides during the press')
    .toBeLessThanOrEqual(0.25);
  expect(trace.events.filter(event => event.name === 'click' && event.matches.includes('control')))
    .toHaveLength(releaseOutside ? 0 : 1);
}
