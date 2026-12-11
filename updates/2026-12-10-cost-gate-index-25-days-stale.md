# `after_cost_net_per_trade` is null on all 3,500 rows: its index has been stale for 25 days

## What the page carries

`/audit`'s payload stamps `after_cost_net_per_trade` on every pick. Measured against the live payload
(`findtorontoevents.ca/audit/data/dashboard_data.json`, `generated_at 2026-12-10T05:01:35Z`, 28.9 MB):

```
after_cost_net_per_trade present on 3500 rows, non-null/non-zero: 0
```

Every row is `None`. The one field that would answer "is this profitable after costs" is dead.

## Why

`audit_trail/dashboard_generator.py` stamps it from a strategy-level index, then falls back to
`tools/per_class_cost_gate.stamp_class_after_cost`. That fallback reads `config/per_class_cost_gate.json` through
`load_index()`, which returns `{}` when the file is older than **`MAX_INDEX_AGE_HOURS = 25.0`**.

```
config/per_class_cost_gate.json   generated_at: 2026-11-14T21:31:45Z     (609.9 h old)
```

**Nothing in `.github/workflows/` mentions `per_class_cost_gate`** - `git grep` over the workflow directory returns zero
files. The index was built by hand once on 2026-11-14 and never refreshed, so the fallback has been a no-op for 25 days.

The code even documents the failure: *"all 3,500 closed rows in the live payload carried after_cost_net_per_trade=None, so
the field the HC after-cost gate reads was dead in production"* - and the remedy it added has the same hole.

## Two consequences, and why this did not ship a refresh

1. `after_cost_net_per_trade` stays null, so the page cannot show net-of-cost performance.
2. `tools/hc_gates_python.py:461` calls `passes_per_class_cost_gate(pick)`, and `load_index()` failing open means **the
   per-class cost gate has been silently disabled** for the same 25 days - every pick passes it.

Rebuilding the index from today's payload was measured, not guessed:

```
$ python3 tools/per_class_cost_gate.py --build --input <live payload>
generated: 2026-12-10T07:26:48Z
class         n    mean%   cost%  3x_cost%   mult     net%  verdict
BOND         36   -0.126   0.050     0.150  -2.52   -0.176  BLOCK (below_3x_cost)
COMMODITY     5    2.059   0.150     0.450  13.72    1.909  BLOCK (insufficient_sample)
CRYPTO / EQUITY / ETF / FOREX                                  BLOCK (below_3x_cost)
```

So a refresh would populate the field **and block every class**, emptying the High Conviction feed. That is a product
decision, not a maintenance edit - shipping it silently would be worse than the bug.

## What shipped instead (PR)

One report-only step in `audit-dashboard.yml`, immediately after payload generation:

```
cost-gate index: STALE - generated_at 2026-11-14T21:31:45Z (609.9h old, limit 25h)
::warning title=cost-gate index is 610h stale::after_cost_net_per_trade is null on every row and
passes_per_class_cost_gate fails open. Refreshing needs a decision: rebuilding from today's payload marks
every class below_3x_cost, which would block the High Conviction feed.
```

No behaviour change: it reads the file, reports the age, and exits 0. Verified against the real stale file (rc 0,
`STALE`), a fresh timestamp (rc 0, `fresh`), and a corrupt file (`::warning ... unreadable`, rc 0).

## The decision this leaves

Refresh `config/per_class_cost_gate.json` inside `audit-dashboard.yml` (one `--build` step before the commit, so the
index rides along and stays inside the 25h window) and accept that the cost gate starts blocking - or change
`MAX_INDEX_AGE_HOURS` / the 3x rule. Both are operator calls; the warning now makes the choice visible on every regen
instead of never.
