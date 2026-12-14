'use strict';

// Only for ordinary Chromium work. Let Playwright locate Chrome and report
// installation errors. Retrying on the bundled shell can trigger Smart App Control.
function chromiumOptions(options = {}, env = process.env, platform = process.platform) {
  if (options.executablePath && options.channel) {
    throw new Error('Specify either executablePath or channel for Chromium.');
  }
  if (options.executablePath || options.channel || platform !== 'win32' ||
      env.CI || env.GITHUB_ACTIONS || env.PW_VISUAL_SEED === '1' ||
      env.FRAME_RUN || env.FRAME_CHECK) {
    return options;
  }

  const channel = env.HT_PW_CHANNEL || 'chrome';
  // Omitting channel retains Playwright's original headless shell. The
  // "chromium" channel instead opts into full Chromium's new headless mode.
  if (channel === 'bundled') return options;
  if (channel !== 'chrome' && channel !== 'chromium') {
    throw new Error('HT_PW_CHANNEL must be chrome, chromium or bundled.');
  }
  return { ...options, channel };
}

module.exports = { chromiumOptions };
