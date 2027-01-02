// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../summary.js', () => ({ fetchWeeklySummary: vi.fn(), fetchSessionSummary: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({ api: { post: vi.fn() } }));

// templates/workout_log.html. Include every cell moved by placeRecordCells.
function record(id, rir, rpe, { planned = '30', weight = '', assisted = false } = {}) {
    const metrics = ['min_reps', 'max_reps', 'rir', 'rpe', 'weight'];
    const target = { max_reps: '10', rir: '1', rpe: '7.0', weight: planned };
    const scored = { rir, rpe, weight };
    return `<tr class="ui-record-card" data-log-id="${id}" data-main-rpe="${rpe !== ''}" data-assisted-bodyweight="${assisted}">
        <td data-key="number"><button class="log-details" aria-expanded="false">Details</button></td>
        <td data-key="routine">A</td>
        <td data-key="exercise"><div class="log-exercise"><span class="exercise-name">Curl ${id}</span>
            <button class="log-play-video-btn"></button></div></td>
        ${['sets', ...metrics].map(key => `<td data-key="planned_${key}" data-sort-value="${target[key] ?? ''}">
            ${key === 'sets' ? `<span class="log-prescription">3 sets · <span data-prescribed-kg="${planned}">${planned} kg</span></span>` : ''}
            <span data-field="planned_${key}">${target[key] ?? '--'}</span></td>`).join('')}
        ${metrics.map(key => `<td class="editable scored-cell" data-key="scored_${key}" data-field="scored_${key}"
            data-label="Logged ${key}" ${key in scored ? `data-sort-value="${scored[key]}"` : ''}>
            <span class="log-field-label">${key}</span>
            <div class="scored-value-container">
            <input type="number" class="ui-field-input editable-input number-input" min="0"
                aria-label="Logged ${key} for Curl ${id}" value="${scored[key] ?? ''}" style="display: none;"
                ${key === 'weight' ? 'data-measurement="weight" step="0.5" max="1000"' : key in scored ? 'step="1" max="10"' : ''}>
            <button class="ui-field log-trigger"><span class="visually-hidden">Edit logged ${key} for Curl ${id} </span>
                <span class="editable-text">${scored[key] || '--'}</span></button></div></td>`).join('')}
        <td data-key="last_progression_date"></td><td data-key="status"><span class="badge ui-badge"></span></td>
        <td data-key="actions"></td></tr>`;
}

let log, media, listeners;
const row = (id = 11) => document.querySelector(`tr[data-log-id="${id}"]`);
const cell = (key, id) => row(id).querySelector(`[data-field="scored_${key}"]`);
const text = (key, id) => cell(key, id).querySelector('.editable-text').textContent;
const input = (key, id) => cell(key, id).querySelector('input');
const trigger = (key, id) => cell(key, id).querySelector('.log-trigger');
const keypress = (editor, key) => editor.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
const settle = () => vi.advanceTimersByTimeAsync(0);

function edit(key, value, id) {
    trigger(key, id).click();
    const editor = input(key, id);
    expect(document.activeElement).toBe(editor);
    if (value !== undefined) {
        editor.value = value;
        editor.dispatchEvent(new Event('input', { bubbles: true }));
    }
    return editor;
}

function checkPair(rir, rpe, id) {
    for (const [key, value] of Object.entries({ rir, rpe })) {
        expect(text(key, id)).toBe(value || '--');
        expect(input(key, id).value).toBe(value);
        expect(cell(key, id).dataset.sortValue).toBe(value);
    }
}

function checkWrite(scored_rir, scored_rpe) {
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith('/update_workout_log', {
        id: '11', updates: { scored_rir, scored_rpe }
    }, expect.objectContaining({ showErrorToast: false }));
}

beforeEach(async () => {
    vi.resetModules();
    vi.useFakeTimers();
    sessionStorage.clear();
    localStorage.clear();
    api.post.mockReset().mockResolvedValue({ ok: true, status: 'success', data: { calibration: { status: 'off' } } });
    showToast.mockClear();
    document.body.innerHTML = `<div class="workout-log-page"><div class="progression-legend"></div>
        <button id="import-from-plan-btn">Import Current Workout Plan</button>
        <table class="workout-log-table"><thead><tr><th><button data-sort-field="scored_rpe">RPE<i></i></button></th></tr></thead>
            <tbody>${record(11, '', '')}${record(22, '1', '7.0')}${record(33, '', '8.5')}
                ${record(41, '1', '7.0', { planned: '0.0', weight: '30.0', assisted: true })}
                ${record(42, '1', '7.0', { planned: '0.0', weight: '0.0', assisted: true })}
                ${record(43, '1', '7.0', { planned: '20.0', weight: '30.0', assisted: true })}
                ${record(44, '1', '7.0', { planned: '0.0', weight: '30.0' })}</tbody>
        </table></div>`;
    media = { matches: false, addEventListener: vi.fn() };
    vi.stubGlobal('matchMedia', () => media);
    vi.stubGlobal('ResizeObserver', class { observe() {} });
    vi.spyOn(Element.prototype, 'getClientRects').mockReturnValue([{}]);
    Object.defineProperty(document, 'fonts', { configurable: true, value: { status: 'loaded', ready: Promise.resolve() } });
    listeners = new AbortController();
    const register = document.addEventListener.bind(document);
    vi.spyOn(document, 'addEventListener').mockImplementation((name, listener, options) =>
        register(name, listener, { ...(typeof options === 'boolean' ? { capture: options } : options), signal: listeners.signal }));
    log = await import('../workout-log.js');
    (await import('../ui-handlers.js')).initializeUIHandlers();
    log.initializeWorkoutLog();
});

afterEach(() => {
    listeners.abort();
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    delete document.fonts;
});

describe('unconfirmed Workout Log saves', () => {
    it('asks the user to check the log after a score edit loses its reply', async () => {
        api.post.mockRejectedValueOnce({ code: 'NETWORK_ERROR' });
        await log.updateScoredValue('11', 'scored_min_reps', 8);
        expect(api.post).toHaveBeenCalledExactlyOnceWith('/update_workout_log',
            { id: '11', updates: { scored_min_reps: 8 } }, expect.objectContaining({ showErrorToast: false }));
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error',
            'Could not confirm whether the value was saved. Reload the log to check.');
    });

    it('asks the user to check the log after a progression date edit loses its reply', async () => {
        const date = row().querySelector('[data-key="last_progression_date"]');
        date.className = 'editable date-editable';
        date.dataset.sortValue = '2026-03-01';
        date.innerHTML = `<input type="date" class="ui-field-input editable-input date-input" data-log-id="11"
            min="2020-01-01" max="2099-12-31" value="2026-03-02">`;
        const target = date.querySelector('input');
        api.post.mockRejectedValueOnce({ code: 'NETWORK_ERROR' });
        await log.handleDateChange({ target });
        expect(api.post).toHaveBeenCalledExactlyOnceWith('/update_progression_date',
            { id: '11', date: '2026-03-02' }, expect.objectContaining({ showErrorToast: false }));
        expect(target.readOnly).toBe(false);
        expect(target.value).toBe('2026-03-01');
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error',
            'Could not confirm whether the progression date was saved. Reload the log to check.');
    });
});

// Rows 41 and 42: an assisted machine planned at 0. 43: the same with a planned
// weight. 44: an ordinary exercise planned at 0.
describe('a planned 0 on an assisted machine (#1080)', () => {
    const planned = id => row(id).querySelector('[data-field="planned_weight"]');
    const line = id => row(id).querySelector('[data-prescribed-kg]');
    const mark = id => cell('weight', id).querySelector('.progression-indicator')?.title;

    function show(system) {
        document.documentElement.dataset.measurementSystem = system;
        document.dispatchEvent(new Event('measurements:changed'));
    }

    afterEach(() => { delete document.documentElement.dataset.measurementSystem; });

    it('reads "Choose assistance" without a unit or a comparison, in both systems', () => {
        for (const system of ['metric', 'imperial', 'metric']) {
            show(system);
            for (const id of [41, 42]) {
                expect([planned(id).textContent, line(id).textContent]).toEqual(['Choose assistance', 'Choose assistance']);
                expect(mark(id)).toBeUndefined();
                expect(planned(id).closest('td').dataset.sortValue).toBe('0.0');
                expect(line(id).dataset.prescribedKg).toBe('0.0');
            }
        }
    });

    it('keeps the number and the comparison for a planned weight and for an ordinary exercise at 0', () => {
        expect([planned(43).textContent, line(43).textContent, mark(43)])
            .toEqual(['20.0', '20.0 kg', 'Assistance increased (+10.0kg assistance)']);
        expect([planned(44).textContent, line(44).textContent, mark(44)])
            .toEqual(['0.0', '0.0 kg', 'Weight increased! (+30.0kg)']);
        show('imperial');
        expect([planned(44).textContent, line(44).textContent, mark(44)])
            .toEqual(['0', '0 lb', 'Weight increased! (+66.14lb)']);
    });

    it('adds no comparison when help is logged, and reps still count as progress', async () => {
        edit('weight', '35', 41).blur();
        await settle();
        expect(api.post).toHaveBeenCalledTimes(1);
        expect(Number(api.post.mock.calls[0][1].updates.scored_weight)).toBe(35);
        expect(text('weight', 41)).toBe('35');
        expect(mark(41)).toBeUndefined();
        expect(row(41).querySelector('.badge').textContent).toBe('Pending');

        edit('max_reps', '11', 41).blur();
        await settle();
        expect(row(41).querySelector('.badge').textContent).toBe('Achieved');
    });
});

describe('logged effort', () => {
    for (const key of ['rir', 'rpe']) {
        const other = key === 'rir' ? 'rpe' : 'rir';
        it.each(Array.from({ length: 11 }, (_, n) => n))(`previews and saves ${key} %i once`, async value => {
            const editor = edit(key, value);
            expect(text(other)).toBe(String(10 - value));
            expect(document.activeElement).toBe(editor);
            expect(api.post).not.toHaveBeenCalled();
            keypress(editor, 'Enter');
            editor.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
            await settle();
            const rir = key === 'rir' ? value : 10 - value;
            checkWrite(rir, 10 - rir);
            checkPair(String(rir), String(10 - rir));
            checkPair('1', '7.0', 22);
            expect(row().dataset.mainRpe).toBe('true');
            expect(trigger(key)).toBe(document.activeElement);
            expect(showToast).toHaveBeenCalledTimes(1);
            expect(showToast).toHaveBeenCalledWith('info', expect.stringContaining('calibration'));
        });

        it(`clears both scores from ${key} on blur and returns RPE to Details`, async () => {
            keypress(edit('rir', 1), 'Enter');
            await settle();
            api.post.mockClear();
            edit(key, '').blur();
            await settle();
            checkWrite(null, null);
            checkPair('', '');
            expect(row().querySelector('.progression-indicator')).toBeNull();
            expect(row().querySelector('.badge').textContent).toBe('Pending');
            expect(row().dataset.mainRpe).toBe('false');
        });
    }

    it('compares each score to its own historical target and ignores a numeric no-op', async () => {
        row().querySelector('.log-details').click();
        const draft = edit('rir', '1');
        expect(trigger('rir').querySelector('i')?.title).toBe('Met target RIR');
        expect(trigger('rpe').querySelector('i')?.title).toBe('Higher effort! (+2.0)');
        expect(row().querySelector('.badge').textContent).toBe('Achieved');
        draft.blur();
        await settle();
        expect(trigger('rir').querySelector('i')?.title).toBe('Met target RIR');
        expect(trigger('rpe').querySelector('i')?.title).toBe('Higher effort! (+2.0)');
        expect(row().querySelector('.badge').textContent).toBe('Achieved');
        expect(row().querySelector('.log-details').getAttribute('aria-expanded')).toBe('true');
        expect(row().querySelector('[data-field="planned_rpe"]').textContent).toBe('7.0');
        edit('rpe', '9.0').blur();
        await settle();
        checkWrite(1, 9);
    });

    it('keeps untouched history but deliberate same-value re-entry replaces the pair', async () => {
        edit('rir', undefined, 22).blur();
        edit('rpe', undefined, 33).blur();
        await settle();
        checkPair('', '8.5', 33);
        checkPair('1', '7.0', 22);
        expect(api.post).not.toHaveBeenCalled();
        edit('rir', '1', 22).blur();
        await settle();
        expect(api.post).toHaveBeenCalledTimes(1);
        checkPair('1', '9', 22);
    });

    it.each(['typing', 'spinner'])('Escape restores historical effort after %s', async method => {
        const editor = edit('rir', method === 'typing' ? 2 : undefined, 22);
        if (method === 'spinner') cell('rir', 22).querySelector('.number-spinner-plus').click();
        expect(text('rpe', 22)).toBe('8');
        expect(document.activeElement).toBe(editor);
        keypress(editor, 'Escape');
        await settle();
        checkPair('1', '7.0', 22);
        expect(api.post).not.toHaveBeenCalled();
    });

    it.each(['8.5', '8.0000000000000001', '-1', '11', 'badInput'])('rejects %s without clearing or clamping', async value => {
        const editor = edit('rpe', '9', 22);
        if (value === 'badInput') Object.defineProperty(editor, 'validity', { value: { badInput: true }, configurable: true });
        editor.value = value;
        editor.dispatchEvent(new Event('input', { bubbles: true }));
        // A sanitized empty field on blur still represents a bad last keystroke.
        if (value === 'badInput') delete editor.validity;
        editor.blur();
        await settle();
        expect(api.post).not.toHaveBeenCalled();
        expect(showToast).toHaveBeenCalledWith('warning', expect.stringMatching(/whole number/i));
        checkPair('1', '7.0', 22);
    });

    it('handles companion activation before focus leaves the first draft', async () => {
        edit('rir', '1');
        trigger('rpe').click();
        expect(input('rpe').closest('.number-input-wrapper').hidden).toBe(true);
        await settle();
        checkWrite(1, 9);
        checkPair('1', '9');
    });

    it.each(['success', 'rejection', 'lost reply', 'error envelope', 'empty response', 'empty 204', 'HTML reply'])('locks a row until %s, then accepts another save', async outcome => {
        let resolve, reject;
        api.post.mockReturnValueOnce(new Promise((done, fail) => { resolve = done; reject = fail; }));
        keypress(edit('rir', 0), 'Enter');
        expect([text('rir'), text('rpe')]).toEqual(['0', '10']);
        expect(cell('rir').dataset.sortValue).toBe('');
        for (const key of ['rir', 'rpe']) {
            expect(input(key).disabled).toBe(true);
            expect(trigger(key).getAttribute('aria-busy')).toBe('true');
            expect(trigger(key).getAttribute('aria-disabled')).toBe('true');
            trigger(key).click();
            cell(key).querySelector('.number-spinner-plus').click();
            expect(input(key).closest('.number-input-wrapper').hidden).toBe(true);
            await log.updateScoredValue(11, 'scored_' + key, 4);
        }
        await log.importFromWorkoutPlan();
        checkWrite(0, 10);
        expect(showToast).toHaveBeenCalledWith('warning', expect.stringMatching(/saving|save/i));
        showToast.mockClear();
        const draft = edit('rpe', '8', 22);
        if (outcome === 'success') resolve({ ok: true, status: 'success' });
        else if (outcome === 'empty 204') resolve({ ok: true, data: '' });
        else if (outcome === 'HTML reply') resolve({ ok: true, data: '<html></html>' });
        else if (outcome === 'error envelope') resolve({ ok: false, error: { message: 'Rejected' } });
        else if (outcome === 'empty response') resolve(null);
        else reject({ code: outcome === 'lost reply' ? 'NETWORK_ERROR' : 'VALIDATION_ERROR', message: 'Rejected' });
        await settle();
        for (const key of ['rir', 'rpe']) {
            expect(input(key).disabled).toBe(false);
            expect(trigger(key).hasAttribute('aria-busy')).toBe(false);
            expect(trigger(key).hasAttribute('aria-disabled')).toBe(false);
        }
        expect(showToast).toHaveBeenCalledTimes(1);
        if (outcome === 'success') checkPair('0', '10');
        else {
            checkPair('', '');
            expect(row().querySelector('.progression-indicator')).toBeNull();
            expect(row().querySelector('.badge').textContent).toBe('Pending');
            expect(row().dataset.mainRpe).toBe('false');
            if (['lost reply', 'empty response', 'empty 204', 'HTML reply'].includes(outcome)) expect(showToast.mock.calls[0][1]).toMatch(/confirm|uncertain/i);
        }
        expect(document.activeElement).toBe(draft);
        expect(draft.value).toBe('8');
        expect(text('rir', 22)).toBe('2');
        keypress(draft, 'Escape');
        api.post.mockClear();
        edit('rpe', '8').blur();
        await settle();
        checkWrite(2, 8);
        checkPair('2', '8');
    });
});
