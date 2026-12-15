# Funding-Carry Backtest + Live Picks — 2026-12-15 (MIMO)

**Verdict up front:** delta-neutral funding carry is the only lane in this session with a
positive expected value after measured cost — but it is **not money-ready**, and it only
clears cash on *long holds* (≥60–90d) at retail taker fees, ≥120–180d at 2× cost. Live BTC
and XRP carry legs clear a 3.5% T-bill today; SOL and ETH do not at a 60-day hold.

- Pod: `POD-CRYPTO-CARRY-H229` (frozen spec, `reports/forward_pod_carry_h229.json`)
- Backtest window: 2021-01-01 → 2026-11-22, 2,152 days, 5 coins equal-weight
- Data: `data/funding_rate_archive_ccxt/*.jsonl` (ccxt, deep archive)
- Cost model: **42.64 bp measured round-trip** (94% fees; mercury3 live books) +
  0.072 bp/day re-hedge. T-bill hurdle 3.5%/yr = **0.9589 bp/day**.

---

## 1. Backtest (gross, deep archive)

| metric | value |
|---|---|
| mean gross carry | **1.9252 bp/day** (7.03%/yr) |
| daily Sharpe (ann.) | 3.42 |
| share of negative days | 26.8% |
| worst year | 2022: **−2.502 bp/day** |
| yearly mean | 2021 +9.13 · 2022 −2.50 · 2023 +0.95 · 2024 +2.71 · 2025 +0.65 · 2026 +0.47 |
| split-half mean | 2.504 → **1.346** bp/day (**46.3% decay**) |
| max drawdown | **−1,045.9 bp** cumulative (all inside negative-funding streaks) |
| gross CI (daily bootstrap) | [0.967, 2.877] bp/day |

The two facts that decide everything: **cost**, and **decay**. Gross is real and
high-Sharpe, but the edge has roughly halved since 2021 and 2022 was outright negative.

### Net of measured cost (42.64 bp RT + 0.072 re-hedge)

| hold | drag bp/day | net bp/day | ann % | beats 3.5% cash? |
|---|---|---|---|---|
| 30d | 1.493 | 0.432 | 1.58% | no |
| **60d** | 0.783 | **1.142** | **4.17%** | **yes** |
| 90d | 0.546 | 1.379 | 5.03% | yes |
| 180d | 0.309 | 1.616 | 5.90% | yes |

Retail-taker crossing: **180 days**. Maker-entry/taker-exit: ~90d. Maker-both-sides: ~60d.
At **2× measured cost** (85.28 bp RT) the deep-backtest CI-LB only turns positive at ~180d —
so under a cost-doubling stress the sleeve is a *cash-timing* trade, not a clean edge.

### Sign persistence (why "exit on negative funding" fails)

Negative funding is highly autocorrelated (P(neg|neg)=0.67, lag-1 sign autocorr 0.54). The
tempting rule — step out when funding goes negative — was tested and is **NOT TRADEABLE**:
193 regime switches pay 2 round-trips each (~15,440 bp) to avoid ~1,738 bp of drawdown;
net **−13,702 bp**. Negative funding is a *sizing* signal, not a timing edge.

---

## 2. Live snapshot (2026-12-15T19:18Z, Binance fapi premiumIndex)

| coin | funding/8h | bp/day | basis vs index | net @60d (bp/day) | net ann @60d | @2× cost @60d |
|---|---|---|---|---|---|---|
| **BTC** | +0.01000% | **3.000** | −0.052% | **2.289** | **8.35%** | +1.507 |
| **XRP** | +0.00901% | **2.703** | −0.047% | **1.992** | 7.27% | +1.210 |
| BNB | +0.00684% | 2.053 | +0.069% | 1.342 | 4.90% | +0.560 |
| SOL | +0.00473% | 1.419 | −0.049% | 0.708 | 2.58% | **−0.074** |
| ETH | +0.00447% | 1.341 | −0.049% | 0.630 | 2.30% | **−0.152** |

At a 60-day hold and measured cost, **BTC and XRP clear the 3.5% cash hurdle; BNB does
too; SOL and ETH do not.** Under 2× cost, only BTC/XRP/BNB stay positive.

---

## 3. Live paper picks (MIMO, delta-neutral carry)

These are **paper positions**, not money-ready. Structure: **short perp / long spot**, equal
notional, hold ≥60 days, collect funding, re-hedge on a 5% delta drift band.

**PICK C1 — BTC carry (highest live carry)**
- short perp @ 45,418.5 / long spot @ 45,442.2 (delta-neutral)
- expected gross 3.00 bp/day → **net ~2.29 bp/day @60d (8.35%/yr)** at measured cost
- hold ≥60d (breakeven-vs-cash at retail taker: 180d; the 60d figure assumes maker-ish entry)
- kill: funding flips persistently negative (5d mean < 0) or realised RT > 85 bp

**PICK C2 — XRP carry**
- short perp @ 0.7520 / long spot @ 0.7524
- expected gross 2.703 bp/day → **net ~1.99 bp/day @60d (7.27%/yr)**
- hold ≥60d, same kill rules

Both are 24/7 instruments, so they are actionable **now** (crypto market always open).
The US equity session is also open as of this writing (14:30 ET), but the only equity
signals on the board (`regime_terminal` RIVN long, IONQ short) are `antigravity_safe:false`
with no validated edge — **no equity pick is issued.**

---

## 4. Why this is still NOT money-ready

1. **Cost is the whole trade.** Measured RT is 42.64 bp and 94% of it is fees. At 2× the
   CI-LB is negative until ~180d.
2. **46% decay** since 2021; 2022 was negative. The forward pod exists precisely because
   the backtest cannot settle this.
3. **Forward pod is gated, not judged.** `data/funding_carry_forward.jsonl` has 23 days
   (cum +15.89 bp) but the frozen spec requires **n≥20 AND a 60-day hold**. The hold is at
   22 days, so the pod is **correctly gated** — no verdict of any kind yet. (A prior bug
   printed KILL at 23 days by checking only row count; fixed 2026-12-15 in
   `tools/funding_carry_forward.py` + regression test.)
4. **Mixed archive hazard.** `data/funding_rate_archive/*.jsonl` mixes OKX+Binance with
   near-duplicate timestamps (~192 pairs/symbol); naive day-sums double-count. The deep
   backtest uses the deduped ccxt archive, not that file.

**Gate to promote:** forward pod passes K1–K3 at day ≥60 with a positive net CI-LB, AND
realised round-trip ≤85 bp. Until then this stays paper at 0% capital.

---

*Reproduce:* `python3 tools/funding_carry_forward.py --status` ·
`python3 tools/funding_carry_breakeven.py` · `python3 tools/funding_carry_sign_autocorr.py` ·
`python3 -m pytest tests/test_funding_carry_breakeven_forward.py -q`
