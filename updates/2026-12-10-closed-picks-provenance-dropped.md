# The closed-picks writer drops provenance at two handoffs, so the quality gate can never enforce

## The measurement

`pick_data_quality_gate` has reported FAIL every day since 2026-12-09 and cannot be made blocking:

```
passed: false
missing_provenance_pct: 89.62   cap: 30.0
```

The obvious reading is "the ledger has no provenance". That reading is wrong.

| population | rows | carry `source_system` |
|---|---|---|
| `alpha_engine/data/closed_picks.json` | 500 | **47 (9.4%)** |
| `alpha_engine/data/active_picks.json` | 31 | **31 (100%)** |

Provenance exists. It is lost on the way to the ledger.

## Where it is lost

`alpha_engine/active_picks_sync.py` closes OPEN rows into the ledger. The path is
`fetch_active_picks` → `compute_verdict` → `append_to_closed_picks_json`, and `source_system` is dropped twice:

1. `fetch_active_picks` **does** SELECT it (`SELECT id, source_system, …`, line 117) — so the field is
   available in memory and simply not forwarded by `compute_verdict`'s return dict.
2. `append_to_closed_picks_json` builds the closed row field-by-field and does not forward it either.

The writer already carries a comment about this exact defect class for `trust_score` / `elite_score` /
`confidence`, lost on every transition until 2026-05-25. Provenance was the same bug, unpatched.

## Why the cheap "fix" would have been wrong

447 of the 453 provenance-less rows carry `_writer: active_picks_sync_live` and 423 carry a `strategy`.
It is tempting to let the gate accept `_writer` as provenance — coverage would jump to 100% instantly.

That would be laundering. `_writer` names the **copier**, not the producer: every one of the 447 says
`active_picks_sync_live`. Accepting it would relabel 447 rows as "provenance known" while telling the reader
nothing about which system generated the signal.

## The fix

Forward `source_system` / `source_id` / `source` through both handoffs. When the upstream row genuinely lacks
them the keys are `None` and the gate keeps counting that row — a missing source must stay countably missing.

## Verification

`tests/test_active_picks_sync_provenance.py`, 3 tests:

- verdict carries `source_system`
- the written closed row carries `source_system`
- a pick with no source stays provenance-less (no invented value)

**Negative proof:** with the two handoffs stripped back out, all 3 fail with `KeyError: 'source_system'`.
With them, 3 pass. The related suite (`test_active_picks_store`, `test_active_picks_sync`,
`test_resolver_hygiene_check`, `test_hyrotrader_closed_picks_emitter`) is **61 passed**.

## What this does not fix

The 447 historical rows cannot be backfilled: the source of truth (`active_picks.json`) holds 31 rows, not
500, so there is nothing to join against. Coverage rises only as new rows carry the field. The gate stays
report-only until the measured share falls under the cap — the honest trajectory, not a threshold edit.
