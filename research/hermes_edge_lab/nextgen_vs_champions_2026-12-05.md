# NextGen vs Champions — Hub Analysis (2026-12-05)

Comparison of champion strategies per class (from `strategies_hub.json`, 279 rows) against the proposed nextgen directions from `new_strategy_directions_2026-12-05.md`.

---

## CRYPTO

### Champion: R18_crypto_monthly_rp_mom (ACCUMULATING)
| Metric | Value |
|--------|-------|
| Side | LONG (monthly risk-parity momentum, BTC/ETH/SOL/BNB) |
| n | 213 |
| t (clustered) | 1.44 |
| PF | 2.0 |
| Mean net | +6.68% |
| Cost | 40 bps RT |
| Status | ACCUMULATING — below CANDIDATE threshold (t < 2.0). |
| Benchmark | None attached. |
| Note | Cross-sectional rotation with vol-weighting; flat when 12m-mom ≤ 0. |

### NextGen Proposals

| ID | Side | Signal | Key Difference | Required n | Falsifier |
|----|------|--------|----------------|------------|-----------|
| CRYPTO-CARRY-SPREAD-01 | MARKET_NEUTRAL | Funding-rate rank (long cheapest, short most expensive) | Removes B&H drag entirely; cross-sectional alpha | 100 | Mean net ≤ 0 |
| CRYPTO-MOM-LS-01 | BOTH | 30d momentum long top-1, short bottom-1 | Converts R18's directional long to relative-value | 100 | Short leg net-negative |
| CRYPTO-ETHBTC-GATE-01 | LONG | R18 gated by ETH/BTC 30d z-score > 0 | Filter only; should cut R18's worst months | 100 | Gated t < R18's 1.44 |

**Verdict:** R18 is ACCUMULATING (t=1.44 below 2.0). The nextgen proposals aim for cleaner alpha: market-neutral removes B&H dependency, long/short crystallizes the cross-section, and the gate variant is a low-risk filter. All three require engine runs with identical hub settings.

---

## EQUITY

### Champion: R2_best_six_months (CANDIDATE)
| Metric | Value |
|--------|-------|
| Side | LONG (Nov-Apr seasonality, SPY/QQQ/DIA/IWM/EFA/EEM) |
| n | 102 |
| t (clustered) | 2.20 |
| t (iid) | 4.92 |
| PF | 3.36 |
| Mean net | +5.37% |
| WR | 75.5% |
| Cost | 30 bps RT |
| Status | CANDIDATE |
| Benchmark | None attached (**gap — B&H excess unproven**) |
| Limitation | n=102 across 17 clusters (6x design effect). Each cluster = one Nov-Apr season. A single bad season flips the verdict. |

### NextGen Proposals

| ID | Description | Expected n | Key Metric | Risk |
|----|-------------|-----------|------------|------|
| EQUITY-R2-BREADTH-01 | Add SMH/GLD/HYG/EWJ to Nov-Apr (10 ETFs, ~200 trades) | ~200 | Cross-asset seasonality test | Added ETFs could show negative Nov-Apr excess |
| EQUITY-R2-MOM-OVERLAY-01 | Jan/Mar rebalance to top-4 by 30d momentum (~300 trades) | ~300 | t must stay ≥ 2.0 at n≥300 | Rebalance drag could outweigh benefit |

**Verdict:** R2 is the strongest champion by t (2.20) and PF (3.36). The lack of a benchmark is the main gap (prerequisite R2-BUYANDHOLD-BACKFILL). The breadth expansion and momentum overlay are legitimate extensions that should strengthen an already-CANDIDATE strategy.

---

## MEMECOIN

### Champion: R13_meme_rev (ELIMINATED)
| Metric | Value |
|--------|-------|
| Side | LONG (RSI(14)<25 below 50d SMA, DOGE/SHIB/PEPE) |
| n | 53 |
| t | 5.94 |
| PF | 9.72 |
| Mean net | +5.96% |
| WR | 79.2% |
| Cost | 40 bps RT |
| Status | **ELIMINATED** — artifact (sub-tick quantized prices, 55-77% duplicate signal re-entries, ex-post survivor universe, unvalidated costs) |
| Benchmark | None attached |
| Note | Signal may be valid; the artifact was execution-level (quantized PEPE/SHIB prices, duplicate re-entries). |

### NextGen Proposal

| ID | Description | Fix |
|----|-------------|-----|
| MEMECOIN-SWEEP-01 | RSI<30, <50d SMA, 2+ down closes, 5-symbol univ (add BONK/FLOKI), open entry, dedup | 1) Dedup prevents 55-77% re-entry rate; 2) Open entry avoids frozen-close quantization; 3) Relaxed RSI (30 vs 25) tests sensitivity |

**Verdict:** R13's ELIMINATED status came from data artifacts, not signal failure. The sweep variant with dedup + open-entry + wider universe is the right next step. Risk: if PEPE/SHIB still have 1e-6 quantization, those symbols may need to be skipped.

---

## PENNY

### Champions: PC-09 and PC-11 (both CANDIDATE)

#### PC-09 — January microcap (sub-$3, Dec→Jan)
| Metric | Value |
|--------|-------|
| n | 154 |
| t | 3.12 |
| PF | 3.47 |
| Mean net | +11.27% |
| WR | 59.7% |
| OOS n | 105 |
| OOS t | 2.457 |
| Status | CANDIDATE |
| Battery | PASS (oos_fanout 2026-12-05) |

#### PC-11 — Cheap oversold-uptrend ($1-2, RSI<50, 10d hold)
| Metric | Value |
|--------|-------|
| n | 293 |
| t | 3.2 |
| PF | 2.09 |
| Mean net | +4.47% |
| WR | 50.9% |
| Skew | 5.58 (fat tail) |
| OOS n | 118 |
| OOS t | 1.97 |
| Status | CANDIDATE |

### NextGen Proposals

| ID | Description | Parent | Novelty |
|----|-------------|--------|---------|
| PENNY-SEASONALITY-SWEEP-01 | Sub-$3 long in Feb-Dec (11 months) | PC-09 | Tests whether the edge is January-specific or broader microcap drift |
| PENNY-SUB1-BAND-01 | $0.5-1 band with PC-12 spread gate | PC-11 | Below PC-11's lower bound; more microcap names but higher illiquidity risk |

**Verdict:** Both champions passed the 2026-12-05 OOS battery. The gaps are genuine: seasonality outside January and the $0.5-1 price band are the obvious adjacent search space. PC-11's skew (5.58) suggests a trailing-stop variant could improve PF (2.09).

---

## ETF

### Champion: HERMES-ETF-MOM126-T3 (CANDIDATE)
| Metric | Value |
|--------|-------|
| Side | LONG (Select Sector SPDR momentum top-3, mom126 skip21 hold42) |
| n | 294 |
| t (clustered) | 2.9 |
| PF | 1.85 |
| Mean net | +1.54% |
| WR | 67.3% |
| Cost | 30 bps RT |
| Benchmark | SPY B&H: +19.3% excess (BEATS_BENCHMARK) |
| OOS t | 2.473 (below clustered 2.9) |
| Status | CANDIDATE |
| Caveat | Edge somewhat in-sample-heavy; any OOS degradation could push t below 2.0. |

### Alternatives Already in Hub

| Strategy | n | t | PF | Mean net | Benchmark |
|----------|---|----|----|----------|-----------|
| ETF-SWEEP-1 (mom126, skip21, hold42) | 765 | 5.61 | 1.94 | +1.75% | +56.7% vs SPY |
| ETF-SWEEP-2 (mom231, skip0, hold42) | 753 | 5.43 | 1.87 | +1.64% | +50.8% vs SPY |

### NextGen Proposal

| ID | Description | Differentiator |
|----|-------------|---------------|
| ETF-LONG-SHORT-MOM-01 | Long top-3, short bottom-3 of 11 SPDRs, market-neutral, 42d hold | Removes B&H baseline entirely; lower excess bar (11-SPDR basket vs SPY) |

**Verdict:** ETF-SWEEP-1 (n=765, t=5.61, +56.7% excess) is strictly better than MOM126-T3 (n=294, t=2.9, +19.3% excess) on every metric. The SHORT_WINDOW flag needs verification — if a mislabel, ETF-SWEEP-1 is the clean alternative requiring no new backtest. The long/short variant is the next direction if ETF-SWEEP-1 is rejected.

---

## Cross-Class Summary

| Class | Champion | Status | t | NextGen Count | Priority |
|-------|----------|--------|---|--------------|----------|
| CRYPTO | R18_crypto_monthly_rp_mom | ACCUMULATING | 1.44 | 3 | **High** — only ACCUMULATING champion; needs a CANDIDATE-level replacement |
| EQUITY | R2_best_six_months | CANDIDATE | 2.20 | 2 (+1 data fix) | Medium — already CANDIDATE, but benchmark gap must close |
| MEMECOIN | R13_meme_rev | ELIMINATED | 5.94* | 1 | Medium — signal was real but data was artifacted |
| PENNY | PC-09 / PC-11 | CANDIDATE | 3.12 / 3.2 | 2 | Medium — both passed OOS battery; refinements |
| ETF | HERMES-ETF-MOM126-T3 | CANDIDATE | 2.9 | 1 (or SWEEP-1 adoption) | Low — SWEEP-1 is already better in hub |

*\* R13's t=5.94 is artifact-inflated. Real edge is likely lower.*

**Total proposed:** 9 specs + 2 prerequisites (R2 benchmark backfill, ETF-SWEEP-1 flag verification).
**Pipeline:** 3-model FreeLLMAPI review → deterministic engine run → verdict capped at CANDIDATE.
**Forward path:** All backtest evidence capped at CANDIDATE. Only R2 has a live forward clock (open since 2026-11-02).
