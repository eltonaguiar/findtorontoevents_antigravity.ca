#!/usr/bin/env python3
"""intrabar_sl_first.py - pessimistic intrabar resolver + read-only ledger replay.

PAPER / READ-ONLY. No orders, no DB writes, no scanners, trainers or bots.

Why
---
A bar-level TP/SL check that asks "did the target get hit today?" books a winner
even when the stop was touched first inside the same bar. This module resolves a
pick bar by bar with an explicitly pessimistic tie-break and then replays the
same picks against the ledger to count how many booked winners were really
stop-first.

Resolution rules (deliberately pessimistic)
-------------------------------------------
* Within one bar, if BOTH the stop and the target are touched, the **stop** wins
  (there is no sub-bar data to prove otherwise).
* A bar that opens beyond the stop fills at the **open** (worse than the stop).
* A level on the wrong side of the entry cannot be hit; it is ignored and
  reported in ``ignored_levels`` (never silently treated as a touch).
* No bars -> ``NO_BARS`` with ``pnl_pct = None`` (never a guessed outcome).
* Bars must be strictly after the pick timestamp (no lookahead).

Modes
-----
``--selftest``  embedded fixtures, no market data, no DB.
``--replay``    rebuild the bar-covered pick set from the cached bar CSVs and
                the read-only picks DB, re-resolve intrabar, and print
                before/after counts (ledger vs replay). Credentials are read at
                runtime by ``trading_scan/db_passes_loader.py``; nothing secret
                is printed.

Usage
-----
    python3 trading_scan/intrabar_sl_first.py --selftest
    python3 trading_scan/intrabar_sl_first.py --replay --json-out /tmp/replay.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)

# Cached real OHLC bars (5m equities/crypto, 1h crypto), written 2026-11-22.
DEFAULT_BARS_DIR = os.path.join(
    ROOT, ".kilo", "worktrees", "quickmarkets", "paper_trading", "live_sim", "bars"
)

# Ledger symbols that have a cached bar series. USDT pairs map to the _USD file.
BAR_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "SPY", "QQQ", "AAPL")
QUOTE_SUFFIXES = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD")

INTERVAL_SECONDS = {"5m": 300, "1h": 3600}
INTERVAL_ORDER = ("5m", "1h")  # finest first
GAP_TOLERANCE = 1.5           # a hole bigger than 1.5 bars means "not covered"
ENTRY_TOLERANCE = 0.02        # entry must sit inside the first bar (+-2%)
MAX_LEVEL_DIST = 0.50        # stop/target further than 50% from entry is a bad row


# --------------------------------------------------------------------------- #
# Core resolver
# --------------------------------------------------------------------------- #
def _num(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def resolve(
    entry: Optional[float],
    stop: Optional[float],
    target: Optional[float],
    direction: str,
    bars: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Resolve one pick bar by bar, pessimistically.

    ``bars`` are dicts with ``ts``/``open``/``high``/``low``/``close``, oldest
    first, and must already be the bars AFTER the pick timestamp.
    """
    side = str(direction or "").strip().upper()
    if side not in ("LONG", "SHORT"):
        raise ValueError(f"direction must be LONG or SHORT, got {direction!r}")
    entry_f = _num(entry)
    if entry_f is None or entry_f <= 0:
        return {"outcome": "NO_ENTRY", "exit": None, "pnl_pct": None, "bars_used": 0,
                "same_bar_both": False, "gapped": False, "ignored_levels": []}
    stop_f, target_f = _num(stop), _num(target)
    ignored: List[str] = []
    if stop_f is not None and ((side == "LONG" and stop_f >= entry_f)
                               or (side == "SHORT" and stop_f <= entry_f)):
        ignored.append("stop")
        stop_f = None
    if target_f is not None and ((side == "LONG" and target_f <= entry_f)
                                 or (side == "SHORT" and target_f >= entry_f)):
        ignored.append("target")
        target_f = None
    if not bars:
        return {"outcome": "NO_BARS", "exit": None, "pnl_pct": None, "bars_used": 0,
                "same_bar_both": False, "gapped": False, "ignored_levels": ignored}

    last_close = None
    for used, bar in enumerate(bars, start=1):
        hi, lo, op = _num(bar.get("high")), _num(bar.get("low")), _num(bar.get("open"))
        close = _num(bar.get("close"))
        if close is not None:
            last_close = close
        if hi is None or lo is None:
            continue
        if side == "LONG":
            hit_stop = stop_f is not None and lo <= stop_f
            hit_tp = target_f is not None and hi >= target_f
            gapped = stop_f is not None and op is not None and op <= stop_f
        else:
            hit_stop = stop_f is not None and hi >= stop_f
            hit_tp = target_f is not None and lo <= target_f
            gapped = stop_f is not None and op is not None and op >= stop_f
        if hit_stop:
            price = op if (gapped and op is not None) else stop_f
            return _result("SL", price, entry_f, side, used, both=bool(hit_tp),
                           gapped=bool(gapped), ignored=ignored)
        if hit_tp:
            return _result("TP", target_f, entry_f, side, used, both=False,
                           gapped=False, ignored=ignored)
    if last_close is None:
        return {"outcome": "NO_BARS", "exit": None, "pnl_pct": None,
                "bars_used": len(bars), "same_bar_both": False, "gapped": False,
                "ignored_levels": ignored}
    return _result("TIME", last_close, entry_f, side, len(bars), both=False,
                   gapped=False, ignored=ignored)


def _result(outcome: str, price: Optional[float], entry: float, side: str,
            used: int, *, both: bool, gapped: bool, ignored: List[str]) -> Dict[str, Any]:
    pnl = None
    if price is not None:
        move = (price - entry) / entry * 100.0
        pnl = round(move if side == "LONG" else -move, 6)
    return {"outcome": outcome, "exit": price, "pnl_pct": pnl, "bars_used": used,
            "same_bar_both": both, "gapped": gapped, "ignored_levels": ignored}


# --------------------------------------------------------------------------- #
# Bars
# --------------------------------------------------------------------------- #
def _parse_ts(raw: str) -> Optional[datetime]:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def load_bars(path: str) -> List[Dict[str, Any]]:
    """Read a cached OHLC CSV (Datetime,Open,High,Low,Close,Volume)."""
    bars: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            ts = _parse_ts(row.get("Datetime") or row.get("Date") or "")
            o, h, l, c = (_num(row.get(k)) for k in ("Open", "High", "Low", "Close"))
            if ts is None or any(v is None for v in (o, h, l, c)):
                continue
            bars.append({"ts": ts, "open": o, "high": h, "low": l, "close": c})
    bars.sort(key=lambda b: b["ts"])
    return bars


def bar_stem(symbol: str) -> str:
    text = str(symbol or "").upper().strip()
    for quote in QUOTE_SUFFIXES:
        if text.endswith(quote) and len(text) > len(quote):
            return text[: -len(quote)] + "_USD"
    return text


def choose_bars(bars_dir: str, symbol: str, start: datetime,
                end: datetime) -> Tuple[Optional[List[Dict[str, Any]]], str]:
    """Return (window bars, interval) for the finest series that fully covers
    (start, end]. ``([], 'none')`` when nothing covers the window."""
    stem = bar_stem(symbol)
    for interval in INTERVAL_ORDER:
        path = os.path.join(bars_dir, f"{stem}_{interval}.csv")
        if not os.path.exists(path):
            continue
        step = INTERVAL_SECONDS[interval]
        window = [b for b in load_bars(path) if start < b["ts"] <= end]
        if not window:
            continue
        if (window[0]["ts"] - start).total_seconds() > step:
            continue
        if (end - window[-1]["ts"]).total_seconds() > step:
            continue
        gaps = [(b["ts"] - a["ts"]).total_seconds()
                for a, b in zip(window, window[1:])]
        if gaps and max(gaps) > step * GAP_TOLERANCE:
            continue
        return window, interval
    return [], "none"


# --------------------------------------------------------------------------- #
# Ledger replay (read-only DB)
# --------------------------------------------------------------------------- #
LEDGER_SQL = """
SELECT id, symbol, direction, strategy, entry_price, take_profit, stop_loss,
       category, source_system, status, pnl_pct, exit_reason, created_at,
       closed_at, tp_fill_method, intrabar_status, intrabar_pnl_pct,
       intrabar_ambiguous
FROM trading_picks
WHERE symbol IN ({placeholders})
  AND closed_at IS NOT NULL AND pnl_pct IS NOT NULL
  AND entry_price IS NOT NULL AND stop_loss IS NOT NULL AND take_profit IS NOT NULL
  AND created_at >= %s AND closed_at <= %s
ORDER BY closed_at, id
LIMIT 200000
"""


def fetch_picks(start: datetime, end: datetime) -> List[Dict[str, Any]]:
    import db_passes_loader as dbl  # runtime credential read, never printed
    import pymysql

    creds = dbl.load_creds()["ejaguiar1_stocks"]
    if not creds.get("password"):
        raise RuntimeError("no credential for ejaguiar1_stocks")
    conn = pymysql.connect(host=creds["host"], user=creds["user"],
                           password=creds["password"], database="ejaguiar1_stocks",
                           connect_timeout=10, read_timeout=120)
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        sql = LEDGER_SQL.format(placeholders=", ".join(["%s"] * len(BAR_SYMBOLS)))
        cur.execute(sql, (*BAR_SYMBOLS, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d %H:%M:%S")))
        return list(cur.fetchall())
    finally:
        conn.close()


def normalize_direction(raw: Any) -> Optional[str]:
    """Map the ledger's LONG/SHORT/BUY/SELL onto LONG/SHORT; anything else is None."""
    text = str(raw or "").strip().upper()
    if text in ("LONG", "BUY"):
        return "LONG"
    if text in ("SHORT", "SELL"):
        return "SHORT"
    return None


def ledger_outcome(row: Dict[str, Any]) -> str:
    reason = str(row.get("exit_reason") or "").upper()
    if reason.startswith("TP"):
        return "TP"
    if reason.startswith("SL"):
        return "SL"
    if reason.startswith("TIME") or reason.startswith("EXPIRED"):
        return "TIME"
    status = str(row.get("status") or "").upper()
    return {"WON": "TP", "LOST": "SL", "FLAT": "TIME"}.get(status, "OTHER")


def _dt(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return None


def replay(bars_dir: str = DEFAULT_BARS_DIR, start: Optional[datetime] = None,
           end: Optional[datetime] = None) -> Dict[str, Any]:
    start = start or datetime(2024, 12, 1, tzinfo=timezone.utc)
    end = end or datetime.now(timezone.utc)
    rows = fetch_picks(start, end)

    picks: List[Dict[str, Any]] = []
    uncovered = Counter()
    for row in rows:
        created, closed = _dt(row.get("created_at")), _dt(row.get("closed_at"))
        if created is None or closed is None or closed <= created:
            uncovered["bad_timestamps"] += 1
            continue
        bars, interval = choose_bars(bars_dir, str(row.get("symbol")), created, closed)
        if not bars:
            uncovered["not_bar_covered"] += 1
            continue
        side = normalize_direction(row.get("direction"))
        if side is None:
            uncovered["unknown_direction"] += 1
            continue
        entry = _num(row.get("entry_price"))
        stop = _num(row.get("stop_loss"))
        target = _num(row.get("take_profit"))
        if entry is None or entry <= 0:
            uncovered["bad_entry"] += 1
            continue
        # A stale or mismatched entry price cannot be replayed honestly: the pick's
        # own entry must sit inside the first bar's range (small tolerance).
        first = bars[0]
        if not (first["low"] * (1 - ENTRY_TOLERANCE) <= entry
                <= first["high"] * (1 + ENTRY_TOLERANCE)):
            uncovered["entry_not_in_first_bar"] += 1
            continue
        # Levels absurdly far from the entry are data errors, not stop distances.
        if ((stop is not None and abs(stop - entry) / entry > MAX_LEVEL_DIST)
                or (target is not None and abs(target - entry) / entry > MAX_LEVEL_DIST)):
            uncovered["implausible_level_distance"] += 1
            continue
        res = resolve(entry, stop, target, side, bars)
        if res["pnl_pct"] is None:
            uncovered[res["outcome"]] += 1
            continue
        ledger_pnl = _num(row.get("pnl_pct"))
        picks.append({
            "id": row.get("id"), "symbol": row.get("symbol"),
            "strategy": row.get("strategy"), "source_system": row.get("source_system"),
            "asset_class": row.get("category"), "direction": side,
            "created_at": created.isoformat(), "closed_at": closed.isoformat(),
            "bars_interval": interval, "bars_used": res["bars_used"],
            "ledger_pnl": ledger_pnl, "ledger_outcome": ledger_outcome(row),
            "ledger_reason": row.get("exit_reason"), "ledger_status": row.get("status"),
            "replay_outcome": res["outcome"], "replay_pnl": res["pnl_pct"],
            "same_bar_both": res["same_bar_both"], "gapped": res["gapped"],
            "ignored_levels": res["ignored_levels"],
            "intrabar_status": row.get("intrabar_status"),
            "intrabar_pnl": _num(row.get("intrabar_pnl_pct")),
            "intrabar_ambiguous": row.get("intrabar_ambiguous"),
            "tp_fill_method": row.get("tp_fill_method"),
        })

    n = len(picks)
    ledger_sum = round(sum(p["ledger_pnl"] for p in picks), 6)
    replay_sum = round(sum(p["replay_pnl"] for p in picks), 6)
    agree = sum(1 for p in picks if p["ledger_outcome"] == p["replay_outcome"])
    cats: Counter = Counter()
    for p in picks:
        lo, ro = p["ledger_outcome"], p["replay_outcome"]
        if lo == ro:
            cats["agree"] += 1
        elif lo == "TP" and ro == "SL":
            cats["ledger_TP_replay_SL"] += 1
        elif lo == "SL" and ro == "TP":
            cats["ledger_SL_replay_TP"] += 1
        elif lo in ("TP", "SL") and ro == "TIME":
            cats["ledger_level_replay_TIME"] += 1
        elif lo == "TIME" and ro in ("TP", "SL"):
            cats["ledger_TIME_replay_level"] += 1
        else:
            cats["other_disagree"] += 1
    flips = [p for p in picks if p["ledger_pnl"] > 0 and p["replay_pnl"] <= 0]
    reverse = [p for p in picks if p["ledger_pnl"] <= 0 and p["replay_pnl"] > 0]
    same_bar = sum(1 for p in picks if p["same_bar_both"])

    by_strategy: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"n": 0, "ledger_sum": 0.0, "replay_sum": 0.0, "flips": 0,
                 "sl_first_wins": 0})
    for p in picks:
        block = by_strategy[str(p["strategy"])]
        block["n"] += 1
        block["ledger_sum"] += p["ledger_pnl"]
        block["replay_sum"] += p["replay_pnl"]
        if p in flips:
            block["flips"] += 1
        if p["ledger_outcome"] == "TP" and p["replay_outcome"] == "SL":
            block["sl_first_wins"] += 1
    offenders = sorted(
        ({"strategy": k, "n": v["n"], "ledger_sum": round(v["ledger_sum"], 4),
          "replay_sum": round(v["replay_sum"], 4),
          "ledger_minus_replay": round(v["ledger_sum"] - v["replay_sum"], 4),
          "flips": v["flips"], "sl_first_wins": v["sl_first_wins"]}
         for k, v in by_strategy.items()),
        key=lambda r: -r["ledger_minus_replay"])

    # Crisp before/after on the well-posed subset: rows the ledger closed on a
    # LEVEL (TP/SL). For those, "did the other level touch first" is exact.
    level_rows = [p for p in picks if p["ledger_outcome"] in ("TP", "SL")]
    level_matrix: Counter = Counter((p["ledger_outcome"], p["replay_outcome"]) for p in level_rows)
    tp_booked_sl_first = [p for p in level_rows
                          if p["ledger_outcome"] == "TP" and p["replay_outcome"] == "SL"]
    sl_booked_tp_first = [p for p in level_rows
                          if p["ledger_outcome"] == "SL" and p["replay_outcome"] == "TP"]

    intrabar_rows = [p for p in picks if p["intrabar_pnl"] is not None]
    intrabar_agree = sum(
        1 for p in intrabar_rows
        if (p["intrabar_pnl"] > 0) == (p["replay_pnl"] > 0))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "bars_dir": bars_dir,
        "paper_only": True,
        "orders_placed": 0,
        "db_writes": 0,
        "pick_set_rule": (
            "ejaguiar1_stocks.trading_picks, bar-covered symbols, entry/stop/target/"
            "pnl present, window (created_at, closed_at] fully covered by the finest "
            "cached bar series (contiguous, no hole > 1.5 bars)"
        ),
        "pick_set_source": "ejaguiar1_stocks.trading_picks (DB; no saved pick-set file exists)",
        "n_ledger_rows_considered": len(rows),
        "uncovered": dict(uncovered),
        "n_replayed": n,
        "bars_interval_mix": dict(Counter(p["bars_interval"] for p in picks)),
        "symbols": dict(Counter(p["symbol"] for p in picks)),
        "ledger_outcomes": dict(Counter(p["ledger_outcome"] for p in picks)),
        "ledger_reasons": dict(Counter((p["ledger_reason"] or "NONE") for p in picks).most_common(8)),
        "ledger_total_pnl": ledger_sum,
        "replay_total_pnl": replay_sum,
        "replay_minus_ledger": round(replay_sum - ledger_sum, 6),
        "mean_per_pick_ledger": round(ledger_sum / n, 6) if n else None,
        "mean_per_pick_replay": round(replay_sum / n, 6) if n else None,
        "agreement": {"n": n, "agree": agree,
                      "agreement_pct": round(agree / n * 100.0, 2) if n else None,
                      "categories": dict(cats)},
        "winners_to_losses": {"count": len(flips),
                              "pnl_delta": round(sum(p["replay_pnl"] - p["ledger_pnl"] for p in flips), 4),
                              "list": [{k: p[k] for k in ("symbol", "strategy", "direction",
                                                         "closed_at", "ledger_pnl", "replay_pnl",
                                                         "ledger_reason", "replay_outcome")}
                                       for p in flips]},
        "losses_to_winners": {"count": len(reverse),
                              "pnl_delta": round(sum(p["replay_pnl"] - p["ledger_pnl"] for p in reverse), 4)},
        "level_exits_only": {
            "n": len(level_rows),
            "ledger_total_pnl": round(sum(p["ledger_pnl"] for p in level_rows), 4),
            "replay_total_pnl": round(sum(p["replay_pnl"] for p in level_rows), 4),
            "matrix": {f"ledger_{a}_replay_{b}": c for (a, b), c in sorted(level_matrix.items())},
            "tp_booked_but_sl_first": len(tp_booked_sl_first),
            "sl_booked_but_tp_first": len(sl_booked_tp_first),
        },
        "closed_date_top": dict(Counter(p["closed_at"][:10] for p in picks).most_common(3)),
        "same_bar_both": same_bar,
        "wrong_side_levels": sum(1 for p in picks if p["ignored_levels"]),
        "db_intrabar": {
            "rows_with_intrabar_pnl": len(intrabar_rows),
            "intrabar_sign_agrees_with_replay": intrabar_agree,
            "intrabar_ambiguous": sum(1 for p in picks if p["intrabar_ambiguous"]),
            "intrabar_status": dict(Counter(str(p["intrabar_status"]) for p in picks)),
            "tp_fill_method": dict(Counter(str(p["tp_fill_method"]) for p in picks)),
            "ledger_pnl_equals_intrabar_pnl": sum(
                1 for p in intrabar_rows if p["intrabar_pnl"] == p["ledger_pnl"]),
            "db_intrabar_winners_to_losses": sum(
                1 for p in intrabar_rows if p["ledger_pnl"] > 0 and p["intrabar_pnl"] <= 0),
            "db_intrabar_losses_to_winners": sum(
                1 for p in intrabar_rows if p["ledger_pnl"] <= 0 and p["intrabar_pnl"] > 0),
            "db_intrabar_total_pnl": round(sum(p["intrabar_pnl"] for p in intrabar_rows), 4),
            "ledger_total_pnl_on_same_rows": round(sum(p["ledger_pnl"] for p in intrabar_rows), 4),
        },
        "per_strategy_offenders": offenders,
    }


# --------------------------------------------------------------------------- #
# Selftest (embedded fixtures, no market data, no DB)
# --------------------------------------------------------------------------- #
def _bar(o: float, h: float, l: float, c: float, ts: int = 0) -> Dict[str, Any]:
    return {"ts": datetime(2026, 1, 1, tzinfo=timezone.utc), "open": o, "high": h,
            "low": l, "close": c}


SELFTEST_BARS = [
    _bar(100.0, 101.0, 99.0, 100.5),
    _bar(100.5, 102.0, 100.0, 101.5),   # touches SL 102 AND TP 100 in the same bar
    _bar(101.5, 101.8, 99.5, 100.0),
]


def selftest() -> int:
    failures: List[str] = []

    def expect(label: str, got: Any, want: Any) -> None:
        ok = got == want
        if not ok:
            failures.append(f"{label}: got {got!r} want {want!r}")
        print(f"  {'ok  ' if ok else 'FAIL'} {label}: {got!r}")

    both_bar = [_bar(100.0, 102.0, 98.0, 100.0)]  # one bar spans stop AND target

    print("selftest: LONG same-bar tie-break is pessimistic (SL wins)")
    res = resolve(100.0, 99.0, 101.0, "LONG", both_bar)
    expect("outcome", res["outcome"], "SL")
    expect("same_bar_both", res["same_bar_both"], True)
    expect("pnl", res["pnl_pct"], -1.0)

    print("selftest: SHORT same-bar tie-break is pessimistic (SL wins)")
    res = resolve(100.0, 101.0, 99.0, "SHORT", both_bar)
    expect("outcome", res["outcome"], "SL")
    expect("same_bar_both", res["same_bar_both"], True)
    expect("pnl", res["pnl_pct"], -1.0)

    print("selftest: TP only when the stop is not touched")
    res = resolve(100.0, 103.0, 99.5, "SHORT", SELFTEST_BARS)
    expect("outcome", res["outcome"], "TP")
    expect("pnl", res["pnl_pct"], 0.5)

    print("selftest: bar order decides first touch (TP in bar 1, SL in bar 2)")
    bars = [_bar(100.0, 101.0, 99.5, 100.0), _bar(100.0, 100.2, 98.0, 98.5)]
    res = resolve(100.0, 98.0, 101.0, "LONG", bars)
    expect("outcome", res["outcome"], "TP")
    expect("bars_used", res["bars_used"], 1)

    print("selftest: a LONG gap through the stop fills at the open (worse than the stop)")
    gap = [_bar(100.0, 100.5, 99.5, 100.0), _bar(97.0, 97.5, 96.0, 96.5)]
    res = resolve(100.0, 98.0, 110.0, "LONG", gap)
    expect("outcome", res["outcome"], "SL")
    expect("exit", res["exit"], 97.0)
    expect("gapped", res["gapped"], True)
    expect("pnl", res["pnl_pct"], -3.0)

    print("selftest: a SHORT gap through the stop fills at the open")
    gap = [_bar(100.0, 100.5, 99.5, 100.0), _bar(103.0, 104.0, 102.5, 103.5)]
    res = resolve(100.0, 102.0, 90.0, "SHORT", gap)
    expect("outcome", res["outcome"], "SL")
    expect("exit", res["exit"], 103.0)
    expect("pnl", res["pnl_pct"], -3.0)

    print("selftest: levels on the wrong side of the entry are ignored, never touched")
    res = resolve(100.0, 105.0, 95.0, "LONG", SELFTEST_BARS)  # stop above, target below
    expect("outcome", res["outcome"], "TIME")
    expect("ignored", sorted(res["ignored_levels"]), ["stop", "target"])

    print("selftest: TIME exit at the last close")
    res = resolve(100.0, 110.0, 50.0, "LONG", SELFTEST_BARS)
    expect("outcome", res["outcome"], "TIME")
    expect("exit", res["exit"], 100.0)
    expect("pnl", res["pnl_pct"], 0.0)

    print("selftest: SHORT PnL sign is inverted")
    bars = [_bar(100.0, 100.0, 89.0, 90.0)]
    res = resolve(100.0, 110.0, 90.0, "SHORT", bars)
    expect("outcome", res["outcome"], "TP")
    expect("pnl", res["pnl_pct"], 10.0)

    print("selftest: no bars is NO_BARS, never a fake outcome")
    res = resolve(100.0, 90.0, 110.0, "LONG", [])
    expect("outcome", res["outcome"], "NO_BARS")
    expect("pnl", res["pnl_pct"], None)

    print("selftest: a bad entry is NO_ENTRY, not a crash")
    res = resolve(0.0, 90.0, 110.0, "LONG", SELFTEST_BARS)
    expect("outcome", res["outcome"], "NO_ENTRY")

    print("selftest: symbol mapping")
    expect("BTCUSDT", bar_stem("BTCUSDT"), "BTC_USD")
    expect("SPY", bar_stem("SPY"), "SPY")

    print("selftest: coverage rejects a window the bars do not span")
    bars, interval = choose_bars(DEFAULT_BARS_DIR, "SPY",
                                 datetime(2030, 1, 1, tzinfo=timezone.utc),
                                 datetime(2030, 1, 2, tzinfo=timezone.utc))
    expect("no coverage", (bars, interval), ([], "none"))

    if failures:
        print(f"SELFTEST FAILED ({len(failures)} assertions)")
        return 1
    print("SELFTEST PASSED: SL-first tie-break, gap fills, wrong-side levels, "
          "time exit, direction signs, coverage guard")
    return 0


# --------------------------------------------------------------------------- #
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pessimistic intrabar SL-first resolver and read-only ledger replay.")
    parser.add_argument("--selftest", action="store_true", help="run the embedded fixtures")
    parser.add_argument("--replay", action="store_true",
                        help="rebuild the bar-covered pick set and compare ledger vs replay")
    parser.add_argument("--bars-dir", default=DEFAULT_BARS_DIR, help="cached OHLC CSV directory")
    parser.add_argument("--json-out", help="write the replay JSON to this path")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.replay:
        result = replay(bars_dir=args.bars_dir)
        text = json.dumps(result, indent=1, default=str)
        if args.json_out:
            with open(args.json_out, "w", encoding="utf-8") as handle:
                handle.write(text)
        print(text)
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
