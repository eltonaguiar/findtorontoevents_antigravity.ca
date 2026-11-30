# Paper-book coverage, forecast resolution, and the depth extension (2026-11-30)

Three follow-ups from IT-33 / IT-28 / IT-29. Each one is a data problem, not a model problem —
and two of them changed a conclusion.

## 1. Paper-book vol-sizing coverage: 62 % → 85 % (paper book), 56 % → 92 % (forward ledger)

**Problem.** `paper_trading.vol_sizing` sizes neutrally (1.0x) whenever a symbol has no cached
daily history. The paper book trades small alts (KAVAUSDT, ORCAUSDT, COWUSDT, …) that no research
cache had ever downloaded, so 13 of 34 trades and 188 of 430 forward-ledger trades bypassed the
overlay entirely.

**Fix.** `tools/research/fetch_binance_daily.py` (new) pulls 1 000 daily klines per symbol from
the public Binance REST API — spot first, USD-M futures as fallback for perp-only listings — into
`data/cache/binance_1d/{SYMBOL}_1d.csv`, and `vol_sizing._candidate_paths` now checks that cache
first. No key, no rate-limit trouble: 20/20 paper symbols and 90/109 forward symbols cached.

**Coverage after:** paper book 29/34 trades (85.3 %, was 61.8 %); forward ledger 394/430 (91.6 %,
was 56.3 %). The 5 uncovered paper trades are MANTRAUSDT and ROBOUSDT, which only listed on
2026-03-04 — one day before the trade — so they have no priors by construction.

**What it changed.** The forward-ledger Sharpe comparison went from Δ+0.213 (bootstrap CI
[−0.012, +0.580], placebo p = 0.038) to **Δ+0.379 (CI [+0.060, +0.938], placebo p = 0.002)**.
The earlier "fragile" caveat was largely a coverage artefact. The MDD non-result did not change
(Δ+0.03 pp, CI [−0.07, +0.14]).

The paper book's own two-day P&L got $56 worse (−$1,244.45 flat → −$1,300.23 sized, 0.2 pp of a
$27 k book) — noise on a 33-hour sample, and the opposite sign to the 164-day ledger.

## 2. IT-29 forecast resolution: 4 of 11 resolved, model worse than base rate

**Problem.** All 11 ledger rows were PENDING because the caches stopped at the entry bar.

**Fix.** `score_forecasts.py` gained `--refresh`, which pulls fresh bars for every ledger symbol
before scoring, using Binance 1h for `*USDT` (Yahoo has no such ticker) and Yahoo otherwise. It
also refuses to resolve on an unclosed bar: today's daily row is dropped until the session closes,
the forming hourly bar is dropped until the next boundary.

**Result — 4/11 resolved** (BTCUSDT 1h·1, ETHUSDT 1h·1, ETHUSDT 1h·4, SPY 1h·4):

| metric | value |
|---|---|
| hit rate | 0.750 |
| base rate (share of up-bars) | 0.250 |
| Brier | **0.242** |
| base-rate Brier | **0.188** |

**The model is worse than predicting the base rate.** With 4 rows this is not evidence of
anything, but it is the first forward number the programme has, and it points the wrong way: a
75 % hit rate paired with a worse Brier means the probabilities are overconfident, not that the
calls were right.

**Still pending (7).** Five daily rows (SPY, QQQ, AAPL, MSFT, NVDA · h1) need Monday 2026-11-30's
close — the run at 18:30 UTC preceded it. AVGO·h5 and PYPL·h3 need 5 and 3 sessions after
2026-11-27, i.e. 2026-12-04 and 2026-12-02. `python3 tools/research/score_forecasts.py --refresh`
resolves them with no further code changes.

**Bug found and repaired while doing this.** Yahoo stamps daily bars at the session open
(14:30 UTC), while the caches label a trading day at midnight. A naive append duplicated every
day in 7 files and let the scorer resolve five daily forecasts on the very bar they were made on
(hit 0.333, Brier 0.268 — all spurious). Fixed by normalising dates to midnight before merging,
and the 7 caches were rebuilt to their original row counts (8 766 → 8 516 for SPY, etc.).

## 3. IT-28 depth extension: 4 more majors, 6/6 still REFUTED

**Problem.** IT-28's thick-book arm was empty because bookDepth existed only for BTCUSDT and
ETHUSDT.

**Fix.** Backfilled bookDepth for SOLUSDT, BNBUSDT, XRPUSDT, DOGEUSDT — 89 days each
(2026-09-01 → 2026-11-29), 356/360 files, 28 s, ~676 MB, via the existing resumable
`fetch_binance_flow.py`. `metrics` and `klines5m` already covered all six. Both
`taker_depth_conditional.py` and `bookdepth_qc.py` now run on all six symbols.

**Data quality (QC on 6 symbols).** 82–85 of 89 days are fully clean per symbol. Only the ask
bands freeze (ask@+1 % on 5–7 days; ask@+2 %/3 % on up to 5 days for DOGE/BNB), matching
binance-public-data issue #496. The bid side at ±1 % used by the test is frozen on 1 day per
symbol, so the test is unaffected.

**The registered rule was unsound, and it produced four false passes.** As written ("thin or
thick OOS beats the unconditional by ≥ 4 bp"), four of six symbols passed:

| symbol | unconditional | best arm | "gain" | OOS t |
|---|---|---|---|---|
| SOLUSDT | +2.3 | thin +26.9 | +24.5 | 1.56 |
| DOGEUSDT | +4.9 | thick +35.5 | +30.6 | 1.41 |
| XRPUSDT | −11.0 | thick +3.4 | +14.4 | **+0.15** |
| BNBUSDT | −15.7 | thick −7.0 | +8.7 | −0.87 |

XRP "passing" with a t of 0.15 because the unconditional was −11 bp is the tell: the rule
measures distance from a noisy baseline and never asks whether the conditional cell is
distinguishable from zero. The programme's own inference gate (OOS t ≥ 2 plus IS sign
consistency at ≥ 50 % of the OOS magnitude) was applied instead:

**Verdict: 6/6 REFUTED.**

| symbol | arm | OOS bp | OOS t | IS bp | IS t | verdict |
|---|---|---|---|---|---|---|
| BTCUSDT | thin | −4.7 | −0.49 | −13.8 | −1.49 | refuted |
| BTCUSDT | thick | — | — | — | — | arm empty (n < 60) |
| ETHUSDT | thin | +4.7 | +0.41 | −3.3 | −0.42 | refuted |
| ETHUSDT | thick | — | — | — | — | arm empty |
| SOLUSDT | thin | +26.9 | +1.56 | — | — | refuted (no IS cell, n=34) |
| BNBUSDT | thick | −7.0 | −0.87 | −0.6 | −0.10 | refuted |
| XRPUSDT | thick | +3.4 | +0.15 | +2.9 | +0.33 | refuted |
| DOGEUSDT | thick | +35.5 | +1.41 | +1.6 | +0.13 | refuted |

The thick arm remains empty for BTC/ETH/SOL even with 89 days: the expanding 67th percentile of
depth never fires in the OOS window because depth fell through the sample. Two hints survive
worth watching — SOL thin OOS +26.9 bp (t=1.56) and DOGE thick +35.5 bp (t=1.41), both
long-side — but neither clears the t ≥ 2 gate and neither has IS confirmation.

Effective sample is also smaller than it looks: the 30-day `min_periods` on the expanding depth
quantile leaves 2026-10-01 → 2026-11-29, i.e. ~24 OOS days.

## Verification

- `pytest tests/test_paper_vol_sizing.py tests/test_paper_portfolio.py` — 23 passed.
- `python3 tools/research/paper_vol_target.py` — reproduces the numbers above (1.4 s).
- `python3 tools/research/score_forecasts.py` — 4/11 resolved, 7 pending with explicit reasons.
- `python3 tools/research/bookdepth_qc.py` — 6 symbols, clean-day counts as quoted.
- `python3 tools/research/taker_depth_conditional.py` — 6/6 REFUTED under the gate.
- Caches verified: 7 daily files back to their original row counts, last bar 2026-11-27.

## Limits

- 4 resolved forecasts cannot distinguish a model from a coin; the Brier comparison is recorded,
  not concluded.
- IT-28's window is two months with ~24 OOS days; a PASS would have needed a much larger sample
  to be credible, which is part of why the loose rule was dangerous.
- `binance_1d` holds 1 000 bars (≈ 2.7 years), so symbols listed before 2024-03 have truncated
  history in that cache; `longpanel`/`asset_class_review` are still consulted and cover the
  longer samples.
