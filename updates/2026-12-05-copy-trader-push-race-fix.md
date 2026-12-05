# Copy Trader Intelligence: the commit step lost every push race by design

**Date:** 2026-12-05
**Workflow:** `.github/workflows/copy-trader-intelligence.yml` (job `copy-trader-scan`, step `Commit all data changes`)
**Helper:** `.github/scripts/safe_commit_push.sh` (new opt-in mode `SAFE_COMMIT_INDEX_ONLY=1`)
**Tests:** `tests/test_safe_commit_push.py` (4 new, 24 total passing)

## 1. What was broken

4 of 7 hourly runs on 2026-12-05 failed at the commit step (`10:54`, `12:54`,
`14:54`, `15:53Z`), each ~65 minutes in, each with the same ending:

```
=== Push attempt 1/8 (budget 1500s) ===
Rebase failed or timed out, trying merge strategy...
 ! [rejected]  main -> main (fetch first)
backing off 3s (base=3 jitter=0 budget_left=1003s)...
=== Push attempt 2/8 (budget 1500s) ===
Rebase failed or timed out, trying merge strategy...
 ! [rejected]  main -> main (fetch first)
##[error]Commit/push budget 1500s exhausted before backoff; aborting
```

The numbers in that log (job log for run `47533161762`, reproduced identically in
`47522130183`) describe the whole failure:

| Phase | Cost | Why it happens |
|---|---|---|
| `git pull --rebase --autostash` | 240 s, **always times out** | `GIT_PULL_TIMEOUT: "240"`. The value was raised to 240 precisely so one rebase could finish; it still cannot move this tree in time. |
| `git pull --no-rebase -X ours` fallback | ~245 s | The rebase timeout falls through to a merge, which also has to move the tree. |
| `git push origin main` | rejected | 485 s of integration is ~35 commits of `main`. The base is stale before the push is attempted, so it is rejected with `fetch first` every time. |
| attempt 2 | same 485 s | Budget `1500 - 1003 = 497s` was left after attempt 1; attempt 2 needs ~490 s and then some, so the budget dies mid-retry. |

So the step was not unlucky. Integrating a ~6 GB working tree (47 generated files
staged out of `copy_trader_intel/data/`, `alpha_engine/data/portfolio_*.json`)
takes longer than the gap between commits on `main` (~14 s, ~2400 commits/day),
which guarantees the push is stale. Raising the timeouts (`90s → 240s`,
`900s → 1500s`, job `50 → 65 min`) — the three previous attempts at this — only
bought more time to lose the same race.

## 2. What changed

### `safe_commit_push.sh`: a new opt-in mode, not a change to the default path

`SAFE_COMMIT_INDEX_ONLY=1` skips pull/rebase/merge entirely. Each attempt:

```bash
git fetch -q --no-tags --no-recurse-submodules origin main   # current tip
git read-tree "$(git rev-parse FETCH_HEAD)"                  # origin's tree, private index
git add -f -- <files_to_add...>                              # overlay only our paths
git commit-tree "$tree" -p "$FETCH_HEAD" -m "$msg"           # parent IS the tip
git push origin "$commit:refs/heads/main"
```

The working tree is never touched, so there is nothing to move and nothing to
conflict: the commit is a child of the exact tip that was just fetched. If
another writer lands in the microseconds between fetch and push, the retry
rebuilds on a newer tip — it costs a fetch plus an index rewrite instead of 485 s.

Semantics are identical to the `-X ours` merge it replaces: caller-owned paths
win, every other path keeps origin's content, and there is no merge commit. The
mode is default-off, so the ~250 other workflows using this helper keep the
existing behaviour byte for byte.

The mode was added to the shared helper rather than inlined in the workflow
because the pull/rebase/merge machinery lives there; a workflow-level workaround
could not remove the 240 s rebase that runs before any push is attempted.

### `copy-trader-intelligence.yml`

```yaml
SAFE_COMMIT_INDEX_ONLY: "1"
MAX_TOTAL_SECONDS: "1500"
```

`GIT_PULL_TIMEOUT: "240"` is removed — nothing in this mode reads it, and leaving
it advertised a knob that no longer participates.

### Deliberately not changed

- The staging logic (47-path selection, `source_freshness.json` handling) is
  untouched: it was already correct and is cheap.
- `MAX_TOTAL_SECONDS` stays at 1500. It was sized for two expensive attempts; it
  now represents ~1500 s of cheap ones, which is roughly 300 retries' worth of
  headroom.

## 3. Verification

```
bash -n .github/scripts/safe_commit_push.sh          -> OK
python3 -c "yaml.safe_load(...)"                     -> yaml OK
actionlint .github/workflows/copy-trader-intelligence.yml -> OK
python3 -m pytest tests/test_safe_commit_push.py -q  -> 24 passed
```

The four new tests use the existing disposable-local-remote fixtures:

| Test | Asserts |
|---|---|
| `test_index_only_mode_reparents_onto_current_tip` | 40 commits behind → **one** push; no `pull`/`rebase`/`stash` invocation; our file wins; origin's `remote-only.txt` survives; unowned local edit is not published; the commit's parent **is** the remote tip (no merge commit, `rev-list --count == 42`) |
| `test_index_only_mode_recovers_from_a_lost_race` | first push rejected → second attempt rebuilds and succeeds (2 pushes) |
| `test_index_only_mode_skips_push_when_contents_already_match` | identical content → 0 pushes, exit 0 |
| `test_index_only_mode_is_off_by_default` | unset env → old pull path still runs |

`test_shallow_checkout_forty_commits_behind_preserves_changes` (existing) still
passes, so the default path is unchanged.

## 4. First end-to-end attempt (run 47546956701) — the fetch cap, not the race

Dispatched on the branch, the new path failed all 8 attempts, and the log said
why only after the rc/elapsed logging above was added:

```
=== Index-only push attempt 1/8 (budget 1500s) ===
##[warning]fetch of origin/main failed or timed out after 120s (GIT_NET_TIMEOUT=120s)
```

Eight attempts, each exactly 120 s, no git output at all: `timeout` had killed
every `git fetch`. `MAX_TOTAL_SECONDS` was never the constraint (1380 s of budget
was still unspent at attempt 1). So the step's real cost had two parts, and only
the second one was the race:

| Cost | Old path | Index-only, first attempt |
|---|---|---|
| Download origin/main's new objects | inside a 240 s rebase that was killed mid-transfer, then re-downloaded by the merge fallback | inside a 120 s `timeout` → killed, every attempt |
| Move the working tree / integrate | ~245 s merge fallback | **~0.6 s** (`read-tree` 231 ms + `add` 162 ms + `write-tree` 195 ms on 52,053 files, measured locally) |

That reframes the original failure: the 240 s rebase was timing out on the
download, not on conflict resolution, which is why raising it to 240 s and the
budget to 1500 s never helped. The merge fallback then re-downloaded the same
pack and by the time it finished, main had moved — the actual race.

Fix applied in this branch: `GIT_NET_TIMEOUT: "420"` for the workflow (one fetch
plus a retry fits the 1500 s budget), and the helper now prints the fetch's rc and
elapsed time so a killed fetch can never again be mistaken for a lost race.

## 5. Second attempt (run 47555293590): the fetch was the entire cost

With `GIT_NET_TIMEOUT=420` and the rc/elapsed logging in place, the answer was
unambiguous — four attempts, every one killed by the timeout:

```
=== Index-only push attempt 1/8 (budget 1500s) ===
##[warning]fetch of origin/main failed rc=124 after 420s (GIT_NET_TIMEOUT=420s)
... attempt 2: rc=124 after 420s ... attempt 3: rc=124 after 420s ...
##[error]Commit/push budget 1500s exhausted before backoff; aborting
```

**A full `git fetch origin main` of this repository takes longer than seven
minutes on the hosted runner.** Not the merge, not the rebase, not the conflict
resolution — the download. That also explains the original 240 s rebase timeout
and the "merge fallback" that never seemed to integrate anything: the fallback's
`git pull --no-rebase ... || true` was hitting the same wall and being ignored, so
the push was always against an unchanged base.

The download is not necessary. This mode builds the tree from origin's **tree**
objects plus files already on disk; it never reads origin's blob contents. So it
now asks for a blobless fetch first:

```
$ git clone --filter=blob:none --depth=1 --no-checkout <repo>
real 0m0.540s        # 52,062 files, 1.8 MB of objects
$ git fetch --filter=blob:none ... (incremental)   real 0m0.291s
```

against >420 s for the same repository fetched with blobs. `read-tree`, `add`,
`write-tree` and `commit-tree` all work in under 0.3 s on that blobless clone.
`SAFE_COMMIT_BLOBLESS_FETCH` defaults to `1`; if the server or the local git
refuses the filter, the helper falls back to a full fetch in the same attempt, so
the failure mode is the old behaviour rather than a new one. `GIT_NET_TIMEOUT`
rises to 600 s to cover that fallback.

## 6. Not yet verified

A run dispatched after the blobless change is still the end-to-end proof: it must reach
the commit step (~35 min) and print `fetched origin/main (...) in <n>s` followed
by `Pushed <sha> on index-only attempt N`. Until then this fix is verified by
unit tests, a real-repo local probe (52,053-file tree, concurrent writer landing
a commit per second: three attempts, two genuine rejections, final push landed
with a single parent and the other writer's commit intact, whole step 169 s
including backoff sleeps), and the production logs quoted above — not by a green
scheduled run.
