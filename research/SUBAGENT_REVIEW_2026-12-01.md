# Second-opinion review: the M-108 cross-asset programme vs this one

Date 2026-12-01. Five independent models were asked to rank two research approaches for detecting real
trading edge, and to name each one's failure modes. This file records what they said, what was done
about it, and how much weight the panel deserves.

## How the review was obtained

The first-choice dispatch targets were all unavailable, which is worth recording because it is the
reason the panel is made of small open models rather than the frontier CLIs:

| target | result |
|---|---|
| `claude -p` | `Credit balance is too low` |
| `codex exec` | `The 'gpt-5.4' model is not supported when using this Codex with a ChatGPT account` |
| `gemini -p` | `throwIneligibleOrProjectIdError` |
| `grok -p` | `401 ... no auth context` |
| `opencode run` | `This API key has expired` |

Fallback: `tools/consult_multi.py --fanout diverse5`, which reached five models through provider API
keys — llama-3.3-70b and llama-4-scout and mistral-small-3.1 and gpt-oss-120b (Cloudflare) plus
llama-3.1-8b (DeepInfra). Raw replies are reproducible with the prompt in the appendix.

**Weight to give this:** these are small models answering a methodological question with no access to
the code or the data. They are a sanity panel, not an authority. They agree with each other almost
word for word, which is itself a warning that agreement among small models is not evidence.

## What they were shown

- **A (peer, M-108):** 9 asset classes, dozens of models, purged walk-forward, Monte Carlo
  block-permutation, BH + max-t, deflated Sharpe, then paper trading with per-class TP/SL. Headline
  claims: "H-272 vol forecast validated, BTC R² 0.87, IC 0.971, QQQ R² 0.75". Paper rows seeded with
  `entry_price=null, tp=null, sl=null, status="pending_entry"`.
- **B (this work):** one question, sealed prereg, costs measured from 168 real chains, additive
  metrics, own-market buy-and-hold benchmark, ledger refuses to mark a pending row before expiry.

## The consensus

**5 of 5 ranked B above A.** The reasons were identical across models:

| question | panel answer |
|---|---|
| where does R² 0.87 come from? | **tautology**: with RV20 as a feature and the volatility level as the target, the model learns `future vol ≈ today's RV20`, i.e. volatility persistence. Not a forecast. |
| is IC 0.971 plausible? | no, for anything but a persistence target. For forward returns it would mean near-perfect prediction. |
| which paper-trade practice is auditable? | B. A null-price "pending" row is not a trade, and filling the price later allows hindsight. |
| which has more false discoveries? | A: ~180 tests, and BH controls FDR rather than family-wise error. |
| what should B adopt? | (1) block-permutation p-values, (2) purged walk-forward CV, (3) deflated Sharpe. |
| what is unproven in A? | "H-272 validated" — until it is tested on data that did not exist when the model was fit. |

One model (gpt-oss-120b) also criticised B specifically: the option-chain sample is a nine-month
window, the -366% additive drawdown signals leverage fragility, and a single OOS split can still
overfit. All three are already disclosed in the reports; the first is the reason the credit column is
labelled a bound rather than a backtest.

## What was actually done about it

Adopting a critique means running it, so `tools/research/varswap_robustness.py` computes the two
things that were missing (purged CV was already moot — the monthly design has no overlapping labels):

| test | result | reading |
|---|---|---|
| block permutation of the gate (2,000 draws, 6-month blocks) | **p = 0.2449** | the gate's month selection is **not** distinguishable from picking 116 of 238 months at random. The gate is a filter that happens not to hurt; it is not evidence of timing skill. |
| deflated Sharpe (14 variants in the family) | **0.8452** | after charging the search, an 84.5% probability the true Sharpe is above zero. Expected max Sharpe under the null is 0.559 against an observed 1.045. |

The first result is a genuine downgrade of something this work had been quietly implying: the sealed
gate has no demonstrable selection value. The second is a genuine upgrade in rigour: the premium
survives deflation, but at 84.5%, not at the certainty a raw Sharpe suggests.

## What this does not change

The sealed verdicts stand. V2 still fails the drawdown clause at the sealed size. The put spread's
premium is still a pricing artefact at measured credit. The forward ledger is still one open month
with zero resolved outcomes. A panel of small models agreeing with the methodology is not evidence
about the market, and nothing here should be read as promotion.

## Appendix — the prompt

```
You are reviewing two competing research approaches for detecting real trading edge. Be blunt and
specific. Do not hedge with "both have merit". Rank them and name the failure modes of each.

APPROACH A (peer, "M-108 Predictability Atlas"): 9 asset classes, dozens of models per class, purged
walk-forward CV, Monte Carlo block-permutation p-values, BH + max-t correction, deflated Sharpe, then
live paper trading with per-class TP/SL. Reported headline results: "H-272 volatility forecast
validated, BTC R^2=0.87, IC 0.971, QQQ R^2=0.75". Price-direction models rejected for all classes.
Dealer-gamma theory blocked for lack of historical open interest. Paper trades seeded with
entry_price=null, tp=null, sl=null, status="pending_entry", to be filled "when the trigger fires".

APPROACH B (mine): narrow, one question at a time. Short the variance risk premium. Sealed
pre-registration before reading returns; a candidate only passes if OOS t>=2 AND in-sample sign
consistency AND Bonferroni over 4 tests. Costs measured from 168 real option chains (sell the short
leg at bid, buy the wing at ask) rather than assumed. Metrics are additive (sum of monthly returns)
because one month can lose more than 100% of posted capital. Every claim is benchmarked against the
same market's own buy-and-hold over the identical window, never against zero. The ledger refuses to
mark a pending row before expiry. Result so far: the variance swap carries a real premium (5.4%/month,
Sharpe 0.59, but -366% additive drawdown); the put spread's apparent edge collapsed from Sharpe 1.18
to 0.20 once credit was re-priced from 168 measured chains instead of a guessed skew.

QUESTIONS:
1. Where is R^2=0.87 on a volatility-level forecast most likely coming from leakage or tautology?
2. Is "IC 0.971" plausible for anything other than a persistence target?
3. Approach A seeds paper trades with null prices and calls them pending. Approach B refuses to write
   a ticket until the gate fires and the entry price exists. Which produces an auditable forward record?
4. Approach A tests ~180 hypotheses and corrects with BH + max-t. Approach B tests 4 and corrects with
   Bonferroni. Which has more expected false discoveries?
5. What should B adopt from A? At most three things, ranked by value.
6. What single claim from A should be treated as unproven until something specific happens?
```
