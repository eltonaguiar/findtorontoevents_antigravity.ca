# Sports CLV Closing Capture: Freshness Gate Without Flapping Red During No-Game Gaps

## Change Summary

The freshness gate previously flipped **RED** every run when no closable games were available
(NHL/NBA holiday break), even though the capture step was completing successfully with
`events_in_window=0, captured=0, rows_written=0`. This caused unnecessary alert fatigue and
masked a genuine writer-failure scenario.

### What Changed

1. **Freshness script** (`live-monitor/sports_clv_freshness.py`) now accepts a `--report`
   flag pointing to the capture artifact (`sports_clv_capture_last.json`). When a report is
   available, the gate distinguishes three scenarios:

   | DB Row Count | events_listed | events_in_window | Verdict | Action |
   |---|---|---|---|---|
   | Fresh (\>=1) | — | — | **pass** | Normal |
   | Stale | **0** | — | **fail** | Odds feed / event universe dead |
   | Stale | **>0** | **>0** | **fail** | Writer dead, events should have been captured |
   | Stale | **>0** | **0** | **pass** + `::warning` | No closable events right now (e.g. holiday); names next event if available |

2. **Workflow** (`.github/workflows/sports-clv-closing-capture.yml`) now:
   - Declares `needs: capture` on the freshness job
   - Downloads the `sports-clv-capture` artifact via `actions/download-artifact`
   - Passes the report path as `--report ./capture-artifact/sports_clv_capture_last.json`
   - Preserves the existing `ENABLED` variable for schedule gating

3. **Fail-closed behavior**: When the capture report or DB credential is unavailable,
   the gate falls back to the original behavior (fail if stale, pass if fresh, error if unknown).

### Decision Logic

```
freshness_from_report(counts, report):
    n = DB row count in last 25h
    events_listed = report.events_listed
    events_in_window = report.events_in_window

    if n >= 1:            # DB is fresh
        return fresh (no change)
    
    if events_listed == 0:
        # Odds feed has no events at all
        return stale + error "odds feed / event universe appears dead"
    
    if events_listed > 0 and events_in_window == 0:
        # Events exist but none are within the 15-min close window
        # (e.g. holiday break, no games scheduled)
        if next_event_utc in report:
            warn + pass, naming next_event_utc
        else:
            warn + pass, "no closable events available at this time"
    
    # events_in_window > 0 but rows < 1
    return stale + error "writer appears dead, not just idle"
```

### Backward Compatibility

- Without `--report`, the script behaves exactly as before (pure DB count, fail-closed)
- All 7 existing unit tests continue to pass unchanged
- The `evaluate()` pure function is unchanged and still testable in isolation

### Issue Reference

This change addresses [issue #2576](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/2576):
*Stop the freshness gate from flapping RED during no-game gaps while still catching a silent writer failure.*
