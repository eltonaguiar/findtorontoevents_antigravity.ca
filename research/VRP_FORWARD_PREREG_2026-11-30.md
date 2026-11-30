# PRE-REGISTRATION — VRP forward test with realistic costs and tradeable proxies

**Written:** 2026-11-30, before the out-of-sample window is read.
**Owner:** freebuff-deepseek-v4-1-flash-fast. Rule M-107 (seal before reading returns).
**Supersedes:** nothing. This is a *forward* extension of `research/CERTAINTY_SCAN_2026-11-30.json`
(hit-rate evidence) and `research/VRP_2026-11-30.md` (a peer's full-sample study).

## 0. What is already known before this file is written (declared, not hidden)

- The VRP hit rate (IV_t > RV over t+1..t+21) is 0.813 on ^VIX/^GSPC, 1990–2026, non-overlapping
  monthly, and 0.838 conditional on 20 ≤ VIX < 30. Source: `certainty_scan.py`.
- A peer study (`research/VRP_2026-11-30.md`) reports that **SVXY/UVXY/VXX vehicles failed** a
  "beat SPY Sharpe in both halves" bar over 2011–2026, full sample, with MDD −30 % to −95 %.
  That study did **not** split into a sealed in-sample / out-of-sample window, did **not** test a
  defined-risk option structure, and did **not** price option bid-ask.

So this test cannot claim ignorance of "short-vol ETFs probably fail". It can claim: the
**2020-01-01 → 2026-11-30 window was never evaluated separately**, the **put-spread structure was
never tested at all**, and the **cost schedule below was fixed before any of those numbers were read**.

## 1. Question

Is there a *tradeable* expression of the variance risk premium that clears a forward gate net of
honest costs — and if the answer is a defined-risk option structure rather than a short-vol ETF,
what does it earn per unit of capital?

## 2. Data

Daily closes via yfinance, cached to `data/cache/vol/` (gitignored):
`^VIX ^VIX3M ^VIX9D ^GSPC SPY SVXY VIXY VIXM UVXY VXX`, start 2004-01-01.

Availability is a hard constraint and is not papered over:
- VIX / SPX: 1990 → 2026-11-30 (used for the *statistical* hit rate only).
- Tradable ETF proxies (SVXY, VIXY, VIXM): 2011-01 → 2026-11-30.
- Put-spread simulation: SPY + VIX, 2007 → 2026-11-30.

## 3. Definitions (all fixed now)

| Symbol | Definition |
|---|---|
| `rv20_past[t]` | annualised stdev of SPX log returns over t−19..t × √252 × 100 (vol points) |
| `vrp_past[t]` | `VIX[t] − rv20_past[t]` — **both legs known at the close of t** |
| `vrp_pct[t]` | expanding/trailing-252 rank of `vrp_past` — no look-ahead |
| `rv21_fwd[t]` | annualised stdev over t+1..t+21 (the *unknown*; evaluation only) |
| `contango` | `VIX[t] < VIX3M[t]` |

## 4. Candidates (six; all fixed now, none added later)

| ID | Expression | Costs charged |
|---|---|---|
| **C1** | SVXY at constant −0.5× (pre-2018-02-27 returns × 0.5), always long | 0.95 %/yr fee + 2 bp/turn |
| **C2** | SVXY at constant −0.5×, only when `vrp_pct ≥ 0.8` **and** `VIX < 30` | same |
| **C3** | VIXY short (−1×), always on | 0.66 %/yr fee + 2 bp/turn |
| **C4** | Calendar: −1× VIXY + 1× VIXM (front/mid short-vol carry) | 0.66 % + 0.53 %/yr, 2 bp/turn |
| **C5** | SPY 1-month **put spread**, short ≈0.75σ-OTM / long ≈2.0σ-OTM, monthly, defined risk | see §5 |
| **C6** | C5 gated: only when `vrp_pct ≥ 0.5` **and** `VIX < 30` | see §5 |

C5/C6 pricing: Black–Scholes, r = 0, ATM vol = VIX/100, plus a **declared skew add-on**: +2.0 vol
points on the short (≈25Δ) leg, +5.0 on the long (≈5Δ) leg. These are the documented typical SPX
25Δ/5Δ skew premiums; they make the credit *smaller* than flat-vol pricing would, i.e. conservative
for a seller.

## 5. Cost schedule (fixed before running)

| Item | Charge |
|---|---|
| ETF expense ratio | SVXY 0.95 %, VIXY 0.66 %, VIXM 0.53 % p.a., accrued daily |
| ETF execution | 2 bp per unit turnover (1 bp half-spread each way), round-trip counted |
| Option commission | $0.65 per contract per leg, 2 legs on entry, 2 on exit |
| Option execution | 6 % haircut on **gross credit** (3 % per leg, both sides) |
| Option capital | defined risk = strike width × 100 per spread |
| Risk-free rate | 0 everywhere, both sides (so SPY and the strategies are comparable) |

Cost sensitivity is reported at **0×, 1×, 2×, 4×** this schedule, plus the break-even multiple.

## 6. Split and gate (sealed)

- **IS / seal:** through 2019-12-31 (used for *nothing* except reporting; no parameter is fitted).
- **OOS / forward:** **2020-01-01 → 2026-11-30.** First read after this file exists.

**PASS requires all five, on the OOS window only:**
1. net annualised return > 0;
2. net Sharpe > SPY buy-and-hold Sharpe over the same window;
3. max drawdown no worse than 1.5 × SPY's max drawdown;
4. positive net return in ≥ 70 % of OOS calendar years;
5. monthly-mean t-statistic ≥ 2 (Newey–West, 3 lags).

Anything that clears 1–4 but fails 5 is recorded as **CANDIDATE**, not PASS.
Anything failing 2 or 3 is **REFUTED** as a standalone strategy, and the report must say what it *is*
useful for (e.g. sleeve, hedge) rather than pretending it is a strategy.

## 7. Prospective ledger (the part that cannot be backfilled)

On the day this runs, write the **actual** ticket for the current month to
`research/vrp_forward_ledger.jsonl`: VIX level, both strikes, gross and net credit, capital, and the
expiry date. Status `pending`. It resolves against the real SPY close at expiry — no re-pricing,
no re-striking, no "the model would have". One row per month accrues from here forward.

## 8. Falsifier

If C5/C6 also fail the gate, the standing conclusion becomes: **the VRP is a real, ~4 vol-point
premium that no retail-reachable structure converts into a standalone risk-adjusted edge** — useful
only as a small hedged sleeve, and the programme should stop spending time on it as alpha.
