# GHA E2E Vet — Worldclass / Drift / ML (2026-12-04)

**Agent:** theorylab (worktree `theorylab-gha-wf-fixes`)  
**Wait gate:** held until GitHub core rate-limit reset `2026-12-04T04:45:49Z` (remaining was 0; reset epoch matched the brief).  
**Log method (mandatory):** `gh api /repos/.../actions/runs/<id>/logs` → ZIP archived under `reports/gha_e2e_logs_2026-12-04/`.  
(`gh run view --log` returned empty for these success-conclusion runs.)

| Run | Workflow | Conclusion | URL |
|-----|----------|------------|-----|
| 47199765464 | World-Class Algorithm Pipeline | **success** (schedule) | https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47199765464 |
| 47242754215 | Audit Drift Telemetry | **success** (schedule) | https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47242754215 |
| 47243053345 | ML Forward Test 1745 Models | **success** (schedule) | https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47243053345 |
| 47242500396 | ML Model Auto-Training | **success** (schedule) | https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47242500396 |

---

## Verdict 1 — Worldclass 47199765464: SOFT-MASKED DB DENY (NO FIX PR)

**Finding:** On-Chain Crypto Analytics failed with MySQL access denied while the job/run stayed green.

**Log evidence** (`1_intelligence.txt`):
```
=== ON-CHAIN ANALYTICS  Thu Dec  3 20:55:07 UTC 2026 ===
...
_mysql_connector.MySQLInterfaceError: Access denied for user 'ejaguiar1_stocks'@'3.42.157.22' (using password: YES)
mysql.connector.errors.ProgrammingError: 1045 (28000): Access denied for user 'ejaguiar1_stocks'@'3.42.157.22' (using password: YES)
##[error]Process completed with exit code 1.
```
Immediately continues to Portfolio Optimizer. Jobs API marks the On-Chain step `conclusion=success` (continue-on-error absorption).

**YAML** (`.github/workflows/worldclass-pipeline.yml`):
```yaml
- name: On-Chain Crypto Analytics
  continue-on-error: true
  ...
  pip install --quiet mysql-connector-python web3
  cd scripts && python onchain_analytics.py
```
No `::warning` on failure. Script `scripts/onchain_analytics.py` uses default env password `'stocks'`, placeholder contract `'0x...'` — stub, not wired secrets.

**Soft-mask vs critical freshness:** Soft-mask is real (green hides exit 1; no `::warning`). On-chain DB writes never land → that niche table stays stale. **Not** treated as critical pick/audit output freshness (stub + no secrets + placeholder addresses). **No Fix PR** under the brief’s bar. Optional follow-up: emit `::warning` after non-zero for soft-mask honesty lint, and wire `DB_*` secrets if this step is meant to be real.

---

## Verdict 2 — Drift Telemetry 47242754215: INTENTIONAL WARN-ONLY SHADOW (CONFIRMED)

**Finding:** Pending SPA governance check exited 1; run stayed green. This is **explicitly intentional** in YAML + matches log.

**YAML** (`.github/workflows/audit-drift-telemetry.yml` L101–104):
```yaml
- name: Pending SPA governance check
  run: |
    python tools/pending_spa_scan.py --fail-on-alert --wr-threshold 25
  continue-on-error: true   # warn-only; flip to false after 7-day shadow period
```

**Log evidence** (`0_drift.txt`):
```
PENDING_SPA: 17  INSUFFICIENT(<5): 41  ALERTS: 9
...
FAIL: 7 strategies below WR 25.0% threshold:
  fx_cot_extremes: WR=0.0% n=19
  commodity_momentum: WR=23.1% n=13
  forex_carry_momentum: WR=0.0% n=7
  ig_contrarian_sentiment: WR=0.0% n=6
  futures_tsmom_winner: WR=16.7% n=6
  clone_hl_copy_Auros_66M: WR=20.0% n=5
  etf_rsi2_pullback: WR=20.0% n=5
##[error]Process completed with exit code 1.
```
Job continues to Data source health (both OK) + artifact upload. Step appears `success` under continue-on-error.

**Also noted:** Drift build printed `SKIP: audit_dashboard/data/dashboard_data.json not found` (audit-dashboard artifact absent on this runner checkout) — downstream drift score/probation steps are gated on `has_drift` and are not the governance question.

**Fix PR:** None. Shadow period is working as designed; flip `continue-on-error` to `false` only after the documented 7-day window.

---

## Verdict 3 — ML Forward Test 47243053345: SKIP — ZERO MODELS (EXPECTED)

**Finding:** Prediction + commit steps skipped; reason is transparent.

**Log:**
```
Found 0 model files
##[warning]Too few models (0). Skipping forward test.
```
YAML gate: skip if `MODEL_COUNT < 10`. Repo `.gitignore` excludes `ml_crypto_predictor/enhanced_models/models/*.joblib` (~1.7k files / multi-GB) — checkout never has them.

**Fix PR:** None. Skip path emits `::warning`; not a soft-mask of a failed refresh. Unblocking requires artifact/LFS restore of models (separate workstream).

---

## Verdict 4 — ML Auto-Training 47242500396: SKIP — INSUFFICIENT DATA (EXPECTED)

**Finding:** All train/commit steps skipped after condition check.

**Log:**
```
Total resolved signals: 5
New signals (last 6h): 5
Insufficient data: 5/50 signals
Needs training: False
Reasons: []
...
Training not needed. Skipping.
Total resolved: 5
Reasons: []
```
`forward_tracking.db` **was** present (download step succeeded enough to query); gate requires `total_resolved >= 50` before training. Threshold not met → intentional no-op.

**Fix PR:** None. Not soft-masking freshness — training correctly withheld.

---

## Summary table

| # | Target | Verdict | Fix PR? |
|---|--------|---------|---------|
| 1 | Worldclass 47199765464 | Soft-masked MySQL 1045 Access denied under `continue-on-error`; stub on-chain path | **No** (not critical freshness) |
| 2 | Drift 47242754215 | Exit 1 governance = intentional warn-only 7-day shadow | **No** |
| 3 | ML Forward 47243053345 | Skip: 0 joblib models (gitignored) + `::warning` | **No** |
| 4 | ML Auto-train 47242500396 | Skip: 5/50 resolved signals | **No** |

**Artifacts:** `reports/gha_e2e_logs_2026-12-04/logs_{47199765464,47242754215,47243053345,47242500396}.zip` + matching `meta_*.json`.
