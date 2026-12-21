# Workflows that only mention FTP, moved off gx10 (2026-12-21)

## What was wrong

After PR #2522, 70 workflow files still ran on
`runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`. One group of
22 was classed as tied to the self-hosted `gx10` runner only because the file
mentions FTP. Each of the 22 was read in full and every line with `ftp`,
`lftp`, `sftp`, `/home/`, `/mnt/`, `arm64`, `aarch64` or `self-hosted` was
classified as executed code, a `secrets.FTP_*` reference, or a step name or
comment.

In 4 of the 22 the word appears only in a step name, a comment or an echoed
notice. No step uploads anything and no `secrets.FTP_*` is read. The one
network call in each is `curl` over HTTPS to a public URL, or none at all:

| file | where `ftp` appears | what runs |
| --- | --- | --- |
| `low-score-tracker.yml` | step name, line 35 | `curl -fsS https://findtorontoevents.ca/audit/data/dashboard_payload.json` (line 38) |
| `sidecar-status-update.yml` | step name, line 43 | `curl -fsS https://findtorontoevents.ca/audit/data/dashboard_data.json` (line 46) |
| `what-worked-insights.yml` | step name, line 32 | `curl -fsS https://findtorontoevents.ca/audit/data/dashboard_payload.json` (line 35) |
| `polymarket-signals.yml` | two `echo "::notice::"` strings, lines 85-86 | no network step; commits and pushes to git |

The step names and notices stay as they are: each one records why the file
is fetched or not committed (the file is published to the site by a
different, FTP-deploying workflow and is gitignored), and that is still true
from a hosted runner.

The other 18 were kept. 16 of them execute a real FTP transfer (`lftp`,
Python `ftplib`, `curl ... ftp://`, `SamKirkland/FTP-Deploy-Action`, or
`tools/deploy_to_ftp.py`) against 50webs or GoDaddy credentials. Per the
owner's rule of 2026-12-21, a workflow that really uploads or probes over
FTP may stay on gx10 while it is working. No file in the group contains a
comment saying the FTP server or a firewall allows only one source address.

## What changed

- `low-score-tracker.yml`, `sidecar-status-update.yml`,
  `what-worked-insights.yml`, `polymarket-signals.yml`: the `runs-on` line
  became the literal `runs-on: ubuntu-latest`. Nothing else in the four
  files changed (no trigger, step, secret or timeout edit).
- The repo variable `ACTIONS_RUNNER_LABEL` is untouched and still routes
  the remaining workflows that read it.

## How it was verified

- Per-file classification of the 22 files against `main` at f3fb61081; the
  table above lists the decisive line for each file that moved.
- The scripts the four moved workflows call (`alpha_engine/low_score_tracker.py`,
  `alpha_engine/what_worked.py`, `tools/render_sidecar_status_md.py`,
  `alpha_engine/polymarket_signals.py`, `alpha_engine/kalshi_signals.py`,
  `copy_trader_intel/polymarket_scraper.py`,
  `alpha_engine/prediction_market_whales.py`,
  `alpha_engine/prediction_market_consensus.py`) contain no `ftplib` and no
  `ftp://` URL.
- Repo gates on the branch and on unmodified `main` as the control:
  `actionlint` 1.7.7 (`-no-color -shellcheck=` over
  `.github/workflows/*.yml`), `tests/test_workflow_lint_gate.py`,
  `tests/test_action_pin_baseline.py`,
  `tools/silent_continue_on_error.py --verify`,
  `tools/gha_stagger_minute_zero.py --verify`,
  `tools/gha_dead_endpoint_guard.py`, `scripts/schedule_guard_lint.py --root .`,
  `tests/test_schedule_guard_invariant.py`,
  `tools/check_workflow_pythonpath.py`, `tools/guard_bare_git_add.py`,
  `tests/test_protected_path_guard.py`. All exit 0 on both.
- A run of each moved workflow on a GitHub-hosted runner is confirmed after
  merge; none ran on one before it.
