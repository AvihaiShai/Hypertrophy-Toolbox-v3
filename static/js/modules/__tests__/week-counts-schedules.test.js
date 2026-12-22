import { afterEach, expect, it, vi } from 'vitest';
import { createWeekCounts } from '../week-counts.js';
import { observeMembership, postPlanEdit } from '../plan-membership.js';

// Run the page's actual write path. The simulated network sees a request
// only when the browser sends it. The reference never sees the client queue.
// Every committed removal leaves a receipt, as routes/workout_plan.py does.
// Without receiptsKept, those of lost replies are gone, as after a restart.
const receipts = vi.hoisted(() => new Map());
let receiptsKept = true;
vi.mock('../fetch-wrapper.js', () => ({ api: {
    post: (url, payload, { send, headers }) => send(headers?.['X-Plan-Edit-ID']),
    get: async url => {
        const response = receipts.get(url.split('/').pop());
        return { data: response ? { state: 'committed', response } : { state: 'unknown', response: null } };
    },
} }));
// Retry a missing receipt at once: the simulated server has already finished.
vi.stubGlobal('setTimeout', callback => queueMicrotask(callback));

const current = 'GYM - Full Body - Workout A';
const legacy = 'A';
const targets = [current, current + '_gen1', legacy, legacy + '_gen12', 'B'];
const starter = op => op === 'overwrite' || op === 'generate';

function generate(seed) {
    let state = seed;
    const pick = n => {
        state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
        return Math.floor(state * n / 2 ** 32);
    };
    const names = [targets[seed % targets.length], targets[(seed + 1) % targets.length]];
    if (pick(2)) names.push(targets[(seed + 2) % targets.length]);
    const trace = [];
    let left = 4 + pick(9);
    while (left) {
        const size = Math.min(left, 1 + pick(4));
        const external = pick(5) === 0;
        const target = names[pick(names.length)];
        const batch = [];
        for (let i = 0; i < size; i++) {
            const name = pick(4) ? target : names[pick(names.length)];
            const op = ['add', 'add', 'remove', 'remove', 'overwrite', 'generate', 'clear'][pick(7)];
            const fail = !external && pick(12) === 0;
            const notSaved = !external && starter(op) && !fail && pick(6) === 0;
            const lost = !external && !fail && !notSaved && (op === 'remove' || starter(op)) && pick(4) === 0;
            batch.push({ name, op, external, execution: pick(999), reply: pick(999), fail, notSaved, lost });
        }
        trace.push({ batch, count: 1 + pick(7), read: pick(3) > 0, set: pick(2) === 0 });
        left -= size;
    }
    return { names, trace };
}

// One-day gym program. Overwrite also removes legacy A and both families
// of copies. Without overwrite the server uses the first free suffix.
function inFamily(name) {
    return [current, legacy].some(base => name === base ||
        (name.startsWith(base) && /^_gen[0-9]/.test(name.slice(base.length))));
}

function apply(rows, edit, retire = () => {}) {
    const { name, op, id } = edit;
    if (edit.fail || edit.notSaved) return;
    if (op === 'clear' || op === 'overwrite') {
        for (const [key, entry] of rows) {
            if (op === 'clear' || inFamily(entry)) {
                rows.delete(key);
                retire(entry);
            }
        }
    }
    if (op === 'remove') {
        rows.delete(id);
        if (![...rows.values()].includes(name)) retire(name);
    } else if (op !== 'clear') {
        rows.set(id, name);
    }
}

function commit(rows, edit, retire) {
    if (edit.op === 'add') {
        edit.peers = [...rows].filter(([, name]) => name === edit.name).map(([id]) => id);
    }
    apply(rows, edit, retire);
    if (edit.op === 'remove') {
        edit.remaining = [...rows].filter(([, name]) => name === edit.name).map(([id]) => id);
    }
}

function send(edit) {
    const { op, id, name } = edit;
    const [url, payload] = {
        add: ['/add_exercise', { routine: name }],
        remove: ['/remove_exercise', { id }],
        clear: ['/clear_workout_plan', {}],
        overwrite: ['/generate_starter_plan', { overwrite: true, persist: true, training_days: 1 }],
        generate: ['/generate_starter_plan', { overwrite: false, persist: true, training_days: 1 }],
    }[op];
    const dispatch = editId => new Promise((resolve, reject) => {
        edit.replyNow = () => {
            const removed = { ok: true, data: { remaining_ids: edit.remaining } };
            if (op === 'remove' && !edit.fail && (receiptsKept || !edit.lost)) receipts.set(editId, removed);
            // The server refuses an addition it doesn't save.
            if (edit.fail && op === 'add') reject({ code: 'VALIDATION_ERROR' });
            else if (edit.fail || edit.lost) reject({ code: 'NETWORK_ERROR' });
            else if (op === 'remove') resolve(removed);
            else if (starter(op)) resolve({ data: { routines: { [edit.name]: [] }, persisted: !edit.notSaved } });
            else resolve({ data: { id: edit.id, peer_ids: edit.peers } });
        };
    });
    return postPlanEdit(url, payload, { send: dispatch }).then(() => true, () => false);
}

async function replay({ names, trace }, stats) {
    let next = 0;
    receipts.clear();
    const model = createWeekCounts();
    const server = new Map(names.map(name => [++next, name]));
    const expected = new Map(names.map(name => [name, 2]));
    model.beginRead()(server);
    for (const name of names) model.set(name, 2);
    const uncertain = new Map();
    const unseenAdds = new Set();
    const confirmedAdds = new Set();
    // T63: another tab removed the last row this page knew in a live generation
    // and left only rows this page has not seen. Until the next read, no later
    // edit by this page can show that the routine never emptied.
    const swapped = new Set();
    let previous = new Map(server);
    let intent = new Map(server);

    function reconcile() {
        if (!model.beginRead()(server)) throw Error('final read rejected');
        if (model.pending || model.locked) throw Error('still updating');
        const actual = new Map(model.rows());
        if (actual.size !== server.size || [...server].some(([id, name]) => actual.get(id) !== name)) {
            throw Error('membership differs from server');
        }
        for (const name of new Set([...expected.keys(), ...server.values()])) {
            const count = model.get(name);
            const want = expected.get(name) ?? 0;
            if (count !== want) {
                if (count) throw Error('stale count on ' + name);
                const reason = uncertain.get(name) ?? (swapped.has(name) ? 'T63' : null);
                const survived = [...previous].some(([id, routine]) => routine === name && server.has(id));
                if (!reason || survived) throw Error('lost live count on ' + name);
                stats[reason]++;
                expected.delete(name);
            }
        }
        uncertain.clear();
        unseenAdds.clear();
        confirmedAdds.clear();
        swapped.clear();
        previous = new Map(server);
        intent = new Map(server);
    }

    function execute(edit) {
        if (edit.op === 'remove' && !server.has(edit.id)) edit.fail = true;
        if (edit.op !== 'remove') edit.id = ++next;
        if (starter(edit.op)) {
            edit.name = current;
            if (edit.notSaved) stats.notSaved++;
            if (edit.lost && edit.op === 'overwrite') stats.lostOverwrite++;
            if (edit.op === 'generate') {
                const used = new Set(server.values());
                for (let i = 1; used.has(edit.name); i++) edit.name = current + '_gen' + i;
            }
        }
        commit(server, edit);
    }

    const stop = observeMembership(model);
    try {
        for (const { batch, count, read, set } of trace) {
            const before = model.beginRead();
            const requests = batch.map(item => {
                const edit = { ...item };
                if (edit.op === 'remove') {
                    edit.id = [...server].find(([, name]) => name === edit.name)?.[0];
                }
                if (!edit.external) edit.done = send(edit);
                return edit;
            });
            const external = batch[0].external;
            const execution = [...requests].sort((a, b) => a.execution - b.execution);
            if (external) {
                execution.forEach(execute);
            } else {
                // Drain all writes before reporting a bad read or count. The
                // minimized replay must start with an empty transport queue.
                const spanning = before(server);
                const locked = requests.some(item => starter(item.op)) && model.set(names[0], count);
                const during = model.beginRead();
                let midEdit = false;
                let partial = false;
                let left = requests.length;
                while (left) {
                    const sent = execution.filter(edit => edit.replyNow);
                    if (!sent.length) throw Error('no request dispatched');
                    for (const edit of sent) {
                        execute(edit);
                        midEdit ||= model.beginRead()(server);
                    }
                    for (const edit of sent.sort((a, b) => a.reply - b.reply)) {
                        edit.replyNow();
                        delete edit.replyNow;
                        const ok = await edit.done;
                        // Only a removal can recover its lost reply.
                        const recovered = !edit.fail && edit.lost && edit.op === 'remove' && receiptsKept;
                        if (ok !== (recovered || !(edit.fail || edit.lost))) throw Error('wrong request outcome');
                        if (recovered) stats.recovered++;
                        if (--left) {
                            stats.partial++;
                            partial ||= model.beginRead()(server);
                        }
                    }
                }
                if (spanning) throw Error('accepted read spanning edit');
                if (locked) throw Error('accepted locked count');
                if (midEdit) throw Error('accepted mid-edit read');
                if (partial) throw Error('accepted partial replies');
                if (during(server)) throw Error('accepted delayed busy read');
            }
            // True lifetimes follow local intent with actual server outcomes,
            // including committed writes whose response never reached this page.
            for (const edit of external ? execution : requests) {
                if (edit.fail || edit.notSaved) continue;
                if (edit.op === 'remove' && edit.external && previous.has(edit.id)) {
                    uncertain.set(edit.name, 'external');
                }
                if (edit.op === 'remove' && edit.lost && !receiptsKept) uncertain.set(edit.name, 'unrecovered');
                if (edit.external && edit.op === 'add') unseenAdds.add(edit.id);
                if (!edit.external && edit.op === 'add') confirmedAdds.add(edit.id);
                apply(intent, edit, name => expected.delete(name));
                if (edit.external && edit.op === 'remove' && confirmedAdds.has(edit.id)) {
                    const left = [...intent].filter(([, name]) => name === edit.name);
                    if (left.length && left.every(([id]) => unseenAdds.has(id))) swapped.add(edit.name);
                }
            }
            if (read) {
                reconcile();
                const name = batch[0].name;
                if (set && [...server.values()].includes(name)) {
                    if (!model.set(name, count)) throw Error('count remains locked');
                    expected.set(name, count);
                }
            }
        }
        reconcile();
    } finally {
        stop();
    }
}

afterEach(() => { receiptsKept = true; });

// T51 (original seed 213) and the copy, legacy and lost-reply variants.
// The server attempts remove → overwrite → add, replying to the remove last.
for (const [test, name, lost] of [
    ['T51', current, false], ['T53', current + '_gen1', false], ['T54', legacy, false],
    ['T55', 'A_gen12', false], ['T56', current, true],
]) {
    it(`${test} orders an overwrite racing a replacement in ${name} (lost reply: ${lost})`, async () => {
        await replay({ names: [name], trace: [
            { batch: [
                { name, op: 'add', execution: 3, reply: 2 },
                { name, op: 'overwrite', execution: 2, reply: 1, lost },
                { name, op: 'remove', execution: 1, reply: 3 },
            ] },
            { batch: [{ name, op: 'add' }], read: true },
        ] }, {});
    });
}

it('T58 seed 370 keeps the original copy distinct when generation races its removal', async () => {
    const name = current + '_gen1';
    await replay({ names: [current, name], trace: [{ batch: [
        { name, op: 'generate', execution: 2, reply: 1 },
        { name, op: 'remove', execution: 1, reply: 2 },
    ] }] }, {});
});

it('T62 seed 17823 generation without overwrite cannot separate overlapping replacements', async () => {
    const name = 'B';
    await replay({ names: [name], trace: [
        { batch: [{ name, op: 'add' }] },
        { batch: [
            { name, op: 'remove' }, { name, op: 'add' },
            { name, op: 'generate' }, { name, op: 'add' },
        ] },
        { batch: [{ name, op: 'remove' }] },
        { batch: [{ name, op: 'remove', external: true }] },
    ] }, {});
});

it('T63 only excuses a continuous external replacement of all confirmed rows', async () => {
    const name = 'B';
    for (const order of ['continuous', 'recreated', 'survivor']) {
        const stats = { T63: 0 };
        const local = [{ name, op: 'add' }, { name, op: 'remove' }];
        if (order === 'survivor') local.unshift({ name, op: 'add' });
        await replay({ names: [name], trace: [
            { batch: local },
            { batch: [
                { name, op: 'add', external: true, execution: order === 'recreated' ? 3 : 1 },
                { name, op: 'remove', external: true, execution: 2 },
            ] },
        ] }, stats);
        expect(stats.T63, order).toBe(order === 'continuous' ? 1 : 0);
    }
});

// Another tab swaps this page's only replacement for its own row, then this page
// adds again. That addition overlaps only rows this page has never seen, so it
// cannot show whether the routine emptied. A lost reply changes nothing here:
// before #905 its own exception hid this seed.
it.each([
    [false, false], [true, false], [false, true], [true, true],
])('T63 seed 49993 later local edits cannot vouch for the swap (lost reply: %s, removes the swapped row: %s)', async (lost, removes) => {
    const name = 'A_gen12';
    const stats = { T63: 0, recovered: 0 };
    await replay({ names: [name], trace: [
        { batch: [{ name, op: 'add', execution: 1 }, { name, op: 'remove', execution: 2, lost }] },
        { batch: [
            { name, op: 'add', external: true, execution: 1 },
            { name, op: 'remove', external: true, execution: 2 },
        ] },
        { batch: [{ name, op: 'add', execution: 1 }, ...(removes ? [{ name, op: 'remove', execution: 2 }] : [])], read: true },
    ] }, stats);
    expect(stats).toMatchObject({ T63: 1, recovered: lost ? 1 : 0 });
});

// Both edits are in flight in tab 1. Tab 2 can commit a write between
// their server executions, even when tab 1 started the addition first.
for (const order of ['continuous', 'recreated', 'overwritten']) {
    it.each([true, false])(`T64 ${order} during a delayed removal, add started first: %s`, async addFirst => {
        const server = new Map([[1, current], [2, 'B']]);
        const model = createWeekCounts();
        model.beginRead()(server);
        model.set(current, 2);
        model.set('B', 1);
        const stop = observeMembership(model);
        try {
            const curl = { name: current, op: 'add', id: 3 };
            const saved = send(curl);
            commit(server, curl);
            curl.replyNow();
            expect(await saved).toBe(true);

            const original = { name: current, op: 'remove', id: 1 };
            const pull = { name: current, op: 'add', id: order === 'overwritten' ? 5 : 4 };
            const other = order === 'overwritten'
                ? { name: current, op: 'overwrite', id: 4 }
                : { name: current, op: 'remove', id: 3 };
            const done = (addFirst ? [pull, original] : [original, pull]).map(send);
            let retired = false;
            for (const edit of [original, ...(order === 'continuous' ? [pull, other] : [other, pull])]) {
                commit(server, edit, () => { retired = true; });
            }
            pull.replyNow();
            original.replyNow();
            expect(await Promise.all(done)).toEqual([true, true]);
            expect(retired).toBe(order !== 'continuous');
            expect(model.beginRead()(server)).toBe(true);
            expect(model.get(current)).toBe(retired ? 0 : 2);
            expect(model.get('B')).toBe(1);
        } finally {
            stop();
        }
    });
}

// #905: the reply to a committed removal never arrives. Combined with #912, the
// receipt also has to say whether another tab's row was there at the delete.
it.each([
    ['T69 this tab added a row before the removal', 'local', 2],
    ['T69 this tab added a row after its last removal', 'recreated', 0],
    ['T70 another tab added a row before the removal', 'before', 2],
    ['T70 another tab added a row after the removal', 'after', 0],
])('%s: a lost reply settles as if it had arrived', async (_, order, want) => {
    for (const lost of [false, true]) {
        receipts.clear();
        const server = new Map([[1, current], [2, 'B']]);
        const model = createWeekCounts();
        model.beginRead()(server);
        model.set(current, 2);
        model.set('B', 1);
        const stop = observeMembership(model);
        try {
            const add = async external => {
                const edit = { name: current, op: 'add', id: 3 };
                const done = external || send(edit);
                commit(server, edit);
                if (!external) edit.replyNow();
                expect(await done).toBe(true);
            };
            if (order === 'local') await add(false);
            if (order === 'before') await add(true);
            const removal = { name: current, op: 'remove', id: 1, lost };
            const done = send(removal);
            commit(server, removal);
            if (order === 'after') await add(true);
            removal.replyNow();
            expect(await done).toBe(true);
            if (order === 'recreated') await add(false);
            expect(model.beginRead()(server)).toBe(true);
            expect(model.get(current), `lost ${lost}`).toBe(want);
            expect(model.get('B')).toBe(1);
        } finally {
            stop();
        }
    }
});

// Another tab empties the routine between this page's two removals. A receipt
// that arrives late must not carry the count across that gap.
it.each([[false, true], [true, true], [true, false]])(
    'T71 a routine emptied between two removals starts at 0 (lost reply: %s, receipt kept: %s)', async (lost, kept) => {
        receiptsKept = kept;
        receipts.clear();
        const server = new Map([[1, current]]);
        const model = createWeekCounts();
        model.beginRead()(server);
        model.set(current, 2);
        const stop = observeMembership(model);
        const other = (op, id) => commit(server, { name: current, op, id });
        try {
            const added = { name: current, op: 'add', id: 3 };
            const first = { name: current, op: 'remove', id: 1, lost };
            const last = { name: current, op: 'remove', id: 3 };
            const adding = send(added), removing = send(first);
            other('add', 2);
            commit(server, first);
            other('remove', 2);
            expect(server.size).toBe(0);
            commit(server, added);
            added.replyNow();
            await adding;
            other('add', 4);
            const removingLast = send(last);
            commit(server, last);
            last.replyNow();
            await removingLast;
            first.replyNow();
            expect(await removing).toBe(!lost || kept);
            expect(model.beginRead()(server)).toBe(true);
            expect([...model.rows()]).toEqual([[4, current]]);
            expect(model.get(current)).toBe(0);
        } finally {
            stop();
        }
    });

// Without receipts, a lost removal may reset a live count but never keep a stale
// one. That excuse also covers seed 49993.
it.each([
    ['checks safety, liveness and convergence across deterministic schedules', true, [18476, 32616, 48117, 49993]],
    ['checks the same schedules when no lost removal can be recovered', false, [18476, 32616, 48117]],
])('%s', async (_, kept, knownT63) => {
    receiptsKept = kept;
    const stats = { external: 0, [kept ? 'recovered' : 'unrecovered']: 0, T63: 0, lostOverwrite: 0, notSaved: 0, partial: 0 };
    const t63Seeds = [];
    const total = process.env.WEEK_QUICK === '1' ? 2000 : 50000;
    for (let seed = 1; seed <= total; seed++) {
        const scenario = generate(seed);
        try {
            const prior = stats.T63;
            await replay(scenario, stats);
            if (stats.T63 > prior) t63Seeds.push(seed);
        } catch (error) {
            for (const step of [...scenario.trace].reverse()) {
                for (const edit of [...step.batch].reverse()) {
                    const shorter = scenario.trace.map(item => ({
                        ...item, batch: item.batch.filter(op => op !== edit),
                    })).filter(item => item.batch.length);
                    try {
                        await replay({ ...scenario, trace: shorter }, { ...stats });
                    } catch (candidate) {
                        if (candidate.message === error.message) scenario.trace = shorter;
                    }
                }
            }
            throw Error(`seed ${seed}: ${error.message} ${JSON.stringify(scenario)}`);
        }
    }
    if (process.env.WEEK_REPORT === '1') console.info(total, stats);
    const { T63, ...coverage } = stats;
    expect(t63Seeds).toEqual(knownT63.filter(seed => seed <= total));
    expect(T63).toBe(t63Seeds.length);
    for (const hits of Object.values(coverage)) expect(hits).toBeGreaterThan(0);
}, 30000);
