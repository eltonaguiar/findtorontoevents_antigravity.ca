# GHA harden — crypto-intraday-sim commit path (2026-12-04)

**Lane:** theorylab · **Related:** [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389), `updates/2026-12-04-gha-commit-contention-core.md` (listed crypto sim as top-risk raw pusher #4)

## Inventory (pre-change)

| Piece | Status |
|---|---|
| Commit path | Hand-rolled `git commit` + `for i in 1 2 3; git pull --rebase; git push` |
| Helper | **Not** using `safe_commit_push.sh` or `safe_push.sh` |
| `[skip ci]` | Already present on data commit message |
| Concurrency | `group: crypto-intraday-sim`, `cancel-in-progress: false` |
| Strategy / sim logic | Untouched (workflow/git only) |

Cadence is every 30 minutes (`:07,:37`), so a rejected push drops a tick’s state until the next fire — contention on main made the 3-attempt raw loop a frequent failure mode.

## What changed

File: `.github/workflows/crypto-intraday-sim.yml` only.

1. **Commit/push** → `bash .github/scripts/safe_commit_push.sh` with the same three data paths (state JSON, paper log, `forward_observations.jsonl`).
2. **Auth / budget** → `TOKEN_FOR_PUSH: ${{ secrets.GH_PAT \|\| github.token }}`, `MAX_TOTAL_SECONDS: '360'`.
3. **Concurrency** → `group: auto-commit-main-${{ github.workflow }}` (helper-documented template); still `cancel-in-progress: false`.
4. **Job timeout** → `10` → `15` minutes so sim+bridge plus the push budget can finish under load.
5. **`[skip ci]`** retained on the data commit message (prevents feedback loops).

No changes to `verified_strategies/paper_pilot/crypto_intraday_sim.py`, `tools/pilot_forward_bridge.py`, or slot/guardrail logic.

## Verify

```bash
# YAML / helper syntax
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/crypto-intraday-sim.yml'))"
bash -n .github/scripts/safe_commit_push.sh
# After merge: workflow_dispatch or next :07/:37 cron — commit step should log
# safe_commit_push attempts (jitter/backoff) instead of the old 3× sleep loop.
```
