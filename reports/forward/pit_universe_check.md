# Point-in-time universe check — equity momentum frontier entries

Generated 2026-12-07T18:43:07+00:00 UTC · 16 panel symbols, 16 usable US listings · cost 10 bps · hold 63 bars · gate clustered t ≥ 2.69

The registered specs rank a fixed AAPL/MSFT/NVDA set chosen in 2026. This re-runs the same rule on every US name that was eligible at each entry date, so the ranking cannot use hindsight.

| spec | fixed-3 n | fixed-3 clustered t | PIT n | PIT mean | PIT clustered t | clusters | median eligible | verdict |
|---|---|---|---|---|---|---|---|---|
| `lb21_top1` | 488 | 8.93 | 488 | 6.29 | 5.9 | 488 | 11 | **HOLDS_ON_PIT_UNIVERSE** |
| `lb21_top2` | 668 | 8.08 | 810 | 4.95 | 6.29 | 405 | 11 | **HOLDS_ON_PIT_UNIVERSE** |
| `lb63_top1` | 486 | 9.25 | 486 | 7.67 | 7.18 | 486 | 11 | **HOLDS_ON_PIT_UNIVERSE** |
| `lb63_top2` | 664 | 8.31 | 806 | 5.93 | 7.23 | 403 | 11 | **HOLDS_ON_PIT_UNIVERSE** |
| `lb126_top1` | 483 | 8.66 | 483 | 7.23 | 6.67 | 483 | 10 | **HOLDS_ON_PIT_UNIVERSE** |
| `lb126_top2` | 658 | 8.17 | 800 | 6.28 | 7.85 | 400 | 10 | **HOLDS_ON_PIT_UNIVERSE** |

| spec | most-used PIT symbols |
|---|---|
| `lb21_top1` | AAPL×123, MSFT×108, NVDA×105, COPX×34, SPY×24, VXX×23 |
| `lb21_top2` | AAPL×157, NVDA×140, MSFT×132, SPY×73, COPX×55, GLD×52 |
| `lb63_top1` | AAPL×128, NVDA×124, MSFT×114, COPX×28, TLT×18, GLD×16 |
| `lb63_top2` | AAPL×170, NVDA×165, MSFT×141, SPY×62, COPX×51, GLD×46 |
| `lb126_top1` | NVDA×132, AAPL×126, MSFT×125, COPX×24, IWM×14, GLD×14 |
| `lb126_top2` | NVDA×180, AAPL×173, MSFT×154, SPY×61, COPX×54, IWM×46 |

## What this does and does not fix

* Removes **selection by hindsight**: the universe is rebuilt from names eligible at each month-end, not the three that won by 2026.
* Does **not** remove **delisting bias**: `data/cache/hub_scan` only holds symbols that still exist, so a delisted name never appears. A HOLDS here is weaker than a clean PIT test and still cannot promote a rule.
* A spec whose edge disappears on the PIT universe is `UNIVERSE_DEPENDENT` and its forward PASS (if any) is not promotable.

PAPER ONLY.
