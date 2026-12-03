#!/usr/bin/env python3
"""
futures_scan.py - FUTURES deep-scan adapter for asset_class_scan.py (read-only).

Inventories every pick the local ledgers label FUTURES, excludes the
physical-commodity contracts already counted in the COMMODITY report
(updates/2026-12-03-extensive-scan-commodity.md), and builds the
reclassification map for what remains:

    FUTURES -> COMMODITY      physical commodity (GC=F, SI=F, CL=F, HG=F, NG=F,
                              ZW=F, ZC=F, KC=F, PL=F, PA=F, HE=F, SB=F, ...)
    FUTURES -> BOND           Treasury futures (ZN=F, ZB=F, ZF=F, ZT=F)
    FUTURES -> EQUITY_INDEX   equity-index futures (ES=F, NQ=F, YM=F, RTY=F,
                              NKD=F - the Nikkei dollar contract)
    FUTURES -> FOREX          currency futures (6E=F, 6J=F, DX=F)
    KEEP                      residual: symbol unknown, or a non-index
                              equity-single-name future (the ES=F rows whose
                              recorded entry/exit prices are single-stock-like:
                              entry 7614 vs ES ~6-7k, exit 7423.65 - an
                              ES=F label on non-ES price data is kept, not
                              silently reclassified)

It also computes per-source / per-destination metrics, the reclassification
PF comparison (H-U2), the equity-index vs equity sign test (H-U3) and the
residual-class test (H-U1), using the protocol metrics from
asset_class_scan.py.

No scanner, trainer, bot, server or order is ever run. Nothing is written.

Usage
-----
    python3 trading_scan/futures_scan.py            # full report to stdout
    python3 trading_scan/futures_scan.py --json     # machine-readable summary
"""

from __future__ import annotations

import collections
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for path in (REPO_ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import asset_class_scan as acs  # noqa: E402
import commodity_scan as cms  # noqa: E402

# --------------------------------------------------------------------------- #
# Reclassification tables
# --------------------------------------------------------------------------- #
# The commodity contracts named by this subtask's scope - already counted in
# the commodity report and therefore EXCLUDED from the FUTURES population.
SCOPE_COMMODITY_FUTURES = (
    "GC=F", "SI=F", "CL=F", "HG=F", "NG=F", "ZW=F", "ZC=F", "KC=F",
    "PL=F", "PA=F", "HE=F", "SB=F",
)
# Other physical-commodity contracts present in the ledgers (same class).
EXTRA_COMMODITY_FUTURES = (
    "ZS=F", "ZL=F", "ZM=F", "KE=F", "CC=F", "CT=F", "OJ=F", "HO=F",
    "RB=F", "GF=F", "LH=F", "LE=F", "BZ=F",
)
BOND_FUTURES = ("ZN=F", "ZB=F", "ZF=F", "ZT=F")
EQUITY_INDEX_FUTURES = ("ES=F", "NQ=F", "YM=F", "RTY=F", "NKD=F")
FOREX_FUTURES = ("6E=F", "6J=F", "DX=F")

DESTINATIONS = ("COMMODITY", "BOND", "EQUITY_INDEX", "FOREX", "KEEP")

# ES=F price sanity: a real E-mini S&P quote is ~1000-20000 and its exit must
# be within [0.5, 2.0] of entry. Rows outside that are labelled ES=F but carry
# non-ES prices - they stay KEEP and are disclosed, never reclassified.
INDEX_PRICE_BOUNDS = {"ES=F": (1000.0, 20000.0)}

BOOT_SEED_SUBTASK = 42

SOURCE_PATHS = (
    ("dashboard", "audit_dashboard/data/dashboard_data.json"),
    ("alpha_engine", "alpha_engine/data/closed_picks.json"),
    ("kimi", "KIMI_RISEOFTHECLAW/data/closed_picks.json"),
    ("multi_asset", "multi_asset/data/multi_asset_closed.json"),
    ("institutional", "multi_asset/data/institutional_closed.json"),
)


# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #
def declared_class(record: Dict[str, Any]) -> str:
    return cms.declared_class(record)


def is_futures_labelled(record: Dict[str, Any]) -> bool:
    cls = declared_class(record)
    return cls.startswith("FUTURE")


def destination(symbol: str, record: Optional[Dict[str, Any]] = None) -> str:
    """Reclassification destination for a FUTURES-labelled row."""
    if symbol in SCOPE_COMMODITY_FUTURES or symbol in EXTRA_COMMODITY_FUTURES:
        return "COMMODITY"
    if symbol in BOND_FUTURES:
        return "BOND"
    if symbol in EQUITY_INDEX_FUTURES:
        bounds = INDEX_PRICE_BOUNDS.get(symbol)
        if bounds and record is not None:
            entry = acs.as_float(record.get("entry_price"))
            if entry is not None and not (bounds[0] <= entry <= bounds[1]):
                return "KEEP"  # labelled index future, non-index price data
        return "EQUITY_INDEX"
    if symbol in FOREX_FUTURES:
        return "FOREX"
    return "KEEP"


def is_scope_commodity(symbol: str) -> bool:
    return symbol in SCOPE_COMMODITY_FUTURES


# --------------------------------------------------------------------------- #
# Collection
# --------------------------------------------------------------------------- #
def normalise(source: str, record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not is_futures_labelled(record):
        return None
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
        "declared_class": declared_class(record),
        "dest": destination(symbol, record),
        "excluded_commodity": is_scope_commodity(symbol),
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
    }


def collect() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Return ({kept, excluded, all_closed}, audit)."""
    audit: Dict[str, Any] = {"per_source": {}, "quarantined": [], "units": collections.Counter(),
                            "by_symbol": collections.Counter(), "by_dest": collections.Counter()}
    kept: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    all_closed: List[Dict[str, Any]] = []
    for source, path in SOURCE_PATHS:
        raw = cms.load_source(path)
        rows = []
        for record in raw:
            row = normalise(source, record)
            if row is not None:
                rows.append(row)
        closed = [r for r in rows if r["status"] == "closed" and r["pnl"] is not None]
        open_n = sum(1 for r in rows if r["status"] == "open")
        audit["per_source"][source] = {
            "path": path, "rows_found": len(raw), "futures_rows": len(rows),
            "closed_with_pnl": len(closed), "open": open_n,
            "unknown": len(rows) - len(closed) - open_n,
        }
        for row in rows:
            audit["by_symbol"][row["symbol"]] += 1
            audit["by_dest"][row["dest"]] += 1
        all_closed.extend(closed)
        for row in closed:
            if row["excluded_commodity"]:
                excluded.append(row)
            else:
                kept.append(row)

    # Quarantine on the kept population (same guards as commodity_scan).
    clean = []
    for row in kept:
        bad = None
        if abs(row["pnl"]) > cms.MAX_ABS_PNL_PCT:
            bad = f"|pnl| {row['pnl']:.1f}% > {cms.MAX_ABS_PNL_PCT}%"
        elif row["entry"] and row["exit"]:
            ratio = row["exit"] / row["entry"]
            if not (cms.PRICE_RATIO_LO <= ratio <= cms.PRICE_RATIO_HI):
                bad = f"exit/entry {ratio:.3f} outside [{cms.PRICE_RATIO_LO}, {cms.PRICE_RATIO_HI}]"
        elif row["unit"] == "as-is" and row["pnl"] not in (0, None) and row["recomputed"] is None:
            bad = "unit ambiguous: |pnl| <= 1, no exit price to verify percent vs fraction"
        if bad:
            audit["quarantined"].append({k: row[k] for k in ("source", "symbol", "strategy", "pnl")} | {"why": bad})
        else:
            clean.append(row)

    seen = set()
    deduped = []
    dup_by_source = collections.Counter()
    for row in clean:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        if key in seen:
            dup_by_source[row["source"]] += 1
            continue
        seen.add(key)
        deduped.append(row)
    audit["duplicates_removed"] = dict(dup_by_source)

    # The excluded commodity rows and the full FUTURES-labelled set get the
    # same protocol dedupe key, so every count in the report is a deduped one.
    excluded_dedup = _dedupe(excluded)
    all_dedup = _dedupe(all_closed)
    audit["duplicates_removed_excluded"] = len(excluded) - len(excluded_dedup)
    audit["duplicates_removed_all"] = len(all_closed) - len(all_dedup)
    return {"kept": deduped, "excluded": excluded_dedup, "all_closed": all_dedup}, audit


def _dedupe(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    for row in rows:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def metrics_block(rows: Sequence[Dict[str, Any]], level: str = "subpop") -> Dict[str, Any]:
    pnls = [r["pnl"] for r in rows if r["pnl"] is not None]
    m = acs.compute_metrics(pnls)
    m["gate"] = acs.gate_status(m, level) if pnls else "INSUFFICIENT_N"
    m["top_symbol_share"] = acs.top_symbol_share([{"pnl": r["pnl"], "symbol": r["symbol"]} for r in rows]) if rows else None
    longs, shorts = acs.direction_split([{"direction": r["direction"]} for r in rows]) if rows else (None, None)
    m["long"], m["short"] = longs, shorts
    m["symbols"] = len({r["symbol"] for r in rows})
    m["strategies"] = len({r["strategy"] for r in rows})
    return m


def bootstrap_with_seed(values: Sequence[float], seed: int) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), resamples=acs.BOOTSTRAP_RESAMPLES, seed=seed)


def sharpe(returns: Sequence[float]) -> Optional[float]:
    return cms.sharpe(returns)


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
def h_u1(kept: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Residual FUTURES population: n>=30 with positive expectancy?"""
    m = metrics_block(kept)
    n = m.get("n") or 0
    if n < acs.GATE_SUBPOP_N:
        verdict = "INSUFFICIENT_N"
    elif m.get("boot_lo") is not None and m["boot_lo"] > 0:
        verdict = "PASS"
    else:
        verdict = "FAIL"
    # Also report the KEEP-only slice and the residual ex zero-PnL scratches.
    keep_only = [r for r in kept if r["dest"] == "KEEP"]
    nonzero = [r for r in kept if r["pnl"] != 0]
    return {"pooled": m, "verdict": verdict, "keep_only": metrics_block(keep_only),
            "ex_scratch": metrics_block(nonzero)}


def h_u2(kept: Sequence[Dict[str, Any]], excluded: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The historical PF 0.08 was measured on a mixed bag - PF per destination."""
    out: Dict[str, Any] = {}
    for dest in DESTINATIONS:
        rows = [r for r in kept if r["dest"] == dest]
        if dest == "COMMODITY":
            rows = rows + list(excluded)
        out[dest] = metrics_block(rows)
    out["all_futures_labelled"] = metrics_block(list(kept) + list(excluded), level="class")
    return out


def h_u3(kept: Sequence[Dict[str, Any]], equity_mean: Optional[float],
         equity_n: Optional[int]) -> Dict[str, Any]:
    """Equity-index futures mean PnL vs the equity class mean (sign only)."""
    rows = [r for r in kept if r["dest"] == "EQUITY_INDEX"]
    m = metrics_block(rows)
    es_nq = [r for r in rows if r["symbol"] in ("ES=F", "NQ=F")]
    m_esnq = metrics_block(es_nq)
    ex_ym = metrics_block([r for r in rows if r["symbol"] != "YM=F"])
    if m.get("n") is None or equity_mean is None:
        verdict = "INSUFFICIENT_N"
        agree = None
    else:
        agree = (m["avg"] > 0) == (equity_mean > 0)
        verdict = "AGREE" if agree else "DISAGREE"
        if (m.get("n") or 0) < acs.GATE_SUBPOP_N:
            verdict = "INSUFFICIENT_N(" + verdict + ")"
    return {"equity_index": m, "es_nq": m_esnq, "ex_ym": ex_ym, "equity_mean": equity_mean,
            "equity_n": equity_n, "sign_agrees": agree, "verdict": verdict}


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def load_equity_mean() -> Tuple[Optional[float], Optional[int]]:
    """The equity class mean is read from the equity report (documented figure).

    Column layout of the metrics table: population | n | WR | PF | avg | median | ...
    so avg is cells[4] and n is cells[1].
    """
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


def build() -> Dict[str, Any]:
    data, audit = collect()
    kept, excluded, all_closed = data["kept"], data["excluded"], data["all_closed"]
    equity_mean, equity_n = load_equity_mean()
    pooled = metrics_block(kept)
    pooled_class = metrics_block(kept, level="class")
    by_source = {}
    for source, _ in SOURCE_PATHS:
        by_source[source] = metrics_block([r for r in kept if r["source"] == source])
    by_symbol: Dict[str, Any] = {}
    for sym in sorted({r["symbol"] for r in kept}):
        by_symbol[sym] = metrics_block([r for r in kept if r["symbol"] == sym])
    by_strategy: Dict[str, Any] = {}
    for strat in sorted({r["strategy"] for r in kept}):
        by_strategy[strat] = metrics_block([r for r in kept if r["strategy"] == strat])
    strategies_ge30 = [s for s, m in by_strategy.items() if (m.get("n") or 0) >= acs.GATE_SUBPOP_N]
    ranked = sorted(by_strategy.items(), key=lambda kv: -(kv[1].get("avg") or -1e9))
    return {
        "audit": audit,
        "counts": {
            "kept": len(kept), "excluded_commodity": len(excluded),
            "futures_labelled_closed": len(all_closed),
            "excluded_symbols": dict(collections.Counter(r["symbol"] for r in excluded)),
            "kept_symbols": dict(collections.Counter(r["symbol"] for r in kept)),
            "by_dest": dict(collections.Counter(r["dest"] for r in kept)),
        },
        "pooled": pooled, "pooled_class": pooled_class,
        "by_source": by_source, "by_symbol": by_symbol, "by_strategy": by_strategy,
        "strategies_ge30": strategies_ge30,
        "top_strategies": [(s, m) for s, m in ranked[:10]],
        "bottom_strategies": [(s, m) for s, m in ranked[-10:]],
        "h_u1": h_u1(kept), "h_u2": h_u2(kept, excluded),
        "h_u3": h_u3(kept, equity_mean, equity_n),
        "boot_seed42": bootstrap_with_seed([r["pnl"] for r in kept], BOOT_SEED_SUBTASK),
        "dsr": dsr_estimate([r["pnl"] for r in kept],
                            len({r["strategy"] for r in all_closed})),
    }


def render(report: Dict[str, Any]) -> str:
    lines: List[str] = []
    c = report["counts"]
    lines.append("== FUTURES reclassification scan (read-only) ==")
    lines.append(f"FUTURES-labelled closed picks (deduped): {c['futures_labelled_closed']}")
    lines.append(f"  excluded as commodity (already in commodity report): {c['excluded_commodity']} {c['excluded_symbols']}")
    lines.append(f"  kept for this report: {c['kept']} {c['kept_symbols']}")
    lines.append(f"  by destination: {c['by_dest']}")
    lines.append("")
    for source, info in report["audit"]["per_source"].items():
        lines.append(f"[{source}] rows={info['rows_found']} futures={info['futures_rows']} "
                     f"closed={info['closed_with_pnl']} open={info['open']} unknown={info['unknown']}")
    lines.append(f"quarantined: {report['audit']['quarantined']}")
    lines.append(f"duplicates removed: {report['audit']['duplicates_removed']}")
    lines.append("")

    def block(label: str, m: Dict[str, Any]) -> str:
        return (f"{label:<22} n={m.get('n')!s:<5} WR={fmt(m.get('wr'))} PF={fmt(m.get('pf'))} "
                f"avg={fmt(m.get('avg'))} med={fmt(m.get('median'))} payoff={fmt(m.get('payoff'))} "
                f"wilson_lo={fmt(m.get('wilson_lo'))} boot=[{fmt(m.get('boot_lo'))},{fmt(m.get('boot_hi'))}] "
                f"gate={m.get('gate')}")

    lines.append("-- pooled --")
    lines.append(block("all FUTURES residual", report["pooled"]))
    lo, hi = report["boot_seed42"]
    lines.append(f"  seed 42 boot CI: [{fmt(lo)}, {fmt(hi)}]  (protocol seed "
                 f"[{fmt(report['pooled'].get('boot_lo'))}, {fmt(report['pooled'].get('boot_hi'))}])")
    lines.append("-- H-U1 residual --")
    lines.append(block("H-U1 pooled", report["h_u1"]["pooled"]))
    lines.append(f"  verdict: {report['h_u1']['verdict']}")
    lines.append(block("H-U1 ex scratch", report["h_u1"]["ex_scratch"]))
    lines.append(block("H-U1 KEEP only", report["h_u1"]["keep_only"]))
    lines.append("-- H-U2 per destination --")
    for dest, m in report["h_u2"].items():
        lines.append(block(dest, m))
    lines.append("-- H-U3 equity index vs equity --")
    lines.append(block("EQUITY_INDEX", report["h_u3"]["equity_index"]))
    lines.append(block("EQUITY_INDEX ex YM=F", report["h_u3"]["ex_ym"]))
    lines.append(block("ES=F+NQ=F", report["h_u3"]["es_nq"]))
    lines.append(f"  equity class mean: {fmt(report['h_u3']['equity_mean'])} (n={report['h_u3']['equity_n']}) "
                 f"sign_agrees={report['h_u3']['sign_agrees']} verdict={report['h_u3']['verdict']}")
    lines.append("-- per source --")
    for source, m in report["by_source"].items():
        lines.append(block(source, m))
    lines.append("-- per symbol --")
    for sym, m in report["by_symbol"].items():
        lines.append(block(sym, m))
    lines.append("-- per strategy (top/bottom by mean) --")
    for strat, m in report["top_strategies"]:
        lines.append(block("TOP " + strat, m))
    for strat, m in report["bottom_strategies"]:
        lines.append(block("BOT " + strat, m))
    lines.append("-- DSR --")
    lines.append(str(report["dsr"]))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    report = build()
    if argv and "--json" in argv:
        print(json.dumps(report, default=str, indent=2))
    else:
        print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
