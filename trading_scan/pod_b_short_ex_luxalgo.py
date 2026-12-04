#!/usr/bin/env python3
"""
pod_b_short_ex_luxalgo.py - read-only Pod B: is the crypto SHORT edge real
once `luxalgo_confluence` is removed and the picks are re-resolved intrabar-true?

Pre-registration: Pod B in updates/2026-12-03-extensive-scan-synthesis.md.
Report: updates/2026-12-03-pod-b-short-ex-luxalgo.md.

What it does
------------
1. Collects crypto closed picks with the SAME sources, classification and dedupe
   key as trading_scan/crypto_scan.py (imported, not re-implemented).
2. Keeps SHORT rows, reports n before/after excluding `luxalgo_confluence`
   (as source_system or strategy).
3. Re-resolves each pick intrabar-true from free daily OHLC bars (yfinance):
     - entry  = pick entry_price when present, else the next bar's open
     - bars   = daily bars STRICTLY AFTER the pick timestamp (no lookahead)
     - SL_HIT if the stop is touched (checked before TP inside a bar: pessimistic)
     - TP_HIT if the target is touched and the stop is not
     - TIME_EXIT at the close of bar N (pick horizon if present, else 20 bars)
     - gap handling: if a bar opens beyond a level, that level fills at the open
       (honest, and still pessimistic when both are gapped)
   SHORT PnL % = (entry - exit) / entry * 100.
4. Reports agreement with the ledger PnL, the flips (ledger win -> replay loss),
   the gates (n>=100, Wilson>50%, bootstrap CI excluding 0, thirds, ex-top-strategy,
   ex-top-symbol), the LONG cohort benchmark and a buy-and-hold BTC-USD excess.

Constraints honoured: no orders, no DB, no scanners/trainers/bots/servers, never
writes market data. Only this script's own output is printed.

Usage
-----
    python3 trading_scan/pod_b_short_ex_luxalgo.py --selftest
    python3 trading_scan/pod_b_short_ex_luxalgo.py --fetch --json-out /tmp/podb.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import socket
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_class_scan as acs  # noqa: E402
import crypto_scan as cs  # noqa: E402

ROOT = os.path.dirname(HERE)
DEFAULT_HORIZON_BARS = 20
EXCLUDED_STRATEGY = "luxalgo_confluence"
BENCHMARK = "BTC-USD"
FETCH_TIMEOUT = 15  # seconds, per the Pod B brief (<=20s)


# --------------------------------------------------------------------------- #
# Symbol mapping (ledger symbol -> yfinance ticker)
# --------------------------------------------------------------------------- #
QUOTE_SUFFIXES = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD", "PERP")


def yf_ticker(symbol: str) -> str:
    """Map a ledger symbol to a Yahoo ticker. USDT pairs are the same asset as USD pairs."""
    text = str(symbol or "").upper().strip()
    for quote in QUOTE_SUFFIXES:
        if text.endswith(quote) and len(text) > len(quote):
            return text[: -len(quote)] + "-USD"
    if "-" in text:
        return text
    return text + "-USD" if text else text


# --------------------------------------------------------------------------- #
# Pick parsing (prices / horizon)
# --------------------------------------------------------------------------- #
def _num(value: Any) -> Optional[float]:
    return acs.as_float(value)


def _first_num(row: Dict[str, Any], keys: Sequence[str]) -> Optional[float]:
    for key in keys:
        value = _num(row.get(key))
        if value is not None:
            return value
    return None


def _parse_time(raw: Any) -> Optional[datetime]:
    if raw in (None, ""):
        return None
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                stamp = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        else:
            return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def pick_time(row: Dict[str, Any]) -> Optional[datetime]:
    for key in ("timestamp", "entry_time", "entry_date", "open_time", "created_at"):
        stamp = _parse_time(row.get(key))
        if stamp is not None:
            return stamp
    return None


def pick_horizon_bars(row: Dict[str, Any]) -> Tuple[int, str]:
    """Return (bars, how). The pick's own horizon when present, else the 20-bar default."""
    days = _first_num(row, ("hold_days", "expected_hold_days", "hold_duration_days"))
    if days is not None and days > 0:
        return max(1, int(round(days))), "hold_days"
    bars = _first_num(row, ("horizon_bars", "max_hold_bars", "bars_held", "hold_bars"))
    if bars is not None and bars > 0:
        return max(1, int(round(bars))), "bars"
    return DEFAULT_HORIZON_BARS, "default20"


def pick_levels(row: Dict[str, Any]) -> Dict[str, Optional[float]]:
    entry = _first_num(row, ("entry_price", "entry", "fill_price", "avg_entry_price"))
    stop = _first_num(row, ("stop_loss", "sl", "sl_price", "stop"))
    target = _first_num(row, ("tp_price", "take_profit", "target", "tp", "take_profit_price"))
    return {"entry": entry, "stop": stop, "target": target}


# --------------------------------------------------------------------------- #
# Intrabar-true replay
# --------------------------------------------------------------------------- #
def replay_short(
    bars: Sequence[Tuple[str, float, float, float, float]],  # (date, open, high, low, close)
    entry: Optional[float],
    stop: Optional[float],
    target: Optional[float],
    horizon: int,
) -> Dict[str, Any]:
    """Resolve a SHORT intrabar-true with a pessimistic same-bar tie-break.

    bars must already be the bars AFTER the pick timestamp, oldest first.
    entry=None means "use the first bar's open".
    """
    if not bars:
        return {"status": "NO_BARS", "exit": None, "pnl_pct": None, "bars_used": 0}
    first = bars[0]
    fill = entry if entry is not None else first[1]
    if fill is None or fill <= 0:
        return {"status": "NO_ENTRY", "exit": None, "pnl_pct": None, "bars_used": 0}
    used = 0
    for idx, (_date, o, h, l, c) in enumerate(bars):
        used = idx + 1
        # A gap decides only on bars after the entry bar, and only when the open is already
        # beyond the level from the fill price. Both gapped -> the stop is assumed (pessimistic).
        if used > 1 and stop is not None and fill < stop <= o:
            return {"status": "SL_HIT", "exit": o,
                    "pnl_pct": (fill - o) / fill * 100.0, "bars_used": used}
        if used > 1 and target is not None and o <= target < fill:
            return {"status": "TP_HIT", "exit": o,
                    "pnl_pct": (fill - o) / fill * 100.0, "bars_used": used}
        # Levels on the wrong side of the fill cannot be hit (a short cannot lose on a
        # target above the entry), so only levels beyond the fill are live.
        stop_touched = stop is not None and stop > fill and h >= stop
        target_touched = target is not None and target < fill and l <= target
        if stop_touched:
            # Pessimistic: the stop wins whenever both levels are inside the same bar.
            exit_price = stop
            return {"status": "SL_HIT", "exit": exit_price,
                    "pnl_pct": (fill - exit_price) / fill * 100.0, "bars_used": used}
        if target_touched:
            exit_price = target
            return {"status": "TP_HIT", "exit": exit_price,
                    "pnl_pct": (fill - exit_price) / fill * 100.0, "bars_used": used}
        if used >= horizon:
            return {"status": "TIME_EXIT", "exit": c,
                    "pnl_pct": (fill - c) / fill * 100.0, "bars_used": used}
    last_close = bars[-1][4]
    return {"status": "TIME_EXIT", "exit": last_close,
            "pnl_pct": (fill - last_close) / fill * 100.0, "bars_used": used}


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def wilson(wins: int, n: int) -> Optional[float]:
    return acs.wilson_lower_bound(wins, n)


def boot_ci(values: Sequence[float], seed: int = 42) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), resamples=2000, seed=seed)


def thirds(points: Sequence[Tuple[datetime, float]]) -> Dict[str, Any]:
    """Chronological thirds of the re-resolved cohort; a third counts when its mean > 0."""
    ordered = sorted(points, key=lambda p: p[0])
    n = len(ordered)
    if n < 3:
        return {"means": [], "positive": 0, "of": 0}
    size = n // 3
    chunks = [ordered[:size], ordered[size: 2 * size], ordered[2 * size:]] if size else []
    means = [round(sum(v for _, v in chunk) / len(chunk), 4) for chunk in chunks if chunk]
    return {"means": means, "positive": sum(1 for m in means if m > 0), "of": len(means)}


def metrics(pnls: Sequence[float]) -> Dict[str, Any]:
    m = acs.compute_metrics(list(pnls))
    lo, hi = boot_ci(pnls)
    m["boot_lo_42"], m["boot_hi_42"] = lo, hi
    return m


def gate_table(pnls: Sequence[float], stamps: Sequence[datetime]) -> Dict[str, Any]:
    m = metrics(pnls)
    th = thirds(list(zip(stamps, pnls)))
    gates = {
        "G1_n>=100": m.get("n", 0) >= 100,
        "G2_wilson>0.50": (m.get("wilson_lo") or 0) > 0.50,
        "G3_boot_excludes_0": (m.get("boot_lo_42") or -1) > 0,
        "G4_thirds>=2/3": th["positive"] >= 2 and th["of"] >= 2,
    }
    return {"metrics": m, "thirds": th, "gates": gates,
            "verdict": "PASS" if all(gates.values()) else
                       ("INSUFFICIENT_N" if m.get("n", 0) < 100 else "FAIL")}


# --------------------------------------------------------------------------- #
# Data collection
# --------------------------------------------------------------------------- #
def raw_rows(source: str, path: str) -> List[Dict[str, Any]]:
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.exists(full):
        return []
    with open(full, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if source == "dashboard":
        rows = payload.get("picks", {}).get("recent_closed", [])
    elif isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("picks") or payload.get("closed_picks") or []
        if isinstance(rows, dict):
            rows = rows.get("recent_closed", [])
    else:
        rows = []
    return [r for r in rows if isinstance(r, dict)]


def collect(direction: Optional[str] = "short") -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Crypto closed picks, deduped exactly like crypto_scan, optionally one direction."""
    picks: List[Dict[str, Any]] = []
    per_source: Dict[str, Any] = {}
    for source, path in cs.SOURCES:
        got, counters = cs.extract_rows(source, path)
        per_source[source] = counters
        for row in got:
            if direction is not None and row["direction"] != direction:
                continue
            picks.append(row)
    # crypto_scan dedupes inside a source; re-dedupe across sources with the same key.
    seen, deduped = set(), []
    for row in picks:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)
    return deduped, per_source


def is_luxalgo(row: Dict[str, Any]) -> bool:
    return EXCLUDED_STRATEGY in (str(row.get("strategy", "")), str(row.get("source_system", "")))


def enrich(picks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Attach the raw price/horizon fields that crypto_scan's normalised row drops."""
    raw_by_key: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    for source, path in cs.SOURCES:
        for raw in raw_rows(source, path):
            if not cs.is_crypto(raw):
                continue
            key = (str(raw.get("symbol") or "UNKNOWN").upper(), cs.direction_of(raw),
                   cs.timestamp_of(raw), str(raw.get("source_system") or raw.get("system") or source))
            raw_by_key.setdefault(key, raw)
    out = []
    for row in picks:
        key = (row["symbol"], row["direction"], row["timestamp"], row["source_system"])
        raw = raw_by_key.get(key, {})
        levels = pick_levels(raw)
        horizon, how = pick_horizon_bars(raw)
        stamp = pick_time(raw) or _parse_time(row["timestamp"])
        out.append({**row, **levels, "horizon": horizon, "horizon_how": how,
                    "stamp": stamp, "yf": yf_ticker(row["symbol"]),
                    "ledger_pnl": row["pnl"]})
    return out


# --------------------------------------------------------------------------- #
# Market data (free public daily bars)
# --------------------------------------------------------------------------- #
def fetch_bars(ticker: str, start: datetime, end: datetime) -> List[Tuple[str, float, float, float, float]]:
    """Daily OHLC via yfinance. Returns [] on any failure - a failure is UNMEASURED, never faked."""
    try:
        import yfinance as yf  # local import so --selftest needs no network stack
        frame = yf.download(ticker, start=start.strftime("%Y-%m-%d"),
                            end=(end + timedelta(days=2)).strftime("%Y-%m-%d"),
                            interval="1d", progress=False, auto_adjust=False,
                            timeout=FETCH_TIMEOUT)
    except Exception:  # noqa: BLE001 - a fetch failure is UNMEASURED, not an exception to the user
        return []
    if frame is None or len(frame) == 0:
        return []
    rows: List[Tuple[str, float, float, float, float]] = []
    for stamp, r in frame.iterrows():
        try:
            o = float(r["Open"]); h = float(r["High"]); l = float(r["Low"]); c = float(r["Close"])
        except (KeyError, TypeError, ValueError):
            continue
        if any(math.isnan(x) for x in (o, h, l, c)):
            continue
        rows.append((str(stamp)[:10], o, h, l, c))
    rows.sort(key=lambda x: x[0])
    return rows


def run(fetch: bool) -> Dict[str, Any]:
    shorts_all, per_source = collect("short")
    shorts = [r for r in shorts_all if not is_luxalgo(r)]
    longs_all, _ = collect("long")
    longs = [r for r in longs_all if not is_luxalgo(r)]
    result: Dict[str, Any] = {
        "per_source": per_source,
        "n_short_before_exclusion": len(shorts_all),
        "n_short_after_exclusion": len(shorts),
        "distinct_symbols_after": len({r["symbol"] for r in shorts}),
        "distinct_strategies_after": len({r["strategy"] for r in shorts}),
        "ledger_short_all": metrics([r["pnl"] for r in shorts_all]),
        "ledger_short_ex_lux": metrics([r["pnl"] for r in shorts]),
    }
    if not fetch:
        return result

    socket.setdefaulttimeout(FETCH_TIMEOUT)
    enriched = enrich(shorts)
    cache: Dict[str, List[Tuple[str, float, float, float, float]]] = {}
    replayed: List[Dict[str, Any]] = []
    unmeasured: Counter = Counter()
    for pick in enriched:
        stamp = pick["stamp"]
        if stamp is None:
            unmeasured["no_timestamp"] += 1
            pick["replay"] = {"status": "NO_TIMESTAMP", "pnl_pct": None}
            replayed.append(pick)
            continue
        if pick["yf"] not in cache:
            cache[pick["yf"]] = fetch_bars(pick["yf"], stamp - timedelta(days=2), stamp + timedelta(days=40))
        after = [b for b in cache[pick["yf"]] if _parse_time(b[0]) and _parse_time(b[0]) > stamp]
        res = replay_short(after, pick["entry"], pick["stop"], pick["target"], pick["horizon"])
        pick["replay"] = res
        if res["pnl_pct"] is None:
            unmeasured[res["status"]] += 1
        replayed.append(pick)

    done = [p for p in replayed if p["replay"]["pnl_pct"] is not None]
    pnls = [p["replay"]["pnl_pct"] for p in done]
    stamps = [p["stamp"] for p in done]
    result["unmeasured"] = dict(unmeasured)
    result["n_reresolved"] = len(done)
    result["tickers_used"] = sorted(cache)
    result["tickers_empty"] = sorted(t for t, b in cache.items() if not b)
    result["replay"] = gate_table(pnls, stamps)

    # Ledger vs replay agreement
    agree = sum(1 for p in done if (p["ledger_pnl"] > 0) == (p["replay"]["pnl_pct"] > 0))
    flips = [{"symbol": p["symbol"], "strategy": p["strategy"], "source": p["source"],
              "timestamp": p["timestamp"], "ledger_pnl": round(p["ledger_pnl"], 4),
              "replay_pnl": round(p["replay"]["pnl_pct"], 4), "replay_status": p["replay"]["status"]}
             for p in done if p["ledger_pnl"] > 0 and p["replay"]["pnl_pct"] <= 0]
    result["agreement"] = {"n": len(done), "agree": agree,
                           "agreement_pct": (agree / len(done) * 100.0) if done else None,
                           "flips": len(flips), "flip_list": flips}

    # Robustness: ex top strategy, ex top symbol
    for label, key in (("ex_top_strategy", "strategy"), ("ex_top_symbol", "symbol")):
        counts = Counter(str(p[key]) for p in done)
        top, top_n = counts.most_common(1)[0] if counts else (None, 0)
        kept = [p for p in done if str(p[key]) != top]
        block = gate_table([p["replay"]["pnl_pct"] for p in kept], [p["stamp"] for p in kept])
        block.update({"removed": top, "removed_n": top_n,
                      "share": (top_n / len(done)) if done else None})
        result[label] = block

    # Per-strategy / per-symbol concentration of the re-resolved cohort
    by_strat: Dict[str, List[float]] = defaultdict(list)
    for p in done:
        by_strat[p["strategy"]].append(p["replay"]["pnl_pct"])
    result["strategies"] = sorted(
        ({"strategy": k, "n": len(v), "wr": sum(1 for x in v if x > 0) / len(v),
          "avg": round(sum(v) / len(v), 4)} for k, v in by_strat.items()),
        key=lambda r: -r["n"])

    # Benchmark 1: the LONG cohort from the same sources (ledger PnL)
    result["long_benchmark"] = {
        "all": metrics([r["pnl"] for r in longs_all]),
        "ex_lux": metrics([r["pnl"] for r in longs]),
    }

    # Benchmark 2: buy-and-hold BTC-USD over each pick's holding window (simple excess)
    btc = cache.get(BENCHMARK) or fetch_bars(BENCHMARK, datetime(2026, 1, 1, tzinfo=timezone.utc),
                                            datetime.now(timezone.utc))
    btc_map = {b[0]: b for b in btc}
    btc_dates = sorted(btc_map)
    excess: List[float] = []
    for p in done:
        start = next((d for d in btc_dates if _parse_time(d) > p["stamp"]), None)
        if start is None:
            continue
        idx = btc_dates.index(start) + p["replay"]["bars_used"] - 1
        end = btc_dates[min(idx, len(btc_dates) - 1)]
        if start == end:
            continue
        btc_ret = (btc_map[end][4] - btc_map[start][4]) / btc_map[start][4] * 100.0
        excess.append(p["replay"]["pnl_pct"] - btc_ret)
    result["btc_benchmark"] = {"n": len(excess), **metrics(excess)} if excess else {"n": 0}
    return result


# --------------------------------------------------------------------------- #
# Selftest (embedded fixture, no network)
# --------------------------------------------------------------------------- #
SELFTEST_BARS = [
    # date, open, high, low, close  - a SHORT entered at 100
    ("2026-01-01", 100.0, 101.0, 99.0, 100.5),
    ("2026-01-02", 100.5, 102.0, 100.0, 101.5),  # high 102 touches SL 102 AND low 100 touches TP 100
    ("2026-01-03", 101.5, 101.8, 99.5, 100.0),
]


def selftest() -> int:
    failures: List[str] = []

    def expect(label: str, got: Any, want: Any) -> None:
        if got != want:
            failures.append(f"{label}: got {got!r} want {want!r}")
        print(f"  {'ok  ' if got == want else 'FAIL'} {label}: {got!r}")

    print("selftest: same-bar tie-break is pessimistic (SL wins)")
    res = replay_short(SELFTEST_BARS, entry=100.0, stop=102.0, target=100.0, horizon=20)
    expect("status", res["status"], "SL_HIT")
    expect("pnl", round(res["pnl_pct"], 4), -2.0)

    print("selftest: TP only when the stop is not touched")
    res = replay_short(SELFTEST_BARS, entry=100.0, stop=103.0, target=99.5, horizon=20)
    expect("status", res["status"], "TP_HIT")
    expect("pnl", round(res["pnl_pct"], 4), 0.5)

    print("selftest: a level on the wrong side of the fill is ignored")
    res = replay_short(SELFTEST_BARS, entry=100.0, stop=95.0, target=105.0, horizon=3)
    expect("status", res["status"], "TIME_EXIT")
    expect("pnl", round(res["pnl_pct"], 4), 0.0)

    print("selftest: no lookahead - entry falls back to the first post-pick bar open")
    res = replay_short(SELFTEST_BARS, entry=None, stop=102.5, target=98.0, horizon=1)
    expect("entry used", res["exit"], 100.5)          # first bar close, never a later bar
    expect("pnl from open 100", round(res["pnl_pct"], 4), -0.5)

    print("selftest: entry_price present wins over the bar open")
    res = replay_short(SELFTEST_BARS, entry=101.0, stop=102.5, target=98.0, horizon=1)
    expect("pnl from entry 101", round(res["pnl_pct"], 4), round((101.0 - 100.5) / 101.0 * 100, 4))

    print("selftest: TIME_EXIT at the horizon close")
    res = replay_short(SELFTEST_BARS, entry=100.0, stop=110.0, target=50.0, horizon=3)
    expect("status", res["status"], "TIME_EXIT")
    expect("pnl", round(res["pnl_pct"], 4), 0.0)

    print("selftest: gap through the stop fills at the open (worse than the stop)")
    gap = [("2026-01-03", 100.0, 100.5, 99.5, 100.0),
           ("2026-01-04", 105.0, 106.0, 104.0, 105.5)]
    res = replay_short(gap, entry=100.0, stop=102.0, target=90.0, horizon=20)
    expect("status", res["status"], "SL_HIT")
    expect("pnl", round(res["pnl_pct"], 4), -5.0)
    expect("bars_used", res["bars_used"], 2)

    print("selftest: empty bars is UNMEASURED, never a fake outcome")
    res = replay_short([], entry=100.0, stop=102.0, target=90.0, horizon=20)
    expect("status", res["status"], "NO_BARS")
    expect("pnl", res["pnl_pct"], None)

    print("selftest: symbol mapping")
    expect("BTCUSDT", yf_ticker("BTCUSDT"), "BTC-USD")
    expect("ETH", yf_ticker("ETH"), "ETH-USD")
    expect("AVAX-USD", yf_ticker("AVAX-USD"), "AVAX-USD")

    print("selftest: luxalgo exclusion matches strategy OR source_system")
    expect("strategy", is_luxalgo({"strategy": "luxalgo_confluence", "source_system": "x"}), True)
    expect("system", is_luxalgo({"strategy": "y", "source_system": "luxalgo_confluence"}), True)
    expect("other", is_luxalgo({"strategy": "macd_crossover", "source_system": "alpha_engine"}), False)

    print("selftest: thirds are chronological, not input order")
    pts = [(datetime(2026, 1, d, tzinfo=timezone.utc), v)
           for d, v in [(3, -1.0), (1, 1.0), (2, 1.0), (4, 1.0), (5, 1.0), (6, 1.0)]]
    th = thirds(pts)
    expect("means", th["means"], [1.0, 0.0, 1.0])
    expect("positive", th["positive"], 2)

    if failures:
        print(f"SELFTEST FAILED ({len(failures)} assertions)")
        return 1
    print("SELFTEST PASSED")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Pod B - crypto SHORT ex luxalgo, intrabar-true replay")
    parser.add_argument("--selftest", action="store_true", help="run the embedded fixture assertions")
    parser.add_argument("--fetch", action="store_true", help="fetch free daily bars and re-resolve")
    parser.add_argument("--json-out", help="write the JSON result to this path")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    result = run(fetch=args.fetch)
    text = json.dumps(result, indent=1, default=str)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            handle.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
