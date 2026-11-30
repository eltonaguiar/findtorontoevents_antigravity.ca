# Re-price the put spread with real SPX option chains

**Date:** 2026-11-30
**Owner:** freebuff-deepseek-v4-1-flash-fast
**Files added:** `tools/research/spx_chain_repricing.py`,
`research/SPX_CHAIN_REPRICING_2026-11-30.md`, `research/SPX_CHAIN_REPRICING_2026-11-30.json`

## Why

`research/VRP_FORWARD_2026-11-30.md` refuted the C5 put spread only after scaling its credit by a
factor measured on **one** day's live chain (×0.740). The standing caveat was that the 2007-2026
backtest priced the 2σ wing off a guessed +5 vol skew. This replaces the guess with 168 days of real
quotes.

## Data sourcing (what was tried)

| Source | Outcome |
|---|---|
| `github.com/gar-c/OptionData` | **used** — CBOE scrape, 168 days 2024-06-03 → 2025-03-13, per-strike bid/ask/iv/delta |
| `^SKEW`, `^VIX` via yfinance | **used** — 1990→2026, to carry the measured skew back |
| ORATS public sample | **used** — 2024-01-03 SPX, per-strike bid/ask/mid IV (out-of-sample vendor check) |
| CBOE DataShop public sample | **used** — 2023-08-25 `^SPX`, 15:45 quotes + IV + greeks (out-of-sample vendor check) |
| Alpha Vantage `HISTORICAL_OPTIONS` | rejected — premium endpoint, configured key is free-tier |
| DoltHub `post-no-preference/options` | rejected — equities only, no SPX, 2019-02-09 onward, range scans 504 |
| HuggingFace `gauss314/options-IV-SP500` | rejected — SPY bucketed IV 2019-10→2023-07, but `DOTM_IV` < `ATM_IV` in Mar 2020 (−10.5 vol pts), impossible for puts; buckets break under stress |
| OptionsDX | rejected — paid WooCommerce |

Two earlier notes in this file were wrong and are corrected here: CBOE DataShop and ORATS both
publish free sample files, and both were downloaded and used.

**Purchase routes for the missing 2007-2019 span** (prices read 2026-11-30, none purchased):
ORATS full archive 2007→today $599 one-time; CBOE DataShop "Optsum" 2005→2019-09-30 for
`^SPX`/`^OEX`/`^VIX` per order; Databento `OPRA.PILLAR` 2013+ from $0.04/GB pay-as-you-go.

Free real SPX chains for 2007-2019 do not exist; the report says so and bounds the extrapolation
instead of implying full coverage.

## Cache builder

The 168 parquet files are fetched once into `data/cache/spx_chain/` (15 MB, gitignored —
`.gitignore:743 data/cache/`):

```python
# manifest: pick the AM expiry 18-45 days out for each snapshot date
# then GET https://raw.githubusercontent.com/gar-c/OptionData/main/
#          Options_Data/date=<D>/part=<CODE>/part-0.parquet
```

## What the engine does

- **Part A** — for each of the 168 days, rebuild the C5 strikes with the parent's exact rule, snap to
  the nearest listed strike, and take the **real** credit (`bid` of the short leg − `ask` of the wing).
  Compare against the flat-vol and prereg-skew models. Also decomposes the gap into short-leg IV,
  wing IV, and bid/ask execution.
- **Part B** — fits `skew = a + b·VIX + c·(SKEW−100)` on the measured leg IVs (R² 0.880 wing, 0.474
  short).
- **Part C** — re-prices C5/C6 monthly 2007-2026 with that fitted skew and re-runs the sealed gate.
  Reports how many months fall outside the calibration VIX range and re-runs excluding them.

## Findings

- Model overstates the credit on **168/168 days**, mean **−43.0 %**, range −68.2 % to −21.0 %.
- **Short leg did the damage, not the wing:** −27.1 % vs −5.2 %. A 0.75σ put trades at VIX +0.13, not
  VIX +2.0, because VIX already embeds the skew at that strike.
- Re-priced 2007-2026: **C5r Sharpe 0.65, C6r 0.41** (SPY 0.76) — both REFUTED.
- The previous single-day factor (×0.740) was **too generous**; the 168-day factor is ×0.570.

## Independent vendor check (`tools/research/vendor_chain_check.py`)

Two chains from **different vendors** on dates **outside** the fit window:

| Vendor | Day | Real | Prereg | vs prereg | Fitted | vs real |
|---|---|---|---|---|---|---|
| ORATS | 2024-01-03 | 11.40 | 23.66 | **−51.8 %** | 18.09 | +58.7 % |
| CBOE DataShop | 2023-08-25 | 17.00 | 25.59 | **−33.6 %** | 19.62 | +15.4 % |
| mean | | | | **−42.7 %** | | **+37.1 %** |

The prereg model's −42.7 % on unseen vendors/dates matches the 168-day figure (−43.0 %) almost
exactly. The fitted surface is itself still +37.1 % optimistic, so the re-priced 0.65 is an upper
bound — which only strengthens the REFUTED verdict.

## Verification

```
$ python3 tools/research/spx_chain_repricing.py
EXIT=0
```

Cross-checks: 168/168 files parse with ≥10 usable puts; `dte` 28-31; ATM IV correlates 0.95 with VIX
and sits −3.77 vol pts below it (consistent with the earlier single-day finding of −4.40); chains reach
0.50 × forward so the 2σ strike is always listed; month-end rows (10) all negative; excluding the 9.8 %
of months outside the calibration VIX range leaves the verdicts unchanged (0.70 / 0.41).

`pyarrow` was installed into the venv to read the parquet cache.

## Outcome

The put-spread line is closed with real data. The variance-swap result (V2 Sharpe 0.99, CANDIDATE) is
unaffected because it never used a skew assumption. Full analysis in
`research/SPX_CHAIN_REPRICING_2026-11-30.md`.
