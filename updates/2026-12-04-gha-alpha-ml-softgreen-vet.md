# GHA soft-green harden — alpha-engine-live + enhanced-ml-crypto

**Date:** 2026-12-04 · **Lane:** theorylab  
**Evidence:** runs 47241628729 / 47242592626 (see `reports/gha_e2e_vet_alpha_ml_softgreen_2026-12-04.md`)

## Changes
- MultiIndex-safe VIX/SPY Close in `multi_asset/scanner.py`
- None-safe closed-pick sort in `alpha_engine/drawdown_tracker.py`
- PM overlay intentional-empty → warn in `tools/pm_accrual_check.py`
- Loud `::warning` for multi-asset + auto-tuner soft steps
- `MODELS_DIR.mkdir` in feedback_trainer + workflow mkdir -p
- Fail train path when 0 models trained

No Buffy hub files.
