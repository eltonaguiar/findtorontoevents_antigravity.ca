#!/usr/bin/env python3
"""
equity_scan.py - read-only EQUITY closed-pick aggregation for the 2026-12-03 extensive scan.

Companion to ``trading_scan/asset_class_scan.py`` (which owns the metric definitions and the
evidence gates G1-G4). This module only *reads* local JSON files, normalises each source to a
common pick shape, dedupes, and prints the metrics/hypotheses tables used in
``updates/2026-12-03-extensive-scan-equity.md``.

No exchange, no scanner, no trainer, no bot, no order.
No synthetic data: every number comes from a file listed in ``SOURCES``.

Units
-----
Every source is converted to **percent** PnL before pooling:
    dashboard_data.json       pnl_pct is already percent
    alpha_engine closed       pnl_pct is a fraction  -> x100
    multi_asset closed        pnl_pct/realized_pnl_pct fraction -> x100
    institutional closed      pnl_pct fraction       -> x100
    STOCKS/competition        return_pct is percent
    STOCKS/competition/forward_picks  pnl_pct is percent
The conversion is per-adapter and stated again in the report.

ETF exclusion
-------------
The protocol puts ETFs in their own asset class, so rows whose symbol is a known ETF are
dropped from the equity pool (they are counted and printed, never silently discarded).

Usage
-----
    python3 trading_scan/equity_scan.py
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import statistics
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import asset_class_scan as acs  # noqa: E402  (local, pure-stdlib metric module)

# Known ETF symbols (any row carrying one of these is ETF, not equity).
ETF_SYMBOLS = {
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO", "IVV", "GLD", "SLV", "TLT", "IEF", "SHY",
    "AGG", "LQD", "BND", "HYG", "EEM", "FXI", "KWEB", "ARKK", "TQQQ", "SQQQ", "UVXY",
    "XLK", "XLE", "XLF", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "SMH", "SOXX",
    "GDX", "IBB", "XBI", "JETS", "VNQ", "USO", "UNG",
}

CRYPTO_SUFFIXES = ("USDT", "USDC", "BUSD", "-USD", "USD", "BTC", "ETH")


def num(value: Any) -> Optional[float]:
    return acs.as_float(value)


def is_etf(symbol: str) -> bool:
    return str(symbol).upper() in ETF_SYMBOLS


def is_crypto_like(symbol: str) -> bool:
    text = str(symbol).upper()
    return any(text.endswith(suffix) for suffix in CRYPTO_SUFFIXES) or text in {
        "BTC", "ETH", "SOL", "DOGE", "AVAX", "LINK", "BNB", "DOT", "ADA", "XRP", "TRX",
    }


def make(symbol, direction, timestamp, source_system, strategy, pnl_pct, score=None,
         trust=None, tag="", file=""):
    token = str(direction or "").strip().upper()
    direction = "LONG" if token in {"LONG", "BUY", "UP", "BULL"} else (
        "SHORT" if token in {"SHORT", "SELL", "DOWN", "BEAR"} else None)
    return {
        "symbol": str(symbol),
        "direction": direction,
        "timestamp": str(timestamp) if timestamp else None,
        "source_system": str(source_system),
        "strategy": str(strategy) if strategy else "unknown",
        "pnl": pnl_pct,
        "score": score,
        "trust": trust,
        "tag": tag,
        "file": file,
    }


# --------------------------------------------------------------------------- #
# Adapters - one per source file
# --------------------------------------------------------------------------- #
def load_dashboard(path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    payload = json.load(open(path, encoding="utf-8"))
    rows = payload.get("picks", {}).get("recent_closed", [])
    out, stats = [], {"rows": len(rows), "equity_rows": 0, "etf_excluded": 0, "kept": 0}
    for row in rows:
        if str(row.get("asset_class", "")).upper() != "EQUITY":
            continue
        stats["equity_rows"] += 1
        symbol = row.get("symbol")
        if is_etf(symbol):
            stats["etf_excluded"] += 1
            continue
        pnl = num(row.get("pnl_pct"))
        if pnl is None:
            continue
        out.append(make(symbol, row.get("direction"), row.get("timestamp") or row.get("closed_at"),
                        row.get("source_system") or "dashboard", row.get("strategy"), pnl,
                        score=num(row.get("score")), trust=num(row.get("trust_score")),
                        tag="dashboard", file=path))
        stats["kept"] += 1
    return out, stats


def load_alpha_engine(path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    payload = json.load(open(path, encoding="utf-8"))
    rows = payload if isinstance(payload, list) else payload.get("picks", [])
    out, stats = [], {"rows": len(rows), "equity_rows": 0, "etf_excluded": 0, "kept": 0}
    for row in rows:
        if str(row.get("asset_class", "")).upper() not in {"EQUITY", "STOCKS", "CHEAP_STOCKS"}:
            continue
        stats["equity_rows"] += 1
        symbol = row.get("symbol")
        if is_etf(symbol) or is_crypto_like(symbol):
            stats["etf_excluded"] += 1
            continue
        pnl = num(row.get("pnl_pct"))
        if pnl is None:
            continue
        out.append(make(symbol, row.get("direction"), row.get("timestamp") or row.get("entry_date"),
                        row.get("source_system") or "alpha_engine", row.get("strategy"), pnl * 100.0,
                        score=num(row.get("confidence")), tag="alpha_engine", file=path))
        stats["kept"] += 1
    return out, stats


def load_multi_asset(path: str, tag: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows = json.load(open(path, encoding="utf-8"))
    out, stats = [], {"rows": len(rows), "equity_rows": 0, "etf_excluded": 0, "kept": 0}
    for row in rows:
        if str(row.get("asset_class", "")).upper() not in {"EQUITY", "PENNY_STOCK"}:
            continue
        stats["equity_rows"] += 1
        symbol = row.get("symbol")
        if is_etf(symbol):
            stats["etf_excluded"] += 1
            continue
        pnl = num(row.get("pnl_pct"))
        if pnl is None:
            pnl = num(row.get("realized_pnl_pct"))
        if pnl is None:
            continue
        out.append(make(symbol, row.get("direction"), row.get("timestamp") or row.get("closed_at"),
                        row.get("source_system") or tag, row.get("strategy"), pnl * 100.0,
                        score=num(row.get("confidence")), tag=tag, file=path))
        stats["kept"] += 1
    return out, stats


def load_competition(path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    payload = json.load(open(path, encoding="utf-8"))
    out, stats = [], {"rows": 0, "equity_rows": 0, "etf_excluded": 0, "kept": 0}
    for result in payload.get("results", []):
        for trade in result.get("trades", []):
            stats["rows"] += 1
            if str(trade.get("action")).upper() != "SELL":
                continue  # only exits are closed trades
            stats["equity_rows"] += 1
            symbol = trade.get("ticker")
            if is_etf(symbol):
                stats["etf_excluded"] += 1
                continue
            pnl = num(trade.get("return_pct"))
            if pnl is None:
                continue
            # One file holds many algorithms: the producing system is (file, algorithm),
            # so the algorithm is part of source_system. Without it the protocol dedupe key
            # would merge different strategies that traded the same symbol on the same day.
            out.append(make(symbol, "LONG", trade.get("timestamp_est") or trade.get("date"),
                            "stocks_competition::" + str(result.get("short_name")),
                            result.get("short_name"), pnl,
                            score=num(trade.get("score")), tag="competition_backtest", file=path))
            stats["kept"] += 1
    return out, stats


def load_forward(path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    payload = json.load(open(path, encoding="utf-8"))
    rows = payload.get("picks", []) if isinstance(payload, dict) else payload
    out, stats = [], {"rows": len(rows), "equity_rows": 0, "etf_excluded": 0, "kept": 0}
    for row in rows:
        cls = str(row.get("asset_class", "")).lower()
        if cls not in {"stocks", "equity", "penny_stocks"}:
            continue
        if str(row.get("status", "")).upper() not in {"WON", "LOST"}:
            continue
        stats["equity_rows"] += 1
        symbol = row.get("ticker") or row.get("symbol")
        if not symbol:
            continue
        if is_etf(symbol):
            stats["etf_excluded"] += 1
            continue
        pnl = num(row.get("pnl_pct"))
        if pnl is None:
            continue
        out.append(make(symbol, row.get("action"), row.get("generated_at") or row.get("resolved_at"),
                        "stock_forward::" + str(row.get("algorithm")), row.get("algorithm"), pnl,
                        score=num(row.get("score")), tag="forward_" + cls, file=path))
        stats["kept"] += 1
    return out, stats


SOURCES = [
    ("dashboard", "audit_dashboard/data/dashboard_data.json", load_dashboard),
    ("alpha_engine", "alpha_engine/data/closed_picks.json", load_alpha_engine),
    ("multi_asset", "multi_asset/data/multi_asset_closed.json",
     lambda p: load_multi_asset(p, "multi_asset")),
    ("institutional", "multi_asset/data/institutional_closed.json",
     lambda p: load_multi_asset(p, "institutional")),
    ("competition", "STOCKS/competition/competition-stocks.json", load_competition),
    ("forward", "STOCKS/competition/forward_picks.json", load_forward),
]


def collect() -> Tuple[List[Dict[str, Any]], List[Tuple[str, Dict[str, Any]]]]:
    picks: List[Dict[str, Any]] = []
    stats: List[Tuple[str, Dict[str, Any]]] = []
    for name, rel, loader in SOURCES:
        path = os.path.join(REPO_ROOT, rel)
        if not os.path.exists(path):
            stats.append((name, {"missing": True}))
            continue
        rows, st = loader(path)
        picks.extend(rows)
        stats.append((name, st))
    # Dedupe by (symbol, direction, timestamp, source_system). Rows without a timestamp
    # cannot be matched to another row, so they keep a unique synthetic key (never merged).
    seen = set()
    deduped = []
    removed = 0
    for idx, pick in enumerate(picks):
        if pick["timestamp"]:
            key = (pick["symbol"], pick["direction"], pick["timestamp"], pick["source_system"])
        else:
            key = ("__untimed__", idx)
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        deduped.append(pick)
    return deduped, stats + [("dedupe", {"removed": removed, "kept": len(deduped)})]


# --------------------------------------------------------------------------- #
# Metrics helpers
# --------------------------------------------------------------------------- #
def metrics(pnls: Sequence[float], level: str = "subpop") -> Dict[str, Any]:
    m = acs.compute_metrics(list(pnls))
    if m.get("n"):
        m["gate"] = acs.gate_status(m, level)
    else:
        m["gate"] = "INSUFFICIENT_N"
    return m


def bootstrap_both(pnls: Sequence[float]) -> Tuple[Tuple[Optional[float], Optional[float]],
                                                  Tuple[Optional[float], Optional[float]]]:
    return (acs.bootstrap_mean_ci(list(pnls)), acs.bootstrap_mean_ci(list(pnls), seed=42))


def row(label: str, m: Dict[str, Any], level: str = "subpop") -> str:
    if not m.get("n"):
        return f"| {label} | 0 | - | - | - | - | - | - | - | INSUFFICIENT_N |"
    boot = f"[{m['boot_lo']:+.3f}, {m['boot_hi']:+.3f}]" if m.get("boot_lo") is not None else "UNMEASURED"
    pf = "INF" if m.get("pf") == math.inf else (f"{m['pf']:.3f}" if m.get("pf") is not None else "UNMEASURED")
    payoff = f"{m['payoff']:.3f}" if m.get("payoff") is not None else "UNMEASURED"
    return (f"| {label} | {m['n']} | {m['wr']:.3f} | {pf} | {m['avg']:+.3f} | {m['median']:+.3f} | "
            f"{payoff} | {m['wilson_lo']:.3f} | {boot} | {acs.gate_status(m, level)} |")


def sub(picks: Sequence[Dict[str, Any]], pred) -> List[float]:
    return [p["pnl"] for p in picks if pred(p) and p["pnl"] is not None]


# --------------------------------------------------------------------------- #
# DSR - reuse alpha_engine/deflated_sharpe.py read-only
# --------------------------------------------------------------------------- #
def load_dsr_module():
    path = os.path.join(REPO_ROOT, "alpha_engine", "deflated_sharpe.py")
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location("_deflated_sharpe_for_scan", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception:
        return None
    return module


def dsr(pnls: Sequence[float], n_trials: int) -> Dict[str, Any]:
    module = load_dsr_module()
    if module is None or len(pnls) < 4:
        return {"measured": False}
    try:
        values = [float(x) for x in pnls]
        mean = statistics.fmean(values)
        std = statistics.stdev(values)
        if std == 0:
            return {"measured": False}
        sharpe = mean / std
        stats = module.returns_stats(values)
        var = module.sharpe_variance(sharpe, len(values), stats["skewness"], stats["kurtosis"])
        prob = module.deflated_sharpe_ratio(sharpe, var, n_trials, len(values),
                                           stats["skewness"], stats["kurtosis"])
        return {"measured": True, "sharpe": sharpe, "var": var, "skew": stats["skewness"],
                "kurtosis": stats["kurtosis"], "n_trials": n_trials, "dsr": prob}
    except Exception as exc:  # UNMEASURED, never a guess
        return {"measured": False, "error": str(exc)}


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def main() -> int:
    picks, stats = collect()
    pnls = [p["pnl"] for p in picks]
    out: List[str] = []

    out.append("## source stats")
    for name, st in stats:
        out.append(f"- {name}: {st}")

    out.append("\n## pooled")
    m = metrics(pnls, "class")
    out.append(row("all EQUITY (pooled)", m, "class"))
    out.append(f"symbols: {len(set(p['symbol'] for p in picks))}  "
               f"strategies: {len(set(p['strategy'] for p in picks))}  "
               f"tags: {dict(Counter(p['tag'] for p in picks))}")

    boot_proto, boot42 = bootstrap_both(pnls)
    out.append(f"bootstrap seed 20261203: [{boot_proto[0]:+.3f}, {boot_proto[1]:+.3f}]  "
               f"seed 42: [{boot42[0]:+.3f}, {boot42[1]:+.3f}]")

    out.append("\n## per source tag")
    for tag in sorted(set(p["tag"] for p in picks)):
        values = sub(picks, lambda p, t=tag: p["tag"] == t)
        out.append(row(tag, metrics(values)))

    out.append("\n## direction")
    for direction in ("LONG", "SHORT"):
        values = sub(picks, lambda p, d=direction: p["direction"] == d)
        out.append(row(direction, metrics(values)))
    undirected = sub(picks, lambda p: p["direction"] is None)
    if undirected:
        out.append(row("no direction", metrics(undirected)))

    out.append("\n## pooled slices (backtest vs forward/live)")
    out.append(row("pooled ex competition (backtest)",
                   metrics(sub(picks, lambda p: p["tag"] != "competition_backtest"), "class"), "class"))
    out.append(row("forward only (stocks+penny+equity)",
                   metrics(sub(picks, lambda p: p["tag"].startswith("forward_")), "class"), "class"))
    out.append(row("dashboard only", metrics(sub(picks, lambda p: p["tag"] == "dashboard"), "class"), "class"))
    share = acs.top_symbol_share(picks)
    out.append(f"top_symbol_pnl_share (pooled): {share:.3f}" if share is not None else "top_symbol_pnl_share: UNMEASURED")

    out.append("\n## dashboard score buckets (percent scale only)")
    dash = [p for p in picks if p["tag"] == "dashboard"]
    for label, lo, hi in acs.SCORE_BUCKETS:
        values = sub(dash, lambda p, lo=lo, hi=hi: p["score"] is not None and lo <= p["score"] < hi)
        out.append(row(f"dashboard score {label}", metrics(values)))

    out.append("\n## dashboard trust buckets")
    for label, pred in (("trust >=5", lambda p: p["trust"] is not None and p["trust"] >= 5),
                        ("trust >=3", lambda p: p["trust"] is not None and p["trust"] >= 3),
                        ("trust <3", lambda p: p["trust"] is not None and p["trust"] < 3)):
        out.append(row(label, metrics(sub(dash, pred))))

    # H-E1
    out.append("\n## H-E1 score>=50 AND trust>=3 vs rest (dashboard only)")
    hi = sub(dash, lambda p: p["score"] is not None and p["trust"] is not None
             and p["score"] >= 50 and p["trust"] >= 3)
    lo = sub(dash, lambda p: not (p["score"] is not None and p["trust"] is not None
                                 and p["score"] >= 50 and p["trust"] >= 3))
    m_hi, m_lo = metrics(hi), metrics(lo)
    out.append(row("score>=50 & trust>=3", m_hi))
    out.append(row("rest", m_lo))
    verdict = "INSUFFICIENT_N"
    if m_hi.get("n", 0) >= 30 and m_lo.get("n", 0) >= 30:
        verdict = "PASS" if (m_hi["wr"] > m_lo["wr"] and m_hi["avg"] > m_lo["avg"]) else "FAIL"
    out.append(f"H-E1 verdict: {verdict}")

    # H-E2
    out.append("\n## H-E2 net-negative despite high WR")
    avg_win = statistics.fmean([x for x in pnls if x > 0]) if any(x > 0 for x in pnls) else None
    avg_loss = statistics.fmean([x for x in pnls if x < 0]) if any(x < 0 for x in pnls) else None
    out.append(f"WR {m['wr']:.3f}  avg win {avg_win:+.3f}  avg loss {avg_loss:+.3f}  "
               f"payoff {(avg_win / abs(avg_loss)) if avg_win and avg_loss else 'UNMEASURED'}")
    if m["wr"] > 0.5 and avg_win is not None and avg_loss is not None:
        out.append("H-E2 verdict: " + ("PASS" if avg_win < abs(avg_loss) else "FAIL"))
    else:
        out.append("H-E2 verdict: FAIL (WR is not above 50%)")

    # H-E3
    out.append("\n## H-E3 concentration - drop top symbol / top strategy")
    by_symbol: Dict[str, float] = defaultdict(float)
    for p in picks:
        by_symbol[p["symbol"]] += abs(p["pnl"])
    top_symbol = max(by_symbol, key=by_symbol.get)
    by_strategy: Dict[str, float] = defaultdict(float)
    for p in picks:
        by_strategy[p["strategy"]] += abs(p["pnl"])
    top_strategy = max(by_strategy, key=by_strategy.get)
    out.append(f"top symbol by |pnl|: {top_symbol} ({by_symbol[top_symbol]:.1f})  "
               f"top strategy: {top_strategy} ({by_strategy[top_strategy]:.1f})")
    base_avg = m["avg"]
    ex_sym = sub(picks, lambda p: p["symbol"] != top_symbol)
    ex_strat = sub(picks, lambda p: p["strategy"] != top_strategy)
    ex_both = sub(picks, lambda p: p["symbol"] != top_symbol and p["strategy"] != top_strategy)
    m_sym, m_strat, m_both = metrics(ex_sym), metrics(ex_strat), metrics(ex_both)
    out.append(row(f"ex symbol {top_symbol}", m_sym, "class"))
    out.append(row(f"ex strategy {top_strategy}", m_strat, "class"))
    out.append(row("ex both", m_both, "class"))
    flips = [name for name, mm in ((f"ex {top_symbol}", m_sym), (f"ex {top_strategy}", m_strat),
                                  ("ex both", m_both))
             if (mm["avg"] > 0) != (base_avg > 0)]
    out.append(f"H-E3 verdict: {'FAIL (result flips: ' + ', '.join(flips) + ')' if flips else 'PASS (sign unchanged)'}")

    out.append("\n## symbols n>=30")
    by_sym: Dict[str, List[float]] = defaultdict(list)
    for p in picks:
        by_sym[p["symbol"]].append(p["pnl"])
    for symbol in sorted(by_sym, key=lambda s: -len(by_sym[s])):
        if len(by_sym[symbol]) >= 30:
            out.append(row(symbol, metrics(by_sym[symbol])))

    out.append("\n## strategies n>=30 (all)")
    by_strat: Dict[str, List[float]] = defaultdict(list)
    for p in picks:
        by_strat[p["strategy"]].append(p["pnl"])
    ranked = sorted([(s, v) for s, v in by_strat.items() if len(v) >= 30],
                    key=lambda kv: -statistics.fmean(kv[1]))
    for strategy, values in ranked:
        out.append(row(strategy, metrics(values)))

    # DSR
    out.append("\n## DSR")
    n_trials = len(set(p["strategy"] for p in picks))
    result = dsr(pnls, n_trials)
    out.append(f"distinct strategies (N): {n_trials}")
    if result["measured"]:
        out.append(f"sharpe {result['sharpe']:+.4f}  var {result['var']:.6f}  skew {result['skew']:+.3f}  "
                   f"excess kurtosis {result['kurtosis']:+.3f}  DSR {result['dsr']:.4g}")
    else:
        out.append(f"DSR UNMEASURED: {result.get('error', 'module or sample unavailable')}")

    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
