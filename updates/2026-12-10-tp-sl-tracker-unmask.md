# `claude-gainer-tracker`: the mask that turned every crash into "no active picks"

## What was wrong

Step 1 of `claude-gainer-tracker.yml` ran:

```bash
python tp_sl_tracker.py || echo "No active picks to track"
```

`tp_sl_tracker.py` already handles the empty book by itself - `run_tracker()` prints
`[INFO] No active picks to track` and returns normally (lines 526-530), exit 0. Observed in run
`48441236402` at 00:37:36Z: the script's own message, and the shell's `||` branch never taken.

So the `|| echo` could only ever fire when the script **failed** - an import error, a missing file, a dead price
API - and when it did, it printed "No active picks to track" and the step exited **0**. A tracker that had stopped
resolving picks (so TP/SL never triggers, the closed book never grows, and `claude_performance.json` never updates)
would look exactly like a tracker with nothing to do.

That is the same shape as the empty-book defect fixed in `live_scanner.py` on 2026-12-10: a green run whose output is
empty, with no way to tell the two apart.

## What changed

The `|| echo` is gone, replaced by a comment explaining why a non-zero exit is meaningful here. Nothing else in the
workflow is touched: the `cp ... 2>/dev/null || true` lines are genuinely optional (the files may not exist on a first
run) and the notification steps' `|| true` masks a Discord post, not a data path.

## Verification

- `yaml.safe_load` parses.
- Dispatched on the branch before merge; the run must show the same `[INFO] No active picks to track` line coming from
  the **script** and the step concluding success. If the script is in fact crashing today, this change turns it red -
  which is the intended outcome and the point of the change.

## Risk

If `tp_sl_tracker.py` currently exits non-zero for a benign reason, this makes the workflow fail loudly. That is
deliberate: the corpus has three instances of a workflow that reported success while doing nothing, and each cost hours
of "why is this data not moving" before anyone found it.
