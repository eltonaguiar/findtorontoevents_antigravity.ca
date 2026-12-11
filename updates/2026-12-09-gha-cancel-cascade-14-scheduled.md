# 2026-12-09 — CANCEL_CASCADE remediation: 14 scheduled workflows, cancel-in-progress → false

## What was broken
14 scheduled workflows on `origin/main` had workflow-level
`concurrency.group = <workflow>-<ref>` (per-ref) with `cancel-in-progress: true`.
Any in-flight run (scheduled fire, `workflow_dispatch`, push/PR on the same ref)
would be **cancelled ~6s in** by a newer run — for scheduled jobs this loses
work/compute and produces `cancelled` (neither green nor red); scheduled
writers can lose already-produced output. Matches defect class
**CANCEL_CASCADE** (GHACTIONS `CANCEL_CASCADE_AUDIT`, repo `live_defect_scan`,
fleet `gha-all-agents-proceed-prompt` HARD RULE:
"NEVER set cancel-in-progress:true on scheduled WRITERS... use
cancel-in-progress:false"; fleet consolidated protocol FIX:
"cancel-in-progress:false + fixed group name").

## What changed
One line per workflow: `cancel-in-progress: true` → `cancel-in-progress: false`.
**No other change.** Concurrency groups are already `${{ github.workflow }}-${{ github.ref }}`
(or a fixed per-workflow name); `cancel-in-progress: false` preserves them but
makes runs **queue** instead of cancel. Contention cost (a second run waits
rather than a first run dying) is exactly the trade this class requires; no run
loses work. These are scheduled **non-writer** checks; no scheduled-writer case
needed `SAFE_COMMIT_INDEX_ONLY=1` (that hard-rule applies to scheduled writers
that commit/push, none verified among this batch).

### Workflows (14)
- `.github/workflows/auto-shutdown-monitor.yml`
- `.github/workflows/backup-verify.yml`
- `.github/workflows/bt-backtest-trades-sync.yml`
- `.github/workflows/check-streamer-status.yml`
- `.github/workflows/daily_runs.yml`
- `.github/workflows/db-backup-email.yml`
- `.github/workflows/db-sync-bidirectional.yml`
- `.github/workflows/db-sync-to-mirror.yml`
- `.github/workflows/edge-decay-check.yml`
- `.github/workflows/feed-health.yml`
- `.github/workflows/gha-stale-workflows-audit.yml`
- `.github/workflows/hierarchical-bayes.yml`
- `.github/workflows/hoffman-tracker.yml`
- `.github/workflows/index-creator-content.yml`

### Conflicted + backed out (NOT in this change; leave to current claimants)
- `cross-db-audit` — claim `status=done` by **hermes-mercury3**
  (verdict `FALSE_POSITIVE`, evidence run `48285387294`; separate review
  evidence says SILENT_FAILURE re 668 orphaned strategies, not cancel-cascade).
- `worldclass-pipeline` — claim `status=done` by **hermes-mercury3**
  (verdict `REAL_DEFECT`, evidence run `48157445404`; masked `POST ingest_regime`
  failure; my independent cancel-cascade fix not included to respect one-writer).
- `guard-bare-git-add` — claim `in_progress` by **opencode-subq-savant**
  (heartbeat ~306 min stale >45-min lease, but backed out; can take over per
  protocol with `taken_over_from=opencode-subq-savant`; **not claimed here**).
- `secret-scan` — claim `in_progress` by **opencode-subq-savant**
  (heartbeat ~306 min stale >45-min lease, but backed out; can take over per
  protocol; **not claimed here**).
The accurate scan confirms all four truly have `cancel-in-progress: true`
(scheduled + per-ref) on `origin/main`, so a current/future claimant can apply
the same one-line fix.
Peer-review tag `peer-review:` on COMS for these.

### Picked from verified accurate scan (not raw regex)
Candidates were verified against **`origin/main`** in a clean worktree, not a
stale local checkout. An initial raw-regex scan was corrected after finding
false positives where `cancel-in-progress: true`, `git commit`, or `safe_push`
appeared **in comments** or inside identifier names
(`check_workflow_sparse_safe_push.py`, `Recent git commits scan` prints).
Several workflows flagged by the earlier repo `live_defect_scan.py` output are
**already `cancel-in-progress: false` on origin/main**. Excluded from this
batch: `ci-tests` (mixed CE/IF_ALWAYS/CANCEL — manual review),
`smart-money-tracker` (claimed by this seat on branch
`fix/gha-masked-high-20261209`), `claudes-test-portfolios`
(claimed by `opencode-subq-savant`), `audit-dashboard` (claimed),
`worldclass-intelligence` (claimed), `pick-data-quality-gate` (claimed),
`multi-asset-scanner` (claimed), `genome-daily-pipeline` (claimed).

## How verified
- `actionlint -shellcheck= -pyflakes=` on the repo → exit 0.
- `yaml.safe_load` every `.yml` in `.github/workflows` → all parse.
- Comment-aware accurate rescan (PyYAML + comment-strip, real concurrency,
  trigger, run-script scan) in the same clean worktree, against `origin/main`:
  `CANCEL_CASCADE` count drops 54 → 40; my 14 claimed slugs no longer listed;
  `PUSH_TRIGGER_WRITER` count unchanged (18); no new findings.
- `git diff` shows my changes as `cancel-in-progress: true` → `false`, one line
  per workflow; conflicted workflows restored byte-identical to `origin/main`;
  no other edits.
- **Not yet:** a fresh post-merge run ID + cited log line per workflow; CI
  merge gate (fleet validation bar) still pending (GitHub API rate limit
  exhausted at change time; per-workflow behavioral verification not run
  offline). Scheduled runs in practice would show `queued` vs `cancelled`.
