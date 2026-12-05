"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { after, afterEach, before, describe, test } = require("node:test");
const { chromium } = require("playwright");
const audit = require("../docs/strategy_hub/audit.js");

const root = path.resolve(__dirname, "..");
const auditPage = path.join(root, "docs/strategy_hub/audit_workspace.html");
const fixtureStrategies = [
  {
    agent: "alpha",
    id: "A-1",
    name: "Alpine rule",
    asset_class: "ETF",
    side: "LONG",
    status: "CANDIDATE",
    rule: "<img src=x onerror=alert(1)> threshold test",
    falsifier: "Mean net is not positive",
    data_source: "fixture bars",
    cost_bps_rt: 12,
    required_n: 100,
    evidence: { n: 9, wr: "not numeric", mean_net_pct: null, t: 1.2, pf: 0 },
    code_path: "alpha/strategy.py",
    source_doc: "docs/a.md",
    engine_path: "alpha/measure.py"
  },
  {
    agent: "beta",
    id: "B-2",
    name: "Blocked example",
    asset_class: "FOREX",
    side: "BOTH",
    status: "BLOCKED_ON_DATA",
    rule: "No rule evidence yet",
    falsifier: "",
    implementation_state: "IMPLEMENTED",
    code_path: "../outside.py",
    source_doc: "",
    engine_path: "../measurement.py"
  }
];

function fixtureRow(index, overrides) {
  const date = index === 0 ? "2026-03-08 06:30" : index === 1 ? "2026-07-01 12:00" : "2026-12-03";
  const stampKind = index < 2 ? "intraday" : "date_only";
  return {
    trade_id: `alpha:A-1:${index}`,
    agent: "alpha",
    row_id: "A-1",
    row: "Alpine rule",
    symbol: index === 204 ? "ROW-204" : `SYM-${index}`,
    side: index % 2 ? "SHORT" : "LONG",
    entry_utc: date,
    entry_et: "",
    exit_utc: date,
    exit_et: "",
    hold_days: "1",
    gross_pct: "1.25",
    net_pct: index === 0 ? "-2.5" : "0.5",
    cost_bps_rt: "12",
    exit_reason: index === 1 ? "stop_loss" : index === 2 ? "TARGET_HIT" : "TIME",
    tier: "BACKTEST",
    tp: index === 0 ? "" : "100",
    sl: index === 0 ? "" : "90",
    tie_break: "",
    stamp_kind: stampKind,
    ...overrides
  };
}

const fixtureTrades = Array.from({ length: 205 }, (_, index) => fixtureRow(index));
fixtureTrades.push(fixtureRow(205, {
  trade_id: "unknown:row:0",
  agent: "unmatched",
  row_id: "ROW-X",
  symbol: "=2+2",
  row: "Unknown strategy",
  stamp_kind: "not_recorded",
  entry_utc: "2026-12-01T00:00:00Z"
}));
fixtureTrades.push(fixtureRow(206, {
  trade_id: "beta:B-2:0",
  agent: "beta",
  row_id: "B-2",
  row: "Blocked example",
  symbol: "EURUSD"
}));

const headers = Object.keys(fixtureTrades[0]);
let server;
let browser;
let baseUrl;
let jsonFailures = 0;
let csvFailures = 0;
let jsonRequests = 0;
let csvRequests = 0;
let useRepositoryData = false;
let useOptionalEvidenceColumns = false;

describe("Strategy Hub audit workspace", { concurrency: false }, () => {

function resetServerState() {
  jsonFailures = 0;
  csvFailures = 0;
  jsonRequests = 0;
  csvRequests = 0;
  useRepositoryData = false;
  useOptionalEvidenceColumns = false;
}

function send(response, status, contentType, body) {
  response.writeHead(status, { "content-type": contentType, "cache-control": "no-store" });
  response.end(body);
}

before(async () => {
  server = http.createServer((request, response) => {
    const requestPath = new URL(request.url, "http://localhost").pathname;
    if (requestPath.endsWith("/strategies_hub.json")) {
      jsonRequests += 1;
      if (jsonFailures > 0) {
        jsonFailures -= 1;
        send(response, 503, "application/json", JSON.stringify({ error: "fixture snapshot failure" }));
      } else if (useRepositoryData) {
        send(response, 200, "application/json", fs.readFileSync(path.join(root, "docs/strategy_hub/strategies_hub.json")));
      } else {
        send(response, 200, "application/json", JSON.stringify({
          generated_at: new Date().toISOString(),
          count: fixtureStrategies.length,
          closed_trade_count: fixtureTrades.length,
          strategies: fixtureStrategies,
          open_picks: [{
            agent: "unmatched", row_id: "ROW-X", row: "Unknown strategy",
            symbol: "X", side: "LONG", entry_ts: "2026-12-03T16:00:00",
            entry_px: null, tp: null, sl: null
          }]
        }));
      }
      return;
    }
    if (requestPath.endsWith("/trade_log.csv")) {
      csvRequests += 1;
      if (csvFailures > 0) {
        csvFailures -= 1;
        send(response, 503, "text/plain", "fixture ledger failure");
      } else if (useRepositoryData) {
        send(response, 200, "text/csv; charset=utf-8", fs.readFileSync(path.join(root, "docs/strategy_hub/trade_log.csv")));
      } else {
        const rows = useOptionalEvidenceColumns
          ? fixtureTrades.map((row) => ({
            ...row,
            entry_px: row.agent === "alpha" ? "100" : "",
            exit_px: row.agent === "alpha" ? "101" : "",
            data_source: row.agent === "alpha" ? "fixture-bars" : ""
          }))
          : fixtureTrades;
        const content = audit.serializeCSV(rows, Object.keys(rows[0]));
        response.writeHead(200, {
          "content-type": "text/csv; charset=utf-8",
          "cache-control": "no-store",
          "last-modified": "Fri, 04 Dec 2026 12:00:00 GMT"
        });

        response.end(content);
      }
      return;
    }
    const relative = requestPath.replace(/^\/+/, "");
    const file = path.resolve(root, relative);
    if (!file.startsWith(`${root}${path.sep}`) && file !== root) return send(response, 403, "text/plain", "forbidden");
    if (!fs.existsSync(file) || !fs.statSync(file).isFile()) return send(response, 404, "text/plain", "not found");
    const type = file.endsWith(".html") ? "text/html; charset=utf-8"
      : file.endsWith(".js") ? "text/javascript; charset=utf-8"
        : file.endsWith(".css") ? "text/css; charset=utf-8" : "application/octet-stream";
    send(response, 200, type, fs.readFileSync(file));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({ headless: true });
});

after(async () => {
  if (browser) await browser.close();
  if (server) await new Promise((resolve) => server.close(resolve));
});

afterEach(() => resetServerState());

async function openPage() {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  await page.goto(`${baseUrl}/docs/strategy_hub/audit_workspace.html`);
  await page.locator('#snapshot-status[data-state="fresh"]').waitFor();
  return page;
}

test("parses BOM, escaped quotes, commas, multiline cells, and rejects malformed quoting", () => {
  const parsed = audit.parseCSV('\uFEFFid,note\r\n1,"first, line\r\nsecond ""quoted"" line"\r\n');
  assert.deepEqual(parsed.headers, ["id", "note"]);
  assert.equal(parsed.rows[0].note, 'first, line\r\nsecond "quoted" line');
  assert.throws(() => audit.parseCSV('id,note\n1,"unterminated'), /Unterminated quoted/);
  assert.throws(() => audit.parseCSV('id,note\n1,bad"quote'), /Unexpected quote/);
});

test("joins only unique strategy keys and leaves missing or ambiguous matches unresolved", () => {
  const index = audit.buildStrategyIndex([
    { agent: "Alpha", id: "A-1" },
    { agent: "alpha", id: "A-1" },
    { agent: "beta", id: "B-2" }
  ]);
  assert.equal(index.resolve("BETA", "b-2").strategy.agent, "beta");
  assert.equal(index.resolve("alpha", "A-1"), null);
  assert.equal(index.resolve("missing", "id"), null);
  assert.equal(index.duplicateKeys.length, 1);
});

test("filters the complete dataset and exports matching rows with spreadsheet formula defense", () => {
  const rows = fixtureTrades.map((row) => ({ ...row, asset_class: "ETF", _strategy_key: "alpha\u001fa-1" }));
  const lateMatch = audit.filterTrades(rows, { symbol: "row-204" });
  assert.equal(lateMatch.length, 1);
  assert.equal(lateMatch[0].trade_id, "alpha:A-1:204");
  const lateExport = audit.parseCSV(audit.serializeCSV(lateMatch, ["trade_id", "symbol"]));
  assert.deepEqual(lateExport.rows.map((row) => row.trade_id), ["alpha:A-1:204"]);
  assert.equal(audit.filterTrades(rows, { precision: "date_only" }).length, 204);

  const exported = audit.serializeCSV([
    { symbol: "=2+2", note: "@SUM(A1:A2)", net_pct: "-2.5", memo: "-1+2" },
    { symbol: "ordinary", note: "line one\nline two", net_pct: "0.5", memo: "-2.5e3" }
  ], ["symbol", "note", "net_pct", "memo"]);
  assert.match(exported, /'=2\+2/);
  assert.match(exported, /'@SUM/);
  assert.match(exported, /,-2\.5/);
  assert.match(exported, /'-1\+2/);
  assert.match(exported, /,-2\.5e3/);
  assert.match(exported, /"line one\nline two"/);
  const roundTrip = audit.parseCSV(exported);
  assert.equal(roundTrip.rows.length, 2);
  assert.equal(roundTrip.rows[0].symbol, "'=2+2");
  assert.equal(audit.exportHeaders(["trade_id", "asset_class", "symbol", "asset_class"]).filter((header) => header === "asset_class").length, 1);
});

test("export escapes nonnumeric minus-prefixed formulas but preserves negative scientific notation", () => {
  const csv = audit.serializeCSV([{ value: "-1+2" }, { value: "-2.5e3" }], ["value"]);
  const rows = audit.parseCSV(csv).rows;
  assert.equal(rows[0].value, "'-1+2");
  assert.equal(rows[1].value, "-2.5e3");
});

test("keeps dates date-only and formats actual instants with Eastern DST abbreviations", () => {
  assert.equal(audit.formatStamp("2026-12-03", "date_only", false), "2026-12-03");
  assert.equal(audit.formatStamp("2026-12-03", "date_only", true), "2026-12-03");
  assert.doesNotMatch(audit.formatStamp("2026-12-03", "date_only", true), /\d{1,2}:\d{2}/);
  assert.equal(audit.formatStamp("2026-03-08 06:30", "intraday", false, true), "2026-03-08 06:30 UTC");
  assert.match(audit.formatStamp("2026-03-08 06:30", "intraday", true, true), /EST$/);
  assert.match(audit.formatStamp("2026-01-15 16:00", "intraday", true, true), /EST$/);
  assert.match(audit.formatStamp("2026-07-15 16:00", "intraday", true, true), /EDT$/);
  assert.match(audit.formatStamp("2026-07-15T16:00:00Z", "unknown", true), /^Unknown precision · 2026-07-15$/);
  assert.equal(audit.formatStamp("2026-12-03T16:00:00", "intraday", true), "Unknown timezone · 2026-12-03T16:00:00");
  assert.equal(audit.parseUtcInstant("2026-12-03T16:00:00"), null);
  assert.equal(audit.parseUtcInstant("2026-12-03T16:00:00", true).toISOString(), "2026-12-03T16:00:00.000Z");
});

test("allows only repository-safe source links and treats non-numeric metrics as unavailable", () => {
  assert.equal(audit.safeRepositoryPath("alpha/strategy.py"), true);
  assert.equal(audit.safeRepositoryPath(".github/workflows/check.yml"), true);
  assert.equal(audit.safeRepositoryUrl("../outside.py"), null);
  assert.equal(audit.safeRepositoryUrl("docs/a.md;https://evil.example"), null);
  assert.match(audit.safeRepositoryUrl("alpha/strategy.py"), /github\.com\/eltonaguiar\/findtorontoevents_antigravity\.ca\/blob\/main\/alpha\/strategy\.py$/);
  assert.equal(audit.numberDisplay(null), "Unavailable");
  assert.equal(audit.numberDisplay("not numeric"), "Unavailable");
  assert.equal(audit.numberDisplay("   "), "Unavailable");
  assert.equal(audit.numberDisplay(0), "0");
});

test("tabs are keyboard accessible and the CSV is requested only after explicit load", async () => {
  const page = await openPage();
  try {
    await page.locator("#overview-open-picks").getByText("Unknown timezone · 2026-12-03T16:00:00", { exact: true }).waitFor();
    assert.equal(await page.getByRole("link", { name: /Peer-canonical cross-class audit/ }).getAttribute("href"), "audit_redesign.html");
    assert.equal(await page.getByRole("link", { name: /Hermes drilldown/ }).getAttribute("href"), "drilldown_v4.html");
    const tabs = page.getByRole("tab");
    assert.equal(await tabs.count(), 4);
    assert.equal(await page.getByRole("tab", { name: "Overview" }).getAttribute("aria-selected"), "true");
    await page.getByRole("tab", { name: "Overview" }).focus();
    await page.keyboard.press("ArrowRight");
    assert.equal(await page.getByRole("tab", { name: "Strategy Library" }).getAttribute("aria-selected"), "true");
    await page.getByRole("tab", { name: "Trade Ledger" }).click();
    assert.equal(csvRequests, 0);
    await page.getByRole("button", { name: "Load full ledger" }).click();
    await page.getByText("Page 1 of 3", { exact: true }).waitFor();
    assert.equal(csvRequests, 1);
    assert.equal(await page.locator("#ledger-rows tr").count(), 100);
    await page.getByRole("button", { name: "Next" }).click();
    assert.equal(await page.locator("#ledger-rows tr").count(), 100);
    await page.getByRole("button", { name: "Next" }).click();
    assert.equal(await page.locator("#ledger-rows tr").count(), 7);
    await page.getByLabel("Symbol").fill("ROW-204");
    assert.equal(await page.locator("#ledger-rows tr").count(), 1);
    await page.getByText("alpha:A-1:204", { exact: true }).waitFor();
    assert.match(await page.locator("#ledger-state").textContent(), /207 CSV rows/);

    await page.evaluate(() => {
      URL.createObjectURL = (blob) => { window.__auditExportBlob = blob; return "blob:captured"; };
      URL.revokeObjectURL = () => {};
      HTMLAnchorElement.prototype.click = function captureDownload() { window.__auditExportName = this.download; };
    });
    await page.getByRole("button", { name: "Export matching rows" }).click();
    assert.equal(await page.evaluate(() => window.__auditExportName), "strategy-hub-matching-trades.csv");
    const filteredExport = audit.parseCSV(await page.evaluate(() => window.__auditExportBlob.text()));
    assert.equal(filteredExport.rows.length, 1);
    assert.equal(filteredExport.rows[0].trade_id, "alpha:A-1:204");
    assert.equal(filteredExport.rows[0].asset_class, "ETF");

    await page.getByLabel("Symbol").fill("=2+2");
    assert.equal(await page.locator("#ledger-rows tr").count(), 1);
    await page.getByRole("button", { name: "Export matching rows" }).click();
    const formulaSafeExport = audit.parseCSV(await page.evaluate(() => window.__auditExportBlob.text()));
    assert.equal(formulaSafeExport.rows[0].symbol, "'=2+2");
    assert.equal(formulaSafeExport.rows[0].asset_class, "Unknown");
  } finally {
    await page.close();
  }
});

test("strategy detail separates references, displays missing data, and audit issues drill into affected strategies", async () => {
  const page = await openPage();
  try {
    await page.getByRole("tab", { name: "Strategy Library" }).click();
    await page.getByRole("button", { name: /alpha A-1 detail/i }).click();
    const detail = page.getByLabel("Strategy detail");
    await detail.getByText("UNKNOWN · no verified implementation state supplied.", { exact: false }).waitFor();
    assert.equal(await detail.locator("img").count(), 0);
    assert.equal(await detail.getByText("<img src=x onerror=alert(1)> threshold test", { exact: true }).count(), 1);
    assert.equal(await detail.getByText("Unavailable", { exact: true }).count(), 2);
    const links = await detail.locator("a").all();
    assert.equal(links.length, 3);
    assert.match(await links[0].getAttribute("href"), /github\.com\/eltonaguiar\/findtorontoevents_antigravity\.ca\/blob\/main\/alpha\/strategy\.py$/);
    assert.equal(await links[0].getAttribute("rel"), "noopener noreferrer");
    assert.equal(await detail.getByText(/unresolved path; not linked/).count(), 0);

    await detail.getByRole("button", { name: "View this strategy’s trades" }).click();
    assert.equal(await page.getByRole("tab", { name: "Trade Ledger" }).getAttribute("aria-selected"), "true");
    await page.getByRole("button", { name: "Load full ledger" }).click();
    await page.getByText("Loaded 207 CSV rows", { exact: false }).waitFor();
    assert.equal(await page.locator("#ledger-class").inputValue(), "ETF");
    assert.equal(await page.locator("#ledger-strategy").inputValue(), "alpha\u001fa-1");
    assert.equal(await page.locator("#ledger-rows tr").count(), 100);
    assert.match(await page.locator("#ledger-count").textContent(), /^205 matching rows/);

    await page.getByRole("tab", { name: "Audit & Evidence" }).click();
    const missingDocs = page.locator(".audit-group").filter({ hasText: "Documentation / specification reference missing" });
    await missingDocs.locator("summary").first().click();
    await missingDocs.getByText("Show affected strategies (1)", { exact: true }).click();
    await missingDocs.getByRole("button", { name: /B-2/ }).click();
    assert.equal(await page.getByRole("tab", { name: "Strategy Library" }).getAttribute("aria-selected"), "true");
    const blockedDetail = page.getByLabel("Strategy detail");
    await blockedDetail.getByText("Blocked example", { exact: true }).waitFor();
    assert.match(await blockedDetail.textContent(), /unresolved path; not linked/);
    assert.equal(await blockedDetail.locator("a").count(), 0);
  } finally {
    await page.close();
  }
});

test("JSON and CSV failures are visible and retryable; unresolved asset class stays Unknown", async () => {
  jsonFailures = 1;
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  await page.goto(`${baseUrl}/docs/strategy_hub/audit_workspace.html`);
  try {
    await page.getByRole("alert").getByText(/Could not load strategies_hub\.json/).waitFor();
    assert.equal(jsonRequests, 1);
    await page.getByRole("button", { name: "Retry snapshot" }).click();
    await page.locator('#snapshot-status[data-state="fresh"]').waitFor();
    assert.equal(jsonRequests, 2);

    await page.getByRole("tab", { name: "Trade Ledger" }).click();
    csvFailures = 1;
    await page.getByRole("button", { name: "Load full ledger" }).click();
    await page.getByRole("alert").getByText(/Could not load or parse trade_log\.csv/).waitFor();
    assert.equal(csvRequests, 1);
    await page.getByRole("button", { name: "Retry ledger" }).click();
    await page.getByText("Page 1 of 3", { exact: true }).waitFor();
    assert.equal(csvRequests, 2);
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("button", { name: "Next" }).click();
    const unknownRow = page.locator("#ledger-rows tr").filter({ hasText: "unknown:row:0" });
    assert.equal(await unknownRow.count(), 1);
    assert.equal(await unknownRow.locator("td").nth(1).textContent(), "Unknown");
  } finally {
    await page.close();
  }
});

test("audit issue counts and affected strategy links agree for snapshot and ledger gaps", async () => {
  const page = await openPage();
  try {
    await page.getByRole("tab", { name: "Audit & Evidence" }).click();
    const proof = page.locator(".audit-group").filter({ hasText: "Implementation proof state" });
    assert.equal(await proof.locator(".issue-count").textContent(), "1");
    assert.equal(await proof.locator(".affected-list button").count(), 1);
    const proofLinks = (await proof.locator(".affected-list button").allTextContents()).join(" ");
    assert.match(proofLinks, /A-1/);
    assert.doesNotMatch(proofLinks, /B-2/);

    const unsafe = page.locator(".audit-group").filter({ hasText: "Source reference path unresolved" });
    assert.equal(await unsafe.locator(".issue-count").textContent(), "1");
    assert.equal(await unsafe.locator(".affected-list button").count(), 1);
    assert.match((await unsafe.locator(".affected-list button").first().textContent()), /B-2/);

    await page.getByRole("tab", { name: "Trade Ledger" }).click();
    await page.getByRole("button", { name: "Load full ledger" }).click();
    await page.getByText("Loaded 207 CSV rows", { exact: false }).waitFor();
    await page.getByRole("tab", { name: "Audit & Evidence" }).click();

    const entryPrice = page.locator(".audit-group").filter({ hasText: "Entry price not supplied" });
    assert.equal(await entryPrice.locator(".issue-count").textContent(), "207");
    assert.match(await entryPrice.textContent(), /header does not include entry_px/i);
    assert.match(await entryPrice.textContent(), /1 affected row has no unique strategy match/i);
    assert.equal(await entryPrice.locator(".affected-list button").count(), 2);

    const exitPrice = page.locator(".audit-group").filter({ hasText: "Exit price not supplied" });
    assert.equal(await exitPrice.locator(".issue-count").textContent(), "207");
    assert.match(await exitPrice.textContent(), /header does not include exit_px/i);
    assert.equal(await exitPrice.locator(".affected-list button").count(), 2);

    const provenance = page.locator(".audit-group").filter({ hasText: "Trade provenance not supplied" });
    assert.equal(await provenance.locator(".issue-count").textContent(), "207");
    assert.match(await provenance.textContent(), /none of the recognized provenance fields/i);
    assert.equal(await provenance.locator(".affected-list button").count(), 2);

    const brackets = page.locator(".audit-group").filter({ hasText: "Bracket evidence incomplete" });
    assert.equal(await brackets.locator(".issue-count").textContent(), "2");
    assert.match(await brackets.textContent(), /STOP_LOSS/i);
    assert.match(await brackets.textContent(), /TARGET_HIT/i);
    assert.equal(await brackets.locator(".affected-list button").count(), 1);
    assert.match(await brackets.locator(".affected-list button").first().textContent(), /A-1/);
  } finally {
    await page.close();
  }
});

test("ledger issue counts follow available price and provenance columns", async () => {
  useOptionalEvidenceColumns = true;
  const page = await openPage();
  try {
    await page.getByRole("tab", { name: "Trade Ledger" }).click();
    await page.getByRole("button", { name: "Load full ledger" }).click();
    await page.getByText("Loaded 207 CSV rows", { exact: false }).waitFor();
    await page.getByRole("tab", { name: "Audit & Evidence" }).click();

    const entryPrice = page.locator(".audit-group").filter({ hasText: "Entry price not supplied" });
    assert.equal(await entryPrice.locator(".issue-count").textContent(), "2");
    assert.match(await entryPrice.textContent(), /2 loaded rows are missing entry_px/i);
    assert.match(await entryPrice.textContent(), /1 affected row has no unique strategy match/i);
    assert.equal(await entryPrice.locator(".affected-list button").count(), 1);
    assert.match(await entryPrice.locator(".affected-list button").first().textContent(), /B-2/);

    const provenance = page.locator(".audit-group").filter({ hasText: "Trade provenance not supplied" });
    assert.equal(await provenance.locator(".issue-count").textContent(), "2");
    assert.match(await provenance.textContent(), /data_source/i);
    assert.equal(await provenance.locator(".affected-list button").count(), 1);
    assert.match(await provenance.locator(".affected-list button").first().textContent(), /B-2/);
  } finally {
    await page.close();
  }
});

test("loads the current repository snapshot and its complete CSV without mutating either input", async () => {
  useRepositoryData = true;
  const page = await browser.newPage();
  page.setDefaultTimeout(10000);
  await page.goto(`${baseUrl}/docs/strategy_hub/audit_workspace.html`);
  try {
    await page.waitForFunction(() => {
      const state = document.querySelector("#snapshot-status")?.dataset.state;
      return state && state !== "loading";
    });
    assert.match(await page.locator("#strategy-count").textContent(), /^156 of 156 strategies$/);
    await page.getByRole("tab", { name: "Trade Ledger" }).click();
    assert.equal(csvRequests, 0);
    await page.getByRole("button", { name: "Load full ledger" }).click();
    await page.getByText("Loaded 4489 CSV rows", { exact: false }).waitFor();
    assert.equal(csvRequests, 1);
    assert.equal(await page.locator("#ledger-rows tr").count(), 100);
    assert.equal(await page.getByText("4489 matching rows", { exact: false }).count(), 1);
    assert.equal(await page.locator("#ledger-rows td").nth(1).textContent(), "ETF");
    const unresolved = page.locator(".audit-group").filter({ hasText: "Asset-class join unresolved" });
    assert.equal(await unresolved.locator(".issue-count").textContent(), "0");
  } finally {
    await page.close();
  }
});

});
