# Pre-registration — H-323: 3-day mean reversion on $500M+ US equity, net PF ≥ 1.05 or killed

**Written:** 2026-12-13 (Sunday, US cash equities closed)
**Clock starts:** 2026-12-14 09:30 ET (Monday open)
**Clock ends:** 2027-01-13
**Status:** PRE-REGISTERED, NOT YET RUN. No signal has been generated and no trade has been placed. No result is claimed anywhere in this document.
**Hypothesis id:** H-323 (`reports/hypothesis_registry.json`)
**Harness:** `tools/equity_mr3d_forward.py` (screen · fetch · verdict · diagnostics) · **Tests:** `tests/test_equity_mr3d_forward.py`
**Scope:** paper/read-only measurement. Not investment advice.

A pre-registration exists so the test cannot be redefined after the numbers are in. Every
threshold below is fixed **before** the first signal. If the result is disappointing, that is a
result to report, not a reason to move a rule.

---

## 0. Why a forward test, and why this one is worth the 30 days

The backtest half of this theory was caught by crosscheck before it ever ran:

- **Payoff deficit.** The strategy's gross payoff ratio is about **b = 0.63** (mean win / mean
  loss). A profit factor of 1.05 at b = 0.63 requires a **62.50% gross win rate** [SRC:
  tools/equity_mr3d_forward.py:diagnostics]. That is already above anything this programme has
  measured for short-horizon equity reversion — the nearest existing trial, **H-250**, measured
  a **53.85%** win rate over 26 closed rows with a DSR of **0.0332** and a net confidence
  interval of **[−2.28%, +6.09%]** that contains zero [SRC: reports/hypothesis_registry.json:H-250].
- **Friction.** 26 bp one-side means **52 bp round-trip**, and that cost does not merely subtract
  from the edge — it shrinks every winner and inflates every loser at the same time. At the
  card's own cost, the win rate needed to net PF 1.05 rises from **62.50% to 70.42%** [SRC:
  tools/equity_mr3d_forward.py:diagnostics]. The gap between 62.5% and 70.4% is the friction.

Both of those are arithmetic, not opinion, and both say the same thing: this variant is unlikely
to survive. **A forward test is still the right instrument**, for one reason a backtest cannot
match: **a forward test has no survivorship bias by construction.** The universe is whatever the
screen emits next Monday; nothing can drop a name that later delisted, because the name does not
exist in the sample until after the fact. That removes the single defect that blocks the HML
pre-registration (B1 in `docs/preregistration/HML_VALUE_TEST_2026-11-22.md`).

So the deliverable here is a **cheap, honest refutation test** — 30 days, one frozen rule, a
pre-committed kill. If it dies, we killed a dead idea for 30 days of paper. If it survives, we
have learned that 30 days is not enough to say so (see §6).

---

## 1. The strategy under test — frozen

| element | frozen value | rationale |
|---|---|---|
| Universe | US common stock, market cap ≥ **$500M** at the decision date | card; excludes microcap spreads |
| Price floor | close > **$5.00** | avoids penny illiquidity |
| Liquidity | 20-day average dollar volume ≥ **$20M** | a 3-day hold needs size; $20M/day is the spread proxy because quoted spread is UNMEASURED |
| Signal | `z = (close − VWAP50) / SD50(close − VWAP50)`; VWAP50 is the volume-weighted mean of close over 50 bars | daily bars only; intraday VWAP is unavailable, and this substitution is stated rather than hidden |
| Entry trigger | `z ≤ −2.5` **and** volume ≥ **1.5×** the 20-day average | card thresholds |
| Earnings blackout | no earnings within **10 days** after the decision date | card filter |
| Side | **LONG only** | see below |
| Entry price | **next session's open** after the decision close | no same-bar fill |
| Exit | close of the **3rd trading day** after entry | 3-day hold; no TP/SL overlay in the primary test |
| Hold windows | non-overlapping: the next decision date is the exit date | prevents counting one move as two |

**Why long-only.** The card's backtest contemplated a short leg (z > +2.5). Large-cap shorting
requires locate and borrow, and borrow cost is **UNMEASURED** in this repo. Charging zero for it
would flatter the short leg in exactly the way the HML pre-registration refuses to (blocker B3).
The short leg is therefore **excluded from the kill test**. It may be *reported* as a secondary
observation; it cannot rescue or doom the primary verdict.

**Decision-date convention.** A decision date is a completed session. Its `z` is computed from
bars up to and including that close, and the trade enters at the *next* session's open. The first
decision date is the last completed session before the open — **2026-12-11** — so the first
entries fill at the **2026-12-14** open.

---

## 2. Cost treatment — three constants, and which one binds

The repo does not have one equity cost; it has three, and they disagree by more than 5×:

| source | per side | round trip | status |
|---|---|---|---|
| `tools/measured_cost_recost.py` (`ASSUMED`) | 5.0 bp | **10 bp** | assumed, not measured |
| `tools/pod_equity_breakout_backtest.py` (`COST_BP_PRIMARY`) | 25.0 bp | **50 bp** | assumed, not measured |
| the theory card itself | 26 bp | **52 bp** | stated, not measured |

**EQUITY round-trip cost is UNMEASURED.** Per the programme's standing rule, an unmeasured cost
may gate a **rejection** but may never support a **promotion**.

That rule decides the design: **the kill is evaluated at the most optimistic constant, 10 bp
round-trip.** If the strategy cannot clear PF 1.05 while every trade is charged the cheapest
plausible round trip, then no cost assumption rescues it and the kill is unarguable. Evaluating
the kill at 52 bp would be too easy to dismiss ("you used a punitive cost"). Evaluating it at
10 bp removes that objection — and, as §4 shows, it still does not help the strategy.

Results are reported at all three constants. Only the 10 bp figure feeds the kill rule.

---

## 3. Universe and data integrity

- **Bars:** daily only. One row per symbol per session, ascending.
- **No look-ahead is enforced in code, not by discipline.** `screen()` slices the bar list to
  `date <= as_of` *before* any arithmetic. A future bar cannot enter the signal because there is
  no branch that reads one.
  **This is tested, and the test was verified by mutation:** removing the slice makes exactly one
  test fail and it is the look-ahead test [SRC: tests/test_equity_mr3d_forward.py].
  *Recorded because an earlier version of that test passed against a barrier-removed tool — the
  future bar was priced at $1.00 and the $5.00 floor dropped it before the barrier mattered. A
  green test that cannot fail is worse than no test.*
- **Market cap** is read at the decision date. It is knowable ex ante, so it is not a look-ahead.
- **Earnings dates** are consulted only forward from the decision date.
- **Dropped rows are counted, never imputed.** A symbol lacking 51 bars, a cap figure, or a
  price is skipped and tallied in the run log.

---

## 4. The payoff-deficit arithmetic (this is the reason the test will probably die)

`PF = p·b / (1 − p)`, so the win rate needed for a given payoff ratio is `p = PF / (PF + b)`.
Cost enters by shrinking the numerator and inflating the denominator:
`b' = (W − c) / (W/b + c)`, with `c` the round-trip cost as a fraction.

At the card's own shape (**b = 0.63**, mean win 2.50%):

| cost (round trip) | net payoff b' | win rate needed for net PF 1.05 |
|---|---:|---:|
| 0 bp (gross) | 0.6300 | **62.50%** |
| 10 bp (most optimistic) | 0.5899 | **64.03%** |
| 50 bp (pod constant) | 0.4476 | **70.11%** |
| 52 bp (card's own) | 0.4412 | **70.42%** |

Two things fall out:

1. **Even the friendliest cost assumption asks for a 64.03% win rate.** The nearest measured
   comparand in this repo is **53.85%** (H-250). The kill rule is therefore demanding roughly ten
   percentage points of win rate more than the family has ever demonstrated.
2. **Friction is not a haircut, it is a regime change.** Moving from 0 bp to the card's own 52 bp
   raises the bar by **7.9 percentage points** of win rate. That is the "friction eats 50–85% of
   mean-reversion alpha" claim, quantified as a shift in the required win rate rather than as a
   hand-wave.

`python3 tools/equity_mr3d_forward.py --diagnostics` recomputes every figure in this table, and
`tests/test_equity_mr3d_forward.py` pins them, so the doc cannot drift from the code.

---

## 5. Kill rule — fixed in advance

**The family is KILLED if net PF < 1.05 over the closed rows of the 30-day clock, measured at
10 bp round-trip cost.**

Specifics, all frozen:

- **n ≥ 70 closed trades is required to evaluate.** Below 70 the verdict is **INSUFFICIENT** —
  not a pass, not a kill. An empty or missing ledger is INSUFFICIENT, never a pass.
- **Boundary:** a net PF of exactly 1.05 **survives**; anything below 1.05 after float tolerance
  kills. Pinned by `test_kill_boundary_is_exactly_105`.
- **Pre-committed contingency:** if the verdict is INSUFFICIENT at the 30-day mark (fewer than 70
  closed trades), the clock extends **once** to **2027-02-12** under the identical rule. This is
  decided *now*, not at day 30, so the extension is not a post-hoc rescue. No further extension
  and no parameter change is authorised by this document.
- **A KILL is final for this parameter set.** Re-testing "3-day hold again, but with 2.0σ" is a
  new hypothesis with a new id and a new trials count — it does not inherit H-323's clock.

**Surviving the kill rule is NOT a promotion.** See §6 and §7. A survivor goes to a longer
observation window at best; it does not become `INVESTABLE` and it is not evidence of an edge.

---

## 6. What this clock can and cannot say — power, stated before the result

This is the section that stops "it survived 30 days" being misread as "it works".

**The clock can produce, at most:**

- **21 trading days** in the window (2026-12-14 → 2027-01-13, excluding 2026-12-25 and 2027-01-01),
- therefore **7 non-overlapping 3-day hold windows**,
- therefore about **70 trades at 10 names/window, 175 at 25, 350 at 50**.

**What is needed to establish an edge:**

- 80% power, one-sided α = 0.05, for a **40 bp** per-trade edge at 4.5% per-trade volatility
  requires on the order of **782 trades**; a **25 bp** edge requires about **2,000**.
- The clock's ceiling is ~350 trades, and those trades are **not independent** — they cluster in
  7 windows that share a market regime. The effective sample is closer to 7 than to 350.

**Therefore:**

| question | can this clock answer it? |
|---|---|
| Is the strategy clearly losing? | **Yes, reasonably** — a true PF near 0.95 (p ≈ 0.60) is killed with 64–82% probability at n = 70–350 |
| Is the strategy a marginal winner? | **No** — a true PF near 1.12 (p ≈ 0.64) is killed only 27–37% of the time, so survival means little |
| Is the strategy at PF ≥ 1.05 net? | **No** — the clock cannot confirm this at any plausible n |

**The honest summary:** H-323 is a **refutation instrument**. It can tell us the idea is dead. It
cannot tell us the idea is alive. Any downstream reader who treats a SURVIVE as a promotion is
misusing the test, and this sentence exists to make that misuse visible.

---

## 7. Trials accounting

H-323 is not the first short-horizon reversion attempt on EQUITY.

**The grouping is defined here, not read from the registry.** The registry has no single `family`
label shared by these rows — H-250's family is `vwap_cost_basis_reversion_forward`, H-291's is
`S1_mega_rsi30_20d`, H-050's is `contrarian` — so counting them as one family is an analyst
judgement made in this document, and it is stated as such rather than presented as a registry
fact. The five prior EQUITY reversion trials counted are:

| id | registry family | status |
|---|---|---|
| H-250 | `vwap_cost_basis_reversion_forward` | PRE_REGISTERED |
| H-BABY-EQUITY-TWO-BAR-RSI-001 | `two_bar_rsi_reversal` | PRE_REGISTERED |
| H-291 | `S1_mega_rsi30_20d` | PRE_REGISTERED |
| H-050 | `contrarian` | NOT_CONFIRMED |
| H-268 | `recency_candlestick_features` | REJECTED |

H-323 is therefore trial **6** on this grouping and must clear the registry's own trials-adjusted
bar [SRC: reports/hypothesis_registry.json]:

> `required_oos_sharpe(N) = 1.0 + 0.15·log2(N)` → at **N = 6**, the bar is **1.388**.

Two consequences:

1. The **kill** rule is unaffected — it is a refutation gate, and a stricter bar only makes
   refutation easier.
2. **Promotion is unreachable from this clock** twice over: once because 30 days cannot measure a
   Sharpe at all (§6), and once because even if it could, the bar is 1.388 and a 30-day sample
   cannot certify it. This is recorded so nobody later reads H-323's numbers against the
   untrials-adjusted 1.0 bar.

---

## 8. Execution plan — Monday open

1. **Sun 2026-12-13 (done):** freeze this document, freeze `tools/equity_mr3d_forward.py`, register
   H-323, land the branch. No prices read.
2. **Mon 2026-12-14, before 09:30 ET:** run the screen on the last completed session and write the
   append-only entry file, recording its SHA-256:

   ```
   python3 tools/equity_mr3d_forward.py --screen --as-of 2026-12-11 \
       --fetch --tickers data/universe/sp500_tickers.txt \
       --out state/h323/entries_2026-12-11.json
   ```

   `--fetch` pulls daily bars through yfinance; `--bars <json>` substitutes a stored file. The
   command refuses to overwrite an existing entry file, so Monday's universe cannot be replaced
   after the fact. This path was dry-run on 2026-12-13 against 8 real large caps: 8/8 fetched with
   a cap figure, 0 entries emitted, and the z-scores ranged −0.06 to −2.07 (none past −2.5, and the
   one name at −2.07 also failed the 1.5× volume gate) — i.e. the empty result was a genuine
   "no signal", not a dead code path.
3. **Mon 2026-12-14, 09:30 ET:** record each entry at the session open. No entry is taken if the
   open gaps more than **2%** above the decision close — a frozen slippage guard, because a gap
   through the level means the signal is stale. Gapped-out names are logged as skipped, not
   re-priced.
4. **Each subsequent session close:** write closed rows (entry px, exit px, side, dates) to the
   ledger in `forward_observations.v1` shape so the shared clock can read them.
5. **Last decision date 2027-01-07** → last entry 2027-01-08 → last exit at the 2027-01-12 close,
   which resolves inside the window.
6. **2027-01-13:** run `--verdict --ledger …`. Report KILL / SURVIVE / INSUFFICIENT verbatim,
   plus the same table at 50 bp and 52 bp for sensitivity.

The harness refuses to overwrite an existing entry file, so a re-run cannot silently replace
Monday's universe with a post-hoc one.

---

## 9. Open blockers and what would change the verdict

| id | blocker | effect |
|---|---|---|
| B1 | **EQUITY round-trip cost is UNMEASURED**; three constants span 10–52 bp | may **kill** (the binding constant is the cheapest) but never **promote**. A pass at 10 bp and a fail at 50 bp would be reported as ambiguous, not as a pass. |
| B2 | **Quoted spread is UNMEASURED**; dollar volume is a proxy | a name can pass the $20M filter and still carry a wide spread. Recorded, not corrected. |
| B3 | **Borrow cost is UNMEASURED** → short leg excluded | limits the test to long-only; the long-only long-run edge may be smaller than the long-short claim |
| B4 | **Daily bars only**; no intraday VWAP | the signal is a 50-day volume-weighted close proxy, not a true VWAP. Stated, not hidden. |

**What would change the verdict (and is therefore pre-committed):** nothing inside the 30 days.
A parameter change restarts the clock at n = 0 and requires a new id. The only authorised
flexibility is the single INSUFFICIENT extension in §5, decided today.

---

## 10. What this document does not do

- It does not claim a number. Every quantitative field is **UNKNOWN** until the clock closes.
- It does not import a win rate from the literature. The 53.85% comparand is this repo's own
  H-250 measurement, and it is cited as a **comparand**, not as an expectation for H-323.
- It does not promote anything. `verdict()` has no PROMOTE path, by construction.
- It does not change any tally row.

---

## Provenance

- **Model:** Hermes / deepseek-chat, running as kanban worker `default` on task `t_eb6bebad`.
- **Prompt / source:** kanban card `t_eb6bebad` + `C:\Users\zerou\diag\equity_theory_2026-12-13.json`.
- **Repo snapshot:** `origin/main` @ `a5a1d84c510d`.
- **Arithmetic source of record:** `tools/equity_mr3d_forward.py:diagnostics`, pinned by
  `tests/test_equity_mr3d_forward.py` (30 tests, verified by mutation).
- **Registration:** `reports/hypothesis_registry.json` entry `H-323` (append-only gate:
  234 ids before, 235 after, none removed).
- **Pre-registered:** 2026-12-13 22:30 UTC (17:30 EST). Nothing was measured before this timestamp.

---

# Appendix A — dossier-shape contract

Supplied from this document's own content so the standard tooling can diff it; it adds no claim
not already above.

## 1 Identity

Document: `docs/preregistration/EQUITY_MR3D_FORWARD_2026-12-14.md`. Family: `short_horizon_reversal`,
EQUITY. Status: PRE-REGISTERED, NOT YET RUN. Scope: paper measurement, not advice.

## 2 What the class is

A long-only 3-day mean-reversion book on large-cap US equities, entering at the next open after a
2.5σ close below the 50-day volume-weighted cost basis with volume confirmation.

## 3 Measured state

UNMEASURED. No signal generated; no trade placed; ledger empty at filing.

## 4 Contradictions

- EQUITY cost disagrees with itself by 5× inside this repo (5.0 bp vs 25.0 bp per side).
- The card's own cost (26 bp/side) is the harshest of the three, and its own payoff ratio (0.63)
  cannot clear PF 1.05 at that cost without a 70.42% win rate.

## 5 Data integrity

Daily bars only; look-ahead enforced in code and verified by mutation; dropped rows counted, never
imputed.

## 6 Cost reality

UNMEASURED for EQUITY. The kill is bound to the most optimistic constant so that no cost
assumption can be blamed for it.

## 7 What would change the verdict

Nothing inside 30 days. A parameter change restarts the clock and needs a new id.

## 8 Blunt answer

Expected outcome, recorded before running: **the strategy is killed at or near the 30-day mark**,
because the win rate required even at best-case cost (64.03%) exceeds the nearest measured
comparand (53.85%) by about ten percentage points. The interesting outcome is the opposite — a
survivor would be worth a longer, better-powered clock, and would still not be a promotion.
