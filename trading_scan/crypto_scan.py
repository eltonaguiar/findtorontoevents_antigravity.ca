#!/usr/bin/env python3
"""
crypto_scan.py - read-only CRYPTO deep scan over the real closed-pick sources.

This is a thin driver around trading_scan/asset_class_scan.py (which implements
the metric definitions and evidence gates of
updates/2026-12-03-extensive-scan-protocol.md). It only READS local JSON files,
never contacts an exchange, never places an order and never writes files.

What it does
------------
1. Reads crypto closed picks from the real sources listed in SOURCES.
2. Classifies crypto by asset_class when present, else by symbol suffix
   (USDT/USDC/BTC/ETH/BNB), else by a bare-major list only when the row carries
   crypto evidence (e.g. data_source == binance).
3. Deduplicates by (symbol, direction, timestamp, source_system).
4. Prints per-source counts, class metrics, score/trust buckets, direction
   split, concentration re-checks, H-C1/H-C2/H-C3 verdicts, per-strategy
   top/bottom lists and a deflated-Sharpe (DSR) estimate.

Usage:  python3 trading_scan/crypto_scan.py
"""

from __future__ import annotations

import glob
import json
import math
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_class_scan as acs  # noqa: E402  (same directory, read-only reuse)

ROOT = os.path.dirname(HERE)

# Sources from the task scope. Missing paths are reported, never invented.
SOURCES: List[Tuple[str, str]] = [
    ("dashboard", "audit_dashboard/data/dashboard_data.json"),
    ("alpha_engine", "alpha_engine/data/closed_picks.json"),
    ("mercury2", "mercury2/data/closed_picks.json"),
    ("kimi", "KIMI_RISEOFTHECLAW/data/closed_picks.json"),
]
for _p in sorted(glob.glob(os.path.join(ROOT, "ml_battleground/*/data/closed_picks.json"))):
    SOURCES.append(("mlbg_" + os.path.basename(os.path.dirname(os.path.dirname(_p))), os.path.relpath(_p, ROOT)))
_p = os.path.join(ROOT, "ml_battleground/ensemble_data/closed_picks.json")
if os.path.exists(_p):
    SOURCES.append(("mlbg_ensemble", os.path.relpath(_p, ROOT)))

SUFFIX_TOKENS = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD", "PERP")
BARE_MAJORS = {
    "BTC", "ETH", "SOL", "ADA", "DOT", "AVAX", "XRP", "LINK", "DOGE", "BNB",
    "MATIC", "LTC", "BCH", "ATOM", "NEAR", "APT", "ARB", "OP", "INJ", "TIA",
    "SUI", "SEI", "PEPE", "SHIB", "TRX", "UNI", "AAVE", "FIL", "ETC", "XLM",
}
NON_CRYPTO_SUFFIX = ("=X", "=F")


# --------------------------------------------------------------------------- #
# Classification and extraction
# --------------------------------------------------------------------------- #
def suffix_crypto(symbol: Any) -> bool:
    text = str(symbol or "").upper().strip()
    if not text or text.endswith(NON_CRYPTO_SUFFIX):
        return False
    if any(text.endswith(tok) for tok in SUFFIX_TOKENS):
        return True
    # base/quote crypto pair like ETHBTC
    return any(text.endswith(tok) and len(text) > len(tok) for tok in ("BTC", "ETH", "BNB"))


def is_crypto(row: Dict[str, Any]) -> bool:
    raw_class = row.get("asset_class")
    if raw_class is not None and str(raw_class).strip():
        return acs.normalise_class(raw_class) == "crypto"
    symbol = str(row.get("symbol") or "").upper()
    if suffix_crypto(symbol):
        return True
    if symbol in BARE_MAJORS and str(row.get("data_source") or "").lower() == "binance":
        return True
    return False


def first(row: Dict[str, Any], keys: Tuple[str, ...]) -> Any:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def direction_of(row: Dict[str, Any]) -> Optional[str]:
    raw = first(row, ("direction", "side", "signal_type", "action"))
    if raw is None:
        return None
    token = str(raw).strip().lower()
    if token in acs.LONG_TOKENS:
        return "long"
    if token in acs.SHORT_TOKENS:
        return "short"
    return None


def timestamp_of(row: Dict[str, Any]) -> str:
    raw = first(row, ("timestamp", "entry_time", "exit_time", "closed_at", "timestamp_est", "entry_date"))
    return str(raw or "")


def pnl_of(row: Dict[str, Any], source: str) -> Tuple[Optional[float], str]:
    """Return (pnl, kind) where kind is 'realized', 'unrealized' or 'none'."""
    realized = first(row, ("realized_pnl_pct", "profit_pct", "return_pct"))
    if realized is not None:
        return acs.as_float(realized), "realized"
    pnl = acs.as_float(first(row, ("pnl_pct", "pnl", "pnl_percent", "pct_change")))
    unreal = acs.as_float(first(row, ("unrealized_pnl_pct",)))
    if pnl is not None and unreal is not None and abs(pnl - unreal) < 1e-9:
        return pnl, "unrealized"  # a mark, not an outcome
    if pnl is not None:
        return pnl, "realized"
    return None, "none"


def status_of(row: Dict[str, Any]) -> str:
    return acs.classify_status(row)


def extract_rows(source: str, path: str) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Read one source and return normalised crypto rows plus counters."""
    counters = {"rows_read": 0, "crypto_rows": 0, "closed_with_pnl": 0,
                "excluded_open_or_mark": 0, "excluded_no_pnl": 0, "dupes_removed": 0}
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.exists(full):
        counters["missing"] = 1
        return [], counters
    with open(full, "r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if source == "dashboard":
        raw_rows = payload.get("picks", {}).get("recent_closed", [])
    elif isinstance(payload, list):
        raw_rows = payload
    elif isinstance(payload, dict):
        raw_rows = payload.get("picks") or payload.get("closed_picks") or []
        if isinstance(raw_rows, dict):
            raw_rows = raw_rows.get("recent_closed", [])
    else:
        raw_rows = []
    counters["rows_read"] = len(raw_rows)

    rows: List[Dict[str, Any]] = []
    for raw in raw_rows:
        if not isinstance(raw, dict) or not is_crypto(raw):
            continue
        counters["crypto_rows"] += 1
        status = status_of(raw)
        pnl, kind = pnl_of(raw, source)
        if status == "open" or kind in ("unrealized", "none") or pnl is None:
            if status == "open" or kind == "unrealized":
                counters["excluded_open_or_mark"] += 1
            else:
                counters["excluded_no_pnl"] += 1
            continue
        counters["closed_with_pnl"] += 1
        score = acs.as_float(first(raw, ("score", "score_final")))
        if score is None:
            conf = acs.as_float(first(raw, ("confidence", "conviction")))
            score = conf  # raw scale kept; buckets only use 0-100 scores
        strategy = first(raw, ("strategy", "algorithm", "strategy_name")) or source
        system = first(raw, ("source_system", "system")) or source
        rows.append({
            "source": source,
            "symbol": str(raw.get("symbol") or "UNKNOWN").upper(),
            "direction": direction_of(raw),
            "timestamp": timestamp_of(raw),
            "source_system": str(system),
            "strategy": str(strategy),
            "pnl": pnl,
            "score": score,
            "trust": acs.as_float(raw.get("trust_score")),
            "pnl_kind": kind,
        })

    seen = set()
    deduped = []
    for row in rows:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        if key in seen:
            counters["dupes_removed"] += 1
            continue
        seen.add(key)
        deduped.append(row)
    counters["final"] = len(deduped)
    return deduped, counters


# --------------------------------------------------------------------------- #
# Metrics helpers
# --------------------------------------------------------------------------- #
def metrics_block(pnls: List[float]) -> Dict[str, Any]:
    m = acs.compute_metrics(pnls)
    m["gate_class"] = acs.gate_status(m, "class")
    m["gate_subpop"] = acs.gate_status(m, "subpop")
    return m


def fmt(v: Any, digits: int = 3) -> str:
    if v is None:
        return "UNMEASURED"
    if isinstance(v, float):
        if math.isinf(v):
            return "INF"
        return f"{v:.{digits}f}"
    return str(v)


def boot(values: List[float], seed: int) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(values, resamples=2000, seed=seed)


def hypothesis(name: str, hi: List[float], lo: List[float], label: str) -> Dict[str, Any]:
    mh, ml = metrics_block(hi), metrics_block(lo)
    verdict = "INSUFFICIENT_N"
    if mh["n"] >= acs.GATE_SUBPOP_N and ml["n"] >= acs.GATE_SUBPOP_N:
        beats_wr = mh["wr"] > ml["wr"]
        beats_pnl = mh["avg"] > ml["avg"]
        verdict = "PASS" if (beats_wr and beats_pnl) else "FAIL"
    return {"hypothesis": name, "cohort": label, "high": mh, "low": ml, "verdict": verdict}


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> int:
    per_source: Dict[str, Dict[str, int]] = {}
    rows: List[Dict[str, Any]] = []
    for source, path in SOURCES:
        got, counters = extract_rows(source, path)
        per_source[source] = counters
        rows.extend(got)

    out: Dict[str, Any] = {"per_source": per_source, "total_rows": len(rows)}
    if not rows:
        print(json.dumps(out, indent=1))
        return 0

    all_pnls = [r["pnl"] for r in rows]
    out["pooled"] = metrics_block(all_pnls)
    dash = [r for r in rows if r["source"] == "dashboard"]
    dash_pnls = [r["pnl"] for r in dash]
    out["dashboard_only"] = metrics_block(dash_pnls)
    out["bootstrap"] = {
        "seed_protocol_20261203": boot(all_pnls, acs.BOOTSTRAP_SEED),
        "seed_task_42": boot(all_pnls, 42),
    }

    out["per_source_metrics"] = {}
    by_source: Dict[str, List[float]] = defaultdict(list)
    for row in rows:
        by_source[row["source"]].append(row["pnl"])
    for source, pnls in by_source.items():
        m = acs.compute_metrics(pnls)
        out["per_source_metrics"][source] = {
            "n": m["n"], "wr": m["wr"], "pf": m["pf"], "avg": m["avg"],
            "wilson_lo": m["wilson_lo"], "gate_subpop": acs.gate_status(m, "subpop"),
        }

    longs = [r["pnl"] for r in rows if r["direction"] == "long"]
    shorts = [r["pnl"] for r in rows if r["direction"] == "short"]
    out["direction"] = {"n_long": len(longs), "n_short": len(shorts),
                        "long": metrics_block(longs), "short": metrics_block(shorts)}
    out["H-C3"] = hypothesis("H-C3 SHORT beats LONG", shorts, longs, "short vs long")

    # Score buckets (only rows whose score is clearly on a 0-100 scale)
    scored = [r for r in rows if r["score"] is not None and r["score"] > 1.0]
    out["score_scale_note"] = f"score buckets use {len(scored)} rows with score>1 (0-100 scale)"
    buckets = {"<50": [], "50-59": [], "60-69": [], "70+": []}
    for row in scored:
        s = row["score"]
        key = "<50" if s < 50 else "50-59" if s < 60 else "60-69" if s < 70 else "70+"
        buckets[key].append(row["pnl"])
    out["score_buckets"] = {k: metrics_block(v) for k, v in buckets.items()}
    out["H-C1"] = hypothesis("H-C1 score>=50 beats score<50",
                             buckets["50-59"] + buckets["60-69"] + buckets["70+"],
                             buckets["<50"], "score>=50 vs score<50")

    # Trust buckets (dashboard rows carry trust_score)
    trusted = [r for r in rows if r["trust"] is not None]
    t_ge5 = [r["pnl"] for r in trusted if r["trust"] >= 5]
    t_ge3 = [r["pnl"] for r in trusted if r["trust"] >= 3]
    t_lt3 = [r["pnl"] for r in trusted if r["trust"] < 3]
    out["trust"] = {"n_scored": len(trusted), "ge5": metrics_block(t_ge5),
                    "ge3": metrics_block(t_ge3), "lt3": metrics_block(t_lt3)}
    out["H-C2"] = hypothesis("H-C2 trust>=5 beats trust<3", t_ge5, t_lt3, "trust>=5 vs trust<3")

    # Concentration
    totals: Dict[str, float] = defaultdict(float)
    for row in rows:
        totals[row["symbol"]] += abs(row["pnl"])
    grand = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    top_symbol = ranked[0][0] if ranked else None
    out["concentration"] = {
        "top_symbol": top_symbol,
        "top_share": (ranked[0][1] / grand) if grand else None,
        "top5_share": sum(v for _, v in ranked[:5]) / grand if grand else None,
        "top5": [s for s, _ in ranked[:5]],
        "without_top": metrics_block([r["pnl"] for r in rows if r["symbol"] != top_symbol]),
        "without_top5": metrics_block([r["pnl"] for r in rows if r["symbol"] not in {s for s, _ in ranked[:5]}]),
    }
    trx = [r["pnl"] for r in rows if "TRX" in r["symbol"]]
    out["concentration"]["trx"] = metrics_block(trx) if trx else None

    # Per-strategy top/bottom 10 by n >= 30
    by_strategy: Dict[str, List[float]] = defaultdict(list)
    for row in rows:
        by_strategy[row["strategy"]].append(row["pnl"])
    strat_rows = []
    for name, pnls in by_strategy.items():
        if len(pnls) < acs.GATE_SUBPOP_N:
            continue
        m = acs.compute_metrics(pnls)
        strat_rows.append({"strategy": name, "n": m["n"], "wr": m["wr"], "pf": m["pf"],
                           "avg": m["avg"], "wilson_lo": m["wilson_lo"],
                           "gate": acs.gate_status(m, "subpop")})
    strat_rows.sort(key=lambda r: (-(r["avg"] if r["avg"] is not None else -1e9)))
    out["strategies_n30"] = len(strat_rows)
    out["strategy_top10"] = strat_rows[:10]
    out["strategy_bottom10"] = strat_rows[-10:]

    # Deflated Sharpe estimate (Bailey & Lopez de Prado via alpha_engine.deflated_sharpe)
    try:
        sys.path.insert(0, ROOT)
        from alpha_engine.deflated_sharpe import (deflated_sharpe_ratio, returns_stats,
                                                 sharpe_variance)
        stats = returns_stats(all_pnls)
        sharpe = stats["mean"] / math.sqrt(stats["variance"]) if stats["variance"] > 0 else None
        n_trials = len(by_strategy)
        if sharpe is not None:
            var_sr = sharpe_variance(sharpe, len(all_pnls), stats["skewness"], stats["kurtosis"])
            dsr = deflated_sharpe_ratio(sharpe, var_sr, n_trials, len(all_pnls),
                                       stats["skewness"], stats["kurtosis"])
            out["dsr"] = {"sharpe_per_trade": sharpe, "sr_variance": var_sr,
                          "n_trials": n_trials, "dsr_probability": dsr,
                          "skew": stats["skewness"], "excess_kurtosis": stats["kurtosis"]}
        else:
            out["dsr"] = None
    except Exception as exc:  # noqa: BLE001 - reported, never hidden
        out["dsr"] = {"error": f"{type(exc).__name__}: {exc}"}

    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
