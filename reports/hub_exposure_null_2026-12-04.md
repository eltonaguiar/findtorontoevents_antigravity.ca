# Exposure-matched time-shift null for hub rows

Generated 2026-12-04T12:14:41.522822+00:00. PAPER ONLY.

Question: does the row beat **itself moved to random dates** at the same exposure? Calmar is scale-invariant, so a Calmar win over buy-and-hold on its own proves nothing about timing. Null = joint circular time shift of every leg, 1000 draws.

| row | agent | n (pub) | window | exposure | CAGR | maxDD | Calmar | null med. Calmar | p(Calmar) | p(CAGR) | BH CAGR | BH Calmar | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| KYT-01 | buffy | 289 | 2020-04-10..2026-12-04 | 41% | 61.34 | -38.92 | 1.576 | 0.282 | 0.016 | 0.014 | 70.78 | 0.828 | **TIMING** |
| KYT-02 | buffy | 273 | 2020-04-10..2026-12-04 | 43% | 53.02 | -32.52 | 1.63 | 0.263 | 0.013 | 0.012 | 70.78 | 0.828 | **TIMING** |
| KYT-03 | buffy | 246 | 2020-04-10..2026-12-04 | 41% | 47.53 | -29.59 | 1.606 | 0.254 | 0.015 | 0.011 | 70.78 | 0.828 | **TIMING** |
| KYT-04 | buffy | 157 | 2020-04-10..2026-12-04 | 28% | 43.92 | -18.38 | 2.39 | 0.193 | 0.008 | 0.008 | 70.78 | 0.828 | **TIMING** |
| CR-09 | buffy | 147 | 2020-04-10..2026-12-04 | 12% | 48.47 | -70.15 | 0.691 | 0.052 | 0.039 | 0.009 | 89.39 | 0.929 | **TIMING_LAGS_BH** |

Verdict key: TIMING = beats the shifted null on Calmar **and** CAGR at p<=0.05 **and** beats buy-and-hold on at least one of the two; TIMING_LAGS_BH = beats random timing but loses to simply holding the same symbols on both Calmar and CAGR; EXPOSURE = holding the same days at random does just as well (p>=0.10); WEAK = neither; NO_PANEL = the row's symbols have no daily panel here, so it is reported, not silently dropped.

Cost: the row's own cost_bps_rt charged on each entry day (weighted 1/symbols), and the shifted null pays the same per-entry cost on its own entries. The buy-and-hold comparator pays no cost, which flatters it.
