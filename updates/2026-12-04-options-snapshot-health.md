# OPTIONS snapshot health sidecar — 2026-12-04

## What was missing

The OPTIONS backlog needs an honest local snapshot inventory before a future
source/archive design. Existing generator output alone does not establish
source quote freshness or real historical coverage. The inspected generator
(`tools/generate_option_chains.py` in the main checkout, not tracked in this
worktree) writes `docs/strategy_hub/option-chain/intraday/<SYMBOL>.json`.
Sampled MSFT and XLF contain `symbol`, date-only `expiry`, `calls`, `puts`,
`openInterest`, and `generated_at`; BTCUSDT adds a synthetic spot-chain note.
`generated_at` is creation time, **not** a source quote timestamp. The
generator has import-time directory writes and was not imported or run.

## Change and scope

`tools/options_snapshot_health.py` is an opt-in, read-only local sidecar. It
does not acquire or refresh data, make network requests, change production, or
modify input files. It emits JSON and exits 0 only for `CURRENT_NONEMPTY`; all
other states exit 1. Its default path is resolved from its own worktree. Supply
`--directory PATH`, `--as-of 2026-12-04T16:00:00Z`, and optionally repeat
`--expect MSFT.json` to explicitly require files. `--max-age-hours` defaults to
24 as a configurable diagnostic threshold, not a claim about a provider's
cadence. Select a threshold appropriate to the source.

The checker counts synthetic and non-synthetic files/rows, finite positive
non-crossed bid/ask plus positive finite `openInterest`, expired rows and
date-level usable rows. A synthetic marker is `synthetic: true` or a note
containing "synthetic"; remaining generator-shaped files are classified
"real" by exclusion, **not** independently verified provenance. Synthetic
files never satisfy the real-feed condition. Missing expected files, unreadable
or malformed snapshots, and missing/unreadable directories are `FAILED`;
empty and synthetic-only directories are `UNKNOWN`. Any malformed file fails
the aggregate; for real files `UNKNOWN`, `STALE`, and `CURRENT_EMPTY` take
precedence over `CURRENT_NONEMPTY`. Synthetic-only timestamps do not determine
the real-feed state.

Freshness uses only a declared, timezone-aware `source_as_of` ISO timestamp;
missing, naive, invalid or future timestamps are `UNKNOWN`. It is not inferred
from `generated_at`, file modification time, or the evaluation clock. The
actual sampled generator snapshots lack `source_as_of`, so they cannot prove
freshness. Date-only expiry is compared to the UTC evaluation date: the expiry
day is treated as not yet expired for inventory purposes, not as evidence of
an executable intraday quote. Neither open interest recency nor exchange
provenance is independently verified.

Snapshot health is separate from readiness, historical depth, executable
valuation, and trading edge. No scheduled job or source promotion is added.
**Future wiring plan:** after ownership agreement, consider calling this
diagnostic from `tools/generate_option_chains.py` `main` as an explicit
diagnostic, without altering refresh/acquisition behavior. This is not wired
now.

## Verification

From the isolated worktree:

- `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q tests/test_options_snapshot_health.py --tb=short` — 26 passed. The initial focused test run failed because the checker did not exist; later edge-case tests also failed before their fixes.
- `python3 tools/options_snapshot_health.py --help` — exit 0.
- `python3 tools/options_snapshot_health.py --directory ./nonexistent-options-fixture --as-of 2026-12-04T16:00:00Z` — exit 1, JSON `FAILED` with a missing/unreadable directory error.
- `python3 tools/options_snapshot_health.py --as-of 2026-12-04T16:00:00Z` — exit 1, JSON `FAILED`, with the default path correctly rooted in this worktree; the directory is absent here.
- Parent verification: `python3 -m pytest -q tests/test_options_snapshot_health.py`
  — 26 passed.
- Parent real-input check:
  `python3 tools/options_snapshot_health.py --directory /home/eaguiar2015/findtorontoevents_antigravity.ca/docs/strategy_hub/option-chain/intraday --as-of 2026-12-04T16:00:00Z`
  — expected exit 1, JSON `UNKNOWN`. Inventoried 16 files (14 classified real,
  2 synthetic), 2,959 real rows and 44 synthetic rows; one row passed quote/OI
  checks. Source freshness was not established. SHA-256 hashes of all 16 inputs
  were identical before and after the command. No snapshots were refreshed.
