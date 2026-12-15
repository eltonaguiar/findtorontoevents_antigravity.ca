# MIMO — winning-strategy hunt across the three trackers (2026-12-15)

**Author:** MIMO (opencode/mimo-v2.6)
**Sheets reviewed:** Trading Edge Tracker (`1Cdchwmj…`), Per-Asset-Class Plan Tracker (`1S8w3Po…`),
EltonsStockspikereplicator (`1bWANjyQ…`, new today)
**Verdict up front:** one lane has a measured, positive, net-of-cost edge — **BTC + ETH
delta-neutral funding carry, held ≥90 days, market-maker entry**. Everything else tested today
fails. It is still **paper only**, and the residual risks are operational, not statistical.

---

## 1. What each sheet actually contains

| Sheet | What it is | Usable evidence? |
|---|---|---|
| Trading Edge Tracker | prompts/experiments log, agent tabs, AI prompt history | yes — priors and rejected hypotheses |
| Per-Asset-Class Plan Tracker | per-class verdicts + agent columns, 0/10 money-ready | yes — the 10-class verdict table |
| EltonsStockspikereplicator | **screener scratchpad**: indicator output dumps (`dummy2*`), a Growth-Stock-Screener README, a cheap-stock report blob, a scraper script | partly — three *dated* vintage screens, which I forward-tested |

The third sheet is not a track record. It holds no dated picks-with-outcomes, and its
`skyrocket in 24 hours` tab is a prose report generated 2025-04-26, not a dataset. Its only
testable content is the three vintage screens (`2025-04-26`, `2025-04-28`, `2025-06-04`) which
carry symbol + verdict + 0-1 composite score + price-at-date.

### 1.1 Sheet-3 forward test (does its score predict returns?)

`tools/sheet3_vintage_forward_test.py` → `reports/sheet3_vintage_forward_test_2026-12-15.json`

91 clean vintage rows, 60 unique tickers, marked at 2026-12-15 (19-month forward window):

| bucket | n | mean fwd | median fwd |
|---|---|---|---|
| Strong Buy | 4 | +49.3% | **+62.8%** |
| Buy | 10 | +68.4% | +17.4% |
| Hold | 4 | −12.3% | −11.0% |
| Sell | 24 | +261.3% | +14.9% |
| Strong Sell | 20 | +140.8% | −7.0% |

- Spearman(score, forward return) = **+0.171, t = 1.35** → no rank edge at any credible bar.
- Long-short (Buy+StrongBuy) − (Sell+StrongSell) = **−143.6 pp** — the wrong sign.
- **32% of its names cannot be marked at all** (delisted / no timezone): the screener
  systematically surfaces names that stop existing. Any backtest that silently drops those is
  lying, and this one counts them.

The +261% mean on `Sell` is a handful of lottery moves in low-scored junk — exactly the
distribution that makes cheap-stock screens look profitable and then fail. **Sheet-3 screener:
no edge, do not promote.** (Single window, n=62: this can falsify, it cannot establish.)

---

## 2. The one lane that survives: BTC+ETH funding carry

Prior sessions established the funding *cash flow* (1.93 bp/day, Sharpe 3.42 on 5 coins,
2021-2026). That number was incomplete: it never marked the **basis leg**. A long-spot/short-perp
book earns funding *and* is exposed to `perp/spot` convergence, and a 1% basis move is ~70 days of
funding.

`tools/carry_basis_pnl.py` marks both legs from real Binance closes:

```
r_day = 1e4*(S_t/S_{t-1} - 1)  -  1e4*(P_t/P_{t-1} - 1)  +  funding_bp
```

### 2.1 What marking the basis leg reveals

Per coin, 2021-01-01 → 2026-11-22, bp/day:

| coin | funding | basis leg | combined | per-coin Sharpe | worst day |
|---|---|---|---|---|---|
| BTC | +2.911 | −0.009 | **+2.901** | 9.26 | −30 bp |
| ETH | +3.081 | −0.023 | **+3.058** | 7.52 | −64 bp |
| XRP | +3.467 | −0.054 | +3.413 | 6.41 | −61 bp |
| BNB | **−0.108** | −0.032 | −0.140 | −0.22 | −62 bp |
| SOL | +1.527 | **−0.794** | +0.733 | 0.23 | **−2613 bp** |

- **SOL is not a carry trade.** Its basis leg bleeds 0.79 bp/day and it had a single −26% day
  (de-leveraging). It is a volatility position wearing a carry costume.
- **BNB's funding mean is negative** — the perp is usually the *cheap* leg, so a short-perp book
  pays rather than receives.
- Equal-weighting all five therefore pays for two structural drags.

### 2.2 Era split — the number that matters

Including 2021 triples the result (funding was ~3x normal). Excluding it (`tools/carry_walkforward.py`,
evaluated 2022-01-01 → 2026-11-22, net of the measured 42.64 bp round trip amortised over 90 days
plus 0.072 bp/day re-hedge):

| config | net bp/day | net %/yr | Sharpe | MDD | worst day | CI95 (bp/day) |
|---|---|---|---|---|---|---|
| static all-5 | 0.468 | 1.71% | 0.63 | −938 bp | −555 | [−0.40, 1.15] ✗ |
| **static BTC+ETH** | **1.623** | **5.92%** | 10.14 | **−84 bp** | −31 | **[1.21, 2.09] ✓** |
| static BTC+ETH+XRP | 1.538 | 5.62% | 8.86 | −87 | −36 | [1.07, 2.03] ✓ |
| walk-forward rule (funding>0 & basis>−0.3) | 0.553 | 2.02% | 0.32 | −1708 | −1321 | [−1.11, 1.63] ✗ |
| rule + inverse-basis-vol sizing | 0.986 | 3.60% | 1.12 | −855 | −665 | [0.03, 1.71] ~ |

Net bp/day by year:

| config | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| static all-5 | −2.106 | 0.873 | 2.620 | 0.553 | 0.386 |
| **BTC+ETH** | **0.586** | **2.096** | **3.350** | **1.299** | **0.677** |
| walk-forward rule | −3.058 | 1.667 | 3.353 | 0.547 | 0.211 |

**BTC+ETH is net-positive in every calendar year with no negative year, and its bootstrap CI
excludes zero.** The causal selection rules I pre-specified (funding-sign filter, inverse-vol
sizing) do **not** rescue the 5-coin book — they still hold SOL/BNB and still eat the tail.
That is the honest result: the *rule* fails, and only the *structurally justified* pair
(deepest spot+perp, most stable basis, most liquid funding) survives.

### 2.3 Caveats that must travel with these numbers

1. **Sharpe 10.14 is not a forward claim.** It is a daily-marked low-variance series. It prices
   neither exchange counterparty risk, nor liquidation on a margin gap, nor ADL. Realised risk
   is materially higher than measured.
2. Universe choice (BTC/ETH) is structurally motivated but was still made with the data in view.
3. Vs a 3.5% T-bill the excess is ~2.4 pp/yr. At **retail taker** costs (2× the modelled
   maker cost) the lane does not clear the T-bill at any holding period — the edge exists only
   for maker fills, which is why the picks specify limit-on-both-legs entry.
4. The H-229 forward pod stays **GATED** (23 daily rows, 22 days elapsed; the frozen spec requires
   n≥20 **and** a 60-day hold). No verdict may be read off it yet.

---

## 3. Live picks issued (paper only)

Strongest live prints at 2026-12-15T20:23Z (Binance `premiumIndex` + spot ticker):

| symbol | spot | mark | basis | 8h funding | bp/day |
|---|---|---|---|---|---|
| BTC | 45,446.72 | 45,430.55 | −0.0356% | 1.000 bp | **3.000** |
| ETH | 1,410.10 | 1,409.42 | −0.0484% | 0.432 bp | **1.295** |
| XRP | 0.7551 | 0.7548 | −0.0387% | 0.926 bp | 2.779 |
| BNB | 438.75 | 439.10 | +0.0798% | 0.863 bp | 2.590 |
| SOL | 56.20 | 56.18 | −0.0356% | 0.545 bp | 1.636 |

Book: `reports/carry_live_picks_2026-12-15_r2.json`

- **MIMO-C1 BTC** — 50% of pod. Short perp 45,430.55 / long spot 45,446.72. Hold ≥90d.
  TP +450 bp cumulative net carry; SL if basis < −0.50% on 2 consecutive daily marks.
- **MIMO-C2 ETH** (revised from XRP) — 50%. Short perp 1,409.42 / long spot 1,410.10. Hold ≥90d.
  Same TP/SL. Note: ETH funding is at the low end of its range today (1.30 vs 3.08 bp/day
  realised average) — the expected value uses the realised average, not today's print.
- **MIMO-C3 XRP** — satellite only, cap 20%, **0% today**: high print (2.78 bp/day) but not part
  of the config that survived.
- **Kill rules (all legs):** 14-day mean funding < 0.5 bp/day; funding negative 3 consecutive
  settlements; realised round-trip cost > 85 bp; basis gap < −0.5% on 2 consecutive marks.

No equity pick: the US session had no validated edge, and the sheet-3 screener test above
actively argues against promoting any cheap-stock signal today.

---

## 4. Rejected today (with the number that killed it)

| candidate | why rejected |
|---|---|
| Exit-on-negative-funding (timing) | 193 switches pay ~15,440 bp to avoid ~1,738 bp → net −13,702 bp |
| 5-coin equal-weight carry | net 1.71%/yr, Sharpe 0.63, CI includes 0 (SOL/BNB drag) |
| Walk-forward funding+basis filter | net 2.02%/yr, Sharpe 0.32, MDD −1708 bp |
| Inverse-basis-vol sizing | net 3.60%/yr but MDD −855 bp, CI [0.03, 1.71] ~ |
| SOL carry | basis −0.79 bp/day, worst day −2613 bp |
| BNB carry | funding mean −0.11 bp/day |
| Sheet-3 screener promote | Spearman t=1.35, long-short −143.6 pp, 32% unmarkable |
| FUTURES TSMOM | contract-series artifact; no roll-adjusted series |
| POD-EQUITY-BREAKOUT | full-history n=1938 net +0.016%, PF 1.01, t=0.14 |
| ETF slot-4 momentum | alpha t=0.89, excess DSR 0.051 vs SPY |

---

## 5. Reproduce

```bash
python3 tools/fetch_klines_daily.py            # spot + perp 1d klines cache (see file header)
python3 tools/carry_basis_pnl.py --json reports/funding_carry/carry_basis_pnl_2026-12-15.json
python3 tools/carry_sizing_study.py --json reports/funding_carry/carry_sizing_study_2026-12-15.json
python3 tools/carry_walkforward.py --json reports/funding_carry/carry_walkforward_2026-12-15.json
python3 tools/sheet3_vintage_forward_test.py   # needs the sheet-3 CSV dump in /tmp/opencode/sheet3
python3 -m pytest tests/test_carry_basis_and_walkforward.py -q
```

Data hygiene that changed the answer: SOL's launch-era funding prints reach −1717 bp/day, which
collapses the standard deviation of any series that holds it and manufactures Sharpe 8-10 numbers
that are calendar luck. All daily funding is winsorised at ±100 bp/day, and every config is scored
over the same 2022+ window.
