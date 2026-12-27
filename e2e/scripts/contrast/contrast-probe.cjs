const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium, expect } = require('@playwright/test');
const { capture, validatePaint, verifySelection, mark, unmark, focusPaint } = require('./contrast-paint.cjs');

const PROFILE = '/user_profile';
const LIFTS = '/api/user_profile/lifts';
const CALIBRATION = '/api/user_profile/calibration';
const DASHBOARD = `${CALIBRATION}/dashboard`;
const PROMOTE = `${CALIBRATION}/promote`;
const LOGS = '/get_workout_logs';
const SCORE = '/update_workout_log';
const VOLUME_SAVE = '/api/save_volume_plan';
const BENCH = 'Barbell Bench Press';
const BENCH_KEY = 'barbell_bench_press';
const SQUAT_KEY = 'barbell_back_squat';
const LIFT_STATUS = '#profile-lifts-form [data-autosave-status]';
const RETRY = '#profile-lifts-form [data-autosave-retry]';
const PROFILE_TOAST_SCROLL = [0, 3095];

const legacySelection = `
html[data-theme="dark"] body [data-contrast-probe][data-contrast-probe][data-contrast-probe]::selection {
    color: #212529 !important;
    -webkit-text-fill-color: #212529 !important;
    background-color: rgba(13, 110, 253, 0.2) !important;
}`;
const legacySuccess = `
html[data-theme="light"] body #liveToast.bg-success {
    background: linear-gradient(145deg, rgba(46, 204, 113, 0.55) 0%,
        rgba(39, 174, 96, 0.5) 50%, rgba(34, 153, 84, 0.55) 100%) !important;
    color: #fff !important;
}
html[data-theme="light"] body #liveToast.bg-success .toast-message[data-contrast-probe] {
    color: #fff !important;
    -webkit-text-fill-color: #fff !important;
}`;
const WARNING_GRADIENT = 'linear-gradient(145deg, rgba(241, 196, 15, 0.6) 0%, '
    + 'rgba(243, 156, 18, 0.55) 50%, rgba(230, 126, 34, 0.6) 100%)';
const WARNING_INK = 'rgb(26, 26, 26)';
const legacyWarning = `
html[data-theme="dark"] body #liveToast.bg-warning {
    background: ${WARNING_GRADIENT} !important;
    color: ${WARNING_INK} !important;
}
html[data-theme="dark"] body #liveToast.bg-warning .toast-message[data-contrast-probe] {
    color: ${WARNING_INK} !important;
    -webkit-text-fill-color: ${WARNING_INK} !important;
}`;

const field = (page, key, name) => page.locator(`#lift-${key}-${name}`);
const promote = page => page.locator(`[data-calibration-review] [data-promote-exercise="${BENCH}"]`);
const pathname = request => new URL(request.url()).pathname;
function responseFor(page, target, method = 'POST') {
    const pending = page.waitForResponse(response =>
        pathname(response.request()) === target && response.request().method() === method);
    // Keep the original rejection available to the awaiting journey without an
    // unhandled rejection if an earlier check closes that case's page first.
    pending.catch(() => {});
    return pending;
}

async function success(response) {
    const ok = typeof response.ok === 'function' ? response.ok() : response.ok;
    const data = await response.json();
    assert.ok(ok && data.ok === true && data.status === 'success', JSON.stringify(data));
    return data.data;
}

async function api(base, target, data) {
    assert.match(target, /^\/(?!\/)/);
    const response = await fetch(base + target, {
        method: data === undefined ? 'GET' : 'POST',
        redirect: 'error',
        headers: { ...generationHeaders, 'X-HT-Run': process.env.HT_RUN_ID, 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
        body: data === undefined ? undefined : JSON.stringify(data),
    });
    return success(response);
}

const clearScroll = target => target.evaluate(node =>
    node.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'nearest' })
);

async function seedBench(base, reps) {
    const post = (key, data = {}) => api(base, key, data);
    await post('/clear_workout_log');
    await post('/clear_workout_plan');
    await post(`${CALIBRATION}/reset_all`);
    await post('/api/user_profile/calibration_settings', { mode: 'suggest' });
    await post(LIFTS, [
        { lift_key: BENCH_KEY, weight_kg: 90, reps: 5 },
        { lift_key: SQUAT_KEY, weight_kg: 100, reps: 5 },
    ]);
    await post('/add_exercise', {
        routine: 'GYM - Full Body - Workout A', exercise: BENCH, sets: 3,
        min_rep_range: 6, max_rep_range: 8, weight: 100, rir: 2,
    });
    await post('/export_to_workout_log');
    const logs = await api(base, LOGS);
    assert.equal(logs.length, 1);
    assert.equal(logs[0].exercise, BENCH);
    const result = await post(SCORE, { id: logs[0].id, updates: {
        scored_weight: 112.5, scored_min_reps: reps, scored_max_reps: reps, scored_rir: 2,
    } });
    assert.equal(result.calibration.status, 'updated');
    const dashboard = await api(base, DASHBOARD);
    assert.equal(dashboard.learned.length, 1);
    const learned = dashboard.learned[0];
    assert.deepEqual([learned.exercise_name, learned.promote_weight_kg, learned.promote_reps, learned.promotable],
        [BENCH, 112.5, reps, true]);
    return logs[0].id;
}

async function navigate(page, route) {
    assert.ok((await page.goto(route)).ok());
    await page.evaluate(() => document.fonts.ready.then(() => {}));
}

async function openProfile(page) {
    const dashboard = responseFor(page, DASHBOARD, 'GET');
    await navigate(page, PROFILE);
    await success(await dashboard);
    await expect(promote(page)).toBeVisible();
}

async function confirmPromotion(page, reps, unsaved = false) {
    const response = responseFor(page, PROMOTE);
    const confirmed = page.waitForEvent('dialog').then(async dialog => {
        try {
            assert.equal(dialog.type(), 'confirm');
            assert.match(dialog.message(), unsaved ? /Unsaved: 90 kg × 101/ : /Current: 90 kg × 5/);
            assert.ok(dialog.message().includes(`112.5 kg × ${reps}`));
            return dialog.message();
        } finally {
            await dialog.accept();
        }
    });
    const [prompt] = await Promise.all([confirmed, promote(page).press('Enter')]);
    const acknowledged = await success(await response);
    assert.deepEqual([acknowledged.weight_kg, acknowledged.reps], [112.5, reps]);
    return { prompt, acknowledged };
}

async function savedLift(page, key) {
    const response = await page.request.get(PROFILE, { maxRedirects: 0 });
    assert.ok(response.ok());
    return page.evaluate(({ html, key }) => {
        const saved = new DOMParser().parseFromString(html, 'text/html');
        return ['weight', 'reps'].map(name => Number(saved.getElementById(`lift-${key}-${name}`).value));
    }, { html: await response.text(), key });
}

async function captureViewport(page, output, name) {
    await page.screenshot({ path: path.join(output, `${name}-viewport.png`), caret: 'initial', timeout: 5000 });
}

async function fieldState(input) {
    return input.evaluate(node => {
        const rect = node.getBoundingClientRect();
        const style = getComputedStyle(node);
        const zoom = node.currentCSSZoom;
        const edge = (name, fallback = 0) => (parseFloat(style[name]) || fallback) * zoom;
        const inner = {
            left: rect.left + edge('borderLeftWidth') + edge('paddingLeft'),
            right: rect.right - edge('borderRightWidth') - edge('paddingRight'),
            top: rect.top + edge('borderTopWidth'),
            bottom: rect.bottom - edge('borderBottomWidth'),
        };
        return { value: node.value, rect: rect.toJSON(), inner, zoom, active: node === document.activeElement,
            focusVisible: node.matches(':focus-visible'), outline: style.outline, boxShadow: style.boxShadow,
            rangeOverflow: node.validity.rangeOverflow, scroll: [scrollX, scrollY],
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
    });
}

async function settleField(input, scroll) {
    await input.evaluate(async (node, position) => {
        if (position) scrollTo({ left: position[0], top: position[1], behavior: 'instant' });
        const moving = node.getAnimations().filter(animation => Number.isFinite(animation.effect?.getComputedTiming().endTime));
        await Promise.all(moving.map(animation => animation.finished.catch(() => {})));
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }, scroll);
}

async function pinProfileBackdrop(page) {
    const actual = await page.evaluate(async ([left, top]) => {
        let stableFrames = 0;
        for (let frame = 0; frame < 36 && stableFrames < 6; frame++) {
            if (scrollX !== left || scrollY !== top) {
                scrollTo({ left, top, behavior: 'instant' });
                stableFrames = 0;
            }
            await new Promise(resolve => requestAnimationFrame(resolve));
            stableFrames = scrollX === left && scrollY === top ? stableFrames + 1 : 0;
        }
        return { scroll: [scrollX, scrollY], stableFrames };
    }, PROFILE_TOAST_SCROLL);
    assert.deepEqual(actual, { scroll: PROFILE_TOAST_SCROLL, stableFrames: 6 },
        'Profile toast backdrop did not settle at the matched scroll');
}

function verifyUncoveredDigit(normal, selected, digit) {
    const [left, right, top, bottom] = normal.regions[`digit_1_${digit}`].footprintBounds;
    let uncovered = 0;
    const referenceBackdrop = selected.referenceBackdrop.map((color, index) => {
        const { x, y, backdrop } = normal.footprint[index];
        if (x < left || x > right || y < top || y > bottom) return color;
        uncovered++;
        return backdrop;
    });
    assert.ok(uncovered > 0 && uncovered < normal.footprint.length);
    assert.throws(() => verifySelection(normal, { ...selected, referenceBackdrop }),
        /The highlight did not cover every registered digit pixel/);
    return { simulatedUncoveredDigit: digit, uncovered, rejected: true };
}

async function proveNativeSelection(page, input, value, evidence) {
    const writes = evidence.posts.length;
    await input.evaluate(node => {
        const events = [];
        const record = event => {
            if (event.target !== node) return;
            events.push({ trusted: event.isTrusted, type: event.inputType, value: node.value });
            // The browser still edits and undoes the input. Its temporary
            // edit stays out of the Profile autosave and Log dirty handlers.
            event.stopImmediatePropagation();
        };
        window.addEventListener('input', record, true);
        window.__contrastInputProof = { events, remove: () => window.removeEventListener('input', record, true) };
    });
    try {
        await page.keyboard.press('7');
        await expect(input).toHaveValue('7');
        await page.keyboard.press('ControlOrMeta+z');
        await expect(input).toHaveValue(value);
        const events = await page.evaluate(() => window.__contrastInputProof.events);
        assert.deepEqual(events, [
            { trusted: true, type: 'insertText', value: '7' },
            { trusted: true, type: 'historyUndo', value },
        ]);
        assert.equal(evidence.posts.length, writes, 'Native replacement probe wrote to the application');
        evidence.wholeValueProof = events;
    } finally {
        await page.evaluate(() => {
            window.__contrastInputProof.remove();
            delete window.__contrastInputProof;
        });
    }
}

async function colorOverride(page, css, action) {
    const layer = await page.addStyleTag({ content: css });
    try {
        return await action();
    } finally {
        await layer.evaluate(node => node.remove());
    }
}

function expectContrast(reading, criteria, name) {
    const minimum = validatePaint(reading);
    if (criteria === 'old') assert.ok(minimum < 4.5, `${name} expected below 4.5:1 but measured ${minimum}`);
    if (criteria === 'readable') assert.ok(minimum >= 4.5, `${name} weakest color pair measured ${minimum}`);
    return minimum;
}

async function numberPaint(page, input, value, evidence) {
    await clearScroll(input);
    await expect(input).toBeEditable();
    await expect(input).toHaveValue(value);
    await expect(input).toBeFocused();
    await page.keyboard.press('ArrowLeft');
    await settleField(input);
    const normalState = await fieldState(input);
    assert.ok(normalState.active && normalState.focusVisible && normalState.overflow === 0);
    const regions = [{ name: 'digits', digits: value, rects: [normalState.inner] }];
    await mark(input);
    try {
        await captureViewport(page, evidence.output, 'focused-unselected');
        const normal = await capture(page, { output: evidence.output, key: 'normal', regions });
        evidence.normal = { state: normalState, reading: normal };
        evidence.normal.minimum = expectContrast(normal, 'readable', 'Unselected digits');

        await page.keyboard.press('ControlOrMeta+a');
        await settleField(input, normalState.scroll);
        await captureViewport(page, evidence.output, 'keyboard-selected');
        const state = await fieldState(input);
        assert.deepEqual(state, normalState, 'Keyboard selection changed the input, focus or bounds');
        const read = key => capture(page, { output: evidence.output, key, regions, selected: true,
            referenceFootprint: normal.footprint });
        const selected = await read('selected');
        evidence.selected = { reading: selected };
        evidence.selected.range = verifySelection(normal, selected);
        evidence.selected.minimum = validatePaint(selected);
        if (evidence.theme === 'dark' && evidence.width === 320 && evidence.route === PROFILE && value === '95') {
            evidence.uncoveredDigitControl = verifyUncoveredDigit(normal, selected, value[0]);
        }

        if (evidence.phase === 'candidate' && evidence.theme === 'dark' && evidence.route === PROFILE) {
            const old = await colorOverride(page, legacySelection, async () => {
                await captureViewport(page, evidence.output, 'legacy-selected');
                return read('legacy-selected');
            });
            evidence.legacy = { reading: old, range: verifySelection(normal, old) };
            evidence.legacy.minimum = expectContrast(old, 'old', 'Reversible legacy selected digits');
            const restored = await read('restored-selected');
            evidence.restored = { reading: restored, range: verifySelection(normal, restored) };
            evidence.restored.minimum = expectContrast(restored, 'readable', 'Restored selected digits');
        }
        await proveNativeSelection(page, input, value, evidence);
        await page.keyboard.press('ArrowRight');
        await expect(input).toHaveValue(value);
        await expect(input).toBeFocused();
    } finally {
        await unmark(input);
    }
}

async function benchDraft(page, base, evidence) {
    await seedBench(base, 8);
    await openProfile(page);
    const input = field(page, BENCH_KEY, 'weight');
    const lost = page.waitForEvent('requestfailed', { predicate: request =>
        pathname(request) === LIFTS && request.method() === 'POST' });
    await page.route(`**${LIFTS}`, async route => {
        if (route.request().method() === 'POST') await route.abort('failed');
        else await route.fallback();
    }, { times: 1 });
    await input.fill('95');
    await input.blur();
    const request = await lost;
    const sent = request.postDataJSON().find(row => row.lift_key === BENCH_KEY);
    assert.deepEqual([Number(sent.weight_kg), Number(sent.reps)], [95, 5]);
    evidence.intentionalFailure = request.failure().errorText;
    await expect(page.getByRole('button', { name: 'Check saved lifts', exact: true })).toBeVisible();
    await expect(page.locator(RETRY)).toBeDisabled();
    await expect(page.locator('#liveToast.show')).toBeHidden({ timeout: 8000 });
    await input.focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    await numberPaint(page, input, '95', evidence);
    await page.keyboard.press('Tab');
    await expect(input).not.toBeFocused();
    await captureViewport(page, evidence.output, 'after-blur');
    await expect(input).toHaveValue('95');
    assert.deepEqual(await savedLift(page, BENCH_KEY), [90, 5]);
}

async function squatDraft(page, base, evidence) {
    await seedBench(base, 8);
    await openProfile(page);
    const input = field(page, SQUAT_KEY, 'reps');
    const rejection = responseFor(page, LIFTS);
    await input.fill('101');
    await field(page, BENCH_KEY, 'reps').fill('101');
    await field(page, BENCH_KEY, 'reps').blur();
    const declined = await rejection;
    assert.equal(declined.status(), 400);
    assert.equal((await declined.json()).error.code, 'VALIDATION_ERROR');
    evidence.promotion = await confirmPromotion(page, 8, true);
    await expect(page.locator(LIFT_STATUS)).toHaveAttribute('data-autosave-status', 'error');
    await expect(page.locator(RETRY)).toBeEnabled();
    await expect(page.locator('#liveToast.show')).toBeHidden({ timeout: 8000 });
    await input.focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    await numberPaint(page, input, '101', evidence);
    assert.equal((await fieldState(input)).rangeOverflow, true);
    await page.keyboard.press('Tab');
    await expect(input).not.toBeFocused();
    await captureViewport(page, evidence.output, 'after-blur');
    await expect(input).toHaveValue('101');
    assert.deepEqual(await savedLift(page, SQUAT_KEY), [100, 5]);
}

async function logSelection(page, base, evidence) {
    const id = await seedBench(base, 10);
    await navigate(page, '/workout_log');
    const cell = page.locator(`tr[data-log-id="${id}"] [data-field="scored_min_reps"].editable`);
    const trigger = cell.locator('.log-trigger');
    const input = cell.locator('input[type="number"]');
    await trigger.press('Enter');
    await numberPaint(page, input, '10', evidence);
    await input.press('Escape');
    await expect(trigger).toBeFocused();
    await expect(input).toBeHidden();
    await trigger.press('Enter');
    await page.keyboard.press('Tab');
    // Log number spinner buttons can also be in the wrapper's tab order.
    for (let position = 0; position < 4 && await input.isVisible(); position++) {
        await page.keyboard.press('Tab');
    }
    await expect(input).toBeHidden();
    evidence.focusAfterTab = await page.evaluate(() => ({
        tag: document.activeElement.tagName, id: document.activeElement.id,
        name: document.activeElement.getAttribute('aria-label'),
        visible: document.activeElement !== document.body && !!document.activeElement.getClientRects().length,
    }));
    assert.ok(evidence.focusAfterTab.visible, 'Log Tab did not reach a visible control');
    await captureViewport(page, evidence.output, 'after-tab');
    assert.equal(evidence.posts.filter(write => write.path === SCORE).length, 0);
    const rows = await api(base, LOGS);
    assert.equal(Number(rows.find(row => row.id === id).scored_min_reps), 10);
}

async function documentSelection(page, base, evidence) {
    await seedBench(base, 8);
    await openProfile(page);
    const paragraph = page.locator('.profile-onboarding-lead');
    if (!await paragraph.isVisible()) {
        await page.locator('[aria-controls="profile-onboarding-content"]').press('Enter');
    }
    await expect(paragraph).toBeVisible();
    await clearScroll(paragraph);
    const phrase = 'Profile inputs help';
    const rects = await paragraph.evaluate((node, text) => {
        const first = node.firstChild;
        const start = first.textContent.indexOf(text);
        if (start < 0) throw new Error('Expected ordinary text absent');
        const range = document.createRange();
        range.setStart(first, start);
        range.setEnd(first, start + text.length);
        return Array.from(range.getClientRects(), rect => rect.toJSON());
    }, phrase);
    assert.equal(rects.length, 1);
    await mark(paragraph);
    try {
        const regions = [{ name: 'phrase', rects }];
        const before = await capture(page, { output: evidence.output, key: 'unselected-copy', regions });
        evidence.normal = { reading: before, minimum: expectContrast(before, 'readable', 'Ordinary unselected text') };
        const [rect] = rects;
        const midpoint = (rect.top + rect.bottom) / 2;
        await page.mouse.move(rect.left + 0.2, midpoint);
        await page.mouse.down();
        await page.mouse.move(rect.right - 0.2, midpoint, { steps: 8 });
        await page.mouse.up();
        const selection = await page.evaluate(() => {
            const range = getSelection();
            return { text: range.toString(), count: range.rangeCount,
                rects: range.rangeCount ? range.getRangeAt(0).getClientRects().length : 0 };
        });
        assert.equal(selection.text.trim(), phrase);
        assert.ok(selection.count > 0 && selection.rects > 0);
        await captureViewport(page, evidence.output, 'selected-copy');
        const read = key => capture(page, { output: evidence.output, key, regions, selected: true });
        const reading = await read('selected-copy');
        evidence.selected = { selection, reading, minimum: validatePaint(reading) };
        if (evidence.phase === 'candidate' && evidence.theme === 'dark') {
            const legacy = await colorOverride(page, legacySelection, () => read('legacy-copy'));
            evidence.legacy = { reading: legacy, minimum: expectContrast(legacy, 'old', 'Reversible legacy document selection') };
            const restored = await read('restored-copy');
            evidence.restored = { reading: restored, minimum: expectContrast(restored, 'readable', 'Restored document selection') };
            assert.equal(await page.evaluate(() => getSelection().toString().trim()), phrase);
        }
    } finally {
        await unmark(paragraph);
    }
}

async function toastReady(toast, expected) {
    await expect(toast).toHaveClass(/\bshow\b/);
    await expect(toast.locator('.toast-message')).toHaveText(expected);
    await toast.evaluate(async node => {
        await Promise.all(node.getAnimations().map(animation => animation.finished.catch(() => {})));
    });
    await expect(toast).toHaveClass(/\bshow\b/);
}

async function toastState(toast, amount) {
    return toast.evaluate((node, substring) => {
        const message = node.querySelector('.toast-message');
        const close = node.querySelector('[aria-label="Close"]');
        const closeStyle = getComputedStyle(close, '::after');
        const box = target => target.getBoundingClientRect().toJSON();
        const toastBounds = box(node);
        const viewport = { left: 0, top: 0, right: innerWidth, bottom: innerHeight };
        const inside = (rect, parent) => rect.left >= parent.left - 0.5 && rect.right <= parent.right + 0.5
            && rect.top >= parent.top - 0.5 && rect.bottom <= parent.bottom + 0.5
            && rect.width > 0 && rect.height > 0;
        const within = rect => inside(rect, toastBounds) && inside(rect, viewport);
        const range = document.createRange();
        range.selectNodeContents(message);
        const lines = Array.from(range.getClientRects(), rect => rect.toJSON());
        const regions = lines.map((rect, index) => ({ name: `line_${index + 1}`, rects: [rect] }));
        if (substring) {
            const text = message.firstChild;
            const at = text.textContent.indexOf(substring);
            if (at < 0) throw new Error('Expected amount is missing');
            range.setStart(text, at);
            range.setEnd(text, at + substring.length);
            regions.push({ name: 'amount', rects: Array.from(range.getClientRects(), rect => rect.toJSON()) });
        }
        const focused = close === document.activeElement;
        const closeBounds = box(close);
        const focusOutset = Math.max(5, parseFloat(closeStyle.outlineWidth) + parseFloat(closeStyle.outlineOffset))
            * close.currentCSSZoom;
        const ring = { ...closeBounds, left: closeBounds.left - focusOutset,
            right: closeBounds.right + focusOutset, top: closeBounds.top - focusOutset,
            bottom: closeBounds.bottom + focusOutset };
        return { text: message.textContent, active: node.classList.contains('show'), focused,
            focusVisible: close.matches(':focus-visible'), outline: closeStyle.outline, ring,
            ringFits: inside(ring, viewport) && inside(ring, toastBounds),
            roles: [node.getAttribute('role'), node.getAttribute('aria-live'), node.getAttribute('aria-atomic'),
                node.parentElement.getAttribute('aria-live'), node.parentElement.getAttribute('aria-atomic')],
            regions, toastBounds, boxFits: inside(toastBounds, viewport) && within(closeBounds)
                && lines.length > 0 && regions.every(region => region.rects.length && region.rects.every(within)),
            closeHit: close.contains(document.elementFromPoint(
                (closeBounds.left + closeBounds.right) / 2, (closeBounds.top + closeBounds.bottom) / 2
            )),
            scroll: [scrollX, scrollY], pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
    }, amount ?? null);
}

function toastPaintState(toast) {
    return toast.evaluate(node => {
        const bodyInk = getComputedStyle(node.querySelector('.toast-message'));
        const surface = getComputedStyle(node);
        return {
            color: bodyInk.color, textFill: bodyInk.webkitTextFillColor,
            fontSize: bodyInk.fontSize, fontWeight: bodyInk.fontWeight, lineHeight: bodyInk.lineHeight,
            backdrop: surface.backdropFilter, opacity: surface.opacity, gradient: surface.backgroundImage,
            shine: getComputedStyle(node, '::before').backgroundImage,
        };
    });
}

async function toastPaint(page, toast, evidence, { expected, amount, focused = false, pinBackdrop, legacyControl }) {
    await toastReady(toast, expected);
    if (pinBackdrop) await pinProfileBackdrop(page);
    const state = await toastState(toast, amount);
    assert.ok(state.active && state.boxFits && state.closeHit && state.pageOverflow === 0, 'Toast or its text is clipped');
    assert.deepEqual(state.roles, ['alert', 'assertive', 'true', 'polite', 'true']);
    assert.equal(state.focused, focused, 'Unexpected focus on Close');
    if (focused) assert.ok(state.focusVisible && state.ringFits, 'Close keyboard ring requires a matching visible state');
    const message = toast.locator('.toast-message');
    await mark(message);
    try {
        const read = async key => {
            await captureViewport(page, evidence.output, key);
            const paintState = await toastPaintState(toast);
            const reading = await capture(page, { output: evidence.output, key, regions: state.regions });
            return { state, paintState, reading, minimum: validatePaint(reading) };
        };
        if (evidence.variant === 'legacy') {
            const stockPaint = await toastPaintState(toast);
            evidence.toast = await colorOverride(page, legacySuccess, () => read('legacy-toast'));
            assert.deepEqual(await toastPaintState(toast), stockPaint, 'Legacy probe did not restore the shipped styling');
        } else {
            evidence.toast = await read('toast');
        }
        if (legacyControl) {
            evidence.legacy = await colorOverride(page, legacyControl, () => read('legacy-warning'));
            assert.ok(evidence.legacy.minimum < 4.5, 'Legacy warning should paint below 4.5:1');
            evidence.restored = await read('restored-warning');
            assert.deepEqual(evidence.restored.paintState, evidence.toast.paintState,
                'Removing the control restores the active warning paint');
        }
        assert.deepEqual(await toastState(toast, amount), state, 'Toast moved or expired during paired capture');
    } finally {
        await unmark(message);
    }
    return state;
}

async function profileToast(page, base, evidence) {
    await seedBench(base, 101);
    await openProfile(page);
    evidence.profileFixture = await page.locator('#profile-demographics-form').evaluate(form => {
        const fields = new FormData(form);
        const demographics = Object.fromEntries(
            ['gender', 'age', 'height_cm', 'weight_kg', 'experience_years'].map(name => [name, fields.get(name)])
        );
        const compositionReadout = Boolean(document.querySelector('[data-body-fat-line], [data-tile-lean-mass]'));
        return { demographics, compositionReadout };
    });
    assert.deepEqual(evidence.profileFixture, {
        demographics: { gender: '', age: '', height_cm: '', weight_kg: '', experience_years: '' },
        compositionReadout: false,
    }, 'The pinned Profile toast backdrop requires blank demographics and no composition readout');
    await page.locator('#liveToast').evaluate(node => {
        window.__contrastToastLifecycle = [];
        for (const event of ['shown.bs.toast', 'hidden.bs.toast']) {
            node.addEventListener(event, () =>
                window.__contrastToastLifecycle.push({ name: event, ms: performance.now() })
            );
        }
    });
    evidence.promotion = await confirmPromotion(page, 101);
    const input = field(page, BENCH_KEY, 'weight');
    const note = page.locator(`[data-lift-key="${BENCH_KEY}"] [data-lift-save-note]`);
    const toast = page.locator('#liveToast.bg-success');
    const close = toast.getByRole('button', { name: 'Close', exact: true });
    await expect(input).toHaveValue('112.5');
    const save = responseFor(page, LIFTS);
    await input.fill('115');
    await input.press('ArrowLeft');
    await expect(note).toContainText(/edits to this lift remain unsaved/i);
    await success(await save);
    await expect(page.locator(LIFT_STATUS)).toContainText('Other lifts saved');
    const expected = `Promoted to Profile reference lift: ${BENCH} 112.5 kg × 101`;
    await toastReady(toast, expected);
    await page.waitForFunction(() => window.__contrastToastLifecycle.some(event => event.name === 'shown.bs.toast'));
    // Wait for the held notice and autosave response above before pinning the
    // backdrop. Their layout can move the page through scroll anchoring.
    await pinProfileBackdrop(page);
    await expect(input).toBeInViewport({ ratio: 1 });
    const originalScroll = await page.evaluate(() => [scrollX, scrollY]);
    assert.deepEqual(originalScroll, PROFILE_TOAST_SCROLL, 'Profile moved from the matched toast backdrop');

    if (evidence.focused) {
        evidence.closePaint = await focusPaint(page, evidence.output, close, async () => {
            await close.evaluate(button => button.focus({ preventScroll: true }));
            await page.keyboard.press('Shift+Tab');
            await page.keyboard.press('Tab');
            await expect(close).toBeFocused();
            await pinProfileBackdrop(page);
        });
    } else {
        await page.mouse.move(1, 1);
        await expect(input).toBeFocused();
    }
    const captured = await toastPaint(page, toast, evidence,
        { expected, amount: '112.5 kg × 101', focused: evidence.focused, pinBackdrop: true });
    assert.deepEqual(captured.scroll, originalScroll, 'Focused and unfocused toast states use the same backdrop');

    const describeFocus = () => page.evaluate(() => ({
        id: document.activeElement.id, label: document.activeElement.getAttribute('aria-label'),
        tag: document.activeElement.tagName, insideToast: !!document.activeElement.closest('#liveToast'),
        visible: !!document.activeElement.getClientRects().length
    }));
    if (evidence.focused) await page.keyboard.press('Enter');
    await expect(toast).toBeHidden({ timeout: 8000 });
    await page.waitForFunction(() => window.__contrastToastLifecycle.some(event => event.name === 'hidden.bs.toast'));
    evidence.lifecycle = await page.evaluate(() => window.__contrastToastLifecycle);
    assert.deepEqual(evidence.lifecycle.map(event => event.name), ['shown.bs.toast', 'hidden.bs.toast']);
    evidence.focusAtDismissal = await describeFocus();
    assert.ok(!evidence.focusAtDismissal.insideToast);
    if (evidence.focused) {
        await page.keyboard.press('Tab');
        evidence.focusOnNextTab = await describeFocus();
        assert.ok(evidence.focusOnNextTab.visible && !evidence.focusOnNextTab.insideToast);
        await clearScroll(input);
    } else {
        await expect(input).toBeFocused();
    }
    await expect(input).toHaveValue('115');
    await expect(field(page, BENCH_KEY, 'reps')).toHaveValue('101');
    await expect(page.locator(LIFT_STATUS)).toContainText('Other lifts saved');
    await expect(note).toBeInViewport({ ratio: 1 });
    await captureViewport(page, evidence.output, evidence.focused ? 'keyboard-dismissed' : 'genuine-expiry');
}

async function volumeToast(page, base, evidence) {
    await navigate(page, '/volume_splitter');
    await page.waitForFunction(() => !document.documentElement.hasAttribute('data-volume-history-busy'));
    const slider = page.locator('#sliders input.volume-slider[data-muscle="Chest"]');
    const calculation = responseFor(page, '/api/calculate_volume');
    await slider.evaluate(node => {
        node.value = '12';
        node.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await success(await calculation);
    await expect(page.locator('#results-body tr').first()).toBeVisible();
    async function save(activate) {
        const response = responseFor(page, VOLUME_SAVE);
        await page.locator(activate ? '#save-activate-volume' : '#export-volume').click();
        const actual = await response;
        assert.equal(actual.request().postDataJSON().activate, activate);
        return success(actual);
    }
    const first = await save(false);
    assert.equal(first.activated, false);
    const id = first.plan_id;
    assert.ok(Number.isInteger(id) && id > 0);
    const toast = page.locator('#liveToast.bg-success');
    const action = toast.locator('.toast-action-slot button');
    const label = `Activate for Plan tab (#${id})`;
    await expect(action).toHaveText(label);
    await expect(action).toHaveAccessibleName(label);
    const deadline = await action.getAttribute('data-action-deadline');
    assert.match(deadline, /^\d+$/);
    await page.mouse.move(1, 1);
    await toastPaint(page, toast, evidence, { expected: `Plan #${id} saved.`, amount: `#${id}` });
    if (evidence.variant === 'legacy') return;
    await page.locator('#training-days').selectOption('5');
    const second = await save(true);
    assert.equal(second.activated, true);
    assert.notEqual(second.plan_id, id);
    await expect(page.locator('#volume-active-summary')).toContainText(`Active plan: #${second.plan_id},`);
    await expect(toast.locator('.toast-message')).toHaveText(`Plan #${second.plan_id} saved and activated.`);
    await expect(action).toHaveAccessibleName(label);
    await expect(action).toHaveAttribute('data-action-deadline', deadline);
    const activate = responseFor(page, `/api/volume_plan/${id}/activate`);
    await action.press('Enter');
    await success(await activate);
    const plan = await api(base, '/api/volume_progress');
    assert.equal(plan.active_plan.id, id);
    evidence.carriedAction = { saved: id, second: second.plan_id, activated: plan.active_plan.id, deadline };
}

async function warningToast(page, base, evidence) {
    const id = await seedBench(base, 10);
    await navigate(page, '/workout_log');
    const editor = page.locator(`tr[data-log-id="${id}"] [data-field="scored_min_reps"]`);
    await editor.locator('.log-trigger').press('Enter');
    const input = editor.locator('input[type="number"]');
    await input.fill('');
    await input.pressSequentially('1e');
    assert.equal(await input.evaluate(node => node.validity.badInput), true);
    await input.press('Enter');
    await toastPaint(page, page.locator('#liveToast.bg-warning'), evidence, {
        expected: 'Logged reps must be a whole number of at least 0.',
        legacyControl: evidence.phase === 'candidate' && evidence.theme === 'dark' ? legacyWarning : undefined,
    });
    if (evidence.theme === 'light') {
        assert.equal(evidence.toast.paintState.textFill, WARNING_INK);
        assert.equal(evidence.toast.paintState.gradient, WARNING_GRADIENT);
    }
    assert.equal(evidence.posts.filter(write => write.path === SCORE).length, 0);
    const logs = await api(base, LOGS);
    assert.equal(Number(logs.find(row => row.id === id).scored_min_reps), 10);
}

async function planAddToast(page, base, evidence) {
    await api(base, '/clear_workout_log', {});
    await api(base, '/clear_workout_plan', {});
    await navigate(page, '/workout_plan');
    await page.waitForFunction(() => !document.documentElement.hasAttribute('data-workout-controls-busy'));
    const routine = 'GYM - Full Body - Workout A';
    const exercise = 'Barbell Squat';
    // #888: the day's catalog is GET /get_all_exercises, the URL the environment and
    // program steps also send, so each step's own request is awaited before the next.
    const catalogRequest = request => request.method() === 'GET' && pathname(request) === '/get_all_exercises';
    for (const [selector, value] of [['#routine-env', 'GYM'], ['#routine-program', 'Full Body'], ['#routine-day', 'Workout A']]) {
        const sent = page.waitForRequest(catalogRequest);
        await page.locator(selector).selectOption(value);
        const response = await (await sent).response();
        assert.ok(response && response.ok(), `${selector} catalog request failed`);
    }
    await page.locator('#exercise').selectOption(exercise);
    await page.waitForFunction(() => !document.documentElement.hasAttribute('data-workout-controls-busy'));
    const acknowledgement = responseFor(page, '/add_exercise');
    await page.locator('#add_exercise_btn').click();
    const response = await acknowledgement;
    await success(response);
    const sent = response.request().postDataJSON();
    assert.deepEqual([sent.routine, sent.exercise], [routine, exercise]);
    await toastPaint(page, page.locator('#liveToast.bg-success'), evidence,
        { expected: 'Exercise added successfully' });
    await expect(page.locator('#workout_plan_table_body .exercise-name')).toHaveText(exercise);
    const rows = await api(base, '/get_workout_plan');
    assert.deepEqual(rows.map(row => [row.routine, row.exercise]), [[routine, exercise]]);
}

async function bodySaveToast(page, base, evidence) {
    await api(base, '/api/user_profile', {
        gender: 'M', age: 34, height_cm: 180, weight_kg: 80, experience_years: 5,
    });
    await navigate(page, '/body_composition');
    await page.waitForFunction(() => !document.documentElement.hasAttribute('data-body-composition-history-busy'));
    await page.locator('#bc-neck').fill('38');
    await page.locator('#bc-waist').fill('85');
    await expect(page.locator('[data-bc-method-label]')).toHaveText('U.S. Navy method');
    const acknowledgement = responseFor(page, '/api/body_composition/snapshot');
    await page.locator('#bc-save').click();
    const snapshot = await success(await acknowledgement);
    assert.ok(Number.isInteger(snapshot.id) && snapshot.id > 0);
    await toastPaint(page, page.locator('#liveToast.bg-success'), evidence,
        { expected: 'Snapshot saved.' });
    await expect(page.locator(`[data-bc-history-body] tr[data-bc-snapshot-id="${snapshot.id}"]`)).toBeVisible();
    const saved = await api(base, '/api/body_composition/snapshots');
    assert.ok(saved.some(row => row.id === snapshot.id));
}

async function backupCreateToast(page, base, evidence) {
    await seedBench(base, 10);
    await navigate(page, '/backup');
    const name = `Contrast smoke ${evidence.theme}`;
    await page.locator('#backup-center-name').fill(name);
    const acknowledgement = responseFor(page, '/api/backups');
    await page.locator('#backup-center-save-submit').click();
    const backup = await success(await acknowledgement);
    assert.deepEqual([backup.name, backup.item_count], [name, 1]);
    assert.ok(Number.isInteger(backup.id) && backup.id > 0);
    await toastPaint(page, page.locator('#liveToast.bg-success'), evidence,
        { expected: `Backup "${name}" created with 1 exercises.` });
    await expect(page.locator('[data-role="backup-record"]').filter({ hasText: name })).toBeVisible();
}

function plannedCases(phase, assertIncoming) {
    const cases = [];
    function add(journey, width, theme, extra = {}) {
        const { variant = 'stock', focused = false } = extra;
        const legacy = variant === 'legacy';
        const profileDraft = journey === benchDraft || journey === squatDraft;
        const selection = profileDraft || journey === logSelection || journey === documentSelection;
        const success = [profileToast, volumeToast, planAddToast, bodySaveToast, backupCreateToast].includes(journey);
        const warning = journey === warningToast;
        const historical = phase === 'incoming' && !assertIncoming
            && (((profileDraft || journey === documentSelection) && theme === 'dark')
                || (success && theme === 'light')
                || ((journey === profileToast || warning) && theme === 'dark'));
        let criteria = 'record';
        if (legacy || historical) criteria = 'old';
        else if (selection || success || warning) criteria = 'readable';
        cases.push({ journey, width, theme, scale: width === 320 ? 8 : 6, variant, focused, criteria });
    }
    for (const theme of ['light', 'dark']) {
        for (const width of [320, 1440]) {
            add(benchDraft, width, theme);
            add(squatDraft, width, theme);
        }
        add(logSelection, 1440, theme);
        add(documentSelection, 1440, theme);
        add(warningToast, 1440, theme);
        add(profileToast, 320, theme);
        add(profileToast, 320, theme, { focused: true });
        add(volumeToast, 1440, theme);
    }
    if (phase === 'candidate') {
        add(profileToast, 320, 'light', { variant: 'legacy' });
        add(profileToast, 320, 'light', { variant: 'legacy', focused: true });
        add(volumeToast, 1440, 'light', { variant: 'legacy' });
        // These callers persist demographics, snapshots and backups in the fixture.
        for (const theme of ['light', 'dark']) {
            add(planAddToast, 1440, theme);
            add(bodySaveToast, 1440, theme);
            add(backupCreateToast, 1440, theme);
        }
    }
    return cases;
}

function expectedConsole(journey, message) {
    const requestLog = /^\[req_\d+_[a-z0-9]+\] API Error \(final\): \{url: \/api\/user_profile\/lifts, method: POST, error: Object\}$/;
    if (journey === benchDraft) return message === 'Failed to load resource: net::ERR_FAILED' || requestLog.test(message);
    if (journey === squatDraft) return /^Failed to load resource: the server responded with a status of 400 \((?:Bad Request|BAD REQUEST)\)$/.test(message)
        || requestLog.test(message)
        || /^\[req_\d+_[a-z0-9]+\] API Error: \{url: \/api\/user_profile\/lifts, method: POST, status: 400, error: Object\}$/.test(message);
    return false;
}

async function scenario(browser, base, run, phase, configuration) {
    const { journey, width, theme, scale, variant, focused, criteria } = configuration;
    const key = [journey.name, width, theme, `scale${scale}`, variant, focused ? 'close-focused' : 'normal'].join('-');
    const output = path.join(run, key);
    fs.mkdirSync(output);
    const evidence = { key, output, phase, width, theme, scale, variant, focused, criteria, posts: [], console: [], blocked: [] };
    const context = await browser.newContext({
        baseURL: base, viewport: { width, height: width === 320 ? 844 : 900 },
        deviceScaleFactor: 1, locale: 'en-US', timezoneId: 'Asia/Jerusalem', serviceWorkers: 'block', extraHTTPHeaders: { 'X-HT-Run': process.env.HT_RUN_ID },
    });
    try {
        await context.addCookies([{ name: 'ui-scale-level', value: String(scale), url: base }]);
        await context.addInitScript(({ theme, scale }) => {
            localStorage.setItem('darkMode', String(theme === 'dark'));
            localStorage.setItem('ui-scale-level', String(scale));
        }, { theme, scale });
        await context.route('**/*', route => {
            const url = new URL(route.request().url());
            if (url.origin === base) return route.continue();
            evidence.blocked.push(url.hostname);
            return route.abort('blockedbyclient');
        });
        const page = await context.newPage();
        page.setDefaultTimeout(6500);
        page.on('pageerror', error => evidence.console.push({ type: 'pageerror', text: error.message }));
        page.on('console', message => {
            if (message.type() === 'error') evidence.console.push({ type: 'error', text: message.text() });
        });
        page.on('request', request => {
            if (request.method() === 'POST') evidence.posts.push({ path: pathname(request), data: request.postDataJSON() });
        });
        page.on('domcontentloaded', async () => {
            // Exact settings are also sampled after the journey, with the app's own state settled.
            evidence.route = new URL(page.url()).pathname;
        });
        try {
            await journey(page, base, evidence);
            const root = page.locator('html');
            const applied = await root.evaluate(node => ({ theme: node.dataset.theme, scale: node.dataset.scale,
                zoom: Number(getComputedStyle(node).zoom), dpr: devicePixelRatio, height: innerHeight }));
            assert.deepEqual(applied, { theme, scale: String(scale), zoom: scale === 8 ? 1.2 : 1, dpr: 1,
                height: width === 320 ? 844 : 900 });
            evidence.applied = applied;
            assert.deepEqual(evidence.console.filter(message => message.type !== 'error'
                || !expectedConsole(journey, message.text)), [], 'Unexpected console or page error');
            const minimum = Math.min((evidence.selected ?? evidence.toast)?.minimum,
                evidence.restored?.minimum ?? Infinity);
            assert.ok(Number.isFinite(minimum), 'Case did not supply its required contrast measurement');
            const readable = minimum >= 4.5;
            evidence.contrast = { criteria, minimum, verdict: readable ? 'readable' : 'below-threshold' };
            const meetsCriterion = criteria === 'record' || (criteria === 'readable') === readable;
            evidence.status = meetsCriterion ? 'pass' : 'contrast-failure';
        } catch (error) {
            evidence.error = error.stack;
            await captureViewport(page, output, 'incomplete').catch(() => {});
            evidence.status = 'incomplete';
        }
    } finally {
        await context.close();
        fs.writeFileSync(path.join(output, 'case.json'), JSON.stringify(evidence, null, 2));
    }
    console.log(key, evidence.status);
    return { key, status: evidence.status, contrast: evidence.contrast, error: evidence.error };
}

// This runner compares an archived pre-generation revision and a candidate.
let generationHeaders = {};

async function main() {
    const [base, run] = process.argv.slice(2);
    const ownURL = new URL(base);
    assert.equal(ownURL.origin, base);
    assert.equal(ownURL.protocol, 'http:');
    assert.equal(ownURL.hostname, '127.0.0.1');
    assert.ok(Number(ownURL.port) >= 1024 && !['5000', '5060', '5061'].includes(ownURL.port));
    const manifest = JSON.parse(fs.readFileSync(path.join(run, 'source.json'), 'utf8'));
    const expected = JSON.parse(fs.readFileSync(path.join(run, 'identity.json'), 'utf8'));
    assert.equal(expected.base_url, base);
    assert.equal(expected.database, path.join(run, 'private', 'data', 'database.db'));
    assert.equal(expected.source, path.join(run, 'source'));
    assert.equal(expected.root, path.resolve(__dirname, '../../..'));
    assert.equal(expected.runtime, path.join(run, 'private', 'runtime'));
    assert.ok(['incoming', 'candidate'].includes(expected.phase));
    const reply = await fetch(`${base}/__contrast_fixture`, { redirect: 'error' });
    assert.ok(reply.ok);
    const { base_url, ...identity } = expected;
    for (const key of ['head', 'phase', 'root', 'source', 'runtime', 'database']) {
        assert.equal(identity[key], manifest[key], `Fixture manifest mismatch for ${key}`);
    }
    assert.deepEqual(await reply.json(), identity);
    if (fs.existsSync(path.join(expected.source, 'utils', 'reset_generation.py'))) {
        const home = await fetch(base + '/', { redirect: 'error', cache: 'no-store' });
        assert.equal(home.status, 200);
        const generation = home.headers.get('X-HT-Generation');
        assert.match(generation, /^[a-f0-9]{32}$/);
        generationHeaders = { 'X-HT-Generation': generation };
    }

    const lockBytes = fs.readFileSync(path.join(expected.root, 'package-lock.json'));
    const lockSha256 = createHash('sha256').update(lockBytes).digest('hex');
    assert.equal(lockSha256, manifest.runner_lock_sha256, 'Runner lockfile changed after fixture setup');
    const lock = JSON.parse(lockBytes);
    const playwrightPackages = Object.fromEntries(['@playwright/test', 'playwright', 'playwright-core'].map(name => {
        const installed = require(`${name}/package.json`).version;
        assert.equal(installed, lock.packages[`node_modules/${name}`]?.version, `Unpinned Playwright package: ${name}`);
        return [name, installed];
    }));
    const browser = await chromium.launch({ args: ['--disable-background-networking', '--force-color-profile=srgb'] });
    const report = { head: manifest.head, phase: manifest.phase, browser: browser.version(), platform: process.platform,
        lockSha256, playwrightPackages, cases: [] };
    try {
        for (const configuration of plannedCases(manifest.phase, manifest.assert_incoming)) {
            report.cases.push(await scenario(browser, base, run, manifest.phase, configuration));
        }
    } finally {
        await browser.close();
        fs.writeFileSync(path.join(run, 'report.json'), JSON.stringify(report, null, 2));
    }
    return Number(report.cases.some(record => record.status !== 'pass'));
}

main().then(status => { process.exitCode = status; }).catch(error => {
    console.error(error);
    process.exitCode = 1;
});
