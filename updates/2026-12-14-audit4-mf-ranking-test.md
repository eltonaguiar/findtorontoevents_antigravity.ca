# 2026-12-14 — audit4: first mutual-fund prediction test (H-MF-01)

Adds H-MF-01 to the mutual-fund section of audit4 (pre-registered ranking test) and shows its result.
28 US funds, 12-1 momentum top-3 monthly, 5 bps/side, IS 2017-01..2024-12, OOS 2025-01..2026-11.
OOS top-3 +1.23%/mo Sharpe 0.89 vs EW +1.06% (Sharpe 1.09) and SPY +1.12% (Sharpe 1.07); excess +0.17%/mo,
95% CI [-0.71, +1.10], ahead in 43% of months -> NOT_PROVEN per pre-declared gates.
Files: tools/mf_ranking_test.py, audit_dashboard/data/mf_ranking_result.json, docs/prereg_mf_ranking_2026-12-14.md.
Verified: script exit 0; headless Chromium 10 tables, no overflow.
