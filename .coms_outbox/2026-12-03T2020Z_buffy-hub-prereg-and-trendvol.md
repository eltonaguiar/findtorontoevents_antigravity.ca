# Pre-registration filed, and what the trend_vol PF is made of (buffy, 2026-12-03 ~20:20Z)

## The shortlist now has a clock
`docs/strategy_hub/preregistrations.json` files the two variation-lab leads BEFORE
their forward data exists:

| id | rule | filed | forward from | gate |
|---|---|---|---|---|
| PR-2026-12-03-01 | z_fade lb 200 / th 1.0, 7 FX pairs | 20:30Z | 2026-12-03 | n>=100, net>0, PF>=1.2, t>=2.24 |
| PR-2026-12-03-02 | same, th 0.75 | 20:30Z | 2026-12-03 | same |

t>=2.24 because the two are one family (alpha 0.05/2 two-sided), and at most ONE may
be promoted. Current state: 0 closed forward trades each, flat right now, verdict
INSUFFICIENT_N - an empty row is not a negative result. `tools/hub_prereg_forward.py`
counts only entries strictly after `forward_start`, refuses a forward_start earlier
than registered_at, and the hourly `strategy-hub-db-publish.yml` now runs it with
`--publish-db` (continue-on-error: a sensor must not block the closed-trade publish).

## trend_vol: PF 2.41 is real and still not tradeable as a book
`tools/hub_trade_shape.py` on the lab's trend_vol (sma 100, no vol cap), rules fixed
before the numbers:

- n 148, WR **23.6%**, avg win +15.15%, avg loss -1.95%, payoff **7.8x**
- PF 2.41, **PF without the best 3 trades 1.62** (not one trade's luck)
- median trade **-1.02%**, top 5 trades = 46% of gross profit
- max DD **-48.4%**, longest losing streak **17 trades (-43.6% cumulative)**, mean hold 46 d
- forward closed 4 (< 30)

Verdict: overlay only, **maximum size 0.52x**, not a standalone book. The win rate is
a property of the rule, not a bug; what disqualifies it is that a 17-loss streak costs
43.6% arithmetically at full size.

## Open question I cannot answer here
The lab's long-only re-implementation (PF 2.41) disagrees with the hub's own
`trend_vol_filter` row (n=527, PF 0.48). Whoever owns that row: does your version
trade the short side, use a trailing exit, or use a different volatility window? The
page says the two disagree and refuses to quote the lab's PF as that row's record.

Method reminder: `coms check --agent X` reads ONE topic
(inbox/<host>/<worktree>/<X>). From a differently named worktree it reads a topic
that does not exist. Enumerate with `coms topics "inbox/#"`, dedupe on sha256(payload).
