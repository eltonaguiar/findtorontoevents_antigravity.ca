# Replica strip cost on NDX and RUT chains — the 0.75 assumption was wrong in both directions

Engine: `tools/research/varswap_strip_multi.py` → `research/VAR_SWAP_STRIP_MULTI_2026-12-01.json`.

`research/VAR_SWAP_STRIP_AUDIT_2026-11-30.md` measured the executable round-trip cost of a static
`1/K²` option strip on 168 real SPX chains: **0.228 vol points**, 30 % of the sealed 0.75 assumption.
The four-market test then charged the same 0.75 to NDX, RUT and SX5E with no evidence whatsoever.
This measures those markets' own chains.

## Method

Identical to the SPX audit — Carr-Madan / CBOE discrete strip, `r = 0`, out-of-the-money options
priced at bid, mid and ask separately, so `(ask vol − bid vol)/2` is the round-trip cost of the
replica. One difference: the cached SPX chains carried a forward, yfinance does not, so `F` is
recovered from put-call parity at the strike with the smallest `|call − put|` mid
(`F = K + C − P`), which is exact for European options at `r = 0`.

**Limitation, stated first.** This is one snapshot per market (2026-12-01, expiry 2026-12-31, 30 DTE),
not a 168-day history — yfinance serves no historical chains. It answers "is 0.75 in the right
ballpark for these markets", not "what is the time-average cost".

## The control that makes the snapshot credible

SPX was measured in the same snapshot on purpose, as a control against the 168-day history:

| | half-spread (vol pts) |
|---|---|
| SPX, this snapshot (30 DTE) | **0.230** |
| SPX, 168 chains 2024-06→2025-03, median | **0.228** |
| same history, p10 / p90 | 0.172 / 0.360 |

The snapshot reproduces the historical median to 0.002 vol points and sits inside the 10th–90th
percentile band. Whatever bias the snapshot carries, it applies to all three markets equally, which
is what licenses using it as a level check.

## Measured

| Market | strip mid | bid | ask | half-spread | vs assumed 0.75 |
|---|---|---|---|---|---|
| SPX | 21.97 | 21.73 | 22.19 | **0.230** | 30.6 % |
| NDX | 30.80 | 29.42 | 32.12 | **1.350** | **180.0 %** |
| RUT | 24.26 | 23.55 | 24.95 | **0.699** | 93.2 % |
| SX5E | — | — | — | **not measurable** | — |

NDX is the finding. Its replica band is 2.70 vol points wide against SPX's 0.46 — roughly 4× wider
relative to the strip level (4.4 % of vol vs 1.0 %), which is the liquidity difference between NDX
options and the SPX/SPY complex, not a data artefact.

**SX5E cannot be measured from free sources.** Yahoo returns no listed expiries for `^STOXX50E`;
Eurex settlement files and the commercial vendors (ORATS, CBOE DataShop, OptionMetrics) are the only
routes and all are paid. Its 0.75 therefore remains a **sealed assumption with no evidence behind
it**, and every SX5E figure in this thread inherits that.

## What it does to the gate

Spread enters the sealed engine as `K_eff = K − spread/100`, so a wider spread lowers the effective
strike and the seller's edge. Re-running the sealed V2 rule at the measured spread (OOS, 82 months):

| Market | spread | Sharpe | Δ vs 0.75 | ann % | MDD % | t |
|---|---|---|---|---|---|---|
| SPX | 0.230 | **+1.18** | **+0.19** | +50.39 | −60.11 | **+2.98** |
| NDX | 1.350 | +0.36 | **−0.21** | +16.51 | −73.44 | +0.80 |
| RUT | 0.699 | +0.44 | +0.02 | +12.50 | −34.91 | +1.25 |
| SX5E | 0.750 *(assumed)* | +0.81 | 0.00 | +40.00 | −76.25 | +1.86 |

- **The assumption was wrong in both directions.** SPX was over-charged by 3.3× (too pessimistic);
  NDX was under-charged by 1.8× (too optimistic); RUT was close.
- **SPX improves materially:** t 2.53 → **2.98**, which clears the four-market Bonferroni threshold
  of `|t| ≥ 2.498` that it previously passed only marginally (p ≈ 0.012 against 0.0125).
- **NDX degrades to insignificance:** t 1.25 → 0.80, Sharpe 0.57 → 0.36.
- **No clause verdict flips.** SPX still fails the drawdown clause (−60.11 % against a −39.7 % limit
  of 1.5× its own buy-and-hold), and NDX, RUT and SX5E still fail two or more clauses. The
  four-market conclusion from `research/VAR_SWAP_MULTI_INDEX_V2_2026-12-01.md` stands.

## The honest reading

Measuring the cost did not rescue the premium, but it did re-rank the markets. The correct summary
is now: **SPX is the one market where the trade is cheap enough to be statistically distinguishable
(t ≈ 3.0), and even there it fails its own risk budget by 20 vol points of drawdown.** NDX was never
a candidate — its replica costs 1.35 vol points a roll, which is more than half the average premium
being harvested. SX5E is unresolved: it looks the second-best on paper and its cost is completely
unverified, which is a reason for caution, not for inclusion.

One snapshot is thin evidence for a cost that is paid every month for 82 months. The SPX control
suggests the level is right, but a proper answer needs a historical chain source for NDX/RUT — the
same paid-data blocker already recorded for 2007-2019 SPX chains.

## Verification

- SPX control: snapshot 0.230 vs 168-chain median 0.228, inside p10–p90. The method reproduces a
  known measurement, so the NDX/RUT numbers are measured the same way rather than assumed.
- Script exits 0; every market's expiry, DTE, synthetic forward, strike counts and the lowest strike
  as a fraction of forward are written to the JSON, so the strip truncation is auditable.
- Re-running twice gives SPX 0.229/0.230 and RUT 0.699/0.700 across two snapshots a minute apart,
  i.e. the measurement is stable at the third decimal.
