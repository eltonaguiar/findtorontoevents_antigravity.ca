#!/usr/bin/env python3
"""
forex_scan.py - FOREX deep-scan adapter for asset_class_scan.py (read-only).

Collects closed FOREX picks from the local ledgers, quarantines the known ledger
defects flagged in EDGE_REVIEW_2026-11-19.md, deduplicates with the protocol key
(symbol, direction, timestamp, source_system), computes the protocol metrics via
asset_class_scan.py and tests the pre-registered hypotheses H-F1/H-F2/H-F3.

No scanner, trainer, bot, server or order is ever run. Nothing is written.

Usage
-----
    python3 trading_scan/forex_scan.py            # full report to stdout
    python3 trading_scan/forex_scan.py --json     # machine-readable summary
"""

from __future__ import annotations

import collections
import json
import math
import os
import re
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import asset_class_scan as acs  # noqa: E402  (same directory, imported as a module)

G10 = r"(EUR|GBP|USD|JPY|AUD|NZD|CAD|CHF)"
PAIR_RE = re.compile(G10 + G10)

# Quarantine thresholds (documented in the report).
MAX_ABS_PNL_PCT = 30.0   # a forex pick beyond +-30% is a unit/price-feed error
PRICE_RATIO_LO = 0.5     # exit/entry outside [0.5, 2.0] is a wrong-pair/decimal shift
PRICE_RATIO_HI = 2.0
NOISE_BAND = 0.10        # H-F1: |pnl| < 0.10% is a "1bp" noise win
BOOT_SEED_SUBTASK = 42


def canon(symbol: Any) -> Optional[str]:
    """Canonical six-letter G10 pair (EURUSD, CADJPY, ...) or None."""
    text = str(symbol or "").upper().replace("=X", "")
    text = re.sub(r"[/\-_.]", "", text).strip()
    match = PAIR_RE.fullmatch(text)
    return match.group(0) if match else None


def walk(node: Any, out: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Collect pick-like dicts (same shape rule as asset_class_scan)."""
    if isinstance(node, list):
        for item in node:
            walk(item, out)
    elif isinstance(node, dict):
        if any(k in node for k in ("symbol", "ticker", "pair", "asset", "instrument")):
            out.append(node)
        else:
            for value in node.values():
                walk(value, out)
    return out


def load_source(path: str) -> List[Dict[str, Any]]:
    with open(os.path.join(REPO_ROOT, path), "r", encoding="utf-8") as handle:
        return walk(json.load(handle), [])


# --------------------------------------------------------------------------- #
# Normalisation: one row -> the fields the scan needs
# --------------------------------------------------------------------------- #
def numeric(record: Dict[str, Any], keys: Iterable[str]) -> Optional[float]:
    for key in keys:
        value = acs.as_float(record.get(key))
        if value is not None:
            return value
    return None


def timestamp_of(record: Dict[str, Any]) -> str:
    for key in ("timestamp", "entry_time", "entry_date", "closed_at", "exit_time"):
        value = record.get(key)
        if value:
            return str(value)
    return ""


def is_closed(record: Dict[str, Any]) -> bool:
    status = str(record.get("status") or record.get("outcome") or "").strip().lower()
    return status in {"closed", "won", "win", "lost", "loss", "flat", "expired"} or (
        not status and numeric(record, acs.PNL_KEYS) is not None
    )


# pnl_pct is stored as a FRACTION in these sources (verified against entry/exit
# prices: institutional realized_pnl_pct 1.1177 == pnl_pct 0.011177 * 100).
FRACTION_SOURCES = {"multi_asset", "institutional"}


def normalise(record: Dict[str, Any], source: str, origin: str) -> Optional[Dict[str, Any]]:
    symbol = canon(record.get("symbol"))
    if symbol is None or not is_closed(record):
        return None
    pnl = numeric(record, ("pnl_pct", "realized_pnl_pct", "pnl", "profit_pct", "return_pct"))
    if pnl is None:
        return None
    if origin in FRACTION_SOURCES:
        pnl *= 100.0  # normalise every source to percent before pooling
    direction = str(record.get("direction") or record.get("signal_type") or "").strip().upper()
    if direction in {"BUY", "LONG"}:
        direction = "LONG"
    elif direction in {"SELL", "SHORT"}:
        direction = "SHORT"
    score = acs.as_float(record.get("score"))
    confidence = acs.as_float(record.get("confidence"))
    trust = acs.as_float(record.get("trust_score"))
    strategy = record.get("strategy") or record.get("algorithm") or "unknown"
    entry = acs.as_float(record.get("entry_price"))
    exit_price = acs.as_float(record.get("exit_price"))
    return {
        "symbol": symbol,
        "direction": direction,
        "timestamp": timestamp_of(record),
        "source_system": str(record.get("source_system") or origin),
        "source_file": source,
        "pnl": pnl,
        "status": str(record.get("status") or "").upper(),
        "strategy": str(strategy),
        "score": score,
        "confidence": confidence,
        "trust": trust,
        "entry": entry,
        "exit": exit_price,
        "id": str(record.get("id") or ""),
    }


# --------------------------------------------------------------------------- #
# Quarantine (the EDGE_REVIEW defects) and dedupe
# --------------------------------------------------------------------------- #
def quarantine(rows: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, List[Dict[str, Any]]]]:
    kept: List[Dict[str, Any]] = []
    rejected: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for row in rows:
        if abs(row["pnl"]) > MAX_ABS_PNL_PCT:
            rejected["abs_pnl_over_30pct"].append(row)
            continue
        if row["entry"] and row["exit"] and row["entry"] > 0:
            ratio = abs(row["exit"]) / abs(row["entry"])
            if not (PRICE_RATIO_LO < ratio < PRICE_RATIO_HI):
                rejected["price_ratio_insane"].append(row)
                continue
        kept.append(row)
    return kept, rejected


def dedupe(rows: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """Protocol key (symbol, direction, timestamp, source_system); first row wins."""
    seen = set()
    kept = []
    removed = 0
    for row in rows:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        kept.append(row)
    return kept, removed


def repeated_emissions(rows: Sequence[Dict[str, Any]]) -> List[Tuple[Any, int]]:
    """Same (symbol, entry, timestamp) emitted several times with different exits."""
    groups: Dict[Tuple[Any, Any, Any], List[Any]] = collections.defaultdict(list)
    for row in rows:
        groups[(row["symbol"], row["entry"], row["timestamp"])].append(row["exit"])
    out = []
    for key, exits in groups.items():
        if len(exits) > 1:
            distinct = {round(e, 8) for e in exits if e is not None}
            if len(distinct) > 1:
                out.append((key, len(exits)))
    return out


# --------------------------------------------------------------------------- #
# Extra statistics the protocol report needs
# --------------------------------------------------------------------------- #
def pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    n = len(xs)
    if n < 3:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / math.sqrt(sxx * syy)


def bootstrap_seed(values: Sequence[float], seed: int) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), seed=seed)


def deflated_sharpe(values: Sequence[float], trials: int) -> Dict[str, Any]:
    """DSR over the pooled per-trade series using alpha_engine/deflated_sharpe.py."""
    try:
        from alpha_engine.deflated_sharpe import (
            deflated_sharpe_ratio,
            returns_stats,
            sharpe_variance,
        )
    except Exception as exc:  # numpy/scipy missing or module moved
        return {"error": f"{type(exc).__name__}: {exc}"}
    if len(values) < 4:
        return {"error": "n<4"}
    stats = returns_stats(list(values))
    mean = stats["mean"]
    std = math.sqrt(stats["variance"]) if stats["variance"] > 0 else 0.0
    sharpe = mean / std if std > 0 else 0.0
    sr_var = sharpe_variance(sharpe, len(values), stats["skewness"], stats["kurtosis"])
    dsr = deflated_sharpe_ratio(sharpe, sr_var, trials, len(values), stats["skewness"], stats["kurtosis"])
    return {
        "sharpe": sharpe,
        "sr_variance": sr_var,
        "skew": stats["skewness"],
        "kurtosis": stats["kurtosis"],
        "n": len(values),
        "trials": trials,
        "dsr": dsr,
    }


def summary(rows: Sequence[Dict[str, Any]], level: str = "subpop") -> Dict[str, Any]:
    pnls = [r["pnl"] for r in rows]
    metrics = acs.compute_metrics(pnls)
    metrics["gate"] = acs.gate_status(metrics, level)
    metrics["top_symbol_share"] = acs.top_symbol_share(rows)
    longs = sum(1 for r in rows if r["direction"] == "LONG")
    shorts = sum(1 for r in rows if r["direction"] == "SHORT")
    metrics["long"], metrics["short"] = (longs, shorts) if longs + shorts else (None, None)
    metrics["distinct_strategies"] = len({r["strategy"] for r in rows})
    metrics["distinct_symbols"] = len({r["symbol"] for r in rows})
    return metrics


def compare(hi: Sequence[Dict[str, Any]], lo: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    a, b = summary(hi), summary(lo)
    return {
        "hi": {k: a.get(k) for k in ("n", "wr", "pf", "avg", "wilson_lo", "boot_lo", "boot_hi", "gate")},
        "lo": {k: b.get(k) for k in ("n", "wr", "pf", "avg", "wilson_lo", "boot_lo", "boot_hi", "gate")},
    }


def fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "UNMEASURED"
    if isinstance(value, float):
        if math.isinf(value):
            return "INF"
        return f"{value:.{digits}f}"
    return str(value)


# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #
SOURCES: Sequence[Tuple[str, str, str]] = (
    ("dashboard", "audit_dashboard/data/dashboard_data.json", "picks.recent_closed"),
    ("alpha_engine", "alpha_engine/data/closed_picks.json", "all"),
    ("kimi", "KIMI_RISEOFTHECLAW/data/closed_picks.json", "all"),
    ("multi_asset", "multi_asset/data/multi_asset_closed.json", "all"),
    ("institutional", "multi_asset/data/institutional_closed.json", "all"),
)


def collect() -> Dict[str, Any]:
    per_source: Dict[str, List[Dict[str, Any]]] = {}
    raw_counts: Dict[str, int] = {}
    for name, path, pointer in SOURCES:
        records = load_source(path)
        if pointer != "all":
            payload = json.load(open(os.path.join(REPO_ROOT, path), encoding="utf-8"))
            for part in pointer.split("."):
                payload = payload[part]
            records = walk(payload, [])
        fx = [r for r in records if canon(r.get("symbol"))]
        raw_counts[name] = len(fx)
        rows = [n for n in (normalise(r, path, name) for r in fx) if n]
        per_source[name] = rows

    pooled_raw = [row for rows in per_source.values() for row in rows]
    repeated = repeated_emissions(per_source["kimi"])
    kept, rejected = quarantine(pooled_raw)
    deduped, dup_removed = dedupe(kept)
    return {
        "per_source": per_source,
        "raw_counts": raw_counts,
        "rejected": rejected,
        "dup_removed": dup_removed,
        "repeated_kimi": repeated,
        "pooled": deduped,
    }


def report(data: Dict[str, Any]) -> Dict[str, Any]:
    pooled = data["pooled"]
    out: Dict[str, Any] = {}
    out["sources"] = {k: {"raw_forex": data["raw_counts"][k], "normalised_closed": len(v)}
                      for k, v in data["per_source"].items()}
    out["quarantine"] = {k: [{"id": r["id"], "symbol": r["symbol"], "pnl": r["pnl"],
                              "entry": r["entry"], "exit": r["exit"], "source": r["source_system"]}
                             for r in v] for k, v in data["rejected"].items()}
    repeated = data["repeated_kimi"]
    out["repeated_emissions"] = {
        "groups": len(repeated),
        "extra_rows": sum(count - 1 for _, count in repeated),
        "dedupe_removed_total": data["dup_removed"],
    }
    out["pooled"] = summary(pooled, "class")
    out["per_source"] = {k: summary(v) for k, v in data["per_source"].items()
                         if v}
    out["bootstrap_seed_42"] = bootstrap_seed([r["pnl"] for r in pooled], BOOT_SEED_SUBTASK)

    # direction, score, trust
    longs = [r for r in pooled if r["direction"] == "LONG"]
    shorts = [r for r in pooled if r["direction"] == "SHORT"]
    out["long"] = summary(longs)
    out["short"] = summary(shorts)
    out["score_buckets"] = [
        {"bucket": label, "n": count, "wr": wr}
        for label, count, wr in acs.score_buckets([{"score": r["score"], "pnl": r["pnl"]} for r in pooled])
    ]
    for cutoff in (5, 3):
        hi = [r for r in pooled if (r["trust"] or 0) >= cutoff]
        lo = [r for r in pooled if (r["trust"] or 0) < cutoff]
        out[f"trust_ge_{cutoff}"] = summary(hi)
        out[f"trust_lt_{cutoff}"] = summary(lo)

    # per-symbol / per-strategy
    by_symbol: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    by_strategy: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for row in pooled:
        by_symbol[row["symbol"]].append(row)
        by_strategy[row["strategy"]].append(row)
    out["per_symbol"] = {k: summary(v) for k, v in sorted(by_symbol.items(), key=lambda kv: -len(kv[1])) if len(v) >= acs.GATE_SUBPOP_N}
    strat = [(k, summary(v)) for k, v in by_strategy.items() if len(v) >= acs.GATE_SUBPOP_N]
    strat.sort(key=lambda kv: -(kv[1]["avg"] or 0))
    out["per_strategy_n30"] = {"count": len(strat), "top": strat[:10], "bottom": strat[-10:]}

    # H-F1: 1bp win threshold and noise filter
    near_zero_wins = [r for r in pooled if r["pnl"] > 0 and r["pnl"] < NOISE_BAND]
    filtered = [r for r in pooled if abs(r["pnl"]) >= NOISE_BAND]
    sweep = []
    for cut in (0.01, 0.05, NOISE_BAND, 0.25, 0.50):
        wins = [r for r in pooled if r["pnl"] > 0 and r["pnl"] < cut]
        kept = [r for r in pooled if abs(r["pnl"]) >= cut]
        m = acs.compute_metrics([r["pnl"] for r in kept])
        sweep.append({"cut_pct": cut, "wins_below": len(wins), "n": m["n"], "wr": m.get("wr"),
                      "pf": m.get("pf"), "avg": m.get("avg")})
    out["H_F1"] = {
        "wins_below_0p10pct": len(near_zero_wins),
        "wins_below_0p10pct_pnl_sum": sum(r["pnl"] for r in near_zero_wins),
        "wins_below_0p10pct_share_of_wins": (len(near_zero_wins) / out["pooled"]["wins"]
                                             if out["pooled"].get("wins") else None),
        "pooled_wr": out["pooled"]["wr"],
        "filtered": summary(filtered, "class"),
        "sweep": sweep,
    }

    # H-F2: confidence vs pnl
    conf_rows = [r for r in pooled if r["confidence"] is not None]
    out["H_F2"] = {
        "n_confidence": len(conf_rows),
        "pearson": pearson([r["confidence"] for r in conf_rows], [r["pnl"] for r in conf_rows]),
    }
    for cutoff in (0.75, 0.8):
        hi = [r for r in conf_rows if r["confidence"] >= cutoff]
        lo = [r for r in conf_rows if r["confidence"] < cutoff]
        out["H_F2"][f"conf_ge_{cutoff}_vs_lt"] = compare(hi, lo)

    # H-F3: trust-only gating vs score/confidence
    scored = [r for r in pooled if r["score"] is not None]
    out["H_F3"] = {
        "trust_ge_5_vs_lt_5": compare([r for r in pooled if (r["trust"] or 0) >= 5],
                                     [r for r in pooled if (r["trust"] or 0) < 5]),
        "high_score": compare([r for r in scored if r["score"] >= 50], [r for r in scored if r["score"] < 50]),
        "high_conf": compare([r for r in conf_rows if r["confidence"] >= 0.75],
                             [r for r in conf_rows if r["confidence"] < 0.75]),
    }

    # DSR
    strategies = sorted({r["strategy"] for r in pooled})
    out["DSR"] = deflated_sharpe([r["pnl"] for r in pooled], len(strategies))

    # concentration
    totals: Dict[str, float] = collections.defaultdict(float)
    for row in pooled:
        totals[row["symbol"]] += abs(row["pnl"])
    grand = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    out["concentration"] = {
        "top_symbol": ranked[0] if ranked else None,
        "top5": [(k, round(v / grand, 4)) for k, v in ranked[:5]] if grand else [],
        "ex_top_symbol": summary([r for r in pooled if r["symbol"] != ranked[0][0]]) if ranked else None,
        "ex_top5": summary([r for r in pooled if r["symbol"] not in {k for k, _ in ranked[:5]}]) if ranked else None,
    }

    # robustness of the only gated cohort: trust>=5
    trust5 = [r for r in pooled if (r["trust"] or 0) >= 5]
    by_strat5: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for row in trust5:
        by_strat5[row["strategy"]].append(row)
    top_strat = max(by_strat5.items(), key=lambda kv: len(kv[1]))[0] if by_strat5 else None
    top_sym = _rank_symbols(trust5)[0] if trust5 else None
    out["trust5_robustness"] = {
        "n": len(trust5),
        "sources": dict(collections.Counter(r["source_system"] for r in trust5)),
        "strategies": {k: len(v) for k, v in sorted(by_strat5.items(), key=lambda kv: -len(kv[1]))},
        "ex_top_strategy": ({"strategy": top_strat,
                             "summary": summary([r for r in trust5 if r["strategy"] != top_strat])}
                            if top_strat else None),
        "ex_top_symbol": ({"symbol": top_sym,
                           "summary": summary([r for r in trust5 if r["symbol"] != top_sym])}
                          if top_sym else None),
    }
    return out


def _rank_symbols(rows: Sequence[Dict[str, Any]]) -> List[str]:
    totals: Dict[str, float] = collections.defaultdict(float)
    for row in rows:
        totals[row["symbol"]] += abs(row["pnl"])
    return [k for k, _ in sorted(totals.items(), key=lambda kv: -kv[1])]


def render(result: Dict[str, Any]) -> str:
    lines = ["== FOREX extensive scan (trading_scan/forex_scan.py) ==", ""]
    lines.append("sources (raw forex rows -> normalised closed with pnl):")
    for name, info in result["sources"].items():
        lines.append(f"  {name:<14} {info['raw_forex']:>5} -> {info['normalised_closed']:>5}")
    lines.append("")
    lines.append("quarantine:")
    for reason, rows in result["quarantine"].items():
        lines.append(f"  {reason}: {len(rows)}")
        for row in rows[:5]:
            lines.append(f"    {row}")
    rep = result["repeated_emissions"]
    lines.append(f"repeated emissions: kimi groups={rep['groups']} extra rows={rep['extra_rows']} "
                 f"dedupe removed total={rep['dedupe_removed_total']}")
    lines.append("")
    pooled = result["pooled"]
    lines.append(f"pooled: n={pooled['n']} WR={fmt(pooled['wr'])} PF={fmt(pooled['pf'])} "
                 f"avg={fmt(pooled['avg'])} median={fmt(pooled['median'])} payoff={fmt(pooled['payoff'])} "
                 f"wilson_lo={fmt(pooled['wilson_lo'])} boot_lo={fmt(pooled['boot_lo'])} "
                 f"boot_hi={fmt(pooled['boot_hi'])} gate={pooled['gate']}")
    lines.append(f"bootstrap seed 42: {result['bootstrap_seed_42']}")
    lines.append(f"top_symbol_pnl_share={fmt(pooled['top_symbol_share'])} "
                 f"long={pooled['long'] if pooled['long'] is not None else 'UNMEASURED'} "
                 f"short={pooled['short'] if pooled['short'] is not None else 'UNMEASURED'} "
                 f"strategies={pooled['distinct_strategies']} symbols={pooled['distinct_symbols']}")
    lines.append("")
    for name, m in result["per_source"].items():
        lines.append(f"  {name:<14} n={m['n']:<5} WR={fmt(m['wr'])} PF={fmt(m['pf'])} avg={fmt(m['avg'])} "
                     f"wilson_lo={fmt(m['wilson_lo'])} gate={m['gate']}")
    lines.append("")
    lines.append("score buckets:")
    for bucket in result["score_buckets"]:
        lines.append(f"  {bucket['bucket']:>6} n={bucket['n']:<5} WR={fmt(bucket['wr'])}")
    lines.append("")
    h1 = result["H_F1"]
    lines.append(f"H-F1: wins<0.10% = {h1['wins_below_0p10pct']} (sum {fmt(h1['wins_below_0p10pct_pnl_sum'])}, "
                 f"share of wins={fmt(h1['wins_below_0p10pct_share_of_wins'])}), "
                 f"pooled WR={fmt(h1['pooled_wr'])} -> filtered n={h1['filtered']['n']} "
                 f"WR={fmt(h1['filtered']['wr'])} PF={fmt(h1['filtered']['pf'])} "
                 f"avg={fmt(h1['filtered']['avg'])} gate={h1['filtered']['gate']}")
    for row in h1["sweep"]:
        lines.append(f"  cut |pnl|>={row['cut_pct']:<5} wins below={row['wins_below']:<4} n={row['n']:<4} "
                     f"WR={fmt(row['wr'])} PF={fmt(row['pf'])} avg={fmt(row['avg'])}")
    h2 = result["H_F2"]
    lines.append(f"H-F2: n={h2['n_confidence']} pearson(confidence,pnl)={fmt(h2['pearson'])}")
    for key in ("conf_ge_0.75_vs_lt", "conf_ge_0.8_vs_lt"):
        if key in h2:
            cmp = h2[key]
            lines.append(f"  {key}: hi n={cmp['hi']['n']} WR={fmt(cmp['hi']['wr'])} avg={fmt(cmp['hi']['avg'])} | "
                         f"lo n={cmp['lo']['n']} WR={fmt(cmp['lo']['wr'])} avg={fmt(cmp['lo']['avg'])}")
    h3 = result["H_F3"]
    for key, cmp in h3.items():
        lines.append(f"H-F3 {key}: hi n={cmp['hi']['n']} WR={fmt(cmp['hi']['wr'])} avg={fmt(cmp['hi']['avg'])} "
                     f"wilson={fmt(cmp['hi']['wilson_lo'])} gate={cmp['hi']['gate']} | "
                     f"lo n={cmp['lo']['n']} WR={fmt(cmp['lo']['wr'])} avg={fmt(cmp['lo']['avg'])}")
    dsr = result["DSR"]
    lines.append("")
    lines.append(f"DSR: {dsr}")
    conc = result["concentration"]
    lines.append(f"concentration: top={conc['top_symbol']} top5={conc['top5']}")
    lines.append(f"  ex top symbol: n={conc['ex_top_symbol']['n']} WR={fmt(conc['ex_top_symbol']['wr'])} "
                 f"avg={fmt(conc['ex_top_symbol']['avg'])} gate={conc['ex_top_symbol']['gate']}")
    lines.append(f"  ex top5:        n={conc['ex_top5']['n']} WR={fmt(conc['ex_top5']['wr'])} "
                 f"avg={fmt(conc['ex_top5']['avg'])} gate={conc['ex_top5']['gate']}")
    rob = result["trust5_robustness"]
    lines.append(f"trust>=5 robustness: n={rob['n']} sources={rob['sources']}")
    lines.append(f"  strategies={rob['strategies']}")
    if rob["ex_top_strategy"]:
        m = rob["ex_top_strategy"]["summary"]
        lines.append(f"  ex {rob['ex_top_strategy']['strategy']}: n={m['n']} WR={fmt(m['wr'])} avg={fmt(m['avg'])} "
                     f"wilson={fmt(m['wilson_lo'])} gate={m['gate']}")
    if rob["ex_top_symbol"]:
        m = rob["ex_top_symbol"]["summary"]
        lines.append(f"  ex {rob['ex_top_symbol']['symbol']}: n={m['n']} WR={fmt(m['wr'])} avg={fmt(m['avg'])} "
                     f"wilson={fmt(m['wilson_lo'])} gate={m['gate']}")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    data = collect()
    result = report(data)
    if "--json" in argv:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
