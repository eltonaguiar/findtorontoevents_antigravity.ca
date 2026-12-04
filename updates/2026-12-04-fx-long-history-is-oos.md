# FOREX in-sample period: the history was never missing, the filename was wrong

Date: 2026-12-04. PAPER ONLY.

## The symptom

Every FOREX rule in the H-301 battery was OOS-only: the FX panel "started
2021-12-06", so the IS/OOS split at 2018-12-31 put 100% of trades out of sample
and no FX rule could ever be shown to hold up in-sample as well.

## Root cause: two spellings of the same instrument

`data/cache/hub_scan/` carries both, and the long one has existed the whole time:

| file | rows | window | written by |
|---|---|---|---|
| `EURUSD=X_1d.csv` | 5,971 | 2003-12-01..2026-12-04 | data cron, ticker as-is |
| `EURUSD_X_1d.csv` | 1,300 | 2021-12-06..2026-12-04 | tools that sanitised `=` to `_` |
| `GBPUSD=X_1d.csv` | 5,983 | 2003-12-01..2026-12-04 | same contrast |
| `USDJPY=X_1d.csv` | 7,805 | **1996-10-30**..2026-12-04 | same contrast |
| `AUDUSD=X_1d.csv` | 5,347 | 2006-05-16..2026-12-04 | same contrast |

`ta_candle_sweep.load`, `registry_measure.frame` and `cot_pc_measure.load_prices`
all built the name themselves (`sym.replace("=", "_")`) and therefore read the
1,300-row file. So there was nothing to backfill — only a lookup to fix.

## Second find: the long file carries fake prints

Before using it, the data had to survive inspection. EURUSD's largest daily
moves were +17.3% on 2008-12-08 and −13.4% the next day; USDJPY +17.7% then
−15.5% on the same pair of days. A 17% single-day move in EURUSD is not a market
event, and the dates cluster on the 8th/9th of months in 2008 — corrected prints.

`panel_paths.clean_fx_spikes` quarantines a bar only when **both** tests pass:

1. `|r| > 5%` (a major pair moving more than 5% in a day is suspect), and
2. the two-day round trip is within 2% — the price came back to where it was.

Rule 2 is what makes 5% safe: a real event does not undo itself the next day.
Repairs found: **5 in EURUSD, 3 in USDJPY, 0 in GBPUSD/AUDUSD**.

Real events were deliberately left alone and are worth naming because they look
similar: USDJPY −6.7% on 1998-10-07 (yen surge), the AUDUSD ±5-9% cluster in
October 2008 (GFC), GBPUSD −7.6% on 2016-06-27 (Brexit).

The repair keeps the calendar honest: the bad bar's close becomes the previous
close and its O/H/L collapse onto it, so it contributes no range and cannot
trigger a 2.5×ATR stop. Every repaired bar is listed with its raw and next-day
move.

## The answer, now measurable

Re-ran the H-301 FOREX cells with the **rules and gate unchanged** (this is a
data fix, not a new hypothesis): 20 cells measured, **0 survivors**.

| cell | n | IS n | IS mean | IS t | OOS n | OOS mean | OOS t |
|---|---|---|---|---|---|---|---|
| rsi2_lt10_h5 | 2871 | 1946 | −0.052 | −1.61 | 925 | +0.011 | 0.29 |
| rsi2_lt5_h3 | 3329 | 2244 | −0.003 | −0.12 | 1085 | −0.076 | −2.67 |
| rsi14_lt30_above200_h10 | 162 | 102 | +0.172 | 1.18 | 60 | −0.067 | −0.29 |
| macd_cross_h10 | 867 | 582 | −0.008 | −0.11 | 285 | +0.053 | 0.57 |
| bb_break_up_h10 | 516 | 344 | −0.067 | −0.71 | 172 | −0.007 | −0.06 |
| bb_revert_lo_h5 | 621 | 411 | −0.103 | −1.38 | 210 | +0.102 | 1.02 |
| donchian20_h10 | 534 | 371 | +0.030 | 0.31 | 163 | −0.053 | −0.48 |
| donchian55_h20 | 251 | 175 | −0.150 | −0.70 | 76 | −0.268 | −1.16 |
| keltner_up_h10 | 513 | 359 | +0.001 | 0.01 | 154 | −0.178 | −1.54 |
| engulf_bull_h5 | 444 | 429 | +0.066 | 0.98 | 15 | −0.125 | −0.43 |
| hammer_h5 | 520 | 351 | +0.095 | 1.38 | 169 | −0.196 | −2.47 |
| soldiers_h5 | 727 | 584 | −0.086 | −1.37 | 143 | −0.337 | −3.89 |
| gap_up_h5 | 792 | 519 | +0.013 | 0.23 | 273 | −0.089 | −1.51 |
| gap_dn_reversal_h5 | 821 | 541 | −0.083 | −1.54 | 280 | −0.011 | −0.15 |
| engulf_bear_h5 | 416 | 407 | +0.101 | 1.26 | 9 | +0.114 | 0.40 |
| star_h5 | 526 | 379 | +0.048 | 0.65 | 147 | −0.173 | −2.31 |
| crows_h5 | 656 | 565 | −0.037 | −0.57 | 91 | −0.112 | −0.78 |
| trend_template_h20 | 380 | 267 | −0.167 | −1.22 | 113 | +0.087 | 0.46 |
| vcp_break_h10 | 60 | 44 | −0.358 | −1.27 | 16 | +0.166 | 0.45 |
| mom_12_1_h20 | 737 | 473 | −0.006 | −0.05 | 264 | +0.071 | 0.57 |

Bonferroni bar for 20 tests: |t| ≈ 3.02. Nothing is close.

The pattern is the one noise produces: four cells that are positive in-sample
flip negative out of sample (hammer +0.095 → −0.196, star +0.048 → −0.173,
keltner +0.001 → −0.178, engulf_bull +0.066 → −0.125), and the two largest
samples are negative in both halves. **The previous "no FX edge" reading was not
hiding anything behind the short window — with 20 years of data, FOREX actively
fails these rules in-sample.**

## Hub rows that move because of this

`registry_measure` had the same bug, so its FX rows were also 2021-only:

| row | before | after |
|---|---|---|
| FX-10 | n=456, mean −0.054, t=−1.45 | **n=1,643, mean −0.036, t=−1.71** |
| FX-02 | not measurable | n=502, mean −0.061, t=−0.63 |
| FX-06 | not measurable | n=230, mean −0.131, t=−1.25 |
| FX-09 | not measurable | n=1,104, mean −0.023, t=−1.18 |

And the COT/FX measurement (H-295 `FX-05`) went from n=620 to **n=933 with a
real split** (IS n=680, mean −0.017; OOS n=253, mean −0.128), still
**REJECTED** (t=−0.18). A previous rejection now has 50% more data and holds —
that is the useful outcome, not a flip.

## Code

- `tools/panel_paths.py` (new) — `panel_file()` resolves a symbol to the
  candidate CSV with the **most rows** instead of one spelling, caches per
  process, and `describe()` prints the chosen file next to every rejected
  candidate so a short read is diagnosable. `clean_fx_spikes()` is the
  quarantine above.
- `tools/ta_candle_sweep.py` — `load()` uses the resolver + quarantine; new
  `--classes FOREX` subset flag (the full battery writes a 27 MB file).
- `tools/registry_measure.py`, `tools/cot_pc_measure.py` — `frame()` /
  `load_prices()` use the resolver + quarantine.

## Verification

- `python3 -m py_compile` on all four tools — OK.
- `panel_paths.describe()`: `EURUSD=X: chose EURUSD=X_1d.csv from EURUSD=X_1d.csv(5972), EURUSD_X_1d.csv(1301)` (and the same for the other three).
- Repair audit: 8 repairs, all 2008 8th/9th prints, each with raw and next-day
  move; after cleaning max |daily r| is EURUSD 3.5%, USDJPY 6.7% (the real 1998
  yen day), GBPUSD 7.6% (Brexit), AUDUSD 9.4% (GFC).
- `--classes FOREX` run: 20 cells, 0 survivors, IS n up to 2,244.
- **No regression in other classes**: `--classes ETF` still returns its known
  survivors (rsi2_lt10_h5 OOS t=3.87, keltner OOS t=3.80, mom_12_1 OOS t=3.69),
  i.e. the resolver picks the same files for non-FX symbols.
- `registry_measure` and `cot_pc_measure` re-run; numbers above are from those runs.

## Limitations

- FOREX has no volume, so the volume-dependent rule cannot fire there: 20 of 21
  cells are measurable, `vol_break_h10` is structurally absent, not "failed".
- The 5% + 2%-reversal rule catches corrected prints only; a bad print that
  never reverts is indistinguishable from an event and is kept.
- Repaired bars are close-flat (O=H=L=C), which slightly damps ATR and any
  intrabar stop around those eight days.
- Generated side-artifacts (`research/theory_lab/observe_ledger.json`,
  `docs/strategy_hub/submissions/buffy_registry_daily.json`) are not committed
  here; the pipeline regenerates them, and this checkout predates other agents'
  edits to those files.
