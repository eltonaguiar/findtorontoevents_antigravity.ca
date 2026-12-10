# `cross-db-audit`: 668 orphaned strategies were an INFO line

## The defect

`tools/cross_db_consistency.py` ends:

```python
log.info("Cross-DB audit done. Orphaned live strategies: %d", n_orphaned)
if not report["summary"]["n_matched"] and n_orphaned > 0:
    log.error("Vacuous audit: matched=0 with %d orphaned live strategies ...")
    sys.exit(1)
```

So the run fails only in the *vacuous* case (nothing matched at all). With 668 orphaned live strategies and a non-empty
match set, the audit logs one INFO line, exits 0, and the workflow reads green. That is the row's `SILENT_FAILURE`:
a large inconsistency is indistinguishable from a clean run.

## Fix

```python
def emit_orphan_annotation(report):
    n_orph  = int(summary.get("n_orphaned_live") or 0)
    n_match = int(summary.get("n_matched") or 0)
    if n_orph > 0:
        print(f"::warning title=cross-db audit: {n_orph} orphaned live strategies::"
              f"{n_orph} production strategies have no backtest coverage (matched={n_match}, ...)")
    else:
        print(f"cross-db audit: no orphaned live strategies (matched={n_match})")
```

A warning, not an error: missing backtest coverage is a data-quality backlog, not a runtime failure. `::warning` is a
GitHub annotation, so it appears on the run page without reddening the job.

Callers who want enforcement get `--max-orphans N`, which exits 1 above a threshold:

```
usage: python -m tools.cross_db_consistency [--max-orphans MAX_ORPHANS]
```

## Verified

| input | result |
|---|---|
| 668 orphaned, matched=10 | `::warning title=cross-db audit: 668 orphaned live strategies::...` |
| 0 orphaned, matched=412 | `cross-db audit: no orphaned live strategies (matched=412)` |
| report with no summary | `cross-db audit: no orphaned live strategies (matched=0)` (no crash) |

`--help` shows the new flag.
