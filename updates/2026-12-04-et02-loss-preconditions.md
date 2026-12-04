# Do ET-02's loss years share one detectable precondition?

Date: 2026-12-04
Tool: `tools/et02_loss_precondition.py` · Data: `reports/et02_loss_precondition_2026-12-04.json`
Answer: **No.** Every screen that catches the losses also catches the best years, and each one
costs more terminal wealth than it saves.

## Setting it up honestly

The question invites overfitting: 6 loss years against 12 candidate signals, so "they share a
feature" is nearly guaranteed by chance. The test that decides it is therefore **not** "does a
feature fire on the losses" but "how many good years does it also flag, and what does sitting
those years out cost".

Every feature is measured on the **last trading day before the year starts**, so it is knowable
at the time. No lookahead.

## Loss years are six, not four

| year | ET-02 return |
|---|---|
| 2008 | −6.3% |
| 2011 | −0.8% |
| 2015 | −2.2% |
| 2016 | −0.4% |
| 2018 | −6.5% |
| **2022** | **−25.1%** |

2011 and 2016 are small losses that are easy to forget; 2022 is in a class of its own — bigger
than the other five combined.

## Start-of-year state in the loss years

| year | SPY>200d | VIX | VIX pctile | 10y-2y | curve 6m Δ | HYG 6m | LQD 6m | TLT 6m | breadth |
|---|---|---|---|---|---|---|---|---|---|
| 2008 | **no** | 22.5 | 0.76 | +0.99 | +0.83 | −1.3 | +1.0 | +9.1 | 3/5 |
| 2011 | yes | 17.8 | 0.19 | +2.69 | +0.36 | +6.6 | +0.6 | −6.6 | 4/5 |
| 2015 | yes | 19.2 | 0.95 | +1.50 | −0.63 | −5.6 | +1.2 | +13.4 | 4/5 |
| 2016 | **no** | 18.2 | 0.74 | +1.21 | −0.49 | −9.2 | −1.3 | +3.9 | 1/5 |
| 2018 | yes | 11.0 | 0.54 | +0.51 | −0.43 | −1.3 | +0.9 | +1.4 | 5/5 |
| 2022 | yes | 17.2 | 0.30 | +0.79 | −0.36 | −1.2 | −1.4 | +2.2 | 4/5 |

Nothing is common to all six. **2018 and 2022 — the two worst years after 2008 — began in
benign conditions**: SPY above its 200d, VIX in the bottom half of its range, a positively
sloped curve and full breadth. There is no start-of-year reading of the market that separates
them from 2013, 2017 or 2021.

## What each screen would have done (2006–2026, skipped years in cash)

Base book: **7.05×, 9.75%/yr**.

| screen | years skipped | losses avoided | result | CAGR | vs base |
|---|---|---|---|---|---|
| TLT 6m > +10 (flight to safety) | 3 | 1/6 | 5.79× | 8.73% | −17.9% |
| credit: HYG 6m < 0 | 9 | **5/6** | 5.59× | 8.54% | −20.8% |
| VIX pctile > 0.80 | 2 | 1/6 | 5.51× | 8.47% | −21.8% |
| curve 6m change < −0.5 | 3 | 1/6 | 5.42× | 8.38% | −23.2% |
| VIX > 25 | 2 | 0/6 | 4.76× | 7.71% | −32.6% |
| dispersion < 5 | 2 | 0/6 | 4.80× | 7.75% | −32.0% |
| GLD 6m > +10 | 6 | 2/6 | 4.13× | 6.99% | −41.5% |
| credit: HYG < LQD 6m | 9 | 4/6 | 4.17× | 7.03% | −41.0% |
| SPY below 200d | 6 | 2/6 | 3.83× | 6.60% | −45.8% |
| SPY vol60 > 20 | 5 | 1/6 | 3.81× | 6.58% | −46.0% |
| curve inverted (< 0) | 4 | 0/6 | 3.63× | 6.33% | −48.5% |
| breadth ≤ 2 of 5 | 5 | 1/6 | 3.59× | 6.27% | −49.2% |

The best outcome of any single screen is **−17.9% terminal wealth**. The best *coverage* —
credit contraction, 5 of 6 losses — still costs **−20.8%**, because it also sits out 2009
(+13.4%), 2019 (+30.8%) and 2023 (+21.3%). That is the recurring shape in this repo: the
condition that marks danger is the same one that marks the recovery.

## Why there is no single precondition

The six losses have six different causes: a credit crisis (2008), a sovereign downgrade and
euro stress (2011), a China devaluation and commodity bust (2015), an oil and rate scare
(2016), a Q4 tightening tantrum (2018), and an inflation shock that repriced **stocks and
bonds together** (2022).

2022 is the important one. ET-02 is a long-only rotation across equities, gold and long
Treasuries, so its diversification depends on stock/bond correlation being negative. In 2022
that correlation flipped positive and there was nowhere to hide inside the universe — a timing
gate cannot fix a *correlation-regime* failure, which is why 2022 is 4× the size of any other
loss and why the H-285/SPY-200d gate (already rejected in H-290) caught none of it.

The one thing all six share is being long equity beta during an equity drawdown. That is not a
precondition, it is the strategy's exposure — and it was already tested as a gate in H-290 and
failed to pay for itself.

## Honest limits

- **Descriptive, not a hypothesis test.** Six events, twelve candidates: any apparent pattern
  is more likely selection than signal, which is exactly why the decision rule here is the cost
  of false positives rather than their absence.
- Start-of-year state is coarse. An intra-year detector (react to the first 5% drawdown rather
  than the state on 31 December) is a different, untested question — and would need its own
  pre-registration before being scored.
- Year-level skipping is a blunt instrument; a conditional gate that exits and re-enters within
  the year is the more realistic version of the same idea, and H-290 already showed the
  post-hoc version of that loses.

PAPER ONLY. No orders, no capital.
