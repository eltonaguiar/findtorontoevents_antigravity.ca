#!/usr/bin/env python3
"""pod_b_forward_paper.py - Pod B 90-day forward PAPER tracker.

PAPER ONLY. No orders, no DB writes, no scanners, trainers, bots or servers.

Pre-registration: updates/2026-12-03-pod-b-forward-paper-design.md
State:            updates/papertrade/pod_b_forward_paper_state.json
Prior evidence:   updates/2026-12-03-pod-b-rerun.md (PASS, narrow)

What one run does
-----------------
1. Loads the state file (creates an empty state when absent).
2. Reads the latest snapshot's picks.active + picks.active_raw (bounded, one row
   at a time) and finds SHORT crypto picks excluding `luxalgo_confluence`, with
   entry/stop/target present.
3. Opens paper positions, idempotent by pick key
   (symbol, direction, timestamp, source_system, strategy) - a pick seen twice is
   never opened twice.
4. Marks every open position with free daily yfinance bars (timeout 15 s):
   entry = the pick's entry_price else the next bar open; SL/TP from the pick;
   resolution delegated to trading_scan/intrabar_sl_first.py `resolve()`
   (pessimistic same-bar tie-break: stop first). Only bars strictly after the
   pick timestamp are used (no lookahead).
5. Closes a position on SL / TP / the time horizon (the pick's own horizon if
   present, else INTRADAY 2 / SWING 10 / POSITION 20 bars, else 20).
   A fetch failure is UNMEASURED: the position stays open and is retried.
6. Writes the state file ATOMICALLY (temp file + os.replace) - never with
   --dry-run.
7. Prints a summary: open / closed, WR, PF, mean, Wilson, bootstrap CI
   (2,000 resamples, seed 42), thirds, BTC buy-and-hold excess benchmark, and
   the pre-registered gate + kill verdicts.

Costs: 0.2% round trip base, 0.4% stress. Gates and kill criteria are fixed in
the design document - this script only evaluates them.

Usage
-----
    python3 trading_scan/pod_b_forward_paper.py --selftest
    python3 trading_scan/pod_b_forward_paper.py --dry-run
    python3 trading_scan/pod_b_forward_paper.py
    python3 trading_scan/pod_b_forward_paper.py --snapshot /tmp/snap.json
    python3 trading_scan/pod_b_forward_paper.py --snapshot-git subq/ml-scan-2026-12-03:audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_class_scan as acs  # noqa: E402
import crypto_scan as cs  # noqa: E402
import intrabar_sl_first as ib  # noqa: E402  - the SL-first resolver (not duplicated)

ROOT = os.path.dirname(HERE)
# Tracked copy deleted 2026-12-24; read it from the ref it lives in with
# `--snapshot-git subq/ml-scan-2026-12-03:audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json`
DEFAULT_SNAPSHOT = "audit_dashboard/data/dashboard_data.snapshot-2026-12-03.json"
DEFAULT_STATE = os.path.join("updates", "papertrade", "pod_b_forward_paper_state.json")
EXCLUDED_STRATEGY = "luxalgo_confluence"
BENCHMARK = "BTC-USD"
FETCH_TIMEOUT = 15  # seconds (<= 20 s per the brief)
MAX_ENTRY_GAP_PCT = 25.0  # entry vs first post-pick bar open: beyond -> MISALIGNED_BARS
BOOT_SEED = 42
BOOT_RESAMPLES = 2000
BASE_COST_PCT = 0.2   # round trip, base case
STRESS_COST_PCT = 0.4  # round trip, stress case
STARTING_EQUITY = 100_000.0
RISK_FRACTION = 0.01   # 1% of equity risked per trade
NOTIONAL_CAP = 0.05   # 5% of equity notional cap
QUOTE_SUFFIXES = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD", "PERP")
TIMEFRAME_HORIZON = {"INTRADAY": 2, "SWING": 10, "POSITION": 20}
DEFAULT_HORIZON = 20
STATE_VERSION = 1

# Pre-registered gates (design section 6) and kill criteria (section 7).
GATE_MIN_N = 30
GATE_CI_RESAMPLES = 2000
GATE_CI_SEED = 42
K1_TRADES = 60
K2_TRADES = 60
K2_NET_PNL = -5.0
K3_DAYS = 90
K3_MIN_CLOSED = 30
K4_TRADES = 30
K5_TRADES = 30


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _num(value: Any) -> Optional[float]:
    return acs.as_float(value)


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


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def yf_ticker(symbol: str) -> str:
    """Map a ledger symbol to a Yahoo ticker (USDT pairs are USD pairs)."""
    text = str(symbol or "").upper().strip()
    for quote in QUOTE_SUFFIXES:
        if text.endswith(quote) and len(text) > len(quote):
            return text[: -len(quote)] + "-USD"
    if "-" in text:
        return text
    return text + "-USD" if text else text


def is_luxalgo(row: Dict[str, Any]) -> bool:
    return EXCLUDED_STRATEGY in (str(row.get("strategy", "")), str(row.get("source_system", "")))


# --------------------------------------------------------------------------- #
# Bounded snapshot read (picks.active + picks.active_raw, one row at a time)
# --------------------------------------------------------------------------- #
def iter_array(path: str, key: str, chunk: int = 1 << 20) -> Iterator[Dict[str, Any]]:
    """Yield the dict rows of a top-level-ish JSON array `"<key>": [...]` one at a time.

    Stdlib bounded reader (ijson is not installed): read fixed chunks, find the
    needle, then json.JSONDecoder.raw_decode one object at a time so the 27 MB
    payload is never materialised.
    """
    decoder = json.JSONDecoder()
    needle = '"%s"' % key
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


def read_snapshot(path: str) -> Tuple[List[Dict[str, Any]], str]:
    """Return (SHORT crypto ex-luxalgo OPEN candidates with levels, snapshot stamp)."""
    stamp = ""
    rows: List[Dict[str, Any]] = []
    seen = set()
    counters: Counter = Counter()
    for key in ("active", "active_raw"):
        for raw in iter_array(path, key):
            counters["rows_read"] += 1
            if key == "active" and not stamp:
                stamp = str(raw.get("timestamp") or "")
            if str(raw.get("direction") or "").strip().upper() != "SHORT":
                continue
            counters["short"] += 1
            if not cs.is_crypto(raw):
                continue
            counters["crypto"] += 1
            status = cs.status_of(raw)
            if status != "open":
                counters["not_open"] += 1
                continue
            strategy = str(cs.first(raw, ("strategy", "algorithm", "strategy_name")) or "dashboard")
            system = str(cs.first(raw, ("source_system", "system")) or "dashboard")
            if is_luxalgo({"strategy": strategy, "source_system": system}):
                counters["luxalgo"] += 1
                continue
            symbol = str(raw.get("symbol") or "UNKNOWN").upper()
            entry = _num(raw.get("entry_price"))
            stop = _num(raw.get("stop_loss"))
            target = _num(raw.get("take_profit"))
            if entry is None or entry <= 0 or stop is None or stop <= 0 or target is None or target <= 0:
                counters["no_levels"] += 1
                continue
            stamp_raw = str(cs.timestamp_of(raw) or "")
            pick_stamp = _parse_time(stamp_raw)
            if pick_stamp is None:
                counters["no_timestamp"] += 1
                continue
            pick_key = "|".join((symbol, "SHORT", stamp_raw, system, strategy))
            if pick_key in seen:
                counters["dupes"] += 1
                continue
            seen.add(pick_key)
            horizon, how = pick_horizon(raw)
            rows.append({
                "pick_key": pick_key,
                "symbol": symbol,
                "yf": yf_ticker(symbol),
                "direction": "SHORT",
                "timestamp": stamp_raw,
                "stamp": pick_stamp.isoformat(),
                "source_system": system,
                "strategy": strategy,
                "entry": entry,
                "stop": stop,
                "target": target,
                "timeframe": str(raw.get("trade_timeframe") or ""),
                "horizon": horizon,
                "horizon_how": how,
                "section": key,
            })
    rows.sort(key=lambda r: (r["stamp"], r["pick_key"]))
    return rows, stamp


def pick_horizon(row: Dict[str, Any]) -> Tuple[int, str]:
    """The pick's own horizon when present, else the timeframe map, else 20 bars."""
    for key in ("hold_days", "expected_hold_days", "hold_duration_days"):
        value = _num(row.get(key))
        if value is not None and value > 0:
            return max(1, int(round(value))), "hold_days"
    for key in ("horizon_bars", "max_hold_bars", "bars_held", "hold_bars"):
        value = _num(row.get(key))
        if value is not None and value > 0:
            return max(1, int(round(value))), "bars"
    tf = str(row.get("trade_timeframe") or "").strip().upper()
    if tf in TIMEFRAME_HORIZON:
        return TIMEFRAME_HORIZON[tf], "timeframe:" + tf
    return DEFAULT_HORIZON, "default20"


# --------------------------------------------------------------------------- #
# Market data (free public daily bars; a failure is UNMEASURED)
# --------------------------------------------------------------------------- #
def fetch_bars(ticker: str, start: datetime, end: datetime) -> List[Dict[str, Any]]:
    """Daily OHLC via yfinance as resolver-ready bar dicts. [] on any failure."""
    try:
        import yfinance as yf  # local import: --selftest needs no network stack
        frame = yf.download(ticker, start=start.strftime("%Y-%m-%d"),
                            end=(end + timedelta(days=2)).strftime("%Y-%m-%d"),
                            interval="1d", progress=False, auto_adjust=False, threads=False,
                            timeout=FETCH_TIMEOUT)
    except Exception:  # noqa: BLE001 - a fetch failure is UNMEASURED, never an exception
        return []
    if frame is None or len(frame) == 0:
        return []
    bars: List[Dict[str, Any]] = []
    for stamp, row in frame.iterrows():
        vals = []
        for key in ("Open", "High", "Low", "Close"):
            try:
                v = row[key]
                v = float(v.iloc[0] if hasattr(v, "iloc") else v)
            except (KeyError, TypeError, ValueError, IndexError):
                vals = []
                break
            vals.append(v)
        if len(vals) != 4 or any(math.isnan(x) for x in vals):
            continue
        ts = _parse_time(str(stamp)[:10])
        if ts is None:
            continue
        bars.append({"ts": ts, "open": vals[0], "high": vals[1], "low": vals[2], "close": vals[3]})
    bars.sort(key=lambda b: b["ts"])
    return bars


def mark_position(pos: Dict[str, Any], bars: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Resolve one open position against bars strictly after its pick timestamp.

    Returns {"status": open|closed, ...}. UNMEASURED outcomes keep it open.
    """
    stamp = _parse_time(pos["stamp"])
    after = [b for b in bars if stamp is not None and b["ts"] > stamp]
    if not after:
        return {"status": "open", "mark": "NO_BARS"}
    gap = abs(pos["entry"] - after[0]["open"]) / after[0]["open"] * 100.0 if after[0]["open"] else 0.0
    if gap > MAX_ENTRY_GAP_PCT:
        return {"status": "open", "mark": "MISALIGNED_BARS", "entry_vs_open_pct": round(gap, 4)}
    res = ib.resolve(pos["entry"], pos["stop"], pos["target"], "SHORT", after)
    if res["pnl_pct"] is None:
        return {"status": "open", "mark": res["outcome"]}
    if res["outcome"] == "TIME" and res["bars_used"] < pos["horizon"]:
        return {"status": "open", "mark": "HORIZON_NOT_REACHED"}  # fewer bars than the horizon yet
    return {
        "status": "closed",
        "exit_reason": res["outcome"],  # SL / TP / TIME
        "exit_price": res["exit"],
        "bars_used": res["bars_used"],
        "gross_pnl_pct": res["pnl_pct"],
        "net_pnl_pct": round(res["pnl_pct"] - BASE_COST_PCT, 6),
        "stress_pnl_pct": round(res["pnl_pct"] - STRESS_COST_PCT, 6),
        "same_bar_both": res["same_bar_both"],
        "gapped": res["gapped"],
        "ignored_levels": res["ignored_levels"],
        "exit_bar_date": after[min(res["bars_used"], len(after)) - 1]["ts"].strftime("%Y-%m-%d"),
    }


# --------------------------------------------------------------------------- #
# Sizing (paper only)
# --------------------------------------------------------------------------- #
def size_position(entry: float, stop: float, equity: float) -> Dict[str, float]:
    """Fixed fractional: 1% of equity risked, notional capped at 5% of equity."""
    risk_per_unit = abs(entry - stop)
    if risk_per_unit <= 0 or entry <= 0 or equity <= 0:
        return {"qty": 0.0, "notional": 0.0, "risk": 0.0}
    qty = RISK_FRACTION * equity / risk_per_unit
    qty = min(qty, NOTIONAL_CAP * equity / entry)
    return {"qty": qty, "notional": qty * entry, "risk": qty * risk_per_unit}


# --------------------------------------------------------------------------- #
# Metrics and gates
# --------------------------------------------------------------------------- #
def boot_ci(values: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    return acs.bootstrap_mean_ci(list(values), resamples=BOOT_RESAMPLES, seed=BOOT_SEED)


def thirds(points: Sequence[Tuple[datetime, float]]) -> Dict[str, Any]:
    ordered = sorted(points, key=lambda p: p[0])
    n = len(ordered)
    if n < 3:
        return {"means": [], "positive": 0, "of": 0}
    size = n // 3
    chunks = [ordered[:size], ordered[size:2 * size], ordered[2 * size:]]
    means = [round(sum(v for _, v in c) / len(c), 4) for c in chunks if c]
    return {"means": means, "positive": sum(1 for m in means if m > 0), "of": len(means)}


def wilson_upper_bound(wins: int, n: int, z: float = 1.96) -> Optional[float]:
    if n <= 0:
        return None
    phat = wins / n
    denom = 1.0 + z * z / n
    centre = phat + z * z / (2.0 * n)
    margin = z * math.sqrt((phat * (1.0 - phat) + z * z / (4.0 * n)) / n)
    return min(1.0, (centre + margin) / denom)


def compute_summary(closed: Sequence[Dict[str, Any]], open_n: int,
                    excess: Sequence[float]) -> Dict[str, Any]:
    nets = [c["net_pnl_pct"] for c in closed]
    m = acs.compute_metrics(nets) if nets else {"n": 0}
    lo, hi = boot_ci(nets)
    n = len(nets)
    wins = sum(1 for x in nets if x > 0)
    th = thirds([(_parse_time(c.get("closed_at")) or now_utc(), c["net_pnl_pct"]) for c in closed])
    stress = [c["stress_pnl_pct"] for c in closed]
    s_lo, s_hi = boot_ci(stress)
    ben = acs.compute_metrics(list(excess)) if excess else {"n": 0}
    b_lo, b_hi = boot_ci(excess) if excess else (None, None)
    gates = {
        "G1_n>=30": n >= GATE_MIN_N,
        "G2_wilson>0.50": (m.get("wilson_lo") or 0) > 0.50,
        "G3_boot_excludes_0": lo is not None and lo > 0,
        "G4_thirds>=2/3": th["of"] >= 2 and th["positive"] >= 2,
        "G5_btc_excess_ci>0": b_lo is not None and b_lo > 0,
    }
    wilson_hi = wilson_upper_bound(wins, n)
    kills = {
        "K1_60t_wilson_upper<0.50": n >= K1_TRADES and wilson_hi is not None and wilson_hi < 0.50,
        "K2_60t_net_pnl<-5%": n >= K2_TRADES and sum(nets) < K2_NET_PNL,
        "K4_30t_mean<0_and_boot_upper<0": n >= K4_TRADES and (m.get("avg") or 0) < 0
                                          and (hi is not None and hi < 0),
        "K5_30t_stress_upper<0": n >= K5_TRADES and (sum(stress) / n) < 0
                                  and (s_hi is not None and s_hi < 0),
    }
    verdict = ("PASS" if all(gates.values()) else
               ("INSUFFICIENT_N" if n < GATE_MIN_N else "FAIL"))
    return {
        "open": open_n,
        "closed": n,
        "wins": wins,
        "losses": n - wins,
        "wr": (wins / n) if n else None,
        "pf": m.get("pf"),
        "mean_net": m.get("avg"),
        "median_net": m.get("median"),
        "wilson_lo": m.get("wilson_lo"),
        "wilson_hi": wilson_hi,
        "boot_ci": [lo, hi],
        "thirds": th,
        "stress_mean": (sum(stress) / n) if n else None,
        "stress_boot_ci": [s_lo, s_hi],
        "gross_mean": (sum(c["gross_pnl_pct"] for c in closed) / n) if n else None,
        "btc_excess": {"n": ben.get("n", 0), "mean": ben.get("avg"),
                       "boot_ci": [b_lo, b_hi]},
        "gates": gates,
        "kills": kills,
        "kill": any(kills.values()),
        "verdict": verdict,
    }


# --------------------------------------------------------------------------- #
# Benchmark leg: BTC buy-and-hold over each trade's holding window
# --------------------------------------------------------------------------- #
def btc_excess(closed: Sequence[Dict[str, Any]], btc_bars: Sequence[Dict[str, Any]]) -> List[float]:
    if not btc_bars:
        return []
    dates = [b["ts"] for b in btc_bars]
    out: List[float] = []
    for c in closed:
        stamp = _parse_time(c.get("stamp"))
        if stamp is None:
            continue
        start_idx = next((i for i, d in enumerate(dates) if d > stamp), None)
        if start_idx is None:
            continue
        end_idx = min(start_idx + int(c.get("bars_used") or 1) - 1, len(btc_bars) - 1)
        base = btc_bars[start_idx]["open"]
        if base <= 0:
            continue
        btc_ret = (btc_bars[end_idx]["close"] - base) / base * 100.0
        out.append(c["net_pnl_pct"] - btc_ret)
    return out


# --------------------------------------------------------------------------- #
# State
# --------------------------------------------------------------------------- #
def empty_state() -> Dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "created_at": now_utc().isoformat(),
        "updated_at": None,
        "starting_equity": STARTING_EQUITY,
        "equity": STARTING_EQUITY,
        "realized_pnl_units": 0.0,
        "costs": {"base_round_trip_pct": BASE_COST_PCT, "stress_round_trip_pct": STRESS_COST_PCT},
        "sizing": {"risk_fraction": RISK_FRACTION, "notional_cap": NOTIONAL_CAP},
        "snapshots_seen": [],
        "positions": {},
        "runs": [],
        "runs_without_write": 0,
    }


def load_state(path: str) -> Dict[str, Any]:
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.exists(full):
        return empty_state()
    with open(full, "r", encoding="utf-8") as handle:
        state = json.load(handle)
    for key, value in empty_state().items():
        state.setdefault(key, value)
    return state


def write_state_atomic(state: Dict[str, Any], path: str) -> str:
    """Write JSON atomically: temp file in the same dir, fsync, os.replace."""
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    folder = os.path.dirname(full)
    os.makedirs(folder, exist_ok=True)
    body = json.dumps(state, indent=2, sort_keys=True, default=str) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".pod_b_fwd_", suffix=".json.tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, full)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return full


# --------------------------------------------------------------------------- #
# One run
# --------------------------------------------------------------------------- #
def run(state: Dict[str, Any], candidates: Sequence[Dict[str, Any]], snapshot_label: str,
        fetcher: Callable[[str, datetime, datetime], List[Dict[str, Any]]],
        now: Optional[datetime] = None) -> Dict[str, Any]:
    """Open new positions, mark open ones, return the updated state (mutated copy)."""
    now = now or now_utc()
    positions: Dict[str, Dict[str, Any]] = state["positions"]

    # (a) idempotent opens
    opened = 0
    for cand in candidates:
        if cand["pick_key"] in positions:
            continue
        sizing = size_position(cand["entry"], cand["stop"], float(state["equity"]))
        positions[cand["pick_key"]] = {
            "pick_key": cand["pick_key"],
            "symbol": cand["symbol"],
            "yf": cand["yf"],
            "direction": "SHORT",
            "strategy": cand["strategy"],
            "source_system": cand["source_system"],
            "timestamp": cand["timestamp"],
            "stamp": cand["stamp"],
            "entry": cand["entry"],
            "stop": cand["stop"],
            "target": cand["target"],
            "timeframe": cand["timeframe"],
            "horizon": cand["horizon"],
            "horizon_how": cand["horizon_how"],
            "qty": sizing["qty"],
            "notional": sizing["notional"],
            "risk": sizing["risk"],
            "status": "open",
            "opened_at": now.isoformat(),
            "opened_by_snapshot": snapshot_label,
            "marks": [],
            "closed_at": None,
            "exit_reason": None,
            "exit_price": None,
            "bars_used": None,
            "gross_pnl_pct": None,
            "net_pnl_pct": None,
            "stress_pnl_pct": None,
        }
        opened += 1

    # (b) mark open positions with real bars
    open_pos = [p for p in positions.values() if p["status"] == "open"]
    cache: Dict[str, List[Dict[str, Any]]] = {}
    closed_now = 0
    marks: Counter = Counter()
    for pos in open_pos:
        ticker = pos["yf"]
        if ticker not in cache:
            stamp = _parse_time(pos["stamp"]) or now
            cache[ticker] = fetcher(ticker, stamp - timedelta(days=2), now + timedelta(days=1))
        res = mark_position(pos, cache[ticker])
        pos["marks"].append({"at": now.isoformat(), "mark": res.get("mark") or res.get("exit_reason")})
        pos["marks"] = pos["marks"][-20:]
        if res["status"] != "closed":
            marks[res.get("mark") or "OPEN"] += 1
            continue
        pos.update({k: v for k, v in res.items() if k != "status"})
        pos["status"] = "closed"
        pos["closed_at"] = now.isoformat()
        pnl_units = pos["notional"] * pos["net_pnl_pct"] / 100.0
        pos["pnl_units"] = round(pnl_units, 6)
        state["realized_pnl_units"] = round(float(state["realized_pnl_units"]) + pnl_units, 6)
        state["equity"] = round(float(state["starting_equity"]) + float(state["realized_pnl_units"]), 6)
        closed_now += 1
        marks["CLOSED_" + str(pos["exit_reason"])] += 1

    # (c) benchmark bars over the closed positions' windows
    closed = [p for p in positions.values() if p["status"] == "closed"]
    excess: List[float] = []
    if closed:
        first = min(_parse_time(p["stamp"]) or now for p in closed) - timedelta(days=2)
        btc = fetcher(BENCHMARK, first, now + timedelta(days=1))
        excess = btc_excess(closed, btc)

    summary = compute_summary(closed, sum(1 for p in positions.values() if p["status"] == "open"), excess)
    summary.update({
        "opened_now": opened,
        "closed_now": closed_now,
        "marks": dict(marks),
        "equity": state["equity"],
        "realized_pnl_units": state["realized_pnl_units"],
    })
    state["updated_at"] = now.isoformat()
    if snapshot_label not in state["snapshots_seen"]:
        state["snapshots_seen"].append(snapshot_label)
    state["runs"].append({"at": now.isoformat(), "snapshot": snapshot_label,
                          "opened": opened, "closed": closed_now, "summary": summary})
    state["runs"] = state["runs"][-200:]
    return state, summary


# --------------------------------------------------------------------------- #
# Formatting
# --------------------------------------------------------------------------- #
def _f(value: Any, digits: int = 3) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def render(summary: Dict[str, Any]) -> str:
    th = summary["thirds"]
    ci = summary["boot_ci"]
    lines = [
        "Pod B forward paper (PAPER ONLY - no orders)",
        f"  positions : open {summary['open']}  closed {summary['closed']} "
        f"(opened this run {summary['opened_now']}, closed this run {summary['closed_now']})",
        f"  WR        : {_f(summary['wr'])}  ({summary['wins']} W / {summary['losses']} L)   "
        f"PF {_f(summary['pf'])}",
        f"  net mean  : {_f(summary['mean_net'])}%  median {_f(summary['median_net'])}%  "
        f"(gross {_f(summary['gross_mean'])}%, base cost {BASE_COST_PCT}%)",
        f"  Wilson    : lo {_f(summary['wilson_lo'])}  hi {_f(summary['wilson_hi'])}",
        f"  boot CI   : [{_f(ci[0])}, {_f(ci[1])}]  (2000 resamples, seed 42)",
        f"  thirds    : {th['positive']}/{th['of']} positive  means {th['means']}",
        f"  stress    : mean {_f(summary['stress_mean'])}%  CI "
        f"[{_f(summary['stress_boot_ci'][0])}, {_f(summary['stress_boot_ci'][1])}]  "
        f"({STRESS_COST_PCT}% round trip)",
        f"  BTC excess: n {summary['btc_excess']['n']}  mean {_f(summary['btc_excess']['mean'])}  "
        f"CI [{_f(summary['btc_excess']['boot_ci'][0])}, {_f(summary['btc_excess']['boot_ci'][1])}]",
        f"  equity    : {_f(summary['equity'], 2)}  realized {_f(summary['realized_pnl_units'], 2)}",
        f"  gates     : " + "  ".join(f"{k}={'PASS' if v else 'fail'}" for k, v in summary["gates"].items()),
        f"  kills     : " + ("  ".join(k for k, v in summary["kills"].items() if v) or "none triggered"),
        f"  verdict   : {summary['verdict']}"
        + ("  KILL" if summary.get("kill") else ""),
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Selftest (embedded fixture, no market data, no network)
# --------------------------------------------------------------------------- #
def _fixture_candidates() -> List[Dict[str, Any]]:
    base = datetime(2026, 1, 2, tzinfo=timezone.utc)
    rows = []
    for i in range(5):
        rows.append({
            "pick_key": f"SYM{i}|SHORT|2026-01-02T00:00:00+00:00|src|strat",
            "symbol": f"SYM{i}USDT", "yf": f"SYM{i}-USD", "direction": "SHORT",
            "timestamp": "2026-01-02T00:00:00+00:00",
            "stamp": (base + timedelta(hours=i)).isoformat(),
            "source_system": "src", "strategy": "strat",
            "entry": 100.0, "stop": 102.0, "target": 96.0, "timeframe": "SWING",
            "horizon": 3, "horizon_how": "timeframe:SWING", "section": "active_raw",
        })
    return rows


def _fixture_fetcher(ticker: str, start: datetime, end: datetime) -> List[Dict[str, Any]]:
    day = datetime(2026, 1, 3, tzinfo=timezone.utc)
    if ticker == BENCHMARK:
        return [{"ts": day + timedelta(days=i), "open": 50.0, "high": 51.0, "low": 49.0,
                 "close": 50.0 + i} for i in range(10)]
    # bar 1: both the stop (high 103 >= 102) and the target (low 95 <= 96) touch -> SL first.
    return [
        {"ts": day, "open": 100.0, "high": 103.0, "low": 95.0, "close": 100.0},
        {"ts": day + timedelta(days=1), "open": 101.0, "high": 101.5, "low": 99.0, "close": 100.0},
        {"ts": day + timedelta(days=2), "open": 100.0, "high": 100.5, "low": 98.0, "close": 99.0},
    ]


def selftest() -> int:
    failures: List[str] = []

    def expect(label: str, got: Any, want: Any) -> None:
        ok = got == want
        if not ok:
            failures.append(f"{label}: got {got!r} want {want!r}")
        print(f"  {'ok  ' if ok else 'FAIL'} {label}: {got!r}")

    print("selftest: opens are idempotent (a pick seen twice is opened once)")
    state = empty_state()
    cands = _fixture_candidates()
    state, s1 = run(state, cands, "fixture", _fixture_fetcher, now=datetime(2026, 1, 10, tzinfo=timezone.utc))
    expect("opened first run", s1["opened_now"], 5)
    state, s2 = run(state, cands, "fixture", _fixture_fetcher, now=datetime(2026, 1, 11, tzinfo=timezone.utc))
    expect("opened second run (same picks)", s2["opened_now"], 0)
    expect("positions total", len(state["positions"]), 5)

    print("selftest: pessimistic same-bar SL (both levels inside bar 1 -> stop)")
    first = next(p for p in state["positions"].values())
    expect("exit reason", first["exit_reason"], "SL")
    expect("gross pnl", round(first["gross_pnl_pct"], 4), -2.0)

    print("selftest: cost deduction (net = gross - 0.2, stress = gross - 0.4)")
    expect("net", round(first["net_pnl_pct"], 4), -2.2)
    expect("stress", round(first["stress_pnl_pct"], 4), -2.4)

    print("selftest: sizing (1% risk, 5% notional cap)")
    # A 2% stop: 1% risk would buy 500 units, but 5% of equity only buys 50 -> the cap binds.
    sz = size_position(entry=100.0, stop=102.0, equity=100_000.0)
    expect("notional cap binds qty", round(sz["qty"], 4), 50.0)
    expect("notional is capped", round(sz["notional"], 4), 5000.0)  # 5% of 100k
    expect("capped risk", round(sz["risk"], 4), 100.0)
    # A 30% stop: 1% risk buys 33.33 units, under the cap -> the risk rule binds.
    wide = size_position(entry=100.0, stop=130.0, equity=100_000.0)
    expect("risk rule binds qty", round(wide["qty"], 4), round(1000.0 / 30.0, 4))
    expect("risk rule binds risk", round(wide["risk"], 4), 1000.0)

    print("selftest: gate computation")
    good = [{"net_pnl_pct": 1.0, "stress_pnl_pct": 0.8, "gross_pnl_pct": 1.2, "bars_used": 1,
             "closed_at": f"2026-02-{i + 1:02d}T00:00:00+00:00", "stamp": f"2026-01-{i + 1:02d}T00:00:00+00:00"}
            for i in range(30)]
    g = compute_summary(good, 0, [1.0] * 30)
    expect("G1 n>=30", g["gates"]["G1_n>=30"], True)
    expect("G2 wilson", g["gates"]["G2_wilson>0.50"], True)
    expect("G3 boot", g["gates"]["G3_boot_excludes_0"], True)
    expect("G4 thirds", g["gates"]["G4_thirds>=2/3"], True)
    expect("G5 btc", g["gates"]["G5_btc_excess_ci>0"], True)
    expect("verdict PASS", g["verdict"], "PASS")
    lose = [{"net_pnl_pct": -1.0, "stress_pnl_pct": -1.2, "gross_pnl_pct": -0.8, "bars_used": 1,
             "closed_at": f"2026-02-{i + 1:02d}T00:00:00+00:00", "stamp": f"2026-01-{i + 1:02d}T00:00:00+00:00"}
            for i in range(30)]
    k = compute_summary(lose, 0, [-1.0] * 30)
    expect("K4 triggered", k["kills"]["K4_30t_mean<0_and_boot_upper<0"], True)
    expect("K5 triggered", k["kills"]["K5_30t_stress_upper<0"], True)
    expect("verdict FAIL", k["verdict"], "FAIL")
    expect("kill flag", k["kill"], True)
    small = compute_summary(good[:5], 0, [])
    expect("insufficient n verdict", small["verdict"], "INSUFFICIENT_N")
    k2 = compute_summary([{"net_pnl_pct": -0.2, "stress_pnl_pct": -0.4, "gross_pnl_pct": 0.0,
                           "bars_used": 1, "closed_at": f"2026-02-{i + 1:02d}T00:00:00+00:00",
                           "stamp": f"2026-01-{i + 1:02d}T00:00:00+00:00"} for i in range(60)], 0, [])
    expect("K2 net pnl < -5", k2["kills"]["K2_60t_net_pnl<-5%"], True)

    print("selftest: atomic write round-trips and leaves no temp file")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "nested", "state.json")
        full = write_state_atomic(state, path)
        with open(full, encoding="utf-8") as handle:
            back = json.load(handle)
        expect("positions round-trip", len(back["positions"]), 5)
        expect("no temp files", [f for f in os.listdir(os.path.dirname(full)) if f.endswith(".tmp")], [])

    print("selftest: bounded reader returns active rows in order")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "snap.json")
        payload = {"picks": {"active": [{"symbol": "A", "n": 1}, {"symbol": "B", "n": 2}],
                             "active_raw": [{"symbol": "C", "n": 3}]}}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        expect("rows", [r["symbol"] for r in iter_array(path, "active", chunk=5)], ["A", "B"])

    if failures:
        print(f"SELFTEST FAILED ({len(failures)} assertions)")
        return 1
    print("SELFTEST PASSED")
    return 0


# --------------------------------------------------------------------------- #
# Snapshot resolution
# --------------------------------------------------------------------------- #
def resolve_snapshot(args: argparse.Namespace) -> Tuple[str, str, Optional[str]]:
    """Return (local_path, label, temp_path_to_remove)."""
    if args.snapshot_git:
        ref, _, path = args.snapshot_git.partition(":")
        if not path:
            raise SystemExit("--snapshot-git wants <ref>:<path>")
        fd, tmp = tempfile.mkstemp(prefix="pod_b_snap_", suffix=".json")
        os.close(fd)
        with open(tmp, "wb") as handle:
            proc = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT,
                                  stdout=handle, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            os.unlink(tmp)
            raise SystemExit(f"git show {ref}:{path} failed: {proc.stderr.decode()[:300]}")
        return tmp, f"git:{ref}:{path}", tmp
    path = args.snapshot if os.path.isabs(args.snapshot) else os.path.join(ROOT, args.snapshot)
    if not os.path.exists(path):
        raise SystemExit(f"snapshot not found: {path} (use --snapshot or --snapshot-git)")
    return path, os.path.relpath(path, ROOT), None


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Pod B 90-day forward PAPER tracker")
    parser.add_argument("--selftest", action="store_true", help="embedded fixture, no market data")
    parser.add_argument("--dry-run", action="store_true", help="never write the state file")
    parser.add_argument("--no-fetch", action="store_true", help="open positions only, no bars")
    parser.add_argument("--snapshot", default=DEFAULT_SNAPSHOT, help="snapshot JSON path")
    parser.add_argument("--snapshot-git", help="read the snapshot from a git object <ref>:<path>")
    parser.add_argument("--state", default=DEFAULT_STATE, help="state file path")
    parser.add_argument("--json-out", help="also write the summary JSON here")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()

    snapshot_path, label, tmp = resolve_snapshot(args)
    try:
        candidates, _stamp = read_snapshot(snapshot_path)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    state = load_state(args.state)
    fetcher = (lambda t, s, e: []) if args.no_fetch else fetch_bars
    state, summary = run(state, candidates, label, fetcher)

    if args.dry_run:
        state["runs_without_write"] = int(state.get("runs_without_write", 0)) + 1
        state["runs"] = state["runs"][:-1]  # the run was not persisted
    else:
        write_state_atomic(state, args.state)

    print(render(summary))
    print(f"  snapshot  : {label}  ({len(candidates)} SHORT ex-luxalgo candidates)")
    print(f"  state     : {'NOT written (--dry-run)' if args.dry_run else args.state}")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
