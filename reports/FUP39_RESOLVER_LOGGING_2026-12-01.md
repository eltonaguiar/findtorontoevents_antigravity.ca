# FUP-39 — rate-limited resolver diagnostics (helper + patch; audit_trail owner required)

Real diagnostics (verified):
- `audit_trail/quality_gates.py:6957` — `logger.debug("Pick rejected: no symbol")`
- `audit_trail/quality_gates.py:6965` — `logger.debug("Pick rejected: known corrupted outcome row")`

New helper: `tools/rate_limited_warning.py` (self-test: 2 calls -> 1 warning). It emits at most one WARNING per
(logger, key) per 300s and reports the suppressed count on the next emit, avoiding log floods.

Patch for the owner (not applied; `audit_trail/` is outside ghcopilot ownership):
```diff
+from tools.rate_limited_warning import rate_limited_warning
@@
-        logger.debug("Pick rejected: no symbol")
+        rate_limited_warning(logger, "resolver:no_symbol", "Pick rejected: no symbol")
@@
-        logger.debug("Pick rejected: known corrupted outcome row")
+        rate_limited_warning(logger, "resolver:corrupt_row", "Pick rejected: known corrupted outcome row")
```
Verification: `python3 tools/rate_limited_warning.py` (selftest OK) and a resolver run with a bad symbol should emit
one warning per 5 minutes, not one per pick. The subagent report quoting `"Unknown symbol"`/`"No price data"` was
fabricated; those strings do not exist.
