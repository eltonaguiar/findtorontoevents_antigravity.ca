"use strict";
// Unit tests for the R3 badge-criteria helpers in audit_dashboard/funds.html
// and audit_dashboard/picks-now.html (sanitization audit 2026-12-19,
// research/hub_sanitization_2026-12-19.md, rule R3).
//
// A badge (PROVEN/RELIABLE on funds.html, SAFE/APPROVED on picks-now.html)
// renders only when the pick's measured forward stats meet n>=10, WR>=50,
// PF>=1.0; otherwise UNRATED. Helpers are extracted verbatim from the shipped
// pages so this file tests the shipped code, not a copy.
// Run: node tests/hub_badge_criteria.test.js

const fs = require("fs");
const path = require("path");

function extractFn(html, name) {
  const start = html.indexOf(`function ${name}(`);
  if (start < 0) throw new Error(`function ${name} not found`);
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

function constSrc(html, name) {
  const m = html.match(new RegExp(`const ${name} = [^;]+;`));
  if (!m) throw new Error(`const ${name} not found`);
  return m[0];
}

const fundsHtml = fs.readFileSync(
  path.join(__dirname, "..", "audit_dashboard", "funds.html"), "utf8");
const picksHtml = fs.readFileSync(
  path.join(__dirname, "..", "audit_dashboard", "picks-now.html"), "utf8");

const fundsSrc =
  ["BADGE_MIN_N", "BADGE_MIN_WR_PCT", "BADGE_MIN_PF"].map((n) => constSrc(fundsHtml, n)).join("\n") + "\n" +
  ["_badgeNum", "_badgeWrPct", "badgeStatsForPick", "meetsBadgeCriteria", "badgeLabelForTier"]
    .map((n) => extractFn(fundsHtml, n)).join("\n") + "\n" +
  `return { BADGE_MIN_N, BADGE_MIN_WR_PCT, BADGE_MIN_PF, badgeStatsForPick, meetsBadgeCriteria, badgeLabelForTier };`;
const F = new Function(fundsSrc)();

const picksSrc =
  ["BADGE_MIN_N", "BADGE_MIN_WR_PCT", "BADGE_MIN_PF"].map((n) => constSrc(picksHtml, n)).join("\n") + "\n" +
  ["_badgeNum", "_badgeWrPct", "badgeStatsForPick", "meetsBadgeCriteria", "pickNowBadge"]
    .map((n) => extractFn(picksHtml, n)).join("\n") + "\n" +
  `return { BADGE_MIN_N, BADGE_MIN_WR_PCT, BADGE_MIN_PF, pickNowBadge };`;
const P = new Function(picksSrc)();

let pass = 0;
let fail = 0;
function check(name, cond, extra) {
  if (cond) { pass++; console.log(`ok   ${name}`); }
  else { fail++; console.log(`FAIL ${name}${extra ? " :: " + extra : ""}`); }
}

// --- constants pin the R3 thresholds on both pages ---
check("thresholds n>=10 WR>=50 PF>=1.0 (funds)",
  F.BADGE_MIN_N === 10 && F.BADGE_MIN_WR_PCT === 50 && F.BADGE_MIN_PF === 1.0);
check("thresholds match across pages",
  P.BADGE_MIN_N === F.BADGE_MIN_N && P.BADGE_MIN_WR_PCT === F.BADGE_MIN_WR_PCT && P.BADGE_MIN_PF === F.BADGE_MIN_PF);

// --- funds: meets thresholds -> badge kept ---
const proven = { sym_dir_fwd_source: "at_signal_outcomes.intrabar", sym_dir_fwd_n: 25, sym_dir_fwd_wr: 60, sym_dir_fwd_pf: 1.8 };
check("funds PROVEN + meets -> PROVEN", F.badgeLabelForTier("PROVEN", proven).label === "PROVEN");
check("funds RELIABLE + meets -> RELIABLE", F.badgeLabelForTier("RELIABLE", proven).label === "RELIABLE");
const stratOnly = { strat_fwd_trades: 143, strat_fwd_wr: 53.1, strat_fwd_pf: 1.6 };
check("funds strat_fwd cohort meets -> PROVEN", F.badgeLabelForTier("PROVEN", stratOnly).label === "PROVEN");

// --- funds: below thresholds -> UNRATED ---
check("funds n=9 -> UNRATED", F.badgeLabelForTier("PROVEN", { ...proven, sym_dir_fwd_n: 9 }).label === "UNRATED");
check("funds WR=49.9 -> UNRATED", F.badgeLabelForTier("PROVEN", { ...proven, sym_dir_fwd_wr: 49.9 }).label === "UNRATED");
check("funds PF=0.99 -> UNRATED", F.badgeLabelForTier("RELIABLE", { ...proven, sym_dir_fwd_pf: 0.99 }).label === "UNRATED");
check("funds WR=55 PF=0.5 -> UNRATED", F.badgeLabelForTier("PROVEN", { ...proven, sym_dir_fwd_wr: 55, sym_dir_fwd_pf: 0.5 }).label === "UNRATED");

// --- funds: exactly at threshold -> badge kept (closed bounds) ---
check("funds exactly n=10 WR=50 PF=1.0 -> PROVEN",
  F.badgeLabelForTier("PROVEN", { sym_dir_fwd_source: "at_signal_outcomes.intrabar", sym_dir_fwd_n: 10, sym_dir_fwd_wr: 50, sym_dir_fwd_pf: 1.0 }).label === "PROVEN");

// --- funds: missing stats -> UNRATED (never confidence/allowlist) ---
check("funds no stats + high confidence -> UNRATED", F.badgeLabelForTier("PROVEN", { confidence: 0.99 }).label === "UNRATED");
check("funds null stats -> UNRATED", F.badgeLabelForTier("PROVEN", { sym_dir_fwd_n: null, sym_dir_fwd_wr: null, sym_dir_fwd_pf: null, sym_dir_fwd_source: "at_signal_outcomes.intrabar" }).label === "UNRATED");
check("funds partial stats (no PF) -> UNRATED", F.badgeLabelForTier("PROVEN", { strat_fwd_trades: 50, strat_fwd_wr: 70 }).label === "UNRATED");
check("funds empty pick -> UNRATED", F.badgeLabelForTier("PROVEN", {}).label === "UNRATED");
check("funds garbage stats -> UNRATED", F.badgeLabelForTier("PROVEN", { strat_fwd_trades: "many", strat_fwd_wr: "?", strat_fwd_pf: NaN }).label === "UNRATED");
check("funds UNRATED cls is neutral", F.badgeLabelForTier("PROVEN", {}).cls === "unrated");

// --- funds: intrabar cohort wins over strat cohort (no double-count fallback) ---
check("funds failing intrabar + passing strat -> UNRATED (intrabar preferred)",
  F.badgeLabelForTier("PROVEN", { sym_dir_fwd_source: "at_signal_outcomes.intrabar", sym_dir_fwd_n: 65, sym_dir_fwd_wr: 23.1, sym_dir_fwd_pf: 0.545, strat_fwd_trades: 100, strat_fwd_wr: 80, strat_fwd_pf: 2.0 }).label === "UNRATED");

// --- funds: WR fraction (0-1) normalised ---
check("funds WR=0.55 fraction meets", F.badgeLabelForTier("PROVEN", { strat_fwd_trades: 20, strat_fwd_wr: 0.55, strat_fwd_pf: 1.2 }).label === "PROVEN");
check("funds WR=0.49 fraction fails", F.badgeLabelForTier("PROVEN", { strat_fwd_trades: 20, strat_fwd_wr: 0.49, strat_fwd_pf: 1.2 }).label === "UNRATED");
check("funds WR=1.0 fraction (=100%) meets", F.badgeLabelForTier("PROVEN", { strat_fwd_trades: 20, strat_fwd_wr: 1.0, strat_fwd_pf: 1.2 }).label === "PROVEN");

// --- funds: non-badge tiers pass through untouched ---
for (const tier of ["WATCH", "SANDBOX", "PROBATION", "DEMOTED"]) {
  check(`funds ${tier} passes through without stats`, F.badgeLabelForTier(tier, {}).label === tier);
  check(`funds ${tier} passes through with stats`, F.badgeLabelForTier(tier, proven).label === tier);
}

// --- picks-now: meets thresholds -> rvol badge kept ---
const qualified = { intrabar_fwd_n: 30, intrabar_fwd_wr_pct: 60, intrabar_fwd_pf: 1.5 };
check("picks rvol<15 + meets -> SAFE", P.pickNowBadge({ ...qualified, rvol: 12 }).status === "🟢 SAFE");
check("picks rvol<35 + meets -> APPROVED", P.pickNowBadge({ ...qualified, rvol: 25 }).status === "✅ APPROVED");
check("picks rvol>=35 + meets -> WATCH", P.pickNowBadge({ ...qualified, rvol: 60 }).status === "⚠️ WATCH");
check("picks exactly n=10 WR=50 PF=1.0 rvol=14.9 -> SAFE",
  P.pickNowBadge({ intrabar_fwd_n: 10, intrabar_fwd_wr_pct: 50, intrabar_fwd_pf: 1.0, rvol: 14.9 }).status === "🟢 SAFE");
check("picks WR fraction 0.5 exactly -> badge", P.pickNowBadge({ intrabar_fwd_n: 10, intrabar_fwd_wr_pct: 0.5, intrabar_fwd_pf: 1.0, rvol: 20 }).status === "✅ APPROVED");

// --- picks-now: below/missing -> UNRATED whatever the rvol ---
check("picks rvol<15 no stats -> UNRATED", P.pickNowBadge({ rvol: 12 }).status === "⬜ UNRATED");
check("picks rvol<35 WR<50 -> UNRATED", P.pickNowBadge({ intrabar_fwd_n: 20, intrabar_fwd_wr_pct: 49.9, intrabar_fwd_pf: 1.5, rvol: 20 }).status === "⬜ UNRATED");
check("picks PF<1 -> UNRATED", P.pickNowBadge({ intrabar_fwd_n: 20, intrabar_fwd_wr_pct: 60, intrabar_fwd_pf: 0.99, rvol: 20 }).status === "⬜ UNRATED");
check("picks n<10 -> UNRATED", P.pickNowBadge({ intrabar_fwd_n: 9, intrabar_fwd_wr_pct: 90, intrabar_fwd_pf: 3, rvol: 10 }).status === "⬜ UNRATED");
check("picks null stats (current payload shape) -> UNRATED",
  P.pickNowBadge({ intrabar_fwd_n: null, intrabar_fwd_wr_pct: null, intrabar_fwd_pf: null, rvol: 12.3, score: 80 }).status === "⬜ UNRATED");
check("picks UNRATED cls/badge neutral", (() => { const r = P.pickNowBadge({ rvol: 12 }); return r.cls === "unrated" && r.badge === "s-unrated"; })());
check("picks missing rvol + no stats -> UNRATED", P.pickNowBadge({}).status === "⬜ UNRATED");

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail === 0 ? 0 : 1);
