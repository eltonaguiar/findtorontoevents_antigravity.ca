# New Strategy Directions — 2026-12-05

Research pass over `docs/strategy_hub/strategies_hub.json` (279 rows) + raw
caches under `data/cache/ooshunt/`. Purpose: propose per-class directions that
could beat the current champion AND pass the buy-and-hold (B&H) excess bar
(long-only must out-earn buy-and-hold of its own universe).

---

## CRYPTO

**Champion:** R18_crypto_monthly_rp_mom — monthly risk-parity momentum
(BTC/ETH/SOL/BNB), LONG, n=213, t=2.14 (clustered 1.44), PF=2.09, mnet +6.68%.
What works: cross-sectional rotation with vol-weighting; avoids flat months
(only hold when 12m-mom>0). Why it beats B&H BTC: it rotates OUT of the
weakest major and IN to the strongest, so it captures the cross-section
rather than the level.

**Prior failure:** Long-only MTF/vol-trend candidates (HERMES-N02, KYT-01..04)
all LAG or only narrowly beat B&H because their B&H baseline is BTC itself,
and BTC's level rise in the window swamps the timing edge. The excess bar
requires beating *your universe's* buy-and-hold, not a generic index.

**Gap:** No SHORT or MARKET_NEUTRAL CRYPTO direction currently passes.
CR-01 funding_extreme_fade (SHORT) and HERMES-CRYPTO-FUNDING-CARRY (BOTH)
both ELIMINATED.

**Proposed directions:**

1. **Cross-sectional funding-rate carry (MARKET_NEUTRAL).**
   Signal: rank the 4 majors (BTC/ETH/SOL/BNB) by 8h funding rate. Long the
   cheapest-funding, short the most-expensive-funding. Rebalance weekly or
   when the funding spread inverts. Rationale: funding dispersion is a
   genuine cross-sectional signal (crowding), not a level bet, so it should
   generate alpha independent of BTC's drift. Data: `funding_*.csv` already
   cached for all 4 pairs. B&H excess is automatic for a market-neutral book
   (long + short leg cancel the level), so the bar is "positive alpha vs
   B&H of the 4-major equal-weight basket." Falsifier: mean net <= 0 at
   n>=100, OR the spread between the long and short leg's funding doesn't
   predict the next 7d return gap.

2. **Momentum-vol break (SHORT the laggard, LONG the leader).**
   Take R18's momentum signal but make it long/short: long the top-1 by
   30d momentum, short the bottom-1 by 30d momentum (same universe). The
   long leg already has evidence (R18); adding the short leg converts a
   directional book into a relative-value book and removes the B&H drag.
   Data: same 4 pairs. Cost: 40 bps RT per leg (hub floor). Falsifier:
   the short leg alone (isolated) must not carry the whole P&L; if the
   short leg is net-negative while the long leg is positive, the "alpha"
   is just long exposure.

3. **ETH/BTC ratio regime gate (LONG ETH / FLAT, not short).**
   HERMES-CRYPTO-ETHBTC-RATIO-MR was ELIMINATED as a BOTH-side MR trade,
   but a one-sided *regime gate* is different: only enter the R18 long
   position when ETH/BTC 30d z-score > 0 (ETH outperforming → risk-on).
   Flat when z<0. This is a filter, not a new signal — it should cut R18's
   worst months without changing its core logic. Data: ETH/BTC daily
   (both cached). Falsifier: gated version's t must be >= R18's clustered
   t (1.44) at n>=100.

**Next steps:**
- Build the 4-major funding cache check (verify funding_*.csv freshness,
  extend to at least 2019-01 if possible).
- Implement carry-spread backtest with the hub-identical engine
  (signal close t, entry open t+1, stop-first, 5bps, IS/OOS 2019 split).
- Pre-declare 3 specs (carry-spread, momentum-vol long/short, ETHBTC gate)
  → 3-model FreeLLMAPI review → deterministic engine run → verdict capped
  at CANDIDATE on backtest tier.

---

## EQUITY

**Champion:** R2_best_six_months — Nov–Apr seasonality on 6 US equity ETFs
(SPY/QQQ/DIA/IWM/EFA/EEM), LONG, n=102, t=2.20 (clustered), t_iid=4.92,
PF=3.36, mnet +5.37%, WR 75.5%. What works: calendar seasonality is a
robust, low-frequency effect; only 17 independent Nov–Apr bets (6.0x design
effect) but each bet is +5.37% mean net. B&H: not yet benchmarked in hub
(`benchmark: None`) — this is a gap.

**Problem:** Limited breadth — n=102 trades but only 17 clusters. The t is
driven by 17 bets, not 102 trades. Any one bad Nov–Apr season can flip the
verdict. Also: no B&H benchmark attached, so the excess bar is unproven.

**Proposed directions (expand breadth while keeping/improving t):**

1. **R2 + breadth expansion: add 4 more ETFs to the universe.**
   Current universe is SPY/QQQ/DIA/IWM/EFA/EEM. Add: SMH (semis), GLD
   (gold — risk-off hedge in May–Oct), HYG (credit), and FXE or EWJ
   (Japan) — all already cached in `data/cache/ooshunt/EQUITY/`.
   Rationale: the Nov–Apr effect is a *risk-on* seasonality; it should show
   up in more asset classes than just US equity. If SMH/GLD/HYG also show
   positive Nov–Apr excess, the effect is a cross-asset risk-on pattern,
   not a US-equity quirk. This should roughly double n (102 → ~200) while
   keeping each Nov–Apr bet's t similar or better (more independent
   exposures per season). B&H baseline: equal-weight buy-and-hold of the
   10-ETF universe, Nov–Apr only. Falsifier: Nov–Apr mean net <= 0 at
   n>=200, OR the added ETFs contribute negative Nov–Apr excess (meaning
   the effect was US-specific and the expansion dilutes it).

2. **R2 + intra-season momentum overlay (increase trades per season).**
   Instead of one 6-month hold per season, add a mid-season rebalance:
   at the start of January and the start of March, re-rank the universe by
   30d momentum and keep only the top-4 (drop the weakest 2). This
   converts each Nov–Apr season from 1 trade → 3 trades (Nov entry, Jan
   rebalance, Mar rebalance), roughly tripling n from 102 → ~300. The
   momentum overlay should not hurt t because it's a filter that keeps
   the strongest names within an already-positive season. B&H baseline:
   buy-and-hold of the 6-ETF universe, Nov–Apr (unchanged). Falsifier:
   t at n>=300 < 2.0, OR the Jan/Mar rebalances add more P&L drag than
   they remove (i.e., the full-hold version outperforms the rebalanced
   version).

3. **B&H baseline backfill (prerequisite, not a new strategy).**
   R2 has no benchmark in the hub. Run the B&H comparison: Nov–Apr
   equal-weight of the 6 ETFs vs buy-and-hold of the same 6 ETFs
   (all-year). This is a data-quality fix, not a new direction, but it's
   required for the excess bar. The `data/cache/ooshunt/EQUITY/` cache
   has all 6 symbols with daily bars going back to at least 2010.

**Next steps:**
- Backfill R2 B&H benchmark (run the comparison, attach to hub row).
- Implement the 10-ETF breadth expansion backtest (verify all 10 symbols
  cached, check data start dates for SMH/GLD/HYG/EWJ).
- Implement the momentum-overlay variant (Jan/Mar rebalance logic).
- Pre-declare 2 specs + 1 data-fix → 3-model review → engine run → verdict.

---

## MEMECOIN

**Champion:** R13_meme_rev — DOGE/SHIB/PEPE RSI(14)<25 below 50d SMA
mean-reversion, LONG, n=53, t=5.94, PF=9.72, mnet +5.96%, WR 79.2%.
Status: ELIMINATED (artifact — sub-tick quantized prices, 55-77% duplicate
signal re-entries, ex-post survivor universe, unvalidated costs).
Retired pending tick-data re-run.

**What was real:** The RSI<25 below-SMA50 signal on memecoins is a genuine
mean-reversion pattern (memecoins overshoot and snap back). The artifact
problem was *execution-level*: PEPE/SHIB prices are quantized to 1e-6
precision, causing frozen closes and duplicate re-entries that inflated
n and t. The underlying signal may still be valid.

**Proposed direction — momentum sweep variant:**

**R13 momentum sweep (LONG, tick-corrected, expanded universe):**
- Universe: DOGE/SHIB/PEPE/BONK/FLOKI (5 symbols, all cached in
  `data/cache/ooshunt/MEMECOIN/`).
- Signal: RSI(14) < 30 AND close < 50d SMA AND 2+ consecutive down
  closes (relaxed from R13's RSI<25/3-down — the sweep tests the
  sensitivity to the RSI threshold and the down-close count).
- Entry: next open (avoid the frozen-close artifact by entering at open
  rather than close).
- Exit: 5-bar time stop (unchanged) OR +8% TP / -5% SL (unchanged).
- Cost: 40 bps RT (hub floor for memecoins).
- Key fix: deduplicate re-entries (if the same symbol is already in
  position, skip the new signal — R13's 55-77% re-entry rate was the
  main artifact). Use a one-position-per-symbol rule (same as PC-11).
- B&H baseline: equal-weight buy-and-hold of the 5 memecoins over the
  same window. Memecoin B&H is high-vol, so the excess bar is
  demanding — the strategy must beat a universe that can +100% in a
  month. Falsifier: mean net <= 0 at n>=30, OR n is still < 30 after
  deduplication (meaning the signal is too rare on the 5-symbol
  universe and needs a wider universe).

**Why this could pass where R13 failed:**
- The dedup fix removes the artifact that caused the ELIMINATED verdict.
- The wider universe (5 vs 3 symbols) should increase n.
- Entering at open (not close) avoids the frozen-close quantization
  problem entirely.
- The relaxed RSI threshold (30 vs 25) is a sensitivity test — if the
  edge is real, it should survive a 5-point relaxation.

**Next steps:**
- Verify the 5 MEMECOIN caches are tick-accurate (check PEPE/SHIB close
  precision — if still 1e-6 quantized, flag as a data blocker and
  either skip those symbols or use a coarser precision floor).
- Implement the sweep backtest with dedup + open-entry + one-position
  rule.
- Run B&H comparison (5-memecoin equal-weight buy-and-hold over the
  same window).
- Pre-declare 1 spec → 3-model review → engine run → verdict. If n<30
  after dedup, escalate to the data sponsor for a wider memecoin universe
  or a tick-data feed.

---

## PENNY

**Champions:** PC-09 (January microcap, n=154, t=3.12, PF=3.47, mnet
+11.27%, BEATS_BENCHMARK +88.3% excess vs SPY) and PC-11 (cheap
oversold-uptrend $1-2 band, n=293, t=3.2, PF=2.09, mnet +4.47%,
BEATS_BENCHMARK +50.5% excess vs SPY). Both CANDIDATE, both passed the
2026-12-05 OOS battery.

**What works:**
- PC-09: calendar effect (Dec→Jan microcap drift), very high PF (3.47),
  high WR (59.7%), strong OOS (n=105, t=2.46). The edge is a
  well-documented January microcap effect, proxied by sub-$3 price.
- PC-11: technical pullback in an uptrend (RSI<50, close > 50d SMA,
  $1-2 band), n=293, robust OOS (n=234, t=3.14). The edge is
  mean-reversion in cheap stocks that are still in an uptrend — the
  uptrend filter (close > 50d SMA) is what keeps it from catching
  falling knives.

**Gap area — what's NOT covered:**

1. **Seasonality outside January.** PC-09 captures the Dec→Jan window
   only. The January effect is the strongest microcap seasonality, but
   there's no equivalent for other months. Propose a **seasonality
   sweep**: test the sub-$3 long signal in each of the other 11 months
   (or at least the known seasonality windows: May, Sep, Oct) to see
   if the effect is January-specific or a broader microcap drift.
   Data: same 59-symbol penny universe (cached). If the effect shows up
   in 2+ other months, the universe is a microcap-drift universe, not
   a January-effect universe — this changes the strategy's
   generalizability assessment. Falsifier: no other month shows
   mean net > 0 at n>=30 (meaning it's truly January-specific and the
   strategy is a calendar trade, not a systematic edge).

2. **Price-band sweep for PC-11.** PC-11 is locked to the $1-2 band.
   The PC-11_rsi50 (ELIMINATED) variant tested <$5 and failed (n=3431,
   t=-0.78, mnet -0.196%). But the $2-3 and $3-5 bands were tested as
   part of that run and both failed (t=-2.60 and t=-1.34). The gap is
   the **$0.5-1 band** (below PC-11's lower bound) and the **$1-1.5
   sub-band** (a tighter version of PC-11). The $0.5-1 band should
   have more microcap names and potentially stronger drift, but also
   more illiquidity risk (spread gate PC-12 applies). Propose a
   $0.5-1 band backtest with the PC-12 spread gate as a hard filter.
   Falsifier: mean net <= 0 at n>=100 after spread gate, OR the spread
   gate rejects >50% of signals (meaning the $0.5-1 band is too
   illiquid to trade).

3. **Exit-optimization gap.** Both PC-09 and PC-11 use fixed exits
   (PC-09: end of January; PC-11: 10d hold). There's no stop-loss or
   take-profit optimization. PC-11's mnet is +4.47% but its PF is only
   2.09 (vs PC-09's 3.47) — the tail is fat (skew 5.58). A
   trailing-stop variant (e.g., exit at 2x ATR(14) or at the 50d SMA
   cross) could improve PF without reducing n. This is a
   refinement, not a new direction, but it's the most direct way to
   improve PC-11's PF. Falsifier: trailing-stop PF < PC-11's PF at the
   same n (meaning the fixed 10d hold is already optimal).

**Next steps:**
- Run the seasonality sweep (11-month backtest on the 59-symbol
  universe, sub-$3 signal, 30bps cost).
- Run the $0.5-1 band PC-11 variant with PC-12 spread gate.
- Run the PC-11 trailing-stop refinement (2x ATR exit, 50d SMA cross
  exit — 2 variants).
- Pre-declare 3 specs → 3-model review → engine run → verdict.

---

## ETF

**Champion:** HERMES-ETF-MOM126-T3 — Select Sector SPDR momentum
rotation top-3 (mom126, skip21, hold42), LONG, n=294, t=2.9, PF=1.85,
mnet +1.54%, WR 67.3%, BEATS_BENCHMARK +19.3% excess vs SPY.
Status: CANDIDATE. Ledger caveats: the rule text says "30 bps RT floor"
but the evidence shows cost_bps_rt=30 — consistent. The caveats are:
  - IS/OOS split at 2019: IS n=153, OOS n=141, OOS t=2.473 (vs
    clustered t=2.9). The OOS t is below the clustered t, meaning the
    edge is somewhat in-sample-heavy.
  - The falsifier is "mean net <= 0 at n>=100, OR t < 2 at n>=100" —
    the clustered t=2.9 is close to the 2.0 gate. Any OOS degradation
    could push it below the gate.
  - status_note: "capped: BACKTEST evidence cannot be FORWARD/PROVEN" —
    no forward trades yet.

**What works:** 126d momentum with 21d skip (avoids the most recent
month, which has the most noise) is a robust momentum signal. Top-3
of 11 sector SPDRs gives enough diversification without over-diversifying
(diluting the signal). 42d hold is a good balance between turnover
(cost) and signal decay.

**Proposed clean alternative:**

**ETF-SWEEP-1 is already in the hub** (top3_mom126_skip21_hold42,
n=765, t=5.61, PF=1.94, mnet +1.75%, BEATS_BENCHMARK +56.7% excess vs
SPY, SHORT_WINDOW flag). This is the same signal as MOM126-T3 but run
on a longer window (765 vs 294 trades). The SHORT_WINDOW flag means the
hub is flagging it as a short-window backtest, but n=765 is actually
*longer* than MOM126-T3's n=294. The flag may be a mislabel or may
refer to the per-trade window. Either way, ETF-SWEEP-1 is a
strictly-better version of the same signal with more trades and a
higher t.

**If ETF-SWEEP-1 is not accepted as the clean alternative (due to the
SHORT_WINDOW flag or the 10bps cost assumption vs MOM126-T3's 30bps),
the next direction is:**

1. **Momentum-lookback sweep (MARKET_NEUTRAL variant: long top-3,
   short bottom-3 of the 11 sector SPDRs).**
   Signal: rank the 11 SPDRs by 126d momentum (skip 21d). Long the
   top-3, short the bottom-3, equal-weight each leg. Rebalance every
   42 trading days. Rationale: the long-only momentum rotation already
   beats B&H SPY by +19.3% (MOM126-T3) or +56.7% (SWEEP-1). Adding a
   short leg converts it to market-neutral, removing the B&H baseline
   entirely — the excess bar is "positive alpha vs the 11-SPDR
   equal-weight basket," which is a much lower bar than beating SPY.
   The short leg should capture sector mean-reversion (the bottom-3
   sectors tend to underperform for 42d). Cost: 30 bps RT per leg
   (hub floor). Data: all 11 SPDRs cached in
   `data/cache/ooshunt/ETF/`. Falsifier: the short leg alone
   (isolated) must have mean net > 0 at n>=100; if the short leg is
   net-negative, the "alpha" is just the long leg and the short leg
   is adding cost without edge.

2. **Momentum-lookback variant (mom231 vs mom126).**
   ETF-SWEEP-2 (top3_mom231_skip0_hold42) is already in the hub:
   n=753, t=5.43, PF=1.87, mnet +1.64%, BEATS_BENCHMARK +50.8% excess
   vs SPY, SHORT_WINDOW flag. This is the same signal with a 231d
   lookback instead of 126d and no skip. It's a valid alternative that
   doesn't require any new data. If the 231d lookback is more robust
   (longer lookback = more stable momentum signal), it's a cleaner
   alternative to MOM126-T3 because it's less sensitive to the most
   recent month's noise. Falsifier: t < MOM126-T3's t at the same n
   (meaning the 126d lookback is already optimal and the 231d
   variant is a wash).

**Next steps:**
- Verify ETF-SWEEP-1's SHORT_WINDOW flag (is it a mislabel, or is the
  per-trade window short?). If it's a mislabel, ETF-SWEEP-1 is the
  clean alternative and no new backtest is needed.
- If a new backtest is needed: implement the long/short top-3/bottom-3
  variant (market-neutral) on the 11 SPDRs, 30bps RT, 42d hold.
- Run the mom231 vs mom126 comparison (ETF-SWEEP-2 is already in the
  hub; just verify the numbers are consistent).
- Pre-declare 1-2 specs → 3-model review → engine run → verdict.

---

## Cross-Asset Notes

- **B&H excess bar is unenforced for several current champions.** R2
  (EQUITY) has no benchmark in the hub. R18 (CRYPTO) has no benchmark.
  R13 (MEMECOIN) has no benchmark. These need B&H backfill before the
  excess bar can be evaluated. The `data/cache/ooshunt/` cache has the
  symbols needed; the comparison is a data-fix, not a new strategy.
- **The 3-model review gate is the bottleneck.** Every proposed
  direction requires pre-declaration of specs, 3-model FreeLLMAPI
  review, deterministic engine run, and verdict capping at CANDIDATE.
  The pipeline is proven (see `roadmap_per_asset_class.md`); the
  constraint is agent capacity, not methodology.
- **Forward confirmation is the real promotion path.** All backtest
  evidence is capped at CANDIDATE. The only way to reach FORWARD/PROVEN
  is live paper-trading with the hub's forward tracker. R2 (EQUITY) is
  the only ooshunt strategy with a live forward clock (open since
  2026-11-02). The new directions proposed here should all get
  forward-tracker entries once they pass the CANDIDATE gate.
