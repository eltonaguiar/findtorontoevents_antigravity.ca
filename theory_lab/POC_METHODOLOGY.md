# Theory Lab — Proof-of-Concept & free-data backtest method (v0.1)

**PAPER ONLY. NOT MONEY-READY.** Aligns with [community](https://github.com/eltonaguiar/community) /
[antigravity_review Pages](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
(**0 endorsed alpha**; only broad index ETF endorsed as vehicle).

## Why elaborate

Documenting 168 `T-*` theories is not validation. Validation = **look-ahead-free**
signals on **free data**, **stated costs**, **paired excess vs same-universe benchmark**,
then kill/hold/graduate. This PoC layer is the first mechanical pass before M-107 `H-*`.

## Pipeline (per theory)

```
catalog T-*  →  poc implementer (family code)  →  free bars (yfinance/Binance)
     → trade log + costs  →  metrics JSON  →  kill hooks K1–K7
     → (optional) M-107 H-* pre-register BEFORE denser harness
```

### Metrics we record (honest)

| Metric | Meaning |
|--------|---------|
| n_trades | Closed paper trades |
| wr | Fraction with net_pnl > 0 |
| pf | Gross wins / |gross losses| (0 if no losses) |
| net_sum | Sum of net PnL after RT costs |
| paired_excess_mean | Mean (strategy daily ret − EW universe daily ret) on overlapping days |
| mdd | Peak-to-trough on equity curve of cumulative net |
| status | `POC_RAN` / `HOLD_INSUFFICIENT_N` / `POC_FAIL_COST` / `POC_ERROR` / `NOT_IMPLEMENTED` |

**Insufficient n:** `n_trades < 30` → never claim pass (K1/K2 need more).

### Costs (defaults from `ELIMINATION_CRITERIA.json`)

EQUITY/ETF 20 bp RT · CRYPTO 40 · FOREX 8 · BOND 15 · COMMODITY 25 · OPTIONS 100 · MEME 80 · PENNY 50

### Look-ahead rules

- Signal at bar `t` uses only data with timestamp ≤ `t` close.
- Rebalance decisions use prior completed bars (e.g. monthly rank from month-end close, trade next session open ≈ next bar open; PoC uses next bar close as fill proxy and flags `fill_proxy=next_close`).

### What PoC is *not*

- Not audit3 PASS  
- Not money-ready  
- Not a substitute for pre-registered pods with vol targeting in the fund-manager playbook  
- Not permission to delete catalog ideas — failed PoCs → `status` only  

## Implementation coverage

Wave-1 families in `tools/theory_lab_poc_backtest.py`:

| Theory | Family code |
|--------|-------------|
| T-ETF-01 | `sector_momentum_rotation` |
| T-EQUITY-01 | `jegadeesh_momentum_liquid` (liquid proxy universe, not full CRSP) |
| T-CRYPTO-08 | `eth_vwap_deviation` |
| T-FOREX-10/04-like | `fx_rsi_reversion` |
| T-COMMODITY-01 | `cl_trend_63d` |
| T-COMMODITY-02-like | `gld_sma_trend` |

Other catalog rows remain `NOT_IMPLEMENTED` until a family function exists — tracked in `theory_lab/poc/coverage.json`.

## Commands

```bash
python3 tools/theory_lab_poc_backtest.py --wave1
python3 tools/theory_lab_poc_backtest.py --theory-id T-ETF-01
python3 tools/theory_lab_render_html.py   # after PoCs
```
