#!/usr/bin/env python3
"""Squad 2 - statistical strategies backtest (3 years daily bars, yfinance).

Four families:
  1. TSMOM 3/6/12m ensemble (long when the majority of lookbacks are positive,
     short when the majority are negative),
  2. cross-sectional momentum - monthly long top3 / short bottom3 by 126d return,
  3. 5-day cross-sectional mean reversion - long the worst 3, short the best 3,
  4. Donchian breakout filtered by ADX > 20.

Same honesty rules as squad 1: signal on close, next open entry, exit at the
open after the exit signal, 10 bps round-trip cost, UNMEASURED on fetch failure.

PAPER RESEARCH ONLY - no orders, no broker, no database writes.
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
    aggregate, adx, fetch_daily, profile, sharpe, sma, trades_from_signals,
)

PERIOD = "3y"
SYMBOLS = [
    ("BTC-USD", "CRYPTO"), ("ETH-USD", "CRYPTO"), ("SOL-USD", "CRYPTO"),
    ("SPY", "EQUITY"), ("QQQ", "EQUITY"), ("NVDA", "EQUITY"), ("IWM", "EQUITY"), ("JPM", "EQUITY"),
    ("EURUSD=X", "FOREX"), ("USDJPY=X", "FOREX"), ("GBPUSD=X", "FOREX"),
    ("GC=F", "COMMODITY"), ("CL=F", "COMMODITY"),
    ("TLT", "ETF"), ("GLD", "ETF"),
]
CROSS_SECTION = [s for s, c in SYMBOLS if c in ("CRYPTO", "EQUITY", "ETF")]


def strat_tsmom(df: pd.DataFrame):
    c = df["Close"]
    votes = [(c / c.shift(k) - 1) for k in (63, 126, 252)]
    score = sum((v > 0).astype(int) for v in votes) - sum((v < 0).astype(int) for v in votes)
    long_entries = (score >= 2).fillna(False)
    short_entries = (score <= -2).fillna(False)
    exit_long = (score < 1).fillna(False)
    exit_short = (score > -1).fillna(False)
    return long_entries, exit_long, short_entries, exit_short


def strat_donchian_adx(df: pd.DataFrame):
    h, l, c = df["High"], df["Low"], df["Close"]
    hi = h.rolling(20).max().shift(1)
    lo = l.rolling(10).min().shift(1)
    strength = adx(df, 14)
    entries = ((c > hi) & (strength > 20)).fillna(False)
    exits = (c < lo).fillna(False)
    return entries, exits, 1


def cross_sectional_events(frames: dict[str, pd.DataFrame], lookback: int,
                           rebalance: int, top_k: int, reversion: bool):
    """Rank symbols per rebalance date; return symbol -> (entries, exits) masks
    aligned to that symbol's own index. Ranking uses only data up to date t;
    the trade itself enters at t+1 open via trades_from_signals."""
    closes = pd.DataFrame({s: f["Close"] for s, f in frames.items() if s in CROSS_SECTION}).dropna(how="all")
    signal = closes.pct_change(lookback)
    dates = closes.index[::rebalance]
    longs = {s: pd.Series(False, index=closes.index) for s in closes.columns}
    shorts = {s: pd.Series(False, index=closes.index) for s in closes.columns}
    hold = rebalance
    for d in dates:
        row = signal.loc[d].dropna()
        if len(row) < top_k * 2:
            continue
        ordered = row.sort_values(ascending=not reversion)
        best, worst = ordered.index[:top_k], ordered.index[-top_k:]
        long_set = worst if reversion else best
        short_set = best if reversion else worst
        idx = closes.index.get_loc(d)
        window = closes.index[idx: min(idx + hold, len(closes.index))]
        for s in long_set:
            longs[s].loc[window] = True
        for s in short_set:
            shorts[s].loc[window] = True
    return longs, shorts


def main() -> int:
    frames: dict[str, pd.DataFrame | None] = {}
    for symbol, _cls in SYMBOLS:
        frames[symbol] = fetch_daily(symbol, PERIOD)
        print(f"fetch {symbol}: {'ok' if frames[symbol] is not None else 'UNMEASURED'}", file=sys.stderr)
    measured = {s: f for s, f in frames.items() if f is not None}

    cells: dict[str, dict] = {}
    strategy_trades: dict[str, dict[str, list]] = {s: {} for s in
                                                  ("tsmom_3_6_12m", "cross_sectional_momentum",
                                                   "xs_mean_reversion_5d", "donchian_adx20")}

    # --- TSMOM ensemble + Donchian/ADX: per symbol, both directions
    for strategy in ("tsmom_3_6_12m", "donchian_adx20"):
        for symbol, asset_class in SYMBOLS:
            key = f"{strategy}::{symbol}"
            frame = frames.get(symbol)
            if frame is None:
                cells[key] = {"strategy": strategy, "symbol": symbol, "asset_class": asset_class,
                              "status": "UNMEASURED", "passes": False}
                continue
            if strategy == "tsmom_3_6_12m":
                le, lx, se, sx = strat_tsmom(frame)
                trades = (trades_from_signals(frame, le, lx, 1)
                          + trades_from_signals(frame, se, sx, -1))
            else:
                e, x, d = strat_donchian_adx(frame)
                trades = trades_from_signals(frame, e, x, d)
            trades.sort(key=lambda t: t["entry_date"])
            strategy_trades[strategy][symbol] = trades
            prof = profile(trades)
            prof.update({"strategy": strategy, "symbol": symbol, "asset_class": asset_class,
                         "status": "MEASURED", "sharpe": sharpe([t["ret_pct"] for t in trades])})
            cells[key] = prof

    # --- cross-sectional families (need >= 6 symbols with data)
    if len([s for s in measured if s in CROSS_SECTION]) >= 6:
        xs_frames = {s: measured[s] for s in CROSS_SECTION if s in measured}
        for strategy, lookback, rebal, top_k, rev in (
            ("cross_sectional_momentum", 126, 21, 3, False),
            ("xs_mean_reversion_5d", 5, 5, 3, True),
        ):
            longs, shorts = cross_sectional_events(xs_frames, lookback, rebal, top_k, rev)
            for symbol, frame in xs_frames.items():
                key = f"{strategy}::{symbol}"
                long_mask = longs[symbol].reindex(frame.index, fill_value=False).astype(bool)
                short_mask = shorts[symbol].reindex(frame.index, fill_value=False).astype(bool)
                lt = trades_from_signals(frame, long_mask, ~long_mask, 1)
                st = trades_from_signals(frame, short_mask, ~short_mask, -1)
                trades = sorted(lt + st, key=lambda t: t["entry_date"])
                strategy_trades[strategy][symbol] = trades
                prof = profile(trades)
                prof.update({"strategy": strategy, "symbol": symbol,
                             "asset_class": next(c for s, c in SYMBOLS if s == symbol),
                             "status": "MEASURED", "sharpe": sharpe([t["ret_pct"] for t in trades])})
                cells[key] = prof
    else:
        for strategy in ("cross_sectional_momentum", "xs_mean_reversion_5d"):
            cells[f"{strategy}::UNIVERSE"] = {"strategy": strategy, "symbol": "UNIVERSE",
                                              "status": "UNMEASURED", "passes": False,
                                              "reason": "fewer than 6 cross-sectional symbols fetched"}

    by_strategy: dict[str, dict] = {}
    for strategy, per_symbol in strategy_trades.items():
        agg = aggregate(per_symbol)
        agg["cells_passing"] = sorted(k for k, v in cells.items()
                                      if v.get("strategy") == strategy and v.get("passes"))
        by_strategy[strategy] = agg

    passing_cells = sorted(k for k, v in cells.items() if v.get("passes"))
    passing_strategies = sorted(s for s, v in by_strategy.items() if v["passes"])
    ranked = sorted(((s, v) for s, v in by_strategy.items() if v["sharpe"] is not None),
                    key=lambda kv: kv[1]["sharpe"], reverse=True)
    best = {"strategy": ranked[0][0], "sharpe": ranked[0][1]["sharpe"]} if ranked else None
    unmeasured = [s for s, f in frames.items() if f is None]

    result = {
        "squad": 2,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "paper_only": True,
        "orders_placed": 0,
        "data": {"source": "yfinance", "period": PERIOD, "interval": "1d",
                 "symbols": [s for s, _ in SYMBOLS], "cross_sectional_universe": CROSS_SECTION,
                 "unmeasured": unmeasured,
                 "lookahead_guard": "signal on close, entry next open, exit open after exit signal",
                 "cost": "10 bps round trip"},
        "gates": {"min_n": 30, "wilson_lo_gt": 0.5, "bootstrap": "2000 resamples seed 42, CI lower > 0",
                  "thirds": ">= 2 of 3 chronological thirds positive mean"},
        "cells": cells,
        "by_strategy": by_strategy,
        "passing_cells": passing_cells,
        "passing_strategies": passing_strategies,
        "best_by_sharpe": best,
    }
    (HERE / "squad2_results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    def fmt(v, d=2):
        if v is None:
            return "UNMEASURED"
        return f"{v:.{d}f}" if isinstance(v, float) else str(v)

    lines = [
        "# Squad 2 - Statistical Strategies (3y daily, yfinance)",
        "",
        f"Generated: {result['generated_at_utc']}  |  PAPER ONLY - no orders.",
        "Lookahead guard: signal on close, entry next open, exit open after exit signal; 10 bps round trip.",
        "Gates: n>=30, Wilson lower>50%, bootstrap CI lower>0 (2000 resamples, seed 42), >=2/3 thirds positive.",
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
            key=lambda kv: (sum(kv[1]["gates"].values()), kv[1]["wilson_lo"],
                            kv[1]["bootstrap_lo"] or -99), reverse=True,
        )[:8]
        lines += ["## No cell passed - closest non-passing profiles", ""]
        for key, v in closest:
            fails = [g for g, ok in v["gates"].items() if not ok]
            lines.append(f"- {key}: n={v['n']}, WR={fmt(v['win_rate'], 3)}, Wilson lo={fmt(v['wilson_lo'], 3)}, "
                         f"boot lo={fmt(v['bootstrap_lo'], 4)}, thirds={v['thirds']['positive']}/3, fails={','.join(fails)}")
        lines.append("")
    if unmeasured:
        lines += [f"UNMEASURED symbols (no data, not filled): {', '.join(unmeasured)}", ""]
    lines += ["## Rules", "",
              "- **tsmom_3_6_12m**: majority of 3/6/12m returns positive -> long, negative -> short; exit when score decays",
              "- **cross_sectional_momentum**: monthly, long top-3 / short bottom-3 by 126d return, held 21 bars",
              "- **xs_mean_reversion_5d**: every 5 bars, long worst-3 / short best-3 by 5d return",
              "- **donchian_adx20**: close > prior 20d high with ADX(14) > 20; exit close < prior 10d low", ""]
    (HERE / "squad2-statistical-strategies.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"squad2: {len(cells)} cells, passing cells={len(passing_cells)}, "
          f"passing strategies={passing_strategies}, best={best}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
