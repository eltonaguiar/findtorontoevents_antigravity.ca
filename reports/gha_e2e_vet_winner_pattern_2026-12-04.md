# E2E vet — Winner Pattern Precursor Scanner (2026-12-04)

**`superseded-by-success`: YES** · **`log_reviewed`: YES**

## Cancel run 47252084049
- Scanner step **success** (50 symbols, 0 failed, 0 picks / regime gate).
- Only **Commit results** cancelled after ~10m job timeout hung in Commit/git.
- Not concurrency starvation (WP-only concurrency group; no overlapping WP run).

## Latest greens
| Run | Time | Status |
|---|---|---|
| 47262501640 | 03:53Z | success |
| 47266503695 | 04:25Z latest | success |

## Fix
`Check for changes` used non-existent root paths (`precursor_*.json`) → always `changed=true` → always Commit/pull. Pointed at `alpha_engine/data/...` (matches the Commit step).
