# PR #1375: absorb main (153 strategies) and land the falsifier/cluster work

**Date:** 2026-12-04
**Branch:** `hub/buffy-prereg-trendvol` (PR #1375)
**Merge commit:** `origin/main` merged into the hub branch — **no conflicts**.

## What was broken

PR #1375 had been `CONFLICTING/DIRTY` since my lab row landed. The cause was
NOT a textual clash in `tools/strategy_hub.py`: main's file is still the 853-line
"strategy hub v1" (`a4319711a85c`), and the branch carries the 2367-line version.
The branch's merge base with main (`7f937cf4fa22`) already held main's content for
that file, so only one side had changed it. The trial merge is clean:

```
git merge --no-commit --no-ff origin/main
Automatic merge went well; stopped before committing as requested
git diff --name-only --diff-filter=U   ->   0 files
```

## What changed

1. Merged `origin/main` into `hub/buffy-prereg-trendvol` (no conflicts).
2. `tools/strategy_hub.py` is 2367 lines and keeps all of this branch's work:
   `clustered_stats()` (per-date means, t across dates), `falsifier_check()`
   (machine-read `mean net <= 0 at n>=N`, `t < X`, `PF < X`, `excess <= 0`),
   `apply_falsifiers()` after the benchmark pass, `bracket_audit()` (the honest
   "0 of 1,065 bracket trades record a level" line) and the `tie_break` column.
3. Re-rendered from the merged tree: **153 strategies, 7 agents, 0 errors
   (+2 alias declarations excluded from the count)** — up from 150 strategies
   before the merge.

## The #1381 finding (worth recording)

`gh pr merge 1381` reported "already merged"; its squash commit `3be84ed5a2ec`
(PF recompute from ledger sums `0.28 -> 2.15`, horizon/Status column alignment,
top-level `current_pick`, 94 lines changed in `tools/strategy_hub.py`) is **not an
ancestor of `origin/main`**:

```
gh pr view 1381 --json baseRefName    ->  base=feature/strategy-hub-on-main
git branch -r --contains 3be84ed5a2ec  ->  origin/feature/strategy-hub-on-main
```

That PR targeted `feature/strategy-hub-on-main`, not `main`. Its fix IS live where
the page is served from (the theorylab `:8099` worktree runs the hub lineage), so
nothing is lost — but `main` still holds hub v1 and will keep diverging until the
feature branch is merged or main takes the hub lineage. That is a repo-owner call,
not mine to force.

## How it was verified

```
cd .kb/hub-on-main
python3 tools/strategy_hub.py --check
  -> 153 strategies, 7 agents, 0 errors (+2 alias declaration(s) excluded from count)
grep -cE "^def clustered_stats|^def falsifier_check|^def apply_falsifiers|^def bracket_audit|tie_break"
  -> 13
```

## Second merge round: #1382 horizon declarations

Main moved five more commits while this was running (#1382 `buffy/hub-horizon-declarations`
plus a `f76c983d0bc4` merge). That round's only conflict was **my own**
`docs/strategy_hub/submissions/buffy.json`: main's copy carried a `horizon` on all
115 rows and refreshed `data_source`/`rule`/`evidence` on 14 of them, while this
branch carried 6 buy-and-hold baselines (BH-SPY/QQQ/GLD/BTC/NVDA/MSFT) that main
lacked. Resolved as a union: main's 115 refreshed rows kept verbatim, the 6 BH
rows re-applied (they already declare `horizon: LONG_TERM`).

Result: 121 rows, no conflict markers, status now
`{ELIMINATED: 7, OBSERVE: 107, BLOCKED_ON_DATA: 17, ACCUMULATING: 18,
CANDIDATE: 2, FORWARD: 2}` — the label shift from the first render is main's
refreshed evidence, not a change of rule.

Five rows still carry no `horizon`: PC-03, PC-12, MC-03, MC-04 (screen/reject
rules that never take a position, `hold: n/a`) and
LAB-MEMECOIN-oversold_rsi (`hold: see book`). `horizon_of()` already
returns `{'code': None, 'label': 'undeclared', 'source': 'none'}` for exactly
this case, and the page prints **undeclared**. That is left as-is on purpose:
writing a horizon onto a filter rule that never holds a position would be a
number nobody measured.
