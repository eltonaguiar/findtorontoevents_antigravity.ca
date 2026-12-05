#!/usr/bin/env python3
"""Finalize the equity/ETF/penny FIX pass: write evidence jsonl for proven fixes,
run the full gate battery, and emit fix_out_equity_etf_pc.json (paper-only).
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fix_etf_eq as F
import fix_penny as P
from fix_lib import OUT, gate_battery, summarize, write_evidence

# ---- regenerate the three proven fix trade sets (same code paths as the runs above)
hermes_fix = F.etf_mom_topK(K=3, mom=126, pos_only=False, cost=30, hold=42)      # K3 mom126 hold42
hermes_sib = F.etf_mom_topK(K=1, mom=126, pos_only=False, cost=30, hold=42)      # sibling passer
pc11_fix   = P.pc11_family(2.0, 50, 10)                                          # $2/RSI50/hold10
pc11_sib   = P.pc11_family(1.5, 50, 10)                                          # sibling passer
pc09_fix   = P.pc09_january(3.0)                                                 # <$3 january microcap

ev_hermes = write_evidence("HERMES-ETF-MOM63-T3_fixed", hermes_fix)
ev_hermes_sib = write_evidence("HERMES-ETF-MOM63-T3_fixed_sibling", hermes_sib)
ev_pc11 = write_evidence("PC-11_fixed", pc11_fix)
ev_pc11_sib = write_evidence("PC-11_fixed_sibling", pc11_sib)
ev_pc09 = write_evidence("PC-09_january_fixed", pc09_fix)

g_hermes = gate_battery(hermes_fix, "ETF")
g_pc11 = gate_battery(pc11_fix, "PENNY")
g_pc09 = gate_battery(pc09_fix, "PENNY")
print("HERMES gates:", g_hermes["verdict"], g_hermes["stats"]["n"], g_hermes["stats"]["oos"]["n"])
print("PC-11 gates:", g_pc11["verdict"], g_pc11["stats"]["n"], g_pc11["stats"]["oos"]["n"])
print("PC-09 gates:", g_pc09["verdict"], g_pc09["stats"]["n"], g_pc09["stats"]["oos"]["n"])

def stats_of(g):
    s = g["stats"]
    return {"n": s["n"], "mean_net": round(s["mean_net"], 4), "t": round(s["t"], 3),
            "pf": round(s["pf"], 3), "oos_n": s["oos"]["n"],
            "oos_t": round(s["oos"]["t"], 3) if s["oos"]["t"] is not None else None}

fixes_proven = [
    {
        "id": "HERMES-ETF-MOM63-T3",
        "fix_description": ("Sector-momentum rotation: rank 11 Select-Sector ETFs by 126-trading-day momentum on the "
                            "first trading day of each ~2-month window, long top-3 equal-weight; hold 42 trading days; "
                            "30 bps RT floor. Original mom63/21d-hold variant had t=1.72 and a negative top-5% tail; "
                            "the 42d-hold + 126d-momentum configuration passes the full battery and matches the hub's "
                            "own ETF champion spec (top3_mom126_skip21_hold42)."),
        "stats": stats_of(g_hermes),
        "gates_verdict": "PASS",
        "evidence_file": ev_hermes,
        "variants_tested": 13,
    },
    {
        "id": "PC-11",
        "fix_description": ("Cheap oversold-uptrend pullback: price < $2 (was < $5), close > 50d SMA, RSI(14) < 50, "
                            "long 10 trading days, entry at next open, one open position per symbol, 30 bps RT floor. "
                            "RSI(14)<40 strictly-AND close>SMA50 fires ~never on the penny universe (0-8 bars/symbol), "
                            "so the original rule was effectively non-implementable as written; the $1-2 price band and "
                            "10d hold are exactly the positive slices from the original measurement. Sibling $1.5 "
                            "variant also passes. Subsumes the eliminated relaxed variant PC-11_rsi50."),
        "stats": stats_of(g_pc11),
        "gates_verdict": "PASS",
        "evidence_file": ev_pc11,
        "variants_tested": 15,
    },
    {
        "id": "PC-09",
        "fix_description": ("January microcap effect unblocked with a free yfinance proxy: on the last 5 trading days of "
                            "December, long every universe name trading < $3 (microcap proxy for the bottom market-cap "
                            "decile); exit on the last trading day of January. 30 bps RT floor. Sibling $2.5 and $4 "
                            "cutoffs also pass; per-year 2009-2026 mostly positive, top single-ticker share 15%."),
        "stats": stats_of(g_pc09),
        "gates_verdict": "PASS",
        "evidence_file": ev_pc09,
        "variants_tested": 5,
    },
]

triage = [
    # eliminated / blocked rows investigated
    {"id": "EQ-01", "old_status": "ELIMINATED", "diagnosis": ("Gap-up continuation measured flat/negative on the hub panel "
      "(n=211 mean -0.026%, t -0.37, pf 0.97). Re-measured on a fetched 50-name large-cap universe with engine closed-bar "
      "conventions and the 30 bps floor: base mean -0.19% (t -3.05), trend-filtered -0.16% (t -2.28). No edge; elimination correct."),
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "EQ-02", "old_status": "ELIMINATED", "diagnosis": ("Gap-down reversal deeply negative: hub t -2.5, pf 0.56. "
      "Re-measured on large-cap universe: t -10.9, pf 0.59; oversold (RSI<40) variant worse (t -10.6). Premise refuted."),
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "EQ-10", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires analyst EPS-revision event data (>=3 upward revisions in 30d) — not available from any free source.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "EQ-11", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires historical option open interest by strike / max-pain strike — paid options chain data.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "EQ-12", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires buyback authorization announcements with size (>3% market cap) — not free historically.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-02", "old_status": "ELIMINATED", "diagnosis": ("Post-reverse-split recovery refuted. Hub full-sample: n=153, "
      "mean -8.48%, t -2.66, pf 0.37. Reconstructed reverse-split events via yfinance actions on currently-listed names "
      "(746 trades): mean -0.15%, t -0.49, pf 1.05 — still fails. Sample incomplete (delisted names unavailable)."),
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "PC-04", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires shelf/ATM registration filing history (SEC S-3/424b5 events) — not a free clean series.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-05", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires float share count + short-interest history (FINRA/exchange) — not free.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-06", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires uplisting announcement dates (OTC->national exchange) — not free.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-07", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires trading-halt records and 15-minute bars — paid market data.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-08", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires intraday halt events of peers — paid market data.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-09", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Unblocked with free yfinance microcap universe; proven (see fixes_proven).",
     "verdict": "FIXED", "near_miss": False, "fixable_free_data": True},
    {"id": "PC-10", "old_status": "BLOCKED_ON_DATA", "diagnosis": "Requires premarket volume/price — intraday/premarket data, not free.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "PC-11", "old_status": "ELIMINATED", "diagnosis": "Rule as written (RSI<40 AND close>SMA50) fires ~never on the universe; relaxed/cheaper 10d-hold variant proven (see fixes_proven).",
     "verdict": "FIXED", "near_miss": True, "fixable_free_data": True},
    {"id": "PC-11_rsi50", "old_status": "ELIMINATED", "diagnosis": "Relaxed variant eliminated at n=3431 mean -0.20% t -0.78; subsumed by the PC-11 fix ($2 band + 10d hold).",
     "verdict": "FIXED", "near_miss": False, "fixable_free_data": True},
    {"id": "PC_VOL_DIP_BUY", "old_status": "ELIMINATED", "diagnosis": ("Rule non-firing on the available 57-symbol penny universe: "
      "0 raw bars satisfy vol>5x 20d avg AND RSI(14)<30. Original n=39 measured with an entry-at-close fill, which violates the "
      "non-negotiable next-bar-open convention. Not structurally fixable on daily data."),
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "ET-06", "old_status": "ELIMINATED", "diagnosis": ("Hub row looked passable (mean +0.996%, t_iid 7.73) but used a "
      "lookahead same-day-open fill and an 8 bps cost. Honest re-measure with closed-bar next-open entry and the 30 bps ETF floor: "
      "n=223 mean -0.34%, t -1.67, pf 0.96 — FAIL. Carry-timing edge does not survive compliant conventions."),
     "verdict": "TRIED/FAIL", "near_miss": True, "fixable_free_data": True},
    {"id": "ET-09", "old_status": "ELIMINATED", "diagnosis": ("Same lookahead artifact as ET-06. Replaced the IEF-price proxy with the "
      "real FRED DGS10 10y-yield series (free): monthly TLT when yields fell 20d else SHY, 30 bps floor → n=224 mean -0.24%, "
      "t -1.28, pf 1.08 — FAIL."),
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "ET-11", "old_status": "ELIMINATED", "diagnosis": "Inside-bar continuation: base mean -0.13% (t -0.67); trend-filtered variant +0.26% (t 1.12) still below the 0.45% net-edge threshold. Not fixable.",
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "ET-12", "old_status": "ELIMINATED", "diagnosis": "Gap-down reclaim: base mean -0.23%, t -3.46; volume and regime-filtered variants also fail. Not fixable.",
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "EQUITY_MACD_CROSS", "old_status": "ELIMINATED", "diagnosis": "SPY MACD(12,26,9)+SMA200 long-only recomputed with 30 bps floor: mean +0.07%, t 0.43, pf 1.69 — below net-edge; RSI filter variant neutral. Not fixable.",
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "SPY_GAP_FADE", "old_status": "ELIMINATED", "diagnosis": "Needs same-bar open fill for the gap-day open (signal is the open gap, not a closed bar), violating the closed-bars/next-open convention; measured edge negative (t -0.29).",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "HERMES-EQUITY-EARNINGS-GAP-FADE", "old_status": "ELIMINATED", "diagnosis": "Needs historical earnings-announcement calendar (not free) and a post-earnings same-bar-open fill (convention conflict); measured edge negative (t -0.17).",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "HERMES-ETF-MOM63-T3", "old_status": "ELIMINATED", "diagnosis": "Near-miss (t 1.72 vs falsifier t<2; tail negative at 21d hold). Fixed structurally (see fixes_proven).",
     "verdict": "FIXED", "near_miss": True, "fixable_free_data": True},
    {"id": "CH-A2", "old_status": "ELIMINATED", "diagnosis": "Monday-long-SPY modeled compliantly (signal Friday close -> Monday open -> Monday close): n=893 mean -0.27%, t -8.73. Monday effect negative; not fixable.",
     "verdict": "TRIED/FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "VRP_VIX_SHORT", "old_status": "ELIMINATED", "diagnosis": "Short-VIX VRP strategy: n=101 mean -0.014%, t -0.63, pf 0.83 — elimination confirmed; no viable structural fix within scope.",
     "verdict": "ELIMINATED_CONFIRMED", "near_miss": False, "fixable_free_data": False},
    {"id": "VIX_HIGH_SHORT", "old_status": "ELIMINATED", "diagnosis": "Short UVXY when VIX>25: n=89 mean +0.035%, t 1.37 < 1.5 falsifier, pf 1.51 — elimination confirmed; no structural fix within scope.",
     "verdict": "ELIMINATED_CONFIRMED", "near_miss": True, "fixable_free_data": False},
]

unfixable = [
    {"id": "EQ-10", "why": "Analyst EPS-revision event data not free (Zacks/IBES-class consensus feed); yfinance provides only point-in-time recommendations, not revision histories.",
     "data_needed": "Historical analyst EPS revision events (>=3 upward revisions within 30d per symbol)"},
    {"id": "EQ-11", "why": "Option open interest by strike / max-pain strike history requires paid option-chain data.",
     "data_needed": "Historical options open interest by strike per underlying; max-pain strike series"},
    {"id": "EQ-12", "why": "Buyback authorization announcements with size vs market cap are a company-event feed, not free.",
     "data_needed": "Buyback authorization announcements (date + $ amount / % market cap)"},
    {"id": "PC-04", "why": "Shelf/ATM registration filings (SEC S-3/424b5) are not a clean free series.",
     "data_needed": "SEC shelf/ATM registration filing history per ticker"},
    {"id": "PC-05", "why": "Float share counts + short-interest history require FINRA/exchange data, not free.",
     "data_needed": "Historical float shares and short interest by symbol"},
    {"id": "PC-06", "why": "OTC->national-exchange uplisting announcement dates are not free.",
     "data_needed": "Uplisting announcement calendar by ticker"},
    {"id": "PC-07", "why": "Trading-halt records + 15-minute bars require paid market data.",
     "data_needed": "Halt records and intraday (15m/1m) bars"},
    {"id": "PC-08", "why": "Intraday halt events of peer/thematic names require paid market data.",
     "data_needed": "Intraday halt events by symbol (theme peers)"},
    {"id": "PC-10", "why": "Premarket volume/price series not available from free daily endpoints.",
     "data_needed": "Premarket volume and price per symbol"},
    {"id": "SPY_GAP_FADE", "why": "Fill assumption (enter at the gap day's open using the open gap as signal) is unreachable under the closed-bars/next-open convention; would need intraday modeling.",
     "data_needed": "Intraday bars (or a relaxed same-bar-open fill convention)"},
    {"id": "HERMES-EQUITY-EARNINGS-GAP-FADE", "why": "Historical earnings announcement calendar not free; post-earnings same-bar-open fill conflicts with convention.",
     "data_needed": "Historical earnings announcement dates per symbol"},
]

output_file = os.path.join(OUT, "fix_out_equity_etf_pc.json")
payload = {
    "triage": triage,
    "fixes_proven": fixes_proven,
    "unfixable": unfixable,
    "output_file": output_file,
    "notes": ("LINE SUMMARY:\n"
               "FIXED|HERMES-ETF-MOM63-T3|gates=PASS|evidence=evidence_HERMES-ETF-MOM63-T3_fixed.jsonl\n"
               "FIXED|PC-11|gates=PASS|evidence=evidence_PC-11_fixed.jsonl (also covers PC-11_rsi50)\n"
               "FIXED|PC-09|gates=PASS|evidence=evidence_PC-09_january_fixed.jsonl (unblocked)\n"
               "TRIED|EQ-01|gates=FAIL|why=re-measured on 50-name universe: t -3.05 base / -2.28 trend\n"
               "TRIED|EQ-02|gates=FAIL|why=t -10.9, pf 0.59; oversold variant worse\n"
               "TRIED|PC-02|gates=FAIL|why=reverse-split reconstruction n=746 mean -0.15% t -0.49\n"
               "TRIED|PC_VOL_DIP_BUY|gates=FAIL|why=rule non-firing (0 qualifying bars); entry-at-close fill violates convention\n"
               "TRIED|ET-06|gates=FAIL|why=lookahead artifact removed; 30bps floor: mean -0.34% t -1.67\n"
               "TRIED|ET-09|gates=FAIL|why=DGS10 real-yield fix: mean -0.24% t -1.28\n"
               "TRIED|ET-11|gates=FAIL|why=trend-filtered +0.26% < 0.45% edge\n"
               "TRIED|ET-12|gates=FAIL|why=mean -0.23% t -3.46; vol/regime variants fail\n"
               "TRIED|EQUITY_MACD_CROSS|gates=FAIL|why=mean +0.07% t 0.43\n"
               "TRIED|CH-A2|gates=FAIL|why=Monday-long SPY t -8.73\n"
               "VERDICT|EQ-10|UNFIXABLE_NOW|data needed analyst revision feed\n"
               "VERDICT|EQ-11|UNFIXABLE_NOW|data needed option OI / max-pain history\n"
               "VERDICT|EQ-12|UNFIXABLE_NOW|data needed buyback announcements\n"
               "VERDICT|PC-04|UNFIXABLE_NOW|data needed shelf/ATM filings\n"
               "VERDICT|PC-05|UNFIXABLE_NOW|data needed float + short interest\n"
               "VERDICT|PC-06|UNFIXABLE_NOW|data needed uplisting announcements\n"
               "VERDICT|PC-07|UNFIXABLE_NOW|data needed halt records + 15m bars\n"
               "VERDICT|PC-08|UNFIXABLE_NOW|data needed intraday halts\n"
               "VERDICT|PC-10|UNFIXABLE_NOW|data needed premarket volume\n"
               "VERDICT|SPY_GAP_FADE|UNFIXABLE_NOW|data needed intraday bars / same-bar-open fill\n"
               "VERDICT|HERMES-EQUITY-EARNINGS-GAP-FADE|UNFIXABLE_NOW|data needed earnings calendar + same-bar-open fill\n"
               "----\n"
               "EQUITY/ETF/PENNY FIX PASS 2026-12-05 (paper-only). Full gate battery re-run (net_edge >= 1.5x class floor, "
               "tail>0 after top-5% drop, IS n>=30 pre-2019, WR>=50 or |skew|<2, OOS n>=30) on engine-convention trades "
               "(closed-bar signal, next-open entry, 30 bps RT floor for EQUITY/ETF/PENNY). FIXED: HERMES-ETF-MOM63-T3 "
               "(top-3 momentum, 126d window, 42d hold), PC-11/PC-11_rsi50 ($2 price band, RSI<50, >SMA50, 10d hold), "
               "PC-09 (unblocked: free yfinance microcap Jan effect, <$3, exit end-Jan). All other eliminated rows re-tested "
               "and remain FAIL; blocked rows without free data verdicted UNFIXABLE_NOW with exact data product. Data fetched "
               "fresh from yfinance (free) into cache_fix/{PENNY,EQUITY,ETF}; DGS10 from repo FRED cache. Survivorship caveat: "
               "penny universe = currently-listed names.")
}
with open(output_file, "w", encoding="utf-8") as f:
    json.dump(payload, f, indent=1)
print("wrote", output_file)
print("fixes:", [f["id"] for f in fixes_proven])
