import type { APIRequestContext, FullConfig, Page } from '@playwright/test';
import { isReusing } from '../scripts/run-identity.cjs';
import { expect } from './strict-fixtures';

export const SNAPSHOTS = '/api/body_composition/snapshots';
export const SNAPSHOT = '/api/body_composition/snapshot';
export const BODY_FIELDS = ['Date', 'BFP (Navy)', 'BFP (BMI)', 'Lean Mass', 'Fat Mass', 'Actions'];
export const bodyRows = (page: Page) => page.locator('[data-bc-history-body] tr[data-bc-snapshot-id]');
export const trend = (page: Page) => page.locator('[data-bc-trend-line]');

export type BodySnapshot = {
  id: number;
  captured_at: string;
  bfp_navy: number | null;
  bfp_bmi: number;
  lean_mass_kg: number | null;
  fat_mass_kg: number | null;
};

const DEMOGRAPHICS = { gender: 'M', age: 34, height_cm: 180, weight_kg: 80, experience_years: 5 };

export function requireIsolatedFixtureServer(config: FullConfig) {
  if (isReusing() || config.webServer?.reuseExistingServer) {
    throw new Error('These fixtures mutate workout or profile data. Unset PW_REUSE_SERVER so Playwright can seed an isolated server.');
  }
}

export async function saveProfile(request: APIRequestContext, changes: Partial<{
  gender: string; age: number | null; height_cm: number; weight_kg: number;
}> = {}) {
  const response = await request.post('/api/user_profile', { data: { ...DEMOGRAPHICS, ...changes } });
  expect(response.status(), 'save test profile').toBe(200);
  expect((await response.json()).data).toMatchObject({ ...DEMOGRAPHICS, ...changes });
}

export async function listBodySnapshots(request: APIRequestContext): Promise<BodySnapshot[]> {
  const response = await request.get(SNAPSHOTS);
  expect(response.status()).toBe(200);
  const result = await response.json();
  expect(result.ok).toBe(true);
  return result.data;
}

export async function deleteBodySnapshots(request: APIRequestContext, ids: number[]) {
  for (const id of ids) {
    const response = await request.delete(`${SNAPSHOTS}/${id}`);
    expect(response.status()).toBe(200);
    expect((await response.json()).data).toEqual({ id });
  }
}

export async function createBodySnapshot(
  request: APIRequestContext, captured_at: string, waist_cm?: number,
): Promise<BodySnapshot> {
  const response = await request.post(SNAPSHOT, {
    data: { captured_at, ...(waist_cm === undefined ? {} : { neck_cm: 38, waist_cm }) },
  });
  expect(response.status(), `create snapshot captured ${captured_at}`).toBe(200);
  const result = await response.json();
  expect(result.ok).toBe(true);
  expect(result.data).toMatchObject({ captured_at, id: expect.any(Number) });
  return result.data;
}

export async function mixedBodyHistory(request: APIRequestContext) {
  const oldest = await createBodySnapshot(request, '2026-01-10T08:00:00Z', 96);
  const middle = await createBodySnapshot(request, '2026-02-10T08:00:00Z');
  const newest = await createBodySnapshot(request, '2026-03-10T08:00:00Z', 85);
  expect(oldest.bfp_navy).toBeCloseTo(23.8811, 4);
  expect(middle.bfp_navy).toBeNull();
  expect(middle.bfp_bmi).toBeCloseTo(21.2496, 4);
  expect(newest.bfp_navy).toBeCloseTo(16.1066, 4);
  return [newest, middle, oldest];
}
