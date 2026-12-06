OPEN PR / GITHUB ACTIONS HANDOFF — Freebuff (Buffy) — 2026-12-06 ~13:00 UTC
================================================================================

REBOOT NOTICE: everything below is committed and pushed except PR #1530 (review
verdict: BLOCK, see §2). No work is stranded in a worktree.

Worktree: .worktrees/gate-sweep-20261206  (branch gate-sweep-20261206, pushed, PR #1532)
Log/data archive: reports/freebuff_handoff_2026-12-06/
  open_prs.json           — every open PR with files + merge state
  gha_runs_last120.json   — last 120 Actions runs (id, name, status, conclusion, url)
  gha_failures_main.json  — last 40 failures on main
  verification.txt        — the exact test / guard / YAML / JS / board outputs from today

Live view (no auth): every run in the archive carries its own github.com URL; the
failing one is
  https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47651164324


1. OPEN PRs — 2
------------------------------------------------------------------------------
#1532  feat(audit): per-asset-class validation gate board + sweep blanket checkout reverts
       branch gate-sweep-20261206 · MERGEABLE · author eltonaguiar · mine
       DONE, TESTS GREEN, READY TO MERGE. Checks were still queued at handoff
       ("no checks reported" as the PR was 60s old) — re-poll with:
           gh pr checks 1532
       Contents: tools/copy_trading_validation_gate.py (--by-asset-class /
       --out-board / --trials-policy), tests (49 pass), audit_dashboard/
       validation_gate.html (new page), template.html panel (auto-expands on
       reject), audit-dashboard.yml gate step + page registration,
       tools/deploy_audit_files.py, guard + 6 tests for the blanket
       `git checkout --theirs -- <dir>/` pattern, five swept workflows,
       updates/2026-12-06-validation-gate-per-class-board-and-checkout-sweep.md,
       AGENTS.md path registry rows.

#1530  hub: stop the headline resting on overlapping legs and a SPY baseline
       branch (author eltonaguiar) · MERGEABLE / CLEAN · ALL CHECKS PASS
       VERDICT: BLOCK — do not merge as-is.
       Reason (verified in the diff, not asserted):
           gh pr diff 1530 | grep -E "^-.*(UNCERTAIN|CONFIRMATION)"
       removes `_uncertain_chip` (declared_only_no_ledger) and `_conf_chip`
       (CONFIRMATION: ...) from tools/strategy_hub.py, and the `+` side contains
       no replacement. That silently deletes the disclosure that a claimed stat
       has no per-trade ledger behind it — the exact regression that got #1517
       rejected and salvaged source-only as #1529.
       The headline/overlap/benchmark work in the rest of the PR is legitimate;
       it should be re-cut without the chip deletion, or the chips restored.
       Files: tools/strategy_hub.py +257/-56, 3 docs/.coms files.

There are no other open PRs. Nothing from #1519/#1517 remains open.


2. GITHUB ACTIONS — last 120 runs
------------------------------------------------------------------------------
  success 107 · in-flight 12 · failure 1      (failures on main: 1)

Live red, and it repeats every ~25 min:
  Multi-Asset Copytrader Scanner v2 — Forex/Futures/Stocks/Commodities
  47651164324  12:46Z   (500-level: the only failure in the 120-run window)
  47648769546  12:21Z   failed
  47645576426  11:46Z   failed
  Failure point: step "Commit and push changes", `##[error]Process completed
  with exit code 128`, immediately AFTER a successful local commit
  ("[main 423615df] Auto-update 2026-12-06 12:53 UTC", 10 files changed).
  So the data commit is being created but the push path dies with 128 and the
  error is swallowed: the loop runs `git pull --rebase ... 2>/dev/null` and the
  fallback also redirects stderr, so the real message never reaches the log.
  Next step: re-run the exact pull/push commands with stderr visible on a
  throwaway branch, and stop sending stderr to /dev/null in that block.
  NOTE: PR #1532 already rewrites this workflow's fallback (the blanket
  `git checkout --theirs -- alpha_engine/data/`); the exit-128 push itself is
  NOT fixed by that PR.

Recurring failures in the wider failure list (older than the 120-run window,
still worth a pass after reboot):
  * Forward Ledger — daily sync          05:39Z (schedule) + 09:28Z (dispatch)
  * Forward Benchmark Ledger Refresh     08:52Z
  * Deploy Rise of the Claw Dashboard    06:53Z, 04:54Z, 23:53Z (multiple + 3 sites)
  * CI Tests (push)                      09:41Z, 08:50Z, 07:52Z, 07:49Z, 04:49Z, 04:45Z
  * Copy Trader Intelligence             19:54Z, 18:54Z, 15:53Z (2026-12-05)
  * Strategy Exploration                 18:17Z, 17:36Z (2026-12-05)
  Not triaged this session — listed so they are not rediscovered from scratch.


3. ITEMS TO DEPLOY AFTER MERGING #1532
------------------------------------------------------------------------------
Nothing deploys on its own from the merge; the 3-hourly audit-dashboard cron
(10 */3 * * *) picks it up. To make the board live immediately:
  1. Merge #1532.
  2. Actions → "Unified Audit Dashboard" → Run workflow (workflow_dispatch).
  3. That run writes audit_dashboard/data/validation_gate_by_class.json, commits
     it, and FTP-deploys it via the existing data/*.json glob to all 3 sites.
  4. Verify:
       https://findtorontoevents.ca/audit/validation_gate.html
       https://findtorontoevents.ca/audit2/validation_gate.html
       https://findtorontoevents.ca/audit/data/validation_gate_by_class.json
       + the new "Validation Gate — per asset class" panel on /audit
  Expected verdict on today's ledger: REJECT — CRYPTO H-119 (n=438) fails DSR
  (0.565 < 0.95), max drawdown (52.3% > 35%), annualised Sharpe (0.275 < 1.0)
  and bootstrap P(ruin) (0.503 > 0.05); ETF and COMMODITY are insufficient_data.

Reproduce the board locally at any time:
  python3 tools/copy_trading_validation_gate.py \
    --ledger reports/forward_observations.jsonl --by-asset-class \
    --out-board audit_dashboard/data/validation_gate_by_class.json


4. STATE OF THE FORWARD BOOK (for whoever picks this up)
------------------------------------------------------------------------------
Forward ledger has 3 asset classes only: CRYPTO 456 rows, ETF 19, COMMODITY 2.
No class is promotable. The single honest conclusion available today is that the
forward book does not clear its own promotion gates, and the gate now says so
per class on a page instead of in a terminal.


--------------------------------------------------------------------------------
ADDENDUM — session 2, 18:40Z: the scanner's exit 128 and a bigger find
--------------------------------------------------------------------------------
#1532 MERGED (16:19Z squash). #1530 MERGED at 18:07Z *before* the blocking
review landed, so its chip deletion is live on main — PR #1533 restores it.

NEW PR #1533  branch scanner-exit128   (pushed; PR-level checks had not
              registered at 18:50Z — `gh pr checks 1533` showed "no checks
              reported", only the push-triggered Audit Frontend Manifest,
              actionlint and Audit Drift Telemetry ran, all green)
  1. exit 128 root-caused: `git pull ... || { git rebase --abort ...; }` under
     `bash -e` — errexit stays ON inside the `||` group, `git rebase --abort`
     exits 128 when no rebase is in progress, stderr was discarded. So the step
     died ~65ms after committing, every ~25 min, and the commit was discarded.
     Reproduced locally (exit 128, no output); fixed in the only 3 unguarded
     sites (multi-asset-scanner, luxalgo ×2) + guard rule + 5 tests.
  2. WHY #1532 vanished: bot commit fd2ad6a5d086 reverted 535 lines inside a
     "QuanEngine ... forward tracker [skip ci]" data commit, because
     safe_push.sh's last-resort replay did `git reset --soft FETCH_HEAD`, i.e.
     committed the STALE checkout index. Its guard repaired deletions only, so
     modified-file reverts shipped green. Now it replays only the paths its own
     commit touched. Simulated old (reverts a file + deletes a new one) vs new
     (one owned path).
  3. Restores #1532's footprint from a330111839b6 + the hub chips.

Scanner still red on main as of 18:46Z (47687297343, 47684393051, 47681148060),
so #1533 is the fix for a live, recurring failure.
Tests: 29 guard + 49 gate passing · guard exit 0 · bash -n + YAML clean.
Doc: updates/2026-12-06-scanner-exit128-silent-revert-and-hub-chips.md
