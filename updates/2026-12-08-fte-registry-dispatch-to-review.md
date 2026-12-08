# FTE → review registry dispatch (2026-12-08)

## What was broken

`docs/strategy_hub/kyt_preregistrations.json` is the source of record and the
review repo `eltonaguiar/antigravity_review_Nov192026` gates every commit
against its mirror of that file. The review repo already listens for a
`repository_dispatch` of type `fte-registry-changed` (workflow
`.github/workflows/registry-sync.yml`, id 445109328) and repairs the mirror from
the source of record — but nothing in this repo ever sent that event. The only
automatic path was the review side's 6-hourly schedule, so a registry change
here could leave the review mirror stale for up to six hours, and any review
commit in that window went red.

## What changed

* `.github/workflows/dispatch-registry-changed.yml` — new workflow. On `push` to
  `main` with `paths: [docs/strategy_hub/kyt_preregistrations.json]` it POSTs
  `repository_dispatch` to `eltonaguiar/antigravity_review_Nov192026` with
  `event_type: fte-registry-changed` and `client_payload.source_commit =
  ${{ github.sha }}`. Three attempts, 5 s / 15 s backoff, on 5xx/429/connection
  failure only; a 4xx fails immediately because a bad token will not fix itself.
  It prints the source commit it sent and writes it to the job summary.
* The token is the existing repo secret `GH_PAT`. `GITHUB_TOKEN` cannot be used
  for a cross-repo dispatch: it is scoped to the repo running the job, so the
  API refuses it.
* `docs/strategy_hub/kyt_preregistrations.json` — one sentence appended to
  `note` recording the wiring. Nothing else in the file moved; this commit is
  also the live test of the workflow (the push touches the registry path).

The sender holds no mirror logic, never runs `registry_sync.py`, and never
writes to the review repo's files: the review gate stays the verifier.

## How it was verified (production, 2026-12-08)

| step | run / commit | result |
|------|--------------|--------|
| FTE push touching the registry | `062ed43` committed 06:39:06Z | also added this workflow, so the push was the live test |
| sender workflow | [48003982338](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48003982338) | green; log prints `dispatching fte-registry-changed for source_commit=062ed430741c36f096b0bcbfd03bb9013ef7e31d` then `dispatch accepted by eltonaguiar/antigravity_review_Nov192026: HTTP 204 on attempt 1` at 06:39:13Z |
| review `registry sync` | [48003997065](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48003997065), `event=repository_dispatch`, created 06:39:17Z | green in 24 s; `- FTE dispatch says its registry moved to: 062ed430…`; mirror 22,225 B -> 22,679 B, gate **IN SYNC** before the commit and again after the push; pushed `7a6fa89` |
| review `hardening gates` | [48004219492](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48004219492) on `aae02a33` (one commit after the sync) | green |

End to end: commit -> review-repo sync run created in 11 s, well inside the
"~1 min" target.

Note on the "following gates run": a push made with `GITHUB_TOKEN` does not
create workflow runs (GitHub's recursion guard), so the sync commit `7a6fa89`
itself triggers no `hardening gates` run. The sync job therefore gates the
pushed tree in-job (step 9, `IN SYNC`), and the first separate `hardening gates`
run is the next human push, which is green above. That is the same behaviour the
review card relied on when it proved the repair.

The commit that added this note (touching only `updates/`) produced no
`dispatch fte-registry-changed` run — the `paths:` filter is the throttle.
