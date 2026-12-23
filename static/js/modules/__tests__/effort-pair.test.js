import { describe, expect, it } from 'vitest';
import { draftEffort, effortPair } from '../effort-pair.js';

describe('explicit effort', () => {
    it('derives both ways for every whole number including zero', () => {
        for (let rir = 0; rir <= 10; rir++) {
            const rpe = 10 - rir;
            expect(effortPair('rir', rir)).toEqual({ rir, rpe });
            expect(effortPair('rpe', String(rpe))).toEqual({ rir, rpe });
        }
        for (const raw of ['8.0', ' 08 ', '80e-1', '.8e1']) {
            expect(effortPair('rpe', raw)).toEqual({ rir: 2, rpe: 8 });
        }
    });

    it('rejects invalid input before coercion, including fractions that round to integers', () => {
        for (const raw of [null, undefined, '', ' ', true, [], {}, Infinity, NaN, -1, 11,
            8.5, '0x8', '8foo', '1e', '8.00000000000000001', '1e-900', '9999999999999999999e-18']) {
            expect(effortPair('rir', raw)).toBeNull();
            expect(effortPair('rpe', raw)).toBeNull();
        }
    });

    it('prefers a usable RIR then RPE then defaults only in drafts', () => {
        expect(draftEffort(0, 7)).toEqual({ rir: 0, rpe: 10 });
        expect(draftEffort(3, 7.5)).toEqual({ rir: 3, rpe: 7 });
        expect(draftEffort('', 0)).toEqual({ rir: 10, rpe: 0 });
        expect(draftEffort(2.5, 9)).toEqual({ rir: 1, rpe: 9 });
        expect(draftEffort(null, 'x')).toEqual({ rir: 3, rpe: 7 });
    });
});
