"use strict";
// Unit tests for the R1 P/L quarantine display helper in audit_dashboard/funds.html
// (sanitization audit 2026-12-19, research/hub_sanitization_2026-12-19.md).
//
// The helper (PNL_CLAMP_* / pnlBoundsForPick / quarantinePnl / formatPnlDisplay)
// is extracted verbatim from funds.html so this file tests the shipped code,
// not a copy. Run: node tests/funds_pnl_quarantine.test.js

const fs = require("fs");
const path = require("path");

const html = fs.readFileSync(
  path.join(__dirname, "..", "audit_dashboard", "funds.html"),
  "utf8"
);

function extractFn(name) {
  const start = html.indexOf(`function ${name}(`);
  if (start < 0) throw new Error(`function ${name} not found in funds.html`);
  let depth = 0;
  let end = -1;
  for (let i = html.indexOf("{", start); i < html.length; i++) {
    if (html[i] === "{") depth++;
    else if (html[i] === "}") {
      depth--;
      if (depth === 0) { end = i + 1; break; }
    }
  }
  if (end < 0) throw new Error(`unterminated function ${name}`);
  return html.slice(start, end);
}

const constSrc = html.match(
  /const PNL_CLAMP_CRYPTO = \[[^\]]*\];\s*const PNL_CLAMP_NON_CRYPTO = \[[^\]]*\];/
);
if (!constSrc) throw new Error("PNL_CLAMP bounds not found in funds.html");

// fmt() stub: same behaviour as funds.html (null/NaN -> "-").
const fmt = (v, d = 1) => (v != null && !isNaN(v) ? Number(v).toFixed(d) : "-");

const { pnlBoundsForPick, quarantinePnl, formatPnlDisplay } = new Function(
  "fmt",
  `${constSrc[0]}\n${extractFn("pnlBoundsForPick")}\n${extractFn("quarantinePnl")}\n${extractFn("formatPnlDisplay")}\n` +
    `return { pnlBoundsForPick, quarantinePnl, formatPnlDisplay };`
)(fmt);

let pass = 0;
let fail = 0;
function check(name, cond, extra) {
  if (cond) { pass++; console.log(`ok   ${name}`); }
  else { fail++; console.log(`FAIL ${name}${extra ? " :: " + extra : ""}`); }
}
const plain = (v) => JSON.stringify(v);

// --- bounds mirror the writer (pnl_ingest_sanity.py L12/L14) ---
check("crypto bounds = (-99, 500)", plain(pnlBoundsForPick({ asset_class: "CRYPTO" })) === "[-99,500]");
check("MEME bounds = crypto", plain(pnlBoundsForPick({ asset_class: "MemeCoin" })) === "[-99,500]"
  || plain(pnlBoundsForPick({ asset_class: "MEME" })) === "[-99,500]");
check("non-crypto bounds = (-100, 200)", plain(pnlBoundsForPick({ asset_class: "EQUITY" })) === "[-100,200]");
check("USDT symbol falls back to crypto bounds", plain(pnlBoundsForPick({ symbol: "XYZUSDT" })) === "[-99,500]");

// --- exactly at the bound: kept (writer clamps only strictly outside) ---
check("crypto +500 exactly: kept", quarantinePnl(500, { asset_class: "CRYPTO" }).quarantined === false);
check("crypto -99 exactly: kept", quarantinePnl(-99, { asset_class: "CRYPTO" }).quarantined === false);
check("non-crypto +200 exactly: kept", quarantinePnl(200, { asset_class: "EQUITY" }).quarantined === false);
check("non-crypto -100 exactly: kept", quarantinePnl(-100, { asset_class: "EQUITY" }).quarantined === false);

// --- over the bound: quarantined, pnl null, raw preserved ---
const over = quarantinePnl(500.01, { asset_class: "CRYPTO" });
check("crypto +500.01: quarantined, pnl null", over.quarantined === true && over.pnl === null);
check("crypto over-bound: preSanitizer preserved", over.preSanitizer === 500.01);
check("crypto +253403 (audit symptom): quarantined",
  quarantinePnl(253403, { asset_class: "CRYPTO" }).quarantined === true);
check("non-crypto +200.01: quarantined", quarantinePnl(200.01, { asset_class: "EQUITY" }).quarantined === true);
check("non-crypto +250 (inside crypto bound, outside equity): quarantined",
  quarantinePnl(250, { asset_class: "EQUITY" }).quarantined === true);
check("crypto +250: kept", quarantinePnl(250, { asset_class: "CRYPTO" }).quarantined === false);

// --- negative bound ---
check("crypto -99.01: quarantined", quarantinePnl(-99.01, { asset_class: "CRYPTO" }).quarantined === true);
check("crypto -99.01: preSanitizer preserved", quarantinePnl(-99.01, { asset_class: "CRYPTO" }).preSanitizer === -99.01);
check("non-crypto -100.01: quarantined", quarantinePnl(-100.01, { asset_class: "EQUITY" }).quarantined === true);
check("non-crypto -100: kept (bound is closed)", quarantinePnl(-100, { asset_class: "EQUITY" }).quarantined === false);

// --- null / unparseable input: plain null, NOT quarantined ---
for (const bad of [null, undefined, "", "abc", NaN, Infinity]) {
  const q = quarantinePnl(bad, { asset_class: "CRYPTO" });
  check(`null-ish input ${String(bad)}: pnl null, not quarantined`,
    q.pnl === null && q.quarantined === false && q.preSanitizer === null);
}
check("formatPnlDisplay(null) = em dash", formatPnlDisplay(null, {}).html === "—");

// --- display formatting ---
check("in-bounds formats signed %", formatPnlDisplay(12.5, { asset_class: "EQUITY" }).html === "+12.50%");
check("negative in-bounds formats %", formatPnlDisplay(-3.25, { asset_class: "EQUITY" }).html === "-3.25%");
const disp = formatPnlDisplay(253403, { asset_class: "CRYPTO" });
check("quarantined display has chip, not raw %",
  disp.quarantined === true && disp.pnl === null &&
  disp.html.includes("pnl_quarantined") && disp.html.includes("n/a") && !disp.html.includes("253403%"),
  disp.html);
check("quarantined display keeps raw in tooltip", disp.html.includes("253403.00%"), disp.html);

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail === 0 ? 0 : 1);
