# Copy-trader picks were deleted by the pruner one minute after merging (2026-12-06)

## Symptom

Copy-trader's workflow was green, merged 50 picks into `alpha_engine/data/active_picks.json`
(`Merged 50 copy trader picks into alpha engine (57 total)`), and yet the file held zero
`copy_trader_*` picks minutes later. Counted by commit:

| Time (UTC) | Commit | total | `copy_trader_*` |
|---|---|---|---|
| 02:17:07 | Copy trader intelligence scan | 57 | **50** |
| 02:48:14 | Auto-update | 78 | **48** |
| 02:54:51 | Enhanced ML | 67 | **48** |
| 02:56:44 | `auto: outcome resolver - resolved 0 picks` | 20 | **0** |
| 02:58:06 | `ALPHA ENGINE` | 16 | **0** |

Every producer reported success. The picks were not rejected by a gate — they were **archived
as expired** by `alpha_engine/prune_active_picks.py` in `635d89feaa28`.

## Root cause

`prune_active_picks.is_expired()` decides a pick is stale from
`timestamp` (falling back to `created_at`/`entry_time`) plus a per-asset hold window
(CRYPTO = 48h). Copy-trader clone picks store the **source trader's** position-open time in
`timestamp` — they are re-published historical signals, not newly created ones:

```json
{ "id": "clone_hl_copy_whale_433roi::RENDERUSDT::2026-03-19_1150",
  "timestamp": "2026-03-19T11:50:50.918967+00:00",
  "entry_time": "2026-03-19T11:50:50.918967+00:00",
  "entry_date": "2026-03-19",
  "created_at": null, "expires_at": null, "asset_class": "CRYPTO" }
```

`2026-03-19 + 48h` is ~8 months in the past, so **every one of the 48 picks looks expired the
instant it is merged**. The resolver's own log says `resolved 0 picks` — it archived nothing
because a pick had resolved; it archived them because they were old by that field.

Measured on the real data, with the pruner's own function:

```
before stamping:  expired 48 / 48
after  stamping:  expired  0 / 48
```

## Fix

| File | Change |
|---|---|
| `alpha_engine/pick_freshness.py` | **New.** `stamp_pick()` gives a pick its own `created_at`, derives `expires_at` from the asset-class window, and preserves the original value as `source_timestamp`. Idempotent. Importable + CLI. |
| `alpha_engine/prune_active_picks.py` | Field precedence is now `created_at or discovered_at or timestamp or entry_time`. `timestamp` no longer wins over a pick's own creation time. |
| `.github/workflows/copy-trader-intelligence.yml` | New **Step 2c** stamps the merged pick file before Step 3, so picks carry a creation time from the moment they enter the book. |
| `tests/test_pick_freshness.py` | 14 tests: stamping, idempotency, provenance preservation, hold windows, and the before/after pruner verdict on the real record shape. |

Deliberately **not** changed: `timestamp`, `entry_time` and `entry_date` are left alone. They
are the source signal's history and other consumers read them; rewriting them would trade one
silent corruption for another.

Hold windows are not duplicated — `pick_freshness` imports `MAX_HOLD_HOURS` from
`prune_active_picks`, so the stamper and the pruner cannot drift apart.

## Verification

- `python3 tests/test_pick_freshness.py` → **Ran 14 tests ... OK** (stdlib only).
- The workflow YAML parses.
- Against the real 48 picks from commit `d933a36fd1c6`: pruner verdict `48/48 expired` before,
  `0/48` after `python alpha_engine/pick_freshness.py --file …`, with
  `source_timestamp = 2026-03-19T11:50:50.918967+00:00` preserved and
  `expires_at = created_at + 48h`.
- The regression test `test_the_real_failure_before_and_after_stamping` asserts exactly that
  transition, so the bug cannot come back unnoticed.

## Scope and remaining risk

This fixes the **reason the pruner deletes fresh copy-trader picks**. It does not give
`alpha_engine/data/active_picks.json` a single owner: several workflows still write that file
wholesale (`492121373075` "ALPHA ENGINE" replaced it with its own 16 picks minutes later). Those
writers will keep dropping rows from other sources until one owner (or a merge-on-write helper)
exists. That is a separate, larger change and is **not** addressed here.

The other real finding from the same investigation is in
`reports/gha_logs/INDEX.md`: `bingx_picks.json` has been a 2-byte `[]` since 2026-05-23, and
Hyperliquid returns `422` for every trader lookup.
