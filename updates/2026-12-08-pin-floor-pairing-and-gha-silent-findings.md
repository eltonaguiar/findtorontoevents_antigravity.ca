# Pin/floor pairing for six Dependabot PRs, plus what the GHA tracker was hiding

Date: 2026-12-08

## What was broken

### 1. Six `actions/*` bumps could not pass the floor guard on their own
`tests/test_action_pin_baseline.py::test_floor_tracks_the_highest_major_in_use` asserts
that every action's `MIN_MAJOR` floor equals the highest major actually pinned under
`.github/workflows`. Dependabot only rewrites the `uses:` lines. So each bump PR moved
the pin to the new major while the floor stayed behind:

```
E   AssertionError: Workflow action floors are behind current usage:
E   assert not ["actions/checkout: floor v6 but v7 is in use - raise MIN_MAJOR['actions/checkout'] to 7"]
```

That is the guard working as designed. The PRs were red for a real reason, not noise.
Four of the six (`download-artifact` 8, `upload-pages-artifact` 5, `deploy-pages` 5,
`setup-node` 7) additionally showed CLEAN, i.e. a green check from a run that predated the
guard being gating. Merging those blind would have turned main red the same way #1598 and
#1599 did earlier today (fixed in #1638).

### 2. Branch drift: main added pins the bot never saw
`actions/checkout` v7 also failed after raising the floor, because main had added seven
workflow files pinning `actions/checkout@v6` after the Dependabot branch was cut
(`_schedule-fields.yml` among them). Floor and pins have to move together, so those were
re-aligned on the branch.

### 3. A fixture that had silently rotted
`test_violation_reported_below_floor_and_clean_at_or_above` hardcoded `v5`/`v6`/`v7` as
"below/at/above the floor". It only passed while `checkout` was at v6, exactly the rot its
neighbouring test (`test_untracked_action_is_not_held_to_a_floor`) documents in its own
comment. It now derives all three from `MIN_MAJOR["actions/checkout"]`, which is strictly
stronger and cannot rot on the next bump. No assertion was relaxed.

## What changed

Six branches, each with `MIN_MAJOR[slug]` raised to the new major, the remaining pins of
that action re-aligned, and the fixture made floor-relative where it applied:

| PR | action | floor |
|----|--------|-------|
| #1595 | `actions/setup-node` | 6 -> 7 |
| #1597 | `actions/checkout` | 6 -> 7 |
| #1600 | `actions/download-artifact` | 6 -> 8 |
| #1601 | `actions/setup-python` | 6 -> 7 |
| #1602 | `actions/upload-pages-artifact` | 4 -> 5 |
| #1603 | `actions/deploy-pages` | 4 -> 5 |

## Verification

`python3 -m pytest tests/test_action_pin_baseline.py -q` -> **9 passed** on each of the
six branches after the edit (before: 2 failed on checkout, 2 failed on setup-python).

## Separately: 98% of tracker findings sit on green runs

While auditing actions, `reports/gha_tracker/gha_job_tracker.sqlite3` showed **644 of 657
findings recorded against runs that concluded `success`**. Categories: `http_404` 216,
`module_not_found` 111, `http_401_403` 94, `missing_file` 94, `rate_limited` 56,
`timeout` 35, `asset_class_mismatch` 30, `flaky_retry_pass` 12.

Root cause of the 111 `module_not_found`: `KIMI_RISEOFTHECLAW/live_scanner.py` builds
`Path(__file__).resolve().parent.parent / "ALPHA_ENGINE"`, but the directory is
`alpha_engine` (lowercase). On Linux the import always fails and the `except` branch
substitutes a flat 0.7% round-trip cost with TP adjustment disabled, so no cost-aware
number in Rise-of-the-Claw uses the real per-symbol model. It works on Windows
(case-insensitive), which is why local runs never showed it. Reproduced from the repo
root:

```
ModuleNotFoundError: No module named 'transaction_costs'
```

NOT fixed here: switching to the real cost model changes published PnL, so it needs an
owner decision and possibly a re-publish rather than a quiet patch.

Unrelated, also noted: `alpha_engine/production_scanner.py` fails to import as a package
(`cannot import name 'DATA_DIR' from 'config'`) because repo root is inserted at
`sys.path[0]` and a `config/` **directory** exists there. Script invocation
(`python alpha_engine/production_scanner.py`, what the workflows use) is unaffected.
