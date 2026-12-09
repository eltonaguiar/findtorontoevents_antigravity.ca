# audit-dashboard: measure the recurring failures, then fix the one that is still live

## 1. `Resolve active picks (TP/SL/time exits)` — root-caused, already fixed

The step failed on **3 of 14** recent `audit-dashboard` runs. Pulling the job logs
(`/actions/jobs/<id>/logs`, since the run-level archive returns only `system.txt`)
gives the crash:

```
File "audit_trail/universal_pick_resolver.py", line 1980, in main
  "current_price_at_resolve": pp_price,
UnboundLocalError: cannot access local variable 'pp_price'
```

`pp_price` was bound only inside the close-approx fallback. Picks that resolved via
the **intrabar first-touch** path reached the resolved-row builder with it unbound —
which happens on every run where Binance returns `HTTP Error 451` (geo-blocked from
GitHub's runner range) and `yfinance` is not installed, so the per-pick fallback is
skipped for every symbol.

Fixed on main by `9119ee04026ab6` and `3186a2feab6715` (2026-12-08 23:38Z), which
initialise `pp_price = None` / `pp_price = current_price` before the `if result:`
block. **No code change was needed.** Verified against every run since
2026-12-08T20:00Z: **0 resolver failures** (previously 3 of 14).

The two failures that remain in that window are `Commit updated data`, below.

## 2. `Commit updated data` — real fix: repair a merge-hybridised payload

Both 2026-12-09 failures are *not* the promisor gap (that was #1797) and *not* a
generator bug. They abort at the post-merge gate:

| Run | Time | Gate output |
|-----|------|-------------|
| 48239164655 | 08:18Z | `REFUSING: 'claude_ml_moderate_mut' appears twice with different metrics -- not a duplicate` |
| 48269989336 | 11:39Z | `REFUSING: 'ensemble' appears twice with different metrics -- not a duplicate` |

A **different strategy key each run** is the signature of a merge artefact, not a
producer bug. `push_with_cadence_backoff.sh` merges with
`git pull -X ours`, which resolves *hunk by hunk*. When this run's freshly generated
`audit_dashboard/data/anti_overfit_audit.json` and main's copy each carry a row for
the same strategy at non-overlapping positions, both rows survive with different
metrics. `apply_dsr_probation_labels.py --apply` correctly refuses to guess which
claim is right (exit 3), and the push loop correctly refuses to publish an
unverified payload — so the run fails and the dashboard goes stale for a full cron
interval.

### Change

`audit-dashboard` is the **only producer** of that file
(`tools/anti_overfit_audit_sidecar.py` runs in the same job; `validation-gates.yml`
writes to `/tmp`), so the pre-merge copy is authoritative.

- `.github/scripts/push_with_cadence_backoff.sh` now exports
  `PUSH_PRE_MERGE_HEAD` (the commit the attempt started from) to the post-merge hook,
  documented in the header.
- `.github/scripts/audit_dashboard_post_merge.sh`, on exit code 3 from `--apply` and
  with that variable set, restores the whole file from the pre-merge commit,
  re-stamps its labels, and commits the repair. It still exits 3 if the restored copy
  does not verify — a payload this run cannot verify is never published.
- The repair-commit test now also checks the index, because
  `git checkout <commit> -- <path>` stages the restored file and a worktree-only
  `git diff --quiet` would miss it, silently leaving the hybrid in the merge commit.

Exit code 3 keeps its meaning for real refusals; the transport-vs-verdict distinction
from the earlier 2026-12-09 fix is unchanged.

### Verification

`tests/test_post_merge_hybrid_repair.py` (new) builds a repo whose HEAD is a merge
commit carrying the hybrid payload and runs the real hook:

- with `PUSH_PRE_MERGE_HEAD`: exit 0, one surviving row (`n=66`, the pre-merge side),
  labels re-stamped, and a `re-stamp publication labels` commit on top of the merge —
  which is also what lets the downstream `detect_merge_hybrid.py --rev-range
  HEAD^..HEAD` gate see a clean commit range.
- without it: exit 3, preserving the old refusal.

Against the unpatched hook the first test fails with the **exact production message**
(`REFUSING: 'ensemble' appears twice with different metrics`), so it is a real
regression guard rather than a tautology.

Suites run: `test_publication_labels_consistency`, `test_anti_overfit_gate_2026_11_20`,
`test_push_with_cadence_backoff`, `test_post_merge_hybrid_repair`,
`test_cron_collision` — **55 passed, 401 skipped** (skips are the allowlist/gating
sub-tests that only apply to specific workflows). `bash -n` and `shellcheck -S error`
clean on both scripts.

Expected effect: the `Commit updated data` failure class disappears instead of
costing one stale dashboard cycle per occurrence (~2 per 11 runs today).
