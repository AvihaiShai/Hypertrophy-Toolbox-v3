import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../fetch-wrapper.js';
import { observeMembership, postPlanEdit } from '../plan-membership.js';
import { createWeekCounts } from '../week-counts.js';

vi.mock('../fetch-wrapper.js', () => ({ api: { post: vi.fn() } }));

const subscriptions = [];
afterEach(() => {
    subscriptions.splice(0).forEach(stop => stop());
    vi.restoreAllMocks();
    api.post.mockReset();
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
    await expect(postPlanEdit('/remove_exercise', { id: 1 })).rejects.toBe(failed);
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
