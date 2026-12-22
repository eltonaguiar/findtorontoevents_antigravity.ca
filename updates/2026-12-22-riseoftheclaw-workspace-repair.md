# Repair the stale gx10 workspace before Rise of the Claw's first python step

## What was broken

Two runs on 2026-12-21 died on `gx10-arm64-linux` with a file that exists on main:

| run | time | error |
|---|---|---|
| `50929269625` | 23:51 | `python: can't open file '.../KIMI_RISEOFTHECLAW/live_scanner.py': [Errno 2] No such file or directory` |
| `50924421244` | 23:23 | same |

`live_scanner.py` is 449,228 bytes on main.

## Cause, and why it is not this workflow's fault

The repository's own comment on `daily-feed-summary.yml` (removed in `ce90f872b`) names it:

> This job runs on `vars.ACTIONS_RUNNER_LABEL == gx10`, a **reused runner whose workspace
> persists between jobs**. A sparse checkout leaves `core.sparseCheckout=true` and
> **~59,772 skip-worktree bits** in `.git`. The next job asks for a normal full checkout,
> inherits both, gets exit 0, and works against a tree that is missing almost everything.

Reproduced independently: with the skip-worktree bit set and the file deleted,
`git reset --hard HEAD` leaves it **absent**; clearing the bit with
`git update-index --no-skip-worktree` and running `git checkout --force HEAD -- <path>` restores it.
That is exactly what `.github/actions/recover-workspace` does.

The trigger was removed by the owner. This change is the **repair** if a sparse checkout
returns, not the fix for those two runs.

## What changed

One step immediately after `actions/checkout@v7` in `torontoevent-deploy-riseoftheclaw.yml`:

```yaml
      - name: Recover stale runner workspace
        uses: ./.github/actions/recover-workspace
        with:
          required-files: KIMI_RISEOFTHECLAW/live_scanner.py KIMI_RISEOFTHECLAW/signal_tracker.py tools/ftp_deploy_guard.py
```

15 insertions, 0 deletions. The existing `Assert required files are present` step already
names the same three paths; it is kept, and now runs after the repair rather than instead of it.

## A defect caught twice by the same mistake, worth recording

The first attempt spliced the step between `uses: actions/checkout@v7` and **that step's own
`with: fetch-depth: 1`**, producing a duplicate `with:` key. GitHub rejects such a file, so the
workflow would have failed to load on **every** trigger — worse than the bug it repaired:

```
actionlint: 51:9: key "with" is duplicated in element of "steps" section
```

Peer review caught it, it was fixed, and then **I reintroduced it on a fresh base** because my
anchor `"        uses: actions/checkout@v7\n"` matched as a *prefix* of a block that continues
with `with:` — so the insert landed inside the checkout's mapping again. The anchor must include
the trailing `with:` block. Both incidents are the same root error: **anchoring an insertion on
a line that is a prefix of a larger block.**

`PyYAML` accepts the duplicate silently; only `actionlint` reports it. A parse check is not a
workflow check.

## Verification

- `actionlint -no-color -shellcheck= -pyflakes=` — clean.
- Checkout still carries `{'fetch-depth': 1}`; the repair is step index 1; 13 steps total.
- `git diff --numstat` → `15 0`, LF endings preserved.
- No regression on a clean workspace: the composite takes none of its repair branches and
  exits 0 (verified separately against a throwaway repo).

## Not verified

- **Not run on a gx10 runner.** The composite's repair was verified by reproduction, not by a
  dispatch.
- `runs-on` is `vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest'`, so a dispatch may land on a hosted
  runner, where this state does not occur and the step proves nothing either way.

## Known gaps in the composite (pre-existing, owner calls)

The action file is unchanged here and is byte-identical to main. Peer review found:

1. A path with **both** skip-worktree and assume-unchanged reports lowercase `s`, which the
   `[ "$flag" = "S" ]` test misses — a silent no-op for the four callers that pass no
   `required-files`.
2. The restore is one `git checkout` per missing path (~68 ms/file measured); on this repo's
   60,423 tracked paths a broadly short tree costs ~1 hour against `timeout-minutes: 30`.
3. A **directory** at a tracked file path passes both the restore and the `required-files` gate,
   so the consumer fails later with an unrelated-looking error.
