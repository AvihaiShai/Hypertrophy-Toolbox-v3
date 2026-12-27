import type { FullConfig, ReporterDescription } from '@playwright/test';

type Context = { env?: NodeJS.ProcessEnv; argv?: string[]; root?: string };
type Output = { source: string; path: string };
type Outputs = { folders: Output[]; files: (Output & { previous?: boolean; own?: boolean })[]; reporters: string[] };
type Configured = { configDir?: string; outputDir: string; reporters: readonly ReporterDescription[] };

export function publicId(token: string): string;
export function commandOperands(argv: string[]): string[];
export function isListing(argv: string[]): boolean;
export function prepareRun(context?: Context): { folder: string; database: string; runtime: string };
export function effectiveOutputs(options: Context & Configured): Outputs;
export function refuseUsedOutputs(options: Context & Configured): Outputs | undefined;
export function requireRepositoryRoot(cwd?: string): void;
export function assertExpectedOutputs(config: Pick<FullConfig, 'projects' | 'reporter'>): void;
