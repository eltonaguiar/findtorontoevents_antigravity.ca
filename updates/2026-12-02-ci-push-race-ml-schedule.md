# CI push-race classification, scheduled ML selection, and event scrape gate

## Scope and status

- Worktree: `/home/eaguiar2015/findtorontoevents_antigravity.ca.worktrees/fixgithub-actions-issues-20261202`
- Branch: `fix/ci-push-race-ml-schedule-20261202`
- Initial base: `origin/main` at `b524e113881209252b0a9d377fb4f5ffd8ba03ec`.
- Initial validation was local only, without remote pushes, PRs, merges,
  workflow dispatches, or changes to the original checkout or its paper workers.
- Three verified defects fixed. The proposed shallow-history cause of the
  copy-trader timeout was not reproduced; no speculative history workaround
  was added.

## What was broken

1. OBI run `46955545732` rejected a push with `cannot lock ref` and an expected
   SHA containing `401`. The bare `401|403` authentication regex in
   [safe_commit_push.sh](../.github/scripts/safe_commit_push.sh) classified the
   SHA as an authentication failure and aborted without retrying.
   The separate existing-commit retry path also bypassed authentication
   classification and accepted push exit status zero without actually invoking
   its remote-HEAD verification.
2. Both training selectors in
   [ml-model-autotraining.yml](../.github/workflows/ml-model-autotraining.yml)
   required a dispatch `model_type`. Cron events lack that input, so neither
   model could train even when `needs_training` was true.
3. Copy-trader run `46945853402` had repeated 60-second pull timeouts and
   fetch-first push rejections. Its checkout defaults to depth 1, but those logs
   alone do not prove shallow history caused the timeout.
4. The parent runtime audit found one success and seven skips in the last eight
   event-scrape runs. The two crons fire at 23:58 Toronto in their respective
   seasons, but [scrape-events.yml](../.github/workflows/scrape-events.yml)
   checked the current execution hour. A delay past midnight rejected the
   intended scrape; a delayed inactive seasonal cron could also pass at 23:00.

## Changes

- Classify ref-lock/non-fast-forward races before authentication, setting
  `prior_push_rejected=true` before retrying.
- Match explicit credential errors and bounded HTTP status codes, not bare
  numeric substrings.
- Route existing-commit retries through the same push/authentication/backoff
  path. A successful re-push after a rejection must pass `_remote_has_head`;
  an unverified success continues retrying and ultimately fails nonzero.
- Make non-dispatch events eligible for both model types while retaining the
  `needs_training` requirement and manual all/consensus/quality/risk selection.
- Add [helper regressions](../tests/test_safe_commit_push.py) and a
  [model-selection truth table](../tests/test_ml_autotraining_schedule.py).
- Evaluate the scrape cron's occurrence in Toronto, anchored to the workflow
  run's immutable `created_at` rather than the execution/rerun clock. Resolve
  the preceding occurrence of the triggering daily cron, then apply Toronto's
  timezone rules at that occurrence. This preserves the seasonal selection
  across midnight, DST changes, and runner queues longer than 24 hours without
  reconstructing the original date from the execution clock.
- Manual scrape dispatch bypasses the time/API check. Scheduled runs use one
  read-only Actions metadata request, bounded to 30 seconds; added `actions:
  read` and the standard `GH_TOKEN` binding. Missing metadata, invalid timestamps,
  and unknown schedules fail explicitly instead of producing successful skips.
- Add [scrape gate regressions](../tests/test_scrape_events_schedule.py).

## Verification

Commands from the worktree:

```sh
python3 -m pytest -q tests/test_safe_commit_push.py tests/test_ml_autotraining_schedule.py tests/test_scrape_events_schedule.py --tb=short
bash -n .github/scripts/safe_commit_push.sh
git diff --check
```

Results: **50 passed in 4.14s**; shell syntax and whitespace checks passed.
No tests skipped and no packages installed. Git tests use disposable local
`file://` bare remotes, not GitHub; their wrapper bypasses sleep and injects
push failures while real Git handles clone/stash/pull/commit/push/verification.

Initial red/green proof: copied the first two test files into a temporary directory with
the helper and workflow obtained via `git show HEAD:<path>` at the base above,
then ran:

```sh
python3 -m pytest -q --tb=no tests/test_safe_commit_push.py tests/test_ml_autotraining_schedule.py
```

Unchanged base: **13 failed, 27 passed in 4.27s**, including failures for both
scheduled training steps. Temporary baseline files were automatically removed.

Cases cover SHA substrings `401`/`403`, real HTTP 401/403 and other explicit
credential failures, authentication failure on an existing-commit retry,
nonzero retry exhaustion, false successful re-push without remote delivery,
and scheduled/manual selectors with training required and not required.

Scrape follow-up red/green proof, before editing the gate:

```sh
python3 -m pytest -q tests/test_scrape_events_schedule.py --tb=line
```

Original gate: **9 failed, 1 passed in 0.20s**. Combined with the fix, all ten
new cases pass. These execute the actual YAML gate script with fake `date` and
`gh` commands, covering winter/summer execution after midnight, inactive crons
in both seasons, both DST transitions, a queue over 24 hours, manual dispatch
without an API call, API failure, and an unknown cron. They never run a scraper.

## Shallow-history experiment and remaining blocker

The local reproduction clones a bare remote with `--depth=1`, leaves a
generated-file modification plus an unowned tracked-file modification in the
worker, advances the remote by 40 commits on an unrelated file, then runs the
exact helper invocation:

```sh
bash .github/scripts/safe_commit_push.sh "generated update" generated.json
```

This scenario passes on **both unchanged base and fixed helper**, with one push
and no pull fallback. Assertions verify remote HEAD equals worker HEAD, generated
output reaches the remote, all unrelated remote updates survive, the unowned
local edit remains local, and that edit is not committed.

Therefore depth 1 plus 40 new remote commits does not itself reproduce the
reported timeout. The blocker is evidence identifying what consumed those
60 seconds in the production fetch/rebase; the small local remote cannot
reproduce GitHub/network/large-repository latency. No deepen, full-history fetch,
reset, unrelated-history merge, or copy-trader workflow change was added.
Further work needs timing/trace evidence from the failing production operation
before choosing a history or timeout fix.

## Preservation review

Inspected the complete helper diff: declared-path staging, stash ownership
resolution, conflict-marker refusal, retry count, network timeout, and backoff
remain intact. No destructive recovery logic or success-shaped fallback added.

A separate whole-file comparison normalized just the two model selectors and
confirmed the workflow then matched the base byte-for-byte: triggers,
concurrency, training-condition computation, regression and commit gates,
artifact/notification conditions, and all other steps were unchanged.
The copy-trader workflow is also unchanged.

For the scrape follow-up, both cron expressions, manual trigger, concurrency,
runner selection, gate/scrape timeouts, downstream `needs`/`if`, and the entire
production scrape job remain unchanged. Only the gate logic, its read-only
metadata permission/token binding, and stale timing comments changed.
During rebase, PR #1353 independently added prompt/low-speed protection, a total
retry budget, ref-lock classification, and bounded HTTP-status matching. Those
upstream protections are preserved. The combined helper keeps both sets of
explicit ref/auth cases while adding common existing-commit retries and remote
delivery verification; the ML selectors and scrape gate are unchanged from review.
After rebasing onto `1c78ed13aca9` and integrating those protections, the same
combined command passed again: **50 passed in 4.31s, zero skipped**; Bash syntax
and staged whitespace checks also passed.

Local tests do not establish live Actions health. Merge status and subsequent
workflow runs must be verified separately. Existing intentional safety/no-change
skips remain.
