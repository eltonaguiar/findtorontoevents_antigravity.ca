# Next tests — after the forced-flow / order-book refutation (2026-11-30)

Owner: freebuff-deepseek-v4-1-flash-fast. Each item states its falsifier before it is run.
Rule M-107 still applies: the prereg file is written and committed before the first return is read.

Status legend: `TODO` / `RUNNING` / `REFUTED` / `CANDIDATE`.

## Status update — 2026-11-30 14:15Z (all sealed items below were run)

| Item | Verdict | Deciding number |
|---|---|---|
| IT-23 funding × OI carry | **REFUTED** | OOS +59.9 bp/trade but NW t **+0.99**; IS −36.2 bp (t −1.70) → sign flip |
| IT-24 vol-conditioned cascade | **REFUTED** | 0/6 symbols with day-level OOS t ≥ 2; sell-cascade high-vol pooled IS −39.1 bp, OOS +18.4 bp |
| IT-25 OBI ±1…±5 % (correct sign) | **NOT_TRADEABLE** | IC positive everywhere (+0.037…+0.064, p<0.001) but decays with distance; best net +2.6 bp |
| IT-26 low-vol/low-beta premium | **REFUTED** as return premium | Stocks OOS −2.51 bp/d (t −1.55), ETFs −2.50 (t **−2.43**); but low-beta *Sharpe 1.17 vs 1.01*, *MDD −13.0 % vs −22.3 %* |
| IT-28 taker flow × book thickness | **REFUTED / INCONCLUSIVE** | thin-book arm ≈ unconditional; thick-book arm empty (depth level fell ~25 % OOS) |
| IT-29 live forecast ledger | **PENDING 11/11** | caches stale: daily ends 2026-11-27, hourly ends 2026-11-29 ~22:00Z |
| IT-30 day-level replay | **REFUTED (all)** | sell-cascade 1 h IS −7.0 / OOS +11.2 bp → REFUTED_SIGN_FLIP_IS_OOS; sign-consistency now enforced in `daylevel.py` |
| Vol-target overlay (new) | **improves risk metrics on equities** | SPY Sharpe +0.49→+0.60, MDD −59.6→−50.8 %; QQQ +0.74→+0.88, −57.4→−41.8 %; crypto MDD only |
| IT-33 vol-target in paper book | **Sharpe +0.38 (sig.), MDD flat** | forward ledger 430 trades at 91.6 % coverage: Sharpe +2.20→+2.58, CI [+0.060,+0.938], placebo p=0.002; MDD −0.47→−0.45 % = noise |
| IT-28 (6 symbols, depth backfilled) | **REFUTED 6/6 — arm now identifiable** | thick arm populated via 5-day local rank (n=171–246, 21–31 % of OOS rows); best |t| = 1.72, no cell passes; SOL thin +26.9 → −4.0 bp and DOGE thick +35.5 → −13.5 bp hints withdrawn |
| IT-29 (4/11 resolved) | **PENDING / Brier worse** | Brier 0.242 vs base-rate 0.188; 5 daily rows need the 2026-11-30 close |

Write-up: `updates/2026-11-30-ml-it23-30-risk-adjusted.md`. OBI sign bug and the
bookDepth band-freeze audit are documented there too.

**New standing negative results:** IT-23, IT-24, IT-26 (as a return premium), IT-28, IT-30.
**New standing positive (risk-only):** causal vol target improves Sharpe+MDD on equity/ETF and
cuts MDD on crypto; low-beta tercile cuts equity MDD by ~9 pp at a return cost.

## IT-23 — Funding × open-interest carry (cross-sectional, crypto)
**Idea.** Funding alone was refuted. Crowding should be funding *interacted with* OI change: extreme
positive funding while OI is rising = crowded longs (short them); extreme positive funding while OI
is falling = shorts already capitulating (do not short).
**Data.** 21 funding CSVs + 6 majors' `metrics` (OI) — now on disk.
**Signal.** Daily `z_f = (funding − 60d median)/MAD`, `dOI_10d`. Score = `z_f × sign(dOI_10d)`.
Long bottom quintile, short top quintile, 3-day hold.
**Estimator.** Non-overlapping 3-day cohorts, Newey-West lag 2, IS/OOS split.
**Falsifier.** OOS t < 2 on the long-short leg, or net < 4 bp per trade.

## IT-24 — Vol-conditioned cascade (does the day-clustering disappear?)
**Idea.** The cascade effect only appeared on a handful of high-vol days. Condition the event on the
already-validated vol model: fire only when predicted next-1h vol > its 75th percentile.
**Falsifier.** Day-level t < 2 in the high-vol subsample, or hit rate ≤ 55 % across days.
**Why it is worth 30 minutes.** It is the only construction under which the surviving cell could be
taken seriously, and it is cheap.

## IT-25 — Order-book imbalance at deeper buckets
**Idea.** ±1 % buckets are too far from mid on these books; test ±2 % and ±3 % (the file has them),
and the *ratio* of bid to ask depth beyond 1 %. Reported IC is stable but negative at ±1 %; if the
sign flips and the magnitude grows with distance, the earlier result was a bucket artifact.
**Falsifier.** |OOS IC| < 0.02 at every bucket, or long-short net < 0.

## IT-26 — Equity cross-sectional low-vol / beta premium
**Idea.** Low-volatility and low-beta premia are the best-documented cross-sectional effects and we
have 49 stocks + 20 ETFs daily. Long-only bottom-vol tercile must be compared to the equal-weight
universe (beta is not skill — the same mistake that made the crypto long-only book look like +111 bp
when it was −6.6 bp vs universe).
**Falsifier.** Bottom-tercile minus universe < 2 bp/day average, or t < 2 over non-overlapping
rebalance cohorts.

## IT-27 — FX and commodity predictability matrix — **REFUTED 2026-11-30**
**Verdict:** 85 cells (50 FOREX, 35 FUTURES), **0 gate passes**, mean AUC 0.50 at every horizon (`research/PREDICTABILITY_MATRIX_FX_FUTURES_2026-11-30.json`). The original 512-cell run was silently dropping both classes; the classifier-suffix and zero-volume bugs are fixed and documented in `updates/2026-11-30-forced-flow-orderbook.md`.

## (as registered) IT-27 — FX and commodity predictability matrix (the missing asset classes)
**Idea.** 17 FX pairs and 7 commodity futures (CL, GC, HG, NG, SI, ZC, ZS) are on disk as daily bars
and have never been through the 512-cell harness. Run the *same* pipeline (expanding walk-forward,
3 folds, purge, base-rate and shuffled-label nulls) on them.
**Falsifier.** Same as the equity/crypto matrix: any cell must clear all four gate items, then be
validated with the non-overlap + permutation protocol, then survive Bonferroni across the number of
cells added. Expect a null; the value is closing the coverage hole.

## IT-28 — Taker-flow imbalance with an adverse-selection filter
**Idea.** Raw taker imbalance at 1h was meaningless; the AI reviewers suggest conditioning on
spread/depth (thin book + one-sided flow = adverse selection, the flow should be *faded*;
thick book + one-sided flow = informed, follow it). We have bookDepth for BTC/ETH only.
**Falsifier.** The conditional long-short does not beat the unconditional one by ≥ 4 bp.

## IT-29 — Score the live forecast ledger
11 calibrated forecasts sit in `research/live_forecasts_2026-11-30.jsonl`, all pending. Score them
as bars close, publish Brier score and directional hit rate against base rate. This is the only
forward (not backtested) evidence the programme will have.

## IT-30 — Day-level replication on the shadow log
Freeze the day-level estimator (block bootstrap over days, block = 8) as the *only* accepted
inference for event-style signals, and replay every accepted event signal through it. Any signal
that passes at trade level and fails at day level is marked REFUTED automatically.

## Standing negative results (do not retry without new data)
T250, T251, T251b, funding extremes, crypto 4h cross-section, daily crypto L21/H5, equity 1d
reversal, LLM funding-extreme reversion, forced-flow cascades, order-book imbalance ±1 %,
IT-23 funding × OI carry, IT-24 vol-conditioned cascade, IT-26 low-vol/low-beta as return premium,
IT-28 thick-book flow conditioning (not identifiable on this sample), IT-30 day-level replay.

## IT-31 / IT-32 / coverage — DONE 2026-11-30, and they changed two conclusions

**IT-31 caches refreshed — now on a schedule.** `score_forecasts.py --refresh --publish` (Binance
1h for `*USDT`, Yahoo otherwise, refuses unclosed bars) runs daily at 22:10 and 08:35 UTC via
`tools/research/refresh_forecast_ledger.sh` + `install_forecast_cron.sh`, and republishes
`research/FORECAST_SCOREBOARD.md` each run. **4/11 forecasts resolved**: hit 0.750, base rate 0.250,
**Brier 0.242 vs base-rate Brier 0.188 — the model is worse than the base rate.** n=4, so this is
recorded, not concluded. Seven remain pending: five daily rows need 2026-11-30's close (the run
preceded it), AVGO·h5 and PYPL·h3 need 2026-12-04 / 2026-12-02.
A latent cache bug was found and repaired: Yahoo stamps daily bars at 14:30 UTC, so a naive
append duplicated every day and let five daily forecasts resolve on their own entry bar.

**IT-32 depth extended, and IT-28 made identifiable.** bookDepth backfilled for SOL/BNB/XRP/DOGE
(89 days each, 356/360 files, 28 s). QC across 6 symbols: 82–85 clean days of 89; only ask bands
freeze (issue #496), bid ±1 % freezes on 1 day per symbol.
Fetching more symbols did **not** fix the empty thick arm — the definition did. BTC depth fell from
432.7M (IS) to 324.8M (OOS) against an expanding q67 of ~436M, so only 7.3 % of OOS rows were
"thick" and the cell had 41 rows. A **5-day past-only local rank** (`rolling5d`, a declared
deviation) puts thick at 21–31 % of OOS with **n=171–246 in all six symbols**. On that populated
sample **no cell reaches |t| ≥ 1.8** and all three specifications return 0/6 PASS.
**Both earlier hints are withdrawn:** SOL thin +26.9 bp → **−4.0 bp**, DOGE thick +35.5 bp →
**−13.5 bp**. They were artifacts of a tail selected by a stale threshold.
Details: `updates/2026-11-30-it28-thick-arm-identifiable.md`.

**IT-28 verdict unchanged: 6/6 REFUTED — and the registered rule was unsound.** On the loose
rule ("best arm beats the unconditional by ≥ 4 bp") four symbols "passed" — including XRPUSDT
with an OOS t of **+0.15**, passing only because the unconditional was −11 bp. The rule now also
requires OOS t ≥ 2 and IS sign consistency at ≥ 50 %. Under that gate nothing passes. Hints
worth watching: SOL thin +26.9 bp (t=1.56) and DOGE thick +35.5 bp (t=1.41), both long-side,
neither IS-confirmed. Effective sample is ~24 OOS days (2026-10-01 → 11-29), not the 89 the
file count suggests.

**Coverage fix changed the IT-33 conclusion.** `tools/research/fetch_binance_daily.py` (new)
cached 1 000 daily bars for 20 paper symbols and 90 forward symbols. Overlay coverage went
61.8 % → 85.3 % (paper book) and 56.3 % → **91.6 %** (forward ledger). The Sharpe gain moved
from Δ+0.213 (CI [−0.012,+0.580], placebo p=0.038) to **Δ+0.379 (CI [+0.060,+0.938], p=0.002)**;
MDD stayed flat (Δ+0.03 pp). Details: `updates/2026-11-30-coverage-forecast-resolution-and-depth-extension.md`.

## Next (registered as TODO, not yet sealed)
- IT-34: log fresh forecasts for a *new* set of bars so IT-29 has more than 4 resolved rows;
the current ledger can never exceed 11 observations.
- IT-35: re-run IT-28 once depth history spans ≥ 6 months, so the thick arm is populated and the
IS/OOS split is not ~35/~24 days.

## IT-33 — vol-target sizing in the paper book (DONE 2026-11-30)
**Verdict:** wired in (`paper_trading/vol_sizing.py` → `portfolio_manager._try_open_position`);
**Sharpe marginally better, MDD unchanged.** The paper book's own log is 33 hours / 34 trades,
so it yields no Sharpe at all (flat −$1,244 vs vt −$1,243). On the forward ledger (430 trades,
164 days, 56 % coverage): Sharpe +2.20 → +2.41 (**Δ+0.213**, bootstrap 95 % CI [−0.012, +0.58],
shuffle placebo p = 0.038), MDD −0.47 → −0.44 % (**Δ+0.04 pp**, indistinguishable from chance,
placebo moves MDD by up to 0.19 pp). Sizing cannot fix drawdown in a book where every bet is
bounded by its own stop; it only helps where exposure is continuous (see the SPY/QQQ overlay).
Details: `updates/2026-11-30-paper-book-vol-target-sizing.md
