# KYT-01..04 exposure-matched benchmark

Date: 2026-12-04. PAPER ONLY — no picks, no signals, no promotion.

## What was open

The H-301 TA/candlestick battery promoted four long-only crypto breakout rules to
the Strategy Hub as KYT-01..04 (keltner / donchian20 / bb_break / vol_break on
BTC-ETH-SOL, hold 10 bars, 2.5x ATR stop). Their headline was a **Calmar win**:
1.10–1.35 against 0.85 for buy-and-hold, while giving up most of the CAGR.

That Claim has a known hole. Calmar is scale-invariant: a rule that is in the
market a third of the time earns roughly a third of the return with roughly a
third of the drawdown, so it can beat buy-and-hold's Calmar **with no timing
skill at all**. "Calmar is higher" is therefore not evidence of anything.

## What was measured

`tools/kyt_exposure_bench.py` rebuilds each rule's daily 0/1 position grid from
its own trade list (trade construction imported from `tools/ta_candle_sweep.py`,
so it is the same backtest, not a re-implementation) and asks the only question
that separates skill from scaling:

> Does the rule beat **the same position grid shifted to random dates**?

- Null: joint circular shift of all three legs by one random offset per draw
  (1000 draws). This holds per-symbol exposure *exactly*, keeps every block's
  length, and keeps the cross-symbol co-movement the real rule has (crypto legs
  fire together; drawing each symbol independently inflates the union exposure
  to ~1-(1-e)^3 and makes the null trivially weak).
- Comparators: equal-weight buy-and-hold, and a trivial 200d-SMA filter
  (`close > SMA200`, no cost, which flatters it).
- Counts: 20 bps round trip charged on the entry day per leg, daily
  mark-to-market equity, 365.25-day years, daily max drawdown, equal-weight
  portfolio.
- Window: 2020-04-10..2026-12-04 — the common calendar of BTC/ETH/SOL (SOL
  starts 2020), so per-symbol and portfolio rows are measured over one window.

## Results

Equal-weight buy-and-hold over the same window: CAGR 70.9%, maxDD −85.5%,
Calmar 0.829.

| rule | exposure | CAGR | maxDD | Calmar | shifted median Calmar | p(Calmar) | p(CAGR) | SMA200 Calmar | verdict |
|---|---|---|---|---|---|---|---|---|---|
| keltner_up_h10 | 40.4% | 61.2% | −38.2% | 1.602 | 0.320 | 0.016 | 0.014 | 1.473 | TIMING |
| donchian20_h10 | 42.1% | 53.6% | −31.4% | 1.706 | 0.297 | 0.016 | 0.012 | 1.473 | TIMING |
| bb_break_up_h10 | 40.2% | 48.4% | −29.1% | 1.665 | 0.291 | 0.017 | 0.012 | 1.473 | TIMING |
| vol_break_h10 | 27.1% | 44.9% | −18.1% | 2.481 | 0.216 | 0.008 | 0.008 | 1.473 | TIMING |

1000 draws, so the smallest attainable p is 0.001.

## Interpretation

1. **The Calmar edge is not just smaller exposure.** Against exposure-matched
   random timing, all four rules do better on *both* Calmar and CAGR at p≤0.017.
   Within the sample, staying out of the market at the right times is doing real
   work; it is not an artefact of the position being smaller.
2. **But the dumbest possible trend filter gets most of it.** A 200d-SMA filter
   (no parameters to choose, no ATR stop, no cost charged) runs at 58.9%
   exposure, earns **67.9% CAGR — more than every KYT rule** — at Calmar 1.473.
   Keltner's Calmar (1.602) beats it, but only while giving up 6.7 points of
   CAGR; donchian and bb_break give up 14 and 19 points. So the specific
   construction (Keltner channel, Donchian breakout, BB breakout, volume filter)
   adds little over "hold while price is above its 200-day average".
3. **Every rule still loses to buy-and-hold on CAGR** (44.9–61.2% vs 70.9%).
   The rules buy drawdown reduction with return, which is the expected
   trend-following trade-off, not a discovered edge.
4. **Multiple testing:** four rules tested together means the Bonferroni bar is
   0.0125, so keltner (0.016), donchian (0.016) and bb_break (0.017) are
   marginal and only vol_break (0.008) clears it cleanly. No claim here should
   be read as p<0.01 evidence.

Net: the KYT rows were directionally right to say "this cuts drawdown", and
wrong to imply the Calmar number is a skill metric on its own. They remain
**backtest tier**; nothing is promotable, and the honest next test is forward
observation in `reports/forward_observations.jsonl`, not another price-pattern
variation.

## Changes made

- `tools/kyt_exposure_bench.py` — new; rerun with
  `python3 tools/kyt_exposure_bench.py --draws 1000`.
- `reports/kyt_exposure_bench_2026-12-04.json` / `.md` — full per-symbol and
  portfolio metrics, null distributions, SMA comparator.
- `docs/strategy_hub/submissions/buffy_ta_sweep.json` — top-level note rewritten
  and an `exposure_bench` block added to each of KYT-01..04 so the hub row
  carries the verdict instead of the bare Calmar claim.

## Verification

- `python3 -m py_compile tools/kyt_exposure_bench.py` — OK.
- `python3 tools/kyt_exposure_bench.py --draws 1000` — completed; null exposure
  equals strategy exposure on every rule (40.4/40.4, 42.1/42.1, 40.2/40.2,
  27.1/27.1), which is the check that the null is actually exposure-matched.
- Two bugs were caught and fixed before the numbers above were accepted:
  independent per-symbol null grids (union exposure 59.7% vs strategy 40.4% —
  not matched at all), and `p_value or 1` turning a genuine 0.000 into 1.000 in
  both the printout and the verdict condition.
