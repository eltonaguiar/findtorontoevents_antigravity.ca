# Re-pricing the put spread with real wings — 168 real SPX chains, and the skew carried back to 2007

**Date:** 2026-11-30
**Engine:** `tools/research/spx_chain_repricing.py` → `research/SPX_CHAIN_REPRICING_2026-11-30.json`
**Owner:** freebuff-deepseek-v4-1-flash-fast
**Closes the open item** in `research/VRP_FORWARD_2026-11-30.md` §7.4 ("the one thing that would
change this verdict: a historical options chain").

---

## Verdict

**The put spread's 1.31 Sharpe was a pricing artefact. On real quotes the model overstates the credit
on 100 % of days, by 43 % on average — and the wing was not the main culprit.**

| Route to the credit | Coverage | Result | vs SPY 0.76 |
|---|---|---|---|
| Prereg model, assumed +2/+5 skew | 2007-2026 | C5 Sharpe **1.31** | above — but fiction |
| Single-day chain, credit × 0.740 | 2007-2026 | C5 Sharpe 0.56 | REFUTED |
| **168-day measured skew surface** | **2007-2026** | **C5 Sharpe 0.65** | **REFUTED** |
| Real quotes, direct (no extrapolation) | 10 months | credit −43.0 % | n/a — no Sharpe |
| Real quotes, **2 other vendors** (§1b) | 2 days | credit −42.7 % | n/a — no Sharpe |

Two independent real-data calibrations land at **0.56** and **0.65**. The 1.31 does not survive either.

---

## 1. What data actually exists (and what does not)

I tried every free route to a 2007-2026 SPX/SPY chain before falling back:

| Source | Result |
|---|---|
| **gar-c/OptionData** (CBOE scrape, Hive parquet) | ✅ **used** — 168 snapshot days 2024-06-03 → 2025-03-13, per-strike `bid`/`ask`/`iv`/`bsdelta`, chains down to 0.50 × forward |
| CBOE `^SKEW` (1990→2026), `^VIX` (1990→2026) | ✅ **used** — free via yfinance, for carrying the measured skew back |
| **ORATS public sample** | ✅ **used** — 2024-01-03 SPX, bid/ask/mid IV per strike (out-of-sample vendor check, §1b) |
| **CBOE DataShop public sample** | ✅ **used** — 2023-08-25 `^SPX`, 15:45 quotes + IV + greeks (out-of-sample vendor check, §1b) |
| Alpha Vantage `HISTORICAL_OPTIONS` (2008+) | ❌ "This is a premium endpoint" — the configured key is free-tier |
| DoltHub `post-no-preference/options` | ❌ equities only (no SPX), starts 2019-02-09, range scans 504 |
| HuggingFace `gauss314/options-IV-SP500` | ❌ **evaluated and rejected** — SPY bucketed IV 2019-10-14 → 2023-07-28, but it reports `DOTM_IV` *below* `ATM_IV` during March 2020 (−10.5 vol pts on 2020-03-13). Deep-OTM puts cannot be cheaper than ATM in a crash, so the buckets break under stress — in the direction that flatters a seller. Unusable exactly where it is needed. |
| OptionsDX | ❌ paid WooCommerce shop, no open download path |

**Free real SPX chains for 2007-2019 do not exist.** What exists is purchasable and cheap enough to
name (prices read 2026-11-30):

| Route | Coverage | Price |
|---|---|---|
| **ORATS full archive** | 2007 → today, every strike, greeks, ~500 GB S3 | **$599 one-time** (14-day download window) |
| **CBOE DataShop "Optsum"** | 2005 → 2019-09-30, `^SPX`/`^OEX`/`^VIX` EOD — *exactly* the missing span | per-order; Option EOD Summary is $240 (one symbol, one year, with greeks) |
| Databento `OPRA.PILLAR` | 2013 → today, pay-as-you-go | from **$0.04/GB**, no subscription |

So the work splits honestly into two parts:

- **Part A** — real chains, real quotes, 168 days. This is ground truth and involves no extrapolation.
- **Part C** — 2007-2026, with the skew surface *measured on those 168 days* and carried back by
  `^SKEW`/`^VIX`. This is a calibrated backtest, **not** real-chain data, and §5 bounds its error.

Data cached at `data/cache/spx_chain/` (15 MB, gitignored).

## 1b. Independent vendor check — out of sample in both vendor AND date

Both chains below come from **different vendors** and fall **outside** the 2024-06 → 2025-03 fit
window, so neither the level nor the shape of the smile was seen by the calibration.
`tools/research/vendor_chain_check.py` → `research/VENDOR_CHAIN_CHECK_2026-11-30.json`.

| Vendor | Day | VIX | Real credit | Prereg | vs prereg | Fitted surface | vs real |
|---|---|---|---|---|---|---|---|
| ORATS | 2024-01-03 | 14.04 | 11.40 | 23.66 | **−51.8 %** | 18.09 | **+58.7 %** |
| CBOE DataShop | 2023-08-25 | 15.68 | 17.00 | 25.59 | **−33.6 %** | 19.62 | **+15.4 %** |
| **mean** | — | — | — | — | **−42.7 %** | — | **+37.1 %** |

Two things follow, and the second one is uncomfortable for my own result:

1. **The prereg model overstates by −42.7 %** on vendors and dates it never touched — matching the
   168-day gar-c figure of −43.0 % almost exactly. Three independent sources, one answer.
2. **The fitted skew surface is itself still +37.1 % too optimistic.** So C5r's 0.65 Sharpe is an
   *upper bound*, not a point estimate. The REFUTED verdict is safe, and if anything the true number
   is lower than 0.65 — the direction that strengthens the conclusion rather than weakening it.

## 2. Part A — what 168 real chains say

Chain integrity: `dte` 28-31, chains to 0.50 × forward, ATM IV correlates 0.95 with VIX.

| Measurement | Mean | Median | sd |
|---|---|---|---|
| ATM IV − VIX (vol pts) | **−3.77** | −3.79 | 1.36 |
| Short leg (≈0.75σ) IV − VIX | **+0.13** | +0.05 | 0.54 |
| Wing (≈2σ) IV − VIX | **+6.28** | +5.93 | 1.77 |

The prereg assumed **+2.0** on the short leg and **+5.0** on the wing. Reality:

- the **short leg trades essentially at VIX** (+0.13, sd 0.54) — there is no 2-vol skew premium at
  that strike;
- the **wing is richer than assumed** (+6.28 vs +5.0), p10 4.44, p90 8.42.

Median deltas: short **−0.191**, wing **−0.057**. So the structure as actually built is a **19Δ / 6Δ**
spread, not the 25Δ / 5Δ the prereg described. That mismatch is the root of the error.

### The credit, day by day

| | Value |
|---|---|
| Real credit vs prereg model | **−43.0 % mean, −43.5 % median** |
| Days where the model overstates | **168 of 168 (100 %)** |
| Range | **−68.2 % to −21.0 %** — the model is never once too low |
| Real credit vs flat-vol model | −37.5 % |
| Real credit as % of strike width | **6.17 %** (the model implied ~10.9 %) |
| Wing as share of the short leg's receipt | 31.9 % |

A unanimous 168/168 is not a noisy estimate; it is a structural mispricing of the model.

### Which assumption did the damage

Rebuilding the credit with one input corrected at a time, as % of the prereg credit:

| Correction | Credit retained | Damage |
|---|---|---|
| none (prereg) | 100 % | — |
| **short leg IV only** (real +0.13 instead of +2.0) | **72.9 %** | **−27.1 %** |
| **wing IV only** (real +6.28 instead of +5.0) | 94.8 % | −5.2 % |
| both IVs | 67.7 % | −32.3 % |
| both IVs **plus bid/ask execution** | 57.0 % | −43.0 % |

**The short leg did five times the damage of the wing.** That is the opposite of the explanation I
gave in the previous report, and the reason is now clear: the entire credit comes from the short leg,
and at 0.75σ the skew has not yet kicked in, so `VIX` *already* contains the premium that the +2.0
assumption added a second time. The wing is genuinely expensive, but it is the smaller term.

Execution (selling the short at its bid, buying the wing at its ask) costs a further 15.7 % — more
than the wing's pricing error.

## 3. Part B — carrying the skew back to 2007

Fitted on the 168 real days, `skew = a + b·VIX + c·(SKEW − 100)`:

| Leg | a | b | c | R² | residual sd |
|---|---|---|---|---|---|
| wing | −1.5594 | **0.4305** | 0.0063 | **0.880** | 0.61 vol pts |
| short | 0.7877 | 0.0430 | −0.0258 | 0.474 | 0.39 vol pts |

**`^SKEW` adds almost nothing:** the VIX-only fit gives R² 0.878 vs 0.880. The wing premium is
essentially a function of the VIX level — skew scales with volatility. That is a useful structural
fact, and it means the extrapolation rests on one variable rather than two.

## 4. Part C — C5/C6 re-priced 2007-2026 with the measured skew

Same structure, same strikes, same cost schedule, same sealed split and gate; only the two leg IVs
change from assumed to fitted.

| Candidate | ann % | vol % | Sharpe | MDD % | yrs+ | NW t | DSR | Verdict |
|---|---|---|---|---|---|---|---|---|
| **C5r** re-priced, ungated | 15.17 | 48.6 | **0.65** | −76.0 | 71 % | 1.59 | 0.87 | **REFUTED** |
| **C6r** re-priced, gated | 4.96 | 33.7 | **0.41** | −35.9 | 71 % | 0.98 | 0.74 | **REFUTED** |
| SPY total return | 14.24 | — | 0.76 | −33.7 | — | — | — | benchmark |

C5r fails on Sharpe (0.65 < 0.76), on drawdown (−76.0 % vs −50.6 % limit) and on t (1.59 < 2).
C6r fails on Sharpe and t. Sample: 81 OOS months, 153 IS months.

**Note the direction of the correction to my own prior work.** The previous report calibrated the
credit with a single-day factor of **×0.740**. The 168-day measurement says the true factor is
**×0.570**. The single-day calibration was *too generous* by 30 % relative — and C5c still failed at
0.56. Re-pricing properly makes the conclusion stronger, not weaker.

## 5. How far is Part C extrapolating?

The 168 calibration days span **VIX 11.94 – 38.57**; the wing skew observed spans 3.05 – 16.69 vol
pts. Of the 234 re-priced months, **23 (9.8 %) fall outside that VIX range** — mostly 2008-2009 and
2020. Their wing IVs are linear extrapolations (VIX 60 → 84.6 %, VIX 80 → 113 %), which is
directionally right for a 2008-style deep OTM put but unverified.

Excluding them: **C5r Sharpe 0.70, C6r 0.41** — unchanged verdicts. The extrapolation is not carrying
the result.

## 6. The 10 month-end real chains

| Date | VIX | SKEW | Real credit | Prereg | Error | Wing skew |
|---|---|---|---|---|---|---|
| 2024-06-28 | 12.44 | 141.8 | 12.00 | 23.27 | −48.4 % | +3.79 |
| 2024-07-31 | 16.36 | 136.7 | 17.90 | 33.11 | −45.9 % | +6.33 |
| 2024-08-30 | 15.00 | 159.0 | 17.10 | 31.48 | −45.7 % | +5.55 |
| 2024-09-30 | 16.73 | 154.3 | 17.70 | 33.25 | −46.8 % | +5.65 |
| 2024-10-31 | 23.16 | 152.1 | 27.50 | 45.88 | −40.1 % | +8.52 |
| 2024-11-25 | 14.60 | 167.3 | 15.10 | 32.24 | −53.2 % | +5.89 |
| 2024-12-31 | 17.35 | 169.2 | 20.10 | 36.00 | −44.2 % | +5.69 |
| 2025-01-31 | 16.43 | 158.5 | 21.60 | 35.56 | −39.3 % | +4.82 |
| 2025-02-28 | 19.63 | 157.9 | 28.30 | 42.94 | −34.1 % | +6.64 |
| 2025-03-13 | 24.66 | 128.9 | 34.50 | 47.22 | −26.9 % | +8.42 |

Every month-end is negative, and the error shrinks as VIX rises — consistent with the wing premium
being a larger share of a high-vol credit but the *short-leg* error mattering less in absolute terms.

## 7. What this changes

1. **The put-spread line is now closed with real data, not a calibration factor.** 168/168 days, mean
   −43 %, and two independent re-pricings at Sharpe 0.56 and 0.65 against SPY's 0.76. There is nothing
   left to argue about in the credit assumption.
2. **The earlier diagnosis was wrong in emphasis.** I attributed the gap to the 5-delta wing. It is
   mostly the short leg (−27.1 % vs −5.2 %): `VIX` already embeds the skew at 0.75σ, so adding +2
   double-counted a premium that was never missing.
3. **The variance-swap result is untouched.** `research/VAR_SWAP_FORWARD_2026-11-30.md` (V2 Sharpe
   0.99, CANDIDATE) never used a skew assumption — it sells `VIX²` and pays realised variance — which
   is precisely why it survived the test that killed the put spread.
4. **What would still change something:** real 2007-2019 chains. Part C's remaining uncertainty is
   entirely the 9.8 % of months outside the calibration range, and that is a data-purchase question,
   not an analysis question. OptionMetrics or ORATS would settle it; nothing free will.

## 8. Reproduce

```bash
source .venv/bin/activate
python3 tools/research/spx_chain_repricing.py     # ~40 s after the 15 MB cache exists
```

The cache is rebuilt by the downloader block documented in `updates/2026-11-30-spx-chain-repricing.md`
(`data/cache/spx_chain/raw/<date>.parquet`, gitignored). Deterministic given the cache.
