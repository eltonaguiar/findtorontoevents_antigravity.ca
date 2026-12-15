# PREREG 2026-12-14 — Crypto perpetual funding carry (spot vs perp)

## Rule (frozen, no tuning after this doc)
- Asset universe: BTC, ETH, BNB, XRP (spot + perp pairs on Binance).
- Signal, monthly: trailing 30d mean of Binance perpetual funding rate.
  - mean > 0 -> carry LONG: buy spot, sell perp (collect positive funding)
  - else -> cash (no position)
- Horizon: rebalance monthly; hold one month.
- Fees: round-trip on BOTH legs at uniform 5 bps/side => 20 bps round-trip
  per position-month (4 sides across the two instruments).
- Kill / refutation gate (IS): if funding income alone does not cover the
  two-leg round-trip fees in-sample, the hypothesis is dead.

## Measurement rule (KILOCODE round-3, adopted 2026-12-15)
- DSR gates on EXCESS returns vs benchmark, not raw returns.
- Multiplicity penalty counts the whole estate's trials (N ~ 45-60), not M=4.
- Benchmarks evaluated: (a) cash (0%/mo), (b) BTC buy-hold (spot total return).

## Computed results (pooled 4 assets, monthly)
- Excess vs CASH:
    IS n=47 SR=0.578 mean=+103.4bps/mo; full-estate DSR N=45 = 1.000,
    N=60 = 1.000 (>= 0.95 gate: PASS).
    OOS n=35 mean=+26.4bps/mo.
- Excess vs BTC BUY-HOLD:
    IS SR=-0.210 mean=-419.3bps/mo; DSR N=45 and N=60 = 0.000 (FAIL).
    OOS mean=-173.0bps/mo. BTC spot returned ~+5%/mo over OOS; carry income
    cannot beat buy-hold. This benchmark is not met.
- Verdict: qualifies on excess-vs-cash under the full-estate multiplicity
  penalty; does NOT qualify on excess-vs-BTC-buy-hold. Registered as a forward
  PAPER slot (slot 5) with the promote/kill gate below, and the cash-excess
  result is the reference; the BTC-hold shortfall is recorded and not masked.

## Gate benchmark (delta-neutral strategy)
The strategy is delta-neutral (spot long + perp short): the carry PnL is
funding income net of fees; there is no directional price exposure. Therefore
the gate is EXCESS-vs-CASH. Excess-vs-BTC-buy-hold (DSR 0.000) is INFORMATIONAL
ONLY — a delta-neutral carry book is not designed to beat a long-biased spot
hold, and failing that benchmark is not a kill trigger.

## Collateral-yield answer (does margin collateral earn interest?)
NO for the standard setup. On Binance USDⓈ-M Futures, USDT/USDC posted as
margin collateral in the Futures wallet does NOT accrue interest (Binance
Futures trading rules / wallet docs; balances sit idle, yield only via separate
Earn/Flexible Savings products, which are not the position's collateral). The
spot leg is fully deployed (not borrowed), so no borrow interest either.
Implication: the cash opportunity cost of posting collateral is real and is
exactly what the excess-vs-CASH benchmark captures; do NOT credit any hidden
collateral yield to the strategy. (If yield-bearing collateral such as BFUSD
were ever used, that yield would be an addition — but it is not part of this
pre-registered rule and is not counted.)

## Slot 5 paper registration (forward)
- Instrument: 4-currency equal-weight carry book.
- Promote gate (after >= 12 months forward): forward excess-vs-cash mean > 0
  AND 95% CI excludes 0 AND cash-excess DSR stays >= 0.95 at N>=45
  AND no single-leg fee blowout (funding income per month >= fees).
- Kill gate (any): forward excess-vs-cash 95% CI includes 0 after 12 months,
  or trailing 3-mo funding income < fees, or any leg's realized funding turns
  negative for 2 consecutive months (structural break in the carry regime).
- Reporting: monthly mark appended under tracker Section 2 slot 5.

## Artifacts
- This doc: docs/PREREG_crypto_funding_carry_2026-12-14.md
- Numbers: docs/review_2026-12-14/crypto_funding_carry_isoos.json
- Source data: diag/funding_rates_4.json (Binance fapi funding history)
