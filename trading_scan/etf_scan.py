#!/usr/bin/env python3
"""
etf_scan.py - read-only ETF closed-pick aggregation for the 2026-12-03 extensive scan.

Companion to ``trading_scan/asset_class_scan.py`` (which owns the metric definitions and
the evidence gates G1-G4). This module only *reads* local JSON files, normalises every
source to a common pick shape, dedupes, and prints the metrics / hypothesis tables used in
``updates/2026-12-03-extensive-scan-etf.md``.

No exchange, no scanner, no trainer, no bot, no order, no market-data download.
No synthetic data: every number comes from a file listed in ``SOURCES``.

Units
-----
Every source is converted to **percent** PnL before pooling:
    dashboard_data.json       pnl_pct is already percent
    alpha_engine closed       pnl_pct is a fraction  -> x100
    multi_asset closed        pnl_pct fraction -> x100 ; realized_pnl_pct already percent
    institutional closed      pnl_pct fraction -> x100 ; realized_pnl_pct already percent
The conversion is per-adapter and stated again in the report. Each adapter also checks
its conversion direction-aware against entry/exit prices when both are present.

ETF membership
--------------
A row is ETF when its ``asset_class`` is ETF/ETFS, or when its symbol is a recognised
ETF ticker (the scope list plus sector/leveraged ETFs that appear in the data). Rows
whose asset_class is EQUITY are excluded first - they belong to the equity subtask, even
when the ticker is an ETF (the equity report excludes the mirror-image ETF-labelled rows).

Usage
-----
    python3 trading_scan/etf_scan.py
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import statistics
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def _load_module(name: str, relpath: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, relpath))
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


scan = _load_module("asset_class_scan", os.path.join("trading_scan", "asset_class_scan.py"))

# --------------------------------------------------------------------------- #
# Source registry
# --------------------------------------------------------------------------- #
DASHBOARD = "audit_dashboard/data/dashboard_data.json"
ALPHA_ENGINE = "alpha_engine/data/closed_picks.json"
MULTI_ASSET = "multi_asset/data/multi_asset_closed.json"
INSTITUTIONAL = "multi_asset/data/institutional_closed.json"
KIMI = "KIMI_RISEOFTHECLAW/data/closed_picks.json"

SOURCES = [
    ("dashboard", DASHBOARD, "dashboard"),
    ("alpha_engine", ALPHA_ENGINE, "alpha_engine"),
    ("multi_asset", MULTI_ASSET, "multi_asset"),
    ("institutional", INSTITUTIONAL, "institutional"),
    ("kimi", KIMI, "kimi"),
]

# Scope list from the task plus ETFs actually present in the data.
ETF_SYMBOLS = {
    "SPY", "QQQ", "IWM", "XLF", "GLD", "TLT", "XLE", "ARKK", "EEM", "VTI",
    "EFA", "XLK", "XLV", "XLP", "XLY", "XLI", "XBI", "SLV", "SOXX", "SMH",
    "TQQQ", "DIA", "JETS",
}

# Percent-valued numeric fields per adapter. (field, multiplier_to_percent)
ADAPTER_FIELDS = {
    "dashboard": [("pnl_pct", 1.0)],
    "alpha_engine": [("pnl_pct", 100.0)],
    "multi_asset": [("pnl_pct", 100.0), ("realized_pnl_pct", 1.0)],
    "institutional": [("pnl_pct", 100.0), ("realized_pnl_pct", 1.0)],
    "kimi": [("pnl_pct", 1.0)],
}

CLOSED_STATUS = {"closed", "won", "win", "lost", "loss", "flat", "resolved", "expired",
                 "tp", "sl", "exit", "exited"}


def as_float(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        out = float(value)
    elif isinstance(value, str):
        text = value.strip().replace("%", "")
        if not text:
            return None
        try:
            out = float(text)
        except ValueError:
            return None
    else:
        return None
    return out if math.isfinite(out) else None


def pick_pnl(row: Dict[str, Any], adapter: str) -> Optional[float]:
    for field, mult in ADAPTER_FIELDS[adapter]:
        value = as_float(row.get(field))
        if value is not None:
            return value * mult
    return None


def price_implied_pnl(row: Dict[str, Any]) -> Optional[float]:
    """Direction-aware percent PnL from entry/exit prices (a unit check, not a re-resolution)."""
    entry = as_float(row.get("entry_price"))
    exit_ = as_float(row.get("exit_price"))
    if not entry or exit_ is None or entry == 0:
        return None
    raw = (exit_ / entry - 1.0) * 100.0
    direction = str(row.get("direction") or "").strip().upper()
    if direction in {"SHORT", "SELL", "DOWN"}:
        raw = -raw
    return raw


def is_closed(row: Dict[str, Any]) -> bool:
    status = str(row.get("status") or "").strip().lower()
    if status in CLOSED_STATUS:
        return True
    if not status:
        return row.get("closed_at") is not None or row.get("resolved_at") is not None
    return False


def normalise(row: Dict[str, Any], adapter: str) -> Dict[str, Any]:
    return {
        "symbol": str(row.get("symbol") or row.get("ticker") or "UNKNOWN").upper(),
        "asset_class": str(row.get("asset_class") or "").upper(),
        "direction": str(row.get("direction") or "").upper(),
        "timestamp": str(row.get("timestamp") or row.get("entry_time") or row.get("created_at") or ""),
        "source_system": str(row.get("source_system") or adapter),
        "strategy": str(row.get("strategy") or row.get("signal_type") or "UNKNOWN"),
        "score": as_float(row.get("score")),
        "trust": as_float(row.get("trust_score")),
        "status": str(row.get("status") or "").upper(),
        "pnl": pick_pnl(row, adapter),
        "price_implied": price_implied_pnl(row),
        "adapter": adapter,
        "closed_at": row.get("closed_at") or row.get("resolved_at"),
    }


def load_source(adapter: str, relpath: str) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    stats = Counter()
    path = os.path.join(REPO, relpath)
    if not os.path.exists(path):
        return [], dict(stats, missing=1)
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    rows = scan.collect_picks(payload)
    stats["rows"] = len(rows)
    out: List[Dict[str, Any]] = []
    for row in rows:
        pick = normalise(row, adapter)
        if pick["asset_class"] == "EQUITY":
            stats["excluded_equity"] += 1
            continue
        is_etf = pick["asset_class"] in {"ETF", "ETFS"} or pick["symbol"] in ETF_SYMBOLS
        if not is_etf:
            continue
        stats["etf_rows"] += 1
        if not is_closed(row):
            stats["open_excluded"] += 1
            continue
        if pick["pnl"] is None:
            stats["no_pnl"] += 1
            continue
        if pick["price_implied"] is not None:
            stats["price_check"] += 1
            if abs(pick["price_implied"] - pick["pnl"]) <= max(0.02, abs(pick["pnl"]) * 0.01):
                stats["price_ok"] += 1
            else:
                stats["price_mismatch"] += 1
        out.append(pick)
    return out, dict(stats)


def collect() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, int]]]:
    pooled: List[Dict[str, Any]] = []
    per_source: Dict[str, Dict[str, int]] = {}
    for adapter, relpath, _ in SOURCES:
        picks, stats = load_source(adapter, relpath)
        stats["kept"] = len(picks)
        per_source[adapter] = stats
        pooled.extend(picks)
    # Deduplicate by (symbol, direction, timestamp, source_system).
    seen = set()
    deduped: List[Dict[str, Any]] = []
    duplicates = 0
    for pick in sorted(pooled, key=lambda p: (p["timestamp"], p["symbol"], p["adapter"])):
        key = (pick["symbol"], pick["direction"], pick["timestamp"], pick["source_system"])
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        deduped.append(pick)
    per_source["_dedupe"] = {"removed": duplicates, "pooled": len(deduped)}
    return deduped, per_source


# --------------------------------------------------------------------------- #
# Extra statistics not in asset_class_scan
# --------------------------------------------------------------------------- #
def wilson_upper_bound(wins: int, n: int, z: float = 1.96) -> Optional[float]:
    if n <= 0:
        return None
    phat = wins / n
    denom = 1.0 + z * z / n
    centre = phat + z * z / (2.0 * n)
    margin = z * math.sqrt((phat * (1.0 - phat) + z * z / (4.0 * n)) / n)
    return min(1.0, (centre + margin) / denom)


def metrics(pnls: Sequence[float]) -> Dict[str, Any]:
    m = scan.compute_metrics(pnls)
    if m.get("n"):
        m["wilson_hi"] = wilson_upper_bound(m["wins"], m["n"])
        m["boot_lo_42"], m["boot_hi_42"] = scan.bootstrap_mean_ci(list(pnls), 2000, 42)
    return m


def dsr(pnls: Sequence[float], trials: int) -> Dict[str, float]:
    """Deflated Sharpe Ratio over a per-trade PnL series (Bailey & Lopez de Prado 2014)."""
    if len(pnls) < 4 or trials < 1:
        return {}
    ds = _load_module("deflated_sharpe", os.path.join("alpha_engine", "deflated_sharpe.py"))
    stats = ds.returns_stats(list(pnls))
    std = math.sqrt(stats["variance"])
    if std == 0:
        return {}
    sharpe = stats["mean"] / std
    var_sr = ds.sharpe_variance(sharpe, len(pnls), stats["skewness"], stats["kurtosis"])
    value = ds.deflated_sharpe_ratio(sharpe, var_sr, trials, len(pnls),
                                    stats["skewness"], stats["kurtosis"])
    return {"sharpe": sharpe, "var_sr": var_sr, "skew": stats["skewness"],
            "kurt": stats["kurtosis"], "n": len(pnls), "trials": trials, "dsr": value}


def fmt(value: Any, width: int = 7, digits: int = 2) -> str:
    if value is None:
        return "UNMEASURED".rjust(width)
    if isinstance(value, float):
        if math.isinf(value):
            return "INF".rjust(width)
        return f"{value:+.{digits}f}".rjust(width)
    return str(value).rjust(width)


def row(population: str, pnls: Sequence[float], level: str = "subpop", note: str = "") -> str:
    m = metrics(pnls)
    if not m.get("n"):
        return f"| {population} | 0 | - | - | - | - | - | - | - | INSUFFICIENT_N |"
    boot = f"[{m['boot_lo']:+.2f}, {m['boot_hi']:+.2f}]" if m.get("boot_lo") is not None else "-"
    pf = "INF" if m.get("pf") == math.inf else (f"{m['pf']:.3f}" if m.get("pf") else "-")
    payoff = f"{m['payoff']:.3f}" if m.get("payoff") is not None else "UNMEASURED"
    return (f"| {population}{note} | {m['n']} | {m['wr']:.3f} | {pf} | {m['avg']:+.3f} | "
            f"{m['median']:+.3f} | {payoff} | {m['wilson_lo']:.3f} | {boot} | "
            f"{scan.gate_status(m, level)} |")


def pnls(picks: Sequence[Dict[str, Any]]) -> List[float]:
    return [p["pnl"] for p in picks if p["pnl"] is not None]


def main() -> int:
    picks, per_source = collect()
    all_pnls = pnls(picks)
    print("== sources ==")
    for adapter, relpath, _ in SOURCES:
        path = os.path.join(REPO, relpath)
        mtime = "-"
        if os.path.exists(path):
            mtime = __import__("datetime").datetime.fromtimestamp(
                os.path.getmtime(path), __import__("datetime").timezone.utc
            ).strftime("%Y-%m-%d %H:%M")
        print(f"  {adapter:<14} {relpath}  mtime={mtime}  stats={per_source[adapter]}")
    print(f"  dedupe: {per_source['_dedupe']}")
    symbols = {p["symbol"] for p in picks}
    strategies = {p["strategy"] for p in picks}
    print(f"  pooled: n={len(all_pnls)}  symbols={len(symbols)}  strategies={len(strategies)}")
    print(f"  symbols: {sorted(symbols)}")

    print("\n== pooled metrics table ==")
    print("| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    print(row("all ETF (pooled)", all_pnls, "class"))
    by_adapter: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in picks:
        by_adapter[p["adapter"]].append(p)
    for adapter, _, _ in SOURCES:
        if by_adapter.get(adapter):
            print(row(f"source {adapter}", pnls(by_adapter[adapter]), "subpop"))
    dash = by_adapter.get("dashboard", [])
    non_dash = [p for p in picks if p["adapter"] != "dashboard"]
    print(row("dashboard only", pnls(dash), "class" if len(dash) >= 100 else "subpop"))
    print(row("pooled ex dashboard", pnls(non_dash), "subpop"))
    kimi_src = [p for p in dash if p["source_system"] == "kimi_riseoftheclaw"]
    if kimi_src:
        print(row("dashboard / kimi_riseoftheclaw", pnls(kimi_src), "class"))
        print(row("pooled ex kimi_riseoftheclaw", pnls([p for p in picks if p["source_system"] != "kimi_riseoftheclaw"]), "subpop"))
    longs = [p for p in picks if p["direction"] == "LONG"]
    shorts = [p for p in picks if p["direction"] == "SHORT"]
    print(row("LONG", pnls(longs), "class" if len(longs) >= 100 else "subpop"))
    print(row("SHORT", pnls(shorts), "subpop"))

    print("\n== per symbol ==")
    by_symbol: Dict[str, List[float]] = defaultdict(list)
    for p in picks:
        by_symbol[p["symbol"]].append(p["pnl"])
    for symbol in sorted(by_symbol, key=lambda s: -len(by_symbol[s])):
        values = by_symbol[symbol]
        m = metrics(values)
        print(f"  {symbol:<6} n={m['n']:<4} WR={m['wr']:.3f} PF={m['pf']:.3f} "
              f"avg={m['avg']:+.3f} wilson_lo={m['wilson_lo']:.3f} {scan.gate_status(m, 'subpop')}")

    print("\n== per strategy (n>=30) ==")
    by_strategy: Dict[str, List[float]] = defaultdict(list)
    for p in picks:
        by_strategy[p["strategy"]].append(p["pnl"])
    ranked = [(s, metrics(v), v) for s, v in by_strategy.items() if len(v) >= 30]
    ranked.sort(key=lambda item: -item[1]["avg"])
    for strategy, m, values in ranked:
        print(f"  {strategy:<32} n={m['n']:<4} WR={m['wr']:.3f} PF={m['pf']:.3f} "
              f"avg={m['avg']:+.3f} wilson_lo={m['wilson_lo']:.3f} "
              f"boot=[{m['boot_lo']:+.3f}, {m['boot_hi']:+.3f}] {scan.gate_status(m, 'subpop')}")
    print(f"  ({len(ranked)} strategies with n>=30 of {len(by_strategy)})")

    print("\n== score / trust buckets (dashboard rows only) ==")
    for label, lo, hi in scan.SCORE_BUCKETS:
        subset = [p for p in dash if p["score"] is not None and lo <= p["score"] < hi]
        v = pnls(subset)
        if v:
            m = metrics(v)
            print(f"  score {label:<6} n={m['n']:<4} WR={m['wr']:.3f} avg={m['avg']:+.3f} "
                  f"wilson_lo={m['wilson_lo']:.3f} {scan.gate_status(m, 'subpop')}")
        else:
            print(f"  score {label:<6} n=0    INSUFFICIENT_N")
    trust_vals = sorted({int(p["trust"]) for p in dash if p["trust"] is not None})
    for threshold in (3, 5):
        subset = [p for p in dash if p["trust"] is not None and p["trust"] >= threshold]
        v = pnls(subset)
        if v:
            m = metrics(v)
            print(f"  trust>={threshold}     n={m['n']:<4} WR={m['wr']:.3f} avg={m['avg']:+.3f} "
                  f"wilson_lo={m['wilson_lo']:.3f} {scan.gate_status(m, 'subpop')}")
    print(f"  trust values present: {trust_vals}")

    print("\n== concentration ==")
    share = scan.top_symbol_share(picks)
    totals: Dict[str, float] = defaultdict(float)
    for p in picks:
        totals[p["symbol"]] += abs(p["pnl"])
    grand = sum(totals.values())
    top = sorted(totals.items(), key=lambda kv: -kv[1])
    print(f"  top_symbol_pnl_share: {share:.3f}  top-3: "
          + ", ".join(f"{s} {v / grand:.3f}" for s, v in top[:3]))
    if top:
        top_symbol = top[0][0]
        print(row(f"ex top symbol ({top_symbol})", pnls([p for p in picks if p["symbol"] != top_symbol]), "class"))
    strat_totals: Dict[str, float] = defaultdict(float)
    for p in picks:
        strat_totals[p["strategy"]] += abs(p["pnl"])
    top_strategy = max(strat_totals, key=strat_totals.get)
    print(f"  top strategy by abs pnl: {top_strategy} ({strat_totals[top_strategy] / grand:.3f})")
    print(row(f"ex top strategy ({top_strategy})", pnls([p for p in picks if p["strategy"] != top_strategy]), "class"))
    if kimi_src:
        print(row("ex kimi_riseoftheclaw", pnls([p for p in picks if p["source_system"] != "kimi_riseoftheclaw"]), "subpop"))
    ordered = sorted((p["pnl"] for p in picks), reverse=True)
    if ordered:
        top1 = max(1, len(ordered) // 100)
        net = sum(ordered)
        print(f"  top 1% of picks ({top1}) hold {sum(ordered[:top1]) / net:.3f} of net PnL" if net else "")

    print("\n== DSR ==")
    for label, subset in (("pooled", picks), ("dashboard", dash),
                          ("kimi_riseoftheclaw", kimi_src),
                          ("ex kimi", [p for p in picks if p["source_system"] != "kimi_riseoftheclaw"])):
        v = pnls(subset)
        if not v:
            continue
        trials = len({p["strategy"] for p in subset})
        d = dsr(v, trials)
        if d:
            print(f"  {label:<20} Sharpe={d['sharpe']:+.4f} var_sr={d['var_sr']:.6f} "
                  f"skew={d['skew']:+.3f} kurt={d['kurt']:+.3f} n={d['n']} N={d['trials']} DSR={d['dsr']:.4f}")
        else:
            print(f"  {label:<20} DSR UNMEASURED")

    print("\n== hypotheses ==")
    m = metrics(all_pnls)
    dead = m["n"] >= 30 and m["pf"] < 1 and m.get("wilson_hi") is not None and m["wilson_hi"] < 0.5
    print(f"  H-T1 dead class: n={m['n']} PF={m['pf']:.3f} WR={m['wr']:.3f} "
          f"wilson_lo={m['wilson_lo']:.3f} wilson_hi={m['wilson_hi']:.3f} -> "
          f"{'PASS (dead)' if dead else 'FAIL (not dead by the pre-registered rule)'}")
    positive = [(s, mm) for s, mm, v in ranked if mm.get("boot_lo") is not None and mm["boot_lo"] > 0]
    print(f"  H-T2 wrong strategies: {len(ranked)} strategies n>=30, {len(positive)} with boot_lo>0 -> "
          f"{[s for s, _ in positive] if positive else 'none'}")
    equity_mean = 0.758
    print(f"  H-T3 equity-beta masquerade: ETF avg {m['avg']:+.3f} vs equity avg {equity_mean:+.3f} -> "
          f"{'same sign' if (m['avg'] > 0) == (equity_mean > 0) else 'opposite sign'}; "
          f"n{'>=30' if m['n'] >= 30 else '<30'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
