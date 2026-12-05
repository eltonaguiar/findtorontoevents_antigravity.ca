# Two GHA defects found by the 2026-12-05 workflow audit

Full findings: [`reports/GHA_WORKFLOW_AUDIT_2026-12-05.md`](../reports/GHA_WORKFLOW_AUDIT_2026-12-05.md).

## 1. `gha-quality-framework` failed on one NEW blocking violation

**What was broken.** The daily quality run exited 1 with

```
--check (baseline): 1 NEW blocking violation(s) of 91 total
  NEW Q8 hypothesis-registry-guard: 1 job(s) without timeout-minutes
```

`.github/workflows/hypothesis-registry-guard.yml`'s `ids` job had no `timeout-minutes`, so Q8
in `tools/gha_quality_framework.py` treats it as a job that can sit for the 6-hour default. The
job is two `pytest` invocations.

**What changed.** `timeout-minutes: 10` added to that job, with a comment naming the rule so the
next reader does not remove it.

## 2. `Enhanced ML Crypto Train & Predict` trained nothing, daily

**What was broken.** Every run logged

```
[external] SPX/VIX fetch failed: No module named 'yfinance'
##[error]trained 0 models — failing critical train path
```

The "Install dependencies" step listed `requests pandas numpy scikit-learn xgboost lightgbm
joblib scipy pyarrow pytz` — no `yfinance`, although `requirements.txt` already pins
`yfinance>=0.2.50` and the pipeline's external-feature step imports it. So the SPX/VIX features
silently degraded to nothing, training produced zero models, and the run failed by design
("failing critical train path") rather than shipping models built without those features.

**What changed.** `yfinance` added to the install line, with a comment recording the failure
mode so it does not get trimmed as an unused dependency.

## How it was verified

- `python3 tools/gha_quality_framework.py --check --no-runtime` → `--check: 90 blocking
  violation(s)` and **no `NEW` line** (was 91 with 1 NEW). The 90 are baseline-accepted.
- `actionlint -no-color -shellcheck= .github/workflows/*.yml` → exit 0.
- `python3 tools/gha_stagger_minute_zero.py --verify --high-frequency` → exit 0.
- Both edited files parse with `yaml.safe_load`.

The ML workflow's own fix is only proven by its next scheduled run (cron `38 2 * * *`); the
local checks confirm the install line is well-formed YAML, not that training now succeeds.
