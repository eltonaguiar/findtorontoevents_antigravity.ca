# Frontier forward clock

As of **2026-12-07** · mode: **FORWARD** · gate: raw and clustered t ≥ 2.69, ≥24 trades, ≥24 entry-month clusters.

Counts: 7 UNTESTED

| hypothesis | family | forward n | mean | raw t | clustered t | clusters | verdict | universe | promotable |
|---|---|---|---|---|---|---|---|---|---|
| H-316 | `frontier_drawdown_recovery_single_gld_dd7_h5` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | N/A_SINGLE_INSTRUMENT | no |
| H-317 | `frontier_xs_momentum_equity_us_lb21_top1_h63` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | PIT_HOLDS_DELISTING_BIAS_REMAINS | no |
| H-318 | `frontier_xs_momentum_equity_us_lb21_top2_h63` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | PIT_HOLDS_DELISTING_BIAS_REMAINS | no |
| H-319 | `frontier_xs_momentum_equity_us_lb63_top1_h63` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | PIT_HOLDS_DELISTING_BIAS_REMAINS | no |
| H-320 | `frontier_xs_momentum_equity_us_lb63_top2_h63` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | PIT_HOLDS_DELISTING_BIAS_REMAINS | no |
| H-321 | `frontier_xs_momentum_equity_us_lb126_top1_h63` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | PIT_HOLDS_DELISTING_BIAS_REMAINS | no |
| H-322 | `frontier_xs_momentum_equity_us_lb126_top2_h63` | 0 | None | None | None | 0 | **UNTESTED** — only 0 of 24 forward trades | PIT_HOLDS_DELISTING_BIAS_REMAINS | no |

The pre-registration window ends at 2026-12-08; trades that opened before it are excluded, so this table cannot contain backtest evidence.
A PASS is promotable only when `universe` is not `MISSING` or `UNIVERSE_DEPENDENT`; the PIT check in `reports/forward/pit_universe_check.md` is what decides that.

PAPER ONLY. No capital, no orders.
