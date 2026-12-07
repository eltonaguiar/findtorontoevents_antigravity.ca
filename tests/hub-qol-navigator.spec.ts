import { test, expect, Page, Route } from '@playwright/test';
import * as fs from 'fs';

/**
 * Browser contract for the Strategy Hub QoL navigator sidecar
 * (tools/strategy_hub_qol_navigator.js, injected at the hub's NAV JS token).
 *
 * It drives the COMMITTED FIXTURE, not docs/strategy_hub/strategies.html, for
 * two reasons stated in tests/fixtures/make_hub_qol_fixture.py:
 *   - the live page is ~28 MB and is regenerated every few minutes by other
 *     agents, so any assertion against it is a race;
 *   - the live page's behaviour depends on assets that only exist on the
 *     production FTP server.
 * The fixture reproduces the markup contract the sidecar depends on (nav#tabs
 * with data-t buttons, div.tp panels toggled by `hidden`, table#hub with
 * tr.row + data-detail, the hub's own rows()/show()/updCount() closure, the
 * drilldown tr.drow handler, two duplicate .tldr boxes) and embeds the CURRENT
 * sidecar verbatim. tests/test_hub_qol_navigator_sidecar.py::
 * test_committed_fixture_contains_the_current_sidecar is what keeps the two in
 * lockstep, so these browser assertions are testing the shipping file.
 *
 * The fixture ledgers live under tests/fixtures/ledgers/ and are served by the
 * same webServer that playwright starts (serve_local.py chdirs to the repo
 * root, so any repo path is fetchable). The ledgers the real page needs
 * (docs/strategy_hub/ledgers/) are NOT served anywhere yet - that is the
 * blocker documented in notes/zoo-hub-audit/2026-12-05-ledger-serving-patch.md,
 * and the last test below proves the sidecar degrades honestly when it 404s.
 */

const FIXTURE = '/tests/fixtures/hub_qol_fixture.html';
const LEDGER_DIR = '/tests/fixtures/ledgers';

type LedgerStub = { body?: string; status?: number };

async function stubLedgers(page: Page, files: Record<string, LedgerStub>) {
  await page.route(`${LEDGER_DIR}/**`, (route: Route) => {
    const name = route.request().url().split('/').pop() as string;
    const stub = files[name];
    if (stub === undefined) {
      route.fulfill({ status: 200, contentType: 'application/json', body: '{}' });
      return;
    }
    const isCsv = name.endsWith('.csv');
    route.fulfill({
      status: stub.status ?? 200,
      contentType: isCsv ? 'text/csv' : 'application/json',
      body: stub.body ?? '',
    });
  });
}

async function readLedgerCsv(name: string): Promise<string> {
  // node runs here (not the browser) so the stubs are byte-identical to the
  // committed fixture files rather than a hand-copied approximation.
  return fs.readFileSync(`tests/fixtures/ledgers/${name}`, 'utf8');
}

/** Click a hub row and wait for the hub's drilldown + the sidecar's ledger box.
 *  data-q is the hub's own lowercased search key and carries the row_id, which
 *  makes it a far safer selector than the escaped JSON in data-detail. */
async function openLedger(page: Page, rowId: string) {
  await page.locator(`#hub tr.row[data-q="${rowId.toLowerCase()}"]`).click();
  const drow = page.locator('#hub tr.drow');
  await expect(drow).toHaveCount(1);
  await expect(drow.locator('[data-qol="ledger"]')).toHaveCount(1);
  return drow;
}

test.describe('Strategy Hub QoL navigator (fixture-driven)', () => {
  test('boots cleanly and exposes the hubQol.nav API', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(`console: ${m.text()}`);
    });

    await page.goto(FIXTURE);

    // The sidecar runs inside the hub's own IIFE, where rows()/show() already
    // exist. A throw there would take the whole library with it, so "no page
    // errors" is the load-bearing assertion in this file.
    expect(errors, errors.join('\n')).toEqual([]);

    const api = await page.evaluate(() => (window as any).hubQol?.nav);
    expect(api, 'window.hubQol.nav missing - sidecar did not boot').toBeTruthy();
    expect(api.version).toMatch(/^2\d{3}-\d{2}-\d{2}\.\d+$/);
    expect(typeof api.safeName).toBe('function');
    // the fixture ships all 8 panels of the real page
    expect(api.panels().length).toBe(8);
    expect(api.ledgerRows).toBe(0);
  });

  test('two-level contents widget lists panels and their sections', async ({ page }) => {
    await page.goto(FIXTURE);

    const nav = page.locator('nav.qol-nav');
    await expect(nav).toBeVisible();
    await expect(nav.locator('[data-qol="nav-toggle"]')).toBeVisible();

    const panelButtons = nav.locator('[data-qol="toc"] > li [data-qol="panel"]');
    await expect(panelButtons).toHaveCount(8);

    // second level: sections were stamped with ids on the real headings
    const sections = nav.locator('[data-qol="toc"] > li [data-qol="sec"]');
    expect(await sections.count()).toBeGreaterThanOrEqual(6);

    const anchored = await page.evaluate(() =>
      Array.from(document.querySelectorAll('h2[data-qol-anchor],h3[data-qol-anchor]'))
        .map((h) => (h as HTMLElement).id));
    expect(anchored.length).toBeGreaterThanOrEqual(6);
    expect(anchored.every((id) => /^sec-/.test(id))).toBeTruthy();
  });

  test('a section click switches the owning tab and scrolls to the section', async ({ page }) => {
    await page.goto(FIXTURE); // boots on #overview

    // library is hidden at boot; jump to it through the contents widget
    const link = page
      .locator('nav.qol-nav [data-qol="toc"] > li [data-qol="sec"]')
      .filter({ hasText: /^Strategy Library/ })
      .first();
    await expect(link).toBeVisible();
    await link.click();

    await expect(page.locator('#tp-library')).toBeVisible();
    await expect(page.locator('#tp-overview')).toBeHidden();
    await expect(page.locator('#tabs button.on')).toHaveText(/Strategy Library/);
    // activatePanel delegates to the page's own handler, which owns the hash
    await expect(page).toHaveURL(/#library/);
  });

  test('drilldown loads the full ledger, verbatim from the CSV', async ({ page }) => {
    const csv = await readLedgerCsv('FX-TEST-NORMAL.csv');
    const manifest = await readLedgerCsv('manifest.json');
    await stubLedgers(page, {
      'manifest.json': { body: manifest },
      'FX-TEST-NORMAL.csv': { body: csv },
    });

    await page.goto(FIXTURE);
    const drow = await openLedger(page, 'FX-TEST-NORMAL');

    // the fetch target is derived, never guessed
    await expect(drow.locator('[data-qol="ledger-hdr"]')).toContainText(
      'row_id FX-TEST-NORMAL → ledgers/FX-TEST-NORMAL.csv');
    await expect(drow.locator('[data-qol="ledger-hdr"]')).toContainText('manifest n=3');

    await drow.locator('[data-qol="ledger-load"]').click();

    await expect(drow.locator('[data-qol="realized"]')).toHaveCount(1);
    await expect(drow.locator('[data-qol="ledger-missing"]')).toHaveCount(0);
    const table = drow.locator('[data-qol="ledger-table"]');
    await expect(table.locator('tbody tr')).toHaveCount(3);
    await expect(table.locator('th')).toHaveCount(14);

    // a quoted symbol (GBP"USD) survives the CSV round trip exactly once
    await expect(table).toContainText('GBP"USD');
    // the entry stamp the auditor asked for is present per trade
    await expect(table).toContainText('2026-02-03 14:30:00');
    await expect(table).toContainText('2026-02-03 09:30:00');

    // the realized/unrealized convention is spelled out next to the numbers
    await expect(drow.locator('[data-qol="foot"]')).toContainText('REALIZED');
    await expect(drow.locator('[data-qol="foot"]')).toContainText('net_pct =');

    // what the sidecar kept, for the Python guard tests
    const st = await page.evaluate(() => (window as any).hubQol.nav);
    expect(st.ledgerRows).toBe(3);
    expect(st.lastLedgerCsv).toBe(csv);
  });

  test('a hostile row_id fetches the file Python would have written', async ({ page }) => {
    // row_id "a/b.c d" -> safe_name -> a_b_c_d.csv. If the JS port drifts from
    // tools/hub_ledger_export.py:124 this request never matches and the reader
    // silently gets the truncated sample instead of the ledger.
    const csv = await readLedgerCsv('a_b_c_d.csv');
    const manifest = await readLedgerCsv('manifest.json');
    const asked: string[] = [];
    page.on('request', (r) => {
      if (r.url().includes(`${LEDGER_DIR}/`)) asked.push(r.url().split('/').pop() as string);
    });
    await stubLedgers(page, {
      'manifest.json': { body: manifest },
      'a_b_c_d.csv': { body: csv },
    });

    await page.goto(FIXTURE);
    const drow = await openLedger(page, 'a/b.c d');
    await drow.locator('[data-qol="ledger-load"]').click();

    await expect(drow.locator('[data-qol="ledger-table"] tbody tr')).toHaveCount(1);
    expect(asked).toContain('a_b_c_d.csv');
    expect(asked).not.toContain('a/b.c d.csv');
  });

  test('an unservable ledger falls back to the inline sample and says so', async ({ page }) => {
    const manifest = await readLedgerCsv('manifest.json');
    await stubLedgers(page, {
      'manifest.json': { body: manifest },
      'MISSING-LEDGER-ROW.csv': { status: 404, body: 'no route for ledgers/' },
    });

    await page.goto(FIXTURE);
    const drow = await openLedger(page, 'MISSING-LEDGER-ROW');
    await drow.locator('[data-qol="ledger-load"]').click();

    const warn = drow.locator('[data-qol="ledger-missing"]');
    await expect(warn).toHaveCount(1);
    // honest about what it is showing: at most the 5 inline sample trades
    await expect(warn).toContainText('Full ledger not served at this origin');
    await expect(warn).toContainText('at most 5 trades');
    await expect(drow.locator('[data-qol="ledger-table"] tbody tr')).toHaveCount(5);
    await expect(drow.locator('[data-qol="foot"]')).toContainText('sample only');
  });

  test('a ledger whose stamps cannot reproduce the entry bar is flagged', async ({ page }) => {
    const csv = await readLedgerCsv('STAMP-UNKNOWN-ROW.csv');
    const manifest = await readLedgerCsv('manifest.json');
    await stubLedgers(page, {
      'manifest.json': { body: manifest },
      'STAMP-UNKNOWN-ROW.csv': { body: csv },
    });

    await page.goto(FIXTURE);
    const drow = await openLedger(page, 'STAMP-UNKNOWN-ROW');
    await drow.locator('[data-qol="ledger-load"]').click();

    // this is the hub's real defect class: 31 rows carry stamp_kind unknown,
    // so their clustered t / n_clusters cannot be re-derived from the ledger
    const warn = drow.locator('[data-qol="stamp-warn"]');
    await expect(warn).toHaveCount(1);
    await expect(warn).toContainText('2 of 2 trades carry stamp_kind unknown/none');
    await expect(warn).toContainText('cannot be re-derived');
    // and the numbers are still shown - the warning is not a suppression
    await expect(drow.locator('[data-qol="ledger-table"] tbody tr')).toHaveCount(2);
  });

  test('manifest n disagreeing with the served CSV is a visible warning', async ({ page }) => {
    const csv = await readLedgerCsv('FX-TEST-NORMAL.csv');
    const manifest = JSON.parse(await readLedgerCsv('manifest.json'));
    manifest.row_id['FX-TEST-NORMAL'].n = 99; // one side is stale
    await stubLedgers(page, {
      'manifest.json': { body: JSON.stringify(manifest) },
      'FX-TEST-NORMAL.csv': { body: csv },
    });

    await page.goto(FIXTURE);
    const drow = await openLedger(page, 'FX-TEST-NORMAL');
    await drow.locator('[data-qol="ledger-load"]').click();

    const warn = drow.locator('[data-qol="count-mismatch"]');
    await expect(warn).toHaveCount(1);
    await expect(warn).toContainText('n=99');
    await expect(warn).toContainText('3 trade rows');
  });

  test('column sort is stable and reversible', async ({ page }) => {
    const csv = await readLedgerCsv('FX-TEST-NORMAL.csv');
    const manifest = await readLedgerCsv('manifest.json');
    await stubLedgers(page, {
      'manifest.json': { body: manifest },
      'FX-TEST-NORMAL.csv': { body: csv },
    });

    await page.goto(FIXTURE);
    const drow = await openLedger(page, 'FX-TEST-NORMAL');
    await drow.locator('[data-qol="ledger-load"]').click();

    const firstSym = () =>
      drow.locator('[data-qol="ledger-table"] tbody tr td').nth(6).innerText();
    const before = await firstSym();

    await drow.locator('th[data-qol="th"][data-col="symbol"]').click();
    const sorted = await firstSym();
    await expect(drow.locator('th[data-col="symbol"].qol-sa')).toHaveCount(1);

    await drow.locator('th[data-qol="th"][data-col="symbol"]').click();
    await expect(drow.locator('th[data-col="symbol"].qol-sd')).toHaveCount(1);
    // ascending then descending must not lose or duplicate rows
    await expect(drow.locator('[data-qol="ledger-table"] tbody tr')).toHaveCount(3);
    expect(sorted).not.toBe(before);
  });

  test('Live Signals is labelled unrealized, ledgers are labeled realized', async ({ page }) => {
    await page.goto(FIXTURE);
    await page.locator('#tabs button[data-t="livesig"]').click();

    const note = page.locator('#tp-livesig [data-qol="livesig-note"]');
    await expect(note).toHaveCount(1);
    await expect(note.locator('[data-qol="unrealized"]')).toHaveCount(1);
    await expect(note).toContainText('unrealized / mark-to-market');
    // and it points at where the realized numbers actually live
    await expect(note).toContainText('Strategy Library');
  });

  test('a TL;DR repeated across panels is marked as one claim, not N', async ({ page }) => {
    await page.goto(FIXTURE);

    const dupes = page.locator('.tldr [data-qol="dupe"]');
    await expect(dupes).toHaveCount(2);
    await expect(dupes.first()).toContainText('same text also appears on');
    await expect(dupes.first()).toContainText('2 copies of this claim');
    await expect(dupes.first()).toContainText('Nothing has been removed or reworded');
  });

  test('the export covers every data-detail key, attribute columns included', async ({ page }) => {
    const downloads: string[] = [];
    page.on('download', (d) => downloads.push(d.suggestedFilename()));

    await page.goto(FIXTURE);
    await page.locator('[data-qol="export-all"]').click();
    await expect
      .poll(() => page.evaluate(() => (window as any).hubQol.nav.lastDetailCols))
      .toBeGreaterThan(50);
    expect(downloads.length).toBe(1);

    // filtered rows only: search narrows the table, the export follows
    await page.locator('#hubsearch').fill('stamp-unknown');
    await page.locator('[data-qol="export-copy"]').click();
    const csv = await page.evaluate(() => (window as any).hubQol.nav.lastDetailCsv);
    const lines = csv.trim().split('\n');
    expect(lines.length).toBe(2); // header + the single visible row
    const header = lines[0];
    expect(header).toContain('"@name"');
    expect(header).toContain('"data_snapshot_sha256"');
    expect(header).toContain('"stamp_mix"');
    expect(header).toContain('"open_pick"');
    // every fixture row_id except the one still visible must be absent
    expect(csv).toContain('STAMP-UNKNOWN-ROW');
    expect(csv).not.toContain('MISSING-LEDGER-ROW');
  });
});
