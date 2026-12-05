# Strategy Exploration: bare `git push` loses the whole run

Date: 2026-12-05
Workflow: `.github/workflows/strategy-exploration.yml`
Run that exposed it: [47548872059](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47548872059) (workflow_dispatch, 17:36Z)

## What was broken

After the empty-`env:` YAML defect was fixed earlier today, the workflow finally ran end to end —
checkout, deps and the exploration itself all succeeded. It then failed at the last step:

```
--- Run complete at 2026-12-05T18:21:04.740236+00:00 ---
[main d4a88d4557a] chore: strategy exploration 2026-12-05T18:21:05Z [skip ci]
 10 files changed, 523557 insertions(+), 3002 deletions(-)
 create mode 100644 research/theory_lab/etf_momentum_sweep.json
 create mode 100644 research/theory_lab/registry_daily_ledger.json
 create mode 100644 research/theory_lab/unblocked_ledger.json
 create mode 100644 updates/strategy_exploration_2026-12-05.md
To https://github.com/eltonaguiar/findtorontoevents_antigravity.ca
 ! [rejected]                main -> main (fetch first)
error: failed to push some refs to ...
##[error]Process completed with exit code 1.
```

The step was a bare `git add ... && git commit && git push`. Main receives ~2400 commits/day
(issue #1389), so by the time a 45-minute run finishes its base is always stale and the push is
always rejected. The commit exists only on the runner and is discarded with the VM: **the run's
entire output — 10 artifacts, including three new theory-lab ledgers — is lost every time.**
The workflow was therefore "valid but un-green", not "fixed".

This is the same failure class already solved for the other heavy auto-committers. 31 workflows on
main call `.github/scripts/safe_commit_push.sh`, which pulls `--rebase --autostash`, retries with
run-id-seeded jittered backoff, and proves the local HEAD reached `origin/main` before exiting 0.

## What changed

`.github/workflows/strategy-exploration.yml`:

1. The commit step now calls the shared helper instead of hand-rolling git:

   ```bash
   bash .github/scripts/safe_commit_push.sh \
     "chore: strategy exploration $(date -u +%Y-%m-%dT%H:%M:%SZ) [skip ci]" \
     "${files[@]}"
   ```

   The artifact set is unchanged (`research/theory_lab/*.json`,
   `docs/strategy_hub/submissions/buffy_*.json`, `docs/strategy_hub/strategies.html`,
   `docs/strategy_hub/strategies_hub.json`, `updates/strategy_exploration_*.md`), now collected
   with `shopt -s nullglob` so a glob that matches nothing cannot be passed through as a literal
   path, and short-circuited when no artifact was produced at all.

2. `MAX_TOTAL_SECONDS: "480"` — the helper's default (360s) is tuned for short jobs; this one
   pushes a ~523k-line diff and is allowed 120 minutes, so the commit step gets room to retry
   without approaching the job cap.

3. `TOKEN_FOR_PUSH: ${{ secrets.GITHUB_TOKEN }}` so the helper can inject credentials if the
   checkout token is not already in the remote URL.

4. A self-scoped concurrency group:

   ```yaml
   concurrency:
     group: auto-commit-main-${{ github.workflow }}
     cancel-in-progress: false
   ```

   The 6-hourly schedule with a 120-minute cap can overlap; two overlapping runs would race to
   push the same generated artifacts. Deliberately **not** a global main-writer group — that
   would queue ~250 auto-committing workflows.

The `if: always()` on the commit step is unchanged: partial artifacts from a failed exploration
are still committed, which is what the existing behaviour did.

## Verification

- `actionlint .github/workflows/strategy-exploration.yml` — clean.
- `yaml.safe_load` — parses; one job (`explore`), five steps, concurrency block present.
- `bash -n` on the extracted `Commit updates` script — syntax OK.
- The helper itself is already in production use by 31 workflows; no change was made to it.

Not provable locally: that the push now lands. The proof is the next scheduled or dispatched run
reaching "Commit updates" green; until then this is a designed fix, not a measured one.

## Follow-up seen while triaging

Checkout with `fetch-depth: 0` on this ~6 GB tree took ~4 minutes and the whole run ~44 minutes.
That is inside the 120-minute cap but is worth knowing before raising the cron frequency.
