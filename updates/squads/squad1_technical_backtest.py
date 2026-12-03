#!/usr/bin/env python3
"""Squad 1 - technical strategies backtest (2 years daily bars, yfinance).

Six long-only technical strategies, each run on 12 symbols across crypto,
equity, forex, commodity and ETF. No lookahead: signal on bar close, entry the
next bar open, exit the next bar open after the exit signal, 10 bps round-trip
cost. Gates (n>=30, Wilson lo>50%, bootstrap lo>0, >=2/3 thirds positive) are
applied per strategy-symbol cell and again on the pooled strategy aggregate.

PAPER RESEARCH ONLY - no orders, no broker, no database writes.
Writes squad1_results.json and squad1-technical-strategies.md next to itself.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from squad_lib import (  # noqa: E402
    aggregate, atr, ema, fetch_daily, profile, rsi, sharpe, sma, trades_from_signals,
)

PERIOD = "2y"
SYMBOLS = [
    ("BTC-USD", "CRYPTO"), ("ETH-USD", "CRYPTO"), ("SOL-USD", "CRYPTO"),
    ("SPY", "EQUITY"), ("QQQ", "EQUITY"), ("NVDA", "EQUITY"),
    ("EURUSD=X", "FOREX"), ("USDJPY=X", "FOREX"),
    ("GC=F", "COMMODITY"), ("CL=F", "COMMODITY"),
    ("TLT", "ETF"), ("GLD", "ETF"),
]


# ---------------------------------------------------------------------------
# strategies: each returns (entries, exits, direction); all causal
# ---------------------------------------------------------------------------
def strat_engulfing_hammer(df: pd.DataFrame):
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    body = (c - o).abs()
    lower_wick = np.minimum(o, c) - l
    upper_wick = h - np.maximum(o, c)
    hammer = (lower_wick >= 2 * body) & (upper_wick <= body) & (body > 0)
    bull_engulf = (c > o) & (c.shift(1) < o.shift(1)) & (c > o.shift(1)) & (o < c.shift(1))
    entries = (hammer & bull_engulf).fillna(False)
    # hold 5 bars: exit signal at bar i only if the entry fired 5 bars ago
    exits = entries.shift(5, fill_value=False).astype(bool)
    return entries, exits, 1


def strat_bollinger_mr(df: pd.DataFrame):
    c = df["Close"]
    mid = sma(c, 20)
    sd = c.rolling(20).std()
    entries = (c < mid - 2 * sd).fillna(False)
    exits = (c >= mid).fillna(False)
    return entries, exits, 1


def strat_rsi2_pullback(df: pd.DataFrame):
    c = df["Close"]
    r2 = rsi(c, 2)
    trend = c > sma(c, 200)
    entries = ((r2 < 10) & trend).fillna(False)
    exits = (r2 > 60).fillna(False)
    return entries, exits, 1


def strat_keltner_compression(df: pd.DataFrame):
    c = df["Close"]
    mid = sma(c, 20)
    sd = c.rolling(20).std()
    bbw = (4 * sd) / mid
    compression = bbw <= bbw.rolling(100).quantile(0.2)
    upper = ema(c, 20) + 2 * atr(df, 20)
    entries = (compression.shift(1).fillna(False).astype(bool) & (c > upper)).fillna(False).astype(bool)
    exits = (c < ema(c, 20)).fillna(False)
    return entries, exits, 1


def strat_donchian_20_55(df: pd.DataFrame):
    h, l, c = df["High"], df["Low"], df["Close"]
    hi20 = h.rolling(20).max().shift(1)
    lo10 = l.rolling(10).min().shift(1)
    trend = sma(c, 55)
    entries = ((c > hi20) & (c > trend)).fillna(False)
    exits = (c < lo10).fillna(False)
    return entries, exits, 1


def strat_macd_rsi(df: pd.DataFrame):
    c = df["Close"]
    macd = ema(c, 12) - ema(c, 26)
    sig = ema(macd, 9)
    r = rsi(c, 14)
    cross_up = (macd > sig) & (macd.shift(1) <= sig.shift(1))
    entries = (cross_up & (r > 50)).fillna(False)
    exits = (macd < sig).fillna(False)
    return entries, exits, 1


STRATEGIES = {
    "engulfing_hammer": strat_engulfing_hammer,
    "bollinger_mr": strat_bollinger_mr,
    "rsi2_pullback": strat_rsi2_pullback,
    "keltner_compression": strat_keltner_compression,
    "donchian_20_55": strat_donchian_20_55,
    "macd_rsi": strat_macd_rsi,
}

RULES = {
    "engulfing_hammer": "bullish engulfing + hammer (lower wick >= 2x body, upper wick <= body); hold 5 bars",
    "bollinger_mr": "long when close < 20d lower band (2sd); exit when close >= 20d mid",
    "rsi2_pullback": "RSI(2) < 10 while close > 200d SMA; exit RSI(2) > 60",
    "keltner_compression": "BB width in bottom 20% of 100d, then close > EMA20+2ATR; exit close < EMA20",
    "donchian_20_55": "close > prior 20d high and > 55d SMA; exit close < prior 10d low",
    "macd_rsi": "MACD(12,26,9) crosses up with RSI(14) > 50; exit MACD below signal",
}


def fmt(value, digits: int = 2) -> str:
    if value is None:
        return "UNMEASURED"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def main() -> int:
    frames: dict[str, pd.DataFrame | None] = {}
    for symbol, _cls in SYMBOLS:
        frames[symbol] = fetch_daily(symbol, PERIOD)
        print(f"fetch {symbol}: {'ok' if frames[symbol] is not None else 'UNMEASURED'}",
              file=sys.stderr)

    cells: dict[str, dict] = {}
    strategy_trades: dict[str, dict[str, list]] = {s: {} for s in STRATEGIES}
    for strategy, fn in STRATEGIES.items():
        for symbol, asset_class in SYMBOLS:
            key = f"{strategy}::{symbol}"
            frame = frames.get(symbol)
            if frame is None:
                cells[key] = {"strategy": strategy, "symbol": symbol,
                              "asset_class": asset_class, "status": "UNMEASURED",
                              "passes": False}
                continue
            entries, exits, direction = fn(frame)
            trades = trades_from_signals(frame, entries, exits, direction)
            strategy_trades[strategy][symbol] = trades
            prof = profile(trades)
            prof.update({"strategy": strategy, "symbol": symbol,
                         "asset_class": asset_class, "status": "MEASURED",
                         "sharpe": sharpe([t["ret_pct"] for t in trades])})
            cells[key] = prof

    by_strategy: dict[str, dict] = {}
    for strategy in STRATEGIES:
        agg = aggregate(strategy_trades[strategy])
        agg["rules"] = RULES[strategy]
        agg["cells_passing"] = sorted(
            k for k, v in cells.items()
            if v.get("strategy") == strategy and v.get("passes")
        )
        by_strategy[strategy] = agg

    passing_cells = sorted(k for k, v in cells.items() if v.get("passes"))
    passing_strategies = sorted(s for s, v in by_strategy.items() if v["passes"])
    ranked = sorted(((s, v) for s, v in by_strategy.items() if v["sharpe"] is not None),
                    key=lambda kv: kv[1]["sharpe"], reverse=True)
    best = {"strategy": ranked[0][0], "sharpe": ranked[0][1]["sharpe"]} if ranked else None
    unmeasured = [s for s, f in frames.items() if f is None]

    result = {
        "squad": 1,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "paper_only": True,
        "orders_placed": 0,
        "data": {"source": "yfinance", "period": PERIOD, "interval": "1d",
                 "symbols": [s for s, _ in SYMBOLS], "unmeasured": unmeasured,
                 "lookahead_guard": "signal on close, entry next open, exit open after exit signal, 1-bar delay",
                 "cost": "10 bps round trip"},
        "gates": {"min_n": 30, "wilson_lo_gt": 0.5, "bootstrap": "2000 resamples seed 42, CI lower > 0",
                  "thirds": ">= 2 of 3 chronological thirds positive mean"},
        "cells": cells,
        "by_strategy": by_strategy,
        "passing_cells": passing_cells,
        "passing_strategies": passing_strategies,
        "best_by_sharpe": best,
    }
    (HERE / "squad1_results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Squad 1 - Technical Strategies (2y daily, yfinance)",
        "",
        f"Generated: {result['generated_at_utc']}  |  PAPER ONLY - no orders.",
        f"Lookahead guard: {result['data']['lookahead_guard']}; cost {result['data']['cost']}.",
        f"Gates: n>=30, Wilson lower>50%, bootstrap CI lower>0 (2000 resamples, seed 42), >=2/3 thirds positive.",
        "",
        "## Aggregate per strategy (pooled across symbols)",
        "",
        "| Strategy | n | WR | PF | avg PnL% | median PnL% | Wilson lo | Boot lo | Thirds | Sharpe | Gates |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for strategy, agg in by_strategy.items():
        lines.append(
            f"| {strategy} | {agg['n']} | {fmt(agg['win_rate'], 3)} | {fmt(agg['profit_factor'])} | "
            f"{fmt(agg['avg_pnl_pct'], 4)} | {fmt(agg['median_pnl_pct'], 4)} | {fmt(agg['wilson_lo'], 3)} | "
            f"{fmt(agg['bootstrap_lo'], 4)} | {agg['thirds']['positive']}/3 | {fmt(agg['sharpe'])} | "
            f"{'PASS' if agg['passes'] else 'fail'} |"
        )
    lines += ["", f"Passing strategies: {', '.join(passing_strategies) or 'none'}",
              f"Best by Sharpe: {best}", ""]
    if passing_cells:
        lines += ["## Passing strategy-symbol cells", ""]
        for key in passing_cells:
            v = cells[key]
            lines.append(f"- {key}: n={v['n']}, WR={fmt(v['win_rate'], 3)}, PF={fmt(v['profit_factor'])}, "
                         f"avg={fmt(v['avg_pnl_pct'], 4)}%, Wilson lo={fmt(v['wilson_lo'], 3)}")
        lines.append("")
    else:
        closest = sorted(
            ((k, v) for k, v in cells.items() if v.get("n", 0) >= 10 and v.get("wilson_lo") is not None),
            key=lambda kv: (sum(kv[1]["gates"].values()),
                            kv[1]["wilson_lo"], kv[1]["bootstrap_lo"] or -99), reverse=True,
        )[:8]
        lines += ["## No cell passed - closest non-passing profiles", ""]
        for key, v in closest:
            fails = [g for g, ok in v["gates"].items() if not ok]
            lines.append(f"- {key}: n={v['n']}, WR={fmt(v['win_rate'], 3)}, Wilson lo={fmt(v['wilson_lo'], 3)}, "
                         f"boot lo={fmt(v['bootstrap_lo'], 4)}, thirds={v['thirds']['positive']}/3, fails={','.join(fails)}")
        lines.append("")
    if unmeasured:
        lines += [f"UNMEASURED symbols (no data, not filled): {', '.join(unmeasured)}", ""]
    lines += ["## Rules", ""] + [f"- **{s}**: {r}" for s, r in RULES.items()] + [""]
    (HERE / "squad1-technical-strategies.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"squad1: {len(cells)} cells, passing cells={len(passing_cells)}, "
          f"passing strategies={passing_strategies}, best={best}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
