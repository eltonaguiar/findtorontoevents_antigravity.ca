# Merged R6 + funding overlay — results (paper-only)

Backtest: `merged_r6_funding.py` (R6 weekly risk-parity crypto momentum + funding
overlay variants), cached closes + 8h funding history, 40bps rt, deterministic.
Commit artifacts: JSON + trades CSV in this directory.

## Variant table (mean net % per pick, iid t)

| Variant | n | mean | t | PF | win% |
|---|---|---|---|---|---|
| BASE (R6 as-is) | 925 | 1.4185 | 4.219 | 1.533 | 53.1 |
| CARRY (net of funding paid) | 798 | 1.2275 | 3.528 | 1.475 | 51.3 |
| GATE90 (crowding gate) | 712 | 1.0670 | 2.974 | 1.418 | 50.7 |
| TILT (weight 1/(1+1000*rate)) | 798 | 1.08 (weekly wmean) | 3.53 | 1.475 | 51.3 |
| REGIME (median gate) | 710 | 0.8836 | 2.829 | 1.363 | 49.2 |

Avg funding carry paid: 0.198%/pick. 127 early picks excluded (no funding history).

## Conclusion

**Every funding overlay reduces the edge vs plain carry-netting.** The only
defensible change is netting the funding carry (CARRY). Gate/tilt/regime remove
high-momentum picks/weeks — funding correlates with momentum in crypto, so the
filters are a momentum truncation in disguise (selection bias), not an edge.

Verification: all CARRY metrics re-derived independently from the trades CSV —
exact match. Clustered t by eval-week (258 weekly portfolio means) = **2.48**
(vs iid per-trade 3.53); weekly lag-1 autocorr 0.036 (negligible).

## Honest decay warning

Yearly weekly-mean %: 2021 +3.94 → 2023 +1.01 → 2024 +0.78 → 2025 +0.42 →
2026 -2.08. The edge decays across the window and is negative in 2026.
Treat as decaying/regime-dependent, not a standing +1.2%/wk. Paper-only.
