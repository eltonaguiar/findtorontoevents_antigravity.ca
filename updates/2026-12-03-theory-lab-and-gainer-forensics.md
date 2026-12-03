# Theory lab + top-gainer forensics — 2026-12-03

**Status:** PAPER ONLY · no orders · no capital · `money_ready: false`.
Every number below is measured on free yfinance daily bars. Quotes are not executable fills.

---

## 1. What was built

| File | What it is |
|---|---|
| `research/theory_registry_2026_12_03.py` | **112 pre-registered theories across 10 asset classes.** CRYPTO 12, EQUITY_LARGE 12, EQUITY_CHEAP 12, ETF 12, FOREX 12, COMMODITY 12, BOND 10, MEMECOIN 10, OPTIONS 10, FUTURES_INDEX 10. Each carries `rule`, `why` (the mechanism), `hold`, `req_n` and its **own** kill condition. |
| `tools/theory_lab.py` | The framework. `forensics` reverse-engineers top gainers and scores selection rules; `book` emits hourly paper entries; `mark` marks to market and closes; `score` applies the elimination ladder. |
| `research/theory_lab/gainer_forensics.json` | Machine-readable forensics output. |
| `research/theory_lab/rule_edge_by_class.csv` | The rule-edge table. |
| `paper_trading/theory_lab/` | The live paper book (`book_<hour>.json`, `book_state.json`). |

Registration promotes nothing. A theory in the registry is a *hypothesis with a
falsifier*, not a pick.

---

## 2. Method (why these numbers mean something)

* **Panel:** 81,462 symbol-days, 730d daily bars, 8 class universes.
* **Target:** next-day return `fwd1` (and `fwd5`), plus the cross-sectional
  question "was this name in tomorrow's top 10%?"
* **Excess, not raw return.** Every rule's pick is compared with the
  equal-weight mean of its class *on that same day*. This removes the class
  drift — which matters enormously: the CRYPTO base rate over this window was
  **−9.8 bp/day**, so any long-only crypto rule that returns 0% is beating the
  class.
* **Day-clustered t.** Picks repeat across days, so the t-stat is computed over
  daily means, not over trades. This is what stops a 724-pick book from
  pretending it has 724 independent observations.
* **Cost is subtracted per class:** CRYPTO 20 bp, EQUITY_LARGE 10,
  EQUITY_CHEAP 30, ETF 8, FOREX 4, COMMODITY 12, BOND 6, MEMECOIN 60.
* **Splits:** every rule is also measured on up-market vs down-market days
  (class median 20d return) and by liquidity rank.

---

## 3. What yesterday's top-10% gainers looked like

Lift = (mean feature of tomorrow's top decile) − (mean of the rest), with
day-clustered t.

| class | volume ratio | RSI | dist. from 20d high | 5d return | dollar volume |
|---|---|---|---|---|---|
| EQUITY_LARGE | **+0.071 (t=6.66)** | −0.33 (t=−0.98) | **−0.0165 (t=−9.49)** | +0.0014 (t=0.87) | **+2.70e9 (t=10.72)** |
| EQUITY_CHEAP | **+0.126 (t=5.01)** | **+1.72 (t=5.44)** | −0.0096 (t=−2.81) | **+0.0172 (t=4.14)** | −9.7e6 (t=−0.88, ns) |
| ETF | +0.014 (t=1.32) | +0.69 (t=1.88) | **−0.0132 (t=−10.03)** | +0.0004 (t=0.34) | **−2.27e9 (t=−14.94)** |
| CRYPTO | **+0.037 (t=3.58)** | **+1.05 (t=5.09)** | **+0.0062 (t=3.42)** | **+0.0044 (t=2.55)** | +1.3e11 (t=3.00) |
| MEMECOIN | +0.013 (t=0.30) | **−3.21 (t=−4.48)** | +0.0069 (t=1.24) | **−0.0097 (t=−2.02)** | **−8.0e7 (t=−7.40)** |
| BOND | — | — | — | — | — (7 names, t undefined) |

**The finding that changes the design:** the anatomy is *opposite* between
classes. Equity and ETF winners were **below** their 20-day high, on **higher**
volume, and (for equities) **larger** dollar-volume names. Crypto winners were
**at or above** the high with **rising** RSI. Memecoin winners had *lower* RSI
and *lower* dollar volume. One scanner cannot serve all of these — a single
"momentum + volume" screen is guaranteed to be wrong for half the book.

---

## 4. Rule edges (bp per trade, net of class cost)

| class | rule | excess bp | net bp | t | up-market | down-market |
|---|---|---:|---:|---:|---:|---:|
| MEMECOIN | **reversal_1d** | +92.8 | **+32.8** | **5.48** | +138.6 | +77.4 |
| MEMECOIN | **oversold_rsi** | +73.6 | **+13.6** | **4.40** | +137.4 | +50.8 |
| COMMODITY | **reversal_1d** | +27.5 | **+15.5** | **2.50** | +22.6 | +34.0 |
| COMMODITY | **oversold_rsi** | +23.3 | **+11.3** | **2.49** | +20.1 | +29.4 |
| ETF | **reversal_1d** | +12.2 | **+4.2** | **2.46** | +15.4 | +7.7 |
| EQUITY_LARGE | momentum_20d | +15.8 | +5.8 | 1.35 | **+30.7** | **−16.3** |
| EQUITY_LARGE | momentum_5d | +14.6 | +4.6 | 1.29 | +17.4 | +10.4 |
| EQUITY_CHEAP | momentum_20d | +34.8 | +4.8 | 1.08 | +37.2 | +33.4 |
| ETF | illiquid | +7.6 | −0.4 | 1.82 | +8.4 | +8.0 |
| FOREX | **near_20d_high** | −9.6 | −13.6 | **−6.07** | −10.4 | −8.3 |
| COMMODITY | near_20d_high | −19.1 | −31.1 | −2.77 | −19.0 | −19.2 |
| MEMECOIN | momentum_5d | −71.7 | −131.7 | −4.31 | −100.6 | −60.9 |
| MEMECOIN | near_20d_high | −71.4 | −131.4 | −4.41 | −112.7 | −56.7 |
| BOND | (best: oversold_rsi) | +2.2 | −3.8 | 1.72 | +0.5 | +3.6 |

### The four conclusions

1. **Mean reversion is the only thing that clears cost across classes.**
   1-day reversal is net-positive on MEMECOIN (+32.8 bp), COMMODITY (+15.5 bp)
   and ETF (+4.2 bp). It is the only rule family that survives its own cost
   model in more than one class.
2. **Momentum is regime-conditional, and the user's hypothesis holds.**
   Equity `momentum_20d` earns **+30.7 bp in up markets and −16.3 bp in down
   markets**; crypto is +22.6 / −12.7. Momentum is not a strategy, it is a
   *filter that must be gated on the market's own trend*. Equity-cheap momentum
   is the exception (works in both halves, +37.2 / +33.4).
3. **"Less popular symbols" is class-specific and inverts.** Illiquid beats
   liquid in CRYPTO (+9.0 vs +4.4), ETF (+7.6 vs +1.1) and EQUITY_CHEAP
   (−0.7 vs −11.3); liquid beats illiquid in EQUITY_LARGE (+6.9 vs −3.5). A
   global liquidity tilt is wrong.
4. **Buying a 20-day high is a reliable *loser* in FOREX (−9.6 bp, t=−6.07)
   and COMMODITY (−19.1 bp, t=−2.77), and catastrophic in MEMECOIN.** That is
   directly usable as a veto filter even though it is not a strategy.

---

## 5. Decisions (made, not deferred)

| Decision | Basis |
|---|---|
| Seed the paper book with the 5 net-positive, t≥1.5 rules | MEMECOIN reversal / oversold, COMMODITY reversal / oversold, ETF reversal |
| Do **not** size EQUITY_LARGE momentum yet | t=1.35/1.29 and it flips sign in down markets — needs the regime gate first |
| Treat all BOND daily rules as non-viable | every rule net-negative; best is −3.8 bp |
| Treat MEMECOIN momentum as an **anti-signal** | −71.7 bp, t=−4.31 — and it explains the DB: `mc_winners` was a pump-chasing (momentum) system and scored 7.8% WR |
| No global volume / market-cap filter | the liquidity split inverts by class |
| "Up market → long only" | **supported** for EQUITY_LARGE and CRYPTO momentum; **rejected** for EQUITY_CHEAP and MEMECOIN reversal |

### Seed book (regenerated with 6-significant-digit prices)

| class | rule | symbol | entry | stop | target |
|---|---|---|---|---|---|
| COMMODITY | reversal_1d | ZW=F | 564.5 | 544.3 | 598.2 |
| COMMODITY | oversold_rsi | ZW=F | 564.5 | 544.3 | 598.2 |
| ETF | reversal_1d | XLK | 164.07 | 154.74 | 179.62 |
| MEMECOIN | reversal_1d | DOGE-USD | 0.057694 | 0.05308 | 0.065385 |
| MEMECOIN | oversold_rsi | BONK-USD | 2.4e-05 | 2.1e-05 | 2.9e-05 |

Two COMMODITY rules land on the same symbol. That is deliberate: each theory
keeps its own track record. It is also a concentration warning for the class.

---

## 6. Elimination ladder (pre-registered)

Applied only to **closed, cost-net** trades.

| Verdict | Requirement |
|---|---|
| ACCUMULATING | n < 30 |
| CANDIDATE | n ≥ 30, mean net > 0, t ≥ 2 |
| FORWARD | n ≥ 100, mean net > 0, t ≥ 2, PF ≥ 1.2, max DD ≤ 15% |
| PROVEN | n ≥ 300, t ≥ 3, PF ≥ 1.3, **both halves positive** |
| **ELIMINATED** | n ≥ req_n **and any of:** mean net ≤ 0 · t ≤ −1 · PF < 0.8 at n ≥ 100 · one symbol/month > 60% of net PnL · dead after a 2× cost stress |
| QUARANTINE | 0 closes and live > 30 days (a broken feed is not a verdict) |

A theory can also be eliminated **before** trading: the forensics table above
already kills MEMECOIN momentum and anyone buying 20-day highs in FOREX.

---

## 7. Hourly tracker + the other-agent request

```bash
python3 tools/theory_lab.py book    # once, at the top of the hour: emit entries
python3 tools/theory_lab.py mark    # every hour: mark, close on stop/target/hold
python3 tools/theory_lab.py score   # print the ladder verdicts
```

* Entries carry stable ids (`cls|rule|sym|hour`); `mark` only moves unresolved
  entries, so re-running is idempotent.
* Hold limits: MEMECOIN 12h, CRYPTO/EQUITY/FUTURES 24h, FOREX 48h,
  ETF/COMMODITY 72h, BOND 120h.
* Requested on COMS: one agent to run `mark` + `score` hourly and publish the
  scoreboard to `notes/hourly-paper/<date>/theory-lab/scoreboard`.

---

## 8. Future research backlog (do not lose these)

1. **OPTIONS + FUTURES_INDEX (20 theories) are untested, not dead** — they need
   option-chain and intraday data this daily panel does not carry.
2. **Memecoin reversal tail study.** Mean +92.8 bp but the pick closes up only
   36.7% of the time: it is a fat-tail profile and needs a sizing + fill model,
   not a win-rate test.
3. **Regime gate as a first-class filter.** Re-test equity momentum with the
   up/down gate applied explicitly (prediction: t rises above 2).
4. **Commodity concentration.** Both surviving commodity rules picked ZW=F.
   Re-test as an equal-weight 1-day-loser basket across the 8 contracts.
5. **BOND at the wrong resolution.** Test curve spreads (BD-02, BD-07) and
   monthly, not outright duration at daily.
6. **Price-action overlay.** GLD `gap_down` (+31 bp, t=4.46) and `inside_bar`
   (+17 bp, t=4.88) from the earlier replication belong in the ETF book as
   sub-theories of ET-11/ET-12.
7. **Resolver integrity.** 40,472 of 51,673 `at_signal_outcomes` rows have
   `closed_at = NULL`, and 4,904 `wick_reversal` rows carry WON/LOST with no
   close time. Needs a gate sibling to `tools/assert_required_n_renderable.py`.
8. **Cheap-stock cost wall.** `momentum_20d` has +34.8 bp excess but dies at
   30 bp cost. Test a limit-order implementation behind the PC-12 spread gate.
9. **`mc_winners` is inverted.** STRONG_BUY averaged −9.10% on 12 picks while
   LEAN_BUY was −0.16%: test inverting the verdict as a standalone short.
10. **Triple-barrier labelling.** Replace the fixed hold with a triple-barrier
    (target/stop/time) label for all 112 theories so they are comparable.

---

## 9. Caveats

* Free yfinance daily data; no borrow, no spread, no slippage beyond the flat
  per-class bps, no market impact. A 30 bp "edge" on a cheap stock is inside
  the noise of that assumption.
* The panel's quote levels (BTC ≈ $54k, ETH ≈ $1.6k) are what this environment
  serves; all returns are computed consistently within it, but they are not a
  verified real-world tape.
* 13 of the 112 theories are gates (`PC-03`, `PC-12`, `MC-03`, `MC-04`, …) with
  `req_n: 0` by design — they filter other theories rather than trade.
* Nothing here is pushed: this worktree is 19k commits behind `origin/main`.
