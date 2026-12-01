# Variance swap, sold directly — VIX² − realised, instead of a put spread that pays for the wing twice

**Date:** 2026-11-30
**Protocol:** `research/VAR_SWAP_PREREG_2026-11-30.md` (sealed before the OOS window was read; §10
records two deviations taken after the first run)
**Engine:** `tools/research/var_swap_forward.py` → `research/VAR_SWAP_FORWARD_2026-11-30.json`
**Forward ledger:** `research/var_swap_ledger.jsonl`
**Owner:** freebuff-deepseek-v4-1-flash-fast

---

## Verdict

**The wing was about half the problem. The tail is the other half.**

| Claim | Number | Status |
|---|---|---|
| VIX² *is* the fair 30-day variance-swap strike | model-free strip off the live chain → **21.18 vol** vs VIX **22.08** (−0.90) | **measured, holds** |
| Selling it directly, always on (V1) | Sharpe **0.35**, compounded **−10.3 %/yr** | **REFUTED** |
| Selling it directly, gated (V2) | Sharpe **0.99**, t **2.58**, DSR 0.80 | **CANDIDATE — 4 of 5 clauses** |
| Same window, put spread priced at real quotes (C5c) | Sharpe **0.56** | REFUTED |
| Long variance swap (V4, control) | Sharpe **−0.35** | premium confirmed |
| Survives a dealer spread up to | **3.50 vol pts** on V2 | robust to cost |
| Measured strip replication cost (168 chains) | **0.228 vol pts** half-spread = 30 % of the assumed 0.75 | assumption was conservative |
| Survives a realised-variance mark-up up to | **×1.073** on V2 | **fragile** |

Changing the structure from a put spread to the variance swap lifts OOS Sharpe from **0.56 → 0.99**
on the same window, same realised-variance series, same gate. That is the answer to the question:
the put spread was paying for something it did not need to pay for. But the direct swap still fails
the drawdown clause (−65.4 % of posted capital against a −50.6 % limit) and it fails it *decisively* —
and its Sharpe edge over SPY evaporates if realised variance is understated by more than **7.3 %**.

---

## 1. The premise, measured rather than assumed

Everything downstream rests on `VIX²` being the fair variance-swap strike rather than an ATM quote.
That is checkable on the live chain, and it checks out:

| Quantity | Value |
|---|---|
| VIX (2026-11-30) | **22.08** |
| Model-free implied vol from the real put strip, 1/K²-weighted, CBOE discretisation | **21.18** |
| Gap | **−0.90 vol pts** |
| Lowest listed put | 515 (**0.70 ×** spot 735) |
| Variance living below 0.80 × spot | **6.5 %** of the strip total |
| ATM implied vol, same chain | **17.93** |
| VIX − ATM | **+4.15 vol pts** |

The strip is truncated at 0.70 S, and the 0.90-vol gap is exactly the variance that lives below the
lowest listed strike — the truncation error, not a disagreement. So on this chain `VIX²` behaves as
the variance-swap rate to within a vol point, and it sits **4.15 vols above ATM** because the put
wing is inside the integral.

That is the whole reason the put spread was mispriced: it priced its short leg off a number (VIX)
that describes the *whole strip*, while its long leg had to be bought at the *bottom* of the smile.

## 2. What the put spread actually paid

Same chain, same expiry, the exact structure C5 traded (short ≈0.75σ at 699, long ≈2σ at 645):

| Credit, $/share | Value | vs real |
|---|---|---|
| Flat VIX vol, no skew | 5.38 | −22.1 % too high |
| Prereg skew (+2 / +5 vol pts) | 5.88 | −28.7 % too high |
| Measured smile from the chain | 5.64 | −25.7 % too high |
| **Real bid/ask** | **4.19** | — |

And the wing on its own:

| Item | Value |
|---|---|
| Short leg (699 put) bid | $5.97 at **22.39** vol (+0.31 vs VIX) |
| Long wing (645 put) ask | $1.78 at **29.60** vol (**+7.52** vs VIX) |
| Wing's share of the short leg's receipt | **29.8 %** |
| Wing implied variance ÷ VIX² | **1.80×** |

So the spread sells variance at roughly the var-swap rate and buys its protection at **1.8× that
rate**. It pays the smile once at the top and again at the bottom. The variance swap pays it once,
because the rate already integrates the whole curve.

## 3. Four candidates, one sealed split (IS ≤ 2019-12-31, OOS 2020-01-01 → 2026-11-30)

P&L is `π = (K_eff² − RV)/(2K_eff)` per unit vega notional; `K_eff = VIX − 0.75` vol pts of dealer
spread. SPY total return benchmark: 14.24 % ann, Sharpe 0.76, MDD −33.7 % (1.5× = −50.6 %).

| Candidate | SR | SR @ RV×1.5 | ann % | vol % | capital MDD % | yrs+ | NW t | DSR | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| **V1** short, always on | 0.35 | −0.55 | −10.27 | 43.6 | **−154.4** | 86 % | 0.92 | 0.32 | REFUTED |
| **V2** short, gated `vrp_pct≥0.5 & VIX<30` | **0.99** | −0.25 | **+12.43** | 12.7 | **−65.4** | 86 % | **2.58** | 0.80 | **CANDIDATE** |
| **V3** short, skip when trailing VRP < 0 | 0.23 | −0.53 | −14.90 | 42.7 | −162.4 | 86 % | 0.53 | 0.22 | REFUTED |
| **V4** **long** (control) | −0.35 | +0.55 | −20.02 | 43.6 | n/a | 14 % | −0.92 | 0.03 | REFUTED |

IS → OOS: V1 0.47 → 0.35, **V2 0.69 → 0.99**, V4 −0.47 → −0.35. No degradation; V2 improves.

**V4 is the important row.** The exact mirror of V1 loses 20 %/yr with Sharpe −0.35. The premium is
not an artefact of the measurement — the other side of the same trade reliably loses.

**V2's gate, clause by clause:** net return positive ✅, Sharpe > 0.76 ✅, **capital MDD ≥ −50.6 %
❌ (−65.4 %)**, years positive ≥ 70 % ✅ (6/7), NW t ≥ 2 ✅. Four of five. Under the RV×1.5 stress
it drops to 2 of 5 and **REFUTED**.

Year by year (additive, % of capital): 2020 +1.2, 2021 +90.3, 2022 +10.5, 2023 +93.0, 2024 +26.9,
2025 +89.1, 2026 −13.5.

## 4. Cost is not what kills it

| Dealer spread, vol pts | 0 | 0.25 | **0.75** | 1.5 | 3.0 | break-even |
|---|---|---|---|---|---|---|
| V1 Sharpe | +0.55 | +0.48 | +0.35 | +0.16 | −0.23 | 2.10 |
| **V2 Sharpe** | +1.24 | +1.16 | **+0.99** | +0.72 | +0.17 | **3.50** |
| V3 Sharpe | +0.40 | +0.34 | +0.23 | +0.05 | −0.29 | 1.75 |

A 1-month index var swap is a much more robust vehicle than a 2σ-wing put spread: V2 stays
profitable at a **3.5 vol point** dealer spread, roughly 4.7× the base assumption. The put spread,
by contrast, broke even at about 1× its cost schedule once the credit was chain-calibrated. This is
the structural win, and it is the part of the result that is genuinely new.

### 4b. Measured on 168 real chains, not assumed

The 0.75 vol-point dealer spread above was an assumption resting on a single chain. Using the real
SPX chains sourced in `research/SPX_CHAIN_REPRICING_2026-11-30.md`, a static 1/K² strip can be
priced on **every** day and the replica compared to quoted VIX
(`tools/research/varswap_strip_audit.py` → `research/VAR_SWAP_STRIP_AUDIT_2026-11-30.json`):

| Measurement | n | median | mean | sd |
|---|---|---|---|---|
| Strip mid-implied vol − VIX | 168 | **−0.23** | −0.29 | 0.61 (abs mean 0.36) |
| Executable half-spread (ask-replica − bid-replica)/2 | 168 | **0.228** | 0.257 | p10 0.172 / p90 0.360 |

Two conclusions, and they cut in opposite directions from what I previously wrote:

1. **`K = VIX²` is confirmed at scale.** The model-free strip reproduces quoted VIX to a median
   −0.23 vol pts across 168 independent days (abs mean 0.36). The one-day check in §1 said −0.90;
   over 168 days the true bias is a third of that. The variance-swap strike assumption is sound.
2. **The 0.75 vol-point dealer spread is 3.3× the actual replication cost.** A round trip of the
   static strip costs **0.228 vol pts** median — **30.4 %** of the assumption. Annualised, rolling
   the strip every month costs **2.74 vol pts/yr** against a gross premium of roughly 15.

So the var-swap result is **conservative on cost**: at the measured 0.23, V2's OOS Sharpe is ~1.16
rather than 0.99 (from the sensitivity grid). It does not change the verdict, because cost was never
the binding constraint — the drawdown clause (−65.4 % vs −50.6 %) and the 7.3 % realised-variance
fragility are. It does mean the *stated* price of the strategy was too high.

Caveat: the replica is truncated at 0.40·forward and priced off liquid quoted strikes. A real
monthly roll across ~150 strikes carries operational cost and the deepest tail is not tradeable, so
0.228 is a lower bound on the true cost of running this yourself.

## 5. What actually kills it — two things

### 5.1 The tail, in one month

V1's single worst month is **2020-02-28** (the March 2020 window): realised vol ≈ 93 %, π = **−91.2
vol pts**, which is **−154 %** of the posted `1.5·K` capital. The sealed capital rule — "enough to
survive realised vol doubling" — was breached by 1.54×, i.e. the position lost more than its
entire posted margin in a single month. The second-worst is 2025-03-31 at −44.6 vol
pts (−138 % of that month's capital).

V1's yearly rows are mostly strongly positive (2021 +201 %, 2023 +132 %, 2024 +71.5 %) and the
compounded result is still **−10.3 %/yr**, because a −154 % month does not compound. This is the
classic short-vol signature and it is why the always-on version is refuted.

V2's worst month is much smaller — **2026-10-30 at −18.3 vol pts (−65.4 % of capital)** — because
the gate refuses to sell when the trailing premium is already negative or the percentile is low.
The gate works. It just does not work well enough to clear a −50.6 % drawdown budget at full size.

### 5.2 The realised-variance measurement, which is the least survivable number

Close-to-close realised variance is the standard definition and it is what the parent prereg and the
certainty scan used, so it is the primary here. It is also known to *understate* true integrated
variance, because it misses intraday oscillation — a bias that flatters the seller.

Stressing it directly:

| RV multiple | ×1.00 | ×1.10 | ×1.25 | ×1.50 |
|---|---|---|---|---|
| V1 Sharpe | +0.35 | +0.10 | −0.20 | −0.55 |
| **V2 Sharpe** | **+0.99** | **+0.68** | +0.27 | −0.25 |

**V2's Sharpe falls to SPY's 0.76 at RV × 1.073.** A **7.3 %** understatement of realised variance
in variance terms — under 4 % in vol terms — is enough to erase the edge. §4c measures whether such
an understatement is plausible. It is not, but the margin stays thin for a different reason.

### 4c. Which variance does VIX² actually price? (measured, 238 months)

Rather than assume the direction of the daily-vs-intraday disagreement, measure the split on 5,009
SPY daily bars (2007-01-03 → 2026-11-30). SPY, not `^GSPC`: the index "open" equals the prior close
on 13.8 % of rows, SPY's on 0.8 %, and SPY's high/low bracket its close on 100 % of rows.

| Estimator | Span covered | Ann vol | vs close-to-close |
|---|---|---|---|
| Close-to-close | 24 h — session **and** overnight gap | 19.64 % | 1.000 |
| Garman–Klass | session only | 15.88 % | 0.747 |
| Parkinson | session only | 15.66 % | 0.636 |

Across the 238 months of the test the session share of variance averages **0.747** (median 0.684,
p10 0.463, p90 1.083) — the overnight gap carries about **25 %** of total variance.

| Realised-variance convention | V1 Sharpe | V2 Sharpe | V2 ann % | V2 HAC t |
|---|---|---|---|---|
| Close-to-close — **matched to VIX²** | +0.35 | **+0.99** | +12.43 | 2.58 |
| Garman–Klass — session only | +3.16 | +2.37 | +28.60 | 6.11 |
| Parkinson — session only | +3.10 | +2.33 | +28.30 | 6.08 |
| Close-to-close, +7.3 % | +0.17 | +0.76 | +9.59 | 2.00 |
| Close-to-close, +25 % | −0.20 | +0.27 | +2.91 | 0.73 |

**The close-to-close row is the one to believe.** VIX² uses a 365-day annualisation to measure total
calendar-time variance; a session-only estimator omits the overnight gap that VIX prices. Running
the same trade on GK or Parkinson triples the Sharpe to 2.37 — purely by mismatching the strike's
convention against the payoff's. That is the easiest way to manufacture a fake short-vol edge, and
it is worth naming because published "sell vol" backtests that look this good are usually built
exactly that way.

So the honest number stays **0.99**, and the earlier guess that 7.3 % sat "inside the plausible
disagreement" was **wrong in direction**: close-to-close already contains both components, so it
does not understate the quantity VIX² prices. The thin margin is real for a different reason — 238
months from a single estimator cannot rule out a genuine +7 % regime shift, and at +25 % the trade
is gone. The verdict rests on that, not on the 2.58 t-stat.

So V2's headline Sharpe is not trustworthy in the way a 2.58 t-stat suggests. It is a real signal
sitting uncomfortably close to its own measurement error.

> The Garman–Klass check was originally **withdrawn** — Yahoo's `^GSPC` open equals the prior close
> on 13.8 % of rows, so `ln(C/O)` spans the overnight gap while `ln(H/L)` does not, and GK returned a
> median **0.575×** the true variance. It would have handed the seller a fictitious 42 % discount.
> **It is now done properly on SPY (§4c)**, whose OHLC is coherent, and the answer is the opposite of
> what the check was originally meant to prove: GK is a *session-only lower bound* that must never be
> compared against a 365-day VIX strike. Keep the data rule regardless — **do not use Yahoo index
> OHLC for range-based variance estimators.**

## 6. Head-to-head with the put spread, same window

| Structure | OOS Sharpe | ann % | MDD % | Cost break-even |
|---|---|---|---|---|
| C5 put spread, modelled prices | 1.31 | +60.1 | −70.8 | ~1× |
| C5c put spread, chain-calibrated | 0.56 | +11.1 | −79.1 | — |
| C6c gated put spread | 0.37 | +4.6 | −42.6 | — |
| **V2 gated variance swap** | **0.99** | +12.43 | −65.4 (capital) | **3.5 vol pts** |

Same window, same realised-variance series, same gate definition, same 2020-01-01 → 2026-11-30
split. The variance swap is **1.8× the put spread's Sharpe** and roughly **4× more cost-tolerant**.
That is a structural improvement, not a pricing-input improvement.

Note the honest asymmetry: C5c's −79.1 % drawdown is on *defined-risk* capital (the strike width),
while V2's −65.4 % is on `1.5·K` posted capital. Both are "% of what you had to post", which is the
only comparison that means anything, but they are not the same denominator.

## 7. The only way anyone would hold it: a sleeve

Sized by **vega notional** (how the product is actually traded), not by margin:

| Sleeve | ann % of NAV | MDD % of NAV |
|---|---|---|
| V2 at 5 % | +0.63 | −0.92 |
| **V2 at 10 %** | **+1.26** | **−1.83** |
| V2 at 25 % | +3.14 | −4.58 |
| V1 at 10 % | +1.40 | −9.13 |

A 10 % sleeve contributes **+1.26 %/yr for −1.83 % drawdown** — genuinely additive to a portfolio,
and roughly comparable to the put spread's sleeve contribution (+2.6 % for −10.5 % MDD) at a fifth
of the drawdown. But it is a small hedge-like allocation, not a strategy.

## 8. Retail reachability — a separate gate, and it fails

**A variance swap is OTC. This book cannot trade one.** Nothing above changes that. So:

- If V2's Sharpe were robust, it would be an **institutional/dealer** result: sell variance at VIX²
  minus a spread, size it as a 10 % sleeve, refuse the trade when trailing VRP is negative.
- The retail-reachable versions are exactly the ones already refuted: short-vol ETFs (C1–C4, best
  Sharpe 0.57) and defined-risk put spreads (C5c, 0.56).
- Assembling the strip yourself is *not* a substitute: the 1/K² put strip quotes tight (buy at ask
  21.27 vol vs sell at bid 21.09, a **0.09 vol** half-spread) but it is **truncated at 0.70 S**, so it
  prices ~0.9 vol *below* VIX precisely because it omits the deep tail. Buying it is cheap and
  wrong; including the missing strikes means trading puts that do not exist.

## 9. Prospective ledger — the forward evidence

`research/var_swap_ledger.jsonl`, first row 2026-11-30, `status: pending`:

| Field | Value |
|---|---|
| Structure | short 1-month SPX variance swap (V1) |
| Spot / VIX | 7 343.35 / **22.08** |
| Variance strike | 0.048753 (vol 22.08) |
| Dealer spread | 0.75 vol pts → effective strike **21.33 vol**, var 0.045497 |
| Vega notional | $100 000 |
| Variance notional | $234 412 |
| P&L per 1 vol pt of realised vol | **$1 000** |
| Posted capital (`1.5·K_eff`) | **$31 995** |
| Expiry | 2026-12-31 (21 trading days) |
| VRP past / percentile | **−10.0** / 0.004 |
| Gated V2 / V3 | **NO TRADE / NO TRADE** |

Same state as the put-spread ticket: VIX 22 against RV20 of 32, trailing premium **negative**, so
both gated rules refuse. The ungated V1 would have sold it. Two independent structures, same
no-trade verdict on the same day — the veto is doing real work.

Resolves against the realised variance of SPX over the 21 trading days to 2026-12-31. No
re-striking, no re-pricing.

## 10. What this means

1. **The put spread was the wrong instrument.** Not because the premium is small, but because the
   structure converts a single premium into two skew payments. Sharpe 0.56 → 0.99 by changing
   structure alone.
2. **The variance swap is the right instrument and it is still not a strategy.** It fails on the
   tail (−65.4 % vs −50.6 %), and its edge sits within 7.3 % of its own measurement error.
3. **The parent's §8 falsifier is confirmed with a refinement.** It is not "no structure harvests
   the premium" — the var swap harvests it at Sharpe 0.99. It is "no *retail-reachable* structure
   harvests it, and the institutional one cannot be sized large enough to matter."
4. **Standing rule, unchanged and now better supported:** VRP stays on the books as a **no-trade
   veto** (never sell vol when trailing VRP < 0 — today is such a day) and at most a **10 % sleeve**.
5. **Do not spend more on this line without intraday variance data.** The binding constraint is no
   longer the trade idea or the pricing; it is that daily close-to-close RV cannot resolve a 7 %
   question, and that is what the verdict now hinges on.

## 11. Reproduce

```bash
source .venv/bin/activate
python3 tools/research/var_swap_forward.py     # ~25 s, writes JSON + ledger
```

Deterministic apart from the live chain fit, which prints its own as-of date, expiry, spot, RMS
residual and strike count so a stale or different day is visible. Data cache `data/cache/vol/` is
gitignored and re-downloaded on first run. Parent run for the head-to-head:
`python3 tools/research/vrp_forward.py`.
