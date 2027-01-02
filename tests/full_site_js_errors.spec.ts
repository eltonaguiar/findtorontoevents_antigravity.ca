/**
 * Full-Site JS Error Check — Explicitly tests EVERY known production page.
 *
 * Unlike the BFS crawl in full_page_test.spec.ts, this test has an explicit
 * manifest of all deployed pages so nothing is missed.
 *
 * Checks per page:
 *   1. HTTP 2xx status
 *   2. Zero critical JavaScript errors (SyntaxError, ReferenceError, TypeError, etc.)
 *   3. Page not blank
 *
 * Usage:
 *   VERIFY_REMOTE=1 npx playwright test --config playwright.fullsite.config.ts
 *
 * The default playwright.config.ts does not match this file, so invoking
 * `npx playwright test tests/full_site_js_errors.spec.ts` there reports
 * "Total: 0 tests". Use the dedicated config; CI does so in
 * .github/workflows/full-site-js-errors.yml.
 */

import { test, expect, Page } from '@playwright/test';

// ---------------------------------------------------------------------------
// Configuration
// ---------------------------------------------------------------------------

const isRemote =
  process.env.VERIFY_REMOTE === '1' || process.env.VERIFY_REMOTE === 'true';

const BASE =
  process.env.FULL_TEST_URL ||
  (isRemote
    ? process.env.VERIFY_REMOTE_URL || 'https://findtorontoevents.ca'
    : 'http://localhost:5173');

const PAGE_TIMEOUT = isRemote ? 20000 : 12000;

// Critical JS error patterns
const CRITICAL_PATTERNS = [
  'SyntaxError',
  'Unexpected token',
  'ChunkLoadError',
  'Loading chunk',
  'ReferenceError',
  'TypeError',
  'Uncaught ',
  'EvalError',
  'URIError',
  'InternalError',
  'denied by modsecurity',
];

// Errors to ignore (third-party noise, known benign)
const IGNORE_PATTERNS = [
  /Minified React error #418/,
  /418.*HTML/,
  /hydration/i,
  /favicon\.ico/,
  /google.*analytics/i,
  /googletagmanager/i,
  /gtag/i,
  /doubleclick/i,
  /adsbygoogle/i,
  /fbevents/i,
  /hotjar/i,
  /ResizeObserver loop/i,
  /Non-Error promise rejection/i,
  /net::ERR_/,
  /Failed to load resource.*fonts/i,
  /Failed to load resource.*analytics/i,
  /the server responded with a status of 404.*favicon/i,
  /A-Frame/i, // A-Frame VR framework warnings
  /THREE\..*deprecated/i, // Three.js deprecation warnings
  /WebGL/i, // WebGL context warnings in headless
  /vignette/i, // Google AdSense vignette ad noise
  /interstitial/i, // Ad interstitial API noise
  /lima_error_fetching_ad/i, // Ad wrapper returned an empty response
  /empty ad response/i, // same ad-wrapper noise, message body
];

// ---------------------------------------------------------------------------
// COMPLETE manifest of every known production page
// ---------------------------------------------------------------------------

interface PageEntry {
  path: string;
  name: string;
  module: string;
  /** if true, page may load WebGL/A-Frame which can fail in headless — softer check */
  isWebGL?: boolean;
  /**
   * Browser-level check is skipped (HTTP status is still asserted by the
   * status manifest below). Use only for pages that crash headless Chromium
   * itself, with a dated reason.
   */
  skipBrowserCheck?: string;
}

const ALL_PAGES: PageEntry[] = [
  // ── Root ──
  { path: '/', name: 'Homepage (Toronto Events)', module: 'root' },
  { path: '/404.html', name: '404 Page', module: 'root' },

  // ── FavCreators ──
  { path: '/fc/', name: 'FavCreators App', module: 'favcreators' },

  // ── FindStocks ──
  // 2026-12-08: the /findstocks/portfolio/ tree and every HTML page under
  // /findstocks/portfolio2/ were removed from production (only the portfolio2
  // PHP API survived). Live probes on 2026-12-08:
  //   404 - /findstocks/portfolio/, portfolio/stats.html, portfolio/report.html,
  //         and all portfolio2 pages (hub, stats, picks, leaderboard,
  //         consolidated, stock-intel, learning-lab, daytrader-sim)
  //   403 - /findstocks/portfolio2/ (directory listing disabled)
  //   200 - /findstocks/ and /findstocks/research/ only
  // Re-add a path here only after probing it live; the suite asserts 200-399.
  { path: '/findstocks/', name: 'Stock Finder Main', module: 'findstocks' },
  { path: '/findstocks/research/', name: 'Stock Research', module: 'findstocks' },

  // ── FindStocks Global ──
  { path: '/findstocks2_global/', name: 'Global Stock Finder', module: 'findstocks_global' },
  { path: '/findstocks_global/miracle.html', name: 'DayTraders Miracle Scanner', module: 'findstocks_global' },

  // ── Mutual Funds V2 Portfolio ──
  { path: '/findmutualfunds2/portfolio2/', name: 'MF Portfolio V2', module: 'mutualfunds' },

  // ── Forex Portfolio ──
  { path: '/findforex2/portfolio/', name: 'Forex Portfolio', module: 'forex' },

  // ── Crypto Portfolio ──
  { path: '/findcryptopairs/portfolio/', name: 'Crypto Portfolio', module: 'crypto' },

  // ── MOVIESHOWS ──
  { path: '/MOVIESHOWS/', name: 'Movie Showtimes', module: 'movieshows' },

  // ── WINDOWSFIXER ──
  { path: '/WINDOWSFIXER/', name: 'Windows Fixer', module: 'windowsfixer' },

  // ── FIGHTGAME ──
  { path: '/FIGHTGAME/', name: 'Fight Game', module: 'fightgame' },

  // ── VR Hub ──
  { path: '/vr/', name: 'VR Hub', module: 'vr', isWebGL: true },
  { path: '/vr/mobile-index.html', name: 'VR Mobile', module: 'vr', isWebGL: true },
  // 2026-12-08: headless Chromium's renderer dies on this A-Frame/video
  // page ("Object with guid ... was not bound in the connection") before the
  // test can assert JS errors. HTTP status is still checked below.
  {
    path: '/vr/movies-tiktok.html',
    name: 'VR Movies TikTok',
    module: 'vr',
    isWebGL: true,
    skipBrowserCheck:
      'headless Chromium renderer crashes on this A-Frame video page; HTTP status is still asserted',
  },
  { path: '/vr/creators.html', name: 'VR Creators', module: 'vr', isWebGL: true },
  { path: '/vr/stocks-zone.html', name: 'VR Stocks Zone', module: 'vr', isWebGL: true },
  { path: '/vr/weather-zone.html', name: 'VR Weather Zone', module: 'vr', isWebGL: true },
  { path: '/vr/tictactoe.html', name: 'VR Tic-Tac-Toe', module: 'vr', isWebGL: true },

  // ── VR Game Arena ──
  { path: '/vr/game-arena/', name: 'Game Arena Hub', module: 'vr-games', isWebGL: true },
  { path: '/vr/game-arena/fighting-arena.html', name: 'Fighting Arena', module: 'vr-games', isWebGL: true },
  { path: '/vr/game-arena/soccer-shootout.html', name: 'Soccer Shootout', module: 'vr-games', isWebGL: true },
  { path: '/vr/game-arena/tic-tac-toe.html', name: 'Tic-Tac-Toe', module: 'vr-games', isWebGL: true },
  { path: '/vr/game-arena/fps-arena.html', name: 'FPS Arena', module: 'vr-games', isWebGL: true },

  // ── FPS V5 ──
  { path: '/vr/game-arena/fps-v5/', name: 'FPS V5', module: 'vr-games', isWebGL: true },

  // ── Investments / Mutual Funds ──
  // 2026-12-08: /findmutualfunds/ returns 403 (directory listing disabled, no
  // index.html) and /findmutualfunds/index.html is 404. The live mutual-fund
  // page is /findmutualfunds2/portfolio2/, covered by module 'mutualfunds'
  // above, so the dead entry is dropped rather than left to fail every run.

  // ── Crypto ──
  { path: '/findcryptopairs/', name: 'Crypto Pair Finder', module: 'findcryptopairs' },

  // ── Forex ──
  { path: '/findforex2/', name: 'Forex Finder', module: 'findforex2' },

  // ── VR Movies (last on purpose) ──
  // This page passes its assertions, but Chromium closes the renderer right
  // after it loads (heavy A-Frame/video page). It must be the last browser
  // test or the closed browser fails whichever page runs next.
  { path: '/vr/movies.html', name: 'VR Movies', module: 'vr', isWebGL: true },

];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function isCritical(text: string): boolean {
  return CRITICAL_PATTERNS.some((p) => text.includes(p));
}

function isIgnored(text: string): boolean {
  return IGNORE_PATTERNS.some((p) => p.test(text));
}

interface VisitResult {
  url: string;
  name: string;
  module: string;
  status: number | null;
  jsErrors: string[];
  isBlank: boolean;
  loadTimeMs: number;
  isWebGL: boolean;
}

async function checkPage(page: Page, entry: PageEntry): Promise<VisitResult> {
  const url = BASE + entry.path;
  const jsErrors: string[] = [];
  const start = Date.now();

  const onPageError = (err: Error) => {
    const msg = err.message || String(err);
    const stack = err.stack || '';
    if (isIgnored(msg) || isIgnored(stack)) return;
    jsErrors.push(`PageError: ${msg.slice(0, 300)}`);
  };

  const onConsole = (consoleMsg: { type: () => string; text: () => string }) => {
    if (consoleMsg.type() === 'error') {
      const text = consoleMsg.text();
      if (isCritical(text) && !isIgnored(text)) {
        jsErrors.push(`ConsoleError: ${text.slice(0, 300)}`);
      }
    }
  };

  page.on('pageerror', onPageError);
  page.on('console', onConsole);

  let status: number | null = null;
  let isBlank = false;

  try {
    let response;
    try {
      // Heavy WebGL/video pages (A-Frame, streaming media) may never reach
      // network-idle, so there wait only for 'load' instead of burning the full
      // timeout first.
      response = await page.goto(url, {
        waitUntil: entry.isWebGL ? 'load' : 'networkidle',
        timeout: PAGE_TIMEOUT,
      });
    } catch {
      // Heavy WebGL/video pages may never reach network-idle (streaming media keeps
      // the connection open), so 'networkidle' can time out on a page that loaded
      // fine. Retry with 'load' and let the JS-error assertions decide.
      response = await page
        .goto(url, { waitUntil: 'load', timeout: PAGE_TIMEOUT })
        .catch(() => page.goto(url, { waitUntil: 'domcontentloaded', timeout: PAGE_TIMEOUT }));
    }

    status = response?.status() ?? null;
    await page.waitForTimeout(1500);

    isBlank = await page.evaluate(() => {
      const body = document.body;
      if (!body) return true;
      const text = body.innerText?.trim() || '';
      const children = body.children.length;
      return text.length === 0 && children <= 1;
    });
  } catch (err: unknown) {
    const errMsg = err instanceof Error ? err.message : String(err);
    jsErrors.push(`NavigationError: ${errMsg.slice(0, 300)}`);
  }

  page.removeListener('pageerror', onPageError);
  page.removeListener('console', onConsole);

  return {
    url,
    name: entry.name,
    module: entry.module,
    status,
    jsErrors,
    isBlank,
    loadTimeMs: Date.now() - start,
    isWebGL: !!entry.isWebGL,
  };
}

// ---------------------------------------------------------------------------
// Tests — each module gets its own describe block
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// HTTP status manifest — cheap, browser-free existence check for every entry.
// Runs even for pages whose browser check is skipped (e.g. a headless
// renderer crash), so a 404/403 can never hide behind a skipped test.
// ---------------------------------------------------------------------------
test.describe('HTTP status manifest', () => {
  for (const entry of ALL_PAGES) {
    test(`${entry.name} (${entry.path}) — HTTP 200-399`, async ({ request }) => {
      const response = await request.get(BASE + entry.path, {
        timeout: PAGE_TIMEOUT,
        maxRedirects: 10,
      });
      const status = response.status();
      const ok = status >= 200 && status < 400;
      console.log(`${ok ? 'PASS' : 'FAIL'} | HTTP ${status} | ${entry.name} | ${entry.path}`);
      expect(
        status,
        `${entry.name} (${entry.path}) returned HTTP ${status}`
      ).toBeGreaterThanOrEqual(200);
      expect(
        status,
        `${entry.name} (${entry.path}) returned HTTP ${status}`
      ).toBeLessThan(400);
    });
  }
});

// Group pages by module
const moduleGroups = new Map<string, PageEntry[]>();
for (const p of ALL_PAGES) {
  if (!moduleGroups.has(p.module)) moduleGroups.set(p.module, []);
  moduleGroups.get(p.module)!.push(p);
}

for (const [moduleName, pages] of moduleGroups) {
  test.describe(`[${moduleName}] JS error check`, () => {
    test.setTimeout(isRemote ? 60000 : 30000);

    for (const entry of pages) {
      test(`${entry.name} (${entry.path}) — zero JS errors`, async ({ page }) => {
        // Some pages crash the headless renderer itself; their existence is
        // still checked by the browser-free status manifest below.
        test.skip(!!entry.skipBrowserCheck, entry.skipBrowserCheck);
        const result = await checkPage(page, entry);

        // Log for visibility
        const statusStr = result.status ?? 'null';
        const errCount = result.jsErrors.length;
        console.log(
          `${errCount === 0 ? 'PASS' : 'FAIL'} | ${result.name} | HTTP ${statusStr} | ${result.loadTimeMs}ms | ${errCount} error(s)`
        );

        // HTTP status check — allow 200-399 (redirects ok)
        if (result.status !== null) {
          expect(
            result.status,
            `${result.name} returned HTTP ${result.status}`
          ).toBeGreaterThanOrEqual(200);
          expect(
            result.status,
            `${result.name} returned HTTP ${result.status}`
          ).toBeLessThan(400);
        }

        // JS error check — WebGL pages get a softer check (only SyntaxError/ReferenceError)
        if (result.isWebGL) {
          const hardErrors = result.jsErrors.filter(
            (e) =>
              e.includes('SyntaxError') ||
              e.includes('ReferenceError') ||
              e.includes('Unexpected token')
          );
          expect(
            hardErrors,
            hardErrors.length
              ? `Hard JS errors on ${result.name}:\n${hardErrors.join('\n')}`
              : undefined
          ).toHaveLength(0);
        } else {
          expect(
            result.jsErrors,
            result.jsErrors.length
              ? `JS errors on ${result.name}:\n${result.jsErrors.join('\n')}`
              : undefined
          ).toHaveLength(0);
        }

        // Blank check — skip for 404 page
        if (!entry.path.includes('404')) {
          expect(result.isBlank, `${result.name} should not be blank`).toBe(false);
        }
      });
    }
  });
}

// ---------------------------------------------------------------------------
// No consolidated re-crawl: every page above is its own test and already
// asserts status, JS errors and blankness. A second pass over the same 29
// pages doubled the live runtime and could exceed its own 600s cap whenever a
// page spent the full networkidle budget, failing the suite for no new signal.
// The per-test PASS lines are the report.
// ---------------------------------------------------------------------------
