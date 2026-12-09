# `Workflow lint (actionlint)` red on `main`: two `concurrency.queue` users with no exemption

Date: 2026-12-09
Last red run: 48226233915 (`main` @ `ac10fde1f5`, 04:08Z)

## What was broken

```
actionlint: 1.7.7
workflow files matched: 421 (minimum 300)
.github/workflows/deploy-battleground-ftp.yml:27:3: unexpected key "queue" for "concurrency" section.
.github/workflows/deploy-findcryptopairs-ftp.yml:27:3: unexpected key "queue" for "concurrency" section.
##[error]Process completed with exit code 1
```

`queue: max` is **valid GitHub syntax**: added 2026-05-07, it allows up to 100
pending runs per concurrency group (and cannot be combined with
`cancel-in-progress: true`). actionlint does not model the key
(rhysd/actionlint#657), so this repo keeps a *scoped* exemption list in
`.github/actionlint.yaml` — one entry per workflow that actually uses the key,
deliberately never a blanket `-ignore`, because a blanket flag would also swallow
a genuinely mistyped `concurrency` key in the other 400+ workflows.

The two FTP deploy workflows were changed at 04:08Z (`a9cb30bd`, `ac10fde1`) from
cancelling publishes to queued, non-cancelling ones, and started using
`queue: max` — but the exemption list was not extended in the same commit.

The workflows themselves are sound: their runs at 04:08Z and 04:11Z completed
`success`, which is direct evidence GitHub accepts the key. Only the lint gate
disagreed.

`tests/test_workflow_lint_gate.py::test_the_exemption_set_equals_the_set_of_queue_users`
failed identically, so this was a real gate failure rather than a stale lint:

```
E  uses queue, not exempted:
E     ['.github/workflows/deploy-battleground-ftp.yml',
E      '.github/workflows/deploy-findcryptopairs-ftp.yml']
```

## What was changed

`.github/actionlint.yaml`: added the two scoped `queue` exemption entries under
the existing "Drop an entry when actionlint models the key" block, bringing the
list to 22 — exactly the number of workflows that use `concurrency.queue`.

Nothing else. The workflow files themselves are untouched: `queue: max` is the
behaviour those two commits intended.

## How it was verified

Run with the **same binary the gate pins** (actionlint 1.7.7, linux/arm64):

```
$ actionlint --version
1.7.7

$ actionlint -no-color -shellcheck= .github/workflows/*.yml
exit=0                     # 421 files, including both deploy-*-ftp.yml

$ python3 -m pytest tests/test_workflow_lint_gate.py -q
12 passed

# exemption set == user set, recomputed independently of the test:
exempt: 22 users: 22
USERS WITHOUT EXEMPTION: []
EXEMPT WITHOUT USER: []
```

## The other reds in this cycle (all fixed elsewhere, not by this PR)

| Red | Fixed by |
|---|---|
| `now-scanner.yml` duplicate top-level `env:` (started the cycle) | #1729, `e46b84cb` |
| `tests/test_workflow_pythonpath.py` (`assert 0 == 1`, run 48217150313) | #1728; module passes 13/13 on `ed8f1fca` |
| pin-floor ratchet (`prereg-denominator-guard.yml` at v6) | `1e332cdd` |
| `denominators` / `test_page_does_not_turn_a_missing_hurdle_into_zero` | #1735, `ed8f1fca` |
