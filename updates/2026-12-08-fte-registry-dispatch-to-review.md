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

## How it was verified

See the kanban card `t_54119c32` and the run ids recorded there — the dispatch
workflow's own run, the review-repo `registry sync` run with
`event=repository_dispatch` it produced, and the review `hardening gates` run
that followed the sync commit.
