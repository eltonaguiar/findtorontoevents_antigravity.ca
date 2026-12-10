# 2026-12-10 - portfolios daily EOD died on a MySQL socket that went idle during the price fetch

## What was broken

Scheduled run `48667670019` (`AI-Model Portfolios - Daily EOD`) failed. The log's *last* exception was

```
pymysql.err.InterfaceError: (0, '')
```

which is not the cause - it is the rollback failing. The real error is two frames earlier:

```
pymysql.err.OperationalError: (2013, 'Lost connection to MySQL server during query')
```

Sequence: the run fetches prices for ~2 minutes first (`_coingecko_history failed for SUIUSDT: 429`,
`_stooq_history failed for AGBA: Max retries exceeded` ...), `mysql.50webs.com` closes an idle connection inside that window,
and the first write afterwards is issued on a dead socket. `main()`'s `except` then called `db.rollback()` on the same dead
socket, raising `InterfaceError` and burying the 2013.

## What changed (`tools/portfolios/run_daily.py`)

- `connect_mysql()` keeps its config in `self._cfg` so a connection can be rebuilt.
- `_ensure_alive()` calls `ping(reconnect=True)` before every `execute()` and `commit()`; if the ping itself fails it closes and
  reconnects from `_cfg`.
- `rollback()` swallows its own failure and closes the socket, so a dead connection can no longer replace the real exception
  with `InterfaceError(0, '')`.
- the `except` in `main()` no longer lets a failing rollback mask the original error.

## How it was verified

```
$ python tools/portfolios/run_daily.py --dry-run
[run_daily] mode=DRY-RUN asof=2026-12-10 models=46 picks=7099 net=True
[run_daily] 3 portfolio(s) (3 newly seeded)
[run_daily] SUMMARY  portfolios seeded : 3   NAV snapshots : 3        -> rc 0

$ python -m pytest tests/test_m019_portfolio_mdd.py tests/test_portfolios_prices_atexit.py -q
7 passed / 1 passed
```

The file compiles, the dry-run still produces the same three portfolios and three NAV snapshots, and the two price/portfolio
tests that touch this path still pass.

## Not proven yet
The specific failure needs an idle interval of the same length to reproduce. The fix is the standard remedy for
`wait_timeout` on a long-running job, but the confirmation is the next scheduled `Daily EOD` run; a dry-run cannot prove a
reconnect.
