#!/usr/bin/env python3
"""Placeholder for the PC-01 / PC-11 measurement script.

The original `scripts/pc01_pc11_measure.py` was never committed. The real,
surviving measurement pipeline lives at:

  alpha_engine/run_pc01_pc11_yf_backtest.py   # PC-01 / PC-11 headline + variants
  alpha_engine/run_pc01_extended.py           # PC-01 extended (RV threshold, min-confidence, start date)

Strategy classes (unmodified signal generators):
  alpha_engine/pc01_volume_explosion_sub5.py        (PC-01)
  alpha_engine/pc11_cheap_oversold_uptrend.py       (PC-11)

Measurement record (submission that cites this path):
  docs/strategy_hub/submissions/pc01_pc11_measured.json

Conventions used by that record (paper only):
  - 58/59 seed-universe symbols, 5y daily yfinance bars, 30 bps round trip
  - signal evaluated on data through day t; entry next bar open; fixed-N exit at
    close of the fixed-N bar (PC-01: 1d, PC-11: 5d)
  - RiskManager stop/target exit reported separately in evidence.risk_mgr_exit,
    never conflated with the strategy exit
  - look-ahead check: static_findings=[]; entries_after_signal=5574;
    entries_not_after_signal=0; prefix_reproducible 32/32; tail_slice_equivalent_to_full_prefix 32/32

Rows citing this path (all preserved in pc01_pc11_measured.json):
  PC-01       (vol_explosion_sub5,   ACCUMULATING, n=10,  mean 4.375,  t 1.349)
  PC-11       (cheap_oversold_uptrend, ACCUMULATING, n=1027, mean 0.3673, t 1.027)
  PC-01_rv5  (relaxed RV 10->5,       ACCUMULATING, n=69,   mean -2.0796, t -1.581)
  PC-11_rsi50 (relaxed RSI 40->50,    ELIMINATED,  n=3431, mean -0.1958, t -0.782)

Status: <uncertain> - this file is a reconstruction stub; the original script
body is not recoverable. Point the hub at the real runner (or re-run it) rather
than trusting this placeholder.
"""
from __future__ import annotations

RECONSTRUCTED = True

__all__ = ["RECONSTRUCTED"]
