# Branch inventory (read-only) — 2026-12-11

Repo: `eltonaguiar/findtorontoevents_antigravity.ca`

**Delete nothing from this report.** Phase A only. Ahead/behind vs `main` was not computed (that is ~N compare calls and squash/rebase lies). There is no CANDIDATE delete list without merged-PR + unique-commit confirmation.

## Totals

- refs/heads: **496** (GraphQL `totalCount` matched)
- default: `main`
- protection patterns: `[]`
- open PRs: 0 []
- KEEP: 2
- REVIEW (everything else): 494

## Tip age

{'30-90d': 56, '7-30d': 208, '>=90d': 120, '<7d': 112}

- tips <7d: 112
- tips >=90d: 120

## KEEP

- `gh-pages` — default/deploy/protected
- `main` — default/deploy/protected

## Oldest / newest tips

- oldest: `claude/fervent-knuth-H9Y1h` 2026-06-05T13:10:03Z `ad77fb4b1a26`
- newest: `main` 2026-12-11T20:42:00Z `b4781242a609`

## Authors (tip commit)

- eltonaguiar: 181
- github-actions[bot]: 94
- Claude: 93
- buffy: 24
- Buffy: 23
- subq-savant-1-4: 13
- GitHub Copilot: 7
- Zoo: 6
- hermes-agent: 6
- Buffy (deepseek-v4-flash): 4
- Codebuff: 4
- Kilo: 3
- hermes-strategy-review: 3
- swarm-sync[bot]: 3
- Elton Aguiar: 3

## Recent tips (<7d)

- `main` 2026-12-11 github-actions[bot]
- `gh-pages` 2026-12-11 eltonaguiar
- `fix/coverage-upload-path` 2026-12-11 t
- `fix/live-monitor-db-host` 2026-12-11 eltonaguiar
- `fix/spot-klines-coinbase-fallback` 2026-12-11 eltonaguiar
- `fix/spot-fallback-coinbase` 2026-12-11 eltonaguiar
- `copilot/update-action-pins` 2026-12-11 eltonaguiar
- `copilot/fix-ci-secret-references` 2026-12-11 eltonaguiar
- `fix/penny-backend-restore` 2026-12-11 eltonaguiar
- `fix/ci-picks-watchdog-verify` 2026-12-11 eltonaguiar
- `fix/ci-db-timeout-frozen-picks-watchdog-2026-12-11` 2026-12-11 eltonaguiar
- `fix/db-env-double-kwargs` 2026-12-11 hermes-deepseek-flash
- `fix/pr4-analyst-tracker-pathspec` 2026-12-11 eltonaguiar
- `fix/pr2-futures-sources` 2026-12-11 eltonaguiar
- `fix/pr1-observability-safe-failures` 2026-12-11 eltonaguiar
- `fix/torontoevent-live-monitor-db-500` 2026-12-10 eltonaguiar
- `fix/admin-key-sweep-20261210` 2026-12-10 opencode-agent
- `fix/battleground-ftp-change-detection-20261210` 2026-12-10 eltonaguiar
- `fix/discord-strip-batch1-20261210` 2026-12-10 eltonaguiar
- `fix/genome-retry-recovery-20261210` 2026-12-10 subq-savant
- `fix/cross-aggregator-unmask` 2026-12-10 eltonaguiar
- `test/gitleaks-cache-key-proof` 2026-12-10 github-actions[bot]
- `fix/gitleaks-allow-pip-cache-key-20261210` 2026-12-10 eltonaguiar
- `fix/scripts-config-shadowing` 2026-12-10 eltonaguiar
- `fix/survival-manifest-q7-path` 2026-12-10 github-actions[bot]
- `fix/deals-verify-gates-real` 2026-12-10 eltonaguiar
- `test/canary-root-marker-259` 2026-12-09 eltonaguiar
- `test/canary-conflict-marker-nested-259` 2026-12-09 eltonaguiar
- `fix/gha-masked-high-20261209` 2026-12-09 eltonaguiar
- `fix/gha-cancel-cascade-20261209` 2026-12-09 eltonaguiar
- `tracker-classify-provenance` 2026-12-09 swarm-sync[bot]
- `fix/claudes-ftp-unmask-retry` 2026-12-09 opencode-subq-savant
- `fix/pick-data-quality-gate-truthful-rc-20261209` 2026-12-09 eltonaguiar
- `fix/gha-tracker-log-capture` 2026-12-09 eltonaguiar
- `dedup-approach-upload` 2026-12-09 eltonaguiar
- `fix/ci-red-main-2tests` 2026-12-09 swarm-sync[bot]
- `fix/masked-writer-steps-20261209` 2026-12-09 eltonaguiar
- `fix/deploy-single-ftp-extraction-20261209` 2026-12-09 eltonaguiar
- `fix/coe-baseline-prune-20261209` 2026-12-09 eltonaguiar
- `fix/gha-matrix-cache-kimi-20261209` 2026-12-09 eltonaguiar

## What this does not prove

- Unique commits vs main.
- Whether a squash-merged PR branch is safe to delete.
- One-off large blobs (dup scanner MAX_BRANCHES=60 cannot certify 496 refs).
- Keep `gh-pages` even if it looks divergent.

Next Phase B (human): pick at most 20–30 REVIEW refs that already have a merged PR and no later unique commits, bundle, then delete. Not this file.


## Merged-PR join (last 500 merged PRs by updatedAt)

Joined GraphQL `pullRequests(states:MERGED)` (capped at 500) onto the 496 live heads.

- CANDIDATE (live head name equals a recently merged PR headRefName): **4**
- Still REVIEW: **490**
- KEEP unchanged: **2**

CANDIDATE is **not** a delete list. Squash/rebase and later unique commits are unchecked.

### CANDIDATE names

- `fix/spot-klines-coinbase-fallback` 2026-12-11 — merged PR #2165 in last 500 merged (still confirm unique commits; NOT a delete)
- `fix/penny-backend-restore` 2026-12-11 — merged PR #2151 in last 500 merged (still confirm unique commits; NOT a delete)
- `fix/torontoevent-live-monitor-db-500` 2026-12-10 — merged PR #2075 in last 500 merged (still confirm unique commits; NOT a delete)
- `fix/cross-aggregator-unmask` 2026-12-10 — merged PR #2026 in last 500 merged (still confirm unique commits; NOT a delete)
