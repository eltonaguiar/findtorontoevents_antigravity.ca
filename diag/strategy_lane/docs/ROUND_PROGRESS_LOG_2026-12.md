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
