# The delta-hedged overlay clears 1.0 but loses to doing nothing; and a claim checker that only half works

**Date:** 2026-12-01

## 1. The vol-direction overlay, priced off real chains

`tools/research/vol_direction_overlay.py` → `research/VOL_DIRECTION_OVERLAY_2026-12-01.md`

An outside review asked for a delta-hedged ATM straddle held one month, entered at real bid/ask, and
whether it clears annualised Sharpe 1.0.

**Cost, measured from 168 real SPX chains (336 legs, strike nearest spot):**

- median straddle round-trip spread **1.01% of premium** (IQR 0.82%-1.22%)
- median single-leg spread 1.01% of mid

So the option spread does not kill the trade. It is small.

**The overlay, 191 monthly cycles (2007-2026), daily rehedge, gamma-identity P&L:**

| variant | months | mean net %/mo | Sharpe | hit |
|---|---|---|---|---|
| threshold 0 vol pts | 191 | 5.77 | 1.35 | 75.4% |
| threshold 2 | 190 | 6.07 | 1.47 | 75.8% |
| threshold 5 | 190 | 6.07 | 1.47 | 75.8% |
| threshold 10 | 188 | 6.11 | 1.49 | 76.1% |
| **always short (no signal)** | **191** | **8.39** | **2.18** | **83.8%** |

**It clears 1.0 — and that is the problem.** The no-signal benchmark beats every signal variant by a wide
margin (2.18 vs 1.35-1.49 Sharpe). HAR sits below implied in **83.8%** of months, so the rule is "short
variance almost always"; the forecast is subtracting value, not adding it. The overlay is the
unconditional short-variance trade wearing a signal's clothes, and the signal is a tax of roughly 2.3%/month.

**Caveat, stated because it matters:** the 2.18 Sharpe here is not comparable to the 0.586 from the
variance-swap study. This P&L is expressed on premium capital via the gamma identity; that one is on posted
capital. They are different denominators and the same economics. Do not quote 2.18 against 0.586.

## 2. Claim checker — and what it cannot do

`tools/research/claim_checker.py`. Extracts distinctive numbers from `research/*.md` and flags any that
appear nowhere else in the corpus.

**It does not catch the case it was built for.** Self-test results:

| test | expected | actual |
|---|---|---|
| novel numbers 0.8734 / 0.6619 | flag | **flagged** |
| real number 0.669 with real context | pass | **passed** |
| the fabricated HAR-3 table (0.424/0.407/0.471/0.364) | flag | **NOT flagged** |

The reason is the one that matters: those numbers *do* exist in the repo, in unrelated contexts (0.424 is
a BTC Sharpe, 0.407 a SPY Sharpe). Presence-checking cannot distinguish "cited correctly" from "the digits
exist somewhere else". A context-sensitive version was tried and is still too permissive, because a ±90
character window in a dense table or a JSON dump shares a metric word with almost anything.

So the tool catches invented digits, not misplaced ones. It is committed with that limitation written into
its docstring rather than presented as a solution. The fabricated table was caught by reading, not by the
script.

## Verification

- Overlay runs end to end; costs derived from the real chain files, not assumed.
- Claim checker: three self-tests above, run and reported including the failure.
- Committed locally; not pushed.

## Not done

- **The Kilo forward ledger promotion.** It needs the ledger's 7 pending rows and a paired baseline leg on
  the same timestamps. The pending rows are sealed predictions with no outcome yet, so a baseline leg
  added now would be constructed after the fact and must be labelled as such - it is not the same as the
  control leg the forward test already runs prospectively.
