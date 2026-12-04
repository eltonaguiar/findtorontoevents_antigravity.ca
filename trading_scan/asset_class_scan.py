#!/usr/bin/env python3
"""
asset_class_scan.py - per-asset-class pick statistics with evidence gates.

Pure standard library (no pandas/numpy required). Read-only: it never talks to an
exchange, never places orders, and never writes market data. It only *reads* a
local picks JSON file and prints a metrics table.

Usage
-----
    python3 trading_scan/asset_class_scan.py --asset crypto --source picks.json
    python3 trading_scan/asset_class_scan.py --selftest

Input JSON shapes handled
-------------------------
    [ {...}, {...} ]                                  # top-level list
    {"picks": [ {...} ]}                              # wrapped list
    {"picks": {"active": [...], "recent_closed": [...]}}
    {"active_picks": [...], "closed_picks": [...]}
    {"recent_closed": [...]}
Any dict nests are walked depth-first; every list of dicts that look like picks
is collected. A pick dict is recognised by having a symbol-ish field and at
least one PnL-ish field:

    symbol        : symbol | ticker | pair | asset | instrument
    asset_class   : asset_class | assetClass | class | market
    pnl           : pnl_pct | pnl | profit_pct | return_pct | realized_pnl_pct |
                    unrealized_pnl_pct | pnl_percent | pct_change
    status        : status | state | outcome | result   (closed/won/lost/...)
    score         : score | confidence | convic

A pick counts as CLOSED if its status is one of closed/win/loss/lost/won/
resolved/expired/tp/sl, or (no status) it has a realised pnl field. OPEN picks
are excluded from the metrics table but reported in the header, because an open
pick's unrealised PnL is a mark, not an outcome.

Metrics computed per asset class (closed picks only)
----------------------------------------------------
    n              number of closed picks with a numeric pnl
    wins / losses  pnl > 0 / pnl < 0 (pnl == 0 counted as a scratch, not a win)
    WR             win rate = wins / n
    PF             profit factor = gross profit / |gross loss|  (INF if no losses)
    avg / median   mean and median pnl
    payoff         avg win / |avg loss|
    wilson_lo      Wilson 95% lower bound on WR
    boot_lo/hi     bootstrap 95% CI on mean pnl (deterministic seed)
    top_sym_share  largest single-symbol share of total |pnl|
    dir_long_pct   share of LONG/UP/BUY picks among picks with a direction
    score bucket   WR per score-trust bucket

Evidence gates (a number under a gate is INSUFFICIENT_N, never a winner)
------------------------------------------------------------------------
    G1 SUBPOP   n >= 30                 for any sub-population claim
    G2 CLASS    n >= 100                for an asset-class-level claim
    G3 COINFLIP Wilson lower bound > 0.50 to claim better than a coin flip
    G4 EXPECT   bootstrap CI lower bound > 0 to claim positive expectancy

Exit codes: 0 = selftest/scan completed, 2 = bad arguments or unreadable source.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ASSET_CLASSES = (
    "crypto",
    "equity",
    "forex",
    "commodity",
    "etf",
    "futures",
    "bond",
    "prediction",
)

# Evidence gates (mirrors updates/2026-12-03-extensive-scan-protocol.md).
GATE_SUBPOP_N = 30
GATE_CLASS_N = 100
GATE_COINFLIP = 0.50

BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261203

SYMBOL_KEYS = ("symbol", "ticker", "pair", "asset", "instrument", "market_symbol")
CLASS_KEYS = ("asset_class", "assetClass", "class", "market_type", "instrument_class")
PNL_KEYS = (
    "pnl_pct",
    "pnl",
    "profit_pct",
    "return_pct",
    "realized_pnl_pct",
    "unrealized_pnl_pct",
    "pnl_percent",
    "pct_change",
)
REALIZED_PNL_KEYS = ("realized_pnl_pct", "pnl_pct", "pnl", "profit_pct", "return_pct")
STATUS_KEYS = ("status", "state", "outcome", "result")
SCORE_KEYS = ("score", "confidence", "conviction", "score_final")
DIRECTION_KEYS = ("direction", "side", "signal", "action")

CLOSED_TOKENS = {
    "closed",
    "win",
    "won",
    "loss",
    "lost",
    "resolved",
    "expired",
    "take_profit",
    "tp",
    "stop_loss",
    "sl",
    "hit_tp",
    "hit_sl",
    "exit",
    "exited",
}
OPEN_TOKENS = {"open", "active", "pending", "live", "new", "unresolved"}

LONG_TOKENS = {"long", "up", "buy", "bull", "bullish", "call"}
SHORT_TOKENS = {"short", "down", "sell", "bear", "bearish", "put"}

SCORE_BUCKETS: Sequence[Tuple[str, float, float]] = (
    ("<50", -1e18, 50.0),
    ("50-65", 50.0, 65.0),
    ("65-80", 65.0, 80.0),
    (">=80", 80.0, 1e18),
)


# --------------------------------------------------------------------------- #
# Numbers and statistics
# --------------------------------------------------------------------------- #
def as_float(value: Any) -> Optional[float]:
    """Best-effort numeric coercion; None for anything non-finite/non-numeric."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        out = float(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", "").replace("%", "")
        if not text:
            return None
        try:
            out = float(text)
        except ValueError:
            return None
    else:
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def wilson_lower_bound(wins: int, n: int, z: float = 1.96) -> Optional[float]:
    """Wilson score interval lower bound for a binomial proportion."""
    if n <= 0:
        return None
    phat = wins / n
    denom = 1.0 + z * z / n
    centre = phat + z * z / (2.0 * n)
    margin = z * math.sqrt((phat * (1.0 - phat) + z * z / (4.0 * n)) / n)
    return max(0.0, (centre - margin) / denom)


def bootstrap_mean_ci(
    values: Sequence[float],
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    alpha: float = 0.05,
) -> Tuple[Optional[float], Optional[float]]:
    """Percentile bootstrap CI on the mean. Deterministic for a given seed."""
    if len(values) < 2:
        return (None, None)
    rng = random.Random(seed)
    n = len(values)
    means: List[float] = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo_idx = int(math.floor((alpha / 2.0) * resamples))
    hi_idx = min(resamples - 1, int(math.ceil((1.0 - alpha / 2.0) * resamples)) - 1)
    return (means[lo_idx], means[hi_idx])


def profit_factor(pnls: Sequence[float]) -> Optional[float]:
    gross_win = sum(p for p in pnls if p > 0)
    gross_loss = -sum(p for p in pnls if p < 0)
    if gross_loss == 0:
        return math.inf if gross_win > 0 else None
    return gross_win / gross_loss


def median(values: Sequence[float]) -> Optional[float]:
    return statistics.median(values) if values else None


# --------------------------------------------------------------------------- #
# Pick parsing
# --------------------------------------------------------------------------- #
def _first_key(record: Dict[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return None


def looks_like_pick(record: Dict[str, Any]) -> bool:
    has_symbol = _first_key(record, SYMBOL_KEYS) is not None
    has_pnl = _first_key(record, PNL_KEYS) is not None
    has_status = _first_key(record, STATUS_KEYS) is not None
    return has_symbol and (has_pnl or has_status)


def collect_picks(node: Any, out: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Walk arbitrary JSON and collect every dict that looks like a pick."""
    if out is None:
        out = []
    if isinstance(node, list):
        for item in node:
            collect_picks(item, out)
    elif isinstance(node, dict):
        if looks_like_pick(node):
            out.append(node)
            # Do not descend further: nested payloads of a pick are metadata.
            return out
        for value in node.values():
            collect_picks(value, out)
    return out


def normalise_class(raw: Any) -> str:
    if raw is None:
        return "unknown"
    text = str(raw).strip().lower()
    aliases = {
        "stock": "equity",
        "stocks": "equity",
        "share": "equity",
        "shares": "equity",
        "equities": "equity",
        "cryptocurrency": "crypto",
        "coin": "crypto",
        "fx": "forex",
        "currency": "forex",
        "currencies": "forex",
        "commodities": "commodity",
        "etfs": "etf",
        "future": "futures",
        "bonds": "bond",
        "fixed_income": "bond",
        "prediction_market": "prediction",
        "predictionmarket": "prediction",
        "polymarket": "prediction",
        "kalshi": "prediction",
        "sports": "prediction",
    }
    text = aliases.get(text, text)
    return text if text in ASSET_CLASSES else text or "unknown"


def classify_status(record: Dict[str, Any]) -> str:
    """Return 'closed', 'open' or 'unknown'."""
    raw = _first_key(record, STATUS_KEYS)
    if raw is not None:
        token = str(raw).strip().lower()
        if token in CLOSED_TOKENS:
            return "closed"
        if token in OPEN_TOKENS:
            return "open"
    if _first_key(record, REALIZED_PNL_KEYS) is not None:
        return "closed"
    if _first_key(record, PNL_KEYS) is not None:
        return "open"  # unrealised mark only
    return "unknown"


def normalise_pick(record: Dict[str, Any]) -> Dict[str, Any]:
    symbol = _first_key(record, SYMBOL_KEYS)
    cls = normalise_class(_first_key(record, CLASS_KEYS))
    pnl = as_float(_first_key(record, PNL_KEYS))
    score = as_float(_first_key(record, SCORE_KEYS))
    direction_raw = _first_key(record, DIRECTION_KEYS)
    direction = None
    if direction_raw is not None:
        token = str(direction_raw).strip().lower()
        if token in LONG_TOKENS:
            direction = "long"
        elif token in SHORT_TOKENS:
            direction = "short"
    return {
        "symbol": str(symbol) if symbol is not None else "UNKNOWN",
        "asset_class": cls,
        "status": classify_status(record),
        "pnl": pnl,
        "score": score,
        "direction": direction,
    }


def load_picks(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return [normalise_pick(p) for p in collect_picks(payload)]


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def compute_metrics(pnls: Sequence[float]) -> Dict[str, Any]:
    n = len(pnls)
    if n == 0:
        return {"n": 0}
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p < 0)
    win_pnls = [p for p in pnls if p > 0]
    loss_pnls = [p for p in pnls if p < 0]
    avg = sum(pnls) / n
    med = median(pnls)
    avg_win = (sum(win_pnls) / len(win_pnls)) if win_pnls else None
    avg_loss = (sum(loss_pnls) / len(loss_pnls)) if loss_pnls else None
    payoff = None
    if avg_win is not None and avg_loss not in (None, 0):
        payoff = avg_win / abs(avg_loss)
    boot_lo, boot_hi = bootstrap_mean_ci(list(pnls))
    return {
        "n": n,
        "wins": wins,
        "losses": losses,
        "scratch": n - wins - losses,
        "wr": wins / n,
        "pf": profit_factor(pnls),
        "avg": avg,
        "median": med,
        "payoff": payoff,
        "wilson_lo": wilson_lower_bound(wins, n),
        "boot_lo": boot_lo,
        "boot_hi": boot_hi,
    }


def top_symbol_share(picks: Sequence[Dict[str, Any]]) -> Optional[float]:
    totals: Dict[str, float] = {}
    for pick in picks:
        if pick["pnl"] is None:
            continue
        totals[pick["symbol"]] = totals.get(pick["symbol"], 0.0) + abs(pick["pnl"])
    grand = sum(totals.values())
    if grand <= 0:
        return None
    return max(totals.values()) / grand


def direction_split(picks: Sequence[Dict[str, Any]]) -> Tuple[Optional[int], Optional[int]]:
    longs = sum(1 for p in picks if p["direction"] == "long")
    shorts = sum(1 for p in picks if p["direction"] == "short")
    if longs + shorts == 0:
        return (None, None)
    return (longs, shorts)


def score_buckets(picks: Sequence[Dict[str, Any]]) -> List[Tuple[str, int, Optional[float]]]:
    rows: List[Tuple[str, int, Optional[float]]] = []
    for label, lo, hi in SCORE_BUCKETS:
        subset = [p for p in picks if p["score"] is not None and lo <= p["score"] < hi]
        pnls = [p["pnl"] for p in subset if p["pnl"] is not None]
        wr = None
        if pnls:
            wr = sum(1 for x in pnls if x > 0) / len(pnls)
        rows.append((label, len(pnls), wr))
    return rows


def gate_status(metrics: Dict[str, Any], level: str = "subpop") -> str:
    """Summarise which evidence gates a population passes.

    level='subpop' (n>=30) or 'class' (n>=100).
    """
    n = metrics.get("n", 0) or 0
    need = GATE_SUBPOP_N if level == "subpop" else GATE_CLASS_N
    if n < need:
        return "INSUFFICIENT_N"
    flags = []
    wl = metrics.get("wilson_lo")
    if wl is not None and wl > GATE_COINFLIP:
        flags.append(">coinflip")
    bl = metrics.get("boot_lo")
    if bl is not None and bl > 0:
        flags.append("+expectancy")
    return "PASS(" + ",".join(flags) + ")" if flags else "NO_EDGE_EVIDENCE"


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def fmt(value: Any, width: int = 7, digits: int = 2) -> str:
    if value is None:
        return "UNMEASURED".rjust(width)
    if isinstance(value, float):
        if math.isinf(value):
            return "INF".rjust(width)
        return f"{value:.{digits}f}".rjust(width)
    return str(value).rjust(width)


def render_asset(asset: str, picks: Sequence[Dict[str, Any]]) -> str:
    lines: List[str] = []
    closed = [p for p in picks if p["status"] == "closed" and p["pnl"] is not None]
    open_count = sum(1 for p in picks if p["status"] == "open")
    pnls = [p["pnl"] for p in closed]

    lines.append(f"== asset: {asset} ==")
    lines.append(
        f"picks: {len(picks)}  closed: {len(closed)}  open(excluded): {open_count}"
        f"  unknown: {len(picks) - len(closed) - open_count}"
    )

    metrics = compute_metrics(pnls)
    header = (
        f"{'n':>6} {'WR':>7} {'PF':>7} {'avg':>8} {'median':>8} {'payoff':>7} "
        f"{'wilson':>7} {'boot_lo':>8} {'boot_hi':>8}  gate"
    )
    lines.append(header)
    if metrics["n"]:
        row = (
            f"{metrics['n']:>6} {fmt(metrics['wr'])} {fmt(metrics['pf'])} "
            f"{fmt(metrics['avg'], 8)} {fmt(metrics['median'], 8)} {fmt(metrics['payoff'])} "
            f"{fmt(metrics['wilson_lo'])} {fmt(metrics['boot_lo'], 8)} "
            f"{fmt(metrics['boot_hi'], 8)}  {gate_status(metrics, 'class')}"
        )
    else:
        row = f"{0:>6} " + " ".join(["UNMEASURED".rjust(7)] * 7) + "  INSUFFICIENT_N"
    lines.append(row)

    share = top_symbol_share(closed)
    longs, shorts = direction_split(closed)
    lines.append(
        f"top_symbol_pnl_share: {fmt(share, 5, 3).strip()}   "
        f"direction: long={longs if longs is not None else 'UNMEASURED'} "
        f"short={shorts if shorts is not None else 'UNMEASURED'}"
    )

    lines.append("score buckets (n/WR):")
    for label, count, wr in score_buckets(closed):
        gate = "" if count >= GATE_SUBPOP_N else "  INSUFFICIENT_N"
        lines.append(f"  {label:>6}  n={count:<5} WR={fmt(wr, 7)}{gate}")

    by_symbol: Dict[str, List[float]] = {}
    for pick in closed:
        by_symbol.setdefault(pick["symbol"], []).append(pick["pnl"])
    if len(by_symbol) > 1:
        lines.append("per-symbol (n>=%d only):" % GATE_SUBPOP_N)
        any_printed = False
        for symbol in sorted(by_symbol, key=lambda s: -len(by_symbol[s])):
            values = by_symbol[symbol]
            if len(values) < GATE_SUBPOP_N:
                continue
            any_printed = True
            sym_metrics = compute_metrics(values)
            lines.append(
                f"  {symbol:<14} n={sym_metrics['n']:<5} WR={fmt(sym_metrics['wr'])} "
                f"avg={fmt(sym_metrics['avg'], 8)} wilson_lo={fmt(sym_metrics['wilson_lo'])} "
                f"{gate_status(sym_metrics, 'subpop')}"
            )
        if not any_printed:
            lines.append("  (none - every symbol is under n>=30: INSUFFICIENT_N)")

    return "\n".join(lines)


def render(picks: Sequence[Dict[str, Any]], asset: Optional[str]) -> str:
    if asset:
        selected = [p for p in picks if p["asset_class"] == asset]
        other = len(picks) - len(selected)
        out = [render_asset(asset, selected)]
        if other:
            out.append(f"({other} pick(s) of other asset classes ignored - pass --asset all to see them)")
        return "\n".join(out)

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for pick in picks:
        grouped.setdefault(pick["asset_class"], []).append(pick)
    if not grouped:
        return "no picks found in source"
    blocks = [render_asset(name, grouped[name]) for name in sorted(grouped)]
    summary = []
    for name in sorted(grouped):
        closed = [p for p in grouped[name] if p["status"] == "closed" and p["pnl"] is not None]
        m = compute_metrics([p["pnl"] for p in closed])
        summary.append(
            f"  {name:<11} n={m.get('n', 0):<5} WR={fmt(m.get('wr'))} gate={gate_status(m, 'class')}"
        )
    return "\n\n".join(blocks) + "\n\n-- summary --\n" + "\n".join(summary)


# --------------------------------------------------------------------------- #
# Selftest - tiny hand-computed fixture (NOT market data)
# --------------------------------------------------------------------------- #
SELFTEST_SOURCE = {
    "picks": {
        "active": [
            {"symbol": "AAA", "asset_class": "crypto", "status": "open",
             "direction": "long", "score": 72, "pnl_pct": 1.0}
        ],
        "recent_closed": [
            {"symbol": "AAA", "asset_class": "crypto", "status": "closed",
             "direction": "long", "score": 72, "realized_pnl_pct": 10.0},
            {"symbol": "AAA", "asset_class": "crypto", "status": "closed",
             "direction": "long", "score": 66, "realized_pnl_pct": -5.0},
            {"symbol": "BBB", "asset_class": "crypto", "status": "closed",
             "direction": "short", "score": 85, "realized_pnl_pct": 4.0},
            {"symbol": "CCC", "asset_class": "crypto", "status": "closed",
             "direction": "long", "score": 40, "realized_pnl_pct": -1.0},
        ],
    },
    "equity_picks": [
        {"ticker": "DDD", "asset_class": "equity", "status": "won", "pnl_pct": 3.0},
        {"ticker": "DDD", "asset_class": "equity", "status": "lost", "pnl_pct": -2.0},
    ],
}


def selftest() -> int:
    picks = [normalise_pick(p) for p in collect_picks(SELFTEST_SOURCE)]
    failures: List[str] = []

    def expect(label: str, got: Any, want: Any) -> None:
        if got == want:  # handles inf == inf and exact matches
            ok = True
        elif isinstance(want, float) and isinstance(got, (int, float)):
            ok = abs(got - want) < 1e-3
        else:
            ok = False
        if not ok:
            failures.append(f"{label}: got {got!r} want {want!r}")

    expect("collected picks", len(picks), 7)

    crypto = [p for p in picks if p["asset_class"] == "crypto"]
    closed = [p for p in crypto if p["status"] == "closed"]
    expect("crypto closed", len(closed), 4)
    expect("crypto open", sum(1 for p in crypto if p["status"] == "open"), 1)

    m = compute_metrics([p["pnl"] for p in closed])
    expect("n", m["n"], 4)
    expect("wins", m["wins"], 2)
    expect("losses", m["losses"], 2)
    expect("WR", m["wr"], 0.5)
    expect("PF", m["pf"], 14.0 / 6.0)
    expect("avg", m["avg"], 2.0)
    expect("median", m["median"], 1.5)
    expect("payoff", m["payoff"], 7.0 / 3.0)
    expect("wilson_lo", round(m["wilson_lo"], 3), 0.15)

    expect("top symbol share", top_symbol_share(closed), 15.0 / 20.0)
    expect("direction split", direction_split(closed), (3, 1))
    buckets = dict((label, (count, wr)) for label, count, wr in score_buckets(closed))
    expect("bucket 65-80 n", buckets["65-80"][0], 2)
    expect("bucket 65-80 WR", buckets["65-80"][1], 0.5)
    expect("bucket >=80 WR", buckets[">=80"][1], 1.0)
    expect("bucket <50 WR", buckets["<50"][1], 0.0)

    expect("gate small n", gate_status(m, "subpop"), "INSUFFICIENT_N")
    big = compute_metrics([1.0] * 120)
    expect("wilson all-win n=120", round(big["wilson_lo"], 3), 0.969)
    expect("gate class pass", gate_status(big, "class"), "PASS(>coinflip,+expectancy)")

    lo, hi = bootstrap_mean_ci([1.0, 2.0, 3.0, 4.0], resamples=500)
    expect("bootstrap deterministic", bootstrap_mean_ci([1.0, 2.0, 3.0, 4.0], resamples=500), (lo, hi))
    if not (lo is not None and hi is not None and lo <= 2.5 <= hi):
        failures.append(f"bootstrap CI must bracket the mean: {lo} {hi}")

    flat = compute_metrics([1.0, 1.0, 1.0])
    expect("PF infinite without losses", flat["pf"], math.inf)
    expect("payoff None without losses", flat["payoff"], None)

    if failures:
        print("SELFTEST FAILED")
        for failure in failures:
            print("  - " + failure)
        return 1
    print(f"SELFTEST PASSED ({7 + len(failures)} fixture picks, all asserted values match)")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Per-asset-class pick statistics with evidence gates (read-only, no orders)."
    )
    parser.add_argument("--asset", choices=list(ASSET_CLASSES) + ["all"], default="all",
                        help="asset class to report (default: all)")
    parser.add_argument("--source", help="path to a picks JSON file (required unless --selftest)")
    parser.add_argument("--selftest", action="store_true", help="run the embedded fixture assertions")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if not args.source:
        parser.error("--source is required (or use --selftest)")

    try:
        picks = load_picks(args.source)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read picks from {args.source}: {exc}", file=sys.stderr)
        return 2

    asset = None if args.asset == "all" else args.asset
    print(render(picks, asset))
    return 0


if __name__ == "__main__":
    sys.exit(main())
