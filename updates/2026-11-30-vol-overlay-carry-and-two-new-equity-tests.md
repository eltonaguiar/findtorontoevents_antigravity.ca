# Vol-target sizing overlay, netted funding carry, and two new equity tests

**Date:** 2026-11-30 · branch `ml/vol-overlay-carry-equity-tests-20261130`

## What was broken / missing

1. The volatility model (`ml_direction_honest/vol_sizing.py`) proved forward vol is predictable
   (R² 0.31, IC 0.62) but **nothing in `alpha_engine` consumed it**. Sizing in production used
   `charter_position_sizer` (caller-supplied daily vol) and `slippage_model.vol_targeted_multiplier`
   (20-day trailing vol from Binance) — neither used the fitted model.
2. The funding-carry claim was quoted **gross**. Four taker legs, two slippage crossings and a
   wallet transfer had never been charged against it.
3. Direction/technical research had hit a null on crypto and the equity factor list was closed,
   so the two suggestions not yet tested — "stocks that continually go up" and "beat their
   earnings" — had no result.

## What changed

| File | Change |
|---|---|
| `alpha_engine/vol_target_overlay.py` | **new** — pure functions `size_multiplier`, `apply_to_pick`, `apply_to_picks`, `summarize`. `w = clip(target_bps/forecast_bps, 0.25, 2.0)`; missing forecast ⇒ 1.0 (never silently shrinks). Stamps `vol_overlay` with pre/post notional. No I/O at import. |
| `ml_direction_honest/vol_forecast_live.py` | **new** — fits the same HGB on all labelled bars, predicts forward 6-bar vol at the latest bar per symbol, then applies the overlay to real picks from `dashboard_data.json`. Writes `artifacts/vol_forecast_live.{json,md}`. |
| `ml_direction_honest/funding_carry_net.py` | **new** — charges 53 bp round trip (spot 10 + perp 5 per turn, 4 bp slippage per turn, 15 bp transfer once) against funding received; reports gross/net APR at 30/90/365-day holds and break-even days. |
| `tools/research/equity_persistence_accel.py` | **new** — T250 (36-month hit-rate) and T251 (earnings acceleration), 60/40 + purge, 12 bp/leg, |t| ≥ 2.8 both halves. |
| `research/prereg_T250_T251_2026-11-30.md` | **new** — sealed before running. |
| `reports/hypothesis_registry.json` | H-262, H-263 registered before the run. |
| `research/T250_PERSISTENCE_2026-11-30.json`, `research/T251_EARN_ACCEL_2026-11-30.json`, `research/T250_T251_RESULTS_2026-11-30.md`, `research/NEGATIVE_RESULTS_FACTORS_2026-11-30.md` | results + ledger rows. |

## Verification (actual runs, exit 0)

**Overlay** — 10/10 symbols fitted (13.2k–14.8k bars each), 2/2 live crypto picks covered:

```
BTCUSDT 322.4bp  ETHUSDT 353.7bp  BNBUSDT 359.1bp  SOLUSDT 367.7bp  XRPUSDT 363.8bp
ADAUSDT 345.2bp  DOGEUSDT 398.8bp  DOTUSDT 423.5bp  AVAXUSDT 441.3bp  LINKUSDT 389.9bp
target (median) 365.8bp -> multipliers 1.034 / 1.084 / 1.135
notional 400.00 -> 433.72 at a $10,000 portfolio (2 picks)
```

So the overlay **does** change real pick sizes — modestly today because every forecast sits near the
median target. It is a risk scaler, not a pick filter: direction still has no edge after costs.

**Funding carry** — 21 symbols, 12 with positive mean funding, **0/21 net-positive at a 30-day
hold**. Best is LINKUSDT: +4.64% gross APR → **−1.80%** net at 30 days, break-even 41.6 days;
at a 365-day hold it nets +4.12%. The carry trade only pays if you hold for months and pay the
four legs once.

**New equity tests** — both REFUTED:

- T250 persistence: long/short −90.0 bp/mo IS (t −3.46), −48.2 bp/mo OOS. The raw long-only line
  (+1.38%/mo OOS) is **beta** — the equal-weight universe made +1.56%/mo. Excess vs universe is
  −37.2 bp/mo IS (t −2.77), −18.2 bp/mo OOS. Consistently-up names are a low-vol signature.
- T251 earnings acceleration: IS −71.4 bp (t −0.76), OOS +272.3 bp (t +2.37). Fails the both-halves
  gate. OOS excess vs universe is +187.5 bp (t 3.05) but 44 overlapping 60-day cohorts ≈ 15
  independent observations — a candidate for a non-overlapping re-test, not a finding.
- "Beat earnings" in the literal sense **cannot be tested** on this cache: it holds actual EPS/NI,
  not consensus estimates.

## Not done / limits

- The overlay is not called from `production_scanner.py`; it is a callable overlay plus a live
  forecast artifact. Wiring it into the scan is a separate, reviewable change.
- Forecasts are as of the last cached 4h bar (2026-11-22 in this clone), not live.
- Nothing written to MySQL; no picks emitted. Research + sizing only.

## Addendum — T251b, the overlap-corrected re-test (2026-11-30)

**What was broken:** T251's out-of-sample half (+187.5 bp vs the universe, t +3.05) was computed on
44 monthly cohorts whose 60-trading-day holds overlap, i.e. ~15 independent observations counted as
44. The T251 report itself named this as the reason not to promote it.

**What changed:** `tools/research/equity_persistence_accel.py` gained `--t251b`. T251's event and
book construction were factored into `_t251_events()` / `_t251_book()` (no numerical change — see
verification below) and `_select_nonoverlapping()` keeps a cohort only when all of its entry dates
are after the previous kept cohort's latest exit. New prereg:
`research/prereg_T251B_nonoverlap_2026-11-30.md` (sealed before running). Registry: H-264.

**Result:** 109 eligible cohorts → 39 kept (22 IS / 16 OOS), 0 overlapping pairs, median spacing 150
days. Long/short −32.4 bp IS (t −0.22), +251.1 bp OOS (t +1.15) → **REFUTED**. Long-minus-universe
falls from t 3.05 to t 1.82. The OOS sample (16) is below the preregistered floor of 20, so the run
could only fail or be declared underpowered; it fails on the in-sample half independently.

**Verification:**
- `py_compile` clean; `--t251b` and the default path both exit 0.
- Refactor regression: the default run reproduces T250 and T251 **exactly** — every `mean`/`t`/`n`
  for `ls`, `long_excess` and `universe` in both halves compares `SAME` against the pre-refactor
  JSON (`/tmp/*_prev.json`), verdicts unchanged.
- Non-overlap is verified in-code (`overlapping_pairs`), not just claimed: 0.
- Trial count 571 → 572; nothing promoted, wired, or written to any picks table.
