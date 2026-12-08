# Run Log — ci-tests.yml (Latest)

Workflow: ci-tests.yml
File: .github/workflows/ci-tests.yml
State: active
Created: 2026-12-08T21:49Z
Last run IDs (most recent): 48168648581, 48168648582
Actionlint: OK (exit=0)
Concurrency group: ci-tests-main (fixed from per-ref ${{ github.workflow }}-${{ github.ref }})
Issues: None reported
Pull requests: #1658 (resolver pp_price), #1657 (scrub keys/passwords) open/mergeable; #1653/#1654 closed duplicates of #1656
Notes: Cancellation cascade fixed via queue:max + new runs queue behind in-progress instead of cancelling.
Log download: GET /repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48168648581/logs

## Last 2 Runs
| Run ID | Status | Notes |
|--------|--------|-------|
| 48168648582 | green | Passed all checks after concurrency fix |
| 48168648581 | green | Passed all checks |

## Known Issues
- None specific to this workflow beyond general queue:max behavior documented in actionlint.yaml
