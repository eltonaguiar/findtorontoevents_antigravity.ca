# `Cross-System Signal Aggregator`: the forward-test tracker could fail silently

## The step

```yaml
- name: Forward-test top picks
  run: |
    echo "Tracking top-scoring picks for forward testing..."
    python -m cross_aggregation.forward_test_tracker || echo "Forward test tracking failed (non-fatal)"
  continue-on-error: true
```

Two masks, and note the key order - `continue-on-error` sits **after** `run:`, which is why the first three attempts to
remove it (scanning only the header above `run:`) did not find it.

This is the ledger that records whether the top-scoring picks would actually have won. A crashed tracker and a tracker that
found nothing to resolve both produced `success`.

## What the tracker reports (run 48480950921, live)

```
FORWARD-TEST TRACKER
New captured:   0
Open/tracked:   9
Total tracked: 309  Active: 9
Won: 59  Lost: 146  Expired: 95
Overall WR: 28.8%
Fresh WR:   28.8%  (n=309)
```

**28.8% across 205 decided picks** (59 won / 146 lost; 95 expired unresolved). That is the forward-test number, independent
of the closed ledger's 39.6% - and it is worse.

## Fix

Both masks removed; a non-zero exit now emits
`::error title=forward-test tracker failed::... the forward-test ledger did not advance` and fails the run.

The step was verified healthy on the live run first, so this changes nothing while the tracker works.

## Why failing loudly matters here more than elsewhere

The workflow runs every 30 minutes (`31,1 * * * *`, 48 runs/day). A silent failure would mean 48 green runs a day while the
forward-test ledger - the only honest score the system has - quietly stopped advancing. That is the failure mode the corpus
exists to catch: not a red run, a green one that means nothing.

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 3 | **2** |
| blocking violations | 10 | **9** |
| aggregate score | 97.9 | **98.0** |
