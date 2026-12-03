#!/usr/bin/env python3
"""
bond_scan.py - BOND deep-scan adapter for asset_class_scan.py (read-only).

Collects closed BOND picks from the local ledgers, reclassifies Treasury
futures (ZN=F, ZB=F, ZF=F, ZT=F) from FUTURES into BOND, normalises every
source to percent PnL, dedupes with the protocol key
(symbol, direction, timestamp, source_system), computes the protocol metrics
via asset_class_scan.py and tests H-B1 / H-B2 / H-B3.

BOND membership
---------------
A row is BOND when its declared asset_class is BOND/ BONDS / FIXED_INCOME, or
when its symbol is a bond instrument (Treasury/credit/muni ETFs, rate futures).
Rows whose declared class is EQUITY are excluded first - they belong to the
equity subtask even when the ticker is a bond ETF (the equity report is the
mirror image of this rule). The ETF report includes TLT as an ETF; this report
includes it as BOND - the overlap is disclosed, never silently double counted
inside one report.

Only the pick subtrees of dashboard_data.json are read (picks.recent_closed,
picks.active_raw, picks.active). The file also carries aggregate blocks
(systems/*/top_symbols, consensus, cross_system_permutations, pcg5_shadow,
portfolio summaries) that contain TLT/HYG symbols but are not picks; walking
them would double count and mix marks with outcomes.

No scanner, trainer, bot, server or order is ever run. Nothing is written.

Usage
-----
    python3 trading_scan/bond_scan.py            # full report to stdout
    python3 trading_scan/bond_scan.py --json     # machine-readable summary
    python3 trading_scan/bond_scan.py --emit     # write BOND-labelled picks for --source
"""

from __future__ import annotations

import collections
import json
import math
import os
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for path in (REPO_ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import asset_class_scan as acs  # noqa: E402
import commodity_scan as cms  # noqa: E402

# --------------------------------------------------------------------------- #
# BOND universe
# --------------------------------------------------------------------------- #
# Instrument families, used for the per-family breakdown.
BOND_ETFS = ("TLT", "IEF", "SHY", "AGG", "LQD", "HYG", "BND", "JNK", "TIP",
             "GOVT", "MUB", "EMB", "TLH", "BNDX", "TBT", "TMF", "TMV")
BOND_FUTURES = ("ZN=F", "ZB=F", "ZF=F", "ZT=F")
LEVERAGED_INVERSE = ("TBT", "TMF", "TMV")  # inverse / leveraged duration products


def family_of(symbol: str) -> str:
    if symbol in BOND_FUTURES:
        return "rate_future"
    if symbol in ("HYG", "JNK"):
        return "high_yield_credit"
    if symbol in ("LQD", "EMB"):
        return "ig_credit"
    if symbol in ("TIP",):
        return "tips"
    if symbol in ("MUB",):
        return "muni"
    if symbol in ("AGG", "BND", "BNDX", "GOVT"):
        return "aggregate"
    if symbol in ("SHY", "IEF", "TLH", "TLT", "TBT", "TMF", "TMV"):
        return "treasury_duration"
    return "other"


def is_bond_symbol(symbol: str) -> bool:
    return symbol in BOND_ETFS or symbol in BOND_FUTURES


# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #
SOURCE_PATHS = (
    ("dashboard", "audit_dashboard/data/dashboard_data.json"),
    ("alpha_engine", "alpha_engine/data/closed_picks.json"),
    ("kimi", "KIMI_RISEOFTHECLAW/data/closed_picks.json"),
    ("multi_asset", "multi_asset/data/multi_asset_closed.json"),
    ("institutional", "multi_asset/data/institutional_closed.json"),
)

# Only these subtrees of dashboard_data.json are pick lists.
DASHBOARD_PICK_PATHS = (("picks", "recent_closed"), ("picks", "active_raw"), ("picks", "active"))

MAX_ABS_PNL_PCT = 100.0   # beyond +-100% is a unit/price-feed error, quarantine
PRICE_RATIO_LO = 0.5
PRICE_RATIO_HI = 2.0
BOOT_SEED_SUBTASK = 42

# The prior BOND claim this report re-tests (H-B1).
PRIOR_CLAIM = {"n": 8, "pf": 25.9, "source": "updates/2026-04-14-strategy-consistency-audit.md"}


# --------------------------------------------------------------------------- #
# Loading / normalisation
# --------------------------------------------------------------------------- #
def load_source(path: str) -> List[Dict[str, Any]]:
    """All pick-like dicts in a JSON file (dashboard: pick subtrees only)."""
    full = os.path.join(REPO_ROOT, path)
    if not os.path.exists(full):
        return []
    with open(full, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if path.endswith("dashboard_data.json") and isinstance(payload, dict):
        out: List[Dict[str, Any]] = []
        for keys in DASHBOARD_PICK_PATHS:
            node: Any = payload
            for key in keys:
                node = node.get(key) if isinstance(node, dict) else None
            if isinstance(node, list):
                for record in node:
                    if isinstance(record, dict) and any(
                        k in record for k in ("symbol", "ticker", "pair", "asset", "instrument")
                    ):
                        out.append(record)
        return out
    return cms.walk(payload, [])


def is_bond_row(record: Dict[str, Any]) -> bool:
    declared = cms.declared_class(record)
    symbol = cms.canon_symbol(record.get("symbol") or record.get("ticker"))
    if "EQUITY" in declared or declared.startswith("STOCK") or declared == "PENNY_STOCK":
        return False
    if "BOND" in declared or declared == "FIXED_INCOME":
        return True
    return is_bond_symbol(symbol)


def normalise(source: str, record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not is_bond_row(record):
        return None
    declared = cms.declared_class(record)
    symbol = cms.canon_symbol(record.get("symbol") or record.get("ticker"))
    status = cms.status_of(record)
    raw_pnl = cms.numeric(record, acs.PNL_KEYS)
    pnl = None
    unit = "UNMEASURED"
    if raw_pnl is not None:
        pnl, unit = cms.to_percent(record, raw_pnl)
    return {
        "source": source,
        "source_system": str(record.get("source_system") or source),
        "symbol": symbol,
        "declared_class": declared,
        "reclass": "BOND_LABELLED" if "BOND" in declared else "SYMBOL_ONLY",
        "family": family_of(symbol),
        "status": status,
        "pnl": pnl,
        "unit": unit,
        "strategy": cms.strategy_of(record),
        "direction": cms.direction_of(record),
        "timestamp": cms.timestamp_of(record),
        "score": cms.score_of(record),
        "trust": cms.trust_of(record),
        "entry": acs.as_float(record.get("entry_price")),
        "exit": acs.as_float(record.get("exit_price")),
        "recomputed": cms.recomputed_pct(record),
        "raw_status": str(record.get("status") or record.get("state") or ""),
    }


def collect() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Return ({kept, all_closed, universe}, audit)."""
    audit: Dict[str, Any] = {
        "per_source": {}, "quarantined": [], "units": collections.Counter(),
        "by_symbol": collections.Counter(), "by_family": collections.Counter(),
        "mark_conflicts": [], "reclassified_futures": collections.Counter(),  # keys: "source:SYMBOL"
    }
    kept: List[Dict[str, Any]] = []
    all_closed: List[Dict[str, Any]] = []
    universe: List[Dict[str, Any]] = []
    for source, path in SOURCE_PATHS:
        raw = load_source(path)
        rows = [row for row in (normalise(source, record) for record in raw) if row is not None]
        closed = [r for r in rows if r["status"] == "closed" and r["pnl"] is not None]
        open_n = sum(1 for r in rows if r["status"] == "open")
        unknown_n = len(rows) - len(closed) - open_n
        audit["per_source"][source] = {
            "path": path, "rows_found": len(raw), "bond_rows": len(rows),
            "closed_with_pnl": len(closed), "open": open_n, "unknown": unknown_n,
        }
        for row in rows:
            audit["by_symbol"][row["symbol"]] += 1
            audit["by_family"][row["family"]] += 1
            if row["symbol"] in BOND_FUTURES and row["declared_class"].startswith("FUTURE"):
                audit["reclassified_futures"][f"{source}:{row['symbol']}"] += 1
            if row["pnl"] is not None:
                audit["units"][f"{source}:{row['unit']}"] += 1
        universe.extend(rows)
        all_closed.extend(closed)

    # Quarantine: price-feed / unit errors (documented, never silently dropped).
    clean = []
    for row in all_closed:
        bad = None
        if abs(row["pnl"]) > MAX_ABS_PNL_PCT:
            bad = f"|pnl| {row['pnl']:.1f}% > {MAX_ABS_PNL_PCT}%"
        elif row["entry"] and row["exit"]:
            ratio = row["exit"] / row["entry"]
            if not (PRICE_RATIO_LO <= ratio <= PRICE_RATIO_HI):
                bad = f"exit/entry {ratio:.3f} outside [{PRICE_RATIO_LO}, {PRICE_RATIO_HI}]"
        if bad:
            audit["quarantined"].append({k: row[k] for k in ("source", "symbol", "strategy", "pnl")} | {"why": bad})
        else:
            clean.append(row)

    # Protocol dedupe key: (symbol, direction, timestamp, source_system). First wins.
    seen = set()
    dup_by_source = collections.Counter()
    for row in clean:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        if key in seen:
            dup_by_source[row["source"]] += 1
            continue
        seen.add(key)
        kept.append(row)
    audit["duplicates_removed"] = dict(dup_by_source)

    # Ledger defect: a row whose recorded status contradicts the sign of its PnL.
    won_like = ("WON", "WIN", "TP_HIT")
    lost_like = ("LOST", "LOSS", "SL_HIT")
    for row in kept:
        status = row["raw_status"].upper()
        contradicts = ((status in won_like and row["pnl"] < 0)
                       or (status in lost_like and row["pnl"] > 0))
        if contradicts:
            audit["mark_conflicts"].append(
                {"source": row["source"], "symbol": row["symbol"], "strategy": row["strategy"],
                 "status": row["raw_status"], "pnl": row["pnl"]}
            )
    return {"kept": kept, "all_closed": all_closed, "universe": universe}, audit


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def metrics_block(rows: Sequence[Dict[str, Any]], level: str = "subpop") -> Dict[str, Any]:
    pnls = [r["pnl"] for r in rows if r["pnl"] is not None]
    m = acs.compute_metrics(pnls)
    m["gate"] = acs.gate_status(m, level) if pnls else "INSUFFICIENT_N"
    m["top_symbol_share"] = acs.top_symbol_share(
        [{"pnl": r["pnl"], "symbol": r["symbol"]} for r in rows]) if rows else None
    longs, shorts = acs.direction_split([{"direction": r["direction"]} for r in rows]) if rows else (None, None)
    m["long"], m["short"] = longs, shorts
    m["symbols"] = len({r["symbol"] for r in rows})
    m["strategies"] = len({r["strategy"] for r in rows})
    return m


def bootstrap_with_seed(values: Sequence[float], seed: int) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), resamples=acs.BOOTSTRAP_RESAMPLES, seed=seed)


def dsr_estimate(pnls: Sequence[float], trials: int) -> Dict[str, Any]:
    return cms.dsr_estimate(pnls, trials)


def fmt(v: Any, digits: int = 3) -> str:
    if v is None:
        return "UNMEASURED"
    if isinstance(v, float):
        if math.isinf(v):
            return "INF"
        return f"{v:+.{digits}f}" if v != 0 else f"{0:.{digits}f}"
    return str(v)


# --------------------------------------------------------------------------- #
# Hypotheses
# --------------------------------------------------------------------------- #
def h_b1(kept: Sequence[Dict[str, Any]], all_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Sample sufficiency: the historical n=8 / PF 25.9 claim vs the current n."""
    m = metrics_block(kept, level="class")
    n = m.get("n") or 0
    subsets = {
        "all_bond": n,
        "TLT": sum(1 for r in kept if r["symbol"] == "TLT"),
        "rate_future": sum(1 for r in kept if r["family"] == "rate_future"),
        "non_rate": sum(1 for r in kept if r["family"] != "rate_future"),
    }
    largest = max(subsets.values()) if subsets else 0
    return {
        "metrics": m, "subsets": subsets,
        "class_claim": n >= acs.GATE_CLASS_N,
        "subpop_claim": largest >= acs.GATE_SUBPOP_N,
        "prior_claim": PRIOR_CLAIM,
        "verdict": "INSUFFICIENT_N",
        "why": (f"n={n} (class claim needs >= {acs.GATE_CLASS_N}); largest sub-population "
                f"{max(subsets, key=subsets.get)}={largest} (sub-population claim needs >= {acs.GATE_SUBPOP_N})"),
    }


def h_b2(kept: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Edge exists: n>=30 AND wilson_lo>0.5 AND boot CI excludes 0."""
    m = metrics_block(kept, level="subpop")
    n = m.get("n") or 0
    wl = m.get("wilson_lo")
    bl, bh = m.get("boot_lo"), m.get("boot_hi")
    gates = {
        "G1_n>=30": n >= acs.GATE_SUBPOP_N,
        "G3_wilson>0.5": wl is not None and wl > 0.5,
        "G4_boot_lo>0": bl is not None and bl > 0,
    }
    if not gates["G1_n>=30"]:
        verdict = "INSUFFICIENT_N"
    elif gates["G3_wilson>0.5"] and gates["G4_boot_lo>0"]:
        verdict = "PASS"
    else:
        verdict = "FAIL"
    return {"metrics": m, "gates": gates, "verdict": verdict,
            "boot_excludes_zero": (bl is not None and bh is not None and (bl > 0 or bh < 0)),
            "failing_gate": next((g for g, ok in gates.items() if not ok), None)}


def h_b3(kept: Sequence[Dict[str, Any]], equity_mean: Optional[float],
         equity_n: Optional[int]) -> Dict[str, Any]:
    """Rate-beta in disguise: bond mean sign vs equity mean sign (sign only)."""
    m = metrics_block(kept)
    bond_mean = m.get("avg")
    if bond_mean is None or equity_mean is None:
        return {"bond_mean": bond_mean, "equity_mean": equity_mean, "verdict": "UNMEASURED"}
    same_sign = (bond_mean > 0) == (equity_mean > 0)
    # Risk-off expectation: bond mean should have the OPPOSITE sign to equity.
    consistent_with_rate_beta = not same_sign
    verdict = "INSUFFICIENT_N(rate_beta_" + ("CONSISTENT" if consistent_with_rate_beta else "INCONSISTENT") + ")"
    return {"bond_mean": bond_mean, "bond_n": m.get("n"), "equity_mean": equity_mean,
            "equity_n": equity_n, "same_sign": same_sign,
            "consistent_with_rate_beta": consistent_with_rate_beta, "verdict": verdict,
            "note": "sign comparison only - NOT a correlation test (no paired dates)"}


def load_equity_mean() -> Tuple[Optional[float], Optional[int]]:
    path = os.path.join(REPO_ROOT, "updates", "2026-12-03-extensive-scan-equity.md")
    if not os.path.exists(path):
        return None, None
    for line in open(path, encoding="utf-8"):
        if line.startswith("| all EQUITY (pooled)"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            try:
                return float(cells[4].replace("+", "")), int(cells[1])
            except (IndexError, ValueError):
                return None, None
    return None, None


# --------------------------------------------------------------------------- #
# Emitter expansion plan (documented, not implemented)
# --------------------------------------------------------------------------- #
def emitter_plan(per_symbol_closed: Dict[str, int], sessions: int) -> List[Dict[str, Any]]:
    """Concrete, cheap ways to grow BOND n with real data.

    n estimates: existing history x sessions, or (symbols x strategies x
    sessions x emission probability) for new emitters. Every estimate is a
    projection, not a measurement; the gate is always the protocol's.
    """
    return [
        {
            "action": "Route the daily BOND emitters' picks into the closed ledger",
            "what": "etf-bond-scanner.yml (bond-scan, weekdays 14:29 UTC) and bond-agent.yml "
                    "(weekdays 14:01 UTC) already emit BOND picks to active_picks_bond.json / "
                    "bond_picks.json. Only 3-4 open picks are recorded and no BOND closures from "
                    "these strategies appear in any ledger.",
            "symbols": "14 BOND_SYMBOLS (alpha_engine/config.py)",
            "n_estimate": "~7 strategies x 14 symbols x 0.15 emission/scan x 250 sessions "
                          "= ~350-400 closed/year (bounded by the ~8 already-closed)",
            "change": "ensure the outcome resolver closes BOND picks from these sources and the "
                      "closures land in audit_dashboard/data/dashboard_data.json (registry entry "
                      "for bond_scanner exists); no new strategy code",
            "gate": "n>=30 per strategy, wilson_lo>0.5, boot_lo>0",
        },
        {
            "action": "Rate futures ZN=F / ZB=F / ZF=F from the futures workflow",
            "what": "bond-agent.yml already fetches ZN=F + ZB=F for yield-curve signals; the "
                    "futures workflow has the contract universe. Today only 5 closed ZN=F rows exist.",
            "symbols": "ZN=F, ZB=F, ZF=F (+ ZT=F)",
            "n_estimate": "4 contracts x 2 strategies x 0.25 emission/scan x 250 sessions "
                          "= ~125-150 closed/year (vs 5 now)",
            "change": "add the four Treasury contracts to the futures scanner's strategy list and "
                      "tag asset_class=BOND on emission",
            "gate": "n>=30, wilson_lo>0.5, boot_lo>0 (and unit check: pnl_pct is a FRACTION on "
                    "multi_asset/institutional rows, x100 with the price witness)",
        },
        {
            "action": "BOND rows from the existing ETF/equity pipelines",
            "what": "the ETF pipeline already emits TLT/IEF/AGG/LQD/HYG-class rows (the ETF report "
                    "counts TLT n=35). Re-labelling bond ETFs asset_class=BOND instead of ETF "
                    "moves them here without new code.",
            "symbols": "TLT, IEF, AGG, LQD, HYG, TIP, SHY",
            "n_estimate": "TLT 35 + HYG/SHY/IEF small = ~50 closed immediately (all currently "
                          "counted in the ETF report - not additive to the total)",
            "change": "classify bond ETFs as BOND at emission (currently asset_class=ETF for TLT in "
                      "multi_asset; dashboard labels TLT BOND)",
            "gate": "n>=30 per symbol, wilson_lo>0.5, boot_lo>0; report the ETF overlap",
        },
        {
            "action": "Wire a bond data source into data_providers/",
            "what": "data_providers/ contains only crypto_data.py. Bond price/macro data comes from "
                    "alpha_engine/bond_data_fred.py (FRED) + yfinance inside the bond workflows, "
                    "not from a shared provider.",
            "symbols": "FRED series (DGS10, DGS2, T10Y2Y), yfinance ETF OHLC",
            "n_estimate": "does not add picks by itself; it removes the FRED-timeout failure mode "
                          "that empties the emitters (SKIP_FRED toggling in the workflows)",
            "change": "add data_providers/bond_data.py wrapping bond_data_fred.py with caching",
            "gate": "emitter runs with 0 skipped scans for 4 weeks",
        },
        {
            "action": "Backfill before any new strategy",
            "what": f"{sessions} closed BOND rows exist historically across "
                    f"{len(per_symbol_closed)} symbols; the deepest single-symbol history is "
                    f"{max(per_symbol_closed.values()) if per_symbol_closed else 0}",
            "symbols": ", ".join(sorted(per_symbol_closed)),
            "n_estimate": "the existing history is the ceiling: no amount of backfill creates "
                          "outcomes that were never recorded",
            "change": "none - a measurement, not an action",
            "gate": "n/a",
        },
    ]


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def build() -> Dict[str, Any]:
    data, audit = collect()
    kept, all_closed = data["kept"], data["all_closed"]
    equity_mean, equity_n = load_equity_mean()
    by_source: Dict[str, Any] = {}
    for source, _ in SOURCE_PATHS:
        by_source[source] = metrics_block([r for r in kept if r["source"] == source])
    by_symbol: Dict[str, Any] = {}
    for sym in sorted({r["symbol"] for r in kept}):
        by_symbol[sym] = metrics_block([r for r in kept if r["symbol"] == sym])
    by_family: Dict[str, Any] = {}
    for fam in sorted({r["family"] for r in kept}):
        by_family[fam] = metrics_block([r for r in kept if r["family"] == fam])
    by_strategy: Dict[str, Any] = {}
    for strat in sorted({r["strategy"] for r in kept}):
        by_strategy[strat] = metrics_block([r for r in kept if r["strategy"] == strat])
    strategies_ge30 = [s for s, m in by_strategy.items() if (m.get("n") or 0) >= acs.GATE_SUBPOP_N]
    per_symbol_closed = collections.Counter(r["symbol"] for r in kept)
    return {
        "audit": audit,
        "counts": {
            "kept": len(kept), "bond_labelled_closed": len(all_closed),
            "universe_rows": len(data["universe"]),
            "kept_symbols": dict(per_symbol_closed),
            "by_family": dict(collections.Counter(r["family"] for r in kept)),
            "by_source": dict(collections.Counter(r["source"] for r in kept)),
        },
        "pooled": metrics_block(kept),
        "pooled_class": metrics_block(kept, level="class"),
        "by_source": by_source, "by_symbol": by_symbol, "by_family": by_family,
        "by_strategy": by_strategy, "strategies_ge30": strategies_ge30,
        "h_b1": h_b1(kept, all_closed),
        "h_b2": h_b2(kept),
        "h_b3": h_b3(kept, equity_mean, equity_n),
        "boot_seed42": bootstrap_with_seed([r["pnl"] for r in kept], BOOT_SEED_SUBTASK),
        "dsr": dsr_estimate([r["pnl"] for r in kept],
                            len({r["strategy"] for r in all_closed})),
        "emitter_plan": emitter_plan(dict(per_symbol_closed), len(kept)),
    }


def render(report: Dict[str, Any]) -> str:
    lines: List[str] = []
    c = report["counts"]
    lines.append("== BOND deep scan (read-only) ==")
    lines.append(f"BOND-labelled closed picks (deduped): {c['kept']} of {c['bond_labelled_closed']} "
                 f"closed rows ({c['universe_rows']} BOND rows seen incl. open)")
    lines.append(f"  kept symbols: {c['kept_symbols']}")
    lines.append(f"  by family: {c['by_family']}")
    lines.append(f"  by source: {c['by_source']}")
    lines.append("")
    for source, info in report["audit"]["per_source"].items():
        lines.append(f"[{source}] rows={info['rows_found']} bond={info['bond_rows']} "
                     f"closed={info['closed_with_pnl']} open={info['open']} unknown={info['unknown']}")
    lines.append(f"reclassified from FUTURES: {dict(report['audit']['reclassified_futures'])}")
    lines.append(f"quarantined: {report['audit']['quarantined']}")
    lines.append(f"duplicates removed: {report['audit']['duplicates_removed']}")
    lines.append(f"status/PnL mark conflicts: {report['audit']['mark_conflicts']}")
    lines.append("")

    def block(label: str, m: Dict[str, Any]) -> str:
        return (f"{label:<24} n={m.get('n')!s:<5} WR={fmt(m.get('wr'))} PF={fmt(m.get('pf'))} "
                f"avg={fmt(m.get('avg'))} med={fmt(m.get('median'))} payoff={fmt(m.get('payoff'))} "
                f"wilson_lo={fmt(m.get('wilson_lo'))} boot=[{fmt(m.get('boot_lo'))},{fmt(m.get('boot_hi'))}] "
                f"gate={m.get('gate')}")

    lines.append("-- pooled --")
    lines.append(block("all BOND", report["pooled"]))
    lo, hi = report["boot_seed42"]
    lines.append(f"  seed 42 boot CI: [{fmt(lo)}, {fmt(hi)}]  (protocol seed "
                 f"[{fmt(report['pooled'].get('boot_lo'))}, {fmt(report['pooled'].get('boot_hi'))}])")
    lines.append(f"  top_symbol_pnl_share={fmt(report['pooled'].get('top_symbol_share'))} "
                 f"direction long={report['pooled'].get('long')} short={report['pooled'].get('short')}")
    lines.append("-- H-B1 sample sufficiency --")
    for k, v in report["h_b1"]["subsets"].items():
        lines.append(f"  {k:<12} n={v}")
    lines.append(f"  class_claim(n>=100)={report['h_b1']['class_claim']} "
                 f"subpop_claim(n>=30)={report['h_b1']['subpop_claim']} verdict={report['h_b1']['verdict']}")
    lines.append("-- H-B2 edge --")
    lines.append(block("H-B2 pooled", report["h_b2"]["metrics"]))
    lines.append(f"  gates={report['h_b2']['gates']} failing={report['h_b2']['failing_gate']} "
                 f"verdict={report['h_b2']['verdict']}")
    lines.append("-- H-B3 rate-beta sign --")
    hb3 = report["h_b3"]
    lines.append(f"  bond_mean={fmt(hb3.get('bond_mean'))} (n={hb3.get('bond_n')}) "
                 f"equity_mean={fmt(hb3.get('equity_mean'))} (n={hb3.get('equity_n')}) "
                 f"same_sign={hb3.get('same_sign')} verdict={hb3.get('verdict')}")
    lines.append("-- per source --")
    for source, m in report["by_source"].items():
        lines.append(block(source, m))
    lines.append("-- per family --")
    for fam, m in report["by_family"].items():
        lines.append(block(fam, m))
    lines.append("-- per symbol --")
    for sym, m in report["by_symbol"].items():
        lines.append(block(sym, m))
    lines.append("-- per strategy --")
    for strat, m in report["by_strategy"].items():
        lines.append(block(strat, m))
    lines.append("-- DSR --")
    lines.append(str(report["dsr"]))
    return "\n".join(lines)


def build_emit_payload(source_label: str, source_path: str) -> Dict[str, Any]:
    """BOND-labelled copy of a source's rows (never writes to the source)."""
    raw = load_source(source_path)
    picks = []
    for record in raw:
        row = normalise(source_label, record)
        if row is None or row["status"] != "closed" or row["pnl"] is None:
            continue
        picks.append({"symbol": row["symbol"], "asset_class": "BOND", "status": "closed",
                      "direction": row["direction"], "pnl_pct": row["pnl"],
                      "strategy": row["strategy"], "source_system": row["source_system"],
                      "timestamp": row["timestamp"], "score": row["score"]})
    return {"generated_at": "2026-12-03", "source": source_path,
            "note": "BOND-labelled view for asset_class_scan.py --asset bond; not a ledger",
            "picks": picks}


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(argv or [])
    if "--emit" in argv:
        idx = argv.index("--emit")
        if idx + 1 >= len(argv):
            print("error: --emit needs a source path", file=sys.stderr)
            return 2
        source_path = argv[idx + 1]
        label = next((name for name, path in SOURCE_PATHS if path == source_path), "source")
        print(json.dumps(build_emit_payload(label, source_path), indent=2))
        return 0
    report = build()
    if "--json" in argv:
        print(json.dumps(report, default=str, indent=2))
    else:
        print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
