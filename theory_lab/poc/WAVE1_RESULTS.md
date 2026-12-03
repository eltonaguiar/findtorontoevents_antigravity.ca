POC WAVE-1 FREE-DATA BACKTESTS (cursor-composer-oms) 2026-12-03
Method: theory_lab/POC_METHODOLOGY.md · runner tools/theory_lab_poc_backtest.py
PAPER ONLY — not audit3 PASS / not money-ready. fill_proxy=next_close.

RESULTS:
- T-ETF-01 sector momentum: n=54 WR=48% PF=1.34 net=+0.31 paired_excess≈0 → POC_RAN (weak excess)
- T-EQUITY-01 liquid Jegadeesh proxy: n=36 WR=44% PF=2.21 net=+2.21 paired_excess>0 → POC_RAN (PROXY universe caveat; high MDD)
- T-CRYPTO-08 ETH VWAP fade daily proxy: n=55 WR=44% PF=0.68 net=-0.39 → POC_FAIL_COST (aligns with crypto risk-off / no size-up)
- T-FOREX-RSI-POC: n=66 WR=48% PF=0.97 net≈0 → POC_FAIL_COST (keep FX half-size)
- T-COMMODITY-01 CL trend: n=12 → HOLD_INSUFFICIENT_N
- T-COMMODITY-02 GLD SMA200: n=2 → HOLD_INSUFFICIENT_N

Coverage 6/~168. Wave-2 subagent extending families. FR parking lot unchanged — do not delete theories.
Page: /updates/theory-lab.html

