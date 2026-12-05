# Swarm Adversarial Review — 2026-12-05

5 independent model backends (qwen3.8-27b, deepseek-v4.1-flash, agnes-3.0-flash,
gemini-3.5-flash-lite, gpt-oss-120b) via FreeLLMAPI :31415 critiqued the three
new CANDIDATE families. Raw responses: `research/theory_lab/swarm_review_20261205.json`.

## Consensus findings (all 5 models converged)

### HEN-Z_FADE_200_09_VIX25 (t=3.00, PF=2.1, wr=82.3%)
1. **VIX<25 filter = regime cherry-pick**, not risk control. It removes the stress
   windows (2020 crash, 2022 shock) where mean-reversion dies — the sample is
   conditioned on calm markets.
2. **Correlated USD exposure**: 7 pairs share USD legs; n=141 ≠ 141 independent
   bets. Effective n is far smaller → t and Bonferroni are inflated.
3. **82% win rate + PF 2.1 is the negative-skew signature** (many small wins, rare
   large losses). Max-DD / worst trade / time-under-water not reported.
4. **3bps cost optimistic** — spread widening at VIX spikes, slippage on z-threshold
   entries, swap on multi-day holds.
5. **Lookahead**: z at close / entry at same close; VIX<25 must be known at decision
   time; "z-cross-0" exit needs intrabar definition.
6. Most likely live failure: regime switch to trending where VIX stays <25 → entries
   against trend, exit never triggers, USD-correlated drawdown.
- **Safeguard**: walk-forward with regime-stratified stress (run VIX>25 periods as a
  *diagnostic*, not filter) + pre-committed max-DD kill-switch.

### HEN-ETF_MOM_126_21_42 (t=6.89, PF=1.94, n=765)
1. **skip-21d and top-3 = parameter mining flags**; 126/21/42 grid likely curve-fit
   to the 2019-20 V-shaped recovery.
2. **42d hold too short for sector trends** (3-6mo) → whipsaw: sell winners before
   acceleration.
3. **Survivorship/universe bias**: XLRE created 2015, XLC from telecom 2018 — early
   backtest data is synthesized/survivorship-biased.
4. 10bps cost optimistic in high-rotation months.
5. Most likely failure: low-dispersion/high-correlation regime → top-3 churn without
   alpha.
- **Safeguard**: volatility-scaled sizing + absolute market filter (SPY>200dMA,
   else cash/T-bills).

### HEN-TAC-13 (13 chart-pattern survivors, OOS t>3)
1. **Multiple-testing bias**: 13 patterns × 3 asset classes — family-wise error rate
   high; reported t-stats overstated.
2. **Crypto slippage 30-50bps** vs assumed 8-20 — breakout fills worse than ideal.
3. **Regime-specific decay**: breakout patterns fail in mean-reverting regimes and
   vice versa; survivors are fitted to specific volatility windows.
4. n>=100 per pattern may span a single trend cycle in crypto.
- **Safeguard**: rolling walk-forward re-optimization with parameter-drift monitoring
  (quarterly), not a single OOS test.

## Actions taken
- Review JSON saved and committed.
- This synthesis committed.
- Recommendations recorded as todos (kill-switch, walk-forward stress, cost realignment,
  market filter, KYT ID reconciliation from T4.4).
