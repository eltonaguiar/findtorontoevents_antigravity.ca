## Round Progress Log 2026-12-16 EST

### Round 24: s=0.70 Standing Gate Verification (PROVEN)

**What was tested:** Round-6 PROVEN promotion, equal-weight 8-name crypto portfolio, standing gate check (70% OOS from 1000 daily bars, 6 bps/side, flat start, 20/50/100 lookbacks, signal-side vol scaling variant)

**Numbers (from standing gate computation):**
- n_OOS=299, SR_base=1.02, SR_champ=1.769, SR_diff=0.75
- h1_base/champ=-0.467/-0.375, h2_base/champ=2.214/3.29
- boot_CI95=[0.00017,0.001833]; all 4 standing gate conditions pass

**Verdict:** CONFIRMED_ROBUST (PROVEN at s=0.70); this verifies the s=0.70 case where PROVEN holds, consistent with round-22b split-dependence finding that s>=0.70 is required for robustness across all 7 splits

**Pre-registration:** PREREG_champion_gate_portfolio_20261214.md (af356f3)

**Date:** 2026-12-16 21:52 EST (UTC-05:00)

### Round 25: ETF per-asset-class Deflated Sharpe

**What was tested:** Round-9 ETF per-class Deflated Sharpe over deterministic ETF discovery-sweep family. 24 ETFs x 4 close-only signal families (ema_cross, rsi_mr, bollinger, momentum). IS-select on 70% split, OOS once measurement, 6 bps/side cost. DSR code path identical to round 8, validated by reproducing round-8 equities DSR 0.7593.

**Numbers (from DSR computation):**
- n_trials: 96 (24 ETFs x 4 families, all configurations passed IS active_bars>=25 filter)
- T: 452 bars OOS (from SLV champion)
- observed OOS ann_sharpe: 1.826 (SLV momentum, params (100,))
- sr0 (expected-max under null): 2.2868
- DSR: 0.0102
- psr_vs_zero: 1.0
- pass_rule: DSR>=0.95 = false, N>=12 = true, T>=100 = true

**Verdict:** NOT_PROVEN (DSR 0.0102 ≪ 0.95; N=96≥12, T=452≥100). The ETF class cannot be promoted; this is consistent with the pre-registered standing rule and the lane-wide NO_CLASS_PROVEN pattern where independent panels exist.
