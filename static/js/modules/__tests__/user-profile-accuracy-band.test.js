// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest';

import { computeAccuracyBand } from '../user-profile-data.js';

const OTHER_MAJOR_KEYS = [
    'barbell_row', 'military_press', 'barbell_bicep_curl', 'triceps_extension',
];

function renderRows(count) {
    document.body.innerHTML = Array.from({ length: count }, () => '<div class="reference-lift-row"></div>').join('');
}

describe('computeAccuracyBand with 67 reference lifts', () => {
    beforeEach(() => renderRows(67));

    it('reads fully personalised only when all 67 are filled', () => {
        const all = new Set(Array.from({ length: 67 }, (_, index) => `lift_${index}`));
        expect(computeAccuracyBand(all)).toMatchObject({ band: 'fully', filledCount: 67, totalSlugs: 67 });
        all.delete('lift_0');
        expect(computeAccuracyBand(all).band).toBe('partial');
    });

    it.each([
        'dumbbell_bulgarian_split_squat',
        'dumbbell_reverse_lunge',
    ])('lets %s satisfy Legs', legs => {
        const keys = new Set(['barbell_bench_press', legs, ...OTHER_MAJOR_KEYS]);
        expect(computeAccuracyBand(keys).band).toBe('mostly');
    });

    it('lets the incline dumbbell key satisfy Chest', () => {
        const keys = new Set(['incline_dumbbell_bench_press', 'dumbbell_reverse_lunge', ...OTHER_MAJOR_KEYS]);
        expect(computeAccuracyBand(keys).band).toBe('mostly');
    });
});
