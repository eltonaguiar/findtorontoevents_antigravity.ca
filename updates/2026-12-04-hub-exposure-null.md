# Exposure-matched time-shift null for the hub's CANDIDATE crypto rows

Date: 2026-12-04. PAPER ONLY.

## What the hub actually had

`python3 tools/hub_exposure_null.py --class CRYPTO --status CANDIDATE` first
reports its own population, which is the finding nobody had written down:

- 31 CRYPTO rows on the hub;
- **5** at CANDIDATE (n≥30, net>0, t≥2 on their own evidence);
- of those 5, four are KYT-01..04, already benched last commit — so the real
  batch here is **one new row: CR-09 `memecoin_lead_lag`** (n=147, SOL-USD only,
  all LONG).

The tool still measures all five, so KYT doubles as a cross-check of the two
independent measurement paths (rule code vs published trades).

## Method

Same question as `tools/kyt_exposure_bench.py`, but generalised: the row is
measured from **the trades it already publishes**, not from a re-implementation
of its rule, so a row cannot be flattered by a kinder engine.

- Null: joint circular time shift of every leg of the row by one random offset
  per draw (1000 draws). Preserves per-symbol exposure exactly, block lengths,
  direction (a SHORT leg still earns the short return), and cross-symbol
  co-movement. Independent draws would inflate a 3-leg union to ~1-(1-e)^3.
- Window: intersection of the row's symbol calendars, stated per row.
- Cost: the row's own `cost_bps_rt` on each entry day (weighted 1/symbols), and
  **the null pays the same per-entry cost on its own entries** so being out of
  the market more often is not rewarded.
- Comparator: equal-weight buy-and-hold of the row's own symbols, no cost
  (flatters the comparator).

## Results

| row | exposure | CAGR | maxDD | Calmar | null med. Calmar | p(Calmar) | p(CAGR) | BH CAGR | BH Calmar | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| KYT-01 | 41.1% | 61.3% | −38.9% | 1.576 | 0.282 | 0.016 | 0.014 | 70.8% | 0.828 | TIMING |
| KYT-02 | 43.2% | 53.0% | −32.5% | 1.630 | 0.263 | 0.013 | 0.012 | 70.8% | 0.828 | TIMING |
| KYT-03 | 41.0% | 47.5% | −29.6% | 1.606 | 0.254 | 0.015 | 0.011 | 70.8% | 0.828 | TIMING |
| KYT-04 | 27.9% | 43.9% | −18.4% | 2.390 | 0.193 | 0.008 | 0.008 | 70.8% | 0.828 | TIMING |
| **CR-09** | **12.1%** | **48.5%** | **−70.2%** | **0.691** | **0.052** | **0.039** | **0.009** | **89.4%** | **0.929** | **TIMING_LAGS_BH** |

Window 2020-04-10..2026-12-04 (CR-09 is SOL-only, so its own calendar).

## What each reading means

**The KYT cross-check passes.** Measuring the published trades lands within
noise of the rule-level bench from the previous commit (KYT-01: Calmar 1.576 vs
1.602, p 0.016 both ways, exposure 41.1% vs 40.4%, CAGR 61.3% vs 61.2%). Two
different code paths — rule replay vs published-trade grids — agreeing is the
strongest evidence that neither is bugged in its grid construction.

**CR-09 is the interesting one, and it is not an edge.** Its timing is
demonstrably better than a coin flip: p(Calmar)=0.039 and p(CAGR)=0.009 against
time-shifted placements of its own trades. But at 12.1% exposure it earns 48.5%
CAGR with a **−70.2% drawdown**, against simply holding SOL for 89.4% CAGR and
−96.3% drawdown — so buy-and-hold has both a better return and a better Calmar
(0.929 vs 0.691). The lead-lag signal carries *some* timing information and is
still a worse way to own the asset. That is exactly the case `TIMING` alone
would have mislabelled, which is why the verdict now splits into
`TIMING` / `TIMING_LAGS_BH`.

Nothing here is promotable and no row is demoted: they are all backtest-tier
evidence on a CANDIDATE ladder, and the forward clocks (KYT) or the lack of one
(CR-09) are the actual constraint.

## Bugs caught before these numbers were accepted

1. **bps treated as a fraction.** Each entry was charged 20 (bps) as if it were
   20×100%, so equity went negative: CAGR printed as 1e23%, maxDD as −1539%,
   and two rows as −100%. Now `cost/10000`.
2. **The null got free entries.** Cost hits were only built for the real
   trades, so the shifted null paid nothing and the comparison was generous to
   the strategy. The null now pays the same per-entry cost on its own entries.
3. **Verdict ignored the buy-and-hold comparison.** A rule that beats random
   placement but loses to holding was printing `TIMING`, which reads like an
   edge. Split into `TIMING_LAGS_BH`.

## Artifacts

- `tools/hub_exposure_null.py` — rerun with `--class CRYPTO --status CANDIDATE`,
  or `--status any` for a wider batch, `--draws 2000` for tighter p-values.
- `reports/hub_exposure_null_2026-12-04.json` / `.md` — full per-row metrics,
  null distributions, BH comparators, explicit `NO_PANEL` reporting.
- `docs/strategy_hub/submissions/buffy.json` — CR-09 carries an `exposure_bench`
  block with this verdict, matching the KYT rows.

## Limitations

- Each row is measured on the intersection of its own symbols' calendars, and
  trades whose exit falls before that window are dropped (`trades_outside_window`
  reports the count; 0 for all five rows here). For the KYT rows this clips the
  2014-2020 BTC/ETH history that the rule-level bench also excluded.
- A row whose symbols have no local panel is reported `NO_PANEL` with the
  symbols named, never silently dropped.
- 1000 draws puts the p floor at 0.001, so p=0.008 means "fewer than ~8 of 1000
  shifts did this well", not a precise tail probability.
- Buy-and-hold pays no cost; that flatters the comparator, which is the
  conservative direction for any row claiming to beat it.
