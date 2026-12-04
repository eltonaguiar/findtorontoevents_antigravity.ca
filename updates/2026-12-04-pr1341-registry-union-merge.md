# PR #1341: unblocking without dropping a verdict (2026-12-04)

`buffy/hourly-edge-lab-20261202` had been CONFLICTING against `main` since the
hourly lab work landed. The only conflict was `reports/hypothesis_registry.json`,
the M-107 pre-registration registry.

## What was wrong

- `main` had 141 hypotheses, the branch 165, with 110 ids in common.
- 5 of the shared ids differed in substance, and not cosmetically. The branch
  carried `audited_utc` / `refuted_by` / `baseline_1line` on `E-ANON-001`,
  `H-103` and `H-120` — an audit that REFUTED those hypotheses — while `main`
  still held the pre-audit `TESTED_PASS` / `SUPPORTED` status.
- `H-201` was the same pre-registered test recorded twice with different keys:
  `main` had `name`/`spec`/`registered_at`/`frozen`/`source`, the branch had
  `status: FORWARD_ACCRUING` plus the acceptance criteria and description.
- An earlier squash-rebase of this PR had resolved the conflict by taking
  `main`'s registry wholesale, which is exactly how a refutation gets lost.

## What changed

- Merge `origin/main` into the branch (no force, no history rewrite) in a
  throwaway worktree, then resolve the registry as a **union**:
  - 110 shared ids keep the branch entry (its audited verdict is newer than
    main's pre-audit status; the registry is append-only), with main keys the
    branch lacked added back (`frozen`, `registered_at`, `spec`, `source`),
  - 55 branch-only ids appended,
  - 31 main-only ids preserved,
  - `H-201` is now one entry: branch status + main registration metadata.
- 196 hypotheses, 196 unique ids, and a `merge_note` in the file recording the
  counts so the next merge does not have to rediscover them.

## Verification

```
python3 -m pytest tests -k "hypothesis_registry or prereg" -q
→ 27 passed, 6 skipped, 8594 deselected
```

JSON parses; `H-201` reads `FORWARD_ACCRUING` with `frozen: true`; `H-103` reads
`REFUTED - baseline-battery audit: ...`. PR #1341 now reports
`MERGEABLE`.

## Not done

- The PR is not merged, and no other lane's PR was merged: pushing someone
  else's commits to `main` is not mine to do.
- The 5 reviewed differences are resolved in favour of keeping the refutation;
  if `main`'s statuses were later re-tested properly, that evidence belongs on
  top as a new verdict, not as an overwrite.
