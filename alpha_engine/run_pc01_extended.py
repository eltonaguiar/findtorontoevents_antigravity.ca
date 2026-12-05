#!/usr/bin/env python3
"""PC-01 extended backtest runner (paper only).

Same pipeline as run_pc01_pc11_yf_backtest.py but PC-01 only with
configurable RV threshold, min-confidence gate, and start date.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from datetime import datetime, timezone
import numpy as np, pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from alpha_engine.pc01_volume_explosion_sub5 import PC01VolumeExplosionSub5Strategy
from alpha_engine.run_pc01_pc11_yf_backtest import (
    load_universe, fetch_all, compute_stats, COST_PER_SIDE, MIN_DOLLAR_VOL, HOLD_DAYS,
)

def run_strategy(strategy_cls, name, tickers, rv_threshold, min_confidence, start_date, max_signals=0):
    strategy = strategy_cls()
    strategy.rv_threshold = float(rv_threshold)
    hold = HOLD_DAYS[name]
    trades = []
    diag = {'raw_signals':0,'liquidity_rejected':0,'confidence_rejected':0,'insufficient_forward':0,'filled':0}
    for ticker in tickers:
        df = tickers[ticker]
        if start_date is not None:
            df = df[df.index >= pd.Timestamp(start_date)]
        if len(df) < hold + 5:
            continue
        dollar_vol = (df['close']*df['volume']).tail(252)
        ctx = {'avg_daily_volume_dollars': float(dollar_vol.mean() if len(dollar_vol) else 0.0)}
        n = len(df)
        for i in range(n - hold):
            window = df.iloc[:i+1]
            sig = strategy.generate_signal(ticker, window, ctx)
            if sig is None:
                continue
            diag['raw_signals'] += 1
            if ctx['avg_daily_volume_dollars'] < MIN_DOLLAR_VOL:
                diag['liquidity_rejected'] += 1; continue
            if sig.confidence < min_confidence:
                diag['confidence_rejected'] += 1; continue
            entry_price = float(sig.entry_price)
            stop = float(sig.stop_loss); tp = float(sig.take_profit)
            entry_date = df.index[i]
            exit_price = exit_date = exit_reason = None
            for j in range(1, hold+1):
                bar = df.iloc[i+j]
                if bar['low'] <= stop:
                    exit_price = stop*(1-COST_PER_SIDE); exit_date, exit_reason = df.index[i+j], 'stop'; break
                if bar['high'] >= tp:
                    exit_price = tp*(1-COST_PER_SIDE); exit_date, exit_reason = df.index[i+j], 'tp'; break
                if j == hold:
                    exit_price = float(bar['close'])*(1-COST_PER_SIDE); exit_date, exit_reason = df.index[i+j], 'hold'
            if exit_price is None:
                diag['insufficient_forward'] += 1; continue
            entry_eff = entry_price*(1+COST_PER_SIDE)
            net_ret = (exit_price - entry_eff)/entry_eff
            trades.append({'ticker':ticker,'entry_date':str(entry_date.date()),'exit_date':str(exit_date.date()),
                          'entry_price':round(entry_price,6),'exit_price':round(exit_price,6),
                          'net_return_pct':round(net_ret*100,6),'exit_reason':exit_reason,
                          'hold_days':hold,'confidence':round(float(sig.confidence),6)})
            diag['filled'] += 1
            if max_signals and len(trades) >= max_signals:
                return trades, diag
    return trades, diag

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default=os.path.join(REPO_ROOT,'data','penny_universe_expanded.json'))
    ap.add_argument('--cache', default=os.path.join(REPO_ROOT,'data','research_cache','penny_yf_daily'))
    ap.add_argument('--out', default=os.path.join(REPO_ROOT,'reports','pc01_extended_ledger.json'))
    ap.add_argument('--rv-threshold', type=float, default=10.0)
    ap.add_argument('--min-confidence', type=float, default=0.30)
    ap.add_argument('--start-date', default=None)
    ap.add_argument('--fetch-only', action='store_true')
    args = ap.parse_args()

    universe = load_universe(args.universe)
    print(f'universe n={len(universe)}', flush=True)
    tickers, failures, src_counts = fetch_all(universe, args.cache)
    print(f'fetched {len(tickers)}/{len(universe)} src={src_counts} failures={failures}', flush=True)
    if args.fetch_only:
        return
    name = 'pc01_vol_explosion_sub5'
    trades, diag = run_strategy(PC01VolumeExplosionSub5Strategy, name, tickers,
                                args.rv_threshold, args.min_confidence, args.start_date)
    stats = compute_stats(trades)
    print(f'PC01 rv={args.rv_threshold} conf>={args.min_confidence} start={args.start_date}: '
          f'n={stats["trades"]} mean={stats["mean_pct"]}% t={stats["t_stat"]} PF={stats["pf"]} '
          f'Sharpe={stats["sharpe"]} maxDD={stats["max_dd_pct"]}% WR={stats["win_rate"]} diag={diag}', flush=True)
    ledger = {'generated_at': datetime.now(timezone.utc).isoformat(),
              'config': {'rv_threshold': args.rv_threshold, 'min_confidence': args.min_confidence,
                         'start_date': args.start_date, 'universe_file': args.universe,
                         'universe_size': len(universe), 'symbols_fetched': len(tickers),
                         'failures': failures, 'hold_days': 1, 'cost_bps_rt': 30.0},
              'strategy': name, 'stats': stats, 'trades': trades, 'diagnostics': diag}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(ledger, open(args.out,'w'), indent=2)
    print(f'ledger -> {args.out}', flush=True)

if __name__ == '__main__':
    main()
