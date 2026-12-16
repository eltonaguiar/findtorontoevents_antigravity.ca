updates/2026-12-16-canonical-unification.md: Fix contradictory asset-class canon. 
- tools/asset_class_canon.py now defines MEMECOIN as canonical (matches DB enum & intrabar_truth_by_class.json). 
- alpha_engine/asset_class_labels.py delegates to tools.asset_class_canon.canonical_class, so MEMECOIN is the sole truth. 
- tests/test_asset_class_labels.py updated to assert MEMECOIN and added module-agreement test. 
- tools/asset_class_canon.py extended to include CHEAPSTOCK, CHEAPSTOCKS, PENNIES aliases for parity with legacy labels.