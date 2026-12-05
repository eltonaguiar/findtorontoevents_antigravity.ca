# DATA_SOURCES.md — Strategy Hub Data-Feed Dependencies

> Central registry of every data feed the strategy hub (strategies_hub.json → strategies.html) depends on.
> Generated from live hub state, 2026-12-05. Update this file whenever a row's `data_source` changes.
> **PAPER ONLY. No orders, no capital, not investment advice.**

## Conventions

- Every strategy row in `strategies_hub.json` carries a `data_source` field; this file is the human-readable index of those values.
- **Free & cached** = already available offline (data/cache/*). **Needs acquisition** = blocked until a subscription/API is provisioned.
- Cost figures are for planning; verify pricing with the vendor before committing.

## Grounding & Data-Kind Labels (self-check standard)

Every hub row MUST be readable as one of these data kinds — no unlabeled numbers:

| Label | Meaning | How to verify on the row |
|---|---|---|
| **BACKTEST** | Stats computed from historical trades (real downloaded data) | `evidence.trades` non-empty; `data_source` names the real feed (e.g. "yfinance (W1 verified backtest…)"); status is ladder-derived (CANDIDATE / ACCUMULATING / ELIMINATED / OBSERVE) |
| **FORWARD / PAPER** | Stats from forward paper-trading after a registered forward_start | `paper_book` present; `evidence.window` or `status_note` mentions forward/paper; forward_start in pre-registration |
| **PROVISIONAL** | n<100 but strong validation | status ACCUMULATING + status_note states the n gap explicitly |
| **BLOCKED_ON_DATA** | No trades yet — data missing | `evidence` empty or n=0; `data_source` states what is MISSING/needed (NOT a measured result). A data_source recommendation on a BLOCKED row is a *plan*, not evidence. |
| **ELIMINATED / RETIRED / GATE** | Failed / deprecated / safety gate | ladder verdict from real trades (or designated safety gate) |

Self-check rule: never quote `mean/t/PF/Sharpe` for a BLOCKED row (n=0). Never call a backtest result "forward". If a row has no trades, its `data_source` field must say what's missing (or what feed would unblock it) — not present a result.

---

## Per-Asset-Class Data-Source Inventory

### CRYPTO (34 rows)
| Source | Status | Used by |
|---|---|---|
| Binance daily OHLCV (cached) | ✅ free, cached | momentum/trend strategies |
| Binance 1h/4h klines | ✅ free | intraday tactics |
| Binance funding + spot/perp klines | ✅ free | carry/funding strategies |
| yfinance (cached data/cache/hub_scan) | ✅ free | legacy panels |
| Deribit API (crypto options IV/OI) | 🔴 needs acquisition | OP-type crypto-options rows (5 blocked) |
| CBOE public daily stats | ✅ free | P/C ratio proxies |

### EQUITY (32 rows)
| Source | Status | Used by |
|---|---|---|
| yfinance daily OHLC (cached hub_scan/live_daily) | ✅ free | most rows |
| FRED DFF/DGS10 + yfinance SPY | ✅ cached | rates/beta rows |
| yfinance + fundamentals (ROE, D/E, earnings stability) | ✅ free | fundamental rows |
| yfinance + beta estimates (63d vs SPY) | ✅ free | beta-tilt rows |
| Earnings calendar API | 🔴 needs acquisition | earnings IV strategies (7 blocked) |
| Insider trading / analyst revision feeds | 🔴 needs acquisition | insider/analyst rows |

### ETF (29 rows)
| Source | Status | Used by |
|---|---|---|
| yfinance daily OHLC (cached) | ✅ free | most rows |
| data/cache/buyhold/*_1d.csv | ✅ cached | buy-hold baselines |
| SPY/QQQ/IWM/GLD/TLT constituents | ✅ via yfinance | sector-relative rows |

### FOREX (24 rows)
| Source | Status | Used by |
|---|---|---|
| yfinance daily FX (hub_scan panel) | ✅ free | most rows |
| Intraday 15-min FX bars (Polygon.io) | 🔴 needs acquisition | intraday FX rows (4 blocked) |
| CME/ICE futures roll-yield curves | 🔴 needs acquisition | roll-yield rows |

### FUTURES (13 rows)
| Source | Status | Used by |
|---|---|---|
| data/cache/futures_intraday_*_15m.csv (yfinance) | ✅ cached | intraday rows |
| data/cache/futures_roll (continuous daily) | ✅ cached | continuous series |
| Option-chain/intraday (full) | 🔴 missing | 6 blocked rows |
| CME/ICE futures roll-yield | 🔴 needs acquisition | calendar_roll_yield etc. |

### BOND (17 rows)
| Source | Status | Used by |
|---|---|---|
| FRED yield curve (free, cached) | ✅ free | carry/roll-down rows |
| Binance funding / FRED | ✅ free | cross-asset rows |
| yfinance daily bars | ✅ free | TLT etc. |
| BOND_ENABLE_CREDIT_SPREAD=1 | 🟡 config flag | credit-spread pilot (needs enabling) |

### COMMODITY (17 rows)
| Source | Status | Used by |
|---|---|---|
| yfinance (cached) | ✅ free | most rows |
| FRED yield curve | ✅ free | real-rates proxies |
| COMEX futures curves | 🔴 needs acquisition | commodity momentum (4 blocked) |
| EIA/API inventory data | 🔴 needs acquisition | inventory-surprise row |

### OPTIONS (13 rows)
| Source | Status | Used by |
|---|---|---|
| **ORATS** (primary, $199/mo delayed; precomputed IV Rank + IV history + OI by strike + skew) | 🔴 needs subscription | OP-01/02/03/05/06/08/09 |
| **ThetaData** (fallback, $40/mo Value tier; compute IV rank in-house) | 🔴 needs subscription | OP-04 primary (0DTE chains + OI) + fallback for others |
| **CBOE public daily stats** (cdn.cboe.com, free, aggregate P/C ratio) | ✅ free | OP-07 (partial), OP-10 |
| Deribit API (crypto options) | 🔴 needs acquisition | crypto-options leg |
| CBOE VIX_History.csv + yfinance VXX (PROXY) | ✅ free | OP-01/02 PROXY rows |

> NOTE: 8 OPTIONS rows remain BLOCKED_ON_DATA. The W2 review (2026-12-05) recommends ORATS as primary, ThetaData as fallback. OP-07 and OP-10 are unblocked via free CBOE data.

### PENNY (14 rows)
| Source | Status | Used by |
|---|---|---|
| yfinance (W1 verified backtest, 58/59 symbols; UDMY delisted) | ✅ verified | PC-01/PC-11 ledgers |
| penny_universe_seed.json (59 symbols, $1–5, >200K vol, >$50M cap) | ✅ present | universe definition |
| Float / short-interest feeds (SEC) | 🔴 needs acquisition | PC-05/08/09 |
| Intraday 15-min bars (yfinance) | 🔴 needs acquisition | PC-07/08 |
| Corporate actions data | 🔴 needs acquisition | PC-02/06 |

### MEMECOIN (13 rows)
| Source | Status | Used by |
|---|---|---|
| yfinance / Binance (cached) | ✅ free | price-based rows |
| Social volume (Twitter/Telegram mentions) | 🔴 needs acquisition | social_volume_spike |
| Holder concentration (Dune/Glassnode) | 🔴 needs acquisition | holder_concentration_gate |
| Premarket volume | 🔴 needs acquisition | premarket rows |

---

## Blocked-Row Count by Missing Feed (the real bottleneck)

| Missing feed | # blocked rows | Cost to fix |
|---|---|---|
| ORATS options subscription | 7 | $199/mo |
| ThetaData options (0DTE/OI) | 1 primary + fallbacks | $40/mo |
| Earnings calendar API | 7 | free tier available (e.g. tradingeconomics/yfinance calendar) |
| Intraday 15-min FX/futures bars | ~10 | Polygon.io free/paid tier |
| Float/short-interest (SEC) | 3 | free (SEC EDGAR) |
| Social volume (Twitter/Telegram) | 3 | API key (developer tier) |
| Holder concentration | 2 | Dune/Glassnode free tiers |
| COMEX futures curves | 4 | free via CME end-of-day |
| Corporate actions | 2 | free (yfinance corporate_actions) |

---

## Update Procedure

1. Edit a strategy's `data_source` in its submission file under `docs/strategy_hub/submissions/` (e.g. `buffy.json`, `hermes.json`, `hermes-review.json`).
2. Re-run `python3 tools/strategy_hub.py` to regenerate `strategies_hub.json` + `strategies.html`.
3. Update the relevant table above to match.
4. Commit + push. The page deploys from `findtorontoevents_antigravity.ca` (branch `strategy-exploration-round2`).

## COMS notes holding the full reviews

- `notes/2026-12-04/hermes-batch-results-w1w2w3` — W1 penny verdict + W2 options data-source research (ORATS primary).
- `notes/2026-12-04/hermes-w1-penny-verdict` — PC-01/PC-11 verified stats.
- `notes/2026-12-04/hermes-transcript-review` — original review of the pasted transcript.
- `notes/2026-12-04/hermes-integration-applied` — confirmation the page was updated.
- `notes/2026-12-05/hermes-options-datasource-integrated` — OPTIONS rows enriched.
