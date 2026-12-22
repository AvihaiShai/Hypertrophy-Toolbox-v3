// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { Tooltip } from 'bootstrap';
import { replaceSummaryRows } from '../summary-helpers.js';

afterEach(() => {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(element => {
        Tooltip.getInstance(element)?.dispose();
    });
    document.body.innerHTML = '';
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

it('replaces rows without leaving an open tip or replacing persistent instances', () => {
    vi.stubGlobal('bootstrap', { Tooltip });
    document.body.innerHTML = `
        <button data-bs-toggle="tooltip" title="Persistent">Header</button>
        <table><tbody><tr><td data-bs-toggle="tooltip" title="Old">Old</td></tr></tbody></table>`;
    const header = document.querySelector('button');
    const persistent = Tooltip.getOrCreateInstance(header, { animation: false });
    const body = document.querySelector('tbody');
    const oldCell = body.querySelector('td');
    const oldTip = Tooltip.getOrCreateInstance(oldCell, { animation: false });
    oldTip.show();
    expect(document.querySelectorAll('.tooltip.show')).toHaveLength(1);

    replaceSummaryRows(body, '<tr><td data-bs-toggle="tooltip" title="New">New</td></tr>');

    expect(Tooltip.getInstance(oldCell)).toBeNull();
    expect(document.querySelectorAll('.tooltip')).toHaveLength(0);
    expect(Tooltip.getInstance(body.querySelector('td'))).not.toBeNull();
    expect(Tooltip.getInstance(header)).toBe(persistent);
});

// #911: dispose() leaves the callback that a fade queued, and Bootstrap reports its error to the window.
it.each([
    ['fading in', []],
    ['fading out', ['mouseout']],
    ['reopened while fading out', ['mouseout', 'mouseover']],
    ['reopened and fading out again', ['mouseout', 'mouseover', 'mouseout']],
])('refreshes rows whose tip is %s without a late Bootstrap error', (_state, events) => {
    vi.useFakeTimers();
    vi.stubGlobal('bootstrap', { Tooltip });
    const errors = [];
    const onError = event => { errors.push(event.message); event.preventDefault(); };
    window.addEventListener('error', onError);
    document.body.innerHTML = `
        <button data-bs-toggle="tooltip" title="Persistent">Header</button>
        <table><tbody><tr><td data-bs-toggle="tooltip" title="Old">Old</td></tr></tbody></table>`;
    const header = document.querySelector('button');
    Tooltip.getOrCreateInstance(header).show();
    const body = document.querySelector('tbody');
    const oldCell = body.querySelector('td');
    Tooltip.getOrCreateInstance(oldCell);
    const point = (element, type) => {
        element.dispatchEvent(new MouseEvent(type, { bubbles: true, relatedTarget: document.body }));
        // Run the zero-delay show or hide. The fade needs at least 5 ms, so it stays pending.
        vi.advanceTimersByTime(1);
    };
    try {
        ['mouseover', ...events].forEach(type => point(oldCell, type));
        expect(document.querySelectorAll('.tooltip')).toHaveLength(2);

        replaceSummaryRows(body, '<tr><td data-bs-toggle="tooltip" title="New">New</td></tr>');
        vi.runAllTimers();

        expect(errors).toEqual([]);
        const tips = () => [...document.querySelectorAll('.tooltip.show')].map(tip => tip.textContent);
        expect(tips()).toEqual(['Persistent']);

        const newCell = body.querySelector('td');
        for (const [open, close] of [['mouseover', 'mouseout'], ['focusin', 'focusout']]) {
            point(newCell, open);
            vi.runAllTimers();
            expect(tips()).toEqual(['Persistent', 'New']);
            point(newCell, close);
            vi.runAllTimers();
            expect(tips()).toEqual(['Persistent']);
        }
        expect(document.querySelectorAll('.tooltip')).toHaveLength(1);
        expect(errors).toEqual([]);
    } finally {
        window.removeEventListener('error', onError);
    }
});
