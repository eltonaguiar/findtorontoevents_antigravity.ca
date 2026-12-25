# hub_vintage_guard: id-less rows no longer disable the row-set check; expired rows and rolling publishers are not reversions (#2745)

**Date:** 2026-12-25 (measured 2026-12-25 UTC)
**Issue:** eltonaguiar/findtorontoevents_antigravity.ca#2745 (Card Home-145)
**Follows:** PR #2742 (merged as `16c1b2f7bbce`, review comment
https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/2742#issuecomment-8054133510)
**Files:** `tools/hub_vintage_guard.py`, `tests/test_hub_vintage_guard.py`

## What was broken

`tools/hub_vintage_guard.py` (merged in #2742) added a row-set reversion check for
whole-file JSON publishers such as `alpha_engine/data/active_picks.json`. On `main`
at `16c1b2f7`:

1. **Defect 1 - the row-set check was a no-op on the real file.**
   `_row_keys()` returned `None` for the WHOLE file as soon as one row had no
   `ROW_ID_KEYS` value and no `ticker|date`. Real `atr_percentile_gate_scanner`
   rows (`alpha_engine/proven_edge_strategies.py`, only `symbol`/`strategy`/
   `source_system`/`entry_price`/`direction`) trigger that:
   - PR #2742 head `alpha_engine/data/active_picks.json`: 4/52 such rows -> `_row_keys()` is `None`.
   - Incident commit `51f8bef9671c`: 26/93 such rows -> `_row_keys()` is `None`.
   - Real-data repro (origin=`51f8bef9671c`, local=`51f8bef9671c^`): rc 0, stdout `''`, stderr `''`.
   - The #2742 test gave every row an `id` (including `atr-%02d`), so it could not catch it.

2. **Defect 2 - `dropped` ignored expiry.** `dropped = len(set(remote) - set(local))`
   counted every removed row regardless of freshness, so a legitimate publisher that
   prunes expired rows (`active_picks_store.merge_write prune_expired=True`, used by
   `copy-trader-intelligence.yml` Step 3) was refused as a reversion. Reproduced on
   origin `c2eddcc936` (67 rows) vs `13bc2b98da` (60 rows, the outcome resolver's
   prune): old guard printed `skip ...: working copy drops 8 row(s)`.

3. **Smaller findings from the same review**
   - `:137-138`: `if k in row` accepted a present-but-null/empty id as identity
     `"None"`/`""`, collapsing every such row into one key.
   - `:139-140`: the `ticker|date` composite collided across strategies sharing
     ticker+date, and `ticker: null`/`date: null` became `"None|None"`.
   - `:149-153,179-182`: resurrection stamps and row stamps only read `MARKER_KEYS`,
     so rows carrying only `created_at`/`timestamp` got stamp `None`.
   - `:343-348`: `stale_json_paths` `continue`d before the row-set check when either
     side had no `MARKER_KEYS` value, so marker-less files never reached it.

## What changed in `tools/hub_vintage_guard.py`

- **Row identity per row, not per file.** `_row_identity()` uses the repo's identity
  convention, `alpha_engine/active_picks_store.pick_identity` (explicit id, else
  `source_system|strategy|symbol|direction|price`), appending normalised
  `ticker`/`date` for non-pick list publishers. A present-but-null/empty id is
  ignored. Rows with no id and no composite field are skipped individually in
  `_index_rows()`; the file is only unjudgeable when it is not a list of objects or
  not one row can be identified. This fixes Defect 1 and the null-id and
  ticker/date-collision findings.
- **Expired rows are not drops.** `row_is_expired()` delegates to
  `alpha_engine.prune_active_picks.is_expired`, the single source of truth the
  pruner and `active_picks_store` use. Dropped rows the pruner would expire are
  excluded from the dropped count. This fixes Defect 2.
- **Rolling publishers are not reversions.** `_row_is_superseded()` excludes a
  dropped live row when the local copy added rows that are at least as new in every
  stamp field the dropped row carries (bybit/coinglass/momentum batch files replace
  their whole batch with a newer one). A stale overlay drops rows newer than what it
  carries: the incident `51f8bef9671c` dropped rows stamped 21:19Z while its newest
  added row was 19:03Z. A drop with no added rows, or whose dropped row is newer than
  anything added, still counts.
- **All lifecycle stamps date a row.** `ROW_STAMP_KEYS` is `last_checked`,
  `created_at`, `discovered_at`, `timestamp`, `entry_time` - the same stamps
  `prune_active_picks.is_expired` reads. Fixes the resurrection-stamp finding and
  lets `created_at`/`timestamp`-only rows be counted.
- **Marker-less files reach the row-set check.** `stale_json_paths()` now always
  tries the row-set verdict when the marker comparison did not already refuse the
  copy, instead of `continue`-ing on a missing marker. Fixes the `:343-348` finding.
- `row_set_reversion(local_raw, remote_raw, now=None)` gained an optional `now` so
  expiry is testable deterministically; it defaults to the current UTC time.

## Verification

- `python -m pytest -q tests/test_hub_vintage_guard.py` (Python 3.11.9, pytest 9.2.0):
  **15 passed** (was 10 at #2742 head; 5 new tests).
- `python -m pytest -q tests/test_safe_commit_push_hub_guard.py`: **3 passed**.
- Real-data repro, fresh temp repo, origin=`51f8bef9671c`, local=`51f8bef9671c^`,
  `--stale-paths --json-file alpha_engine/data/active_picks.json`:
  - old guard (origin/main `16c1b2f7`): rc 0, stdout `''`, stderr `''`
  - new guard: rc 0, stdout `'alpha_engine/data/active_picks.json\n'`, stderr
    `'hub-vintage-guard: skip alpha_engine/data/active_picks.json: working copy drops 28 row(s) origin/main still holds and resurrects 39 row(s) it deleted\n'`
- Real-data prune repro, origin=`c2eddcc936` (67 rows), local=`13bc2b98da` (60 rows):
  - old guard: skipped with `working copy drops 8 row(s)`
  - new guard: rc 0, stdout `''`, stderr `''` (prune allowed)
- New regression tests:
  - `test_unidentified_rows_do_not_disable_the_row_set_check` - rows shaped
    like `atr_percentile_gate_scanner` (only `symbol`/`strategy`/`source_system`/
    `direction`/`entry_price`, no id) do not disable the check; the reversion is
    still detected via both the direct API and the CLI.
  - `test_pruning_expired_rows_is_not_a_reversion` - a pruned copy (expired row
    gone) is allowed; dropping a live, newer row alongside the prune is still caught.
  - `test_null_or_empty_id_falls_back_to_composite_not_the_string_none`
  - `test_ticker_date_composite_does_not_collide_across_strategies`
  - `test_created_at_and_timestamp_rows_are_dated_and_judged` - includes a
    marker-less file reaching the row-set check through `stale_json_paths`.
