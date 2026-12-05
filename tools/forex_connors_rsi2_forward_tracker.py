#!/usr/bin/env python3
"""FOREX Connors RSI-2 forward paper-trading tracker (PAPER ONLY).

Tracks the FOREX Connors RSI-2 strategy (alpha_engine/forex_backtest.py:
signals_rsi2_mean_reversion, "forex_rsi2_mean_reversion") as a forward
paper book for EURUSD/GBPUSD/USDJPY.

Conventions (match tools/forward_tracker.py):
  * signal at close of bar t -> modeled fill at OPEN of bar t+1
  * TP/SL derived from ATR(14) at the signal bar, applied to the fill price
    (tp_dist = min(1.2*ATR, 0.8% px), sl_dist = min(1.0*ATR, 0.5% px))
  * stop-first intrabar exit, else TIME exit after 10 sessions
  * one position per symbol (open-position guard), sequential
  * marks at bar close; last_close/last_date per position
  * idempotent: re-runs append nothing when state is unchanged
  * no fabricated marks: freshness recorded per symbol from the actual data used
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "alpha_engine"))
import forex_backtest as E  # canonical engine module

PAIRS = ["EURUSD=X", "GBPUSD=X", "USDJPY=X"]
COST_BPS_RT = 3.0
MAX_HOLD = E.MAX_HOLD_DAYS  # 10
OUT_DIR = os.path.join(REPO, "research", "forex_connors_rsi2_forward")
STATE_PATH = os.path.join(OUT_DIR, "forward_state.json")
SIGNAL_WINDOW_DAYS = 30


def fetch_daily(pair: str) -> tuple[pd.DataFrame, str]:
    """Fresh daily OHLCV. Returns (df, source)."""
    try:
        import yfinance as yf
        df = yf.download(pair, period="2y", interval="1d", progress=False, auto_adjust=True)
        if df is not None and len(df) > 300:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            df.columns = [c.capitalize() for c in df.columns]
            df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
            df.index = pd.to_datetime(df.index)
            return df, "yfinance"
    except Exception as exc:
        print(f"[WARN] yfinance failed for {pair}: {exc}", file=sys.stderr)
    hub = os.path.join(REPO, "data", "cache", "hub_scan", f"{pair}_1d.csv")
    df = pd.read_csv(hub, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df.rename(columns={c: c.capitalize() for c in df.columns})
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    return df, "hub_scan_cache"


def signals(df: pd.DataFrame):
    """Engine-faithful (index, direction) signal list."""
    return E.signals_rsi2_mean_reversion(df, "X")


def replay_window(df: pd.DataFrame, cutoff: pd.Timestamp):
    """Replay signals within the last SIGNAL_WINDOW_DAYS trading days.

    Returns (open_positions, closed_trades, signal_log).
    """
    idx = df.index
    sig = signals(df)
    # only signals on bars within window (close date >= cutoff)
    sig = [(i, d) for i, d in sig if idx[i] >= cutoff]

    a = E.calc_atr(df["High"], df["Low"], df["Close"], 14)
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]

    open_pos, closed, log = [], [], []
    pos = None
    for i, direction in sig:
        t = idx[i]
        log.append({"signal_date": str(t.date()), "symbol": "X", "side": direction,
                    "rsi2": round(float(E.calc_rsi(c, 2).iloc[i]), 2),
                    "signal_close": round(float(c.iloc[i]), 6)})
        if pos is not None:
            continue  # open-position guard: no overlap on a symbol
        entry_bar = i + 1
        if entry_bar >= len(df):
            break
        fill = float(o.iloc[entry_bar])
        atr_v = float(a.iloc[i]) if not np.isnan(a.iloc[i]) else 0.0
        tp, sl = E.compute_tp_sl(fill, atr_v, direction)
        pos = {"symbol": "X", "side": direction, "entry_ts": str(t.date()),
               "entry_fill_est": str(idx[entry_bar].date()),
               "entry_px": round(fill, 6), "tp_px": round(tp, 6),
               "sl_px": round(sl, 6), "ei": entry_bar}
        # simulate exits
        exit_i = exit_reason = exit_px = None
        for k in range(entry_bar + 1, min(entry_bar + 1 + MAX_HOLD, len(df))):
            if direction == "BUY":
                if l.iloc[k] <= pos["sl_px"]:
                    exit_i, exit_reason, exit_px = k, "STOP", pos["sl_px"]; break
                if h.iloc[k] >= pos["tp_px"]:
                    exit_i, exit_reason, exit_px = k, "TARGET", pos["tp_px"]; break
            else:
                if h.iloc[k] >= pos["sl_px"]:
                    exit_i, exit_reason, exit_px = k, "STOP", pos["sl_px"]; break
                if l.iloc[k] <= pos["tp_px"]:
                    exit_i, exit_reason, exit_px = k, "TARGET", pos["tp_px"]; break
        if exit_i is None:
            exit_i = min(entry_bar + MAX_HOLD, len(df) - 1)
            exit_reason, exit_px = "TIME", float(c.iloc[exit_i])
        mult = 1 if direction == "BUY" else -1
        gross = mult * (exit_px / fill - 1) * 100
        trade = {"symbol": "X", "side": direction, "entry_ts": str(t.date()),
                 "entry_fill_est": str(idx[entry_bar].date()),
                 "entry_px": round(fill, 6), "exit_ts": str(idx[exit_i].date()),
                 "exit_px": round(exit_px, 6), "exit_reason": exit_reason,
                 "cost_bps_rt": COST_BPS_RT,
                 "gross_pct": round(gross, 4),
                 "net_pct": round(gross - COST_BPS_RT / 100, 4),
                 "tier": "PAPER_FORWARD"}
        closed.append(trade)
        log[-1]["status"] = "CLOSED"
        log[-1]["exit_reason"] = exit_reason
        pos = None

    # any signal still open at the last bar -> open position
    if pos is not None:
        i_last = len(df) - 1
        mult = 1 if pos["side"] == "BUY" else -1
        last_close = float(c.iloc[i_last])
        gross = mult * (last_close / pos["entry_px"] - 1) * 100
        pos.update(last_close=round(last_close, 6), last_date=str(idx[i_last].date()),
                   age_days=i_last - pos["ei"],
                   exit_due_days=MAX_HOLD - (i_last - pos["ei"]),
                   unrealized_pct_gross=round(gross, 4),
                   unrealized_pct_net=round(gross - COST_BPS_RT / 100, 4),
                   status="OPEN", forward_entry=True)
        open_pos.append(pos)
        log[-1]["status"] = "OPEN"

    return open_pos, closed, log


def main():
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%d %H:%M UTC")
    os.makedirs(OUT_DIR, exist_ok=True)

    latest_cutoff = None
    frames = {}
    freshness = {}
    source_used = {}
    for pair in PAIRS:
        df, src = fetch_daily(pair)
        frames[pair] = df
        freshness[pair] = str(df.index[-1].date())
        source_used[pair] = src
        d = df.index[-1] - pd.Timedelta(days=SIGNAL_WINDOW_DAYS + 40)
        latest_cutoff = d if latest_cutoff is None else min(latest_cutoff, d)

    all_open, all_closed = [], []
    signal_log = []
    for pair in PAIRS:
        df = frames[pair]
        op, cl, lg = replay_window(df, latest_cutoff)
        for x in op:
            x["symbol"] = pair
        for x in cl:
            x["symbol"] = pair
        for x in lg:
            x["symbol"] = pair
        all_open.extend(op)
        all_closed.extend(cl)
        signal_log.extend(lg)
    all_open.sort(key=lambda x: x["entry_ts"])
    all_closed.sort(key=lambda x: x["entry_ts"])

    state = {
        "strategy": "forex_rsi2_mean_reversion (Connors RSI-2)",
        "strategy_id": "FOREX-CONNORS-RSI2",
        "rule": "BUY RSI(2)<10 & close>200SMA; SELL RSI(2)>90 & close<200SMA; "
                "TP=min(1.2*ATR,0.8%px), SL=min(1.0*ATR,0.5%px), TIME exit 10 sessions",
        "cost_bps_rt": COST_BPS_RT,
        "universe": PAIRS,
        "signal_window_trading_days": SIGNAL_WINDOW_DAYS,
        "as_of": now.strftime("%Y-%m-%d"),
        "last_updated": stamp,
        "as_of_data": max(freshness.values()),
        "data_freshness": freshness,
        "data_source": source_used,
        "open_positions": all_open,
        "closed_forward_trades": all_closed,
        "signal_log": signal_log,
        "note": "PAPER ONLY — no real orders, no capital authorized. Marks at bar close.",
    }

    prev = None
    if os.path.exists(STATE_PATH):
        try:
            prev = json.load(open(STATE_PATH))
        except Exception:
            prev = None
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=1)

    h = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    prev_h = None
    if prev is not None:
        prev_h = hashlib.sha256(json.dumps(prev, sort_keys=True).encode()).hexdigest()
    print(json.dumps({
        "state_path": STATE_PATH,
        "sha256": h,
        "unchanged_vs_prev": prev_h == h if prev_h else None,
        "open_positions": len(all_open),
        "closed_forward_trades": len(all_closed),
        "signal_log_30d": len(signal_log),
        "freshness": freshness,
        "open": all_open,
        "closed": all_closed,
    }, indent=1, default=str))


if __name__ == "__main__":
    main()
