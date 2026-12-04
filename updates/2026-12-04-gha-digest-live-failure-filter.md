# Digest publishes live failures only (issue #1389, round 3)

## What was broken

The digest issue (#1389) listed **every** workflow whose latest run was red, with no
regard for whether anybody could act on it. The 415-record census in
`reports/gha_415_latest_runs_2026-12-04.json` shows 9 reds, of which **exactly one**
was a live `main` schedule (`Index All Creator Content`). The other eight were:

| Class | Count | Examples |
|---|---|---|
| `push` on a non-default branch | 3 | `Validation Gates (P0.0h)` on `investigate-litellm-port-conflict`; both `Ops - laptop *` on `ops/laptop-ssh` |
| workflow is `disabled_manually` | 2 | `Mermaid Test Deploy`, `DB Secret Scan` |
| one-off `workflow_dispatch` / stale `pull_request` | 3 | `Clear Channel Command`, `Won PNL Contradiction Backfill`, `CI Tests` |

Publishing all nine made a one-hourly reporter read like a catastrophe, which is how
"9 failing workflows" became a repo-wide rumour while the real live count was one.

## What changed

`tools/gha_raw_logs.py`

- `--exclude-disabled` — drops workflows whose `actions/workflows` state starts with
  `disabled`. The state map is one paginated call (415 records ≈ 5 requests) and is
  keyed by workflow **name**, because `gh run list --json` exposes no
  `workflowId`-to-name-free path (`workflowId` is not an available field; the run
  list does carry `workflowDatabaseId`).
- `--exclude-branch-runs` — drops a run when `event == "push"` and `headBranch` is
  not the default branch. The default branch is read from `/repos/{repo}`
  (`--default-branch` overrides), not hard-coded.
- Both default to **off**; the digest workflow turns them on.
- Excluded runs never have their logs fetched — they are counted and named only.
  That is deliberate: a disabled workflow's log is not evidence of anything.
- Report gains `excluded[]` (workflow, run id, conclusion, event, branch, reason)
  and `filters{}` (which filters ran, the default branch, and whether the state
  lookup actually succeeded).

Deliberately **not** excluded:

- `workflow_dispatch` one-offs — somebody asked for that run and may be waiting on it.
- `pull_request` runs on a feature branch — a PR is actionable work, unlike a push
  to an abandoned branch. (`CI Tests` is the single live entry this keeps alive.)
- A `push` whose `headBranch` is null — we cannot prove it is off-main, so it stays.

`.github/workflows/gha-failure-digest.yml`

- Passes `--exclude-disabled --exclude-branch-runs`.
- Strips the marked excluded block out of the **issue body** (`awk` between
  `<!-- excluded-reds:start/end -->`) and replaces it with one count sentence. The
  names/reasons stay in the step summary and the artifact, so nothing is silently
  dropped — only moved. This matters here: the repo's masking linter rejects
  invisible drops.
- Reworded the "all green" close comment: it said "the latest completed run of
  every workflow succeeded", which is false once non-live reds are excluded.

`render_md` also states the active filters and, when the workflow-state lookup
failed (rate limit / permission), says so **loudly** — a digest must never imply it
filtered disabled workflows when it could not.

## Verification

- `python3 -m py_compile tools/gha_raw_logs.py` — clean.
- `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/gha-failure-digest.yml'))"` — parses.
- `pytest tests/test_gha_raw_logs_filtering.py tests/test_gha_raw_logs_escape.py tests/test_gha_raw_logs_rate_limit.py` — **31 passed** (11 new for the filter).
- Filter replayed over the real census (no API needed):

```
reds in census: 9
LIVE after filter: 4
  CI Tests                     | pull_request       on fix/gha-commit-contention...  | active
  Clear Channel Command        | workflow_dispatch   on main                          | active
  Index All Creator Content    | schedule            on main                          | active
  Won PNL Contradiction Backfill | workflow_dispatch on verify/self-hosted-routing      | active
EXCLUDED: 5
  DB Secret Scan               | disabled_workflow
  Mermaid Test Deploy          | disabled_workflow
  Ops - laptop SSH setup       | push_on_non_default_branch
  Ops - laptop sshd in WSL ... | push_on_non_default_branch
  Validation Gates (P0.0h)     | push_on_non_default_branch
```

## Limitations

- The live end-to-end run (`--latest-failing` against the real API) could not be
  executed in this session: the account's 5000/hr REST bucket was exhausted (the
  tool retried twice, printed its rate-limit warning and gave up, as designed). The
  digest itself runs with `github.token`, which has its own per-repo bucket, so the
  scheduled run is the first real proof — check the next digest issue body.
- `pull_request` reds on abandoned branches are still treated as live. Narrowing
  that needs a staleness rule (e.g. "PR closed or >7d old"), which is a separate
  decision, not a filter default.
