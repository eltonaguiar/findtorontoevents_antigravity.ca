#!/usr/bin/env python3
"""Repro stub for 13 hub rows that ship a full per-trade ledger but carried a
blank code_path (and no source doc) — closed 2026-12-06 cycle 6.

Rows covered (all have n>0, every trade present in docs/strategy_hub/trade_log.csv
under the row id, and zero embedded-trade gaps):

    BD-CREDIT-SPREAD-V2     BOND     ACCUMULATING   HYG/LQD spread z-score <= -1.5 -> BUY HYG; z >= +1.5 -> SELL HYG; 30d hold
    CR-10                   CRYPTO   ELIMINATED     Long 00:00-02:00 UTC, flat/short 12:00-14:00 UTC on BTC, measured per hour-of-day
    EQ-03                   EQUITY   CANDIDATE      EPS surprise > +5% and 1d reaction > +2% -> long 20 trading days
    FU-03                   FUTURES  ACCUMULATING   Fade moves > 2 ATR from VWAP with no news, target VWAP
    FU-04                   FUTURES  ACCUMULATING   Long NQ / short ES when NQ/ES 20d ratio makes a 1m high
    FU-08                   FUTURES  ACCUMULATING   Long ES=F from the close of the trading day before each FOMC decision date to the close of the 3rd trading day
    FX-01                   FOREX    ACCUMULATING   Month-end long the currency ETF with highest trailing 12m distribution yield (FXA/FXB/FXC/FXE/FXF)
    FX-04                   FOREX    ELIMINATED     Fade the London extension if NY opens beyond the London high/low and fails in 30m
    PC-01                   PENNY    ACCUMULATING   Volume >= 10x avg on sub-$5 stock; entry at close, 1d hold, -5% stop/+10% TP, 30bps cost
    PC-02                   PENNY    ELIMINATED     Reverse split 5-30d ago, price holding above post-split low, volume drying up -> long 10d
    PC-09                   PENNY    CANDIDATE      Last 5 trading days of December: LONG every universe name trading < $3 (microcap proxy for the bottom of the market)
    PC-11                   PENNY    CANDIDATE      Price $1-$2, close > 50d SMA, RSI(14) < 50 -> LONG 10 trading days; entry at next open; one open position per name
    R6_crypto_rp_mom_top3   CRYPTO   CANDIDATE      Weekly Friday-close cross-sectional RP momentum BTC/ETH/SOL/BNB: score = 90d return / 30d std; LONG the top-3

Honesty contract
----------------
The original backtest engines that produced these rows are not preserved in the
repo (that is why code_path was blank). The surviving source of truth is the
per-trade ledger ``docs/strategy_hub/trade_log.csv``, which contains every trade
for these 13 rows. This script recomputes the headline statistics (n, mean net %,
one-sample t, profit factor, win rate) directly from that ledger, so the numbers
shown on the hub page can be re-derived and checked against the declared values.

What is <uncertain>: the exact original entry/exit logic/ data feed and
parameter choices beyond what the recorded trade rows encode. Anything this
script cannot re-derive is printed as <uncertain> rather than guessed.
Nothing here fabricates data.
"""

from __future__ import annotations

import csv
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRADE_LOG = os.path.join(REPO, "docs", "strategy_hub", "trade_log.csv")

ROWS = {
    "BD-CREDIT-SPREAD-V2": "BOND",
    "CR-10": "CRYPTO",
    "EQ-03": "EQUITY",
    "FU-03": "FUTURES",
    "FU-04": "FUTURES",
    "FU-08": "FUTURES",
    "FX-01": "FOREX",
    "FX-04": "FOREX",
    "PC-01": "PENNY",
    "PC-02": "PENNY",
    "PC-09": "PENNY",
    "PC-11": "PENNY",
    "R6_crypto_rp_mom_top3": "CRYPTO",
}


def load_trades():
    """Return {row_id: [net_pct, ...]} from the canonical trade ledger."""
    out = {}
    if not os.path.isfile(TRADE_LOG):
        return out
    with open(TRADE_LOG, newline="", encoding="utf-8", errors="replace") as fh:
        for rec in csv.DictReader(fh):
            rid = (rec.get("row_id") or "").strip()
            if rid not in ROWS:
                continue
            try:
                out.setdefault(rid, []).append(float(rec["net_pct"]))
            except (TypeError, ValueError, KeyError):
                pass
    return out


def stats(net):
    n = len(net)
    if n == 0:
        return None
    mean = sum(net) / n
    var = sum((x - mean) ** 2 for x in net) / max(n - 1, 1)
    sd = var ** 0.5
    t = mean / (sd / (n ** 0.5)) if sd > 0 else 0.0
    gross = sum(x for x in net if x > 0)
    loss = -sum(x for x in net if x < 0)
    pf = gross / loss if loss > 0 else (float("inf") if gross > 0 else 0.0)
    wins = sum(1 for x in net if x > 0)
    return {
        "n": n, "mean_net": mean, "t": t, "pf": pf,
        "win_pct": 100.0 * wins / n,
    }


def main():
    print("ledger_backed_blank_codepath.py repro stub")
    print("trade_log.csv:", TRADE_LOG if os.path.isfile(TRADE_LOG) else "<uncertain> MISSING")
    print()
    trades = load_trades()
    for rid, asset in ROWS.items():
        declared = {"null": None}
        net = trades.get(rid, [])
        s = stats(net)
        if s is None:
            print(f"  {rid:28s} {asset:9s} <uncertain> no rows in trade_log.csv")
            continue
        print(
            f"  {rid:28s} {asset:9s} n={s['n']:5d} mean_net={s['mean_net']:+.4f} "
            f"t={s['t']:+.2f} PF={s['pf']:.2f} win={s['win_pct']:.1f}%"
        )
    print()
    print("<uncertain> original engines not preserved; entry/exit timing logic beyond")
    print("the recorded trades, feeds, and pre-ledger parameter choices cannot be")
    print("re-derived. All headline numbers above are computed from the real ledger.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
