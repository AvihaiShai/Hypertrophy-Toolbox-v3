import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { newEditId, outcomeUnknown, recoverEdit } from '../plan-edit-receipts.js';

const h = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({ api: { get: h.get } }));

const id = 'a'.repeat(32);
const saved = { ok: true, data: { remaining_ids: [2] } };
const reply = (state, response = null) => ({ data: { state, response } });

beforeEach(() => {
    vi.useFakeTimers();
    h.get.mockReset();
});
afterEach(() => vi.useRealTimers());

async function recover() {
    const result = recoverEdit(id);
    await vi.runAllTimersAsync();
    return result;
}

it('creates distinct ids in the format the server accepts', () => {
    const ids = Array.from({ length: 50 }, newEditId);
    expect(new Set(ids).size).toBe(50);
    for (const value of ids) expect(value).toMatch(/^[0-9a-f]{32}$/);
});

it.each([
    ['NETWORK_ERROR', true], ['EDIT_ID_REUSED', true],
    ['NOT_FOUND', false], ['VALIDATION_ERROR', false], ['INTERNAL_ERROR', false],
])('treats %s as an unknown outcome: %s', (code, unknown) => {
    expect(outcomeUnknown({ code })).toBe(unknown);
});

it('returns the saved response with one silent read', async () => {
    h.get.mockResolvedValue(reply('committed', saved));
    expect(await recover()).toBe(saved);
    expect(h.get).toHaveBeenCalledExactlyOnceWith(`/api/plan_edits/${id}`, expect.objectContaining({
        cache: 'no-store', retries: 0, showErrorToast: false, showLoading: false,
        signal: expect.any(AbortSignal),
    }));
});

it('waits while the original request is still running', async () => {
    for (let i = 0; i < 10; i++) h.get.mockResolvedValueOnce(reply('pending'));
    h.get.mockResolvedValue(reply('committed', saved));
    expect(await recover()).toBe(saved);
    expect(h.get).toHaveBeenCalledTimes(11);
});

it.each([
    ['the request has not arrived yet', () => h.get.mockResolvedValueOnce(reply('unknown'))],
    ['the lookup fails', () => h.get.mockRejectedValueOnce({ code: 'NETWORK_ERROR' })],
])('tries again when %s', async (_, first) => {
    first();
    h.get.mockResolvedValue(reply('committed', saved));
    expect(await recover()).toBe(saved);
});

it.each([
    ['no receipt', () => h.get.mockResolvedValue(reply('unknown'))],
    ['an unreachable server', () => h.get.mockRejectedValue({ code: 'NETWORK_ERROR' })],
    ['a malformed answer', () => h.get.mockResolvedValue({ data: 'html' })],
    ['a committed state without a response', () => h.get.mockResolvedValue(reply('committed'))],
])('gives up after three reads on %s', async (_, answer) => {
    answer();
    expect(await recover()).toBeNull();
    expect(h.get).toHaveBeenCalledTimes(3);
});

it('gives up when the edit rolls back after running', async () => {
    h.get.mockResolvedValueOnce(reply('pending')).mockResolvedValue(reply('unknown'));
    expect(await recover()).toBeNull();
    expect(h.get).toHaveBeenCalledTimes(4);
});

it('stops waiting for an edit that never finishes', async () => {
    h.get.mockResolvedValue(reply('pending'));
    const started = Date.now();
    expect(await recover()).toBeNull();
    expect(Date.now() - started).toBe(35000);
});
