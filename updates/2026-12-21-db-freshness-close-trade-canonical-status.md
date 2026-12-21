# DB Freshness Guardian: `WON` re-seeded by the resolver's preferred close path

**Date:** 2026-12-21
**Workflow:** DB Freshness Guardian (`.github/workflows/db-freshness-guardian.yml`, hourly)
**Failing step:** `Freshness verdict (RED fails, absent DB secrets do not)`

## What was broken

The hourly guard failed 7 times on `main` on 2026-12-21 (runs 50749470746,
50777662915, 50787653197, 50798752547, 50808273988, 50819253358, 50843147004).
Every failure carried the `status_standardization` finding:

```
##[error]DB freshness RED -- genuine staleness in: status_standardization.
  status_standardization: 3 non-canonical status row(s) in trading_picks (WON=3)   # 07:52Z..12:52Z
  status_standardization: 2 non-canonical status row(s) in trading_picks (WON=2)   # 16:24Z
```

Two runs (13:52Z, 14:52Z) additionally reported `live_picks: minutes_stale=396.7 / 456.8
(last=2026-12-21 07:16:28)`. See "Upstream finding: live_picks" below.

The guard itself behaved exactly as described: `WON` is outside the canonical vocabulary
(`CANONICAL_STATUSES = {TP_HIT, SL_HIT, LOST, EXPIRED, TIME_EXIT, ACTIVE, OPEN}` in
`tools/db_freshness_check.py`, mirrored in `tools/db_health_check.py` and
`tools/standardize_statuses.py`), the report carries real staleness data (no `error`
key), so `tools/db_freshness_verdict.py` correctly failed the job. This is a
data-quality bug in a writer, not a guard bug, and `WON` is not a missing vocabulary
entry: `tools/standardize_statuses.py` defines it as a legacy synonym
(`WON -> TP_HIT (pnl>0) / LOST (pnl<=0)`).

## Root cause

`audit_trail/mysql_client.py::mysql_close_trade` — the "canonical close API" — mapped
every profitable close to the legacy label `"WON"` (`_status = "WON"`), and only the
resolver's *fallback* path had been canonicalized earlier
(`alpha_engine/outcome_resolver.py::canonical_status_for_pick`, whose own docstring
names `status="WON" + exit_reason="TP_HIT_RESOLVED"` as the recurring cause).

The resolver runs the **preferred** path unconditionally on every non-dry-run pass:

```
alpha_engine/outcome_resolver.py:2812
    report["trading_picks_mysql_updates"] = _sync_resolved_to_mysql_trading_picks(resolved)
alpha_engine/outcome_resolver.py:2183
    affected = _mysql_close_trade(symbol=..., direction=..., exit_price=...,
                                  exit_reason=pick.get("exit_reason"), pnl_pct=...)
audit_trail/mysql_client.py
    UPDATE trading_picks SET status=%s, exit_price=%s, pnl_pct=%s, closed_at=%s, exit_reason=%s
```

`live_trading_bot.py:571` closes through the same API.

Evidence in the production table (read-only query, 2026-12-21 ~16:30Z, rows closed in
the previous 30h):

```
('TP_HIT', 'TP_HIT_RESOLVED (STATUS_STANDAR', 1)
('TP_HIT', 'PRICE_RESOLVED (STATUS_STANDAR',   7)
```

`STATUS_STANDARDIZED` is the `exit_reason` stamp `tools/standardize_statuses.py
--apply` writes when it rewrites a legacy status, and `TP_HIT_RESOLVED` /
`PRICE_RESOLVED` are the resolver's exit reasons. These rows were `status='WON'`
until the hourly sweep (`mysql-trading-sync.yml`, step `python
tools/standardize_statuses.py --apply`) converted them. The sweep runs at :54 and
the guard at :01, so whenever a resolver pass lands between the two, the guard
sees 2-3 fresh `WON` rows and the count only ever moves down when the sweep catches
up — never to zero at the guard's sampling moment. When the sweep's own run is
starved (see below), the rows persist for the full cycle.

## What changed

`audit_trail/mysql_client.py`

- New pure helper `canonical_close_status(reason, pnl, on_contradiction=None)`
  that returns a value from `CANONICAL_STATUSES`, using the same rule the resolver's
  fallback already applies (`canonical_status_for_pick`), so both writer paths agree:
  - TP reason, `pnl < 0` → `LOST` (contradiction; the pnl sign wins), otherwise `TP_HIT`
  - SL reason, `pnl > 0` → `TIME_EXIT` (contradiction; a profitable close with no
    TP reason is not a confirmed TP hit), otherwise `SL_HIT`
  - `TIME_EXIT` / `MAX_HOLD` / `EXPIRED` / `FORCE_CLOSED_TOXIC` → `EXPIRED`
  - any other reason: `pnl > 0` → `TIME_EXIT`, `pnl < 0` → `LOST`, `0`/`NULL` → `EXPIRED`
- `mysql_close_trade` now calls the helper instead of its inline `WON`/`LOST`/`EXPIRED`
  block. The contradiction warning is kept (passed in as `on_contradiction`).
  Nothing else in the function changed: the pnl-from-prices fill, `closed_at`
  normalisation, the `UPDATE ... WHERE symbol=%s AND direction=%s AND status IN
  ('OPEN','ACTIVE','CLOSED','FLAT') ORDER BY created_at DESC LIMIT 1` statement and
  its parameter order are untouched.

No change to `tools/db_freshness_check.py`, `tools/db_freshness_verdict.py` or the
workflow: the guard's vocabulary is correct and the verdict logic is correct.

### Existing `WON` rows

No manual data change is required. The repo's established mechanism already
converts legacy statuses every hour: `mysql-trading-sync.yml` runs
`python tools/standardize_statuses.py --apply` (pnl-sign-correct mapping, dry-run
available by dropping `--apply`). At the time of writing a read-only query returned
zero rows with a non-canonical status:

```sql
SELECT status, COUNT(*) FROM trading_picks
WHERE status IS NULL OR status NOT IN ('TP_HIT','SL_HIT','LOST','EXPIRED','TIME_EXIT','ACTIVE','OPEN')
GROUP BY status;   -- 0 rows
```

With the writer fixed, no new `WON` rows are created, so the sweep has nothing left
to chase. Should any legacy rows appear from another source, the equivalent
one-shot statement (not run here; prefer the script above) is:

```sql
UPDATE trading_picks SET status='TP_HIT',    exit_reason=CONCAT(exit_reason,'|STATUS_STANDARDIZED') WHERE status='WON' AND pnl_pct > 0;
UPDATE trading_picks SET status='LOST',      exit_reason=CONCAT(exit_reason,'|STATUS_STANDARDIZED') WHERE status='WON' AND (pnl_pct <= 0 OR pnl_pct IS NULL);
```

## Upstream finding: `live_picks` (no code change in this PR)

`live_picks` measures `MAX(created_at)` over `status IN ('OPEN','ACTIVE')` in
`trading_picks` — i.e. "when was the last new live pick created". Those rows are
written by `alpha_engine/mysql_trading_sync.py` (workflow `mysql-trading-sync.yml`,
cron `54 * * * *`), which copies the scanners' live picks (e.g. `luxalgo_filters`,
`copy_trader_polymarket`, `multi_asset_copytrader`) into the table.

Runs of that producer on 2026-12-21 (`gh run list --workflow mysql-trading-sync.yml`):

```
50765020944  08:58Z  cancelled
50775295408  09:58Z  cancelled
50785504870  10:58Z  cancelled
50795508744  11:58Z  success
50805776410  12:58Z  cancelled
50816584059  13:58Z  cancelled   (created 13:58:21Z, updated 14:58:28Z, no jobs ever started)
50828175592  14:58Z  success
50840181540  15:58Z  pending -> job "sync" queued at 16:30Z
```

The cancelled runs sat in the queue for the full hour and were cancelled without
a job ever starting; the workflow's `concurrency.cancel-in-progress` is `false`, so
these were not pre-empted by a newer run. [INFERENCE] the self-hosted runner
(`runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`) had no free slot
during those hours. The 14:58Z success is the catch-up that produced the OPEN rows
with `created_at` 14:36 (`luxalgo_filters`) visible in the table, after which the
16:24Z guard run no longer reported `live_picks` RED.

This is a runner-capacity / scheduling problem for `mysql-trading-sync.yml` (and
every other workflow that shares that runner label), not a bug in the writer
or in the guard. It is left for the owner; the guard's `live_picks` threshold
(RED > 6h without a new pick) is doing what it is meant to do.

## How verified

- `python -m pytest tests/test_mysql_close_trade_canonical_status.py -q` — 83 passed
  (new file; pure helper over 18 exit reasons x 4 pnl values, plus
  `mysql_close_trade` end-to-end with `_execute_with_retry` monkeypatched to capture
  the `status` parameter — no DB).
- The same `mysql_close_trade` calls against the pre-fix module emitted
  `TP_HIT_RESOLVED +3.0 -> WON` and `PRICE_RESOLVED +1.1 -> WON`; with the fix
  they emit `TP_HIT` and `TIME_EXIT`.
- `python -m pytest tests/test_mysql_sync_live_status_open.py
  tests/test_at_raw_picks_open_status_2026_10_18.py -q` — 14 passed (existing
  status-handling tests unaffected).
- `python -c "import ast; ast.parse(open('audit_trail/mysql_client.py').read())"`;
  file keeps CRLF line endings (0 bare LF).
