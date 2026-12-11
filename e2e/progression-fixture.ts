import { randomUUID } from 'node:crypto';
import type { APIRequestContext, Page } from '@playwright/test';
import { expect } from '@playwright/test';
import { addPlanRow, BENCH, planData, planPost, ROW } from './workout-plan-fixture';

export const GOAL_HEADERS = [
  'Exercise', 'Goal Type', 'Current Value', 'Target Value', 'Goal Date', 'Status', 'Actions',
];
export const SIX_SUGGESTION_TYPES = ['maintain_progress', 'technique', 'sets', 'weight', 'reps', 'sets'];
export const SUGGESTIONS = '/get_exercise_suggestions';
export const SAVE_GOAL = '/save_progression_goal';
export const FATIGUE_SETTINGS = '/api/user_profile/fatigue_context_settings';
export const DELETE_GOAL = '/delete_progression_goal/';

export type Goal = {
  exercise: string;
  goal_type: 'weight' | 'reps' | 'sets' | 'technique';
  current_value: number | null;
  target_value: number | null;
  goal_date: string;
  progression_option?: string;
};
export type Suggestion = {
  type: string;
  title: string;
  description: string;
  action: string;
  current_value?: number | null;
  suggested_value?: number | null;
};
export type SuggestionResponse = {
  data: Suggestion[];
  fatigue_context?: { headline?: string; advisory: string };
};

export const CONTROL_GOALS: Goal[] = [
  { exercise: BENCH, goal_type: 'weight', current_value: 60, target_value: 70, goal_date: '2026-03-02' },
  { exercise: 'Barbell Squat', goal_type: 'weight', current_value: 100, target_value: 120, goal_date: '2026-03-16' },
  { exercise: 'Barbell Deadlift', goal_type: 'reps', current_value: 5, target_value: 8, goal_date: '2026-04-06' },
  { exercise: 'Barbell Squat', goal_type: 'technique', current_value: null, target_value: null, goal_date: '2026-03-18' },
  { exercise: 'Push-Up', goal_type: 'weight', current_value: 0, target_value: 2.5, goal_date: '2026-03-18' },
];

export const chooser = (page: Page) => page.locator('#exerciseSelect');
export const suggestionCards = (page: Page) => page.locator('#suggestionsList .suggestion-card');
export const goalsPanel = (page: Page) => page.locator('.current-goals');
export const goalRows = (page: Page) => goalsPanel(page).locator('tbody tr:has(.delete-goal)');
export const goalRow = (page: Page, id: number) =>
  goalRows(page).filter({ has: page.locator(`.delete-goal[data-goal-id="${id}"]`) });

export async function addGoal(request: APIRequestContext, goal: Goal): Promise<number> {
  const response = await request.post(SAVE_GOAL, {
    data: goal, headers: { 'X-Requested-With': 'XMLHttpRequest' },
  });
  expect(response.status(), await response.text()).toBe(200);
  const body = await response.json();
  expect(body.ok).toBe(true);
  expect(body.data.goal_id).toBeGreaterThan(0);
  return body.data.goal_id;
}

export async function removeGoals(request: APIRequestContext, ids: number[]) {
  for (const id of ids) {
    const response = await request.delete(DELETE_GOAL + id, { timeout: 5_000 });
    expect([200, 404], await response.text()).toContain(response.status());
  }
}

export async function selectExercise(page: Page, exercise: string): Promise<SuggestionResponse> {
  const received = page.waitForResponse(response => new URL(response.url()).pathname === SUGGESTIONS);
  await chooser(page).selectOption(exercise);
  const response = await received;
  expect(response.request().postDataJSON()).toEqual({ exercise });
  expect(response.status()).toBe(200);
  const payload = await response.json();
  expect(payload.ok).toBe(true);
  return payload;
}

type LogRow = { id: number; workout_plan_id: number };

async function logRows(request: APIRequestContext): Promise<LogRow[]> {
  const response = await request.get('/get_workout_logs');
  expect(response.status()).toBe(200);
  const body = await response.json();
  expect(body.ok).toBe(true);
  return body.data;
}

/** Recreate the visual seed's Bench performance through the functional API. */
export async function withScoredBench<T>(
  request: APIRequestContext,
  run: () => Promise<T>,
  longOption?: { routine: string; exercise: string },
  scoredValues = { scored_weight: 60, scored_min_reps: 10, scored_max_reps: 10, scored_rir: 1 },
): Promise<T> {
  const routine = 'Progression acceptance workout ' + randomUUID().slice(0, 8);
  const originalPlanIds = new Set((await planData(request)).map(row => row.id));
  let exportedLogs: LogRow[] = [];
  try {
    await addPlanRow(request, routine, BENCH, { min_rep_range: 8, max_rep_range: 12, weight: 60 });
    await addPlanRow(request, routine, ROW, { min_rep_range: 8, max_rep_range: 12, weight: 70 });
    if (longOption) await addPlanRow(request, longOption.routine, longOption.exercise);
    const plan = await planData(request);
    const bench = plan.find(row => row.routine === routine && row.exercise === BENCH);
    expect(bench, 'real Bench Press plan entry').toBeDefined();
    const exportedPlanIds = new Set(plan.map(row => row.id));
    const originalLogIds = new Set((await logRows(request)).map(row => row.id));
    // The export has no routine filter. Capture its concrete writes before running
    // the test so cleanup is bounded to this export and cannot pick up later rows.
    try {
      await planPost(request, '/export_to_workout_log');
    } finally {
      exportedLogs = (await logRows(request)).filter(row =>
        exportedPlanIds.has(row.workout_plan_id) && !originalLogIds.has(row.id));
    }
    const benchLog = exportedLogs.find(row => row.workout_plan_id === bench!.id);
    expect(benchLog, 'real Bench Press log entry').toBeDefined();
    await planPost(request, '/update_workout_log', {
      id: benchLog!.id,
      updates: scoredValues,
    });
    return await run();
  } finally {
    try {
      for (const { id } of exportedLogs) {
        await planPost(request, '/delete_workout_log', { id });
      }
    } finally {
      for (const row of await planData(request)) {
        const addedLongOption = longOption && row.routine === longOption.routine && row.exercise === longOption.exercise;
        if (!originalPlanIds.has(row.id) && (row.routine === routine || addedLongOption)) {
          await planPost(request, '/remove_exercise', { id: row.id });
        }
      }
    }
  }
}
