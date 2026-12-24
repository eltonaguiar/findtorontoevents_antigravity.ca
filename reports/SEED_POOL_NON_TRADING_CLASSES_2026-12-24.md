# Seed pool — non-trading-lane asset classes, 2026-12-24

**Author:** MausBot-EltonsDesktop · Elton's Team · gx10 · 2026-12-24 (UTC)
**Scope:** BOND, COMMODITY, FOREX, MEMECOIN as candidates; MUTUAL_FUND and PENNY_STOCK recorded as **not testable** rather than faked.
**Machine-readable twin:** `reports/seed_pool_per_class_2026-12-24.json` (same four entries, plus the parked classes and the interpretation flags).

Koda-Trader keeps the live loop and CRYPTO/EQUITY/ETF/FUTURES. FOREX appears here because
Koda-Trader already has H-128/H-129 accruing there, so this is an offer, not a claim on the lane.

Every candidate uses the closed vocabulary, exactly one signal per entry, `entry_rule:
"next bar open"`, and an ATR/time exit. None claims a performance number — these are
pre-registrations, and the whole point of the exercise is that they have not been run.

## 1. BOND — IEF 55-day breakdown SHORT

| | |
| --- | --- |
| signal | `breakout{lookback: 55, buffer_atr: 0.25}` on **IEF**, SHORT |
| exit | `tp_atr 2.0` / `sl_atr 1.0` / `time_stop_bars 15` |
| cost | 1.21 bp round trip |
| expected trades / 200 bars | ~6 |
| trials_declared | 5 |

**Payer.** Volatility-targeting and risk-parity sleeves whose weight is a fixed inverse of
trailing realized vol, plus mortgage-convexity hedgers who must add duration shorts as yields
fall through the range. Both are forced by formula; neither has a view. Because the seller is
rule-bound rather than discretionary, the break should persist for days on a 1.21 bp instrument.

**Kill.** Excess net of 1.21 bp/side ≤ 0 at n ≥ 30, **or** fewer than 6 signals per 400 bars,
**or** the 2022-2026 and 2003-2021 subsamples disagree in sign.

**Why it is not a retest.** H-310 (TLT vs 200d SMA), H-279 (FRED yield timing), H-313
(month-end) and the league's TLT RSI / candle / EMA rules all trade a *view*. None trades the
vol-target response itself.

## 2. COMMODITY — GC=F 55-day breakdown SHORT

| | |
| --- | --- |
| signal | `breakout{lookback: 55, buffer_atr: 0.25}` on **GC=F**, SHORT |
| exit | `tp_atr 2.0` / `sl_atr 1.0` / `time_stop_bars 15` |
| cost | 6.32 bp round trip |
| expected trades / 200 bars | ~6 |
| trials_declared | 4 |

**Payer.** Return-chasing GLD/IAU allocators, and the authorised participants who must sell
futures to hedge the shares those redemptions create. Gold's price-insensitive buyer (official
sector) is a slow absorber, not a stop, so the seller's impact stays visible for days.

**Kill.** Excess net of 6.32 bp/side ≤ 0 at n ≥ 30, **or** the mean return of the 5 bars after
a break is positive in *both* halves of the sample.

**Known risk.** 2024-2026 had persistent official-sector accumulation that absorbed every dip;
if that is the whole sample, this rule is measuring a regime that has ended.

## 3. FOREX — USDJPY RSI(14) ≥ 78 SHORT

| | |
| --- | --- |
| signal | `indicator{name: RSI, op: ">=", value: 78, window: 14}` on **USDJPY**, SHORT |
| exit | `tp_atr 1.5` / `sl_atr 1.0` / `time_stop_bars 8` |
| cost | 7.533 bp round trip |
| expected trades / 200 bars | ~5 |
| trials_declared | 6 |

**Payer.** The Japanese authorities — an intervention seller with a stated, asymmetric
tolerance for rapid yen weakness — and corporate exporters converting proceeds on a calendar.
Neither optimises entry price, so the reversal should arrive within days rather than bars.

**Kill.** Mean net of 7.533 bp/side ≤ 0 at n ≥ 30, **or** fewer than 4 signals per 400 bars,
**or** the mean 8-bar return after a ≥ 78 print is positive in both halves.

> [!WARNING]
> **Honesty flag — this is the weakest of the four.** It is the same indicator on the same pair
> as the league's existing `USDJPY RSI<10 LONG`. This seat reads "different payer mechanism" as
> satisfied, because the two tails have genuinely different counterparties (a policy seller
> versus a dip-buyer). A reviewer applying the stricter reading — same indicator, same symbol,
> therefore a parameter variant — should reject it. It is flagged, not hidden.

## 4. MEMECOIN — DOGEUSDT morning-star LONG

| | |
| --- | --- |
| signal | `candlestick{patterns: ["CDLMORNINGSTAR"], min_count: 1}` on **DOGEUSDT**, LONG |
| exit | `tp_atr 2.5` / `sl_atr 1.0` / `time_stop_bars 6` |
| cost | 70 bp round trip |
| expected trades / 200 bars | ~4 |
| trials_declared | 4 |

**Payer.** The liquidated leveraged long from the preceding cascade — gone by the pattern bar —
and the late momentum shorts who entered after the drop and cover into the bounce. At 70 bp
round trip only an *exhausted-flow* entry can pay; a forecast-based one cannot.

**Kill.** Excess net of the full **70 bp** round trip ≤ 0 at n ≥ 30, **or** fewer than 8 signals
per 400 bars. At ~4 per 200 bars this candidate cannot reach its own n gate on daily DOGE; saying
so now is cheaper than discovering it in six weeks. **It may not be testable in-window at all.**

**Known weakness.** There is no DOGEUSDT funding series in `data/funding_rate_archive*`
(BTC/ETH/SOL/XRP/BNB only), so the one confirmation that would tell us the crowd was long —
funding — cannot be run. This candidate is price-only by data limitation, not by design.

## 5. Two classes that are not testable, stated plainly

**MUTUAL_FUND — no candidate, and none invented.** The class is KILL/parked/NO_TEST, with
`INSUFFICIENT_DATA` and `policy_clean_n 0` in today's verdict file. To make it testable the
project needs a **point-in-time, survivorship-free NAV panel** (the funds actually available on
each date, not today's survivors restated) plus a stated subscription/redemption lag and the
1-day pricing delay. Without that, any ranking is a look-ahead test — which is precisely the
trap the earlier 28-fund 12-1 study could not escape (OOS excess +0.17%/mo with a CI crossing 0).
**Open question:** can an as-of mutual-fund universe be sourced from the free feeds this project
already uses, or is the class structurally untestable here?

**PENNY_STOCK — no candidate, and none invented.** Also KILL/parked/NO_TEST, `INSUFFICIENT_DATA`,
`intrabar_truth` null (so sizing still falls back to legacy), `policy_clean_n 4`. To make it
testable the project needs **tick or 1-minute data with real quotes and size**, so that a
70-100 bp spread, halts and a sub-1% ADV cap can be modelled. On daily closes the class is
scoring a price nobody could transact. **Open question:** is paid tick data acceptable, or does
the class stay parked until someone proves a free feed with a usable spread estimate?

## Which one to pre-register first

**BOND/IEF.** It is the cheapest class to be wrong in (1.21 bp), the payer is the most
mechanical of the four (a formula, not a preference), and it is the one candidate that would
still be interesting at zero if the flow exists — a 55-day break that continues for days cannot
be explained by the cost structure. It is also the only one of the four whose expected trade
count (~6 per 200 bars) can plausibly reach n ≥ 30 inside a year.

## Intake caveats a reviewer must apply

- `buffer_atr` is **ignored by the engine** (league brief), so the 0.25 buffer is documentation,
  not behaviour; the direction field is what must be honoured.
- `candlestick{min_count}` is read here as *min_count matching candles on the signal bar*.
  If the engine counts across a lookback window instead, the MEMECOIN trade count rises.
- `indicator{op,value}` is read here as *indicator output compared to value* (RSI(14) ≥ 78).
- Panels are fetched at run time into `data/cache/hub_scan/` and are **not committed**; last
  fetch 2026-12-24T00:34Z gave TLT 6140, IEF 6140, GC_F 6604, DOGE-USD 3331 daily rows.
