import type { APIRequestContext } from '@playwright/test';

type Env = NodeJS.ProcessEnv;
type Failure = { operation: string; path: string; reason: string; test?: string };

export const READ_ONLY_SPECS: readonly string[];
export const RUN_HEADER: string;
export const TEST_HEADER: string;
export function requireLocalOrigin(address: string, name?: string): { origin: string; port: number };
export function isReusing(env?: Env, argv?: string[]): boolean;
export function prepareReuse(
  origin: string, context?: { env?: Env; argv?: string[]; root?: string; allowed?: readonly string[] },
): string;
export function reuseURL(env?: Env): string;
export function requireReadOnlySpecs(argv: string[], context?: { root?: string; allowed?: readonly string[] }): void;
export function sessionFolder(env?: Env): string;
export function recordedFailures(folder: string): Failure[];
export function watchFailures(folder: string): () => Failure[];
export function requireOwnServer(origin: string, env?: Env): Promise<void>;
export function checkReplies(client: APIRequestContext, origin: string, env?: Env): () => void;
export function keepProcessTo(origin: string, env?: Env): () => void;
export function openWorker(origin: string, env?: Env): Promise<() => void>;
export function keepBrowserTo(origin: string, env?: Env): Promise<{ browserArgs: string[]; stop: () => void }>;
export function startSession(origin: string, env?: Env): Promise<() => Promise<void>>;
