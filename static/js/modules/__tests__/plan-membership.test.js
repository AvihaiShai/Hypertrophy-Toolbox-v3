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
