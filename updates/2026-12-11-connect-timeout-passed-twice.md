# 2026-12-11 - `connect_timeout` passed twice: the DB tools that never opened a socket

## The defect

`tools/db_env.get_stocks_creds()` returns a kwargs dict that already contains `connect_timeout` (30) and `read_timeout` (60).
Passing either again is a `TypeError`, not a warning:

```
TypeError: pymysql.connections.Connection() got multiple values for keyword argument 'connect_timeout'
```

From `auto-shutdown-monitor` run `48744203140` (conclusion **success**), step *Backfill NULL pnl_pct + closed_at*:

```
2026-12-11T08:23:04.0196372Z TypeError: pymysql.connections.Connection() got multiple values for keyword argument 'connect_timeout'
2026-12-11T08:23:06.1855944Z closed_at backfill: 29118 rows
```

The `29118 rows` is a **second, inline** heredoc that connects by hand. The tool that was supposed to do the work never opened
a socket, and `|| true` reported success.

## Scope, measured rather than assumed

A first sweep flagged 27 sites in 26 files, but that was too broad: passing `cursorclass` or `charset` next to
`**get_stocks_creds()` is **correct** (the dict does not contain those keys) and is used in ~25 places. Walking each call to
its closing paren and looking only for the two timeout keys gives the real set:

| file | keys passed twice |
|---|---|
| `tools/backfill_null_pnl.py` | `connect_timeout` - **already fixed on main by another seat** while this branch was open |
| `tools/ai_tournament/concentration_monitor.py` | `connect_timeout` |
| `tools/per_class_bootstrap_edge.py` | `connect_timeout` |
| `tools/daily_top_picks_filter.py` | `connect_timeout` (inside a `try/except` that silently fell back to a raw env password) |
| `audit_bug_investigation.py` | `connect_timeout`, `read_timeout` |

## The fix

Override the dict instead of re-passing the key, which is the pattern main already uses for `backfill_null_pnl`:

```python
_creds = get_stocks_creds()
_creds["connect_timeout"] = 15
conn = pymysql.connect(**_creds)
```

and for the four-key call in `audit_bug_investigation.py`, a single `creds.update(...)`.

## Also fixed: the HARD_STOP check could not fail

```yaml
# Fail CI if any HARD_STOP sources detected (alert operator)
if grep -q "HARD_STOP" /tmp/monitor_report.txt; then
  echo "::warning::HARD_STOP sources detected — review monitor output above"
```

The comment promises a failing check; the code emitted a warning and nothing exited non-zero. Now `::error title=HARD_STOP::`
plus `exit 1`. Today's monitor output contains no `HARD_STOP` line in the report, so this does not fire now. If a red daily job
is unwanted, revert to a warning - but the comment has to change with it, because it is currently a promise the code does not
keep.

## Verified

```
$ python -m pytest tests/test_no_double_connect_timeout.py -q
3 passed
```

Three cases: the creds dict really does contain both timeout keys (so the old idiom was provably invalid); the double-pass
provably raises `TypeError`; and a repo-wide scan finds **zero** remaining modules that pass a timeout key twice. That scan is
the part that stops this coming back - the first version of it flagged 27 sites and would have been noise, which is why it was
narrowed to the two collision keys with paren-balanced call parsing.

All five edited modules compile. Workflow YAML re-parsed.

## Not claimed
The backfill connecting successfully in CI is not yet observed - the next scheduled run proves that. What is proven is that
every line which raised `TypeError` can no longer raise it, and that the alert now fails when it says it will.
