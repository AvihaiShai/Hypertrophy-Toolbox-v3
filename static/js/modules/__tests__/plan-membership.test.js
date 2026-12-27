import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../fetch-wrapper.js';
import { observeMembership, postPlanEdit } from '../plan-membership.js';
import { createWeekCounts } from '../week-counts.js';

vi.mock('../fetch-wrapper.js', () => ({ api: { post: vi.fn(), get: vi.fn() } }));

const subscriptions = [];
afterEach(() => {
    subscriptions.splice(0).forEach(stop => stop());
    vi.restoreAllMocks();
    api.post.mockReset();
    api.get.mockReset();
    vi.useRealTimers();
});

const starter = '/generate_starter_plan';
const overwrite = { training_days: 1, environment: 'gym', overwrite: true, persist: true };
const current = 'GYM - Full Body - Workout A';

function counted(name) {
    const counts = createWeekCounts();
    counts.beginRead()([[1, name]]);
    counts.set(name, 2);
    subscriptions.push(observeMembership(counts));
    return counts;
}

it('T57 seed 49 keeps a live count when a generated plan was not persisted', async () => {
    const counts = counted(current);
    const response = { data: { persisted: false, routines: { [current]: [] } } };
    api.post.mockResolvedValue(response);
    await expect(postPlanEdit(starter, overwrite)).resolves.toBe(response);
    expect(counts.beginRead()([[1, current]])).toBe(true);
    expect(counts.get(current)).toBe(2);
});

it('preserves the API result and notifies other observers when one throws', async () => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => {});
    subscriptions.push(observeMembership({ beginEdit() { throw Error('begin'); } }));
    subscriptions.push(observeMembership({ beginEdit: () => () => { throw Error('finish'); } }));
    const counts = counted(current);
    const saved = { data: { id: 2 } };
    const failed = { code: 'NETWORK_ERROR' };
    api.post.mockResolvedValueOnce(saved).mockRejectedValueOnce(failed);
    await expect(postPlanEdit('/add_exercise', { routine: current })).resolves.toBe(saved);
    vi.useFakeTimers();
    const removal = expect(postPlanEdit('/remove_exercise', { id: 1 })).rejects.toBe(failed);
    await vi.runAllTimersAsync();
    await removal;
    expect([...counts.rows()]).toEqual([[1, current], [2, current]]);
    expect(counts.pending).toBe(false);
    expect(log).toHaveBeenCalledTimes(4);
});

it('passes on the rows left by a removal and tells a refused edit from a lost one', async () => {
    const finish = vi.fn();
    subscriptions.push(observeMembership({ beginEdit: () => finish }));
    api.post.mockResolvedValueOnce({ data: { remaining_ids: [4, 7] } })
        .mockResolvedValueOnce({ message: 'Exercise removed successfully' })
        .mockResolvedValueOnce({ data: { id: 8, peer_ids: [4] } })
        .mockRejectedValueOnce({ code: 'VALIDATION_ERROR' })
        .mockRejectedValueOnce({ code: 'INTERNAL_ERROR' });
    await postPlanEdit('/remove_exercise', { id: 1 });
    await postPlanEdit('/remove_exercise', { id: 1 });
    await postPlanEdit('/add_exercise', { routine: current });
    await expect(postPlanEdit('/add_exercise', { routine: current })).rejects.toBeDefined();
    await expect(postPlanEdit('/add_exercise', { routine: current })).rejects.toBeDefined();
    expect(finish.mock.calls).toEqual([
        [true, undefined, [4, 7]], [true, undefined, undefined], [true, 8, [4]],
        [false, 'refused', undefined], [false, undefined, undefined],
    ]);
});

describe('a removal whose reply is lost (#905)', () => {
    const options = { showErrorToast: false, headers: { 'Content-Type': 'application/json' } };
    const saved = { ok: true, message: 'Exercise removed successfully', data: { remaining_ids: [4] }, requestId: 'req_1' };
    const receipt = (state, response = null) => ({ data: { state, response } });

    function watch() {
        const finish = vi.fn();
        subscriptions.push(observeMembership({ beginEdit: () => finish }));
        vi.useFakeTimers();
        return finish;
    }

    it.each(['NETWORK_ERROR', 'EDIT_ID_REUSED'])('settles from its receipt after %s, without a second POST', async code => {
        const finish = watch();
        api.post.mockRejectedValue({ code });
        api.get.mockResolvedValueOnce(receipt('pending')).mockResolvedValue(receipt('committed', saved));
        const removal = postPlanEdit('/remove_exercise', { id: 1 }, options);
        await vi.advanceTimersByTimeAsync(0);
        expect(finish).not.toHaveBeenCalled();
        await vi.runAllTimersAsync();
        await expect(removal).resolves.toBe(saved);
        expect(finish.mock.calls).toEqual([[true, undefined, [4]]]);
        expect(api.post).toHaveBeenCalledTimes(1);
        const [, payload, sent] = api.post.mock.calls[0];
        expect(payload).toEqual({ id: 1 });
        expect(sent).toMatchObject(options);
        expect(api.get.mock.calls[0][0]).toBe('/api/plan_edits/' + sent.headers['X-Plan-Edit-ID']);
    });

    it('stays unknown, not refused, when no receipt is found', async () => {
        const finish = watch();
        const lost = { code: 'NETWORK_ERROR' };
        api.post.mockRejectedValue(lost);
        api.get.mockResolvedValue(receipt('unknown'));
        const removal = expect(postPlanEdit('/remove_exercise', { id: 1 }, options)).rejects.toBe(lost);
        await vi.runAllTimersAsync();
        await removal;
        expect(finish.mock.calls).toEqual([[false, undefined, undefined]]);
        expect(api.post).toHaveBeenCalledTimes(1);
    });

    it('does not look up an outcome the server reported', async () => {
        watch();
        const missing = { code: 'NOT_FOUND' };
        api.post.mockRejectedValue(missing);
        await expect(postPlanEdit('/remove_exercise', { id: 1 }, options)).rejects.toBe(missing);
        expect(api.get).not.toHaveBeenCalled();
    });

    it.each(['STALE_GENERATION', 'GENERATION_UNAVAILABLE'])('records %s as a refusal without a receipt read', async code => {
        const finish = watch();
        const refusal = { code };
        api.post.mockRejectedValue(refusal);
        await expect(postPlanEdit('/remove_exercise', { id: 1 }, options)).rejects.toBe(refusal);
        expect(api.get).not.toHaveBeenCalled();
        expect(finish).toHaveBeenCalledExactlyOnceWith(false, 'refused', undefined);
    });

    it('uses a new id for every removal and none for other edits', async () => {
        api.post.mockResolvedValue({ data: {} });
        await postPlanEdit('/remove_exercise', { id: 1 }, options);
        await postPlanEdit('/remove_exercise', { id: 1 }, options);
        await postPlanEdit('/clear_workout_plan', null, options);
        const [first, second, clear] = api.post.mock.calls.map(call => call[2]);
        expect(first.headers['X-Plan-Edit-ID']).not.toBe(second.headers['X-Plan-Edit-ID']);
        expect(clear).toBe(options);
        expect(options.headers).toEqual({ 'Content-Type': 'application/json' });
    });

    it('holds a later Starter Plan until the outcome is known', async () => {
        watch();
        api.post.mockRejectedValueOnce({ code: 'NETWORK_ERROR' }).mockResolvedValue({ data: {} });
        api.get.mockResolvedValueOnce(receipt('pending')).mockResolvedValue(receipt('committed', saved));
        const removal = postPlanEdit('/remove_exercise', { id: 1 }, options);
        const generated = postPlanEdit(starter, overwrite, options);
        await vi.advanceTimersByTimeAsync(499);
        expect(api.post).toHaveBeenCalledTimes(1);
        await vi.runAllTimersAsync();
        await Promise.all([removal, generated]);
        expect(api.post).toHaveBeenCalledTimes(2);
    });
});

// A request that timed out may still be running on the server. Main kept the
// edits that depend on it waiting; they are now refused until the page reloads.
describe('an edit that timed out (#909)', () => {
    const timedOut = { code: 'NETWORK_ERROR', message: 'The app did not reply in time.', timedOut: true };
    const paused = { code: 'PLAN_EDIT_PAUSED', message: expect.stringMatching(/Reload the page/) };
    const receipt = (state, response = null) => ({ data: { state, response } });
    let edit, transport, finish;

    // The pause lasts for the page, so each case needs its own module instance.
    beforeEach(async () => {
        vi.resetModules();
        const membership = await import('../plan-membership.js');
        ({ api: transport } = await import('../fetch-wrapper.js'));
        edit = membership.postPlanEdit;
        finish = vi.fn();
        subscriptions.push(membership.observeMembership({ beginEdit: kind => (...result) => finish(kind, ...result) }));
    });

    it('never sends a Starter Plan queued behind a clear that timed out, nor a later one', async () => {
        const clear = Promise.withResolvers();
        transport.post.mockReturnValueOnce(clear.promise).mockResolvedValue({ data: { id: 9 } });
        const cleared = edit('/clear_workout_plan', null);
        const generated = edit(starter, overwrite);
        clear.reject(timedOut);
        await expect(cleared).rejects.toBe(timedOut);
        await expect(generated).rejects.toMatchObject(paused);
        await expect(edit(starter, { ...overwrite, overwrite: false })).rejects.toMatchObject(paused);
        expect(transport.post.mock.calls.map(([url]) => url)).toEqual(['/clear_workout_plan']);
        // Other edits never waited for a clear, so they still go out.
        await expect(edit('/add_exercise', { routine: current })).resolves.toEqual({ data: { id: 9 } });
        expect(finish.mock.calls).toEqual([
            ['clear', false, undefined, undefined],
            ['starter', false, 'refused', undefined], ['starter', false, 'refused', undefined],
            ['add', true, 9, undefined],
        ]);
    });

    it('never sends an edit queued behind a Starter Plan that timed out, nor any later plan edit', async () => {
        const generation = Promise.withResolvers();
        transport.post.mockReturnValueOnce(generation.promise).mockResolvedValue({ data: {} });
        const generated = edit(starter, overwrite);
        const added = edit('/add_exercise', { routine: current });
        generation.reject(timedOut);
        await expect(generated).rejects.toBe(timedOut);
        await expect(added).rejects.toMatchObject(paused);
        for (const [url, payload] of [
            ['/add_exercise', { routine: current }], ['/remove_exercise', { id: 1 }],
            ['/clear_workout_plan', null], [starter, overwrite],
        ]) await expect(edit(url, payload)).rejects.toMatchObject(paused);
        expect(transport.post.mock.calls.map(([url]) => url)).toEqual([starter]);
        expect(transport.get, 'a refused removal has no receipt to look up').not.toHaveBeenCalled();
        expect(finish).toHaveBeenCalledTimes(6);
        expect(finish.mock.calls.slice(1).every(([, ok, result]) => ok === false && result === 'refused')).toBe(true);
    });

    it.each([
        ['a clear', ['/clear_workout_plan', null], ['/add_exercise', { routine: current }]],
        ['an add', ['/add_exercise', { routine: current }], ['/clear_workout_plan', null]],
    ])('never sends the edit queued behind a Starter Plan that %s made wait', async (_, first, last) => {
        const hung = Promise.withResolvers();
        transport.post.mockReturnValueOnce(hung.promise).mockResolvedValue({ data: {} });
        const results = [edit(...first), edit(starter, overwrite), edit(...last)].map(sent => sent.catch(error => error));
        await Promise.resolve();
        expect(transport.post.mock.calls.map(([url]) => url)).toEqual([first[0]]);
        hung.reject(timedOut);
        expect(await Promise.all(results)).toEqual([timedOut, expect.objectContaining(paused), expect.objectContaining(paused)]);
        expect(transport.post.mock.calls.map(([url]) => url)).toEqual([first[0]]);
    });

    it.each([
        ['settles from its receipt', 'committed', 2],
        ['finds no receipt', 'unknown', 1],
    ])('a removal that timed out and %s decides whether a later Starter Plan is sent', async (_, state, sent) => {
        vi.useFakeTimers();
        const saved = { ok: true, data: { remaining_ids: [4] } };
        transport.post.mockRejectedValueOnce(timedOut).mockResolvedValue({ data: {} });
        transport.get.mockResolvedValue(receipt(state, state === 'committed' ? saved : null));
        const removal = edit('/remove_exercise', { id: 1 }).catch(error => error);
        const generated = edit(starter, overwrite).catch(error => error);
        await vi.runAllTimersAsync();
        expect(await removal).toBe(state === 'committed' ? saved : timedOut);
        if (state === 'committed') expect(await generated).toEqual({ data: {} });
        else expect(await generated).toMatchObject(paused);
        expect(transport.post).toHaveBeenCalledTimes(sent);
    });

    it.each([
        ['a lost reply', { code: 'NETWORK_ERROR', message: 'Failed to fetch' }],
        ['a server error', { code: 'INTERNAL_ERROR', message: 'Failed' }],
    ])('still sends the queued Starter Plan after %s, as before', async (_, failure) => {
        transport.post.mockRejectedValueOnce(failure).mockResolvedValue({ data: {} });
        const cleared = edit('/clear_workout_plan', null);
        const generated = edit(starter, overwrite);
        await expect(cleared).rejects.toBe(failure);
        await expect(generated).resolves.toEqual({ data: {} });
        expect(transport.post).toHaveBeenCalledTimes(2);
    });
});
