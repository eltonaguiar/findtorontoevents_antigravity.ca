# Paste-ready prompt for an outside provider

Copy everything between the lines. It is self-contained: numbers, method, and the specific places I am
stuck. Nothing in it depends on access to this repo.

---

You are a quantitative researcher reviewing a body of work on trading edge. Be specific and be willing
to say "that number is wrong" or "that question cannot be answered with this data". Do not hedge.

## What has been established, with numbers

**1. The variance risk premium is real but has an unbounded tail.**
Selling 1-month SPX variance swaps at K = VIX², monthly, 2007-01 to 2026-10 (238 months), with a
0.75 vol-point dealer spread and capital = 1.5 × K_eff × vega:

- mean +5.411% per month of posted capital, annualised +64.93% (additive, not compounded)
- Sharpe 0.586, hit rate 80.3%
- additive drawdown −366.21%, worst month −227.17%, seven months lose more than the entire posted
  capital
- deflated Sharpe (Bailey/López de Prado, 14 strategy variants tried): 0.8452

Metrics are additive because a single month can lose more than 100% of posted capital, which makes a
compounded equity curve negative and its drawdown undefined.

**2. The gate does not work.** The preregistered gate was VIX-minus-realised-vol percentile ≥ 0.5 AND
VIX < 30. Eleven economically distinct gates (VIX level, VRP level, VRP percentile, term-structure
slope, HAR forecast of variance vs strike, falling realised vol) were each tested against a
block-permutation null (2,000 draws, 6-month blocks) and Bonferroni-corrected for eleven tries:

- the sealed gate: p_perm 0.2354, p_bonferroni 1.0
- best raw p: term-structure contango, 0.0300 → 0.3298 corrected
- best mean: realised-vol-falling, 9.108%/month, p_perm 0.0570 → 0.6267 corrected
- **no gate survives**

**3. The put spread's apparent edge was a pricing assumption.** Re-pricing the 1-month 5%/15%-delta put
spread at the credit actually collectable (measured from 168 real CBOE chains, short leg at bid, wing
at ask):

- median executable/modelled credit 0.5653 (model 77% too generous)
- Sharpe falls from 1.179 (modelled credit) to 0.204 (measured credit)
- at equal −50% additive drawdown: variance swap 8.86%/yr vs put spread 2.06%/yr

**4. Sizing, not edge, was the swap's problem.** A constant fraction of 0.1365 of capital, fitted on
2007-2019 only, gives 9.28%/yr with Sharpe 0.685 and −21.08% drawdown out of sample. Volatility
targeting adds +0.045 Sharpe out of sample, which is noise.

**5. Directional prediction does not work; pick-quality filtering barely does.** A gradient-boosted
pick-quality classifier on 3,500 closed picks with 32 features, after masking every column that embeds
a forward outcome:

- pooled 5-fold AUC 0.671 (95% CI 0.654-0.688)
- logistic regression on the same folds 0.661
- time-ordered 70/30 split 0.594
- per class: CRYPTO 0.708 (time-ordered 0.780), EQUITY 0.559, ETF 0.564, FOREX 0.736 shuffled but
  0.594 time-ordered, COMMODITY 0.459 (below chance, n=50), BOND n=37 and FUTURES n=4 untrainable

Two leakage columns were found and masked: `strat_fwd_pf` (the strategy's forward profit factor, AUC
0.617 pooled / 0.787 in FOREX on its own) and `ml_composite_score` (Method C, which is 40% weighted on
the strategy's forward win rate by construction).

**6. One forward test has been run, and it is a null.** A sealed intraday test on 17 instruments across
crypto, FX and futures that were open at 03:39 UTC: predict the sign of the next 4-minute return from
5-minute momentum, with a hashed coinflip as a paired control. 13 instruments resolved (4 had no bars
in the window): momentum 53.8%, coinflip 46.2%, binomial p = 1.0. That is one period; it establishes
nothing except that the machinery seals and resolves honestly.

## What I am stuck on

1. **Is the premium timable at all, or is 238 months simply too few to detect a gate with this effect
   size?** If a gate with a true 1.5%/month edge existed, what sample would be needed to find it at 80%
   power given a 20%/month standard deviation? If the answer is "thousands of months", then every gate
   search on this dataset is hopeless and should stop.

2. **How do you get a defensible historical option credit without paid data?** I have 168 real chains
   covering nine months (2024-06 to 2025-03, VIX 11.9-38.6). Everything before that is a skew model
   fitted to those nine months and carried back by the SKEW index (R² 0.2625, residual sd 0.0642).
   61.8% of backtest months fall outside the calibration range. Is there a free or cheap source of
   historical SPX chains, or a published parametric smile whose parameters are themselves time series?

3. **Is a −366% additive drawdown a property of the strategy or of the metric?** Sizing to a −50%
   drawdown gives 8.86%/yr. Is additive drawdown the right object to quote for a strategy whose monthly
   returns are unbounded below, or does it overstate the risk a real account would face with a stop?

4. **Should the gate be abandoned entirely?** If no gate survives and the unconditional premium is
   5.411%/month, the correct implementation is to sell every month and size for the tail. Is there an
   argument for keeping a gate that has no demonstrated selection value?

5. **How do you build a forward test that is statistically meaningful without waiting years?** One
   sealed 4-minute test gives 13 correlated observations and p=1.0. What design gives real evidence in
   weeks rather than years - many instruments, many horizons, or a different object entirely (e.g.
   predicting the sign of the variance premium rather than the sign of returns)?

6. **FOREX: 0.736 shuffled versus 0.594 time-ordered on 204 picks.** Is that overfitting, regime drift,
   or simply too few rows to distinguish? What is the minimum sample for a per-class AUC to be worth
   quoting at all?

7. **What is the single most likely thing I have got wrong?** Assume one number above is an artefact.
   Which, and why?

## What I want back

- A ranked list of the three things most likely to be wrong, with the specific test that would settle
  each
- A direct answer to question 1 (the power calculation), since it determines whether the gate search
  continues
- Any free data source for historical option chains you actually know exists, not one you have heard of
- If you think the whole programme is aimed at the wrong question, say so and say what the right
  question is

---

## Notes for the operator (not part of the prompt)

- The numbers above are all reproducible from `research/REPLICATION_2026-12-01.md`.
- Reports: `research/VAR_SWAP_GATE_SEARCH_2026-12-01.md`, `research/VAR_SWAP_SIZING_2026-12-01.md`,
  `research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.md`, `research/GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.md`,
  `research/GATEKEEPER_CV_VERIFICATION_2026-12-01.md`, `research/quick_forward_ledger.jsonl`.
- The forward-test seal/resolve mechanism is `tools/research/quick_forward_test.py`.
