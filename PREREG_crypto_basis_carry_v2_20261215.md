# Pre-Registration Manifest: Crypto Basis Carry v2 (H-243b)

**Date:** 2026-12-15
**Status:** PRE-REGISTRATION ONLY — DATA GATES MUST PASS BEFORE ANY BACKTEST
**Hypothesis:** A hysteresis-gated, mark-price MTM crypto basis carry strategy on BTC/ETH spot-perp earns positive net returns after 4-leg costs, collateral yield, and funding timing risk.

---

## 1. Universe & Instruments

| Asset | Spot | Perpetual | Exchange | Funding Interval |
|-------|------|-----------|----------|------------------|
| BTC | BTC/USDT | BTC/USDT:USDT | Binance | 8h (00:00/08:00/16:00 UTC) |
| ETH | ETH/USDT | ETH/USDT:USDT | Binance | 8h |
| BTC | BTC/USDT | BTC/USDT:USDT | OKX | 8h |
| ETH | ETH/USDT | ETH/USDT:USDT | OKX | 8h |

**Note:** Separate spot + perp order books required. Mark price used for MTM, not last price.

---

## 2. Data Gates (FAIL-CLOSED — ALL MUST PASS)

### Gate 1: Spot + Perp Separate Feeds
- Requirement: Independent spot and perp 1m candles from Binance + OKX REST/WebSocket
- Verification: `len(spot) > 0` AND `len(perp) > 0` for each symbol/exchange
- Kill metric: Any feed missing > 0.1% of expected bars → **KILLED**

### Gate 2: Mark-Price MTM Alignment
- Requirement: Mark price series available at **exact funding timestamps** (00:00, 08:00, 16:00 UTC ± 1s)
- Verification: For each funding timestamp, assert `|mark_ts - funding_ts| <= 1s`
- Kill metric: > 0.5% of funding periods misaligned → **KILLED**

### Gate 3: Funding Rate History Completeness
- Requirement: Funding rate (8h) for every period, 2021-01-01 → 2026-12-14
- Verification: `count(funding_rates) == expected_periods` per symbol/exchange
- Kill metric: Any gap > 1 period → **KILLED**

### Gate 4: Borrow Rate / Collateral Yield Proxy
- Requirement: Daily borrow rate (or staking yield) for USDT/USDC, 2021-01-01 → present
- Source: Binance Earn, OKX Earn, or DeFiLlama lending rates
- Verification: Daily series exists, no gaps > 3 days
- Kill metric: Missing data → use **4% APY floor** (+30 bps/mo) as conservative proxy, flag in results

---

## 3. Strategy Specification (Locked Until Gates Pass)

### Entry Logic (Hysteresis Gate)
```
basis_bps = (perp_mark - spot) / spot * 10000
entry_long_basis  = basis_bps >  40  # Enter when basis > 40 bps
entry_short_basis = basis_bps < -40  # Enter when basis < -40 bps
exit_long_basis   = basis_bps <  10  # Exit when basis decays to 10 bps
exit_short_basis  = basis_bps > -10  # Exit when basis rises to -10 bps
```
- **Hysteresis width:** 30 bps (prevents churn at boundary)
- **Drift band:** ±7.5% around entry basis (position reduced if drift exceeds band)

### Position Sizing
- **Target notional:** $10,000 per leg (spot + perp = $20,000 gross per trade)
- **Max concurrent:** 2 trades per symbol (1 long basis, 1 short basis — never both)
- **Margin ratio:** ≤ 15% (perp initial margin + spot cash)

### Cost Model (4-Leg Round Turn)
| Leg | Cost (bps) | Source |
|-----|------------|--------|
| Spot entry | 4.0 | Binance VIP 0 taker |
| Spot exit | 4.0 | Binance VIP 0 taker |
| Perp entry | 2.0 | Binance taker + 1 tick |
| Perp exit | 2.0 | Binance taker + 1 tick |
| **Total per round trip** | **12.0 bps** | **Measured, not assumed** |

### Collateral Yield
- **USDT/USDC earn rate:** 4% APY = **+30 bps/month** added to equity curve
- Applied daily: `daily_yield = equity * (1.04)^(1/365) - equity`

### PnL Accounting (Mark-Price MTM)
```
daily_mtm_pnl = position_size * (mark_t - mark_{t-1})
daily_funding_pnl = position_size * funding_rate_8h * (1 if long perp else -1)
daily_collateral_yield = equity * daily_yield_rate
net_daily_pnl = mtm_pnl + funding_pnl + collateral_yield - costs_on_trade_days
```

---

## 4. Evaluation Plan

- **Sample period:** 2021-01-01 → 2026-12-14 (in-sample); 2027+ out-of-sample
- **Primary metric:** Net Sharpe (after 12 bps RT + funding timing slippage + collateral yield)
- **Minimum observations:** n ≥ **1,080** funding periods (2 symbols × 2 exchanges × 270 periods/yr × 6 yrs) for DSR ≥ 0.95
- **Kill metrics (ANY triggers KILL):**
  1. Net Sharpe ≤ 0.5
  2. DSR < 0.95 at 5% significance
  3. Max drawdown > 25%
  4. > 10% of trades hit margin ratio > 20% (liquidation risk)
  5. Funding timing slippage > 5 bps/period (measured vs. ideal)

### Robustness Checks (Post-Hoc, Not Pre-Registered)
- Alternative hysteresis: 20/60 bps, 60/20 bps
- Alternative drift band: ±5%, ±10%
- Single-exchange (Binance only) vs. multi-exchange
- BTC-only vs. ETH-only

---

## 5. Analysis Code Structure

```
data/
  fetch_crypto_carry.py           # Gate 1-4 data fetcher + QA (EXISTS)
strategies/
  crypto_basis_carry_v2.py        # Strategy logic (LOCKED until gates pass)
research/
  crypto_basis_carry_validation.py # Evaluation + reporting
tests/
  test_crypto_carry_gates.py      # Unit tests for Gates 1-4
```

---

## 6. Pre-Registration Commitment

**No backtest, no parameter sweep, no optimization will be run until ALL 4 gates PASS.**
If any gate fails, the study is **KILLED** and a new manifest will be filed with revised data plan.

The **+26.4 bps/mo OOS claim from prior work is NOT carried forward** — this manifest starts from zero with stricter gates.

**Signature:** ___________________  **Date:** 2026-12-15
**Manifest hash (SHA-256):** `to-be-computed-on-freeze`