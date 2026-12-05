#!/usr/bin/env python3
"""
FOREX Connors RSI2 paper-trading forward tracker.  PAPER ONLY.

Strategy (Connors RSI2, simplified to the RSI(2) component):
  * Indicator : RSI(period=2) using Wilder's smoothing method
  * Entry     : RSI2 < 5  -> oversold  -> LONG
                RSI2 > 95 -> overbought -> SHORT
  * Exit      : 2 trading days after entry (time-based, no stop/target)
  * Cost      : 0.05 bps per side (0.0005% of price, charged on entry AND exit)
  * Instrument: EURUSD=X daily bars via yfinance

Outputs
  reports/forex_connors_rsi2_ledger.json  -- every closed paper trade + summary
  forward_state.json                      -- state for ongoing forward tracking

Usage
  python3 forex_connors_rsi2_tracker.py --backtest   # rebuild ledger 2020-01-01..2026-12-05
  python3 forex_connors_rsi2_tracker.py --forward    # append newly closed trades
  python3 forex_connors_rsi2_tracker.py              # backtest if no ledger, else forward

PAPER ONLY - no orders, no capital, not investment advice.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
TICKER = "EURUSD=X"
STRATEGY = "connors_rsi2"
ASSET_CLASS = "forex"
BACKTEST_START = "2020-01-01"
BACKTEST_END = "2026-12-05"
RSI_PERIOD = 2
LONG_THRESHOLD = 5.0      # RSI2 < 5  -> long
SHORT_THRESHOLD = 95.0    # RSI2 > 95 -> short
HOLD_DAYS = 2             # trading days
COST_BPS_PER_SIDE = 0.05
COST_FRACTION = COST_BPS_PER_SIDE / 10_000.0   # 0.000005

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(REPO_ROOT, "reports")
LEDGER_PATH = os.path.join(REPORTS_DIR, "forex_connors_rsi2_ledger.json")
STATE_PATH = os.path.join(REPO_ROOT, "forward_state.json")

DISCLAIMER = "PAPER ONLY - no orders, no capital, not investment advice."


# ----------------------------------------------------------------------------
# Indicator
# ----------------------------------------------------------------------------
def wilder_rsi(close: pd.Series, period: int = 2) -> pd.Series:
    """RSI using Wilder's smoothing (EMA with alpha = 1/period)."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.fillna(50.0)
    rsi[(avg_loss == 0) & (avg_gain > 0)] = 100.0
    rsi[(avg_gain == 0) & (avg_loss > 0)] = 0.0
    return rsi


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------
def download_daily(ticker: str, start: str, end: str) -> pd.DataFrame:
    df = yf.download(ticker, start=start, end=end, interval="1d",
                     auto_adjust=False, progress=False, multi_level_index=False)
    if df is None or df.empty:
        raise RuntimeError(f"yfinance returned no data for {ticker}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.title)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["Close"])
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


# ----------------------------------------------------------------------------
# Simulation
# ----------------------------------------------------------------------------
def simulate(df: pd.DataFrame, start_idx: int = 0) -> tuple[list[dict], dict | None]:
    """
    Walk bars from start_idx. Returns (closed_trades, open_position_or_None).

    Rules
      * Signal evaluated on the close of bar i; entry at that close.
      * Exit at the close HOLD_DAYS trading bars later (i + HOLD_DAYS).
      * Cost = COST_FRACTION * price on each side (entry and exit).
      * No new entry while a position is open; a new signal can fire on the
        same bar the previous trade exits (exit processed first).
    """
    close = df["Close"].astype(float)
    rsi2 = wilder_rsi(close, RSI_PERIOD)
    dates = df.index

    trades: list[dict] = []
    pos = None  # dict(side, entry_idx, entry_date, entry_price, entry_rsi2)

    for i in range(start_idx, len(df)):
        price = float(close.iloc[i])
        r = float(rsi2.iloc[i])

        # --- exit first ---
        if pos is not None and (i - pos["entry_idx"]) >= HOLD_DAYS:
            trades.append(_close_trade(pos, i, dates[i], price))
            pos = None

        # --- entry ---
        if pos is None and i >= RSI_PERIOD:
            if r < LONG_THRESHOLD:
                pos = {"side": "long", "entry_idx": i, "entry_date": dates[i],
                       "entry_price": price, "entry_rsi2": r}
            elif r > SHORT_THRESHOLD:
                pos = {"side": "short", "entry_idx": i, "entry_date": dates[i],
                       "entry_price": price, "entry_rsi2": r}

    open_pos = None
    if pos is not None:
        open_pos = {
            "side": pos["side"],
            "entry_date": _d(pos["entry_date"]),
            "entry_price": round(pos["entry_price"], 6),
            "entry_rsi2": round(pos["entry_rsi2"], 4),
            "bars_held": int(len(df) - 1 - pos["entry_idx"]),
            "planned_exit_after_bars": HOLD_DAYS,
        }
    return trades, open_pos


def _close_trade(pos: dict, exit_idx: int, exit_date, exit_price: float) -> dict:
    entry_price = pos["entry_price"]
    side = pos["side"]
    gross = (exit_price - entry_price) if side == "long" else (entry_price - exit_price)
    cost = (entry_price + exit_price) * COST_FRACTION
    net = gross - cost
    notional = entry_price
    return {
        "id": None,  # filled in by caller
        "strategy": STRATEGY,
        "ticker": TICKER,
        "side": side,
        "entry_date": _d(pos["entry_date"]),
        "exit_date": _d(exit_date),
        "bars_held": int(exit_idx - pos["entry_idx"]),
        "entry_price": round(entry_price, 6),
        "exit_price": round(exit_price, 6),
        "entry_rsi2": round(pos["entry_rsi2"], 4),
        "gross_pnl": round(gross, 8),
        "cost": round(cost, 8),
        "net_pnl": round(net, 8),
        "return_pct": round(100.0 * net / notional, 6),
        "mode": "paper",
    }


def _d(ts) -> str:
    return pd.Timestamp(ts).date().isoformat()


# ----------------------------------------------------------------------------
# Summary
# ----------------------------------------------------------------------------
def summarize(trades: list[dict]) -> dict:
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]
    gross_win = sum(t["net_pnl"] for t in wins)
    gross_loss = -sum(t["net_pnl"] for t in losses)
    longs = [t for t in trades if t["side"] == "long"]
    shorts = [t for t in trades if t["side"] == "short"]
    equity, peak, max_dd = 0.0, 0.0, 0.0
    for t in trades:
        equity += t["net_pnl"]
        peak = max(peak, equity)
        max_dd = min(max_dd, equity - peak)
    return {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(100.0 * len(wins) / n, 2),
        "long_trades": len(longs),
        "long_win_rate_pct": round(100.0 * sum(1 for t in longs if t["net_pnl"] > 0) / len(longs), 2) if longs else None,
        "short_trades": len(shorts),
        "short_win_rate_pct": round(100.0 * sum(1 for t in shorts if t["net_pnl"] > 0) / len(shorts), 2) if shorts else None,
        "gross_pnl": round(sum(t["gross_pnl"] for t in trades), 8),
        "total_cost": round(sum(t["cost"] for t in trades), 8),
        "net_pnl": round(sum(t["net_pnl"] for t in trades), 8),
        "net_pnl_pips": round(sum(t["net_pnl"] for t in trades) * 10_000, 2),
        "avg_net_pnl_per_trade": round(sum(t["net_pnl"] for t in trades) / n, 8),
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss > 0 else None,
        "max_drawdown": round(max_dd, 8),
        "first_entry": trades[0]["entry_date"],
        "last_exit": trades[-1]["exit_date"],
        "units": "net_pnl is in EURUSD price terms per 1 unit base; *_pips = price * 10000",
    }


# ----------------------------------------------------------------------------
# IO helpers
# ----------------------------------------------------------------------------
def atomic_write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=False)
        f.write("\n")
    os.replace(tmp, path)


def load_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_ledger(trades: list[dict], open_pos: dict | None, df: pd.DataFrame, mode: str) -> dict:
    for k, t in enumerate(trades, start=1):
        t["id"] = k
    last_close = float(df["Close"].iloc[-1])
    last_rsi = float(wilder_rsi(df["Close"].astype(float), RSI_PERIOD).iloc[-1])
    ledger = {
        "strategy": STRATEGY,
        "asset_class": ASSET_CLASS,
        "ticker": TICKER,
        "mode": "paper",
        "disclaimer": DISCLAIMER,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_mode": mode,
        "parameters": {
            "rsi_period": RSI_PERIOD,
            "rsi_method": "wilder",
            "long_entry": f"RSI2 < {LONG_THRESHOLD}",
            "short_entry": f"RSI2 > {SHORT_THRESHOLD}",
            "exit": f"{HOLD_DAYS} trading days after entry (close-to-close)",
            "cost_bps_per_side": COST_BPS_PER_SIDE,
            "backtest_start": BACKTEST_START,
            "backtest_end": BACKTEST_END,
        },
        "data": {
            "source": "yfinance",
            "interval": "1d",
            "first_bar": _d(df.index[0]),
            "last_bar": _d(df.index[-1]),
            "bars": int(len(df)),
            "last_close": round(last_close, 6),
            "last_rsi2": round(last_rsi, 4),
        },
        "summary": summarize(trades),
        "open_position": open_pos,
        "trades": trades,
    }
    atomic_write_json(LEDGER_PATH, ledger)
    return ledger


def write_forward_state(ledger: dict, open_pos: dict | None, df: pd.DataFrame) -> dict:
    """forward_state.json: entry consumed by the forward tracker / dashboards."""
    existing = load_json(STATE_PATH, default={}) or {}
    if not isinstance(existing, dict):
        existing = {}
    strategies = existing.get("strategies")
    if not isinstance(strategies, dict):
        strategies = {}
    key = f"{ASSET_CLASS}_{STRATEGY}_{TICKER.replace('=X', '').lower()}"
    last_rsi = float(wilder_rsi(df["Close"].astype(float), RSI_PERIOD).iloc[-1])
    s = ledger["summary"]
    strategies[key] = {
        "strategy": STRATEGY,
        "asset_class": ASSET_CLASS,
        "ticker": TICKER,
        "mode": "paper",
        "status": "active",
        "script": os.path.basename(__file__),
        "ledger": os.path.relpath(LEDGER_PATH, REPO_ROOT),
        "last_processed_bar": _d(df.index[-1]),
        "last_close": round(float(df["Close"].iloc[-1]), 6),
        "last_rsi2": round(last_rsi, 4),
        "signal_now": ("long" if last_rsi < LONG_THRESHOLD else
                       "short" if last_rsi > SHORT_THRESHOLD else "flat"),
        "open_position": open_pos,
        "closed_trades": s.get("trades", 0),
        "win_rate_pct": s.get("win_rate_pct"),
        "net_pnl_pips": s.get("net_pnl_pips"),
        "profit_factor": s.get("profit_factor"),
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disclaimer": DISCLAIMER,
    }
    state = {
        "schema": "forward_state/v1",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "strategies": strategies,
    }
    atomic_write_json(STATE_PATH, state)
    return state


# ----------------------------------------------------------------------------
# Modes
# ----------------------------------------------------------------------------
def run_backtest() -> None:
    df = download_daily(TICKER, BACKTEST_START, BACKTEST_END)
    trades, open_pos = simulate(df)
    ledger = write_ledger(trades, open_pos, df, mode="backtest")
    write_forward_state(ledger, open_pos, df)
    _print_report(ledger)


def run_forward() -> None:
    prev = load_json(LEDGER_PATH)
    if not prev or "trades" not in prev:
        print("No existing ledger -> running backtest first.")
        return run_backtest()

    # Re-download from the backtest start so the indicator warm-up is identical,
    # then only keep trades that close AFTER the last processed bar.
    last_bar = pd.Timestamp(prev["data"]["last_bar"])
    df = download_daily(TICKER, BACKTEST_START, BACKTEST_END)
    new_bars = df.index > last_bar
    if not new_bars.any():
        print(f"No new bars since {last_bar.date()} - nothing to do.")
        # still refresh state timestamp / last_rsi2
        write_forward_state(prev, prev.get("open_position"), df)
        return

    all_trades, open_pos = simulate(df)
    # trades already in ledger: match on (entry_date, side)
    seen = {(t["entry_date"], t["side"]) for t in prev["trades"]}
    added = [t for t in all_trades if (t["entry_date"], t["side"]) not in seen]
    merged = prev["trades"] + added
    ledger = write_ledger(merged, open_pos, df, mode="forward")
    ledger["new_trades_added"] = len(added)
    atomic_write_json(LEDGER_PATH, ledger)
    write_forward_state(ledger, open_pos, df)
    print(f"Forward update: {int(new_bars.sum())} new bars, {len(added)} newly closed trades.")
    _print_report(ledger)


def _print_report(ledger: dict) -> None:
    s = ledger["summary"]
    print("=" * 72)
    print(f"{STRATEGY} | {TICKER} | PAPER ONLY")
    print(f"bars {ledger['data']['first_bar']} -> {ledger['data']['last_bar']} "
          f"({ledger['data']['bars']})  last_close={ledger['data']['last_close']}  "
          f"last_rsi2={ledger['data']['last_rsi2']}")
    if s.get("trades", 0) == 0:
        print("No closed trades.")
    else:
        print(f"trades={s['trades']}  wins={s['wins']}  losses={s['losses']}  "
              f"win_rate={s['win_rate_pct']}%  PF={s['profit_factor']}")
        print(f"long={s['long_trades']} ({s['long_win_rate_pct']}%)  "
              f"short={s['short_trades']} ({s['short_win_rate_pct']}%)")
        print(f"gross={s['gross_pnl']}  cost={s['total_cost']}  net={s['net_pnl']}  "
              f"net_pips={s['net_pnl_pips']}  maxDD={s['max_drawdown']}")
    print(f"open_position={ledger['open_position']}")
    print(f"ledger  -> {LEDGER_PATH}")
    print(f"state   -> {STATE_PATH}")
    print(DISCLAIMER)
    print("=" * 72)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--backtest", action="store_true", help="rebuild the full ledger 2020-01-01..2026-12-05")
    g.add_argument("--forward", action="store_true", help="append newly closed trades to the existing ledger")
    args = p.parse_args(argv)
    try:
        if args.forward:
            run_forward()
        elif args.backtest:
            run_backtest()
        else:
            # default: run forward if ledger exists, else backtest
            if os.path.exists(LEDGER_PATH):
                run_forward()
            else:
                run_backtest()
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())