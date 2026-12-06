# 2026-12-06 — Scanner exit-128, the silent-revert root cause, and the hub chips

Three defects, all found by following the one live red on main after PR #1532 merged.

## 1. `Multi-Asset Copytrader Scanner v2` died with exit 128 every ~25 minutes

**Symptom.** Runs `47645576426` (11:46Z), `47648769546` (12:21Z), `47651164324` (12:46Z):
`Commit and push changes` commits fine (`[main 423615df] Auto-update … 10 files changed`)
and then, **65 ms later**, `##[error]Process completed with exit code 128`. Nothing was
pushed, and no git error was printed.

**Cause.** The step used the pattern

```bash
git pull --rebase -X theirs origin main 2>/dev/null || {
  git rebase --abort 2>/dev/null
  ...
}
```

Bash keeps `errexit` ON inside the body of a `||` group (the step runs under
`bash -e {0}`). `git rebase --abort` exits **128** when no rebase is in progress —
which is exactly the state after a pull that failed for any other reason (ref race,
network). So the group's *first* command killed the step, and `2>/dev/null` hid the
message. The recovery commands and the 5-attempt retry loop were dead code: the
commit was created locally and then thrown away with the runner.

**Reproduced locally** with the same block and a failing pull: `STEP_EXIT=128`, no
output, `REACHED_END` never printed.

**Fix.** `if ! git pull …; then` with every recovery command explicitly non-fatal
(`|| true`) and the pull's stderr visible:

```bash
if ! git pull --rebase -X theirs origin main; then
  echo "::warning::rebase pull failed on attempt $i — recovering"
  git rebase --abort 2>/dev/null || true
  ...
fi
```

Applied in `multi-asset-scanner.yml` and in both blocks of `luxalgo-signals.yml`
(lines 49 and 75 were the only other unguarded aborts in the repo; the other ~25
workflows already write `|| true`).

**Verification.** Re-ran the repro with the fixed block: the real git error prints,
the recovery runs, both retries run, `STEP_EXIT=0`.

**Regression guard.** `tools/guard_bare_git_add.py` now flags `git rebase --abort`
without `|| true` / `|| :`, with 5 new tests in `tools/test_guard_bare_git_add.py`
(29 total, including a repo-wide "shipped workflows are clean" assertion).
`bash -n` and the YAML parse are clean on both edited workflows.

## 2. Why the sweep from #1532 had silently disappeared from main

The scanner file on main was back to the old blanket `git checkout --theirs -- alpha_engine/data/`
when this session started, even though #1532 merged at 16:19Z. Bot commit
`fd2ad6a5d086` ("QuanEngine [2026-12-06 16:19 UTC] … [skip ci]", 16:24Z) reverted:

| Path | Lost |
|---|---|
| `.github/workflows/{audit-dashboard,claudes-test-portfolios,luxalgo-signals,ml-model-autotraining,multi-asset-scanner,weekly-strategy-scorecard}.yml` | the scoped-commit sweep |
| `AGENTS.md` | 3 path-registry rows |
| `audit_dashboard/template.html` | the validation-gate panel (64 lines) |
| `tools/copy_trading_validation_gate.py` | the whole `--by-asset-class` implementation (183 lines) |
| `tests/test_copy_trading_validation_gate.py` | 13 tests (133 lines) |
| `tools/guard_bare_git_add.py`, `tools/test_guard_bare_git_add.py` | the blanket-checkout rule + tests |
| `tools/deploy_audit_files.py` | the page registration |

**535 lines of hand-written code**, reverted by a job whose commit message says "forward tracker".

**Root cause** — `.github/scripts/safe_push.sh`, last-resort replay path:

```bash
git reset --soft FETCH_HEAD     # keeps the INDEX
...
git commit                       # index is this job's STALE checkout tree
```

`reset --soft` keeps the index, and that index still holds every blob from the job's
checkout. Committing it records every file main changed since that checkout as a
revert. The existing guard in the same block only repaired **deletions**, so
modified-file reverts — like six workflows and the dashboard panel — passed through
green and unnoticed.

**Simulated both paths** in a scratch repo with a genuinely stale depth-1 clone,
main having moved since the checkout:

```
--- old: guard.txt=v1  AGENTS_new.md=DELETED  files_in_commit=AGENTS_new.md data/picks.json tools/guard.txt
--- new: guard.txt=v2-sweep-fix  AGENTS_new.md=present  files_in_commit=data/picks.json
```

The old path reverts a hand-written file and deletes a new one in a commit that
looks like a data refresh. That is the `fd2ad6a5d086` signature exactly.

**Fix.** Replay only what the job itself wrote: remember `HEAD`, take
`git diff --name-only ${OURS}^ ${OURS}` (the job's own commit), hard-reset to the
remote tip, check out just those paths, commit. Nothing else from the stale index
can ride along. The old `reset --soft` path is kept only as an `elif` fallback if
the hard reset fails.

**Verification.** `bash -n .github/scripts/safe_push.sh` clean; the scratch
simulation above shows the new replay commit containing exactly one path.

## 3. #1530 merged while blocked, deleting the hub's uncertainty disclosure

The #1530 review comment went up after the PR merged (18:07Z, `7da700a5ae0f`), so the
regression is live on main: `tools/strategy_hub.py` has no `_uncertain_chip` /
`_conf_chip` at all. A row whose claimed stats have **no per-trade ledger** now
renders identically to one backed by a ledger — the same regression that got #1517
rejected and salvaged source-only as #1529.

Restored, mirroring the pre-#1530 code:

* `_is_declared_only` / `_uncertain_chip` — `proof_status == "declared_only_no_ledger"`
  → `UNCERTAIN` chip with the `declared_only_no_ledger` tooltip;
* `_conf_note` / `_conf_chip` — `confirmation_note` → escaped `CONFIRMATION: …` chip;
* the `{uncertain}{conf}` placeholders in the status cell and their `.format()` kwargs;
* `"forward_window": s.get("forward_window")` in the row payload, which #1530 also
  dropped while the dedupe union kept writing it.

**Verification.** Rendering a `declared_only_no_ledger` row with a `confirmation_note`
executes the chip format string (it would `KeyError` on a missing placeholder);
rendering the same row without those fields produces no chips. The generated HTML
page itself was not opened in a browser.

## Also restored

PR #1532's full footprint, taken from its intact commit `a330111839b6`: the six
workflow sweeps, `AGENTS.md` registry rows, the dashboard panel, the validation-gate
tool + 13 tests, the guard rule + tests, `tools/deploy_audit_files.py`, and the board
snapshot. Without that, #1532's merge was cosmetic — the artifacts survived only
because a stale index cannot revert files it never had.

## Checks run

| Check | Result |
|---|---|
| `pytest tools/test_guard_bare_git_add.py -q` | 29 passed (24 + 5 new) |
| `pytest tests/test_copy_trading_validation_gate.py -q` | 49 passed |
| `python3 tools/guard_bare_git_add.py` | exit 0, no violations |
| `bash -n .github/scripts/safe_push.sh` | clean |
| YAML parse on 6 edited workflows | clean |
| exit-128 repro, before / after | 128 silent / 0 with correct retries |
| stale-checkout replay sim, old / new | reverts + deletes / single owned path |
| hub render, declared-only row | chips render; absent without the fields |

Not verified: the real scanner run has not executed yet (needs the next cron tick on
main), and the hub page was not viewed in a browser.

## 4. Pre-existing CI red that was blocking every PR (`qa-market-validation` test)

`tests/test_qa_workflow_does_not_revert_sources.py::test_qa_workflow_stages_only_its_own_artifact`
was failing on main (both it and the workflow are byte-identical to `origin/main`),
which is why CI Tests has been red on pushes since before this session. The workflow
now hands the artifact to `safe_commit_push.sh "<msg>" "$A"` instead of writing
`git add "$A"` inline, and the test still asserted the literal old line.

Fixed by asserting the invariant instead of the spelling: no blanket `git add -A` /
`git add .` anywhere, the artifact is named explicitly as the helper's pathspec
argument, and `safe_commit_push.sh` itself stages only the paths it is given.
**Not** weakened: a call without `"$A"` still fails, and the helper is now checked
too. `pytest tests/test_qa_workflow_does_not_revert_sources.py` → 2 passed.
