# ML edge verdict per asset class — 2026-12-02

Measured on this box at 16:2x UTC, when US equities (11:2x EST), NY forex (12:00–21:00 UTC) and crypto were all open.

Sources: `reports/hypothesis_registry.json` (163 pre-registered hypotheses), `audit_dashboard/data/dashboard_data.json` (per-class realised performance, 255 backtest-vs-forward rows, 13 live picks), `audit_dashboard/data/resolved_closed_picks_net.json` (10,944 resolved rows with net P&L after costs), `reports/forward_observations.jsonl` (432 forward observations). Live prices at measurement: Binance ticker + Yahoo chart API.

## 1. What the live portfolio did against real prices

The six open-market live picks, priced live:

| Class | Symbol | Side | Entry (2026-11-22) | Live | Raw mark | Realised with stop |
|---|---|---|---|---|---|---|
| CRYPTO | ETHUSDT | SHORT | 1663.88 | 1665.89 | −0.12% | −0.12% |
| CRYPTO | BTCUSDT | SHORT | 59380.28 | 59616.02 | −0.40% | −0.40% |
| EQUITY | QQQ | SHORT | 608.45 | 664.31 | **−9.18%** | −4.50% (closed at stop) |
| EQUITY | OPEN | SHORT | 1.305 | 1.19 | **+8.81%** | +8.81% (TP hit) |
| FOREX | USDCAD=X | LONG | 1.434 | 1.4236 | −0.73% | −0.73% |
| FOREX | AUDJPY=X | LONG | 106.295 | 106.745 | +0.42% | +0.42% |

**Portfolio: +0.58% with stops respected, 2 winners of 6.** But drop the single best pick and it is **−1.06%**, median **−0.26%**. So there is no profit here — one outlier carries the whole book, and the picks are 10 days stale (QQQ gapped 4.7% through its stop, which is exactly what a stale pick does).

**Bug I made and fixed in this same run, worth recording:** applying the stop with `min(raw, stop_level)` marks a short *through* its stop (QQQ −9.18% instead of −4.50%) and *discards a winner* that hit its target (OPEN +8.81% became −4.50%). A stop is a **floor on the loss**, so the correct rule is `max(raw, stop_level)` when the stop level is negative. Getting this backwards turned a +0.58% book into a −3.05% one — the same mistake in the other direction is how a backtest gets flattered.

## 2. Only one strategy clears a multiple-testing bar

The 144 strategies with real forward trades were ranked; the ones with enough resolved rows to test:

| Strategy | n | WR | mean net/trade | sd | t |
|---|---|---|---|---|---|
| **crypto_keltner_compression** | 72 | 66.7% | **+0.342%** | 0.777% | **+3.73** |
| vwap_deviation_reversion_xrp | 63 | 50.8% | +0.260% | 1.601% | +1.29 |
| crypto_kalman_trend_residual | 169 | 47.9% | −0.118% | 0.955% | −1.61 |
| vwap_deviation_reversion_eth | 160 | 43.8% | −0.147% | 1.139% | −1.63 |

With **163 hypotheses registered, ~8 would show |t|>2 by luck alone**, so the bar is the Bonferroni-ish |t| ≈ 3.2, not 2. On that bar:

- **`crypto_keltner_compression` passes at t = +3.73** — the only candidate. It is also the strategy with the highest forward win rate (54.3% at n=173 forward, 66.7% at n=72 resolved).
- `vwap_deviation_reversion_xrp` at t = +1.29 **fails** — its PF 1.66 is 1.3 sigma.
- Kalman and ETH VWAP are outright negative.

## 3. Per asset class

| Class | Realised (dashboard) | Forward-validated ML strategy? | Verdict |
|---|---|---|---|
| **CRYPTO** | WR 39.7%, PF 0.86, n=5,044; walk-forward OOS Sharpe **−3.13**, decay −1.3, consistency 22.6% | **`crypto_keltner_compression`** (t=3.73) | One narrow survivor. Everything else negative. Paper only, small size. |
| **FOREX** | WR 23.2%, PF 1.64, n=95 | **None** — no forex strategy in the forward-evidenced set | **No allocation.** A 23% WR is not tradeable without the RR that isn't there. |
| **EQUITY** | WR 47.8%, **PF 0.65**, n=23 | **None** — equity hypotheses are REFUTED (8) more than anything else | **No allocation.** |
| BOND | WR 75%, PF 2.99, **n=4** | — | Not a sample. Blocked by readiness gate. |
| COMMODITY | WR 15.8%, **PF 0.09**, n=19 | — | Do not trade. |

`tier2_proven_strategies.cards` is **empty** — nothing on this box currently qualifies as a proven strategy, which matches the finding above.

## 4. Strategy adjustment

1. **Drop the stale book.** The 2026-11-22 picks are not a live portfolio; QQQ proves a stop is not protection when nobody is watching. Re-enter only on fresh signals.
2. **Allocate only to `crypto_keltner_compression`**, paper-only, at a size where a −1.5% day is survivable, because t=3.73 at n=72 is *barely* over the bar and 72 trades is one regime.
3. **Zero to forex and equity.** No forward-evidenced strategy exists for either; the FOREX PF 1.64 is a 23%-WR profile with no RR support, and EQUITY is PF 0.65.
4. **Promotion gate:** `crypto_keltner_compression` must hold t>3.2 forward as a pre-registered trial (not re-selected) over the next 72 resolved trades. If it fails, it goes to `archived_failures` like the other 27 REFUTED hypotheses.
5. **Never report a portfolio without the stop rule stated**, and always show the "without the best pick" number — the +0.58% vs −1.06% gap is the whole story of a 6-trade book.
