# GHA census crash (unbound `$1`) + enhanced-ML dependency gap

Date: 2026-12-04
Workflows: `.github/workflows/gha-workflow-census.yml`, `.github/workflows/enhanced-ml-crypto.yml`

## 1. GHA Workflow Census — committed the census, then crashed before pushing it

**What was broken.** `gha-workflow-census.yml`'s "Commit census" step committed
locally and then invoked the shared helper with **no arguments**:

```yaml
git commit -m "chore(gha): workflow census ... [skip ci]"
MAX_TOTAL_SECONDS=480 bash .github/scripts/safe_commit_push.sh
```

`.github/scripts/safe_commit_push.sh` line 27 is `set -euo pipefail` and line 86 is
`commit_msg="$1"`. With zero arguments that is an unbound variable, so the script
dies immediately:

```
[main 8f169a0f] chore(gha): workflow census 2026-12-04T06:30Z [skip ci]
 1 file changed, 6021 insertions(+)
.github/scripts/safe_commit_push.sh: line 86: $1: unbound variable
##[error]Process completed with exit code 1.
```

(run [47281763955](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47281763955), 2026-12-04T06:29:53Z, schedule on `main`)

The important part is the **ordering**: the local commit had already happened, so
the job failed *after* creating the commit and *before* any push. The census JSON
therefore never reached the remote even though the run's log shows a successful
commit. A red run was the visible symptom; silently unpushed data was the real one.

**What changed.** The helper now owns both commit and push, and receives the message
and the file it should stage:

```yaml
MAX_TOTAL_SECONDS=480 bash .github/scripts/safe_commit_push.sh \
  "chore(gha): workflow census $(date -u +%Y-%m-%dT%H:%MZ) [skip ci]" \
  reports/gha_workflow_census.json
```

The pre-existing `git add` + `git diff --cached --quiet` guard is kept, so an
unchanged census still exits 0 without a commit.

**How it was verified.** The helper was copied into a throwaway git repo and run
both ways against a staged file:

- no arguments (the old call) -> `line 86: $1: unbound variable`, exit 1 (bug reproduced)
- message + file (the new call) -> proceeds past argument parsing, no unbound-variable error

Both workflow files also parse as YAML.

## 2. Enhanced ML Crypto — `yfinance` was never installed

**What was broken.** The workflow hand-rolls its dependency list:

```yaml
pip install requests pandas numpy scikit-learn xgboost lightgbm \
            joblib scipy pyarrow pytz
```

`yfinance` is absent, although `requirements.txt` carries `yfinance>=0.2.50` and the
pipeline imports it for the SPX/VIX external context. The run logs, once per symbol:

```
[external] SPX/VIX fetch failed: No module named 'yfinance'
```

(run [47283871608](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47283871608), 2026-12-04T06:45:55Z, schedule on `main`)

**What changed.** `"yfinance>=0.2.50"` added to the same install line.

**What this does NOT fix.** That run's hard failure is
`##[error]trained 0 models — failing critical train path`, and it is not caused by
the missing module. Every symbol was skipped before training:

```
[WARN] Binance geo-blocked, using OKX fallback for AVAXUSDT
  [WARN]AVAXUSDT/1d: Only 0 samples, skipping
  [WARN]TAOUSDT/1d: Insufficient data (158 rows)
...
   Models trained: 0
```

The Binance geo-block plus an OKX fallback that returns no usable rows leaves the
trainer with an empty feature matrix, and the `0 models` guard then fails the job on
purpose. That is a data-source problem, not a dependency problem; installing
`yfinance` only restores the SPX/VIX context and clears the log noise. The workflow
will keep failing until the crypto OHLCV fetch returns rows for those symbols, and
that failure mode is correctly loud rather than masked.

## Scope

Diagnosis came from a full census of all 416 workflows (403 active / 13 disabled)
plus the failed-step logs of every active workflow whose latest run was not a
success. No other workflow was modified.
