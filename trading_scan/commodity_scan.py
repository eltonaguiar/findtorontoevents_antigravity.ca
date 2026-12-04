#!/usr/bin/env python3
"""
commodity_scan.py - COMMODITY deep-scan adapter for asset_class_scan.py (read-only).

Collects closed COMMODITY picks from the local ledgers, reclassifies FUTURES
contracts that are physically commodities (GC=F gold, SI=F silver, CL=F crude,
HG=F copper, NG=F natgas, ZW=F wheat, ZC=F corn, KC=F coffee - the list in the
task scope) into COMMODITY, normalises every source to percent PnL, dedupes with
the protocol key (symbol, direction, timestamp, source_system), computes the
protocol metrics via asset_class_scan.py and tests H-M1/H-M2/H-M3.

No scanner, trainer, bot, server or order is ever run. Nothing is written.

Usage
-----
    python3 trading_scan/commodity_scan.py            # full report to stdout
    python3 trading_scan/commodity_scan.py --json     # machine-readable summary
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
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import asset_class_scan as acs  # noqa: E402  (same directory, imported as a module)

# The task-scope commodity contract list (== futures symbols to reclassify).
COMMODITY_FUTURES = ("GC=F", "SI=F", "CL=F", "HG=F", "NG=F", "ZW=F", "ZC=F", "KC=F")
# Commodity-ish contracts seen in the ledgers beyond the task list - disclosed.
EXTRA_COMMODITY_FUTURES = (
    "PL=F", "PA=F", "HE=F", "LE=F", "ZS=F", "ZL=F", "ZM=F", "KE=F", "SB=F",
    "CC=F", "CT=F", "OJ=F", "HO=F", "RB=F", "GF=F", "LH=F", "BZ=F",
)
# Equity-index / rate futures that are NOT commodities (kept out of COMMODITY).
NON_COMMODITY_FUTURES = ("ES=F", "NQ=F", "YM=F", "RTY=F", "ZN=F", "ZB=F", "ZF=F",
                         "ZT=F", "6E=F", "6J=F", "DX=F")

MAX_ABS_PNL_PCT = 100.0   # beyond +-100% is a unit/price-feed error, quarantine
PRICE_RATIO_LO = 0.5      # exit/entry outside [0.5, 2.0] is a wrong-decimal shift
PRICE_RATIO_HI = 2.0
BOOT_SEED_SUBTASK = 42

SOURCE_PATHS = (
    ("dashboard", "audit_dashboard/data/dashboard_data.json"),
    ("alpha_engine", "alpha_engine/data/closed_picks.json"),
    ("kimi", "KIMI_RISEOFTHECLAW/data/closed_picks.json"),
    ("multi_asset", "multi_asset/data/multi_asset_closed.json"),
    ("institutional", "multi_asset/data/institutional_closed.json"),
)

CLOSED_STATUS = {"CLOSED", "WON", "LOST", "WIN", "LOSS", "RESOLVED", "EXPIRED",
                 "TP_HIT", "SL_HIT", "TAKE_PROFIT", "STOP_LOSS", "EXIT", "EXITED"}
OPEN_STATUS = {"OPEN", "ACTIVE", "PENDING", "LIVE", "NEW", "UNRESOLVED"}
LONG_DIRS = {"LONG", "BUY", "UP", "BULL", "BULLISH", "CALL"}
SHORT_DIRS = {"SHORT", "SELL", "DOWN", "BEAR", "BEARISH", "PUT"}


# --------------------------------------------------------------------------- #
# Loading / normalisation
# --------------------------------------------------------------------------- #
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
    full = os.path.join(REPO_ROOT, path)
    if not os.path.exists(full):
        return []
    with open(full, "r", encoding="utf-8") as handle:
        return walk(json.load(handle), [])


def canon_symbol(raw: Any) -> str:
    return str(raw or "").upper().strip().replace(" ", "")


def is_commodity_symbol(symbol: str) -> bool:
    return symbol in COMMODITY_FUTURES or symbol in EXTRA_COMMODITY_FUTURES


def declared_class(record: Dict[str, Any]) -> str:
    for key in acs.CLASS_KEYS:
        value = record.get(key)
        if value not in (None, ""):
            return str(value).upper().strip()
    return ""


def reclassify(record: Dict[str, Any]) -> Tuple[bool, str]:
    """(is_commodity, how) - 'COMMODITY', 'RECLASSIFIED_FUTURES' or 'EXCLUDED'."""
    symbol = canon_symbol(record.get("symbol") or record.get("ticker"))
    cls = declared_class(record)
    if "COMMODIT" in cls or cls == "COMMODITY":
        return True, "COMMODITY"
    if symbol in NON_COMMODITY_FUTURES:
        return False, "EXCLUDED"
    if is_commodity_symbol(symbol):
        # declared FUTURES (or unknown class) on a physical-commodity contract
        return True, "RECLASSIFIED_FUTURES"
    return False, "EXCLUDED"


def status_of(record: Dict[str, Any]) -> str:
    raw = str(record.get("status") or record.get("state") or record.get("outcome") or "").upper()
    if raw in CLOSED_STATUS:
        return "closed"
    if raw in OPEN_STATUS:
        return "open"
    if record.get("closed_at") or record.get("resolved_at"):
        return "closed"
    return "unknown"


def direction_of(record: Dict[str, Any]) -> Optional[str]:
    raw = str(record.get("direction") or record.get("side") or record.get("signal") or "").upper()
    if raw in LONG_DIRS:
        return "long"
    if raw in SHORT_DIRS:
        return "short"
    return None


def numeric(record: Dict[str, Any], keys: Iterable[str]) -> Optional[float]:
    for key in keys:
        value = acs.as_float(record.get(key))
        if value is not None:
            return value
    return None


def recomputed_pct(record: Dict[str, Any]) -> Optional[float]:
    """Direction-aware (exit-entry)/entry*100 - used only as a unit check.

    Falls back to current_price as a mark when exit_price is absent; the value is
    only ever used to decide percent-vs-fraction, never as the pick's PnL.
    """
    try:
        entry = float(record.get("entry_price"))
    except (TypeError, ValueError):
        return None
    exit_ = acs.as_float(record.get("exit_price"))
    if exit_ is None:
        exit_ = acs.as_float(record.get("current_price"))
    if entry == 0 or exit_ is None:
        return None
    raw = (exit_ - entry) / entry * 100.0
    if direction_of(record) == "short":
        raw = -raw
    return raw


def to_percent(record: Dict[str, Any], raw_pnl: float) -> Tuple[float, str]:
    """Divide by 100 when the stored value is clearly a fraction.

    A source row is a FRACTION when the direction-aware (exit-entry)/entry
    recompute is ~100x the stored value (verified per row, not assumed per
    file: alpha_engine mixes both units in one file). When no price recompute
    is available, a sibling field stored in percent (realized_pnl_pct) is used
    as the unit witness.
    """
    if raw_pnl != 0:
        recomputed = recomputed_pct(record)
        if recomputed is not None and abs(recomputed) > 1e-9:
            if abs(raw_pnl / recomputed - 0.01) < 0.005:
                return raw_pnl * 100.0, "fraction->percent"
        sister = acs.as_float(record.get("realized_pnl_pct"))
        if sister is not None and abs(sister) > 1e-12:
            if abs(raw_pnl / sister - 0.01) < 0.005:
                return raw_pnl * 100.0, "fraction->percent(realized)"
    return raw_pnl, "as-is"


def timestamp_of(record: Dict[str, Any]) -> str:
    for key in ("timestamp", "entry_time", "entry_date", "closed_at"):
        value = record.get(key)
        if value:
            return str(value)[:19]
    return "NO_TS"


def score_of(record: Dict[str, Any]) -> Optional[float]:
    return numeric(record, ("score", "confidence", "conviction", "score_final"))


def trust_of(record: Dict[str, Any]) -> Optional[float]:
    return numeric(record, ("trust_score",))


def strategy_of(record: Dict[str, Any]) -> str:
    raw = record.get("strategy") or record.get("strategy_name") or record.get("source_strategy_type")
    return str(raw).strip() if raw else "unknown"


def normalise(source: str, record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ok, how = reclassify(record)
    if not ok:
        return None
    status = status_of(record)
    raw_pnl = numeric(record, acs.PNL_KEYS)
    pnl = None
    unit = "UNMEASURED"
    if raw_pnl is not None:
        pnl, unit = to_percent(record, raw_pnl)
    return {
        "source": source,
        "source_system": str(record.get("source_system") or source),
        "symbol": canon_symbol(record.get("symbol") or record.get("ticker")),
        "reclass": how,
        "status": status,
        "pnl": pnl,
        "unit": unit,
        "strategy": strategy_of(record),
        "direction": direction_of(record),
        "timestamp": timestamp_of(record),
        "score": score_of(record),
        "trust": trust_of(record),
        "entry": acs.as_float(record.get("entry_price")),
        "exit": acs.as_float(record.get("exit_price")),
        "recomputed": recomputed_pct(record),
    }


# --------------------------------------------------------------------------- #
# Collection, quarantine, dedupe
# --------------------------------------------------------------------------- #
def collect() -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    audit: Dict[str, Any] = {"per_source": {}, "reclassified": collections.Counter(),
                            "quarantined": [], "units": collections.Counter()}
    for source, path in SOURCE_PATHS:
        raw = load_source(path)
        kept = []
        for record in raw:
            row = normalise(source, record)
            if row is None:
                continue
            kept.append(row)
            if row["reclass"] == "RECLASSIFIED_FUTURES":
                audit["reclassified"][(source, row["symbol"])] += 1
            if row["pnl"] is not None:
                audit["units"][(source, row["unit"])] += 1
        closed = [r for r in kept if r["status"] == "closed" and r["pnl"] is not None]
        open_n = sum(1 for r in kept if r["status"] == "open")
        audit["per_source"][source] = {
            "path": path, "rows_found": len(raw), "commodity_rows": len(kept),
            "closed_with_pnl": len(closed), "open": open_n,
            "unknown": len(kept) - len(closed) - open_n,
        }
        rows.extend(closed)

    # Quarantine: price-feed / unit errors (documented, never silently dropped).
    clean = []
    for row in rows:
        bad = None
        if abs(row["pnl"]) > MAX_ABS_PNL_PCT:
            bad = f"|pnl| {row['pnl']:.1f}% > {MAX_ABS_PNL_PCT}%"
        elif row["entry"] and row["exit"]:
            ratio = row["exit"] / row["entry"]
            if not (PRICE_RATIO_LO <= ratio <= PRICE_RATIO_HI):
                bad = f"exit/entry {ratio:.3f} outside [{PRICE_RATIO_LO}, {PRICE_RATIO_HI}]"
        elif row["unit"] == "as-is" and row["pnl"] not in (0, None) and row["recomputed"] is None:
            # |pnl| <= 1 with no exit price: cannot tell percent from fraction.
            bad = "unit ambiguous: |pnl| <= 1, no exit price to verify percent vs fraction"
        if bad:
            audit["quarantined"].append({k: row[k] for k in ("source", "symbol", "strategy", "pnl")} | {"why": bad})
        else:
            clean.append(row)

    # Protocol dedupe key: (symbol, direction, timestamp, source_system). First wins.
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
    return deduped, audit


# --------------------------------------------------------------------------- #
# Metrics helpers
# --------------------------------------------------------------------------- #
def metrics_block(rows: Sequence[Dict[str, Any]], level: str = "subpop") -> Dict[str, Any]:
    pnls = [r["pnl"] for r in rows if r["pnl"] is not None]
    m = acs.compute_metrics(pnls)
    m["gate"] = acs.gate_status(m, level)
    m["top_symbol_share"] = acs.top_symbol_share([{"pnl": r["pnl"], "symbol": r["symbol"]} for r in rows])
    longs, shorts = acs.direction_split([{"direction": r["direction"]} for r in rows])
    m["long"], m["short"] = longs, shorts
    return m


def bootstrap_with_seed(values: Sequence[float], seed: int) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), resamples=acs.BOOTSTRAP_RESAMPLES, seed=seed)


def trust_buckets(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for label, pred in (
        (">=5", lambda t: t >= 5), ("3-4", lambda t: 3 <= t < 5),
        ("<3", lambda t: t < 3),
    ):
        subset = [r for r in rows if r["trust"] is not None and pred(r["trust"])]
        out.append({"bucket": label, **metrics_block(subset)})
    return out


def sharpe(returns: Sequence[float]) -> Optional[float]:
    if len(returns) < 2:
        return None
    mean = statistics.fmean(returns)
    sd = statistics.stdev(returns)
    return None if sd == 0 else mean / sd


def dsr_estimate(pnls: Sequence[float], trials: int) -> Dict[str, Any]:
    """DSR via alpha_engine/deflated_sharpe.py (read-only import)."""
    try:
        sys.path.insert(0, os.path.join(REPO_ROOT, "alpha_engine"))
        import deflated_sharpe as ds  # type: ignore
    except Exception as exc:  # pragma: no cover - dependency guard
        return {"error": f"deflated_sharpe unavailable: {exc}"}
    if len(pnls) < 4:
        return {"error": "need >=4 returns"}
    stats = ds.returns_stats(list(pnls))
    sr = sharpe(pnls)
    if sr is None:
        return {"error": "zero-variance returns"}
    var_sr = ds.sharpe_variance(sr, len(pnls), stats["skewness"], stats["kurtosis"])
    prob = ds.deflated_sharpe_ratio(sr, var_sr, trials, len(pnls), stats["skewness"], stats["kurtosis"])
    return {"sharpe": sr, "sr_variance": var_sr, "skew": stats["skewness"],
            "kurtosis": stats["kurtosis"], "n": len(pnls), "trials": trials, "dsr": prob}


# --------------------------------------------------------------------------- #
# Hypotheses
# --------------------------------------------------------------------------- #
def verdict(m: Dict[str, Any], n_min: int = 30) -> str:
    if (m.get("n") or 0) < n_min:
        return "INSUFFICIENT_N"
    wl, bl = m.get("wilson_lo"), m.get("boot_lo")
    if wl is not None and wl > 0.50 and bl is not None and bl > 0:
        return "PASS"
    return "FAIL"


def hypothesis_m1(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    cl = [r for r in rows if r["symbol"] == "CL=F"]
    m = metrics_block(cl)
    m["verdict"] = "INSUFFICIENT_N" if (m.get("n") or 0) < 30 else (
        "PASS" if (m.get("wilson_lo") or 0) > 0.50 else "FAIL")
    m["claim"] = "CL=F strongest liquid symbol (tournament 61.97% WR, PF 3.44, n=71)"
    by_symbol = collections.defaultdict(list)
    for r in rows:
        by_symbol[r["symbol"]].append(r)
    ranked = sorted(((s, metrics_block(v)) for s, v in by_symbol.items()),
                    key=lambda kv: -(kv[1].get("avg") or -1e9))
    m["is_top_symbol_by_avg"] = bool(ranked) and ranked[0][0] == "CL=F"
    m["top_symbol_by_avg"] = ranked[0][0] if ranked else None
    return m


def hypothesis_m2(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    by_strat = collections.Counter(r["strategy"] for r in rows)
    if not by_strat:
        return {"verdict": "INSUFFICIENT_N"}
    top, count = by_strat.most_common(1)[0]
    full = metrics_block(rows)
    rest_rows = [r for r in rows if r["strategy"] != top]
    rest = metrics_block(rest_rows)
    # dependency: does the class keep its positive mean without the top strategy?
    full_pos = (full.get("avg") or 0) > 0
    rest_pos = (rest.get("avg") or 0) > 0
    flips = full_pos and not rest_pos
    return {
        "top_strategy": top, "top_n": count, "share_of_n": count / len(rows),
        "full": full, "ex_top": rest,
        "verdict": "PASS" if (not flips and rest_pos and (rest.get("n") or 0) >= 30) else (
            "INSUFFICIENT_N" if (rest.get("n") or 0) < 30 else "FAIL"),
        "mean_flips_sign": flips,
    }


def hypothesis_m3(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    by_strat = collections.defaultdict(list)
    for r in rows:
        by_strat[r["strategy"]].append(r)
    qualifying = []
    for name, subset in by_strat.items():
        m = metrics_block(subset)
        if (m.get("n") or 0) >= 30:
            qualifying.append({"strategy": name, **m})
    positive = [q for q in qualifying if (q.get("avg") or 0) > 0]
    return {"n_qualifying": len(qualifying), "qualifying": sorted(qualifying, key=lambda q: -q["avg"]),
            "n_positive_expectancy": len(positive),
            "verdict": "PASS" if len(qualifying) >= 3 and len(positive) >= 2 else (
                "INSUFFICIENT_N" if len(qualifying) < 3 else "FAIL")}


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "UNMEASURED"
    if isinstance(value, float):
        if math.isinf(value):
            return "INF"
        return f"{value:+.{digits}f}" if value < 0 or value > 0 else f"{value:.{digits}f}"
    return str(value)


def row_md(label: str, m: Dict[str, Any]) -> str:
    boot = f"[{fmt(m.get('boot_lo'))}, {fmt(m.get('boot_hi'))}]"
    return (f"| {label} | {m.get('n', 0)} | {fmt(m.get('wr'))} | {fmt(m.get('pf'), 2)} | "
            f"{fmt(m.get('avg'))} | {fmt(m.get('median'))} | {fmt(m.get('payoff'), 2)} | "
            f"{fmt(m.get('wilson_lo'))} | {boot} | {m.get('gate')} |")


def build_report(rows: Sequence[Dict[str, Any]], audit: Dict[str, Any]) -> Dict[str, Any]:
    pooled = metrics_block(rows, "class")
    pooled["boot_42"] = bootstrap_with_seed([r["pnl"] for r in rows], BOOT_SEED_SUBTASK)
    per_source = {}
    for source, _ in SOURCE_PATHS:
        subset = [r for r in rows if r["source"] == source]
        per_source[source] = metrics_block(subset) if subset else {"n": 0, "gate": "INSUFFICIENT_N"}
    by_symbol = collections.defaultdict(list)
    by_strategy = collections.defaultdict(list)
    for r in rows:
        by_symbol[r["symbol"]].append(r)
        by_strategy[r["strategy"]].append(r)
    symbols = {s: metrics_block(v) for s, v in sorted(by_symbol.items())}
    strategies = {s: metrics_block(v) for s, v in by_strategy.items()}
    longs = metrics_block([r for r in rows if r["direction"] == "long"])
    shorts = metrics_block([r for r in rows if r["direction"] == "short"])
    score_rows = [{"pnl": r["pnl"], "score": r["score"]} for r in rows]
    scores = [{"bucket": label, "n": count, "wr": wr}
              for label, count, wr in acs.score_buckets(score_rows)]
    trust = trust_buckets(rows)
    pnls = [r["pnl"] for r in rows]
    distinct_strategies = len({r["strategy"] for r in rows})
    h1, h2, h3 = hypothesis_m1(rows), hypothesis_m2(rows), hypothesis_m3(rows)
    dsr = dsr_estimate(pnls, distinct_strategies)
    return {
        "pooled": pooled, "per_source": per_source, "symbols": symbols,
        "strategies": strategies, "long": longs, "short": shorts, "scores": scores,
        "trust": trust, "h1": h1, "h2": h2, "h3": h3, "dsr": dsr,
        "distinct_symbols": len(by_symbol), "distinct_strategies": distinct_strategies,
        "audit": {k: (dict(v) if isinstance(v, collections.Counter) else v)
                  for k, v in audit.items()},
    }


def render_text(report: Dict[str, Any], rows: Sequence[Dict[str, Any]]) -> str:
    lines: List[str] = []
    p = report["pooled"]
    lines.append("== COMMODITY (pooled, deduped) ==")
    lines.append(f"n={p.get('n')} WR={fmt(p.get('wr'))} PF={fmt(p.get('pf'), 2)} avg={fmt(p.get('avg'))} "
                 f"median={fmt(p.get('median'))} payoff={fmt(p.get('payoff'), 2)} wilson_lo={fmt(p.get('wilson_lo'))} "
                 f"boot=[{fmt(p.get('boot_lo'))}, {fmt(p.get('boot_hi'))}] seed42={report['pooled'].get('boot_42')} "
                 f"gate={p.get('gate')}")
    share = p.get("top_symbol_share")
    lines.append(f"top_symbol_pnl_share={fmt(share)}  direction long={p.get('long')} short={p.get('short')}  "
                 f"symbols={report['distinct_symbols']} strategies={report['distinct_strategies']}")
    lines.append("")
    lines.append("-- per source --")
    for source, m in report["per_source"].items():
        lines.append(f"  {source:<14} n={m.get('n', 0):<4} WR={fmt(m.get('wr'))} avg={fmt(m.get('avg'))} gate={m.get('gate')}")
    lines.append("")
    lines.append("-- per symbol --")
    for symbol, m in sorted(report["symbols"].items(), key=lambda kv: -(kv[1].get("n") or 0)):
        lines.append(f"  {symbol:<7} n={m.get('n', 0):<4} WR={fmt(m.get('wr'))} PF={fmt(m.get('pf'), 2)} "
                     f"avg={fmt(m.get('avg'))} wilson_lo={fmt(m.get('wilson_lo'))} gate={m.get('gate')}")
    lines.append("")
    lines.append("-- per strategy --")
    for name, m in sorted(report["strategies"].items(), key=lambda kv: -(kv[1].get("n") or 0)):
        lines.append(f"  {name:<32} n={m.get('n', 0):<4} WR={fmt(m.get('wr'))} PF={fmt(m.get('pf'), 2)} "
                     f"avg={fmt(m.get('avg'))} wilson_lo={fmt(m.get('wilson_lo'))} gate={m.get('gate')}")
    lines.append("")
    lines.append("-- hypotheses --")
    h1, h2, h3 = report["h1"], report["h2"], report["h3"]
    lines.append(f"  H-M1 CL=F: n={h1.get('n')} WR={fmt(h1.get('wr'))} wilson_lo={fmt(h1.get('wilson_lo'))} "
                 f"PF={fmt(h1.get('pf'), 2)} verdict={h1.get('verdict')} top_by_avg={h1.get('top_symbol_by_avg')}")
    lines.append(f"  H-M2 top strategy={h2.get('top_strategy')} n={h2.get('top_n')} share={fmt(h2.get('share_of_n'))} "
                 f"full_avg={fmt((h2.get('full') or {}).get('avg'))} ex_top_avg={fmt((h2.get('ex_top') or {}).get('avg'))} "
                 f"ex_top_n={(h2.get('ex_top') or {}).get('n')} flips={h2.get('mean_flips_sign')} verdict={h2.get('verdict')}")
    lines.append(f"  H-M3 n>=30 strategies={h3.get('n_qualifying')} positive={h3.get('n_positive_expectancy')} "
                 f"verdict={h3.get('verdict')}")
    lines.append("")
    lines.append("-- score buckets (n/WR) --")
    for b in report["scores"]:
        lines.append(f"  {b['bucket']:>6} n={b['n']:<4} WR={fmt(b['wr'])}")
    lines.append("-- trust buckets --")
    for b in report["trust"]:
        lines.append(f"  {b['bucket']:>4} n={b.get('n', 0):<4} WR={fmt(b.get('wr'))} avg={fmt(b.get('avg'))} gate={b.get('gate')}")
    lines.append("")
    d = report["dsr"]
    if "error" in d:
        lines.append(f"-- DSR -- UNMEASURED ({d['error']})")
    else:
        lines.append(f"-- DSR -- shaper={d['sharpe']:.4f} var={d['sr_variance']:.6f} skew={d['skew']:.3f} "
                     f"kurt={d['kurtosis']:.3f} trials={d['trials']} DSR={d['dsr']:.4f}")
    lines.append("")
    lines.append("-- collection audit --")
    for source, info in report["audit"]["per_source"].items():
        lines.append(f"  {source:<14} rows={info['rows_found']:<5} commodity={info['commodity_rows']:<4} "
                     f"closed_pnl={info['closed_with_pnl']:<4} open={info['open']} unknown={info['unknown']}")
    lines.append(f"  reclassified FUTURES->COMMODITY: {report['audit']['reclassified']}")
    lines.append(f"  units: {report['audit']['units']}")
    lines.append(f"  duplicates removed: {report['audit']['duplicates_removed']}")
    lines.append(f"  quarantined: {report['audit']['quarantined']}")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    as_json = "--json" in list(argv or sys.argv[1:])
    rows, audit = collect()
    report = build_report(rows, audit)
    if as_json:
        print(json.dumps(report, indent=1, default=str))
    else:
        print(render_text(report, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
