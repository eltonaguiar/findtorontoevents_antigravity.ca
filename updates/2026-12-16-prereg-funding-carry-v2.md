# PREREG - delta-neutral funding carry v2 (paper only)

Written 2026-12-16 before running any v2 evaluation on the cleaned Vision data. This is a data-check/paper baseline pre-registration, not a promotion.

## Mechanism (why the edge should exist)
- Leveraged perp longs must pay funding to shorts; the payer is structurally motivated, not predictive. Carry persists because it carries crash risk (funding flips negative, basis gaps in a crash), margin/liquidation risk on the short leg, exchange/custody risk, and is operationally annoying.

## Hypothesis
- H-CARRY-v2: a delta-neutral spot-long/perp-short book conditioned on trailing 30-day mean funding > 0 earns positive excess return vs CASH after 20 bps round-trip costs per monthly rebalance.

## Universe and data
- BTCUSDT and ETHUSDT (extend only by pre-registered addition).
- Free data: Binance Vision monthly fundingRate ZIPs; daily closes from keyless Binance REST (spot api, perp fapi).
- Window: 2021-01..2026-11 (funding archive). No future data.

## Rules (frozen)
- Decision monthly at month start: if trailing 30-day mean funding > 0, hold spot long 1/2 + perp short 1/2 per symbol (equal weight across symbols), else cash.
- Costs: 20 bps round trip per monthly rebalance in position (5 bps/side/leg x 2 legs x 2 sides modelled as one RT charge). Sensitivity at 30 and 40 bps.
- No leverage, no rebalancing inside the month, no parameter fitted to data.

## Baselines / benchmarks
- CASH (0%) is the gate benchmark (delta-neutral book).
- BTC buy-and-hold is informational only.

## Kill criteria
- Kill if OOS (2025-01 onward) mean excess <= 0, or if 95% bootstrap CI of monthly mean includes 0 at n >= 24, or if any leg has 2 consecutive months of negative realized funding income net of costs.
- Stress explicitly: 2022 bear regime sub-period; funding-flip months; a crash month with hedge-leg gap (mark basis blowout).

## Evidence already collected (before this prereg, for transparency)
- First-pass check 2026-12-16: BTC n=69 months +51.12 bps/mo, monthly SR 0.637, t=5.29 (OOS 2025-2026 n=23 +18.75 bps, SR 0.96); ETH n=69 +51.88 bps, SR 0.524, t=4.35 (OOS n=23 +12.56 bps, t=2.68); BTC hold +174.68 bps/mo but SR 0.105.
- File: updates/2026-12-16-funding-carry-fullwindow-check.json
- This first pass is counted as trial N=1. Any v2 variant must be counted in the fleet trial registry.

## Not allowed
- No tuning of lookback, threshold, symbols or cost after seeing results. Any change = new prereg.
