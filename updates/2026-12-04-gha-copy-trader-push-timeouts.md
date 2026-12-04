# GHA: Copy Trader commit/push timeouts (#1389)

## What was broken

Scheduled `Copy Trader Intelligence` on `main` kept ending red at **Commit all data changes** even after #1394 (900s budget) and #1400 (`safe_commit_push` jitter defaults).

Evidence run: [`47262664002`](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47262664002) (schedule @ `25d438053`):

- Cause: `Commit/push budget 900s exhausted after 3 attempt(s)`
- Pattern: each attempt’s `git pull --rebase` hit **`GIT_PULL_TIMEOUT=90`**, fell through to merge, then re-collided on push (`! [rejected] main -> main (fetch first)`). Wall clock per attempt ≈ 8 minutes → only 3 attempts inside 900s.

## What changed

In `.github/workflows/copy-trader-intelligence.yml`:

| Knob | Before | After |
|------|--------|-------|
| `timeout-minutes` (job) | 50 | 65 |
| `MAX_TOTAL_SECONDS` | 900 | 1500 |
| `GIT_PULL_TIMEOUT` | 90 | 240 |
| `SAFE_COMMIT_INITIAL_JITTER_MAX` | (script default 12) | 90 |

Intent: give one rebase of the large `copy_trader_intel/data/*.json` set enough time to finish, and desync the first push from the :53 hourly writer pack.

## Verification

- YAML-only change; no Python surface.
- Definition of done: next `schedule` run on `main` completes green at Commit all data changes (or succeeds after ≤1 retry under the new budget).
