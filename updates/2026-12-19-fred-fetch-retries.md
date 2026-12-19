# Strategy Exploration: FRED fetch retries (bond rows emptied by one timeout)

**What was broken**
The 2026-12-19 08:26 EST run went red on the panel-freshness gate: BD-02, BD-04, BD-08 and
BD-10 were all `BLOCKED_ON_DATA TimeoutError` and lost every dated exit (474 closed trades
counted as lost, alongside CR-08). All four rows read FRED series through `fetch_fred()`,
which called `_get()` once with a 30 s timeout and no retry - one transient timeout emptied
the row for the whole run. `data/cache/fred/` is not committed, so every runner retries from
nothing.

**What changed** (`tools/unblock_rules.py`)
- `fetch_fred(series, attempts=3)`: retries with a growing timeout (30/60/90 s) and a short
  backoff, raises the last error only after all attempts, and never writes a partial cache
  file. Also added the missing `import time`.
- Two tests: a flaky endpoint succeeds on the third try with timeouts 30/60/90; a dead
  endpoint raises and leaves no cache file.

**Verified**
`pytest tests/test_unblock_rules_vision_fallback.py tests/test_unblock_rules_always_emits_every_rule.py -q`
in a sandbox of main: 12 passed (10 pre-existing + 2 new).

**What this does NOT fix**
CR-08's latest exit moved 2026-12-08 -> 2026-11-24 because the runner's Binance funding/klines
archive ends earlier than the previous hub's data (fapi is 451-blocked from runners and
`data/cache/funding/` is not committed). That is a separate data-coverage decision; the
freshness gate correctly kept the previous hub.
