import { spawnSync } from 'node:child_process';
import path from 'node:path';

type Effort = [number | null, number | null];

/** Only for displaying records saved before paired edits were required. */
export function seedEffortHistory(
  surface: 'plan' | 'log', row: { id: number; routine: string; exercise: string },
  before: Effort, after: Effort,
) {
  const python = process.platform === 'win32' ? path.resolve('.venv', 'Scripts', 'python.exe') : 'python';
  const result = spawnSync(python, ['-B', path.join('e2e', 'scripts', 'seed_effort_history.py')], {
    input: JSON.stringify({ surface, id: row.id, routine: row.routine, exercise: row.exercise, before, after }),
    encoding: 'utf8',
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(result.stderr);
}
