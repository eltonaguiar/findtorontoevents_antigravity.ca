# `forex_zscore_200d_fade` now actually stops emitting

**Date:** 2026-11-27 · **Files:** `alpha_engine/strategy_blocklist.py`, `alpha_engine/emitter_discipline.py` · **Status:** verified by unit test + direct gate calls.

## What was broken

The strategy was already declared dead in **three** places:

- `alpha_engine/strategy_kill_list.json` → `auto_kill_strategies`
- `strategy_health/data/banned_strategies.json` → `forex_zscore_200d_fade`
- `alpha_engine/data/honest_kill_switch.json` (entry at line 159)

…and it still emitted. On 2026-11-20 it wrote five pairs (`EURUSD=X`, `GBPUSD=X`, `AUDUSD=X`, `USDCHF=X`,
`AUDJPY=X`) into `multi_asset/data/multi_asset_picks.json`, `copy_trader_intel/data/forex_copytrader_picks.json`,
`non_crypto_consensus_picks.json` and `non_crypto_enhanced_picks.json` — ~12,171 rows across the history.

The reason is a **gate-scope gap**, not a missing gate. `multi_asset_copytrader_scraper.save_results()` already
filters every pick through `strategy_blocklist.is_blocked_pick()`, and `emitter_discipline.is_emission_allowed()`
already gates the sync/backfill paths. Both of those read **`_RETIRED_STRATEGIES` / `HARD_KILL_STRATEGIES`**, and
`forex_zscore_200d_fade` was in neither. It was killed in the *reporting* lists but not in the *enforcement* sets.

Measured evidence against it (2026-11-27):

| store | n | result |
|---|---|---|
| `at_signal_outcomes` | 41 resolved | **1 win / 40 losses**, avg −0.032 % |
| `trading_picks` FOREX | 236 in payload | class PF 0.60, verdict KILL |
| audit3 ledger | 295 | net −0.142 %, PF 0.60 |

## What changed

1. `alpha_engine/strategy_blocklist.py` — added `forex_zscore_200d_fade` to `_RETIRED_STRATEGIES` with the
   measured justification inline. This is the set the scraper's `is_blocked_pick()` consults, so emission stops at
   the write boundary.
2. `alpha_engine/emitter_discipline.py` — added it to `HARD_KILL_STRATEGIES` so the sync/backfill gates agree.
   Defense in depth: kill lists that disagree are how this strategy survived in the first place.

Rollback: both sets are plain frozensets/sets; revert the two lines.

## How it was verified

```bash
python3 - <<'PY'
from alpha_engine.strategy_blocklist import is_blocked_strategy, block_reason, is_blocked_pick
from alpha_engine.emitter_discipline import is_emission_allowed
print(is_blocked_strategy("forex_zscore_200d_fade"))          # True
print(block_reason("forex_zscore_200d_fade"))                  # 'retired'
print(is_blocked_pick({"strategy": "forex_zscore_200d_fade",
                       "source_system": "multi_asset_copytrader"}))   # True
print(is_emission_allowed("forex_zscore_200d_fade", "multi_asset_copytrader"))
# (False, 'HARD_KILL_STRATEGIES: forex_zscore_200d_fade')
print(is_blocked_strategy("futures_connors_rsi2"))             # False  (control, still allowed)
PY
~/freellm/.venv/bin/python -m pytest tests/test_emitter_discipline_p0b.py tests/test_strategy_family.py -q
# 24 passed
```

## Not yet done

- The five existing files still on disk (`multi_asset_picks.json`, `forex_copytrader_picks.json`, and the two
  consensus files) were **not rewritten** — they are scanner output, and the next scan will regenerate them
  without this strategy. Historical rows in MySQL are untouched.
- The other `auto_kill_strategies` entries (`bond_yield_momentum`, `cta_cross_asset_tsmom`, `stocks_ema_golden_cross`,
  `smart_money_accumulation`, …) are in the same gate-scope gap. Promoting all 46 at once would silence strategies
  that `emitter_discipline.PROVEN_STRATEGIES` currently names, so each needs its own investigation per
  `docs/STRATEGY_INVESTIGATION_BEFORE_KILL.md`. `forex_zscore_200d_fade` was unambiguous (1W/40L).
