# 2026-12-03 — pre-registered forward tests + the trend_vol trade-shape verdict

## What was missing

1. **The variation lab was in-sample and said so, but nothing followed it up.** Its
   shortlist (two z_fade variants) had no out-of-sample lane: the same page that
   printed "in-sample only" offered no way for the clock to start. That is the exact
   gap M-107 exists to close.
2. **The trend_vol row was read by its PF alone.** PF 2.41 at a 23.6% win rate looked
   like the best lead on the board. Nothing on the page said what that PF is made of:
   a 7.8:1 payoff, a negative median trade, a 17-loss streak and a −48.4% drawdown.

## What changed

### `docs/strategy_hub/preregistrations.json` (new)
Two tests filed at 2026-12-03T20:30Z with `forward_start: 2026-12-03`:
`PR-2026-12-03-01` (z_fade lb 200 / th 1.0) and `PR-2026-12-03-02` (lb 200 / th 0.75),
both on the 7-pair FX universe at 3 bps round trip. The gate is fixed in the file:
n ≥ 100 closed forward trades, net > 0 after cost, PF ≥ 1.2, t ≥ 2.24 (two tests in
one family → alpha 0.05/2 two-sided). The file also states the promotion rule: at most
one of the pair may be promoted, and only after it clears the gate on forward data
alone.

### `tools/hub_prereg_forward.py` (new)
Measures only entries **strictly after** each test's `forward_start`, and refuses a
registry whose `forward_start` precedes `registered_at` — a registration that
post-dates its data is the shortlist again, not pre-registration. Writes
`docs/strategy_hub/prereg_forward.json` with closed n, mean, t, PF, win %, max DD,
currently open legs and a verdict (`INSUFFICIENT_N` until the count is reached,
`FORWARD_GATE_PASSED` / `FORWARD_FAILED` after). `--publish-db` upserts the closed
forward trades into `strategy_hub_trades` under agent `prereg` using the hub's existing
idempotent publisher.

### `.github/workflows/strategy-hub-db-publish.yml`
New step "Measure pre-registered forward tests" before the hourly publish, running
`tools/hub_prereg_forward.py --publish-db`. It is `continue-on-error: true`: it is a
sensor, so an unreachable yfinance must not stop the closed-trade publish below it.

### `tools/hub_trade_shape.py` (new)
Decomposes one family's trades and applies rules fixed *before* the numbers:
PF ≥ 1.5 **and** PF without the best 3 trades ≥ 1.2; max drawdown at full size
≤ 25% of the account (else the size is 25/max_dd); forward closed trades ≥ 30.

Result on the lab's trend_vol (sma 100, no vol cap): n 148, WR 23.6%, avg win +15.15%,
avg loss −1.95%, payoff 7.8x, PF 2.41, **PF without the best 3 trades 1.62**, median
trade −1.02%, top 5 trades = 46% of gross profit, max DD −48.4%, longest losing streak
17 (cumulative −43.6%), mean hold 46 d, forward closed 4.

Verdict: **not tradeable as a standalone book — overlay only, maximum size 0.52x.**
The payoff ratio is real (PF stays above 1.2 without the three best trades), but the
drawdown budget and the 4 forward closed trades both fail. The 24% win rate is a
property of the rule, not a bug: what makes it untradeable is that a 17-loss streak
costs 43.6% arithmetically at full size.

### Page (`tools/strategy_hub.py`)
- New **Trade shape** panel after the Path-to-real-money table, rendering
  `trade_shape.json` plus an explicit warning: the lab decomposes its own
  re-implementation, and the hub's closest FUTURES row (`trend_vol_filter`, n=527,
  PF 0.48) **disagrees** with it — so the lab's PF must not be quoted as that row's
  record.
- New **Pre-registered forward tests** panel after the variation lab: gate, start
  date, closed count, open legs, verdict. It states that the runner refuses a start
  earlier than its registration and that an empty row is not a negative result.

## Verified

```
python3 tools/hub_trade_shape.py --family trend_vol --sma 100 --vol-pct 100
  -> not tradeable as a standalone book - overlay only
python3 tools/hub_prereg_forward.py --check
  -> prereg OK: 2 test(s) - PR-2026-12-03-01, PR-2026-12-03-02
python3 tools/hub_prereg_forward.py --publish-db
  -> both INSUFFICIENT_N (0/100); published 0 closed forward trade(s)
python3 tools/strategy_hub.py --check
  -> 150 strategies, 6 agents, 0 errors
python3 tools/strategy_hub.py
  -> wrote strategies.html (613,643 B); page 200 from the local server
node --check <extracted last script> -> js ok
yaml.safe_load(strategy-hub-db-publish.yml) -> ok
```
Screenshots were inspected for both new panels (`/tmp/preregpanel.png`,
`/tmp/prereg_only.png`).

## Limits (stated on the page, not hidden)

- Daily yfinance bars, 3 bps FX / 6 bps futures round trip. This is a re-implementation
  of the published rules, not the original HERMES-01/02 engines or the FU-06 roll series.
- The pre-registered rows start at 0 closed trades today. They will stay
  `INSUFFICIENT_N` for months; that is the design, not a failure.
- The hourly CI step publishes forward trades and state to MySQL but does not rebuild
  the static page (the workflow is `contents: read`), so the page panel refreshes on
  the next local/manual `tools/strategy_hub.py` run.
- The trend_vol shape verdict is computed on the lab's re-implementation. The hub row
  `trend_vol_filter` has its own ledger and its own PF 0.48; the disagreement is
  printed next to the lab's number rather than resolved in its favour.
