import { describe, expect, it } from 'vitest';
import { createWeekCounts } from '../week-counts.js';

// Reads supply row IDs and entry names directly to the membership model.
const A = 'Workout A';
const B = 'Workout B';
const pairs = ids => ids.map(id => [id, A]);

function fixture(ids = [1], count = 2) {
    const model = createWeekCounts();
    const read = (...next) => model.beginRead()(pairs(next));
    read(...ids);
    model.set(A, count);
    const startAdd = () => model.beginEdit('add', A);
    const startRemove = id => model.beginEdit('remove', id);
    const add = (id, peers) => startAdd()(true, id, peers);
    const remove = id => startRemove(id)(true);
    const clear = () => model.beginEdit('clear')(true);
    const generate = () => model.beginEdit('starter')(true);
    const check = expected => expect(model.get(A)).toBe(expected);
    return { model, read, add, remove, startAdd, startRemove, clear, generate, check };
}

describe('Week preview membership transitions (#885)', () => {
    it('T1 adds to an existing routine', () => {
        const { add, read, check } = fixture();
        add(2); read(1, 2); check(2);
    });
    it('T2 removes one of several rows', () => {
        const { remove, check } = fixture([1, 2]);
        remove(2); check(2);
    });
    it('T3 forgets the last row immediately', () => {
        const { remove, check } = fixture();
        remove(1); check(0);
    });
    it('T4 starts over after last remove and re-add', () => {
        const { remove, add, check } = fixture();
        remove(1); add(2); check(0);
    });
    it('T5 keeps a replacement added before the removal', () => {
        const { add, remove, read, check } = fixture();
        add(2); remove(1); read(2); check(2);
    });
    it('T6 buffers a remove behind an earlier add', () => {
        const { startAdd, remove, read, check } = fixture();
        const finish = startAdd();
        remove(1); check(2); finish(true, 2); read(2); check(2);
    });
    it('T7 skips a failed add and releases the removal', () => {
        const { startAdd, remove, check } = fixture();
        const finish = startAdd();
        remove(1); finish(false); check(0);
    });
    it('T8 removes before adding even when replies are reversed', () => {
        const { startRemove, add, read, check } = fixture();
        const finish = startRemove(1);
        add(2); finish(true); read(2); check(0);
    });
    it('T9 does not subtract a delayed delete twice', () => {
        const { startRemove, read, check } = fixture([1, 2]);
        const finish = startRemove(2);
        expect(read(1)).toBe(false);
        finish(true); read(1); check(2);
    });
    it('T10 counts both deletions even if an empty table arrives first', () => {
        const { remove, startRemove, read, add, check } = fixture([1, 2]);
        const finish = startRemove(1);
        remove(2); expect(read()).toBe(false);
        finish(true); add(3); read(3); check(0);
    });
    it('T11 regenerates while closed', () => {
        const { generate, read, check } = fixture();
        generate(); read(2); generate(); read(3); check(0);
    });
    it('T12 preserves originals and starts copies at zero', () => {
        const { generate, model, check } = fixture();
        generate(); model.beginRead()([[1, A], [2, B]]);
        check(2); expect(model.get(B)).toBe(0);
    });
    it('T13 rejects a pre-clear read', () => {
        const { model, clear, check } = fixture();
        const old = model.beginRead();
        clear(); expect(old(pairs([1]))).toBe(false); check(0);
    });
    it('T14 clears all routines before re-adding', () => {
        const { clear, model, add, check } = fixture();
        model.beginRead()([[1, A], [2, B]]);
        model.set(B, 1); clear(); add(3); check(0);
        expect(model.get(B)).toBe(0);
    });
    it('T15 preserves the count when a read returns the same row ID', () => {
        const { read, check } = fixture();
        read(1); check(2);
    });
    it('T16 ignores row order and non-membership edits', () => {
        const { read, check } = fixture([1, 2]);
        read(2, 1); check(2);
    });
    it('T17 skips a read superseded by another source', () => {
        const { model, read, check } = fixture();
        const old = model.beginRead();
        read(1); expect(old([])).toBe(false); check(2);
    });
    it('T18 ignores duplicate settlement', () => {
        const { startRemove, read, check } = fixture([1, 2]);
        const finish = startRemove(2);
        finish(true); finish(true); read(1); check(2);
    });
    it('T19 retains state when a read is abandoned', () => {
        const { model, read, check } = fixture();
        model.beginRead(); check(2); read(1); check(2);
    });
    it('T20 repeated reads preserve a surviving addition', () => {
        const { add, remove, read, check } = fixture();
        add(2); read(1, 2); remove(1); read(2); read(2); check(2);
    });
    it('T21 drains rapid edits in intent order', () => {
        const { startAdd, remove, add, read, check } = fixture();
        const finish = startAdd();
        remove(1); add(3, [2]); remove(2); finish(true, 2, [1]); read(3); check(2);
    });
    it('T22 retains a confirmed addition ahead of table refresh', () => {
        const { add, model, remove, read, check } = fixture();
        add(2); const stale = model.beginRead();
        remove(1); expect(stale(pairs([1, 2]))).toBe(false); read(2); check(2);
    });
    it('T23 retires only the routine removed while closed', () => {
        const { model, remove, check } = fixture();
        model.beginRead()([[1, A], [2, B]]); model.set(B, 3);
        remove(2); model.beginEdit('add', B)(true, 3);
        model.beginRead()([[1, A], [3, B]]);
        check(2); expect(model.get(B)).toBe(0);
    });
    it('T24 clear waits for an earlier edit and invalidates its read', () => {
        const { startAdd, clear, model, check } = fixture();
        const finish = startAdd();
        const old = model.beginRead();
        clear(); finish(true, 2); expect(old(pairs([1, 2]))).toBe(false); check(0);
    });
    it('T25 C1 ignores a replacement read during pending add', () => {
        const { startAdd, remove, read, check } = fixture();
        const finish = startAdd();
        remove(1); expect(read(2)).toBe(false); finish(true, 2); read(2); check(2);
    });
    it('T26 C2 rejects reads spanning a complete edit batch', () => {
        const { model, add, remove, check } = fixture();
        const before = model.beginRead();
        add(2); remove(1); expect(before([])).toBe(false); check(2);
    });
    it('T27 C3 last removal wins even if server adds first', () => {
        const { startRemove, add, read, check } = fixture();
        const finish = startRemove(1);
        add(2); finish(true); read(2); check(0);
    });
    it('T28 C4 a surviving concurrent add after clear starts at zero', () => {
        const { startAdd, clear, read, check } = fixture();
        const finish = startAdd();
        clear(); finish(true, 2); read(2); check(0);
    });
    it('T29 C5 duplicate add uses the real outcome', () => {
        for (const ok of [false, true]) {
            const { startAdd, remove, check } = fixture();
            const finish = startAdd();
            remove(1); finish(ok, 2); check(ok ? 2 : 0);
        }
    });
    it('T30 C6 reconciles a lost response when a prior row survives', () => {
        const { startRemove, read, check } = fixture([1, 2]);
        startRemove(2)(false); read(1); check(2);
    });
    it('T31 C7 rejects a stale input on a retired routine', () => {
        const { model, remove, check } = fixture();
        remove(1); expect(model.set(A, 5)).toBe(false); check(0);
    });
    it('T32 C8 accepts reads in increasing start order', () => {
        const { model, check } = fixture();
        const first = model.beginRead(), next = model.beginRead();
        expect(first(pairs([1]))).toBe(true);
        expect(next(pairs([2]))).toBe(true); check(0);
    });
    it('T33 C9 changes counts during ordinary edits', () => {
        const { model, startAdd, read, check } = fixture();
        const finish = startAdd();
        expect(model.set(A, 4)).toBe(true); finish(true, 2); read(1, 2); check(4);
    });
    it('T34 C10 admits a recovery read after failure', () => {
        const { startAdd, read, check } = fixture();
        const finish = startAdd();
        expect(read(1)).toBe(false); finish(false);
        expect(read(1)).toBe(true); check(2);
    });
    it('T35 another tab recreates the routine', () => {
        const { read, check } = fixture();
        read(2); check(0);
    });
    it('T36 conservatively resets after external row replacement', () => {
        const { read, check } = fixture([1, 2]);
        read(3, 4); check(0);
    });
    it('T37 a new routine remains unselected', () => {
        const { read, add, check } = fixture([], 0);
        add(2); read(2); check(0);
    });
    it('T38 C11 overwrite then add before reconciliation', () => {
        const { generate, add, read, check } = fixture();
        generate(); add(3); read(2, 3); check(0);
    });
    it('T39 generate without overwrite then add', () => {
        const { generate, add, read, check } = fixture();
        generate(); add(3); read(1, 3); check(2);
    });
    it('T40 external overwrite then add before reconciliation', () => {
        const { add, read, check } = fixture();
        add(3); read(2, 3); check(0);
    });
    it('T41 removing an unseen generated row cannot revive the count', () => {
        const { generate, remove, read, check } = fixture();
        generate(); remove(2); read(3); check(0);
    });
    it('T42 rejects changes until Starter Plan is reconciled', () => {
        const { model, read, check } = fixture();
        const finish = model.beginEdit('starter');
        expect(model.set(A, 3)).toBe(false); finish(true);
        expect(model.set(A, 4)).toBe(false); check(2);
        read(2); check(0); expect(model.set(A, 5)).toBe(true); check(5);
    });
    it('T43 keeps a continuous chain of additions', () => {
        const { add, remove, read, check } = fixture();
        add(2); remove(1); add(3); read(2, 3); check(2);
    });
    it('T44 C12 overwrite after complete local substitution', () => {
        const { add, remove, generate, read, check } = fixture();
        add(2); remove(1); generate(); add(4); read(3, 4); check(0);
    });
    it('T45 no overwrite after complete local substitution', () => {
        const { add, remove, generate, read, check } = fixture();
        add(2); remove(1); generate(); add(4); read(2, 4); check(2);
    });
    it('T46 external overwrite after complete local substitution', () => {
        const { add, remove, read, check } = fixture();
        add(2); remove(1); add(4); read(3, 4); check(0);
    });
    it('T47 another tab removes one row but an anchor survives', () => {
        const { add, read, check } = fixture([1, 2]);
        add(3); read(1, 3); check(2);
    });
    it('T48 another tab removes the only anchor after an add', () => {
        const { add, read, check } = fixture();
        add(2); read(2); check(0);
    });
    it('T49 a lost deletion after add resets conservatively', () => {
        const { add, startRemove, read, check } = fixture();
        add(2); startRemove(1)(false); read(2); check(0);
    });
    it('T50 a lost deletion then re-add never inherits a count', () => {
        const { startRemove, add, read, check } = fixture();
        startRemove(1)(false); add(2); read(2); check(0);
    });
    // T51 exercises actual request dispatch in week-counts-schedules.test.js.
    it('T52 seed 2619: an external addition is visible only after a refresh', () => {
        for (const refreshed of [false, true]) {
            const { read, remove, check } = fixture();
            // A second tab added row 2 before this tab removed row 1.
            if (refreshed) read(1, 2);
            remove(1);
            read(2);
            check(refreshed ? 2 : 0);
        }
    });
    it('T59 seed 16026 keeps a confirmed replacement when another tab removes its sibling', () => {
        const { startAdd, remove, read, check } = fixture();
        const first = startAdd(), second = startAdd();
        remove(1);
        first(true, 2, []); second(true, 3, [2]);
        read(3); check(2);
    });
    it('T60 seed 46970 includes additions overlapping the final local removal', () => {
        const { add, startRemove, read, check } = fixture();
        add(2, [1]);
        const finish = startRemove(1);
        add(3, [2]); finish(true);
        read(3); check(2);
    });
    it('T61 a lost overwrite separates queued additions even without an intervening read', () => {
        const { model, add, startRemove, startAdd, read, check } = fixture();
        add(2);
        const removed = startRemove(1);
        const overwritten = model.beginEdit('starter', true);
        const added = startAdd();
        removed(true); overwritten(false); added(true, 4);
        read(3, 4); check(0);
    });
    it.each([true, false])('T64 reverse replies with a connected replacement chain: %s', connected => {
        const { add, startRemove, startAdd, read, check } = fixture();
        add(2, [1]);
        const removed = startRemove(1);
        const middle = startAdd(), last = startAdd();
        // Row 2 disappears before row 4 arrives. Only row 3 can bridge them.
        last(true, 4, [3]);
        middle(true, 3, connected ? [2] : []);
        removed(true);
        read(4); check(connected ? 2 : 0);
    });
    it.each([true, false])('T64 settled removal with a connected replacement chain: %s', connected => {
        for (const timing of ['one link', 'reverse replies', 'separate replies']) {
            const { add, remove, startAdd, read, check } = fixture();
            add(2, [1]);
            remove(1);
            const peers = connected ? [2] : [];
            if (timing === 'reverse replies') {
                const middle = startAdd(), last = startAdd();
                last(true, 4, [3]);
                middle(true, 3, peers);
            } else {
                add(3, peers);
                if (timing === 'separate replies') add(4, [3]);
            }
            read(timing === 'one link' ? 3 : 4);
            check(connected ? 2 : 0);
        }
    });
    it('T65 seed 11502 keeps two successive local replacements before the next read', () => {
        const { startAdd, remove, read, check } = fixture();
        for (const id of [2, 3]) {
            const finish = startAdd();
            remove(id - 1);
            finish(true, id, []);
        }
        read(3); check(2);
    });
    it('T66 seed 19962 requires a replacement to survive its unconfirmed removal', () => {
        for (const survived of [true, false]) {
            const { remove, startRemove, startAdd, read, check } = fixture();
            const first = startAdd();
            remove(1); first(true, 2, []);
            const removed = startRemove(2), added = startAdd();
            // The server inserted 3 first, but this page requested removal first.
            removed(false); added(true, 3, [2]);
            if (survived) read(2, 3);
            else read(3);
            check(survived ? 2 : 0);
        }
        for (const siblingSurvived of [true, false]) {
            const { add, remove, startRemove, startAdd, read, check } = fixture();
            add(2, [1]); add(3, [1, 2]); remove(1);
            // Another tab may already have removed row 2 without a refresh here.
            const lost = startRemove(3), added = startAdd();
            lost(false); added(true, 4, siblingSurvived ? [2, 3] : [3]);
            if (siblingSurvived) read(2, 4);
            else read(4);
            check(siblingSurvived ? 2 : 0);
        }
    });
    it.each([
        { addFirst: false, rows: [3], expected: 0 },
        { addFirst: false, rows: [2, 3], expected: 2 },
        { addFirst: true, rows: [3], expected: 2 },
    ])('T67 lost replacement removal before the original is removed, add first $addFirst, rows $rows',
        ({ addFirst, rows, expected }) => {
            for (const reverse of [false, true]) {
                const { add, startRemove, startAdd, read, check } = fixture();
                add(2, [1]);
                const lost = startRemove(2);
                let added, removed;
                if (addFirst) { added = startAdd(); removed = startRemove(1); }
                else { removed = startRemove(1); added = startAdd(); }
                // The server inserts 3 before either delete in both request orders.
                const replies = [() => lost(false), () => removed(true), () => added(true, 3, [1, 2])];
                if (reverse) replies.reverse();
                for (const reply of replies) reply();
                read(...rows); check(expected);
            }
        });
});
