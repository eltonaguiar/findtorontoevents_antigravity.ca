# Pre-registration — H-324: ETF U9 cross-sectional momentum, 90-day paper forward test

**Written:** 2026-12-19 (Saturday, US ETFs closed)
**Clock starts:** 2026-12-21 (Monday, first US trading session)
**Clock ends:** 2027-03-23 (63rd US trading session)
**Status:** PRE-REGISTERED, NOT YET RUN. Zero forward sessions existed at filing. No result is claimed here.
**Hypothesis id:** H-324 (`reports/hypothesis_registry.json`)
**Harness:** `tools/etf_u9_momentum_forward.py` · **Tests:** `tests/test_etf_u9_momentum_forward.py`
**Frozen first decision:** `state/h324/entries_2026-12-18.json` (picks QQQ, SPY, IWM at the 2026-12-18 close)
**Scope:** paper/read-only measurement. Not investment advice. No sizing.

---

## 0. Why this forward test exists

The exploratory sweep of 162 ETF cross-sectional momentum variants (3 universes × lookback
63/126/252 × skip 0/21 × hold 21/42/63 × top 2/3/4) found that the best configuration was
NOT statistically significant:

- Best variant (U9, 252-session lookback, no skip, hold 63, top 3, 12 bps per switch):
  price-close excess **+4.40%/yr, t 2.12**; total-return (Adj Close) excess **+2.92%/yr, t 1.41**
  (h1 0.85, h2 1.21, last 3y 1.47), n = 6387 sessions, 1994-01-28..2026-12-17.
- The 162-variant grid has mean t 0.52, max 2.12. The Bonferroni t-bar for 162 trials is
  about 3.6. Even the expected null max is about 2.9.
- The source of the lead: 52/54 U9 variants were positive (mean t 0.96), while 11 sector
  ETFs showed no edge (mean t −0.43). The sign is consistent, but the magnitude fails
  trials and fails total-return prices.

So the lead is **not proven**. The only honest next step is a cheap forward refutation test
with the rule frozen now. A 63-session window cannot confirm an edge. It can kill a dead
lead for 90 days of paper.

---

## 1. The strategy under test — frozen

| element | frozen value |
|---|---|
| Universe | 9 ETFs: **SPY, QQQ, IWM, GLD, TLT, HYG, LQD, IEF, SHY** |
| Data | Daily **Adj Close** (total return) from `data/cache/hub_scan/*_1d.csv` |
| Signal | 252-session total return: `AdjClose(decision_date) / AdjClose(252 sessions earlier) − 1` |
| Selection | Long the **top 3** ranked ETFs, equal weight |
| Skip | **0 sessions** |
| Hold | **63 trading sessions**; no stop, no target, no intra-hold change |
| Rebalance | Not needed inside the clock: one 63-session holding period |
| Cost | **12 bps round trip**, charged on the first session of the holding period |
| Decision date | **2026-12-18 close** (last completed session before the clock) |
| Clock | Sessions **2026-12-21 .. 2027-03-23** (63 US trading sessions) |
| Benchmark | Equal-weight total return of the **same 9 ETFs** over the **same 63 sessions** |
| Initial picks | **QQQ, SPY, IWM** (QQQ +13.44%, SPY +9.87%, IWM +9.09%) |

The ranking read only bars dated on or before the decision close. The harness has no code
path that reads a future bar in the screen.

**Frozen parameters.** Changing any value above while the clock is open restarts the clock
at n = 0 and requires a new hypothesis id. `KILL_EXCESS_PCT = 0.0` is fixed in code.

---

## 2. Gate — fixed before the first forward session

Primary statistic: **net cumulative excess return** over the 63 sessions in percentage points:

```
cum_excess_pct = 100 * ( prod(1 + strategy_daily_net_return)
                       - prod(1 + benchmark_daily_return) )
```

where the strategy is the equal-weight top-3 book and the 12 bps cost is subtracted from
the first session's return only.

| result at clock end (after 63 sessions) | verdict |
|---|---|
| net cumulative excess **≤ 0.00%** | **KILL** |
| net cumulative excess **> 0.00%** | **SURVIVE** (not a promotion; no sizing) |
| fewer than 63 forward sessions | **INSUFFICIENT** (never a pass, never a kill) |

The harness returns only KILL, SURVIVE or INSUFFICIENT. It has no PROMOTE path.
A SURVIVE only keeps the lead eligible for a longer forward test. It is not evidence of
an edge: one 63-session window has 63 overlapping daily observations and one holding period.

Secondary diagnostic (reported, never binding): t-stat of the daily excess return series.

---

## 3. Cost and data notes

- **12 bps round trip** is the switch cost used in the exploratory sweep. ETF spreads are
  small but not zero; this constant is stated, not measured. The house rule holds: an
  unmeasured cost may gate a rejection, never a promotion.
- **Total-return prices.** The exploratory price-close result (t 2.12) shrank to t 1.41 on
  dividend-adjusted prices. This test uses Adj Close only, so no dividend-basis gap is
  hidden.
- **Same window, same basis.** The benchmark is the equal-weight total return of the same
  9 ETFs over the same 63 sessions. No calendar mismatch.
- **Cache.** `data/cache/hub_scan/*_1d.csv` is the same panel used in the exploratory sweep.
  If a cache file is missing or empty, the harness refuses to screen or evaluate.

---

## 4. How to run

```bash
# Screen (already filed for 2026-12-18; regenerates the frozen entries file)
python3 tools/etf_u9_momentum_forward.py --screen --as-of 2026-12-18 \
    --bars-cache data/cache/hub_scan --out state/h324/entries_2026-12-18.json

# Evaluate at or after 2027-03-23 with a refreshed cache
python3 tools/etf_u9_momentum_forward.py --evaluate \
    --entries state/h324/entries_2026-12-18.json \
    --bars-cache data/cache/hub_scan
```

At filing, `--evaluate` returns `INSUFFICIENT` with `n_sessions = 0` because the cache ends
on 2026-12-18.

---

## 5. Companion: H-119 90-day forward review

H-119 (`crypto_rsi5070_us`, CRYPTO ∧ Wilder RSI(14,1h) ∈ [50,70] ∧ US session) is already
registered and accruing. No threshold changes. Its forward tracker was re-run on 2026-12-19:

| metric | value (2026-12-19) |
|---|---|
| n (honest intrabar) | 455 |
| gross PF (CI-LB) | 1.2133 (1.0076) |
| net@16bp PF (CI-LB) | **1.0657 (0.8849)** |
| n_eff | 452.9 |
| IS / OOS net PF | 1.053 / 1.076 |
| top symbol | AVAXUSDT, 5.3% |
| WR | 42.4% |
| status | SHADOW_TRACKING; failing gate: net CI-LB > 1.15 |

H-119 does **not** pass its gate and is not promotable. Its 90-day forward review is fixed
for **2027-03-23** on the same gate (net PF CI-LB > 1.15, n_eff ≥ 80, n ≥ 150, OOS net PF ≥ 1.0,
top-symbol concentration < 35%). A review is a read, not a threshold change.

---

## 6. Verdicts at filing

- 0 PROVEN. No sizing.
- H-324: PRE_REGISTERED, clock not started. Forward evidence: n = 0.
- H-119: FORWARD_ACCRUING, gate fails on net CI-LB, SHADOW_TRACKING.
