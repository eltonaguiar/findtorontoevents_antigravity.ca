# 2026-12-11 - `connect_timeout` was passed twice, so four DB tools never connected

## The defect

`tools/db_env.get_stocks_creds()` returns a kwargs dict that **already contains** `connect_timeout` (30) and `read_timeout`
(60). Four modules then did:

```python
pymysql.connect(**get_stocks_creds(), connect_timeout=15)
```

which is a `TypeError`, not a warning:

```
TypeError: pymysql.connections.Connection() got multiple values for keyword argument 'connect_timeout'
```

From `auto-shutdown-monitor` run `48744203140` (conclusion **success**), step *Backfill NULL pnl_pct + closed_at*:

```
2026-12-11T08:23:04.0195758Z     return pymysql.connect(
2026-12-11T08:23:04.0196372Z TypeError: pymysql.connections.Connection() got multiple values for keyword argument 'connect_timeout'
2026-12-11T08:23:06.1855944Z closed_at backfill: 29118 rows
```

The `29118 rows` on the next line is a **second, inline** heredoc that connects by hand - it succeeded while the tool that
was supposed to do the work never opened a socket. Both were wrapped in `|| true`, so the step reported success.

Affected call sites:

| file | shape |
|---|---|
| `tools/backfill_null_pnl.py` | `**get_stocks_creds(), connect_timeout=15, cursorclass=DictCursor` |
| `tools/ai_tournament/concentration_monitor.py` | `**get_stocks_creds(), connect_timeout=15` |
| `tools/per_class_bootstrap_edge.py` | same |
| `tools/daily_top_picks_filter.py` | `**get_stocks_creds(), connect_timeout=20` inside a `try/except` that fell back to a raw env password |

## The fix

A merge-safe helper in `tools/db_env.py`, so the shape cannot recur:

```python
def connect_stocks(*, connect_timeout=None, cursorclass=None, **overrides):
    kwargs = get_stocks_creds()
    if connect_timeout is not None:
        kwargs["connect_timeout"] = connect_timeout
    if cursorclass is not None:
        kwargs["cursorclass"] = cursorclass
    kwargs.update(overrides)
    return pymysql.connect(**kwargs)
```

`backfill_null_pnl.connect()` now calls it directly. The other three sites use the explicit merge form
`pymysql.connect(**{**get_stocks_creds(), 'connect_timeout': N})`, which preserves each caller's intended timeout and cannot
double-pass a key.

## Also fixed in the same workflow

The step that was supposed to alert on a hard stop never could:

```yaml
# Fail CI if any HARD_STOP sources detected (alert operator)
if grep -q "HARD_STOP" /tmp/monitor_report.txt; then
  echo "::warning::HARD_STOP sources detected — review monitor output above"
```

The comment promises a failing check, the code emits a warning, and nothing exits non-zero. It is now `::error::` + `exit 1`,
matching the documented intent. Current monitor output ("Auto-Shutdown Monitor — 37 sources checked", no `HARD_STOP` line in
`/tmp/monitor_report.txt`) means this will not fire today; if a red daily job is unwanted, change one line back to a warning -
but then the comment above it must change too, because it is currently a promise the code does not keep.

The backfill step no longer swallows its own failure either: it captures output and emits
`::warning title=pnl-backfill::... failed - NULL pnl_pct rows were NOT backfilled` with the last lines, while still letting the
monitor run afterwards.

## Verified

```
$ python -m pytest tests/test_db_env_connect_stocks.py -q
4 passed
```

The four cases are: the creds dict really does contain `connect_timeout` (so the old idiom was provably invalid); the old idiom
provably raises `TypeError` (pinned so it cannot return silently); `connect_stocks` applies the caller override exactly once and
keeps every other key; and with no override the creds' own timeout wins. YAML re-parsed after the workflow edit.

## Not claimed
The backfill has still not been *observed* connecting in a CI run - that needs the next scheduled run. What is proven here is
that the code path that raised `TypeError` on every run can no longer raise it, and that a failure is now visible instead of
being reported as success.
