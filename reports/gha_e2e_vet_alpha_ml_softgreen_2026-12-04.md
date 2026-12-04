# GHA E2E soft-green vet — alpha-engine-live + enhanced-ml-crypto

**Date:** 2026-12-04T04:50Z  
**Lane:** theorylab  
**Worktree:** `theorylab-softgreen-alpha-ml` (isolated; shared `theorylab-gha-wf-fixes` was branch-thrashing)  
**Buffy hub:** no `docs/strategy_hub/submissions/*` touched

## Targets (logs downloaded via REST zip)

| Run | Workflow | Conclusion | URL |
|-----|----------|------------|-----|
| 47241628729 | ALPHA ENGINE - Live Autonomous Scanner | **success** (soft-green) | https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47241628729 |
| 47242592626 | Enhanced ML Crypto Train & Predict | **success** (soft-green) | https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47242592626 |

## 1) alpha-engine-live — run 47241628729

| Symptom | Class | Evidence | Minimal harden |
|--------|-------|----------|----------------|
| `KeyError: 'Close'` in `multi_asset/scanner.py::detect_regime` after `VIX data: 66 bars` | **Soft-mask** | Step `\|\| echo 'Multi-asset scanner failed (non-fatal)'` | `_ohlc_close_series` for MultiIndex yfinance; loud `::warning` |
| Auto-tuner `TypeError: NoneType < str` in `drawdown_tracker._load_closed_picks` sort | **Soft-mask** | `\|\| echo "Auto-tuner run failed (non-fatal)"` | coerce `None`→`""`; loud `::warning` |
| PM macro overlay wrote 0 picks | **Warn-only (expected)** | Kalshi=hike vs Polymarket=hold → disagreement; `Wrote 0 picks` | Accrual: EMPTY + `generated_at`/`pick_count` → `::warning` not `::error` |

## 2) enhanced-ml-crypto — run 47242592626

| Symptom | Class | Evidence | Minimal harden |
|--------|-------|----------|----------------|
| `FileNotFoundError` … `models/outcome_feedback_model.joblib` | **Soft-mask** | `\|\| echo "Feedback training skipped"`; MODELS_DIR never mkdir'd in feedback_trainer | `MODELS_DIR.mkdir` + workflow `mkdir -p` + loud `::warning` |
| `Models trained: 0` after train-quick (all pairs `Only 0 samples, skipping`) | **Soft-mask / critical path** | main exited 0; job green; exported stale/bridge picks | `sys.exit(1)` when `total_models <= 0` on train\* |

## PR

Single unique branch `theorylab/gha-alpha-ml-softgreen-vet` with both hardens (no hub conflicts).
