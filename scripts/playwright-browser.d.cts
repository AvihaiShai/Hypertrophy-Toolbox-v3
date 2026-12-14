import type { LaunchOptions } from '@playwright/test';

export function chromiumOptions<T extends LaunchOptions = {}>(
  options?: T,
  env?: NodeJS.ProcessEnv,
  platform?: NodeJS.Platform,
): T & Pick<LaunchOptions, 'channel'>;
