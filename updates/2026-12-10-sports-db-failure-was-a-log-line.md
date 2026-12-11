# The sports feed was empty because a MySQL 1045 was only a log line

## The chain, measured

1. `ops-db-egress-probe.yml` runs on the self-hosted gx10 runners. This morning: three dispatches with
   `DB_USER=ejaguiar1_stocks` printed `LOGIN: OK` / `CURRENT_USER() = ejaguiar1_stocks@%`; one with
   `DB_USER=ejaguiar1_sportsbet` printed `LOGIN: FAIL` and
   `1045 (28000): Access denied for user 'ejaguiar1_sportsbet'@'142.181.219.3' (using password: YES)`.
   Same server, same runner, same minute - the difference is the account's GRANT.
2. `alpha_engine/sports_edge_finder.py::_db_conn` caught that error and `logger.error`-ed it, then returned `None`.
   `_fetch_odds_from_db` turned `None` into `[]`, and `scan_for_edges` logged
   **"No odds rows from DB; edges empty."** - the same message an empty table produces.
3. `alpha_engine/sports_betting_edge.py::main()` ended with `return 0` unconditionally, so the workflow stayed green.

Result: no sports row anywhere on `/audit` - `picks.active` 0/9, `picks.recent_closed` 0/3,500, `picks.active_raw` 2/4,897
(both gate-rejected). An entire asset family contributes nothing, and nothing in any run said so.

## Fix (repo side, this PR)

- `SportsEdgeFinder._db_conn` records `self.db_error` (and distinguishes `pymysql not installed`).
- `sports_betting_edge_scanner` carries it into `results["db_error"]`.
- `main()` prints `::error title=sports odds DB unreachable::<message> - value bets and arbitrage were not computed`
  and `[edge-scan] DB unreachable: ...`, and reports `[edge-scan] DB reachable` otherwise.
- `--strict-db` opts into `exit 2`; the default stays `exit 0`, because a data-availability problem should be **visible**,
  not silently fatal. `::error` is an annotation, not an exit code.

## Verified locally against the live failure

```
rows: 0
db_error: '(1045, "Access denied for user 'ejaguiar1_sportsbet'@'142.181.219.3' (using password: YES)")'

$ python -m alpha_engine.sports_betting_edge --no-arb
[edge-scan] PM signals: 45
[edge-scan] Value bets: 0
::error title=sports odds DB unreachable::(1045, "Access denied for user 'ejaguiar1_sportsbet'@'142.181.219.3' ...")
[edge-scan] DB unreachable: ...
rc=0

$ python -m alpha_engine.sports_betting_edge --no-arb --strict-db
rc=2
```

Prediction markets still return 45 signals, so the module degrades rather than dying - it just says why now.

## What this does not fix

The GRANT itself. `ejaguiar1_sportsbet` needs
`GRANT SELECT ON ejaguiar1_sportsbet.* TO 'ejaguiar1_sportsbet'@'%';` (matching how `ejaguiar1_stocks` is provisioned) or
the runner egress named explicitly. Until that is done, every run of this module will now carry a visible `::error`
annotation instead of a green step - which is the point.
