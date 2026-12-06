import type { Page } from '@playwright/test';

export const PROFILE_DASHBOARD = '/api/user_profile/calibration/dashboard';
export const PROFILE_LIFT_SAVE = '/api/user_profile/lifts';
export const PROFILE_LEARNED_LABELS = [
  'Exercise', 'Confidence', 'Samples', 'Est. 1RM', 'Suggested', 'Last observed', 'Action',
];
export const LONG_EXERCISE = 'Cable Standing Single Arm Internally Rotated Incline Chest Fly';

const learned = [
  {
    exercise_name: LONG_EXERCISE, confidence: 'high', sample_count: 128,
    estimated_1rm: 225.75, suggested_weight: 170.25, suggested_min_reps: 10,
    suggested_max_reps: 15, last_observed_at: '2026-11-25 23:30:00', last_observed_day: '2026-11-26',
    promotable: false, existing_reference: null,
  },
  {
    exercise_name: 'Barbell Bench Press', confidence: 'medium', sample_count: 7,
    estimated_1rm: 124.5, suggested_weight: 92.5, suggested_min_reps: 6,
    suggested_max_reps: 8, last_observed_at: '2026-11-25 12:00:00', last_observed_day: '2026-11-25',
    promotable: true, lift_key: 'barbell_bench_press', lift_label: 'Barbell Bench Press',
    promote_weight_kg: 92.5, promote_reps: 8, existing_reference: null,
  },
];

export const LONG_EXERCISE_READINGS = [
  LONG_EXERCISE, 'High', '128', '225.75 kg', '170.25 kg × 10–15', '2026-11-26',
];

export async function serveProfileDashboard(page: Page, populated = true) {
  await page.route(`**${PROFILE_DASHBOARD}`, route => route.fulfill({
    json: {
      ok: true, status: 'success',
      data: {
        learned: populated ? learned : [],
        ignored_transfers: populated ? [{
          source_exercise_name: 'Barbell Bench Press',
          target_exercise_name: 'Incline Dumbbell Bench Press',
        }] : [],
      },
    },
  }));
}
