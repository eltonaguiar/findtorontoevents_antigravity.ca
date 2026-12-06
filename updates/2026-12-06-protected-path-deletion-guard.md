# Protected-path deletion guard (2026-12-06)

## What was broken

On 2026-12-05 at 19:32:42Z, commit `50fafa8eb274` (*"fix(gha): add GIT_PULL_TIMEOUT=180
to guardian + summary-report push steps"*) deleted exactly four files that commit
`f22c7fad2cb` had added **54 seconds earlier**:

```
research/theory_lab/etf_momentum_sweep.json
research/theory_lab/registry_daily_ledger.json
research/theory_lab/unblocked_ledger.json
updates/strategy_exploration_2026-12-05.md
```

All four were present in its parent `499bf54e9dc4` (`registry_daily_ledger.json` =
11,789,037 bytes there), so the tree was stale and the deletion was unintended. Run
`47559080393` restored them at 20:07Z — a ~35-minute window, not permanent data loss,
but only because someone noticed.

### Why nothing caught it

- **`safe_push.sh`** guards with a **count**: `MASS_DELETE_LIMIT=${SAFE_PUSH_MAX_DELETIONS:-15}`.
  Four deletions never reach the threshold, and a large legitimate data refresh can
  legitimately exceed it — so the count is simultaneously too loose here and too tight
  elsewhere.
- **`safe_commit_push.sh`** was not involved: the commit was made and pushed directly,
  so it passed through neither helper.
- **A pre-commit hook cannot fix this.** Hooks live in `.git/hooks`, are not versioned,
  and any agent can commit with `--no-verify`. It would also be per-clone, so the next
  agent to arrive would not have it.

The reliable layer is the one every commit must pass regardless of how it was made:
**CI over the range the push or PR actually introduced**.

## What changed

| File | Purpose |
|---|---|
| `tools/protected_path_guard.py` | Stdlib-only checker. Fails when a commit range deletes a path under `updates/`, `research/theory_lab/`, `docs/strategy_hub/` that existed in the parent commit. |
| `tests/test_protected_path_guard.py` | 16 stdlib-`unittest` tests (also collected by pytest). Includes the exact 2026-12-05 regression shape. |
| `.github/workflows/protected-path-guard.yml` | Runs on every push to `main`, every PR, and manually. Resolves the range, unit-tests the tool, then checks it. |

### Design decisions

- **Path-based, not count-based.** The rule is "this file existed and is gone", which is
  what actually distinguishes data loss from ordinary churn.
- **Renames are not violations.** The check runs `git diff --name-status -M`, so
  `git mv updates/a.md updates/b.md` reports `R100` and is ignored. Deleting the same
  path with rename detection off would have produced a false positive.
- **Intent is declarable in the commit itself**, so the guard does not block legitimate
  pruning:

  ```
  git commit -m "prune superseded theory-lab ledgers

  Protected-Delete: research/theory_lab/registry_daily_ledger.json"
  ```

  Values accept shell globs; a value ending in `/` allows everything beneath it. An
  allowance that matches no deleted path allows nothing, so it is not a blanket opt-out.
  The allowance is recorded in history and printed by the tool.
- **Undecidable ranges skip, they do not fail** — but only on the *base* side. An
  all-zero `before` (first push on a ref) or an unreachable base (force-push, deleted
  ref) prints `skipped` and exits 0; inventing a red check for a range it cannot see
  would train people to ignore it. A missing **head** is different: it means the caller
  checked out the wrong ref, so it exits **2** and fails.
- **Single shallow fetch, not a full clone.** This repo has ~371k commits; the workflow
  checks out at depth 1 and fetches only the base commit. The tool diffs two trees, so
  no history walk is needed.

## Verification

Run locally on this box (no pytest needed):

```
python3 tests/test_protected_path_guard.py     # Ran 16 tests ... OK
```

1. **Real regression case caught** — against the actual repository:
   `python3 tools/protected_path_guard.py --base 499bf54e9dc4 --head 50fafa8eb274`
   → exit 1, `4 protected path(s) deleted`, all four paths named and attributed to
   `50fafa8eb274`.
2. **End-to-end in the real monorepo** — in a throwaway worktree, deleted
   `docs/strategy_hub/trade_log.csv` and `updates/2026-12-05-safe-push-stale-index-deletions.md`
   and committed: exit 1, both named. Repeating with a `Protected-Delete:` trailer:
   exit 0, `allowed by 3bac98cc89: docs/strategy_hub/AGENT_CONFIRM_PROMPT.md`.
3. **No false positives on real history** — ran the guard over each of the last
   **300** commits on `origin/main` against its parent: **0 firings**, while all 300 of
   those commits touch at least one protected root. The data-refresh churn that
   dominates this repo does not trip it.
4. **Undecidable ranges** — zero sha and an unknown sha each exit 0 with `skipped`
   (two tests).

### A bug this caught in itself, on its first CI run

The first version treated a missing head the same as a missing base and exited 0. On
GitHub, `pull_request` checks out the **merge** ref (`refs/pull/<n>/merge`), so
`github.event.pull_request.head.sha` was absent from the tree, the tool printed
`skipped -- head commit ... is not in this checkout`, and the job went **green having
checked nothing** — exactly the silent-pass the design was meant to prevent. Run
`47599760136` is that green run; its log is the evidence.

Two fixes: the workflow now pins `ref:` to the PR head for `pull_request` events, and a
missing head raises a configuration error (exit 2) instead of degrading to skip. There
is a test for it (`test_missing_head_is_a_configuration_error`).

`pull_request` CI is also not proof of the `push` path — that only runs on a real push
to `main`, so the post-merge run is the one that proves the trigger.

## Limitations

- **It is post-push.** The bad commit already landed; this turns a silent deletion into
  a red check that names the paths and the commit. It does not block the push and does
  not auto-restore. Auto-restore was left out deliberately: reverting from CI would
  fight an agent that is actively writing, and the self-heal run is a human decision.
- **Three roots only.** `updates/`, `research/theory_lab/`, `docs/strategy_hub/` were
  chosen because they hold agent-authored, human-readable artefacts that are expensive
  to reconstruct. `--root` exists for a future addition, but adding roots without
  checking the false-positive rate first will get the guard disabled.
- **The trailer is honour-system.** An agent can silence the check by writing it, so it
  records intent rather than proving it. That is the accepted trade: the alternative is
  a guard that blocks legitimate pruning and gets ripped out.
- **A push range is a net diff.** A commit that deletes a file and a later commit in the
  same push that restores it will not fire, which is correct.
