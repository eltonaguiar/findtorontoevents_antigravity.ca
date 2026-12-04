# GHA E2E LOG VET — green-prior-red SHARD C (2026-12-04)

**Agent:** theorylab (shard C)  
**Issue:** [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389)  
**Worktree:** `theorylab-gha-wf-fixes`  
**Predicate:** latest completed run `success` AND ≥1 `failure` in completed last-5 (`gh run list --workflow=<file> --limit 5`). Cancelled-only priors excluded.  
**Census:** 26 failure-only GPR workflows; hermes-aligned **first 23** alphabetically by workflow name.  
**Shard C:** indices **17–23** (last 7 of 23). Shared list: `/tmp/theorylab-vet/gpr-shared/gpr_failure_only.json`.

## Method

1. Waited past advertised reset `~04:45:49Z`, then enumerated all `.github/workflows/*.yml` last-5 runs (8-way parallel).
2. Per workflow: refreshed last-5 JSON; pulled failure log via `gh run view <id> --log-failed` (fallback `--log`). **Never** `gh api …/actions/jobs/…/logs`.
3. Core REST exhausted again mid-shard (`remaining=0` until `2026-12-04T05:45:52Z`). For empty live bodies, reviewed the matching **`gh` CLI cache zips** under `/tmp/gh-cli-cache/run-log-<id>-*.zip` (same artifact `gh run view --log` writes) plus one live `--log-failed` body for `47132586544`.

## Full 23 (alphabetical) — shard map

| # | Workflow | File | Shard |
|---|---|---|---|
| 1–8 | Algorithm Competition Refresh … Fix Battleground | … | A |
| 9–16 | Gate Config Emit … Optimize *(overlap)* / middle 8 | … | B |
| **17** | Kimi Fetch Movies/TV (Manual) | `kimi-fetch-movies.yml` | **C** |
| **18** | Optimize Score Thresholds | `optimize-score-thresholds.yml` | **C** |
| **19** | pod emission audit | `pod-emission-audit.yml` | **C** |
| **20** | POD-EQUITY-BREAKOUT emitter | `pod-equity-breakout-emit.yml` | **C** |
| **21** | Refresh Movies Databases (50webs + GoDaddy) | `fetch-movies-v3.yml` | **C** |
| **22** | Secret Rotation Reminder | `secret-rotation-reminder.yml` | **C** |
| **23** | Sign-Coherence Gate | `sign-coherence-gate.yml` | **C** |

*(Items 24–26 failure-only but beyond hermes-n=23: Strategy Genome Evolution, Walk-Forward Backtest, weekly-scorecard — not in this shard.)*

## Shard C triage table

| workflow | fail_run | log_reviewed | diagnostic (verbatim) | class | action |
|---|---|---|---|---|---|
| Kimi Fetch Movies/TV (Manual) | [45775970454](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/45775970454) | **YES** | `ERROR: https://findtorontoevents.ca: Production endpoint did not return valid JSON` | external_dep | **monitor** — same movies oracle family as fetch-movies-v3; torontoevent.net verified OK; later dispatch green |
| Optimize Score Thresholds | [47027143974](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47027143974) | **YES** | `fatal: unable to access 'https://github.com/…': The requested URL returned error: 403` (8/8 push attempts) | commit_contention / auth | **monitor** — `permissions: contents: write` already on main (#1390); schedule + dispatch green since (`47257966791`, `47254154881`) |
| pod emission audit | [47132586544](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47132586544) | **YES** | `NEW PHANTOM POD-DEEPSEEK-H02-PAIRED-EXCESS: h02_equity_rsi30_above200d_5d (not in pod_emission_baseline.json)` + `##[error]Process completed with exit code 1` | data_gate / intentional | **monitor** — strict gate on PR branch; subsequent PR runs green (`47137501922`) |
| POD-EQUITY-BREAKOUT emitter | [45923821315](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/45923821315) | **YES** | `##[error]dry run produced 0 rows - refusing to write` | data_gate / intentional | **monitor** — refuse-empty is correct; next dispatch green (`45923973282`) |
| Refresh Movies Databases | [47057706458](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47057706458) | **YES** | `ERROR: … SQLSTATE[28000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost'` (+ OPTIONS 500 stale-oracle warning) | external_dep | **out-of-scope** — human: redeploy MOVIESHOWS3 oracle / confirm DB secret; not a workflow-code defect |
| Secret Rotation Reminder | [45764275150](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/45764275150) | **YES** | `gh: command not found` → `##[error]Process completed with exit code 127` (self-hosted WSL runner) | branch_skew / flake | **monitor** — fail was `workflow_dispatch` on `verify/self-hosted-routing`; current YAML pins `runs-on: ubuntu-latest`; schedule `46615989161` green |
| Sign-Coherence Gate | [46578166289](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/46578166289) | **YES** | `##[error]Sign-flip count regressed: 1 > 0 baseline. The resolver corruption is growing.` | intentional / data_gate | **monitor** — gate working as designed; 3 consecutive schedule greens through `47268072784` |

## Counts

| metric | value |
|---|---|
| workflows in shard C | 7 |
| **log_reviewed=YES** | **7** |
| fix PRs opened | **0** (none warranted) |
| monitor | 6 |
| out-of-scope (human) | 1 (`fetch-movies-v3`) |

## PRs

None. Branch prefix `theorylab/gha-vet-gpr-c-*` unused — no minimal code fix beat monitor/out-of-scope for this shard.

## Not checked

- Live re-download of 6/7 logs after second core-API exhaustion (used `gh` CLI cache zips from earlier `gh run view --log`).
- Whether MOVIESHOWS3 oracle was redeployed after `47057706458` (dispatch `47254267371` is green but may be torontoevent.net-only success path).
- Overlap bookkeeping with shards A/B if their alphabetical cut differs slightly from this census snapshot.
