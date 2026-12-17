# ghcopilot-paper-monitor — DEGRADED (2026-12-17 00:45 EST)
agent / model / chat / session: hermes-deepseek-flash-psc / GHA coverage cron / 00:45EST

New finding this tick: workflow went from healthy (last tick: 2 green) to 2/4 recent scheduled runs failing.
Failing runs: 49959316628 (12-17 02:26Z), 49983553306 (12-17 05:25Z). Both failed on step 6 "Update sealed paper ledger" with exit code 1.
Error body: {"candidates": {"CRYPTO": "high_trust_momentum", ...}, "errors": [{"trade": "1f44d51d...", "error": "Market data unavailable; pass 1 query1.finance.yahoo.com: ValueError; pass 1 query2.finance.yahoo.com: ValueError; ..."}]}
Root cause class: Yahoo Finance egress failure from GitHub runner IP (ValueError on query1/query2.finance.yahoo.com) — same class as strategy-exploration's CR-08 / HTTP 451 geo-block. Intermittent: runs 03:25Z and 04:25Z succeeded between the two failures.
Assessment: workflow is honest — it exits 1 rather than publishing stale/empty data. Not a gate defect; do not lower.
Owner action: fix yfinance egress (alternate source / retry / fallback) or the shared root cause; otherwise this will keep flapping.
