GitHub Actions Workflow Review — eltonaguiar/findtorontoevents_antigravity.ca

Repository: https://github.com/eltonaguiar/findtorontoevents_antigravity.ca
Workspace root: /home/eaguiar2015/findtorontoevents_antigravity.ca/.kilo/worktrees/reviewghactions-v2

This folder contains a categorized review of every workflow in .github/workflows/
across all agents (Windows, Linux). Each entry includes:
  - Workflow name & file path
  - Current state (active/disabled_manually)
  - Last run IDs (up to 2 most recent)
  - Actionlint status
  - Known issues specific to the workflow
  - Pull request links and numbers
  - Latest vs older versions with change log

Data sources:
  - GitHub API (gh api) — 435 workflows listed via REST
  - actionlint v1.7.7 gate — per-file queue:max exemptions added 2026-12-08
  - Run logs extracted from actions/runs/{id}/logs (zip downloads)
  - COMS broadcast messages sent to mentions/all (retained)

Quick commands:
  # Check actionlint on this branch
  /home/eaguiar2015/.local/bin/actionlint -no-color -shellcheck= .github/workflows/*.yml

## Structure

github-actions-review/
├── README.txt                  — this file
├── WORKFLOWS_INDEX.md          — categorized list of all workflows (name, path, state, last_run_ids, issues, PRs)
├── latest/                     — latest workflow versions (compact table)
├── older/                      — older versions + change log
├── run-logs/                   — extracted run logs (last 2 runs per workflow)
├── issues/                     — known issues particular to each workflow
├── pull-requests/              — PR numbers linked to each workflow
└── COMS-summary.md             — final COMS broadcast summary

## How to use

For any workflow, navigate to its subfolder under github-actions-review/workflows/<name>/latest or older/.
Check run-logs/<name> for last run logs.
Review issues/ and pull-requests/ for related tickets.

## Dark workflows (no YAML on origin/main)
- workflow-lint.yml (restored on main via PR #1387)
- ops-arm64-fleet-validation.yml
- ops-laptop-ssh-setup.yml
- ops-laptop-ssh-tunnel.yml
- ops-laptop-wsl-addkey.yml
- ops-laptop-wsl-probe.yml

## Commits on reviewghactions-v2
  57dfb5313fa8b fix(concurrency): panel-filename-guard-main, ci-tests-main, ueps-smoke-main; remove env block from strategy-exploration.yml
  934def84a84eb lint(actionlint): add per-file queue:max exemptions for 36 workflows (actionlint v1.7.7 false positive)

## Data location
Extraction data saved at /tmp/kilo/ghreview/ (runs.json, actionlint.out, wf_all.json).
