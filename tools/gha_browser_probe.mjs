// Browser probe for GitHub Actions when the API quota is exhausted.
// Uses local Playwright + Chromium (headless, no X display needed).
// Works on public repos with no auth; pass --profile to reuse a real Chrome profile.

import { chromium } from 'playwright';

const args = process.argv.slice(2);
const runUrl = args[0] || 'https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions';

const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
const ctx = await browser.newContext({
  userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36',
});
const page = await ctx.newPage();

await page.goto(runUrl, { waitUntil: 'domcontentloaded', timeout: 60000 });
await page.waitForTimeout(2500);

console.log('URL   :', page.url());
console.log('TITLE :', (await page.title()).slice(0, 120));

// Run-level status
const status = await page.evaluate(() => {
  const el = document.querySelector('[data-testid="status-tag"], .State, [class*="State"]');
  return el ? el.textContent.trim() : null;
});
console.log('STATUS:', status);

// Job links on a run page
const jobs = await page.evaluate(() => {
  const out = [];
  for (const a of document.querySelectorAll('a[href*="/actions/runs/"]')) {
    const href = a.getAttribute('href') || '';
    const m = href.match(/\/actions\/runs\/(\d+)\/job\/(\d+)/);
    if (m) {
      const txt = (a.textContent || '').replace(/\s+/g, ' ').trim();
      if (txt) out.push({ run: m[1], job: m[2], text: txt.slice(0, 90) });
    }
  }
  // dedupe by job id
  const seen = new Set();
  return out.filter(j => (seen.has(j.job) ? false : (seen.add(j.job), true)));
});
console.log('\nJOBS FOUND:', jobs.length);
for (const j of jobs) console.log(`  ${j.job}  ${j.text}`);

// Annotation text on this page (run summary view)
const notes = await page.evaluate(() => {
  const out = [];
  for (const sel of ['[data-testid="annotation"]', '.js-annotations', '.flash-error', 'pre']) {
    for (const el of document.querySelectorAll(sel)) {
      const t = (el.textContent || '').trim();
      if (t && t.length > 20 && t.length < 1200) out.push(t);
    }
  }
  return [...new Set(out)].slice(0, 6);
});
if (notes.length) {
  console.log('\nANNOTATIONS:');
  for (const n of notes) console.log('  ' + n.replace(/\n/g, ' | ').slice(0, 400));
}

await browser.close();
