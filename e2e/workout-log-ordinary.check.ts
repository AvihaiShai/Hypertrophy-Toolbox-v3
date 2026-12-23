import type { CDPSession, Page, Request, TestInfo } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { gzipSync } from 'node:zlib';
import { expectFrameRun, expectFrameSettings, installFrameSettings } from './frame-check';
import { seedEffortHistory } from './effort-history';
import { expect, ROUTES, test } from './strict-fixtures';

// From the repository root, with the installed Playwright Chromium:
// .venv/Scripts/python.exe e2e/scripts/run_workout_log_frame.py --ordinary
// Add --control-ref fe6e35de701e6750a07bb2cb8a6be2f4760ffffb to run the archived Home control.
// The launcher copies the visual seed, reuses the signed Log seeder, then sets
// the scored Squat, wide and four-field values in the isolated scratch DB.

// The scratch seeder preserves these IDs from the signed Workout Log fixture.
const owner = 'tr[data-log-id="5"]';
const bench = 'tr[data-log-id="3"]';
const score = (row: string, field: string) => `${row} [data-field="scored_${field}"]`;
const weight = score(owner, 'weight');
const rir = score(owner, 'rir');
const rpe = score(owner, 'rpe');
const details = `${owner} .log-details`;
const expectedIds = [5, 3, 4, 7, 6, 8, 9];

function restoreSquatEffort() {
  seedEffortHistory('log', { id: 5, routine: 'GYM - Full Body - Workout A', exercise: 'Barbell Squat' },
    [1, 9], [1, 10]);
}
type Edges = Pick<DOMRect, 'left' | 'right' | 'top' | 'bottom' | 'width' | 'height'>;
type Sample = {
  time: number; mark: string; width: number; overflow: number; card: Edges; fit: string | null;
  color: string; digits: Edges[]; digitClip: Edges; fields: { field: string; box: Edges }[];
  anchors: { box: Edges; color: string }[];
  openEditor: { input: Edges; details: Edges; focused: boolean; detailsCovered: boolean } | null;
};
type Input = {
  type: string; time: number; key: string | null; x: number; y: number;
  onTrigger: boolean; onDetails: boolean; onInput: boolean; inDetails: boolean;
  editor: boolean; expanded: string | null; top: string | null;
  detailsBox: Edges | null;
  targetTag: string; targetRow: string | null; onPrescription: boolean; onExerciseName: boolean; onAnyDetails: boolean;
};
type DocumentProbe = { samples: Sample[]; input: Input[]; initializationEventAt: number | null };
declare global {
  interface Window { workoutLogOrdinary: DocumentProbe }
}

// This is the compact document-start portion of the ordinary Log observer.
function observe(config: { owner: string; weight: string; rpe: string; details: string }) {
  if (location.pathname !== '/workout_log') return;
  const probe: DocumentProbe = { samples: [], input: [], initializationEventAt: null };
  window.workoutLogOrdinary = probe;
  performance.mark('ordinary-log-document-start');
  // app.js invokes the Log initializer in its DOMContentLoaded listener.
  document.addEventListener('DOMContentLoaded', () => {
    probe.initializationEventAt = performance.now();
    performance.mark('ordinary-log-initialization-event');
  }, { once: true });
  const edges = ({ left, right, top, bottom, width, height }: DOMRect) =>
    ({ left, right, top, bottom, width, height });
  const tick = (time: number) => {
    const card = document.querySelector(config.owner);
    const digits = document.querySelector(`${config.weight} .editable-text`);
    const node = digits?.firstChild;
    if (card?.getClientRects().length && digits && node instanceof Text && node.textContent === '100.0') {
      const digitClip = digits.getBoundingClientRect();
      if (digitClip.width > 0 && digitClip.height > 0) {
        const range = document.createRange();
        const chars = Array.from(node.data, (_, i) => {
          range.setStart(node, i);
          range.setEnd(node, i + 1);
          return edges(range.getBoundingClientRect());
        });
        const fields = Array.from(card.querySelectorAll('.scored-cell .log-trigger')).flatMap(trigger =>
          trigger.getClientRects().length ? [{
            field: trigger.closest('.scored-cell')?.getAttribute('data-field') ?? '',
            box: edges(trigger.getBoundingClientRect()),
          }] : [],
        );
        const anchors = ['scored_min_reps', 'scored_rir'].flatMap(field => {
          const value = card.querySelector(`[data-field="${field}"] .editable-text`);
          if (!value?.getClientRects().length) return [];
          range.selectNodeContents(value);
          return [{ box: edges(range.getBoundingClientRect()), color: getComputedStyle(value).color }];
        });
        if (fields.length === 5 && anchors.length === 2) {
          const mark = `ordinary-log-sample-${probe.samples.length}`;
          const input = card.querySelector(`${config.rpe} .number-input-wrapper:not([hidden]) input`);
          const button = input && document.querySelector(config.details);
          const box = button?.getBoundingClientRect();
          const top = box && document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
          const openEditor = input && box && button ? {
            input: edges(input.getBoundingClientRect()), details: edges(box),
            focused: input === document.activeElement, detailsCovered: !button.contains(top ?? null),
          } : null;
          probe.samples.push({
            mark, time, width: innerWidth, overflow: document.documentElement.scrollWidth - innerWidth,
            card: edges(card.getBoundingClientRect()), fit: card.getAttribute('data-field-rows'),
            color: getComputedStyle(digits).color, digits: chars, digitClip: edges(digitClip), fields, anchors, openEditor,
          });
          performance.mark(mark);
        }
      }
    }
    if (probe.samples.length < 250) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
  for (const type of ['pointerdown', 'pointerup', 'click', 'keydown']) {
    document.addEventListener(type, event => {
      if (!event.isTrusted || !(event.target instanceof Element)) return;
      const button = document.querySelector(config.details);
      const box = button?.getBoundingClientRect();
      const { clientX: x, clientY: y } = event instanceof MouseEvent ? event : { clientX: 0, clientY: 0 };
      probe.input.push({
        type, time: event.timeStamp, key: event instanceof KeyboardEvent ? event.key : null, x, y,
        onTrigger: Boolean(event.target.closest(`${config.rpe} .log-trigger`)),
        onDetails: Boolean(button?.contains(event.target)),
        onInput: Boolean(event.target.closest(`${config.rpe} input`)),
        inDetails: Boolean(box && x >= box.left && x < box.right && y >= box.top && y < box.bottom),
        editor: Boolean(document.querySelector(`${config.rpe} .number-input-wrapper:not([hidden])`)),
        expanded: button?.getAttribute('aria-expanded') ?? null,
        top: document.elementFromPoint(x, y)?.outerHTML.split('>')[0] ?? null,
        detailsBox: box ? edges(box) : null,
        targetTag: event.target.tagName,
        targetRow: event.target.closest('tr[data-log-id]')?.getAttribute('data-log-id') ?? null,
        onPrescription: event.target.matches('.log-prescription'),
        onExerciseName: event.target.matches('.exercise-name'),
        onAnyDetails: Boolean(event.target.closest('.log-details')),
      });
    }, true);
  }
}

type TraceEvent = { name: string; ts: number; pid: number; tid: number };
type NativeFrame = { data: string; timestamp: number };
type HeldFrame = { png: Buffer; before: number; after: number };

async function attach(info: TestInfo, name: string, contentType: string, body: string | Buffer) {
  const file = info.outputPath(name);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, body);
  await info.attach(name, { path: file, contentType });
}

async function startFilmstrip(page: Page) {
  const trace = await page.context().newCDPSession(page);
  await trace.send('Tracing.start', {
    categories: 'blink.user_timing,loading,devtools.timeline,disabled-by-default-devtools.screenshot',
    transferMode: 'ReturnAsStream',
  });
  // The trace thumbnails are scaled down. Preserve native pixels independently
  // so a small character such as the decimal stays measurable.
  const native: NativeFrame[] = [];
  const acknowledgements: Promise<unknown>[] = [];
  const errors: string[] = [];
  trace.on('Page.screencastFrame', ({ data, metadata, sessionId }) => {
    acknowledgements.push(trace.send('Page.screencastFrameAck', { sessionId })
      .catch(error => errors.push(String(error))));
    const timestamp = metadata.timestamp;
    if (typeof timestamp === 'number' && Number.isFinite(timestamp)) native.push({ data, timestamp });
  });
  await trace.send('Page.startScreencast', { format: 'png', maxWidth: 390, maxHeight: 844, everyNthFrame: 1 });
  return { trace, native, acknowledgements, errors };
}

async function stopFilmstrip({ trace, native, acknowledgements, errors }: {
  trace: CDPSession; native: NativeFrame[]; acknowledgements: Promise<unknown>[]; errors: string[];
}) {
  await trace.send('Page.stopScreencast');
  await Promise.all(acknowledgements);
  expect(errors, 'Chromium screencast acknowledgement errors').toEqual([]);
  const complete = new Promise<{ stream?: string; dataLossOccurred?: boolean }>(resolve =>
    trace.once('Tracing.tracingComplete', resolve));
  await trace.send('Tracing.end');
  const { stream, dataLossOccurred } = await complete;
  expect(dataLossOccurred, 'Chrome reported data loss').not.toBe(true);
  if (!stream) throw new Error('Chrome returned no filmstrip');
  const chunks = [];
  try {
    let eof = false;
    while (!eof) {
      const chunk = await trace.send('IO.read', { handle: stream });
      chunks.push(Buffer.from(chunk.data, chunk.base64Encoded ? 'base64' : 'utf8'));
      eof = chunk.eof;
    }
  } finally {
    await trace.send('IO.close', { handle: stream });
    await trace.detach();
  }
  const traceEvents = (JSON.parse(Buffer.concat(chunks).toString()) as { traceEvents: TraceEvent[] }).traceEvents;
  return { traceEvents, native };
}

async function inspectPaint(page: Page, capture: Awaited<ReturnType<typeof stopFilmstrip>>,
  info: TestInfo, label: string, held: HeldFrame[] = []) {
  const { traceEvents: trace, native } = capture;
  await attach(info, `${label}-chromium-trace.json.gz`, 'application/gzip',
    gzipSync(JSON.stringify({ traceEvents: trace })));
  const { samples, initializationEventAt } = await page.evaluate(() => window.workoutLogOrdinary);
  const { origin, paint, firstContentfulPaintAt } = await page.evaluate(() => ({
    origin: performance.timeOrigin,
    paint: performance.getEntriesByType('paint').map(entry => entry.toJSON()),
    firstContentfulPaintAt: performance.getEntriesByName('first-contentful-paint', 'paint')[0]?.startTime ?? null,
  }));
  const start = trace.find(event => event.name === 'ordinary-log-document-start');
  if (!start) throw new Error('Chrome trace missed the document-start marker');
  const marks = new Map(trace.filter(event => event.pid === start.pid && event.tid === start.tid &&
    event.name?.startsWith('ordinary-log-sample-')).map(event => [event.name, event.ts]));
  const signature = (sample: Sample) => JSON.stringify([
    sample.width, sample.overflow, sample.card, sample.digits, sample.color, sample.digitClip, sample.fields, sample.anchors,
  ]);
  // A compositor image is bracketed by matching states. Verify the digit ink at
  // those exact canvas coordinates before using the bracket as paint evidence.
  const candidates = [];
  for (const frame of native.sort((a, b) => a.timestamp - b.timestamp)) {
    const time = frame.timestamp * 1000 - origin;
    const i = samples.findIndex(sample => sample.time > time);
    const before = samples[i - 1];
    const after = samples[i];
    if (!before || !after || !marks.has(before.mark) || !marks.has(after.mark) ||
        after.time - before.time > 50 || signature(before) !== signature(after)) continue;
    candidates.push({ time, png: frame.data, sample: before, source: 'compositor' });
  }
  for (const [index, frame] of held.entries()) {
    const before = samples.filter(sample => sample.time <= frame.before).at(-1);
    const after = samples.find(sample => sample.time >= frame.after);
    await attach(info, `${label}-held-${index}.png`, 'image/png', frame.png);
    if (!before || !after || signature(before) !== signature(after)) continue;
    candidates.push({ time: frame.before, png: frame.png.toString('base64'), sample: before, source: 'held' });
  }
  candidates.sort((a, b) => a.time - b.time);
  const readings = await page.evaluate(async frames => {
    const output = [];
    for (const { time, png, sample, source } of frames) {
      const img = new Image();
      img.src = 'data:image/png;base64,' + png;
      await img.decode();
      // Chromium may show the old surface around a viewport resize.
      if (img.naturalWidth !== sample.width) continue;
      const canvas = document.createElement('canvas');
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      const context = canvas.getContext('2d')!;
      context.drawImage(img, 0, 0);
      const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
      const findInk = (box: Edges, color: string, boundary = 0) => {
        const ink = color.match(/\d+/g)?.slice(0, 3).map(Number);
        if (ink?.length !== 3) return 0;
        let count = 0;
        for (let y = Math.max(0, Math.ceil(box.top)); y < Math.min(canvas.height, box.bottom); y++) {
          for (let x = Math.max(0, Math.ceil(box.left), Math.ceil(boundary));
            x < Math.min(canvas.width, box.right); x++) {
            const i = 4 * (y * canvas.width + x);
            const difference = ink.reduce((sum, color, c) => sum + Math.abs(pixels[i + c] - color), 0);
            if (difference <= 66) count++;
          }
        }
        return count;
      };
      // Recognize the row using companion scores so missing weight ink remains a finding.
      const anchorInk = sample.anchors.map(anchor => findInk(anchor.box, anchor.color));
      if (anchorInk.some(count => count < 2)) continue;
      const digits = sample.digits.map(box => findInk(box, sample.color));
      output.push({ time, sample, digits, source, anchorInk, outsideInk: sample.digits.reduce(
        (count, box) => count + findInk(box, sample.color, sample.card.right + 1), 0) });
    }
    return output;
  }, candidates);
  const beforeInitialization = {
    initializationEventAt,
    firstContentfulPaintAt,
    expected: initializationEventAt !== null && firstContentfulPaintAt !== null &&
      samples.some(sample => sample.time >= firstContentfulPaintAt && sample.time < initializationEventAt),
    matched: initializationEventAt !== null &&
      readings.some(reading => reading.source === 'compositor' && reading.time < initializationEventAt),
  };
  const startupMarks = samples.slice(0, 3).map(sample => sample.mark);
  const startupMatched = beforeInitialization.matched ||
    (!beforeInitialization.expected && readings.some(reading =>
      reading.source === 'compositor' && startupMarks.includes(reading.sample.mark)));
  await attach(info, `${label}-timeline.json`, 'application/json', JSON.stringify({
      browser: page.context().browser()?.version(), start, paint, samples,
      beforeInitialization, startupMarks, startupMatched,
      native: native.map(({ timestamp }, index) => ({ index, time: timestamp * 1000 - origin })),
      held: held.map(({ before, after }) => ({ before, after })),
      filmstrip: candidates.map(({ time, sample, source }) => ({ time, mark: sample.mark, source })), readings,
      paintMarkers: trace.filter(event => ['Paint', 'DrawFrame', 'CompositeLayers',
        'firstPaint', 'firstContentfulPaint'].includes(event.name))
        .map(({ name, ts, pid, tid }) => ({ name, ts, pid, tid })),
  }));
  for (const [index, frame] of native.entries()) {
    const file = info.outputPath(`${label}-native-${index}.png`);
    fs.writeFileSync(file, Buffer.from(frame.data, 'base64'));
  }
  return { readings, beforeInitialization, startupMatched };
}

async function prepare(page: Page, baseURL: string | undefined, theme: 'light' | 'dark',
  width = 320, scale = 8, reducedMotion: 'reduce' | 'no-preference' = 'no-preference') {
  const run = await expectFrameRun(page, baseURL);
  const fixture = JSON.parse(fs.readFileSync(path.join(run.run, 'fixture.json'), 'utf8')) as { id: number }[];
  expect(fixture.map(row => row.id)).toEqual(expectedIds);
  expect(fixture[0]).toMatchObject({
    id: 5, exercise: 'Barbell Squat', scored_weight: 100, scored_rir: 1, scored_rpe: 10,
  });
  const api = await page.request.get('/get_workout_logs');
  expect(api.ok()).toBe(true);
  const records = (await api.json()).data;
  expect(records).toHaveLength(7);
  expect(records).toEqual(expect.arrayContaining(fixture.map(row => expect.objectContaining(row))));
  await page.setViewportSize({ width, height: 844 });
  await page.emulateMedia({ reducedMotion, colorScheme: theme });
  await page.context().addCookies([
    { name: 'frame-theme', value: theme, url: run.baseURL },
    { name: 'ui-scale-level', value: String(scale), url: run.baseURL },
  ]);
  await installFrameSettings(page);
  await page.addInitScript(observe, { owner, weight, rpe, details });
}

async function open(page: Page, theme: 'light' | 'dark', scale = 8) {
  const route = await page.goto(ROUTES.WORKOUT_LOG, { waitUntil: 'commit' });
  expect(route?.ok()).toBe(true);
  await expectFrameSettings(page, theme, scale);
  await expect(page.locator('#workout-log-table tr[data-log-id]')).toHaveCount(expectedIds.length);
  await expect(page.locator(owner).locator('.exercise-name')).toHaveText('Barbell Squat');
  await expect(page.locator(`${weight} .editable-text`)).toHaveText('100.0');
  await expect(page.locator(`${rir} .editable-text`)).toHaveText('1');
  await expect(page.locator(`${rpe} .editable-text`)).toHaveText('10.0');
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
}

async function waitForReadings(page: Page, width: number) {
  const since = await page.evaluate(() => performance.now());
  await page.waitForFunction(({ width, since }) => {
    const tail = window.workoutLogOrdinary.samples.slice(-5);
    return tail.length === 5 && tail.every(sample => sample.width === width && sample.time >= since) &&
      tail.every(sample => JSON.stringify(sample.digits) === JSON.stringify(tail[0].digits));
  }, { width, since });
}

async function captureHeldState(page: Page): Promise<HeldFrame> {
  const before = await page.evaluate(() => performance.now());
  const png = await page.screenshot({ animations: 'allow' });
  const after = await page.evaluate(() => performance.now());
  await page.evaluate(() => new Promise(requestAnimationFrame));
  return { png, before, after };
}

test('ordinary cold 320 px Log paint keeps all Squat weight digits in its own card', async ({ page, baseURL }, info) => {
  await prepare(page, baseURL, 'light');
  const trace = await startFilmstrip(page);
  await open(page, 'light');
  await waitForReadings(page, 320);
  await attach(info, 'cold-settled.png', 'image/png', await page.screenshot({ animations: 'allow' }));
  const { readings, beforeInitialization, startupMatched } =
    await inspectPaint(page, await stopFilmstrip(trace), info, 'cold');
  expect.soft(startupMatched, 'incomplete cold coverage: no recognized compositor paint near the first visible card samples')
    .toBe(true);
  if (!beforeInitialization.matched) {
    info.annotations.push({ type: 'coverage', description: 'Pre-initialization card paint was not established. The measured paint assertions cover the identified compositor frames.' });
  }
  expect(readings.length, 'matched compositor weight ink during cold load and settle').toBeGreaterThan(0);
  expect(readings.map(reading => ({
    frame: reading.sample.mark, digits: reading.digits, outsideInk: reading.outsideInk,
    overflow: reading.sample.overflow,
  })).filter(reading => reading.outsideInk > 1 || reading.digits.some(count => count < 2) ||
    reading.overflow > 0)).toEqual([]);
  expect(readings.flatMap(({ sample }) => sample.fields.filter(({ box }) => box.width < 44 || box.height < 44)))
    .toEqual([]);
});

test('ordinary refit witness detects clipped and missing first-digit ink and recognizes recovery', async ({ page, baseURL }, info) => {
  await prepare(page, baseURL, 'light', 390);
  const trace = await startFilmstrip(page);
  await open(page, 'light');
  await waitForReadings(page, 390);
  const negative = await page.addStyleTag({ content: `@media (max-width: 320px) {
    ${owner} { grid-template-columns: repeat(2,minmax(min-content,1fr)) minmax(min-content,1.3fr)
      repeat(2,minmax(min-content,.9fr)) !important; }
    ${weight} .editable-text { display: inline-block; max-width: 1.5em; overflow: hidden; white-space: nowrap; }
  }` });
  await page.setViewportSize({ width: 320, height: 844 });
  await waitForReadings(page, 320);
  const clipped = await captureHeldState(page);
  await negative.evaluate(tag => tag.parentNode?.removeChild(tag));
  await waitForReadings(page, 320);
  const firstDigitEnd = await page.locator(`${weight} .editable-text`).evaluate(value => {
    const text = value.firstChild!;
    const glyph = document.createRange();
    glyph.setStart(text, 0);
    glyph.setEnd(text, 1);
    const field = value.getBoundingClientRect();
    return 100 * (glyph.getBoundingClientRect().right - field.left) / field.width;
  });
  expect(firstDigitEnd).toBeGreaterThan(0);
  expect(firstDigitEnd).toBeLessThan(100);
  const mask = await page.addStyleTag({ content: `
    ${weight} .editable-text { mask-image: linear-gradient(to right,
      transparent 0 ${firstDigitEnd}%, black ${firstDigitEnd}%); }
  ` });
  await waitForReadings(page, 320);
  const firstHidden = await captureHeldState(page);
  await mask.evaluate(tag => tag.parentNode?.removeChild(tag));
  await waitForReadings(page, 320);
  const restored = await captureHeldState(page);
  const { readings } = await inspectPaint(page, await stopFilmstrip(trace), info, 'refit-control',
    [clipped, firstHidden, restored]);
  const controls = readings.filter(reading => reading.source === 'held');
  expect(controls, 'clip, first-digit loss and restoration each have a bracketed ordinary capture').toHaveLength(3);
  expect(controls[0].digits.some(count => count < 2), 'negative clip must lose a digit').toBe(true);
  expect(controls[1].digits[0], 'mask removed the first digit').toBeLessThan(2);
  expect(controls[1].digits.slice(1).every(count => count >= 2), 'other characters stayed painted').toBe(true);
  const recovered = controls[2];
  expect(recovered?.sample.width).toBe(320);
  expect(recovered?.digits.every(count => count >= 2), 'removing the clip restores the value').toBe(true);
});

test('ordinary settled Log keeps the wide, four-field and blank controls usable', async ({ page, baseURL }) => {
  await prepare(page, baseURL, 'light', 390);
  await open(page, 'light');
  for (const width of [390, 360, 320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await waitForReadings(page, width);
    for (const [id, expectedFields, expectedWeight, expectedRir] of [
      [3, 5, '1000.0', '10'], [4, 4, '100.0', '1'], [6, 4, '1000.0', '10'], [8, 5, '--', '--'],
    ] as const) {
      const row = `tr[data-log-id="${id}"]`;
      const trigger = page.locator(`${score(row, 'weight')} .log-trigger`);
      await expect(page.locator(`${row} .scored-cell .log-trigger:visible`)).toHaveCount(expectedFields);
      await expect(trigger.locator('.editable-text')).toHaveText(expectedWeight);
      await expect(page.locator(`${score(row, 'rir')} .editable-text`)).toHaveText(expectedRir);
      if (expectedWeight !== '--') await expect(trigger.locator('.progression-indicator')).toBeVisible();
      const targets = await page.locator(`${row} .scored-cell .log-trigger:visible`).evaluateAll(elements =>
        elements.map(element => {
          const { width, height, left, right } = element.getBoundingClientRect();
          const card = element.closest('tr')!.getBoundingClientRect();
          return { width, height, overhang: Math.max(card.left - left, right - card.right) };
        }));
      expect.soft(targets.filter(target => target.width < 44 || target.height < 44 || target.overhang > 0.5),
        `card ${id} targets at ${width}px`).toEqual([]);
    }
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect.soft(overflow, `document overflow at ${width}px`).toBeLessThanOrEqual(0);
  }
});

async function clickDetailsAtCenter(page: Page, holdMs = 0) {
  const start = await page.evaluate(() => window.workoutLogOrdinary.input.length);
  const button = page.locator(details);
  const box = await button.boundingBox();
  if (!box) throw new Error('The signed Details button disappeared after editor activation');
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  expect(x).toBeGreaterThan(0);
  expect(x).toBeLessThan(page.viewportSize()!.width);
  expect(y).toBeGreaterThan(0);
  expect(y).toBeLessThan(page.viewportSize()!.height);
  // A locator click would wait for interception to end. Keep the release at the
  // physical press position even if focusout causes the Details box to move.
  if (holdMs) {
    await page.mouse.move(x, y);
    await page.mouse.down();
    await new Promise(resolve => setTimeout(resolve, holdMs));
    await page.mouse.up();
  } else {
    await page.mouse.click(x, y);
  }
  return page.evaluate(start => window.workoutLogOrdinary.input.slice(start), start);
}

for (const variant of ['pointer', 'pointer-replay', 'held', 'keyboard',
  'overlap-control', 'reduced-motion', 'held-reduced'] as const) {
  test(`ordinary 320 px Log Details access with ${variant}`, async ({ page, baseURL }, info) => {
    const reduced = variant === 'reduced-motion' || variant === 'held-reduced';
    const holdMs = variant === 'held' || variant === 'held-reduced' ? 240 : 0;
    await prepare(page, baseURL, 'dark', 320, 8, reduced ? 'reduce' : 'no-preference');
    await open(page, 'dark');
    await waitForReadings(page, 320);
    const trigger = page.locator(`${rpe} .log-trigger`);
    const input = page.locator(`${rpe} input`);
    const button = page.locator(details);
    await page.locator(owner).evaluate(card => card.scrollIntoView({ block: 'center', behavior: 'instant' }));
    await expect(button).toHaveAttribute('aria-expanded', 'false');
    if (variant === 'keyboard') {
      await page.locator(`${rir} .log-trigger`).focus();
      await page.keyboard.press('Tab');
      await expect(trigger).toBeFocused();
      await page.keyboard.press('Enter');
    } else {
      await trigger.click();
    }
    // The archived input failures included the first few frames and a fresh
    // replay at 62–64 ms. Record actual offsets on this host in both arms.
    if (variant === 'pointer-replay') await new Promise(resolve => setTimeout(resolve, 52));
    if (variant === 'overlap-control') {
      await expect(input).toBeFocused();
      const boxes = await Promise.all([input.boundingBox(), button.boundingBox()]);
      const [editor, target] = boxes;
      if (!editor || !target) throw new Error('Overlap control requires the visible editor and Details');
      const dx = (target.x + target.width / 2 - editor.x - editor.width / 2) / 1.2;
      const dy = (target.y + target.height / 2 - editor.y - editor.height / 2) / 1.2;
      const style = await page.addStyleTag({ content: `
        ${rpe} .number-input-wrapper:not([hidden]) { transform: translate(${dx}px, ${dy}px) !important; z-index: 10; }
      ` });
      const blocked = await clickDetailsAtCenter(page);
      await attach(info, 'overlap-input.json', 'application/json', JSON.stringify(blocked));
      await attach(info, 'overlap-negative.png', 'image/png', await page.screenshot());
      expect(blocked.map(event => event.type)).toEqual(['pointerdown', 'pointerup', 'click']);
      expect(blocked[0].inDetails).toBe(true);
      expect(blocked.every(event => event.onInput && !event.onDetails)).toBe(true);
      await expect(button).toHaveAttribute('aria-expanded', 'false');
      await style.evaluate(tag => tag.parentNode?.removeChild(tag));
      // Close the editor before validating the separate settled control.
      await page.keyboard.press('Escape');
      await expect(input).toBeHidden();
    } else {
      const received = await clickDetailsAtCenter(page, holdMs);
      const inputTimeline = await page.evaluate(() => window.workoutLogOrdinary.input);
      const activation = inputTimeline.find(event => event.onTrigger &&
        (variant === 'keyboard' ? event.type === 'keydown' && event.key === 'Enter' : event.type === 'click'));
      const expanded = await button.getAttribute('aria-expanded');
      const [press, release] = received;
      const click = received.find(event => event.type === 'click');
      const holdObservedMs = press && release ? release.time - press.time : null;
      await attach(info, 'details-trusted-input.json', 'application/json', JSON.stringify({
        activation, offsetMs: activation && press ? press.time - activation.time : null,
        holdRequestedMs: holdMs, holdObservedMs, reduced,
        received, expanded,
        editorFrames: await page.evaluate(() => window.workoutLogOrdinary.samples.filter(frame => frame.openEditor)),
      }));
      expect(received.slice(0, 2).map(event => event.type)).toEqual(['pointerdown', 'pointerup']);
      expect(activation, 'real RPE editor activation event').toBeDefined();
      expect(press.time).toBeGreaterThanOrEqual(activation!.time);
      // Focusout can change the layout between the press and the click. Test
      // the press against its own geometry and the click against its receiver.
      expect(press.inDetails && press.expanded === 'false').toBe(true);
      expect(press.editor, 'first Details press exercised the open editor').toBe(true);
      if (holdMs) {
        expect(holdObservedMs, 'held native press duration').toBeGreaterThanOrEqual(200);
        expect(holdObservedMs, 'held native press duration').toBeLessThan(1200);
      }
      expect.soft(press.onDetails && !!click?.onDetails, 'trusted press and click reached Details').toBe(true);
      expect.soft(expanded, 'Details expanded on the first attempt').toBe('true');
      if (expanded === 'true') await button.click();
      if (await input.isVisible()) await page.keyboard.press('Escape');
    }
    await button.click();
    await expect(button).toHaveAttribute('aria-expanded', 'true');
    await page.keyboard.press('Enter');
    await expect(button).toHaveAttribute('aria-expanded', 'false');
  });
}

const isScoreWrite = (request: Request) =>
  request.method() === 'POST' && new URL(request.url()).pathname === '/update_workout_log';

for (const motion of ['no-preference', 'reduce'] as const) {
  for (const gesture of ['cancel-same', 'cancel-other', 'accept'] as const) {
    test(`ordinary 320 px RPE gesture ${gesture} with ${motion}`, async ({ page, baseURL }, info) => {
      await prepare(page, baseURL, 'dark', 320, 8, motion);
      await open(page, 'dark');
      const button = page.locator(details);
      const input = page.locator(`${rpe} input`);
      const value = page.locator(`${rpe} .editable-text`);
      const otherRow = gesture.endsWith('-other');
      const neutral = page.locator(otherRow ? 'tr[data-log-id="3"] .exercise-name' : `${owner} .log-prescription`);
      const cancelled = gesture.startsWith('cancel-');
      const writes: Request[] = [];
      page.on('request', request => { if (isScoreWrite(request)) writes.push(request); });
      const storedRpe = async () => {
        const response = await page.request.get('/get_workout_logs');
        expect(response.ok()).toBe(true);
        const payload = await response.json();
        expect(payload.ok).toBe(true);
        return Number(payload.data.find((row: { id: number }) => row.id === 5)?.scored_rpe);
      };
      const point = (locator: typeof button) => locator.evaluate(node => {
        const box = node.getBoundingClientRect();
        const x = box.left + box.width / 2;
        const y = box.top + box.height / 2;
        if (!node.contains(document.elementFromPoint(x, y))) throw new Error('Gesture point is outside its target');
        return { x, y };
      });
      const nextPaint = () => page.evaluate(() => new Promise<void>(resolve =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      const onNeutral = (event: Input) => otherRow
        ? event.targetRow === '3' && event.onExerciseName
        : event.targetRow === '5' && event.onPrescription;
      const proof = async (label: string, start: number, acknowledgedWhileDown?: boolean) => {
        await nextPaint();
        const events = await page.evaluate(start => window.workoutLogOrdinary.input.slice(start), start);
        const requests = await Promise.all(writes.map(async request => ({
          body: request.postDataJSON(),
          status: (await request.response())?.status(),
        })));
        const receipt = {
          motion, gesture, events, requests, acknowledgedWhileDown,
          persisted: await storedRpe(), expanded: await button.getAttribute('aria-expanded'),
          draft: await input.inputValue(), focused: await input.evaluate(node => node === document.activeElement),
        };
        await attach(info, `rpe-${label}.json`, 'application/json', JSON.stringify(receipt));
        expect(events.map(event => event.type)).toEqual(['pointerdown', 'pointerup', 'click']);
        return receipt;
      };

      try {
        await page.locator(owner).evaluate(card => card.scrollIntoView({ block: 'center', behavior: 'instant' }));
        await page.locator(`${rpe} .log-trigger`).click();
        await expect(input).toBeFocused();
        await input.press('ControlOrMeta+a');
        await page.keyboard.type('9');
        await expect(input).toHaveValue('9');
        await expect(value).toHaveText('9');
        await expect(page.locator(rpe)).toHaveAttribute('data-sort-value', '10.0');
        await expect(page.locator(`${score(owner, 'rir')} .editable-text`)).toHaveText('1');
        expect(await storedRpe()).toBe(10);
        expect(writes).toHaveLength(0);
        if (otherRow) {
          await neutral.evaluate(node => {
            const box = node.getBoundingClientRect();
            if (box.bottom > innerHeight - 20) {
              window.scrollBy({ top: box.bottom - innerHeight + 20, behavior: 'instant' });
            }
          });
        }
        if (cancelled) {
          const start = await page.evaluate(() => window.workoutLogOrdinary.input.length);
          const endPoint = await point(neutral);
          const startPoint = await point(button);
          const common = await neutral.evaluate((node, detailsSelector) => {
            let ancestor = document.querySelector(detailsSelector);
            while (ancestor && !ancestor.contains(node)) ancestor = ancestor.parentElement;
            return { tag: ancestor?.tagName, row: ancestor?.closest('tr[data-log-id]')?.getAttribute('data-log-id') ?? null };
          }, details);
          await page.mouse.move(startPoint.x, startPoint.y);
          await page.mouse.down();
          try {
            await nextPaint();
            await expect(input).toBeFocused();
            await expect(input).toHaveValue('9');
            await expect(button).toHaveAttribute('aria-expanded', 'false');
            expect(writes).toHaveLength(0);
            await page.mouse.move(endPoint.x, endPoint.y, { steps: 4 });
          } finally {
            await page.mouse.up();
          }
          const { events: [down, up, click], requests, persisted, expanded, draft, focused } =
            await proof('cancelled-release', start);
          expect(down.onDetails && down.editor).toBe(true);
          expect(onNeutral(up)).toBe(true);
          expect(click.onDetails).toBe(false);
          expect({ tag: click.targetTag, row: click.targetRow }).toEqual(common);
          expect.soft(expanded).toBe('false');
          expect.soft(requests, 'dragging off Details discarded the click without submitting the draft').toEqual([]);
          expect.soft(persisted).toBe(10);
          expect.soft(focused).toBe(true);
          expect.soft(draft).toBe('9');
          if (requests.length || persisted !== 10 || !focused || draft !== '9') return;
        }

        // The next bona fide outside click uses the same live draft. Its
        // success proves the cancelled gesture did not poison later input.
        const start = await page.evaluate(() => window.workoutLogOrdinary.input.length);
        const accepted = gesture === 'accept';
        const endPoint = await point(accepted ? button : neutral);
        const acknowledgement = page.waitForResponse(response => isScoreWrite(response.request()), { timeout: 4000 })
          .catch(() => null);
        let acknowledgedWhileDown: boolean | undefined;
        if (otherRow) {
          // Keep the release at the physical press point. The acknowledged
          // blur can move the row and paint a toast under that point.
          await page.mouse.move(endPoint.x, endPoint.y);
          await page.mouse.down();
          try {
            acknowledgedWhileDown = (await acknowledgement)?.ok() ?? false;
          } finally {
            await page.mouse.up();
          }
        } else {
          await page.mouse.click(endPoint.x, endPoint.y);
        }
        const response = await acknowledgement;
        const { events, requests, expanded, persisted } = await proof(
          accepted ? 'accepted-details' : 'following-outside-click', start, acknowledgedWhileDown,
        );
        expect(response?.ok(), 'the real gesture received a score-write acknowledgement').toBe(true);
        expect((await response!.json()).ok).toBe(true);
        if (otherRow) {
          expect(onNeutral(events[0]), 'initial genuine press reached the adjacent exercise span').toBe(true);
          expect(acknowledgedWhileDown, 'the genuine outside press saved before release').toBe(true);
        } else {
          expect(events.every(accepted ? event => event.onDetails : onNeutral)).toBe(true);
        }
        expect(expanded).toBe(accepted ? 'true' : 'false');
        if (accepted) await expect(button).toBeFocused();
        await expect(input).toBeHidden();
        await expect(value).toHaveText('9');
        expect(requests).toHaveLength(1);
        expect(String(requests[0].body.id)).toBe('5');
        expect(requests[0].body.updates).toEqual({ scored_rir: 1, scored_rpe: 9 });
        expect(persisted).toBe(9);
      } finally {
        // Keep red and green arms independent on the shared disposable server.
        await Promise.all(writes.map(request => request.response()));
        if (await storedRpe() !== 10) {
          restoreSquatEffort();
          expect(await storedRpe()).toBe(10);
        }
      }
    });
  }
}

for (const [motion, holdMs] of [['no-preference', 180], ['reduce', 0]] as const) {
  test(`ordinary 320 px Bench Details accepts a native gesture with a live Squat draft in ${motion}`, async ({ page, baseURL }, info) => {
    await prepare(page, baseURL, 'dark', 320, 8, motion);
    await open(page, 'dark');
    const input = page.locator(`${rpe} input`);
    const value = page.locator(`${rpe} .editable-text`);
    const squatDetails = page.locator(details);
    const benchDetails = page.locator(`${bench} .log-details`);
    const writes: Request[] = [];
    page.on('request', request => { if (isScoreWrite(request)) writes.push(request); });
    const savedScores = async () => {
      const response = await page.request.get('/get_workout_logs');
      expect(response.ok()).toBe(true);
      const payload = await response.json();
      expect(payload.ok).toBe(true);
      return [5, 3].map(id => {
        const row = payload.data.find((candidate: { id: number }) => candidate.id === id);
        expect(row, `RPE fixture record ${id}`).toBeDefined();
        return { id, rpe: Number(row.scored_rpe) };
      });
    };
    const baseline = [{ id: 5, rpe: 10 }, { id: 3, rpe: 10 }];
    await expect(page.locator(`${bench} .exercise-name`)).toHaveText('Barbell Bench Press');
    expect(await page.locator(owner).evaluate(row => row.nextElementSibling?.getAttribute('data-log-id'))).toBe('3');
    expect(await savedScores()).toEqual(baseline);
    try {
      await page.locator(owner).evaluate(row => row.scrollIntoView({ block: 'center', behavior: 'instant' }));
      await page.locator(`${rpe} .log-trigger`).click();
      await expect(input).toBeFocused();
      await input.press('ControlOrMeta+a');
      await page.keyboard.type('9');
      await expect(input).toHaveValue('9');
      await expect(value).toHaveText('9');
      await expect(page.locator(rpe)).toHaveAttribute('data-sort-value', '10.0');
      await expect(page.locator(`${score(owner, 'rir')} .editable-text`)).toHaveText('1');
      const viewport = page.viewportSize()!;
      const bounds = await benchDetails.boundingBox();
      if (!bounds) throw new Error('Bench Details has no box');
      const wheel = Math.round(bounds.y + bounds.height / 2 - viewport.height * 0.62);
      const beforeWheel = await page.evaluate(() => scrollY);
      expect(wheel, 'Bench Details requires downward wheel scrolling').toBeGreaterThan(12);
      await page.mouse.move(8, Math.round(viewport.height * 0.45));
      await page.mouse.wheel(0, wheel);
      await page.waitForFunction(selector => {
        const button = document.querySelector(selector);
        if (!button) return false;
        const box = button.getBoundingClientRect();
        const x = Math.round(box.left + box.width / 2);
        const y = Math.round(box.top + box.height / 2);
        return y > innerHeight * 0.4 && y < innerHeight * 0.73 && button.contains(document.elementFromPoint(x, y));
      }, `${bench} .log-details`);
      expect(await page.evaluate(() => scrollY)).toBeGreaterThan(beforeWheel);
      await expect(input).toBeFocused();
      await expect(input).toHaveValue('9');
      await expect(squatDetails).toHaveAttribute('aria-expanded', 'false');
      await expect(benchDetails).toHaveAttribute('aria-expanded', 'false');
      expect(await savedScores()).toEqual(baseline);
      expect(writes).toHaveLength(0);

      const visible = await benchDetails.boundingBox();
      if (!visible) throw new Error('Bench Details disappeared after scrolling');
      const x = Math.round(visible.x + visible.width / 2);
      const y = Math.round(visible.y + visible.height / 2);
      const start = await page.evaluate(() => window.workoutLogOrdinary.input.length);
      const acknowledgement = page.waitForResponse(response => isScoreWrite(response.request()), { timeout: 4000 })
        .catch(() => null);
      let held;
      if (holdMs) {
        await page.mouse.move(x, y);
        await page.mouse.down();
        try {
          await new Promise(resolve => setTimeout(resolve, holdMs));
          held = {
            writes: writes.length, expanded: await benchDetails.getAttribute('aria-expanded'),
            focused: await input.evaluate(node => node === document.activeElement),
            draft: await input.inputValue(), benchBox: await benchDetails.boundingBox(),
          };
        } finally {
          await page.mouse.up();
        }
      } else {
        await page.mouse.click(x, y);
      }
      const response = await acknowledgement;
      const body = await response?.json();
      const events = await page.evaluate(start => window.workoutLogOrdinary.input.slice(start), start);
      const requests = writes.map(request => request.postDataJSON());
      const persisted = await savedScores();
      const expanded = await benchDetails.getAttribute('aria-expanded');
      const holdObservedMs = events.length >= 2 ? events[1].time - events[0].time : null;
      await attach(info, 'bench-details-with-squat-draft.json', 'application/json', JSON.stringify({
        motion, wheel, beforeWheel, point: { x, y }, visible, held, events, requests, persisted, expanded,
        holdObservedMs, acknowledgement: response?.status(),
      }));
      if (holdMs) {
        expect.soft(holdObservedMs).toBeGreaterThanOrEqual(holdMs - 5);
        expect.soft(held).toMatchObject({ writes: 0, expanded: 'false', focused: true, draft: '9' });
      }
      expect(events.map(event => event.type)).toEqual(['pointerdown', 'pointerup', 'click']);
      expect.soft(events.every(event => event.x === x && event.y === y && event.targetRow === '3' && event.onAnyDetails),
        'all native events at the fixed point reached Bench Details').toBe(true);
      expect.soft(expanded, 'Bench expanded on the first attempt').toBe('true');
      expect(response?.ok() && body?.ok).toBe(true);
      expect(requests).toEqual([{ id: '5', updates: { scored_rir: 1, scored_rpe: 9 } }]);
      expect(persisted).toEqual([{ id: 5, rpe: 9 }, baseline[1]]);
      await expect(benchDetails).toBeFocused();
      await expect(squatDetails).toHaveAttribute('aria-expanded', 'false');
      await expect(input).toBeHidden();
      await expect(value).toHaveText('9');
    } finally {
      await Promise.all(writes.map(request => request.response()));
      for (const { id, rpe } of await savedScores()) {
        if (rpe === 10) continue;
        expect(id).toBe(5);
        restoreSquatEffort();
      }
      expect(await savedScores()).toEqual(baseline);
    }
  });
}

test('ordinary keyboard editor focus paints an input edge and restores after the hidden-focus control',
  async ({ page, baseURL }, info) => {
    await prepare(page, baseURL, 'dark', 360);
    await open(page, 'dark');
    const trigger = page.locator(`${rpe} .log-trigger`);
    const input = page.locator(`${rpe} input`);
    await page.locator(owner).evaluate(card => card.scrollIntoView({ block: 'center', behavior: 'instant' }));
    await page.locator(`${rir} .log-trigger`).focus();
    await page.keyboard.press('Tab');
    await expect(trigger).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(input).toBeFocused();
    await expect(input).toHaveValue('10.0');
    expect(await input.evaluate(node => node.matches(':focus-visible'))).toBe(true);
    const picture = async (label: string, opacity: string) => {
      await expect(input).toHaveCSS('opacity', opacity);
      await input.evaluate(async node => {
        // Let the normal 200 ms editable transition finish on both the field
        // and its cell before taking the settled positive/negative pictures.
        await new Promise(requestAnimationFrame);
        const animations = [node, node.closest('.scored-cell')!].flatMap(element => element.getAnimations());
        await Promise.all(animations.map(animation => animation.finished));
      });
      const box = await input.boundingBox();
      if (!box) throw new Error('Expected a focused RPE editor in the frame');
      const screenshot = await page.screenshot({ animations: 'allow' });
      await attach(info, label + '.png', 'image/png', screenshot);
      return { png: screenshot.toString('base64'), box };
    };
    const baseline = await picture('visible-keyboard-focus', '1');
    const hidden = await page.addStyleTag({ content: `${rpe} input:focus { opacity: 0 !important; }` });
    await expect(input).toBeFocused();
    const negative = await picture('hidden-keyboard-focus-control', '0');
    await hidden.evaluate(tag => tag.parentNode?.removeChild(tag));
    await expect(input).toBeFocused();
    const restored = await picture('keyboard-focus-restored', '1');
    const changedEdge = await page.evaluate(async images => {
      const rasters = await Promise.all(images.map(async ({ png, box }) => {
        const img = new Image();
        img.src = 'data:image/png;base64,' + png;
        await img.decode();
        const canvas = document.createElement('canvas');
        canvas.width = img.width;
        canvas.height = img.height;
        const ctx = canvas.getContext('2d')!;
        ctx.drawImage(img, 0, 0);
        // The narrow band covers the input edge. The caret and its blink cycle
        // are outside this calculation.
        return ctx.getImageData(Math.ceil(box.x + box.width / 4), Math.round(box.y) - 3,
          Math.floor(box.width / 2), 8).data;
      }));
      const different = (left: Uint8ClampedArray, right: Uint8ClampedArray) =>
        left.filter((value, i) => i % 4 !== 3 && Math.abs(value - right[i]) >= 30).length;
      return { hidden: different(rasters[0], rasters[1]), restored: different(rasters[0], rasters[2]) };
    }, [baseline, negative, restored]);
    expect(changedEdge.hidden, 'hiding the still-focused editor removed its painted edge').toBeGreaterThan(20);
    expect(changedEdge.restored, 'removing the control restored the original edge paint').toBeLessThan(5);
    await page.keyboard.press('Escape');
    await expect(input).toBeHidden();
    await expect(trigger).toBeFocused();
  });
