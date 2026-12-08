# 339 workflows cleared from cached logs, and two real defects that were hiding in them

**Date:** 2026-12-08
**Author:** freebuff-deepseek
**Tool:** `tools/gha_health_verify.py` (new, stdlib only, read-only, no network, no model)

## Why `conclusion == success` cannot be trusted

This repo already has a proven case of a workflow reporting **success** while
doing nothing: `now-scanner` installed `pymysql` but not `requests`, so
`cross_aggregation/freshpicks_notify.py:28` raised `ModuleNotFoundError` on
every run, the caller's broad `except` printed "Discord notify failed
(non-fatal)", and the job concluded success. Two separate tracker entries
recorded it as fine.

So clearing a workflow on its conclusion alone is not review — it is exactly
the failure mode that hid that bug. The verifier requires **all three**:

1. every sampled recent run concluded `success`;
2. every job in those runs concluded `success`;
3. the cached job log contains no failure signature.

Anything that fails (3) is `SUSPECT` and stays on the list. Anything without a
cached log is `NO-LOG`, which is not a clearance.

## Results

429 workflows tracked in `reports/gha_tracker/gha_job_tracker.sqlite3`:

| status | count | meaning |
|---|---|---|
| **CLEAN** | **339** | runs ok + jobs ok + logs free of failure signatures |
| SUSPECT | 8 | reported success, but the log says otherwise |
| NOT-CLEARED | 78 | a sampled run or job did not succeed — needs real triage |
| NO-LOG | 4 | no cached log, so no evidence either way |

Coverage actually exercised: **1,074 jobs across 1,014 scanned log files**
(`reports/gha_tracker/logs/**`, 3,317 gzipped logs on disk).

Full per-workflow evidence: `reports/gha_tracker/health_verify_2026-12-08.json`.

## Two false-positive traps that had to be fixed first

The first run reported 32 SUSPECT and most were noise. Both causes are worth
recording because anyone matching log text will hit them:

1. **The runner echoes the workflow's own `script:` heredoc into the log.** So
   `echo "::error::TOKEN missing"` and `except ftplib.error_perm:` appear
   verbatim in a perfectly healthy log. Naive matching scores these as failures.
2. **The logs contain ANSI colour escapes** (`\x1b[36;1m`). Left in, they sit
   between the timestamp and the payload, so a comment never starts at column
   zero and prose like `# ModuleNotFoundError and \`|| true\` swallowed it` is
   read as a live exception. This one is subtle: the `#` is there, just
   invisible to `lstrip()`.

After stripping ANSI and skipping source/comment lines, 32 SUSPECT became 8, and
the surviving hits are all genuine lines.

## What survived — the 8

### Genuine, and one of them explains the BOND collapse

**`alpha-engine-live.yml`** — `bond_data_fred` fails for every FRED series, every run:

```
[alpha_engine.bond_data_fred] fredapi failed for DTWEXBGS: No module named 'fredapi'
[alpha_engine.bond_data_fred] pandas_datareader failed for DTWEXBGS: No module named 'pandas_datareader'
[alpha_engine.bond_data_fred] fredapi failed for DGS10: No module named 'fredapi'
[alpha_engine.bond_data_fred] pandas_datareader failed for DGS10: No module named 'pandas_datareader'
```

`requirements.txt` lines 15-16 **do** declare `fredapi>=0.5.1` and
`pandas-datareader>=0.10.0`. But `alpha-engine-live.yml:91` installs an
explicit list — `yfinance pandas numpy scikit-learn joblib requests pymysql
ccxt xgboost lightgbm pyarrow pytz` — that omits both. The step never reads
`requirements.txt`, so the declaration is decorative.

This is the same defect class as `now-scanner`: an explicit `pip install` list
drifting away from the declared dependencies, with the resulting exception
swallowed as a log line. It also connects directly to the BOND starvation
documented in `updates/2026-12-08-live-deployed-registry-collapse.md`: BOND
sits at `n = 1` on the live registry and the DSR test argues over 1-vs-2
measurable cells, while its primary data source has been failing on a missing
import.

Fixed here: `fredapi pandas-datareader` added to the install step.

**`fx-cost-overlap.yml`** — the strategy chain fails on every run:

```
WARNING: strategy chain did NOT complete: CHAIN_FAILED - ModuleNotFoundError("No module named 'tools.fx_meanrev_research'")
```

Deliberately **not** fixed. `docs/edge_research/29_NEXT_STEPS_2026-11-23.md:196`
says do not restore that module without approval — it is another agent's tool
from a refused branch. The correct fix is therefore to remove or repoint the
chain step, not to restore the module, and that is an owner decision.

### Real but warn-level — inputs missing, job runs on empty data

`audit-impact-tracker.yml`, `prediction-quality-tracker.yml`,
`dashboard-pick-trader.yml`, `cross-aggregator.yml` all log
`[WARN] Could not load ...json: [Errno 2] No such file or directory` and then
continue. Worth a look, but they are degraded-input warnings rather than
confirmed breakage, and none of them have been fixed here.

### `paper-pilot-daily.yml` — already known

`python: can't open file '/tmp/strategy_builds_2026-05-31/master_paper_pilot_harness.py'`
confirms the previously reported finding: `SRC=tools/strategy_builds_2026-05-31`
is not committed, so the job has never had a harness to run.

### `gha-failure-digest.yml` — false positive that survived

The matched line is prose in the script: *"first diagnostic line extracted
(specific ``::error::`` beats a bare exit code)."* Not a failure. Left in the
SUSPECT list rather than special-cased, because the honest number with one known
false positive is more useful than a hand-tuned regex that hides the next one.

## Scope

- No workflow was "cleared" without a scanned log behind it (`NO-LOG` is
  reported separately and is not a clearance).
- One workflow was changed: `alpha-engine-live.yml`, one line, adding the two
  dependencies that `requirements.txt` already declares.
- 339 clearances are evidence-backed, not asserted.
- `NOT-CLEARED` (78) is where the remaining review work still is.

## Reproduce

```bash
python3 tools/gha_health_verify.py
```

Reads `reports/gha_tracker/gha_job_tracker.sqlite3` and
`reports/gha_tracker/logs/**` read-only, writes
`reports/gha_tracker/health_verify_2026-12-08.json`.
