PR 2 — Futures sources / funding_rate_arb harden (alpha_engine/funding_rate_arb.py)

What was broken
---------------
FAPI_BASES listed undocumented fapi1.binance.com and fapi2.binance.com as
failover candidates; live probes showed both return HTTP 302 redirects to
binance.com HTML pages, not JSON. Requests allowed redirects silently, so a
redirect HTML page could be parsed as data. HTTP 403/429 were not
distinguished from transient errors. Bybit fallback rows lost provider
attribution and funding interval. On total fetch failure, the code could
overwrite a valid existing snapshot with empty/missing data.

What changed
------------
- Retired fapi1.binance.com and fapi2.binance.com from FAPI_BASES (vendor
  documentation does not list them); keep only fapi.binance.com as primary.
- Requests to futures/ticker endpoints now use allow_redirects=False; 301/302
  redirects are logged and rejected instead of following to HTML portals.
- Content-Type validated contains "json" before parsing; non-JSON 200 responses
  (e.g. HTML masquerading) are rejected.
- HTTP 403 (geo-restricted) and 429 (rate-limited) logged with distinct messages;
  never retried as transient.
- Bybit linear fallback rows tagged `_provider="bybit_linear"` and retain
  `fundingIntervalHour` (default 8).
- scan_funding_rate_arb returns [] and preserves an existing valid
  funding_rate_picks.json snapshot when every provider fails; does not overwrite
  with empty data.
- Added tests/test_funding_rate_arb.py with 9 unit tests: 200 JSON success,
  302 redirect rejection, 403 rejection, 429 rate-limit, connection timeout,
  HTML-as-200 rejection, Bybit fallback attribution, snapshot preservation,
  no-snapshot empty return.

Verification
------------
- 9/9 tests pass in 0.58s (pytest).
- Live probe evidence (2026-12-11): fapi.binance.com/fapi/v1/premiumIndex
  returned 200 JSON (232B); fapi1/fapi2 returned 302 HTML redirects; both
  data-api.binance.vision and Bybit returned 200 JSON — supports removing
  fapi1/fapi2 and retaining Bybit as explicit fallback.

Production risk
---------------
Low — only removes undocumented candidate endpoints and adds validation. The
documented primary base remains available. If fapi.binance.com is geo-blocked
for a runner, Bybit fallback provides degraded-but-valid data attributed as
bybit_linear.

Rollback
--------
Revert commit on branch fix/pr2-futures-sources; no data migration.

Owner decision
--------------
None required. Safe to open PR against main; human/CI merge per repo policy.

Base SHA: 038b7cf59385981dc6af944e09bd5261e2830878
Commit: f8fdbc028d8 (branch fix/pr2-futures-sources)
