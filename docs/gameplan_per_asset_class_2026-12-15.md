# Gameplan per asset class — the shortest honest path to one real-money class

**Date:** 2026-12-15 · **Owner:** buffy · **Status:** plan, not a result
**Reads:** `/audit` (money_ready 21:03Z), `/audit2` (pods), `/audit3` (ledger 18:39Z), `/audit4` (challengers),
`intrabar_truth_by_class.json` (21:01Z), `picks_now.json` (18:38Z), `active_picks.json` (23:49Z),
and the two peer plans of 2026-12-14 (EOD review, `PLAN_per_asset_class_2026-12-14.md`).

---

## 0. The answer, before the plan

**No class is worth real money for its alpha today. One class is worth real money for its beta: the index.**

Every class fails the same three tests: net of cost the mean trade is not positive, the out-of-sample sample is
too small to separate the effect from noise, and the class's own intrabar record is at or under break-even.
The honest real-money position is therefore not a strategy at all — it is the cheap index fund plus a T-bill
sleeve, which is a *contract* (a fee you do not pay, a yield the central bank pays), not a measured edge.

What this gameplan does is name, per class, the one measurement that would change its verdict, so that the first
class to clear can be recognised instead of argued about.

| | today | what it means |
|---|---|---|
| money-ready classes | 0 of 10 | no class may be sized |
| classes with a surviving challenger | 0 of 10 | every challenger failed or ran out of sample |
| live STRONG_BUY labels after the gate fix | 0 of 28 | the live board was 23 of 28 from two failing classes |
| cost gate | 0 of 10 classes clear 26 bp round turn | mean trade +6.3 bp, median −39 bp |

---

## 1. The three rules every class must pass

1. **Payer rule.** Only fund a hypothesis with a counterparty compelled by rule: exchange funding, contractual
   roll or carry, a coupon. A pattern in public OHLCV with no payer is not an edge, it is a shape.
2. **Cost rule.** The candidate must clear **2× measured slippage** for its class, with a bootstrap 95% CI on the
   mean that excludes zero. Cost ceilings used here: BOND 5 bp, ETF 10, EQUITY 12, FUTURES 6, COMMODITY 8,
   FOREX 7.5, CRYPTO 40, MEMECOIN 40, PENNY_STOCK 50.
3. **Power rule.** Declare the bars before the data: n ≥ 100 forward rows, DSR ≥ 0.95 against the counted number
   of trials, PBO ≤ 0.20, split-half stable, no single symbol over 35–60%. Extend the window; never extend the
   parameter search.

**Sizing ladder (unchanged):** paper → shadow → micro (1 unit) only after a class clears rule 3 → double at 2n.
Real money needs an explicit greenlight. Nothing in this repo is at that step.

---

## 2. Per-class gameplan

### CRYPTO — freeze direction, harvest funding
- **Today:** n=4004 / WR 36.1% / PF 1.028 gross, FAIL; /audit3 KILL at net PF 0.814; 56 trials, DSR 0.405.
- **The one test that would change it:** funding-carry, held as a delta-neutral book, with the collateral-yield
  question answered in writing per venue. Carry ex-top-symbol clears 26 bp by 1.5–2.0×; at 2× notional it fails
  cost of capital unless perp collateral earns interest (+2.15 pp swing).
- **Risk control:** vol-target the book, cap one symbol at 35%, hold ≥90 days (breakeven 25–34 d at 24–32 bp),
  kill on CI-LB ≤ 0 at the day-60 checkpoint.
- **Do not:** run direction ML (51.3% ≈ coin), re-test the 56-cell grid, size the rsi5070 shadow lane because it is
  "close" (net PF 1.07, CI-LB 0.89).
- **First checkpoint:** 2027-06-30.

### EQUITY — beta is the product; one breakout pod
- **Today:** n=433 / WR 58.0% / PF 1.167 gross, FAIL; selection alpha **−0.12%** (picks lose to holding);
  best challenger KELT 0.925; `smart_money_consensus` decayed −86% and is 39.6% NVDA.
- **Growth-stock lane (the user's question):** a growth book needs its own payer and its own gate — earnings
  revisions and post-earnings drift, not a momentum chart. It must beat holding the same names, with IR ≥ 0.5 vs
  SPY total return and down-capture measured. Until then growth exposure is bought, not picked: VFV/XEQT (CAD),
  VTI/VOO (USD), VXUS/VEU for the missing international wrapper.
- **Risk control:** vol-scaled stops, time-based exits, no symbol > 60%, both halves positive, 2× cost test.
- **Do not:** re-test the RSI2/consensus families, quote score-band tiles, or treat a 10-name Sharpe as edge
  (+0.222 on 10 names became +0.002 on 28).
- **First checkpoint:** 2027-09-30.

### ETF — the vehicle class, plus one monthly rotation slot
- **Today:** n=75 / WR 6.7% / PF 0.080 intrabar (INSUFFICIENT_N); /audit3 WEAK at 1.013; best challenger KELT
  1.510 at n=52, CI crosses zero. Round 2 did not test ETF; §08 of /audit4 does: xs_lowvol 0.860 vs basket 0.717,
  shift p 0.086, DSR 0.933.
- **The one live candidate:** `M_L252_k8` (25 ETFs, 12-month cross-sectional momentum) — OOS CAGR 13.82% vs 12.28%
  hold, maxDD −22.6% vs −34.3%, holds at 2× cost. It is **not validated**: its bottom-5 sign check also returns
  +14.7% OOS, so most of it is beta.
- **Pre-registered promote/kill (written before the forward window):** *promote* only if it beats hold net of cost
  **and** the bottom-5 / beta-adjusted check fails to explain it **and** full-grid DSR moves above 0.5;
  *kill* if the forward excess CI still includes zero after 2 quarters or drawdown converges to hold.
- **Risk control:** monthly cadence only (slippage is ~234% of per-trade PnL at faster cadence), turnover cap,
  IR ≥ 0.5 vs SPY, freeze the rules for the window.
- **First checkpoint:** end of forward slot 4.

### BOND — emissions off, rebuild on total return
- **Today:** n=43 / WR 7.0% / PF 0.293; /audit3 KILL (net 0.578); **round 2 (new):** 8 bond ETFs, 828 trades,
  best cell KELT 1.022 at n=146 with CI [−0.45, +0.59] — the sample is large enough, the edge is not there.
- **The one test that would change it:** the same three rules on **total-return** series. Coupon is most of bond
  return and every series here is price-only, so the current null is provisional, not final.
- **Risk control:** IEF was 100% of BOND P&L; cap one instrument at 40%, state the tail (duration × rate shock).
- **Do not:** tune the curve-slope rule (t=2.10 on 49 position-days fails the calibrated bar).
- **Cash answer:** SGOV (USD) / CASH.TO, ZST (CAD) pay the policy rate — that is the real BOND return today.
- **First checkpoint:** after the total-return rerun (peer plan item A3).

### FOREX — hard freeze, the class is unmeasurable
- **Today:** n=712 / WR 30.5% / PF 0.627; /audit3 KILL at 0.479; 4 FX symbols dead since 2026-02-09; 0/35 cells
  passed CI + permutation. Round 2 did not include FX: a dead feed cannot be challenged.
- **The one test that would change it:** a live, dual-sourced feed for 30 days, then one symmetric trend pod on
  USDJPY with bounded stated tail and DXY benchmark.
- **Risk control:** symmetric exits only. The 99.5% WR contrarian family is a short-vol shape; ~9 × −100% events
  erase the book, so its win rate measures the take-profit distance, not skill.
- **Do not:** run FX ML, invert the contrarian family, or tune costs away — PF is 0.536 even at zero cost.
- **First checkpoint:** none this cycle.

### COMMODITY — one rebuild: roll-yield carry
- **Today:** n=255 / WR 40.4% / PF 1.066; /audit3 WEAK at 0.278; selection alpha **−4.05%**; COT over-emission
  falsified 2026-05-13 (6.33×, 38 signals from 6 CFTC weeks). Round 1's KELT 4.529 is n=15 — uninformative.
- **The one test that would change it:** `commodity_basis_carry` has **zero rows** and `contango_roll_yield` is
  misclassified. Fix those two emitters, charge the roll explicitly, benchmark a term-structure-neutral basket.
- **Risk control:** vol-target, cap one contract at 60%, decay gate (2nd half ≥ ½ of 1st).
- **First checkpoint:** 2027-09-30.

### FUTURES — the best measurement lane, blocked by rolls
- **Today:** n=103 / WR 42.7% / PF 1.333 gross but /audit3 INSUFFICIENT_N (5 rows); **the only positive selection
  alpha in the estate (+5.06%, n=4)**; 27 years of history available; roll gaps unmodelled.
- **The one test that would change it:** roll-adjusted continuous series, then one vol-scaled TSMOM pod on
  ES/NQ/ZN/ZC/ZS/CL/GC, zero-excess hurdle, explicit roll cost.
- **Risk control:** 20% per contract, decay gate, effective-N across the family, no golden-cross re-tests.
- **First checkpoint:** n=60 interim, then n=100 + DSR ≥ 0.95.

### MEMECOIN — tested once, park it
- **Today:** n=104 / WR 28.8% / PF 0.622 FAIL. **Round 2 (new):** 5 pairs, 263 trades, best KELT 1.545 at n=52,
  CI [−5.0, +14.4]; the label defect that made this class look unmeasured is fixed (MEME → MEMECOIN alias).
- **Verdict:** under-powered and top-heavy; ≈775 OOS trades needed at the observed effect. Park it. Do not tune it.
- **First checkpoint:** none; a new hypothesis must come with a payer.

### PENNY_STOCK — NO_TEST, not a number
- **Today:** n=4 on the board, PF 0.178. **Round 2 (new):** 6 names under $5, 437 trades, every cell negative
  (best DONCH20 0.795 at n=84), negative even at a uniform 5 bps.
- **Verdict:** no decision is possible and no sample size fixes a negative mean. Mark it `NO_TEST` and remove it
  from the money-ready board until a mechanism exists that survives 50 bps and models halts, rugs and illiquidity.
- **First checkpoint:** none.

### MUTUAL_FUND — keep the screener, park the predictor
- **Today:** screener 2 of 8 pass hard gates (FXAIX, SWTSX); H-MF-01 OOS +1.23%/mo, excess CI [−0.71, +1.10],
  43% of months ahead — not distinguishable from equal weight at n=23 months.
- **Verdict:** the screener is a *fee contract* (7.95 bp/yr), not a return forecast. Keep it; do not re-run the
  ranking with tweaks.
- **First checkpoint:** only if a non-price variable (fees, flows, turnover) earns its own pre-registration.

### OPTIONS and INDEX — no lane
- **OPTIONS:** no historical data layer; a contract returns 0 bars. Zero trials.
- **INDEX:** a benchmark, not a strategy. It is what the beta sleeve buys.

---

## 3. The real-money answer, stated as a portfolio

| sleeve | vehicle | why it is allowed now |
|---|---|---|
| Equity beta | VFV.TO / XEQT.TO · VTI / VOO · VXUS or VEU | equity risk premium, assumed not measured, and labelled as such |
| Cash | SGOV · CASH.TO / ZST | policy-rate carry (~4.3%); also the correct hurdle |
| Mutual-fund accounts | FXAIX / FZROX | same beta at 0.00–0.015% |
| Alpha | **$0** until the first class clears rule 3 | micro on promotion, double at 2n |

**Risk controls on the whole book:** position cap 35–60% by class, vol targeting, a stated loss tail before any
win rate is quoted, a drawdown kill rule, and a written falsifier per sleeve. No sleeve grows because it "feels
right"; it grows when its own forward rows clear the bar.

---

## 4. Order of work (the critical path)

1. **Measurement first** (blocks every verdict): ghost rows to 0, feed repair and dual-source checks, total-return
   rebuild, coverage-bias correction, evidence quarantine, trial freeze.
2. **Then the six pods**, one per class that has a payer: crypto position, crypto carry, equity breakout, ETF
   dual-momentum, ETF Faber, futures TSMOM. Everything else stays frozen.
3. **Then one promotion decision** at n ≥ 100 — or an explicit deferral, written down.

## 5. What would make this page say "one class is worth real money"

A class qualifies when, at n ≥ 100 forward rows and 2× its measured cost, the net CI-LB is above zero, DSR ≥ 0.95
against the counted trials, PBO ≤ 0.20, both halves positive, no symbol over the cap, and the effect is not
explained by its own bottom-quintile or beta check. Until then the answer to "which class should I put real money
in" is: **the index, and only the index.**

*Research and operating plan. Not investment advice.*
