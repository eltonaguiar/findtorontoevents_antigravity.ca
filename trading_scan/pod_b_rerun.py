#!/usr/bin/env python3
"""
pod_b_rerun.py - Pod B rerun on the committed dashboard snapshot (2026-12-03).

The first Pod B run (updates/2026-12-03-pod-b-short-ex-luxalgo.md) was
INSUFFICIENT_N only because the crypto population could not be reproduced:
audit_dashboard/data/dashboard_data.json was absent from the checkout. The
snapshot audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json (branch
subq/ml-scan-2026-12-03, commit d12a401) is the live payload, so this script
reruns the pod on it.

What it does
------------
1. Reads the snapshot (streaming/bounded: only picks.recent_closed is consumed,
   one row at a time, and the rows are dropped as soon as they are normalised).
2. Extracts crypto closed rows with the SAME classification, PnL extraction and
   dedupe key as trading_scan/crypto_scan.py (imported, not re-implemented).
3. Keeps SHORT rows, reports n before/after excluding `luxalgo_confluence`
   (as source_system OR strategy), and the distinct symbol/strategy/source counts.
4. Re-resolves each pick intrabar-true from free daily OHLC bars (yfinance):
     - entry  = pick entry_price when present, else the next bar's open
     - bars   = daily bars STRICTLY AFTER the pick timestamp (no lookahead)
     - SL checked before TP inside a bar (pessimistic same-bar tie-break)
     - gap: a bar opening beyond a level fills at the open; both gapped -> stop
     - TIME_EXIT at the horizon close (the pick's own horizon if present, else 20 bars)
   SHORT PnL % = (entry - exit) / entry * 100.
   A fetch failure is UNMEASURED - never filled with synthetic data.
5. Gates: n>=100, Wilson lower>50%, bootstrap CI (2000 resamples, seed 42) on the
   mean PnL excluding 0, >=2/3 thirds positive, survival after removing the top
   strategy and the top symbol.
6. Benchmarks: the crypto LONG cohort from the same snapshot (same dedupe) and a
   buy-and-hold BTC-USD simple excess over each holding window (NOT beta-adjusted).

Constraints honoured: read-only, no orders, no DB, no scanners/trainers/bots/servers,
no writes outside this script's own output.

Usage
-----
    python3 trading_scan/pod_b_rerun.py --selftest
    python3 trading_scan/pod_b_rerun.py --snapshot /tmp/podb/snapshot.json --fetch --json-out /tmp/podb_rerun.json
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
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_class_scan as acs  # noqa: E402
import crypto_scan as cs  # noqa: E402

ROOT = os.path.dirname(HERE)
# The tracked copy was deleted on 2026-12-24 (it was a 27 MB frozen backup re-sent to
# every host on each deploy). The blob still lives in git, so the snapshot is read from
# a ref instead of the working tree; the default names the canonical one.
DEFAULT_SNAPSHOT = "audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json"
DEFAULT_SNAPSHOT_REF = "subq/ml-scan-2026-12-03"
DEFAULT_HORIZON_BARS = 20
EXCLUDED_STRATEGY = "luxalgo_confluence"
BENCHMARK = "BTC-USD"
FETCH_TIMEOUT = 15  # seconds (<=20s per the brief)
# A pick whose entry is further than this from the first post-pick bar open is not on that
# series (wrong ticker mapping, a truncated cache, a stale entry). UNMEASURED, never a number.
MAX_ENTRY_GAP_PCT = 25.0
BOOT_SEED = 42
BOOT_RESAMPLES = 2000


# --------------------------------------------------------------------------- #
# Bounded snapshot read
# --------------------------------------------------------------------------- #
def iter_recent_closed(path: str, chunk: int = 1 << 20) -> Iterator[Dict[str, Any]]:
    """Yield picks.recent_closed rows one at a time without materialising the file.

    The snapshot is a 27 MB single JSON object. ijson is not installed, so this
    uses the stdlib: read the file in fixed chunks, find the `"recent_closed": [`
    array, and decode one object at a time with json.JSONDecoder.raw_decode. Peak
    memory is one chunk plus one row, and the caller can drop rows as it goes.
    """
    decoder = json.JSONDecoder()
    needle = '"recent_closed"'
    buffer = ""
    started = False
    pos = 0
    with open(path, "r", encoding="utf-8") as handle:
        while True:
            block = handle.read(chunk)
            if block:
                buffer = buffer[pos:] + block if started else buffer + block
                pos = 0
            if not started:
                idx = buffer.find(needle)
                if idx < 0:
                    if not block:
                        return
                    # keep a tail so a needle split across chunks is still found
                    buffer = buffer[-len(needle):]
                    continue
                bracket = buffer.find("[", idx + len(needle))
                if bracket < 0:
                    if not block:
                        return
                    continue
                pos = bracket + 1
                started = True
            while True:
                # skip whitespace and commas
                while pos < len(buffer) and buffer[pos] in " \t\r\n,":
                    pos += 1
                if pos < len(buffer) and buffer[pos] == "]":
                    return
                if pos >= len(buffer):
                    break
                try:
                    row, end = decoder.raw_decode(buffer, pos)
                except ValueError:
                    break  # row not complete yet: read more
                pos = end
                if isinstance(row, dict):
                    yield row
            if not block:
                return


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
# Intrabar-true replay (same semantics as the first Pod B run)
# --------------------------------------------------------------------------- #
def replay(
    bars: Sequence[Tuple[str, float, float, float, float]],  # (date, open, high, low, close)
    direction: str,
    entry: Optional[float],
    stop: Optional[float],
    target: Optional[float],
    horizon: int,
) -> Dict[str, Any]:
    """Resolve a pick intrabar-true with a pessimistic same-bar tie-break (SL first).

    bars must already be the bars AFTER the pick timestamp, oldest first.
    entry=None means "use the first bar's open".
    """
    if not bars:
        return {"status": "NO_BARS", "exit": None, "pnl_pct": None, "bars_used": 0}
    first = bars[0]
    fill = entry if entry is not None else first[1]
    if fill is None or fill <= 0:
        return {"status": "NO_ENTRY", "exit": None, "pnl_pct": None, "bars_used": 0}
    short = direction == "short"

    def pnl(exit_price: float) -> float:
        return ((fill - exit_price) if short else (exit_price - fill)) / fill * 100.0

    def stop_beyond(level: float) -> bool:
        return level > fill if short else level < fill

    def target_beyond(level: float) -> bool:
        return level < fill if short else level > fill

    used = 0
    for idx, (_date, o, h, l, c) in enumerate(bars):
        used = idx + 1
        # A gap decides only on bars after the entry bar, and only when the open is already
        # beyond the level from the fill price. Both gapped -> the stop is assumed (pessimistic).
        if used > 1 and stop is not None and stop_beyond(stop):
            if (short and fill < stop <= o) or (not short and o <= stop < fill):
                return {"status": "SL_HIT", "exit": o, "pnl_pct": pnl(o), "bars_used": used}
        if used > 1 and target is not None and target_beyond(target):
            if (short and o <= target < fill) or (not short and fill < target <= o):
                return {"status": "TP_HIT", "exit": o, "pnl_pct": pnl(o), "bars_used": used}
        # Levels on the wrong side of the fill cannot be hit.
        stop_touched = stop is not None and stop_beyond(stop) and (h >= stop if short else l <= stop)
        target_touched = target is not None and target_beyond(target) and (l <= target if short else h >= target)
        if stop_touched:
            # Pessimistic: the stop wins whenever both levels are inside the same bar.
            return {"status": "SL_HIT", "exit": stop, "pnl_pct": pnl(stop), "bars_used": used}
        if target_touched:
            return {"status": "TP_HIT", "exit": target, "pnl_pct": pnl(target), "bars_used": used}
        if used >= horizon:
            return {"status": "TIME_EXIT", "exit": c, "pnl_pct": pnl(c), "bars_used": used}
    last_close = bars[-1][4]
    return {"status": "TIME_EXIT", "exit": last_close, "pnl_pct": pnl(last_close), "bars_used": used}


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def boot_ci(values: Sequence[float], seed: int = BOOT_SEED) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), resamples=BOOT_RESAMPLES, seed=seed)


def thirds(points: Sequence[Tuple[datetime, float]]) -> Dict[str, Any]:
    """Chronological thirds; a third counts when its mean > 0."""
    ordered = sorted(points, key=lambda p: p[0])
    n = len(ordered)
    if n < 3:
        return {"means": [], "positive": 0, "of": 0}
    size = n // 3
    chunks = [ordered[:size], ordered[size: 2 * size], ordered[2 * size:]]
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
# Collection from the snapshot
# --------------------------------------------------------------------------- #
def extract_snapshot(path: str, direction: Optional[str] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Crypto closed rows from picks.recent_closed, classified/deduped like crypto_scan.

    Rows are consumed one at a time (bounded read) and only the normalised fields
    needed downstream are kept, so the 27 MB payload is never fully materialised.
    """
    counters: Dict[str, Any] = {"rows_read": 0, "crypto_rows": 0, "closed_with_pnl": 0,
                                "excluded_open_or_mark": 0, "excluded_no_pnl": 0,
                                "direction_other": 0, "dupes_removed": 0}
    rows: List[Dict[str, Any]] = []
    seen = set()
    for raw in iter_recent_closed(path):
        counters["rows_read"] += 1
        if not cs.is_crypto(raw):
            continue
        counters["crypto_rows"] += 1
        status = cs.status_of(raw)
        pnl, kind = cs.pnl_of(raw, "dashboard")
        if status == "open" or kind in ("unrealized", "none") or pnl is None:
            if status == "open" or kind == "unrealized":
                counters["excluded_open_or_mark"] += 1
            else:
                counters["excluded_no_pnl"] += 1
            continue
        counters["closed_with_pnl"] += 1
        row_dir = cs.direction_of(raw)
        if direction is not None and row_dir != direction:
            counters["direction_other"] += 1
            continue
        strategy = cs.first(raw, ("strategy", "algorithm", "strategy_name")) or "dashboard"
        system = cs.first(raw, ("source_system", "system")) or "dashboard"
        key = (str(raw.get("symbol") or "UNKNOWN").upper(), row_dir, cs.timestamp_of(raw), str(system))
        if key in seen:
            counters["dupes_removed"] += 1
            continue
        seen.add(key)
        rows.append({
            "source": "dashboard",
            "symbol": key[0],
            "direction": row_dir,
            "timestamp": key[2],
            "source_system": str(system),
            "strategy": str(strategy),
            "pnl": pnl,
            "ledger_reason": raw.get("exit_reason"),
            "timeframe": raw.get("trade_timeframe"),
            "stamp": pick_time(raw) or _parse_time(key[2]),
            "horizon": pick_horizon_bars(raw)[0],
            "horizon_how": pick_horizon_bars(raw)[1],
            "yf": yf_ticker(key[0]),
            **pick_levels(raw),
        })
    counters["final"] = len(rows)
    return rows, counters


def is_luxalgo(row: Dict[str, Any]) -> bool:
    return EXCLUDED_STRATEGY in (str(row.get("strategy", "")), str(row.get("source_system", "")))


# --------------------------------------------------------------------------- #
# Market data (free public daily bars)
# --------------------------------------------------------------------------- #
def fetch_bars(ticker: str, start: datetime, end: datetime) -> List[Tuple[str, float, float, float, float]]:
    """Daily OHLC via yfinance. Returns [] on any failure - a failure is UNMEASURED, never faked."""
    try:
        import yfinance as yf  # local import so --selftest needs no network stack
        frame = yf.download(ticker, start=start.strftime("%Y-%m-%d"),
                            end=(end + timedelta(days=2)).strftime("%Y-%m-%d"),
                            interval="1d", progress=False, auto_adjust=False, threads=False,
                            timeout=FETCH_TIMEOUT)
    except Exception:  # noqa: BLE001 - a fetch failure is UNMEASURED, not an exception to the user
        return []
    if frame is None or len(frame) == 0:
        return []
    rows: List[Tuple[str, float, float, float, float]] = []
    for stamp, r in frame.iterrows():
        vals = []
        for key in ("Open", "High", "Low", "Close"):
            try:
                v = r[key]
                v = float(v.iloc[0] if hasattr(v, "iloc") else v)
            except (KeyError, TypeError, ValueError, IndexError):
                vals = []
                break
            vals.append(v)
        if len(vals) != 4 or any(math.isnan(x) for x in vals):
            continue
        rows.append((str(stamp)[:10], *vals))
    rows.sort(key=lambda x: x[0])
    return rows


def run(snapshot: str, fetch: bool) -> Dict[str, Any]:
    shorts_all, counters = extract_snapshot(snapshot, "short")
    shorts = [r for r in shorts_all if not is_luxalgo(r)]
    longs_all, _ = extract_snapshot(snapshot, "long")
    longs = [r for r in longs_all if not is_luxalgo(r)]
    result: Dict[str, Any] = {
        "snapshot": os.path.relpath(snapshot, ROOT) if snapshot.startswith(ROOT) else snapshot,
        "counters": counters,
        "n_short_before_exclusion": len(shorts_all),
        "n_short_after_exclusion": len(shorts),
        "n_short_luxalgo": len(shorts_all) - len(shorts),
        "distinct_symbols_after": len({r["symbol"] for r in shorts}),
        "distinct_strategies_after": len({r["strategy"] for r in shorts}),
        "distinct_systems_after": len({r["source_system"] for r in shorts}),
        "n_long_before_exclusion": len(longs_all),
        "n_long_after_exclusion": len(longs),
        "ledger_short_all": metrics([r["pnl"] for r in shorts_all]),
        "ledger_short_ex_lux": metrics([r["pnl"] for r in shorts]),
        "ledger_long_all": metrics([r["pnl"] for r in longs_all]),
        "ledger_long_ex_lux": metrics([r["pnl"] for r in longs]),
    }
    if not fetch:
        return result

    socket.setdefaulttimeout(FETCH_TIMEOUT)
    cache: Dict[str, List[Tuple[str, float, float, float, float]]] = {}
    replayed: List[Dict[str, Any]] = []
    unmeasured: Counter = Counter()
    stamps_no_ts: List[Dict[str, Any]] = []
    # One fetch per ticker covering EVERY pick on that ticker. A cache keyed by ticker but
    # fetched from the first pick's window would silently replay later/earlier picks against
    # a truncated series (that bug produced entry-vs-open gaps of +175,000% on the first run).
    stamped = [p for p in shorts if p["stamp"] is not None]
    span_start = min((p["stamp"] for p in stamped), default=None)
    span_end = max((p["stamp"] for p in stamped), default=None)
    for pick in shorts:
        stamp = pick["stamp"]
        if stamp is None:
            unmeasured["no_timestamp"] += 1
            stamps_no_ts.append({"symbol": pick["symbol"], "strategy": pick["strategy"],
                                 "timestamp": pick["timestamp"], "ledger_pnl": pick["pnl"]})
            continue
        if pick["yf"] not in cache:
            cache[pick["yf"]] = fetch_bars(pick["yf"], span_start - timedelta(days=2),
                                          span_end + timedelta(days=40))
        after = [b for b in cache[pick["yf"]] if _parse_time(b[0]) and _parse_time(b[0]) > stamp]
        res = replay(after, "short", pick["entry"], pick["stop"], pick["target"], pick["horizon"])
        # Sanity: the pick's entry must be near the first post-pick bar, else the series is
        # misaligned (wrong ticker / truncated cache) and the replay is UNMEASURED, not a number.
        if after:
            gap = abs(pick["entry"] - after[0][1]) / after[0][1] * 100.0 if pick["entry"] and after[0][1] else 0.0
            pick["entry_vs_open_pct"] = gap
            if gap > MAX_ENTRY_GAP_PCT:
                res = {"status": "MISALIGNED_BARS", "exit": None, "pnl_pct": None, "bars_used": 0}
        pick["replay"] = res
        if res["pnl_pct"] is None:
            unmeasured[res["status"]] += 1
        replayed.append(pick)

    done = [p for p in replayed if p["replay"]["pnl_pct"] is not None]
    pnls = [p["replay"]["pnl_pct"] for p in done]
    stamps = [p["stamp"] for p in done]
    result["unmeasured"] = dict(unmeasured)
    result["no_timestamp_rows"] = stamps_no_ts
    result["n_reresolved"] = len(done)
    result["tickers_requested"] = sorted(cache)
    result["tickers_empty"] = sorted(t for t, b in cache.items() if not b)
    result["replay"] = gate_table(pnls, stamps)
    result["replay_status_counts"] = dict(Counter(p["replay"]["status"] for p in done))

    # Ledger vs replay agreement
    agree = sum(1 for p in done if (p["pnl"] > 0) == (p["replay"]["pnl_pct"] > 0))
    flips = [{"symbol": p["symbol"], "strategy": p["strategy"], "source": p["source_system"],
              "timestamp": p["timestamp"], "ledger_pnl": round(p["pnl"], 4),
              "replay_pnl": round(p["replay"]["pnl_pct"], 4), "replay_status": p["replay"]["status"]}
             for p in done if p["pnl"] > 0 and p["replay"]["pnl_pct"] <= 0]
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

    # Ledger exit_reason vs replay status (a stricter view than the win/loss sign)
    crosstab: Dict[str, Dict[str, int]] = defaultdict(Counter)
    for p in done:
        crosstab[str(p.get("ledger_reason") or "UNKNOWN")][p["replay"]["status"]] += 1
    result["ledger_vs_replay_status"] = {k: dict(v) for k, v in sorted(crosstab.items())}

    # Post-hoc sensitivity only (NOT a gate): the pick's own timeframe decides the horizon,
    # instead of the pre-registered uniform 20 bars. Shorter horizons can only turn TP hits
    # into TIME_EXITs, so this shows whether the replay result depends on the horizon.
    horizon_by_tf = {"INTRADAY": 2, "SWING": 10, "POSITION": 20}
    sens_pnls: List[float] = []
    for p in done:
        h = horizon_by_tf.get(str(p.get("timeframe") or "").upper(), DEFAULT_HORIZON_BARS)
        if h == p["horizon"]:
            sens_pnls.append(p["replay"]["pnl_pct"])
            continue
        after = [b for b in cache.get(p["yf"], []) if _parse_time(b[0]) and _parse_time(b[0]) > p["stamp"]]
        alt = replay(after, "short", p["entry"], p["stop"], p["target"], h)
        if alt["pnl_pct"] is not None:
            sens_pnls.append(alt["pnl_pct"])
    result["horizon_sensitivity"] = {
        "note": "post-hoc, not a gate: INTRADAY=2 bars, SWING=10, POSITION=20 by trade_timeframe",
        **gate_table(sens_pnls, [p["stamp"] for p in done][: len(sens_pnls)]),
    }

    # Post-hoc sensitivity only (NOT a gate): costs and the entry-fill assumption.
    # - costs: the brief's gates are gross; the protocol requires costs x2 before promotion,
    #   so the same gate table is shown with 0.2% and 0.4% round-trip deducted per pick.
    # - entry_in_bar: when the recorded entry is outside the first post-pick bar's range the
    #   fill is assumed at that bar's open instead (the only price the market actually offered).
    cost_block: Dict[str, Any] = {}
    for cost in (0.2, 0.4):
        cost_block[str(cost)] = gate_table([x - cost for x in pnls], stamps)
    result["cost_sensitivity"] = {
        "note": "post-hoc, not a gate: round-trip cost in % deducted from every replay PnL",
        **{k: {"metrics": {m: v["metrics"].get(m) for m in ("n", "wr", "avg", "wilson_lo", "boot_lo_42", "boot_hi_42")},
                "thirds": v["thirds"], "gates": v["gates"], "verdict": v["verdict"]}
           for k, v in cost_block.items()},
    }
    in_bar_pnls: List[float] = []
    in_bar_n = 0
    for p in done:
        bars = [b for b in cache.get(p["yf"], []) if _parse_time(b[0]) and _parse_time(b[0]) > p["stamp"]]
        first = bars[0] if bars else None
        inside = bool(first) and first[3] <= (p["entry"] or 0) <= first[2]
        in_bar_n += 1 if inside else 0
        if inside:
            in_bar_pnls.append(p["replay"]["pnl_pct"])
            continue
        alt = replay(bars, "short", None, p["stop"], p["target"], p["horizon"])
        if alt["pnl_pct"] is not None:
            in_bar_pnls.append(alt["pnl_pct"])
    result["entry_in_bar_sensitivity"] = {
        "note": "post-hoc, not a gate: entry kept only when the first post-pick bar traded it, else that bar's open",
        "entry_inside_bar": in_bar_n,
        **gate_table(in_bar_pnls, stamps[: len(in_bar_pnls)]),
    }

    # Per-strategy / per-symbol concentration of the re-resolved cohort
    by_strat: Dict[str, List[float]] = defaultdict(list)
    by_symbol: Dict[str, List[float]] = defaultdict(list)
    for p in done:
        by_strat[p["strategy"]].append(p["replay"]["pnl_pct"])
        by_symbol[p["symbol"]].append(p["replay"]["pnl_pct"])
    result["strategies"] = sorted(
        ({"strategy": k, "n": len(v), "wr": round(sum(1 for x in v if x > 0) / len(v), 4),
          "avg": round(sum(v) / len(v), 4)} for k, v in by_strat.items()),
        key=lambda r: -r["n"])
    result["symbols"] = sorted(
        ({"symbol": k, "n": len(v), "wr": round(sum(1 for x in v if x > 0) / len(v), 4),
          "avg": round(sum(v) / len(v), 4)} for k, v in by_symbol.items()),
        key=lambda r: -r["n"])

    # Benchmark 2: buy-and-hold BTC-USD over each pick's holding window (simple excess)
    btc = fetch_bars(BENCHMARK, datetime(2025, 6, 1, tzinfo=timezone.utc), datetime.now(timezone.utc))
    btc_map = {b[0]: b for b in btc}
    btc_dates = sorted(btc_map)
    excess: List[float] = []
    for p in done:
        start = next((d for d in btc_dates if _parse_time(d) > p["stamp"]), None)
        if start is None:
            continue
        # Holding window = the entry bar through the exit bar, inclusive. The base is the
        # entry bar's OPEN (the pick cannot act before its own bar) so a one-bar hold still
        # has a non-zero BTC return.
        idx = btc_dates.index(start) + p["replay"]["bars_used"] - 1
        end = btc_dates[min(idx, len(btc_dates) - 1)]
        base = btc_map[start][1]
        if base <= 0:
            continue
        btc_ret = (btc_map[end][4] - base) / base * 100.0
        excess.append(p["replay"]["pnl_pct"] - btc_ret)
    result["btc_benchmark"] = {"n": len(excess), **metrics(excess)} if excess else {"n": 0}
    result["btc_bars"] = len(btc)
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
    res = replay(SELFTEST_BARS, "short", entry=100.0, stop=102.0, target=100.0, horizon=20)
    expect("status", res["status"], "SL_HIT")
    expect("pnl", round(res["pnl_pct"], 4), -2.0)

    print("selftest: TP only when the stop is not touched")
    res = replay(SELFTEST_BARS, "short", entry=100.0, stop=103.0, target=99.5, horizon=20)
    expect("status", res["status"], "TP_HIT")
    expect("pnl", round(res["pnl_pct"], 4), 0.5)

    print("selftest: a level on the wrong side of the fill is ignored")
    res = replay(SELFTEST_BARS, "short", entry=100.0, stop=95.0, target=105.0, horizon=3)
    expect("status", res["status"], "TIME_EXIT")
    expect("pnl", round(res["pnl_pct"], 4), 0.0)

    print("selftest: no lookahead - entry falls back to the first post-pick bar open")
    res = replay(SELFTEST_BARS, "short", entry=None, stop=102.5, target=98.0, horizon=1)
    expect("exit used", res["exit"], 100.5)
    expect("pnl from open 100", round(res["pnl_pct"], 4), -0.5)

    print("selftest: entry_price present wins over the bar open")
    res = replay(SELFTEST_BARS, "short", entry=101.0, stop=102.5, target=98.0, horizon=1)
    expect("pnl from entry 101", round(res["pnl_pct"], 4), round((101.0 - 100.5) / 101.0 * 100, 4))

    print("selftest: LONG mirror - same-bar tie-break still hits the stop first")
    res = replay(SELFTEST_BARS, "long", entry=100.0, stop=99.0, target=101.0, horizon=20)
    expect("status", res["status"], "SL_HIT")
    expect("pnl", round(res["pnl_pct"], 4), -1.0)

    print("selftest: gap through the stop fills at the open (worse than the stop)")
    gap = [("2026-01-03", 100.0, 100.5, 99.5, 100.0),
           ("2026-01-04", 105.0, 106.0, 104.0, 105.5)]
    res = replay(gap, "short", entry=100.0, stop=102.0, target=90.0, horizon=20)
    expect("status", res["status"], "SL_HIT")
    expect("pnl", round(res["pnl_pct"], 4), -5.0)
    expect("bars_used", res["bars_used"], 2)

    print("selftest: empty bars is UNMEASURED, never a fake outcome")
    res = replay([], "short", entry=100.0, stop=102.0, target=90.0, horizon=20)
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

    print("selftest: bounded reader streams only picks.recent_closed, in order")
    import tempfile
    payload = {"meta": {"x": [1, 2, 3]},
               "picks": {"active": [{"symbol": "NOPE"}],
                         "recent_closed": [{"symbol": "A", "n": 1}, {"symbol": "B", "n": 2}],
                         "other": [{"symbol": "LATER"}]}}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(payload, handle)
        tmp = handle.name
    try:
        rows = list(iter_recent_closed(tmp, chunk=7))  # tiny chunks force re-fills mid-row
        expect("rows", [r["symbol"] for r in rows], ["A", "B"])
    finally:
        os.unlink(tmp)

    if failures:
        print(f"SELFTEST FAILED ({len(failures)} assertions)")
        return 1
    print("SELFTEST PASSED")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Pod B rerun on the committed dashboard snapshot")
    parser.add_argument("--selftest", action="store_true", help="run the embedded fixture assertions")
    parser.add_argument("--snapshot", default=DEFAULT_SNAPSHOT, help="path to dashboard_data snapshot JSON")
    parser.add_argument("--fetch", action="store_true", help="fetch free daily bars and re-resolve")
    parser.add_argument("--json-out", help="write the JSON result to this path")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    snapshot = args.snapshot if os.path.isabs(args.snapshot) else os.path.join(ROOT, args.snapshot)
    if not os.path.exists(snapshot):
        raise SystemExit(
            f"snapshot not found: {snapshot}\n"
            f"The tracked copy was removed on 2026-12-24; the blob is still in git:\n"
            f"  git show {DEFAULT_SNAPSHOT_REF}:{DEFAULT_SNAPSHOT} > /tmp/snap.json\n"
            f"  python3 trading_scan/pod_b_rerun.py --snapshot /tmp/snap.json"
        )
    result = run(snapshot, fetch=args.fetch)
    text = json.dumps(result, indent=1, default=str)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            handle.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
