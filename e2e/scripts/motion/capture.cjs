const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
let chromium;
let expect;
let settleOrdinary;
let PNG;
let jpegjs;

const [base, output, root, expectedHead, expectedTree] = process.argv.slice(2);
const viewport = { width: 390, height: 844 };
// Bootstrap's compiled .modal.fade .modal-dialog staging offset. A hidden
// display:none document box cannot report a pixel transform for this value.
const modalStagingY = -50;
const brandFontPath = '/static/vendor/fontawesome/webfonts/fa-brands-400.woff2';
const traceCategories = ['cc', 'viz', 'benchmark', 'blink.user_timing', 'devtools.timeline',
  'disabled-by-default-devtools.screenshot', 'disabled-by-default-display.framedisplayed'];
const logTrigger = '#clear-log-btn';
const menuTrigger = '#navbar [aria-controls="navbarNav"]';
const logCard = '#workout-log-table tbody tr[data-log-id]:first-child';
const cases = {
  menu: { trigger: menuTrigger, target: '#navbarNav', root: '#navbarNav', property: 'height',
    witnesses: ['#navbarNav #nav-workout-log', '#navbarNav #nav-workout-log i'] },
  modal: { trigger: logTrigger, target: '#clearLogModal .modal-dialog', root: '#clearLogModal', property: 'transform',
    witnesses: ['#clearLogModal .modal-content', '#clearLogModalLabel', '#clearLogModal .modal-body',
      '#clearLogModal .modal-footer [data-bs-dismiss="modal"]'] },
  drawer: { trigger: '#vpToggle', target: '#vpDrawer', root: '#vpDrawer', property: 'transform',
    witnesses: ['#vpDrawer .vp-close', '#vpDrawer .vp-row .vp-row__name'] },
  press: { trigger: logTrigger, target: logTrigger, root: logTrigger },
  disclosure: { trigger: logCard + ' .log-details', target: logCard, root: logCard,
    witnesses: [logCard + ' [data-key="actions"]', logCard + ' .log-details i', logCard + ' [data-field="planned_min_reps"]'] },
};
const mutations = {
  'menu-endpoint-jump': ['menu', 'no-preference', 'ordinary-open-travel'],
  'truncated-modal-exit': ['modal', 'no-preference', 'ordinary-close-visible-end'],
  'truncated-drawer-exit': ['drawer', 'no-preference', 'ordinary-close-visible-end'],
  'one-frame-button-lift': ['press', 'no-preference', 'press-stable-bounds'],
  'slow-disclosure-descendant': ['disclosure', 'no-preference', 'disclosure-open-descendants'],
  'reduced-motion-css': ['drawer', 'reduce', 'reduced-open-first-endpoint'],
};
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const read = file => JSON.parse(fs.readFileSync(path.join(output, file), 'utf8'));
const write = (file, value) => fs.writeFileSync(path.join(output, file), JSON.stringify(value, null, 2) + '\n');
const sha = data => crypto.createHash('sha256').update(data).digest('hex');

// The server refuses a write that does not name its isolation run.
const runHeaders = { 'X-HT-Run': process.env.HT_RUN_ID };
// A revision with a reset generation refuses a write that does not name it.
// Read once from Home, before the first write. An older revision has none.
let generationHeaders = {};

async function localJson(setup, route, data) {
  const url = base + route;
  const response = await fetch(url, {
    redirect: 'error',
    signal: AbortSignal.timeout(10000),
    ...(data ? { method: 'POST', headers: {
      ...generationHeaders, ...runHeaders, 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest',
    }, body: JSON.stringify(data) } : {}),
  });
  assert.equal(response.url, url);
  assert.equal(response.status, 200, route);
  assert.match(response.headers.get('content-type'), /application\/json/);
  setup.push({ route, method: data ? 'POST' : 'GET', status: response.status, input: data });
  return response.json();
}

function armTrace({ name, trigger, target, root, witnesses = [], mutation }) {
  const control = document.querySelector(trigger);
  const surface = document.querySelector(target);
  const overlay = document.querySelector(root);
  if (!control || !surface || !overlay) throw new Error('Missing traced surface');
  const observed = witnesses.map((selector, index) => {
    const node = name === 'drawer' && index === 1
      ? [...document.querySelectorAll(selector)].find(label => label.textContent.trim() === 'Chest')
      : document.querySelector(selector);
    if (!node) throw new Error('Missing painted witness ' + selector);
    return node;
  });
  const nodes = [...new Set([control, surface, overlay, ...observed])];
  const now = () => performance.now();
  const frames = [];
  const events = [];
  const activations = [];
  const markers = {};
  const listeners = new AbortController();
  let restorePress;
  let pending;
  let frameId;
  let watchKeyboardActivation = false;
  const stamp = event => {
    if (event.isTrusted && watchKeyboardActivation && event.type === 'click' && control.contains(event.target)) {
      activations.push({ ms: now(), event: event.type, detail: event.detail, target: control.id });
      watchKeyboardActivation = false;
    }
    if (!event.isTrusted || !pending || pending.type !== event.type ||
        (pending.key && pending.key !== event.key) ||
        (pending.selector && !event.target.closest?.(pending.selector))) return;
    const mark = performance.mark('motion-input-' + pending.label);
    markers[pending.label] = {
      ms: mark.startTime, event: event.type, key: event.key, pointerType: event.pointerType,
      target: event.target.id || event.target.tagName, trusted: event.isTrusted,
    };
    if (name === 'drawer' && pending.label === 'open' && event.type === 'keydown') watchKeyboardActivation = true;
    if (mutation === 'one-frame-button-lift' && pending.label === 'open') {
      const previous = control.getAttribute('style');
      control.style.setProperty('transition', 'none', 'important');
      control.style.setProperty('translate', '0 -4px', 'important');
      restorePress = () => {
        if (previous === null) control.removeAttribute('style');
        else control.setAttribute('style', previous);
      };
    }
    if (pending.label === 'close' && mutation === 'truncated-modal-exit') {
      setTimeout(() => overlay.style.setProperty('visibility', 'hidden', 'important'), 145);
    }
    if (pending.label === 'close' && mutation === 'truncated-drawer-exit') {
      setTimeout(() => overlay.style.setProperty('visibility', 'hidden', 'important'), 145);
    }
    pending = null;
  };
  for (const type of ['click', 'keydown', 'pointerdown', 'pointermove', 'pointerup']) {
    window.addEventListener(type, stamp, { capture: true, signal: listeners.signal });
  }
  const track = event => {
    if (!nodes.includes(event.target) && !control.contains(event.target)) return;
    events.push({ ms: now(), event: event.type,
      surface: event.target === surface ? 'target' : event.target === overlay ? 'root' : 'descendant',
      property: event.propertyName, elapsed: event.elapsedTime });
  };
  for (const type of ['transitionrun', 'transitionstart', 'transitionend', 'transitioncancel',
    'animationstart', 'animationend', 'show.bs.modal', 'shown.bs.modal', 'hide.bs.modal',
    'hidden.bs.modal', 'show.bs.collapse', 'shown.bs.collapse', 'hide.bs.collapse', 'hidden.bs.collapse']) {
    document.addEventListener(type, track, { capture: true, signal: listeners.signal });
  }
  const attributes = new MutationObserver(records => {
    for (const entry of records) {
      events.push({ ms: now(), event: 'attribute', attribute: entry.attributeName,
        surface: entry.target === control ? 'control' : entry.target === overlay ? 'root' : entry.target.id,
        previous: entry.oldValue, value: entry.target.getAttribute(entry.attributeName) });
    }
  });
  for (const node of [overlay, control, document.body, document.querySelector('#main-content')].filter(Boolean)) {
    attributes.observe(node, { attributes: true, attributeOldValue: true,
      attributeFilter: ['style', 'class', 'aria-expanded', 'aria-hidden', 'inert'] });
  }
  const rectValues = ({ x, y, width, height }) => [x, y, width, height];
  const paintValues = style => [style.color, style.backgroundColor, style.borderTopColor, style.boxShadow];
  const describe = node => {
    const style = getComputedStyle(node);
    return { rect: rectValues(node.getBoundingClientRect()), paint: paintValues(style), transform: style.transform,
      display: style.display, visibility: style.visibility, opacity: Number(style.opacity) };
  };
  const snapshot = () => {
    const ms = now();
    const rect = surface.getBoundingClientRect();
    const style = getComputedStyle(surface);
    const rootStyle = getComputedStyle(overlay);
    const transform = style.transform === 'none' ? new DOMMatrixReadOnly() : new DOMMatrixReadOnly(style.transform);
    const active = document.activeElement;
    const hit = node => {
      const r = node.getBoundingClientRect();
      const edge = [Math.max(r.left, 0), Math.max(r.top, 0), Math.min(r.right, innerWidth), Math.min(r.bottom, innerHeight)];
      if (edge[2] <= edge[0] || edge[3] <= edge[1]) return false;
      return [0.15, 0.5, 0.85].some(y => node.contains(document.elementFromPoint(
        (edge[0] + edge[2]) / 2, edge[1] + (edge[3] - edge[1]) * y)));
    };
    const backdrop = document.querySelector('#vpBackdrop:not([hidden]), .modal-backdrop');
    const subtree = [...new Set(observed.flatMap(node => [node, ...node.querySelectorAll('*')]))];
    return {
      ms, rect: rectValues(rect),
      opacity: Number(rootStyle.opacity), display: rootStyle.display, visibility: style.visibility,
      paint: paintValues(style), transform: style.transform, translate: style.translate,
      translationY: transform.m42, transition: style.transition, rootTransition: rootStyle.transition,
      hit: hit(surface), witnesses: observed.map(node => ({ ...describe(node), hit: hit(node) })),
      subtree: subtree.map(describe),
      active: surface.matches(':active'), hovered: control.matches(':hover'), expanded: control.getAttribute('aria-expanded'),
      className: overlay.className,
      focusVisible: control.matches(':focus-visible'), outline: getComputedStyle(control).outline,
      hidden: overlay.getAttribute('aria-hidden'), focus: active.id || active.getAttribute('aria-label') || active.tagName,
      focusInside: overlay.contains(active), focusTrigger: control === active, bodyOverflow: document.body.style.overflow,
      mainInert: document.querySelector('#main-content')?.inert, scroll: [scrollX, scrollY],
      backdrop: backdrop ? describe(backdrop) : null,
      motions: [...new Set([...nodes, ...subtree])].flatMap(node => node.getAnimations().map(a => ({
        surface: node === surface ? 'target' : node === overlay ? 'root' : 'descendant', property: a.transitionProperty,
        name: a.animationName, state: a.playState, time: a.currentTime,
        timing: a.effect?.getComputedTiming().duration, progress: a.effect?.getComputedTiming().progress,
      }))),
    };
  };
  const record = raf => {
    const mark = performance.mark('motion-raf-' + frames.length);
    frames.push({ ...snapshot(), ms: mark.startTime, raf });
    if (restorePress) {
      requestAnimationFrame(restorePress);
      restorePress = undefined;
    }
    frameId = requestAnimationFrame(record);
  };
  frameId = requestAnimationFrame(record);
  window.step5Trace = {
    arm(action) {
      if (pending || markers[action.label] !== undefined) throw new Error('Duplicate or missing input marker');
      pending = action;
    },
    stop() {
      cancelAnimationFrame(frameId);
      listeners.abort();
      attributes.disconnect();
      if (pending) throw new Error('Unobserved input: ' + pending.label);
      return { timeOrigin: performance.timeOrigin, frames, events, markers, activations };
    },
  };
}

async function openFilmstrip(page) {
  const session = await page.context().newCDPSession(page);
  const frames = [];
  const events = [];
  const acknowledgements = [];
  const errors = [];
  const complete = new Promise(resolve => session.once('Tracing.tracingComplete', resolve));
  session.on('Tracing.dataCollected', batch => {
    for (const event of batch.value) {
      if (event.name.startsWith('motion-') || ['AnimationFrame', 'AnimationFrame::Render',
        'AnimationFrame::Presentation', 'Display::FrameDisplayed', 'Display::DrawAndSwap', 'Screenshot'].includes(event.name)) {
        events.push(event);
      }
    }
  });
  session.on('Page.screencastFrame', ({ data, metadata, sessionId }) => {
    acknowledgements.push(session.send('Page.screencastFrameAck', { sessionId })
      .catch(error => errors.push(String(error))));
    if (Number.isFinite(metadata.timestamp)) frames.push({ data, seconds: metadata.timestamp });
  });
  await session.send('Tracing.start', { categories: traceCategories.join(','), options: 'record-as-much-as-possible' });
  await session.send('Page.startScreencast', { format: 'png', maxWidth: viewport.width,
    maxHeight: viewport.height, everyNthFrame: 1 });
  return async () => {
    await session.send('Page.stopScreencast');
    await Promise.all(acknowledgements);
    await session.send('Tracing.end');
    const result = await complete;
    await session.detach();
    assert.deepEqual(errors, [], 'CDP screencast errors');
    assert.notEqual(result.dataLossOccurred, true, 'Chromium trace reported lost data');
    return { native: frames, events: events.sort((a, b) => a.ts - b.ts) };
  };
}

function traceBracket(events, name, mark) {
  const boundaries = events.filter(event => event.name === name && event.pid === mark.pid &&
    event.tid === mark.tid && (event.ph === 'b' || event.ph === 'e'));
  const begin = boundaries.findLast(event => event.ts < mark.ts);
  const end = boundaries.find(event => event.ts > mark.ts);
  if (begin?.ph !== 'b' || end?.ph !== 'e' || !begin.id2?.local || begin.id2.local !== end.id2?.local) return null;
  return { begin, end };
}

function firstPresentation(frames, timeline, input, label, events) {
  const sample = frames.findIndex(frame => frame.ms >= input);
  const next = frames[sample + 1];
  const previous = frames[sample - 1];
  const cadence = frames.slice(1, 13).map((frame, i) => frame.raf - frames[i].raf).sort((a, b) => a - b)[5];
  const prior = timeline.findLast(frame => frame.ms < input);
  const marker = events.find(event => event.name === 'motion-input-' + label &&
    Math.abs(event.args?.data?.startTime - input) < 0.001);
  const raf = events.find(event => event.name === 'motion-raf-' + sample);
  const complete = previous && next && marker && raf && marker.pid === raf.pid && marker.tid === raf.tid && cadence > 0;
  const animation = raf ? traceBracket(events, 'AnimationFrame', raf) : null;
  const render = raf ? traceBracket(events, 'AnimationFrame::Render', raf) : null;
  const enclosed = animation && render && render.begin.ts >= animation.begin.ts && render.end.ts <= animation.end.ts;
  const eligible = marker && raf ? events.filter(event => event.name === 'AnimationFrame::Presentation' &&
    event.pid === raf.pid && event.tid === raf.tid && event.ts >= marker.ts && event.args?.begin_frame_id?.source_id > 0 &&
    event.args.begin_frame_id.sequence_number > 0) : [];
  const earliest = eligible[0];
  const frameId = earliest?.args?.begin_frame_id;
  // Chrome can report duplicate animation IDs for the same display frame.
  // Search only that first frame's group and require its own rAF bracket.
  const firstFrame = earliest ? eligible.filter(event => event.ts === earliest.ts &&
    event.args.begin_frame_id.source_id === frameId.source_id &&
    event.args.begin_frame_id.sequence_number === frameId.sequence_number) : [];
  const ambiguousFrame = earliest && eligible.filter(event => event.ts === earliest.ts).length !== firstFrame.length;
  const linkedEvents = firstFrame.filter(event => event.args.id === animation?.begin.args?.id);
  const presented = linkedEvents.length === 1 ? linkedEvents[0] : earliest;
  const beforeFirstRaf = presented && presented.ts < raf.ts;
  const beginId = animation?.begin.args?.animation_frame_timing_info?.begin_frame_id;
  const owned = Boolean(enclosed && linkedEvents.length === 1 && beginId?.source_id === frameId?.source_id);
  const coalescence = (() => {
    if (!owned || beginId.sequence_number + 1 !== frameId.sequence_number) return null;
    const nextRaf = events.find(item => item.name === 'motion-raf-' + (sample + 1));
    if (!nextRaf || nextRaf.pid !== raf.pid || nextRaf.tid !== raf.tid || nextRaf.ts >= presented.ts) return null;
    const nextAnimation = traceBracket(events, 'AnimationFrame', nextRaf);
    const nextRender = traceBracket(events, 'AnimationFrame::Render', nextRaf);
    const nextId = nextAnimation?.begin.args?.animation_frame_timing_info?.begin_frame_id;
    if (!nextId || nextId.source_id !== frameId.source_id || nextId.sequence_number !== frameId.sequence_number ||
      nextAnimation.begin.ts <= animation.end.ts || !nextRender ||
      nextRender.begin.ts < nextAnimation.begin.ts || nextRender.end.ts > nextAnimation.end.ts ||
      nextAnimation.end.ts > presented.ts) return null;
    const rendererId = nextAnimation.begin.args.id;
    if (typeof rendererId !== 'string' || rendererId === animation.begin.args.id) return null;
    const reports = events.filter(event => event.name === 'AnimationFrame::Presentation' &&
      event.pid === nextRaf.pid && event.tid === nextRaf.tid && event.args?.id === rendererId);
    if (reports.length !== 1) return null;
    const report = reports[0];
    const clearFeedback = report.ts >= nextAnimation.end.ts && report.ts < presented.ts &&
      report.args.begin_frame_id?.source_id === 0 && report.args.begin_frame_id.sequence_number === 0;
    const sharedFeedback = firstFrame.includes(report);
    if (!clearFeedback && !sharedFeedback) return null;
    return { rendererId, sequence: nextId.sequence_number, at: report.ts,
      kind: clearFeedback ? 'no-independent-presentation' : 'shared-display' };
  })();
  const coalesced = Boolean(coalescence);
  const linked = owned && (beginId.sequence_number === frameId.sequence_number || coalesced);
  // Coverage uses Chromium's rAF epochs. A callback marker can be delayed
  // within an epoch, and the trace bracket still has to own the first display.
  const frame = frames[sample];
  const coverage = complete && next.raf > frame.raf && frame.raf > previous.raf &&
    next.raf - frame.raf < cadence * 1.8 && frame.raf - previous.raf < cadence * (coalesced ? 2.1 : 1.8);
  const display = presented && events.find(event => event.name === 'Display::FrameDisplayed' && event.ts === presented.ts);
  const sourceShots = frameId ? events.filter(event => event.name === 'Screenshot' &&
    Number.isFinite(event.ts) && typeof event.args?.snapshot === 'string' && event.args?.source_id === frameId.source_id) : [];
  const shots = sourceShots.filter(event => event.args.frame_sequence === frameId.sequence_number);
  const shot = shots.length === 1 ? shots[0] : undefined;
  const clock = timestamp => (timestamp - marker.ts) / 1000 + input;
  const actualCapture = shot ? clock(shot.ts) : null;
  const forecast = shot && Number.isFinite(shot.args.expected_display_time) ? clock(shot.args.expected_display_time) : null;
  const tolerance = Math.min(1.8, cadence * 0.44);
  const nativeMatches = actualCapture === null ? [] : timeline.filter(frame =>
    Math.abs(frame.ms - actualCapture) < tolerance);
  const exact = nativeMatches.length === 1 ? nativeMatches[0] : undefined;
  const competingShots = exact ? sourceShots.filter(event => event !== shot &&
    Math.abs(exact.ms - clock(event.ts)) < tolerance).map(event => ({ ts: event.ts, sequence: event.args.frame_sequence })) : [];
  const displayEligible = Boolean(coverage && !beforeFirstRaf && !ambiguousFrame && prior && linked && display && shot);
  return { sample, prior: prior?.index, native: exact?.index, cadence,
    at: frames[sample]?.ms, until: next?.ms, priorRaf: previous?.ms, traceAt: raf?.ts,
    presentation: presented ? {
      ts: presented.ts, display: display?.ts, id: presented.args.id, frameId, beforeFirstRaf, linked, ambiguousFrame,
      coalesced, coalescence,
      animationStart: animation?.begin.ts, animationEnd: animation?.end.ts, renderStart: render?.begin.ts, renderEnd: render?.end.ts,
      screenshotAt: shot?.ts, actualCapture, forecast, tolerance, competingShots, displayEligible,
      nativeMatches: nativeMatches.map(frame => frame.index),
    } : null,
    status: displayEligible && exact && !competingShots.length
      ? 'interval-captured' : 'unresolved' };
}

function causalEvidence(name, label, trace) {
  const marker = trace.markers[label];
  let event;
  if (name === 'drawer' || name === 'disclosure') {
    const attribute = name === 'drawer' ? 'aria-hidden' : 'aria-expanded';
    const surface = name === 'drawer' ? 'root' : 'control';
    event = trace.events.find(e => e.ms >= marker.ms && e.event === 'attribute'
      && e.attribute === attribute && e.surface === surface && e.value !== e.previous);
  } else if (name === 'menu' || name === 'modal') {
    const operation = label === 'open' ? 'show' : 'hide';
    event = trace.events.find(e => e.ms >= marker.ms && e.event === operation + '.bs.' + (name === 'menu' ? 'collapse' : 'modal'));
  } else {
    event = { ms: marker.ms, event: marker.event };
  }
  return { event, ...(name === 'drawer' && label === 'open' ? { click: trace.activations[0] } : {}) };
}

function saveFilmstrip(name, key, trace, { native, events }) {
  const { frames, markers, timeOrigin } = trace;
  const timeline = native.map(({ seconds }, index) => {
    const ms = seconds * 1000 - timeOrigin;
    return { index, ms, sample: frames.findLastIndex(frame => frame.ms <= ms) };
  });
  assert.ok(timeline.every((frame, index) => index === 0 || frame.ms >= timeline[index - 1].ms),
    'Native swap timestamps went backward');
  const first = {};
  const selected = new Set();
  for (const [label, marker] of Object.entries(markers)) {
    if (label.startsWith('trap-')) continue;
    const interval = firstPresentation(frames, timeline, marker.ms, label, events);
    const causal = causalEvidence(name, label, trace);
    first[label] = { ...interval, input: marker.ms, causal };
    if (interval.presentation?.screenshotAt) {
      const frameId = interval.presentation.frameId;
      const shot = events.find(event => event.name === 'Screenshot' && event.args?.source_id === frameId.source_id &&
        event.args?.frame_sequence === frameId.sequence_number && event.ts === interval.presentation.screenshotAt);
      const file = key + '-' + label + '-trace.jpg';
      fs.writeFileSync(path.join(output, file), Buffer.from(shot.args.snapshot, 'base64'));
      first[label].presentation.traceJpeg = file;
    }
    if (interval.prior !== undefined) selected.add(interval.prior);
    if (interval.native !== undefined) selected.add(interval.native);
    for (const frame of timeline) {
      if (frame.ms >= marker.ms && frame.ms < marker.ms + 480) selected.add(frame.index);
    }
  }
  const saved = [...selected].map(index => {
    const file = `${key}-native-${index}.png`;
    fs.writeFileSync(path.join(output, file), Buffer.from(native[index].data, 'base64'));
    return { ...timeline[index], file };
  });
  const compositor = key + '-compositor.json';
  write(compositor, { events });
  return { first, frames: timeline, saved, compositor };
}

function readPng(file) {
  const bytes = fs.readFileSync(path.join(output, file));
  assert.equal(bytes.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
  const { width, height, data: pixels } = PNG.sync.read(bytes);
  assert.deepEqual([width, height], [viewport.width, viewport.height], 'Native PNG must preserve viewport pixels');
  return { width, height, channels: 4, pixels };
}
function pixel(image, x, y) {
  x = Math.floor(x);
  y = Math.floor(y);
  if (x < 0 || y < 0 || x >= image.width || y >= image.height) return null;
  const offset = (y * image.width + x) * image.channels;
  return [image.pixels[offset], image.pixels[offset + 1], image.pixels[offset + 2]];
}

const distance = (a, b) => a.reduce((sum, value, i) => sum + Math.abs(value - b[i]), 0);
const luminance = p => p[0] * 0.21 + p[1] * 0.72 + p[2] * 0.07;
const inside = ([x, y, width, height], padding = 1) =>
  [x + padding, y + padding, Math.max(0, width - 2 * padding), Math.max(0, height - 2 * padding)];

function pixelMatch(actual, expected, alternative, box) {
  const [left, top, width, height] = box;
  let distinctive = 0;
  let matches = 0;
  for (let y = Math.floor(top); y < top + height; y++) {
    for (let x = Math.floor(left); x < left + width; x++) {
      const reference = pixel(expected, x, y);
      const other = pixel(alternative, x, y);
      const candidate = pixel(actual, x, y);
      if (!reference || !other || !candidate || distance(reference, other) < 18) continue;
      distinctive++;
      const error = distance(reference, candidate);
      if (error <= 18 && error + 7 < distance(other, candidate)) matches++;
    }
  }
  return { distinctive, matches, qualified: distinctive >= 6 && matches / distinctive >= 0.78 };
}

function pixelStable(actual, expected, box) {
  const [left, top, width, height] = box;
  let samples = 0;
  let matches = 0;
  for (let y = Math.floor(top); y < top + height; y++) {
    for (let x = Math.floor(left); x < left + width; x++) {
      const reference = pixel(expected, x, y);
      const candidate = pixel(actual, x, y);
      if (!reference || !candidate) continue;
      samples++;
      if (distance(reference, candidate) <= 12) matches++;
    }
  }
  return { samples, matches, qualified: samples >= 6 && matches / samples >= 0.95 };
}

function pixelFootprint(native, thumbnail, x, y) {
  const left = x * native.width / thumbnail.width;
  const top = y * native.height / thumbnail.height;
  const right = (x + 1) * native.width / thumbnail.width;
  const bottom = (y + 1) * native.height / thumbnail.height;
  const totals = [0, 0, 0];
  for (let row = Math.floor(top); row < Math.ceil(bottom); row++) {
    for (let col = Math.floor(left); col < Math.ceil(right); col++) {
      const weight = (Math.min(right, col + 1) - Math.max(left, col)) *
        (Math.min(bottom, row + 1) - Math.max(top, row));
      const sample = pixel(native, col, row);
      for (let channel = 0; channel < totals.length; channel++) totals[channel] += sample[channel] * weight;
    }
  }
  return totals.map(value => value / ((right - left) * (bottom - top)));
}

function compareTracePhoto(photo, native, regions, required = Object.keys(regions)) {
  const bytes = Buffer.isBuffer(photo) ? photo : fs.readFileSync(path.join(output, photo));
  const shot = jpegjs.decode(bytes, { useTArray: true });
  const image = { width: shot.width, height: shot.height, channels: 4, pixels: shot.data };
  const sameViewport = image.width <= native.width && image.height <= native.height &&
    Math.abs(image.width / native.width - image.height / native.height) <= 1 / native.width + 1 / native.height;
  const patch = Object.entries(regions).map(([name, [left, top, width, height]]) => {
    let samples = 0;
    let matches = 0;
    for (const y of [0.15, 0.32, 0.5, 0.68, 0.85]) {
      for (const x of [0.12, 0.3, 0.5, 0.7, 0.88]) {
        const aroundX = left + width * x;
        const aroundY = top + height * y;
        const col = Math.floor(aroundX * image.width / native.width);
        const row = Math.floor(aroundY * image.height / native.height);
        const q = pixel(image, col, row);
        if (!q) continue;
        const p = pixelFootprint(native, image, col, row);
        samples++;
        if (distance(p, q) <= 72) matches++;
      }
    }
    return { name, samples, matches, qualified: samples >= 6 && matches / samples >= 0.78 };
  });
  return { resolution: [image.width, image.height], sameViewport, patches: patch,
    required, qualified: sameViewport && required.length > 0 && required.every(name =>
      patch.some(item => item.name === name && item.qualified)) };
}

function glyphMatch(actual, reference, actualBox, referenceBox, underlay, opacity = 1) {
  const [x, y] = actualBox;
  const [left, top, width, height] = referenceBox;
  let samples = 0;
  let matches = 0;
  for (let dy = 1; dy < height - 1; dy++) {
    for (let dx = 1; dx < width - 2; dx++) {
      const r1 = pixel(reference, left + dx, top + dy);
      const r2 = pixel(reference, left + dx + 2, top + dy);
      const p1 = pixel(actual, x + dx, y + dy);
      const p2 = pixel(actual, x + dx + 2, y + dy);
      if (!r1 || !r2 || !p1 || !p2) continue;
      const edge = luminance(r1) - luminance(r2);
      if (Math.abs(edge) < 28) continue;
      samples++;
      let observed = luminance(p1) - luminance(p2);
      if (underlay) {
        const b1 = pixel(underlay, x + dx, y + dy);
        const b2 = pixel(underlay, x + dx + 2, y + dy);
        if (!b1 || !b2 || distance(b1, p1) + distance(b2, p2) < 2) continue;
        observed -= (1 - opacity) * (luminance(b1) - luminance(b2));
      }
      if (Math.sign(edge) * observed >= (underlay ? Math.max(0.75, 2.5 * opacity) : 2.5)) matches++;
    }
  }
  return { samples, matches, qualified: samples >= 8 && matches / samples >= 0.57 };
}

function edgeMatch(name, actual, opened, closed, rect, stable, phase) {
  if (name === 'modal') {
    const [left, top, width] = rect;
    const [ox, oy, ow] = stable;
    let samples = 0;
    let matches = 0;
    for (const fraction of [0.16, 0.33, 0.5, 0.67, 0.84]) {
      const referenceInside = pixel(opened, ox + ow * fraction, oy + 4);
      const referenceOutside = pixel(opened, ox + ow * fraction, oy - 4);
      const actualInside = pixel(actual, left + width * fraction, top + 4);
      const actualOutside = pixel(actual, left + width * fraction, top - 4);
      if (!referenceInside || !referenceOutside || !actualInside || !actualOutside) continue;
      const contrast = luminance(referenceInside) - luminance(referenceOutside);
      if (Math.abs(contrast) < 12) continue;
      samples++;
      if (Math.sign(contrast) * (luminance(actualInside) - luminance(actualOutside)) >= 2.5) matches++;
    }
    return { samples, matches, qualified: samples >= 2 && matches / samples >= 0.6 };
  }
  const [x, y, width, height] = rect;
  const [ox, oy, ow, oh] = stable;
  const horizontal = name === 'menu';
  let samples = 0;
  let matches = 0;
  let outsideSamples = 0;
  let outsideMatches = 0;
  for (const fraction of [0.06, 0.19, 0.34, 0.47, 0.63, 0.81, 0.92]) {
    for (const offset of [0.8, 2.2, 4.2]) {
      if (horizontal && height < offset) continue;
      const probe = horizontal ? [x + width * fraction, y + height - offset] : [x + offset, y + height * fraction];
      const corresponding = horizontal ? [ox + ow * fraction, oy + oh - offset] : [ox + offset, oy + oh * fraction];
      const reference = pixel(opened, ...corresponding);
      const under = pixel(closed, ...probe);
      const value = pixel(actual, ...probe);
      if (!reference || !under || !value || distance(reference, under) < 9) continue;
      samples++;
      if (distance(value, reference) <= 21 && distance(value, reference) + 4 < distance(value, under)) matches++;
      if (horizontal || phase === 'close') {
        const across = horizontal ? [probe[0], y + height + 1 + offset] : [x - 1 - offset, probe[1]];
        const outer = pixel(closed, ...across);
        const actualOuter = pixel(actual, ...across);
        if (!outer || !actualOuter || distance(reference, outer) < 12) continue;
        outsideSamples++;
        if (distance(outer, actualOuter) <= 18 && distance(outer, actualOuter) + 4 < distance(reference, actualOuter)) {
          outsideMatches++;
        }
      }
    }
  }
  return { samples, matches, qualified: samples >= 2 && matches / samples >= 0.57, outsideSamples, outsideMatches,
    boundary: outsideSamples >= 2 && outsideMatches / outsideSamples >= 0.57 };
}

function endpointRegions(name, trace, label) {
  const limit = label === 'open' ? trace.markers['trap-back']?.ms ?? trace.markers.close.ms : trace.markers.close.ms;
  const open = trace.frames.findLast(frame => frame.ms < limit);
  const start = trace.frames.findLast(frame => frame.ms < trace.markers.open.ms);
  const [x, y, width, height] = open.rect;
  if (name === 'menu') {
    return {
      'Log link icon': inside(open.witnesses[1].rect, -1),
      'low menu panel': [x + 4, y + height * 0.68, width - 8, Math.min(30, height * 0.1)],
    };
  }
  if (name === 'modal') {
    const [left, top, w, h] = open.witnesses[0].rect;
    return {
      'Confirm Clear Log title': inside(open.witnesses[1].rect, -1),
      'dialog content boundary': [left + w * 0.25, top + h - 8, w * 0.5, 5],
      [open.backdrop && visible(open.backdrop) ? 'modal scrim' : 'unchanged off-dialog margin']:
        [8, viewport.height - 90, 18, 18],
    };
  }
  if (name === 'drawer') {
    return {
      'Chest target ink': inside(open.witnesses[1].rect, -1),
      'drawer left edge': [x + 1, y + height * 0.68, 8, 30],
      'uncovered drawer scrim': [2, viewport.height - 60, Math.max(0, Math.min(12, x - 4)), 16],
    };
  }
  if (name === 'disclosure') {
    return { 'Details chevron': inside(open.witnesses[1].rect, -2),
      'revealed planned field': inside(open.witnesses[2].rect, -1) };
  }
  return { 'Clear Log foreground, fill and border': inside(start.rect, 0) };
}

function compareRegions(regions, actual, expected, alternative) {
  return Object.fromEntries(Object.entries(regions).map(([name, box]) =>
    [name, { box, ...(name === 'unchanged off-dialog margin' ? pixelStable(actual, expected, box)
      : pixelMatch(actual, expected, alternative, box)) }]));
}

function bindAdjacentModalRasters(period, timeline, events, regions, asset) {
  const first = period.presentation;
  if (!first?.displayEligible || first.nativeMatches.length !== 2) return null;
  const displayEvents = events.filter(event => event.name === 'Display::FrameDisplayed');
  const currentDisplays = displayEvents.filter(event => event.ts === first.display);
  if (currentDisplays.length !== 1) return null;
  const display = currentDisplays[0];
  const nextDisplays = displayEvents.filter(event =>
    event.pid === display.pid && event.tid === display.tid && event.ts > display.ts);
  const next = nextDisplays[0];
  if (!next || nextDisplays[1]?.ts === next.ts) return null;

  const presentations = events.filter(event => event.name === 'AnimationFrame::Presentation');
  const owner = presentations.find(event => event.ts === display.ts && event.args?.id === first.id);
  if (!owner) return null;
  const nextOwners = presentations.filter(event => event.ts === next.ts && event.pid === owner.pid && event.tid === owner.tid);
  const nextId = nextOwners[0]?.args?.begin_frame_id;
  const { source_id: source, sequence_number: sequence } = first.frameId;
  if (nextOwners.length !== 1 || nextId?.source_id !== source || nextId.sequence_number <= sequence) return null;

  const shots = events.filter(event => event.name === 'Screenshot' && event.args?.source_id === source);
  const firstShots = shots.filter(event => event.args.frame_sequence === sequence);
  const nextShots = shots.filter(event => event.args.frame_sequence === nextId.sequence_number);
  if (firstShots.length !== 1 || nextShots.length !== 1) return null;
  const [original] = firstShots;
  const [adjacent] = nextShots;
  if (original.ts !== first.screenshotAt || adjacent.ts <= original.ts ||
    !original.args.snapshot || !adjacent.args.snapshot || original.args.snapshot === adjacent.args.snapshot) return null;
  const captureTime = shot => first.actualCapture + (shot.ts - original.ts) / 1000;
  const native = timeline.filter(frame => Math.abs(frame.ms - captureTime(adjacent)) < first.tolerance);
  if (native.length !== 2 || native.some((frame, index) => frame.index !== first.nativeMatches[index] ||
    shots.some(shot => shot !== original && shot !== adjacent && Math.abs(frame.ms - captureTime(shot)) < first.tolerance))) {
    return null;
  }
  // Match physical paint in both directions without using the expected modal endpoint.
  const originalPhoto = Buffer.from(original.args.snapshot, 'base64');
  const adjacentPhoto = Buffer.from(adjacent.args.snapshot, 'base64');
  const pairs = native.map(frame => {
    const png = asset(frame.index);
    return { native: frame.index, capture: frame.ms,
      first: png ? compareTracePhoto(originalPhoto, png, regions) : null,
      next: png ? compareTracePhoto(adjacentPhoto, png, regions) : null };
  });
  const [earlier, later] = pairs;
  const matched = earlier.first?.qualified && earlier.next && !earlier.next.qualified &&
    later.next?.qualified && later.first && !later.first.qualified;
  return { matched: Boolean(matched), native: matched ? earlier.native : null, pairs,
    first: { frameId: first.frameId, displayedAt: display.ts, screenshotAt: original.ts },
    next: { frameId: nextId, displayedAt: next.ts, displayMs: captureTime(next), screenshotAt: adjacent.ts } };
}

function presentEndpoints(name, trace, proof, images) {
  const { first, saved } = trace.filmstrip;
  const asset = index => {
    const item = saved.find(frame => frame.index === index);
    return item ? images.get(item.file) : undefined;
  };
  const references = name === 'press'
    ? { open: ['held', 'start'], leave: ['leave', 'held'], close: ['outside', 'leave'], rehover: ['end', 'outside'] }
    : { open: ['open', 'start'], close: ['end', proof.snapshots['before-close'] ? 'before-close' : 'open'] };
  for (const [label, [expected, opposite]] of Object.entries(references)) {
    const period = first[label];
    const regions = endpointRegions(name, trace, label);
    let candidate = asset(period.native);
    const prior = asset(period.prior);
    let target = expected;
    if (name === 'modal' && label === 'close' && proof.snapshots['close-underlay'] &&
      closeEnough(trace.frames[period.sample].scroll, proof.closeUnderlay.position)) {
      target = 'close-underlay';
    }
    const wanted = images.get(proof.snapshots[target]);
    const old = images.get(proof.snapshots[opposite]);
    const phase = Object.values(compareRegions(regions, wanted, wanted, old));
    const unchanged = phase.every(region => region.distinctive < 6);
    const causal = period.causal.event;
    const click = period.causal.click;
    if (!causal || causal.ms >= period.until
      || (name === 'drawer' && label === 'open' && (!click || click.detail !== 0 || click.ms > causal.ms))) {
      period.status = 'causal-state-unresolved';
    }
    if (unchanged && name === 'press' && label !== 'open') {
      period.paint = { unchanged: true, references: phase, expected, opposite };
      continue;
    }
    if (name === 'modal' && label === 'close' && proof.preference === 'reduce' &&
      period.status === 'unresolved' && period.presentation?.displayEligible && period.presentation.nativeMatches.length === 2) {
      period.adjacentRasterBinding = bindAdjacentModalRasters(period, trace.filmstrip.frames,
        read(trace.filmstrip.compositor).events, regions, asset);
      const binding = period.adjacentRasterBinding;
      if (binding?.matched) {
        const nextPose = trace.frames.findLast(frame => frame.ms <= binding.next.displayMs);
        const endPose = trace.frames.at(-1);
        // This second presentation is the native focus return to the settled viewport.
        const returned = nextPose && !nextPose.hit && !visible(nextPose) && closeEnough(nextPose.scroll, endPose.scroll);
        const after = asset(binding.pairs[1].native);
        binding.next.endpoint = returned ? compareRegions(regions, after, images.get(proof.snapshots.end), old) : null;
        if (binding.next.endpoint && Object.values(binding.next.endpoint).every(region => region.qualified)) {
          period.native = binding.native;
          candidate = asset(period.native);
          period.status = 'interval-captured';
        }
      }
    }
    const pixels = candidate ? compareRegions(regions, candidate, wanted, old) : {};
    const before = prior ? compareRegions(regions, prior, old, wanted) : {};
    const endpoint = Object.values(pixels).length === Object.keys(regions).length
      && Object.values(pixels).every(region => region.qualified);
    const priorPaint = Object.values(before).length === Object.keys(regions).length
      && Object.values(before).every(region => region.qualified);
    const paired = candidate && period.adjacentRasterBinding?.matched ? period.adjacentRasterBinding.pairs[0].first
      : candidate && period.presentation?.traceJpeg
        ? compareTracePhoto(period.presentation.traceJpeg, candidate, regions, name === 'menu' ? ['low menu panel'] : undefined)
        : null;
    period.paint = { pixels, before, expected: target, opposite, endpoint, priorPaint, paired };
    if (period.status === 'interval-captured') {
      period.status = endpoint && priorPaint && paired?.qualified ? 'observed' : 'wrong-or-unresolved-pixels';
    }
  }
}

function motionPixels(name, trace, proof, images) {
  if (!['menu', 'modal', 'drawer'].includes(name)) return {};
  const openAt = trace.markers.open.ms;
  const closeAt = trace.markers.close.ms;
  const trapAt = trace.markers['trap-back']?.ms ?? closeAt;
  const openReference = trace.frames.findLast(frame => frame.ms < trapAt);
  const closeReference = trace.frames.findLast(frame => frame.ms < closeAt);
  const { events } = read(trace.filmstrip.compositor);
  const clockOrigin = events.find(event => event.name === 'motion-input-open').ts / 1000 - openAt;
  const sourceId = trace.filmstrip.first.open.presentation?.frameId?.source_id ??
    trace.filmstrip.first.close.presentation?.frameId?.source_id;
  const shots = events.filter(event => event.name === 'Screenshot' && event.args.source_id === sourceId);
  const displays = events.filter(event => event.name === 'Display::FrameDisplayed');
  const identified = [];
  for (const native of trace.filmstrip.saved) {
    const candidates = shots.filter(shot => Math.abs(shot.ts / 1000 - clockOrigin - native.ms) < 1.8);
    if (candidates.length !== 1) continue;
    const shot = candidates[0];
    if (trace.filmstrip.frames.filter(frame => Math.abs(shot.ts / 1000 - clockOrigin - frame.ms) < 1.8).length !== 1) continue;
    const display = displays.filter(event => Math.abs(event.ts - shot.args.expected_display_time) < 1800);
    if (display.length !== 1) continue;
    // The screenshot event identifies the captured raster. Its expected display
    // clock locates the compositor's animated pose, before PNG delivery time.
    const anticipated = shot.args.expected_display_time / 1000 - clockOrigin;
    const sample = trace.frames.findLastIndex(frame => frame.ms <= anticipated);
    const frame = trace.frames[sample];
    if (frame) identified.push({ native, shot, displayedAt: display[0].ts, sample, frame });
  }
  const clearAtScroll = new Map();
  if (name === 'modal') {
    for (const { native, frame } of identified) {
      if (frame.ms < closeAt || frame.display !== 'none' || frame.hit) continue;
      const offset = frame.scroll.join(',');
      if (!clearAtScroll.has(offset)) clearAtScroll.set(offset, native);
    }
  }
  const samples = { open: [], close: [] };
  for (const { native, shot, displayedAt, sample, frame } of identified) {
    if (frame.ms < openAt || !visible(frame)) continue;
    if (frame.ms >= trapAt && frame.ms < closeAt) continue;
    const image = images.get(native.file);
    const phase = frame.ms < closeAt ? 'open' : 'close';
    const settled = phase === 'open' ? openReference : closeReference;
    const opened = images.get(proof.snapshots[phase === 'close' && proof.snapshots['before-close'] ? 'before-close' : 'open']);
    const closed = images.get(proof.snapshots.start);
    const glyphIndex = 1;
    let underlayFile;
    if (phase === 'close') {
      underlayFile = clearAtScroll.get(frame.scroll.join(','))?.file;
      if (!underlayFile && proof.closeUnderlay && closeEnough(frame.scroll, proof.closeUnderlay.position)) {
        underlayFile = proof.snapshots['close-underlay'];
      }
    }
    const background = underlayFile ? images.get(underlayFile) : null;
    // This title template predates the deliberate focus-scroll exercise.
    // The pre-close screenshot can carry a viewport raster offset even
    // when the title's reported layout box is identical.
    const glyphReference = name === 'modal' ? images.get(proof.snapshots.open) : opened;
    const glyphReferenceBox = (name === 'modal' ? openReference : settled).witnesses[glyphIndex].rect;
    const glyph = glyphMatch(image, glyphReference, frame.witnesses[glyphIndex].rect, glyphReferenceBox,
      background, frame.opacity);
    const stationaryGlyph = glyphMatch(image, glyphReference, settled.witnesses[glyphIndex].rect, glyphReferenceBox,
      background, frame.opacity);
    const edge = edgeMatch(name, image, opened, closed,
      name === 'modal' ? frame.witnesses[0].rect : frame.rect,
      name === 'modal' ? settled.witnesses[0].rect : settled.rect, phase);
    const scrim = pixel(image, 8, viewport.height - 70);
    samples[phase].push({ ...native, deliveredSample: native.sample, sample, edge, glyph, stationaryGlyph, scrim,
      ...(background ? { underlay: underlayFile } : {}),
      frameId: { sequence: shot.args.frame_sequence, source: shot.args.source_id }, displayedAt,
      witnesses: frame.witnesses.map(item => item.hit) });
  }
  return samples;
}

const closeEnough = (a, b, tolerance = 0.5) => a.every((value, i) => Math.abs(value - b[i]) <= tolerance);
const samePaint = (a, b) => a.every((value, i) => value === b[i]);
const visible = frame => frame.display !== 'none' && frame.visibility === 'visible' && frame.opacity > 0.02;

function sameSubtree(frame, endpoint) {
  return frame.subtree.length === endpoint.subtree.length && frame.subtree.every((node, i) => {
    const other = endpoint.subtree[i];
    return closeEnough(node.rect, other.rect, 1) && node.transform === other.transform
      && node.display === other.display && node.visibility === other.visibility
      && Math.abs(node.opacity - other.opacity) <= 0.015 && samePaint(node.paint, other.paint);
  });
}

function validateTrace(name, trace, ordinary, candidate, proof) {
  const { frames, events, markers, filmstrip } = trace;
  const { ms: open } = markers.open;
  const { ms: close } = markers.close;
  const trapAt = markers['trap-back']?.ms ?? close;
  const failures = [];
  const checks = {};
  const check = (id, condition) => {
    checks[id] = Boolean(condition);
    if (candidate && !checks[id]) failures.push(id);
  };
  assert.ok(Number.isFinite(open) && Number.isFinite(close) && close - open >= 400, name + ' dwell');
  assert.ok(frames.every((frame, i) => i === 0 || frame.ms > frames[i - 1].ms), name + ' timestamps');
  const before = frames.filter(f => f.ms < open);
  const opening = frames.filter(f => f.ms >= open && f.ms < trapAt);
  const closing = frames.filter(f => f.ms >= close);
  assert.ok(before.length >= 3 && opening.length >= 10 && closing.length >= 10, name + ' frame coverage');
  const start = before.at(-1);
  const middle = opening.at(-1);
  const beforeClose = frames.findLast(f => f.ms < close);
  const end = closing.at(-1);
  const phases = [['open', opening, open, trapAt, start, middle], ['close', closing, close, Infinity, beforeClose, end]];
  const endpoints = { start, middle, beforeClose, end };
  const trapEffects = trapAt < close ? { before: middle.scroll, after: beforeClose.scroll,
    focusBefore: middle.focus, focusAfter: beforeClose.focus } : null;
  const presentation = {};
  const result = { endpoints, trapEffects, presentation, checks, failures };
  if (name === 'disclosure') {
    assert.deepEqual([start.expanded, middle.expanded, end.expanded], ['false', 'true', 'false']);
    assert.ok(middle.rect[3] > start.rect[3] + 10 && Math.abs(end.rect[3] - start.rect[3]) < 1);
    assert.notEqual(start.witnesses[1].transform, middle.witnesses[1].transform, 'Log indicator did not turn');
    for (const [action, batch, from, to, previous, settled] of phases) {
      const first = filmstrip.first[action];
      presentation[action] = first;
      check(`disclosure-${action}-presentation`, first.status === 'observed');
      check(`disclosure-${action}-region`, batch.every(f => f.expanded === settled.expanded &&
        Math.abs(f.rect[3] - settled.rect[3]) < 1 && f.witnesses[0].display === settled.witnesses[0].display));
      check(`disclosure-${action}-descendants`, batch.every(f => sameSubtree(f, settled) &&
        !f.motions.some(m => m.state === 'running' && m.timing > 1 && m.surface === 'descendant')));
    }
    assert.ok(middle.focusTrigger && end.focusTrigger, 'Log Details lost focus');
    return Object.assign(result, { closed: start.rect[3], opened: middle.rect[3], final: end.rect[3] });
  }
  if (name === 'press') {
    const exited = markers.leave.ms;
    assert.ok(exited - open >= 400 && close >= exited, name + ' real outside release');
    const held = opening.filter(f => f.active && f.ms < exited);
    const pressed = held.at(-1);
    assert.ok(!start.active && held.length >= 6 && !end.active, name + ' real activation states');
    check('press-stable-bounds', frames.every(f => closeEnough(f.rect, start.rect)));
    check('press-held-ink', !samePaint(start.paint.slice(0, 3), pressed.paint.slice(0, 3)) && proof.pressPaint.changed);
    check('press-restored-ink', samePaint(start.paint.slice(0, 3), end.paint.slice(0, 3)) && proof.pressPaint.restored);
    if (!ordinary) {
      Object.assign(presentation, filmstrip.first);
      check('press-reduced-first-presentation', presentation.open.status === 'observed');
      check('press-reduced-first-endpoint', opening[0].active && held.every(f =>
        samePaint(f.paint.slice(0, 3), pressed.paint.slice(0, 3))));
      for (const action of ['leave', 'close', 'rehover']) {
        check(`press-reduced-${action}-pixels`, presentation[action].status === 'observed' ||
          presentation[action].paint.unchanged);
      }
      check('press-reduced-changed-outside-pixels', ['leave', 'close'].some(action =>
        presentation[action].status === 'observed' && !presentation[action].paint.unchanged));
      const released = closing[0];
      const resting = closing.findLast(f => f.ms < markers.rehover.ms && !f.active);
      check('press-reduced-release', Boolean(released && resting)
        && !released.active && closeEnough(released.rect, resting.rect)
        && samePaint(released.paint.slice(0, 3), resting.paint.slice(0, 3)));
    }
    return Object.assign(result, { start: start.rect, end: end.rect, activePaint: pressed.paint.slice(0, 3),
      startPaint: start.paint.slice(0, 3) });
  }
  assert.ok(!start.hit && middle.hit && !end.hit, name + ' effective hit targets');
  const range = name === 'menu' ? f => f.rect[3]
    : name === 'drawer' ? f => f.rect[0] : f => f.translationY;
  const [closed, opened, final] = name === 'modal' ? [start, middle, end].map(f => f.rect[3])
    : [start, middle, end].map(range);
  assert.ok(Math.abs(opened - closed) > 8 && Math.abs(final - closed) < 2, name + ' distinct stable bounds');
  const [motionClosed, motionOpened] = name === 'modal' ? [modalStagingY, middle.translationY] : [closed, opened];
  const bottom = Math.min(motionClosed, motionOpened);
  const top = Math.max(motionClosed, motionOpened);
  check('overlay-no-overshoot', frames.every(f => !visible(f) || (range(f) >= bottom - 3 && range(f) <= top + 3)));
  for (const [label, batch, from, to, previous, settled] of phases) {
    const interior = batch.filter(f => range(f) > bottom + 1 && range(f) < top - 1 && visible(f) && f.hit);
    const first = filmstrip.first[label];
    presentation[label] = { ...first, interiorCount: interior.length };
    if (ordinary) {
      const property = cases[name].property;
      const active = interior.filter(f => f.motions.some(m => m.surface === 'target' && m.property === property &&
        m.timing === 240 && m.state === 'running'));
      const painted = proof.motionPixels[label];
      const hasPaint = sample => name === 'modal' ? sample.glyph.qualified : sample.edge.qualified;
      const visibleGlyph = painted.find(f => {
        if (!interior.includes(frames[f.sample]) || !f.witnesses[1] || !f.glyph.qualified) return false;
        if (name === 'menu') return true;
        const pose = frames[f.sample].witnesses[1].rect;
        const reference = (label === 'open' ? settled : previous).witnesses[1].rect;
        return Math.abs(pose[name === 'drawer' ? 0 : 1] - reference[name === 'drawer' ? 0 : 1]) >= 3 &&
          f.glyph.matches > f.stationaryGlyph.matches * 1.12;
      });
      const nativeInterior = painted.filter(f => hasPaint(f) && interior.includes(frames[f.sample]) &&
        (name === 'modal' || (name === 'drawer' && label === 'open' ? Boolean(visibleGlyph) : f.edge.boundary)));
      presentation[label].interiorFrame = nativeInterior[0]?.file;
      presentation[label].interiorGlyph = visibleGlyph?.file;
      check(`ordinary-${label}-travel`, interior.length >= 2 && nativeInterior.length > 0 &&
        Math.abs(range(interior[0]) - range(interior.at(-1))) > 2);
      check(`ordinary-${label}-content-ink`, Boolean(visibleGlyph));
      check(`ordinary-${label}-240ms`, active.length >= 2 && active.some(f =>
        f.transition.replace(/\s/g, '').includes('cubic-bezier(0.22,1,0.36,1)')));
      const ended = events.find(e => e.ms >= from && e.ms < to && e.event === 'transitionend' &&
        e.surface === 'target' && e.property === property && Math.abs(e.elapsed - 0.24) < 0.025);
      check(`ordinary-${label}-completion`, ended && ended.ms - from >= 160 && ended.ms - from < 500);
      const rasterFloor = name === 'modal' ? { opacity: 0.05 } : { edgePixels: 4 };
      const physicallyResolvable = f => {
        if (name === 'modal') return f.opacity >= rasterFloor.opacity;
        if (name === 'drawer') return viewport.width - f.rect[0] >= rasterFloor.edgePixels;
        return f.rect[3] >= rasterFloor.edgePixels;
      };
      const lastResolvable = label === 'close' && ended
        ? batch.findLast(f => f.ms <= ended.ms && physicallyResolvable(f))
        : null;
      const deadline = ended ? (lastResolvable?.ms ?? ended.ms) - first.cadence * 4 : Infinity;
      const destination = label === 'open' ? motionOpened : motionClosed;
      const targetDistance = Math.max(4, Math.abs(motionClosed - motionOpened) * 0.12);
      const nearEnd = painted.findLast(f => hasPaint(f) && (name === 'modal' || label === 'open' || f.edge.boundary) &&
        f.ms >= deadline && f.ms < ended.ms + first.cadence &&
        Math.abs(range(frames[f.sample]) - destination) <= targetDistance);
      const hiddenEarly = label === 'close' && ended && batch.some(f =>
        f.ms < ended.ms - first.cadence * 2 && (f.visibility !== 'visible' || f.display === 'none'));
      presentation[label].nearEndPaint = nearEnd?.file;
      presentation[label].visibleUntil = nearEnd?.ms;
      presentation[label].nativeCompletion = ended?.ms;
      presentation[label].rasterFloor = rasterFloor;
      presentation[label].lastResolvable = lastResolvable?.ms;
      if (lastResolvable && lastResolvable.ms + first.cadence < ended.ms) {
        presentation[label].unresolvedRasterTail = { after: nearEnd?.ms, resolvableThrough: lastResolvable.ms,
          through: ended.ms };
      }
      check(`ordinary-${label}-visible-end`, nearEnd && !hiddenEarly);
      if (name === 'menu' && label === 'open') {
        const settledStart = batch.findIndex(f => Math.abs(range(f) - range(settled)) <= 2);
        const penultimate = batch[settledStart - 1];
        check('menu-height-handoff', Boolean(penultimate)
          && Math.abs(range(penultimate) - range(settled)) <= Math.max(6, Math.abs(opened - closed) * 0.12));
      }
    } else {
      const atEndpoint = frame => {
        if (name === 'modal' && label === 'close') {
          // Bootstrap can remove a fully transparent root at native completion.
          return !visible(frame) && (!frame.backdrop || !visible(frame.backdrop));
        }
        return frame.hit === (label === 'open') && Math.abs(range(frame) - range(settled)) <= 2
          && Math.abs(frame.opacity - settled.opacity) <= 0.02
          && Math.abs((frame.backdrop?.opacity ?? 0) - (settled.backdrop?.opacity ?? 0)) <= 0.02;
      };
      check(`reduced-${label}-presentation`, first.status === 'observed');
      check(`reduced-${label}-first-endpoint`, atEndpoint(batch[0]));
      check(`reduced-${label}-stationary`, batch.every(atEndpoint));
      const scroll = [previous, ...batch].map(f => f.scroll);
      const steps = scroll.filter((position, index) => index > 0 && !closeEnough(position, scroll[index - 1]));
      presentation[label].scroll = { from: previous.scroll, to: settled.scroll, steps };
      check(`reduced-${label}-scroll`, steps.length <= 1);
    }
  }
  const lifecycle = name === 'menu' ? 'collapse' : name === 'modal' ? 'modal' : null;
  if (lifecycle) {
    const phase = event => events.filter(e => e.event === event + '.bs.' + lifecycle).map(e => e.ms);
    for (const [action, startAt, finishAt] of [['show', open, close], ['hide', close, Infinity]]) {
      const [begin] = phase(action);
      const [done] = phase(action === 'show' ? 'shown' : 'hidden');
      assert.ok(begin >= startAt && done >= begin && done < finishAt, name + ' ordered ' + action + ' lifecycle');
    }
    assert.ok(middle.focusInside && end.focusTrigger, name + ' focus continuity');
  }
  if (name === 'menu') {
    assert.ok(middle.mainInert && middle.bodyOverflow === 'hidden' && !end.mainInert &&
      end.bodyOverflow === start.bodyOverflow, 'Menu scroll lock/inert continuity');
    check('menu-lock-through-travel', [...opening, ...closing].every(f => !f.hit ||
      (f.mainInert && f.bodyOverflow === 'hidden')));
  }
  return Object.assign(result, { closed, opened, final, motionClosed, motionOpened, closedHit: end.hit, openHit: middle.hit });
}

const mutationCSS = {
  'menu-endpoint-jump': '#navbar #navbarNav.collapsing { transition-duration: 0s !important; }',
  'slow-disclosure-descendant': logCard + ' .log-details i { transition: transform 300ms linear !important; }',
  'reduced-motion-css': '#vpDrawer.vp-drawer.ui-drawer { transition: transform 240ms cubic-bezier(.22,1,.36,1) !important; }',
};

async function logReadiness(page, expected) {
  const rows = await page.locator('#workout-log-table tbody tr[data-log-id]').evaluateAll(cards => cards.map(card => {
    const badge = card.querySelector('[data-key="status"] .ui-badge');
    const ink = getComputedStyle(badge);
    const rect = badge.getBoundingClientRect();
    const image = card.querySelector('img.exercise-thumbnail[loading="lazy"]');
    return { id: card.dataset.logId, exercise: card.querySelector('.exercise-name').textContent.trim(),
      badge: badge.textContent.trim(), variant: badge.classList.contains('ui-badge--achieved') ? 'Achieved'
        : badge.classList.contains('ui-badge--pending') ? 'Pending' : null,
      rendered: ink.visibility === 'visible' && Number(ink.opacity) > 0 && rect.width > 0 && rect.height > 0,
      ...(image ? { thumbnail: image.src } : {}) };
  }));
  assert.deepEqual(rows.map(({ id, exercise, badge }) => ({ id, exercise, badge })), expected);
  assert.ok(rows.every(row => row.rendered && row.variant === row.badge), 'Seeded progression badges have visible matching paint');
  return rows;
}

async function execute(page, name, key, proof, planId, mutation, reference) {
  const config = cases[name];
  const trigger = page.locator(config.trigger);
  const mark = (label, type, selector, key) => page.evaluate(action => window.step5Trace.arm(action),
    { label, type, selector, key });
  const screenshot = async label => {
    const file = key + '-' + label + '.png';
    await page.screenshot({ path: path.join(output, file) });
    proof.snapshots[label] = file;
  };
  await expect(trigger).toBeVisible();
  await expect(trigger).toBeEnabled();
  await trigger.scrollIntoViewIfNeeded();
  if (name === 'drawer') {
    await expect(page.locator('#vpActiveSummary')).toContainText('Active plan: #' + planId + ',');
    await expect(trigger).toHaveAttribute('aria-expanded', 'false');
  }
  if (name === 'press') await trigger.hover();
  if (name === 'disclosure') await trigger.hover();
  if (name === 'drawer') await trigger.focus();
  if (mutationCSS[mutation]) await page.addStyleTag({ content: mutationCSS[mutation] });
  await settleOrdinary(page);
  const stopFilmstrip = await openFilmstrip(page);
  await page.evaluate(armTrace, { name, ...config, mutation });
  await screenshot('start');
  await pause(200);
  if (name === 'press') {
    await mark('open', 'pointerdown', logTrigger);
    await page.mouse.down();
    await expect.poll(() => trigger.evaluate(el => el.matches(':active'))).toBe(true);
    await pause(400);
    await screenshot('held');
    await pause(350);
    const outside = await trigger.evaluate(el => {
      const r = el.getBoundingClientRect();
      return [{ x: 2, y: 2 }, { x: innerWidth - 2, y: innerHeight - 2 }]
        .find(p => p.x < r.left || p.x > r.right || p.y < r.top || p.y > r.bottom);
    });
    assert.ok(outside, 'Missing outside release point');
    await mark('leave', 'pointermove');
    await page.mouse.move(outside.x, outside.y);
    assert.ok(await trigger.evaluate((el, p) => !el.contains(document.elementFromPoint(p.x, p.y)), outside));
    await pause(220);
    await screenshot('leave');
    await mark('close', 'pointerup');
    await page.mouse.up();
    await pause(275);
    await screenshot('outside');
    await mark('rehover', 'pointermove', logTrigger);
    await trigger.hover();
    await expect(page.locator('#clearLogModal')).toBeHidden();
  } else if (name === 'menu') {
    await mark('open', 'click', menuTrigger);
    await trigger.click();
    await expect(trigger).toHaveAttribute('aria-expanded', 'true');
    await expect(page.locator('#navbarNav #nav-workout-log')).toBeVisible();
    const insideMenu = () => page.locator('#navbarNav').evaluate(el => el.contains(document.activeElement));
    await expect.poll(insideMenu).toBe(true);
    await pause(340);
    await screenshot('open');
    await mark('trap-back', 'keydown', null, 'Tab');
    await page.keyboard.press('Shift+Tab');
    assert.ok(await insideMenu(), 'Menu lost focus with Shift+Tab');
    await mark('trap-forward', 'keydown', null, 'Tab');
    await page.keyboard.press('Tab');
    assert.ok(await insideMenu(), 'Menu lost focus with Tab');
    await pause(310);
    await screenshot('before-close');
    await mark('close', 'keydown', null, 'Escape');
    await page.keyboard.press('Escape');
    await expect(page.locator('#navbarNav')).toBeHidden();
    await expect(trigger).toBeFocused();
    await expect(trigger).toHaveAttribute('aria-expanded', 'false');
  } else if (name === 'modal') {
    const modal = page.locator('#clearLogModal');
    const cancel = modal.getByRole('button', { name: 'Cancel' });
    await expect(modal).toBeHidden();
    await mark('open', 'click', logTrigger);
    await trigger.click();
    await expect(cancel).toBeVisible();
    const insideModal = () => modal.evaluate(el => el.contains(document.activeElement));
    await expect.poll(insideModal).toBe(true);
    await pause(340);
    await screenshot('open');
    await mark('trap-back', 'keydown', null, 'Tab');
    await page.keyboard.press('Shift+Tab');
    assert.ok(await insideModal(), 'Modal lost focus with Shift+Tab');
    await mark('trap-forward', 'keydown', null, 'Tab');
    await page.keyboard.press('Tab');
    assert.ok(await insideModal(), 'Modal lost focus with Tab');
    await pause(310);
    await screenshot('before-close');
    await mark('close', 'click', '#clearLogModal .modal-footer [data-bs-dismiss="modal"]');
    await cancel.click();
    await expect(modal).toBeHidden();
    await expect(trigger).toBeFocused();
  } else if (name === 'drawer') {
    const drawer = page.locator('#vpDrawer');
    const backdrop = page.locator('#vpBackdrop');
    const chest = drawer.locator('.vp-row').filter({ has: page.getByText('Chest', { exact: true }) });
    const close = drawer.getByRole('button', { name: 'Close' });
    await mark('open', 'keydown', config.trigger, 'Enter');
    await page.keyboard.press('Enter');
    await expect(drawer).toHaveAttribute('aria-hidden', 'false');
    await expect(trigger).toBeFocused();
    await expect(backdrop).toBeVisible();
    await expect(chest).toBeInViewport();
    await expect(chest.locator('.vp-row__sets')).toHaveText(/\/ 18$/);
    assert.equal(await page.evaluate(() => localStorage.getItem('vpDrawer.open')), 'true');
    await pause(340);
    await screenshot('open');
    await pause(310);
    await mark('close', 'click', '#vpDrawer .vp-close');
    await close.click();
    await expect(drawer).toHaveAttribute('aria-hidden', 'true');
    await expect(trigger).toHaveAttribute('aria-expanded', 'false');
    await expect(backdrop).toBeHidden();
    await expect(chest).not.toBeInViewport();
    assert.equal(await page.evaluate(() => localStorage.getItem('vpDrawer.open')), 'false');
  } else {
    const details = page.locator(logCard + ' [data-key="actions"]');
    await expect(details).toBeHidden();
    await mark('open', 'click', config.trigger);
    await trigger.click();
    await expect(details).toBeVisible();
    await pause(340);
    await screenshot('open');
    await pause(310);
    await mark('close', 'click', config.trigger);
    await trigger.click();
    await expect(details).toBeHidden();
  }
  await pause(500);
  await screenshot('end');
  const trace = await page.evaluate(() => window.step5Trace.stop());
  trace.filmstrip = saveFilmstrip(name, key, trace, await stopFilmstrip());
  if (reference && proof.preference === 'reduce') {
    const first = trace.frames[trace.filmstrip.first.close.sample];
    const end = trace.frames.at(-1);
    if (!closeEnough(first.scroll, end.scroll)) await reference(first.scroll);
  }
  const files = [...Object.values(proof.snapshots), ...trace.filmstrip.saved.map(frame => frame.file)];
  const images = new Map(files.map(file => [file, readPng(file)]));
  proof.motionPixels = motionPixels(name, trace, proof, images);
  if (reference && proof.preference === 'no-preference') {
    const late = proof.motionPixels.close.findLast(item => {
      const pose = trace.frames[item.sample];
      return pose.opacity >= 0.05 && Math.abs(pose.translationY - modalStagingY) <= 6;
    });
    if (late && !late.underlay && !late.glyph.qualified) {
      await reference(trace.frames[late.sample].scroll);
      const file = proof.snapshots['close-underlay'];
      images.set(file, readPng(file));
      proof.motionPixels = motionPixels(name, trace, proof, images);
    }
  }
  presentEndpoints(name, trace, proof, images);
  if (name === 'press') {
    const before = trace.frames.findLast(f => f.ms < trace.markers.open.ms);
    const rest = images.get(proof.snapshots.start);
    const held = images.get(proof.snapshots.held);
    const returned = images.get(proof.snapshots.end);
    const change = pixelMatch(held, held, rest, before.rect);
    const restore = pixelMatch(returned, rest, held, before.rect);
    proof.pressPaint = { change, restore, changed: change.qualified, restored: restore.qualified };
    if (mutation === 'one-frame-button-lift') {
      const first = trace.filmstrip.first.open;
      const frame = trace.frames[first.sample];
      const image = trace.filmstrip.saved.find(item => item.index === first.native);
      if (frame && image) {
        const moved = glyphMatch(images.get(image.file), held, frame.rect, before.rect);
        const old = glyphMatch(images.get(image.file), held, before.rect, before.rect);
        proof.pressPaint.lift = { file: image.file, moved, old, rect: frame.rect, start: before.rect,
          qualified: moved.qualified && !old.qualified &&
            Math.abs(frame.rect[1] - before.rect[1]) >= 3 &&
            closeEnough(trace.frames[first.sample + 1].rect, before.rect) };
      }
    }
    const modal = page.locator('#clearLogModal');
    await trigger.focus();
    await page.keyboard.press('Tab');
    await page.keyboard.press('Shift+Tab');
    await expect(trigger).toBeFocused();
    proof.keyboardFocus = await trigger.evaluate(node => {
      const style = getComputedStyle(node);
      return { visible: node.matches(':focus-visible'), outline: style.outline, shadow: style.boxShadow };
    });
    assert.ok(proof.keyboardFocus.visible, 'Trusted Tab navigation did not give keyboard-visible focus');
    await page.keyboard.press('Enter');
    const cancel = modal.getByRole('button', { name: 'Cancel' });
    await expect(cancel).toBeVisible();
    await cancel.click();
    await expect(modal).toBeHidden();
    await expect(trigger).toBeFocused();
    proof.separateActivationCancelled = true;
  }
  return trace;
}


function browserInputs(lock) {
  const dependencies = ['@playwright/test', 'playwright', 'playwright-core', '@axe-core/playwright'];
  const dependenciesInstalled = Object.fromEntries(dependencies.map(name => {
    const entry = lock.packages['node_modules/' + name];
    const moduleFile = fs.realpathSync(require.resolve(name));
    assert.ok(moduleFile.startsWith(path.join(root, 'node_modules', name) + path.sep), name + ' resolved outside the checkout');
    const installed = JSON.parse(fs.readFileSync(path.join(root, 'node_modules', name, 'package.json')));
    assert.equal(installed.version, entry.version, name + ' differs from the lockfile');
    return [name, { version: installed.version, integrity: entry.integrity, entrySha256: sha(fs.readFileSync(moduleFile)) }];
  }));
  const metadata = fs.readFileSync(path.join(root, 'node_modules', 'playwright-core', 'browsers.json'));
  const pngBundle = fs.realpathSync(require.resolve('playwright-core/lib/utilsBundle'));
  assert.ok(pngBundle.startsWith(path.join(root, 'node_modules', 'playwright-core') + path.sep),
    'Playwright PNG decoder resolved outside the pinned checkout dependency');
  const descriptors = JSON.parse(metadata).browsers;
  const chromiumPin = descriptors.find(entry => entry.name === 'chromium');
  const ffmpegPin = descriptors.find(entry => entry.name === 'ffmpeg');
  const executablePath = fs.realpathSync(chromium.executablePath());
  let browserFolder = path.dirname(executablePath);
  while (path.basename(browserFolder) !== 'chromium-' + chromiumPin.revision) {
    assert.notEqual(browserFolder, path.dirname(browserFolder), 'Chromium executable is outside the pinned revision');
    browserFolder = path.dirname(browserFolder);
  }
  const ffmpegName = { win32: 'ffmpeg-win64.exe', darwin: 'ffmpeg-mac', linux: 'ffmpeg-linux' }[process.platform];
  assert.ok(ffmpegName, 'Unknown FFmpeg distribution for ' + process.platform);
  const ffmpegPath = fs.realpathSync(path.join(path.dirname(browserFolder), 'ffmpeg-' + ffmpegPin.revision, ffmpegName));
  return {
    pinned: {
      dependencies: dependenciesInstalled, metadataSha256: sha(metadata), pngBundleSha256: sha(fs.readFileSync(pngBundle)),
      chromium: { ...chromiumPin, executableSha256: sha(fs.readFileSync(executablePath)) },
      ffmpeg: { ...ffmpegPin, executableSha256: sha(fs.readFileSync(ffmpegPath)) },
      node: process.version, platform: process.platform, arch: process.arch,
    },
    executablePath, ffmpegPath,
  };
}

function watchRequests(context, proof, route) {
  let phase = 'readiness';
  let lazyImages = new Set();
  const readiness = route === '/workout_plan'
    ? new Set(['/get_all_exercises', '/get_workout_plan', '/api/volume_progress', '/api/execution_style_options'])
    : new Set();
  const classify = request => {
    const url = new URL(request.url());
    const sameOriginGet = url.origin === base && request.method() === 'GET';
    if (sameOriginGet && url.pathname.startsWith('/static/') && phase === 'readiness') return 'static';
    if (sameOriginGet && request.resourceType() === 'image' && lazyImages.has(request.url())) return 'seeded-lazy-image';
    if (sameOriginGet && url.pathname === '/__ordinary_fixture') return 'identity';
    if (phase === 'readiness' && sameOriginGet) {
      if (url.pathname === route && !url.search && request.isNavigationRequest()) return 'document';
      if (!url.search && readiness.has(url.pathname)) return 'readiness';
    }
    return 'unplanned';
  };
  context.on('request', request => proof.requests.push({ phase, kind: classify(request),
    method: request.method(), url: request.url() }));
  context.on('requestfailed', request => {
    proof.errors.push(['requestfailed', request.url(), request.failure()?.errorText]);
  });
  context.on('response', response => {
    proof.responses.push({ method: response.request().method(), status: response.status(), url: response.url() });
    if (!response.ok() && response.status() !== 304) proof.errors.push(['http', response.status(), response.url()]);
  });
  return async () => {
    await context.route('**/*', network => classify(network.request()) === 'unplanned'
      ? network.abort('blockedbyclient') : network.continue());
    return { action(images) { lazyImages = new Set(images); phase = 'action'; } };
  };
}

async function pageIdentity(page, identity) {
  const receipt = await page.evaluate(async () => {
    const response = await fetch('/__ordinary_fixture', { redirect: 'error', cache: 'no-store' });
    return { status: response.status, nonce: response.headers.get('X-Motion-Run'), value: await response.json() };
  });
  assert.equal(receipt.status, 200);
  assert.equal(receipt.nonce, identity.nonce);
  assert.deepEqual(receipt.value, identity);
  return receipt;
}

async function contextState(context, theme, scale) {
  await context.addCookies([{ name: 'ui-scale-level', value: String(scale), url: base }]);
  await context.addInitScript(({ theme, scale }) => {
    localStorage.setItem('darkMode', String(theme === 'dark'));
    localStorage.setItem('ui-scale-level', String(scale));
  }, { theme, scale });
}

function recordPageErrors(page, errors) {
  page.on('pageerror', error => errors.push(['page', error.message]));
  page.on('console', message => { if (message.type() === 'error') errors.push(['console', message.text()]); });
  page.on('crash', () => errors.push(['crash']));
}

async function recordClosedLogReference(browser, options, theme, scale, identity, proof, position) {
  const context = await browser.newContext(options);
  const book = { position, errors: [], requests: [], responses: [] };
  proof.closeUnderlay = book;
  try {
    const network = await watchRequests(context, book, '/workout_log')();
    await contextState(context, theme, scale);
    const page = await context.newPage();
    recordPageErrors(page, book.errors);
    const loaded = await page.goto(base + '/workout_log', { waitUntil: 'networkidle' });
    assert.equal(loaded.status(), 200);
    assert.equal(loaded.headers()['x-motion-run'], identity.nonce);
    assert.equal(page.url(), base + '/workout_log');
    book.identity = await pageIdentity(page, identity);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
    await expect(page.locator('html')).toHaveAttribute('data-scale', String(scale));
    const rows = await logReadiness(page, identity.log_rows);
    network.action(rows.map(row => row.thumbnail).filter(Boolean));
    await page.evaluate(([left, top]) => window.scrollTo({ left, top, behavior: 'instant' }), position);
    await page.waitForFunction(([left, top]) => scrollX === left && scrollY === top, position);
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].filter(image => {
        const bounds = image.getBoundingClientRect();
        return bounds.top < innerHeight && bounds.bottom > 0;
      }).map(image => image.decode()));
    });
    await settleOrdinary(page);
    await expect(page.locator('#clearLogModal')).toBeHidden();
    book.rendered = await page.evaluate(() => ({
      scroll: [scrollX, scrollY], zoom: getComputedStyle(document.documentElement).zoom, dpr: devicePixelRatio,
      reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
    }));
    assert.deepEqual(book.rendered.scroll, position);
    assert.equal(book.rendered.zoom, proof.rendered.zoom);
    assert.equal(book.rendered.dpr, proof.rendered.dpr);
    assert.equal(book.rendered.reduced, proof.rendered.reduced);
    assert.deepEqual(await logReadiness(page, identity.log_rows), rows);
    const file = proof.key + '-close-underlay.png';
    await page.screenshot({ path: path.join(output, file) });
    proof.snapshots['close-underlay'] = file;
  } finally {
    await context.close();
  }
  assert.deepEqual(book.errors, [], 'Reference page browser or request errors');
  assert.deepEqual(book.requests.filter(request => request.kind === 'unplanned'), [], 'Reference page unexpected request');
}

async function captureAction(browser, source, identity, settings, receipt, { name, preference, arm, mutation, record }) {
  const { theme, scale, locale, timezoneId, deviceScaleFactor, colorScheme, serviceWorkers } = settings.context;
  const ordinary = preference === 'no-preference';
  const key = [preference, name, arm].filter(Boolean).join('-');
  const route = name === 'drawer' ? '/workout_plan' : '/workout_log';
  const proof = { key, name, preference, route, arm, mutation, mode: source.mode, method: source.method,
    mutationCSS: mutationCSS[mutation], head: source.head, tree: source.tree,
    errors: [], requests: [], responses: [], snapshots: {}, trace: null };
  const videoLoad = ordinary && settings.video.ordinary.includes(name);
  proof.videoLoad = videoLoad;
  const contextOptions = { viewport, deviceScaleFactor, reducedMotion: preference, colorScheme, locale, timezoneId, serviceWorkers,
    extraHTTPHeaders: runHeaders };
  const context = await browser.newContext({ ...contextOptions,
    ...(videoLoad ? { recordVideo: { dir: path.join(output, record ? 'originals' : 'diagnostic-originals'),
      size: viewport } } : {}) });
  let video;
  try {
    const network = await watchRequests(context, proof, route)();
    await contextState(context, theme, scale);
    const page = await context.newPage();
    video = page.video();
    recordPageErrors(page, proof.errors);
    const loaded = await page.goto(base + route, { waitUntil: 'networkidle' });
    assert.equal(loaded.status(), 200);
    assert.equal(loaded.headers()['x-motion-run'], identity.nonce);
    assert.equal(page.url(), base + route);
    proof.identityBefore = await pageIdentity(page, identity);
    await settleOrdinary(page);
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
    await expect(page.locator('html')).toHaveAttribute('data-scale', String(scale));
    proof.rendered = await page.evaluate(async () => {
      const faces = await document.fonts.load('400 16px Inter');
      await document.fonts.ready;
      return {
        size: [innerWidth, innerHeight], dpr: devicePixelRatio, zoom: getComputedStyle(document.documentElement).zoom,
        inter: faces.length > 0 && faces.every(face => face.status === 'loaded'),
        reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
        hover: matchMedia('(hover: hover)').matches, light: matchMedia('(prefers-color-scheme: light)').matches,
        storedScale: localStorage.getItem('ui-scale-level'), cookie: document.cookie,
        fast: getComputedStyle(document.documentElement).getPropertyValue('--dur-fast').trim(),
        base: getComputedStyle(document.documentElement).getPropertyValue('--dur-base').trim(),
      };
    });
    assert.deepEqual(proof.rendered.size, [viewport.width, viewport.height]);
    assert.equal(proof.rendered.dpr, deviceScaleFactor);
    assert.equal(proof.rendered.reduced, !ordinary);
    assert.equal(proof.rendered.inter && proof.rendered.hover && proof.rendered.light, true);
    assert.equal(proof.rendered.storedScale, String(scale));
    assert.match(proof.rendered.cookie, /(?:^|; )ui-scale-level=6(?:;|$)/);

    if (name === 'menu') {
      // The hidden signature's Font Awesome brand face otherwise starts loading
      // during natural reveal. Resolve that same bundled face before arming.
      proof.menuBrand = await page.locator('#navbarNav .fab.fa-linkedin').evaluate(async icon => {
        const style = getComputedStyle(icon, '::before');
        const glyph = style.content.slice(1, -1);
        const faces = await document.fonts.load(`${style.fontWeight} 16px ${style.fontFamily}`, glyph);
        return { family: style.fontFamily, glyph, loaded: faces.length === 1 && faces[0].status === 'loaded' };
      });
      assert.match(proof.menuBrand.family, /Font Awesome 5 Brands/);
      assert.equal(proof.menuBrand.glyph, '\uf08c');
      assert.ok(proof.menuBrand.loaded, 'The actual menu LinkedIn glyph font must be present before input');
      const font = proof.responses.filter(response => response.url === base + brandFontPath);
      assert.deepEqual(font.map(response => [response.method, response.status]), [['GET', 200]],
        'Expected the bundled Chromium WOFF2 font response during readiness');
    }
    if (route === '/workout_log') proof.logRows = await logReadiness(page, identity.log_rows);
    network.action((proof.logRows ?? []).map(row => row.thumbnail).filter(Boolean));
    const reference = name === 'modal'
      ? position => recordClosedLogReference(browser, contextOptions, theme, scale, identity, proof, position)
      : null;
    proof.trace = await execute(page, name, key, proof, receipt.planId, mutation, reference);
    proof.identityAfter = await pageIdentity(page, identity);
    if (route === '/workout_log') {
      assert.deepEqual(await logReadiness(page, identity.log_rows), proof.logRows, 'Workout Log changed');
    } else {
      assert.equal(proof.requests.filter(request => request.kind === 'readiness'
        && new URL(request.url).pathname === '/api/volume_progress').length, 1, 'Plan Volume target readiness request');
    }
    proof.result = validateTrace(name, proof.trace, ordinary, source.mode !== 'before', proof);
  } catch (error) {
    proof.failure = error.stack;
  } finally {
    try { await context.close(); }
    finally { write('motions-' + key + '.json', proof); }
  }
  assert.ok(!proof.failure, key + '\n' + proof.failure);
  assert.deepEqual(proof.errors, [], key + ' browser/network errors');
  assert.deepEqual(proof.requests.filter(request => request.kind === 'unplanned'), [], key + ' unplanned requests');
  if (record) {
    assert.ok(video);
    const file = name + '.webm';
    const dest = path.join(output, file);
    await video.saveAs(dest);
    const data = fs.readFileSync(dest);
    assert.equal(data.subarray(0, 4).toString('hex'), '1a45dfa3', file + ' has no WebM/EBML header');
    assert.ok(data.length > 4096, file + ' too small for a recording');
    receipt.clips.push({ name, file, bytes: data.length, sha256: sha(data) });
  }
  const ready = proof.requests.filter(request => request.kind === 'readiness')
    .map(request => [request.method, new URL(request.url).pathname]).sort();
  const logRows = proof.logRows?.map(({ thumbnail, ...row }) => row);
  return { key, logRows, rendered: proof.rendered, ready, pressLift: proof.pressPaint?.lift, result: proof.result };
}

function compareObservations(receipt, previous, identity, reference) {
  assert.equal(previous.mode, 'before');
  assert.equal(previous.method, receipt.method);
  assert.equal(previous.head, receipt.head);
  assert.equal(previous.tree, receipt.tree);
  assert.deepEqual(previous.clips.map(clip => clip.file), receipt.clips.map(clip => clip.file));
  assert.deepEqual(Object.keys(previous.actions), Object.keys(receipt.actions));
  const differences = {};
  const results = {};
  for (const [key, second] of Object.entries(receipt.actions)) {
    const first = previous.actions[key];
    assert.deepEqual(first.logRows, second.logRows, key + ' repeated seed rows');
    assert.deepEqual(first.rendered, second.rendered, key + ' repeated readiness and settings');
    assert.deepEqual(first.ready, second.ready, key + ' repeated readiness requests');
    const a = first.result;
    const b = second.result;
    const press = key.endsWith('-press');
    const endpoints = press ? [closeEnough(a.start, b.start, 2), closeEnough(a.end, b.end, 2),
      samePaint(a.startPaint, b.startPaint), samePaint(a.activePaint, b.activePaint)]
      : ['closed', 'opened', 'final'].map(endpoint => Math.abs(a[endpoint] - b[endpoint]) <= 2);
    const phaseDifferences = Object.keys(a.checks).filter(id => a.checks[id] !== b.checks[id]);
    results[key] = { first: a.presentation, second: b.presentation, equivalentEndpoints: endpoints.every(Boolean),
      phaseDifferences };
    if (!results[key].equivalentEndpoints || phaseDifferences.length) differences[key] = results[key];
  }
  assert.notEqual(reference.nonce, identity.nonce);
  assert.notEqual(reference.run, identity.run);
  const equivalentEndpoints = Object.values(results).every(result => result.equivalentEndpoints);
  write('before-comparison.json', { method: receipt.method, head: receipt.head, tree: receipt.tree,
    firstNonce: reference.nonce, secondNonce: identity.nonce, firstRun: reference.run, secondRun: identity.run,
    equivalentEndpoints, results, differences });
  assert.ok(equivalentEndpoints, 'The two exact #764 controls did not produce equivalent endpoints');
}

async function finishCapture(browser, measure, publish) {
  let verdict;
  try {
    verdict = await measure();
  } finally {
    await browser.close();
  }
  publish(verdict);
}

async function main() {
  ({ chromium } = require('@playwright/test'));
  ({ expect, settleOrdinary } = require('../integrated_review/ordinary-browser.cjs'));
  ({ PNG, jpegjs } = require('playwright-core/lib/utilsBundle'));
  const source = read('source.json');
  const identity = read('identity.json');
  const url = new URL(base);
  assert.equal(url.protocol, 'http:');
  assert.equal(url.hostname, '127.0.0.1');
  assert.equal(url.origin, base);
  assert.ok(url.port && !['5000', '5060', '5061'].includes(url.port));
  assert.equal(identity.baseURL, base);
  assert.equal(identity.group, 'step5-motion');
  assert.equal(source.head, expectedHead);
  assert.equal(source.tree, expectedTree);
  for (const key of ['head', 'tree', 'root', 'app_source', 'seed_sha256', 'method', 'qa', 'mode', 'mutation']) {
    assert.equal(identity[key], source[key], key + ' source identity');
  }
  assert.equal(source.root, root);
  assert.equal(source.app_source, root);
  assert.equal(identity.run, output);
  assert.equal(identity.runtime, path.join(output, 'private', 'runtime'));
  assert.equal(identity.database, path.join(output, 'private', 'data', 'database.db'));
  assert.equal(identity.backup, path.join(output, 'private', 'data', 'auto_backup'));
  assert.match(identity.nonce, /^[a-f0-9]{32}$/);
  assert.match(identity.seed_sha256, /^[a-f0-9]{64}$/);
  const setup = [];
  assert.deepEqual(await localJson(setup, '/__ordinary_fixture'), identity);
  if (fs.existsSync(path.join(root, 'utils', 'reset_generation.py'))) {
    const home = await fetch(base + '/', { redirect: 'error', cache: 'no-store' });
    assert.equal(home.status, 200);
    const generation = home.headers.get('X-HT-Generation');
    assert.match(generation, /^[a-f0-9]{32}$/);
    generationHeaders = { 'X-HT-Generation': generation };
  }

  const seedBody ={ training_days: 3, mode: 'basic', volumes: { Chest: 18 }, activate: true };
  const { data: saved } = await localJson(setup, '/api/save_volume_plan', seedBody);
  assert.ok(Number.isSafeInteger(saved?.plan_id) && saved.plan_id > 0 && saved.activated);
  const { data: progress } = await localJson(setup, '/api/volume_progress');
  assert.equal(progress.active_plan_exists, true);
  assert.equal(progress.active_plan.id, saved.plan_id);
  assert.ok(progress.rows.some(row => row.muscle_group === 'Chest' && Number(row.target) === 18));

  const lock = JSON.parse(fs.readFileSync(path.join(root, 'package-lock.json')));
  const { pinned, executablePath, ffmpegPath } = browserInputs(lock);
  const browser = await chromium.launch({ headless: true, executablePath });
  const settings = { method: source.method, seedIdentity: source.seed_sha256, seedBody,
    lockfileSha256: source.inputs['package-lock.json'].sha256, browser: browser.version(), pinned,
    launch: { headless: true, executable: 'pinned Chromium' },
    context: { viewport, deviceScaleFactor: 1, theme: 'light', scale: 6, colorScheme: 'light',
      locale: 'en-US', timezoneId: 'Asia/Jerusalem', serviceWorkers: 'block' },
    video: { size: viewport, ordinary: ['menu', 'modal', 'drawer', 'press'], equalLoadOnRedAndMutation: true },
    presentation: { source: 'Chromium tracing plus ID-matched CDP screencast', format: 'png', size: viewport,
      everyNthFrame: 1, traceCategories },
  };
  const receipt = { mode: source.mode, mutation: source.mutation, method: source.method, head: expectedHead,
    tree: expectedTree, planId: saved.plan_id, setup, actions: {}, clips: [],
    installedPaths: { executablePath, ffmpegPath } };
  await finishCapture(browser, async () => {
    let verdict;
    assert.equal(browser.version(), pinned.chromium.browserVersion);
    if (fs.existsSync(path.join(output, 'settings-reference.json'))) {
      assert.deepEqual(settings, read('settings-reference.json'), 'Capture settings changed since exact #764 before');
    }
    write('settings.json', settings);
    if (source.mode === 'mutation') {
      const [name, preference, detector] = mutations[source.mutation];
      for (const arm of ['positive', 'mutated', 'restored']) {
        const result = await captureAction(browser, source, identity, settings, receipt,
          { name, preference, arm, mutation: arm === 'mutated' ? source.mutation : undefined, record: false });
        receipt.actions[arm] = result;
        write('motions.json', receipt);
      }
      const positive = receipt.actions.positive.result.failures;
      const mutated = receipt.actions.mutated.result.failures;
      const restored = receipt.actions.restored.result.failures;
      assert.deepEqual(positive, [], 'Unmodified mutation reference');
      assert.ok(mutated.includes(detector), 'Mutation did not activate its named detector ' + detector);
      if (source.mutation === 'one-frame-button-lift') {
        assert.ok(receipt.actions.mutated.pressLift?.qualified, 'No native PNG independently proves the one-frame lift');
      }
      assert.deepEqual(restored, [], 'Restored same-method mutation control');
      verdict = { status: 'mutation-detected-restored', exitCode: 0, detector, mutated };
    } else {
      const captureErrors = [];
      for (const preference of ['no-preference', 'reduce']) {
        for (const name of Object.keys(cases)) {
          const record = ['before', 'after'].includes(source.mode) && preference === 'no-preference' &&
            settings.video.ordinary.includes(name);
          try {
            const result = await captureAction(browser, source, identity, settings, receipt, { name, preference, record });
            receipt.actions[result.key] = result;
          } catch (error) {
            captureErrors.push({ preference, name, error: error.stack });
          }
          write('motions.json', receipt);
        }
      }
      assert.deepEqual(captureErrors, [], 'Unqualified action captures');
      for (const name of Object.keys(cases)) {
        const normal = receipt.actions['no-preference-' + name];
        const reduced = receipt.actions['reduce-' + name];
        assert.deepEqual(normal.logRows, reduced.logRows, name + ' paired fixtures');
        const a = normal.result;
        const b = reduced.result;
        if (name === 'press' && source.mode !== 'before') {
          assert.deepEqual(a.startPaint, b.startPaint, 'Matched resting colors');
          assert.deepEqual(a.activePaint, b.activePaint, 'Matched pressed colors');
        } else if (name !== 'press') {
          for (const endpoint of ['closed', 'opened', 'final']) {
            assert.ok(Math.abs(a[endpoint] - b[endpoint]) < 2, name + ' paired ' + endpoint);
          }
        }
      }
      assert.equal(receipt.clips.length, ['before', 'after'].includes(source.mode) ? 4 : 0);
      if (fs.existsSync(path.join(output, 'motions-reference.json'))) {
        compareObservations(receipt, read('motions-reference.json'), identity, read('before-reference-identity.json'));
      }
      const failures = Object.fromEntries(Object.entries(receipt.actions).map(([key, action]) =>
        [key, action.result.failures]).filter(([, ids]) => ids.length));
      const failed = Object.keys(failures).length > 0;
      verdict = {
        failures,
        status: source.mode === 'before' ? 'observation' : failed ? 'assertions-failed'
          : source.mode === 'red' ? 'unexpected-red-pass' : 'qualified',
        exitCode: failed ? 1 : source.mode === 'red' ? 3 : 0,
      };
    }
    assert.deepEqual(await localJson(setup, '/__ordinary_fixture'), identity);
    write('motions.json', receipt);
    return verdict;
  }, verdict => {
    write('verdict.json', { ...verdict, mode: source.mode, method: source.method, qa: source.qa,
      head: source.head, tree: source.tree, mutation: source.mutation, nonce: identity.nonce, browserClosed: true });
    process.exitCode = verdict.exitCode;
  });
}

async function selfCheck() {
  const frames = Array.from({ length: 16 }, (_, i) => ({ ms: i * 16, raf: i * 16 }));
  const prior = { index: 0, sample: 1, ms: 16.5 };
  const onTime = { index: 1, sample: 3, ms: 49.4 };
  const secondOnly = { index: 2, sample: 4, ms: 65.4 };
  const begin_frame_id = { source_id: 82, sequence_number: 3 };
  const renderer = { pid: 1, tid: 2, id2: { local: '0x3' } };
  const draw = { name: 'AnimationFrame::Presentation', ts: 49100, ...renderer, args: { id: 'first', begin_frame_id } };
  const shot = { name: 'Screenshot', ts: 49500, args: { source_id: 82, frame_sequence: 3,
    expected_display_time: 38900, snapshot: 'trace-photo' } };
  const events = [
    { name: 'AnimationFrame', ts: 16000, ph: 'b', ...renderer,
      args: { id: 'first', animation_frame_timing_info: { begin_frame_id } } },
    { name: 'motion-input-open', ts: 17000, ...renderer, args: { data: { startTime: 17 } } },
    { name: 'AnimationFrame::Render', ts: 31800, ph: 'b', ...renderer },
    { name: 'motion-raf-2', ts: 32000, ...renderer },
    { name: 'AnimationFrame::Render', ts: 32200, ph: 'e', ...renderer },
    { name: 'AnimationFrame', ts: 32300, ph: 'e', ...renderer },
    { name: 'AnimationFrame::Presentation', ts: 36000, ...renderer,
      args: { id: 'no-change', begin_frame_id: { source_id: 0, sequence_number: 0 } } },
    draw,
    { name: 'Display::FrameDisplayed', ts: 49100 },
    shot,
    { ...draw, ts: 65000, args: { id: 'later', begin_frame_id: { source_id: 82, sequence_number: 4 } } },
  ];
  const first = native => firstPresentation(frames, native, 17, 'open', events);
  assert.equal(first([prior, secondOnly]).status, 'unresolved', 'Missed first renderer submission');
  assert.equal(first([onTime, secondOnly]).status, 'unresolved', 'Missing prior swap');
  assert.equal(first([prior, onTime, secondOnly]).status, 'interval-captured', 'Real frame identity binds a later swap');
  const delayedCallback = frames.map((frame, i) => i === 2 ? { ...frame, ms: 47 } : frame);
  const delayedEvents = events.map(event => {
    if (event.name === 'motion-raf-2') return { ...event, ts: 47000 };
    return event.ts >= 31800 && event.ts <= 32300 ? { ...event, ts: event.ts + 15000 } : event;
  }).sort((a, b) => a.ts - b.ts);
  const observed = [prior, onTime, secondOnly];
  assert.equal(firstPresentation(delayedCallback, observed, 17, 'open', delayedEvents).status,
    'interval-captured', 'A delayed callback still occupies its displayed rAF epoch');
  const missingEpoch = delayedCallback.map((frame, i) => i === 1 ? { ...frame, raf: 0 } : frame);
  assert.equal(firstPresentation(missingEpoch, observed, 17, 'open', delayedEvents).status,
    'unresolved', 'A missing rAF epoch cannot qualify through marker timing');
  assert.equal(firstPresentation(frames, [prior, onTime, secondOnly], 17, 'open',
    events.filter(event => event !== shot)).status, 'unresolved', 'Missing first frame screenshot');
  assert.equal(firstPresentation(frames, [prior, onTime, secondOnly], 17, 'open',
    events.map(event => event === draw ? { ...draw, args: { ...draw.args, id: 'later-rendering-work' } } : event)).status,
    'unresolved', 'Unrelated renderer work cannot qualify the first rAF');
  assert.equal(firstPresentation(frames, [prior, onTime, secondOnly], 17, 'open',
    events.map(event => event.name === 'motion-input-open' ? { ...event, tid: 9 } : event)).status, 'unresolved',
    'An input from a different renderer thread cannot claim this frame');
  const alternativePhoto = { ...shot, ts: 49800, args: { ...shot.args, frame_sequence: 4 } };
  assert.equal(firstPresentation(frames, [prior, onTime, secondOnly], 17, 'open',
    [...events, alternativePhoto].sort((a, b) => a.ts - b.ts)).status, 'unresolved', 'Ambiguous native image');
  assert.equal(first([prior, onTime, { ...secondOnly, ms: 49.8 }]).status, 'unresolved', 'Two nearby raw PNGs');
  const beforeRaf = { ...draw, ts: 24000, args: { id: 'pre-raf', begin_frame_id: { source_id: 82, sequence_number: 2 } } };
  const early = firstPresentation(frames, [prior, onTime, secondOnly], 17, 'open',
    [...events, beforeRaf].sort((a, b) => a.ts - b.ts));
  assert.ok(early.presentation.beforeFirstRaf && early.status === 'unresolved',
    'The first real presentation before the first post-input rAF cannot be bypassed');
  const raster = value => ({ width: 8, height: 8, channels: 3, pixels: Buffer.alloc(8 * 8 * 3, value) });
  const closed = raster(30);
  const opened = raster(150);
  const unrelated = raster(220);
  const region = [1, 1, 6, 6];
  assert.equal(pixelMatch(opened, opened, closed, region).qualified, true, 'Actual endpoint paint');
  assert.equal(pixelMatch(closed, opened, closed, region).qualified, false, 'On-time stale pixels');
  assert.equal(pixelMatch(unrelated, opened, closed, region).qualified, false, 'On-time unrelated pixels');
  assert.equal(pixelMatch(opened, opened, opened, region).qualified, false, 'Identical references cannot prove change');
  const thinInk = raster(255);
  thinInk.pixels.fill(0, 0, 3);
  assert.deepEqual(pixelFootprint(thinInk, { width: 4, height: 4 }, 0, 0), [191.25, 191.25, 191.25],
    'The trace photo cell represents its raw PNG footprint');
  const assertionsFailed = { status: 'assertions-failed', exitCode: 1 };
  const milestones = [];
  const publisher = verdict => milestones.push(['publish', verdict]);
  const browser = { close: async () => { milestones.push('close'); } };
  await assert.rejects(finishCapture(browser, async () => {
    milestones.push('late identity failed');
    throw new Error('late identity failed');
  }, publisher), /late identity failed/);
  assert.deepEqual(milestones.splice(0), ['late identity failed', 'close']);
  await assert.rejects(finishCapture({ close: async () => { throw new Error('cleanup failed'); } },
    async () => assertionsFailed, publisher), /cleanup failed/);
  assert.deepEqual(milestones, []);
  await finishCapture(browser, async () => assertionsFailed, publisher);
  assert.deepEqual(milestones, ['close', ['publish', assertionsFailed]]);
  console.log('Motion oracle controls passed');
}

if (base === '--self-check') {
  selfCheck().catch(error => {
    console.error(error);
    process.exitCode = 1;
  });
} else {
  main().catch(reportCaptureFailure);
}

function reportCaptureFailure(error) {
  process.exitCode = 2;
  let diagnosticError;
  try {
    const source = read('source.json');
    write('verdict.json', { mode: source.mode, method: source.method, status: 'capture-invalid', error: error.stack });
  } catch (failure) {
    diagnosticError = failure;
  }
  try {
    console.error(error);
    if (diagnosticError) console.error(diagnosticError);
  } catch {
    // The invalid exit remains authoritative if diagnostics cannot be written.
  }
}
