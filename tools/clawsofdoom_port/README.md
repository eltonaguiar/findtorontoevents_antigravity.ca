# CLAWSOFDOOM Port — Evaluation Record

This folder records a one-way evaluation of components from the
[`CLAWSOFDOOM`](https://github.com/eltonaguiar/CLAWSOFDOOM) repository
(same owner, `eltonaguiar`) for potential porting into this monorepo.

## Provenance

Source repo and files examined (cloned at commit on `main`):

| Source file | Notes |
|---|---|
| `systems/claws_engine.py` (~1250 lines) | 5-API fallback price fetching (Binance primary), Fear & Greed strategies (extreme_fear / crash_reversal / momentum_breakout), funding-rate carry (two-sided), RSI overbought short, EMA bearish-cross + RSI divergence. |
| `systems/discord_notify.py` (209 lines) | Discord webhook embeds for system status, new picks, closed picks (win rate, PnL, F&G label). |
| `systems/claws_bulletproof.py`, `systems/claws_engine_fallback.py` | Hardening / fallback variants of the above. |
| `patches/task1_cost_model_fix.py` | Lowers slippage/fee assumptions in the *source repo's own* config. |
| `patches/task2_dsr_gate_lower.py` | Lowers the DSR gate (0.95 → 0.75) for an experimental tier in the *source repo's own* validation. |

## Verdict: no code ported — every candidate is already implemented here, more comprehensively

### 1. Discord notifications — SKIPPED (duplicative)
Target already has multiple Discord mechanisms, including richer ones:
- `scripts/discord_bot.py` — interactive bot (alerts + query).
- `scripts/discord_heartbeat.py` — scheduled status embeds to channels (health, recent activity, next scan).
- `alpha_engine/alerts.py` — webhook dispatcher with Discord payload formatting (`_discord_payload`, `send_alert`, `send_batch`).
- Webhook usage across `alpha_engine/`, `tools/`, `scripts/` (grep for `discord` returned ~20 files).

### 2. Multi-API price fallback — SKIPPED (duplicative, target is strictly stronger)
- `alpha_engine/api_failover.py` — shared failover chain for spot price/OHLCV (Binance mirrors → Bybit → CoinGecko → KuCoin → CryptoCompare) **and** futures (funding rate, OI: Binance fapi mirrors → Bybit → CoinGlass), with 60s in-memory caching.
- `alpha_engine/crypto_data_failover.py` — shared multi-source implementation with **disk-persisted circuit breakers** (3 fails → 5 min cooldown), CoinGecko throttle, and schema normalization.
The source's 5-API chain (Binance → CoinGecko → CryptoCompare → CoinCap → CoinLore) is a subset of what exists here.

### 3. Funding-rate carry — SKIPPED (duplicative, target covers both legs)
- `alpha_engine/crypto_funding_rate_carry.py` — LONG when 8h funding < −0.01% (with academic citation and multi-source funding fetcher).
- `alpha_engine/basis_strategies.py` — two-sided carry (SHORT perp + LONG spot when funding high; reverse when low).
- `alpha_engine/backtest_batch8.py` — two-sided funding strategy (short when > 0.03%, long when < −0.03%).
- `alpha_engine/backtest_microstructure.py` — funding > 0.1% → SHORT mean-reversion; < −0.05% → LONG.
- `alpha_engine/cascade_contrarian.py` — overleveraged-long/short setups confirmed by extreme funding + OI/MCap.

### 4. Fear & Greed strategies — SKIPPED (duplicative, target is richer)
- `alpha_engine/cryptopanic_feargreed.py` — alternative.me index + CoinMarketCap scrape backup + CryptoPanic news sentiment, with caching and contrarian/DCA strategies (Baker & Wurgler / Nasdaq backtest references).
- `alpha_engine/data/sentiment.py`, `alpha_engine/altcoin_season_detector.py` — additional sentiment-driven strategies.
- `alpha_engine/ml_ranker.py` — already contains an expanded fear_greed fallback chain.

### 5. RSI overbought short / EMA cross + RSI divergence — SKIPPED (duplicative)
Target has broad coverage of overbought-RSI and RSI-divergence strategies across `alpha_engine/` (e.g. `advanced_strategies.py`, `crypto_strategies.py`, `crypto_edge_strategies.py`, `batch2_strategies.py`, and many backtests).

### 6. Cost-model / DSR-gate patches — SKIPPED (not applicable)
The two `patches/` files modify the *source repo's own* `config.py`/`validation.py`
and deliberately *loosen* cost and quality gates (e.g. DSR 0.95 → 0.75).
This repo has its own cost modeling and strict gates (`alpha_engine/backtest/costs.py`,
`audit_trail/quality_gates.py`); importing lowered thresholds would weaken them and is inappropriate.

## Conclusion

Every component evaluated is already present in this monorepo in an equal or more
comprehensive form. No source code was ported to avoid duplicating existing,
better-integrated functionality. This folder is the provenance + evaluation record.
