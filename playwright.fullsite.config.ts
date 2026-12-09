import { defineConfig } from '@playwright/test';

// Standalone config for tests/full_site_js_errors.spec.ts — the explicit
// production page manifest.
//
// This suite is deliberately NOT in playwright.config.ts's testMatch: that
// config boots tools/serve_local.py and carries the interactive/dev suite.
// The full-site manifest only makes sense against a deployed host, so it gets
// its own config and its own workflow (.github/workflows/full-site-js-errors.yml).
//
// Run locally:
//   VERIFY_REMOTE=1 npx playwright test --config playwright.fullsite.config.ts
// or point at a staging host:
//   VERIFY_REMOTE=1 FULL_TEST_URL=https://staging.example.com npx playwright test --config playwright.fullsite.config.ts
export default defineConfig({
  testDir: './tests',
  testMatch: /full_site_js_errors\.spec\.ts$/,
  // Serial on purpose. The manifest includes nine WebGL/A-Frame pages; running
  // four browser workers over them crashed headless Chromium mid-run
  // ("Target page, context or browser has been closed"), failing the VR-game
  // tests for no production reason. One worker completes all 29 pages in
  // ~4-5 min locally and reuses a single stable browser.
  fullyParallel: false,
  // The spec sets its own per-test timeout (60s remote); keep the runner
  // default above it for navigation retries.
  timeout: 90_000,
  retries: process.env.CI ? 1 : 0,
  // See fullyParallel above: one worker, one browser, no WebGL crash.
  workers: 1,
  reporter: [['list']],
  use: {
    headless: true,
    viewport: { width: 1920, height: 1080 },
    ignoreHTTPSErrors: true,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    launchOptions: {
      // Prefer an installed Chrome/Chromium when the CI image ships one; fall
      // back to Playwright's downloaded Chromium otherwise (the workflow runs
      // `npx playwright install chromium` when CHROME_PATH is empty).
      executablePath:
        process.env.CHROME_PATH ||
        ['/usr/bin/google-chrome', '/usr/bin/chromium-browser', '/snap/bin/chromium']
          .find(p => { try { return require('fs').existsSync(p); } catch { return false; } }),
    },
  },
  projects: [
    {
      name: 'Desktop Chrome',
      use: {
        browserName: 'chromium',
        userAgent:
          'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
      },
    },
  ],
});
